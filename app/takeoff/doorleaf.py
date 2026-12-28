"""v44 3단계(질문모음 14): 일람표 그림에서 문짝 수를 읽는다(한 짝 여닫이문인지).

derived.leaves() 의 '문짝' 값은 폭 1,500 문턱과 '양개·쌍여닫이' 글자로 정한 가정이라 쓰지 않는다(주 세션 지시 2026-12-08).
여기서는 그림만 본다: 일람표 칸의 문 그림 형판(elevmatch.make_template)에서
  - 열림 표시(꼭짓점이 창틀·나눔선 위에 있는 꺾인 두 사선, elevmatch.has_open_mark 와 같은 판정)의 꼭짓점 수 = 여닫이 문짝 수,
  - 테두리 띠 밖 나눔선(elevmatch.template_profile 의 div_h·div_v)이 없으면 고정창·옆창·위창이 딸리지 않은 문.
꼭짓점이 정확히 하나이고 나눔선이 없을 때만 '한 짝 여닫이문(그림 확인)'. 나머지는 못 정함(이유와 함께).
v49: 두 짝 여닫이 확정은 figure_two_leaves(아래, 따로 부름. figure_leaves 결과는 바꾸지 않음).
"""
import math
import re

from .elevmatch import (OPEN_BEND_DEG, PROFILE_BAND_MM, PROFILE_DIAG_RATIO, PROFILE_DIV_RATIO, _merge, _seg_index_of,
                        make_template, template_profile)

TOL = 15


def open_apexes(tpl, tol=TOL):
    """형판 안 열림 표시 꼭짓점 목록 [(x, y)] (가까운 것은 하나로)."""
    W, H, _ = tpl
    ix = _seg_index_of(tpl, tol)
    lim = PROFILE_DIAG_RATIO * min(W, H)
    ds = set()
    for lst in ix.d.values():
        for s in lst:
            if math.hypot(s[2] - s[0], s[3] - s[1]) >= lim:
                ds.add(s)
    ends = []
    for s in ds:
        ends.append(((s[0], s[1]), (s[2], s[3]), s))
        ends.append(((s[2], s[3]), (s[0], s[1]), s))
    r = tol * 1.5
    lo, hi = math.cos(math.radians(180 - OPEN_BEND_DEG)), math.cos(math.radians(OPEN_BEND_DEG))
    out = []
    for i in range(len(ends)):
        (px, py), (pfx, pfy), s = ends[i]
        for j in range(i + 1, len(ends)):
            (qx, qy), (qfx, qfy), t = ends[j]
            if t is s or abs(px - qx) > r or abs(py - qy) > r:
                continue
            ax, ay = (px + qx) / 2, (py + qy) / 2
            ux, uy, vx, vy = pfx - ax, pfy - ay, qfx - ax, qfy - ay
            nu, nv = math.hypot(ux, uy), math.hypot(vx, vy)
            if not nu or not nv:
                continue
            c = (ux * vx + uy * vy) / (nu * nv)
            if not (lo <= c <= hi):
                continue
            if ix.h_cover(ay, ax - r, ax + r) > 0 or ix.v_cover(ax, ay - r, ay + r) > 0:
                if not any(abs(ax - a) <= tol * 3 and abs(ay - b) <= tol * 3 for a, b in out):
                    out.append((ax, ay))
    return out


def figure_leaves(item, tol=TOL):
    """반환 (문짝 수 또는 None, 설명). 1 은 '한 짝 여닫이문, 고정창 없음'으로 그림에서 확인된 것만."""
    try:
        tpl = make_template(item, tol)
    except Exception as ex:
        return None, f"일람표 그림 형판을 못 만듦({type(ex).__name__})"
    if not tpl:
        return None, "일람표 그림에서 W×H 외곽을 못 찾음"
    prof = template_profile(tpl, tol)
    ap = open_apexes(tpl, tol)
    if prof["div_v"] or prof["div_h"]:
        return None, f"그림에 나눔선이 있음(세로 {prof['div_v']}·가로 {prof['div_h']}): 옆·위 고정창이나 여러 짝일 수 있음"
    if len(ap) == 1:
        return 1, "일람표 그림: 열림 표시 1개, 나눔선 없음(한 짝 여닫이문)"
    if len(ap) == 0:
        return None, "일람표 그림에 열림 표시(꺾인 사선)가 없음 — 문짝 수를 그림으로 못 정함"
    return None, f"일람표 그림에 열림 표시 {len(ap)}개(나눔선 없이) — 한 짝으로 보지 않음"


# ---------------------------------------------------------------------------------------------------------------
# v49: 두 짝 여닫이 확정(figure_two_leaves). figure_leaves(한 짝)는 위 그대로이고, 이 함수는 따로 부른다(한 짝 결과가 바뀌지 않게).
# 조건(검토자 검토 docs/검토_2026-12-09_양개문도어록.md, 주 세션 지시 2026-12-09):
#   ① 문틀 외곽(W×H 형판)을 찾음
#   ② 전 높이(바닥~문틀 위, 테두리 띠 안까지)를 끊김 없이 잇는 세로 나눔선이 정확히 하나, 가로 나눔선 없음
#   ③ 나눔선으로 나뉜 양쪽 칸 각각에, 그 칸 안의 두 사선이 한 쌍(꼭짓점 하나에서 만나 꺾이고, 꼭짓점은 그 칸의 한쪽 세로 변 위,
#      두 사선의 다른 끝은 그 칸의 반대쪽 세로 변의 위·아래 두 모서리)을 이루는 열림 표시가 정확히 하나.
#      양쪽 칸의 사선을 섞은 쌍(나눔선 위·아래 끝에서 만나는 것)은 어느 칸에도 세지 않는다(꼭짓점 겹쳐 세기 막음).
#   ④ 폭·폭 비율로 보충하지 않는다(크기가 다른 두 짝도 각 칸의 열림 표시로만).
#   한 칸에만 표시(고정짝·옆 고정창 의심), 사선이 나눔선을 가로지름, 한 칸에 표시 여럿은 미확인.
# 외곽을 못 찾으면, 외곽 가로·세로선이 같은 줄에 겹쳐 그린 조각으로 되어 있는지(합치면 W·H) 한 번 더 본다(L현장중앙 FSD-4·SD-2:
# 윗변·아랫변이 1,755 + 900 두 조각으로 겹쳐 그려져 한 선이 1,800 이 아님). 이 보완은 이 함수 안에서만 쓰고 make_template 는 그대로다.
TWO_FULL_SLACK = 1.0     # 나눔선이 띠(PROFILE_BAND_MM) 안에서 시작·끝나면 전 높이로 본다(띠 = 문틀 테두리)
_MERGE_GAP = 0.5         # 같은 줄(좌표 차 0.5 이하)에서 겹치거나 맞닿은(틈 0.5 이하) 조각만 잇는다


def _merged_segments(segs):
    """같은 줄에 겹쳐 그린 가로·세로 조각을 하나로 잇는다(틈이 있는 것은 잇지 않음). 사선은 그대로."""
    hs, vs, other = {}, {}, []
    for s in segs:
        x0, y0, x1, y1 = s
        if abs(y0 - y1) <= _MERGE_GAP and abs(x1 - x0) > _MERGE_GAP:
            hs.setdefault(round((y0 + y1) / 2, 1), []).append((min(x0, x1), max(x0, x1)))
        elif abs(x0 - x1) <= _MERGE_GAP and abs(y1 - y0) > _MERGE_GAP:
            vs.setdefault(round((x0 + x1) / 2, 1), []).append((min(y0, y1), max(y0, y1)))
        else:
            other.append(s)

    def run(iv):
        out = []
        for a, b in sorted(iv):
            if out and a <= out[-1][1] + _MERGE_GAP:
                out[-1][1] = max(out[-1][1], b)
            else:
                out.append([a, b])
        return out
    res = list(other)
    for y, iv in hs.items():
        res += [(a, y, b, y) for a, b in run(iv)]
    for x, iv in vs.items():
        res += [(x, a, x, b) for a, b in run(iv)]
    return res


class _Shim:
    def __init__(self, item, segs):
        self.region, self.width, self.height = item.region, item.width, item.height
        self.region_sheet = type("S", (), {})()
        self.region_sheet.segments = segs


def _template_for_two(item, tol):
    """(형판, 보완 설명 또는 '') — 형판을 못 만들면 (None, 까닭)."""
    try:
        tpl = make_template(item, tol)
    except Exception as ex:
        return None, f"일람표 그림 형판을 못 만듦({type(ex).__name__})"
    if tpl:
        return tpl, ""
    sh, reg = getattr(item, "region_sheet", None), getattr(item, "region", None)
    if sh is None or reg is None or not item.width or not item.height:
        return None, "일람표 그림에서 W×H 외곽을 못 찾음"
    l, t, r, b = reg
    m = max(tol * 10, (b - t) * 0.04)
    segs = [s for s in sh.segments if l - m <= min(s[0], s[2]) and max(s[0], s[2]) <= r + m and
            t - m <= min(s[1], s[3]) and max(s[1], s[3]) <= b + m]
    try:
        tpl = make_template(_Shim(item, _merged_segments(segs)), tol)
    except Exception as ex:
        return None, f"일람표 그림 형판을 못 만듦({type(ex).__name__})"
    if not tpl:
        return None, "일람표 그림에서 W×H 외곽을 못 찾음(같은 줄에 겹친 조각을 이어도 못 찾음)"
    return tpl, "외곽선이 같은 줄에 겹쳐 그린 조각(이으면 W×H)"


def _divider(tpl, tol):
    """세로 나눔선 하나의 (왼쪽 x, 오른쪽 x, 전 높이 여부). template_profile 과 같은 묶음(띠 밖, 높이 25% 이상, 붙은 줄은 하나)."""
    W, H, parts = tpl
    band = min(PROFILE_BAND_MM, 0.15 * min(W, H))
    cols = {}
    for p in parts:
        if p[0] == "v" and band < p[1] < W - band:
            cols.setdefault(round(p[1] / (2 * tol)), []).append(p)
    keys = sorted(k for k, ps in cols.items() if sum(b - a for a, b in _merge([(q[2], q[3]) for q in ps], tol)) >= PROFILE_DIV_RATIO * H)
    if not keys:
        return None
    groups, cur = [], [keys[0]]
    for k in keys[1:]:
        if k - cur[-1] > 1:
            groups.append(cur)
            cur = [k]
        else:
            cur.append(k)
    groups.append(cur)
    if len(groups) != 1:
        return None
    ps = [q for k in groups[0] for q in cols[k]]
    xs = [q[1] for q in ps]
    runs = _merge([(q[2], q[3]) for q in ps], tol)
    full = any(a <= band * TWO_FULL_SLACK and b >= H - band * TWO_FULL_SLACK for a, b in runs)
    return min(xs), max(xs), full


def _panel_marks(diags, pl, pr, H, ix, tol):
    """칸 [pl, pr] 안 사선들로 이룬 열림 표시 꼭짓점 목록(가까운 것은 하나로)."""
    r = tol * 1.5
    pw = pr - pl
    cx = max(3 * tol, min(PROFILE_BAND_MM, 0.15 * pw))     # 세로 변 허용
    cy = max(3 * tol, min(PROFILE_BAND_MM, 0.15 * H))      # 위·아래 모서리 허용
    lo, hi = math.cos(math.radians(180 - OPEN_BEND_DEG)), math.cos(math.radians(OPEN_BEND_DEG))
    ends = []
    for s in diags:
        ends.append(((s[0], s[1]), (s[2], s[3]), s))
        ends.append(((s[2], s[3]), (s[0], s[1]), s))
    out = []
    for i in range(len(ends)):
        (px, py), (pfx, pfy), s = ends[i]
        for j in range(i + 1, len(ends)):
            (qx, qy), (qfx, qfy), t = ends[j]
            if t is s or abs(px - qx) > r or abs(py - qy) > r:
                continue
            ax, ay = (px + qx) / 2, (py + qy) / 2
            ux, uy, vx, vy = pfx - ax, pfy - ay, qfx - ax, qfy - ay
            nu, nv = math.hypot(ux, uy), math.hypot(vx, vy)
            if not nu or not nv:
                continue
            c = (ux * vx + uy * vy) / (nu * nv)
            if not (lo <= c <= hi):
                continue
            if not (ix.h_cover(ay, ax - r, ax + r) > 0 or ix.v_cover(ax, ay - r, ay + r) > 0):
                continue
            # 꼭짓점은 칸의 한쪽 세로 변, 다른 끝 둘은 반대쪽 세로 변의 위·아래 모서리
            if abs(ax - pl) <= cx:
                far_x = pr
            elif abs(ax - pr) <= cx:
                far_x = pl
            else:
                continue
            if not (abs(pfx - far_x) <= cx and abs(qfx - far_x) <= cx):
                continue
            ys = sorted((pfy, qfy))
            if not (ys[0] <= cy and ys[1] >= H - cy):
                continue
            if not any(abs(ax - a) <= tol * 3 and abs(ay - b) <= tol * 3 for a, b in out):
                out.append((ax, ay))
    return out


def figure_two_leaves(item, tol=TOL):
    """반환 (2 또는 None, 설명). 2 는 위 ①~④ 를 모두 만족해 '두 짝 여닫이문(그림 확인)'인 것만."""
    tpl, fix = _template_for_two(item, tol)
    if not tpl:
        return None, fix
    W, H, parts = tpl
    pre = f"({fix}) " if fix else ""
    prof = template_profile(tpl, tol)
    if prof["div_h"]:
        return None, pre + f"그림에 가로 나눔선 {prof['div_h']}개: 위·아래 고정창이 딸렸을 수 있음 — 두 짝 문으로 확정 못 함"
    if prof["div_v"] != 1:
        return None, pre + (f"그림에 세로 나눔선 {prof['div_v']}개(하나가 아님)" if prof["div_v"] else "그림에 세로 나눔선 없음") + " — 두 짝 문으로 확정 못 함"
    dv = _divider(tpl, tol)
    if not dv:
        return None, pre + "세로 나눔선 위치를 못 정함 — 두 짝 문으로 확정 못 함"
    xa, xb, full = dv
    if not full:
        return None, pre + "세로 나눔선이 바닥~문틀 위를 끊김 없이 잇지 않음(옆 고정창·부분 칸일 수 있음) — 두 짝 문으로 확정 못 함"
    ix = _seg_index_of(tpl, tol)
    lim = PROFILE_DIAG_RATIO * min(W, H)
    mid, e = (xa + xb) / 2, tol * 1.5
    left, right, cross = [], [], 0
    for p in parts:
        if p[0] != "d" or math.hypot(p[3] - p[1], p[4] - p[2]) < lim:
            continue
        s = (p[1], p[2], p[3], p[4])
        lo_x, hi_x = min(s[0], s[2]), max(s[0], s[2])
        if hi_x <= xb + e and lo_x < mid:
            left.append(s)
        elif lo_x >= xa - e and hi_x > mid:
            right.append(s)
        else:
            cross += 1
    if cross:
        return None, pre + f"사선 {cross}개가 세로 나눔선을 가로지름 — 두 짝 문으로 확정 못 함"
    ml = _panel_marks(left, 0.0, xa, H, ix, tol)
    mr = _panel_marks(right, xb, W, H, ix, tol)
    nl, nr = len(ml), len(mr)
    if nl == 1 and nr == 1:
        return 2, pre + f"일람표 그림: 세로 나눔선 1개(전 높이, 왼쪽 칸 {xa:.0f}·오른쪽 칸 {W - xb:.0f}), 가로 나눔선 없음, 양쪽 칸에 열림 표시 각 1개(두 짝 여닫이문)"
    if (nl, nr) in ((1, 0), (0, 1)):
        return None, pre + "한 칸에만 열림 표시(고정짝 문 또는 옆 고정창일 수 있음) — 두 짝 문으로 확정 못 함"
    if nl == 0 and nr == 0:
        return None, pre + "세로 나눔선 양쪽 칸 모두 칸 안의 열림 표시(한 칸 안 두 사선의 쌍) 없음 — 두 짝 문으로 확정 못 함"
    return None, pre + f"한 칸에 열림 표시가 여럿(왼쪽 {nl}·오른쪽 {nr}) — 두 짝 문으로 확정 못 함"


# ---------------------------------------------------------------------------------------------------------------
# v67: 두 짝 폭 비교, 문 그림의 표시(도어체크 보강 네모, 도어록 지시선). 위 판정(figure_leaves·figure_two_leaves)은 바꾸지 않는다.
def two_leaf_widths(item, tol=TOL):
    """figure_two_leaves 가 2 인 부호의 (왼쪽 칸 폭, 오른쪽 칸 폭). 아니면 None."""
    if figure_two_leaves(item, tol)[0] != 2:
        return None
    tpl, _ = _template_for_two(item, tol)
    xa, xb, _full = _divider(tpl, tol)
    return xa, tpl[0] - xb


def handle_two_leaves(item, tol=TOL):
    """문짝 수 칸·도어클로저·접지 보강철물용 두 짝 확인(반환 2 또는 None). 손잡이·보강판의 짧은 가로선이 figure_two_leaves 에서 가로 나눔선으로
    세어지고, 문 높이가 낮아(1,800 미만) drawn_leaves 의 문짝 표시에도 안 잡히는 문(O현장 SD-3 1,220×1,520).
    two_leaf_marks(가운데 전 높이 세로선 + 양쪽 칸 열림 표시 1개씩)에 더해: 세로 나눔선 1개, 문틀 테두리 밖의 가로선이 모두 가운데(폭 25~75%)에만
    있어야 한다(문틀 세로 변 쪽으로 뻗은 선이 하나라도 있으면 위·아래 칸을 나누는 선일 수 있어 확정하지 않는다)."""
    if getattr(item, "_other_widths", ()):
        return None
    if figure_two_leaves(item, tol)[0] == 2 or two_leaf_marks(item, tol) is None:
        return None
    tpl, _ = _template_for_two(item, tol)
    W, H, parts = tpl
    prof = template_profile(tpl, tol)
    if not prof["div_h"] or prof["div_v"] != 1:
        return None
    band = min(PROFILE_BAND_MM, 0.15 * min(W, H))
    if any(p[0] == "h" and band < p[1] < H - band and (p[2] < 0.25 * W or p[3] > 0.75 * W) for p in parts):
        return None
    return 2


def picture_leaves(item, tol=TOL):
    """그림으로 확정한 문짝 수 또는 None: drawn_leaves, 못 정하면 handle_two_leaves. 오류가 나면 앞 값(None)."""
    n = drawn_leaves(item, tol)[0]
    if n:
        return n
    try:
        return handle_two_leaves(item, tol)
    except Exception:
        return None


# 칸 글 한 덩이가 끝까지 아는 말일 때만(‘FLOOR CLOSER’·‘도어록 보강철판’은 걸리지 않는다)
CLOSER_LABEL = re.compile(r"\s*(?:(?:DOOR\s*)?CLOSER|(?:방화용\s*)?도[어아]\s*(?:체크|클로[저져]))\s*(?:보강(?:\s*철[판물])?|설치(?:\s*부위)?)?\s*(?:\(\s*방화용\s*\))?\s*", re.I)
LOCK_LABEL = re.compile(r"\s*도[어아]\s*[록락]\s*")


def _door_box(item, tol):
    """일람표 그림의 문틀 외곽 (x0, y0, W, H) — 도면 좌표(y 는 아래로). 못 찾으면 None."""
    from .tempered_glass import _figure
    try:
        _a, tpl, org, _j = _figure(item, tol)
    except Exception:
        return None
    if not tpl or not org:
        return None
    return org[0], org[1], tpl[0], tpl[1]


def _labels(item, rx):
    sh, rg = getattr(item, "region_sheet", None), getattr(item, "region", None)
    if sh is None or not rg:
        return []
    l, t, r, b = rg
    return [x for x in sh.texts if l <= x.cx <= r and t <= x.cy <= b and rx.fullmatch(x.text or "")]


def _near(item):
    """부호 칸(+10% 여유)에 걸친 선분만 — 시트 전체를 문마다 되풀이해 훑지 않는다."""
    l, t, r, b = item.region
    m = 0.1 * max(r - l, b - t)
    l, t, r, b = l - m, t - m, r + m, b + m
    return [s for s in item.region_sheet.segments if max(s[0], s[2]) >= l and min(s[0], s[2]) <= r and max(s[1], s[3]) >= t and min(s[1], s[3]) <= b]


def _leader_ends(segments, label):
    """글 왼쪽에 붙은 가로 지시선(같은 높이에서 맞닿아 이어 그린 조각까지)의 반대쪽 끝 [(x, y)]."""
    th = max(label.y1 - label.y0, 1.0)
    hs = [(min(x0, x1), max(x0, x1), y0) for x0, y0, x1, y1 in segments if abs(y0 - y1) <= 1 and abs(y0 - label.cy) <= th]
    out = []
    for lo, hi, y in hs:
        if not (label.x0 - 3 * th <= hi <= label.x0 + 0.5 * th and hi - lo > 0.5 * th):
            continue
        for _ in range(10):
            nxt = [a for a, b, yy in hs if abs(yy - y) <= 1 and abs(b - lo) <= 2 and a < lo - 2]
            if not nxt:
                break
            lo = min(nxt)
        out.append((lo, y))
    return out


def _small_rects(segments, box, tol):
    """문틀 외곽 안의 작은 가로 네모 [(x0, y0, x1, y1)] (폭 150~450, 높이 50~220: 도어체크 자리 표시 크기)."""
    bx, by, W, H = box
    hs, vs = {}, []
    for x0, y0, x1, y1 in segments:
        if max(x0, x1) < bx - tol or min(x0, x1) > bx + W + tol or max(y0, y1) < by - tol or min(y0, y1) > by + H + tol:
            continue
        if abs(y0 - y1) <= 1 and 150 <= abs(x1 - x0) <= 450:
            hs.setdefault((round(min(x0, x1) / 5), round(max(x0, x1) / 5)), []).append((min(x0, x1), max(x0, x1), y0))
        elif abs(x0 - x1) <= 1:
            vs.append((x0, min(y0, y1), max(y0, y1)))
    out = []
    for lst in hs.values():
        lst.sort(key=lambda s: s[2])
        for i, a in enumerate(lst):
            for b in lst[i + 1:]:
                if b[2] - a[2] > 220:
                    break
                if b[2] - a[2] < 50:
                    continue
                if all(any(abs(vx - x) <= 6 and v0 <= a[2] + 6 and v1 >= b[2] - 6 for vx, v0, v1 in vs) for x in (a[0], a[1])):
                    out.append((a[0], a[2], a[1], b[2]))
    return out


def closer_label(item):
    """문 그림 칸에 도어체크 표시 글(‘도어체크’·‘도어체크 보강철판’ 등)이 있으면 True."""
    return bool(_labels(item, CLOSER_LABEL))


def closer_marks(item, tol=TOL):
    """문 그림의 도어체크 표시 네모 수(1개당). 반환 (수 또는 None, 설명).
    표시 글(CLOSER 보강·DOOR CLOSER·도어클로저)의 지시선이 닿은 작은 네모를 기준으로, 문틀 안 같은 높이의 같은 크기 네모를 짝마다 하나씩 센다."""
    labs = _labels(item, CLOSER_LABEL)
    if not labs:
        return None, "그림에 도어체크 표시 글 없음"
    box = _door_box(item, tol)
    if not box:
        return None, "문틀 외곽을 못 찾음"
    bx, by, W, H = box
    near = _near(item)
    rects = _small_rects(near, box, tol)
    hit = []
    for lab in labs:
        for ex, ey in _leader_ends(near, lab):
            for r in rects:
                if r[0] - 30 <= ex <= r[2] + 30 and r[1] - 30 <= ey <= r[3] + 30 and r[1] - by <= 0.2 * H:
                    hit.append(r)
    if not hit:
        return None, "도어체크 표시 글의 지시선이 문 위쪽 네모에 닿지 않음"
    w, h, top = hit[0][2] - hit[0][0], hit[0][3] - hit[0][1], hit[0][1]
    same = []
    for r in rects:
        if abs((r[2] - r[0]) - w) <= 15 and abs((r[3] - r[1]) - h) <= 15 and abs(r[1] - top) <= 30:
            if not any(abs(r[0] - q[0]) <= 60 for q in same):          # 겹쳐 그린 테두리는 하나로
                same.append(r)
    two = two_leaf_marks(item, tol) is not None
    if len(same) > (2 if two else 1):
        return None, f"같은 크기 네모 {len(same)}개가 문짝 수보다 많음"
    if len(same) == 2:
        wl, wr = two_leaf_marks(item, tol)
        mid = bx + (wl + W - wr) / 2                       # 실제 나눔선(비대칭 양개문)
        c1, c2 = sorted((r[0] + r[2]) / 2 for r in same)
        if not c1 < mid < c2:
            return None, "네모 2개가 같은 문짝 쪽에 있음"
    return len(same), f"문 그림의 '{labs[0].text.strip()}' 표시 네모 {len(same)}개({w:.0f}×{h:.0f})"


class _AnyLine:
    def h_cover(self, *a):
        return 1

    v_cover = h_cover


def two_leaf_marks(item, tol=TOL):
    """표시(네모·손잡이 판)의 가로선을 고정창 나눔선으로 보지 않는 두 짝 확인: 가운데 전 높이 세로선(두 문틀이 맞닿아 100 이내로 두 줄인 것 포함) 하나와,
    양쪽 칸마다 모서리에서 모서리까지 닿는 열림 표시 1개. 표시 글을 읽는 자리에서만 쓴다. 반환 (왼쪽 폭, 오른쪽 폭) 또는 None."""
    tpl, _ = _template_for_two(item, tol)
    if not tpl:
        return None
    W, H, parts = tpl
    band = min(PROFILE_BAND_MM, 0.15 * min(W, H))
    cols = {}
    for p in parts:
        if p[0] == "v" and band < p[1] < W - band:
            cols.setdefault(round(p[1] / (2 * tol)), []).append(p)
    xs = [q[1] for ps in cols.values() if any(a <= band and b >= H - band for a, b in _merge([(q[2], q[3]) for q in ps], tol)) for q in ps]
    if not xs or max(xs) - min(xs) > 100:
        return None
    xa, xb = min(xs), max(xs)
    if not 0.2 * W <= (xa + xb) / 2 <= 0.8 * W:
        return None
    lim = PROFILE_DIAG_RATIO * min(W, H)
    mid, e = (xa + xb) / 2, tol * 1.5
    ix = _AnyLine()          # 문짝 안쪽 테두리를 안 그린 그림도 있어, 꼭짓점은 칸의 세로 변 자리(±띠)에 있으면 된다
    left, right = [], []
    for p in parts:
        if p[0] != "d" or math.hypot(p[3] - p[1], p[4] - p[2]) < lim:
            continue
        sg = (p[1], p[2], p[3], p[4])
        lo_x, hi_x = min(sg[0], sg[2]), max(sg[0], sg[2])
        if hi_x <= xb + e and lo_x < mid:
            left.append(sg)
        elif lo_x >= xa - e and hi_x > mid:
            right.append(sg)
        else:
            return None
    if len(_panel_marks(left, 0.0, xa, H, ix, tol)) == 1 and len(_panel_marks(right, xb, W, H, ix, tol)) == 1:
        return xa, W - xb
    return None


def lock_label(item, tol=TOL):
    """문 그림 안을 가리키는 '도어록' 지시 글이 있으면 True. 문 그림 = 지시선 끝의 왼쪽·오른쪽에 있는 부호 높이만큼 긴 세로선 쌍
    (간격이 부호 폭의 0.45~1.2배) + 그 위를 잇는 가로선 + 그 안의 열림 표시 사선. 세로선 하나·표 테두리는 문으로 보지 않는다."""
    labs = _labels(item, LOCK_LABEL)
    if not labs or not item.width or not item.height:
        return False
    l, t, r, b = item.region
    H, W = item.height, item.width
    near = _near(item)
    long_v = [(x0, min(y0, y1), max(y0, y1)) for x0, y0, x1, y1 in near
              if abs(x0 - x1) <= 1 and l <= x0 <= r and 0.93 * H <= abs(y1 - y0) <= 1.02 * H]
    tops = [(min(x0, x1), max(x0, x1), y0) for x0, y0, x1, y1 in near if abs(y0 - y1) <= 1]
    diags = [(min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)) for x0, y0, x1, y1 in near if abs(x0 - x1) > 1 and abs(y0 - y1) > 1]
    for lab in labs:
        for ex, ey in _leader_ends(near, lab):
            vs = [v for v in long_v if abs(v[0] - ex) <= W and v[1] - tol <= ey <= v[2] + tol]
            left = sorted({v for v in vs if v[0] < ex}, reverse=True)
            right = sorted({v for v in vs if v[0] > ex})
            for a in left:
                for c in right:
                    w = c[0] - a[0]
                    if not 0.45 * W <= w <= 1.2 * W:
                        continue
                    top = max(a[1], c[1])
                    if not any(lo <= a[0] + 0.05 * w and hi >= c[0] - 0.05 * w and abs(y - top) <= max(tol, 0.03 * H) for lo, hi, y in tops):
                        continue
                    if any(lo >= a[0] - tol and hi <= c[0] + tol and y0 >= top - tol and y1 <= top + H + tol and hi - lo >= 0.3 * w and y1 - y0 >= 0.3 * H
                           for lo, hi, y0, y1 in diags):
                        return True
    return False


# ---------------------------------------------------------------------------------------------------------------
# v67 x_b: 위·옆 고정창이 딸린 문의 문짝 수. 위 두 판정은 '그림 전체가 문 한 틀'일 때만 확정하므로, 그 밖의 문은
# 문짝 모양의 열림 표시(꼭짓점에서 만나는 두 사선, 다른 끝은 문짝 반대쪽 세로 변의 위·아래)를 직접 센다. 위 판정은 바꾸지 않는다.
LEAF_W = (400, 1400)      # 문짝 한 짝 폭(mm)
LEAF_H = (1800, 3300)     # 문짝 높이(mm). 창·점검구처럼 낮은 표시는 이 경로로 세지 않는다
_LEAF_SNAP = 60           # 꼭짓점·끝이 문짝 변에서 떨어진 허용(mm). 사선을 문틀 선보다 조금 넘겨 그린 그림이 있다


def leaf_marks(segments, region):
    """칸 안의 문짝 열림 표시 [(x0, x1, y0, y1)] 와 표시에 쓰이지 않은 긴 사선 수."""
    l, t, r, b = region
    ds, vs = [], []
    for x0, y0, x1, y1 in segments:
        if max(x0, x1) < l or min(x0, x1) > r or max(y0, y1) < t or min(y0, y1) > b:
            continue
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        if dx > 20 and dy > 20 and math.hypot(dx, dy) >= 900:
            ds.append((x0, y0, x1, y1))
        elif dx <= 2 and dy > 20:
            vs.append((x0, min(y0, y1), max(y0, y1)))

    def on_line(x, y):
        s = _LEAF_SNAP
        return any(abs(v - x) <= s and a - s <= y <= c + s for v, a, c in vs)

    if len(ds) > 204:
        return [], len(ds)  # 두 짝에 쓰일 네 선을 빼도 200개 초과. 빗금 속 문짝 수는 보류
    ends = []
    for i, s in enumerate(ds):
        ends.append((s[0], s[1], s[2], s[3], i))
        ends.append((s[2], s[3], s[0], s[1], i))
    ends.sort()
    marks, used = [], set()
    for i, (px, py, pfx, pfy, si) in enumerate(ends):
        for qx, qy, qfx, qfy, ti in ends[i + 1:]:
            if qx - px > 20:
                break
            if ti == si or abs(py - qy) > 20 or abs(pfx - qfx) > _LEAF_SNAP:
                continue
            ax, ay, fx = (px + qx) / 2, (py + qy) / 2, (pfx + qfx) / 2
            top, bot = sorted((pfy, qfy))
            w, h = abs(fx - ax), bot - top
            if not (LEAF_W[0] <= w <= LEAF_W[1] and LEAF_H[0] <= h <= LEAF_H[1] and top + 0.3 * h <= ay <= bot - 0.3 * h):
                continue
            if not (on_line(ax, ay) and on_line(pfx, pfy) and on_line(qfx, qfy)):
                continue
            used.update((si, ti))
            x0, x1 = sorted((ax, fx))
            if not any(min(x1, m[1]) - max(x0, m[0]) > 0.5 * min(x1 - x0, m[1] - m[0]) and abs(bot - m[3]) <= 100 for m in marks):
                marks.append((x0, x1, top, bot))
    # 문틀 밖의 고립된 지시선은 제외한다. 문틀 안이나 열림 선에 닿은 긴 사선은 하나만 남아도 보류.
    rest = [s for i, s in enumerate(ds) if i not in used]
    tall = [(x, a, b) for x, a, b in vs if b - a >= 0.8 * LEAF_H[0]]

    def inside(x, y):
        xs = [v for v, a, b in tall if a - _LEAF_SNAP <= y <= b + _LEAF_SNAP]
        return xs and min(xs) - _LEAF_SNAP <= x <= max(xs) + _LEAF_SNAP

    def unresolved(line):
        if all(inside(x, y) or on_line(x, y) for x, y in (line[:2], line[2:])):
            return True
        return any(other is not line and any(abs(px - qx) <= 20 and abs(py - qy) <= 20
                   for px, py in (line[:2], line[2:]) for qx, qy in (other[:2], other[2:])) for other in ds)
    return marks, sum(1 for line in rest if unresolved(line))


def shared_figures(items):
    """파생물량과 금속물량이 같은 판정을 쓰도록 같은 그림을 쓰는 다른 부호의 폭을 먼저 기록한다."""
    groups = {}
    for it in items:
        sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
        if sh is not None and rg:
            groups.setdefault((id(sh), tuple(rg)), []).append(it)
    shared = set()
    for group in groups.values():
        for it in group:
            others = tuple(getattr(o, "width", None) for o in group if o.code != it.code)
            if others:
                shared.add(id(it))
            if others != getattr(it, "_other_widths", ()):
                it._other_widths = others
                it._drawn_leaves = None
    return shared


def drawn_leaves(item, tol=TOL):
    """일람표 그림의 문짝 수. 반환 (수 또는 None, 설명, 보인 열림 표시 수).
    수는 1·2 만 확정한다(셋 이상은 확정하지 않고 보인 수만 알린다). 결과는 item 에 기억한다."""
    got = getattr(item, "_drawn_leaves", None)
    if got is None:
        try:
            got = _drawn_leaves(item, tol)
        except Exception as ex:
            got = (None, f"문짝 수를 그림에서 읽지 못함({type(ex).__name__})", None)
        try:
            item._drawn_leaves = got
        except Exception:
            pass
    return got


def _drawn_leaves(item, tol):
    sh, rg = getattr(item, "region_sheet", None), getattr(item, "region", None)
    if sh is None or rg is None or not item.width:
        return None, "일람표 그림이 없음", None
    marks, stray = leaf_marks(sh.segments, rg)
    n = len(marks)
    if stray:
        return None, f"열림 표시로 안 읽힌 긴 사선 {stray}개가 있음", n
    others = getattr(item, "_other_widths", ())
    total = sum(m[1] - m[0] for m in marks)
    if others and (not n or abs(total - item.width) > tol or any(not w or (abs(w - item.width) > tol and abs(total - w) <= tol) for w in others)):
        return None, "공통 그림에서 문짝 폭 합으로 부호를 가르지 못함", n
    if not n:
        if figure_leaves(item, tol)[0] == 1:
            return 1, "일람표 그림: 열림 표시 1개, 나눔선 없음(한 짝)", 1
        if figure_two_leaves(item, tol)[0] == 2:
            return 2, "일람표 그림: 나눔선 양쪽에 열림 표시 각 1개(두 짝)", 2
        return None, "일람표 그림에서 문짝 모양 열림 표시를 못 찾음", 0
    if max(m[3] for m in marks) - min(m[3] for m in marks) > 100:
        return None, "열림 표시의 바닥 높이가 서로 다름(다른 그림이 섞였을 수 있음)", n
    if n > 2:
        return None, f"열림 표시 {n}개(셋 이상은 확정하지 않음)", n
    marks.sort()
    if n == 2:
        left, right = marks
        if abs(left[2] - right[2]) > _LEAF_SNAP or abs(left[3] - right[3]) > _LEAF_SNAP:
            return None, "두 열림 표시의 위·아래 높이가 다름", n
        if not -_LEAF_SNAP <= right[0] - left[1] <= item.width / 4:
            return None, "열림 표시 두 개가 떨어져 있거나 겹침", n
    if marks[-1][1] - marks[0][0] > item.width + tol:
        return None, "열림 표시 전체 폭이 부호 폭보다 큼", n
    ws = "·".join(f"{m[1] - m[0]:.0f}" for m in sorted(marks))
    return n, f"일람표 그림: 문짝 모양 열림 표시 {n}개(폭 {ws}), 나머지는 열림 표시 없는 칸", n
