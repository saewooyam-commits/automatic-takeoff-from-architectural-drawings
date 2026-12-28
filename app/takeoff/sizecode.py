"""v68: 부호가 크기로 된 양식(일람표 원 위 '36X20' / 아래 'PW' = PW-36X20, 폭 3,600 × 높이 2,000).

- 단위: 36X20(데시미터)·1.0X2.2(미터). 일람표 부호들의 숫자와 그 칸의 치수를 견줘 정하고(determine_unit), 못 정하면
  부호 숫자를 크기·수량에 쓰지 않는다. 밀리 '1500x1500' 은 저장 일람표에서 부호가 아니라 크기 글이어서 읽지 않는다.
- 태그: 종류 낱말(PW·PD·WD·SD …)과 위아래로 짝이 된 'NNxNN' 만 부호다(W100X200 같은 치수·철물 글은 아니다).
  일람표는 한 장에 3종 이상, 평면도는 일람표에서 크기부호를 읽은 때만.
- 수량: 단위세대 평면도의 부호 × 그 타입의 세대수. 세대수는 각층 평면도의 세대형 표기('84㎡ A') × 층수.
  단위세대 타입·표기·도면 장에 달리 볼 여지가 하나라도 있으면 수량을 내지 않는다(앞 버전 동작).
  기본형·확장형의 수가 다르면 비우고 둘 다 적는다.
- 스위치: rules.json '창호부호'.'크기부호' (끄면 앞과 같음). unread() 의 알림은 스위치와 상관없다."""
import re
from collections import Counter, defaultdict
from types import SimpleNamespace

SIZE_RE = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2})?)\s*[Xx×*]\s*(\d{1,2}(?:\.\d{1,2})?)\s*$")
WORDS = {"PW", "PD", "WD", "SD", "FSD", "AD", "AG", "AW", "SSD", "PSD", "ASD", "AFSD", "FD", "WW"}
METER_WORDS = {"SDD", "GD", "ABS"}      # 미터 표기 양식의 종류 글(스위치 '크기부호_미터표기')
CODE_RE = re.compile(r"^([A-Z]{2,5})-(\d{1,2}(?:\.\d{1,2})?)X(\d{1,2}(?:\.\d{1,2})?)$")
_more = set()       # 이번 실행에서 옆의 밀리 규격 글로 확인된 처음 보는 종류 글('AWD', rules.json '창호부호'.'크기부호_밀리확인')
_mm_unit = {}       # 크기부호 → 옆의 밀리 규격 글로 확인된 단위(100·1000)
_unit = None        # None: 표기 꼴로 정함, 100·1000: 일람표 치수로 판정, 0: 판정 못 함
_strict = True      # rules.json '창호부호'.'크기부호_보수확인' (근거가 갈리면 비움). 끄면 고침 전과 같음


def reset(strict=True):
    """실행(도면 묶음)마다 처음에 부른다."""
    global _unit, _strict
    _more.clear()
    _mm_unit.clear()
    _unit, _strict = None, bool(strict)


def type_of(code):
    m = CODE_RE.match(code or "")
    return m[1] if m and m[1] in WORDS | METER_WORDS | _more else None


def same_numbers(a, b):
    """두 크기부호의 숫자가 같은가('4.0X3.9' 와 '4.00X3.9'). 종류 글은 보지 않는다."""
    p, q = CODE_RE.match(a or ""), CODE_RE.match(b or "")
    return bool(p and q and float(p[2]) == float(q[2]) and float(p[3]) == float(q[3]))
MIN_SHEET_CODES = 3          # 일람표 한 장에 이만큼은 있어야 이 양식으로 본다


def number_of(text, meter=True):
    """'36X20'·'1.0x2.2' 꼴이면 정리한 번호, 아니면 None. 두 수 모두 3(300mm) 이상이거나, 소수점이 있고 0.3 이상(미터).
    '09X20' 과 '9X20' 은 같은 번호. 미터로만 읽히는 글(3 미만·소수 두 자리)은 적힌 자리수를 그대로 둔다('4.00X3.9')."""
    m = SIZE_RE.match(text or "")
    if not m:
        return None
    a, b = m[1], m[2]
    low = min(float(a), float(b))
    long = any(len(x.partition(".")[2]) == 2 for x in (a, b))
    if not meter:
        if low < 3 or long:
            return None
    elif low < 3 and not (low >= 0.3 and "." in a + b):
        return None
    if low < 3 or long:
        return f"{a.lstrip('0') if float(a) >= 1 else a}X{b.lstrip('0') if float(b) >= 1 else b}"
    return f"{float(a):g}X{float(b):g}"


def parse_code(code):
    """'PW-36X20' → ('PW', 3600, 2000), 'FSD-1.0X2.2' → ('FSD', 1000, 2200). 크기부호가 아니거나 단위를 못 정했으면 None."""
    m = CODE_RE.match(code or "")
    if not m or m[1] not in WORDS | METER_WORDS | _more:
        return None
    a, b = float(m[2]), float(m[3])
    unit = _unit if _unit is not None else 100 if min(a, b) >= 3 else 1000
    if not unit:
        return None
    return m[1], int(round(a * unit)), int(round(b * unit))


def _cell_dims(it):
    """일람표 칸 안의 치수 값 → (가로, 세로)."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    out = {"h": [], "v": []}
    for d in (getattr(sh, "dims", None) or ()) if sh is not None and rg else ():
        try:
            if rg[0] <= d["tx"] <= rg[2] and rg[1] <= d["ty"] <= rg[3]:
                out[d["o"]].append(float(d["val"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out["h"], out["v"]


def determine_unit(items):
    """묶음의 크기부호 전체를 칸 치수와 견줘 단위를 정한다(부호 하나로는 정하지 않음).
    돌려주는 값: 알릴 글(판정 못 함) 또는 "". 칸 치수가 하나도 없으면(견줄 것 없음) 표기 꼴대로 둔다."""
    global _unit
    _unit = None
    cells, lows = {}, set()
    for it in items:
        m = CODE_RE.match(it.code or "")
        if not m or m[1] not in WORDS | METER_WORDS | _more:
            continue
        lows.add(min(float(m[2]), float(m[3])) < 3)
        h, v = _cell_dims(it)
        if h or v:
            cells[it.code] = (float(m[2]), float(m[3]), h, v)
    codes = [(m[0], float(m[2]), float(m[3])) for m in (CODE_RE.match(it.code or "") for it in items)
             if m and m[1] in WORDS | METER_WORDS | _more]
    nums = [(a, b) for _, a, b in codes]
    said = {_mm_unit.get(c) for c, _, _ in codes}
    if len(said) == 1 and None not in said:
        _unit = said.pop()      # v70: 부호마다 옆에 같은 크기가 밀리로 적혀 있어 단위가 도면 글로 정해짐
        return ""
    if not cells:
        # 치수가 하나도 없고 10 이상 숫자도 없는데 두 변이 모두 3 이상인 소수점 부호는 3.6X3.2 = 360×320 인지 3,600×3,200 인지 모른다
        # (3 미만이 있는 0.9X2.1 은 미터로만 읽혀 그대로 둔다)
        if _strict and any(min(p) >= 3 and (p[0] % 1 or p[1] % 1) for p in nums) and max(map(max, nums)) < 10:
            _unit = 0
            return "크기부호에 소수점 숫자만 있고 견줄 칸 치수가 없어 단위를 정하지 못함 → 부호 숫자를 크기·세대 수량에 쓰지 않음, 확인"
        if len(lows) < 2:
            return ""
        _unit = 0      # 3 미만(미터로만 읽히는) 부호와 3 이상 부호가 섞였는데 견줄 치수가 없음
        return "크기부호에 3 미만(미터 표기)과 3 이상 숫자가 섞였는데 견줄 칸 치수가 없어 단위를 정하지 못함 → 부호 숫자를 크기·세대 수량에 쓰지 않음, 확인"
    least = 300 if _strict else 0      # 300mm 보다 작은 창 변은 없다(문틀·벽체 잔치수 100·120·150 에 맞추지 않게)
    near = lambda vals, x: x >= least and any(abs(d - x) <= max(60, 0.02 * x) for d in vals)
    hit = {u: {c for c, (a, b, h, v) in cells.items() if near(h, a * u) or near(v, b * u)} for u in (100, 1000)}
    score = {u: len(hit[u]) for u in hit}
    best = max(score, key=score.get)
    n, k, other = len(cells), score[best], min(score.values())
    if k >= 2 and k >= 0.5 * n and k > 2 * other:
        # 다른 단위로만 읽히는 부호가 섞였으면 한 단위로 정하지 않는다
        # 미터 쪽에서 '12X3'·'2X53' 은 긴 창이므로 두 변이 모두 6 이상인 정수 꼴(36X20·09X21)만 데시미터로 의심한다
        # 다른 단위로는 두 변이 창이 될 수 없는 부호(2.1 → 210mm)가 잔치수에 맞은 것은 섞인 근거가 아니다
        stray = _strict and ([c for c, a, b in codes if c in hit[1100 - best] - hit[best] and min(a, b) * (1100 - best) >= least] or any(
            max(a, b) < 10 and min(a, b) < 3 if best == 100 else
            c not in hit[1000] and max(a, b) >= 10 and min(a, b) >= 6 and not (a % 1 or b % 1) for c, a, b in codes))
        if not stray:
            _unit = best
            return ""
        _unit = 0
        return (f"크기부호에 미터와 데시미터 표기가 섞여 보임(부호 {n}개 가운데 미터 {score[1000]}·데시미터 {score[100]}개 맞음) "
                "→ 부호 숫자를 크기·세대 수량에 쓰지 않음, 확인")
    _unit = 0
    return (f"크기부호 단위(미터/데시미터)를 칸 치수와 견줘 정하지 못함(부호 {n}개 가운데 미터 {score[1000]}·데시미터 {score[100]}개 맞음) "
            "→ 부호 숫자를 크기·세대 수량에 쓰지 않음, 확인")


def _arrangement(t, u):
    """(종류 글 − 크기 글) 가운데 차이를 크기 글 높이로 나눈 값과 높이."""
    h = abs(u.y1 - u.y0) or 1
    return (t.cx - u.cx) / h, (t.cy - u.cy) / h, h


def _same_symbol(t, u, seen):
    x, y, h = _arrangement(t, u)
    return any(abs(x - a) <= 0.3 and abs(y - b) <= 0.3 and max(h, c) <= 1.2 * min(h, c) for a, b, c in seen)


def _numbered(pairs, texts):
    """크기 글 위(종류 글 반대쪽)에 순번(1~3자리 정수)이 또 있는 3단 표시('1 / 16.55X2.8 / AW')가 절반 이상 → 부호는 순번이다."""
    ints = [t for t in texts if re.fullmatch(r"\d{1,3}", (t.text or "").strip()) and not getattr(t, "dimension", False)]
    hit = 0
    for _, _, t, u, _n in pairs:
        h = abs(u.y1 - u.y0) or 1
        side = 1 if t.cy > u.cy else -1
        if any(abs(x.cx - u.cx) <= 1.0 * h and 0 < (u.cy - x.cy) * side <= 3.0 * h for x in ints):
            hit += 1
    return bool(pairs) and hit >= 0.5 * len(pairs)


def _dims_back(got, texts):
    """일람표 장에 치수 글이 있으면, 부호 둘 이상은 숫자(×100 또는 ×1000)가 어느 치수와 맞아야 한다
    (각파이프 '40X40' 같은 규격 글을 부호로 읽지 않게)."""
    vals = []
    for t in texts:
        if getattr(t, "dimension", False):
            s = re.sub(r"[,\s]", "", t.text or "")
            if re.fullmatch(r"\d+(?:\.\d+)?", s):
                vals.append(float(s))
    if not vals:
        return True
    hit = set()
    for code, _, n, _, _ in got:
        a, b = (float(x) for x in n.split("X"))
        # 300mm 보다 작은 창 변은 없다('1.2x2.4' 를 120·240 으로 읽어 잔치수에 맞추지 않게)
        if any(abs(v - x * u) <= max(60, 0.02 * x * u) for u in (100, 1000) for x in (a, b) if x * u >= 300 for v in vals):
            hit.add(code)
    return len(hit) >= 2


_NUMBERED = re.compile(rf"^(?:{'|'.join(sorted(WORDS | METER_WORDS, key=len, reverse=True))})[-–]?\d{{1,3}}[A-Za-z]?$")


_MM = re.compile(r"^\s*(\d{3,5})\s*[Xx×*]\s*(\d{3,5})\s*$")
_NOT_WORD = {"TYPE", "THK", "NO", "SIZE", "FL", "SL", "CH", "EL", "GL", "SCALE", "PL", "BOX", "BAR", "SUS", "STS"}


def _said_in_mm(t, u, n, mms):
    """크기 글('2.29X2.2') 옆(같은 칸)에 같은 크기가 밀리('2290 X 2200')로 적혀 있는가. 미터는 ×1000, 데시미터는 ×100. 두 변 다 2% 또는 20 안."""
    a, b = (float(x) for x in n.split("X"))
    h = min(abs(u.y1 - u.y0), abs(u.x1 - u.x0)) or 1      # 눕힌 글은 상자 높이가 글 길이라 짧은 쪽
    k = 100 if min(a, b) >= 3 and "." not in n else 1000
    return k * any(abs(x - a * k) <= max(20, 0.02 * a * k) and abs(y - b * k) <= max(20, 0.02 * b * k)
               and -2 * h <= m.x0 - u.x0 <= 15 * h and abs(m.cy - (t.cy + u.cy) / 2) <= 6 * h for x, y, m in mms)


def size_tags(labels, texts, tags, rotate, codes, pair_distance, inside=None, meter=True, by_mm=False):
    """labels(종류 낱말 글)와 짝이 되는 크기 글을 tags 에 넣고, 쓴 종류 글의 id 집합을 돌려준다.
    codes: 평면도 조회면 일람표 부호 집합(크기부호가 하나도 없으면 아무것도 안 함), 일람표 조회면 None.
    치수 객체의 글은 부호가 아니다. 평면도에서 일람표에 없는 부호는 일람표 크기부호와 같은 종류이고,
    같은 장의 일람표 부호 표시와 두 글의 놓임·높이가 같거나 원·네모로 둘러싼 것(inside)만."""
    known = {type_of(c) for c in codes or () if type_of(c)}
    words = WORDS | METER_WORDS | _more if meter else WORDS
    if codes is not None and not known:
        return set()
    nums = [(u, number_of(u.text, meter)) for u in texts if not getattr(u, "dimension", False)]
    nums = [(u, n) for u, n in nums if n]
    pairs, sure, unit_of = [], set(), {}
    mms = [(int(m[1]), int(m[2]), x) for x in texts for m in [_MM.match(x.text or "")] if m] if by_mm and meter and codes is None and nums else []
    for t in labels:
        if t.text not in words and (not mms or len(t.text) < 2 or t.text in _NOT_WORD):
            continue
        for u, n in nums:
            d = pair_distance(t, u, rotate)
            if d is not None:
                ok = _said_in_mm(t, u, n, mms) if mms else 0
                if ok:
                    sure.add(f"{t.text}-{n}")
                    unit_of[f"{t.text}-{n}"] = int(ok)
                elif t.text not in words:
                    continue
                pairs.append((d, len(pairs), t, u, n))
    if codes is None and meter and _numbered(pairs, texts):
        return set()
    if codes is not None:
        # 평면도의 '4.0X3.9' 는 일람표의 '4.00X3.9' 와 같은 부호(종류가 같고 숫자가 같은 일람표 부호가 하나일 때 그 표기로)
        def _as_sheet(c):
            if c in codes or not meter:
                return c
            same = [x for x in codes if type_of(x) == c.split("-", 1)[0] and same_numbers(x, c)]
            return same[0] if len(same) == 1 else c
        pairs = [(d, i, t, u, _as_sheet(f"{t.text}-{n}").split("-", 1)[1]) for d, i, t, u, n in pairs]
        seen, st_, su_ = [], set(), set()      # 놓임의 본보기는 일람표 부호와 1:1 로 짝지은 것만(이웃 부호끼리의 교차 짝 제외)
        for _, _, t, u, n in sorted(pairs, key=lambda p: p[:2]):
            if f"{t.text}-{n}" in codes and id(t) not in st_ and id(u) not in su_:
                st_.add(id(t))
                su_.add(id(u))
                seen.append(_arrangement(t, u))
        # PD·AD 는 설비 덕트·점검구와 글이 같아, 일람표에 없는 것은 둘러싼 것만으로는 부호로 보지 않는다
        pairs = [p for p in pairs if f"{p[2].text}-{p[4]}" in codes
                 or (p[2].text in known and (_same_symbol(p[2], p[3], seen)
                                             or (p[2].text not in ("PD", "AD") and inside is not None and inside(p[2], p[3]))))]
    got, used_t, used_u = [], set(), set()
    for _, _, t, u, n in sorted(pairs, key=lambda p: p[:2]):
        if id(t) in used_t or id(u) in used_u:
            continue
        used_t.add(id(t))
        used_u.add(id(u))
        got.append((f"{t.text}-{n}", t.text, n, t, u))
    # v70: 옆의 밀리 규격 글로 확인된 부호는 한 장에 몇 개 없어도 부호다(확인 안 된 것은 앞 버전 조건 그대로)
    if codes is None and (len({g[0] for g in got}) < MIN_SHEET_CODES or not _dims_back(got, texts)):
        got = [g for g in got if g[0] in sure]
        if not got:
            return set()
    if codes is None and meter:
        # 'SD-1'·'AW-3' 같은 번호 부호가 크기 글의 절반 이상 적힌 장은 번호 양식이다(크기 글은 개구부 크기)
        numbered = {m[0] for m in (_NUMBERED.match((t.text or "").strip()) for t in texts) if m}
        if 2 * len(numbered) >= len({g[0] for g in got}):
            return set()
        _mm_unit.update((g[0], unit_of[g[0]]) for g in got if g[0] in unit_of)
        _more.update(g[1] for g in got if g[1] not in WORDS | METER_WORDS)
    tags.extend(got)
    return {id(g[3]) for g in got}


# ---------------------------------------------------------------- 일람표 크기
def _side_labels(it):
    """칸 안에 '(외 측)'·'(내 측)' 글이 둘 다 있으면 [(글, 가운데 x)] 둘, 아니면 ()."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg:
        return ()
    said = {}
    for t in sh.texts:
        m = re.fullmatch(r"[<(\[]?([내외])측[>)\]]?", re.sub(r"\s", "", t.text or ""))
        if m and rg[0] <= t.cx <= rg[2] and rg[1] <= t.cy <= rg[3]:
            said[m[1]] = (t.text.strip(), t.cx)
    return tuple(said.values()) if len(said) == 2 else ()


def _two_figures(it, half, said):
    """안·밖 글마다 그 위아래에 값이 half 인 가로 치수가 따로 하나씩 있는가(두 그림의 치수)."""
    sh, rg = it.region_sheet, it.region
    spans = []
    for d in getattr(sh, "dims", None) or ():
        try:
            if d["o"] != "h" or abs(float(d["val"]) - half) > 2 or not (rg[0] <= d["tx"] <= rg[2] and rg[1] <= d["ty"] <= rg[3]):
                continue
            spans.append((min(d["span"]), max(d["span"])))
        except (KeyError, TypeError, ValueError):
            continue
    at = [{s for s in spans if s[0] <= x <= s[1]} for _, x in said]
    return any(a[1] <= b[0] + 1 or b[1] <= a[0] + 1 for a in at[0] for b in at[1])


_GLASS_ONE = re.compile(r"(?:THK|T)\s{0,2}\d{1,2}(?:\.\d+)?\s{0,2}[^+,/()\n]{0,12}?유리", re.I)
_PART_NOTE = re.compile(r"(?:FIX|F\.I\.X|고정)\s{0,2}창?\s{0,2}[:：][^\n]{0,60}유리", re.I)


def glass_mix(it):
    """유리가 한 이름이 아닌 크기부호 → 줄 이름, 아니면 None.
    ① 칸 그림에 '하부 FIX창 : … 접합복층유리' 처럼 일부만 다른 유리라는 글(그 자리 넓이는 도면에 치수가 없어 못 가른다)
    ② 사양 행이 종류가 다른 유리 둘을 더해 적음('로이복층유리 + 투명복층유리')."""
    from .derived import glass_label
    spec = " ".join(str(getattr(it, a, "") or "") for a in ("spec_text", "glass", "frame"))
    labs = []
    for m in _GLASS_ONE.finditer(spec):
        g = glass_label(m.group(0))
        if g and g not in labs:
            labs.append(g)
    note = ""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is not None and rg:
        for t in sh.texts:
            if rg[0] <= t.cx <= rg[2] and rg[1] <= t.cy <= rg[3] and _PART_NOTE.search(t.text or ""):
                g = glass_label(re.split(r"[:：]", t.text, 1)[1])
                if g not in labs:
                    note = t.text.strip()
                    break
    if note:
        return f"두께혼합({' + '.join(labs) or '사양 행 유리 미상'} / {note}, 두께별 면적 확인) 복층유리"
    if len(labs) > 1:
        return f"종류혼합({' + '.join(labs)}, 겹별 면적 확인) 복층유리"
    return None


_WRITTEN_PAIR = re.compile(r"(\d[\d,]*)\s*[Xx×*]\s*(\d[\d,]*)")
_WRITTEN_ONE = (re.compile(r"(?<![A-Za-z])[Ww]\s{0,2}[:=]\s{0,2}(\d[\d,]*)"),
                re.compile(r"(?<![A-Za-z])[Hh]\s{0,2}[:=]\s{0,2}(\d[\d,]*)"))
_NOT_SIZE = re.compile(r"(?:[SCF]\s{0,2}[/.]|창대|천장)\s{0,2}[WwHh]\s{0,2}[:=]\s{0,2}\d[\d,]*")   # S/H·C/H·창대H 는 창 크기가 아님


def _num(text):
    return int(text.replace(",", "") or 0)


def _written_values(it, attr):
    """이 칸에 글로 적힌 규격('가로 X 세로', '1300*1200', 'W:1300 H:1200')의 폭(또는 높이) 값들. 300 미만(틀·유리 치수)은 뺀다."""
    sh, region = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not region:
        return set()
    l, t, r, b = region
    i = 0 if attr == "width" else 1
    got = set()
    for u in getattr(sh, "texts", ()):
        if not (l <= u.cx <= r and t <= u.cy <= b):
            continue
        for m in _WRITTEN_PAIR.finditer(u.text or ""):
            if min(_num(m[1]), _num(m[2])) >= 300:
                got.add(_num(m[i + 1]))
        said = _NOT_SIZE.sub(" ", u.text or "") if _strict else u.text or ""
        got |= {_num(m[1]) for m in _WRITTEN_ONE[i].finditer(said) if _num(m[1]) >= 300}
    return got


def _has_pieces(it):
    """조각 규격이 붙는 창(폭·높이를 바꾸면 조각 합과 어긋남)."""
    if any(getattr(it, a, None) for a in ("pieces", "b68_pieces", "unfolded_blank")):
        return True
    try:
        from .pieces import piece_spec
        return piece_spec(it) is not None
    except Exception:
        return False


def _why_keep(it, attr, got, val):
    """부호 숫자로 덮지 않는 까닭. 덮어도 되면 None."""
    said = _written_values(it, attr)
    if said and (any(abs(got - v) <= 1 for v in said) or not any(abs(val - v) <= 1 for v in said)):
        return (f"칸에 글로 적힌 규격({' / '.join(f'{v:,}' for v in sorted(said))})이 있어 부호 숫자로 바꾸지 않음 "
                "(산출기준 3절: 글로 적힌 규격이 크기. 부호나 글이 잘못 적혔을 수 있음)")
    if _has_pieces(it):
        return "조각 규격이 있는 창이라 부호 숫자로 바꾸지 않음(조각 합과 어긋나지 않게)"
    return None


def _code_is_drawn(it, attr, got, val):
    """읽은 값 대신 쓸 값(없으면 None): 부호 숫자와 50 안인 치수 글이 칸에 있고, 읽은 값은 치수 글에 없을 때(합·측정값을 읽은 것)."""
    sh = getattr(it, "region_sheet", None)
    if sh is None or not getattr(it, "region", None):
        return val
    dims = list(_cell_dims(it)[0 if attr == "width" else 1])
    rg = it.region
    for t in getattr(sh, "texts", ()):      # 치수 객체가 아닌 숫자 글('53,000' 같은 합계 표기)
        m = re.fullmatch(r"\s*(\d{1,3}(?:,\d{3})+|\d{3,6})\s*", t.text or "")
        if m and rg[0] <= t.cx <= rg[2] and rg[1] <= t.cy <= rg[3]:
            dims.append(float(m[1].replace(",", "")))
    if any(abs(d - got) <= 1 for d in dims):
        return None
    near = [d for d in dims if abs(d - val) <= 50]
    return int(round(min(near, key=lambda d: abs(d - val)))) if near else None


def _other_cell(items):
    """읽은 크기가 부호 숫자와 다른데, 겹치는 칸을 쓰는 다른 크기부호의 읽은 크기와 똑같고 그 부호는 숫자가 맞으면
    옆 부호의 그림을 잘못 짝지은 것 → 읽은 값을 버린다(뒤에서 부호 숫자로 채우고 표시)."""
    def agrees(it, p):
        return it.width and it.height and abs(it.width - p[1]) <= 100 and abs(it.height - p[2]) <= 100

    def overlap(a, b):
        w = min(a[2], b[2]) - max(a[0], b[0])
        h = min(a[3], b[3]) - max(a[1], b[1])
        return w > 0 and h > 0 and w * h >= 0.5 * min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))

    rows = [(it, parse_code(it.code)) for it in items]
    rows = [(it, p) for it, p in rows if p and getattr(it, "region", None) and it.width and it.height]
    wrong = []
    for it, p in rows:
        if agrees(it, p) or not (abs(it.width - p[1]) > 100 and abs(it.height - p[2]) > 100
                                 or abs(it.width - p[1]) > 500):
            continue
        for other, q in rows:
            if (other is not it and getattr(other, "region_sheet", None) is getattr(it, "region_sheet", None)
                    and (other.width, other.height) == (it.width, it.height) and agrees(other, q)
                    and overlap(it.region, other.region)):
                wrong.append((it, other.code))
                break
    for it, code in wrong:
        it.notes.append(f"읽은 크기 {it.width:,}×{it.height:,} 은 옆 부호 {code} 의 그림과 같은 칸 — 칸 짝이 틀린 것으로 보고 버림, 확인")
        it.width = it.height = None
        if getattr(it, "pieces", None):
            it.pieces = None
        if _strict:          # 옆 부호 그림에서 만든 조각도 같이 버린다
            for a in ("b68_pieces", "unfolded_blank"):
                if getattr(it, a, None):
                    setattr(it, a, None)


def fill_sizes(items, tol=50, code_wins=False, code_tol=100, meter=False, dim_check=False):
    """크기부호 줄: 그림 치수가 없으면 부호 숫자, 다르면 표시. 유리가 한 이름이 아니면 it.size_glass.
    meter: 먼저 단위(미터/데시미터)를 칸 치수로 정한다. 돌려주는 값: 알릴 글 또는 ""."""
    items = list(items)
    said_unit = determine_unit(items) if meter else ""
    if meter:
        _other_cell(items)
    for it in items:
        p = parse_code(it.code)
        if not p:
            continue
        _, cw, ch = p
        # 안쪽·바깥쪽 그림을 나란히 그린 칸: 두 그림 폭의 합 = 부호 폭의 두 배 → 한 벌의 폭. 그림마다 그 치수가 있을 때만
        said = _side_labels(it) if it.width and abs(it.width / 2 - cw) <= tol else ()
        if said and _two_figures(it, it.width / 2, said):
            read, it.width = it.width, int(round(it.width / 2))
            names = tuple(n for n, _ in said)
            it.inout_pair = {"width": it.width, "read": read, "labels": names, "fixed": True}
            it.notes.append(f"{'·'.join(names)} 그림을 나란히 그린 칸(그림마다 {it.width:,} 치수): 읽힌 폭 {read:,} 은 두 그림의 합, "
                            f"창 한 벌의 폭 {it.width:,} — 확인")
        elif said:
            it.notes.append(f"안·밖 글이 있고 읽힌 폭 {it.width:,} 이 부호 폭의 두 배쯤이나 그림마다의 치수를 확인하지 못해 읽힌 폭 그대로 → 확인")
        it.size_from_code = set()
        for attr, val, word in (("width", cw, "폭"), ("height", ch, "높이")):
            got = getattr(it, attr)
            if not got:
                setattr(it, attr, val)
                it.size_from_code.add(attr)
                it.notes.append(f"{word} {val:,}: 그림 치수를 못 읽어 부호 숫자로 함 (확인)")
            elif code_wins and abs(got - val) > code_tol and not (attr == "width" and said):
                keep = _why_keep(it, attr, got, val)
                use = None if keep else _code_is_drawn(it, attr, got, val) if dim_check else val
                if keep:
                    it.notes.append(f"{word}: 읽은 치수 {got:,} 와 부호 숫자 {val:,} 가 크게 다름 — {keep} → {got:,} 그대로 둠, 확인")
                elif use is None:
                    it.notes.append(f"{word}: 그림 치수 {got:,} 와 부호 숫자 {val:,} 가 크게 다름 → 칸의 치수를 씀(부호 숫자가 칸 치수에 없거나 읽은 값이 치수 글임, 확인)")
                else:
                    # 앞 판독의 '… 사용 / 그대로 둠' 메모가 지금 값과 모순되지 않게 표시
                    old = (f"{got:,}", str(got))
                    it.notes = [f"(부호 숫자로 바꾸기 전 판독) {n}" if any(v in str(n) for v in old) and re.search("사용|그대로", str(n)) else n
                                for n in it.notes]
                    setattr(it, attr, use)
                    it.size_from_code.add(attr)
                    it.notes.append(f"{word} {use:,}: 부호 숫자 {val:,} 에 맞는 값으로 함 — 앞에 읽은 치수 {got:,} 은 다름, 확인")
            elif abs(got - val) > 1:
                it.notes.append(f"{word}: 그림 치수 {got:,} 와 부호 숫자 {val:,} 가 다름 → 그림 치수를 씀 (확인)")
        try:
            mix = glass_mix(it)
        except Exception:
            mix = None
        if mix:
            it.size_glass = mix
            it.notes.append(f"유리가 한 종류가 아님 → '{mix}' 줄에 창 전체를 둠(종류별 면적은 나누지 않음, 확인)")
    return said_unit


# ---------------------------------------------------------------- 평면도 표기 ↔ 일람표 표기
def links(plan_codes, items):
    """일람표에 없는 평면도 크기부호 → (이음 {평면도 부호: (일람표 부호, 근거)}, 후보 {평면도 부호: 일람표 부호}).
    잇는 것(수량을 더하는 것)은 일람표 그림에서 읽은 치수가 평면도 부호의 크기와 같고, 서로 하나씩이며,
    그 일람표 부호가 평면도에 따로 없을 때만. 한 변이 50mm 안 다른 것은 후보로만 적는다."""
    by = {it.code: it for it in items if parse_code(it.code)}
    exact, near = {}, {}
    for c in sorted(plan_codes):
        p = parse_code(c)
        if not p or c in by:
            continue
        typ, w, h = p
        same = [it for it in by.values() if parse_code(it.code)[0] == typ and it.width and it.height]
        drawn = [it for it in same if not getattr(it, "size_from_code", None) and abs(it.width - w) <= 10 and abs(it.height - h) <= 10]
        if len(drawn) == 1 and drawn[0].code not in plan_codes:
            exact[c] = drawn[0].code
            continue
        cand = [it for it in same if any((x == w and abs(y - h) <= 50) or (y == h and abs(x - w) <= 50)
                                         for x, y in [parse_code(it.code)[1:]])]
        cand = drawn or cand
        if len(cand) == 1:
            near[c] = cand[0].code
    out = {c: (t, "일람표 그림 치수가 평면도 부호의 크기와 같음") for c, t in exact.items() if list(exact.values()).count(t) == 1}
    near.update({c: t for c, t in exact.items() if c not in out})
    return out, near


# ---------------------------------------------------------------- 단위세대 × 세대수
# 아래 정규식은 모두 빈칸을 없앤 글에 쓴다(빈칸 수량자를 두지 않아 긴 글에도 느려지지 않는다)
_AREA = r"(?:㎡|m2|M2|m²)"
_DONG = r"(\d*[A-Z]|\d+|(?<![가-힣])[가나다라](?=동(?![가-힣])))"      # 101 · A · 101A · 가
_TYPE = r"([A-Z](?:-?\d)?)"
_UNIT_TITLE = re.compile(rf"(?<![\d.])(\d{{2,3}}){_AREA}(?:형)?\(?{_TYPE}?(?![A-Za-z0-9'’\-])")
_UNIT_LABEL = re.compile(rf"^(\d{{2,3}}){_AREA}(?:형)?\(?{_TYPE}?\)?(?:형|타입|TYPE)?$")
_ODD_LABEL = re.compile(rf"(?<![\d.])\d{{2,3}}{_AREA}(?:형)?[\(\[]?[A-Z](?![a-z])|(?<![\d.])\d{{2,3}}(?:㎡|m²)(?:형|타입|TYPE)"
                        rf"|(?<![A-Za-z])[A-Z]\(\d{{2,3}}{_AREA}\)|^\d{{2,3}}[A-Z](?:-?\d)?(?:타입|TYPE|형)"
                        rf"|(?<![\d.])\d{{2,3}}\.\d+{_AREA}(?:형)?[\(\[]?[A-Z](?![a-z])|^\d{{2,3}}[A-Z](?:-?\d)?$")
_ODD_MORE = re.compile(rf"(?<![\d.])\d{{2,3}}{_AREA}(?:형)?-[A-Z](?![a-z])|^\d{{2,3}}[A-Z](?:-?\d)?['’′]$")
_LEAD_LABEL = re.compile(rf"^\d{{2,3}}(?:\.\d+)?{_AREA}(?:형)?[\(\[\-]?[A-Z](?![a-z])")
_MAISONETTE = re.compile(r"(?:복층|상층|하층)(?:형|세대|평면|타입)|(?:세대|타입|TYPE).{0,4}(?:복층|상층|하층)(?!유리)|\((?:복층|상층|하층)\)|^복층$|DUPLEX|듀플렉스|메조넷", re.I)
# '총 300세대 미만' 같은 법규 기준, '101동 세대수'·'임대세대수' 같은 부분 수는 전체 세대수가 아니다
_TOTAL = re.compile(r"(?:총(?:세대수?)?[:：]?(\d{1,4})세대|(?<!동)(?<!임대)(?<!분양)세대수[:：]?(?:총)?(\d{1,4})세대)(?!미만|이상|이하|초과)")


def _bare(text):
    return re.sub(r"\s+", "", text or "")


def _is_unit_title(title):
    t = title or ""
    return bool(re.search(r"(?:단위\s{0,3})?세대.*평면|평면.*단위\s{0,3}세대", t)) and not re.search(r"단면|천장|천정|가구|마감|전개|전기|설비|소방|배관|\d\s{0,3}층", t)


def unit_title_key(title):
    """'84㎡A형 단위세대 평면도' → '84A'. 단위세대 평면도 제목이 아니거나 타입을 하나로 못 읽으면 None."""
    if not _is_unit_title(title):
        return None
    t = _bare(title)
    if "대칭" in t or _strict and re.search(r"[A-Z](?:-?\d)?[′″*]", t):
        return None
    for m in _UNIT_TITLE.finditer(t):      # '84㎡ A/A''·'A, B'·'84㎡(A')' 처럼 타입이 더 이어지면 하나로 읽지 않음
        rest = re.sub(r"^(?:형|타입|TYPE|\))+", "", t[m.end():])
        if _strict:          # 'A형(확장형)/B형' 의 괄호 한글을 건너뛰고 이어지는 타입을 본다
            rest = re.sub(r"^(?:형|타입|TYPE|\)|\([가-힣]{0,12}\))+", "", rest)
        if re.match(r"[,/·&+~|｜、]|\([A-Z]|(?:및|와|과|또는)\d{0,3}[A-Z]|[A-Z]", rest):
            return None
    got = {f"{m[1]}{m[2] or ''}" for m in _UNIT_TITLE.finditer(t)}
    return got.pop() if len(got) == 1 and len(re.findall(rf"\d{{2,3}}{_AREA}", t)) == 1 else None


def _variants(name):
    t = _bare(name)
    off = r"비확장|미확장|확장전|확장제외|확장안[함한]" + (r"|확장(?:미적용|없음|불가)" if _strict else "")
    basic = bool(re.search(off + r"|기본형", t))
    return basic, "확장" in re.sub(off, "", t)


def variant_of(name):
    basic, wide = _variants(name)
    if basic and wide:
        return ""
    return "기본형" if basic else "확장형" if wide else ""


def borrow_titles(frames, titles):
    """제목이 비어 있는 도곽(표제란이 도곽 밖으로 밀린 장) → 오른쪽·아래 가까이의 단위세대 평면도 제목(y 는 아래로 커진다).
    titles: {파일: [(제목, x, y)]}. 반환: {id(도곽): 제목}. 후보가 하나이고 다른 도곽이 같은 제목을 빌리지 않을 때만."""
    out, who = {}, defaultdict(list)
    for f in frames:
        if (f.title or "").strip() or not getattr(f, "bounds", None):
            continue
        x0, y0, x1, y1 = f.bounds
        w, h = x1 - x0, y1 - y0
        near = {t for t, x, y in titles.get(getattr(f, "file", ""), ()) if 0 <= x - x0 <= 1.5 * w and 0 <= y - y0 <= 2 * h
                and not any(g is not f and getattr(g, "file", "") == f.file and unit_title_key(g.title) == unit_title_key(t)
                            for g in frames)}
        if len({unit_title_key(t) for t in near}) == 1:
            out[id(f)] = sorted(near)[0]
            who[(f.file, unit_title_key(out[id(f)]))].append(id(f))
    for ids in who.values():
        if len(ids) > 1:
            for i in ids:
                del out[i]
    return out


def _floor_no(fl):
    m = re.fullmatch(r"(\d+)F|B(\d+)", fl)
    return None if not m else int(m[1]) if m[1] else 1 - int(m[2])


_MANY_DONG = re.compile(r"외\s?\d{1,2}\s?개?\s?동|(?<![가-힣])[전각]\s?동(?![가-힣])"
                        r"|(?<![가-힣])[가-힣]동\s?[,·~&、]\s?[가-힣]동(?![가-힣])")
_DONG_FILES = re.compile(r"(?<!\d)\d{1,4}\s?동?\s?[~·,&]\s?\d{1,4}\s?동")
_COPY_PLAN = re.compile(r"창호|방화(?!동)|피난|편의|단열")      # 같은 동의 평면을 다시 그린 도면의 이름


def _is_copy(fs):
    return bool(_COPY_PLAN.search(getattr(fs[0], "file", "") or "")) or all(_COPY_PLAN.search(f.title or "") for f in fs)


def _dongs(seen):
    return {d for d, _ in seen}


def _sheet_floors(f, floors_from_title):
    """제목 → ([(동, 층)], 까닭). 동·층을 하나로 못 읽으면 까닭."""
    title = f.title or ""
    if re.search(r"(?:[\dA-Z]|(?<![가-힣])[가나다라])\s{0,3}(?:동|단지)?\s{0,3}[·,~\-&、]\s{0,3}(?:\d{0,4}[A-Z]|\d{1,4}|[가나다라])\s{0,3}(?:동|단지)", title):
        return [], "동 여럿이 묶여 적혀 동마다의 층을 정할 수 없음"
    # 파일 이름의 '101~103동' 은 제목의 층 글마다 동이 적혀 있으면 보지 않는다(제목이 그 장의 동을 말한다)
    titled = all(re.search(_DONG + r"\s{0,3}동", p) for p in re.split(r"/|,", title) if floors_from_title(p))
    if _strict and (_MANY_DONG.search(title) or not titled and _DONG_FILES.search(getattr(f, "file", "") or "")):
        return [], "제목·파일 이름이 여러 동을 말해 동마다의 층을 정할 수 없음"
    in_file = re.search(_DONG + r"\s{0,3}동", getattr(f, "file", "") or "")
    named, floors, parts = [], [], re.split(r"/|,(?=\s{0,3}(?:\d*[A-Z]|\d+)\s{0,3}동)", title)
    for part in parts:
        d = re.findall(_DONG + r"\s{0,3}동", part)
        fl = floors_from_title(part)
        if len(d) > 1 or (len(parts) > 1 and d and not fl):
            return [], "동마다의 층을 정할 수 없음"
        dong = d[0] if d else in_file[1] if in_file else ""
        floors += [(dong, x) for x in fl]
        named += [dong] if fl else []
    if _strict and len(set(named)) < len(named):      # '101동 2층 / 101동 3~10층' 한 장에 그림 둘
        return [], "한 장에 같은 동의 층 그림이 둘 이상이라 그림마다의 층을 나눌 수 없음"
    return floors, ""


def _labels_of(f):
    out = []
    for x in f.texts:
        m = _UNIT_LABEL.match(_bare(x.text)[:40])
        if m:
            out.append((f"{m[1]}{m[2] or ''}", x))
    return out


def _too_close(found):
    """세대 표기 둘이 글자 높이의 5배 안에 있으면(범례·표·겹친 글) 그 글."""
    at = [(k, x.cx, x.cy, abs(x.y1 - x.y0)) for k, x in found if getattr(x, "cx", None) is not None]
    for i, (k, x, y, h) in enumerate(at):
        for k2, x2, y2, h2 in at[i + 1:]:
            if abs(x - x2) <= 5 * max(h, h2) and abs(y - y2) <= 5 * max(h, h2):
                return f"{k}·{k2}"
    return ""


def _file_count(fs, floors_from_title):
    """한 파일의 각층 평면도 → (세대수, 덮은 (동,층), 까닭). 세대 표기가 층 있는 장에 없으면 (None, None, "")."""
    info = []
    for f in fs:
        floors, bad = _sheet_floors(f, floors_from_title)
        info.append((f, floors, bad, _labels_of(f)))
    if not any(found and (floors or bad) for _, floors, bad, found in info):
        return None, None, ""
    total, seen, labeled, where = Counter(), set(), set(), defaultdict(list)
    for f, floors, bad, found in info:
        name = f"'{f.title}'"
        if not found:
            continue
        if bad or not floors:
            return None, None, f"{name} 의 층수를 하나로 정할 수 없음({bad or '제목에 층이 없음'})"
        sizes = Counter(d for d, fl in floors if fl != "RF")
        if not sizes or len(set(sizes.values())) != 1:
            return None, None, f"{name} 의 층수를 하나로 정할 수 없음"
        if len(sizes) > 1:
            for d in sizes:
                if not any(re.fullmatch(rf"{d or 0}동(?:지상|지하|\d)[^/]{{0,12}}층", _bare(x.text)) for x in f.texts):
                    return None, None, f"{name} 는 동이 둘 이상인데 동마다의 그림 제목이 없어 두 동 공용 그림인지 알 수 없음"
            caps = [(d, x) for d in sizes for x in f.texts
                    if re.fullmatch(rf"{d or 0}동(?:지상|지하|\d)[^/]{{0,12}}층", _bare(x.text))]
            # 두 동의 제목이 글자 높이의 3배 안에 나란히 있으면 한 그림에 제목 두 줄(공용 그림)일 수 있다
            for i, (d1, a) in enumerate(caps):
                for d2, b in caps[i + 1:]:
                    if d1 != d2 and getattr(a, "cx", None) is not None and getattr(b, "cx", None) is not None \
                            and max(abs(a.cx - b.cx), abs(a.cy - b.cy)) <= 3 * max(abs(a.y1 - a.y0), abs(b.y1 - b.y0)):
                        return None, None, f"{name} 의 두 동 그림 제목이 바로 붙어 있어 한 그림을 같이 쓰는 것일 수 있음"
        hs = [abs(x.y1 - x.y0) for _, x in found if getattr(x, "y1", None) is not None]
        if hs and max(hs) > 1.2 * min(hs):
            return None, None, f"{name} 의 세대 표기 글자 크기가 서로 다름(범례·키플랜 글이 섞였을 수 있음)"
        close = _too_close(found)
        if close:
            return None, None, f"{name} 에 세대 표기 {close} 가 바로 붙어 있음(범례·표·중복 글일 수 있음)"
        here = {p for p in floors if p[1] != "RF"}
        if seen & here:
            return None, None, f"{name} 의 층이 다른 장과 겹침"
        seen |= here
        labeled |= here
        n = next(iter(sizes.values()))
        cnt = Counter(k for k, _ in found)
        for k, v in cnt.items():
            total[k] += v * n
            where[(sorted(here)[0][0] if _strict and here else "", k)].append((v, tuple(sorted(here))))
    top = {}
    for d, fl in labeled:
        if _floor_no(fl) is not None:
            top[d] = max(top.get(d, -99), _floor_no(fl))
    for f, floors, bad, found in info:
        if not found and any(fl != "RF" and _floor_no(fl) is not None and d in top and _floor_no(fl) > top[d] for d, fl in floors) \
                and (_strict or not any(p in seen for p in floors)):
            return None, None, f"'{f.title}' 는 세대 표기가 있는 층보다 위인데 세대 표기를 못 읽음"
    by_dong = defaultdict(set)
    for d, fl in labeled:
        if _floor_no(fl) is not None:
            by_dong[d].add(_floor_no(fl))
    for d, nos in by_dong.items():
        gap = sorted(set(range(min(nos), max(nos) + 1)) - nos)
        if gap:
            return None, None, f"{d + '동 ' if d else ''}세대 표기가 있는 층 사이에 빠진 층이 있음({', '.join(str(g) for g in gap[:4])}층) — 평면도가 빠졌을 수 있음"
    for (_, k), ws in where.items():
        if len(ws) == 2 and all((v == ws[0][0] if _strict else v == 1) and len(here) == 1 for v, here in ws):
            (d1, a), (d2, b) = sorted((w[1][0] for w in ws), key=lambda p: (p[0], _floor_no(p[1]) or 0))
            if d1 == d2 and _floor_no(a) is not None and _floor_no(b) == _floor_no(a) + 1 == max(by_dong[d1]):
                return None, None, f"타입 {k} 가 맨 위 두 층에 하나씩만 있음(복층 한 세대인지 두 세대인지 알 수 없음)"
    return dict(total), frozenset(seen), ""


def _odd_texts(fs, floors_from_title):
    """층 있는 장에 읽는 꼴이 아닌 세대형 글·복층을 말하는 글이 있으면 까닭(다른 파일과 같아도 봐주지 않는다)."""
    for f in fs:
        floors, _ = _sheet_floors(f, floors_from_title)
        if not floors:
            continue
        name = f"'{f.title}'"
        if _MAISONETTE.search(_bare(f.title)):
            return f"{name} 가 복층 평면"
        for x in f.texts:
            t = _bare(x.text)[:40]
            if _MAISONETTE.search(t) or _strict and re.fullmatch(r"상층|하층", t):
                return f"복층 세대를 말하는 글('{t[:20]}')이 있음 — 두 층을 한 세대로 봐야 할 수 있음"
            skip = r"평면|산출|단면" + ("" if _strict and _LEAD_LABEL.match(t) else "|면적")      # '84㎡B 전용면적 …' 은 세대 표기
            if not _UNIT_LABEL.match(t) and (_ODD_LABEL.search(t) or _strict and _ODD_MORE.search(t)) and not re.search(skip, t):
                return f"{name} 에 읽는 꼴이 아닌 세대형 글('{t[:20]}')이 있음(대칭·번호 타입일 수 있음)"
    return ""


def _signatures(fs, floors_from_title):
    """세대 표기가 있는 장마다 (층, 타입별 개수)."""
    out = set()
    for f in fs:
        found = _labels_of(f)
        if not found:
            continue
        floors, _ = _sheet_floors(f, floors_from_title)
        out.add((tuple(sorted(floors)), tuple(sorted(Counter(k for k, _ in found).items()))))
    return out


def households(plan_frames, keys, floors_from_title, all_frames=()):
    """각층 평면도의 세대형 표기 × 층수 → ({타입: 세대수}, 근거 글) 또는 (None, 까닭).
    조금이라도 달리 볼 여지가 있으면 비운다. all_frames 에 '총 N세대' 글이 있으면 그 수와도 맞아야 한다."""
    by_file = defaultdict(list)
    for f in plan_frames:
        by_file[getattr(f, "file", "")].append(f)
    good, fail = [], []
    for fn, fs in by_file.items():
        odd = _odd_texts(fs, floors_from_title)
        if odd:
            return None, odd
        total, seen, why = _file_count(fs, floors_from_title)
        if not why and total is None:
            continue
        if not why and set(total) != set(keys):
            diff = sorted(set(total) ^ set(keys))
            why = f"평면도의 세대형 표기와 단위세대 평면도 타입이 안 맞음({', '.join(diff[:6])})"
        if why:
            fail.append((fs, why))
        else:
            good.append((total, seen, _signatures(fs, floors_from_title), _is_copy(fs)))
    # 못 센 파일은 그 장들이 모두 다 센 파일의 장과 층·타입별 개수까지 같을 때만(창호평면도가 각층 평면도의 일부를 다시 그린 것) 넘어간다
    for fs, why in fail:
        sigs = _signatures(fs, floors_from_title)
        if not (good and sigs and sigs <= set().union(*(g[2] for g in good))):
            return None, why
        # 창호평면도 같은 다시 그린 도면임이 이름·제목으로 확인될 때만(아니면 층수가 낮은 다른 동일 수 있다)
        if _strict and not any(_is_copy(fs) != g[3] and sigs <= g[2] for g in good):
            return None, why
    if not good:
        return None, "각층 평면도에서 세대형 표기를 찾지 못함"
    if any(g[:2] != good[0][:2] for g in good):
        return None, "평면도 파일마다 세대수나 층이 다름(동별 파일인지 사본인지 알 수 없음)"
    if _strict:
        # 모두 다시 그린 도면(창호·단열평면도)이어도 동이 적혀 있고 같으면 사본으로 본다
        full = sum(not g[3] for g in good)
        if len(good) > 1 and (full > 1 or not full and "" in _dongs(good[0][1])
                              or any(_dongs(g[1]) != _dongs(good[0][1]) for g in good)):
            return None, "내용이 같은 평면도 파일이 둘 이상인데 같은 동의 두 벌인지(창호평면도 등) 이름·제목으로 확인되지 않음 — 동별 파일일 수 있음"
        counted = set().union(*(_dongs(g[1]) for g in good))
        other = sorted({d for f in plan_frames for d, fl in _sheet_floors(f, floors_from_title)[0]
                        if d and d not in counted and (_floor_no(fl) or 0) >= 2 and fl != "RF"})
        if other:
            return None, f"{', '.join(other[:4])}동의 층 평면도는 있는데 세대 표기를 못 읽음 — 그 동이 빠졌을 수 있음"
    n = sum(good[0][0].values())
    basis = f"각층 평면도의 세대형 표기 × 층수 = {n}세대" + (f"(평면도 파일 {len(good)}개가 같음)" if len(good) > 1 else "")
    said = set()
    for f in all_frames:
        for x in f.texts:
            for m in _TOTAL.finditer(_bare(x.text)[:None if _strict else 80]):
                said.add(int(m[1] or m[2]))
    if said and said != {n}:      # 총계와 동별·타입별 수가 함께 적혀 있으면 어느 것이 전체인지 모른다
        return None, f"각층 평면도로 센 {n}세대가 도면에 적힌 세대수({', '.join(map(str, sorted(said)))}세대)와 다름"
    return good[0][0], basis + (f", 도면에 적힌 총 {n}세대와 같음" if said else "")


def quantities(units, hh):
    """units: {변형: {타입: {부호: 개수}}} → {부호: {변형: 합}}. 타입이 다 없는 변형은 None 을 돌려 전체를 포기한다."""
    if any(set(v) != set(hh) for v in units.values()):
        return None
    out = defaultdict(dict)
    codes = {c for v in units.values() for cnt in v.values() for c in cnt}
    for name, v in units.items():
        for c in codes:
            out[c][name] = sum(cnt.get(c, 0) * hh[k] for k, cnt in v.items())
    return dict(out)


_CAPTIONS = (re.compile(r"[<\[(]?(?:기본형|비확장형?|미확장형?)(?:평면도?)?[>\])]?"),
             re.compile(r"[<\[(]?(?:발코니)?확장형(?:평면도?)?[>\])]?"))
_FLOOR_CAPTION = re.compile(r"[<\[(]?(?:복층(?:(?:상층|하층)부?)?|(?:상층|하층)부?)(?:평면도?)?[>\])]?")


def floor_hits(size_units, plan_counts, code):
    """code 로 이어진 단위평면도 표기(links)가 층 평면도에 찍힌 곳 수."""
    if not _strict:
        return 0
    return sum(sum(plan_counts.get(a, {}).values()) for a, v in ((size_units or {}).get("links") or {}).items() if v[0] == code and a != code)


def cross_type_move(code):
    """종류 글이 다른 부호를 수량까지 옮겨도 되는가. PW/AW 는 다른 창일 수 있어 후보로만 알린다(SDD/SSD 는 도면 확인됨)."""
    return not (_strict and type_of(code) in ("PW", "AW"))


def tall(code, per=None):
    """층을 여럿 꿰는 긴 창(부호 높이 6m 이상) — 층마다 찍힌 수를 더하면 층 배수가 붙는다.
    per: 평면도 {층: 수}. 한 층에만 찍혔으면 배수가 붙지 않으므로 긴 창이어도 그대로 센다."""
    if per is not None and sum(1 for n in per.values() if n) < 2:
        return False
    p = parse_code(code)
    return bool(p and p[2] >= 6000)


def collect(frames, kinds, items, unit_tags, floors_from_title, titles):
    """단위세대 평면도에서 크기부호를 모아 수량을 낸다. unit_tags(도곽) → 부호 목록.
    반환: None(할 것 없음) 또는 {"qty": {부호: (수량, 근거)}, "codes": 부호 집합, "frames": 쓴 도곽, "notes": [...], "links": {...}}"""
    if not any(parse_code(it.code) for it in items):
        return None
    sched = {id(f) for f in kinds["schedule"]}
    rest = [f for f in frames if id(f) not in sched]
    borrowed = borrow_titles(rest, titles)
    units, used, notes, broken, codes, rename = defaultdict(dict), [], [], [], set(), []
    empty = []
    for f in rest:
        own = unit_title_key(f.title)
        title = f.title if own else borrowed.get(id(f))
        key = unit_title_key(title)
        unit_like = _is_unit_title(f.title)
        in_unit_file = bool(titles.get(getattr(f, "file", ""))) and not floors_from_title(f.title)
        if not (key or unit_like or in_unit_file):
            continue
        cnt = Counter(c for c in unit_tags(f) if parse_code(c))
        codes |= set(cnt)
        if not key:
            if cnt:
                broken.append(f"도곽 {f.index} '{f.title}' 의 타입을 하나로 읽지 못함(크기부호 {sum(cnt.values())}곳)")
            elif unit_like:
                empty.append(f"도곽 {f.index} '{f.title}'")
            continue
        if _MAISONETTE.search(_bare(title)):
            broken.append(f"'{title}' 는 복층 평면")
        if all(_variants(title)):
            broken.append(f"'{title}' 는 기본형·확장형을 한 장에 함께 그림(부호를 둘로 가르지 못함)")
        if _strict:          # 제목이 아니라 도곽 안 글로 두 평면을 나눈 장
            said = [_bare(x.text)[:20] for x in getattr(f, "texts", ())]
            # 제목이 이미 한쪽(기본형·확장형)을 말하면 '평면' 없는 낱말만의 글은 표 머리글이다
            if all(any(p.fullmatch(t) and ("평면" in t or not variant_of(title)) for t in said) for p in _CAPTIONS):
                broken.append(f"'{title}' 안에 기본형·확장형 글이 함께 있음(부호를 둘로 가르지 못함)")
            if any(_FLOOR_CAPTION.fullmatch(t) for t in said):
                broken.append(f"'{title}' 안에 상층·하층(복층) 그림 글이 있음")
        if not cnt:
            empty.append(f"'{title}'(도곽 {f.index})")
            continue
        name = variant_of(title) or variant_of(getattr(f, "file", ""))
        if key in units[name] and units[name][key] != cnt:
            broken.append(f"단위세대 평면도 {key} {name} 가 두 장이고 내용이 다름")
        units[name][key] = cnt
        used.append(f)
        if id(f) in borrowed:
            rename.append((f, title))
    if not codes:
        return None
    if empty:
        broken.append(f"크기부호를 하나도 못 읽은 단위세대 평면도가 있음: {', '.join(empty[:4])}")

    def give_up(why, shown):
        notes.append(f"크기부호 세대 수량을 내지 않음: {why}")
        qty = {c: (None, f"수량 확인 필요: 세대 평면도에 있으나 세대수를 정할 수 없음({why})") for c in shown}
        return {"qty": qty, "codes": set(shown), "frames": used, "links": {}, "notes": notes}

    for f, title in rename:
        f.title = title          # 뒤의 도면 장 점검이 '제목 없는 장' 으로 알리지 않게
        notes.append(f"제목 없는 도곽 {f.index} 는 옆의 글 '{title}' 를 제목으로 봄 (확인)")
    if broken:
        return give_up("; ".join(dict.fromkeys(broken)), codes)
    link, near = links(codes, items)
    for v in units.values():
        for k, cnt in v.items():
            new = Counter()
            for c, n in cnt.items():
                new[link.get(c, (c,))[0]] += n
            v[k] = new
    keys = set().union(*[set(v) for v in units.values()])
    unit_ids = {id(f) for f in used}
    hh, why = households([f for f in kinds["plan"] + kinds["tagplan"] if id(f) not in unit_ids], keys, floors_from_title, frames)
    shown = {link.get(c, (c,))[0] for c in codes}
    q = quantities(units, hh) if hh else None
    if q is None:
        res = give_up(why if not hh else "기본형·확장형의 타입 목록이 다름", shown)
        res["links"] = link
        return res
    res = {"qty": {}, "codes": shown, "frames": used, "links": link, "notes": notes}
    notes.append("크기부호 세대 수량: 단위세대 평면도의 부호 × 타입별 세대수. 세대수는 " + why + " — "
                 + ", ".join(f"{k} {hh[k]}" for k in sorted(hh)) + " (확인)")
    for c, per in q.items():
        vals = set(per.values())
        if len(vals) == 1:
            n = next(iter(vals))
            res["qty"][c] = (n, f"세대 평면도 부호 × 세대수 = {n}개"
                             + (f" ({'·'.join(sorted(per))} 같음)" if len(per) > 1 else "") + " (확인 필요)")
        else:
            txt = " / ".join(f"{k or '구분 없음'} {v}" for k, v in sorted(per.items()))
            res["qty"][c] = (None, f"수량 확인 필요: 기본형·확장형이 다름 ({txt}개) → 정하지 않음")
    for a, (b, w) in sorted(link.items()):
        if b in res["qty"]:
            n, basis = res["qty"][b]
            res["qty"][b] = (n, f"{basis}; 평면도 표기 {a} 를 같은 부호로 보임({w}), 확인")
    for a, b in sorted(near.items()):
        say = f"평면도 표기 {a} 와 일람표 {b} 는 같은 창일 수 있음(크기가 조금 다름) — 수량을 더하지 않음, 확인"
        notes.append(say)
        if a in res["qty"]:
            n, basis = res["qty"][a]
            res["qty"][a] = (n, f"{basis}; {say}")
    res["near"] = near
    return res


def notices(items, qty_of, excluded):
    """확인사항·파생물량에 적을 글. qty_of(it) → 채택 수량, excluded: 유리에서 빼는 종류(rules 유리.제외종류)."""
    out, mixed, lost = [], [], defaultdict(list)
    for it in items:
        if not parse_code(it.code) or not hasattr(it, "size_from_code"):      # fill_sizes 를 거친 것만(스위치를 끄면 없음)
            continue
        q = qty_of(it)
        area = (it.width or 0) * (it.height or 0) * (q or 0) / 1e6
        spec = " ".join(str(getattr(it, a, "") or "") for a in ("spec_text", "glass", "frame"))
        if it.type in excluded and "유리" in spec:
            lost[it.type].append((it.code, q, area))
        elif getattr(it, "size_glass", None):
            mixed.append((it.code, q, area))
    if mixed:
        out.append(f"크기부호 유리 섞임: {len(mixed)}부호는 한 창에 종류가 다른 유리가 있어 '두께혼합·종류혼합' 줄에 두고 종류별 면적을 나누지 않음"
                   f"(일부만 다른 유리인 곳은 도면에서 그 넓이를 재야 함): " + ", ".join(c for c, _, _ in mixed))
    for typ, rows in sorted(lost.items()):
        have = [r for r in rows if r[1]]
        out.append(f"크기부호 유리 빠짐: {typ} {len(rows)}부호는 일람표에 유리가 적혀 있으나 '{typ}'(문) 분류라 유리·유리주위코킹·창호주위코킹·충전이 "
                   f"모두 빈칸(합계에 없음) — 수량이 정해진 {len(have)}부호의 창 면적 {sum(r[2] for r in have):,.1f}㎡(유리 겹수는 곱하지 않음), "
                   f"수량 미정 {len(rows) - len(have)}부호. 직접 계산: " + ", ".join(r[0] for r in rows))
    return out


# ---------------------------------------------------------------- 평면도 ↔ 일람표의 종류 글 차이
_TYPE_PAIRS = ({"SDD", "SSD"}, {"PW", "AW"})


def cross_type_links(plan_counts, items):
    """평면도에만 있는 'SSD 5.84x3.2' 와 평면도에 없는 일람표 'SDD 5.84x3.2' (SDD/SSD·PW/AW, 숫자 같음)가
    서로 하나씩일 때만 {평면도 부호: 일람표 부호}."""
    codes = {it.code for it in items}
    loose = [c for c in codes if type_of(c) and not sum(plan_counts.get(c, {}).values())]
    out = {}
    for c in sorted(plan_counts):
        t = type_of(c)
        if not t or c in codes:
            continue
        got = [x for x in loose if same_numbers(x, c) and {t, type_of(x)} in _TYPE_PAIRS]
        if len(got) == 1:
            out[c] = got[0]
    return {c: x for c, x in out.items() if list(out.values()).count(x) == 1}


# ---------------------------------------------------------------- 세대수를 못 정하는 단위평면도
_SUB_UNIT = re.compile(r"^([A-Z](?:-?\d)?)(?:형|타입|TYPE)단위(?:세대)?평면도(?:\((단층|복층)\))?$")
_UNIT_FILE = re.compile(r"단위\s{0,3}(?:세대)?\s{0,3}평면")


def sub_caption(text):
    return bool(_SUB_UNIT.match(_bare(text)[:30]))


def _caption_below(f, frames):
    """제목 없는 도곽의 바로 아래(높이의 1/4 안, 폭 안)에 'D형 단위평면도(복층)' 글이 하나만 있고 어느 도곽 안도 아니면 그 글."""
    if (f.title or "").strip() or not getattr(f, "bounds", None):
        return None
    x0, y0, x1, y1 = f.bounds
    boxes = [g.bounds for g in frames if getattr(g, "file", "") == getattr(f, "file", "") and getattr(g, "bounds", None)]
    near = [(t, x, y) for t, x, y in getattr(f, "file_sub_titles", ())
            if x0 <= x <= x1 and 0 <= y - y1 <= 0.25 * (y1 - y0)
            and not any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in boxes)]
    return near[0] if len(near) == 1 else None


_PLAN_TYPE = re.compile(r"^([A-Z](?:-?\d)?)(?:타입|TYPE)$")


def loose_units(frames, floor_frames, items, plan_counts, unit_tags, floors_from_title):
    """'A형 단위평면도(단층)' 처럼 세대수를 정하지 못하는 단위평면도의 크기부호: 수량은 비우고 형별 개수를 적는다.
    층 평면도에도 찍힌 부호는 건드리지 않는다. 반환: None 또는 collect() 와 같은 꼴."""
    if not any(parse_code(it.code) for it in items):
        return None
    per, used, borrowed = defaultdict(Counter), [], []
    for f in frames:
        subs = []
        for x in f.texts:
            m = _SUB_UNIT.match(_bare(x.text)[:30])
            if m:
                subs.append((f"{m[1]}형" + (f"({m[2]})" if m[2] else ""), x))
        titled = _UNIT_FILE.search(f.title or "") and not floors_from_title(f.title)
        caption = None if subs else _caption_below(f, frames)
        if caption:
            m = _SUB_UNIT.match(_bare(caption[0])[:30])
            subs = [(f"{m[1]}형" + (f"({m[2]})" if m[2] else ""), SimpleNamespace(cx=caption[1], cy=caption[2], y0=0, y1=0))]
        # 제목을 못 찾아도 파일 이름이 단위평면도인 제목 없는 장의 부호는 형별 개수에서 빠뜨리지 않는다
        loose = not (f.title or "").strip() and _UNIT_FILE.search(getattr(f, "file", "") or "")
        if not (subs or titled or loose):
            continue
        tags = [t for t in unit_tags(f) if parse_code(t[0])]
        if not tags:
            continue
        used.append(f)
        if caption:
            borrowed.append((f, caption[0].strip()))
        apart = len(subs) > 1 and min(abs(a[1].cx - b[1].cx) for i, a in enumerate(subs) for b in subs[i + 1:]) > 0
        level = subs and max(x.cy for _, x in subs) - min(x.cy for _, x in subs) <= 3 * max(abs(x.y1 - x.y0) for _, x in subs)
        for t in tags:
            if len(subs) == 1:
                name = subs[0][0]
            elif apart and level:
                name = min(subs, key=lambda s: abs(s[1].cx - t[3].cx))[0]
            else:
                name = "·".join(sorted({n for n, _ in subs})) or f.title or f"제목 없는 도곽 {f.index}"
            per[t[0]][name] += 1
    if not per:
        return None
    seen = {}
    for f in floor_frames:
        if not floors_from_title(f.title):
            continue
        cnt = Counter(m[1] for m in (_PLAN_TYPE.match(_bare(x.text)[:20]) for x in f.texts) if m)
        if cnt:
            seen[f.title] = cnt
    floors = "; ".join(f"{t}: " + "·".join(f"{k} {v}" for k, v in sorted(c.items())) for t, c in list(seen.items())[:8])
    floors = f" (층 평면도의 타입 글 — {floors})" if floors else ""
    # 단위평면도가 일람표와 다른 숫자(그림 크기)로 적은 부호 → collect() 와 같은 이음 규칙
    link, _near = links(set(per), items)
    link = {a: v for a, v in link.items() if not sum(plan_counts.get(v[0], {}).values())}
    for a, (b, _w) in link.items():
        per[b].update(per.pop(a))
    qty = {}
    for c, byname in per.items():
        if sum(plan_counts.get(c, {}).values()):
            continue
        said = ", ".join(f"{k}에 {v}개" for k, v in sorted(byname.items()))
        qty[c] = (None, f"수량 확인 필요: 단위평면도 {said}, 세대수를 도면 글로 못 정함{floors}")
    if not qty:
        return None
    note = (f"크기부호 세대 수량을 내지 않음: 단위평면도에만 있는 {len(qty)}부호는 형별 개수만 적음(세대수를 도면 글로 못 정함){floors}. "
            "부호별 개수는 창호물량 메모 칸")
    said_links = [f"평면도 표기 {a} 는 일람표 {b} 로 봄(일람표 그림 치수가 같음), 확인" for a, (b, _w) in sorted(link.items())]
    for a, (b, _w) in link.items():
        if b in qty:
            qty[b] = (None, f"{qty[b][1]}; 평면도 표기 {a} 를 같은 부호로 보임, 확인")
    for f, title in borrowed:
        f.title = title          # collect() 와 같이, 뒤의 도면 장 점검이 '제목 없는 장' 으로 알리지 않게
        said_links.append(f"제목 없는 도곽 {f.index} 는 바로 아래의 글 '{title}' 를 제목으로 봄 (확인)")
    return {"qty": qty, "codes": set(qty), "frames": used, "links": link, "notes": [note] + said_links}


# ---------------------------------------------------------------- 못 읽은 부호 꼴 알림
def unread(frames_tags, ignore, pair_distance, enclosed, height, min_codes=3):
    """일람표 장에서 원·칸 안에 종류 낱말과 짝인 글이 있는데 부호로 못 읽은 것. frames_tags: [(도곽, find_tags 결과)].
    반환: 정렬한 '종류 글' 목록(서로 다른 것 min_codes 미만이면 빈 목록)."""
    miss = set()
    for f, tags in frames_tags:
        used = {id(x) for tg in tags for x in tg[3:5]}
        labels = [t for t in f.texts if t.angle == 0 and t.text in WORDS and t.text not in ignore and id(t) not in used]
        if not labels:
            continue
        cand = [u for u in f.texts if u.angle == 0 and id(u) not in used and not getattr(u, "dimension", False)
                and len(u.text or "") <= 10 and re.search(r"\d", u.text or "") and not re.fullmatch(r"\s*[\d,.]+\s*", u.text)]
        for t in labels:
            near = sorted((pair_distance(t, u, False), i, u) for i, u in enumerate(cand) if pair_distance(t, u, False) is not None)
            u = next((u for _, _, u in near if enclosed(f, t, u, height(t))), None)
            if u is not None:
                miss.add(f"{t.text} {u.text.strip()}")
    return sorted(miss) if len(miss) >= min_codes else []
