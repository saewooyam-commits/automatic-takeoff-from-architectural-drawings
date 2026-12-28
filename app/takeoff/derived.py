"""파생 물량: 창호 1개에서 따라 나오는 유리·코킹·충전·철물 물량.

규칙은 RULES(아래 기본값)로 정의하고, 회사별로 rules.json으로 덮어쓸 수 있다.
  - 창호주위 코킹/충전(m) = Σ 둘레 × 면수 × 수량   (대상 종류 필터)
  - 유리(m²)             = Σ W×H × 수량  을 유리 사양(두께·종류)별로 묶음
  - 유리주위 코킹(m)      = Σ 유리 칸 둘레 × 면수 × 수량  (형판에서 유리 칸 분할)
  - 철물                = 일람표 '부속 철물' 칸 글에서 품목·개수·단위(원문) 읽기 × 수량. 개수 없는 품목·기본값은 합계에 넣지 않음(v32)
"""
import json
import os
import re
from collections import defaultdict

from .pieces import glass_area as piece_glass_area
# v59 (나): glass_review.XF_CAULK 와 같은 글(derived 가 glass_review 를 import 하지 않게 여기 둔다, test_v59 가 같은지 확인)
FRAMELESS_CAULK = "벽·기둥 구간을 창호 면적에서 제외함. 창호주위코킹·충전은 제외 전 총폭 기준이라 과다 가능, 실제 접합부 확인"
# v60 (다)15: 최종 유리 산출의 안전장치(유리문 판독 설정과 상관없이)
FRAMELESS_GLASS_BLOCK = ("창틀 없는 구간(X표)을 뺀 부호인데 유리를 조각 합으로 내지 않는 설정 — 총폭(W×H) 유리로 돌아가지 않게 "
                         "유리 면적 빈칸, 확인")
CLASH_GLASS_BLOCK = ("X표 충돌 구간(창 크기에 포함한 채 둔 구간)의 재료를 유리 범위 검산으로 확인하지 않음 — 그 구간이 유리에 들어가지 않게 "
                     "유리 면적 빈칸, 확인")

# 규칙표. "_출처" 는 값의 근거: "일반" = 업계 통상 기준, "현장맞춤" = 한 현장의 견적서 숫자에 맞춰 정한 값(다른 현장 검증 전).
RULES = {
    "창호주위코킹": {"면수": 1, "제외종류": ["WD", "PD", "ABS", "SH", "ST"], "단위": "m",
                 "_출처": "일반. 회사마다 기준이 다를 수 있으니 확인해서 고쳐 쓴다"},
    "창호주위충전": {"면수": 1, "제외종류": ["WD", "PD", "ABS", "SH", "ST"], "단위": "m", "_출처": "일반"},
    "유리주위코킹": {"면수": 2, "최소유리폭": 150, "단위": "m", "_출처": "일반(유리 양면)"},
    "유리": {"제외종류": ["WD", "PD", "ABS", "SH", "ST", "SD", "FSD"], "단위": "m2", "_출처": "일반"},
    "다층창호": {"높이기준_mm": 4500, "항상종류": ["ACW", "CW", "SCW"], "항상종류_최소높이_mm": 3000,
              "_출처": "현장맞춤. 이 높이 이상 창이 여러 층 평면에 나오면 한 덩어리로 봄. 커튼월 종류라도 3m 미만 작은 창은 보통 창(E현장 ACW-5)"},
    "트렌치": {"손잡이_개당": 2, "마구리앵글_면수": 2,
             "_출처": "현장맞춤. 한 현장 값에 맞춘 것이라 확인 필요"},
    "계단난간": {"꺾임길이_m": 1.3, "측수": 1, "_출처": "계단참 깊이를 도면 치수에서 못 읽을 때 1개소당 길이. 측수 1=한 줄 2=양쪽"},
    "철물": {"문짝당기본": {"도어클로저": 1, "피봇힌지": 1, "도어스톱": 1},
             "기본적용종류": ["FSD", "SD"], "양개문폭": 1500,
             "_출처": "v32(2026-11-28): 철물 수량은 일람표에 적힌 품목·개수만(개수 없으면 수량 비움). 문짝당기본은 현장맞춤 값이라 수량·합계에 넣지 않고 '철물 확인' 칸에 참고로만 적는다(산출기준 0절, 5-2). 양개문폭은 문짝 수 판정(양개문에 1EA 로 적힌 품목 표시)에만 쓴다"},
}

# 견적서 항목 찾기용 (파생 항목 → 견적서 품목명 정규식)
EST_MATCH = {
    "창호주위코킹 (m)": r"창호\s*주위.*코킹|창호.*방수\s*코킹|외벽\s*창호.*코킹",
    "창호주위충전 (m)": r"우레탄|충전",
    "유리주위코킹 (m)": r"유리\s*주위.*코킹|유리\s*코킹",
    "도어클로저 (조)": r"도어\s*클로[저져]|도어\s*체크|도아\s*체크",
    "피봇힌지 (조)": r"피[봇벗]\s*힌지",
    "플로어힌지 (조)": r"플로어\s*힌지|후로아\s*힌지",
    "도어록 (조)": r"(?<!디지털)(?<!디지탈)도어\s*[록락]|도아\s*록|도어\s*핸들",
    "디지털도어록 (조)": r"디지[털탈]\s*도어\s*록",
    "도어스톱 (조)": r"도어\s*스[톱탑]",
}

# ---------------------------------------------------------------------------------------------------------
# 철물 (v32 1차, 2026-11-28): 일람표 '부속 철물' 행(또는 사양 글)의 철물 글을 원문 낱말·개수·단위 그대로 읽는다.
#  - 개수를 못 읽으면 1로 치지 않는다(수량 없음 + 확인 표시). 단위(조/EA/개/개소)는 원문 그대로.
#  - 기본값(A현장 '문짝당기본')은 도면 표기가 아니므로 확정 수량·합계에 넣지 않는다(산출기준 0절, 5-2).
#  - 줄 이름은 도면 낱말(예: '후로아힌지', '방화용도어체크', '도어록(볼형)'). 같은 것끼리 묶은 이름(HW 의 표준 이름)은 참고로만.
HW = [  # (묶음 이름(참고), 정규식) — 앞에 있는 것이 먼저 잡는다(겹치는 글자는 한 번만)
    ("플로어힌지", r"플로어\s*힌지|후로아\s*힌지|FLOOR\s*HINGE|FLOOR\s*CLOSERS?"),
    ("피봇힌지", r"피[봇벗]\s*힌지|PIVOT\s*HINGE"),
    ("오토힌지", r"오토\s*힌지|AUTO\s*HINGE"),
    ("일반힌지", r"정첩|경첩|BUTT\s*HINGE|PIN\s*HINGE|(?<![봇벗어아토])힌지"),
    ("디지털도어록", r"디지[털탈]\s*도어\s*[록락]|DIGITAL\s*DOOR\s*LOCK|번호키"),
    ("도어클로저", r"도[어아오]\s*체크|도어첵|도[어아]\s*클로[저져]|DOOR\s*CLOSER|자동\s*폐쇄\s*장치"),
    ("도어록", r"도[어아]\s*[록락]|레버\s*록|실린더\s*록|잠금\s*장치|DOOR\s*LOCK"),
    ("도어스톱", r"도[어아]\s*스[톱탑]|도[어아]\s*스토[퍼파]|DOOR\s*STOP(?:PER)?|말굽"),
    ("손잡이", r"손잡이|핸들|풀\s*바|PULL|HANDLE"),
    ("패닉바", r"패닉\s*바|PANIC"),
]
_HW_ALL = [(g, re.compile(p, re.I)) for g, p in HW]
# 품목 뒤 개수: '(볼형)'·'(90º)' 같은 괄호 주기 뒤 숫자도 허용. '일식 2개소' 는 개소 2(표기 그대로 표시)
_CNT = re.compile(r"^\s*(?:\([^)]{0,16}\))?\s*[:x×*]?\s*(?:(일식)\s*)?(\d+)\s*(조|개소|개|EA|ea|SET|set|SETS)(?![A-Za-z])")
_PAREN_AFTER = re.compile(r"^\s*\([^)]{0,16}\)")
# 품목 이름이 아닌 설치 높이·지름 주기('(손잡이 높이 :800~900mm)')는 지운다
_NOTE_PAREN = re.compile(r"\([^()]*(?:높이|지름|중심|mm|MM|㎜|간격)[^()]*\)")
_LUMP = re.compile(r"철물|일식|일체|부속|제작|SUPPLY|BY\s*OTHERS", re.I)
_REF = re.compile(r"(하드웨어|HARDWARE|H/W)\s*(리스트|LIST|일람표|SET|SCHEDULE)?\s*(참조|REF)", re.I)


def _split_hw(text):
    """쉼표·빗금·가운뎃점으로 나눈다(괄호 안은 나누지 않음)."""
    out, cur, depth = [], "", 0
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if depth == 0 and ch in ",/、;·\n":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [s.strip() for s in out if s.strip()]


def hw_group(name):
    """원문 낱말(또는 'X (조)' 같은 줄 이름) → 묶음 이름(참고). 못 정하면 None."""
    n = re.sub(r"\s*\([^)]*\)\s*$", "", name or "")
    for g, rx in _HW_ALL:
        if rx.search(n):
            return g
    return None


def parse_hardware(text, prefix=False):
    """철물 글 → {'items': [{group, raw, n, unit, note}], 'lumps': [원문], 'unknown': [원문], 'ref': bool}.
    n 이 None 이면 개수 표기가 없는 것(1로 치지 않는다).
    prefix: 칸 글이 꾸밈말 한 낱말로 시작하면('스텐레스 손잡이 2조') 그 낱말까지 원문 이름으로 — 부속 철물 칸 글에만 쓴다(사양 글에서는 '철부페인트 도어록' 처럼 엉뚱한 낱말이 붙는다)."""
    t = _NOTE_PAREN.sub(" ", text or "")
    items, lumps, unknown = [], [], []
    for seg in _split_hw(t):
        taken, found = [], []
        for g, rx in _HW_ALL:
            for m in rx.finditer(seg):
                if any(a <= m.start() < b or a < m.end() <= b for a, b in taken):
                    continue
                s, e = m.start(), m.end()
                # 원문 낱말: 앞에 붙은 글자(방화용·황동·스텐레스 X)와 뒤 괄호 주기((볼형), (방화용))까지
                pre = re.search(r"[가-힣A-Za-z]+$", seg[:s])
                if pre and not any(a <= pre.start() < b for a, b in taken):
                    s = pre.start()
                else:
                    # 칸 글이 '스텐레스 손잡이 2조' 처럼 꾸밈말 한 낱말로 시작하면 그 낱말까지 원문 이름으로
                    w = re.fullmatch(r"\s*([가-힣A-Za-z]+)\s+", seg[:s])
                    if prefix and w and not taken:
                        s = w.start(1)
                pa = _PAREN_AFTER.match(seg[e:])
                raw_end = e + (pa.end() if pa else 0)
                cm = _CNT.match(seg[e:])
                n = unit = note = None
                if cm:
                    n, unit = float(cm.group(2)), cm.group(3).upper() if cm.group(3).lower() in ("ea", "set", "sets") else cm.group(3)
                    if cm.group(1):
                        note = "'일식 N개소' 표기"
                    end = e + cm.end()
                else:
                    end = raw_end
                taken.append((s, end))
                found.append({"group": g, "raw": re.sub(r"\s+", " ", seg[s:raw_end]).strip(), "n": n, "unit": unit, "note": note, "at": s})
        found.sort(key=lambda d: d["at"])
        for d in found:
            d.pop("at")
        items += found
        rest = seg
        for a, b in sorted(taken, reverse=True):
            rest = rest[:a] + " " + rest[b:]
        rest = rest.strip(" ,.-")
        if rest:
            (lumps if _LUMP.search(rest) else unknown).append(rest)
    return {"items": items, "lumps": lumps, "unknown": unknown, "ref": bool(_REF.search(text or ""))}


def load_rules(path=None):
    r = json.loads(json.dumps(RULES))
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for k, v in json.load(f).items():
                if isinstance(v, dict):
                    r.setdefault(k, {}).update(v)
                else:
                    r[k] = v
    return r


from . import panel70
GLASS_NEAR = True     # v42 (3): 유리 낱말에 붙은 두께를 먼저 쓰고, 틀·바 규격(150X60MM, THK60X200, THK150)은 두께 후보에서 뺀다
# 두께 숫자: 앞이 숫자·영문·소수점·곱하기가 아니고(150X60 의 60, THK150 의 50 을 막음) 뒤가 숫자·곱하기가 아닌 1~2자리
_TH_NUM = r"(\d{1,2}(?:\.\d+)?)(?!\d)(?!\s*[xX×*]\s*\d)"
_TH_PRE = r"(?:(?<![\dA-Za-z])(?:THK\.?|T\s*=?)\s*|(?<![\dA-Za-z.×*]))"
# (가) 두께 뒤에 유리 낱말: 'THK24 로이복층유리', '24MM 로이 복층유리(…)', 'T24 복층유리', '24T 강화유리', 'THK12강화도어', '6 T 강화유리'
_GLASS_AFTER = re.compile(_TH_PRE + _TH_NUM + r"\s*(?:T|MM|mm|㎜)?(?![A-Za-z\d])\s*(?:\([^)]{0,30}\))?"
                          r"(?:[^\d/,;:|]{0,12}?(?:유리|GLASS|복층|페어|PAIR)|\s*(?:강화|접합|로이|LOW-?E|방화유리))", re.I)
# (나) 유리 낱말 뒤에 두께: '유   리: THK35 …', '강화도어 12T', 'GLASS : 24T'
_GLASS_BEFORE = re.compile(r"(?:유\s*리|GLASS|강화도어)\s*[:：]?\s*(?:THK\.?\s*|T\s*=?\s*)?(\d{1,2}(?:\.\d+)?)(?!\d)(?!\s*[xX×*]\s*\d)\s*(?:T|MM|mm|㎜)?(?![A-Za-z\d])", re.I)


GW_RE = re.compile(r"유리|GLASS|복층|강화|로이|LOW-?E|접합|망입|페어|PAIR|삼중", re.I)
_COMPO = re.compile(r"(?<![\d.A-Za-z])(\d{1,2}(?:\.\d+)?)(?!\d)\s*(?:T|MM|mm|㎜)?\s*\(([^)]*\+[^)]*)\)", re.I)


# v66 (이름바로잡기 가 켜진 때만 glass_label(…, fix=True) 로 쓴다): 'LE' 는 두께 숫자에 붙은 것만 로이('5LE', '5 LE', '6MMLE'. 'PROJECT TITLE'·'SCALE' 은 아님),
# '반강화' 안의 '강화' 는 강화가 아니다('일반강화유리' 는 강화)
_LE = r"(?<![\d.A-Z])\d{1,2}(?:\.\d)?\s{0,3}(?:T|MM|㎜)?\s{0,3}LE\b"
_KIND_FIX = {"로이": r"로이|LOW-?E|" + _LE, "강화": r"(?<!(?<!일)반)(?<!(?<!일)반\s)강화|TEMP", "반강화": r"(?<!일)반\s?강화|배강도|H/S"}


# v66 끝 (낱말 표, glass_label(…, table=True). 이름바로잡기가 같은 글을 다시 읽을 때만 쓴다 — glass_rename._table): 앞 이름이 틀리게 읽던 표기만 맞게 읽는다. 종류는 앞과 같은 여섯 가지.
#   로이: 홀로 선 LE 는 숫자 앞이든 뒤든('5TLE유리', 'CL6+AR12+LE6', 'LE:6mm'), 'LOW E'·'L/E'·'로우이'. 긴 영문 낱말(TITLE·SCALE·BELOW) 안의 LE 와 '세로이음' 은 아니다
#   복층·삼중: '+' 로 이은 구성에 공기층이 하나면 복층, 둘이면 삼중('5T유리+14아르곤+5TLE유리'). 부호의 '1A'(AD-1A)·'복층세대' 는 복층이 아니다. '삼복층' 은 삼중, '트리플로이복층유리' 의 트리플은 코팅 이름이라 삼중이 아니다
#   반강화: '반 강화'·'반-강화'·SEMI-TEMPERED·HEAT STRENGTHENED·HS(배강도). 한글 낱말 뒤에 띄어 쓴 '분전반 강화' 와 '(반강화 아님)' 은 아니다
#   강화: 반강화·비강화 안의 강화, TEMPORARY 는 아니다. FT유리(FULLY TEMPERED)는 강화
#   접합: '접합부분'·'접합부' 는 자리 이름이다
_T_LE = r"(?<![A-Z])(?:\d\s?(?:T|MM|㎜)\s?)?L(?:\s?[/.\-]\s?)?E(?![A-Z]|\s?\.\s?[A-Z])"      # 'L.E.D' 는 아니다
_T_LOWE = re.compile(r"(?<![세가])로이(?!음)|로\s이(?=\s?(?:복층|유리|글라스|단열))|로우\s?이|(?<![A-Z])LOW\s?[-/.]?\s?E(?!(?!C|GL)[A-Z])|" + _T_LE, re.I)
_T_GAS = r"(?:아르곤|알곤|공기층?|ARGON|AIR|ARG|AR|A)(?:\s?가스)?"
_T_NUM = r"\d{1,2}(?:\.\d)?\s?(?:T|MM|㎜)?"
_T_GAP = re.compile(r"[\s(\[]*(?:" + _T_NUM + r"\s?" + _T_GAS + "|" + _T_GAS + r"\s?[:：]?\s?" + _T_NUM + r")\s?(?:\([^()+]{0,12}\))?[\s)\]]*", re.I)
_T_HALF = re.compile(r"(?<![일가-힣])반강화|(?<=[가-힣])(?<!일)반강화|(?<![가-힣])반(?:\s{1,3}|\s?-\s?)강화|배강도|H/S|(?<![A-Z])HS(?![A-Z\d]|\s?-\s?\d)|SEMI[\s-]?TEMPERED|HEAT[\s-]?STRENGTHENED", re.I)
_T_NOT = re.compile(r"(?:반강화|배강도|강화)\s?(?:유리\s?)?(?:아님|아니다)|비\s?강화|TEMPORARY", re.I)
_T_KIND = (("삼중", re.compile(r"삼중|삼복층|(?<!\d)3복층|트리플(?!\s?로이\s?복층)", re.I)), ("복층", re.compile(r"복층(?!\s?세대)|페어|(?<![A-Z\d.\-])\d{1,2}\s?A\b|\+\s?\d{1,2}\s?A\b", re.I)), ("로이", _T_LOWE),
           ("강화", re.compile(r"강화|TEMP|(?<![A-Z])FT(?=\s?(?:유리|GLASS))", re.I)), ("접합", re.compile(r"접합(?!\s?부(?:분|위|(?![가-힣])))|PVB", re.I)), ("반강화", _T_HALF))


TABLE_KINDS = tuple(k for k, _ in _T_KIND)
# 앞 이름이 읽던 종류 낱말(glass_label 의 두 가지 읽기)과, 그 낱말이 유리 종류가 아닌 것으로 아는 표기. 표가 종류를 빼는 것은 앞 읽기가 그 종류로 읽은 글자리가 모두 이 표기 안에 있을 때만이다
_T_WAS = {"삼중": (r"삼중|트리플",), "복층": (r"복층|페어|\d+\s*A\b|\+\s*\d+\s*A",), "로이": (r"로이|LOW-?E|LE\b", _KIND_FIX["로이"]), "강화": (r"강화|TEMP", _KIND_FIX["강화"]),
          "접합": (r"접합|PVB",), "반강화": (r"반강화|배강도|H/S", _KIND_FIX["반강화"])}
_T_OFF = {"삼중": re.compile(r"트리플(?=\s?로이\s?복층)"), "복층": re.compile(r"복층(?=\s?세대)|(?<![A-Z\d])[A-Z]{1,5}\s?-?\s?\d{1,3}(?:-\d{1,3})?\s?A\b", re.I),
          "로이": re.compile(r"[세가]로이(?=음)|[A-Z]{2,}LE\b", re.I), "강화": re.compile(_T_HALF.pattern + "|" + _T_NOT.pattern, re.I),
          "접합": re.compile(r"접합(?=\s?부(?:분|위|(?![가-힣])))"), "반강화": re.compile(_T_NOT.pattern + r"|일반\s?강화|(?<=[가-힣])반\s+강화", re.I)}
_T_SIDE = re.compile(r"[외내]\s?창|[외내]부|실[외내]|[외내]측")      # 안팎 말이 낀 조각: 구성이 바뀐 것이다('외창 5LE+12Ar+5CL + 내창 5CL+12Ar+5CL' 은 복층 두 벌)


def _table_was(t, k):
    """앞 읽기가 종류 k 로 읽은 글자리 가운데 유리 종류가 아닌 것으로 아는 표기 밖에 있는 것이 있는가(있으면 표가 그 종류를 빼지 않는다)."""
    off = [m.span() for m in _T_OFF[k].finditer(t)]
    return any(not any(a <= m.start() and m.end() <= b for a, b in off) for pat in _T_WAS[k] for m in re.finditer(_air(pat), t, re.I))


def _table_gaps(t):
    """'+' 로 이은 유리 구성마다 유리와 유리 사이에 낀 공기층의 수 → 집합. '(5LE+12Ar+5CL+12Ar+5LE)' → {2}.
    구성 하나는 괄호 하나 안에 있고, 사이에 낀 유리 글은 짧고 ':'·','·줄바꿈이 없다('… + 6mm 로이유리 FIX : 6mm 유리 + …' 는 구성이 둘이다)."""
    out, n = set(), 0
    ps = [p for p in t.split("+") if p.strip()]
    for i, p in enumerate(ps):
        if 0 < i < len(ps) - 1 and _T_GAP.fullmatch(p):
            n += 1
            continue
        if p.count("(") != p.count(")") or len(p) > 30 or re.search(r"[:：,;\n]|\)[^(]*\(", p) or _T_SIDE.search(p):      # 괄호가 열리거나 닫히는 글, 긴 글: 앞뒤가 다른 구성이다
            out.add(n)
            n = 0
    return (out | {n}) - {0}


def _table_kinds(t):
    """낱말 표로 읽은 종류(앞과 같은 차례). 한 글에 공기층이 하나인 구성과 둘인 구성이 같이 있으면 어느 것이 이 이름의 유리인지 모른다 → None(앞 이름 그대로)."""
    raw, t = t, _T_NOT.sub(" ", t)
    rest = _T_HALF.sub(" ", t)                     # 반강화 글 안의 '강화' 는 강화가 아니다
    kind = [k for k, rx in _T_KIND if rx.search(rest if k == "강화" else t) or _table_was(raw, k)]
    gaps = _table_gaps(t)
    if len(gaps) > 1 or gaps - {1, 2}:
        return None
    if gaps == {2} and "삼중" not in kind:
        kind.insert(0, "삼중")
    elif gaps == {1} and "복층" not in kind and "삼중" not in kind:
        kind.insert(0, "복층")
    return kind


def _table_label(t):
    """낱말 표의 정규식만으로 읽은 이름(후보). 이 이름을 그대로 쓰지 않는다."""
    return glass_label(t, table="loose")


def _glass_near_th(t, fix=False):
    """유리 낱말에 붙은 두께 후보 [(위치, 값)] (3mm 이상).
    '24T(5T유리+14아르곤+5TLE유리)', '22mm(로이5+공기12+일반5)' 처럼 괄호 안에 '+' 구성이 적힌 총두께는 그 앞 숫자가 두께이고,
    괄호 안의 낱장 두께(5T유리)는 후보에서 뺀다(B현장)."""
    out = []
    inside = []
    for m in _COMPO.finditer(t):
        inside.append((m.start(2), m.end(2)))
        if float(m.group(1)) >= 3 and (GW_RE.search(m.group(2)) or re.search(r"공기|AR|AIR|아르곤|CL|" + (_LE if fix else "LE"), m.group(2), re.I)):
            out.append((m.start(1), m.group(1)))
    for rx in (_GLASS_AFTER, _GLASS_BEFORE):
        for m in rx.finditer(t):
            # 유리 낱말 뒤 숫자는 ':'·THK·T 접두나 T·MM 단위가 있을 때만 두께로 본다('…로이복층유리 4. 제작자' 의 4 는 목록 번호)
            if rx is _GLASS_BEFORE and not re.search(r"[:：]|THK|T\s*=?\s*\d|\d\s*(?:T|MM|mm|㎜)$", m.group(0), re.I):
                continue
            if any(a <= m.start(1) < b for a, b in inside):
                continue                        # 복층 구성 괄호 안의 낱장 두께
            if float(m.group(1)) >= 3:
                out.append((m.start(1), m.group(1)))
    return out


GLASS_MIX = True      # v42 (4): 한 칸에 유리 두께가 서로 다른 값으로 둘 이상이면 한쪽 두께로 묶지 않고 '두께혼합' 으로 표시(면적은 나누지 않음)
_ROLE = (("DOOR", "문"), ("문", "문"), ("도어", "문"), ("FIX", "고정창"), ("고정창", "고정창"), ("여닫이", "여닫이"),
         ("미서기", "미서기"), ("미서기창", "미서기"), ("프로젝트", "프로젝트"), ("PJ", "프로젝트"), ("창", "창"), ("내부", "내부"), ("외부", "외부"))


def _glass_mix(t, near):
    """유리 낱말에 붙은 두께(괄호 밖)가 서로 다른 값으로 둘 이상이면 '문 12T / 고정창 28T' 같은 글, 아니면 None.
    괄호 안 부연('THK24 로이복층유리(하부 외부 FIX창은 일면 THK6mm 반강화유리 적용)', '(Low-e 6MM유리, …)')은 본 유리가 아니라 뺀다."""
    spans, depth, st = [], 0, 0
    for i, ch in enumerate(t):
        if ch == "(":
            if depth == 0:
                st = i
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
            if depth == 0:
                spans.append((st, i))
    main = sorted((p, v) for p, v in near if not any(a < p < b for a, b in spans))
    vals = []
    for p, v in main:
        if float(v) not in [float(x) for _, x in vals]:
            vals.append((p, v))
    if len(vals) < 2:
        return None
    def _role(s):
        best, role = (-1, 0), None
        for key, nm in _ROLE:
            k = s.upper().rfind(key.upper())
            if k >= 0 and (k + len(key), len(key)) > best:
                best, role = (k + len(key), len(key)), nm
        return role

    parts = []
    for p, v in vals:
        # 유리 낱말 바로 뒤 괄호 '(세이프도어)', '(고정창)' 이 있으면 그것, 없으면 앞의 구분자('/', ',', ')') 뒤 ~ 두께 사이의 낱말
        role = None
        mpost = re.match(r"[^/,()]{0,25}?\(([^)]{0,20})\)", t[p:])
        if mpost:
            role = _role(mpost.group(1))
        if not role:
            seg = t[max(0, p - 20):p]
            cut = max(seg.rfind(c) for c in "/,);")
            role = _role(seg[cut + 1:])
        parts.append(f"{role} {v}T" if role else f"{v}T")
    return " / ".join(parts) + ", 두께별 면적 확인"


AIR_TWO_DIGITS = True      # v67: 공기층 'nA' 는 1~2자리만. rules '도면장'.'공기층두자리'
_AIR_OLD = r"\d+\s*A\b"
# 소수점 공기층은 '+'·',' 로 이은 구성 괄호 안의 가운데 값만(전류 '12.5A' 와 가름). 쉼표로 가른 구성 '(6,12A,6)' 은 읽고, '1,200A' 는 앞 숫자 조건으로 막힌다
_AIR_NEW = r"(?<![\d.])\d{1,2}\s*A\b|(?<=[+,])\s{0,3}\d{1,2}\.\d\s{0,3}A\b(?=\s{0,3}[+,][^()\n]{0,40}\))"
_AIR_PLUS = (r"\+\s*\d+\s*A", r"\+\s*\d{1,2}\s*A")


def _air(pat):
    return pat.replace(_AIR_OLD, _AIR_NEW, 1).replace(*_AIR_PLUS) if AIR_TWO_DIGITS and pat.startswith("복층") else pat


def glass_label(text, fix=False, table=False):
    """유리 사양 글자 → '24T 로이복층' 같은 묶음 이름. fix: v66 이름바로잡기(영문 낱말의 LE, 강화반강화). 끄면 앞 버전과 같다.
    table: v66 끝의 낱말 표. True 면 앞 이름을 읽은 유리 글이 처음부터 끝까지 아는 꼴로 읽힐 때만 그 이름이고(glass_rename.table_name), 아니면 fix 로 읽은 이름 그대로다.
    "loose" 는 낱말 표의 정규식만으로 읽은 이름(_table_label): 이름을 정하는 데 쓰지 않고 후보를 내는 데만 쓴다(후보는 glass_words.check 가 가린다)."""
    if table is True:
        from . import glass_rename
        return glass_rename.table_name(text or "") or glass_label(text, True)
    t = text or ""
    th = None
    rejected = False
    # v42 (3): 유리 낱말에 붙은 두께가 있으면 그중 글에서 먼저 나오는 것을 쓴다(L현장 '150X60MM … 24MM 로이 복층유리' → 24,
    #          Q현장 'THK150 알루미늄바 … THK24 로이복층유리' → 24). 없을 때만 아래의 예전 방식(틀·바 규격 숫자는 빼고).
    near = _glass_near_th(t, fix) if GLASS_NEAR else []
    # 두께 후보를 모두 모아, 3mm 이상인 첫 값을 유리 두께로 본다
    # (같은 글에 '50X150X1.2t'(틀 두께)와 '24(일반6,Ar12,로이6)'(유리)가 함께 있는 일이 흔하다)
    cands = []
    for k, pat in enumerate((r"(\d{1,2}(?:\.\d+)?)\s*(?:T|t|mm|MM|㎜)(?![a-zA-Z])",
                r"THK\s*(\d{1,2}(?:\.\d+)?)",
                r"(?<![A-Za-z])T\s*=?\s*(\d{1,2}(?:\.\d+)?)(?!\d)",
                r"(?<![\d.])(\d{2})\s*\((?=[^)]*(?:Ar|AR|Air|일반|로이|CL|" + (_LE if fix else "LE") + "))")):     # '24(일반6, Ar12, 로이6)' : 괄호 앞 총두께
        for m in re.finditer(pat, t, re.I):
            # v42: '6 T24 복층유리' — 숫자와 T 사이가 띄어져 있고 T 바로 뒤에 숫자가 오면 T 는 뒤 숫자의 두께 표기(T24)다.
            #      앞 숫자(일람표 옆 칸의 번호 등)를 유리 두께로 보지 않는다 (G현장 AW-5 '6 T24' → 24). '6 T 강화유리', '24T' 는 그대로.
            if k == 0 and m.group(0)[-1] in "Tt" and re.search(r"\s", m.group(0)) and re.match(r"\s*=?\s*\d", t[m.end():]):
                continue
            if float(m.group(1)) >= 3:          # 3mm 미만은 유리가 아니라 틀 두께(T.1.2, 1.6T 등)
                if GLASS_NEAR:
                    s0, e0 = m.start(1), m.end(1)
                    # v42 (3): 틀·바 규격의 숫자는 유리 두께가 아니다 — '150X60MM'(뒤 숫자), 'THK60X200'·'100X45'(앞 숫자),
                    #          'THK150'·'118mm'(세 자리 숫자의 일부)
                    if (s0 > 0 and (t[s0 - 1].isdigit() or t[s0 - 1] in ".") ) or (e0 < len(t) and t[e0].isdigit()) \
                            or re.search(r"[xX×*]\s*$", t[max(0, s0 - 3):s0]) or re.match(r"\s*[xX×*]\s*\d", t[e0:]):
                        rejected = True
                        continue
                    # 바로 뒤가 틀·바 낱말이면 그 숫자는 틀 규격이다 (E현장 ACW '105mm AL 커튼월 단열바 ,70mm AL. 단열바')
                    if re.match(r"\s*(?:mm|MM|㎜|T)?\s*\.?\s*(?:AL\b|AL\.|알루미늄|단열바|프레임|FRAME|BAR\b|PVC|문틀|철판|STL|SST|PLATE)", t[e0:], re.I):
                        rejected = True
                        continue
                cands.append((m.start(), m.group(1)))
    if near:
        th = min(near)[1]
    elif cands:
        th = min(cands)[1]                      # 글에서 먼저 나오는 것(고정창 24 / 여닫이 28 이면 24)
    else:
        m = re.search(r"\(?\s*(\d{1,2})\s*(?:LE|CL|C)?\s*\+\s*(\d{1,2})\s*(?:A|AR|AIR)?\s*\+\s*(\d{1,2})", t, re.I)
        if m:
            th = str(sum(int(x) for x in m.groups()))
    kind = []
    for k, pat in (("삼중", r"삼중|트리플"), ("복층", r"복층|페어|\d+\s*A\b|\+\s*\d+\s*A"), ("로이", r"로이|LOW-?E|LE\b"),
                   ("강화", r"강화|TEMP"), ("접합", r"접합|PVB"), ("반강화", r"반강화|배강도|H/S")):
        if re.search(_KIND_FIX.get(k, _air(pat)) if fix else _air(pat), t, re.I):
            kind.append(k)
    if table:
        got = _table_kinds(t)
        kind = kind if got is None else got
    if "삼중" in kind and "복층" in kind:
        kind.remove("복층")
    if GLASS_MIX and len(near) >= 2:
        mix = _glass_mix(t, near)
        if mix:
            return f"두께혼합({mix}) {''.join(kind) or '유리'}"
    if not th and not kind:
        # v42 (3): 예전에는 틀·바 규격 숫자를 두께로 읽어 유리 줄이 있었던 칸 — 두께를 지어내지 않고 '두께미상' 으로 둔다(면적은 그대로)
        return "두께미상" if rejected else None
    return f"{th + 'T ' if th else ''}{''.join(kind) or '유리'}".strip()


_TWIN = re.compile(r"이중\s*창|사중|4중")
_TWIN_ROW = re.compile(r"이\s*중\s*(?:미\s*서\s*기\s*|중*연\s*)?창(?!\s*유리)|2\s*중\s*(?:미\s*서\s*기\s*)?창(?!\s*(?:유리|문?\s*연결))|(?:사|(?<!\d)4)\s*중(?!\s*(?:로이|복층|접합|강화|투명|칼라)*\s*유리)")


def twin_word(s, row=False):
    """유리가 두 벌인 창을 말하는 낱말('이중창', '사중 미서기창', '4중')이 있는가. 겹수를 정하는 두 곳이 같이 쓴다.
    row: 유리 이름을 새로 읽는 부호(glass_row)에 쓰는 쪽. '이중 미서기창'·'2중창' 처럼 띄어 쓴 꼴까지 보고, 유리 자체를 말하는
    '이중창 유리'·'4중유리' 는 뺀다. 이미 유리 이름이 있는 부호(glass_layers)는 값이 바뀌지 않게 지금까지의 낱말만 본다."""
    return bool((_TWIN_ROW if row else _TWIN).search(s))


def glass_layers(item):
    """유리 겹수(1 또는 2). 겹수를 쓰는 곳은 모두 이 함수로 묻는다. 자기 칸 글로 다시 정한 창(item.glass_twin, takeoff/twin.py)은 그 값, 아니면 앞 버전 판정."""
    tw = getattr(item, "glass_twin", None)
    return tw["layers"] if tw and tw.get("layers") in (1, 2) else legacy_layers(item)


BAND_CAULK = "띠마다 겹수가 다른 창인데 유리 칸을 띠로 가르지 못해 유리주위코킹은 띠별로 내지 못하고 앞 겹수대로 냄 — 유리주위코킹 확인"


def band_layers(item):
    """v67: 띠마다 유리 겹수가 다른 창(section_glass 가 단면도로 정한 것) → [(띠 높이 mm, 겹수)] 아래→위. 없거나 띠 합이 창 높이와 다르면 None."""
    b = getattr(item, "glass_bands", None)
    bl = b.get("bands") if isinstance(b, dict) else None
    if not isinstance(bl, (list, tuple)) or not bl or not item.height:
        return None
    try:
        if not all(isinstance(q, (list, tuple)) and len(q) == 2 and type(q[1]) is int and q[1] in (1, 2) and not isinstance(q[0], (str, bool)) and float(q[0]) > 0 for q in bl):
            return None
        if abs(sum(float(h) for h, _ in bl) - item.height) > 1:
            return None
        return [(float(h), int(n)) for h, n in bl]
    except (TypeError, ValueError):
        return None


def band_perimeter(item, bl, min_w=150):
    """띠마다 겹수가 다른 창의 유리 칸 둘레 합(m/개, 겹수를 곱한 값). 그림의 유리 칸이 모두 한 띠 안에 들어갈 때만, 아니면 None."""
    rs = []
    pp, n = pane_perimeter(item, min_w=min_w, rects=rs)
    if not pp or not rs:
        return None
    if not bl or not getattr(item, "height", None):
        return None
    H, tot, y, edges = float(item.height), 0.0, 0.0, []
    for h, k in bl:
        if not h > 0:
            return None
        edges.append((y, y + h, k))
        y += h
    if abs(y - H) > 1:                             # 띠 높이의 합이 창 높이와 다르면 띠 자리를 모른다
        return None
    for x0, y0, x1, y1 in rs:
        a, b = H - max(y0, y1), H - min(y0, y1)      # 형판은 위가 0
        k = [k for lo, hi, k in edges if a >= lo - 60 and b <= hi + 60]
        if len(k) != 1:
            return None
        tot += 2 * (abs(x1 - x0) + abs(y1 - y0)) / 1000 * k[0]
    return tot


INNER_TALL = "안쪽 창은 전체 높이 미서기 짝으로 잼(칸 글이 고정이라 부른 것은 바깥 창뿐, 세로 나눔은 바깥 미서기 짝 그대로)"


def inner_tall_perimeter(item, fixed, min_w=150, tol=60):
    """v67: 바깥 창만 위(또는 아래)가 고정이고 안쪽 창은 전체 높이 미서기인 이중창의 안쪽 유리 칸 둘레 합(m/개).
    fixed: 바깥 고정창이 있는 쪽 "아래" 또는 "위". 일람표 그림의 유리 칸을 고정 줄과 미서기 줄로 가르고,
    미서기 줄의 칸을 세로로 이어 붙인 짝마다 폭은 그대로, 높이는 그림의 유리 범위 전체(고정 줄 끝까지)로 잰다.
    줄이 둘로 깨끗이 갈리지 않거나 미서기 짝을 못 가르면 None(부르는 쪽이 바깥 나눔으로 잰다)."""
    rs = []
    pp, n = pane_perimeter(item, min_w=min_w, rects=rs)
    if not pp or len(rs) < 2 or fixed not in ("아래", "위"):
        return None
    rs = [(min(a, c), min(b, d), max(a, c), max(b, d)) for a, b, c, d in rs]      # 형판은 위가 0
    top, bot = min(r[1] for r in rs), max(r[3] for r in rs)
    if fixed == "아래":
        fx = [r for r in rs if abs(r[3] - bot) <= tol]
        cut = min(r[1] for r in fx)
        mv = [r for r in rs if r not in fx]
        if not mv or any(r[3] > cut + tol for r in mv) or any(abs(r[1] - cut) > tol for r in fx):
            return None
    else:
        fx = [r for r in rs if abs(r[1] - top) <= tol]
        cut = max(r[3] for r in fx)
        mv = [r for r in rs if r not in fx]
        if not mv or any(r[1] < cut - tol for r in mv) or any(abs(r[3] - cut) > tol for r in fx):
            return None
    cols = []                                      # 미서기 줄의 짝: 가로 범위가 같은 칸(환기설비 자리처럼 세로로 나뉜 칸)은 한 짝
    for r in sorted(mv):
        hit = [c for c in cols if abs(c[0] - r[0]) <= tol and abs(c[1] - r[2]) <= tol]
        if hit:
            continue
        if any(min(c[1], r[2]) - max(c[0], r[0]) > tol for c in cols):
            return None                            # 가로로 어긋나게 겹치는 칸: 짝을 못 가른다
        cols.append((r[0], r[2]))
    edge = top if fixed == "아래" else bot
    if len(cols) < 2:                              # 미서기는 두 짝 이상: 한 칸뿐이면 짝을 가른 것이 아니다(여밈대 선을 못 읽음)
        return None
    if abs(min(r[0] for r in fx) - min(c[0] for c in cols)) > 80 or abs(max(r[2] for r in fx) - max(c[1] for c in cols)) > 80:
        return None                                # 고정 줄과 미서기 줄의 가로 범위가 같아야 한다(한쪽에만 고정창·유리가 있는 그림은 못 잰다)
    span = max(c[1] for c in cols) - min(c[0] for c in cols)
    if sum(c[1] - c[0] for c in cols) < 0.8 * span or sum(r[2] - r[0] for r in fx) < 0.8 * span:
        return None                                # 두 줄 모두 가로 범위를 유리가 채우고 있어야 한다
    split = 0
    for x0, x1 in cols:                            # 짝마다 미서기 줄의 끝(창 머리 또는 밑)에서 가운데 틀까지 칸이 끊김 없이 이어져 있어야 한다
        mine = sorted((r for r in mv if abs(r[0] - x0) <= tol and abs(r[2] - x1) <= tol), key=lambda r: r[1])
        if abs(mine[0][1] - top) > tol and fixed == "아래" or abs(mine[-1][3] - bot) > tol and fixed == "위":
            return None
        if abs((mine[-1][3] if fixed == "아래" else mine[0][1]) - cut) > 200:
            return None
        if any(b[1] - a[3] > tol for a, b in zip(mine, mine[1:])):
            return None
        split += len(mine) > 1
    if split == len(cols):
        return None                                # 모든 짝이 세로로 나뉘어 있다: 위·가운데·아래 3단 창일 수 있다(환기설비 자리는 한 짝에만 있다)
    return sum(2 * ((x1 - x0) + (bot - top)) for x0, x1 in cols) / 1000


def legacy_layers(item):
    """v66 까지의 판정: 이중창(외부/내부 유리 따로, '이중창', '사중 미서기')이면 2, 아니면 1. 일람표에서 모은 사양 글 전체를 본다(이웃 칸 글이 섞일 수 있다)."""
    txt = " ".join(x for x in (item.name, item.glass, getattr(item, "spec_text", "")) if x)
    if (re.search(r"외부\s*[:：]", txt) and re.search(r"내부\s*[:：]", txt)) or twin_word(txt):
        return 2
    return 1


def leaves(item, double_w=1500, figure=False):
    """문짝 수: 폭이 양개문폭 이상이거나 '쌍/양개/플러쉬볼트' 표기가 있으면 2.
    figure(rules '철물'.'문짝_그림우선'): 여닫이문(FSD·SD)은 일람표 그림에서 확정한 문짝 수가 있으면 그 값."""
    if figure and item.type in ("FSD", "SD"):
        from .doorleaf import picture_leaves
        n = picture_leaves(item)
        if n:
            return n
    txt = " ".join(x for x in (item.name, item.hardware, getattr(item, "spec_text", "")) if x)
    if re.search(r"쌍여닫|양개|쌍문|플러쉬\s*볼트|FLUSH", txt, re.I):
        return 2
    return 2 if (item.width or 0) >= double_w else 1


# v67 x_d: 유리 칸 자리에 그린 환기 장치(자료추정.유리행.환기설비칸제외)
# 단독 '벤트'·'VENT' 는 열리는 유리창 이름(벤트창·PROJECT VENT)이기도 해서 근거로 쓰지 않는다: 설비 말이 붙은 것만
VENT_WORD = re.compile(r"환기\s{0,3}(?:설비|장치|구|캡|유닛|유니트|시스템|기(?![능밀본]))|벤트\s{0,3}(?:캡|유닛|유니트|장치|설비)|벤틸레이"
                       r"|(?<![A-Za-z])(?:VENTILAT(?:OR|ION)|VENT\s{0,3}(?:CAP|UNIT))(?![A-Za-z])", re.I)
_VENT_NOT = re.compile(r"배연|SMOKE|환기\s{0,3}창|방충|벤트\s{0,3}창|(?:VENT|VENTILAT(?:OR|ION))\s{0,3}(?:WINDOW|SASH)|\A(?![\s\S]{0,300}?(?:VENTILATOR|VENT\s{0,3}(?:CAP|UNIT)|환기\s{0,3}(?:설비|장치|유닛|유니트|시스템)|벤틸레이터))[\s\S]{0,300}?(?:WINDOW|SASH)|PROJECT|프로젝트", re.I)      # 배연창·'환기창'·열리는 유리창 이름·방충망 글은 환기 장치 자리를 말하는 것이 아니다


def vent_word(s):
    """지시선 끝 글이 환기 장치를 말하는가."""
    return bool(VENT_WORD.search(s or "")) and not _VENT_NOT.search(s or "")


def vent_cells(it, min_w=150, tol=15, boxes=None):
    """일람표 그림의 유리 칸 가운데 X표(대각선 둘)로 채웠고, 그 칸 안에서 시작한 지시선이 환기 장치 글로 가는 칸 → [(폭 mm, 높이 mm, 글)].
    둘 다 맞아야 한다(X표만 있거나 글만 있으면 빈 목록). 지시선은 칸 안에서 선 끝이 하나뿐인 점에서 시작하고 창틀 선·X표 선은 따라가지 않는다.
    boxes: 목록을 주면 확정한 칸의 형판 좌표 (x0, y0, x1, y1)을 더한다."""
    sh = getattr(it, "region_sheet", None)
    if sh is None or not getattr(it, "region", None) or not it.width or not it.height:
        return []
    from .elevmatch import make_template
    origin = []
    tp = make_template(it, tol, origin, clip=pane_fix())
    if not tp or not origin:
        return []
    rects = []
    pane_perimeter(it, tol, min_w, rects, tp)
    diag = [p[1:] for p in tp[2] if p[0] == "d"]
    near = lambda x, y, u, v, e: abs(x - u) <= e and abs(y - v) <= e

    def joins(d, a, b):
        return near(d[0], d[1], *a, 20) and near(d[2], d[3], *b, 20) or near(d[0], d[1], *b, 20) and near(d[2], d[3], *a, 20)
    xrects = [r for r in rects if any(joins(d, (r[0], r[1]), (r[2], r[3])) for d in diag) and any(joins(d, (r[0], r[3]), (r[2], r[1])) for d in diag)]
    if not xrects:
        return []
    ox, oy = origin
    l, t, r_, b = it.region
    m = (b - t) * 0.1
    segs = [s for s in sh.segments if l - m <= min(s[0], s[2]) and max(s[0], s[2]) <= r_ + m and t - m <= min(s[1], s[3]) and max(s[1], s[3]) <= b + m]
    texts = [v for v in sh.texts if l - m <= v.cx <= r_ + m and t - m <= v.cy <= b + m and (v.text or "").strip()]

    def at(x, y):
        """점 곁의 글(글 상자에서 글 높이 안)."""
        out = []
        for v in texts:
            h = getattr(v, "size", None) or abs(v.y1 - v.y0) or 1
            if v.x0 - h <= x <= v.x1 + h and v.y0 - 0.6 * h <= y <= v.y1 + 0.6 * h:
                out.append(v.text.strip())
        return out
    W, H = tp[0], tp[1]

    def on_x(s):
        """X표를 이루는 선(토막 포함): 두 끝이 X표 칸의 한 대각선 위에 있다."""
        for r in xrects:
            x0, y0, x1, y1 = ox + r[0], oy + r[1], ox + r[2], oy + r[3]
            L = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
            if not all(x0 - 20 <= x <= x1 + 20 and y0 - 20 <= y <= y1 + 20 for x, y in ((s[0], s[1]), (s[2], s[3]))):
                continue
            for ay, by in ((y0, y1), (y1, y0)):
                if all(abs((x1 - x0) * (y - ay) - (by - ay) * (x - x0)) / L <= 20 for x, y in ((s[0], s[1]), (s[2], s[3]))):
                    return True
        return False

    def on_frame(s):
        """창틀 선: 유리 칸의 변·창 바깥 테두리에 겹치는 가로·세로 선, 또는 나란한 짝(두 줄 창틀)이 있는 선."""
        vert = abs(s[0] - s[2]) <= 3
        if not vert and abs(s[1] - s[3]) > 3:
            return False
        k = 0 if vert else 1                     # 선의 자리(세로선은 x), 1-k 는 뻗는 쪽
        off = (ox, oy)
        pos = (s[k] + s[k + 2]) / 2 - off[k]
        a, b = sorted((s[1 - k] - off[1 - k], s[3 - k] - off[1 - k]))
        over = lambda u, v: min(b, v) - max(a, u)
        edges = [(r[k], r[1 - k], r[3 - k]) for r in rects] + [(r[k + 2], r[1 - k], r[3 - k]) for r in rects]
        edges += [(0.0, 0.0, (H, W)[k]), ((W, H)[k], 0.0, (H, W)[k])]
        if any(abs(pos - e) <= 8 and over(u, v) >= 0.5 * min(b - a, v - u) for e, u, v in edges):
            return True
        for q in segs:
            if abs(q[k] - q[k + 2]) <= 3 and 2 < abs((q[k] + q[k + 2]) / 2 - off[k] - pos) <= FRAME_PAIR:
                u, v = sorted((q[1 - k] - off[1 - k], q[3 - k] - off[1 - k]))
                if over(u, v) >= 0.8 * (b - a):
                    return True
        return False
    lead = [s for s in segs if not on_x(s) and not on_frame(s)]

    def single(p):
        """점 p 에 닿는 지시선 후보가 끝 하나뿐인가(다른 끝도 없고 지나가는 선도 없음)."""
        ends_ = sum(near(*q, *p, 8) for s in lead for q in ((s[0], s[1]), (s[2], s[3])))
        if ends_ != 1:
            return False
        for s in lead:
            if near(s[0], s[1], *p, 8) or near(s[2], s[3], *p, 8):
                continue
            dx, dy = s[2] - s[0], s[3] - s[1]
            L2 = dx * dx + dy * dy
            if L2:
                t_ = ((p[0] - s[0]) * dx + (p[1] - s[1]) * dy) / L2
                if 0 < t_ < 1 and near(s[0] + t_ * dx, s[1] + t_ * dy, *p, 8):
                    return False
        return True
    found = []
    for r in xrects:
        x0, y0, x1, y1 = ox + r[0], oy + r[1], ox + r[2], oy + r[3]
        inside = lambda x, y: x0 + 10 < x < x1 - 10 and y0 + 10 < y < y1 - 10
        ends = []
        for s in lead:                       # 지시선의 시작: 칸 안의, 선 끝이 하나뿐인 점
            for a, z in (((s[0], s[1]), (s[2], s[3])), ((s[2], s[3]), (s[0], s[1]))):
                if inside(*a) and single(a):
                    ends.append(z)
        seen, said = [], []
        for _ in range(5):                   # 꺾인 지시선을 끝점끼리 이어 따라간다
            nxt = []
            for p in ends:
                if any(near(*p, *q, 8) for q in seen):
                    continue
                seen.append(p)
                if inside(*p):
                    for s in lead:
                        for a, z in (((s[0], s[1]), (s[2], s[3])), ((s[2], s[3]), (s[0], s[1]))):
                            if near(*a, *p, 8):
                                nxt.append(z)
                    continue
                said += at(*p)
                for s in lead:
                    for a, z in (((s[0], s[1]), (s[2], s[3])), ((s[2], s[3]), (s[0], s[1]))):
                        if near(*a, *p, 8):
                            nxt.append(z)
            ends = nxt
        hit = [w for w in said if vent_word(w)]
        if hit and len(set(hit)) == len(set(said)):      # 지시선이 닿은 글이 모두 환기 장치 글(다른 글에도 닿으면 어느 것인지 모른다)
            found.append((round(r[2] - r[0]), round(r[3] - r[1]), hit[0]))
            if boxes is not None:
                boxes.append(r)
    return found


# v67 x_d: 창틀(두 줄)로 그린 그림에서 짝 없는 외줄 하나가 만든 좁은 칸(자료추정.유리행.외줄좁은칸)
SLIVER_MAX = 200            # 이보다 좁은 칸만 본다(mm)
FRAME_PAIR = 80             # 창틀 두 줄의 간격(mm) 상한


def _pair_spans(vs, x, y0, y1):
    """세로선 x 곁(FRAME_PAIR 안)에 높이의 80% 이상 겹치는 나란한 선이 있는가 = 창틀 두 줄의 한 줄."""
    for dx in sorted({round(p[1]) for p in vs if 2 < abs(p[1] - x) <= FRAME_PAIR}):      # 15mm 이하의 얇은 두 줄도 짝
        iv = sorted((max(p[2], y0), min(p[3], y1)) for p in vs if abs(p[1] - dx) <= 3 and p[3] > y0 and p[2] < y1)
        got, end = 0.0, y0
        for a, b in iv:
            got += max(0.0, b - max(a, end))
            end = max(end, b)
        if got >= 0.8 * (y1 - y0):
            return True
    return False


def _runs_out(sh, x, top, bot):
    """장 좌표의 세로선 x 가 창 안쪽에서 위(top)나 아래(bot) 밖까지 지나가는가(맞닿은 토막은 한 선).
    창 끝에 닿기만 하는 치수 보조선은 아니다."""
    runs = []
    for a, b in sorted(sorted((s[1], s[3])) for s in sh.segments if abs(s[0] - s[2]) <= 3 and abs((s[0] + s[2]) / 2 - x) <= 3):
        if runs and a <= runs[-1][1] + 3:
            runs[-1][1] = max(runs[-1][1], b)
        else:
            runs.append([a, b])
    return any(a <= top - FRAME_PAIR and b >= top + FRAME_PAIR or b >= bot + FRAME_PAIR and a <= bot - FRAME_PAIR for a, b in runs)


def _dim_module(it, ox, x0, x1, x):
    """합친 칸(x0~x1)이 가로 치수 한 구간 그대로이고 외줄 x 에는 치수 경계가 없는가(도면이 그 둘을 한 모듈로 적음). 형판 좌표, 못 읽으면 False.
    외줄 x 에 치수 경계가 있으면 None(합치지 않는다)."""
    try:
        from . import glass_review as G
        leaves = [(a - ox, b - ox) for g in G._dim_groups(it.region_sheet, it.region)[0] for a, b, _ in g["leaves"]]
    except Exception:
        return False
    if any(abs(e - x) <= FRAME_PAIR and abs(e - x) < min(abs(e - x0), abs(e - x1)) for lf in leaves for e in lf):      # 합친 칸 자신의 바깥 경계는 아니다
        return None
    return any(-3 <= x0 - a <= FRAME_PAIR and -3 <= b - x1 <= FRAME_PAIR for a, b in leaves)


def sliver_panes(it, min_w=150, tol=15, keep=()):
    """창틀을 두 줄로 그린 그림에서 한쪽이 짝 없는 외줄인 좁은 칸(SLIVER_MAX 미만)을 유리 한 장으로 세지 않는다 → (둘레 합 m/개, 칸 수, 합친 수, 뺀 수, [칸]) 또는 None(바꿀 것 없음).
    - 안쪽 외줄: 옆 칸과 합친 폭이 양쪽 창틀로 막힌 다른 칸 셋 이상의 폭과 같고(920 + 170 = 옆 칸들의 1,090), 외줄이 창틀이 아니라는 그림 근거가 있을 때만 합친다
      (합친 칸이 가로 치수 한 구간 그대로이고 외줄 자리에 치수 경계가 없음, 또는 외줄이 창 밖으로 이어짐).
    - keep: 다른 처리(환기 장치 칸)가 맡은 칸(형판 좌표). 합치거나 빼지 않는다.
    - 바깥 끝의 외줄: 반대쪽 끝은 창틀 두 줄인데 이쪽 끝만 외줄이고 그 안쪽에 창틀이 있으면, 마지막 창틀 밖의 띠라 뺀다.
    근거가 모자라면 그 칸은 그대로 둔다."""
    from .elevmatch import make_template
    org = []
    tp = make_template(it, tol, org, clip=pane_fix())
    if not tp or not org:
        return None
    W = tp[0]
    ox, oy = org
    sh = it.region_sheet
    rects = []
    pane_perimeter(it, tol, min_w, rects, tp, drop_x=True, origin=org)
    if len(rects) < 20:
        return None
    vs = [p for p in tp[2] if p[0] == "v"]
    pair = {}

    def paired(x, r):
        k = (round(x), round(r[1]), round(r[3]))
        if k not in pair:
            pair[k] = _pair_spans(vs, x, r[1], r[3])
        return pair[k]
    both = [r for r in rects if paired(r[0], r) and paired(r[2], r)]
    if len(both) < max(20, 0.7 * len(rects)):
        return None                              # 창틀을 두 줄로 그린 그림이 아니다
    widths = [r[2] - r[0] for r in both if r[2] - r[0] >= SLIVER_MAX]
    by_left = {(round(r[0]), round(r[1]), round(r[3])): r for r in rects}
    by_right = {(round(r[2]), round(r[1]), round(r[3])): r for r in rects}
    gone, added, merged, dropped = set(), [], 0, 0
    keep = {tuple(k) for k in keep}
    bands = {}                                   # 마지막 창틀 밖 띠로 뺀 (왼, 오른) → (안쪽 선 x, [칸])
    for r in rects:
        if not r[2] - r[0] < SLIVER_MAX or r in gone or r in keep:
            continue
        l_, r_ = paired(r[0], r), paired(r[2], r)
        if l_ == r_:
            continue
        x = r[2] if l_ else r[0]                 # 짝 없는 쪽
        if abs(x - W) <= 3 or abs(x) <= 3:       # 바깥 끝(창 끝에 정확히 닿는 것만)
            other = (0.0 if x > W / 2 else float(W))
            out_ = 1 if x > W / 2 else -1        # 창 밖 쪽에 짝 선이 있으면 창틀이다
            beside = [((s[0] + s[2]) / 2, min(s[1], s[3]) - oy, max(s[1], s[3]) - oy) for s in sh.segments
                      if abs(s[0] - s[2]) <= 3 and 3 < ((s[0] + s[2]) / 2 - ox - x) * out_ <= FRAME_PAIR]

            def covered_(c):                    # 같은 자리의 토막을 이어서 본다
                got_, end_ = 0.0, r[1]
                for a_, b_ in sorted((a_, min(b_, r[3])) for q_, a_, b_ in beside if abs(q_ - c) <= 3):
                    got_ += max(0.0, b_ - max(a_, end_))
                    end_ = max(end_, b_)
                return got_
            twin_ = any(covered_(c) >= 0.8 * (r[3] - r[1]) for c, _, _ in beside)
            if paired(other, r) and not twin_:
                gone.add(r)
                dropped += 1
                bands.setdefault((round(r[0]), round(r[2])), (other, []))[1].append(r)
            continue
        n = (by_left if l_ else by_right).get((round(x), round(r[1]), round(r[3])))
        if n is None or n in gone or n in keep or n[2] - n[0] < SLIVER_MAX or not paired(n[2] if l_ else n[0], n):
            continue
        u = (min(r[0], n[0]), r[1], max(r[2], n[2]), r[3])
        if sum(abs((u[2] - u[0]) - w) <= 10 for w in widths) < 3:
            continue
        mod = _dim_module(it, ox, u[0], u[2], x)
        if mod is None or not (mod or _runs_out(sh, ox + x, oy, oy + tp[1])):
            continue
        gone |= {r, n}
        added.append(u)
        merged += 1
    # 같은 띠가 다른 줄에도 남은 것: 안쪽 창틀 줄이 없어 위 검사에 안 걸린 칸. 띠를 뺀 줄이 셋 이상이고, 띠의 안쪽 선이 뺀 줄과 남은 줄을
    # 끊김 없는 선 하나로 잇고, 남은 칸의 양쪽 선에 창틀 짝이 없을 때만 같은 띠로 본다(T현장 ACW-113: 17줄 가운데 7줄에서 확인)
    for (a_, b_), (_, got) in bands.items():
        if len(got) < 3:
            continue
        inner = b_ if abs(a_) <= 3 else a_
        runs = []
        for p, q in sorted((p[2], p[3]) for p in vs if abs(p[1] - inner) <= 3):
            if runs and p <= runs[-1][1] + 3:
                runs[-1][1] = max(runs[-1][1], q)
            else:
                runs.append([p, q])
        for r in rects:
            if r in gone or r in keep or (round(r[0]), round(r[2])) != (a_, b_) or paired(r[0], r) or paired(r[2], r):
                continue
            lo, hi = min(r[1], min(g[1] for g in got)), max(r[3], max(g[3] for g in got))
            if any(p <= lo + FRAME_PAIR and q >= hi - FRAME_PAIR for p, q in runs):
                gone.add(r)
                dropped += 1
    if not merged and not dropped:
        return None
    out = [r for r in rects if r not in gone] + added
    return sum(2 * ((r[2] - r[0]) + (r[3] - r[1])) for r in out) / 1000, len(out), merged, dropped, out


def _cut_excluded(it, min_w=150, tol=15):
    """창틀 없는 구간을 뺀 조각 규격 창에서 칸 전체가 뺀 구간 안(창틀 두께 FRAME_PAIR 오차)에 있는 유리 칸 → (둘레 합 m/개, 칸 수) 또는 None(그런 칸이 없거나 남는 칸이 없음)."""
    from .elevmatch import make_template
    ex = (getattr(it, "frameless", None) or {}).get("excluded")
    if not ex:
        return None
    org = []
    tp = make_template(it, tol, org, clip=pane_fix())
    if not tp or not org:
        return None
    rects = []
    pane_perimeter(it, tol, min_w, rects, tp, drop_x=True, origin=org)
    ox, oy = org
    cut = [r for r in rects if any(e[0] - FRAME_PAIR <= ox + r[0] and ox + r[2] <= e[2] + FRAME_PAIR
                                   and e[1] - FRAME_PAIR <= oy + r[1] and oy + r[3] <= e[3] + FRAME_PAIR for e in ex)]
    if not cut or len(cut) == len(rects):
        return None
    return sum(2 * ((r[2] - r[0]) + (r[3] - r[1])) for r in cut) / 1000, len(cut)


TALL_PANE = 6000          # 가로틀 없이 이보다 긴(mm) 유리 칸은 가로 이음을 확인하라고 알린다
PANE_FIX = None           # v70 자료추정.유리칸바로잡기. None 이면 app/rules.json 에서 읽고, compute 가 자기 규칙표로 덮는다


def pane_fix(rules=None):
    global PANE_FIX
    if rules is None and PANE_FIX is not None:
        return PANE_FIX
    if rules is None:
        rules = load_rules(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules.json"))
    ar = rules.get("자료추정")
    PANE_FIX = bool(isinstance(ar, dict) and ar.get("사용") and ar.get("유리칸바로잡기"))
    return PANE_FIX


def pane_perimeter(item, tol=15, min_w=150, rects=None, tpl=None, dropped=None, drop_x=False, origin=None, kept_x=None):
    """형판(일람표 입면 그림)에서 유리 칸을 찾아 칸 둘레 합(m, 1개당).

    모든 가로·세로 선 위치로 격자를 만들고, 창틀처럼 얇은 칸(min_w 미만)은 벽으로 본다.
    이웃 칸 사이에 선이 없으면 같은 유리로 합친다(합집합). 합쳐진 덩어리 하나 = 유리 한 장.
    rects: 목록을 주면 유리로 센 칸의 (x0, y0, x1, y1)(형판 좌표, mm)을 더한다(v47 강화도어 문짝 칸 가르기용, 반환값은 그대로).
    tpl: v51 유리문 문짝 가르기가 따로 찾은 형판(끊긴 외곽선을 이은 것)을 줄 때만. 없으면 make_template 그대로.
    v70(유리칸바로잡기): drop_x(유리주위코킹을 재는 쪽)면 대각선 둘(X)이
    네 모서리를 잇는 칸도 세지 않는다. 지시선 글이 환기 장치인 X표 칸(vent_cells)은 그 처리가 맡으므로 남긴다. dropped: 뺀 칸의 (까닭 "X", 상자).
    """
    fix = pane_fix()
    tp = tpl
    if tp is None:
        try:
            from .elevmatch import make_template
            origin = []
            tp = make_template(item, tol, origin, clip=fix)
        except Exception:
            tp = None
    if not tp:
        return None, 0
    W, H, parts = tp

    def uniq(vals):
        out = []
        for v in sorted(vals):
            if not out or v - out[-1] > tol:
                out.append(v)
        return out
    xs = uniq([0.0, float(W)] + [p[1] for p in parts if p[0] == "v" and (p[3] - p[2]) >= 50])
    ys = uniq([0.0, float(H)] + [p[1] for p in parts if p[0] == "h" and (p[3] - p[2]) >= 50])
    if len(xs) * len(ys) > 40000:
        return None, 0

    def cover(kind, c, a, b):
        tot = []
        for p in parts:
            if p[0] == kind and abs(p[1] - c) <= tol * 1.5 and p[3] > a and p[2] < b:
                tot.append((max(p[2], a), min(p[3], b)))
        tot.sort()
        s_, e_, acc = None, None, 0.0
        for x, y in tot:
            if e_ is None or x > e_:
                if e_ is not None:
                    acc += e_ - s_
                s_, e_ = x, y
            else:
                e_ = max(e_, y)
        if e_ is not None:
            acc += e_ - s_
        return acc / max(b - a, 1e-9)

    nx, ny = len(xs) - 1, len(ys) - 1
    # 얇은 칸(창틀)은 합친 다음 덩어리 크기로 판단한다 (격자 간격만 보고 버리면 큰 유리가 잘림)
    ok = [[True for j in range(ny)] for i in range(nx)]
    parent = {}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    for i in range(nx):
        for j in range(ny):
            if ok[i][j]:
                parent[(i, j)] = (i, j)
    for i in range(nx):
        for j in range(ny):
            if not ok[i][j]:
                continue
            if i + 1 < nx and ok[i + 1][j] and cover("v", xs[i + 1], ys[j], ys[j + 1]) < 0.9:
                union((i, j), (i + 1, j))
            if j + 1 < ny and ok[i][j + 1] and cover("h", ys[j + 1], xs[i], xs[i + 1]) < 0.9:
                union((i, j), (i, j + 1))
    regions = defaultdict(list)
    for c in parent:
        regions[find(c)].append(c)
    total, n = 0.0, 0
    own, seen = [], []
    d0 = len(dropped) if dropped is not None else 0
    diag = [p[1:] for p in parts if p[0] == "d"] if fix and drop_x else []

    def joins(x0, y0, x1, y1):
        near = lambda u, v, x, y: abs(u - x) <= 2 * tol and abs(v - y) <= 2 * tol
        return any(near(d[0], d[1], x0, y0) and near(d[2], d[3], x1, y1) or near(d[2], d[3], x0, y0) and near(d[0], d[1], x1, y1)
                   for d in diag)
    reserved = None
    for cells in regions.values():
        i0 = min(c[0] for c in cells); i1 = max(c[0] for c in cells)
        j0 = min(c[1] for c in cells); j1 = max(c[1] for c in cells)
        # 덩어리가 바깥 테두리를 뚫고 나가면(선이 없는 빈 공간) 유리로 보지 않음
        if (i1 - i0 + 1) * (j1 - j0 + 1) != len(cells):
            continue
        w, h = xs[i1 + 1] - xs[i0], ys[j1 + 1] - ys[j0]
        if w < min_w or h < min_w:
            continue
        if min(cover("v", xs[i0], ys[j0], ys[j1 + 1]), cover("v", xs[i1 + 1], ys[j0], ys[j1 + 1]),
               cover("h", ys[j0], xs[i0], xs[i1 + 1]), cover("h", ys[j1 + 1], xs[i0], xs[i1 + 1])) < 0.6:
            continue
        box = (xs[i0], ys[j0], xs[i1 + 1], ys[j1 + 1])
        seen.append(box)
        why = None
        if fix:
            if diag and joins(*box) and joins(box[0], box[3], box[2], box[1]):
                if reserved is None:
                    reserved = []
                    try:
                        vent_cells(item, min_w, tol, reserved)
                        # 같은 칸은 문짝을 가를 때만 뺀다. 문짝 판독은 X도 포함한 원그림을 쓴다.
                        from .tempered_glass import leaf_cells
                        reserved.extend(leaf_cells(item, origin, min_w, tol))
                    except Exception:
                        reserved = False              # 환기·문짝 칸을 못 가리면 남긴다
                if reserved is not False and not any(all(abs(a - b) <= 2 * tol for a, b in zip(box, v)) for v in reserved):
                    if origin and panel70.glass_mark(item.region_sheet, origin[0]+box[0], origin[1]+box[1],
                                                     origin[0]+box[2], origin[1]+box[3]):
                        if kept_x is not None:
                            kept_x.append(box)
                    else:
                        why = "X"
        if why:
            if dropped is not None:
                dropped.append((why, box))
            continue
        total += 2 * (w + h) / 1000
        n += 1
        own.append(box)
        if rects is not None:
            rects.append(box)
    if n and tpl is None and getattr(item, "frame_yspan", None):
        from . import size_a68
        from .elevmatch import make_template
        org = []
        make_template(item, tol, org)
        if not org or size_a68.frame_marks_missed(item, org, seen):      # 표시가 있는 칸을 못 읽음: 부분값을 내지 않는다
            if rects is not None:
                del rects[len(rects) - n:]
            if dropped is not None:
                del dropped[d0:]
            return None, 0
    return (total if n else None), n


def _ckey(c):
    """부호 비교용(floor_metal._code_key 와 같은 규칙): 띄어쓰기·하이픈 없애고 숫자 앞 0 을 뗀다."""
    k = re.sub(r"[\s\-]", "", c or "").upper()
    return re.sub(r"(?<=[A-Z])0+(?=\d)", "", k)


def spec_of(it):
    """부호의 사양 글 전체(유리 묶음 이름·철물 읽기에 쓰는 글).
    v32 1단계: run.py 가 빈 frame 에 spec_text 를 복사해 두므로(엑셀 '프레임' 칸 표시용) 두 칸이 같은 글이면 한 번만 쓴다.
    칸 안에서 원래 반복된 낱말은 지우지 않는다(같은 글 '전체'가 같을 때만 뺀다)."""
    _parts = []
    for x in (getattr(it, "spec_text", ""), it.frame, it.glass, it.hardware):
        if x and x not in _parts:
            _parts.append(x)
    return " ".join(_parts)


def glass_key(it):
    """compute 가 이 부호의 유리 면적을 더하는 파생물량 줄 이름('유리 12T 강화 (m2)'), 유리 줄이 없으면 None."""
    g = _glass_name(it, spec_of(it))
    return f"유리 {g} (m2)" if g else None


def _glass_name(it, spec):
    """유리 줄 이름. v58: 유리 범위 검산(glass_review.extent)을 거친 부호는 그 결과의 줄 이름(검산 실패면 None = 면적 빈칸).
    검산을 하지 않은 부호(스위치 꺼짐, 다른 양식)는 v57 그대로."""
    ev = getattr(it, "glass_review", None)
    if ev is not None and getattr(ev, "extent", None) is not None:
        return ev.glass_label or None
    if getattr(it, "size_glass", None):      # v68 크기부호: 한 창에 종류가 다른 유리(sizecode.glass_mix)
        return it.size_glass
    g = glass_label(ev.glass if ev and ev.split else it.glass or spec)
    if g is None:
        gr = getattr(it, "glass_row", None)      # v64: 이름을 못 읽던 창만, 자기 칸의 유리 행에서 종류·범위·겹수를 다 확인한 때
        if gr and gr["state"] == "채움":
            return gr["label"]
    rn = getattr(it, "glass_rename", None)       # v66: 이름을 정한 뒤 바뀐 것이 없을 때만(앞 이름이 그대로일 때만) 새 이름. 문짝을 뺀 뒤 옮기는 부호는 여기서 앞 이름 그대로
    if rn and rn["mode"] == "이름" and g == rn["old"]:
        return rn["new"]
    return g


# v64 (유리 행, rules '자료추정'.'유리행'): 유리가 아닌 부호와 유리인지 모르는 부호
INNER_PANES = "안쪽 유리 칸 나눔은 바깥과 같다고 봄(일람표에 안쪽 그림 없음)"      # 새로 채운 이중창의 유리주위코킹(두 겹)
_NG_MAT = re.compile(r"그\s*릴|GRILLE?|루\s*버|LOUV[ER]+|셔\s*[터타]|셧\s*터|SHUTTER|갤러리", re.I)
_NG_MADE = re.compile(r"(?:알루미늄|(?<![A-Z])AL[.']?|스틸|STEEL|STL|SST|STS|SUS|스[텐테]인?리?스?|철재|목재|PVC|코팅|도장|마감|고정|방우|환기|급기|배기|통풍)\s*$", re.I)
_NG_GLASS = re.compile(r"유리|글라스|GLASS|복층|로이|LOW-?E|강화|접합|페어|PAIR|아크릴|폴리카보|[+]\s*공기|[+]\s*\d+\s*(?:A|AR|AIR)(?![A-Z])", re.I)
_NG_WIN = re.compile(r"고정\s*창|미\s*서\s*기|미닫이|프로젝트|여닫이\s*창|케이스먼트|슬라이딩|커튼\s*월(?!\s*(?:단열\s*)?바)|(?<![A-Z])FIX(?![A-Z])|(?<![A-Z])P/?J(?![A-Z])", re.I)
_NG_FIG = re.compile(r"F|FIX|F\.|FIX\.|G\s*-?\s*\d{1,2}|고정창?", re.I)


KS_TITLE = False    # v67: 시험 규격 이름 속의 낱말은 재료가 아니다(rules 자료추정.유리행.시험규격글. compute·glass_row.attach 가 맞춘다)
_KS = re.compile(r"KS\s*[A-Z]\s*\d{3,5}\s*\(")      # 'KS F 2637(문, 창, 셔터의 침입저항 시험 방법': 규격 번호 바로 뒤 괄호가 규격 이름


def in_ks_title(s, at):
    """글 s 의 at 자리가 KS 규격 번호 바로 뒤 괄호(규격 이름) 안인가. 괄호가 닫히지 않았으면 줄 끝까지를 이름으로 본다."""
    done = 0
    for k in _KS.finditer(s or ""):
        if k.end() > at:
            break
        if k.start() < done:                          # 앞 규격 이름 안에 든 것: 그 이름이 이미 at 을 품지 않았다
            continue
        depth, e = 1, k.end()
        while e < len(s) and e <= at and s[e] not in "\r\n":      # 이름 안의 괄호는 짝을 세고, 닫히지 않았으면 그 줄 끝까지만
            depth += (s[e] == "(") - (s[e] == ")")
            if depth == 0:
                break
            e += 1
        if at < e:
            return True
        done = e
    return False


def v67_switch(rules, name):
    """rules 자료추정.유리행.<name> 이 켜져 있는가(유리행이 꺼져 있으면 꺼짐). 값이 묶음이면 그 '사용'."""
    ar = (rules or {}).get("자료추정")
    c = ar.get("유리행") if isinstance(ar, dict) else None
    if not (isinstance(c, dict) and ar.get("사용") and c.get("사용")):
        return False
    v = c.get(name)
    return bool(v.get("사용") if isinstance(v, dict) else v)


def ng_mat(s, name=False):
    """그릴·루버·셔터·갤러리를 재료로 말하는 낱말(정규식 결과) 또는 None. 자리를 말하는 것('방화셔터 상부', 재료·마감 글 없이 적힌 '갤러리')은 뺀다. name: 명칭 칸의 글."""
    for m in _NG_MAT.finditer(s or ""):
        a, b = s[:m.start()], s[m.end():]
        if KS_TITLE and in_ks_title(s, m.start()):      # 시험 규격의 이름('문, 창, 셔터의 침입저항 시험')
            continue
        if m.group(0)[0] in "셔셧" and re.match(r"\s*(?:상부|하부|상단|하단|측면|옆|위)(?!\s*창)", b):
            continue
        if m.group(0) == "갤러리" and not name and not re.match(r"\s*(?:창|문|도어)", b) and not _NG_MADE.search(a):
            continue
        return m
    return None


def _glass_marks(it):
    """그림 칸 안의 유리 표시(F·FIX·G기호) 수."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg:
        return 0
    return sum(1 for t in sh.texts if rg[0] <= t.cx <= rg[2] and rg[1] <= t.cy <= rg[3] and _NG_FIG.fullmatch((t.text or "").strip()))


def not_glass(it, spec):
    """유리와 상관없는 부호인가. 반환 ('뺌'|'미확인'|'혼합'|None, 까닭). 부호 이름(AG·FST)은 보지 않고 적힌 글과 그림 표시만 본다.
    뺌: 명칭·재료 글이 그릴·루버·셔터뿐이고 유리 낱말도, 고정창·미서기창 같은 창 이름도, 그림의 유리 표시도 없다.
    미확인: 유리 낱말·창 이름·유리 표시가 하나도 없는데 그릴 등으로 적혀 있지도 않다(값은 그대로 둔다).
    혼합: '알루미늄 그릴창 / 알루미늄 미서기창' 처럼 한 틀에 그릴과 창이 같이 적혀 있다(값은 그대로 둔다)."""
    if getattr(it, "layout", "") == "doorlist":
        return None, ""
    t = " ".join(x for x in (it.name, spec) if x)
    m, win = ng_mat(it.name, True) or ng_mat(spec), _NG_WIN.search(t)
    if m and re.search(r"(?:그\s*릴|루\s*버|갤러리)\s*창\s*[/+,및]\s*[^/+,]{0,12}(?:미\s*서\s*기|고정|프로젝트|여닫이)\s*창|(?:미\s*서\s*기|고정|프로젝트|여닫이)\s*창\s*[/+,및]\s*[^/+,]{0,12}(?:그\s*릴|루\s*버|갤러리)\s*창", t):
        return "혼합", "그릴창과 창이 한 틀, 유리 면적이 많을 수 있음"
    if _NG_GLASS.search(t) or _glass_marks(it):
        return None, ""
    if m and not win and not re.search(r"D", it.type or "") and not re.search(r"창(?!틀|호)", re.sub(r"(?:그\s*릴|루\s*버|셔\s*터|갤러리)\s*창", " ", t)):
        return "뺌", f"명칭·재료가 '{m.group(0)}' 이고 유리 글·유리 표시가 없음"
    if win and not re.search(r"그\s*릴\s*고정\s*창", t):
        return None, ""
    from .tempered_glass import _column_text
    if re.search(r"유리|글라스|GLASS|강화|로이|LOW-?E|복층|접합", _column_text(it), re.I):       # 칸에 유리 글이 있다(유리 행을 읽지 않는 문 부호): '못 찾음' 이 아니다. 문짝 유리는 유리문_유리 시트가 맡는다
        return None, ""
    return "미확인", "유리 여부 미확인 — 일람표 칸에서 유리 글도 그림의 유리 표시도 못 찾음"


def _mixed_band(it):
    """그릴창과 미서기창이 한 틀인 부호의 맨 아래 띠: 부분 높이 치수(합 = 창 높이)의 맨 아래 것 (높이 mm, ㎡/개) 또는 None."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg or not it.width or not it.height:
        return None
    m = 0.5 * (rg[2] - rg[0])
    ds = [(min(d["span"]), max(d["span"]), d["val"]) for d in getattr(sh, "dims", None) or ()
          if d["o"] == "v" and rg[0] - m <= d["tx"] <= rg[2] + m and rg[1] <= d["ty"] <= rg[3]]
    for a, b, v in ds:
        if abs(v - it.height) > 1:
            continue
        tol = 0.01 * (b - a)
        low = [q for q in ds if abs(q[1] - b) <= tol and q[2] < v - 1]
        for q in low:
            if any(abs(p[1] - q[0]) <= tol and abs(p[0] - a) <= tol for p in ds):
                return q[2], q[2] * it.width / 1e6
    return None


# ---------------------------------------------------------------------------------------------------------
# v67 (갈래 d) 창호주위코킹·충전의 조각 둘레. rules '자료추정'.'조각규격'.'코킹_조각둘레' (끄면 v66 과 같이 총폭×높이 둘레)
#  - 벽·기둥(X표 구간)으로 끊긴 조각은 조각마다 2×(폭+높이). 그림을 두 줄로 나눠 그린 자리(줄바꿈)는 끊긴 것이 아니라 한 조각으로 잇는다
#    (윗줄 끝과 아랫줄 처음 사이에 뺀 구간·치수 밖 X표가 없을 때)
#  - 붙어 있는 계단 모양 띠는 겉 둘레 하나: 2×폭 합 + 양 끝 띠 높이 + 이웃 띠 높이 차의 합(이웃 띠가 서로의 높이 안에 들어 있다고 봄)
#  - 빈 구간을 두고 떨어진 조각(그 사이가 무엇인지 그림에 없음)과 조각 자리를 모르는 것은 앞 값 그대로 + 표시
CAULK_SRC = "자료 추정 기준(근거: 일람표 그림에 벽·기둥 구간이 표시된 건물 2곳, 내역으로는 못 가림. 확신 중간)"
CAULK_SRC_STEP = "자료 추정 기준(근거: 붙어 있는 띠 사이에는 벽이 없다는 도면 해석, 그림으로 본 건물 1곳. 확신 중간)"
CAULK_OLD = "코킹 길이는 W×H 기준이라 실제와 다름, 확인"      # pieces.py 의 조각 규격 글 끝(조각 둘레로 낸 부호는 caulk_words 가 바꾼다)


def caulk_piece_on(R):
    a = (R or {}).get("자료추정")
    p = a.get("조각규격") if isinstance(a, dict) else None
    return bool(isinstance(p, dict) and a.get("사용") and p.get("사용", True) and p.get("코킹_조각둘레"))


def _step_joints(sb, hs):
    """계단 모양 띠의 이웃끼리 맞닿은 자리에서 겉으로 드러나는 세로 길이들(mm) 또는 None(띠의 위아래 자리를 모르거나 이웃이 세로로 겹치지 않음).
    sb['ys'] 는 띠마다 그림의 (위 끝, 아래 끝)을 mm 로 적은 것(schedule2._stepped_bands). 한쪽 끝이 같으면 높이 차이, 둘 다 다르면(어긋난 띠) 두 차이의 합."""
    ys = sb.get("ys")
    if not isinstance(ys, (list, tuple)) or len(ys) != len(hs):
        return None
    r10 = lambda v: int(round(v / 10.0)) * 10
    try:
        ys = [(float(a), float(b)) for a, b in ys]
    except (TypeError, ValueError):
        return None
    for (lo, hi), h in zip(ys, hs):
        if abs((hi - lo) - h) > max(10, h * 0.003):         # 적힌 높이와 그려진 높이가 다르면 자리를 믿지 않는다
            return None
    out = []
    for (a0, a1), (b0, b1), ha, hb in zip(ys, ys[1:], hs, hs[1:]):
        if min(a1, b1) - max(a0, b0) <= 0:
            return None
        d0, d1 = r10(abs(a0 - b0)), r10(abs(a1 - b1))
        out.append(abs(ha - hb) if not d0 or not d1 else d0 + d1)
    return out


def _column_spans(it, fr, pcs):
    """'기둥' 글 구간(colgap)의 조각마다 (그림 줄, 왼, 오른, 폭) — X표 구간의 piece_spans 와 같은 것. 조각 폭이 다르면 None."""
    from . import glass_review as G
    groups, problems = G._dim_groups(it.region_sheet, it.region)
    if not groups or problems:
        return None
    leaves = [(a, b, v, g) for g in groups for a, b, v in g["leaves"]]
    used = {(e[7], round(e[0]), round(e[2])) for e in fr.get("excluded") or ()}
    if not used or not used <= {(g["band"], round(a), round(b)) for a, b, v, g in leaves}:      # 뺀 구간이 치수 구간과 같지 않으면 자리를 모른다
        return None
    return G._piece_spans(sorted({g["band"] for g in groups}), leaves, used, [a for a, _ in pcs])


def piece_caulk(it, tol=20, col_spans=False):
    """조각 규격 창의 창호주위코킹 둘레 → None(조각 규격 창이 아님) 또는 {"per": m/개 또는 None, "say": 글, "kind": '조각'|'계단'|'그대로'}.
    per 가 None 이면 앞 값(총폭×높이 둘레)을 그대로 쓰고 say 를 표시로 남긴다."""
    p = getattr(it, "pieces", None)
    if not isinstance(p, dict) or not p.get("pieces"):
        return None
    pcs = [(int(a), int(b)) for a, b in p["pieces"]]
    bp = getattr(it, "b68_pieces", None) or {}
    if bp.get("joined") and bp.get("pieces") and [(int(a), int(b)) for a, b in bp["pieces"]] == pcs:      # v70: 본체에 붙은 계단 모양 → 겉 둘레 하나
        w, h = sum(a for a, _ in pcs), max(b for _, b in pcs)
        per, how = 2 * (w + h), f"2×({w:,}+{h:,})"
        e = bp.get("edges")                  # 칸 차례대로 (위, 아래) 빠진 높이: 2×폭 + 첫·끝 높이 + 이웃 높이 차
        if e:
            tall = h + min(sum(q) for q in e)               # 그림 전체 높이(가장 높은 조각도 위나 아래가 빠져 있을 수 있음). 조각 목록은 높이별로 묶여 있어 칸 차례가 아니다
            got = 2 * w + 2 * tall - sum(e[0]) - sum(e[-1]) + sum(abs(a[0] - c[0]) + abs(a[1] - c[1]) for a, c in zip(e, e[1:]))
            if got != per:
                per, how = got, f"오목한 자리의 옆 변까지({how} 보다 {got - per:,} 김)"
        return {"per": per / 1000, "kind": "계단",
                "say": f"붙어 있는 조각의 겉 둘레 하나: {how} → {per / 1000:,.2f}m/개, 그림 확인"}
    if "frame_checks" in p:
        return {"per": None, "kind": "그대로", "say": "창틀 단차를 면적에 반영함. 창호주위코킹·충전은 폭×높이 둘레 그대로, 접합부 확인"}
    f = lambda v: f"{int(round(v)):,}"
    if p.get("frameless"):
        fr = getattr(it, "frameless", None) or {}
        sp = fr.get("piece_spans")
        if sp is None and col_spans and fr.get("kind") == "기둥글":
            try:                                     # v67 x_d: '기둥' 글로 뺀 구간은 조각 자리를 적어 두지 않는다 → 같은 치수 구간에서 다시 셈. 못 하면 앞 값
                sp = _column_spans(it, fr, pcs)
            except Exception:
                sp = None
        if not sp or [int(s[3]) for s in sp] != [a for a, _ in pcs] or len({b for _, b in pcs}) != 1:
            return {"per": None, "kind": "그대로", "say": "조각이 그림의 어느 자리인지 몰라 창호주위코킹·충전은 제외 전 총폭 기준 그대로(과다 가능), 실제 접합부 확인"}
        rows = fr.get("rows") or {}
        exc, gapx = list(fr.get("excluded") or ()), list(fr.get("gapx") or ())
        keep = lambda why: {"per": None, "kind": "그대로", "say": why + " — 창호주위코킹·충전은 제외 전 총폭 기준 그대로(과다 가능), 실제 접합부 확인"}

        def row_of(band):
            """그림 줄의 (위, 아래) 또는 None(모름)."""
            try:
                t, b = rows.get(band)
                return (float(t), float(b)) if float(t) < float(b) else None      # 위아래가 뒤집힌 자료는 모르는 것으로
            except (TypeError, ValueError):
                return None
        if any(row_of(s[0]) is None for s in sp):          # 그림 줄의 위아래를 모르면 X표가 어느 줄 것인지도 모른다
            return keep("조각이 든 그림 줄의 자리를 몰라")
        if any(not s[2] > s[1] for s in sp):               # 조각의 왼쪽·오른쪽 끝이 뒤집힘
            return keep("조각의 자리(왼쪽·오른쪽 끝)가 맞지 않아")
        exc = [tuple(e[:0]) + (min(e[0], e[2]), e[1], max(e[0], e[2])) + tuple(e[3:]) for e in exc]      # 끝을 뒤집어 적은 구간·X표도 같은 것으로 본다
        gapx = [(min(g[0], g[2]), min(g[1], g[3]), max(g[0], g[2]), max(g[1], g[3])) for g in gapx]
        # 줄 순서는 조각이 남은 줄만이 아니라 통째로 빠진 줄까지 넣어 본다(가운데 줄이 모두 벽이면 위아래 줄은 이웃이 아니다)
        order = sorted(set(rows) | {s[0] for s in sp} | {e[7] for e in exc})

        def in_row(band, box):
            rb = row_of(band)
            return rb is not None and not (box[3] <= rb[0] + tol or box[1] >= rb[1] - tol)

        def blocked(band, x, right):
            """그 그림 줄에서 x 의 오른쪽(right) 또는 왼쪽에 뺀 구간이나 치수 밖 X표가 있는가(있으면 그 끝은 벽·기둥이다).
            끝이 조각에 조금 물려 그려져도 가운데가 그쪽에 있으면 그쪽 것이다."""
            side = (lambda x0, x1: (x0 + x1) / 2 > x and x1 > x + tol) if right else (lambda x0, x1: (x0 + x1) / 2 < x and x0 < x - tol)
            return any(e[7] == band and side(e[0], e[2]) for e in exc) or any(in_row(band, box) and side(box[0], box[2]) for box in gapx)

        def between(band, xa, xb):
            """같은 줄의 두 조각 사이(xa~xb)에 뺀 구간이나 X표가 있는가."""
            hit = lambda x0, x1: min(x1, xb + tol) - max(x0, xa - tol) > 0
            return any(e[7] == band and hit(e[0], e[2]) for e in exc) or any(in_row(band, box) and hit(box[0], box[2]) for box in gapx)

        def wall_row(ba, bb):
            """두 그림 줄 사이(위아래)에 어느 줄에도 들지 않는 X표가 있는가(X표뿐인 줄이 사이에 있으면 두 줄은 이웃이 아니다)."""
            ra, rb = row_of(ba), row_of(bb)
            lo, hi = min(ra[1], rb[1]), max(ra[0], rb[0])
            # 검토자 n1-8: X표가 줄에 tol 넘게 물려 그려져도 가운데가 두 줄 사이에 있고 절반 이상이 그 사이에 들면 벽 줄이다
            return any(lo - tol <= (g[1] + g[3]) / 2 <= hi + tol and (
                (not in_row(ba, g) and not in_row(bb, g)) or (hi > lo and min(g[3], hi) - max(g[1], lo) >= 0.5 * (g[3] - g[1]))) for g in gapx)
        groups, joined = [[sp[0]]], []
        for a, b in zip(sp, sp[1:]):
            wrap = a[0] != b[0]
            if wrap:
                if order.index(b[0]) < order.index(a[0]):          # 지나간 그림 줄이 다시 나옴: 조각 순서를 모른다
                    return keep("조각의 그림 줄 순서가 뒤섞여")
                if order.index(b[0]) == order.index(a[0]) + 1 and not blocked(a[0], a[2], True) and not blocked(b[0], b[1], False) and not wall_row(a[0], b[0]):
                    groups[-1].append(b)
                    joined.append(f"{f(a[3])}+{f(b[3])}")
                else:
                    groups.append([b])
            elif b[1] < a[2] - tol:                         # 같은 줄의 조각이 겹치거나 순서가 뒤집힘
                return keep("같은 줄의 조각 자리가 겹치거나 순서가 뒤집혀")
            elif between(a[0], a[2], b[1]):
                groups.append([b])
            elif b[1] - a[2] <= tol:                        # 치수 글 사이의 작은 틈: 벽 표시가 없으니 이어진 한 조각
                groups[-1].append(b)
            else:                                           # 벽 표시가 없는 빈 구간: 무엇인지 모른다
                return keep("같은 줄의 조각 사이에 벽·기둥 표시(X표)가 없는 빈 구간이 있어")
        h = pcs[0][1]
        ws = [sum(s[3] for s in g) for g in groups]
        per = sum(2 * (w + h) for w in ws) / 1000
        say = (f"{CAULK_SRC}: 창호주위코킹·충전은 벽·기둥(창틀 없는 구간)으로 끊긴 조각마다 둘레 — 조각 폭 {' / '.join(map(f, ws))}, 높이 {f(h)} → {per:,.2f}m/개"
               + (f" (그림을 두 줄로 나눠 그린 자리의 {', '.join(joined)} 은 이어진 한 조각으로 봄)" if joined else "")
               + (f". 총폭 기준이면 {2 * (it.width + it.height) / 1000:,.2f}m" if it.width and it.height else "") + ". 평면도에서 벽·기둥 자리 확인")
        return {"per": per, "kind": "조각", "say": say}
    sb = getattr(it, "stepped", None)
    if isinstance(sb, dict) and sb.get("stepped") and not sb.get("cut") and [(int(v), int(hh)) for v, hh, _ in sb.get("bands") or ()] == pcs \
            and it.width and abs(sum(a for a, _ in pcs) - it.width) <= 3:
        hs = [b for _, b in pcs]
        jn = _step_joints(sb, hs)
        if jn is None:                                      # 띠가 서로의 높이 안에 든 것을 그림 자리로 확인하지 못함
            return {"per": None, "kind": "그대로", "say": "계단 모양 띠의 위아래 자리를 그림에서 확인하지 못해 창호주위코킹·충전은 폭×높이 둘레 그대로, 확인"}
        per = (2 * sum(a for a, _ in pcs) + hs[0] + hs[-1] + sum(jn)) / 1000
        say = (f"{CAULK_SRC_STEP}: 창호주위코킹·충전은 붙어 있는 계단 모양 띠의 겉 둘레 하나 — 폭 합 {f(sum(a for a, _ in pcs))}, 띠 높이 {' / '.join(map(f, hs))} → {per:,.2f}m/개"
               + (f". 폭×높이 칸 기준이면 {2 * (it.width + it.height) / 1000:,.2f}m" if it.height else "") + ". 이웃 띠가 맞닿은 자리는 그림의 띠 위아래 끝으로 잼, 그림 확인")
        return {"per": per, "kind": "계단", "say": say}
    return {"per": None, "kind": "그대로", "say": "떨어진 조각 사이가 무엇인지(벽인지 다른 창호인지) 그림에 없어 창호주위코킹·충전은 폭×높이 둘레 그대로, 확인"}


# v67 (갈래 d) 조각 규격 창의 유리주위코킹. rules '자료추정'.'조각규격'.'유리코킹_조각마다' (끄면 v66 과 같이 빈칸)
#  창 전체 네모(폭×높이) 형판을 못 찾는 창틀 없는 구간을 뺀 창: 조각마다(그림 줄·왼쪽·오른쪽 끝을 아는 조각) 그 자리의 선으로 유리 칸을 찾아 더한다.
#  한 조각이라도 칸을 못 찾으면 부호 전체를 비워 둔다(일부만 읽고 전체처럼 내지 않는다).
PANE_PIECE = "자료 추정 기준(근거: 유리 칸마다 둘레×양면은 앞 기준 그대로, 조각마다 찾는 것은 그림 판독): 유리주위코킹은 창틀 없는 구간을 뺀 조각마다 유리 칸을 찾아 더함"


PANE_BAND = 150           # 유리 표시가 없는 칸을 굵은 틀로 보는 폭(mm). 이보다 넓은 표시 없는 칸이 있으면 그 부호는 비워 둔다
PANE_COVER = 0.8          # 유리로 센 칸이 조각 넓이의 이만큼을 덮지 못하면 일부만 읽은 것으로 보고 그 부호는 비워 둔다(그림으로 본 조각은 0.84~0.91)


def pane_piece_on(R):
    a = (R or {}).get("자료추정")
    p = a.get("조각규격") if isinstance(a, dict) else None
    return bool(isinstance(p, dict) and a.get("사용") and p.get("사용", True) and p.get("유리코킹_조각마다"))


def _tpl_at(sh, x0, y0, W, H, tol=15):
    """장 좌표의 네모(x0, y0, 폭, 높이) 안에 든 선으로 만든 형판(elevmatch.make_template 과 같은 꼴)."""
    import math
    parts = []
    for sx0, sy0, sx1, sy1 in sh.segments:
        if not (x0 - tol <= min(sx0, sx1) and max(sx0, sx1) <= x0 + W + tol and y0 - tol <= min(sy0, sy1) and max(sy0, sy1) <= y0 + H + tol):
            # 상자 밖으로 이어진 가로·세로 통선(옆 조각·옆 벽 구간까지 한 줄로 그은 가로바 등)은 상자 안의 몫만 잘라 넣는다. 빗금은 버린다
            if abs(sy0 - sy1) <= tol * 0.5 and y0 - tol <= min(sy0, sy1) and max(sy0, sy1) <= y0 + H + tol:
                a, b = max(min(sx0, sx1), x0), min(max(sx0, sx1), x0 + W)
                if b - a < min(W, H) * 0.04:
                    continue
                sx0, sx1 = a, b
            elif abs(sx0 - sx1) <= tol * 0.5 and x0 - tol <= min(sx0, sx1) and max(sx0, sx1) <= x0 + W + tol:
                a, b = max(min(sy0, sy1), y0), min(max(sy0, sy1), y0 + H)
                if b - a < min(W, H) * 0.04:
                    continue
                sy0, sy1 = a, b
            else:
                continue
        if math.hypot(sx1 - sx0, sy1 - sy0) < min(W, H) * 0.04:
            continue
        if abs(sy0 - sy1) <= tol * 0.5:
            parts.append(("h", (sy0 + sy1) / 2 - y0, min(sx0, sx1) - x0, max(sx0, sx1) - x0))
        elif abs(sx0 - sx1) <= tol * 0.5:
            parts.append(("v", (sx0 + sx1) / 2 - x0, min(sy0, sy1) - y0, max(sy0, sy1) - y0))
        else:
            parts.append(("d", sx0 - x0, sy0 - y0, sx1 - x0, sy1 - y0))
    uniq = {}
    for p in parts:
        uniq[tuple(round(v / tol) if isinstance(v, float) else v for v in p)] = p
    return W, H, list(uniq.values())


def piece_panes(it, min_w=150, tol=15):
    """창틀 없는 구간을 뺀 조각 규격 창의 조각마다 유리 칸 → (칸 둘레 합 m/개, 칸 수, [칸 상자(장 좌표)], [조각마다 (폭, 칸 수)]) 또는 None(조각 자리를 모르거나 못 찾은 조각이 있음)."""
    p, fr, sh = getattr(it, "pieces", None), getattr(it, "frameless", None) or {}, getattr(it, "region_sheet", None)
    sp, rows = fr.get("piece_spans"), fr.get("rows") or {}
    if not (isinstance(p, dict) and p.get("frameless") and p.get("pieces") and sp and sh is not None) or [int(s[3]) for s in sp] != [int(a) for a, _ in p["pieces"]]:
        return None
    if any(u[0] == v[0] and min(u[2], v[2]) - max(u[1], v[1]) > tol for k, u in enumerate(sp) for v in sp[k + 1:]):      # 같은 줄에서 겹친 조각: 같은 칸을 두 번 센다
        return None
    tot, n, boxes, per = 0.0, 0, [], []
    for (band, x0, x1, w), (_, ph) in zip(sp, p["pieces"]):
        if band not in rows or abs((x1 - x0) - w) > 3:
            return None
        try:
            t, b = rows[band]
            t, b = float(t), float(b)
        except (TypeError, ValueError):
            return None
        if b <= t or not ph or abs((b - t) - ph) > max(tol, 20):       # 그림 줄의 높이가 조각 높이와 다르면 일부만 본 것이다
            return None
        rects = []
        pp, k = pane_perimeter(it, tol, min_w, rects, _tpl_at(sh, x0, t, x1 - x0, b - t, tol))
        if not pp or not k:
            return None
        # 유리 표시(F·FIX·G기호)가 든 칸만 유리로 센다. 표시가 없는 칸은 좁은 띠(굵은 틀, PANE_BAND 이하)일 때만 틀로 보고, 넓으면 유리인지 몰라 부호 전체를 비운다
        own = [(x0 + a, t + c, x0 + e, t + d) for a, c, e, d in rects]
        ok = []
        for q in own:
            ts = [v for v in sh.texts if q[0] < v.cx < q[2] and q[1] < v.cy < q[3] and (v.text or "").strip()]
            if any(_NG_FIG.fullmatch(v.text.strip()) for v in ts):
                ok.append(q)
            elif ts or min(q[2] - q[0], q[3] - q[1]) > PANE_BAND + 2:       # 2: 그림 좌표의 끝자리
                return None
        if not ok or sum((q[2] - q[0]) * (q[3] - q[1]) for q in ok) < PANE_COVER * (x1 - x0) * (b - t):
            return None
        tot, n = tot + sum(2 * ((q[2] - q[0]) + (q[3] - q[1])) / 1000 for q in ok), n + len(ok)
        boxes += ok
        per.append((int(w), len(ok)))
    return tot, n, boxes, per


def caulk_words(items, detail):
    """조각 둘레로 낸 부호의 메모·조각 규격 확인 글에서 '코킹 길이는 W×H 기준' 을 실제 결과대로 바꾼다(글만). 반환: 바꾼 부호 수."""
    n = 0
    try:                                                    # 유리주위코킹을 실제로 낸 부호(부호별 칸에 값이 있음)
        paned = {d.get("부호") for d in detail or () if isinstance(d, dict) and d.get("유리주위코킹") is not None}
    except Exception:
        paned = set()
    for it in items:
        cp, p = getattr(it, "caulk_per", None), getattr(it, "pieces", None)
        if not cp or not isinstance(p, dict):
            continue
        try:                                                # 한 부호의 글이 이상해도 나머지 부호는 끝까지 바꾼다
            new = ("창호주위코킹·충전은 " + ("조각마다의 둘레" if cp["kind"] == "조각" else "계단 모양 겉 둘레") + f" {cp['per']:,.2f}m/개 로 냄(파생물량_부호별), "
                   + ("유리주위코킹은 그림의 유리 칸 기준" if getattr(it, "code", None) in paned else "유리주위코킹은 유리 칸을 못 읽어 빈칸(확인)"))
            from .pieces import glass_warn
            word = p.get("_glass_word") or glass_warn(p.get("glass_on"))
            if isinstance(word, str):
                p["_glass_word"] = word.replace("유리 면적·코킹 길이는 W×H 기준이라 실제와 다름, 확인", "유리 면적은 W×H 기준이라 실제와 다름, 확인. " + new).replace(CAULK_OLD, new)
            if isinstance(getattr(it, "notes", None), list):
                it.notes = [x.replace(CAULK_OLD, new) if isinstance(x, str) else x for x in it.notes]
        except Exception:
            continue
        n += 1
    return n


def _forget(it, name):
    """앞 실행이 부호에 적어 둔 값을 지운다(그 부호 자신에 적힌 것만. 없거나 못 지우면 그냥 둔다)."""
    try:
        d = getattr(it, "__dict__", None)
        if isinstance(d, dict):
            d.pop(name, None)
        elif hasattr(it, name):
            setattr(it, name, None)
    except Exception:
        pass


GRILLE_SAY = "유리 여부 미확인이라 유리주위코킹 {0:,.2f}m 를 넣지 않음(부호 종류가 그릴이고 유리 글·창 이름·유리 표시가 없음. 유리가 있으면 일람표에서 확인)"
_GR_LABEL = re.compile(r"유\s*리(?:\s*(?:[/·,]|및)\s*마\s*감)?|GLASS(?:\s*(?:[/&]|AND)\s*FINISH)?", re.I)
_GR_ROWNAME = re.compile(r"(?:창\s*호\s*)?(?:부\s*호|번\s*호|기\s*호)|(?:설\s*치\s*)?(?:위\s*치|장\s*소)|(?:창\s*틀\s*)?재\s*[질료]|창\s*틀|문\s*틀|형\s*태|규\s*격|크\s*기|치\s*수|마\s*감|비\s*고|수\s*량|(?:부\s*속\s*)?철\s*물"
                         r"|개\s*폐(?:\s*방\s*[식법])?|사\s*양|LOCATION|TYPE|FRAME|SIZE|MATERIAL|FINISH|HARDWARE|REMARKS?|Q'?TY", re.I)
_GR_NONE = re.compile(r"[-–—]|없\s*음|해당\s*없음|N\s*/\s*A", re.I)
_GR_CODE_ROW = re.compile(r"[A-Za-z]{1,4}\s?-\s?\d{1,3}[A-Za-z]?")                       # 묶음 칸에 통째로 적힌 다른 부호
_GR_CODE = re.compile(r"[A-Za-z]{1,4}\s?-\s?\d{1,3}[A-Za-z]?(?:-\d{1,2})?")               # 세로줄이 부호 칸인지 볼 때(하이픈 둘까지)


def glass_row_none(it, spec=None):
    """자기 칸의 유리 행이 '-'(또는 '없음')뿐인가 → 까닭 글 또는 None.
    일람표 왼쪽의 행 이름 열에서 이 부호의 그림 칸에 가장 가까운 '유리/마감' 행을 찾고, 그 높이에 이 칸의 가로 범위 안에 적힌 글이 모두 '-' 일 때만.
    그 행이 이 부호의 것인지는 같은 행 이름 묶음의 다른 행에 적힌 글이 이 부호의 사양 글에 들어 있는지로 확인한다(위아래 부호의 행을 가져오지 않는다)."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg or getattr(it, "layout", "") == "doorlist":
        return None
    a, c = min(rg[0], rg[2]), max(rg[0], rg[2])
    lo, hi = min(rg[1], rg[3]), max(rg[1], rg[3])
    H = hi - lo
    txt = [(t, (t.text or "").strip()) for t in sh.texts if (t.text or "").strip() and not getattr(t, "angle", 0)]
    left = [(t, s) for t, s in txt if t.cx < a and (t.cy > hi or t.cy < lo) and min(abs(t.cy - hi), abs(t.cy - lo)) <= H]
    # 검토자 n1-1: 부호가 적힌 세로줄은 이웃 부호의 칸이지 행 이름 열이 아니다(그 칸의 값 '유리' 를 행 이름으로 읽지 않는다)
    in_col = lambda t, lab: abs(t.cx - lab.cx) <= 5 or abs(getattr(t, "x0", t.cx) - getattr(lab, "x0", lab.cx)) <= 5
    # 재질·비고 같은 다른 행 이름이 같은 세로줄(그림 칸의 같은 쪽)에 둘 이상 함께 있으면 진짜 행 이름 열이다
    rowcol = lambda t: sum(1 for u, v in left if (u.cy > hi) == (t.cy > hi) and in_col(u, t) and _GR_ROWNAME.fullmatch(v)) >= 2
    # 부호가 적힌 세로줄은 위아래를 가리지 않고 거른다. 다만 행 이름이 확실한 세로줄은 그림 칸 건너편(다른 표)의 부호로는 거르지 않는다
    coded = lambda t: any(_GR_CODE.fullmatch(v) and in_col(u, t) and ((u.cy > hi) == (t.cy > hi) or not rowcol(t)) for u, v in left)
    labs = [(t, s) for t, s in left if _GR_LABEL.fullmatch(s) and not coded(t)]
    # 표가 좌우로 여럿이면 이 칸에 가장 가까운(오른쪽 끝) 것을 쓴다
    real = [(t, s) for t, s in labs if rowcol(t)]
    if real:
        near_col = max(real, key=lambda p: p[0].cx)[0]
        if any(t.cx > near_col.cx and not in_col(t, near_col) for t, _ in labs):
            return None                            # 이 칸에 더 가까운 후보 열이 있는데 행 이름 열인지 확실하지 않다(멀리 있는 다른 표의 행을 읽지 않는다)
        labs = [(t, s) for t, s in labs if in_col(t, near_col)]
    if not labs or any(not in_col(t, labs[0][0]) for t, _ in labs):
        return None                                # 검토자 p4-3: '유리' 행 이름이 다른 세로줄 둘 이상에 있으면 어느 것이 이 표의 행 이름 열인지 모른다
    if any(t.cy > hi for t, _ in labs) and any(t.cy < lo for t, _ in labs):
        return None                                # 그림 칸의 위와 아래 양쪽에 유리 행이 있으면 어느 단의 것이 이 부호 것인지 모른다
    lab, name = min(labs, key=lambda p: min(abs(p[0].cy - hi), abs(p[0].cy - lo)))
    near = sorted([(t, s) for t, s in labs if abs(t.cx - lab.cx) <= 5], key=lambda p: min(abs(p[0].cy - hi), abs(p[0].cy - lo)))
    if len(near) > 1 and abs(min(abs(near[1][0].cy - hi), abs(near[1][0].cy - lo)) - min(abs(lab.cy - hi), abs(lab.cy - lo))) < 1:
        return None                                # 위와 아래에 같은 거리로 유리 행이 있으면 어느 것이 이 부호 것인지 모른다
    col = sorted([t for t, s in left if in_col(t, lab)], key=lambda t: t.cy)      # 같은 행 이름 열
    same = [t for t in col if (t.cy > hi) == (lab.cy > hi)]                                                          # 그림 칸의 같은 쪽(위 또는 아래) 묶음
    ys = sorted(t.cy for t in same)
    gaps = [y2 - y1 for y1, y2 in zip(ys, ys[1:]) if y2 - y1 > 1]
    if len(same) < 3 or not gaps:
        return None

    def cell(y):
        """그 행의 높이 범위(위아래 이웃 행 이름과의 가운데까지)에 이 칸의 가로 범위 안에 적힌 글. 두 줄로 쓴 행 이름 때문에 범위가 좁아지지 않게 행마다 따로 잰다."""
        up, dn = [v - y for v in ys if v - y > 1], [y - v for v in ys if y - v > 1]
        du, dd = (min(up) if up else None), (min(dn) if dn else None)
        du, dd = min(du or dd * 1.5, (dd or du) * 1.5), min(dd or du * 1.5, (du or dd) * 1.5)
        return [s for t, s in txt if a <= t.cx <= c and y - dd / 2 < t.cy < y + du / 2]
    mine = cell(lab.cy)
    if not mine or not all(_GR_NONE.fullmatch(s) for s in mine):
        return None
    for t in same:                                 # 같은 묶음의 칸에 다른 부호가 통째로 적혀 있으면 남의 묶음이다
        for s in cell(t.cy):
            if _GR_CODE.fullmatch(s) and _ckey(s) != _ckey(getattr(it, "code", "")):
                return None
    flat = lambda s: re.sub(r"\s+", "", s)
    whole = flat(" ".join(x for x in (spec if spec is not None else spec_of(it), getattr(it, "name", None), getattr(it, "location", None)) if isinstance(x, str) and x))
    skip = re.compile(r"위\s*치|부\s*호|형\s*태|수\s*량|비\s*고|LOCATION|TYPE|QTY", re.I)      # 사양이 아닌 행(위치·부호·형태·수량)은 견주지 않는다
    others = [s for t in same if abs(t.cy - lab.cy) > 1 and not skip.search(t.text or "") for s in cell(t.cy) if not _GR_NONE.fullmatch(s) and len(flat(s)) >= 4]
    if not others or not all(flat(s) in whole for s in others):
        return None                                # 같은 묶음의 다른 행 글이 이 부호의 사양 글이 아니다: 남의 행일 수 있다
    return f"자기 칸의 '{name}' 행이 '{mine[0]}' 뿐(도면에 유리가 없다고 적힘, 같은 묶음의 행 글 '{others[0][:20]}' 은 이 부호의 사양)"


def grille_code(it):
    """부호 종류 글자가 그릴인가(G 로 끝남: AG·SG 등). 문 번호 목록의 문은 아니다."""
    t = str(getattr(it, "type", "") or "").strip().upper()
    return bool(t) and t.endswith("G") and getattr(it, "layout", "") != "doorlist"


def caulk_kind(it):
    """창호주위코킹을 나눠 적는 갈래(부호 종류 글자와 일람표 양식으로만 가른다)."""
    t = str(getattr(it, "type", "") or "").strip().upper()
    if getattr(it, "layout", "") == "doorlist":
        return "문 번호 목록의 문(문일람표)"
    if t in ("AG", "AL", "FST", "FSS", "FSH", "SST", "ST", "SH") or t.endswith("G"):
        return "그릴·셔터 등"
    if t.endswith("W"):
        return "창·커튼월"
    if t in ("FSD", "SD", "FD") or (t.startswith("F") and t.endswith("D")):
        return "철문·방화문"
    if t.endswith("D"):
        return "유리문(스텐·알루미늄 문)"
    return "그 밖"


def compute(items, final_qty, rules=None, hw_set=None):
    """반환: (요약 rows, 부호별 상세 rows)
    hw_set: 하드웨어 SET 양식에서 철물을 읽은 결과(floor_metal.hardware_set_read). 그 표에 나온 문 부호의 철물은
    금속물량 '철물' 줄에서 세므로, 여기(창호일람표 글)서는 합계에 넣지 않는다(같은 문의 철물을 두 번 세지 않게, 철물 2차)."""
    R = rules or load_rules()
    pane_fix(R)
    _ar = R.get("자료추정")
    _gr = _ar.get("유리행") if isinstance(_ar, dict) else None
    row_on = bool(isinstance(_gr, dict) and _ar.get("사용") and _gr.get("사용"))      # v64. 묶음이 아니면 꺼진 것(glass_row.on 과 같은 조건)
    global KS_TITLE
    KS_TITLE = v67_switch(R, "시험규격글")
    sg_on = v67_switch(R, "단면겹수")             # v67: 단면도로 정한 띠별 겹수(꺼져 있으면 붙어 있는 띠도 쓰지 않는다)
    ck_on = v67_switch(R, "코킹겹수")              # v67: 유리주위코킹을 유리 겹수만큼
    covered = {_ckey(c) for c in ((hw_set or {}).get("covered") or ())}
    pc_on, pane_on = caulk_piece_on(R), pane_piece_on(R)
    col_on = bool(pc_on and R["자료추정"]["조각규격"].get("코킹_기둥글조각"))
    grille_on = bool(row_on and _gr.get("유리근거없음_제외"))
    vent_on = v67_switch(R, "환기설비칸제외")
    sliver_on = v67_switch(R, "외줄좁은칸")
    slats_on = v67_switch(R, "가로살칸제외")
    summ = defaultdict(float)
    detail = []
    for it in items:
        q = final_qty.get(it.code, (it.qty,))[0] if final_qty else it.qty
        pc_a = piece_glass_area(it)          # v56: 조각 규격 창의 조각 합 면적(㎡/개), 꺼져 있거나 조각 규격이 없으면 None
        if not q or not it.width or (not it.height and pc_a is None):
            continue
        W, H = it.width, it.height
        per = 2 * ((getattr(it, "caulk_w", None) or W) + H) / 1000 if H else None
        cp = None
        _forget(it, "caulk_per")
        raw_ = {}
        try:
            it.check_raw = raw_
        except AttributeError:
            pass
        if pc_on and getattr(it, "pieces", None):          # v67: 조각 규격 창의 창호주위코킹 둘레. 오류가 나면 이 부호만 앞 값
            try:
                cp = piece_caulk(it, col_spans=col_on)
            except Exception as ex:
                cp = {"per": None, "kind": "그대로", "say": f"조각 둘레 계산 오류({type(ex).__name__}) — 창호주위코킹·충전은 폭×높이 둘레 그대로"}
            if cp and cp["per"] and per is not None:       # 높이 칸이 비어 앞 버전이 길이를 못 내던 부호는 새로 내지 않는다
                try:
                    it.caulk_per = cp
                    per = cp["per"]
                except AttributeError:                      # 적어 둘 수 없는 객체면 앞 값 그대로
                    cp = None
        spec = spec_of(it)
        row = {"부호": it.code, "W": W, "H": H, "수량": q, "둘레(m/개)": round(per, 3) if per is not None else None}
        for key in ("창호주위코킹", "창호주위충전"):
            r = R[key]
            if it.type not in r.get("제외종류", []) and per is not None:
                v = per * r.get("면수", 1) * q
                summ[f"{key} (m)"] += v
                row[key] = round(v, 2)
                raw_[key] = v                    # v67(갈래 d): 반올림 전 값(selfcheck 가 합계와 견줄 때만 쓴다. 부호에 적어 둔다)
                if key == "창호주위코킹":
                    row["_코킹갈래"] = caulk_kind(it)
        if cp is not None and per is not None:
            row["조각 유리 확인"] = cp["say"]
        elif per is None:
            row["조각 유리 확인"] = "높이가 비어 코킹·충전 길이를 내지 못함(유리는 조각 합 면적으로 냄), 확인"
        elif (getattr(it, "pieces", None) or {}).get("frameless"):
            # v59 (나): 창틀 없는 구간(X표)을 뺀 조각 — 창호주위코킹·충전 둘레는 바꾸지 않고 표시만
            row["조각 유리 확인"] = FRAMELESS_CAULK
        ev = getattr(it, "glass_review", None)
        g = _glass_name(it, spec)
        layers = glass_layers(it)
        tw = getattr(it, "glass_twin", None)         # v66: 이름이 있는 창의 겹수를 자기 칸 글로 다시 정한 것(twin.py). 유리 행을 새로 읽은 부호에는 붙지 않는다
        ck = tw["old"] if tw and tw["layers"] > tw["old"] and not ck_on else layers      # 유리주위코킹에 곱하는 겹수: 두 겹으로 올린 창의 안쪽 유리는 칸 나눔을 몰라 읽은 한 겹만(twin.CAULK). v67 코킹겹수: 유리 겹수만큼
        gr = getattr(it, "glass_row", None) if row_on else None
        ng = (None, "")
        if row_on and it.type not in R["유리"].get("제외종류", []):
            if gr:
                if gr["state"] == "채움":
                    layers = ck = gr["layers"]       # 유리와 유리주위코킹을 같은 겹수로
                row["유리 행 판정"] = gr["state"]
                twin = [x for x in gr["flags"] if x.startswith("자료 추정 기준(")] if gr["state"] == "채움" and layers > 1 else []       # 기준 표시는 맨 앞에
                from .glass_row import alt_say, flag_say, qty_say
                more, fl = [], []
                try:
                    more = alt_say(it, q, layers) + ([qty_say(it, q)] if gr["state"] == "채움" else [])
                    fl = [x for x in flag_say(gr) if x not in twin]
                except Exception as ex:      # 확인 글만 빠지고 수량은 그대로. 확인사항에 한 줄 남긴다(notices.apply)
                    row["_유리행 글 오류"] = f"{it.code} 확인 글({type(ex).__name__})"
                row["유리 행 확인"] = "; ".join(x for x in twin + ([INNER_PANES] if twin else []) + [gr["why"]] + more + fl if x)
            if ev is None and not (gr and (gr["text"] or gr.get("fail"))):       # 자기 칸에서 유리 글을 읽은 부호는 '유리 글이 없음' 이 아니다. 읽다가 오류가 난 부호도 없다고 할 수 없다
                ng = not_glass(it, spec)
                if ng[0] == "미확인" and grille_on:       # v67: 자기 칸의 유리 행이 '-' 뿐이면 도면이 유리가 없다고 적은 것이다
                    try:
                        dash = glass_row_none(it, spec)
                    except Exception:
                        dash = None
                    if dash:
                        ng = ("뺌", dash)
            if ng[0] == "뺌":
                if g:
                    row["유리 뺀 이름"], row["유리 뺀 면적"] = g, round((pc_a if pc_a is not None else W * H / 1e6 if H else 0) * q * layers, 2)
                g = None
        if layers > 1:
            row["유리겹"] = layers
        bl = band_layers(it) if pc_a is None and H and sg_on else None      # v67: 띠마다 겹수가 다른 창(단면도로 확정, section_glass)
        if bl:
            row["유리겹"] = "띠별 " + "/".join(str(n) for _, n in bl) + "(아래→위)"
        # v60 (다)15: 창틀 없는 구간을 뺀 부호는 유리가 조각 합이거나 빈칸이다(glass_review.prepare 가 돌지 않은 설정에서도).
        # X표 충돌 구간을 포함한 부호는 유리 범위 검산을 거치지 않았으면 빈칸
        block = None
        if g and (getattr(it, "pieces", None) or {}).get("frameless") and pc_a is None:
            block = FRAMELESS_GLASS_BLOCK
        elif g and pc_a is None and getattr(it, "shape_hold", None):
            block = it.shape_hold
        elif g and (getattr(it, "frameless", None) or {}).get("conflict") and (ev is None or getattr(ev, "extent", None) is None):
            block = CLASH_GLASS_BLOCK
        if g and getattr(it, "piece_hold", None):      # v68 n14: 조각이 지금 폭과 안 맞는 창은 유리도 비움
            block = f"조각 폭이 지금 크기와 맞지 않아({it.piece_hold}) 유리 면적 미산출, 확인"
        if block:
            row["조각 유리 확인"] = "; ".join(x for x in (row.get("조각 유리 확인"), block) if x)
            g = None
        vc, vboxes = [], []                      # v67 x_d: 환기 장치 자리(X표 칸 + 환기 글 지시선). 오류가 나면 이 부호만 빼지 않는다
        if vent_on and H and pc_a is None and ev is None and it.type not in R["유리"].get("제외종류", []) and not band_layers(it):      # 띠별 겹수 창은 띠 계산 그대로
            try:
                vc = vent_cells(it, R["유리주위코킹"].get("최소유리폭", 150), boxes=vboxes)
                va = sum(a_ * b_ for a_, b_, _ in vc) / 1e6
                if not 0 <= va < 0.5 * W * H / 1e6 or g and va >= W * H / 1e6 * layers:      # 창의 절반 이상이면 그림을 잘못 읽은 것. 빼는 넓이는 늘 유리 면적보다 작다
                    vc, vboxes = [], []
            except Exception as ex:
                vc, vboxes, row["_유리행 글 오류"] = [], [], f"{it.code} 환기 장치 칸({type(ex).__name__})"
        if it.type not in R["유리"].get("제외종류", []) and g:
            # v56: 조각 규격이 확정된 창은 조각 합 면적(산출기준 3절 '면적은 조각 면적의 합', 사용자 확정 2026-12-09), 아니면 W×H
            a = (pc_a if pc_a is not None else W * H / 1e6) * q * layers
            if bl:
                a = W * sum(h * n for h, n in bl) / 1e6 * q
            if vc:                               # 그려진 겉 창의 그 칸만 한 겹(안쪽 창에도 같은 칸이 있는지는 도면에 없다)
                a -= va * q
                row["_환기칸"] = va
            if ev is None and not bl and layers == 1:      # v70: 가로틀 없는 6m 넘는 칸(패널). 오류가 나면 이 부호만 빼지 않는다
                try:
                    pn = panel70.cut(it, R, vboxes)
                    if pn and pn[0] * q < a:
                        if pn[1] not in it.notes:
                            it.notes.append(pn[1])
                        row["조각 유리 확인"] = "; ".join(x for x in (row.get("조각 유리 확인"), pn[1]) if x)
                        a -= pn[0] * q                  # 글을 다 적은 뒤에 뺀다
                except Exception as ex:
                    row["_유리행 글 오류"] = f"{it.code} 패널 칸({type(ex).__name__})"
            summ[f"유리 {g} (m2)"] += a
            row["유리"] = f"{g} {a:.2f}m2"
            raw_["유리"] = a
            if row.get("유리 행 판정") == "채움":
                row["_유리raw"] = a              # 알림 글의 합계를 물량 합계와 같게(부호마다 반올림해 더하지 않는다)
        rects = []
        gone, kept_x = [], []
        pp, n = pane_perimeter(it, min_w=R["유리주위코킹"].get("최소유리폭", 150), rects=rects, dropped=gone, drop_x=True, kept_x=kept_x) if H else (None, 0)
        if not pp and H and getattr(it, "halves", None):      # v70: MATCH LINE 으로 나눠 그린 창은 두 그림의 칸 둘레 합
            from .halves70 import perimeter
            kept_x.clear()
            gone.clear()                         # 버린 판독이 뺀 칸은 적지 않는다
            pp, n = perimeter(it, R["유리주위코킹"].get("최소유리폭", 150), kept_x)
        if pp and kept_x:
            say = f"X표 칸 {len(kept_x)}곳에 고정창·유리 표시도 있어 유리 칸으로 유지, 그림 확인"
            row["조각 유리 확인"] = "; ".join(x for x in (row.get("조각 유리 확인"), say) if x)
        if gone:
            row["_뺀유리칸"] = gone
        _forget(it, "caulk_rects")
        if pp and sliver_on and ev is None and not getattr(it, "pieces", None) and not band_layers(it) and not (tw and tw.get("inner")):
            try:                                 # v67 x_d: 외줄이 만든 좁은 칸. 오류가 나면 이 부호만 앞 값
                got = sliver_panes(it, R["유리주위코킹"].get("최소유리폭", 150), keep=vboxes)      # 환기 장치 칸은 아래에서 한 번만 뺀다
                if got:
                    say = (f"창틀을 두 줄로 그린 그림에서 짝 없는 외줄이 만든 폭 {SLIVER_MAX} 미만 칸은 유리 한 장이 아님: 옆 칸과 합침 {got[2]}곳, 마지막 창틀 밖 띠 뺌 {got[3]}곳 → "
                           f"유리 칸 {n} → {got[1]}, 유리주위코킹 {pp * R['유리주위코킹'].get('면수', 2) * q * ck:,.2f} → {got[0] * R['유리주위코킹'].get('면수', 2) * q * ck:,.2f}m. 유리 면적은 그대로, 그림 확인")
                    pp, n = got[0], got[1]
                    rects = got[4]
                    row["외줄 좁은 칸"] = say
            except Exception as ex:
                row["_유리행 글 오류"] = f"{it.code} 외줄 좁은 칸({type(ex).__name__})"
        if pp and pane_on and pc_a is not None and (getattr(it, "pieces", None) or {}).get("frameless"):
            try:                                 # v67 x_n4: 면적에서 뺀 자리(벽·기둥·다른 부호 문)의 칸은 코킹에서도 뺀다. 오류가 나면 이 부호만 앞 값
                got = _cut_excluded(it, R["유리주위코킹"].get("최소유리폭", 150))
                if got:
                    say = (f"창호 면적에서 뺀 자리의 칸 {got[1]}개는 유리주위코킹에서도 뺌: "
                           f"{pp * R['유리주위코킹'].get('면수', 2) * q * ck:,.2f} → {(pp - got[0]) * R['유리주위코킹'].get('면수', 2) * q * ck:,.2f}m")
                    pp, n = pp - got[0], n - got[1]
                    row["조각 유리 확인"] = "; ".join(x for x in (row.get("조각 유리 확인"), say) if x)
            except Exception as ex:
                row["_유리행 글 오류"] = f"{it.code} 뺀 자리 유리 칸({type(ex).__name__})"
        if not pp and H and pane_on and row.get("유리") and (getattr(it, "pieces", None) or {}).get("frameless"):
            try:                                 # v67: 조각마다. 오류가 나거나 못 찾은 조각이 있으면 앞과 같이 빈칸
                got = piece_panes(it, R["유리주위코킹"].get("최소유리폭", 150))
            except Exception:
                got = None
            if got:
                pp, n = got[0], got[1]
                it.caulk_rects = got[2]
                row["조각 유리 확인"] = "; ".join(x for x in (row.get("조각 유리 확인"), PANE_PIECE + "(조각 폭·칸 수 " + ", ".join(f"{a:,}·{k}" for a, k in got[3]) + "). 그림과 칸 수 확인") if x)
        if ng[0] == "뺌":
            if pp or "유리 뺀 이름" in row or gr:        # 사람이 보는 까닭은 하나: 유리 행을 못 읽었다는 말 대신 뺀 까닭
                row["유리 행 판정"], row["유리 행 확인"] = "뺌", ng[1]
            if pp:
                row["유리주위코킹 뺀 길이"] = round(pp * R["유리주위코킹"].get("면수", 2) * q * layers, 2)
            if row.get("유리 행 판정"):
                row["유리 행 확인"] += " — 유리와 유리주위코킹에서 뺌" if row.get("유리 뺀 면적") or row.get("유리주위코킹 뺀 길이") else " — 원래 빈칸이라 뺄 값 없음"
            pp = None
        elif ng[0] and (g or pp):
            say = ng[1]
            if ng[0] == "혼합":
                try:
                    low = _mixed_band(it)
                except Exception as ex:      # 참고 글만 빠진다
                    low, row["_유리행 글 오류"] = None, f"{it.code} 아래 띠 참고 글({type(ex).__name__})"
                if low:
                    say += f"(참고: 아래 띠 높이 {round(low[0]):,}, {low[1]:.2f}㎡/개, {low[1] * q:.2f}㎡)"
            row.setdefault("유리 행 판정", "확인")
            old = row.get("유리 행 확인") or ""
            row["유리 행 확인"] = old if ng[1] in old else "; ".join(x for x in (old, say) if x)
        if pp and grille_on and ng[0] == "미확인" and grille_code(it):
            # v67: 유리 글·창 이름·유리 표시가 하나도 없는 그릴 종류 부호의 닫힌 칸은 유리 칸으로 넣지 않는다(유리 면적은 표시와 함께 그대로)
            row["유리주위코킹 뺀 길이"] = round(pp * R["유리주위코킹"].get("면수", 2) * q * ck, 2)
            row["유리 행 확인"] = "; ".join(x for x in (row.get("유리 행 확인"), GRILLE_SAY.format(row["유리주위코킹 뺀 길이"])) if x)
            pp = None
        if pp and it.type not in R["유리"].get("제외종류", []):
            v = pp * R["유리주위코킹"].get("면수", 2) * q * ck
            if bl and ck_on:
                pass                                # 띠별 겹수인 창은 아래 띠별 계산만
            elif ck_on and tw and tw.get("inner") and tw.get("layers") == 2 and ck == 2 and pc_a is None:
                try:
                    ip = inner_tall_perimeter(it, tw["inner"], R["유리주위코킹"].get("최소유리폭", 150))
                except Exception:
                    ip = None                      # 못 재면 바깥 나눔으로 두 번(앞 값)
                if ip is not None:
                    row["_안쪽코킹"] = (ip * R["유리주위코킹"].get("면수", 2) * q, v)      # (안쪽 겹만의 길이, 바깥 나눔으로 두 번 잰 값)
                    v = (pp + ip) * R["유리주위코킹"].get("면수", 2) * q
            if bl and (ck_on or ck > 1):            # 코킹겹수가 꺼져 있어도 앞 겹수가 두 겹이면 한 겹으로 확인된 띠는 한 번만(올리지는 않는다)
                try:
                    bp = band_perimeter(it, bl if ck_on else [(h_, min(n_, ck)) for h_, n_ in bl], R["유리주위코킹"].get("최소유리폭", 150))
                except Exception:
                    bp = None                      # 못 재면 앞 겹수대로 + 표시
                if bp is not None:
                    v = bp * R["유리주위코킹"].get("면수", 2) * q
                    row["_띠별코킹"] = True
                else:
                    row["조각 유리 확인"] = "; ".join(x for x in (row.get("조각 유리 확인"), BAND_CAULK) if x)
            if vc:                               # 환기 장치 칸의 둘레를 한 번 뺀다(아래 칸의 윗변은 그 칸 둘레에 이미 있다)
                vp = sum(2 * (a_ + b_) / 1000 for a_, b_, _ in vc) * R["유리주위코킹"].get("면수", 2) * q
                if 0 < vp < v:
                    v -= vp
                    n -= len(vc)
                    row["_환기코킹"] = vp
                    if "_안쪽코킹" in row:      # 견주는 값(바깥 나눔으로 두 번)도 같은 칸을 뺀 값으로
                        row["_안쪽코킹"] = (row["_안쪽코킹"][0], row["_안쪽코킹"][1] - vp)
            summ["유리주위코킹 (m)"] += v
            row["유리칸"] = n
            row["유리주위코킹"] = round(v, 2)
            row["_유리주위코킹raw"] = v           # v60 (다)17: 차감 한도는 반올림 전 값으로(tempered_glass)
        if PANE_FIX and pp:
            tall = [r for r in rects if abs(r[3] - r[1]) > TALL_PANE]
            if tall:
                say = f"가로틀 없이 {TALL_PANE:,} 넘는 칸 {len(tall)}곳도 유리 칸으로 셈 → 가로 이음 확인"
                row["조각 유리 확인"] = "; ".join(x for x in (row.get("조각 유리 확인"), say) if x)
        if row.get("_뺀유리칸"):
            out = [b for _, b in row.pop("_뺀유리칸")]
            out = out if "유리주위코킹" in row else []      # 코킹을 낸 줄에만 '뺌' 글
            say = [f"X표 칸 {len(out)}곳(" + ", ".join(sorted({f"{round(b[2] - b[0]):,}×{round(b[3] - b[1]):,}" for b in out})[:4]) + ")"] if out else []
            if say:
                row["조각 유리 확인"] = "; ".join(x for x in (row.get("조각 유리 확인"), "유리주위코킹의 유리 칸에서 뺌(창 1개당): " + ", ".join(say) + " → 그림 확인") if x)
        if "_환기칸" in row or "_환기코킹" in row:
            row["환기 장치 칸"] = (", ".join(f"폭 {a_:,}×높이 {b_:,} X표 칸(지시선 글 '{w[:30]}')" for a_, b_, w in vc)
                                 + f": 유리가 아닌 장치 자리라 겉 창 한 겹만 뺌 — 유리 {row.get('_환기칸', 0) * q:,.2f}㎡, 유리주위코킹 {row.get('_환기코킹', 0):,.2f}m. 안쪽 창에도 같은 칸이 있는지는 도면에 없어 빼지 않음(확인)")
        if slats_on and H and ng[0] != "뺌" and it.type not in R["유리"].get("제외종류", []):
            from . import slats
            slats.apply(it, row, summ, raw_, g, rects, vboxes, layers, R["유리주위코킹"].get("면수", 2) * q * ck, spec)
        if re.search(r"D|ST", it.type or ""):
            if hw_set and (_ckey(it.code) in covered or getattr(it, "layout", "") == "doorlist"):
                # 하드웨어 SET 표가 이 문의 철물을 적었다 → 창호일람표 글의 철물은 세지 않고 출처만 남긴다
                tmp = defaultdict(float)
                _hardware_row(it, spec, q, R["철물"], row, tmp)
                row["철물 출처"] = "하드웨어 SET 표(금속물량 '철물' 줄에서 셈)"
                row["철물 확인"] = ("이 문 철물은 하드웨어 일람표 SET 로 셈 — 창호일람표 글 철물은 합계 제외(두 번 세지 않음)"
                                  + (f". 창호일람표 글에서 읽힌 것: {row['철물']}" if row.get("철물") else ""))
                row.pop("철물", None)
            else:
                _hardware_row(it, spec, q, R["철물"], row, summ)
        # 표시용 문짝만 보완한다. 별도 철물표·부속 철물 합계는 원래 근거를 유지.
        if ev and ev.fixed:
            row.pop("문짝", None)
        elif ev and ev.split:
            row["문짝"] = ev.split["leaves"]
            if ev.split["leaves"] == 1 and "양개문에 '" in (row.get("철물 확인") or ""):
                # v58 (계획 7 G): 그림으로 한 짝임이 확인된 부호에 '양개문' 사유를 남기지 않는다(철물 수량·줄 이름은 그대로)
                row["철물 확인"] = row["철물 확인"].replace(
                    "양개문에 '", "폭 기준 문짝 2와 그림 판독(한 짝)이 다름 — '")
        detail.append(row)
    return dict(summ), detail


def _hw_fmt(d):
    """부호별 '철물' 칸 한 품목: 묶음 이름 + 개수 + 원문 단위 (+ 원문 낱말). 회귀검사가 '플로어힌지N' 을 읽는다."""
    s = f"{d['group']}{d['n']:g}{d['unit']}"
    if d["raw"].replace(" ", "") != d["group"]:
        s += f"(원문 {d['raw']})"
    return s


def _hardware_row(it, spec, q, RH, row, summ):
    """v32 1차(2026-11-28): 문 한 부호의 철물. 확정(개수가 적힌 품목)만 합계에 넣고, 나머지는 '철물 확인' 칸에 이유를 남긴다.
    - 부속 철물 행(it.hw_row)을 찾았으면 그 칸 글만 쓴다(윗칸 글이 섞인 사양 글은 쓰지 않는다). 빈 문자열 = 행은 있고 칸이 빔.
    - 행이 없으면 표형 일람표의 부속철물 칸(it.hardware), 그것도 없으면 사양 글.
    - 개수를 못 읽은 품목은 1로 치지 않는다. 단위(조/EA/개/개소)는 원문 그대로 줄을 나눈다.
    - 기본값(rules '문짝당기본', 현장맞춤)은 도면 표기가 아니므로 수량에 넣지 않고 참고 글로만 남긴다(산출기준 0절, 5-2).
    - 양개문(문짝 2)에 개수 1 로 적힌 품목은 원문 1 그대로 두되 '적용 단위 확인' 줄로 따로 모은다(문 전체당인지 짝당인지 도면에 없음)."""
    lv = leaves(it, RH.get("양개문폭", 1500), RH.get("문짝_그림우선"))
    row["문짝"] = lv
    lt = lv                                      # 글에 1 로 적힌 품목이 문 전체당인지 가리는 문짝 수
    if lv >= 2 and RH.get("문짝_그림우선") and it.type in ("FSD", "SD"):
        from .doorleaf import drawn_leaves
        if not drawn_leaves(it)[0]:              # 손잡이 선 때문에 따로 확인한 두 짝 문(handle_two_leaves, O현장 SD-3)은 문짝 수 칸과 보강철물에만 쓴다.
            lt = leaves(it, RH.get("양개문폭", 1500))      # 글에 적힌 철물은 앞 방식대로 적힌 대로(기준표 53번)
    hwr = getattr(it, "hw_row", None)
    st = getattr(it, "hw_row_status", None)
    chk = []
    if hwr is not None:
        src, kind = hwr, "부속 철물 행"
        if getattr(it, "hw_split_note", None):
            chk.append(it.hw_split_note)          # v35 HW_SPLIT: 세로 괘선 없는 칸을 열 정렬로 정했거나, 공용·경계 미확정
        if not hwr.strip():
            chk.append("부속 철물 칸 비어 있음")
    elif it.hardware:
        src, kind = it.hardware, "부속철물 칸"
    else:
        src, kind = spec, "사양 글"
        if st == "못찾음":
            chk.append("부속 철물 행에서 이 부호 칸을 못 찾아 사양 글 전체에서 읽음(윗칸 글이 섞일 수 있음)")
        else:
            chk.append("부속 철물 행 없음 — 사양 글 전체에서 읽음(이웃 칸 글이 섞일 수 있음)")
    P = parse_hardware(src, prefix=(kind != "사양 글"))
    ok, unit_chk = [], []
    for d in P["items"]:
        if d["n"] is None:
            chk.append(f"'{d['raw']}' 개수 표기 없음")
            continue
        if d.get("note"):
            chk.append(f"'{d['raw']} {d['note']}'")
        if lt >= 2 and d["n"] == 1:
            unit_chk.append(d)
        else:
            ok.append(d)
    def _merge(lst):
        m = {}
        for d in lst:
            k = (d["group"], d["raw"], d["unit"])
            if k in m:
                m[k] = dict(m[k], n=m[k]["n"] + d["n"])
            else:
                m[k] = dict(d)
        return list(m.values())
    ok, unit_chk = _merge(ok), _merge(unit_chk)
    # v44 3단계: 강화도어(확정 플로어힌지)·이름만 있는 철물 판단에 쓰는 원재료(엑셀 칸에는 쓰지 않는다)
    row["_hw_ok"], row["_hw_unit"] = ok, unit_chk
    row["_hw_nameonly"] = [d for d in P["items"] if d["n"] is None]
    row["_hw_kind"] = kind
    for d in ok:
        summ[f"{d['raw']} ({d['unit']})"] += d["n"] * q
    for d in unit_chk:
        summ[f"{d['raw']} ({d['unit']}) — 적용 단위 확인"] += d["n"] * q
        chk.append(f"양개문에 '{d['raw']} {d['n']:g}{d['unit']}' — 문 전체당인지 짝당인지 확인(원문 값 그대로)")
    if kind != "사양 글":
        for x in P["lumps"]:
            chk.append(f"묶음 표기 '{x}'(품목·개수 없음)")
        for x in P["unknown"]:
            chk.append(f"읽지 않은 글 '{x}'")
    if P["ref"]:
        chk.append("'하드웨어 리스트 참조' — 참조한 리스트를 도면에서 확인 필요")
    if kind == "부속 철물 행":
        # 그림 지시선 같은 다른 글에만 있는 품목(개수 없는 낱말)은 세지 않고 알린다(N현장 SD '도어록', E현장 '볼록손잡이')
        have = {d["group"] for d in P["items"]}
        extra = [d["raw"] for d in parse_hardware(spec)["items"] if d["n"] is None and d["group"] not in have]
        if extra:
            chk.append("사양·그림 글에만 있음(부속 철물 행에는 없음, 세지 않음): " + ", ".join(dict.fromkeys(extra)))
    if not P["items"] and not P["lumps"] and not P["ref"] and not (hwr is not None and not hwr.strip()):
        chk.append("도면 철물 표기 없음")
    if it.type in RH.get("기본적용종류", []):
        miss = {k: n * lv for k, n in RH.get("문짝당기본", {}).items() if k not in {d["group"] for d in ok + unit_chk}}
        if miss:
            chk.append("기본값 미적용(" + ", ".join(f"{k}{v:g}" for k, v in miss.items()) + ": A현장 문짝당기본, 도면 표기 아님 — 합계 제외)")
    if ok or unit_chk:
        row["철물"] = ", ".join([_hw_fmt(d) for d in ok] + [_hw_fmt(d) + "[적용 단위 확인]" for d in unit_chk])
    row["철물 출처"] = kind
    if chk:
        row["철물 확인"] = "; ".join(chk)


def match_estimate(summ, est):
    """파생 항목별로 견적서의 해당 품목들을 찾아 [(항목, 프로그램값, [(품목,규격,단위,수량)], 견적합)]
    유리는 1차 두께로, 못 찾으면 2차로 종류(삼중/복층/강화/접합) 글자로 짝짓는다."""
    glass_est = [e for e in est if e.unit.upper() in ("M2", "㎡") and "유리" in (e.section + e.name)
                 and not re.search(r"설치|끼우기|닦기|필름|장비|난간|유리문$", e.name)]
    gkeys = [k for k in summ if k.startswith("유리 ") and k.endswith("(m2)")]
    # 두께별로 묶어 한 줄로 비교 (같은 두께의 견적 품목이 여러 줄에 중복으로 붙지 않게)
    groups = {}
    for k in gkeys:
        th = re.match(r"유리\s+(\d+(?:\.\d+)?)T", k)
        groups.setdefault(th.group(1) if th else k, []).append(k)
    found, used = {}, set()
    for g, ks in groups.items():
        if re.match(r"^\d", g):
            lst = [e for e in glass_est if re.search(r"(?<!\d)%s(?:\.\d+)?\s*(?:T|t|mm|MM)|THK\s*%s|T\s*=\s*%s" % (g, g, g), e.name + " " + e.spec)]
            if lst:
                found[g] = lst
                used.update(id(e) for e in lst)
    def _th(e):
        m = re.search(r"(?<!\d)(\d{1,2})(?:\.\d+)?\s*(?:T|t|mm|MM)(?![A-Za-z])|THK\s*(\d{1,2})|T\s*=\s*(\d{1,2})", e.name + " " + e.spec)
        return float(next(x for x in m.groups() if x)) if m else None
    note = {}
    # 2차: 두께가 정확히 같은 견적이 없으면, 종류(복층/강화…)가 같고 두께가 ±4mm 안인 견적을 가까운 순서로 붙인다.
    #      (도면 26T 복층 ↔ 견적 THK24 복층 같은 개정 차이) 붙인 줄에는 '견적 두께 다름'을 적어 둔다.
    for g, ks in sorted(groups.items(), key=lambda kv: not re.match(r"^\d", kv[0])):
        if g in found:
            continue
        kinds = {x for k in ks for x in ("삼중", "복층", "강화", "접합", "로이") if x in k}
        lst = [e for e in glass_est if id(e) not in used and any(x in e.name + e.spec for x in kinds)]
        if re.match(r"^\d", g):
            gt = float(g)
            lst = sorted([e for e in lst if _th(e) is None or abs(_th(e) - gt) <= 4], key=lambda e: abs((_th(e) or gt) - gt))
            ths = sorted({_th(e) for e in lst if _th(e) is not None and _th(e) != gt})
            if ths:
                note[g] = "견적 두께 다름: " + ", ".join(f"THK{t:g}" for t in ths)
        if lst:
            found[g] = lst
            used.update(id(e) for e in lst)
    rows = []
    for k in summ:
        if k in gkeys:
            continue
        pat = EST_MATCH.get(k)
        if pat is None and hw_group(k) and "적용 단위 확인" not in k:
            pat = EST_MATCH.get(f"{hw_group(k)} (조)")      # v32: 철물 줄 이름은 도면 원문 낱말이라 묶음 이름으로 견적 품목을 찾는다(참고 비교)
        lst = [e for e in est if pat and re.search(pat, e.name) and e.qty is not None and "설치" not in e.name]
        rows.append((k, summ[k], [(e.name, e.spec, e.unit, e.qty) for e in lst],
                     sum(e.qty for e in lst if e.qty) if lst else None))
    for g, ks in groups.items():
        lst = found.get(g, [])
        name = (f"유리 {g}T 계 (m2)" if re.match(r"^\d", g) else ks[0]) + (f"  [{', '.join(k[3:-5] for k in ks)}]" if len(ks) > 1 else "")
        if g in note:
            name += f"  ({note[g]})"
        rows.append((name, sum(summ[k] for k in ks), [(e.name, e.spec, e.unit, e.qty) for e in lst],
                     sum(e.qty for e in lst if e.qty) if lst else None))
    # 어느 줄에도 붙지 못한 견적 유리는 따로 보여 준다 (조용히 사라지면 비교가 왜곡된다)
    left = [e for e in glass_est if id(e) not in used and e.qty]
    if left:
        rows.append(("유리 (견적에만 있음) (m2)", None, [(e.name, e.spec, e.unit, e.qty) for e in left], sum(e.qty for e in left)))
    return rows
