"""v70 칸 옆선 확인: 일람표 그림 칸의 왼쪽·오른쪽 선이 칸 높이를 실제로 지나는지 본다.
부호 줄에는 칸 테두리 말고도 짧은 세로선(층별 개수표의 칸막이, 사양 행 이름과 내용 사이의 선)이 있다. 그 선을 그림 칸의 옆선으로 잡으면
그림이 잘리거나 옆 칸 그림의 치수를 읽는다. 옆선은 칸 높이의 절반 이상을 덮어야 하고, 아니면 같은 줄의 다른 부호를 넘지 않는 범위에서
칸 높이를 다 지나는 바깥 선으로 넓힌다. 바깥 선이 없거나 위·아래 행 선이 넓힌 폭을 지나지 않거나 넓힌 칸에 가로·세로 치수가 없으면 앞 칸 그대로 둔다."""
import re
from bisect import bisect_left, bisect_right

from .cells import Lines


def covers(lines, x, top, bottom):
    return lines.v_coverage(x - 2 * lines.tol, x + 2 * lines.tol, top, bottom)


def spans(lines, y, left, right):
    """가로선 y 가 left~right 를 다 지나는가"""
    return bool(lines.h_full(left, right, y - 3 * lines.tol, y + 3 * lines.tol, cover=0.9))


def run_end(lines, y, x0, x1, near=0):
    """가로선 y(± near) 에서 x0~x1 을 지나는 이어진 줄의 오른쪽 끝(없으면 None)"""
    t, levels = 3 * lines.tol, []                   # 높이가 다른 선은 잇지 않는다. y 에 가까운 높이부터
    near_ = sorted((a > x0 + t or b < x0 - t, abs(q - y), q) for q, a, b in lines.h if abs(q - y) <= max(near, t))
    for _, _, q in near_:                           # x0 를 지나는 선의 높이부터(먼 곳의 다른 선이 높이를 먼저 차지하지 않게)
        if all(abs(q - p) > t for p in levels):
            levels.append(q)
    for p in levels:
        e = None
        for a, b in sorted((a, b) for q, a, b in lines.h if abs(q - p) <= t):
            if e is None or a > e + t:
                if e is not None and e >= x1:
                    return e
                e = b if a <= x0 + t else None
            else:
                e = max(e, b)
        if e is not None and e >= x1:
            return e
    return None


def next_table(lines, y, cy, e, right, least, near=0):
    """부호 줄의 행 선 y(± near) 가 e 에서 끝난 뒤 right 안에서 다시 시작하는 다른 표가 있는가.
    표의 행 선은 왼쪽 끝에 그 선에서 시작해 부호 줄(cy)을 지나는 옆선이 있다(그림의 창틀 선·층 바닥 표시선은 세로선이 그 선을 넘어 그림 쪽으로 간다)"""
    t = 3 * lines.tol

    def edge(a, r):
        side = [(p, q) for x, p, q in lines.v if abs(x - a) <= t]
        on = any(p - t <= cy <= q + t and (abs(p - r) <= t if cy > y else abs(q - r) <= t) for p, q in side)
        past = any(p < r - 2 * t <= q + t if cy > y else p - t <= r + 2 * t < q for p, q in side)
        return on and not past
    return any(abs(q - y) <= max(near, t) and e - t <= a < right and min(b, right) - a > least and edge(a, q) for q, a, b in lines.h)


def crosses(lines, y, cy, tag_x, e, right, dims):
    """e~right 의 그림이 이 부호의 사양 표 옆을 지나 그 표의 먼 쪽 끝보다 더 가는가(그러면 다른 줄 부호의 그림이다)"""
    t = 3 * lines.tol
    xs = [x for x, p, q in lines.v if x <= tag_x + t and p - t <= cy <= q + t]
    if not xs:
        return False
    x, end, down = max(xs), cy, cy > y
    for p, q in sorted(((p, q) for v, p, q in lines.v if abs(v - x) <= t), reverse=not down):      # 여러 토막으로 그린 옆선은 이어서 본다
        if down and p <= end + t:
            end = max(end, q)
        elif not down and q >= end - t:
            end = min(end, p)
    return any(d["o"] == "v" and e < d["tx"] < right and d["span"][0] < min(y, end) - t and d["span"][1] > max(y, end) + t for d in dims)


def frame_edge(lines, c, dims, right):
    """옆선이 창틀의 세로선인가: 그 자리에서 가로 치수가 칸 밖으로 시작하고(칸 옆선에는 그런 치수가 없다) 선이 칸 높이를 다 지나지 않는다"""
    left, top, r, bottom = c
    x, m = (r if right else left), 3 * lines.tol
    if covers(lines, x, top, bottom) >= 0.95:
        return False
    return any(d["o"] == "h" and top <= d["ty"] <= bottom and (abs(d["span"][0] - x) <= m and d["span"][1] > x + m if right else
                                                                 abs(d["span"][1] - x) <= m and d["span"][0] < x - m) for d in dims)


DETAIL = re.compile(r".*(?:상세도?|DETAIL|단면도?|SECTION|평면도|배치도)\s*(?:\([^()]*\))?\s*", re.I | re.S)          # 그림 제목('…상세도 참조' 는 아님)


def _drawn(lines, c, m):
    """칸 안에 따로 그린 그림(옆선·행 선이 아닌 세로선 둘과 가로선 둘 이상)이 있는가"""
    l, t, r, b = c
    v = {round(x / m) for x, p, q in lines.v if l + m < x < r - m and t < (p + q) / 2 < b and .1 * (b - t) < q - p < .95 * (b - t)}
    h = {round(y / m) for y, p, q in lines.h if t + m < y < b - m and l < (p + q) / 2 < r and .1 * (r - l) < q - p and p > l + m and q < r - m}
    return len(v) >= 2 and len(h) >= 2


def _other_figure(old, new, dims, texts, m, edge_l=False, edge_r=False, lines=None):
    """칸 old 를 new 로 넓혀 새로 든 자리(왼쪽·오른쪽)에 이름(…상세도)과 가로·세로 치수를 따로 가진 그림이 있는가. 옛 옆선을 넘는 가로 치수가 있거나
    옛 옆선이 창틀 선이고 거기서 안팎의 가로 치수(없으면 가로 창틀 선)가 이어지면 한 그림. 옛 칸이 비어 있으면(치수도 그림도 없음) 넓힌 자리의 그림이 이 부호의 것이다"""
    own = any(old[0] <= d["tx"] <= old[2] and old[1] <= d["ty"] <= old[3] for d in dims)
    if not own and not (lines and _drawn(lines, old, m)):
        return False
    row = [d for d in dims if d["o"] == "h" and new[1] <= d["ty"] <= new[3]]

    def joined(x):
        if any(d["o"] == "h" and old[0] <= d["tx"] <= old[2] for d in row):
            return any(abs(p["span"][1] - x) <= m and abs(q["span"][0] - x) <= m and abs(p["ty"] - q["ty"]) <= 5 * m for p in row for q in row)
        return any(new[1] + m < y < new[3] - m and p < x - m and q > x + m and (p > new[0] + m or q < new[2] - m) for y, p, q in (lines.h if lines else ()))
    for a, b, x, edge in ((old[2], new[2], old[2], edge_r), (new[0], old[0], old[0], edge_l)):
        if b - a <= m or edge and joined(x):
            continue
        ins = [d for d in dims if a < d["tx"] < b and new[1] <= d["ty"] <= new[3]]
        if {d["o"] for d in ins} == {"h", "v"} and not any(d["o"] == "h" and new[1] <= d["ty"] <= new[3] and d["span"][0] < x - m and d["span"][1] > x + m for d in dims) \
                and any(a < t.cx < b and new[1] - 20 * m <= t.cy <= new[3] + 20 * m and DETAIL.fullmatch(t.text) for t in texts):
            return True
    return False


def fix(lines, c, tag_box, others, text_h, x_min, x_max, dims=(), full=0.9, least=0.5, tag_boxes=(), y_min=-1e18, y_max=1e18, texts=()):
    """(고친 칸 또는 None, 바뀌었는가). others = 같은 줄 다른 부호의 가운데 x 목록, tag_boxes = 다른 부호 상자 모두"""
    left, top, right, bottom = c
    if bottom - top < 8 * text_h:
        return c, False
    ok_l, ok_r = covers(lines, left, top, bottom) >= least, covers(lines, right, top, bottom) >= least
    edge_l, edge_r = frame_edge(lines, c, dims, False), frame_edge(lines, c, dims, True)
    ok_l, ok_r = ok_l and not edge_l, ok_r and not edge_r
    if ok_l and ok_r:
        return c, False
    cand = sorted({round(x, 3) for x, a, b in lines.v if x_min - lines.tol <= x <= x_max + lines.tol and b - a > 2 * text_h})
    # 창틀 선을 칸 옆선으로 잡았는데 그림 줄에 칸막이가 하나도 없는 표(세로선은 글 줄에만): 칸을 버리고 부호 사이 간격으로 정하게 한다
    lost = (c, False)
    if (edge_l or edge_r) and not any(x_min + 3 * lines.tol < x < x_max - 3 * lines.tol and covers(lines, x, top, bottom) >= full for x in cand):
        lost = (None, True)
    cy = (tag_box[1] + tag_box[3]) / 2

    def wall(x):
        """칸 높이를 다 지나거나, 부호 줄에서 이어져 그림 쪽 절반을 다 덮고 가로 치수가 넘지 않는 벽(칸 위 끝에 선이 없어 벽이 조금 늦게 시작하는 표)"""
        got = covers(lines, x, top, bottom)
        if .6 <= got < .95 and (frame_edge(lines, (left, top, x, bottom), dims, True) or frame_edge(lines, (x, top, right, bottom), dims, False)):
            return False                    # 높이를 거의 다 지나도 가로 치수가 여기서 갈리면 창틀·기준선(꺾이는 모서리)이지 칸막이가 아니다
        if full <= got < .97 and any(d["o"] == "h" and top <= d["ty"] <= bottom and d["span"][0] + 3 * lines.tol < x < d["span"][1] - 3 * lines.tol for d in dims):
            return False                    # 칸 높이를 조금 못 채우고 가로 치수 안쪽에 있는 선: 칸을 거의 채운 큰 창의 세로 창틀
        if got >= full or got < .6 or not lines.has_v(x, cy):
            return got >= full
        half = (top + bottom) / 2
        near = covers(lines, x, half, bottom) if cy >= bottom - lines.tol else covers(lines, x, top, half)
        return near >= .95 and not any(d["o"] == "h" and top <= d["ty"] <= bottom and d["span"][0] + 3 * lines.tol < x < d["span"][1] - 3 * lines.tol for d in dims)

    if not ok_r:
        stop = min([x for x in others if x > tag_box[2]], default=float("inf"))
        nr = next((x for x in cand if right + 2 * lines.tol < x < stop and wall(x)), None)
        if nr is None:
            return lost
        right = nr
    if not ok_l:
        stop = max([x for x in others if x < tag_box[0]], default=-float("inf"))
        nl = next((x for x in reversed(cand) if stop < x < left - 2 * lines.tol and wall(x)), None)
        if nl is None:
            return lost
        left = nl
    # 층 바닥선이 그림을 지나는 칸(여러 층에 걸친 창): 먼 쪽 끝을 세로 치수가 넘어가면 그 선은 칸 끝이 아니다. 치수가 넘지 않는 다음 행 선까지 넓힌다
    up = cy >= bottom - lines.tol
    for _ in range(4):
        y = top if up else bottom
        over = [d for d in dims if d["o"] == "v" and left <= d["tx"] <= right and d["span"][0] < y - 3 * lines.tol and d["span"][1] > y + 3 * lines.tol]
        if not over or not (cy > bottom - lines.tol or cy < top + lines.tol):
            break
        ys = lines.h_full(left, right, y_min, y - 3 * lines.tol) if up else lines.h_full(left, right, y + 3 * lines.tol, y_max)
        far = (max(ys) if up else min(ys)) if ys else None
        if far is None or any(q[0] < right and q[2] > left and min(far, y) < (q[1] + q[3]) / 2 < max(far, y) for q in tag_boxes):
            break
        top, bottom = (far, bottom) if up else (top, far)
    for y in (top, bottom):                 # 위·아래 행 선도 넓힌 폭을 지나야 한다(태그 상자 끝을 쓴 칸은 그 선이 없다)
        if not spans(lines, y, left, right) and not (tag_box[1] - lines.tol <= y <= tag_box[3] + lines.tol):
            return lost
    if not ok_r:
        # 부호 줄의 행 선이 넓힌 끝보다 먼저 끝나면(칸막이 없이 사양 표만 부호마다 따로 그린 양식) 거기까지가 이 부호의 칸
        # 오른쪽 옆에 다른 사양 표가 또 있거나 오른쪽 그림이 이 줄을 지나 다음 줄까지 갈 때만 자른다. 아니면 나머지 그림도 이 부호의 것이다(사양 표가 그림보다 좁은 양식)
        y = bottom if cy >= bottom - lines.tol else top
        e = run_end(lines, y, tag_box[0], tag_box[2], 1.5 * text_h)
        if e is not None and e - tag_box[2] > 10 * text_h and e < right - 3 * lines.tol and \
                (next_table(lines, y, cy, e, right, 10 * text_h, 1.5 * text_h) or crosses(lines, y, cy, tag_box[0], e, right, dims)):
            if any(d["o"] == "h" and top <= d["ty"] <= bottom and d["span"][0] + 3 * lines.tol < e < d["span"][1] - 3 * lines.tol for d in dims):
                return lost
            up = cy >= bottom - lines.tol
            rows = [q[3] if up else q[1] for q in tag_boxes if q[0] < e and q[2] > left and (q[3] < tag_box[1] if up else q[1] > tag_box[3])]
            a, b = (max(rows + [top]), bottom) if up else (top, min(rows + [bottom]))
            if {d["o"] for d in dims if left <= d["tx"] <= e and a <= d["ty"] <= b} == {"h", "v"}:
                right = e
            # 가로·세로 중 한쪽만 있으면 넓힌 끝을 둔다. 하나도 없으면 사양 표 너머 그림은 남의 것(위에서 옆 표·지나가는 그림 확인됨)
            elif not any(left <= d["tx"] <= e and a <= d["ty"] <= b for d in dims):
                return lost
    inside = {d["o"] for d in dims if left <= d["tx"] <= right and top <= d["ty"] <= bottom}
    if not {"h", "v"} <= inside:            # 넓힌 자리에 그림 치수(가로·세로)가 없으면 그림 칸이 아니라 표의 제목 띠·글 줄이다
        return lost
    if _other_figure(c, (left, top, right, bottom), dims, texts, 3 * lines.tol, edge_l, edge_r, lines):
        return c, False                     # 넓힌 자리의 그림은 자기 이름과 치수가 따로 있는 상세도
    if (edge_l or edge_r) and any(d["o"] == "h" and top <= d["ty"] <= bottom and any(d["span"][0] + 3 * lines.tol < x < d["span"][1] - 3 * lines.tol for x in (left, right)) for d in dims):
        return lost                         # 가로 치수가 새 옆선을 넘어감: 칸막이를 넘겨 그린 그림이라 이 선으로도 못 가른다
    return (float(left), top, float(right), bottom), True


def open_right(lines, c, tag_box, others, direction, text_h, x_min, x_max, y_min, y_max, dims=(), tag_boxes=()):
    """오른쪽 테두리 선이 없는 표의 맨 오른쪽 칸. (고친 칸 또는 앞 칸, 바뀌었는가)
    표의 가로선이 모두 한 x 에서 끝나는데 거기 세로선이 없으면, 칸은 표 바깥(표제란)의 세로선까지 넓어지고 표제란의 짧은 선에 잘린다.
    왼쪽 옆선에서 시작해 부호를 지나는 가로선 셋 이상이 같은 x 에서 끝나고 그보다 더 가는 선이 없을 때만 그 x 를 오른쪽 끝으로 본다."""
    tx0, ty0, tx1, ty1 = tag_box
    tol = lines.tol
    if any(x > tx1 for x in others):                     # 같은 줄 오른쪽에 다른 부호가 있으면 맨 오른쪽 칸이 아니다
        return c, False
    cy = (ty0 + ty1) / 2
    lefts = [x for x in lines.v_at(cy, x_min, tx0 + tol)]
    if not lefts:
        return c, False
    left = c[0] if c else max(lefts)
    if any(left < x < tx0 for x in others):              # 한 칸에 부호가 여럿이면 어느 그림이 내 것인지 모른다
        return c, False
    ends = {}
    for y, a, b in lines.h:
        if a <= left + 3 * tol and tx1 <= b < x_max - 3 * tol and y_min <= y <= y_max:      # 도곽 테두리 선(x_max 까지 가는 선)은 표의 선이 아니다
            ends.setdefault(round(y / (2 * tol)), []).append(b)
    rows = [max(v) for v in ends.values()]
    if len(rows) < 3:
        return c, False
    end = max(rows)
    if sum(1 for b in rows if b >= end - 3 * tol) < 3 or (c and end >= c[2] - 3 * tol) or lines.v_coverage(end - 3 * tol, end + 3 * tol, cy - 1, cy + 1):
        return c, False
    if direction == "above":
        hs = sorted([y for y in lines.h_full(left, end, y_min, ty0 + tol, touch=True) if y <= ty0 + tol] + [ty0], reverse=True)
        cell = next(((left, b, end, a) for a, b in zip(hs, hs[1:]) if a - b >= text_h * 8), None)
    else:
        hs = sorted([y for y in lines.h_full(left, end, ty1 - tol, y_max, touch=True) if y >= ty1 - tol] + [ty1])
        cell = next(((left, a, end, b) for a, b in zip(hs, hs[1:]) if b - a >= text_h * 8), None)
    if cell is None:
        return c, False
    inside = {d["o"] for d in dims if cell[0] <= d["tx"] <= cell[2] and cell[1] <= d["ty"] <= cell[3]}
    if not {"h", "v"} <= inside:
        return c, False
    cut = [d for d in dims if d["o"] == "h" and cell[1] <= d["ty"] <= cell[3]
           and any(d["span"][0] + 3 * tol < x < d["span"][1] - 3 * tol for x in (cell[0], cell[2]))]
    cut += [d for d in dims if d["o"] == "v" and cell[0] <= d["tx"] <= cell[2]
            and any(d["span"][0] + 3 * tol < y < d["span"][1] - 3 * tol for y in (cell[1], cell[3]))]
    if cut:                                 # 가로·세로 치수가 새 칸의 옆선을 넘어가면 그림을 자른 것이다
        return c, False
    if any(cell[0] < b[0] and b[2] < cell[2] and cell[1] < b[1] and b[3] < cell[3] for b in tag_boxes):
        return c, False                     # 새 칸이 다른 부호까지 삼킴: 여러 줄을 한 칸으로 본 것이다(그 부호들이 '칸 속 참조 표시' 로 빠진다)
    return tuple(float(v) for v in cell), True


def beside_label(lines, c, tag_box, others, shapes, x_max, dims=(), tag_boxes=()):
    """부호마다 왼쪽에 행 이름 열(명칭·형태·유리 …)을 따로 둔 표: 부호 아래(위) 좁은 칸에는 '형태' 글자만 있고 그림은 그 오른쪽 칸에 있다.
    (그림까지 넓힌 칸 또는 앞 칸, 바뀌었는가). 오른쪽 끝은 같은 줄 다음 부호 열의 왼쪽 선, 다음 부호가 없으면 그림 치수를 다 담는 첫 선.
    others = 같은 줄 다른 부호의 상자, shapes = '형태' 글자의 가운데"""
    left, top, right, bottom = c
    tol = lines.tol
    if not any(left < x < right and top < y < bottom for x, y in shapes) or any(left <= d["tx"] <= right and top <= d["ty"] <= bottom for d in dims):
        return c, False
    nxt = min([b for b in others if b[0] > right - tol], key=lambda b: b[0], default=None)
    xs = {x for x, a, b in lines.v if right + 3 * tol < x <= x_max + tol and b - a > 4 * tol}          # 같은 x 는 한 번만 잰다
    band = sorted(q for q in lines.v if right <= q[0] <= x_max + 3 * tol and q[2] > top and q[1] < bottom)     # 이 줄에 걸친 선만, x 순
    keys, sub = [q[0] for q in band], Lines((), tol)

    def cover(x):
        sub.v = band[bisect_left(keys, x - 2 * tol):bisect_right(keys, x + 2 * tol)]
        return covers(sub, x, top, bottom)
    full = sorted({round(x, 3) for x in xs if cover(x) >= .9})
    if nxt:
        end = max([x for x in full if x <= nxt[0] + tol], default=None)
    else:                                   # 맨 오른쪽 칸: 남은 그림 치수를 다 담는 첫 선(그 바깥은 표제란)
        def first(hi):
            far = max([d["span"][1] if d["o"] == "h" else d["tx"] for d in dims if right <= d["tx"] <= hi and top <= d["ty"] <= bottom], default=right)
            return next((x for x in full if x >= far - tol), None)
        end = first(x_max)
        if end is None:                     # 표 바깥(행 선이 끝난 뒤)의 치수 때문이면 행 선 끝 안의 치수만 다시 본다
            lim = min([e for e in (run_end(lines, y, 2 * right - left, 2 * right - left) for y in (top, bottom)) if e is not None], default=x_max)
            end = first(lim + 3 * tol)
    if end is None or end - right < (right - left):
        return c, False
    for y in (top, bottom):                 # 행 선이 그보다 먼저 끝나면 거기까지
        e = run_end(lines, y, 2 * right - left, 2 * right - left)
        if e is not None and e < end - 3 * tol:
            end = e
    cell = (left, top, end, bottom)
    inside = [d for d in dims if left <= d["tx"] <= end and top <= d["ty"] <= bottom]
    if {d["o"] for d in inside} != {"h", "v"} or any(d["o"] == "h" and (d["span"][0] < right - 3 * tol or d["span"][1] > end + 3 * tol) for d in inside):
        return c, False
    if any(left < b[0] and b[2] < end and top < b[1] and b[3] < bottom for b in tag_boxes):
        return c, False
    return tuple(float(v) for v in cell), True
