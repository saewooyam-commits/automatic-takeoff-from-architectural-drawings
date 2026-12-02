"""부호 태그 기준 범용 창호일람표 파서.

사무소마다 일람표 모양은 달라도 각 칸에는 '번호 위 / 종류 아래' 부호 태그가 하나씩 있다.
1) 태그를 찾고  2) 같은 줄의 표 칸에서 수량("7개소", "/ 14개소")과 사양 글자를 읽고
3) 입면도가 태그 위에 있는지 아래에 있는지(사무소별 배치)를 판정해 그 영역의 치수로 W×H를 정한다.
층별 수량표('계' 열)가 있는 일람표는 기존 schedule.parse_schedule_sheet 결과를 우선한다.
"""
import re
import statistics
from collections import Counter

from .schedule import ScheduleItem, normalize_code, _num, NUM_RE, MARGIN_MAX, MIN_SIZE, NUM1

TYPE_RE = re.compile(r"^[A-Z]{1,5}$")
NUMB_RE = re.compile(r"^%s(?:\s*[,/]\s*%s)*$" % (NUM1, NUM1))   # 묶음 표기 1,3 / 2/4 포함
STATED_ROW = True
EDGE_COVER = True
NARROW_CELL_H = 8
FAR_PITCH = 0
FAR_X = 1
RIGHT_EDGE = 0.85
HARDWARE_RE = re.compile(r"힌지|손잡이|부속|철물|도어록|도어락|클로저|스토퍼|경첩|잠금|정첩|핸들|렌치|실린더|고무|가스켓|몰딩|방충망")
QTY_RE = re.compile(r"(\d+)\s*(개소|EA|ea|SET|틀)(?![가-힣A-Za-z])|(?<![가-힣\w])(\d+)\s*개(?![가-힣A-Za-z])")
# '3EA X 4F = 12EA', '2개 × 3층 = 6개', '3EA X 4F' : 층당 개수 × 층수 (= 합계)
QTY_FORMULA_RE = re.compile(r"(?<![\d,.])(\d{1,3})\s*(EA|ea|개소|개)?\s*[xX×*]\s*(\d{1,2})\s*(F|f|층|개층)?\s*(?:=\s*(\d{1,4})\s*(?:EA|ea|개소|개)?)?")
DOOR_TYPES = re.compile(r"(D|ST|SH|S)$|D[A-Z]?$|^(ST|SH|FSH|OHD|ATD|AD)")
SINGLE_TEXT = True
SINGLE_RE = re.compile(r"^\s*([A-Z]{2,5})\s*-\s*(\d{1,3}[A-Za-z]?'?)\s*$")
SINGLE_PLAN_RE = re.compile(r"^\s*([A-Z]{1,5})\s*-?\s*(\d{1,3}[A-Za-z]?'?)\s*$")
SINGLE_IGNORE = {"THK", "TYPE", "NO", "REV", "DWG", "STS", "SUS", "SST", "STL", "PVC", "ALC", "RC", "SRC", "KS", "ISO", "FL", "EL", "GL", "SL"}
SINGLE_TYPES = set()          # 이번 실행에서 일람표가 한 덩어리 글자 부호로 읽힌 종류 (pipeline 이 시작할 때 비운다)
IGNORE_TYPES = {"FL", "SL", "CL", "GL", "EL", "UP", "DN", "N", "S", "E", "W", "A", "B", "C", "X", "Y",
                "F", "H", "L", "R", "EV", "PS", "DA", "TV", "MDF", "NONE"}


STACKED = {}      # (파일, 도면명) → 같은 자리에 겹쳐 그려져 하나로 센 부호 글자 수

# v28 (2026-11-26, N현장 일람표 오독 고침)
P1_FIG = True      # 그림 밑(옆) 부호 양식: 머리 부호 칸이 아니라 그림 밑 부호가 가리키는 그림에서 크기를 읽는다
P2_WALL = True     # 이어진 가로 치수 합의 가운데 조각 아래 창틀 가로선이 없으면(벽) 합을 폭으로 확정하지 않는다
P3_HWROW = True    # 표 왼쪽에 '부속 철물' 행 이름이 있으면 그 행·그 부호 칸 글만 철물(힌지) 판정용으로 따로 둔다
P4_PAIR = True     # 한 줄의 'N개소 (n/TYPE)' 여럿은 쌍으로 읽어 이 부호와 정확히 맞는 쌍만 쓴다
# v32: 행 이름 양식 넓힘(공백을 지운 뒤 전체 일치). N현장·L현장 '부속 철물', E현장·K현장·L현장중앙 '철 물', R현장'기타 부속철물'.
# O현장 '부 속' 은 넣지 않는다: O현장 일람표는 부호(1/FSD)가 '부 속' 행 왼쪽 작은 칸에 같이 있어 _hw_row 가 다음 줄 칸(남의 철물 글)을 읽는다(ASD-1 ← SD-3 글).
HWROW_RE = re.compile(r"^(부속철물|철물|기타부속철물)$")
# v33 (2026-11-28, N현장 일람표-3, 검토자 검토 A·B·C)
REF_IN_FIG = True  # 그림 칸 속 참조 부호(AW-9 칸 속 방풍실 평면의 '3/SSD')를 일람표 줄에서 뺀다. 칸의 주인(머리 부호·개소 행)이 따로 있다는 근거가 있을 때만
QTY_ROW_FILL = True  # 개수를 못 읽은 부호: '위치및 개소' 행 한 칸에서 머리 부호 하나와 남은 'N개소' 글 하나가 서로 하나씩 대응할 때만 채운다
SIMPLE_QTY_RE = re.compile(r"^\s*[*※]?\s*(\d{1,3})\s*개소\s*$")
PAIR_RE = re.compile(r"(\d{1,4})\s*개소\s*\(\s*([0-9A-Za-z]{1,4}(?:\s*-\s*[0-9A-Za-z]{1,4})?)\s*/\s*([A-Z]{1,5})\s*\)")
# v35 (2026-11-30, 검토자 검토 '칸나누기_층별표')
HW_SPLIT = True        # '부속 철물' 칸 사이 세로 괘선이 없는 나란한 부호: 위 두 행의 사양 열 정렬이 확인될 때만 칸을 나눠 읽는다 (끄면 v34)
HEAD_QTY_TABLE = True  # 부호 머리 칸 옆 층별 수량표(B1F…TOTAL)를 비교 전용 값(it.head_qty)으로 읽는다. 수량 결정에는 쓰지 않는다 (끄면 v34)


def _h_rules(lines, y_lo, y_hi, xa, xb, minlen):
    """y_lo < y < y_hi 에서 [xa, xb] 를 한 줄로 덮고 길이가 minlen 이상인 가로 괘선(같은 높이 조각은 이어 붙임)의 y 목록."""
    groups = {}
    for y, a, b in lines.h:
        if y_lo < y < y_hi:
            groups.setdefault(round(y / (lines.tol * 2)), []).append((a, b, y))
    out = []
    for lst in groups.values():
        lst.sort()
        ca, cb = None, None
        for a, b, _ in lst + [(float("inf"), float("inf"), 0)]:
            if cb is None or a > cb + lines.tol * 2:
                if cb is not None and ca <= xa + lines.tol and cb >= xb - lines.tol and cb - ca >= minlen:
                    out.append(sum(y for _, _, y in lst) / len(lst))
                    break
                ca, cb = a, b
            else:
                cb = max(cb, b)
    return sorted(out)


def _v_rules(lines, y0, y1, xlo, xhi, cover=0.9):
    """xlo < x < xhi 에서 [y0, y1] 을 cover 이상 덮는 세로 괘선의 x 목록 (같은 x 조각은 합쳐 셈)."""
    cols = {}
    for x, a, b in lines.v:
        if xlo < x < xhi and b > y0 and a < y1:
            cols.setdefault(round(x / (lines.tol * 2)), []).append((max(a, y0), min(b, y1), x))
    out = []
    L = max(y1 - y0, 1e-9)
    for lst in cols.values():
        lst.sort()
        cov, ca, cb = 0.0, None, None
        for a, b, _ in lst:
            if cb is None or a > cb:
                if cb is not None:
                    cov += cb - ca
                ca, cb = a, b
            else:
                cb = max(cb, b)
        if cb is not None:
            cov += cb - ca
        if cov >= cover * L:
            out.append(sum(x for _, _, x in lst) / len(lst))
    return sorted(out)


def _figure_tags(tags, lines, h):
    """P1: '그림 밑 부호' 양식 찾기. 같은 부호 글자가 같은 표 칸(사이에 세로 괘선 없음)에 두 번 있고,
    위의 것(머리 부호)은 부호 행에, 아래 것(그림 부호)은 그 밑 그림 영역(dy ≥ 5h)에 있으며, 둘 사이에 '부호 / 형태 및 치수'
    경계 가로 괘선이 꼭 하나 있을 때만. 반환: {id(머리 태그): [(그림 태그, 경계 y)]}, {id(그림 태그)}"""
    by = {}
    for tg in tags:
        by.setdefault(tg[0], []).append(tg)
    fig_of, fig_ids = {}, set()
    for code, lst in by.items():
        if len(lst) < 2:
            continue
        lst = sorted(lst, key=lambda t: t[3].cy)
        head = lst[0]
        hb = max(head[3].y1, head[4].y1)
        for fg in lst[1:]:
            ft = min(fg[3].y0, fg[4].y0)
            if fg[3].cy - head[3].cy < h * 5:
                continue
            xa, xb = sorted((head[3].cx, fg[3].cx))
            rules = _h_rules(lines, hb, ft, xa, xb, h * 20)
            if len(rules) != 1 or rules[0] - hb > h * 4:
                continue              # 경계 괘선이 없거나(그림 안의 평면 표기: N현장 일람표-3 SSD-3) 여럿이면(다른 행) 아니다
            if _v_rules(lines, head[3].cy, rules[0] + h * 2, xa + lines.tol, xb - lines.tol):
                continue              # 사이에 표의 세로 괘선이 있으면 다른 칸이다
            fig_of.setdefault(id(head), []).append((fg, rules[0]))
            fig_ids.add(id(fg))
    return fig_of, fig_ids


def _fig_box(lines, dims, fg, y_lim, h):
    """P1: 그림 부호 fg 가 가리키는 그림 틀과 그 치수. 부호가 그림 아래면 가로 범위가 겹치는 바로 위 틀,
    그림 오른쪽이면 세로 범위가 겹치는 바로 왼쪽 틀. 반환 dict(kind, box, W, H, why). 틀을 하나로 못 정하면 box=None."""
    tol = lines.tol
    tx0, tx1 = min(fg[3].x0, fg[4].x0), max(fg[3].x1, fg[4].x1)
    ty0, ty1 = min(fg[3].y0, fg[4].y0), max(fg[3].y1, fg[4].y1)

    def merged(items):
        items = sorted(items)
        out, ca, cb = [], None, None
        for a, b in items:
            if cb is None or a > cb + tol * 2:
                if cb is not None:
                    out.append((ca, cb))
                ca, cb = a, b
            else:
                cb = max(cb, b)
        if cb is not None:
            out.append((ca, cb))
        return out

    found = []
    # (가) 그림 아래 부호: 경계 괘선 아래 ~ 부호 위 4h 안의 가로선 중 부호 가로 범위와 겹치는 가장 가까운 것 = 틀 아랫변
    hb = [(y, a, b) for y, a, b in lines.h if y_lim + tol * 2 < y < ty0 and ty0 - y <= h * 4 and b > tx0 and a < tx1 and b - a >= h * 2]
    if hb:
        yb = max(y for y, _, _ in hb)
        iv = [iv for iv in merged([(a, b) for y, a, b in lines.h if abs(y - yb) <= tol * 2]) if iv[1] > tx0 and iv[0] < tx1]
        if len(iv) != 1:
            found.append(("below", None, f"그림 아랫변 후보 {len(iv)}개"))
        else:
            X0, X1 = iv[0]
            tops = []
            for xe in (X0, X1):
                vs = [(a, b) for x, a, b in lines.v if abs(x - xe) <= tol * 2 and abs(b - yb) <= tol * 2]
                if not vs:
                    continue
                top = min(a for a, _ in vs)
                while True:                    # 끊어 그린 세로선을 위로 이어 간다
                    nx = [a for x, a, b in lines.v if abs(x - xe) <= tol * 2 and abs(b - top) <= tol * 2 and a < top - tol]
                    if not nx:
                        break
                    top = min(nx)
                tops.append(top)
            # 두 옆변의 위끝이 다르면(한쪽에 다른 선이 겹쳐 길게 이어짐) 가까운 쪽부터, 그 높이에 윗변(가로선)이 실제로 있는 것만
            tops = [t_ for t_ in sorted(set(tops), reverse=True) if lines.h_full(X0, X1, t_ - tol * 2, t_ + tol * 2, cover=0.8)]
            if tops:
                found.append(("below", (X0, tops[0], X1, yb), ""))
            else:
                found.append(("below", None, "그림 옆변을 못 찾음"))
    # (나) 그림 오른쪽 부호: 부호 왼쪽 8h 안의 세로선 중 부호 세로 범위와 겹치는 가장 가까운 것 = 틀 오른변
    vr = [(x, a, b) for x, a, b in lines.v if tx0 - h * 8 <= x < tx0 and b > ty0 and a < ty1 and b - a >= h]
    if vr:
        xr = max(x for x, _, _ in vr)
        iv = [iv for iv in merged([(a, b) for x, a, b in lines.v if abs(x - xr) <= tol * 2]) if iv[1] > ty0 and iv[0] < ty1]
        if len(iv) != 1:
            found.append(("right", None, f"그림 오른변 후보 {len(iv)}개"))
        else:
            Y0, Y1 = iv[0]
            lefts = []
            for ye in (Y0, Y1):
                hs = [(a, b) for y, a, b in lines.h if abs(y - ye) <= tol * 2 and abs(b - xr) <= tol * 2]
                if not hs:
                    continue
                lf = min(a for a, _ in hs)
                while True:
                    nx = [a for y, a, b in lines.h if abs(y - ye) <= tol * 2 and abs(b - lf) <= tol * 2 and a < lf - tol]
                    if not nx:
                        break
                    lf = min(nx)
                lefts.append(lf)
            # 윗변·아랫변의 왼끝이 다르면(아랫변이 층 레벨선 '1FL+2100' 에 이어진 N현장 AW-2-3) 가까운 쪽부터, 그 자리에 왼변(세로선)이 실제로 있는 것만
            lefts = [l_ for l_ in sorted(set(lefts), reverse=True) if lines.v_coverage(l_ - tol * 2, l_ + tol * 2, Y0, Y1) >= 0.8]
            if lefts and Y0 > y_lim:
                found.append(("right", (lefts[0], Y0, xr, Y1), ""))
            else:
                found.append(("right", None, "그림 윗변·아랫변을 못 찾음"))
    if not found:
        return {"kind": None, "box": None, "why": "부호 바로 위·왼쪽에 그림 틀이 없음"}
    if len(found) > 1:
        return {"kind": "/".join(k for k, _, _ in found), "box": None, "why": "부호 위와 왼쪽에 모두 그림 틀 후보가 있음"}
    kind, box, why = found[0]
    if box is None:
        return {"kind": kind, "box": None, "why": why}
    X0, Y0, X1, Y1 = box
    mw, mh = max(tol * 2, 0.01 * (X1 - X0)), max(tol * 2, 0.01 * (Y1 - Y0))
    ws = [d for d in dims if d["o"] == "h" and abs(d["span"][0] - X0) <= mw and abs(d["span"][1] - X1) <= mw]
    hs_ = [d for d in dims if d["o"] == "v" and abs(d["span"][0] - Y0) <= mh and abs(d["span"][1] - Y1) <= mh]
    big = lambda lst: int(round(_shown(max(lst, key=lambda d: d["val"])))) if lst else None
    return {"kind": kind, "box": box, "W": big(ws), "H": big(hs_), "why": ""}


def _wall_gap(rd, dw, lines, top, bottom):
    """P2: 폭 dw 가 이어진 가로 치수 합일 때, 그 사슬(조각 3개 이상)에서 가운데 조각 아래 창틀 가로선 덮임이 30% 미만이고
    양 끝 조각은 80% 이상이면 {pieces, cov} (벽·빈 구간을 사이에 둔 두 틀). 창틀 선 = 칸 [top,bottom] 안의 가로선 중 사슬 전체 길이의 1.1배 이하."""
    hs = sorted([d for d in rd if d["o"] == "h" and d["val"] >= 1], key=lambda d: d["ty"])
    rows, cur, last = [], [], None
    for d in hs:
        if last is not None and d["ty"] - last > CHAIN_LINE_TOL:
            rows.append(cur)
            cur = []
        cur.append(d)
        last = d["ty"]
    if cur:
        rows.append(cur)
    best = None
    for lst in rows:
        lst = sorted(lst, key=lambda d: d["span"][0])
        tol = max(max(d["val"] for d in lst) * 0.003, 3)
        ch, end = [], None
        for d in lst:
            if end is not None and -tol <= d["span"][0] - end <= CHAIN_GAP_MM:
                ch.append(d)
            else:
                ch = [d]
            end = d["span"][1]
            if len(ch) >= 3 and abs(sum(_chain_pieces(ch)) - dw) <= 3:
                best = list(ch)
    if not best:
        return None
    tot = best[-1]["span"][1] - best[0]["span"][0]

    def cov(a, b):
        iv = sorted((max(x0, a), min(x1, b)) for y, x0, x1 in lines.h if top <= y <= bottom and x1 > a and x0 < b and (x1 - x0) <= tot * 1.1)
        c, ca, cb = 0.0, None, None
        for p, q in iv:
            if cb is None or p > cb:
                if cb is not None:
                    c += cb - ca
                ca, cb = p, q
            else:
                cb = max(cb, q)
        if cb is not None:
            c += cb - ca
        return c / max(b - a, 1e-9)
    cs = [round(cov(d["span"][0], d["span"][1]), 2) for d in best]
    if cs[0] >= 0.8 and cs[-1] >= 0.8 and any(c < 0.3 for c in cs[1:-1]):
        return {"pieces": [int(round(v)) for v in _chain_pieces(best)], "cov": cs}
    return None


def _hw_row(lines, sheet, tg, labels, y_next, h):
    """P3: 부호 아래 첫 '부속 철물' 행(위아래 가로 괘선 사이)에서 그 부호 칸(세로 괘선 사이) 안의 글.
    반환 (글 또는 None, 상태). 글이 빈 문자열이면 행은 찾았고 칸이 비어 있는 것(철물 표기 없음)."""
    tt = tg[3]
    lab = [t for t in labels if tt.cy < t.cy < y_next]
    if not lab:
        return None, "못찾음"
    lb = min(lab, key=lambda t: t.cy)
    tol = lines.tol
    ys = [y for y, a, b in lines.h if a - tol <= tt.cx <= b + tol]          # 이 부호 칸 자리를 지나는 가로 괘선 (표 괘선이 칸마다 끊겨 그려져도 됨)
    up = [y for y in ys if lb.cy - h * 4 < y < lb.cy - tol]
    dn = [y for y in ys if lb.cy + tol < y < lb.cy + h * 4]
    if not up or not dn:
        return None, "못찾음"
    y0, y1 = max(up), min(dn)
    xs = lines.v_at((y0 + y1) / 2, lb.x1 - tol, float("inf"))
    left = [x for x in xs if x <= tt.cx]
    right = [x for x in xs if x >= tt.cx]
    if not left or not right:
        return None, "못찾음"
    xl, xr = max(left), min(right)
    got = sorted([t for t in sheet.texts if t.angle == 0 and t is not lb and xl < t.cx < xr and y0 < t.cy < y1], key=lambda t: (round(t.cy / h), t.cx))
    return " ".join(t.text.strip() for t in got), f"찾음 ('{lb.text.strip()}' 행, 칸 x {xl:.0f}~{xr:.0f})"


def _hw_band(lines, tt, labels, y_next, h):
    """_hw_row 와 같은 계산으로 부호 아래 첫 '부속 철물' 행의 (y0, y1, 행 이름 글자). 못 찾으면 None."""
    lab = [t for t in labels if tt.cy < t.cy < y_next]
    if not lab:
        return None
    lb = min(lab, key=lambda t: t.cy)
    tol = lines.tol
    ys = [y for y, a, b in lines.h if a - tol <= tt.cx <= b + tol]
    up = [y for y in ys if lb.cy - h * 4 < y < lb.cy - tol]
    dn = [y for y in ys if lb.cy + tol < y < lb.cy + h * 4]
    if not up or not dn:
        return None
    return max(up), min(dn), lb


def _hw_resolve(items, sheet, lines, labels, h):
    """v35 HW_SPLIT (검토자 검토 2026-11-30 A·B): '부속 철물' 행에서 같은 줄 부호 둘 이상이 세로 괘선 없는 한 칸으로 읽혔거나(G현장 반 장 오른쪽,
    R현장ASD-2A·ASD-3), 행 이름 칸과 부호 칸 사이 괘선이 없어 칸을 못 찾은 부호(G현장 반 장 왼쪽)의 칸을 다시 정한다.
    나누는 근거는 도면의 열 배치뿐이다: '부속 철물' 행 바로 위 두 행(프레임·문/유리 같은 속성 행)에서 부호마다 자기 열의 사양 글이 있고,
    그 글의 왼끝이 두 행에서 같은 x 이고, 부호 글자에서 그 열까지의 거리가 부호마다 같고(같은 배열의 반복), 철물 행의 글도 각 열의 왼끝에 정렬되고,
    열 사이(앞 열 글의 오른끝 ~ 다음 부호 글자 왼끝)에 세 행 어느 글도 걸치지 않을 때만(그 틈 안 어느 x 로 잘라도 글의 귀속이 같음).
    - 열 하나라도 위 두 행에 사양 글이 없으면(부호가 한 칸 안에 붙어 있는 양식: N현장 FSD-1/FSD-1-1) 진짜 공용 칸으로 보고 그대로 둔다.
    - 그 밖의 조건이 깨지면 나누지 않고 it.hw_split_note 에 '공용 또는 경계 미확정' 을 남긴다.
    - 행 이름 칸과 첫 부호 사이에 괘선이 없으면, 행 이름 쪽 글의 오른끝과 첫 부호 글자 왼끝 사이 틈을 바깥 경계로 쓴다(그 틈에 글이 없을 때만).
    모든 부호에 it.hw_cell = {box, label, split} 을 둔다(방충망 screen.code_cells 가 같은 칸을 쓰도록)."""
    tol = lines.tol
    INF = float("inf")
    tagboxes = [it.tag_box for it in items]

    def is_tagtext(t):
        return any(b[0] - tol <= t.x0 and t.x1 <= b[2] + tol and b[1] - tol <= t.y0 and t.y1 <= b[3] + tol for b in tagboxes)

    recs = []
    for it in items:
        tt, y_next = it._hw_ctx
        bd = _hw_band(lines, tt, labels, y_next, h)
        if bd is None:
            continue
        y0, y1, lb = bd
        xs_all = lines.v_at((y0 + y1) / 2, -INF, INF)
        L = max([x for x in xs_all if x <= tt.cx], default=None)
        R = min([x for x in xs_all if x >= tt.cx], default=None)
        if it.hw_row is not None:
            xs = lines.v_at((y0 + y1) / 2, lb.x1 - tol, INF)
            xl = max(x for x in xs if x <= tt.cx)
            xr = min(x for x in xs if x >= tt.cx)
            it.hw_cell = {"box": (xl, y0, xr, y1), "label": lb, "split": False}
        recs.append((it, tt, y0, y1, lb, L, R))
    # 같은 행 이름·같은 위아래 괘선·같은 바깥 세로 괘선·같은 부호 줄끼리 묶음
    groups = {}
    for r in recs:
        it, tt, y0, y1, lb, L, R = r
        if L is None or R is None:
            continue
        key = (id(lb), round(y0 / (tol * 2)), round(y1 / (tol * 2)), round(L / (tol * 2)), round(R / (tol * 2)))
        g = groups.setdefault(key, [])
        g.append(r)
    for key, g in groups.items():
        # 부호 줄(부호 글자 아래끝)로 다시 나눔
        rows_ = []
        for r in sorted(g, key=lambda r: r[0].tag_box[3]):
            for rw in rows_:
                if abs(rw[0] - r[0].tag_box[3]) <= h:
                    rw[1].append(r)
                    break
            else:
                rows_.append([r[0].tag_box[3], [r]])
        for _, G in rows_:
            G.sort(key=lambda r: r[0].tag_box[0])
            its = [r[0] for r in G]
            merged = len(G) >= 2
            missing = any(it.hw_row is None for it in its)
            if not (merged or missing):
                continue
            _, _, y0, y1, lb, L, R = G[0]
            res = _hw_columns(its, sheet, lines, lb, y0, y1, L, R, h, is_tagtext)
            if res is None:
                continue                      # 열 구조 없음: 진짜 공용 칸(또는 원래대로 못 찾음) — 그대로
            if isinstance(res, str):
                if merged:
                    nb = ", ".join(it.code for it in its)
                    for it in its:
                        it.hw_split_note = f"같은 줄 부호 {nb} 의 '부속 철물' 칸 사이에 세로 괘선이 없음: 공용 또는 경계 미확정({res}) — 확인"
                continue
            for it, (a, b, txt) in zip(its, res):
                it.hw_row = txt
                why = ("칸 사이 세로 괘선 없이 나란한 부호" if len(its) > 1 else "행 이름 칸과 부호 칸 사이 세로 괘선 없음")
                it.hw_row_status = f"찾음 ('{lb.text.strip()}' 행, 칸 x {a:.0f}~{b:.0f}; {why} — 위 두 행의 사양 열 정렬로 칸을 정함)"
                it.hw_cell = {"box": (a, y0, b, y1), "label": lb, "split": True}
                it.hw_split_note = (f"'부속 철물' 행에 {why}: 위 두 행의 사양 열 정렬로 이 부호 칸을 정해 읽음"
                                    + (f"(같은 줄 부호 {', '.join(o.code for o in its if o is not it)})" if len(its) > 1 else "")
                                    + " — 확인")


def _hw_columns(its, sheet, lines, lb, y0, y1, L, R, h, is_tagtext):
    """_hw_resolve 의 열 판정. 반환: None(열 구조 없음 → 손대지 않음) / str(구조는 있으나 조건이 깨짐: 이유) /
    [(칸 왼끝, 칸 오른끝, 글)] (부호 순서대로)."""
    tol = lines.tol
    xa = its[0].tag_box[0]
    ys = [y for y in _h_rules_all(lines, y0 - h * 12, y0 - tol, xa, R - tol * 3)]
    if len(ys) < 2:
        return None
    r1 = (ys[-1], y0)
    r2 = (ys[-2], ys[-1])
    if r1[1] - r1[0] > h * 5 or r2[1] - r2[0] > h * 5:
        return None                            # 바로 위가 속성 행이 아님(그림 칸)
    starts = [it.tag_box[0] for it in its]
    ends = starts[1:] + [R]

    def txts(ya, yb, xlo, xhi):
        return [t for t in sheet.texts if t.angle == 0 and (t.text or "").strip() and t is not lb and not is_tagtext(t)
                and xlo - tol <= t.cx <= xhi + tol and ya < t.cy < yb]

    # 바깥 왼쪽: 실제 괘선 L 과 첫 부호 사이에 행 이름 칸이 들어 있으면(괘선 없음) 그 칸 글의 오른끝 ~ 첫 부호 왼끝 틈
    if lb.x1 > L + tol:
        if lb.x1 >= xa - tol:
            return "행 이름 글이 첫 부호 자리까지 걸침"
        left_txt = [t for t in txts(r2[0], y1, L, xa) if t.cx < xa]
        lab_end = max([t.x1 for t in left_txt] + [lb.x1])
        if lab_end >= xa - tol:
            return "행 이름 칸 글과 첫 부호 사이에 틈이 없음"
        outer_left = (lab_end + xa) / 2.0
    else:
        outer_left = L
    col_a = []
    for i, it in enumerate(its):
        a_r = []
        for ya, yb in (r1, r2):
            T = [t for t in txts(ya, yb, starts[i] - h, ends[i]) if t.x0 >= starts[i] - h]
            if not T:
                return None                    # 이 부호 열에 사양 글이 없음 → 부호들이 한 칸 안에 붙은 양식으로 봄
            a_r.append(min(t.x0 for t in T))
        if abs(a_r[0] - a_r[1]) > h:
            return "위 두 행의 사양 글 왼끝이 맞지 않음"
        col_a.append(min(a_r))
    offs = [a - s for a, s in zip(col_a, starts)]
    if max(offs) - min(offs) > h * 1.5:
        return "부호에서 사양 열까지의 거리가 부호마다 다름"
    out = []
    cuts = []
    for i in range(len(its)):
        lo = outer_left if i == 0 else cuts[-1]
        allT = [t for t in txts(r2[0], y1, starts[i] - h, ends[i]) if t.x0 >= starts[i] - h]
        if i + 1 < len(its):
            right_end = max([t.x1 for t in allT if t.x0 < ends[i] - h] + [its[i].tag_box[2]])
            nxtT = [t for t in txts(r2[0], y1, starts[i + 1] - h, ends[i + 1]) if t.x0 >= starts[i + 1] - h]
            next_start = min([t.x0 for t in nxtT] + [starts[i + 1]])
            if right_end >= next_start - tol:
                return "앞 열의 글이 다음 열 자리까지 걸침"
            cuts.append((right_end + next_start) / 2.0)
            hi = cuts[-1]
        else:
            hi = R
        band = sorted([t for t in sheet.texts if t.angle == 0 and (t.text or "").strip() and t is not lb and lo < t.cx < hi and y0 < t.cy < y1],
                      key=lambda t: (round(t.cy / h), t.cx))
        if any(t.x0 < lo - tol or t.x1 > hi + tol for t in band):
            return "철물 행 글이 열 경계를 가로지름"
        if not band:
            return "나눈 칸 하나가 비어 있음"
        if abs(min(t.x0 for t in band) - col_a[i]) > h:
            return "철물 행 글이 사양 열 왼끝에 정렬되지 않음"
        out.append((lo, hi, " ".join(t.text.strip() for t in band)))
    return out


HEAD_FLOOR_RE = re.compile(r"^(?:B(\d{1,2})F?|지하(\d{1,2})층?|(\d{1,2})F|지상(\d{1,2})층?|(\d{1,2})층|(RF|PH)|(옥탑)층?|(지붕)층?)$", re.I)
HEAD_TOTAL_RE = re.compile(r"^(?:TOTAL|계|합계|소계)$", re.I)
HEAD_VAL_RE = re.compile(r"^(?:(\d{1,4})|([-–—－]))$")


def head_floor_key(s):
    """층 이름 글 → 평면도 집계의 층 키(B1, 1F, RF, PH). 층 표기가 아니면 None."""
    m = HEAD_FLOOR_RE.match(re.sub(r"\s", "", s or ""))
    if not m:
        return None
    if m.group(1) or m.group(2):
        return f"B{int(m.group(1) or m.group(2))}"
    if m.group(3) or m.group(4) or m.group(5):
        return f"{int(m.group(3) or m.group(4) or m.group(5))}F"
    if m.group(6):
        return m.group(6).upper()
    if m.group(7):
        return "PH"
    return "RF"


# v36 (2026-12-01, L현장 AW-23, 검토자 검토 '검토_2026-12-01_AW23_층레벨선')
LEVEL_LINE_EXT = True  # 그림 칸 안의 층 레벨 선(지붕/4층 F.L/3층 F.L…)에서 잘린 칸을 그 부호 칸만 늘린다. 공통 괘선 목록은 그대로 (끄면 v35)
# 칸 안 층 레벨 글: 글 전체가 레벨 표기일 때만(공백 지움). '지붕'·'옥탑'은 단독도. 전역 LEVEL_RE(눕힌 그림 판정)는 넓히지 않는다
LEVEL_LABEL_RE = re.compile(r"(?:(?:(?:B|지하)\d{1,2}층?|\d{1,2}층|옥탑층?|지붕층?|PH|RF)/?[SFG]\.?L\.?|지붕층?|옥탑층?)", re.I)


def _level_label(sheet, y, l, r, h):
    """가로선 y 바로 위(글자 높이 1.5배 안)에 붙은 층 레벨 글(칸 x 범위 안). 없으면 None. 반환: 정규화한 레벨 이름."""
    for t in sheet.texts:
        if t.angle != 0 or not (l < t.cx < r) or not (y - h * 1.5 <= t.cy < y):
            continue
        s = re.sub(r"\s", "", t.text or "")
        if LEVEL_LABEL_RE.fullmatch(s):
            return re.sub(r"/?[SFG]\.?L\.?$", "", s.upper())
    return None


def _level_triangle(sheet, y, l, r, tol, h):
    """가로선 y 위에 꼭짓점이 닿는 레벨 삼각형(▽: 두 사선이 선 위 한 점에서 만나고 다른 끝은 선 위쪽)의 x. 없으면 None."""
    apex = {}
    for x0, y0, x1, y1 in sheet.segments:
        if abs(x0 - x1) <= tol or abs(y0 - y1) <= tol:
            continue
        for (ax, ay), (bx, by) in (((x0, y0), (x1, y1)), ((x1, y1), (x0, y0))):
            if abs(ay - y) <= tol * 2 and l < ax < r and y - h * 2 <= by < y - tol and abs(bx - ax) <= h * 2:
                apex.setdefault(round(ax / (tol * 2)), []).append(bx - ax)
    for k, ds_ in apex.items():
        if any(d < 0 for d in ds_) and any(d > 0 for d in ds_):
            return k * tol * 2
    return None


def _level_ext(c, tg, tags, sheet, lines, h, y_max, near):
    """v36 LEVEL_LINE_EXT: 아래쪽(below) 그림 칸 c 의 끝 괘선이 층 레벨 선이면 칸을 레벨 선 사슬의 끝까지 늘린다.
    조건(모두 도면 근거):
      - 칸 끝 선부터 칸 폭 전체를 가로지르는 가로선(괘선과 같은 조건)이 끊김 없이 2개 이상 이어지고, 각 선 바로 위에 서로 다른 층 레벨 글이 있다
      - 늘려서 지우는 경계선(사슬의 마지막 선을 뺀 것) 중 하나 이상, 그리고 사슬 중간 선은 모두 칸 안쪽의 세로선(창틀)이 가로질러 이어진다
      - 사슬 마지막 선(새 칸 끝)은 그 아래로 창틀 세로선·세로 치수가 이어지지 않는다
      - 늘린 구간 안에 다른 부호 글·층별 수량표 머리·긴 글(속성 행)이 없고, 새 칸 끝 가까이(먼 쪽 가장자리)에 다른 부호 글이 없다
    반환 (새 칸, 설명) 또는 (c, None)."""
    l, t0, r, b0 = c
    tol = lines.tol
    code = tg[0]
    hs = [y for y in lines.h_full(l, r, b0 - tol * 2, y_max, touch=True) if y >= b0 - tol * 2]
    if not hs or abs(hs[0] - b0) > tol * 2:
        return c, None
    chain, names = [], []
    for y in hs:
        nm = _level_label(sheet, y, l, r, h)
        if nm is None:
            break
        chain.append(y)
        names.append(nm)
    if len(chain) < 2 or len(set(names)) != len(names):
        return c, None
    nb = chain[-1]
    inner_v = [(x, a, b) for x, a, b in lines.v if l + tol * 3 < x < r - tol * 3]

    def crossed(y):
        return any(a < y - h and b > y + h for x, a, b in inner_v)
    if not all(crossed(y) for y in chain[1:-1]) or not any(crossed(y) for y in chain[:-1]):
        return c, None
    if crossed(nb):
        return c, None
    if any(d["o"] == "v" and l <= d.get("px", d["tx"]) <= r and d["span"][0] < nb - h and d["span"][1] > nb + h
           for d in (getattr(sheet, "dims", None) or [])):
        return c, None
    for o in tags:
        if o is tg or o[0] == code:
            continue
        for tx in (o[3], o[4]):
            if l - h <= tx.cx <= r + h and b0 - h < tx.cy <= nb + near:
                return c, None
    ext_t = [t for t in sheet.texts if l < t.cx < r and b0 < t.cy < nb]
    for t in ext_t:
        s = re.sub(r"\s", "", t.text or "")
        if HEAD_TOTAL_RE.match(s):
            return c, None
        if t.angle == 0 and head_floor_key(s) and LEVEL_LABEL_RE.fullmatch(s) is None \
                and sum(1 for u in ext_t if u.angle == 0 and abs(u.cy - t.cy) <= h * 0.6 and head_floor_key(u.text)) >= 3:
            return c, None
        if len(s) > 8 and not NUM_RE.match(t.text) and not LEVEL_LABEL_RE.fullmatch(s):
            return c, None
    tri = sum(1 for y in chain if _level_triangle(sheet, y, l, r, tol, h) is not None)
    note = (f"그림 칸 안의 층 레벨 선 {len(chain)}개({' / '.join(names)}, 레벨 삼각형 {tri}개)를 창틀 세로선이 가로질러 이어짐 → "
            f"칸 끝 괘선이 아니라 그림 속 선으로 보고 칸을 {nb - b0:,.0f} 늘림(마지막 레벨 선 아래로는 창틀·치수가 없음)")
    return (l, t0, r, nb), note


def _frame_span_ok(lines, rd, hgt):
    """v36: 레벨 선으로 늘린 칸의 높이 검사. 고른 높이 hgt 와 같은 세로 치수(또는 끝이 이어진 세로 치수 사슬)의 양 끝이
    창틀 양쪽 세로선(폭 치수 양 끝 띠)이 끊김 없이 이어지는 구간의 위·아래 끝과 맞으면 True.
    층 높이 사슬(지붕~2층 바닥 11,100 처럼 창틀 밖 바닥까지 잰 것)은 아래 끝이 창틀 끝과 맞지 않아 걸러진다."""
    hs = [d for d in rd if d["o"] == "h" and d["val"] >= MIN_SIZE]
    vs = [d for d in rd if d["o"] == "v" and d["val"] >= 1]
    if not hs or not vs or not hgt:
        return False
    wd = max(hs, key=lambda d: d["val"])
    wa, wb = wd["span"]
    tol = lines.tol
    e = max(tol * 6, 0.06 * (wb - wa))
    tolv = max(30, hgt * 0.002)
    spans = [d["span"] for d in vs if abs(d["val"] - hgt) <= tolv]
    for sm in chain_sums(vs, members=True):
        if abs(sm[0] - hgt) <= tolv and sm[1]:
            spans.append((min(d["span"][0] for d in sm[1]), max(d["span"][1] for d in sm[1])))
    for a, b in spans:
        ok = True
        for xa, xb in ((wa - tol * 2, wa + e), (wb - e, wb + tol * 2)):
            segs = sorted((s0, s1) for x, s0, s1 in lines.v if xa <= x <= xb)
            lo = hi = None
            for s0, s1 in segs:                     # 치수 구간 가운데를 지나는 세로선과 이어진 덩어리
                if hi is None:
                    if s0 <= (a + b) / 2 <= s1:
                        lo, hi = s0, s1
                elif s0 <= hi + tol * 2:
                    hi = max(hi, s1)
            if lo is not None:                      # 위쪽으로도 이어 붙인다
                for s0, s1 in sorted(segs, key=lambda s: -s[1]):
                    if s1 >= lo - tol * 2 and s0 < lo:
                        lo = s0
            if lo is None or abs(lo - a) > tolv or abs(hi - b) > tolv:
                ok = False
                break
        if ok:
            return True
    return False


# v37 (2026-12-01, L현장 CAW-2, 검토자 검토 '검토_2026-12-01_CAW2_난간판정' 가절)
STEPPED_CW = True      # 일람표 칸 안 창틀이 높이가 다른 띠로 나뉘면(계단 모양 커튼월) 메모로 알린다. 크기 칸은 바꾸지 않는다
FRAME_THRU_LEVEL = True  # 칸 안 한 줄 창틀 세로선이 중간 층 레벨 선을 가로질러 이어지면 여러 층에 걸친 창(다층 판정 근거)
FOLD_RE = re.compile(r"^(?:90\s*°|90\s*도|절곡점)$")


def _dim_scale(rd):
    """도면 단위 → mm 비율(치수 값 / 측정 길이). 가로 치수 중 큰 것으로."""
    hs = [d for d in rd if d["o"] == "h" and d["val"] >= MIN_SIZE and d["span"][1] - d["span"][0] > 0]
    if not hs:
        return None
    d = max(hs, key=lambda d: d["val"])
    return d["val"] / (d["span"][1] - d["span"][0])


def _mullions(lines, l, t, r, b, sc):
    """칸 x 범위 (l, r) 안(괘선 가까이 제외)에서 y 범위 (t, b) 와 겹치는 '창틀 세로선'.
    창틀 세로선 = 같은 위·아래 끝(±70mm)을 가진 다른 세로선이 창틀 두께 거리(160mm) 안에 나란히 있는 선.
    한 줄로 그은 치수 보조선·지시선·괘선은 짝이 없어 빠진다. 반환 [(x, a, b)] (a < b, 칸 밖으로 나간 끝은 자르지 않음)."""
    tol = lines.tol
    near, same = 160 / sc, 70 / sc
    vs = [(x, a, b_) for x, a, b_ in lines.v if l + tol * 3 < x < r - tol * 3 and b_ > t and a < b and (b_ - a) * sc >= 300]
    vs.sort()
    out = []
    for i, (x, a, b_) in enumerate(vs):
        for j in range(max(0, i - 8), min(len(vs), i + 9)):
            if j == i:
                continue
            x2, a2, b2 = vs[j]
            if 0 < abs(x2 - x) <= near and abs(a2 - a) <= same and abs(b2 - b_) <= same:
                out.append((x, a, b_))
                break
    return out


def _top_pieces(rd, w):
    """폭(w)을 이루는 맨 위 가로 치수 조각(서로 겹치지 않는 큰 치수부터). 조각 합이 w 와 같을 때만, 2개 이상일 때만. 반환 [(a, b, val)] x 순."""
    hs = sorted([d for d in rd if d["o"] == "h" and d["val"] >= MIN_SIZE], key=lambda d: -d["val"])
    pcs = []
    for d in hs:
        a, b = d["span"]
        if any(min(b, pb) - max(a, pa) > 0.05 * min(b - a, pb - pa) for pa, pb, _ in pcs):
            continue
        pcs.append((a, b, d["val"]))
    pcs.sort()
    if len(pcs) < 2 or not w or abs(sum(v for _, _, v in pcs) - w) > max(5, w * 0.003):
        return None
    for (a0, b0, _), (a1, b1, _) in zip(pcs, pcs[1:]):
        if abs(a1 - b0) > max(CHAIN_GAP_MM, 0.01 * (b1 - a0)):
            return None
    return pcs


def _stepped_bands(lines, rd, w, region, h):
    """v37 STEPPED_CW: 폭 치수 조각마다 그 안쪽 창틀 세로선의 위·아래 끝(띠). 반환 dict 또는 None.
    bands: [(폭, 높이 또는 None, 칸 밖으로 이어짐)], stepped: 확인된 띠끼리 높이(위·아래 끝)가 다름, cut: 칸 밖으로 이어지는 띠가 있음."""
    if lines is None or not rd or not w:
        return None
    sc = _dim_scale(rd)
    pcs = _top_pieces(rd, w)
    if not sc or not pcs:
        return None
    l, t, r, b = region
    mul = _mullions(lines, l, t, r, b, sc)
    tol = lines.tol
    bands = []
    for pa, pb, val in pcs:
        inside = [(x, a, b_) for x, a, b_ in mul if pa + tol * 3 < x < pb - tol * 3]
        if len({round(x / (tol * 4)) for x, _, _ in inside}) < 2:
            bands.append((int(round(val)), None, None, False))
            continue
        lo, hi = min(a for _, a, _ in inside), max(b_ for _, _, b_ in inside)
        cut = lo < t - tol * 2 or hi > b + tol * 2
        bands.append((int(round(val)), lo, hi, cut))
    known = [x for x in bands if x[1] is not None and not x[3]]
    tolh = 300 / sc
    stepped = len(known) >= 2 and any(abs(p[1] - q[1]) > tolh or abs(p[2] - q[2]) > tolh for p in known for q in known)
    cut = any(x[3] for x in bands)
    if not stepped and not (cut and any(x[1] is None for x in bands)):
        return None
    out = {"stepped": stepped, "cut": cut, "bands": []}
    for val, lo, hi, c in bands:
        hh = None if (lo is None or c) else int(round((hi - lo) * sc / 10.0)) * 10
        out["bands"].append((val, hh, c))
    if stepped and not cut and all(x[1] is not None for x in bands):
        lo = min(x[1] for x in bands)
        hi = max(x[2] for x in bands)
        out["total_h"] = int(round((hi - lo) * sc / 10.0)) * 10
        out["area"] = sum(v * hh for v, hh, _ in out["bands"]) / 1e6
    return out


def _level_lines(sheet, lines, l, t, r, b, h):
    """칸 안의 층 레벨 선: 바로 위에 층 레벨 글(_level_label)이 붙은 가로선. 반환 [(y, 이름, x0, x1)] y 순(위에서 아래)."""
    out = {}
    for y, a, b_ in lines.h:
        if not (t < y <= b + lines.tol * 2) or b_ <= l or a >= r or (b_ - a) < (r - l) * 0.2:
            continue
        nm = _level_label(sheet, y, l, r, h)
        if nm is None:
            continue
        k = round(y / (lines.tol * 4))
        if k not in out or (out[k][3] - out[k][2]) < (b_ - a):
            out[k] = (y, nm, a, b_)
    lv = sorted(out.values())
    seen, res = set(), []
    for y, nm, a, b_ in lv:
        if nm in seen:
            continue
        seen.add(nm)
        res.append((y, nm, a, b_))
    return res


def _frame_through_level(sheet, lines, rd, region, h):
    """v37 FRAME_THRU_LEVEL: 칸 안 층 레벨 글이 2개 이상이고, 한 줄 창틀 세로선이 중간 층 레벨 선(맨 위·맨 아래 레벨 선이 아닌 것)을
    위·아래로 (층 높이의 15% 이상씩) 가로질러 이어지면 근거 글을 돌려준다. 아니면 None."""
    if lines is None or not rd:
        return None
    sc = _dim_scale(rd)
    if not sc:
        return None
    l, t, r, b = region
    lv = _level_lines(sheet, lines, l, t, r, b, h)
    if len(lv) < 3:          # 중간 레벨 선이 있으려면 레벨 선이 셋 이상
        return None
    mul = _mullions(lines, l, t, r, b, sc)
    hits = []
    for i in range(1, len(lv) - 1):
        y, nm, a, b_ = lv[i]
        m = 0.15 * min(y - lv[i - 1][0], lv[i + 1][0] - y)
        xs = [x for x, s0, s1 in mul if a - lines.tol <= x <= b_ + lines.tol and s0 < y - m and s1 > y + m]
        if xs:
            hits.append((nm, len(xs), min(xs), max(xs)))
    if not hits:
        return None
    return (f"일람표 칸 안 층 레벨 글 {len(lv)}개({' / '.join(n for _, n, _, _ in lv)})이고 한 줄 창틀 세로선이 중간 층 레벨 선 "
            + ", ".join(f"{nm}({n}줄)" for nm, n, _, _ in hits) + "을 끊김 없이 가로질러 이어짐 → 여러 층에 걸친 창")


def _head_qty_table(it, sheet, lines, h, row_tags):
    """v35 HEAD_QTY_TABLE (검토자 검토 2026-11-30 C·D): 부호 머리 칸 오른쪽의 층별 수량표(L현장 'B1F 1F 2F 3F 4F RF TOTAL' + 아래 값 줄)를 읽는다.
    비교 전용: it.qty·qty_by_floor 에는 넣지 않는다. 결과는 it.head_qty(dict) 또는 it.head_qty_issue(이유 글, '표 판독 확인').
    조건: 같은 머리 행(부호 자리를 지나는 위아래 가로 괘선 사이)에서 부호 글자 오른쪽부터 [그 칸의 실제 오른쪽 세로 괘선(머리 행 아래로 이어지는 선), 같은 줄 다음 부호 왼끝] 중
    가까운 곳까지만 본다. 글 전체가 층 표기인 머리 글이 한 줄에 서로 다른 층 3개 이상, 그 줄 맨 끝에 독립된 TOTAL/계, 각 머리 열 아래에 값이 정확히 하나(숫자 또는 '-'),
    층 값의 합(-는 0) = TOTAL 일 때만 쓴다."""
    tol = lines.tol
    INF = float("inf")
    tb = it.tag_box
    cx = (tb[0] + tb[2]) / 2.0
    ys = [y for y, a, b in lines.h if a - tol <= cx <= b + tol]
    up = [y for y in ys if y <= tb[1] + tol]
    dn = [y for y in ys if y >= tb[3] - tol]
    if not up or not dn:
        return
    top, bot = max(up), min(dn)
    if bot - top > h * 8:
        return
    cell_r = min(lines.v_at(bot + h * 2, tb[2] + tol, INF) or [INF])
    nxt = [o.tag_box[0] for o in row_tags if o is not it and o.tag_box[0] > tb[2] and abs(o.tag_box[3] - tb[3]) <= h * 1.5]
    xr = min([cell_r] + nxt)
    if xr == INF:
        return
    T = [t for t in sheet.texts if t.angle == 0 and (t.text or "").strip() and tb[2] - tol < t.cx < xr and top < t.cy < bot]
    heads = [t for t in T if head_floor_key(t.text) or HEAD_TOTAL_RE.match(re.sub(r"\s", "", t.text))]
    fl_heads = [t for t in heads if head_floor_key(t.text)]
    if len({head_floor_key(t.text) for t in fl_heads}) < 3:
        return                                   # 층별 표가 아님(또는 없음)
    # 머리 글 한 줄
    cy0 = statistics.median([t.cy for t in fl_heads])
    line_ = sorted([t for t in heads if abs(t.cy - cy0) <= h * 0.6], key=lambda t: t.cx)
    tots = [t for t in line_ if HEAD_TOTAL_RE.match(re.sub(r"\s", "", t.text))]
    box = (min(t.x0 for t in line_), top, max(t.x1 for t in line_), bot)
    where = f"{sheet.title} (도곽 {sheet.index}) 머리 칸 x {box[0]:.0f}~{box[2]:.0f}"
    if len(tots) != 1 or line_[-1] is not tots[0]:
        it.head_qty_issue = f"층별 표 머리 줄 끝에 TOTAL/계가 하나가 아님 ({where})"
        return
    keys = [head_floor_key(t.text) for t in line_[:-1]]
    if None in keys or len(set(keys)) != len(keys):
        it.head_qty_issue = f"층별 표 머리 줄에 층 표기가 아닌 글 또는 같은 층이 두 번 ({where})"
        return
    vals, raw = [], {}
    for i, H in enumerate(line_):
        xs = lines.v_at((H.cy + bot) / 2.0, -INF, INF)
        cl = max([x for x in xs if x <= H.cx], default=None)
        cr = min([x for x in xs if x >= H.cx], default=None)
        if cl is None or cr is None:
            lo_ = (line_[i - 1].cx + H.cx) / 2.0 if i else H.x0 - h
            hi_ = (line_[i + 1].cx + H.cx) / 2.0 if i + 1 < len(line_) else H.x1 + h
            cl, cr = lo_, hi_
        V = [t for t in T if t not in heads and cl < t.cx < cr and H.cy + h * 0.3 < t.cy < bot]
        if len(V) != 1:
            it.head_qty_issue = f"층별 표 '{H.text.strip()}' 열 아래 값이 {len(V)}개 ({where})"
            return
        m = HEAD_VAL_RE.match(V[0].text.strip())
        if not m:
            it.head_qty_issue = f"층별 표 '{H.text.strip()}' 열 값 '{V[0].text.strip()}' 를 숫자로 못 읽음 ({where})"
            return
        raw[H.text.strip()] = V[0].text.strip()
        vals.append(int(m.group(1)) if m.group(1) else 0)
    if not re.fullmatch(r"\d{1,4}", raw[line_[-1].text.strip()]):
        it.head_qty_issue = f"층별 표 TOTAL 값이 숫자가 아님 ({where})"
        return
    if sum(vals[:-1]) != vals[-1]:
        it.head_qty_issue = f"층별 표의 층 값 합 {sum(vals[:-1])} ≠ TOTAL {vals[-1]} ({where})"
        return
    it.head_qty = {"total": vals[-1], "floors": dict(zip(keys, vals[:-1])), "raw": raw, "where": where, "box": box}


def _loc_row(it, sheet, lines, h, y_next):
    """v35: 층별 표를 읽은 부호의 '위치' 행 그 부호 칸 글(교차검증의 확인 위치용). 없으면 ''."""
    labs = [t for t in sheet.texts if t.angle == 0 and re.sub(r"\s", "", t.text or "") in ("위치", "위치및개소", "설치위치")
            and t.x1 <= it.tag_box[0] + lines.tol]
    if not labs:
        return ""
    from types import SimpleNamespace
    tb = it.tag_box
    tt = SimpleNamespace(cx=(tb[0] + tb[2]) / 2.0, cy=tb[3])
    txt, st = _hw_row(lines, sheet, (None, None, None, tt), labs, y_next, h)
    return (txt or "").strip()


def _h_rules_all(lines, y_lo, y_hi, xa, xb):
    """y_lo < y < y_hi 에서 [xa, xb] 를 한 줄로 덮는 가로 괘선(같은 높이 조각은 이어 붙임)의 y 목록 (오름차순, 모두)."""
    groups = {}
    for y, a, b in lines.h:
        if y_lo < y < y_hi:
            groups.setdefault(round(y / (lines.tol * 2)), []).append((a, b, y))
    out = []
    for lst in groups.values():
        lst.sort()
        ca = cb = None
        ok = False
        for a, b, _ in lst:
            if cb is None or a > cb + lines.tol * 2:
                if cb is not None and ca <= xa + lines.tol and cb >= xb - lines.tol:
                    ok = True
                ca, cb = a, b
            else:
                cb = max(cb, b)
        if cb is not None and ca <= xa + lines.tol and cb >= xb - lines.tol:
            ok = True
        if ok:
            out.append(sum(y for _, _, y in lst) / len(lst))
    return sorted(out)


def _tbox(tg):
    """태그(번호 위 / 종류 아래)의 글자 상자 (x0, y0, x1, y1). y 는 아래로 증가."""
    return (min(tg[3].x0, tg[4].x0), min(tg[3].y0, tg[4].y0), max(tg[3].x1, tg[4].x1), max(tg[3].y1, tg[4].y1))


def _related_code(a, b):
    """이미 뜻을 아는 부호 관계: 같은 종류이고 한쪽이 다른 쪽의 가지 번호(AW-2 / AW-2-1)거나 접미 글자만 다름(FSD-07 / FSD-07a)."""
    ta, na = a.split("-", 1) if "-" in a else (a, "")
    tb, nb = b.split("-", 1) if "-" in b else (b, "")
    if ta != tb:
        return False
    base = lambda n: re.sub(r"[A-Za-z']+$", "", n.split("-")[0]).lstrip("0")
    return base(na) == base(nb)


def _ref_tags_in_cells(tags, cells, rows, lines, sheet, h, protected):
    """v33 REF_IN_FIG: 그림 칸 속 참조 부호 찾기 (검토자 검토 A).
    칸 C 의 주인 T: C 가 T 의 그림 칸(T 바로 옆 3h 안에 붙음)이고, T 의 반대쪽 4h 안에 표 괘선(양 옆벽에 닿는 가로선)이 있으며,
    C 밖 바로 옆(8h 안, C 의 가로 범위)에 T 칸의 개수 글('N개소')이 있다. 같은 칸에 붙은 주인 후보가 둘 이상이면 판단하지 않는다.
    C 안에 통째로 들어 있는 다른 부호 o 는, 독립된 머리·개소의 근거가 하나도 없을 때만 뺀다:
      같은 줄(1.5h)에 C 밖의 부호가 있음 / o 바로 옆에 C 밖으로 나가는 자기 칸이 있음 / o 옆 3h 안에 개수 글 / 어디든 'N개소 (번호/종류)' 에 o 가 적힘 /
      o 가 T 와 같은 가로 자리(2h)에 있음(다음 줄 머리 부호일 수 있음) / 이미 뜻을 아는 관계(P1 그림 부호·접미 부호·가지 번호) / 묶음 태그의 칸.
    반환: (뺄 태그 id 집합, {id(주인 태그): [뺀 부호]})"""
    tol = lines.tol
    pair_codes = {normalize_code(m.group(3), re.sub(r"\s", "", m.group(2)))
                  for t in sheet.texts if t.angle == 0 for m in PAIR_RE.finditer(t.text)}
    qty_txt = [t for t in sheet.texts if t.angle == 0 and QTY_RE.search(t.text) and not HARDWARE_RE.search(t.text)]

    def adjacent(tb, c, dirn):
        return (-tol * 2 <= c[1] - tb[3] <= h * 3) if dirn == "below" else (-tol * 2 <= tb[1] - c[3] <= h * 3)

    def inside(tb, c):
        return c[0] + tol < tb[0] and tb[2] < c[2] - tol and c[1] + tol < tb[1] and tb[3] < c[3] - tol

    owners = {}                      # 칸(반올림 좌표) → [(T, C, dirn)]
    for T in tags:
        if re.search(r"[,/]", T[4].text):
            continue                 # 묶음 태그('20/21') 칸 안의 개별 그림 태그는 크기의 근거다
        tb = _tbox(T)
        for dirn in ("above", "below"):
            c = (cells.get(id(T), {}).get(dirn) or (None, 0))[0]
            if not c or not (c[0] - tol <= T[3].cx <= c[2] + tol) or not adjacent(tb, c, dirn):
                continue
            far = lines.h_full(c[0], c[2], tb[1] - h * 4, tb[1] + tol, touch=True) if dirn == "below" else \
                lines.h_full(c[0], c[2], tb[3] - tol, tb[3] + h * 4, touch=True)
            if not far:
                continue             # 머리 부호 줄을 막는 표 괘선이 없다: 표의 머리 칸인지 모른다
            if dirn == "below":
                q = [t for t in qty_txt if c[0] <= t.cx <= c[2] and c[3] < t.cy <= c[3] + h * 8]
            else:
                q = [t for t in qty_txt if c[0] <= t.cx <= c[2] and (c[1] - h * 8 <= t.cy < c[1] or tb[3] < t.cy <= tb[3] + h * 8)]
            if not q:
                continue             # 이 칸에 이어진 개수 글이 없다
            owners.setdefault(tuple(round(v / tol) for v in c), []).append((T, c, dirn))
    drop, info = set(), {}
    for key, lst in owners.items():
        if len({T[0] for T, _, _ in lst}) != 1:
            continue                 # 한 칸에 주인 후보가 여럿: 가리지 못함
        T, c, dirn = lst[0]
        for o in tags:
            if o is T or o[0] == T[0] or id(o) in protected or _related_code(o[0], T[0]):
                continue
            ob = _tbox(o)
            if not inside(ob, c):
                continue
            if any(m is not o and abs(m[3].cy - o[3].cy) <= h * 1.5 and not inside(_tbox(m), c) for m in tags):
                continue             # 같은 줄에 칸 밖 부호: 머리 부호 줄일 수 있다
            if abs(ob[0] - _tbox(T)[0]) <= h * 2:
                continue             # 주인과 같은 가로 자리: 행 괘선이 빠진 다음 줄 머리 부호일 수 있다
            own = False
            for d2 in ("above", "below"):
                c2 = (cells.get(id(o), {}).get(d2) or (None, 0))[0]
                if c2 and adjacent(ob, c2, d2) and not (c2[0] >= c[0] - tol and c2[2] <= c[2] + tol and c2[1] >= c[1] - tol and c2[3] <= c[3] + tol):
                    own = True       # 칸 밖으로 나가는 자기 그림 칸
            if own or o[0] in pair_codes:
                continue
            if any(ob[0] - h * 3 <= t.cx <= ob[2] + h * 3 and ob[1] - h * 3 <= t.cy <= ob[3] + h * 3 for t in qty_txt):
                continue             # 바로 옆에 개수 글: 자기 개소일 수 있다
            drop.add(id(o))
            info.setdefault(id(T), []).append(o[0])
    return drop, info


def _qty_row_fill(sheet, tags, items, lines, h, used_q):
    """v33 QTY_ROW_FILL (검토자 검토 B): 개수가 빈 부호만, 개소 글에서 출발해 채운다.
    'N개소' 글(단순 글, 아직 아무 부호도 쓰지 않음) q 가 표 왼쪽 행 이름에 '개소' 가 든 행(위·아래 가로 괘선 사이)에 있고,
    그 행에서 q 를 둘러싼 칸(세로 괘선 사이) 위의 가장 가까운 부호 줄(사이에 다른 개소 행 이름 없음)에 그 칸의 머리 부호가 꼭 하나이며,
    그 칸에 남은 개소 글이 q 하나뿐일 때만 서로 대응한다고 본다. 칸 오른쪽 괘선이 없으면 행 위·아래 괘선과 바로 아래 행 괘선이
    q 너머로 한 줄로 이어지고 오른쪽 끝이 같을 때(표의 오른쪽 끝)만 인정한다. 근거가 없거나 후보가 여럿이면 비워 둔다."""
    tol = lines.tol
    INF = float("inf")
    min_x0 = min(t[3].x0 for t in tags)
    labels = [t for t in sheet.texts if t.angle == 0 and t.x1 <= min_x0 + tol and "개소" in re.sub(r"\s", "", t.text) and not QTY_RE.search(t.text)]
    if not labels:
        return
    by_box = {}
    for it in items:
        if getattr(it, "tag_box", None):
            by_box.setdefault(tuple(it.tag_box), []).append(it)
    cand = [t for t in sheet.texts if t.angle == 0 and id(t) not in used_q and SIMPLE_QTY_RE.match(t.text)]

    def run_end(yy, x):
        """높이 yy 의 가로선 조각을 이어 붙였을 때 x 를 지나는 줄의 오른쪽 끝 (없으면 None)."""
        segs = sorted((a, b) for y, a, b in lines.h if abs(y - yy) <= tol * 2)
        ca = cb = None
        for a, b in segs + [(INF, INF)]:
            if cb is None or a > cb + tol * 2:
                if cb is not None and ca - tol <= x <= cb + tol:
                    return cb
                ca, cb = a, b
            else:
                cb = max(cb, b)
        return None

    props = []
    for q in cand:
        ys = [y for y, a, b in lines.h if a - tol <= q.cx <= b + tol]
        up = [y for y in ys if q.cy - h * 4 < y < q.cy - tol]
        dn = [y for y in ys if q.cy + tol < y < q.cy + h * 4]
        if not up or not dn:
            continue
        ry0, ry1 = max(up), min(dn)
        if not any(ry0 < lb.cy < ry1 for lb in labels):
            continue                  # '위치및 개소' 행이 아니다
        xs = lines.v_at((ry0 + ry1) / 2, -INF, INF)
        xl = max([x for x in xs if x < q.cx], default=None)
        xr = min([x for x in xs if x > q.cx], default=None)
        if xl is None:
            continue
        opened = xr is None
        if opened:
            nxt = [y for y in ys if y > ry1 + tol]
            ends = [run_end(yy, q.cx) for yy in (ry0, ry1, min(nxt) if nxt else None) if yy is not None]
            if len(ends) < 3 or any(e is None for e in ends) or max(ends) - min(ends) > tol * 4 or min(ends) < q.x1:
                continue
            xr = min(ends)
        above = [tg for tg in tags if tg[3].cy < ry0]
        if not above:
            continue
        hy = max(tg[3].cy for tg in above)
        if any(hy < lb.cy < ry0 for lb in labels):
            continue                  # 가장 가까운 부호 줄과 이 행 사이에 다른 개소 행: 같은 표 구역이 아니다
        heads = [tg for tg in above if abs(tg[3].cy - hy) <= h * 1.5 and xl < tg[3].cx < xr]
        if len(heads) != 1 or len({tg[0] for tg in heads}) != 1:
            continue
        H = heads[0]
        if re.search(r"[,/]", H[4].text):
            continue
        if any(u is not q and ry0 < u.cy < ry1 and xl < u.cx < xr and QTY_RE.search(u.text) for u in sheet.texts if u.angle == 0):
            continue                  # 그 칸에 개수 글이 하나가 아니다
        its = by_box.get((min(H[3].x0, H[4].x0), H[4].y0, max(H[3].x1, H[4].x1), H[3].y1), [])
        if len(its) != 1:
            continue
        it = its[0]
        if it.qty is not None or getattr(it, "qty_joint", None):
            continue
        props.append((it, q, opened))
    for it, q, opened in props:
        if sum(1 for o, _, _ in props if o is it) != 1 or sum(1 for _, u, _ in props if u is q) != 1:
            continue
        it.qty = float(SIMPLE_QTY_RE.match(q.text).group(1))
        used_q.add(id(q))
        it.notes.append(f"개수: '위치및 개소' 행의 한 칸에 머리 부호 {it.code} 하나와 남은 개소 글 '{q.text.strip()}' 하나만 있어 그 값을 씀"
                        + (" (칸 오른쪽 세로 괘선 없음: 행 괘선이 표 오른쪽 끝까지 이어짐, 확인)" if opened else ""))


def _unstack(texts):
    """같은 글자가 정확히 같은 자리에 두 번 그려진 것(복사가 겹친 것)은 하나로 본다. 자리가 글자 높이의 1/10 안에서 같을 때만."""
    seen, out = {}, []
    for t in texts:
        h = max(t.y1 - t.y0, 1e-9)
        q = max(h * 0.1, 1e-6)
        k = (t.text.strip(), round(t.x0 / q), round(t.y0 / q))
        near = [(k[0], k[1] + i, k[2] + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
        if any(n in seen for n in near):
            continue
        seen[k] = 1
        out.append(t)
    return out


def find_tags(sheet, types=None):
    """번호(위)+종류(아래) 태그 목록 [(code, type, number, type_text, number_text)]."""
    tags, used = [], set()
    texts0 = [t for t in sheet.texts if t.angle == 0]
    texts = _unstack(texts0)
    if types is not None and len(texts) < len(texts0):
        kept = {id(t) for t in texts}
        n = sum(1 for t in texts0 if id(t) not in kept and (NUMB_RE.match(t.text) or SINGLE_PLAN_RE.match(t.text)))
        if n:
            STACKED[(getattr(sheet, "file", ""), sheet.title)] = n
    nums = [t for t in texts if NUMB_RE.match(t.text)]
    for t in texts:
        if not TYPE_RE.match(t.text):
            continue
        if types is not None and t.text not in types:
            continue
        if types is None and t.text in IGNORE_TYPES:
            continue
        h = max(t.y1 - t.y0, 1e-9)
        best = None
        for u in nums:
            if id(u) in used:
                continue
            dx, dy = u.cx - t.cx, t.cy - u.cy      # u가 위에 있으면 dy>0
            # 번호는 종류 글자 바로 위(분수형 태그는 가운데 선 때문에 3배 높이까지 떨어짐)
            if abs(dx) <= h * 1.3 and h * 0.6 <= dy <= h * 3.4:
                d = abs(dx) + dy
                if best is None or d < best[0]:
                    best = (d, u)
        if best:
            used.add(id(best[1]))
            for num in re.split(r"\s*[,/]\s*", best[1].text):
                tags.append((normalize_code(t.text, num), t.text, num, t, best[1]))
    # 한 덩어리 글자 부호('FSD-01', 'AW-1'): 일람표(types 없음)에서는 붙임표가 있는 것만,
    # 평면도(types 있음)에서는 일람표가 한 덩어리 글자로 적힌 종류(SINGLE_TYPES)만 'FSD5'·'SSD08c' 처럼 붙임표 없이도 받는다.
    if SINGLE_TEXT:
        paired = {id(tg[3]) for tg in tags} | {id(tg[4]) for tg in tags}
        have = {tg[0] for tg in tags}
        for t in texts:
            if id(t) in paired:
                continue
            m = (SINGLE_PLAN_RE if types is not None else SINGLE_RE).match(t.text)
            if not m:
                continue
            typ, num = m.group(1), m.group(2)
            if types is not None:
                if typ not in types or typ not in SINGLE_TYPES:
                    continue
            elif typ in IGNORE_TYPES or typ in SINGLE_IGNORE:
                continue
            code = normalize_code(typ, num)
            if types is None and code in have:
                continue                      # 일람표: 같은 부호의 짝 태그가 이미 있으면 그쪽이 그림 태그
            tags.append((code, typ, num, t, t))
    return tags


def _vertical_chains(texts):
    ts = [t for t in texts if NUM_RE.match(t.text) and t.angle in (90, 270)]
    groups = []
    for t in sorted(ts, key=lambda t: t.cx):
        for g in groups:
            if abs(g[0] - t.cx) <= (t.x1 - t.x0) * 0.6:
                g[1].append(t)
                break
        else:
            groups.append([t.cx, [t]])
    return [sorted(g, key=lambda t: t.cy) for _, g in groups]


def _horizontal_chains(texts):
    ts = [t for t in texts if NUM_RE.match(t.text) and t.angle == 0]
    groups = []
    for t in sorted(ts, key=lambda t: t.cy):
        for g in groups:
            if abs(g[0] - t.cy) <= (t.y1 - t.y0) * 0.6:
                g[1].append(t)
                break
        else:
            groups.append([t.cy, [t]])
    return [sorted(g, key=lambda t: t.cx) for _, g in groups]


def _pick(chains, drop_bottom=False):
    """chains: 치수선별 글자 목록. 양옆 여유치수(≤30) 괄호 우선, 없으면 최대.
    drop_bottom: 창(窓)의 경우 맨 아래(바닥에 닿는) 치수는 창대높이로 보고 제외."""
    if not chains:
        return None, [], False
    lowest = max((t.cy for ch in chains for t in ch), default=None)
    bracketed, allv, dropped = [], [], False
    for ch in chains:
        vals = [_num(t.text) for t in ch]
        for i, (v, t) in enumerate(zip(vals, ch)):
            if v is None or v < MIN_SIZE:
                continue
            big = [x for x in vals if x and x >= MIN_SIZE]
            if drop_bottom and len(big) >= 2 and i == len(ch) - 1 and abs(t.cy - lowest) < (t.x1 - t.x0) * 0.6:
                dropped = True
                continue
            allv.append(v)
            left = vals[i - 1] if i > 0 else None
            right = vals[i + 1] if i + 1 < len(vals) else None
            if left is not None and right is not None and left <= MARGIN_MAX and right <= MARGIN_MAX:
                bracketed.append(v)
    if bracketed:
        return int(max(bracketed)), sorted(set(allv)), dropped
    if allv:
        return int(max(allv)), sorted(set(allv)), dropped
    return None, [], dropped


CHAIN_GAP_MM = 120
LEVEL_RE = re.compile(r"(?:\d{1,2}\s*층|옥탑|지붕|PH|RF|B\s*\d)\s*(?:층)?\s*/?\s*[SFG]\.?L\b", re.I)


CHAIN_LINE_TOL = 60       # 이 안에서 어긋난 치수선은 같은 줄로 본다 (나란한 두 치수선은 보통 수백 mm 떨어져 있다)


SHOWN_DIM = True     # v33 (검토자 C): 고른 치수의 길이는 도면에 보이는 숫자(dxf_source 'disp')로 더한다. 어느 치수를 고를지는 측정값으로 정한다


def _shown(d):
    """치수 d 의 길이로 쓸 값: 덮어쓰지 않은 치수가 도면에 보여 주는 숫자(측정 999.66 → '1000')가 확인되면 그 값, 아니면 측정값(또는 덮어쓴 글자)."""
    v = d.get("disp") if SHOWN_DIM else None
    return d["val"] if v is None else v


def _chain_pieces(mem):
    """치수 사슬(여러 조각을 더하는 것)에서 더할 조각 값들. 보이는 숫자로 더하는 것은 아래를 모두 만족할 때만, 아니면 측정값(덮어쓴 글자 포함) 그대로:
    - 모든 조각의 보이는 숫자를 읽었다 (읽은 것·못 읽은 것이 섞이면 측정값)
    - 측정값 합이 mm 정수가 아니다. 측정값 합이 정수면 그림이 정확히 그려진 것이고, 보이는 숫자 합의 차이는
      나눠 그린 조각의 반올림이 쌓인 것이다 (R현장2021 AW-12: 683.333×6 = 4,100 을 '683'×6 = 4,098 로 더하면 14,798)
    - 보이는 숫자 합과 측정값 합의 차이가 반올림 범위(조각 수 × 0.5mm) 안이다"""
    vals = [d["val"] for d in mem]
    if not SHOWN_DIM or len(mem) < 2 or any(d.get("disp") is None for d in mem):
        return [_shown(d) for d in mem] if len(mem) < 2 else vals
    tot = sum(vals)
    shown = [d["disp"] for d in mem]
    if abs(tot - round(tot)) < 0.01 or abs(sum(shown) - tot) > 0.5 * len(mem) + 1e-6:
        return vals
    return shown


def chain_sums(ds, members=False):
    """치수선별(가로치수는 ty, 세로치수는 치수선 x 가 같은 것끼리) 끝과 끝이 이어진 치수들의 합 목록 (예: 6,960+170+9,500).
    members=True 면 [(측정값 합, 그 사슬의 치수 목록)] (v33: 고른 사슬의 보이는 숫자 합을 내려고)."""
    if not ds:
        return []
    # 같은 치수선: 치수선 위치가 CHAIN_LINE_TOL(mm) 안에서 이어지는 것끼리 (손으로 이어 그리다 수십 mm 어긋난 줄도 한 줄.
    # 칸으로 나눠 묶으면 22mm 차이가 경계에 걸려 두 줄로 갈린다 — Q현장 CW-4 54,300 을 25,690 으로 읽었던 원인)
    rows = []
    for o in ("h", "v"):
        pos = sorted(((d["ty"] if o == "h" else d.get("px", d["tx"])), i) for i, d in enumerate(ds) if d["o"] == o)
        cur, last = [], None
        for p_, i in pos:
            if last is not None and p_ - last > CHAIN_LINE_TOL:
                rows.append(cur)
                cur = []
            cur.append(ds[i])
            last = p_
        if cur:
            rows.append(cur)
    out = []
    for lst in rows:
        lst = sorted(lst, key=lambda d: d["span"][0])
        tol = max(max(d["val"] for d in lst) * 0.003, 3)
        gap = max(tol, CHAIN_GAP_MM)          # 나란한 두 틀 사이 이음매(≤120mm)는 이어진 것으로 본다
        cur, end, best = 0.0, None, 0.0
        ch, best_ch = [], []
        for d in lst:
            if end is not None and -tol <= d["span"][0] - end <= gap:
                cur += d["val"]
                ch = ch + [d]
            else:
                cur = d["val"]
                ch = [d]
            end = d["span"][1]
            if cur > best:
                best, best_ch = cur, ch
        out.append((best, best_ch) if members else best)
    return out


def chain_total(hs):
    """이어진 치수 합의 최댓값."""
    s = chain_sums(hs)
    return max(s) if s else None


def _chain_or_max(ds, cur, tol):
    """단일 최대치수 cur 와 치수 사슬 합을 비교해 최종값 결정.
    후보 치수선: 최대치수와 '같은 쪽'(측정점 py/px 가 가까운 쪽)에 있는 치수선만.
    - 그 치수선들 가운데 끝이 이어진 치수들의 합이 cur 보다 크면 그 합 (총치수가 안 적힌 6,960+170+9,500, 소계만 적힌 5,100 위 900+2,550+2,550)
    - 반대쪽(창 아래 그리드 간격선 등)의 사슬 합은 보지 않는다 (H현장 CW-1: 위 총치수 26,400 vs 아래 그리드 합 26,500)"""
    if not ds:
        return cur, None
    dmax = max(ds, key=lambda d: d["val"])
    side = (lambda d: d.get("py", d["ty"])) if dmax["o"] == "h" else (lambda d: d.get("px", d["tx"]))
    near = max(dmax["val"] * 0.25, tol * 10)
    same = [d for d in ds if d["o"] == dmax["o"] and abs(side(d) - side(dmax)) <= near]
    sums = chain_sums(same, members=True)
    ch, mem = max(sums, key=lambda x: x[0]) if sums else (0, [])
    if ch > int(round(dmax["val"])) + tol:          # 고르기는 측정값으로 (v33: cur 가 보이는 숫자여도 판단은 v32 와 같게, cur = 반올림한 최대 측정값)
        shown = sum(_chain_pieces(mem))
        return int(round(shown)), shown
    return cur, None


def _abut(a, b, tol):
    return abs(a - b) <= tol


def development_width(dims, h):
    """모서리를 돌아가는 긴 진열창을 펼쳐 그린 그림(전개도)의 폭.
    한 칸에 그림이 여러 줄·여러 조각으로 나뉘어 있고, 줄마다 맨 위 치수선(조각별 총치수)이 있다:
      윗줄  2,400 | 4,600 |90°| 15,700        아랫줄(이어짐)  20,500
    → 줄마다 맨 위 치수선의 조각(서로 겹치지 않는 것)을 모두 더하고, 줄끼리도 더한다.
    치수가 적히지 않은 틈(기둥·벽을 X 로 지운 곳)은 더하지 않는다.
    반환: (폭, [줄별 조각 목록]) — 치수선이 없으면 None"""
    hs = [d for d in dims if d["o"] == "h" and d["val"] > 0]
    if not hs:
        return None
    lines_, cur, last = [], [], None
    for d in sorted(hs, key=lambda d: d["ty"]):
        if last is not None and d["ty"] - last > CHAIN_LINE_TOL:
            lines_.append(cur)
            cur = []
        cur.append(d)
        last = d["ty"]
    lines_.append(cur)
    rows, prev_y = [], None
    for ln in lines_:                       # 위에서 아래로: 바로 위 치수선과 가까우면(세부 치수 줄) 같은 그림 줄
        y = min(d["ty"] for d in ln)
        if prev_y is not None and y - prev_y <= h * 8:
            prev_y = y
            continue
        prev_y = y
        segs = []
        for d in sorted(ln, key=lambda d: (d["span"][0], -d["val"])):
            if segs and d["span"][0] < segs[-1]["span"][1] - 5:
                if d["val"] > segs[-1]["val"]:
                    segs[-1] = d
                continue
            segs.append(d)
        rows.append([round(v) for v in _chain_pieces(segs)])
    return sum(sum(r) for r in rows), rows


def _frame_extent(lines, x_lo, x_hi, y_lo, y_hi):
    """창틀 가로 틀선의 맨 아래·맨 위 y. 틀선 = 폭 [x_lo,x_hi] 의 90% 이상을 덮고, 폭 밖으로 5% 넘게 나가지 않는 가로선.
    (층 바닥선 FL 은 레벨 기호까지 길게 나가므로 빠진다.) 없으면 None"""
    W = x_hi - x_lo
    if W <= 0:
        return None
    m = max(W * 0.05, lines.tol * 4)
    pad = (y_hi - y_lo) * 0.02 + lines.tol * 4
    lv = {}
    out_of = set()
    for y, a, b in lines.h:
        if not (y_lo - pad <= y <= y_hi + pad) or b <= x_lo or a >= x_hi:
            continue
        key = round(y / (lines.tol * 2))
        if a < x_lo - m or b > x_hi + m:
            out_of.add(key)
            continue
        lv.setdefault(key, []).append((max(a, x_lo), min(b, x_hi), y))
    ys = []
    for key, lst in lv.items():
        if key in out_of or (key - 1) in out_of or (key + 1) in out_of:
            continue
        lst.sort()
        cov, ca, cb = 0.0, None, None
        for a, b, _ in lst:
            if cb is None or a > cb:
                if cb is not None:
                    cov += cb - ca
                ca, cb = a, b
            else:
                cb = max(cb, b)
        if cb is not None:
            cov += cb - ca
        if cov >= 0.9 * W:
            ys.append(sum(y for _, _, y in lst) / len(lst))
    if len(ys) < 2:
        return None
    return min(ys), max(ys)


def _end_gaps(lines, x_lo, x_hi, y0, y1):
    """x_lo~x_hi 띠 안의 세로선이 [y0,y1] 의 양 끝에서 얼마나 모자라는지 (아래쪽 틈, 위쪽 틈). 세로선이 없으면 구간 전체."""
    lo, hi = None, None
    for x, a, b in lines.v:
        if x_lo <= x <= x_hi and b > y0 and a < y1:
            lo = a if lo is None else min(lo, a)
            hi = b if hi is None else max(hi, b)
    if lo is None:
        return (y1 - y0, y1 - y0)
    return (max(lo - y0, 0), max(y1 - hi, 0))


def size_from_dims(dims, is_door, lines=None):
    """치수 객체(측정 구간 포함)로 W×H 결정.
    가로: 양끝이 30mm 이하 여유치수와 맞닿은 치수 우선, 없으면 최대.
    세로: 창은 바닥(FL, 가장 낮은 끝점)에 닿는 치수(창대·바닥~창상단)를 제외하고 최대."""
    hs = [d for d in dims if d["o"] == "h" and d["val"] >= 1]
    vs = [d for d in dims if d["o"] == "v" and d["val"] >= 1]
    w = h = None
    notes = []
    big = [d for d in hs if d["val"] >= MIN_SIZE]
    if big:
        tol = max(max(d["val"] for d in big) * 0.003, 2)
        small = [d for d in hs if d["val"] <= MARGIN_MAX]
        br = [d for d in big if any(_abut(s["span"][1], d["span"][0], tol) for s in small)
              and any(_abut(s["span"][0], d["span"][1], tol) for s in small)]
        w = int(round(_shown(max(br or big, key=lambda d: d["val"]))))
        if not br:
            w2, ch = _chain_or_max(hs, w, tol)
            if ch:
                notes.append(f"이어진 가로 치수 합 {ch:.0f} 사용 (최대 단일 치수 {w})")
            w = w2
    vb = [d for d in vs if d["val"] >= MIN_SIZE]
    if vb and lines is not None and big:
        # 창틀 세로선이 실제로 덮는 치수만 창 높이 후보 (창대·벽 구간 제외)
        wd = max(big, key=lambda d: d["val"])
        x_lo, x_hi = wd["span"][0] - lines.tol * 2, wd["span"][1] + lines.tol * 2
        # 창틀의 바깥 세로선은 폭 치수의 양 끝에 있다. 가운데를 지나는 지시선(주석 인출선)이 창 위 빈 구간을 덮어도 창틀로 치지 않도록
        # 양 끝 띠(폭의 6%)에서만 덮임을 본다. (K현장 PPW-9: 창 위 500 구간을 '배연창' 인출선이 덮어 1100+500 으로 읽던 것)
        e = max(lines.tol * 6, 0.06 * (x_hi - x_lo)) if EDGE_COVER else (x_hi - x_lo)
        cov = [(d, max(lines.v_coverage(x_lo, min(x_lo + e, x_hi), d["span"][0], d["span"][1]),
                       lines.v_coverage(max(x_hi - e, x_lo), x_hi, d["span"][0], d["span"][1]))) for d in vb]
        good = [d for d, c in cov if c >= 0.85]
        if good:
            h = int(round(_shown(max(good, key=lambda d: d["val"]))))
            if len(good) < len(vb) and max(d["val"] for d in vb) > h:
                notes.append("창틀 선이 없는 구간(창대·벽)의 치수는 제외하고 높이 산정")
            h2, ch = _chain_or_max(good, h, max(h * 0.003, 2))
            if ch:
                notes.append(f"이어진 세로 치수 합 {ch:.0f} 사용 (최대 단일 치수 {h})")
            h = h2
            # 창틀의 위·아래 끝(가로 틀선)에 꼭 맞는 치수가 따로 있으면 그것이 창 높이다.
            # 커튼월 그림에는 층 바닥선(FL)까지 잰 치수(층고 합)와 창틀만 잰 치수가 같이 있다: L현장 ACW-1 은 틀 6,925 / 층고 7,600
            # 폭이 이어진 치수 합일 때는 그 전체 구간이 창틀의 폭이다
            fx_lo = min(d["span"][0] for d in big) - lines.tol * 2
            fx_hi = max(d["span"][1] for d in big) + lines.tol * 2
            ext = _frame_extent(lines, fx_lo, fx_hi, min(d["span"][0] for d in vb), max(d["span"][1] for d in vb))
            fit = []
            fe = max(lines.tol * 6, 0.06 * (fx_hi - fx_lo))
            def _gaps(d):
                return min((_end_gaps(lines, a_, b_, d["span"][0], d["span"][1]) for a_, b_ in
                            ((fx_lo, fx_lo + fe), (fx_hi - fe, fx_hi))), key=lambda g: g[0] + g[1])
            if ext:
                # 가로 틀선의 위·아래 끝에 맞는 치수. 다만 문처럼 아래 틀선이 없는 그림에서는 틀선 범위가 창 일부일 뿐이므로(B현장 AW-5),
                # 지금 읽은 높이의 치수가 창틀 세로선 밖으로 실제로 나가 있을 때만 바꾼다
                cur_ = [d for d in vb if abs(d["val"] - h) <= max(30, h * 0.002)]
                def _gaps_any(d):      # 한쪽 끝 띠라도 세로 틀선이 모자라면 창틀 밖으로 나간 치수다
                    return max((_end_gaps(lines, a_, b_, d["span"][0], d["span"][1]) for a_, b_ in
                                ((fx_lo, fx_lo + fe), (fx_hi - fe, fx_hi))), key=lambda g: g[0] + g[1])
                over = (not cur_) or all(max(_gaps_any(d)) > max(30, d["val"] * 0.003) for d in cur_)
                fit = [d for d in vb if d["val"] >= 0.8 * h and over and max(_gaps(d)) <= max(30, d["val"] * 0.003)
                       and abs(d["span"][0] - ext[0]) <= max(30, d["val"] * 0.002) and abs(d["span"][1] - ext[1]) <= max(30, d["val"] * 0.002)]
            if not fit:
                # 틀선으로 못 가리면(맨 아래 틀선이 층 바닥선과 겹치는 등) 창틀 바깥 세로선이 치수 양 끝까지 닿는지로 가린다
                full = [d for d in vb if d["val"] >= 0.8 * h and max(_gaps(d)) <= max(30, d["val"] * 0.003)]
                top = max(full, key=lambda d: d["val"]) if full else None
                if top and h - top["val"] > max(30, h * 0.002) \
                        and not any(abs(d["val"] - h) <= max(30, h * 0.002) for d in full):
                    fit = [top]
                elif not full:
                    # 양 끝이 모두 맞는 치수가 없다: 창틀 선에 가장 가까운 치수를 쓰되 확인 표시 (L현장 ACW-5: 치수 11,085, 틀선은 10,725 구간)
                    cur = [d for d in vb if abs(d["val"] - h) <= max(30, h * 0.002)]
                    near = min((d for d in vb if d["val"] >= 0.8 * h), key=lambda d: sum(_gaps(d)), default=None)
                    if cur and near and sum(_gaps(near)) < sum(_gaps(cur[0])) - 30 and h - near["val"] > 30:
                        g = _gaps(near)
                        notes.append(f"창틀 선은 {near['val'] - sum(g):.0f} 구간만 덮는데 맞는 치수가 없음: 가장 가까운 치수 {near['val']:.0f} 를 씀 (틈 {g[0]:.0f}/{g[1]:.0f}) → 높이 확인")
                        h = int(round(_shown(near)))
            # 차이가 200 미만이면 바꾸지 않는다(H현장 CW-3: 32,100 과 32,000 — 사람이 읽은 값은 32,100)
            if fit and abs(fit[0]["val"] - h) >= 200:
                hv = int(round(_shown(fit[0])))
                notes = [n for n in notes if "이어진 세로 치수 합" not in n]
                notes.append(f"창틀 위·아래 끝에 맞는 치수 {hv} 를 높이로 씀 (층 바닥선까지 잰 {h} 는 창틀 밖 구간 포함)")
                h = hv
            return w, h, notes
    if vb:
        fl = max(d["span"][1] for d in vs)
        tol = max(max(d["val"] for d in vb) * 0.003, 2)
        cand = vb
        if not is_door:
            off = [d for d in vb if not _abut(d["span"][1], fl, tol)]
            if off and len(off) < len(vb):
                cand = off
                notes.append("바닥(FL)에 닿는 치수(창대/전체높이)는 제외하고 창 높이 산정")
        h = int(round(_shown(max(cand, key=lambda d: d["val"]))))
    return w, h, notes


def _rows(tags, tol):
    ys = sorted({round(t[3].cy / tol) for t in tags})
    return ys


TABLE_CODE_RE = re.compile(r"^\s*([A-Z]{2,4})\s*-?\s*(\d{1,2}[A-Z]?)\s*$")


def _table_rows(sheet, have, h):
    """표로 된 일람(부호 | TYPE | W X H | 개소 | 위치 — 그릴·셔터 목록에 흔함): 한 줄에 'AG1' 과 '800 X 700' 이 나란히 있으면 한 부호.
    개소는 머리글 '개소' 열 아래의 숫자."""
    out = []
    sizes = [(t, m) for t in sheet.texts if t.angle == 0
             for m in [re.fullmatch(r"\s*(\d{1,2},?\d{3}|\d{3})\s*[xX×]\s*(\d{1,2},?\d{3}|\d{3})\s*", t.text)] if m]
    # W 와 H 가 따로 칸에 적힌 표(부호 | 층 | 수량 | 명칭 | 위치 | … | 6,600 | 3,250 | …): 같은 줄에 크기 숫자가 꼭 둘이면 앞이 W, 뒤가 H
    NUMSZ = re.compile(r"\s*(\d{1,2},\d{3}|\d{3,5})\s*")
    for t in sheet.texts:
        m = TABLE_CODE_RE.match(t.text)
        if not m or t.angle != 0 or m.group(1) in IGNORE_TYPES or f"{m.group(1)}-{m.group(2)}" in have:
            continue
        hh_ = max(t.size, t.y1 - t.y0, 1)
        line = sorted([u for u in sheet.texts if u.angle == 0 and u is not t and abs(u.cy - t.cy) <= hh_ * 0.8 and 0 < u.cx - t.cx < hh_ * 150],
                      key=lambda u: u.cx)
        if any(re.search(r"\d\s*[xX×]\s*\d", u.text) for u in line):
            continue
        nums = [u for u in line if NUMSZ.fullmatch(u.text) and int(u.text.replace(",", "")) >= 300]
        if len(nums) != 2 or len(line) < 3:
            continue
        if any(TABLE_CODE_RE.match(u.text) and u.cx < nums[0].cx for u in line):
            continue                  # 이 글자와 숫자 사이에 다른 부호가 있으면 그 부호의 줄이다 (그림 옆 큰 부호 글자가 작은 표의 줄과 나란한 경우)
        w, hg = (int(u.text.replace(",", "")) for u in nums)
        if not (300 <= w <= 60000 and 300 <= hg <= 20000):
            continue
        qty = None
        for u in line:
            q = QTY_RE.search(u.text)
            if q and not HARDWARE_RE.search(u.text):
                qty = float(q.group(1) or q.group(3))
                break
        code = f"{m.group(1)}-{m.group(2)}"
        it = ScheduleItem(code=code, type=m.group(1), number=m.group(2), name="", location="",
                          width=w, height=hg, qty=qty, frame="", glass="", hardware="",
                          sheet=f"{sheet.title} (도곽 {sheet.index})", width_candidates=[w], height_candidates=[hg])
        it.notes.append(f"표로 된 일람에서 읽음 (W {nums[0].text.strip()}, H {nums[1].text.strip()} 칸)")
        it.spec_text = " ".join(u.text for u in line)[:300]
        it.layout = "table"
        it.region = (t.x0, t.y0, nums[1].x1, t.y1)
        it.tag_box = (t.x0, t.y0, t.x1, t.y1)
        it.region_sheet = sheet
        have.add(code)
        out.append(it)
    if not sizes:
        return out
    heads = [t for t in sheet.texts if re.sub(r"\s", "", t.text) in ("개소", "수량", "EA")]
    for t in sheet.texts:
        m = TABLE_CODE_RE.match(t.text)
        if not m or t.angle != 0 or m.group(1) in IGNORE_TYPES:
            continue
        code = f"{m.group(1)}-{m.group(2)}"
        if code in have:
            continue
        hh_ = max(t.size, 1)
        row = [(s_, sm) for s_, sm in sizes if abs(s_.cy - t.cy) <= hh_ * 0.8 and 0 < s_.cx - t.cx < hh_ * 60]
        if not row:
            continue
        s_, sm = min(row, key=lambda x: x[0].cx)
        w, hg = int(sm.group(1).replace(",", "")), int(sm.group(2).replace(",", ""))
        qty = None
        hd = [x for x in heads if x.cy < t.cy and x.cx > s_.cx]
        if hd:
            hx = min(hd, key=lambda x: (t.cy - x.cy, x.cx)).cx
            nums = [x for x in sheet.texts if abs(x.cy - t.cy) <= hh_ * 0.8 and abs(x.cx - hx) <= hh_ * 6 and re.fullmatch(r"\s*\d{1,3}\s*", x.text)]
            if nums:
                qty = float(min(nums, key=lambda x: abs(x.cx - hx)).text)
        it = ScheduleItem(code=code, type=m.group(1), number=m.group(2), name="", location="",
                          width=w, height=hg, qty=qty, frame="", glass="", hardware="",
                          sheet=f"{sheet.title} (도곽 {sheet.index})", width_candidates=[w], height_candidates=[hg])
        it.notes.append(f"표로 된 일람에서 읽음 ('{s_.text.strip()}')")
        it.spec_text = ""
        it.layout = "table"
        it.region = (t.x0, t.y0, s_.x1, t.y1)
        it.tag_box = (t.x0, t.y0, t.x1, t.y1)
        it.region_sheet = sheet
        have.add(code)
        out.append(it)
    return out


def _rotated(sheet):
    """도곽 전체를 90° 돌려 그린 일람표(글자가 모두 세로)를 바로 세운 사본. (x, y) → (-y, x)"""
    import copy
    r = copy.copy(sheet)
    r.texts = []
    for t in sheet.texts:
        u = copy.copy(t)
        u.x0, u.x1, u.y0, u.y1 = -t.y1, -t.y0, t.x0, t.x1
        u.angle = (t.angle + 90) % 360
        r.texts.append(u)
    r.segments = [(-sg[1], sg[0], -sg[3], sg[2]) for sg in sheet.segments]
    r.dims = []
    for d in getattr(sheet, "dims", None) or []:
        a, b = d["span"]
        r.dims.append({"o": "v" if d["o"] == "h" else "h", "val": d["val"], "span": (a, b) if d["o"] == "h" else (-b, -a),
                       "tx": -d["ty"], "ty": d["tx"], "px": -d.get("py", d["ty"]), "py": d.get("px", d["tx"]), "disp": d.get("disp")})
    x0, y0, x1, y1 = getattr(sheet, "bounds", (0, 0, sheet.width, sheet.height))
    r.bounds = (-y1, x0, -y0, x1)
    r.width, r.height = sheet.height, sheet.width
    return r


DOOR_NO_HEAD = re.compile(r"^(문번호|도어번호|DOORNO\.?|DOORNUMBER|문NO\.?)$", re.I)
DOOR_NO_RE = re.compile(r"^\s*([A-Z]{0,2})\s*-?\s*(\d{2,4}[A-Z]?)\s*$")


def _door_list(sheet):
    """문 번호 목록형 일람표(층별 | 문 번호 | 적용실 명 | 문 크기 W x H | … | 비고): 한 줄이 문 하나.
    수량은 1(비고에 'N개소' 가 있으면 그 수), 층별 칸이 '지상 2~17층' 처럼 여러 층이면 층수만큼 곱한다.
    크기가 없는 줄('창호입면도참조 (ASD-1)')은 창호 일람표 쪽 부호이므로 넣지 않는다."""
    heads = sorted([t for t in sheet.texts if t.angle == 0 and DOOR_NO_HEAD.match(re.sub(r"\s", "", t.text))], key=lambda t: t.cx)
    if not heads:
        return []
    SZ = r"\s*(\d{1,2},?\d{3}|\d{3})\s*[xX×*]\s*(\d{1,2},?\d{3}|\d{3})\s*"
    sizes = [(t, m) for t in sheet.texts if t.angle == 0 for m in [re.fullmatch(SZ, t.text)] if m]
    x1 = getattr(sheet, "bounds", (0, 0, sheet.width, sheet.height))[2]
    out, seen = [], set()
    for hi, hd in enumerate(heads):
        hh = max(hd.y1 - hd.y0, 1e-9)
        prev_x = heads[hi - 1].cx if hi else None
        next_x = min([o.cx for o in heads if o.cx > hd.cx + hh * 10], default=x1)
        # 이 묶음의 '층별' 칸: 문 번호 머리글 왼쪽 (앞 묶음 머리글 오른쪽)
        fl_head = [t for t in sheet.texts if re.sub(r"\s", "", t.text) in ("층별", "층", "FLOOR") and abs(t.cy - hd.cy) <= hh * 2
                   and t.cx < hd.cx and (prev_x is None or t.cx > prev_x)]
        fl_x = max(fl_head, key=lambda t: t.cx).cx if fl_head else None
        right = next_x - ((hd.cx - fl_x) if fl_x is not None else hh * 4) - hh * 2
        floors = sorted([t for t in sheet.texts if fl_x is not None and t.angle == 0 and abs(t.cx - fl_x) <= (hd.cx - fl_x) * 0.6
                         and t.cy > hd.cy + hh and re.search(r"층|[BP]\d|RF|PH", t.text)], key=lambda t: t.cy)
        for t in sheet.texts:
            m = DOOR_NO_RE.match(t.text)
            if not m or t.angle != 0 or t.cy <= hd.cy + hh or abs(t.cx - hd.cx) > hh * 5:
                continue
            row = [(s_, sm) for s_, sm in sizes if abs(s_.cy - t.cy) <= hh * 1.2 and t.cx < s_.cx < right]
            if not row:
                continue
            s_, sm = min(row, key=lambda x: x[0].cx)
            w, hg = int(sm.group(1).replace(",", "")), int(sm.group(2).replace(",", ""))
            typ = m.group(1) or "D"
            code = f"{typ}-{m.group(2)}"
            if code in seen:
                continue
            seen.add(code)
            line = [u for u in sheet.texts if u.angle == 0 and u is not t and abs(u.cy - t.cy) <= hh * 1.2 and t.cx < u.cx < right]
            qty, notes = 1.0, [f"문 번호 목록에서 읽음 ('{t.text.strip()}', {s_.text.strip()})"]
            for u in line:
                q = QTY_RE.search(u.text)
                if q:
                    qty = float(q.group(1) or q.group(3))
                    notes.append(f"비고 '{u.text.strip()}' → {qty:g}개소")
                    break
            fl = [f_ for f_ in floors if f_.cy <= t.cy + hh * 1.2]
            fl_txt = fl[-1].text.strip() if fl else ""
            fm = re.search(r"(\d{1,2})\s*[~∼-]\s*(\d{1,2})\s*층", fl_txt)
            if fm and int(fm.group(2)) > int(fm.group(1)):
                n = int(fm.group(2)) - int(fm.group(1)) + 1
                notes.append(f"층별 '{fl_txt}' → {n}개 층 × {qty:g}")
                qty *= n
            name = min([u for u in line if u.cx < s_.cx and re.search(r"[가-힣A-Za-z]", u.text)], key=lambda u: u.cx, default=None)
            it = ScheduleItem(code=code, type=typ, number=m.group(2), name="문", location=(fl_txt + " " + (name.text.strip() if name else "")).strip(),
                              width=w, height=hg, qty=qty, frame="", glass="", hardware="",
                              sheet=f"{sheet.title} (도곽 {sheet.index})", width_candidates=[w], height_candidates=[hg])
            it.notes += notes
            it.spec_text = " ".join(u.text for u in sorted(line, key=lambda u: u.cx))[:300]
            # 열 머리글(문 형태 / 재료 / HDWE SET NO / 비고)에 맞춰 그 줄의 값을 읽는다 → 종류별 묶음 표, 철물 집계에 씀
            hcols = [h_ for h_ in sheet.texts if h_.angle == 0 and abs(h_.cy - hd.cy) <= hh * 2.5 and hd.cx - hh * 2 <= h_.cx < next_x
                     and re.search(r"[가-힣A-Za-z]", h_.text)]
            cols = {}
            for u in line:
                if not hcols:
                    break
                hname = re.sub(r"\s", "", min(hcols, key=lambda h_: abs(h_.cx - u.cx)).text)
                key = ("형태" if "형태" in hname or "TYPE" in hname.upper() else "재료" if "재료" in hname else
                       "철물" if "HDWE" in hname.upper() or "SETNO" in hname.upper() else "비고" if "비고" in hname else
                       "개폐" if "개폐" in hname else None)
                if key:
                    cols.setdefault(key, []).append(u.text.strip())
            it.door_cols = {k: " ".join(v) for k, v in cols.items()}
            it.layout = "doorlist"
            it.region = (t.x0, t.y0, s_.x1, t.y1)
            it.tag_box = (t.x0, t.y0, t.x1, t.y1)
            it.region_sheet = sheet
            out.append(it)
    return out


def parse_tag_schedule(sheet):
    dl = _door_list(sheet)
    if len(dl) >= 5:
        return dl
    if not find_tags(sheet) and sum(1 for t in sheet.texts if t.angle == 270) > 0.5 * len(sheet.texts):
        rot = _rotated(sheet)
        if find_tags(rot):
            items = _parse_tag_schedule(rot)
            for it in items:
                for nm in ("region", "tag_box"):
                    b = getattr(it, nm, None)
                    if b:
                        setattr(it, nm, (b[1], -b[2], b[3], -b[0]))
                it.region_sheet = sheet
                it.notes.append("도곽을 90° 돌려 그린 일람표 → 바로 세워 읽음")
            return items
    return _parse_tag_schedule(sheet)


def _parse_tag_schedule(sheet):
    tags = find_tags(sheet)
    if not tags:
        return _table_rows(sheet, set(), 1)
    # v28 P1: 그림 밑(옆) 부호 양식. 확인된 그림 부호는 줄 간격(pitch) 계산과 별도 창호 줄 만들기에서 뺀다 (가짜 'AW-2-3(2)' 방지)
    fig_of, nocomb = {}, set()
    if P1_FIG and sheet.segments:
        from .cells import Lines
        h0 = statistics.median([t[3].y1 - t[3].y0 for t in tags])
        lines0 = Lines(sheet.segments, tol=h0 * 0.15)
        fig_of, fig_ids = _figure_tags(tags, lines0, h0)
        if fig_of:
            tags = [t for t in tags if id(t) not in fig_ids]
            # 한 표 칸(양옆 세로 괘선 사이)에 서로 다른 그림 부호가 2종 이상이면 그 칸의 머리 부호는 칸 전체 조각 더하기·옆 부호 크기 빌리기를 하지 않는다
            cells_ = {}
            for tg in tags:
                if id(tg) not in fig_of:
                    continue
                by_ = fig_of[id(tg)][0][1]
                xs_ = _v_rules(lines0, tg[3].cy, by_ + h0 * 2, -float("inf"), float("inf"))
                xl_ = max([x for x in xs_ if x <= tg[3].cx], default=None)
                xr_ = min([x for x in xs_ if x >= tg[3].cx], default=None)
                cells_.setdefault((round(tg[3].cy / (h0 * 1.5)), xl_, xr_), []).append(tg)
            for (ry_, xl_, xr_), hs_ in cells_.items():
                if len({t[0] for t in hs_}) >= 2 and xl_ is not None and xr_ is not None:
                    for tg in tags:
                        if abs(tg[3].cy - hs_[0][3].cy) <= h0 * 1.5 and xl_ < tg[3].cx < xr_:
                            nocomb.add(id(tg))
    hw_labels = []
    # 한 그림을 같이 쓰는 덩어리 글자 부호가 위아래로 붙은 양식(FSD-07 바로 아래 FSD-07a): 번호가 같은 것끼리만 묶어
    # 접미 글자 없는 쪽을 그림 태그로 쓰고, 나머지는 끝에서 같은 크기(+'(07a : 600)' 같은 단서)로 덧붙인다
    stacked = []
    singles = [t for t in tags if t[3] is t[4]]
    for b in singles:
        hb = max(b[3].y1 - b[3].y0, 1e-9)
        for a in singles:
            if a is b or a[1] != b[1] or len(a[2]) >= len(b[2]):
                continue
            if re.sub(r"\D", "", a[2]).lstrip("0") == re.sub(r"\D", "", b[2]).lstrip("0") and \
                    abs(a[3].x0 - b[3].x0) <= hb * 1.5 and 0 < abs(b[3].cy - a[3].cy) <= hb * 8:
                stacked.append((a, b))
                break
    if stacked:
        subs = {id(b) for _, b in stacked}
        mains = {id(a): b for a, b in stacked}
        # 그림 태그는 두 글자를 합친 상자(위 글자 = 번호 자리, 아래 글자 = 종류 자리)로 본다: 칸 찾기가 두 줄을 건너뛰도록
        tags = [(t[:3] + tuple(sorted((t[3], mains[id(t)][3]), key=lambda x: -x.cy))) if id(t) in mains else t
                for t in tags if id(t) not in subs]
        stacked = [(next(t for t in tags if t[0] == a[0]), b) for a, b in stacked]
    h = statistics.median([t[3].y1 - t[3].y0 for t in tags])
    x0, y0, x1, y1 = getattr(sheet, "bounds", (0, 0, sheet.width, sheet.height))

    def col_bounds(tg, row):
        same = sorted(t[3].x0 for t in row[1])
        nxt = [x for x in same if x > tg[3].x0 + h]
        left = tg[3].x0 - h * 1.5
        right = (min(nxt) - h * 0.5) if nxt else tg[3].x0 + col_w - h * 0.5
        return left, right

    def dims_in(left, right, top, bottom):
        return [t for t in sheet.texts if left <= t.cx <= right and top <= t.cy <= bottom and NUM_RE.match(t.text)]

    # v33 REF_IN_FIG: 그림 칸 속 참조 부호를 뺐으면 남은 부호로 줄·줄 간격·열 폭·칸 후보·방향 투표를 처음부터 다시 계산한다(검토자 A-3)
    protected = set(fig_of) | {id(t) for t in tags if t[0] in {a[0] for a, _ in stacked}}
    ref_info = {}
    for _pass in range(2):
        # 같은 줄 태그끼리 묶기
        rows = []
        for tg in sorted(tags, key=lambda t: t[3].cy):
            for r in rows:
                if abs(r[0] - tg[3].cy) <= h * 1.5:
                    r[1].append(tg)
                    break
            else:
                rows.append([tg[3].cy, [tg]])
        row_y = [r[0] for r in rows]
        pitch = statistics.median([b - a for a, b in zip(row_y, row_y[1:])]) if len(row_y) > 1 else (y1 - y0) * 0.6
        xs_all = sorted(t[3].cx for t in tags)
        col_w = statistics.median([b - a for a, b in zip(xs_all, xs_all[1:]) if b - a > h * 5] or [(x1 - x0) / 4])

        lines = None
        cells = {}
        if sheet.segments:
            from .cells import Lines, shape_cell
            lines = Lines(sheet.segments, tol=h * 0.15)
            if P3_HWROW:
                # 표 왼쪽(모든 부호 글자보다 왼쪽)에 적힌 '부속 철물' 행 이름
                min_x0 = min(t[3].x0 for t in tags)
                hw_labels = [t for t in sheet.texts if t.angle == 0 and HWROW_RE.match(re.sub(r"\s", "", t.text)) and t.x1 <= min_x0 + lines.tol]
            votes = {"above": 0, "below": 0}
            for tg in tags:
                tb = (min(tg[3].x0, tg[4].x0), tg[4].y0, max(tg[3].x1, tg[4].x1), tg[3].y1)
                got = {}
                for dirn in ("above", "below"):
                    c = shape_cell(lines, tb, dirn, h, x0, x1, y0, y1)
                    nd = 0
                    if c:
                        nd = sum(1 for t in sheet.texts if c[0] <= t.cx <= c[2] and c[1] <= t.cy <= c[3] and NUM_RE.match(t.text))
                        # 칸의 반대쪽 가장자리에 다른 태그가 붙어 있으면 그 부호의 그림 칸이다 (옆 줄 부호의 칸을 집어오지 않도록)
                        far = c[1] if tg[3].cy > c[3] else c[3]
                        near = max(h * 1.5, min(pitch * FAR_PITCH, h * 8)) if FAR_PITCH else h * 1.5
                        if any(o is not tg and c[0] - h * FAR_X <= o[3].cx <= c[2] + h * FAR_X and abs(o[3].cy - far) <= near
                               and not (c[1] <= o[3].cy <= c[3]) for o in tags):
                            c, nd = None, 0
                        # 태그가 칸의 오른쪽 끝(85% 밖)에 있으면 옆 열의 넓은 칸(자동문 등)이 이쪽까지 걸친 것 → 내 칸이 아니다
                        elif RIGHT_EDGE and (c[2] - c[0]) > h * 12 and tg[3].cx > c[0] + RIGHT_EDGE * (c[2] - c[0]):
                            c, nd = None, 0
                    got[dirn] = (c, nd)
                cells[id(tg)] = got
                a, b = got["above"][1] > 0, got["below"][1] > 0
                if a and not b:
                    votes["above"] += 1
                elif b and not a:
                    votes["below"] += 1
            cell_layout = "above" if votes["above"] >= votes["below"] else "below"
        if _pass == 0 and REF_IN_FIG and cells:
            drop_, ref_info = _ref_tags_in_cells(tags, cells, rows, lines, sheet, h, protected)
            if drop_:
                tags = [t for t in tags if id(t) not in drop_]
                cells = {}
                continue
        break
    # 입면도 위치 판정: 맨 윗줄 태그 위 영역 vs 맨 아랫줄 태그 아래 영역
    top_row, bot_row = rows[0], rows[-1]
    up = sum(len(dims_in(*col_bounds(tg, top_row), top_row[0] - pitch, top_row[0] - h)) for tg in top_row[1])
    down = sum(len(dims_in(*col_bounds(tg, bot_row), bot_row[0] + h * 4, bot_row[0] + pitch)) for tg in bot_row[1])
    layout = "above" if up >= down else "below"
    if cells and (votes["above"] or votes["below"]):
        layout = cell_layout

    items = []
    used_q = set()          # v33 QTY_ROW_FILL: 어느 부호의 개수로 이미 읽었거나(P4 쌍 줄은 건너뛴 글 포함) 쓴 개수 글
    sheet_layout = layout
    for ri, row in enumerate(rows):
        for tg in row[1]:
            code, typ, num, tt, nt = tg
            p1_info, p2_gap, p1_box, p4_pair, qty_t = None, None, None, None, None
            grouped = bool(re.search(r"[,/]", nt.text))      # '1,3' 같은 묶음 태그: 사양 행 표시용, 크기는 안 잼
            # 태그별 방향: 한쪽에만 치수가 든 입면 칸이 있으면 그쪽, 아니면 시트 전체 판정
            got = cells.get(id(tg), {}) if cells else {}
            na, nb = got.get("above", (None, 0))[1], got.get("below", (None, 0))[1]
            layout = "above" if (na and not nb) else "below" if (nb and not na) else sheet_layout
            left, right = col_bounds(tg, row)
            # 같은 열의 이전/다음 태그 행으로 영역 제한
            if layout == "above":
                prev = [r[0] for r in rows[:ri] if any(col_bounds(o, r)[0] <= tt.cx <= col_bounds(o, r)[1] or
                                                        left <= o[3].cx <= right for o in r[1])]
                top = (max(prev) + h * 6) if prev else y0
                bottom = tt.cy - h * 1.2
            else:
                nxt = [r[0] for r in rows[ri + 1:] if any(left <= o[3].cx <= right for o in r[1])]
                top = tt.cy + h * 1.2
                bottom = (min(nxt) - h * 1.2) if nxt else min(y1, tt.cy + pitch)
            c = cells.get(id(tg), {}).get(layout, (None, 0))[0] if cells else None
            lvl_note = None
            lvl_b0 = (c[3] - lines.tol) if (c and lines is not None) else None
            if LEVEL_LINE_EXT and c and layout == "below" and lines is not None:
                # v36: 이 부호의 그림 방향을 정한 뒤 이 칸만 층 레벨 선 너머로 늘린다 (방향 투표·참조 부호 제거는 원래 칸으로 끝난 뒤)
                c, lvl_note = _level_ext(c, tg, tags, sheet, lines, h, y1,
                                         max(h * 1.5, min(pitch * FAR_PITCH, h * 8)) if FAR_PITCH else h * 1.5)
            dleft = left
            vright = right + h * 0.5  # 세로 치수선 측정점 x 의 오른쪽 한계 (이웃 부호 경계 바로 너머까지만: 옆 칸 치수 혼입 방지)
            same = [o[3].x0 for o in row[1] if o[3].x0 > tt.x0 + h]
            hright = right + h
            if NARROW_CELL_H and c and (c[2] - c[0]) <= h * NARROW_CELL_H:
                c = None              # 태그 바로 옆의 작은 글상자(사양 칸)를 그림 칸으로 잘못 잡은 것 → 부호 간격으로 대신
            if c and (right - left) > h * 12 and (c[2] - c[0]) < 0.35 * (right - left) \
                    and not any(o is not tg and abs(o[3].cx - tt.cx) <= h * 12 and abs(o[3].cy - tt.cy) <= h * 12 for o in tags) \
                    and any(d["o"] == "v" and c[0] <= d["tx"] <= c[2] and c[1] <= d["ty"] <= c[3] for d in sheet.dims) \
                    and not any(d["o"] == "h" and c[0] <= d["tx"] <= c[2] and c[1] <= d["ty"] <= c[3] for d in sheet.dims) \
                    and any(d["o"] == "h" and c[2] < d["tx"] <= right and c[1] - h * 4 <= d["ty"] <= c[3] + h * 4 for d in sheet.dims):
                # 좁은 띠 안에는 세로 치수만 있고 가로 치수는 그 바로 오른쪽(같은 부호 간격 안)에 있을 때만
                # 칸이 부호 간격의 1/3 도 안 된다: 그림의 창틀 세로선을 칸 벽으로 잘못 본 것(R현장2021 AW-17: 칸 벽과 창틀 사이 좁은 띠만 잡힘)
                c = None
            if c and c[3] - c[1] > h * 8:
                # 가로: 이웃 부호 간격(left,right)과 표 칸의 교집합, 세로: 표 칸
                prev = [o[3].x0 for o in row[1] if o[3].x0 < tt.x0 - h]
                if not same:          # 오른쪽에 다른 부호가 없으면 표 칸 끝까지 (넓은 커튼월 등)
                    right = c[2] - lines.tol
                left, right = max(left, c[0] + lines.tol), min(right, c[2] - lines.tol)
                dleft = (c[0] + lines.tol) if not prev else left
                vright = right + h * 0.5
                hright = right + h
                top, bottom = c[1] + lines.tol, c[3] - lines.tol
                # 행 사이 괘선이 없어 칸이 다음 부호 줄까지 이어진 양식: 칸 안(같은 열)에 다른 부호가 있으면 그 줄 앞에서 끊는다
                def _over(o):
                    if grouped or o[0] == code:
                        return False          # 묶음 태그(20/21) 칸 안의 개별 그림 태그, 같은 부호의 두 번째 태그는 경계가 아니다
                    return _over0(o)

                def _over0(o):
                    """다른 줄의 부호 o 가 이 칸의 x 범위에 걸치는지: 범위 안에 있거나, 밖에 있어도 그 줄에서는 이 칸의 옆벽(세로 괘선)이 끊겨 있으면."""
                    if left - h <= o[3].cx <= right + h:
                        return True
                    if c[0] - h <= o[3].cx <= c[2] + h:
                        return False          # 같은 칸 안의 옆 열 부호(한 칸에 부호 여럿)
                    wall = c[0] if o[3].cx < c[0] else c[2]
                    segs_ = [(a_, b_) for vx, a_, b_ in lines.v if abs(vx - wall) <= lines.tol * 2 and b_ - a_ > h * 8
                             and a_ - lines.tol <= tt.cy <= b_ + lines.tol]
                    if not segs_:
                        return False          # 옆벽이 긴 괘선이 아니면(그림 선 조각 등) 판단하지 않는다
                    return not lines.has_v(wall, o[3].cy)      # 줄마다 끊어 그린 괘선도 있으므로 그 줄에 벽이 있는지만 본다
                if layout == "below":
                    inner = [o[4].cy for o in tags if o is not tg and tt.cy + h * 12 < o[4].cy < c[3] - h and _over(o)]
                    if inner:
                        bottom = min(bottom, min(inner) - h * 1.2)
                        # 옆벽(세로 괘선)이 그보다 먼저 끝나면 거기가 칸의 끝 (다음 줄 그림의 치수가 부호 글자보다 위에 적힌 양식)
                        for wall in (c[0], c[2]):
                            ws_ = sorted((a_, b_) for vx, a_, b_ in lines.v if abs(vx - wall) <= lines.tol * 2)
                            end = None
                            for a_, b_ in ws_:             # 태그 줄에서 아래로 끊김 없이 이어지는 벽의 끝
                                if end is None:
                                    if a_ - lines.tol <= tt.cy <= b_ + lines.tol and b_ - a_ > h * 8:
                                        end = b_
                                elif a_ <= end + lines.tol * 2:
                                    end = max(end, b_)
                            if end is not None and tt.cy + h * 8 < end < bottom:
                                bottom = end
                else:
                    inner = [o[3].cy for o in tags if o is not tg and c[1] + h < o[3].cy < nt.cy - h * 12 and _over(o)]
                    if inner:
                        top = max(top, max(inner) + h * 1.2)
            region = [] if grouped else [t for t in sheet.texts if left <= t.cx <= right and top <= t.cy <= bottom]
            # 세로 치수 글자는 그림 왼쪽(칸 왼쪽 끝까지)에 적히므로 범위를 넓힌다
            region_v = [] if grouped else [t for t in sheet.texts if dleft - h <= t.cx <= right and top <= t.cy <= bottom]
            is_door = bool(re.search(r"D", typ)) or typ in ("ST", "SH", "FSH", "OHD")
            w, wc, _ = _pick(_horizontal_chains(region))
            hgt, hc, dropped = _pick(_vertical_chains(region_v), drop_bottom=not is_door)
            dnotes = []
            lvl_rd = []
            gsplit = None
            if grouped and getattr(sheet, "dims", None):
                # 묶음 태그('20/21'): 한 칸에 그림이 번호 수만큼 나란히 있으면 왼쪽부터 번호 순서대로 치수를 나눠 준다
                nums_g = re.split(r"\s*[,/]\s*", nt.text)
                k_idx = nums_g.index(num) if num in nums_g else -1
                hs_all = [d for d in sheet.dims if d["o"] == "h" and d["val"] >= MIN_SIZE and
                          left - h <= d["tx"] <= right + h and (top - 4 * h) <= d["ty"] <= (bottom + h)]
                clusters = []
                for d in sorted(hs_all, key=lambda d: d["span"][0]):
                    if clusters and d["span"][0] < clusters[-1][1] - h * 0.5:
                        clusters[-1][1] = max(clusters[-1][1], d["span"][1])
                    else:
                        clusters.append([d["span"][0], d["span"][1]])
                if k_idx >= 0 and len(clusters) == len(nums_g):
                    gsplit = clusters[k_idx]
            if getattr(sheet, "dims", None) and (not grouped or gsplit):
                gl, gr = (gsplit[0] - h, gsplit[1] + h) if gsplit else (None, None)

                def _mine(d):
                    """이 칸의 치수인지: 측정 구간이 칸 범위와 절반 이상 겹치고, 치수선 위치가 칸 안(약간 바깥 허용).
                    묶음 태그의 분할(gsplit)이 있으면 그 그림의 x 범위 안의 치수만."""
                    a, b = d["span"]
                    if d["o"] == "h":
                        if gsplit and not (gl <= a and b <= gr):
                            return False
                        ov = min(b, hright) - max(a, left - h)
                        return ov >= 0.5 * (b - a) and (top - 4 * h) <= d["ty"] <= (bottom + h)
                    ov = min(b, bottom + h) - max(a, top - h)
                    x = d.get("px", d["tx"])
                    if gsplit:
                        return ov >= 0.5 * (b - a) and (gl - 3 * h <= x <= gr or gl - 3 * h <= d["tx"] <= gr)
                    return ov >= 0.5 * (b - a) and dleft - 2 * h <= x <= vright     # 측정점 기준 (글자 위치는 옆 칸 경계에 걸치기도 함)
                rd = [d for d in sheet.dims if _mine(d)]
                lvl_rd = rd
                if rd and not same:
                    # 줄의 마지막 칸: 그림이 표 칸 경계를 넘어 그려진 경우(B현장 AW-15) — 칸 안 치수와 '이어진' 가로 치수만 따라가며 더한다
                    # (옆에 다른 그림이 있어도 그 치수는 끝이 맞닿지 않으므로 섞이지 않음)
                    band = [d for d in sheet.dims if d["o"] == "h" and d not in rd and (top - 4 * h) <= d["ty"] <= (bottom + h)
                            and d["span"][0] >= left - h]
                    changed = True
                    while changed and band:
                        changed = False
                        for d in list(band):
                            a, b = d["span"]
                            for e in rd:
                                if e["o"] != "h" or abs(e["ty"] - d["ty"]) > h * 1.5:
                                    continue
                                ea, eb = e["span"]
                                tol_ = max(e["val"], d["val"]) * 0.003 + 3
                                if abs(a - eb) <= CHAIN_GAP_MM or abs(ea - b) <= CHAIN_GAP_MM or abs(a - ea) <= tol_ or abs(b - eb) <= tol_:
                                    rd.append(d); band.remove(d); changed = True
                                    break
                if rd:
                    dw, dh, dnotes = size_from_dims(rd, is_door, lines)
                    if P2_WALL and lines is not None and dw and any("이어진 가로 치수 합" in n for n in dnotes):
                        gap = _wall_gap(rd, dw, lines, top, bottom)
                        if gap:
                            p2_gap = gap
                            pcs, covs = gap["pieces"], gap["cov"]
                            frames_ = [v for v, c in zip(pcs, covs) if c >= 0.8]
                            fw = "/".join(f"{v:,}" for v in sorted(set(frames_)))
                            one = f"한 틀 {fw}×{dh:,}" if dh else f"한 틀 폭 {fw}"
                            dnotes = [n for n in dnotes if "이어진 가로 치수 합" not in n] + [
                                f"이어진 가로 치수 {'+'.join(f'{v:,}' for v in pcs)} = {dw:,} 중 가운데 "
                                + ", ".join(f"{v:,}" for v, c in zip(pcs, covs) if c < 0.3)
                                + " 구간 아래에 창틀 가로선이 없음(벽·빈 구간) → 합을 폭으로 확정하지 않음(폭 비움). "
                                + f"{one}, 일람표에 틀 {len(frames_)}개 도시, 1개소의 구성 확인 (확인 필요)"]
                            dw = None
                    # 전개도(모서리 각도 표시 '90°' 가 있는 긴 진열창): 줄·조각으로 나뉜 총치수를 모두 더한다
                    if dw and not grouped and id(tg) not in nocomb:
                        # 이 칸 안에 그려진 치수선·각도 표시만 본다 (옆 칸·윗 칸 것이 섞이면 남의 창을 더하게 된다: R현장AW-9)
                        dev = development_width([d for d in rd if top <= d["ty"] <= bottom and left <= d["tx"] <= hright], h)
                        corner = any(re.fullmatch(r"\s*\d{2,3}\s*°\s*", t.text) for t in sheet.texts
                                     if left <= t.cx <= hright and top <= t.cy <= bottom)
                        if dev and len(dev[1]) > 1:
                            # 작은 줄(상세 치수 줄)은 그림 조각이 아니다: 가장 긴 줄의 20% 이상이고 2m 이상인 줄만 더한다
                            big = max(sum(r) for r in dev[1])
                            keep = [r for r in dev[1] if sum(r) >= max(0.2 * big, 2000)]
                            dev = (sum(sum(r) for r in keep), keep)
                        if dev and not corner:
                            # 각도 표시가 없으면 조심해서: 지금 읽은 폭이 들어 있는 한 줄 안에서, 같은 총치수선 위에 떨어져 놓인 조각만 더한다
                            drow = next((r for r in dev[1] if len(r) >= 2 and any(abs(v - dw) <= 10 for v in r) and min(r) >= 500), None)
                            dev = (sum(drow), [drow]) if drow else None
                        if dev and dev[0] > dw + 10:
                            dnotes = [n for n in dnotes if "이어진 가로 치수 합" not in n] + [
                                ("펼쳐 그린 그림(모서리 각도 표시 있음)" if corner else "한 칸에 조각으로 나눠 그린 그림") + ": 줄·조각별 총치수 " +
                                " / ".join("+".join(str(v) for v in r) for r in dev[1]) + f" = {dev[0]} (한 조각만 읽으면 {dw}; 치수 없는 틈은 더하지 않음 → 확인)"]
                            dw = dev[0]
                    # 치수 객체가 이 칸에 있으면 그 값만 쓴다 (글자 기반 추정은 옆 칸 치수 글자를 집어올 수 있음)
                    w, hgt, dropped = dw, dh, False
                    wc = sorted({round(d["val"]) for d in rd if d["o"] == "h" and d["val"] >= MIN_SIZE})
                    hc = sorted({round(d["val"]) for d in rd if d["o"] == "v" and d["val"] >= MIN_SIZE})
            if id(tg) in fig_of and lines is not None:
                # v28 P1: 머리 부호 칸이 아니라 그림 밑(옆) 부호가 가리키는 그림 틀의 치수. 한 틀 밑에 부호 둘(AW-2, AW-2-1)이면 둘 다 그 틀.
                res = [_fig_box(lines, getattr(sheet, "dims", None) or [], fg, by_, h) for fg, by_ in fig_of[id(tg)]]
                where = {"below": "그림 아래", "right": "그림 오른쪽"}
                boxes = {tuple(round(v) for v in r["box"]) for r in res if r["box"]}
                old = f"{w or '-'}×{hgt or '-'}"
                if len(boxes) == 1 and all(r["box"] for r in res):
                    r = res[0]
                    p1_box = r["box"]
                    w, hgt, dropped = r["W"], r["H"], False
                    wc, hc = ([w] if w else []), ([hgt] if hgt else [])
                    bw, bh = r["box"][2] - r["box"][0], r["box"][3] - r["box"][1]
                    if w and hgt:
                        dnotes = [f"그림 밑 부호 양식: {where.get(r['kind'], r['kind'])}에 적힌 부호 '{code}' 가 가리키는 그림 틀의 치수 {w:,}×{hgt:,} 사용 "
                                  f"(머리 부호 칸에서 읽은 값 {old} 대신)"]
                    else:
                        dnotes = [f"그림 밑 부호 양식: {where.get(r['kind'], r['kind'])}의 부호 '{code}' 가 가리키는 그림 틀(약 {bw:,.0f}×{bh:,.0f})에 꼭 맞는 "
                                  f"{'폭' if not w else ''}{'·' if not w and not hgt else ''}{'높이' if not hgt else ''} 치수가 없음 → 크기 확인 필요 (머리 부호 칸 값 {old} 는 쓰지 않음)"]
                    p1_info = f"{where.get(r['kind'], r['kind'])} 틀 {bw:.0f}×{bh:.0f} → {w}×{hgt}"
                else:
                    why = "; ".join(r["why"] for r in res if r["why"]) or f"그림 틀 후보 {len(boxes)}개"
                    w = hgt = None
                    wc, hc, dropped = [], [], False
                    dnotes = [f"그림 밑 부호 양식: 부호 '{code}' 가 가리키는 그림을 하나로 정하지 못함({why}) → 크기 비움, 확인 필요 (머리 부호 칸 값 {old} 는 쓰지 않음)"]
                    p1_info = f"그림 못 정함: {why}"
            # 수량·사양: 태그 줄 근처 글자 (번호 글자 위로 2.5줄 ~ 종류 글자 아래로 6줄: '위치 및 수량' 행이 번호 위에 있는 양식도 포함)
            lo_y, hi_y = min(tt.cy, nt.cy) - h * 2.5, tt.cy + h * 6
            if layout == "below" and bottom > tt.cy:
                # 부호 아래에 그림, 그 아래에 명칭/개소·문틀·유리·철물 행이 오는 양식: 그림 칸 아래 ~ 다음 부호 줄 직전까지 본다
                # v36: 레벨 선으로 늘린 칸은 사양 글 범위를 늘리기 전 칸 끝 기준으로 둔다(그림 속 레벨 글·치수를 사양으로 끌어오지 않게)
                hi_y = max(hi_y, min((lvl_b0 if lvl_note else bottom) + h * 10, tt.cy + pitch - h * 1.5))
            band = [t for t in sheet.texts if t.angle == 0 and left <= t.cx <= right + h * 2 and
                    lo_y <= t.cy <= hi_y and t is not tt and t is not nt]
            band.sort(key=lambda t: (round(t.cy / h), t.cx))
            qty = None
            formulas = [m for t in band for m in [QTY_FORMULA_RE.search(t.text)] if m and (m.group(2) or m.group(4) or m.group(5))]
            if formulas:
                used_q.update(id(t) for t in band if (lambda m: m and (m.group(2) or m.group(4) or m.group(5)))(QTY_FORMULA_RE.search(t.text)))
                # 층당 개수 × 층수 줄이 여럿이면(층마다 다른 수) 모두 더한다. '='가 있으면 그 합계를 믿는다 (크기 글자 '1,500 X 2,200'은 단위가 없어 제외)
                qty = float(sum(int(m.group(5)) if m.group(5) else int(m.group(1)) * int(m.group(3)) for m in formulas))
            else:
                # v28 P4: 한 줄에 'N개소 (n/TYPE)' 가 여럿이면 쌍으로 읽어 이 부호와 정확히 맞는 쌍만 쓴다 (N현장 '15개소(2/AW) 5개소 (2-1/AW) …').
                # 그 줄은 아래의 '첫 숫자' 읽기에서 뺀다(맞는 쌍이 없으면 이 부호의 개수는 그 줄에서 읽지 않는다).
                pair_ids, pair_q = set(), None
                if P4_PAIR:
                    for t in sheet.texts:
                        if t.angle != 0 or id(t) in pair_ids or not (lo_y <= t.cy <= hi_y) or t.x1 < left - h or t.x0 > right + h \
                                or not PAIR_RE.search(t.text):
                            continue
                        line_ = sorted([u for u in sheet.texts if u.angle == 0 and abs(u.cy - t.cy) <= h * 0.6 and PAIR_RE.search(u.text)],
                                       key=lambda u: u.cx)
                        pairs = [m for u in line_ for m in PAIR_RE.finditer(u.text)]
                        if len(pairs) < 2:
                            continue
                        pair_ids.update(id(u) for u in line_)
                        used_q.update(id(u) for u in line_)
                        mine = [m for m in pairs if normalize_code(m.group(3), re.sub(r"\s", "", m.group(2))) == code]
                        if len(mine) == 1 and pair_q is None:
                            pair_q = float(mine[0].group(1))
                            p4_pair = f"'{mine[0].group(0).strip()}' (한 줄의 쌍 {len(pairs)}개 중)"
                if pair_q is not None:
                    qty = pair_q
                else:
                    for t in band:
                        if HARDWARE_RE.search(t.text) or id(t) in pair_ids:
                            continue              # '플로어 힌지 2조, 손잡이 일식 2개소' 같은 철물 개수는 창호 수량이 아니다
                        m = QTY_RE.search(t.text)
                        if m:
                            qty = float(m.group(1) or m.group(3))
                            qty_t = t
                            used_q.add(id(t))
                            break
            spec = " ".join(t.text for t in band if not QTY_RE.fullmatch(t.text.strip()))
            # 글로 적힌 규격('1900X2100 재료동일' : 다른 부호의 그림을 같이 쓰며 폭만 다름)이 있으면 그림 치수보다 그 글을 믿는다
            written = None
            for t in band:
                if not (left <= t.cx <= right):            # 자기 칸 안의 글만 (옆 칸 규격 글을 끌어오지 않도록)
                    continue
                m = re.search(r"(?<![\d.])(\d{1,2},?\d{3})\s*[xX×＊*]\s*(\d{1,2},?\d{3})(?![\d])", t.text)
                if m and not QTY_FORMULA_RE.search(t.text):
                    # 이 글에 가장 가까운 태그가 다른 부호면(한 칸 안에 작은 태그+규격 목록을 끼워 넣은 양식) 남의 규격이다
                    def _d(tg_):
                        return min(((tg_[3].cx - t.cx) ** 2 + (tg_[3].cy - t.cy) ** 2) ** 0.5,
                                   ((tg_[4].cx - t.cx) ** 2 + (tg_[4].cy - t.cy) ** 2) ** 0.5)
                    nearest = min(tags, key=_d)
                    if nearest[0] != code:
                        continue
                    ww, hh = int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))
                    if 300 <= ww <= 15000 and 300 <= hh <= 8000:
                        written = (ww, hh, t.text.strip())
                        break
            # '개구부' 행처럼 규격만 따로 적은 글('2,020 x 2,110')과 그림 칸 구석의 '* 22개소': 그림 칸 위끝 ~ 태그 줄 사이, 자기 열 안에서 찾는다.
            # 글자 전체가 규격/개소뿐인 것만(주석 문장 제외), 가장 가까운 태그가 이 부호일 때만.
            if STATED_ROW:
                ylo, yhi = min(top, lo_y - h * 2), max(bottom, hi_y)
                own = [t for t in sheet.texts if t.angle == 0 and left - h <= t.cx <= right and ylo <= t.cy <= yhi]
                def _mine(t):
                    def _d(tg_):
                        return min(((tg_[3].cx - t.cx) ** 2 + (tg_[3].cy - t.cy) ** 2) ** 0.5,
                                   ((tg_[4].cx - t.cx) ** 2 + (tg_[4].cy - t.cy) ** 2) ** 0.5)
                    return min(tags, key=_d)[0] == code
                SZ = r"\s*(\d{1,2},?\d{3}|\d{3})\s*[xX×]\s*(\d{1,2},?\d{3}|\d{3})\s*"
                stated_t = None
                if not written:
                    st = [(abs(t.cy - nt.cy), t, m) for t in own for m in [re.fullmatch(SZ, t.text)] if m and _mine(t)]
                    if st:
                        _, t, m = min(st, key=lambda x: x[0])
                        ww, hh = int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))
                        if 300 <= ww <= 60000 and 300 <= hh <= 40000:
                            written = (ww, hh, t.text.strip())
                            stated_t = t
                if qty is None:
                    QT = r"\s*[*※]?\s*(\d{1,3})\s*(개소|EA|ea|개)\s*"
                    if stated_t is not None:
                        # 규격 글 오른쪽 ~ 같은 줄의 다음 규격 글 사이(칸이 옆 열까지 넓은 경우 포함), 규격 글 바로 위아래 3줄 안
                        nxt = min([o.cx for o in sheet.texts if o is not stated_t and abs(o.cy - stated_t.cy) <= h and o.cx > stated_t.cx + h
                                   and re.fullmatch(SZ, o.text)], default=float("inf"))
                        sq_ = [(abs(t.cx - tt.cx) + abs(t.cy - tt.cy), t, m) for t in sheet.texts if t.angle == 0
                               and stated_t.cx - h * 2 < t.cx < nxt - h and abs(t.cy - stated_t.cy) <= h * 4
                               for m in [re.fullmatch(QT, t.text)] if m]
                    else:
                        sq_ = [(abs(t.cx - tt.cx) + abs(t.cy - tt.cy), t, m) for t in own for m in [re.fullmatch(QT, t.text)] if m and t.cx <= right]
                    if sq_:
                        # 한 칸에 그림이 둘이면 개소 글도 둘: 태그에 가까운 쪽
                        qty = float(min(sq_, key=lambda x: x[0])[2].group(1))
                        used_q.add(id(min(sq_, key=lambda x: x[0])[1]))
            size_note = None
            if written and (w, hgt) != (written[0], written[1]):
                size_note = f"글로 적힌 규격 {written[0]}×{written[1]} 사용 (그림 치수 {w or '-'}×{hgt or '-'}; '{written[2][:30]}')"
                if w and hgt and (abs(w - written[0]) > 0.05 * written[0] or abs(hgt - written[1]) > 0.05 * written[1]):
                    size_note += " → 글과 그림이 5% 넘게 다름, 확인 필요"
                w, hgt = written[0], written[1]
            if lvl_note and hgt and not written and not _frame_span_ok(lines, lvl_rd, hgt):
                # v36 (검토자 A): 층 레벨 선 너머로 늘린 칸은 층 높이 사슬(바닥~바닥)이 같이 들어온다. 고른 높이의 양 끝이 창틀 양 끝과 맞지 않으면 비운다
                lvl_note += f" / 고른 높이 {hgt:,} 의 양 끝이 창틀 세로선의 위·아래 끝과 맞지 않음 → 높이 비움, 확인 필요"
                hgt = None
            it = ScheduleItem(code=code, type=typ, number=num, name="", location="",
                              width=w, height=hgt, qty=qty, frame="", glass="", hardware="",
                              sheet=f"{sheet.title} (도곽 {sheet.index})",
                              width_candidates=wc, height_candidates=hc)
            if size_note:
                it.notes.append(size_note)
            if tt is nt:
                SINGLE_TYPES.add(typ)
            # 셔터: 개구부 높이 위에 셔터 박스 치수(500 안팎)가 이어져 있으면 박스는 창호 크기에 넣지 않는다
            if hgt and hc and any("이어진 세로 치수 합" in n for n in dnotes):
                main_h = max(hc)
                box = hgt - main_h
                if 0 < box <= 800 and any(abs(v - box) <= 2 for v in hc) and any(
                        re.search(r"S[H]?UTTER\s*BOX|셔터\s*박스|샤[타터]\s*박스|셔터\s*BOX", t.text, re.I) for t in sheet.texts
                        if left - h * 4 <= t.cx <= right + h and top - h <= t.cy <= bottom + h):
                    dnotes = [n for n in dnotes if "이어진 세로 치수 합" not in n] + [f"셔터 박스 {box:g} 는 높이에서 뺌 (개구부 높이 {main_h}, 박스 포함 {hgt})"]
                    it.notes = [n for n in it.notes if "이어진 세로 치수 합" not in n]
                    hgt = it.height = main_h
            # 그림 위에 크게 'VOID'(삭제) 라고 덮어쓴 칸
            if any(re.fullmatch(r"\s*(VOID|삭\s*제|DELETE[D]?)\s*", t.text, re.I) and (t.y1 - t.y0) >= h * 1.5
                   and left - h <= t.cx <= right + h and top - h <= t.cy <= bottom + h for t in sheet.texts if t.angle == 0):
                it.void = True
            it.spec_text = spec[:300]
            it._band = band                       # 개소 행의 맨숫자 보정용 (아래)
            it.layout = layout
            it.region = p1_box if p1_box else (left, top, right, bottom)
            it.tag_box = (min(tt.x0, nt.x0), nt.y0, max(tt.x1, nt.x1), tt.y1)
            it.region_sheet = sheet
            # v28 조사·검증용 표시 (P1 그림 부호, P2 벽 구간, P4 개수 쌍, 그림 부호 칸의 조각 더하기·크기 빌리기 막음)
            it.p1_fig, it.p2_gap, it.p4_pair = p1_info, p2_gap, p4_pair
            it.p1_nocomb = id(tg) in nocomb
            if id(tg) in ref_info:
                rc = Counter(ref_info[id(tg)])
                it.notes.append("그림 칸 안의 다른 부호 " + ", ".join(f"{k}" + (f"({n}곳)" if n > 1 else "") for k, n in sorted(rc.items()))
                                + f" 는 그림 속 참조 표시로 보고 일람표 줄에서 뺌 (이 칸은 {code} 의 머리 부호·개소 행에 이어지고, 그 부호에는 따로 머리 줄·개소가 없음)")
            if p4_pair:
                it.notes.append(f"개수: 한 줄에 'N개소 (번호/종류)' 쌍이 여럿 → 이 부호의 쌍 {p4_pair} 을 씀")
            if qty_t is not None and lines is not None:
                # 개소 글이 적힌 행의 한 칸(그 높이의 양옆 세로 괘선 사이)에 머리 부호가 여럿인데 개소 글이 하나뿐이면 공동 개수일 수 있다(나누지 않고 표시만)
                xs_r = lines.v_at(qty_t.cy, -float("inf"), float("inf"))
                xl_r = max([x for x in xs_r if x <= tt.cx], default=None)
                xr_r = min([x for x in xs_r if x >= tt.cx], default=None)
                if xl_r is not None and xr_r is not None:
                    co = sorted({o[0] for o in row[1] if xl_r < o[3].cx < xr_r})
                    nq = [u for u in sheet.texts if u.angle == 0 and abs(u.cy - qty_t.cy) <= h * 0.6 and xl_r < u.cx < xr_r
                          and QTY_RE.search(u.text) and not HARDWARE_RE.search(u.text)]
                    if len(co) >= 2 and len(nq) == 1:
                        it._joint = (co, qty_t.text.strip())     # 표시는 맨 끝에서 (같은 칸의 다른 부호가 끝까지 개수가 없을 때만)
            if hw_labels and lines is not None:
                nxt_rows = [r[0] for r in rows[ri + 1:]]
                it.hw_row, it.hw_row_status = _hw_row(lines, sheet, tg, hw_labels, min(nxt_rows) if nxt_rows else tt.cy + pitch * 1.5, h)
                it._hw_ctx = (tg[3], min(nxt_rows) if nxt_rows else tt.cy + pitch * 1.5)   # v35 HW_SPLIT 용 (끝에서 지움)
            if lines is not None:
                it._head_ctx = (tg, row)                                                     # v35 HEAD_QTY_TABLE 용 (끝에서 지움)
            if dropped:
                it.notes.append("맨 아래 치수를 창대 높이로 보고 제외")
            if lvl_note:
                it.notes.append(lvl_note)
                it.level_ext = True
            it.notes += dnotes
            if w and not hgt and not grouped and not p1_info and not lvl_note:     # v36: 레벨 선으로 늘린 칸은 비례 추정 안 함(창틀 끝과 맞는 치수를 못 가린 것)
                # 세로 치수가 없는 칸: 그림(창틀 선)의 가로세로 비례로 높이 추정 (일람표 그림은 축척대로 그려짐)
                # 칸 경계를 조금 넘는 창틀 선(아래 끝이 칸 선 밖으로 1줄쯤 나간 것)도 포함: x 는 칸 안, y 는 칸과 절반 이상 겹치면
                segs = [sg for sg in sheet.segments if left <= min(sg[0], sg[2]) and max(sg[0], sg[2]) <= right
                        and min(bottom, max(sg[1], sg[3])) - max(top, min(sg[1], sg[3])) >= 0.5 * max(abs(sg[3] - sg[1]), 1e-9)
                        and min(sg[1], sg[3]) >= top - h * 2 and max(sg[1], sg[3]) <= bottom + h * 2]
                if len(segs) >= 4 and lines:
                    # 창틀 양쪽 세로선: 위아래 끝이 같은 세로선들 중 가장 멀리 떨어진 한 쌍 → 그 간격이 창틀 폭, 길이가 창틀 높이
                    # (표 괘선·FL선처럼 창틀보다 긴 가로선에 끌려가지 않는다)
                    vs_ = [(round(min(sg[1], sg[3]) / lines.tol), round(max(sg[1], sg[3]) / lines.tol), sg[0], abs(sg[3] - sg[1]))
                           for sg in segs if abs(sg[2] - sg[0]) <= lines.tol and abs(sg[3] - sg[1]) > h * 2]
                    groups = {}
                    for ya, yb, x, ln in vs_:
                        groups.setdefault((ya, yb), []).append((x, ln))
                    bw = bh = 0
                    for lst in groups.values():
                        if len(lst) >= 2:
                            spread = max(x for x, _ in lst) - min(x for x, _ in lst)
                            if spread > bw:
                                bw, bh = spread, max(ln for _, ln in lst)
                    if bw > 0 and bh > 0 and 0.05 <= bh / bw <= 20:
                        hgt = int(round(w * bh / bw / 10.0)) * 10
                        it.height = hgt
                        it.notes.append(f"세로 치수 없음: 그림 비례로 높이 {hgt} 추정 (확인 필요)")
            # 층 레벨 표기(2층/SL, 옥탑/SL …)가 칸 안에 3개 이상이면 여러 층에 걸친 창. 표기가 가로로 늘어서 있으면 눕혀 그린 그림 → W/H 교환
            lv = [t for t in sheet.texts if left - h <= t.cx <= right + h and top - h <= t.cy <= bottom + 3 * h and LEVEL_RE.search(t.text)]
            if len(lv) >= 3:
                it.levels = len(lv)
                xs_, ys_ = [t.cx for t in lv], [t.cy for t in lv]
                if (max(xs_) - min(xs_)) > (max(ys_) - min(ys_)) and it.width and it.height and it.width > it.height:
                    it.width, it.height = it.height, it.width
                    it.width_candidates, it.height_candidates = it.height_candidates, it.width_candidates
                    it.notes.append(f"층 레벨 표기 {len(lv)}개가 가로로 늘어서 있어 90° 눕혀 그린 그림으로 판단 → 폭/높이 교환")
            if (STEPPED_CW or FRAME_THRU_LEVEL) and lines is not None and not grouped and not p1_box and lvl_rd:
                reg_ = (left, top, right, bottom)
                it.fold_marks = sum(1 for t in sheet.texts if left <= t.cx <= right and top <= t.cy <= bottom
                                    and FOLD_RE.match((t.text or "").strip()))
                if FRAME_THRU_LEVEL:
                    ev = _frame_through_level(sheet, lines, lvl_rd, reg_, h)
                    if ev:
                        it.multistorey_evidence = ev
                if STEPPED_CW and it.width:
                    sb = _stepped_bands(lines, lvl_rd, it.width, reg_, h)
                    if sb:
                        it.stepped = sb
                        bl = " / ".join(f"{v:,}×{hh:,}" if hh else (f"{v:,}×(칸 밖으로 이어짐)" if c_ else f"{v:,}×(창틀 못 읽음)")
                                        for v, hh, c_ in sb["bands"])
                        if sb["stepped"] and sb.get("total_h"):
                            it.notes.append(f"계단 모양 커튼월(띠마다 창틀 높이가 다름): 높이 칸 {it.height or '-'} 은 일부 띠의 높이일 수 있음, "
                                            f"그림 전체 높이 {sb['total_h']:,}. 띠별 폭×높이 {bl} (띠별 면적 합 {sb['area']:.1f}㎡, 크기 칸 W×H 와 다름) "
                                            "→ 대표 규격 확인(질문모음 57)")
                        else:
                            it.notes.append(f"계단 모양 커튼월일 수 있음: 폭 조각 {bl} — 일부 띠의 창틀이 읽은 칸 밖으로 이어지거나 못 읽음 "
                                            "→ 일람표 그림에서 띠별 높이 확인(질문모음 57)")
            if grouped and gsplit:
                it.notes.append(f"묶음 태그({nt.text}): 칸 안 그림을 왼쪽부터 번호 순서로 나눠 치수 산정")
            elif grouped:
                it.notes.append(f"묶음 태그({nt.text})의 사양 행 - 크기는 개별 그림 태그에서")
            elif (not w or not hgt) and not p1_info and not p2_gap:
                it.notes.append("치수 자동인식 실패")
            items.append(it)
    # v35 HW_SPLIT / HEAD_QTY_TABLE: 이 장의 부호를 다 읽은 뒤 (병합·겹친 부호 복원 전에 — 그 단계가 고친 칸 글을 옮긴다)
    if lines is not None:
        if HW_SPLIT and hw_labels:
            own = [it for it in items if getattr(it, "_hw_ctx", None) is not None and getattr(it, "tag_box", None)]
            if own:
                _hw_resolve(own, sheet, lines, hw_labels, h)
        if HEAD_QTY_TABLE:
            row_items = [it for it in items if getattr(it, "tag_box", None)]
            for it in items:
                if getattr(it, "_head_ctx", None) is not None and getattr(it, "tag_box", None):
                    _head_qty_table(it, sheet, lines, h, row_items)
                    if getattr(it, "head_qty", None) is not None or getattr(it, "head_qty_issue", None):
                        y_nx = min([o.tag_box[1] for o in row_items if o.tag_box[1] > it.tag_box[3] + h * 2], default=float("inf"))
                        it.head_loc = _loc_row(it, sheet, lines, h, y_nx)
            # 주인을 정하지 못한 층별 표(머리 행이 아닌 자리의 표 — L현장 창호일람표-7 오른쪽 아래)가 이 장에 있으면, 표가 없는 부호에 '표 판독 확인'
            boxes = [it.head_qty["box"] for it in items if getattr(it, "head_qty", None)]
            loose = [t for t in sheet.texts if t.angle == 0 and HEAD_TOTAL_RE.match(re.sub(r"\s", "", t.text or ""))
                     and not any(b[0] - h <= t.cx <= b[2] + h and b[1] <= t.cy <= b[3] for b in boxes)
                     and sum(1 for u in sheet.texts if u.angle == 0 and abs(u.cy - t.cy) <= h * 0.6 and head_floor_key(u.text)) >= 3]
            if loose:
                pos = ", ".join(f"x {t.cx:.0f} y {t.cy:.0f}" for t in loose[:3])
                # v37: 떨어진 표의 TOTAL 값을 보여만 준다(귀속·비교는 하지 않음, 검토자 검토 가절 4)
                tv = []
                for t in loose[:3]:
                    under = sorted((u for u in sheet.texts if u.angle == 0 and abs(u.cx - t.cx) <= h * 1.5 and t.cy + h * 0.5 < u.cy <= t.cy + h * 5
                                    and re.fullmatch(r"\s*\d{1,4}\s*", u.text or "")), key=lambda u: u.cy)
                    if under:
                        tv.append(under[0].text.strip())
                if tv:
                    pos += "; 인접 층별표 TOTAL " + ", ".join(tv) + ", 부호 확인"
                for it in items:
                    if getattr(it, "tag_box", None) and getattr(it, "head_qty", None) is None and not getattr(it, "head_qty_issue", None):
                        it.head_qty_issue = (f"이 일람표 장({sheet.title}, 도곽 {sheet.index})에 부호 머리 칸 밖의 층별 수량표가 있어({pos}) "
                                             "어느 부호의 것인지 정하지 못함")
    for it in items:
        for nm in ("_hw_ctx", "_head_ctx"):
            if hasattr(it, nm):
                delattr(it, nm)
    # 개소 행에 단위 없이 숫자만 적힌 것('9'): 다른 부호의 '3EA X 4F = 12EA' 같은 수량 글자와 같은 행(y)에 있는 맨숫자를 수량으로
    qty_rows = {round(t.cy / h) for it in items for t in getattr(it, "_band", []) if QTY_FORMULA_RE.search(t.text) and
                (lambda m: m.group(2) or m.group(4) or m.group(5))(QTY_FORMULA_RE.search(t.text))}
    for it in items:
        band = getattr(it, "_band", [])
        if it.qty is None and qty_rows:
            bare = [t for t in band if round(t.cy / h) in qty_rows and re.fullmatch(r"\d{1,3}", t.text.strip())]
            if len(bare) == 1:
                it.qty = float(bare[0].text)
                used_q.add(id(bare[0]))
                it.notes.append(f"개소 행의 숫자 '{bare[0].text}' 를 수량으로 읽음 (단위 표기 없음)")
        if hasattr(it, "_band"):
            del it._band
    # 크기 상식 범위: 그림 비례로 추정한 높이가 6m를 넘으면 버린다(칸을 잘못 잡은 것). 끝자리가 5mm 단위가 아니면 치수 합이 어긋난 것일 수 있다.
    for it in items:
        if it.height and it.height > 6000 and any("비례로 높이" in n for n in it.notes):
            it.notes = [n for n in it.notes if "비례로 높이" not in n] + [f"그림 비례로 추정한 높이 {it.height}는 상식 범위를 넘어 버림 → 크기 확인"]
            it.height = None
        for nm, v in (("폭", it.width), ("높이", it.height)):
            if v and v % 5 and not any("글로 적힌 규격" in n for n in it.notes):
                it.notes.append(f"{nm} {v}: 끝자리가 5mm 단위가 아님 → 치수 확인")
    voids = [it.code for it in items if getattr(it, "void", False)]
    if voids:
        sheet.void_codes = sorted(set(getattr(sheet, "void_codes", [])) | set(voids))
        items = [it for it in items if not getattr(it, "void", False)]
    items += _table_rows(sheet, {it.code for it in items if it.width and it.height}, h)
    # 같은 부호 태그가 한 장에 두 번(그림 위 + '위치및 개소' 행) 있는 양식: 크기 있는 쪽을 남기고 수량은 합친다
    # (둘 다 크기가 있고 서로 다르면 둘 다 남겨 pipeline 의 중복 진단에 맡긴다)
    by = {}
    merged = []
    for it in items:
        prev = by.get(it.code)
        if prev is None:
            by[it.code] = it
            merged.append(it)
            continue
        a_full, b_full = bool(prev.width and prev.height), bool(it.width and it.height)
        if a_full and b_full and (prev.width, prev.height) != (it.width, it.height):
            merged.append(it)                 # 진짜 다른 크기 → 그대로 둠
            continue
        keep, drop = (prev, it) if (a_full or not b_full) else (it, prev)
        if keep.qty is None and drop.qty is not None:
            keep.qty = drop.qty
        if not keep.spec_text and getattr(drop, "spec_text", ""):
            keep.spec_text = drop.spec_text
        if getattr(keep, "hw_row", None) is None and getattr(drop, "hw_row", None) is not None:
            keep.hw_row, keep.hw_row_status = drop.hw_row, drop.hw_row_status
            for nm in ("hw_cell", "hw_split_note"):
                if hasattr(drop, nm):
                    setattr(keep, nm, getattr(drop, nm))
        for nm in ("head_qty", "head_qty_issue", "head_loc"):
            if getattr(keep, nm, None) is None and getattr(drop, nm, None) is not None:
                setattr(keep, nm, getattr(drop, nm))
        if keep is it:
            merged[merged.index(prev)] = it
            by[it.code] = it
    items = merged
    # 한 그림에 태그가 둘 붙은 양식('FSD 1' 과 'FSD 1-1' 이 나란히, 그림은 하나): 크기를 못 읽은 쪽이 바로 옆 태그의 크기를 같이 쓴다
    for it in items:
        if it.width and it.height:
            continue
        if getattr(it, "p1_fig", None) or getattr(it, "p1_nocomb", False) or getattr(it, "p2_gap", None):
            continue                          # v28: 그림 밑 부호 칸·벽 구간 확인 칸은 옆 부호 크기를 빌리지 않는다
        tb = getattr(it, "tag_box", None)
        if not tb:
            continue
        cx, cy = (tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2
        near = [o for o in items if o is not it and o.width and o.height and getattr(o, "tag_box", None) and not getattr(o, "p1_nocomb", False)
                and abs((o.tag_box[1] + o.tag_box[3]) / 2 - cy) < h * 1.5
                and 0 < abs((o.tag_box[0] + o.tag_box[2]) / 2 - cx) < h * 7]
        if len(near) == 1:
            o = near[0]
            # 옆 태그의 높이가 '그림 비례 추정'이고 이쪽에는 세로 치수가 실제로 있으면(치수선이 이쪽 태그 밑에 그려짐) 그 치수가 두 부호의 높이다
            own_h = it.height if (it.height and it.height_candidates and not it.width) else None
            if own_h and any("비례로 높이" in n for n in o.notes):
                o.notes = [n for n in o.notes if "비례로 높이" not in n] + [f"세로 치수는 옆 태그 {it.code} 밑에 그려진 {own_h} 를 씀 (그림은 하나)"]
                o.height, o.height_candidates = own_h, list(it.height_candidates)
            it.width, it.height = o.width, o.height
            it.width_candidates, it.height_candidates = list(o.width_candidates), list(o.height_candidates)
            it.notes = [n for n in it.notes if n != "치수 자동인식 실패"]
            it.notes.append(f"옆 태그 {o.code} 와 그림을 같이 씀 → 같은 크기로 봄 (확인 필요)")
    by = {}
    for it in items:
        by.setdefault(it.code, it)

    def _line_qty(t, reach):
        c = [(u.cx, m) for u in sheet.texts if u.angle == 0 and u is not t and abs(u.cy - t.cy) <= h * 0.8 and 0 < u.cx - t.cx <= reach
             and not HARDWARE_RE.search(u.text) for m in [QTY_RE.search(u.text)] if m]
        if not c:
            return None
        used_q.update(id(u) for u in sheet.texts if u.angle == 0 and u is not t and abs(u.cy - t.cy) <= h * 0.8 and u.cx == min(c)[0])
        return float(min(c)[1].group(1) or min(c)[1].group(3))

    for a, b in stacked:
        main = by.get(a[0])
        if main is None or b[0] in by:
            continue
        a_txt = a[4] if a[3] is b[3] else a[3]
        q = _line_qty(a_txt, col_w)
        if q is not None:
            main.qty = q
        it = ScheduleItem(code=b[0], type=b[1], number=b[2], name="", location="", width=main.width, height=main.height,
                          qty=_line_qty(b[3], col_w), frame="", glass="", hardware="", sheet=main.sheet,
                          width_candidates=list(main.width_candidates), height_candidates=list(main.height_candidates))
        it.spec_text = getattr(main, "spec_text", "")
        if getattr(main, "hw_row", None) is not None:
            it.hw_row, it.hw_row_status = main.hw_row, main.hw_row_status
            for nm in ("hw_cell", "hw_split_note"):
                if hasattr(main, nm):
                    setattr(it, nm, getattr(main, nm))
        it.layout, it.region, it.region_sheet = main.layout, main.region, sheet
        it.tag_box = (b[3].x0, b[3].y0, b[3].x1, b[3].y1)
        it.notes.append(f"{main.code} 와 그림을 같이 씀 → 같은 크기로 봄 (확인 필요)")
        items.append(it)
        by[it.code] = it
    # 변형 부호 단서: 그림 옆 '(07a : 600)'(가로 글 = 폭, 세로 글 = 높이), 작은 표 'AW03a : 500' + 같은 줄 '5개소'
    def _near(cands, t):
        return min(cands, key=lambda it: abs((it.tag_box[0] + it.tag_box[2]) / 2 - t.cx) + abs((it.tag_box[1] + it.tag_box[3]) / 2 - t.cy))
    tabled = []
    for t in sheet.texts:
        m = re.fullmatch(r"\s*\(\s*(\d{1,3}[A-Za-z]?)\s*:\s*(\d{3,5})\s*\)\s*", t.text)
        if m:
            cands = [it for it in items if getattr(it, "tag_box", None) and normalize_code(it.type, m.group(1)) == it.code]
            if cands:
                it, v = _near(cands, t), int(m.group(2))
                if t.angle == 0:
                    it.width, it.width_candidates = v, [v]
                else:
                    it.height, it.height_candidates = v, [v]
                it.notes = [n for n in it.notes if "같은 크기로 봄" not in n and n != "치수 자동인식 실패"] + [f"단서 '{t.text.strip()}' 로 {'폭' if t.angle == 0 else '높이'} {v}"]
            continue
        m = re.fullmatch(r"\s*([A-Z]{1,5})\s*-?\s*(\d{1,3}[A-Za-z]?)\s*:\s*(\d{3,5})\s*", t.text) if t.angle == 0 else None
        if m:
            tabled.append((normalize_code(m.group(1), m.group(2)), int(m.group(3)), t, m.group(1)))
    # 작은 표의 숫자가 폭인지 높이인지: 표에 적힌 값이 그림 치수와 같은 부호(기준 부호)를 보고 정한다
    if tabled:
        nw = sum(1 for c, v, _, _ in tabled if c in by and by[c].width == v)
        nh = sum(1 for c, v, _, _ in tabled if c in by and by[c].height == v)
        dim = "height" if nh > nw else "width"
        rows_ = []
        for c, v, t, typ in tabled:
            if c not in by:
                # 표에만 있는 변형 부호(AW21a … AW21r): 접미 글자를 뗀 기준 부호의 그림을 같이 쓰고 표의 값만 바꾼다
                base = by.get(re.sub(r"[A-Z]'?$", "", c))
                if base is None or not re.search(r"\d[A-Z]'?$", c):
                    continue
                it = ScheduleItem(code=c, type=typ, number=c.split("-", 1)[1], name="", location="", width=base.width, height=base.height,
                                  qty=None, frame="", glass="", hardware="", sheet=base.sheet,
                                  width_candidates=list(base.width_candidates), height_candidates=list(base.height_candidates))
                it.spec_text = getattr(base, "spec_text", "")
                it.layout, it.region, it.region_sheet = base.layout, base.region, sheet
                it.tag_box = (t.x0, t.y0, t.x1, t.y1)
                it.notes.append(f"{base.code} 의 변형(옆 표에만 있음): 그림은 {base.code} 것")
                items.append(it)
                by[c] = it
            rows_.append((by[c], v, t))
        for it, v, t in rows_:
            if getattr(it, dim) != v:
                setattr(it, dim, v)
                setattr(it, dim + "_candidates", [v])
                it.notes = [n for n in it.notes if "같은 크기로 봄" not in n and n != "치수 자동인식 실패"] + [f"옆 표 '{t.text.strip()}' 로 {'폭' if dim == 'width' else '높이'} {v}"]
            q = _line_qty(t, h * 14)
            if q is not None and q != it.qty:
                it.notes.append(f"옆 표의 개소 {q:g} 사용" + (f" (부호 줄에는 {it.qty:g})" if it.qty is not None else ""))
                it.qty = q
    # v28: 같은 칸의 다른 머리 부호들이 끝까지 개수를 못 얻었으면 이 부호의 개수는 칸 전체의 공동 개수일 수 있다 → 표시만 (나누지 않음)
    for it in items:
        j = getattr(it, "_joint", None)
        if j is None:
            continue
        del it._joint
        co, txt = j
        others = [o for o in items if o.code in co and o is not it]
        if it.qty is not None and others and all(o.qty is None for o in others):
            it.qty_joint = co
            it.notes.append(f"공동 개수일 수 있음: 한 칸에 부호 {', '.join(co)} 가 같이 있고 개소 '{txt}' 는 한 번만 적힘 "
                            f"→ 부호별로 나눌 근거가 없어 이 부호의 일람표 개수로 쓰지 않음({it.qty:g} 은 칸 전체 값), 확인 필요")
            it.qty = None          # 공동 개수를 한 부호의 수량으로 내지 않는다 (평면도에서 센 값만 쓴다)
    if QTY_ROW_FILL and lines is not None:
        _qty_row_fill(sheet, tags, items, lines, h, used_q)
    return items
