"""공통 일람표의 사양 행·문짝 근거를 유리 산출에만 연결한다.

원래 항목의 그림 범위나 사양은 철물, 코킹, 입면도 검산에서도 쓴다.
그 값을 덮지 않고, 공통 그림과 문짝 산식은 별도로 보관한다.
"""
import bisect
import copy
import re
from collections import defaultdict
from dataclasses import dataclass

from . import derived as D

MARK = re.compile(r"([A-Z]+)-?([0-9]+)([A-Z]?)", re.I | re.ASCII)
MEASURE = re.compile(r"\(?\s*([A-Z]+-?\d+[A-Z]?)\s*:\s*(\d+)\s*\)?", re.I)
FIX = re.compile(r"F|FIX(?:ED)?|고정창?", re.I)
GLAZING = re.compile(r"G\d+", re.I)
DOOR = re.compile(r"문|도어|DOOR|여닫|미서기|자동|OPEN|SLID|가동", re.I)


def _key(text):
    m = MARK.fullmatch(text.upper())
    if m and int(m[2]):
        return m[1], int(m[2]), m[3]


def variant_width(code, total, parts, refs, leaf_indices):
    """변형 한 행의 모든 고정창 열이 있고 문 열이 그대로일 때만 허용."""
    key = _key(code)
    if not key or not key[2] or not refs or not leaf_indices:
        return None
    if not all(type(x) is int and x > 0 for x in [total, *parts]):
        return None
    if any(type(i) is not int or not 0 <= i < len(parts) for i in leaf_indices):
        return None
    found = {}
    for raw, col, width in refs:
        if (_key(raw) != key or type(col) is not int or col in found or
                col in leaf_indices or type(width) is not int or width <= 0):
            return None
        found[col] = width
    if set(found) != set(range(len(parts))) - leaf_indices:
        return None
    widths = tuple(found.get(i, w) for i, w in enumerate(parts))
    return widths if sum(widths) == total else None


@dataclass
class Evidence:
    region: tuple
    box: tuple
    name: str
    glass: str
    reason: str = ""
    fixed: bool = False
    split: dict | None = None
    fixed_label: str = ""
    status: str = ""
    note: str = ""
    # v58: 유리 범위 검산(계획 3번) 결과. extent None = 검사 안 함(스위치 꺼짐), dict = 결과
    extent: dict | None = None
    glass_label: str = ""          # v58: 범위 검산을 통과한 부호의 유리 줄 이름(자기 칸 사양 행 + 그림 기호·범례)
    label_note: str = ""           # v58: 줄을 정한 까닭(예전 판독과 다름, 종류 확인 까닭)
    base: bool = False             # v58: 공통 그림의 대표 부호(문짝 유리 칸 둘레를 그 그림에서 읽은 부호)
    common: bool = False           # v58: 공통 그림 묶음의 부호
    kinds: tuple = ()              # v58: (문짝 기호, 고정창 기호) — 괄호 글로 정한 범례 기호
    fixed_why: str = ""            # v61: 공통 그림에서 문짝을 뺀 고정 칸 확인이 실패한 까닭(있으면 남은 고정창은 종류 확인)
    pane_note: str = ""            # v61: 문짝·고정창 사양이 같아 줄은 안 바뀌지만 칸 읽기에 실패한 까닭(유리_확인자리)
    pieces_hold: bool = False      # v59 (나): 창틀 없는 구간을 빼고 범위 검산을 통과(유리 면적 = 창호 조각 합, 문짝은 안 뺌)
    # v62: 큰 틀 문짝(takeoff/bigframe_doors.attach 가 채움. 스위치 '큰틀문짝' 이 꺼져 있으면 모두 빈 값 = v61 과 같음)
    big: dict | None = None        # 뺄 문짝(ev.split 과 같은 꼴). 이 부호에서 뺄 수 있다고 확인된 때만
    big_why: str = ""              # 문짝은 보이나 확인하지 못한 까닭
    big_ref: dict | None = None    # 다른 방법으로 이미 빼는 부호의 큰 틀 판독(두 판독이 같은지 맞대기만)
    fixed_say: str = ""            # 명칭·그림으로 고정창임을 확인한 근거(사양 글에 문 표기가 있는 부호)
    door_out: float = 0.0          # 큰 틀 문짝으로 실제로 뺀 유리 ㎡
    # v63 (takeoff/held_release, 스위치 '일람표보류풀기'. 꺼져 있으면 모두 빈 값 = v62 와 같음)
    late: dict | None = None       # 전체 치수의 어긋남을 이어 다시 검산해 통과한 유리 범위. 문짝까지 확인된 때만(settle) extent 로 쓴다
    late_prev: dict | None = None  # late 를 쓰기 전의 상태(문짝 유리를 실제로 빼지 못하면 이것으로 되돌림)
    late_why: str = ""             # late 를 쓰지 않은 까닭, 머리 글 범위 밖 변형 부호를 풀지 않은 까닭(run.py 가 로그에 적음)
    late_undone: bool = False      # 채택했다가 되돌린 부호
    pair_why: str = ""             # 틀 전체가 두 짝 문인지 본 결과(못 푼 까닭, 로그에 적음)
    rel_err: str = ""              # 새 판독 셋 안에서 난 오류(그 부호는 앞 버전 결과로 둠, run.py 가 로그에 적음)
    hw_doors: dict | None = None   # v63 큰 틀 철물 확정 때 문짝마다 본 유리(bigframe_doors.hardware_doors). 강화도어 줄에만 쓴다


# v58 판정 낱말(계획 2번 D 표). 유리_확인자리·확인사항·유리문_유리 시트가 같은 낱말을 쓴다.
ST_HOLD = "분리 보류(틀 전체 포함)"
ST_PHOLD = "분리 보류(창호 조각 합에 문짝 포함)"   # v59 (나): 창틀 없는 구간을 뺀 조각 합이 유리 면적, 문짝은 빼지 않음
ST_PFIX = "고정창 조각 합(창틀 없는 구간 제외)"     # v59 (나): 위와 같으나 명칭·사양에 문 표기가 없는 고정창 그림(Q현장 SSD-26)
ST_RANGE = "면적 빈칸(유리 범위 미확인)"
ST_KIND = "종류 확인"
ST_SIZE = "면적 빈칸(규격·수량)"
ST_FIXKIND = "문짝 제외(고정창 종류 확인)"
ST_OUT = "문짝 제외"
ST_FIXED = "고정창"
# 큰 틀 문짝을 빼지 못한 까닭(prepare). v62 큰 틀 문짝 판독은 이 셋으로 남은 부호만 본다
R_XMARK = "X표 구간 재질 확인 필요, 문짝 자동 차감 보류"
R_PIECES = "창틀 없는 구간(X표)을 뺀 창호 조각 합 — 큰 틀 문짝은 빼지 않음(문짝 자동 차감 보류)"
R_SPEC = "유리 사양 확인, 구간별 유리 면적 미확정"
KEY_KIND = "유리 종류 확인 (m2)"
KEY_ZONE = "유리 종류 확인(구간별 사양) (m2)"
KEY_FIXKIND = "유리 고정창·종류 확인 (m2)"
NEG = re.compile(r"제외|별도|없음")
OTHER_MAT = re.compile(r"철판|루버|LOUVER|패널|판넬|PANEL|그릴|GRILL|PLATE|복합판|SHEET|갤러리|GALLERY|벽체|조적|블록", re.I)
DOOR_ROLE = re.compile(r"세이프\s*도어|DOOR|도어|(?<![가-힣])문(?![가-힣])", re.I)
FIX_ROLE = re.compile(r"고정창|FIX", re.I)


def extent_on(rules):
    """v58 '유리범위검산' 스위치(계획 7번). 공통그림검산이 꺼져 있으면 glass_review 자체가 없으므로 같이 꺼진다."""
    door = (rules or {}).get("자료추정", {}).get("유리문", {})
    return bool(door.get("유리범위검산", False))


def spec_roles(glass):
    """사양 행을 쉼표·빗금으로 나눠 괄호 글로 문짝·고정창 재료를 정한다(위치 순서로 정하지 않음, 계획 1-3).
    반환 dict: door/fixed = 재료 글(괄호 뺀 것) 목록, neg = 부정·제외 표현이 든 조각, zone = 구간별 사양인가."""
    out = {"door": [], "fixed": [], "other": [], "neg": [], "zone": bool(re.search(r"[A-Z가-힣]\s*구간\s*[:：]", glass or ""))}
    for raw in re.split(r"[,/]", glass or ""):
        s = re.sub(r"^\s*[A-Z가-힣]?\s*구간\s*[:：]", "", raw).strip()
        if not s:
            continue
        if NEG.search(s):
            out["neg"].append(s)
            continue
        m = re.match(r"(.*?)\(([^)]*)\)\s*$", s)
        mat, role = (m[1], m[2]) if m else (s, "")
        mat = re.sub(r"\s", "", mat)
        if DOOR_ROLE.search(role):
            out["door"].append(mat)
        elif FIX_ROLE.search(role):
            out["fixed"].append(mat)
        else:
            out["other"].append(re.sub(r"\s", "", s))
    return out


def legend_table(sh):
    """같은 장의 범례 'G숫자 : 재료' 를 한 표에서만 읽는다. 반환 ({기호: 재료}, 까닭).
    범례 글이 한 덩어리(같은 열, 연달아 있는 줄)가 아니거나 같은 기호가 두 재료로 적혀 있으면 ({}, 까닭)."""
    rows = []
    for u in sh.texts:
        m = re.fullmatch(r"(G\d+)[:：](.+)", re.sub(r"\s", "", u.text))
        if m:
            rows.append((u, m[1].upper(), m[2]))
    if not rows:
        return {}, "범례(G숫자 : 재료)를 못 찾음"
    size = max(u.size for u, *_ in rows) or 100
    xs = [u.x0 for u, *_ in rows]
    ys = sorted(u.cy for u, *_ in rows)
    if max(xs) - min(xs) > 3 * size or any(b - a > 6 * size for a, b in zip(ys, ys[1:])):
        return {}, "범례가 장 안 여러 곳에 있음(어느 표인지 못 정함)"
    got = defaultdict(set)
    for u, k, mat in rows:
        got[k].add(mat)
    if any(len(v) > 1 for v in got.values()):
        return {}, "같은 유리 기호가 범례에 두 재료로 적혀 있음"
    return {k: next(iter(v)) for k, v in got.items()}, ""


def _bare(mat):
    return re.sub(r"\(.*?\)", "", re.sub(r"\s", "", mat or ""))


def _merge_diag(diag):
    """v59 (나): 교차점 등에서 두 조각으로 끊긴 대각선을 잇는다(같은 방향, 끝점이 5 안으로 맞닿고 한 직선 위)."""
    diag = list(diag)
    changed = True
    while changed:
        changed = False
        for i in range(len(diag)):
            p = diag[i]
            for j in range(i + 1, len(diag)):
                q = diag[j]
                if p[4] != q[4]:
                    continue
                # 같은 방향(기울기 부호)의 선분을 상자로 보면 맞닿는 모서리: p 의 끝 = q 의 시작
                touch = (abs(p[2] - q[0]) <= 5 and abs((p[3] if p[4] else p[1]) - (q[1] if q[4] else q[3])) <= 5) or \
                        (abs(q[2] - p[0]) <= 5 and abs((q[3] if q[4] else q[1]) - (p[1] if p[4] else p[3])) <= 5)
                if not touch:
                    continue
                w1, h1, w2, h2 = p[2] - p[0], p[3] - p[1], q[2] - q[0], q[3] - q[1]
                if abs(h1 / w1 - h2 / w2) > 0.02 * max(h1 / w1, h2 / w2):
                    continue
                diag[i] = (min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3]), p[4])
                del diag[j]
                changed = True
                break
            if changed:
                break
    return diag


def xmark_list(sh, region, merge):
    """v60 (가)2: 그림 안 X표 목록을 한 번만 찾는다. cross_marks·glass_extent·frameless 가 같은 목록을 쓴다.
    merge = rules '일람표칸'.'창틀없는구간제외' 스위치(켜지면 끊긴 대각선도 잇는다. 세 판정이 같은 값을 받는다).
    반환은 상자 (왼, 위, 오른, 아래) 목록 — 그림 줄은 쓰는 쪽이 치수 줄 위치로 정한다."""
    segs = sh.segments
    key = (tuple(region), bool(merge))
    c = getattr(sh, "_v60_xm", None)
    if c is None or c[0] != (id(segs), len(segs)):
        c = ((id(segs), len(segs)), {})
        try:
            sh._v60_xm = c
        except Exception:
            pass
    if key not in c[1]:
        c[1][key] = _xboxes(sh, region, merge)
    return list(c[1][key])


def _xboxes(sh, region, merge=False):
    """그림 안 X표(같은 네 모서리를 잇는 두 대각선)의 범위 목록. 문 열림 V자·90° 표시는 모서리가 달라 빠진다.
    merge=True(v59 '창틀없는구간제외' 켜짐): 두 조각으로 끊긴 대각선도 이어서 본다."""
    diag = []
    for x, y, a, b in sh.segments:
        if abs(x - a) < 5 or abs(y - b) < 5 or not (_inside(x, y, region) and _inside(a, b, region)):
            continue
        diag.append((min(x, a), min(y, b), max(x, a), max(y, b), (a - x) * (b - y) > 0))
    if merge:
        diag = _merge_diag(diag)
    out = []
    for i, p in enumerate(diag):
        for q in diag[i + 1:]:
            if p[4] != q[4] and all(abs(p[k] - q[k]) <= 5 for k in range(4)):
                box = p[:4]
                if not any(all(abs(box[k] - o[k]) <= 5 for k in range(4)) for o in out):
                    out.append(box)
    return out


def _vcover(sh, x, y0, y1, tol=3):
    """x 자리 세로선들이 [y0, y1] 아래쪽으로 이어지는 가장 긴 덩어리 (위, 아래)."""
    segs = sorted((min(b, d), max(b, d)) for a, b, c, d in sh.segments
                  if abs(a - c) <= 1 and abs(a - x) <= tol and max(b, d) > y0 and min(b, d) < y1)
    best, cur = None, None
    for s, e in segs:
        if cur and s <= cur[1] + 5:
            cur = (cur[0], max(cur[1], e))
        else:
            cur = (s, e)
        if not best or cur[1] - cur[0] > best[1] - best[0]:
            best = cur
    return best


SUMMED_SRC = ("치수합", "조각합")   # schedule2 가 item.width_src 에 남기는 폭 출처 가운데 '여러 치수를 더한 값'
CELL_GAP = 150         # 그림 위·아래 끝에서 이 안의 가로선은 그 끝의 창틀로 본다(두 줄 창틀)
GAP_TOL = 5            # v61: 위치 비교 여유. 틀로 보는 폭의 상한을 넓히는 데는 쓰지 않는다
# v61 보완: 틀 띠의 폭(Q현장 일람표 실측: 세로 50·60 이 400곳·130 2곳·150 60곳, 가로 60 이 880곳·90·100. 가장 좁은 진짜 유리 칸은 110)
MULLION = 80           # 이 폭까지는 두 줄 세로틀
V_MEMBER = 150         # 세로 굵은 틀의 상한. 80 을 넘으면 안쪽 가로틀이 띠 입구에서 끝나거나 치수 경계가 띠의 가운데 절반을 지나야 틀
H_MEMBER = 100         # 가로틀의 상한
WOBBLE = 0.1           # 위 상한의 떨림 여유(실측 150.01)
BAND_SAY = 300         # 근거 없는 칸이 이보다 좁으면 까닭에 띠의 폭과 자리를 적는다(판정에는 쓰지 않음)
PARTIAL = 0.5          # v61: 칸 높이·폭의 이 비율 이상 80% 미만인 선 = 칸을 일부만 가르는 선(칸 하나로 단정하지 않음)


JOIN = 5              # v60: 한 직선 위에서 끊긴 선분을 이어 볼 때 허용하는 틈(mm)


def _axis_index(sh):
    """v60: 가로선 (y, 왼, 오른)·세로선 (x, 위, 아래) 정렬 목록(장마다 한 번 만듦, 선 목록이 바뀌면 다시)."""
    segs = sh.segments
    key = (id(segs), len(segs))
    c = getattr(sh, "_v60_axis", None)
    if c is not None and c[0] == key:
        return c[1], c[2]
    hs, vs = [], []
    for x, y, a, b in segs:
        if abs(y - b) <= 1 and abs(x - a) > 1:
            hs.append(((y + b) / 2, min(x, a), max(x, a)))
        elif abs(x - a) <= 1 and abs(y - b) > 1:
            vs.append(((x + a) / 2, min(y, b), max(y, b)))
    hs.sort()
    vs.sort()
    try:
        sh._v60_axis = (key, hs, vs)
    except Exception:
        pass
    return hs, vs


def _runs(lst, p0, p1, join=JOIN):
    """정렬 목록 lst 에서 위치 p0~p1 의 선분을 같은 직선(위치 1 안)끼리 모아 join 이하 틈은 이어 붙인다. 반환 [(위치, 시작, 끝)]."""
    i = bisect.bisect_left(lst, (p0,))
    groups = []
    for pos, lo, hi in lst[i:]:
        if pos > p1:
            break
        if groups and pos - groups[-1][0] <= 1:
            groups[-1][1].append((lo, hi))
        else:
            groups.append([pos, [(lo, hi)]])
    out = []
    for pos, iv in groups:
        iv.sort()
        cur = list(iv[0])
        for lo, hi in iv[1:]:
            if lo <= cur[1] + join:
                cur[1] = max(cur[1], hi)
            else:
                out.append((pos, cur[0], cur[1]))
                cur = [lo, hi]
        out.append((pos, cur[0], cur[1]))
    return out


def hruns(sh, y0, y1, join=JOIN):
    """y0~y1 의 가로선(끊긴 조각을 이은 것) [(y, 왼, 오른)]. join: 이어 보는 틈(실제로 끊겼는지 볼 자리에서는 작게)."""
    return _runs(_axis_index(sh)[0], y0, y1, join)


def vruns(sh, x0, x1):
    """x0~x1 의 세로선(끊긴 조각을 이은 것) [(x, 위, 아래)]."""
    return _runs(_axis_index(sh)[1], x0, x1)


def _vline_cover(sh, x_lo, x_hi, y0, y1):
    """x_lo~x_hi 사이 세로선이 [y0, y1] 를 덮는 가장 큰 비율. v60: 한 직선 위의 끊긴 선분은 이어서 본다."""
    best = 0.0
    for x, lo, hi in vruns(sh, x_lo, x_hi):
        cov = min(hi, y1) - max(lo, y0)
        best = max(best, cov / max(y1 - y0, 1))
    return best


def _f_why(sh, v, cell, leaf, rim):
    """F 글을 그 칸의 근거로 쓰지 못하는 까닭 또는 ''(쓸 수 있음): 창틀로 둘러싸인 칸 안에 있고 다른 표기와 겹치지 않아야 한다(v59 (가)1).
    v60 (가)3: 축선 원 안의 글, 칸 밖으로 나가는 수평·수직 지시선 끝에 붙은 글도 쓰지 않는다.
    v61: cell 은 실제 창틀 안쪽 선으로 잡은 칸이다(네 변이 실제 선인지는 부르는 쪽이 본다). 글자 왼쪽 끝이 안쪽 창틀 선과 같은 자리에
    찍히기도 하므로(Q현장 SSD-16) 글자가 그 선에 닿는 것은 받는다. leaf = 그 칸의 치수 구간 (왼, 오른): 치수 경계·묶음 끝 선에 닿거나
    넘어간 글자는 v60 처럼 쓰지 않는다. rim = 이어진 치수 구간 전체의 바깥선 (왼, 위, 오른, 아래)."""
    a, t, b, bot = cell
    if not _f_place(v, cell):
        return "F 가 틀 선에 걸침"
    if not (leaf[0] < v.x0 and v.x1 < leaf[1] + 20):
        rim_x = abs(leaf[0] - rim[0]) <= 2 if v.x0 <= leaf[0] else abs(leaf[1] - rim[2]) <= 2
        return "F 가 바깥 창틀 선에 붙음" if rim_x else "F 가 치수 경계의 창틀 선에 붙음"
    # 좌우 세로틀: F 왼쪽·오른쪽에 칸 높이의 80% 이상을 덮는 세로선
    # (칸 높이를 거의 다 덮지 못하면 위·아래 바깥선까지 늘린 높이로도 80% 여야 한다: 안쪽 가로틀 두께만큼 비율이 후해지지 않게)
    far = (rim[1] if t - rim[1] <= CELL_GAP else t, rim[3] if rim[3] - bot <= CELL_GAP else bot)

    def _held(lo, hi):
        c = _vline_cover(sh, lo, hi, t, bot)
        return c >= 0.98 or (c >= 0.8 and _vline_cover(sh, lo, hi, *far) >= 0.8)
    if not (_held(leaf[0] - END_TOL, v.x0 + 0.5) and _held(v.x1 - 0.5, leaf[1] + END_TOL)):
        # 글자가 넘어간 칸 변까지 넣으면 양옆 세로선이 다 있는가: 선이 모자란 것이 아니라 글자가 그 선에 걸친 것(까닭 글만 가름)
        if _held(leaf[0] - END_TOL, max(v.x0, a) + 0.5) and _held(min(v.x1, b) - 0.5, leaf[1] + END_TOL):
            return "F 가 틀 선에 걸침"
        return "F 양옆의 창틀 세로선이 모자람"
    size = getattr(v, "size", 0) or (v.y1 - v.y0)
    pad = 0.3 * size
    box = (v.x0 - pad, v.y0 - pad, v.x1 + pad, v.y1 + pad)
    for u in sh.texts:
        if u is v:
            continue
        if u.x0 < box[2] and u.x1 > box[0] and u.y0 < box[3] and u.y1 > box[1]:
            return "F 가 다른 글에 겹치거나 붙음"      # 상세 번호·레벨·축 이름 등
    for d in sh.dims or []:
        if box[0] <= d["tx"] <= box[2] and box[1] <= d["ty"] <= box[3]:
            return "F 가 치수 글에 겹치거나 붙음"
    for cx, cy, r in getattr(sh, "circles", None) or ():
        if 0 < r <= 30 * max(size, 1) and (cx - v.cx) ** 2 + (cy - v.cy) ** 2 <= (r + pad) ** 2:
            return "F 가 축선 원 안이나 바로 옆에 있음"    # 축 이름 F
    for x, y, c, d in sh.segments:
        ends = [box[0] <= px <= box[2] and box[1] <= py <= box[3] for px, py in ((x, y), (c, d))]
        if not any(ends):
            continue
        if abs(x - c) > 1 and abs(y - d) > 1:
            return "F 에 비스듬한 선(지시선이나 열림선) 끝이 닿거나 붙음"
        if sum(ends) == 1:
            ox, oy = (c, d) if ends[0] else (x, y)
            # 창틀 선인가: 칸 변과 함께 치수 구간 끝·바깥선에서도 가까워야 한다(안쪽 선으로 좁힌 칸 때문에 지시선까지 창틀로 보지 않게)
            on_edge = (abs(x - c) <= 1 and min(abs(x - a), abs(x - b)) <= 80 and min(abs(x - leaf[0]), abs(x - leaf[1])) <= 80) or (
                abs(y - d) <= 1 and min(abs(y - t), abs(y - bot)) <= CELL_GAP and min(abs(y - far[0]), abs(y - far[1])) <= CELL_GAP)
            if not on_edge and not (a - CELL_GAP <= ox <= b + CELL_GAP and t - CELL_GAP <= oy <= bot + CELL_GAP):
                return "F 에 칸 밖으로 나가는 선 끝이 닿거나 붙음"   # v60: 수평·수직 지시선(옆 칸 가로틀의 끝일 때도 있다)
    return ""


def _f_place(v, cell):
    """F 글이 칸 안에 놓였는가(가로는 창틀 선에 닿는 것까지)."""
    a, t, b, bot = cell
    return a < v.cx < b and a - GAP_TOL <= v.x0 and v.x1 <= b + 20 and t - 2 <= v.y0 and v.y1 <= bot + 2


SWING_MIN = 0.35       # v60 보완 3: 열림 사선은 칸 폭·높이의 이 비율 이상을 가로지른다(Q현장 일람표 실측: 문 열림 V 는 폭의 약 0.9~1.0·높이의 약 0.5,
                       # 창 열림 V 는 폭의 약 0.46~0.54·높이의 약 1.0. 상세 표시 같은 작은 사선(예: 23×23)은 0.1 이하)


def _swing_in(sh, cell):
    """칸 안에 열림 사선이 있는가: 가로·세로가 아닌 선, 두 끝 모두 칸 안, 칸 폭과 높이를 각각 SWING_MIN 이상 가로지름.
    v60 보완 3: 가로·세로 5 넘는 사선 하나면 문짝으로 보던 것을, 칸 크기에 견줄 만한 사선만으로 좁혔다."""
    a, t, b, cb = cell
    w, h = max(b - a, 1), max(cb - t, 1)
    for x, y, c, d in sh.segments:
        if (abs(x - c) > 5 and abs(y - d) > 5 and abs(x - c) >= SWING_MIN * w and abs(y - d) >= SWING_MIN * h
                and all(a - 30 <= px <= b + 30 and t - CELL_GAP <= py <= cb + CELL_GAP for px, py in ((x, y), (c, d)))):
            return True
    return False


def _door_cell(sh, cell, bot):
    """칸 안에 열림 사선(가로·세로가 아닌 선)이 있고 칸이 그림 바닥까지 닿으면 문짝 칸."""
    if abs(cell[3] - bot) > CELL_GAP:
        return False
    return _swing_in(sh, cell)


# ---------------------------------------------------------------- v61 실제 유리 칸 읽기
def _mark_text(s):
    return bool(FIX.fullmatch(s) or GLAZING.fullmatch(s) or OTHER_MAT.search(s) or XF_TEXT.search(s))


def _swings(sh, box):
    """칸 안 열림 사선 가운데 폭의 SWING_MIN 이상을 가로지르는 것들의 세로 범위 (위, 아래) 또는 None."""
    a, t, b, cb = box
    ys = [y_ for x, y, c, d in sh.segments
          if abs(y - d) >= max(0.2 * (cb - t), 5) and abs(x - c) >= max(SWING_MIN * (b - a), 5)
          and all(a - 30 <= px <= b + 30 and t - CELL_GAP <= py <= cb + CELL_GAP for px, py in ((x, y), (c, d))) for y_ in (y, d)]
    return (min(ys), max(ys)) if ys else None


def _swing_ends_at(sh, cell, x):
    """칸 안 문 열림 V 의 벌어진 두 끝(맨 위·맨 아래)이 모두 세로선 x 쪽에 있는가. Q현장 양개문 4곳은 두 짝의 V 가 모두 맞댐선에서 벌어지고
    꼭짓점은 바깥(경첩) 쪽이다. 나란한 두 문 사이 선(꼭짓점끼리 만나는 자리)을 맞댐선으로 보지 않기 위한 조건."""
    if not _swing_in(sh, cell):
        return False
    a, t, b, cb = cell
    pts = [p for s in sh.segments
           if abs(s[1] - s[3]) >= SWING_MIN * (cb - t) and abs(s[0] - s[2]) >= SWING_MIN * (b - a)
           and all(a - 30 <= px <= b + 30 and t - CELL_GAP <= py <= cb + CELL_GAP for px, py in ((s[0], s[1]), (s[2], s[3])))
           for p in ((s[0], s[1]), (s[2], s[3]))]
    lo, hi = min(p[1] for p in pts), max(p[1] for p in pts)
    return all(abs(px - x) <= 0.2 * (b - a) for px, py in pts if min(py - lo, hi - py) <= 0.1 * (cb - t))


class _Reader:
    """한 묶음(이어진 치수 구간들) 안의 실제 유리 칸을 읽는다(v61). 유리 범위 검산·단일 치수 묶음·고정창 종류 확인·X표 구간 제외가 같이 쓴다.
    세로선으로 나누고, 나뉜 칸마다 가로선으로 다시, 그 칸을 또 세로선으로 … 더 나뉘지 않을 때까지 되풀이한다."""

    def __init__(self, sh, leaves, t, bot, texts):
        self.sh, self.t, self.bot = sh, t, bot
        self.l, self.r = leaves[0][0], leaves[-1][1]
        self.spans = [q[:2] for q in leaves]
        self.bounds = [q[0] for q in leaves[1:]]              # 묶음 안 치수 경계
        self.marks = [v for v in texts if _mark_text(v.text.strip())]
        self.members, self.stiles = [], []                    # 틀 띠 / 양개문 맞댐선 (x, 위, 아래)

    # ---- 띠에 딸린 근거
    def _band_mark(self, axis, p, q, lo, hi):
        """띠 안에 자기 유리 기호·F·재료 글이 있는가. 띠가 글자 폭의 1/3 도 안 되면 옆 칸 글자가 걸친 것으로 본다(Q현장 60 띠 / 글자 186)."""
        for v in self.marks:
            c, w, o = (v.cx, v.x1 - v.x0, v.cy) if axis == "v" else (v.cy, v.y1 - v.y0, v.cx)
            if p < c < q and lo <= o <= hi and q - p >= w / 3:
                return True
        return False

    def _band_dim(self, axis, p, q):
        """그 띠만 잰 치수가 있는가."""
        for d in self.sh.dims or []:
            if d.get("o") != ("h" if axis == "v" else "v"):
                continue
            if abs(min(d["span"]) - p) > GAP_TOL or abs(max(d["span"]) - q) > GAP_TOL:
                continue
            if (self.t - 2000 <= d["ty"] <= self.bot + 500) if axis == "v" else (self.l - 2000 <= d["tx"] <= self.r + 2000):
                return True
        return False

    def _v_member(self, pos, i, y0, y1):
        """이웃한 두 세로선 사이 띠 pos[i]~pos[i+1] 가 세로틀인가(폭은 Q현장 실측으로 나눔, 상수 설명 참고).
        자기 글자·자기 치수가 있거나 두 선이 칸 높이를 따라 이어지지 않으면 틀이 아니다. 80 까지는 두 줄 세로틀이다 — 가로틀 선이 띠를
        지나가게 그리거나(Q현장 SSD-31 의 7,300 묶음) 아래 가로틀을 안 그린 그림도 있어 가로틀은 보지 않는다. 80 을 넘으면 치수 경계가
        띠의 가운데 절반을 지나거나, 옆 칸의 위·아래 안쪽 가로틀 선이 띠 입구에서 끝나고 띠 안에는 없을 때만 틀이다(폭 110·160 의 진짜
        고정창에는 안쪽 가로틀이 있고 150 틀 띠에는 없음). 옆 칸이 바닥까지 내려오는 문짝이면 위쪽 가로틀만 본다. 150 을 넘으면 틀로 넘기지 않는다."""
        p, q = pos[i], pos[i + 1]
        w = q - p
        if w > V_MEMBER + WOBBLE or self._band_mark("v", p, q, y0, y1) or self._band_dim("v", p, q):
            return False
        if any(not any(lo <= y0 + CELL_GAP and hi >= y1 - CELL_GAP for _, lo, hi in vruns(self.sh, x - 3, x + 3)) for x in (p, q)):
            return False                                      # 바깥선·안쪽선이 칸 높이를 따라 이어지지 않음
        if w <= MULLION or any(p + w / 4 <= c <= q - w / 4 for c in self.bounds):
            return True
        # 묶음 밖까지 나가는 가로선(지시선·바닥선. Q현장 SSD-15 문 손잡이 지시선)은 가로틀이 아니다
        hs = [h for h in hruns(self.sh, y0 + GAP_TOL, y1 - GAP_TOL) if h[1] >= self.l - END_TOL and h[2] <= self.r + END_TOL]
        if any(min(b, q) - max(a, p) > 0.1 * w for _, a, b in hs):
            return False
        # 이미 가로로 나뉜 칸이면 그 칸의 위·아래 변 자신이 안쪽 가로틀이다(띠에서 끊겨 있을 때만 근거. 끊김 없이 지나가면 못 가름)
        for e, out in ((y0, y0 <= self.t + GAP_TOL), (y1, y1 >= self.bot - GAP_TOL)):
            if not out:
                hs += hruns(self.sh, e - GAP_TOL, e + GAP_TOL)
        for side in ("l", "r"):
            if (side == "l" and i == 0) or (side == "r" and i + 2 >= len(pos)):
                continue
            a0, b0 = (pos[i - 1], p) if side == "l" else (q, pos[i + 2])
            rail = []
            for y in {y for y, a, b in hs if (abs(b - p) <= GAP_TOL if side == "l" else abs(a - q) <= GAP_TOL)}:
                # 그 높이의 가로틀(다른 세로틀에서 끊긴 조각까지)이 옆 칸 폭을 덮는가
                if sum(max(min(b, b0) - max(a, a0), 0) for y_, a, b in hs if abs(y_ - y) <= 1) >= 0.8 * (b0 - a0):
                    rail.append(y)
            sw = _swings(self.sh, (a0, y0, b0, y1)) if self.bot - y1 <= CELL_GAP else None
            floor = bool(sw) and self.bot - sw[1] <= CELL_GAP     # 바닥까지 내려오는 문짝은 아래 가로틀을 안 그리기도 한다
            if any(y - y0 <= CELL_GAP for y in rail) and (floor or any(y1 - y <= CELL_GAP for y in rail)):
                return True
        return False

    def _unchain(self, pos, kind):
        """붙어 있는 틀 띠들의 합이(치수 경계 양쪽 각각) 굵은 틀 상한을 넘으면 틀로 넘기지 않는다: 촘촘한 세로선(그릴·루버 무늬)을 틀로 지우지 않게."""
        i = 0
        while i < len(kind):
            j = i
            while j < len(kind) and kind[j] != "pane":
                j += 1
            if j - i > 1:
                p, q = pos[i], pos[j]
                cuts = [p] + [c for c in self.bounds if p < c < q] + [q]
                if any(b - a > V_MEMBER + WOBBLE for a, b in zip(cuts, cuts[1:])):
                    kind[i:j] = ["pane" if k == "frame" else k for k in kind[i:j]]
            i = max(j, i + 1)

    # ---- 나누기. 칸 높이(폭)의 80% 이상을 덮는 선으로 나눈다. gate: 그런 선 가운데 이 비율 이상을 덮는 것이 하나라도 있어야 이 방향으로 나눈다
    # (끝까지 지나가는 선이 있는 방향을 먼저 — 한쪽 절반에만 있는 틀을 놓치거나 없는 자리까지 늘리지 않게)
    def _stiles(self, xs, box):
        """양개문 맞댐선을 나눔선 xs 에서 뺀다. 선 양쪽에 문 열림 사선이 있고 바닥까지 닿으며 치수 경계가 아니고, 두 짝의 V 위·아래가 같을 때만
        (Q현장 4곳 모두 같음. 높이가 다르면 한쪽 문 위에 따로 고정창이 있다). 빼는 범위는 문짝 칸 높이까지다: V 가 이 상자 위끝보다 낮으면
        문 위 가로틀로 먼저 나눈 뒤 아래 문짝 칸에서 다시 본다."""
        x0, y0, x1, y1 = box
        if not xs or self.bot - y1 > CELL_GAP:
            return
        pos = [x0] + xs + [x1]
        for k in range(1, len(pos) - 1):
            x, l, r = pos[k], pos[k - 1], pos[k + 1]
            if any(abs(x - c) <= END_TOL for c in self.bounds):
                continue
            if not (_swing_ends_at(self.sh, (l, y0, x, y1), x) and _swing_ends_at(self.sh, (x, y0, r, y1), x)):
                continue
            a, b = _swings(self.sh, (l, y0, x, y1)), _swings(self.sh, (x, y0, r, y1))
            if not a or not b or abs(a[0] - b[0]) > GAP_TOL or abs(a[1] - b[1]) > GAP_TOL:
                continue
            if a[0] - y0 <= CELL_GAP:
                xs.remove(x)
                if not any(abs(x - s) <= 2 for s, *_ in self.stiles):
                    self.stiles.append((x, y0, y1))
            elif any(min(hi, r) - max(lo, l) >= 0.8 * (r - l) for _, lo, hi in hruns(self.sh, a[0] - CELL_GAP, a[0] + GAP_TOL)):
                xs.remove(x)                                  # 문 위 가로틀이 두 짝에 걸쳐 있음 → 가로로 나눈 뒤 위 칸·문짝 칸을 따로 본다

    def _split_v(self, box, gate):
        x0, y0, x1, y1 = box
        xs, cov = [], {}
        for x, lo, hi in vruns(self.sh, x0 + 2, x1 - 2):
            c = (min(hi, y1) - max(lo, y0)) / max(y1 - y0, 1)
            if c >= 0.8:
                if not xs or x - xs[-1] > 2:
                    xs.append(x)
                cov[xs[-1]] = max(c, cov.get(xs[-1], 0))
        self._stiles(xs, box)
        if not xs or max(cov[x] for x in xs) < gate:
            return None
        pos = [x0] + xs + [x1]
        kind = []
        for i, (p, q) in enumerate(zip(pos, pos[1:])):
            if q - p <= GAP_TOL and (not kind or kind[-1] != "same"):
                kind.append("same")                           # 겹쳐 그린 같은 선: 칸도 틀도 아님
            else:
                kind.append("frame" if self._v_member(pos, i, y0, y1) else "pane")
        self._unchain(pos, kind)
        self.members += [("v", p, q, y0, y1) for p, q, k in zip(pos, pos[1:], kind) if k == "frame"]
        return [(p, y0, q, y1) for p, q, k in zip(pos, pos[1:], kind) if k == "pane"]

    def _handle(self, y, lo, hi, box, sw):
        """문 손잡이처럼 문짝 안에 떠 있는 가로선인가: 문 열림 사선(위·아래 범위 sw)이 지나가는 높이에 있고, 양 끝이 어느 세로틀에도 닿지 않고,
        걸친 치수 구간마다 폭의 80% 를 덮지 못함. 마지막 조건 때문에 v60 이 나눔선으로 보던 선은 빼지 않는다(폭 780 문의 530 손잡이가
        문짝 안폭의 80% 를 넘어 가로틀로 읽히던 것)."""
        if not sw or not sw[0] <= y <= sw[1]:
            return False
        return not _touches(self.sh, lo, hi, box) and all(min(hi, b) - max(lo, a) < 0.8 * (b - a) for a, b in self.spans)

    def _split_h(self, box, gate):
        """가로 띠. Q현장 그림은 세로틀 선이 창틀 전체 높이를 지나가 '안쪽 세로틀이 띠에서 끝나는가' 로는 못 가른다. 그래서 두 줄 가로틀은
        홀로 있는(위아래가 모두 칸) 폭 100 이하의 띠일 때만 틀로 보고, 좁은 띠가 연달아 있으면 묶지 않고 칸으로 남긴다(근거를 요구).
        문 열림 사선이 지나가는 띠(문짝 자신의 위·아래 틀, Q현장 SSD-15)는 연달아 있어도 틀이고 상한은 같다."""
        x0, y0, x1, y1 = box
        ys, best = [], 0
        sw = _swings(self.sh, box)
        for y, lo, hi in hruns(self.sh, y0 + 2, y1 - 2):
            share = (min(hi, x1) - max(lo, x0)) / max(x1 - x0, 1)
            if share >= 0.8 and not self._handle(y, lo, hi, box, sw):
                best = max(best, share)
                if not ys or y - ys[-1] > 2:
                    ys.append(y)
        if not ys or best < gate:
            return None
        pos = [y0] + ys + [y1]
        kind = []
        for p, q in zip(pos, pos[1:]):
            if q - p <= GAP_TOL and (not kind or kind[-1] != "same"):
                kind.append("same")
                continue
            k = "pane"
            own = any(p - GAP_TOL <= lo and hi <= q + GAP_TOL and hi - lo >= 0.8 * (q - p) for x, lo, hi in vruns(self.sh, x0 + GAP_TOL, x1 - GAP_TOL))
            if q - p <= H_MEMBER + WOBBLE and not own and not self._band_mark("h", p, q, x0, x1) and not self._band_dim("h", p, q):
                k = "narrow"
                if sw and self.bot - sw[1] <= CELL_GAP and sw[0] - GAP_TOL <= p and q <= sw[1] + GAP_TOL:
                    k = "door"
            kind.append(k)
        real = [k for k in kind if k != "same"]               # 겹쳐 그린 선은 이웃을 따질 때 건너뛴다
        out, n = [], 0
        for p, q, k in zip(pos, pos[1:], kind):
            if k == "same":
                continue
            chain = "narrow" in (real[n - 1] if n else "", real[n + 1] if n + 1 < len(real) else "")
            n += 1
            if k == "door" or (k == "narrow" and not chain):
                self.members.append(("h", p, q, x0, x1))
            else:
                out.append((x0, p, x1, q))
        return out

    def outer_h(self, box):
        """칸의 위·아래에 붙은 가로틀 띠까지 더한 높이(치수로 적는 문 높이에 해당). 한쪽에 더하는 몫은 CELL_GAP 까지."""
        x0, y0, x1, y1 = box
        hs = [(p, q) for ax, p, q, a, b in self.members if ax == "h" and min(b, x1) - max(a, x0) >= 0.8 * (x1 - x0)]
        top, low, more = y0, y1, True
        while more:
            more = False
            for p, q in hs:
                if abs(q - top) <= GAP_TOL and p < top and y0 - p <= CELL_GAP:
                    top, more = p, True
                if abs(p - low) <= GAP_TOL and q > low and q - y1 <= CELL_GAP:
                    low, more = q, True
        return low - top

    def _side(self, x, sgn):
        """묶음 양 끝의 창틀 세로선 자리. 치수 끝에 선이 있으면 그 선, 없으면 안쪽(두 줄 틀이 치수 끝을 사이에 둔 경우), 그것도 없으면 바깥쪽."""
        near = [p for p, lo, hi in vruns(self.sh, x - END_TOL, x + END_TOL) if min(hi, self.bot) - max(lo, self.t) >= 0.8 * (self.bot - self.t)]
        at = [p for p in near if abs(p - x) <= GAP_TOL]
        if at:
            return min(at, key=lambda p: abs(p - x))
        ins = [p for p in near if (p - x) * sgn > 0]
        if ins:
            return min(ins, key=lambda p: abs(p - x))
        return min(near, key=lambda p: abs(p - x)) if near else x

    def read(self):
        """반환: 칸 [(상자 (왼, 위, 오른, 아래), 네 변이 실제 선인가 (왼, 위, 오른, 아래))]."""
        todo, done = [(self._side(self.l, 1), self.t, self._side(self.r, -1), self.bot)], []
        while todo:
            box = todo.pop(0)
            for f, gate in ((self._split_v, 0.98), (self._split_h, 0.98), (self._split_v, 0.8), (self._split_h, 0.8)):
                n = len(self.members)
                got = f(box, gate)
                if got == []:
                    del self.members[n:]                      # 남는 칸이 하나도 없으면 틀로 지우지 않는다: 그 자리도 근거가 있어야 하는 칸이다
                elif got is not None:
                    todo = got + todo
                    break
            else:
                done.append(box)
        out = []
        for x0, y0, x1, y1 in done:
            left, right = (_vline_cover(self.sh, x - 3, x + 3, y0, y1) >= 0.8 for x in (x0, x1))
            top, bottom = (any(min(hi, x1) - max(lo, x0) >= 0.8 * (x1 - x0) for _, lo, hi in hruns(self.sh, y - GAP_TOL, y + GAP_TOL)) for y in (y0, y1))
            out.append(((x0, y0, x1, y1), (left, top, right, bottom)))
        return sorted(out)


def _touches(sh, lo, hi, box):
    """가로선 [lo, hi] 의 어느 한쪽 끝이라도 세로틀에 닿는가: 칸 양 변(바깥쪽 틀 두께 안까지) 또는 칸 높이의 80% 이상인 다른 세로선."""
    x0, y0, x1, y1 = box
    return any(x0 - END_TOL <= e <= x0 + GAP_TOL or x1 - GAP_TOL <= e <= x1 + END_TOL
               or _vline_cover(sh, e - GAP_TOL, e + GAP_TOL, y0, y1) >= 0.8 for e in (lo, hi))


def _loose_lines(sh, box, rd, spans, known, door):
    """칸 안에서 칸을 일부만 가르는 선(높이·폭의 PARTIAL 이상 80% 미만). 반환 까닭 또는 ''. known = 이미 따로 본 세로선 자리(맞댐선 등)는 뺀다.
    묶음 밖까지 나가는 선(지시선)과 양 끝이 어느 틀 선에도 닿지 않는 뜬 선(미서기 화살표, 옆 칸에서 들어온 지시선)은 나눔선 후보가 아니다.
    다만 가로선이 치수 구간 spans = [(왼, 오른)] 가운데 하나라도 폭의 80% 이상을 덮으면 뜬 선이라도 나눔선이 아니라고 단정하지 않는다.
    door: 문짝 칸은 세로선만 본다(Q현장 문짝 칸 62곳에 폭 50~64% 의 손잡이 선이 있음)."""
    x0, y0, x1, y1 = box
    for x, lo, hi in vruns(sh, x0 + GAP_TOL, x1 - GAP_TOL):
        c = (min(hi, y1) - max(lo, y0)) / max(y1 - y0, 1)
        if c < PARTIAL or any(abs(x - s) <= GAP_TOL for s in known) or lo < rd.t - END_TOL or hi > rd.bot + END_TOL:
            continue
        if any(y0 - END_TOL <= e <= y0 + GAP_TOL or y1 - GAP_TOL <= e <= y1 + END_TOL
               or any(min(b, x1) - max(a, x0) >= 0.8 * (x1 - x0) for _, a, b in hruns(sh, e - GAP_TOL, e + GAP_TOL)) for e in (lo, hi)):
            return (f"칸 안 세로선이 칸 높이의 {c * 100:.0f}%만 그려져 있음(칸이 둘인지 못 정함)" if c < 0.8
                    else f"칸 안 세로선 하나로 좁은 띠({_mm(x - x0)}·{_mm(x1 - x)})로만 나뉨(틀인지 칸인지 못 정함)")
    if door:
        return ""
    for y, lo, hi in hruns(sh, y0 + GAP_TOL, y1 - GAP_TOL):
        c = (min(hi, x1) - max(lo, x0)) / max(x1 - x0, 1)
        if c < PARTIAL:
            continue
        if not any(min(hi, b) - max(lo, a) >= 0.8 * (b - a) for a, b in spans) and (
                lo < rd.l - END_TOL or hi > rd.r + END_TOL or not _touches(sh, lo, hi, box)):
            continue
        return f"칸 안 가로선이 칸 폭의 {c * 100:.0f}%만 그려져 있음(칸이 둘인지 못 정함)"
    return ""


def _mm(w):
    """까닭 글에 적는 폭: 소수 한 자리까지(150.3 이 150 으로 보이지 않게)."""
    return f"{round(w, 1):g}" if w < 1000 else f"{w:,.0f}"


ROW_NAME = ("첫째", "둘째", "셋째", "넷째", "다섯째")
TORN_CELL = "칸 경계에 걸친 글자라 어느 칸 것인지 못 정함"
TORN_DIM = "치수 경계에 걸친 글자라 어느 구간 것인지 못 정함"      # 글자의 가운데 절반을 지나는 것이 치수 경계뿐(칸 경계는 없음)


def _band_say(x0, y0, x1, y1, l, t, where):
    """근거 없는 좁은 칸의 까닭에 붙이는 글: 띠의 폭(높이)과 자리. where = _dim_groups 가 묶음에 적은 자리(그림 줄 왼쪽 끝, 묶음이 여럿이면
    그 묶음의 전체 치수, 그림 줄이 여럿이면 몇째 줄) — 사람이 그림에서 찾아갈 값이라 읽는 토막이 아니라 그림 줄 왼쪽 끝에서 잰다.
    t = 그 묶음 창틀의 위 끝."""
    w = where or {}
    row = f"그림 {w['row']} 줄 " if w.get("row") else "그림 "
    grp = f"전체 치수 {w['total']:,.0f} 묶음" if w.get("total") else ""
    if x1 - x0 <= BAND_SAY and x1 - x0 < y1 - y0:
        return f"폭 {_mm(x1 - x0)} 띠({row}왼쪽 끝에서 {round(x0 - w.get('left', l)):,}{', ' * bool(grp)}{grp})가 굵은 틀인지 유리 칸인지 못 가름"
    if y1 - y0 <= BAND_SAY:
        # 높이는 그 묶음 창틀의 위 끝에서 잰다. 한 줄에 놓인 묶음도 위 끝이 서로 다를 수 있어 묶음이 여럿이면 그 묶음의 위 끝이라고 적는다
        top = (row if w.get("row") else "") + grp + "의 " if grp else row
        return f"높이 {_mm(y1 - y0)} 띠({top}위 끝에서 {round(y0 - t):,})가 굵은 틀인지 유리 칸인지 못 가름"
    return ""


def pane_evidence(sh, leaves, t, bot, inner, last, where=None):
    """v61: 이어진 치수 구간들 leaves = [(왼, 오른, 값)] 의 실제 유리 칸마다 재료 근거를 본다.
    글자 하나는 한 칸의 근거로만 쓴다. 치수 경계나 칸 경계가 글자 폭(높이)의 25~75% 를 지나거나, 글자 가운데가 어느 칸 안에도 없이 둘 이상에
    걸치면 어느 칸 것인지 모르므로 근거로 쓰지 않고, 걸친 칸마다 종류 확정의 충돌(amb)로 남긴다(겹친 넓이로 고르지 않는다).
    G 는 네 변이 실제 창틀 선인 칸(문짝 칸은 양옆 선)에서만, F 는 네 변이 실제 선인 칸에서만 근거다. 칸의 위·아래 끝에는 그 치수 구간 폭의
    80% 이상을 덮는 가로선도 있어야 한다. 칸 사이 치수 경계에 세로틀이 없으면(한 칸이 두 구간에 걸침) 합치기 전 구간마다 자기 근거와 위·아래
    가로틀이 있어야 한다(합친 칸에서는 F 를 근거로 쓰지 않음). 유리 기호 없이 문짝 칸으로 넘기는 것은 칸 높이(위·아래 틀 포함)가
    문 높이(DOOR_MIN_H) 이상이고, 열림 사선이 치수 구간 폭에 견줘 충분히 크거나 나란한 짝에 기호가 있을 때만이다(기호 없는 열리는 창은
    근거가 빠진 칸. 높이만 보면 1,700 짜리 창 여러 짝이 문으로 넘어간다).
    last: 마지막 구간이 묶음 끝인가(끝 바깥 경계에 걸친 글자를 20 까지 받는다).
    where: 까닭 글에 적을 자리의 기준(_dim_groups 의 묶음 where). 없으면 이 구간들의 왼쪽 끝이 그림 왼쪽 끝이다.
    반환 dict(panes=[dict(box, edges, parts, kind, marks, at, amb, over=[(구간 자리, 'G'|'F', 있는 글자를 근거로 못 쓴 까닭, 글자)], f, door, stile, closed,
              bad=[(종류, 까닭)])], fails=[(구간 값, 'shape'|'mat', 까닭, 구간 자리들)], notes=[경계 표시], diff=[종류가 다른 까닭], door_hold=까닭,
              stray=칸에 못 붙인 유리 기호, lost=[(그 가운데 어느 칸에도 닿지 않은 기호, 글자)], members, stiles)."""
    from .tempered_glass import DOOR_MIN_H as door_h
    rd = _Reader(sh, leaves, t, bot, inner)
    panes = [dict(box=b, edges=e, g=[], at=[], f=[], bad=[], amb=set(), over=[]) for b, e in rd.read()]
    out = {"panes": panes, "fails": [], "notes": [], "diff": [], "door_hold": "", "stray": set(), "lost": [], "members": rd.members, "stiles": rd.stiles}
    r = leaves[-1][1]

    def _leaf_of(x):
        for i, (a, b, _) in enumerate(leaves):
            if a < x < b:
                return i
        return len(leaves) - 1 if last and r <= x <= r + 20 else None

    def _covers(i, y0, y1):
        a, b, _ = leaves[i]
        return any(min(hi, b) - max(lo, a) >= 0.8 * (b - a) for _, lo, hi in hruns(sh, y0, y1))
    ends = [(_covers(i, t - GAP_TOL, t + CELL_GAP), _covers(i, bot - CELL_GAP, bot + GAP_TOL)) for i in range(len(leaves))]
    for p in panes:
        x0, y0, x1, y1 = p["box"]
        cut = [i for i, (a, _, _) in enumerate(leaves) if i and x0 + END_TOL < a < x1 - END_TOL]
        if cut:
            p["parts"] = list(range(cut[0] - 1, cut[-1] + 1))
        else:
            p["parts"] = [max(range(len(leaves)), key=lambda i: min(leaves[i][1], x1) - max(leaves[i][0], x0))]
        e = p["edges"]
        p["edges"] = (e[0], e[1] and (y0 > t + CELL_GAP or all(ends[i][0] for i in p["parts"])),
                      e[2], e[3] and (y1 < bot - CELL_GAP or all(ends[i][1] for i in p["parts"])))
        p["stile"] = [s for s, a, b in rd.stiles if x0 < s < x1 and min(b, y1) - max(a, y0) > 0]

    def _torn(v):
        """글자 폭(높이)의 25~75% 를 지나는 경계가 있는가: 치수 경계, 그리고 이웃한 두 칸(좌우·위아래) 사이의 가운데.
        글자 가운데 자리의 칸뿐 아니라 글자에 1/4 이상 걸친 칸도 본다(위 두 칸과 아래 한 칸이 만나는 자리의 글자).
        반환 None(없음) 또는 그 경계 양쪽 칸 목록(글자가 틀 띠에만 놓여 한쪽 칸에 닿지 않아도 두 칸 모두. 치수 경계는 빈 목록)."""
        row = sorted((p for p in panes if p["box"][1] < v.cy < p["box"][3]), key=lambda p: p["box"][0])
        seps = ([(c, ()) for c in rd.bounds] + [((p["box"][2] + q["box"][0]) / 2, (p, q)) for p, q in zip(row, row[1:])], [])
        box = (v.x0, v.y0, v.x1, v.y1)
        by = [p for p in panes if all(p["box"][k] < box[k + 2] + CELL_GAP and p["box"][k + 2] > box[k] - CELL_GAP for k in (0, 1))]
        hit = []
        for k in (0, 1):
            o = 1 - k
            side = [p for p in by if min(p["box"][o + 2], box[o + 2]) - max(p["box"][o], box[o]) >= 0.25 * (box[o + 2] - box[o])]
            for p in side:
                nxt = [q for q in side if q["box"][k] >= p["box"][k + 2] - GAP_TOL]
                if nxt:
                    q = min(nxt, key=lambda q: q["box"][k])
                    seps[k].append(((p["box"][k + 2] + q["box"][k]) / 2, (p, q)))
            w = box[k + 2] - box[k]
            hit += [pq for c, pq in seps[k] if box[k] + 0.25 * w <= c <= box[k] + 0.75 * w]
        return [p for p in panes if any(p is q for pq in hit for q in pq)] if hit else None
    # 글자 → 칸(하나씩만)
    for v in inner:
        s = v.text.strip()
        glaz, fix = GLAZING.fullmatch(s), FIX.fullmatch(s)
        if not (glaz or fix):
            continue
        s, what = s.upper(), "G" if glaz else "F"
        i = _leaf_of(v.cx)
        near = [p for p in panes if min(v.x1, p["box"][2]) - max(v.x0, p["box"][0]) > 0 and min(v.y1, p["box"][3]) - max(v.y0, p["box"][1]) > 0]
        own = [p for p in panes if p["box"][0] < v.cx < p["box"][2] and p["box"][1] < v.cy < p["box"][3]]
        torn = _torn(v)
        if torn is not None or (not own and len(near) > 1):
            say = TORN_DIM if torn == [] else TORN_CELL
            for p in near + [q for q in torn or [] if not any(q is p for p in near)]:
                p["over"].append((None, what, ("F 가 " if fix else f"유리 기호({s})는 ") + say, v))
                if glaz:
                    p["amb"].add(s)
            if glaz and i is not None:
                out["stray"].add(s)
                if not near:
                    out["lost"].append((s, v))
            continue
        if glaz and not own:
            own = near                                        # 가운데가 창틀 띠나 묶음 끝 밖이고 걸친 칸이 하나뿐인 글자(Q현장 SSD-13 오른쪽 G1)
        if i is not None and own and i in own[0]["parts"]:
            if glaz:
                own[0]["g"].append((i, s))
                own[0]["at"].append((v.cx, v.cy))             # 기호 자리(문짝과 구간을 나눠 쓰는 칸 확인용)
                continue
            why = _f_why(sh, v, own[0]["box"], (leaves[own[0]["parts"][0]][0], leaves[own[0]["parts"][-1]][1]), (leaves[0][0], t, r, bot))
            if why:
                own[0]["over"].append((i, "F", why, v))
            else:
                own[0]["f"].append(i)
            continue
        for p in own:
            p["over"].append((i, what, ("F 가" if fix else f"유리 기호({s})가") + " 이 칸의 치수 구간 밖에 적혀 있음", v))
        if fix and not own:
            for p in near:
                p["over"].append((i, "F", "F 가 틀 선에 걸침", v))
        if glaz and i is not None:
            out["stray"].add(s)                               # 근거로는 못 쓰지만 종류 대조에서는 빠뜨리지 않는다
            for p in own:
                p["amb"].add(s)
            if not near:
                out["lost"].append((s, v))

    def _missing(val, over, i=None):
        """유리 근거가 없는 까닭의 앞부분. 글자가 있는데 근거로 쓰지 못한 것이면 '없음'이라고 적지 않고 못 쓴 까닭을 적는다.
        over = 칸의 못 쓴 글자 목록, i = 그 가운데 이 치수 구간의 것만(None 이면 모두). 경계에 걸친 글자는 구간이 정해지지 않았으므로(j 가 None)
        글자의 가로 범위가 이 구간과 겹치는 것만."""
        def _here(j, v):
            return i is None or j == i or (j is None and v.x0 < leaves[i][1] and v.x1 > leaves[i][0])
        g, f = (next((w for j, k, w, v in over if k == what and _here(j, v)), "") for what in "GF")
        if g:
            return f"구간 {val:g} 의 {g}" + (f", {f}" if f else "") + "(근거로 쓰지 못함)"
        if f:
            return f"구간 {val:g} 에 유리 기호(G숫자)가 없고 {f}(근거로 쓰지 못함)"
        return f"구간 {val:g} 에 유리 기호(G숫자)도 고정 표시(F)도 없음"
    count = defaultdict(int)
    for p in panes:
        for i in p["parts"]:
            count[i] += 1

    def _mate(p):
        """양개문처럼 같은 치수 구간에 나란한(위·아래가 같은) 다른 문짝 칸에 유리 기호가 있는가."""
        return any(q is not p and q["g"] and q["parts"] == p["parts"] and abs(q["box"][1] - p["box"][1]) <= GAP_TOL
                   and abs(q["box"][3] - p["box"][3]) <= GAP_TOL and _door_cell(sh, q["box"], bot) for q in panes)
    for p in panes:
        x0, y0, x1, y1 = box = p["box"]
        left, top, right, bottom = p["edges"]
        parts = p["parts"]
        p["closed"] = all(p["edges"])
        p["door"] = door = bool(p["stile"]) or _door_cell(sh, box, bot)
        wide = _door_cell(sh, (leaves[parts[0]][0], y0, leaves[parts[-1]][1], y1), bot)      # 치수 구간 폭에 견줘도 문짝 열림 표시인가
        p["marks"] = {s for _, s in p["g"]}
        sides = left and right
        framed = sides and ((top and bottom) or (door and wide))
        vals = [leaves[i][2] for i in parts]

        def bad(kind, why, at=None):
            p["bad"].append((kind, why))
            out["fails"].append((vals[0] if at is None else leaves[at][2], kind, why, tuple(parts) if at is None else (at,)))

        band = _band_say(x0, y0, x1, y1, rd.l, t, where)
        if len(parts) > 1 and x0 > leaves[parts[0]][0] + END_TOL and x1 < leaves[parts[-1]][1] - END_TOL:
            # 양 끝이 모두 치수 구간 안쪽인 칸: 치수 경계에 놓인 띠이지 '세로틀이 없는 칸'이 아니다
            p["kind"] = ""
            name = "+".join(f"{v:g}" for v in vals)
            bad("shape", f"구간 {name} 의 치수 경계에 있는 " + (band or f"폭 {_mm(x1 - x0)} 칸을 치수가 가로지름(칸과 치수가 맞지 않음)"))
            continue
        if len(parts) > 1:
            # 치수 경계에 세로틀이 없는 칸
            name = "+".join(f"{v:g}" for v in vals)
            p["kind"] = "G" if p["g"] else "F"
            seen = list(p["stile"])
            for i in parts[1:]:
                near = [(min(hi, y1) - max(lo, y0), x) for x, lo, hi in vruns(sh, leaves[i][0] - END_TOL, leaves[i][0] + END_TOL)]
                c = max([q for q, _ in near] or [0])
                if c > 5:
                    seen += [x for _, x in near]
                    bad("shape", f"구간 {name} 의 치수 경계 세로틀이 칸 높이의 {c / (y1 - y0) * 100:.0f}%만 그려져 있음(한 칸인지 못 정함)")
            for i in parts:
                a, b = max(leaves[i][0], x0), min(leaves[i][1], x1)
                for y, side in ((y0, "위"), (y1, "아래")):
                    if not any(min(hi, b) - max(lo, a) >= 0.95 * (b - a) for _, lo, hi in hruns(sh, y - GAP_TOL, y + GAP_TOL)):
                        bad("shape", f"구간 {name} 사이에 세로틀이 없는 칸인데 구간 {leaves[i][2]:g} 의 {side} 창틀 선이 그 구간 폭을 다 덮지 않음", i)
            for y, lo, hi in hruns(sh, y0 + GAP_TOL, y1 - GAP_TOL):
                if any(min(hi, b, x1) - max(lo, a, x0) >= 0.8 * (min(b, x1) - max(a, x0)) for a, b, _ in (leaves[i] for i in parts)):
                    bad("shape", f"구간 {name} 사이에 세로틀이 없는데 가로틀 높이가 구간마다 다름(한 칸인지 못 정함)")
                    break
            loose = _loose_lines(sh, box, rd, [leaves[i][:2] for i in parts], seen, door)
            if loose:
                bad("shape", f"구간 {name}: {loose}")
            if not framed or (p["f"] and not p["closed"]):
                bad("shape", f"구간 {name} 칸이 창틀로 닫혀 있지 않음(네 변이 실제 선이 아님)")
            per, doors = [], []
            for i in parts:
                a, b, val = leaves[i]
                g = {s for j, s in p["g"] if j == i}
                if not g:
                    # F 는 세로틀로 닫힌 칸에서만 근거다(v60 과 같음). 경계 세로틀이 없으면 유리 기호가 구간마다 있어야 한다
                    bad("mat", f"구간 {name} 사이에 세로틀이 없는 칸인데 " + (
                        f"구간 {val:g} 에 유리 기호 없이 F 만 있음(그 구간이 세로틀로 닫혀 있지 않아 F 를 근거로 쓰지 않음)" if i in p["f"] else _missing(val, p["over"], i)), i)
                if g:
                    per.append(g)
                if _door_cell(sh, (max(a, x0), y0, min(b, x1), y1), bot):
                    doors.append(val)
            if any(g != per[0] or len(g) > 1 for g in per):
                out["diff"].append(f"치수 경계에 세로틀이 없는 칸(구간 {name})의 유리 기호가 구간마다 다름({'/'.join(sorted(p['marks']))})")
            out["notes"].append(f"구간 {name} 의 치수 경계에 세로틀이 없음(한 칸으로 봄, 구간마다 유리 근거 있음) — 경계 확인")
            if doors or door:
                out["door_hold"] = f"구간 {name} 의 치수 경계에 세로틀이 없어 문짝과 옆 칸의 경계를 확인하지 못함(문짝 차감 근거로 쓰지 않음)"
            continue
        val = vals[0]
        loose = _loose_lines(sh, box, rd, [leaves[parts[0]][:2]], p["stile"], door)
        if loose:
            bad("shape", f"구간 {val:g}: {loose}")
        if p["g"] and framed:
            p["kind"] = "G"
        elif p["f"] and p["closed"]:
            p["kind"] = "F"
        elif door and sides and rd.outer_h(box) >= door_h - 1 and (wide or _mate(p)):
            p["kind"] = "door"
        else:
            p["kind"] = ""
            if p["g"] or p["f"]:
                miss = "·".join(n for n, ok in zip(("왼쪽", "위", "오른쪽", "아래"), p["edges"]) if not ok)
                bad("shape", f"구간 {val:g} 의 유리 기호 칸이 창틀로 닫혀 있지 않음({miss} 변이 실제 선이 아님)")
            else:
                more = f"(실제 칸 {count[parts[0]]}개 가운데 {x1 - x0:.0f}×{y1 - y0:.0f} 칸)" if count[parts[0]] > 1 else ""
                bad("mat", _missing(val, p["over"]) + more + (f" — {band}" if band else ""))
    for i, (a, b, val) in enumerate(leaves):
        ks = {p["kind"] for p in panes if i in p["parts"]}
        if not ks or (ks == {"door"}):
            # 문짝 칸만 있고 G·F 가 하나도 없는 구간(그 구간의 유리 근거 없음)
            out["fails"].append((val, "mat", _missing(val, [w for p in panes if i in p["parts"] for w in p["over"]], i), (i,)))
    return out


def _fail_text(fails):
    """실패 까닭: 그림 형태 문제와 재료 근거 문제가 같이 있으면 둘 다(종류마다 첫 까닭)."""
    seen, out = set(), []
    for _, kind, why, *_ in fails:
        if kind not in seen:
            seen.add(kind)
            out.append(why)
    return "; ".join(dict.fromkeys(out))


def _runs_of(leaves, skip):
    """치수 구간 목록을 건너뛸 구간(skip(a, b))에서 끊어 이어진 덩어리로. 반환 [(구간 목록, 묶음 끝까지 닿는가)]."""
    out, cur = [], []
    for i, q in enumerate(leaves):
        if skip(q[0], q[1]):
            if cur:
                out.append((cur, False))
            cur = []
            continue
        cur.append(q)
    if cur:
        out.append((cur, True))
    return out


def _row_texts(sh, l, r, t, b):
    return [v for v in sh.texts if l - 2 <= v.cx <= r + 20 and t - 5 <= v.cy <= b + 5]


def _beside_door(sh, p, leaves, doors, texts):
    """문짝과 치수 구간을 나눠 쓰는 고정 칸(문 위·문 옆)의 재료 표시를 확정 근거로 쓰지 못하는 까닭 또는 ''.
    이런 칸은 자기 치수가 없어 v60 은 문 높이로 자른 자리에서만 근거를 찾았다. 실제 칸으로 읽게 된 뒤에도 그보다 넓게 확정하지 않는다:
    문 옆 칸의 유리 기호는 문 높이 안에 있어야 하고, F 만 있는 칸은 문 위 가로틀이 구간 폭의 80% 이상일 때 그 위나 아래에 온전히 든 칸이고
    칸 가까이에 다른 유리 기호가 없어야 한다."""
    x0, y0, x1, y1 = p["box"]
    top = min(d[1] for d in doors)
    if any(d[0] - 20 <= x <= d[2] + 20 and d[1] + 30 < y <= d[3] + 30 for x, y in p["at"] for d in doors):
        return "유리 기호가 문짝 치수 자리에 닿아 있어 어느 칸 것인지 못 정함"
    above = y1 <= top + 30
    if any((y0 if above else max(y0, top)) - GAP_TOL <= y <= y1 + GAP_TOL for _, y in p["at"]):
        return ""
    if p["at"]:
        return ("유리 기호가 칸 밖 창틀에 걸쳐 있음" if above else "유리 기호가 문 높이 안에 없음") + "(문짝과 치수 구간을 나눠 쓰는 칸이라 이것만으로 확정하지 않음)"
    by = {v.text.strip().upper() for v in texts if GLAZING.fullmatch(v.text.strip()) and v.x0 < x1 and v.x1 > x0
          and y0 - CELL_GAP < v.cy < y1 + CELL_GAP}
    if by:
        return f"F 말고 유리 기호 {'/'.join(sorted(by))} 가 칸 경계 가까이에 있어 어느 칸 것인지 못 정함"
    if p["f"]:
        rail = all(any(min(hi, b) - max(lo, a) >= 0.8 * (b - a) for _, lo, hi in hruns(sh, top - CELL_GAP, top + GAP_TOL)) for a, b in leaves)
        if rail and (above or y0 >= top - 35):
            return ""
    return "고정창 기호 없이 F 만 있음(문짝과 치수 구간을 나눠 쓰는 칸이라 이것만으로 확정하지 않음)"


def _amb_say(p):
    """칸에 걸친 채 어느 것인지 못 정한 유리 기호의 글. 걸친 것이 치수 경계뿐이면(칸은 하나) 구간을 못 정한 것이라고 적는다."""
    dim = all(w.endswith(TORN_DIM) for _, k, w, _ in p["over"] if k == "G")
    return ("의 치수 경계에" if dim else "에") + f" 걸친 유리 기호 {'/'.join(sorted(p['amb']))} 가 어느 {'구간' if dim else '칸'} 것인지 못 정함"


def fixed_panes_check(sh, rows, boxes, kinds):
    """v61 (나): 문짝을 뺀 뒤 남는 고정 칸을 실제 칸에서 하나씩 확인한다(문짝 바로 위·사이·옆·낮은 문짝 위·문짝 없는 구간 전부).
    rows = [(위, 아래, [(이어진 구간 목록, 묶음 끝인가)], 자리 기준(없어도 됨))] 그림 줄·묶음마다, boxes = 문짝 치수 상자(시트 좌표), kinds = (문짝 기호, 고정창 기호) 또는 ().
    문짝 치수 상자는 '어느 칸이 문짝인가'에만 쓰고 창틀 선으로 쓰지 않는다. 반환 (참/거짓, 까닭, 까닭이 칸 읽기 실패인가)."""
    door_mark, fixed_mark = kinds if kinds else (None, None)
    used, held = set(), set()
    mat = shape = ""              # 재료 근거 문제와 칸 읽기 문제를 따로 모아 둘 다 적는다
    for t, b, runs, *where in rows:
        for leaves, last in runs:
            l, r = leaves[0][0], leaves[-1][1]
            doors = [(k, d) for k, d in enumerate(boxes) if min(r, d[2]) - max(l, d[0]) > 2 and d[1] >= t - 30 and d[3] <= b + 30]
            used.update(k for k, _ in doors)
            for a, c, val in leaves:
                # 문짝 자리는 치수 구간을 거의 다 차지하거나(두 구간에 걸친 문) 구간 안에 거의 다 들어야 한다. 옆 구간에 조금만 걸치면 문짝 자리와
                # 치수가 어긋난 것이라 어느 구간이 문짝인지 정하지 않는다
                for _, d in doors:
                    lap = min(c, d[2]) - max(a, d[0])
                    if lap > 2 and lap < 0.8 * (c - a) and lap < 0.8 * (d[2] - d[0]):
                        shape = shape or f"칸을 나누지 못함: 문짝 치수 자리가 구간 {val:.0f} 에 일부만 걸쳐 있음(치수 경계와 어긋남)"
            texts = _row_texts(sh, l, r, t, b)
            ev = pane_evidence(sh, leaves, t, b, texts, last, *where)
            for s, v in ev["lost"] if kinds else ():
                # 어느 칸에도 닿지 않게 넓은 창틀 위에 적힌 기호: 가장 가까운 칸이 문짝이면 문짝 기호, 아니면 고정창 기호여야 한다
                far = [(max(q[0] - v.cx, 0, v.cx - q[2]) ** 2 + max(q[1] - v.cy, 0, v.cy - q[3]) ** 2, q) for q in (p["box"] for p in ev["panes"])]
                want = {door_mark if any(min(q[2], d[2]) - max(q[0], d[0]) > GAP_TOL and min(q[3], d[3]) - max(q[1], d[1]) > GAP_TOL for _, d in doors)
                        else fixed_mark for k, q in far if k ** 0.5 <= min(far, key=lambda e: e[0])[0] ** 0.5 + GAP_TOL}
                if want != {s}:
                    mat = mat or f"창틀 위에 적힌 유리 기호 {s} 가 옆 칸 유리({'/'.join(sorted(want))})와 다름(어느 칸 것인지 못 정함)"
            for p in ev["panes"]:
                x0, y0, x1, y1 = p["box"]
                val = "+".join(f"{leaves[i][2]:.0f}" for i in p["parts"])
                # 문짝 칸은 문짝 치수 상자 안에 들어 있어야 한다(Q현장 실측: 네 변 모두 언제나 안쪽). 어느 변이든 벗어나면 문짝이 아닌
                # 공간이 그 칸에 남아 있는 것이므로 면적 비율로 없애지 않는다
                ov = [(k, d) for k, d in doors if min(x1, d[2]) - max(x0, d[0]) > GAP_TOL and min(y1, d[3]) - max(y0, d[1]) > GAP_TOL]
                if ov:
                    held.update(k for k, _ in ov)
                    d = ov[0][1]
                    if len(ov) > 1 or x0 < d[0] - GAP_TOL or y0 < d[1] - GAP_TOL or x1 > d[2] + GAP_TOL or y1 > d[3] + GAP_TOL:
                        shape = shape or f"칸을 나누지 못함: 구간 {val} 의 문짝 치수 자리와 고정 칸 사이에 실제 창틀 선이 없음"
                        continue
                    if door_mark and p["amb"] - {door_mark}:
                        mat = mat or f"구간 {val} 문짝 칸" + _amb_say(p)
                    if door_mark and p["marks"] - {door_mark}:
                        mat = mat or f"구간 {val} 문짝 칸의 유리 기호 {'/'.join(sorted(p['marks']))} ≠ 문짝 {door_mark}"
                    elif p["f"]:
                        mat = mat or f"구간 {val} 문짝 칸에 고정 표시(F)가 있음"
                    continue
                over = [d for _, d in doors if min(x1, d[2]) - max(x0, d[0]) > 2]
                same = [d for _, d in doors if any(min(leaves[i][1], d[2]) - max(leaves[i][0], d[0]) > 2 for i in p["parts"])]
                spot = "문 위 고정 칸" if over else ("문 옆 고정 칸" if same else "구간")
                if p["kind"] == "door" or p["door"]:
                    shape = shape or f"칸을 나누지 못함: {spot} {val} 에 문짝 판독에 없는 열림 표시가 있음"
                elif not p["closed"]:
                    miss = "·".join(n for n, ok in zip(("왼쪽", "위", "오른쪽", "아래"), p["edges"]) if not ok)
                    shape = shape or f"칸을 나누지 못함: {spot} {val} 의 {miss} 변이 실제 창틀 선이 아님"
                elif any(kd == "shape" for kd, _ in p["bad"]):
                    shape = shape or "칸을 나누지 못함: " + next(w for kd, w in p["bad"] if kd == "shape")
                if fixed_mark and p["marks"] and p["marks"] != {fixed_mark}:
                    mat = mat or f"{spot} {val} 의 유리 기호 {'/'.join(sorted(p['marks']))} ≠ 고정창 {fixed_mark}"
                elif fixed_mark and p["amb"] - {fixed_mark}:
                    mat = mat or f"{spot} {val} " + _amb_say(p)
                elif not (p["g"] or p["f"]) or any(kd == "mat" for kd, _ in p["bad"]):
                    lost = next((w for _, _, w, _ in p["over"]), "")     # 글자는 있는데 근거로 못 쓴 까닭
                    mat = mat or (f"{spot} {val} 에 고정창 재료 근거(고정창 기호{' ' + fixed_mark if fixed_mark else ''} 또는 칸 안 F)가 없음"
                                  + (f": {lost}(근거로 쓰지 못함)" if lost else ""))
                elif same:
                    held_by = _beside_door(sh, p, [leaves[i][:2] for i in p["parts"]], same, texts)
                    mat = mat or (f"{spot} {val} 의 {held_by}" if held_by else "")
    if len(used) != len(boxes):
        shape = shape or "문짝 판독 상자 가운데 유리 범위 검산의 그림 줄 안에 들지 않는 것이 있음"
    elif used - held:
        shape = shape or "칸을 나누지 못함: 문짝 치수 자리에 맞는 실제 칸이 없음"
    return not (mat or shape), "; ".join(x for x in (shape, mat) if x), bool(shape)


def _bottom_state(sh, band, x0, x1):
    """v60 (나)8: X표 자리 [x0, x1] 아래쪽 가로선. 같은 직선 위의 끊긴 선분을 이은 뒤, 그 그림 줄(같은 띠의 묶음 전체) 양 끝을
    둘 다 100 넘게 벗어난 선만 바닥선으로 본다. 반환 'frame'(창틀 가로선) / 'one'(한쪽 끝만 벗어남 — 바닥선인지 못 가름) / None."""
    lo, hi = min(g["l"] for g in band) - 100, max(g["r"] for g in band) + 100
    state = None
    for g in band:
        for _, a, b in hruns(sh, g["b"] - CELL_GAP, g["b"] + 30):
            if min(b, x1) - max(a, x0) <= 10:
                continue
            out_l, out_r = a < lo, b > hi
            if out_l and out_r:
                continue                     # 바닥선
            if out_l or out_r:
                state = "one"
                continue
            return "frame"
    return state


def _bottom_frame(sh, band, x0, x1):
    """X표 자리 아래쪽에 창틀 가로선이 지나가는가(바닥선이라고 가를 수 없는 선 포함). _bottom_state 참고."""
    return _bottom_state(sh, band, x0, x1) is not None


BOTTOM_WHY = {"frame": "X표 자리에 아래 창틀 가로선이 지나감",
              "one": "X표 자리 아래 가로선이 그림 한쪽 끝 밖으로만 이어짐(바닥선인지 창틀인지 못 가름)"}


def _lone_ok(sh, g, panes):
    """v59 보완 1 / v60 (가)5: 치수 하나짜리 묶음 g 가 창틀로 닫힌 칸 하나인가. 치수 양 끝의 세로틀은 glass_extent (5)에서 확인했다.
    v61: 유리 범위 검산과 같은 실제 칸(pane_evidence)으로 본다. 칸이 정확히 하나(굵은 틀 띠는 칸이 아님), 네 변이 실제 선, 열림 표시(사선) 없음,
    그 칸에 G 기호 또는 F 근거."""
    if len(panes) != 1 or panes[0]["stile"]:
        return False                         # 맞댐선이 든 칸은 문짝 두 짝(칸 하나가 아님)
    p = panes[0]
    a, b, _ = g["leaves"][0]
    # v60 보완 3 그대로: 치수 끝에서 150 넘게 안쪽에 실제 세로선(끊긴 선분은 이어서, 칸 높이의 80% 이상)이 있으면 칸 하나가 아님
    if any(a + CELL_GAP < x < b - CELL_GAP and min(hi, g["b"]) - max(lo, g["t"]) >= 0.8 * (g["b"] - g["t"]) for x, lo, hi in vruns(sh, a + CELL_GAP, b - CELL_GAP)):
        return False
    return p["closed"] and p["kind"] in ("G", "F") and not p["bad"] and not _swing_in(sh, p["box"])


def _dim_groups(sh, region):
    """그림의 가로 치수를 그림 줄(띠)·묶음(전체 치수)·부분 치수로 나눈다. 반환 (묶음 목록 또는 None(치수 없음), 문제 목록).
    묶음 = {l, r, total, leaves=[(왼, 오른, 값)], y=치수 줄 아래 끝, band=그림 줄 번호, where=까닭 글에 적을 자리의 기준}."""
    dims = [d for d in sh.dims or [] if d.get("o") == "h" and _inside(d["tx"], d["ty"], region) and d["val"] > 0]
    if not dims:
        return None, []
    # (1) 치수 줄을 그림(띠)별로 나눈다: 세로로 1,500 넘게 떨어진 치수는 다른 그림
    dims.sort(key=lambda d: d["ty"])
    bands, cur = [], [dims[0]]
    for d in dims[1:]:
        if d["ty"] - cur[-1]["ty"] > 1500:
            bands.append(cur)
            cur = [d]
        else:
            cur.append(d)
    bands.append(cur)
    groups, problems = [], []
    for bi, band in enumerate(bands):
        sp = [(min(d["span"]), max(d["span"]), d["val"]) for d in band]
        for a, b, v in sp:
            if abs((b - a) - v) > 2:
                problems.append(f"치수 {v:g} 의 글과 치수선 길이가 다름")
        # 가장 잘게 나뉜 치수: 안에 다른 치수를 품지 않는 것
        leaves = [s for s in sp if not any(o is not s and o[0] >= s[0] - 2 and o[1] <= s[1] + 2 and o[1] - o[0] < s[1] - s[0] - 2 for o in sp)]
        uniq = []
        for s in sorted(leaves):
            if uniq and abs(s[0] - uniq[-1][0]) <= 2 and abs(s[1] - uniq[-1][1]) <= 2:
                continue                                   # 같은 구간을 두 줄에서 잰 것은 한 번만(겹침 검사에서 걸러짐)
            uniq.append(s)
        for p, q in zip(uniq, uniq[1:]):
            if q[0] < p[1] - 2:
                problems.append(f"부분 치수 {p[2]:g}·{q[2]:g} 가 서로 겹침")
        y_dim = max(d["ty"] for d in band)
        # 묶음 = 다른 치수 안에 들지 않는 가장 바깥 치수(전체 치수). 그 안의 부분 치수가 빈틈·겹침 없이 양 끝까지 채워야 한다.
        tops = []
        for s in sorted(sp):
            if any(o is not s and o[0] <= s[0] + 2 and o[1] >= s[1] - 2 and o[1] - o[0] > s[1] - s[0] + 2 for o in sp):
                continue
            if tops and abs(s[0] - tops[-1][0]) <= 2 and abs(s[1] - tops[-1][1]) <= 2:
                continue
            tops.append(s)
        for p, q in zip(tops, tops[1:]):
            if q[0] < p[1] - 2:
                problems.append(f"전체 치수 {p[2]:g}·{q[2]:g} 가 서로 겹침")
        for top in tops:
            r = [s for s in uniq if s[0] >= top[0] - 2 and s[1] <= top[1] + 2]
            ok_chain = (r and abs(r[0][0] - top[0]) <= 2 and abs(r[-1][1] - top[1]) <= 2
                        and all(abs(q[0] - p[1]) <= 2 for p, q in zip(r, r[1:])))
            if not ok_chain:
                problems.append(f"전체 치수 {top[2]:g} 를 부분 치수가 빈틈 없이 채우지 않음")
                continue
            if abs(sum(s[2] for s in r) - top[2]) > 2:
                problems.append(f"부분 치수 합 {sum(s[2] for s in r):g} ≠ 전체 치수 {top[2]:g}")
                continue
            ends = {x for s in r for x in s[:2]}
            for a, b, v in sp:
                if top[0] - 2 <= a and b <= top[1] + 2 and (a, b, v) not in r and (
                        not any(abs(a - e) <= 2 for e in ends) or not any(abs(b - e) <= 2 for e in ends)):
                    problems.append(f"중간 치수 {v:g} 의 끝이 부분 치수 경계와 맞지 않음")
            groups.append({"l": top[0], "r": top[1], "total": top[2], "leaves": r, "y": y_dim, "band": bi})
    rows = sorted({g["band"] for g in groups})
    for g in groups:
        # 까닭 글에 적을 자리의 기준: 그림 줄 맨 왼쪽, 그 줄에 묶음이 여럿이면 이 묶음의 전체 치수, 그림 줄이 여럿이면 몇째 줄
        row, k = [q for q in groups if q["band"] == g["band"]], rows.index(g["band"])
        g["where"] = {"left": min(q["l"] for q in row), "total": g["total"] if len(row) > 1 else None,
                      "row": "" if len(rows) < 2 else ROW_NAME[k] if k < len(ROW_NAME) else f"{k + 1}번째"}
    return groups, problems


def _mark_problem(sh, marks):
    """그림의 유리 기호를 범례에서 유리 재료로 읽지 못하는 까닭 또는 ''. G기호가 하나도 없고 F 만 있는 그림은 범례가 필요 없다."""
    if not marks:
        return ""
    legend, lwhy = legend_table(sh)
    if lwhy:
        return lwhy
    k = next((k for k in sorted(marks) if k not in legend or "유리" not in legend[k] or NEG.search(legend[k])), None)
    return f"그림 기호 {k} 를 범례에서 유리 재료로 읽지 못함" if k else ""


def _skip_kind(e):
    """창틀 없는 구간 목록 한 줄의 종류: 'ex'(뺀 구간) 또는 'dup'(이어 그린 조각). v59 형식(5개 값)은 'ex'."""
    return e[5] if len(e) > 5 else "ex"


def _same_row(e, g):
    """v60 (가)1: 뺀 구간·이어 그린 조각 e 가 묶음 g 와 같은 그림 줄(같은 치수 줄 위치)인가. 줄 정보가 없는 v59 형식은 맞는 것으로 본다."""
    return len(e) < 7 or e[6] is None or abs(g["y"] - e[6]) <= 5


def _is_dup(g, dups):
    """묶음 g 가 한 번만 세는 조각 dups 가운데 하나인가(같은 그림 줄·같은 양 끝)."""
    return any(abs(g["l"] - e[0]) <= 2 and abs(g["r"] - e[2]) <= 2 and _same_row(e, g) for e in dups)


def glass_extent(sh, region, width, height, spec, summed=False, skip=None, xmerge=None, given=None):
    """v58 계획 3번: 그림에서 유리가 들어가는 범위가 틀 전체(W×H)인지. 모든 조건을 통과해야 ok.
    반환 dict(ok, why, groups=[(왼, 오른, 위, 아래, 전체 치수)], marks={기호}, mats={기호: 범례 재료}, legend_why, kind_why).
    v59 (나) skip: 창틀 없는 구간으로 뺀 구간(frameless 결과의 excluded·dup). 그 구간과 그 X표는 검사에서 빼고
    나머지 구간으로 본다(통과하면 유리 면적은 창호 조각 합). None 이면 v59 (가)와 같다.
    v60 (가)1: 건너뛰는 것은 같은 그림 줄(치수 줄 위치)·같은 가로 양 끝의 구간만이다(다른 줄의 같은 가로 위치는 따로 검사).
    v60 (가)2: X표 목록은 xmark_list(cross_marks·frameless 와 같은 목록). xmerge = '창틀없는구간제외' 스위치(None 이면 skip 유무)."""
    res = {"ok": False, "why": "", "groups": [], "marks": set(), "mats": {}, "kind_why": ""}
    skip = list(skip or [])
    ex_list = [e for e in skip if _skip_kind(e) == "ex"]
    dup_list = [e for e in skip if _skip_kind(e) == "dup"]

    def _ex(a, b, g):
        return any(abs(a - e[0]) <= 25 and abs(b - e[2]) <= 25 and _same_row(e, g) for e in ex_list)
    if not width or not height:
        res["why"] = "폭·높이 없음"
        return res
    groups, problems = given if given is not None else _dim_groups(sh, region)      # v63 given: held_release 가 다시 읽은 치수 묶음
    if groups is None:
        res["why"] = "그림에 가로 치수가 없음"
        return res
    if problems:
        res["why"] = "; ".join(dict.fromkeys(problems))
        return res
    xboxes = xmark_list(sh, region, bool(skip) if xmerge is None else xmerge)
    if skip:
        xboxes = [x for x in xboxes if not any(all(abs(x[k] - e[k]) <= 30 for k in range(4)) for e in ex_list)]
        res["excluded"] = skip
    # (4-가) X표가 치수 구간 안에 있으면 그 구간은 재질을 모름
    for x0, y0, x1, y1 in xboxes:
        for g in groups:
            if y1 < g["y"]:
                continue
            for a, b, val in g["leaves"]:
                if _ex(a, b, g):
                    continue
                if min(b, x1) - max(a, x0) > 2 and y0 < g["y"] + height + 3000:
                    res["why"] = f"X표가 치수 구간 {val:g} 안에 있음(그 구간 재질 미확인)"
                    return res
    dups = [g for g in groups if _is_dup(g, dup_list)]
    if dups:
        groups = [g for g in groups if g not in dups]          # v59 (나): 이어 그린 조각(총치수 밖, 다른 그림 줄과 같은 값)은 폭에 없음
    total = sum(g["total"] for g in groups)
    if abs(total - width) > 2:
        res["why"] = f"묶음별 전체 치수 합 {'+'.join(f'{g['total']:g}' for g in groups)}={total:g} ≠ 부호 폭 {width:g}"
        return res
    gone = [g for g in groups if all(_ex(a, b, g) for a, b, _ in g["leaves"])]      # v59 (나): 통째로 뺀 묶음(창틀 없는 구간)
    # (2) 부호 폭이 바로 이 치수들을 더해 만든 값(폭 출처 width_src 로 앎)이면 합 비교는 검증이 아니다.
    # v59 (가)2: 묶음마다(하나라도 빠지면 안 됨) 부분 치수와 따로 적힌 전체 치수가 맞아야 독립 검산이다.
    # v60 (가)5: 치수 하나짜리 묶음은 묶음 수와 상관없이(하나뿐이어도) 아래 (5)·(3) 뒤에 _lone_ok 로 따로 본다
    lone = [g for g in groups if len(g["leaves"]) == 1 and g not in gone] if summed else []
    # (5) 높이: 묶음 양 끝 창틀 세로선
    for g in groups:
        if g in gone:
            continue
        cov = g.get("ends") or [_vcover(sh, x, g["y"], g["y"] + height + 3000) for x in (g["l"], g["r"])]
        if not all(cov):
            res["why"] = f"묶음 {g['total']:g} 의 치수 끝에 창틀 세로선이 없음"
            return res
        hs = [c[1] - c[0] for c in cov]
        if any(abs(h - height) > 5 for h in hs) or abs(cov[0][0] - cov[1][0]) > 5:
            res["why"] = f"묶음 {g['total']:g} 의 창틀 높이 {'/'.join(f'{h:.0f}' for h in hs)} ≠ 부호 높이 {height:g}(조각별 높이는 v59)"
            return res
        g["t"], g["b"] = cov[0]
    for g in gone:
        sib = [q for q in groups if q not in gone and q["band"] == g["band"]]
        if not sib:
            res["why"] = f"창틀 없는 구간 {g['total']:g} 만 있는 그림 줄(창호 구간 없음)"
            return res
        g["t"], g["b"] = sib[0]["t"], sib[0]["b"]
    res["groups"] = [(g["l"], g["r"], g["t"], g["b"], g["total"]) for g in groups]
    res["leaves"] = [g["leaves"] for g in groups]
    # (3) 모든 구간의 실제 유리 칸마다 유리 근거, 다른 재료 글 없음(v61: pane_evidence. 세로틀·가로틀로 실제 나뉜 칸마다).
    # 유리 근거 = 실제 창틀로 닫힌 칸(또는 문짝 칸)의 G기호(아래에서 범례·사양과 대조), 또는 실제 창틀로 닫힌 칸 안의 고정 표시 F.
    # X표가 치수 구간 안에 있는 그림은 위 (4-가)에서 이미 걸렀으므로 X표 안 글자가 근거가 되지 않는다.
    marks = set()
    f_only = []
    f_cells, door_cells = [], []
    group_marks = []
    panes_of = {}
    bound, diff, runs_all = [], [], []
    res["members"], res["stiles"] = [], []
    for gi, g in enumerate(groups):
        inner = _row_texts(sh, g["l"], g["r"], g["t"], g["b"])
        other = next((v.text.strip() for v in inner if OTHER_MAT.search(v.text)), None)
        runs = _runs_of(g["leaves"], lambda a, b, g=g: _ex(a, b, g))
        runs_all.append((g["t"], g["b"], runs, g.get("where")))
        gm, fails, panes_of[gi] = set(), [], []
        for leaves, last in runs:
            pe = pane_evidence(sh, leaves, g["t"], g["b"], inner, last, g.get("where"))
            fails += pe["fails"]
            res["members"] += pe["members"]
            res["stiles"] += pe["stiles"]
            bound += pe["notes"]
            diff += pe["diff"]
            res["door_hold"] = res.get("door_hold") or pe["door_hold"]
            panes_of[gi] += pe["panes"]
            gm.update(pe["stray"])
            for p in pe["panes"]:
                gm.update(p["marks"])
                if p["kind"] == "F":
                    f_cells.append(p["box"])
                elif p["kind"] == "door":
                    door_cells.append(p["box"])
            for i, (a, b, val) in enumerate(leaves):
                # F 만 근거인 칸이 있는 구간(한 칸이 두 구간에 걸치면 그 구간 쪽 글자로)
                if any(p["f"] and i in p["f"] and not any(j == i for j, _ in p["g"]) for p in pe["panes"]):
                    f_only.append((a, b, val))
        if other:
            # v61: 다른 재료 글과 그림 형태 문제가 같이 있으면 둘 다 적는다
            shape = [f[2] for f in fails if f[1] == "shape"]
            res["why"] = "; ".join([f"그림 안에 유리가 아닌 재료 글 '{other}'"] + shape[:1])
            return res
        if fails:
            # v61 보완: 그림 형태·근거 문제와 범례 충돌(범례에 없는 기호)이 같이 있으면 둘 다 적는다
            res["why"] = "; ".join(x for x in (_fail_text(fails), _mark_problem(sh, marks | gm)) if x)
            return res
        marks.update(gm)
        group_marks.append(gm)
    res["runs"] = runs_all
    if bound:
        res["bound_note"] = "; ".join(dict.fromkeys(bound))
    if lone:
        # v59 보완 1 / v60 (가)5: 치수 하나짜리 묶음은 치수 글(값·양 끝)과 그려진 창틀(닫힌 칸 하나)이라는 서로 다른 자료가 맞을 때만 독립 검산.
        bad = [g for gi, g in enumerate(groups) if g in lone and not _lone_ok(sh, g, panes_of[gi])]
        if bad:
            res["why"] = ("부호 폭이 그림 치수를 더해 만든 값인데 묶음 " + ", ".join(f"{g['total']:g}" for g in bad)
                          + " 에 따로 적힌 부분·전체 치수 짝이 없음(합 검산 못 함)")
            return res
    res["marks"] = marks
    res["f_only"] = f_only
    res["f_cells"] = f_cells
    res["door_cells"] = door_cells
    # (4) X표: 모두 치수 밖 틈이어야 함
    for x0, y0, x1, y1 in xboxes:
        band = [g for g in groups if y0 < g["b"] and y1 > g["t"]]
        if not band:
            res["why"] = "X표가 어느 그림 띠에도 맞지 않음"
            return res
        for g in groups:
            if not (y0 < g["b"] and y1 > g["t"]):
                continue
            for a, b, val in g["leaves"]:
                if min(b, x1) - max(a, x0) > 2 and not _ex(a, b, g):
                    res["why"] = f"X표({x0:.0f}~{x1:.0f})가 치수 구간 {val:g} 안에 있음"
                    return res
        top = [s for s in sh.segments if abs(s[1] - s[3]) <= 1 and any(abs(s[1] - g["t"]) <= 30 for g in band)
               and min(max(s[0], s[2]), x1) - max(min(s[0], s[2]), x0) > 10]
        if top:
            res["why"] = "X표 자리에 위 창틀 가로선이 있음"
            return res
        # v59 (가)7 / v60 (나)8: 아래 가로선. 바닥선(그림 줄 양 끝 밖까지 이어진 선)만 창틀이 아니다. 한쪽만 벗어나면 못 가름
        bst = _bottom_state(sh, band, x0, x1)
        if bst:
            res["why"] = "X표 자리에 아래 창틀 가로선이 있음" if bst == "frame" else BOTTOM_WHY["one"]
            return res
        lab = [v.text.strip() for v in sh.texts if x0 + 5 < v.cx < x1 - 5 and y0 < v.cy < y1
               and (FIX.fullmatch(v.text.strip()) or GLAZING.fullmatch(v.text.strip()) or OTHER_MAT.search(v.text))]
        if lab:
            res["why"] = f"X표 자리에 글 '{lab[0]}' 가 있음"
            return res
    # 범례로 기호가 유리 재료인지
    legend, _ = legend_table(sh)
    bad = _mark_problem(sh, marks)
    if bad:
        res["why"] = bad
        return res
    res["mats"] = {k: legend[k] for k in marks}
    res["ok"] = True
    # 범례 재료와 자기 칸 사양 행의 종류가 맞는가(안 맞으면 범위는 알고 종류만 모름 → 종류 확인 줄)
    roles = spec_roles(spec)
    if roles["neg"]:
        res["ok"] = False
        res["why"] = f"사양에 부정·제외 표현('{roles['neg'][0]}')"
        return res
    fx_glass = []
    if f_only:
        # v59 (가)1·6: F 는 고정 칸 표시일 뿐 재료가 아니다. 자기 칸 사양 행에 고정창 유리 재료가 있어야 유리로 본다
        fx_mats = roles["fixed"]
        bad = [m for m in fx_mats if OTHER_MAT.search(m)]
        if bad:
            res["ok"] = False
            res["why"] = f"F 고정 표시 칸의 사양 고정창 재료 '{bad[0]}' 가 유리가 아님(그 범위 면적 보류)"
            return res
        if not any("유리" in m for m in fx_mats + roles["other"]):
            res["ok"] = False
            res["why"] = ("F 고정 표시만 있는 구간 " + ", ".join(f"{v:g}" for *_, v in f_only)
                          + " 인데 사양 행에 고정창 유리 글이 없음(유리인지 미확인)")
            return res
        fx_glass = [m for m in fx_mats if "유리" in m]
    have = {_bare(m) for m in roles["door"] + roles["fixed"] + roles["other"]}
    miss = [f"{k}({legend[k]})" for k in sorted(marks) if _bare(legend[k]) not in have]
    if miss:
        res["kind_why"] = "그림 기호의 범례 재료가 사양 행에 없음: " + ", ".join(miss)
    if f_only and not fx_glass:
        # v60 (가)4: 사양 행이 고정창 유리로 지정하지 않은 일반 유리 글만 있다 → 유리임은 확실, 종류만 불명확(면적 유지 + 종류 확인)
        res["kind_why"] = "; ".join(x for x in (res["kind_why"], "F 고정 표시 구간 " + ", ".join(f"{v:g}" for *_, v in f_only)
                                                 + " 의 유리 종류: 사양 행에 고정창으로 지정된 유리가 없고 일반 유리 글만 있음") if x)
    if diff:
        # v61: 세로틀 없는 치수 경계 양쪽의 유리 기호가 다름 → 둘 다 유리라 면적은 유지, 종류만 확인
        res["kind_why"] = "; ".join(x for x in [res["kind_why"]] + diff if x)
    # F 만 있고 G 가 없는 구간의 종류: 사양 행의 고정창 유리가 한 종류일 때만 그 종류. 같은 묶음의 G기호(문짝 재료 제외)가
    # 가리키는 고정창 종류와 다르면 종류 확인(지어내지 않음). 구간별 사양은 _check_extent 가 '종류 확인(구간별 사양)' 으로 보냄
    if f_only and not res["kind_why"] and not roles["zone"]:
        door = {_bare(m) for m in roles["door"]}
        fixed = {_bare(m) for m in roles["fixed"]}
        if len(fixed) != 1:
            res["kind_why"] = ("F 고정 표시만 있는 구간 " + ", ".join(f"{v:g}" for *_, v in f_only)
                               + " 의 유리 종류를 사양 행 고정창 유리 하나로 정하지 못함")
        else:
            for (gl, gr, *_), gm in zip(res["groups"], group_marks):
                if not any(gl - 2 <= a and b <= gr + 2 for a, b, _ in f_only):
                    continue
                gfix = {_bare(legend[k]) for k in gm} - door
                if gfix and fixed != gfix:
                    res["kind_why"] = ("F 고정 표시만 있는 구간의 사양 고정창 유리 " + next(iter(fixed))
                                       + " 와 같은 묶음 G기호의 고정창 유리 " + ", ".join(sorted(gfix)) + " 가 다름")
                    break
    return res


# ---------------------------------------------------------------- v59 (나) 창틀 없는 구간(X표) — 산출기준 3절
XF_TEXT = re.compile(r"셔터|SHUTTER|그릴|GRILL|루버|LOUVER|패널|판넬|PANEL", re.I)
CODE_TEXT = re.compile(r"[A-Z]{1,5}-\d{1,3}[A-Z]?", re.I)
CODE_TEXT2 = re.compile(r"[A-Z]{2,5}\d{1,3}[A-Z]?", re.I)        # v60 (나)11: 하이픈 없는 창호 부호(SSD23)
XF_NOTE = "X표 구간에 유리 기호/고정 표시/재료 글이 있음, 확인"
XF_NOTE2 = "X표 구간을 빼지 않음(부호·지시선·같은 줄 판독 문제), 확인"     # v60 (나)12: 재료 글이 아닌 충돌
XF_CAULK = "벽·기둥 구간을 창호 면적에서 제외함. 창호주위코킹·충전은 제외 전 총폭 기준이라 과다 가능, 실제 접합부 확인"
XF_SUM = "창틀 없는 구간 후보, 치수 합 불일치 — 확인"        # v59 보완 3: 조각 규격을 내지 않음
XF_CAND = "창틀 없는 구간 후보 — 확인"                       # v60 (나)13: 치수 묶음 문제·합 불일치로 앞에서 끝난 그림의 X표
XF_DUP = "이어 그린 조각 후보 — 확인"                        # v60 (나)14: 이어 그린 조각인지 근거가 모자람(조각 합 확정 안 함)
FL_GLASS_OFF = ("창틀 없는 구간(X표)을 뺀 부호인데 유리를 조각 합으로 내지 않는 설정('파생유리_조각합사용' 또는 '조각규격'.'면적' 꺼짐)이라 "
                "유리를 총폭(W×H)으로 내면 그 구간이 유리에 다시 들어감 — 유리 면적 빈칸, 확인")      # v59 보완 2, v60 (다)15
FL_GLASS_CLASH = ("X표 충돌 구간(창 크기에 포함한 채 둔 구간)의 재료를 유리 범위 검산으로 확인하지 않는 설정('유리범위검산' 꺼짐) — "
                  "그 구간이 유리에 들어갈 수 있어 유리 면적 빈칸, 확인")                     # v60 (다)15


def frameless_cfg(rules):
    """rules '일람표칸'.'창틀없는구간제외'(켜짐/꺼짐)와 허용 오차(mm)."""
    c = (rules or {}).get("일람표칸", {}) or {}
    return bool(c.get("창틀없는구간제외", False)), float(c.get("창틀없는구간_허용오차", 20))


def _diag_axis(seg):
    x, y, a, b = seg
    return abs(x - a) >= 5 and abs(y - b) >= 5


def _on_diag(seg, box, tol):
    """선분이 상자 대각선 위에 놓였는가(X표 자신의 선, 끊긴 조각 포함)."""
    x0, y0, x1, y1 = box
    for (p, q), (r, s) in ((((x0, y0), (x1, y1))), (((x1, y0), (x0, y1)))):
        dx, dy = r - p, s - q
        L = (dx * dx + dy * dy) ** 0.5 or 1
        if all(abs((px - p) * dy - (py - q) * dx) / L <= tol for px, py in ((seg[0], seg[1]), (seg[2], seg[3]))):
            return True
    return False


def _continuation_dups(groups):
    """그림 줄 맨 끝(또는 맨 앞)에 있고 전체 치수가 없는 부분 치수 하나짜리 묶음 가운데, 다른 그림 줄의 맨 앞(맨 끝) 부분 치수와 값이 같은 것.
    v60 (나)14: 이것은 '후보'일 뿐이다. 한 번만 셀지는 _dup_strict 가 정한다."""
    bands = {}
    for g in groups:
        bands.setdefault(g["band"], []).append(g)
    for v in bands.values():
        v.sort(key=lambda g: g["l"])
    out = []
    for bi, gs in bands.items():
        if len(gs) < 2:
            continue
        for g, pos in ((gs[-1], "last"), (gs[0], "first")):
            if len(g["leaves"]) != 1:
                continue
            others = [o for oi, o in bands.items() if oi != bi]
            if pos == "last":
                hit = any(abs(o[0]["leaves"][0][2] - g["total"]) <= 1 for o in others)
            else:
                hit = any(abs(o[-1]["leaves"][-1][2] - g["total"]) <= 1 for o in others)
            if hit and g not in out:
                out.append(g)
    return out


def _piece_profile(sh, a, b, y_dim, height):
    """이어 그린 조각 비교용: 치수 [a, b] 칸의 창틀 높이(양 끝 세로선)와 유리 표시(G 기호 집합, F 유무). 세로선이 없으면 None."""
    cov = [_vcover(sh, x, y_dim, y_dim + height + 3000) for x in (a, b)]
    if not all(cov) or abs(cov[0][0] - cov[1][0]) > 5 or abs(cov[0][1] - cov[1][1]) > 5:
        return None
    t, bt = cov[0]
    tx = [v.text.strip().upper() for v in sh.texts if a - 2 <= v.cx <= b + 20 and t - 5 <= v.cy <= bt + 5]
    return round(bt - t), frozenset(s for s in tx if GLAZING.fullmatch(s)), any(FIX.fullmatch(s) for s in tx)


END_TOL = 80       # v60 보완 6: 치수 끝에서 이 안의 세로선을 그 묶음 끝의 창틀로 본다(두 줄 틀 ±30, _row_read 의 80 과 같게)
ANGLE_TEXT = re.compile(r"^\s*\d{1,3}(?:\.\d+)?\s*(?:°|%%[dD])\s*$")
ANGLE_DX = 60      # v60 보완 5: 각도 글 가운데가 칸 세로 변에서 이 안(Q현장 SSD-27·28 실측 6)
ANGLE_DY = 500     # 각도 글 가운데가 그 줄 치수 줄(묶음 y)에서 이 안(Q현장 실측 31·239)


def _corner_angle(sh, x, y_dim):
    """v60 보완 5: 가로 위치 x(칸의 세로 변) 바로 옆, 그 그림 줄 치수 줄 근처에 모서리 각도 글(90° 같은)이 있는가. 반환 (x, y) 또는 None."""
    for v in sh.texts:
        if ANGLE_TEXT.match(v.text or "") and abs(v.cx - x) <= ANGLE_DX and abs(v.cy - y_dim) <= ANGLE_DY:
            return (round(v.cx), round(v.cy))
    return None


def _dup_strict(sh, groups, cands, height):
    """v60 (나)14: 이어 그린 조각을 한 번만 세는 조건(모두 만족해야). 반환 (참/거짓, 까닭, 짝 글).
    - 후보가 하나뿐이다.
    - 그 그림 줄에 부분 치수 둘 이상을 품은 전체 치수가 있고, 떨어진 한 칸은 그 전체 치수 바로 바깥에 붙어 있다.
    - 짝은 바로 다음(앞) 그림 줄의 첫(끝) 부분 치수이고, 그 치수는 그 줄 전체 치수 안에 있다.
    - 두 칸의 창틀 높이와 유리 표시(G 기호·F)가 같고, 두 칸 모두 유리 표시가 실제로 있다(v60 보완 4).
    - 두 칸 모두 같은 쪽(맨 끝 조각이면 왼쪽, 맨 앞 조각이면 오른쪽) 세로 변 바로 옆에 모서리 각도 글(90° 같은)이 있다(v60 보완 5,
      같은 모서리를 두 그림 줄에 그렸다는 그림 근거)."""
    if len(cands) != 1:
        return False, f"이어 그린 조각 후보가 {len(cands)}개", ""
    g = cands[0]
    bands = defaultdict(list)
    for q in groups:
        bands[q["band"]].append(q)
    for v in bands.values():
        v.sort(key=lambda q: q["l"])
    gs = bands[g["band"]]
    last = gs[-1] is g
    nbr = gs[-2] if last else gs[1]
    if len(nbr["leaves"]) < 2:
        return False, "떨어진 칸 옆 묶음에 부분 치수 둘 이상을 품은 전체 치수가 없음", ""
    gap = (g["l"] - nbr["r"]) if last else (nbr["l"] - g["r"])
    if not -2 <= gap <= 25:
        return False, f"떨어진 칸이 그 줄 전체 치수 바로 바깥에 붙어 있지 않음(틈 {gap:,.0f})", ""
    nb = g["band"] + (1 if last else -1)
    if nb not in bands:
        return False, "짝이 될 바로 " + ("다음" if last else "앞") + " 그림 줄이 없음", ""
    o = bands[nb][0] if last else bands[nb][-1]
    leaf = o["leaves"][0] if last else o["leaves"][-1]
    if len(o["leaves"]) < 2 or abs(leaf[2] - g["total"]) > 1:
        return False, "바로 " + ("다음" if last else "앞") + " 그림 줄의 " + ("첫" if last else "끝") + " 부분 치수가 같은 값이 아니거나 그 줄 전체 치수 안에 있지 않음", ""
    p1 = _piece_profile(sh, g["l"], g["r"], g["y"], height)
    p2 = _piece_profile(sh, leaf[0], leaf[1], o["y"], height)
    if not p1 or not p2:
        return False, "두 칸의 창틀 세로선(높이)을 확인하지 못함", ""
    if not (p1[1] or p1[2]) or not (p2[1] or p2[2]):
        # v60 보완 4: 두 칸 모두 유효한 유리 표시(G 기호 또는 F)가 실제로 있어야 '같다'로 본다(둘 다 없는 것은 근거가 아님)
        return False, "두 칸 중 유리 표시(G 기호·F)가 없는 칸이 있음", ""
    if p1 != p2:
        return False, (f"두 칸의 창틀 높이·유리 표시가 다름({p1[0]:,}/{'·'.join(sorted(p1[1])) or '-'}/{'F' if p1[2] else '-'}"
                       f" vs {p2[0]:,}/{'·'.join(sorted(p2[1])) or '-'}/{'F' if p2[2] else '-'})"), ""
    side = "왼쪽" if last else "오른쪽"
    k1 = _corner_angle(sh, g["l"] if last else g["r"], g["y"])
    k2 = _corner_angle(sh, leaf[0] if last else leaf[1], o["y"])
    if not k1 or not k2:
        return False, f"두 칸 {side} 변 옆에 모서리 각도 글(90° 같은)이 " + ("둘 다 없음" if not (k1 or k2) else "한쪽에만 있음"), ""
    return True, "", (f"이어 그린 조각 {g['total']:,.0f} 을 한 번만 셈(확인): 그림 줄 끝 전체 치수 {nbr['total']:,.0f} 바로 바깥의 "
                      f"{g['total']:,.0f} 과 " + ("다음" if last else "앞") + f" 그림 줄 " + ("첫" if last else "끝")
                      + f" 부분 치수 {leaf[2]:,.0f}(전체 치수 {o['total']:,.0f} 안)이 창틀 높이 {p1[0]:,}·유리 표시가 같고 두 칸 {side} 변에 모서리 각도 글이 있음"
                      + f" — 두 칸이 서로 다른 창이면 폭 +{g['total']:,.0f}, 면적 +{g['total'] * height / 1e6:.2f}㎡/개")


def _hdim_spans(sh, region):
    return [(min(d["span"]), max(d["span"]), d["val"]) for d in sh.dims or []
            if d.get("o") == "h" and _inside(d["tx"], d["ty"], region) and d["val"] > 0]


def _candidate(out, xb, sh, region, tol, why):
    """v60 (나)13: 치수 묶음 문제·합 불일치로 판정 앞에서 끝나도, 어떤 치수 구간 양 끝과 맞는 X표가 있으면 후보 표시를 남긴다."""
    sp = _hdim_spans(sh, region)
    hit = [box for box in xb if any(abs(a - box[0]) <= tol and abs(b - box[2]) <= tol for a, b, _ in sp)]
    if not hit:
        return None
    out["mismatch"] = f"{XF_CAND} ({why})"
    out["unsure"].append((None, None, out["mismatch"]))
    out["cand"] = hit
    return out


def _row_read(sh, g, t, bot, skip):
    """v60 (나)10 / v61: 같은 그림 줄 묶음 g 의 다른 구간들을 정상으로 읽었는가: 구간마다 양옆 창틀 세로선 + 실제 칸마다 근거(pane_evidence).
    반환 못 읽은 구간 글 목록."""
    bad = []
    inner = _row_texts(sh, g["l"], g["r"], t, bot)
    for leaves, last in _runs_of(g["leaves"], skip):
        fails = pane_evidence(sh, leaves, t, bot, inner, last, g.get("where"))["fails"]
        for i, (a, b, val) in enumerate(leaves):
            if _vline_cover(sh, a - 80, a + 80, t, bot) < 0.8 or _vline_cover(sh, b - 80, b + 80, t, bot) < 0.8:
                bad.append(f"{val:g}(양옆 창틀 세로선 없음)")
                continue
            own = [f for f in fails if i in f[3]]            # 같은 폭의 구간이 여럿일 수 있어 자리로 찾는다
            if own:
                bad.append(f"{val:g}({_fail_text(own)})")
        if fails and not bad:
            bad.append(_fail_text(fails))
    return bad


def once_of(it, region, on):
    """v62: 이 부호 그림의 '두 번 놓은 그림' 판정(bigframe_doors.once). X표 제외(frameless)와 따로 it.twice 에 보관한다. 꺼져 있으면 None."""
    if not on or not it.width or not it.height:
        return None
    key = (tuple(region), it.width, it.height)
    if (getattr(it, "twice", None) or {}).get("key") != key:
        from .bigframe_doors import once
        it.twice = dict(once(it.region_sheet, region, it.width, it.height), key=key)
    return it.twice


def once_note(it):
    """한 번만 센 구간(X표를 뺀 부호는 그 메모에 이미 들어 있다)이나, 블록 안 같은 자리이지만 둘 다 센 구간을 부호 메모에 한 번 적는다."""
    from .bigframe_doors import both_note
    o = getattr(it, "twice", None) or {}
    fl = (getattr(it, "frameless", None) or {}) if (getattr(it, "pieces", None) or {}).get("frameless") else {}
    say = both_note(o, fl.get("excluded") or ()) if o.get("both") else "일람표 그림의 " + o["note"] if o.get("note") and not fl.get("twice") else ""
    if say and say not in it.notes:
        it.notes.append(say)


def frameless(sh, region, width, height, tol=20, once=None):
    """v59 (나): 펼쳐 그린 그림의 가로 치수 구간 가운데 '창틀이 그려지지 않은 구간'(X표). 반환 dict 또는 None(X표 없음·치수 못 읽음).
    excluded = [(x0, 위, x1, 아래, 치수, 'ex', 치수 줄 y, 그림 줄)] 자동으로 뺄 구간(조건 1~6 모두 만족, 7~9 충돌 없음)
    conflict = [(상자, 치수, 까닭)] 조건 1~6 은 맞으나 유리 기호·재료 글·부호·지시선이 있거나 같은 줄을 정상으로 못 읽음(빼지 않고 표시)
    unsure = [(상자, 치수, 까닭)] 치수 구간에 걸쳤으나 조건 1~6 중 하나가 안 맞음(빼지 않음, 지금 동작). v60: 재료 충돌이 같이 있으면 까닭에 덧붙임
    gapx = [상자] 치수 밖 X표(폭에 없음, 다시 빼지 않음, 조각만 끊음)
    dup = [(왼, None, 오른, None, 치수, 'dup', 치수 줄 y, 그림 줄)] 이어 그린 조각(한 번만 셈)
    pieces = [(폭, 높이)] 그림 줄마다 뺀 구간·치수 밖 X표·그림 줄 바뀜으로 끊은 창호 조각
    mismatch = 조각 규격을 내지 않고 후보로만 표시하는 까닭(XF_SUM·XF_CAND·XF_DUP)
    v62 once = 두 번 놓은 그림 판정을 돌려주는 함수(once_of). 없거나 새 근거가 없으면('v60') 이어 그린 조각은 v60 여섯 조건 그대로."""
    if not width or not height:
        return None
    xb = xmark_list(sh, region, True)
    if not xb:
        return None
    groups, problems = _dim_groups(sh, region)
    if groups is None:
        return None
    out = {"excluded": [], "conflict": [], "unsure": [], "gapx": [], "pieces": [], "rows": {}, "dup": []}
    if problems or not groups:
        return _candidate(out, xb, sh, region, tol, "치수 묶음 문제: " + (problems[0] if problems else "묶음 없음"))
    o = (once() if once else None) or {}
    if o.get("state") == "hold":
        out["mismatch"] = f"{XF_DUP} ({o['why']})"
        out["unsure"].append((None, None, out["mismatch"]))
        return out
    if o.get("state") == "once":
        out["dup"], out["dup_note"], out["twice"] = list(o["dup"]), o["note"], True
        groups = [g for g in groups if not _is_dup(g, o["dup"])]
    elif abs(sum(g["total"] for g in groups) - width) > 2:
        # 그림 줄 끝 너머에 다음(앞) 그림 줄의 첫(끝) 조각을 한 번 더 그린 것(이어 그린 표시, 총치수 밖): 폭에 없음(Q현장 SSD-27 375)
        dup = [] if o.get("state") == "apart" else _continuation_dups(groups)      # v62: 블록 안에서 다른 자리로 확인됐으면 한 번으로 세지 않는다
        rest = sum(g["total"] for g in groups if g not in dup)
        if not dup or abs(rest - width) > 2:
            return _candidate(out, xb, sh, region, tol,
                              f"묶음별 전체 치수 합 {sum(g['total'] for g in groups):,.0f} ≠ 총폭 {width:,.0f}")
        ok, why, note = _dup_strict(sh, groups, dup, height)
        if not ok:
            out["mismatch"] = (f"{XF_DUP} (" + "·".join(f"{g['total']:,.0f}" for g in dup) + f" 을 빼면 총폭과 맞으나 {why})")
            out["unsure"].append((None, None, out["mismatch"]))
            return out
        out["dup"] = [(g["l"], None, g["r"], None, g["total"], "dup", g["y"], g["band"]) for g in dup]
        out["dup_note"] = note
        groups = [g for g in groups if g not in dup]
    # 그림 줄(띠)마다 창틀 위·아래: 양 끝 세로틀 높이가 부호 높이와 같은 묶음에서.
    # v60 (나)9: 같은 줄 묶음들(양 끝 세로틀이 맞는 것)의 위·아래가 서로 다르면 그 줄은 높이를 하나로 못 정함(보류)
    rows, tbs = {}, defaultdict(list)
    for g in groups:
        cov = [_vcover(sh, x, g["y"], g["y"] + height + 3000) for x in (g["l"], g["r"])]
        if not all(cov) or abs(cov[0][0] - cov[1][0]) > 5 or abs(cov[0][1] - cov[1][1]) > 5:
            continue
        tbs[g["band"]].append(cov[0])
        if all(abs((c[1] - c[0]) - height) <= 5 for c in cov):
            rows.setdefault(g["band"], cov[0])
    rowwhy = {}        # v60 보완 6: 그 줄 높이를 하나로 못 정하는 까닭(줄마다 첫 까닭)
    for bi, lst in tbs.items():
        if any(abs(c[0] - lst[0][0]) > 5 or abs(c[1] - lst[0][1]) > 5 for c in lst):
            rowwhy.setdefault(bi, "같은 그림 줄 묶음들의 창틀 위·아래가 서로 다름(그 줄 높이를 하나로 못 정함)")
    # v60 보완 6: 위 비교에서 빠진 묶음(양 끝 높이가 어긋나거나 못 읽은 것)도 본다. 치수 끝 세로틀은 두 줄 틀(치수 끝 ±30 에 두 선,
    # Q현장 SSD-22 실측)일 수 있어 ±END_TOL 안의 세로선을 잇는다. 치수 끝이 X표 변이면(창틀이 아님) 그 끝은 높이 근거로 쓰지 않는다.
    for g in groups:
        bi = g["band"]
        if bi not in rows or bi in rowwhy:
            continue
        t, b = rows[bi]
        for x in (g["l"], g["r"]):
            c = _vcover(sh, x, g["y"], g["y"] + height + 3000) or _vcover(sh, x, g["y"], g["y"] + height + 3000, tol=END_TOL)
            if c is None:
                if any(abs(box[0] - x) <= tol or abs(box[2] - x) <= tol for box in xb):
                    continue
                rowwhy[bi] = f"같은 그림 줄에 창틀 높이를 못 읽은 묶음({g['total']:,.0f}, 끝 {x:,.0f})이 있음"
                break
            if abs(c[0] - t) > 5 or abs(c[1] - b) > 5:
                rowwhy[bi] = f"같은 그림 줄에 창틀 위·아래가 그 줄과 어긋난 묶음({g['total']:,.0f})이 있음"
                break
    rowbad = set(rowwhy)
    out["rows"] = rows
    leaves = [(a, b, v, g) for g in groups for a, b, v in g["leaves"]]
    used = set()
    for box in xb:
        x0, y0, x1, y1 = box
        cand = [bi for bi, (t, b) in rows.items() if y0 < b - tol and y1 > t + tol]
        hit = [(a, b, v, g) for a, b, v, g in leaves if min(b, x1) - max(a, x0) > 2 and (g["band"] in cand or not cand)]
        if not hit:
            out["gapx"].append(box)
            continue
        if len(cand) != 1:
            out["unsure"].append((box, hit[0][2], "X표가 어느 그림 줄인지 하나로 못 정함"))
            continue
        t, b = rows[cand[0]]
        m = [h for h in hit if h[3]["band"] == cand[0] and abs(h[0] - x0) <= tol and abs(h[1] - x1) <= tol]
        if len(m) != 1 or len(hit) != 1:
            out["unsure"].append((box, hit[0][2], "X표 좌우 끝이 치수 구간 양 끝과 맞지 않음(구간 일부만 지나는 대각선)"))
            continue
        a, bb, val, g = m[0]
        # ---- 그림 형태(1~6). v60 (나)12: 형태와 재료 충돌을 따로 보고 사유를 다 남긴다
        why = []
        if cand[0] in rowbad:
            why.append(rowwhy[cand[0]])
        if abs(y0 - t) > tol or abs(y1 - b) > tol:
            why.append("X표 위아래가 그 그림 줄 창틀 높이와 맞지 않음")
        h_, w_ = y1 - y0, x1 - x0
        # v60 (나)7: 한 직선 위에서 이어지는 선분을 먼저 합친 뒤 길이를 잰다
        if any(x0 + tol < pos < x1 - tol and min(hi, y1) - max(lo, y0) > 0.3 * h_ for pos, lo, hi in vruns(sh, x0 + tol, x1 - tol)):
            why.append("X표 안에 창틀 세로선이 있음")
        if any(min(hi, x1) - max(lo, x0) > 0.3 * w_ for pos, lo, hi in hruns(sh, y0 + tol + 1e-6, y1 - tol - 1e-6)):
            why.append("X표 안에 중간 가로틀이 있음")
        if any(min(hi, x1) - max(lo, x0) > 10 for pos, lo, hi in hruns(sh, y0 - 30, y0 + 30)):
            why.append("X표 자리에 위 창틀 가로선이 지나감")
        for sx, sy, ex, ey in sh.segments:
            seg = (sx, sy, ex, ey)
            if _diag_axis(seg) and not _on_diag(seg, box, 3):
                if all(x0 - tol <= px <= x1 + tol and y0 - tol <= py <= y1 + tol for px, py in ((sx, sy), (ex, ey))):
                    why.append("X표 안에 열림 표시(다른 사선)가 있음")
                    break
        band_groups = [q for q in groups if q["band"] == cand[0]]
        bst = _bottom_state(sh, [dict(q, b=b) for q in band_groups], x0, x1)
        if bst:
            why.append(BOTTOM_WHY[bst])
        # ---- 재료·부호 충돌(7·8)
        clash, mat = [], False
        for v in sh.texts:
            if not (x0 + 5 < v.cx < x1 - 5 and y0 + 5 < v.cy < y1 - 5):
                continue
            s = v.text.strip()
            if FIX.fullmatch(s) or GLAZING.fullmatch(s) or OTHER_MAT.search(s) or XF_TEXT.search(s):
                clash.append(f"글 '{s}'")
                mat = True
            elif CODE_TEXT.search(s.upper()) or CODE_TEXT2.fullmatch(s.upper()):
                clash.append(f"창호 부호 '{s}'")
        for sx, sy, ex, ey in sh.segments:
            seg = (sx, sy, ex, ey)
            hv = abs(sx - ex) <= 1 or abs(sy - ey) <= 1
            if not hv and (not _diag_axis(seg) or _on_diag(seg, box, 3)):
                continue
            if hv and abs(sx - ex) <= 1 and abs(sy - ey) <= 1:
                continue
            ins = [x0 + tol < px < x1 - tol and y0 + tol < py < y1 - tol for px, py in ((sx, sy), (ex, ey))]
            if sum(ins) == 1:
                clash.append("수평·수직 지시선이 걸림" if hv else "상세 지시선이 걸림")
        clash = list(dict.fromkeys(clash))
        if why:
            out["unsure"].append((box, val, "; ".join(dict.fromkeys(why)) + (" / 재료·부호 충돌도 있음: " + ", ".join(clash) if clash else "")))
            if clash:
                # v60 보완 2: 형태도 안 맞고 재료·부호 충돌도 있으면 충돌을 따로 보존한다(빼지 않음, 메모·확인사항·검토도면에 두 사유,
                # 유리는 어떤 설정에서도 빈칸 + 표시: derived CLASH_GLASS_BLOCK / _pieces_glass / 유리 범위 검산의 X표 검사)
                out["conflict"].append((box, val, (XF_NOTE if mat else XF_NOTE2) + ": " + ", ".join(clash)
                                        + " (그림 형태도 맞지 않음: " + "; ".join(dict.fromkeys(why)) + ")"))
            continue
        if clash:
            out["conflict"].append((box, val, (XF_NOTE if mat else XF_NOTE2) + ": " + ", ".join(clash)))
            continue
        out["excluded"].append((x0, t, x1, b, val, "ex", g["y"], cand[0]))
        used.add((cand[0], round(a), round(bb)))
    # (9) 같은 그림 줄의 다른 구간: 창틀(양옆 세로틀)과 칸마다 유리 근거(G·F·문짝)를 정상으로 읽었는가 — v60 (나)10
    for bi in {k[0] for k in used}:
        t, b = rows[bi]
        bad = []
        for g in groups:
            if g["band"] != bi:
                continue
            bad += _row_read(sh, g, t, b, lambda a, bb: (bi, round(a), round(bb)) in used)
        if bad or not any(g["band"] == bi and not all((bi, round(a), round(bb)) in used for a, bb, _ in g["leaves"]) for g in groups):
            why = ("같은 그림 줄의 다른 구간 " + ", ".join(bad) + " 을 정상으로 읽지 못함") if bad else "같은 그림 줄에 창호 구간이 없음"
            keep = [e for e in out["excluded"] if e[7] != bi]
            moved = [e for e in out["excluded"] if e not in keep]
            out["excluded"] = keep
            out["conflict"] += [((e[0], e[1], e[2], e[3]), e[4], XF_NOTE2 + ": " + why) for e in moved]
            used = {k for k in used if k[0] != bi}
    if not out["excluded"]:
        return out
    # 조각: 그림 줄 안에서 뺀 구간·치수 밖 X표(틈)로 끊고, 그림 줄이 바뀌면 끊는다
    bands = sorted({g["band"] for g in groups})
    pcs = []
    for bi in bands:
        seq = sorted((a, b, v) for a, b, v, g in leaves if g["band"] == bi)
        cur, prev = 0, None
        for a, b, v in seq:
            if (bi, round(a), round(b)) in used:
                if cur:
                    pcs.append(cur)
                cur, prev = 0, b
                continue
            if prev is not None and a - prev > 2 and cur:
                pcs.append(cur)
                cur = 0
            cur += int(round(v))
            prev = b
        if cur:
            pcs.append(cur)
    ex_sum = sum(int(round(e[4])) for e in out["excluded"])
    if abs(sum(pcs) + ex_sum - width) > 3:
        # v59 보완 3: 총폭 = 조각 폭 합 + 뺀 구간 합 이 아니면 조각 규격을 내지 않고 후보로만 표시(pieces.apply_frameless)
        out["excluded"], out["pieces"] = [], []
        out["mismatch"] = f"{XF_SUM} (조각 합 {sum(pcs):,} + 뺀 구간 {ex_sum:,} ≠ 총폭 {int(width):,})"
        out["unsure"].append((None, None, out["mismatch"]))
        return out
    out["pieces"] = [(p, int(height)) for p in pcs]
    try:
        out["piece_spans"] = _piece_spans(bands, leaves, used, pcs)      # v67(갈래 d): 조각마다 (그림 줄, 왼, 오른, 폭) — 창호주위코킹의 조각 둘레(derived.piece_caulk)가 쓴다
    except Exception:
        pass
    return out


def _piece_spans(bands, leaves, used, pcs):
    """v67: frameless 의 조각 목록(pcs)과 같은 차례로 조각마다 (그림 줄, 왼쪽 끝, 오른쪽 끝, 폭). 위의 조각 나눔과 같은 규칙으로 다시 훑고, 폭이 pcs 와 다르면 None."""
    out = []
    for bi in bands:
        seq = sorted((a, b, v) for a, b, v, g in leaves if g["band"] == bi)
        cur, prev, st = 0, None, None
        for a, b, v in seq:
            if (bi, round(a), round(b)) in used:
                if cur:
                    out.append((bi, st, prev, cur))
                cur, prev, st = 0, b, None
                continue
            if prev is not None and a - prev > 2 and cur:
                out.append((bi, st, prev, cur))
                cur, st = 0, None
            if st is None:
                st = a
            cur += int(round(v))
            prev = b
        if cur:
            out.append((bi, st, prev, cur))
    return out if [s[3] for s in out] == list(pcs) else None


def _row(sh, region):
    """같은 열의 그림 아래 명칭·유리 행. 형식과 행 간격이 명확할 때만."""
    l, t, r, b = region
    names = [v for v in sh.texts if v.cx < l and v.cy > b and
             re.sub(r"\s", "", v.text) == "명칭및형식" and v.cy - b < 3 * v.size]
    if len(names) != 1:
        return
    name_y = names[0].cy
    # 그림 하단 괘선에서 명칭, 문틀, 부속, 유리 네 줄이 연달아 있는 양식
    lines = sorted({round(y) for a, y, c, z in sh.segments
                    if abs(y-z) < 2 and min(a,c) < l and max(a,c) > r-50
                    and b - names[0].size < y < name_y + 10 * names[0].size})
    if len(lines) < 4 or not lines[0] < name_y < lines[1]:
        return
    pitch = lines[1] - lines[0]
    if not all(abs(y - lines[0] - pitch*i) <= 3 for i, y in enumerate(lines[:4])):
        return
    glass_y = lines[3] + pitch/2
    headers = [v for v in sh.texts if abs(v.cx-names[0].cx) < pitch and
               re.sub(r"\s", "", v.text) == "유리및마감"]
    current = any(abs(v.cy-glass_y) < pitch/3 for v in headers)
    if current:
        # v58 (계획 1-2): 유리 행 머리가 있어도 가운데 두 행 머리가 같은 제목 열에 있어야 같은 표로 본다
        for i, expected in enumerate(("문틀재료", "부속재료"), 1):
            row = [re.sub(r"\s", "", v.text) for v in sh.texts
                   if abs(v.cx-names[0].cx)<pitch and abs(v.cy-name_y-i*pitch)<pitch/3]
            if row != [expected]:
                return
    if not current:
        # 도곽 맨 아래에서 마지막 머리 글이 빠진 경우. 다른 표의 제목만으로
        # 보완하지 않고 같은 열의 나머지 세 머리와 마지막 줄의 경계를 요구한다.
        if not headers or abs(sh.bounds[3] - glass_y - pitch/2) > 3:
            return
        for i, expected in enumerate(("문틀재료", "부속재료", ""), 1):
            row = [re.sub(r"\s", "", v.text) for v in sh.texts
                   if abs(v.cx-names[0].cx)<pitch and abs(v.cy-name_y-i*pitch)<pitch/3]
            if row != ([expected] if expected else []):
                return
    names = [v for v in sh.texts if l <= v.cx <= r and abs(v.cy-name_y) < pitch/3]
    specs = [v for v in sh.texts if l <= v.cx <= r and abs(v.cy-glass_y) < pitch/3]
    if len(names) == len(specs) == 1 and '유리' in specs[0].text:
        v = specs[0]
        if not current and not re.match(r"THK\s*\d+[^,]*유리\(", v.text, re.I):
            return
        return Evidence(region, (v.x0, v.y0, v.x1, v.y1), names[0].text, v.text)


def _inside(x, y, region):
    l, t, r, b = region
    return l <= x <= r and t <= y <= b


def cross_marks(sh, region, merge=False):
    """동일한 네 모서리를 잇는 두 대각선. 여닫이의 V자 두 선과 구분한다.
    v59 (가)7 / v60 (가)2: 유리 범위 검산·창틀 없는 구간 판정과 같은 X표 목록(xmark_list)을 쓴다. merge: v59 (나) 스위치."""
    return bool(xmark_list(sh, region, merge))


def _chain(sh, region, width):
    """가로 전체폭과 한 줄의 부분 치수가 같은 양 끝을 닫는지 확인."""
    dims = [d for d in sh.dims or [] if d["o"] == "h" and
            _inside(d["tx"], d["ty"], region) and round(d["val"]) > 0]
    full = [d for d in dims if round(d["val"]) == width]
    if len(full) != 1:
        return
    x0, x1 = sorted(full[0]["span"])
    chain = sorted((min(d["span"]), max(d["span"]), round(d["val"]), d["ty"])
                   for d in dims if d is not full[0])
    if len(chain) < 2 or abs(chain[0][0]-x0) > 2 or abs(chain[-1][1]-x1) > 2:
        return
    if any(abs(b - a - w) > 2 or abs(y-chain[0][3]) > 3 for a,b,w,y in chain):
        return
    if any(abs(c[1]-d[0]) > 2 for c,d in zip(chain, chain[1:])):
        return
    if sum(c[2] for c in chain) == width:
        return chain

DOOR_HW = re.compile(r"도어록|도아록|손잡이|핸들|HANDLE|힌지|HINGE|도어\s*체크|CLOSER|클로저|LOCK|피봇|PIVOT|푸시|PUSH|플로어", re.I)


def fixed_only(ev, sh, width, height, hw=""):
    """한 줄짜리 고정창 전용. 각 치수 구간의 세로 틀과 F·유리 기호를 대조.
    v58 (계획 7 G): 부속 철물 행에 문 철물 글이 있거나, 칸마다 유리 기호가 다르면 고정창으로 보지 않는다."""
    if DOOR_HW.search(hw or ""):
        return False
    if ("고정창" not in ev.name or "고정창" not in ev.glass or
            DOOR.search(ev.name + ev.glass) or re.search(
                r"개폐|열림|배연|환기|프로젝트|루버|힌지|손잡이|SWING", ev.name+ev.glass, re.I)):
        return False
    chain = _chain(sh, ev.region, width)
    if not chain:
        return False
    l, r = chain[0][0], chain[-1][1]
    vertical = [(x, min(y,z), max(y,z)) for x,y,a,z in sh.segments
                if abs(x-a) <= 2 and abs(abs(y-z)-height) <= 2 and
                _inside(x, (y+z)/2, ev.region)]
    starts = {(round(y), round(z)) for x,y,z in vertical if abs(x-l) <= 2}
    if len(starts) != 1:
        return False
    t,b = starts.pop()
    if t < ev.region[1]-2 or b > ev.region[3]+2:
        return False
    for edge in [l]+[part[1] for part in chain]:
        if not any(abs(edge-x) <= 80 and abs(y-t) <= 2 for x,y,z in vertical):
            return False
    for x,y,a,z in sh.segments:
        if not _inside((x+a)/2, (y+z)/2, (l,t,r,b)):
            continue
        if abs(x-a)>5 and abs(y-z)>5:
            return False
        if abs(x-a)>150 and t+80 < (y+z)/2 < b-80:
            return False
        if abs(y-z)>150 and min(abs(x-u) for u in [l]+[c[1] for c in chain])>150:
            return False
    labels = [v for v in sh.texts if _inside(v.cx, v.cy, (l,t,r,b))]
    if len(labels) != 2*len(chain):
        return False
    kinds = set()
    for x,a,_,_ in chain:
        pair = [v.text.strip() for v in labels if x < v.cx < a]
        if len(pair)!=2 or not any(FIX.fullmatch(v) for v in pair) or not any(GLAZING.fullmatch(v) for v in pair):
            return False
        kinds.update(v.upper() for v in pair if GLAZING.fullmatch(v))
    return len(kinds) == 1


def _variant(it, chain, leaf, texts, org):
    """문짝이 아닌 열들만 달라졌는지 변형 부호 한 행에서 검산한다."""
    refs = []
    typ, num, suffix = _key(it.code)
    # v58 (계획 1-4): 번호 없는 약식은 옆 표(그림 오른쪽)에 그 접미사의 전체 부호가 있고,
    # 같은 그림 안에 다른 번호의 부호 글이 없을 때만 복원한다.
    full_in_table = any((m := MEASURE.fullmatch(v.text.strip())) and _key(m[1]) == (typ, num, suffix)
                        and v.cx > chain[-1][1] for v in texts)
    other_num = any((m := MARK.search(v.text.upper())) and m[1] == typ.upper() and int(m[2] or 0) not in (0, num)
                    and chain[0][0] < v.cx < chain[-1][1] for v in texts)
    short_ok = full_in_table and not other_num
    def measure(v):
        raw = v.text.strip()
        # 번호 없는 약식은 같은 그림의 같은 종류에 한해, 옆 표에서
        # 전체 부호가 검증된 접미사만 복원한다. 두 열 모두 대응해야 한다.
        short = re.fullmatch(r"\(?"+typ+suffix+r"\s*:\s*(\d+)\)?", raw, re.I)
        if short and len(chain)==3 and leaf==1 and short_ok:
            return MEASURE.fullmatch(f"{it.code}:{short[1]}")
        return MEASURE.fullmatch(raw)

    for v in texts:
        m = measure(v)
        if (m and chain[0][0] < v.cx < chain[-1][1] and chain[0][3] < v.cy < org[1]
                and _key(m[1]) == _key(it.code)):
            refs.append(v)
    if not refs or max(v.cy for v in refs)-min(v.cy for v in refs) > 0.4*refs[0].size:
        return
    row = [v for v in texts if abs(v.cy-refs[0].cy) < 0.4*refs[0].size and
           chain[0][0] < v.cx < chain[-1][1]]
    values = []
    for v in row:
        m = measure(v)
        cols = [i for i,(x,a,_,_) in enumerate(chain) if x < v.cx < a]
        if not m or len(cols) != 1:
            return
        values.append((m[1], cols[0], int(m[2])))
    return variant_width(it.code, it.width, [c[2] for c in chain], values, {leaf})


def _legend(sh, glass):
    """같은 장의 범례 표 하나에서 문짝·고정창 유리 기호를 찾는다(계획 1-3).
    문짝·고정창은 사양의 위치(첫째·둘째)가 아니라 괄호 글(세이프도어·DOOR·문 / 고정창)로 정한다.
    부정·제외 표현이 든 재료, 범례가 여러 곳이거나 같은 기호가 두 재료이면 보류(None)."""
    roles = spec_roles(glass)
    if roles["neg"] or roles["zone"] or len(roles["door"]) != 1 or len(roles["fixed"]) != 1 or roles["other"]:
        return
    legend, why = legend_table(sh)
    if why:
        return
    kinds = []
    for material in (roles["door"][0], roles["fixed"][0]):
        keys = [k for k, v in legend.items() if _bare(v) == material]
        if len(keys) != 1:
            return
        kinds.append(keys[0])
    if kinds[0] != kinds[1]:
        return tuple(kinds)


def _shared(base, it, ev, end, min_w, kinds):
    from .tempered_glass import split_glass_door
    sh = base.region_sheet
    ev.split, ev.fixed_label, ev.fixed_why = None, "", ""        # 다시 계산할 때 이전 판정이 남지 않게
    texts = [v for v in sh.texts if _inside(v.cx, v.cy, ev.region)]
    if _key(it.code)[2] > end:
        ev.reason = "머리의 부호 범위를 벗어남"
        return
    if it.height != base.height or not it.width or not base.width:
        ev.reason = "공통 그림과 높이 또는 폭 대조 불가"
        return
    # 작은 표 전체 폭과 괄호 속 부분 폭을 위치로 구분한다.
    chain = _chain(sh, ev.region, base.width)
    if not chain:
        ev.reason = "대표 그림의 전체 폭과 부분 치수 또는 옆 표가 맞지 않음"
        return
    totals = defaultdict(list)
    for v in texts:
        m = MEASURE.fullmatch(v.text.strip())
        if m and v.cx > chain[-1][1]:
            totals[_key(m[1])].append(int(m[2]))
    if any(totals[_key(u.code)] != [u.width] for u in (base, it)):
        ev.reason = "옆 표에서 부호와 전체 폭을 하나로 못 정함"
        return
    probe = copy.copy(base)
    probe.glass_review = None
    probe.region = ev.region
    probe.spec_text = ev.name + " " + ev.glass
    split = split_glass_door(probe, min_w=min_w)
    if not split["ok"] or split["mode"] != "일부":
        ev.reason = split.get("why", "고정창과 문짝이 구분되지 않음")
        return
    fig = split["_fig"]
    ox,oy = fig["org"]
    if len(fig["leaf_boxes"]) != 1 or "여닫이" not in ev.name or "고정창" not in ev.name:
        ev.reason = "여닫이문 한 구간과 고정창 조합을 확인하지 못함"
        return
    x,y,a,b = fig["leaf_boxes"][0]
    cols = [i for i,c in enumerate(chain) if abs(c[0]-ox-x)<=2 and abs(c[1]-ox-a)<=2]
    if (len(cols)!=1 or abs(b-it.height)>2 or
            split["leaves"] != (2 if "쌍여닫이" in ev.name else 1)):
        ev.reason = "문짝 열·바닥선·짝 수가 사양과 맞지 않음"
        return
    door_mark, fixed_mark = kinds
    door_labels = [v.text.strip() for v in texts if _inside(v.cx-ox,v.cy-oy,(x,y,a,b))]
    if door_mark not in door_labels or any(FIX.fullmatch(s) or
                                          (GLAZING.fullmatch(s) and s != door_mark) for s in door_labels):
        ev.reason = "문짝 안 유리 종류 확인 필요"
        return
    # 유리 기호는 틀 띠에 걸쳐 적히기도 한다. 안쪽 선 대신 치수 구간으로 확인.
    for i,(left,right,_,_) in enumerate(chain):
        top = oy + (y if i == cols[0] else it.height)
        marks = [v.text.strip() for v in texts if oy < v.cy < top and
                 (left < v.cx < right or (i == len(chain)-1 and v.x0 < right <= v.cx < right+15))]
        if (not marks.count(fixed_mark) or marks.count(fixed_mark) != marks.count("F")
                or any(GLAZING.fullmatch(s) and s != fixed_mark for s in marks)):
            ev.reason = "고정창 안 유리 종류 확인 필요"
            return
    # v61 (나)10: 대표 그림에서 문짝을 뺀 실제 칸마다 확인. 위 G·F 개수 대조와 아래 폭 검산은 그대로 두고 더한다.
    # 실패하면 문짝 차감·면적은 그대로, 남은 고정창만 '유리 고정창·종류 확인' 으로(tempered_glass._remaining58)
    leaves = [(c[0], c[1], c[2]) for c in chain]
    ok, why, _ = fixed_panes_check(sh, [(oy, oy + base.height, [(leaves, True)])], [(ox + x, oy + y, ox + a, oy + b)], kinds)
    ev.fixed_why = "" if ok else f"{base.code} 공통 그림 {why}"
    if it is base:
        widths = [c[2] for c in chain]
    else:
        widths = _variant(it, chain, cols[0], texts, fig["org"])
    if not widths or not 0 < split["area"] < it.width*it.height:
        ev.reason = "부호별 고정창 구간 폭과 문짝 폭의 합을 검증하지 못함"
        return
    # 대표 그림 고정창의 잔여 면적과 코킹 길이를 변형에 복사하지 않는다.
    how = split["how"].split("·나머지")[0]
    ev.split = dict(split, how=f"{base.code} 공통 그림, {it.code} 폭 " + "+".join(map(str,widths)) +
                    f"={it.width}mm, {how}", pp=None,
                    # v58 (계획 6 F): 대표 부호만 그 그림에서 읽은 문짝 유리 칸 둘레를 보관(변형 부호는 안 유리 칸이 같다는 근거가 없음)
                    pp_base=split.get("pp") if it is base else None)
    fixed = spec_roles(ev.glass)["fixed"]
    # v58 (계획 1-3): 고정창 재료는 위치(마지막)가 아니라 괄호 글 '(고정창)' 로 정한다
    ev.fixed_label = D.glass_label(fixed[0]) if len(fixed) == 1 else ""


def _common_region(base, last):
    """머리 두 부호 사이에 범위 글이 있고 그림과 폭 표 사이에 세로 괘선이 있어야 함."""
    sh = base.region_sheet
    l,t,r,b = base.region
    u,v,w,z = last.region
    if not (abs(t-v)<2 and abs(b-z)<2 and l < u < r < w):
        return
    y = sum(base.tag_box[1::2])/2
    if abs(y-sum(last.tag_box[1::2])/2)>5:
        return
    between = [x.text.strip() for x in sh.texts if base.tag_box[2]<x.cx<last.tag_box[0] and abs(x.cy-y)<5]
    if between not in (["~"], ["∼"], ["～"]):
        return
    if not any(r < x < w and abs(x-a)<2 and min(c,d)<=t and max(c,d)>=b
               for x,c,a,d in sh.segments):
        return
    return l,t,w,b


def prepare(items, rules, sheets=(), door_rows=None):
    """sheets: 일람표 도곽 목록(v63: 공통 그림 밖 변형 부호가 다른 장에 적혀 있는지 볼 때만 쓴다. 없으면 부호를 읽은 장만 본다).
    door_rows: 도어일람표의 줄(bigframe_doors.doorlist_rows, v63: 그 변형 부호의 문 형식·비고를 볼 때만)."""
    cfg = rules.get("자료추정", {})
    door = cfg.get("유리문", {})
    for it in items:
        if hasattr(it,"glass_review"):
            del it.glass_review
    if not (cfg.get("사용") and door.get("사용") and door.get("유리에서_제외") and door.get("공통그림검산")):
        return
    groups = defaultdict(list)
    for it in items:
        key = _key(it.code)
        if (key and "D" in key[0] and getattr(it,"layout",None)=="below" and
                getattr(it,"region_sheet",None) and getattr(it,"region",None) and getattr(it,"tag_box",None)):
            groups[id(it.region_sheet), key[:2]].append(it)
    ext = extent_on(rules)
    xmerge = frameless_cfg(rules)[0]
    from .bigframe_doors import on as big_on
    big = big_on(rules)
    from . import held_release as HR
    rel = HR.cap(rules) if HR.on(rules) else None      # v63 '일람표보류풀기'
    min_w = rules.get("유리주위코킹",{}).get("최소유리폭",150)
    cache = {}
    for group in groups.values():
        parents = [it for it in group if not _key(it.code)[2]]
        common = base = last = None
        if len(parents)==1:
            base = parents[0]
            pairs = [(it, _common_region(base,it)) for it in group if it is not base]
            hits = [(it,region) for it,region in pairs if region]
            if len(hits)==1:
                last,common = hits[0]
        for it in group:
            sh = it.region_sheet
            # v58 (계획 1-1): 공통 그림의 사양·좌표는 그 칸에 속한 부호에만(머리 두 부호, 또는 옆 폭 표 글이 공통 영역 안)
            member = bool(common) and (it is base or it is last or _member(it, common))
            ev = _row(sh, common if member else it.region)
            if not ev:
                continue
            ev.common = member
            ev.base = member and it is base
            elsewhere = member and _drawn_elsewhere(it, sh, common)
            ev.kinds = _legend(sh, ev.glass) or ()
            fl = getattr(it, "frameless", None) if (getattr(it, "pieces", None) or {}).get("frameless") else None
            if cross_marks(sh,ev.region,xmerge):
                ev.reason = R_XMARK
                if fl and not fl.get("conflict") and not fl.get("unsure"):
                    # v59 (나): X표는 모두 창틀 없는 구간(뺌)이거나 치수 밖 X표. 큰 틀 문짝 차감은 이번에 하지 않는다
                    ev.reason = (R_PIECES if DOOR.search(ev.name + ev.glass) else
                                 "고정창 그림(명칭·사양에 문 표기 없음): 창틀 없는 구간(X표)을 뺀 창호 조각 합")
            elif elsewhere:
                ev.reason = "같은 부호가 같은 장의 다른 칸에도 그려져 있음 — 공통 그림으로 문짝을 빼지 않음"
            elif member:
                ev.reason = "공통 그림의 사양·유리 범례 확인 필요"
                kinds = ev.kinds
                if kinds and D.glass_layers(it)==1 and not getattr(it,"pieces",None):
                    ev.reason = ""
                    _shared(base,it,ev,_key(last.code)[2],min_w,kinds)
                    if rel is not None and ev.reason == HR.R_BEYOND:
                        ev.late_why = HR.attempt(ev, HR.beyond_header, base, it, ev, common, items, min_w, kinds, sheets, door_rows) or ""      # v63: 통과 못 하면 ev 는 그대로(보류)
            elif it.width and it.height and fixed_only(ev,sh,it.width,it.height,getattr(it,"hw_row",None) or ""):
                ev.fixed = True
            elif not D.glass_key(it) and DOOR.search(ev.name) and "고정창" in ev.glass and "자동문" in ev.name:
                ev.reason = "자동문 가동짝과 고정창의 유리 범위 확인 필요"
            elif not D.glass_key(it):
                ev.reason = R_SPEC
            else:
                ev.reason = "기존 판독"
            if _pieces_glass(it, ev, ext):
                it.glass_review = ev
                continue
            if ext:
                # v58 (계획 3번): 유리가 들어가는 범위를 그림에서 확인(같은 그림을 여러 부호가 쓰면 그림 주인 부호의 폭으로)
                owner = base if base is not None and it is not base and (member or tuple(it.region) == tuple(base.region)) else it
                _check_extent(it, ev, owner, common if member else it.region, cache, xmerge, big, rel)
                once_note(it)
            it.glass_review = ev


def _pieces_glass(it, ev, ext=True):
    """v59 보완 2: 창틀 없는 구간(X표)을 뺀 조각 규격 부호의 유리 판정을 면적과 맞춘다. 반환 True = 유리 빈칸으로 정함(더 보지 않음).
    - 창호 면적은 조각 합인데('면적' 켜짐) 유리를 조각 합으로 내지 않으면('파생유리_조각합사용' 꺼짐) 뺀 벽·기둥 구간이 유리에 다시 들어간다
      → 유리 빈칸 + 표시.
    - 유리 면적이 조각 합이면 판정 글도 조각 합 쪽(pieces_hold). 유리 범위 검산을 끈 경우에도 같다(켠 경우는 _check_extent 가 다시 정함)."""
    pc = getattr(it, "pieces", None) or {}
    fl = getattr(it, "frameless", None) or {}
    if fl.get("conflict") and not ext:
        # v60 (다)15: 충돌 구간은 창 크기에 포함한 채 두었다. 범위 검산을 끈 설정이면 그 구간이 유리에 그대로 들어간다 → 빈칸 + 표시
        ev.extent = {"ok": False, "groups": [], "marks": set(), "mats": {}, "kind_why": "", "why": FL_GLASS_CLASH}
        ev.glass_label = ""
        ev.pieces_hold = False
        return True
    if not pc.get("frameless"):
        return False
    if not pc.get("glass_on"):
        # v60 (다)15: 창틀 없는 구간을 뺀 부호의 유리는 조각 합이거나 빈칸이다. 조각 합 유리를 끈 설정(면적을 끈 경우 포함)에서
        # 총폭(W×H) 유리로 돌아가면 벽·기둥 구간이 유리에 들어간다 → 빈칸 + 표시
        ev.extent = {"ok": False, "groups": [], "marks": set(), "mats": {}, "kind_why": "", "why": FL_GLASS_OFF}
        ev.glass_label = ""
        ev.pieces_hold = False
        return True
    ev.pieces_hold = bool(pc.get("glass_on"))
    return False


def _member(it, common):
    """옆 폭 표의 부호 글(tag_box)이 공통 그림 영역 안에 있는가."""
    x, y = (it.tag_box[0]+it.tag_box[2])/2, (it.tag_box[1]+it.tag_box[3])/2
    return _inside(x, y, common)


def _drawn_elsewhere(it, sh, common):
    """같은 부호가 공통 그림 밖(머리 줄 제외)에 부호 글로 또 적혀 있는가(계획 1-1: 다른 칸에도 그려진 부호)."""
    key = _key(it.code)
    l, t, r, b = common
    for v in sh.texts:
        m = MARK.fullmatch(re.sub(r"\s", "", v.text).upper())
        if not m or _key(m[0]) != key or _inside(v.cx, v.cy, common):
            continue
        if l - 50 <= v.cx <= r + 50 and t - 1500 <= v.cy < t:
            continue                       # 공통 그림의 머리 줄(부호 및 개소)
        return True
    return False


def variant_widths(it, leaves, texts):
    """v58: 그림 주인 부호의 부분 치수(leaves) 중 변형 줄(그림 안 '부호:폭' 글)이 적힌 열만 바꿔 변형 부호의 폭을 검산한다.
    옆 표(그림 오른쪽)의 그 부호 전체 폭이 하나이고 W 와 같아야 하며, 변형 줄 합이 W 와 같아야 한다. 아니면 None."""
    key = _key(it.code)
    l, r = leaves[0][0], leaves[-1][1]
    side = [int(m[2]) for v in texts if (m := MEASURE.fullmatch(v.text.strip())) and _key(m[1]) == key and v.cx > r]
    if side != [it.width]:
        return None
    typ, num, suffix = key
    # 번호 없는 약식('SSDa:225')은 옆 표에 그 접미사의 전체 부호가 있고(위 side 검사) 그림 안에 다른 번호 부호 글이 없을 때만(계획 1-4)
    other_num = any((m := MARK.search(v.text.upper())) and m[1] == typ.upper() and int(m[2]) != num
                    and l < v.cx < r for v in texts)
    vals = {}
    for v in texts:
        raw = v.text.strip()
        m = MEASURE.fullmatch(raw)
        if not m and suffix and not other_num:
            s = re.fullmatch(r"\(?\s*" + typ + suffix + r"\s*:\s*(\d+)\s*\)?", raw, re.I)
            if s:
                m = MEASURE.fullmatch(f"{it.code}:{s[1]}")
        if not m or _key(m[1]) != key or not l < v.cx < r:
            continue
        cols = [i for i, (a, b, _) in enumerate(leaves) if a < v.cx < b]
        if len(cols) != 1 or cols[0] in vals:
            return None
        vals[cols[0]] = int(m[2])
    if not vals:
        return None
    widths = [vals.get(i, round(w)) for i, (a, b, w) in enumerate(leaves)]
    return widths if abs(sum(widths) - it.width) <= 2 else None


def _corner_why(it, sh, region, glass, summed, skip, xmerge, o, name=""):
    """v62: 한 번만 센 구간 때문에만 유리 범위 검산이 막혔을 때의 까닭. 그 구간을 뺀 나머지가 모두 통과하고 그 구간에 유리 표시가 하나도 없을 때만,
    아니면 ''(원래 까닭 그대로). 유리를 새로 내지 않는다."""
    seen = o["seen"]
    if any(min(v.x1, b[2]) - max(v.x0, b[0]) > 0 and min(v.y1, b[3]) - max(v.y0, b[1]) > 0 and
           (FIX.fullmatch(v.text.strip()) or GLAZING.fullmatch(v.text.strip())) for v in sh.texts for b, _ in seen):
        return ""
    kept = o["kept"]
    if not glass_extent(sh, region, it.width, it.height, glass, summed, skip=list(skip) + [kept], xmerge=xmerge)["ok"]:
        return ""
    ends = [[_corner_angle(sh, x, y) for x in (b[0], b[2])] for b, y in seen]
    corner = any(all(e[k] for e in ends) for k in (0, 1))         # 두 줄 모두 같은 쪽 변 옆에 모서리 각도 글(90° 같은)이 있음
    pc = getattr(it, "pieces", None) or {}
    area = pc["area"] if pc.get("frameless") and pc.get("glass_on") else it.width * it.height / 1e6
    from .bigframe_doors import _diagonals, _vees
    door = " (문짝 유리 포함)" if DOOR.search(name) or _vees(_diagonals(sh, region))[0] else ""      # 명칭이나 그림에 문이 있는 부호
    return (f"{'모서리' if corner else '두 번 놓은 구간'} {kept[4]:,.0f} 에 유리 표시(F·G) 없음 — 포함이면 유리 {area:.2f}㎡/개{door}. "
            f"{kept[4]:,.0f} 은 같은 그림을 두 번 놓은 것(블록 안 같은 자리)이라 폭에는 한 번만 들어 있음")


def _check_extent(it, ev, owner, region, cache, xmerge=False, big=False, rel=None):
    sh = it.region_sheet
    ev.pane_note = ""      # 다시 계산할 때 이전 문구가 남지 않게
    # v59 (가)2: 폭을 어디서 얻었는지(schedule2 가 기록한 폭 출처)로 정한다. 메모 글로 알아내지 않는다
    summed = getattr(owner, "width_src", None) in SUMMED_SRC
    # v59 (나): 창틀 없는 구간(X표)을 뺀 부호는 그 구간을 빼고 검사(통과하면 유리 면적 = 창호 조각 합)
    fl = getattr(owner, "frameless", None) if (getattr(owner, "pieces", None) or {}).get("frameless") else None
    skip = tuple(tuple(e) for e in (fl["excluded"] + fl.get("dup", []))) if fl else None
    # v62: 한 번만 세는 조각은 폭에서 뺄 X표가 없어도 전달한다(Q현장 SSD-28)
    o = once_of(owner, region, big) or {}
    if o.get("state") == "once":
        skip = tuple(tuple(e) for e in ((fl["excluded"] if fl else []) + o["dup"]))
    k = (id(sh), tuple(region), owner.width, owner.height, ev.glass, summed, skip, bool(xmerge))
    if k not in cache:
        cache[k] = glass_extent(sh, region, owner.width, owner.height, ev.glass, summed, skip=skip, xmerge=bool(xmerge))
    res = dict(cache[k])
    if o.get("state") == "hold":
        res.update(ok=False, why="; ".join(x for x in (f"그림 두 줄에 겹치는 구간 보류({o['why']})", "" if res["ok"] else res["why"]) if x))
    elif o.get("state") == "once" and not res["ok"]:
        res["why"] = _corner_why(owner, sh, region, ev.glass, summed, skip, bool(xmerge), o, ev.name) or res["why"]
    elif o.get("state") == "apart" and not res["ok"]:
        # 이어 그린 조각으로 한 번만 세면 부호 폭과 맞지만 원본에서 다른 자리라 그렇게 세지 않은 그림: 그 까닭을 적는다
        gs = _dim_groups(sh, region)[0] or []
        dup = _continuation_dups(gs)
        if dup and abs(sum(g["total"] for g in gs if g not in dup) - owner.width) <= 2:
            res["why"] = "이어 그린 조각처럼 보이는 " + "·".join(f"{g['total']:,.0f}" for g in dup) + f" 을 한 번으로 세지 않음({o['why']}); " + res["why"]
    if res["ok"] and owner is not it:
        texts = [v for v in sh.texts if _inside(v.cx, v.cy, region)]
        if it.height != owner.height:
            res.update(ok=False, why=f"변형 부호 높이 {it.height} 가 그림 주인 {owner.code} 높이 {owner.height} 와 다름")
        elif len(res["groups"]) != 1:
            res.update(ok=False, why="나눠 그린 공통 그림의 변형 폭은 검산하지 않음")
        else:
            widths = variant_widths(it, res["leaves"][0], texts)
            if not widths:
                res.update(ok=False, why=f"{owner.code} 공통 그림에서 {it.code} 의 변형 폭 줄(옆 표 전체 폭과 그림 안 변형 폭)을 확인하지 못함")
            else:
                res["variant"] = f"{owner.code} 그림, {it.code} 폭 " + "+".join(map(str, widths)) + f"={it.width}"
    set_extent(it, ev, res, fl)
    ev.late = None
    if rel is not None and not res["ok"] and it.width and it.height and owner is it and not fl and o.get("state") != "hold":
        # v63: 전체 치수 하나의 어긋남 때문에만 막힌 그림. 여기서는 v62 결과를 바꾸지 않고 따로 둔다(held_release.settle 이 문짝까지 확인된 때만 쓴다)
        from . import held_release as HR
        ev.late = (HR.attempt(ev, HR.late_total, sh, region, it.width, it.height, ev.glass, summed, skip, bool(xmerge), rel) or (None,))[0]


def set_extent(it, ev, res, fl=None):
    """유리 범위 검산 결과 res 를 ev 에 넣고 유리 줄 이름(glass_label)과 까닭 글을 정한다. fl = 창틀 없는 구간을 뺀 조각의 원자료(없으면 None)."""
    ev.glass_label, ev.label_note, ev.pieces_hold = "", "", False
    roles = spec_roles(ev.glass)
    if res["ok"] and res.get("f_only") and DOOR.search(ev.name) and not roles["door"]:
        # F 는 고정 칸의 표시라 문짝 유리의 근거가 되지 않는다. 문짝이 든 그림에서 F 만 있는 구간이 있으면
        # 문짝을 못 가를 때 틀 전체를 넣을 근거(사양 행의 문 유리 글)가 있어야 한다
        res = dict(res, ok=False, why="F 고정 표시만 있는 구간 " + ", ".join(f"{v:g}" for *_, v in res["f_only"])
                   + " 이 있고 문이 든 그림인데 사양 행에 문 유리 글이 없음(F 로 문짝 유리를 정하지 않음)")
    elif res["ok"] and res.get("door_cells") and not any("유리" in m for m in roles["door"]):
        # v59 (가)1: F 는 그 칸에만 근거다. 같은 구간 아래 문짝 칸은 사양 행의 문 유리 글이 있어야 유리로 본다
        res = dict(res, ok=False, why="고정 표시(F) 칸 아래 문짝 칸 " + str(len(res["door_cells"]))
                   + "곳에 유리 근거가 없음(사양 행에 문 유리 글 없음, F 로 문짝 유리를 정하지 않음)")
    ev.extent = res
    if not res["ok"]:
        ev.glass_label = ""
        ev.pieces_hold = False
        return
    old = D.glass_label(it.glass or D.spec_of(it))
    mats = {_bare(m) for m in res["mats"].values()}
    lab = D.glass_label(ev.glass)
    note = ""
    if roles["zone"]:
        lab, note = "종류 확인(구간별 사양)", "구간별 사양(구간별 면적 배분은 v59) — 틀 전체를 종류 확인 줄에 둠"
    elif res["kind_why"]:
        lab, note = "종류 확인", res["kind_why"]
    elif len(mats) > 1 and not (lab or "").startswith("두께혼합") and not (roles["door"] and roles["fixed"]):
        lab, note = "종류 확인", "칸마다 유리 기호의 범례 재료가 다름: " + ", ".join(sorted(res["mats"]))
    elif not lab:
        lab, note = "종류 확인", "사양 행에서 유리 두께·종류를 못 읽음"
    for k in ("bound_note", "total_note", "outside_note"):          # 뒤의 둘은 v63(전체 치수를 이어 다시 검산한 그림)
        if res.get(k):
            note = (note + "; " if note else "") + res[k]
    if old != lab and not lab.startswith("종류 확인"):
        note = (note + "; " if note else "") + f"예전 판독 '{old or '없음'}' 과 다름 — 자기 칸 '유리 및 마감' 행으로 정함"
    ev.glass_label = lab
    ev.label_note = note
    ev.pieces_hold = bool(fl)


def row_state(it, ev, d, entry, reason):
    """v58 (계획 2번 D): 판정 낱말과 근거. 유리_확인자리·확인사항·유리문_유리 시트가 같은 낱말을 쓴다."""
    ext = ev.extent
    extra = [x for x in (ev.label_note, entry.get("코킹표시"), ev.pane_note) if x and x not in (reason or "")]
    def _j(*xs):
        return "; ".join(dict.fromkeys(x for x in xs if x))
    if not d or not d.get("수량") or not (it.width and (it.height or d.get("유리"))):
        return ST_SIZE, _j("규격 또는 평면도 수량을 못 정함", ev.reason if ev.reason != "기존 판독" else "")
    if not d.get("유리"):
        why = ext["why"] if ext and not ext.get("ok") else ""
        return ST_RANGE, _j(why or ev.reason or "유리 사양 확인", ev.reason if why and ev.reason not in ("", "기존 판독") else "")
    if entry.get("면적"):
        return (ST_FIXKIND if entry.get("고정창종류확인") else ST_OUT), _j(reason, *extra)
    if ev.fixed:
        return ST_FIXED, _j("유리 면적은 창틀 없는 구간(X표)을 뺀 창호 조각 합" if getattr(ev, "pieces_hold", False) else "",
                            getattr(ev, "fixed_say", "") or "명칭과 사양 모두 고정창, 모든 폭 구간에 고정·유리 기호 일치", *extra)
    if ev.glass_label.startswith("종류 확인"):
        return ST_KIND, _j(ev.label_note, "문짝 유리가 섞여 있을 수 있음" if DOOR.search(ev.name + ev.glass) else "",
                           reason if reason not in ("기존 판독", "") else "", entry.get("코킹표시"))
    if reason == "기존 판독" or not reason:
        reason = "문짝과 고정창의 구분 확인"
    if getattr(ev, "pieces_hold", False):
        if not DOOR.search(ev.name + ev.glass):
            return ST_PFIX, _j("유리 면적은 창틀 없는 구간(X표)을 뺀 창호 조각 합", reason, *extra)
        return ST_PHOLD, _j("유리 면적은 창틀 없는 구간(X표)을 뺀 창호 조각 합", "문짝 유리가 섞여 있을 수 있음", reason, *extra)
    return ST_HOLD, _j("문짝 유리가 섞여 있을 수 있음" if DOOR.search(ev.name + ev.glass) else "", reason, *extra)


def review_rows(items, derived, result):
    """차감 장부 바깥의 빈칸도 일람표 행부터 역으로 대조한다."""
    detail = {d["부호"]: d for d in derived[1]}
    ledger = {d["부호"]: d for d in (result or {}).get("ledger", [])}
    for it in items:
        ev = getattr(it, "glass_review", None)
        if not ev:
            continue
        d = detail.get(it.code, {})
        entry = ledger.get(it.code, {})
        reason = entry.get("근거") or ev.reason
        # 유리문_유리 시트 근거 맨 앞의 판정 낱말은 여기서 따로 칸으로 내므로 뗀다
        reason = re.sub(r"^(?:문짝 제외(?:\(고정창 종류 확인\))?|면적 빈칸\([^)]*\)|분리 보류\([^)]*\)|종류 확인): ", "", reason or "")
        state, reason = row_state(it, ev, d, entry, reason)
        ev.status = state
        ev.note = reason
        yield [it.code, it.sheet, d.get("수량"), state, ev.name, ev.glass,
               round(entry["면적"],2) if entry.get("면적") else None, d.get("유리"), reason,
               f"{(ev.box[0]+ev.box[2])/2:.0f}, {(ev.box[1]+ev.box[3])/2:.0f}"]
