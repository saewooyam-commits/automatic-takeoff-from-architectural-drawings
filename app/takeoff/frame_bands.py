"""축척을 확인한 일람표에서만, 기존 조각 판독이 남긴 단차를 창틀 외곽으로 잰다.
도면 좌표는 아래로 증가한다. 단위 mm. 치수 값을 다시 축척 계수로 쓰지 않는다.
"""
import math
import re
from collections import defaultdict

from .size_c68 import _profile, _closed_edges, _covered, _other_tags


def _scale(ds):
    """같은 구간을 반복 기입해도 한 번만 센다. 글이 다른 자리는 그림 전체를 보류."""
    seen = {}
    for d in ds:
        a, b = sorted(d["span"])
        n = d.get("disp")
        if n is None:
            # 측정값만 있는 치수는 축척 확인 개수에 넣지 않는다.
            if abs(d["val"] - (b-a)) > .51:
                return False
            continue
        key = d["o"], round(a), round(b)
        seen[key] = (seen.get(key, True) and n > 0 and abs(n-(b-a)) <= .51
                     and abs(d["val"]-(b-a)) <= .51)
    return len(seen) >= 8 and all(seen.values()) and {k[0] for k in seen} == {"h", "v"}


def _measure(ds, axis, origin):
    """공통 눈금에서만 부분 치수를 이어 더한다. 겹치는 구간을 두 번 더하지 않는다."""
    edges = defaultdict(set)
    for d in ds:
        if d["o"] != axis or d.get("disp") is None:
            continue
        a, b = sorted(round(x-origin) for x in d["span"])
        n = d["disp"]
        if a < b and n == b-a:
            edges[a].add((b, int(n)))

    def length(lo, hi):
        sums = {lo: 0}
        for a in sorted(edges):
            if a in sums:
                for b, n in edges[a]:
                    if b <= hi:
                        sums[b] = sums[a] + n
        if hi in sums:
            return sums[hi]
        # 한쪽 끝에서 잰 총치수와 후퇴 치수가 모두 있으면 차로도 닫힌다.
        if any({lo, hi} <= {b for b, n in row} for row in edges.values()):
            return hi-lo
        if {b for b, n in edges.get(lo, ())} & {b for b, n in edges.get(hi, ())}:
            return hi-lo
    return length


def _clear(gaps, segs, words, circles, width, height, folds):
    """빈자리 안에서 끝나는 선·글은 보류. 양쪽으로 벗어나는 보조선은 틀선이 아니다."""
    for l, t, r, b in gaps:
        if l >= r or t >= b:
            continue
        leaders = set()
        for x, y, txt, start in words:
            if not (l < x < r and t < y < b):
                continue
            if (x, y) in folds:
                continue
            # 틀 안에서 시작해 설명 글의 첫 글자까지 닿은 수평 지시선만 인정.
            if l and re.fullmatch(r"스[펜팬]드럴구간\s*\([^()]*단열재\)", txt):
                lead = [s for s in segs for a, c, e, g in [s]
                        if c == g == y and 0 <= min(a, e) < l < max(a, e) == start]
                if lead:
                    leaders.update(lead)
                    continue
            return False
        if any(l < x < r and t < y < b for x, y in circles):
            return False
        for s in segs:
            x, y, u, v = s
            a, z = sorted((x, u))
            m, n = sorted((y, v))
            if z <= l or a >= r or n <= t or m >= b or s in leaders:
                continue
            if x == u and m < 0 and n >= height:
                continue
            if y == v and a < 0 and z > width:
                continue
            if y == v and z > width and a < l and (a, y, l, y) in segs:
                continue  # 같은 높이의 실제 아래틀은 단에서 끝나고 보조선만 바깥으로 연장
            return False
    return True


def _dim_number(m):
    """치수 개체가 펼쳐 놓은 숫자 글. 창이 있다는 근거가 아니다."""
    return getattr(m, "dimension", False) and re.fullmatch(r"[\d,. ]+", m.text.strip()) is not None


def _arc_in(gaps, sheet, X, Y):
    """원호(반원 아치 등)는 선 목록에 없다. 시작·가운데·끝점이 빈자리에 있으면 True."""
    for cx, cy, r, *angles in getattr(sheet, "arcs", None) or ():
        for a in angles[:3]:
            x, y = X(cx + r*math.cos(math.radians(a))), Y(cy + r*math.sin(math.radians(a)))
            if any(l < x < q and t < y < b for l, t, q, b in gaps):
                return True
    return False


def _sides(bands, segs, rails, folds):
    """바깥 세로선 안쪽에 동행하는 틀선이 있어야 한다. 접어 그린 모서리는 각도와 복선 가로틀로 확인."""
    posts = [(x, min(y, v), max(y, v)) for x, y, u, v in segs if x == u]
    for t, b, l, r in bands:
        for edge, sign in ((l, 1), (r, -1)):
            if any(15 <= sign*(x-edge) <= 150 and a <= t+100 and z >= b-100
                   and min(b, z)-max(t, a) >= .85*(b-t) for x, a, z in posts):
                continue
            if not any(abs(x-edge) <= 20 for x, _ in folds):
                return False
            # 그림의 맨 위·맨 아래에서는 짝 가로틀을 안쪽 것만 센다(바깥에 지나가는 바닥 마감선은 짝이 아니다).
            # 단이 바뀌는 자리는 옆 단의 겹선이 짝이라 양쪽을 본다.
            if not all(any(abs(y-h) <= 100 and y != h and (not end or into*(y-h) > 0)
                           and any(a <= edge <= z for a, z in row) for y, row in rails.items())
                       for h, into, end in ((t, 1, t == bands[0][0]), (b, -1, b == bands[-1][1]))):
                return False
    return True


def _length(spans, lo, hi):
    """겹쳐 그린(같은 선을 두 번, 거꾸로) 가로선은 한 번만 잰다."""
    total = 0
    for a, b in sorted(spans):
        a, b = max(a, lo), min(b, hi)
        if b > a:
            total += b-a
            lo = b
    return total


def _paired_rails(bands, rails):
    """노출 변의 안쪽에도 평행한 가로틀이 있어야 한다. 마감선 한 줄은 쓰지 않는다."""
    for i, (t, b, l, r) in enumerate(bands):
        for j, y, sign in ((i-1, t, 1), (i+1, b, -1)):
            spans = [(l, r)]
            if 0 <= j < len(bands):
                _, _, a, z = bands[j]
                spans = [(l, a), (z, r)]
            for lo, hi in spans:
                if lo >= hi:
                    continue
                if not any(15 <= sign*(v-y) <= 120 and _length(row, lo, hi) >= .6*(hi-lo)
                           for v, row in rails.items()):
                    return False
    return True


def _horizontal(segs, w, dx, dy, folds):
    bands, rails = _profile(segs)
    if len(bands) < 2 or min(a for _, _, a, _ in bands) != 0 or max(z for _, _, _, z in bands) != w:
        return
    if not (_closed_edges(bands, rails) and _sides(bands, segs, rails, folds)
            and _paired_rails(bands, rails)):
        return
    top, bottom = bands[0][0], bands[-1][1]
    if top < 0 or min(b-t for t, b, l, r in bands) < 150:
        return
    # 가운데가 큰 사선으로 가로질러진 틀은 양 끝 사이 전부가 창인지 알 수 없다.
    if any(abs(x-u) > w/2 and abs(y-v) > (bottom-top)/3 for x, y, u, v in segs):
        return
    gaps, pcs, missing = [], [], set()
    for t, b, l, r in bands:
        gaps.extend([(0, t, l, b), (r, t, w, b)])
        width, height = dx(l, r), dy(t, b)
        if not width:
            missing.add(("폭", l, r))
        if not height:
            missing.add(("높이", t, b))
        pcs.append((width or r-l, height or b-t))
    # 한 번만 꺾이는 단에서 두 축 모두 중심 치수와 어긋나면 다른 단으로 검산할 수 없다.
    if len(bands) == 2 and len({s[0] for s in missing}) == 2:
        return
    return top, bottom, pcs, gaps, len(missing), "위에서 아래로 양쪽 창틀 외곽을 잰 띠"


def _columns(segs, w, h, dx, dy, ticks):
    """윗틀이 같고 아래틀이 다른 전개도. 안쪽 사각 틀의 양쪽 끝으로 중심 치수도 대조."""
    cols, _ = _profile((y, x, v, u) for x, y, u, v in segs)
    if (len(cols) < 2 or cols[0][0] != 0 or cols[-1][1] != w
            or any(t != 0 for _, _, t, _ in cols) or max(b for _, _, _, b in cols) != h):
        return
    posts, rails = defaultdict(list), defaultdict(list)
    for x, y, u, v in segs:
        if x == u:
            posts[x].append(tuple(sorted((y, v))))
        if y == v:
            rails[y].append(tuple(sorted((x, u))))
    pcs, gaps, offsets = [], [], []
    prev = 0
    for l, r, t, b in cols:
        if not _covered(rails[t], l, r) or not _covered(rails[b], l, r):
            return
        # 좌우 안틀은 위·아래에 같은 두께를 남기고, 양끝에서 실제로 닫혀야 한다.
        inset = [(x, a) for x, spans in posts.items() if l <= x < r for a, z in spans
                 if 15 <= a <= 100 and b-z == a]
        if len(inset) < 2:
            return
        (left, d), (right, e) = min(inset), max(inset)
        if (d != e or left-l > d or r-right > d or
                not all(any(a == left for a, z in rails[y]) and any(z == right for a, z in rails[y])
                        for y in (d, b-d))):
            return
        ends = [x for x in ticks if abs(x-r) <= d/2 and dx(prev, x)]
        if len(ends) != 1 or not dy(t, b):
            return
        end = ends[0]
        if end != r:
            if right != end-d/2 or r != end+d/2:
                return
            offsets.append(abs(end-r))
        pcs.append((dx(prev, end), dy(t, b)))
        gaps.append((l, b, r, h))
        prev = end
    if prev == w and len({b for _, b in pcs}) > 1:
        src = "왼쪽부터 아래틀 높이가 다른 칸마다 폭·높이 치수 합"
        if offsets:
            src += f" (아래틀 끝과 폭 치수 경계 차이 최대 {max(offsets)}㎜, 치수 우선, 확인)"
        return 0, h, pcs, gaps, 0, src


def _overlap(tags, items):
    details = []
    for code, n in sorted(tags.items()):
        sizes = {(i.width, i.height) for i in items if i.code == code}
        label = f"{code} {n}곳"
        if len(sizes) == 1:
            w, h = sizes.pop()
            if w and h:
                label += f" {w}×{h} 겹침 {n*w*h/1e6:.4f}㎡"
        details.append(label)
    return f"안에 따로 세는 부호 {sum(tags.values())}곳(면적 겹침, 확인) " + ", ".join(details) + " — 자동 차감 안 함"


def read(it, items):
    sh = getattr(it, "region_sheet", None)
    if not (getattr(sh, "sched_rules", None) or {}).get("창틀선조각"):
        return
    if not getattr(it, "region", None) or not it.width or getattr(it, "pieces", None):
        return
    if any(any(s in n for s in ("글로 적힌 규격", "90° 돌려", "90° 눕혀", "지운 칸")) for n in it.notes):
        return
    try:
        return _read(it, items, sh)
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        # 한 칸에 좌표·치수가 빠져도 뒤 부호들의 조각 계산을 계속한다.
        it.notes.append("창틀 선과 치수 대조 불가, 앞 규격 유지, 확인")


def _read(it, items, sh):
    unfolded = getattr(it, "unfolded_blank", False)
    folded = getattr(it, "fold_marks", 0)
    if not (unfolded or it.height):
        return
    l, t, r, b = it.region
    ds = [d for d in sh.dims if d["o"] in ("h", "v") and l < d["tx"] < r and t < d["ty"] < b]
    above = [d for d in sh.dims if d["o"] == "h" and l < d["tx"] < r and t-3000 <= d["ty"] <= t
             and abs(d.get("py", d["ty"])-t) <= 100]
    if not _scale(ds) or not _scale(ds + above):
        if unfolded or any("쪽에 창틀 선이 없는 자리" in n for n in it.notes):
            it.notes.append("그림 축척을 확인하지 못해 창틀 선으로 조각을 재지 않음, 앞 규격 유지, 확인")
        return
    ds += above
    x0, y0 = [min(min(d["span"]) for d in ds if d["o"] == o) for o in ("h", "v")]
    def X(x):
        return round(x-x0)
    def Y(y):
        return round(y-y0)
    dx, dy = _measure(ds, "h", x0), _measure(ds, "v", y0)
    w, h = it.width, max(Y(max(d["span"])) for d in ds if d["o"] == "v")
    ticks = {X(a) for d in ds if d["o"] == "h" for a in d["span"]}
    if max(ticks) != w or not dx(0, w):
        return
    dim_text = {(X(d["tx"]), Y(d["ty"]), f"{d['disp']:g}") for d in ds if d.get("disp") is not None}
    words = [(X(m.cx), Y(m.cy), m.text.strip(), X(getattr(m, "x0", m.cx))) for m in sh.texts
             if l < m.cx < r and t < m.cy < b and not _dim_number(m) and
             (X(m.cx), Y(m.cy), m.text.strip().replace(",", "")) not in dim_text]
    folds = {(x, y) for x, y, txt, _ in words if txt == "90°" and any(abs(x-u) <= 20 for u in ticks)}
    raw = {(X(x), Y(y), X(u), Y(v)) for x, y, u, v in sh.segments
           if min(x, u) < r and max(x, u) > l and min(y, v) < b and max(y, v) > t}
    segs = {(x, y, u, v) for x, y, u, v in raw if 0 <= min(x, u) <= max(x, u) <= w
            and 0 <= min(y, v) <= max(y, v) <= h}
    result = _horizontal(segs, w, dx, dy, folds)
    if not result and folded and h == it.height:
        result = _columns(segs, w, h, dx, dy, ticks)
    if not result:
        return
    top, bottom, pcs, gaps, count, src = result
    circles = [(X(x), Y(y)) for x, y, *_ in getattr(sh, "circles", ())]
    # 창틀 위·아래로 치수가 더 뻗은 자리도 비어 있어야 뺀다(못 읽은 단·아치를 창대로 보지 않게).
    ends = [(0, 0, w, top), (0, bottom, w, h)]
    gaps += ends
    if not _clear(gaps, raw, words, circles, w, bottom, folds) or _arc_in(ends, sh, X, Y):
        return
    height = bottom-top
    if not dy(top, bottom) or not dy(0, h):
        return
    notices = []
    if count:
        notices.append(f"조각 경계 {count}곳은 치수 글이 없어 창틀 선으로 잼(그림 축척 확인됨), 확인")
    elif "확인" in src:
        notices.append(src)
    tags = _other_tags(sh, it)
    if tags:
        notices.append(_overlap(tags, items))
    it.height = height
    it.notes[:] = [n for n in it.notes if not ("쪽에 창틀 선이 없는 자리" in n or n.startswith("띠별 조각 보류")
                   or n == "창틀 선이 없는 구간(창대·벽)의 치수는 제외하고 높이 산정"
                   or unfolded and (n.startswith(("펼친 그림(모서리", "치수 자동인식 실패", "이어진 가로 치수 합", "전체 치수 "))
                                    or "높이와 면적은 비움" in n))]
    it.notes.extend(notices)
    return {"pieces": pcs, "spec": "+".join(f"{a}*{b}" for a, b in pcs),
            "area": sum(a*b for a, b in pcs)/1e6, "src": src, "frame_checks": notices}

