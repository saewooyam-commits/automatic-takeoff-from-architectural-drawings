"""v68 층·자리별 개수. 스위치는 rules.json '층자리'(끄면 v67 과 같음).

근거가 모자라면 아무것도 바꾸지 않는다."""
import math
import re
from collections import Counter, defaultdict

from .schedule import NUM1

_ON = {}


def configure(rules):
    _ON.clear()
    v = (rules or {}).get("층자리") or {}
    if v.get("사용"):
        _ON.update({k: bool(x) for k, x in v.items() if not k.startswith("_") and k != "사용"})


def on(key):
    return _ON.get(key, False)


# ── 1. 2층·3층 평면도 양쪽 같은 자리에 같은 부호가 있고 짝 부호가 없으면 전 층 ──────────
def same_on_both(f, tg, A, B, src_of, lim, parity, diag=None):
    """_same_on_both. 오류가 나면 아무 자리도 바꾸지 않는다(앞 버전 동작)."""
    try:
        return _same_on_both(f, tg, A, B, src_of, lim, parity)
    except Exception as ex:
        if diag is not None:
            diag.append(f"v68 '2층·3층 같은 자리' 확인 실패(앞 버전대로 둠): {type(ex).__name__} {ex}")
        return set()


def _same_on_both(f, tg, A, B, src_of, lim, parity):
    """기준층 태그 번호 가운데 '2층·3층 평면도 둘 다의 같은 자리에 같은 부호, 그 자리에 다른 부호 없음'인 것."""
    if not on("두층같은자리전층"):
        return set()

    def rel(fr_, t_):
        return (t_[3].cx - fr_.bounds[0], t_[3].cy - fr_.bounds[1])

    def dist(p, q):
        return abs(p[0] - q[0]) + abs(p[1] - q[1])
    out = set()
    sheets = ((f, tg), (A[0], A[2]), (B[0], B[2]))
    for i, t_ in enumerate(tg):
        if i not in src_of:
            continue
        code, p = t_[0], rel(f, t_)
        near = 2 * max(t_[3].y1 - t_[3].y0, 1)
        if not all(any(u[0] == code and dist(rel(fr_, u), p) <= near for u in lst) for fr_, lst in sheets[1:]):
            continue
        if any(u[0] != code and dist(rel(fr_, u), p) <= lim for fr_, lst in sheets for u in lst):
            continue                                  # 같은 자리에 다른 부호(짝)가 있으면 번갈아 놓인 것일 수 있다
        if sum(1 for u in tg if u[0] == code and dist(rel(f, u), p) <= lim) != 1:
            continue
        note = parity.get(code)
        if note and note[0] in ("even", "odd"):
            continue                                  # 일람표 칸 주기가 짝수층·홀수층만이라고 하면 그 말을 따른다
        out.add(i)
    return out


# ── 2. 일람표가 한 층만 적고 개수가 그 평면의 자리 수와 같으면 기준층 곱하기를 하지 않는다 ──
def apply(items, plan_counts, stated_re, stated_floors, diag, titles=()):
    """run_dxf 끝에서 한 번 부른다. 중간에 오류가 나면 이 단계가 바꾼 것을 모두 되돌리고 오류를 넘긴다(앞 버전 동작)."""
    back = _snapshot(items, plan_counts, diag)
    try:
        typical_subplan(plan_counts, titles, diag)
        one_floor_listed(items, plan_counts, stated_re, stated_floors, diag)
        missing_part(items, plan_counts, diag)
        flipped_tags(items, plan_counts, diag)
        unmarked_windows(items, plan_counts, diag, stated_floors)
        outside_listed(items, plan_counts, stated_floors, diag)
    except Exception:
        back()
        raise


def _snapshot(items, plan_counts, diag):
    """지금 상태를 적어 두고, 부르면 같은 객체에 되돌려 놓는 함수를 돌려준다."""
    counts = {c: Counter(v) for c, v in plan_counts.items()}
    dicts = {k: (getattr(plan_counts, k), dict(getattr(plan_counts, k))) for k in ("floor_rule", "alt")
             if getattr(plan_counts, k, None) is not None}
    fc = getattr(plan_counts, "frame_counts", None)
    fc_old = {k: (v[0], Counter(v[1])) for k, v in fc.items()} if fc is not None else None
    pf = getattr(plan_counts, "plan_frames", None)
    lists = [(x, list(x)) for x in (diag, pf, getattr(plan_counts, "a67_top", None)) if x is not None]
    for f, _, _ in pf or ():
        cand = getattr(f, "tag_candidates", None)
        if cand is not None:
            lists.append((cand, list(cand)))
    notes = [(it.notes, list(it.notes)) for it in items if getattr(it, "notes", None) is not None]
    side = getattr(plan_counts, "sub_side", None)

    def back():
        plan_counts.clear()
        for c, v in counts.items():
            plan_counts[c] = v
        for obj, old in dicts.values():
            obj.clear()
            obj.update(old)
        if fc is not None:
            fc.clear()
            fc.update(fc_old)
        for obj, old in lists + notes:
            obj[:] = old
        plan_counts.sub_side = side
    return back


def _in_part(plan_counts, f, fl, x):
    """'기준층' 소제목으로 갈라 plan_frames 에 두 번 든 장은 그 칸 쪽의 자리만 본다."""
    lo, hi = (getattr(plan_counts, "sub_side", None) or {}).get((id(f), tuple(fl)), (-math.inf, math.inf))
    return lo < x <= hi


def one_floor_listed(items, plan_counts, stated_re, stated_floors, diag):
    if not on("한층적힌부호"):
        return
    fc = getattr(plan_counts, "frame_counts", {})
    for it in items:
        per = plan_counts.get(it.code)
        if not per or not it.qty or len([1 for n in per.values() if n]) < 2:
            continue
        st = stated_floors(it)
        if not st or len(st[1]) != 1:
            continue
        x = next(iter(st[1]))
        txt = " ".join(s for s in (it.location, getattr(it, "spec_text", ""), it.frame, it.name) if s)
        m = stated_re.search(txt)
        if not m or int(re.match(r"\d+", m.group(0)).group(0)) != it.qty:
            continue                                  # '1개소 (…)' 가 일람표 개수와 달라 어느 쪽이 맞는지 모른다
        hit = [(fl, c[it.code]) for fl, (_, c) in fc.items() if c.get(it.code)]
        if len(hit) != 1 or x not in hit[0][0] or hit[0][1] != it.qty:
            continue
        if it.qty < 2:
            # 1개소는 자리 1곳과 거의 저절로 맞아 '따로 센 두 근거'가 못 된다(일람표 글이 낡았을 수 있음) → 수량 그대로, 표시만
            msg = (f"일람표가 '{st[0]}' 1개소 한 층만 적었으나 '{'~'.join((hit[0][0][0], hit[0][0][-1]))}' 평면의 자리를 층마다 셈"
                   f"({sum(per.values())}개) → 실제 층 확인")
            prev = plan_counts.floor_rule.get(it.code)
            plan_counts.floor_rule[it.code] = (prev + "; " if prev else "") + msg
            diag.append(f"{it.code}: {msg}")
            continue
        floors = {f for f, n in per.items() if n}
        if not floors <= set(hit[0][0]):
            continue
        e = (getattr(plan_counts, "elev", {}) or {}).get(it.code)
        if e and e > it.qty:
            continue
        n = hit[0][1]
        before = sum(per.values())
        per.clear()
        per[x] = n
        if getattr(plan_counts, "alt", None) is not None and it.code in plan_counts.alt:
            plan_counts.alt[it.code] = n
        why = (f"일람표가 '{st[0]}' {it.qty:g}개소 한 층만 적었고 '{'~'.join((hit[0][0][0], hit[0][0][-1]))}' 평면에 찍힌 자리도 {n}곳 "
               f"→ 층수를 곱하지 않음(곱하면 {before}), 확인")
        plan_counts.floor_rule[it.code] = why
        diag.append(f"{it.code}: {why}")


# ── 3. 부호 원에 종류만 있거나 번호만 있는 자리 ──────────
def _inside(c, t, slack=1.0):
    return math.hypot(t.cx - c[0], t.cy - c[1]) <= c[2] * slack


def _bubbles(f, tg):
    """이 장의 부호 원을 반지름별로 묶어 [(반지름, 종류 글 자리, 번호 글 자리)] (중심에서 벗어난 양). 3개 이상 그려진 크기만."""
    circles = getattr(f, "circles", None) or ()
    seen = []
    for t in tg:
        ty = t[3]
        own = [c for c in circles if _inside(c, ty) and 100 < c[2] < 4 * max(ty.y1 - ty.y0, 1) * 2]
        for c in own:
            nums = [u for u in f.texts if u is not ty and _inside(c, u) and re.fullmatch(NUM1, u.text)]
            if len(nums) == 1:
                seen.append((round(c[2]), (ty.cx - c[0], ty.cy - c[1]), (nums[0].cx - c[0], nums[0].cy - c[1])))
                break
    out = []
    for r, _ in Counter(s[0] for s in seen).most_common():
        if any(abs(r - o[0]) <= 0.05 * o[0] for o in out):
            continue
        same = [s for s in seen if abs(s[0] - r) <= 0.05 * r]
        if len(same) < 3:
            continue
        mid = lambda k, i: sorted(s[k][i] for s in same)[len(same) // 2]
        out.append((r, (mid(1, 0), mid(1, 1)), (mid(2, 0), mid(2, 1))))
    return out


def _door_of(f, cx, cy, r):
    """부호 원에서 가장 가까운 문짝 열림 사선 → (길이, 원 중심까지 거리). 없으면 None."""
    best = None
    lim = 5 * r
    for s in f.segments:
        x0, y0, x1, y1 = s[:4]
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if not 500 <= ln <= 2500 or not 0.55 <= abs(dx) / ln <= 0.83:          # 34°~57° 사선
            continue
        d = math.hypot((x0 + x1) / 2 - cx, (y0 + y1) / 2 - cy)
        if d <= lim and (best is None or d < best[1]):
            best = (ln, d)
    return best


def _same_door(a, b):
    return bool(a and b) and abs(a[0] - b[0]) <= 0.03 * a[0] and abs(a[1] - b[1]) <= max(0.3 * a[1], 300)


def _leaf_fits(door, width):
    """문 그림의 열림 사선에서 잰 문짝 폭이 일람표 폭(틀 포함)과 맞는가. 사선이 문짝 자체일 수도, 90° 열림의 현(문짝×√2)일 수도 있다."""
    return any(width - 200 <= x <= width + 50 for x in (door[0], door[0] / math.sqrt(2)))


def _counted_at(plan_counts, f, x, y):
    """부호 글은 없지만 이미 센 자리(번호 빠진 부호·뒤집힌 부호)."""
    plan_counts.__dict__.setdefault("counted68", []).append((id(f), x, y))


def missing_part(items, plan_counts, diag):
    """부호 원에 글 하나가 빠진 자리. 문 그림에 이어진 원이고, 서로 따로 센 근거(다른 층 같은 자리 / 같은 장의 같은 모양 문 2곳 이상 /
    문 그림의 폭 = 일람표 폭) 둘 이상이 한 부호로 모일 때만 센다."""
    if not on("번호빠진부호"):
        return
    frames = list(getattr(plan_counts, "plan_frames", []))
    by = {}
    for it in items:
        by.setdefault(it.code, it)
    types = {it.type for it in items if it.type and getattr(it, "layout", "") != "doorlist" and len(it.type) >= 2}
    numbers = {}
    for c, it in by.items():
        if "-" in c and it.type in types:
            numbers.setdefault(c.split("-", 1)[1], set()).add(c)
    had_rule = set(plan_counts.floor_rule)
    spots = []                                        # 글이 하나 빠진 원 전부
    for f, fl, tg in frames:
        if not all("·" not in x and " " not in x for x in fl):
            continue                                  # 여러 동 도면은 다루지 않는다
        bubs = _bubbles(f, tg)
        used = [u[k] for u in tg for k in (3, 4) if len(u) > k and u[k] is not None]   # 이미 짝지어 센 글(원 밖의 번호 포함)
        seen = set()
        for c in (getattr(f, "circles", None) or ()) if bubs else ():
            bub = next((b for b in bubs if abs(c[2] - b[0]) <= 0.05 * b[0]), None)
            if not bub or not _in_part(plan_counts, f, fl, c[0]):
                continue
            key = (round(c[0] / 50), round(c[1] / 50))
            if key in seen:
                continue                              # 겹쳐 그린 원
            seen.add(key)
            r, tslot, nslot = bub
            inside = [t for t in f.texts if _inside(c, t)]
            if len(inside) != 1:
                continue
            t = inside[0]
            if any(math.hypot(t.cx - u.cx, t.cy - u.cy) < 10 for u in used):
                continue
            off = (t.cx - c[0], t.cy - c[1])
            near = lambda s: math.hypot(off[0] - s[0], off[1] - s[1]) <= 0.25 * r
            if t.text in types and near(tslot):
                part, cands = "번호", {x for x in by if x.startswith(t.text + "-") and by[x].type == t.text}
            elif re.fullmatch(NUM1, t.text) and near(nslot) and t.text in numbers:
                part, cands = "종류", set(numbers[t.text])
            else:
                continue
            if cands:
                used.append(t)                        # 겹쳐 그린 원이 또 잡아도 글 하나는 한 번만
                spots.append((f, tuple(fl), tg, c, tslot, t.text, part, cands))
    found, unknown = [], []
    for f, fl, tg, c, tslot, txt, part, cands in spots:
        r = c[2]
        # ① 다른 층 평면도의 같은 자리에 찍힌 부호
        rx, ry = c[0] - f.bounds[0], c[1] - f.bounds[1]
        e1 = set()
        for g, fl2, tg2 in frames:
            if g is f:
                continue
            off = _offset(f, tg, g, tg2) or (0.0, 0.0)      # 같은 부호끼리로 두 장을 맞춘다(안 되면 도곽 기준)
            for u in tg2:
                ux, uy = u[3].cx - g.bounds[0] - tslot[0] - off[0], u[3].cy - g.bounds[1] - tslot[1] - off[1]
                if abs(ux - rx) + abs(uy - ry) <= r:
                    e1.add(u[0])
        e1 &= cands
        # ② 같은 장의 같은 모양·같은 폭 문에 찍힌 부호
        mine = _door_of(f, c[0], c[1], r)
        e2 = Counter()
        for u in tg:
            if u[0] not in cands:
                continue
            if _same_door(mine, _door_of(f, u[3].cx - tslot[0], u[3].cy - tslot[1], r)):
                e2[u[0]] += 1
        if not mine and not e1:
            continue                                  # 문 그림과 이어지지 않은 원(실 번호·설비 기호)은 보지 않는다
        got = e1 | set(e2)
        where = f"'{f.title}' (도곽 {f.index}) ({c[0]:.0f}, {c[1]:.0f})"
        code = next(iter(got)) if len(got) == 1 else None
        width = by[code].width if code else None
        why = (["다른 층 평면도 같은 자리"] if e1 else []) + ([f"같은 장의 같은 모양 문 {sum(e2.values())}곳"] if sum(e2.values()) >= 2 else [])
        fits = bool(mine and width and _leaf_fits(mine, width))
        if fits:
            why.append(f"문 그림의 폭이 일람표 폭 {width:g} 과 맞음")
        stop = ""
        if not code:
            stop = "부호가 하나로 모이지 않음"
        elif not mine:
            stop = "문 그림을 못 찾음"
        elif width and not fits:
            stop = f"문 그림의 폭이 일람표 폭 {width:g} 과 다름"
        elif len(why) < 2:
            stop = "근거가 하나뿐" + (f"({why[0]})" if why else "")
        elif any(u[0] == code and math.hypot(u[3].cx - tslot[0] - c[0], u[3].cy - tslot[1] - c[1]) <= 2500 for u in tg):
            # U현장: 같은 문의 부호를 옆으로 옮기고 남은 번호 글. 옮긴 부호를 이미 세었으므로 또 세면 두 번이다
            stop = "2.5m 안에 같은 부호가 이미 있어 같은 문일 수 있음"
        elif len(fl) > 1 and (code in had_rule or len({(plan_counts.get(code) or {}).get(x, 0) for x in fl}) > 1):
            stop = f"기준층 {len(fl)}개 층의 배치가 층마다 달라 어느 층에 있는지 모름"
        row = {"code": code, "f": f, "fl": fl, "c": c, "tslot": tslot, "txt": txt, "part": part, "cands": cands, "got": sorted(got), "where": where,
               "why": " + ".join(why), "stop": stop}
        (unknown if stop else found).append(row)
    # 한 문의 종류·번호가 원 두 개로 갈라져 적힌 것일 수 있으면(같은 장 4m 안에 빠진 쪽이 서로 반대) 두 번 셀 수 있어 세지 않는다
    for row in list(found):
        if any(f is row["f"] and part != row["part"] and row["code"] in cands
               and math.hypot(c[0] - row["c"][0], c[1] - row["c"][1]) <= 4000 for f, _, _, c, _, _, part, cands in spots):
            found.remove(row)
            row["stop"] = "가까이에 반대쪽 글만 있는 원이 있어 한 문인지 두 문인지 모름"
            unknown.append(row)
    fc = getattr(plan_counts, "frame_counts", {})
    notes = {}
    had = {code: sum((plan_counts.get(code) or {}).values()) for code in {r["code"] for r in found}}
    for row in found:
        code, fl = row["code"], row["fl"]
        for x in fl:
            plan_counts[code][x] += 1
        if fl in fc:
            fc[fl][1][code] += 1
        if getattr(plan_counts, "alt", None) is not None:
            plan_counts.alt[code] += len(fl)
        _counted_at(plan_counts, row["f"], row["c"][0] + row["tslot"][0], row["c"][1] + row["tslot"][1])
        notes.setdefault(code, []).append(row)
    for code, rows in sorted(notes.items()):
        n = sum(len(x["fl"]) for x in rows)
        lst = "; ".join(f"{x['where']} 원에 '{x['txt']}' 만({x['part']} 없음, {len(x['fl'])}개, 근거 {x['why']})" for x in rows[:6])
        more = f" 외 {len(rows) - 6}곳" if len(rows) > 6 else ""
        msg = f"번호 빠진 부호, 확인: 글이 있는 것 {had[code]:g}개 + 글 빠진 자리 {n}개({len(rows)}곳) — {lst}{more}"
        prev = plan_counts.floor_rule.get(code)
        plan_counts.floor_rule[code] = (prev + "; " if prev else "") + msg
        diag.append(f"{code}: {msg}")
    for x in unknown:
        diag.insert(0, f"주의: 부호 원에 '{x['txt']}' 만 있고 {x['part']}가 빠진 자리를 세지 않음({x['stop']}; 후보 {', '.join(x['got']) or '없음'}) "
                       f"→ 개수 확인, {x['where']}")


# ── 4. 창은 그려졌는데 부호가 빠진 자리 ──────────
def _offset(sf, stg, df, dtg):
    """같은 부호끼리의 자리 차이를 모아 두 장을 맞춘다. 3쌍 미만이면 None."""
    votes = {}
    for a in stg:
        for b in dtg:
            if a[0] == b[0]:
                d = (b[3].cx - df.bounds[0] - a[3].cx + sf.bounds[0], b[3].cy - df.bounds[1] - a[3].cy + sf.bounds[1])
                votes.setdefault((round(d[0] / 200), round(d[1] / 200)), []).append(d)
    best = max(votes.values(), key=len, default=[])
    if len(best) < 3:
        return None
    return sum(d[0] for d in best) / len(best), sum(d[1] for d in best) / len(best)


def unmarked_spots(items, plan_counts):
    """다른 층에 찍힌 자리에 같은 그림이 있는데 이 층에는 부호가 없는 곳.
    반환 {(부호, 대상 장 번호, 층들): {"item", "frame", "floors", "spots": [(x, y)], "from": 원래 장 이름}}"""
    from .sheets67 import _same_drawing
    frames = list(getattr(plan_counts, "plan_frames", []))
    by = {}
    for it in items:
        by.setdefault(it.code, it)
    found = {}
    done = getattr(plan_counts, "counted68", ())
    for df, dfl, dtg in frames:
        here = [(u[3].cx, u[3].cy) for u in dtg] + [(x, y) for i, x, y in done if i == id(df)]
        if not all(re.fullmatch(r"\d+F", x) for x in dfl):
            continue
        for sf, sfl, stg in frames:
            if sf is df or not all(re.fullmatch(r"\d+F", x) for x in sfl):
                continue
            off = _offset(sf, stg, df, dtg)
            if off is None:
                continue
            for t in stg:
                it = by.get(t[0])
                if it is None or getattr(it, "layout", "") == "doorlist" or (it.width and not 600 <= it.width <= 12000):
                    continue
                p = (t[3].cx - sf.bounds[0] + off[0] + df.bounds[0], t[3].cy - sf.bounds[1] + off[1] + df.bounds[1])
                lim = max(900, (it.width or 0) / 2)
                pair = 8 * max(t[3].y1 - t[3].y0, 1)     # 한 창에 짝 부호를 나란히 적는 거리
                if not _in_part(plan_counts, df, dfl, p[0]):
                    continue                              # 갈라진 장의 다른 칸 자리
                if any(math.hypot(x - p[0], y - p[1]) <= max(lim, pair) for x, y in here):
                    continue                              # 그 자리(짝 부호 거리 안)에 어떤 부호든 있거나 이미 센 자리
                key = (it.code, df.index, tuple(dfl))
                cur = found.get(key)
                if cur and any(math.hypot(a - p[0], b - p[1]) <= lim for a, b in cur["spots"]):
                    continue
                w = float(it.width) if it.width else None       # 폭을 못 읽은 부호는 그림이 같은지만 본다
                if not _same_drawing(sf, (t[3].cx, t[3].cy), df, p, w or 1500.0, w):
                    continue
                cur = found.setdefault(key, {"item": it, "frame": df, "floors": tuple(dfl), "spots": [], "from": sf.title, "pair": pair})
                cur["spots"].append(p)
    return found


def _excluded(it, floors):
    """일람표 층 목록이 있고 그 장의 층이 하나도 안 들어 있다."""
    from .sheets67 import listed_floors
    want = listed_floors(" ".join(str(getattr(it, k, "") or "") for k in ("spec_text", "location", "frame")))
    return bool(want) and not set(floors) & want


def unmarked_windows(items, plan_counts, diag, stated_floors=None):
    if not on("부호빠진자리"):
        return
    from .sheets67 import listed_floors
    fc = getattr(plan_counts, "frame_counts", {})
    frules = plan_counts.floor_rule
    spots = unmarked_spots(items, plan_counts)
    # 일람표 개소는 부호마다 모든 장의 빠진 자리를 더해 견준다. 앞 장에서 더한 것이 뒤 장 판단을 바꾸지 않게 처음 값을 잡아 둔다
    had_rule = set(frules)
    have0 = {c: sum((plan_counts.get(c) or {}).values()) for c, *_ in spots}
    judged, total, blocked = {}, Counter(), set()
    for key, v in spots.items():
        code, it, df, fl = key[0], v["item"], v["frame"], v["floors"]
        text = " ".join(str(getattr(it, k, "") or "") for k in ("spec_text", "location", "frame"))
        want = listed_floors(text)
        excluded = bool(want) and not set(fl) & want
        # 같은 자리에 다른 부호도 빠진 것으로 나오면 어느 부호의 창인지 모른다(짝 부호가 둘 다 안 적힘)
        # (짝 가운데 일람표 층 목록이 그 층을 빼는 쪽은 후보에서 빠진다)
        shared = any(k2[0] != code and o["frame"] is df and not _excluded(o["item"], o["floors"]) and any(math.hypot(a - x, b - y) <= v["pair"] for a, b in o["spots"] for x, y in v["spots"])
                     for k2, o in spots.items())
        ok = bool(it.width) and not excluded and not shared and not (len(fl) > 1 and code in had_rule)
        judged[key] = (ok, bool(want) and set(fl) <= want)
        total[code] += len(v["spots"]) * len(fl)
        if not ok:
            blocked.add(code)                         # 셀 수 없는 자리가 섞이면 '개소와 같아짐'을 근거로 쓰지 않는다
    counted = {}
    for key, v in sorted(spots.items()):
        code = key[0]
        it, df, fl, n = v["item"], v["frame"], v["floors"], len(v["spots"])
        ok, by_floor = judged[key]
        have = sum((plan_counts.get(code) or {}).values())
        st = stated_floors(it) if stated_floors else None
        if st and not set(fl) & st[1] and it.qty and have >= it.qty:
            continue                                  # 일람표가 다른 층이라고 적었고 개수도 이미 다 셌다(잡음)
        by_qty = bool(it.qty) and code not in blocked and have0[code] + total[code] == it.qty
        where = f"'{df.title}' (도곽 {df.index}) " + ", ".join(f"({x:.0f}, {y:.0f})" for x, y in v["spots"][:3])
        head = f"'{v['from']}' 같은 자리에 같은 그림인데 부호 없음 {n}곳"
        why = " + ".join((["일람표 해당층"] if by_floor else []) + (["일람표 개소와 같아짐"] if by_qty else [])) if ok else ""
        if why and on("부호빠진자리수량"):
            for x in fl:
                plan_counts[code][x] += n
            fk = tuple(fl)
            if fk in fc:
                fc[fk][1][code] += n
            if getattr(plan_counts, "alt", None) is not None:
                plan_counts.alt[code] += n * len(fl)
            msg = (f"부호 빠진 자리를 셈, 확인: {head}({n * len(fl)}개) — 근거 다른 층 같은 자리와 같은 그림(일람표 폭 {it.width:g} 길이의 선 있음) "
                   f"+ {why}; {where}")
            counted.setdefault(code, set()).update(fl)
        else:
            msg = f"부호 빠진 자리 후보(세지 않음): {head} — {where}" + ("" if it.width else " (일람표 폭을 못 읽어 창 폭을 견주지 못함)")
            if why:
                msg += f"; {why} 이라 이 부호의 창일 수 있음, 맞으면 {n * len(fl)}개를 더할 것"
        frules[code] = (frules[code] + "; " if code in frules else "") + msg
        diag.append(f"{code}: {msg}")
    _close_gaps(items, counted, plan_counts, diag)


GAP_COUNTED = "평면도에는 부호가 없는 자리를 창 그림으로 셈(이미 더함, 다시 더하지 말 것), 확인"


def _close_gaps(items, counted, plan_counts, diag):
    """앞 단계가 '일람표 해당층 … 평면도에 부호 없음 — 창이 더 있을 수 있음' 이라고 적은 층을 여기서 셌으면 글을 바꾼다.
    it.floor_gap 은 그대로 둔다(부호가 없는 것은 사실이고, 금속 배연창 판정이 이것으로 확정을 막는다)."""
    swaps = []
    for it in items:
        gap = getattr(it, "floor_gap", None)
        hit = [x for x in gap or () if x in counted.get(it.code, ())]
        if not hit:
            continue
        head = f"일람표 해당층 {', '.join(gap)} 인데"
        for i, note in enumerate(it.notes):
            if not note.startswith(head):
                continue
            rest = [x for x in gap if x not in hit]
            new = f"일람표 해당층 {', '.join(hit)} {GAP_COUNTED}"
            if rest:
                new += (f"; 일람표 해당층 {', '.join(rest)} 인데 {', '.join(x[:-1] + '층' for x in rest)} 평면도에 부호 없음 "
                        "— 창이 더 있을 수 있음")
            it.notes[i] = new
            swaps.append((f"{it.code}: {note}", f"{it.code}: {new}"))
    for lst in (diag, getattr(plan_counts, "a67_top", None) or []):
        for i, line in enumerate(lst):
            for old, new in swaps:
                line = line.replace(old, new)
            lst[i] = line


# ── 5. 뒤집힌 부호 ──────────
def flipped_tags(items, plan_counts, diag):
    """'반전 방향 미확인' 후보 가운데 문 그림에 붙어 있고, 더하면 일람표 개소와 꼭 같아지는 것만 센다."""
    if not on("뒤집힌부호"):
        return
    by = {}
    for it in items:
        by.setdefault(it.code, it)
    got = {}
    for f, fl, _ in getattr(plan_counts, "plan_frames", []):
        if not all("·" not in x and " " not in x for x in fl):
            continue
        for cand in getattr(f, "tag_candidates", []):
            code, x, y, h, why = cand
            if why == "반전 방향 미확인" and code in by and _in_part(plan_counts, f, fl, x) and _door_of(f, x, y, h):
                got.setdefault(code, []).append((f, tuple(fl), cand))
    fc = getattr(plan_counts, "frame_counts", {})
    for code, rows in sorted(got.items()):
        it = by[code]
        have = sum((plan_counts.get(code) or {}).values())
        add = sum(len(fl) for _, fl, _ in rows)
        if not it.qty or not have or have + add != it.qty:
            continue
        for f, fl, cand in rows:
            for x in fl:
                plan_counts[code][x] += 1
            if fl in fc:
                fc[fl][1][code] += 1
            f.tag_candidates.remove(cand)
            _counted_at(plan_counts, f, cand[1], cand[2])
            head = f"창호 부호 후보 {code} (미합산)"
            spot = f"({cand[1]:.1f}, {cand[2]:.1f})"
            diag[:] = [d for d in diag if not (d.startswith(head) and spot in d)]
        if getattr(plan_counts, "alt", None) is not None:
            plan_counts.alt[code] += add
        msg = (f"위아래가 뒤집힌 부호를 셈, 확인: 문 그림에 붙은 {len(rows)}곳({add}개)을 더하면 일람표 {it.qty:g}개소와 같음 "
               f"('{rows[0][0].title}' ({rows[0][2][1]:.0f}, {rows[0][2][2]:.0f}))")
        prev = plan_counts.floor_rule.get(code)
        plan_counts.floor_rule[code] = (prev + "; " if prev else "") + msg
        diag.append(f"{code}: {msg}")


# ── 7. 일람표 해당층 밖에 찍힌 부호 (표시만) ──────────
_CELL_RANGE = re.compile(r"\s*(?:지상)?\s*(\d{1,2})\s*(?:F|층)\s*~\s*(?:지상)?\s*(\d{1,2})\s*(?:F|층)(?:\s|$)")


def _said_floors(it, stated_floors):
    """일람표 칸이 말하는 층 → 집합. 'N개소 (지상…층)'·'지상…층 외부창호 = N EA' 글, 없으면 칸 안에 하나뿐인 '2F~6F …' 줄.
    층을 낱낱이 늘어놓은 '해당층' 주기는 쓰지 않는다(일부만 읽히면 거짓 표시가 난다: R현장AW-58)."""
    st = stated_floors(it)
    want = set(st[1]) if st else set()
    if not want:
        sheet, reg = getattr(it, "region_sheet", None), getattr(it, "region", None)
        if sheet is not None and reg:
            x0, y0, x1, y1 = reg
            hit = [m for m in (_CELL_RANGE.match(t.text) for t in sheet.texts if x0 <= t.cx <= x1 and y0 <= t.cy <= y1 + 0.4 * (y1 - y0)) if m]   # 층 줄은 부호 아래에 있다
            if len(hit) == 1:
                a, b = sorted(map(int, hit[0].groups()))
                want = {f"{i}F" for i in range(a, b + 1)}
    return want


def outside_listed(items, plan_counts, stated_floors, diag):
    if not on("해당층밖표시"):
        return
    frames = getattr(plan_counts, "plan_frames", [])
    for it in items:
        per = plan_counts.get(it.code)
        if not per or getattr(it, "layout", "") == "doorlist":
            continue
        want = _said_floors(it, stated_floors)
        upper = {f: n for f, n in per.items() if n and re.fullmatch(r"\d+F", f)}
        out = sorted((f for f in upper if f not in want), key=lambda f: int(f[:-1]))
        if not want or not out or not set(upper) & want:
            continue                                  # 말이 없거나 한 층도 안 겹치면(글을 잘못 읽었을 수 있음) 말하지 않는다
        bare = 0
        for f, fl, tg in frames:
            if set(fl) & set(out):
                for t in tg:
                    if t[0] == it.code:
                        h = max(t[3].y1 - t[3].y0, 1)
                        bare += not _door_of(f, t[3].cx, t[3].cy, h)
        msg = (f"일람표가 적은 층({min(want, key=lambda f: int(f[:-1]))}~{max(want, key=lambda f: int(f[:-1]))}) 밖에 부호: "
               + ", ".join(f"{f} {upper[f]}곳" for f in out) + " (세었음) → 그 자리에 창·문이 그려져 있는지 확인"
               + (f"; {bare}곳은 가까이에 문 열림 선이 없음" if bare else ""))
        prev = plan_counts.floor_rule.get(it.code)
        plan_counts.floor_rule[it.code] = (prev + "; " if prev else "") + msg
        diag.append(f"{it.code}: {msg}")


# ── 6. 한 장에 같이 그린 '기준층' 소제목 그림 ──────────
_TYPICAL_SUB = re.compile(r"\s*기준층\s*(?:창호)?\s*평면도\s*")
_RANGE = re.compile(r"(?<![A-Za-z0-9])(?!0\d-)(\d{1,2})\s*(?:층|F)?\s*[~\-]\s*(?:지상)?\s*(\d{1,2})\s*(?:층|F)")


# 동 이름: '101동', 'A동', '가동'. '공동주택'·'아동' 같은 낱말의 '동'은 세지 않는다
_DONG = re.compile(r"(\d{1,4}|(?<![A-Za-z0-9])[A-Za-z]|(?<![가-힣])[가나다라마바])\s*동(?![측편쪽])")   # '8F 동측'은 동이 아니다


def _by_dong(title):
    """'101동 3~5층, 102동 4~6층' → 동 → 범위들. 동 이름 바로 뒤에 이어 적은 범위가 그 동의 것."""
    out, cur, fresh = defaultdict(set), [], True
    marks = sorted([(m.start(), m, True) for m in _DONG.finditer(title)] + [(m.start(), m, False) for m in _RANGE.finditer(title)],
                   key=lambda x: x[0])
    if marks and not marks[0][2]:      # '3~5층(101동), 4~6층(102동)' 처럼 범위가 앞서면 어느 동 것인지 모른다
        return out
    for _, m, is_dong in marks:
        if is_dong:
            cur = ([] if fresh else cur) + [m[1].upper()]
            fresh = False
        else:
            fresh = True
            for d in cur:
                out[d].add((int(m[1]), int(m[2])))
    return out


def _typical_range(titles, dong=None):
    """일반 평면도 제목 가운데 층 범위를 적은 것 → 층 목록. 범위마다 층 수가 같고 제목이 한 가지일 때만.
    범위가 서로 다르면 dong(이 그림의 동)에 적힌 범위가 하나일 때만 그것을 쓴다."""
    got, per = set(), defaultdict(set)
    for t in titles:
        if re.search(r"지하|확대|상세|단위|옥탑|지붕|(?<![A-Za-z])PH|(?<![A-Za-z])B[\s\-]?\d", t or "", re.I):
            continue
        rs = [tuple(map(int, m)) for m in _RANGE.findall(t or "")]
        if rs:
            got.add(tuple(rs))
            for d, v in _by_dong(t).items():
                per[d] |= v
    if len(got) != 1:
        return None
    rs = next(iter(got))
    if dong and per and dong not in per:
        return None                                   # 제목의 범위는 다른 동 것
    pick = {rs[0]} if len(set(rs)) == 1 else per.get(dong, set())
    if len(pick) != 1 or len({b - a for a, b in rs}) != 1:
        return None                                   # 어느 범위가 이 그림의 '기준층'인지 모른다
    a, b = next(iter(pick))
    if b <= a:
        return None
    return [f"{i}F" for i in range(a, b + 1)]


def _shared_range(titles, sheet):
    """한 그림이 층 이름이 다른 여러 동의 기준층일 때(예: '101동 지상3~6층 / 102동 지상2~5층'): (첫 동의 층 목록, 동별 범위 글).
    이 장 제목(sheet)이 그 동들을 모두 말하고 층 수가 같을 때만. 층 이름은 첫 동 것이고 층 수만 맞다."""
    here = {d.upper() for d in _DONG.findall(sheet)}
    got = {}
    for t in titles:
        if re.search(r"지하|확대|상세|단위|옥탑|지붕|(?<![A-Za-z])PH|(?<![A-Za-z])B[\s\-]?\d", t or "", re.I) or not _RANGE.search(t or ""):
            continue
        for d, v in _by_dong(t).items():
            got.setdefault(d.upper(), set()).update(v)
    if len(here) < 2 or set(got) != here or any(len(v) != 1 for v in got.values()):
        return None, ""
    rs = {d: next(iter(v)) for d, v in got.items()}
    if len({b - a for a, b in rs.values()}) != 1 or min(b - a for a, b in rs.values()) < 1:
        return None, ""
    a, b = rs[min(rs)]
    return [f"{i}F" for i in range(a, b + 1)], ", ".join(f"{d}동 {x}~{y}층" for d, (x, y) in sorted(rs.items()))


def _blank_cut(f, lo, hi):
    """lo~hi 사이에서 선이 없는 가장 넓은 세로 빈틈의 가운데(두 평면 그림의 경계). 없으면 None."""
    wide = 0.5 * (f.bounds[2] - f.bounds[0])          # 장을 가로지르는 테두리 선은 뺀다
    best, end = (1000, None), None
    for a, b in sorted((min(s[0], s[2]), max(s[0], s[2])) for s in f.segments if abs(s[2] - s[0]) < wide):
        if end is not None and a - end > best[0] and lo < (a + end) / 2 < hi:
            best = (a - end, (a + end) / 2)
        end = b if end is None else max(end, b)
    return best[1]


def typical_subplan(plan_counts, titles, diag):
    if not on("기준층소제목"):
        return
    frames = list(getattr(plan_counts, "plan_frames", []))
    fc = getattr(plan_counts, "frame_counts", {})
    for k, (f, fl, tg) in enumerate(frames):
        subs = [t for t in f.texts if _TYPICAL_SUB.fullmatch(t.text or "")]
        if len(subs) != 1 or len(fl) != 1 or "기준층" in (f.title or ""):
            continue
        sub = subs[0]
        h = sub.y1 - sub.y0
        own = [t for t in f.texts if t is not sub and "평면도" in t.text and abs((t.y1 - t.y0) - h) <= 0.2 * h
               and abs(t.cy - sub.cy) <= h and t.cx < sub.cx]
        if len(own) != 1:
            continue
        cut = (own[0].cx + sub.cx) / 2
        moved = [t for t in tg if t[3].cx > cut]
        if not moved:
            continue
        # 제목이 치우쳐 있으면 가운데 선이 옆 평면을 지난다. 그림의 빈틈으로 갈라도 같게 나뉠 때만 가른다
        gap = _blank_cut(f, own[0].cx, sub.cx)
        if gap is None or moved != [t for t in tg if t[3].cx > gap]:
            diag.insert(0, f"주의: '{f.title}' (도곽 {f.index}) 안의 '기준층' 그림을 옆 평면과 가를 경계를 정하지 못해 "
                           f"모두 {fl[0]} 로 한 번만 셈 → 개수 확인")
            continue
        cut = gap
        dongs = {d.upper() for d in _DONG.findall(f"{own[0].text} {f.title}")}
        pre = fl[0].rpartition(" ")[0]                # 여러 동이면 층 이름이 '101동 1F' 꼴
        if pre and not dongs:
            dongs = {d.upper() for d in _DONG.findall(pre)}
        floors = _typical_range(titles, dongs.pop() if len(dongs) == 1 else None)
        said = ""
        if not floors and not pre:
            floors, said = _shared_range(titles, f"{own[0].text} {f.title}")
        if floors and pre:
            floors = [f"{pre} {x}" for x in floors]
        used = {x for g, fl2, _ in plan_counts.plan_frames for x in fl2}      # 앞 장의 '기준층'이 차지한 층 포함
        if said:
            used |= {x.split(" ")[-1] for x in used}      # 동마다 따로 그린 장('101동 3F')이 이미 있으면 겹친다
        if not floors or used & set(floors):
            diag.insert(0, f"주의: '{f.title}' (도곽 {f.index}) 안의 '기준층' 그림 부호 {len(moved)}개를 {fl[0]} 로 한 번만 셈 — "
                           "기준층이 몇 층인지 정하지 못함 → 개수 확인")
            continue
        cnt = Counter(t[0] for t in moved)
        for code, n in cnt.items():
            plan_counts[code][fl[0]] -= n
            if plan_counts[code][fl[0]] <= 0:
                del plan_counts[code][fl[0]]
            for x in floors:
                plan_counts[code][x] += n
            if getattr(plan_counts, "alt", None) is not None:
                plan_counts.alt[code] += n * (len(floors) - 1)
            msg = (f"'{f.title}' 안의 '기준층' 그림 {n}곳은 {floors[0]}~{floors[-1]}({len(floors)}개 층)에 셈 "
                   "(층은 일반 평면도 제목에서" + (f": {said}, 층 수만 같음" if said else "") + "), 확인")
            prev = plan_counts.floor_rule.get(code)
            plan_counts.floor_rule[code] = (prev + "; " if prev else "") + msg
            diag.append(f"{code}: {msg}")
        if fl in fc:
            fc[fl][1].subtract(cnt)
        plan_counts.plan_frames[k] = (f, fl, [t for t in tg if t[3].cx <= cut])
        tfl = tuple(floors)
        fc[tfl] = (f.index, cnt)
        plan_counts.plan_frames.append((f, tfl, moved))
        side = dict(getattr(plan_counts, "sub_side", None) or {})
        side[(id(f), tuple(fl))] = (-math.inf, cut)
        side[(id(f), tfl)] = (cut, math.inf)
        plan_counts.sub_side = side
