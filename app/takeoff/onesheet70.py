"""v70: 작은 건물에서 한 장에 창호평면도와 창호일람표를 같이 그린 도면. 일람표로 잡힌 장이 하나도 없을 때만, 그 장을 일람표 자리와 나머지(평면도)로 나눈다.
rules.json '도면장'.'한장평면일람표'. 조건(모두): 읽은 부호가 둘 이상이고 저마다 한 번씩이며 폭·높이가 있다, 칸마다 사양 글(유리·철물·여닫이 …)이 있다,
칸들을 두른 네모 안에는 그 부호들뿐이고 바깥에 같은 부호가 또 찍혀 있다(평면도), 나눈 뒤 다시 읽어도 크기가 같다."""
import copy
import re

SPEC = re.compile(r"유리|철물|여닫이|미서기|미닫이|고정창|프레임|후레임|제작자\s*일식")


def _part(f, box, inside):
    """장 f 에서 네모 box 안(inside) 또는 밖의 것만 남긴 사본. 네모에 걸친 선은 평면도 쪽에 둔다."""
    x0, y0, x1, y1 = box
    at = lambda x, y: x0 <= x <= x1 and y0 <= y <= y1
    g = copy.copy(f)
    g.texts = [t for t in f.texts if at(t.cx, t.cy) == inside]
    g.dims = [d for d in getattr(f, "dims", None) or () if at(d["tx"], d["ty"]) == inside]
    m = .002 * max(x1 - x0, y1 - y0)
    held = lambda s: min(s[0], s[2]) >= x0 - m and max(s[0], s[2]) <= x1 + m and min(s[1], s[3]) >= y0 - m and max(s[1], s[3]) <= y1 + m
    for k in ("segments", "rects"):
        v = getattr(f, k, None)
        if v:
            setattr(g, k, [s for s in v if bool(held(s)) == inside])
    if getattr(f, "native_n_segs", None) is not None:
        g.native_n_segs = len(g.segments)
    g.edge_segs = None
    return g


def _cell(f, it):
    """그림 칸과 그 위아래 부호·사양 칸까지: 그림 칸 양옆 괘선이 뻗은 끝까지 늘린 네모"""
    x0, y0, x1, y1 = it.region
    if getattr(it, "tag_box", None):
        a = it.tag_box
        x0, y0, x1, y1 = min(x0, a[0]), min(y0, a[1]), max(x1, a[2]), max(y1, a[3])
    m = .06 * (it.region[2] - it.region[0])
    for g in f.segments:
        if abs(g[0] - g[2]) <= 1e-3 * abs(g[1] - g[3]) and min(abs(g[0] - it.region[0]), abs(g[0] - it.region[2])) <= m:
            v0, v1 = min(g[1], g[3]), max(g[1], g[3])
            if v0 <= it.region[3] and v1 >= it.region[1] and v1 - v0 >= .5 * (it.region[3] - it.region[1]):
                y0, y1 = min(y0, v0), max(y1, v1)
    return x0, y0, x1, y1


def _left_out(f, box, mine, rest):
    """표의 끝 칸이 크기·사양을 못 읽어 네모 밖에 남았는가: 표의 부호 줄(열)과 나란하고 괘선이 네모에서 거기까지 이어진다"""
    for ax in (0, 1):                  # 0 옆 칸(가로 괘선), 1 위·아래 칸(세로 괘선)
        o = 1 - ax
        lines = {}
        for g in f.segments:
            if abs(g[o] - g[o + 2]) <= 1e-3 * abs(g[ax] - g[ax + 2]) and box[o] <= g[o] <= box[o + 2]:
                lines.setdefault(round(g[o]), []).append(sorted((g[ax], g[ax + 2])))
        for t in rest:
            u = t[3]
            at = (u.cx, u.cy)
            if not (box[o] <= at[o] <= box[o + 2] and any(abs(at[o] - (m[3].cx, m[3].cy)[o]) <= (2 * u.size if ax else u.size) for m in mine)):
                continue
            for v in lines.values():
                v.sort()
                a, b = v[0]
                for c, d in v[1:] + [[float("inf")] * 2]:
                    if c <= b + u.size:
                        b = max(b, d)
                        continue
                    if a <= box[ax + 2] and b >= box[ax] and a <= at[ax] <= b:
                        return True
                    a, b = c, d
    return False


def split(f, parse, find_tags):
    """(평면도 장, 일람표 장, 부호 목록) 또는 None"""
    if len(f.texts) > 20000 or not getattr(f, "dims", None):
        return None
    got = [i for i in parse(copy.copy(f)) if getattr(i, "region", None) and i.width and i.height]
    good, boxes = [], []
    for i in got:
        c = _cell(f, i)
        if any(SPEC.search(t.text) and c[0] <= t.cx <= c[2] and c[1] <= t.cy <= c[3] for t in f.texts):
            good.append(i)
            boxes.append(c)
    codes = [i.code for i in good]
    if len(good) < 2 or len(set(codes)) != len(codes):
        return None
    box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    tags = find_tags(f, probe=True)
    here = [t[0] for t in tags if box[0] <= t[3].cx <= box[2] and box[1] <= t[3].cy <= box[3]]
    out = [t[0] for t in tags if not (box[0] <= t[3].cx <= box[2] and box[1] <= t[3].cy <= box[3])]
    if sorted(here) != sorted(codes) or not set(out) & set(codes):
        return None
    inside = lambda t: box[0] <= t[3].cx <= box[2] and box[1] <= t[3].cy <= box[3]
    if _left_out(f, box, [t for t in tags if inside(t)], [t for t in tags if not inside(t) and t[0] not in codes]):
        return None                    # 칸 하나를 못 읽은 표는 가운데 칸일 때처럼 나누지 않는다
    plan, table = _part(f, box, False), _part(f, box, True)
    size = lambda items: {i.code: (i.width, i.height) for i in items}
    if size(parse(copy.copy(table))) != size(good):
        return None
    table.title = f"{f.title} (같은 장의 창호일람표)"
    return plan, table, codes
