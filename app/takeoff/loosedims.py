"""v70: 긴 창을 줄이거나 나눠 그린 일람표 그림의 치수.
(1) add: 줄여 그린 그림(생략선)은 전체 치수를 CAD 치수가 아닌 숫자 글과 선으로 적는 일이 많다. 그 글을 치수로 읽는다.
(2) key_plan: 칸 안에 작게 그린 KEY PLAN(위치 안내 평면)의 치수는 창 치수가 아니므로 뺀다.
(3) split_rows: 긴 창을 생략선에서 끊어 두 줄로 그리고 같은 전체 치수를 두 줄에 똑같이 적은 것은 한 창이다(폭 = 그 치수 한 번 + 양쪽 끝에 이어진 치수).
축척은 같은 장의 CAD 치수에서 얻는다. 좌표는 원본, 아래로 +."""
import re
from bisect import bisect_left, bisect_right

from .framesize import WALL

NUM = re.compile(r"^\d{1,3}(?:,\d{3})+$|^\d{2,6}$")
KEY = re.compile(r"KEY-?PLAN|키플랜|키맵|KEY-?MAP", re.I)
WRITTEN = re.compile(r"글로 적힌|규격 글|글의 크기|적힌 규격")


def scale_of(dims):
    """CAD 치수의 값 ÷ 그린 길이(여기서 글로 읽어 더한 치수는 뺀다). 셋 이상이고 60% 가 1% 안에서 같을 때만"""
    r = sorted(d["val"] / (d["span"][1] - d["span"][0]) for d in dims or () if d["span"][1] - d["span"][0] > 1e-6 and d["val"] >= 100 and not d.get("loose"))
    if len(r) < 3:
        return None
    m = r[len(r) // 2]
    return m if sum(abs(q - m) <= .01 * m for q in r) >= .6 * len(r) else None


def _join(row, gap):
    out = []
    for a, b in sorted(row):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


class Lines:
    """가로선·세로선과 생략선(끊김 표시) 자리"""
    def __init__(self, sheet, sc):
        self.h, self.v, self.sc = [], [], sc
        short, g = {}, 12 / sc                                # 짧은 선(세로선 아님)의 양 끝 → 다른 끝
        key = lambda x, y: (round(x / g), round(y / g))
        for a, b, c, d in sheet.segments:
            if abs(b - d) <= 1e-3 * abs(a - c) and a != c:
                self.h.append(((b + d) / 2, min(a, c), max(a, c)))
            elif abs(a - c) <= 1e-3 * abs(b - d) and b != d:
                self.v.append(((a + c) / 2, min(b, d), max(b, d)))
                continue
            if abs(a - c) * sc <= 500 and abs(b - d) * sc <= 400:
                slant = abs(b - d) * sc > 5
                short.setdefault(key(a, b), []).append((c, d, slant))
                short.setdefault(key(c, d), []).append((a, b, slant))
        self.h.sort()
        self.v.sort()
        tops = {}
        for x, p, q in self.v:
            if (q - p) * sc >= 500:
                tops.setdefault(round(x / g), []).append((x, p))
        at = lambda x, y: [w for i in (-1, 0, 1) for j in (-1, 0, 1) for w in short.get((round(x / g) + i, round(y / g) + j), ())]
        self.cut = set()
        for x, p, q in self.v:                                 # 위 세로선의 아래 끝 → 꺾인 선 → 아래 세로선의 위 끝
            if (q - p) * sc < 500 or not at(x, q):
                continue
            goal = [y for i in range(-13, 14) for x2, y in tops.get(round(x / g) + i, ()) if 20 <= (y - q) * sc <= 400 and abs(x2 - x) * sc <= 150]
            todo, seen = [(x, q, False, 0)], {key(x, q)}
            while goal and todo:
                a, b, sl, n = todo.pop()
                if sl and n and abs(a - x) * sc <= 150 and any(abs(b - y) <= 1.5 * g for y in goal):
                    self.cut.add((x, (q + b) / 2))
                    break
                if n < 6:
                    for c, d, z in at(a, b):
                        if key(c, d) not in seen and abs(c - x) * sc <= 450 and -200 <= (d - q) * sc <= 600:
                            seen.add(key(c, d))
                            todo.append((c, d, sl or z, n + 1))

    def breaks(self, x0, x1, y0, y1):
        """그 네모 안의 생략선 x 목록"""
        return [x for x, y in self.cut if x0 <= x <= x1 and y0 < y < y1]

    def floor(self, a, b, y0, y1):
        """치수선 y0 의 그림(가로 a~b)이 끝나는 자리: 가장 가까운 생략선 아래에서 그림보다 넓게 지나는 첫 가로선(칸 괘선), 없으면 y1. 아래 칸 그림의 생략선을 집지 않게"""
        cut = min((y for x, y in self.cut if a - 700 / self.sc <= x <= b + 700 / self.sc and y0 < y < y1), default=None)
        if cut is None:
            return y1
        i = bisect_left(self.h, (cut + 200 / self.sc,))
        return next((y for y, p, q in self.h[i:bisect_right(self.h, (y1,))] if p < a - 300 / self.sc and q > b + 300 / self.sc), y1)


def _texts(sheet, L, H, least):
    """숫자 글마다 (글, 값, 글 높이, 치수선 y, 치수선 왼, 오른, 보조선 x 목록, 표처럼 계속 뻗는 세로선 x 집합)"""
    for t in sheet.texts:
        w = re.sub(r"\s", "", t.text)
        if not NUM.match(w) or round(getattr(t, "angle", 0) or 0) % 180:
            continue
        val, h = float(w.replace(",", "")), t.y1 - t.y0
        if val < least or h <= 0 or any(abs(d["tx"] - t.cx) <= 2 * h and abs(d["ty"] - t.cy) <= 1.5 * h and abs(d["val"] - val) <= 1 for d in H):
            continue
        row = L.h[bisect_left(L.h, (t.cy - 1.6 * h,)):bisect_right(L.h, (t.cy + 1.6 * h, float("inf")))]
        for y in sorted({q[0] for q in row}, key=lambda q: abs(q - t.cy)):
            line = next((s for s in _join([(a, b) for q, a, b in row if abs(q - y) <= .02 * h], .05 * h) if s[0] <= t.cx <= s[1]), None)
            if not line:
                continue
            cross = [(x, p, q) for x, p, q in L.v[bisect_left(L.v, (line[0] - .1 * h,)):bisect_right(L.v, (line[1] + .1 * h, float("inf")))] if p <= y + .3 * h and q >= y - .3 * h]
            up = 1 if t.cy < y else -1                        # 숫자가 놓인 쪽(바깥쪽)
            ends = sorted({x for x, p, q in cross if (y - p if up > 0 else q - y) <= 1.5 * h})      # 보조선은 숫자 쪽으로 조금만 지나친다
            yield t, val, h, y, line[0], line[1], ends, {x for x, p, q in cross} - set(ends)


def _fills(x, z, parts, tol):
    """[x, z] 를 빈틈없이 채우는 치수 줄의 합들. parts: [(a, b, 값)] — 끝이 이어지는 것만 따라감"""
    sums, todo, n = set(), [(x, 0.0, 0)], 0
    while todo and n < 4000:
        n += 1
        at, s, k = todo.pop()
        if abs(at - z) <= tol and k >= 2:
            sums.add(round(s))
            continue
        todo += [(b, s + v, k + 1) for a, b, v in parts if abs(a - at) <= tol and b > at + tol and b <= z + tol]
    return sums


def _wall_named(sheet, c, sc):
    """그 구간 그림에 '기둥'·'벽' 이라고 적혀 있는가"""
    return any(c["span"][0] < t.cx < c["span"][1] and c["py"] < t.cy < c["py"] + 8000 / sc and WALL.fullmatch(t.text) for t in sheet.texts)


def _row_sum(c, h, known, tol):
    """가까이 나란한 한 줄의 치수를 이은 합이 그 숫자인가(멀리 있는 다른 창의 치수나 여러 줄을 섞은 합은 아니다)"""
    x, z = c["span"]
    near = [d for d in known if abs(d["ty"] - c["ty"]) <= 15 * h and x - tol <= d["span"][0] and d["span"][1] <= z + tol and d["val"] < c["val"]]
    return any(round(c["val"]) in _fills(x, z, [(d["span"][0], d["span"][1], d["val"]) for d in near if abs(d["ty"] - y) <= 1.6 * h], tol)
               for y in {round(d["ty"], 3) for d in near if abs(d["span"][0] - x) <= tol})


def _long(d, sc):
    """적힌 값이 잰 거리보다 큰(줄여 그린) 치수인가"""
    return d["val"] > 1.02 * (d["span"][1] - d["span"][0]) * sc


def _joins_long(c, h, known, tol, sc):
    """같은 줄에서 끝이 이어진 치수들 가운데(자기까지) 줄여 그린 치수가 있는가. 모두 제 길이면 그 숫자는 창 옆 기둥 폭일 수 있어 받지 않는다"""
    row, todo, seen = [d for d in known if abs(d["ty"] - c["ty"]) <= 1.6 * h], [c], []
    while todo:
        q = todo.pop()
        for d in row:
            if not any(d is s for s in seen) and (abs(d["span"][0] - q["span"][1]) <= tol or abs(d["span"][1] - q["span"][0]) <= tol):
                seen.append(d)
                todo.append(d)
    return bool(seen) and any(_long(d, sc) for d in [c] + seen)


def candidates(sheet, L, H, skip=()):
    """[(치수로 볼 숫자 글, 글 높이, 글 id)]: 숫자가 보조선 둘의 한가운데 있고, 보조선 사이 거리와 같거나 그보다 큰 것(줄여 그림).
    표 안의 숫자는 옆 세로선이 줄을 지나 계속 뻗으므로 받지 않는다."""
    sc, cand = L.sc, []
    for t, val, h, y, a0, b0, ends, long_ in _texts(sheet, L, H, 100):
        if id(t) in skip:
            continue
        lo, hi = [x for x in ends if x < t.cx], [x for x in ends if x > t.cx]
        pair = next(((a, b) for a in reversed(lo) for b in hi if abs((a + b) / 2 - t.cx) <= max(.08 * (b - a), .3 * h)), None)
        if pair and not any(pair[0] - .1 * h <= x <= pair[1] + .1 * h for x in long_):
            cand.append((dict(o="h", val=val, span=pair, tx=t.cx, ty=t.cy, px=(pair[0] + pair[1]) / 2, py=y, disp=val, loose=True), h, id(t)))
    ln = lambda c: (c["span"][1] - c["span"][0]) * sc
    return [(c, h, k) for c, h, k in cand if abs(ln(c) - c["val"]) <= max(.003 * c["val"], 2) or c["val"] > 1.02 * ln(c)]


def add(sheet, L, H, rest):
    """더할 가로 치수 목록 [{o, val, span, tx, ty, px, py, disp, loose}]. candidates 가운데 다음 하나일 때만:
    아래 줄 치수의 합이 그 숫자다 / 같은 줄에서 줄여 그린 치수와 끝이 이어진다 / 그 구간 그림에 생략선이 있다. (칸에 CAD 치수가 하나도 없으면 더하지 않는다: 숫자 글만 읽는 앞 방식이 맡는다.)
    '기둥'·'벽' 이라고 적힌 구간이 줄의 맨 끝이면 창 옆의 기둥이므로 더하지 않는다."""
    sc, out = L.sc, []
    wall = {id(c) for c, _, _ in rest if _wall_named(sheet, c, sc)}
    while rest:
        known, new = H + out, []
        for c, h, k in rest:
            if any(k == q[1] for q in new):
                continue                                       # 숫자 글 하나는 가장 가까운 치수선 하나의 것
            x, z = c["span"]
            tol = max(3 / sc, .05 * h)
            if id(c) in wall and not all(any(abs(d["span"][1 - i] - e) <= tol and abs(d["ty"] - c["ty"]) <= 1.6 * h for d in known + [q[0] for q in rest]) for i, e in enumerate((x, z))):
                continue
            if _joins_long(c, h, known, tol, sc) \
                    or _row_sum(c, h, known, tol) or L.breaks(x, z, c["py"], c["py"] + 12000 / sc):
                new.append((c, k))
        if not new:
            break
        out += [c for c, _ in new]
        rest = [q for q in rest if not any(q[2] == k for _, k in new)]
    return [c for c in out if not any(abs(c["val"] - d["val"]) <= 1 and all(abs(p - q) <= 3 / sc for p, q in zip(c["span"], d["span"])) for d in H)]


def key_plan(sheet, sc, texts=(), L=None):
    """KEY PLAN 그림의 치수(이 장의 축척보다 1.3배 넘게 줄여 그림) 목록. 글에서 가까운 것(가로·세로 6m, 큰 안내 그림은 그 크기의 1.6배·9m 안)만, 글과 치수 사이에 칸 옆선이 있으면 옆 칸의 그림이다.
    같은 줄에서 제 축척 치수와 이어지는 것은 줄여 그린 창의 치수이므로 남긴다. texts: 치수로 볼 숫자 글(candidates)도 같이 가른다."""
    keys = [t for t in sheet.texts if KEY.search(re.sub(r"\s", "", t.text))]
    if not keys:
        return []
    ratio = lambda d: d["val"] / max(1e-9, d["span"][1] - d["span"][0]) / sc
    odd = [d for d in list(sheet.dims) + list(texts) if d["val"] >= 100 and ratio(d) > 1.3]
    good = [d for d in sheet.dims if d["val"] >= 100 and .98 <= ratio(d) <= 1.02]
    at = lambda d: d["ty"] if d["o"] == "h" else d["tx"]
    out, far, tol = [], 9000 / sc, 20 / sc
    walls = [(s[0], min(s[1], s[3]), max(s[1], s[3])) for s in sheet.segments if abs(s[0] - s[2]) * sc <= 1 and abs(s[1] - s[3]) * sc >= 1000]
    walls = [w for w in walls if not any(d["o"] == "h" and d["span"][0] - tol <= w[0] <= d["span"][1] + tol and w[1] - 3000 / sc <= d["ty"] <= w[2] + 3000 / sc for d in odd)]      # 칸 옆선은 가로 치수의 안쪽·끝을 지나지 않는다(안내 그림 자신의 테두리·벽선)

    def seen(k, d):
        """글 k 와 치수 d 가 가깝고(9m) 사이에 칸 옆선이 없는가"""
        lo, hi = sorted((k.cy, d["ty"]))
        x0, x1 = sorted((k.cx, d["tx"]))
        return abs(k.cx - d["tx"]) <= far and hi - lo <= far and not any(x0 < x < x1 and p < lo and q > hi for x, p, q in walls)

    def by(d):
        """그 치수가 딸린 KEY PLAN 글(이어지는 것 가운데 가장 가까운 것)"""
        return min((k for k in keys if seen(k, d)), key=lambda k: abs(k.cx - d["tx"]) + abs(k.cy - d["ty"]), default=None)

    def whole(d):
        """창의 전체 치수인가: 구간 안 그림에 생략선이 있거나, 양 끝이 가까운 제 축척 치수들의 끝과 맞는다"""
        if d["o"] != "h":
            return False
        a, b = d["span"]
        near = [q for q in good if q["o"] == "h" and abs(q["ty"] - d["ty"]) <= 3000 / sc]
        return bool(L and L.breaks(a, b, d["ty"], d["ty"] + 9000 / sc)) or any(abs(q["span"][0] - a) <= tol for q in near) and any(abs(q["span"][1] - b) <= tol for q in near)
    own = [(d, k) for d, k in ((d, by(d)) for d in odd) if k is not None and not whole(d)]
    fixed = {id(d) for d in odd} - {id(d) for d, _ in own}      # 안내 그림의 것이 아님이 분명한 치수: 창의 전체 치수, 글에서 멀거나 칸 옆선 너머
    for d, k in own:
        same = [q for q, k2 in own if k2 is k and .97 <= ratio(q) / ratio(d) <= 1.03]  # 안내 그림은 치수들이 한 축척으로 그려진다
        size = max(q["span"][1] - q["span"][0] for q in same)
        near, wide = abs(k.cx - d["tx"]) + abs(k.cy - d["ty"]), max(abs(k.cx - d["tx"]), abs(k.cy - d["ty"]))
        joined = any(q["o"] == d["o"] and abs(at(q) - at(d)) <= 200 / sc and (abs(q["span"][0] - d["span"][1]) <= 3 / sc or abs(q["span"][1] - d["span"][0]) <= 3 / sc) for q in good)
        if joined:
            fixed.add(id(d))
        if len(same) >= 2 and near <= 3 * size and wide <= max(6000 / sc, 1.6 * size) and not joined:
            out.append(d)

    def linked(p, q):
        """같은 줄에서 끝이 이어지거나, 가까이 나란한 줄에서 한쪽 끝이 맞는 같은 축척의 치수"""
        ends = [abs(p["span"][i] - q["span"][j]) <= tol for i, j in ((0, 1), (1, 0), (0, 0), (1, 1))]
        return p["o"] == q["o"] and .97 <= ratio(p) / ratio(q) <= 1.03 and (abs(at(p) - at(q)) <= 200 / sc and any(ends[:2]) or abs(at(p) - at(q)) <= 3000 / sc and any(ends[2:]))
    ids, left = {id(d) for d in out}, list(odd) if out else []
    while left:                                               # 이어진 치수 줄은 함께 간다: 창의 치수가 하나라도 이어져 있으면(작은 축척으로 그린 창) 모두 남기고, 아니면 모두 뺀다
        row, todo = [], [left.pop()]
        while todo:
            p = todo.pop()
            row.append(p)
            todo += [q for q in left if linked(p, q)]
            left = [q for q in left if not any(q is t for t in todo)]
        if any(id(d) in ids for d in row):
            ids = ids - {id(d) for d in row} if any(id(d) in fixed for d in row) else ids | {id(d) for d in row}
    return [d for d in odd if id(d) in ids]


def _outward(H, sc, total, sides):
    """닫힌 끝 바깥으로 같은 줄에 이어진 (제 축척) 치수를 더한 합과 더한 치수들"""
    more = []
    for e, x, way in sides:
        end = lambda d: d["span"][1] if way < 0 else d["span"][0]
        for _ in range(20):
            row = [d for d in H if abs(d["ty"] - e[4]) <= 2.2 * e[3] and abs(end(d) - x) <= max(5 / sc, .1 * e[3])]
            d = max(row, key=lambda d: d["val"], default=None)
            if d is None or not .98 <= d["val"] / max(1e-9, d["span"][1] - d["span"][0]) / sc <= 1.02:
                break
            total += d["val"]
            more.append(d["val"])
            x = d["span"][0] if way < 0 else d["span"][1]
    return total, more


def pairs(sheet, L, H):
    """두 줄로 나눠 그린 창 [(전체 폭, 적힌 치수, 이어진 치수들, [윗줄 (왼, 오른, y), 아랫줄], 숫자 글 id 둘)], 한쪽 끝만 생략선인 숫자 글 {id: (값, 왼, 오른, y)}"""
    sc, ends_, open_ = L.sc, [], {}
    rows = [(id(t), val, h, y, a, b, ends, t.cx, t.cy) for t, val, h, y, a, b, ends, _ in _texts(sheet, L, H, 3000)]
    rows += [(id(d), d["val"], 180 / sc, d["ty"], d["span"][0], d["span"][1], list(d["span"]), d["tx"], d["ty"]) for d in H if d["val"] >= 3000 and d["val"] > 1.05 * (d["span"][1] - d["span"][0]) * sc]
    for key, val, h, y, a, b, ends, cx, cy in rows:
        if b - a < 1000 / sc or (b - a) * sc >= val * 1.02 or abs((a + b) / 2 - cx) > .3 * (b - a):
            continue
        low = L.floor(a, b, y, y + 9000 / sc)
        side = []                                             # 왼쪽 끝 / 오른쪽 끝에 생략선이 있고, 그 끝에 따로 선 보조선이 없음(생략선이 창 안쪽에 있는 것은 한 줄에 줄여 그린 창)
        for e in (a, b):
            cut = L.breaks(e - 700 / sc, e + 700 / sc, y, low)
            side.append(bool(cut) and not any(abs(x - e) <= 2.5 * h and min(abs(x - c) for c in cut) > 150 / sc for x in ends))
        if side[0] != side[1]:
            open_.setdefault(key, (val, a, b, y))
        next_ = [[d["span"][1 - k] for d in H if d["val"] >= 100 and id(d) != key and abs(d["ty"] - cy) <= 1.2 * h] for k in (0, 1)]      # 닫힌 끝에 보조선 대신 이웃 치수의 끝이 붙은 것
        shut = [next((x for q in (ends, next_[k]) for x in sorted(q, key=lambda q: abs(q - e)) if abs(x - e) <= 2.5 * h), None) for k, e in enumerate((a, b))]
        new = ("왼", key, val, h, y, shut[0], b) if side == [False, True] and shut[0] is not None else ("오른", key, val, h, y, a, shut[1]) if side == [True, False] and shut[1] is not None else None
        if new and not any(q[1] == key for q in ends_):       # 숫자 글 하나는 가장 가까운 치수선 하나의 것(겹쳐 그은 선·표 테두리는 다시 세지 않는다)
            ends_.append(new)
    out = []
    for p in ends_:                                            # 한쪽 끝까지만 그리고 나머지는 생략한 창(같은 숫자가 장에 하나뿐): 적힌 전체 치수
        if len({q[0] for q in rows if abs(q[1] - p[2]) <= 1 and (q[0] == p[1] or abs(q[8] - p[4]) > 3 * p[3])}) == 1 and len(open_) and sum(abs(v[0] - p[2]) <= 1 for v in open_.values()) == 1:
            total, more = _outward(H, sc, p[2], [(p, p[5], -1) if p[0] == "왼" else (p, p[6], 1)])
            out.append((total, p[2], more, [(p[5], p[6], p[4])], (p[1],)))
    for p in ends_:
        if p[0] != "왼":
            continue
        mate = [q for q in ends_ if q[0] == "오른" and abs(q[2] - p[2]) <= 1]
        if len(mate) != 1 or sum(q[0] == "왼" and abs(q[2] - p[2]) <= 1 for q in ends_) != 1:
            continue
        q = mate[0]
        la, lb = (p[6] - p[5]) * sc, (q[6] - q[5]) * sc
        if not max(la, lb) < p[2] <= 1.02 * (la + lb):
            continue
        total, more = _outward(H, sc, p[2], [(p, p[5], -1), (q, q[6], 1)])
        out.append((total, p[2], more, [(p[5], p[6], p[4]), (q[5], q[6], q[4])], (p[1], q[1])))
    return out, open_


def prepare(sheet, loose=True, key=True, rows=True):
    """읽기 전에 한 번: sheet.dims 를 고치고 sheet.split_rows 를 남긴다"""
    if getattr(sheet, "_loose70", False):
        return
    sheet._loose70 = True
    dims = getattr(sheet, "dims", None) or []
    sc = scale_of(dims)
    if not sc:
        return
    sheet._loose_sc = sc
    L = Lines(sheet, sc)
    cand = candidates(sheet, L, [d for d in dims if d["o"] == "h"])
    first = {}
    for c, _, k in cand:                                       # 숫자 글 하나는 치수 하나(가장 가까운 치수선의 것)로만 센다
        first.setdefault(k, c)
    gone = key_plan(sheet, sc, list(first.values()), L) if key else []
    out = {id(g) for g in gone}
    lost = {k for k, c in first.items() if id(c) in out}
    keep = [d for d in dims if id(d) not in out]
    H = [d for d in keep if d["o"] == "h"]
    two, open_ = pairs(sheet, L, H)
    more = add(sheet, L, H, [q for q in cand if q[2] not in lost and q[2] not in open_]) if loose else []           # 한쪽이 생략선에서 끊긴 치수는 두 줄에 똑같이 적히므로 치수로 더하지 않는다
    two = two if rows else []
    used = {i for p in two for i in p[4]}
    sheet.open_totals = [v for k, v in open_.items() if k not in used] if rows else []
    sheet.split_rows, sheet.key_plan_dims = two, gone
    if len(keep) < len(dims) or more:
        sheet.dims = keep + more


def _owner(items, rows, mm):
    """그 줄들이 걸친 칸의 부호 하나. 칸이 생략선에서 잘려 안 걸치면, 그림이 부호 줄 위(아래)인 표에서 그 줄 바로 아래(위) 부호 하나"""
    hit = [it for it in items if getattr(it, "region", None) and any(it.region[1] <= y <= it.region[3] and min(b, it.region[2]) - max(a, it.region[0]) >= 1000 / mm for a, b, y in rows)]
    if len(hit) == 1:
        return hit[0]
    lay = {getattr(it, "layout", None) for it in items if getattr(it, "tag_box", None)}
    if hit or len(lay) != 1 or lay - {"above", "below"}:
        return None
    ys, x0, x1 = [y for _, _, y in rows], min(q[0] for q in rows), max(q[1] for q in rows)
    tags = sorted((it.tag_box[1], k) for k, it in enumerate(items) if getattr(it, "tag_box", None))
    if any(min(ys) < y < max(ys) for y, _ in tags):
        return None
    side = [q for q in tags if q[0] > max(ys)] if lay == {"above"} else [q for q in tags if q[0] < min(ys)][::-1]
    near = [k for y, k in side if abs(y - side[0][0]) <= 1500 / mm]
    if len(near) != 1 or min(abs(side[0][0] - y) for y in ys) > 12000 / mm:
        return None
    it = items[near[0]]
    r = getattr(it, "region", None) or it.tag_box
    return it if min(r[0], it.tag_box[0]) < x1 + 3000 / mm and max(r[2], it.tag_box[2]) > x0 - 3000 / mm else None      # 옆으로 3m 넘게 떨어진 다른 표의 그림은 아니다


def _height(sheet, L, rows):
    """두 줄 그림의 높이: 치수선 아래 첫 세로 치수 묶음의 가장 큰 값(한 줄에만 적었으면 그것, 두 줄에 다 있으면 서로 같아야 함). 그 위·아래 끝에 그림을 가로지르는 선이 있을 때만"""
    got = []
    level = lambda e: L.h[bisect_left(L.h, (e - 5 / L.sc,)):bisect_right(L.h, (e + 5 / L.sc, float("inf")))]
    for a, b, y in rows:
        best = [d for d in sheet.dims if d["o"] == "v" and d["val"] >= 300 and y < d["span"][0] < y + 5000 / L.sc and a - 6000 / L.sc <= d["tx"] <= b + 6000 / L.sc
                and all(sum(min(q, b) - max(p, a) for p, q in _join([(p, q) for v, p, q in level(e) if p < b and q > a], 5 / L.sc)) >= .6 * (b - a) for e in d["span"])]
        if best:
            got.append(round(max(d["val"] for d in best)))
    return got[0] if got and len(set(got)) == 1 else None


def apply_rows(sheet, items):
    """두 줄로 나눠 그린 창의 폭을 쓴다. 짝을 못 정한 끊긴 전체 치수가 읽은 폭보다 크면 그 폭은 한 조각이므로 비우고 적는다."""
    mm, done, L = getattr(sheet, "_loose_sc", None) or scale_of(sheet.dims) or 1.0, set(), None
    left = list(getattr(sheet, "open_totals", None) or [])
    own = [(_owner(items, q[3], mm), q) for q in getattr(sheet, "split_rows", None) or []]
    for it, (total, val, more, rows, _) in own:
        if it is None or id(it) in done or any(WRITTEN.search(n) for n in it.notes):
            continue
        if len(rows) == 1 and sum(o is it for o, _ in own) + sum(_owner(items, [v[1:]], mm) is it for v in left) > 1:
            left.append((val, *rows[0]))                       # 한 칸에 서로 다른 끊긴 전체 치수가 둘 이상: 어느 것이 창 전체인지 모름
            continue
        done.add(id(it))
        w = int(round(total))
        if not it.height:
            L = L or Lines(sheet, mm)
            hh = _height(sheet, L, rows)
            if hh:
                it.height = hh
                it.notes.append(f"높이 {hh:,} 는 두 줄 그림의 세로 치수")
        if it.width == w:
            continue
        plus = "".join(f" + {int(round(v)):,}" for v in more)
        _set(it, w, ("긴 창을 생략선에서 끊어 두 줄로 그림: 두 줄에 똑같이 적힌" if len(rows) == 2 else "긴 창의 한쪽 끝만 그리고 나머지는 생략함: 적힌") + f" 전체 치수 {int(round(val)):,}{plus}{f' = {w:,}' if more else ''} 를 폭으로 씀(한 줄만 읽으면 {f'{it.width:,}' if it.width else '못 읽음'}), 확인")
    for val, a, b, y in left:
        for it in items:
            r = getattr(it, "region", None)
            if r and id(it) not in done and it.width and it.width < .98 * val and r[1] <= y <= r[3] and min(b, r[2]) - max(a, r[0]) >= .8 * (b - a) and not any(WRITTEN.search(n) for n in it.notes):
                done.add(id(it))
                _set(it, None, f"생략선에서 끊긴 전체 치수 {int(round(val)):,} 이 있는데 나머지 그림과 잇지 못함: 읽은 폭 {it.width:,} 은 한 조각의 값이라 비움, 도면 확인 필요")


def shortened(sheet, items):
    """줄여 그린 치수(적힌 값이 잰 거리보다 큼)가 든 맨 바깥 치수 줄에 창틀 없는 빈 구간이 있으면, 총폭은 두고 창틀 조각의 합으로 면적을 낸다(산출기준 3절)."""
    sc = getattr(sheet, "_loose_sc", None) or scale_of(sheet.dims)
    if not sc:
        return
    long_ = lambda d: d["val"] > 1.05 * (d["span"][1] - d["span"][0]) * sc
    for it in items:
        r = getattr(it, "region", None)
        if not r or not it.height or getattr(it, "b68_pieces", None) or any(WRITTEN.search(n) for n in it.notes):
            continue
        own = [d for d in sheet.dims if r[0] <= d["tx"] <= r[2] and r[1] <= d["ty"] <= r[3] and d["val"] >= 1]
        hs, tall = [d for d in own if d["o"] == "h"], {(round(d["span"][0], 1), round(d["span"][1], 1)) for d in own if d["o"] == "v" and abs(d["val"] - it.height) <= 1 and not long_(d)}
        if len(tall) != 1 or not any(long_(d) for d in hs):
            continue
        top, bot = tall.pop()
        best = None
        for d0 in hs:                                          # 한 줄에 끝이 이어진 치수
            ch, x = [d0], d0["span"][1]
            while True:
                nx = [d for d in hs if abs(d["ty"] - d0["ty"]) <= 150 / sc and abs(d["span"][0] - x) <= 5 / sc and d["span"][1] > x + 5 / sc]
                if not nx or len(ch) > 60:
                    break
                ch.append(max(nx, key=lambda d: d["span"][1]))
                x = ch[-1]["span"][1]
            far = lambda c: c[-1]["span"][1] - c[0]["span"][0]
            if best is None or far(ch) > far(best) + 10 / sc or far(ch) > far(best) - 10 / sc and len(best) < 3 <= len(ch):      # 같은 범위면 총폭 하나보다 나눠 적은 줄
                best = ch
        if len(best) < 3 or not any(long_(d) for d in best) or best[0]["span"][0] > min(d["span"][0] for d in hs) + 10 / sc or best[-1]["span"][1] < max(d["span"][1] for d in hs) - 10 / sc:
            continue
        m = 5 / sc
        segs = [s for s in sheet.segments if min(s[1], s[3]) < bot - m and max(s[1], s[3]) > top + m]
        texts = [t for t in sheet.texts if top < t.cy < bot]
        def empty(d):
            a, b = d["span"][0] + m, d["span"][1] - m
            say = [t.text.strip() for t in texts if a < t.cx < b]
            if say:                                            # '기둥'·'벽' 이라고만 적은 구간은 선이 있어도 창이 아니다
                return b > a and all(WALL.fullmatch(s) for s in say)
            if b > a and all(sum(min(q, b) - max(p, a) for p, q in _join([(min(x, u), max(x, u)) for x, y, u, v in sheet.segments if abs(y - e) <= m and abs(v - e) <= m and min(x, u) < b and max(x, u) > a], 0)) >= .95 * (b - a) for e in (top, bot)):
                return False                                   # 위·아래 창틀 선이 그 구간을 다 덮음: 한 줄로 그린 창틀의 빈 유리 칸
            return b > a and not any(min(x, u) < b and max(x, u) > a for x, y, u, v in segs)
        gap = [d["val"] >= 200 and not long_(d) and empty(d) for d in best]
        if not any(gap) or gap[0] or gap[-1]:
            continue
        parts, run = [], 0
        for d, g in zip(best, gap):
            if g:
                parts.append(run) if run else None
                run = 0
            else:
                run += int(round(d["val"]))
        parts.append(run)
        w = sum(int(round(d["val"])) for d in best)
        if it.width and it.width > w + 10 or any(d["span"][0] <= best[0]["span"][0] + m and d["span"][1] >= best[-1]["span"][1] - m and abs(d["val"] - w) > 10 for d in hs):
            continue                                           # 적힌 총폭과 나눈 치수의 합이 다름
        out = "·".join(f"{int(round(d['val'])):,}" for d, g in zip(best, gap) if g)
        src = f"줄여 그린 긴 창: 총폭 {w:,} 가운데 창틀 없는 빈 구간 {out} 제외"
        _set(it, w, src + ", 확인")
        it.p2_gap = None
        it.notes[:] = [n for n in it.notes if not n.startswith("이어진 가로 치수")]
        it.b68_pieces = dict(w=w, h=it.height, pieces=[(v, it.height) for v in parts], src=src)


def _set(it, w, note):
    it.width = w
    for k in ("stepped", "vbands", "b68_pieces", "pieces"):
        if getattr(it, k, None):
            setattr(it, k, None)
    it.notes[:] = [n for n in it.notes if not n.startswith(("이어진 가로 치수 합", "크기 확인: 창틀 네 모서리", "치수 자동인식 실패", "계단 모양 커튼월", "펼쳐 그린 그림", "펼친 그림", "폭 "))] + [note]
    it.frame_check = None
