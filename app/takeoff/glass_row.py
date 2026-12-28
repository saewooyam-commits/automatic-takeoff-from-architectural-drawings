"""유리 행 읽기 (v64, 2026-12-24): 창·커튼월인데 유리 이름을 못 읽은 부호만, 일람표의 자기 칸에서 유리 글을 다시 읽는다.

세 가지를 따로 판단한다(하나를 읽었다고 나머지를 확정하지 않는다).
  종류: 자기 칸의 유리 글을 빠짐없이 모아 이름을 짓는다(name_of). 못 담은 유리 글이 남거나 두께와 구성이 안 맞으면 비운다.
  범위: 폭×높이가 정말 유리 범위인지 그림의 선으로 본다(extent). 아니면 보류(면적 빈칸 + 참고 틀 면적).
  겹수: 같은 칸에 '이중창' 이 적혀 있거나 외부/내부 두 줄이면 2(derived.glass_layers 와 같은 규칙).

이미 유리 이름이 있는 부호, 문, glass_review 가 판정한 부호(v63 보류 풀기까지)는 보지 않는다.
결과는 it.glass_row = {"state": 채움|보류|못읽음, "text"(도면 글 그대로), "label", "layers", "why", "flags", "area"} 와 it.glass_row_at(그 글의 자리)에만 적고,
derived.compute 가 '채움' 인 것만 유리 면적·유리주위코킹에 쓴다. rules.json 자료추정.유리행.사용 을 끄면 아무것도 하지 않는다.
부호 이름·현장 이름은 조건에 쓰지 않는다."""
import re
import statistics
import unicodedata
from bisect import bisect_left, bisect_right
from collections import defaultdict

from . import schedule2 as S2
from .cells import Lines, shape_cell
from .glass_words import CODE_ROW, FLOOR_SAY, NEG_ROW, PANEL_AT, PANEL_FRAME, PANEL_ROW, PLACE_ROW, SIDE_LEAD, SIDE_ROW, both_sides, check, foreign, glass_piece, one_side, other_row, products, role_name, role_place, role_row, strange, tail_row, twice, words

# ---------------------------------------------------------------------------------------------------------------- 이름 짓기
GW = re.compile(r"유리|글라스|GLASS|복층|로이|LOW-?E|페어|PAIR|삼중|강화|접합|망입", re.I)
_NOT_GW = re.compile(r"BACK\s*-?\s*PAINT(?:ED)?\s*GLASS|백\s*페인트\s*(?:글라스|유리)?|GLASS\s*-?\s*WOOL|유리\s*섬유|유리\s*면|글라스\s*울|GLASS\s*BLOCK|유리\s*블[럭록]", re.I)
_BLOCK = re.compile(r"GLASS\s*BLOCK|유리\s*블[럭록]", re.I)
_HEAD = re.compile(r"^(?:유리|마감|재질|재\s*료|문짝|문|창|철물|부속철물|금속|도장|사양|종류|두께|규격|및|또는|GLASS|GLAZING|SPEC|FINISH|[\s/,.:·&()\-])+$", re.I)
# 유리 사양이 아니라 시공·일반 주기인 글(유리주위 코킹, 상세 사양 안내 등)
_NOTE = re.compile(r"유리\s*주위|유리의\s*(?:상세|두께|사양|종류)|유리\s*(?:두께|크기)\s*(?:제한|\d)|유리면|프레임\s*설치|강화도어\s*프레임|열관류율|별도\s*산출", re.I)
_NOTE2 = re.compile(r"코킹|실란트|SEALANT|충[진전]|몰탈", re.I)      # 유리 두께가 같이 적히지 않은 때만 시공 주기
_ROLEW = (r"(?:P\s*/\s*J\s*창?|[A-Z]\s*/\s*[A-Z](?=\s*:)|[내외](?=\s*:)|세이프\s*도어|강화\s*도어|자동\s*도어|DOOR|도어|도아|출입문|(?:외|쌍|양|편)?여닫이\s*문|편개|양개|자동문|미서기\s*문|문짝|문|FIX\s*창?|F\.I\.X|고정\s*창|고정|픽스\s*창?|OPEN\s*창?|오픈\s*창?|"
          r"여닫이\s*창?|미서기\s*창?|미닫이\s*창?|슬라이딩\s*(?:도어|창)?|SLIDING|풀다운\s*창|틸트\s*앤?\s*턴\s*창?|프로젝트\s*창?|PROJECT\s*창?|PRJECT\s*창?|PJ\s*창?|"
          r"외부\s*창?|내부\s*창?|외측\s*창?|내측\s*창?|외창|내창|상부\s*창?|하부\s*창?|소방관\s*진입\s*창|비[젼전]\s*(?:구간|부)?|VISION\s*(?:구간)?|스팬드[럴렐]\s*(?:구간|부)?|SPANDREL|커튼월|창문|창|[가-힣]{1,6}(?:문|창|도어)(?=\s*[:=])|(?!THK|FRAME|GLASS|PROFILE|SPEC|LOW|PAIR|TEMP|CLEAR|COLOR|PVB|T\s*:)[A-Z]{1,6}(?=\s*:))")
# 되풀이는 다섯 번까지(끝이 없으면 '외부창 내부창 상부창 …' 처럼 역할 낱말만 늘어선 글에서 시간이 낱말마다 몇 배씩 는다)
_ROLE = re.compile(r"(?<![가-힣A-Z])(?<!LOW-)(?<!LOW -)(" + _ROLEW + r"(?:\s*[,/+&·]?\s*(?:및\s*)?" + _ROLEW + r"){0,5})\s*(?:[:=;]|\)(?=[ \t]*(?:THK|T\s*\d|\d))|-(?=\s*(?:THK|T\s*[=.:]?\s*\d|\d{1,3}(?:\.\d+)?\s*(?:MM|T)(?![A-Z\d])))|(?<=[측창])-(?=[^,/\n]{0,14}\d))\s*", re.I)
_METAL = re.compile(r"\bAL\b|AL[.\-]|알루미늄|AL'|철판|철재|STL|SST|STS|SUS|SS'T|SST'L|ST'L|STEEL|스[텐테]|P\.?L\b|PLATE|\bBAR\b|단열\s*바|바\b|프레임|FRAME|문틀|PVC|도장|헤어라인|시트|쉬트|석고|단열재|갤러리|루버|그릴", re.I)
_N = r"(\d{1,3}(?:\.\d+)?)"
_TOTAL = re.compile(r"(?<![A-Z\d.])THK\s*[.=:\-]?\s*" + _N + r"\s*(?:MM|T(?!\s*\d))?"
                    r"|(?<![A-Z\d.])T\s*[.=:\-]?\s*" + _N + r"\s*(?:MM)?"
                    r"|(?<![A-Z\d.*X×])" + _N + r"\s*(?:MM|T)(?![A-Z\d])(?!\s*[.=\-]?\s*\d)", re.I)
_LAYER_N = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)(?![\d.]|\s*(?:면|차|중|층|EA|%|번|호))", re.I)
_GAS = re.compile(r"공기|아르곤|알곤|(?<![A-Z])AR(?:G|GON)?(?![A-Z])|AIR|(?<![A-Z])A(?![A-Z])|가스|GAS|크립톤", re.I)
_PANE = re.compile(r"유리|GLASS|로이|LOW|(?<![A-Z])LE(?![A-Z])|(?<![A-Z])CL(?![A-Z])|(?<![A-Z])C(?![A-Z])|일반|투명|CLEAR|COLOR|칼라|컬러|접합|강화|반강화|H/S|HS", re.I)
_KINDS = (("삼중", re.compile(r"삼중|(?<!\d)3중(?=\s*(?:유리|복층|로이|단열|강화|접합|투명|칼라))|트리플(?!\s*로이)|삼복층|3복층|(?<![A-Z])TRIPLE(?![A-Z])", re.I)), ("복층", re.compile(r"복층|페어|PAIR", re.I)),
          ("로이", re.compile(r"로이|LOW-?\s?E(?![RV])|(?<![A-Z])(?:\d\s*T\s*)?LE(?![A-Z])", re.I)), ("강화", re.compile(r"(?<!(?<!일)반)(?<!(?<!일)반\s)강화|TEMP", re.I)),      # '반강화' 는 강화가 아니다('일반강화유리' 는 강화)
          ("접합", re.compile(r"접합|PVB", re.I)), ("반강화", re.compile(r"(?<!일)반\s?강화|배강도|H/S", re.I)))
_EXTRA = (("망입", re.compile(r"망입")), ("반투명", re.compile(r"반투명")), ("불투명", re.compile(r"불투명(?!\s*(?:시트|쉬트|필름))")), 
          # '방화' 는 유리 낱말에 바로 붙은 것만('방화유리', '투명방화유리', '…유리(방화)'). '갑종방화문'·'방화창' 은 아니다
          ("방화", re.compile(r"방화(?!문|창|셔터|구획)\s*(?:복층|삼중|로이|강화|접합|투명|망입)*\s*(?:유리|글라스)|유리\s*\(\s*[가-힣]{0,3}방화\s*\)")),
          ("내화", re.compile(r"내화(?!구조|충전|채움|도료|창|문)")), ("스팬드럴", re.compile(r"스팬드[럴렐]|SPANDREL", re.I)))
_MODIFY = re.compile(r"^\W*(?:안쪽|바깥쪽|외부|내부|한쪽|실내측|실외측)?\s*(?:일|양|1|이|2|한)\s*면")      # '일면반강화', '안쪽 1면 강화유리' : 앞 유리를 꾸미는 말
OUT_ROLE = re.compile(r"외부|외측|외창")
IN_ROLE = re.compile(r"내부|내측|내창")
_SPAN = re.compile(r"스팬드[럴렐]|SPANDREL", re.I)
_SIDE = r"(?:외부\s*창?|내부\s*창?|외측\s*창?|내측\s*창?|외창|내창)"
_SIDEP = re.compile(r"[(\[<]\s*(" + _SIDE + r")\s*[)\]>]")
_SPEC = r"(?:THK|T\s*[=.:]?\s*\d|\d{1,3}(?:\.\d+)?\s*(?:MM|T)(?![A-Z\d]))"
_FRAMEW = r"(?:프레임|FRAME|문틀|창틀|틀|\bBAR|단열\s*바)"
_TWO = re.compile(r"(?<![A-Z\d.,X×*+/~\-])\d{1,2}(?:\.\d+)?\s*[/,~]\s*\d{1,2}(?:\.\d+)?\s*(?:MM|T)(?![A-Z\d])(?!\s*[/+X×*])(?=[^\n/,(]{0,12}?(?:유리|복층|로이|강화|접합|페어|GLASS|PAIR|LOW))", re.I)
# 괄호 글이 창의 일부 자리만 말하는 것: '(1층 강화유리)', '(하부 양면강화)'
_SOME = re.compile(r"\d\s*층|[가-힣]실(?![가-힣])|계단|일부|부분|부위|구간|상부|하부|저층|고층|세대|발코니|현관|복도")


_CTRL = re.compile(r"[\x00-\x08\x0e-\x1b]")      # 엑셀이 받지 않는 제어 글자


def norm(s):
    s = unicodedata.normalize("NFKC", _CTRL.sub("", s or "")).replace("＋", "+")
    s = re.sub(r"유\s+리", "유리", s)
    s = re.sub(r"(?<![A-Z])F\s+I\s+X(?![A-Z])", "FIX", s, flags=re.I)
    s = re.sub(r"(?<=\d)\s*M/M", "MM", s, flags=re.I)
    s = re.sub(r"(?<![\d.X×*])(\d{1,2}(?:\.\d+)?)\s*THK(?![A-Z]|\s*[.=:]?\s*\d)", r"\1T", s, flags=re.I)            # '24THK 로이복층유리'
    s = re.sub(r"(?<=\d)(MM|T)(?=(?:LE|CL|CLEAR|AR|AIR|GRN)(?![A-Z])|LOW)", r"\1 ", s, flags=re.I)              # '6MMCLEAR+12MMAIR+6MMLE'
    return re.sub(r"\s+", " ", s).strip()


_LEAD_NO = re.compile(r"^(?:\d{1,2}\s*[.)](?!\d)|\.\s|G\s*-?\s*\d(?:(?:\s*[,/])?\s*G\s*\d){0,20}\s*[:=]|[※*])")     # '2. 22mm …', '. THK24…', 'G1 : …', '※ …'
_LEGEND = re.compile(r"범\s*례|LEGEND|특기\s*사항|NOTE|일반\s*사항|주기\s*사항", re.I)


def is_glass(s):
    """유리 사양 글인가(행 이름·시공 주기·글라스울은 아님)."""
    s = norm(s)
    if not GW.search(_NOT_GW.sub(" ", s)) and not _BLOCK.search(s):
        # 유리 낱말 없이 구성만 적은 글: '24MM(6CL+12Ar+6LE)', 'THK 22mm(일반5+공기12+일반5)'
        c = next((c for c in (_chain(x) for x in re.findall(r"\(([^()]*\+[^()]*)\)", s) + [s]) if c), None)
        return bool(c and (c[3] or re.search(r"PVB", s, re.I)))      # '10.76MM(5CL+0.76PVB+5CL)' 은 접합유리
    if _HEAD.match(re.sub(r"\s", "", s)):
        return False
    bare = re.sub(r"\([^()]*\)", " ", s)          # 'THK24 로이복층유리 (열관류율 1.2 이하)', '로이복층유리 24T (아르곤가스 충진)' : 괄호 안에만 있는 주기는 본문을 바꾸지 않는다
    if bare != s and not _NOTE.search(bare) and not _NOTE2.search(bare) and re.search(r"유리|GLASS", bare, re.I) and _TOTAL.search(bare) and not _METAL.search(bare):
        return True
    if _NOTE.search(s):
        return False
    return not _NOTE2.search(s) or "+" in s or any(float(next(g for g in m.groups() if g)) >= 3 and GW.search(s[m.end():m.end() + 14]) for m in _TOTAL.finditer(s))


def _num(v):
    return f"{v:g}"


def _chain(s, plain=False, joined=False):
    """joined: 바깥 글이 접합유리 — 층 이름 없는 '(5+5+5)' 의 가운데를 공기층으로 보지 않는다.
    '+' 로 이어진 구성 → (시작, 끝, [두께…], 공기층 수) 또는 None. 가운데 층마다 숫자가 하나씩 있을 때만 구성으로 본다.
    plain: 바로 앞이 유리 글인 괄호 안 — 층 이름 없이 숫자만 있는 '(5+14+5)' 도 받는다."""
    if "+" not in s:
        ps = s.split(",")                        # '(Low-e 6MM유리, 아르곤가스 12MM, 투명6MM)' : 쉼표로 적은 구성
        if len(ps) not in (3, 5) or not all(_GAS.search(x) and not re.search(r"유리|로이", x) for x in ps[1::2]) or not all(re.search(r"\d", x) for x in ps):
            return None
        s = s.replace(",", "+")
    parts, pos, p0 = [], [], 0
    for m in re.finditer(r"\+[\s+]*", s):
        parts.append(s[p0:m.start()])
        pos.append(p0)
        p0 = m.end()
    parts.append(s[p0:])
    pos.append(p0)

    def nums(x):
        return [m for m in _LAYER_N.finditer(x) if not re.search(r"[A-Z]{3}$", x[:m.start()], re.I) or re.search(r"(?:THK|AIR|LOW-?E|GAS|RGON|ARG|CLEAR|COLOR|PVB)$", x[:m.start()], re.I)]
    vals, gas, words = [], 0, 0
    st = en = 0
    for i, x in enumerate(parts):
        ns = nums(x)
        if not ns:
            return None
        if 0 < i < len(parts) - 1 and len(ns) != 1:
            return None
        m = ns[-1] if i == 0 else ns[0]
        lay = x
        if i == 0:
            # 첫 층: 마지막 숫자. 그 앞에 붙은 낱말('로이6')도 층 이름으로 본다
            cut = max(x.rfind(c, 0, m.start()) for c in " :)]-,")
            lay = x[cut + 1:]
            if len(ns) > 1:
                lay = x[ns[-2].end():]
            st = pos[i] + m.start()
        if i == len(parts) - 1:
            e = re.search(r"[,/:;]", x[m.end():])
            lay = x[:m.end() + (e.start() if e else len(x))]
            en = pos[i] + m.end()
        v = float(m.group(1))
        if not 0.3 <= v <= 30:
            return None
        vals.append(v)
        g = bool(_GAS.search(lay)) and not re.search(r"유리|GLASS|로이|LOW|(?<![A-Z])LE(?![A-Z])|(?<![A-Z])CL(?![A-Z])", lay, re.I)
        gas += g
        words += g or bool(_PANE.search(lay))
    if len(vals) < 3 or not words and not (plain and len(vals) in (3, 5)):
        return None
    if not gas and not joined and len(vals) in (3, 5) and all(v >= 5 for v in vals[1::2]) and not re.search(r"접합|PVB|필름", s):
        gas = len(vals) // 2                 # '(5+14+5)' : 가운데 층 이름이 없어도 홀수 번째가 공기층
    return st, en, vals, gas


class _Unit:
    def __init__(self, role=None):
        self.role, self.th, self.comp, self.gas, self.text, self.bad, self.some = role, [], [], 0, "", [], []

    def label(self):
        t = self.text
        for x in self.some:                       # 일부 자리만 말하는 괄호 글은 이름에 넣지 않는다(확인 글로 낸다)
            t = t.replace("(" + x + ")", " ")
        k = [n for n, rx in _KINDS if rx.search(t)]
        if self.gas >= 2 and "삼중" not in k:
            k.insert(0, "삼중")
        elif self.gas == 1 and "복층" not in k and "삼중" not in k:
            k.insert(0, "복층")
        if "삼중" in k and "복층" in k:
            k.remove("복층")
        x = [n for n, rx in _EXTRA if rx.search(t)]
        th = self.th[0] if self.th else (sum(self.comp[0]) if self.comp else None)
        return th, k, x

    def name(self):
        th, k, x = self.label()
        if th is None and not k and not x:
            return None
        if "스팬드럴" not in x and self.role and _SPAN.search(self.role):      # '스팬드럴 : T24 복층유리'
            x.append("스팬드럴")
        return f"{_num(round(th, 2)) + 'T ' if th else ''}{''.join(k + x) or '유리'}".strip()


_PJ = re.compile(r"(?<![A-Z])P/J(?![A-Z])", re.I)


def _clauses(t):
    """괄호 밖의 ',', '/', 줄바꿈과 역할 머리('FIX :')에서 나눈 (역할, 글) 목록."""
    cuts, depth = {0: None}, 0
    roles = {}
    for m in _ROLE.finditer(t):
        if m.group(1) in ("내", "외") and t[:m.start()].count("(") > t[:m.start()].count(")"):
            continue                              # '(외:6mm로이유리+8mm공기층+…)' 의 '외:' 는 창이 아니라 유리 한 장의 바깥쪽이다
        if t[:m.start()].count("(") - t[:m.start()].count(")") > 0 and "(" in t[m.start() - 1:m.start()] and t.find(")", m.end()) == -1:
            continue
        if m.group(0).rstrip().endswith(")"):      # 한 줄에 이어 적은 'THK24 로이복층유리(고정창) THK12 강화유리(문)': 괄호 역할은 앞 유리의 것이고 거기서 끊는다
            pre = re.split(r"[\n/,]", t[:m.start()])[-1]
            if _TOTAL.search(pre) and GW.search(pre) and not re.match(r"\s*\(\s*" + _ROLEW + r"\s*\)", pre, re.I):
                cuts[m.end()] = None
                continue
        roles[m.start()] = m
    i, skip = 0, -1
    for i, ch in enumerate(t):
        if i in roles and i >= skip:
            cuts[i] = roles[i]
            skip = roles[i].end()
        if i < skip:
            continue
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif ch == "\n" and depth == 0 or ch in ",/" and depth == 0 and not (ch == "/" and _PJ.match(t, max(i - 1, 0))):
            cuts.setdefault(i + 1, None)
    ps = sorted(cuts)
    out, role = [], None
    for a, b in zip(ps, ps[1:] + [len(t)]):
        m = cuts[a]
        if m is not None:
            role, a = re.sub(r"\s+", "", m.group(1)).replace("P/J", "PJ"), m.end()
            role = {"내": "내부", "외": "외부"}.get(role, role)
        s = t[a:b].strip(" ,/\n")
        if m is None and s.startswith(":"):       # 역할 낱말이 딴 글자로 떨어진 ': T8 강화유리' — 앞 역할을 물려받지 않는다
            role, s = None, s.lstrip(" :")
        if s:
            out.append((role, m is not None, s))
        elif m is not None:
            out.append((role, True, ""))
    return out


def _read_clause(s):
    """한 도막 → _Unit(두께 후보, 구성, 문제)."""
    s = re.sub(r"[\x01\ue000-\uf8ff]", " ", s)      # 아래에서 괄호·구성 자리표로 쓰는 글자가 원문에 있으면 먼저 지운다
    u = _Unit()
    u.text = s
    # '유리(6mm)', '공기층(12mm)' 처럼 괄호 안이 두께뿐이면 풀어 둔다
    w = re.sub(r"\(\s*(?:(?:THK|T)\s*[.=:]?\s*(\d{1,2}(?:\.\d+)?)\s*(?:MM|T)?|(\d{1,2}(?:\.\d+)?)\s*(?:MM|T))\s*\)", lambda m: f" {m.group(1) or m.group(2)}MM ", s, flags=re.I)
    w = re.sub(r"(?:알루미늄|단열|스[텐테]인?리?스?|\bAL\b\.?)\s*간봉", lambda m: " " * len(m.group(0)), w)      # 유리 속 간봉은 틀이 아니다
    u.notes, u.lone = [], []
    joined = bool(re.search(r"접합|PVB", s)) and not re.search(r"복층|페어|PAIR|삼중", s)
    for _ in range(12):
        m = re.search(r"\(([^()\[\]]*)\)|\[([^()\[\]]*)\]", w)
        if not m:
            break
        x = m.group(1) if m.group(1) is not None else m.group(2)
        c = _chain(x, bool(re.search(r"유리|복층|GLASS", w)), joined)
        if c:
            u.comp.append(c[2])
            u.gas = max(u.gas, c[3])
            w = w[:m.start()] + " \x01 " + w[m.end():]
        else:
            u.notes.append(re.sub(r"[\ue000-\ue0ff]", " ", x))
            w = w[:m.start()] + f" {chr(0xe000 + len(u.notes) - 1)} " + w[m.end():]
    w = re.sub(r"[()\[\]]", " ", w)
    c = _chain(w)
    if c:
        # 구성 앞에 따로 적힌 총두께가 있으면 남긴다
        u.comp = [c[2]] if not u.comp or "\x01" in w[c[0]:c[1]] else u.comp + [c[2]]
        u.gas = max(u.gas, c[3])
        w = w[:c[0]] + " \x01 " + w[c[1]:]
    note = lambda t: (lambda m: u.notes[ord(m.group(1)) - 0xe000] if m else "")(re.match(r"\s*([\ue000-\ue0ff])", t))      # 바로 뒤 괄호 글
    two = re.search(r"(?<![\d.+])(\d{1,2}(?:\.\d+)?)\s*(?:MM|T)?\s*\+\s*(\d{1,2}(?:\.\d+)?)\s*(?:MM|T)?\s*(?=[^+\d]*접합)", w) if "접합" in w and not c else None
    if two and "+" not in w[two.end():] and "+" not in w[:two.start()]:      # 'THK12+12 접합유리' : 두 장을 붙인 유리
        w = w[:two.start()] + f"{_num(float(two.group(1)) + float(two.group(2)))}T " + w[two.end():]
    glass = [m.span() for m in GW.finditer(_NOT_GW.sub(lambda m: " " * len(m.group(0)), w))]
    toks = []
    for m in _TOTAL.finditer(w):
        v = float(next(g for g in m.groups() if g))
        g0 = next(i for i in (1, 2, 3) if m.group(i))
        e = m.end(g0)
        if re.match(r"\s*(?:MM|T)?\s*[X×*]\s*\d", w[e:], re.I) or re.search(r"\d\s*[X×*]\s*$", w[:m.start(g0)], re.I):
            continue                              # 틀·바 규격(100X45, THK60X200)
        if v < 3 or v >= 80:
            continue
        toks.append((m.start(), m.end(), v))
    for i, (a, b, v) in enumerate(toks):
        nx = toks[i + 1][0] if i + 1 < len(toks) else len(w)
        after = w[b:nx]
        gm = next((g for g in glass if b <= g[0] < nx), None)
        if not re.match(r"T", w[a:b], re.I) and re.search(_FRAMEW + r"\s*[:=]?\s*$", w[:a], re.I):      # '복층유리 프레임 45MM', 'AL FRAME 50MM 로이복층유리'
            if gm:
                u.bad.append(f"틀 치수인지 유리 두께인지 못 가림({w[max(0, a - 12):b].strip()})")
            continue
        if gm and not _METAL.search(w[b:gm[0]]):
            u.th.append(v)
        elif re.match(r"\s*\x01", after) or (re.search(r"유리", note(after)) or not glass and GW.search(note(after)) and not re.search(r"도어|문(?![가-힣])", note(after))):
            u.th.append(v)                        # 'T=24 (일반6+공기12+로이6)', 'T=5(불투명유리)'
        elif any(g[1] <= a and a - g[1] <= 12 and not re.search(r"\d", w[g[1]:a]) for g in glass) and not _METAL.search(after[:12]):
            u.th.append(v)                        # '강화유리12T'
        elif u.comp and abs(v - sum(u.comp[0])) < 0.05:
            u.th.append(v)                        # 'T=22 복합 미서기창(T=5 일반유리+12공기층+T=5로이유리)'
        elif _METAL.search(w):
            continue
        elif not glass and not u.comp:
            u.lone.append(v)                      # 'THK24' 만 따로 쓴 글자
        else:
            u.lone.append(v)
    u.glass = bool(glass) or bool(u.comp)
    if not u.th and not u.comp and re.search(r"(?:^|[\s,])\d{1,2}(?:\.\d+)?\s*(?:[\ue000-\ue0ff]\s*)?(?:강화|로이|복층|접합|투명|칼라|맑은|일반|유리)", w):
        u.bad.append(f"단위 없는 숫자가 유리 글에 붙어 있음({s[:40]})")          # 'THK 10,12 강화유리'
    for x in u.notes:
        gw = GW.search(_NOT_GW.sub(" ", x))
        if gw and _TOTAL.search(x) and not _METAL.search(x):
            v = [float(next(g for g in m.groups() if g)) for m in _TOTAL.finditer(x)]
            v = [q for q in v if q >= 3]
            if v and u.th and (set(v) == {u.th[0]} or "+" in x and abs(sum(v) - u.th[0]) < 0.05) and not re.search(r"문|도어|DOOR|FIX|창", x):
                if _SOME.search(x):
                    u.some.append(x)
                continue                          # 같은 두께를 괄호에 한 번 더 적었거나 두 장의 합
            elif v and not u.th and not u.comp and not re.search(r"유리|GLASS", w):
                u.th += v[:1]                     # '제작자 일식 (THK8 방화유리)'
                u.glass = True
            elif v:
                u.bad.append(f"괄호 안에 다른 두께의 유리 글({x.strip()[:40]})")
        elif (gw or any(q.search(x) for n, q in _EXTRA if n != "스팬드럴")) and _SOME.search(x) and (u.th or u.comp):
            u.some.append(x)                      # '(1층 강화유리)', '(하부창 불투명)'
        elif gw and not re.search(r"유리|GLASS", w) and not u.comp:
            u.glass = True
    if len(u.th) > 1 and len(set(u.th)) == 1 and re.search(r"외부|외측|외창", w) and re.search(r"내부|내측|내창", w):
        u.bad.append(f"바깥·안 유리가 한 줄에 이어 적혀 겹수를 못 가림({s[:40]})")
    if _BLOCK.search(s):
        u.bad.append("유리블록")
    if u.glass and not u.th and not u.comp and not u.bad and "+" in s and re.search(r"\d", s):
        u.bad.append(f"유리 구성을 다 읽지 못함({s[:50]})")
    return u


def _note_role(u):
    """괄호에 적은 짝 이름('THK24 로이복층유리(문)')."""
    return next((re.sub(r"\s+", "", x) for x in u.notes if not re.search(r"\d", x) and re.fullmatch(r"\s*" + _ROLEW + r"(?:\s*[,/+&·]?\s*" + _ROLEW + r"){0,5}(?:용)?\s*", x, re.I)), None)


def _suffix_role(u):
    if _note_role(u):
        return _note_role(u)
    m = re.search(r"유리\s*(고정창|미서기창|프로젝트창|여닫이창)\s*$", u.text) or re.search(r"강화\s*도어|유리\s*문|자동문|출입문", u.text)
    if m:
        return m.group(0).replace("유리", "", 1).strip() or "문"
    q = words(u.text)[0]
    ws = [w for w, v in zip(q, q[1:] + [None]) if w.k in ("door", "role", "zone") and w.d == 0 and not (v is not None and v.k in ("k", "n") and _SPAN.search(w.s))]      # '스팬드럴 복층유리' 는 유리의 종류다. 구분 기호 없이 쓴 짝·자리: '고정창 8T투명강화유리', 'DOOR THK12 강화유리'
    return ",".join(dict.fromkeys(re.sub(r"\s+", "", w.s) for w in ws)) or None


def _named(s):
    """'유리 :' 바로 뒤의 글. 유리라고 다시 쓰지 않은 것('유리 : THK5 투명', '유리 : THK24 (5+14+5)')에 유리 낱말을 넣어 준다."""
    if GW.search(s) or re.search(r"아크릴|폴리|시트|쉬트|필름|판넬|패널", s) or not (re.search(r"투명|맑은|일반|칼라|컬러|CLEAR", s, re.I) or re.search(r"\(\s*\d[^()]*\+[^()]*\)", s)):
        return s
    return re.sub(r"^(\s*(?:(?:THK|T)\s*[.=:\-]?\s*\d{1,2}(?:\.\d+)?\s*(?:MM|T)?|\d{1,2}(?:\.\d+)?\s*(?:MM|T)))(?![A-Z\d.])", r"\1 유리 ", s, count=1, flags=re.I)


def _sides(t):
    """한 줄에 이어 적은 바깥·안 유리를 역할 글로 바꾼다: '(외부) 22T 복층 (내부) 22T 복층' → 외부 : … / 내부 : …, '22T 복층(외부) 22T 복층(내부)' → 두 줄."""
    out = []
    t = re.sub(r"(?<![가-힣(])(" + _SIDE + r")\s*\(\s*(" + _SPEC + r"[^()]*)\)", r"\1 : \2", t)      # 'FIX: 외부(THK24 …), 내부(THK22 …)'
    for s in t.split("\n"):
        ms = list(_SIDEP.finditer(s))
        if ms:
            head, tail = s[:ms[0].start()], s[ms[-1].end():]
            if tail.strip(" ,/.") and (not re.search(r"\d", head) or re.match(r"\s*" + _SIDE + r"\s*[:=\-]", head)):
                s = _SIDEP.sub(lambda m: f"\n{m.group(1)} : " if re.match(r"\s*[:=\-]?\s*" + _SPEC, s[m.end():]) else m.group(0), s)
            elif len(ms) > 1 and re.search(r"\d", head) and not re.search(_SPEC, tail):
                at = [0] + [m.end() for m in ms]
                s = "\n".join(f"{m.group(1)} : {s[a:m.start()].strip(' ,/')}" for a, m in zip(at, ms)) + tail
        depth, o = 0, []                          # 괄호 밖 도막 머리의 '외부 THK22 …'
        for k in re.split(r"([()\[\]\n/,])", s):
            if depth == 0 and (not o or o[-1] in "\n/,"):
                k = re.sub(r"(?<![가-힣])(" + _SIDE + r")\s+(?=" + _SPEC + ")", r"\n\1 : ", k) if re.match(r"\s*" + _SIDE + r"\s+" + _SPEC, k) else k
            depth += (k in ("(", "[")) - (k in (")", "]"))
            o.append(k)
        out.append("".join(o))
    return "\n".join(out)


_INOUT = r"(?:내\s*[,·/&]?\s*외\s*(?:부|측|창)|외\s*[,·/&]?\s*내\s*(?:부|측|창)|내\s*(?:부|측)\s*[,·/&]\s*외\s*(?:부|측)|외\s*(?:부|측)\s*[,·/&]\s*내\s*(?:부|측)|실\s*외\s*측?\s*[,·/&]\s*실\s*내\s*측?|실\s*내\s*측?\s*[,·/&]\s*실\s*외\s*측?)\s*창?"
_PANE_SIDE = re.compile(r"(?<![가-힣A-Z])(외부|외측|실외|외|내부|내측|실내|내)\s*:\s*([^\n/:]*\+[^\n/:]*\+)\s*(외부|외측|실외|외|내부|내측|실내|내)\s*:\s*")


def _same_words(t):
    """안팎을 말하는 여러 표기를 '외부'·'내부' 로 고른다. 두 겹이라는 말로 못 고친 꼴은 그대로 두고, 마지막 문(glass_words)이 겹수를 확인하게 한다."""
    t = _PANE_SIDE.sub(lambda m: m.group(2) + " " if (m.group(1)[-1] in "내" or m.group(1)[:2] in ("내부", "내측", "실내")) != (m.group(3)[-1] in "내" or m.group(3)[:2] in ("내부", "내측", "실내")) else m.group(0), t)
    # '외부:6LE+12A+내부:6CL' 의 외부·내부는 유리 한 장의 두 면이다(위에서 뺐다). 아래는 창의 바깥·안
    t = re.sub(r"[ \t]*[-–][ \t]*" + _INOUT + r"(?=[ \t]*(?:$|\n))", " (내부,외부)", t)              # 'THK22 로이복층유리 - 내부, 외부'
    def both(m):                                  # '외측/내측 :' → '외측,내측 :', '내외부 :' → '내부,외부 :' (원문의 말을 살린다)
        a = re.findall(r"[내외]", m.group(0))[:2]
        k = re.findall(r"[내외]\s*([부측창])|([부측창])", m.group(0))
        k = next((x or y for x, y in reversed(k)), "부")
        return ",".join(x + k for x in a)
    t = re.sub(r"(?<![가-힣])" + _INOUT + r"(?=\s*(?:[:=)]|THK|T\s*[=.]?\d|\d))", both, t)
    side = lambda m: ("외부" if m.group(1)[:2] in ("실외", "외부", "외측", "바깥") else "내부")
    return re.sub(r"(?<![가-힣])(실외측?|실내측?|외부측|내부측|외[부측]\s*유리|내[부측]\s*유리|바깥(?:쪽|측)?|안쪽)(?=\s*(?:[:=)]|THK|T\s*[=.]?\d|\d{1,2}\s*(?:T|MM)))(?!\s*\d\s*면)", side, t)


def one_text(lines):
    """유리 글 줄 목록을 한 글로(대문자). 구성이 줄을 넘어간 것('…공기층(12mm)' / '+일반유리(6mm)')은 한 줄로 잇는다."""
    ls = []
    for x in lines:
        x = norm(x).upper()
        if x and not (ls and x == ls[-1] and "+" not in (x[0], x[-1])):      # 바로 이어진 같은 줄만 하나로(떨어져 있는 같은 줄은 '내부 :' 쪽 유리일 수 있다)
            ls.append(x)
    t = ""
    for x in ls:
        if t and not (t.rstrip().endswith("+") or x.startswith("+") or t.count("(") > t.count(")") or t.count("[") > t.count("]")):
            t += "\n"
        elif t:
            t += " "
        t += x
    return t


def name_of(lines):
    """유리 글(줄 목록, 읽는 차례대로) → {"label", "units", "layers", "flags", "why"}. 확신하지 못하면 label None + why."""
    t = one_text(lines)
    t = re.sub(r"(?<![가-힣A-Z])(?:유리\s*사양|유리|GLASS)\s*[:：]\s*([^\n/,]*)", lambda m: " " + _named(m.group(1)), t)
    t = _sides(_same_words(t))
    t = re.sub(r"(^|[\n/,:])\s*\(\s*(" + _ROLEW + r"|[가-힣]{1,8}(?:문|창|도어))\s*\)\s*(?=THK|T\s*[=.]?\d|\d)", r"\1 \2: ", t)       # '(외부창) THK24 …'
    if re.search(r"\d\s*(?:MM|T)?\s*/\s*\d{1,2}\s*(?:MM)?\s*(?:A|AR|AIR|공기층?|아르곤)\s*/\s*\d", t):
        return {"label": None, "units": [], "layers": 1, "flags": [], "why": f"유리 구성을 빗금으로 이어 적어 두께를 못 정함({t.strip()[:50]})"}
    two = _TWO.search(re.sub(r"\([^()]*\)", lambda m: "(" + "." * (len(m.group(0)) - 2) + ")", t))
    if two:
        return {"label": None, "units": [], "layers": 1, "flags": [], "why": f"유리 두께가 둘 적혀 있고 어느 것인지 안 적힘({t[two.start():two.end() + 12].strip()})"}
    units, pend, flags, cur, lost, ahead, tops = [], [], [], [], False, [], []      # tops: '고정창 유리' 처럼 따로 쓴 머리. cur: 유리 글이 뒤따르지 않은 역할 글. ahead: 구분 기호 없이 앞에 늘어놓은 역할('고정창, 프로젝트창 THK24 …' 의 '고정창')
    for role, newrole, s in _clauses(t):
        lost = lost and not newrole
        if not s:
            cur.append(role)
            continue
        cur = []
        n = role_name(s) if re.search(r"유리\s*문$|(?:유리|GLASS)$", s, re.I) else ""
        if n:                                     # '유리문 / THK12 강화유리', '고정창 유리 / THK24 …': 유리 글이 아니라 뒤 글의 짝 이름이다
            ahead.append(re.sub(r"\s*(?:유리|GLASS)$", "", n, flags=re.I))
            tops.append(ahead[-1])
            continue
        u = _read_clause(s)
        own = re.match(r"\s*" + _ROLEW + r"(?![가-힣A-Z])", s, re.I) and u.glass and _suffix_role(u)      # 글 스스로 역할로 시작한다: 앞 도막의 역할을 물려받지 않는다
        if not own and not ahead and u.glass and not re.fullmatch(r"편개|양개", _note_role(u) or "편개"):
            own = _note_role(u)                   # '고정창 : THK24 …' 다음 줄의 'THK24 …(문)' 은 문의 것이다
        if ahead and not newrole and u.glass:
            role, own, newrole = ",".join(ahead + ([own] if own else [])), None, True
        if u.glass:
            ahead = []
        if lost or own and not newrole:
            role = None
        elif role and not newrole and u.th and u.glass and units and units[-1].role == role and units[-1].th and u.th[0] != units[-1].th[0] \
                and not re.fullmatch(r"편개|양개", _suffix_role(u) or ""):
            role, lost = None, True               # 'DOOR : T12 강화유리 / T24 로이복층유리' : 두께가 새로 적힌 딴 유리는 앞 역할을 물려받지 않는다
        u.role = role
        if u.lone and not u.th:
            if not u.glass:
                pend.append((u, len(units)))      # 'THK24' 만: 이웃 도막의 유리 글에 붙인다
                continue
            u.bad.append("유리 글과 이어지지 않은 두께 " + ", ".join(_num(v) for v in u.lone))
        elif u.lone:
            u.bad.append("유리 글과 이어지지 않은 두께 " + ", ".join(_num(v) for v in u.lone))
        if not u.glass:
            if re.fullmatch(_ROLEW, s, re.I):
                ahead.append(re.sub(r"\s+", "", s))
                continue
            m = re.fullmatch(r"[(\[<]\s*(" + _ROLEW + r")\s*[)\]>]", s, re.I)
            if m:
                cur = [m.group(1)]                 # 유리 글 다음 줄의 '(고정창)'
            elif u.bad:
                units.append(u)
            elif units and units[-1].role == role and re.search(r"(?<![A-Z])H/S(?![A-Z])", s):
                units[-1].text += " " + s          # '-로이 : 소프트, SKN154II (H/S) 기준임' 의 뒷도막
            continue
        same = units and units[-1].role == role
        if u.comp and not u.th and same and units[-1].th and not units[-1].comp:
            p = units[-1]                          # 'THK24 로이복층유리' / '(6mm유리+12A+Low-E 6mm)'
            p.comp, p.gas, p.text, p.bad = u.comp, u.gas, p.text + " " + u.text, p.bad + u.bad
            continue
        if not u.th and not u.comp and same and not newrole and not u.bad and (units[-1].th or units[-1].comp) \
                and (_MODIFY.search(s) or not re.search(r"유리|GLASS", re.sub(r"\([^()]*\)", " ", s))):
            units[-1].text += " " + u.text         # '일면반강화' 처럼 앞 유리를 꾸미는 말
            continue
        units.append(u)
    cur += ahead
    if cur and len(units) == 1 and not units[0].role:
        units[0].role = ",".join(cur)              # 'THK24 로이복층유리' 다음 줄의 '(고정창)'
    elif (cur or tops) and len(units) > 1:
        return {"label": None, "units": units, "layers": 1, "flags": [], "why": f"짝 이름({'·'.join(cur or tops)})이 앞 유리 글의 것인지 뒤의 것인지 모름"}
    for u, i in pend:
        v = u.lone[0]
        near = [q for q in (units[i:i + 1] + units[max(0, i - 1):i]) if not q.th and q.role == u.role] or [q for q in units if not q.th and q.role == u.role]
        if len(set(u.lone)) == 1 and near:
            near[0].th.append(v)
            near[0].text = u.text + " " + near[0].text
        elif len(set(u.lone)) == 1 and any(v in q.th for q in units):
            if u.role and any(a.search(u.role) and any(q.role and b.search(q.role) for q in units) for a, b in ((IN_ROLE, OUT_ROLE), (OUT_ROLE, IN_ROLE))):
                return {"label": None, "units": units, "layers": 2, "flags": [], "why": f"{u.role} 유리의 종류가 안 적힘({_num(v)}T)"}
            continue
        else:
            return {"label": None, "units": units, "layers": 1, "flags": [], "why": f"유리 글과 이어지지 않은 두께 글({u.text[:30]})"}
    # 앞 도막이 재료뿐이고 두께가 없는 유리('강화유리')인데 다른 도막에 두께가 있는 것은 그대로 둔다(따로 셈)
    out = []
    for u in units:
        if u.bad:
            return {"label": None, "units": units, "layers": 1, "flags": [], "why": "; ".join(u.bad)}
        ths = list(dict.fromkeys(u.th))
        if len(ths) > 1:
            return {"label": None, "units": units, "layers": 1, "flags": [], "why": "한 글에 유리 두께가 둘 이상(" + ", ".join(_num(v) + "T" for v in ths) + ")이고 어느 자리인지 안 적힘"}
        sums = list(dict.fromkeys(round(sum(c), 2) for c in u.comp))
        if len(sums) > 1:
            return {"label": None, "units": units, "layers": 1, "flags": [], "why": "한 글에 유리 구성이 둘 이상"}
        if ths and sums and abs(ths[0] - sums[0]) > 0.05:
            return {"label": None, "units": units, "layers": 1, "flags": [],
                    "why": f"적힌 두께 {_num(ths[0])}T 와 구성 합 {_num(sums[0])} 이 다름({u.text[:60]})"}
        r = u.role or _suffix_role(u)
        out.append((r, u))
    if not out:
        return {"label": None, "units": [], "layers": 1, "flags": [], "why": "유리 종류·두께 글이 없음"}
    names = [(r, u, u.name()) for r, u in out]
    names = [q for q in names if q[2]]
    if not names:
        return {"label": None, "units": units, "layers": 1, "flags": [], "why": "유리 종류·두께 글이 없음"}
    ro, ri = [q for q in names if q[0] and OUT_ROLE.search(q[0])], [q for q in names if q[0] and IN_ROLE.search(q[0])]
    layers = 2 if ro and ri else 1
    for x in dict.fromkeys(x for r, u, n in names for x in u.some):
        flags.append(f"일부 자리의 유리가 따로 적힘({x.strip()[:60]}) — 그 자리 면적 확인")
    plain = [n for r, u, n in names if "스팬드럴" not in n]
    same = lambda u, n: bool(u.role and _SPAN.search(u.role)) and n.replace("스팬드럴", "") in plain      # 비전과 스팬드럴 부분의 유리가 같다
    if any(same(u, n) for r, u, n in names):
        flags.append("스팬드럴 부분도 같은 유리로 적혀 있어 같이 넣음")
        names = [(r, u, n.replace("스팬드럴", "") if same(u, n) else n) for r, u, n in names]
    labs = list(dict.fromkeys(q[2] for q in names))
    if len(labs) == 1:
        th = names[0][1].label()[0]
        if labs[0] == "유리" or (th is None and not names[0][1].label()[1]):
            return {"label": None, "units": units, "layers": layers, "flags": [], "why": f"유리 두께·종류가 안 적힘({names[0][1].text[:40]})"}
        if th is None:
            flags.append("유리 두께 표기 없음")
        return {"label": labs[0], "units": units, "layers": layers, "flags": flags, "why": ""}
    ths = []
    for r, u, n in names:
        th = u.label()[0]
        if th is None:
            return {"label": None, "units": units, "layers": layers, "flags": [], "why": "유리 글이 둘 이상인데 두께가 없는 것이 있음(" + " / ".join(labs) + ")"}
        ths.append(th)
    if len(set(ths)) == 1:
        return {"label": None, "units": units, "layers": layers, "flags": [], "why": "두께는 같고 종류가 다른 유리가 둘 이상(" + " / ".join(labs) + ")"}
    for v in set(ths):
        q = {n for (r, u, n), th in zip(names, ths) if th == v}
        if len(q) > 1:
            return {"label": None, "units": units, "layers": layers, "flags": [], "why": "두께는 같고 종류가 다른 유리가 둘 이상(" + " / ".join(labs) + ")"}
    many = next((r for r, u, n in names if r and sum(bool(q.search(r)) for q in (_R_FIX, _R_DOOR, _R_OPEN)) > 1), None)
    if many and any(not r for r, u, n in names):  # 'DOOR, FIX : THK12 강화유리, THK24 로이복층유리'
        return {"label": None, "units": units, "layers": layers, "flags": [], "why": f"자리 이름을 한데 적고({many.replace(',', '·')}) 유리도 둘 이상(" + " / ".join(labs) + ")이라 어느 자리의 것인지 모름"}
    if len({n for r, u, n in names if not r}) > 1:      # 하나만 역할이 없으면 나머지 칸의 유리('T24 로이복층유리 / DOOR : T12 강화유리')
        return {"label": None, "units": units, "layers": layers, "flags": [], "why": "두께가 다른 유리 글이 둘 이상(" + " / ".join(labs) + ")이고 어느 자리인지 안 적힘"}
    seen, parts, kinds = set(), [], []
    for (r, u, n), th in zip(names, ths):
        k, x = u.label()[1:]
        kinds += [q for q in k + x if q not in kinds]
        if th in seen:
            continue
        seen.add(th)
        parts.append(f"{_role_name(r)} {_num(round(th, 2))}T" if r else f"{_num(round(th, 2))}T")
    order = [n for n, _ in _KINDS + _EXTRA]
    kinds.sort(key=order.index)
    if "삼중" in kinds and "복층" in kinds:
        kinds.remove("복층")
    flags.append("유리 두께가 둘 이상: " + " / ".join(f"{(_role_name(r) if OUT_ROLE.search(r) and IN_ROLE.search(r) else r) + ' ' if r else ''}{n.replace('스팬드럴', '') if r and _SPAN.search(r) else n}" for r, u, n in names) + " — 두께별 면적 확인")
    return {"label": f"두께혼합({' / '.join(parts)}, 두께별 면적 확인) {''.join(kinds) or '유리'}", "units": units, "layers": layers, "flags": flags, "why": ""}


def _role_name(r):
    """줄 이름에 쓰는 역할 낱말은 derived._ROLE 과 같은 말로."""
    from .derived import _ROLE as DR
    if OUT_ROLE.search(r) or IN_ROLE.search(r):   # '외측,내측'·'외부픽스' 를 모두 '외부' 라고 적으면 어느 유리인지 모른다
        return r.replace(",", "·")
    best, role = (-1, 0), None
    for key, nm in DR:
        k = r.upper().rfind(key.upper())
        if k >= 0 and (k + len(key), len(key)) > best:
            best, role = (k + len(key), len(key)), nm
    return role or r


# ---------------------------------------------------------------------------------------------------------------- 자기 칸 찾기
_FRAG = re.compile(r"(?<![A-Z\d.])THK\s*[.=:]?\s*\d|(?<![A-Z\d.])T\s*[.=:]?\s*\d{1,2}(?!\d)|(?<![A-Z\d.*X×])\d{1,2}(?:\.\d+)?\s*(?:T|MM)(?![A-Z\d])", re.I)
_CODE_IN = re.compile(r"(?<![\dA-Z/])(\d{1,3}(?:-\d{1,2})?[A-Z]?)\s*/\s*([A-Z]{1,4})(?![A-Z])|(?<![A-Z\d])([A-Z]{1,4})\s*-\s*(\d{1,3}(?:-\d{1,2})?[A-Z]?)(?![\dA-Z])", re.I)
_CODE_STOP = {"THK", "T", "LOW", "KS", "SKN", "MCT", "PLA", "FL", "EL", "GL", "SUS", "STS", "SST", "AL", "ST", "JW", "PJ", "NO", "G", "D", "W", "H", "A", "F", "HS", "CL", "LE", "AR", "REV"}
_SAME = re.compile(r"(?:재료|사양|재질|마감|유리)\s*(?:동일|같음)|(?:와|과)\s*동일|SAME", re.I)


def is_window(it, spec):
    """창·커튼월인가(문·그릴·셔터 부호는 아님). 그릴·루버 글이 있는지는 여기서 보지 않는다(derived 의 '유리가 아닌 것')."""
    t = (it.type or "").upper()
    if re.fullmatch(r"[A-Z]{0,3}W", t):
        return True
    if re.search(r"D|SH|^ST|^FS", t):
        return False
    say = " ".join(x for x in (it.name, spec) if x)
    if "G" in t and re.search(r"그\s*릴|GRILLE?|루\s*버|LOUV[ER]+|갤러리|셔\s*[터타]", say, re.I):
        return False                              # 부호가 AG 라도 명칭이 창('알루미늄 고정창')이면 창이다
    return bool(re.search(r"커튼월|CURTAIN|고정\s*창|프로젝트\s*창|미서기\s*창", say, re.I))


def rotated(it):
    return any("90° 돌려" in str(n) for n in (getattr(it, "notes", None) or ()))


class _T:
    """바로 선 글자 하나. s = 읽기 좋게 고른 글, raw = 도면에 적힌 글 그대로."""
    __slots__ = ("x0", "y0", "x1", "y1", "s", "raw", "h", "cx", "cy")

    def __init__(self, t):
        self.x0, self.y0, self.x1, self.y1 = t.x0, t.y0, t.x1, t.y1
        self.s, self.raw, self.h = norm(t.text), " ".join(_CTRL.sub("", t.text).split()), t.y1 - t.y0
        self.cx, self.cy = (t.x0 + t.x1) / 2, (t.y0 + t.y1) / 2


class Page:
    """바로 세운 일람표 한 장: 글자, 괘선, 부호 자리."""

    ease = frozenset()        # v66 이름만 볼 때(glass_rename) 보류하지 않을 크기 까닭의 종류: _Frame.diffs 의 번호, 5 한 줄 창틀, 6 치수 밖으로 이어짐, 7 유리 표시 없는 칸, 8 글에 없는 칸,
                              # 10 창틀을 못 찾음, 11 빗금 친 칸, 12 그림에 붙은 뜻 모르는 글(유리·종류·두께를 말하는 글은 그대로 보류: _glass_talk), 13 줄여 그렸거나 옆으로 이어진 창(10~13 은 이미 있는 이름을 같은 글로 다시 읽을 때만 쓴다)
    fig = None                # v66 창틀을 찾을 때 볼 부호 자기 그림의 자리(한 칸에 부호마다 그림이 따로 있을 때)

    def __init__(self, sheet, items):
        self.src = sheet
        rot = any(rotated(it) for it in items)
        self.sh = S2._rotated(sheet) if rot else sheet
        b = getattr(sheet, "bounds", None) or (0, 0, sheet.width, sheet.height)
        self.bounds = (-b[3], b[0], -b[1], b[2]) if rot else b
        f = (lambda q: (-q[3], q[0], -q[1], q[2])) if rot else tuple
        self.box = {}
        for it in items:
            self.box[id(it)] = (f(it.region) if getattr(it, "region", None) else None, f(it.tag_box) if getattr(it, "tag_box", None) else None)
        seen = set()
        self.texts = []
        for t in self.sh.texts:
            if t.angle != 0 or not (t.text or "").strip():
                continue
            k = (t.text.strip(), round(t.x0), round(t.y0))
            if k in seen:                         # 같은 자리에 겹쳐 그린 글자는 하나로
                continue
            seen.add(k)
            self.texts.append(_T(t))
        self.texts.sort(key=lambda t: t.cy)
        self.items = items
        self.rot, self.leads = rot, None
        hs = getattr(sheet, "hatches", None)
        self.hatches = None if hs is None else [dict(q, bbox=f(q["bbox"])) for q in hs]
        self.tags = []                            # (부호, 상자, 항목 또는 None)
        for it in items:
            tb = self.box[id(it)][1]
            if tb and not getattr(it, "mini_parent", None):
                self.tags.append((it.code, tb, it))
        for c, typ, num, a, u in S2.find_tags(self.sh, probe=True):
            q = (min(a.x0, u.x0), min(a.y0, u.y0), max(a.x1, u.x1), max(a.y1, u.y1))
            if not any(abs((q[0] + q[2]) - (o[1][0] + o[1][2])) / 2 <= max(q[2] - q[0], 1) and abs((q[1] + q[3]) - (o[1][1] + o[1][3])) / 2 <= (q[3] - q[1]) for o in self.tags):
                self.tags.append((c, q, None))
        # 번호를 못 읽은 부호('10X6.2 / PW', 'T01 / AD')도 그 칸의 경계다
        types = {re.sub(r"[^A-Z].*", "", c) for c, _, _ in self.tags} | {"PW", "AW", "SW", "WW", "SD", "SSD", "FSD", "AD", "WD", "AG", "SSW", "PD", "CW", "ACW"}
        used = [q for _, q, _ in self.tags]
        self.loose = []
        for t in self.texts:
            if t.s in types and not any(q[0] - 1e-6 <= t.cx <= q[2] + 1e-6 and q[1] - 1e-6 <= t.cy <= q[3] + 1e-6 for q in used):
                self.loose.append((t.s + "-?", (t.x0, t.y0, t.x1, t.y1), None))
        hs = []
        for c, q, it in self.tags:
            v = [t.h for t in self.texts if q[0] - 1e-6 <= t.x0 and t.x1 <= q[2] + 1e-6 and q[1] - 1e-6 <= t.y0 and t.y1 <= q[3] + 1e-6]
            if v:
                hs.append(max(v))
        self.h = statistics.median(hs) if hs else None
        if not self.h:
            return
        hh = [t.h for t in self.texts for c, q, it in self.tags if t.s == re.sub(r"-.*", "", c) and q[0] - 1e-6 <= t.x0 and t.x1 <= q[2] + 1e-6 and q[1] - 1e-6 <= t.y0 and t.y1 <= q[3] + 1e-6]
        hh = statistics.median(hh) if hh else self.h
        self.tags += [g for g in self.loose if g[1][3] - g[1][1] >= 0.7 * hh]
        self.lines = Lines(self.sh.segments, tol=self.h * 0.15)
        self.lines.v.sort()
        self.lines.h.sort()
        heads = [t for t in self.texts if _LEGEND.search(t.s) and len(t.s) < 24]
        self.glass, self.notes = [], []
        for t in self.texts:
            if is_glass(t.s):
                leg = _LEAD_NO.match(t.s) or any(0 < t.cy - g.cy < 40 * self.h and -2 * self.h <= t.x0 - g.x0 <= 8 * self.h
                                                 and not any(g.cy < q[1] < t.cy and abs(q[0] - g.x0) < 20 * self.h for _, q, _ in self.tags) for g in heads)
                (self.notes if leg else self.glass).append(t)
        self._scopes()
        ml = sheet_leads(sheet)
        self.leads = None if ml is None else [_ML(m, (lambda q: (-q[1], q[0])) if rot else tuple, self.h) for m in ml]
        self._blocks()

    def _scopes(self):
        """유리 글 옆이나 바로 위·아래에 따로 쓴 적용 부호('(AW-51C용)')를 그 유리 글에 잇는다.
        괄호로 쓴 것은 앞(왼쪽·위)의 유리 글을, 괄호 없이 쓴 것은 뒤의 유리 글을 먼저 본다. 이미 앞쪽에 적용 부호가 붙은 유리 글에는 뒤쪽 것을 더 붙이지 않는다."""
        plain = r"[\s,·&~∼()\[\]:]|" + _FOR + "|" + _NOT_FOR.pattern + r"|및|\d+[A-Z]?|[A-Z]{1,4}[-/]?"
        ts = [t for t in self.texts if len(t.s) <= 40 and not is_glass(t.s) and not _FRAG.search(t.s)
              and re.search("(?:" + _FOR + "|" + _NOT_FOR.pattern + r")\s*:?\s*[)\]]?$", t.s) and _codes_in(t.s) and not re.sub(plain, "", t.s)]
        led = set()                               # 앞쪽(왼쪽·위)에 적용 부호를 쓴 유리 글

        def tie(t, g, ahead):
            if ahead:
                led.add(id(g))
                g.s, g.raw = t.s.strip("()[] :") + " : " + g.s, t.raw + " " + g.raw
            else:
                g.s, g.raw = g.s + " " + (t.s if t.s[:1] in "([" else f"({t.s})"), g.raw + " " + t.raw
        rest = []
        for t in sorted(ts, key=lambda t: t.x0):
            row = [g for g in self.glass if abs(g.cy - t.cy) <= 0.5 * t.h]
            side = [(t.x0 - g.x1, g) for g in row if -0.5 * t.h <= t.x0 - g.x1 <= 4 * t.h and id(g) not in led]
            pre = [(g.x0 - t.x1, g) for g in row if -0.5 * t.h <= g.x0 - t.x1 <= 4 * t.h]
            l, r = (min(q, key=lambda v: v[0]) if q else None for q in (side, pre))
            if r and not (l and (t.s[:1] in "([" or l[0] < r[0])):
                tie(t, r[1], True)
            elif l:
                tie(t, l[1], False)
            else:
                rest.append(t)
        for t in sorted(rest, key=lambda t: t.cy):
            col = [(g.cy - t.cy, g) for g in self.glass if abs(t.x0 - g.x0) <= 4 * t.h and abs(g.cy - t.cy) <= 2.5 * t.h]
            up = [q for q in col if q[0] < 0 and id(q[1]) not in led]
            dn = [q for q in col if q[0] > 0]
            if up:
                tie(t, max(up, key=lambda q: q[0])[1], False)
            elif dn:
                tie(t, min(dn, key=lambda q: q[0])[1], True)

    def near(self, lo, hi):
        """cy 가 lo~hi 인 글자들."""
        import bisect
        ys = self.__dict__.setdefault("_ys", [t.cy for t in self.texts])
        return self.texts[bisect.bisect_left(ys, lo):bisect.bisect_right(ys, hi)]

    def _blocks(self):
        """부호마다 가로 범위 [왼, 오른). 왼쪽은 그림 칸과 부호 가운데 더 왼쪽, 오른쪽은 같은 줄 다음 부호의 왼쪽."""
        h, b = self.h, self.bounds
        base = []
        for c, q, it in self.tags:
            rg = self.box[id(it)][0] if it is not None else None
            if it is not None and getattr(it, "p1_fig", None):
                cell = shape_cell(self.lines, q, it.layout, h, b[0], b[2], b[1], b[3]) if it.layout in ("above", "below") else None
                rg = cell or rg
            if rg is None or rg[2] - rg[0] < h or getattr(it, "layout", "") not in ("above", "below"):
                rg = (q[0], q[1], q[2], q[3])
            base.append((min(rg[0], q[0]), max(rg[2], q[2]), rg))
        self.block = []
        wide = []                                 # 세로 괘선까지 넓힌 왼끝(없으면 None)
        for i, (c, q, it) in enumerate(self.tags):
            l, r, rg = base[i]
            cy, right, mates = (q[1] + q[3]) / 2, b[2], []
            for j, (c2, q2, it2) in enumerate(self.tags):
                if j == i or abs((q2[1] + q2[3]) / 2 - cy) > 3 * h:
                    continue
                l2, r2, rg2 = base[j]
                if min(r, r2) - max(l, l2) > 0.5 * min(r - l, r2 - l2):
                    mates.append(j)               # 같은 칸을 나눠 쓰는 부호
                elif l2 > l:
                    right = min(right, l2)
            # 그림 칸을 조금 좁게 잡은 것: 부호 바로 왼쪽(부호 높이 3배 안)에 부호 줄을 지나는 세로 괘선이 있으면 거기가 칸의 왼끝
            L = max((x for x, a, e in self.lines.v if a <= cy <= e and l - 3 * h <= x <= l and e - a > 6 * h), default=None)
            if L is not None and not any(L - 0.5 * h <= q2[0] < l - 0.5 * h and abs((q2[1] + q2[3]) / 2 - cy) <= 3 * h for j, (_, q2, _) in enumerate(self.tags) if j != i):
                l = min(l, L + 0.5 * h)
            # 부호·그림이 칸 가운데 있고 사양 글은 칸 왼끝에 붙은 양식: 부호 줄과 그림 칸을 다 지나는 세로 괘선이 칸의 왼끝이다.
            # 그 사이에 같은 줄의 다른 부호가 있거나 다른 부호의 그림 칸이 들어가면(칸 사이 괘선이 끊긴 표) 넓히지 않는다
            lo, hi = min(rg[1], q[1]) + h, max(rg[3], q[3]) - h
            L = max((x for x, a, e in self.lines.v if x <= l and a <= lo and e >= hi and e - a > 15 * h), default=None)
            ok = L is not None and not any(L - 0.5 * h <= q2[0] < l - 0.5 * h and abs((q2[1] + q2[3]) / 2 - cy) <= 3 * h for j, (_, q2, _) in enumerate(self.tags) if j != i)
            ok = ok and not any(j != i and j not in mates and min(b2[3], hi) - max(b2[1], lo) > 0.3 * (b2[3] - b2[1]) and min(b2[2], l) - max(b2[0], L) > 0.3 * (b2[2] - b2[0]) for j, (_, _, b2) in enumerate(base))
            wide.append(min(l, L + 0.5 * h) if ok else None)
            self.block.append((l, max(right, min(r, right)), r, rg, mates))
        old = self.block
        self.block, self.left = [], [b[0] for b in old]      # left: 넓히기 전 왼끝(다음 줄의 같은 칸 부호를 찾을 때 쓴다)
        self.open = []                            # 그림 칸의 괘선으로 오른끝을 끊은 부호의 (끊은 자리, 끊기 전 오른끝). 아래 사양 행이 합쳐져 있으면 그 오른쪽에 자기 부호를 적은 글이 있을 수 있다(_find)
        for i in [i for i, w in enumerate(wide) if w is not None and old[i][0] - w > 2 * h]:
            self._columns(i, old, wide)
        for i, (c, q, it) in enumerate(self.tags):
            l, right, r, rg, mates = old[i]
            for j, (_, q2, _) in enumerate(self.tags):      # 오른끝은 다음 부호의 칸 왼끝(괘선)까지
                if j != i and j not in mates and wide[j] is not None and old[j][0] > l and wide[j] > l and abs((q2[1] + q2[3] - q[1] - q[3]) / 2) <= 3 * h:
                    right = min(right, wide[j] - 0.5 * h)
            if rg[2] - rg[0] > q[2] - q[0] + h:   # 표의 마지막 열이나 부호 없는 옆 칸 앞: 부호 줄과 그림 칸을 다 지나는 세로 괘선이 그림 칸 바로 오른쪽에 있으면 거기가 칸의 오른끝이다(왼끝 L 과 같은 조건).
                # 부호 줄의 글을 가르며 지나는 선은 칸의 괘선이 아니다(표 위 제목까지 그은 기준선, 자기 명칭 글 한가운데를 지난다)
                lo, hi = min(rg[1], q[1]) + h, max(rg[3], q[3]) - h
                row, was = self.near(q[1] - 0.5 * h, q[3] + 0.5 * h), right
                right = min([right] + [x for x, a, e in self.lines.v if x >= max(rg[2], q[2]) - 0.5 * h and a <= lo and e >= hi and e - a > 15 * h
                                       and not any(t.x0 + 0.5 * h < x < t.x1 - 0.5 * h and a <= t.cy <= e for t in row)])
                self.open.append((right, was) if right < was else None)
            else:
                self.open.append(None)
            self.block.append((l if wide[i] is None else wide[i], max(right, min(r, right)), r, rg, mates))

    def _columns(self, i, old, wide):
        """칸 사이에 세로 괘선이 없는 표(표 왼끝에만 괘선): 첫 칸(i)의 사양 글들은 부호보다 왼쪽에서, 줄마다 같은 자리에서 시작한다. 같은 줄의 다른 부호에서도 부호와 글 시작 자리의
        간격이 똑같으면 거기가 그 부호 칸의 왼끝이다(wide 를 채운다). 간격이 다르거나(칸 폭이 다름) 줄이 둘보다 적으면 정하지 않는다."""
        h, q, rg = self.h, self.tags[i][1], old[i][3]
        ts = [t for t in self.near(min(rg[1], q[1]), max(rg[3], q[3]) + 15 * h) if re.search(r"[가-힣A-Z]{2}", t.s, re.I)]
        own = [t for t in ts if wide[i] <= t.x0 < old[i][0] - h]
        own = max(([u for u in own if abs(u.x0 - t.x0) <= 0.3 * h] for t in own), key=len, default=[])
        if len(own) < 2 or not any(is_glass(t.s) for t in own):
            return
        for j, (_, q2, _) in enumerate(self.tags):
            if wide[j] is not None or j in old[i][4] or old[j][0] <= old[i][0] or abs((q2[1] + q2[3] - q[1] - q[3]) / 2) > 3 * h:
                continue
            x = own[0].x0 - q[0] + q2[0]
            got = [(t, u) for t in ts for u in own if abs(t.x0 - x) <= 0.5 * h and abs(t.cy - u.cy) <= 0.3 * h]
            if len(got) >= max(2, 0.6 * len(own)):
                wide[j] = min(t.x0 for t, _ in got) - 0.3 * h

    def cell_x(self, t):
        """글자가 든 칸의 왼·오른 세로 괘선(없으면 None)."""
        L = R = None
        y, tol = t.cy, self.lines.tol
        for x, a, b in self.lines.v:
            if a - tol <= y <= b + tol:
                if x <= t.x0 + 0.4 * self.h:
                    L = x
                elif x >= t.x0 + 0.8 * self.h and x >= min(t.cx, t.x1 - self.h) - tol:
                    R = x
                    break
        return L, R

    def cell_y(self, t, x0, x1, cover=0.6):
        """x0~x1 폭을 덮는 가로 괘선 가운데 글자 바로 위·아래."""
        up = dn = None
        for y in self.hrules(x0, x1, cover):
            if y <= t.cy - 0.2 * t.h:
                up = y
            elif y >= t.cy + 0.2 * t.h:
                dn = y
                break
        return up, dn

    def hrules(self, x0, x1, cover):
        c = self.__dict__.setdefault("_hr", {})
        k = (round(x0), round(x1), cover)
        if k not in c:
            c[k] = self.lines.h_full(x0, x1, self.bounds[1], self.bounds[3], cover=cover)
        return c[k]


def sheet_leads(sheet):
    """그 장의 멀티리더들(글이나 화살표 끝이 장 안인 것). 읽은 적이 없는 자료면 None."""
    ml = getattr(sheet, "mleaders", None)
    if ml is None:
        from .dxf_source import MLEADERS
        ml = MLEADERS.get(getattr(sheet, "source", None))
    if ml is None:
        return None
    x0, y0, x1, y1 = getattr(sheet, "bounds", None) or (0, 0, sheet.width, sheet.height)
    return [m for m in ml if (m.get("text") or "").strip() and any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in [(m["x"], m["y"]), *(m.get("ends") or ())])]


def _rel(a, b):
    """'AW-1-1' 과 'AW-1' 처럼 주 번호가 같은 부호인가."""
    f = lambda c: re.match(r"([A-Z]+)-0*(\d+)", c.split("(")[0].upper())
    x, y = f(a), f(b)
    return bool(x and y and x.groups() == y.groups())


def _codes_in(s):
    out = []
    for m in _CODE_IN.finditer(s):
        t, n = (m.group(2), m.group(1)) if m.group(1) else (m.group(3), m.group(4))
        if t.upper() not in _CODE_STOP:
            out.append((m.span(), f"{t}-{n}".upper()))
    return out


_NOT_FOR = re.compile(r"제외|불포함|이외|(?<=[\dA-Z\s])외(?![가-힣])")
_REFER = re.compile(r"참조|참고|동일|같음|준함|SAME", re.I)
_OPENING = re.compile(r"[A-Z]{0,3}[WDG]|F?ST|SH|ABS")       # 창호 부호로 쓰는 종류 글자(유리 제품 번호 'HE-83' 과 가름)
_FOR = r"(?:용|만|에만|에\s*한\s*함|에\s*한|한정|적용|전용|해당)"


def _range(a, b):
    """부호 a 와 b 사이의 부호들(끝 b 포함). 'AW-51'~'AW-53', 'AW-51'~'AW-51B', 'AW-51A'~'AW-51C'. 아니면 []."""
    x, y = (re.fullmatch(r"([A-Z]+)-(\d+)([A-Z]?)", c or "") for c in (a, b))
    if not x or not y or x.group(1) != y.group(1):
        return []
    (t, n, u), (_, m, v) = x.groups(), y.groups()
    if n == m and v and u < v:
        return [f"{t}-{n}{chr(k)}" for k in range(ord(u) + 1 if u else 65, ord(v) + 1)]
    return [f"{t}-{k}" for k in range(int(n) + 1, int(m) + 1)] if not u and not v and int(n) < int(m) <= int(n) + 60 else []


def _codes_for(s, code, types, known=()):
    """적용 부호를 적은 도막('(AW-51, 51A용)', '(AW-51~53 만)')에 든 부호들. 두 번째부터 종류 글자를 줄여 적은 것도 편다."""
    out, typ = [], None
    p = 0
    for sp, c in _codes_in(s) + [((len(s), len(s)), None)]:
        if typ and not _FRAG.search(s) and not is_glass(s):      # 앞 부호 뒤에 종류 글자 없이 이어 적은 번호·범위
            gap = s[p:sp[0]]
            m = re.match(r"\s*[~∼-]\s*(\d{1,3}[A-Z]?)(?![\dA-Z])", gap)
            r = _range(out[-1], f"{typ}-{m.group(1)}") if m else []
            if r:
                out += r
                gap = gap[m.end():]
            elif c and re.fullmatch(r"\s*[~∼]\s*", gap):
                out += _range(out[-1], c)[:-1]
            for m in re.finditer(r"(?:^|[,·&/]|\s및|\s)\s*(\d{1,3}(?:-\d{1,2})?[A-Z]?)(?![\dA-Z.]|\s*(?:MM|T\b|㎜))", gap):
                out.append(f"{typ}-{m.group(1)}")
        if c:
            out.append(c)
            typ, p = c.split("-")[0], sp[1]
    if not out:                                   # 종류 글자 없이 번호만: '(51C용)'
        m = re.fullmatch(r"[(\[]?\s*(\d{1,3}(?:-\d{1,2})?[A-Z]?)\s*" + _FOR + r"\s*[)\]]?", s)
        c = f"{code.split('-')[0]}-{m.group(1)}" if m else ""
        if c in known or c and _rel(c, code):
            out = [c]
    if out and not re.sub(r"[A-Z]{1,4}\s*-\s*\d+[-\dA-Z]*|\d+[-\dA-Z]*\s*/\s*[A-Z]{1,4}|\d+[A-Z]?|[\s,·&/~∼()\[\]]|및|" + _FOR + "|" + _NOT_FOR.pattern, "", s) \
            and re.search(_FOR + "|" + _NOT_FOR.pattern, s):
        return [c for c in out if c.split("-")[0] in types or _OPENING.fullmatch(c.split("-")[0])]      # '(SSD-3용)': 이 장에 없는 종류의 부호라도 부호다
    return [c for c in out if c.split("-")[0] in types]


def _own_text(s, code, known):
    """다른 부호를 가리키는 글을 가른다. 반환 (남길 글 또는 None, 자기 부호를 콕 집은 글인가, 이 부호 것이 아닐 때 그 글이 가리키는 부호들).
    괄호에 부호가 든 글은 두 가지다. 괄호 안에 사양이 있으면('(2/AW 는 THK10 투명유리)') 그 괄호가 그 부호의 사양이고,
    부호와 '용·만·에 한함' 뿐이면('THK24 로이복층유리 (AW-51용)') 바로 앞의 글이 그 부호의 사양이다."""
    me = code.split("(")[0].upper()
    types = {re.sub(r"-.*", "", k) for k in known} | {re.sub(r"-.*", "", me)}      # 이 장에 없는 부호라도 같은 종류 글자('2/AW')면 부호다
    par = [(m.start(), m.end(), _codes_for(m.group(0), me, types, known)) for m in re.finditer(r"\([^()]*\)|\[[^\[\]]*\]", s)]
    par = [q for q in par if q[2]]
    inpar = lambda x: any(a <= x < b for a, b, _ in par)
    out_ = [(sp, c) for sp, c in _codes_in(s) if not inpar(sp[0]) and (c.split("-")[0] in types or _OPENING.fullmatch(c.split("-")[0]) and re.match(r"\s*" + _FOR, s[sp[1]:]))]
    if not par and not out_:
        return s, False, []
    # 글을 '/'·줄바꿈·쉼표로 나눈 도막. 부호 안의 '/' 와 괄호 안은 나누지 않고, 쉼표는 양쪽이 다 두께 있는 유리 글일 때만 나눈다
    deep, cut, d = [], [0], 0
    for ch in s:
        d += ch in "([" 
        deep.append(d)
        d -= ch in ")]" and d > 0
    spans = [sp for sp, _ in _codes_in(s)]
    for k, ch in enumerate(s):
        if ch in "/\n,;" and deep[k] == 0 and not any(a <= k < b for a, b in spans):
            if ch in "/\n" and not re.match(r"\d", s[k + 1:k + 2]) or all(is_glass(x) and _FRAG.search(x) for x in (s[cut[-1]:k], s[k + 1:])):
                cut.append(k + 1)
    seg = [[a, b] for a, b in zip(cut, cut[1:] + [len(s)])]
    has = lambda t: is_glass(t) or bool(_FRAG.search(t))
    only = lambda q: not has(s[q[0]:q[1]]) and any(q[0] <= a < q[1] for a, _, _ in par) and not any(q[0] <= sp[0] < q[1] for sp, _ in out_)
    if len(seg) > 1 and any(map(only, seg)):      # 적용 부호 괄호만 든 도막: 맨 앞이 그러면 뒤 글에, 아니면 앞 글에 붙인다
        fwd, k = only(seg[0]), 0
        while k < len(seg):
            if only(seg[k]) and (k + 1 < len(seg) if fwd else k > 0):
                j = k if fwd else k - 1
                seg[j][1] = seg[j + 1][1]
                del seg[j + 1]
                k = j
                if fwd:
                    k += 1
            else:
                k += 1
    for k in range(len(seg) - 1, 0, -1):          # 유리 글이 없는 도막('AW-51' / 'AW-52 : …')은 뒤 도막에 붙인다
        if not is_glass(s[seg[k - 1][0]:seg[k - 1][1]]) and not _FRAG.search(s[seg[k - 1][0]:seg[k - 1][1]]) and any(seg[k - 1][0] <= sp[0] < seg[k - 1][1] for sp, _ in out_):
            seg[k - 1][1] = seg[k][1]
            del seg[k]
    if len(seg) > 1 and not has(s[seg[-1][0]:seg[-1][1]]) and [seg[-1][0] <= sp[0] < seg[-1][1] for sp, _ in out_].count(True) and not any(sp[0] < seg[-1][0] for sp, _ in out_):
        seg[-2][1] = seg.pop()[1]                 # 글 끝에 따로 적은 부호('THK24 로이복층유리 / AW-3')는 앞 유리 글의 것
    mine, free, other = [], [], []
    for a, b in seg:
        p, rest, ahead = a, [], None
        cs = [c for sp, c in out_ if a <= sp[0] < b]
        ps = [q for q in par if a <= q[0] < b] + [(b, b, None)]
        for k, (x, y, c) in enumerate(ps):
            t = s[p:x]
            if ahead and has(t):                  # 바로 앞 괄호가 이 글의 적용 부호('(AW-51용) THK24 …')
                ahead[0].append((t, ahead[1]))
                t = ""
                ahead = None
            if c is None:
                rest.append((t, None))
                break
            body = s[x + 1:y - 1]
            bare = _codes_in(body)
            for sp, _ in reversed(bare):
                body = body[:sp[0]] + " " + body[sp[1]:]
            if _REFER.search(body):                # '(AW-5 참조)': 누구 것인지 말하는 괄호가 아니다
                rest.append((t, None))
            elif is_glass(body) or _FRAG.search(body):
                rest.append((t, None))
                (mine if me in c else other).append((s[x:y], c))
            else:
                neg = bool(_NOT_FOR.search(body))
                to = other if (me in c) == neg else free if neg else mine
                if not has(t) and has(s[y:ps[k + 1][0]]):
                    rest.append((t, None))
                    ahead = to, c
                else:
                    to.append((t, c))
            p = y
        t = " ".join(q for q, _ in rest).strip()
        if not t:
            continue
        if cs:
            neg = bool(_NOT_FOR.search(t))
            (free if neg and me not in cs else mine if (me in cs) != neg else other).append((t, cs))
        else:
            free.append((t, None))
    who = list(dict.fromkeys(c for _, cs in other for c in cs or ()))
    g = is_glass(s) or bool(_FRAG.search(s))       # 유리 글이면 유리·두께가 든 도막이 남아야 한다
    ok = lambda l: [t.strip() for t, _ in l if t.strip() and (not g or is_glass(t) or _FRAG.search(t))]
    if ok(mine):
        return " / ".join(ok(mine)), True, []
    if ok(free):
        return " / ".join(t.strip() for t, _ in free if t.strip()), False, []
    return None, False, who


class _ML:
    """멀티리더 하나(글과 화살표 끝들). 글자 자리는 점 하나다."""
    __slots__ = ("x0", "y0", "x1", "y1", "s", "raw", "h", "cx", "cy", "ends")

    def __init__(self, m, f, h):
        (x, y), self.ends = f((m["x"], m["y"])), [f(e) for e in m.get("ends") or ()]
        self.s, self.raw, self.h, self.cx, self.cy = norm(m["text"]), " ".join(_CTRL.sub("", m["text"]).split()), h, x, y
        self.x0, self.x1, self.y0, self.y1 = x, x, y - h / 2, y + h / 2


def _path(pg, t, reach=1.5):
    """글자 옆(또는 밑줄)에서 시작해 이어지는 선의 꺾인 점들 [(x, y, 거기서 끝나는가)]. 멀티리더는 화살표 끝들."""
    if isinstance(t, _ML):
        return [(x, y, True) for x, y in t.ends]
    memo = pg.__dict__.setdefault("_lp", {})
    if (id(t), reach) in memo:
        return memo[id(t), reach]
    h, ht = pg.h, max(t.h, 1e-6)
    st = []
    for x0, y0, x1, y1 in pg.sh.segments:
        for (ax, ay), (bx, by) in (((x0, y0), (x1, y1)), ((x1, y1), (x0, y0))):
            if abs(x0 - x1) + abs(y0 - y1) < 0.5 * ht:
                continue
            side = t.y0 - 0.4 * ht <= ay <= t.y1 + 0.6 * ht and (abs(ax - t.x0) <= reach * ht or abs(ax - t.x1) <= reach * ht)
            if side:
                st.append((ax, ay, bx, by))
    tol = 0.12 * ht
    done, n, out = set(), 0, []
    while st and n < 400:
        ax, ay, bx, by = st.pop()
        k = (round(ax, 1), round(ay, 1), round(bx, 1), round(by, 1))
        if k in done:
            continue
        done.add(k)
        n += 1
        ln = abs(ax - bx) + abs(ay - by)
        if ln > (250 if n == 1 and abs(ay - t.cy) <= 0.35 * ht and abs(by - ay) <= tol else 60) * ht:
            continue                              # 표 괘선·그림 외곽처럼 긴 선은 지시선이 아니다(글 한가운데 높이에서 옆으로 나간 첫 선만 길어도 된다)
        away = min(abs(bx - t.x0), abs(bx - t.x1)) > 0.5 * ht or by < t.y0 - 0.5 * ht or by > t.y1 + 0.5 * ht
        end = True
        for x0, y0, x1, y1 in pg.sh.segments:
            for (px, py), (qx, qy) in (((x0, y0), (x1, y1)), ((x1, y1), (x0, y0))):
                if abs(px - bx) <= tol and abs(py - by) <= tol:
                    st.append((px, py, qx, qy))
                    if abs(px - qx) + abs(py - qy) >= 0.5 * ht and abs(qx - ax) + abs(qy - ay) > 2 * tol:
                        end = False               # 화살촉(짧은 선)이 아닌 선이 더 이어짐
                    break
        if away and not (t.x0 <= bx <= t.x1 and t.y0 - ht * 0.6 <= by <= t.y1 + ht * 0.6):
            out.append((bx, by, end))
    memo[id(t), reach] = out
    return out


def _leader(pg, t, box, reach=1.5, tip=False):
    """지시선이 그림(box) 안에 닿는가. tip: 꺾인 점은 치지 않고 끝점만 본다."""
    return any(box[0] <= x <= box[2] and box[1] <= y <= box[3] and (end or not tip) for x, y, end in _path(pg, t, reach))


def _frame_box(pg, z, rg, it):
    """부호의 창틀 상자(바깥 창틀 선까지). 치수로 못 정하면 None."""
    if it is None or not it.width or not it.height:
        return None
    fs, _ = frames(pg, z, it.width, it.height, rg, any("글로 적힌 규격" in str(v) for v in getattr(it, "notes", None) or ()))
    if not fs:
        return None
    f = min(fs, key=_Frame.score)
    if any(n == 9 for n, _ in f.diffs()):         # 치수 끝에 창틀 선이 없는 상자는 창틀을 찾은 것이 아니다
        return None
    o = {k: 0 if v is None or abs(v) > TOL else v for k, v in f.off.items()}
    e = 15                                        # 창틀 선 위에 찍은 끝점의 여유(mm)
    return (f.l + (min(0, o["왼"]) - e) * f.sx, f.t + (min(0, o["위"]) - e) * f.sy, f.r + (max(0, o["오른"]) + e) * f.sx, f.b + (max(0, o["아래"]) + e) * f.sy)


class _Found:
    """부호 하나의 자기 칸에서 모은 유리 글."""

    def __init__(self):
        self.cell, self.lines, self.spec, self.lead, self.stray, self.far, self.mates, self.notes, self.via, self.why, self.own = None, [], [], [], [], [], [], [], None, "", False
        self.zone, self.took, self.reach = None, [], None      # took: 읽은 글자들(줄마다). reach: 사양 글이 이어지는 아래끝
        self.below = []                           # 부호 줄 옆에 유리 글이 있을 때, 그림 아래 사양 행의 유리 글
        self.over = []                            # 합쳐진 사양 행에서 그림 칸 오른끝을 넘어 적은, 자기 부호가 든 유리 글
        self.other, self.off, self.boxed = [], [], False      # 다른 부호 것으로 적힌 글, 지시선 끝이 창틀 밖인 글, 창틀을 재서 지시선을 봤는가


def _rowtop(pg, i):
    """부호 줄의 위끝: 부호 바로 위를 지나는 가로 괘선(부호 칸이 사양 행 여러 줄에 걸친 양식도 그 칸의 위끝), 없으면 부호 글자 위 반 글자."""
    q, h, best = pg.tags[i][1], pg.h, None
    for y, a, b in pg.lines.h:
        if y > q[1] + 0.2 * h:
            break
        if y >= q[1] - 8 * h and a <= q[0] + 0.2 * h and b >= q[2] - 0.2 * h:
            best = y
    return best if best is not None else q[1] - 0.5 * h


def _dims(pg, x0, x1, y0, y1):
    """범위 안 치수들의 (위끝, 아래끝)."""
    ys = []
    for d in getattr(pg.sh, "dims", None) or ():
        if x0 <= d["tx"] <= x1 and y0 <= d["ty"] <= y1:
            ys.append((min(d["ty"], d["span"][0]), max(d["ty"], d["span"][1])) if d["o"] == "v" else (d["ty"], d["ty"]))
    return sorted(ys)


class _Cell:
    """부호 하나의 세로 범위: 줄 위끝 top, 그림 [figt, figb], 다음 줄 앞 end, 건너뛴 같은 칸 부호 via, 그림 칸 안의 다른 부호 inner."""

    def __init__(self, pg, i, right):
        h = pg.h
        c, q, it = pg.tags[i]
        l, _, r0, rg, mates = pg.block[i]
        self.lay = lay = getattr(it, "layout", "") if it is not None else ""
        self.top, self.via, self.moved, self.inner, self.heads = _rowtop(pg, i), None, False, [], []
        own = it is not None and getattr(it, "p1_fig", None)
        R = min(right, max(r0, l + 4 * h))
        up = _dims(pg, rg[0] - h, rg[2] + h, rg[1], self.top) if lay == "above" else []
        end, self.next = pg.bounds[3], None
        cand = []
        for j, (c2, q2, it2) in enumerate(pg.tags):
            if j == i or j in mates or q2[1] < q[1] + 1.5 * h:
                continue
            x2 = (q2[0] + q2[2]) / 2
            l1, l2, r2, rg2 = pg.left[i], pg.left[j], pg.block[j][2], pg.block[j][3]
            if lay == "below" and rg[0] - 1.5 * h <= x2 <= rg[2] and q2[1] < rg[3]:
                if not own:
                    self.inner.append((q2, c2))   # 자기 그림 칸 안의 부호 글(참조 부호이거나 칸을 잘못 넓게 잡은 것)
                continue
            if l - h <= x2 < right - 0.3 * h or min(r0, r2) - max(l1, l2) > 0.5 * min(r0 - l1, r2 - l2):
                cand.append((q2[1], j))
        for y, j in sorted(cand):
            c2, q2, it2 = pg.tags[j]
            if lay == "above" and q2[1] - q[3] < 14 * h and self.via is None:
                btw = [t for t in pg.near(q[1] - 3 * h, q2[3]) if l - h <= t.cx < right]
                rg2 = pg.block[j][3]
                same_fig = rg2[0] - h <= (q[0] + q[2]) / 2 <= rg2[2] + h and rg2[1] - h <= (q[1] + q[3]) / 2 <= rg2[3] + h
                if same_fig and (_rel(c, c2) or any(_SAME.search(t.s) for t in btw)):
                    self.via = j                  # 같은 그림 칸 바로 아래의 머리 부호(AW-1-1 아래 AW-1, '재료동일')
                    continue
            end, self.next = min(end, max(min(_rowtop(pg, j), y - 0.3 * h), q[3])), j
            break
        ds = _dims(pg, l - h, R + 0.5 * h, q[3] + 0.5 * h, end)
        if lay == "below":                         # 그림 칸 안의 부호 위에서 그림이 한 벌 끝나고 그 아래에 딴 그림이 또 있으면 다음 줄의 칸이다
            for q2, c2 in sorted(self.inner):
                a, b = [d for d in ds if d[1] < q2[1]], [d for d in ds if d[0] > q2[3]]
                if any(d[1] - d[0] > h for d in a) and any(d[1] - d[0] > h for d in b) and not any(d[0] < q2[1] and d[1] > q2[3] for d in ds) \
                        and (c2.endswith("-?") or any(x[0] == c2 and x[1] is q2 and getattr(x[2], "layout", "") == "below" for x in pg.tags)):      # 그림이 부호 아래인 양식의 다음 줄 부호
                    end = min(end, q2[1] - 0.3 * h)
                    ds, self.inner, self.next = a, [x for x in self.inner if x[0][1] < end], -1
                    break
        if lay == "above" and not up and ds and self.via is None and rg[3] - rg[1] < 60 * h:
            # 부호 위에는 그림(치수)이 없고 부호 아래에 있다: 그림이 아래에 있는 양식으로 읽는다(그림 칸은 앞 읽기가 못 잡은 것)
            self.lay = lay = "below"
            self.moved = True
        if lay == "below":
            if self.next is None and not self.moved:   # 다음 부호 줄이 없으면 그림 칸의 치수에서 이어지는 데까지만
                keep, last = [], rg[3]
                for d in ds:
                    if d[0] <= last + 10 * h:
                        keep.append(d)
                        last = max(last, d[1])
                ds = keep
            if ds:
                self.figt, self.figb = min(d[0] for d in ds) - h, max(d[1] for d in ds) + 0.5 * h
            else:
                self.figt, self.figb = rg[1], rg[3]
            self.heads = [c2 for q2, c2 in self.inner if q2[1] < self.figt]
            self.inner = [q2 for q2, c2 in self.inner if q2[1] >= self.figt]
            low = [q2[1] - 0.3 * h for q2 in self.inner if q2[1] > self.figb]
            self.end, self.low = min([end] + low), self.figb
        else:
            self.figt, self.figb = (min(d[0] for d in up) - h if up else rg[1]), min(rg[3], self.top)
            ys = [a for a, _ in ds if a > q[3] + h]
            self.end, self.low = min([end] + ([min(ys) - 0.5 * h] if ys else [])), q[3]
        self.x0, self.x1 = (rg[0], rg[2]) if not self.moved else (l, R)
        self.figx = (self.x0, self.figt, self.x1, self.figb)

    def infig(self, t):
        return self.lay in ("above", "below") and self.x0 <= t.cx <= self.x1 and self.figt <= t.cy <= self.figb


def _row_strip(pg, t, rg, z):
    """그림 자리 안의 글이 표의 사양 행(칸의 왼끝에서 오른끝까지 가는 괘선 두 줄 사이, 치수 없음)에 들어 있는가."""
    if z.moved or z.lay != "below" or z.inner:
        return False
    h = pg.h
    up, dn = pg.cell_y(t, rg[0], rg[2], 0.95)
    if up is None or dn is None or dn - up > 6 * h or _dims(pg, rg[0], rg[2], up, dn):
        return False
    # 아래로도 치수·그림이 이어지면(층 바닥선 사이) 사양 행이 아니다
    return not any(a > dn for a, b in _dims(pg, rg[0] - h, rg[2] + h, rg[1], rg[3])) and any(
        b - a <= 6 * h for a, b in zip([dn], [y for y in pg.hrules(rg[0], rg[2], 0.95) if y > dn + 0.5 * h][:1]))


def find(pg, i, _depth=0, code=None):
    """부호 i 의 자기 칸 유리 글을 모은다. 그림 칸·부호의 폭에서 먼저 찾고, 없을 때만 그 오른쪽(다음 부호 앞)까지 본다."""
    l, right, r0, rg, mates = pg.block[i]
    f = _find(pg, i, min(right, r0 + 0.3 * pg.h), _depth, code)
    if not (f.lines or f.lead or f.stray or f.far or f.other or f.off) and right > r0 + pg.h:
        f = _find(pg, i, right, _depth, code)
    return f


def _find(pg, i, right, _depth, code=None):
    f, h = _Found(), pg.h
    c, q, it = pg.tags[i]
    c = code or c
    l, _, r0, rg, mates = pg.block[i]
    z = f.cell = _Cell(pg, i, right)
    top, low, end, via, infig = z.top, z.low, z.end, z.via, z.infig
    f.zone, f.mates, f.via = (l, top, right, end), [pg.tags[j][0] for j in mates] + z.heads, via
    known = {re.sub(r"\(.*", "", x[0]).upper() for x in pg.tags}
    # 사양 글이 끊기지 않고 이어지는 데까지(표 아래 표제란·주기는 다른 칸이다)
    def down(right):
        col = [t for t in pg.near(low - h, end) if l - h <= t.x0 < right - 0.3 * h]
        rules = [y for y in pg.hrules(l, min(right, max(r0, l + 6 * h)), 0.5) if low - h <= y <= end + h]
        reach = max(low, q[3]) + (2 * h if z.lay == "above" else 0)
        if z.lay == "below" and not z.inner and not z.moved:
            reach = max(reach, min(rg[3], end))   # 그림 칸 아래끝까지는 자기 칸
        for a, b in sorted([(t.y0, t.y1) for t in col] + [(y, y) for y in rules]):
            if a - reach > (14 if z.lay == "below" and z.next is not None else 9) * h:
                break
            reach = max(reach, b)
        return reach
    f.reach = reach = down(right)
    box = []                                      # 창틀 상자(지시선 글이 있을 때만 잰다)

    def lead(t, s):
        """그림 칸의 유리 글: 지시선 끝이 창틀 안(창틀 선 위까지)이면 이 창의 것, 창틀 밖이면 off, 지시선이 없으면 stray."""
        if not box:
            box.append(_frame_box(pg, z, rg, it))
            f.boxed = box[0] is not None
        if _leader(pg, t, box[0] or z.figx, tip=box[0] is not None):
            return f.lead
        return f.off if _path(pg, t) and (isinstance(t, _ML) or _leader(pg, t, z.figx)) else f.stray
    got, head = [], []
    edge = right - (1.5 * h if right - l > 6 * h else 0.3 * h)
    y00 = min(z.figt, top)
    for t in pg.notes:
        if l - 0.5 * h <= t.x0 < edge and y00 <= t.cy <= min(end, reach + h) and is_glass(t.s):
            f.notes.append(t.s)
    for t in pg.glass:
        if not (y00 <= t.cy <= end):
            continue
        mine = l - 0.5 * h <= t.x0 < edge
        L = R = None
        if not mine:
            L, R = pg.cell_x(t)
            if not (L is not None and R is not None and L <= l + 0.5 * h and R >= min(right, r0) - 0.5 * h and abs(t.cx - (L + R) / 2) <= 0.15 * (R - L)):
                continue                          # 옆 칸 글(여러 부호에 걸친 병합 칸의 가운데 글만 같이 쓴다)
            if any(-1.5 * h <= t.x0 - b2[0] < 3 * h for n2, b2 in enumerate(pg.block) if n2 != i and abs(pg.tags[n2][1][1] - q[1]) <= 3 * h) \
                    or any(u is not t and L <= u.x0 < R and abs(u.cy - t.cy) <= 0.6 * h for u in pg.glass):
                continue                          # 세로 괘선이 없는 표에서 옆 부호 자리에 적힌 글
        s, own, who = _own_text(t.s, c, known)
        if s is None or not is_glass(s):
            if who and mine:
                f.other.append((t, who))
            continue
        if infig(t) and not _row_strip(pg, t, rg, z):
            if any(b[1] < t.cy < b[1] + 16 * h and b[0] - 3 * h <= t.x0 <= b[0] + 30 * h for b in z.inner):
                continue                          # 그림 칸 안에 있는 다른 부호의 사양 글
            lead(t, s).append((t, s))
            continue
        if t.cy < top:
            continue
        if z.lay == "below" and t.cy < z.figt:
            head.append((t, s, own))              # 부호 줄 옆·바로 아래(그림 위)의 사양 글
            continue
        if t.cy > reach + h:
            f.far.append((t, s))
            continue
        got.append((t, s, own))
    for t in pg.leads or ():                       # 멀티리더 유리 글: 화살표 끝이 이 그림 칸에 있는 것만
        inside = lambda x, y: z.x0 <= x <= z.x1 and z.figt <= y <= z.figb
        if not is_glass(t.s) or z.lay not in ("above", "below") or not (any(inside(*e) for e in t.ends) or not t.ends and inside(t.cx, t.cy)):
            continue
        s, own, who = _own_text(t.s, c, known)
        if s is None or not is_glass(s):
            f.other += [(t, who)] if who else []
            continue
        lead(t, s).append((t, s))
    if pg.open[i] and z.lay == "below":            # 그림 칸을 나눈 괘선이 사양 행까지 오지 않는 표: 그 행의 오른쪽에 적은 글은 자기 부호를 적은 것만 자기 것이다
        a, b = pg.open[i]
        deep = down(b)
        for t in pg.glass:
            if a - 0.3 * h <= t.x0 < b - 0.3 * h and low < t.cy <= min(end, deep + h) and not any(a - 0.5 * h <= x <= t.x0 + 0.3 * h and p <= t.cy <= e for x, p, e in pg.lines.v):
                s, own, _ = _own_text(t.s, c, known)
                if own and s and is_glass(s):
                    f.over.append((t, s))
        if f.over and not (got or head or f.lead or f.stray or f.off):
            got, f.reach = [(t, s, True) for t, s in f.over], deep
    if head:
        f.below = [(t, s) for t, s, _ in got]
        got = head
    if any(o for _, _, o in got):
        got = [g for g in got if g[2]]
        f.own = True
    f.spec = got
    take = {}
    for t, s, own in got:
        take[id(t)] = (t, s)
        if own:
            continue
        L, R = pg.cell_x(t)
        x0 = max(L if L is not None else l - 0.5 * h, l - 0.5 * h) if t.x0 >= l - 0.5 * h else L
        x1 = min(R if R is not None else right, right) if t.x0 < right else R
        up, dn = pg.cell_y(t, x0, min(x1, x0 + 40 * h))
        if up is None or dn is None or dn - up > 12 * h:
            up, dn = t.y0 - 2.2 * t.h, t.y1 + 2.2 * t.h
        for u in pg.near(up, dn):
            if id(u) in take or not (x0 - 0.3 * h <= u.x0 < min(x1, edge)) or infig(u) or u.cy < top:
                continue
            if is_glass(u.s):
                continue                          # 다른 유리 글은 위에서 따로 걸렀다
            if _FRAG.search(u.s) and not _METAL.search(u.s) and not re.search(r"[X×*]\s*\d|\d{4}|\d,\d{3}", u.s) \
                    or re.fullmatch(r"\(?\s*" + _ROLEW + r"(?:\s*[,/+&·]?\s*" + _ROLEW + r"){0,5}\s*[:)]\s*", u.s, re.I) or re.search(r"\+", u.s) and re.search(r"\d", u.s):
                take[id(u)] = (u, u.s)
    rows = []
    for t, s in sorted(take.values(), key=lambda g: (g[0].cy, g[0].x0)):
        for w in rows:
            if abs(w[0] - t.cy) <= 0.5 * t.h:
                w[1].append((t.x0, s, t))
                break
        else:
            rows.append((t.cy, [(t.x0, s, t)]))
    f.lines = [" ".join(q[1] for q in sorted(w[1], key=lambda q: q[:2])) for w in rows]
    f.took = [[q[2] for q in sorted(w[1], key=lambda q: q[:2])] for w in rows]
    if not f.lines and via is not None and _depth < 2:
        g = find(pg, via, _depth + 1, c)
        g.via, g.mates, g.lead, g.stray, g.off, g.boxed = via, [pg.tags[via][0]] + g.mates, f.lead, f.stray, f.off, f.boxed
        g.other = f.other + g.other
        return g
    return f


def _split_by_figure(pg, f):
    """사양 행의 유리 글을 그 사이에 낀 그림(치수 셋 이상)으로 나눈 묶음 [[글, …], …]."""
    sp = sorted(f.spec, key=lambda q: q[0].cy)
    if len(sp) < 2 or not f.zone:
        return [[q[1] for q in sp]]
    ds = [d for d in getattr(pg.sh, "dims", None) or () if f.zone[0] <= d["tx"] <= f.zone[2]]
    out = [[sp[0][1]]]
    for a, b in zip(sp, sp[1:]):
        if sum(1 for d in ds if a[0].cy + 2 * pg.h < d["ty"] < b[0].cy - 2 * pg.h) >= 3:
            out.append([])
        out[-1].append(b[1])
    return out


def _joined(f, units):
    """부호 줄 옆의 글과 그림 아래 사양 행의 글(또는 그림 칸의 글)이 서로 다른 유리를 말할 때, 글마다 역할(OPEN·FIX·문 …)이 적혀 있고
    두 쪽의 역할이 겹치지 않으면 한 창의 여러 유리로 묶어 읽은 결과. 아니면 None."""
    more = [s for _, s in f.below + f.lead + f.stray]
    q = name_of(more)
    ra, rb = ({_role_name(r) if r else None for r in (u.role or _suffix_role(u) for u in us)} for us in (units, q["units"]))
    if not ra or not rb or None in ra | rb or ra & rb:
        return None
    r = name_of(f.lines + more)
    return r if r["label"] else None


def _verbatim(pg, out, rows):
    """읽은 글자들을 도면 글 그대로(적용 부호 괄호까지) 적고, 첫 글자의 자리(도면 좌표)를 남긴다. rows = [글자 | [글자, …]]."""
    rows = [w if isinstance(w, list) else [w] for w in rows if w]
    out["text"] = " / ".join(dict.fromkeys(" ".join(t.raw for t in w) for w in rows))
    if rows:
        t = rows[0][0]
        out["at"] = (t.cy, -t.cx) if pg.rot else (t.cx, t.cy)
    return out


def read(pg, it, code=None):
    """유리 종류만 읽는다 → {"text", "label", "layers", "why", "flags", "src", "at"}"""
    p = getattr(it, "mini_parent", None)
    if p:                                         # 칸 안 작은 표의 변형 부호: 부모 부호의 사양 행을 따른다
        o = next((x for x in pg.items if x.code == (p if isinstance(p, str) else getattr(p, "code", None)) and x is not it), None)
        if o is not None:
            r = read(pg, o, it.code)
            r["src"] = f"{o.code} 와 같은 칸"
            return r
    k = next((n for n, x in enumerate(pg.tags) if x[2] is it), None)
    if k is None:
        return {"text": "", "label": None, "layers": 1, "why": "부호 자리를 못 찾음", "flags": [], "src": "", "at": None}
    f = find(pg, k, 0, code)
    src, lines = "사양 행", f.lines
    out = _verbatim(pg, {"text": "", "label": None, "layers": 1, "why": "", "flags": [], "src": src, "found": f, "at": None}, f.took)
    if not lines:
        if f.stray:
            _verbatim(pg, out, [t for t, _ in f.stray])
            out["why"] = f"그림 칸에 유리 글({out['text'][:40]})이 있으나 지시선이 없어 이 부호의 것인지 모름"
            return out
        if f.lead:
            lines = [s for _, s in f.lead]
            out["src"] = "그림 지시선"
            _verbatim(pg, out, [t for t, _ in f.lead])
        elif f.far:
            _verbatim(pg, out, [t for t, _ in f.far])
            out["why"] = f"유리 글({out['text'][:40]})이 이 부호의 칸에서 떨어져 있음"
            return out
        elif f.off:
            _verbatim(pg, out, [t for t, _ in f.off])
            out["why"] = f"그림 칸 유리 글({out['text'][:40]})의 지시선 끝이 창틀 밖이라 이 창의 유리인지 모름"
            return out
        elif f.other:
            _verbatim(pg, out, [t for t, _ in f.other])
            out["why"] = f"칸의 유리 글({out['text'][:60]})이 다른 부호({', '.join(dict.fromkeys(c for _, w in f.other for c in w))}) 것으로 적혀 있음"
            return out
        else:
            out["why"] = "이 부호의 칸으로 본 자리에서 유리 글을 못 찾음"
            return out
    r = name_of(lines)
    out["layers"], out["flags"], out["units"] = r["layers"], list(r["flags"]), r["units"]
    if r["label"] is None:
        out["why"] = r["why"]
        return out
    if lines is f.lines:                          # 사양 글과 사양 글 사이에 치수 달린 그림이 또 있음: 다른 부호가 다음 줄로 이어 그린 그림일 수 있다
        parts = _split_by_figure(pg, f)
        labs = list(dict.fromkeys(name_of(q)["label"] for q in parts))
        if len(labs) > 1:
            out["why"] = "아래쪽에 부호 없는 그림과 다른 유리 글이 더 있음(" + " / ".join(str(v) for v in labs) + ") — 어느 부호의 것인지 모름"
            return out
    if lines is f.lines:
        for t, s in f.below + f.lead + f.stray + f.off:
            q = name_of([s])
            if q["label"] != r["label"]:
                j = None if f.off else _joined(f, r["units"])
                if j is None:
                    where = "그림 아래 사양 행" if (t, s) in f.below else "그림 칸"
                    out["why"] = f"{'부호 줄 옆 유리 글' if f.below else '사양 행'}({r['label']})과 {where}의 유리 글({s[:40]})이 다름"
                    return out
                out["layers"], out["flags"], out["units"] = j["layers"], list(j["flags"]), j["units"]
                _verbatim(pg, out, f.took + [x for x, _ in f.below + f.lead + f.stray])
                r = j
                break
        for t, s in f.over:
            if s not in lines and name_of([s])["label"] != r["label"]:
                out["why"] = f"사양 행({r['label']})과 합쳐진 사양 행에 이 부호를 적은 글({t.raw[:40]})이 다름"
                return out
        for s in f.notes:                         # 칸 안의 주기('※ …', '2. …')가 다른 유리를 말하면 확정하지 않는다
            q = name_of([_LEAD_NO.sub("", norm(s))])
            if q["label"] and re.match(r"[\d.]+T|두께혼합", q["label"]) and set(re.findall(r"[\d.]+T", q["label"])) != set(re.findall(r"[\d.]+T", r["label"])):
                out["why"] = f"사양 행({r['label']})과 칸 안 주기({s[:40]})가 다름"
                return out
    elif r["label"].startswith("두께혼합"):
        out["why"] = "그림 지시선 유리 글이 여러 종류라 어느 자리가 어느 유리인지 모름(" + " / ".join(dict.fromkeys(lines))[:80] + ")"
        return out
    if (f.mates or f.via is not None) and not f.own and r["label"].startswith("두께혼합"):
        out["why"] = f"한 칸에 부호 여럿({', '.join(f.mates[:3])})이고 유리 글이 여러 종류"
        return out
    out["label"] = r["label"]
    return out


# ---------------------------------------------------------------------------------------------------------------- 범위 확인
def _spans(dims, axis, want, tol):
    """값이 want 인 치수(또는 빈틈없이 이어진 부분 치수의 합)의 구간 목록 [(앞, 뒤, 이은 수)]. 자리 단위는 장의 좌표."""
    ds = []
    for d in dims:
        if d["o"] == axis and d["val"] > 0:
            a, b = sorted(d["span"])
            ds.append((d["ty"] if axis == "h" else d["tx"], a, b, d["val"]))
    one = {(a, b, 1) for _, a, b, v in ds if abs(v - want) <= 1.5}
    ds = sorted(set(ds))
    rows = []
    for d in sorted(ds):
        if rows and abs(rows[-1][-1][0] - d[0]) <= tol:
            rows[-1].append(d)
        else:
            rows.append([d])
    res = set()
    for row in rows + [ds]:                        # 한 치수 줄에서 먼저, 없으면 줄을 넘어서(엇갈려 적은 치수)
        if row is ds and (res or one):
            break
        r = sorted({(a, b, v) for _, a, b, v in row})
        for i, (a, b, v) in enumerate(r):
            stack = [(b, v, 1)]
            while stack:
                e, s, n = stack.pop()
                if n > 1 and abs(s - want) <= 2:
                    res.add((a, e, n))
                    continue
                if s > want + 2 or n > 40:
                    continue
                stack += [(b2, s + v2, n + 1) for a2, b2, v2 in r if abs(a2 - e) <= tol * 0.5 and b2 > e]
    return sorted(one | {q for q in res if not any(abs(q[0] - o[0]) <= tol and abs(q[1] - o[1]) <= tol for o in one)})


def _gaps(iv, a, b):
    """[a, b] 에서 구간들 iv 가 덮지 못한 곳."""
    out, p = [], a
    for x, y in sorted(iv):
        if x > p:
            out.append((p, min(x, b)))
        p = max(p, y)
        if p >= b:
            break
    if p < b:
        out.append((p, b))
    return [(x, y) for x, y in out if y > x]


def _cut(ln, lo, hi):
    """자리 순으로 줄 세운 선 목록에서 자리가 lo~hi 인 것(선이 많은 장에서 전부 훑지 않게)"""
    return ln[bisect_left(ln, (lo,)):bisect_left(ln, (hi, float("inf"), float("inf")))]


TOL = 60          # 창틀 선과 치수 끝의 차이·빈 구간을 같은 자리로 보는 한계(mm). 자료 5천여 부호에서 차이는 거의 모두 0~2, 창틀 두께만큼 들어간 것이 20~50 이고 그 위는 100 이상


class _Frame:
    """창틀 상자 하나: 치수 끝(l, t, r, b)과 배율(장 좌표 / mm), 네 변에서 잰 차이(mm)."""

    refit = None              # 치수 끝과 창틀이 어긋났을 때 창틀과 맞는 다른 상자(_refit)
    skip = frozenset()        # 창틀이 아닌 것으로 치고 다시 볼 가로선(_long)

    def __init__(self, pg, xs, ys, w, hgt, how=""):
        self.l, self.r, self.t, self.b = xs[0], xs[1], ys[0], ys[1]
        self.sx, self.sy = (self.r - self.l) / w, (self.b - self.t) / hgt
        self.w, self.h, self.how = w, hgt, how
        self.off, self.gap, self.over, self.void = {}, {}, {}, {}
        for side, ax in (("왼", 0), ("오른", 0), ("위", 1), ("아래", 1)):
            pos, s = (self.l if side == "왼" else self.r, self.sx) if not ax else (self.t if side == "위" else self.b, self.sy)
            ln = pg.lines.h if ax else pg.lines.v
            self._edge(side, pos, s, [q for q in _cut(ln, pos - 650 * s, pos + 650 * s) if abs(q[0] - pos) <= 600 * s], *((self.l, self.r, self.sx) if ax else (self.t, self.b, self.sy)))
        self._overrun(pg)

    def _edge(self, side, pos, s, ln, a, b, s2):
        """변에서 가장 가까운(절반 넘게 덮는) 창틀 선까지의 거리 off, 그 둘레(±150mm) 선이 못 덮은 구간 gap(mm)."""
        best = None
        for x in sorted({x for x, _, _ in ln}, key=lambda x: abs(x - pos)):
            if sum(q - p for p, q in _gaps([(p, q) for x2, p, q in _cut(ln, x - 3 * s, x + 3 * s) if abs(x2 - x) <= 2 * s], a, b)) <= 0.5 * (b - a):
                best = x
                break
        self.off[side] = None if best is None else (best - pos) / s
        near = [(p, q) for x, p, q in ln if abs(x - pos) <= 150 * s]
        self.gap[side] = [((p - a) / s2, (q - a) / s2) for p, q in _gaps(near, a, b)]
        # 창틀은 두 줄로 그린다. 바깥선은 치수 보조선·층 바닥선이 덮어 줄 수 있으므로, 안쪽 줄이 한쪽 모서리에서만 길게 비어 있는지도 본다
        sg = 1 if side in ("왼", "위") else -1
        inn = [(p, q) for x, p, q in ln if 12 * s <= sg * (x - pos) <= 130 * s and q > a and p < b]
        g = [((p - a) / s2, (q - a) / s2) for p, q in _gaps(inn, a, b)]
        full = (b - a) / s2
        self.void[side] = [max((q - p for p, q in g if p < 1), default=0), max((q - p for p, q in g if q > full - 1), default=0)] if sum(q - p for p, q in g) < 0.9 * full else [0, 0]

    def _overrun(self, pg):
        """양옆(위아래) 창틀 선이 치수 끝을 똑같이 지나쳐 가서 거기서 가로(세로) 창틀 선으로 닫히면 그 길이(mm)."""
        for side, end, s, ln, cross, p0, p1, sc in (("위", self.t, self.sy, pg.lines.v, pg.lines.h, self.l, self.r, self.sx), ("아래", self.b, self.sy, pg.lines.v, pg.lines.h, self.l, self.r, self.sx),
                                                   ("왼", self.l, self.sx, pg.lines.h, pg.lines.v, self.t, self.b, self.sy), ("오른", self.r, self.sx, pg.lines.h, pg.lines.v, self.t, self.b, self.sy)):
            sg = -1 if side in ("위", "왼") else 1
            ends = []
            for pos in (p0, p1):
                e = {round((q if sg > 0 else p), 2) for x, p, q in _cut(ln, pos - 2 * TOL * sc, pos + 2 * TOL * sc) if abs(x - pos) <= TOL * sc and p < end - 0.5 * TOL * s * (sg < 0) and q > end + 0.5 * TOL * s * (sg > 0) and p <= end + s and q >= end - s
                     and TOL * s < sg * ((q if sg > 0 else p) - end) <= 0.5 * (abs(self.b - self.t) if side in ("위", "아래") else abs(self.r - self.l))}
                ends.append(e)
            other = sorted(ends[1])
            both = [a for a in ends[0] if any(abs(a - b) <= 3 * s for b in other[bisect_left(other, a - 4 * s):bisect_right(other, a + 4 * s)])]
            for a in both:
                # 끝을 닫는 선: 폭의 9할 넘게 덮되 창틀 밖으로 길게 나가지 않는 것(층 바닥선·표 괘선이 아님)
                iv = [(p, q) for y, p, q in _cut(cross, a - 6 * s, a + 6 * s) if abs(y - a) <= 5 * s]
                if any(p < p0 - 200 * sc or q > p1 + 200 * sc for p, q in iv):
                    continue
                # 창틀은 두 줄로 그린다: 닫는 선 바로 안쪽(15~110mm)에 나란한 선이 하나 더 있어야 창틀(치수 보조선·개구부 선은 한 줄)
                inn = [(p, q) for y, p, q in _cut(cross, a - 120 * s, a + 120 * s) if 15 * s <= sg * (a - y) <= 110 * s]
                if sum(q - p for p, q in _gaps(iv, p0, p1)) <= 0.1 * (p1 - p0) and sum(q - p for p, q in _gaps(inn, p0, p1)) <= 0.25 * (p1 - p0):
                    self.over[side] = max(self.over.get(side, 0), abs(a - end) / s)

    def diffs(self):
        """치수 끝과 창틀 선이 어긋나거나 빈 자리의 글 목록."""
        out = []
        for side in ("왼", "오른", "위", "아래"):
            nm = side + ("쪽" if side in ("왼", "오른") else "")
            v, full = self.off[side], self.h if side in ("왼", "오른") else self.w
            g = [(a, b) for a, b in self.gap[side] if b - a > TOL]
            if v is None or sum(b - a for a, b in g) > 0.9 * full:
                out.append((9, f"{nm} 치수 끝에 창틀 선이 없음"))
            elif abs(v) > TOL:
                out.append((2, f"{nm} 창틀 선이 치수 끝에서 {abs(v):.0f}mm 떨어져 있음"))
            elif g:
                a, b = max(g, key=lambda q: q[1] - q[0])
                out.append((3, f"{nm} 창틀 선이 {b - a:.0f}mm 비어 있음({'모서리' if a < 1 or b > full - 1 else '가운데'})"))
            if side in self.over:
                out.append((1, f"창틀이 {nm} 치수 끝을 {self.over[side]:.0f}mm 지나감"))
        # 계단·경사 모양: 한 모서리에서 만나는 두 변의 안쪽 줄이 함께 비어 있다(바깥은 치수 보조선이 덮고 있어도)
        for v, i, h, j in (("왼", 0, "위", 0), ("오른", 0, "위", 1), ("왼", 1, "아래", 0), ("오른", 1, "아래", 1)):
            a, b = self.void[v][i], self.void[h][j]
            if a > 300 and b > 300:
                out.append((4, f"{v}쪽 {h} 모서리에 창틀이 없음(세로 {a:.0f}·가로 {b:.0f}mm)"))
            elif a > 300:                          # 문 아래에는 가로틀이 없어도 되지만 양옆 세로틀은 끝까지 있어야 한다
                out.append((4, f"{v}쪽 {h}에 세로틀이 없음({a:.0f}mm)"))
        return out

    def score(self):
        return sum(600 if v is None else abs(v) for v in self.off.values()) + sum(b - a for g in self.gap.values() for a, b in g)


def _runs(ln, lo, hi, want, tol, gap):
    """자리가 lo~hi 인 선을 이어 붙인 덩어리 가운데 길이가 want±tol 인 것 [(앞, 뒤)]."""
    iv = sorted((p, q) for x, p, q in ln if lo <= x <= hi)
    out, cur = [], None
    for p, q in iv:
        if cur and p <= cur[1] + gap:
            cur[1] = max(cur[1], q)
        else:
            cur = [p, q]
            out.append(cur)
    return [(p, q) for p, q in out if abs((q - p) - want) <= tol] + [(p, q) for p, q, in {(p, q) for x, p, q in ln if lo <= x <= hi} if abs((q - p) - want) <= tol]


def frames(pg, cell, w, hgt, rg, texted=False):
    """폭·높이 치수로 정한 창틀 상자 후보. 한쪽 치수만 있으면 다른 쪽은 창틀 선의 길이가 그 값과 같을 때만 받는다."""
    h = pg.h
    x0, x1 = min(rg[0], cell.x0), max(rg[2], cell.x1)
    y0, y1 = min(rg[1], cell.figt), max(rg[3], cell.figb)
    m, n = max(4 * h, 0.35 * (x1 - x0)), max(8 * h, 0.15 * (y1 - y0))
    ds = [d for d in getattr(pg.sh, "dims", None) or () if x0 - m <= d["tx"] <= x1 + m and y0 - n <= d["ty"] <= y1 + n and d["val"] > 0]
    if ds:                                         # 그림 칸을 그림보다 좁게 잡은 부호: 창 폭·높이만큼 더 넓게 본다
        sc = statistics.median([abs(d["span"][1] - d["span"][0]) / d["val"] for d in ds])
        m, n = max(m, 0.7 * w * sc), max(n, 0.7 * hgt * sc)
        ds = [d for d in pg.sh.dims if x0 - m <= d["tx"] <= x1 + m and y0 - n <= d["ty"] <= y1 + n and d["val"] > 0]
    if not ds:
        return None, "그림에 치수가 없음"
    sc = statistics.median([abs(d["span"][1] - d["span"][0]) / d["val"] for d in ds])
    ok = lambda a, b, lo, hi: lo - h <= (a + b) / 2 <= hi + h
    how = ""
    X = [q for q in _spans(ds, "h", w, 20 * sc) if ok(q[0], q[1], x0, x1)]
    Y = [q for q in _spans(ds, "v", hgt, 20 * sc) if ok(q[0], q[1], y0, y1)]
    if X and not Y:
        for x in X:
            a, b = (_runs(pg.lines.v, p - TOL * sc, p + TOL * sc, hgt * sc, TOL * sc, 5 * sc) for p in x[:2])
            Y += [q for q in a if ok(q[0], q[1], y0, y1) and any(abs(q[0] - r[0]) <= 5 * sc and abs(q[1] - r[1]) <= 5 * sc for r in b)]
        how = "높이 치수선 없이 양옆 창틀 선의 길이로 봄"
    elif Y and not X:
        for y in Y:
            a, b = (_runs(pg.lines.h, p - TOL * sc, p + TOL * sc, w * sc, TOL * sc, 5 * sc) for p in y[:2])
            X += [q for q in a if ok(q[0], q[1], x0, x1) and any(abs(q[0] - r[0]) <= 5 * sc and abs(q[1] - r[1]) <= 5 * sc for r in b)]
        how = "폭 치수선 없이 위아래 창틀 선의 길이로 봄"
    if (not X or not Y) and texted:                # 크기가 글로 적힌 부호: 그림의 바깥 치수로 모양만 본다
        big = lambda o, lo, hi: max(([*sorted(d["span"]), d["val"]] for d in ds if d["o"] == o and ok(*d["span"], lo, hi)), key=lambda q: q[2], default=None)
        a, b = big("h", x0, x1), big("v", y0, y1)
        if a and b:
            f = _Frame(pg, a[:2], b[:2], a[2], b[2], f"크기는 글로 적힌 {_num(w)}×{_num(hgt)}, 그림 치수는 {_num(a[2])}×{_num(b[2])}")
            return [f], ""
    if not X or not Y:
        return None, f"{'폭 ' + _num(w) if not X else ''}{'·' if not X and not Y else ''}{'높이 ' + _num(hgt) if not Y else ''} 치수선을 그림에서 못 찾음"
    cx, cy = (rg[0] + rg[2]) / 2, (rg[1] + rg[3]) / 2
    X.sort(key=lambda q: abs((q[0] + q[1]) / 2 - cx))
    Y.sort(key=lambda q: abs((q[0] + q[1]) / 2 - cy))
    return [_Frame(pg, x, y, w, hgt, how) for x in X[:6] for y in Y[:6]], ""


MARK = re.compile(r"^(?:F|FIX|F\.|FIX\.|F\s*I\s*X|고정|고정창|G\s*-?\s*\d{0,2}|P/?J|PJ창|OPEN|S/?L)$", re.I)
FIX = re.compile(r"^(?:F|FIX|F\.|FIX\.|F\s*I\s*X|고정|고정창)$", re.I)
OTHER = re.compile(r"BACK\s*-?\s*PAINT|백\s*페인트|스팬드[럴렐]|SPANDREL|판\s*넬|패\s*널|PANN?EL|그\s*릴|GRILLE?|루\s*버|LOUV[ER]+|갤러리|GALLERY|석\s*재|화강석|벽돌", re.I)
_TRIM = re.compile(r"랩핑|내부\s*무늬|창틀|프레임|FRAME|\bBAR\b|도장|코팅|보강|마감\s*$|방충망", re.I)      # 창틀 마감 글(다른 재료로 채운 칸이 아님)
_VENT = re.compile(r"배연|유효\s*면적|환기|방충망|개폐|개방|진입")
MISS = 0.25        # 표시 없는 칸이 이 비율 이하일 때만 '칸마다 표시하는 그림에서 빠진 칸' 으로 본다(표시를 드문드문 하는 그림은 견줄 수 없음)
BAND_MIN = 200     # 이보다 낮은 띠는 창틀(가로틀)로 본다


def _beyond(pg, f):
    """창틀이 치수 끝 밖으로 이어지는 변 이름들. 두 줄로 그린 창틀 둘 이상이 끝선을 안팎으로 400mm 씩 지나가고, 밖에도 두 줄로 그린 가로(세로)틀이 있을 때
    (치수 보조선은 한 줄이고 밖에 틀이 없다). 층마다 이어진 창의 한 층, 부호 둘이 나눠 쓰는 큰 창의 한쪽만 크기로 잡힌 그림."""
    out = []
    for side, end, s, ln, cross, p0, p1, sc in (("위", f.t, f.sy, pg.lines.v, pg.lines.h, f.l, f.r, f.sx), ("아래", f.b, f.sy, pg.lines.v, pg.lines.h, f.l, f.r, f.sx),
                                               ("왼쪽", f.l, f.sx, pg.lines.h, pg.lines.v, f.t, f.b, f.sy), ("오른쪽", f.r, f.sx, pg.lines.h, pg.lines.v, f.t, f.b, f.sy)):
        sg = -1 if side in ("위", "왼쪽") else 1
        o0, o1 = sorted((end + sg * TOL * s, end + sg * 400 * s))
        i0, i1 = sorted((end - sg * TOL * s, end - sg * 400 * s))
        by = defaultdict(list)
        for x, p, q in ln:
            if p0 - TOL * sc <= x <= p1 + TOL * sc and q > min(i0, o0) and p < max(i1, o1):
                by[round(x / sc / 2)].append((x, p, q))
        ok = sorted(v[0][0] for v in by.values() if all(sum(b - a for a, b in _gaps([(p, q) for _, p, q in v], *r)) <= 20 * s for r in ((o0, o1), (i0, i1))))
        bars = []
        for a, b in zip(ok, ok[1:]):
            if 15 * sc <= b - a <= 150 * sc and (not bars or a - bars[-1] > 300 * sc):
                bars.append(a)
        if len(bars) < 2:
            continue
        by = defaultdict(list)
        for y, p, q in cross:
            if TOL * s < sg * (y - end) <= 5000 * s and q > bars[0] and p < bars[-1]:
                by[round(y / s / 2)].append((y, p, q))
        ys = sorted(v[0][0] for v in by.values() if sum(b - a for a, b in _gaps([(p, q) for _, p, q in v], bars[0], bars[-1])) <= 0.3 * (bars[-1] - bars[0]))
        if any(15 * s <= b - a <= 150 * s for a, b in zip(ys, ys[1:])):
            out.append(side)
    return out


def _shortened(pg, f):
    """창틀 전체를 재는 치수에서 창틀 밖 구간의 치수를 뺀 값이 폭·높이보다 훨씬 크면 그 전체 치수(중간을 끊어 줄여 그린 그림).
    창 아래(바닥까지) 구간만 줄여 그린 것은 창 크기와 상관없으므로, 그 구간의 치수를 못 찾으면 판단하지 않는다."""
    ds = [(*sorted(d["span"]), d["val"], d["o"], d["tx"], d["ty"]) for d in getattr(pg.sh, "dims", None) or ()]
    for a, b, v, o, tx, ty in ds:
        lo, hi, s, m, p, q, sc, full = (f.l, f.r, f.sx, ty, f.t, f.b, f.sy, f.w) if o == "h" else (f.t, f.b, f.sy, tx, f.l, f.r, f.sx, f.h)
        if not (a <= lo + TOL * s and b >= hi - TOL * s and p - 4000 * sc <= m <= q + 4000 * sc and v > 1.05 * full):
            continue
        rest = v
        for e0, e1 in ((a, lo), (hi, b)):
            if e1 - e0 > TOL * s:
                w = [c[2] for c in ds if c[3] == o and abs(c[0] - e0) <= 5 * s and abs(c[1] - e1) <= 5 * s and abs((c[5] if o == "h" else c[4]) - m) <= 4000 * sc]
                rest = rest - w[0] if w and rest is not None else None
        if rest is not None and rest > 1.05 * full and rest - full > 100:
            return v
    return None


def _partof(pg, f):
    """폭(높이)이 더 큰 전체 치수의 한 부분이고 바로 옆 부분 치수 자리에도 같은 높이(폭)로 닫힌 두 줄 창틀이 있으면 그 전체 치수. 창 하나를 여러 치수로 나눠 잰 그림에서
    한 부분만 크기로 잡힌 것(24,510 = 4,480 + 8,400 + 11,630). 옆 부분에 다른 부호가 적혀 있으면 그 부호의 창으로 보고 넘어간다."""
    ds = [(*sorted(d["span"]), d["val"], d["o"], d["tx"], d["ty"]) for d in getattr(pg.sh, "dims", None) or () if d["val"] > 0]
    for o, lo, hi, s, p, q, sc, full in (("h", f.l, f.r, f.sx, f.t, f.b, f.sy, f.w), ("v", f.t, f.b, f.sy, f.l, f.r, f.sx, f.h)):
        near = [c for c in ds if c[3] == o and p - 4000 * sc <= (c[5] if o == "h" else c[4]) <= q + 4000 * sc]
        for a, b, v, *_ in near:
            if not (a <= lo + TOL * s and b >= hi - TOL * s and v > 1.05 * full):
                continue
            for x0, x1, w in {(c[0], c[1], c[2]) for c in near if c[2] >= 300 and (abs(c[1] - lo) <= 5 * s and c[0] >= a - 5 * s or abs(c[0] - hi) <= 5 * s and c[1] <= b + 5 * s)}:
                if any(x0 <= ((t[0] + t[2]) / 2 if o == "h" else (t[1] + t[3]) / 2) <= x1 for _, t, _ in pg.tags):
                    continue
                g = _Frame(pg, (x0, x1), (f.t, f.b), w, f.h) if o == "h" else _Frame(pg, (f.l, f.r), (x0, x1), f.w, w)
                if not g.diffs() and not _single(pg, g):
                    return v
    return None


def _single(pg, f):
    """네 변 어디에도 안쪽 줄(12~250mm)이 없는 상자 — 창틀이 아니라 기준선·층 바닥선으로 된 상자일 수 있다."""
    for ln, a, b, s, p0, p1 in ((pg.lines.v, f.l, f.r, f.sx, f.t, f.b), (pg.lines.h, f.t, f.b, f.sy, f.l, f.r)):
        for pos, sg in ((a, 1), (b, -1)):
            iv = [(p, q) for x, p, q in ln if 12 * s <= sg * (x - pos) <= 250 * s]
            if sum(q - p for p, q in _gaps(iv, p0, p1)) < 0.5 * (p1 - p0):
                return False
    return True


def _oblique(pg, f):
    """위·아래 끝에서 비스듬히 밖으로 이어지는 선이 셋 이상(경사진 창을 투영해 그린 그림)."""
    xs = set()
    for x0, y0, x1, y1 in pg.sh.segments:
        if abs(x0 - x1) > 60 * f.sx and abs(y0 - y1) > 200 * f.sy:
            for ax, ay, by in ((x0, y0, y1), (x1, y1, y0)):
                if f.l - TOL * f.sx <= ax <= f.r + TOL * f.sx and (abs(ay - f.b) <= TOL * f.sy and by > f.b + 200 * f.sy or abs(ay - f.t) <= TOL * f.sy and by < f.t - 200 * f.sy):
                    xs.add(round(ax / f.sx / 20))
    return len(xs) >= 3


_SIZE = re.compile(r"(?<![A-Z])[LW]\s*[:=]\s*([\d,.]{3,8})\s*[X×*]\s*H\s*[:=]\s*([\d,.]{3,8})", re.I)


def _said_size(texts, w, hgt):
    """부호 칸에 글로 적힌 크기('L : 4,400 X H : 3,300')가 폭·높이와 다르면 그 글."""
    for t in texts:
        m = _SIZE.search(t.s)
        if m:
            a, b = (float(re.sub(r"\D", "", v) or 0) for v in m.groups())
            if abs(a - w) > 5 or abs(b - hgt) > 5:
                return t.s
    return None


def _note_line(pg, f, y, p, q):
    """유리 글의 지시선인가: 창틀 밖으로 나가고 그 끝에 유리 글이 붙은 가로선(O현장 SSW-1). 가로틀이 아니다."""
    h = pg.h
    for e, sg in ((q, 1), (p, -1)):
        if sg * (e - (f.r if sg > 0 else f.l)) > TOL * f.sx and any(-h <= sg * ((t.x0 if sg > 0 else t.x1) - e) <= 6 * h and is_glass(t.s) for t in pg.near(y - 2 * h, y + 2 * h)):
            return True
    return False


def _long(pg, f):
    """창틀 안을 가로지르고 양쪽 밖으로도 200mm 넘게 나가는 가로선(층 바닥선·보조선일 수 있는 것)."""
    e = 200 * f.sx
    return {(y, p, q) for y, p, q in pg.lines.h if f.t + TOL * f.sy < y < f.b - TOL * f.sy and p < f.l - e and q > f.r + e}


def _bands(pg, f):
    """창틀 상자를 폭 전체를 가로지르는 선으로 나눈 띠 [(위, 아래, 높이 mm, 가장 넓은 세로틀 간격 mm, 유리 표시 있음)]."""
    W = f.r - f.l
    ys = {}
    for y, p, q in pg.lines.h:
        if f.t - f.sy <= y <= f.b + f.sy and q > f.l and p < f.r and (y, p, q) not in f.skip and not _note_line(pg, f, y, p, q):
            ys.setdefault(round(y / f.sy / 2), []).append((y, p, q))
    cut = [f.t] + sorted(v[0][0] for v in ys.values() if sum(b - a for a, b in _gaps([(p, q) for _, p, q in v], f.l, f.r)) <= 0.06 * W) + [f.b]
    vs = [(x, p, q) for x, p, q in pg.lines.v if f.l + TOL * f.sx < x < f.r - TOL * f.sx and q > f.t and p < f.b]
    vs = [v for v in vs if not any(abs(v[0] - e) <= TOL * f.sx for e in (f.l, f.r))]
    dg = [(min(y0, y1), max(y0, y1)) for x0, y0, x1, y1 in pg.sh.segments
          if abs(x0 - x1) > 60 * f.sx and abs(y0 - y1) > 60 * f.sy and min(x0, x1) >= f.l - f.sx and max(x0, x1) <= f.r + f.sx and max(y0, y1) > f.t and min(y0, y1) < f.b]
    mk = [t for t in pg.texts if f.l <= t.cx <= f.r and f.t <= t.cy <= f.b and MARK.match(t.s)]
    out = []
    for a, b in zip(cut, cut[1:]):
        if b - a <= (BAND_MIN + 1) * f.sy:
            continue
        cols = defaultdict(list)
        for x, p, q in vs:
            if q > a and p < b:
                cols[round(x / f.sx / 2)].append((p, q))
        bars = sorted(k * 2 * f.sx for k, iv in cols.items() if sum(y - x for x, y in _gaps(iv, a, b)) <= 0.25 * (b - a))
        bar = max(q - p for p, q in zip([f.l] + bars, bars + [f.r])) / f.sx
        mark = any(a <= t.cy <= b for t in mk) or any(min(q, b) - max(p, a) > 0.5 * (q - p) for p, q in dg)
        out.append((a, b, (b - a) / f.sy, bar, mark))
    return out


def _bars(xs, sx):
    """칸을 가르는 선 자리들에서 치수 보조선을 뺀다. 창틀은 두 줄로 그리므로, 150mm 안에 짝이 없는 선은 짝 있는 선이 더 많을 때만 뺀다."""
    pair = [x for x in xs if any(5 * sx < abs(x - o) <= 150 * sx for o in xs)]
    return pair if len(pair) > len(xs) - len(pair) else xs


def _panes(pg, f):
    """창틀 안의 유리 칸 [(왼, 위, 오른, 아래, 표시 있음, 창짝 틀 있음)]. 띠마다 그 띠를 세로로 가르는 선으로 나눈다."""
    out = []
    vs = defaultdict(list)
    for x, p, q in pg.lines.v:
        if f.l - f.sx <= x <= f.r + f.sx and q > f.t and p < f.b:
            vs[round(x / f.sx / 2)].append((x, p, q))
    mk = [t for t in pg.texts if f.l <= t.cx <= f.r and f.t <= t.cy <= f.b and MARK.match(t.s)]
    dg = [(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)) for x0, y0, x1, y1 in pg.sh.segments
          if abs(x0 - x1) > 60 * f.sx and abs(y0 - y1) > 60 * f.sy and f.l <= (x0 + x1) / 2 <= f.r and f.t <= (y0 + y1) / 2 <= f.b]
    for a, b, bh, _, _ in _bands(pg, f):
        xs = [f.l] + _bars(sorted(v[0][0] for v in vs.values() if sum(y - x for x, y in _gaps([(p, q) for _, p, q in v], a, b)) <= 0.12 * (b - a)), f.sx) + [f.r]
        for l, r in zip(xs, xs[1:]):
            if r - l <= (BAND_MIN + 1) * f.sx:
                continue
            mark = any(l <= t.cx <= r and a <= t.cy <= b for t in mk) or any(l <= (d[0] + d[2]) / 2 <= r and a <= (d[1] + d[3]) / 2 <= b for d in dg)
            inn = [x for v in vs.values() for x, p, q in v if l + 15 * f.sx < x < r - 15 * f.sx and min(q, b) - max(p, a) > 0.6 * (b - a)]
            out.append((l, a, r, b, mark, bool(inn)))
    return out


def _unmarked(pg, f, ps):
    """유리 표시(F·열림선)도 창짝 틀도 없는 칸 [(폭, 높이 mm)]. 가로틀을 세로틀에서 끊어 그렸거나 세로 구간마다 높이가 다른 창(L현장중앙 ACW-1~3)은 _panes 의 칸 안에
    가로틀이 더 있으므로, 칸 폭을 거의 다 지나는 가로선으로 한 번 더 나눠 센다. 사람이 볼 넓이를 적는 데만 쓴다(채움·보류는 _panes 로 정한다)."""
    mk = [(t.cx, t.cy) for t in pg.texts if f.l <= t.cx <= f.r and f.t <= t.cy <= f.b and MARK.match(t.s)] \
        + [((x0 + x1) / 2, (y0 + y1) / 2) for x0, y0, x1, y1 in pg.sh.segments if abs(x0 - x1) > 60 * f.sx and abs(y0 - y1) > 60 * f.sy]
    vs = [(x, p, q) for x, p, q in pg.lines.v if f.l < x < f.r and q > f.t and p < f.b]
    hs = [(y, p, q) for y, p, q in pg.lines.h if f.t < y < f.b and q > f.l and p < f.r and (y, p, q) not in f.skip and not _note_line(pg, f, y, p, q)]
    out = []
    for l, t, r, b, *_ in ps:
        ys = defaultdict(list)
        for y, p, q in hs:
            if t + f.sy < y < b - f.sy and q > l and p < r:
                ys[round(y / f.sy / 2)].append((y, p, q))
        cut = [t] + sorted(v[0][0] for v in ys.values() if sum(d - c for c, d in _gaps([(p, q) for _, p, q in v], l, r)) <= 0.03 * (r - l)) + [b]
        for y0, y1 in zip(cut, cut[1:]):
            if y1 - y0 <= (BAND_MIN + 1) * f.sy or any(l <= x <= r and y0 <= y <= y1 for x, y in mk) \
                    or any(l + 15 * f.sx < x < r - 15 * f.sx and min(q, y1) - max(p, y0) > 0.6 * (y1 - y0) for x, p, q in vs):
                continue
            out.append(((r - l) / f.sx, (y1 - y0) / f.sy))
    return out


def _bare(bands, w):
    """다른 띠에는 세로틀이나 유리 표시가 있는데 이 띠에는 둘 다 없는 띠의 높이 목록.
    모서리 기둥 하나만 지나가는 띠도(세로틀 간격이 다른 띠의 가장 넓은 간격의 두 배 가까이 넓으면) 빈 띠로 본다."""
    full = [b for b in bands if b[4] or b[3] < 0.95 * w]
    out = []
    for b in bands:
        rest = [q[3] for q in full if q is not b]
        if not b[4] and rest and (b[3] >= 0.95 * w or len(rest) > 1 and b[3] >= 1.9 * statistics.median(rest)):
            out.append(b[2])
    return out


def _gapcols(pg, f, ps):
    """창틀 위에서 아래까지 유리 표시도 창짝도 없는 세로 구간 [(왼, 오른)]. 나머지 구간에는 거의 다 표시가 있을 때만 낸다(표시를 드문드문 하는 그림은 견줄 수 없음).
    창과 창 사이의 벽을 치수에 넣고 보조선만 지나가게 그린 그림이 여기에 걸린다."""
    vs = defaultdict(list)
    for x, p, q in pg.lines.v:
        if f.l - f.sx <= x <= f.r + f.sx and q > f.t and p < f.b:
            vs[round(x / f.sx / 2)].append((x, p, q))
    xs = [f.l] + _bars(sorted(v[0][0] for v in vs.values() if sum(b - a for a, b in _gaps([(p, q) for _, p, q in v], f.t, f.b)) <= 0.12 * (f.b - f.t)), f.sx) + [f.r]
    part = []
    for l, r in zip(xs, xs[1:]):
        if r - l > (BAND_MIN + 1) * f.sx:
            in_ = [p for p in ps if l <= (p[0] + p[2]) / 2 <= r]
            tot = sum(p[3] - p[1] for p in in_)
            part.append((l, r, sum(p[3] - p[1] for p in in_ if p[4] or p[5]) / tot if tot else 0))
    none = [(l, r) for l, r, v in part if v == 0]
    rest = [v for l, r, v in part if v > 0]
    return none if none and len(rest) >= 2 and min(rest) >= 0.6 else []


def _blank(pg, f):
    """창틀 안에 유리인지 모르는 띠·세로 구간·칸이 있으면 (까닭, 확인 글)."""
    e = _bare(_bands(pg, f), f.w)
    if e:
        return f"세로틀도 유리 표시도 없는 띠 {len(e)}곳(높이 {', '.join(_num(round(v)) for v in e)})이 있어 유리인지 확인(띠 넓이 {sum(e) * f.w / 1e6:.2f}㎡/개)", ""
    ps = _panes(pg, f)
    g = _gapcols(pg, f, ps)
    u = [p for p in ps if not p[4] and not p[5]]
    if g:
        return (f"창틀 위아래 끝까지 유리 표시가 없는 세로 구간 {len(g)}곳(폭 {', '.join(_num(round((b - a) / f.sx)) for a, b in g[:6])})이 있어 유리인지 확인"
                f"(그 구간 넓이 {sum(b - a for a, b in g) / f.sx * f.h / 1e6:.2f}㎡/개)"), ""
    if u and len(u) <= MISS * len(ps) and any(FIX.match(t.s) and f.l <= t.cx <= f.r and f.t <= t.cy <= f.b for t in pg.texts):
        say = ", ".join(f"{_num(round((p[2] - p[0]) / f.sx))}×{_num(round((p[3] - p[1]) / f.sy))}" for p in u[:4])
        bare = sum((p[2] - p[0]) / f.sx * (p[3] - p[1]) / f.sy for p in u) / 1e6
        return f"칸마다 고정·열림 표시를 한 그림인데 표시가 없는 칸 {len(u)}곳({say}{' …' if len(u) > 4 else ''})이 있어 유리인지 확인(그 칸 넓이 {bare:.2f}㎡/개)", ""
    if u and any(p[4] or p[5] for p in ps):        # 표시를 일부 칸에만 한 그림(여는 칸에만, 두 칸에 하나씩): 표시 없는 칸도 유리인 것이 보통이라 내되 표시한다
        un = _unmarked(pg, f, ps)
        return "", f"고정·열림 표시가 없는 칸 {len(un)}곳({sum(a * c for a, c in un) / 1e6:.2f}㎡/개)도 유리로 봄"
    return "", ""


def _opens(pg, f):
    """창틀 안에 열림선(비스듬한 선)이 있는지."""
    return any(abs(x0 - x1) > 60 * f.sx and abs(y0 - y1) > 60 * f.sy and f.l <= (x0 + x1) / 2 <= f.r and f.t <= (y0 + y1) / 2 <= f.b for x0, y0, x1, y1 in pg.sh.segments)


_R_FIX = re.compile(r"FIX|F\.I\.X|고정|픽스", re.I)
_R_DOOR = re.compile(r"DOOR|도어|도아|(?<!창)문(?!틀)|편개|양개", re.I)
_R_OPEN = re.compile(r"OPEN|오픈|P\s*[-./]?\s*J|PRO?JECT|프로젝트|(?:미서기|미닫이|여닫이|슬라이딩|SLIDING)(?![\s,]*(?:문|도어|도아|DOOR))|케이스먼트|풀다운|벤트|VENT|개폐|들창|T[/&]?T|틸트|턴\s*창", re.I)
_R_WHOLE = re.compile(r"(?:(?:내\s*외|외\s*내|외|내|실외|실내|옥외|옥내|바깥|안)\s*(?:부|측|쪽)?\s*)?(?:창문?|창호|유리)?|(?:알[루류]?미늄|[플프]라스틱|PVC|AL|단열|시스템|이중|단|유리|일반)\s*창|커튼월", re.I)      # 칸을 가르지 않는 역할('외부창', '창', '커튼월'). 통과시키는 것은 이것으로 끝까지 읽히는 역할뿐이다


_R_ZONE = (("나머지", re.compile(r"나머지")), ("상부", re.compile(r"상\s*[부단]")), ("하부", re.compile(r"하\s*[부단]")), ("중간", re.compile(r"중\s*[간단]")), ("측면", re.compile(r"측\s*[면부](?!\s*창틀)")),
           ("좌측", re.compile(r"좌\s*측")), ("우측", re.compile(r"우\s*측")), ("비전", re.compile(r"비[젼전]|VISION", re.I)), ("스팬드럴", re.compile(r"스[팬펜]드[럴렐]|SPANDREL", re.I)))      # 창의 한 자리


def _other_owner(pg, it):
    """같은 그림을 위아래가 반대인 두 부호가 가져갔고, 이 부호의 배치(그림이 부호 위/아래)가 그 장에서 드문 쪽이면 상대 부호의 이름."""
    lay, a = getattr(it, "layout", None), pg.box[id(it)][0]
    if lay not in ("above", "below") or a is None:
        return None
    n = [getattr(x, "layout", None) for x in pg.items]
    if n.count(lay) >= n.count("above" if lay == "below" else "below"):
        return None
    for o in pg.items:
        b = pg.box[id(o)][0]
        if o is it or b is None or getattr(o, "layout", None) not in ("above", "below") or o.layout == lay:
            continue
        x, y = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
        if x > 0 and y > 0 and x * y > 0.5 * min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])):
            return o.code
    return None


def _bare_name(s):
    return re.sub(r"[\W_]", "", s).upper()


def _slants(pg, f):
    """창틀 안의 비스듬한 선들 [(x0, y0, x1, y1)]. 끊어 그린 선(한 직선 위, 틈 150mm 까지)은 하나로 잇고, 폭이나 높이가 200mm 안 되는 것은 뺀다."""
    out = [(x0, y0, x1, y1) if x0 < x1 else (x1, y1, x0, y0) for x0, y0, x1, y1 in pg.sh.segments if abs(x0 - x1) >= 60 * f.sx and abs(y0 - y1) >= 60 * f.sy
           and f.l - f.sx <= min(x0, x1) and max(x0, x1) <= f.r + f.sx and f.t - f.sy <= min(y0, y1) < f.b - 200 * f.sy]      # 창틀 아래로 지나간 문 열림선도 넣는다
    n = 0
    while len(out) != n and len(out) <= 400:
        n, one = len(out), []
        for q in sorted(out):
            for k, p in enumerate(one):
                dx, dy = p[2] - p[0], p[3] - p[1]
                if (q[3] - q[1]) * dy > 0 and all(abs((x - p[0]) * dy - (y - p[1]) * dx) <= 8 * f.sy * dx for x, y in (q[:2], q[2:])) and q[0] - p[2] <= 150 * f.sx and abs(q[1] - p[3]) * (q[0] > p[2]) <= 150 * f.sy:
                    one[k] = p if q[2] <= p[2] else p[:2] + q[2:]
                    break
            else:
                one.append(q)
        out = one
    return [q for q in out if q[2] - q[0] >= 200 * f.sx and abs(q[3] - q[1]) >= 200 * f.sy]


def _vents(pg, f):
    """문이 아닌 여는 창 칸이 있으면 '있음': 'P/J'·'S/L' 표시, 또는 한 점에서 벌어진 열림선 두 개가 만드는 칸의 높이가 1,400mm 가 안 되는 것(문짝은 이보다 높다. _doors 와 같은 한계).
    그보다 높은데 바닥까지 닿는 문짝(_doors)이 아니면 문인지 여는 창인지 모른다('모름'). 둘 다 아니면 ''. 꼭짓점을 조금 덜 그린 것(100mm 까지)도 한 점으로 본다."""
    if any(re.fullmatch(r"P/?J|PJ창|S/?L", t.s, re.I) and f.l <= t.cx <= f.r and f.t <= t.cy <= f.b for t in pg.texts):
        return "있음"
    door, e = _doors(pg, f, True), 60
    dg = [q for q in _slants(pg, f) if not any(b[0] - e * f.sx <= q[0] and q[2] <= b[1] + e * f.sx and b[2] - e * f.sy <= min(q[1], q[3]) and max(q[1], q[3]) <= b[3] + e * f.sy for b in door)]
    side, top, tall = [], [], set()                # 옆(또는 위아래)에서 벌어진 열림선 두 개. tall: 1,400mm 넘는 칸의 선
    for i, (ax, ay, bx, by) in enumerate(dg):
        for j, (cx, cy, dx, dy) in enumerate(dg[i + 1:], i + 1):
            for p, q, r, s in (((ax, ay), (bx, by), (cx, cy), (dx, dy)), ((bx, by), (ax, ay), (dx, dy), (cx, cy)), ((ax, ay), (bx, by), (dx, dy), (cx, cy)), ((bx, by), (ax, ay), (cx, cy), (dx, dy))):
                if abs(p[0] - r[0]) > 100 * f.sx or abs(p[1] - r[1]) > 100 * f.sy:
                    continue
                if abs(q[0] - s[0]) <= 30 * f.sx and (q[1] - p[1]) * (s[1] - r[1]) < 0:
                    if abs(q[1] - s[1]) >= 1400 * f.sy:
                        tall |= {i, j}
                    else:
                        side.append({i, j})
                elif abs(q[1] - s[1]) <= 30 * f.sy and (q[0] - p[0]) * (s[0] - r[0]) < 0 and abs(q[1] - p[1]) < 1400 * f.sy:
                    top.append({i, j})
    return "있음" if any(not tall & q for q in side + top) else "모름" if tall else ""


def _odd_roles(roles):
    """문·고정·여는 창·자리도 아니고 칸을 가르지 않는 말로 끝까지 읽히지도 않는 역할들('환기창'): 창의 어느 칸인지 모른다."""
    return list(dict.fromkeys(q for r in roles if r for q in (x.replace("\0", "/") for x in re.split(r"[,/+&·]|및", re.sub(r"(?<![A-Z])([A-Z])\s*[/&]\s*([A-Z])(?![A-Z])", "\\1\0\\2", r)))
                              if not any(x.search(q) for x in (_R_FIX, _R_DOOR, _R_OPEN, *(z for _, z in _R_ZONE))) and not _R_WHOLE.fullmatch(q.strip())))


def _uncovered(roles, pg, f, name, label=""):
    """유리 글이 문·고정창·여는 창 가운데 일부 것만 적혔는데 그림에는 다른 칸이 있으면 그 까닭. roles: 유리 글마다의 역할(없으면 None)."""
    if not roles or any(not r for r in roles):
        return None
    j = " ".join(roles)
    fix, door, opn = (bool(q.search(j)) for q in (_R_FIX, _R_DOOR, _R_OPEN))
    say = "·".join(dict.fromkeys(r if _role_name(r) == "창" or _R_WHOLE.fullmatch(r) or re.search("도아", r) else _role_name(r) for r in roles))      # '턴창' 을 '창' 이라고만 적지 않는다
    zone = {k for k, q in _R_ZONE if q.search(j)}
    if zone and "나머지" not in zone and not any(a <= zone for a in ({"상부", "하부"}, {"좌측", "우측"}, {"비전", "스팬드럴"})) \
            and not (zone == {"비전"} and len(_bands(pg, f)) == 1):      # 띠가 하나뿐인 창의 '비전' 은 창 전체다
        more = [k for k, q in (("고정창", fix), ("문", door), ("여는 창", opn)) if q]
        return f"유리 글이 {'·'.join([k for k, _ in _R_ZONE if k in zone] + more)}만 말함 — " + ("다른 칸이 더 있는지 확인" if more else "나머지 칸의 사양 확인")
    if zone == {"나머지"} and not (fix or door or opn):
        return "유리 글이 나머지만 말함 — 나머지가 아닌 칸의 사양 확인"
    if not (fix or door or opn):                   # '외부창'·'창' 처럼 칸을 가르지 않는 역할
        if any(_R_WHOLE.fullmatch(q.strip()) and re.search(r"창|커튼월", q) for q in re.split(r"[,·\s]", j)) and _doors(pg, f)[0]:      # 창 전체를 말하는 이름은 문짝을 말하지 않는다. 안팎만 적은 '외부' 는 아니다
            return f"유리 글이 {say} 것뿐인데 그림에 문짝이 있음 — 문짝 유리 확인"
        return None
    if _odd_roles(roles):                          # 어느 칸인지 모르는 이름('S/L')이 섞였다(_judge 가 그 이름을 적는다): '고정창 것뿐' 이라고 적지 않는다
        return None
    marks = any(FIX.match(t.s) and f.l <= t.cx <= f.r and f.t <= t.cy <= f.b for t in pg.texts)
    if door and not fix and not opn:
        return f"유리 글이 {say} 것뿐 — 문이 아닌 칸의 유리가 안 적힘"
    if not door and not re.search(r"OPEN|오픈", j, re.I) and _doors(pg, f)[0]:      # 'OPEN' 은 문이든 창이든 여는 짝 전부
        return f"유리 글이 {say} 것뿐인데 그림에 문짝이 있음 — 문짝 유리 확인"
    if fix and not opn and not door and (_opens(pg, f) or "미서기" in name):
        return f"유리 글이 {say} 것뿐인데 여는 창이 있음 — 여는 칸의 유리 확인"
    if opn and not fix and marks:
        return f"유리 글이 {say} 것뿐인데 그림에 고정창 표시가 있음 — 고정 칸의 유리 확인"
    if opn and not fix:
        n = _closed(pg, f, re.search(r"미서기|미닫이|슬라이딩|SLIDING", j, re.I))
        if n:
            return f"유리 글이 {say} 것뿐인데 열림 표시가 없는 칸이 {n}곳 있음 — 고정창인지, 그 칸의 유리 확인"
    v = _vents(pg, f) if fix and door and not opn and "두께혼합" in label else ""      # 고정창과 문의 유리가 같으면 여는 창도 그 유리다
    if v:
        return f"유리 글이 {say} 것뿐인데 " + ("문이 아닌 여는 창이 있음 — 여는 칸의 유리 확인" if v == "있음" else "문인지 여는 창인지 구분하지 못한 여는 칸이 있음 — 그 칸의 유리 확인")
    return None


def _closed(pg, f, slide=False):
    """여는 칸이라는 표시(열림선·화살표, 'P/J'·'S/L'·'OPEN')가 없는 칸 수. 칸이 하나뿐인 창은 창 전체가 여는 칸이라 0. slide: 미서기류는 창짝 틀이 그려진 칸도 여는 칸으로 본다."""
    ps = _panes(pg, f)
    at = [((x0 + x1) / 2, (y0 + y1) / 2) for x0, y0, x1, y1 in pg.sh.segments if abs(x0 - x1) > 5 * f.sx and abs(y0 - y1) > 5 * f.sy]
    at += [(t.cx, t.cy) for t in pg.texts if re.fullmatch(r"P/?J|PJ창|S/?L|OPEN", t.s, re.I)]
    return sum(1 for p in ps if not (slide and p[5]) and not any(p[0] <= x <= p[2] and p[1] <= y <= p[3] for x, y in at)) if len(ps) > 1 else 0


def _attached(pg, f):
    """그림에 붙은 글(창틀 안에 적혔거나 지시선 끝이 창틀 안에 닿은 것) 가운데 뜻을 모르는 것들: 그 칸이 유리가 아닐 수 있다('AL SHEET', '개구부'). 유리 글과 고정·열림 표시, 치수, 부호는 빼고 본다."""
    box, h = (f.l, f.t, f.r, f.b), pg.h
    tags = [q for _, q, _ in pg.tags]
    odd = lambda s: re.search(r"[가-힣A-Z]{2}", s, re.I) and not (MARK.match(s) or is_glass(s) or _COMMON.match(s) or _LEAD_NO.match(s)) and strange(s, True)
    out = [t.s for t in pg.near(f.t - 5 * h, f.b + 5 * h) if f.l - 20 * h <= t.cx <= f.r + 20 * h and not any(q[0] - 1e-6 <= t.cx <= q[2] + 1e-6 and q[1] - 1e-6 <= t.cy <= q[3] + 1e-6 for q in tags)
           and odd(t.s) and (f.l < t.cx < f.r and f.t < t.cy < f.b or _leader(pg, t, box))]
    out += [t.s for t in pg.leads or () if odd(t.s) and (_leader(pg, t, box) or not t.ends and f.l < t.cx < f.r and f.t < t.cy < f.b)]
    return list(dict.fromkeys(out))


def _glass_talk(pg, box, f):
    """그림 자리(box: 창틀, 창틀을 못 찾았으면 그림 칸)에 붙은 글 가운데 유리·유리 종류·두께를 말하는 것들(읽은 유리 글 f.took 과 고정·열림 표시, 부호는 뺀다).
    이미 있는 이름을 같은 글로 다시 읽을 때(ease 12)만 쓴다: 뜻을 모르는 글이라도 유리 이야기가 아니면 이름과 상관없다."""
    h, tags, mine = pg.h, [q for _, q, _ in pg.tags], {id(t) for w in f.took for t in w}
    talk = lambda s: not MARK.match(s) and bool(GW.search(s) or _TOTAL.search(s) or any(n in s or rx.search(s) for n, rx in _KINDS + _EXTRA))
    inside = lambda t: box[0] < t.cx < box[2] and box[1] < t.cy < box[3]
    out = [t.s for t in pg.near(box[1] - 5 * h, box[3] + 5 * h) if id(t) not in mine and box[0] - 20 * h <= t.cx <= box[2] + 20 * h and talk(t.s)
           and not any(q[0] - 1e-6 <= t.cx <= q[2] + 1e-6 and q[1] - 1e-6 <= t.cy <= q[3] + 1e-6 for q in tags) and (inside(t) or _leader(pg, t, box))]
    out += [t.s for t in pg.leads or () if id(t) not in mine and talk(t.s) and (_leader(pg, t, box) or not t.ends and inside(t))]
    return list(dict.fromkeys(out))


def _xmarks(pg, f):
    """창틀 안에서 네 모서리를 잇는 두 대각선(X표)의 상자 목록. 창·문 열림 표시(V)는 모서리가 달라 빠진다."""
    dg = []
    for x0, y0, x1, y1 in pg.sh.segments:
        if abs(x0 - x1) > 80 * f.sx and abs(y0 - y1) > 80 * f.sy and min(x0, x1) >= f.l - TOL * f.sx and max(x0, x1) <= f.r + TOL * f.sx \
                and min(y0, y1) >= f.t - TOL * f.sy and max(y0, y1) <= f.b + TOL * f.sy:
            dg.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), (x1 - x0) * (y1 - y0) > 0))
    up = sorted(d for d in dg if d[4])
    out = []
    for d in dg:
        if not d[4] and any(all(abs(d[k] - u[k]) <= 8 * f.sx for k in range(4)) for u in up) and not any(all(abs(d[k] - o[k]) <= 8 * f.sx for k in range(4)) for o in out):
            out.append(d[:4])
    return out


def _doors(pg, f, boxes=False):
    """(문짝 수, 문으로 보이는 다른 칸 수). boxes: 문짝의 자리 [(왼, 오른, 위, 아래)]. 문짝: 한 점에서 벌어진 열림선 두 개가 사람 키(1,700mm) 넘게 벌어지고 창틀 바닥까지 닿는 칸.
    문으로 보이는 칸: 바닥의 문짝과 폭이 같고 1,400mm 넘게 벌어지는데 바닥에 닿지 않는 칸(층마다 문이 있는 커튼월, L현장중앙 ACW-5). 문짝이 하나도 없으면 세지 않는다."""
    dg = []
    for x0, y0, x1, y1 in pg.sh.segments:
        w, h = abs(x0 - x1) / f.sx, abs(y0 - y1) / f.sy
        if 250 <= w <= 1600 and 700 <= h <= 1700 and min(x0, x1) >= f.l - f.sx and max(x0, x1) <= f.r + f.sx and min(y0, y1) >= f.t - f.sy and max(y0, y1) <= f.b + 60 * f.sy:
            dg += [(x0, y0, x1, y1), (x1, y1, x0, y0)]
    out, up = [], []
    for i, (ax, ay, bx, by) in enumerate(dg):
        for cx, cy, dx, dy in dg[i + 1:]:
            if abs(ax - cx) <= 15 * f.sx and abs(ay - cy) <= 15 * f.sy and abs(bx - dx) <= 15 * f.sx and (by - ay) * (dy - cy) < 0 and abs(by - dy) >= 1400 * f.sy:
                q = (min(ax, bx), max(ax, bx), min(by, dy), max(by, dy))
                if abs(by - dy) >= 1700 * f.sy and abs(q[3] - f.b) <= 300 * f.sy:
                    if not any(abs(q[0] - o[0]) <= 50 * f.sx and abs(q[1] - o[1]) <= 50 * f.sx for o in out):
                        out.append(q)
                elif not any(all(abs(q[k] - o[k]) <= 50 * f.sx for k in range(4)) for o in up):
                    up.append(q)
    if boxes:
        return out
    return len(out), sum(1 for q in up if any(abs((q[1] - q[0]) - (o[1] - o[0])) <= 15 * f.sx for o in out))


def _edges(pg, f):
    """유리 표시가 없는 가장자리 띠 [(변, 폭 mm)]: 치수 끝에서 첫 창틀 선까지가 굵은 틀 기준(v61 과 같은 세로 150·가로 100)보다 넓은데
    그 안에 선도 표시도 없다. 다른 칸에 모두 표시가 있을 때만 본다(표시를 드문드문 하는 그림은 견줄 수 없음). 200 을 넘는 칸은 _panes 가 본다."""
    from .glass_review import H_MEMBER, V_MEMBER
    ps = _panes(pg, f)
    if not ps or not all(p[4] for p in ps):
        return []
    out = []
    for side, ln, pos, sg, s, p0, p1, lim in (("왼쪽", pg.lines.v, f.l, 1, f.sx, f.t, f.b, V_MEMBER), ("오른쪽", pg.lines.v, f.r, -1, f.sx, f.t, f.b, V_MEMBER),
                                              ("위", pg.lines.h, f.t, 1, f.sy, f.l, f.r, H_MEMBER), ("아래", pg.lines.h, f.b, -1, f.sy, f.l, f.r, H_MEMBER)):
        by = defaultdict(list)
        for x, p, q in ln:
            d = sg * (x - pos) / s
            if 5 < d <= BAND_MIN + 1 and q > p0 and p < p1:
                by[round(d)].append((p, q))
        e = (BAND_MIN + 1) * (f.sy if ln is pg.lines.v else f.sx)      # 네 변이 모두 띠인 그림은 창틀 선이 모서리에서 띠 폭만큼 짧다
        a0, b0 = (p0 + e, p1 - e) if p1 - p0 > 4 * e else (p0, p1)
        cov = {d: 1 - sum(b - a for a, b in _gaps(iv, a0, b0)) / (b0 - a0) for d, iv in by.items()}
        d = min((d for d, c in cov.items() if c >= 0.88), default=None)
        if d is not None and d > lim and not any(c > 0.1 for q, c in cov.items() if q < d - 5):
            out.append((side, d))
    return out


def _edge_say(ed):
    """[('왼쪽', 200), ('오른쪽', 200)] → '왼쪽·오른쪽 가장자리 200 띠에 유리 표시 없음'."""
    by = defaultdict(list)
    for a, d in ed:
        by[d].append(a)
    return ", ".join(("네 변" if len(v) == 4 else "·".join(v)) + f" 가장자리 {_num(d)}" for d, v in by.items()) + " 띠에 유리 표시 없음"


def _chains(ds, lim=60):
    """이어진 치수 줄들 [(앞, 뒤, 합, 이은 수)]: 한 치수 줄(자리가 같은 것)에서 빈틈없이 이어지는 가장 긴 것."""
    rows, out = [], []
    for d in sorted(ds):
        if rows and abs(rows[-1][-1][0] - d[0]) <= lim:
            rows[-1].append(d)
        else:
            rows.append([d])
    for row in rows:
        cur = None
        for a, b, v in sorted({(a, b, v) for _, a, b, v in row}):
            if cur and abs(a - cur[1]) <= 0.02 * (b - a):
                cur = [cur[0], b, cur[2] + v, cur[3] + 1]
                out[-1] = tuple(cur)
            else:
                cur = [a, b, v, 1]
                out.append(tuple(cur))
    return out


def _twin_figure(pg, i, f, z):
    """같은 칸에 같은 폭(높이)으로 그린 유리 표시 없는 그림이 하나 더 있고 길이가 다르면 (축, 그 길이 mm). Q현장 CW-5: 유리 칸을 그린 그림 44,500, 층고를 적은 윤곽 그림 42,890.
    이 그림에는 유리 표시가 있고, 그 그림은 네 변이 두 줄 창틀로 닫히고 표시가 없고, 칸 안에 다른 부호가 없을 때만."""
    l, r = pg.block[i][0], pg.block[i][2]
    x0, x1, y0, y1 = min(z.x0, l), max(z.x1, r), z.top, z.end
    if any(j != i and x0 - pg.h <= (q[0] + q[2]) / 2 <= x1 and y0 <= (q[1] + q[3]) / 2 <= y1 for j, (_, q, _) in enumerate(pg.tags)):
        return None
    mark = lambda a, b, c, d: any(MARK.match(t.s) and a <= t.cx <= c and b <= t.cy <= d for t in pg.near(b, d))
    if not mark(f.l, f.t, f.r, f.b):
        return None
    ds = [d for d in getattr(pg.sh, "dims", None) or () if x0 <= d["tx"] <= x1 and y0 <= d["ty"] <= y1 and d["val"] > 0]
    for o, w, lo, hi, s, s2, full in (("h", f.w, f.l, f.r, f.sx, f.sy, f.h), ("v", f.h, f.t, f.b, f.sy, f.sx, f.w)):
        for d in ds:
            a, b = sorted(d["span"])
            if d["o"] != o or abs(d["val"] - w) > 1.5 or not (b <= lo - TOL * s or a >= hi + TOL * s):
                continue
            cross = [(q["tx"] if o == "h" else q["ty"], *sorted(q["span"]), q["val"]) for q in ds if q["o"] != o]
            got = set()
            for p, q, v, n in _chains(cross, 60 * s):
                if abs(v - full) <= TOL or not 0.5 * full <= v <= 2 * full or abs((q - p) / s2 - v) > 0.02 * v:
                    continue
                g = _Frame(pg, (a, b), (p, q), w, v) if o == "h" else _Frame(pg, (p, q), (a, b), v, w)
                if not g.diffs() and not _single(pg, g) and not mark(g.l, g.t, g.r, g.b) and not _opens(pg, g):
                    got.add(round(v))
            if len(got) == 1:
                return ("높이" if o == "h" else "폭"), float(got.pop())
    return None


_FL = re.compile(r"^(?:지상)?\s*(\d{1,2})\s*(?:(?:st|nd|rd|th)?\s*\.?\s*F\s*\.?\s*L?\s*\.?|층\s*(?:바닥)?\s*(?:F\.?L\.?)?)$", re.I)


def _level(pg, f, y):
    """치수 끝 y 를 지나 창틀 밖으로 길게 나가는 가로선(층 바닥선) 옆의 층 글. '8th FL' → '8층 바닥선', 그 밖의 레벨 글은 그대로, 없으면 ''."""
    for q, a, b in pg.lines.h:
        if abs(q - y) <= 5 * f.sy and a <= f.l + TOL * f.sx and b >= f.r - TOL * f.sx and (a < f.l - 500 * f.sx or b > f.r + 500 * f.sx):
            for t in pg.near(y - 4 * pg.h, y + 2 * pg.h):
                if (a - pg.h <= t.cx < f.l or f.r < t.cx <= b + pg.h) and re.search(r"F\.?\s*L|층|LEVEL", t.s, re.I) and len(t.s) <= 20:
                    m = _FL.match(t.s.strip())
                    return f"{m.group(1)}층 바닥선" if m else f"{t.s.strip()} 선"
    return ""


def _refit(pg, f):
    """치수 끝과 창틀이 어긋난 그림에서, 이어진 띠 치수의 합으로 잡은 다른 상자 하나가 창틀과 네 변 모두 맞으면 (까닭 글, 폭, 높이). 없거나 둘 이상이면 None.
    L현장중앙 ACW-5: 높이 치수 11,085 는 8층 바닥선부터 잰 것이고 창틀은 거기서 360 내려와 시작한다(띠 합 10,725)."""
    got = {}

    def framed(o, a, b, s2):
        """빼려는 구간 [a, b](새 끝에서 400mm 안) 에도 두 줄 창틀(15~150mm 짝)이 지나가면 창이 거기까지 이어진 것이다(중간을 끊어 그린 그림, 한쪽만 내려간 문)."""
        by, p0, p1 = defaultdict(list), *((f.l, f.r) if o == "v" else (f.t, f.b))
        for x, p, q in pg.lines.v if o == "v" else pg.lines.h:
            if p0 - TOL * s2 <= x <= p1 + TOL * s2 and q > a and p < b:
                by[round(x / s2 / 2)].append((x, p, q))
        xs = sorted(v[0][0] for v in by.values() if sum(d - c for c, d in _gaps([(p, q) for _, p, q in v], a, b)) <= 0.4 * (b - a))
        return any(15 * s2 <= d - c <= 150 * s2 for c, d in zip(xs, xs[1:]))
    for o, lo, hi, s, full in (("v", f.t, f.b, f.sy, f.h), ("h", f.l, f.r, f.sx, f.w)):
        s2 = f.sx if o == "v" else f.sy
        m = 6000 * (f.sx if o == "v" else f.sy)
        ds = sorted({(*sorted(d["span"]), d["val"]) for d in getattr(pg.sh, "dims", None) or () if d["o"] == o and d["val"] > 0
                     and (f.l - m <= d["tx"] <= f.r + m if o == "v" else f.t - m <= d["ty"] <= f.b + m)})
        ds = [q for q in ds if q[0] >= lo - 0.25 * (hi - lo) and q[1] <= hi + 0.25 * (hi - lo) and abs((q[1] - q[0]) / s - q[2]) <= 2]
        for a in sorted({q[0] for q in ds if abs(q[0] - lo) <= 0.25 * (hi - lo)}):
            end, todo = {a: 0.0}, [a]
            while todo:
                e = todo.pop()
                for p, q, v in ds:
                    if abs(p - e) <= 2 * s and q > e and not any(abs(q - k) <= 2 * s for k in end):
                        end[q] = end[e] + v
                        todo.append(q)
            for b, v in end.items():
                if v and abs(b - hi) <= 0.25 * (hi - lo) and (abs(a - lo) > TOL * s or abs(b - hi) > TOL * s) and v > 0.5 * full \
                        and not any(abs(a - k[1]) <= 5 * s and abs(b - k[2]) <= 5 * s for k in got if k[0] == o):
                    g = _Frame(pg, (f.l, f.r), (a, b), f.w, v) if o == "v" else _Frame(pg, (a, b), (f.t, f.b), v, f.h)
                    if not g.diffs() and not _single(pg, g) and not _beyond(pg, g) and not (a - lo > TOL * s and framed(o, max(lo, a - 400 * s), a, s2)) \
                            and not (hi - b > TOL * s and framed(o, b, min(hi, b + 400 * s), s2)):
                        got[(o, a, b)] = (g, (a - lo) / s, (b - hi) / s, v, full)
    if len(got) != 1:
        return None
    (o, a, b), (g, d0, d1, v, full) = next(iter(got.items()))
    nm, n0, n1 = ("높이", "위", "아래") if o == "v" else ("폭", "왼쪽", "오른쪽")
    say = []
    for d, pos, at, verb in ((d0, f.t if o == "v" else f.l, n0, "시작"), (-d1, f.b if o == "v" else f.r, n1, "끝남")):
        if d > TOL:                                # 치수 끝이 창틀 밖
            lv = _level(pg, f, pos) if o == "v" else ""
            say.append(f"{nm} 치수({full:,.0f})가 창틀보다 {d:,.0f} {at}{f'({lv})' if lv else ''}에서 {verb}")
        elif d < -TOL:
            say.append(f"창틀이 {at} 치수 끝을 {-d:,.0f}mm 지나감")
    return "; ".join(say) + f"; 띠 치수의 합은 {v:,.0f} 로 창틀과 맞음", g.w, g.h


_OTHER_ROW = re.compile(r"SHEET(?!\s*(?:NO|TITLE|NUM))|알루미늄\s*(?:시트|쉬트)|판\s*넬|패\s*널|PANN?EL|PF\s*보드|단열재|단열판", re.I)
_BACKP = re.compile(r"(?:백|BACK)\s*-?\s*(?:판\s*넬|패\s*널|PANN?EL)|(?:판\s*넬|패\s*널)\s*용", re.I)      # 유리 뒤에 대는 판은 유리 자리다. '판넬용 플라스틱 바' 는 창틀 이름이다
_AT = r"(?:스[팬펜]드[럴렐]|SPANDREL|상부|하부|중간|측면|좌측|우측|나머지)\s*(?:구간|부|창)?"


def _other_rows(texts, z):
    """자기 칸 사양 글(그림 밖)에서 유리 없이 다른 재료(판넬·SHEET·단열재)만 적힌 도막. 'SPANDREL : THK1.6 AL SHEET + THK50 단열재' — 창의 그 자리는 유리가 아니다."""
    out = []
    for t in texts:
        if z.infig(t) or _COMMON.match(t.s) or _LEAD_NO.match(t.s):
            continue
        for p in re.split(r"\s*/\s*|\s*,\s*(?=" + _AT + r"\s*[:=)])", _BACKP.sub(" ", t.s), flags=re.I):
            m = _OTHER_ROW.search(p)
            if m and not _TRIM.search(p) and (not re.search(r"유리|GLASS(?!\s*WOOL)", p, re.I) or re.search(_AT + r"\s*[:=)]?\s*[^가-힣]{0,12}(?:알루미늄\s*)?$", p[:m.start()], re.I)):
                out.append(p.strip())
    return list(dict.fromkeys(out))


def _materials(pg, box, near):
    """그림 안에 적히거나 지시선으로 그림에 닿은 다른 재료 글."""
    out = []
    for t in pg.near(near[1], near[3]):
        if not (near[0] <= t.cx <= near[2]) or not OTHER.search(t.s) or _TRIM.search(OTHER.sub(" ", t.s)) or _LEAD_NO.match(t.s):
            continue
        inside = box[0] < t.cx < box[2] and box[1] < t.cy < box[3]
        if inside or _leader(pg, t, box):
            out.append(t.s)
    for t in pg.leads or ():                       # 멀티리더: 화살표 끝이 그림 안(끝이 없으면 글 자리가 그림 안)
        if OTHER.search(t.s) and not _TRIM.search(OTHER.sub(" ", t.s)) and (_leader(pg, t, box) or not t.ends and box[0] < t.cx < box[2] and box[1] < t.cy < box[3]):
            out.append(t.s)
    return list(dict.fromkeys(out))


def _hatches(pg, f):
    """창틀 안에 든 빗금 [(무늬, 레이어, 폭, 높이 mm)]. 자료가 없으면 None(못 본 것)."""
    hs = getattr(pg, "hatches", None)
    if hs is None:
        return None
    out = []
    for hx in hs:
        x0, y0, x1, y1 = hx["bbox"]
        a, b, c, d = max(x0, f.l), max(y0, f.t), min(x1, f.r), min(y1, f.b)
        w, h = (x1 - x0) / f.sx, (y1 - y0) / f.sy
        if c - a > 0.8 * (x1 - x0) and d - b > 0.8 * (y1 - y0) and w >= BAND_MIN and h >= BAND_MIN:
            if any(_VENT.search(t.s) and _leader(pg, t, (x0, y0, x1, y1), 4) for t in pg.near(f.t - 30 * pg.h, f.b + 30 * pg.h) + list(pg.leads or ())):
                continue                          # '배연창(유효면적 …)' 처럼 지시선으로 뜻을 적은 빗금(재료가 아니라 열리는 넓이 표시)
            out.append((hx.get("pattern") or "", hx.get("layer") or "", w, h))
    return out


# ---------------------------------------------------------------------------------------------------------------- 겹수·판정
_COMMON = re.compile(r"^(?:[*※•·]\s*(?![*※])|\d{1,2}\s*[.)]\s*(?!\d))")      # 글머리표 하나로 시작하는 공통 주기('* 225MM AL 단열 미서기 이중창')
FIRE = re.compile(r"창\s*\(\s*(?:갑종|을종)?\s*방화(?!\s*(?:문|셔터))|방화\s*(?:단열\s*|고정\s*|유리\s*)?(?:이중\s*)?창|방화\s*창호|방화\s*커튼월|FIRE\s*-?\s*(?:RATED\s*)?WINDOW", re.I)
TWIN_FLAG = "자료 추정 기준(이중창 유리 두 겹)"
PLY_ASK = "한 겹(복층유리)인지 두 겹(이중창)인지 확인"
DOOR_LEAF = "의 유리가 들어 있음"      # _extent 가 문짝·문으로 보이는 칸에 붙이는 글


def _own_texts(pg, i, right=None):
    """부호의 자기 칸(부호 줄·그림·사양 행) 글자들."""
    l, r, r0, rg, _ = pg.block[i]
    z = _Cell(pg, i, r)
    edge = min(r, max(r0, l + 6 * pg.h)) - 0.3 * pg.h
    known = {re.sub(r"\(.*", "", x[0]).upper() for x in pg.tags}
    q = pg.tags[i][1]
    rest = [b for j, (_, b, _) in enumerate(pg.tags) if j != i and l - pg.h <= b[0] < edge and b[3] > min(z.figt, z.top) and b[1] < z.end]

    def other(t):
        """같은 칸 안의 다른 부호 옆(같은 줄 오른쪽)에 적힌 글: 그 부호의 것('2-1/PW 방화창')."""
        same = [b for b in rest + [q] if b[1] - 0.3 * t.h <= t.cy <= b[3] + 0.3 * t.h and b[2] <= t.x0 + 0.5 * t.h]
        return bool(same) and max(same, key=lambda b: b[2]) is not q and max(same, key=lambda b: b[2]) in rest
    return [t for t in pg.near(min(z.figt, z.top), z.end) if l - 0.5 * pg.h <= t.x0 < edge and _own_text(t.s, pg.tags[i][0], known)[0] is not None and not other(t)], z


def _layers(it, texts, r):
    """자기 칸 글로 읽는 겹수 (겹, 확인 글, 근거 글). 새로 채우는 부호(_judge)와 이미 이름이 있는 창(twin.py)이 같이 쓴다.
    겹을 말하는 낱말은 derived.twin_word 로 본다. 앞 버전 판정(derived.legacy_layers)과 다른 점은 셋이다:
    자기 칸의 글을 도면에서 직접 모아 보고, 공통 주기('* … 이중창')는 빼고, '외부:/내부:' 는 둘 다 유리일 때만 두 겹이다(마감 글은 아님)."""
    from .derived import twin_word
    for s in [norm(getattr(it, "name", "") or "")] + [t.s for t in texts]:
        if twin_word(s, row=True) and not _COMMON.match(s) and not re.search(r"열\s*관류|에너지|기준|성능\s*이상", s):
            return 2, [TWIN_FLAG], s
    return (2, [TWIN_FLAG], "외부/내부 유리") if r["layers"] == 2 else (1, [], "")


# 겹수를 확인할 창: 플라스틱(PVC·하이샤시) 창틀의 여닫는 창. 이 꼴의 창은 이중창으로 적힌 것이 많은데(저장 자료에서 겹을 적은 것 122개 가운데 113개),
# 자기 칸에 이중창 글이 없으면 유리를 한 겹으로 내고 표시만 한다. 다음은 한 겹으로 볼 근거가 자기 칸에 있는 것이라 표시하지 않는다: 단창 글, 삼중유리, 폭 150 미만인 창틀
_PVC = re.compile(r"[플프]라스틱|P\s*\.?\s*V\s*\.?\s*C(?![A-Z])(?!\s*(?:시트|쉬트|필름|코팅|랩핑|가스켓|관|파이프|판))|합성\s*수지|하이\s*[샤샷새섀]\s*[시쉬]"
                  r"|(?<![A-Z.])PL\s*(?=(?:단열\s*)?(?:이중|미\s*서\s*기|미닫이|여닫이\s*창|슬라이|케이스먼트|틸트|프로젝트|시스템|창))", re.I)      # 'PL 미서기창' (철판 'PL-4.5T' 는 아님)
_ONE = re.compile(r"(?:(?<![가-힣])|(?<=미서기)|(?<=프로젝트))단\s*일?\s*창|홑\s*창")
_MOVE = re.compile(r"미\s*서\s*기|미닫이|슬라이|SLID|여닫이(?!\s*문)|프로젝트|PROJECT|P/?J|케이스먼트|CASEMENT|틸트|T/T|시스템\s*창", re.I)
_DEEP = re.compile(r"(?<![A-Z])(?:THK|T|W)\s*[.=:\-]?\s*(\d{2,3})(?!\d)(?:\s*[X×*]\s*(\d{2,3})(?!\d))?|(?<![\d.X×*])(\d{2,3})\s*[X×*]\s*(\d{2,3})(?!\d)|(?<![\d.])(\d{2,3})\s*MM", re.I)      # 부호('PW-12')의 숫자는 아니다
TWIN_DEEP = 150    # 저장 자료에서 이중창이라고 적힌 플라스틱 창의 가장 좁은 창틀 폭(그보다 좁은 것은 겹을 적었으면 모두 단창)


def _pvc_depth(s):
    """플라스틱 창틀 글에 적힌 창틀 폭(mm). 규격이 하나만 적힌 글에서만 읽는다('외부: …, 내부: …'·'AL 115MM+PVC 104MM' 은 None)."""
    q = [[int(v) for v in m.groups() if v] for m in _DEEP.finditer(s)]
    q = [v for v in q if max(v) >= 50]               # 50 아래는 유리 두께('PVC 미서기창 THK24 로이복층유리')
    return max(q[0]) if len(q) == 1 and "+" not in s else None


def _ply_check(pg, it, texts, label, f, doors=False):
    """한 겹으로 채운 플라스틱 창의 겹수를 확인해야 하는가 → "전부"(창 전체가 여닫는 칸이라 두 겹이면 두 배) / "일부"(고정 칸이 섞였거나 못 가림) / None."""
    own = [s for s in [norm(getattr(it, "name", "") or "")] + [t.s for t in texts] if s and not _COMMON.match(s)]
    pvc = [s for s in own if _PVC.search(s)]
    if not pvc or "삼중" in label or any(_ONE.search(s) for s in own):
        return None
    deep = [d for d in map(_pvc_depth, pvc) if d]
    if deep and max(deep) < TWIN_DEEP:
        return None
    ps = _panes(pg, f) if f is not None else []
    if not any(p[5] for p in ps) and not any(_MOVE.search(s) for s in own):
        return None
    turn = [((x0 + x1) / 2, (y0 + y1) / 2) for x0, y0, x1, y1 in pg.sh.segments if f is not None and abs(x0 - x1) > 5 * f.sx and abs(y0 - y1) > 5 * f.sy]
    fixed = any(re.search(r"고\s*정|FIX", s, re.I) for s in own) or (f is not None and any(FIX.match(t.s) and f.l <= t.cx <= f.r for t in pg.near(f.t, f.b)))
    every = ps and all(p[5] and any(p[0] <= x <= p[2] and p[1] <= y <= p[3] for x, y in turn) for p in ps)       # 칸마다 창짝 틀과 열림선·화살표
    return "전부" if every and not fixed and not doors else "일부"


def guessed(it):
    """크기를 그림 비례로 추정한 부호인가(schedule2 의 비고 '그림 비례로 높이 1480 추정') → '높이'·'폭' 또는 None."""
    m = next((m for m in (re.search(r"그림 비례로 (폭|높이) \S+ 추정", str(s)) for s in getattr(it, "notes", None) or ()) if m), None)
    return m and m.group(1)


def _guess_off(it, f, tol=5):
    """추정한 크기가 창틀 선 길이와 tol(mm) 넘게 다르면 그 까닭. 추정한 쪽 길이는 치수가 적힌 다른 쪽의 배율로 잰다. 치수로 정한 크기에는 쓰지 않는다."""
    k = guessed(it)
    if not k:
        return None
    a, b, s, s2, v, one = (f.t, f.b, f.sy, f.sx, f.h, ("위", "아래")) if k == "높이" else (f.l, f.r, f.sx, f.sy, f.w, ("왼", "오른"))
    got = ((b + (f.off[one[1]] or 0) * s) - (a + (f.off[one[0]] or 0) * s)) / s2
    return f"{k}{'가' if k == '높이' else '이'} 그림 비례로 추정한 값({_num(v)})인데 창틀 선으로 잰 길이는 {_num(round(got))} — {k} 확인" if abs(got - v) > tol else None


def _extent(pg, i, it, w, hgt, label, texts, z, roles=(), pa=None):
    """폭×높이가 유리 범위인지. pa: 이 부호(변형 부호면 부모가 아니라 자기)의 조각 합 면적. 반환 (보류 까닭 목록, 확인 글 목록, 창틀 상자)."""
    rg = pg.fig or pg.block[i][3]
    fs, why = ([], "폭·높이가 없음") if not (w and hgt) else frames(pg, z, w, hgt, rg, any("글로 적힌 규격" in str(v) for v in getattr(it, "notes", None) or ()))
    hold, flags, f = [], [], None
    if fs:
        f = min(fs, key=_Frame.score)
        if f.how:
            flags.append(f.how)
        d = [t for k, t in sorted(f.diffs(), key=lambda q: q[0]) if k not in pg.ease]
        if pa is not None:
            flags.append("조각 규격의 조각 합 면적을 씀")
            ps = (getattr(it, "pieces", None) or {}).get("pieces") or ()
            if pa > f.w * f.h / 1e6 * 1.005 or any(a > f.w + TOL or b > f.h + TOL for a, b in ps):      # 아래의 X표·빗금·다른 재료 검사는 이 상자 안만 본다
                hold.append(f"조각 규격의 나머지 조각은 유리 범위를 보지 못함(조각 합 {pa:,.2f}㎡ 가운데 {_num(f.w)}×{_num(f.h)} 만 봄)")
        elif d:
            f.refit = _refit(pg, f)
            hold.append("폭·높이 치수와 그림의 창틀이 다름: " + (f.refit[0] if f.refit else "; ".join(d)))
        elif 5 not in pg.ease and _single(pg, f):
            hold.append("폭·높이 치수 끝의 선이 두 줄 창틀이 아님 — 기준선·바닥선인지, 창 크기가 맞는지 확인")
        elif 6 not in pg.ease and _beyond(pg, f):
            hold.append(f"그림의 창틀이 {'·'.join(_beyond(pg, f))} 치수 끝 밖으로 이어짐 — 폭·높이가 창 전체인지 확인")
        elif 13 not in pg.ease and _shortened(pg, f):
            hold.append(f"전체 치수 {_num(_shortened(pg, f))} 가 그려진 길이보다 큼(중간을 줄여 그린 그림) — 폭·높이 확인")
        elif 13 not in pg.ease and _partof(pg, f):
            hold.append(f"전체 치수 {_num(_partof(pg, f))} 가운데 한 부분만 폭·높이로 잡힘(옆에도 창틀이 이어짐) — 폭·높이가 창 전체인지 확인")
        elif 13 not in pg.ease and _oblique(pg, f):
            hold.append("창틀 끝에서 비스듬히 이어지는 창이 더 있음 — 폭·높이가 창 전체인지 확인")
        elif 7 in pg.ease:
            pass
        else:
            x, y = _blank(pg, f)
            if x and _long(pg, f):                 # 창틀 밖까지 긴 가로선으로 나눈 칸은 실제 칸이 아닐 수 있다: 그 선을 빼면 빈칸이 없는 그림에서는 칸의 크기·수를 적지 않는다
                f.skip = _long(pg, f)
                x = x if _blank(pg, f)[0] else "창틀 밖까지 이어진 가로선이 창틀인지 바닥선인지 구분하지 못함 — 칸 나눔과 유리 범위 확인"
                f.skip = frozenset()
            hold += [x] if x else []
            flags += [y] if y and not hold else []
        x = _guess_off(it, f) if pa is None else None
        if x:
            hold.append(x)
        if min(f.r, pg.block[i][1]) - max(f.l, pg.block[i][0]) < 0.3 * (f.r - f.l):
            hold.append("크기를 읽은 그림이 유리 글이 적힌 칸 밖(옆 칸)에 있음 — 부호와 그림의 짝을 확인")
        o = _other_owner(pg, it)
        if o:
            hold.append(f"그림이 {o} 의 것으로 보임(이 장의 다른 부호와 그림·부호의 위아래가 반대) — 이 부호의 크기부터 확인")
        x = _uncovered(roles, pg, f, getattr(it, "name", "") or "", label)
        if x and 8 not in pg.ease:
            hold.append(x)
        x = _xmarks(pg, f)
        if x:
            hold.append(f"그림 안 X표 {len(x)}칸의 재질 확인")
        box = (f.l, f.t, f.r, f.b)
    elif pa is None and 10 not in pg.ease:
        return ["유리 범위를 재지 못함: " + why], flags, None
    elif pa is None:                               # 이름만 볼 때: 창틀을 못 찾으면 짝 이름이 어느 칸인지도 볼 수 없다
        if any(roles):
            hold.append("유리 글에 짝 이름이 있으나 그림의 창틀을 못 찾아 어느 칸인지 보지 못함")
        box = (z.x0, z.figt, z.x1, z.figb)
    else:
        flags.append("조각 규격의 조각 합 면적을 씀")
        hold.append("조각 규격의 나머지 조각은 유리 범위를 보지 못함(그림의 창틀을 못 찾음)")
        box = (z.x0, z.figt, z.x1, z.figb)
    h = pg.h
    m = _materials(pg, box, (min(z.x0, box[0]) - 20 * h, min(z.figt, box[1]) - 5 * h, max(z.x1, box[2]) + 20 * h, max(z.figb, box[3]) + 5 * h))
    if "스팬드럴" in label:
        m = [s for s in m if not _SPAN.search(s) or re.search(r"판\s*넬|패\s*널|PANN?EL|SHEET|시트|쉬트|(?<![A-Z])AL(?![A-Z])|알루미늄|금속|석재|단열", _BACKP.sub(" ", s), re.I)]
    if m:
        hold.append("그림에 다른 재료 글이 붙어 있음: " + ", ".join(s[:40] for s in m[:3]))
    LEADS = "멀티리더를 읽지 않은 자료 — 지시선으로 적은 다른 재료·유리 글이 있는지 못 봄"
    if f is None:
        flags += ["그림의 창틀을 못 찾아 빗금·X표·문짝이 있는지 못 봄"] + ([LEADS] if pg.leads is None else [])
    else:
        q = _hatches(pg, f)
        if q is None:
            flags.append("빗금을 읽지 않은 자료 — 다른 재료로 채운 칸이 있는지 못 봄")
        if pg.leads is None:
            flags.append(LEADS)
        if q and 11 not in pg.ease:
            hold.append(f"창틀 안에 빗금 친 칸 {len(q)}곳(폭 {', '.join(_num(round(v[2])) for v in q[:6])}) — 다른 재료인지 확인")
        n, more = _doors(pg, f)
        if n:
            flags.append(f"문으로 보이는 여는 칸 {n + more}곳의 유리가 들어 있음(문짝인지, 몇 칸인지는 그림에서 확인)" if more else f"문짝 {n}칸의 유리가 들어 있음")
    return hold, flags, f


def _beside(pg, f, skip=()):
    """읽은 유리 글 바로 위·아래에 이어 적은 줄(사이에 괘선이 없고 줄 간격이 글자 높이의 1.8배 안): 유리 낱말이 없어 따로 읽지 않은 글이다('(1층 제외)', '40X120 지정목 위 …')."""
    took = [t for w in f.took for t in w] + [t for t, _ in f.lead + f.stray + f.below]
    ids, out = {id(t) for t in took}, []
    for t in took:
        if isinstance(t, _ML):
            continue
        for u in pg.near(t.cy - 1.8 * t.h, t.cy + 1.8 * t.h):
            if id(u) in ids or id(u) in skip or u.x0 >= t.x1 or u.x1 <= t.x0 or abs(u.cy - t.cy) < 0.5 * t.h or not re.search(r"[가-힣A-Z]", u.s, re.I) or is_glass(u.s):
                continue
            if any(min(t.cy, u.cy) < y < max(t.cy, u.cy) for y in pg.hrules(max(t.x0, u.x0), min(t.x1, u.x1), 0.9)):
                continue
            ids.add(id(u))
            out.append(u.s)
    return out


class _Rows:
    """부호 자기 칸의 사양 줄(그림 밖)을 읽는 차례로 가른 것. 괘선과 줄 간격은 보지 않는다.
    place: 창의 한 자리나 문짝으로 시작하는 줄, 유리 대신 끼우는 판을 적은 줄. sides: 안팎으로 시작해 무엇을 더 말하는 줄('내부 : 목재창'). lost: 유리 글과 떨어져 있는 유리 조각. code: 사양 줄 사이에 홀로 적은 창 부호. tail: {유리 글 줄 번호: [딸린 글]}(읽은 유리 글 바로 뒤에 딸린 줄. 딸린 줄이 이어지면 그것까지).
    odd: 유리 글 줄 사이나 바로 위·아래·오른쪽에 붙어 있는데 뜻을 모르는 줄 [(자리, 글)]. pre: {유리 글 줄 번호: [바로 앞줄에 쓴 유리 조각]}. role: 읽은 유리 글 줄마다 따로 쓴 짝·자리 이름('문', '고정창') 또는 None. 이름은 바로 뒤의 유리 글 것이고, 뒤에 없으면 바로 앞의 것."""

    def __init__(self, pg, i, f, z):
        h, (l, right, r0, _, _) = pg.h, pg.block[i]
        took = {id(t): k for k, w in enumerate(f.took) for t in w}
        more = {id(t) for t, _ in f.lead + f.stray + f.below + f.off}
        edge = max([min(right, max(r0, l + 6 * h)) - 0.3 * h] + [t.x0 + 0.1 * h for w in f.took for t in w])
        tags = [q for _, q, _ in pg.tags]
        lo, hi = min(z.figt, z.top), min(z.end, (f.reach if f.reach is not None else z.end) + h)
        ts = []
        for t in pg.near(lo, hi):
            if id(t) not in took and id(t) not in more:
                if z.infig(t) or any(q[0] - 1e-6 <= t.cx <= q[2] + 1e-6 and q[1] - 1e-6 <= t.cy <= q[3] + 1e-6 for q in tags):
                    continue
                if not l - 0.5 * h <= t.x0 < edge and not self.beside(pg, f, t, right) and not self.under(pg, i, f, t):
                    continue
            ts.append(t)
        rows = []
        for t in sorted(ts, key=lambda t: (t.cy, t.x0)):
            if rows and t.cy - rows[-1][0].cy <= 0.5 * max(t.h, rows[-1][0].h):
                rows[-1].append(t)
            else:
                rows.append([t])
        self.sides, self.lost, self.place, self.tail, self.pre, self.role, self.ids, self.code = [], [], [], defaultdict(list), {}, [None] * len(f.took), set(), []
        self.odd = []
        front = False                             # 앞에 혼자 뜻이 서는 줄이 있었는가
        root, name, pre = None, None, []          # root: 바로 앞줄이 딸린 유리 글의 줄 번호. name: 따로 쓴 짝 이름 (글, 글자, 그 앞 유리 글의 줄 번호). pre: 바로 앞에 따로 쓴 유리 조각

        def loose(nxt=None):
            """유리 글이 뒤따르지 않은 짝 이름·유리 조각을 맺는다. nxt: 대신 뒤따른 글자."""
            nonlocal name, pre
            if name:
                r, t, k = name
                part = role_place(r) or _R_DOOR.search(r)
                if k is not None and self.role[k] is None:
                    self.role[k] = r              # 'THK24 로이복층유리' 다음 줄의 '고정창'
                    self.ids.add(id(t))
                elif nxt is not None and part and abs(nxt.x0 - t.x0) <= 2 * h and not _COMMON.match(nxt.s) and re.search(r"[가-힣A-Z]{2}", nxt.s, re.I):
                    self.place.append(r + " : " + norm(nxt.s).upper())      # '하부' / '금속판'
                elif part:
                    self.place.append(r)          # 홀로 적힌 자리 이름('스팬드럴 구간'): 그 자리의 유리가 안 적혔다
            self.lost += [x for x in pre if both_sides(x) or not SIDE_ROW.match(x)]      # '내,외창 동일', 'THK28': 유리 글에서 떨어져 있어도 유리 이야기다(안팎만 적은 줄은 _last_door 가 가까운 것만 본다)
            name, pre = None, []

        for w in rows:
            for n, t in enumerate(sorted(w, key=lambda t: t.x0)):
                s = norm(t.s).upper()
                if id(t) in took:
                    root = took[id(t)]
                    if name and self.role[root] is None:
                        self.role[root] = name[0]
                        self.ids.add(id(name[1]))
                        name = None
                    if pre:
                        self.pre[root], pre = pre, []
                    loose()
                    continue
                head, r = _HEAD.match(re.sub(r"\s", "", s)), role_row(s)
                if not r and (any((abs(u.x0 - t.x0) <= 4 * h or u.x0 < t.x0 < u.x1) and 0.5 * u.h <= abs(u.cy - t.cy) <= 8 * u.h for v in f.took for u in v) or self.beside(pg, f, t, t.x1 + h)):
                    r = role_name(s)              # 유리 글 위·아래 줄에 왼끝을 맞추거나 들여 쓴, 같은 줄 오른쪽에 쓴 '문짝'·'환기창'·'SASH'. 같은 줄 왼쪽의 '문 짝' 은 행의 머리다
                at = self.touch(pg, f, t) if not head and not r and not is_glass(t.s) and (not _COMMON.match(t.s) or re.fullmatch(r"\*\s*\d{1,2}", t.s)) else ""      # '*2' 는 글머리표가 아니라 곱하기다
                if not re.search(r"[가-힣A-Z\d]", s) or head and not r and ("유리" in s or n == 0 and len(w) == 1):
                    continue                      # 괄호·줄표뿐인 글자, 사양 행의 머리('유리 및 마감')는 읽는 차례를 끊지 않는다
                dep = not is_glass(t.s) and tail_row(s)
                if CODE_ROW.match(s) and not (root is not None and dep):
                    loose()
                    self.code.append(s)           # 사양 줄 사이에 홀로 적은 창 부호: 그 둘레의 글이 이 부호의 것인지 모른다(자기 부호면 상관없다, foreign)
                    root = None
                elif r and root is not None and s[:1] in "([<" and self.role[root] is None:
                    self.role[root] = r           # 'THK12 강화유리' 다음의 '(문)'
                elif r:
                    k = root
                    loose()
                    name, root = (r, t, k), None
                elif root is not None and dep:
                    self.tail[root].append(s)
                    self.ids.add(id(t))
                elif dep and glass_piece(s):
                    pre.append(s)                 # 유리 글 앞줄에 쓴 조각('외부', '12AR', 'THK28')
                elif dep and (not front and NEG_ROW.search(s) or any(id(u) in took and u.x0 > t.x0 for u in w)):
                    self.lost.append(s)           # 딸릴 앞줄이 없는 '(1층 제외)', 유리 글과 같은 줄 왼쪽에 쓴 '별도'. 맨 앞의 '2-5층' 은 창이 있는 층이다(P현장)
                else:
                    front = front or not dep
                    loose(None if is_glass(t.s) else t)
                    root = None
                    if not is_glass(t.s) and not head and (PLACE_ROW.match(s) or PANEL_ROW.search(s) and PANEL_AT.search(s) and not PANEL_FRAME.search(s) or FLOOR_SAY.match(s)):
                        self.place.append(s)
                    elif not is_glass(t.s) and SIDE_LEAD.match(s) and not SIDE_ROW.match(s):
                        self.sides.append(s)
                    elif at and strange(s):
                        self.odd.append((at, s))
        loose()
        last = max((t for w in f.took for t in w), key=lambda t: t.cy, default=None)      # 유리 글 바로 아래에 가로 괘선 없이 같은 크기·같은 왼끝으로 적은 'CW-3': 다음 칸의 부호 줄이 아니라 이 칸의 줄일 수 있다
        self.code += [c for c, q, it in pg.tags if last is not None and it is None and not isinstance(last, _ML) and 0 < (q[1] + q[3]) / 2 - last.cy <= 4 * last.h and abs(q[0] - last.x0) <= 0.5 * last.h
                      and q[3] - q[1] <= 1.3 * last.h and not any(last.cy < y < (q[1] + q[3]) / 2 for y in pg.hrules(q[0], q[2], 0.9))]

    def touch(self, pg, f, t):
        """읽은 유리 글에 붙어 있는 줄이면 그 자리: '사이'(유리 글 두 줄의 사이), '아래'·'위'(글자 높이의 4배 안, 사이에 가로 괘선 없음), '옆'(같은 줄 오른쪽). 아니면 ''.
        숫자뿐인 줄은 유리 글 사이에 있을 때만 본다(치수·번호)."""
        own = [u for w in f.took for u in w if not isinstance(u, _ML)]
        on = [u for u in own if u.x0 < t.x1 and t.x0 < u.x1 or abs(t.x0 - u.x0) <= 4 * pg.h]
        if on and min(u.cy for u in own) + 0.5 * t.h < t.cy < max(u.cy for u in own) - 0.5 * t.h:
            return "사이"
        if not re.search(r"[가-힣]|[A-Z]{2}|[X×*]\s*\d", t.s, re.I):
            return ""
        for u in on:
            if 0.5 * u.h < abs(t.cy - u.cy) <= 4 * u.h and not any(min(t.cy, u.cy) < y < max(t.cy, u.cy) for y in pg.hrules(max(t.x0, u.x0), max(min(t.x1, u.x1), max(t.x0, u.x0) + pg.h), 0.9)):
                return "아래" if t.cy > u.cy else "위"
        return "옆" if self.beside(pg, f, t, t.x1 + pg.h) else ""

    def beside(self, pg, f, t, right):
        """읽은 유리 글과 같은 줄 오른쪽에 따로 쓴 글인가(다음 부호나 세로 괘선 앞까지, 글자 높이의 15배 안)."""
        for w in f.took:
            for u in w:
                if abs(t.cy - u.cy) <= 0.5 * u.h and 0 <= t.x0 - u.x1 <= 15 * pg.h and t.x0 < right - 0.3 * pg.h \
                        and not any(u.x1 - 0.3 * pg.h < v < t.x0 + 0.3 * pg.h and a <= u.cy <= b for v, a, b in pg.lines.v):
                    return True
        return False

    def under(self, pg, i, f, t):
        """두 부호가 같이 쓰는 합친 사양 칸에서 자기 유리 글에 딸린 줄인가: 그 글 폭에 걸치거나 같은 줄 오른쪽이고, 더 가까운 다른 유리 글이 없다(거리가 같으면 두 부호가 다 제 것으로 보아 보류).
        혼자서도 뜻이 서는 줄('하부 : 금속판', '문짝')은 유리 글 위아래 글자 높이의 8배 안에 있는 것만.
        세로 괘선이 아예 없는 표(그림 칸의 괘선으로 끊은 것이 아님)에서는 다음 부호 자리부터가 옆 칸이다."""
        own = [u for w in f.took for u in w]
        if pg.open[i] is None and t.x0 >= pg.block[i][1] - 0.3 * pg.h and not any(u.x0 >= pg.block[i][1] for u in own):
            return False
        if not (any(u.x0 < t.x1 and t.x0 < u.x1 for u in own) or self.beside(pg, f, t, t.x1 + pg.h)) or is_glass(t.s) or not tail_row(norm(t.s).upper()) and all(abs(t.cy - u.cy) > 8 * u.h for u in own):
            return False
        far = lambda u: max(u.x0 - t.x1, t.x0 - u.x1, 0) + max(u.y0 - t.y1, t.y0 - u.y1, 0)
        return min(map(far, own)) <= min((far(u) for u in pg.glass if u not in own), default=9e9)

    def joined(self, lines):
        """딸린 줄을 제자리에 넣은 유리 글 줄 목록."""
        return [x for k, s in enumerate(lines) for x in self.pre.get(k, []) + [s] + self.tail.get(k, [])]


def _last_door(pg, f, texts, z, label, layers, rows, mine=(), said=()):
    """새로 채우기 직전의 마지막 문: 자기 칸 유리 글과 거기 딸린 줄, 자리·문짝을 말하는 줄('하부 : 금속판')이 아는 말로 끝까지 읽히고 이름과 맞는가. 까닭 또는 ''. 이름은 바꾸지 않는다."""
    more = [s for _, s in f.below + f.lead + f.stray + f.off]
    s = one_text(f.lines + more)
    bad = check(s, label, layers)
    if bad:
        return bad
    if rows.tail or rows.pre:
        s = one_text(rows.joined(f.lines) + more)
        bad = check(s, label, layers)
        if bad:
            return f"유리 글에 딸린 줄('{' / '.join(x for d in (rows.pre, rows.tail) for v in d.values() for x in v)[:40]}')까지 이어 읽으면 맞지 않음 — {bad}"
    gap = [x for d in (rows.pre, rows.tail) for v in d.values() for x in v if any(w.k in ("g", "s") for w in words(x)[0])]
    if layers == 2 and gap and not re.search(r"복층|삼중", label):      # '외부:6T … / 단열간봉 / 내부:6T …' 는 두 겹이 아니라 복층유리 한 장일 수 있다
        return f"외부·내부 유리 글에 공기층·간봉 글('{' / '.join(gap)[:40]}')이 딸림 — 복층유리 한 장인지 두 겹인지 확인"
    ls = [norm(x).upper() for x in f.lines]
    if any(a == b for a, b in zip(ls, ls[1:])) or twice(one_text(f.lines)):      # one_text 는 이어진 같은 줄을 하나로 읽는다
        return "같은 유리 글이 두 번 적힘 — 두 겹인지 확인"
    ws = words(s)[0]
    q = [w.s for w, v in zip(ws, ws[1:] + [None]) if w.k in ("door", "zone") and w.d == 0 and not (v is not None and v.k in ("k", "n") and _SPAN.search(w.s))
         and not any(r and re.sub(r"\s", "", w.s).upper() in re.sub(r"\s", "", r).upper() for r in list(said) + rows.role)]
    if q:                                          # 'THK24 로이복층유리 / 측면': 자리 이름이 어느 유리에도 안 붙었다
        return f"유리 글에 적힌 자리({'·'.join(dict.fromkeys(q))})가 어느 유리의 것인지 모름"
    q = foreign("\n".join([s] + rows.code), mine)
    if q:
        return f"유리 글에 다른 창의 부호({', '.join(q)})가 적혀 있음 — 이 부호의 글인지 확인"
    if rows.lost:
        return f"유리 이야기인 줄('{' / '.join(rows.lost)[:40]}')이 유리 글과 떨어져 있어 어느 유리의 것인지 모름"
    if rows.odd:
        return f"유리 글 {rows.odd[0][0]}에 뜻을 모르는 줄이 있음('{' / '.join(s for _, s in rows.odd)[:40]}') — 유리 범위와 겹수 확인"
    for t in rows.place + (rows.sides if layers == 1 else []):      # 두 겹으로 센 창에서 '외부 : AL 미서기창, 내부 : PVC 미서기창' 은 두 창틀의 이름이다
        bad = other_row(t)
        if bad:
            return bad
    own = [t for t in texts if not is_glass(t.s) and not _COMMON.match(t.s) and not _LEAD_NO.match(t.s)]
    near = lambda t: any(abs(t.cy - w.cy) <= 12 * t.h for r in f.took for w in r)      # 안팎만 적은 줄은 유리 글 가까이나 그림 안에 있는 것만(멀면 부호를 못 읽은 아래 칸의 그림 제목이다)
    side = [t.s for t in own if SIDE_ROW.match(t.s) and (z.infig(t) or near(t))]
    for t in _beside(pg, f, rows.ids) + side:
        bad = other_row(norm(t).upper())
        if bad:
            return bad
    return ""


def _grille(it, texts):
    """명칭·재료가 그릴·루버·셔터·갤러리인데 유리 글이 같이 있으면 그 까닭. 어디까지 유리인지 글로는 모른다."""
    from .derived import _NG_WIN, ng_mat, spec_of
    name = norm(getattr(it, "name", "") or "")
    own = [t.s for t in texts if not is_glass(t.s) and not _LEAD_NO.match(t.s) and not _COMMON.match(t.s)]
    own = [name] + own + ([norm(spec_of(it))] if not own else [])
    hit = next((s for s in own if ng_mat(s, s is name) or "갤러리" in s), None)      # '상부 : 갤러리': 여기서는 유리 글이 있는 창의 자기 칸이라, 방 이름일 수 있어도 사람이 본다
    if hit is None:                               # 한 줄에 같이 적힌 것: '상부: AL 루버 / 하부: T24 복층유리'
        mix = next((t.s for t in texts if is_glass(t.s) and ng_mat(t.s) and not _LEAD_NO.match(t.s) and not _COMMON.match(t.s)), None)
        return mix and f"유리 글에 다른 재료('{ng_mat(mix).group(0)}')가 같이 적힘({mix[:50]}) — 어디까지 유리인지 확인"
    win = next((s for s in own if _NG_WIN.search(s) and not re.search(r"그\s*릴\s*고정\s*창", s)), None)
    if win:
        return f"그릴·루버와 창이 한 칸에 같이 적힘({hit[:30]}{' / ' + win[:30] if win != hit else ''}) — 유리 범위 확인"
    return f"명칭·재료가 '{hit[:30]}' 인데 유리 글이 같이 있음 — 유리가 있는 창인지, 어디까지 유리인지 확인"


_NOT_TWIN = re.compile(r"제외|별도|아님|아닌|해당\s*없|미적용|미포함")


def _ply_clash(it, texts, twin):
    """두 겹이라는 글과 어긋나는 글('단창', '이중창 별도')이 자기 칸에 같이 있으면 그 글. twin: 두 겹으로 본 근거 글."""
    for s in [norm(getattr(it, "name", "") or "")] + [t.s for t in texts]:
        if s and not _COMMON.match(s) and (_ONE.search(s) or s == twin and _NOT_TWIN.search(s)):
            return s
    return None


def _next_text(pg, i, f):
    """읽은 유리 글이 옆 칸 것일 수 있으면 그 까닭(없으면 None).
    ① 한 줄로 읽은 글에 자기 두께가 적힌 유리 글이 둘이고, 사이를 세로 괘선이 가르거나 글자 높이의 15배 넘게 떨어져 있다.
    ② 세로 괘선이 없는 표: 글이 이 부호보다 같은 줄의 다음 부호에 더 가깝고, 부호 간격만큼 왼쪽 같은 높이에도 유리 글이 있다."""
    h, q = pg.h, pg.tags[i][1]
    for w in f.took:
        g = [t for t in w if is_glass(t.s) and _TOTAL.search(t.s)]
        for a, b in zip(g, g[1:]):
            if b.x0 - a.x1 > 15 * h or any(a.x1 - 0.3 * h < v < b.x0 + 0.3 * h and y0 <= a.cy <= y1 for v, y0, y1 in pg.lines.v):
                return "떨어져 있는 유리 글 둘을 한 줄로 읽음(하나는 옆 칸 것일 수 있음) — 이 부호의 글인지 확인"
    row = sorted((q2[0], j) for j, (_, q2, _) in enumerate(pg.tags) if q2[0] > q[2] and j not in pg.block[i][4] and abs((q2[1] + q2[3] - q[1] - q[3]) / 2) <= 3 * h)
    for t in [w[0] for w in f.took if w] if row else []:
        x = row[0][0]
        if q[2] < t.x0 < x and x - t.x0 < t.x0 - q[0]:
            for u in pg.near(t.cy - 0.3 * h, t.cy + 0.3 * h):
                if abs(u.x0 - (t.x0 - x + q[0])) <= 0.5 * h and is_glass(u.s) and not any(u.x0 < v <= t.x0 and a <= t.cy <= b for v, a, b in pg.lines.v):
                    return "칸을 가르는 세로줄이 없는 표에서 유리 글이 옆 부호에 더 가까움 — 이 부호의 글인지 확인"
    return None


def _judge(pg, it):
    """부호 하나의 판정 → glass_row 결과."""
    from .pieces import glass_area
    r = read(pg, it)
    w, hgt = it.width, it.height
    pa = glass_area(it)
    area = (pa if pa is not None else w * hgt / 1e6) if pa is not None or (w and hgt) else None      # 자르지 않는다: 합계(derived)와 같은 값
    out = {"state": "못읽음", "text": r["text"], "label": r["label"], "layers": 1, "why": r["why"], "flags": list(r["flags"]), "area": area, "at": r["at"], "alt": []}
    if r["label"] is None:
        return out
    p, own = getattr(it, "mini_parent", None), it
    if p:                                          # 칸 안 작은 표의 변형 부호: 그림은 부모 부호의 것
        own = next((x for x in pg.items if x.code == (p if isinstance(p, str) else getattr(p, "code", None)) and x is not it), it)
        if own is not it:
            out["flags"].append(f"{own.code} 와 같은 칸(그림은 {own.code} 크기로 봄)")
    i = next((n for n, x in enumerate(pg.tags) if x[2] is own), None)
    out["state"] = "보류"
    if area is None or not w:                      # 폭이 없으면 조각 규격이 있어도 derived 가 면적을 내지 않는다
        out["why"] = "유리 종류는 읽었으나 폭·높이가 없어 면적을 못 냄"
        return out
    if i is None:
        out["why"] = "유리 범위를 재지 못함: 부호 자리를 못 찾음"
        return out
    texts, z = _own_texts(pg, i)
    rows = _Rows(pg, i, r["found"], z)
    mine = [it.code, own.code] + [pg.tags[j][0] for j in pg.block[i][4]]
    hold = []
    x = _next_text(pg, i, r["found"])
    if x:
        hold.append(x)
    fig = z.figx
    texts += [t for t in pg.leads or () if _leader(pg, t, fig)]      # 그림을 가리키는 멀티리더 글도 자기 칸 글이다
    fire = next((s for s in [norm(getattr(it, "name", "") or "")] + [t.s for t in texts] if FIRE.search(s) and not _COMMON.match(s)), None)
    if fire and not (re.search(r"방화|내화", r["label"]) and re.search(r"\d", r["label"])):
        hold.append("방화창 — 유리 사양·적용 범위 확인")
    out["layers"], fl, twin = _layers(it, texts, r)
    out["flags"] += fl
    x = _grille(it, texts)
    if x:
        hold.append(x)
    x = _other_rows(texts, z)
    if x:
        hold.append("사양 행에 다른 재료가 적힌 자리가 있음: " + ", ".join(s[:40] for s in x[:3]) + " — 유리 범위 확인")
    x = _ply_clash(it, texts, twin) if out["layers"] == 2 else None
    if x:
        hold.append(f"이중창과 어긋나는 글이 같이 있음({x[:40]}) — 겹수 확인")
    if r.get("src") == "그림 지시선" and not r["found"].boxed:
        hold.append("유리 글의 지시선 끝이 창틀 안인지 재지 못함")
    fw, fh = (own.width, own.height) if own.width and own.height else (w, hgt)      # 그림(부모)의 크기
    q = _said_size(texts, fw, fh) if fw and fh else None
    if q:
        hold.append(f"부호 칸에 적힌 크기({q.strip()[:40]})가 {_num(fw)}×{_num(fh)} 와 다름")
    said = [u.role or _suffix_role(u) for u in r.get("units") or ()]
    if any(rows.role) and not any(said):           # 유리 글 바로 앞(왼쪽·위)에 따로 쓴 짝 이름도 그 글의 자리를 말한다('문' / 'THK12 강화유리')
        said = [",".join(r for r in rows.role if r)] if len(said) == 1 else list(rows.role)      # 두 줄로 적은 유리 하나의 한 줄에만 붙은 이름도 그 유리의 것이다
    elif any(rows.role):                           # '문' / '외부 : THK12 강화유리': 따로 쓴 이름과 유리 글에 적힌 이름이 다르면 둘 다 그 유리의 것이다
        more = [r if r and not re.fullmatch(r"문,창문?|창문?,문", r) and not any(q and _bare_name(r) in _bare_name(q) for q in said) else None for r in rows.role]      # '문 / 창' 은 사양 행의 머리다
        if len(said) == 1:
            said = [",".join([said[0] or ""] + [r for r in more if r]).strip(",")]
        elif len(said) == len(more):
            said = [",".join(x for x in (q, r) if x) or None for q, r in zip(said, more)]
        elif any(more):
            hold.append(f"유리 글 옆에 따로 적힌 짝 이름({'·'.join(dict.fromkeys(r for r in more if r))})이 어느 유리의 것인지 모름")
    lost = [re.sub(r"\s+", "", w.s) for w in words(one_text(r["found"].lines))[0] if w.k in ("role", "door") and not any(q and _bare_name(w.s) in _bare_name(q) for q in said)]
    if lost and sum(not q for q in said) == 1:     # 읽는 도중 떨어진 짝 이름('<DOOR> THK12 …', 'THK12 강화유리 (개폐창)')은 짝 이름이 없는 그 유리의 것이다
        said = [q or ",".join(dict.fromkeys(lost)) for q in said]
    elif lost and not all(said):
        hold.append(f"유리 글에 적힌 짝 이름({'·'.join(dict.fromkeys(lost))})이 어느 유리의 것인지 모름")
    odd = _odd_roles(said + rows.role)
    if odd:
        hold.append(f"유리 글에 적힌 짝 이름({'·'.join(odd)})이 창의 어느 칸인지 모름 — 그 칸과 나머지 칸의 유리 확인")
    h2, f2, fr = _extent(pg, i, own, fw, fh, r["label"], texts, z, said, pa)
    if out["layers"] == 2:
        fixed = any(re.search(r"고\s*정|FIX|F\.I\.X", s, re.I) for s in [getattr(it, "name", "") or ""] + [t.s for t in texts if not _COMMON.match(t.s)]) \
            or (fr is not None and any(FIX.match(t.s) and fr.l <= t.cx <= fr.r and fr.t <= t.cy <= fr.b for t in pg.near(fr.t, fr.b)))
        if fixed:
            hold.append("외부·내부 유리가 적힌 창에 고정창이 있음 — 고정 칸도 두 겹인지 확인" if twin == "외부/내부 유리" else "이중창과 고정창이 한 틀 — 고정창의 겹수 확인")
        if any(DOOR_LEAF in x for x in f2) or any(re.search(r"DOOR|도어|(?<![창가-힣])(?:외|쌍|양|편)?(?:여닫이\s*)?문(?![가-힣])", _role_name(q), re.I) for q in (u.role or _suffix_role(u) for u in r.get("units") or ()) if q):
            hold.append("외부·내부 유리가 적힌 창에 문이 있음 — 문짝 유리의 겹수 확인" if twin == "외부/내부 유리" else "이중창과 문이 한 틀 — 문짝 유리의 겹수 확인")
    hold += h2
    out["flags"] += f2
    if all("만 말함 — " in q for q in hold):       # 한 자리 것만 적힌 창은 나머지 자리에 무엇이 적혔는지도 같이 적는다
        x = _last_door(pg, r["found"], texts, z, r["label"], out["layers"], rows, mine, [u.role or _suffix_role(u) for u in r.get("units") or ()])
        if x:
            hold.append(x)
        else:
            q = [s for s in _attached(pg, fr) if not ("스팬드럴" in r["label"] and _SPAN.search(s))] if not hold and fr is not None and 12 not in pg.ease else []
            if q:
                hold.append(f"그림에 붙은 글의 뜻을 모름({', '.join(s[:30] for s in q[:3])}) — 유리가 아닌 칸인지 확인")
            q = _glass_talk(pg, (fr.l, fr.t, fr.r, fr.b) if fr is not None else z.figx, r["found"]) if not hold and 12 in pg.ease else []
            if q:                                  # 이름만 다시 읽을 때: 그림에 붙은 글이 유리를 말하면 넘기지 않는다(창틀을 못 찾은 그림은 그림 칸 안의 글)
                hold.append(f"그림에 붙은 글이 유리·유리 종류·두께를 말함({', '.join(s[:30] for s in q[:3])}) — 그 칸의 유리 확인")
            q = products(one_text(r["found"].lines + [s for _, s in r["found"].lead]), r["label"])
            if q:
                out["flags"].append(f"제품 기호 {'·'.join(q)} 의 유리 종류를 모름(로이 여부 확인)")
    if not hold:
        out["state"], out["why"] = "채움", ""
        if out["layers"] == 1:
            own1 = any(_ONE.search(s) for s in [norm(getattr(it, "name", "") or "")] + [t.s for t in texts] if s and not _COMMON.match(s))      # '단창' 이라고 적힌 창
            ply, one = _ply_check(pg, it, texts, r["label"], fr, any("문짝" in x for x in f2)), "" if own1 else one_side(one_text(r["found"].lines))
            out["ply"], out["side"] = ply or ("전부" if one else None), one
        if pa is None and fr is not None:          # 값은 그대로 두고, 다르게 볼 수 있는 자리와 그때의 면적만 남긴다
            q = _edges(pg, fr) if own is it else None      # 변형 부호의 그림은 부모 크기라 띠 폭을 뺄 수 없다
            if q:
                d = dict(q)
                out["alt"].append((_edge_say(q), "틀이 아니라 다른 재료면", (w - d.get("왼쪽", 0) - d.get("오른쪽", 0)) * (hgt - d.get("위", 0) - d.get("아래", 0)) / 1e6))
            q = _twin_figure(pg, i, fr, z) if own is it else None
            if q:
                out["alt"].append((f"같은 칸에 유리 표시 없는 그림이 하나 더 있고 그 {q[0]}가 {q[1]:,.0f}(이 그림은 {hgt if q[0] == '높이' else w:,.0f})".replace("폭가", "폭이"), "그쪽이 맞으면",
                                   (w * q[1] if q[0] == "높이" else q[1] * hgt) / 1e6))
    else:
        out["why"] = "; ".join(hold)
        if twin == "외부/내부 유리":              # 두 겹이라는 근거가 안팎 유리 글뿐이다('외부:6T … / 12Ar / 내부:6T …' 는 복층유리 한 겹)
            out["flags"] = [PLY_ASK if x == TWIN_FLAG else x for x in out["flags"]]
        if own is it and getattr(fr, "refit", None):
            out["alt"].append((f"띠 합({fr.refit[1]:,.0f}×{fr.refit[2]:,.0f}) 기준", "", fr.refit[1] * fr.refit[2] / 1e6))
    return out


def alt_say(it, q, layers=1, cut=0.0):
    """it.glass_row_ply(겹수 확인)·it.glass_row_alt(다르게 볼 수 있는 면적) → 확인 글. q: 채택 수량(없으면 1개분으로 적는다). 채운 창은 지금 값과의 차이까지, 보류한 창은 참고 면적만.
    cut: 이 부호에서 뺀 문짝 유리 ㎡(다르게 볼 때도 문짝은 빠진다)."""
    gr, out = getattr(it, "glass_row", None) or {}, []
    k, u = (q * layers, "㎡") if q else (layers, "㎡/개")
    ply = getattr(it, "glass_row_ply", None)
    if ply:
        one = getattr(it, "glass_row_side", "")
        why = f"유리 글이 {one} 한쪽만 말해 {'안쪽' if one == '외부' else '바깥쪽'} 유리가 따로 있는지 자기 칸에서 알 수 없음" if one \
            else "플라스틱 창틀의 여닫는 창인데 자기 칸에 이중창 글이 없어 단면도·평면도로만 알 수 있음"
        out.append(f"유리를 한 겹으로 {'냄' if q else '봄'}(겹수 확인. " + (f"두 겹이면 {((gr.get('area') or 0) * k - cut) * 2:,.2f}{u}" if ply == "전부" else "두 겹인 부분이 있으면 더 늘어남")
                   + f") — {why}(두 겹인 부분은 유리주위코킹도 늘어남)")
    for note, cond, a in getattr(it, "glass_row_alt", None) or ():
        d = (a - (gr.get("area") or 0)) * k
        out.append(f"{note} — {cond} 유리 {a * k - cut:,.2f}{u}({'−' if d < 0 else '+'}{abs(d):,.2f})" if cond else f"{note} 참고 면적 {a * k:,.2f}{u}")
    return out


def flag_say(gr):
    """확인 글 목록. 유리를 내지 않은 부호(보류)에는 '자료 추정 기준' 표시를 붙이지 않고(기준으로 낸 수량이 없다) 문짝도 '유리가 들어 있음' 이 아니라 '있음' 으로 적는다."""
    fl = list((gr or {}).get("flags") or [])
    return fl if (gr or {}).get("state") == "채움" else ["이중창(유리를 넣는다면 두 겹)" if x == TWIN_FLAG else x.replace("의 유리가 들어 있음", "이 있음").replace("도 유리로 봄", "이 있음") for x in fl]


def qty_say(it, q):
    """채택 수량이 추정이거나 일람표 개수와 다르면 그 글(새로 채운 유리 면적에도 같은 수량이 곱해지므로). 아니면 ''."""
    basis, sq = str(getattr(it, "qty_basis", "") or ""), getattr(it, "sched_qty", None)
    if q and re.fullmatch(r"일람표(?: \[[^\]]*\])?", basis.strip()):
        return f"평면도에 부호가 없어 일람표 개수 {_num(q)}개로 낸 창"
    if q and "→ 추정" in basis:
        return f"수량이 추정({basis.split(' (')[0]}, 일람표 {'개수 없음' if sq is None else _num(sq)})"
    return f"채택 수량 {_num(q)}개, 일람표 {_num(sq)}개로 다름" if q and sq is not None and abs(sq - q) > 1e-6 else ""


def conf(rules):
    """rules.json 의 자료추정.유리행. 묶음(이름: 값)이 아니면 꺼진 것으로 본다(빈 묶음)."""
    ar = (rules or {}).get("자료추정")
    c = ar.get("유리행") if isinstance(ar, dict) else None
    return c if isinstance(c, dict) else {}


def on(rules):
    c = conf(rules)
    return bool(c and rules["자료추정"].get("사용") and c.get("사용"))


def without(rules):
    """유리행 스위치만 끈 규칙(사본)."""
    ar = (rules or {}).get("자료추정")
    c = ar.get("유리행") if ar and isinstance(ar, dict) else None
    return dict(rules, 자료추정=dict(ar, 유리행=dict(c if isinstance(c, dict) else {}, 사용=False))) if ar and isinstance(ar, dict) else rules


def clear(items):
    for it in items:
        for k in ("glass_row", "glass_row_at", "glass_row_alt", "glass_row_ply", "glass_row_side", "glass_rename", "glass_twin", "glass_bands"):
            if hasattr(it, k):
                delattr(it, k)


def attach(items, rules):
    """유리 이름이 없는 창·커튼월에 it.glass_row 를 붙인다(그 밖의 부호와 스위치 끔이면 붙이지 않는다)."""
    from .derived import glass_label, not_glass, spec_of
    from . import derived as _D
    _D.KS_TITLE = _D.v67_switch(rules, "시험규격글")      # v67: 시험 규격 이름 속의 '셔터' 는 재료가 아니다
    clear(items)
    if not on(rules):
        return
    pages = {}
    for it in items:
        sh = getattr(it, "region_sheet", None)
        if sh is not None:
            pages.setdefault(id(sh), (sh, []))[1].append(it)
    skip = set((rules.get("유리") or {}).get("제외종류") or ())
    for it in items:
        spec = spec_of(it)
        if it.type in skip or not is_window(it, spec) or getattr(it, "glass_review", None) is not None \
                or glass_label(it.glass or spec) is not None:
            continue
        w, h = it.width, it.height
        area = w * h / 1e6 if w and h else None
        blank = {"state": "못읽음", "text": "", "label": None, "layers": 1, "why": "", "flags": [], "area": area}
        sh = getattr(it, "region_sheet", None)
        if sh is None or getattr(it, "tag_box", None) is None:
            it.glass_row = dict(blank, why="일람표에서 부호 자리를 못 찾음")
            continue
        try:
            pg = pages[id(sh)]
            if not isinstance(pg, Page):
                if getattr(sh, "hatches", None) is None:
                    from .dxf_source import sheet_hatches
                    sheet_hatches(sh)
                pg = pages[id(sh)] = Page(*pg)
            it.glass_row = _judge(pg, it) if pg.h else dict(blank, why="부호 글자 높이를 재지 못해 자기 칸을 못 정함")
            it.glass_row_at, it.glass_row_alt, it.glass_row_ply, it.glass_row_side = (it.glass_row.pop(k, None) for k in ("at", "alt", "ply", "side"))
            if it.glass_row["label"] is None and not it.glass_row["text"] and pg.h:
                k, say = not_glass(it, spec)          # 칸에 유리 글이 하나도 없는 부호: derived 의 '뺌'·'미확인' 과 같은 까닭을 쓴다(까닭은 하나)
                if k in ("뺌", "미확인"):
                    it.glass_row["why"] = say
        except Exception as ex:                    # 한 부호를 못 읽어도 나머지는 계속한다(까닭은 남긴다)
            it.glass_row = dict(blank, why=f"유리 행 읽기 실패({type(ex).__name__}: {str(ex)[:80]}) — 유리 글이 있는지 모름", fail=True)
    from .glass_rename import attach as rename     # v66: 이미 이름이 있는 부호
    rename(items, rules)
    from . import twin                             # v66: 이미 이름이 있는 창의 겹수(이름을 정한 뒤에 본다. 실패하면 겹수만 앞 버전 그대로)
    try:
        twin.attach(items, rules)
    except Exception:
        twin.clear(items)
