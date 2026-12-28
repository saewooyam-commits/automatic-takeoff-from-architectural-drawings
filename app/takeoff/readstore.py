"""v69: 읽은 DXF(날것 읽기 결과)를 보관해 두고 다시 쓴다 + 폴더의 여러 DXF 를 보조 프로세스로 미리 읽는다.

결과를 바꾸지 않는 빠른 길이다. 여기서 무슨 오류가 나든 dxf_source 가 넘겨준 reader(실제 읽기)를 그대로 돌린다.
- 열쇠: DXF 내용(EOF 를 붙인 뒤의 내용) + 읽기 코드 + 파이썬·ezdxf 버전 + 전역 스위치
- 보관 자리: <cwd>/dxf_cache/_read_store/<열쇠>.rs  (머리표 + pickle + 검산값)
- 끄기 TAKEOFF_NO_STORE=1, 보조 프로세스 수 TAKEOFF_READERS=<수>(1 이하면 미리 읽지 않음), 한도 TAKEOFF_STORE_GB(기본 8)
"""
import atexit
import gc
import hashlib
import io
import logging
import os
import pickle
import shutil
import subprocess
import sys
import threading
import time
import warnings

from . import memgate

MAGIC = b"TKRS1\n"
DIGEST = 32
MEM_PER_BYTE = 20          # DXF 1바이트를 읽는 데 잡아 두는 메모리(실측 위에 여유)
MEM_BASE = 300 << 20       # 보조 프로세스 하나의 바탕
LOAD_PER_BYTE = 10         # 보관 파일 1바이트를 되살릴 때의 메모리. 188MB 파일 실측 7.4배(파일 몫 포함) 위에 여유
DISK_KEEP = 20 << 30
MIN_PREFETCH = 1 << 20     # 이보다 작은 파일은 보조 프로세스를 띄우는 값이 더 든다
STATS = {"hit": 0, "miss": 0, "saved": 0}


def disabled():
    return os.environ.get("TAKEOFF_NO_STORE", "") not in ("", "0")


def store_dir():
    return os.path.join(os.getcwd(), "dxf_cache", "_read_store")


# ---- 열쇠 ----------------------------------------------------------------------------------------------------------
_SIG = None


def _code_sig():
    global _SIG
    if _SIG is None:
        h = hashlib.sha256()
        here = os.path.dirname(os.path.abspath(__file__))
        for n in ("dxf_source.py", "readstore.py", "model.py", "ezfast.py"):
            h.update(n.encode())
            with open(os.path.join(here, n), "rb") as f:      # 소스가 없으면(배포판) 오류 → 보관을 쓰지 않는다
                h.update(f.read())
        import ezdxf
        import numpy
        h.update(repr((sys.version, ezdxf.__version__, numpy.__version__)).encode())
        _SIG = h.digest()
    return _SIG


def _switches():
    from . import dxf_source as ds, ezfast
    ds._tolerant_ezdxf()                    # ezfast 를 끼운 뒤의 상태를 적어야 본 실행과 일꾼의 열쇠가 같다
    res = tuple((r.pattern, r.flags) for r in (ds.METAL_LAYER, ds.METAL_BLOCK, ds.RAIL_BLOCK_RE, ds.SCREEN_NAME_RE))
    o = ds_options()
    return (ds.OCS_FIX, logging.getLogger("ezdxf").getEffectiveLevel(), res, tuple(ezfast.INSTALLED), o,
            os.environ.get("TAKEOFF_NO_EZFAST", ""))


def ds_options():
    """읽기 결과를 바꿀 수 있는 ezdxf 설정."""
    import ezdxf
    return tuple(getattr(ezdxf.options, n, None) for n in ("use_c_ext", "load_proxy_graphics", "store_proxy_graphics",
                                                           "filter_invalid_xdata_group_codes", "log_unprocessed_tags", "debug"))


def _hash(path, tail=False):
    """(열쇠, 덧붙일 꼬리). 조각으로 읽는다. tail=True 면 EOF 를 붙인 뒤의 내용으로 친다."""
    h = hashlib.sha256(_code_sig())
    h.update(repr(_switches()).encode())
    end = b""
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 22)
            if not b:
                break
            h.update(b)
            end = (end + b[-4096:])[-4096:]
    add = eof_suffix(end) if tail else b""
    h.update(add)
    return h.hexdigest(), add


def key_of(path):
    return _hash(path)[0]


def eof_suffix(body):
    """dxf_source._ensure_eof 가 덧붙이는 것과 같은 꼬리(필요 없으면 b'')."""
    if b"EOF" in body[-4096:]:
        return b""
    return (b"" if body.endswith((b"\n", b"\r")) else b"\r\n") + b"  0\r\nEOF\r\n"


# ---- 보관 / 꺼내기 ---------------------------------------------------------------------------------------------------
class _Safe(pickle.Unpickler):
    """보관 파일에서 아는 꼴만 되살린다(그 밖의 것이 들어 있으면 버리고 새로 읽는다)."""
    OK = {("takeoff.model", "Text"), ("builtins", "set"), ("builtins", "frozenset"),
          ("numpy", "dtype"), ("numpy._core.multiarray", "scalar")}      # ezdxf 가 낸 좌표에 numpy 수가 섞여 있다

    def find_class(self, module, name):
        if (module, name) in self.OK:
            return super().find_class(module, name)
        raise pickle.UnpicklingError(f"{module}.{name}")


def _nogc(fn):
    on = gc.isenabled()
    gc.disable()
    try:
        return fn()
    finally:
        if on:
            gc.enable()


def _digest(key, payload):
    h = hashlib.blake2b(key.encode(), digest_size=DIGEST)
    h.update(payload)
    return h.digest()


def load(directory, key):
    """보관한 (날것, 라이브러리 경고들). 없거나 깨졌으면 None."""
    path = os.path.join(directory, key + ".rs")
    try:
        need = LOAD_PER_BYTE * os.path.getsize(path)
    except OSError:
        return None
    with memgate.note(need):                # 되살리는 동안의 몫을 장부에
        return _load(path, key)


def _load(path, key):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except (OSError, MemoryError):
        return None
    try:
        view = memoryview(data)
        payload = view[len(MAGIC):-DIGEST]
        if data[:len(MAGIC)] != MAGIC or len(data) <= len(MAGIC) + DIGEST or _digest(key, payload) != data[-DIGEST:]:
            raise ValueError("깨진 보관 파일")
        buf = io.BytesIO(data)                  # bytes 를 그대로 쓴다(두 벌이 되지 않는다). 검산값 앞에서 pickle 이 끝난다
        buf.seek(len(MAGIC))
        got = _nogc(lambda: _Safe(buf).load())
    except MemoryError:                         # 멀쩡한 보관 파일은 둔다
        return None
    except Exception:
        try:
            os.remove(path)
        except OSError:
            pass
        return None
    try:
        os.utime(path)                      # 오래 안 쓴 것부터 지운다
    except OSError:
        pass
    return got


def disk_ok(directory, size=0):
    """보관함이 디스크를 다 쓰지 않게: size 를 쓰고도 20GB 가 남지 않으면 새로 보관하지 않는다."""
    d = directory
    while not os.path.isdir(d) and os.path.dirname(d) != d:
        d = os.path.dirname(d)
    return shutil.disk_usage(d).free - size >= DISK_KEEP


def save(directory, key, raw, logs):
    tmp = None
    try:
        if not disk_ok(directory):
            return
        payload = _nogc(lambda: pickle.dumps((raw, logs), protocol=5))
        if not disk_ok(directory, len(MAGIC) + len(payload) + DIGEST):
            return
        os.makedirs(directory, exist_ok=True)
        tmp = os.path.join(directory, f"{key}.{os.getpid()}.tmp")
        with open(tmp, "wb") as f:
            f.write(MAGIC)
            f.write(payload)
            f.write(_digest(key, payload))
        os.replace(tmp, os.path.join(directory, key + ".rs"))
        STATS["saved"] += 1
        trim(directory, keep=key + ".rs")
    except Exception:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass


def trim(directory, keep=None):
    try:
        try:
            gb = float(os.environ.get("TAKEOFF_STORE_GB", "8"))
        except ValueError:
            gb = 8.0
        limit = (gb if gb > 0 else 8.0) * (1 << 30)          # nan 도 > 0 이 아니다
        items, total, now = [], 0, time.time()
        with os.scandir(directory) as it:
            for e in it:
                try:
                    st = e.stat()
                except OSError:
                    continue
                if not e.name.endswith(".rs"):
                    if now - st.st_mtime > 86400:          # 죽은 실행이 남긴 임시 파일
                        try:
                            os.remove(e.path)
                        except OSError:
                            pass
                    continue
                total += st.st_size
                items.append((st.st_mtime, st.st_size, e.path, e.name))
        for _, size, path, name in sorted(items):
            if total <= limit:
                break
            if name == keep:
                continue
            try:
                os.remove(path)
                total -= size
            except OSError:                                 # 다른 실행이 읽는 중
                pass
    except Exception:
        pass


# ---- 실제 읽기 + 라이브러리 경고 모으기 --------------------------------------------------------------------------------
class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(0)
        self.logs, self.clean = [], True

    def emit(self, rec):
        try:
            if rec.exc_info or rec.stack_info:
                self.clean = False
            self.logs.append((rec.name, rec.levelno, rec.getMessage()))
        except Exception:
            self.clean = False
        self._last_resort(rec)

    def _last_resort(self, rec):
        """내가 붙어 있어서 파이썬의 마지막 처리기(logging.lastResort)가 쉬면 대신 부른다."""
        c = logging.getLogger(rec.name)
        while c:
            if any(h is not self for h in c.handlers):
                return
            c = c.parent if c.propagate else None
        last = logging.lastResort
        if last is not None and rec.levelno >= last.level:
            last.handle(rec)


def _watch(cap):
    """읽는 동안 이 스레드에서 난 메모리·입출력 오류를 (누가 삼키든) 본다. 쓴 도구 번호, 켜지 못하면 None(보관하지 않는다)."""
    me, tid = threading.get_ident(), None

    def seen(code, offset, ex):
        if isinstance(ex, (MemoryError, OSError, RecursionError)) and threading.get_ident() == me \
                and not (isinstance(ex, OSError) and code.co_filename.startswith("<frozen importlib")):   # .pyc 가 없을 때 늘 나는 것
            cap.clean = False
    try:
        mon = sys.monitoring
        tid = next(i for i in (3, 4) if mon.get_tool(i) is None)
        mon.use_tool_id(tid, "takeoff_readstore")
        mon.register_callback(tid, mon.events.RAISE, seen)
        mon.set_events(tid, mon.events.RAISE)
        return tid
    except Exception:
        cap.clean = False
        _unwatch(tid, cap)
        return None


def _unwatch(tid, cap):
    """감시를 끈다. 끄다 실패해도 읽은 결과는 그대로 쓴다(보관만 하지 않는다)."""
    try:
        mon = sys.monitoring
        if tid is not None and mon.get_tool(tid) == "takeoff_readstore":
            mon.set_events(tid, 0)
            mon.register_callback(tid, mon.events.RAISE, None)
            mon.free_tool_id(tid)
    except Exception:
        cap.clean = False


def _captured(reader, path):
    """reader(path) 를 돌리며 로그 기록을 모은다. 파이썬 경고나 메모리·입출력 오류가 난 읽기는 보관하지 않는다."""
    cap, root = _Capture(), logging.getLogger()
    old_show = warnings.showwarning

    def show(*a, **k):
        cap.clean = False
        old_show(*a, **k)
    root.addHandler(cap)
    warnings.showwarning = show
    tid = None
    try:
        tid = _watch(cap)
        raw = reader(path)
    finally:
        _unwatch(tid, cap)                  # 오류를 내지 않는다
        warnings.showwarning = old_show
        root.removeHandler(cap)
    return raw, cap.logs, cap.clean


def _memory():
    """(남은 실제 메모리, 남은 커밋) 바이트. 모르면 (0, 0)."""
    try:
        import ctypes

        class M(ctypes.Structure):
            _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in
                        ("total", "avail", "tpage", "apage", "tvirt", "avirt", "ext")]
        m = M()
        m.n = ctypes.sizeof(m)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return 0, 0
        return m.avail, m.apage
    except Exception:
        return 0, 0


def _failures(raw):
    """읽다가 건너뛴 것이 있는가(메모리가 모자라도 여기 잡힐 수 있다)."""
    return bool(any(raw["skipped"].values()) or raw["lay_skip"] or raw["ml"]["fail"] or raw["insr"]["fail"] or raw["hatch"]["fail"]
                or raw.get("odd"))


def _mark(path):
    """(크기, 고친 때). 열쇠를 만들기 전과 읽은 뒤가 다르면 그 사이에 바뀐 것(내용이 되돌아와도)."""
    st = os.stat(path)
    return st.st_size, st.st_mtime_ns


def _keep(path, directory, key, raw, logs, clean, src, mark):
    """보관 조건(본 실행과 일꾼이 같이 쓴다). 조금이라도 이상하면 보관하지 않는다."""
    try:
        if clean and not _failures(raw) and _memory()[1] > (1 << 30) and _mark(src) == mark and key_of(path) == key:
            save(directory, key, raw, logs)
    except Exception:
        pass


def _emit(logs):
    for name, level, msg in logs:
        logging.getLogger(name).log(level, "%s", msg)


def read(path, reader):
    """reader(path) 와 같은 값을 돌려준다(보관해 둔 것이 있으면 그것)."""
    if disabled():
        return reader(path)
    key = directory = got = mark = None
    pre = _PRE
    try:
        if pre is not None:
            pre.claim(path)                  # 보조 프로세스가 읽는 중이면 기다리고, 아직이면 이쪽이 맡는다
        mark = _mark(path)
        key, directory = key_of(path), store_dir()
        if pre is not None and pre.wait_key(key) and key_of(path) != key:
            key = None                       # 같은 내용의 다른 파일을 기다리는 사이에 바뀌었다 → 바로 읽는다
        else:
            got = load(directory, key)
    except Exception:
        key = None
    if got is not None:
        raw, logs = got
        _emit(logs)
        STATS["hit"] += 1
        return raw
    if key is None:
        return reader(path)
    STATS["miss"] += 1
    with memgate.note(_est(mark[0])):       # 보관하는 동안의 몫까지
        raw, logs, clean = _captured(reader, path)
        _keep(path, directory, key, raw, logs, clean, path, mark)
    return raw


def worker(src, key, directory):
    """보조 프로세스: src 를 읽어 보관함에 넣는다. 조금이라도 미심쩍으면 넣지 않는다(본 실행이 스스로 읽는다)."""
    from . import dxf_source as ds
    mark = _mark(src)
    got, tail = _hash(src, True)
    if got != key or os.path.exists(os.path.join(directory, key + ".rs")):
        return
    path, tmp = src, None
    try:
        if tail:                              # 본 실행의 ._eof.dxf 는 건드리지 않고 내 임시 사본을 만든다
            if not disk_ok(directory, mark[0] + len(tail)):
                return
            os.makedirs(directory, exist_ok=True)
            tmp = path = os.path.join(directory, f"_eof_{os.getpid()}.tmp")
            with open(src, "rb") as f, open(tmp, "wb") as g:
                shutil.copyfileobj(f, g, 1 << 22)
                g.write(tail)
        raw, logs, clean = _captured(ds._read_raw, path)
        _keep(path, directory, key, raw, logs, clean, src, mark)
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass


# ---- 미리 읽기 -------------------------------------------------------------------------------------------------------
_PRE = None


def _stem(path):
    p = os.path.normcase(os.path.abspath(path))
    s = os.path.splitext(p)[0]
    return s[:-5] if s.endswith("._eof") else s


def _est(size):
    return MEM_BASE + MEM_PER_BYTE * size


class _Prefetch:
    def __init__(self, paths, n):
        self.n = n
        self.lock = threading.Lock()
        self.jobs = {}                      # stem → {path, size, state, proc, key}
        for p in paths:
            try:
                size = os.path.getsize(p)
            except OSError:
                continue
            if size >= MIN_PREFETCH:
                self.jobs[_stem(p)] = {"path": p, "size": size, "state": "pending", "proc": None}
        self.order = sorted(self.jobs, key=lambda k: -self.jobs[k]["size"])
        self.keys = set()
        self.stop = False
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        try:
            while not self.stop:
                with self.lock:
                    running = [j for j in self.jobs.values() if j["state"] == "running"]
                    for j in running:
                        if j["proc"].poll() is not None:
                            j["state"] = "done"
                    running = [j for j in running if j["state"] == "running"]
                    pending = [k for k in self.order if self.jobs[k]["state"] == "pending"]
                if not pending and not running:
                    return
                full = None                           # 자리가 없어 못 띄운 크기
                for k in pending:                     # 큰 것부터. 못 뜬 크기의 절반보다 큰 것은 이번 바퀴에서 건너뛴다
                    if self.stop:
                        break
                    size = self.jobs[k]["size"]
                    if (full is None or size <= full / 2) and self._launch(k) is False:
                        full = size
                time.sleep(0.2)
        except Exception:
            pass

    def _launch(self, k):
        """보조 프로세스 하나. 메모리나 자리가 모자라면 그대로 두고(False) 나중에 다시 본다."""
        j = self.jobs[k]
        try:
            if "key" not in j:
                j["key"] = _hash(j["path"], True)[0]
            key, directory = j["key"], store_dir()
            if os.path.exists(os.path.join(directory, key + ".rs")):
                with self.lock:
                    if j["state"] == "pending":
                        j["state"] = "done"
                return
            from . import dxf_source as ds
            here = os.path.dirname(os.path.abspath(__file__))
            cmd = [sys.executable] + (["-X", "utf8"] if sys.flags.utf8_mode else []) + \
                [os.path.join(here, "readstore_worker.py"), str(os.getpid()), j["path"], key, directory, str(int(bool(ds.OCS_FIX)))]

            def start():
                with self.lock:
                    if self.stop or j["state"] != "pending":
                        return None
                    if key in self.keys:
                        j["state"] = "done"         # 같은 내용은 두 번 읽지 않는다
                        return None
                    j["state"] = "done"             # 띄우다 오류가 나면 다시 해 보지 않는다(본 실행이 읽는다)
                    j["proc"] = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                 env=dict(os.environ, OPENBLAS_NUM_THREADS="1"),
                                                 creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
                    j["state"] = "running"
                    self.keys.add(key)
                    return j["proc"]
            if memgate.launch(_est(j["size"]), self.n, start) is None:
                with self.lock:
                    if j["state"] == "running":     # 띄웠는데 장부에 못 적어 끝낸 것 → 본 실행이 읽는다
                        j["state"] = "done"
                        self.keys.discard(key)
                    return j["state"] != "pending"
        except Exception:
            with self.lock:
                if j["state"] == "pending":
                    j["state"] = "done"

    def claim(self, path):
        k = _stem(path)
        with self.lock:
            j = self.jobs.get(k)
            proc = j["proc"] if j and j["state"] == "running" else None
            if j and j["state"] == "pending":
                j["state"] = "main"
        if proc is not None:
            self._wait(j)

    def wait_key(self, key):
        """같은 내용을 읽는 일꾼을 기다린다. 기다렸으면 True."""
        with self.lock:
            busy = [j for j in self.jobs.values() if j["state"] == "running" and j.get("key") == key]
        for j in busy:
            self._wait(j)
        return bool(busy)

    def _wait(self, j):
        proc = j["proc"]
        try:
            proc.wait(timeout=300 + j["size"] / (1 << 20) * 10)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=10)
            except Exception:
                pass
        except Exception:
            pass
        with self.lock:
            j["state"] = "done"              # 같은 것을 두 번 기다리지 않는다

    def close(self):
        with self.lock:                      # 이 뒤로는 새 일꾼이 뜨지 않는다
            self.stop = True
        if self.thread.is_alive():
            self.thread.join(timeout=10)
        for j in self.jobs.values():
            p = j["proc"]
            if p is not None and p.poll() is None:
                try:
                    p.kill()
                    p.wait(timeout=2)
                except Exception:
                    pass


def readers():
    env = os.environ.get("TAKEOFF_READERS", "").strip()
    if env:
        try:
            return max(0, min(16, int(env)))
        except ValueError:
            pass
    return min(6, max(1, (os.cpu_count() or 2) // 2))


def prefetch(paths):
    """DXF 여러 개를 큰 것부터 보조 프로세스로 읽어 보관함에 넣기 시작한다(기다리지 않는다)."""
    global _PRE
    try:
        close()
        if disabled():
            return
        n = readers()
        if n < 2 or len(paths) < 2:
            return
        pre = _Prefetch(paths, n)
        if len(pre.jobs) < 2:
            return
        _code_sig()
        _switches()                          # 스레드를 띄우기 전에 ezfast 를 끼운다
        _PRE = pre
        pre.thread.start()
    except Exception:
        _PRE = None


def close():
    global _PRE
    pre, _PRE = _PRE, None
    if pre is not None:
        try:
            pre.close()
        except Exception:
            pass


atexit.register(close)
