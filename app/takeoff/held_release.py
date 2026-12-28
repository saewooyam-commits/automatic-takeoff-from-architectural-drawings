"""v63 (1): v62 유리 판독이 보류한 자리에서만 부르는 판독 셋. 앞 판독의 조건식은 고치지 않는다.
하나라도 확인하지 못하거나 판독 안에서 오류가 나면(attempt) 그 부호만 v62 결과(보류·빈칸·글)를 그대로 둔다.
  beyond_header  공통 그림의 머리 글 범위 밖 변형 부호(Q현장 SSD-8E) — glass_review.prepare 에서 _shared 가 '머리의 부호 범위를 벗어남' 일 때만
  late_total     전체 치수선이 한쪽 끝에서 늦게 시작한 그림(Q현장 SSD-31) — glass_review._check_extent 에서 유리 범위 검산이 실패했을 때만.
                 결과는 ev.late 에 따로 두고, settle 이 문짝까지 확인된 때만 채택한다(문짝이 든 틀 전체 면적이 나오지 않게)
  whole_pair     틀 폭 전체가 두 짝 여닫이문(Q현장 SSD-17) — bigframe_doors.attach 에서 앞 두 판독이 '짝 폭 치수 글 없음' 으로 못 가른 때만
스위치 rules '자료추정'.'유리문'.'일람표보류풀기'. '유리범위검산'·'큰틀문짝' 이 둘 다 켜져 있을 때만 듣는다. 꺼지면 v62 와 같다."""
import copy
import re
from . import glass_review as G, known_words as KW

R_BEYOND = "머리의 부호 범위를 벗어남"          # glass_review._shared 의 글
NO_WIDTH = "짝 폭 치수 글 없음"                  # tempered_glass._leaf_dim 의 글
CAP = 10.0            # 전체 치수 어긋남의 임시 상한(mm). Q현장 SSD-31 한 곳(9.32)에서 나온 임시 값이고 일반 허용 오차라는 근거는 없다(rules '전체치수_어긋남_상한')
TOL = 3               # 같은 자리로 보는 여유(bigframe_doors.TOL 과 같음)
RAW = 0.5             # 창틀 선이 실제로 이어졌는지 볼 때 허용하는 틈(mm). 선 읽기(glass_review.JOIN)는 5mm 까지 이어 붙여 작은 틈이 안 보인다
EDGE = 45             # 열림 표시 끝과 안쪽 세로틀 사이의 상한(sashes 의 '꼭짓점_선거리_mm' 와 같은 값). Q현장 SSD-17 은 41.65·17.85


def _cfg(rules):
    return ((rules or {}).get("자료추정", {}) or {}).get("유리문", {}) or {}


def on(rules):
    """'일람표보류풀기' 와 그 바탕인 '유리범위검산'·'큰틀문짝' 이 모두 켜져 있는가. 바탕 하나를 끄면 v62 에서 그것을 끈 것과 같다."""
    from .bigframe_doors import on as big_on
    return bool(_cfg(rules).get("일람표보류풀기", False)) and G.extent_on(rules) and big_on(rules)


def cap(rules):
    return float(_cfg(rules).get("전체치수_어긋남_상한", CAP))


def attempt(ev, f, *a):
    """새 판독 f 하나를 부른다. 오류가 나면 None: 그 부호만 앞 버전 결과로 남고 실행은 이어진다(까닭은 ev.rel_err)."""
    try:
        return f(*a)
    except Exception as ex:
        ev.rel_err = _err(ex)
        return None


def _err(ex):
    return f"{type(ex).__name__}: {str(ex)[:80]}"


# ---------------------------------------------------------------- SSD-8E
def _lines(texts):
    """따로 놓인 글과, 같은 줄에서 가까이 붙은 글을 이은 줄('SSD-' + '08e' → 'SSD-08e'). 사이가 글자 높이의 0.3 배 안이면 붙이고 3배 안이면 빈칸으로 잇는다.
    혼자 놓인 이음표(물결·쉼표류) 글은 틈과 상관없이 양옆과 잇는다. 따로 놓인 글은 끝의 이음표를 떼고 본다(그 다음 글은 이은 줄에서 본다)."""
    ts = [v for v in texts if (v.text or "").strip()]
    out, row, y = [JOIN_END.sub("", v.text) for v in ts], [], None
    rows = []
    for v in sorted(ts, key=lambda v: v.cy):
        h = max(v.y1 - v.y0, 1)
        if y is None or v.cy - y > 0.5 * h:
            row = []
            rows.append(row)
            y = v.cy
        row.append(v)
    for row in rows:
        row.sort(key=lambda v: v.x0)
        s, last = "", None
        for v in row:
            h = max(v.y1 - v.y0, 1)
            gap = v.x0 - last.x1 if last else 0
            if last and gap > 3 * h and not (JOIN_ONLY.fullmatch(v.text) or JOIN_ONLY.fullmatch(last.text)):
                out.append(s)
                s = ""
            elif last and gap > 0.3 * h:
                s += " "
            s += v.text.strip()
            last = v
        out.append(s)
    return out


# 글을 앞에서부터 읽는 조각: 부호('SSD-08e', '08') / 접미사만('E') / 물결 / 쉼표류 / 빈칸 / 그 밖의 글자
PART = re.compile(r"(?:(?<![A-Z])(?P<name>[A-Z]+)\s*-?\s*)?(?<![\d.])0*(?P<num>\d+)\s?(?P<suf>[A-Z]?)(?![A-Z\d])"
                  r"|(?<![A-Z\d])(?P<only>[A-Z])(?![A-Z\d])|(?P<to>[~∼～〜])|(?P<list>[,/·、&+])|(?P<gap>\s+)|(?P<etc>.)", re.S)
JOIN_ONLY = re.compile(r"[\s~∼～〜,/·、&+]+")
JOIN_END = re.compile(r"^[\s~∼～〜,/·、&+]+|[\s~∼～〜,/·、&+]+$")


def names_code(text, key):
    """글이 그 부호(typ, 번호, 접미사)를 가리킬 수 있는가: 'SSD-08e', 'SSD-08e~SSD-08f', 'SSD-08d~08f'(범위 안), 'SSD-08e,f', 'SSD-08a~d, e', 부호 이름 없이 '08e'.
    쉼표류나 물결 뒤에서 생략한 이름·번호는 바로 앞 부호의 것이다. 앞에 다른 부호 이름이 붙은 것(FSD-08e)은 다른 부호다.
    같은 이름과 앞 번호(SSD 와 8)가 든 글은 처음부터 끝까지 부호·목록·범위로 읽힌 때만 '이 부호가 아님' 이다: 'SSD-08(D,E)', 'SSD-08D 형 E' 처럼 남는 글이 있거나
    'SSD-08a, b,', '~ SSD-08f' 처럼 이음표로 끝나거나 시작하면(나머지가 다른 줄에 있음) True. 한쪽이 빈 물결은 그쪽 끝을 모르는 범위로 본다('SSD-07 ~')."""
    typ, me = key[0].upper(), (key[1], key[2].upper())
    prev, op = None, ""                                       # 바로 앞 부호 (이름, 번호, 접미사) 와 그 뒤의 이음표
    # 같은 이름이 붙은 번호 사이의 붙임표는 물결로 읽는다('SSD-07 - SSD-09', 'SSD-07형 - SSD-09형')
    s = re.sub(rf"((?<![A-Z]){typ}\s*-?\s*\d+\D{{0,6}}?)[-–—](?=\s*{typ}\s*-?\s*\d)", r"\1~", (text or "").upper())
    mine = []                                                 # 같은 이름으로 읽은 번호
    parts = [m for m in PART.finditer(s) if not m["gap"]]
    left = bool(parts) and any(m["to"] or m["list"] for m in (parts[0], parts[-1]))  # 이음표로 끝나거나 시작하는가, 부호로 못 읽고 남은 글자가 있는가
    for m in parts:
        if m["to"] or m["list"]:
            op = (m["to"] and "~" or ",") if prev else ""
            continue
        if m["etc"] or m["only"] and not op:                  # 이음표 없이 떨어진 한 글자는 접미사가 아니다
            prev, op, left = None, "", True
            continue
        old = prev if op else None
        name = m["name"] or (old[0] if old else None)
        cur = (int(m["num"]) if m["num"] else old[1], m["suf"] or m["only"] or "")
        mine += [cur[0]] if name == typ else []
        # 부호 이름도 접미사도 없는 '8', '1~9' 는 부호가 아니다(층·개소). 'SSD-07~SSD-09' 처럼 이름이 있으면 접미사가 없어도 범위 안으로 본다
        if cur == me and (name == typ or name is None and cur[1]):
            return True
        if op == "~" and {old[0], name} <= {None, typ} and (name or old[2] or cur[1]):
            lo, hi = sorted((old[1:], cur))                   # 거꾸로 적은 범위('SSD-08F~SSD-08D')도
            if lo <= me <= (hi if hi[1] else (hi[0], "~")):   # 접미사 없이 끝난 범위('SSD-07~SSD-08')는 그 번호의 접미사 부호까지('~' 는 글자 'Z' 뒤)
                return True
        prev, op = (name, *cur), ""
    if left and mine and any(m["to"] for m in parts):
        mine += [0] * bool(parts[0]["to"]) + [10 ** 6] * bool(parts[-1]["to"])
        if min(mine) <= me[0] <= max(mine):                   # 물결이 든 글의 번호 사이에 앞 번호가 들어가는데 다 읽지 못했다
            return True
    return left and bool(re.search(rf"(?<![A-Z]){typ}", s)) and str(me[0]) in re.findall(r"(?<!\d)0*(\d+)", s)


def written_elsewhere(it, common, items, sheets=()):
    """공통 그림 밖(같은 장의 다른 칸, 다른 일람표 장)에 그 부호가 들어 있거나 들어 있을 수 있는 글(names_code). 있으면 그 글, 없으면 ''."""
    key, seen = G._key(it.code), set()
    for sh in [getattr(o, "region_sheet", None) for o in items] + list(sheets or ()):
        if sh is None or id(sh) in seen:
            continue
        seen.add(id(sh))
        here = [v for v in sh.texts or [] if not (sh is it.region_sheet and G._inside(v.cx, v.cy, common))]
        for t in _lines(here):
            if names_code(t, key):
                return t.strip()
    return ""


def beyond_header(base, it, ev, common, items, min_w, kinds, sheets=(), door_rows=None):
    """머리 글 범위 밖 부호를 같은 그림의 변형으로 볼 수 있는가. 볼 수 있으면 ev 를 채우고 '' , 아니면 까닭(ev 는 그대로).
    (1) 그 부호의 그림 칸이 따로 없음 (2) 공통 그림 밖 어디에도 그 부호를 가리킬 수 있는 글이 없음(모든 일람표 장. 앞 번호가 든 글은 끝까지 읽혀야 함)
    (3) 나머지는 _shared 그대로: 옆 표 전체 폭 하나, 그림 안 변형 폭 줄에 문이 아닌 열이 전부 있고 문 열에는 없음, 합 = 옆 표 폭,
        문짝·고정창 유리 기호, 같은 칸의 사양 행.
    (4) 공통 칸의 글과 이 부호의 도어일람표 줄(HAND TYPE·비고)이 아는 말뿐임(known_words). door_rows = None 이면 도어일람표가 없는 것."""
    from .bigframe_doors import doorlist_check
    if ev.reason != R_BEYOND:
        return "다른 까닭으로 보류"
    if tuple(it.region) != tuple(base.region):
        return "그 부호의 그림 칸이 따로 있음"
    key = G._key(it.code)
    other = written_elsewhere(it, common, items, sheets)
    if other:
        return f"그 부호가 다른 칸이나 다른 장에 또 적혀 있거나, 앞 번호가 든 글을 끝까지 읽지 못함('{other[:40]}')"
    trial = copy.copy(ev)
    trial.reason = ""
    G._shared(base, it, trial, key[2], min_w, kinds)
    if not trial.split or trial.reason:
        return trial.reason or "문짝을 가르지 못함"
    if door_rows is not None and not door_rows:
        return "도어일람표의 줄을 읽지 못함"
    pair = trial.split["leaves"] == 2
    bad = KW.cell(it, trial, pair) or KW.rows(doorlist_check(it.code, [], door_rows, 1)["rows"], pair)
    if bad:
        return bad
    ev.__dict__.update(trial.__dict__)
    return ""


# ---------------------------------------------------------------- SSD-31
def _end(sh, x, y, height):
    """치수 끝 x 의 창틀 세로선 (위, 아래): 그 자리(±3)의 선이거나, x 가 두 줄 세로틀의 한가운데일 때만. 아니면 None."""
    c = G._vcover(sh, x, y, y + height + 3000)
    if c and abs(c[1] - c[0] - height) <= 5:
        return c
    near = [(p, *q) for p, *_ in G.vruns(sh, x - G.MULLION, x + G.MULLION)
            if (q := G._vcover(sh, p, y, y + height + 3000, tol=1)) and abs(q[1] - q[0] - height) <= 5]
    lo, hi = max((n for n in near if n[0] < x), default=None), min((n for n in near if n[0] > x), default=None)
    if (lo and hi and hi[0] - lo[0] <= G.MULLION + G.WOBBLE and abs((lo[0] + hi[0]) / 2 - x) <= TOL
            and abs(lo[1] - hi[1]) <= 5 and abs(lo[2] - hi[2]) <= 5
            # 두 세로선 사이에서 위·아래 창틀 가로선이 끊기지 않아야 한 세로틀이다(끊기면 두 틀 사이의 실제 틈일 수 있음)
            and all(any(p <= lo[0] + 1 and q >= hi[0] - 1 for _, p, q in G.hruns(sh, y - TOL, y + TOL, RAW)) for y in lo[1:])):
        return lo[1:]
    return None


def _clean_strip(sh, a, b, t, bot, edge):
    """어긋난 띠 [a, b](폭 10 이하) 안에 치수 끝 자리 edge 의 선 말고 아무것도 없고, 위·아래 창틀 선이 그 띠를 끊김 없이 지나가는가. 까닭 또는 ''."""
    for x, lo, hi in G.vruns(sh, a - TOL, b + TOL):
        if abs(x - edge) > 1 and min(hi, bot) - max(lo, t) > G.GAP_TOL:
            return f"어긋난 {b - a:.0f}mm 자리에 세로선이 따로 있음(실제 틈이나 마감재일 수 있음)"
    for name, y in (("위", t), ("아래", bot)):
        # 선이 띠를 다 덮고 창틀 안쪽(왼쪽 끝이면 오른쪽, 오른쪽 끝이면 왼쪽)으로 이어져야 한다
        if not any(lo <= a + 1 and hi >= b + G.GAP_TOL if abs(edge - a) <= abs(edge - b) else lo <= a - G.GAP_TOL and hi >= b - 1 for _, lo, hi in G.hruns(sh, y - TOL, y + TOL, RAW)):
            return f"어긋난 {b - a:.0f}mm 자리에서 {name} 창틀 선이 끊김(실제 틈일 수 있음)"
    for x, y, c, d in sh.segments:                               # 치수 끝 자리의 세로선과 위·아래 창틀 선 말고 띠를 지나가는 선이 하나라도 있으면 보류
        if abs(x - c) <= 1 or min(x, c) >= b - 1 or max(x, c) <= a + 1:
            continue
        ys = [y + (d - y) * (min(max(q, min(x, c)), max(x, c)) - x) / (c - x) for q in (a, b)]
        if min(ys) < bot - G.GAP_TOL and max(ys) > t + G.GAP_TOL:
            return f"어긋난 {b - a:.0f}mm 자리를 지나가는 선이 있음(마감재일 수 있음)"
    for v in sh.texts:
        if a - TOL <= v.cx <= b + TOL and t <= v.cy <= bot:
            return f"어긋난 {b - a:.0f}mm 자리에 글 '{v.text.strip()}' 가 있음"
    return ""


def _late_groups(sh, region, height, limit):
    """늦게 시작한(또는 일찍 끝난) 전체 치수 하나만 부분 치수 줄 끝까지 이은 것으로 보고 치수 묶음을 다시 읽는다. 반환 (묶음 목록, 글) 또는 (None, 까닭)."""
    from .bigframe_doors import _leaf_rows
    dims = [d for d in sh.dims or [] if d.get("o") == "h" and G._inside(d["tx"], d["ty"], region) and d["val"] > 0]
    rows = _leaf_rows(sh, region)
    if any(r["bad"] for r in rows):
        return None, "부분 치수끼리 겹침"
    hit = []
    for d in dims:
        a, b = min(d["span"]), max(d["span"])
        for r in rows:
            if not 0 <= r["y"] - d["ty"] <= 1500:
                continue
            lv = [q for q in r["leaves"] if min(q[1], b) - max(q[0], a) > 2]
            if len(lv) < 2 or any(abs(q[0] - p[1]) > 2 for p, q in zip(lv, lv[1:])):
                continue
            l, rr = lv[0][0], lv[-1][1]
            off = (a - l, rr - b)                                   # 전체 치수가 모자란 길이(왼쪽, 오른쪽)
            if max(off) > 2:
                hit.append((d, a, b, l, rr, off, lv))
    if len(hit) != 1:
        return None, f"어긋난 전체 치수가 {len(hit)}개"
    d, a, b, l, rr, off, lv = hit[0]
    if min(off) < -2 or min(off) > 2:
        return None, "전체 치수가 양쪽 끝에서 다 어긋남"
    if max(off) > limit:
        return None, f"어긋남 {max(off):.1f}mm 가 상한 {limit:g}mm 를 넘음"
    if abs((b - a) - d["val"]) > 2:
        return None, "전체 치수의 글과 치수선 길이가 다름"
    if abs(sum(q[2] for q in lv) - (rr - l)) > 2:
        return None, "부분 치수의 글 합이 그린 길이와 다름"
    view = copy.copy(sh)
    view.dims = [dict(q, span=(l, rr), val=rr - l) if q is d else q for q in sh.dims]
    groups, problems = G._dim_groups(view, region)
    if problems or not groups:
        return None, "그 밖의 치수 문제: " + "; ".join(problems)
    g = next((g for g in groups if abs(g["l"] - l) <= 2 and abs(g["r"] - rr) <= 2 and abs(g["total"] - (rr - l)) <= 2), None)
    if g is None:
        return None, "고친 묶음을 찾지 못함"
    ends = [_end(sh, x, g["y"], height) for x in (l, rr)]
    if not all(ends):
        return None, "부분 치수 줄의 " + "·".join(n for n, e in zip(("왼쪽", "오른쪽"), ends) if not e) + " 끝이 세로틀 선이나 두 선의 가운데에 맞지 않음"
    why = _clean_strip(sh, l, a, *ends[0], l) if off[0] > 2 else _clean_strip(sh, b, rr, *ends[1], rr)
    if why:
        return None, why
    g["total"] = d["val"]                                          # 부호 폭 검산은 적힌 전체 치수(8,341)로, 폭 칸은 그대로
    for q in groups:                                                # 다른 묶음도 끝이 두 선 가운데일 수 있다(Q현장 SSD-31 둘째 줄 왼쪽 끝). 못 맞추면 glass_extent 의 검사 그대로
        e = [_end(sh, x, q["y"], height) for x in (q["l"], q["r"])]
        if all(e):
            q["ends"] = e
    part = sum(q[2] for q in lv)
    return groups, f"전체 치수 {d['val']:,.0f} / 부분 치수 합 {part:,.0f}, 차이 {abs(round(part) - round(d['val'])):.0f}mm"


def _outside(sh, region, groups, height):
    """어느 치수 묶음에도 들지 않는 자리의 유리 표시(F·G). 반환 근거 글('전체 치수 밖에 유리 표시가 있는 칸 1개: 940×2,880(F·G2) …') 또는 ''.
    폭·유리에는 넣지 않고 근거 글에만 적는다."""
    cells, loose = {}, []
    for v in sh.texts:
        s = v.text.strip()
        if not (G.FIX.fullmatch(s) or G.GLAZING.fullmatch(s)) or not G._inside(v.cx, v.cy, region):
            continue
        row = [g for g in groups if g["t"] <= v.cy <= g["b"]]                                # 창틀 위아래(glass_extent 가 확인한 것) 사이에 있는 줄
        if not row or any(g["l"] <= v.cx <= g["r"] for g in row):
            continue
        vs = [x for x, lo, hi in G.vruns(sh, region[0], region[2]) if lo - TOL <= v.cy <= hi + TOL and hi - lo > height * G.PARTIAL]
        hs = [y for y, lo, hi in G.hruns(sh, region[1], region[3]) if lo - TOL <= v.cx <= hi + TOL and hi - lo > 100]
        box = (max((x for x in vs if x <= v.cx), default=None), max((y for y in hs if y <= v.cy), default=None),
               min((x for x in vs if x > v.cx), default=None), min((y for y in hs if y > v.cy), default=None))
        if None in box or box[2] - box[0] > height * 3:
            loose.append(s.upper())
        else:
            cells.setdefault(box, []).append(s.upper())
    if not cells and not loose:
        return ""
    say = [f"전체 치수 밖에 유리 표시가 있는 칸 {len(cells)}개: " + ", ".join(f"{b[2] - b[0]:,.0f}×{b[3] - b[1]:,.0f}({'·'.join(sorted(set(m)))})" for b, m in cells.items())] if cells else []
    if loose:
        say.append(f"전체 치수 밖에 칸 선 없이 적힌 유리 표시 {len(loose)}개({'·'.join(sorted(set(loose)))})")
    return ", ".join(say) + " — 부호 폭·유리에 넣지 않음, 이어지는 줄을 겹쳐 그린 것인지 확인"


def late_total(sh, region, width, height, spec, summed, skip, xmerge, limit=CAP):
    """유리 범위 검산이 전체 치수 하나의 어긋남 때문에만 막혔으면 그 치수를 이어 다시 검산한다. 반환 (통과한 결과 또는 None, 까닭)."""
    groups, say = _late_groups(sh, region, height, limit)
    if groups is None:
        return None, say
    res = G.glass_extent(sh, region, width, height, spec, summed, skip=skip, xmerge=xmerge, given=(groups, []))
    if not res["ok"]:
        return None, res["why"]
    res["total_note"] = say
    # 치수 밖에 유리 표시가 있는 칸은 폭에도 유리에도 들어 있지 않다. 막지 않고 크기를 적어 사람이 보게 한다
    res["outside_note"] = _outside(sh, region, groups, height)
    return res, say


# 새 판독(ev.late)의 채택과 되돌리기. 유리 범위만 풀리고 문짝에서 막히면 v62 결과(면적 빈칸)를 그대로 낸다
def settle(items, final_qty, door_rows, hinges, rules):
    """prepare 와 compute 사이에서 부른다. ev.late 를 임시로 쓰고 큰 틀 문짝 판정(bigframe_doors.attach)을 그대로 해 봐서, 문짝을 뺄 수 있다고 확인된 부호만 채택한다.
    아니면 ev 를 v62 상태로 되돌린다(까닭은 ev.late_why 에만 남긴다). 반환: 채택한 부호 목록."""
    from .bigframe_doors import attach, doorlist_check
    out = []
    for it in items if on(rules) else ():
        ev = getattr(it, "glass_review", None)
        if ev is None or not ev.late:
            continue
        old, err = dict(ev.__dict__), ""
        try:
            G.set_extent(it, ev, dict(ev.late))
            attach([it], final_qty, door_rows, hinges, rules)
            why = (KW.cell(it, ev, pair=False) or KW.rows(doorlist_check(it.code, [], door_rows, 1)["rows"], pair=False)) if ev.big else ev.big_why or "큰 틀 문짝을 찾지 못함"
        except Exception as ex:
            why, err = "문짝 확인 중 오류", _err(ex)
        ok = not why
        if ok:
            ev.big, ev.late_prev = None, dict(old, late=None)          # 뺄 문짝은 v62 와 같은 자리(compute 뒤 attach)에서 다시 붙인다
            out.append(it)
        else:
            ev.__dict__.clear()
            ev.__dict__.update(old, late=None, late_why=why, rel_err=err or old["rel_err"])
    return out


def _undo(it, ev, derived):
    """채택했으나 문짝 유리를 실제로 빼지 못한 부호 하나를 v62 상태(유리 빈칸)로 되돌린다."""
    from . import derived as D, pieces as PC
    summ, detail = derived
    for d in detail:
        if d["부호"] == it.code and d.get("유리"):
            pa = PC.glass_area(it)
            key = D.glass_key(it)
            if key in summ:
                summ[key] -= (pa if pa is not None else it.width * it.height / 1e6) * (d.get("수량") or 0) * D.glass_layers(it)
                if summ[key] < 1e-6:
                    del summ[key]
            d.pop("유리")
    old = ev.late_prev
    ev.__dict__.clear()
    ev.__dict__.update(old, late_prev=None, late_why="문짝 유리를 빼지 못함", late_undone=True)


def undo(items, derived):
    for it in items:
        _undo(it, it.glass_review, derived)


def undo_unsubtracted(items, derived):
    """채택한 부호 가운데 문짝 유리를 실제로 빼지 못한 것을 모두 되돌린다. 반환: 되돌린 부호 목록. 문짝이 든 틀 전체 면적이 결과에 남지 않게 하는 마지막 장치."""
    back = [it for it in items if getattr(getattr(it, "glass_review", None), "late_prev", None) and not it.glass_review.door_out]
    undo(back, derived)
    return [it.code for it in back]


# ---------------------------------------------------------------- SSD-17
def whole_pair(it, ev, doors, door_rows, qty, hinges, plan):
    """틀 폭 전체가 두 짝 여닫이문이고 문 위가 고정창 한 칸인가. 반환 (유리 빼기에 넘길 dict 또는 None, 까닭).
    짝마다의 폭은 추정하지 않는다: 문짝 합 면적 = 틀 폭 × 문 높이 치수. doors = bigframe_doors.read_doors 결과, plan = 평면도의 층별 수 {층: 수}."""
    from . import derived as D
    from .bigframe_doors import doorlist_check
    from .metal.floor_metal import _fl_of
    sh, ext = it.region_sheet, ev.extent
    if D.glass_layers(it) != 1:
        return None, "유리가 두 겹"
    bad = KW.cell(it, ev, pair=True) if "고정창" in ev.name else f"명칭 '{ev.name}' 에 고정창이 없음"
    if bad:
        return None, bad
    ds = sorted(doors["doors"], key=lambda q: q["x0"])
    if len(ds) != 2 or doors["left"]:
        return None, "열림 표시가 두 짝이 아님"
    a, b = ds
    # 두 짝이 가운데 세로선에서 만나 틀 전체에 걸치므로 앞 판독의 '세로틀·폭 치수·폭 여유·칸' 까닭은 여기서 따로 본다. 나머지는 하나라도 있으면 보류
    bad = [w for q in ds for c, w in q["fails"] if c not in ("세로틀", "폭 치수", "폭 여유", "칸")]
    if bad:
        return None, bad[0]
    if (a["apex"], b["apex"]) != ("왼", "오") or abs(a["x1"] - b["x0"]) > TOL or any(abs(a[k] - b[k]) > TOL for k in ("top", "apex_y", "bot")):
        return None, "두 짝의 열림 표시가 가운데 세로선에서 만나지 않음"
    if not (a["handle"] and b["handle"]):
        return None, "손잡이가 두 짝에 다 있지 않음"
    if not a["h"] or a["h"] != b["h"] or not a["rail"]:
        return None, "문 높이 치수를 하나로 못 정함"
    runs = ext.get("runs") or []
    if len(runs) != 1 or len(runs[0][2]) != 1 or len(runs[0][2][0][0]) != 1:
        return None, "틀 폭이 부분 치수로 나뉘어 있음"
    t, bot, ((lv, last),), where = runs[0]
    if abs(lv[0][2] - it.width) > 1:
        return None, "틀 폭 치수가 부호 폭과 다름"
    pe = G.pane_evidence(sh, lv, t, bot, G._row_texts(sh, lv[0][0], lv[-1][1], t, bot), last, where)
    if pe["fails"] or pe["notes"] or pe["door_hold"] or pe["stray"]:
        return None, "실제 칸 읽기에 확인할 것이 있음"
    if len(pe["panes"]) != 2:
        return None, f"실제 칸이 {len(pe['panes'])}개(문짝 칸 하나 + 문 위 고정창 칸 하나가 아님)"
    up, door = sorted(pe["panes"], key=lambda p: p["box"][1])
    x0, y0, x1, y1 = door["box"]
    if not door["door"] or len(door["stile"]) != 1 or abs(door["stile"][0] - a["x1"]) > TOL or not all(door["edges"]) or door["amb"] or door["f"]:
        return None, "문짝 칸을 맞댐선이 있는 닫힌 칸 하나로 읽지 못함"
    gaps = (a["x0"] - x0, x1 - b["x1"])
    if min(gaps) < -TOL or max(gaps) > EDGE:
        return None, f"열림 표시와 안쪽 세로틀 사이({gaps[0]:.0f}·{gaps[1]:.0f})가 {EDGE:g} 를 넘음(옆 칸이 있을 수 있음)"
    if any(G.FIX.fullmatch(v.text.strip()) and v.x1 > x0 - TOL and v.x0 < x1 + TOL and y0 - TOL <= v.cy <= y1 + TOL for v in sh.texts):
        return None, "문짝 높이 자리에 고정 표시 F 가 있음(문 옆이나 짝 하나가 고정창일 수 있음)"
    if abs(y0 - a["top"]) > TOL or bot - y1 > G.CELL_GAP:
        return None, "문짝 칸의 위아래가 열림 표시와 맞지 않음"
    ux0, uy0, ux1, uy1 = up["box"]
    if up["door"] or up["amb"] or up["bad"] or not up["closed"] or up["kind"] not in ("G", "F") or uy1 > a["rail"][0] + TOL or abs(ux0 - x0) > TOL or abs(ux1 - x1) > TOL:
        return None, "문 위 칸을 고정창(F·G) 한 칸으로 확인하지 못함"
    roles, mats = G.spec_roles(ev.glass), ext.get("mats") or {}
    k = next(iter(door["marks"])) if len(door["marks"]) == 1 else None
    if roles["zone"] or not k or G._bare(mats.get(k, "")) not in {G._bare(m) for m in roles["door"]}:
        return None, "문짝 유리 기호의 범례 재료가 사양 행의 문 유리와 맞지 않음"
    dl = doorlist_check(it.code, [{"w": it.width, "h": a["h"]}], door_rows, qty)
    if not dl["ok"]:
        return None, dl["why"]
    bad = KW.rows(dl["rows"], pair=True)
    if bad:
        return None, bad
    # 규격은 위에서 한 가지임을 봤다. 문 수는 합계가 아니라 층마다 같아야 한다(한 줄이 여러 층이면 층마다의 수를 모름)
    per = {}
    for r in dl["rows"]:
        fl = _fl_of(r["floor"])
        f = fl[0] if len(fl) == 1 else None
        per[f] = per.get(f, 0) + r["qty"]
    if None in per or per != plan:
        a, b = (", ".join(f"{f or '층 모름'} {n:g}" for f, n in sorted(q.items(), key=str)) or "모름" for q in (per, plan))
        return None, f"도어일람표의 층마다 문 수({a})가 평면도({b})와 다름"
    if hinges is None:
        return None, "플로어힌지 수를 모름(하드웨어 일람표에서 이 부호의 개수를 못 읽음)"
    if hinges != 2 * qty:
        return None, f"플로어힌지 {hinges:g}개 ≠ 문짝 {2 * qty:g}짝"
    area = float(it.width * a["h"])
    if not 0 < area < it.width * it.height:
        return None, "문 높이가 틀 높이보다 작지 않음"
    s = door["stile"][0]
    panes = [(x0, y0, s, y1), (s, y0, x1, y1)]
    pp = sum(2 * ((q[2] - q[0]) + (q[3] - q[1])) for q in panes) / 1000
    fixed = next(iter(up["marks"])) if len(up["marks"]) == 1 else None
    want = {G._bare(m) for m in roles["fixed"]}
    why = "" if fixed and want == {G._bare(mats.get(fixed, ""))} else "문 위 고정창의 유리 기호와 사양 행의 고정창 유리를 맞대지 못함"
    how = (f"틀 폭 전체가 두 짝 여닫이문(열림 표시가 가운데 세로선에서 만남, 두 짝 모두 손잡이·바닥 닿음, 문 옆 칸 없음), 문짝 합 {it.width:,}×{a['h']:,} = {area / 1e6:.2f}㎡/개, "
           f"도어일람표 {'·'.join(dict.fromkeys(r['floor'] + ' ' + str(r['no']) + '번' for r in dl['rows']))} {it.width}×{a['h']} 와 일치, 짝마다의 폭은 도면에 없음"
           f", 문 위 고정창 {it.width * (it.height - a['h']) / 1e6:.2f}㎡/개 는 남김")
    return {"ok": True, "mode": "일부", "area": area, "pp": pp, "pp_base": pp, "leaves": 2, "how": how, "v51": [], "big": True, "pair": True, "places": sum(r["qty"] for r in dl["rows"]), "mark": k,
            "sizes": f"두 짝 합 {it.width:,}×{a['h']:,}(짝마다 폭은 도면에 없음)", "fixed_why": why,
            "_fig": {"org": (0, 0), "leaf_boxes": [(lv[0][0], a["rail"][0], lv[0][1], bot)], "leaf_panes": panes, "fixed_panes": [up["box"]]}}, ""
