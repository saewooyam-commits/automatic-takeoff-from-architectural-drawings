"""v65 "나" (2026-12-25): 문일람표의 문 번호와 창호일람표의 부호로 두 번 센 문을 창호 수량에서 한 번으로 만든다.

같은 문인지는 door_numbers.analyze 가 도면으로 정한다(이 파일은 판정을 새로 만들거나 올리지 않는다). 여기서는 `같은 문 확정` 줄만 골라 비운다.
- 비우는 것: 그 문 번호 줄의 수량·총면적·창호주위코킹·창호주위충전·유리. 줄은 지우지 않는다(철물·강화도어·재료분리대가 줄이 있는지를 본다).
- 비우기 직전에 줄마다 다시 확인한다(CHECKS): 장·자리·번호·크기·동·층·개소·평면도 번호 수, 참조 부호의 수량 근거가 평면도인지, 단순한 줄인지, 유리를 판단할 수 있는지.
  하나라도 모자라면 그 줄은 통째로 그대로 두고 까닭을 적는다. 여러 층·개소 줄은 모두 맞을 때만 비운다.
- 계산은 사본에서 끝내고 검산과 시트 만들기까지 해 본 뒤 한꺼번에 옮긴다(MOVES). 어느 단계에서 오류가 나도 모든 값을 앞 버전으로 되돌리고 알림 한 줄만 남긴다.
- 스위치: rules.json 맨 바깥 "문번호대조": {"사용": true}. 없거나 꺼졌거나 잘못된 값이면 아무것도 하지 않는다(판독도 부르지 않는다).

run.py 에서 부르는 차례: read(도면을 읽은 직후. 나중에 부르면 메모에 붙은 '제외' 같은 낱말 때문에 판정이 바뀐다) → 앞 버전 계산 그대로 → apply(유리·문짝 계산이 모두 끝난 뒤).
report·review·estimate_out 은 여기서 만든 meta['_dup_doors'] 와 '문번호_대조' 시트만 읽는다."""
import re
from collections import Counter, defaultdict
from types import SimpleNamespace

RULE = "문번호대조"
SHEET = "문번호_대조"
META = "_dup_doors"
CUT, KEEP = "비움", "수량 그대로"
MARK = "중복 제외"
HEAD = ["층", "문 번호", "부호", "실명", "크기", "참조 부호", "판정", "처리", "뺀 수량", "뺀 면적(㎡)", "뺀 창호주위코킹(m)", "뺀 유리",
        "이은 근거", "거리(mm)", "메모", "까닭·잰 값"]
WIDTH = [16, 10, 10, 20, 13, 12, 20, 13, 9, 11, 13, 18, 22, 12, 46, 110]
CAULK = ("창호주위코킹", "창호주위충전")
GLASS_CELL = re.compile(r"(.+?) ([\d.]+)m2(?: \[|$)")
# 참조 부호의 수량이 평면도에서 센 값이라는 근거 글(pipeline_dxf.final_quantities). 이 꼴로 끝까지 읽힐 때만 통과시킨다('일람표 우선', 여러 층 연속창, 세대 추정, 입면도 후보는 아니다)
PLAN_BASIS = re.compile(r"평면도 집계(?: = 입면도 \d+개 \(.*\)| \(일람표 .*\)| \(입면도 후보 \d+곳\))?|평면도·입면도 모두 \d+개 \(.*\)|일람표=평면도", re.S)
TOL = 0.005


def on(rules):
    g = rules.get(RULE) if isinstance(rules, dict) else None
    return isinstance(g, dict) and g.get("사용") is True


def _ro(w):
    """조사 '로/으로': 'SSD-2 로', 'AW-3 으로'."""
    c = w[-1:]
    batchim = (ord(c) - 0xAC00) % 28 if "가" <= c <= "힣" else 0
    return f"{w} {'으로' if c in '036MN' and c or batchim not in (0, 8) else '로'}"


# ------------------------------------------------------------------------------------------------ 층·동
LONG = 200        # 층 글·위치 글이 이보다 길면 읽지 않는다(그 줄은 그대로 둔다)
_ONE = r"(지하|지상|B)?\s*(\d{1,2})\s*(층|F)?"
_FLOOR = re.compile(rf"{_ONE}(?:\s*[~∼～〜\-–]\s*{_ONE})?")
_TOP = re.compile(r"(?:옥탑(?:지붕)?|옥상|지붕|PH|RF)\s*(\d{0,2})\s*(?:층|F)?")
_LEAD = re.compile(rf"\s*(?:(\S+?)\s*동(?=\s|지하|지상|옥|지붕|B?\d))?\s*({_FLOOR.pattern}|{_TOP.pattern})(?=\s|$)(.*)", re.S)


def floors_of(text):
    """층 글 전체 → {(지하/지상/옥탑, 층수)}. 끝까지 못 읽거나 두 가지로 읽히면 None."""
    t = (text or "").strip().upper()
    if len(t) > LONG:
        return None
    m = _TOP.fullmatch(t)
    if m:
        return {("옥탑", int(m.group(1) or 0))}
    m = _FLOOR.fullmatch(t)
    if not m:
        return None
    a, x, fa, b, y, fb = m.groups()
    if not (fa or fb or "B" in (a, b)):
        return None                                       # 층이라는 말이 없는 숫자
    low = lambda w: w in ("지하", "B")
    if fa and not fb and b is None and y and re.search(r"[\-–]", t):
        return None                                       # '1F-2'·'2층-1': 앞에만 층 글자가 있고 '-' 로 이은 것은 구역 번호일 수 있다
    lo = -int(x) if low(a) else int(x)
    if y is None:
        hi = lo
    elif b is None and lo < 0 and (fa or fb == "F" or a == "B"):
        return None                                       # '지하1층~3층'·'지하1~3F'·'B1~3F': 뒤의 3이 지하인지 지상인지 모름
    else:
        hi = -int(y) if low(b) or b is None and lo < 0 else int(y)
    if not lo or not hi:
        return None
    return {("지하", -i) if i < 0 else ("지상", i) for i in range(min(lo, hi), max(lo, hi) + 1) if i}


def _roof_words(text):
    """층 글의 옥상 낱말('옥탑'·'옥상'·'지붕'…). floors_of 가 끝까지 읽은 글에만 쓴다. 낱말이 다르면 같은 층으로 보지 않는다."""
    return re.findall(r"옥탑(?:지붕)?|옥상|지붕|PH|RF", str(text or "").upper())


def _name(k):
    return {"지하": f"B{k[1]}", "지상": f"{k[1]}F"}.get(k[0], "RF")


def _sq(w):
    return re.sub(r"\s+", "", w or "")


def _dong(w):
    return re.sub(r"\s*동$", "", (w or "").strip()).upper()


def item_floor(it, room=""):
    """수량 줄의 위치 글('지하 1층 화장실(남)', 'A동 지상 2~17층 복도') → (동, {(지하/지상, 층수)}, '') 또는 (None, None, 까닭)."""
    loc = getattr(it, "location", "") or ""
    m = _LEAD.fullmatch(loc) if len(loc) <= LONG else None
    fl = floors_of(m.group(2)) if m else None
    if not fl:
        return None, None, f"수량에 든 줄의 층 글 '{loc}' 을 끝까지 못 읽음"
    left, name = _sq(m.group(m.re.groups)), _sq(room)
    if left != name:                                       # 층 글 뒤에는 이 줄의 실명만 있어야 한다. 다른 글이 남으면 층이나 동이 더 적힌 것인지 모른다
        why = (f"실명이 없음(문일람표 실명 '{room}')" if not left else
               "층과 실명 말고 남는 글이 있음" if not name or name in left else f"실명이 문일람표와 다름(문일람표 실명 '{room}')")
        return None, None, f"수량에 든 줄의 위치 글 '{loc}' 에서 {why}"
    a, b = _dong(m.group(1)), _dong(getattr(it, "building", None))
    if a and b and a != b:
        return None, None, f"수량에 든 줄의 동이 두 가지('{a}', '{b}')"
    return a or b, fl, ""


def _plan_floor(x):
    """집계의 층 이름 '가동 3F(2)' → ('가', '3F')."""
    pre, _, name = str(x).rpartition(" ")
    return _dong(pre), re.sub(r"\(\d+\)$", "", name)


# ------------------------------------------------------------------------------------------------ 1. 읽기
def read(frames, items, plan_counts, rules, log=print):
    """run_dxf 바로 뒤. 꺼졌거나 문 번호 목록이 수량에 든 현장이 아니면 None. 수량은 건드리지 않는다. 실패하면 .error 에 글."""
    if not on(rules) or not any(getattr(it, "layout", "") == "doorlist" for it in items):
        return None
    st = SimpleNamespace(rows=[], claims=[], notes=[], faults=[], counts={}, plans=[], error="", confirm="", maybe="")
    try:
        from . import door_numbers as D
        try:
            new = {k: v for k, v in rules[RULE].items() if k in ("한장맞춤", "그림칸기준") and isinstance(v, dict)}       # v67 의 새 판독 스위치(없으면 v66 판정 그대로)
            rd = D.analyze(frames, items, plan_counts, opts=new) if new else D.analyze(frames, items, plan_counts)
            if rd.error:
                raise RuntimeError(str(rd.error).splitlines()[0])
            rows = [r for r in rd.rows if r["참조"] or r["참조글"]]
            if rows:
                st = SimpleNamespace(
                    error="", rows=rows, notes=list(rd.notes), faults=[str(x) for x in rd.faults], counts=rd.counts, confirm=D.CONFIRM, maybe=D.MAYBE,
                    plans=[(p.frame.title, [_plan_floor(x) for x in p.floors]) for p in rd.plans],
                    # 평면도 도형은 크므로(메모리) 견줄 것만 옮겨 둔다. 문·부호 글은 같은 것인지만 본다
                    claims=[dict(줄=a["줄"], 층=[_plan_floor(x) for x in a["도면"].floors], 도면=id(a["도면"]), 문=id(a["문"]), 부호글=id(a["부호"]), 부호=a["부호"].name,
                                 집계=bool(a["부호"].counted), 큰틀=bool(a["큰틀"]), 됨=all(v[0] == "됨" for v in a["조건"].values())) for a in rd.claims])
            try:                                          # v68 P3: 크기 없이 참조만 적힌 줄의 문 번호가 평면도 문과 맞는지
                from . import pairing
                st.ref_doors = pairing.ref_doors(rd)
            except Exception as ex:
                log(f"  !! 참조 줄 문 번호 확인 실패(이 단계만 건너뜀): {type(ex).__name__} {ex}")
        finally:
            getattr(D, "_CACHE", {}).clear()              # 읽어 둔 도형을 놓는다
    except Exception as ex:
        st.error = f"{type(ex).__name__}: {str(ex).splitlines()[0] if str(ex) else ''}"
        log(f"문 번호와 창호 부호 대조를 읽지 못함(수량은 그대로): {st.error}")
        return st
    if st.rows:
        n = Counter(r["판정"] for r in st.rows if _counted(r))
        log("문 번호와 창호 부호 대조: " + ", ".join(f"{k} {v}줄" for k, v in n.items()) + f" (크기 없이 참조만 적혀 수량에 들지 않는 줄 {sum(1 for r in st.rows if not _counted(r))})")
    return st


def _counted(r):
    """지금 창호 수량에 들었거나, 들었는지 정하지 못한 줄."""
    return bool(r["수량줄"] or r["어긋남"])


# ------------------------------------------------------------------------------------------------ 2. 비우기 직전의 확인 (까닭 글을 내면 그 줄은 그대로 둔다)
class _Now:
    """지금까지 계산된 값(읽기만 한다)."""

    def __init__(self, st, items, fq, derived, meta, rules):
        self.st, self.items, self.fq, self.summ, self.rules = st, items, fq, derived[0], rules
        self.tg, self.overlap = meta.get("_tempered_glass"), meta.get("_tempered_overlap") or ()
        self.by, self.rows = defaultdict(list), defaultdict(list)
        for it in items:
            self.by[it.code].append(it)
        for d in derived[1]:
            self.rows[d.get("부호")].append(d)
        self.claims = defaultdict(list)
        for a in st.claims:
            self.claims[id(a["줄"])].append(a)

    def ref(self, r):
        got = self.by.get(r["참조"][0], []) if len(r["참조"]) == 1 else []
        return got[0] if len(got) == 1 else None


def c_item(x, r):
    """수량에 든 바로 그 줄인가."""
    it = r["item"]
    if it is None or not r["수량줄"] or r["어긋남"]:
        return r["이음"] or "수량에 든 줄과 이어지지 않음"
    if sum(o is it for o in x.items) != 1 or len(x.by[it.code]) != 1 or getattr(it, "layout", "") != "doorlist":
        return f"수량에 든 {it.code} 줄이 하나로 정해지지 않음"
    return ""


def c_place(x, r):
    """같은 장 같은 자리의 수량 줄이 이 줄 하나뿐인가."""
    f, (cx, cy) = r["도곽"], r["자리"]
    at = []
    for o in x.items:
        g, b = getattr(o, "region_sheet", None), getattr(o, "tag_box", None)
        if (getattr(o, "layout", "") == "doorlist" and g is not None and b and (g.source, g.title, g.index) == (f.source, f.title, f.index)
                and abs((b[0] + b[2]) / 2 - cx) <= 0.1001 and abs((b[1] + b[3]) / 2 - cy) <= 0.1001):
            at.append(o)
    return "" if len(at) == 1 and at[0] is r["item"] else f"이 자리에 수량에 든 줄이 {len(at)}개" if len(at) != 1 else f"이 자리의 수량 줄은 {at[0].code} 임"


def c_number(x, r):
    m = re.fullmatch(r"\s*([A-Z]{0,2})\s*-?\s*(\d{2,4}[A-Z]?)\s*", (r["번호"] or "").upper())
    code = f"{m.group(1) or 'D'}-{m.group(2)}" if m else None
    return "" if code and code == r["item"].code and not r["범위"] and r["문수"] == 1 and not r["빗금"] else f"문 번호 '{r['번호']}' 과 수량에 든 줄 {r['item'].code} 이 다름"


def c_size(x, r):
    it = r["item"]
    return "" if it.width and it.height and (it.width, it.height) == (r["w"], r["h"]) else f"크기가 다름(문일람표 {r['w']}×{r['h']} / 수량에 든 줄 {it.width}×{it.height})"


def c_floor(x, r):
    """동 / 지하·지상 / 층수를 나눠 정확히 같은가. 글자가 들어 있는지로 보면 '1층' 이 '지하 1층'·'11층' 과 같아진다."""
    bd, fl, bad = item_floor(r["item"], r["실"])
    if bad:
        return bad
    mine = floors_of(r["층칸"])
    if mine is None:
        return f"문일람표 층 글 '{r['층글']}' 을 끝까지 못 읽음"
    if mine == fl and not r["층"]:
        return f"문일람표 층 글 '{r['층글']}' 에서 층 목록을 못 정함(수량에 든 줄 '{r['item'].location}')"
    if mine == fl and _roof_words(r["층칸"]) != _roof_words(_LEAD.fullmatch(r["item"].location).group(2)):
        return f"옥상·옥탑·지붕을 적은 낱말이 다름(문일람표 '{r['층글']}' / 수량에 든 줄 '{r['item'].location}')"
    if mine == fl and (len(r["층"]) != len(set(r["층"])) or {_name(k) for k in fl} != set(r["층"])):
        return f"문일람표와 수량 줄의 층 글은 같으나 층 목록이 안 맞음(문일람표 '{r['층글']}' 에서 읽은 목록 {', '.join(r['층'])})"
    if mine != fl or not r["층"] or len(r["층"]) != len(set(r["층"])) or {_name(k) for k in fl} != set(r["층"]):
        return f"층이 다름(문일람표 '{r['층글']}' / 수량에 든 줄 '{r['item'].location}')"
    if any(k[0] == "옥탑" and k[1] for k in fl):      # 평면도 층은 옥탑·지붕·옥상이 모두 'RF' 라 '옥탑1층' 과 '옥탑2층' 을 못 가린다
        return f"옥탑 번호가 적힌 층('{r['층글']}') — 평면도의 RF 로는 옥탑 몇 층인지 가리지 못함"
    if _dong(r["동"]) != bd:
        return f"동이 다르거나 한쪽에만 적힘(문일람표 '{r['동']}' / 수량에 든 줄 '{bd}')"
    return ""


def c_count(x, r):
    """새로 읽은 개소 × 층 수 = 지금 수량. 그 수량은 문일람표에서 나온 값이어야 한다."""
    it, n = r["item"], float(r["개소"] * len(r["층"]))
    q, basis, sq, pq = x.fq.get(it.code, (None, "", None, None))
    if n <= 0 or not all(v is not None and float(v) == n for v in (it.qty, getattr(it, "sched_qty", None), q, sq)):
        return f"문 수가 다름(문일람표 {r['개소']}개소 × {len(r['층'])}개 층 / 지금 수량 {it.qty})"
    return "" if basis == "일람표" and pq is None else f"수량이 문일람표에서 나온 값이 아님({basis})"


def c_marks(x, r):
    """평면도에서 이은 기록: 층마다 개소 수만큼, 문마다 부호 글 하나, 모든 조건이 된 것."""
    mine = x.claims.get(id(r), [])
    if not mine or not r["그림조건"] or r["못읽음"] or not all(a["됨"] and a["집계"] and a["부호"] == r["참조"][0] for a in mine):
        return "평면도에서 문과 부호를 이은 기록이 다 갖춰지지 않음"
    for fl in r["층"]:
        got = [a for a in mine if (_dong(r["동"]), fl) in a["층"]]
        if len(got) != r["개소"] or len({a["도면"] for a in got}) != 1:
            return f"{fl} 평면도에서 이은 문 {len(got)}개 ≠ {r['개소']}개소"
    if any(not {f for f in a["층"]} & {(_dong(r["동"]), fl) for fl in r["층"]} for a in mine):
        return "이 줄의 층이 아닌 평면도에서 이은 기록이 있음"
    return ""


def c_simple(x, r):
    """단순한 줄(수량 × 크기만으로 낸 줄)인가. 조각 규격·유리 두 겹·그림 칸·딸린 철물 수량이 있거나 이미 유리를 뺀 줄이면 다시 계산하지 않고 그대로 둔다."""
    it, ds = r["item"], x.rows.get(r["item"].code, [])
    if len(ds) != 1:
        return f"파생물량의 이 부호 줄이 {len(ds)}개"
    d = ds[0]
    had = [w for w, v in (("조각 규격", getattr(it, "pieces", None)), ("창틀 없는 구간", getattr(it, "frameless", None)), ("그림 칸 판독", getattr(it, "glass_review", None)), ("유리 행 판독", getattr(it, "glass_row", None)),
                          ("층별 수량", getattr(it, "qty_by_floor", None)), ("유리 두 겹", d.get("유리겹")), ("그림 칸", d.get("유리칸")), ("유리주위코킹", d.get("유리주위코킹")),
                          ("유리 행 판정", d.get("유리 행 판정")), ("조각 유리 확인", d.get("조각 유리 확인")), ("철물 수량", d.get("철물"))) if v]
    t = x.tg or {}
    had += [w for w, k in (("뺀 강화도어 유리", "removed"), ("뺀 유리문 유리", "door_removed"), ("못 가른 강화도어 유리", "mixed"), ("차감 기록", "guard")) if any(e[0] == it.code for e in t.get(k) or ())]
    if it.code in x.overlap:
        had.append("금속물량 강화도어 줄이 이 줄의 유리를 가리킴")
    if (d.get("W"), d.get("H"), d.get("수량")) != (it.width, it.height, it.qty):
        had.append("부호별 줄의 크기·수량이 다름")
    return f"단순한 줄이 아님({', '.join(had)})" if had else ""


def c_ref(x, r):
    """남을 부호가 창호일람표에 하나로 살아 있고, 그 수량이 평면도에서 센 값인가."""
    if len(r["참조"]) != 1:
        return "참조 부호가 하나가 아님"
    c, it = r["참조"][0], x.ref(r)
    if it is None or getattr(it, "layout", "") == "doorlist" or it.sheet == "(평면도에만)":
        return f"참조 부호 {c} 가 창호일람표에 하나로 있지 않음"
    q, basis, sq, pq = x.fq.get(c, (None, "", None, None))
    if not q or it.qty != q:
        return f"참조 부호 {c} 의 수량이 정해지지 않음"
    w, h = r["item"].width, r["item"].height
    if not (it.width and it.height and w and h) or it.width < w - 1 or it.height < h - 1:      # 크기를 못 읽은 부호로 세면 이 문의 면적·코킹이 어디에도 남지 않는다. 문을 품은 틀은 문보다 작을 수 없다
        return f"참조 부호 {c} 의 크기 {it.width or '?'}×{it.height or '?'} 가 없거나 이 문 {w}×{h} 보다 작아, 비우면 이 문의 면적이 빠짐"
    return "" if pq is not None and pq == q and PLAN_BASIS.fullmatch(basis or "") else f"참조 부호 {c} 의 수량이 평면도에서 센 값이 아님({basis})"


def c_glass(x, r):
    """유리가 적힌 줄: 남는 부호의 유리를 문짝 전체로 이미 정리한 기록(유리문_유리 방법 '전체', 그 부호의 전체 수량)이 있고 크기가 같을 때만 비운다."""
    it, ref = r["item"], x.ref(r)
    d = x.rows[it.code][0]
    if not d.get("유리"):
        return ""
    c = ref.code
    if any(a["큰틀"] for a in x.claims[id(r)]):
        return f"유리가 적힌 줄인데 {c} 는 큰 틀이라 이 문의 유리가 그 안에 들어 있는지 알 수 없음"
    led = [e for e in (x.tg or {}).get("ledger") or () if e.get("부호") == c]
    if len(led) != 1 or led[0].get("방법") != "전체" or not (led[0].get("면적") or led[0].get("코킹")) or led[0].get("문 수") != x.fq[c][0]:
        return f"{c} 의 유리를 문짝 전체로 정리한 기록이 없어 이 줄의 유리를 어떻게 할지 정할 수 없음"
    return "" if (it.width, it.height) == (ref.width, ref.height) else f"{c} 와 크기가 달라 유리를 정할 수 없음"


CHECKS = (c_item, c_place, c_number, c_size, c_floor, c_count, c_marks, c_simple, c_ref, c_glass)


SAY_STEPS = ("_bundles:", "_notes:", "_groups:", "_diffs:", "_overlaps:", "_fit:")        # door_numbers 에서 표시할 글만 만드는 단계(확정한 줄의 근거가 아니다)


def g_faults(x, rows, why):
    """판독하다 오류가 난 줄은 같은 층의 다른 줄이 가리키는 문의 임자일 수 있고, 못 읽은 평면도에는 다른 문이 있을 수 있다 → 그 층의 줄도 그대로 둔다. 어디의 오류인지 모르면 모두 그대로."""
    st, left = x.st, []
    for f in st.faults:
        if f.startswith(SAY_STEPS):
            continue
        hit = [(set(r["층"]), f"문 번호 {r['번호']}") for r in st.rows if f.startswith(f"{r['번호']}:")]
        hit += [({fl for _, fl in fls}, f"평면도 '{t}'") for t, fls in st.plans if f.startswith(f"{t}:")]
        if not hit:
            left.append(f)
        for r in rows:
            for fls, what in hit:
                if not fls or fls & set(r["층"]):
                    why[id(r)] = f"같은 층의 {what} 을 판독하다 오류가 나 이 문이 다른 줄의 것일 수 있음"
    for r in rows if left else ():
        why[id(r)] = f"문 번호 대조에서 어디의 것인지 모르는 오류가 남({left[0]})"


def g_once(x, rows, why):
    """한 수량 줄·한 문·한 부호 글을 두 번 쓰지 않는다."""
    use = defaultdict(set)
    for r in rows:
        use["수량 줄", id(r["item"])].add(id(r))
        for a in x.claims[id(r)]:
            use["문", a["문"]].add(id(r))
            if not a["큰틀"]:
                use["부호 글", a["부호글"]].add(id(r))
    for (k, _), ids in use.items():
        if len(ids) > 1:
            for i in ids:
                why[i] = f"같은 {k} 을 가리키는 줄이 {len(ids)}개"
    for r in rows:                                        # 개소가 여럿인 줄 안에서도 문과 부호 글이 하나씩이어야 한다
        got = x.claims[id(r)]
        if len({a["문"] for a in got}) != len(got) or len({a["부호글"] for a in got if not a["큰틀"]}) != sum(not a["큰틀"] for a in got):
            why[id(r)] = "한 문이나 한 부호 글이 두 번 이어짐"


def g_room(x, rows, why):
    """층·부호마다 비울 문이 평면도에서 센 그 부호의 수보다 많으면 그 층·부호의 줄을 모두 그대로 둔다. 큰 틀은 문 여럿이 한 틀이라 판독의 문짝 수로 본다."""
    n, who = Counter(), defaultdict(list)
    for r in rows:
        if any(a["큰틀"] for a in x.claims[id(r)]):
            continue
        for fl in r["층"]:
            k = (r["참조"][0], _dong(r["동"]), fl)
            n[k] += r["개소"]
            who[k].append(r)
    for (c, bd, fl), k in n.items():
        have = sum(v for f, v in (x.st.counts.get(c) or {}).items() if _plan_floor(f) == (bd, fl))
        if k > have:
            for r in who[c, bd, fl]:
                why[id(r)] = f"{fl} 에서 비울 문 {k}개가 평면도의 {c} {have:g}개보다 많음"


GROUPS = (g_faults, g_once, g_room)


# ------------------------------------------------------------------------------------------------ 3. 사본에서 계산
def _share(x, r):
    """이 줄이 합계에 든 몫 → dict 또는 못 맞춘 까닭 글. 부호별 칸의 반올림 값이 아니라 derived.compute 와 같은 식으로 다시 내고, 반올림하면 적힌 값과 같아야 한다."""
    it = r["item"]
    d, q = x.rows[it.code][0], it.qty
    cut = dict(수량=q, 면적=it.area_m2 * q, 합계={}, 칸={}, 유리=None)
    for k in CAULK:
        conf = x.rules[k]
        v = None if it.type in conf.get("제외종류", []) else 2 * (it.width + it.height) / 1000 * conf.get("면수", 1) * q
        if (v is None) != (d.get(k) is None) or v is not None and (abs(round(v, 2) - d[k]) > 1e-6 or f"{k} (m)" not in x.summ):
            return f"다시 낸 {k} 길이가 부호별 줄의 값과 다름"
        if v is not None:
            cut["합계"][f"{k} (m)"], cut["칸"][k] = v, d[k]
    if d.get("유리"):
        m, a = GLASS_CELL.match(d["유리"]), it.area_m2 * q
        if not m or f"{a:.2f}" != m.group(2) or f"유리 {m.group(1)} (m2)" not in x.summ:
            return "다시 낸 유리 면적이 부호별 줄의 값과 다름"
        cut["합계"][f"유리 {m.group(1)} (m2)"], cut["유리"] = a, f"{m.group(1)} {a:.2f}㎡"
    return cut


def _memo(x, r, cut):
    ref, n = r["참조"][0], len(r["층"])
    out = f"{_ro(ref)} 셈, {MARK} (문일람표 {r['번호']}, {r['개소']}개소" + (f" × {n}개 층" if n > 1 else "") + ")"
    if cut["유리"] and not any(d.get("유리") for d in x.rows.get(ref, ())):
        out += f"; {ref} 유리 사양을 프로그램이 못 읽음"
    return out


def _see(r):
    """수량을 그대로 둔 줄의 까닭 앞에 붙이는, 사람이 도면에서 볼 것 한 줄(판정에는 쓰지 않는다). 참조 부호가 하나이고 수량에 든 줄만."""
    it = r["item"]
    if it is None or len(r["참조"]) != 1 or not it.qty:
        return []
    ref = r["참조"][0]
    return [f"사람이 볼 것: {r['층글'] or '·'.join(r['층'])} 창호평면도에서 {r['번호']} 번호가 적힌 문에 {ref} 표시도 붙어 있으면 같은 문이다"
            f"(그러면 이 줄 {it.qty:g}개 {it.area_m2 * it.qty:.2f}㎡ 는 {ref} 수량에도 들어 있어 두 번 센 것). 아래는 프로그램이 그림에서 확인하지 못한 것"]


def _line(x, r, cut, memo, why, st):
    say = [why] if why else []
    if r["판정"] == st.maybe and not cut and not why:
        say += _see(r)
    say += r["근거"] if r["판정"] == st.confirm else r["까닭"] + (r["참고"] if not r["까닭"] else [])
    return [r["층글"] or "·".join(r["층"]), r["번호"], r["item"].code if r["item"] is not None else r["부호꼴"], r["실"], f"{r['w']}×{r['h']}" if r["w"] else "", "·".join(r["참조"]) or r["참조글"],
            r["판정"], CUT if cut else KEEP, cut["수량"] if cut else None, round(cut["면적"], 3) if cut else None, round(cut["합계"].get(f"{CAULK[0]} (m)", 0), 2) if cut else None, cut["유리"] if cut else None,
            (r["등급"] + (" + 일람표 그림 칸" if r.get("그림칸") and cut else "")) or None, "·".join(f"{v:g}" for v in r["거리"]) or None, memo or None, " / ".join(say)[:3000] or None]


def _hold_text(x, st, done, kept):
    """확인사항에 적을 한 줄: 수량을 그대로 둔 줄 가운데 두 번 들었을 수 있는 것. kept: 확정했으나 비우지 않은 줄 [(줄, 까닭)]."""
    rows = [r for r in st.rows if _counted(r) and r["판정"] == st.maybe] + [r for r, _ in kept]
    if not rows:
        return ""
    said = {(n["층"], b) for n in st.notes for b in n["번호"]}
    gone = {a["부호글"] for r, *_ in done for a in x.claims[id(r)]}
    say = [_note_text(n, gone) for n in st.notes]
    for r in rows:                                        # 묶음 글에 들지 않은 줄(자리를 못 정한 줄 따위)
        if r["판정"] == st.maybe and not any((fl, r["번호"]) in said for fl in r["층"] or ["?"]):
            say.append(f"{r['층글']} {r['번호']}({'·'.join(r['참조']) or r['참조글']} 참조)")
    say += [f"{r['층글']} {r['번호']}({'·'.join(r['참조'])} 참조)는 같은 문으로 확인했으나 비우지 않음: {w}" for r, w in kept]
    area = sum(r["w"] * r["h"] / 1e6 * (r["item"].qty if r["item"] is not None and r["item"].qty else 1) for r in rows if r["w"] and r["h"])
    return f"문일람표와 창호일람표에 두 번 들었을 수 있는 문 {len(rows)}줄 {area:,.2f}㎡ (수량은 그대로 둠): " + " / ".join(say) + f" → {SHEET} 시트"


def _note_text(n, gone):
    """door_numbers 의 묶음 글. '확정한 N개를 뺀 것' 의 N 은 실제로 비운 문의 부호 글만 센다(다 비웠으면 글은 그대로)."""
    if all(ids <= gone for _, _, ids in n.get("셈") or ()):
        return n["글"]
    from .door_numbers import note_text
    return note_text(n, [(c, k, ids & gone) for c, k, ids in n["셈"]])


def _cut_text(done):
    by, tot = defaultdict(list), Counter()
    for r, cut, _ in done:
        by[r["참조"][0]].append(r["번호"])
        tot["수량"] += cut["수량"]
        tot["면적"] += cut["면적"]
        tot.update({k: v for k, v in cut["합계"].items()})
    more = "".join(f", {k.replace(' (m2)', '')} {v:.2f}㎡" for k, v in tot.items() if k.startswith("유리 "))
    return (f"문일람표 번호와 창호 부호로 두 번 든 문 {len(done)}줄을 창호 수량에서 한 번으로 셈(뺀 것: 수량 {tot['수량']:g}, {tot['면적']:,.2f}㎡, 창호주위코킹 {tot[f'{CAULK[0]} (m)']:,.2f}m{more}): "
            + ", ".join(f"{'·'.join(v)} → {c}" for c, v in by.items()) + _new_text(done) + f" — {SHEET} 시트")


def _new_text(done):
    """v67: 비운 줄 가운데 새 방법(한 장 맞춤, 일람표 그림 칸 기준)으로 확정한 줄을 알린다. 근거가 한 건물의 두 판뿐이다."""
    new = [r["번호"] for r, _, _ in done if r.get("맞춤") or r.get("그림칸")]
    return f" (이 가운데 {'·'.join(new)} {len(new)}줄은 같은 현장 두 판에서만 확인한 방법으로 확정: 층·부호 묶음을 한꺼번에 맞춤, 일람표 그림 칸 기준)" if new else ""


def _plan(st, items, fq, derived, meta, rules):
    """옮길 것을 모두 사본으로 만든다. 받은 값은 하나도 바꾸지 않는다."""
    tg = meta.get("_tempered_glass")
    x = _Now(st, items, fq, derived, meta, rules)
    sure = [r for r in st.rows if r["판정"] == st.confirm]
    why = {}
    for r in sure:
        bad = next((w for c in CHECKS for w in [c(x, r)] if w), "")
        if bad:
            why[id(r)] = bad
    for g in GROUPS:
        got = {}
        g(x, [r for r in sure if id(r) not in why], got)
        why.update(got)
    done, kept = [], []
    for r in sure:
        cut = why.get(id(r)) or _share(x, r)
        if isinstance(cut, str):
            kept.append((r, cut))
        else:
            done.append((r, cut, _memo(x, r, cut)))
    gone = {r["item"].code: (r, cut, memo) for r, cut, memo in done}
    # 합계와 부호별 줄
    summ, dead = dict(derived[0]), []
    for _, cut, _ in done:
        for k, v in cut["합계"].items():
            summ[k] -= v
    for k in [k for k in summ if any(k in cut["합계"] for _, cut, _ in done)]:
        if summ[k] < -1e-6:
            raise ValueError(f"'{k}' 에서 뺄 값이 합계보다 큼")
        if summ[k] < 1e-6 and k.startswith("유리 "):
            del summ[k]
            dead.append(k)
    drop = {*CAULK, "유리", "유리겹", "유리칸", "유리주위코킹", "_유리주위코킹raw", "_유리raw"}
    detail = [dict({k: v for k, v in d.items() if k not in drop}, 수량=None) if d.get("부호") in gone else d for d in derived[1]]
    glass = None
    if tg is not None:
        glass = {"ledger": [e for e in tg.get("ledger") or [] if e.get("부호") not in gone], "deleted": list(tg.get("deleted") or []) + dead}
        glass.update({k: [e for e in tg.get(k) or [] if e[0] not in gone] for k in ("door_mixed", "cand", "other")})
    lines = {id(r): (cut, memo, "") for r, cut, memo in done}
    lines.update({id(r): (None, "", w) for r, w in kept})
    listed = [r for r in st.rows if _counted(r)]
    show = {c: f"{_ro(r['참조'][0])} 셈({MARK})" for c, (r, _, _) in gone.items()}
    out = SimpleNamespace(
        done=done, summ=summ, detail=detail, glass=glass, void=[(r["item"], memo) for r, _, memo in done],
        checks=[t for t in (_cut_text(done) if done else "", _hold_text(x, st, done, kept)) if t],
        meta=dict(rows=[_line(x, r, *lines.get(id(r), (None, "", "")), st) for r in listed], void={c: memo for c, (_, _, memo) in gone.items()}, show=show,
                  fq={c: ((None, show[c], *v[2:]) if c in gone else v) for c, v in fq.items()},
                  more=sum(1 for r in st.rows if not _counted(r))) if listed else None)
    _verify(x, out, items, derived)
    if out.meta:
        from openpyxl import Workbook
        add_sheet(Workbook(), out.meta)                   # 시트를 끝까지 만들어 본다. 못 만들면 비우지 않는다
    return out


def _verify(x, out, items, derived):
    """검산: 앞 합계 − 뺀 몫 = 뒤 합계(0.005 안). 부호별 줄의 합과 합계의 차이(반올림)는 바꾼 뒤에도 그대로다."""
    want = Counter()
    for _, cut, _ in out.done:
        want.update(cut["합계"])
    for k, v in derived[0].items():
        if abs(v - want.get(k, 0) - out.summ.get(k, 0)) > TOL:
            raise ValueError(f"검산이 맞지 않음: '{k}' {v:.3f} − {want.get(k, 0):.3f} ≠ {out.summ.get(k, 0):.3f}")
    if set(out.summ) - set(derived[0]) or len(out.detail) != len(derived[1]):
        raise ValueError("검산이 맞지 않음: 줄이 늘거나 줄음")

    def part(rows, k):
        if k.startswith("유리 "):
            got = [GLASS_CELL.match(str(d.get("유리") or "")) for d in rows]
            return sum(float(m.group(2)) for m in got if m and f"유리 {m.group(1)} (m2)" == k)
        return sum(d.get(k[:-4]) or 0 for d in rows)
    for k in want:
        gap = (derived[0][k] - part(derived[1], k)) - (out.summ.get(k, 0) - part(out.detail, k))
        if abs(gap) > TOL * (len(out.done) + 1):
            raise ValueError(f"검산이 맞지 않음: '{k}' 의 부호별 합이 {gap:.3f} 만큼 어긋남")
    codes = {it.code for it, _ in out.void}
    if len(codes) != len(out.done):
        raise ValueError("검산이 맞지 않음: 한 줄을 두 번 비움")
    n = sum(it.qty or 0 for it in items) - sum(it.qty or 0 for it in items if it.code not in codes)
    a = sum((it.area_m2 or 0) * (it.qty or 0) for it in items if it.code in codes)
    if n != sum(c["수량"] for _, c, _ in out.done) or abs(a - sum(c["면적"] for _, c, _ in out.done)) > TOL:
        raise ValueError("검산이 맞지 않음: 수량이나 면적")


# ------------------------------------------------------------------------------------------------ 4. 한꺼번에 옮기기
def m_sums(out, derived, meta, checks):
    for k in [k for k in derived[0] if k not in out.summ]:
        del derived[0][k]
    derived[0].update(out.summ)


def m_rows(out, derived, meta, checks):
    derived[1][:] = out.detail


def m_glass(out, derived, meta, checks):
    if out.glass is not None:
        meta["_tempered_glass"].update(out.glass)


def m_items(out, derived, meta, checks):
    for it, memo in out.void:
        it.qty, it.qty_basis, it.dup_void = None, memo, True
        it.notes = [n for n in it.notes if not n.startswith("수량 근거:")] + [memo]


def m_meta(out, derived, meta, checks):
    checks.extend(out.checks)
    if out.meta:
        meta[META] = out.meta


MOVES = (m_sums, m_rows, m_glass, m_items, m_meta)


class _Before:
    """옮기기 전 값. back() 은 값을 도로 넣기만 한다."""

    def __init__(self, items, derived, meta, checks):
        self.items, self.derived, self.meta, self.checks = items, derived, meta, checks
        self.vals = [(it, {k: getattr(it, k) for k in ("qty", "qty_basis", "dup_void") if hasattr(it, k)}, it.notes, list(it.notes)) for it in items]
        self.summ, self.rows = dict(derived[0]), [(d, dict(d)) for d in derived[1]]
        self.tg = meta.get("_tempered_glass")
        self.tg0 = {k: (list(v) if isinstance(v, list) else v) for k, v in self.tg.items()} if isinstance(self.tg, dict) else None
        self.meta0, self.checks0 = dict(meta), list(checks)

    def back(self):
        for it, v, notes, was in self.vals:
            for k in ("qty", "qty_basis", "dup_void"):
                if k in v:
                    setattr(it, k, v[k])
                elif hasattr(it, k):
                    delattr(it, k)
            notes[:] = was
            it.notes = notes
        self.derived[0].clear()
        self.derived[0].update(self.summ)
        for d, old in self.rows:
            d.clear()
            d.update(old)
        self.derived[1][:] = [d for d, _ in self.rows]
        if self.tg0 is not None:
            self.tg.clear()
            self.tg.update(self.tg0)
        self.meta.clear()
        self.meta.update(self.meta0)
        self.checks[:] = self.checks0


def _sorry(st, ex):
    try:
        n = sum(1 for r in st.rows if _counted(r) and r["판정"] in (st.confirm, st.maybe))
    except Exception:
        n = 0
    return (f"문 번호 줄을 비우지 못함(수량은 모두 앞 버전 그대로) — 문일람표와 창호일람표에 두 번 들었을 수 있는 문{f' {n}줄' if n else '이 있을 수 있음'}, "
            f"문일람표 비고의 참조 부호를 직접 확인 ({type(ex).__name__}: {str(ex).splitlines()[0] if str(ex) else ''})")


def apply(st, items, fq, derived, meta, checks, rules, log=print):
    """유리·문짝 계산이 모두 끝난 뒤 한 번. 확정 줄을 비우고 meta['_dup_doors']·확인사항 글을 만든다. 오류가 나면 모두 앞 값으로 되돌리고 알림 한 줄만 남긴다.
    반환: 되돌리는 함수 undo(오류) — 엑셀을 쓰다 실패하면 run.py 가 부른다. 바꾼 것이 없으면 None."""
    if st is None or not (st.error or any(_counted(r) for r in st.rows)):
        return None
    if st.error:
        checks.append(f"문 번호와 창호 부호 대조를 읽지 못함(수량은 그대로) — 문일람표와 창호일람표에 두 번 든 문이 있을 수 있음, 문일람표 비고의 참조 부호를 직접 확인 ({st.error})")
        return None
    try:
        old = _Before(items, derived, meta, checks)
    except Exception as ex:                   # 앞 값을 적어 두지 못하면(파생물량을 계산하지 못한 현장 등) 아무것도 건드리지 않는다
        checks.append(_sorry(st, ex))
        log(f"문 번호 줄을 비우지 않음(수량은 그대로): {type(ex).__name__} {ex}")
        return None

    def undo(ex):
        old.back()
        checks.append(_sorry(st, ex))
        log(f"문 번호 줄을 비우지 못함(앞 버전 값으로 되돌림): {type(ex).__name__} {ex}")
    try:
        out = _plan(st, items, fq, derived, meta, rules)
        for m in MOVES:
            m(out, derived, meta, checks)
    except Exception as ex:
        undo(ex)
        return None
    for t in out.checks:
        log("문 번호 대조: " + t)
    return undo


# ------------------------------------------------------------------------------------------------ 5. 시트와 표시
def add_sheet(wb, got):
    """'문번호_대조' 시트. 만들어 둔 글만 적는다."""
    from .report import BAD, OK, WARN, _sheet, _style_rows
    ws = _sheet(wb, SHEET, HEAD, WIDTH)
    for row in got["rows"]:
        ws.append(row)
        ws.cell(ws.max_row, HEAD.index("처리") + 1).fill = OK if row[HEAD.index("처리")] == CUT else WARN
    _style_rows(ws)
    ws.append([f"※ 문일람표 비고에 '창호입면도참조 (부호)' 가 적힌 문 번호 줄이 창호일람표의 부호로도 세어졌는지 평면도 그림으로 본 것이다. '{CUT}' = 같은 문으로 확인되어 창호 수량·면적·창호주위코킹·충전·유리에서 뺐음(그 부호 쪽 수량에 들어 있음). "
               f"'{KEEP}' = 그림으로 확인하지 못해 빼지 않았음(두 번 들었을 수 있음). 철물·강화도어 수는 이 때문에 바뀌지 않는다(철물은 문 번호 줄에서 센다)."
               + (f" 크기 없이 참조만 적힌 줄 {got['more']}개는 처음부터 창호 수량에 들지 않아 여기 없다." if got.get("more") else "")
               + (" '이은 근거' 가 '한 장 맞춤' 이거나 '일람표 그림 칸' 인 줄은 같은 현장 두 판에서만 확인한 방법으로 확정한 것이다(rules.json 문번호대조 의 한장맞춤·그림칸기준 으로 끈다)."
                  if any("한 장 맞춤" in str(row[HEAD.index("이은 근거")] or "") or "일람표 그림 칸" in str(row[HEAD.index("이은 근거")] or "") for row in got["rows"]) else "")])
    return ws


def is_void(it):
    """비운 문 번호 줄인가(비울 때 단 표시를 본다. 메모 글은 보지 않는다). report 의 문_종류별 시트가 쓴다."""
    return getattr(it, "dup_void", False)
