"""v66: 이미 유리 이름이 있는 창의 겹수를 일람표 자기 칸의 글에서 읽는다(rules.json 자료추정.유리행.이중창겹수. 끄면 앞 버전과 같다).

앞 버전(derived.legacy_layers)은 일람표에서 모은 사양 글 전체에서 '이중창'·'외부: … 내부: …' 를 찾아, 띄어 쓴 '이중 미서기창'·'내부, 외부: 유리' 를 놓치고
안팎 마감 글이나 이웃 칸 글로 두 겹이 되기도 했다. 여기서는 v64 가 새로 읽은 부호와 같은 기준(glass_row._layers·_judge)으로 자기 칸만 본다.
부호마다 it.glass_twin 을 단다(없으면 앞 버전 그대로). derived.glass_layers 가 이 값을 쓴다:
  layers 쓸 겹수, old 앞 버전 겹수, state 올림(1 → 2) / 내림(2 → 1) / 확인(겹수는 앞 그대로, 확인할 점만), text 근거로 읽은 도면 글, why 까닭

원칙
- 두 겹으로 올리는 것은 미서기만 있는 창에서, 자기 칸의 글이 끝까지 확인된 때만(glass_rename.confirm 과 같은 차례: 유리 글이 자기 칸의 것이고 _judge 가 '채움').
  이중창이라는 창 이름 줄은 아는 꼴(_NAME)로 처음부터 끝까지 읽혀야 하고, 안팎 유리 글만 있으면 안팎이 같은 복층·삼중유리여야 한다.
  고정창·단창 글·문이 섞이면 올리지 않고 앞 값 + '고정창 겹수 확인, 차이 N㎡'.
- 한 겹으로 내리는 것은 자기 칸의 글이 끝까지 확인됐고 한 겹이며, 두 겹을 말하는 글이 자기 칸 어디에도 없을 때만. 아니면 앞 값 + 표시.
- 올린 창의 유리주위코킹은 읽은 한 겹만 낸다(안쪽 유리의 칸 나눔은 일람표에 없다. derived.compute 의 ck). 유리 면적은 창 면적의 두 배를 넘지 않는다.
- 유리 행을 새로 읽은 부호(it.glass_row), 유리 범위 검산을 거친 문 부호(it.glass_review), 문·그릴 부호는 보지 않는다(겹수를 두 번 곱하지 않는다)."""
import copy
import re

from . import derived as D
from . import glass_rename as RN
from . import glass_row as R

STATES = {"올림": "겹수 두 겹으로", "내림": "겹수 한 겹으로", "확인": "겹수 확인", "확정": "겹수 두 겹 확인됨", "띠별": "단면도로 띠별 겹수"}      # '유리_확인자리' 판정 낱말(v67: '확정' 은 앞에도 두 겹이던 고정창 섞인 이중창의 근거를 찾음, '띠별' 은 section_glass)
BOTH = "외부/내부 유리"            # glass_row._layers 가 안팎 유리 글로 두 겹이라 본 때의 근거 글
CAULK = "안쪽 유리 코킹 미포함"
FIXED = "고정창 겹수 확인"
# 이중창이라는 창 이름 줄의 아는 꼴(빈칸을 뺀 글 전체가 맞아야 한다): 창틀 폭·재료·여닫는 방식·마감 + '이중창'·'2중창'·'이중미서기창'.
# 저장 묶음 396개의 이중창 글에서 뽑았다. 틀 이야기('이중창 후레임'·'단열바')·유리 글·다른 창('고정창')·영문 이름이 섞인 줄은 맞지 않아 올리지 않는다
_MOVE = "미서기|미세기|미닫이|슬라이딩"
_TWIN = re.compile(rf"(?:이중|2중)(?:{_MOVE})?창")
_NAME = re.compile(rf"(?>(?:THK|T|W=?)?\d{{2,3}}(?:MM)?|P\.?V\.?C|[플프]라스틱|알루미늄|알미늄|AL|PS|PL|합성수지|목재|복합|단열|칼라|{_TWIN.pattern}|{_MOVE}|창|[-+/,()·]|불소수지(?:\d회)?(?:코팅|도장))++", re.I)
_AGAIN = re.compile(rf"[^창]*(?:{_MOVE})창\((?:이중|2중)창\)")      # 같은 창을 두 번 부른 꼴: '미서기창 (이중창)', '프라스틱 미서기창(2중창)' (저장 묶음에 실제로 있는 두 가지)
_FOUR = re.compile(r"사\s*중|(?<!\d)4\s*중")
_UNKNOWN = re.compile(r"유리 글에 뜻을 모르는 말이 있음: (.+)")
_COMP = re.compile(r"\((?>[^()+]*)\+[^()]*\)")      # 괄호 안에 '+' 로 이어 적은 유리 구성('(5CL+12Ar+5LE)')


def on(rules):
    c = R.conf(rules).get("이중창겹수")
    return bool(R.on(rules) and (c.get("사용") if isinstance(c, dict) else c))


def clear(items):
    for it in items:
        if hasattr(it, "glass_twin"):
            del it.glass_twin


def named(s):
    """이중창이라는 창 이름 줄이 아는 꼴로 끝까지 읽히는가. 한 줄에 창 이름은 하나여야 한다('이중미서기창 + AL 미서기창'·'이중창 / 단열창' 은 창이 둘)."""
    s = re.sub(r"\s", "", s or "")
    if any(re.search(_MOVE, x) and not _TWIN.search(x) for x in re.split(r"[/+,]", s)):      # 'AL 미서기 / PVC 이중창': 이중창이 아닌 도막에 다른 창의 여는 방식
        return False
    return bool(_TWIN.search(s) and _NAME.fullmatch(s) and (s.count("창") == 1 or _AGAIN.fullmatch(s)))


def sliding(s):
    """미서기(미닫이·슬라이딩)창이라는 창 이름 줄이 아는 꼴로 끝까지 읽히는가(창 이름 하나)."""
    s = re.sub(r"\s", "", s or "")
    return bool(re.search(_MOVE, s) and _NAME.fullmatch(s) and s.count("창") == 1)


# 자기 칸에서 창 이름·틀·유리 말고 나오는 글의 아는 꼴(빈칸을 빼고 대문자로 본 글 전체가 맞아야 한다). 올린 창의 실제 칸 글에서 뽑았다
_USE = "오피스텔|근린생활시설|공동주택|주택|세대|방|거실|침실|안방|주방|욕실|화장실|계단실|복도|홀|발코니|다용도실"
_KNOWN = re.compile("|".join((
    r"\d{1,3}[A-Z]?", r"\d{1,2},\d{3}|\d{3,5}",                                  # 부호 번호, 치수
    r"[SFG]\.?L\.?(?:%%P0|±0)?|[상하]부층바닥",                                   # 바닥 기준선
    "PROJECTTITLE|DRAWINGTITLE|NOTE",                                             # 홀로 적힌 표제란·주기 머리(뒤에 글이 붙으면 아니다)
    r"\d+EA|\d+개소(?:\((?:지[상하])?\d+(?:~\d+)?층(?::[A-Z]-TYPE(?:,[A-Z]-TYPE)*)?\))?",      # 개소(층 : 타입)
    "부호및개소|형태및크기|명칭및형식|문틀재료|부속재료|유리및마감",                # 표 머리
    rf"(?:{_USE})(?:[-,·/](?:{_USE}))*",                                          # 쓰는 곳
    r"\(?열관류율\d(?:\.\d+)?W/(?:M2|㎡)\.?K(?:제품사용|이하)?\)?|기밀성\d등급",      # 성능
)))
# 배연창 주기: 배연창 + 유효면적 + 숫자 단위, 그 밑줄 '(1M2이상)'. 창의 종류나 짝을 말하는 글이 아니다. '배연창' 만 적힌 줄·'배연창(프로젝트)' 는 다른 여는 방식의 짝일 수 있어 넣지 않는다
_VENT = re.compile(r"배연창\(유효면적:\d+(?:\.\d+)?(?:M2|㎡)\)")
_VENT2 = re.compile(r"\(\d+(?:\.\d+)?(?:M2|㎡)이상\)")
_FRAME_K = {"m", "bar", "fin", "hw", "size", "(", ")", "/", "-", "&", ":", "+"}      # glass_words 의 갈래 가운데 틀 재료·바·마감·철물


def _lines(it, texts):
    """자기 칸의 글(공통 주기는 뺀다)."""
    return [s for s in [R.norm(getattr(it, "name", "") or "")] + [t.s for t in texts] if s and not R._COMMON.match(s)]


def _unread(it, texts, took):
    """자기 칸의 글 가운데 아는 역할(미서기·이중창 이름 줄, 틀·마감·철물, 읽은 유리 글, 부호·치수·개소·표 머리·쓰는 곳·성능)로 끝까지 읽지 못한 글.
    다른 창·여는 방식('프로젝트창', 'P/J', '픽스창')이나 조건 글('이중창 별도')은 막을 낱말로 세지 않는다: 아는 꼴에 안 맞아 여기 남는다."""
    from . import glass_words as GW
    out, bare = [], [re.sub(r"\s", "", s).upper() for s in _lines(it, texts)]
    vent = any(_VENT.fullmatch(b) for b in bare)
    for s, b in zip(_lines(it, texts), bare):
        if _VENT.fullmatch(b) or (vent and _VENT2.fullmatch(b)):
            continue
        if s in took or b == (it.type or "").upper() or _KNOWN.fullmatch(b) or named(s) or sliding(s):
            continue
        ws, bad = GW.words(s)
        if ws and not bad and all(w.k in _FRAME_K for w in ws):
            continue
        out.append(s)
    return out


def _patched(pg, cut):
    """글자 몇 개의 글만 바꾼 장(cut = {id(글자): 새 글}). 원래 장은 건드리지 않는다."""
    memo = {}

    def sw(t):
        if id(t) not in cut:
            return t
        if id(t) not in memo:
            memo[id(t)] = u = copy.copy(t)
            u.s = u.raw = cut[id(t)]
        return memo[id(t)]
    p = copy.copy(pg)
    p.texts, p.glass, p.notes = ([sw(t) for t in v] for v in (pg.texts, pg.glass, pg.notes))
    for k in ("_hr", "_lp"):                       # 글자에 딸린 기억은 새로
        p.__dict__.pop(k, None)
    return p


def _pane_comp(g, has):
    """괄호 글이 유리 + 공기층 + 유리 꼴인가: '+' 로 셋 이상 나뉘고, 가운데에 공기층('12Ar'·'14A'·'공기12')이 있고, 모르는 말(has)은 양 끝 자리에만 있다."""
    from . import glass_words as GW
    ps = [x.strip() for x in g.strip()[1:-1].split("+")]
    gas = lambda x: {w.k for w in GW.words(x)[0]} == {"num", "g"} and not GW.words(x)[1]
    return len(ps) >= 3 and any(gas(x) for x in ps[1:-1]) and not any(has(x) for x in ps[1:-1]) and all(has(x) or not GW.words(x)[1] for x in ps)


def _loose(pg, it, r):
    """보류 까닭이 '유리 구성 글 속의 모르는 말' 하나뿐인 두 겹 창: 그 구성 괄호를 빼고 다시 끝까지 읽는다 → (판정, 확인 글) 또는 None.
    겹수는 안팎에 유리가 따로 적혔는지로 정해지고 한 장의 구성('(55L+12Ar+5LE)')과는 상관없다. 다음을 모두 만족할 때만 받아들인다:
    모르는 말이 숫자+영문 1~3자 꼴이고, 그 말이 든 괄호가 유리 + 공기층 + 유리 꼴이며(_pane_comp: '(1F+2F)' 같은 층·호실 묶음은 아니다) 모르는 말은 양 끝 유리 자리에만 있고,
    괄호를 뺀 글이 같은 이름·두 겹으로 다시 '채움' 이 되고(나머지 글은 모두 아는 말), 괄호 밖의 안팎 두 유리에 두께가 다 적혀 있다(_both_glass)."""
    m = _UNKNOWN.fullmatch(r.get("why") or "")
    if not m or r["layers"] != 2:
        return None
    bad = [b.strip() for b in m.group(1).split(",")]
    if not bad or not all(re.fullmatch(r"\d{1,3}[A-Z]{1,3}", b, re.I) for b in bad):
        return None
    was = R.read(pg, it)
    f = was.get("found")
    if f is None or was["label"] is None:
        return None
    has = lambda s: [b for b in bad if re.search(rf"(?<![A-Z\d]){re.escape(b)}(?![A-Z\d])", s, re.I)]
    cut = {}
    for t in (t for w in f.took for t in w if not isinstance(t, R._ML)):
        if any(has(g) and not _pane_comp(g, has) for g in _COMP.findall(t.s)):
            return None                            # 유리 구성 꼴이 아닌 괄호
        s = _COMP.sub(lambda g: " " if has(g.group(0)) else g.group(0), t.s)
        if has(s):
            return None                            # 구성 괄호 밖에도 그 말이 있다
        if s != t.s:
            cut[id(t)] = s
    if not cut:
        return None
    j = R._judge(_patched(pg, cut), it)
    if j["state"] != "채움" or j["layers"] != 2 or j["label"] != was["label"] or not _both_glass(j["text"], thick=True):
        return None
    return j, f"유리 구성 글의 '{'·'.join(bad)}' 는 뜻을 몰라 그 괄호를 빼고 읽음(안팎 유리의 두께·종류는 괄호 밖에 적혀 있음)"      # _both_glass(thick) 로 확인한 사실


def _checked(pg, it, i, var, ok=None, patch=None):
    """glass_rename.confirm 과 같은 차례로 자기 칸의 글을 끝까지 확인한다 → (glass_row 의 판정 또는 None, 확인 글이나 까닭).
    ok: v67 — '채움' 이 아니어도 받아들일 판정을 고르는 함수(고정창 겹수 하나만 남은 보류). patch: 판정하기 전에 장의 글을 바꾸는 함수(아는 덧글을 빼고 읽기)."""
    why = ""
    for p, x, say, more, k in RN._pages(pg, it, i, var):
        f = R.read(p, x).get("found")
        if f is None or not f.took:
            why = why or RN.NONE
            continue
        bad = RN._own_cell(p, k, f) or ("같은 칸에 다른 부호의 유리 글이 있어 이 부호의 사양인지 확인하지 못함" if f.other and not RN._mates_said(p, k, f) else "")
        if bad:
            why = bad
            continue
        for e in (frozenset(), RN.SIZE | set(more)):
            q = RN._with(p, ease=frozenset(e))
            if patch is not None:
                q = patch(q, f)
            r = R._judge(q, x)
            if r["state"] == "채움" or (ok is not None and ok(r)):
                return r, say
            got = _loose(q, x, r)
            if got:
                return got[0], "; ".join(v for v in (say, got[1]) if v)
            why = r["why"] or why
    return None, why


def _mixed(it, texts, twin):
    """두 겹이라는 글이 있어도 창 전체를 두 겹으로 정하지 못하게 하는 자기 칸의 글 → 까닭 목록(glass_row._judge 의 겹수 보류와 같은 것. 고정 표시는 자기 칸 전체에서 본다)."""
    out = []
    x = R._ply_clash(it, texts, twin)
    if x:
        out.append(f"이중창과 어긋나는 글이 같이 있음({x[:40]})")
    if any(re.search(r"고\s*정|FIX|F\.I\.X", s, re.I) for s in [getattr(it, "name", "") or ""] + [t.s for t in texts if not R._COMMON.match(t.s)]) or any(R.FIX.match(t.s) for t in texts):
        out.append("외부·내부 유리가 적힌 창에 고정창이 있음" if twin == BOTH else "이중창과 고정창이 한 틀")
    if _FOUR.search(twin):
        out.append("사중창이라고 적힘(두 겹인지 네 겹인지 모름)")
    names = [x for x in _lines(it, texts) if named(x) or sliding(x)]
    if len(names) > 1:      # 창 이름 줄이 둘 이상: 같은 창을 두 번 적은 것인지, 이중창 한 틀과 홑창 한 틀이 섞인 칸인지 글로는 못 가른다
        out.append("자기 칸에 창 이름 줄이 둘 이상(" + " / ".join(x[:24] for x in names[:3]) + ")이라 창 전체가 이중창인지 모름")
    elif twin != BOTH and not named(twin) and len(re.findall(r"창(?!호|틀)", twin)) > 1:
        out.append(f"이중창 이름 줄에 창 이름이 둘 이상({twin[:40]})이라 창 전체가 이중창인지 모름")
    return out


def _both_glass(text, thick=False):
    """안팎(외부·내부)이 둘 다 유리 도막에 붙어 적혔는가. 안팎 말이 마감·틀 도막에 붙어 있으면('내부, 외부: 불소수지코팅 / THK22 …') 아니다.
    thick: 안팎 말이 붙은 유리 도막마다 두께가 적혀 있어야 한다."""
    from . import glass_words as GW
    cs = [GW._Clause(c) for c in GW.clauses(GW.words(text or "")[0])]
    gl = [c for c in cs if c.glass]
    if thick and not all(c.totals for c in gl if c.side):
        return False
    return {"out", "in"} <= set().union(set(), *(c.side for c in gl)) and not any(c.side for c in cs if not c.glass)


def _down(lines, took):
    """앞 버전이 두 겹으로 본 '외부: …'·'내부: …' 가 자기 칸에 있고 유리 두 벌이 아님을 확인했는가 → 까닭 글 또는 None.
    마감: 안팎 말이 붙은 도막이 모두 유리가 아니고 그 줄이 틀·마감 말로 끝까지 읽힌다. 한 장: 읽은 유리 글 안에서 안팎 말이 유리 한 장의 두 면으로 읽힌다."""
    from . import glass_words as GW
    side = [s for s in lines if re.search(r"(?:외부|내부)\s*[:：]", s)]
    if not (any(re.search(r"외부\s*[:：]", s) for s in side) and any(re.search(r"내부\s*[:：]", s) for s in side)):
        return None
    read = []
    for s in side:
        ws, bad = GW.words(s)
        read.append((s, bad, [GW._Clause(c) for c in GW.clauses(ws)]))
    show = " / ".join(m.group(0).strip() for x in side for m in re.finditer(r"(?:외부|내부)\s*[:：][^/\n]*", x))[:60]
    trim = lambda c: any(w.k in ("m", "bar", "fin") for w in c.ws) and all(w.k in _FRAME_K or w.k in ("out", "in", "both") or (w.k == "k" and not w.p) for w in c.ws)      # 안팎 말 + 틀·마감 말뿐
    if all(not bad and any(c.side for c in cs) and all(trim(c) for c in cs if c.side) for _, bad, cs in read):      # 같은 줄에 안팎 말이 없는 유리 도막('고정창 : T26 … / 내부 : 목무늬 랩핑')은 괜찮다
        return f"앞에는 자기 칸의 '{show}' 를 두 겹으로 읽음: 유리 글이 아니라 창틀의 안팎 마감·틀 글"
    if all(s in took and not bad and any(c.glass for c in cs) and not any(c.side for c in cs) for s, bad, cs in read):
        return f"앞에는 자기 칸의 '{show}' 를 두 겹으로 읽음: 유리 한 장의 안팎 면을 적은 구성 글"
    return None


def _give(layers, old, state, text, why, **kw):
    return dict({"layers": layers, "old": old, "state": state, "text": re.sub(r"\s+", " ", text or "").strip()[:RN.CUT], "why": why}, **kw)


def _trigger(it):
    """앞 버전이 두 겹으로 본 글(사양 글 전체에서)."""
    txt = " ".join(x for x in (it.name, it.glass, getattr(it, "spec_text", "")) if x)
    m = D._TWIN.search(txt)
    if m:
        return re.sub(r"\s+", " ", txt[max(0, m.start() - 20):m.end() + 6]).strip()
    m = sorted((v for v in (re.search(r"외부\s*[:：][^:：/,]{0,24}", txt), re.search(r"내부\s*[:：][^:：/,]{0,24}", txt)) if v), key=lambda v: v.start())
    return " / ".join(re.sub(r"\s+", " ", v.group(0)).strip() for v in m)


# ---------------------------------------------------------------------------------------------------------------- v67: 고정창이 섞인 이중창
# rules 자료추정.유리행.고정섞인이중창. 고정창이 섞인 이중창은 고정 자리가 한 겹인 것(위만 이중)과 두 겹인 것(안쪽이 전체 높이)이 일람표 그림으로는 똑같이 보인다.
# 자기 칸의 글이 고정 자리의 안팎을 따로 말할 때만 창 전체를 두 겹으로 올린다. 그 밖의 글(고정창의 틀 폭·재질·유리가 따로 적힌 칸 등)은 아는 꼴에 맞지 않아 앞 값 + 표시로 남는다.
WHOLE = "고정 자리도 안팎 두 겹"
_FIX_HOLD = ("이중창과 고정창이 한 틀 — 고정창의 겹수 확인", "외부·내부 유리가 적힌 창에 고정창이 있음 — 고정 칸도 두 겹인지 확인")      # glass_row._judge 의 보류 글
_OUT_FIX = re.compile(r"(?:하부|하단|상부|상단)\s*외부\s*(?:FIX|고정)\s*창")      # 'THK24 로이복층유리(하부 외부 FIX창은 일면 THK6mm 반강화유리 적용)': 바깥 고정창을 따로 부른다 = 그 자리에 안쪽 유리가 따로 있다
_IN_OUT_SAME = re.compile(r"내부\s*[,·/]?\s*외부\s*동일|내\s*[,·/]?\s*외부\s*동일|외부\s*[,·/]?\s*내부\s*동일")      # 'THK22 칼라로이복층유리(…) 내부외부 동일'
_FIX_TWIN = re.compile(rf"고정창[+,]?(?:{_MOVE})창이중창|(?:{_MOVE})창[+,]?고정창이중창")      # '고정창 + 미서기창 이중창': 고정창과 미서기창을 한 이름으로 부른 이중창(빈칸을 뺀 글 전체)
_VENT_UNIT = re.compile(r"자연환기설비(?:\(결로습기방지\))?")      # 창 위의 환기설비 자리(빈칸을 뺀 글 전체)
_MARK = re.compile(r"F|FIX|F\.|FIX\.")           # 그림 칸의 고정 표시
_ALL_NOTE = re.compile(r"\[\s*(?:전체|모든)\s*창호\s*(?:에\s*)?(?:동일|공통)\s*적용[^\]]*\]")      # '[ 전체 창호 동일 적용 할 것 ]': 장 전체에 붙는 주기의 머리


def whole_said(lines, took):
    """고정창이 섞인 이중창의 자기 칸 글이 고정 자리도 안팎 두 겹이라고 말하는가 → (근거 글, 까닭 글, 확신 낮음?) 또는 None.
    ① 읽은 유리 글이 '하부 외부 FIX창' 처럼 바깥 고정창을 따로 부른다(그 자리에 안쪽 유리가 따로 있다는 말).
    ② 창 이름이 '고정창 + 미서기창 이중창' 이고 읽은 유리 글이 '내부외부 동일' 이라고 한다."""
    for s in lines:
        if s in took and _OUT_FIX_NOTE.search(s) and _OUT_FIX.search(_OUT_FIX_NOTE.search(s).group(0)):      # 아는 덧글 꼴 안에서만
            return s, f"유리 글이 바깥 고정창을 따로 부름('{_OUT_FIX.search(_OUT_FIX_NOTE.search(s).group(0)).group(0)}') — 그 자리에 안쪽 유리가 따로 있음", False
    name = next((s for s in lines if _FIX_TWIN.fullmatch(re.sub(r"\s", "", s))), None)
    same = next((s for s in lines if s in took and _IN_OUT_SAME.search(s)), None)
    if name and same:
        return f"{name} / {same}", f"창 이름이 고정창과 미서기창을 함께 이중창이라 부르고('{name}') 유리 글이 '{_IN_OUT_SAME.search(same).group(0)}' 이라고 함", True
    return None


# 유리 글 끝에 붙은 덧글 '(하부 외부 FIX창은 일면 THK6mm 반강화유리 적용)': 바깥 고정창 유리의 한 면만 다르다는 말이라 창의 유리 이름·두께는 괄호 앞의 것 그대로다
_OUT_FIX_NOTE = re.compile(r"\(\s*(?:하부|하단|상부|상단)\s*외부\s*(?:FIX|고정)\s*창은\s*[일1]\s*면\s*(?:THK|T)?\s*\d{1,2}(?:\.\d+)?\s*(?:MM|T)?\s*(?:반강화|강화|접합)\s*유리\s*(?:적용)?\s*\)", re.I)
_HEAD67 = re.compile(r"형태|위치및개소|개소|(?:지[상하])?\d+(?:~\d+)?층(?:[A-Z]-TYPE(?:,[A-Z]-TYPE)*)?|부속철물일체\(방충망설치\)")      # 다른 양식의 표 머리·자리 글(빈칸을 빼고 대문자로 본 글 전체)


def _drop_note(pg, f):
    """읽은 유리 글에서 바깥 고정창 덧글 괄호를 뺀 장(없으면 그대로)."""
    cut = {}
    for t in (t for w in (f.took if f is not None else ()) for t in w if not isinstance(t, R._ML)):
        s = _OUT_FIX_NOTE.sub("", t.s)
        if s != t.s and s.strip():
            cut[id(t)] = s
    return _patched(pg, cut) if cut else pg


_X_HOLD = re.compile(r"그림 안 X표 1칸의 재질 확인")      # 환기설비 자리를 X표로 그린 칸(자기 칸에 '자연환기설비' 글이 있을 때만 받아들인다)


def _only_fixed(r, vent=False):
    """glass_row 판정의 보류 까닭이 고정창 겹수 하나뿐인가(두 겹). vent: 환기설비 자리의 X표 한 칸은 받아들인다(유리에서 빼지 않고 표시)."""
    why = r["why"].split("; ") if r["why"] else []
    return r["state"] == "보류" and r["layers"] == 2 and any(x in _FIX_HOLD for x in why) and all(x in _FIX_HOLD or (vent and _X_HOLD.fullmatch(x)) for x in why)


def _note_block(texts):
    """장 전체에 붙는 주기('[ 전체 창호 동일 적용 할 것 ]')와 그 아래에 이어 적힌 글. 자기 칸의 사양이 아니다(도면 좌표는 아래로 갈수록 y 가 커진다)."""
    out = set()
    for hd in (t for t in texts if _ALL_NOTE.fullmatch(t.s.strip())):
        out.add(id(hd))
        for t in texts:                            # 머리 아래에, 머리와 같은 자리에서 시작하는 줄만(옆 열의 글·머리 위의 글은 자기 칸 글로 남는다)
            if t.cy > hd.cy + 0.5 * t.h and hd.x0 - 3 * hd.h <= t.x0 <= hd.x1:
                out.add(id(t))
    return out


def _vent_area(it):
    """그림에서 높이 300 이하인 유리 칸(환기설비 자리)의 넓이 ㎡/개. 못 재면 None."""
    try:
        rs = []
        D.pane_perimeter(it, rects=rs)
        a = sum(abs(x1 - x0) * abs(y1 - y0) for x0, y0, x1, y1 in rs if abs(y1 - y0) <= 300) / 1e6
        return a or None
    except Exception:
        return None


def _whole(pg, it, i, var, old, texts, twin, was, sw):
    """v67: 고정창이 섞인 이중창을 창 전체 두 겹으로 올릴 수 있으면 그 결과(_give), 아니면 None(앞 흐름 그대로)."""
    f = was.get("found")
    took = {t.s for w in (f.took if f is not None else ()) for t in w if not isinstance(t, R._ML)}
    lines = _lines(it, texts)
    said = whole_said(lines, took)
    if not said or said[2]:
        return None                                # '내부외부 동일' 꼴은 미서기 자리의 안팎 유리가 같다는 말일 뿐 고정 자리가 두 겹이라는 근거가 아니다: 앞 값 + 표시
    mix = _mixed(it, texts, twin)
    combo = twin != BOTH and bool(_FIX_TWIN.fullmatch(re.sub(r"\s", "", twin)))
    rest = [m for m in mix if "고정창" not in m or "어긋나는" in m or "사중창" in m]      # 고정창 말고 다른 까닭
    if combo:
        rest = [m for m in mix if not (m.startswith("이중창과 고정창이 한 틀") or m.startswith("이중창 이름 줄에 창 이름이 둘 이상"))]
    if rest or not any("고정창" in m for m in mix):
        return None
    if twin == BOTH or not (named(twin) or combo):
        return None                                # 이중창이라는 창 이름 줄이 아는 꼴로 읽혀야 한다
    has_vent = any(_VENT_UNIT.fullmatch(re.sub(r"\s", "", s)) for s in lines)
    j, note = _checked(pg, it, i, var, ok=lambda r: _only_fixed(r, has_vent), patch=_drop_note)
    if j is None or j["layers"] != 2:
        return None
    marks = {t.s for t in texts if _MARK.fullmatch(t.s.strip())}
    bare = lambda s: re.sub(r"\s", "", s).upper()
    unread = [s for s in _unread(it, texts, took) if s not in marks and not _VENT_UNIT.fullmatch(bare(s)) and not _FIX_TWIN.fullmatch(bare(s)) and not _HEAD67.fullmatch(bare(s))]
    names = [x for x in lines if named(x) or sliding(x) or _FIX_TWIN.fullmatch(re.sub(r"\s", "", x))]
    if unread or len(names) != 1 or not re.search(_MOVE, re.sub(r"\s", "", names[0])):
        return None                                # 자기 칸의 글이 모두 아는 역할로 읽히고, 창 이름 줄은 하나(미서기)
    from .pieces import glass_area
    pa, w, h = glass_area(it), it.width, it.height
    if not w or not h or (pa is not None and pa > w * h / 1e6 + 1e-9):
        return None
    vent = _vent_area(it) if has_vent else None
    if vent is None and _X_HOLD.search(j.get("why") or ""):
        return None                                # X표 칸을 환기설비 자리로 받아들였는데 그림에 그만한 칸(높이 300 이하)이 없다: 다른 재료의 칸일 수 있다
    if old == 2:
        return _give(2, 2, "확정", said[0], said[1], fixed=True, rule=WHOLE, low=said[2], vent=vent, inner=_inner_side(said))
    return _give(2, old, "올림", said[0], "; ".join(v for v in ("이중창이라고 적힌 미서기창에 고정창이 섞임", said[1], note) if v), fixed=True, rule=WHOLE, low=said[2], vent=vent, inner=_inner_side(said))


def _inner_side(said):
    """근거 글이 '하부 외부 FIX창' 꼴(바깥만 고정)일 때 고정창이 있는 쪽 "아래"/"위". '내부외부 동일' 꼴이면 None(안쪽도 바깥과 같은 나눔)."""
    if said[2]:
        return None
    side = {"아래" if m[:2] in ("하부", "하단") else "위" for m in _OUT_FIX.findall(said[0])}
    return side.pop() if len(side) == 1 else None  # 위아래 모두 바깥 고정이면 안쪽 나눔을 정하지 않는다(바깥 나눔으로 재고 표시)


PAIR = "나란히 그린 내창·외창"


def _labels(p):
    return " / ".join(str(x) for x in (p.get("labels") or ()) if x)


def _pair(it, old):
    """v67: 내창·외창 그림을 나란히 그린 칸(inout_pair) → 결과(_give) 또는 None. 유리는 두 그림 모두로 낸다:
    폭을 한 벌로 고친 창은 두 겹, 폭이 두 벌로 읽힌 채인 창은 한 겹(두 겹을 곱하면 네 배가 된다)."""
    from . import inout_pair as IO
    p = getattr(it, "inout_pair", None)
    if p and p.get("fixed"):
        p = dict(p, labels=tuple(str(x) for x in (p.get("labels") or ()) if x))
        why = f"{IO.say(p)} 로 고침 — 안·밖 두 그림 모두 유리로 셈"
        return _give(2, old, "올림" if old == 1 else "확정", _labels(p), why, rule=PAIR)
    p = IO.detect(it)
    if not p:
        return None
    why = f"{IO.say(p)} — 폭을 고치지 못해 앞 겹수 그대로 둠(읽힌 폭에 두 그림이 다 들어 있어 두 겹이면 유리가 네 배), 창 폭·겹수 확인"
    return _give(old, old, "확인", _labels(p), why, rule=PAIR)


_SW = {}                                           # v67 스위치(attach 가 채운다)


def _one(pg, it, old, sw=None):
    sw = _SW if sw is None else sw
    if (sw or {}).get("pair"):
        got = _pair(it, old)
        if got:
            return got
    i, var, isvar = RN._place(pg, it)
    if i is None or isvar or getattr(it, "mini_parent", None):
        return None                                # 자리를 못 찾았거나 다른 부호의 칸을 같이 쓰는 변형 부호: 앞 그대로
    was = R.read(pg, it)
    texts, z = R._own_texts(pg, i)
    texts = texts + [t for t in pg.leads or () if R._leader(pg, t, z.figx)]
    nb = _note_block(texts) if (sw or {}).get("note") else set()      # v67: 장 전체에 붙는 주기 문단은 자기 칸의 사양이 아니다(겹수를 읽기 전에 뺀다)
    if nb:
        texts = [t for t in texts if id(t) not in nb]
    lay, _, twin = R._layers(it, texts, was)
    j, note = _checked(pg, it, i, var)
    if lay == 2 and (sw or {}).get("whole"):
        got = _whole(pg, it, i, var, old, texts, twin, was, sw)      # v67: 고정창이 섞였어도 자기 칸 글이 고정 자리의 안팎을 말하는 창
        if got:
            return got
    if lay == 2:
        mix = _mixed(it, texts, twin)
        lab = was["label"] or ""                    # 안팎 유리 글만으로 올리는 것은 안팎이 같은 복층·삼중유리일 때만('내측 8T 맑은유리 / 외측 16T 복층유리' 는 창 두 벌인지 모른다)
        plain = named(twin) if twin != BOTH else bool(re.search("복층|삼중", lab)) and not lab.startswith("두께혼합") and _both_glass(was["text"])
        f = was.get("found")
        took = {t.s for w in (f.took if f is not None else ()) for t in w if not isinstance(t, R._ML)}
        unread = _unread(it, texts, took)          # 올리려면 자기 칸의 글이 모두 아는 역할로 읽혀야 한다
        names = [x for x in _lines(it, texts) if named(x) or sliding(x)]
        move = next((m.group(0) for x in names for m in [re.search(_MOVE, re.sub(r"\s", "", x))] if m), None)      # 여는 방식: 미서기만 있는 창이어야 한다
        if j is not None and j["layers"] == 2 and not mix and plain and not unread and move:
            if old == 2:
                return None
            w, h = it.width, it.height
            from .pieces import glass_area
            pa = glass_area(it)
            if pa is not None and w and h and pa > w * h / 1e6 + 1e-9:      # 두 겹이면 창 면적의 두 배를 넘는다
                return _give(old, old, "확인", twin, "두 겹으로 보이나 조각 합 유리 면적이 창 면적보다 커 앞 겹수 그대로 둠 — 겹수 확인")
            return _give(2, old, "올림", was["text"] if twin == BOTH else twin, "; ".join(v for v in ("안팎 유리가 따로 적힘" if twin == BOTH else "이중창이라고 적힌 미서기창" if re.search(_MOVE, re.sub(r"\s", "", twin)) else f"이중창이라고 적혔고 같은 칸의 창 이름이 {move}창", note) if v))
        fixed = any("고정창" in v for v in mix)
        odd = [] if plain else ["안팎 유리의 두께·종류가 서로 다르거나 판유리뿐이거나 안팎 말이 유리 글에 붙어 있지 않아 창 두 벌인지 모름" if twin == BOTH else f"이중창 글({twin[:40]})을 아는 창 이름 꼴로 끝까지 읽지 못함"]
        if plain and j is not None and j["layers"] == 2:
            odd += ["자기 칸에서 아는 역할로 읽지 못한 글: " + ", ".join(f"'{x[:40]}'" for x in unread[:4]) + (f" 등 {len(unread)}줄" if len(unread) > 4 else "")] if unread else []
            odd += [] if move else ["미서기창인지 알 수 있는 여는 방식이 자기 칸의 창 이름에 적혀 있지 않음"]
        say = mix or odd or [note or "자기 칸의 글을 끝까지 확인하지 못함"]
        if old == 2 and not mix:
            return None                            # 두 겹 글은 자기 칸에 있다. 다른 까닭(크기·유리 범위)으로 확인만 못 한 것은 앞 그대로 두고 적지 않는다
        return _give(old, old, "확인", twin if twin != BOTH else was["text"], "; ".join(say), fixed=fixed)
    if old == 1:
        return None
    own = [R.norm(getattr(it, "name", "") or "")] + [t.s for t in texts]
    said = next((s for s in own if s and (D.twin_word(s) or D.twin_word(s, row=True))), None)      # 공통 주기('* … 이중창')까지
    f = was.get("found")
    took = {t.s for w in (f.took if f is not None else ()) for t in w if not isinstance(t, R._ML)}
    down = _down(_lines(it, texts), took)          # 내리는 것은 앞에 두 겹으로 본 글이 자기 칸에 있고 유리 두 벌이 아님을 확인한 때만
    side = r"(?:외부|내부)\s*[:：]"
    note2 = next((t.s for t in texts if R._COMMON.match(t.s) and re.search(side, t.s)), None)      # 공통 주기에 적힌 안팎 글
    unread = _unread(it, texts, took | {x for x in _lines(it, texts) if re.search(side, x)}) if down else []      # 안팎 글은 _down 이 읽었다
    if j is not None and j["state"] == "채움" and j["layers"] == 1 and not j.get("ply") and not j.get("side") and said is None and down and not note2 and not unread:
        return _give(1, old, "내림", j["text"], f"자기 칸의 글은 한 겹({down})")
    if said is None and down and (note2 or unread):
        why = f"공통 주기에 안팎 글이 있음({note2[:40]})" if note2 else "자기 칸에서 아는 역할로 읽지 못한 글: " + ", ".join(f"'{x[:40]}'" for x in unread[:4]) + (f" 등 {len(unread)}줄" if len(unread) > 4 else "")
        return _give(old, old, "확인", "", f"{down} — 그래도 한 겹으로 정하지 못함: {why}")
    if said:
        why = f"자기 칸에 공통 주기로만 적힘({said[:40]})" if R._COMMON.match(said) else f"두 겹을 말하는 낱말이 자기 칸의 글('{said[:40]}')에 있으나 창 이름 줄로 읽지 못함"
    elif down:
        why = note or "자기 칸의 글을 끝까지 확인하지 못함"
    else:
        why = "자기 칸의 '외부:'·'내부:' 글이 유리 두 벌인지 마감 글인지 가르지 못함" if any(re.search(r"(?:외부|내부)\s*[:：]", x) for x in _lines(it, texts)) \
            else "두 겹으로 본 글이 자기 칸에 없음(이웃 칸·표 머리의 글이거나 줄이 갈린 글일 수 있음)"
        why = "; ".join(v for v in (why, note) if v)
    return _give(old, old, "확인", "", f"두 겹으로 본 글('{_trigger(it)[:60]}')을 자기 칸의 유리 글에서 찾지 못함 — {why}")


def attach(items, rules):
    """이름이 있는 창에 it.glass_twin 을 붙인다. glass_row.attach 의 끝(이름을 정한 뒤)에서 부른다."""
    global _SW
    _SW = {}                                       # 앞 실행의 스위치가 남지 않게
    clear(items)
    if not on(rules):
        return
    skip = set((rules.get("유리") or {}).get("제외종류") or ())
    sw = _SW = {"whole": D.v67_switch(rules, "고정섞인이중창"), "note": D.v67_switch(rules, "시험규격글"), "pair": D.v67_switch(rules, "나란한안팎그림")}
    by, pages = {}, {}
    for it in items:
        sh = getattr(it, "region_sheet", None)
        if sh is not None:
            by.setdefault(id(sh), []).append(it)
    for it in items:
        spec = D.spec_of(it)
        if it.type in skip or getattr(it, "glass_review", None) is not None or getattr(it, "glass_row", None) is not None or not R.is_window(it, spec):
            continue
        if D._glass_name(it, spec) is None or D.not_glass(it, spec)[0] == "뺌":
            continue
        sh, old = getattr(it, "region_sheet", None), D.legacy_layers(it)
        if sh is None or getattr(it, "tag_box", None) is None:
            continue
        try:
            if id(sh) not in pages:
                if getattr(sh, "hatches", None) is None:
                    from .dxf_source import sheet_hatches
                    sheet_hatches(sh)
                pages[id(sh)] = R.Page(sh, by[id(sh)])
            q = _one(pages[id(sh)], it, old) if pages[id(sh)].h else None
        except Exception as ex:                    # 새 판단이 오류를 내면 그 부호만 앞 겹수
            q = _give(old, old, "확인", "", f"겹수를 확인하지 못함(오류 {type(ex).__name__}: {str(ex)[:80]}) — 앞 겹수 그대로", error=True)
        if q:
            it.glass_twin = q


# ---------------------------------------------------------------------------------------------------------------- 알림 글
def _facts(items, derived):
    """부호마다 {it, d, q(glass_twin), name 유리 줄 이름, area 지금 유리 ㎡, one 한 겹 ㎡, caulk}. 유리 칸이 빈 부호는 뺀다(겹수로 달라질 수량이 없다)."""
    by, out, seen = {d.get("부호"): d for d in (derived or ((), ()))[1]}, [], set()
    for it in items:
        q, d = getattr(it, "glass_twin", None), by.get(it.code)
        c = RN._CELL.match(str((d or {}).get("유리") or ""))
        if not q or not c or it.code in seen:
            continue
        seen.add(it.code)
        a = float(c.group(2))
        try:
            vent = float(d.get("_환기칸") or 0) * float(d.get("수량") or 0)      # x_d: 환기 장치 칸은 한 겹에서 이미 뺐다
            one = (a + vent) / q["layers"] if q["state"] != "띠별" else it.width * it.height / 1e6 * float(d.get("수량") or 0)      # 띠별: 한 겹 넓이는 창 넓이로
        except (TypeError, ValueError, ZeroDivisionError, KeyError):
            continue                               # 크기·겹수가 비정상인 부호는 알림에서 뺀다(수량은 그대로)
        out.append({"it": it, "d": d, "q": q, "name": c.group(1), "area": a, "one": one, "caulk": d.get("유리주위코킹")})
    return out


def _diff(f):
    """확인할 창의 '차이 N㎡' 글: 한 겹으로 둔 창은 전체가 두 겹일 때 늘어나는 양, 두 겹으로 둔 창은 전체가 한 겹일 때 줄어드는 양(아래 띠를 읽었으면 그 띠만 한 겹일 때도)."""
    q, d = f["q"], f["d"]
    if q["layers"] == 1:
        return f"차이 +{f['one']:,.2f}㎡(전체가 두 겹일 때. 지금 한 겹)"
    low = None
    if q.get("fixed"):
        try:
            low = D._mixed_band(f["it"])
        except Exception:
            low = None
    return (f"차이 −{low[1] * (d.get('수량') or 0):,.2f}㎡(맨 아래 띠 높이 {round(low[0]):,} 만 한 겹일 때) ~ " if low else "차이 ") + f"−{f['one']:,.2f}㎡(전체가 한 겹일 때. 지금 두 겹)"


def _why(f):
    q = f["q"]
    if q.get("rule") == WHOLE and q["state"] in ("올림", "확정"):      # v67: 고정창이 섞인 이중창을 창 전체 두 겹으로
        n = f["d"].get("수량") or 0
        more = ["따로 확인한 단면도 없음, 확신 낮음" if q.get("low") else "같은 글의 건물 2곳을 단면도로 확인(고정 자리도 안팎 두 장)"]
        if f["d"].get("_환기칸") and f["d"].get("환기 장치 칸"):
            more.append(f"환기 장치 자리({f['d']['환기 장치 칸']})")
        elif q.get("vent"):
            more.append(f"자연환기설비 자리(그림의 높이 300 이하 칸 {q['vent']:.2f}㎡/개, 한 겹 {q['vent'] * n:,.2f}㎡)는 유리에서 빼지 않음")
        if _OUT_FIX.search(q.get("text") or ""):
            more.append("바깥 고정창만 한 면이 다른 유리라는 덧글은 유리 줄을 가르지 않음(일람표 유리 이름 하나로 냄)")
        return "; ".join([q["why"]] + more)
    if q.get("rule") == PAIR:
        return q["why"]
    return q["why"] if q["state"] != "확인" or q.get("error") else q["why"] + (f" — {FIXED}, " if q.get("fixed") else " — 겹수 확인, ") + _diff(f)


def _tall_say(fs, ckon):
    """창 전체를 두 겹으로 낸 창들의 유리주위코킹 글: 안쪽 겹을 전체 높이 미서기 짝으로 잰 창과 그렇지 못한 창."""
    tall = [f for f in fs if ckon and f["d"].get("_안쪽코킹") and f["caulk"]]
    rest = [f for f in fs if f not in tall and f["caulk"]]
    out = []
    if tall and ckon:
        more = sum(f["d"]["_안쪽코킹"][1] for f in tall) - sum(f["caulk"] for f in tall)
        out.append(f"유리주위코킹 {sum(f['caulk'] for f in tall):,.2f}m({', '.join(f['it'].code for f in tall)}): {D.INNER_TALL}, 안쪽 겹 {sum(f['d']['_안쪽코킹'][0] for f in tall):,.2f}m."
                   f" 높이는 일람표 그림의 유리 범위로 잼(안쪽 그림 없음). 단면 상세도 가운데 안쪽 유리도 가로틀에서 끊겨 그려진 장이 있으면 확인 — 안쪽도 바깥처럼 나뉘면 +{more:,.2f}m")
    if rest:
        out.append(f"{', '.join(f['it'].code for f in rest)}: 안쪽 칸 나눔을 정하지 못해 바깥과 같다고 보고 잼 — 안쪽 창이 전체 높이 한 짝이면 유리주위코킹은 이보다 적음" if ckon else "안쪽 유리 코킹은 넣지 않음")
    return "; ".join(out) or "유리주위코킹 없음"


def notices_out(items, derived, meta):
    """확인사항 앞줄·뒷줄, '유리_확인자리' 시트 줄(16칸), 파생물량 시트의 ※ 줄. 글만 만든다."""
    fs = _facts(items, derived)
    cfg = R.conf((meta or {}).get("_rules"))
    ckon = D.v67_switch((meta or {}).get("_rules"), "코킹겹수")      # v67: 올린 창의 유리주위코킹도 두 겹
    cksay = f"자료 추정 기준({cfg.get('이중창_코킹근거') or '이중창 유리주위코킹 두 겹'})"
    first, last, sheet, notes = [], [], [], []
    one = lambda f: f"{f['it'].code} {f['area']:,.2f}㎡"
    up, down, ask = ([f for f in fs if f["q"]["state"] == k] for k in ("올림", "내림", "확인"))
    basis = f"자료 추정 기준({cfg.get('이중창_유리근거') or '이중창 유리 두 겹'})"
    if up:
        first.append(f"일람표 자기 칸의 글로 이중창임을 확인해 유리를 두 겹으로 낸 창 {len(up)}개 {sum(f['area'] for f in up):,.2f}㎡(앞에는 한 겹 {sum(f['one'] for f in up):,.2f}㎡, {basis}): "
                     + " / ".join(f"{one(f)}(도면 글: {f['q']['text'][:70]})" for f in up)
                     + ((f" — 유리주위코킹도 두 겹으로 냄({D.INNER_PANES})" if ckon else f" — 유리주위코킹은 읽은 한 겹만 냄({CAULK})") if any(f["caulk"] for f in up) else "") + " → 유리_확인자리")
        whole = [f for f in up if f["q"].get("rule") == WHOLE]
        if whole:
            first.append(f"고정창이 섞인 이중창인데 자기 칸의 글이 고정 자리의 안팎을 따로 말해 창 전체를 두 겹으로 낸 창 {len(whole)}개 {sum(f['area'] for f in whole):,.2f}㎡(위 줄에 들어 있음): "
                         + " / ".join(f"{one(f)}({_why(f)})" for f in whole) + " — " + _tall_say(whole, ckon) + " → 유리_확인자리")
    sure = [f for f in fs if f["q"]["state"] == "확정" and f["q"].get("rule") == WHOLE and f["caulk"] and f["d"].get("_안쪽코킹") and ckon]
    if sure:
        last.append(f"앞에도 두 겹이던 고정창 섞인 이중창 {len(sure)}개: " + _tall_say(sure, ckon) + " → 유리_확인자리")
        notes.append(f"※ [유리주위코킹 (m)] {cksay} {', '.join(f['it'].code for f in sure)} 는 {D.INNER_TALL}(안쪽도 바깥처럼 나뉘면 +{sum(f['d']['_안쪽코킹'][1] for f in sure) - sum(f['caulk'] for f in sure):,.2f}m)"
                     + " — " + ", ".join(f"{f['it'].code} {f['caulk']:,.2f}m" for f in sure))
    err = [f for f in ask if f["q"].get("error")]      # 판독 중 오류가 난 창: 두 겹을 말하는 글이 있는지조차 모른다
    ask = [f for f in ask if not f["q"].get("error")]
    if err:
        first.append(f"겹수를 확인하지 못함(오류) 창 {len(err)}개 {sum(f['area'] for f in err):,.2f}㎡ — 앞 겹수 그대로 둠: " + " / ".join(f"{one(f)}({f['q']['layers']}겹, {f['q']['why']})" for f in err) + " → 유리_확인자리")
    hold = [f for f in ask if f["q"]["layers"] == 1]
    if hold:
        first.append(f"두 겹을 말하는 글(이중창·안팎 유리)이 있으나 겹수를 정하지 못해 유리를 한 겹으로 둔 창 {len(hold)}개 {sum(f['area'] for f in hold):,.2f}㎡(전체가 두 겹이면 +{sum(f['one'] for f in hold):,.2f}㎡): "
                     + " / ".join(f"{one(f)}({_why(f)})" for f in hold) + " → 단면도·평면도에서 겹수 확인(유리_확인자리)")
    keep = [f for f in ask if f["q"]["layers"] == 2]
    if keep:
        last.append(f"유리를 두 겹으로 내고 있으나 겹수를 확인할 창 {len(keep)}개 {sum(f['area'] for f in keep):,.2f}㎡: " + " / ".join(f"{one(f)}({_why(f)})" for f in keep) + " → 유리_확인자리")
    if down:
        first.append(f"앞에는 두 겹으로 내던 유리를 한 겹으로 낸 창 {len(down)}개 {sum(f['area'] for f in down):,.2f}㎡(앞에는 {sum(f['area'] for f in down) * 2:,.2f}㎡): "
                     + " / ".join(f"{one(f)}({f['q']['why']})" for f in down) + " → 유리_확인자리")
    for f in fs:
        it, d, q, c = f["it"], f["d"], f["q"], f["caulk"]
        at = getattr(it, "tag_box", None)
        ck = (f"{c:,.2f}m" + ((f" (두 겹, {D.INNER_TALL})" if ckon and d.get("_안쪽코킹") else f" (두 겹, {D.INNER_PANES})" if ckon else f" (한 겹만, {CAULK})") if q["state"] == "올림" else "")) if c else None
        sheet.append([it.code, it.sheet, d.get("수량"), STATES[q["state"]], it.name, q["text"] or None, None, d.get("유리"),
                      "; ".join(v for v in (_why(f), f"유리 {q['old']}겹 → 띠별" if q["state"] == "띠별" else f"유리 {q['old']}겹 → {q['layers']}겹" if q["layers"] != q["old"] else f"유리 {q['layers']}겹 그대로", basis if q["state"] == "올림" else "") if v),
                      f"{(at[0] + at[2]) / 2:.0f}, {(at[1] + at[3]) / 2:.0f}" if at else None, f["name"], f"{f['one'] * q['old']:,.2f}㎡({q['old']}겹)", None, ck, None, None])
    for k in dict.fromkeys(f["name"] for f in up):
        v = [f for f in up if f["name"] == k]
        notes.append(f"※ [유리 {k} (m2)] {basis} 자기 칸 글로 확인한 이중창 {len(v)}개 부호 {sum(f['area'] for f in v):,.2f}㎡ 는 두 겹으로 셈(앞에는 한 겹 {sum(f['one'] for f in v):,.2f}㎡) — " + ", ".join(map(one, v)))
    for k in dict.fromkeys(f["name"] for f in err):
        v = [f for f in err if f["name"] == k]
        notes.append(f"※ [유리 {k} (m2)] 겹수 확인: 겹수를 확인하지 못함(오류) 창 {len(v)}개 부호 {sum(f['area'] for f in v):,.2f}㎡ 는 앞 겹수 그대로 둠 — " + ", ".join(map(one, v)))
    for k in dict.fromkeys(f["name"] for f in hold):
        v = [f for f in hold if f["name"] == k]
        notes.append(f"※ [유리 {k} (m2)] 겹수 확인: 두 겹을 말하는 글이 있는 창 {len(v)}개 부호 {sum(f['area'] for f in v):,.2f}㎡ 는 한 겹으로 둠(전체가 두 겹이면 +{sum(f['one'] for f in v):,.2f}㎡) — " + ", ".join(f"{one(f)}: {f['q']['why']}" for f in v))
    for k in dict.fromkeys(f["name"] for f in keep):
        v = [f for f in keep if f["name"] == k]
        notes.append(f"※ [유리 {k} (m2)] 겹수 확인: 두 겹으로 낸 창 {len(v)}개 부호 {sum(f['area'] for f in v):,.2f}㎡(전체가 한 겹이면 −{sum(f['one'] for f in v):,.2f}㎡) — " + ", ".join(f"{one(f)}: {f['q']['why']}" for f in v))
    for k in dict.fromkeys(f["name"] for f in down):
        v = [f for f in down if f["name"] == k]
        notes.append(f"※ [유리 {k} (m2)] 앞에는 두 겹으로 내던 창 {len(v)}개 부호를 한 겹 {sum(f['area'] for f in v):,.2f}㎡ 로 냄(자기 칸의 글은 한 겹) — " + ", ".join(map(one, v)))
    ck = [f for f in up if f["caulk"]]
    if ck and ckon:
        tall = [f for f in ck if f["d"].get("_안쪽코킹")]
        notes.append(f"※ [유리주위코킹 (m)] {cksay} 두 겹으로 낸 이중창 {len(ck)}개 부호({', '.join(f['it'].code for f in ck)}) {sum(f['caulk'] for f in ck):,.2f}m 는 유리 겹수만큼 셈, {D.INNER_PANES}"
                     + (f"; 다만 {', '.join(f['it'].code for f in tall)} 는 {D.INNER_TALL}(안쪽도 바깥처럼 나뉘면 +{sum(f['d']['_안쪽코킹'][1] for f in tall) - sum(f['caulk'] for f in tall):,.2f}m)" if tall else "")
                     + f" — " + ", ".join(f"{f['it'].code} {f['caulk']:,.2f}m" for f in ck))
    elif ck:
        notes.append(f"※ [유리주위코킹 (m)] 일부만 산출: 두 겹으로 낸 이중창 {len(ck)}개 부호({', '.join(f['it'].code for f in ck)})는 읽은 한 겹 {sum(f['caulk'] for f in ck):,.2f}m 만 들어 있음, {CAULK}"
                     f"(안쪽 유리의 칸 나눔은 일람표에 없음) — " + ", ".join(f"{f['it'].code} {f['caulk']:,.2f}m" for f in ck))
    try:                                           # v67 x_d: 유리 칸에서 뺀 환기 장치 자리(derived.vent_cells)
        v = [d for d in (derived or ((), ()))[1] if d.get("환기 장치 칸")]
        if v:
            qty = lambda d: d.get("수량") or 0
            area = sum((d.get("_환기칸") or 0) * qty(d) for d in v)
            ln = sum(d.get("_환기코킹") or 0 for d in v)
            last.append(f"일람표 그림의 X표 칸에서 지시선이 환기 장치 글로 가는 자리를 유리에서 뺀 창 {len(v)}개 부호: 겉 창 한 겹 {area:,.2f}㎡, 유리주위코킹 {ln:,.2f}m — "
                        + ", ".join(f"{d['부호']} {(d.get('_환기칸') or 0) * qty(d):,.2f}㎡" for d in v) + ". 안쪽 창에도 같은 칸이 있는지는 도면에 없음(확인) → 유리_확인자리")
            notes.append("※ [유리주위코킹 (m)] 환기 장치 칸 둘레를 뺌(겉 창 한 겹) — " + ", ".join(f"{d['부호']} −{d.get('_환기코킹') or 0:,.2f}m" for d in v))
            by_code = {}
            for it in items:
                by_code.setdefault(it.code, it)
            for d in v:
                it = by_code.get(d["부호"])
                if it is None:
                    continue
                at = getattr(it, "tag_box", None)
                sheet.append([it.code, it.sheet, d.get("수량"), "환기 장치 칸 뺌", it.name, None, None, d.get("유리"), d["환기 장치 칸"],
                              f"{(at[0] + at[2]) / 2:.0f}, {(at[1] + at[3]) / 2:.0f}" if at else None, None, None, None,
                              f"{d['유리주위코킹']:,.2f}m" if d.get("유리주위코킹") else None, None, None])
    except Exception as ex:
        first.append(f"환기 장치 칸을 알리는 글을 만들지 못함({type(ex).__name__}) — 수량은 그대로")
    try:                                           # v67 x_d: 외줄이 만든 좁은 칸(derived.sliver_panes)
        v = [d for d in (derived or ((), ()))[1] if d.get("외줄 좁은 칸")]
        if v:
            last.append("유리주위코킹의 유리 칸을 바로 센 창(짝 없는 외줄이 만든 좁은 칸): " + " / ".join(f"{d['부호']} — {d['외줄 좁은 칸']}" for d in v) + " → 유리_확인자리")
            notes += [f"※ [유리주위코킹 (m)] {d['부호']}: {d['외줄 좁은 칸']}" for d in v]
            by_code = {}
            for it in items:
                by_code.setdefault(it.code, it)
            for d in v:
                it = by_code.get(d["부호"])
                if it is None:
                    continue
                at = getattr(it, "tag_box", None)
                sheet.append([it.code, it.sheet, d.get("수량"), "외줄 좁은 칸", it.name, None, None, d.get("유리"), d["외줄 좁은 칸"],
                              f"{(at[0] + at[2]) / 2:.0f}, {(at[1] + at[3]) / 2:.0f}" if at else None, None, None, None,
                              f"{d['유리주위코킹']:,.2f}m" if d.get("유리주위코킹") else None, None, None])
    except Exception as ex:
        first.append(f"외줄 좁은 칸을 알리는 글을 만들지 못함({type(ex).__name__}) — 수량은 그대로")
    try:
        by_code = {it.code: it for it in items}
        for d in (derived or ((), ()))[1]:
            msg = d.get("갤러리 칸")
            if not msg:
                continue
            it = by_code[d["부호"]]
            state = "갤러리 칸 제외" if d.get("_갤러리제외") else "갤러리 칸 확인"
            at = getattr(it, "tag_box", None)
            last.append(f"{it.code} {msg} → 유리_확인자리")
            sheet.append([it.code, it.sheet, d["수량"], state, it.name, None, None, d.get("유리"), msg,
                          f"{(at[0]+at[2])/2:.0f}, {(at[1]+at[3])/2:.0f}" if at else None, None, None, None,
                          f"{d['유리주위코킹']:,.2f}m" if d.get("유리주위코킹") else None, None, None])
            for key in (D.glass_key(it) if d.get("유리") else None, "유리주위코킹 (m)" if d.get("유리주위코킹") else None):
                if key:
                    notes.append(f"※ [{key}] {state} → 유리_확인자리 — {it.code} {msg}")
    except Exception as ex:
        first.append(f"갤러리 칸을 알리는 글을 만들지 못함({type(ex).__name__}) — 수량은 그대로")
    try:                                           # v67: 단면도로 띠별 겹수를 정한 창(이름이 있던 창과 유리 행을 새로 읽은 창 모두)
        from . import section_glass
        sg = section_glass.notices(items, derived)
        sf, sn = list(sg["first"]), list(sg["notes"])      # 둘 다 꺼낸 뒤에 붙인다(반만 붙지 않게)
        first += sf
        notes += sn
    except Exception as ex:
        first.append(f"단면도 띠별 겹수를 알리는 글을 만들지 못함({type(ex).__name__}) — 수량은 그대로")
    return {"first": first, "last": last, "sheet": sheet, "notes": notes}
