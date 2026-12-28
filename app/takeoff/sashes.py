"""v45 (2026-12-09): 일람표 그림에서 열리는 짝(열림 표시)과 그 짝의 폭·높이(치수 글)를 읽는다. 방충망 ㎡(metal/screen.py)가 쓴다.

조사 `docs/조사_v45_방충망/조사.md`(3절 읽는 방법, 6절 구현 제안), 검토 `docs/검토_2026-12-08_방충망.md`.
elevmatch·doorleaf 는 불러 쓰기만 한다(입면도 검산·도어록 결과가 바뀌지 않게).

짝 하나 = 열림 표시 하나: 길이가 짧은 변의 5%(최소 150mm) 이상인 사선 둘이 한 끝을 같이 쓰고 20°~160° 로 꺾이며,
꼭짓점이 가로·세로선(창틀·나눔선) 위(또는 45mm 안)에 있는 것. V 의 꼭짓점과 두 끝을 감싼 상자 = 그림의 짝(대개 유리·짝틀 안쪽).
양개 문의 마름모(사선 넷이 닫힌 고리)는 V 넷으로 읽히므로, 두 쌍 중 두 상자 사이 경계선이 실제로 그려진 쌍만 남긴다.

짝 크기는 그림 둘레의 치수 글에서 읽는다(그림 측정값은 유리 안쪽이라 60~120mm 작아서 쓰지 않는다):
  가로 치수 글(0°)마다 [중심 − 값/2, 중심 + 값/2], 세로 치수 글(90°)마다 같은 구간을 만들고,
  V 상자를 품는(양 끝 45mm 여유) 가장 짧은 구간(구간 − 상자 ≤ max(260mm, 구간의 30%))을 짝 치수로 본다.
확정에 쓸 수 있는 치수(아래 하나라도 아니면 그 짝은 후보):
  - 폭·높이 둘 다 치수 글로 읽음.
  - 상자를 품는 구간 중 값이 다른 것이 둘 이상이 아님(가까운 두 치수가 다 맞으면 어느 것인지 못 정함).
  - 구간 양 끝에 그 짝의 경계선(창틀·나눔선: 상자 높이(폭)의 절반 이상을 덮는 세로(가로)선)이 45mm 안에 있음.
  - 구간 안, 상자 밖에 짝을 가르는 다른 경계선(상자 높이(폭) 전체를 덮고 위아래(좌우)로 더 뻗은 선)이 없음
    (한 치수가 열리는 짝과 옆 고정창을 함께 잰 것: B현장 AW-5).
문짝: 상자 아랫변이 그림 아랫변에 닿고 높이 1,500 이상인 짝(바닥까지 닿는 큰 짝). DOOR 유리 표기와 함께 쓰는 판정은 screen.py.
"""
import math
import re

from .elevmatch import OPEN_BEND_DEG, SegIndex, make_template

TOL = 15
NUM_RE = re.compile(r"^\(?\s*([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{2,6})(?:\.0+)?\s*\)?$")

# 조사(v45)에서 정한 값. rules.json '자료추정'.'방충망' 이 있으면 그 값을 쓴다(params()). 더 맞추지 않는다.
DEFAULTS = {
    "사선_최소비": 0.05,          # 열림 표시 사선 길이 ≥ 짧은 변의 5%
    "사선_최소_mm": 150,          # 그리고 ≥ 150mm
    "꼭짓점_선거리_mm": 45,       # 꼭짓점이 선에서 이 거리 안이면 선 위로 본다(L현장 AW-4)
    "치수_여유_mm": 260,          # 치수 구간 − 상자 ≤ max(이 값, 구간 × 치수_여유_비)
    "치수_여유_비": 0.3,
    "치수_끝_허용_mm": 45,        # 치수 구간 끝과 경계선 사이 허용(꼭짓점_선거리와 같은 값)
    "문짝_최소높이_mm": 1500,     # 바닥까지 닿는 짝이 이 높이 이상이면 문짝일 수 있음
    "창틀두겹선_mm": 0,           # v68: 치수 끝에서 이 거리 안의 선은 창틀 두 겹 선(짝을 가르는 나눔선이 아님). 0 = v67
}
DIM_REACH = 3000                  # 그림 바깥 이 거리 안의 치수 글만


def params(rule=None):
    p = dict(DEFAULTS)
    if isinstance(rule, dict):
        for k in DEFAULTS:
            v = rule.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                p[k] = float(v)
    return p


def _num(s):
    m = NUM_RE.match((s or "").strip())
    if not m:
        return None
    v = int(m.group(1).replace(",", ""))
    return v if 50 <= v <= 60000 else None


def _segs_of(parts):
    return [(p[2], p[1], p[3], p[1]) if p[0] == "h" else (p[1], p[2], p[1], p[3]) if p[0] == "v" else (p[1], p[2], p[3], p[4])
            for p in parts]


def find_vs(tpl, tol=TOL, P=None):
    """형판 안 열림 표시 목록: [dict(apex, ends, box, side, diamond?)] 와 선 색인."""
    P = P or DEFAULTS
    W, H, parts = tpl
    ix = SegIndex(_segs_of(parts), tol)
    lim = max(P["사선_최소_mm"], P["사선_최소비"] * min(W, H))
    ds = [p[1:] for p in parts if p[0] == "d" and math.hypot(p[3] - p[1], p[4] - p[2]) >= lim]
    ends = []
    for s in ds:
        ends.append(((s[0], s[1]), (s[2], s[3]), s))
        ends.append(((s[2], s[3]), (s[0], s[1]), s))
    r = tol * 1.5
    ra = P["꼭짓점_선거리_mm"]
    lo, hi = math.cos(math.radians(180 - OPEN_BEND_DEG)), math.cos(math.radians(OPEN_BEND_DEG))
    out, used = [], set()
    for i in range(len(ends)):
        (px, py), pf, s = ends[i]
        for j in range(i + 1, len(ends)):
            (qx, qy), qf, t = ends[j]
            if t is s or abs(px - qx) > r or abs(py - qy) > r:
                continue
            ax, ay = (px + qx) / 2, (py + qy) / 2
            ux, uy, vx, vy = pf[0] - ax, pf[1] - ay, qf[0] - ax, qf[1] - ay
            nu, nv = math.hypot(ux, uy), math.hypot(vx, vy)
            if not nu or not nv:
                continue
            c = (ux * vx + uy * vy) / (nu * nv)
            if not (lo <= c <= hi):
                continue
            if not _apex_on_line(ix, ax, ay, r, ra):
                continue
            key = frozenset((s, t))
            if key in used:
                continue
            used.add(key)
            xs, ys = [ax, pf[0], qf[0]], [ay, pf[1], qf[1]]
            box = (min(xs), min(ys), max(xs), max(ys))
            bw = box[2] - box[0]
            side = "?"
            if abs(ay - box[1]) <= r and bw > tol:
                side = "top"
            elif abs(ay - box[3]) <= r and bw > tol:
                side = "bottom"
            elif abs(ax - box[0]) <= r:
                side = "left"
            elif abs(ax - box[2]) <= r:
                side = "right"
            out.append({"apex": (ax, ay), "ends": [pf, qf], "box": box, "side": side})
    uniq = []
    for v in out:                         # 같은 짝을 겹쳐 그린 것(상자가 거의 같은 것)은 하나로
        if any(all(abs(v["box"][k] - u["box"][k]) <= tol * 3 for k in range(4)) for u in uniq):
            continue
        uniq.append(v)
    return drop_diamond(uniq, ix, tol), ix


def _apex_on_line(ix, ax, ay, r, ra):
    """꼭짓점이 가로·세로선 위 또는 ra 안에 있는가."""
    if ix.h_cover(ay, ax - r, ax + r) > 0 or ix.v_cover(ax, ay - r, ay + r) > 0:
        return True
    return any(ix.h_cover(ay + d, ax - r, ax + r) > 0 or ix.v_cover(ax + d, ay - r, ay + r) > 0 for d in (-ra, -ra / 2, ra / 2, ra))


def _overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / max(min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])), 1e-9)


def drop_diamond(vs, ix, tol=TOL):
    """양개 문짝의 마름모: V 넷(좌·우·위·아래)으로 읽히는데 진짜는 둘이다. 두 쌍 중 두 상자 사이 경계선(가운데 세로선 또는 가로선)이
    실제로 그려진 쌍만 남긴다. 둘 다 그려졌거나 둘 다 없으면 넷 다 두고 'diamond' 표시(그 짝은 후보)."""
    out = list(vs)
    used = set()
    for i in range(len(vs)):
        if i in used:
            continue
        grp, k = [i], 0
        while k < len(grp):
            for j, b in enumerate(vs):
                if j not in used and j not in grp and _overlap(vs[grp[k]]["box"], b["box"]) > 0.2:
                    grp.append(j)
            k += 1
        if len(grp) != 4:
            continue
        g = [vs[j] for j in grp]
        X0 = min(v["box"][0] for v in g)
        Y0 = min(v["box"][1] for v in g)
        X1 = max(v["box"][2] for v in g)
        Y1 = max(v["box"][3] for v in g)
        cx, cy = (X0 + X1) / 2, (Y0 + Y1) / 2
        lr = [v for v in g if v["side"] in ("left", "right")]
        tb = [v for v in g if v["side"] in ("top", "bottom")]
        if len(lr) != 2 or len(tb) != 2:
            continue
        vline = ix.v_cover(cx, Y0, Y1) >= 0.6 * (Y1 - Y0)
        hline = ix.h_cover(cy, X0, X1) >= 0.6 * (X1 - X0)
        used.update(grp)
        if vline and not hline:
            drop = tb
        elif hline and not vline:
            drop = lr
        else:
            for v in g:
                v["diamond"] = True
            continue
        for v in drop:
            out.remove(v)
        for v in g:
            if v not in drop:
                v["diamond_kept"] = True
    return out


def dim_texts(item, origin, W, H, inside=False):
    """그림 둘레 치수 → 가로 구간 [(a, b, 값, 글)], 세로 구간 [(a, b, 값, 글)] (형판 상대좌표).
    치수 객체(sheet.dims: 측정점 구간)가 있으면 그 구간을 쓰고(글자를 옆으로 옮겨 적은 치수: B현장 PW-1 '600' 글자가 50mm 왼쪽),
    치수 객체와 짝이 없는 숫자 글(분해된 치수)은 글자 중심 ± 값/2 로 구간을 만든다."""
    sh = item.region_sheet
    x0, y0 = origin
    hs, vs = [], []
    used = []
    for d in getattr(sh, "dims", None) or []:
        try:
            v = int(round(float(d["val"])))
        except (TypeError, ValueError, KeyError):
            continue
        if not 50 <= v <= 60000:
            continue
        a, b = d["span"][0], d["span"][1]
        tx, ty = d["tx"] - x0, d["ty"] - y0
        if d["o"] == "h":
            a, b = a - x0, b - x0
            if not (a >= -max(60, 0.02 * W) and b <= W + max(60, 0.02 * W)):
                continue
            if not (inside and 0 <= ty <= H or -DIM_REACH <= ty < -10 or H + 10 < ty <= H + DIM_REACH):
                continue
            hs.append((a, b, v, f"{v} (치수 객체)"))
        else:
            a, b = a - y0, b - y0
            if not (a >= -max(60, 0.02 * H) and b <= H + max(60, 0.02 * H)):
                continue
            if not (inside and 0 <= tx <= W or -DIM_REACH <= tx < -10 or W + 10 < tx <= W + DIM_REACH):
                continue
            vs.append((a, b, v, f"{v} (치수 객체)"))
        used.append((d["tx"], d["ty"], v))
    for t in sh.texts:
        v = _num(t.text)
        if v is None:
            continue
        if any(vv_ == v and abs(t.cx - tx_) <= 300 and abs(t.cy - ty_) <= 300 for tx_, ty_, vv_ in used):
            continue                      # 치수 객체의 글자(위에서 구간으로 넣음)
        cx, cy = t.cx - x0, t.cy - y0
        ang = round((t.angle or 0) % 180)
        if ang == 0:
            if -60 <= cx <= W + 60 and (inside and 0 <= cy <= H or -DIM_REACH <= cy < -10 or H + 10 < cy <= H + DIM_REACH):
                a, b = cx - v / 2, cx + v / 2
                if a >= -max(60, 0.02 * W) and b <= W + max(60, 0.02 * W):
                    hs.append((a, b, v, t.text))
        elif ang == 90:
            if -60 <= cy <= H + 60 and (inside and 0 <= cx <= W or -DIM_REACH <= cx < -10 or W + 10 < cx <= W + DIM_REACH):
                a, b = cy - v / 2, cy + v / 2
                if a >= -max(60, 0.02 * H) and b <= H + max(60, 0.02 * H):
                    vs.append((a, b, v, t.text))
    return hs, vs


def fit(ivs, lo, hi, P=None, tol=TOL):
    """[lo, hi] 를 품는 구간 중 여유 안의 것. 반환 (가장 짧은 구간 또는 None, 여유 안 구간들의 서로 다른 값 목록)."""
    P = P or DEFAULTS
    L = hi - lo
    best, vals = None, []
    for a, b, v, txt in ivs:
        if a - tol * 3 <= lo and hi <= b + tol * 3:
            if (b - a) - L <= max(P["치수_여유_mm"], P["치수_여유_비"] * (b - a)):
                if v not in vals:
                    vals.append(v)
                if best is None or (b - a) < best[1] - best[0]:
                    best = (a, b, v, txt)
    return best, sorted(vals)


def boundary_check(ix, iv, box, axis, P=None, tol=TOL, end_e=None):
    """치수 구간 양 끝이 그 짝의 경계(창틀·나눔선)와 맞는지, 구간 안에 짝을 가르는 다른 경계선이 없는지.
    axis 'w' = 가로 구간(세로선을 봄), 'h' = 세로 구간(가로선을 봄). 반환 (ok, 까닭)."""
    P = P or DEFAULTS
    a, b = iv[0], iv[1]
    e = P["치수_끝_허용_mm"]
    if axis == "w":
        lo, hi = box[1], box[3]                 # 상자 높이 범위
        lines = [(s0, s1, c) for lst in ix.v.values() for s0, s1, c in lst]
        inner0, inner1 = box[0], box[2]
    else:
        lo, hi = box[0], box[2]
        lines = [(s0, s1, c) for lst in ix.h.values() for s0, s1, c in lst]
        inner0, inner1 = box[1], box[3]
    span = max(hi - lo, 1.0)

    def cover(c):
        iv_ = sorted((max(s0, lo), min(s1, hi)) for s0, s1, cc in lines if abs(cc - c) <= tol and s1 > lo and s0 < hi)
        tot, cur = 0.0, None
        for p, q in iv_:
            if cur is None or p > cur[1] + tol:
                if cur:
                    tot += cur[1] - cur[0]
                cur = [p, q]
            else:
                cur[1] = max(cur[1], q)
        if cur:
            tot += cur[1] - cur[0]
        return tot

    cs = sorted({round(c, 1) for s0, s1, c in lines})
    # 짝틀을 이루는 다른 방향 선(상자 위·아래 또는 좌우 가까이, 상자 길이의 절반 이상 겹침): 그 선의 끝도 짝의 경계다
    # (L현장 AW-18: 짝 세로틀 선은 형판에 없고, 짝 가로틀 선 2,400~3,490 의 두 끝이 치수 2,370~3,520 의 양 끝에서 30mm)
    if axis == "w":
        cross = [(s0, s1) for lst in ix.h.values() for s0, s1, c in lst if box[1] - e * 3 <= c <= box[3] + e * 3]
    else:
        cross = [(s0, s1) for lst in ix.v.values() for s0, s1, c in lst if box[0] - e * 3 <= c <= box[2] + e * 3]
    cross = [(s0, s1) for s0, s1 in cross if min(s1, inner1) - max(s0, inner0) >= 0.5 * (inner1 - inner0)]
    names = ("왼쪽", "오른쪽") if axis == "w" else ("위쪽", "아래쪽")
    for end, nm in ((a, names[0]), (b, names[1])):
        ee = e if end_e is None else end_e          # v51: 끝점 허용만 따로 넓힐 수 있음(나눔선 검사는 원래 e)
        near = [c for c in cs if abs(c - end) <= ee and cover(c) >= 0.5 * span]
        if not near:
            near = [1 for s0, s1 in cross if abs(s0 - end) <= ee or abs(s1 - end) <= ee]
        if not near:
            return False, f"치수 {iv[2]:g} 의 {nm} 끝({ee:g}mm 안)에 짝 경계선(창틀·나눔선) 없음"
    # 구간 안, 상자 밖의 다른 경계선(나눔선): 구간 끝에서 끝 허용(45mm)보다 안쪽에 있고, 상자 범위의 90% 이상을 덮으며,
    # 상자 범위 밖으로 끝 허용보다 더 뻗은 선(짝 옆 고정창과의 나눔선은 짝보다 길다. 짝틀 선은 짝 길이 안에서 끝난다: L현장 AW-4)
    for c in cs:
        if not (a + e < c < b - e) or inner0 - tol <= c <= inner1 + tol:
            continue
        fw = P.get("창틀두겹선_mm") or 0
        if fw and min(c - a, b - c) <= fw:
            continue
        if cover(c) >= 0.9 * span and any(s0 < lo - e or s1 > hi + e for s0, s1, cc in lines if abs(cc - c) <= tol and s1 > lo and s0 < hi):
            return False, f"치수 {iv[2]:g} 구간 안, 짝 밖에 나눔선이 있음(옆 고정창을 함께 잰 치수일 수 있음)"
    return True, ""


def region_template(item, tol=TOL):
    """make_template 이 외곽을 못 찾을 때: 일람표 그림 칸(region) 안 선 전체를 형판처럼 쓴다(그 부호는 후보)."""
    sh = getattr(item, "region_sheet", None)
    reg = getattr(item, "region", None)
    if sh is None or reg is None:
        return None, None
    l, t, r, b = [float(v) for v in reg]
    segs = [s for s in sh.segments if l <= min(s[0], s[2]) and max(s[0], s[2]) <= r and t <= min(s[1], s[3]) and max(s[1], s[3]) <= b]
    if not segs:
        return None, None
    parts = []
    for sx0, sy0, sx1, sy1 in segs:
        if abs(sy0 - sy1) <= tol * 0.5:
            parts.append(("h", (sy0 + sy1) / 2 - t, min(sx0, sx1) - l, max(sx0, sx1) - l))
        elif abs(sx0 - sx1) <= tol * 0.5:
            parts.append(("v", (sx0 + sx1) / 2 - l, min(sy0, sy1) - t, max(sy0, sy1) - t))
        else:
            parts.append(("d", sx0 - l, sy0 - t, sx1 - l, sy1 - t))
    return (r - l, b - t, parts), [l, t]


MODE_TPL = "형판"
MODE_REGION = "칸 전체(외곽 못 찾음)"


def analyze(item, P=None, tol=TOL, given=None):
    """부호 하나의 열리는 짝. 반환 dict: ok, why, mode, W, H, sashes=[dict(box, side, floor, w, h, src, sure, why, diamond)].
    sure = 이 짝의 폭·높이를 확정에 쓸 수 있음(위 네 조건). why = 못 쓰는 까닭 목록.
    given = (형판, [x0, y0]): v51 유리문 문짝 가르기가 따로 찾은 외곽(끊긴 외곽선을 이은 것)을 줄 때만. 없으면 make_template 그대로."""
    P = P or DEFAULTS
    org = []
    try:
        if given:
            tpl, org = given[0], list(given[1])
        else:
            tpl = make_template(item, tol, org)
    except Exception as ex:
        return {"ok": False, "why": f"일람표 그림 형판을 못 만듦({type(ex).__name__})"}
    mode = MODE_TPL
    if not tpl:
        tpl, org = region_template(item, tol)
        if not tpl:
            return {"ok": False, "why": "일람표 그림에서 W×H 외곽을 못 찾음(칸 선도 없음)"}
        mode = MODE_REGION
    W, H, parts = tpl
    vs, ix = find_vs(tpl, tol, P)
    hs, vv = dim_texts(item, org, W, H, inside=(mode != MODE_TPL))
    out = []
    for v in vs:
        b = v["box"]
        fw, wvals = fit(hs, b[0], b[2], P, tol)
        fh, hvals = fit(vv, b[1], b[3], P, tol)
        floor = b[3] >= H - max(tol * 4, 0.03 * H) and (b[3] - b[1]) >= P["문짝_최소높이_mm"]
        why = []
        if not fw:
            why.append("짝 폭 치수 글 없음")
        if not fh:
            why.append("짝 높이 치수 글 없음")
        if len(wvals) > 1:
            why.append("짝 폭에 맞는 치수가 둘 이상(" + "/".join(f"{x:g}" for x in wvals) + ")")
        if len(hvals) > 1:
            why.append("짝 높이에 맞는 치수가 둘 이상(" + "/".join(f"{x:g}" for x in hvals) + ")")
        if fw and len(wvals) == 1:
            ok, w_ = boundary_check(ix, fw, b, "w", P, tol)
            if not ok:
                why.append(w_)
        if fh and len(hvals) == 1:
            ok, h_ = boundary_check(ix, fh, b, "h", P, tol)
            if not ok:
                why.append(h_)
        if v.get("diamond"):
            why.append("양개 문 마름모를 가르지 못함(가짜 짝일 수 있음)")
        src = "치수 글" if fw and fh else ("치수 글 한쪽" if fw or fh else "치수 글 없음")
        out.append({"box": b, "side": v["side"], "floor": floor, "diamond": bool(v.get("diamond")),
                    "w": fw[2] if fw else None, "h": fh[2] if fh else None, "src": src,
                    "gw": round(b[2] - b[0]), "gh": round(b[3] - b[1]),
                    "sure": not why, "why": why})
    return {"ok": True, "why": "", "mode": mode, "W": W, "H": H, "sashes": out, "n_hdim": len(hs), "n_vdim": len(vv)}
