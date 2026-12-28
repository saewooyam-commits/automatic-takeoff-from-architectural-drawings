"""v66: 이미 유리 이름이 있는 부호의 이름을 일람표 자기 칸의 글과 맞춘다(rules.json 자료추정.유리행.이름바로잡기. 끄면 앞 버전과 같다).

면적·수량·겹수·코킹은 바꾸지 않고 어느 유리 줄에 들어가는지만 바꾼다. 부호마다 it.glass_rename 을 단다(없으면 앞 버전 그대로):
  mode  이름 = 처음부터 새 이름(derived._glass_name 이 쓴다. new 가 None 이면 유리 근거가 없어 면적을 비움)
        잔량 = 앞 이름으로 문짝을 뺀 뒤 남은 양만 고정창 줄로(settle)
        혼합 = 문과 고정창의 두께가 다르게 적혔는데 칸을 다 못 가른 부호. 문짝을 뺀 뒤 남은 양을 '두께혼합(…)' 줄로(settle)
        표시 = 이름은 그대로 두고 확인할 점만
  old, new, text(도면 글), why(까닭·확인할 점)
  door, fixed(문·고정창 유리 이름), leaf(1개당 문짝 상자 넓이 합 mm²), leaves(문짝 수), has(문짝이 그림에 있음 True / 없음 False / 모름 None): 잔량·혼합만

원칙: 새 이름은 자기 칸의 글이 처음부터 끝까지 읽히고, 그 글이 자기 칸의 것이라는 근거가 따로 있고, 그림 검사까지 끝난 때만 쓴다. 검사를 못 한 것은 이상 없음이 아니다.
크기 때문에 보류되는 부호는 이름만 쓰되, 무시하는 까닭은 종류 번호(Page.ease)로만 고른다.
두께는 같고 종류만 다른 이름('24T 유리' ↔ 글 '24T(5T유리+14아르곤+5TLE유리)')도 자기 칸의 글이 확인되면 바로잡는다. 앞 이름의 종류가 빠지는 바꿈은 글로 분명한 것만 한다(_lost).
확인되지 않은 부호는 앞 이름이 바로 그 글을 읽어 나온 것일 때만 같은 글을 다시 읽어 종류를 고친다(_reread: 면적은 이미 앞 이름으로 내던 것이라 새로 확정되는 것이 없다).
v66 끝(rules.json 자료추정.유리행.이름낱말표. 끄면 그 앞과 같다): 문 부호도 유리 사양이 그 글 하나뿐이면 같은 글을 다시 읽어 종류를 고치고(_again),
앞 이름이 틀리게 읽던 표기(derived 의 낱말 표: '5TLE유리'·'+' 구성의 공기층 수·'접합부분'·'트리플로이복층' 등)는 앞 이름을 읽은 글을 표로 다시 읽어 고친다(_table). 둘 다 두께는 그대로다."""
import copy
import re

from . import derived as D
from . import glass_row as R
from . import glass_words as W

SIZE = frozenset({1, 2, 3, 4, 5, 9})      # 치수 끝과 창틀 선이 어긋남(_Frame.diffs), 한 줄 창틀: 유리 종류와 상관없는 크기 이야기
REREAD = SIZE | {6, 7, 10, 11, 12, 13}      # 같은 글을 다시 읽어 종류만 고칠 때(_reread): 크기·유리 범위·빗금·그림에 붙은 글(유리를 말하지 않는 것만). 어느 칸이 어느 유리인지(8)와 글 이야기는 넣지 않는다
LOOSE = frozenset({6, 7, 8})              # 두께혼합으로만 옮길 때: 어느 칸이 어느 유리인지 모른다는 까닭들
LYING = "눕힌 그림의 전체 치수 확인, 방향과 수량 검토"
_TH = re.compile(r"(\d+(?:\.\d+)?)T")
# 로이로 볼 수 있는 글(이름을 읽는 derived 보다 넓게). 영문 낱말의 일부가 아닌 홀로 선 LE 는 숫자 앞이든 뒤든 로이로 본다('5TLE유리'·'LE:6mm'·'LE 6MM'·'LOW E'·'L/E'·'L.E').
# 하나라도 있으면 로이를 빼지 않는다: 로이를 빼는 것은 LE 가 모두 긴 영문 낱말(TITLE·SCALE·SCHEDULE) 안에 있을 때만
_LOWE = re.compile(r"로이|로\s이(?=\s?(?:복층|유리|글라스|단열))|로우\s?이|LOW\s?[-/.]?\s?E(?!(?!C|GL)[A-Z])|(?<![A-Z])(?:\d\s?(?:T|MM)\s?)?L(?:\s?[/.\-]\s?)?E(?![A-Z])", re.I)
_VARIANT = re.compile(r"^(\S+) 의 변형\(옆 표에만 있음\)")
_LAID = re.compile(r"눕혀 그린 그림")
LE_WORD = "앞 이름의 로이는 영문 낱말(TITLE·SCALE·SCHEDULE 등)의 LE 를 읽은 것"
# 문짝 사양을 유리 이름 대신 '강화도어 12T' 로 적은 글. 사양 줄 전체가 'DOOR: 강화도어 12T / (다른 유리 하나)' 꼴이고 그림에 같은 글이 지시선으로 붙은 때만 문짝 유리로 읽는다
_LEAF_LINE = re.compile(r"DOOR\s?[:：]\s?강화\s?도어\s?(\d{1,2})\s?T\s?/\s?((?:(?!도어|DOOR)[^/\n]){2,60})", re.I)
LEAF_TH = 5, 19           # 문짝 강화유리로 볼 두께(판유리는 19mm 까지. '강화도어 45T' 는 문짝 틀 두께)
_LEAF_FIG = re.compile(r"강화\s?도어\s?(\d{1,2})\s?T", re.I)
NONE = "자기 칸에서 유리 글을 못 읽음"
SAME = "앞 이름과 새 이름이 같아 옮길 것이 없음"
_KIND = ("반강화", "반투명", "불투명", "스팬드럴", "삼중", "복층", "로이", "강화", "접합", "망입", "방화", "내화")      # 이름에 쓰는 종류 낱말(derived.glass_label, glass_row._Unit.name). 긴 것 먼저
AGAIN = "같은 글을 다시 읽음"      # _reread 로 종류만 바로잡은 부호의 까닭 글 머리
REACH = 2.5               # 지시선 시작을 찾는 거리(글자 높이의 배). 글자 폭은 어림한 값이라 실제 글의 끝이 더 뒤에 있기도 하다(L현장중앙 SSD-4: 어림 끝에서 2.3배)


def on(rules):
    c = R.conf(rules).get("이름바로잡기")
    return bool(R.on(rules) and (c.get("사용") if isinstance(c, dict) else c))


def words_on(rules):
    """v66 끝: 문 부호의 종류와 낱말 표(_again·_table)."""
    return bool(on(rules) and R.conf(rules).get("이름낱말표"))


def mixed_on(rules):
    """v67: 앞 이름이 '두께혼합(…)' 인 부호를 고정창 유리 줄로 옮기는 확인(_two 의 mixed)."""
    return bool(on(rules) and R.conf(rules).get("두께혼합풀기"))


def clear(items):
    for it in items:
        if hasattr(it, "glass_rename"):
            del it.glass_rename


def _th(label):
    m = _TH.match(label or "")
    return float(m.group(1)) if m else None


def _src(it):
    """앞 이름을 읽은 글(derived._glass_name 과 같은 글)."""
    ev = getattr(it, "glass_review", None)
    return (ev.glass if ev and ev.split else it.glass) or D.spec_of(it) or ""


def _tidy(label, text):
    """이름의 '강화반강화': 글에 '강화' 가 따로 없으면 '반강화'."""
    return label.replace("강화반강화", "반강화") if label and "강화반강화" in label and not re.search(D._KIND_FIX["강화"], text or "", re.I) else label


# ---------------------------------------------------------------------------------------------------------------- 자기 칸
def _own_cell(pg, i, f):
    """읽은 유리 글이 부호 자기 칸의 것인가 → 까닭 또는 ''. 그림에서 창틀을 찾았는지와 상관없이 본다.
    글이 줄마다 자기 그림 칸의 폭 안에서 시작하고, 글과 부호 사이를 부호 줄부터 글까지 내려오는 세로 괘선이 가르지 않는다."""
    h, (l, right, _, rg, _), q = pg.h, pg.block[i], pg.tags[i][1]
    x0, x1 = max(rg[0], l) - h, max(rg[2], q[2]) + h
    tx, ty = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2
    for w in f.took:
        ts = [t for t in w if not isinstance(t, R._ML)]
        if not ts:
            continue
        t = min(ts, key=lambda t: t.x0)
        if not x0 <= t.x0 < x1:
            return "유리 글이 이 부호의 그림 칸 폭 밖에서 시작함"
        a, b = sorted((t.x0, tx))
        lo, hi = sorted((t.cy, ty))
        if any(a + 0.1 * h < x < b - 0.1 * h and p <= lo and e >= hi for x, p, e in pg.lines.v):
            return "유리 글과 부호 사이를 세로 괘선이 가름"
    return ""


_ROW_CODE = r"[A-Z]{1,4}\s?-?\s?\d{1,3}[A-Z]?"


def _table_row(pg, it, i):
    """폭 표('AW21p : 2650')에 이 부호의 번호와 폭이 그대로 적힌 줄이 부호 묶음의 칸 안에 있는가. i: 묶음 머리 부호의 자리."""
    if not it.width or not re.fullmatch(_ROW_CODE, it.code, re.I):      # 'AW-1-2'·'AW-1(좌)' 를 기호를 지워 'AW12'·'AW1' 과 같다고 보지 않는다
        return False
    key = re.sub(r"[^0-9A-Z]", "", it.code.upper()), f"{it.width:g}"
    l, right, _, rg, _ = pg.block[i]
    for t in pg.near(rg[1], rg[3]):
        m = re.fullmatch("(" + _ROW_CODE + r")\s?[:：]\s?([\d,]{3,7})", t.s, re.I)
        if m and l <= t.cx < right and (re.sub(r"[^0-9A-Z]", "", m.group(1).upper()), m.group(2).replace(",", "")) == key:
            return True
    return False


def _wide(pg, i):
    """그림 칸을 부호 묶음의 칸 전체(다음 묶음의 머리 부호 앞까지)로 넓힌 장. 머리 부호 자리만 그림 칸으로 잡힌 폭 표 양식(Q현장). 안에 딴 부호가 있으면 None."""
    c, q, _ = pg.tags[i]
    l, _, _, rg, _ = pg.block[i]
    cy = (q[1] + q[3]) / 2
    right = min((pg.block[j][0] for j, (c2, q2, _) in enumerate(pg.tags) if q2[0] > q[2] and abs((q2[1] + q2[3]) / 2 - cy) <= 3 * pg.h and not R._rel(c, c2)), default=pg.bounds[2])
    lo, hi = min(rg[1], q[1]) + pg.h, max(rg[3], q[3]) - pg.h      # 표의 마지막 칸: 부호 줄과 그림 칸을 다 지나는 세로 괘선까지(그 오른쪽은 표제란·범례)
    right = min([right] + [x for x, a, e in pg.lines.v if x > max(rg[2], q[2]) and a <= lo and e >= hi])
    if right <= max(rg[2], q[2]) + pg.h:
        return None
    mates = []
    for j, (c2, q2, _) in enumerate(pg.tags):
        if j != i and l <= (q2[0] + q2[2]) / 2 < right and min(rg[1], q[1]) <= (q2[1] + q2[3]) / 2 <= max(rg[3], q[3]):
            if not R._rel(c, c2):
                return None
            mates.append(j)
    p = copy.copy(pg)
    p.block = list(pg.block)
    p.block[i] = (l, right, right, (l, rg[1], right, rg[3]), mates)
    return p


def _as(pg, it, **kw):
    """부호 하나의 값(폭·높이·부모 부호)만 바꿔 본 장과 부호. 원래 부호는 건드리지 않는다."""
    x = copy.copy(it)
    for k, v in kw.items():
        setattr(x, k, v)
    p = copy.copy(pg)
    p.items = [x if v is it else v for v in pg.items]
    p.tags = [(c, q, x if v is it else v) for c, q, v in pg.tags]
    p.box = dict(pg.box)
    p.box[id(x)] = pg.box[id(it)]
    return p, x


def _with(pg, **kw):
    p = copy.copy(pg)
    p.__dict__.update(kw)
    return p


_MATE = r"(?:\d{1,3}(?:-\d{1,2})?[A-Z]?\s?/\s?[A-Z]{1,4}|[A-Z]{1,4}\s?-\s?\d{1,3}(?:-\d{1,2})?[A-Z]?)"
_MATE_ROW = re.compile(_MATE + r"(?:\s?[,·&]\s?" + _MATE + r"){0,9}\s?[은는]\s?(\S.{0,80}?)(?:\s?,\s?방충망\s?없음)?", re.I)


def _mate_row(s):
    """예외 글이 '부호(여럿) 은/는 유리 사양 하나(, 방충망 없음)' 로 끝까지 읽히는가. '2-1/AW 제외 THK10 …' 처럼 뜻이 다른 글은 읽히지 않는다."""
    s = s.strip()
    m = _MATE_ROW.fullmatch(s[1:-1].strip() if s[:1] == "(" and s[-1:] == ")" else s)
    return bool(m) and _one_glass(m.group(1)) is not None


def _one_glass(s):
    """글이 처음부터 끝까지 유리 하나로 읽히면 그 이름(창 부호나 문·창의 짝이 적힌 글은 아니다), 아니면 None."""
    r = R.name_of([s])
    us = r["units"]
    return r["label"] if len(us) == 1 and _single(r["label"]) and not R._codes_in(s) and not (us[0].role or R._suffix_role(us[0])) and not W.check(s, r["label"]) else None


def _mates_said(pg, i, f):
    """한 칸을 나눠 쓰는 부호들의 예외 글('(2-1/AW 는 THK10 투명유리)')이 모두 같은 칸의 다른 부호 하나씩을 콕 집고, 이 부호가 읽은 글에는 부호가 없는가(공통 사양)."""
    bare = lambda j: re.sub(r"\(.*", "", pg.tags[j][0]).upper()
    mates = {bare(j) for j in pg.block[i][4]} - {bare(i)}      # 'AW-1(좌)'·'AW-1(우)' 가 한 칸이면 'AW-1 은 …' 은 이 부호의 것일 수도 있다
    if not mates or not f.other or f.lead or f.stray or f.far or f.off or f.below:
        return False
    if any(R._codes_in(s) for s in f.lines):
        return False
    return all(w and set(c.upper() for c in w) <= mates and _mate_row(t.s) for t, w in f.other)


def _pages(pg, it, i, var):
    """이름을 확인해 볼 (장, 부호, 확인 글, 무시할 까닭, 사양 행을 볼 부호 자리) 차례. 그림의 창틀을 못 찾아 검사를 못 한 부호는 자기 그림을 다시 찾아서 본다:
    부호마다 그림이 따로 있는 칸은 자기 그림만, 폭 표 양식은 부호 묶음의 칸 전체에서, 눕힌 그림은 폭과 높이를 바꿔서."""
    def table(j):                                  # 폭 표 양식: 그림과 사양 행은 묶음 머리 부호의 것
        w = _wide(pg, j)
        if w is not None and (j in (i, var) or i in w.block[j][4]) and _table_row(w, it, j):
            yield (*((w, it) if j == i else _as(w, it, mini_parent=pg.tags[j][0])), f"폭 표에 {it.code} : {it.width:g} 로 적힘", (), j)
    if var is not None:
        yield from table(var)
        return
    yield pg, it, "", (), i
    own = pg.box[id(it)][0]
    if getattr(it, "p1_fig", None) and own and own != pg.block[i][3] and it.width and it.height:
        fs, _ = R.frames(pg, R._Cell(pg, i, pg.block[i][2]), it.width, it.height, own)
        f = min(fs or (), key=R._Frame.score, default=None)
        if f is not None and all(abs(a - b) <= R.TOL for a, b in zip((f.l, f.t, f.r, f.b), own)):      # 창틀 검사가 정말 이 부호의 그림을 보는 때만
            yield _with(pg, fig=own), it, "", (), i
    yield from table(i)
    for j, (c, _, x) in enumerate(pg.tags):        # 머리 부호 옆에 부호만 따로 적힌 변형('AW-21' 옆의 'AW-21R')
        if j != i and x is not None and R._rel(c, pg.tags[i][0]):
            yield from table(j)
    if it.width and it.height and any(_LAID.search(str(n)) for n in getattr(it, "notes", None) or ()):
        yield (*_as(pg, it, width=it.height, height=it.width), LYING, (7,), i)      # 7: 칸을 세로 구간으로 보는 검사라 눕힌 그림에는 맞지 않는다(까닭은 확인 글에 남는다)


def _place(pg, it):
    """(부호 자리, 폭 표에만 있는 변형 부호면 그 머리 부호의 자리)."""
    at = lambda code=None: next((n for n, x in enumerate(pg.tags) if (x[2] is it if code is None else x[2] is not None and x[0] == code)), None)
    m = next((m for m in map(_VARIANT.match, map(str, getattr(it, "notes", None) or ())) if m), None)
    return at(), at(m.group(1)) if m else None, bool(m)


def confirm(pg, it, ease=frozenset()):
    """자기 칸 글을 끝까지 확인한 이름 → (glass_row 의 판정, 읽은 글, 확인 글) 또는 (None, 읽은 글 또는 None, 까닭).
    ease: 이 종류의 까닭은 이름과 상관없는 것으로 본다. 창틀이 치수와 어긋난 부호는 크기 까닭을 무시하고 한 번 더 본다."""
    i, var, isvar = _place(pg, it)
    if i is None or isvar and var is None:
        return None, None, "일람표에서 부호 자리를 못 찾음"
    found, why = None, "폭 표에서 자기 번호를 확인하지 못함" if isvar else ""
    for p, x, say, more, k in _pages(pg, it, i, var):
        f = R.read(p, x).get("found")
        if f is None or not f.took:
            why = why or NONE
            continue
        found = found or f
        bad = _own_cell(p, k, f)
        if bad:
            why = bad
            continue
        if f.other and not _mates_said(p, k, f):
            why = "같은 칸에 다른 부호의 유리 글이 있어 이 부호의 사양인지 확인하지 못함"
            continue
        for e in (ease, SIZE | ease | set(more)):
            r = R._judge(_with(p, ease=frozenset(e)), x)
            if r["state"] == "채움":
                q = R._judge(p, x)["why"] if e else ""      # 이름과 상관없다고 본 까닭은 그대로 적어 준다
                return r, f, "; ".join(v for v in (": ".join(v for v in (say, q) if v), *(v for v in r["flags"] if v.startswith("제품 기호"))) if v)
            why = r["why"] or why
    return None, found, why


# ---------------------------------------------------------------------------------------------------------------- 판단
CUT = 160                 # 결과에 적는 도면 글의 길이. 판단(_tidy·_LOWE)에는 자르지 않은 글을 쓴다


def _said(f):
    """읽은 유리 글 전체(자르지 않음)."""
    return " / ".join(dict.fromkeys(re.sub(r"\s+", " ", t.raw).strip() for w in f.took for t in w)) if f is not None else ""


def _give(old, new, mode, text, why, left=None):
    """left: '…확인하지 못해 그대로 둠 — <남은 까닭>' 의 남은 까닭만(v66 끝: 뒤의 판단이 이름을 바꾸면 이것만 옮겨 적는다. _one 이 내보내기 전에 지운다)."""
    q = {"old": old, "new": new, "mode": mode, "text": (text or "")[:CUT], "why": why}
    if left:
        q["남음"] = left
    return q


def _single(label):
    return bool(label) and not label.startswith("두께혼합") and _th(label) is not None


def _kinds(label):
    """이름의 종류 낱말들('24T 복층로이강화' → {복층, 로이, 강화}). 아는 낱말로 끝까지 읽히지 않으면 None."""
    m = re.fullmatch(r"[\d.]+T ((?:" + "|".join(_KIND) + r")+|유리)", label or "")
    return set(re.findall("|".join(_KIND), m.group(1))) if m else None


def _lost(old, new, src):
    """두께가 같은 두 이름에서, 앞 이름에만 있고 자기 칸의 글로 사라졌다고 말할 수 없는 종류들(로이는 _LOWE 규칙이 따로 본다). 이름을 못 읽으면 None. src: 앞 이름을 읽은 글.
    글로 분명한 것: 삼중이라고 적힌 유리의 '복층', 반강화라고 적힌 유리의 '강화'(앞 글에도 강화가 따로 없을 때: '반강화' 의 강화를 읽은 것)."""
    a, b = _kinds(old), _kinds(new)
    if a is None or b is None:
        return None
    half = "반강화" in a and "반강화" in b and not re.search(D._KIND_FIX["강화"], src or "", re.I)
    return a - b - {"로이"} - ({"복층"} if "삼중" in b else set()) - ({"강화"} if half else set())


def _window(pg, it, old):
    """창: 앞 이름이 자기 칸의 글과 다를 때(두께가 없거나 다름, 두께는 같고 종류가 다름) → (판단 또는 None, 두께가 같은 이름을 견준 것인가)."""
    was, (i, _, isvar) = R.read(pg, it), _place(pg, it)
    blank = was["label"] is None and _th(old) is None      # 앞 이름에도 두께가 없고 부호 밑 칸에서 유리 글을 못 읽음: 폭 표 양식의 머리 부호는 묶음의 칸 전체에서 다시 본다
    if not isvar and not blank and (not _single(was["label"]) or _tidy(was["label"], _said(was.get("found"))) == old):
        return None, False
    r, f, say = confirm(pg, it)
    text = _said(f)
    if r is not None:
        new = _tidy(r["label"], text)
        same = _th(new) == _th(old)
        if not _single(new) or new == old:
            return None, same
        if same:                                   # 두께는 같고 종류만 다름: 앞 이름의 종류가 빠지는 바꿈은 글로 분명한 것만
            lost = _lost(old, new, _src(it))
            if lost is None or lost:
                return _give(old, None, "표시", text, f"자기 칸의 글({new})과 지금 이름({old})이 다르나 " + (f"앞 이름에 있는 종류({'·'.join(sorted(lost))})를 자기 칸의 글에서 찾지 못해" if lost else "이름의 종류를 견주지 못해") + " 그대로 둠",
                             f"앞 이름에 있는 종류({'·'.join(sorted(lost))})를 자기 칸의 글에서 찾지 못함" if lost else "자기 칸의 글과 이름의 종류를 견주지 못함"), same
        if "로이" not in new and (_LOWE.search(text) or "로이" in old and _LOWE.search(_src(it))):
            return _keep_lowe(old, new, text), same
        return _give(old, new, "이름", text, say), same
    same = _th(was["label"]) == _th(old)
    if isvar or blank or i is None:
        return None, same
    q = _reread(pg, it, old, i) if same else None
    if q or _own_cell(pg, i, f):
        return q, same                             # 자기 칸의 글인지 모르면 그 글을 적지 않는다
    return _give(old, None, "표시", text, f"자기 칸의 글({_tidy(was['label'], text)})과 지금 이름({old})이 다르나 확인하지 못해 그대로 둠 — {_quote(say)}", _quote(say)), same


def _reread(pg, it, old, i):
    """확인은 못 했지만 앞 이름이 바로 이 글을 읽어 나온 부호: 같은 글을 다시 읽어 종류만 바로잡는다(두께는 같을 때만). 면적은 앞 이름으로 이미 내던 것이라 새로 확정되는 것이 없다.
    ① 사양 행에서 읽은 유리 글이 앞 이름을 읽은 글(_src)에 그대로 있고, 앞 이름이 그 글만으로도 똑같이 나오고, 그 글을 뺀 나머지와 칸 둘레에 다른 유리 글이 없다.
    ② 그 글과 딸린 줄이 아는 말로 끝까지 읽힌다(보류 까닭이 REREAD 의 종류, 곧 크기·유리 범위·빗금·유리를 말하지 않는 그림에 붙은 글뿐이다. 짝 이름·모르는 말·다른 재료 글은 그대로 보류).
    ③ 앞 이름의 종류가 빠지지 않는다(_lost, _LOWE)."""
    was = R.read(pg, it)
    f = was.get("found")
    if f is None or not f.took or was.get("src") != "사양 행":
        return None
    text = _said(f)
    new = _tidy(was["label"], text)
    ts = [t for w in f.took for t in w]
    if not _single(new) or _th(new) != _th(old) or new == old or any(isinstance(t, R._ML) for t in ts) or len(_found_texts(f)) != len(ts):
        return None
    flat = lambda v: re.sub(r"\s+", " ", v).strip()
    src, lines = flat(_src(it)), [flat(t.raw) for t in ts]
    rest = src
    for v in lines:
        if not v or v not in rest:
            return None
        rest = rest.replace(v, " ", 1)
    if D.GW_RE.search(rest) or D.glass_label(" ".join(lines)) != old:
        return None
    r = R._judge(_with(pg, ease=REREAD), it)
    if r["state"] != "채움" or _tidy(r["label"], text) != new or r["layers"] != D.glass_layers(it) or _lost(old, new, src) != set():
        return None
    if "로이" not in new and (_LOWE.search(text) or "로이" in old and _LOWE.search(src)):
        return None
    left = "; ".join(v for v in (_own_cell(pg, i, f), R._judge(pg, it)["why"]) if v)
    if not left:
        return None
    return _give(old, new, "이름", text, f"{AGAIN}(앞 이름 {old} 도 이 글에서 나옴. 두께·면적은 앞과 같음) — 남은 확인: {_quote(left)}")


def _quote(say):
    """'뜻을 모르는 말이 있음: 없음' 이 '없다' 로 읽히지 않게 도면의 말을 따옴표로 묶는다."""
    return re.sub(r"(모르는 말이 있음): ([^;—]{1,60})", r"\1('\2')", say)


def _found_texts(f):
    """자기 칸 둘레에서 찾은 유리 글 전부(이 부호 것으로 정하지 못한 글도)."""
    return [t.s for w in f.took for t in w] + [t.s for q in (f.lead, f.stray, f.far, f.off, f.below, f.over, f.other) for t, *_ in q if hasattr(t, "s")] + list(f.notes) if f is not None else []


# ------------------------------------------------------------------------------------------------- v66 끝: 문 부호의 종류, 낱말 표
TABLE = "낱말 표로 다시 읽음"


def _from_src(f, src, old):
    """자기 칸에서 읽은 유리 글이 앞 이름을 읽은 글(src)에 그대로 있고, 앞 이름이 그 글만으로도 똑같이 나오고, 그 글을 뺀 나머지와 칸 둘레에 다른 유리 글이 없는가(_reread 의 ①)."""
    ts = [t for w in f.took for t in w]
    if any(isinstance(t, R._ML) for t in ts) or len(_found_texts(f)) != len(ts):
        return False
    flat = lambda v: re.sub(r"\s+", " ", v).strip()
    rest, lines = flat(src), [flat(t.raw) for t in ts]
    for v in lines:
        if not v or v not in rest:
            return False
        rest = rest.replace(v, " ", 1)
    return not D.GW_RE.search(rest) and D.glass_label(" ".join(lines)) == old


def _again(pg, it, old):
    """문 부호: 앞 이름이 바로 이 글을 읽어 나온 것이고 자기 칸의 유리 사양이 그 글 하나뿐일 때, 같은 글을 다시 읽어 종류만 바로잡는다(두께는 같을 때만).
    문짝·고정창을 그림에서 가르지 않는다: 유리 면적은 앞 이름으로 이미 내던 그대로이고(문짝을 빼는 계산도 앞과 같다) 줄 이름만 바뀐다.
    ① 사양 행에서 읽은 글이 앞 이름을 읽은 글에 그대로 있고 다른 유리 글이 없다(_from_src) ② 이름 있는 유리 글이 모두 같은 이름이고 나머지 글은 아는 말이다
    ③ 그 글이 아는 말로 끝까지 읽히고 이름과 맞는다(glass_words.check) ④ 앞 이름의 종류가 빠지지 않는다(_lost, _LOWE).
    하나라도 모자라면 이름은 그대로 두고, 그 글이 앞 이름을 읽은 글일 때만 다른 점을 표시한다."""
    i = _place(pg, it)[0]
    if i is None:
        return None
    was = R.read(pg, it)
    f = was.get("found")
    if f is None or not f.took or was.get("src") != "사양 행" or not _single(was["label"]):
        return None
    text, src = _said(f), _src(it)
    new = _tidy(was["label"], text)
    if _th(new) != _th(old) or new == old or not _from_src(f, src, old):
        return None
    us = was.get("units") or ()
    named = [u for u in us if u.name()]
    bad = ""
    if not named or any(_tidy(u.name(), text) != new for u in named):
        bad = "유리 사양이 하나로 읽히지 않음"
    elif any(W.words(u.text)[1] for u in us if not u.name()):
        bad = "유리 글 옆에 뜻을 모르는 글이 있음('" + ", ".join(dict.fromkeys(x for u in us if not u.name() for x in W.words(u.text)[1]))[:40] + "')"
    elif all(W.check("\n".join(f.lines), was["label"], n) for n in (1, 2)):      # 겹수는 이름과 상관없다(겹수는 앞과 같은 방법으로 따로 정한다)
        bad = _quote(W.check("\n".join(f.lines), was["label"], D.glass_layers(it)))
    elif _lost(old, new, src) != set():
        bad = _lost_say(_lost(old, new, src))
    elif "로이" not in new and (_LOWE.search(text) or "로이" in old and _LOWE.search(src)):
        bad = "로이로 볼 수 있는 표기가 있음"
    if bad:
        return _give(old, None, "표시", text, f"자기 칸의 글({new})과 지금 이름({old})이 다르나 확인하지 못해 그대로 둠 — {bad}", bad)
    return _give(old, new, "이름", text, f"{AGAIN}(앞 이름 {old} 도 이 글에서 나옴. 두께·면적은 앞과 같음) — 남은 확인: 문짝과 고정창 칸을 그림에서 가르지 않음(자기 칸의 유리 사양은 이 글 하나뿐)")


def _lost_say(lost):
    """_lost 의 결과를 까닭 글로. 빠진 종류가 없으면 None."""
    if lost is None:
        return "앞 이름과 자기 칸 글의 종류를 견주지 못함"
    return f"앞 이름에 있는 종류({'·'.join(sorted(lost))})를 자기 칸의 글에서 찾지 못함" if lost else None


def _specs(src):
    """앞 이름을 읽은 글을 유리 사양마다 나눈다: 괄호 밖에서 유리 낱말에 붙은 두께가 적힌 자리마다 새 사양이다(괄호 안의 낱장 '6MM유리' 는 아니다). 이웃 칸의 글이 섞여 있을 수 있다."""
    depth, deep = 0, []
    for ch in src:
        deep.append(depth)
        depth += (ch in "([") - (ch in ")]")
        depth = max(depth, 0)
    cut = []
    for p in sorted({p for p, _ in D._glass_near_th(src, True) if not deep[p]}):
        m = re.search(r"(?:THK\s?\.?|T\s?=?)\s*$", src[:p], re.I)
        cut.append(m.start() if m else p)
    return [src[a:b] for a, b in zip([0] + cut[1:], cut[1:] + [len(src)])] if len(cut) > 1 else [src]


# 낱말 표(v66 끝 3차): 원칙을 뒤집었다. 정규식으로 읽은 종류를 믿지 않고, 앞 이름을 읽은 유리 글 하나가 처음부터 끝까지 아는 꼴로 읽힐 때만(glass_row.name_of + glass_words.check) 그 이름을 쓴다.
#   유리 글: 괄호 밖에서 유리 낱말에 붙은 두께가 적힌 자리부터, 유리 낱말·'+' 구성이 이어지다 괄호 하나가 닫히는 데까지(두께 + 종류 낱말 + 구성 괄호). 괄호 밖의 '/'·':' 에서 끝난다.
#   그 밖의 글(틀·철물 등)에는 유리로 볼 수 있는 말이 하나도 없어야 한다. 아는 말 셋만 봐준다: 줄 이름 '유리/마감'·'유리 및 마감', 문 이름 '…유리문', 자리 이름 '접합부분'.
#   유리 글이 여럿이면 하나씩 읽어 이름이 모두 같아야 한다.
#   앞 이름의 종류가 빠지는 바꿈은 396묶음에 실제로 있는 세 꼴뿐이다: ① '트리플로이복층유리' 의 삼중(→ 복층) ② '+' 구성에 유리가 석 장인 '복층유리' 의 복층(→ 삼중) ③ 자리 이름 '접합부분' 의 접합
_T_REST_OK = re.compile(r"유\s?리\s?(?:/|및)\s?마\s?감|(?<![가-힣])(?:[가-힣]{1,4})?유리문|접합부분")
_T_ROLE = re.compile(r"(?:DOOR|FIX|도어|문|고정창|여닫이창?|미서기창?|프로젝트창?|PJ|창|내부|외부|상부|하부|상|하)\s?[:：]\s?/?\s?$", re.I)
_T_TRIPLE = re.compile(r"트리플로이(?=복층유리)")
_T_THICK = re.compile(r"(?<![\d.A-Za-z×*])(?:THK\s?\.?\s?|T\s?=\s?)?(\d{1,2}(?:\.\d)?)\s?(?:T|MM|㎜)(?![A-Za-z\d])(?!\s?[xX×*]\s?\d)|(?<![\dA-Za-z])THK\s?\.?\s?(\d{1,2})(?![\d.])(?!\s?[xX×*]\s?\d)", re.I)
_T_UNIT = re.compile(r"(?:T|MM|㎜)(?![A-Z가-힣])", re.I)


def _glassy(s):
    """유리 사양으로 볼 수 있는 말이 있는가(넓게 본다: 걸리면 이름을 바꾸지 않는 쪽이다)."""
    return bool(D.GW_RE.search(s) or re.search(r"\d\s?-\s?\d|\+\s?\d(?!\d{0,2},\d{3})|\d\s?\+|GLASS|유\s리", s, re.I) or any(rx.search(s) for _, rx in D._T_KIND))


def _phrases(src):
    """앞 이름을 읽은 글 → ([유리 글 (시작, 끝)], 깊이). 유리 낱말에 붙은 두께가 괄호 밖에 적힌 자리마다 하나."""
    depth, deep = 0, []
    for ch in src:
        deep.append(depth)
        depth = max(depth + (ch in "([") - (ch in ")]"), 0)
    cut = []
    for p in sorted({p for p, _ in D._glass_near_th(src, True) if not deep[p]}):
        m = re.search(r"(?:THK\s?\.?|T\s?=?)\s*$", src[:p], re.I)
        cut.append((m.start() if m else p, p))
    if not cut:                                    # 유리 낱말 없이 '+' 구성만 적은 글: '43MM 5더블로이+14아르곤+5일반+…'
        for m in re.finditer(r"(?<![\d.A-Za-z])\d{1,2}(?:\.\d)?\s?(?:T|MM|㎜)\s{1,3}(?=\d[^\s+]{0,12}\+)", src, re.I):
            if not deep[m.start()]:
                cut.append((m.start(), m.start()))
    out = []
    for k, (a, p) in enumerate(cut):
        stop = cut[k + 1][0] if k + 1 < len(cut) else len(src)
        i, end, first = p, p, True
        while i < stop:
            if src[i].isspace():
                i += 1
                continue
            j = i
            while j < stop and (deep[j] or not src[j].isspace() or src[j] in "(["):      # 낱말 하나(괄호는 통째로)
                j += 1
            w = src[i:j]
            flat = "".join(ch for q, ch in enumerate(w, i) if not deep[q] and ch not in "([")      # 괄호 밖의 글자
            if not first and (w == "/" or re.search(r"[:：/]", flat) or not (w[0] in "([" or w == "+" or _T_UNIT.fullmatch(w) or _glassy(w))):
                break
            end, i, first = j, j, False
            if w[-1] in ")]":                    # 꼴은 '두께 + 종류 낱말 + 구성 괄호 하나' 까지다: 괄호 뒤의 글은 유리 글이 아니다
                break
        out.append((a, end))
    return out, deep


def _kset(name):
    """이름의 여섯 종류(반강화 안의 강화는 강화가 아니다)."""
    return {k for k in D.TABLE_KINDS if k in ((name or "").replace("반강화", "@") if k == "강화" else (name or ""))}


def _strict(s):
    """유리 글 하나가 처음부터 끝까지 유리 하나로 읽히면 (이름, 봐준 빠짐). 후보는 glass_row 가 읽은 이름과 낱말 표의 정규식이 읽은 이름이고, glass_words.check 가 가린다."""
    r = R.name_of([s])
    us = r["units"]
    if len(us) != 1 or R._codes_in(s) or us[0].role or R._suffix_role(us[0]):
        return None
    alt = _T_TRIPLE.sub("로이", s)
    for c in dict.fromkeys((r["label"], D._table_label(s))):
        if not _single(c) or _kinds(c) is None or not _kinds(c) <= set(D.TABLE_KINDS):      # 여섯 종류 밖의 이름(불투명·방화 등)은 낱말 표가 다루지 않는다
            continue
        if not W.check(s, c):
            return _tidy(c, s), set()
        if alt != s and "삼중" not in c and "복층" in c and not W.check(alt, c):      # ① 트리플로이복층유리: 코팅 이름
            return _tidy(c, s), {"삼중"}
    return None


def _table_read(src):
    """앞 이름을 읽은 글 전체 → (이름, 빠져도 되는 종류) 또는 None(아는 꼴로 끝까지 읽히지 않음)."""
    if len(src) > 2000:
        return None
    ps, deep = _phrases(src)
    if not ps:
        return None
    names, ok = set(), set()
    for a, b in ps:
        got = _strict(src[a:b])
        if got is None:
            return None
        names.add(got[0])
        ok |= got[1]
    if len(names) != 1:
        return None
    rest, at = [], 0
    for a, b in ps:
        rest.append(src[at:a])
        at = b
    rest.append(src[at:])
    if rest[-1].lstrip()[:1] == "+" or len(ps) == 1 and _T_ROLE.search(rest[0]):      # '+' 로 더 이어지는 글, 한 자리('FIX :')의 유리만 적은 글
        return None
    left = " | ".join(_T_REST_OK.sub(" ", x) for x in rest)
    if _glassy(left) or any(float(m.group(1) or m.group(2)) >= 3 for m in _T_THICK.finditer(left)):      # 유리로 볼 수 있는 말, 유리 두께일 수 있는 숫자(3 이상 두 자리 + T·MM, THK + 두 자리)
        return None
    name = names.pop()
    if "삼중" in name:
        ok.add("복층")                             # ② 유리 석 장
    if "접합부분" in " ".join(rest) and not any(re.search(r"접합|PVB", src[a:b], re.I) for a, b in ps) and not re.search(r"접합|PVB", left, re.I):
        ok.add("접합")                             # ③ 자리 이름
    if "반강화" in name and not re.search(D._KIND_FIX["강화"], src, re.I):
        ok.add("강화")                             # '반강화' 안의 강화(_tidy 와 같은 규칙)
    return name, ok


def table_name(src):
    """낱말 표로 읽은 이름. 아는 꼴로 끝까지 읽히지 않거나, fix 로 읽은 이름의 종류가 세 꼴 밖에서 빠지면 None."""
    got = _table_read(src)
    if got is None or _kset(D.glass_label(src, True)) - _kset(got[0]) - got[1]:
        return None
    return got[0]


def _table(pg, it, old, src, left=""):
    """낱말 표(derived.glass_label(table=True)): 앞 이름을 읽은 바로 그 글을 표로 다시 읽어 종류만 바로잡는다(두께는 그대로). left: 자기 칸 확인에서 남은 까닭.
    로이가 빠지는 바꿈은 여기서 하지 않는다(_word_le). 자기 칸에서 읽은 유리 글의 두께가 앞 이름의 두께와 다르면 앞 이름의 두께부터 틀린 것이라 손대지 않는다.
    자기 칸의 유리 글이 자리마다 이름이 다르면(창 24T 복층 / 문 24T 복층강화) 한 이름으로 고치지 않고 표시한다.
    자기 칸의 글이 아는 말로 끝까지 읽혔는데(glass_words.check) 표의 여섯 종류가 그 이름과 다르면 두 읽기가 엇갈린 것이라 그대로 둔다."""
    got, guess = _table_read(src), D._table_label(src)
    new = got[0] if got else guess                 # guess: 정규식만으로 읽은 이름. 표시를 낼지 볼 때만 쓰고 이름은 바꾸지 않는다
    if not _single(old) or not _single(new) or _th(new) != _th(old) or new == old or "로이" in old and "로이" not in new:
        return None
    if got and _kset(old) - _kset(new) - got[1]:      # 앞 이름의 종류가 빠지는 바꿈은 아는 세 꼴만
        return None
    was = R.read(pg, it) if pg is not None and _place(pg, it)[0] is not None else {}
    f, lab = was.get("found"), was.get("label")
    names = list(dict.fromkeys(_tidy(u.name(), u.text) for u in was.get("units") or () if u.name()))
    if names and not any(_th(n) == _th(old) for n in names):
        return None
    if len(names) > 1:
        return _give(old, None, "표시", _said(f), f"유리 글이 자리마다 다르게 적혀({' / '.join(names)}) 한 이름({new})으로 고치지 않고 '{old}' 그대로 둠 — 어느 칸이 어느 유리인지 확인")
    each = list(dict.fromkeys(D._table_label(s) or "유리 글 아님" for s in _specs(src))) if not got else [new]
    if len(each) > 1:                              # 유리 사양이 둘 이상인데 따로 읽은 이름이 다르다: 어느 글이 이 부호의 유리인지 모른다(이웃 칸의 글일 수 있다)
        return _give(old, None, "표시", re.sub(r"\s+", " ", src).strip(), f"앞 이름을 읽은 글에 유리 사양이 여럿이고 따로 읽은 이름이 서로 달라({' / '.join(each)}) '{old}' 그대로 둠 — 이 부호의 유리 글이 어느 것인지 확인")
    if not got:                                    # 아는 꼴로 끝까지 읽히지 않음: 앞 이름 그대로(표시는 앞의 판단이 낸 것)
        return None
    if f is not None and _single(lab) and _th(lab) == _th(old) and not all(W.check("\n".join(f.lines), lab, n) for n in (1, 2)) \
            and _kinds(_tidy(lab, _said(f))) is not None and _kinds(_tidy(lab, _said(f))) & set(D.TABLE_KINDS) != _kinds(new):
        return None
    k = min((p for p, v in D._glass_near_th(src) if float(v) == _th(old)), default=0)
    text = re.sub(r"\s+", " ", src[max(0, k - 30):k + CUT]).strip()
    return _give(old, new, "이름", text, f"{AGAIN}({TABLE}. 앞 이름 {old} 도 이 글에서 나옴. 두께·면적은 앞과 같음) — 남은 확인: {_quote(left) if left else '자기 칸 확인은 따로 하지 않음(글은 앞 이름을 읽은 글 그대로)'}")


NAMED = "예외 글이 이 부호를 집어 말함"


def _named_row(s, code):
    """예외 글 한 줄이 부호 code 하나만 집어 유리 하나를 말하면 그 이름. 괄호 구분이 붙은 부호('AW-1(B)')에는 쓰지 않는다('AW-1 은 …' 이 어느 쪽 것인지 모른다).
    바깥 괄호는 처음과 끝이 한 짝일 때만 벗긴다('(…)(…)' 는 그대로 두어 읽히지 않는다). '제외'·'아님' 이 든 글은 읽지 않는다."""
    v, depth = s.strip(), 0
    if "(" in code or re.search(r"제외|아님|아니|말고", v):
        return None
    if v[:1] == "(" and v[-1:] == ")":
        for k, ch in enumerate(v):
            depth += (ch == "(") - (ch == ")")
            if depth == 0 and k < len(v) - 1:
                return None
        v = v[1:-1].strip()
    m = _MATE_ROW.fullmatch(v)
    if not m or [c.upper() for _, c in R._codes_in(s)] != [code.upper()]:
        return None
    return _one_glass(m.group(1))


def _named(pg, it, old, src):
    """두께를 못 읽은 이름(두께미상)의 창: 자기 칸의 유리 글이 모두 이 부호만 집어 말한 예외 글('(2-1/AW는 THK10 투명유리, 방충망 없음)')이고 그 유리가 하나일 때 그 이름.
    유리 면적은 앞 이름으로 이미 내던 그대로다(크기·유리 범위는 새로 확인하지 않는다). 앞 이름을 읽은 글에 유리 글이 따로 있으면 하지 않는다."""
    if old != "두께미상" or D.GW_RE.search(src) or _place(pg, it)[0] is None:
        return None
    f = R.read(pg, it).get("found")
    ts = [t for w in f.took for t in w] if f is not None else []
    if not ts or any(isinstance(t, R._ML) for t in ts) or len(_found_texts(f)) != len(ts):
        return None
    names = set()
    for t in ts:
        name = _named_row(t.s, it.code)
        if name is None:
            return None
        names.add(name)
    new = names.pop() if len(names) == 1 else None
    if not _single(new):
        return None
    return _give(old, new, "이름", _said(f), f"{NAMED}(같은 칸을 쓰는 부호들 가운데 이 부호의 유리만 따로 적음) — 남은 확인: 크기와 유리 범위는 새로 확인하지 않음(면적은 앞과 같음)")


# ------------------------------------------------------------------------------------------------- 문과 고정창의 유리가 따로 적힌 부호
def _leaf_page(pg, it, i, boxes):
    """'DOOR: 강화도어 12T / …' 사양 줄과 그림의 지시선 글 '강화도어 12T' 를 같은 것으로 확인했을 때만, 그 줄을 문짝 유리('DOOR: 강화유리 12T')로 읽게 한 장 → (장, 까닭).
    유리 사양이 정확히 둘이고 DOOR 로 적은 것이 그 하나일 때만이다. 다른 자리의 '강화도어' 는 그대로 모르는 말이다."""
    f = R.read(pg, it).get("found")
    if f is None or len(f.lines) != len(f.took):
        return None, "자기 칸에서 유리 글을 못 읽음"
    spec = [(m, w) for m, w in zip(map(_LEAF_LINE.fullmatch, map(str.strip, f.lines)), f.took) if m]
    if len(spec) != 1:
        return None, "문짝 사양 줄(DOOR: 강화도어 …T)이 하나가 아님"
    th, mine = spec[0][0].group(1), spec[0][1]
    if not LEAF_TH[0] <= float(th) <= LEAF_TH[1]:
        return None, f"문짝 두께 {th} 는 유리 두께로 볼 수 없음"
    if _one_glass(spec[0][0].group(2).strip()) is None:
        return None, "문짝 사양 뒤의 글이 유리 하나로 끝까지 읽히지 않음"
    cells = [t for w in f.took for t in w] + [t for q in (f.lead, f.stray, f.off, f.below) for t, *_ in q]
    figs = [t for t in cells if not any(t is u for u in mine) and _LEAF_FIG.fullmatch(t.s.strip())]
    if not figs:
        return None, "그림에 문짝을 가리키는 '강화도어 …T' 글이 없음"
    if any(_LEAF_FIG.fullmatch(t.s.strip()).group(1) != th for t in figs):
        return None, "그림의 문짝 두께와 사양 줄의 문짝 두께가 다름"
    if not boxes or not all(any(R._leader(pg, t, b, REACH, tip=True) for b in boxes) for t in figs):
        return None, "그림의 '강화도어' 글이 문짝을 가리키는지(지시선 끝) 확인하지 못함"
    swap = {}
    for t in mine:
        if "도어" in t.s:
            swap[id(t)] = u = copy.copy(t)
            u.s = re.sub(r"강화\s?도어", "강화유리", t.s)
    gone = {id(t) for t in figs}
    p = _with(pg, texts=[swap.get(id(t), t) for t in pg.texts if id(t) not in gone], glass=[swap.get(id(t), t) for t in pg.glass if id(t) not in gone],
              leads=None if pg.leads is None else [t for t in pg.leads if id(t) not in gone])
    p.__dict__.pop("_ys", None)
    return p, ""


def _pair(pg, it):
    """자기 칸의 유리가 정확히 둘이고, 하나는 문짝 것이고 다른 하나는 고정창 것(FIX)이거나 자리를 안 적은 것인가 → (문 유리 이름, 다른 유리 이름, 고정창이라고 적혔는가) 또는 None."""
    us = R.read(pg, it).get("units") or ()
    if len(us) != 2 or any(_LOWE.search(u.text) and "로이" not in (u.name() or "") for u in us):      # 이름에 못 담은 로이 표기가 있으면 옮기지 않는다
        return None
    door = [u for u in us if u.role and R._R_DOOR.search(u.role) and not R._R_FIX.search(u.role) and not R._R_OPEN.search(u.role)]
    rest = [u for u in us if not any(u is d for d in door)]
    if len(door) != 1 or rest[0].role and not (R._R_FIX.search(rest[0].role) and not R._R_DOOR.search(rest[0].role) and not R._R_OPEN.search(rest[0].role)):
        return None
    a, b = door[0].name(), rest[0].name()
    return (a, b, bool(rest[0].role)) if _single(a) and _single(b) and _th(a) != _th(b) else None


def parts(sh, region, l, r, tol=2):
    """그림의 가로 치수 가운데 l~r 을 빈틈 없이 이어 채우는 부분 치수 [(왼, 오른, 값)] — 여러 줄이면 가장 잘게 나뉜 것. 글과 치수선 길이가 다른 치수는 쓰지 않는다. 없으면 []."""
    from .glass_review import _inside
    ds = sorted({(min(d["span"]), max(d["span"]), d["val"]) for d in sh.dims or [] if d.get("o") == "h" and _inside(d["tx"], d["ty"], region)
                 and d["val"] > 0 and abs(abs(d["span"][1] - d["span"][0]) - d["val"]) <= tol and min(d["span"]) >= l - tol and max(d["span"]) <= r + tol}, key=lambda s: (s[1], s[0]))
    best = [(l, [])]
    for a, b, v in ds:
        pre = max((c for e, c in best if abs(e - a) <= tol), key=len, default=None)
        if pre is not None and b - a > tol:
            best.append((b, pre + [(a, b, v)]))
    return max((c for e, c in best if c and abs(e - r) <= tol), key=len, default=[])


WIDE = 1200               # v67: 그림 칸 바로 밖(위아래)에 적힌 부분 치수 줄을 찾는 거리(mm). 창틀 양 끝과 꼭 맞게 이어지는 줄만 쓴다(parts)


def _wide_region(pg, it):
    """부호의 칸을 위아래로 WIDE 만큼 넓힌 네모. 같은 장의 다른 부호 칸(가로로 겹치는 것)에는 들어가지 않게 그 앞에서 멈춘다(이웃 부호의 치수를 가져오지 않는다)."""
    a, b, c, d = it.region
    lo, hi = min(b, d), max(b, d)
    lo2, hi2 = lo - WIDE, hi + WIDE
    for o in getattr(pg, "items", None) or ():
        rg = getattr(o, "region", None)
        if o is it or not rg or rg == it.region or min(rg[2], c) - max(rg[0], a) <= 0.2 * min(c - a, rg[2] - rg[0]):
            continue                               # 옆 칸과 괘선 두께만큼 겹치는 것은 가로로 겹치는 것이 아니다
        ol, oh = min(rg[1], rg[3]), max(rg[1], rg[3])
        if ol >= hi - 1:
            hi2 = min(hi2, ol)
        elif oh <= lo + 1:
            lo2 = max(lo2, oh)
        else:                                      # 내 칸과 위아래로 겹치는 다른 부호 칸이 있으면 넓히지 않는다
            return it.region
    return (a, lo2, c, hi2)


def _fixed_left(pg, it, i, boxes, wide=False):
    """문짝 상자(장 좌표)를 뺀 모든 칸이 실제 창틀 선으로 닫히고 고정 표시(F)가 있는가 → 까닭 또는 ''. 문이 없는 그림은 boxes=[] 로 모든 칸을 본다.
    wide(v67, 두께혼합 줄의 부호만): 부분 치수 줄이 그림 칸 바로 밖에 적힌 양식은 칸을 위아래로 WIDE 만큼 넓혀 한 번 더 찾는다."""
    from .glass_review import fixed_panes_check
    if pg.rot:
        return "돌려 그린 장이라 칸을 확인하지 못함"
    rg = pg.block[i][3]
    fs, _ = R.frames(pg, R._Cell(pg, i, pg.block[i][2]), it.width, it.height, rg)
    f = min(fs or (), key=R._Frame.score, default=None)
    if f is None or f.diffs():
        return "그림의 창틀을 치수대로 찾지 못함"
    if not getattr(it, "region", None):
        return "부호의 칸 자리를 모름"
    row = parts(it.region_sheet, it.region, f.l, f.r)
    if not row and wide:
        row = parts(it.region_sheet, _wide_region(pg, it), f.l, f.r)
    if not row:
        return "그림의 폭을 채우는 부분 치수를 찾지 못함"
    runs = _column_runs(it, row) if wide else [row]
    ok, why, _ = fixed_panes_check(it.region_sheet, [(f.t, f.b, [(x, True) for x in runs])], boxes, ())
    return "" if ok else why or "고정 칸을 확인하지 못함"


def _column_runs(it, row):
    """부분 치수 줄에서 '기둥' 글로 창 크기에서 이미 뺀 구간(pieces 의 frameless, 면적에도 안 든다)을 빼고 양옆을 따로 확인할 줄 묶음으로.
    뺀 구간과 양 끝·값이 맞는 치수 구간만 뺀다. 하나라도 안 맞으면 줄을 그대로(앞 동작)."""
    fl = getattr(it, "frameless", None) or {}
    if fl.get("kind") != "기둥글" or not fl.get("excluded"):
        return [row]
    drop = set()
    for e in fl["excluded"]:
        hit = [k for k, (a, b, v) in enumerate(row) if abs(a - e[0]) <= 5 and abs(b - e[2]) <= 5 and abs(v - e[4]) <= 1]
        if len(hit) != 1:
            return [row]
        drop.add(hit[0])
    runs, cur = [], []
    for k, part in enumerate(row):
        if k in drop:
            if cur:
                runs.append(cur)
            cur = []
        else:
            cur.append(part)
    if cur:
        runs.append(cur)
    return runs or [row]


def _mix_ths(old):
    """'두께혼합(문 12T / 24T, …)' 이름의 괄호 안에 적힌 두께들."""
    old = old or ""
    if not old.startswith("두께혼합(") or "미확인" in old:      # '나머지 칸 유리 미확인' 은 모르는 유리가 섞였다는 말이다
        return set()
    ths = [float(v) for v in re.findall(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\s?T(?![A-Za-z])", old)]      # 괄호 안에 괄호가 있어도 이름 전체에서, 소수 둘째 자리(10.76T)도
    return set(ths) if len(ths) == len(set(ths)) else set()      # 같은 두께가 두 번이면 종류가 다른 유리가 더 있는 것


def mix_name(q, cut):
    """두께혼합 줄 이름. cut: 문짝 유리를 이미 뺐는가(또는 문짝이 없는가). 문짝 유리가 남아 있지 않으면 문 유리를 이름에 넣지 않는다."""
    if cut:
        return f"두께혼합(고정창 {q['fixed']} / 나머지 칸 유리 미확인, 두께별 면적 확인)"
    return f"두께혼합(문 {q['door']} / 고정창 {q['fixed']}, 두께별 면적 확인)"


def _two(pg, it, old, mixed=False):
    """문과 고정창의 유리 두께가 따로 적혔는데 한 두께로만 이름 지은 부호.
    mixed(v67): 앞 이름이 이미 '두께혼합(…)' 인 부호. 같은 확인을 하되, 문짝을 뺀 나머지가 모두 고정 표시인 때(잔량)와 문짝 없이 모두 고정 표시인 때(이름)만 답하고 나머지는 None(앞 이름과 글 그대로)."""
    from . import tempered_glass as T
    i, _, isvar = _place(pg, it)
    if i is None or isvar or not it.width or not it.height:
        return None
    f = R.read(pg, it).get("found")
    if f is None or not f.took:
        return None
    leafy = any(_LEAF_LINE.fullmatch(s.strip()) for s in f.lines)
    pair = None if leafy else _pair(pg, it)
    if not leafy and (pair is None or not pair[2] or not mixed and _th(old) not in (_th(pair[0]), _th(pair[1]))):
        return None                                # 'DOOR: 24T … / FIX: 22T …' 또는 'DOOR: 강화도어 12T / 강화유리 10T' 꼴만 본다
    min_w = D.load_rules()["유리주위코킹"].get("최소유리폭", 150)
    sp = T.split_glass_door(it, D.glass_key(it), D.glass_layers(it), min_w)
    fig = sp.get("_fig") if sp["ok"] else None
    ox, oy = fig["org"] if fig else (0, 0)
    boxes = [(a + ox, b + oy, c + ox, d + oy) for a, b, c, d in fig["leaf_boxes"]] if fig else []
    text, p, why = _said(f), pg, ""
    if leafy:
        p, why = _leaf_page(pg, it, i, boxes)
        if p is None:
            if mixed:
                return None
            return _give(old, None, "표시", text, f"사양 글에 문짝(강화도어)과 다른 유리가 따로 적혔으나 확인하지 못해 '{old}' 그대로 둠 — " + (f"문짝을 그림에서 못 가름({sp['why']})" if not sp["ok"] else why))
        pair = _pair(p, it)
        if mixed and (pair is None or pair[2]):
            return None
        if not mixed and (pair is None or pair[2] or _th(old) != _th(pair[0])):
            return _give(old, None, "표시", text, f"사양 글의 유리가 문짝 것 하나와 나머지 하나로 읽히지 않아 '{old}' 그대로 둠")
    door, fixed, named = pair
    if mixed and (_th(door) == _th(fixed) or _mix_ths(old) != {_th(door), _th(fixed)}):      # 앞 이름에 든 두께가 지금 읽은 문·고정창 두께 둘과 꼭 같을 때만(셋이 섞인 줄, 다른 두께의 줄은 그대로)
        return None
    more = {"door": door, "fixed": fixed, "leaf": sp["area"] if sp["ok"] else 0.0, "leaves": sp["leaves"] if sp["ok"] else 0, "has": True if sp["ok"] else None}
    r, g, say = confirm(p, it)
    clean = r is not None and R._judge(p, it)["state"] == "채움"      # 크기 까닭도 무시하지 않고 통과
    if clean and sp["ok"] and sp["mode"] == "일부" and boxes:
        bad = _fixed_left(p, it, i, boxes, mixed)
        if not bad:
            note = f"문짝({door}) 밖의 칸이 모두 고정 표시(F)뿐이라 문짝을 뺀 나머지는 {fixed}"
            if not named:
                note += f" — 사양 글은 '문짝은 {door}, 자리를 안 적은 {fixed} 는 문짝이 아닌 칸' 으로 풀어 읽음(해석)"
            return dict(_give(old, fixed, "잔량", text, note), **more)
    elif clean and not sp["ok"] and sp["why"] == T.NO_LEAF:      # 자동문·미닫이처럼 열림선 없이도 문인 그림은 '문이 없음' 이 아니다
        bad = _fixed_left(p, it, i, [], mixed)
        if not bad and named:                      # 닫힌 칸마다 F 가 있고 열림 표시가 하나도 없음: 문이 없는 그림
            return dict(_give(old, fixed, "이름", text, f"그림에 문짝이 없고 모든 칸이 고정 표시(F)라 고정창 유리 {fixed}"), **dict(more, has=False))
    else:
        bad = say
    if mixed:
        return None
    if not named:
        return _give(old, None, "표시", text, f"사양 글에 문짝 유리({door})와 다른 유리({fixed})가 따로 적혔으나 남은 칸을 확인하지 못해 '{old}' 그대로 둠 — {bad or '문짝을 그림에서 못 가름'}")
    r, g, say = confirm(p, it, SIZE | LOOSE)
    if r is None:
        return _give(old, None, "표시", text, f"사양 글에 문 유리({door})와 고정창 유리({fixed})가 따로 적혔으나 확인하지 못해 '{old}' 그대로 둠 — {say}")
    fs, _ = R.frames(p, R._Cell(p, i, p.block[i][2]), it.width, it.height, p.block[i][3])
    fr = min(fs or (), key=R._Frame.score, default=None)
    if not sp["ok"] and sp["why"] == T.NO_LEAF and fr is not None and not fr.diffs():
        more["has"] = R._doors(p, fr) != (0, 0) and None      # 창틀을 제대로 찾았고 문짝 열림선이 하나도 없으면 False
    vent = fr is not None and R._vents(p, fr)
    note = f"고정창은 {fixed}" + (", 여는 창의 유리는 확인하지 못함" if vent else "")
    bad = "; ".join(dict.fromkeys(v for v in (say, bad) if v))
    return dict(_give(old, mix_name(more, more["has"] is False), "혼합", text, note + (f" — {bad}" if bad else "")), **more)


def no_spec(it, rules):
    """유리 이름이 없는 문 부호의 장부 글('유리문_유리' 시트). 자기 칸에 유리 글이 있는데 이름을 못 정한 것은 '없음' 이 아니다."""
    if on(rules):
        from .metal.jaryo3 import _txt
        from .tempered_glass import GLASS_WORD_RE, _column_text
        if GLASS_WORD_RE.search(_txt(it) + " " + _column_text(it)):
            return "(유리 사양을 읽지 못함, 코킹만)"
    return "(유리 사양 글 없음, 코킹만)"


def settle(items, summ, dd, res, raw):
    """문짝 유리를 뺀 뒤에 남은 유리를 새 이름의 줄로 옮긴다(잔량·혼합 부호). tempered_glass._apply 의 끝에서, 합계의 사본에 대고 부른다.
    부호마다 처음 면적(raw, 반올림 전) − 실제로 뺀 문짝 = 옮기는 면적. 유리 줄의 합은 바뀌지 않는다. 뺀 기록(문짝 사양·처음 줄·뺀 양)은 그대로 둔다.
    한 부호를 옮기는 계산과 확인을 다 끝낸 뒤에 적는다(중간에 멈춰 반만 옮긴 합계가 남지 않게). 부호마다 한 번만 본다. 옮긴 것과 옮기지 못한 까닭은 res['renamed'] 에 남긴다(알림이 실제 결과를 적게)."""
    led, out = {}, []
    for e in res.get("ledger") or ():
        led.setdefault(e["부호"], []).append(e)
    for it in _once(items):
        q, d = getattr(it, "glass_rename", None), dd.get(it.code)
        if not q or q["mode"] not in ("잔량", "혼합") or d is None or not d.get("유리"):
            continue
        try:
            why = _settle_one(it, q, d, led.get(it.code, []), summ, res, raw, out)
        except Exception as ex:
            why = f"옮기는 중 오류({type(ex).__name__}: {str(ex)[:80]})"
        if why:
            out.append({"부호": it.code, "old": q["old"], "new": None, "area": None, "why": why})
    res["renamed"] = out


def _once(items):
    """같은 부호가 목록에 두 번 있으면 한 번만(부호별 칸·차감 기록이 따르는 뒤의 것)."""
    return list({it.code: it for it in items}.values())


def _settle_one(it, q, d, es, summ, res, raw, out):
    """부호 하나를 옮긴다 → 못 옮긴 까닭 또는 ''. 까닭을 내거나 오류가 나면 아무것도 적지 않은 것이다."""
    code, old = it.code, q["old"]
    key, head = f"유리 {old} (m2)", re.match(re.escape(old) + r" ([\d.]+)m2(?= \[|$)", d["유리"])
    a0, cut = float(raw(code, d)), sum(e["면적"] or 0 for e in es)
    if head is None:
        return "이 부호의 유리가 이미 다른 줄로 옮겨져 있음"
    if q["mode"] == "잔량":
        want = q["leaf"] / 1e6 * (d.get("수량") or 0) * D.glass_layers(it)
        if len(es) != 1 or not cut or abs(cut - want) > 1e-6 or es[0]["문짝"] != q["leaves"]:
            return "문짝 유리를 확인한 대로 빼지 않아 남은 유리를 옮기지 않음"
        new = q["new"]
    else:
        new = mix_name(q, bool(cut) or q["has"] is False)
    if new == old:
        return SAME
    rest = a0 - cut
    if rest <= 1e-9:
        return "문짝을 뺀 뒤 남은 유리가 없음"
    cell = float(head.group(1))
    if min(abs(cell - rest), abs(cell - (round(a0, 2) - cut))) > 0.006:      # 반올림 차이를 넘으면 뺀 기록이나 처음 면적이 이 부호의 유리 칸과 맞지 않는다(칸의 값은 둘째 자리로 적은 처음 면적에서 문짝을 뺀 것)
        return f"부호별 칸의 유리 {cell:,.2f}㎡ 와 계산한 남은 유리 {rest:,.2f}㎡ 가 다름"
    if summ.get(key, 0.0) < rest - 1e-6:
        return f"'{old}' 줄에 남은 양이 이 부호의 남은 유리보다 적음"
    new_key, left = f"유리 {new} (m2)", summ.get(key, 0.0) - rest
    total, gone = summ.get(new_key, 0.0) + rest, left < 1e-6
    text = f"{new} {head.group(1) if abs(cell - rest) < 0.006 else format(rest, '.2f')}m2" + d["유리"][head.end():]      # 같은 면적의 끝자리 반올림을 바꾸지 않는다
    move = lambda w: tuple(new_key if n == 1 and v == key else v for n, v in enumerate(w)) if w[0] == code else w
    lists = {k: [move(w) for w in res[k]] for k in ("mixed", "door_mixed", "cand", "other") if res.get(k)}
    lists["deleted"] = [k for k in res["deleted"] if k != new_key] + [key] * gone      # 없앴던 줄로 옮겨 가면 그 줄은 다시 있다
    marks = [(e, {"남은줄": new, "남은면적": rest} if e["면적"] else {"유리": new_key} if e["유리"] == key else {}) for e in es]
    # 여기부터는 적기만 한다(값은 위에서 모두 정했다)
    summ[new_key] = total
    if gone:
        summ.pop(key, None)
    else:
        summ[key] = left
    d["유리"] = text
    res.update(lists)
    for e, v in marks:
        e.update(v)
    out.append({"부호": code, "old": old, "new": new, "area": rest, "why": ""})
    return ""


# ---------------------------------------------------------------------------------------------------------------- 영문 낱말의 LE
def _word_le(pg, it, old, base):
    """영문 낱말(PROJECT TITLE·SCALE)의 LE 를 로이로 읽은 부호. base: 그것을 뺀 이름(없으면 None).
    앞 글이나 자기 칸 둘레의 글에 로이로 볼 수 있는 표기(_LOWE)가 하나라도 있으면 로이를 빼지 않는다."""
    src, f, say, got, text = _src(it), None, "", None, ""
    if pg is not None:
        r, f, say = confirm(pg, it)
        text = _said(f)
        got = _tidy(r["label"], text) if r is not None and _single(r["label"]) else None
        f = R.read(pg, it).get("found") if _place(pg, it)[0] is not None else None
    ts = _found_texts(f)
    if got and "로이" in got:                      # 자기 칸에도 로이가 있다: 로이를 빼는 것이 아니라 두께·겹을 채우는 것
        return _give(old, got, "이름", text, say)
    if _LOWE.search(src):                          # 앞 이름을 읽은 글에 로이가 적혀 있다: 자기 칸의 글과 어긋나지 않으면 바꿀 것도 물을 것도 없다
        return _keep_lowe(old, got, text) if got else None
    if any(_LOWE.search(t) for t in [text, *ts]):
        return _give(old, None, "표시", " / ".join(dict.fromkeys(ts))[:160], f"둘레에 로이가 적힌 유리 글이 있으나 이 부호의 것인지 확인하지 못해 '{old}' 그대로 둠" + (f" — {_quote(say)}" if say and say != NONE else ""))
    if got:
        return _give(old, got, "이름", text, "; ".join(v for v in (LE_WORD, say) if v))
    if _th(base) and base in _no_lowe(old) and any(_th(D.glass_label(t, True)) == _th(base) for t in ts):
        return _give(old, base, "이름", " / ".join(dict.fromkeys(ts))[:160], LE_WORD)
    if base is None and f is not None and not ts and getattr(it, "layout", "") in ("doorlist", "table") and not D.GW_RE.search(src) and not D._glass_marks(it):
        return _give(old, None, "이름", re.sub(r"\s+", " ", src).strip()[:160], LE_WORD + "이고 이 부호의 줄에는 유리 글이 없음 — 유리 면적에서 뺌")
    return _give(old, None, "표시", " / ".join(dict.fromkeys(ts))[:160], LE_WORD + "일 수 있음. 자기 칸의 유리 글로 이름을 확인하지 못해 그대로 둠" + (f" — {'둘레의 유리 글이 이 부호의 것인지 확인하지 못함' if say == NONE else say}" if ts and say else ""))


def _keep_lowe(old, new, text):
    return _give(old, None, "표시", text, f"자기 칸의 글({new})과 지금 이름({old})이 다르나 로이로 볼 수 있는 표기가 있어 그대로 둠", "자기 칸의 글에 로이로 볼 수 있는 표기가 있음")


def _no_lowe(old):
    """앞 이름에서 '로이' 만(또는 '로이' 와 '강화반강화' 의 '강화' 만) 뺀 이름."""
    s = re.sub(r"T $", "T 유리", old.replace("로이", "", 1))
    return s, _HALF.sub("", s, count=1)


def attach(items, rules):
    """이름이 있는 부호에 it.glass_rename 을 붙인다. glass_row.attach 의 끝에서 부른다."""
    clear(items)
    if not on(rules):
        return
    skip = set((rules.get("유리") or {}).get("제외종류") or ())
    by, pages, more, mix, fixw = {}, {}, words_on(rules), mixed_on(rules), misread_on(rules)
    for it in items:
        sh = getattr(it, "region_sheet", None)
        if sh is not None:
            by.setdefault(id(sh), []).append(it)

    def page(it):
        sh = getattr(it, "region_sheet", None)
        if sh is None or getattr(it, "tag_box", None) is None:
            return None
        if id(sh) not in pages:
            if getattr(sh, "hatches", None) is None:
                from .dxf_source import sheet_hatches
                sheet_hatches(sh)
            pages[id(sh)] = R.Page(sh, by[id(sh)])
        return pages[id(sh)] if pages[id(sh)].h else None
    for it in items:
        ev = getattr(it, "glass_review", None)
        if it.type in skip or getattr(ev, "extent", None) is not None or getattr(it, "glass_row", None) is not None:
            continue                               # 유리 범위 검산을 거친 부호와 v64 가 유리 행을 다시 읽은 부호는 그 결과를 따른다
        spec = D.spec_of(it)
        old = D._glass_name(it, spec)
        if old is None or ev is None and D.not_glass(it, spec)[0] == "뺌":
            continue
        try:
            q = _one(page, it, spec, old, more, mix, fixw)
        except Exception as ex:                    # 새 판단이 오류를 내면 그 부호만 앞 이름
            q = _give(old, None, "표시", "", f"유리 이름 확인 실패({type(ex).__name__}: {str(ex)[:80]}) — 앞 이름 그대로")
        if q and q["new"] != old:                  # 새 이름이 앞 이름과 같으면 바로잡은 것이 아니다: 아무것도 붙이지 않는다
            it.glass_rename = q


_HALF = re.compile(r"(?<!반)강화(?=.*반강화)")
_AFTER_BAN = re.compile(r"(?<=[가-힣])반\s+강화")      # '분전반 강화유리'·'선반 강화유리': 반강화가 아니라 낱말 뒤의 강화일 수 있다


def _one(page, it, spec, old, more=False, mix=False, fixw=False):
    q = _one_(page, it, spec, old, more, mix, fixw)
    if q:
        q.pop("남음", None)
    return q


_KEPT = "그대로 둠"


def _one_(page, it, spec, old, more=False, mix=False, fixw=False):
    """more: v66 끝의 문 부호 종류와 낱말 표(_again·_table)도 본다. 앞의 판단이 이름을 정하지 못한 부호에만 쓴다."""
    pg, src = page(it), _src(it)
    if fixw:                                       # v67 오독바로잡기
        q = _misread(it, old, src)
        if q:
            return q
        src = not_tempered(src)                    # '강화X'·'비강화' 는 강화가 아니다: 아래의 '강화반강화' 바로잡기가 반강화만 남긴다
    base = D.glass_label(src, True)
    if "로이" in old and "로이" not in (base or ""):
        return _word_le(pg, it, old, base)
    if pg is not None and _single(old):
        q = _two(pg, it, old)
        if q:
            return q
    if pg is not None and mix and old.startswith("두께혼합"):      # v67: 두께혼합 줄에 든 부호도 같은 확인을 통과하면 고정창 유리 줄로
        q = _two(pg, it, old, True)
        if q:
            q["why"] += " (v67: 앞 이름 '두께혼합' 에서 옮김)"
            return q
    half = None
    if base and base == _HALF.sub("", old, count=1) != old and not _AFTER_BAN.search(src):      # '강화반강화': 도면에는 반강화뿐. 앞 이름에서 '강화' 하나만 빠지는 때만
        k = re.search(r"반\s?강화|배강도|H/S", src, re.I)
        half = _give(old, base, "이름", re.sub(r"\s+", " ", src[max(0, k.start() - 40):k.end() + 20]).strip() if k else "", "도면 글은 반강화뿐(강화는 따로 없음)")
    win, q = pg is not None and R.is_window(it, spec) and not old.startswith("두께혼합"), None
    if win:
        q, same = _window(pg, it, old)
        if q and half and same and q["new"] in (None, half["new"]):      # 두께가 같은 이름을 더 낫게 고치지 못했으면 '강화반강화' 만 바로잡는다(앞과 같게)
            q = None
    if not more or q and q["mode"] != "표시":
        return q or half
    new = None if half else _named(pg, it, old, src) if win else _again(pg, it, old) if pg is not None else None
    if new and new["mode"] == "이름":
        return new
    q = q or new
    left = "" if not q else q.get("남음") or ("" if _KEPT in q["why"] else q["why"])      # 이름을 바꾸는 글에 '그대로 둠' 을 옮겨 적지 않는다: 남은 까닭만
    t = _table(pg, it, old, src, left)
    if half and (not t or t["new"] in (None, half["new"])):      # 표로 읽어도 '강화반강화' 를 바로잡은 것과 같으면 앞과 같은 글로 둔다
        return half
    return t or q


# ---------------------------------------------------------------------------------------------------------------- v67: 글을 잘못 읽은 이름
# rules.json 자료추정.유리행.오독바로잡기 (끄면 v66 과 같다). 앞 이름을 읽은 글(src)만 다시 읽는다. 면적은 앞 이름으로 내던 그대로이고 줄 이름만 바뀐다(유리 글이 아예 없는 것은 면적을 뺀다).
#  (가) '강화X'·'강화 X'·'비강화' 는 강화가 아니다. X 는 낱말 끝의 것만('강화 X-1' 같은 부호는 아니다)
#  (나) '27m/m 3중유리[5+6+5+6+5]': m/m 는 mm, '3중' 은 삼중. 앞 이름은 '3중' 의 3 을 두께로 읽었다
#  (다) 'THK45 지정무늬목': 두께 숫자 바로 뒤가 나무·판재 이름이고 유리 글·유리 표시가 하나도 없으면 유리가 아니다
# 강화가 아니라는 말(검토자 검수 뒤 다시 씀). 뚜렷한 꼴만 잡고, 곱하기·열 이름·부호일 수 있는 X 는 잡지 않는다(앞 버전대로 강화로 남는다)
#  1) '비강화'·'미강화': 앞이 낱말의 끝이 아닐 때만('로비 강화유리'·'설비 강화유리' 는 아니다)
#  2) '강화없음'·'강화 제외'·'강화 아님'·'강화 안함'
#  3) 강화[유리][처리] 에 바로 붙은 X('강화X'·'강화유리X'·'강화처리X'·'강화:X'·'강화(X)'·'강화-X'): 뒤가 영문·숫자나 '-숫자'·'(숫자' 가 아닐 때('강화X-1' 은 부호)
#  4) 강화[유리] 와 띄어 쓴 X 나 곱하기 표(×): 그 뒤가 글의 끝·줄 끝·닫는 괄호일 때만('강화 X-1'·'강화유리 X (W1200)'·'강화유리 × (2EA)'·'강화유리 X, Y열' 은 아니다)
# '반강화' 의 강화는 건드리지 않는다. 지우는 것은 '강화' 와 아니라는 표시뿐이고 '유리' 낱말은 남긴다.
_NT_HEAD = r"(?<!반)(?<!반\s)강화(\s?유리)?(?:\s?처리)?"
_NO_TEMP = re.compile(
    r"(?<![가-힣A-Za-z0-9])[비미]\s?강화"
    r"|(?<!반)(?<!반\s)강화\s?(?:없음|제외|아님|안\s?함)"
    r"|" + _NT_HEAD + r"\s?\(\s?[XxＸ]\s?\)"
    r"|" + _NT_HEAD + r"(?:\s?[:\-]\s?)?[XxＸ](?![A-Za-z0-9]|\s?[-–]\s?[A-Za-z0-9]|\s?\(\s?[A-Za-z]?\d)"
    r"|" + _NT_HEAD + r"(?:[^\S\r\n]{1,3}[XxＸ×]|×)(?=[^\S\r\n]*(?:$|\n|\)))")
_MM_SLASH = re.compile(r"(?<![\d.A-Za-z])(\d{1,2}(?:\.\d)?)\s?[mM]\s?/\s?[mM](?![A-Za-z/])")
_PLY3 = re.compile(r"(?<![\d.A-Za-z+])3\s?중\s?(?=유리|복층|로이|단열|강화|접합|투명|칼라)")
_PLY_PHRASE = re.compile(r"(?<![\d.A-Za-z])\d{1,2}(?:\.\d)?\s?[mM]\s?/\s?[mM]\s?3\s?중\s?(?:[가-힣]{0,6})?유리(?:\s?\[\s?(\d{1,2}(?:\s?\+\s?\d{1,2}){2,6})\s?\])?")
_WOOD = r"(?:지정\s?)?(?:무늬목|합판|MDF|라왕|집성목|원목|목재)"
_WOOD_TH = re.compile(r"(?:THK\s?\.?\s?|T\s?[=.]?\s?)?(\d{1,2}(?:\.\d)?)\s?(?:T|MM|㎜)?\s?" + _WOOD, re.I)
MISREAD = "앞 이름은 글을 잘못 읽은 것"
# (다) 유리 낱말이 들어 있지만 유리를 말하지 않는다고 '아는' 꼴. 이것만 지우고 보고, 모르는 꼴은 유리일 수 있다고 보아 면적을 빼지 않는다
_NOT_GLASS_SAY = re.compile(
    r"(?<![A-Za-z])REPAIR|(?<![A-Za-z])PAIR[^\S\r\n]{0,3}(?:DOOR|도어|문(?!짝))"                                  # 양개문
    r"|(?<![A-Za-z])T[^\S\r\n]?/[^\S\r\n]?G[^\S\r\n]{0,3}(?:합판|목재|원목|루버|(?:PLY)?WOOD|BOARD)"                              # 쪽매(Tongue & Groove)
    r"|(?<![A-Za-z])(?:SUS|STS|SST|스[텐테]인(?:리?스)?)[^\S\r\n]{0,3}(?:판[^\S\r\n]?)?에칭|에칭[^\S\r\n]{0,3}(?:SUS|STS|SST|스[텐테]인)"   # 금속 에칭
    r"|LAMINATED[^\S\r\n]{0,3}(?:WOOD|DOOR|VENEER|TIMBER|LUMBER)"                                                  # 집성목·합판문
    r"|접합[^\S\r\n]?부(?!분)|복층[^\S\r\n]?세대|강화[^\S\r\n]?(?:합판|마루|목재|플라스틱|석고)", re.I)
# (다) 칸에 이 말이 하나라도 있으면 유리 글이 있다고 본다(R.GW 와 함께). 짧은 약자는 영문 낱말의 일부('FLUSH/S'·'SHEET/G')가 아닐 때만
_GLASS_SAY = re.compile(
    r"유\s*리|글\s?라\s?스|G\s{0,3}L\s{0,3}A\s{0,3}S\s{0,3}S|GLAZING|강화|배강도|로이|LOW\s?-?\s?E|복층|접합|망입|에칭|PAIR|TEMPERED|LAMINATED"
    r"|(?:(?<![A-Za-z])|(?<=\d[Tt])|(?<=\d[Mm][Mm]))(?:H[^\S\r\n]?[/.][^\S\r\n]?S|T[^\S\r\n]?[/.][^\S\r\n]?G|[PW][^\S\r\n]?[/.][^\S\r\n]?G|WIRED)(?![A-Za-z])", re.I)


def _says_glass(text):
    """글에 유리를 말하는 것으로 볼 수 있는 말이 있는가(유리 아닌 뜻으로 아는 꼴은 빼고 본다)."""
    t = _NOT_GLASS_SAY.sub(" ", text or "")
    return bool(_GLASS_SAY.search(t) or R.GW.search(t))


def _column_lines(it):
    """tempered_glass._column_text 와 같은 글을 줄바꿈으로 잇는다(유리 아닌 뜻의 꼴이 옆 글까지 넘어가 진짜 유리 글을 지우지 않게)."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg:
        return ""
    l, t, r, b = rg
    return "\n".join(x.text for x in getattr(sh, "texts", ()) if x.text and l <= x.cx <= r and t <= x.cy <= b + 0.6 * (b - t))


def misread_on(rules):
    return bool(on(rules) and R.conf(rules).get("오독바로잡기"))


def not_tempered(src):
    """'강화X'·'비강화' 를 뺀 글(강화가 아니라는 말이라 종류로 읽지 않는다)."""
    s, n = _NO_TEMP.subn(lambda m: " 유리 " if any(g for g in m.groups()) else " ", src or "")
    return re.sub(r"\(\s*\)", " ", s) if n else s      # 뺀 뒤에 남은 빈 괄호만 지운다(아무것도 안 뺐으면 글 그대로)


def _misread(it, old, src):
    """(나)·(다) → 판단 또는 None. 앞 이름이 바로 이 글(src)에서 나온 것일 때만 본다."""
    if not src or D.glass_label(src, True) != old:
        return None
    flat = lambda v: re.sub(r"\s+", " ", v).strip()
    ms = list(_PLY_PHRASE.finditer(src))
    if len(ms) == 1:
        m = ms[0]
        phrase, rest = m.group(0), src[:m.start()] + " " + src[m.end():]
        fix = _PLY3.sub("삼중", _MM_SLASH.sub(lambda q: q.group(1) + "MM ", phrase))
        new = D.glass_label(fix, True)
        th = _MM_SLASH.search(phrase).group(1)
        nums = [int(v) for v in re.findall(r"\d+", m.group(1))] if m.group(1) else None
        if (_single(new) and new != old and _th(new) == float(th) and "삼중" in new and not D.GW_RE.search(rest) and (nums is None or sum(nums) == float(th))
                and R.name_of([phrase])["label"] == new and not W.check(fix, new, 1)):      # m/m 를 MM 로 바꾼 글이 아는 말로 끝까지 읽힌다
            return _give(old, new, "이름", flat(phrase), f"{MISREAD}('3중' 의 3 을 두께로 읽음). 같은 글을 다시 읽음: {th}m/m 는 {th}mm, 3중은 삼중"
                         + (f", 구성 {'+'.join(map(str, nums))} 의 합 {sum(nums)}" if nums else "") + " — 두께만 바로잡고 면적은 앞과 같음(크기와 유리 범위는 새로 확인하지 않음)")
        return None
    if re.fullmatch(r"[\d.]+T 유리", old) and not D.GW_RE.search(_NOT_GLASS_SAY.sub(" ", src)) and not D._glass_marks(it):
        ws = list(_WOOD_TH.finditer(src))
        rest = _WOOD_TH.sub(" ", _NOT_GLASS_SAY.sub(" ", src))      # 유리 아닌 뜻의 꼴을 먼저 지운다(나무 두께를 먼저 지우면 떨어져 있던 낱말이 붙는다)
        if ws and any(float(w.group(1)) == _th(old) for w in ws) and D.glass_label(rest, True) is None and not _says_glass(rest):
            if not _says_glass(_column_lines(it)):
                wood = next(w for w in ws if float(w.group(1)) == _th(old))      # 앞 이름의 두께와 같은 것을 적는다(여럿이면 처음 것이 아니라 맞는 것)
                # 판정은 _facts 가 '빈칸(유리 글 없음, 면적 뺌)' 으로 적는다(이름 판정에 새 이름이 None 이면 빈칸 — v66 의 영문 낱말 LE 와 같은 약속)
                return _give(old, None, "이름", flat(src), f"{MISREAD}(두께 {_th(old):g} 은 '{flat(wood.group(0))}' 의 나무·판재 두께)이고 이 부호의 글과 그림에 유리 글·유리 표시가 없음 — 유리 면적에서 뺌")
    return None


# ---------------------------------------------------------------------------------------------------------------- 알림 글
STATES = {"이름": "이름 바로잡음", "빈칸": "유리 글 없음(면적 뺌)", "혼합": "이름 두께혼합으로", "표시": "이름 확인"}      # '유리_확인자리' 판정 낱말
_CELL = re.compile(r"(.+?) ([\d.]+)m2(?= \[|$)")


def _facts(items, derived, meta):
    """실제 결과(부호별 유리 칸, 옮긴 기록)를 보고 부호마다 {it, d, state, old, new, area, text, why}. 유리 칸이 원래 비어 있어 바뀐 것이 없는 부호는 뺀다."""
    by = {d.get("부호"): d for d in (derived or ((), ()))[1]}
    moved = {r["부호"]: r for r in ((meta or {}).get("_tempered_glass") or {}).get("renamed") or ()}
    out = []
    for it in _once(items):
        q, d = getattr(it, "glass_rename", None), by.get(it.code)
        if not q or d is None or (moved.get(it.code) or {}).get("why") == SAME:
            continue
        cell = _CELL.match(str(d.get("유리") or ""))
        area, new, state, why = float(cell.group(2)) if cell else None, q["new"], q["mode"], q["why"]
        if state == "이름" and new is None:
            if cell or not it.width or not it.height or not d.get("수량"):
                continue
            state, area = "빈칸", it.width * it.height / 1e6 * d["수량"] * D.glass_layers(it)
        elif not cell:
            continue
        elif state in ("잔량", "혼합"):
            r = moved.get(it.code) or {}
            new, area = r.get("new"), r.get("area") if r.get("new") else area
            state = "표시" if not new else "이름" if state == "잔량" else state
            if not new:
                why = f"고정창은 {q['fixed']} 로 적혀 있으나 '{q['old']}' 그대로 둠 — " + (r.get("why") or "문짝 유리를 빼는 계산을 하지 않아(꺼짐이나 오류) 옮기지 않음")
        out.append({"it": it, "d": d, "state": state, "old": q["old"], "new": new, "area": area, "show": float(cell.group(2)) if cell else area, "text": q["text"], "why": why})      # show: 부호별 시트에 적힌 값(area 는 반올림 전)
    return out


def notices_out(items, derived, meta):
    """확인사항 앞줄·뒷줄, '유리_확인자리' 시트 줄(notices 의 유리 행 줄과 같은 16칸), 파생물량 시트의 ※ 줄. 글만 만든다."""
    fs = _facts(items, derived, meta)
    first, last, sheet, notes = [], [], [], []
    one = lambda f: f"{f['it'].code} {f['show']:,.2f}㎡"
    many = lambda v: f"{len(v)}개 {sum(f['area'] for f in v):,.2f}㎡"
    by = {k: [f for f in fs if f["state"] == k] for k in STATES}
    if by["혼합"]:
        first.append(f"문과 고정창의 유리 두께가 다른데 칸별로 나누지 못한 부호 {many(by['혼합'])}(앞에는 한 두께로 냄, 유리 합계는 그대로) — "
                     + " / ".join(f"{one(f)}: {f['why']}" for f in by["혼합"]) + " → 두께별 면적을 일람표에서 확인(유리_확인자리)")
    for part, head in (([f for f in by["빈칸"] if not f["why"].startswith(MISREAD)], "유리 글이 없는데 표제란의 영문 낱말(TITLE·SCALE 등)을 로이로 읽었던 부호"),
                       ([f for f in by["빈칸"] if f["why"].startswith(MISREAD)], "유리 글이 없는데 나무·판재의 두께를 유리 두께로 읽었던 부호")):      # v67: 까닭이 다른 것은 따로 적는다
        if not part:
            continue
        ck = [f for f in part if f["d"].get("유리주위코킹")]
        first.append(f"{head} {many(part)} 를 유리 면적에서 뺌: " + ", ".join(map(one, part))
                     + (f". 유리주위코킹은 앞과 같이 들어 있음({', '.join(f['it'].code for f in ck)}) — 유리가 있는 문인지 확인" if ck else "") + " → 유리_확인자리")
    grp, again = {}, [f for f in by["이름"] if f["why"].startswith(AGAIN)]      # 같은 글을 다시 읽은 부호는 자기 칸 확인을 통과한 것이 아니라 따로 적는다
    sure = [f for f in by["이름"] if not f["why"].startswith(AGAIN)]
    for f in sure:
        grp.setdefault((f["old"], f["new"]), []).append(f)
    if grp:
        last.append(f"유리 이름을 일람표 자기 칸의 글로 바로잡은 부호 {many(sure)}(면적은 그대로, 줄만 옮김): "
                    + " / ".join(f"'{a}' → '{b}' {', '.join(map(one, v))} (도면 글: {v[0]['text'][:70]})" for (a, b), v in grp.items()) + " → 유리_확인자리")
    if again:
        last.append(f"앞 이름을 읽은 글을 다시 읽어 유리 종류만 바로잡은 부호 {many(again)}(두께·면적은 앞과 같고 줄만 옮김. 자기 칸 확인을 통과한 것은 아니며 남은 확인은 부호마다 적음): "
                    + " / ".join(f"'{f['old']}' → '{f['new']}' {one(f)} (도면 글: {f['text'][:70]}. 남은 확인: {f['why'].split('남은 확인: ')[-1]})" for f in again) + " → 유리_확인자리")
    size = [f for f in sure if re.search("치수|" + LYING, f["why"])]
    if size:
        last.append("유리 이름은 바로잡았으나 창 크기를 확인할 부호: " + " / ".join(f"{one(f)}({f['why']})" for f in size))
    read = [f for f in by["이름"] if "(해석)" in f["why"]]
    if read:
        last.append(f"사양 글에 문짝 유리만 자리가 적혀 있어, 자리를 안 적은 유리를 문짝 밖 고정창 칸의 것으로 풀어 읽은 부호(해석) {many(read)}: "
                    + ", ".join(f"{f['it'].code}({f['new']})" for f in read) + " → 일람표와 대조")
    if by["표시"]:
        last.append(f"유리 이름이 일람표 글과 다를 수 있으나 확인하지 못해 그대로 둔 부호 {many(by['표시'])}: " + " / ".join(f"{one(f)}: {f['why']}" for f in by["표시"]) + " → 유리_확인자리")
    for f in fs:
        it, d, c = f["it"], f["d"], f["d"].get("유리주위코킹")
        at = getattr(it, "tag_box", None)
        why = "; ".join(v for v in (f["why"], f"'{f['old']}' {'줄에서 뺌' if f['state'] == '빈칸' else '그대로' if f['state'] == '표시' else '→ ' + repr(f['new'])} {f['show']:,.2f}㎡",
                                    "유리주위코킹은 앞과 같음(유리가 있는 문인지 확인)" if f["state"] == "빈칸" and c else "") if v)
        sheet.append([it.code, it.sheet, d.get("수량"), STATES[f["state"]], it.name, f["text"] or None, None, d.get("유리"), why, f"{(at[0] + at[2]) / 2:.0f}, {(at[1] + at[3]) / 2:.0f}" if at else None,
                      f["new"], f["old"], None, f"{c:,.2f}m" if c else None, None, None])
    line = {}
    for f in by["이름"] + by["혼합"]:
        line.setdefault(f["new"], []).append(f)
    for k, v in line.items():
        what = "두께별로 면적을 나누지 못한 부호" if v[0]["state"] == "혼합" else "유리 이름을 일람표 글로 바로잡은 부호"
        notes.append(f"※ [유리 {k} (m2)] {what} {many(v)} 가 들어 있음(유리_확인자리) — " + ", ".join(f"{one(f)}(앞 이름 {f['old']})" for f in v))
    return {"first": first, "last": last, "sheet": sheet, "notes": notes + _moved_notes(fs, derived, meta)}


def _moved_notes(fs, derived, meta):
    """문짝 유리를 뺀 앞 줄(과 같은 두께의 줄)이 남아 있을 때, 남은 유리가 간 줄을 그 줄의 ※ 글로. 앞 줄이 없어진 때의 안내는 견적서 초안이 만든다(estimate_out._left_glass)."""
    ok, to = {f["it"].code: f["show"] for f in fs if f["state"] != "표시"}, {}
    for e in ((meta or {}).get("_tempered_glass") or {}).get("ledger") or ():
        g = _TH.search(str(e.get("유리") or ""))
        if e["부호"] in ok and e.get("면적") and e.get("남은줄") and g and e["유리"] != f"유리 {e['남은줄']} (m2)" and any(k.startswith(f"유리 {g.group(1)}T ") for k in derived[0]):
            to.setdefault(e["유리"], {}).setdefault(e["남은줄"], {})[e["부호"]] = e["남은면적"]      # 뺀 기록이 둘인 부호도 남은 유리는 한 번만
    return [f"※ [{key}] 문짝 유리를 뺀 부호의 남은 유리 " + ", ".join(f"{sum(v.values()):,.2f}㎡ 는 '유리 {new}' 줄" for new, v in by.items())
            + "에 이미 들어 있음(다시 넣지 말 것) — " + ", ".join(f"{c} {ok[c]:,.2f}㎡({new})" for new, v in by.items() for c in v) for key, by in to.items()]
