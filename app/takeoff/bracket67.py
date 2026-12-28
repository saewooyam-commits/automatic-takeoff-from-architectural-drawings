"""창호안내도 묶음선. 현장 판정 뒤에만 실행하고, 도곽마다 네모를 한 번씩 배분한다."""
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from math import dist, isfinite

from . import bracket_tree, planwin67, schedule2, sheets67

WIDTH = .01
END = .065      # 가로대 끝과 창 중심축 사이 거리 / 창 폭
ROW = .03       # 같은 줄의 중심선 오차 / 창 폭
END_WIDE = .11  # v68: 넓힌 허용(묶음선_창끝넓힘). 그림에서 센 수 = 일람표 개수일 때만 확정하므로 넓혀도 검산이 남는다
SHIFT = .25     # v68: 가로대가 통째로 밀려 그려진 경우(묶음선_밀린가로대)의 밀림 한도 / 창 폭


def _point(p):
    return tuple(round(float(z), 3) for z in p)


def _edge(q):
    return tuple(sorted((_point(q[:2]), _point(q[2:4]))))


def _axis(a, b):
    length = dist(a, b)
    return ((b[0] - a[0]) / length, (b[1] - a[1]) / length)


def _project(origin, axis, p):
    x, y = p[0] - origin[0], p[1] - origin[1]
    return x * axis[0] + y * axis[1], y * axis[0] - x * axis[1]


@dataclass(frozen=True)
class Box:
    center: tuple
    axis: tuple
    width: float
    depth: float

    def fits(self, w):
        return w > 0 and abs(self.width - w) <= WIDTH * w + 1e-8

    def touches(self, point):
        x, y = _project(self.center, self.axis, point)
        return abs(x) <= self.width / 2 + 1 and abs(y) <= self.depth / 2 + 1


def _rectangles(edges):
    """실제로 연결된 네 변만. 긴 변을 기준으로 보므로 세로·경사 창도 같다."""
    adj = defaultdict(set)
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    boxes = set()
    sides = set()
    for a, b in edges:
        w = dist(a, b)
        if not w:
            continue
        axis = _axis(a, b)
        for d in adj[a] - {b}:
            dx, depth = _project(a, axis, d)
            if not 0 < abs(depth) < w or abs(dx) > .02 * abs(depth):
                continue
            for c in adj[b] & adj[d]:
                if c == a or c == b:
                    continue
                x, y = _project(a, axis, c)
                if abs(x - w - dx) > .002 * w or abs(y - depth) > .002 * w:
                    continue
                if (a, b) > tuple(sorted((d, c))):
                    continue
                center = ((a[0]+b[0]+c[0]+d[0])/4, (a[1]+b[1]+c[1]+d[1])/4)
                boxes.add(Box(center, axis, w, abs(depth)))
                sides.update(tuple(sorted(pair)) for pair in ((a,b),(b,c),(c,d),(d,a)))
    return boxes, sides


@dataclass(eq=False)
class Spot:
    code: str
    floors: tuple
    center: tuple
    h: float
    width: float
    door: bool
    bar: tuple = ()
    row: list = field(default_factory=list)
    owned: set = field(default_factory=set)
    reason: str = ""
    bent: bool = False
    tree: list = field(default_factory=list)     # v68: 갈래 끝이 닿은 문 네모(묶음선_문갈래세기)
    how: str = ""                                # v68: 어떤 넓힌 방법으로 읽었는지
    frame: int = 0                               # v68: 도곽 차례(남은 문 그림 검사)
    frame_boxes: set = field(default_factory=set)
    point: object = None                         # v68: 부호 하나가 가리키는 문 네모 1개
    note: str = ""                               # v68: 사람이 볼 글
    extra: list = field(default_factory=list)    # v68 q2: 가로대 방식 두 문 사이에서 갈래 끝 방식이 더 읽은 문
    before: tuple = ()                           # v68 q2: 넓히기 전 (row, tree, note, 되돌릴 때 적을 글)
    by_tip: bool = False                         # v68: 앞 방식이 못 읽은 단독 자리를 갈래 끝 하나로 읽음

    @property
    def count(self):
        return len(self.owned) if self.bar else 1


def _row(spot, boxes, end=END):
    a, b = spot.bar
    axis = _axis(a, b)
    length = dist(a, b)
    w = spot.width
    candidates = _candidates(spot, boxes, axis, a, b, -end*w, length + end*w)
    rows = []
    for x, y, left in candidates:
        if abs(x) > end*w or not left.fits(w):
            continue
        row = sorted(((u, box) for u, v, box in candidates if abs(y-v) <= ROW*w),
                     key=lambda pair: pair[0])
        if (len(row) >= 2 and row[0][1] == left and abs(row[-1][0]-length) <= end*w
                and row[-1][1].fits(w) and all(v-u >= .49*(p.width+q.width)
                for (u,p),(v,q) in zip(row, row[1:]))):
            rows.append([box for _, box in row])
    return rows[0] if len(rows) == 1 else []


def _candidates(spot, boxes, axis, a, b, lo, hi):
    y_tag = _project(a, axis, spot.center)[1]
    out = []
    for box in boxes:
        if abs(axis[0]*box.axis[1] - axis[1]*box.axis[0]) > .01:
            continue
        x, y = _project(a, axis, box.center)
        if (lo <= x <= hi and y*y_tag < 0
                and box.depth/2 <= abs(y) <= 7*spot.h):
            out.append((x, y, box))
    return out


def _shifted_row(spot, boxes):
    """가로대 길이는 첫 창 중심 ~ 끝 창 중심과 같은데(2% 안) 통째로 밀려 그려진 경우. 같은 폭 창이 잇따라 놓인 줄 하나만."""
    a, b = spot.bar
    axis = _axis(a, b)
    length = dist(a, b)
    w = spot.width
    found = set()
    cand = _candidates(spot, boxes, axis, a, b, -SHIFT*w, length + SHIFT*w)
    for x, y, left in cand:
        if abs(x) > SHIFT*w or not left.fits(w):
            continue
        row = sorted(((u, box) for u, v, box in cand if abs(y-v) <= ROW*w), key=lambda p: p[0])
        row = [p for p in row if p[0] >= x - 1e-6]
        for k in range(1, len(row)):
            u, last = row[k]
            if abs((u - x) - length) <= .02*w and abs(u - length) <= SHIFT*w and last.fits(w):
                part = row[:k+1]
                if all(q.fits(w) and v-p >= .49*(r.width+q.width) for (p,r),(v,q) in zip(part, part[1:])):
                    found.add(tuple(box for _, box in part))
    return list(found.pop()) if len(found) == 1 else []


def _wide_row(spot, boxes):
    """넓힌 허용으로 다시 읽기. 읽은 방법을 spot.how 에 남긴다."""
    if sheets67.on("묶음선_창끝넓힘"):
        row = _row(spot, boxes, END_WIDE)
        if row:
            spot.how = "가로대 끝이 창 중심에서 조금 벗어남"
            return row
    if sheets67.on("묶음선_밀린가로대"):
        row = _shifted_row(spot, boxes)
        if row:
            spot.how = "가로대가 창 줄과 길이는 같고 밀려 그려짐"
            return row
    return []


def _branches(spot, edges, boxes):
    """문 부호의 가로대 양 끝에서 한두 번 꺾이는 선을 따라간다. 양쪽 모두 문에 닿아야 한다."""
    a, b = spot.bar
    axis = _axis(a, b)
    sign = _project(a, axis, spot.center)[1]
    hits = []
    for start in (a, b):
        prev, here = (b if start == a else a), start
        for step in range(2):
            nxt = [v if u == here else u for u,v in edges if here in (u,v)
                   and prev not in (u,v) and 0 < dist(u,v) <= 5*spot.h]
            if len(nxt) != 1:
                return []
            prev, here = here, nxt[0]
            x, y = _project(start, axis, here)
            if y*sign >= 0 or (step == 0 and abs(x) > .05*abs(y)):
                return []
            found = [box for box in boxes if box.fits(spot.width) and box.touches(here)]
            if found:
                if len(found) != 1:
                    return []
                hits.append(found[0])
                break
    return hits if len(set(hits)) == 2 else []


def _loose_bar(spot, edges, sides, boxes):
    """줄기가 없어도 가까운 열린 선이 창 줄과 나란하면 검토 대상으로만 남긴다."""
    for a, b in edges - sides:
        length = dist(a, b)
        if length < 6 * spot.h:
            continue
        axis = _axis(a,b)
        x,y = _project(a, axis, spot.center)
        if abs(x-length/2) > spot.h or not 1.5*spot.h <= abs(y) <= 4*spot.h:
            continue
        if any(p in edge for p in (a,b) for edge in edges if edge != (a,b)):
            continue
        offsets = []
        for box in boxes:
            if not box.fits(spot.width) or abs(axis[0]*box.axis[1] - axis[1]*box.axis[0]) > .01:
                continue
            u,v = _project(a, axis, box.center)
            if -END*spot.width <= u <= length+END*spot.width and y*v < 0 and abs(v) <= 7*spot.h:
                offsets.append(v)
        if any(abs(u-v) <= ROW*spot.width for i,u in enumerate(offsets) for v in offsets[:i]):
            return a,b
    return ()


def _read(f, tag, spot, edges, boxes, sides):
    bars = set()
    for q, stem in sheets67._bars(f, tag[3], tag[4], spot.h, trace=True):
        bar = _edge(q)
        line = _edge(stem)
        if line not in edges or bar not in edges or bar in sides or line in sides:
            continue
        if max(dist(spot.center, p) for p in line) > 6 * spot.h:
            continue
        if spot.door:
            # 네모 부호 변의 한가운데에서 나온 줄기. 주변 벽과 문틀은 제외한다.
            near = min(line, key=lambda p: dist(spot.center, p))
            dx, dy = (abs(v-u)/spot.h for u,v in zip(spot.center, near))
            if min(dx,dy) > .25 or abs(max(dx,dy) - 2) > .35:
                continue
            # 부호에서 멀리 뻗은 벽선이나 도곽선은 짧은 갈래로 받지 않는다.
            if dist(*bar) > 20 * spot.h:
                continue
        bars.add(bar)
    if not bars:
        if not spot.door:
            spot.bar = _loose_bar(spot, edges, sides, boxes)
            if spot.bar:
                spot.reason = "가까운 가로대와 부호 사이의 줄기 미확인"
            return
        # 문은 짧은 갈래를 빠뜨릴 수 있어 단독 자리도 규격에 맞는 문 한 개를 확인한다.
        singles = []
        for box in boxes:
            x, y = _project(box.center, box.axis, spot.center)
            if box.fits(spot.width) and abs(x) <= END*spot.width and box.depth/2 < abs(y) <= 7*spot.h:
                singles.append(box)
        if len(singles) != 1:
            spot.reason = "단독 문 자리의 그림과 폭 미확인"
        else:
            spot.point = singles[0]
        return
    spot.bar = min(bars)
    if len(bars) != 1:
        spot.reason = "줄기에서 가로대가 여럿 잡힘"
    elif not spot.width or not isfinite(spot.width):
        spot.reason = "일람표 폭 미확인"
    else:
        spot.row = _row(spot, boxes)
        if not spot.door and not spot.row:
            spot.row = _wide_row(spot, boxes)
        if spot.door and not spot.row:
            spot.row = _branches(spot, edges, boxes)
            spot.bent = bool(spot.row)
        if not spot.row:
            spot.reason = "양 끝의 중심·같은 줄·폭 또는 갈래의 닿는 곳 미확인"


def _add_tree(spot, hit, note):
    """앞 방식(_read)의 결과에 문 갈래 읽기를 보탠다. 앞 방식이 읽은 자리는 바꾸지 않고, 1개짜리 갈래는 묶음선으로 치지 않는다."""
    spot.note = note
    if not hit:
        return
    if len(hit) < 2:
        # 1개짜리 갈래는 묶음선으로 치지 않는다. 가로대가 아예 없는 자리에서는 단독 부호의 문 1개로만 본다
        if not spot.row:
            spot.point = hit[0]
            if not spot.bar and spot.reason:
                spot.reason, spot.by_tip = "", True
        return
    if spot.row:
        same = len(hit) == len(spot.row) and all(any(dist(b.center, r.center) <= .3*b.width for r in spot.row) for b in hit)
        if same and not spot.reason:
            spot.tree = hit
        elif not same and sheets67.on("묶음선_갈래끝사이문") and _holds_between(spot, hit):
            spot.how = (f"가로대 방식 {len(spot.row)}개, 갈래 끝 방식 {len(hit)}개 — 갈래 끝 쪽이 가로대 방식의 문을 모두 담고 "
                        f"더 읽은 문이 그 사이에 있어 {len(hit)}개로 셈")
            a, b = spot.bar
            axis = _axis(a, b)
            spot.before = (list(spot.row), list(spot.tree), spot.note,
                           f"갈래 끝으로 세면 {len(hit)}개, 가로대로 읽은 것은 {len(spot.row)}개 — 더 읽은 문을 다른 부호도 가리켜 정하지 않고 앞 판독을 둠")
            spot.extra = [c for c in hit if not any(dist(c.center, r.center) <= .3*c.width for r in spot.row)]
            spot.row = sorted(hit, key=lambda c: (_project(a, axis, c.center)[0], c.center))
            spot.tree = list(spot.row)
        elif not same:
            spot.note = f"갈래 끝으로 세면 {len(hit)}개, 가로대로 읽은 것은 {len(spot.row)}개 — 정하지 않고 앞 판독을 둠"
        return
    spot.tree, spot.owned, spot.reason, spot.bent, spot.point = hit, set(hit), "", False, None
    spot.bar = (spot.center, hit[0].center)     # 여러 문을 가리키는 자리(묶음선)


def _holds_between(spot, hit):
    """갈래 끝 판독(hit)이 가로대 방식의 두 문을 모두 담고, 더 읽은 문이 그 두 문 사이(가로대 범위, 같은 줄·같은 방향)에 있는가."""
    if spot.reason or len(spot.row) != 2 or len(hit) <= len(spot.row) or not all(b.fits(spot.width) for b in hit):
        return False
    a, b = spot.bar
    axis = _axis(a, b)
    used = []
    for r in spot.row:
        same = [h for h in hit if dist(h.center, r.center) <= .3*r.width]
        if len(same) != 1 or same[0] in used:
            return False
        used.append(same[0])
    first, last = spot.row
    u0, u1 = sorted((_project(a, axis, first.center)[0], _project(a, axis, last.center)[0]))
    for h in hit:
        if h in used:
            continue
        u = _project(a, axis, h.center)[0]
        if not u0 < u < u1:
            return False
        for r in spot.row:
            if abs(r.axis[0]*h.axis[1] - r.axis[1]*h.axis[0]) > .01 or abs(_project(r.center, axis, h.center)[1]) > ROW*spot.width:
                return False
    return True


def _alternate(p, q):
    """겹친 구간의 양 끝 주인이 서로의 끝점과 모순되지 않는 유일한 교대 배분."""
    if p.code == q.code or p.width != q.width or p.bent or q.bent:
        return False
    shared = set(p.row) & set(q.row)
    if len(shared) < 2 or not all(b.fits(p.width) and b.fits(q.width) for b in shared):
        return False
    common = [b for b in p.row if b in shared]
    if [b for b in q.row if b in shared] not in (common, common[::-1]):
        return False
    ends = {s: {s.row[0], s.row[-1]} for s in (p, q)}
    if ends[p] & ends[q] or not all(b in ends[p] | ends[q] for b in (common[0], common[-1])):
        return False
    choices = []
    for first, second in ((p,q), (q,p)):
        split = {first: set(common[::2]), second: set(common[1::2])}
        if all(ends[s] & shared <= split[s] for s in (p,q)):
            choices.append(split)
    if len(choices) != 1:
        return False
    for s in (p,q):
        s.owned.difference_update(shared)
        s.owned.update(choices[0][s])
    return True


def _assign(spots, links, dependencies):
    """네모를 놓고 다투는 부호를 먼저 모은다. 다른 폭은 그 네모의 주인이 확인돼야 뺀다."""
    for s in spots:                      # v68 q2: 갈래 끝 방식이 더 읽은 문을 다른 자리도 가리키면 넓히지 않는다(앞 판독 그대로)
        if not s.extra:
            continue
        for o in spots:
            marks = o.tree + o.row + ([o.point] if o.point else [])
            if o is not s and o.frame == s.frame and any(dist(box.center, b.center) <= .3*box.width for box in s.extra for b in marks):
                s.row, s.tree, note, s.note = s.before
                s.extra, s.how = [], ""
                break
    claims = defaultdict(list)
    grouped = [s for s in spots if s.row]
    for s in grouped:
        for box in s.row:
            if box.fits(s.width):
                claims[box].append(s)
                s.owned.add(box)
    # 가로대가 없는 별도 부호가 바로 마주 보는 네모는 그 부호의 한 자리다.
    new = [s for s in spots if (s.tree and not s.row) or s.by_tip]   # 앞 방식이 읽은 자리끼리는 앞 방식의 배분을 그대로 쓴다
    for s in new:
        for box in s.tree or [s.point]:
            # 갈래 끝이 닿은 문은 그 자리의 것. 다른 자리(같은 부호 포함)가 같은 문을 가리키면 둘 다 보류한다
            for o in spots:
                marks = o.tree + o.row + ([o.point] if o.point else [])
                if o is not s and o.frame == s.frame and any(dist(box.center, b.center) <= .3*box.width for b in marks):
                    s.reason = o.reason = "한 문을 두 자리가 가리킴"
    for s in spots:
        if s.bar or s.reason or s.tree:
            continue
        hits = []
        for box in {b for g in grouped if g.door == s.door for b in g.row}:
            x, y = _project(box.center, box.axis, s.center)
            if abs(x) <= END*box.width and box.depth/2 < abs(y) <= 8*s.h and box.fits(s.width):
                hits.append(box)
        if len(hits) == 1:
            claims[hits[0]].append(s)
        elif hits:
            for box in hits:
                for owner in claims[box]:
                    owner.reason = "단독 부호가 가리키는 네모가 여럿"
    pairs = set()
    for box, owners in claims.items():
        if len(owners) <= 1:
            continue
        if len(owners) == 2 and all(o.bar for o in owners):
            pairs.add(tuple(owners))
        elif (len(owners) == 2 and owners[0].bar and not owners[1].bar
              and box not in (owners[0].row[0],owners[0].row[-1])):
            owners[0].owned.discard(box)
            dependencies[owners[0].code].add(owners[1].code)
        else:
            for s in owners:
                s.reason = "네모의 주인이 둘 이상"
    degree = Counter(s for pair in pairs for s in pair)
    for p, q in pairs:
        links[p.code].add(q.code)
        links[q.code].add(p.code)
        try:
            if degree[p] > 1 or degree[q] > 1 or not _alternate(p, q):
                p.reason = q.reason = "겹친 가로대를 한 가지로 나눌 수 없음"
        except Exception:
            p.reason = q.reason = "겹친 묶음선 배분 오류"
    for s in grouped:
        for box in s.row:
            if box.fits(s.width):
                continue
            others = [o for o in claims[box] if o.code != s.code and (not o.bar or box in o.owned)]
            if len(others) != 1:
                s.reason = "사이에 다른 폭의 네모가 있고 주인 미확인"
            else:
                dependencies[s.code].add(others[0].code)


def _taken(spots):
    """도곽별로 어느 부호가 가리킨 문 그림. 보류한 자리의 것은 가리킨 것으로 치지 않는다."""
    out = defaultdict(list)
    for s in spots:
        if not s.reason:
            out[s.frame] += list(s.tree) + list(s.owned) + ([s.point] if s.point else [])
    return out


def _loose_doors(group, taken, others=()):
    """문 갈래로 읽은 자리의 문들과 같은 줄(또는 그 사이)에 있으면서 아무 부호도 가리키지 않는 같은 폭 문 그림."""
    out = set()
    for s in group:
        if not s.tree:
            continue
        xs = [b.center[0] for b in s.tree]
        ys = [b.center[1] for b in s.tree]
        m = s.width / 2
        for box in s.frame_boxes:
            if not box.fits(s.width) or any(dist(box.center, t.center) <= .6*s.width for t in taken[s.frame]):
                continue
            between = min(xs)-m <= box.center[0] <= max(xs)+m and min(ys)-m <= box.center[1] <= max(ys)+m
            in_line = False
            for t in s.tree:
                x, y = _project(t.center, t.axis, box.center)
                if (abs(t.axis[0]*box.axis[1] - t.axis[1]*box.axis[0]) <= .01
                        and abs(x) <= bracket_tree.LONG*s.h and abs(y) <= max(ROW*s.width, t.depth)):
                    in_line = True
            if (between or in_line) and not (any(s.extra for s in group) and _not_loose(s, box, others)):
                out.add((s.frame, box.center))
    return out


def _not_loose(spot, box, others):
    """(갈래 끝 사이 문으로 넓힌 부호만) 남은 문으로 치지 않는 네모: 문 그림이라 보기에 너무 얇은 것,
    다른 부호의 외자리 부호가 바로 아래·위에서 가리키는 것."""
    if box.depth < .5*min(t.depth for t in spot.tree):
        return True
    for o in others:
        if o.code == spot.code or o.frame != spot.frame or o.bar:
            continue
        x, y = _project(box.center, box.axis, o.center)
        if abs(x) <= END*box.width and box.depth/2 < abs(y) <= 8*o.h:
            return True
    return False


def _door_count_stands(group, taken, others=()):
    """일람표 개수와 다른 문 부호에서 그림 수를 쓸 수 있는가: 여러 문을 가리키는 자리는 모두 갈래 끝으로 읽었고,
    갈래 끝의 문 폭이 일람표 폭과 같고(1%), 같은 줄에 아무 부호도 가리키지 않는 같은 폭 문이 남지 않아야 한다."""
    if any(s.bar and (not s.tree or not all(b.fits(s.width) for b in s.tree)) for s in group):
        return False
    return not _loose_doors(group, taken, others)


def _by_place(group, listed):
    """자리마다 읽음/못 읽음을 적는다. 못 읽은 자리는 1개로만 쳐서 보여 준다(수량은 바꾸지 않음)."""
    read = [s for s in group if not s.reason]
    unread = [s for s in group if s.reason]
    if not unread or not any(s.bar for s in group):
        return ""
    where = Counter("·".join(s.floors) for s in unread)
    a = sum(s.count * len(s.floors) for s in read)
    b = a + sum(len(s.floors) for s in unread)
    text = (f"; 자리별: 읽음 {len(read)}곳(그림 {a}개), 못 읽음 {len(unread)}곳("
            + ", ".join(f"{fl} {n}곳" if n > 1 else fl for fl, n in sorted(where.items()))
            + f") — 못 읽은 자리에 창·문이 여러 개일 수 있음. 못 읽은 자리를 1개로 쳐도 {b}개")
    if isinstance(listed, (int, float)):
        text += f"(일람표 {listed:g}개)"
    return text


def evaluate(pc, items, log=print):
    """기존 현장 조건을 통과한 경우에만 사본을 만든다. 부호별 실패·겹친 짝의 실패를 모두 걸러낸다."""
    if not getattr(pc, "bracket", None) or not sheets67.on("묶음선창세기"):
        return None
    from .pipeline_dxf import is_multistorey
    by = {it.code: it for it in items}
    places = defaultdict(list)
    links, dependencies = defaultdict(set), defaultdict(set)
    layers = {}
    failed = {}
    for f, floors, tags in pc.plan_frames:
        if isinstance(floors, str):
            floors = (floors,)
        source = getattr(f, "source", None)
        if source not in layers:
            layers[source] = {_edge(q) for q in planwin67.STORE.get(source, ())}
        all_edges = {_edge(q) for q in f.segments}
        sets = {}
        tree_index = None
        spots = []
        for tag in tags:
            code = tag[0]
            it = by.get(code)
            if it is None:
                continue
            try:
                t, u = tag[3:5]
                door = bool(schedule2.DOOR_TYPES.search(it.type))
                spot = Spot(code, floors, ((t.cx+u.cx)/2,(t.cy+u.cy)/2),
                            schedule2._height(t), float(it.width or 0), door)
                places[code].append(spot)
                spots.append(spot)
                if t is u:
                    spot.reason = "한 줄 부호의 지시선 미확인"
                    continue
                if door not in sets:
                    edges = all_edges if door or not layers[source] else all_edges & layers[source]
                    sets[door] = (edges, *_rectangles(edges))
                spot.frame, spot.frame_boxes = id(f), sets[door][1]
                _read(f, tag, spot, *sets[door])
                if door and sheets67.on("묶음선_문갈래세기"):
                    # 새 방식의 오류는 새 방식만 건너뛴다(앞 방식 결과 유지)
                    try:
                        if tree_index is None:
                            # 문 네모의 변은 지시선이 아니므로 타지 않는다
                            tree_index = bracket_tree.Index(sets[door][0] - sets[door][2])
                        _add_tree(spot, *bracket_tree.read(spot, tree_index, sets[door][1]))
                    except Exception as exc:
                        log(f"  !! 묶음선 {code} 문 갈래 읽기 실패(앞 방식 결과를 씀): {exc}")
            except Exception as exc:
                failed[code] = "자리 판독 오류"
                log(f"  !! 묶음선 {code} 판독 실패(앞 버전대로 둠): {exc}")
        _assign(spots, links, dependencies)

    updates, frames, marks = {}, {}, dict(pc.bracket)
    every = [s for g in places.values() for s in g]
    taken = _taken(every)
    differs = {}
    hints = {}
    for code, group in places.items():
        said = sorted({s.note for s in group if s.note})
        if said:
            hints[code] = "사람이 볼 것: 묶음선 갈래 — " + " / ".join(said)
    # 같은 규격의 접미 문자 변형이 일람표에만 있으면, 여러 그림 중 어느 것이 변형인지 가를 수 없다.
    variants = {c[:-1] for c, it in by.items() if c and c[-1].isalpha() and c not in pc
                and c[:-1] in by and (it.width, it.height) == (by[c[:-1]].width, by[c[:-1]].height)}
    if sheets67.on("변형부호_짝후보_합치지않기"):
        # v68: 평면도에 '502-1' 처럼 따로 남은 부호가 있으면 일람표의 502A 는 그것일 수 있어, 502 의 묶음선 판정을 막지 않는다
        # 따로 남은 -번호 부호의 수가 그런 문자 변형 수 이상일 때만 푼다(남는 변형이 있으면 계속 막음)
        variants = {b for b in variants
                    if sum(bool(re.fullmatch(re.escape(b) + r"-\d+", c)) and c not in by for c in pc)
                    < sum(c[:-1] == b and c[-1:].isalpha() and c not in pc
                          and (it.width, it.height) == (by[b].width, by[b].height) for c, it in by.items())}
    for code, group in places.items():
        n = sum(bool(s.bar) for s in group)
        if not n and code not in marks:
            continue
        marks[code] = (max(n, marks.get(code, (0,))[0]), len(group))
        if n < marks[code][0]:
            failed[code] = "기존에 찾은 묶음선을 모두 확인하지 못함"
        if any(s.reason for s in group):
            failed[code] = next(s.reason for s in group if s.reason)
        if code.split("(")[0] in getattr(pc, "dup_codes", set()):
            failed[code] = "일람표 중복 부호"
        if getattr(by[code], "layout", "") == "doorlist":
            failed[code] = "문 번호 목록의 문은 종전 판정 유지"
        if code in variants:
            failed[code] = "같은 규격의 변형 부호가 일람표에만 있음"
        try:
            if is_multistorey(by[code], pc.get(code, {}), sheets67.MULTI_RULES):
                failed[code] = "여러 층에 걸친 창은 종전 판정 유지"
        except Exception as exc:
            failed[code] = "여러 층 창 판정 오류"
            log(f"  !! 묶음선 {code} 판정 실패(앞 버전대로 둠): {exc}")
        raw = Counter(fl for s in group for fl in s.floors)
        if raw != pc.get(code) or code in getattr(pc, "floor_rule", {}):
            failed[code] = "부호 합산·층별 예외 적용 여부 확인"
        if code in failed:
            if sheets67.on("묶음선_자리별표시"):
                failed[code] += _by_place(group, by[code].qty)
            continue
        per, sheets = Counter(), Counter()
        for s in group:
            sheets[s.floors] += s.count
            for fl in s.floors:
                per[fl] += s.count
        # 검토자 p1: 남의 창·벽·이중선을 함께 셀 수 있으므로 그림으로 센 수가 일람표 개수와 같을 때만 믿는다(검산. 일람표 수를 수량으로 쓰지 않음)
        drawn, listed = sum(per.values()), by[code].qty
        if not isinstance(listed, (int, float)) or drawn != listed:
            if (sheets67.on("묶음선_문그림수우선") and group[0].door and isinstance(listed, (int, float))
                    and drawn > sum(len(s.floors) for s in group) and any(s.tree and s.bar for s in group)
                    and _door_count_stands(group, taken, every)):
                differs[code] = listed
            else:
                failed[code] = f"그림으로 세면 {drawn:g}개, 일람표 " + ("미표기" if listed is None else f"{listed:g}개" if isinstance(listed, (int, float)) else f"'{listed}'")
                if sheets67.on("묶음선_자리별표시"):
                    failed[code] += _by_place(group, listed)
        updates[code], frames[code] = per, sheets

    # 한 부호가 다른 층의 부호와 또 짝인 경우까지 보류가 전파되어야 한다.
    changed = True
    while changed:
        changed = False
        for code in updates.keys() - failed.keys():
            if (links[code] | dependencies[code]) & failed.keys():
                failed[code] = "겹치거나 사이에 있는 다른 부호가 보류됨"
                changed = True
    fc = {fl: (idx, cnt.copy()) for fl, (idx, cnt) in getattr(pc, "frame_counts", {}).items()}
    notes = {}
    for code in updates.keys() - failed.keys():
        group = places[code]
        for fl, qty in frames[code].items():
            if fl in fc:
                fc[fl][1][code] = qty
        qty = sum(updates[code].values())
        kind = "문" if group[0].door else "창"
        split = ", 겹친 묶음선을 번갈아 나눔" if links[code] else ""
        tail = f"일람표 {differs[code]:g}개소와 다름 → 확인 필요" if code in differs else "일람표와 같음"
        how = sorted({s.how for s in group if s.how})
        if any(s.tree and s.bar for s in group):
            how.append("갈래 끝이 닿은 문 그림을 셈")
        notes[code] = (f"묶음선이 가리키는 {kind} 그림을 셈: 부호 {len(group)}자리 → "
                       f"{kind} {qty}개{split}, {tail}" + (f" ({'; '.join(how)})" if how else ""))
    for code, hint in hints.items():
        if code in failed:
            failed[code] += "; " + hint
        elif code in notes:
            notes[code] += "; " + hint
    if sheets67.on("묶음선_문갈래세기"):
        for code, group in places.items():
            if code in notes and group[0].door and any(s.tree for s in group):
                loose = _loose_doors(group, taken, every)
                if loose:
                    notes[code] += f"; 사람이 볼 것: 묶음선 갈래 — 같은 줄에 부호가 안 가리킨 같은 폭 문 그림 {len(loose)}개"
    # 묶음선 표시가 없는 부호의 글은 수량을 바꾸지 않고 근거 칸에만 남긴다
    for code, hint in hints.items():
        if code not in notes and code not in marks and pc.get(code):
            updates[code] = Counter(pc[code])
            notes[code] = "묶음선은 세지 않음(평면도 부호 수 그대로); " + hint
    return {c: updates[c] for c in notes}, fc, notes, {c:v for c,v in marks.items() if c not in notes}, failed, places


def _forked_windows(spot, near):
    """부호 한가운데를 지나는 줄기(십자 모양 부호) → 가로대 → 갈래. 갈래 끝마다 양옆 폭의 절반 자리에 창틀 선이 있으면 [갈래 끝], 하나라도 아니면 None.
    near = 부호 둘레의 선 [(x0, y0, x1, y1)]"""
    h, w, c = spot.h, spot.width, spot.center
    tol = .1 * h
    found = []
    bars = [q for q in near if dist(q[:2], q[2:]) >= 6 * h]      # 가로대 후보는 한 번만 거른다
    for a, b in [e for x0, y0, x1, y1 in near for e in (((x0, y0), (x1, y1)), ((x1, y1), (x0, y0)))]:
        length = dist(a, b)
        if length < 3 * h or not h <= dist(b, c) <= 10 * h or dist(a, c) > 3.3 * h:
            continue
        axis = _axis(a, b)
        reach = [length]
        for q in near:                                       # 부호의 팔 끝에서 같은 줄로 이어 그린 지시선(두 토막)까지가 줄기다
            (pu, pv), (ru, rv) = sorted((_project(a, axis, q[:2]), _project(a, axis, q[2:])))
            if abs(pu - length) <= .05 * h and max(abs(pv), abs(rv)) <= .05 * h and ru - pu > .5 * h:
                length = ru
                reach.append(ru)                             # 이어진 선이 가운데 갈래일 수도 있어 원래 길이도 본다
                break
        reach = [far for far in reach if 2.5 * h <= dist((a[0] + axis[0] * far, a[1] + axis[1] * far), c) <= 10 * h]      # 후보마다 따로 거른다
        if not reach:
            continue
        u, v = _project(a, axis, c)
        if abs(v) > .35 * h or u < h:                       # 줄기가 부호 가운데를 지나 반대쪽까지 나와 있어야 한다
            continue
        sides = None
        for q, length in [(q, far) for far in reach for q in bars]:
            p, r = q[:2], q[2:]
            (pu, pv), (ru, rv) = _project(a, axis, p), _project(a, axis, r)
            if abs(pu - length) > tol or abs(ru - length) > tol or min(pv, rv) > tol or max(pv, rv) < -tol:
                continue                                    # 줄기 끝에 닿고 줄기와 직각인 가로대
            tips = []
            for k in near:
                e = sorted((_project(a, axis, k[:2]), _project(a, axis, k[2:])))
                if abs(e[0][0] - length) <= tol and h <= e[1][0] - length <= 10 * h and abs(e[0][1] - e[1][1]) <= tol \
                        and min(pv, rv) - tol <= e[0][1] <= max(pv, rv) + tol and all(abs(e[1][1] - t[1]) > .3 * w for t in tips):
                    tips.append(e[1])
            ends = {min(pv, rv), max(pv, rv)}
            if len(tips) < 2 or any(all(abs(t[1] - z) > tol for t in tips) for z in ends):
                continue                                    # 가로대 양 끝에는 갈래가 있어야 한다(벽선·축선이 아님)
            vs = sorted(t[1] for t in tips)
            if any(hi - lo < .9 * w for lo, hi in zip(vs, vs[1:])):
                continue                                    # 폭 w 인 창이 서로 겹치는 간격(디딤판·루버)
            if sides is None:                                # 가로대와 무관하므로 줄기마다 한 번만
                sides = [sorted((_project(a, axis, k[:2]), _project(a, axis, k[2:]))) for k in near]
                sides = [(e[0][0], e[1][0], e[0][1]) for e in sides if abs(e[0][1] - e[1][1]) <= .01 * w and e[1][0] - e[0][0] > .1 * h]
            if all(any(abs(v0 - (t[1] + z * w / 2)) <= .03 * w and lo - h <= t[0] <= hi + h for lo, hi, v0 in sides) for t in tips for z in (-1, 1)):
                found.append((tips, tuple(sorted((round(a[0] + axis[0] * u - axis[1] * v), round(a[1] + axis[1] * u + axis[0] * v)) for u, v in tips))))
    ends = {e for _, e in found}      # 도면 좌표로 견줌: 같은 갈래 끝이면 겹쳐 그린 줄기, 다르면 모호
    return found[0][0] if len(ends) == 1 else None


def forked(pc, items):
    """묶음선 현장이 아니어도: 한 창 부호의 모든 자리에서 갈래 끝의 창을 읽었고 그 수가 일람표 개수와 같을 때만 그 수로 센다. 반환: {부호: (층별 수, 도곽별 수, 근거 글)}"""
    out = {}
    if not sheets67.on("묶음선_십자부호창"):
        return out
    from .pipeline_dxf import is_multistorey
    for it in items:
        per = pc.get(it.code) or {}
        if not isinstance(it.qty, (int, float)) or not it.width or not 0 < sum(per.values()) < it.qty or schedule2.DOOR_TYPES.search(it.type or "") \
                or it.code in getattr(pc, "floor_rule", {}) or it.code.split("(")[0] in getattr(pc, "dup_codes", set()) or getattr(it, "layout", "") == "doorlist":
            continue
        got, sheets, raw, places = Counter(), Counter(), Counter(), []
        for f, floors, tags in pc.plan_frames:
            floors = (floors,) if isinstance(floors, str) else floors
            for tag in tags:
                if tag[0] != it.code:
                    continue
                t, u = tag[3:5]
                h = schedule2._height(t)
                x, y = (t.cx + u.cx) / 2, (t.cy + u.cy) / 2
                raw.update(floors)
                tips = None if t is u else _forked_windows(Spot(it.code, floors, (x, y), h, float(it.width), False),
                                                           [tuple(map(float, q)) for q in sheets67._near_segs(f, x, y, 80 * h) if q[0] != q[2] or q[1] != q[3]])
                places.append(tips)
                sheets[floors] += len(tips or ())
                for fl in floors:
                    got[fl] += len(tips or ())
        if places and all(places) and raw == Counter(per) and sum(got.values()) == it.qty and not is_multistorey(it, per, sheets67.MULTI_RULES):
            out[it.code] = (got, sheets, f"지시선 갈래 끝의 창을 셈: 부호 {len(places)}자리 × 갈래 {'·'.join(str(len(p)) for p in places)} → 창 {sum(got.values())}개, 일람표와 같음")
    return out
