"""부호 태그 기준 범용 창호일람표 파서.

사무소마다 일람표 모양은 달라도 각 칸에는 '번호 위 / 종류 아래' 부호 태그가 하나씩 있다.
1) 태그를 찾고  2) 같은 줄의 표 칸에서 수량("7개소", "/ 14개소")과 사양 글자를 읽고
3) 입면도가 태그 위에 있는지 아래에 있는지(사무소별 배치)를 판정해 그 영역의 치수로 W×H를 정한다.
층별 수량표('계' 열)가 있는 일람표는 기존 schedule.parse_schedule_sheet 결과를 우선한다.
"""
import copy
import re
import statistics
import math
from bisect import bisect_left, bisect_right
from collections import Counter

from .schedule import ScheduleItem, normalize_code, _num, NUM_RE, MARGIN_MAX, MIN_SIZE, NUM1
from . import codeform70 as _cf70
from .tags import floors_from_title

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
                "F", "H", "L", "R", "EV", "PS", "DA", "TV", "MDF", "NONE", "VOID", "VIOD", "EQ", "HEAD", "JAMB", "SILL"}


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
# v46 (3) (2026-12-09, 마리아동탄 일람표: 수량을 '수 량'/'합 계' 라벨 칸 오른쪽에 단위 없는 숫자로 적는 양식, 검토자 검토 2026-12-09)
LABEL_QTY = True       # 이 부호 머리 줄의 '수량'·'합계' 라벨 바로 오른쪽 값 칸에 정수 하나만 있으면 비교 전용 일람표 개수(it.label_qty)로 읽는다. 수량 결정에는 쓰지 않는다
LABEL_QTY_RE = re.compile(r"^(수량|합계)$")
LABEL_NUM_RE = re.compile(r"^\s*(\d{1,4})\s*$")
LABEL_UNIT_RE = re.compile(r"^\s*(?:개\s*소|EA|개|틀|SET)\s*$", re.I)      # '짝'·'조'는 틀 수와 다를 수 있어 뺌
# v46 (4) (2026-12-09, 마리아동탄 일람표: 부모 칸 그림 옆 작은 표 '4 / FSD | 넓 이 2400 | 수 량 1', '4-1 / FSD | 넓 이 3000 | 수 량 2', 검토자 검토 2026-12-09)
MINI_TABLE = True      # 부모 칸 안 작은 표(번호/종류 | 넓이 | 수량)의 행·열 대응이 분명할 때만 변형 부호의 폭·비교 전용 개수를 읽는다. 높이는 공통 그림 하나의 높이가 정해질 때만 물려준다
MINI_NUM_RE = re.compile(r"^\s*(\d{1,3}(?:-\d{1,2})?)\s*$")
MINI_W_RE = re.compile(r"^\s*(\d{3,5})\s*$")
PAREN_DIM_RE = re.compile(r"^\s*(\d{1,2},?\d{3}|\d{3})\s*\(\s*(\d{1,2},?\d{3}|\d{3})\s*\)\s*$")


def _mini_tables(sheet, tags, h):
    """v46 (4): 칸 안 작은 표. 한 행 = 위 줄 [번호 | '넓 이' | '수 량'] + 아래 줄 [종류 | 넓이 값 | 수량 값].
    행으로 받는 조건(하나라도 어긋나면 그 행은 버린다 — 행·열 대응이 분명할 때만):
      - '넓이' 라벨 같은 줄 오른쪽 8줄 안에 '수량' 라벨이 하나, 왼쪽 6줄 안에 번호 글('4', '4-1')이 하나
      - 번호 바로 아래(1.5~5줄) 같은 열에 종류 글(FSD)이 하나, 그 줄에서 '넓이' 열 바로 아래 정수(3~5자리) 하나, '수량' 열 바로 아래 정수 하나
    같은 종류·같은 부모 번호의 행이 같은 열(번호 x)에 8줄 간격 안으로 이어지면 한 표로 묶는다.
    반환 [{'base': 부모 부호, 'rows': [{'code','typ','num','w','q','texts':(번호,종류,넓이값,수량값), 'raw'}], 'box': (x0,y0,x1,y1)}]"""
    tx = [t for t in sheet.texts if t.angle == 0 and t.text]
    def nz(t):
        return re.sub(r"\s", "", t.text)
    rows = []
    for L in tx:
        if nz(L) != "넓이":
            continue
        same = [u for u in tx if u is not L and abs(u.cy - L.cy) <= h * 0.8]
        R = [u for u in same if nz(u) == "수량" and 0 < u.x0 - L.x1 <= h * 8]
        N = [u for u in same if MINI_NUM_RE.match(u.text) and 0 <= L.x0 - u.x1 <= h * 6]
        if len(R) != 1 or len(N) != 1:
            continue
        R, N = R[0], N[0]
        T = [u for u in tx if TYPE_RE.match(u.text.strip()) and abs(u.cx - N.cx) <= h * 1.5 and h * 1.5 <= u.cy - N.cy <= h * 5]
        if len(T) != 1:
            continue
        T = T[0]
        W = [u for u in tx if abs(u.cy - T.cy) <= h * 0.8 and abs(u.cx - L.cx) <= h * 1.5 and u is not T]
        Q = [u for u in tx if abs(u.cy - T.cy) <= h * 0.8 and abs(u.cx - R.cx) <= h * 1.5 and u is not T]
        if len(W) != 1 or len(Q) != 1 or not MINI_W_RE.match(W[0].text) or not LABEL_NUM_RE.match(Q[0].text):
            continue
        typ, num = T.text.strip(), N.text.strip()
        rows.append({"code": normalize_code(typ, num), "typ": typ, "num": num, "base": normalize_code(typ, num.split("-")[0]),
                     "w": int(W[0].text.strip()), "q": float(Q[0].text.strip()), "texts": (N, T, W[0], Q[0]),
                     "raw": f"'{num} / {typ} | 넓 이 {W[0].text.strip()} | 수 량 {Q[0].text.strip()}'"})
    tables = []
    for r in sorted(rows, key=lambda r: r["texts"][0].cy):
        N = r["texts"][0]
        for tb in tables:
            last = tb["rows"][-1]["texts"]
            if tb["base"] == r["base"] and abs(last[0].cx - N.cx) <= h * 2 and 0 < N.cy - last[1].cy <= h * 8:
                tb["rows"].append(r)
                break
        else:
            tables.append({"base": r["base"], "rows": [r]})
    out = []
    for tb in tables:
        codes = [r["code"] for r in tb["rows"]]
        if len(set(codes)) != len(codes):
            continue                    # 같은 부호가 표에 두 번 → 대응이 분명하지 않다
        if not any(r["code"] != tb["base"] for r in tb["rows"]):
            continue                    # 변형 행이 없는 표는 이 규칙의 대상이 아니다
        ts = [t for r in tb["rows"] for t in r["texts"]]
        tb["box"] = (min(t.x0 for t in ts), min(t.y0 for t in ts), max(t.x1 for t in ts), max(t.y1 for t in ts))
        out.append(tb)
    return out


def _mini_leaf(tb, rows, parent, sheet, h):
    """v70: 작은 표의 '넓이'가 전체 폭이 아니라 문짝 폭인 표. 전체 치수 A(A') 아래 이어진 부분 치수 a(a') 들이 있고, 합이 괄호 앞 값끼리도 괄호 값끼리도
    전체와 같으며, 부모 행 넓이가 부분 치수 하나와 같고 변형 넓이가 그 부분 치수의 괄호 값일 때만. {부호: 전체 폭} 또는 None"""
    reg, pr = getattr(parent, "region", None), rows.get(parent.code)
    if not reg or not pr or not parent.width or pr["w"] >= parent.width or len(rows) != 2:
        return None
    ds = []
    for d in getattr(sheet, "dims", None) or ():
        if d["o"] != "h" or not (reg[0] - h <= d["tx"] <= reg[2] + h and reg[1] - h * 4 <= d["ty"] <= reg[3] + h):
            continue
        v, alt = round(d["val"]), set()
        for t in sheet.texts:
            m = PAREN_DIM_RE.match(t.text or "")
            if m and t.angle == 0 and abs(t.cx - d["tx"]) <= h * 4 and abs(t.cy - d["ty"]) <= h and int(m.group(1).replace(",", "")) == v:
                alt.add(int(m.group(2).replace(",", "")))
        if len(alt) < 2:
            ds.append((v, alt.pop() if alt else None, d["span"], d["ty"]))
    other = next(r for r in tb["rows"] if r["code"] != parent.code)
    wide = set()
    for v, a, (x0, x1), y in ds:
        if v != parent.width or a is None:
            continue
        for ty in {q[3] for q in ds if abs(q[3] - y) > h * 0.3}:
            pt = sorted({(q[2][0], q[2][1], q[0], q[1]) for q in ds if abs(q[3] - ty) <= h * 0.3 and q[2][0] >= x0 - h * 0.1 and q[2][1] <= x1 + h * 0.1},
                        key=lambda q: (q[0], q[1], q[2], q[3] or 0))
            joined = all(abs(e - b) <= h * 0.5 for e, b in zip([x0] + [q[1] for q in pt], [q[0] for q in pt] + [x1]))      # 겹침·틈 없이 전체를 채움
            if len(pt) >= 2 and joined and sum(q[2] for q in pt) == v and sum(q[3] or q[2] for q in pt) == a and [q[3] for q in pt if q[2] == pr["w"]] == [other["w"]]:
                wide.add(a)
    return {parent.code: parent.width, other["code"]: wide.pop()} if len(wide) == 1 else None


def _apply_mini_table(tb, parent, sheet, h):
    """v46 (4): 작은 표 하나를 부모 부호(parent, 그림 칸의 주인)에 적용하고 변형 부호 항목들을 만들어 돌려준다.
    폭·높이·개수를 따로 판정한다. 개수는 비교 전용(label_qty)."""
    reg = getattr(parent, "region", None)
    made = []
    rows = {r["code"]: r for r in tb["rows"]}
    # 부모 그림의 전체 폭 치수 글에 괄호 값('2400(3000)')이 있으면 변형 폭으로 적은 것 → 표 값과 대조
    paren = []
    if reg and getattr(sheet, "dims", None) and parent.width:
        for d in sheet.dims:
            if d["o"] != "h" or round(d["val"]) != parent.width or not (reg[0] - h <= d["tx"] <= reg[2] + h and reg[1] - h * 4 <= d["ty"] <= reg[3] + h):
                continue
            for t in sheet.texts:
                m = PAREN_DIM_RE.match(t.text or "")
                if m and t.angle == 0 and abs(t.cx - d["tx"]) <= h * 4 and abs(t.cy - d["ty"]) <= h * 2 and int(m.group(1).replace(",", "")) == parent.width:
                    paren.append(int(m.group(2).replace(",", "")))
    paren = sorted(set(paren))
    leaf = _mini_leaf(tb, rows, parent, sheet, h) if _sched_rule(sheet, "작은표문짝폭", False) else None      # v70: {부호: 전체 폭} 또는 None
    # 높이를 물려줄 수 있는지: 부모 칸 그림 하나의 높이가 정해졌을 때만
    h_ok, h_why = True, []
    if not parent.height:
        h_ok, h_why = False, ["부모 그림 높이를 못 읽음"]
    for nm, why in (("p1_fig", "그림 밑 부호 양식"), ("p2_gap", "벽 구간 확인 칸"), ("level_ext", "층 레벨 선으로 늘린 칸"), ("stepped", "계단 모양 커튼월")):
        if getattr(parent, nm, None):
            h_ok = False
            h_why.append(why)
    if any(("조각" in n) or ("비례로 높이" in n) or ("높이 비움" in n) for n in parent.notes):
        h_ok = False
        h_why.append("부모 높이가 조각 합·비례 추정·비움 표시가 붙은 값")
    if reg and h_ok:
        vpar = [t for t in sheet.texts if t.angle != 0 and PAREN_DIM_RE.match(t.text or "") and reg[0] - h * 2 <= t.cx <= reg[2] and reg[1] <= t.cy <= reg[3]]
        if vpar:
            h_ok = False
            h_why.append("세로 치수에 괄호 값(" + ", ".join(t.text.strip() for t in vpar) + ")이 있어 행마다 높이가 다를 수 있음")
    # 부모 줄
    pr = rows.get(parent.code)
    head = (getattr(parent, "label_qty", None), getattr(parent, "label_qty_raw", None))
    tsum = sum(r["q"] for r in tb["rows"])
    if pr is not None:
        tw = pr["w"]
        if leaf:
            parent.notes.append(f"작은 표 {pr['raw']} 의 넓이 {tw:,} 는 문짝 폭(그림의 부분 치수와 같음): 전체 폭은 그림 치수 {parent.width:,}")
        elif parent.width and parent.width != tw:
            parent.notes.append(f"작은 표 {pr['raw']} 의 넓이 {tw:,} 와 그림 치수 {parent.width:,} 가 다름 → 폭 비움(두 값 표시), 도면 확인 필요")
            parent.width_candidates = sorted({parent.width, tw})
            parent.width = None
            parent.mini_conflict = True
        elif not parent.width:
            parent.width, parent.width_candidates = tw, [tw]
            parent.notes = [n for n in parent.notes if n != "치수 자동인식 실패"] + [f"폭은 작은 표 {pr['raw']} 의 넓이 {tw:,}"]
        else:
            parent.notes.append(f"작은 표 {pr['raw']} 의 넓이와 그림 치수가 같음")
        parent.label_qty, parent.label_qty_raw = pr["q"], f"작은 표 {pr['raw']}"
    elif head[0] is not None:
        parent.label_qty = parent.label_qty_raw = None
        parent.notes.append(f"일람표 {head[1]} 는 작은 표의 변형 부호({', '.join(rows)})까지 합친 개수일 수 있음 → 일람표 개수로 읽지 않음({parent.code} 개수는 확인)")
    if head[0] is not None and pr is not None:
        if head[0] == tsum:
            parent.notes.append(f"일람표 머리 {head[1]} = 작은 표 수량 합 " + "+".join(f"{r['q']:g}" for r in tb["rows"]))
        else:
            parent.notes.append(f"일람표 머리 {head[1]} 와 작은 표 수량 합 {tsum:g}(" + "+".join(f"{r['code']} {r['q']:g}" for r in tb["rows"])
                                + ") 이 다름 → 부모 줄 개수는 작은 표 값, 확인")
    for r in tb["rows"]:
        if r["code"] == parent.code:
            continue
        N = r["texts"][0]
        w, wc, notes = r["w"], [r["w"]], [f"{parent.code} 칸 안 작은 표 {r['raw']} 의 변형 부호: 그림은 {parent.code} 것"]
        if leaf:
            w, wc = leaf[r["code"]], [leaf[r["code"]]]
            notes.append(f"폭 {w:,} 는 그림 전체 폭 치수의 괄호 값(작은 표 넓이 {r['w']:,} 는 문짝 폭)")
        elif paren and r["w"] not in paren:
            notes.append(f"작은 표 넓이 {r['w']:,} 와 그림 치수 괄호 값 {', '.join(f'{v:,}' for v in paren)} 가 다름 → 폭 비움(두 값 표시), 도면 확인 필요")
            wc, w = sorted(set(paren) | {r["w"]}), None
        elif paren:
            notes.append(f"폭 {r['w']:,} 는 작은 표 넓이(그림 치수 괄호 값과 같음)")
        else:
            notes.append(f"폭 {r['w']:,} 는 작은 표 넓이(그림에는 이 부호의 치수 표시 없음)")
            if getattr(parent, "mini_conflict", False):
                notes.append(f"부모 {parent.code} 의 표 넓이와 그림 치수가 서로 달라 이 부호 폭도 확인 필요")
        hgt, hc = (parent.height, list(parent.height_candidates)) if h_ok else (None, [])
        if h_ok:
            notes.append(f"높이 {parent.height:,} 는 {parent.code} 그림(칸에 그림 하나)의 높이를 물려받음")
        else:
            notes.append("높이 비움: " + "; ".join(h_why) + " → 확인 필요")
        it = ScheduleItem(code=r["code"], type=r["typ"], number=r["num"], name="", location="", width=w, height=hgt,
                          qty=None, frame="", glass="", hardware="", sheet=parent.sheet,
                          width_candidates=wc, height_candidates=hc)
        it.spec_text = getattr(parent, "spec_text", "")
        if getattr(parent, "hw_row", None) is not None:
            it.hw_row, it.hw_row_status = parent.hw_row, parent.hw_row_status
            for nm in ("hw_cell", "hw_split_note"):
                if hasattr(parent, nm):
                    setattr(it, nm, getattr(parent, nm))
        it.layout, it.region, it.region_sheet = getattr(parent, "layout", None), reg, sheet
        it.tag_box = (min(N.x0, r["texts"][1].x0), N.y0, max(N.x1, r["texts"][1].x1), r["texts"][1].y1)
        it.label_qty, it.label_qty_raw = r["q"], f"작은 표 {r['raw']}"
        it.mini_parent = parent.code
        it.notes += notes
        made.append(it)
    return made


def _label_qty(sheet, tg, tags, left, right, top, bottom, h):
    """v46 (3): 부호 tg 의 머리 줄(번호·종류 글과 같은 높이)에서 '수량'/'합계' 라벨과 그 바로 오른쪽 값 칸의 맨숫자.
    반환 (값 또는 None, 표시할 글 또는 None). 값은 다음이 모두 맞을 때만:
      - 공백을 지운 라벨이 '수량'·'합계' 이고 이 부호 칸(left~right) 안, 번호/종류 글 오른쪽, 같은 줄(±0.8줄)에 하나뿐
      - 라벨 바로 오른쪽(같은 줄, 라벨 끝에서 8줄 안, 칸 안)의 글이 하나뿐이고 그 글이 정수 하나
      - 이 칸(그림 칸 + 머리 줄)에 다른 부호의 태그가 없다(있으면 여러 부호의 총계일 수 있음 → 값 없이 표시)"""
    code, typ, num, tt, nt = tg
    ys = (tt.cy, nt.cy)
    xl = max(tt.x1, nt.x1)
    labs = [t for t in sheet.texts if t.angle == 0 and LABEL_QTY_RE.match(re.sub(r"\s", "", t.text or ""))
            and t.x0 >= xl and left <= t.cx <= right and min(abs(t.cy - y) for y in ys) <= h * 0.8]
    if not labs:
        return None, None
    if len(labs) > 1:
        return None, "일람표 머리 줄에 수량 라벨이 여럿(" + ", ".join(f"'{t.text.strip()}'" for t in labs) + ") → 일람표 개수로 읽지 않음, 확인"
    lab = labs[0]
    line = sorted([u for u in sheet.texts if u is not lab and u.angle == 0 and abs(u.cy - lab.cy) <= h * 0.6
                   and u.x0 >= lab.x1 - h * 0.2 and u.cx <= right], key=lambda u: u.x0)
    if not line:
        return None, None
    v = line[0]
    raw = f"'{lab.text.strip()} {' '.join(u.text.strip() for u in line)}'"
    if v.x0 - lab.x1 > h * 8:
        return None, None
    if len(line) == 2 and (getattr(sheet, "sched_rules", None) or {}).get("수량개소단위") and line[1].x0 - v.x1 <= h * 4 and LABEL_UNIT_RE.match(line[1].text or ""):
        line = line[:1]                     # v68: '수량 | 7 | 개소' 처럼 단위가 따로 적힌 것
    m = LABEL_NUM_RE.match(v.text or "")
    if not m or len(line) > 1:
        return None, f"일람표 {raw}: 라벨 옆 값이 정수 하나가 아님 → 일람표 개수로 읽지 않음, 확인"
    ylo, yhi = min(top, min(ys) - h), max(bottom, max(ys) + h)
    others = sorted({o[0] for o in tags if o[0] != code and left <= o[3].cx <= right and ylo <= o[3].cy <= yhi})
    if others:
        return None, (f"일람표 {raw} 는 이 칸의 다른 부호({', '.join(others)})까지 합친 개수일 수 있음 → 일람표 개수로 읽지 않음"
                      f"({code} 개수는 확인)")
    return float(m.group(1)), raw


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


def _fig_box(lines, dims, fg, y_lim, h, deep=False):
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
    if deep:            # v70: 가까운 가로선이 바닥선이면 그 위의 선에서 옆변·윗변이 있는 첫 틀을 아랫변으로
        hy, vx, sub = sorted(lines.h), sorted(lines.v), copy.copy(lines)
        hk, vk = [q[0] for q in hy], [q[0] for q in vx]
        near = lambda q, k, c: q[bisect_left(k, c - tol * 2 - 1e-6):bisect_right(k, c + tol * 2 + 1e-6)]
        for yb in sorted({y for y, a, b in lines.h if y_lim + tol * 2 < y < ty0 and ty0 - y <= h * 10 and b > tx0 and a < tx1 and b - a >= h * 2}, reverse=True):
            shut = []
            for X0, X1 in [iv for iv in merged([(a, b) for y, a, b in near(hy, hk, yb) if abs(y - yb) <= tol * 2]) if iv[1] > tx0 and iv[0] < tx1 and iv[1] - iv[0] >= h * 2]:
                tops = []
                for xe in (X0, X1):
                    top, col = yb, [q for q in near(vx, vk, xe) if abs(q[0] - xe) <= tol * 2]
                    while True:
                        nx = [a for x, a, b in col if abs(b - top) <= tol * 2 and a < top - tol]
                        if not nx:
                            break
                        top = min(nx)
                    tops.append(top)
                sub.h = near(hy, hk, tops[0])
                if abs(tops[0] - tops[1]) <= tol * 2 and tops[0] < yb - h and sub.h_full(X0, X1, tops[0] - tol * 2, tops[0] + tol * 2, cover=0.8):
                    shut.append((X0, tops[0], X1, yb))
            if shut:
                found.append(("below", shut[0], "") if len(shut) == 1 else ("below", None, f"그림 아랫변 후보 {len(shut)}개"))
                break
    elif hb:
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


def _level_ext(c, tg, tags, sheet, lines, h, y_max, near, paired=False, sect_ok=False, rule_split=False, head_band=False):
    """v36 LEVEL_LINE_EXT: 아래쪽(below) 그림 칸 c 의 끝 괘선이 층 레벨 선이면 칸을 레벨 선 사슬의 끝까지 늘린다.
    조건(모두 도면 근거):
      - 칸 끝 선부터 칸 폭 전체를 가로지르는 가로선(괘선과 같은 조건)이 끊김 없이 2개 이상 이어지고, 각 선 바로 위에 서로 다른 층 레벨 글이 있다
      - 늘려서 지우는 경계선(사슬의 마지막 선을 뺀 것) 중 하나 이상, 그리고 사슬 중간 선은 모두 칸 안쪽의 세로선(창틀)이 가로질러 이어진다
      - 사슬 마지막 선(새 칸 끝)은 그 아래로 창틀 세로선·세로 치수가 이어지지 않는다
      - 늘린 구간 안에 다른 부호 글·층별 수량표 머리·긴 글(속성 행)이 없고, 새 칸 끝 가까이(먼 쪽 가장자리)에 다른 부호 글이 없다
    v56 보완(L현장 CAW-1, 기본 꺼짐 — 호출하는 쪽이 rules '일람표칸' 스위치로 켠다):
      paired: 새 칸 끝선 관통 검사에서 짝지은 세로선(창틀: 간격 h*1.5 안, 위·아래 끝 차 h 안)만 관통으로 본다(문 이름 지시선 홑선 1개는 창틀이 아님)
      sect_ok: 늘린 구간 안 8자 넘는 글 중 그림 속 단면 자재 표기(`200X60 A.L BAR`: 숫자×숫자 + 짧은 영문, 한글 없음)는 속성 행으로 보지 않는다
      rule_split: 새 칸 끝 아래의 다른 부호는 그 사이에 칸 폭 전체 가로 괘선(행 구분)이 있으면 다음 행 부호로 보아 막지 않는다(늘린 구간 안 부호는 그대로 막음)
      head_band: 늘리기에 성공했고 원래 위끝 선에 층 레벨 글이 붙어 있으며, 그 바로 위 괘선(부호 글자 아래)까지 사이에 다른 부호 없이
                 가로 치수와 숫자·레벨 글만 있으면 그 치수 띠를 칸에 넣는다(위끝만 바꿈, 사양 글 범위 lvl_b0 는 그대로)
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

    def crossed_paired(y):
        """v56: y 를 가로지르는 세로선 중 짝(간격 0 < dx <= h*1.5, 위·아래 끝 차 각각 h 이하)이 있는 선이 있으면 True."""
        cr = [(x, a, b) for x, a, b in inner_v if a < y - h and b > y + h]
        return any(0 < abs(x2 - x) <= h * 1.5 and abs(a2 - a) <= h and abs(b2 - b) <= h
                   for x, a, b in cr for x2, a2, b2 in inner_v)
    if not all(crossed(y) for y in chain[1:-1]) or not any(crossed(y) for y in chain[:-1]):
        return c, None
    if (crossed_paired(nb) if paired else crossed(nb)):
        return c, None
    if any(d["o"] == "v" and l <= d.get("px", d["tx"]) <= r and d["span"][0] < nb - h and d["span"][1] > nb + h
           for d in (getattr(sheet, "dims", None) or [])):
        return c, None
    split_ok = []
    for o in tags:
        if o is tg or o[0] == code:
            continue
        for tx in (o[3], o[4]):
            if l - h <= tx.cx <= r + h and b0 - h < tx.cy <= nb + near:
                if rule_split and tx.cy > nb + tol * 2:
                    # v56: 새 칸 끝(nb) 아래의 부호 — nb 선 자체가 아닌 행 구분 괘선이 부호 윗변과의 사이에 있으면 다음 행 부호
                    o_top = min(o[3].y0, o[4].y0) - tol * 2
                    if any(nb + tol * 2 < y < o_top for y in lines.h_full(l, r, nb + tol * 2, o_top, touch=True)):
                        split_ok.append(o[0])
                        continue
                return c, None
    ext_t = [t for t in sheet.texts if l < t.cx < r and b0 < t.cy < nb]
    sect_n = 0
    for t in ext_t:
        s = re.sub(r"\s", "", t.text or "")
        if HEAD_TOTAL_RE.match(s):
            return c, None
        if t.angle == 0 and head_floor_key(s) and LEVEL_LABEL_RE.fullmatch(s) is None \
                and sum(1 for u in ext_t if u.angle == 0 and abs(u.cy - t.cy) <= h * 0.6 and head_floor_key(u.text)) >= 3:
            return c, None
        if len(s) > 8 and not NUM_RE.match(t.text) and not LEVEL_LABEL_RE.fullmatch(s):
            if sect_ok and SECT_NOTE_RE.match((t.text or "").strip()):
                sect_n += 1
                continue
            return c, None
    tri = sum(1 for y in chain if _level_triangle(sheet, y, l, r, tol, h) is not None)
    note = (f"그림 칸 안의 층 레벨 선 {len(chain)}개({' / '.join(names)}, 레벨 삼각형 {tri}개)를 창틀 세로선이 가로질러 이어짐 → "
            f"칸 끝 괘선이 아니라 그림 속 선으로 보고 칸을 {nb - b0:,.0f} 늘림(마지막 레벨 선 아래로는 창틀·치수가 없음)")
    if paired:
        note += "; 끝선 관통은 짝지은 창틀 세로선만 봄(지시선 홑선 제외)"
    if sect_n:
        note += f"; 칸 안 단면 자재 표기 {sect_n}개(예: 200X60 A.L BAR)는 속성 행이 아님"
    if split_ok:
        note += f"; 끝선 아래 부호 {', '.join(sorted(set(split_ok)))} 는 행 구분 괘선 너머 다음 행"
    if head_band and _level_label(sheet, t0, l, r, h):
        # v56: 위끝 선(지붕 F.L 등) 바로 위의 머리 치수 띠(총폭·날개 폭)를 칸에 넣는다
        tag_bot = max(tg[3].y1, tg[4].y1)
        ups = [y for y in lines.h_full(l, r, tag_bot, t0 - tol * 2, touch=True) if tag_bot < y < t0 - tol * 2]
        if ups:
            yh = max(ups)
            band_t = [t for t in sheet.texts if l < t.cx < r and yh < t.cy < t0 and (t.text or "").strip()]
            has_h = any(d["o"] == "h" and l <= d["tx"] <= r and yh < d["ty"] < t0 for d in (getattr(sheet, "dims", None) or []))
            other = any(o is not tg and l - h <= tx.cx <= r + h and yh - tol < tx.cy < t0 for o in tags for tx in (o[3], o[4]))

            def _band_ok(t):
                s = re.sub(r"\s", "", t.text or "")
                return bool(NUM_RE.match(s) or LEVEL_LABEL_RE.fullmatch(s) or (sect_ok and SECT_NOTE_RE.match(t.text.strip())))
            if has_h and not other and all(_band_ok(t) for t in band_t):
                note += f"; 위끝 레벨 선 위 머리 치수 띠({t0 - yh:,.0f})를 칸에 넣음(위 괘선까지, 가로 치수·숫자·레벨 글뿐)"
                t0 = yh
    return (l, t0, r, nb), note


# v56 (2026-12-16): 그림 속 단면 자재 표기 '200X60 A.L BAR' (숫자×숫자 + 짧은 영문 자재명, 한글 없음)
SECT_NOTE_RE = re.compile(r"^\d{2,4}\s*[xX×*]\s*\d{2,4}\s*[A-Za-z.\-/\s]{1,14}$")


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

# v55 (2026-12-16, 일람표 칸 경계·치수 누락 5건, 검토자 검토 '검토_2026-12-16_v55_일람표칸치수')
EMPTY_CELL_SKIP = True        # 1단계(AD현장 AW-21): 완전히 빈 첫 칸(글자·치수·원본 선분 교차 0)이면 바로 다음 칸 1개 확인
SIDE_COL_CLAMP = True         # 2단계(G현장234 CW-2): 오른쪽 확장으로 옆 열 부호만 걸리면 세로 자르기 대신 가로 경계 복원
NARROW_CELL_RATIO = 0.55      # 3단계(L현장 AW-17): 창틀 세로선 오인 좁은 칸 구제 비율 상한(기존 0.35 → 0.55, 0.35~0.55 구간은 창틀 맞닿음 필수)
MULLION_EXACT_X = True        # 4단계(Q현장 CW-1): 창틀 세로선 짝짓기를 앞뒤 8개가 아니라 실제 창틀 두께 거리(160mm) 안 전부 탐색
BELOW_GAP_TX_FALLBACK = True  # 5단계(AD현장 AD-19): 문 후보 경로에서 px 묶기 실패 시 치수선 줄 위치(tx)로 보완(창 확정 높이는 미적용)

# v56 (2026-12-16, 보류 2건, PLAN_v56.md · 오퍼스 사전 점검 docs/검토_오퍼스_2026-12-16_v56_사전협의.md). rules '일람표칸' 스위치로 하나씩 끈다
INNER_SUB_TAG = True   # 1단계(O현장 AW-11A): '그림 위' 양식에서 한 칸 위쪽 치수 줄 높이에 띄워 적은 보조 부호 → 행으로 세지 않고 칸을 좌우로 나눔
LEVEL_V56 = True       # 2단계(L현장 CAW-1): 층 레벨 선 칸 늘리기 보완(짝선·단면 표기·아래 행 괘선·머리 치수 띠) + 날개 치수 조각 + 계단 모양 높이 유지


def _inner_sub_tags(tags, rows, cells, lines, sheet, h, skip_ids, sheet_layout, col_bounds, y0):
    """v56 1단계(O현장 AW-11A): '그림 위' 양식에서 한 칸 안에 그림이 둘이고, 오른쪽 그림의 부호만 위쪽 치수 줄 높이에 띄워 적은 것.
    조건(모두):
      - 부호 tg 의 방향이 above 이고 above 표 칸이 없으며, 기본 above 높이(윗줄 부호 아래 ~ 부호 글자 위)가 h*8 미만(찌그러진 칸)
      - 바로 아래 줄의 머리 부호(parent) 열 안(parent 글자 오른쪽 h*3 너머 ~ 그 열 오른쪽 끝 h*3 안)에 있다
      - parent 열 폭 90% 이상을 덮는 괘선 중 tg 바로 위 괘선(top_rule)과 바로 아래 괘선(low_rule) 사이가 한 칸이고, parent 부호는 low_rule 아래
      - 그 칸의 가로 치수를 덩어리로 묶었을 때 tg 위·오른쪽 덩어리와 그 왼쪽 덩어리가 갈리고(틈 split_x),
        오른쪽 영역에 가로·세로 치수가 모두 있으며 왼쪽 영역에도 치수가 있다. 오른쪽 영역(split_x~열 끝)을 가로지르는 괘선이 tg 아래 그림 안에 없다
    반환 {id(tg): {"sub", "parent", "split", "top", "bottom", "right"}}."""
    out = {}
    dims_ = getattr(sheet, "dims", None) or ()
    tol = lines.tol
    for ri, row in enumerate(rows[:-1]):
        nrow = rows[ri + 1]
        for tg in row[1]:
            if id(tg) in skip_ids:
                continue
            code, typ, num, tt, nt = tg
            got = cells.get(id(tg), {})
            na, nb_ = got.get("above", (None, 0))[1], got.get("below", (None, 0))[1]
            layout = "above" if (na and not nb_) else "below" if (nb_ and not na) else sheet_layout
            if layout != "above" or got.get("above", (None, 0))[0] is not None:
                continue
            left, right = col_bounds(tg, row)
            prev = [r[0] for r in rows[:ri] if any(col_bounds(o, r)[0] <= tt.cx <= col_bounds(o, r)[1] or left <= o[3].cx <= right for o in r[1])]
            top0 = (max(prev) + h * 6) if prev else y0
            if (tt.cy - h * 1.2) - top0 >= h * 8:
                continue
            tg_x0, tg_y0, tg_y1 = min(tt.x0, nt.x0), min(tt.y0, nt.y0), max(tt.y1, nt.y1)
            par = None
            for o in nrow[1]:
                if o is tg or id(o) in skip_ids or o[0] == code:
                    continue
                pl, pr = col_bounds(o, nrow)
                if max(o[3].x1, o[4].x1) + h * 3 < tg_x0 < pr + h * 0.5 - h * 3:
                    par = (o, pl, pr)
                    break
            if par is None:
                continue
            o, pl, pr = par
            o_y0 = min(o[3].y0, o[4].y0)
            ups = [y for y in lines.h_full(pl, pr, -float("inf"), tg_y0 - tol, cover=0.9) if y < tg_y0 - tol]
            downs = [y for y in lines.h_full(pl, pr, tg_y1 + tol, o_y0 - tol, cover=0.9) if tg_y1 + tol < y < o_y0 - tol]
            if not ups or not downs:
                continue
            top_rule, low_rule = max(ups), min(downs)
            if prev and top_rule <= max(prev):
                continue
            if low_rule - top_rule < h * 8:
                continue
            hs = [d for d in dims_ if d["o"] == "h" and d["val"] >= MIN_SIZE and d["span"][0] >= pl - h and d["span"][1] <= pr + h
                  and top_rule < d["ty"] < low_rule]
            clusters = []
            for d in sorted(hs, key=lambda d: d["span"][0]):
                if clusters and d["span"][0] < clusters[-1][1] - h * 0.5:
                    clusters[-1][1] = max(clusters[-1][1], d["span"][1])
                else:
                    clusters.append([d["span"][0], d["span"][1]])
            k = next((i for i, cl in enumerate(clusters) if cl[1] >= tg_x0), None)
            if k is None or k == 0 or not (clusters[k - 1][1] < tg_x0) or len(clusters) - k != 1:
                continue          # 틈 오른쪽 그림(가로 치수 덩어리)이 정확히 하나일 때만
            split_x = (clusters[k - 1][1] + clusters[k][0]) / 2.0
            if not (max(o[3].cx, o[4].cx) < split_x):
                continue

            def _vin(d, xa, xb):
                x = d.get("px", d["tx"])
                a, b = d["span"]
                return d["o"] == "v" and d["val"] >= MIN_SIZE and xa <= x <= xb and min(b, low_rule) - max(a, top_rule) >= 0.5 * (b - a)
            r_h = any(d["span"][0] >= split_x for d in hs)
            r_v = any(_vin(d, split_x, pr) for d in dims_)
            l_any = any(d["span"][1] <= split_x for d in hs) or any(_vin(d, pl - h * 4, split_x) for d in dims_)
            if not (r_h and r_v and l_any):
                continue
            # 오른쪽 영역만 가로지르는 괘선(그 그림을 따로 가른 칸)이 부호 아래 그림 안에 있으면 별도 칸이다
            fig_bot = max([d["span"][1] for d in dims_ if _vin(d, split_x, pr)] or [low_rule])
            if [y for y in lines.h_full(split_x, pr, tg_y1 + tol, min(fig_bot, low_rule) - tol, cover=0.9)
                    if tg_y1 + tol < y < min(fig_bot, low_rule) - tol]:
                continue
            out[id(tg)] = {"sub": tg, "parent": o, "split": split_x, "top": top_rule + tol, "bottom": low_rule - tol, "right": pr}
    # 한 머리 부호에 보조 부호가 둘 이상이면(영역이 겹칠 수 있음) 가르지 않는다
    par_n = Counter(id(v["parent"]) for v in out.values())
    return {k: v for k, v in out.items() if par_n[id(v["parent"])] == 1}


SUB_SPEC_RE = re.compile(r"유리|GLASS|BAR|THK|프레임|FRAME|AL-|STS|복층", re.I)
SUB_QT = r"\s*[*※]?\s*(\d{1,3})\s*(개소|EA|ea|개)\s*"


def _inner_sub_items(items, sub_info, item_of, sheet, lines, h, used_q, door_gap_tx):
    """v56 1단계: _inner_sub_tags 가 가른 보조 부호마다 ScheduleItem 을 만들어 머리 부호 줄 바로 앞에 넣는다.
    - 크기: 자기 영역(틈 오른쪽 ~ 열 끝, 위 괘선 ~ 아래 괘선)의 치수로 읽는다. 머리 부호의 '개구부' 글 규격(ww×hh)은
      자기 그림에 ww 가로 치수와 hh 세로 치수가 실제로 둘 다 있고 읽은 크기와 여유 치수(60mm) 안일 때만 쓴다(옮겨 적지 않음).
    - 개수: 아직 아무 부호도 읽지 않은 개소 글 중 자기 영역 안에서 부호에 가장 가까운 것.
    - 사양: 자기 아래에 사양 행(유리·바 글)이 따로 없을 때만 머리 부호의 사양을 같이 쓴다."""
    dims_ = getattr(sheet, "dims", None) or ()
    for sid, info in sub_info.items():
        sub, par = info["sub"], info["parent"]
        code, typ, num, tt, nt = sub
        pit, pwritten, pband, preg = item_of.get(id(par), (None, None, [], None))
        L, T, Rr, B = info["split"], info["top"], info["right"], info["bottom"]
        is_door = bool(re.search(r"D", typ)) or typ in ("ST", "SH", "FSH", "OHD")

        def _mine(d):
            a, b = d["span"]
            if d["o"] == "h":
                return L - h <= a and b <= Rr + h and T - h <= d["ty"] <= B + h
            x = d.get("px", d["tx"])
            return L - h <= x <= Rr and min(b, B + h) - max(a, T - h) >= 0.5 * (b - a)
        rd = [d for d in dims_ if _mine(d)]
        w = hgt = None
        dnotes = []
        if rd:
            wsrc_ = {}
            w, hgt, dnotes = size_from_dims(rd, is_door, lines, door_gap_tx=door_gap_tx, src=wsrc_,
                                            side_gap=bool(_sched_rule(sheet, "창틀밖끝구간제외", False)), opts=_v67_opts(sheet))
        notes = [f"칸 안 위쪽 보조 부호: 같은 칸 아래 머리 부호 {par[0]} 의 칸 안 오른쪽 그림(부호 글자가 위쪽 치수 줄 높이에 떠 있음) "
                 "→ 따로 행으로 세지 않고 칸을 그림 사이 틈에서 나눠 오른쪽 그림 치수로 읽음"]
        if pwritten:
            ww, hh = pwritten[0], pwritten[1]
            has_w = any(d["o"] == "h" and abs(d["val"] - ww) <= 2 for d in rd)
            has_h = any(d["o"] == "v" and abs(d["val"] - hh) <= 2 for d in rd)
            near = (w is not None and hgt is not None and abs(w - ww) <= MARGIN_MAX * 2 and abs(hgt - hh) <= MARGIN_MAX * 2)
            if has_w and has_h and near:
                if (w, hgt) != (ww, hh):
                    notes.append(f"그림에서 고른 치수 {w:,}×{hgt:,} 대신 그림 바깥 치수 {ww:,}×{hh:,}")
                w, hgt = ww, hh
                notes.append(f"같은 칸 아래 부호({par[0]})의 개구부 규격 {ww:,}×{hh:,} 과 그림 바깥 치수 일치")
            else:
                notes.append(f"같은 칸 아래 부호({par[0]})의 개구부 규격 {ww:,}×{hh:,} 은 이 그림 치수"
                             f"({w or '-'}×{hgt or '-'})와 맞지 않아 쓰지 않음, 확인")
        qs = [(abs(t.cx - tt.cx) + abs(t.cy - tt.cy), t, m) for t in sheet.texts if t.angle == 0 and id(t) not in used_q
              and L - h <= t.cx <= Rr and T <= t.cy <= B + h for m in [re.fullmatch(SUB_QT, t.text or "")] if m]
        qty = None
        if qs:
            _, qt_, m_ = min(qs, key=lambda x: x[0])
            qty = float(m_.group(1))
            used_q.add(id(qt_))
        hi_y = max([t.cy for t in pband] or [B + h * 8]) + h
        own = [t for t in sheet.texts if t.angle == 0 and L <= t.cx <= Rr and B < t.cy <= hi_y and SUB_SPEC_RE.search(t.text or "")]
        if own or pit is None:
            spec, frame, glass, hw = " ".join(t.text for t in own), "", "", ""
        else:
            spec, frame, glass, hw = getattr(pit, "spec_text", "") or "", pit.frame, pit.glass, pit.hardware
            notes.append(f"같은 칸 아래 부호({par[0]})의 사양 행 공유(이 부호 아래에 따로 적힌 사양 행 없음)")
        it = ScheduleItem(code=code, type=typ, number=num, name="", location="",
                          width=w, height=hgt, qty=qty, frame=frame, glass=glass, hardware=hw,
                          sheet=pit.sheet if pit is not None else f"{sheet.title} (도곽 {sheet.index})",
                          width_candidates=sorted({round(d["val"]) for d in rd if d["o"] == "h" and d["val"] >= MIN_SIZE}),
                          height_candidates=sorted({round(d["val"]) for d in rd if d["o"] == "v" and d["val"] >= MIN_SIZE}))
        it.spec_text = spec[:300]
        it.layout = "above"
        it.region = (L, T, Rr, B)
        it.tag_box = _tbox(sub)
        it.region_sheet = sheet
        it.p1_fig, it.p2_gap, it.p4_pair, it.p1_nocomb = None, None, None, False
        it.inner_sub_of = par[0]
        it.notes += notes + list(dnotes)
        it.width_src = (wsrc_.get("w") or "기타") if rd and w else None   # v59 (가)2, v60 (가)6: 폭을 고른 자리(size_from_dims)에서 남긴 출처
        if not w or not hgt:
            it.notes.append("치수 자동인식 실패")
        k = next((i for i, x in enumerate(items) if x is pit), None)
        if k is None:
            items.append(it)
        else:
            items.insert(k, it)          # 부호 글자가 머리 부호보다 위에 있으므로 v55 와 같은 순서(보조 부호가 앞)
    return items


def _v67_opts(sheet):
    """v67: 크기 읽기 보완 스위치 묶음(size_v67.opts). 오류가 나면 모두 꺼짐."""
    try:
        from .size_v67 import opts
        return opts(sheet)
    except Exception:
        return None


def _sched_rule(sheet, key, default):
    rules = getattr(sheet, "sched_rules", None) or {}
    return rules.get(key, default)


def _seg_hits_box(x0, y0, x1, y1, lx, ty, rx, by):
    """선분 (x0,y0)-(x1,y1) 이 사각형 [lx,rx]×[ty,by] 와 만나면 True (사선·X표 포함)."""
    if lx >= rx or ty >= by:
        return False
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - lx), (dx, rx - x0), (-dy, y0 - ty), (dy, by - y0)):
        if p == 0:
            if q < 0:
                return False
        else:
            u = q / p
            if p < 0:
                if u > t1:
                    return False
                if u > t0:
                    t0 = u
            else:
                if u < t0:
                    return False
                if u < t1:
                    t1 = u
    return t0 <= t1


def _skip_empty_cell(c, tg, tags, cells, sheet, lines, layout, sheet_layout, h, y0, y1, near):
    """v55 (1단계): 방향 확정 뒤 첫 칸 c 가 완전히 비어 있으면(글자·치수·원본 선분 교차 0) 바로 다음 괘선 1칸만 확인한다."""
    l, t, r, b = c
    tol = lines.tol
    if any((u.text or "").strip() and l + tol <= u.cx <= r - tol and t + tol <= u.cy <= b - tol for u in sheet.texts):
        return c
    dims_ = getattr(sheet, "dims", None) or ()
    if any((d["o"] == "h" and l <= d["tx"] <= r and t <= d["ty"] <= b)
           or (d["o"] == "v" and l <= d.get("px", d["tx"]) <= r and t <= d["ty"] <= b) for d in dims_):
        return c
    segs_ = getattr(sheet, "segments", None) or ()
    if any(_seg_hits_box(s[0], s[1], s[2], s[3], l + tol * 3, t + tol * 3, r - tol * 3, b - tol * 3) for s in segs_):
        return c
    if layout == "above":
        hs = [y for y in lines.h_full(l, r, y0, t - tol * 2, touch=True) if y < t - tol * 2]
        if not hs:
            return c
        t2, b2 = max(hs), t
    else:
        hs = [y for y in lines.h_full(l, r, b + tol * 2, y1, touch=True) if y > b + tol * 2]
        if not hs:
            return c
        t2, b2 = b, min(hs)
    if b2 - t2 < h * 8:
        return c
    has_dim = any((d["o"] == "h" and l <= d["tx"] <= r and t2 <= d["ty"] <= b2)
                  or (d["o"] == "v" and l <= d.get("px", d["tx"]) <= r and t2 <= d["ty"] <= b2) for d in dims_)
    n_num = sum(1 for u in sheet.texts if l <= u.cx <= r and t2 <= u.cy <= b2 and NUM_RE.match(u.text))
    has_seg = any(_seg_hits_box(s[0], s[1], s[2], s[3], l + tol * 3, t2 + tol * 3, r - tol * 3, b2 - tol * 3) for s in segs_)
    if not (has_dim or (n_num >= 2 and has_seg)):
        return c
    # 같은 부호의 반복 표기까지 포함해 다른 태그가 c2 안·경계·먼 쪽 가장자리에 있으면 건너뛰지 않는다
    for o in tags:
        if o is tg:
            continue
        for tx in (o[3], o[4]):
            if l - h * FAR_X <= tx.cx <= r + h * FAR_X and t2 - near <= tx.cy <= b2 + near:
                return c
    # 다른 부호가 자기 방향(o_dir)으로 실제 소유한 칸과 내부가 겹치면 건너뛰지 않는다(경계선만 맞닿는 것은 허용)
    for o in tags:
        if o is tg:
            continue
        og = cells.get(id(o), {})
        ona, onb = og.get("above", (None, 0))[1], og.get("below", (None, 0))[1]
        o_dir = "above" if (ona and not onb) else "below" if (onb and not ona) else sheet_layout
        oc = og.get(o_dir, (None, 0))[0]
        if oc and (not NARROW_CELL_H or (oc[2] - oc[0]) > h * NARROW_CELL_H) \
                and min(oc[2], r) - max(oc[0], l) > tol * 2 and min(oc[3], b2) - max(oc[1], t2) > tol * 2:
            return c
    return (l, t2, r, b2)


def _dim_scale(rd):
    """도면 단위 → mm 비율(치수 값 / 측정 길이). 가로 치수 중 큰 것으로."""
    hs = [d for d in rd if d["o"] == "h" and d["val"] >= MIN_SIZE and d["span"][1] - d["span"][0] > 0]
    if not hs:
        return None
    d = max(hs, key=lambda d: d["val"])
    return d["val"] / (d["span"][1] - d["span"][0])


def _mullions(lines, l, t, r, b, sc, exact_x=None):
    """칸 x 범위 (l, r) 안(괘선 가까이 제외)에서 y 범위 (t, b) 와 겹치는 '창틀 세로선'.
    창틀 세로선 = 같은 위·아래 끝(±70mm)을 가진 다른 세로선이 창틀 두께 거리(160mm) 안에 나란히 있는 선.
    한 줄로 그은 치수 보조선·지시선·괘선은 짝이 없어 빠진다. 반환 [(x, a, b)] (a < b, 칸 밖으로 나간 끝은 자르지 않음)."""
    tol = lines.tol
    near, same = 160 / sc, 70 / sc
    use_exact = MULLION_EXACT_X if exact_x is None else exact_x
    vs = [(x, a, b_) for x, a, b_ in lines.v if l + tol * 3 < x < r - tol * 3 and b_ > t and a < b and (b_ - a) * sc >= 300]
    vs.sort()
    out = []
    n = len(vs)
    for i, (x, a, b_) in enumerate(vs):
        if use_exact:
            hit = False
            j = i - 1
            while j >= 0 and x - vs[j][0] <= near:
                x2, a2, b2 = vs[j]
                if x2 < x and abs(a2 - a) <= same and abs(b2 - b_) <= same:
                    hit = True
                    break
                j -= 1
            if not hit:
                j = i + 1
                while j < n and vs[j][0] - x <= near:
                    x2, a2, b2 = vs[j]
                    if x2 > x and abs(a2 - a) <= same and abs(b2 - b_) <= same:
                        hit = True
                        break
                    j += 1
            if hit:
                out.append((x, a, b_))
        else:
            for j in range(max(0, i - 8), min(n, i + 9)):
                if j == i:
                    continue
                x2, a2, b2 = vs[j]
                if 0 < abs(x2 - x) <= near and abs(a2 - a) <= same and abs(b2 - b_) <= same:
                    out.append((x, a, b_))
                    break
    return out


def _top_pieces(rd, w, wing=False):
    """폭(w)을 이루는 맨 위 가로 치수 조각(서로 겹치지 않는 큰 치수부터). 조각 합이 w 와 같을 때만, 2개 이상일 때만. 반환 [(a, b, val)] x 순.
    v56 wing(L현장 CAW-1 형, 층 레벨 선으로 늘린 칸만): 총폭 치수 하나만 잡혀 실패하면 총폭과 같은 가로 치수를 빼고 다음 줄(날개 폭)로
    다시 고른다. 모든 조각이 자기 구간 안에 더 작은 가로 치수(세부 창짝 폭)를 2개 이상 품을 때만 채택한다(1개뿐이면 날개 치수가 아님)."""
    pcs = _top_pieces0(rd, w)
    if pcs is not None or not wing or not w:
        return pcs
    tw = max(5, w * 0.003)
    rd2 = [d for d in rd if not (d["o"] == "h" and abs(d["val"] - w) <= tw)]
    if len(rd2) == len(rd):
        return None
    pcs = _top_pieces0(rd2, w)
    if not pcs:
        return None
    for pa, pb, pv in pcs:
        e = max(1.0, 0.005 * (pb - pa))
        n = sum(1 for d in rd2 if d["o"] == "h" and MIN_SIZE <= d["val"] < pv - 5
                and d["span"][0] >= pa - e and d["span"][1] <= pb + e)
        if n < 2:
            return None
    return pcs


def _top_pieces0(rd, w):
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


def _dim_at(o, k, k0):
    """치수선 자리(px·py). 키가 없거나 값이 None 이면 글자 자리(tx·ty)."""
    v = o.get(k)
    return o.get(k0) if v is None else v


def _drawn_in_box(lines, x0, x1, y0, y1):
    """v66: 네모 [x0, x1] × [y0, y1] 안에 가로·세로가 아닌 선(사선·X표)이나 원이 걸쳐 있는가. True/False, 장의 원래 선을 볼 수 없으면 None.
    lines.raw = 장의 원래 선(_parse_tag_schedule 이 붙임). 호(ARC)·곡선은 프로그램이 읽지 않아 여기서도 못 본다."""
    raw = getattr(lines, "raw", None)
    if raw is None or x1 <= x0 or y1 <= y0:               # 뒤집힌 네모는 '그려진 것 없음' 이 아니라 볼 수 없는 것
        return None
    t = lines.tol
    for a, b, c, d in raw:
        if abs(a - c) <= t or abs(b - d) <= t:            # 가로·세로선(과 점)은 lines.h / lines.v 에서 본다
            continue
        if max(a, c) <= x0 or min(a, c) >= x1 or max(b, d) <= y0 or min(b, d) >= y1:
            continue
        # 선분을 네모로 자른다(네모 귀퉁이만 스치는 선을 가르기 위해)
        t0, t1 = 0.0, 1.0
        for p_, q_ in ((-(c - a), a - x0), (c - a, x1 - a), (-(d - b), b - y0), (d - b, y1 - b)):
            if p_ == 0:
                continue
            r_ = q_ / p_
            if p_ < 0:
                t0 = max(t0, r_)
            else:
                t1 = min(t1, r_)
        if t1 > t0:
            return True
    for cx, cy, rad in (getattr(lines, "circles", None) or ()):
        if cx + rad > x0 and cx - rad < x1 and cy + rad > y0 and cy - rad < y1:
            return True
    return False


def _written_height(vs, lo, hi, tol):
    """세로 구간 [lo, hi] 를 꼭 맞게 잰 세로 치수(하나, 또는 같은 치수선에서 끝이 이어진 여럿)의 적힌 값. 없거나 값이 둘 이상으로 갈리면 None."""
    vs = [o for o in vs if o.get("tx") is not None]
    got = {int(round(_shown(o))) for o in vs if abs(o["span"][0] - lo) <= tol and abs(o["span"][1] - hi) <= tol}
    cands = [o for o in vs if o["span"][0] >= lo - tol and o["span"][1] <= hi + tol]
    for key in (lambda o: _dim_at(o, "px", "tx"), lambda o: o["tx"]):
        for x in sorted({key(o) for o in cands}):         # 반올림하지 않고 치수선 자리 값마다 본다(좌표 단위가 작은 도면)
            ch, end = [], lo
            for o in sorted((o for o in cands if abs(key(o) - x) <= tol * 4), key=lambda o: o["span"][0]):
                if abs(o["span"][0] - end) <= tol:
                    ch.append(o)
                    end = o["span"][1]
            if len(ch) >= 2 and abs(end - hi) <= tol:
                got.add(int(round(sum(_shown(o) for o in ch))))
    return got.pop() if len(got) == 1 else None


def _written_step(lines, rd, w, region, sc, exact_x, floor_ok=False):
    """v66: 적힌 치수로 확인한 단. 조건(모두, 하나라도 모자라면 None):
    총폭 치수를 뺀 가로 치수 조각 2개 이상이 총폭을 꼭 채운다(_top_pieces0),
    조각마다 그 안쪽 창틀 세로선의 위·아래 끝 [lo, hi] 를 꼭 맞게 잰 세로 치수가 있고(_written_height) 그 값이 그려진 길이와 같다,
    맨 왼쪽·맨 오른쪽 조각은 그림 바깥 끝의 세로 틀선도 [lo, hi] 에서 끝난다(가운데 살만 짧은 칸을 낮은 띠로 읽지 않게),
    가운데 조각은 안쪽 창틀 세로선이 두 줄 이상이다, 조각마다 위 끝·아래 끝에 그 폭의 90% 이상을 덮는 가로 틀선이 있다,
    적힌 높이가 조각끼리 다르다. 끝이 맞는지는 선 판독 허용치의 절반 안에서 본다.
    검토자 검수(2026-12-25): 전체 위·아래 끝보다 낮은 조각은 모자라는 자리(전체 위 끝 ~ 그 조각 위 끝, 그 조각 아래 끝 ~ 전체 아래 끝)에
    그 조각 폭 안에서 가로선·세로선·사선·원이 하나도 없어야 한다(옆 조각과 만나는 경계의 세로선은 옆 조각의 틀이라 예외, 그림 바깥 끝은 예외 아님).
    네모난 창의 가운데 창짝 치수만 따로 적힌 그림, 창대·그릴·상부 고정창이 붙은 칸을 단으로 읽지 않기 위함. 사선을 볼 수 없으면(lines.raw 없음) None."""
    if not sc or not w or not getattr(lines, "tol", 0) or lines.tol <= 0 or getattr(lines, "raw", None) is None:
        return None
    tw = max(5, w * 0.003)
    pcs = _top_pieces0([d for d in rd if not (d["o"] == "h" and abs(d["val"] - w) <= tw)], w)
    if not pcs:
        return None
    l, t, r, b = region
    mul = _mullions(lines, l, t, r, b, sc, exact_x=exact_x)
    tol, tl = lines.tol, lines.tol * 0.5
    vs = [d for d in rd if d["o"] == "v" and d["val"] >= 1]
    bands = []
    for i, (pa, pb, val) in enumerate(pcs):
        inside = [(x, a, b_) for x, a, b_ in mul if pa + tol * 3 < x < pb - tol * 3]
        if not inside:
            return None
        lo, hi = min(a for _, a, _ in inside), max(b_ for _, _, b_ in inside)
        if lo < t - tol * 2 or hi > b + tol * 2:
            return None
        ends = [x for x, on in ((pa, i == 0), (pb, i == len(pcs) - 1)) if on]
        if not ends and len({round(x / (tol * 4)) for x, _, _ in inside}) < 2:
            return None
        for x in ends:                    # 그림 바깥 끝의 세로 틀선
            edge = [(a, b_) for vx, a, b_ in lines.v if abs(vx - x) <= tol and b_ > lo + tl and a < hi - tl]
            if not edge or abs(min(a for a, _ in edge) - lo) > tl or abs(max(b_ for _, b_ in edge) - hi) > tl:
                return None
        for y in (lo, hi):                # 위·아래 가로 틀선
            cov, cb = 0.0, pa
            for a, b_ in sorted((a, b_) for hy, a, b_ in lines.h if abs(hy - y) <= tl and b_ > pa and a < pb):
                cov += max(0.0, min(b_, pb) - max(a, cb))
                cb = max(cb, min(b_, pb))
            if cov < 0.9 * (pb - pa):
                return None
        v = _written_height(vs, lo, hi, tl)
        if not v or abs(v - (hi - lo) * sc) > max(5, v * 0.003):
            return None
        bands.append((int(round(val)), v, lo, hi))
    hs_ = [v for _, v, _, _ in bands]
    if max(hs_) - min(hs_) <= max(5, max(hs_) * 0.003):
        return None
    top_, bot_ = min(x[2] for x in bands), max(x[3] for x in bands)
    # 검토자 3차: 띠들의 끝(top_, bot_) 바깥으로 창틀이 이어지면 단이 아니다(위에 고정창 한 줄이 통째로 붙은 네모난 창).
    # (1) 창틀 세로선 자리(그림 바깥 끝, 띠 경계, 안쪽 살, 띠들의 끝에서 끝나는 세로선)의 세로선이 띠들의 끝에 닿은 채 더 이어지면 None.
    #     다른 자리에서 그림 안으로 들어오는 한 줄(지시선: L현장 AW-18 의 절곡 표시)은 창틀이 아니다.
    # (2) 띠들의 끝 바깥에 어느 띠의 폭을 90% 이상 덮는 가로선(같은 높이의 선은 이어서 봄)이 있으면 None.
    #     그림 양쪽을 다 벗어나는 선(층 바닥선·칸 괘선, v60 의 바닥선 조건)만 창틀이 아닌 것으로 본다. 한쪽만 벗어나면 못 가른 것이라 None.
    wl, wr = pcs[0][0], pcs[-1][1]
    fx = [wl, wr] + [pb for _, pb, _ in pcs[:-1]] + [x for x, _, _ in mul if wl < x < wr] \
        + [x for x, a, b_ in lines.v if wl - tol <= x <= wr + tol and a >= top_ - tl and b_ <= bot_ + tl
           and (abs(a - top_) <= tl or abs(b_ - bot_) <= tl)]
    if any(((a < top_ - tl and b_ >= top_ - tl) or (b_ > bot_ + tl and a <= bot_ + tl))
           and any(abs(x - q) <= tol for q in fx) for x, a, b_ in lines.v if wl - tol <= x <= wr + tol):
        return None
    rows = {}
    for y, a, b_ in sorted(lines.h):
        if (y < top_ - tl or y > bot_ + tl) and t <= y <= b and b_ > wl + tol and a < wr - tol:
            k = next((q for q in rows if abs(q - y) <= tl), y)
            rows.setdefault(k, []).append((a, b_))
    for segs_ in rows.values():
        if any(a < wl - tol * 2 and b_ > wr + tol * 2 for a, b_ in segs_):
            continue
        for pa, pb, _ in pcs:
            cov, cb = 0.0, pa
            for a, b_ in sorted(segs_):
                cov += max(0.0, min(b_, pb) - max(a, cb))
                cb = max(cb, min(b_, pb))
            if cov >= 0.9 * (pb - pa):
                return None
    vmax, tv = max(hs_), max(5, max(hs_) * 0.003)
    for i, ((pa, pb, _), (_, v_, lo, hi)) in enumerate(zip(pcs, bands)):
        xa = pa - tol if i == 0 else pa + 160.0 / sc       # 그림 바깥 끝의 세로선은 예외가 아니다. 옆 조각과 만나는 쪽은 옆 조각 틀의 두께(160)까지 예외
        xb = pb + tol if i == len(pcs) - 1 else pb - 160.0 / sc
        x0_, x1_ = max(xa, pa) + tol, min(xb, pb) - tol     # 빈 자리를 볼 수 있는 폭. 남지 않으면(좁은 조각) 볼 수 없는 것이라 None
        if xb <= xa or x1_ <= x0_:
            return None
        if vmax - v_ > tv and lo - top_ <= tl and bot_ - hi <= tl:      # 적힌 높이는 낮은데 그려진 차이는 허용치 안: 빈 자리를 확인할 수 없다
            return None
        for za, zb in ((top_, lo), (hi, bot_)):
            if zb - za <= tl:
                continue
            ya, yb = (za - tl, zb - tl) if za == top_ and zb == lo else (za + tl, zb + tl)      # 전체 끝 쪽은 포함, 그 조각 자신의 끝 선은 제외
            # v67 (8) floor_ok(문): 전체 아래 끝에서 그림 양쪽을 다 벗어나는 가로선은 층 바닥선이다(문 옆 고정창 밑의 빈 자리 아래로 바닥선이 지나감)
            if any(ya <= y <= yb and b_ > x0_ and a < x1_
                   and not (floor_ok and zb == bot_ and abs(y - bot_) <= tl and a < wl - tol * 2 and b_ > wr + tol * 2) for y, a, b_ in lines.h) \
                    or any(xa <= x <= xb and b_ > za + tl and a < zb - tl for x, a, b_ in lines.v) \
                    or _drawn_in_box(lines, x0_, x1_, za + tl, zb - tl) is not False:
                return None
    return {"stepped": True, "cut": False, "by_dim": True, "bands": [(val, v, False) for val, v, _, _ in bands],
            "ys": [(lo * sc, hi * sc) for _, _, lo, hi in bands],       # v67(갈래 d): 띠마다 그림의 위·아래 끝(mm) — 창호주위코킹 겉 둘레(derived._step_joints)
            "total_h": int(round((max(x[3] for x in bands) - min(x[2] for x in bands)) * sc / 10.0)) * 10,
            "area": sum(val * v for val, v, _, _ in bands) / 1e6}


def _step_whole(sb, height):
    """v66: 적힌 치수로 확인한 단은 띠를 다 덮는 높이가 앞에서 읽은 창 높이와 같을 때만 쓴다. 다르면 띠 밖에 창틀이 더 있는 그림이다(위에 고정창 한 줄이 붙은 네모 창)."""
    return not (sb and sb.get("by_dim")) or bool(height) and abs(sb["total_h"] - height) <= max(10, height * 0.003)


def _stepped_bands(lines, rd, w, region, h, exact_x=None, wing=False, written=False):
    """v37 STEPPED_CW: 폭 치수 조각마다 그 안쪽 창틀 세로선의 위·아래 끝(띠). 반환 dict 또는 None.
    bands: [(폭, 높이 또는 None, 칸 밖으로 이어짐)], stepped: 확인된 띠끼리 높이(위·아래 끝)가 다름, cut: 칸 밖으로 이어지는 띠가 있음.
    wing: v56 날개 치수 재탐색(_top_pieces 참조).
    written (v66, L현장 AW-18: 왼쪽 띠 1,320×3,000 / 나머지 13,700×3,300): 앞의 판정으로 단이 아니라고 본 그림을 적힌 치수로 한 번 더 본다(_written_step).
    통과하면 띠 높이는 적힌 값이고 by_dim 표시가 붙는다."""
    if lines is None or not rd or not w:
        return None
    sc = _dim_scale(rd)
    pcs = _top_pieces(rd, w, wing=wing)
    if sc and written and (not pcs or _stepped_bands(lines, rd, w, region, h, exact_x, wing) is None):
        return _written_step(lines, rd, w, region, sc, exact_x, floor_ok=(written == "door"))
    if not sc or not pcs:
        return None
    l, t, r, b = region
    mul = _mullions(lines, l, t, r, b, sc, exact_x=exact_x)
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
        out["ys"] = [(lo_ * sc, hi_ * sc) for _, lo_, hi_, _ in bands]       # v67(갈래 d): 띠마다 그림의 위·아래 끝(mm) — 창호주위코킹 겉 둘레(derived._step_joints)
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


def _frame_through_level(sheet, lines, rd, region, h, exact_x=None):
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
    mul = _mullions(lines, l, t, r, b, sc, exact_x=exact_x)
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
        its = by_box.get(_tbox(H), [])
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


def _angle(t):
    # 글자의 위쪽을 기준으로 짝을 찾는다. 대칭 삽입에서는 기준선과 위쪽의 관계가 반대다.
    angle = getattr(t, "exact_angle", t.angle)
    return (angle + (180 if getattr(t, "mirrored", False) else 0)) % 360


def _height(t):
    return max(getattr(t, "exact_size", t.size) or t.y1 - t.y0, 1e-9)


def _enclosed(sheet, t, u, h):
    """두 글자를 한 번에 둘러싼 작은 원이나 닫힌 네모만 인정."""
    x, y = (t.cx + u.cx) / 2, (t.cy + u.cy) / 2
    for cx, cy, r in getattr(sheet, "circles", ()):
        if h <= r <= 3.5*h and math.hypot(cx-x, cy-y) <= .5*h and all(
                math.hypot(v.cx-cx, v.cy-cy) + .4*h <= r for v in (t, u)):
            return True
    left, top = min(t.x0, u.x0), min(t.y0, u.y0)
    right, bottom = max(t.x1, u.x1), max(t.y1, u.y1)
    def fits(a, b, c, d):
        return a <= left and b <= top and c >= right and d >= bottom and max(c-a, d-b) <= 7*h
    if any(fits(*q) for q in getattr(sheet, "rects", ())):
        return True
    edges = set()
    for a, b, c, d in sheet.segments:
        if abs(a-x) <= 7*h and abs(b-y) <= 7*h and (a == c or b == d):
            edges.add((min(a,c), min(b,d), max(a,c), max(b,d)))
    horizontal = [(a, b, c) for a, b, c, d in edges if b == d and a <= left and c >= right]
    for a, b, c in horizontal:
        for l, d, r in horizontal:
            if (l, r) == (a, c) and fits(a, b, c, d) and (a, b, a, d) in edges and (c, b, c, d) in edges:
                return True
    return False


def _pair_distance(t, u, rotate, reverse=False):
    dx, dy = u.cx - t.cx, t.cy - u.cy
    h = max(t.y1 - t.y0, 1e-9)
    if rotate or reverse:
        angle = _angle(t) if rotate else 0
        if abs((angle - _angle(u) + 180) % 360 - 180) > 5:
            return None
        if reverse or angle or _angle(u):
            h = _height(t)
            # '1,800' 같은 천 단위 치수를 묶음 번호 1과 800으로 오인하지 않는다.
            if getattr(u, "dimension", False) or re.fullmatch(r"\d{1,3}(?:,\d{3})+", u.text):
                return None
            if not h/1.5 <= _height(u) <= h*1.5:
                return None
            a = math.radians(angle)
            dx, dy = dx*math.cos(a) - dy*math.sin(a), dx*math.sin(a) + dy*math.cos(a)
    if reverse:
        dy = -dy
    if abs(dx) <= h * 1.3 and h * .6 <= dy <= h * 3.4:
        return abs(dx) + dy


def _reversed_tags(sheet, labels, nums, tags, rotate, codes):
    # 정상 짝의 양쪽을 모두 보호한다. 수평으로 연이어 그린 기호 사이에 생긴 가짜 짝도 제외.
    taken = {id(v) for tag in tags for v in tag[3:]}
    normal = len({id(tag[3]) for tag in tags})
    choices = []
    for t in labels:
        if id(t) in taken:
            continue
        for u in nums:
            if id(u) in taken:
                continue
            if _pair_distance(t, u, rotate, reverse=True) is None:
                continue
            if codes is not None and any(normalize_code(t.text, n) not in codes
                                         for n in re.split(r"\s*[,/]\s*", u.text)):
                continue
            choices.append((t, u))
    degree = Counter(id(v) for pair in choices for v in pair)
    unique = [(t,u) for t,u in choices if degree[id(t)] == degree[id(u)] == 1]
    # 한 글자 약어는 방향을 정하는 근거로도 쓰지 않는다.
    strong = sum(len(t.text) > 1 for t,u in unique)
    accepted = 0
    for t, u in choices:
        h = _height(t)
        independent = degree[id(t)] == degree[id(u)] == 1
        dominant = strong >= 3 and len(t.text) > 1
        if not normal and independent and (dominant or _enclosed(sheet, t, u, h)):
            for num in re.split(r"\s*[,/]\s*", u.text):
                tags.append((normalize_code(t.text, num), t.text, num, t, u))
            accepted += 1
        else:
            sheet.tag_candidates.append((normalize_code(t.text, u.text), (t.cx+u.cx)/2,
                                         (t.cy+u.cy)/2, h, "반전 방향 미확인"))
    if accepted:
        sheet.tag_direction = f"창호 부호 반전 채택 (기본 {normal}쌍, 반전 후보 {len(choices)}쌍, 채택 {accepted}쌍)"


_EXACT_TAG = re.compile(r"\s*([A-Z]{1,5})\s*-\s*(" + NUM1 + r")\s*")


def _near_tag(tags, code, x, y, h):
    for other, _, _, t, u in tags:
        if code == other and math.hypot(x - (t.cx + u.cx)/2, y - (t.cy + u.cy)/2) <= max(h, _height(t)):
            return True
    return False


def _plan_extras(sheet, texts, tags, codes, types, mixed, leaders):
    """일람표에 있는 부호만. 일반 기호를 먼저 확정한 다음 후보와 겹침을 검사한다."""
    pending = []
    if mixed:
        for t in texts:
            if getattr(t, "dimension", False):
                continue
            exact = _EXACT_TAG.fullmatch(t.text)
            m = exact or SINGLE_PLAN_RE.fullmatch(t.text)
            if not m or m[1] not in types:
                continue
            typ, num = m.groups()
            code = normalize_code(typ, num)
            if code not in codes or _near_tag(tags, code, t.cx, t.cy, _height(t)):
                continue
            if exact or typ in SINGLE_TYPES:
                tags.append((code, typ, num, t, t))
            else:
                pending.append((code, t.cx, t.cy, _height(t), "붙임표 없음"))
    if leaders:
        from .dxf_source import MLEADERS
        bounds = getattr(sheet, "bounds", None)
        for leader in getattr(sheet, "mleaders", MLEADERS.get(sheet.source, ())):
            x, y = leader["x"], leader["y"]
            if bounds and not (bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]):
                continue
            m = _EXACT_TAG.fullmatch(leader["text"]) or SINGLE_PLAN_RE.fullmatch(leader["text"])
            if not m or m[1] not in types:
                continue
            code = normalize_code(*m.groups())
            if code in codes:
                pending.append((code, x, y, 0, "다중 지시선"))
    for code, x, y, h, why in pending:
        if _near_tag(tags, code, x, y, h):
            continue
        if any(code == c and math.hypot(x-a, y-b) <= max(h, size)
               for c, a, b, size, _ in sheet.tag_candidates):
            continue
        sheet.tag_candidates.append((code, x, y, h, why))


def find_tags(sheet, types=None, *, codes=None, horizontal_only=False, probe=False):
    """글자 방향과 무관하게 (부호, 종류, 번호, 종류 글자, 번호 글자) 순서로 반환."""
    # 층 주기·금속 대조용 조회는 바로 세운 일람표에서 이미 확정한 안내를 덮어쓰지 않는다.
    if probe or horizontal_only:
        from copy import copy
        sheet = copy(sheet)
    tags, used, size_used = [], set(), set()
    sheet.tag_candidates = []
    sheet.tag_direction = ""
    rules = getattr(sheet, "tag_rules", {})
    rotate = not horizontal_only and rules.get("회전", True)
    mixed = codes is not None and rules.get("한줄혼용", True)
    texts0 = [t for t in sheet.texts if t.angle == 0]
    texts = _unstack(texts0)
    if not probe and types is not None and len(texts) < len(texts0):
        kept = {id(t) for t in texts}
        n = sum(1 for t in texts0 if id(t) not in kept and (NUMB_RE.match(t.text) or SINGLE_PLAN_RE.match(t.text)))
        if n:
            STACKED[(getattr(sheet, "file", ""), sheet.title)] = n
    paired_texts = texts
    if rotate:
        paired_texts = texts + _unstack([t for t in sheet.texts if t.angle != 0])
    nums = [t for t in paired_texts if NUMB_RE.match(t.text)]
    wide = _cf70.on(sheet)          # v70: 'iAWD'·'B1-01' (takeoff/codeform70.py)
    if wide:
        nums += [t for t in paired_texts if _cf70.FLOOR_NUM.match(t.text)]
    labels = []
    if not horizontal_only and rules.get("크기부호", True):
        # v68: 'PW' 아래에 적힌 '36X20' = 부호 PW-36X20 (takeoff/sizecode.py)
        from . import sizecode as _sc
        size_used = _sc.size_tags([t for t in paired_texts if TYPE_RE.match(t.text) and (types is None or t.text in types)],
                                  paired_texts, tags, rotate, codes, _pair_distance, meter=rules.get("크기부호_미터표기", True), by_mm=rules.get("크기부호_밀리확인", False),
                                  inside=lambda t_, u_: _enclosed(sheet, t_, u_, _height(t_)))
    for t in paired_texts:
        if not TYPE_RE.match(t.text) and not (wide and _cf70.LOWER_TYPE.match(t.text)):
            continue
        if types is not None and t.text not in types:
            continue
        if types is None and t.text in IGNORE_TYPES:
            continue
        labels.append(t)
        if id(t) in size_used:
            continue
        best = None
        for u in nums:
            if id(u) in used:
                continue
            d = _pair_distance(t, u, rotate)
            if d is not None and (best is None or d < best[0]):
                best = (d, u)
        if best:
            u = best[1]
            if rotate and (_angle(t) or _angle(u)) and len(t.text) == 1 and not _enclosed(sheet, t, u, _height(t)):
                sheet.tag_candidates.append((normalize_code(t.text, u.text), (t.cx+u.cx)/2,
                                             (t.cy+u.cy)/2, _height(t), "회전 한 글자 테두리 미확인"))
                continue
            used.add(id(best[1]))
            for num in re.split(r"\s*[,/]\s*", best[1].text):
                tags.append(((_cf70.code if wide else normalize_code)(t.text, num), t.text, num, t, best[1]))
    try:
        # v67 (a3): 번호가 영문 한 글자로 시작하는 부호(B101/AW, R01/AW) — 종류 글자와 같은 원·칸 안에서 짝지어진 때만
        from . import sheets67 as _s67
        _s67.letter_number_tags(sheet, labels, paired_texts, tags, used, rotate, types, codes)
    except Exception:
        pass
    if not horizontal_only and rules.get("한글자번호", False):
        # v70: 번호 자리가 영문 한 글자(E / FSD)
        try:
            from .sched_w2 import letter_tags
            letter_tags(sheet, labels, paired_texts, tags, types, codes)
        except Exception as ex_:
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"한 글자 번호 읽기 실패: {type(ex_).__name__}: {ex_}"]
    if not horizontal_only and rules.get("반전", True):
        _reversed_tags(sheet, labels, nums, tags, rotate, codes)
    if not horizontal_only and len(labels) >= 3 and rules.get("되풀이간격", False):
        # v70: 종류와 번호가 늘 같은 간격으로 떨어져 적힌 낯선 양식(비스듬히, 칸을 나눠 멀리, 사이에 크기 글)
        from .newform import offset_tags
        vec_, got_ = offset_tags(labels, nums, codes, tags)
        if got_:
            skip = {id(u) for u in nums} | {id(g[3]) for g in got_}      # 번호 글자 짝과 새 짝이 쓴 종류 글자
            tags[:] = got_ + [tg for tg in tags if id(tg[3]) not in skip and id(tg[4]) not in skip]
            sheet.tag_direction = f"창호 부호를 되풀이되는 간격(글자 높이의 {vec_[0]:g}, {vec_[1]:g}배)으로 짝지음: {len(got_)}개"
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
            if mixed and _near_tag(tags, code, t.cx, t.cy, _height(t)):
                continue
            tags.append((code, typ, num, t, t))
    if SINGLE_TEXT and types is None and not horizontal_only and rules.get("붙임표없는부호", False):
        from .joined70 import tags_on_head_rows
        tags.extend(tags_on_head_rows(sheet, texts, tags, normalize_code, IGNORE_TYPES | SINGLE_IGNORE))
    if SINGLE_TEXT and types is not None and codes and not horizontal_only:
        _plan_extras(sheet, paired_texts, tags, codes, types, mixed,
                     not probe and rules.get("다중지시선후보", True))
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
# v67 (2): 영문 서수 층 레벨 글(V현장 ACW-2 의 '1ST  S.L', '7TH  S.L', 'PH1ST .SL', 'PHR .SL'). 글 전체가 이 꼴일 때만
LEVEL_RE_V67 = re.compile(r"(?:\d{1,2}\s*층|옥탑|지붕|PH|RF|B\s*\d)\s*(?:층)?\s*/?\s*[SFG]\.?L\b"
                          r"|^\s*(?:B\s*)?(?:\d{1,2}\s*(?:ST|ND|RD|TH)|PH\s*\d\s*(?:ST|ND|RD|TH)|PH\s*R|ROOF|RF)\s*\.?\s*[SF]\s*\.?\s*L\s*\.?\s*$", re.I)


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


# v46 (6) (2026-12-09, 마리아동탄 AW-1: 한 칸 두 그림 중 오른쪽 그림 밑에 '1-1 / AW' 별도 부호, 검토자 검토 2026-12-09)
PIECE_OWN_TAG = True   # 조각 합을 하려는 칸에 완전한 별도 부호(번호·종류 두 글 태그)가 있고 그 부호가 가리키는 조각이 하나로 정해지면 그 조각을 부모 합에서 뺀다


def _dev_segments(dims, h):
    """development_width 와 같은 방법으로 줄을 나누고, 줄마다 더한 조각 치수(측정 구간 포함)를 돌려준다."""
    hs = [d for d in dims if d["o"] == "h" and d["val"] > 0]
    if not hs:
        return []
    lines_, cur, last = [], [], None
    for d in sorted(hs, key=lambda d: d["ty"]):
        if last is not None and d["ty"] - last > CHAIN_LINE_TOL:
            lines_.append(cur)
            cur = []
        cur.append(d)
        last = d["ty"]
    lines_.append(cur)
    rows, prev_y = [], None
    for ln in lines_:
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
        rows.append(segs)
    return rows


def _own_tag_piece(code, tags, segs, region, h):
    """v46 (6): 칸(region) 안의 다른 부호 태그 가운데 번호·종류 글이 따로 있는 완전한 태그(tt is not nt)만 본다.
    '-1' 글자나 그림이 둘이라는 것만으로는 나누지 않는다.
    반환 (뺄 [(태그, 조각 치수)], None) — 태그 글이 조각 하나의 가로 범위 안에 들어 있고 이웃 조각 경계에서 떨어져 있을 때만.
    칸 안에 그런 태그가 있는데 조각을 정하지 못하면 (None, 미확정 표시)."""
    l_, t_, r_, b_ = region
    own = [o for o in tags if o[0] != code and o[3] is not o[4] and l_ <= o[3].cx <= r_ and t_ <= o[3].cy <= b_ + h]
    if not own:
        return [], None
    drop, unsure = [], []
    for o in own:
        xs = (min(o[3].x0, o[4].x0), max(o[3].x1, o[4].x1))
        cx = (xs[0] + xs[1]) / 2
        hit = [d for d in segs if d["span"][0] + h <= cx <= d["span"][1] - h and d["span"][0] <= xs[0] and xs[1] <= d["span"][1]]
        if len(hit) == 1 and not any(d is not hit[0] and d["span"][0] - h <= cx <= d["span"][1] + h for d in segs):
            drop.append((o, hit[0]))
        else:
            unsure.append(o[0])
    if unsure:
        return None, (f"칸 안에 별도 부호 {', '.join(sorted(set(unsure)))} 가 있으나 어느 그림 조각을 가리키는지 정하지 못함 → 조각 합 미확정, 확인 필요")
    return drop, None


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


SPEC_TRIM = True   # v42 (2): 사양 글(spec_text)에서 이웃 부호 칸의 글을 뺀다. 수량·개소·규격 글 판독 범위(band)는 그대로
_DIM_NUM_RE = re.compile(r"^\s*\d{1,3}(?:,\d{3})*\s*$")


def _spec_band(band, tg, row, tags, sheet, h):
    """사양 글 범위에서 이웃 칸의 글이 분명한 것만 뺀다 (G현장: AW-5 칸에 옆 부호 번호 '6', FSD-2 칸에 아래 그림 치수 '3,100',
    SD-1 칸에 옆 칸 위치 글 '1층 주출입구' 와 종류 'AD').
    (1) 이 장의 다른 부호 머리 글(종류·번호 글자 객체 자체). 같은 부호의 두 번째 머리는 빼지 않는다.
    (2) 같은 줄에 오른쪽 이웃 부호가 있을 때, 글의 왼끝이 그 이웃 칸의 왼쪽 경계(이웃 머리 x0 − 1.5h, 자기 칸 왼쪽 경계를 잡는 방식과 같음)
        이후에서 시작하는 글. 이웃이 없으면 자르지 않는다.
    (3) 치수 객체의 숫자 글(그림 치수는 사양이 아니다): 맨숫자 글이고 그 자리에 치수 객체의 글 위치가 있을 때만.
    band 자체(수량식·개소·규격 글 판독에 쓰는 범위)는 바꾸지 않는다."""
    code, _, _, tt, nt = tg
    heads = {id(o[3]) for o in tags if o[0] != code} | {id(o[4]) for o in tags if o[0] != code}
    nxt = [o[3].x0 for o in row[1] if o[3].x0 > tt.x0 + h]
    cut_x = (min(nxt) - h * 1.5) if nxt else None
    dims = getattr(sheet, "dims", None) or []
    out = []
    for t in band:
        if id(t) in heads:
            continue
        if cut_x is not None and t.x0 >= cut_x:
            continue
        if _DIM_NUM_RE.match(t.text or "") and any(abs(d.get("tx", 1e18) - t.cx) <= h and abs(d.get("ty", 1e18) - t.cy) <= h for d in dims):
            continue
        out.append(t)
    return out


SPLIT_PIECE_NOTE = True     # v42: 채택한 높이 밖에 빈 구간을 두고 떨어진 창틀 조각이 있으면 메모만 남긴다(크기는 그대로)
SPLIT_PIECE_MAX_GAP = 1500   # 이보다 멀리 떨어진 조각은 같은 창의 조각으로 보지 않는다(mm)


def _split_piece_note(lines, vb, good, w, h, x_lo, x_hi, e):
    """G현장 AD-1: 자동문 2,200 위에 창틀 없는 200 을 두고 고정창 400 이 따로 그려져 있다.
    지금 높이는 2,200 만 쓴다(빈 구간으로 떨어진 조각은 사슬로 더하지 않음). 규격이 일부만 반영됐다는 것을 규격 옆 메모로 알린다.
    조건: (1) 조각 치수가 창틀 양 끝 띠의 세로선에 모두 덮인다(같은 폭의 실제 창틀), (2) 채택한 높이 구간과 겹치지 않고
    CHAIN_GAP_MM(끝이 맞닿은 것으로 보는 이음매)보다 멀리, SPLIT_PIECE_MAX_GAP 안에 떨어져 있다, (3) 사이 빈 구간은 창틀 세로선이 거의 덮지 않는다,
    (4) 치수선이 채택한 높이 치수와 같은 쪽에 있다. 끝이 맞닿아 이미 더한 조각(1,000+700)은 채택 구간 안이라 뜨지 않는다."""
    tol_h = max(30, h * 0.002)
    cur = [d for d in good if abs(_shown(d) - h) <= tol_h]
    if cur:
        a0, a1 = cur[0]["span"]
        ref = cur[0]
    else:
        # 사슬 합으로 정한 높이: 같은 쪽 치수선의 사슬 가운데 합이 h 인 것
        hit = None
        for tot, mem in chain_sums(good, members=True):
            if mem and abs(sum(_chain_pieces(mem)) - h) <= tol_h:
                hit = mem
                break
        if not hit:
            return None
        a0, a1 = min(d["span"][0] for d in hit), max(d["span"][1] for d in hit)
        ref = max(hit, key=lambda d: d["val"])
    side = lambda d: d.get("px", d["tx"])
    near = max(ref["val"] * 0.25, lines.tol * 10)
    gmin = max(CHAIN_GAP_MM, lines.tol * 4)
    best = {}
    for d in good:
        b0, b1 = d["span"]
        if d is ref or abs(side(d) - side(ref)) > near:
            continue
        if b1 <= a0:
            gap, key = a0 - b1, "lo"
        elif b0 >= a1:
            gap, key = b0 - a1, "hi"
        else:
            continue
        if not (gmin < gap <= SPLIT_PIECE_MAX_GAP):
            continue
        c_l = lines.v_coverage(x_lo, min(x_lo + e, x_hi), b0, b1)
        c_r = lines.v_coverage(max(x_hi - e, x_lo), x_hi, b0, b1)
        if min(c_l, c_r) < 0.85:
            continue
        g0, g1 = (b1, a0) if key == "lo" else (a1, b0)
        g_l = lines.v_coverage(x_lo, min(x_lo + e, x_hi), g0, g1)
        g_r = lines.v_coverage(max(x_hi - e, x_lo), x_hi, g0, g1)
        if max(g_l, g_r) > 0.5:
            continue
        # 한쪽에서 가장 가까운 조각, 같은 거리면 큰 조각
        if key not in best or (gap, -d["val"]) < (best[key][0], -best[key][1]["val"]):
            best[key] = (gap, d)
    if not best:
        return None
    parts = [f"창틀 조각 {w:,}×{int(round(_shown(d))):,} 이 {int(round(g)):,}mm 떨어져 있음" for g, d in
             (best[k] for k in ("hi", "lo") if k in best)]
    return f"현재 규격 {w:,}×{h:,} 은 일부만 반영. " + ", ".join(parts) + ". 한 줄 합산 또는 별도 줄 확인(질문모음 58)"


# v46 (5) (2026-12-09, 마리아동탄 AW-12·AW-14·AW-17: 바깥 치수가 창틀 아래 빈 구간(바닥선까지)을 포함, 검토자 검토 2026-12-09)
FRAME_BELOW_GAP = True    # 고른 높이 치수의 아래쪽에 창틀 세로선이 없는 구간이 있고, 창틀 위·아래 끝에 양 끝이 맞는 치수(또는 이어진 치수)가 있으면 그 값을 높이로. 문은 두 값 표시만


def _below_gap_fix(lines, vs, d, x_lo, x_hi, e, allow_tx=False):
    """v46 (5): 높이로 고른 치수 d 의 아래 끝 쪽에 창틀 세로선이 없는 구간이 있는지 본다.
    조건(모두): 창틀 양 끝 띠의 세로선이 d 의 위 끝에서 시작하고(틈 없음) 아래 끝 앞의 같은 자리에서 끝난다,
    남은 구간(창틀 아래 끝 ~ d 아래 끝)을 양 끝 띠 세로선이 전혀 덮지 않는다(바닥선을 지나 이어지는 여러 층 창은 여기서 빠짐),
    d 의 위 끝 ~ 창틀 아래 끝을 양 끝이 맞는 치수 하나 또는 같은 치수선에서 끝이 이어진 치수들이 잰다.
    끝이 맞는지는 선 판독 허용치(lines.tol 의 절반) 안에서만 본다(현장별 mm 문턱값 없음).
    allow_tx=True (v55 5단계, 문 후보 경고 전용): 기존 px 묶기가 실패했을 때만 치수선 줄 위치(tx)로 보완하되,
    서로 다른 합이 나오면 임의로 고르지 않고 버린다.
    반환 (쓴 치수 목록, 남은 구간 길이(그림 단위)) 또는 None"""
    tol = lines.tol * 0.5
    d0, d1 = d["span"]
    bands = ((x_lo, min(x_lo + e, x_hi)), (max(x_hi - e, x_lo), x_hi))
    gs = [_end_gaps(lines, a_, b_, d0, d1) for a_, b_ in bands]
    if any(g[0] > tol for g in gs):
        return None
    g = gs[0][1]
    if g <= tol or abs(gs[1][1] - g) > tol or g >= (d1 - d0) * 0.9:
        return None
    fb = d1 - g
    if max(lines.v_coverage(a_, b_, fb + tol, d1) for a_, b_ in bands) > 0.0:
        return None
    cands = [o for o in vs if o is not d and o["span"][0] >= d0 - tol and o["span"][1] <= fb + tol and o["val"] >= 1]
    one = [o for o in cands if abs(o["span"][0] - d0) <= tol and abs(o["span"][1] - fb) <= tol]
    if one:
        return [one[0]], g
    for px in sorted({round(o.get("px", o["tx"])) for o in cands}):
        line_ = sorted([o for o in cands if abs(o.get("px", o["tx"]) - px) <= lines.tol * 2], key=lambda o: o["span"][0])
        ch, end = [], d0
        for o in line_:
            if abs(o["span"][0] - end) <= tol:
                ch.append(o)
                end = o["span"][1]
        if len(ch) >= 2 and abs(end - fb) <= tol:
            return ch, g
    if allow_tx:
        tx_chains, seen_sigs = [], set()
        for tx in sorted({round(o["tx"]) for o in cands}):
            line_ = sorted([o for o in cands if abs(o["tx"] - tx) <= lines.tol * 2], key=lambda o: o["span"][0])
            ch, end = [], d0
            for o in line_:
                if abs(o["span"][0] - end) <= tol:
                    ch.append(o)
                    end = o["span"][1]
            if len(ch) >= 2 and abs(end - fb) <= tol:
                sig = tuple((round(o["span"][0], 1), round(o["span"][1], 1), round(_shown(o), 1)) for o in ch)
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    tx_chains.append(ch)
        if tx_chains and len({int(round(sum(_shown(o) for o in ch))) for ch in tx_chains}) == 1:
            return tx_chains[0], g
    return None


# v66 (2026-12-25, E현장 ACW-2: 층 바닥선에서 층 바닥선까지 잰 35,100 안에 창틀은 32,800 만 그려져 있고 양 끝 1,200·1,100 은 비어 있음. 산출기준 3절)
FRAME_SIDE_GAP = True     # 폭으로 고른 치수 하나의 끝 쪽에 아무 선도 없는 구간이 있고, 한 치수선의 이어진 치수가 빈 구간과 창틀 구간을 따로 재면 창틀 구간의 합을 폭으로. 문은 그대로


def _side_gap_fix(lines, hs, d, y0, y1):
    """v66: 폭으로 고른 가로 치수 d 의 끝 쪽에 창틀이 그려지지 않은 구간이 있는지 본다(_below_gap_fix 의 가로판). y0~y1 = 높이 치수가 잰 구간.
    조건(모두): 창틀 위 끝·아래 끝의 가로선이 d 안쪽의 같은 구간 [fa, fb] 에만 그려져 있다(그 구간의 90% 이상),
    남은 끝 구간에는 y0~y1 사이를 지나는 가로선·세로선이 하나도 없다(구간 양 끝에 선 치수 보조선·층 바닥선은 구간 밖),
    한 치수선에서 끝이 이어진 치수들이 d 를 꼭 채우고, 빈 끝 구간마다 그 구간만 잰 치수(100 이상)가 하나, 나머지가 [fa, fb] 를 꼭 채운다,
    창틀 구간 치수의 합이 그려진 창틀 길이와 같다. 치수선이 여럿이면 합이 모두 같아야 한다.
    끝이 맞는지는 선 판독 허용치(lines.tol 의 절반) 안에서만 본다. 반환 (창틀 구간 치수 목록, 왼쪽 빈 구간 치수 또는 None, 오른쪽 빈 구간 치수 또는 None, fa, fb) 또는 None
    검토자 검수(2026-12-25)로 더한 조건 — 끝 칸에 창틀이 있는데 가로선만 안 읽힌 그림을 빈 구간으로 보지 않게:
    (ㄱ) 빈 구간의 바깥 끝(d 의 끝)에 세로선이 있으면 한 줄뿐이고 높이 구간을 위·아래 양쪽 다 크게(높이의 1/4 이상) 벗어나야 한다(층 바닥선).
         높이 구간 근처에서 끝나는 선·복선은 창틀 끝으로 본다.
    (ㄴ) 높이 구간을 위·아래로 그 1/4 만큼 넓힌 범위에서도, 빈 구간 안에서 시작하거나 끝나는 가로선이 없어야 한다(구간을 통째로 지나는 칸 괘선은 예외).
    (ㄷ) 같은 범위의 빈 구간 안에 사선(X표)·원이 없어야 한다. 장의 원래 선(lines.raw)을 볼 수 없으면 None(앞 값 그대로).
    빈 구간 치수는 그려진 길이와 같고, 빈 구간 치수 + 창틀 구간 합 = d 의 적힌 값이어야 한다(메모의 산수가 도면과 어긋나지 않게)."""
    if not getattr(lines, "tol", 0) or lines.tol <= 0 or getattr(lines, "raw", None) is None or not d.get("val"):
        return None
    tol = lines.tol * 0.5
    d0, d1 = d["span"]
    if y1 - y0 <= tol * 4 or d1 - d0 <= 0:
        return None
    far = wide = max(lines.tol * 6, 0.25 * (y1 - y0))     # E현장 ACW-2: 바닥선은 높이 800 을 536·1,064 벗어나고, 바닥선의 레벨 기호(▽)는 385 밖에 있다
    e = min(max(lines.tol * 6, 0.06 * (y1 - y0)), (y1 - y0) / 2)
    ends = []
    for a_, b_ in ((y0 - tol, y0 + e), (y1 - e, y1 + tol)):
        xs = sorted((a, b) for y, a, b in lines.h if a_ <= y <= b_ and b > d0 + tol and a < d1 - tol)
        if not xs:
            return None
        ends.append((xs[0][0], max(b for _, b in xs), xs))
    fa, fb = ends[0][:2]
    if abs(ends[1][0] - fa) > tol or abs(ends[1][1] - fb) > tol or fa < d0 - tol or fb > d1 + tol:
        return None
    for _, _, xs in ends:                 # 창틀 가로선이 [fa, fb] 를 끊김 없이(90% 이상) 덮는다
        cov, cb = 0.0, fa
        for a, b in xs:
            cov += max(0.0, b - max(a, cb))
            cb = max(cb, b)
        if cov < 0.9 * (fb - fa):
            return None
    gaps = [g for g in ((d0, fa), (fb, d1)) if g[1] - g[0] > tol]
    if not gaps:
        return None
    for g0, g1 in gaps:
        if g1 - g0 <= tol * 4:            # 너무 좁아 빈 것을 확인할 수 없다
            return None
        if any(y0 - tol <= y <= y1 + tol and b > g0 + tol and a < g1 - tol for y, a, b in lines.h) \
                or any(g0 + tol < x < g1 - tol and b > y0 + tol and a < y1 - tol for x, a, b in lines.v):
            return None
        out = g0 if g0 == d0 else g1                       # 빈 구간의 바깥 끝
        edge = sorted({x for x, a, b in lines.v if abs(x - out) <= lines.tol * 2 and b > y0 - wide and a < y1 + wide})
        if len(edge) > 1 or any(abs(x - out) <= lines.tol * 2 and b > y0 - wide and a < y1 + wide
                                and not (a <= y0 - far and b >= y1 + far) for x, a, b in lines.v):      # (ㄱ)
            return None
        if any(y0 - wide <= y <= y1 + wide and b > g0 + tol and a < g1 - tol
               and not (a < g0 - lines.tol * 2 and b > g1 + lines.tol * 2) for y, a, b in lines.h):      # (ㄴ)
            return None
        if any(g0 + tol < x < g1 - tol and b > y0 - wide and a < y1 + wide for x, a, b in lines.v) \
                or _drawn_in_box(lines, g0 + tol, g1 - tol, y0 - wide, y1 + wide) is not False:          # (ㄷ)
            return None
    cands = [o for o in hs if o is not d and o.get("ty") is not None and o["val"] >= 1 and o["span"][0] >= d0 - tol and o["span"][1] <= d1 + tol]
    found = {}
    sc = d["val"] / (d1 - d0)
    for key in (lambda o: _dim_at(o, "py", "ty"), lambda o: o["ty"]):
        for y in sorted({key(o) for o in cands}):          # 반올림하지 않고 치수선 자리 값마다 본다
            ch, end = [], d0
            for o in sorted((o for o in cands if abs(key(o) - y) <= lines.tol * 2), key=lambda o: o["span"][0]):
                if abs(o["span"][0] - end) <= tol:
                    ch.append(o)
                    end = o["span"][1]
            if abs(end - d1) > tol:
                continue
            left = ch[0] if fa - d0 > tol else None
            right = ch[-1] if d1 - fb > tol else None
            mid = ch[1 if left else 0:len(ch) - 1 if right else len(ch)]
            if not mid or abs(mid[0]["span"][0] - fa) > tol or abs(mid[-1]["span"][1] - fb) > tol \
                    or any(o is not None and o["val"] < MIN_SIZE for o in (left, right)):
                continue
            wv = int(round(sum(_chain_pieces(mid))))
            outs = [o for o in (left, right) if o is not None]
            if any(abs(_shown(o) - (o["span"][1] - o["span"][0]) * sc) > max(5, _shown(o) * 0.003) for o in outs) \
                    or wv + sum(int(round(_shown(o))) for o in outs) != int(round(_shown(d))):
                found[None] = None                         # 적힌 값이 그려진 길이·총치수와 어긋나는 치수선이 하나라도 있으면 그대로
                continue
            found[wv] = (mid, left, right, fa, fb)
    if len(found) != 1 or None in found:
        return None
    v, got = next(iter(found.items()))
    return got if abs(v - (fb - fa) * sc) <= max(5, v * 0.003) else None


def size_from_dims(dims, is_door, lines=None, door_gap_tx=None, src=None, side_gap=False, opts=None):
    """치수 객체(측정 구간 포함)로 W×H 결정.
    v60 (가)6: src(dict)를 주면 폭을 고른 자리에서 폭 출처를 남긴다 — src['w'] = '단일치수'(치수 하나) / '치수합'(이어진 가로 치수를 더함),
    src['w_dims'] = 쓴 치수의 (왼, 오른, 값). 메모 글로 출처를 알아내지 않기 위함(폭 값은 바꾸지 않음).
    가로: 양끝이 30mm 이하 여유치수와 맞닿은 치수 우선, 없으면 최대.
    세로: 창은 바닥(FL, 가장 낮은 끝점)에 닿는 치수(창대·바닥~창상단)를 제외하고 최대.
    side_gap (v66): 폭으로 고른 치수 하나의 끝 쪽에 창틀이 없는 구간이 확인되면 창틀 구간의 합을 폭으로(_side_gap_fix. 창만, 문은 그대로)."""
    hs = [d for d in dims if d["o"] == "h" and d["val"] >= 1]
    vs = [d for d in dims if d["o"] == "v" and d["val"] >= 1]
    w = h = None
    notes = []
    rd_all_ = dims
    one_w = None        # 폭을 치수 하나로 골랐으면(여유 치수 사이에 낀 것·이어진 합이 아님) 그 치수
    big = [d for d in hs if d["val"] >= MIN_SIZE]
    if big:
        tol = max(max(d["val"] for d in big) * 0.003, 2)
        small = [d for d in hs if d["val"] <= MARGIN_MAX]
        br = [d for d in big if any(_abut(s["span"][1], d["span"][0], tol) for s in small)
              and any(_abut(s["span"][0], d["span"][1], tol) for s in small)]
        wd_ = max(br or big, key=lambda d: d["val"])
        w = int(round(_shown(wd_)))
        w_dim_ = wd_       # 폭을 정한 치수(아래에서 wd_ 는 whole_dim 결과로 다시 쓰인다)
        if src is not None:
            src["w"], src["w_dims"] = "단일치수", [(min(wd_["span"]), max(wd_["span"]), wd_["val"])]
        if not br:
            w2, ch = _chain_or_max(hs, w, tol)
            if ch:
                notes.append(f"이어진 가로 치수 합 {ch:.0f} 사용 (최대 단일 치수 {w})")
                if src is not None:
                    src["w"], src["w_dims"] = "치수합", None
            else:
                one_w = wd_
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
            # v67 (1): 높이가 이어진 치수 합이고 그 사슬의 치수가 모두 창틀 세로선에 닿아 있으면 사슬 안의 낱개 치수로 바꾸지 않는다(size_v67.chain_tight)
            tight = None
            if ch and opts and opts.get("이어진치수합유지"):
                try:
                    from .size_v67 import chain_tight
                    tight, tight_kind = chain_tight(good, max(max(d["val"] for d in good) * 0.003, 2), _gaps, lines,
                                                    ((fx_lo, fx_lo + fe), (fx_hi - fe, fx_hi)), opts.get("_sheet"), is_door) or (None, None)
                except Exception:
                    tight = None
            # v67 (4): 창틀 선이 안 보여 뺀 구간이 전체 치수 글에 들어 있고 그 구간에 유리·고정 표시가 있으면 빼지 않고 전체 치수를 쓴다
            if opts and opts.get("전체치수유지") and len(good) < len(vb):
                try:
                    from .size_v67 import whole_dim
                    wd_ = whole_dim(vb, good, opts.get("_sheet"), fx_lo, fx_hi, max(max(d["val"] for d in vb) * 0.003, 2))
                except Exception:
                    wd_ = None
                if wd_ and int(round(_shown(wd_[0]))) > h:
                    hv_ = int(round(_shown(wd_[0])))
                    whole_ = f"{hv_:,}"
                    if opts.get("이어진전체치수"):
                        from .size_v67 import whole_chain
                        all_, off2_ = whole_chain(wd_, vb, good, opts.get("_sheet"), fx_lo, fx_hi, max(max(d["val"] for d in vb) * 0.003, 2))
                        if len(all_) > 1:
                            hv_ = sum(int(round(_shown(d))) for d in all_)
                            whole_ = "+".join(f"{int(round(_shown(d))):,}" for d in all_) + f" = {hv_:,}"
                            wd_ = (wd_[0], off2_)
                    off_ = "+".join(f"{int(round(_shown(o))):,}" for o in wd_[1])
                    notes = [n for n in notes if "이어진 세로 치수 합" not in n and n != "창틀 선이 없는 구간(창대·벽)의 치수는 제외하고 높이 산정"]
                    notes.append(f"전체 치수 {whole_} 사용: {off_} 구간은 창틀 선 못 찾음(그 구간에 유리·고정 표시가 있고 전체 치수에 들어 있어 빼지 않음. 창틀 선만 보면 {h:,}) → 높이 확인")
                    h = hv_
                    ch = tight = None
                    ext = None
            # v67 (나): 세로 치수 사슬의 일부 구간에 창틀이 없는 그림(여러 층 커튼월의 층 바닥 띠) → 높이는 사슬 전체, 조각은 창틀이 그려진 구간만(size_v67.vbands)
            if opts and opts.get("창틀없는세로구간제외") and not is_door and src is not None:
                try:
                    from .size_v67 import vbands
                    vbd_ = vbands(vb, lines, opts.get("_sheet"), fx_lo, fx_hi)
                except Exception:
                    vbd_ = None
                if vbd_ and vbd_["total"] >= h:
                    notes = [n for n in notes if "이어진 세로 치수 합" not in n and n != "창틀 선이 없는 구간(창대·벽)의 치수는 제외하고 높이 산정"]
                    gp_ = {}
                    for g_ in vbd_["gaps"]:
                        gp_[g_] = gp_.get(g_, 0) + 1
                    notes.append(f"세로 치수 사슬 합 {vbd_['total']:,} 을 높이로 씀: 창틀이 그려진 조각 " + "+".join(f"{v:,}" for v in vbd_["frames"]) + f" = {sum(vbd_['frames']):,}, "
                                 + "창틀 없는 띠 " + "·".join(f"{v:,}×{n}" if n > 1 else f"{v:,}" for v, n in sorted(gp_.items())) + f"(합 {sum(vbd_['gaps']):,}, 선·글 없음)")
                    h = vbd_["total"]
                    src["vbands"] = {"total": vbd_["total"], "frames": list(vbd_["frames"]), "gaps": list(vbd_["gaps"])}
                    ch = tight = None
                    ext = None
            # v67 (5): 이어진 치수 합의 아래쪽 조각에 아무것도 그려져 있지 않으면(창틀 없는 빈 구간) 그 조각을 뺀다. 문은 후보만
            if ch and not tight and opts and opts.get("창틀없는아래구간제외"):
                try:
                    from .size_v67 import below_blank
                    bb_ = below_blank(lines, good, max(max(d["val"] for d in good) * 0.003, 2), fx_lo, fx_hi, opts.get("_sheet"))
                except Exception:
                    bb_ = None
                if bb_:
                    hv_ = int(round(sum(_chain_pieces(bb_[0])) if len(bb_[0]) > 1 else _shown(bb_[0][0])))
                    form_ = "+".join(f"{int(round(_shown(o))):,}" for o in bb_[0])
                    gone_ = "+".join(f"{int(round(_shown(o))):,}" for o in bb_[1])
                    if is_door:
                        notes.append(f"높이 후보 {h:,} / {hv_:,}: 아래 {gone_} 구간에는 아무것도 그려져 있지 않음(문틀 {form_}). 문은 바닥 마감·문턱일 수 있어 {h:,} 그대로 둠")
                    else:
                        notes = [n for n in notes if "이어진 세로 치수 합" not in n]
                        notes.append(f"창틀 높이 {form_}{' = ' + format(hv_, ',') if len(bb_[0]) > 1 else ''} 사용: 이어진 치수 합 {h:,} 의 아래 {gone_} 구간에는 창틀이 그려져 있지 않음(양옆 선은 벽 개구부 선)")
                        h = hv_
                        ext = None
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
            if fit and abs(fit[0]["val"] - h) >= 200 and tight and any(fit[0] is m_ for m_ in tight):
                # v67 (1): 낱개 치수 fit 은 높이 사슬의 한 조각이고 나머지 조각(위 고정칸 등)에도 창틀 세로선이 닿아 있다 → 합 그대로
                rest_ = "+".join(f"{int(round(_shown(m_))):,}" for m_ in tight)
                notes.append(f"높이는 이어진 치수 합 {rest_} = {h:,} 그대로: 조각마다 창틀 세로선이 양 끝까지 그려져 있고 "
                             + ("작은 칸에 유리·고정 표시가 있음" if tight_kind == "표시" else
                                f"작은 칸은 표시 없는 문 위 칸(안쪽 틀선 있음) — 문 높이를 낱개 {int(round(_shown(fit[0]))):,} 로 볼 수도 있음"))
            elif fit and abs(fit[0]["val"] - h) >= 200:
                hv = int(round(_shown(fit[0])))
                # v67 x: 버리는 구간의 일부 폭에 창틀이 이어지면 창틀 밖이 아니다(size_v67.upper_strip)
                us_ = None
                if opts and opts.get("위좁은띠유지") and not is_door and src is not None and w:
                    try:
                        from .size_v67 import upper_strip
                        us_ = upper_strip(lines, rd_all_, fit[0], h, fx_lo, fx_hi, opts.get("_sheet"))
                    except Exception:
                        us_ = None
                tall_ = False
                if not us_ and opts and opts.get("높은부분유지") and not is_door and w:
                    from .size_v67 import sloped_part, taller_part
                    tall_ = taller_part(lines, rd_all_, fit[0], fx_lo, fx_hi) or sloped_part(opts.get("_sheet"), rd_all_, fit[0], fx_lo, fx_hi)
                light_ = False
                if is_door and opts and opts.get("문위고정창유지") and w:
                    from .size_v67 import light_above
                    light_ = light_above(lines, rd_all_, fit[0], h, fx_lo, fx_hi, opts.get("_sheet"))
                if light_:
                    notes.append(f"문 위 {h - hv:,} 구간은 고정·유리 표시가 있는 고정창 → 높이 {h:,} 유지(문짝 쪽 {hv:,})")
                    hv = h
                elif tall_:
                    notes.append(f"윗변이 기울거나 단이 진 창틀: 낮은 쪽은 {hv:,}, 가장 높은 곳까지 잰 {h:,} 를 높이로 씀(면적은 조금 크게 나옴)")
                    hv = h
                elif us_ and us_.get("unsure"):
                    notes.append(f"{us_['unsure']} → 높이를 {hv:,} 로 줄이지 않고 크기를 비움({w:,}×{h:,} 가 바깥 치수), 확인 필요")
                    src["ustrip"] = {"unsure": True, "total": h, "w": w}
                    hv = h
                elif us_:
                    # 창 왼끝 = 폭을 정한 치수(하나 또는 이어진 합)의 왼끝. 여유·벽 치수의 왼끝이 아니다(검토자 r1-1)
                    if w == int(round(_shown(w_dim_))):
                        x0_ = min(w_dim_["span"])
                    else:
                        lefts_ = {round(min(min(m_["span"]) for m_ in mem_), 3) for tot_, mem_ in chain_sums(hs, members=True) if int(round(tot_)) == w}
                        x0_ = lefts_.pop() if len(lefts_) == 1 else min(d["span"][0] for d in big)
                    src["ustrip"] = dict(us_, w=w, x0=x0_, total=h)
                    notes.append(f"위·아래 {int(round(us_['zone'])):,} 구간은 일부 폭({us_['cols'][2]:,})에 창틀이 이어짐 → 높이 {h:,} = {int(round(us_['low'])):,}+{int(round(us_['zone'])):,} 유지, 띠별 조각 규격")
                    hv = h
                if not us_ and not tall_ and not light_:
                    notes = [n for n in notes if "이어진 세로 치수 합" not in n]
                    notes.append(f"창틀 위·아래 끝에 맞는 치수 {hv} 를 높이로 씀 (층 바닥선까지 잰 {h} 는 창틀 밖 구간 포함)")
                h = hv
            if FRAME_BELOW_GAP and h:
                cur_d = [d for d in vb if abs(_shown(d) - h) <= 0.5]
                use_tx = (BELOW_GAP_TX_FALLBACK if door_gap_tx is None else bool(door_gap_tx)) and is_door
                bg = _below_gap_fix(lines, vs, cur_d[0], fx_lo, fx_hi, fe, allow_tx=use_tx) if len(cur_d) == 1 else None
                if bg:
                    mem, g = bg
                    hv = int(round(sum(_shown(o) for o in mem)))
                    rest = [o for o in vs if abs(o["span"][0] - (cur_d[0]["span"][1] - g)) <= lines.tol * 0.5
                            and abs(o["span"][1] - cur_d[0]["span"][1]) <= lines.tol * 0.5]
                    rs = f"{int(round(_shown(rest[0]))):,}" if rest else f"약 {g:.0f}(그림 길이, 치수 없음)"
                    form = "+".join(f"{int(round(_shown(o))):,}" for o in mem) + (f" = {hv:,}" if len(mem) > 1 else "")
                    if is_door:
                        # 문: 문틀 아래 ~ 바닥 구간이 바닥 마감·문턱일 수 있다(마리아동탄 SD-2 1,950 / 1,850) → 값은 그대로, 두 값 표시
                        notes.append(f"높이 후보 {h:,} / {hv:,}: 바깥 치수 {h:,} 의 아래 {rs} 구간에 문틀 세로선이 없음(문틀 {form}). "
                                     f"문은 문틀 아래~바닥 구간이 바닥 마감·문턱일 수 있어 정하지 않음 → {h:,} 그대로 두고 확인 필요")
                    else:
                        notes = [n for n in notes if n != "창틀 선이 없는 구간(창대·벽)의 치수는 제외하고 높이 산정"]
                        notes.append(f"창틀 높이 {form} 사용: 바깥 치수 {h:,} 는 창틀 아래 {rs} 구간(창틀 세로선 없음)을 포함")
                        h = hv
            pn = None
            if SPLIT_PIECE_NOTE and w and h:
                pn = _split_piece_note(lines, vb, good, w, h, x_lo, x_hi, e)
                if pn:
                    notes.append(pn)
            if side_gap and FRAME_SIDE_GAP and not is_door and not pn and one_w is not None and w and h:
                hd = [d for d in vb if abs(_shown(d) - h) <= 0.5]
                sg = _side_gap_fix(lines, hs, one_w, *hd[0]["span"]) if len(hd) == 1 else None
                if sg:
                    mid, left, right, fa, fb = sg
                    wv = int(round(sum(_chain_pieces(mid))))
                    out_ = " · ".join(f"{nm} {int(round(_shown(o))):,}" for nm, o in (("왼쪽", left), ("오른쪽", right)) if o is not None)
                    notes.append(f"창틀이 그려진 구간 {wv:,} 사용: 가로 치수 {w:,} 는 창틀 밖 {out_} 구간(창틀 선 없음)을 포함")
                    w = wv
                    if src is not None:
                        # 창틀 구간을 치수 하나가 재면 단일치수, 여럿을 더했으면 치수합(뒤의 유리 검산이 이 합을 독립 검산으로 치지 않게)
                        src["w"], src["w_dims"] = ("단일치수", [(fa, fb, float(wv))]) if len(mid) == 1 else ("치수합", None)
                elif len(hd) == 1 and opts and opts.get("창틀치수밖끝잰값"):
                    # v67 (7): 한쪽은 창틀 없는 구간(치수 있음), 반대쪽은 창틀이 치수 끝을 지나감(치수 없음) → 그림에서 잰 창틀 길이 + '잰 값' 표시
                    try:
                        from .size_v67 import side_overrun
                        so_ = side_overrun(lines, hs, one_w, *hd[0]["span"], opts.get("_sheet"))
                    except Exception:
                        so_ = None
                    if so_:
                        notes.append(f"창틀이 그려진 길이 {so_[0]:,} 사용(잰 값, 확신 낮음): 가로 치수 {w:,} 가운데 한쪽 {int(round(_shown(so_[1]))):,} 구간은 창틀이 없고, "
                                     f"반대쪽은 창틀이 치수 끝을 {so_[2]:,} 지나감(이 길이는 치수가 없어 그림에서 잼) → 크기 확인")
                        w = so_[0]
                        if src is not None:
                            src["w"], src["w_dims"] = "치수합", None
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
        u.exact_angle = (getattr(t, "exact_angle", t.angle) + 90) % 360
        r.texts.append(u)
    r.segments = [(-sg[1], sg[0], -sg[3], sg[2]) for sg in sheet.segments]
    r.circles = [(-y, x, radius) for x,y,radius in getattr(sheet, "circles", ())]
    r.rects = [(-d, a, -b, c) for a,b,c,d in getattr(sheet, "rects", ())]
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


DOOR_RANGE_RE = re.compile(r"^\s*[A-Z]{0,2}\d{2,4}\s*[~∼]\s*[A-Z]{0,2}\d{2,4}\s*$")      # 문 번호 범위로 적은 줄 'A41~A54'
# v67 (x_h): 번호를 묶어 적은 문 줄. 'A41~A54', 'A-41 ∼ A-54', 'A41-A54'. '-' 로 이은 것은 양쪽에 같은 머리 글자가 있을 때만 범위다('B-41' 은 번호 하나)
DOOR_SPAN_RE = re.compile(r"^\s*+([A-Z]{0,2})-?(\d{2,4})\s*+([~∼～\-])\s*+([A-Z]{0,2})-?(\d{2,4})\s*+$")
DOOR_SPAN_MAX = 100


def door_span(text):
    """번호 범위 글 → (머리 글자, 번호 목록, 못 편 까닭). 범위 글이 아니면 None. 못 폈으면 번호 목록은 []."""
    m = DOOR_SPAN_RE.match(text)
    if not m:
        return None
    head, a, sep, head2, b = m.groups()
    if sep == "-" and (not head or head2 != head):
        return (head, [], "'-' 로 이은 뒤 번호에 같은 머리 글자가 없어 범위인지 모름") if head and not head2 and int(b) > int(a) else None
    if head2 and head2 != head:
        return head, [], "앞뒤 머리 글자가 다름"
    if len(a) != len(b) and (a.startswith("0") or b.startswith("0")):
        return head, [], "앞뒤 번호의 자릿수가 다르고 앞에 0이 있어 번호 표기를 정할 수 없음"
    n = int(b) - int(a) + 1
    if n < 2:
        return head, [], "뒤 번호가 앞 번호보다 크지 않음"
    if n > DOOR_SPAN_MAX:
        return head, [], f"번호가 {n}개라 {DOOR_SPAN_MAX}개를 넘음"
    return head, [f"{i:0{len(a)}d}" for i in range(int(a), int(b) + 1)], ""


# v65 층 칸의 두 줄 글('A동' / '지상 2~17층'). 아래 두 꼴로 글 전체가 읽힐 때만 층을 동 이름 줄로 올린다('상동'·'101동'·'지상 2~17층 제외' 는 아니다)
DONG_RE = re.compile(r"\(?([A-Za-z])동\)?")                   # 빈칸을 뺀 글로
FLOOR_FULL_RE = re.compile(r"(지상|지하)?(\d{1,2})(?:[~∼\-](\d{1,2}))?층|옥탑\d?층|지붕층|B\d{1,2}F?|RF|PH\d?F?")
# 문일람표 비고: 문 수로 보는 말은 '개소' 하나다. 쉼표로 나눈 조각이 모두 아는 글이고 'N개소' 가 하나일 때만 읽는다. 아는 글은 R현장두 판의 비고에 실제로 적힌 것
NOTE_KNOWN = ("갑종방화문",)
PLACES_RE = re.compile(r"\s*([1-9]\d?)\s*개소\s*")
ITEM_RE = re.compile("(?:" + HARDWARE_RE.pattern + "|유리|HW)$")      # 'N EA' 바로 앞이 아는 철물·유리 이름이면 문 수가 아니다('각층 2EA'·'방화문(60분) 2EA'·'총수량 2EA' 는 모름)


# 철물 이름 하나('도어클로저'·'도어 클로저'·'플로어힌지'·'H/W')
HW_NAME = re.compile(r"(?:(?:도어|플로어)\s*)?[가-힣]*(?:" + HARDWARE_RE.pattern + r")|HW|H/W")


def door_qty(text):
    """비고 글에서 문 수로 읽을 QTY_RE 자리(없으면 None). 철물 개수라 건너뛰는 것은 분명한 때만이다: 수가 든 도막(쉼표로 나눈 것)이
    철물 이름과 수뿐이고 둘 사이에 빈칸만 있는 때('도어클로저 2EA', '2EA 힌지'). 그 밖에는(문 이름이 같이 있음, '/'·괄호·'-' 가 낌,
    다른 글이 더 있음) 앞처럼 문 수로 읽는다. 'N개소' 는 늘 문 수다."""
    for q in QTY_RE.finditer(text):
        before = text[:q.start()].split(",")[-1].strip()
        after = text[q.end():].split(",")[0].strip()
        name = before or after
        if q.group(2) == "개소" or (before and after) or not HW_NAME.fullmatch(name):
            return q
    return None


def read_places(note):
    """문일람표 비고 글 → (읽은 결과, 개소). ('읽음', N) 끝까지 아는 글이고 'N개소' 하나 / ('모름', None) 문 수를 못 정함 / ('없음', None) 문 수 표현이 없음(지금까지처럼 문 1개).
    '모름' 은 둘이다: '개소' 가 있으나 위 꼴이 아닌 글, 그리고 '2EA' 처럼 아는 물건 이름(ITEM_RE) 없이 적혀 문 수일 수 있고 _door_list 가 1 이 아닌 수로 읽는 글.
    '1식'·'2짝'·'도어클로저 2EA' 처럼 문 수가 아닌 글은 '없음'."""
    note = note or ""
    if "개소" not in note:
        q = door_qty(note[:300])                                    # _door_list 가 창호 수량을 읽는 식
        if not q or float(q.group(1) or q.group(3)) == 1:
            return "없음", None
        name = re.sub(r"[^가-힣A-Za-z]", "", re.sub("|".join(NOTE_KNOWN), "", re.sub(r"\s", "", note[:q.start()].split(",")[-1])))     # 수 앞에 적힌 물건 이름
        return ("없음" if ITEM_RE.search(name) else "모름"), None
    got = []
    for w in note.split(","):
        m = PLACES_RE.fullmatch(w)
        if m:
            got.append(int(m.group(1)))
        elif re.sub(r"\s", "", w) not in NOTE_KNOWN:
            return "모름", None
    return ("읽음", got[0]) if len(got) == 1 else ("모름", None)


def _floor_known(text):
    """층 글이 아는 층 표기로 끝까지 읽히는가('지상 2~17층', '지하 1층', '옥탑층'). '층별', '지상 2~17층 제외' 는 아니다."""
    t = re.sub(r"\s", "", text)
    m = FLOOR_FULL_RE.fullmatch(t)
    if not m or re.search(r"\d\s+\d", text):
        return False
    if not m.group(2):
        return True
    a, b = int(m.group(2)), int(m.group(3) or m.group(2))
    if a < 1 or (m.group(3) and b <= a):
        return False
    return floors_from_title(t) == [f"B{i}" if m.group(1) == "지하" else f"{i}F" for i in range(a, b + 1)]


def _door_numbers(sheet, hd, hh, bottom=float("inf")):
    """한 번호 열의 (글, 단일 번호 일치, 범위 판독). 못 편 범위는 크기 칸과 대조해 알리되 층 간격에서는 뺀다."""
    spread = _sched_rule(sheet, "문번호범위펴기", False)
    singles, spans = [], []
    for t in sheet.texts:
        if t.angle != 0 or not hd.cy + hh < t.cy < bottom or abs(t.cx - hd.cx) > hh * 5:
            continue
        m = DOOR_NO_RE.match(t.text)
        if m:
            singles.append((t, m, None))
        elif not spread:
            if DOOR_RANGE_RE.match(t.text):
                singles.append((t, None, None))  # 앞 동작: 층 간격에만 사용
        else:
            try:
                sp = door_span(t.text)
            except Exception as ex:
                sp = ("", [], f"번호 글 읽기 오류: {type(ex).__name__}: {ex}")
            if sp:
                spans.append((t, sp))
    if not spread:
        return singles

    xs = [t.cx for t, _, _ in singles] or [hd.cx]
    left, right = min(xs) - hh * 2, max(xs) + hh * 2
    heads = {m.group(1) for _, m, _ in singles}
    ys = sorted(t.cy for t, _, _ in singles)
    spans = sorted([(t, sp) for t, sp in spans if left <= t.cx <= right], key=lambda p: (p[0].cy, p[0].cx, p[0].text))
    i = 0
    while i < len(spans):
        j = i + 1
        while j < len(spans) and spans[j][0].cy - spans[i][0].cy <= hh * 1.2:
            j += 1
        nearest = min(spans[i:j], key=lambda p: abs(p[0].cx - hd.cx))[0]
        for t, sp in spans[i:j]:
            (head, nums, why), own = sp, sp[2]
            if bisect_left(ys, t.cy - hh * 1.2) < bisect_right(ys, t.cy + hh * 1.2):
                why = "같은 줄에 번호 하나가 따로 적힘"
            elif t is not nearest:
                why = "같은 줄에 문 번호 머리글과 더 가까운 범위가 있음"
            elif nums and head in ("", "W", "H", "T", "F", "EL", "CH", "FL", "TH") and head not in heads:
                why = f"같은 표에 '{head}'로 시작하는 단일 번호가 없음" if head else "같은 표에 숫자만 적힌 단일 번호가 없음"
            singles.append((t, None, (head, [] if why else nums, why, why != own)))      # 넷째: 이 함수가 거른 글(옆 칸 글일 수 있음)
        i = j
    return sorted(singles, key=lambda p: (p[0].cy, p[0].cx, p[0].text))


def _floor_column(sheet, hd, hh, fl_x, col, floors, numbers=None):
    """층 칸에서 층 글(floors)이 아닌 글(동 이름 등)을 본다. col·floors 는 위에서 아래 순. 반환 (lead, marks, blank, near).
    lead = {id(문 번호 글): (동 글, 층 글, 표시한 윗줄(blank)이 있는가)}: 동 이름 줄의 바로 아랫줄에 적힌 층을 그 줄의 층으로 보는 것. 아래를 하나도 빠짐없이 갖춘 때만이고, 모자라면 앞 버전처럼 읽고 표시만 한다.
      1. 동 글 전체가 '영문 한 글자 + 동' 이고 그 줄의 문 번호 머리 글자가 같다
      2. 층 글 전체가 아는 층 표기로 읽힌다(_floor_known)
      3. 층 글이 적힌 줄의 문 번호 머리 글자도 같고, 그 줄에 다른 글(동 이름 등)이 없다
      4. 두 줄이 바로 붙은 것이 문 번호 칸을 가로지르는 괘선으로 확인된다(adjacent). 괘선이 없으면 올리지 않는다
      바로 윗줄에도 층 글이 있고 그 줄도 같은 동이면 어느 층의 동 이름인지 모르므로 올리지 않는다.
    marks = [(글, 까닭)]: 층으로 못 읽었거나 층과 잇지 못한 글. 그 글부터 다음 층 글 앞까지의 줄은 앞 묶음의 층으로 세어지므로 그 사실을 적는다.
    blank = {id(문 번호 글): 까닭}: 동 이름 줄 위에 있는 같은 동의 줄인데 층 칸이 비어, 합친 칸에 가운데로 적은 층일 수 있는 줄. 수량은 두고 표시만 한다."""
    if numbers is None:
        numbers = _door_numbers(sheet, hd, hh)
    nos = sorted([t for t, m, sp in numbers if not sp or sp[1]], key=lambda t: t.cy)
    letters = {id(t): m.group(1) if m else sp[0] if sp else None for t, m, sp in numbers}
    gap = min((b.cy - a.cy for a, b in zip(nos, nos[1:]) if b.cy - a.cy > hh * 0.5), default=0)
    near = min(hh, gap * 0.45) if gap else hh                       # 같은 줄로 볼 거리
    ys, cys, fys, at = [n.cy for n in nos], [t.cy for t in col], [f.cy for f in floors], {id(n): i for i, n in enumerate(nos)}
    name = lambda t: t.text.strip()
    dong = lambda t: DONG_RE.fullmatch(re.sub(r"\s", "", t.text))

    def row(t):
        i = bisect_left(ys, t.cy)
        n = min(nos[max(i - 1, 0):i + 1], key=lambda n_: abs(n_.cy - t.cy), default=None)
        return n if n is not None and abs(n.cy - t.cy) <= near else None

    def letter(n):
        return letters[id(n)]

    def lines(x0, x1):
        """x0~x1 을 가로지르는 괘선의 y. 겹쳐 그린 것은 하나로"""
        out = []
        for y in sorted((s[1] + s[3]) / 2 for s in sheet.segments if abs(s[1] - s[3]) < 1 and min(s[0], s[2]) <= x0 and max(s[0], s[2]) >= x1):
            if not out or y - out[-1] > hh * 0.3:
                out.append(y)
        return out

    rules, fl_rules = lines(min((n.x0 for n in nos), default=0), max((n.x1 for n in nos), default=0)), lines(fl_x, fl_x)
    crossing = lambda ys_, a, b: bisect_left(ys_, b.cy) - bisect_right(ys_, a.cy)       # 두 줄 사이의 괘선 수

    def adjacent(a, b):
        """문 번호 줄 a 와 b 가 바로 붙은 두 줄인가: a 가 자기 칸(위아래 괘선)의 가운데에, b 가 바로 다음 칸의 가운데에 있다(사이에 줄이 더 있거나 한 칸 안에 빈 줄이 숨어 있으면 가운데가 아니다)."""
        i = bisect_right(rules, a.cy)
        if i == 0 or i + 1 >= len(rules):
            return False
        return all(abs(n.cy - (p + q) / 2) <= (q - p) * 0.2 for n, p, q in ((a, rules[i - 1], rules[i]), (b, rules[i], rules[i + 1])))

    def others(n, t0):
        """문 번호 줄 n 의 층 칸에 t0 말고 적힌 글(같은 글을 겹쳐 그린 것은 뺀다)."""
        return ", ".join(f"'{name(t)}'" for t in col[bisect_left(cys, n.cy - near):bisect_right(cys, n.cy + near)] if name(t) != name(t0))

    def join(o, a, f, ch):
        """동 글 o(문 번호 줄 a, 머리 글자 ch)의 층이 아랫줄의 층 글 f 인가 → 아닌 까닭('' = 맞음)."""
        b = row(f)
        if b is None:
            return "층 글이 문 번호 줄에 있지 않음"
        if others(b, f):
            return f"그 줄에 다른 글({others(b, f)})이 같이 적힘"
        if letter(b) != ch:
            return f"그 줄의 문 번호 {name(b)} 가 {ch}동 번호가 아님"
        if not crossing(rules, a, b):
            return "두 줄 사이에 문 번호 칸을 가로지르는 괘선이 없어 바로 아랫줄인지 모름"
        return "" if adjacent(a, b) else "바로 아랫줄이 아니거나 사이에 줄이 더 있을 수 있음"

    lead, marks, blank = {}, [], {}
    f_ids, f_rows, c_rows = {id(f) for f in floors}, {id(row(f)) for f in floors}, {id(row(t)) for t in col}
    for o in col:
        a, i = row(o), bisect_right(fys, o.cy + near)
        if id(o) in f_ids or i > bisect_left(fys, o.cy - near) or (a is not None and id(a) in f_rows):
            continue                                                # 층 글이거나, 같은 줄에 층 글이 있음
        m, f = dong(o), floors[i] if i < len(floors) else None
        s = bisect_right(cys, o.cy + near)
        mid = col[s] if s < (len(col) if f is None else bisect_left(cys, f.cy - near)) else None      # 다음 층 글 앞에 적힌 첫 글
        u = floors[i - 1] if i else None                            # 위에 적힌 마지막 층 글
        ua = row(u) if u is not None else None
        if not m:
            marks.append((o, f"층 칸의 층 글을 읽지 못함('{name(o)}')"))
        elif mid is not None and not dong(mid):
            marks.append((o, f"층 칸의 층 글을 읽지 못함('{name(o)}' 아래의 '{name(mid)}')"))
        elif f is None:
            up = a is not None and ua is not None and at[id(ua)] == at[id(a)] - 1
            marks.append((o, f"층 칸의 '{name(o)}' 아래에 층 글이 없음" + (f"(윗줄 {name(ua)} 에 '{name(u)}' 이 적힘)" if up else "")))
        elif not _floor_known(f.text):
            marks.append((o, f"층 칸의 층 글을 끝까지 읽지 못함('{name(o)}' 아래의 '{name(f)}')"))
        else:
            ch, top, b = m.group(1).upper(), [], row(f)
            why = (f"사이에 다른 글('{name(mid)}')이 적힘" if mid is not None else "동 이름이 문 번호 줄에 있지 않음" if a is None else
                   f"이 줄에 다른 글({others(a, o)})이 같이 적힘" if others(a, o) else
                   f"이 줄의 문 번호 {name(a)} 가 {ch}동 번호가 아님" if letter(a) != ch else join(o, a, f, ch))
            if not why and ua is not None and letter(ua) == ch and crossing(rules, ua, a) <= 1:
                why = f"윗줄에도 층 글 '{name(u)}' 이 적힘"
            if a is not None and b is not None and letter(a) == letter(b) == ch and not others(b, f):       # 아래 층 글도 이 동의 것일 때, 바로 위에 이어진 같은 동이고 층 칸이 빈 줄들
                j = at[id(a)] - 1
                while j >= 0 and letter(nos[j]) == ch and id(nos[j]) not in c_rows:
                    top.append(nos[j])
                    j -= 1
            open_ = True                                            # 층 칸에 괘선 없이 동 이름 줄까지 이어지는가
            for n, below in zip(top, [a] + top):
                open_ = open_ and not crossing(fl_rules, n, below)
                if open_:
                    blank.setdefault(id(n), f"층 칸이 비었고 아래 '{name(o)}' 줄과의 사이에 층 칸의 괘선이 없어 아래의 '{name(f)}' 이 이 줄의 층일 수 있음")
                elif ua is None or letter(ua) != ch:                # 앞 묶음이 다른 동이거나 없음
                    blank.setdefault(id(n), f"층 칸이 비어 아래 '{name(o)}' 의 '{name(f)}' 이 이 줄의 층인지 확인 못 함")
            if why:
                marks.append((o, f"층 칸 '{name(o)}' 의 층이 아래의 '{name(f)}' 인지 확인 못 함({why})"))
            else:
                lead[id(a)] = (o, f, any(id(n) in blank for n in top))
    return lead, marks, blank, near


def _door_list(sheet):
    """문 번호 목록형 일람표(층별 | 문 번호 | 적용실 명 | 문 크기 W x H | … | 비고): 한 줄이 문 하나.
    수량은 1(비고에 'N개소' 가 있으면 그 수), 층별 칸이 '지상 2~17층' 처럼 여러 층이면 층수만큼 곱한다.
    층 글 바로 윗줄에 동 이름만 적혀 있으면('A동' / '지상 2~17층') 그 층은 동 이름 줄부터 시작한다(v65, R현장 A01. 조건은 _floor_column).
    크기가 없는 줄('창호입면도참조 (ASD-1)')은 창호 일람표 쪽 부호이므로 넣지 않는다."""
    heads = sorted([t for t in sheet.texts if t.angle == 0 and DOOR_NO_HEAD.match(re.sub(r"\s", "", t.text))], key=lambda t: t.cx)
    if not heads:
        return []
    SZ = r"\s*(\d{1,2},?\d{3}|\d{3})\s*[xX×*]\s*(\d{1,2},?\d{3}|\d{3})\s*"
    sizes = [(t, m) for t in sheet.texts if t.angle == 0 for m in [re.fullmatch(SZ, t.text)] if m]
    x1 = getattr(sheet, "bounds", (0, 0, sheet.width, sheet.height))[2]
    out, seen = [], set()
    spread = bool(_sched_rule(sheet, "문번호범위펴기", False))      # v67 (x_h)
    pending, unread = [], []
    counted = {}  # 부호 → 실제로 남긴 줄과 동·층 표시. 동 이름은 알림에만 쓰고 수량은 늘리지 않는다.

    def keep_door(it, places, dong, label):
        """이미 센 층은 해당 문에 표시하고, 안 센 층만 '부호(2)'로 더한다."""
        code, new = it.code, it.door_floors
        earlier = counted.setdefault(code, [])
        if not earlier:
            earlier.append((it, dong, label))
            return True
        no = it.type + it.number
        have = frozenset().union(*(old.door_floors or () for old, _, _ in earlier))
        if bool(have) != bool(new):
            unread.append(f"문일람표에 번호 {no} 이 여러 줄인데 {'앞' if not have else '뒤'}줄의 층을 몰라 뒤줄을 세지 못함, 확인")
        for old, prev, prev_label in earlier:
            names = f"({prev}·{dong})" if prev and dong and prev != dong else ""
            if (new and old.door_floors and new & old.door_floors) or (label and label == prev_label):
                note = f"문일람표에 번호 {no} 이 같은 층에 두 번 있음{names} → 한 번만 셈, 확인"
            elif names and not (new and old.door_floors):
                note = f"문일람표에 번호 {no} 이 두 동에 있음{names}. 같은 층인지 모름 → 한 번만 셈, 확인"
            else:
                continue
            if note not in old.notes:
                old.notes.append(note)
        if not (have and new and new - have):
            return False
        rest = new - have
        it.code = f"{code}({len(earlier) + 1})"
        it.qty = places * len(rest)
        it.door_floors = frozenset(rest)
        it.notes.append(f"번호 {code} 가 다른 층의 줄에도 있음 → 안 센 {len(rest)}개 층만 {it.code} 로 더함, 확인")
        earlier.append((it, dong, label))
        return True
    for hi, hd in enumerate(heads):
        hh = max(hd.y1 - hd.y0, 1e-9)
        prev_x = heads[hi - 1].cx if hi else None
        bottom = float("inf")
        if spread:
            # 바로 아래 표에 적힌 단일 번호로 위 표의 범위를 풀지 않는다.
            bottom = min((o.cy for o in heads if o.cy > hd.cy + hh and abs(o.cx - hd.cx) <= hh * 5), default=bottom)
            prev_x = max((o.cx for o in heads if o.cx < hd.cx and abs(o.cy - hd.cy) <= hh * 2), default=None)
        next_x = min([o.cx for o in heads if o.cx > hd.cx + hh * 10], default=x1)
        # 이 묶음의 '층별' 칸: 문 번호 머리글 왼쪽 (앞 묶음 머리글 오른쪽)
        fl_head = [t for t in sheet.texts if re.sub(r"\s", "", t.text) in ("층별", "층", "FLOOR") and abs(t.cy - hd.cy) <= hh * 2
                   and t.cx < hd.cx and (prev_x is None or t.cx > prev_x)]
        fl_x = max(fl_head, key=lambda t: t.cx).cx if fl_head else None
        right = next_x - ((hd.cx - fl_x) if fl_x is not None else hh * 4) - hh * 2
        fl_col = sorted([t for t in sheet.texts if fl_x is not None and t.angle == 0 and abs(t.cx - fl_x) <= (hd.cx - fl_x) * 0.6
                         and hd.cy + hh < t.cy < bottom], key=lambda t: t.cy)
        floors = [t for t in fl_col if re.search(r"층|[BP]\d|RF|PH", t.text)]
        dongs = [(u.cy, m_.group(1).upper() + "동") for u in fl_col
                 if spread and (m_ := DONG_RE.search(re.sub(r"\s", "", u.text)))]
        numbers = _door_numbers(sheet, hd, hh, bottom)
        lead, marks, blank, near = {}, [], {}, 0.0
        if len(floors) < len(fl_col):                      # 층 글이 아닌 글(동 이름 등)이 층 칸에 있을 때만
            lead, marks, blank, near = _floor_column(sheet, hd, hh, fl_x, fl_col, floors, numbers)
        mys = [o.cy for o, _ in marks]
        for t, m, span in numbers:
            if not (m or span):
                continue
            row = [(s_, sm) for s_, sm in sizes if abs(s_.cy - t.cy) <= hh * 1.2 and t.cx < s_.cx < right]
            if not row or (span and not span[1]):
                if span:
                    # 창호 일람표를 보라는 줄('창호입면도참조')은 번호 하나짜리 줄과 같이 여기서 세지 않는다
                    if row or (not span[3] and not any("참조" in u.text for u in sheet.texts if abs(u.cy - t.cy) <= hh * 1.2 and t.cx < u.cx < right)):
                        fl = [f_ for f_ in floors if f_.cy <= t.cy + hh * 1.2]
                        unread.append(f"문 번호 범위 줄 '{t.text.strip()}' 을 세지 못함(크기 {row[0][0].text.strip() if row else '못 읽음'}, "
                                      f"층 {fl[-1].text.strip() if fl else '못 읽음'}; {span[2] or '크기 칸을 못 읽음'})")
                continue
            s_, sm = min(row, key=lambda x: x[0].cx)
            w, hg = int(sm.group(1).replace(",", "")), int(sm.group(2).replace(",", ""))
            if span:
                typ, number = span[0] or "D", span[1][0]
                code = f"{typ}-{number}"
            else:
                typ, number = m.group(1) or "D", m.group(2)
                code = f"{typ}-{number}"
                if code in seen and not spread:
                    continue
            line = [u for u in sheet.texts if u.angle == 0 and u is not t and abs(u.cy - t.cy) <= hh * 1.2 and t.cx < u.cx < right]
            qty, notes, src = 1.0, [f"문 번호 목록에서 읽음 ('{t.text.strip()}', {s_.text.strip()})"], ""
            for u in line:
                q = door_qty(u.text)
                if q:
                    qty = float(q.group(1) or q.group(3))
                    notes.append(f"비고 '{u.text.strip()}' → {qty:g}개소")
                    src = u.text.strip()
                    break
            places = qty
            fl = [f_ for f_ in floors if f_.cy <= t.cy + hh * 1.2]
            fl_txt = fl[-1].text.strip() if fl else ""
            if id(t) in lead:
                dg, up_f, above = lead[id(t)]
                if up_f.text.strip() != fl_txt:
                    fl_txt = up_f.text.strip()
                    notes.append(f"층 칸 '{dg.text.strip()}' 은 동 이름 → 바로 아래 줄의 '{fl_txt}' " + ("을 이 줄의 층으로 봄(층 칸이 빈 윗줄도 같은 층인지는 확인 필요)" if above else "이 이 줄부터임"))
            fm = re.search(r"(\d{1,2})\s*[~∼-]\s*(\d{1,2})\s*층", fl_txt)
            fm = fm if fm and int(fm.group(2)) > int(fm.group(1)) else None
            k = bisect_right(mys, t.cy + near) - 1             # 이 줄이나 그 위에 적힌 마지막 표시. 그 뒤에 층 글이 또 있으면 이 줄 것이 아니다
            mk = marks[k][1] if k >= 0 and (not fl or mys[k] > fl[-1].cy) else blank.get(id(t))
            if mk and id(t) not in lead:                   # 층으로 못 읽은 글이 있는 묶음: 앞 버전처럼 앞 묶음의 층으로 세고 그 사실을 적는다
                notes.append(mk + (f" → 앞 묶음의 층('{fl_txt}')으로 센 수량을 그대로 둠, 확인 필요" if fl_txt else " → 층수를 곱하지 않음, 확인 필요"))
            if fm:
                n = int(fm.group(2)) - int(fm.group(1)) + 1
                notes.append(f"층별 '{fl_txt}' → {n}개 층 × {qty:g}")
                qty *= n
            name = min([u for u in line if u.cx < s_.cx and re.search(r"[가-힣A-Za-z]", u.text)], key=lambda u: u.cx, default=None)
            it = ScheduleItem(code=code, type=typ, number=number, name="문", location=(fl_txt + " " + (name.text.strip() if name else "")).strip(),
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
            if places != 1 and read_places(it.door_cols.get("비고", src)) != ("읽음", places):      # 수량은 그대로 두고, 아는 꼴이 아닌 글을 개소로 읽은 것만 표시
                it.notes.append((f"비고 '{it.door_cols['비고']}'" if src in cols.get("비고", ()) else f"비고 칸이 아닌 '{src}'") + f" 을 {places:g}개로 읽음, 확인 필요")
            it.layout = "doorlist"
            it.region = (t.x0, t.y0, s_.x1, t.y1)
            it.tag_box = (t.x0, t.y0, t.x1, t.y1)
            it.region_sheet = sheet
            if spread:
                known = fl_txt and not (mk and id(t) not in lead) and _floor_known(fl_txt)
                it.door_floors = frozenset(floors_from_title(re.sub(r"\s", "", fl_txt))) if known else None
                dong = next((d for y, d in reversed(dongs) if y <= t.cy + hh * 1.2), "")
                # 'A동 지상 2층'처럼 한 글로 적힌 두 줄도 같은 층인지 표시만 한다.
                label = DONG_RE.sub("", re.sub(r"\s", "", fl_txt), count=1)
                if (mk and id(t) not in lead) or not _floor_known(label):
                    label = ""
                pending.append((t, span, it, places, dong, label))
            else:
                seen.add(code)
                out.append(it)
    # 번호 하나짜리 줄 우선. 양쪽 표를 합쳐 위에서 아래로, 같은 줄이면 왼쪽부터 읽는다.
    pending.sort(key=lambda p: (bool(p[1]), p[0].cy, p[0].cx, p[0].text))
    for t, span, base, places, dong, label in pending:
        if not span:
            if keep_door(base, places, dong, label):
                out.append(base)
            continue
        text, head, numbers = t.text.strip(), span[0], span[1]
        typ = head or "D"
        dup, made = [], []
        for n in numbers:
            it = copy.copy(base)
            it.code, it.number = f"{typ}-{n}", n
            it.notes = [f"문 번호 목록에서 읽음 ('{text}' → {head}{n}, {base.width} x {base.height})"] + base.notes[1:]
            it.door_cols = dict(base.door_cols)
            it.width_candidates, it.height_candidates = [base.width], [base.height]
            it.door_range, it.door_range_word = text, head + n
            if keep_door(it, places, dong, label):
                made.append(it)
            else:
                dup.append(head + n)
        if dup:
            say = f"'{text}' 의 번호 {', '.join(dup)} 은 목록의 다른 줄에 있어 더하지 않음, 확인"
            unread.append("문 번호 범위 줄 " + say)
            for it in made:
                it.notes.append(say)
        out += made
    if spread:
        sheet.door_range_unread = unread
    return out


def _whole_or_none(sheet, items, what, step):
    """v70: 다 읽은 부호를 고치는 단계가 중간에 실패하면 반쯤 고친 값을 남기지 않고 앞 단계 값으로 되돌린다."""
    keep = list(items)
    was = [{k: v.copy() if isinstance(v, (list, dict, set)) else v for k, v in it.__dict__.items()} for it in keep]
    try:
        return step()
    except Exception as ex_:
        for it, d in zip(keep, was):
            it.__dict__.clear()
            it.__dict__.update(d)
        items[:] = keep
        sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"{what}: {type(ex_).__name__}: {ex_}"]
        return items


def parse_tag_schedule(sheet):
    if _sched_rule(sheet, "상세도규격괘선", False) and getattr(sheet, "detail_grid", False):
        try:
            from .detail_grid import grid_items
            return grid_items(sheet)
        except Exception as ex_:
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"상세도 규격표 읽기 실패: {ex_}"]
            return []
    sw_ = [bool(_sched_rule(sheet, k, False)) for k in ("줄여그린치수글", "안내그림치수빼기", "끊어그린두줄")]
    if any(sw_):
        from . import loosedims
        try:
            loosedims.prepare(sheet, *sw_)
        except Exception as ex_:
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"줄여 그린 치수 읽기 실패: {type(ex_).__name__}: {ex_}"]
    items = _parse_tag_schedule_v67(sheet)
    from . import size_a68
    size_a68.apply_items(items, sheet)          # v68 p2: 크기 보정(스위치가 모두 꺼지면 아무것도 안 함)
    if _sched_rule(sheet, "부호속크기글", False):
        def step():
            from .newform import apply_tag_sizes
            apply_tag_sizes(sheet, items, find_tags, chain_sums, _shown)
            return items
        items = _whole_or_none(sheet, items, "부호 속 크기 글 읽기 실패", step)
    if _sched_rule(sheet, "규격열표", False):
        def step():
            from .newform import apply_wh_table
            apply_wh_table(sheet, items, find_tags)
            return items
        items = _whole_or_none(sheet, items, "W·H 열 표 읽기 실패", step)
    if any(_sched_rule(sheet, k, False) for k in ("이어그린부호구간", "도곽밖설명행", "빈구간양옆틀조각", "하단날개조각")):
        def step():
            from .unfolded70 import revise
            return revise(sheet, items)
        items = _whole_or_none(sheet, items, "전개 그림 확인 실패", step)
    if _sched_rule(sheet, "창틀모서리검산", False):
        def step():
            from . import framesize
            framesize.apply(sheet, items, DOOR_TYPES, *(bool(_sched_rule(sheet, k, False)) for k in ("폭치수없는칸재기", "띄운끝구간빼기", "둥근머리높이", "두른선속창틀", "남의치수안씀", "부호사이로읽기")))
            return items
        items = _whole_or_none(sheet, items, "창틀 모서리 검산 실패", step)
    if sw_[0]:
        def step():
            loosedims.shortened(sheet, items)
            return items
        items = _whole_or_none(sheet, items, "줄여 그린 창의 빈 구간 확인 실패", step)
    if sw_[2] and (getattr(sheet, "split_rows", None) or getattr(sheet, "open_totals", None)):
        def step():
            loosedims.apply_rows(sheet, items)
            return items
        items = _whole_or_none(sheet, items, "두 줄로 나눠 그린 창 읽기 실패", step)
    if _sched_rule(sheet, "칸안여러그림", False):
        def step():
            from . import multifig
            multifig.apply(sheet, items, DOOR_TYPES, bool(_sched_rule(sheet, "층나눈그림", False)))
            return items
        items = _whole_or_none(sheet, items, "칸 안 여러 그림 읽기 실패", step)
    from .sched_w2 import post                  # v70: 옆 표·글 규격, 삭제 칸, MATCH LINE (스위치가 모두 꺼지면 아무것도 안 함)
    post(sheet, items)
    return items


def _parse_with_xrefs(sheet):
    """X 표 가운데 부호(문 참조)를 빼고 읽는다. 빼면 그림을 잇는 방향까지 바뀔 수 있으므로(다른 현장 일람표에서 커튼월이 한 칸씩 밀림),
    빼지 않고 읽었을 때 폭·높이가 다 나온 다른 부호의 크기가 하나라도 달라지면 그 장은 빼지 않은 결과를 쓴다.
    커튼월은 옆 그림과 기둥 간격 치수가 섞이기 쉬워, 빼서 새로 나온 크기를 쓰지 않는다(빼지 않고 읽은 그대로)."""
    errs = list(getattr(sheet, "v67_errors", []))
    sheet._xref_codes, sheet._xref_off = set(), False
    items = _parse_tag_schedule(sheet)
    codes = set(sheet._xref_codes)
    if not codes:
        return items

    def sizes(got):
        return {it.code: (it.width, it.height) for it in got if it.width and it.height and it.code.split("(")[0] not in codes}
    with_ = sizes(items)
    sheet.v67_errors, sheet._xref_off = list(errs), True
    plain = _parse_tag_schedule(sheet)
    bad = sorted(c for c, wh in sizes(plain).items() if with_.get(c) != wh)
    if bad:
        sheet.x_ref_note = f"그림의 X 표 가운데 부호 {', '.join(sorted(codes))} 를 문 참조로 빼면 {', '.join(bad)} 의 크기가 달라져 빼지 않음"
        return plain
    sheet.v67_errors, sheet._xref_off = list(errs), False
    sheet.x_ref_note = f"그림의 X 표 가운데 부호 {', '.join(sorted(codes))} 는 그 자리 문을 가리키는 글로 보고 이 장에서 읽지 않음"
    from .silent_drop import CURTAIN
    keep = {it.code: it for it in plain if it.type in CURTAIN and not (it.width and it.height)}
    got = [keep.get(it.code, it) for it in _parse_tag_schedule(sheet)]
    try:                                 # 그 문 자리가 든 창을 적어 둔다(면적·유리에 겹쳐 있음을 알리기만, takeoff/xref_doors.py)
        from .xref_doors import attach
        sheet.xref_left = attach(got, getattr(sheet, "_xref_at", []))
    except Exception as ex_:
        sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"창 그림 속 문 자리 적기 실패: {type(ex_).__name__}: {ex_}"]
    return got


def _parse_tag_schedule_v67(sheet):
    dl = _door_list(sheet)
    if len(dl) >= 5:
        return dl
    if sum(1 for t in sheet.texts if t.angle == 270) > 0.5 * len(sheet.texts) and not find_tags(sheet, horizontal_only=True):
        rot = _rotated(sheet)
        if find_tags(rot):
            items = _parse_with_xrefs(rot)
            sheet.tag_direction = rot.tag_direction
            sheet.tag_candidates = [(c, y, -x, h, why) for c,x,y,h,why in rot.tag_candidates]
            for it in items:
                for nm in ("region", "tag_box"):
                    b = getattr(it, nm, None)
                    if b:
                        setattr(it, nm, (b[1], -b[2], b[3], -b[0]))
                it.region_sheet = sheet
                it.notes.append("도곽을 90° 돌려 그린 일람표 → 바로 세워 읽음")
            return items
    items = _parse_with_xrefs(sheet)
    try:                                 # v68 p7: 문 크기·조각 규격 등 다시 확인(size_b68, rules 일람표칸 스위치)
        from . import size_b68
        size_b68.apply(items, sheet)
    except Exception as ex_:
        sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"v68 크기 확인 실패: {type(ex_).__name__}: {ex_}"]
    return items


def _cell_or_same(sheet, fn):
    def run(lines, c, *a, **k):
        try:
            return fn(lines, c, *a, **k)
        except Exception as ex_:
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"칸 옆선 확인 실패: {type(ex_).__name__}: {ex_}"]
            return c, False
    return run


def _parse_tag_schedule(sheet):
    tags = find_tags(sheet)
    if not tags:
        return _table_rows(sheet, set(), 1)
    # v67 (b2): 그림 칸 구석의 변형 부호 + 'W= n x H= m' 글은 줄·칸 찾기에서 빼고(윗칸 그림의 주인으로 읽히지 않게), 끝에서 글 규격으로 올린다
    v67_vars = []
    if _sched_rule(sheet, "변형부호글규격", True):
        try:
            from . import sched_v67
            tags, v67_vars = sched_v67.split_variant_tags(sheet, tags)
        except Exception as ex_:
            v67_vars = []
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"변형 부호 글 읽기 실패: {type(ex_).__name__}: {ex_}"]
    # v46 (4): 칸 안 작은 표의 부호 글은 그림 칸의 주인이 아니다 → 줄·칸 찾기에서 빼고, 다 읽은 뒤 부모 칸에 붙인다.
    # 부모(번호에 '-k' 없는 부호)의 머리 태그가 표 밖에 따로 있는 표만.
    # v68 b1: 그림의 X 표 가운데 적은 부호는 그 자리 문 참조(머리 부호 아님). rules.json '일람표칸'.'X표참조부호' (takeoff/form_grid.py)
    if _sched_rule(sheet, "X표참조부호", False) and sheet.segments and not getattr(sheet, "_xref_off", False):
        from .form_grid import x_refs
        drop_ = x_refs(sheet, tags)
        sheet._xref_codes = {t[0] for t in tags if id(t) in drop_}
        sheet._xref_at = [(t[0], t[3].cx, t[3].cy) for t in tags if id(t) in drop_]
        tags = [t for t in tags if id(t) not in drop_]
        if not tags:
            return _table_rows(sheet, set(), 1)
    minis = []
    if MINI_TABLE:
        hm = statistics.median([t[3].y1 - t[3].y0 for t in tags])
        for tb in _mini_tables(sheet, tags, hm):
            ids = {id(t) for r in tb["rows"] for t in r["texts"][:2]}
            heads = [t for t in tags if t[0] == tb["base"] and id(t[3]) not in ids and id(t[4]) not in ids]
            if len(heads) != 1:
                continue
            minis.append(tb)
            tags = [t for t in tags if id(t[3]) not in ids and id(t[4]) not in ids]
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
    rev_fig_ids = set()
    if fig_of and _sched_rule(sheet, "그림밑부호거꾸로", False):
        # v70: 그림 밑 부호가 위, 명칭 칸 부호가 아래인 칸
        try:
            from .sched_w2 import reverse_fig
            all_ = tags + [t for v in fig_of.values() for t, _ in v]
            fo_, fi_ = {k: list(v) for k, v in fig_of.items()}, set(fig_ids)
            rev_ = reverse_fig(sheet, all_, fo_, fi_, lines0, h0, _fig_box)
            if rev_:
                tags = [t for t in all_ if id(t) not in fi_]
                nocomb |= {id(v[0][0]) for k, v in fig_of.items() if k in nocomb and k not in fo_}
                fig_of, fig_ids, rev_fig_ids = fo_, fi_, rev_
        except Exception as ex_:
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"거꾸로 놓인 그림 부호 읽기 실패: {type(ex_).__name__}: {ex_}"]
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
    sub_info = {}
    use_inner_sub = INNER_SUB_TAG and bool(_sched_rule(sheet, "칸안보조부호", True))
    use_sides = bool(_sched_rule(sheet, "칸옆선확인", False))          # v70: 칸 옆선이 칸 높이를 지나는지(takeoff/cellsides.py)
    if use_sides:
        from .cellsides import DETAIL, fix as fix_sides, open_right, beside_label
        named_ = [t for t in sheet.texts if DETAIL.fullmatch(t.text)]
        fix_sides, open_right, beside_label = (_cell_or_same(sheet, f) for f in (fix_sides, open_right, beside_label))
        from .newform import SHAPE as SHAPE_NAME
        shape_at = [(t.cx, t.cy) for t in sheet.texts if t.angle == 0 and SHAPE_NAME.match(re.sub(r"\s", "", t.text))]
    use_open = bool(_sched_rule(sheet, "오른쪽테두리없는표", False))
    for _pass in range(2):
        side_lost, moved_side = set(), {}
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
            lines.raw, lines.circles = sheet.segments, getattr(sheet, "circles", None) or ()      # v66: 사선·원을 봐야 하는 판독(_drawn_in_box)용
            if P3_HWROW:
                # 표 왼쪽(모든 부호 글자보다 왼쪽)에 적힌 '부속 철물' 행 이름
                min_x0 = min(t[3].x0 for t in tags)
                hw_labels = [t for t in sheet.texts if t.angle == 0 and HWROW_RE.match(re.sub(r"\s", "", t.text)) and t.x1 <= min_x0 + lines.tol]
            votes = {"above": 0, "below": 0}
            for tg in tags:
                tb = _tbox(tg)
                got = {}
                for dirn in ("above", "below"):
                    c = shape_cell(lines, tb, dirn, h, x0, x1, y0, y1)
                    c0_ = c
                    if c and use_sides:
                        c = fix_sides(lines, c, tb, [o[3].cx for o in tags if o is not tg and abs(o[3].cy - tg[3].cy) <= h * 1.5], h, x0, x1, sheet.dims,
                                      tag_boxes=[_tbox(o) for o in tags if o is not tg], y_min=y0, y_max=y1, texts=named_)[0]
                    drop_side = bool(c0_ and c is None)          # v70: 창틀 선을 칸 옆선으로 잡았고 칸막이도 없는 표 → 방향 투표에만 쓰고 칸은 버린다
                    if drop_side:
                        c = c0_
                    if use_sides and use_open and not drop_side:
                        c = open_right(lines, c, tb, [o[3].cx for o in tags if o is not tg and abs(o[3].cy - tg[3].cy) <= h * 1.5], dirn, h, x0, x1, y0, y1, sheet.dims, [_tbox(o) for o in tags if o is not tg])[0]
                    if use_sides and c and shape_at and not drop_side and _sched_rule(sheet, "행이름열옆그림", False):
                        c = beside_label(lines, c, tb, [_tbox(o) for o in tags if o is not tg and abs(o[3].cy - tg[3].cy) <= h * 1.5], shape_at, x1, sheet.dims, [_tbox(o) for o in tags if o is not tg])[0]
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
                    if drop_side and c:
                        c = None
                        side_lost.add((id(tg), dirn))
                    if c and c0_ != c:
                        # v70: 옆선을 고쳐 넓힌 칸 → 방향 투표는 고치기 전 칸으로 하고, 이 부호만 따로 방향을 뒤집는 근거로도 쓰지 않는다(다음 줄 부호의 그림일 수 있다)
                        moved_side[(id(tg), dirn)] = c0_ is not None and any(c0_[0] <= t.cx <= c0_[2] and c0_[1] <= t.cy <= c0_[3] and NUM_RE.match(t.text) for t in sheet.texts)
                    got[dirn] = (c, nd)
                cells[id(tg)] = got
                a, b = (got[d_][1] > 0 and moved_side.get((id(tg), d_), True) for d_ in ("above", "below"))
                if a and not b:
                    votes["above"] += 1
                elif b and not a:
                    votes["below"] += 1
            cell_layout = "above" if votes["above"] >= votes["below"] else "below"
        sub_info = {}
        if use_inner_sub and cells and lines is not None:
            # v56 1단계: 칸 안 위쪽 보조 부호는 참조 부호 판정보다 먼저 가르고 그 판정에서 뺀다.
            # 부호 목록에서는 빼지 않는다(빼면 줄 간격·열 폭이 다시 계산되어 이웃 칸 경계까지 바뀐다 — O현장 AW-8·AW-10·ACW-1).
            # 본 루프에서 이 부호의 줄만 만들지 않고, 머리 부호의 위쪽 경계 계산에서만 이 부호의 줄을 뺀다.
            sub_info = _inner_sub_tags(tags, rows, cells, lines, sheet, h, protected, cell_layout, col_bounds, y0)
        if _pass == 0 and REF_IN_FIG and cells:
            drop_, ref_info = _ref_tags_in_cells(tags, cells, rows, lines, sheet, h, protected | set(sub_info))
            if _sched_rule(sheet, "행이름줄부호", False):
                try:
                    from .newform import tags_in_figure
                    more_ = {k: v for k, v in tags_in_figure(sheet, [t for t in tags if id(t) not in drop_ and id(t) not in sub_info]).items() if k not in protected}
                    more_ = {k: v for k, v in more_.items() if id(v) not in more_}
                except Exception as ex_:
                    more_ = {}
                    sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"그림 속 부호 가리기 실패: {type(ex_).__name__}: {ex_}"]
                for o_ in [t for t in tags if id(t) in more_]:
                    drop_.add(id(o_))
                    ref_info.setdefault(id(more_[id(o_)]), []).append(o_[0])
            if drop_:
                tags = [t for t in tags if id(t) not in drop_]
                cells = {}
                continue
        break
    sub_split = {id(v["parent"]): v["split"] for v in sub_info.values()}     # 머리 부호 id → 오른쪽 경계(보조 부호 그림 앞 틈)
    # 입면도 위치 판정: 맨 윗줄 태그 위 영역 vs 맨 아랫줄 태그 아래 영역
    top_row, bot_row = rows[0], rows[-1]
    up = sum(len(dims_in(*col_bounds(tg, top_row), top_row[0] - pitch, top_row[0] - h)) for tg in top_row[1])
    down = sum(len(dims_in(*col_bounds(tg, bot_row), bot_row[0] + h * 4, bot_row[0] + pitch)) for tg in bot_row[1])
    layout = "above" if up >= down else "below"
    if cells and (votes["above"] or votes["below"]):
        layout = cell_layout
    label_dir = by_dims = None
    if _sched_rule(sheet, "행이름방향", False):
        # v70: 표 왼쪽 행 이름 순서('형태' 가 맨 위인지 맨 아래인지)로 그림이 부호 줄 위인지 아래인지 정한다. 칸 투표보다 먼저
        try:
            from .newform import label_direction
            label_dir = label_direction(sheet, tags)
        except Exception as ex_:
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"행 이름 방향 읽기 실패: {type(ex_).__name__}: {ex_}"]
        if not label_dir and _sched_rule(sheet, "치수로그림방향", False) and sheet.dims:
            try:
                from .newform import dims_direction
                dim_dir = dims_direction(sheet, rows, col_bounds, h)
            except Exception as ex_:
                dim_dir = None
                sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"치수로 그림 방향 읽기 실패: {type(ex_).__name__}: {ex_}"]
            if dim_dir and dim_dir != layout:
                sheet.label_dir_note = f"부호마다 치수가 있는 쪽을 세어 그림이 부호 줄 {'위' if dim_dir == 'above' else '아래'}에 있다고 봄(칸 모양으로 본 방향과 다름)"
                layout = dim_dir
                by_dims = "above" if dim_dir == "above" else None      # 장 전체로 '위'라고 센 것은 부호마다 다시 뒤집지 않는다
        if label_dir and label_dir != layout:
            sheet.label_dir_note = f"표의 행 이름 순서로 그림이 부호 줄 {'위' if label_dir == 'above' else '아래'}에 있다고 봄(칸 모양으로 본 방향과 다름)"
            layout = label_dir
        else:
            label_dir = None                  # 같으면 앞 버전 그대로
    label_dir = label_dir or by_dims

    items = []
    used_q = set()          # v33 QTY_ROW_FILL: 어느 부호의 개수로 이미 읽었거나(P4 쌍 줄은 건너뛴 글 포함) 쓴 개수 글
    sheet_layout = layout
    use_empty_skip = EMPTY_CELL_SKIP and bool(_sched_rule(sheet, "빈칸건너뛰기", True))
    use_side_clamp = SIDE_COL_CLAMP and bool(_sched_rule(sheet, "옆열침범차단", True))
    _nr_cfg = _sched_rule(sheet, "좁은칸구제비율", None)
    narrow_ratio = (0.35 if _nr_cfg is False else float(_nr_cfg)) if _nr_cfg is not None else NARROW_CELL_RATIO
    use_mullion_exact = MULLION_EXACT_X and bool(_sched_rule(sheet, "창틀선거리탐색", True))
    use_tx_fallback = BELOW_GAP_TX_FALLBACK and bool(_sched_rule(sheet, "문빈구간치수선보완", True))
    # v56 (2단계, L현장 CAW-1): 층 레벨 선 칸 늘리기 보완 4개 + 날개 치수 조각
    lvl_kw = dict(paired=LEVEL_V56 and bool(_sched_rule(sheet, "레벨선짝선", True)),
                  sect_ok=LEVEL_V56 and bool(_sched_rule(sheet, "레벨선단면표기허용", True)),
                  rule_split=LEVEL_V56 and bool(_sched_rule(sheet, "레벨선아래행괘선", True)),
                  head_band=LEVEL_V56 and bool(_sched_rule(sheet, "레벨선머리치수띠", True)))
    use_wing_pieces = LEVEL_V56 and bool(_sched_rule(sheet, "조각날개치수", True))
    # v66: 규칙표에 없으면 꺼짐(앞 버전과 같음)
    use_side_gap = bool(_sched_rule(sheet, "창틀밖끝구간제외", False))
    use_step_dims = bool(_sched_rule(sheet, "치수로확인한단", False))
    item_of = {}            # v56 1단계: 머리 부호 id → ScheduleItem (칸 안 보조 부호가 사양·개구부 규격을 비교할 때)
    for ri, row in enumerate(rows):
        for tg in row[1]:
            if id(tg) in sub_info:
                continue          # v56 1단계: 칸 안 보조 부호는 머리 부호 줄 뒤에 따로 만든다(_inner_sub_items)
            code, typ, num, tt, nt = tg
            p1_info, p2_gap, p1_box, p4_pair, qty_t = None, None, None, None, None
            my_subs = {k for k, v in sub_info.items() if v["parent"] is tg}
            grouped = bool(re.search(r"[,/]", nt.text))      # '1,3' 같은 묶음 태그: 사양 행 표시용, 크기는 안 잼
            # 태그별 방향: 한쪽에만 치수가 든 입면 칸이 있으면 그쪽, 아니면 시트 전체 판정
            got = cells.get(id(tg), {}) if cells else {}
            na, nb = got.get("above", (None, 0))[1], got.get("below", (None, 0))[1]
            layout = "above" if (na and not nb) else "below" if (nb and not na) else sheet_layout
            if layout != sheet_layout and (id(tg), layout) in moved_side:
                layout = sheet_layout
            if label_dir:
                layout = label_dir
            left, right = col_bounds(tg, row)
            # 같은 열의 이전/다음 태그 행으로 영역 제한
            if layout == "above":
                prev = [r[0] for r in rows[:ri] if any(col_bounds(o, r)[0] <= tt.cx <= col_bounds(o, r)[1] or
                                                        left <= o[3].cx <= right for o in r[1])
                        and not (my_subs and all(id(o) in my_subs for o in r[1]))]     # v56: 자기 칸 안 보조 부호 줄은 위 경계가 아니다
                top = (max(prev) + h * 6) if prev else y0
                # 종류가 위에 있으면 바로 그 줄 앞에서 끊는다. 아래 번호를 기준 삼으면
                # 머리행의 숫자까지 그림 치수에 섞인다. 기본 양식의 기존 경계는 유지한다.
                bottom = tt.cy - h * 1.2
            else:
                nxt = [r[0] for r in rows[ri + 1:] if any(left <= o[3].cx <= right for o in r[1])]
                top = max(tt.cy, nt.cy) + h * 1.2
                bottom = (min(nxt) - h * 1.2) if nxt else min(y1, tt.cy + pitch)
                if len(rows) == 1 and _sched_rule(sheet, "한줄장칸늘리기", False):
                    try:
                        from .sched_w2 import extend_bottom
                        bottom = extend_bottom(sheet, left, right, bottom, h, y1)
                    except Exception as ex_:
                        sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"한 줄 장 칸 늘리기 실패: {type(ex_).__name__}: {ex_}"]
            c = cells.get(id(tg), {}).get(layout, (None, 0))[0] if cells else None
            if use_empty_skip and c and lines is not None:
                near_e = max(h * 1.5, min(pitch * FAR_PITCH, h * 8)) if FAR_PITCH else h * 1.5
                c = _skip_empty_cell(c, tg, tags, cells, sheet, lines, layout, sheet_layout, h, y0, y1, near_e)
            lvl_note = None
            lvl_b0 = (c[3] - lines.tol) if (c and lines is not None) else None
            if LEVEL_LINE_EXT and c and layout == "below" and lines is not None:
                # v36: 이 부호의 그림 방향을 정한 뒤 이 칸만 층 레벨 선 너머로 늘린다 (방향 투표·참조 부호 제거는 원래 칸으로 끝난 뒤)
                c, lvl_note = _level_ext(c, tg, tags, sheet, lines, h, y1,
                                         max(h * 1.5, min(pitch * FAR_PITCH, h * 8)) if FAR_PITCH else h * 1.5, **lvl_kw)
            dleft = left
            vright = right + h * 0.5  # 세로 치수선 측정점 x 의 오른쪽 한계 (이웃 부호 경계 바로 너머까지만: 옆 칸 치수 혼입 방지)
            same = [o[3].x0 for o in row[1] if o[3].x0 > tt.x0 + h]
            hright = right + h
            clamped_right = False
            if NARROW_CELL_H and c and (c[2] - c[0]) <= h * NARROW_CELL_H:
                c = None              # 태그 바로 옆의 작은 글상자(사양 칸)를 그림 칸으로 잘못 잡은 것 → 부호 간격으로 대신
            if c and (right - left) > h * 12 and (c[2] - c[0]) < narrow_ratio * (right - left) \
                    and not any(o is not tg and abs(o[3].cx - tt.cx) <= h * 12 and abs(o[3].cy - tt.cy) <= h * 12 for o in tags) \
                    and any(d["o"] == "v" and c[0] <= d["tx"] <= c[2] and c[1] <= d["ty"] <= c[3] for d in sheet.dims) \
                    and not any(d["o"] == "h" and c[0] <= d["tx"] <= c[2] and c[1] <= d["ty"] <= c[3] for d in sheet.dims):
                if (c[2] - c[0]) < 0.35 * (right - left):
                    if any(d["o"] == "h" and c[2] < d["tx"] <= right and c[1] - h * 4 <= d["ty"] <= c[3] + h * 4 for d in sheet.dims):
                        # 좁은 띠 안에는 세로 치수만 있고 가로 치수는 그 바로 오른쪽(같은 부호 간격 안)에 있을 때만
                        # 칸이 부호 간격의 1/3 도 안 된다: 그림의 창틀 세로선을 칸 벽으로 잘못 본 것(R현장2021 AW-17: 칸 벽과 창틀 사이 좁은 띠만 잡힘)
                        c = None
                else:
                    # v55 (3단계, 검토자 검토): 35%~55% 구간은 창 폭 기준(MIN_SIZE 이상) 가로 치수의 왼끝이 의심한 오른벽(c[2])과 맞닿을 때만
                    abut_tol = max(lines.tol * 4, h * 1.5) if lines is not None else h * 1.5
                    if any(d["o"] == "h" and d["val"] >= MIN_SIZE and c[2] < d["tx"] <= right
                           and c[1] - h * 4 <= d["ty"] <= c[3] + h * 4
                           and abs(d["span"][0] - c[2]) <= abut_tol for d in sheet.dims):
                        c = None
            if c and c[3] - c[1] > h * 8:
                # 가로: 이웃 부호 간격(left,right)과 표 칸의 교집합, 세로: 표 칸
                prev = [o[3].x0 for o in row[1] if o[3].x0 < tt.x0 - h]
                orig_right = right
                widened = False
                if not same:          # 오른쪽에 다른 부호가 없으면 표 칸 끝까지 (넓은 커튼월 등)
                    new_r = c[2] - lines.tol
                    if new_r > orig_right + lines.tol:
                        widened = True
                    right = new_r
                left, right = max(left, c[0] + lines.tol), min(right, c[2] - lines.tol)
                dleft = (c[0] + lines.tol) if not prev else left
                vright = right + h * 0.5
                hright = right + h
                top, bottom = c[1] + lines.tol, c[3] - lines.tol
                # 행 사이 괘선이 없어 칸이 다음 부호 줄까지 이어진 양식: 칸 안(같은 열)에 다른 부호가 있으면 그 줄 앞에서 끊는다
                def _over(o):
                    if grouped or o[0] == code or id(o) in my_subs:
                        return False          # 묶음 태그(20/21) 칸 안의 개별 그림 태그, 같은 부호의 두 번째 태그, v56 칸 안 보조 부호는 경계가 아니다
                    if (id(tg), layout) in moved_side and c[0] < o[3].x0 and o[3].x1 < c[2] and o[3].x0 - tt.x0 > h * 12 \
                            and not any(v_[1] for v_ in cells.get(id(o), {}).values()):
                        return False          # v70: 넓힌 칸의 그림 속에 적힌 참조 부호(머리 부호 자리가 아니고 자기 치수도 없음)
                    return _over0(o)

                def _over0(o):
                    """다른 줄의 부호 o 가 이 칸의 x 범위에 걸치는지: 범위 안에 있거나, 밖에 있어도 그 줄에서는 이 칸의 옆벽(세로 괘선)이 끊겨 있으면."""
                    if left - h <= o[3].cx <= right + h:
                        return True
                    if c[0] - h <= o[3].cx <= c[2] + h:
                        # 같은 칸 안의 옆 열 부호(한 칸에 부호 여럿). 다만 가로 괘선이 없어 두 줄이 한 칸으로 잡힌 것이면 다른 줄의 머리 부호다:
                        # 그 부호 줄을 지나는 세로선이 이 부호의 폭 안에 없고, 줄의 위와 아래에 폭 치수가 따로 있다
                        y_, on = o[3].cy, lambda a_, b_: any(d["o"] == "h" and d["val"] >= MIN_SIZE and left - h <= d["tx"] <= right + h and a_ < d["ty"] < b_ for d in sheet.dims)
                        return not any(left + h < vx < right - h and a_ < y_ < b_ for vx, a_, b_ in lines.v) and on(c[1], y_ - h) and on(y_ + h, c[3])
                    wall = c[0] if o[3].cx < c[0] else c[2]
                    segs_ = [(a_, b_) for vx, a_, b_ in lines.v if abs(vx - wall) <= lines.tol * 2 and b_ - a_ > h * 8
                             and a_ - lines.tol <= tt.cy <= b_ + lines.tol]
                    if not segs_:
                        return False          # 옆벽이 긴 괘선이 아니면(그림 선 조각 등) 판단하지 않는다
                    return not lines.has_v(wall, o[3].cy)      # 줄마다 끊어 그린 괘선도 있으므로 그 줄에 벽이 있는지만 본다
                if layout == "below":
                    inner_tags = [o for o in tags if o is not tg
                                  and max(tt.cy, nt.cy) + h * 12 < min(o[3].cy, o[4].cy) < c[3] - h and _over(o)]
                else:
                    inner_tags = [o for o in tags if o is not tg
                                  and c[1] + h < max(o[3].cy, o[4].cy) < min(tt.cy, nt.cy) - h * 12 and _over(o)]
                if use_side_clamp and widened and inner_tags \
                        and all(min(o[3].x0, o[4].x0) >= orig_right - h * 0.5 and o[3].cx > tt.x1 + h * 5 for o in inner_tags):
                    # v55 (2단계): 오른쪽 확장으로 옆 열 부호만 걸린 경우 — 세로 높이를 자르지 않고 가로 경계를 옆 열 앞에서 복원
                    tag_x0 = min(min(o[3].x0, o[4].x0) for o in inner_tags)
                    cut_x = min(orig_right, tag_x0 - h * 0.5)
                    dims_ = getattr(sheet, "dims", None) or ()
                    cross_h = any(d["o"] == "h" and d["val"] >= MIN_SIZE and d["span"][0] < cut_x - h and d["span"][1] > cut_x + h
                                  and c[1] - h * 4 <= d["ty"] <= c[3] + h for d in dims_)
                    if layout == "above":
                        o_edge = max(max(o[3].cy, o[4].cy) for o in inner_tags)
                        strip_h = any(d["o"] == "h" and d["val"] >= MIN_SIZE and d["span"][0] >= cut_x - h and d["span"][1] <= c[2] + h
                                      and o_edge < d["ty"] <= bottom + h for d in dims_)
                    else:
                        o_edge = min(min(o[3].cy, o[4].cy) for o in inner_tags)
                        strip_h = any(d["o"] == "h" and d["val"] >= MIN_SIZE and d["span"][0] >= cut_x - h and d["span"][1] <= c[2] + h
                                      and top - h <= d["ty"] < o_edge for d in dims_)
                    if cut_x > left + h * 4 and not cross_h and not strip_h:
                        right = min(right, cut_x)
                        lim_x = tag_x0 - lines.tol
                        vright = min(right + h * 0.5, lim_x)
                        hright = min(right + h, lim_x)
                        clamped_right = True
                        inner_tags = []
                if layout == "below":
                    inner = [min(o[3].cy, o[4].cy) for o in inner_tags]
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
                    inner = [max(o[3].cy, o[4].cy) for o in inner_tags]
                    if inner:
                        top = max(top, max(inner) + h * 1.2)
            if id(tg) in sub_split and sub_split[id(tg)] < right:
                # v56 1단계: 같은 칸 오른쪽 그림은 칸 안 보조 부호의 것 → 머리 부호는 틈(split) 왼쪽 그림만 (v55 SIDE_COL_CLAMP 와 같은 방식)
                right = sub_split[id(tg)]
                vright, hright = min(vright, right), min(hright, right)
                clamped_right = True
            region = [] if grouped else [t for t in sheet.texts if left <= t.cx <= right and top <= t.cy <= bottom]
            # 세로 치수 글자는 그림 왼쪽(칸 왼쪽 끝까지)에 적히므로 범위를 넓힌다
            region_v = [] if grouped else [t for t in sheet.texts if dleft - h <= t.cx <= right and top <= t.cy <= bottom]
            is_door = bool(re.search(r"D", typ)) or typ in ("ST", "SH", "FSH", "OHD")
            w, wc, _ = _pick(_horizontal_chains(region))
            hgt, hc, dropped = _pick(_vertical_chains(region_v), drop_bottom=not is_door)
            dnotes = []
            wsrc, wsrc_w = None, None          # v59 (가)2: 폭 출처(단일치수/치수합/조각합/그림틀) — 결과 폭은 바꾸지 않고 기록만
            vbd_src = None                     # v67 (나): 세로 사슬의 창틀 없는 띠(size_from_dims 가 남김)
            us_src = None                      # v67 x: 위쪽 좁은 띠(size_from_dims 가 남김)
            strip_ok = False                   # 그 띠의 조각 규격을 붙였는가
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
                if rd and not same and not clamped_right:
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
                    wsrc_ = {}
                    dw, dh, dnotes = size_from_dims(rd, is_door, lines, door_gap_tx=use_tx_fallback, src=wsrc_, side_gap=use_side_gap, opts=_v67_opts(sheet))
                    wsrc = wsrc_.get("w") or "기타"          # v60 (가)6: 폭을 고른 자리에서 남긴 출처(메모 글을 찾지 않음)
                    vbd_src = wsrc_.get("vbands")
                    us_src = wsrc_.get("ustrip")
                    if P2_WALL and lines is not None and dw and wsrc == "치수합":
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
                            wsrc = None
                    # 전개도(모서리 각도 표시 '90°' 가 있는 긴 진열창): 줄·조각으로 나뉜 총치수를 모두 더한다
                    if dw and not grouped and id(tg) not in nocomb:
                        # 이 칸 안에 그려진 치수선·각도 표시만 본다 (옆 칸·윗 칸 것이 섞이면 남의 창을 더하게 된다: R현장AW-9)
                        dd_, twice = [d for d in rd if top <= d["ty"] <= bottom and left <= d["tx"] <= hright], ""
                        if _sched_rule(sheet, "한그림두치수줄", False):
                            try:
                                from . import onefigure70
                                dd_, twice = onefigure70.strip(dd_, _dev_segments(dd_, h), sheet, (left, top, hright, bottom))
                            except Exception as ex_:
                                sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"두 번 적은 치수 줄 확인 실패: {type(ex_).__name__}: {ex_}"]
                        dev = development_width(dd_, h)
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
                        own_note = None
                        if PIECE_OWN_TAG and dev and dev[0] > dw + 10:
                            # v46 (6): 조각 가운데 별도 부호가 가리키는 것은 이 부호의 조각이 아니다
                            segs_ = [d for row_ in _dev_segments(dd_, h)
                                     for d in row_ if any(abs(round(d["val"]) - v) <= 0.5 for r_ in dev[1] for v in r_)]
                            drop_, own_note = _own_tag_piece(code, tags, segs_, (left, top, right, bottom), h)
                            if drop_:
                                kept_ = [d for d in segs_ if not any(d is x for _, x in drop_)]
                                kv = sum(int(round(_shown(d))) for d in kept_)
                                own_note = ("한 칸에 그림 조각 " + "+".join(f"{int(round(_shown(d))):,}" for d in segs_) + f" = {dev[0]:,} 이 있으나 "
                                            + ", ".join(f"'{o[4].text.strip()} / {o[3].text.strip()}' 표시가 붙은 조각 {int(round(_shown(x))):,} 은 별도 부호 {o[0]} 의 그림"
                                                        for o, x in drop_)
                                            + f" → {code} 폭은 나머지 조각 " + "+".join(f"{int(round(_shown(d))):,}" for d in kept_)
                                            + (f" = {kv:,}" if len(kept_) > 1 else "") + " (조각 합에서 뺌)")
                                if len(kept_) > 1:
                                    dev = (kv, [[int(round(_shown(d))) for d in kept_]])
                                elif kept_:
                                    dw = kv
                                    dev = None
                                    wsrc = "단일치수"
                                else:
                                    dev, own_note = None, own_note + " — 남는 조각이 없음, 확인 필요"
                                dnotes = [n for n in dnotes if "이어진 가로 치수 합" not in n] + [own_note]
                                own_note = None
                        if dev and dev[0] > dw + 10:
                            if own_note:
                                dnotes.append(own_note)        # 별도 부호가 있으나 조각을 못 정함: 합은 그대로, 미확정 표시
                            dnotes = [n for n in dnotes if "이어진 가로 치수 합" not in n] + [
                                ("펼쳐 그린 그림(모서리 각도 표시 있음)" if corner else "한 칸에 조각으로 나눠 그린 그림") + ": 줄·조각별 총치수 " +
                                " / ".join("+".join(str(v) for v in r) for r in dev[1]) + f" = {dev[0]} (한 조각만 읽으면 {dw}; 치수 없는 틈은 더하지 않음 → 확인)" + (f". 같은 그림에 다시 적은 줄 {twice} 은 더하지 않음" if twice else "")]
                            dw = dev[0]
                            wsrc = "조각합"
                    # 치수 객체가 이 칸에 있으면 그 값만 쓴다 (글자 기반 추정은 옆 칸 치수 글자를 집어올 수 있음)
                    w, hgt, dropped = dw, dh, False
                    wsrc_w = w
                    wc = sorted({round(d["val"]) for d in rd if d["o"] == "h" and d["val"] >= MIN_SIZE})
                    hc = sorted({round(d["val"]) for d in rd if d["o"] == "v" and d["val"] >= MIN_SIZE})
            if id(tg) in fig_of and lines is not None:
                # v28 P1: 머리 부호 칸이 아니라 그림 밑(옆) 부호가 가리키는 그림 틀의 치수. 한 틀 밑에 부호 둘(AW-2, AW-2-1)이면 둘 다 그 틀.
                res = [_fig_box(lines, getattr(sheet, "dims", None) or [], fg, by_, h, deep=id(fg) in rev_fig_ids) for fg, by_ in fig_of[id(tg)]]
                where = {"below": "그림 아래", "right": "그림 오른쪽"}
                boxes = {tuple(round(v) for v in r["box"]) for r in res if r["box"]}
                old = f"{w or '-'}×{hgt or '-'}"
                if len(boxes) == 1 and all(r["box"] for r in res):
                    r = res[0]
                    p1_box = r["box"]
                    w, hgt, dropped = r["W"], r["H"], False
                    wsrc, wsrc_w = "그림틀", w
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
            lo_y, hi_y = min(tt.cy, nt.cy) - h * 2.5, max(tt.cy, nt.cy) + h * 6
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
            spec_band = _spec_band(band, tg, row, tags, sheet, h) if SPEC_TRIM else band
            spec = " ".join(t.text for t in spec_band if not QTY_RE.fullmatch(t.text.strip()))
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
                    if id(tg) in sub_split:
                        sq_ = [x for x in sq_ if x[1].cx <= sub_split[id(tg)]]     # v56: 보조 부호 쪽(틈 오른쪽) 개소 글은 머리 부호 것이 아님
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
                # v56: 계단 모양 커튼월은 양쪽 끝 창틀 높이가 달라 위 검사를 구조적으로 통과할 수 없다 → 띠를 모두 읽었고(잘림 없음)
                #      전체 높이가 고른 높이와 같고 맨 왼쪽·오른쪽 띠 하나가 전체 높이를 덮을 때만 높이를 남긴다(AW-23 형 층 높이 사슬은 그대로 비움)
                sb_ = None
                if use_wing_pieces and w and lines is not None:
                    sb_ = _stepped_bands(lines, lvl_rd, w, (left, top, right, bottom), h, exact_x=use_mullion_exact, wing=True)
                tolv_ = max(30, hgt * 0.002)
                if sb_ and sb_.get("stepped") and not sb_.get("cut") and sb_.get("total_h") \
                        and all(hh for _, hh, _c in sb_["bands"]) and abs(sb_["total_h"] - hgt) <= tolv_ \
                        and (abs(sb_["bands"][0][1] - sb_["total_h"]) <= tolv_ or abs(sb_["bands"][-1][1] - sb_["total_h"]) <= tolv_):
                    lvl_note += (f" / 계단 모양: 그림 전체 높이 {hgt:,} (띠 " + " / ".join(f"{v:,}×{hh:,}" for v, hh, _c in sb_["bands"])
                                 + ", 한쪽 끝 띠 창틀이 전체 높이를 덮음 → 높이 유지)")
                else:
                    lvl_note += f" / 고른 높이 {hgt:,} 의 양 끝이 창틀 세로선의 위·아래 끝과 맞지 않음 → 높이 비움, 확인 필요"
                    hgt = None
            lq, lq_note = (None, None)
            if LABEL_QTY:
                try:
                    lq, lq_note = _label_qty(sheet, tg, tags, left, right, top, bottom, h)
                except Exception as ex_:
                    lq, lq_note = None, f"일람표 수량 라벨 읽기 실패: {ex_}"
                if lq is not None and qty is not None:
                    # 단위가 붙은 개수 글(개소·EA)을 이미 읽었다: 같으면 그대로, 다르면 둘 다 적고 일람표 개수는 기존 값
                    lq_note = None if lq == qty else f"일람표 {lq_note} 와 단위 붙은 개수 글 {qty:g} 가 다름 → 확인"
                    lq = None
            it = ScheduleItem(code=code, type=typ, number=num, name="", location="",
                              width=w, height=hgt, qty=qty, frame="", glass="", hardware="",
                              sheet=f"{sheet.title} (도곽 {sheet.index})",
                              width_candidates=wc, height_candidates=hc)
            if size_note:
                it.notes.append(size_note)
            if lq is not None:
                it.label_qty, it.label_qty_raw = lq, lq_note          # v46 (3) 비교 전용 (run.py 가 교차검증 '일람표 계' 칸에만 씀)
            elif lq_note:
                it.notes.append(lq_note)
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
            it.tag_box = _tbox(tg)
            it.side_lost = (id(tg), layout) in side_lost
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
            it.width_src = wsrc if (wsrc and w and w == wsrc_w) else ("기타" if w else None)
            if us_src and us_src.get("unsure") and written:      # 글로 적힌 규격이 있으면 그 값(산출기준). 비우지 않는다
                it.notes = [n.replace(f"크기를 비움({us_src['w']:,}×{us_src['total']:,} 가 바깥 치수)", "글로 적힌 규격 사용") for n in it.notes]
            if us_src and us_src.get("unsure") and it.height == us_src["total"] and not written:
                it.width_candidates = sorted(set(list(it.width_candidates or []) + [it.width or 0]) - {0})
                it.height_candidates = sorted(set(list(it.height_candidates or []) + [it.height]))
                it.width = it.height = it.stepped = it.vbands = None
                w = hgt = None
            if vbd_src and it.width and it.height == vbd_src["total"] and not grouped:      # v67 (나): 크기가 그 판독 그대로일 때만 조각을 붙인다
                it.vbands = dict(vbd_src, w=int(it.width))
            if lines is not None and not grouped and it.width and it.height and not written and lvl_rd \
                    and getattr(it, "vbands", None) is None and _sched_rule(sheet, "반복폭띠", False):
                try:
                    from .size_v67 import repeated_width
                    rw_ = repeated_width(lines, lvl_rd, it.width, it.height, sheet)
                except Exception:
                    rw_ = None
                if rw_:
                    g_ = rw_[1]
                    it.notes.append(f"창틀 폭 {rw_[0]:,} 이 여러 높이에 되풀이됨: 읽은 폭 {it.width:,} 의 양옆 띠는 창틀 밖. 높이는 세로 치수 사슬 합 {g_['total']:,} "
                                    f"(창틀 조각 {'+'.join(f'{v:,}' for v in g_['frames'])}, 창틀 없는 띠 {len(g_['gaps'])}곳은 뺌). 읽은 값 {it.width:,}×{it.height:,} 대신")
                    it.width, it.height = rw_[0], g_["total"]
                    w, hgt = it.width, it.height
                    it.vbands = {"total": g_["total"], "frames": list(g_["frames"]), "gaps": list(g_["gaps"]), "w": rw_[0]}
                    dnotes = [n for n in dnotes if "조각으로 나눠 그린" not in n]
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
            if len(lv) < 3 and _sched_rule(sheet, "층레벨영문표기", False):
                # v67 (2): 영문 층 레벨 글('1ST S.L', 'PHR .SL')은 한 줄에 줄지어 있을 때만(글 높이 3배 안, 자리 3곳 이상) 쓴다.
                # 나란한 두 그림의 층 레벨 글이 섞여 가로로 퍼진 것(S/079 CW-5W)은 쓰지 않는다
                lv2 = [t for t in sheet.texts if left - h <= t.cx <= right + h and top - h <= t.cy <= bottom + 3 * h and LEVEL_RE_V67.search(t.text)]
                if len(lv2) >= 3 and max(t.cy for t in lv2) - min(t.cy for t in lv2) <= 3 * h \
                        and len({round(t.cx / (h * 2)) for t in lv2}) >= 3:
                    lv = lv2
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
                    ev = _frame_through_level(sheet, lines, lvl_rd, reg_, h, exact_x=use_mullion_exact)
                    if ev:
                        it.multistorey_evidence = ev
                clip_, lines_s, rd_s, reg_s = None, lines, lvl_rd, reg_
                if _sched_rule(sheet, "상세스케치제외", False):
                    try:
                        from .size_v67 import detail_clip, clip_lines, sketch_dims
                        clip_ = detail_clip(lvl_rd, lines, _dim_scale(lvl_rd), it.width)
                        if clip_:
                            lines_s = clip_lines(lines, *clip_)
                            skh_ = {id(d) for d in sketch_dims(lvl_rd, *clip_, _dim_scale(lvl_rd), it.width)}     # 스케치의 가로 치수도 함께 뺌
                            rd_s = [d for d in lvl_rd if id(d) not in skh_ and (d["o"] == "h" or (d["span"][0] >= clip_[0] - lines.tol and d["span"][1] <= clip_[1] + lines.tol))]
                            reg_s = (left, max(top, clip_[0] - lines.tol), right, min(bottom, clip_[1] + lines.tol))
                    except Exception:
                        clip_, lines_s, rd_s, reg_s = None, lines, lvl_rd, reg_
                if STEPPED_CW and it.width and not getattr(it, "vbands", None):     # 검토자 r1-8: 세로 조각이 확정된 창에 겹쳐 붙이지 않음
                    sb = _stepped_bands(lines_s, rd_s, it.width, reg_s, h, exact_x=use_mullion_exact,
                                        wing=bool(use_wing_pieces and lvl_note),
                                        written=use_step_dims and (True if not is_door else
                                                                   "door" if _sched_rule(sheet, "치수로확인한단_문", False) else False))   # v67 (8): 문 옆 고정창도
                    if sb and clip_:
                        try:
                            from .size_v67 import snap_bands, SNAP_MM
                            sb = snap_bands(sb, rd_s, it.height, _dim_scale(rd_s))
                            hs_ = [hh for _, hh, _c in sb["bands"]]
                            if all(hs_) and max(hs_) - min(hs_) <= 2 * SNAP_MM:
                                sb = None          # 스케치를 빼면 띠 높이 차이가 없다: 네모난 창
                        except Exception:
                            sb = None
                        it.notes.append("그림 칸의 따로 그린 상세 스케치(떨어진 작은 치수)는 창틀 높이에서 뺌")
                    if not _step_whole(sb, it.height):
                        sb = None
                    if us_src and not us_src.get("unsure") and it.width == us_src["w"] and it.height == us_src["total"]:
                        try:
                            from .size_v67 import strip_stepped
                            got_ = strip_stepped(us_src, us_src["w"], us_src["x0"])
                            if got_ and _step_whole(got_, it.height):
                                sb, strip_ok = got_, True
                        except Exception:
                            pass
                    if sb:
                        it.stepped = dict(sb, h=it.height)          # 읽을 때의 높이: 뒤에 바뀌면 띠를 쓰지 않음(pieces._step_off)
                        bl = " / ".join(f"{v:,}×{hh:,}" if hh else (f"{v:,}×(칸 밖으로 이어짐)" if c_ else f"{v:,}×(창틀 못 읽음)")
                                        for v, hh, c_ in sb["bands"])
                        if sb.get("by_dim"):
                            it.notes.append(f"단이 진 창: 띠마다 창틀 위·아래 끝에 맞춰 적힌 세로 치수가 다름 → 띠별 폭×높이 {bl} "
                                            f"(띠별 면적 합 {sb['area']:.1f}㎡). 크기 칸 {it.width:,}×{(format(it.height, ',') if it.height else '-')} 은 바깥 치수")
                        elif sb["stepped"] and sb.get("total_h"):
                            it.notes.append(f"계단 모양 커튼월(띠마다 창틀 높이가 다름): 높이 칸 {it.height or '-'} 은 일부 띠의 높이일 수 있음, "
                                            f"그림 전체 높이 {sb['total_h']:,}. 띠별 폭×높이 {bl} (띠별 면적 합 {sb['area']:.1f}㎡, 크기 칸 W×H 와 다름) "
                                            "→ 대표 규격 확인(질문모음 57)")
                        else:
                            it.notes.append(f"계단 모양 커튼월일 수 있음: 폭 조각 {bl} — 일부 띠의 창틀이 읽은 칸 밖으로 이어지거나 못 읽음 "
                                            "→ 일람표 그림에서 띠별 높이 확인(질문모음 57)")
            # v67 (6): 모서리 각도 표시가 있는 펼친 그림인데 읽은 폭이 그림보다 훨씬 짧으면(가로 총치수 없음) 한 조각 값을 확정처럼 내지 않고 크기를 비운다
            if getattr(it, "fold_marks", 0) and it.width and it.height and not getattr(it, "stepped", None) \
                    and not written and _sched_rule(sheet, "펼친그림크기검산", False):
                try:
                    from .size_v67 import unfolded_short
                    us_ = unfolded_short(sheet, (left, top, right, bottom), it.width, lvl_rd)
                except Exception:
                    us_ = None
                if us_:
                    it.notes.append(f"펼친 그림(모서리 각도 표시 {it.fold_marks}곳)인데 가로 총치수가 없음: 읽은 {it.width:,}×{it.height:,} 은 한 조각의 값이고 "
                                    f"유리·고정 표시는 가로 약 {int(round(us_ / 10.0)) * 10:,} 에 걸쳐 있음 → 크기를 비움, 구간별 폭·높이를 일람표 그림에서 읽을 것")
                    it.width_candidates = sorted(set(list(it.width_candidates or []) + [it.width]))
                    it.height_candidates = sorted(set(list(it.height_candidates or []) + [it.height]))
                    it.unfolded_blank = (it.width, it.height)
                    it.width = it.height = it.vbands = None
                    w = hgt = None
            # 검토자 r1-5: 위·아래 일부 폭 띠로 높이를 유지했는데 띠별 조각을 못 붙였으면 전체 네모로 확정하지 않는다
            if us_src and not us_src.get("unsure") and it.width and it.height == us_src["total"] and not strip_ok \
                    and not getattr(it, "vbands", None) and not written:
                it.notes.append(f"위·아래 일부 폭에만 창틀이 이어지는데 띠별 조각 규격을 만들지 못함 → {it.width:,}×{it.height:,} 를 네모 창으로 확정하지 않고 비움, 확인 필요")
                it.width_candidates = sorted(set(list(it.width_candidates or []) + [it.width]))
                it.height_candidates = sorted(set(list(it.height_candidates or []) + [it.height]))
                it.width = it.height = it.stepped = None
                w = hgt = None
            if it.width and it.height and lines is not None and not grouped and not getattr(it, "stepped", None) \
                    and not getattr(it, "vbands", None) \
                    and not written and _sched_rule(sheet, "치수위고정창", False) and lvl_rd:
                try:
                    from .size_v67 import over_top
                    xw_ = [d for d in lvl_rd if d["o"] == "h" and abs(_shown(d) - it.width) <= 0.5]
                    ot_ = over_top(lines, lvl_rd, it.height, xw_[0]["span"][0] - lines.tol * 2, xw_[0]["span"][1] + lines.tol * 2,
                                   sheet) if len(xw_) == 1 else None
                except Exception:
                    ot_ = None
                if ot_:
                    it.notes.append(f"창틀이 적힌 높이 {it.height:,} 위로 {ot_[0]:,} 더 그려져 있음(고정 표시 있음, 치수 없음) → "
                                    f"그림에서 잰 전체 {ot_[1]:,} 사용(잰 값, 확신 낮음), 확인 필요")
                    it.height = hgt = ot_[1]
            if grouped and gsplit:
                it.notes.append(f"묶음 태그({nt.text}): 칸 안 그림을 왼쪽부터 번호 순서로 나눠 치수 산정")
            elif grouped:
                it.notes.append(f"묶음 태그({nt.text})의 사양 행 - 크기는 개별 그림 태그에서")
            elif (not w or not hgt) and not p1_info and not p2_gap:
                it.notes.append("치수 자동인식 실패")
            items.append(it)
            if id(tg) in sub_split:
                item_of[id(tg)] = (it, written, band, (left, top, right, bottom))
    if sub_info:
        items = _inner_sub_items(items, sub_info, item_of, sheet, lines, h, used_q, use_tx_fallback)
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
    # v67 (b2): 행 이름이 칸마다 되풀이되거나 부호가 철물 행 옆 자기 상자에 있는 양식의 철물 칸(기존 양식으로 읽힌 칸은 그대로)
    if lines is not None and _sched_rule(sheet, "칸마다행이름_철물", True):
        try:
            from . import sched_v67
            sched_v67.hw_rows(items, sheet, lines, h, HWROW_RE)
        except Exception as ex_:
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"칸마다 행 이름 철물 읽기 실패: {type(ex_).__name__}: {ex_}"]
    for it in items:
        for nm in ("_hw_ctx", "_head_ctx"):
            if hasattr(it, nm):
                delattr(it, nm)
    # 개소 행에 단위 없이 숫자만 적힌 것('9'): 다른 부호의 '3EA X 4F = 12EA' 같은 수량 글자와 같은 행(y)에 있는 맨숫자를 수량으로
    tag_numbers = {id(tag[4]) for tag in tags}
    qty_rows = {round(t.cy / h) for it in items for t in getattr(it, "_band", []) if QTY_FORMULA_RE.search(t.text) and
                (lambda m: m.group(2) or m.group(4) or m.group(5))(QTY_FORMULA_RE.search(t.text))}
    for it in items:
        band = getattr(it, "_band", [])
        if it.qty is None and qty_rows:
            bare = [t for t in band if id(t) not in tag_numbers and round(t.cy / h) in qty_rows and re.fullmatch(r"\d{1,3}", t.text.strip())]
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
        for nm in ("head_qty", "head_qty_issue", "head_loc", "label_qty", "label_qty_raw"):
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
    # v46 (4): 작은 표를 부모 칸에 붙인다 (표가 부모 그림 칸 안에 있을 때만)
    for tb in minis:
        par = [it for it in items if it.code == tb["base"] and getattr(it, "tag_box", None) and getattr(it, "region", None)]
        bx = tb["box"]
        cx_, cy_ = (bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2
        par = [it for it in par if it.region[0] - h * 4 <= cx_ <= it.region[2] and it.region[1] - h <= cy_ <= it.region[3] + h]
        if len(par) != 1:
            # 부모 칸을 정하지 못함: 변형 부호는 크기 없이 올리고 표시만
            for r in tb["rows"]:
                if r["code"] == tb["base"] or r["code"] in by:
                    continue
                it = ScheduleItem(code=r["code"], type=r["typ"], number=r["num"], name="", location="", width=None, height=None,
                                  qty=None, frame="", glass="", hardware="", sheet=f"{sheet.title} (도곽 {sheet.index})",
                                  width_candidates=[r["w"]], height_candidates=[])
                it.label_qty, it.label_qty_raw = r["q"], f"작은 표 {r['raw']}"
                N = r["texts"][0]
                it.tag_box, it.region_sheet = (N.x0, N.y0, N.x1, r["texts"][1].y1), sheet
                it.notes.append(f"작은 표 {r['raw']} 가 {tb['base']} 의 그림 칸 안에 있는지 정하지 못함 → 크기 비움, 확인 필요")
                items.append(it)
                by[it.code] = it
            continue
        for it in _apply_mini_table(tb, par[0], sheet, h):
            if it.code in by:
                continue
            items.append(it)
            by[it.code] = it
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
    # v67 (b2): 변형 부호 글 규격 올리기, 지운 칸(X표) 표시
    if v67_vars:
        n0_ = len(items)
        try:
            from . import sched_v67
            sched_v67.add_variant_items(items, v67_vars, sheet, h, lines)
        except Exception as ex_:
            del items[n0_:]
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"변형 부호 글 올리기 실패: {type(ex_).__name__}: {ex_}"]
            for v_ in v67_vars:      # 부호가 결과에서 사라지지 않게 글 규격만으로 올린다(사양·주인 칸 없음)
                it_ = ScheduleItem(code=v_["tag"][0], type=v_["tag"][1], number=v_["tag"][2], name="", location="", width=v_["w"], height=v_["h"],
                                   qty=None, frame="", glass="", hardware="", sheet=f"{sheet.title} (도곽 {sheet.index})",
                                   width_candidates=[v_["w"]], height_candidates=[v_["h"]])
                it_.spec_text, it_.region_sheet = "", sheet
                it_.notes.append(f"글로 적힌 규격 {v_['w']}×{v_['h']} 만 읽음(변형 부호 판독 오류로 그림 칸·사양을 못 정함), 확인 필요")
                items.append(it_)
    if lines is not None and _sched_rule(sheet, "지운칸표시", True):
        try:
            from . import sched_v67
            sched_v67.mark_struck(items, sheet, lines, h)
        except Exception as ex_:
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"지운 칸 표시 실패: {type(ex_).__name__}: {ex_}"]
    return items
