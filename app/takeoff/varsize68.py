"""v68: 같은 부호에 크기가 둘 적힌 창의 수량 자리(rules.json 부호짝.크기둘폭재기).

평면도의 부호 자리마다 창틀(창 레이어 선)의 끝에서 끝까지를 잰다. 문이 열리는 빈자리는 그 끝에 열린 문짝 선이
빈 폭만큼 그려져 있을 때만 이어 잰다. 모든 자리가 첫 줄이 아닌 한 크기와만 60 안으로 같고 다른 크기와는 100 넘게
다를 때만 평면도 수량을 그 줄로 옮긴다. 하나라도 못 재거나 자리마다 다르면 수량은 그대로 두고 확인 글만 단다.
"""
import math
from collections import Counter

from .dupsize import WIN_SEGS, _clusters, atomic, base_of, moved_mark, on, recount

SAME, APART = 60.0, 100.0


def _span(s, ax):
    """선의 (축 방향 작은 끝, 큰 끝, 직각 방향 작은 끝, 큰 끝). ax 0=가로 창, 1=세로 창."""
    a, b, c, d = s[ax], s[ax + 2], s[1 - ax], s[3 - ax]
    return min(a, b), max(a, b), min(c, d), max(c, d)


def _pieces(groups, ax, lost=None):
    """창 선 묶음마다 [시작, 끝, 띠 아래, 띠 위]. 직각·빗선으로 긴 선(문짝)은 길이에 넣지 않는다.
    띠가 두꺼워 버린 묶음의 긴 창틀 방향 선은 lost 에 담는다."""
    out = []
    for g in groups:
        keep = [q for q in (_span(s, ax) for s in g) if q[3] - q[2] <= 5 or max(q[1] - q[0], q[3] - q[2]) <= 300]
        if not keep:
            continue
        lo, hi = min(q[0] for q in keep), max(q[1] for q in keep)
        v0, v1 = min(q[2] for q in keep), max(q[3] for q in keep)
        if v1 - v0 <= 400:
            out.append([lo, hi, v0, v1])
        elif lost is not None:
            lost.extend(q for q in keep if q[3] - q[2] <= 5 and q[1] - q[0] >= 300)
    return out


def _leaves(segs, ax):
    """창틀에 직각인 문짝 길이의 선: (축 좌표, 직각 작은 끝, 직각 큰 끝, 길이)."""
    got = []
    for s in segs:
        a0, a1, v0, v1 = _span(s, ax)
        if a1 - a0 <= 5 and 500 <= v1 - v0 <= 1300:
            got.append(((a0 + a1) / 2, v0, v1, v1 - v0))
    return got


def _at(leaf, end, p):
    """문짝 선이 창틀 띠에서 시작하고 축 좌표가 그 끝 곁인가."""
    return abs(leaf[0] - end) <= 100 and (p[2] - 30 <= leaf[1] <= p[3] + 30 or p[2] - 30 <= leaf[2] <= p[3] + 30)


def _slants(segs, ax):
    """비스듬히 열어 그린 문짝 길이의 선: 두 끝점의 (축 좌표, 직각 좌표)."""
    got = []
    for s in segs:
        a0, a1, v0, v1 = _span(s, ax)
        if a1 - a0 > 5 and v1 - v0 > 50 and 500 <= math.hypot(a1 - a0, v1 - v0) <= 1300:
            got.append(((s[ax], s[1 - ax]), (s[ax + 2], s[3 - ax])))
    return got


def _goes_on(p, leaves, used, slants, lost):
    """창틀 끝 너머로 더 이어질 수 있는가: 못 이은 문짝이 끝에 있거나, 문짝 길이만큼 떨어져 있거나, 같은 선의 창틀을 버렸다."""
    for k, l in enumerate(leaves):
        if k in used:
            continue
        for end, side in ((p[0], -1), (p[1], 1)):
            far = (l[0] - end) * side
            if _at(l, end, p) or 400 <= far <= 1300 and abs(l[3] - far) <= 0.15 * far and _at(l, l[0], p):
                return True
    for s in slants:
        length = math.hypot(s[1][0] - s[0][0], s[1][1] - s[0][1])
        for (a, v), (b, _) in (s, s[::-1]):
            if p[2] - 30 <= v <= p[3] + 30:     # 창틀 띠에 닿은 끝: 창틀 끝 곁이거나, 벽 쪽 경첩(끝에서 문짝 길이만큼, 창 쪽으로 닫히는 문짝)
                if any(abs(a - end) <= 100 or 400 <= far <= 1500 and abs(length - far) <= 0.15 * far
                       and (b - a) * (end - a) >= -0.1 * length * far          # 90도로 연 문짝의 작은 회전 오차까지
                       for end, far in ((p[0], p[0] - a), (p[1], a - p[1]))):
                    return True
    return any(p[2] - 60 <= q[2] <= p[3] + 60 and max(q[0] - p[1], p[0] - q[1]) <= 2400 for q in lost)


def _bridge(pieces, leaves):
    """같은 선 위의 두 조각 사이 빈자리를 열린 문짝(한 짝 = 빈 폭, 두 짝 = 반씩)이 있을 때만 잇는다."""
    pieces = sorted(pieces)
    used, again = set(), True
    while again:
        again = False
        for i, p in enumerate(pieces):
            for j, q in enumerate(pieces):
                gap = q[0] - p[1]
                if i == j or not 400 <= gap <= 2400 or abs((p[2] + p[3]) - (q[2] + q[3])) > 120:
                    continue
                left = [k for k, l in enumerate(leaves) if _at(l, p[1], p)]
                right = [k for k, l in enumerate(leaves) if _at(l, q[0], q)]
                one = [k for k in left + right if abs(leaves[k][3] - gap) <= 0.1 * gap]
                two = [[k for k in side if abs(leaves[k][3] - gap / 2) <= 0.15 * gap / 2] for side in (left, right)]
                if not one and not all(two):
                    continue
                used.update(left + right)
                pieces[i] = [p[0], max(p[1], q[1]), min(p[2], q[2]), max(p[3], q[3])]
                del pieces[j]
                again = True
                break
            if again:
                break
    return pieces, used


def measure(frame, x, y, min_len, reach=2500.0, others=()):
    """(x, y) 자리의 창틀 끝에서 끝까지. 못 재면(창 레이어 선 없음, 가릴 수 없는 두 창, 이어지다 만 문,
    이어 잰 구간에 다른 자리의 부호(others)가 내 부호만큼 가까이 있음) None."""
    segs = [s[:4] for s in frame.segments
            if s[:4] in WIN_SEGS and abs((s[0] + s[2]) / 2 - x) < 12000 and abs((s[1] + s[3]) / 2 - y) < 12000]
    groups = _clusters(segs, 60.0)
    got = []
    for ax, at, off in ((0, x, y), (1, y, x)):
        leaves = _leaves(segs, ax)
        lost = []
        near = [p for p in _pieces(groups, ax, lost) if max(p[2] - off, off - p[3]) <= reach]     # 곁의 선 위 조각만 잇는다
        slants = _slants(segs, ax)
        pieces, used = _bridge(near, leaves)
        for p in pieces:
            d = max(p[2] - off, off - p[3], 0.0)
            if p[1] - p[0] >= min_len and p[0] - 200 <= at <= p[1] + 200 and d <= reach:
                open_ = _goes_on(p, leaves, used, slants, lost)
                if p not in near:       # 빈자리를 이어 만든 구간에 다른 부호가 붙어 있으면 다른 창일 수 있다
                    open_ = open_ or any(p[0] < o[ax] < p[1] and max(p[2] - o[1 - ax], o[1 - ax] - p[3], 0.0) <= d + 200
                                         for o in others)
                got.append((d, None if open_ else p[1] - p[0]))
    if not got:
        return None
    got.sort(key=lambda g: g[0])
    best = got[0]
    if any(d - best[0] < 400 and (L is None or best[1] is None or abs(L - best[1]) > SAME) for d, L in got[1:]):
        return None
    return best[1]


def pick(length, widths):
    """잰 길이가 한 폭과만 60 안이고 나머지와 100 넘게 다르면 그 번호."""
    if length is None:
        return None
    hit = [i for i, w in enumerate(widths) if abs(length - w) <= SAME]
    if len(hit) != 1 or any(abs(length - w) <= APART for i, w in enumerate(widths) if i != hit[0]):
        return None
    return hit[0]


@atomic
def apply(items, plan_counts, rules, log=print):
    """크기가 둘인 부호의 평면도 수량을 잰 폭의 줄로 옮긴다. 반환: 확인사항에 올릴 글."""
    if not on(rules, "크기둘폭재기"):
        return []
    by = {it.code: it for it in items}
    out = []
    for base in sorted({base_of(c) for c in by if c != base_of(c)}):
        its = [by[base]] if base in by else []
        its += [by[c] for c in sorted(by, key=lambda c: (len(c), c)) if c != base and base_of(c) == base]
        total = plan_counts.get(base)
        units = getattr(plan_counts, "size_units", None) or {}
        if len(its) < 2 or its[0].code != base or not total or not sum(total.values()) \
                or any(plan_counts.get(it.code) for it in its[1:]) or base in (getattr(plan_counts, "p3_moved", None) or {}) \
                or any(base in v for v in (getattr(plan_counts, "unit_types", None) or {}).values()) \
                or base in (units.get("codes") or ()) or not all(it.width for it in its):
            continue
        widths = [it.width for it in its]
        seen, floors = [], set()
        for f, fl, tg in plan_counts.plan_frames:
            for t in tg:
                if t[0] == base:
                    others = [(o[3].cx, o[3].cy) for o in tg if o is not t]
                    L = measure(f, t[3].cx, t[3].cy, 0.5 * min(widths), others=others)
                    seen.append((L, pick(L, widths)))
                    floors.update(fl)
        picks = {k for _, k in seen}
        says = ", ".join(f"{k} {n}곳" for k, n in sorted(Counter("못 잼" if L is None else f"{L:,.0f}" for L, _ in seen).items()))
        sizes = " / ".join(f"{it.code} 폭 {it.width}" for it in its)
        if picks == {0} and all(fl in floors for fl, n in total.items() if n):
            its[0].notes.append(f"크기가 둘인 부호: 평면도 창틀 폭({says})이 이 줄과 같음")
            continue
        k = picks.pop() if len(picks) == 1 else None
        if k is None or not all(fl in floors for fl, n in total.items() if n) \
                or any(it.qty or getattr(it, "label_qty", None) for it in its):
            why = "일람표에 개수가 적혀 있음" if k is not None else "한 크기로 정하지 못함"
            say = f"{base}: 크기가 둘({sizes}) — 평면도 창틀 폭 {says or '자리 없음'}, {why} → 수량은 {base} 줄에 둠, 도면에서 어느 크기인지 확인"
            its[0].notes.append(say)
            out.append(say)
            continue
        _move(its, k, plan_counts, says)
        out.append(f"{base}: 크기가 둘({sizes}) — 평면도 창틀 폭 {says} → 수량 {sum(total.values())}개를 {its[k].code} 줄에 셈, 확인. 일람표 그림이 다른 크기 것이면 "
                   f"{its[k].code} 의 문짝 수·강화도어·철물·유리 칸이 빠졌을 수 있음 → 도면에서 볼 것")
    return out


def _move(its, k, plan_counts, says):
    base, to = its[0].code, its[k]
    code = to.code
    plan_counts[code] = plan_counts.pop(base)
    for d in (plan_counts.positions, plan_counts.code_mult, getattr(plan_counts, "floor_rule", {})):
        if base in d:
            d[code] = d.pop(base)
    for _, _, tg in plan_counts.plan_frames:
        tg[:] = [((code,) + tuple(t[1:])) if t[0] == base else t for t in tg]
    recount(plan_counts, {base, code})      # 묶음선 그림으로 센 다른 부호의 장별 수는 그대로
    plan_counts.dup_codes = set(getattr(plan_counts, "dup_codes", ())) - {base}
    for c in (base, code):
        moved_mark(plan_counts, c, "평면도 창틀 폭으로 같은 부호의 크기를 가린 수량(두 번째 집계는 옮기기 전 부호 기준)")
    to.dup_unresolved = None
    to.notes.append(f"평면도의 {base} 자리에서 잰 창틀 폭({says})이 이 크기 → 수량을 이 줄에 셈, 확인")
    for it in its:
        if it is not to:
            it.dup_unresolved = f"수량 없음: 평면도의 {base} 자리 창틀 폭({says})은 {code} 크기 → {code} 줄에 셈, 확인"
