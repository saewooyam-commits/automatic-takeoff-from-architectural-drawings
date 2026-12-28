"""v69: 이 컴퓨터에서 도는 모든 물량산출 실행이 같이 쓰는 메모리 장부.

보조 프로세스(미리 읽기 'r', 동시 변환 'c')는 여기서 자리가 날 때만 띄운다. 현장 여럿을 한꺼번에 돌리면 저마다 '남은 메모리'를
따로 재어 한꺼번에 띄우다 메모리가 바닥나던 것(2026-12-27)을 막는다. 장부 한 줄 = 누가(pid) 앞으로 얼마까지 쓸 것인가(need).
장부를 못 쓰면 자리가 없는 것으로 친다(보조 없이 하나씩 = v68 방식)."""
import contextlib
import json
import os
import tempfile
import threading
import time
import uuid

KEEP = 3 << 30             # 늘 남겨 두는 메모리(다른 프로그램 몫)
_LOCAL = threading.Lock()


def _dir():
    d = os.path.join(tempfile.gettempdir(), "takeoff_gate")
    os.makedirs(d, exist_ok=True)
    return d


def _k32():
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k


def available():
    """남은 실제 메모리와 남은 커밋 가운데 작은 것(바이트)."""
    import ctypes

    class M(ctypes.Structure):
        _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(x, ctypes.c_ulonglong) for x in
                    ("total", "avail", "tpage", "apage", "tvirt", "avirt", "ext")]
    m = M()
    m.n = ctypes.sizeof(m)
    if not _k32().GlobalMemoryStatusEx(ctypes.byref(m)):
        raise OSError("메모리를 못 잼")
    return min(m.avail, m.apage)


def process(pid):
    """(태어난 시각, 지금 쓰는 메모리). 죽었으면 None, 권한이 없어 못 열면 (None, 0)."""
    import ctypes
    from ctypes import wintypes

    class C(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("pf", wintypes.DWORD)] + [(x, ctypes.c_size_t) for x in
                    ("peak", "ws", "a", "b", "c", "d", "page", "ppage", "private")]
    k = _k32()
    h = k.OpenProcess(0x1000 | 0x0010, False, pid)
    if not h:
        return (None, 0) if ctypes.get_last_error() == 5 else None
    try:
        code, t = wintypes.DWORD(), [wintypes.FILETIME() for _ in range(4)]
        k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.c_void_p] * 4
        if not k.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != 259:
            return None
        if not k.GetProcessTimes(h, *(ctypes.byref(x) for x in t)):
            return None
        c = C()
        c.cb = ctypes.sizeof(c)
        f = ctypes.WinDLL("psapi").GetProcessMemoryInfo
        f.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        used = c.private if f(h, ctypes.byref(c), c.cb) else 0
        return (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime, used
    finally:
        k.CloseHandle(h)


@contextlib.contextmanager
def _gate(wait=5.0):
    """장부를 보고 고치는 동안 혼자 있게 한다. wait 초 안에 못 잡으면 OSError."""
    import msvcrt
    end = time.time() + wait
    if not _LOCAL.acquire(timeout=wait):
        raise OSError("장부 잠금")
    try:
        with open(os.path.join(_dir(), "gate"), "a+b") as f:
            while True:
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.time() > end:
                        raise
                    time.sleep(0.02)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    finally:
        _LOCAL.release()


def _write(kind, pid, need, base):
    p = process(pid)
    if p is None:
        return None
    path = os.path.join(_dir(), f"{kind}_{uuid.uuid4().hex}.json")
    with open(path + ".tmp", "w", encoding="ascii") as f:
        json.dump({"pid": pid, "born": p[0], "need": need, "base": p[1] if base else 0}, f)
    os.replace(path + ".tmp", path)
    return path


def _erase(path):
    """장부 줄 지우기. 누가 읽는 중이면 윈도우에서 실패하므로 잠깐 다시 해 본다. 안 돼도 조용히."""
    for _ in range(10):
        try:
            os.remove(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            time.sleep(0.02)


def _survey(kind):
    """(같은 종류로 살아 있는 줄 수, 아직 다 쓰지 않은 약속의 합). 죽은 줄은 지운다. 못 읽는 줄은 있는 것으로 센다."""
    n = owed = 0
    d = _dir()
    for nm in os.listdir(d):
        if not nm.endswith(".json"):
            continue
        path = os.path.join(d, nm)
        try:
            with open(path, encoding="ascii") as f:
                r = json.load(f)
            p = process(r["pid"])
            if p is not None and p[0] is None:          # 열어 볼 수 없는 프로세스: 하루까지는 산 것으로
                p = (r["born"], 0) if time.time() - os.path.getmtime(path) < 86400 else None
            if p is None or p[0] != r["born"]:
                _erase(path)
                continue
            # 변환기('c')는 다른 프로세스라 본 실행이 늘린 메모리로 빼지 않는다
            owed += r["need"] if nm.startswith("c_") else max(0, r["need"] - max(0, p[1] - r["base"]))
        except FileNotFoundError:
            continue
        except (ValueError, KeyError, TypeError):
            _erase(path)
            continue
        except OSError:
            pass
        n += nm.startswith(kind + "_")
    return n, owed


def _room(kind, need, limit):
    n, owed = _survey(kind)
    return n < limit and available() - owed - need >= KEEP


def launch(need, limit, start):
    """자리가 있으면 start() 로 보조 프로세스를 띄우고 그 Popen 을 돌려준다. 없으면 None."""
    p = ok = None
    try:
        with _gate():
            if _room("r", need, limit):
                p = start()
            if p is not None:
                ok = _write("r", p.pid, need, False)
    except Exception:
        pass
    if p is not None and not ok:            # 장부에 못 적은 것은 돌리지 않는다(잠금은 푼 뒤에 끝낸다)
        try:
            p.kill()
            p.wait(10)
        except Exception:
            pass
        return None
    return p


def drop(path):
    if path:
        try:
            with _gate():                   # 다른 실행이 읽는 순간을 피한다
                _erase(path)
        except Exception:
            _erase(path)


@contextlib.contextmanager
def note(need):
    """본 실행이 스스로 큰 파일을 읽는 동안 그 몫을 장부에 적어 둔다(기다리지 않는다)."""
    path = None
    try:
        with _gate():
            path = _write("m", os.getpid(), need, True)
    except Exception:
        pass
    try:
        yield
    finally:
        drop(path)


class Turn:
    """한 실행의 여러 갈래(스레드)가 변환기를 돌릴 차례. 아무도 안 돌리고 있으면 자리를 재지 않고 하나는 돌린다(v68 과 같은 양)."""

    def __init__(self, limit):
        self.limit, self.busy, self.lock = limit, 0, threading.Lock()

    @contextlib.contextmanager
    def take(self, need, stopped=lambda: False):
        path = None
        while True:
            with self.lock:
                first = not self.busy or stopped()
                if first:                   # 자리를 재지 않고 돌리되 적어 둔다(못 적어도). 적기 전에는 둘째가 못 잰다
                    self.busy += 1
                    try:
                        with _gate():
                            path = _write("c", os.getpid(), need, True)
                    except Exception:
                        pass
                    break
                try:                        # 재고 적고 세는 것을 한 번에(그 사이에 다른 갈래가 '첫째'가 되지 않게)
                    with _gate():
                        if _room("c", need, self.limit):
                            path = _write("c", os.getpid(), need, True)
                except Exception:
                    pass
                if path:
                    self.busy += 1
                    break
            time.sleep(0.1)
        try:
            yield
        finally:
            drop(path)
            with self.lock:
                self.busy -= 1
