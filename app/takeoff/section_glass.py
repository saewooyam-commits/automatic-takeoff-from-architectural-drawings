"""v67: 고정창이 섞인 이중창의 띠별 유리 겹수를 단면도에서 읽는다(rules.json 자료추정.유리행.단면겹수. 끄면 앞 버전과 같다).

일람표 그림으로는 '위 미서기만 이중, 아래 고정은 한 겹' 인 창과 '안쪽 창이 전체 높이라 위아래 모두 두 겹' 인 창이 똑같이 보인다.
자기 칸의 글로 정하지 못해 표시만 남은 창(twin.py 의 '고정창 겹수 확인', glass_row 의 '겹수 확인 — 두 겹인 부분이 있으면')에 한해,
단면도에서 그 창의 유리 띠를 찾아 띠마다 안팎 몇 장인지 세고, 아래 조건을 모두 지나면 띠별 겹수(it.glass_bands)를 붙인다. 하나라도 모자라면 앞 값·표시 그대로다.

 1. 일람표 그림의 부분 높이 치수(합 = 창 높이)로 띠를 정하고, 그림의 유리 칸이 모두 한 띠 안에 든다.
 2. 제목에 '단면' 이 든 도곽만, 치수 글과 그려진 길이가 1:1 인 도곽만 본다(배율이 다른 상세도는 읽지 않는다).
 3. 유리 띠 = 높이 범위가 같은 세로선 2개 이상(폭 0.6T ~ 60, 같은 간격으로 더 이어지는 선열은 버린다). 띠가 둘인 창만. 창 높이·띠에 맞는 놓임을 밑면 후보마다 모두 놓아 보고,
    가로틀 자리가 띠 경계와 60 안에서 맞고, 유리가 창 높이 밖으로 이어지지 않고, 놓임 경계가 다른 띠를 자르지 않고, 안팎 유리가 창틀 폭 안인 것만 남긴다.
 4. 한 띠에 유리가 세 장 이상이면 보류. 두 장인 띠의 안팎 유리 중심 간격이 90 미만(한 겹 미서기의 레일 두 줄일 수 있다)이거나 170 초과(따로 선 두 창)이면 보류.
    같은 가로 자리에 높이가 겹치는 두 줄이 둘 이상이면(유리 아닌 선이 섞였을 수 있다) 보류.
 5. 부호와 잇기: 단면의 창에서 가장 가까운 격자 기호(X1·Y2, 보조 격자 X1' 는 다른 이름) → 창호평면도에서 그 격자선에 붙은 부호 가운데 높이·띠가 같은 부호가 이 부호 하나뿐일 때만.
    그 격자선에 높이·띠를 모르는 부호(일람표에 없거나, 높이가 같은데 띠를 못 읽었고 그림에 가로틀이 있을 수 있는 것)가 있으면 잇지 않는다.
    단면이 아닌 보기(평면·입면·정면·배면·측면)의 그림은 읽지 않는다.
 6. 이어진 자리가 둘 이상이고 띠마다 유리 장수가 모든 자리에서 같아야 한다.
 7. 위아래 모두 두 장인데 안쪽 유리도 가로틀에서 끊긴 그림이면(같은 짝 그림을 위아래로 복사했을 수 있다) 정하지 않는다.

띠별 겹수를 따로 확인한 현장이 없어 '확신 낮음' 을 붙인다. 좌표는 위가 +y 가 되게 뒤집어 쓴다(도곽 좌표는 아래로 갈수록 y 가 커진다)."""
import collections
import re

from . import derived as D
from . import glass_row as R

FLAG = "단면도로 띠별 겹수 확정"
LOW = "띠별 겹수를 따로 확인한 현장 없음, 확신 낮음"
_GRID = re.compile(r"[XY]\d{1,2}(?:['′’`]|-\d{1,2}|[A-Z])?")      # 보조 격자(X1', X1-1, X1A)는 X1 과 다른 이름으로 읽는다
_VIEW = ("평면", "입면", "단면", "정면", "배면", "측면")
_OTHER_VIEW = tuple(k for k in _VIEW if k != "단면")
GAP_MIN, GAP_MAX = 90, 170          # 두 장인 띠의 안팎 유리 중심 간격(이보다 좁으면 한 겹 미서기의 레일 두 줄, 넓으면 따로 선 두 창일 수 있다)
OP_MAX = 300                        # 한 자리에 유리 띠가 이보다 많이 몰려 있으면 창 하나의 단면이 아니다(읽지 않는다)
WALL_TOL = 1400                     # 창호평면도에서 부호가 격자선에 붙었다고 보는 거리


def conf(rules):
    c = R.conf(rules).get("단면겹수")
    return c if isinstance(c, dict) else {}


def on(rules):
    return D.v67_switch(rules, "단면겹수")


def clear(items):
    for it in items:
        if hasattr(it, "glass_bands"):
            del it.glass_bands


# ---------------------------------------------------------------------------------------------------------------- 일람표 쪽: 띠, 유리 두께, 창틀 폭
def item_bands(it):
    """일람표 그림의 부분 높이 치수로 읽은 띠 높이(아래→위, mm) 또는 None. 자기 그림 칸 안의 세로 치수 가운데 이어 붙은 것의 합이 창 높이와 같은 한 벌."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg or not it.width or not it.height:
        return None
    ds = []
    for d in getattr(sh, "dims", None) or ():
        if d["o"] == "v" and rg[0] <= d["tx"] <= rg[2] and rg[1] <= d["ty"] <= rg[3] and d.get("val"):
            try:
                ds.append((min(d["span"]), max(d["span"]), float(d["val"]), d["tx"]))
            except (TypeError, ValueError):
                continue                            # 숫자가 아닌 치수 글(EQ 등)은 건너뛴다
    got = set()
    tol_x = 0.02 * (rg[2] - rg[0])
    for a in ds:
        col = sorted(q for q in ds if abs(q[3] - a[3]) <= tol_x)
        for i in range(len(col)):
            run = [col[i]]
            for q in col[i + 1:]:
                if abs(q[0] - run[-1][1]) <= 0.02 * (q[1] - q[0]):
                    run.append(q)
            for n in range(2, len(run) + 1):
                if abs(sum(q[2] for q in run[:n]) - it.height) <= 1:
                    got.add(tuple(round(q[2]) for q in reversed(run[:n])))      # 도곽은 아래로 갈수록 y 가 크다 → 뒤집어 아래→위
    if len(got) != 1:
        return None
    bands = list(got.pop())
    return bands if all(b >= R.BAND_MIN for b in bands) else None


def glass_thick(label):
    m = re.match(r"(\d{1,2}(?:\.\d+)?)T\b", label or "")
    return float(m.group(1)) if m else None


def frame_depth(it):
    """자기 칸 글의 플라스틱 창틀 폭(mm) 또는 None."""
    for s in (getattr(it, "frame", "") or "", getattr(it, "spec_text", "") or ""):
        for part in re.split(r"[/\n]", s):
            if R._PVC.search(part):
                d = R._pvc_depth(part)
                if d and 100 <= d <= 400:
                    return d
    return None


# ---------------------------------------------------------------------------------------------------------------- 단면 쪽: 유리 띠
def _vsegs(segs, lmin=250, lmax=3200):
    V = set()
    for s in segs:
        a, c, e, g = (float(q) for q in s[:4])
        if abs(a - e) < 0.5 and lmin < abs(c - g) < lmax:
            V.add((round(a, 1), round(min(c, g), 1), round(max(c, g), 1)))
    return sorted(V)


def _bundles(V, tmin=3, tmax=45, ytol=3, gap=None):
    """높이 범위가 같은(±ytol) 세로선이 tmin~tmax 안에 2개 이상 → (x0, x1, y0, y1, 선 수)."""
    by = collections.defaultdict(list)
    for x, y0, y1 in V:
        by[(round(y0 / ytol), round(y1 / ytol))].append((x, y0, y1))
    out, used = [], set()
    for k in sorted(by):
        if k in used:
            continue
        g = list(by[k])
        used.add(k)
        for dk in ((0, 1), (1, 0), (1, 1), (1, -1)):
            k2 = (k[0] + dk[0], k[1] + dk[1])
            if k2 in by and k2 not in used:
                g += by[k2]
                used.add(k2)
        g.sort()
        cur, chain = [g[0]], False                 # chain: 폭 한계를 넘어서도 같은 간격으로 이어지는 선열(루버·해치) — 잘라 쓰지 않고 통째로 버린다
        for v in g[1:] + [None]:
            if v is not None and v[0] - cur[0][0] <= tmax and (gap is None or v[0] - cur[-1][0] <= gap):
                cur.append(v)
                continue
            runs_on = v is not None and gap is not None and v[0] - cur[-1][0] <= gap
            if len(cur) >= 2 and cur[-1][0] - cur[0][0] >= tmin and not chain and not runs_on:
                out.append((cur[0][0], cur[-1][0], cur[0][1], cur[0][2], len(cur)))
            chain = runs_on
            cur = [v]
    return sorted(out)


def strips(segs, T, wmax=60, V=None):
    """유리·짝 띠: 폭 0.6T ~ wmax. 선 사이가 1.4T 를 넘으면 다른 띠. (두 줄뿐인 넓은 띠는 유리 근거가 없어 넣지 않는다.)"""
    V = _vsegs(segs) if V is None else V
    return sorted(b for b in _bundles(V, 3, wmax, gap=1.4 * T) if 0.6 * T <= b[1] - b[0] <= wmax)


def _openings(B, xgap=450, ygap=350):
    B = list(B)
    par = list(range(len(B)))

    def f(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for i, a in enumerate(B):
        for j in range(i + 1, len(B)):
            b = B[j]
            if b[0] - a[1] > xgap:
                break
            if a[0] - b[1] > xgap:
                continue
            if min(a[3], b[3]) - max(a[2], b[2]) > -ygap:
                par[f(i)] = f(j)
    g = collections.defaultdict(list)
    for i, b in enumerate(B):
        g[f(i)].append(b)
    return [sorted(v) for v in g.values()]


def _union(iv):
    tot, end = 0.0, None
    for a, b in sorted(iv):
        if end is None or a > end:
            tot, end = tot + (b - a), b
        elif b > end:
            tot, end = tot + (b - end), b
    return tot


def _planes_at(S, a, b, need=0.55, xsep=8):
    """높이 a~b 띠를 need 이상 덮는 서로 다른 가로 자리 [(x0, x1)] 와, 같은 가로 자리에 높이가 겹치는 띠가 둘 이상 있었는가(어느 것이 유리인지 모른다).
    같은 가로 자리의 조각은 합쳐서 보되 덮은 길이는 겹친 구간을 한 번만 센다."""
    col, amb = [], False
    for s in sorted(S):
        lo, hi = max(s[2], a), min(s[3], b)
        if hi - lo <= 0:
            continue
        for c in col:
            if s[0] <= c[1] + xsep and s[1] >= c[0] - xsep:
                if any(min(hi, q[1]) - max(lo, q[0]) > 50 for q in c[2]):
                    amb = True
                c[0], c[1] = min(c[0], s[0]), max(c[1], s[1])
                c[2].append((lo, hi))
                break
        else:
            col.append([s[0], s[1], [(lo, hi)]])
    return [(c[0], c[1]) for c in col if _union(c[2]) >= need * (b - a)], amb


def fits(op, H, bands, depth=260, tie=60, gapmin=GAP_MIN, gapmax=GAP_MAX):
    """창 자리 하나(유리 띠 묶음 op)에서 창 높이 H·띠 bands(아래→위)에 맞는 놓임을 밑면 후보마다 모두 놓아 본다.
    → [{y0, y1, x0, x1, planes: 띠마다 유리 장수, cross: 모든 가로틀을 넘어 한 장으로 이어진 유리(폭·선 수가 다른 유리 띠와 같은 것)가 있는가,
        narrow / wide: 두 장인 띠의 안팎 간격이 좁은가 / 넓은가, amb: 같은 가로 자리에 높이가 겹치는 띠가 있는가}] (같은 자리·같은 장수는 하나로, 표시는 조심스러운 쪽으로 합친다)."""
    out = {}
    if len(op) > OP_MAX:
        return []
    for y0c in sorted({s[2] for s in op}):
        for fr in (20, 40, 60, 80, 100, 130, 170):
            y0 = y0c - fr
            y1 = y0 + H
            ins = [s for s in op if s[2] >= y0 - 1 and s[3] <= y1 + 1]
            if not ins:
                continue
            inset, q0 = set(ins), ins[0][0]
            if any(min(s[3], y1) - max(s[2], y0) > 50 and abs(s[0] - q0) <= 400 and s not in inset for s in op):
                continue                            # 놓임 경계가 다른 유리 띠를 자른다
            res, y, amb = [], y0, False
            for h in bands:
                pl, am = _planes_at(ins, y, y + h)
                res.append(pl)
                amb = amb or am
                y += h
            if not all(res) or max(len(p) for p in res) < 2:
                continue                            # 모든 띠에 유리가 있고, 적어도 한 띠는 두 장(입면도의 멀리언 한 줄은 아니다)
            if max(s[3] for s in ins) - min(s[2] for s in ins) < H - 330:
                continue                            # 유리 범위가 창 높이에 견줘 너무 짧다
            yb, ok = y0, True
            for h in bands[:-1]:
                yb += h
                lo = [t[3] for t in ins if abs(t[3] - yb) <= 170]
                hi = [t[2] for t in ins if abs(t[2] - yb) <= 170]
                if not lo or not hi or abs((max(lo) + min(hi)) / 2 - yb) > tie:
                    ok = False                      # 가로틀 가운데가 일람표 띠 경계와 맞지 않는다
            if not ok:
                continue
            xs = {(round(q[0] / 2), round(q[1] / 2)) for q in ins}
            if any((abs(t[2] - y1) <= 260 or abs(t[3] - y0) <= 260) and t not in inset
                   and any((round(t[0] / 2) + i, round(t[1] / 2) + j) in xs for i in (-1, 0, 1) for j in (-1, 0, 1)) for t in op):
                continue                            # 같은 가로 자리의 유리가 창 높이 밖으로 바로 이어진다(커튼월)
            x0, x1 = min(s[0] for s in ins), max(s[1] for s in ins)
            if x1 - x0 > depth:
                continue                            # 안팎 유리가 창틀 폭 안에 있어야 한다
            yb, cross = y0, True
            for h in bands[:-1]:
                yb += h
                over = [t for t in ins if t[2] < yb - 200 and t[3] > yb + 200]
                cross = cross and any(any(q is not t and q not in over and abs((q[1] - q[0]) - (t[1] - t[0])) <= 2 and q[4] == t[4] for q in ins) for t in over)
            gaps = [abs((p[1][0] + p[1][1]) / 2 - (p[0][0] + p[0][1]) / 2) for p in res if len(p) == 2]
            narrow, wide = any(g < gapmin for g in gaps), any(g > gapmax for g in gaps)
            pl = tuple(len(p) for p in res)
            key = next((k for k, v in out.items() if k[1] == pl and abs(v["y0"] - y0) <= 0.5 * H), (len(out), pl))      # 같은 창을 밑면 후보만 달리해 놓은 것은 하나로
            v = out.setdefault(key, {"y0": y0, "y1": y1, "x0": x0, "x1": x1, "planes": pl, "cross": cross, "narrow": narrow, "wide": wide, "amb": amb})
            v["cross"], v["narrow"], v["wide"], v["amb"] = v["cross"] and cross, v["narrow"] or narrow, v["wide"] or wide, v["amb"] or amb
    return list(out.values())


# ---------------------------------------------------------------------------------------------------------------- 도곽 고르기, 잇기
def _texts(f):
    """(가운데 x, 가운데 y(위가 +), 글)"""
    return [((t.x0 + t.x1) / 2, -(t.y0 + t.y1) / 2, (t.text or "").strip()) for t in f.texts]


def true_scale(f, need=3):
    """도곽의 치수 글과 그려진 길이가 1:1 인가(치수 need 개 이상, 그 8할 이상이 2% 안에서 같다)."""
    r = []
    for d in getattr(f, "dims", None) or ():
        try:
            n, v = abs(d["span"][1] - d["span"][0]), float(d["val"])
        except Exception:
            continue
        if v > 100 and n > 0:
            r.append(n / v)
    return len(r) >= need and sum(abs(x - 1) <= 0.02 for x in r) >= 0.8 * len(r)


def section_frames(frames):
    out = []
    for f in frames:
        t = re.sub(r"\s", "", f.title or "")
        if "단면" in t and not any(k in t for k in _OTHER_VIEW):
            out.append(f)
    return out


def _view_names(tx):
    """보기 이름 글 [(x, y, 종류)]: 종류가 하나로 읽히는 짧은 글만. 둘째 값: 단면이 아닌 보기 이름(평면·입면·정면·배면·측면)이 이 도곽에 있는가."""
    names, other = [], False
    for px, py, s in tx:
        u = re.sub(r"\s", "", s)
        k = [k for k in _VIEW if k in u]
        if not k or len(u) > 30:
            continue
        other = other or any(q != "단면" for q in k)
        if len(k) == 1:
            names.append((px, py, k[0]))
    return names, other


def _view(tx, x, y0, names=None):
    """창 자리 아래에서 가장 가까운 보기 이름('…단면도'·'…평면도'·'…입면도'·'…측면도')의 종류 또는 None."""
    c = []
    for px, py, k in (_view_names(tx)[0] if names is None else names):
        dx, dy = abs(px - x), y0 - py
        if dy < -200 or dx > 20000:
            continue
        c.append((dx + dy, k))
    return min(c)[1] if c else None


def _grids(tx):
    g = collections.defaultdict(list)
    for px, py, s in tx:
        if _GRID.fullmatch(s):
            g[s].append((px, py))
    return g


def _near_grid(tx, x, reach=2500, y=None, grids=None, rowtol=3000):
    """단면에서 창에 가장 가까운 격자 기호(가로 거리 reach 안, 둘째로 가까운 것보다 뚜렷이 가까울 때만) 또는 None.
    격자 기호가 여러 줄(높이가 다른 줄)에 있으면 한 도곽에 단면이 위아래로 여럿이다 — 창 높이 y 에 가장 가까운 줄의 기호만 본다(y 를 모르면 정하지 않는다)."""
    g = _grids(tx) if grids is None else grids
    pts = [(p[0], p[1], k) for k, v in g.items() for p in v]
    rows = []
    for p in sorted(pts, key=lambda p: p[1]):
        if rows and p[1] - rows[-1][-1][1] <= rowtol:
            rows[-1].append(p)
        else:
            rows.append([p])
    if len(rows) > 1:
        if y is None:
            return None
        d = sorted((min(abs(p[1] - y) for p in r), i) for i, r in enumerate(rows))
        if d[1][0] - d[0][0] < rowtol:
            return None
        pts = rows[d[0][1]]
    c = sorted((abs(p[0] - x), p[2]) for p in pts)
    c = [q for i, q in enumerate(c) if q[1] not in [w[1] for w in c[:i]]]
    if not c or c[0][0] > reach or (len(c) > 1 and c[1][0] - c[0][0] < 500):
        return None
    return c[0][1]


def _line_dir(g, name, same=1000):
    """격자선 name 의 방향: "세로"(같은 x) / "가로"(같은 y) / None(못 정함).
    같은 이름이 두 곳(선의 양 끝)에 있으면 그 두 점이 놓인 방향, 한 곳뿐이면 같은 계열의 다른 이름들이 늘어선 방향과 직각."""
    pts = g.get(name) or []
    dx = max(p[0] for p in pts) - min(p[0] for p in pts) if pts else 0
    dy = max(p[1] for p in pts) - min(p[1] for p in pts) if pts else 0
    if len(pts) >= 2 and (dx > same or dy > same):
        return "세로" if dx <= same < dy else "가로" if dy <= same < dx else None
    fam = [v[0] for k, v in g.items() if k[0] == name[0] and v]
    if len(fam) < 2:
        return None
    fx, fy = max(p[0] for p in fam) - min(p[0] for p in fam), max(p[1] for p in fam) - min(p[1] for p in fam)
    return "세로" if fx > 3 * fy else "가로" if fy > 3 * fx else None


def _wall_codes(plan_frames, name, tol=WALL_TOL, cache=None):
    """창호평면도마다 격자선 name 에 붙은(tol 안) 부호들. 격자선의 방향을 못 정한 평면도가 하나라도 있으면 None(잇지 않는다)."""
    if cache is not None and name in cache:
        return cache[name]
    out = set()
    for f, _fl, tags in plan_frames or ():
        g = _grids(_texts(f))
        if name not in g:
            continue
        way = _line_dir(g, name)
        if way is None:
            out = None
            break
        for t in tags:
            x, y = t[3].cx, -t[3].cy
            if any((abs(x - p[0]) if way == "세로" else abs(y - p[1])) <= tol for p in g[name]):
                out.add(t[0])
    if cache is not None:
        cache[name] = out
    return out


def _rows(it):
    """일람표 그림의 유리 칸이 위아래 몇 줄인가(가로틀이 있는 창인지). 못 읽으면 None."""
    rs = []
    try:
        D.pane_perimeter(it, rects=rs)
    except Exception:
        return None
    if not rs:
        return 0
    n, end = 0, None
    for a, b in sorted((min(r[1], r[3]), max(r[1], r[3])) for r in rs):
        if end is None or a >= end - 60:
            n, end = n + 1, b
        else:
            end = max(end, b)
    return n


def _maybe_same(c, it, bands, by_size, by_code, memo):
    """같은 격자선의 다른 부호 c 가 이 창과 같은 높이·띠일 수 있는가: True(같다) / False(다르다) / None(모른다 — 일람표에 없거나, 높이는 같은데 띠를 못 읽었고 그림에 가로틀이 있을 수 있다)."""
    if c == it.code:
        return True
    if c not in by_size:
        return None
    h, b = by_size[c]
    if abs(h - it.height) > 1:
        return False
    if b is not None:
        return b == tuple(bands)
    if c not in memo:
        memo[c] = _rows(by_code[c]) if c in by_code else None
    return False if memo[c] in (0, 1) else None    # 유리 칸이 없거나 한 줄뿐인 그림(가로틀 없는 문·창)은 띠가 둘인 이 창일 수 없다


def candidates(items):
    """자기 칸 글로 겹수를 정하지 못해 표시만 남은, 고정창이 섞인 미서기창 → [(it, 유리 이름)]."""
    out = []
    for it in items:
        tw, gr = getattr(it, "glass_twin", None), getattr(it, "glass_row", None)
        if tw and tw.get("state") == "확인" and tw.get("fixed") and not tw.get("error"):
            lab = D._glass_name(it, D.spec_of(it))
        elif gr and gr.get("state") == "채움" and gr.get("layers") == 1 and getattr(it, "glass_row_ply", None) == "일부":
            lab = gr.get("label")
        else:
            continue
        if lab and not getattr(it, "pieces", None) and getattr(it, "glass_review", None) is None:
            out.append((it, lab))
    return out


def read(it, label, frames, plan_frames, by_size, cache, by_code=None):
    """부호 하나 → (띠 [(높이, 겹수)] 또는 None, 까닭 글, 자리 수, 도곽 제목들)."""
    bands = item_bands(it)
    T = glass_thick(label)
    if not bands or len(bands) < 2:
        return None, "일람표 그림에서 띠 높이(부분 높이 치수의 합 = 창 높이)를 읽지 못함", 0, []
    if len(bands) != 2:
        return None, "띠가 셋 이상인 창은 단면도로 겹수를 정하지 않음", 0, []
    if not T:
        return None, "유리 두께를 몰라 단면의 유리 띠를 가리지 못함", 0, []
    rs = []
    D.pane_perimeter(it, rects=rs)
    edge = [sum(bands[:i]) for i in range(len(bands) + 1)]
    if not rs or not all(any(it.height - max(r[1], r[3]) >= lo - 60 and it.height - min(r[1], r[3]) <= hi + 60 for lo, hi in zip(edge, edge[1:])) for r in rs):
        return None, "일람표 그림의 유리 칸이 치수의 띠와 맞지 않음", 0, []
    depth = (frame_depth(it) or 250) + 10
    seen, found, skipped, unsure = [], [], [], set()
    walls, memo = cache.setdefault("walls", {}), cache.setdefault("rows", {})
    for f in frames:
        if not true_scale(f):
            skipped.append(f.title)
            continue
        if ("f", id(f)) not in cache:              # 도곽마다 한 번: 세로선, 글, 격자 기호, 보기 이름
            tx = _texts(f)
            cache[("f", id(f))] = (_vsegs([(float(q[0]), -float(q[1]), float(q[2]), -float(q[3])) for q in f.segments]), tx, _grids(tx), _view_names(tx))
        V, tx, grids, (names, other) = cache[("f", id(f))]
        key = (id(f), T)
        if key not in cache:
            cache[key] = _openings(strips(None, T, V=V))
        for op in cache[key]:
            if max(q[3] for q in op) - min(q[2] for q in op) < it.height - 400:
                continue
            for p in fits(op, it.height, bands, depth):
                v = _view(tx, p["x0"], p["y0"], names)
                if v != "단면" and (v is not None or other):
                    continue                        # 단면이 아닌 보기의 그림. 보기 이름을 못 찾은 자리는 그 도곽에 단면 아닌 보기 이름이 없을 때만 본다
                g = _near_grid(tx, (p["x0"] + p["x1"]) / 2, y=(p["y0"] + p["y1"]) / 2, grids=grids)
                codes = _wall_codes(plan_frames, g, cache=walls) if g else None
                seen.append(p)
                if not codes or it.code not in codes:
                    continue
                kind = {c: _maybe_same(c, it, bands, by_size, by_code or {}, memo) for c in codes}
                if any(k is None for k in kind.values()):
                    unsure.update(c for c, k in kind.items() if k is None)
                    continue                        # 같은 격자선에 높이·띠를 모르는 다른 부호가 있다: 이 단면이 그 부호의 것일 수 있다
                if sorted(c for c, k in kind.items() if k) == [it.code]:
                    found.append(dict(p, frame=f.title, grid=g))
    where = list(dict.fromkeys(p["frame"] for p in found))
    if not found:
        why = "단면도에서 이 창의 높이·띠에 맞는 자리를 찾지 못함" if not seen else f"단면도에 높이·띠가 맞는 자리 {len(seen)}곳이 있으나 격자 기호와 창호평면도로 이 부호 하나에 잇지 못함"
        if unsure:
            why += f"(같은 격자선에 높이·띠를 모르는 부호 {', '.join(sorted(unsure)[:5])})"
        if skipped and not seen:
            why += f"(치수와 그려진 길이가 1:1 인지 확인하지 못해 읽지 않은 단면 도곽 {len(skipped)}장)"
        return None, why, 0, where
    kinds = {p["planes"] for p in found}
    # 같은 자리(겹치는 높이 범위)에서 장수가 다르게 읽히는 놓임이 있으면 못 정한다
    if len(kinds) != 1:
        return None, f"단면도의 자리마다 띠별 유리 장수가 다름({', '.join('/'.join(map(str, k)) for k in sorted(kinds))}, 아래→위)", len(found), where
    if len(found) < 2:
        return None, "단면도에서 이 부호로 이어진 자리가 한 곳뿐", len(found), where
    pl = found[0]["planes"]
    if max(pl) > 2:
        return None, f"단면도의 한 띠에 유리가 세 장 이상({'/'.join(map(str, pl))})", len(found), where
    if any(p["amb"] for p in found):
        return None, "단면도의 같은 가로 자리에 높이가 겹치는 세로 두 줄이 둘 이상(어느 것이 유리인지 못 가림)", len(found), where
    if any(p["narrow"] for p in found):
        return None, f"단면도의 안팎 유리 중심 간격이 {GAP_MIN} 미만(한 겹 미서기의 레일 두 줄일 수 있음)", len(found), where
    if any(p["wide"] for p in found):
        return None, f"단면도의 안팎 유리 중심 간격이 {GAP_MAX} 초과(따로 선 두 창일 수 있음)", len(found), where
    if min(pl) == 2 and not all(p["cross"] for p in found):
        return None, "단면도에서 위아래 모두 두 장이나 안쪽 유리도 가로틀에서 끊긴 그림이거나 가로틀을 넘는 띠가 다른 유리 띠와 폭이 다름(같은 짝 그림을 위아래로 그렸거나 유리가 아닌 선일 수 있음)", len(found), where
    return [(float(h), int(n)) for h, n in zip(bands, pl)], "", len(found), where


def say(bands):
    names = ["아래", "위"] if len(bands) == 2 else [f"아래에서 {i + 1}째" for i in range(len(bands))]
    return " · ".join(f"{n} {h:,.0f} {'두 겹' if k == 2 else '한 겹'}" for n, (h, k) in zip(names, bands))


def attach(items, frames, plan_counts, rules, log=print):
    """표시만 남은 고정창 섞인 이중창에 it.glass_bands 를 붙인다. glass_row.attach 뒤, derived.compute 앞에서 부른다. 붙인 부호 목록을 돌려준다."""
    clear(items)
    if not on(rules):
        return []
    cands = candidates(items)
    if not cands:
        return []
    secs = section_frames(frames)
    plan_frames = getattr(plan_counts, "plan_frames", None) or []
    by_size, cache, got, done = {}, {}, [], []
    by_code = {}
    for it in items:
        by_code.setdefault(it.code, it)
    for it in items:
        try:
            b = item_bands(it)
        except Exception:
            b = None
        if it.height:
            by_size[it.code] = (it.height, tuple(b) if b else None)
    cfg = R.conf(rules)
    basis = f"자료 추정 기준({cfg.get('이중창_유리근거') or '이중창 유리 두 겹'})"
    for it, label in cands:
        try:
            bands, why, n, where = read(it, label, secs, plan_frames, by_size, cache, by_code) if secs else (None, "제목에 '단면' 이 든 도곽이 없음", 0, [])
        except Exception as ex:                    # 한 부호가 오류를 내면 그 부호만 앞 값
            bands, why, n, where = None, f"단면도를 읽다가 오류({type(ex).__name__}: {str(ex)[:60]})", 0, []
            log(f"단면 겹수 읽기 오류 {it.code}: {type(ex).__name__} {ex}")
        got.append((it, bands, why, n, where))
    ok = [it.code for it, bands, _, _, _ in got if bands]
    new = []
    for it, bands, why, n, where in got:
        if bands:
            txt = f"{basis} {FLAG}: {say(bands)}(단면도 '{' · '.join(where)[:60]}' 의 {n}곳이 모두 같음, 격자 기호와 창호평면도로 이 부호에 이음) — {LOW}"
            new.append((it, {"bands": bands, "why": txt, "places": n, "frames": where, "state": "확정"}))
        else:
            other = f"; 같은 도면의 {', '.join(ok)} 는 단면도로 띠별 겹수를 정했으나 이 부호에 준용하지 않음" if ok else ""
            new.append((it, {"bands": None, "why": f"단면도로 띠별 겹수를 정하지 못함({why}){other}", "places": n, "frames": where, "state": "보류"}))
    for it, b in new:                              # 모두 읽은 뒤에 붙인다. 붙이다가 오류가 나면 그 부호만 앞 값으로 되돌린다
        old = {k: getattr(it, k) for k in ("glass_twin", "glass_row", "glass_row_ply") if hasattr(it, k)}
        try:
            tw, gr = getattr(it, "glass_twin", None), getattr(it, "glass_row", None)
            if b["bands"]:
                if tw:                             # 이름이 있던 창: 겹수 표시를 띠별로 바꾼다(앞 겹수 old 는 그대로 둔다)
                    it.glass_twin = dict(tw, state="띠별", why=b["why"], bands=b["bands"])
                elif gr:                           # 유리 행을 새로 읽은 창: '한 겹으로 냄(겹수 확인)' 글을 띠별 글로 바꾼다
                    b["ply"], it.glass_row_ply = getattr(it, "glass_row_ply", None), None
                    it.glass_row = dict(gr, flags=[b["why"]] + list(gr.get("flags") or ()))
            elif tw:
                it.glass_twin = dict(tw, why="; ".join(x for x in (tw.get("why"), b["why"]) if x))
            elif gr:
                it.glass_row = dict(gr, flags=list(gr.get("flags") or ()) + [b["why"]])
            it.glass_bands = b
            if b["bands"]:
                done.append(it)
        except Exception as ex:
            for k in ("glass_twin", "glass_row", "glass_row_ply"):
                if k in old:
                    setattr(it, k, old[k])
                elif hasattr(it, k):
                    delattr(it, k)
            if hasattr(it, "glass_bands"):
                del it.glass_bands
            log(f"단면 겹수 붙이기 오류 {it.code}(이 부호만 앞 값 그대로): {type(ex).__name__} {ex}")
    if done:
        log("단면도로 띠별 유리 겹수를 정한 창: " + ", ".join(f"{it.code} {say(it.glass_bands['bands'])}" for it in done))
    return done


# ---------------------------------------------------------------------------------------------------------------- 알림 글
def notices(items, derived):
    """단면도로 띠별 겹수를 정한 창의 알림 글 → {"first": 확인사항 앞줄, "notes": 파생물량 ※ 줄}. 글만 만든다."""
    det = derived[1] if isinstance(derived, (tuple, list)) and len(derived) > 1 and derived[1] else ()
    by, rows, seen = {d.get("부호"): d for d in det if isinstance(d, dict)}, [], set()
    for it in items:
        b, d = getattr(it, "glass_bands", None), by.get(it.code)
        m = re.match(r"(.+) (\d[\d,]*(?:\.\d+)?)m2$", str((d or {}).get("유리") or ""))
        if not b or not b.get("bands") or not m or it.code in seen or D.band_layers(it) is None:
            continue
        try:
            area, one = float(m.group(2).replace(",", "")), it.width * it.height / 1e6 * float(d.get("수량") or 0)
        except (TypeError, ValueError):
            continue
        seen.add(it.code)
        rows.append((it, m.group(1), area, one, b, d.get("유리주위코킹")))
    first, notes = [], []
    if rows:
        first.append(f"단면도에서 띠마다 안팎 유리 장수를 세어 띠별 겹수로 낸 창 {len(rows)}개 {sum(r[2] for r in rows):,.2f}㎡(전체 한 겹이면 {sum(r[3] for r in rows):,.2f}㎡, 전체 두 겹이면 {sum(r[3] for r in rows) * 2:,.2f}㎡): "
                     + " / ".join(f"{it.code} {a:,.2f}㎡({say(b['bands'])}, 단면도 '{' · '.join(b['frames'])[:40]}' {b['places']}곳)" for it, _, a, _, b, _ in rows)
                     + f" — {LOW}. 유리주위코킹도 두 겹인 띠의 칸만 두 번 셈 → 유리_확인자리")
        for k in dict.fromkeys(r[1] for r in rows):
            v = [r for r in rows if r[1] == k]
            notes.append(f"※ [유리 {k} (m2)] {FLAG}({LOW}): 창 {len(v)}개 부호 {sum(r[2] for r in v):,.2f}㎡(전체 한 겹이면 {sum(r[3] for r in v):,.2f}㎡) — " + ", ".join(f"{r[0].code} {r[2]:,.2f}㎡ {say(r[4]['bands'])}" for r in v))
    return {"first": first, "notes": notes}
