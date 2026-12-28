"""창호 물량산출 실행.

사용법:
  python run.py 도면.pdf|도면.dwg|도면.dxf [-e 견적서.xls(x)] [-o 결과.xlsx]

- PDF: 페이지별 도면명으로 일람표/창호부호 평면도를 찾는다.
- DWG: dwg2dxf(LibreDWG) 또는 ODA File Converter로 DXF 변환 후 처리 (환경변수 DWG2DXF로 경로 지정)
- DXF: 모델공간을 도곽 단위로 나눠 일람표/평면도를 찾는다.
"""
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")     # v69: numpy 를 부르기만 해도 스레드마다 메모리를 예약한다(약 740MB). numpy 보다 먼저
import argparse
import datetime
from takeoff.tags import floor_sort_key as _floor_sort_key
import re
import sys
from collections import Counter, defaultdict

from takeoff.pdf_source import load_pdf
from takeoff.schedule import is_schedule_sheet, parse_schedule_sheet
from takeoff.tags import count_tags, floor_of
from takeoff.report import write_report
from takeoff import convstore


def is_tag_plan(sh):
    t = sh.title.replace(" ", "")
    return "창호" in t and "평면" in t and "일람" not in t


def is_plain_plan(sh):
    t = sh.title.replace(" ", "")
    return t.endswith("평면도") and "층" in t and not any(
        k in t for k in ("천정", "천장", "보감싸기", "그레이팅", "비계", "방수", "방화", "단열", "우수", "확대", "배치"))


def run(drawing, estimate=None, out=None, log=print):
    sheets = load_pdf(drawing)
    sched = [s for s in sheets if is_schedule_sheet(s)]
    items, seen = [], set()
    for s in sched:
        for it in parse_schedule_sheet(s):
            if it.code in seen:
                it.notes.append("중복 부호")
            seen.add(it.code)
            items.append(it)
    log(f"창호일람표 {len(sched)}장에서 부호 {len(items)}개 인식: "
        + ", ".join(f"p.{s.index}" for s in sched))

    plans = [s for s in sheets if is_tag_plan(s)] or [s for s in sheets if is_plain_plan(s)]
    types = {it.type for it in items if it.type}
    plan_counts = defaultdict(Counter)
    notes = []
    for s in plans:
        fl = floor_of(s)
        c, _ = count_tags(s, types)
        for k, v in c.items():
            plan_counts[k][fl] += v
        for t in s.texts:
            if "참조" in t.text and re.search(r"창호|그릴|입면", t.text) and t.text not in notes:
                notes.append(t.text.strip("* "))
    log(f"평면도 {len(plans)}장에서 부호 태그 집계: " + ", ".join(f"p.{s.index}({floor_of(s)})" for s in plans))

    est = None
    if estimate:
        from takeoff.estimate import read_estimate
        est = read_estimate(estimate)
        log(f"견적서 항목 {len(est)}개 읽음")

    out = out or re.sub(r"\.pdf$", "", drawing, flags=re.I) + "_창호물량.xlsx"
    meta = {
        "도면": drawing, "견적서": estimate or "-",
        "생성일시": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "프로그램 버전": VERSION,
        "일람표 페이지": ", ".join(f"{s.number} p.{s.index}" for s in sched),
        "평면도 페이지": ", ".join(f"{s.number} p.{s.index} {floor_of(s)}" for s in plans),
        "치수 규칙": "치수선에서 양옆이 30mm 이하 여유치수로 둘러싸인 값을 개구부 크기로, 없으면 최대 치수를 사용",
    }
    from takeoff.derived import compute, load_rules
    from takeoff.glass_row import without
    rules = without(load_rules(RULES_PATH))           # v64: PDF 는 일람표 그림의 선을 읽지 않아 유리 행·유리 아닌 부호를 가를 수 없다(정보 시트에도 꺼진 것으로 적는다)
    meta.update(rules_meta(rules))
    derived = compute(items, {}, rules)
    metal = None
    try:
        from takeoff.metal.takeoff_metal import run_metal_pdf, summary_rows
        fr, be, wm = run_metal_pdf(drawing, items, None, log=log, rules=rules)
        metal = summary_rows(fr, be, wm, est)
        if fr or be:
            from takeoff.metal.takeoff_metal import write_metal_review
            write_metal_review(drawing, re.sub(r"\.xlsx$", "", out) + "_금속검토도면.pdf", log=log)
    except Exception as ex:
        log(f"금속 산출 실패: {ex}")
    write_report(out, items, plan_counts, notes, est, meta, derived, metal)
    log(f"결과 저장: {out}")
    make_estimate_draft(out, log=log)
    return out, items, plan_counts, est


HERE = os.path.dirname(os.path.abspath(__file__))
RULES_PATH = os.path.join(HERE, "rules.json")


VERSION = "v70 (2026-12-28)"
REVIEW_LIMIT_SEC = 300
CONVERT_WARNINGS = []      # 변환 결과가 잘린 것으로 보이는 파일 (진단·신뢰도에 올린다)
SKIPPED_FILES = []         # 이름 규칙(구조·설비 등)으로 뺀 파일


def dxf_health(path):
    """변환된 DXF 가 온전한지: ENTITIES 구역·EOF 가 있고 BLOCK/ENDBLK 수가 맞는지. (정상, 설명)"""
    try:
        return convstore.scan_health(path)          # v69: 빠른 판정. 안 되면 아래 예전 방식
    except Exception:
        return _dxf_health_lines(path)


def _dxf_health_lines(path):
    try:
        n_block = n_endblk = 0
        has_ent = has_eof = False
        prev = ""
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                t = line.strip()
                if prev == "0":
                    if t == "BLOCK":
                        n_block += 1
                    elif t == "ENDBLK":
                        n_endblk += 1
                    elif t == "EOF":
                        has_eof = True
                elif prev == "2" and t == "ENTITIES":
                    has_ent = True
                prev = t
        probs = []
        if not has_ent:
            probs.append("ENTITIES 구역 없음")
        if not has_eof:
            probs.append("EOF 없음")
        if n_block != n_endblk:
            probs.append(f"BLOCK {n_block} / ENDBLK {n_endblk}")
        return (not probs), ", ".join(probs)
    except Exception as ex:
        return False, f"검사 실패: {ex}"


def _pid_alive(pid):
    """그 번호의 프로그램이 아직 돌고 있는가 (Windows 는 OpenProcess, 그 밖은 kill 0)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return k.GetLastError() == 5               # 접근 거부 = 있기는 하다
            code = ctypes.c_ulong()
            ok = k.GetExitCodeProcess(h, ctypes.byref(code))
            k.CloseHandle(h)
            return bool(ok) and code.value == 259          # STILL_ACTIVE
        except Exception:
            return True                                     # 모르면 살아 있다고 보고 남의 폴더를 지우지 않는다
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


_CACHE_LOCKS = []          # 이 실행이 잡은 잠금 파일 (끝날 때 푼다)
_CACHE_TEMP_DIRS = []      # 다른 실행과 겹쳐 따로 만든 캐시 폴더 (끝날 때 지운다)
CACHE_NOTES = []           # 로그에 남길 캐시 폴더 안내


def _release_cache_locks():
    import shutil
    for lk in _CACHE_LOCKS:
        try:
            with open(lk, "r", encoding="ascii") as fp:
                owner = fp.read().strip()
            if owner == str(os.getpid()):          # 파일을 닫은 뒤에 지운다 (Windows 는 열린 파일을 못 지움)
                os.remove(lk)
        except OSError:
            pass
    for d in _CACHE_TEMP_DIRS:
        shutil.rmtree(d, ignore_errors=True)


def _take_lock(lk):
    """잠금 파일을 만든다(이미 있으면 실패). 주인이 죽은 잠금은 지우고 한 번 더 시도. 성공하면 True."""
    for _ in range(2):
        try:
            fd = os.open(lk, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="ascii") as fp:
                fp.write(str(os.getpid()))
            return True
        except FileExistsError:
            try:
                with open(lk, "r", encoding="ascii") as fp:
                    owner = fp.read().strip()
            except OSError:
                owner = ""
            if owner and _pid_alive(owner):
                return False
            try:
                os.remove(lk)                               # 끝나지 않고 죽은 실행이 남긴 잠금
            except OSError:
                return False
        except OSError:
            return False
    return False


def cache_dir_for(src):
    """변환 캐시 폴더: 이름이 같은 다른 현장과 섞이지 않게 전체 경로 해시를 붙이고, 실행할 때마다 비운다.
    v26: 같은 현장을 동시에 두 번 돌리면 나중 실행이 앞 실행의 폴더를 지워 도면 일부를 못 읽던 문제
    → 폴더 옆 잠금 파일(<폴더>.lock, 실행 번호)을 잡고, 살아 있는 다른 실행이 쓰는 중이면 지우지 않고
    별도 폴더(<폴더>_<실행 번호>)를 써서 끝날 때 지운다. 단독 실행은 예전과 같은 폴더·같은 동작."""
    import atexit
    import hashlib
    import shutil
    ab = os.path.abspath(src)
    tag = hashlib.md5(ab.encode("utf-8")).hexdigest()[:8]
    name = os.path.splitext(os.path.basename(os.path.normpath(ab)))[0] if os.path.isfile(ab) else os.path.basename(os.path.normpath(ab))
    base = os.path.join(os.getcwd(), "dxf_cache")
    os.makedirs(base, exist_ok=True)
    d = os.path.join(base, f"{name}_{tag}")
    if not _CACHE_LOCKS and not _CACHE_TEMP_DIRS:
        atexit.register(_release_cache_locks)
    lk = d + ".lock"
    if lk in _CACHE_LOCKS or _take_lock(lk):
        if lk not in _CACHE_LOCKS:
            _CACHE_LOCKS.append(lk)
    else:
        d = f"{d}_{os.getpid()}"
        _CACHE_TEMP_DIRS.append(d)
        CACHE_NOTES.append(f"같은 도면을 다른 실행이 쓰고 있어 따로 변환 폴더를 씀: {os.path.basename(d)} (끝나면 지움)")
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d


STAGES = []            # [(단계 이름, 시작 시각)] — 로그와 실행기록에 단계별 초를 남긴다
_T0 = [None]


def stage(name):
    import time
    STAGES.append((name, time.time()))


def stage_seconds():
    import time
    out, now = [], time.time()
    for i, (nm, t) in enumerate(STAGES):
        end = STAGES[i + 1][1] if i + 1 < len(STAGES) else now
        out.append((nm, end - t))
    return out


def convert_xref_cached(src, out_dir):
    """xref 변환 결과를 다시 쓴다: 원본 내용과 변환기가 같으면 work/dxf_cache/_conv_store 의 예전 변환을 복사만 한다(v69: 본 도면과 같은 보관함).
    (xref 는 여러 장이 같이 쓰는 큰 배경 도면이라 변환이 전체 시간의 절반을 넘기도 한다)"""
    return convert_dwg(src, out_dir, on_reuse=lambda: XREF_REUSED.append(os.path.basename(src)))


XREF_REUSED = []


def is_efs(path):
    """Windows EFS 암호화 파일인지 (다른 PC·계정에서 암호화한 파일은 권한을 줘도 못 읽는다)."""
    try:
        return bool(getattr(os.stat(path), "st_file_attributes", 0) & 0x4000)
    except OSError:
        return False


def find_converter():
    """DWG→DXF 변환기 찾기: 환경변수 DWG2DXF > PATH의 dwg2dxf > 프로그램 폴더의 bin/."""
    import shutil
    cands = [os.environ.get("DWG2DXF"), shutil.which("dwg2dxf"),
             os.path.join(HERE, "bin", "dwg2dxf"), os.path.join(HERE, "bin", "dwg2dxf.exe"),
             os.path.join(HERE, "..", "bin", "dwg2dxf.exe")]          # Windows 배포 묶음: app/ 옆의 bin/
    for c in cands:
        if c and os.path.exists(c):
            return c
    raise RuntimeError("DWG 변환기(dwg2dxf)를 찾을 수 없습니다. 환경변수 DWG2DXF에 경로를 지정하거나 bin/ 폴더에 두세요.")


def converter_list(exe):
    """변환기가 여럿 있으면(bin/dwg2dxf.exe 최신 빌드, dwg2dxf_0.13.3.exe 예전 판) 차례로 시도한다."""
    import glob
    return [exe] + sorted(e for e in glob.glob(os.path.join(os.path.dirname(exe), "dwg2dxf*")) if e != exe and (e.endswith(".exe") or os.access(e, os.X_OK)))


def _convert_raw(path, exes, out_dir, procs=None):
    """변환기를 실제로 돌린다. out_dir 에 결과를 두고 (정상 여부, 크기, 파일, 설명, 몇 번째 변환기, 종료코드, 변환기에 준 내용 검산값)을 돌려준다."""
    import shutil
    import hashlib
    tag = hashlib.md5(os.path.abspath(path).encode("utf-8")).hexdigest()[:8]
    tmp_in = os.path.join(out_dir, f"_in_{tag}.dwg")
    tmp_out = os.path.join(out_dir, f"_out_{tag}.dxf")
    for f in (tmp_in, tmp_out):
        if os.path.exists(f):
            os.remove(f)
    try:
        shutil.copyfile(path, tmp_in)
    except PermissionError:
        if is_efs(path):
            raise PermissionError(f"암호화(EFS)된 파일이라 읽을 수 없습니다: {path}\n  → 이 파일은 다른 PC/계정에서 암호화되었습니다. 권한을 줘도 열리지 않습니다. "
                                  "암호화한 PC에서 파일 속성 → 고급 → '데이터 보호를 위해 내용 암호화'를 해제한 뒤 다시 복사해 오세요.")
        raise PermissionError(f"읽기 권한이 없는 파일입니다: {path}\n  → 탐색기에서 폴더 속성 → 보안 → 현재 사용자에게 읽기 권한을 주거나, "
                              f"관리자 명령창에서  takeown /f \"{os.path.dirname(path)}\" /r /d y  와  "
                              f"icacls \"{os.path.dirname(path)}\" /grant *S-1-5-32-545:(OI)(CI)F /T /C  를 실행한 뒤 다시 돌리세요.")
    try:
        sha = convstore.content(tmp_in)         # 원본이 그 사이 바뀌어도 열쇠는 변환한 내용의 것
        procs = procs or convstore.Procs()
        msg = []
        best = None            # (정상 여부, 크기, 임시파일, 설명, 몇 번째 변환기, 종료코드)
        for k, e in enumerate(exes):
            cand = tmp_out + f".{k}"
            if os.path.exists(cand):
                os.remove(cand)
            r = procs.run([e, "-y", "-o", cand, tmp_in], timeout=900)
            if os.path.exists(cand) and os.path.getsize(cand) > 1000:
                ok, why = dxf_health(cand)
                if best is None or (ok, os.path.getsize(cand)) > (best[0], best[1]):
                    if best:
                        os.remove(best[2])
                    best = (ok, os.path.getsize(cand), cand, why, k, r.returncode)
                else:
                    os.remove(cand)
                if ok:
                    break              # 온전한 결과가 나오면 다음 변환기는 안 돌린다
            else:
                msg = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-3:]
                if os.path.exists(cand):
                    os.remove(cand)
        if best is None:
            raise RuntimeError(f"DWG 변환 실패: {path}" + (" / " + " | ".join(msg) if msg else "") +
                               "\n  → CAD에서 DXF(2013 이하)로 저장한 파일을 넣어 보세요.")
    finally:
        if os.path.exists(tmp_in):
            os.remove(tmp_in)
    return best + (sha,)


def _prefetch_one(exes):
    """동시 변환 한 건: 보관함에 있으면 복사, 없으면 변환. (DXF, 원본 내용 검산값). 깨끗하지 않으면 임시 폴더를 비우고 None."""
    import shutil
    from takeoff import memgate
    turn = memgate.Turn(convstore.workers())
    procs = convstore.Procs()

    def convert(src, work_dir):
        os.makedirs(work_dir, exist_ok=True)
        out = os.path.join(work_dir, "o.dxf")
        sha = convstore.content(src)
        if convstore.restore(convstore.key_for(sha, exes), out):
            return out, sha
        with turn.take((100 << 20) + 20 * os.path.getsize(src), lambda: procs.stopped):      # 변환기는 DWG 크기의 12~17배를 쓴다(실측)
            ok, _, cand, _, k, rc, sha = _convert_raw(src, exes, work_dir, procs)
        if not ok or k or rc:
            return None
        convstore.put(convstore.key_for(sha, exes), cand)
        return cand, sha

    def one(src, work_dir):
        res = None
        try:
            res = convert(src, work_dir)
        finally:
            if res is None:
                shutil.rmtree(work_dir, ignore_errors=True)
        return res
    one.procs = procs
    return one


def convert_dwg(path, out_dir=None, ready=None, on_reuse=None):
    """DWG → DXF. 변환기(dwg2dxf.exe)는 한글 경로를 못 여는 일이 있어(Windows, READ ERROR 0x1000)
    영문 임시 이름으로 복사해 변환한 뒤 결과를 원래 이름으로 돌려 놓는다.
    v69: ready = 미리 변환해 둔 것을 내주는 함수, on_reuse = 보관함에서 되살렸을 때 부를 함수."""
    exe = find_converter()
    out_dir = out_dir or os.path.join(os.getcwd(), "dxf_cache")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, os.path.splitext(os.path.basename(path))[0] + ".dxf")
    if os.path.exists(out):
        os.remove(out)                      # 같은 이름의 예전 변환 결과를 쓰지 않도록
    made = ready(path) if ready else None
    if made and made[1] and convstore.content(path) == made[1]:      # 미리 변환한 뒤 원본이 바뀌었으면 버린다
        try:
            os.replace(made[0], out)
            return out
        except OSError:
            pass
    exes = converter_list(exe)
    key = convstore.key_of(path, exes)
    if convstore.restore(key, out):
        if on_reuse:
            if key not in convstore.PUT:        # 이번 실행에서 본 도면으로만 넣은 것은 v68 이면 새로 변환했을 것
                on_reuse()
            convstore.PUT.discard(key)
        return out
    from takeoff import memgate
    try:
        size = os.path.getsize(path)
    except Exception:                       # 장부에 적을 어림일 뿐: 못 구해도 변환은 한다
        size = 0
    with memgate.note((100 << 20) + 20 * size):     # 직접 변환도 장부에(기다리지 않는다)
        ok, _, cand, why, k, rc, sha = _convert_raw(path, exes, out_dir)
    if ok and rc == 0 and k == 0:           # 오류 종료·예전 변환기의 결과는 보관하지 않는다. 옮기기 전의 내 임시 결과를 넣는다
        convstore.put(convstore.key_for(sha, exes), cand)
    os.replace(cand, out)
    if on_reuse:                            # xref 로 한 번 거친 것은 다음부터 '재사용'으로 알린다(v68 과 같게)
        convstore.PUT.discard(key)
    if not ok:
        CONVERT_WARNINGS.append(f"{os.path.basename(path)}: 변환 결과가 잘린 것으로 보임({why}) → 이 파일의 도면 일부가 빠졌을 수 있음")
    return out


RULES_META_SKIP = {"견적서", "문번호대조", "층자리"}     # v43: 견적서 초안 설정은 물량 엑셀 정보 시트에 적지 않는다(물량 엑셀은 v42 와 같게). v65: 문 번호 대조 스위치도(쓰인 현장은 문번호_대조 시트로 안다)


def make_estimate_draft(xlsx, log=print):
    """v43: 저장된 물량 엑셀을 읽어 같은 폴더에 '<이름>_견적서_초안.xlsx' 를 만든다(takeoff/estimate_out.py).
    실패해도 물량 엑셀·PDF·로그는 그대로 두고 실패 사유만 로그와 끝 안내에 남긴다. 있던 초안은 덮어쓰지 않는다."""
    try:
        from takeoff.estimate_out import build_estimate, load_rules as _er
        res = build_estimate(xlsx, rules=_er(RULES_PATH))
        st = res["stats"]
        line = (f"견적서 초안: {os.path.basename(res['path'])} — 초안 · 단가 미입력 · 확인 필요 {st['본문 확인 필요']}줄 / "
                f"수량 미정 {st['수량 미정']}줄 (본문 밖 후보 {st['본문 밖 후보']}건)")
        log(line)
        if res["renamed"]:
            log(f"  같은 이름의 초안({os.path.basename(res['wanted'])})이 이미 있어 덮어쓰지 않고 새 이름으로 저장했습니다.")
        info = {"초안": res["path"], "안내": line, "새이름": res["renamed"]}
    except Exception as ex:
        msg = str(ex).splitlines()[0] if str(ex) else type(ex).__name__
        line = f"견적서 초안을 만들지 못했습니다(물량 엑셀은 정상): {type(ex).__name__}: {msg}"
        log("주의: " + line)
        info = {"초안": None, "안내": line, "새이름": False}
    RUN_INFO["견적서"] = info
    return info


def rules_meta(rules):
    """결과 '정보' 시트에 적을 규칙 목록. 견적에 맞춘 값은 그대로 드러나게 둔다."""
    out = {}
    for k, v in rules.items():
        if not isinstance(v, dict) or k in RULES_META_SKIP:
            continue
        if k == "자료추정":
            # v44: 꺼져 있으면 적지 않는다(물량 엑셀이 v43 과 같게). 켜져 있으면 항목별 켜짐과 기준값만 짧게
            if not v.get("사용"):
                continue
            parts = []
            for a, b in v.items():
                if a.startswith("_") or not isinstance(b, dict):
                    continue
                vals = ", ".join(f"{x}={y}" for x, y in b.items() if not x.startswith("_") and x not in ("근거", "사용"))
                parts.append(f"{a}: {'켜짐' if b.get('사용', True) else '꺼짐'}" + (f"({vals})" if vals else ""))
            out["규칙·자료추정"] = " / ".join(parts) + f"  ({v.get('_출처', '')})"
            continue
        src = v.get("_출처", "")
        vals = ", ".join(f"{a}={b}" for a, b in v.items() if not a.startswith("_") and a != "단위")
        tag = "[맞춤값] " if "맞춤" in src else ""
        out[f"규칙·{k}"] = f"{tag}{vals}" + (f"  ({src})" if src else "")
    return out


SKIP_FILE = re.compile(r"xref|x-ref|구조|전기|설비|기계|토목|조경|가시설|흙막이|정화조|소방|내진|표지|개요|배치도|산출근거|조권|plot", re.I)


# 제외 낱말이 들어 있어도 빼지 않는 파일: 계단(핸드레일 산출에 필요: 'A-705 기계실 및 계단실 단면도'), 창호
KEEP_FILE = re.compile(r"계단|창호", re.I)


def _start_prefetch(files, out_dir):
    """DWG 가 둘 이상이면 동시 변환을 시작한다. 안 되면 None(하나씩)."""
    try:
        dwgs = [f for f in files if f.lower().endswith(".dwg")]
        n = convstore.workers()
        if n < 2 or len(dwgs) < 2 or not convstore.enabled():     # 원본 확인 검산이 없으면 넘길 수 없다
            return None
        return convstore.Prefetch(dwgs, out_dir, _prefetch_one(converter_list(find_converter())), n)
    except Exception:
        return None


def prepare_folder(folder, log=print):
    """폴더 안 DWG/DXF를 모아 DXF 폴더로 만든다 (DWG는 변환). 구조·설비 등 비건축 파일은 제외."""
    out_dir = cache_dir_for(folder)
    n, skipped = 0, []
    sources = {}          # 변환된 DXF 이름 → 원본 파일 이름·수정일 (같은 도면이 여러 파일에 있을 때 최신본을 고르는 데 쓴다)
    # 하위 폴더까지 본다(3단계). 구조·전기·설비 같은 비건축 폴더/파일은 이름으로 뺀다
    files = []
    base_depth = folder.rstrip("/\\").count(os.sep)
    for dp, dn, fns in os.walk(folder):
        dn[:] = sorted(d for d in dn if not SKIP_FILE.search(d) and not d.startswith(("_", ".")) and dp.count(os.sep) - base_depth < 3)
        for fn in sorted(fns):
            if fn.lower().endswith((".dwg", ".dxf")):
                if SKIP_FILE.search(fn) and not KEEP_FILE.search(fn):
                    SKIPPED_FILES.append(fn)
                else:
                    files.append(os.path.join(dp, fn))
    if SKIPPED_FILES:
        log(f"이름으로 건축 도면이 아니라고 보고 뺀 파일 {len(SKIPPED_FILES)}개: " + ", ".join(SKIPPED_FILES[:8]) + (" …" if len(SKIPPED_FILES) > 8 else "")
            + "  (창호가 든 파일이 빠졌으면 파일 이름에서 구조/설비/개요 같은 낱말을 빼고 다시 돌리세요)")
    if any(os.path.dirname(f) != folder for f in files):
        log("하위 폴더의 도면도 함께 봅니다: " + ", ".join(sorted({os.path.relpath(os.path.dirname(f), folder) for f in files if os.path.dirname(f) != folder})[:6]))
    seen_names = set()
    pre = _start_prefetch(files, out_dir)      # v69: DWG 를 미리 동시에 변환. 아래 반복의 순서·로그는 그대로
    try:
        for src in files:
            fn = os.path.basename(src)
            if fn in seen_names:                      # 하위 폴더에 같은 이름이 있으면 폴더 이름을 붙여 구분
                fn = os.path.basename(os.path.dirname(src)) + "_" + fn
            seen_names.add(fn)
            low = fn.lower()
            try:
                if low.endswith(".dwg"):
                    log(f"DWG → DXF 변환: {fn}")
                    out = convert_dwg(src, out_dir, ready=pre.ready if pre else None)
                    want = os.path.join(out_dir, os.path.splitext(fn)[0] + ".dxf")
                    if os.path.abspath(out) != os.path.abspath(want):
                        os.replace(out, want)
                else:
                    import shutil
                    shutil.copy(src, os.path.join(out_dir, fn))
                try:
                    sources[os.path.splitext(fn)[0] + ".dxf"] = {"원본": fn, "수정일": os.path.getmtime(src)}
                except OSError:
                    pass
                n += 1
            except PermissionError:
                if is_efs(src):
                    log(f"  !! 암호화(EFS)된 파일 → 건너뜀: {fn}  (암호화한 PC에서 암호화를 풀고 다시 복사해야 합니다)")
                    skipped.append(fn + " (암호화)")
                else:
                    log(f"  !! 읽기 권한 없음 → 건너뜀: {fn}")
                    skipped.append(fn + " (권한)")
            except Exception as ex:
                log(f"  !! 변환 실패 → 건너뜀: {fn} ({str(ex).splitlines()[0][:80]})")
                skipped.append(fn + " (변환 실패)")
    finally:
        if pre:
            pre.close()
    try:
        import json as _json
        with open(os.path.join(out_dir, "_sources.json"), "w", encoding="utf-8") as fp:
            _json.dump(sources, fp, ensure_ascii=False)
    except OSError:
        pass
    if skipped:
        log(f"건너뛴 파일 {len(skipped)}개: " + ", ".join(skipped))
    if not n:
        if skipped and all("암호화" in x for x in skipped):
            raise RuntimeError("폴더의 도면이 모두 암호화(EFS)되어 읽을 수 없습니다. 암호화한 PC에서 폴더 속성 → 고급 → '내용 암호화'를 해제한 뒤 다시 복사해 오세요.")
        if skipped and all("권한" in x for x in skipped):
            raise RuntimeError("폴더의 DWG 파일을 하나도 읽을 수 없습니다 (Windows 폴더 권한). 폴더 속성 → 보안에서 현재 사용자에게 읽기 권한을 주거나 "
                               "관리자 명령창에서  takeown /f \"" + folder + "\" /r /d y  와  icacls \"" + folder + "\" /grant *S-1-5-32-545:(OI)(CI)F /T /C  를 실행한 뒤 다시 돌리세요.")
        raise RuntimeError("폴더에 읽을 수 있는 DWG/DXF 파일이 없습니다: " + folder)
    return out_dir


def self_checks(items, plan_counts, fq):
    """도면 안 정보만으로 하는 상식·모순 검사 → 사람이 먼저 볼 줄 목록"""
    out = []
    real = [it for it in items if it.sheet != "(평면도에만)"]
    # 크기 상식 범위
    odd = []
    for it in real:
        w, h = it.width, it.height
        if not (w and h):
            continue
        big_ok = it.type in ("CW", "ACW", "SCW", "AW", "SSW", "FSW", "PW", "SSD", "FSS", "FST", "SST")
        if w < 300 or h < 300 or h > (60000 if big_ok else 6000) or w > (60000 if big_ok else 12000):
            odd.append(f"{it.code} {w}×{h}")
    if odd:
        out.append(f"크기가 상식 범위를 벗어난 부호 {len(odd)}개: " + ", ".join(odd) + " → 일람표와 대조")
    nosz = [it.code for it in real if not (it.width and it.height)]
    if nosz:
        out.append(f"크기를 못 읽은 부호 {len(nosz)}개: " + ", ".join(nosz))
    # v42: 일람표 그림에 빈 구간을 두고 떨어진 창틀 조각이 있어 규격이 일부만 반영된 부호 (크기는 그대로, 질문모음 58)
    part = [it.code for it in real if any("창틀 조각" in n and "일부만 반영" in n for n in (it.notes or []))]
    if part:
        out.append(f"규격에 창틀 일부만 반영된 부호 {len(part)}개: " + ", ".join(part)
                   + " → 창호물량 메모 칸 (떨어진 창틀 조각을 한 줄로 합칠지 따로 낼지 확인)")
    noq = [c for c, v in fq.items() if v[0] is None]
    if noq:
        out.append(f"수량을 정하지 못한 부호 {len(noq)}개: " + ", ".join(sorted(noq)))
    # 일람표 수량 vs 평면도 집계
    from takeoff.notices import count_diff_line        # v63 ③: 전부 적고, 쓴 수량이 일람표와 다른 부호를 앞에
    diff = count_diff_line(fq)
    if diff:
        out.append(diff)
    # v35 HEAD_QTY_TABLE: 일람표 머리 층별 수량표(비교 전용)와 평면도 태그 수가 다른 부호 (채택 수량은 평면도 기준 그대로)
    from takeoff.report import head_mismatch, HEAD_CMP
    if HEAD_CMP:
        used = set(getattr(plan_counts, "used_floors", []) or [])
        hd = sorted(it.code for it in items if head_mismatch(it, plan_counts.get(it.code, {}), used))
        if hd:
            out.append(f"일람표 머리 층별 수량표와 평면도 태그 수가 다른 부호 {len(hd)}개: " + ", ".join(hd)
                       + " → 교차검증 시트 (수량은 평면도에서 센 값)")
        iss = sorted(it.code for it in items if getattr(it, "head_qty_issue", None))
        if iss:
            out.append(f"일람표 층별 수량표를 어느 부호 것인지 또는 값을 확실히 읽지 못한 부호 {len(iss)}개: " + ", ".join(iss)
                       + " → 교차검증 시트 메모")
    only_plan = sorted(it.code for it in items if it.sheet == "(평면도에만)")
    if only_plan:
        out.append(f"평면도에는 있는데 일람표에 없는 부호 {len(only_plan)}개: " + ", ".join(only_plan))
    zero = sorted(it.code for it in real if it.code in fq and fq[it.code][2] is not None and fq[it.code][2] > 0 and fq[it.code][3] == 0)
    # 층: 평면도 제목에서 읽은 층 가운데 빠진 층(예: 1F·2F·4F 만 있고 3F 없음)
    try:
        from takeoff.tags import floor_sort_key
        fl = sorted({f for f in (getattr(plan_counts, "all_floors", []) or []) if re.fullmatch(r"\d+F", f)}, key=lambda f: int(f[:-1]))
        if len(fl) >= 2:
            nums = [int(f[:-1]) for f in fl]
            miss = [f"{n}F" for n in range(nums[0], nums[-1] + 1) if n not in nums]
            if miss:
                out.append(f"평면도가 없는 층: {', '.join(miss[:10])}{' …' if len(miss) > 10 else ''} (제목에서 읽은 층 {fl[0]}~{fl[-1]} 사이) → 그 층 수량이 빠졌을 수 있음")
        allf, used = set(getattr(plan_counts, "all_floors", []) or []), set(getattr(plan_counts, "used_floors", []) or [])
        unused = sorted(allf - used, key=floor_sort_key)
        if used and unused:
            out.append(f"부호를 센 평면도가 없는 층: {', '.join(unused[:12])}{' …' if len(unused) > 12 else ''} (그 층 평면도에 창호 부호가 없거나 못 읽음)")
    except Exception:
        pass
    return out


STEP_FAILED = re.compile(r"!!.*실패(?!\s*→ 건너뜀)|v67 판독 오류 →")      # v68: 안쪽 단계가 오류로 건너뛰어진 로그 줄(파일을 못 읽은 것은 다른 알림이 있다)


def step_watch(log):
    """v68: 로그를 그대로 내보내면서, 안쪽 단계가 오류로 건너뛰어진 줄을 모은다(로그에만 남아 결과에서 안 보이던 것). 반환 (로그 함수, 모은 목록)."""
    failed = []

    def out(*a, **k):
        t = " ".join(str(x) for x in a).strip()
        if STEP_FAILED.search(t):
            failed.append(t.lstrip("! ").strip())
        return log(*a, **k)
    return out, failed


def run_cad(path, estimate=None, out=None, log=print):
    from takeoff.pipeline_dxf import run_dxf, final_quantities
    log, step_failed = step_watch(log)
    src = path.rstrip("/\\")                     # 결과 파일 이름의 기준은 사용자가 넣은 원본(DWG/폴더)
    # 외부참조(xref) 파일은 입력 폴더(또는 입력 파일의 폴더)와 그 위 폴더까지 뒤져 찾는다
    from takeoff import dxf_source as _ds
    base_dir = src if os.path.isdir(src) else os.path.dirname(os.path.abspath(src))
    _ds.XREF_DIRS = [base_dir, os.path.dirname(base_dir.rstrip("/\\"))]
    _ds.XREF_CONVERT = lambda f, out_dir: convert_xref_cached(f, out_dir)
    _ds.XREF_LOG = log
    stage("변환")
    if os.path.isdir(path):
        path = prepare_folder(path, log=log)
    elif path.lower().endswith(".dwg"):
        log("DWG → DXF 변환 중...")
        path = convert_dwg(path, cache_dir_for(path))
    stage("분석")
    for w in CACHE_NOTES:
        log(w)
    for w in CONVERT_WARNINGS:
        log("  !! " + w)
    from takeoff.derived import compute, load_rules
    from takeoff.metal import hw_v67 as _hw67
    rules = load_rules(RULES_PATH)
    from takeoff import sheets67 as _s67
    _s67.configure(rules)                         # v67 (a): rules.json '도면장' 스위치
    from takeoff import frames_v70
    frames_v70.configure(rules)                   # v70: rules.json '도곽' 스위치
    from takeoff import floors68 as _f68
    _f68.configure(rules)                         # v68: rules.json '층자리' 스위치
    from takeoff import wallword
    wallword.configure(rules)                     # v68 q2: 창틀 없는 구간을 기둥이라 단정하는 글 고쳐 적기
    from takeoff import pipeline_dxf as _pl
    _pl.DUP_RULES.clear(); _pl.DUP_RULES.update(rules.get("부호짝") or {})      # v68 P3
    from takeoff import silent_drop as _sdrop
    _sdrop.configure(rules)                       # v68 b1: rules.json '빠진종류'
    frames, kinds, items, plan_counts, used = run_dxf(path, log=log, tag_rules=rules.get("창호부호"), sched_rules=rules.get("일람표칸"))
    # v65 나: 문일람표 번호와 창호 부호로 두 번 센 문인지 도면으로 읽어 둔다(수량은 맨 끝 dup_doors.apply 에서). 메모가 붙기 전에 읽는다
    from takeoff import dup_doors
    _dup = dup_doors.read(frames, items, plan_counts, rules, log=log)
    try:                                          # v68 P3: 문일람표 '창호입면도참조' 문 수
        from takeoff import pairing as _pr
        _pr.add_ref_doors(_dup, items, plan_counts, rules, log=log)
    except Exception as ex:
        log(f"문일람표 참조 문 반영 실패(앞 버전대로 둠): {type(ex).__name__} {ex}")
    try:
        # v67: 일람표 한 칸에 내창·외창 그림을 나란히 그려 폭이 두 배로 읽힌 창의 폭을 한 벌로 고친다(그림으로 확인된 칸만)
        from takeoff import inout_pair as _iop
        _iop.apply(items, rules, log=log)
    except Exception as ex:
        log(f"나란한 내창·외창 그림 확인 실패(이 단계만 건너뜀): {type(ex).__name__} {ex}")
    if XREF_REUSED:
        log(f"xref 변환 재사용 {len(XREF_REUSED)}개 (원본이 바뀌지 않아 예전 변환을 씀)")
    stage("집계·보고")
    if CONVERT_WARNINGS:
        plan_counts.diagnosis = list(getattr(plan_counts, "diagnosis", [])) + ["변환: " + w for w in CONVERT_WARNINGS]
    if SKIPPED_FILES:
        plan_counts.diagnosis = list(getattr(plan_counts, "diagnosis", [])) + [
            f"이름으로 뺀 파일 {len(SKIPPED_FILES)}개(구조·설비·개요 등): " + ", ".join(SKIPPED_FILES[:12]) + (" …" if len(SKIPPED_FILES) > 12 else "")]
    fq = final_quantities(items, plan_counts, rules)
    try:
        from takeoff import size_b68 as _sb
        _sb.confirm_twins(items, plan_counts, log=log)     # v68 q2: 띄어 그린 같은 틀 2개 = 평면도 부호 2개 → 한 틀의 폭
    except Exception as ex:
        log(f"띄어 그린 틀 폭 확정 실패(이 단계만 건너뜀): {type(ex).__name__} {ex}")
    # 평면도(창호평면도·안내도)에만 있고 일람표에 없는 부호도 결과에 올린다 (일람표 누락이거나 삭제된 부호 → 확인 필요)
    from takeoff.schedule import ScheduleItem
    have = {it.code for it in items}
    size_q = (getattr(plan_counts, "size_units", None) or {}).get("qty", {})      # v68 크기부호
    for code in sorted((set(plan_counts) | set(size_q)) - have):
        n = sum(plan_counts.get(code, {}).values())
        if code in size_q:
            from takeoff.sizecode import parse_code
            typ, w, h = parse_code(code)
            it = ScheduleItem(code=code, type=typ, number=code[len(typ) + 1:], name="", location="", width=w, height=h,
                              sheet="(평면도에만)")
            it.building = None
            it.notes.append("일람표에 없는 부호: 단위세대 평면도에만 있음. 크기는 부호 숫자 ×100 → 확인")
            items.append(it)
            plan_counts.diagnosis.append(f"{code}: 일람표에 없고 단위세대 평면도에만 있음")
            continue
        if not n:
            continue
        from takeoff.buildings import split as bsplit
        bname, bare = bsplit(code)
        typ = bare.split("-")[0]
        it = ScheduleItem(code=code, type=typ, number=bare[len(typ) + 1:], name="", location="", width=None, height=None,
                          sheet="(평면도에만)")
        it.building = bname or None
        if code in (getattr(plan_counts, "silent_rows", None) or ()):      # v68 b1
            it.notes.append(f"크기 없음: 일람표에서 {typ} 종류를 하나도 못 읽음 — 수량은 창호평면도에서 센 값")
        it.notes.append(f"일람표에 없는 부호: 평면도 태그 {n}개 (" +
                        ", ".join(f"{f} {q}" for f, q in sorted(plan_counts[code].items())) + ") → 일람표 누락인지 확인 필요")
        items.append(it)
        plan_counts.diagnosis.append(f"{code}: 일람표에 없고 평면도에만 {n}개")
    for it in items:
        q, basis, sq, pq = fq.get(it.code, (None, "", None, None))
        fr_ = (getattr(plan_counts, "floor_rule", None) or {}).get(it.code)
        if fr_:
            basis = f"{basis} [{fr_}]"
        if sq is not None and pq is not None and sq != pq:
            it.notes.append(f"일람표 {sq:g} / 평면도 {pq:g} 불일치")
        it.notes.append(f"수량 근거: {basis}")
        it.sched_qty = it.qty                      # 일람표에 적힌 원래 수량 (교차검증 시트용)
        if it.sched_qty is None and getattr(it, "label_qty", None) is not None:
            # v46 (3): '수 량'/'합 계' 라벨 옆 맨숫자. 비교 전용 — 채택 수량(q)은 이미 정해졌고 바꾸지 않는다
            it.sched_qty = it.label_qty
            it.sched_qty_cmp_only = True
            if pq is not None and pq != it.label_qty:
                it.notes.append(f"일람표 {it.label_qty_raw} / 평면도 {pq:g} 불일치 (일람표 개수는 비교 전용)")
        it.qty_basis = basis
        it.qty = q
        # 일람표에 층별표가 없고 평면도 집계를 채택했으면 층별 칸을 평면도 집계로 채운다 (층 열이 비지 않도록)
        if not any(k != "계" for k in it.qty_by_floor):
            per = plan_counts.get(it.code)
            # 평면도 집계를 채택했거나, 일람표 수량과 평면도 합계가 같을 때(층별 분포를 그대로 믿을 수 있을 때)
            # v41: 다층 연속창호를 입면도 수로 채택한 줄도 부호가 찍힌 층은 평면도 원관측이다 (L현장 AW-23: v38 부터 층별 칸이 비었음)
            if per and (basis.startswith("평면도") or basis.startswith("다층 연속창호: 평면도") or (q is not None and abs(sum(per.values()) - q) < 1e-6)):
                it.qty_by_floor = dict(sorted(per.items(), key=lambda kv: _floor_sort_key(kv[0])))
                it.qty_by_floor["계"] = q
        if getattr(it, "spec_text", "") and not it.frame:
            it.frame = it.spec_text
    est = None
    if estimate:
        from takeoff.estimate import read_estimate
        from takeoff.buildings import building_of
        est = read_estimate(estimate)
        if any(getattr(it, "building", None) for it in items):
            for e in est:
                e.building = building_of(e.section) or building_of(e.name)      # 견적서가 동별 구분으로 나뉜 경우
        log(f"견적서 항목 {len(est)}개 읽음")
    out = out or re.sub(r"\.(dxf|dwg)$", "", src, flags=re.I) + "_창호물량.xlsx"
    meta = {
        "도면": src, "견적서": estimate or "-",
        "생성일시": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "프로그램 버전": VERSION,
        "진단": " / ".join(getattr(plan_counts, "diagnosis", [])) or "정상",
        "일람표 도곽": ", ".join(f"{f.index}:{f.title}" for f in kinds["schedule"]),
        "사용한 평면도": "; ".join(used),
        "수량 규칙": "수량의 기준은 평면도 부호 집계(회사 기준 2026-11-14). 일람표 개수와 다르면 평면도 값을 쓰고 표시한다 "
                   "(평면도 집계가 일람표와 절반도 안 맞거나 일부 층만 있어 집계 자체가 성립하지 않을 때만 일람표). 여러 층 대표 도면은 층수 곱, "
                   "평면도에 찍힌 부호는 자리마다 센다. 외부창은 입면도 모양 일치 수를 참고로 함께 적는다. "
                   "다른 쪽 값은 교차검증 시트에 남는다. rules.json '수량우선'을 '일람표'로 바꾸면 항상 일람표. "
                   f"높이 {rules['다층창호']['높이기준_mm']}mm 이상 창호·커튼월이 여러 층에 표기되면 한 덩어리로 보고 층당 최대 개수 채택",
        "치수 규칙": "CAD 치수 객체의 측정값 사용. 가로는 30mm 이하 여유치수로 둘러싸인 값 우선, "
                   "세로는 창틀 선이 실제로 덮는 치수만(창대·벽 구간 제외)",
    }
    meta.update(rules_meta(rules))
    # v44 2단계(질문모음 57·58): 조각으로 나뉜 창의 조각 규격(계단 모양 띠, 떨어진 창틀 조각만). 끄면 칸이 생기지 않는다
    try:
        from takeoff import pieces as _pc
        _pfail = []                               # v68 n14: 칸마다 끝내고, 멈춘 칸만 되돌려 알린다
        meta["_pieces"] = _pc.apply(items, rules.get("자료추정"), failed=_pfail)
        # v59 (나): 펼친 그림의 창틀 없는 구간(X표)을 뺀 조각(세 번째 출처). rules '일람표칸'.'창틀없는구간제외' 로 끔
        _fl = _pc.apply_frameless(items, rules, failed=_pfail)
        if _fl:
            meta["_pieces"] = (meta["_pieces"] or []) + _fl
            log("창틀 없는 구간(X표) 제외: " + ", ".join(f"{it.code} {it.pieces['spec']}" for it in _fl))
        if meta["_pieces"]:
            log("조각 규격: " + ", ".join(f"{it.code} {it.pieces['spec']}" for it in meta["_pieces"]))
        for it, ex in _pfail:
            log(f"  !! 조각 규격 만들기 실패: {it.code} → 이 부호만 폭×높이 ({type(ex).__name__} {ex})")
    except Exception as ex:
        log(f"  !! 조각 규격 만들기 실패: {ex}")
    # 현장 신뢰도: 처음 보는 양식이면 결과 맨 앞 시트에 경고
    try:
        from takeoff.confidence import assess
        from takeoff.report import match_estimate
        matched = match_estimate(items, est)[0] if est else None
        fm = next((d[len("도곽: "):] for d in getattr(plan_counts, "diagnosis", []) if d.startswith("도곽: ")), "")
        grade, reasons = assess(items, plan_counts, kinds, fq, est, matched, fm)
        meta["_confidence"] = (grade, reasons)
        meta["현장 신뢰도"] = grade + " — " + "; ".join(reasons)
        # 화면 로그에는 금속 검사까지 끝난 뒤의 최종 등급을 한 번만 찍는다 (앞서는 여기서 찍은 '높음'과 실행기록의 '보통'이 달랐다)
    except Exception as ex:
        log(f"신뢰도 계산 실패: {ex}")
        # v68 n14: 등급을 못 매겨도 확인사항 시트는 만든다
        meta["_confidence"] = ("판정하지 못함", [f"신뢰도 계산이 오류로 멈춤({type(ex).__name__} {ex}) → 등급 없이 확인사항만 냄"])
        meta["현장 신뢰도"] = "판정하지 못함"
    # 견적서 없이 스스로 거르는 검사: 도면 안 정보끼리 안 맞는 것을 모아 확인사항 맨 위에 보여 준다
    checks = []
    try:
        checks += self_checks(items, plan_counts, fq)
        checks += [f"{it.code} {msg}" for it in items for msg in it.notes
                   if msg.startswith(("그림 축척을 확인하지 못해 창틀 선", "창틀 선과 치수 대조 불가"))
                   or msg in (getattr(it, "pieces", None) or {}).get("frame_checks", ())]
    except Exception as ex:
        log(f"자체 검사 실패: {ex}")
    try:
        # v67 (a): 도면 장 점검 글(범례 견본, X2 후보, 제목 없는 장의 부호, 평면도 부호 0, 지운 칸, 평면도에서 못 찾아 일람표 개수로 낸 창)을 맨 위에
        checks[0:0] = _s67.top_checks(items, plan_counts, fq, log=log)
    except Exception as ex:
        log(f"도면 장 점검 글 만들기 실패: {ex}")
    # v68: 부호로 못 읽은 일람표 칸이 여럿 → 맨 위
    miss_ = getattr(plan_counts, "unread_codes", None)
    if miss_:
        checks.insert(0, f"일람표의 부호 자리에 글이 있는데 부호로 못 읽은 것 {len(miss_)}개 → 그 창호가 통째로 빠졌을 수 있음: "
                      + ", ".join(miss_[:20]) + (" …" if len(miss_) > 20 else ""))
    # 폴더 입력에서 읽지 못한 DXF: 도곽이 통째로 빠져도 나머지 숫자는 그럴듯하므로 맨 위에 올린다 (v26)
    unread = list(getattr(plan_counts, "unread_files", None) or [])
    if unread:
        checks.insert(0, f"읽지 못한 도면 파일 {len(unread)}개 → 결과가 빠졌을 수 있음: " + ", ".join(unread[:6]) + (" …" if len(unread) > 6 else ""))
    # v38: 파일은 읽었는데 최종 도곽이 0장인 파일은 산출에서 통째로 빠진다 → 이름·글자 수로 거르지 않고 모두 알린다 (읽지 못한 파일과 겹치지 않게)
    try:
        if os.path.isdir(path):
            got_ = {getattr(f, "file", "") for f in frames}
            all_ = sorted(f for f in os.listdir(path) if f.lower().endswith(".dxf") and "._eof" not in f and not f.startswith("_"))
            zero_ = [f for f in all_ if f not in got_ and f not in set(unread)]
            plan_counts.zero_frame_files = zero_
            if zero_:
                names_ = [os.path.splitext(f)[0] for f in zero_]
                checks.insert(1 if unread else 0, f"도곽을 찾지 못해 산출에서 빠진 도면 파일 {len(zero_)}개 ({', '.join(names_)}) → 그 파일의 글·부호·선은 결과에 없음, 도면을 확인")
                log(f"도곽을 찾지 못해 산출에서 빠진 도면 파일 {len(zero_)}개: " + ", ".join(names_))
    except Exception as ex:
        log(f"도곽 0장 파일 검사 실패: {ex}")
    # v46 (1): 평면도로 분류됐는데 제목에서 층을 못 읽은 장 → 층별 수량 집계에서 조용히 빠지므로 맨 위(읽지 못한 파일·도곽 0장 파일 다음)에 올린다
    fless = list(getattr(plan_counts, "floorless_plans", None) or [])
    if fless:
        pos_ = (1 if unread else 0) + (1 if getattr(plan_counts, "zero_frame_files", None) else 0)
        desc_ = []
        for t_, i_, file_, n_, note_ in fless:
            d_ = f"'{t_ or '(제목 없음)'}'(도곽 {i_}" + (f", {os.path.splitext(file_)[0]}" if file_ else "") + ")"
            if n_:
                d_ += f" 부호 {n_}개"
            if note_:
                d_ += f" [{note_}]"
            desc_.append(d_)
        checks.insert(pos_, f"평면도로 분류됐는데 제목에서 층을 못 읽은 장 {len(fless)}장: " + ", ".join(desc_)
                      + " → 층별 수량 집계에 들어가지 않음(세대 타입 평면도로 따로 쓴 장 빼고), 어느 층인지 도면 확인")
        log(f"층을 못 읽은 평면도 {len(fless)}장: " + ", ".join(desc_))
    # v67 b1 (가): 여러 층에 걸친 창으로 셌는데 읽은 높이가 층 수에 못 미치는 부호
    _ss = [it for it in items if getattr(it, "storey_short", None)]
    if _ss:
        checks.append("여러 층에 걸친 창인데 읽은 높이가 층 수에 못 미침 → 일람표 확인: "
                      + ", ".join(f"{it.code}({it.storey_short[0]}개 층, 높이 {it.storey_short[1]:,})" for it in _ss))
    # v68 p2: 글로 적힌 규격과 그림 치수가 다른 부호(값은 글 그대로)
    try:
        from takeoff.size_a68 import differ_checks
        checks += differ_checks(items)
    except Exception as ex:
        log(f"글·그림 크기 표시 실패: {ex}")
    # v59 (나): 창틀 없는 구간(X표)을 뺀 부호와 X표 충돌 부호를 확인사항에
    _flx = [it for it in items if (getattr(it, "pieces", None) or {}).get("frameless")]
    if _flx:
        from takeoff.glass_review import XF_CAULK
        _fla = [it for it in _flx if it.pieces.get("area_on")]
        _flo = [it for it in _flx if not it.pieces.get("area_on")]
        _fmt = lambda lst: ", ".join(f"{it.code}(" + "·".join(f"{int(round(e[4])):,}" for e in sorted(it.frameless['excluded'])) + ")" for it in lst)
        _flb = [it for it in _fla if it.frameless.get("kind") == "빈칸"]      # v68 p2: X표·기둥 글 근거가 아닌 것은 따로
        _fla = [it for it in _fla if it.frameless.get("kind") != "빈칸"]
        if _flb:
            checks.append("일람표 그림에서 하위 치수·유리 표시·창틀 선이 없는 구간을 창호 면적에서 뺀 부호 " + _fmt(_flb)
                          + " — 평면도와 대조하지 않음, 그 자리가 벽·기둥인지 확인. 창호주위코킹·충전을 어떻게 냈는지는 파생물량_부호별 '조각 규격 확인' 칸")
        if _fla:
            _flk = "X표" if all(not it.frameless.get("kind") for it in _fla) else "X표·기둥 글·다른 부호 문 자리"     # v67 b1: X표가 아닌 근거로 뺀 부호가 섞이면 낱말을 넓힌다
            checks.append(f"일람표 그림의 창틀 없는 구간({_flk})을 창호 면적에서 뺀 부호 " + _fmt(_fla)
                          + " — 평면도에서 벽·기둥인지 확인. " + XF_CAULK)
        if _flo:
            # v60 (다)15: '조각규격'.'면적' 을 끄면 창호 면적은 W×H 그대로(제외는 조각 규격 칸 표시만, 유리는 빈칸)
            checks.append("일람표 그림의 창틀 없는 구간(X표)을 조각 규격 칸에만 표시한 부호 " + _fmt(_flo)
                          + " — 'rules 조각규격.면적' 꺼짐: 창호 면적은 제외 전 총폭(W×H) 기준, 유리 면적은 빈칸. 평면도에서 벽·기둥인지 확인")
    _flc = [it for it in items if (getattr(it, "frameless", None) or {}).get("conflict")]
    if _flc:
        from takeoff.glass_review import XF_NOTE, XF_NOTE2
        for _head in (XF_NOTE, XF_NOTE2):        # v60 (나)12: 재료 글 충돌과 부호·지시선·같은 줄 판독 문제를 따로
            _lst = [(it, [v for _, v, w in it.frameless['conflict'] if w.startswith(_head)]) for it in _flc]
            _lst = [(it, vs) for it, vs in _lst if vs]
            if _lst:
                checks.append(f"{_head}: " + ", ".join(f"{it.code}(" + "·".join(f"{int(round(v)):,}" for v in vs) + ")" for it, vs in _lst)
                              + " — 창 크기에서 빼지 않고 포함한 채 둠(유리_확인자리·검토도면)")
    # v59 보완 3: 총폭 ≠ 조각 합 + 뺀 구간 → 조각 규격 없이 후보만
    _flm = [it for it in items if (getattr(it, "frameless", None) or {}).get("mismatch")]
    if _flm:
        checks.append("; ".join(f"{it.code}: {it.frameless['mismatch']}" for it in _flm) + " — 조각 규격을 내지 않음, 창 크기는 총폭 그대로")
    # v60 보완 5: 이어 그린 조각을 한 번만 센 부호는 따로 한 줄(서로 다른 창이면 늘어나는 폭·면적을 숫자로)
    # v62: 같은 원본 그림을 두 번 놓은 것으로 확인된 조각은 이 줄에 넣지 않는다(부호 메모에만)
    _fld = [it for it in items if (getattr(it, "pieces", None) or {}).get("frameless") and (getattr(it, "frameless", None) or {}).get("dup")
            and not it.frameless.get("twice")]
    for it in _fld:
        # 첫 확인사항 시트는 긴 글을 자르므로 늘어날 폭·면적을 앞에 적고, 판독 근거(dup_note)는 뒤에
        _dv = sum(e[4] for e in it.frameless["dup"])
        checks.append(f"{it.code}: 이어 그린 조각 {_dv:,.0f} 을 한 번만 셈(확인) — 두 칸이 서로 다른 창이면 폭 +{_dv:,.0f}, "
                      f"면적 +{_dv * it.height / 1e6:.2f}㎡/개. 평면도에서 같은 모서리인지 확인 (근거: "
                      + (it.frameless.get("dup_note") or "").split(": ", 1)[-1].split(" — ")[0] + ")")
    _ph = [it for it in items if getattr(it, "piece_hold", None)]      # v68 n14
    if _ph:
        checks.append("조각 폭이 지금 크기와 맞지 않아 면적·유리를 비운 부호(합계에 없음) → 도면에서 크기·모양 확인: "
                      + ", ".join(f"{it.code}({it.piece_hold})" for it in _ph))
    meta["_checks"] = checks
    # 철물 2차: 하드웨어 SET 양식(Q현장식·R현장식)을 문 줄 단위로 읽는다. 그 표에 나온 문의 철물은 파생물량(창호일람표 글)에서 빼고 금속물량 '철물' 줄로 낸다
    hw_res = None
    try:
        from takeoff.metal import floor_metal as _fm_hw
        hw_res = _fm_hw.hardware_set_read(frames, plan_counts)
    except Exception as ex:
        log(f"철물(하드웨어 SET) 읽기 실패: {ex}")
        checks.append(f"[금속] 철물(하드웨어 SET) 읽기 실패: {str(ex).splitlines()[0] if str(ex) else type(ex).__name__}")
    meta["_hw_set"] = hw_res
    from takeoff import bigframe_doors as _bf0
    try:
        _dl_rows = _bf0.doorlist_rows(frames)
    except Exception as ex:
        _dl_rows = []                   # 줄을 못 읽음(도어일람표가 없는 None 과 다름): v63 의 보류 풀기를 하지 않는다
        log(f"도어일람표 줄 읽기 실패(유리 보류를 풀지 않음): {ex}")
    from takeoff.glass_review import prepare
    prepare(items, rules, kinds["schedule"], _dl_rows)
    try:
        # v63: 전체 치수 하나가 어긋나 면적을 비웠던 부호. 큰 틀 문짝까지 확인된 때만 유리 범위를 채택한다(아니면 v62 처럼 면적 빈칸)
        from takeoff import held_release as _hr
        if _hr.on(rules):
            _got = _hr.settle(items, fq, _dl_rows, _bf0.hinge_counts(hw_res), rules)
            if _got:
                log("유리 보류를 푼 부호(전체 치수 어긋남): " + ", ".join(f"{it.code} {it.glass_review.extent['total_note']}" for it in _got))
    except Exception as ex:
        log(f"일람표 보류 풀기 실패(유리 면적은 빈칸 그대로): {ex}")
    from takeoff import glass_row
    from takeoff.glass_row import without
    try:
        # v64: 유리 이름을 못 읽은 창만, 일람표의 자기 칸에서 유리 글을 다시 읽는다(it.glass_row). 위 판독(glass_review)이 붙은 부호는 보지 않는다
        glass_row.attach(items, rules)
        try:
            # v67: 자기 칸 글로 겹수를 못 정한 고정창 섞인 이중창의 띠별 겹수를 단면도에서 읽는다(조건을 다 지난 창만, 아니면 앞 값과 표시)
            from takeoff import section_glass as _sg
            _sg.attach(items, frames, plan_counts, rules, log=log)
        except Exception as ex:
            for _it in items:                       # 불러오기부터 실패해도 붙다 만 띠를 지우고 파생물량은 앞 값으로 계산한다
                try:
                    if hasattr(_it, "glass_bands"):
                        del _it.glass_bands
                except Exception:
                    pass
            log(f"단면도 겹수 읽기 실패(이 단계만 건너뜀): {type(ex).__name__} {ex}")
        try:
            from takeoff.metal import hw_v67 as _hw_fill
            _hw_fill.fill_hw_rows(items, rules, log=log)          # v67 x_b: 가로 괘선이 빠진 칸의 '철 물' 글
        except Exception as ex:
            log(f"괘선 없는 철물 칸 읽기 실패(앞 버전대로): {type(ex).__name__} {ex}")
        derived = compute(items, fq, rules, hw_set=hw_res)
    except Exception as ex:
        glass_row.clear(items)
        derived = compute(items, fq, without(rules), hw_set=hw_res)
        log(f"유리 행 다시 읽기 실패(이 단계만 건너뜀, 유리는 앞 버전과 같은 값): {type(ex).__name__} {ex}")
        checks.append(f"유리 행 다시 읽기 실패 — 유리 이름을 못 읽은 창은 빈칸 그대로, 유리가 아닌 부호도 빼지 않음: {str(ex).splitlines()[0] if str(ex) else type(ex).__name__}")
    meta["_rules"] = rules
    try:        # v68 크기부호: 유리가 섞였거나 문 분류라 유리가 빠진 부호를 알린다
        from takeoff import sizecode as _sc
        meta["_size_notes"] = _sc.notices(items, lambda it: fq.get(it.code, (it.qty,))[0], rules["유리"].get("제외종류", []))
        checks[0:0] = meta["_size_notes"]
    except Exception as ex:
        log(f"v68 크기부호 유리 알림 실패: {ex}")
    missing_glass = [it.code for it in items if getattr(it, "glass_review", None)
                     and not any(d.get("유리") for d in derived[1] if d["부호"] == it.code)]
    if missing_glass:
        # v58 (계획 2번 D): 면적 빈칸을 사유별로(유리_확인자리 판정 낱말과 같은 글)
        _by = {}
        for _c in missing_glass:
            _ev = next(it.glass_review for it in items if it.code == _c and getattr(it, "glass_review", None))
            _ext = getattr(_ev, "extent", None)
            _w = "면적 빈칸(유리 범위 미확인)" if _ext is not None and not _ext.get("ok") else (
                 "면적 빈칸(규격·수량)" if _ext is not None else "면적 빈칸")
            _by.setdefault(_w, []).append(_c)
        from takeoff.notices import blank_codes        # v63 ③5: 부호마다 틀 면적(조각 규격이면 조각 합), 큰 것부터
        for _w, _cs in _by.items():
            checks.append(("일람표에 유리 사양이 있으나 면적을 비운 부호 " if _w == "면적 빈칸" else f"일람표에 유리 사양이 있으나 {_w}인 부호 ")
                          + blank_codes(_cs, items)
                          + " — 유리_확인자리와 검토도면 확인")
    metal = None
    try:
        from takeoff.metal.takeoff_metal import window_metal, summary_rows
        from takeoff.metal.dxf_metal import stair_handrail_dxf, keyword_inventory
        wm = window_metal(items, fq, rules)
        from takeoff.metal import dxf_metal as _dm
        n_fl = len(getattr(plan_counts, "all_floors", []) or []) or None
        st = stair_handrail_dxf(frames, rules, n_floors=n_fl)
        plan_counts.stair_rows = st                    # 검토도면에 계단 단면 페이지를 넣기 위해
        # 금속 ⑤ 근거(2026-11-30): 계단 핸드레일 줄의 근거 칸에 그 단면의 난간 원문과 계단판별 난간 레이어 선 검사를 붙인다.
        # 계단의 채택·측수·길이·합계는 바꾸지 않는다(근거 칸 글만 늘어남).
        try:
            from takeoff.metal import evidence as _ev_st
            _lc = _ev_st.stair_layer_check(st, frames)
            _ev_st.stair_rail_notes(st, frames, layer=_lc)
        except Exception as ex:
            log(f"계단 핸드레일 근거(난간 원문·레이어 선) 붙이기 실패: {ex}")
        got = [r for r in st if r["수량"] is not None]
        if got:
            log(f"금속: 계단 핸드레일 {len(got)}개 계단, 합계 {sum(r['수량'] for r in got):.1f}m — " +
                ", ".join(f"{r['규격']} {r['수량']}m" for r in got[:8]) + (" …" if len(got) > 8 else "") + "  (근거는 엑셀 금속물량 시트)")
        for w in _dm.LAST_WARNINGS:
            log("  !! " + w)
        # 금속 경고(계단 수·높이가 도면과 안 맞음)는 '먼저 볼 것'에 올리고 신뢰도를 한 단계 낮춘다. 추정이 섞인 줄은 한 줄로 요약.
        checks += list(_dm.LAST_WARNINGS)
        weak = [r for r in got if re.search(r"규칙값|만 챌판이 읽힘|추정", r["근거"])]
        if meta.get("_confidence"):
            g_, rs_ = meta["_confidence"]
            rs_ = list(rs_)
            if weak:
                rs_.append(f"[금속] 계단 핸드레일 {len(got)}개 중 {len(weak)}개에 추정이 섞임(계단참 규칙값 또는 판 수 추정) → 계단 단면도와 대조: " +
                           ", ".join(f"{r['규격']} {r['수량']}m" for r in weak[:6]) + (" …" if len(weak) > 6 else ""))
            if _dm.LAST_WARNINGS:
                g_ = {"높음": "보통"}.get(g_, g_)          # 금속 경고만으로 '낮음'까지 내리지는 않는다
                rs_.insert(0, f"[금속] 계단 핸드레일이 도면 안의 다른 정보와 안 맞음 {len(_dm.LAST_WARNINGS)}건 (맨 위 '먼저 볼 것')")
            meta["_confidence"] = (g_, rs_)
            meta["현장 신뢰도"] = g_ + " — " + "; ".join(rs_)
        from takeoff.metal.sides import sides
        inv = keyword_inventory(sides(plan_counts), rules)
        # v25 트렌치·재료분리대: 둘을 따로 격리한다 (하나가 실패해도 계단·창호 연계 금속과 다른 하나는 나온다)
        floor_rows, floor_chk = [], []
        from takeoff.metal import floor_metal as _fm
        for _nm, _fn in (("재료분리대", lambda: _fm.divider_rows(frames, plan_counts, items, rules)),
                         ("트렌치", lambda: _fm.trench_rows(frames, plan_counts, rules))):
            try:
                got_ = _fn()
                floor_rows += got_
                floor_chk += [r for r in got_ if "확인 필요" in r["항목"]]
            except Exception as ex:
                log(f"금속 {_nm} 산출 실패: {ex}")
                checks.append(f"[금속] {_nm} 산출 실패: {str(ex).splitlines()[0] if str(ex) else type(ex).__name__}")
        if floor_rows:
            q_ = [r for r in floor_rows if r.get("수량") is not None]
            log(f"금속: 트렌치·재료분리대·집수정 {len(floor_rows)}줄" + (" — " + ", ".join(f"{r['항목']} {r['수량']:g}{r.get('단위') or ''}" for r in q_[:4]) + (" …" if len(q_) > 4 else "") if q_ else " (수량을 낸 줄 없음)")
                + (f", 확인 필요 {len(floor_chk)}줄" if floor_chk else "") + "  (근거는 엑셀 금속물량 시트)")
        if floor_chk:
            checks.append(f"[금속] 트렌치·재료분리대에서 사람이 확인할 줄 {len(floor_chk)}개 — " + ", ".join(r["항목"] for r in floor_chk)
                          + " (금속물량 시트 근거 칸)")
        # v27: 사람이 볼 금속 자리 (엑셀 '금속_확인자리' 시트 + 검토도면 PDF 금속 장)
        try:
            spots_ = list(_fm.LAST_SPOTS.get("재료분리대", [])) + list(_fm.LAST_SPOTS.get("트렌치", []))
        except Exception:
            spots_ = []
        meta["_metal_spots"] = spots_
        plan_counts.metal_spots = spots_
        if spots_:
            n_door = sum(1 for d in spots_ if d.get("구분", "").startswith("재료분리대 문 확정(길이 미산출)"))
            n_mat = sum(1 for d in spots_ if "문 확정(" in d.get("구분", "") and not d.get("구분", "").startswith("재료분리대"))
            n_tr = sum(1 for d in spots_ if d.get("구분", "").startswith("트렌치 후보"))
            n_ok = sum(1 for d in spots_ if d.get("구분", "").startswith("재료분리대 문 확정(길이 산출)"))       # v30: 산식만 보여 주는 자리
            n_ok_chk = sum(1 for d in spots_ if d.get("구분", "").startswith("재료분리대 문 확정(길이 산출, 확인 필요)"))
            n_sump = sum(1 for d in spots_ if d.get("구분", "").startswith("집수정"))          # 집수정 자리는 따로 센다
            checks.append(f"[금속] 길이를 못 낸 재료분리대 문 {n_door}곳·트렌치 후보 {n_tr}곳"
                          + (f"·길이를 냈지만 확인할 재료분리대 문 {n_ok_chk}곳(힌지 없음·못 가림 등)" if n_ok_chk else "")
                          + (f"·집수정 확인 자리 {n_sump}곳" if n_sump else "")
                          + " → 금속_확인자리 시트와 검토도면"
                          + (f" (금속이 아닌 재질(화강석 등) 재료분리대 문 {n_mat}곳 따로" if n_mat else " (")
                          + f"{', ' if n_mat else ''}그 밖의 확인 자리 {len(spots_) - n_door - n_mat - n_tr - n_ok - n_ok_chk - n_sump}곳: 문 확신 못 함·못 찾음·방화문 표시 등"
                          + (f"; 길이를 낸 재료분리대 문 {n_ok}곳은 산식만 표시" if n_ok else "") + ")")
        metal = summary_rows([], [], wm + st + inv + floor_rows, est or [])
        # 철물 2차: 하드웨어 SET 줄(견적과 짝짓지 않음, 수량 None = 확인 필요·후보·못 읽음)
        # v63: 평면도에 틀 하나로 적혀 문 수가 도어일람표와 다르던 큰 틀. 일람표 그림에서 문짝을 모두 확인한 줄만 확정으로 올린다
        if hw_res:
            try:
                from takeoff import bigframe_doors as _bf_hw
                _hd = _bf_hw.hardware_doors(items, _bf_hw.doorlist_rows(frames), hw_res, plan_counts, rules)
                _bf_hw.show_leaves(items, derived[1] if derived else [])          # 파생물량_부호별의 문짝 칸도 확인한 문짝 수로
                _up = [x for x in _hd if x[1]]
                if _hd:
                    log(f"금속: 큰 틀 철물 — 확정으로 올린 부호 {len(_up)}개 {sum(x[3] for x in _up)}짝"
                        + (f"({', '.join(f'{x[0]} {x[3]}' for x in _up)})" if _up else "")
                        + "".join(f" / 그대로 둔 {c}: {w}" for c, ok, w, _ in _hd if not ok))
                _er = [f"{c} {w}" for c, ok, w, _ in _hd if not ok and w.startswith(_bf_hw.HW_ERR)]
                if _er:
                    checks.append("[금속] 큰 틀 철물 확인 실패 — 이 부호의 철물은 확인 필요 그대로(나머지 부호는 정상): " + ", ".join(_er))
            except Exception as ex:
                log(f"금속 큰 틀 철물 확인 실패(확인 필요 그대로 둠): {ex}")
                checks.append(f"[금속] 큰 틀 철물 확인 실패 — 문 수가 다른 부호의 철물은 확인 필요 그대로: {str(ex).splitlines()[0] if str(ex) else type(ex).__name__}")
        _hw67.distribute_sets(hw_res, rules.get("자료추정"), log=log)      # v67: SET 여럿은 도어일람표의 SET 별 문 수로(스위치)
        hw_rows = _fm.hardware_set_rows(hw_res) if hw_res else []
        if hw_rows:
            metal += [(r["구분"], r["항목"], r["규격"], r["단위"], r["수량"], "", None, r["근거"]) for r in hw_rows]
            n_c = sum(1 for r in hw_rows if r["수량"] is not None)
            n_door = {}
            for r in hw_res["rows"]:
                k_ = "확정" if str(r.get("status", "")).startswith("확정") else ("후보" if "후보" in str(r.get("status", "")) else r.get("status") or "?")
                n_door[k_] = n_door.get(k_, 0) + 1
            log(f"금속: 철물(하드웨어 SET, {hw_res['kind']}) 확정 {n_c}줄, 확인 필요·후보·못 읽음 {len(hw_rows) - n_c}줄 / 문 줄 "
                + ", ".join(f"{k} {v}" for k, v in n_door.items()) + "  (근거는 엑셀 금속물량·철물_문줄 시트)")
            if len(hw_rows) - n_c:
                checks.append(f"[금속] 철물(하드웨어 SET)에서 수량을 비운 줄 {len(hw_rows) - n_c}개(평면도와 문 수가 다름·SET 여럿·기준층 배수 후보·못 읽은 칸) "
                              "→ 금속물량 시트 '철물' 줄과 철물_문줄 시트")
    except Exception as ex:
        log(f"금속 산출 실패: {ex}")
    # 금속 ③ 방충망 1단계: 도면에 적힌 근거만 찾는다(수량 없음, 세는 방법은 사용자 답 대기). 새 시트 방충망_근거·방충망_부호별과
    # 금속물량 '방충망' 한 줄. 확인사항·정보 시트에는 올리지 않는다(기존 시트 그대로).
    try:
        from takeoff.metal.screen import screen_evidence
        scr = screen_evidence(frames, items, kinds, plan_counts, skipped_files=SKIPPED_FILES, jaryo=rules.get("자료추정"))
        meta["_screen"] = scr
        if metal is not None:
            metal += scr["metal_rows"]
        q_ = scr.get("qty")
        if q_ is not None and q_.get("mode"):
            # v45 자료 추정 기준(방충망 ㎡): 확정분만 수량, 후보·빈칸은 따로(rules.json '자료추정'.'방충망' 을 끄면 나오지 않는다)
            log(f"금속: 방충망 ㎡(자료 추정 기준, {q_['mode']}) 확정 {q_['conf']:.2f}㎡(부호 {q_['n_conf']}개) / 후보 {q_['cand']:.2f}㎡(부호 {q_['n_cand']}개)"
                + f" / ㎡ 못 낸 부호 {q_['n_blank']}개 / 제외 {q_['n_excl']}개  (방충망_부호별 시트)")
        c_ = scr["counts"]
        log(f"금속: 방충망 근거 {scr['n_evidence']}곳" + (" — " + ", ".join(f"{k} {v}" for k, v in scr["by_kind"].items()) if scr["by_kind"] else " (읽은 도면 범위에서 방충망 표기 미발견)")
            + (f" / 부호별 칸: 표기 있음 {c_['있음']}, 글 없음 {c_['없음']}, 판독 불가 {c_['불가']}" if "있음" in c_ else "")
            + "  (수량은 내지 않음, 근거는 엑셀 방충망_근거 시트)")
    except Exception as ex:
        log(f"금속 방충망 근거 찾기 실패: {ex}")
    # 금속 ④⑤ 근거(2026-11-30): 사다리·우편함·배연창·난간이 도면 어디에 어떻게 적혀 있는지만 모은다(수량·단위 없음, 질문모음 41~56 답 대기).
    # 새 시트 금속_근거 한 장과 금속물량 시트에 항목마다 한 줄. 창호 수량·금속 합계·다른 시트는 바꾸지 않는다. 항목마다 따로 격리한다.
    ev_rows = []
    try:
        from takeoff.metal import evidence as _ev
        ev_lines = []
        for _nm, _fn in (("사다리·우편함", lambda: _ev.ladder_mail_evidence(frames, kinds, plan_counts, SKIPPED_FILES)),
                         ("배연창", lambda: _ev.smoke_evidence(frames, kinds, items, plan_counts, SKIPPED_FILES)),
                         ("난간", lambda: _ev.rail_evidence(frames, kinds, plan_counts, SKIPPED_FILES))):
            try:
                _rows, _summ = _fn()
                ev_rows += _rows
                if isinstance(_summ, dict):
                    ev_lines += _ev.metal_rows(_summ)
                else:
                    ev_lines.append(("금속 근거", _nm, "", None, None, "", None, _summ))
            except Exception as ex:
                log(f"금속 {_nm} 근거 찾기 실패: {ex}")
                ev_lines.append(("금속 근거", _nm, "", None, None, "", None, f"근거 찾기 실패(판독 못 함): {str(ex).splitlines()[0] if str(ex) else type(ex).__name__}"))
        meta["_metal_evidence"] = _ev.sheet_rows(ev_rows)
        # v44 자료 추정 기준(사다리 45·46, 배연창 41): 도면에 명시된 개소·창 수만 수량 줄로. rules.json '자료추정' 을 끄면 나오지 않는다(v43 과 같음)
        jr_lines = []
        try:
            jr_lines = _ev.qty_rows(rules.get("자료추정"))
        except Exception as ex:
            log(f"금속 사다리·배연창 수량 줄(자료 추정 기준) 만들기 실패: {ex}")
        if jr_lines:
            _items = {ln[0] for ln in jr_lines}
            ev_lines = [(g, it, sp, u, q, en, eq, (ev.replace("(수량·단위는 세는 방법 확인 뒤)", "(수량은 아래 '사다리' 줄 — 도면에 명시된 것만, 나머지는 후보)")
                                                  if it == _ev.ITEM_LADDER and _ev.ITEM_LADDER in _items else
                                                  ev.replace("(배연창 수량·단위는 세는 방법 확인 뒤. 창호 수는 배연창 수량이 아님)",
                                                             "(배연창 수량은 아래 '배연창' 줄 — 모든 틀에 배연 표시가 확인된 부호만. 창호 수는 배연창 수량이 아님)")
                                                  if it == "배연창" and _ev.ITEM_SMOKE in _items else ev) if isinstance(ev, str) else ev)
                        for g, it, sp, u, q, en, eq, ev in ev_lines]
            ev_lines += jr_lines
            log("금속: 자료 추정 기준 수량 줄 — " + ", ".join(f"{ln[1]} {ln[2]} {ln[4]:g}{ln[3]}" for ln in jr_lines if ln[4] is not None)
                + f" / 수량 비운 후보 {sum(1 for ln in jr_lines if ln[4] is None)}줄")
        if metal is not None:
            metal += ev_lines
        _cnt = {}
        for _r in ev_rows:
            _k = _r["항목"].split("(")[0]
            if not str(_r.get("근거 종류", "")).startswith("미발견"):
                _cnt[_k] = _cnt.get(_k, 0) + 1
        log("금속: 사다리·우편함·배연창·난간 근거 " + (", ".join(f"{k} {v}줄" for k, v in _cnt.items()) or "없음") + "  (수량은 내지 않음, 근거는 엑셀 금속_근거 시트)")
    except Exception as ex:
        log(f"금속 근거(사다리·우편함·배연창·난간) 찾기 실패: {ex}")
    try:      # v68: 방화셔터 종류 및 수량표. rules '자료추정'.'방화셔터표'
        from takeoff.metal import shutter68
        if metal is not None:
            metal += shutter68.rows(frames, items.values() if isinstance(items, dict) else items, rules.get("자료추정"))
    except Exception as ex:
        log(f"  !! 금속 방화셔터 수량표 읽기 실패: {ex}")
    try:      # v68: 평면의 차면시설 표시. rules '자료추정'.'차면시설'
        from takeoff.metal import privacy68
        if metal is not None:
            metal += privacy68.rows(frames, plan_counts, rules.get("자료추정"))
    except Exception as ex:
        log(f"  !! 금속 차면시설 표시 읽기 실패: {ex}")
    try:
        # v67: 청소용 고리·자전거 거치대(도면에 적힌 개수), 루프드레인·상자홈통·반사경(자리 수 후보). rules '자료추정' 스위치
        from takeoff.metal import items67
        i67, e67 = items67.rows(frames, rules)
        if metal is not None:
            metal += i67
        for e_ in e67:
            log(f"금속 새 줄 실패: {e_}")
        if i67:
            log("금속: " + ", ".join(f"{r[1]}" + (f" {r[4]:g}{r[3]}" if r[4] is not None else "") for r in i67))
    except Exception as ex:
        log(f"금속 청소용 고리·자전거 거치대 등 만들기 실패: {ex}")
    try:
        # v62: 큰 틀 일람표 그림의 외여닫이 유리문 문짝. compute 뒤에 붙인다(파생물량의 문짝 수·철물 가정값을 바꾸지 않고 유리 줄에서만 뺌, 아래 _tg.apply)
        from takeoff import bigframe_doors as _bf
        if derived:
            _bf.attach(items, fq, _bf.doorlist_rows(frames), _bf.hinge_counts(hw_res), rules, plan_counts)
    except Exception as ex:
        for _it in items:
            _e = getattr(_it, "glass_review", None)
            if _e is not None:
                _e.big = _e.big_ref = None
                _e.big_why = ""
                if _e.fixed_say:
                    _e.fixed, _e.fixed_say = False, ""
        log(f"큰 틀 문짝 읽기 실패(문짝을 빼지 않음): {ex}")
        checks.append(f"큰 틀 문짝 읽기 실패 — 문짝 유리를 빼지 않음: {str(ex).splitlines()[0] if str(ex) else type(ex).__name__}")
    # v44 3단계 자료 추정 기준: 강화도어(플로어힌지·유리 문짝이 같은 문에서 확인된 것, 질문모음 10)와
    # 이름만 있는 철물 중 도어록을 그림으로 확인한 한 짝 문에 1개(질문모음 14). rules.json '자료추정' 을 끄면 나오지 않는다
    _t_rows, _n_rows, _t_info, _tg_res = [], [], {}, None
    _u_rows = []
    try:
        # v68: 여러 칸에 똑같이 적힌 철물 개수 글(표준 문구)은 그림의 문짝 수로(파생물량 사본에서)
        derived = _hw67.standard_text(items, derived, rules.get("자료추정"), log=log)
    except Exception as ex:
        log(f"표준 문구 문짝 수 확인 실패(앞 값 그대로): {type(ex).__name__} {ex}")
    try:
        # v67: 두 짝 문에 '1' 로 적힌 품목의 단위를 그림 표시로 가른다(파생물량 사본에서, 강화도어·이름만 철물 판단 전에)
        derived, _u_rows = _hw67.per_leaf(items, derived, rules.get("자료추정"), log=log)
    except Exception as ex:
        log(f"두 짝 문 철물 단위(그림 표시) 실패(앞 버전 값 그대로): {type(ex).__name__} {ex}")
    try:
        from takeoff.metal import jaryo3 as _j3
        _J = rules.get("자료추정")
        _t_rows, _ov = _j3.tempered_rows(items, derived[1] if derived else [], hw_res, _J, fq, out=_t_info)
        _n_rows = _j3.nameonly_rows(items, derived[1] if derived else [], _J, fq)
        meta["_tempered_overlap"] = sorted(c for c in _ov if c)
        # v47 사용자 확정(2026-12-09, 질문모음 나-3): 확정 강화도어의 문짝 유리를 파생물량 유리·유리주위코킹에서 뺀다(가를 수 있을 때만).
        # rules.json '자료추정'.'강화도어'.'유리에서_제외' 가 false 면 v46 과 같다(빼지 않고 겹침 표시만)
        _tg_done = False
        try:
            from takeoff import tempered_glass as _tg
            _tg_res = _tg.apply(derived, items, _t_info, rules)
            _tg_done = True
            if _tg_res is not None:
                meta["_tempered_glass"] = _tg_res
                _big = [(it, it.glass_review) for it in items if getattr(getattr(it, "glass_review", None), "door_out", 0)]
                # v63: 틀 전체가 두 짝 문인 부호는 큰 틀이 아니므로 따로 적는다
                _two, _big = [x for x in _big if x[1].big.get("pair")], [x for x in _big if not x[1].big.get("pair")]
                if _two:
                    checks.append("틀 폭 전체가 두 짝 여닫이 유리문이라 문짝 유리를 뺀 부호: "
                                  + ", ".join(f"{it.code} 문짝 2짝(도어일람표 {e.big['places']:g}개소) {e.door_out:.2f}㎡" for it, e in _two)
                                  + " — 짝마다의 폭은 도면에 없어 두 짝을 합쳐 뺌, 문 위치는 평면도와 대조하지 않음(유리문_유리 시트)")
                    log("두 짝 유리문 문짝: " + ", ".join(f"{it.code} {e.door_out:.2f}㎡" for it, e in _two))
                if _big:
                    checks.append(f"큰 틀 유리문 문짝 유리를 뺀 부호 {len(_big)}개: "
                                  + ", ".join(f"{it.code}({e.big['leaves']}짝 {e.door_out:.2f}㎡)" for it, e in _big)
                                  + " — 문 수·규격은 도어일람표와 일치, 문 위치는 평면도와 대조하지 않음(유리문_유리 시트)")
                    log("큰 틀 유리문 문짝: " + ", ".join(f"{it.code} {e.big['leaves']}짝 {e.door_out:.2f}㎡" for it, e in _big))
                log("강화도어 유리 빼기(사용자 확정 2026-12-09): 뺀 부호 " + (", ".join(f"{c} {a:.2f}㎡" for c, k, a, *_ in _tg_res["removed"]) or "없음")
                    + f" / 유리주위코킹 {_tg_res['caulk_minus']:.2f}m / 못 가른 부호 {len(_tg_res['mixed'])}개 / 후보 문 {len(_tg_res['cand'])}개"
                    + f" / 강화도어 아닌 문 유리 {sum(a for *_, a in _tg_res['other']):.2f}㎡(그대로)")
                if _tg_res.get("door_on"):
                    # v50 사용자 확정(2026-12-09): 강화도어가 아닌 유리문의 문짝 유리도 뺀다("네 그들은 따로 입니다")
                    log("유리문 유리 빼기(사용자 확정 2026-12-09): 뺀 부호 "
                        + (", ".join(f"{c} {a:.2f}㎡" for c, k, a, *_ in _tg_res["door_removed"] if a) or "없음")
                        + f" / 유리주위코킹 {_tg_res['door_caulk_minus']:.2f}m / 못 가른 부호 {len(_tg_res['door_mixed'])}개"
                        + f"(부호 전체 유리 {sum(x[2] for x in _tg_res['door_mixed']):.2f}㎡, 빼지 않음)")
        except Exception as ex:
            log(f"강화도어 유리 빼기 실패({'유리 줄은 뺀 값' if _tg_done else '유리 줄은 문짝을 하나도 빼지 않은 값'}): {type(ex).__name__} {ex}")
            if not _tg_done:
                checks.append("문짝 유리 빼기 실패 — 파생물량 유리 합계에 문짝 유리가 그대로 들어 있음(강화도어·유리문 모두), 유리문 면적을 직접 빼야 함")
    except Exception as ex:
        log(f"강화도어·이름만 철물(자료 추정 기준) 만들기 실패: {ex}")
    try:
        # v63: 새로 푼 부호의 문짝 유리를 위에서 실제로 빼지 못했으면(오류 포함) 문짝이 든 틀 전체 면적을 남기지 않고 면적 빈칸으로 되돌린다
        from takeoff import held_release as _hr
        if derived:
            _hr.undo_unsubtracted(items, derived)
        for _it in items:
            _e = getattr(_it, "glass_review", None)
            if _e is not None and _e.rel_err:
                log(f"일람표 보류 풀기 중 오류({_it.code} 은 앞 버전 결과로 둠): {_e.rel_err}")
            if _e is not None and not _e.late_undone and (_e.late_why or _e.pair_why):
                log(f"일람표 보류를 풀지 않음({_it.code} 은 앞 버전 결과 그대로): {_e.late_why or _e.pair_why}")
            if _e is not None and _e.late_undone:
                log(f"일람표 보류 풀기 되돌림({_it.code} 은 유리 면적을 비움): {_e.late_why}")
                checks.append(f"일람표에 유리 사양이 있으나 면적 빈칸(유리 범위 미확인)인 부호 {_it.code} — 문짝 유리를 빼지 못해 면적을 비움, 유리_확인자리 확인")
            elif _e is not None and (_e.extent or {}).get("total_note"):
                checks.append(f"{_it.code}: 일람표 {_e.extent['total_note']} — 부분 치수로 유리 범위를 확인함(부호 폭은 전체 치수 그대로), 도면 치수 확인"
                              + (f". {_e.extent['outside_note']}" if _e.extent.get("outside_note") else ""))
    except Exception as ex:
        log(f"일람표 보류를 푼 부호 확인 실패: {ex}")
        checks.append(f"일람표 보류를 푼 부호의 유리 면적 확인 실패 — 유리_확인자리 확인: {str(ex).splitlines()[0] if str(ex) else type(ex).__name__}")
    if _t_rows:
        try:
            # v63: 유리 빼기와 되돌리기가 모두 끝난 지금의 유리 칸·뺀 기록만 보고 강화도어 줄의 '유리 줄과 겹칠 수 있음' 글을 한 번 정리한다
            from takeoff.tempered_glass import settle_overlap
            meta["_tempered_overlap"] = settle_overlap(_t_rows, _t_info, derived[1] if derived else [], _tg_res, _j3.OVERLAP)
        except Exception as ex:
            log(f"강화도어 줄의 겹침 글 정리 실패: {type(ex).__name__} {ex}")
            checks.append("강화도어 줄의 '유리 줄과 겹칠 수 있음' 글을 정리하지 못함 — 문짝 유리가 파생물량 유리 줄에 들어 있는지 직접 확인")
    if derived:
        # v67 철물 자료 추정 기준(takeoff/metal/hw_v67.py, 항목마다 rules.json 스위치). 유리 빼기가 끝난 뒤의 기록을 본다
        # 항목마다 따로: 하나가 실패해도 앞에서 바꾼 값의 짝 줄과 다른 항목은 남는다
        _J = rules.get("자료추정") if isinstance(rules, dict) else None
        _n_rows = _n_rows + _u_rows
        _more = []
        try:
            _t2, _more = _hw67.tempered_more(_t_rows, _t_info, items, derived, _tg_res, _J, log=log)
            _t_rows = _t2
        except Exception as ex:
            log(f"v67 강화도어 자료 추정 실패(앞 버전 값 그대로): {type(ex).__name__} {ex}")
        _n_rows = _n_rows + _more
        try:
            _t_rows = _hw67.leaf_check(_t_rows, _t_info, items, derived, _J, log=log)
        except Exception as ex:
            log(f"그림의 문짝 수 대조 실패(앞 값 그대로): {type(ex).__name__} {ex}")
        for _what, _make in (("그림 표시", lambda: _hw67.figure_rows(items, derived[1], _J, log=log)),
                             ("이름만 철물", lambda: _hw67.nameonly_extra(items, derived[1], _J, log=log)),
                             ("강화도어 손잡이", lambda: _hw67.handle_rows(_t_rows, derived[1], hw_res, _J, log=log, items=items)),
                             ("연동제어기", lambda: _hw67.control_rows(metal, items, _J, log=log))):
            try:
                _n_rows = _n_rows + _make()
            except Exception as ex:
                log(f"v67 철물 자료 추정({_what}) 줄 만들기 실패: {type(ex).__name__} {ex}")
        try:
            _n_rows = _n_rows + _hw67.closer_left(items, derived[1], _n_rows, _J, log=log)
        except Exception as ex:
            log(f"도어체크 표시 글 확인 줄 실패: {type(ex).__name__} {ex}")
        try:
            _n_rows = _hw67.left_out(_n_rows, _t_rows)
        except Exception as ex:
            log(f"후보 부호 적기 실패: {type(ex).__name__} {ex}")
    try:
        # v68 P5: 도면에 철물 이름이 없는 문의 철물(takeoff/metal/hw_conv.py, rules.json '자료추정'.'철물_이름없음')
        from takeoff.metal import hw_conv as _hwc
        _n_rows = _n_rows + _hwc.apply(items, derived, _t_rows, _n_rows, metal, rules, log=log, hw_res=hw_res, tg_res=_tg_res)
    except Exception as ex:
        log(f"  !! v68 이름 없는 철물 줄 만들기 실패(앞 값 그대로): {type(ex).__name__} {ex}")
    if metal is not None and (_t_rows or _n_rows):
        metal += _t_rows + _n_rows
        log("금속: 자료 추정 기준 — 강화도어 " + ", ".join(f"{r[2].split(' · ')[0]} {r[4]:g}" for r in _t_rows if r[4] is not None)
            + f" (후보 {sum(1 for r in _t_rows if r[4] is None)}줄) / 이름만 철물 " + ", ".join(f"{r[1]} {r[4]:g}" for r in _n_rows if r[4] is not None))
    try:
        # v60 (다)19: 창틀 없는 구간을 뺀 조각 규격 창의 유리 문구를 실제 유리 결과대로(조각 합 / 문짝 포함 / 미산출)
        from takeoff.pieces import finalize_frameless_notes
        finalize_frameless_notes(items, derived)
    except Exception as ex:
        log(f"조각 규격 유리 문구 정리 실패: {ex}")
    # v65 나: 유리·문짝 계산이 모두 끝난 여기서 한 번, 같은 문으로 확정된 문 번호 줄을 비운다(수량·면적·코킹·충전·유리). 오류가 나면 스스로 앞 값으로 되돌린다
    _undup = dup_doors.apply(_dup, items, fq, derived, meta, checks, rules, log=log)
    if _undup:
        try:
            # 신뢰도의 견적 짝짓기는 비운 뒤의 목록으로. 엑셀을 못 써서 되돌릴 때는 meta 째 앞 값으로 돌아간다
            from takeoff.confidence import rematch
            rematch(meta, items, plan_counts, kinds, fq, est,
                    next((d[len("도곽: "):] for d in getattr(plan_counts, "diagnosis", []) if d.startswith("도곽: ")), ""))
        except Exception as ex:
            log(f"현장 신뢰도의 견적 짝짓기를 다시 하지 못함(비우기 전 목록 기준): {ex}")

    try:
        from takeoff import xref_doors                 # v68: 창 그림 속 따로 세는 문 자리가 유리에 겹쳐 있음을 알림(숫자는 그대로)
        xref_doors.tell(items, derived, checks, metal, log=log, left=sum(getattr(f, "xref_left", 0) or 0 for f in getattr(plan_counts, "sched_frames", None) or []))
    except Exception as ex:
        log(f"  !! 창 그림 속 문 자리 알림 실패(수량은 그대로): {type(ex).__name__} {ex}")

    def _tell():
        try:
            # v63 ③: 유리 면적을 못 낸 창을 확인사항 맨 앞(도곽 0장 경고 다음)에, 문짝 유리를 뺀 글을 검토도면에 (글만, 수량은 그대로)
            from takeoff import notices
            notices.apply(items, derived, meta, checks,
                          at=(1 if unread else 0) + (1 if getattr(plan_counts, "zero_frame_files", None) else 0), log=log)
        except Exception as ex:
            checks.insert(0, "유리 면적을 못 낸 창 목록을 만들지 못함 → 파생물량_부호별 시트에서 유리 칸이 빈 창을 직접 확인")
            log(f"유리 면적을 못 낸 창 알림 실패: {ex}")
        try:
            # v67(갈래 d): 유리·코킹 합계 검산, 유리주위코킹이 빈 부호, 창호주위코킹 갈래별 길이(글만)
            from takeoff import selfcheck
            selfcheck.tell(items, derived, meta, checks, rules, log=log)
        except Exception as ex:
            log(f"!! 유리·코킹 검산 글 만들기 실패(수량은 그대로): {type(ex).__name__} {ex}")
    _tell()
    if meta.get("_confidence"):
        log(f"현장 신뢰도: {meta['_confidence'][0]} — " + "; ".join(meta["_confidence"][1]))
    if step_failed:                               # v68: 건너뛴 단계는 결과에도 보이게
        checks.append(f"프로그램 안의 확인 단계 {len(dict.fromkeys(step_failed))}개가 오류로 건너뛰어져 그 부분은 앞 버전 방식으로 냄(프로그램 고침 필요): "
                      + "; ".join(t[:120] for t in dict.fromkeys(step_failed)))
    try:
        saved = write_report(out, items, plan_counts, [], est, meta, derived, metal)
    except Exception as ex:
        if not _undup:
            raise
        _undup(ex)                                 # v65 나: 비운 채로 엑셀을 못 쓰면 비우기 전 값으로 되돌려 다시 쓴다
        _undup = None
        _tell()
        saved = write_report(out, items, plan_counts, [], est, meta, derived, metal)
    out = saved or out
    log(f"결과 저장: {out}")
    rv_note = ""
    stage("검토도면 PDF")
    try:
        from takeoff.review import write_review
        rv = re.sub(r"\.xlsx$", "", out) + "_검토도면.pdf"
        log("검토도면 PDF 만드는 중… (5분 넘으면 건너뜁니다. 엑셀은 이미 저장됨)")
        rv_path, rv_note = write_review(rv, items, plan_counts, (meta.get("_dup_doors") or {}).get("fq") or fq, title=os.path.basename(path), time_limit=REVIEW_LIMIT_SEC)
        if rv_path:
            log(f"검토도면 저장: {rv_path}")
        from takeoff import review as _rv
        lm_ = _rv.LAST_METAL
        miss_ = len(lm_.get("missing") or []) if lm_.get("total") else 0
        if lm_.get("total") and (miss_ or not rv_path or lm_.get("error")):
            if not rv_path:
                miss_ = lm_["total"]
            checks.append(f"[금속] 검토도면에 금속 자리 표시 {lm_['total']}곳 중 {miss_}곳 빠짐"
                          + (f" (번호 {', '.join(str(n) for n in (lm_.get('missing') or [])[:20])}{' …' if miss_ > 20 else ''})" if lm_.get("missing") else "")
                          + (f" (오류: {lm_['error']})" if lm_.get("error") else "") + " → 엑셀 금속_확인자리 시트의 위치로 찾을 것")
            meta["_checks"] = checks
            if not rv_note:
                rv_note = f"검토도면 금속 자리 {miss_}곳 빠짐"
    except Exception as ex:
        rv_note = f"검토도면 생성 실패: {str(ex).splitlines()[0] if str(ex) else type(ex).__name__}"
    if rv_note:
        log("주의: " + rv_note)
        # 엑셀 확인사항에도 남긴다 (엑셀은 이미 저장돼 있으므로 실패해도 결과는 그대로)
        try:
            if meta.get("_confidence"):
                g_, rs_ = meta["_confidence"]
                meta["_confidence"] = (g_, list(rs_) + [rv_note])
                meta["현장 신뢰도"] = g_ + " — " + "; ".join(meta["_confidence"][1])
            write_report(out, items, plan_counts, [], est, meta, derived, metal)
        except Exception as ex:
            log(f"  (확인사항에 적지 못함: {ex})")
    stage("견적서 초안")
    make_estimate_draft(out, log=log)
    RUN_INFO.update({"결과": out, "도곽": len(frames), "일람표": len(kinds["schedule"]), "부호": len(items),
                     "신뢰도": (meta.get("_confidence") or ("", []))[0], "먼저볼것": len(meta.get("_checks") or []),
                     "파일": len([f for f in os.listdir(path) if f.lower().endswith(".dxf")]) if os.path.isdir(path) else 1,
                     "계단": sum(1 for r in (getattr(plan_counts, "stair_rows", []) or []) if r.get("수량") is not None),
                     "핸드레일m": round(sum(r["수량"] for r in (getattr(plan_counts, "stair_rows", []) or []) if r.get("수량") is not None), 1)})
    return out, items, plan_counts, est


RUN_INFO = {}


def write_run_record(drawing, code, log=print):
    """work\\실행기록.csv 에 실행마다 한 줄 (엑셀에서 바로 열리게 UTF-8 BOM)."""
    import csv
    path = os.path.join(os.getcwd(), "실행기록.csv")
    secs = stage_seconds()
    cols = ["시각", "버전", "입력", "결과코드", "파일수", "도곽수", "일람표장수", "부호수", "신뢰도", "먼저볼것", "계단수", "핸드레일m",
            "변환초", "분석초", "집계보고초", "PDF초", "전체초", "결과경로"]
    d = dict(secs)
    row = [datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), VERSION, drawing, code, RUN_INFO.get("파일", ""), RUN_INFO.get("도곽", ""),
           RUN_INFO.get("일람표", ""), RUN_INFO.get("부호", ""), RUN_INFO.get("신뢰도", ""), RUN_INFO.get("먼저볼것", ""),
           RUN_INFO.get("계단", ""), RUN_INFO.get("핸드레일m", ""),
           round(d.get("변환", 0)), round(d.get("분석", 0)), round(d.get("집계·보고", 0)), round(d.get("검토도면 PDF", 0)),
           round(sum(v for _, v in secs)), RUN_INFO.get("결과", "")]
    try:
        new = not os.path.exists(path)
        with open(path, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as fp:
            w = csv.writer(fp)
            if new:
                w.writerow(cols)
            w.writerow(row)
    except OSError as ex:
        log(f"  (실행기록.csv 에 적지 못함: {ex})")


def _is_estimate_file(p):
    return p.lower().endswith((".xls", ".xlsx", ".xlsm"))


def main(argv=None):
    """명령줄 실행: 화면에는 진행 상황만, 자세한 기록(라이브러리 경고 포함)은 결과 옆 로그 파일에 남긴다."""
    import logging
    import traceback
    ap = argparse.ArgumentParser()
    ap.add_argument("drawing")
    ap.add_argument("-e", "--estimate")
    ap.add_argument("-o", "--out")
    a = ap.parse_args(argv)
    # 입력 점검: 견적서(엑셀)를 도면 자리에 넣은 경우
    if _is_estimate_file(a.drawing):
        if a.estimate and not _is_estimate_file(a.estimate):
            a.drawing, a.estimate = a.estimate, a.drawing          # 순서만 바뀐 것
            print("도면과 견적서 순서가 바뀌어 있어 바로잡았습니다.")
        else:
            print("!! 도면 자리에 엑셀 파일이 들어왔습니다: " + a.drawing)
            print("   도면(DWG/DXF/PDF 파일 또는 현장 폴더)을 넣어 주세요. 견적서는 -e 뒤(또는 두 번째)에 넣습니다.")
            return 2
    if not os.path.exists(a.drawing):
        print("!! 도면 경로를 찾을 수 없습니다: " + a.drawing)
        return 2
    if a.estimate and not os.path.exists(a.estimate):
        print("!! 견적서 경로를 찾을 수 없습니다(견적 비교 없이 진행): " + a.estimate)
        a.estimate = None
    is_cad = os.path.isdir(a.drawing) or a.drawing.lower().endswith((".dwg", ".dxf"))
    if not is_cad and not a.drawing.lower().endswith(".pdf"):
        print("!! 지원하지 않는 파일 형식입니다(DWG/DXF/PDF 또는 폴더): " + a.drawing)
        return 2
    src = a.drawing.rstrip("/\\")
    base = os.path.splitext(a.out)[0] if a.out else (src if os.path.isdir(src) else os.path.splitext(src)[0]) + "_창호물량"
    log_path = base + "_로그.txt"
    try:
        lf = open(log_path, "w", encoding="utf-8")
    except OSError:
        lf = None
    import time as _time
    t_start = _time.time()

    def log(msg):
        print(msg)
        if lf:
            el = int(_time.time() - t_start)
            lf.write(f"[{el // 60:02d}:{el % 60:02d}] {msg}\n"); lf.flush()

    class _Dedupe(logging.Filter):
        """같은 종류의 라이브러리 경고는 처음 2줄만 적고 개수를 센다"""
        seen = {}

        def filter(self, rec):
            k = re.sub(r"[#(\"'].*$", "", rec.getMessage())[:40]
            self.seen[k] = self.seen.get(k, 0) + 1
            return self.seen[k] <= 2
    dedupe = _Dedupe()
    STAGES.clear()
    RUN_INFO.clear()
    # 라이브러리(ezdxf 등) 경고는 화면에 뿌리지 않고 로그 파일에만
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
    if lf:
        hd = logging.StreamHandler(lf)
        hd.setFormatter(logging.Formatter("  [라이브러리] %(name)s: %(message)s"))
        hd.addFilter(dedupe)
        root.addHandler(hd)
    else:
        root.addHandler(logging.NullHandler())
    root.setLevel(logging.WARNING)
    log(f"창호물량산출 {VERSION}  |  {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}")
    log(f"도면: {a.drawing}" + (f"  |  견적서: {a.estimate}" if a.estimate else ""))
    code = 0
    try:
        if is_cad:
            run_cad(a.drawing, a.estimate, a.out, log=log)
        else:
            run(a.drawing, a.estimate, a.out)
    except PermissionError as ex:
        msg = str(ex)
        if msg.lower().endswith(".xlsx'") or ".xlsx" in msg:
            log("!! 결과 엑셀을 저장하지 못했습니다. 같은 이름의 결과 파일이 엑셀에 열려 있으면 닫고 다시 돌리세요.\n   " + msg)
        else:
            log("!! " + msg)
        code = 1
    except Exception as ex:
        log("!! 실행 중 오류: " + str(ex).splitlines()[0])
        if lf:
            lf.write(traceback.format_exc())
        code = 1
    finally:
        try:
            more = {k: n for k, n in dedupe.seen.items() if n > 2}
            if more and lf:
                lf.write("  [라이브러리] 되풀이된 경고: " + "; ".join(f"'{k.strip()}…' {n}번" for k, n in more.items()) + "\n")
            if STAGES:
                log("단계별 시간: " + ", ".join(f"{nm} {v:.0f}초" for nm, v in stage_seconds()) + f"  (전체 {_time.time() - t_start:.0f}초)")
            if is_cad:
                write_run_record(a.drawing, code, log=log)
            if code == 0 and RUN_INFO.get("결과"):
                # 배치 파일이 끝에 결과 위치를 보여 주는 데 쓴다
                with open(os.path.join(os.getcwd(), "마지막결과.txt"), "w", encoding="utf-8") as fp:
                    fp.write(os.path.abspath(RUN_INFO["결과"]) + "\n")
                    es = RUN_INFO.get("견적서") or {}
                    if es.get("초안"):        # 둘째 줄부터: 견적서 초안(배치 파일은 첫 줄만 읽는다)
                        fp.write(os.path.abspath(es["초안"]) + "\n")
                    if es.get("안내"):
                        fp.write(es["안내"] + "\n")
            es = RUN_INFO.get("견적서") or {}
            if es.get("안내"):
                log(es["안내"])
        except Exception:
            pass
        if lf:
            lf.close()
    print(f"로그: {log_path}")
    return code


if __name__ == "__main__":
    sys.exit(main())
