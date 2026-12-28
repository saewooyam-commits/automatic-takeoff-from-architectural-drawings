"""v68 P4: 문 부호의 지시선을 끝까지 따라가 갈래 끝이 닿는 문 그림을 센다.

묶음선 문은 부호에서 나온 줄기 하나가 가로대·꺾인 선으로 갈라지고 갈래마다 끝이 문 하나에 닿는다.
가로대 길이·문 폭이 조금 달라도 '갈래 끝의 수'는 그대로라서, 갈래 끝이 모두 서로 다른 문 그림에 닿을 때만 읽는다.
하나라도 닿지 않으면 읽지 못한 것으로 돌려 bracket67 의 앞 방식이 그대로 판단한다."""
from collections import defaultdict
from math import dist, floor

CELL = 500.0
ON = 3.0            # 선 위·끝점이 같다고 보는 거리(mm)
SHORT = .1          # 이보다 짧은 선은 무시(글자 높이 배수). 화살촉 토막으로 끊긴 지시선은 이어서 봄
SAME = .6           # 이보다 가까운 갈래 끝은 한 끝(화살촉)
LONG = 40           # 이보다 긴 선은 벽·통기선으로 보고 타지 않음(글자 높이 배수)
EDGES = 24          # 한 부호에서 따라가는 선의 최대 수
TOUCH = .25         # 갈래 끝과 문 그림 사이 틈(글자 높이 배수)
NEAR_W = .15        # 문 그림 폭과 일람표 폭의 차
MIN_W = .45         # 문 그림으로 보는 최소 폭(일람표 폭 배수)


def _cell(p):
    return floor(p[0] / CELL), floor(p[1] / CELL)


def _cells(a, b, pad=ON):
    for i in range(floor((min(a[0], b[0]) - pad) / CELL), floor((max(a[0], b[0]) + pad) / CELL) + 1):
        for j in range(floor((min(a[1], b[1]) - pad) / CELL), floor((max(a[1], b[1]) + pad) / CELL) + 1):
            yield i, j


def _on_segment(p, a, b):
    """p 가 선분 a-b 의 안쪽(끝점 제외)에 있는가."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    n = (ux * ux + uy * uy) ** .5
    if not n:
        return False
    t = ((p[0] - a[0]) * ux + (p[1] - a[1]) * uy) / n
    off = abs((p[0] - a[0]) * uy - (p[1] - a[1]) * ux) / n
    return off <= ON and ON < t < n - ON


class Index:
    """한 도곽의 선을 끝점 칸·선분 칸으로 나눠 둔다."""

    def __init__(self, edges):
        self.ends = defaultdict(set)
        self.spans = defaultdict(set)
        for a, b in edges:
            d = dist(a, b)
            if d <= ON or d > 60000:
                continue
            e = (a, b)
            self.ends[_cell(a)].add((a, e))
            self.ends[_cell(b)].add((b, e))
            for c in _cells(a, b):
                self.spans[c].add(e)
        # 집합 순서는 실행마다 달라질 수 있어 좌표 순으로 고정한다
        for d in (self.ends, self.spans):
            for k in d:
                d[k] = sorted(d[k])

    def ends_near(self, p, r=ON):
        for c in _cells(p, p, r):
            for q, e in self.ends.get(c, ()):
                if dist(p, q) <= r:
                    yield q, e

    def ends_on(self, a, b):
        """선분 a-b 안쪽에 끝이 닿는 다른 선."""
        for c in _cells(a, b):
            for q, e in self.ends.get(c, ()):
                if _on_segment(q, a, b):
                    yield q, e

    def spans_at(self, p):
        for e in self.spans.get(_cell(p), ()):
            if _on_segment(p, *e):
                yield e


def _collinear(a, b, e):
    """선 e 가 선 a-b 의 곧은 연장(토막 난 가로대)인가."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    n = (ux * ux + uy * uy) ** .5
    return all(abs((p[0] - a[0]) * uy - (p[1] - a[1]) * ux) / n <= ON for p in e)


def _stems(spot, index):
    """부호 네모 변의 한가운데에서 나가는 줄기 [(가까운 끝, 먼 끝)]."""
    h = spot.h
    cx, cy = spot.center
    out = set()
    for c in _cells((cx - 2.5 * h, cy - 2.5 * h), (cx + 2.5 * h, cy + 2.5 * h)):
        for q, (a, b) in index.ends.get(c, ()):
            dx, dy = abs(q[0] - cx) / h, abs(q[1] - cy) / h
            if min(dx, dy) > .25 or abs(max(dx, dy) - 2) > .35:
                continue
            far = b if q == a else a
            if not SHORT * h <= dist(q, far) <= LONG * h:
                continue             # 벽·도곽선은 줄기가 아님
            if dist(spot.center, far) > dist(spot.center, q) + SHORT * h:
                out.add((q, far))
    return sorted(out)


def _walk(spot, index, near, far):
    """줄기에서 뻗은 선을 모두 따라가 (갈래 끝, 이어진 점, 타지 않은 곁가지)를 돌려준다. 따라갈 수 없으면 None."""
    h = spot.h
    ux, uy = far[0] - near[0], far[1] - near[1]
    n = (ux * ux + uy * uy) ** .5
    ux, uy = ux / n, uy / n
    start = (near, far) if (near, far) in index.spans.get(_cell(near), ()) else (far, near)
    seen = {frozenset(start)}
    queue = [start]
    bars = set()         # 줄기와 그 끝의 가로대(가운데에서 갈라지는 선을 받는 선)
    bars.add(frozenset(start))
    joints = []          # (점, 그 점이 다른 선으로 이어졌는가)
    sides = []           # 가로대가 아닌 선 가운데에 끝이 닿는 선(닿은 끝, 선)
    first = True
    while queue:
        a, b = queue.pop()
        is_bar = frozenset((a, b)) in bars
        points = [a, b]
        if is_bar:       # 가로대 가운데에서 내려오는 갈래. 그 밖의 선 가운데에 끝이 닿는 벽·창틀 선은 타지 않는다
            points += [q for q, _ in index.ends_on(a, b) if dist(q, a) > ON and dist(q, b) > ON]
        else:
            sides += [(q, e) for q, e in index.ends_on(a, b) if dist(q, a) > ON and dist(q, b) > ON
                      and SHORT * h <= dist(*e) <= LONG * h]
        for p in points:
            if dist(p, near) <= ON:
                continue
            if (p[0] - near[0]) * ux + (p[1] - near[1]) * uy < -.2 * h:
                return None          # 부호 쪽으로 되돌아옴: 벽·창틀 선을 타고 감
            more = [e for _, e in index.ends_near(p) if SHORT * h <= dist(*e) <= LONG * h]
            if first and p == far:
                more += [e for e in index.spans_at(p) if SHORT * h <= dist(*e) <= LONG * h]
            others = [e for e in more if frozenset(e) != frozenset((a, b))]
            inner = dist(p, a) > ON and dist(p, b) > ON
            joints.append((p, inner or bool(others)))
            for e in others:
                if frozenset(e) not in seen:
                    if len(seen) >= EDGES:
                        return None
                    seen.add(frozenset(e))
                    queue.append(e)
                    # 줄기 끝의 가로대, 그리고 토막 난 가로대의 곧은 연장
                    if (first and p == far) or (is_bar and frozenset((a, b)) != frozenset(start) and _collinear(a, b, e)):
                        bars.add(frozenset(e))
        first = False
    used = {p for p, joined in joints if joined}
    tips = []
    for p, joined in joints:
        if not joined and p not in used and all(dist(p, q) > SAME * h for q in tips):
            tips.append(p)
    return tips, sorted(used), [(q, e) for q, e in sides if frozenset(e) not in seen]


def _touch_box(spot, tip, boxes):
    hits = []
    pad = TOUCH * spot.h
    for box in boxes:
        x = (tip[0] - box.center[0]) * box.axis[0] + (tip[1] - box.center[1]) * box.axis[1]
        y = (tip[1] - box.center[1]) * box.axis[0] - (tip[0] - box.center[0]) * box.axis[1]
        if abs(x) <= box.width / 2 + pad and abs(y) <= box.depth / 2 + pad and MIN_W * spot.width <= box.width <= (1 + NEAR_W) * spot.width:
            hits.append(box)
    if not hits:
        return None
    return min(hits, key=lambda b: (round(abs(b.width - spot.width)), dist(tip, b.center), -b.depth, b.center))


def _side_reach(spot, index, sides):
    """타지 않은 곁가지를 따라 몇 토막 안에 닿는 점들."""
    out, queue = [], [(e[1] if q == e[0] else e[0], 0) for q, e in sides]
    seen = {frozenset(e) for _, e in sides}
    while queue:
        p, depth = queue.pop()
        out.append(p)
        if depth < 3:
            for q, e in index.ends_near(p):
                if frozenset(e) not in seen and SHORT * spot.h <= dist(*e) <= LONG * spot.h:
                    seen.add(frozenset(e))
                    queue.append((e[1] if q == e[0] else e[0], depth + 1))
    return out


def read(spot, index, boxes):
    """(갈래 끝이 모두 서로 다른 문 그림에 닿은 문 네모 목록, 사람이 볼 글).

    못 읽으면 (None, 글 또는 ""). 1개짜리 목록은 묶음선이 아니며 '같은 문을 두 자리가 가리키는지' 검사에만 쓴다."""
    if not spot.width or spot.width <= 0 or spot.h < 3 * ON:     # 글자가 ON 에 견줘 너무 작으면(축척이 다른 도면) 읽지 않음
        return None, ""
    reach = LONG * spot.h
    near_boxes = [b for b in boxes if abs(b.center[0] - spot.center[0]) <= reach and abs(b.center[1] - spot.center[1]) <= reach]
    results = []
    failed = False       # 끝까지 못 따라간 줄기가 있는가
    for near, far in _stems(spot, index):
        walked = _walk(spot, index, near, far)
        # 네모 변에서 바깥으로 곧게 나가는 줄기만 친다(네모 옆을 지나는 벽·창틀 선은 지시선이 아님)
        if walked is None and ((far[0] - near[0]) * (near[0] - spot.center[0]) + (far[1] - near[1]) * (near[1] - spot.center[1])
                               > .7 * dist(near, far) * dist(near, spot.center)):
            failed = True
        if not walked or not walked[0]:
            continue
        tips, joined, sides = walked
        hit = [_touch_box(spot, t, near_boxes) for t in tips]
        if any(b is None for b in hit):
            return None, ""
        if any(dist(p.center, q.center) <= .3 * spot.width for i, p in enumerate(hit) for q in hit[:i]):
            return None, ""
        # 선이 이어진 점이 갈래 끝 없는 다른 문에 닿으면 그 갈래를 잃은 것(닫힌 화살촉·문에서 더 이어진 선)
        for p in joined:
            box = _touch_box(spot, p, near_boxes)
            if box and all(dist(box.center, b.center) > .3 * spot.width for b in hit):
                return None, ""
        # 곁가지가 갈래 끝 없는 다른 문에 닿으면 가로대 가운데의 갈래를 놓친 것일 수 있다
        for p in _side_reach(spot, index, sides):
            box = _touch_box(spot, p, near_boxes)
            if box and len(hit) > 1 and all(dist(box.center, b.center) > .3 * spot.width for b in hit):
                return None, f"갈래 끝으로 세면 {len(hit)}개이나 곁가지가 다른 문에 닿아 세지 않음"
        results.append(hit)
    many = [r for r in results if len(r) > 1]
    if many:
        # 다른 줄기를 못 따라갔거나 그 줄기가 또 다른 문을 가리키면 전체 문 수를 모른다
        other = any(all(dist(r[0].center, b.center) > .3 * spot.width for m in many for b in m) for r in results if len(r) == 1)
        if failed or other:
            return None, f"갈래 끝으로 세면 {len(many[0])}개이나 부호에서 나간 다른 줄기가 있어 세지 않음"
        results = many
    if len(results) != 1:
        return None, ""
    hit = results[0]
    odd = [b for b in hit if abs(b.width - spot.width) > NEAR_W * spot.width]
    if odd:
        # 일람표 폭과 다른 네모는 양개문의 두 짝·기둥일 수 있어 세지 않고 알리기만 한다
        if len(hit) < 2:
            return None, ""
        return None, (f"갈래 끝으로 세면 {len(hit)}개이나 그려진 네모 폭 {min(b.width for b in odd):,.0f} 이 "
                      f"일람표 폭 {spot.width:,.0f} 과 달라 세지 않음")
    return hit, ""
