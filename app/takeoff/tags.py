"""평면도의 창호 부호 태그 집계.

태그 형태: 원 안에 위는 번호(1, 4a), 아래는 종류(FSD, AW).
같은 형태로 '종류 위/번호 아래'인 사무소도 있어 둘 다 탐색한다.
"""
import re
from collections import Counter, defaultdict

from .schedule import normalize_code, NUM1
from . import codeform70 as _cf70

FLOOR_PATTERNS = [
    (re.compile(r"지하\s*(\d)\s*층"), lambda m: f"B{m.group(1)}"),
    (re.compile(r"(?:지상\s*)?(\d{1,2})\s*층"), lambda m: f"{m.group(1)}F"),
    (re.compile(r"옥탑|지붕|PH"), lambda m: "RF"),
    (re.compile(r"옥상\s*층?\s*(?:창호\s*)?평면도"), lambda m: "RF"),     # v46 (1): 층 + 도면 종류를 함께 적은 제목만
]


def floor_of(sheet):
    t = sheet.title
    for pat, f in FLOOR_PATTERNS:
        m = pat.search(t)
        if m:
            return f(m)
    return None


def count_tags(sheet, types):
    """sheet에서 types(예: {'FSD','AW'}) 부호 태그를 세어 Counter 반환."""
    type_re = re.compile(r"^(%s)$" % "|".join(sorted(types, key=len, reverse=True)))
    wide = _cf70.on(sheet)
    num_re = re.compile("^" + NUM1 + "$" + (r"|^B\d-\d{1,3}[A-Za-z]?$" if wide else ""))
    found = Counter()
    where = defaultdict(list)
    used = set()
    for t in sheet.texts:
        if t.angle != 0 or not type_re.match(t.text):
            continue
        h = max(t.y1 - t.y0, 3)
        best = None
        for u in sheet.texts:
            if id(u) in used or u is t or u.angle != 0 or not num_re.match(u.text):
                continue
            dx, dy = u.cx - t.cx, u.cy - t.cy
            if abs(dx) <= h * 1.2 and h * 0.6 <= abs(dy) <= h * 2.2:
                d = abs(dx) + abs(dy)
                if best is None or d < best[0]:
                    best = (d, u)
        if best:
            used.add(id(best[1]))
            code = (_cf70.code if wide else normalize_code)(t.text, best[1].text)
            found[code] += 1
            where[code].append((round(t.cx), round(t.cy)))
    return found, where


def floors_matching(label, floor):
    """일람표 층 라벨('3~5', '1F', 'B1', 'RF')이 floor('3F')를 포함하는지."""
    if label == floor:
        return True
    m = re.match(r"^(\d+)~(\d+)F?$", label)
    f = re.match(r"^(\d+)F$", floor or "")
    if m and f:
        return int(m.group(1)) <= int(f.group(1)) <= int(m.group(2))
    return False


ROOFTOP_PLAN = True       # v46 (1) 옥상 평면도를 RF 로 읽기 (False 면 v45 와 같음)
ROOFTOP_PLAN_RE = re.compile(r"옥상층?(?:창호)?평면도")       # 공백을 지운 제목에서
ROOFTOP_GUIDE = True      # v67 (a1) '옥상층 창호안내도' 도 RF 로 (rules.json '도면장'.'그림둘레네모' 와 같이 꺼진다)
ROOFTOP_GUIDE_RE = re.compile(r"옥상층?창호안내도")
HANGUL_FLOOR_RE = re.compile(r"(?<![가-힣])(지하|지상)?\s?([일이삼사오육칠팔구])\s?층(?=\s{0,3}\(?(?:창호|부호|평면|바닥|천장|천정|확대|구조)|\s{0,3}$)")
HANGUL_LIST_RE = re.compile(r"([일이삼사오육칠팔구])\s?층\s*([~∼,·])\s*(?:(?:지하|지상)\s?)?(?=[일이삼사오육칠팔구]\s?층)")   # '일층~삼층', '이층, 삼층'
HANGUL_FLOOR = False          # v70: 한글로 적은 층(rules.json '도면장'.'한글층'. sheets67.configure 가 켠다)
REPEATED_FLOOR_RANGE = True   # v68 n7: '지상3층~5층' 처럼 '층'을 두 번 적은 범위 (rules.json '도면장'.'층범위반복표기')


def floors_from_title(title):
    """도면명에서 해당 층 목록. '2~4층'→[2F,3F,4F], '2.3층'→[2F,3F], '지하1층'→[B1],
    '옥탑/지붕'→[RF], '다락'→[ATTIC], 'B1F'→[B1], '평면도 4-7F'→[4F..7F]."""
    if HANGUL_FLOOR and title:                 # v70: '일층 창호안내도', '지하일층 평면도'
        title = re.sub(r"(\d\s*층)\s*\([일이삼사오육칠팔구십\s]+층\)", r"\1", title)      # '10층(십층) 평면도'
        if re.search(r"십\s?[일이삼사오육칠팔구]?\s?층", title):
            return []                          # '십층, 옥탑일층'·'구층~십층'·'십 일층': 일부만 읽지 않는다(층 모름)
        if HANGUL_LIST_RE.search(title):
            if re.search(r"(?:지하|옥탑)\s?[일이삼사오육칠팔구]\s?층|십\s?[일이삼사오육칠팔구]?\s?층", title):
                return []                      # 지하·십·옥탑이 낀 범위·나열은 일부만 읽지 않는다(층 모름)
            title = HANGUL_LIST_RE.sub(lambda m: str("일이삼사오육칠팔구".index(m[1]) + 1) + ("~" if m[2] in "~∼" else ","), title)
        title = HANGUL_FLOOR_RE.sub(lambda m: f"{m[1] or ''}{'일이삼사오육칠팔구'.index(m[2]) + 1}층", title)
    t = re.sub(r"\s", "", title or "")
    t = re.sub(r"\([^)]*동\)", "", t)          # (A동) 제거
    t = re.sub(r"옥탑(지붕)?\d*층?|PH\d*F?(?![A-Za-z])", "옥탑", t)   # '옥탑1층'의 1을 지상 1층으로 읽지 않게 (M현장 정답지로 발견)
    m = re.search(r"지하(\d)(?:[~\-](\d))?층", t)
    if m:
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        return [f"B{i}" for i in range(min(a, b), max(a, b) + 1)]
    m = re.search(r"B(\d)F", t, re.I)
    if m:
        return [f"B{m.group(1)}"]
    m = REPEATED_FLOOR_RANGE and re.search(r"(?<!\d)(?<![Bb])(?<!지하)(\d{1,2})(?:층|F)[~\-](?:지상)?(\d{1,2})(?:층|F)", t, re.I)
    if not (m and int(m.group(1)) < int(m.group(2))):
        m = re.search(r"(?<!\d)(\d{1,2})[~\-](\d{1,2})(?:층|F)", t, re.I)     # '104-1층' 의 '04-1' 은 층 범위가 아니다
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return [f"{i}F" for i in range(min(a, b), max(a, b) + 1)]
    m = re.search(r"(\d{1,2}(?:[.,]\d{1,2})+)(?:층|F)", t, re.I)
    if m:
        return [f"{int(x)}F" for x in re.split(r"[.,]", m.group(1))]
    m = re.search(r"(?:지상)?(\d{1,2})(?:층|F)", t, re.I)
    if m:
        return [f"{int(m.group(1))}F"]
    if re.search(r"옥탑|지붕|PH|RF", t, re.I):
        return ["RF"]
    if ROOFTOP_PLAN and ROOFTOP_PLAN_RE.search(t):
        # v46 (1): '옥상 평면도'·'옥상층 창호평면도'(층 + 도면 종류를 함께 적은 것)만 옥상층(RF)으로 읽는다.
        # '옥상 배수 상세도'·'옥상 코어확대 평면도'·본문 주기는 아니다. 같은 파일에 지붕·옥탑 평면도가 따로 있으면
        # pipeline_dxf 의 'RF 두 장' 규칙이 원제목을 지켜 둘 다 센다(마리아동탄 옥상 평면도 + 지붕 평면도)
        return ["RF"]
    if ROOFTOP_GUIDE and ROOFTOP_GUIDE_RE.search(t):
        return ["RF"]          # v67 (a1): '옥상층 창호안내도' (층 + 도면 종류를 함께 적은 소제목)
    if "다락" in t:
        return ["ATTIC"]
    if re.search(r"PIT층|피트층", t, re.I):
        return ["PIT"]
    return []


def floor_sort_key(f):
    """층 이름 정렬: 지하(B2,B1) → PIT → 1F.. → RF. 동 접두('1동 3F')는 동 먼저."""
    parts = f.split(" ")
    name = parts[-1]
    pre = " ".join(parts[:-1])
    if name.startswith("B"):
        k = -int(re.sub(r"\D", "", name) or 1)
    elif name == "PIT":
        k = -50
    elif name in ("RF", "PH"):
        k = 99
    elif name == "ATTIC":
        k = 98
    else:
        k = int(re.sub(r"\D", "", name) or 0)
    return (pre, k)


