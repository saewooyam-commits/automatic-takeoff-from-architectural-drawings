"""v64 4차 (2026-12-24): 유리 행을 새로 채우기 직전의 마지막 문.
자기 칸 유리 글을 뜻을 아는 말로 처음부터 끝까지 풀어 보고, 모르는 말이 남거나 두께·구성·종류·안팎이 이름과 안 맞으면 까닭을 돌려준다(glass_row 가 보류로 둔다).
막을 낱말을 세지 않는다(known_words 와 같은 방법). 이름은 바꾸지 않는다: 통과 / 보류만 정한다.

아는 말은 이 파일에만 둔다. 저장된 일람표 421묶음의 유리 글 약 1,900가지에서 뜻이 분명한 것만 뽑았다(근거: work/v64/보고_4차.md).
새 현장에서 모르는 말이 나오면 도면에서 뜻을 확인하고 넣는다. 유리의 종류·범위·겹수를 바꿀 수 있는 말
(갤러리·철판·PLATE·폴리카보네이트·미적용·아님·제외·이하·이상·일부·별도·강화도어·복층세대 따위)은 넣지 않는다."""
import re


def _ko(*w):
    return [re.compile(x, re.I) for x in w]


def _en(*w):
    return [re.compile(f"(?<![A-Z])(?:{x})(?![A-Z])", re.I) for x in w]


def _line(rows):
    """낱말마다 한 줄로 편다(가장 긴 것을 고르려고). 낱말은 줄을 넘지 않는다: '강화유리' 다음 줄의 '문 : …' 은 '강화유리문' 이 아니다."""
    return [(k, p, x if k in (".", "/", "+") else re.compile(x.pattern.replace(r"\s", r"[ \t]"), x.flags)) for k, p, xs in rows for x in (xs if isinstance(xs, list) else [xs])]


_N = r"\d{1,3}(?:\.\d+)?"
_NW = r"(?:창|문)?"
MAX = 80              # 이보다 두꺼운 숫자는 틀·바 규격이다(glass_row._read_clause 와 같은 한계)

# (갈래, 이름에 들어갈 종류, 낱말). 한 자리에서 여럿이 맞으면 가장 긴 것을 쓴다.
#   n 유리 / k 종류·색 / g 가스·공기층 / s 간봉 / f 유리에 붙이는 필름·시트·뒤판 / face 한쪽 면 / p 제품 기호
#   role 문·창의 짝 / zone 창의 자리 / out·in·both 안팎 / code 창 부호
#   m 틀 재료 / bar 틀·바 / fin 마감·색 / hw 철물 / head 행 이름
WORDS = _line([
    ("head", "", re.compile(r"(?<=[부측])\s*유리(?=\s*(?:THK|T\s*[=.]?\s*\d|\d{1,2}\s*(?:T|MM)))", re.I)),      # '외부유리 THK22 …'
    ("head", "", _ko(r"유리(?:\s*(?:사양|두께|종류))?(?=\s*[:=])", r"유리\s*및\s*마감", r"(?:재질|재료|사양|종류|두께)(?=\s*[:\d]|\s*THK)")),
    ("n", "", _ko("유리", r"판\s*유리", "글라스", "그라스")), ("n", "", re.compile(r"GLASS(?![A-Z])", re.I)),
    ("k", "로이", _ko(r"(?:더블|싱글|이중|소프트|하드|하이브리드)?\s*로이")), ("k", "로이", re.compile(r"(?<![A-Z])(?:LOW\s?-?\s?E(?![A-Z])|LOW\s?-?\s?E(?=\s*GLASS)|LE(?![A-Z]))", re.I)),
    ("tri", "로이", _ko(r"(?:트리플|삼중|(?<!\d)3중)\s*로이")), ("tri", "로이", re.compile(r"(?<![A-Z])TRIPLE\s*LOW\s?-?\s?E(?![A-Z])", re.I)),      # 코팅 이름인지 유리가 석 장이라는 말인지는 구성이 같이 적혀야 안다
    ("k", "복층", _ko(r"복층(?!\s*세대)", "페어")), ("k", "복층", _en("PAIR")),
    ("k", "삼중", _ko("삼중", r"(?<!\d)3중(?!\s*창)", "삼복층", "3복층", r"트리플(?!\s*로이)")), ("k", "삼중", _en("TRIPLE")),
    ("k", "강화", _ko(r"강화(?!\s*(?:유리\s*)?(?:도어|도아|문|DOOR))")), ("k", "강화", _en("TEMPERED")),
    ("k", "반강화", _ko("반강화", "배강도")), ("k", "반강화", _en("H/S", "HS")),
    ("k", "접합", _ko("접합")), ("k", "접합", _en("PVB")), ("k", "망입", _ko("망입")),
    ("k", "불투명", _ko("불투명")), ("k", "반투명", _ko("반투명")),
    ("k", "방화", _ko(r"(?:갑종\s*)?방화(?=\s*(?:유리|글라스|복층|삼중|로이|강화|접합|투명|망입|\)))")),
    ("k", "내화", _ko(r"내화(?=\s*(?:유리|글라스|복층|삼중|로이|강화|접합|투명|망입|\)))")), ("k", "내화", _en("FR")),
    ("k", "", _ko("일반", "투명", "맑은", "칼[라러]", "컬러", "투?그린", "브론즈", "블루", "그레이", "소프트", "하드", r"(?:소프트|하드)?\s*코팅", r"단열(?=\s*(?:유리|복층|삼중|로이))")),
    ("k", "", re.compile(r"(?<![A-Z])(?:DOUBLE|HYBRID)(?=\s*(?:LOW|로이))", re.I)), ("k", "", _en("COLOR", "GRN", "CLEAR", "CL", "C", r"SOFT(?:\s*COATING)?", r"HARD(?:\s*COATING)?", "COATING")),
    ("g", "", _ko(r"공기층?", r"(?:아르곤|알곤|아프곤)\s*(?:가스)?\s*(?:주입|충진|충전)?", r"가스\s*(?:주입|충진|충전)?")), ("g", "", _en("AIR", r"AR(?:GON|G)?", "A", r"A\s?/\s?S", "GAS")),
    ("s", "", _ko(r"(?:단열|알루미늄|스[텐테]인?리?스?|(?<![A-Z])(?:AL|SUS|STS)\.?)?\s*간봉", r"(?:트루|단열|플라스틱)?\s*스페이서")),
    ("f", "", _ko(r"(?:비산\s*방지|안전|에칭|방염)\s*필름(?:\s*(?:코팅|부착))?", r"불투명\s*(?:시트|쉬트|필름)지?(?:\s*부착)?", r"백\s*판\s*[넬널]")), ("f", "", _en(r"BACK\s?-?\s?PANEL")),      # 유리 뒤에 대는 판까지
    ("face", "", _ko(r"(?:안쪽|바깥쪽|외부|내부|한쪽|실내측|실외측)?\s*(?:일|양|1|이|2|한)\s*면", r"(?:#\s*[1-6]|(?<!\d)[1-6]\s*번)\s*면")),
    ("p", "", re.compile(r"(?:SKN\s?-?\d+[A-Z]*(?:\s?II)?|PLA\s?ONE|PLA\s?\d+|MCT\s?-?\d+|SWS-U)(?![A-Z\d])", re.I)),
    ("role", "", _ko(r"고정\s*창?", r"픽스\s*창?", r"프로젝트\s*창?", r"미서기\s*(?:단\s*)?창?", r"미닫이\s*창?", r"(?:외|쌍|양)?여닫이\s*" + _NW, r"슬라이딩\s*창?", r"풀다운\s*창", r"틸트\s*앤?\s*턴\s*창?", r"턴\s*창", r"케이스먼트\s*창?", r"오픈\s*창?", r"개폐\s*창(?!호)", r"LIFT\s*(?:&|앤)\s*SLIDING\s*창?",
                     r"소방관\s*진입\s*창", "창문", r"창(?!\s*(?:틀|호))")),
    ("role", "", _en(r"FIX\s*창?", r"F\.I\.X", r"PROJECT\s*창?", r"PRJECT\s*창?", r"P\s*/?\s*J\s*창?", r"OPEN\s*창?", "SLIDING")),
    ("door", "", _ko("문짝", "문", r"세이프\s*도어", r"자동\s*(?:문|도어)", "도어", "도아", "출입문", "편개", "양개", r"미서기\s*문")), ("door", "", _en("DOOR")),
    ("zone", "", _ko(r"(?:상부|하부|중간|측면|좌측|우측|나머지)\s*창?", r"비[젼전]\s*(?:구간|부)?", r"스팬드[럴렐]\s*(?:구간|부)?")), ("zone", "", _en(r"VISION\s*(?:구간)?", "SPANDREL")),
    ("both", "", _ko(r"내\s*[,·./&]?\s*외\s*(?:부|측|창)\s*창?", r"외\s*[,·./&]?\s*내\s*(?:부|측|창)\s*창?")),
    ("out", "", _ko(r"외\s*(?:부|측|창)\s*창?", r"외부측", r"실외측?", r"바깥쪽?", r"외(?=\s*:)")), ("in", "", _ko(r"내\s*(?:부|측|창)\s*창?", r"내부측", r"실내측?", r"안쪽", r"내(?=\s*:)")),
    ("code", "", re.compile(r"(?<![A-Z\d])(?:[A-Z]{0,3}[WDG]\s*-\s*\d{1,3}(?:-\d{1,2})?[A-Z]?|\d{1,3}(?:-\d{1,2})?[A-Z]?\s*/\s*[A-Z]{0,3}[WDG])(?:\s*[,~]\s*(?:[A-Z]{0,3}[WDG]\s*-\s*)?\d{1,3}[A-Z]?(?![\d.]|\s*(?:MM|T)))*\s*(?:용|만|에\s*한함|전용|적용|는|은)?(?![A-Z\d])", re.I)),
    ("m", "", _ko("알[루류]?미늄", "[플프]라스틱", r"합성\s*수지", r"스[텐테탠]인?[레리]스(?:\s*스틸)?", "철제")), ("m", "", re.compile(r"(?<![A-Z])AL(?:\s*\+\s*PS)?(?![A-Z])\.?", re.I)), ("m", "", _en(r"P\.?V\.?C\.?", r"S?ST'L", "SST", "STS", "SUS")),
    ("bar", "", _ko(r"커[튼텐]월(?:\s*룩)?", r"(?:이중)?\s*단열\s*(?:커튼월|바|프레임|후레임)", r"히든\s*(?:단열)?\s*바", r"(?<![가-힣])바(?![가-힣])", r"알[루류]?미늄\s*바(?![가-힣])", "창호", "프레임", "후레임", "창틀", "문틀", r"하이\s*샤시", "샤시", r"프레임\s*보강")), ("bar", "", _en("BAR", "FRAME")),
    ("fin", "", _ko(r"불소\s*수지", r"\d\s*회?\s*코팅", r"(?:불소|분체|정전\s*분체|소부|불소\s*수지)?\s*도장", r"(?:지정)?\s*랩핑", "목무늬", r"지정\s*목\s*위?", r"지정\s*색상?", "색상", "기밀성", r"코팅\s*\d\s*회", r"(?:진|연|짙은|밝은)?\s*(?:하늘|푸른|청|녹|회|은|갈|밤|고동|검정|흰|백|흑)색(?:\s*계열)?", "단열",  "필[름림]", "마감", "헤어라인", "코팅")),
    ("fin", "", _en(r"LIGHT\s*SILVER\s*BLUE", "INTERPON-D")),
    ("hw", "", _ko(r"(?:기타\s*)?(?:부속|표준|창호)\s*(?:철물|물)(?:\s*(?:제작[사자]))?(?:\s*(?:일식|일체))?", r"제작[사자]?\s*(?:일식|일체)", r"(?:개폐\s*창호\s*)?(?:알루미늄\s*)?롤?\s*방충망(?:\s*(?:포함|설치))?")),
    ("size", "", re.compile(r"(?:(?<![A-Z])(?:THK|T)\s*[.=]?\s*)?\d{2,3}\s*(?:MM)?\s*[X×*]\s*\d{2,3}(?:\s*[X×*]\s*\d(?:\.\d+)?\s*T?)?\s*(?:MM)?(?![\dA-Z.])", re.I)),
    ("th", "", re.compile(r"(?<![A-Z\d.])(?:THK|T)\s*[.=:\-]?\s*(" + _N + r")\s*(?:MM|T(?!\s*\d|[A-Z]))?(?![\d.]*\d)|(?<![\d.])(" + _N + r")\s*(?:MM|T(?![A-Z]))", re.I)),
    ("num", "", re.compile(r"(?<![\d.])\d{1,2}(?:\.\d+)?(?![\d.]*\d)")),
    ("+", "", re.compile(r"\+[\s+]*")), (":", "", re.compile(r"[:=;]")), ("-", "", re.compile(r"[-–—]")), ("&", "", re.compile(r"&|·|및")),
    ("(", "", re.compile(r"[(\[{<]")), (")", "", re.compile(r"[)\]}>]")), ("/", "", re.compile(r"[/,\n]")),
    (".", "", re.compile(r"(?<![A-Z])TYP(?![A-Z])", re.I)), (".", "", re.compile(r"[._'\s]+|(?<![^\s/,(])[*※•]")),
])
_JOIN = ("role", "door", "zone", "out", "in", "both", "head", "code")      # 뒤(앞)의 유리 글에 붙는 말
_SIDE = {"out": {"out"}, "in": {"in"}, "both": {"out", "in"}}


class _W:
    __slots__ = ("k", "p", "s", "v", "d")

    def __init__(self, k, p, s, v, d):
        self.k, self.p, self.s, self.v, self.d = k, p, s, v, d


def words(text):
    """글 → (낱말 목록, 모르는 말 목록)."""
    text = re.sub(r"(\d)\s*(MM|T)(?=(?:LE|CL|CLEAR|AR|AIR|GRN|LOW|GLASS)(?![A-Z])|LOW)", r"\1\2 ", text, flags=re.I)         # '6MMCL', '5TLE', '12MMAIR'
    out, bad, i, d, n = [], [], 0, 0, len(text)
    while i < n:
        best = None
        for k, p, rx in WORDS:
            m = rx.match(text, i)
            if m and m.end() > i and (best is None or m.end() > best[2].end()):
                best = k, p, m
        if best is None:                           # 모르는 말: 띄어쓰기·문장부호까지 한 낱말로 적는다
            a = b = i
            while a > 0 and re.match(r"[가-힣A-Z\d]", text[a - 1], re.I):
                a -= 1
            while b < n and re.match(r"[가-힣A-Z\d]", text[b], re.I):
                b += 1
            b = max(b, i + 1)
            bad.append(text[a:b].strip())
            i = b
            continue
        k, p, m = best
        d -= k == ")" and d > 0
        if k != ".":
            v = float(next((g for g in m.groups() if g), 0)) if k == "th" else float(m.group(0)) if k == "num" else None
            out.append(_W("size" if k == "th" and v >= MAX else k, p, m.group(0).strip(), v, d))
        d += k == "("
        i = m.end()
    return out, list(dict.fromkeys(bad))


class _Clause:
    """유리 하나(또는 틀·철물)를 적은 도막: 두께 totals, 구성 sums(합)·gas(공기층 수), 종류 props, 안팎 side."""

    def __init__(self, ws):
        self.ws, self.bad, self.sums, self.gas, self.totals = ws, [], [], None, []
        self.props = {w.p for w in ws if w.p}
        self.side = set()
        used = self._chain()
        self.used = used
        for n, w in enumerate(ws):
            if w.k in _SIDE and n not in used and not self._pane(n):
                self.side |= _SIDE[w.k]
            if n in used:
                continue
            if w.k == "th":
                self.totals.append(w.v)
            elif w.k == "num":
                self.bad.append(f"단위 없는 숫자 {w.s}")
        self.has = lambda *k: any(w.k in k for w in ws)
        self.glass = bool(self.sums or self.props or self.has("n", "p", "tri"))
        if self.glass:
            self._glass()
        else:
            self._frame()

    def _pane(self, n):
        """안팎 낱말이 유리 한 장의 바깥·안쪽 면을 말하는가: 가스·간봉·코팅만 든 괄호 안('(외부:아르곤 주입)')."""
        ws, a, b = self.ws, n, n
        if ws[n].d <= min(w.d for w in ws):
            return False
        while a > 0 and ws[a - 1].d >= ws[n].d:
            a -= 1
        while b < len(ws) and ws[b].d >= ws[n].d:
            b += 1
        q = [w for w in ws[a:b] if w.k not in ("out", "in", "both", ":", "(", ")", "/", "-", "&", "+")]
        return bool(q) and all(w.k in ("g", "s", "f", "face") or w.k == "k" and w.p in ("", "로이") or w.k == "fin" and "코팅" in w.s for w in q)

    def _pieces(self, a, b, d, seps):
        """ws[a:b] 를 깊이 d 의 seps 에서 나눈 자리 목록들(더 깊은 괄호는 그 조각 안에 둔다)."""
        out = [[]]
        for n in range(a, b):
            if self.ws[n].k in seps and self.ws[n].d == d:
                out.append([])
            else:
                out[-1].append(n)
        return out

    def _chain(self):
        """'+' 로 이은 구성(괄호 안은 쉼표도)을 찾아 합과 공기층 수를 적고, 거기 쓴 낱말 자리를 돌려준다."""
        ws, used, groups, stack = self.ws, set(), [], []
        for n, w in enumerate(ws):                 # 괄호마다(안쪽부터), 그리고 괄호 밖
            if w.k == "(":
                stack.append((n + 1, w.d + 1))
            elif w.k == ")" and stack:
                groups.append((True, stack[-1][0], n, stack.pop()[1]))
        groups += [(True, a, len(ws), d) for a, d in reversed(stack)] + [(False, 0, len(ws), min((w.d for w in ws), default=0))]
        num = lambda ps: [n for n in ps if ws[n].k in ("num", "th") and n not in used]
        for inside, a, b, d in groups:
            ps = self._pieces(a, b, d, ("+",))
            if inside and len(ps) == 1:
                ps = self._pieces(a, b, d, ("/",))
            if len(ps) < 2 or not all(num(p) for p in ps):
                continue
            vals = [num(ps[0])[-1]] + [num(p)[0] for p in ps[1:]]
            if any(len(num(p)) > 1 for p in ps[1:-1]) or not all(0.3 <= ws[n].v <= 30 for n in vals):
                continue
            two = len(ps) == 2
            if two and ("접합" not in self.props or any(ws[n].k == "n" for p in ps[:1] for n in p)):
                continue                           # 숫자 둘만 이은 것은 '5+5 접합유리' 뿐이다
            end = next((n for n in ps[-1] if ws[n].k == "/" and n > vals[-1]), b)      # '(6LE+12AR+6CL, 아르곤가스 충진)': 쉼표 뒤의 말은 마지막 층의 것이 아니다
            gas = [k for k, p in enumerate(ps) if any(ws[n].k == "g" and n < end for n in p) and not any(ws[n].k == "n" or ws[n].p == "로이" for n in p)]
            if not gas and not two and "접합" not in self.props and len(ps) in (3, 5) and all(ws[n].v >= 5 for n in vals[1::2]):
                gas = list(range(1, len(ps), 2))
            if gas and gas != list(range(1, 2 * len(gas), 2))[:len(gas)] and not self.props & {"접합"}:
                self.bad.append("구성의 공기층 자리가 맞지 않음")
            self.sums.append(round(sum(ws[n].v for n in vals), 2))
            self.gas = max(self.gas or 0, len(gas))
            last, head = len(ps) - 1, vals[0]
            pane = inside or any(ws[n].k in _SIDE for p in ps[1:] for n in p)      # '(외:6mm…+…)'·'외부:6LE+12A+내부:6CL' 의 안팎은 유리 한 장의 두 면이다
            while head > 0 and ws[head - 1].k in (("k", "g", "tri", ":", "out", "in") if pane else ("k", "g", "tri")) and ws[head - 1].d >= d:
                head -= 1
            for k, p in enumerate(ps):
                stop = next((x for x in p if k == last and x > vals[k] and ws[x].k in ("num", "th")), None)
                for n in p:                        # 층의 낱말(앞 층은 숫자부터, 뒤 층은 다음 숫자 앞까지)
                    if (k > 0 or n >= head) and not (stop is not None and n >= stop):
                        used.add(n)
                if k:
                    used |= {n for n in range(ps[k - 1][-1] + 1, p[0]) if ws[n].k in ("+", "/")}
        return used

    def _glass(self):
        ws = self.ws
        th = sorted(set(self.totals))
        if len(set(self.sums)) > 1:
            self.bad.append("유리 구성이 둘")
        if len(th) > 1:
            self.bad.append("두께가 둘(" + ", ".join(f"{v:g}" for v in th) + ")")
        if th and self.sums and abs(th[0] - self.sums[0]) > 0.05:
            self.bad.append(f"두께 {th[0]:g} 와 구성 합 {self.sums[0]:g} 이 다름")
        if sum(1 for n, w in enumerate(ws) if w.k == "n" and w.d == 0 and n not in self.used) > 1:
            self.bad.append("한 도막에 유리가 둘")
        if not self.has("n", "face") and not th and not self.sums:
            self.bad.append("종류만 따로 적힌 글(" + " ".join(w.s for w in ws)[:20] + ")")      # '… / 접합', ', 하부 강화'
        base = min((w.d for w in ws), default=0)
        for n, w in enumerate(ws):                 # 구성에 안 쓴 '+': 역할끼리('FIX+PJ'), 유리에 붙인 필름, 괄호 안의 두께 없는 구성('(불투명유리+투명유리)') 뿐이다
            if w.k != "+" or n in self.used:
                continue
            a, b = ws[n - 1] if n else None, ws[n + 1] if n + 1 < len(ws) else None
            if a and b and (a.k in _JOIN and b.k in _JOIN or b.k in ("f", "s") or w.d > base and a.k in ("n", "k") and b.k == "k" and not self._numbered(n)):
                continue
            self.bad.append("'+' 로 이은 글")
        for n, w in enumerate(ws):                 # '및' 은 역할·안팎 사이에서만
            if w.k == "&" and not (n and n + 1 < len(ws) and ws[n - 1].k in _JOIN and ws[n + 1].k in _JOIN):
                self.bad.append(f"'{w.s}' 로 이은 글")
        if any(w.k == "m" and not (n + 1 < len(ws) and ws[n + 1].k in ("m", "bar", "size", "fin", "role", "door") or n and ws[n - 1].k == "size") for n, w in enumerate(ws)):
            self.bad.append("유리와 다른 재료가 한 도막에 있음")          # '알루미늄 고정창 THK24 …', '100X45 알루미늄 바 …' 는 틀 이야기다
        if any(w.k == "zone" and w.d > base for w in ws) and any(w.p for w in ws if w.d > base and w.k == "k") and self.has("n") \
                and any(w.k == "zone" and any(u.k == "k" and u.p and u.d == w.d for u in ws[max(0, n - 4):n + 5]) for n, w in enumerate(ws) if w.d > base):
            self.bad.append("일부 자리의 유리만 말하는 글")
        words3 = {w.p for w in ws if w.p in ("복층", "삼중")}
        if self.gas is not None and ("삼중" in words3 and self.gas != 2 or "복층" in words3 and not self.gas):
            self.bad.append(f"구성(공기층 {self.gas})과 이름({'·'.join(sorted(words3))})이 다름")
        if self.has("tri") and not self.gas and "삼중" not in words3:
            self.bad.append(f"'{next(w.s for w in ws if w.k == 'tri')}' 가 코팅 이름인지 삼중유리인지 안 적힘")
        self.pack = "삼중" if (self.gas or 0) >= 2 or "삼중" in words3 else "복층" if self.gas or "복층" in words3 else ""
        if not self.pack and any(w.k == "g" and n not in self.used for n, w in enumerate(ws)):
            self.bad.append("공기층·가스가 적혔는데 한 장 유리로 읽힘")

    def _numbered(self, n):
        """n 번째 낱말이 든 괄호 안에 숫자가 있는가."""
        ws, a, b = self.ws, n, n
        while a > 0 and ws[a - 1].d >= ws[n].d:
            a -= 1
        while b < len(ws) and ws[b].d >= ws[n].d:
            b += 1
        return any(w.k in ("num", "th") for w in ws[a:b])

    def _frame(self):
        """유리가 아닌 도막: 틀·바와 마감, 철물, 색이면 된다. 자리('하부 :')나 문·창의 짝에 재료만 적힌 것은 그 자리가 유리가 아니라는 말이다.
        문짝은 재료에 마감 말이 붙어도('도어 : 1.6T 철제 분체도장') 그 짝이 유리가 아니라는 말이다. 문틀 이야기는 틀·규격·철물이 같이 적힌 것('출입문 : 스텐레스스틸 FRAME')뿐이다."""
        ws = self.ws
        mat, frame = self.has("m"), self.has("bar", "size", "hw", "fin")
        if self.has("zone") and not self.has("bar") or self.has("door") and self.has("m", "fin", "th") and not self.has("bar", "size", "hw"):
            self.bad.append("유리가 아닌 자리")
        elif mat and any(w.k in ("role", "door") for w in ws) and not frame:
            self.bad.append("유리가 아닌 자리")
        elif mat and self.totals and not frame:
            self.bad.append("유리가 아닌 재료")
        elif self.has("+") and not all(ws[n - 1].k in ("size", "m", "bar", "fin", "hw", *_JOIN) for n, w in enumerate(ws) if n and w.k == "+"):
            self.bad.append("'+' 로 이은 글")


def clauses(ws):
    """낱말들을 도막으로 나눈다: 괄호 밖의 '/'·','·줄바꿈, 역할 머리('문 :'), 안팎·역할 괄호로 이어 적은 유리('(외부) 22T … (내부) 22T …')에서."""
    cut, n = [[]], len(ws)
    prefix = None                                 # 괄호 역할이 유리 앞에 붙는 꼴인가('(외부) 22T …')
    i = 0
    while i < n:
        w = ws[i]
        cur = cut[-1]
        if w.k == "/" and w.d == 0:
            cut.append([])
            prefix = None
            i += 1
            continue
        if w.d == 0 and w.k in _JOIN and cur and cur[-1].k != "+" and cur[-1].k not in _JOIN and cur[-1].k != "&":
            j = i                                  # 역할 낱말들 뒤에 ':' 가 오면 거기서 새 도막
            while j < n and ws[j].d == 0 and (ws[j].k in _JOIN or ws[j].k in ("&", "+")):
                j += 1
            if j < n and (ws[j].k == ":" or ws[j].k == "-" and j + 1 < n and ws[j + 1].k == "th") and any(u.k in ("n", "k", "th") for u in cur):
                cut.append([])
                cur = cut[-1]
        if w.k == "(" and w.d == 0:
            j = i + 1
            while j < n and ws[j].k in _JOIN:
                j += 1
            if j > i + 1 and j < n and ws[j].k == ")" and j + 1 < n and ws[j + 1].k == "th":
                if prefix is None:
                    prefix = not any(u.k in ("n", "th") for u in cur)
                if prefix and any(u.k in ("n", "th") for u in cur):
                    cut.append([])
                cut[-1] += ws[i:j + 1]
                if not prefix:
                    cut.append([])
                i = j + 1
                continue
        cur.append(w)
        i += 1
    cut = [c for c in cut if c]
    out, wait = [], []
    for c in cut:                                 # 역할·자리만 적은 도막('고정창,' / 'DOOR :')은 뒤의 도막에, 맨 끝이면 앞 도막에 붙인다
        if all(w.k in _JOIN or w.k in (":", "&", "-", "+") for w in c):
            wait += c
            continue
        if out and not wait and c[0].k == "(" and c[-1].k == ")" and all(w.k in ("num", "th", "g", "k", "+", "(", ")") for w in c) and any(w.k == "+" for w in c) \
                and any(w.k in ("n", "k") for w in out[-1]) and not any(w.k == "+" for w in out[-1]):
            out[-1] += c                           # 'THK24 로이복층유리' 다음 줄의 '(6+12A+6)': 앞 유리의 구성이다
            continue
        soft = out and not wait and all(w.k in ("k", "g", "s", "face", "f") and w.p in ("", "반강화") or w.k in ("(", ")") for w in c)
        if soft and any(w.k in ("n", "k") for w in out[-1]):
            out[-1] += c                           # '…, SOFT', '… / 일면 반강화'
            continue
        out.append(wait + c)
        wait = []
    if wait:
        out = out[:-1] + [out[-1] + wait] if out else [wait]
    return out


_LAB = re.compile(r"(\d+(?:\.\d+)?)T")
_KIND = ("로이", "강화", "반강화", "접합", "망입", "불투명", "반투명", "방화", "내화")


def _kinds(label):
    t, out = re.sub(r"\([^()]*\)", " ", label), set()
    for k in ("반강화", "불투명", "반투명", "로이", "강화", "접합", "망입", "방화", "내화"):
        if k in t:
            out.add(k)
            t = t.replace(k, " ") if k != "강화" else t
    return out


def check(text, label, layers=1):
    """유리 글(줄바꿈 포함) 이 이름 label·겹수 layers 로 끝까지 읽히면 '', 아니면 보류할 까닭."""
    ws, bad = words(text)
    if bad:
        return "유리 글에 뜻을 모르는 말이 있음: " + ", ".join(bad[:6])
    cs = [_Clause(c) for c in clauses(ws)]
    say = [x for c in cs for x in c.bad]
    gl = [c for c in cs if c.glass]
    if not say and gl:
        have = {float(v) for v in _LAB.findall(label)}
        for c in cs:                              # 두께만 따로 적은 도막('THK24' / '1층 THK28')은 이름에 있는 두께여야 한다. 틀·바의 두께('THK1.6 스틸')는 재료가 같이 적힌다
            if not c.glass and c.totals and not c.has("m", "bar", "size", "fin", "hw"):
                say += [f"유리 글과 이어지지 않은 두께 {v:g}" for v in c.totals if min((abs(v - h) for h in have), default=99) > 0.05]
        got = {v for c in gl for v in (c.totals or c.sums[:1])}
        if any(min((abs(v - h) for h in have), default=99) > 0.05 for v in got):
            say.append("이름에 없는 두께 " + ", ".join(f"{v:g}" for v in sorted(got) if min((abs(v - h) for h in have), default=99) > 0.05))
        props = {p for c in gl for p in c.props}
        lab = _kinds(label)
        miss = [k for k in _KIND if k in props and k not in lab] + [k for k in _KIND if k in lab and k not in props]
        if miss:
            say.append("이름과 다른 종류 글 " + ", ".join(f"'{k}'" for k in miss))
        same = {}
        for c in gl:                              # 두께가 같은데 자리마다 종류가 다른 유리는 한 이름으로 낼 수 없다('(FIX) 24T 로이복층 (OPEN) 24T 복층')
            for v in (c.totals or c.sums[:1])[:1]:
                same.setdefault(v, set()).add(frozenset(c.props | {c.pack}) - {""})
        if any(len(s) > 1 for s in same.values()):
            say.append("두께가 같고 종류가 다른 유리가 같이 적힘")
        packs = {c.pack for c in gl}
        want = "삼중" if "삼중" in packs else "복층" if "복층" in packs else ""
        if want != ("삼중" if "삼중" in label else "복층" if "복층" in label else ""):
            say.append(f"장수가 이름과 다름({want or '한 장'})")
        side, both = set().union(*(c.side for c in gl)), set().union(*(c.side for c in cs))
        if layers != 2 and any(not c.glass and len(c.side) > 1 and all(w.k in (*_SIDE, "/", "&", "(", ")", ":", "-") for w in c.ws) for c in cs):      # 안팎만 따로 적은 줄('(내·외부)', '(내부창/외부창)')
            return "유리 글에 외부·내부가 같이 적혔는데 두 겹인지 못 읽음 — 겹수 확인"
        if side and layers != 2 and (len(both) > 1 or len(gl) > 1):      # 한쪽만 적힌 유리 하나('외부: THK22 복층유리')는 적힌 대로 한 겹(one_side: 겹수 확인 글을 붙인다)
            return "유리 글에 외부·내부가 같이 적혔는데 두 겹인지 못 읽음 — 겹수 확인" if len(side) > 1 else f"유리 글이 {'외부' if 'out' in side else '내부'} 유리만 말함 — 겹수 확인"
    return "유리 글이 이름과 끝까지 맞지 않음: " + "; ".join(dict.fromkeys(say)) if say else ""


def one_side(text):
    """유리 글이 한쪽 유리 하나만 말하면 '외부'(또는 '내부'), 아니면 ''."""
    return next(("외부" if "out" in c.side else "내부" for c in (_Clause(c) for c in clauses(words(text)[0])) if c.glass and len(c.side) == 1), "")


SIDE_ROW = re.compile(r"\W*(?:(?:외|내|실외|실내|옥외|옥내|바깥|안)[부측쪽장]{0,2}\s*(?:창|유리)?|OUT(?:SIDE|ER)?|IN(?:SIDE|NER)?)\W*$", re.I)      # 안팎만 적은 줄('외부창', '<내측 창>')

# ---- 자기 칸의 사양 줄 가르기(괘선·줄 간격은 보지 않는다. 읽는 차례와 짝짓는 일은 glass_row._spec_rows)
_BUL = r"^(?:[*※•·\-–—.\s(\[<]|\d{1,2}\s*[.)](?!\d))*"      # 번호 뒤의 빈칸은 앞 갈래가 읽는다(두 갈래가 같은 빈칸을 읽으면 '1. 1. 1. …' 에서 시간이 지수로 는다)
_PLACE = (r"(?:(?:창|문)?\s*[상하]\s*(?:부(?!\s*층)|단|판)|중\s*(?:간(?!\s*층)|단|앙\s*부)|측\s*(?:면(?!\s*도)|부|판)|[좌우]\s*측(?!\s*면(?!\s*[:=]))|나머지|일부|층간\s*부?|기둥\s*부|비[젼전]|스[팬펜]드[럴렐]|VISION|SPANDREL)")
_LEAF = r"(?:문\s*짝|문(?!\s*(?:틀|짝))|DOOR|도어|도아|출입\s*문|방화\s*문|편개\s*문?|양개\s*문?|(?:외|쌍|양|편)?\s*여닫이\s*문|미서기\s*문|(?:세이프|강화|자동)\s*(?:도어|문))"
PLACE_ROW = re.compile(_BUL + r"(?:" + _PLACE + r"(?=\s*[^\s)\]>])|" + _LEAF + r"(?=\s*[:=\-(/,]|\s+[^\s)\]>]|[은는]\s))", re.I)      # 창의 한 자리나 문짝으로 시작해 무엇을 더 말하는 줄('하부 : …', '하부철판', '문 : …')
SIDE_LEAD = re.compile(_BUL + r"(?:외|내|실외|실내|옥외|옥내)\s*(?:부|측|창)\s*(?:창|측)?(?:\s*[:=\-)\]>]\s*|\s+|(?![에의로와과은는이가도를]))[^\s:=)\]>\-]", re.I)      # 안팎으로 시작해 무엇을 더 말하는 줄('내부 : 목재창')
_CODE = re.compile(r"(?:[A-Z]{0,3}[WDG]\s*-\s*\d{1,3}(?:-\d{1,2})?[A-Z]?|\d{1,3}(?:-\d{1,2})?[A-Z]?\s*/\s*[A-Z]{0,3}[WDG])\s*(?:용|만|전용|적용)?", re.I)
PANEL_ROW = re.compile(r"철판|강판|금속\s*판|동판|석판|(?:알루미늄|스[텐테]인?[리레]?스)\s*판|알루미늄\s*(?:시트|쉬트)|PLATE|판\s*넬|패\s*널|PANN?EL|석\s*재|화강석|대리석|벽돌|아크릴|폴리\s*카보|합판", re.I)      # 유리 대신 끼우는 판
PANEL_FRAME = re.compile(r"보강|프레임|후레임|FRAME|[창문]\s*틀|(?<![A-Z])BAR(?![A-Z])|바(?![가-힣])|백\s*판|BACK", re.I)      # 창틀 이야기인 판('THK1.6 보강철판', '판넬용 플라스틱 바')
PANEL_AT = re.compile(r"까지|이[하상]|부분|일부|구간|(?:고정|개폐)\s*[부창]|(?<![A-Z])(?:FIX|OPEN)(?![A-Z])|(?<![A-Z])(?:E\.?L|H)\s*[=.]?\s*\d|" + _PLACE, re.I)      # 창의 어디까지인지 말하는 글. 자리 말이 없는 판('PL-4.5T 철판')은 창틀 이야기일 수 있어 지금처럼 둔다
_FLOOR = r"(?:(?:지상|지하|옥탑|최상|기준|각|전|B)\s*)?(?:\d{1,2}\s*(?:층|F)?(?:\s*[~∼,.\-/]\s*(?:(?:지상|지하|옥탑|B)\s*)?\d{1,2})*\s*)?(?:층|F(?![A-Z]))"
_LIMIT = re.compile(r"(?:제외|미\s*적용|미\s*포함|별도(?:\s*(?:공사|산출|시공|구매|발주))?|(?<=[\s\d가-힣])만|한함|한정|전용|동일|같음|상동|공통|없음|아님|불가|이상|이하|미만|초과|적용|해당|변경|동등품|상당품)[\s.)\]>]*$")
NEG_ROW = re.compile(r"제외|미\s*적용|미\s*포함|별도|아님|불가|없음|이상|이하|미만|초과|한함|한정|전용|[\d가-힣]만(?![가-힣])")      # 범위를 줄이는 줄. '동일' 과 층은 아니다
_TOPIC = re.compile(_BUL + r"(?:" + _FLOOR + r"\s*(?:은|는|만|제외|이상|이하|부터|까지|$|[)\]>:]|(?:THK|T)\s*[.=]?\s*\d|\d{1,2}(?:\.\d+)?\s*(?:MM|T)(?![A-Z]))|[가-힣A-Z\d]+[가-힣](?:은|는)\s+\S)", re.I)
FLOOR_SAY = re.compile(_BUL + _FLOOR + r"\s*(?:은|는|만)?[\s:=,/()\-–—]*(?:단\s*창|홑\s*창|이중|두\s*겹|한\s*겹|(?:THK|T)\s*[.=]?\s*\d|\d{1,2}(?:\.\d+)?\s*(?:MM|T)(?![A-Z]))", re.I)      # 층마다 유리·겹수가 다르다는 줄('1층은 단창')
_ALONE = re.compile(r"난간|기밀|열\s*관류|에너지|형별|등급|성능|배연|유효|W\s*/\s*(?:M|㎡)|커[튼텐]\s*박스|KS\s*F|법적|기준|규정", re.I)      # 유리와 상관없이 혼자 뜻이 서는 이야기
_MARK = re.compile(r"\W*+(?:(?:[A-SU-Z]\s*\d{1,3}[A-Z]?|[1-4]\s*[A-Z])(?![A-Z\d])(?:\s*(?::\s*)?\d+\s*/\s*\d+)?\W*+)+", re.I)      # 문 번호·축척 머리('A41', 'A3 : 1/60', '1A'): 공기층의 A 가 아니다. 사이의 기호는 한 자리에서만 읽는다
_TAILK = ("g", "th", "num", "k", "s", "f", "face", "p", "tri", "out", "in", "both", "n", "+", "/", "(", ")", ":", "-", "&")


class CODE_ROW:
    """창 부호만 적은 줄('(AW-3)', 'AW-1, AW-2'): 줄 전체가 부호와 기호뿐인가. 부호 하나를 읽고 닿는 자리를 적어 가며 앞에서부터 한 번만 본다.
    정규식 '(부호)+' 하나로 적으면 붙여 쓴 부호('11/WW-11/WW-…')를 나누는 방법이 부호마다 배로 늘어 멈춘다."""

    @staticmethod
    def match(s):
        s = re.sub(r"\s+", " ", s)
        skip = lambda i: next((k for k in range(i, len(s)) if re.match(r"\w", s[k])), len(s))
        at, end = {skip(0)}, False
        for i in range(len(s)):
            if i in at and _CODE.match(s, i):
                new = {skip(j) for j in range(i + 3, min(i + 17, len(s)) + 1) if _CODE.fullmatch(s, i, j)}      # 부호 하나는 17자까지다('AAAW - 123-12A 전용')
                at |= new
                end = end or len(s) in new
        return end


def tail_row(s):
    """혼자서는 뜻이 안 서고 바로 앞줄에 딸린 줄인가: 줄 전체가 괄호, 층·제외·별도·동일, 안팎, 공기층·구성 조각('(1층 제외)', '내,외창 동일', '12AR')."""
    t = re.sub(r"^(?:[*※•·]\s*|\d{1,2}\s*[.)]\s*(?!\d))", "", s.strip())
    if re.fullmatch(r"[(\[<{].*[)\]>}]\s*\.?", t):
        return True
    ws, bad = words(t)
    if len(re.sub(r"\W", "", t)) < 2 or any(w.k in ("m", "bar", "hw", "size", "fin") for w in ws) or _ALONE.search(t) or _MARK.fullmatch(t):
        return False
    if _LIMIT.search(t) or _TOPIC.match(t):
        return True
    return not bad and all(w.k in _TAILK for w in ws) and any(w.k in ("g", "th", "k", "s", "f", "face", "tri", "out", "in", "both", "+") for w in ws) and bool(re.search(r"\d|[가-힣]{2}|[A-Z]{2}", t))


def role_row(s):
    """문짝·창짝·자리 이름만 적은 줄이면 그 글('문', '(고정창)', '상부 :'), 아니면 ''. 사양 행의 머리('문 짝')는 아니다."""
    ws, bad = words(s)
    if bad or not any(w.k in ("role", "door", "zone") for w in ws) or not all(w.k in ("role", "door", "zone") or w.k in ("/", "&", "+", ":", "-", "(", ")") for w in ws) or re.search(r"문\s*짝", s):
        return ""
    return ",".join(w.s for w in ws if w.k in ("role", "door", "zone"))


def role_place(r):
    """짝 이름 글에 문짝이나 창의 한 자리가 들었는가('문', '하부')."""
    return any(w.k in ("door", "zone") for w in words(r)[0])


_NAMED = re.compile(r"[가-힣A-Z]{0,7}\s*(?:문\s*짝|문|도어|DOOR)|창\s*짝|SASH|(?:환기|배연|들|여는|열리는|회전|피난|비상|점검|[TSL]\s*[/&]\s*[TL]|P\s*[-./]?\s*J|PRO?JECT|프로젝트|미서기|미닫이|[외양]?여닫이|슬라이딩|SLIDING|풀다운|턴|VENT|벤트|고정|픽스|개폐|오픈|FIX|OPEN)\s*창?|FIXED|휙스|출입구|DR|[DF]", re.I)


def role_name(s):
    """role_row 가 읽지 못한 짝 이름 꼴의 짧은 줄이면 그 글('문짝', '환기창', 'SASH', 'T/T'), 아니면 ''. 재료·철물·마감·유리 종류가 든 줄과 창 전체의 이름일 수 있는 줄('시스템창', '거실창')은 아니다."""
    t = re.sub(r"^\d{1,2}\s*[.)]\s*(?!\d)|(?<=\w)\s*\([^()]{1,8}\)(?=[\s:]*$)", "", s.strip()).strip(" ()[]{}<>:;=.-·*")
    q = re.sub(r"(?<=\w)\s*(?:유리|GLASS|SASH|LEAF|용|부)$", "", t, flags=re.I)      # '문짝유리', 'FIX GLASS', '개폐부'
    if len(t) > 14 or not _NAMED.fullmatch(q) or not re.fullmatch(r"유리\s*문", q) and any(w.k in ("m", "bar", "hw", "fin", "n", "k", "g", "s", "f", "p", "tri", "size") for w in words(q)[0]):
        return ""
    return "문" if t[:2] == "유리" else t


def both_sides(s):
    """안팎을 같이 말하고 틀·마감 이야기는 아닌 줄인가('내,외창 동일')."""
    ws = words(s)[0]
    return any(w.k == "both" for w in ws) or {"out", "in"} <= {w.k for w in ws}


def glass_piece(s):
    """딸린 줄(tail_row) 가운데 유리·겹수의 조각인가('12AR', 'THK28', '외부', '내,외창 동일'). '(1층 제외)' 처럼 무엇에나 붙는 말은 아니다."""
    ws, bad = words(s)
    return both_sides(s) or not bad and not _LIMIT.search(s) and any(w.k in ("g", "th", "k", "s", "face", "tri", "out", "in", "+") for w in ws)


def twice(text):
    """자리·안팎 말 없이 같은 두께의 유리(또는 같은 구성)를 두 번 적은 글인가: 두 겹이라는 말인지 되풀이해 적은 것인지 모른다."""
    cs = [c for c in (_Clause(c) for c in clauses(words(text)[0])) if c.glass and not c.has(*_JOIN)]
    return any(len(v) > len(set(v)) for v in ([c.totals[0] for c in cs if c.totals], [c.sums[0] for c in cs if c.sums]))


def foreign(text, mine):
    """유리 글에 적힌 다른 창의 부호들. mine: 자기 부호(부모·묶음 부호까지) 글들. 자기 부호가 같이 적혔으면 빈 목록."""
    key = lambda s: {(a or d).lstrip("0") + "/" + (b or c) for a, b, c, d in re.findall(r"(?<![A-Z\d])(?:(\d{1,3}(?:-\d{1,2})?[A-Z]?)\s*/\s*([A-Z]{1,4})|([A-Z]{1,4})\s*-\s*(\d{1,3}(?:-\d{1,2})?[A-Z]?))(?![A-Z\d])", s.upper())}
    own, out = set().union(*(key(m) for m in mine)) if mine else set(), []
    for w in words(text)[0]:
        if w.k != "code" or re.match(r"G\s*-", w.s):
            continue
        k = key(w.s)
        t = next(iter(k)).split("/")[1] if k else ""
        rest = re.sub(r"[A-Z]{1,4}\s*-\s*\d{1,3}(?:-\d{1,2})?[A-Z]?|\d{1,3}(?:-\d{1,2})?[A-Z]?\s*/\s*[A-Z]{1,4}", lambda m: " " * len(m.group(0)), w.s.upper())
        k |= {n.lstrip("0") + "/" + t for n in re.findall(r"\d{1,3}[A-Z]?", rest)}       # 'AW-2,3,4' 처럼 종류 글자를 줄여 적은 것
        lo = re.search(r"(\d{1,3})\s*[~∼]\s*(?:[A-Z]{1,4}\s*-\s*)?(\d{1,3})", w.s.upper())
        if lo and t:
            k |= {f"{n}/{t}" for n in range(int(lo.group(1)), min(int(lo.group(2)), int(lo.group(1)) + 60) + 1)}
        if k & own:
            return []
        out.append(w.s)
    return list(dict.fromkeys(out))


def other_row(text):
    """유리 낱말이 없는 줄(유리 글에 이어 적은 줄, '하부 : …' 처럼 자리를 말하는 줄)이 틀·마감·철물 글로 끝까지 읽히면 '', 아니면 보류할 까닭."""
    ws, bad = words(text)
    if bad:
        return "유리 글에 이어진 줄에 뜻을 모르는 말이 있음: " + ", ".join(bad[:6])
    if ws and all(w.k in _JOIN or w.k in (":", "&", "-", "+", "/", "(", ")") for w in ws) and any(w.k != "head" and w.k in _JOIN for w in ws):
        return f"유리 글 옆 줄('{text[:20]}')이 어느 유리의 자리·안팎을 말하는지 못 이음"
    say = [x for c in clauses(ws) for x in _Clause(c).bad]
    return f"유리가 아닌 자리가 적힌 줄이 있음({text[:40]}) — 유리 범위 확인" if say else ""


def products(text, label):
    """유리 층에 적힌 제품 기호 가운데 로이인지 도면에 안 적힌 것. 이름에 로이가 있으면 물을 것이 없다."""
    if "로이" in label:
        return []
    ws, out = words(text)[0], []
    for n, w in enumerate(ws):
        if w.k == "p":
            a = n
            while a > 0 and ws[a - 1].k not in ("+", "/"):
                a -= 1
            if not any(u.k == "g" for u in ws[a:n]):       # 공기층에 적힌 기호는 간봉이다('14AR(SWS-U)')
                out.append(w.s)
    return list(dict.fromkeys(out))


# ---- 유리 글에 이어진 줄·그림에 붙은 글(유리 글이 아닌 것)이 창틀·철물·마감·장소·수량 이야기로 끝까지 읽히는가.
# 막을 말을 세지 않는다: 여기 있는 말로 다 읽히면 유리와 상관없는 줄이고, 한 낱말이라도 남으면('2겹', '중공층 12', 'SIDE LITE', 'AL SHEET') 유리의 범위나 겹수를 바꾸는 말일 수 있다.
# 근거: 저장된 일람표 421묶음에서 창 유리 글 둘레(위아래 8줄)에 적힌 줄 약 490가지. 갈래마다 한 묶음 - M 틀·재료 / F 마감 / H 철물·부속·시공 / W 창 이름 / L 장소 / Q 수량 / P 성능 / N 행 이름 / V 그림에 붙이는 여는 창·소방 표시
_KNOW = {
    "M": _ko(r"알[루류]?미늄", "[플프]라스틱", r"합성\s*수지", r"스[텐테탠]인?[레리]?스(?:\s*스틸)?|스텐|스틸", r"철제|철재|강재|갈바(?:륨|륨?강판)?|목재|원목", r"프로파일|아존|폴리아미드|구조용?|보조|복합|룩|접기|돌출|착색", r"[이삼]중\s*(?=단열)|단열|열교\s*차단재(?:\s*적용)?", r"커[튼텐]\s*월(?:\s*룩)?", "[히하]든", r"바(?![가-힣])|바(?=위\s)",
             r"[프후]레임|하이\s*[샤샷새섀]\s*[시쉬슈]?|[샤샷새섀]\s*[시쉬슈]|[창문]\s*틀(?:\s*내)?|틀(?![가-힣])", r"(?:내부|외부)\s*(?=(?:THK\s*[\d.]+\s*)?(?:스틸|철판)?\s*보강|무늬목|목무늬)|보강(?:\s*(?:재|철판|철물|바))?|삽입", r"판[넬널]용|방화(?=\s*(?:[프후]레임|창틀))|멀리[언온]|가스켓|실리콘|실란트|코킹|앵글|앙[카커]|브라[켓켙]", r"(?:[이사]|(?<!\d)[24])\s*중\s*(?:미\s*서\s*기\s*|연\s*)?창|(?:사|(?<!\d)4)\s*중(?=\s*(?:미\s*서\s*기|$))", r"(?:\d\s*종\s*)?단\s*(?:일\s*)?창|홑\s*창", r"PL\s*-?\s*[\d.]+\s*T?\s*철판")
         + _en(r"AL(?:\s*\+\s*PS)?", "PS", r"P\.?V\.?C\.?", r"S?S?'?S?T'?L", r"SST|STS|SUS(?:\s*\d{3})?|EGI|GI|STEEL", r"(?:THERMAL\s*)?BAR|FRAME|PROFILE|MULLION|HIDDEN|GASKET|PL(?=\.?\s*보강|\s*(?:단열\s*)?[가-힣]{2,6}\s*창)|SILICONE?|SEALANT|CAULKING|ANGLE|BRACKET|ANCHOR", r"CURTAIN\s*WALL"),
    "F": _ko(r"[불볼]소\s*수지|불소", r"(?:\d\s*회?\s*)?(?:코팅|도장)(?:\s*\d\s*회)?|\d\s*회", r"방청\s*위?|분체|정전|소부|우레탄|페인트|헤어\s*라인|미러|아노다이징|산화\s*피막|크롬|도금", r"랩핑|래핑|마감|무늬목?|목무늬|필[름림]지?|띠지", r"(?:PVC|인테리어|무늬목|목무늬|랩핑|래핑|데코|디자인)\s*(?:시트|쉬트)지?|(?:시트|쉬트)지?\s*[랩래]핑", r"지정\s*(?:목|석|색상?|칼라|컬러)?\s*위?(?![가-힣])|지정(?=\s*[불분칼컬])|위(?=\s|$)",
             r"칼[라러]|컬러|유색|색상|(?:외부|내부)?\s*(?:진|연|짙은|밝은)?\s*(?:하늘|푸른|청|녹|회|은|갈|밤|고동|검정|흰|백|흑|동|곤|먹|쥐)색(?:\s*계열)?")
         + _en("COLOR", "PAINT(?:ING)?", "COATING", r"H\s*/?\s*L", "FINISH", r"INTERPON-D", r"LIGHT\s*SILVER\s*BLUE"),
    "H": _ko(r"고급|철물|부속물?|부품|하드웨어|창호|기타|기\s*타|표준|고정(?=\s*철물)|제작[자사에]?|일체[형식]?|일식|건구|(?:레버|막대|매립|숨은\s*손잡이)형|손\s*(?:보호|끼임\s*방지)\s*용?\s*(?:안전)?\s*대?|(?:안전|동작)?\s*(?:감지)?\s*센[서스]|(?:자동문|터치|무선)?\s*스위치|각종|초미세|제품", r"롤(?:스크린)?|방충망|커[튼텐]\s*박스|블라인드|플로어\s*힌지|[가-힣]{0,3}힌지|경첩|정첩|손잡이|핸들|레버|피[봇벗]|(?:도어\s*)?(?:체크|클로[저자]|스톱|스토퍼)|도어\s*[록락]|크[리레]센트|롤러|열쇠|잠금\s*장치|시건\s*장치|안전(?=\s*난간)|개폐\s*(?:기|방식|장치|창호|용)?|난간대?",
             r"(?:개구부(?:분)?|열리는\s*부분|개폐\s*부분?)\s*[:\-]?\s*(?=\S{0,5}\s*방충망)", r"설치|시공|포함|부착|취부|납품")
         + _en("HARDWARE", r"(?:FLOOR\s*)?HINGE", "HANDLE", "LEVER", "LOCK", "CRESCENT", "STOPPER", r"(?:HARDWARE\s*)?SET", r"TURN\s*&\s*TILT", r"TILT\s*&\s*TURN"),
    "W": _ko(r"(?:(?:고정|픽스|(?:외|양|쌍|편)?여닫이|미서기|미닫이|프로젝트?|슬라이딩|케이스먼트|풀다운|시스템|전동|입면|거실|주방|발코니|침실|외부|외벽|일반|소방관\s*진입|배연|환기|완강기)\s*)?창(?:호|문)?(?![가-힣])", r"고정|픽스|(?:외|양|쌍|편)?여닫이\s*문?|미서기|미닫이|프로젝트|슬라이딩|케이스먼트|풀다운|시스템(?:\s*도어)?|[원윈]도우|미니[멀말]|및|겸용?")
         + _en("FIX", "PROJECT", r"P\s*/?\s*J", "SLIDING", "SYSTEM", "MINIMAL", "PANORAMAH", r"W\.?D\.?W?"),
    "L": _ko(r"(?:지상|지하|옥탑|옥상|최상|최하|기준|각|전|상|하|저|고)?\s*(?:\d{1,2}\s*[~∼,.\-]\s*(?:(?:지상|지하|옥탑)\s*)?)*(?:\d{1,2}\s*)?층(?:부(?!터))?", r"(?:지상|지하|옥탑|최상|기준)\s*\d{0,2}|각(?=\s)", r"\d{0,4}\s*호(?:실|기)?(?![가-힣])", r"[A-Z\d]{0,3}\s*-?\s*타입", r"[가-힣A-Z]{0,6}실\s*#?\s*\d{0,2}(?=\W|$|[가-힣]?\s*(?:부분|외부))|[가-힣]{0,8}시설",
             r"(?:수영|주차|체육|공연|운동|강연|작업|하역|전시|예식|헬스|골프|목욕|승강|정류|집하)\s*장|(?:교사|교육|관리|주민|기숙사|숙소|연구|공장|사무|상가|주거|업무|생활|근생|본|별|신|구|주|부|\d{1,4}|[A-Z])\s*동(?![가-힣])|[가-힣]{0,4}(?:점|업소|매장|카페|창고|서고)(?![가-힣])|커뮤니티|[가-힣]{0,8}센터|프로그램|다목적|룸|어린이집|유치원|경로당|식당|강당|서당|체육관|도서관|미술관|박물관|본관|별관|신관",
             r"오피스텔|근생|상가|점포|세대|승강기|홀|로비|복도|현관|발코니|베란다|거실|(?:보조)?\s*주방|침실|안방|욕실|계단(?:\s*참)?|참\s*구간|옥상|옥탑|지붕|테라스|데크|필로티|배식대|(?:[주부]\s*)?(?:출입|탈출|진입|투입|점검)\s*구|비상|피난|방\s*\d{1,2}|택배|민원|통신|화물용?|승객용?|전망용|공용부?|공동|주민|운동|업무|교육|사무|보관|관리|건강|장애인|직원|고객|남자?|여자?|부속|코어|부분|외벽|외기|설치\s*대상",
             r"(?:[동서남북]|도로|주차장|좌|우|전|후|정)\s*측(?!\s*면)|측(?![가-힣])|(?:정|배|좌|우|전|후|[동서남북좌우]\s*측)\s*면(?!도)", r"(?<=[가-힣]\s|\d층)바닥", r"(?<=시설\s|센터\s)[내외]부(?![가-힣]|\s*:)")
         + _en(r"[XY]\s*[\"'”′]\s*\d{1,2}", r"B?\d{1,2}\s*F(?:\s*[~\-]\s*B?\d{1,2}\s*F)?", r"B\d{1,2}", "PH", r"[A-Z\d]{0,2}\s*-?\s*TYPE", r"E\s*/?\s*V", r"EL[EV]{2}\.?", "HALL", "LOBBY", "ROOM", "TOILET", "STAIR", "CORE", "PIT", "[ET]PS", r"[EGFS]\.?\s*L\.?(?:\s*[+\-±]?\s*[\d,.]+)?"),
    "Q": _ko(r"\d{0,4}\s*개소|수량|합?계(?![가-힣])") + _en(r"\d{0,4}\s*E\.?A\.?", "TOTAL"),
    "P": _ko(r"KS\s*[FL]?\s*\d*(?:\s*에\s*의한)?", r"고?기\s*밀\s*(?:성능?)?|수밀\s*(?:성능?)?|내\s*풍압\s*성?|통기량|차음|(?:적용)?\s*열\s*관류율|에너지|효율|성능|동등|\d?\s*등급|방위|시험|성적서|첨부|만족|이상|이하|미만|이내|유효\s*(?:개구\s*)?면적", r"(?:유효\s*(?:개[구폐]\s*)?|개폐\s*)면적(?:\s*[:=(]?\s*\d+(?:[.,]\d+)?\s*(?:M[2²]|㎡)(?![A-Z\d])|\s*\(\s*\))")      # '배연창(개폐면적 : 1.02㎡)': 열리는 넓이. 숫자와 면적 단위(또는 빈 괄호)까지 붙은 것만
         + _en(r"[\d.]*\s*M3\s*/\s*\(?\s*(?:H\s*[.·]?\s*)?M2(?:\s*[.·]?\s*HR?)?\s*\)?", r"[\d.]*\s*W\s*/\s*\(?\s*(?:M2|㎡|M)\s*[·.]?\s*K\s*\)?"),
    "N": _ko(r"재\s*질|재\s*료|사\s*양|규\s*격|크\s*기|치\s*수|위\s*치|용\s*도|실\s*명|명\s*칭|형\s*태|형\s*식|구\s*분|비\s*고|유\s*리|층\s*별|종\s*류|두\s*께|단\s*위|금\s*속|부\s*호|번\s*호|방\s*식|사\s*업\s*명|도\s*면\s*명?|(?:창호\s*)?일람표|상세도?|참조|참고|[정배좌우]\s*측?\s*면도")
         + _en("SIZE", "TYPE", r"(?:SHEET\s*)?NO\.?(?:\s*:?\s*[A-Z]{1,2}\s*-\s*\d{1,4})?", "SPEC", "REMARKS?", "[WH]", "AW|PW|WW|CW|SSW|SSD|SD|ACW|CAW|FSW|PPW", r"(?:DESIGNED|CHECKED|DRAWN|APPROVED)\s*BY|DRAWING|TITLE|ARCHITECT"),
    "V": _ko(r"완강기(?:\s*피난)?|소방관?|진입창?|타격\s*지점|(?:지름|직경)\s*\d+\s*(?:CM|MM)\s*이상(?:의\s*원형으로\s*표시(?:할\s*것)?)?|스티커|부착\s*할\s*것|굴곡점|꺽임\s*부분|배연|전동|수동|자동|연동식", r"(?:바닥\s*)?마감\s*[선면]|바닥\s*마감|유효\s*폭|확보|점자|색\s*띠")
         + _en("OPEN", "KEYMAP", r"F\.?\s*F\.?\s*L\.?", r"\d{1,2}(?:ST|ND|RD|TH)\s*[FS]\.?\s*L\.?", r"R\.?F\.?", r"FIN\.?", r"EQ\.?", "LEVEL", r"TYP\.?"),
}
_KNOW = [(k, re.compile(x.pattern.replace(r"\s", r"[ \t]"), x.flags)) for k, xs in _KNOW.items() for x in xs]
_SIZEN = re.compile(r"(?:(?<![A-Z])(?:THK|THL|T|W|D|H)\s*[.=:\-]?\s*)?\d+(?:[.,]\d+)?(?:\s*(?:MM|M|T))?(?:\s*[X×*]\s*(?:T\s*)?\d+(?:[.,]\d+)?(?:\s*(?:MM|M|T))?)*(?![A-Z\d])", re.I)      # 크기·두께·번호. 되풀이 안에서 빈칸을 읽는 자리는 하나씩만(둘이면 '1 X 1 X 1 …' 에서 시간이 배로 는다)


def strange(s, fig=False):
    """유리 글에 이어진 줄(fig: 그림에 붙은 글)에서 뜻을 모르는 말들. 빈 목록이면 유리와 상관없는 줄이다."""
    s = re.sub(r"\s+", " ", s.strip()).upper()
    if PANEL_ROW.search(s) and not PANEL_FRAME.search(s) and (fig or not re.search(r"\d{2,3}\s*(?:MM)?\s*[X×*]\s*\d{2,3}|[랩래]핑|PL\s*-?\s*[\d.]+\s*T?\s*철판", s)):
        return [s]                                # 유리 대신 끼우는 판
    if fig and re.fullmatch(r"\W*(?:알[루류]?미늄|AL|스[텐테탠]인?[레리]?스|스틸|STEEL|SUS|STS|철제|철재|목재)\W*", s):
        return [s]                                # 그림에 붙은 재료 이름은 그 칸의 재료일 수 있다
    out, got, nums, i, n = [], set(), [], 0, len(s)
    while i < n:
        if not s[i].isalnum():
            i += 1
            continue
        k, e = None, i
        for a, rx in _KNOW:
            m = rx.match(s, i)
            if m and m.end() > e:
                k, e = a, m.end()
        m = _SIZEN.match(s, i)
        if m and m.end() > e:
            nums.append(m.group(0).strip())
            i = m.end()
        elif k:
            got.add(k)
            i = e
        else:                                     # 모르는 말: 그 말이 든 낱말 전체를 적는다
            a, b = (re.search(r"\w*$", s[:i]).start(), i + max(re.match(r"\w*", s[i:]).end(), 1))
            out.append(s[a:b])
            i = b
    if nums and not fig and not got - {"H", "N", "W"} and not out:      # 무엇의 숫자인지 안 적힌 것('12', '설치 2'). 그림에 붙은 숫자는 치수다
        out = nums
    if "P" in got and not re.search(r"KS|기\s*밀|수밀|풍압|통기|차음|관류|에너지|효율|단열|면적|유효\s*폭|방위|시험|성적|등급", s):
        out.append(s)                             # 성능 이야기가 아닌 '이상·이하·미만'
    return list(dict.fromkeys(out))
