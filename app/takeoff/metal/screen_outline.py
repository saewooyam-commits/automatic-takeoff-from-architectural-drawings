"""v52 (2026-12-12): 방충망 공통 주기('외부에 면한 개폐창문은 방충망 설치') 현장에서 평면도 부호 자리가 바깥벽 창인지 **표시만** 한다.

수량은 바꾸지 않는다(방충망 ㎡ 는 계속 후보). 조사 `docs/조사_v52_방충망_바깥벽/조사.md`, 검토 `docs/검토_2026-12-12_방충망_바깥벽.md`
(자동 확정은 아직 이르다: R현장두 판은 같은 건물이고, 실내 창을 잘못 올릴 위험을 독립 현장에서 재지 않았음).

방법(장마다):
  1. 창호평면도 DXF 를 블록까지 풀어(ezdxf recursive_decompose, 호·원 포함) 이름이 벽·창·문 레이어인 선만 모은다.
     도곽에 걸치는 선은 시작점이 아니라 선 전체(상자)가 도곽과 겹치는지로 고른다. 외부참조 안 선은 못 읽는다 → 벽선이 적으면 그 장은 미판정.
  2. 벽·창 선을 선 굵기만큼 굵게 그리고(작은 틈을 막음) 그림 테두리에서 채운다 → 채워진 곳 = 건물 바깥.
     채워진 곳에 실 이름 글(객실·복도·로비 …)이 있으면 채우기가 건물 안으로 새어 든 것 → 그 장은 전부 미판정.
  3. 부호마다 대상 창 = 부호 글자에서 가장 가까운 창(유리선 묶음). 다음으로 가까운 다른 창이 비슷한 거리면 미판정.
     지시선은 읽지 않는다. 대상 창의 세 곳(25·50·75%)에서 창에 직각으로 양쪽을 살펴 한쪽이 바깥·다른 쪽이 실내(채워지지 않은 곳)일 때만 '바깥'.
     양쪽이 모두 실내면 '안', 그 밖은 미판정(양쪽 다 바깥 = 새어 듦 등).
  4. 선 굵기·탐색 거리를 몇 가지로 바꿔 판정이 하나라도 달라지는 자리는 미판정.
  5. 한 장에서 대상 부호 자리의 절반 넘게 '안' 이면 그 장 판정은 쓰지 않는다(미판정).
문턱값은 rules.json '자료추정'.'방충망'.'바깥벽_대조' — R현장그림으로 정한 값이고 다른 현장에서는 검증하지 않았다.
"""
import math
import os
import re

OUT = "바깥"
IN = "안"
UNK = "미판정"

DEFAULTS = {
    "사용": True,
    "벽_레이어": r"(WAL|WALL|A-WIN|A-DOOR|DOOR|COL|STEL|CURT|CW)",
    "창_레이어": r"(A-WIN-GLAS|A-WIN$|A-WIN-SILL|A-WIN-DOOR)",
    "제외_레이어": r"(IDEN|ANNO|TEXT|DIM|TAG|SYMB|HATCH|PATT|NPLT|AXIS)",
    "픽셀_mm": 100,
    "선_굵기_mm": [200, 300, 400],
    "선_굵기_기준_mm": 300,
    "탐색_거리_mm": [600, 800, 1000],
    "방_최소폭_mm": 200,
    "창_최소길이_mm": 300,
    "창_묶음_간격_mm": 400,
    "부호_창_최대거리_mm": 4000,
    "가까운창_구별비": 1.3,
    "가까운창_최소차_mm": 300,
    "장_안_비율_상한": 0.5,
    "최소_벽선": 200,
    "최소_창선": 10,
    "실이름": r"객\s*실|복\s*도|로\s*비|계\s*단\s*실|화\s*장\s*실|사\s*무\s*실|점\s*포|매\s*장|근\s*린\s*생\s*활|근\s*생|기\s*계\s*실|"
              r"전\s*기\s*실|발\s*전\s*기\s*실|창\s*고|관\s*리\s*실|방\s*재\s*실|주\s*방|거\s*실|침\s*실|욕\s*실|탕\s*비\s*실|회\s*의\s*실|"
              r"휴\s*게\s*실|대\s*기\s*실|진\s*료\s*실|병\s*실|교\s*실|주\s*차\s*장|E\s*V\s*홀|엘\s*리\s*베\s*이\s*터\s*홀|방\s*풍\s*실",
    "실이름_제외": r"옥\s*외|외\s*부|테\s*라\s*스|발\s*코\s*니|조\s*경|도\s*로|대\s*지|인\s*접|자\s*전\s*거",
}


def params(rule):
    """rules '자료추정'.'방충망'.'바깥벽_대조' (dict). 없거나 꺼져 있으면 None."""
    if not isinstance(rule, dict) or not rule.get("사용", False):
        return None
    p = dict(DEFAULTS)
    for k in DEFAULTS:
        if k in rule and not k.startswith("_"):
            p[k] = rule[k]
    return p


# ------------------------------------------------------------------ DXF 읽기 ----
_CACHE = {}


def read_layer_segments(path, P):
    """DXF 한 파일 → (벽 선 [(x0, y0, x1, y1)], 창 선 [...]) 화면좌표(y 뒤집음). 실패하면 None. 파일마다 한 번만 읽는다."""
    key = (path, P["벽_레이어"], P["창_레이어"], P.get("제외_레이어") or "")
    if key in _CACHE:
        return _CACHE[key]
    res = None
    try:
        import ezdxf
        from ezdxf.disassemble import recursive_decompose
        from .. import dxf_source as ds
        ds._tolerant_ezdxf()
        doc = ezdxf.readfile(ds._ensure_eof(path))
        wre, gre = re.compile(P["벽_레이어"], re.I), re.compile(P["창_레이어"], re.I)
        xre = re.compile(P["제외_레이어"], re.I) if P.get("제외_레이어") else None
        walls, glass = [], []
        hit = {}

        def kind(L):
            v = hit.get(L)
            if v is None:
                nm = (L or "").split("$")[-1].split("|")[-1]
                if xre is not None and xre.search(nm):
                    v = hit[L] = (False, False)          # 부호 동그라미·글·치수·축선 같은 표기 레이어는 벽이 아니다
                else:
                    v = hit[L] = (bool(wre.search(nm)), bool(gre.search(nm)))
            return v

        for e in recursive_decompose(doc.modelspace()):
            t = e.dxftype()
            if t not in ("LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE"):
                continue
            try:
                w, g = kind(e.dxf.get("layer", "0"))
                if not (w or g):
                    continue
                if t == "LINE":
                    pts = [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]
                elif t == "LWPOLYLINE":
                    pts = [(p[0], p[1]) for p in e.get_points("xy")]
                    if e.closed and pts:
                        pts.append(pts[0])
                elif t == "POLYLINE":
                    pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                    if e.is_closed and pts:
                        pts.append(pts[0])
                else:
                    c, r = e.dxf.center, e.dxf.radius
                    a0, a1 = (e.dxf.start_angle, e.dxf.end_angle) if t == "ARC" else (0.0, 360.0)
                    if a1 < a0:
                        a1 += 360
                    n = max(4, int((a1 - a0) / 15))
                    pts = [(c.x + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), c.y + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
                           for i in range(n + 1)]
                segs = [(float(a[0]), -float(a[1]), float(b[0]), -float(b[1])) for a, b in zip(pts, pts[1:])]
                if w:
                    walls += segs
                if g and t in ("LINE", "LWPOLYLINE", "POLYLINE"):
                    glass += segs
            except Exception:
                continue
        res = (walls, glass)
    except Exception:
        res = None
    _CACHE[key] = res
    return res


def clear_cache():
    _CACHE.clear()


# ------------------------------------------------------------------ 판정 ----
def _bbox_hit(s, b):
    return max(s[0], s[2]) >= b[0] and min(s[0], s[2]) <= b[2] and max(s[1], s[3]) >= b[1] and min(s[1], s[3]) <= b[3]


def _seg_dist(px, py, s):
    a, b, c, e = s
    vx, vy = c - a, e - b
    L2 = vx * vx + vy * vy or 1e-9
    t = max(0.0, min(1.0, ((px - a) * vx + (py - b) * vy) / L2))
    return math.hypot(a + t * vx - px, b + t * vy - py)


def window_clusters(glass, P):
    """유리선 → 창 묶음(나란하고 가까운 선끼리). 반환 [dict(segs, u, n, t0, t1, oc, ox)]."""
    lim = float(P["창_최소길이_mm"])
    gap = float(P["창_묶음_간격_mm"])
    gs = [s for s in glass if math.hypot(s[2] - s[0], s[3] - s[1]) >= lim]
    n = len(gs)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    info = []
    for s in gs:
        L = math.hypot(s[2] - s[0], s[3] - s[1])
        info.append(((s[2] - s[0]) / L, (s[3] - s[1]) / L, L))
    # 격자로 가까운 선만 견준다
    cell = max(gap * 4, 2000.0)
    grid = {}
    for i, s in enumerate(gs):
        for gx in range(int(min(s[0], s[2]) // cell), int(max(s[0], s[2]) // cell) + 1):
            for gy in range(int(min(s[1], s[3]) // cell), int(max(s[1], s[3]) // cell) + 1):
                grid.setdefault((gx, gy), []).append(i)
    for lst in grid.values():
        for a in range(len(lst)):
            i = lst[a]
            ux, uy, Li = info[i]
            si = gs[i]
            for b in range(a + 1, len(lst)):
                j = lst[b]
                if find(i) == find(j):
                    continue
                vx, vy, Lj = info[j]
                if abs(ux * vy - uy * vx) > 0.09:            # 약 5° 넘게 기울면 다른 창
                    continue
                sj = gs[j]
                # 수직 거리(i 의 직선에서 j 가운데까지)
                mx, my = (sj[0] + sj[2]) / 2, (sj[1] + sj[3]) / 2
                d = abs((mx - si[0]) * (-uy) + (my - si[1]) * ux)
                if d > gap:
                    continue
                # 진행 방향 겹침(또는 틈 ≤ gap/2)
                p0 = (si[0] * ux + si[1] * uy, si[2] * ux + si[3] * uy)
                p1 = (sj[0] * ux + sj[1] * uy, sj[2] * ux + sj[3] * uy)
                lo0, hi0 = min(p0), max(p0)
                lo1, hi1 = min(p1), max(p1)
                if min(hi0, hi1) - max(lo0, lo1) < -gap / 2:
                    continue
                parent[find(i)] = find(j)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(gs[i])
    out = []
    for segs in groups.values():
        s0 = max(segs, key=lambda s: math.hypot(s[2] - s[0], s[3] - s[1]))
        L = math.hypot(s0[2] - s0[0], s0[3] - s0[1])
        ux, uy = (s0[2] - s0[0]) / L, (s0[3] - s0[1]) / L
        nx, ny = -uy, ux
        ts = [x * ux + y * uy for s in segs for x, y in ((s[0], s[1]), (s[2], s[3]))]
        os_ = [x * nx + y * ny for s in segs for x, y in ((s[0], s[1]), (s[2], s[3]))]
        out.append({"segs": segs, "u": (ux, uy), "n": (nx, ny), "t0": min(ts), "t1": max(ts),
                    "oc": (min(os_) + max(os_)) / 2, "ow": max(os_) - min(os_)})
    return out


def _cl_dist(x, y, c):
    return min(_seg_dist(x, y, s) for s in c["segs"])


class Raster:
    """도곽 하나의 벽 그림과 바깥 채우기(선 굵기 하나)."""

    def __init__(self, bounds, walls, lw_mm, px_mm):
        from PIL import Image, ImageDraw
        bx0, by0, bx1, by1 = bounds
        self.b, self.px = bounds, float(px_mm)
        W, H = int((bx1 - bx0) / self.px) + 1, int((by1 - by0) / self.px) + 1
        self.W, self.H = W, H
        im = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(im)
        lw = max(1, int(round(lw_mm / self.px)))
        for a, b, c, e in walls:
            d.line([self.tr(a, b), self.tr(c, e)], fill=255, width=lw)
        # 테두리 한 줄의 빈 픽셀마다 채우기 시작(이미 채운 곳은 건너뜀)
        pix = im.load()
        for u in range(W):
            for v in (0, H - 1):
                if pix[u, v] == 0:
                    ImageDraw.floodfill(im, (u, v), 128)
        for v in range(H):
            for u in (0, W - 1):
                if pix[u, v] == 0:
                    ImageDraw.floodfill(im, (u, v), 128)
        self.im = im
        self.pix = im.load()
        self.small = None                # 작은 빈 칸(벽 두 줄 사이 틈 등) 판정용, 필요할 때 만든다
        self.pocket_px = 0

    def tr(self, x, y):
        return ((x - self.b[0]) / self.px, (y - self.b[1]) / self.px)

    def val(self, x, y):
        u, v = self.tr(x, y)
        u, v = int(u), int(v)
        if 0 <= u < self.W and 0 <= v < self.H:
            return self.pix[u, v]
        return 128                       # 그림 밖 = 바깥

    def _is_pocket(self, x, y):
        """채워지지 않은 칸(0)이 아주 작으면(벽 선 두 줄 사이 틈, 샤프트) 실내 방이 아니라 벽의 일부로 본다."""
        k = self.pocket_px
        if k <= 0:
            return False
        import numpy as np
        u, v = self.tr(x, y)
        u, v = int(u), int(v)
        if self.small is None:
            self.small = np.zeros((self.H, self.W), dtype=np.int8)      # 0 모름, 1 작은 틈, 2 방
        s = self.small[v, u]
        if s:
            return s == 1
        from PIL import ImageDraw
        im2 = self.im.copy()
        ImageDraw.floodfill(im2, (u, v), 64)
        a = np.asarray(im2) == 64
        ys, xs = np.nonzero(a)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        m = a[y0:y1, x0:x1].astype(np.int32)
        room = False
        if m.shape[0] >= k and m.shape[1] >= k:
            ii = np.zeros((m.shape[0] + 1, m.shape[1] + 1), dtype=np.int32)
            ii[1:, 1:] = m.cumsum(0).cumsum(1)
            win = ii[k:, k:] - ii[:-k, k:] - ii[k:, :-k] + ii[:-k, :-k]
            room = bool((win == k * k).any())
        self.small[a] = 2 if room else 1
        return not room

    def ray(self, x, y, nx, ny, start, reach):
        """(x, y) 에서 (nx, ny) 쪽으로 start~reach mm 를 반 픽셀씩 보며 벽이 아닌 첫 픽셀 값(128 바깥 / 0 실내). 끝까지 벽이면 None.
        아주 작은 빈 칸(벽 두 줄 사이 틈)은 벽으로 보고 지나간다."""
        step = self.px / 2
        t = start
        while t <= reach + 1e-9:
            px_, py_ = x + nx * t, y + ny * t
            v = self.val(px_, py_)
            if v == 0 and self._is_pocket(px_, py_):
                v = 255
            if v != 255:
                return v
            t += step
        return None


def _side_verdict(r, c, reach):
    """창 묶음 c 의 25·50·75% 세 곳에서 양쪽을 본다. 반환 (판정, 세 곳 결과 글)."""
    ux, uy = c["u"]
    nx, ny = c["n"]
    res = []
    for f in (0.25, 0.5, 0.75):
        t = c["t0"] + (c["t1"] - c["t0"]) * f
        x, y = t * ux + c["oc"] * nx, t * uy + c["oc"] * ny
        a = r.ray(x, y, nx, ny, 0.0, reach + c["ow"] / 2)
        b = r.ray(x, y, -nx, -ny, 0.0, reach + c["ow"] / 2)
        res.append((a, b))
    n_oi = sum(1 for a, b in res if {a, b} == {128, 0})
    n_oo = sum(1 for a, b in res if a == 128 and b == 128)
    n_ii = sum(1 for a, b in res if a == 0 and b == 0)
    nm = {128: "바깥", 0: "실내", None: "벽만"}
    txt = ", ".join(f"{nm[a]}/{nm[b]}" for a, b in res)
    if n_oi >= 2 and n_oo == 0:
        return OUT, txt
    if n_ii == len(res):
        return IN, txt
    return UNK, txt


def judge_frame(bounds, walls, glass, tags, texts, P):
    """도곽 하나. tags = [(부호, x, y)] 화면좌표, texts = [(글, x, y)].
    반환 dict(status('ok'|'미판정'), why, n_wall, n_glass, n_win, tags=[dict(code, x, y, verdict, why)])."""
    b = bounds
    W = [s for s in walls if _bbox_hit(s, b)]
    G = [s for s in glass if _bbox_hit(s, b)]
    out = {"status": "ok", "why": "", "n_wall": len(W), "n_glass": len(G), "n_win": 0, "tags": [], "rooms_out": []}
    tg = [{"code": c, "x": x, "y": y, "verdict": UNK, "why": ""} for c, x, y in tags]
    out["tags"] = tg
    if len(W) < P["최소_벽선"] or len(G) < P["최소_창선"]:
        out["status"] = UNK
        out["why"] = f"벽·창 레이어 선을 못 고름(벽선 {len(W)}, 유리선 {len(G)})"
        for t in tg:
            t["why"] = out["why"]
        return out
    wins = window_clusters(G, P)
    out["n_win"] = len(wins)
    lws = list(P["선_굵기_mm"])
    base = P.get("선_굵기_기준_mm") if P.get("선_굵기_기준_mm") in lws else lws[len(lws) // 2]
    rasters = [Raster(b, W, lw, P["픽셀_mm"]) for lw in lws]
    for r in rasters:
        r.pocket_px = max(1, int(round(float(P["방_최소폭_mm"]) / r.px)))
    # 채우기가 건물 안으로 새어 들었는가: 바깥으로 채워진 곳의 실 이름 글.
    # 기준 선 굵기에서 새어 들면 그 장은 전부 미판정. 다른 굵기에서만 새어 들면 적어 두고, 그 때문에 판정이 바뀌는 자리는 아래 4번(바뀌면 미판정)으로 빠진다.
    rre, xre = re.compile(P["실이름"]), re.compile(P["실이름_제외"])
    rooms = {lw: [] for lw in lws}
    for s, x, y in texts:
        s_ = (s or "").strip()
        if not s_ or len(re.sub(r"\s", "", s_)) > 14 or not rre.search(s_) or xre.search(s_):
            continue
        if not (b[0] <= x <= b[2] and b[1] <= y <= b[3]):
            continue
        for lw, r in zip(lws, rasters):
            if r.val(x, y) == 128:
                rooms[lw].append(s_)
    out["rooms_out"] = rooms[base]
    out["leak_other"] = {lw: v for lw, v in rooms.items() if v and lw != base}
    if rooms[base]:
        rb = rooms[base]
        out["status"] = UNK
        out["why"] = f"바깥 채우기가 실 이름 글에 닿음(선 굵기 {base:g}mm: {', '.join(rb[:3])}{' …' if len(rb) > 3 else ''}) — 건물 안으로 새어 듦"
        for t in tg:
            t["why"] = out["why"]
        return out
    if out["leak_other"]:
        out["why"] = "; ".join(f"선 굵기 {lw:g}mm 에서는 {', '.join(v[:2])} 까지 새어 듦(그 영향으로 판정이 바뀌는 자리는 미판정)"
                               for lw, v in sorted(out["leak_other"].items()))
    ratio, mind = float(P["가까운창_구별비"]), float(P["가까운창_최소차_mm"])
    for t in tg:
        ds_ = sorted(((_cl_dist(t["x"], t["y"], c), i) for i, c in enumerate(wins)))
        if not ds_ or ds_[0][0] > P["부호_창_최대거리_mm"]:
            t["why"] = f"부호 {P['부호_창_최대거리_mm']:g}mm 안에 창(유리선) 없음"
            continue
        d1, i1 = ds_[0]
        # 대상 창 후보: 가장 가까운 창과 거리가 비슷한 창(거리 ≤ d1 × 구별비 또는 d1 + 최소차)까지. 후보가 둘 이상이면
        # 어느 창을 가리키는지 못 정하므로, 후보 모두의 판정이 같을 때만 그 판정을 쓴다(하나라도 다르면 미판정).
        cands = [(d, i) for d, i in ds_ if d <= max(d1 * ratio, d1 + mind)]
        t["dist"] = d1
        t["n_cand"] = len(cands)
        cw = wins[i1]["segs"]
        t["win_box"] = (min(min(s[0], s[2]) for s in cw), min(min(s[1], s[3]) for s in cw),
                        max(max(s[0], s[2]) for s in cw), max(max(s[1], s[3]) for s in cw))
        per = []
        flip = None
        for d, i in cands:
            c = wins[i]
            vs, txts = [], []
            for lw, r in zip(lws, rasters):
                for reach in P["탐색_거리_mm"]:
                    v, tx = _side_verdict(r, c, float(reach))
                    vs.append((v, lw, reach))
                    txts.append(tx)
            vset = sorted({v for v, _, _ in vs})
            if len(vset) != 1:
                bad = [f"{lw:g}/{reach:g}→{v}" for v, lw, reach in vs if v != OUT] if OUT in vset else [f"{lw:g}/{reach:g}→{v}" for v, lw, reach in vs]
                flip = (d, vset, bad)
                per.append(UNK)
                break
            per.append(vset[0])
            if len(per) == 1:
                t["side"] = txts[len(txts) // 2]
        if flip is not None:
            d, vset, bad = flip
            t["why"] = (f"선 굵기·탐색 거리에 따라 판정이 바뀜({'/'.join(vset)}; 굵기/거리→판정: {', '.join(bad[:4])})"
                        + (f" — 부호에서 {d:,.0f}mm 창" if len(cands) > 1 else ""))
        elif len(set(per)) == 1:
            t["verdict"] = per[0]
            t["why"] = (f"대상 창(부호에서 {d1:,.0f}mm) 양쪽: {t.get('side', '')}"
                        + (f"; 비슷한 거리의 창 {len(cands)}개 모두 같은 판정" if len(cands) > 1 else ""))
        else:
            t["why"] = f"비슷한 거리의 창 {len(cands)}개(거리 {', '.join(f'{d:,.0f}' for d, _ in cands[:3])}mm)의 판정이 다름({'/'.join(per)}) — 대상 창을 못 정함"
    judged = [t for t in tg if t["verdict"] != UNK]
    n_in = sum(1 for t in tg if t["verdict"] == IN)
    if tg and n_in > P["장_안_비율_상한"] * len(tg):
        out["status"] = UNK
        out["why"] = f"이 장 대상 자리 {len(tg)}곳 중 {n_in}곳이 '안' — 장 판정을 쓰지 않음(대지선·난간 등으로 닫혔을 수 있음)"
        for t in judged:
            t["why"] = out["why"] + f" [원래 판정 {t['verdict']}]"
            t["verdict"] = UNK
    return out


def judge(plan_frames, codes, plan_counts, P, log=None):
    """plan_frames = pipeline 의 plan_counts.plan_frames [(도곽, 층들, 부호 목록)], codes = 대상 부호 집합.
    반환 dict(frames=[장 결과], codes={부호: dict(out, in, unk, places=[...], explained)})."""
    from ..schedule import base_code
    fres, per = [], {}
    by_src = {}
    for f, fl, tg in plan_frames:
        mine = []
        for t in tg:
            c = t[0]
            if c not in codes and base_code(c) in codes:
                c = base_code(c)
            if c in codes:
                mine.append((c, t[3].cx, t[3].cy))
        if mine:
            by_src.setdefault(getattr(f, "source", None), []).append((f, fl, mine))
    for src, lst in by_src.items():
        segs = read_layer_segments(src, P) if src and os.path.exists(src) else None
        for f, fl, mine in lst:
            texts = [(t.text, t.cx, t.cy) for t in (getattr(f, "texts", None) or [])]
            if segs is None:
                r = {"status": UNK, "why": "창호평면도 DXF 를 다시 읽지 못함", "n_wall": 0, "n_glass": 0, "n_win": 0,
                     "tags": [{"code": c, "x": x, "y": y, "verdict": UNK, "why": "창호평면도 DXF 를 다시 읽지 못함"} for c, x, y in mine]}
            else:
                try:
                    r = judge_frame(tuple(f.bounds), segs[0], segs[1], mine, texts, P)
                except Exception as ex:
                    r = {"status": UNK, "why": f"바깥 판정 실패({type(ex).__name__})", "n_wall": 0, "n_glass": 0, "n_win": 0,
                         "tags": [{"code": c, "x": x, "y": y, "verdict": UNK, "why": f"바깥 판정 실패({type(ex).__name__})"} for c, x, y in mine]}
            r["frame"], r["floors"] = f, tuple(fl)
            fres.append(r)
            for t in r["tags"]:
                d = per.setdefault(t["code"], {"out": 0, "in": 0, "unk": 0, "places": [], "explained": 0.0, "frames": {}})
                d["out" if t["verdict"] == OUT else "in" if t["verdict"] == IN else "unk"] += 1
                d["places"].append((f, fl, t))
                d["frames"].setdefault(id(f), (f, fl, []))[2].append(t["verdict"])
    # 설명된 틀 수: 그 부호의 자리가 모두 '바깥' 인 장의 층별 수량 합
    for c, d in per.items():
        cnt = (plan_counts or {}).get(c) or {}
        for f, fl, vs in d["frames"].values():
            if vs and all(v == OUT for v in vs):
                d["explained"] += sum(cnt.get(x, 0) for x in fl)
    return {"frames": fres, "codes": per}
