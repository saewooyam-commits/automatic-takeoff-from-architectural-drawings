"""v68 P5: 도면에 철물 이름이 없는 문(칸이 '일식'·'부속철물 일체'거나 철물 행이 없음)의 철물.

1. 유리문: 일람표 그림의 열림 표시(문짝 위·아래 모서리에서 한 점으로 꺾이는 두 사선)를 문짝으로 세고, 같은 칸의 유리 글(강화 10·12T / 복층)로
   강화도어·단열세이프도어를 가른다. 플로어힌지·손잡이는 문짝 수와 같은 수.
   플로어힌지·손잡이는 강화도어이거나 스텐 틀 유리문이고 그림의 열림 표시로 문짝이 확인된 때만 수량으로, 나머지는 참고값.
2·3. 철문 철물(공정·도어록·컵핸들·도어체크·피봇힌지)은 현장마다 맞고 안 맞음이 갈려 수량을 비우고 참고값만.
4. 철물을 하나도 정하지 못한 문 수를 한 줄로 알린다.
rules.json '자료추정'.'철물_이름없음' (모두 끄면 v67 과 같다)."""
import math
import re
from collections import defaultdict

HEAD = "자료 추정 기준(도면에 철물 개수 없음, 회사 견적 관례"
KIND = "철물 자료추정"

WOOD_STEEL = {"FSD", "SD", "FD", "WD", "PD", "ABS", "FSSD", "FSH", "SH", "FS", "PW", "PPW", "AG"}
DOOR_TYPES = {"SSD", "AD", "ASD", "GD", "AAD", "ADW"}     # 문 부호: 열림 표시가 있으면 문짝
WIN_TYPES = {"AW", "ACW", "CAW", "CW", "SCW", "AL"}                      # 창 부호: 문 높이의 문짝만
# 한 겹 강화 10·12T: 'THK12' 이거나 단위(T·mm)가 붙은 10·12 만. 복층 구성 글(6CL+12A+6강화)의 공기층은 두께가 아니다
TEMPER_RE = re.compile(r"(?:(?:THK\.?\s{0,3}|(?<![A-Za-z])T\s?)1[02](?![\d.]|\s{0,2}A)|(?<![\d.+])1[02]\s{0,2}(?:T(?![A-Za-z])|mm|MM|㎜))\s{0,3}[^\n,/+()]{0,12}(?<!반)강화"
                       r"|(?<!반)강화\s{0,3}(?:(?:유리|도어)[^\n+()]{0,8})?(?<![\d.+])1[02]\s{0,2}(?:T|mm|㎜)(?!\s{0,2}(?:A(?![A-Za-z])|AIR|아르곤|공기|진공|간봉|SPACER))")
DOUBLE_RE = re.compile(r"복층|페어|(?<![A-Za-z])PAIR(?![A-Za-z])", re.I)
# 공기층·아르곤층이 '+' 로 이어진 구성 글(6강화+12A+6강화)은 '복층' 낱말이 없어도 복층
# A 뒤에 'L' 이 붙으면(A.L·A/L·AL) 알루미늄. 'A/S'·'A.S'(에어 스페이스)·'12AR.GAS'·'A12T' 는 공기층
AIR_RE = re.compile(r"\+\s{0,3}(?:\d{1,2}(?:\.\d)?\s{0,2}(?:T|mm|㎜)?\s{0,2}AR?(?![A-Za-z]|[./]\s?L(?![A-Za-z]))"
                    r"|AR?\s{0,2}\d{1,2}(?:\s{0,2}(?:T|mm|㎜))?(?![A-Za-z\d])|A[./]S(?![A-Za-z])|A(?=\s{0,2}\(\s{0,2}\d)"
                    r"|AR?(?=\s{0,2}(?:[+)]|$))|(?:\d{1,2}(?:\.\d)?\s{0,2}(?:T|mm|㎜)?\s{0,2})?(?:AIR|아르곤|공기|진공))"
                    r"|(?:아르곤|공기층?|AIR|(?<![A-Za-z])AR)\s{0,2}\d{1,2}\s{0,2}(?:T|mm|㎜)?\s{0,2}\+", re.I)
PAREN_PLUS_RE = re.compile(r"\([^()\n]{0,60}\+[^()\n]{0,60}\)")
CHAIN_RE = re.compile(r"(?:\d{1,2}(?:\.\d)?\s{0,2}(?:T|mm|㎜)?\s{0,2})?[^\s+]{0,16}(?:\s{0,2}\+\s{0,2}(?:\d{1,2}(?:\.\d)?\s{0,2}(?:T|mm|㎜)?\s{0,2})?[^\s+]{0,16})+")
THICK_GLASS_RE = re.compile(r"(?:THK\.?\s{0,3}|(?<![A-Za-z\d.])T\s?)(\d{1,2})(?![\d.])[^\n,/+()]{0,12}강화|(?<![\d.])(\d{1,2})\s{0,2}(?:T|mm|㎜)[^\n,/+()]{0,12}강화", re.I)
# 문 유리를 따로 적은 글: 'DOOR:', '출입문:', 또는 '여닫이 문' 바로 뒤의 두께 표기
DOOR_SAID_RE = re.compile(r"(?:(?:DOOR|출입문)\s{0,3}[:：]|여닫\S{0,2}이\s{0,3}문\s{0,3}[:：]?(?=\s{0,3}(?:THK|T\s?\d|\d{1,2}\s{0,2}(?:T|mm))))\s{0,3}([^\n]{0,60})", re.I)
# 창 칸 안에서 '이 칸이 문을 담고 있다'는 글(창호일람표의 '창문' 은 아님)
OWN_DOOR_RE = re.compile(r"여닫\S{0,2}이\s{0,3}문|(?:DOOR|출입문)\s{0,3}[:：]\s{0,3}(?:THK|\d|[^\n]{0,24}강화)|/\s{0,3}문\s{0,3}1[02]\s{0,2}T", re.I)
# 창 칸의 평면 스케치에 적힌 다른 문 부호('3/SSD', 'SSD-3'): 그 문은 그 문 부호에서 세므로 창에서 다시 세지 않는다
DOOR_REF_RE = re.compile(r"^\s*(?:\d{1,2}\s*[-/]?\s*)?(?:FSSD|SSD|FSD|ASD|AAD|ADW|AD|SD|FD|WD|PD|GD)(?:\s*[-/]?\s*\d{1,3}[A-Za-z]?)?(?:\s*(?:참조|참고|별도|\(\s*(?:참조|참고|별도)\s*\)))?\s*$")
NOT_HINGED_RE = re.compile(r"자동\s{0,3}문|AUTO\s{0,3}DOOR|미\s{0,2}서\s{0,2}[기길]|슬라이딩|SLIDING|접이|폴딩|FOLDING|행거|셔터|방화|철재|목재", re.I)
STAIN_RE = re.compile(r"스텐|스테인|S\.?T\.?S|SUS|SST", re.I)
STAIN_PART_RE = re.compile(r"(?:스텐\S{0,4}|스테인\S{0,4}|S\.?T\.?S|SUS|S\.?ST'?L?)(?:[\s-]{0,2}\d{3}[A-Z]?(?!\d))?(?:\s{0,2}(?:H[./]?L(?![A-Za-z])|HAIR\s?LINE|헤어\s?라인|미러))?\s{0,3}(?:손잡이|핸들|방충|문턱|재료|철판|보강|경첩|힌지|킥|플레이트|난간|SILL|KICK)", re.I)
ALU_RE = re.compile(r"알루미늄|알미늄|ALUMI|(?<![A-Za-z])AL\.?\s{0,2}(?:BAR|바|창|문|프레임|후레임|도어|DOOR)|(?<![A-Za-z])A[./]L(?![A-Za-z])(?!\s{0,2}(?:간봉|스페이서|SPACER|몰딩|MOULDING|MOLDING|비드|BEAD|손잡이|핸들|문턱|걸레받이|루버|그릴|방충|커버|COVER))", re.I)
OTHER_HINGE_RE = re.compile(r"피[봇벗]|정첩|경첩|PIVOT|BUTT\s{0,3}HINGE", re.I)
OTHER_HW_RE = re.compile(r"오토\s{0,3}힌지|AUTO\s{0,3}HINGE|클로[저져]|도[어아]\s{0,3}체크|DOOR\s{0,3}(?:CLOSER|CHECK)", re.I)
EA_RE = re.compile(r"\s*(\d{1,3})\s*(?:EA|개소)\s*", re.I)      # 칸에 적힌 개수
HANDLE_TXT_RE = re.compile(r"손잡이|PUSH\s{0,3}PULL", re.I)
BOTH_RE = re.compile(r"양개|쌍\s{0,2}여닫이")
SLIDE_DOOR_RE = re.compile(r"자동|AUTO|미\s{0,2}서\s{0,2}[기길]|슬라이딩|SLIDING|접이|폴딩|FOLDING|행거|셔터", re.I)
# 플로어힌지의 다른 표기(플로어 클로저 등): '클로저' 글이 있어도 다른 철물로 보지 않는다
FH_ANY_RE = re.compile(r"(?:플로어|플로아|후로아|후로어)\s{0,4}(?:힌지|클로[저져])|FLOOR\s{0,4}(?:HINGE|CLOSER)", re.I)
FH_TXT_RE = re.compile(r"(?:플로어|후로아)\s{0,4}힌지|FLOOR\s{0,4}(?:HINGE|CLOSER)", re.I)


def _sw(rules, key, default=True):
    r = ((rules or {}).get("자료추정") or {}) if isinstance(rules, dict) else {}
    if r.get("사용") is False:
        return False
    s = r.get("철물_이름없음")
    if not isinstance(s, dict) or s.get("사용") is not True:
        return False
    return bool(s.get(key, default))


def _num(v):
    return int(v) if v == int(v) else round(v, 2)


# ---------------------------------------------------------------- 그림의 열림 표시
def marks(segs, tol=15):
    """열림 표시 [(x0, y0, x1, y1)] (y 는 아래로). 문짝 위·아래 모서리(같은 x)에서 반대쪽 변 중간 한 점으로 모이는 두 사선."""
    ends = defaultdict(list)
    for s in segs:
        if abs(s[0] - s[2]) < 300 or abs(s[1] - s[3]) < 600:
            continue
        a, b = (s[0], s[1]), (s[2], s[3])
        for p, q in ((a, b), (b, a)):
            ends[(round(p[0] / 40), round(p[1] / 40))].append((p, q))
    out = []
    for (kx, ky), lst in ends.items():
        near = [e for i in (-1, 0, 1) for j in (-1, 0, 1) for e in ends.get((kx + i, ky + j), [])]
        for p, q in lst:
            for p2, q2 in near:
                if q[1] >= q2[1] or math.dist(p, p2) > tol or abs(q[0] - q2[0]) > 60:
                    continue
                H, W = q2[1] - q[1], abs(q[0] - p[0])
                if 1700 <= H <= 3300 and 300 <= W <= 1600 and abs(p[1] - (q[1] + q2[1]) / 2) <= H * 0.1:
                    out.append((min(p[0], q[0]), q[1], max(p[0], q[0]), q2[1], p[0]))
    uniq = []
    for m in sorted(out):
        if not any(abs(m[0] - u[0]) < 60 and abs(m[1] - u[1]) < 60 and abs(m[2] - u[2]) < 60 for u in uniq):
            uniq.append(m)
    # 왼쪽·오른쪽 표시의 꼭짓점이 한 점에서 만나면 X표 모양이다. 두 짝 문이면 그 자리에 만남대 세로선이 있다
    crossed = set()
    for i, a in enumerate(uniq):
        for j, b in enumerate(uniq):
            if i < j and abs(a[4] - b[4]) <= 60 and abs(a[1] - b[1]) <= 60 and (a[0] < a[4] - 100) != (b[0] < b[4] - 100):
                y0, y1 = a[1], a[3]
                cover, end = 0, y0                  # 겹쳐 그린 선(복선·보조선)은 한 번만
                for lo, hi in sorted(sorted((s[1], s[3])) for s in segs if abs(s[0] - s[2]) <= 5 and abs(s[0] - a[4]) <= 60):
                    cover += max(0, min(y1, hi) - max(end, lo))
                    end = max(end, min(y1, hi))
                if cover < 0.8 * (y1 - y0):
                    crossed |= {i, j}
    return [m[:4] for i, m in enumerate(uniq) if i not in crossed]


def cells(items):
    """{id(부호 줄): 그림이 놓인 범위 (l, t, r, b)}. 긴 창은 일람표 칸이 부호 글 칸만이라 같은 줄의 다음 칸 앞까지(그림 폭 어림)."""
    by = defaultdict(list)
    for it in items:
        sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
        if sh is not None and rg:
            by[id(sh)].append(it)
    out = {}
    for its in by.values():
        for it in its:
            l, t, r, b = it.region
            limit = max(r, l + max(it.width or 0, r - l) * 1.15 + 1000)
            nxt = None
            for o in its:
                ol, ot, orr, ob = o.region
                # 오른쪽의 다음 칸: 세로로 겹치고, 바닥이 같은 줄이거나 높이가 비슷한 칸(여러 줄에 걸친 큰 칸은 뺌)
                if o is not it and ol > l + 100 and min(b, ob) > max(t, ot) and (abs(ob - b) <= 1500 or ob - ot <= 1.5 * (b - t)):
                    nxt = max(ol, r) if nxt is None else min(nxt, max(ol, r))
            if nxt is not None:
                limit = min(limit, nxt)
            hard = nxt if nxt is not None else limit + 2500
            # 글: 여러 줄에 걸친 큰 칸이라도 내 칸 오른쪽에서 시작하고 절반 넘게 겹치면 그 앞까지만
            hard = min([hard] + [o.region[0] for o in its if o is not it and o.region[0] >= r - 50
                                 and min(b, o.region[3]) - max(t, o.region[1]) > 0.5 * min(b - t, o.region[3] - o.region[1])])
            out[id(it)] = (l, t, limit, b, hard)      # 다섯째: 글을 읽어도 되는 오른쪽 끝
    return out


def figure_marks(items):
    """{id(부호 줄): [열림 표시]}. 한 표시는 그것을 담은 칸 가운데 왼쪽 끝이 가장 가까운 칸 하나에만."""
    boxes = cells(items)
    cache, out = {}, defaultdict(list)
    by = defaultdict(list)
    for it in items:
        if id(it) in boxes:
            by[id(it.region_sheet)].append(it)
    for sid, its in by.items():
        if sid not in cache:
            cache[sid] = marks(its[0].region_sheet.segments)
        for m in cache[sid]:
            best = None
            for it in its:
                l, t, r, b = boxes[id(it)][:4]
                if l - 50 <= m[0] and m[2] <= r + 50 and t - 50 <= m[1] and m[3] <= b + 50 and it.region[3] - m[3] <= 3000:
                    key = (m[0] - l, b - t)
                    if best is None or key < best[0]:
                        best = (key, it)
            if best:
                out[id(best[1])].append(m)
    return out, boxes


def _cell_words(it, box):
    """자기 칸의 글(그림 오른쪽에 붙은 유리 글 포함, 옆 칸은 넘지 않음)."""
    sh = getattr(it, "region_sheet", None)
    if sh is None or box is None:
        return []
    l, t, r, b, hard = box
    return [x for x in sh.texts if l <= x.cx <= min(r + 2500, hard) and t <= x.cy <= b]


def _kinds(text):
    out = set()
    rest = []
    for seg in re.split(r"[\n,]", text or ""):
        if AIR_RE.search(seg):          # 복층 구성 글: 그 안의 '강화' 는 한 겹 강화가 아니다
            out.add("세이프")
            seg = CHAIN_RE.sub(" ", PAREN_PLUS_RE.sub(" ", seg))
        rest.append(seg)
    if TEMPER_RE.search("\n".join(rest)):
        out.add("강화")
    if DOUBLE_RE.search(text or ""):
        out.add("세이프")
    return out


OTHER_PART_RE = re.compile(r"창|FIX|고정|픽스|WINDOW|프레임|틀|상부|상단|측면|좌측|우측|트랜[섬솜]|TRANSOM|SIDE", re.I)
LAYER_RE = re.compile(r"\s{0,3}(?:(?:\d{1,2}(?:\.\d)?\s{0,2}(?:mm|T)?\s{0,2}AR?)|AR?\s{0,2}\d{1,2}|AIR|아르곤|공기층?)\s{0,3}", re.I)


def _plain_temper(said, words, strict=False):
    """두께를 못 읽은 '강화' 만 있는 문: 복층 표시도 10·12 가 아닌 두께도 없을 때만."""
    every = " \n".join([said] + words)
    if not re.search(r"(?<!반)강화", said) or "세이프" in _kinds(every) or AIR_RE.search(every):
        return False
    gap = r"(?:[\s(:：]|불?투명){0,8}?" if strict else r"[\s(]{0,3}"      # '강화유리 : 8T', '강화유리 투명 6T'
    after = re.findall(r"(?<!반)강화\s{0,3}(?:유리|도어)?" + gap + r"(?:(?:THK\.?\s{0,3}|T\s?)(\d{1,2})(?![\d.])|(\d{1,2})\s{0,2}(?:T(?![A-Za-z])|mm|㎜))", every, re.I)
    return all(int(a or b) in (10, 12) for a, b in THICK_GLASS_RE.findall(every)) and all(int(a or b) in (10, 12) for a, b in after)


def _leader_ends(it, x):
    """유리 글 왼쪽에서 그림 쪽으로 뻗은 수평 지시선의 끝 x."""
    left = getattr(x, "x0", None)
    if left is None:
        return []
    return [min(s[0], s[2]) for s in it.region_sheet.segments
            if abs(s[1] - s[3]) < 5 and abs(s[1] - x.cy) < 150 and abs(max(s[0], s[2]) - left) < 700 and abs(s[0] - s[2]) > 300]


def door_kind(it, box, said, ms, strict=False):
    """문짝 유리 종류. 문 유리를 따로 적은 글 → 문 높이에 놓인 유리 글 → 칸·사양의 유리 글. 두 가지가 섞여 못 가르면 None."""
    words = _cell_words(it, box)
    for text in [said] + [x.text for x in words]:
        for m in DOOR_SAID_RE.finditer(text):
            seg, *rest = re.split(r"[,/]", m.group(1))
            # 뒤 토막이 다른 부위(창·고정) 표기 없이 공기층·복층이면 한 겹 강화라고 고르지 않는다('10T강화/12A/10T강화')
            if strict and any(not OTHER_PART_RE.search(p) and (LAYER_RE.fullmatch(p) or "세이프" in _kinds(p)) for p in rest) and "세이프" not in _kinds(seg):
                return None
            k = _kinds(seg)
            if len(k) == 1:
                return k.pop()
            if "반강화" in seg:              # 문 유리를 반강화로 적었다: 뒤의 다른 유리로 고르지 않는다
                return None
    if ms:
        got = set()                                   # 글에서 뻗은 지시선 끝이 문짝 안에 닿은 유리 글
        for x in words:
            k = _kinds(x.text)
            if k and any(m[0] - 30 <= e <= m[2] + 30 and m[1] <= x.cy <= m[3] for e in _leader_ends(it, x) for m in ms):
                got |= k
        if got:
            return got.pop() if len(got) == 1 else None
        lo, hi = min(m[1] for m in ms), max(m[3] for m in ms)
        at = set().union(*[_kinds(x.text) for x in words if lo <= x.cy <= hi] or [set()])
        if at and len(_kinds(said)) < 2:      # 사양에 두 종류면 문 높이의 글은 옆 고정창 것일 수 있다
            return at.pop() if len(at) == 1 else None
    every = _kinds(said).union(*[_kinds(x.text) for x in words])
    if len(every) == 1:
        return every.pop()
    return None


def _spec(it):
    from ..derived import spec_of
    try:
        return spec_of(it) or ""
    except Exception:
        return ""


def _hw_text(it):
    from .hw_v67 import _hw_text as f
    return f(it) or ""


def _outside(it, ms):
    """일람표 칸(region) 밖에 있고 칸 안 표시와 높이·윗선이 다른 열림 표시(옆 그림의 것). 칸이 그림 폭을 담을 때만."""
    l, _t, r, _b = it.region
    inside = [m for m in ms if m[2] <= r + 50]
    if not inside or not it.width or r - l < 0.6 * it.width:
        return []
    return [m for m in ms if m[0] >= r and all(abs((m[3] - m[1]) - (i[3] - i[1])) > 150 and abs(m[1] - i[1]) > 150 for i in inside)]


def _own_info(o, info, rep, dd, strict):
    """나눠 받는 부호 o 의 판정. 문이 될 수 없는 부호(철문·목문·자동문 등)면 None, 자기 칸에 적힌 유리·틀·철물 글이 있으면 그것을 쓴다."""
    t = str(getattr(o, "type", None) or getattr(rep, "type", None) or "").upper()
    name, spec = str(getattr(o, "name", "") or ""), _spec(o)
    hw = str(getattr(o, "hw_row", None) or getattr(o, "hardware", "") or "")
    if (t and t not in DOOR_TYPES | WIN_TYPES) or NOT_HINGED_RE.search(f"{name} {spec} {hw}"):
        return None
    own, frame = dict(info), f"{name} {spec}"
    glass = f"{frame} {getattr(o, 'glass', '') or ''} {((dd or {}).get(getattr(o, 'code', None)) or {}).get('유리') or ''}"
    if _kinds(glass) or "강화" in glass:
        own["kind"] = door_kind(o, None, glass, [], strict) or ("강화" if t in DOOR_TYPES and _plain_temper(glass, [], strict) else None)
        own["thick"] = bool(TEMPER_RE.search(glass))
    elif str(getattr(o, "glass", "") or "").strip():      # 제 칸의 유리가 따로 적혀 있고 강화도 복층도 아니면 대표 칸의 유리 종류를 쓰지 않는다
        own["kind"], own["thick"] = None, False
    if frame.strip() or t != str(getattr(rep, "type", None) or "").upper():
        own["stain"] = not ALU_RE.search(frame) and (t == "SSD" or bool(STAIN_RE.search(STAIN_PART_RE.sub(" ", frame))))
    if hw.strip():
        hwt = f"{hw} {spec}"
        own["hw_fh"] = bool(FH_TXT_RE.search(hwt)) and not OTHER_HINGE_RE.search(hwt)
        own["other_hw"] = bool(OTHER_HINGE_RE.search(hwt) or OTHER_HW_RE.search(hwt)) and not FH_ANY_RE.search(hwt)
        own["hw_hd"] = bool(HANDLE_TXT_RE.search(hwt))
    return own


def _glass_capable(o):
    """유리문 철물이 그 부호 몫으로 적힐 수 있는가(철문·목문·자동문 등은 아님)."""
    return str(getattr(o, "type", None) or "").upper() not in WOOD_STEEL \
        and not NOT_HINGED_RE.search(f"{getattr(o, 'name', '') or ''} {_spec(o)}")


def split_shared(items, out, marks_of, dd=None, strict=False):
    """한 그림을 나눠 쓰는 부호의 토막 범위(fig_seg)를 알면 열림 표시를 부호별로 가른다. 표시 하나라도 토막 하나에 안 들면 그대로."""
    for it in list(items):
        info = out.get(id(it))
        if not info or info.get("part"):
            continue
        group = shared_with(it, items) + [it]
        ms = marks_of.get(id(it)) or []
        segs = [getattr(o, "fig_seg", None) for o in group]
        if len(group) < 2 or not all(segs) or len(ms) != info["n"]:
            continue
        own = [[g for g, (a, c) in enumerate(segs) if a <= (m[0] + m[2]) / 2 <= c] for m in ms]
        if any(len(x) != 1 for x in own):
            continue
        got = [(o, n) for o, n in ((o, sum(1 for x in own if x == [g])) for g, o in enumerate(group)) if n]
        # 문짝을 받는 부호의 수를 못 읽었으면 나누지 않는다(그 문짝이 조용히 빠진다).
        # 대표 부호의 수를 못 읽은 때는 나눈다(안 나누면 대표 줄째 빠져 수를 읽은 부호의 문짝까지 사라진다)
        if dd is not None and float((dd.get(it.code) or {}).get("수량") or 0) \
                and any(not float((dd.get(o.code) or {}).get("수량") or 0) for o, _n in got
                        if o is it or _own_info(o, info, it, dd, strict) is not None):      # 철문·목문은 여기서 세지 않으므로 보지 않는다
            continue
        del out[id(it)]
        names = "·".join(str(o.code) for o in group)
        for o, n in got:
            mine = info if o is it else _own_info(o, info, it, dd, strict)
            if mine is not None:
                out[id(o)] = dict(mine, n=n, part=names, group=[x for x in group if x is not o])


def glass_leaves(items, log=print, dd=None, opt=None):
    """{id(부호 줄): dict(n=문짝 수, how, kind='강화'|'세이프'|None, why)}"""
    mk, boxes = figure_marks(items)
    out, used, opt = {}, {}, opt or {}
    for it in items:
        try:
            t = (it.type or "").upper()
            if getattr(it, "halves", None) and t in DOOR_TYPES | WIN_TYPES:      # v70: MATCH LINE 두 그림은 따로 읽어 더한다
                from ..halves70 import leaves
                got = leaves(glass_leaves, it, log, opt)
                if got:
                    out[id(it)] = got
                continue
            if t in WOOD_STEEL or t not in DOOR_TYPES | WIN_TYPES or id(it) not in boxes:
                continue
            said = f"{it.name or ''} {_spec(it)} {_hw_text(it)}"
            if NOT_HINGED_RE.search(said):
                continue
            ms = mk.get(id(it)) or []
            if t in WIN_TYPES:                       # 창 부호는 문 높이·문 폭인 표시만
                ms = [m for m in ms if m[3] - m[1] >= 1950 and 600 <= m[2] - m[0] <= 1300]
            else:
                ms = [m for m in ms if m[3] - m[1] >= 1950 and 550 <= m[2] - m[0] <= 1400]
            cut = _outside(it, ms) if opt.get("칸밖") else []
            ms = [m for m in ms if m not in cut]
            how, n = "그림의 열림 표시", len(ms)
            uneven = t in WIN_TYPES and n > 1 and max(m[3] for m in ms) - min(m[3] for m in ms) > 150
            if not n and t in DOOR_TYPES and re.search(r"외\s{0,2}여닫이", said) and not BOTH_RE.search(said) and (it.width or 0) and it.width < 2100 \
                    and (it.height or 0) >= 1950:
                n, how = 1, "그림에 열림 표시 없음, 명칭 '외여닫이'"
            if not n:
                continue
            words = [x.text for x in _cell_words(it, boxes[id(it)])]
            kind = door_kind(it, boxes[id(it)], said, ms, opt.get("엄격"))
            if kind is None and t in DOOR_TYPES and _plain_temper(said, words, opt.get("엄격")):
                kind = "강화"
            ref = None
            if t in WIN_TYPES:
                # 창 속의 문은 자기 칸에 문이라는 글이나 플로어힌지가 있을 때만(다른 칸의 플로어힌지는 근거가 아님. 여닫이창·테라스 문은 뺌)
                own = " \n".join([said, str(it.glass or ""), str(((dd or {}).get(it.code) or {}).get("유리") or "")] + words)
                if not (FH_TXT_RE.search(own) or OWN_DOOR_RE.search(own)):
                    continue
                ref = next((w.strip() for w in words if DOOR_REF_RE.match(w)), None)
            if kind is None and t not in DOOR_TYPES and not ref:
                continue
            # 틀 재질은 이 부호의 명칭·사양 글에서만(표제란 주기·방충망·손잡이 재질은 틀이 아니다)
            frame = f"{it.name or ''} {_spec(it)}"
            stain = not ALU_RE.search(frame) and (t == "SSD" or bool(STAIN_RE.search(STAIN_PART_RE.sub(" ", frame))))
            hwt = f"{_hw_text(it)} {_spec(it)}"
            used[id(it)] = ms
            out[id(it)] = {"n": n, "how": how, "kind": kind, "stain": stain, "ref": ref, "uneven": uneven, "cut": len(cut),
                           "thick": any(TEMPER_RE.search(x) for x in [said] + words),
                           "hw_fh": bool(FH_TXT_RE.search(hwt)) and not OTHER_HINGE_RE.search(hwt),
                           "other_hw": bool(OTHER_HINGE_RE.search(hwt) or OTHER_HW_RE.search(hwt)) and not FH_ANY_RE.search(hwt),
                           "hw_hd": bool(HANDLE_TXT_RE.search(hwt))}
        except Exception as ex:
            log(f"유리 문짝 읽기 실패({it.code}): {type(ex).__name__} {ex}")
    if opt.get("부호별"):
        try:
            split_shared(items, out, used, dd=dd, strict=opt.get("엄격"))
        except Exception as ex:
            log(f"공용 그림의 부호별 문짝 가르기 실패(합계 그대로): {type(ex).__name__} {ex}")
    return out


def shared_with(it, items):
    """한 일람표 칸을 여러 부호가 같이 쓰는 모양: 그림 칸 왼쪽에 부호 글만 든 좁은 칸(폭 800 미만)이 같은 높이로 이어 붙은 부호들."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg:
        return []
    narrow = [o for o in items if o is not it and getattr(o, "region_sheet", None) is sh and getattr(o, "region", None)
              and abs(o.region[1] - rg[1]) < 50 and abs(o.region[3] - rg[3]) < 50 and o.region[2] - o.region[0] < 800]
    out, left = [], rg[0]
    while True:
        o = max((o for o in narrow if o not in out and o.region[0] < left and abs(o.region[2] - left) < 600), key=lambda o: o.region[2], default=None)
        if o is None:
            return out[::-1]
        out.append(o)
        left = o.region[0]


def shared_ea(it, mates):
    """같이 쓰는 칸(머리 줄 포함, 부호 칸 위 400 안)에 적힌 개수들."""
    l, t, r, b = mates[0].region[0], it.region[1] - 400, it.region[2], it.region[3]
    return {int(m.group(1)) for x in it.region_sheet.texts if l <= x.cx <= r and t <= x.cy <= b for m in [EA_RE.fullmatch(x.text or "")] if m}


# ---------------------------------------------------------------- 공통
def _detail(derived):
    d = {}
    for x in (derived[1] if derived else []) or []:
        d.setdefault(x.get("부호"), x)
    return d


def _codes_text(rows):
    return ", ".join(rows)          # 줄이지 않는다: 뒤의 중복 판정이 이 글에서 부호를 찾는다


def _said_in(rows, code):
    rx = re.compile(rf"(?<![\w-]){re.escape(str(code))}(?![\w\-]|\(\d+\))", re.I)
    return any(rx.search(str(r[2] or "")) or rx.search(str(r[7] or "")) for r in rows)


def _has(d, group):
    if d is None:
        return False
    return any(x.get("group") == group for k in ("_hw_ok", "_hw_unit", "_hw_nameonly") for x in d.get(k) or [])


def _counted(d, group):
    """개수가 적혀 파생물량에 오른 품목인가(이름만 적힌 것은 아님)."""
    return d is not None and any(x.get("group") == group for k in ("_hw_ok", "_hw_unit") for x in d.get(k) or [])


class _Codes(set):
    """부호 비교는 띄어쓰기·하이픈·앞 0·대소문자를 무시한다(SET 문 줄 'SSD-01' = 일람표 'SSD-1')."""
    def __contains__(self, c):
        from .floor_metal import _code_key
        return super().__contains__(_code_key(str(c or "")))


def _in_set(hw_res):
    from .floor_metal import _code_key
    out = _Codes()
    for r in (hw_res or {}).get("rows") or []:
        out |= {_code_key(str(c)) for c in list(r.get("codes") or []) + [r.get("ref")] if c}
    return out


# ---------------------------------------------------------------- 1. 유리문
def glass_rows(items, derived, t_rows, n_rows, hw_res, leaves, log=print, metal=None, rules=None):
    """반환 새 줄. t_rows 는 빈 후보 줄을 빼거나 확인 글을 붙일 때만 바꾼다(앞에서 정한 수는 덮어쓰지 않음)."""
    dd = _detail(derived)
    rows, fh, hd, fh_ref, hd_ref = [], [], [], [], []
    inset = _in_set(hw_res)
    prior = list(n_rows) + list(metal or [])
    for it in items:
        info = leaves.get(id(it))
        if not info:
            continue
        try:
            code = it.code
            d = dd.get(code)
            q = float((d or {}).get("수량") or 0)
            if not q or code in inset or sum(1 for o in items if o.code == code) != 1:
                continue
            drawn = info["how"] == "그림의 열림 표시"
            hit = [i for i, r in enumerate(t_rows) if r[0] == "강화도어" and str(r[2]).startswith(f"{code} · ")]
            drop = None
            if info.get("uneven"):
                if not hit:
                    rows.append(("강화도어", "유리문 후보 (수량 비움: 바닥 높이가 다른 열림 표시가 섞임)", f"{code} · {info['n']}짝×{q:g}", "EA", None, "", None,
                                 f"{HEAD}) / 도면: 창 그림의 열림 표시 가운데 어느 것이 문이고 어느 것이 여닫이창인지 가리지 못함"))
                continue
            if info.get("ref"):
                if not hit:
                    rows.append(("강화도어", "유리문 후보 (수량 비움: 칸 안에 다른 문 부호가 적혀 있음)", f"{code} · {info['n']}짝×{q:g}", "EA", None, "", None,
                                 f"{HEAD}) / 도면: 이 칸 그림의 문 자리에 '{info['ref']}' 문 부호가 적혀 있어 그 문 부호에서 세는 문일 수 있음, 두 번 세지 않으려 비움"))
                continue
            if hit:
                i = hit[0]
                r = t_rows[i]
                if r[4] is None and "후보" in str(r[1]) and drawn and info["kind"]:
                    drop = i                         # 새 줄을 낼 때에만 앞의 빈 후보 줄을 뺀다
                else:
                    if r[4] and drawn and q * info["n"] != r[4]:
                        t_rows[i] = r[:7] + (f"{r[7]} / 일람표 그림의 열림 표시는 문마다 {info['n']}개(모두 {_num(q * info['n'])}짝)로 이 수와 다름, 확인",)
                    continue
            if _said_in([r for r in prior + list(t_rows) if r[4] is not None and (str(r[0]) == "강화도어" or FH_TXT_RE.search(str(r[1])) or HANDLE_TXT_RE.search(str(r[1])))], code):
                continue
            if any(_counted(d, g) for g in ("플로어힌지", "피봇힌지", "일반힌지", "오토힌지", "도어클로저")):
                continue                             # 다른 여닫이 철물이 개수로 적힌 문
            mates = [] if info.get("part") else shared_with(it, items)
            share, label = "", code
            if mates:
                names = "·".join(str(o.code) for o in mates)
                share = f" ({names} 와 같은 칸)"
                if _sw(rules, "공용그림_부호별"):
                    label = f"{names}·{code} 합계"
                    share = f" ({names} 와 같은 칸: {label}, 부호별로 못 가름)"
                vals = [float((dd.get(o.code) or {}).get("수량") or 0) for o in mates]
                if any(v and v != q for v in vals):
                    rows.append(("강화도어", "유리문 후보 (수량 비움: 한 칸을 여러 부호가 같이 쓰고 부호별 수가 다름)", f"{code} · {info['n']}짝{share}", "EA", None, "", None,
                                 f"{HEAD}) / 도면: 문짝이 어느 부호 것인지 가리지 못함"))
                    continue
                if 0 in vals and shared_ea(it, mates) != {q}:      # 수를 못 읽은 부호가 있으면 칸에 적힌 개수가 같을 때만
                    rows.append(("강화도어", "유리문 후보 (수량 비움: 한 칸을 같이 쓰는 부호의 수를 못 읽음)", f"{code} · {info['n']}짝{share}", "EA", None, "", None,
                                 f"{HEAD}) / 도면: 그림의 문짝이 수를 못 읽은 부호 것일 수 있고 칸에 같은 개수 글도 없음"))
                    continue
            # 토막으로 나눈 부호도 같은 칸의 다른 부호에서 이미 셌으면 확정하지 않는다(칸 전체 몫이 적혔을 수 있다)
            others = mates or info.get("group") or []
            if others:
                done = [r for r in prior + list(t_rows) if r[4] is not None and (str(r[0]) == "강화도어" or FH_TXT_RE.search(str(r[1])) or HANDLE_TXT_RE.search(str(r[1])))]
                busy = ("플로어힌지", "피봇힌지", "손잡이") + (("일반힌지", "오토힌지", "도어클로저") if _sw(rules, "엄격_읽기") else ())
                if info.get("part"):
                    # 토막이 갈린 부호: 다른 부호의 일반힌지·도어클로저는 그 문의 것이다. 철문 등은 손잡이·SET 도 그 문의 것이고
                    # 칸 전체 몫으로 볼 수 있는 것은 플로어힌지·피봇힌지뿐이다
                    floor = [r for r in done if str(r[0]) == "강화도어" or FH_TXT_RE.search(str(r[1]))]
                    taken = any((_said_in(done, o.code) or o.code in inset or any(_counted(dd.get(o.code), g) for g in ("플로어힌지", "피봇힌지", "손잡이")))
                                if _glass_capable(o) else
                                (_said_in(floor, o.code) or any(_counted(dd.get(o.code), g) for g in ("플로어힌지", "피봇힌지")))
                                for o in others)
                else:
                    taken = any(o.code in inset or _said_in(done, o.code) or any(_counted(dd.get(o.code), g) for g in busy) for o in others)
                if taken:
                    rows.append(("강화도어", "유리문 후보 (수량 비움: 한 칸을 같이 쓰는 다른 부호에서 이미 셈)", f"{code} · {info['n']}짝{share}", "EA", None, "", None,
                                 f"{HEAD}) / 도면: 그림의 문짝이 그 부호 것일 수 있어 두 번 세지 않으려 비움"))
                    continue
            if drop is not None:
                t_rows.pop(drop)
            n = q * info["n"]
            kind = info["kind"]
            name = {"강화": "강화도어", "세이프": "단열세이프도어"}.get(kind)
            basis = (f"{HEAD}: 강화도어·세이프도어 수 = 플로어힌지 수 = 손잡이 수, 견적 손잡이·힌지 236/275) / 도면: {info['how']} "
                     f"문짝 {info['n']}짝 × 문 {q:g}, 문짝 유리 {('강화 10·12T' if info.get('thick') else '강화(두께 표기를 못 읽음)') if kind == '강화' else '복층' if kind == '세이프' else '못 가름'}. 문 위치는 평면도와 대조하지 않음")
            if info.get("part"):
                basis += f". {info['part']} 가 한 그림을 나눠 씀: 부호가 적힌 토막 안의 열림 표시만 이 부호에 셈"
            if info.get("cut"):
                basis += f". 일람표 칸 밖의 높이가 다른 열림 표시 {info['cut']}개는 옆 그림 것으로 보고 뺌, 확인"
            if share:
                basis += f". {names} 와 {code} 는 한 칸을 같이 씀: 문짝이 어느 부호 것인지는 가리지 않고 칸 전체를 {code} 줄에 적음"
            if name is None:
                rows.append(("강화도어", "유리문 후보 (수량 비움: 문짝 유리를 못 가름)", f"{code} · {info['n']}짝×{q:g}{share}", "EA", None, "", None, basis))
                continue
            if not drawn:
                rows.append(("강화도어", f"{name} 후보 (참고값만, 수량 비움: 그림에 열림 표시 없음)", f"{code} · 참고값 {_num(n):g}{share}", "EA", None, "", None, basis))
            else:
                rows.append(("강화도어", f"{name} (도면에 개수 없음, 그림의 문짝)", f"{code} · {info['n']}짝×{q:g}{share}", "EA", _num(n), "", None, basis))
            sure = drawn and (kind == "강화" or info["stain"])
            other = info.get("other_hw")          # 피봇·정첩·도어클로저만 적힌 문은 플로어힌지를 확정하지 않는다
            # 철물 칸이 품목 이름을 적었으면(개수만 없음) 경첩 종류는 도면이 정한다
            (fh if not other and (sure or (drawn and info.get("hw_fh"))) else fh_ref).append((label, n))
            if not (_counted(d, "손잡이") or _said_in([r for r in prior if r[4] is not None and "손잡이" in str(r[1])], code)):
                (hd if sure or (drawn and info.get("hw_hd")) else hd_ref).append((label, n))
        except Exception as ex:
            log(f"유리문 철물 줄 실패({it.code}): {type(ex).__name__} {ex}")
    for lst, ref, name, why in ((fh, fh_ref, "플로어힌지", "플로어힌지 = 강화·세이프도어 수 347/469"), (hd, hd_ref, "유리문 손잡이", "손잡이 = 플로어힌지 236/275")):
        if lst:
            rows.append((KIND, f"{name} (개수 표기 없음, 유리 문짝마다 1개)", "", "개", _num(sum(n for _, n in lst)), "", None,
                         f"{HEAD}: {why}) / 도면: 그림의 문짝(강화도어·스텐 틀 유리문, 또는 철물 칸에 품목 이름이 적힌 문): " + _codes_text([f"{c} {_num(n):g}" for c, n in lst])))
        if ref:
            rows.append((KIND, f"{name} 후보 (참고값만, 수량 비움: 다른 경첩일 수 있음)", f"참고값 {_num(sum(n for _, n in ref)):g}", "개", None, "", None,
                         f"{HEAD}: {why}. 스텐 틀이 아닌 복층 유리문이거나 그림에 열림 표시가 없는 문) / 도면: " + _codes_text([f"{c} {_num(n):g}" for c, n in ref])))
    return rows


# ---------------------------------------------------------------- 2·3. 철문 참고값, 공정
STEEL = {"FSD", "SD", "FD", "FSSD"}


def _steel_doors(items, derived, n_rows, metal, hw_res):
    """도면에 잠금·닫힘 철물 이름이 없는 철문: (부호, 수량, 문짝 수, 높이, 방화, d)"""
    dd = _detail(derived)
    inset = _in_set(hw_res)
    out, seen = [], set()
    for it in items:
        t = (it.type or "").upper()
        d = dd.get(it.code)
        if t not in STEEL or d is None or it.code in seen or SLIDE_DOOR_RE.search(f"{it.name or ''} {_hw_text(it)}") or it.code in inset or str(d.get("철물 출처", "")).startswith("하드웨어 SET"):
            continue
        q = float(d.get("수량") or 0)
        if not q:
            continue
        seen.add(it.code)
        leaf = d.get("문짝") or 1
        fire = t.startswith("F") or "방화" in f"{it.name or ''} {_spec(it)}"
        out.append((it.code, q, leaf, it.height, fire, d))
    return out


def _free(doors, rows, group, words):
    """그 묶음의 품목이 도면 글(파생물량)이나 앞 줄에 없는 문만."""
    done = [r for r in rows if r[4] is not None and str(r[0]).startswith("철물") and re.search(words, str(r[1]))]
    return [x for x in doors if not _has(x[5], group) and not _said_in(done, x[0])]


def steel_rows(items, derived, n_rows, metal, hw_res, rules, log=print):
    doors = _steel_doors(items, derived, n_rows, metal, hw_res)
    if not doors:
        return []
    prior = list(n_rows) + [r for r in metal or [] if str(r[0]).startswith("철물")]
    low = lambda h: bool(h) and h <= 1800
    high = lambda h: bool(h) and h > 1800          # 높이를 못 읽은 문은 높이로 가르는 식에 넣지 않는다
    rows = []

    def add(key, name, sel, val, unit, why, detail):
        n = sum(val(x) for x in sel)
        if not n:
            return
        codes = _codes_text([f"{x[0]} {val(x):g}" for x in sel if val(x)])
        if _sw(rules, key + "_수량", False):
            rows.append((KIND, f"{name} (도면에 개수 없음)", detail, unit, _num(n), "", None, f"{HEAD}: {why}) / 도면: {codes}"))
        else:
            rows.append((KIND, f"{name} 후보 (참고값만, 수량 비움: 도면에 개수 없음)", f"참고값 {_num(n):g}" + (f" · {detail}" if detail else ""), unit, None, "", None,
                         f"{HEAD}: {why}. 현장마다 맞고 안 맞음이 갈려 수량을 비움) / 도면: {codes}"))

    if _sw(rules, "도어록_참고"):
        sel = [x for x in _free(doors, prior, "도어록", r"도어\s*[록락]|도아\s*[록락]|도어락") if high(x[3])]
        add("도어록", "철문 도어록", sel, lambda x: x[1], "개", "도어록 = 높이 1,800 초과 철문 한 틀에 1, 견적 150/448(우연 1%). 세대 현관 번호키는 따로일 수 있음", "")
    if _sw(rules, "컵핸들_참고"):
        sel = [x for x in _free(doors, prior, "도어록", r"컵\s*핸들") if low(x[3]) and not _has(x[5], "손잡이")]
        add("컵핸들", "점검구 컵핸들", sel, lambda x: x[1], "개", "높이 1,800 이하 철문(점검구·PS) 한 틀에 1, 일치한 현장은 하나뿐이고 나머지는 엇갈림", "")
    if _sw(rules, "도어체크_참고"):
        sel = [x for x in _free(doors, prior, "도어클로저", r"도[어아]\s*체크|클로[저져]") if high(x[3])]
        fire = sum(x[1] * x[2] for x in sel if x[4])
        plain = sum(x[1] * x[2] for x in sel if not x[4])
        add("도어체크", "도어체크", sel, lambda x: x[1] * x[2], "개", "높이 1,800 초과 철문 문짝에 1, 견적 154/572(우연 1%)", f"방화문 {_num(fire):g} · 일반 {_num(plain):g}")
    if _sw(rules, "피봇_참고"):
        sel = _free(doors, prior, "피봇힌지", r"피[봇벗]")
        add("피봇", "피봇힌지", sel, lambda x: x[1] * x[2], "조", "철문 문짝에 1조, 견적 81/196(우연 1%). 정첩을 쓰는 회사 견적에는 이 줄이 없음", "")
    if _sw(rules, "공정_참고"):
        sel = [x for x in _free(doors, prior, "도어록", r"잠금\s*없는|공정|도어\s*[록락]|도아\s*[록락]") if x[2] == 2 and high(x[3])]
        add("공정", "공정 손잡이(양개 철문 둘째 짝)", sel, lambda x: x[1], "개", "공정 = 양개 틀 수, 견적 93/144. 이름의 뜻은 확인 못 함", "")
    return rows


# ---------------------------------------------------------------- 4. 정하지 못한 문
DOORISH = STEEL | DOOR_TYPES | {"WD", "PD", "ABS"}


def undecided_row(items, derived, rows, hw_res):
    dd = _detail(derived)
    inset = _in_set(hw_res)
    out, seen = [], set()
    counted = [r for r in rows if r[4] is not None and str(r[0]).startswith(("철물", "강화도어"))]
    for it in items:
        d = dd.get(it.code)
        if (it.type or "").upper() not in DOORISH or d is None or it.code in seen or it.code in inset:
            continue
        seen.add(it.code)
        q = float(d.get("수량") or 0)
        if not q or str(d.get("철물 출처", "")).startswith("하드웨어 SET"):
            continue
        if any(x for k in ("_hw_ok", "_hw_unit") for x in d.get(k) or []) or _said_in(counted, it.code):
            continue
        t = (it.type or "").upper()
        out.append((it.code, q, "철문" if t in STEEL else "목재·수지문" if t in ("WD", "PD", "ABS") else "유리문"))
    if not out:
        return []
    out.sort(key=lambda x: -x[1])
    total = sum(q for _, q, _k in out)
    parts = []
    for k in ("철문", "유리문", "목재·수지문"):
        got = [(c, q) for c, q, kk in out if kk == k]
        if got:
            parts.append(f"{k} {_num(sum(q for _, q in got)):g}개 — " + _codes_text([f"{c} {q:g}" for c, q in got]))
    return [(KIND, f"철물 정하지 못한 문 {_num(total):g}개 (확인)", "", "개", None, "", None,
             "도면에 철물 개수가 없거나 하드웨어 SET 에 없어 철물 줄에 오르지 않은 문: " + " / ".join(parts))]


def leaf_glass_row(items, derived, rows, tg_res):
    """새로 센 강화도어의 문짝 유리가 유리 줄에 그대로 남은 부호(문짝 유리를 뺀 장부에 없음). 회사 기준은 강화도어 유리를 유리 면적에 넣지 않는다."""
    cut = {str(e.get("부호")) for e in (tg_res or {}).get("ledger") or [] if e.get("면적")}
    dd = _detail(derived)
    got = []
    for r in rows:
        if r[0] == "강화도어" and r[4]:
            code = str(r[2]).split(" · ")[0]
            glass = str((dd.get(code) or {}).get("유리") or "")
            if code not in cut and re.search(r"\d(?:\.\d+)?\s*(?:m2|㎡)", glass):
                got.append(f"{code} 문짝 {_num(r[4]):g}짝(유리 줄 {glass})")
    if not got:
        return []
    return [("강화도어", f"문짝 유리가 유리 면적에도 들어 있는 창 {len(got)}종 (확인)", "", "㎡", None, "", None,
             "강화도어로 센 문짝의 유리는 유리 면적에서 빼는 것이 회사 기준인데, 창 그림에서 문짝 칸의 크기를 가르지 못해 유리 줄에 그대로 있음. 문짝 넓이만큼 빼야 함: " + " / ".join(got))]


def apply(items, derived, t_rows, n_rows, metal, rules, log=print, hw_res=None, tg_res=None):
    """반환: 더할 금속물량 줄. t_rows 는 빈 후보 줄을 다시 낼 때와 확인 글을 붙일 때만 바꾼다."""
    if not derived or not _sw(rules, "사용"):
        return []
    rows = []
    if _sw(rules, "유리문_그림문짝"):
        try:
            tc = list(t_rows)
            opt = {"칸밖": _sw(rules, "칸밖_다른높이_제외"), "부호별": _sw(rules, "공용그림_부호별"), "엄격": _sw(rules, "엄격_읽기")}
            rows += glass_rows(items, derived, tc, n_rows, hw_res, glass_leaves(items, log=log, dd=_detail(derived), opt=opt), log=log, metal=metal, rules=rules)
            t_rows[:] = tc
        except Exception as ex:
            log(f"v68 유리문 철물 실패(앞 값 그대로): {type(ex).__name__} {ex}")
        try:
            rows += leaf_glass_row(items, derived, rows, tg_res)
        except Exception as ex:
            log(f"v68 문짝 유리 겹침 알림 실패: {type(ex).__name__} {ex}")
    try:
        rows += steel_rows(items, derived, n_rows + rows, metal, hw_res, rules, log=log)
    except Exception as ex:
        log(f"v68 철문 철물 참고값 실패: {type(ex).__name__} {ex}")
    if _sw(rules, "못정한문_알림"):
        try:
            rows += undecided_row(items, derived, list(t_rows) + list(n_rows) + rows + list(metal or []), hw_res)
        except Exception as ex:
            log(f"v68 철물 못 정한 문 알림 실패: {type(ex).__name__} {ex}")
    said = [f"{r[1].split(' (')[0]} {r[4]:g}" for r in rows if r[4] is not None]
    if said:
        log("v68 이름 없는 철물: " + ", ".join(said))
    return rows
