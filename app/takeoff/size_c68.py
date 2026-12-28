"""펼친 커튼월의 가로 띠. 틀선으로 경계를 먼저 정하고 같은 줄의 치수로만 검산한다."""
from collections import Counter, defaultdict
from statistics import median

from .size_v67 import pane_marks


def _profile(segments):
    """양 끝이 가로틀에 닿은 세로선을 위에서 아래로 훑는다. 결과는 (위, 아래, 왼쪽, 오른쪽)."""
    rails = defaultdict(list)
    posts = set()
    for x, y, u, v in segments:
        if y == v and x != u:
            rails[y].append((min(x, u), max(x, u)))
        if x == u and y != v:
            posts.add((x, min(y, v), max(y, v)))

    def joined(x, y):
        return any(a <= x <= b for a, b in rails.get(y, ()))

    events = defaultdict(Counter)
    for x, a, b in posts:
        if joined(x, a) and joined(x, b):
            events[a][x] += 1
            events[b][x] -= 1
    levels = sorted(events)
    bands, active = [], Counter()
    for a, b in zip(levels, levels[1:]):
        active += events[a]
        if len(active) < 2:
            return [], rails
        ends = min(active), max(active)
        if bands and bands[-1][2:] == ends:
            a = bands.pop()[0]
        bands.append((a, b, *ends))
    return bands, rails


def _covered(spans, lo, hi):
    for a, b in sorted(spans):
        if a > lo:
            break
        lo = max(lo, b)
    return lo >= hi


def _closed_edges(bands, rails):
    """맨 위·아래와 단이 바뀌는 곳의 드러난 변에 가로틀이 끊김 없이 있어야 한다."""
    top, _, l, r = bands[0]
    if not _covered(rails[top], l, r):
        return False
    for y, _, a, b in bands[1:]:
        if min(r, b) <= max(l, a):
            return False
        if not all(_covered(rails[y], min(x, u), max(x, u)) for x, u in ((l, a), (r, b))):
            return False
        l, r = a, b
    return _covered(rails[bands[-1][1]], l, r)


def _chain(rows, lo, hi, cuts=()):
    """한 치수 줄 안에서만 연속 합을 인정. 중복은 한 번, 겹침·누락·덮어쓴 숫자는 보류."""
    if any(n != round(hi-lo) for row in rows.values() for a, b, n in row if (a, b) == (lo, hi)):
        return None
    for row in rows.values():
        parts = sorted((a, b, n) for a, b, n in row if a < hi and lo < b)
        if not parts or parts[0][0] != lo or parts[-1][1] != hi:
            continue
        if any(a[1] != b[0] for a, b in zip(parts, parts[1:])):
            continue
        if not set(cuts).issubset(a for a, _, _ in parts):
            continue
        # 각 띠에서 따로 반올림해 생긴 오차가 서로 상쇄되어도 통과시키지 않는다.
        bounds = [lo, *cuts, hi]
        if (all(n > 0 and n == round(b - a) for a, b, n in parts)
                and sum(p[2] for p in parts) == round(hi - lo)
                and all(sum(n for a, b, n in parts if u <= a and b <= v) == round(v - u)
                        for u, v in zip(bounds, bounds[1:]))):
            return [n for _, _, n in parts]
    return None


def _dimensions(dims, X, Y):
    rows = {"h": defaultdict(set), "v": defaultdict(set)}
    for d in dims:
        horizontal = d["o"] == "h"
        axis, cross = (X, Y) if horizontal else (Y, X)
        pos = d["ty" if horizontal else "tx"]
        base = d.get("py" if horizontal else "px", pos)
        key = round(cross(pos)), round(cross(base))
        a, b = sorted(map(axis, d["span"]))
        n = d.get("disp")
        if n is None:
            n = round(d["val"])
        if abs(d["val"] - (b - a)) > 0.51 or n != round(n):
            n = -1
        rows[d["o"]][key].add((a, b, int(n)))
    return rows["h"], rows["v"]


def _other_tags(sheet, it):
    from .schedule2 import find_tags

    l, t, r, b = it.region
    return Counter(code for code, _, _, tag, _ in find_tags(sheet, probe=True)
                   if code != it.code and l < tag.cx < r and t < tag.cy < b)


def _read(it, sheet):
    l, t, r, b = it.region
    inside = [d for d in sheet.dims if l < d["tx"] < r and t < d["ty"] < b and d["o"] in ("h", "v")]
    scales = [d["val"] / abs(u - x) for d in inside for x, u in [d["span"]] if u != x and d["val"] > 0]
    if not scales or max(scales) > min(scales) * 1.01:
        return None, "치수 축척이 일정한지 확인"
    scale = median(scales)

    # 도면의 소수 오차만 없앤다. 띠 경계를 가까운 치수로 옮기지 않는다.
    def X(x):
        return round((x - l) * scale, 3)

    def Y(y):
        return round((y - t) * scale, 3)

    bands, rails = _profile((X(x), Y(y), X(u), Y(v)) for x, y, u, v in sheet.segments
                            if l < min(x, u) and max(x, u) < r and t < min(y, v) and max(y, v) < b)
    # 방풍구조물의 지시선 등은 모양만으로 단을 만들 수 있다.
    marks = [(X(m.cx), Y(m.cy)) for m in pane_marks(sheet, l, r, t, b)]
    marked = [(u, v, a, z) for u, v, a, z in bands if any(a < x < z and u < y < v for x, y in marks)]
    if len({round(z - a) for _, _, a, z in marked}) < 2:
        return None, ""
    left, right = min(q[2] for q in bands), max(q[3] for q in bands)
    top, bottom = bands[0][0], bands[-1][1]
    width, height = round(right - left), round(bottom - top)
    # 표의 위 괘선에 붙은 치수선은 글이 바로 위 칸으로 나가기도 한다.
    above = [d for d in sheet.dims if d["o"] == "h" and l < d["tx"] < r and d["ty"] <= t
             and abs(Y(d.get("py", d["ty"]))) <= 100 and Y(d["ty"]) >= -3000]
    hs, vs = _dimensions(inside + above, X, Y)
    full = _chain(hs, left, right)
    from .frame_bands import _sides, _paired_rails, _clear, _dim_number, _arc_in

    issues = []
    # 창틀 띠 판독(frame_bands)과 같은 확인: 겹선 창틀, 빈자리와 창틀 밖 치수 구간에 끝나는 선·글 없음.
    segs = [(X(x), Y(y), X(u), Y(v)) for x, y, u, v in sheet.segments
            if l < max(x, u) and min(x, u) < r and t < max(y, v) and min(y, v) < b]
    inner = {(x, y, u, v) for x, y, u, v in segs if 0 <= min(x, u) and max(x, u) <= X(r) and 0 <= min(y, v)}
    if not (_sides(bands, inner, rails, set()) and _paired_rails(bands, rails)):
        issues.append("겹선 창틀 확인(한 줄 벽선과 구별 못 함)")
    ends = [e for row in vs.values() for a, z, _ in row for e in (a, z)] + [top, bottom]
    gaps = [(left, min(ends), right, top), (left, bottom, right, max(ends))]
    if _arc_in(gaps, sheet, X, Y):
        issues.append("창틀 밖 빈자리의 원호(아치) 확인")
    for u, v, a, z in bands:
        gaps += [(left, u, a, v), (z, u, right, v)]
    w, h = right-left, bottom-top
    if not _clear([(a-left, u-top, z-left, v-top) for a, u, z, v in gaps],
                  [(x-left, y-top, u-left, v-top) for x, y, u, v in segs],
                  [(X(m.cx)-left, Y(m.cy)-top, m.text.strip(), X(m.x0)-left) for m in sheet.texts
                   if l < m.cx < r and t < m.cy < b and not _dim_number(m)],
                  [(X(x)-left, Y(y)-top) for x, y, *_ in getattr(sheet, "circles", ())], w, h, set()):
        issues.append("창틀 밖 빈자리에 남은 선·글 확인")
    if not full or (it.width and it.width != width):
        issues.append("전개 폭 치수와 양 끝 확인")
    for i, (_, _, a, z) in enumerate(bands, 1):
        if not _chain(hs, a, z):
            where = "맨 위" if i == 1 else f"위에서 {i}번째"
            issues.append(f"{where} 띠의 가로 치수가 창틀 양 끝(그림 폭 {round(z-a):,}㎜)과 맞지 않음")
            break
    cuts = [a for a, _, _, _ in bands[1:]]
    vertical = _chain(vs, top, bottom, cuts)
    total = any((top, bottom, height) in row for row in vs.values())
    pcs = [(round(z - a), round(v - u)) for u, v, a, z in bands]
    if not total or not vertical or sum(h for w, h in pcs) != height:
        issues.append(f"띠별 높이 합과 창틀 전체 높이(그림 {height:,}㎜)의 치수 대조 불가")
    if not _closed_edges(bands, rails):
        issues.append("단이 바뀌는 자리의 가로틀 확인")
    if len(marked) != len(bands) or not all(any(a < x < z and u < y < v for u, v, a, z in bands) for x, y in marks):
        issues.append("띠와 고정창 표시 범위 확인")
    others = _other_tags(sheet, it)
    if others:
        tags = ", ".join(f"{code} {n}곳" for code, n in sorted(others.items()))
        issues.append(f"그림 안 별도 부호 {tags}. 문 등 별도 물량과 겹치지 않도록 위치 대조")
    if issues:
        head = f"가로 치수 합 {width:,}㎜. " if full else ""
        return None, head + ". ".join(issues)
    src = (f"위에서 아래로 각 띠의 가로 치수 합이 창틀 양 끝과 일치. 전개 폭 {width:,}㎜, "
           f"띠 높이 {'+'.join(f'{h:,}' for _, h in pcs)} = 전체 높이 {height:,}㎜")
    return (width, height, pcs), src


def band_spec(it):
    """이미 읽은 규격은 그대로 둔다. 별도 부호·끝 불일치는 메모만 남긴다."""
    sheet = getattr(it, "region_sheet", None)
    if not (getattr(sheet, "sched_rules", None) or {}).get("띠별커튼월조각"):
        return None
    if (it.height or not getattr(it, "region", None) or getattr(it, "pieces", None)
            or any("90° 돌려" in n or "90° 눕혀" in n or "지운 칸" in n for n in it.notes)):
        return None
    try:
        result, reason = _read(it, sheet)
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        result, reason = None, "그림이나 치수 자료를 읽지 못함"
    if not result:
        # 크기만 보류한다. 초안에서 수량까지 미정으로 분류하는 '확인 필요' 문구와 구별.
        note = "띠별 조각 보류. " + reason
        if reason and note not in it.notes:
            it.notes.append(note)
        return None
    width, height, pcs = result
    it.width, it.height = width, height
    it.width_src = "치수합"
    it.notes[:] = [n for n in it.notes if not n.startswith(("펼친 그림(모서리", "치수 자동인식 실패", "이어진 가로 치수 합", "전체 치수 "))]
    return {"pieces": pcs, "spec": "+".join(f"{w}*{h}" for w, h in pcs),
            "area": sum(w*h for w, h in pcs) / 1e6, "src": reason}
