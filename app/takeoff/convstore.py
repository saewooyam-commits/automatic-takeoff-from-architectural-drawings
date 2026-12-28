"""v69: DWG 변환 보관함, 빠른 DXF 온전성 검사, 동시 변환. 결과는 하나씩 새로 변환한 것과 같아야 한다."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from collections import Counter

FORMAT = "v69-2"           # 보관 방식이 바뀌면 올린다(옛 보관분은 안 쓰인다)
CHUNK = 1 << 20
_SIG_CACHE = {}
PUT = set()                # 이번 실행에서 새로 넣은 열쇠('재사용' 알림에서 뺀다)


def enabled():
    return os.environ.get("TAKEOFF_NO_STORE", "") in ("", "0")      # readstore.disabled 와 같은 뜻


def workers():
    """동시에 돌릴 변환기 수 (TAKEOFF_CONVERTERS, 기본 최대 6)."""
    try:
        return max(1, min(32, int(os.environ["TAKEOFF_CONVERTERS"])))
    except (KeyError, ValueError):
        return min(6, max(1, (os.cpu_count() or 2) // 2))


def store_dir():
    return os.path.join(os.getcwd(), "dxf_cache", "_conv_store")


def _limit():
    try:
        v = float(os.environ["TAKEOFF_STORE_GB"])
    except (KeyError, ValueError):
        v = 10
    return (v if v > 0 else 10) * 1024 ** 3        # nan 도 여기서 10


def _sha_file(path, copy_to=None, feed=None):
    """(sha256, 크기). copy_to 를 주면 읽은 바이트를 그대로 적고, feed 에는 덩어리마다(끝에 b"") 넘긴다."""
    h, n = hashlib.sha256(), 0
    dst = open(copy_to, "wb") if copy_to else None
    try:
        with open(path, "rb") as f:
            while True:
                b = f.read(CHUNK)
                if feed:
                    feed(b)
                if not b:
                    break
                h.update(b)
                n += len(b)
                if dst:
                    dst.write(b)
    finally:
        if dst:
            dst.close()
    return h.hexdigest(), n


def _converter_sig(exes):
    """변환기 실행 파일과 그 옆 DLL(libredwg)의 내용 검산값."""
    files = list(exes)
    for d in sorted({os.path.dirname(os.path.abspath(e)) for e in exes}):
        files += sorted(os.path.join(d, x) for x in os.listdir(d) if x.lower().endswith(".dll"))
    parts = []
    for p in files:
        st = os.stat(p)
        k = (os.path.abspath(p), st.st_size, st.st_mtime_ns)
        if k not in _SIG_CACHE:
            _SIG_CACHE[k] = _sha_file(p)[0]
        parts.append(os.path.basename(p).lower() + ":" + _SIG_CACHE[k])
    return "|".join(parts)


def content(path):
    """파일 내용 검산값. 보관을 껐거나 못 구하면 None(보관·재사용·미리 변환분 넘기기만 안 한다)."""
    try:
        return _sha_file(path)[0] if enabled() else None
    except Exception:
        return None


def key_for(sha, exes):
    """보관 열쇠 = DWG 내용 + 변환기 내용. 못 만들면 None(보관함을 안 씀)."""
    if not sha or not enabled():
        return None
    try:
        s = f"{FORMAT}|{_converter_sig(exes)}|{sha}"
        return hashlib.sha256(s.encode("utf-8")).hexdigest()[:40]
    except Exception:
        return None


def key_of(dwg, exes):
    return key_for(content(dwg), exes)


def _tmp(path):
    return f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"


def _remove(*paths):
    for p in paths:
        try:
            os.remove(p)
        except OSError:
            pass


def _drop_broken(meta, kept):
    """깨진 짝을 지운다. 1분 안에 만들어진 것은 다른 실행이 넣는 중일 수 있어 둔다."""
    times = []
    for p in (meta, kept):
        try:
            times.append(os.path.getmtime(p))
        except OSError:
            pass
    if times and time.time() - max(times) >= 60:
        _remove(meta, kept)


def _intact(meta, kept):
    try:
        with open(meta, "r", encoding="utf-8") as f:
            m = json.load(f)
        digest, n = _sha_file(kept)
        return n == m["size"] and digest == m["sha256"]
    except Exception:
        return False


def restore(key, out):
    """보관해 둔 DXF 를 out 으로 복사한다. 크기·내용 검산값이 적어 둔 것과 다르면(잘림·바뀜) 버리고 False."""
    if not key or not enabled():
        return False
    kept = os.path.join(store_dir(), key + ".dxf")
    meta = os.path.join(store_dir(), key + ".json")
    part = _tmp(out)
    try:
        with open(meta, "r", encoding="utf-8") as f:
            try:
                m = json.load(f)
                size, sha = int(m["size"]), str(m["sha256"])
            except (ValueError, KeyError, TypeError, RecursionError):
                size = None
        if size is None:                 # 읽기 실패가 아니라 내용이 이상
            _drop_broken(meta, kept)
            return False
        # 하드링크는 쓰지 않는다: 누가 out 을 덮어쓰면 보관함까지 바뀐다
        digest, n = _sha_file(kept, copy_to=part)
        if n != size or digest != sha:
            _drop_broken(meta, kept)
            return False
        os.replace(part, out)
    except Exception:
        return False
    finally:
        _remove(part)
    for p in (kept, meta):              # 오래 안 쓴 것부터 지우기 위한 '마지막으로 쓴 때'
        try:
            os.utime(p)
        except OSError:
            pass
    return True


def put(key, dxf):
    """온전한 변환 결과만 넣는다(부르는 쪽에서 확인). 실패해도 조용히 넘어간다."""
    if not key or not enabled():
        return
    try:
        d = store_dir()
        os.makedirs(d, exist_ok=True)
        kept = os.path.join(d, key + ".dxf")
        meta = os.path.join(d, key + ".json")
        if _intact(meta, kept):
            return
        if shutil.disk_usage(d).free - os.path.getsize(dxf) < 20 * 1024 ** 3:    # 넣고도 20GB 는 남게
            return
        t1, t2 = _tmp(kept), _tmp(meta)
        try:
            w = _Words(b"SECTION", b"ENDSEC")
            digest, n = _sha_file(dxf, copy_to=t1, feed=w.feed)
            if not w.n["0", "SECTION"] or w.n["0", "SECTION"] != w.n["0", "ENDSEC"]:     # 구역 짝이 안 맞으면 보관 안 함
                return
            with open(t2, "w", encoding="utf-8") as f:
                json.dump({"size": n, "sha256": digest}, f)
            os.replace(t1, kept)
            try:
                os.replace(t2, meta)
            except OSError:
                if not _intact(meta, kept):         # 다른 실행이 넣은 온전한 짝은 둔다
                    _remove(meta, kept)
                return
        finally:
            _remove(t1, t2)
        PUT.add(key)
        prune(keep=key)
    except Exception:
        pass


def prune(limit=None, keep=None):
    """보관함이 한도를 넘으면 오래 안 쓴 것부터 지운다(keep 은 남긴다). 남은 임시 파일·짝 없는 파일(하루 지난 것)도 지운다."""
    limit = _limit() if limit is None else limit
    d = store_dir()
    try:
        names = os.listdir(d)
    except OSError:
        return
    entries, total, old = {}, 0, time.time() - 86400
    for nm in names:
        p = os.path.join(d, nm)
        try:
            st = os.stat(p)
        except OSError:
            continue
        if nm.endswith(".tmp"):
            if st.st_mtime < old:
                _remove(p)
            continue
        e = entries.setdefault(os.path.splitext(nm)[0], [0, []])
        e[0] = max(e[0], st.st_mtime)
        e[1].append((p, st.st_size))
        total += st.st_size
    for used, key, files in sorted((e[0], k, e[1]) for k, e in entries.items()):
        if key == keep or time.time() - used < 60 or (total <= limit and not (len(files) < 2 and used < old)):
            continue
        # json 을 먼저 지워 읽는 쪽이 반쪽을 쓰지 않게 한다(읽는 중이라 못 지우면 다음에)
        for p, size in sorted(files, key=lambda x: not x[0].endswith(".json")):
            try:
                os.remove(p)
            except FileNotFoundError:           # 다른 실행이 먼저 지웠다
                pass
            except OSError:
                continue
            total -= size


def _norm(b):
    """CR 만으로 끊은 줄이 있으면 LF 로 바꾼다. CRLF 는 그대로 둬도 된다(strip 이 CR 을 뗀다)."""
    if b"\r" not in b or b.count(b"\r") == b.count(b"\r\n"):
        return b
    return b.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


class _Words:
    """덩어리를 차례로 받아, 낱말만 든 줄을 (앞 줄, 낱말)로 센다. 낱말이 든 줄만 찾아 그 줄과 앞 줄을 확인한다."""

    def __init__(self, *words):
        # 따로 찾는 것이 '|' 로 묶는 것보다 빠르다. 뒤에 영문·숫자가 붙은 것(BLOCK_RECORD)은 strip 해도 낱말이 될 수 없다
        self.keys = [(k.decode(), re.compile(k + rb"(?![A-Za-z0-9_])")) for k in words]
        self.n = Counter()
        self.keep, self.held, self.start = b"", b"", 0       # keep = 앞 덩어리의 마지막 온전한 줄 + 끊긴 줄

    def feed(self, chunk):
        """chunk 가 b"" 면 끝."""
        raw, self.held = self.held + chunk, b""
        if chunk and raw.endswith(b"\r"):   # CR/LF 가 덩어리 사이에서 갈라지지 않게
            raw, self.held = raw[:-1], b"\r"
        buf, start = self.keep + _norm(raw), self.start
        end = buf.rfind(b"\n") + 1 if chunk else len(buf)
        if end <= start:                      # 새로 끝난 줄이 없다
            self.keep = buf
            return

        def line(a, b):
            return buf[a:b].decode("utf-8", "replace").strip()

        for word, rx in self.keys:
            for m in rx.finditer(buf, start, end):
                p = m.start()
                a = buf.rfind(b"\n", 0, p) + 1
                b = buf.find(b"\n", p)
                if a and line(a, len(buf) if b < 0 else b) == word:
                    self.n[line(buf.rfind(b"\n", 0, a - 1) + 1, a - 1), word] += 1
        last = buf.rfind(b"\n", 0, end - 1) + 1
        self.keep, self.start = buf[last:], end - last


def scan_health(path):
    """run.dxf_health 와 같은 판정·같은 글을 낸다."""
    w = _Words(b"BLOCK", b"ENDBLK", b"EOF", b"ENTITIES")
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK * 4)
            w.feed(chunk)
            if not chunk:
                break
    n_block, n_endblk = w.n["0", "BLOCK"], w.n["0", "ENDBLK"]
    probs = []
    if not w.n["2", "ENTITIES"]:
        probs.append("ENTITIES 구역 없음")
    if not w.n["0", "EOF"]:
        probs.append("EOF 없음")
    if n_block != n_endblk:
        probs.append(f"BLOCK {n_block} / ENDBLK {n_endblk}")
    return (not probs), ", ".join(probs)


class Procs:
    """변환기 프로세스를 들고 있다가 stop() 하면 끝낸다. run 은 subprocess.run(capture_output=True) 와 같게."""

    def __init__(self):
        self.lock, self.live, self.stopped = threading.Lock(), set(), False

    def run(self, args, timeout):
        with self.lock:
            if self.stopped:
                raise RuntimeError("중단")
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.live.add(p)
        try:
            with p:
                try:
                    out, err = p.communicate(timeout=timeout)
                except BaseException:
                    p.kill()
                    p.communicate()             # 파이프를 마저 읽어 닫는다(subprocess.run 과 같게)
                    raise
                if self.stopped:                # 끝낸 변환기의 결과는 검사하지 않는다
                    raise RuntimeError("중단")
                return subprocess.CompletedProcess(args, p.poll(), out, err)
        finally:
            with self.lock:
                self.live.discard(p)

    def stop(self):
        with self.lock:
            self.stopped = True
            for p in self.live:
                try:
                    p.kill()
                except OSError:
                    pass


class Prefetch:
    """보관함에 없는 DWG 를 파일마다 따로 폴더에서 여러 개 동시에 변환해 둔다.
    온전하게 첫 변환기가 정상 종료한 것만 넘기고, 나머지는 None → 원래 차례에 혼자 다시 변환(경고·오류 글이 v68 과 같게).
    하나가 실패하면 그 뒤 순번은 시작하지 않고, 돌고 있는 것만 기다린 뒤 혼자 다시 변환하게 한다."""

    def __init__(self, sources, out_dir, one, n):
        from concurrent.futures import ThreadPoolExecutor
        self.dirs, self.jobs, self.index = [], {}, {}
        self.procs = getattr(one, "procs", None) or Procs()
        self.cv, self.running, self.failed = threading.Condition(), 0, set()
        self.floor = 0                          # 본 실행이 ready 로 여기까지 왔다(건너뛴 순번의 실패는 안 기다린다)
        self.pool = ThreadPoolExecutor(max_workers=n)
        try:
            for src in sources:
                if src in self.jobs:
                    continue
                i = len(self.dirs)
                d = os.path.join(out_dir, f"_p{i}")
                self.dirs.append(d)
                self.index[src] = i
                self.jobs[src] = self.pool.submit(self._run, one, src, d, i)
        except BaseException:                   # 이미 넣은 것을 멈추고 치운 뒤 올린다
            self.close()
            raise

    def _run(self, one, src, d, i):
        with self.cv:
            # 앞 순번은 막지 않는다(본 실행이 기다리고 있을 수 있다)
            while any(self.floor <= f < i for f in self.failed) and not self.procs.stopped:
                self.cv.wait()
            if self.procs.stopped:
                return None
            self.running += 1
        bad = True
        try:
            res = one(src, d)
            bad = res is None
            return res
        except (PermissionError, FileNotFoundError):
            bad = False                 # 다시 해도 같으니 기다릴 것이 없다
            raise
        finally:
            with self.cv:
                if bad:
                    self.failed.add(i)
                self.running -= 1
                self.cv.notify_all()

    def ready(self, src):
        """미리 변환해 둔 것. 없으면 None (돌고 있던 변환이 끝난 뒤에 돌려줘 다시 변환이 혼자 돌게 한다)."""
        from concurrent.futures import wait
        job = self.jobs.get(src)
        if job is None:
            return None
        i = self.index[src]
        with self.cv:
            self.floor = max(self.floor, i)                       # 앞에서 실패한 것은 다시 변환이 끝났다
            self.cv.notify_all()
        while not wait([job], timeout=0.5).done:                  # 끊어 기다려야 Ctrl+C 가 먹는다
            pass
        try:
            res = job.result()
        except Exception:
            res = None
        with self.cv:
            while res is None and i in self.failed and self.running:
                self.cv.wait(0.5)
        return res

    def close(self):
        self.procs.stop()
        with self.cv:
            self.cv.notify_all()
        self.pool.shutdown(wait=True, cancel_futures=True)
        for d in self.dirs:
            shutil.rmtree(d, ignore_errors=True)
