"""v70: MATCH LINE 으로 두 그림에 나눠 그린 창(sched_w2.join_match)의 문짝·유리 칸은 그림마다 따로 읽어 더한다.

그림 한 장은 '그 그림의 전체 가로 치수' 안의 선만 잘라 본다: 맞춤선 너머에 겹쳐 그린 옆 문 조각과 이웃 기둥이 빠진다.
두 그림이 모두 읽힌 때만 값을 내고, 하나라도 못 읽으면 앞과 같이 둔다. 스위치는 '일람표칸'.'맞춤선나눠그림'(끄면 halves 가 생기지 않는다)."""
import copy

TOL = 15
DOUBLE_LINE = 120        # 치수 끝에서 이 거리 안의 선은 창틀 두 겹 선(rules 방충망 '창틀두겹선_mm' 과 같은 값). 두 그림 읽기에만 쓴다


def _crop(it, rg, sheet, w, h):
    """한쪽 그림만 남긴 창 줄(복사본). 전체 가로 치수 w 가 한 자리로 정해지지 않으면 None."""
    l, t, r, b = rg
    spans = [(min(d["span"]), max(d["span"])) for d in getattr(sheet, "dims", None) or []
             if d["o"] == "h" and abs(d["val"] - w) <= 1 and l <= d["tx"] <= r and t <= d["ty"] <= b
             and abs(abs(d["span"][1] - d["span"][0]) - w) <= TOL]
    if not spans or max(s[0] for s in spans) - min(s[0] for s in spans) > TOL:
        return None
    a, z = spans[0][0] - TOL, spans[0][1] + TOL
    m = 0.1 * (b - t)
    segs = []
    for s in sheet.segments:
        x0, y0, x1, y1 = s
        if max(y0, y1) < t - m or min(y0, y1) > b + m or max(x0, x1) < a or min(x0, x1) > z:
            continue
        if abs(y0 - y1) <= 1:                       # 가로선은 그림 범위로 자른다
            segs.append((max(min(x0, x1), a + TOL), y0, min(max(x0, x1), z - TOL), y1))
        elif a <= min(x0, x1) and max(x0, x1) <= z:
            segs.append(s)
    sh = copy.copy(sheet)
    sh.segments = [s for s in segs if abs(s[1] - s[3]) > 1 or s[2] > s[0]]
    x = copy.copy(it)
    x.halves, x.glass_review, x.notes = None, None, []
    x._half = True                       # 부호 전체의 보류 판정은 두 쪽을 합쳐 본다(split)
    x.region, x.region_sheet, x.width, x.height = (a, t, z, b), sh, w, h
    x._drawn_leaves, x._other_widths = None, ()
    return x


def items(it):
    """두 그림의 창 줄 [왼쪽, 오른쪽] 또는 None."""
    got = getattr(it, "_halves", None)
    if got is None:
        got = [_crop(it, rg, sh, w, it.height) for rg, sh, w, _ in it.halves]     # 높이는 이은 뒤의 값
        got = got if all(got) else []
        if got:
            _share_heights(*got, [h[0] for h in it.halves])
        it._halves = got                      # 다 끝낸 뒤에 보관(예외가 나면 반쯤 한 것을 다시 쓰지 않는다)
    return got or None


def _share_heights(x, y, regs):
    """세로 치수는 두 그림 가운데 한쪽에만 적는다: 없는 쪽에 있는 쪽의 것을 같은 창틀 자리로 옮겨 적는다(끝이 선과 맞는지는 읽기가 다시 본다)."""
    from .sashes import dim_texts
    from .tempered_glass import _figure
    figs = [_figure(v) for v in (x, y)]
    if not all(f[1] and f[2] for f in figs):
        return
    have = [dim_texts(v, f[2], v.width, v.height)[1] for v, f in zip((x, y), figs)]
    for i, j in ((0, 1), (1, 0)):
        if have[i] or not have[j]:
            continue
        v, src, (x0, y0), (sx, sy) = (x, y)[i], (x, y)[j], figs[i][2], figs[j][2]
        rl, rr = regs[j][0] - TOL, regs[j][2] + TOL                    # 그 그림 칸 안의 치수만(옆 부호 것은 뺌)
        dx = lambda d: x0 - sx if d["tx"] <= sx + src.width / 2 else x0 + v.width - sx - src.width     # 오른쪽 바깥 치수는 오른쪽 끝 기준
        moved = [dict(d, tx=d["tx"] + dx(d), ty=d["ty"] + y0 - sy, span=(d["span"][0] + y0 - sy, d["span"][1] + y0 - sy))
                 for d in src.region_sheet.dims if d["o"] == "v" and sy - TOL <= min(d["span"]) and max(d["span"]) <= sy + src.height + TOL
                 and rl <= d["tx"] <= rr]
        v.region_sheet.dims = list(v.region_sheet.dims) + moved


def split(read, it, key, layers, min_w, expect, tol):
    """tempered_glass.split_glass_door 를 그림마다 돌려 더한다."""
    from .sashes import DEFAULTS
    was = DEFAULTS["창틀두겹선_mm"]
    try:
        hs = items(it)
        if not hs:
            return {"ok": False, "why": "MATCH LINE 으로 나눠 그린 창: 그림마다의 전체 가로 치수를 못 정함"}
        DEFAULTS["창틀두겹선_mm"] = max(was, DOUBLE_LINE)
        got = [read(x, key, layers, min_w, None, tol) for x in hs]
    except Exception as ex:                  # 이 부호만 앞 값
        return {"ok": False, "why": f"MATCH LINE 으로 나눠 그린 창의 그림을 읽지 못함({type(ex).__name__})"}
    finally:
        DEFAULTS["창틀두겹선_mm"] = was
    for side, g in zip(("왼쪽", "오른쪽"), got):
        if not g["ok"]:
            return {"ok": False, "why": f"MATCH LINE 으로 나눠 그린 창의 {side} 그림을 못 가름: {g['why']}"}
    held = next((g["hold"] for g in got if g.get("hold")), None)
    if held and all(g["mode"] == "전체" for g in got):       # 두 쪽 다 고정창 칸이 없을 때만 보류
        return {"ok": False, "why": held}
    n = sum(g["leaves"] for g in got)
    if expect is not None and n != expect:
        return {"ok": False, "why": f"두 그림의 문짝 {n}짝 ≠ 플로어힌지 문짝 {expect:g}개"}
    pps = [g["pp"] for g in got]
    return {"ok": True, "mode": "전체" if all(g["mode"] == "전체" for g in got) else "일부", "area": sum(g["area"] for g in got),
            "pp": sum(pps) if all(pps) else None, "leaves": n,
            "how": "MATCH LINE 두 그림을 따로 읽어 더함: " + " / ".join(f"{s} {g['how']}" for s, g in zip(("왼쪽", "오른쪽"), got))}


def leaves(read, it, log, opt):
    """metal/hw_conv.glass_leaves 의 문짝 읽기를 그림마다 돌려 더한다. 한 그림이라도 못 읽으면 None."""
    hs = items(it)
    if not hs:
        return None
    got = [read([x], log=log, opt=dict(opt or {}, 부호별=False)).get(id(x)) for x in hs]
    if not all(got) or got[0]["how"] != got[1]["how"]:
        return None
    a, b = got
    out = dict(a, n=a["n"] + b["n"], cut=a["cut"] + b["cut"], kind=a["kind"] if a["kind"] == b["kind"] else None, ref=a["ref"] or b["ref"])
    for k in ("uneven", "hw_fh", "other_hw", "hw_hd"):
        out[k] = a[k] or b[k]
    out["thick"] = a["thick"] and b["thick"]
    return out


def perimeter(it, min_w, kept_x=None):
    """유리 칸 둘레 합(m, 1개당)과 칸 수. 한 그림이라도 못 찾으면 (None, 0).
    창 바깥 윗변에서 아랫변까지 끊김 없이 선 좁은 칸은 창틀 안의 유리가 아니라 겹쳐 그린 기둥이라 뺀다(다른 칸이 대부분 창틀만큼 들어가 있을 때만)."""
    from . import derived as D
    from .tempered_glass import _figure
    total, count = 0.0, 0
    try:
        for x in items(it) or [None]:
            _a, tpl, _o, joined = _figure(x)
            rects = []
            pp, n = D.pane_perimeter(x, min_w=min_w, rects=rects, tpl=tpl if joined else None,
                                     drop_x=True, origin=_o, kept_x=kept_x) if tpl else (None, 0)
            if not pp:
                return None, 0
            posts = [r for r in rects if r[1] <= TOL and r[3] >= x.height - TOL and r[2] - r[0] <= 300]
            rest = [r for r in rects if r not in posts]
            inset = sum(r[1] > TOL and r[3] < x.height - TOL for r in rest)      # 나머지가 창틀만큼 들어가 있을 때만 기둥
            if len(posts) * 2 < len(rects) and inset * 2 > len(rest):
                pp -= sum(2 * (r[2] - r[0] + r[3] - r[1]) / 1000 for r in posts)
                n -= len(posts)
            total, count = total + pp, count + n
    except Exception:
        return None, 0
    return total, count
