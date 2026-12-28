"""v70: 큰 창의 세로 칸마다 실제로 그려진 창틀을 본다. 좌표는 원본 mm, 아래로 +.
가로 창틀 = 칸 안의 두 줄(15~150 간격) 가로선. 층선은 한 줄이고 칸 밖으로 이어진다."""
from bisect import bisect_right
from collections import defaultdict

GAP = 6000      # 이 높이를 넘는 유리 한 장은 없다


def glass_mark(sheet, l, t, r, b):
    """칸 안의 고정창·유리 표시만 본다."""
    from .derived import _NG_FIG, _NG_GLASS
    from .tempered_glass import FIX_SAY
    for u in getattr(sheet, "texts", ()) or ():
        if l < u.cx < r and t < u.cy < b:
            s = "".join((u.text or "").split())
            if _NG_FIG.fullmatch(s) or _NG_GLASS.search(s) or FIX_SAY.search(s):
                return True
    return False


def columns(sheet, rect):
    """(왼, 오른, 위 끝, 아래 끝, 가로 창틀 y) 칸 목록. 가로선이 하나도 없으면 빈 목록.
    한쪽 세로틀이 끊기고 가로선도 거기서 끝난 칸만 위·아래 끝을 줄인다."""
    l, t, r, b = rect
    hs, vs, bottom = [], [], []
    for x, y, u, v in sheet.segments:
        if abs(y-v) < 1:
            a, z = (x, u) if x < u else (u, x)
            if z-a > 100 and a < r and z > l and b-150 <= y <= b+5:
                bottom.append((a, z, y))
            if z-a > 100 and a >= l-5 and z <= r+5 and t-40 <= y <= b+40:
                hs.append((a, z, y))
        elif abs(x-u) < 1 and l-60 <= x <= r+60 and min(y, v) < b and max(y, v) > t:
            vs.append((x, min(y, v), max(y, v)))
    if not hs:
        return []
    # 여러 칸을 지나는 긴 선(층선 등)은 칸 나눔에 쓰지 않고 지나가는 칸마다 넣는다
    typical = sorted(z-a for a, z, _ in hs)[len(hs)//2]
    # 긴 선이라도 안쪽에 칸 나눔 세로틀(높이 절반 넘게 그려진 x)이 없으면 넓은 칸의 가로틀이다
    runs = []                                    # (x, 그 자리의 세로 토막들)
    for x, p, q in sorted(vs):
        if runs and x-runs[-1][0] <= 5:
            runs[-1][1].append((p, q))
        else:
            runs.append((x, [(p, q)]))

    def drawn(parts):
        n, end = 0, t                            # 겹친 토막은 한 번만 센 길이
        for p, q in sorted(parts):
            n += max(0, min(q, b)-max(p, end))
            end = max(end, min(q, b))
        return n
    posts = [x for x, parts in runs if drawn(parts) > .5*(b-t)]
    mid = [(min(i, k), max(i, k)) for i, j, k, h in sheet.segments if abs(j-h) < 1 and t+150 < j < b-150]

    def long_line(h):
        if h[1]-h[0] <= 1.5*typical:
            return False
        i = bisect_right(posts, h[0]+100)
        return i < len(posts) and posts[i] < h[1]-100

    def sill(a, z):
        # 이웃 부호까지 이어진 아래 두 줄. 층마다 되풀이되는 긴 선은 층선이다.
        bars = [(x, u, y) for x, u, y in bottom if x <= a+5 and u >= z-5]
        for x, u, y in bars:
            if not any(15 <= v-y <= 150 for _, _, v in bars):
                continue
            if not any(i <= x+5 and k >= u-5 for i, k in mid):
                return True
        return False

    full, rest = [], []
    for h in hs:
        (full if long_line(h) else rest).append(h)
    groups = []
    for a, z, y in sorted(rest):
        if groups and a < groups[-1][1]-100:
            groups[-1][1] = max(groups[-1][1], z)
            groups[-1][2].append(y)
        else:
            groups.append([a, z, [y]])
    if not groups:
        return []
    # 가로선이 아예 없는 넓은 자리도 한 칸이다
    spans, end = [], l
    for a, z, ys in groups + [[r, r, []]]:
        if a-end > 400:
            spans.append([end, a, []])
        if ys:
            spans.append([a, z, ys])
        end = z
    out = []
    for i, (a, z, ys) in enumerate(spans):
        left = l if not i else (spans[i-1][1]+a)/2
        right = r if i == len(spans)-1 else (z+spans[i+1][0])/2
        every = sorted(ys + [y for p, q, y in full if min(q, z)-max(p, a) > .5*(z-a)])
        paired = [y for k, y in enumerate(every)
                  if any(15 <= abs(y-q) <= 150 for q in every[max(0, k-6):k+7])]
        top, bot = t, b
        if ys and len(paired) >= 2:
            low, high = max(every), min(every)
            need = max(2000, .05*(b-t))
            for edge_lo, edge_hi, end_y, sign in ((low, b, low, 1), (t, high, high, -1)):
                if edge_hi-edge_lo <= need:
                    continue
                if sign > 0 and (glass_mark(sheet, left, edge_lo, right, b) or sill(a, z)):
                    continue
                stops = []
                for x in (a, z):
                    near = [(p, q) for k, p, q in vs if abs(k-x) <= 5]
                    beyond = sum(max(0, min(q, edge_hi if sign > 0 else edge_hi-200)-max(p, edge_lo+200 if sign > 0 else edge_lo))
                                 for p, q in near)
                    if beyond > 500:
                        continue
                    reach = [q for p, q in near if abs(q-end_y) <= 400] if sign > 0 else \
                            [p for p, q in near if abs(p-end_y) <= 400]
                    if reach:
                        if sign > 0 and any(abs(k-x) <= 60 and abs(p-max(reach)) <= 60 and q > end_y+500
                                            for k, p, q in vs):
                            stops.clear()
                            break
                        stops.append(max(reach) if sign > 0 else min(reach))
                if stops:
                    if sign > 0:
                        bot = max(stops)
                    else:
                        top = min(stops)
        out.append((left, right, top, bot, paired, len(every)))
    return out


def _rect(it):
    """창 전체 네모(장 좌표) 또는 None."""
    if getattr(it, "panel_rect", None):
        return it.panel_rect
    reg = getattr(it, "region", None)
    if not reg:
        return None
    l, t, r, b = reg
    W, H = it.width, it.height
    if abs(r-l-W) <= max(60, .01*W) and abs(b-t-H) <= max(60, .01*H):
        return reg
    from .elevmatch import make_template
    origin = []
    make_template(it, 15, origin)
    if origin:
        x, y = origin
        return x, y, x+W, y+H


def _cut(it, vents):
    sheet = getattr(it, "region_sheet", None)
    rect = _rect(it) if sheet else None
    if not rect or abs(rect[2]-rect[0]-it.width) > max(60, .01*it.width):
        return None
    cols = columns(sheet, rect)
    if not cols:
        return None
    if abs(max(c[3]-c[2] for c in cols)-it.height) > max(60, .01*it.height):
        return None
    # 창틀을 두 줄로 그린 그림에서만(한 줄 살 그림은 유리 칸과 층선을 못 가린다)
    if sum(len(c[4]) for c in cols) < .7*sum(c[5] for c in cols):
        return None
    vs = [(x, min(y, v), max(y, v)) for x, y, u, v in sheet.segments
          if abs(x-u) < 1 and rect[0]-200 <= x <= rect[2]+200 and min(y, v) < rect[3] and max(y, v) > rect[1]]

    def closed(x, p, q):
        end, got = p, 0.0
        for s, e in sorted((s, e) for k, s, e in vs if abs(k-x) <= 150 and e > p and s < q):
            got += max(0, min(e, q)-max(s, end))
            end = max(end, e)
        return got >= .8*(q-p)

    rows = defaultdict(list)
    l, t, r, b = rect
    for x, y, u, v in sheet.segments:
        if abs(y-v) < 1 and t < y < b and abs(x-u) > 100 and min(x, u) < r and max(x, u) > l:
            rows[round(y)].append((min(x, u), max(x, u)))

    def local_bar(a, z, p, q):
        for y, spans in rows.items():
            if not p+1 < y < q-1 or not any(a-5 <= x and u <= z+5 for x, u in spans):
                continue
            # 같은 높이에서 그림을 가로지르는 층선은 토막으로 그려져도 제외
            if any(x <= l+5 and u >= r-5 for x, u in spans):
                continue
            if len(spans) >= 4 and max(u for x, u in spans)-min(x for x, u in spans) >= .75*(r-l):
                continue
            return True
        return False

    # 환기 칸은 형판 좌표, 패널은 장 좌표다.
    if vents:
        from .elevmatch import make_template
        org = []
        make_template(it, 15, org)
        if not org:
            return None
        ox, oy = org
        vents = [(x+ox, y+oy, u+ox, v+oy) for x, y, u, v in vents]
    total, area, runs, bad, overlap = 0.0, 0.0, [], 0, 0.0
    for a, z, top, bot, ys, _ in cols:
        total += (z-a)*(bot-top)
        ys = [top] + [y for y in ys if top < y < bot] + [bot]
        ys.sort()
        long = [(p, q) for p, q in zip(ys, ys[1:]) if q-p > GAP and closed(a, p, q) and closed(z, p, q)
                and not local_bar(a, z, p, q) and not glass_mark(sheet, a, p, z, q)]
        if long:
            bad += 1
            height = sum(q-p for p, q in long)
            area += (z-a)*height
            runs.append((z-a, height))
            overlap += sum(max(0, min(z, u)-max(a, x))*max(0, min(q, v)-max(p, y))
                           for p, q in long for x, y, u, v in vents)
    if not bad:
        return None
    say = "가로 창틀 없이 높이 6,000 을 넘는 세로 칸"
    if bad == len(cols) or area > .6*total:
        return 0.0, f"{say}이 대부분이라 창틀 선을 못 읽은 것으로 보고 유리에서 빼지 않음, 그림 확인"
    m2 = (area-overlap)/1e6
    if overlap:
        say += f"(이미 뺀 환기 칸과 겹친 {overlap/1e6:.2f}㎡ 제외)"
    return m2, (f"{say}(칸 폭×높이 " + ", ".join(f"{round(w, -1):,.0f}×{round(h, -1):,.0f}" for w, h in runs[:8])
                + (" …" if len(runs) > 8 else "") + f")은 알루미늄 패널로 보고 유리 면적에서 뺌: 1개당 {m2:,.2f}㎡. 창호 면적·코킹은 그대로, 평면상세도·입면도 확인")


def cut(it, rules, vents=()):
    """유리에서 뺄 패널 칸 → (㎡/개, 글) 또는 None. 0㎡ 는 표시만."""
    if not ((rules or {}).get("일람표칸") or {}).get("가로틀없는칸유리제외"):
        return None
    vents = tuple(vents or ())
    W, H = getattr(it, "width", None), getattr(it, "height", None)
    kind = it.type or ""
    if not W or not H or H <= GAP or "D" in kind or "ST" in kind or kind in ((rules.get("유리") or {}).get("제외종류") or ()):
        return None
    if getattr(it, "pieces", None) or getattr(it, "b68_pieces", None):
        if not (getattr(it, "b68_pieces", None) or {}).get("joined"):
            return None          # 다른 조각 규격은 빠진 자리를 두 번 뺄 수 있다
    key = (W, H, vents)
    if getattr(it, "_panel70", (None,))[0] != key:
        it._panel70 = (key, _cut(it, vents))
    return it._panel70[1]
