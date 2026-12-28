"""v67 "e" (2026-12-25): 한 장 맞춤 — 창호평면도 한 장의 문 그림·문 번호·창호 부호 원을 한꺼번에 맞춰, 한 가지로만 맞을 때 '같은 문' 으로 확정한다.

door_numbers 의 앞 방법(v65)은 번호마다 따로 '이 번호의 문은 어느 것인가' 를 정한다. 그래서 가까운 문이 둘이거나 번호가 문 폭 밖으로 비켜 적힌 줄은 못 가렸다.
여기서는 **앞 방법이 못 가린 줄에만**, 층·부호 묶음 단위로 다시 본다. 판정을 내리는 조건(모두 맞아야 한다. 하나라도 모자라면 앞 판정 그대로):
 1. 묶음 닫힘: 그 층에서 부호를 참조하는 문일람표 문 수 = 평면도의 그 부호 글 수 = 평면도 집계 = 평면도의 그 번호 글 수(door_numbers.bundle).
 2. 후보: 번호 테두리에서 문 그림까지의 틈이 문일람표 폭 × 배수(기본 1, 1 보다 넓히지 못한다) 안이고 폭이 그 문일 수 있는 문. 다른 부호의 원이 겹친 문은 뺀다.
    부호 원은 원 안에 여는 호·문짝 선이 든 문, 없으면 같은 범위 안의 문. 문짝 선을 못 찾은 호도 후보로 넣어 확정을 막는다.
 3. '번호마다 서로 다른 문', '원마다 서로 다른 문' 인 배정을 모두 늘어놓아, 번호 쪽 문 모임과 원 쪽 문 모임이 각각 한 가지뿐이고 서로 같으며, 번호 하나하나·원 하나하나의 문도 한 가지뿐일 때.
    (그 층의 다른 문 번호가 어느 문을 차지한다는 가정은 쓰지 않는다. 참조 글·크기·수만 맞는다고 빼지도 않는다.)
 4. 문틀을 못 잰 문의 폭: 같은 도면 묶음에서 '문짝 호 반지름 → 문일람표 폭' 표를 번호로 배운다(참조 줄의 번호는 빼고, 번호 3개 이상, 모두 같은 폭). 그 표로 폭이 다른 문을 후보에서 지운다.
    그렇게 지운 문이 맞춘 문보다 번호에 더 가까우면 보류한다.
 5. 못 읽은 문이 있을 수 있는 자리: 번호의 닿는 범위 안에 어느 문에도 들지 않은 여는 호(문 크기)나 문틀 도형(문틀 레이어의 닫힌 작은 도형)이 있으면 보류한다.
 6. 맞춘 문을 묶음 밖의 다른 문 번호·번호꼴 글·다른 부호 글이 가리킬 수 있으면 보류한다. 앞 방법으로 이미 확정된 줄의 문과 다르게 맞춰지면 보류한다.
 7. 줄마다: 번호의 닿는 범위 안에 맞춘 문 말고 다른 문 그림(폭·부호를 가리지 않는다)이나 문짝 선을 못 찾은 호가 있으면 그 줄은 올리지 않는다('범위안다른문보류').
    이것을 끄면 '번호에서 맞춘 문보다 가깝거나 같은 거리에 다른 문 그림이 있을 때' 만 올리지 않는다('더가까운문보류'). 묶음의 다른 줄은 그대로 올린다.
    가상 도면(번호를 다른 문 옆으로 옮긴 것)에서 7 이 없으면 틀린 확정이 남고, '더 가까운 문' 만 보면 15건(원래 문이 더 가까운 자리), '범위 안 다른 문' 까지 보면 0건이었다.
 8. 검수(2026-12-26)에서 가상 그림으로 틀린 확정이 재현되어 더한 것: 겹쳐 적힌 번호·원도 폭이 맞아야 후보다. 묶음(부호)마다 따로 푼다(다른 묶음이 문을 차지한다는 가정 없음).
    부호 원이 맞춘 문에 겹치지 않고 떠 있으면 원 둘레에도 5·7 을 본다. 번호(원)와 맞춘 문 사이를 벽이 막으면 그 줄은 올리지 않는다.
    묶음 밖 번호가 맞춘 문에 겹쳐 적혀 있거나, 어느 문에도 겹치지 않은 다른 부호 원이 맞춘 문을 제 범위 안에 두면 보류한다. 배정을 늘어놓을 때 들르는 가지 수에도 한도를 둔다.
근거 현장: R현장두 판(한 건물)뿐이다. 그래서 확정한 줄의 근거에 '같은 현장 두 판에서만 확인한 방법' 을 적는다. rules.json "문번호대조"."한장맞춤" 으로 끈다(끄면 v66 과 같다)."""
import math
from collections import defaultdict

LIMIT = 20000          # 늘어놓는 배정 수의 한도(넘으면 보류)
NODES = 200000         # 배정을 늘어놓으며 들르는 가지 수의 한도(맞는 배정이 하나도 없는 그림에서 끝없이 도는 것을 막는다. 넘으면 보류)
REACH_MAX = 1.0        # 닿는 범위 배수의 한도. 넓히면 후보가 늘어 못 가리는 쪽으로만 가지만, 이 값은 한 건물의 두 판에서 고른 것이라 넓히는 쪽은 막아 둔다
RADIUS_MIN = 3         # 반지름 → 폭 표: 번호가 이만큼은 있어야 한다
LEARN_GAP = 500        # 표를 배울 때 번호와 문의 틈
LEAF_RATIO = 0.9       # 문짝(호 반지름)은 문 폭보다 클 수 없다: 폭 ≥ 0.9 × 반지름인 번호만 표에 넣는다
FRAME_SIDE = 400       # 문틀 도형 한 변의 한도
NOTE = "같은 현장 두 판에서만 확인한 방법"
GRADE = "한 장 맞춤"


class P:
    """맞춤에 드는 번호나 부호 원 하나."""

    def __init__(self, name, ol, w=None, code=None, row=None, kind="", src=None):
        self.name, self.ol, self.w, self.code, self.row, self.kind, self.src = name, ol, w, code, row, kind, src
        self.fixed = None          # 앞 방법(번호마다 따로 보기)으로 이미 확정된 문. 있으면 그 문으로만 놓는다


def options(opts):
    """rules.json '문번호대조' → (한 장 맞춤을 쓰는가, 닿는 범위 배수, 반지름 폭 표를 쓰는가, 더 가까운 문이 있으면 보류하는가, 범위 안에 다른 문이 있으면 보류하는가). 잘못된 값이면 쓰지 않는다."""
    g = opts.get("한장맞춤") if isinstance(opts, dict) else None
    if not isinstance(g, dict) or g.get("사용") is not True:
        return False, REACH_MAX, False, True, True
    k = g.get("닿는범위배수", REACH_MAX)
    if isinstance(k, bool) or not isinstance(k, (int, float)) or not 0 < k:
        return False, REACH_MAX, False, True, True
    return True, min(float(k), REACH_MAX), g.get("반지름폭표") is True, g.get("더가까운문보류") is not False, g.get("범위안다른문보류") is not False


def radius(d):
    return tuple(sorted(round(math.dist(l[0], l[1])) for l in d.leaves))


def learn(rd, D):
    """같은 도면 묶음의 '문짝 호 반지름 → 문일람표 폭' 표 → ({반지름: 폭}, {반지름: 번호 수}). 참조 줄의 번호는 배우는 데 쓰지 않는다."""
    refs = {k for x in rd.rows if x["참조"] or x["참조글"] for k in x["번호들"]}
    seen = defaultdict(lambda: defaultdict(int))
    for p in rd.plans:
        if p.bad or p.zoom or not p.walls:
            continue
        for m in p.numbers:
            w = rd.width(p, m.name)
            if not w or m.name in refs or m.outline is None:
                continue
            ds = sorted(((-d.deep(m.outline, wide=True), d.id, d) for d in p.doors if -d.deep(m.outline, wide=True) <= LEARN_GAP), key=lambda z: z[:2])
            if len(ds) == 1 or ds and ds[0][0] <= 0 and (len(ds) < 2 or ds[1][0] > 0):       # 번호 둘레에 문이 하나뿐이거나, 한 문에만 겹쳐 적힌 번호
                d = ds[0][2]
                if radius(d) and w >= LEAF_RATIO * sum(radius(d)) and d.may_be(w):
                    seen[radius(d)][w] += 1
    return ({k: next(iter(v)) for k, v in seen.items() if len(v) == 1 and sum(v.values()) >= RADIUS_MIN},
            {k: sum(v.values()) for k, v in seen.items()})


def model(rd, p, D):
    """평면도 한 장 → (묶음 {부호: [줄]}, 번호들, 부호 원들(모든 부호), 묶음에 못 넣은 부호 {부호: 까닭}).
    묶음에 드는 부호: 이 층에서 그 부호를 가리키는 문일람표 줄이 모두 앞 방법의 조건 1(참조·크기)까지 통과해 번호마다 판정을 받았고, 큰 틀이 아니고, 묶음이 닫힌 것."""
    fls = {rd.split_floor(x)[1] for x in p.floors}
    big = {x["부호"] for v in rd.fig.values() for x in v}
    by = defaultdict(list)
    for r in rd.rows:
        if not r["빗금"] and (set(r["층"]) & fls or not r["층"]):
            for c in dict.fromkeys(r["참조"] + r["다른부호"]):
                by[c].append(r)
    rows, out = {}, {}
    for c, rs in by.items():
        why = ""
        if c in big or c not in rd.items:
            why = "큰 틀이거나 창호일람표에 없는 부호"
        for r in rs if not why else ():
            n = len(r.get("조건") or ())
            if not (r["수량줄"] and r["참조"] == [c] and r["w"] and r["h"] and len(r["층"]) == 1 and not r["다른부호"] and not r["못읽음"] and len(r["번호들"]) == 1):
                why = f"{r['번호']} 줄이 단순한 한 층 줄이 아님"
            elif rd.plan_of(r["층"][0], r["동"]) != [p]:
                why = f"{r['번호']} 줄의 층 도면이 이 장 하나가 아님"
            elif r.get("판정") not in (D.CONFIRM, D.MAYBE) or n != r["개소"] or any(c0[1][0] != "됨" for c0 in r["조건"]):
                why = f"{r['번호']} 줄이 앞 방법의 참조·크기 조건까지 가지 못함"
            elif any(a["줄"] is r and a["큰틀"] for a in rd.claims):
                why = f"{r['번호']} 줄은 큰 틀 안의 문"
            elif not rd.bundle(c, r["층"][0], r["동"], p)["닫힘"]:
                why = "묶음이 닫히지 않음(" + ", ".join(rd.bundle(c, r["층"][0], r["동"], p)["까닭"]) + ")"
            if why:
                break
        tags = [t for t in p.codes if t.name == c]
        if not why and not all(t.counted and t.shown and t.outline is not None for t in tags):
            why = f"{c} 글 가운데 집계에 안 들었거나 화면에 안 보이거나 테두리를 못 읽은 것이 있음"
        if why:
            out[c] = why
        else:
            rows[c] = rs
    cnt = defaultdict(int)
    for c, rs in rows.items():
        for r in rs:
            for k in r["번호들"]:
                cnt[k] += 1
    for c in list(rows):                                      # 같은 번호가 두 줄에 있거나 테두리를 못 읽은 번호 글이 있는 묶음은 보지 않는다
        ks = {k for r in rows[c] for k in r["번호들"]}
        if any(cnt[k] > 1 for k in ks):
            out[c] = "같은 문 번호가 문일람표 두 줄에 있음"
        elif any(m.outline is None for m in p.numbers if m.name in ks):
            out[c] = "테두리를 못 읽은 문 번호 글이 있음"
        if c in out:
            del rows[c]
    key = {k: (c, r) for c, rs in rows.items() for r in rs for k in r["번호들"]}
    nums = [P(m.name, m.outline, key[m.name][1]["w"], key[m.name][0], key[m.name][1], "번호", m) for m in p.numbers if m.name in key]
    marks = [P(t.name, t.zone, getattr(rd.items.get(t.name), "width", None), t.name, None, "부호" if t in p.codes else "집계밖부호", t) for t in p.codes + p.others if t.zone is not None]
    for a in rd.claims:                                       # 앞 방법으로 확정된 줄의 번호·부호 글은 그 문에 놓는다(더 엄격한 근거)
        if a["도면"] is p and not a["큰틀"] and a["줄"].get("판정") == D.CONFIRM and a["조건"][5][0] == "됨":
            for x in nums + marks:
                if x.src is a["번호"] or x.src is a["부호"]:
                    x.fixed = a["문"]
    return rows, nums, marks, out


class Solver:
    """한 장의 맞춤. cache: 틈 계산을 다시 하지 않게 하는 사전(같은 문·같은 테두리를 여러 번 풀 때 넘긴다)."""

    def __init__(self, rd, p, D, reach=REACH_MAX, table=None, cache=None, nearest=True, alone=True):
        self.rd, self.p, self.D, self.K, self.table, self.nearest, self.alone = rd, p, D, min(reach, REACH_MAX), table or {}, nearest, alone
        self._g = cache if cache is not None else {}
        self._keep = []

    def gap(self, m, d):
        k = (id(m.ol), id(d))
        if k not in self._g:
            self._keep.append((m.ol, d))
            self._g[k] = -(d.deep(m.ol, wide=True) if isinstance(d, self.D.Door) else self.D._deep_arc(m.ol, d))
        return self._g[k]

    def over(self, m):
        """테두리 안에 여는 호·문짝 선이 실제로 든 문(벽 너머로만 겹친 것 제외)."""
        k = ("over", id(m.ol), id(self.p.doors))
        if k not in self._g:
            self._keep.append((m.ol, self.p.doors))
            self._g[k] = [d for d in self.p.doors if self.gap(m, d) <= 0 and d.deep(m.ol) > self.D.JOIN and not self.p.over_wall(m.ol, d)]
        return self._g[k]

    def may(self, d, w):
        """폭 w 인 문일 수 있는가. 문틀을 못 잰 문은 반지름 → 폭 표가 있으면 그 폭이어야 한다."""
        if w and not d.frame and radius(d) in self.table:
            return abs(self.table[radius(d)] - w) <= self.D.SIZE_TOL
        return d.may_be(w)

    def did(self, d):
        return d.id if isinstance(d, self.D.Door) else "odd%d" % next(i for i, a in enumerate(self.p.odd) if a is d)

    # -- 못 읽은 문이 있을 수 있는 자리
    def loose_arcs(self):
        """문 크기의 호 가운데 어느 문 그림에도, '문짝 선을 못 찾은 호' 에도 들지 않은 것."""
        D, p = self.D, self.p
        if getattr(p, "_fit_arcs", None) is None:
            b = p.frame.bounds
            p._fit_arcs = [(a[0], a[1], a[2], a[3], a[4], a[5]) for a in p.sh.arcs
                           if D.R_MIN <= a[2] <= D.R_MAX and a[6] >= D.SWEEP[0] and b[0] <= a[0] <= b[2] and b[1] <= a[1] <= b[3]]
        known = [(l[0], math.dist(l[0], l[1])) for d in p.doors for l in d.leaves] + [(a[0], math.dist(a[0], a[1])) for a in p.odd]
        grid = defaultdict(list)
        for c, r in known:
            grid[round(c[0] / 50), round(c[1] / 50)].append((c, r))
        out = []
        for cx, cy, r, a, m, b2 in p._fit_arcs:
            kx, ky = round(cx / 50), round(cy / 50)
            if not any(math.dist(c, (cx, cy)) <= 10 and abs(r0 - r) <= 10 for i in (-1, 0, 1) for j in (-1, 0, 1) for c, r0 in grid.get((kx + i, ky + j), ())):
                out.append(((cx, cy), a, m, b2))
        return out

    def loose_frames(self):
        """문틀 레이어의 닫힌 작은 도형 가운데 어느 문의 문틀 자리에도 들지 않은 것 → [(가운데, 꼭짓점)]."""
        D, p = self.D, self.p
        if getattr(p, "_fit_loops", None) is None:
            b, got = p.frame.bounds, {}
            for g in p.sh.segs:
                if g[4] in p.own and g[5] not in got and g[5] in p.sh.loops:
                    pts = p.sh.loops[g[5]]
                    if len(pts) < 3:
                        continue
                    xs, ys = [t[0] for t in pts], [t[1] for t in pts]
                    if max(xs) - min(xs) <= FRAME_SIDE and max(ys) - min(ys) <= FRAME_SIDE and b[0] <= xs[0] <= b[2] and b[1] <= ys[0] <= b[3]:
                        got[g[5]] = ((sum(xs) / len(xs), sum(ys) / len(ys)), pts)
            p._fit_loops = list(got.values())
        out = []
        boxes = []
        for d in p.doors:
            if not d.leaves:
                continue
            r = max(math.dist(l[0], l[1]) for l in d.leaves)
            pts = [l[0] for l in d.leaves] + [e for l in d.leaves for e in (l[1], l[3])]
            boxes.append((min(t[0] for t in pts) - FRAME_SIDE, min(t[1] for t in pts) - FRAME_SIDE, max(t[0] for t in pts) + FRAME_SIDE, max(t[1] for t in pts) + FRAME_SIDE, d, r))
        for c, pts in p._fit_loops:
            near = False
            for x0, y0, x1, y1, d, r in boxes:
                if x0 <= c[0] <= x1 and y0 <= c[1] <= y1:
                    # 그 문의 경첩이나 호 끝(닫히는 자리의 두 끝) 가까이에 선 도형만 그 문의 문틀이다
                    if any(math.dist(c, e) <= FRAME_SIDE / 2 for l in d.leaves for e in (l[0], l[1], l[3])):
                        near = True
                        break
            out.append((c, pts, near))
        # 문틀은 문 폭만큼 떨어져 마주 선 같은 크기의 두 도형이다: 짝이 있는 것만 남긴다(하나뿐인 도형은 벽 끝·창틀 조각일 수 있다)
        def sides(pts):
            return sorted(math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1]))
        size = [(sides(pts)[0], sides(pts)[-1]) for _, pts, _ in out]
        pair = []
        for i, (c, pts, near) in enumerate(out):
            if near:
                continue
            a, b = max(zip(pts, pts[1:] + pts[:1]), key=lambda e: math.dist(*e))
            L = math.dist(a, b) or 1.0
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            for j, (c2, _, _) in enumerate(out):
                if j != i and abs(size[i][0] - size[j][0]) <= 1.5 and abs(size[i][1] - size[j][1]) <= 1.5 and D.R_MIN <= math.dist(c, c2) <= D.R_MAX + FRAME_SIDE:
                    k, s2 = (c2[0] - c[0]) * u[0] + (c2[1] - c[1]) * u[1], -(c2[0] - c[0]) * u[1] + (c2[1] - c[1]) * u[0]
                    if min(abs(k), abs(s2)) <= size[i][1]:           # 한 줄로 마주 섬
                        pair.append((c, pts))
                        break
        return pair

    def unread(self, m, reach):
        """번호 m 의 닿는 범위 안에 못 읽은 문일 수 있는 것이 있으면 그 글."""
        D = self.D
        for a in self.loose_arcs():
            if -D._deep_arc(m.ol, a) <= reach:
                return f"{m.name} 둘레에 어느 문 그림에도 들지 않은 여는 호가 있음({a[0][0]:.0f},{a[0][1]:.0f})"
        for c, pts in self.loose_frames():
            if min(m.ol.gap(t) for t in pts) <= reach:
                return f"{m.name} 둘레에 어느 문에도 붙지 않은 문틀 도형이 있음({c[0]:.0f},{c[1]:.0f})"
        return ""

    def closer(self, m, d, g=None):
        """번호 m 에서 문 d 보다 가깝거나 같은 거리(g 를 주면 그 거리 안)에 있는 다른 문 그림(폭·부호를 가리지 않는다), 문짝 선을 못 찾은 호 → 그 글(없으면 빈 글)."""
        g = self.gap(m, d) if g is None else g
        for e in self.p.doors:
            if e is not d and self.gap(m, e) <= g:
                return f"문그림#{e.id}({self.gap(m, e):.0f}mm)이"
        for a in list(self.p.odd) + self.loose_arcs():
            if -self.D._deep_arc(m.ol, a) <= g:
                return "문짝 선을 못 찾은 호가"
        return ""

    def rivals(self, nums, d, taken):
        """6. 묶음 밖의 문 번호·번호꼴 글이 맞춘 문 d 를 가리킬 수 있으면 그 글.
        지시선이 d 에 닿으면 바로 보류. 지시선이 없으면: 맞춤과 같은 범위(그 번호의 문 폭 × 배수, 폭을 모르면 문일람표에서 가장 넓은 문) 안에 d 가 있는 번호는,
        그 번호가 갈 수 있는 다른 문(묶음이 차지하지 않은 문)에 저마다 하나씩 놓일 수 있을 때만 d 의 번호가 아니라고 본다(이웃 번호들과 문을 두고 겹치면 보류)."""
        D, p, rd = self.D, self.p, self.rd
        mine = {id(m.src) for m in nums}
        far = self.K * max([x["w"] for x in rd.rows if x["w"]] or [0])
        k = ("others", id(p.doors), tuple(id(m.src) for m in nums), self.K, id(self.table))
        if k not in self._g:
            self._keep.append(p.doors)
            ov, ovn = defaultdict(set), defaultdict(set)
            for t in p.codes + p.others:
                if t.zone is None:
                    continue
                got = self.over(P(t.name, t.zone))
                if len(got) == 1:
                    ov[got[0].id].add(getattr(rd.items.get(t.name), "width", None))
                    ovn[got[0].id].add(t.name)
            cand = {}
            for o in p.numbers + p.strays:
                if id(o) in mine or id(o) in cand:
                    continue
                w = rd.width(p, o.name) if o in p.numbers else None
                x = P(o.name, o.outline or o.zone)
                led = [e for e in p.doors if p.led_to(o, e)]
                near = [] if o.led else [e for e in p.doors if self.gap(x, e) <= (self.K * w if w else far) and (self.may(e, w) or e.deep(x.ol) > D.JOIN)
                                         and not (w and ov[e.id] and all(v and abs(v - w) > D.SIZE_TOL for v in ov[e.id]) and e.deep(x.ol) <= D.JOIN)]       # 크기가 다른 부호의 원이 겹친 문은 이 번호의 문이 아니다(번호가 그 문에 겹쳐 적힌 때는 빼지 않는다)
                on = {e.id for e in p.doors if e.deep(x.ol) > D.JOIN}
                mine_c = {c for r in rd.rows if o.name in r["번호들"] for c in r["참조"] + r["다른부호"]} if o in p.numbers else set()
                no = {e.id for e in near if e.id not in on and e not in led and (ovn[e.id] and not ovn[e.id] & mine_c or p.blocked(x.ol, e))}
                cand[id(o)] = (o, led, {e.id for e in led + near} | on, on, no)
            self._g[k] = cand
        cand = self._g[k]
        for o, led, c, on, no in cand.values():
            if d in led:
                return f"다른 문 번호 {o.name}({o.pos[0]:.0f},{o.pos[1]:.0f})의 지시선이 문그림#{d.id} 에 닿음"
            if d.id in on:
                return f"다른 문 번호 {o.name}({o.pos[0]:.0f},{o.pos[1]:.0f})가 문그림#{d.id} 에 겹쳐 적혀 있음"
        hot = [i for i, (o, led, c, on, no) in cand.items() if d.id in c]
        if not hot:
            return ""
        # 그 번호들과 문을 나눠 쓰는 이웃 번호까지 모아, 묶음이 차지하지 않은 문에 하나씩 놓을 수 있는지 본다
        comp, grew = set(hot), True
        while grew:
            doors = set().union(*(cand[i][2] for i in comp)) - taken
            more = {i for i, (o, led, c, on, no) in cand.items() if i not in comp and c & doors}
            grew = bool(more)
            comp |= more
        match = {}

        def place(i, seen):
            for e in sorted(cand[i][2] - taken - cand[i][4]):
                if e not in seen:
                    seen.add(e)
                    if e not in match or place(match[e], seen):
                        match[e] = i
                        return True
            return False
        for i in sorted(comp, key=lambda i: len(cand[i][2])):
            if not place(i, set()):
                o = cand[hot[0]][0]
                return f"다른 문 번호 {o.name}({o.pos[0]:.0f},{o.pos[1]:.0f})도 문그림#{d.id} 을 가리킬 수 있고, 그 번호(와 이웃 번호)가 갈 다른 문이 모자람"
        return ""

    # -- 맞춤
    def solve(self, rows, nums, marks):
        """→ {부호: dict(됨, 까닭, 짝=[(번호 P, 문, 부호 원 P, 틈)], 후보, 메모)}."""
        D, p, K = self.D, self.p, self.K
        doors = list(p.doors)
        ov = {id(t): self.over(t) for t in marks}
        typed = defaultdict(set)                                 # 문 → 그 문에만 원이 겹친 부호들
        for t in marks:
            if len(ov[id(t)]) == 1:
                typed[ov[id(t)][0].id].add(t.name)

        def c_num(m, may=self.may):
            if m.fixed is not None:
                return [d for d in doors if d is m.fixed]
            out = [d for d in doors if self.gap(m, d) <= K * m.w and may(d, m.w) and not (typed[d.id] and m.code not in typed[d.id])]
            return out + [a for a in p.odd if self.gap(m, a) <= K * m.w]

        def c_mark(t):
            if t.fixed is not None:
                return [d for d in doors if d is t.fixed]
            if ov[id(t)]:
                return (list(ov[id(t)]) + [a for a in p.odd if self.gap(t, a) <= 0]) if all(self.may(d, t.w) for d in ov[id(t)]) else []       # 원이 겹친 문의 폭이 안 맞으면 맞추지 않는다
            w = K * t.w
            return [d for d in doors if self.gap(t, d) <= w and self.may(d, t.w) and not (typed[d.id] - {t.name})] + [a for a in p.odd if self.gap(t, a) <= w]

        def images(players, cand):
            """모든 '저마다 다른 문' 배정 → (묶음마다 문 모임들, 선수마다 문들). 너무 많으면 None."""
            sets, each, cnt, seen = defaultdict(set), defaultdict(set), [0], [0]
            order = sorted(range(len(players)), key=lambda i: len(cand[i]))
            pick = [None] * len(players)

            def go(k, used):
                seen[0] += 1
                if cnt[0] > LIMIT or seen[0] > NODES:
                    return
                if k == len(order):
                    cnt[0] += 1
                    got = defaultdict(list)
                    for i, key in enumerate(pick):
                        got[players[i].code or players[i].name].append(key)
                        each[i].add(key)
                    for g, v in got.items():
                        sets[g].add(frozenset(v))
                    return
                i = order[k]
                for d in cand[i]:
                    key = self.did(d)
                    if key not in used:
                        pick[i] = key
                        go(k + 1, used | {key})
            go(0, frozenset())
            return (None, None) if cnt[0] > LIMIT or seen[0] > NODES else (sets, each)

        codes = list(rows)
        N = [m for m in nums if m.code in rows]
        T = [t for t in marks if t.name in rows and t.kind == "부호"]
        out = {c: dict(됨=False, 까닭="", 짝=[], 후보={}, 메모=[]) for c in codes}
        ok_w = lambda w: isinstance(w, (int, float)) and not isinstance(w, bool) and 0 < w < float("inf")
        if any(not ok_w(m.w) for m in N) or any(not ok_w(t.w) for t in T):
            for c in codes:
                out[c]["까닭"] = "폭이 없는 번호나 부호가 있음"
            return out
        cn, ct = [c_num(m) for m in N], [c_mark(t) for t in T]
        by_id = {self.did(d): d for d in doors}
        for c in codes:
            res = out[c]
            # 이 묶음의 번호·원만으로 푼다(다른 묶음이 어느 문을 차지한다는 가정은 쓰지 않는다)
            iN, iT = [i for i, m in enumerate(N) if m.code == c], [i for i, t in enumerate(T) if t.name == c]
            sN, e1 = images([N[i] for i in iN], [cn[i] for i in iN])
            sT, e2 = images([T[i] for i in iT], [ct[i] for i in iT])
            eN = {iN[k]: v for k, v in (e1 or {}).items()}
            eT = {iT[k]: v for k, v in (e2 or {}).items()}
            res["후보"] = {m.name: [(self.did(d), round(self.gap(m, d))) for d in cn[i]] for i, m in enumerate(N) if m.code == c}
            res["원후보"] = [[(self.did(d), round(self.gap(t, d))) for d in ct[i]] for i, t in enumerate(T) if t.name == c]
            res["혼자"] = {id(x): len(v) == 1 for xs, vs in ((N, cn), (T, ct)) for x, v in zip(xs, vs)}
            n = sum(r["개소"] * r["문수"] for r in rows[c])
            mine_n = [i for i, m in enumerate(N) if m.code == c]
            mine_t = [i for i, t in enumerate(T) if t.name == c]
            if sN is None or sT is None:
                res["까닭"] = "맞춰 볼 배정이 너무 많음"
                continue
            if len(mine_n) != n or len(mine_t) != n:
                res["까닭"] = f"문 {n}개 / 평면도 번호 글 {len(mine_n)}개 / 부호 원 {len(mine_t)}개"
                continue
            a, b = sN.get(c, set()), sT.get(c, set())
            res["번호쪽"], res["부호쪽"] = [sorted(map(str, s)) for s in a], [sorted(map(str, s)) for s in b]
            if len(a) != 1 or len(b) != 1:
                res["까닭"] = ("번호가 차지할 수 있는 문 모임이 " + (f"{len(a)}가지" if a else "없음") + ", 부호 원이 차지할 수 있는 문 모임이 " + (f"{len(b)}가지" if b else "없음")
                             + " → 한 가지로 맞춰지지 않음")
                continue
            sa, sb = next(iter(a)), next(iter(b))
            if sa != sb or len(sa) != n:
                res["까닭"] = "번호가 차지하는 문과 부호 원이 차지하는 문이 다름"
                continue
            if any(str(k).startswith("odd") for k in sa):
                res["까닭"] = "문짝 선을 못 찾은 호가 맞춤에 듦"
                continue
            if any(len(eN[i]) != 1 for i in mine_n) or any(len(eT[i]) != 1 for i in mine_t):
                res["까닭"] = "문 모임은 한 가지이나 어느 번호(부호 원)가 어느 문인지는 한 가지로 정해지지 않음"
                continue
            tag_of = {next(iter(eT[i])): T[i] for i in mine_t}
            pairs = [(N[i], by_id[next(iter(eN[i]))], tag_of[next(iter(eN[i]))]) for i in mine_n]
            why = ""
            for m, d, t in pairs:
                g = self.gap(m, d)
                # 4. 표로 지운 문이 맞춘 문보다 번호에 더 가까움
                for e in doors:
                    if e is not d and not self.may(e, m.w) and e.may_be(m.w) and (self.gap(m, e) <= g or self.gap(t, e) <= self.gap(t, d)):
                        why = f"{m.name}: 문짝 반지름으로 폭이 다르다고 지운 문그림#{e.id} 가 맞춘 문그림#{d.id} 보다 번호에 더 가까움"
                # 5. 못 읽은 문이 있을 수 있는 자리
                why = why or self.unread(m, K * m.w)
                # 5-2. 부호 원이 맞춘 문에 겹치지 않았으면 원 둘레도 본다
                if not why and t.fixed is None:
                    why = self.unread(t, K * t.w)
                if why:
                    break
            if why:
                res["까닭"] = why
                continue
            res["됨"], res["짝"] = True, [(m, d, t, round(self.gap(m, d))) for m, d, t in pairs]
        return out


def _width_text(D, s, d, w):
    """맞춘 문의 폭을 문일람표 폭과 견준 글, 메모(다르면)."""
    f = d.frame
    if f is None:
        k = radius(d)
        if k in s.table:
            return f"문틀을 못 잰 문, 문짝 반지름 {'+'.join(map(str, k))} → 같은 도면 묶음에서 이 반지름의 문 번호는 모두 폭 {s.table[k]}", ""
        return f"문틀을 못 잼({d.width_text()}) → 폭은 견주지 못함", "평면도에서 문 폭을 재지 못함"
    label = {"바깥": "문틀 바깥 끝 사이", "가운데": "틀 가운데 사이", "안": "문틀 안쪽"}
    same = [label[x] for x in label if abs(getattr(f, x) - w) <= D.SIZE_TOL]
    if same:
        return f"평면도 {same[0]} {w} = 문일람표 {w} ({f})", ""
    t = (f.바깥 - f.안) / 2
    diff = min(abs(getattr(f, x) - w) for x in label)
    return (f"평면도 문틀({f})이 문일람표 폭 {w} 과 {diff:.0f}mm 다르나 문틀 두께 {t:.0f} 안",
            f"평면도 문틀 바깥 끝 사이 {f.바깥:.0f} / 문일람표 폭 {w} ({diff:.0f}mm 다름)")


def fit(rd, D, opts):
    """Reading 에 한 장 맞춤을 더한다: 앞 방법이 못 가린 줄만 확정으로 올리고 claims 에 넣는다. → 로그 글들. 묶음 하나의 오류는 그 묶음만 앞 판정으로 둔다."""
    on, reach, use_table, nearest, alone = options(opts)
    said = []
    if not on or not rd.plans:
        return said
    try:
        table, seen = learn(rd, D) if use_table else ({}, {})
    except Exception as ex:
        rd.faults.append(f"_fit: 반지름 폭 표: {type(ex).__name__} {ex}")
        table, seen = {}, {}
    rd.radius_table = table
    for p in rd.plans:
        if p.bad or p.zoom or not p.walls:
            continue
        try:
            rows, nums, marks, out = model(rd, p, D)
            if not any(r.get("판정") == D.MAYBE for rs in rows.values() for r in rs):
                continue
            s = Solver(rd, p, D, reach, table, nearest=nearest, alone=alone)
            res = decide(rd, D, p, s, rows, nums, marks)
        except Exception as ex:
            rd.faults.append(f"_fit: {p.title}: {type(ex).__name__} {ex}")
            continue
        for c, v in res.items():
            todo = [r for r in rows[c] if r.get("판정") == D.MAYBE]
            if not todo:
                continue
            try:
                why = "" if v["됨"] else v["까닭"]
                if why:
                    for r in todo:
                        r["참고"].append(f"한 장 맞춤으로도 확정하지 못함: {why}")
                    said.append(f"{p.title} {c}: 한 장 맞춤 보류 — {why}")
                    continue
                weak = {id(m.row): w for m, _, _, _ in v["짝"] for w in [v["약함"].get(id(m))] if w}
                held = [r for r in todo if id(r) in weak]
                todo = [r for r in todo if id(r) not in weak]
                new = _claims(rd, D, p, s, c, [x for x in v["짝"] if id(x[0].row) not in weak], seen, len(v["짝"]))
            except Exception as ex:
                rd.faults.append(f"_fit: {p.title} {c}: {type(ex).__name__} {ex}")
                continue
            for r in held:
                r["참고"].append(f"한 장 맞춤으로도 확정하지 못함: {weak[id(r)]}")
                said.append(f"{p.title} {c}: 한 장 맞춤 보류 — {weak[id(r)]}")
            if not todo:
                continue
            for a, upd, cond_at in new:                      # 여기까지 오류가 없을 때만 한꺼번에 옮긴다
                r = a["줄"]
                r["조건"][cond_at] = a["조건"]
                r.update(upd)
                rd.claims.append(a)
            said.append(f"{p.title} {c}: 한 장 맞춤으로 {'·'.join(r['번호'] for r in todo)} 확정")
    return said


def decide(rd, D, p, s, rows, nums, marks):
    """맞춤(조건 1~5) + 맞춘 문을 다른 것이 가리키는지(조건 6) → {부호: dict(됨, 까닭, 짝, …)}."""
    res = s.solve(rows, nums, marks)
    for c, v in res.items():
        v["약함"] = {}
        if v["됨"]:
            why = _clash(rd, D, p, s, rows, nums, v["짝"])
            if why:
                v["됨"], v["까닭"] = False, why
            else:
                for m, d, t, g in v["짝"]:                  # 7. 번호 둘레에 다른 문 그림이 있으면 그 줄은 올리지 않는다(묶음의 다른 줄은 그대로)
                    if m.fixed is not None:
                        continue
                    over_t = d in s.over(t)                  # 벽 너머로만 겹친 것은 겹친 것으로 치지 않는다
                    wall = next((x for x in (m, t) if x.fixed is None and (p.over_wall(x.ol, d) or d.deep(x.ol) <= D.JOIN and p.blocked(x.ol, d))), None)
                    if wall is not None:                    # 번호(원)와 맞춘 문 사이를 벽이 막고 있으면 그 문의 것이라 할 수 없다
                        v["약함"][id(m)] = f"{m.name}: {'번호' if wall is m else wall.name + ' 부호 원'}와 맞춘 문그림#{d.id} 사이를 벽이 막고 있음"
                        continue
                    e = s.closer(m, d, s.K * m.w) if s.alone else ""
                    if e:
                        v["약함"][id(m)] = f"{m.name}: 번호의 닿는 범위({s.K * m.w:.0f}mm) 안에 맞춘 문그림#{d.id}({g}mm) 말고도 {e} 있음 → 그 문의 번호일 수 있음"
                        continue
                    e = s.closer(m, d) if s.nearest else ""
                    if e:
                        v["약함"][id(m)] = f"{m.name}: 번호에서 맞춘 문그림#{d.id}({g}mm)보다 가깝거나 같은 거리에 {e} 있음 → 그 문의 번호일 수 있음"
                        continue
                    if t.fixed is None and not over_t:      # 부호 원이 맞춘 문에 겹치지 않고 옆에 떠 있을 때는 원 둘레도 같은 눈으로 본다
                        gt = round(s.gap(t, d))
                        e = s.closer(t, d, s.K * t.w) if s.alone else s.closer(t, d) if s.nearest else ""
                        if e:
                            v["약함"][id(m)] = (f"{m.name}: {t.name} 부호 원의 닿는 범위({s.K * t.w:.0f}mm) 안에 맞춘 문그림#{d.id}({gt}mm) 말고도 {e} 있음 → 그 문의 부호일 수 있음" if s.alone else
                                              f"{m.name}: {t.name} 부호 원에서 맞춘 문그림#{d.id}({gt}mm)보다 가깝거나 같은 거리에 {e} 있음 → 그 문의 부호일 수 있음")
                    elif t.fixed is None:                   # 원이 맞춘 문에 겹쳐 있어도 다른 문 그림·문짝 선을 못 찾은 호에 함께 닿아 있으면 올리지 않는다
                        e = s.closer(t, d, 0)
                        if e:
                            v["약함"][id(m)] = f"{m.name}: {t.name} 부호 원이 맞춘 문그림#{d.id} 말고 {e} 닿아 있음 → 그 문의 부호일 수 있음"
                if v["약함"]:                                # 보류한 줄이 있는 묶음: 다른 줄이 문을 가져간 덕에 정해진 줄은 올리지 않는다(혼자서도 문이 하나뿐인 줄만)
                    for m, d, t, g in v["짝"]:
                        if m.fixed is None and id(m) not in v["약함"] and not (v["혼자"].get(id(m)) and v["혼자"].get(id(t))):
                            v["약함"][id(m)] = f"{m.name}: 같은 묶음에 보류한 줄이 있고, 이 줄의 문은 그 줄이 다른 문을 차지한다고 놓아야 하나로 정해짐"
    return res


def _clash(rd, D, p, s, rows, nums, pairs):
    """6. 맞춘 문을 다른 것이 가리키거나, 앞 방법의 확정과 다르면 그 글."""
    taken = {x.fixed.id for x in nums if x.fixed is not None} | {d.id for _, d, _, _ in pairs}
    for m, d, t, _ in pairs:
        r = m.row
        if m.fixed is not None and (d is not m.fixed or t.fixed is not d):
            return f"앞 방법으로 확정한 {r['번호']} 의 문·부호 글과 다르게 맞춰짐"
        for a in rd.claims:
            if a["도면"] is p and a["줄"] is not r and (a["문"] is d or a["부호"] is t.src or a["번호"] is m.src):
                return f"문 번호 {a['줄']['번호']} 도 같은 문이나 같은 부호 글로 이어져 있음"
        for e in p.doors:                                    # 번호가 다른 문 그림에 겹쳐 적혀 있으면 그 문의 번호일 수 있다
            if e is not d and e.deep(m.ol) > D.JOIN:
                return f"{m.name} 번호가 맞춘 문이 아닌 문그림#{e.id} 에 겹쳐 적혀 있음"
        bad = s.rivals(nums, d, taken)
        if bad:
            return bad
        hit = p.pointing(d, [t.src])
        if hit:
            return f"다른 창호 부호 글({', '.join(sorted({o.name for o in hit}))})도 문그림#{d.id} 을 가리킴"
        far = s.K * max([x["w"] for x in rd.rows if x["w"]] or [0])
        for o in p.codes + p.others:                         # 어느 문에도 겹치지 않고 떠 있는 다른 부호 원이 맞춘 문을 제 문으로 삼을 수 있으면 보류
            if o is t.src or o.name == t.name or o.zone is None:
                continue
            x, w2 = P(o.name, o.zone), getattr(rd.items.get(o.name), "width", None)
            if not s.over(x) and s.gap(x, d) <= (s.K * w2 if w2 else far) and s.may(d, w2):
                return f"다른 창호 부호 글 {o.name}({o.pos[0]:.0f},{o.pos[1]:.0f})이 문그림#{d.id} 옆에 떠 있어 이 문의 부호일 수 있음"
        if m.src.leaders or t.src.leaders:
            ds, bad = p.linked(m.src) if m.src.leaders else ([d], "")
            dt, bad2 = p.linked(t.src) if t.src.leaders else ([d], "")
            if bad or bad2 or ds != [d] or dt != [d]:
                return f"{m.name} 번호나 {t.name} 글의 지시선이 맞춘 문그림#{d.id} 과 다른 데를 가리킴"
        if p.astray(m.src, d) or p.astray(t.src, d):
            return p.astray(m.src, d) or p.astray(t.src, d)
    return ""


def _claims(rd, D, p, s, code, pairs, seen, size=None):
    """확정으로 올릴 줄의 기록을 만든다(아직 옮기지 않는다) → [(claims 에 넣을 것, 줄에 덮을 값, 조건 자리)]."""
    out, by_row = [], defaultdict(list)
    size = size or len(pairs)
    for m, d, t, g in pairs:
        by_row[id(m.row)].append((m, d, t, g))
    for got in by_row.values():
        r = got[0][0].row
        if r.get("판정") != D.MAYBE:
            continue
        marks = [x for x in p.numbers if x.name == r["키"]]
        if len(marks) != len(got) or len(r["조건"]) != len(got):
            raise ValueError(f"{r['번호']}: 번호 글 수와 맞춘 문 수가 다름")
        ev, memo, dist = [], [], []
        for m, d, t, g in got:
            at = next(i for i, x in enumerate(marks) if x is m.src)
            wt, wm = _width_text(D, s, d, r["w"])
            near = (f"번호 테두리 안에 문의 호·문짝 선이 {-g}mm 들어옴" if g <= 0 else f"번호 테두리에서 문 그림까지 {g}mm(닿는 범위 {s.K * r['w']:.0f} = 문일람표 폭 × {s.K:g})")
            deep = d.deep(t.ol)
            ring = (f"{code} 글({t.src.pos[0]:.0f},{t.src.pos[1]:.0f}) 원 안에 문의 여는 호·문짝 선이 {deep:.0f}mm 들어옴" if deep > D.JOIN else
                    f"{code} 글({t.src.pos[0]:.0f},{t.src.pos[1]:.0f}) 원에서 문 그림까지 {s.gap(t, d):.0f}mm")
            cond = {1: list(r["조건"][at][1]),
                    2: ["됨", f"{GRADE}: {ring}, 이 층의 {code} 원 {size}개와 문 {size}개가 한 가지로만 맞음, 집계에 1개"],
                    3: ["됨", f"{GRADE}: {wt}"],
                    4: ["됨", f"{GRADE}: 문그림#{d.id}(자리 {d.center[0]:.0f},{d.center[1]:.0f}), {near}, 이 층의 {code} 참조 번호 {size}개와 문 {size}개가 한 가지로만 맞음"],
                    5: ["됨", f"{GRADE}: 번호 글·문·부호 글이 하나씩 이어지고 묶음 밖의 번호·부호가 이 문을 가리키지 않음"]}
            out.append([dict(줄=r, 결과=r, 조건=cond, 도면=p, 번호=m.src, 문=d, 부호=t.src, 큰틀=False, 맞춤=True), None, at])
            ev.append(f"{p.title}: {cond[4][1]} / {cond[2][1]} / {cond[3][1]}")
            if wm:
                memo.append(f"{r['번호']}: {wm}")
            dist.append(g)
        before = [f"앞 방법(번호마다 따로 보기)으로는: {w}" for w in r["까닭"]]
        upd = dict(판정=D.CONFIRM, 그림조건=True, 까닭=[], 등급=GRADE, 거리=dist, 맞춤=True,
                   근거=[f"{NOTE} — 층·부호 묶음의 문·번호·부호 원을 한꺼번에 맞춤"] + ev + memo, 참고=list(r["참고"]) + before)
        for a in out[-len(got):]:
            a[1] = upd
    return [tuple(a) for a in out]
