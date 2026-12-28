"""일람표에서 두 줄 창틀 안의 가로살과 그 칸의 치수를 대조한다. 좌표는 원본 mm, 아래로 +."""
from collections import defaultdict
from itertools import takewhile
from statistics import median
import re

from .elevmatch import make_template, _merge


BORROWED = "갤러리 칸이 섞인 그림, 유리 면적이 많을 수 있음(사람이 볼 것)"
EPS = 0.01


def _bars(ys):
    """중복선·20 이내의 살 두 선을 한 번만 센다."""
    out = []
    for y in sorted(ys):
        if not out or y - out[-1] > 20 + EPS:
            out.append(y)
    return out


def _hatch(ys):
    """20 이내의 같은 간격으로 60 넘게 이어지는 선(빗금·블라인드·무늬 표현)이 있는가. 두께와 빈틈이 번갈아 나오는 두 줄 살은 아니다."""
    ys = sorted(ys)
    ys = [y for i, y in enumerate(ys) if not i or y-ys[i-1] > 1]          # 겹친 선은 하나로
    start = 0
    for i in range(1, len(ys)):
        gaps = [q-p for p, q in zip(ys[start:i+1], ys[start+1:i+1])]
        if gaps[-1] > 20+EPS or max(gaps) > min(gaps)*1.1+EPS:
            start = i if gaps[-1] > 20+EPS else i-1
        elif ys[i]-ys[start] > 60+EPS:
            return True
    return False


def _runs(hs):
    """양 끝이 같은 선만 모은다. 간격이 고르지 않은 묶음도 버리지 않고 검산에 넘긴다."""
    groups = defaultdict(list)
    for x, r, y in sorted(hs):
        k = int(r // 20)
        # 왼쪽 끝 순서로 들어오므로 20 넘게 떨어진 묶음부터는 더 볼 것이 없다
        group = next((g for j in (k-1, k, k+1) for g in takewhile(lambda g: x - g[0] <= 20 + EPS, reversed(groups[j]))
                      if max(g[2], r) - min(g[1], r) <= 20 + EPS), None)
        if group is None:
            group = [x, r, r, []]
            groups[k].append(group)
        group[1], group[2] = min(group[1], r), max(group[2], r)
        group[3].append(y)
    for col in groups.values():
        for x, r, _, ys in col:
            if len(ys) < 6:
                continue
            ys = sorted(ys)
            cuts = [0] + [i for i in range(1, len(ys)) if ys[i]-ys[i-1] > 270] + [len(ys)]
            for i, j in zip(cuts, cuts[1:]):
                part = ys[i:j]
                if len(part) < 6 or _hatch(part):
                    continue
                a, b = part[0], part[-1]
                lines = _bars(part)
                if len(lines) >= 6 and sum(30-EPS <= j-i <= 250+EPS for i, j in zip(lines, lines[1:])) >= 5:
                    yield x, r, a, b, part


def _dims(sh, region):
    l, t, r, b = region
    axes = {"h": set(), "v": set()}
    for d in getattr(sh, "dims", None) or ():
        if not (l <= d["tx"] <= r and t <= d["ty"] <= b and d["o"] in axes):
            continue
        a, z = sorted(d["span"])
        v = d.get("disp") or d["val"]
        if v > 0 and abs(z-a-v) <= 2 and abs(v-d["val"]) <= 2:
            axes[d["o"]].add((a, z, round(v, 3)))
    return sorted(axes["h"]), sorted(axes["v"])


def _spans(ds):
    """부분 치수의 실제 끝점끼리 이어지는 경우에만 높이를 합한다."""
    ends = defaultdict(set)
    for a, b, v in ds:
        ends[round(b)].add((a, b, v))
        for k in range(round(a)-2, round(a)+3):
            for x, y, w in tuple(ends.get(k, ())):
                if abs(y-a) <= 2 and x < a and abs(b-x-v-w) <= 2:
                    ends[round(b)].add((x, b, round(w+v, 3)))
    return [span for group in ends.values() for span in group]


def _match(ds, a, b):
    # 폭/높이에는 양쪽 틀 몫을 합해 120까지 허용한다.
    matches = [(x, y, v) for x, y, v in ds if -3 <= a-x <= 120+EPS and -3 <= y-b <= 120+EPS
               and abs(v-(b-a)) <= 120+EPS]
    if matches and all(abs(x-matches[0][0]) <= 2 and abs(y-matches[0][1]) <= 2 and v == matches[0][2]
                       for x, y, v in matches):
        return matches[0]


def _edge(lines, outer, pitch, ends):
    """밖에서 안쪽으로 본 두 줄 틀의 안쪽 변. 바깥 테두리는 외줄도 가능."""
    gap = abs(lines[0]-lines[1])
    # 외줄만 있는 곳에서 첫 살까지의 간격이 살 간격 그대로라면 두 줄 틀 근거가 아니다.
    if abs(gap-pitch) <= pitch*.05+EPS and not ends(lines[1]):
        if abs(lines[0]-outer) <= 3:
            return lines[0]
        return None
    if 20+EPS < gap <= 120+EPS:
        return lines[1]
    if abs(lines[0]-outer) <= 3:
        return lines[0]


def _crosses(s, l, t, r, b):
    """양 끝이 밖에 있는 사선도 사각형 안을 지나면 걸러낸다."""
    lo, hi = 0., 1.
    for start, end, a, z in ((s[0], s[2], l, r), (s[1], s[3], t, b)):
        u, v = sorted(((a-start)/(end-start), (z-start)/(end-start)))
        lo, hi = max(lo, u), min(hi, v)
    return lo < hi


def _blocked(sh, vs, diagonals, x, t, r, b):
    for side in (x, r):
        full = _merge([(a, z) for p, a, z in vs if abs(p-side) <= 20+EPS], 3)
        if not any(a <= t+3 and z >= b-3 for a, z in full):
            return "좌우 세로 창틀이 끊김"
    if any(x+3 < p < r-3 and min(b, z)-max(t, a) > 3 for p, a, z in vs):
        return "살 사이에 세로선이 있음"
    if any(_crosses(s, x+3, t+3, r-3, b-3) for s in diagonals):
        return "칸 안에 사선이 있음"
    for v in sh.texts:
        if x < v.cx < r and t < v.cy < b and re.search(r"유리|글라스|GLASS|고정|복층|로이|강화|접합|\b(?:F|G|GL|FIX|FIXED)\b|\d", v.text or "", re.I):
            return "칸 안에 유리 표시나 치수 글이 있음"
    if any(x < d["tx"] < r and t < d["ty"] < b for d in getattr(sh, "dims", None) or ()):
        return "칸 안에 치수 글이 있음"


def _overlap(p, q):
    return min(p[2], q[2])-max(p[0], q[0]) > 3 and min(p[3], q[3])-max(p[1], q[1]) > 3


def _candidate(run, vs):
    """창틀이나 난간의 짧은 선 몇 줄을 묶음으로 알리지 않는다. 다른 묶음이 있으면 전부 검산한다."""
    x, r, a, b, ys = run
    lines = _bars(y for y in ys if a <= y <= b)
    gaps = [j-i for i, j in zip(lines, lines[1:])]
    if len(lines) == 6:
        # 여섯 선 가운데 세로틀이 끝나는 가로틀이 섞이면 실제 살은 여섯 개 미만이다.
        if any(min(abs(p-x), abs(p-r)) <= 3 and z-u >= b-a-3 and
               (abs(u-a) <= 3 or abs(z-b) <= 3) for p, u, z in vs):
            return False
    if _grid(run, vs):
        return False
    return len(lines) >= 9 or any(max(gaps[i:i+3]) <= 1.11*min(gaps[i:i+3]) for i in range(len(gaps)-2))


def _grid(run, vs):
    """살마다 작은 네모가 따로 닫히는 격자(유리블록·작게 나눈 유리)는 가로살 묶음이 아니다."""
    x, r, a, b, ys = run
    n = len(_bars(y for y in ys if a <= y <= b)) - 2
    return all(sum(abs(p-side) <= 20+EPS and a-3 <= u < z <= b+3 for p, u, z in vs) >= n for side in (x, r))


# 가로살처럼 그리지만 유리 앞이나 유리 자체인 것. 자기 칸에 이 글이 있으면 빼지 않는다
NOT_SLAT = re.compile(r"난\s*간|추\s*락|안전\s*(?:바|봉|대)|블라인드|BLIND|HAND\s*RAIL|GUARD\s*RAIL|(?<![A-Z])GUARD(?![A-Z])|무늬\s*유리|스팬드[럴렐]|SPANDREL", re.I)


def find(it):
    """(치수 칸 목록, 표시만 할 까닭, 형판 원점). 칸은 원본에서의 치수 범위와 폭·높이."""
    sh, reg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if not sh or not reg:
        return [], "", None
    l, t, r, b = reg
    hs, vs, diagonals = [], [], []
    for x, y, u, v in sh.segments:
        if max(x, u) < l or min(x, u) > r or max(y, v) < t or min(y, v) > b:
            continue
        if abs(y-v) <= 2:
            if abs(x-u) > 20:
                hs.append((min(x, u), max(x, u), (y+v)/2))
        elif abs(x-u) <= 2:
            vs.append(((x+u)/2, min(y, v), max(y, v)))
        else:
            diagonals.append((x, y, u, v))
    runs = [run for run in _runs(hs) if l-3 <= run[0] and run[1] <= r+3 and t-3 <= run[2] and run[3] <= b+3]
    if not any(_candidate(run, vs) for run in runs):
        return [], "", None
    if any("그림·사양은" in s and "크기만 글 규격" in s for s in getattr(it, "notes", ())):
        return [], BORROWED, None
    runs = [run for run in runs if run[1]-run[0] <= it.width+3 and run[3]-run[2] <= it.height+3 and not _grid(run, vs)]
    if not runs:
        return [], "", None
    said = [v.text or "" for v in sh.texts if l <= v.cx <= r and t <= v.cy <= b] + [str(getattr(it, k, "") or "") for k in ("name", "glass", "spec_text")]
    word = next((m.group(0) for m in map(NOT_SLAT.search, said) if m), None)
    if word:
        return [], f"자기 칸에 '{word}' 글이 있어 가로살이 갤러리인지 모름", None
    origin = []
    make_template(it, 15, origin)
    widths, heights = _dims(sh, reg)
    heights = _spans(heights)
    if origin:
        ox, oy = origin
    else:
        # 반원창처럼 형판을 못 만들면 전체 치수가 자기 창의 외곽을 정한다.
        xs = {round(a) for a, b, w in _spans(widths) if abs(w-it.width) <= 2}
        ys = {round(a) for a, b, h in heights if abs(h-it.height) <= 2}
        if len(xs) != 1 or len(ys) != 1:
            return [], "창 외곽 치수를 확인할 수 없음", None
        ox, oy = xs.pop(), ys.pop()
    cells = []
    for x, r, a, b, ys in runs:
        if x < ox-3 or r > ox+it.width+3 or a < oy-3 or b > oy+it.height+3:
            continue
        # 창틀은 가로살보다 길 수 있다. 같은 열에서 위아래로 이어지는 선까지 포함한다.
        # 반원창의 전체 높이가 아래틀 중심까지이면 짝 선 하나가 치수 밖에 있다.
        margin = 3 if origin else 60
        across = sorted({round(y, 3) for u, v, y in hs if u <= x+20+EPS and v >= r-20-EPS
                         and oy-margin <= y <= oy+it.height+margin and a-270 <= y <= b+270})
        if len(across) < 6:
            return [], "가로살 양 끝을 확인할 수 없음", None
        lines = _bars(y for y in ys if a <= y <= b)
        pitch = median(j-i for i, j in zip(lines, lines[1:]))
        def ends(y):
            return all(any(abs(p-side) <= 3 and min(abs(y-u), abs(y-v)) <= 3 for p, u, v in vs)
                       for side in (x, r))

        top = _edge(across, oy, pitch, ends)
        bot = _edge(across[::-1], oy+it.height, pitch, ends)
        if top is None or bot is None:
            return [], "위아래 가로 창틀을 확인할 수 없음", None
        bars = _bars(y for y in ys if top+1 < y < bot-1)
        gaps = [j-i for i, j in zip(bars, bars[1:])]
        if len(bars) < 6:
            return [], "가로살이 여섯 개 미만", None
        pitch = median(gaps)
        if (any(not 30-EPS <= g <= 250+EPS for g in gaps)
                or any(abs(g-pitch) > pitch*.05+EPS for g in gaps[1:-1])
                or bars[0]-top > 250+EPS or bot-bars[-1] > 250+EPS):
            return [], "가로살 간격이 고르지 않음", None
        why = _blocked(sh, vs, diagonals, x, top, r, bot)
        if why:
            return [], why, None
        dx, dy = _match(widths, x, r), _match(heights, top, bot)
        if not dx or not dy:
            return [], "가로살 칸의 폭 또는 높이 치수 불일치", None
        # 치수 경계 한쪽에만 있는 살과 외줄을 창틀 한 쌍으로 오인하지 않는다.
        if (across[0] > dy[0]+3 or across[-1] < dy[1]-3 or dx[0] < ox-3 or dx[1] > ox+it.width+3
                or dy[0] < oy-3 or dy[1] > oy+it.height+3):
            return [], "창틀과 치수 경계가 맞지 않음", None
        cell = (dx[0], dy[0], dx[1], dy[1], dx[2], dy[2])
        if any(_overlap(cell, q) for q in cells):
            return [], "가로살 칸 치수가 겹침", None
        cells.append(cell)
    return cells, "", origin


def _inside(rect, cell):
    return all(cell[i]-3 <= rect[i] <= rect[i+2] <= cell[i+2]+3 for i in (0, 1))


def _cut(it, row, raw, rects, vents, layers, factor):
    """앞 계산이 끝난 뒤 **남은** 칸만 다룬다. 검사가 끝나기 전에는 부호·합계를 건드리지 않는다."""
    cells, why, org = find(it)
    if not cells:
        return None, why
    if getattr(it, "pieces", None):
        return None, "조각 규격 창"
    if getattr(it, "glass_bands", None):
        return None, "띠별 겹수 창"
    if getattr(it, "glass_review", None) is not None:
        return None, "유리 범위를 따로 검산한 부호"
    if "_안쪽코킹" in row:
        return None, "안팎 창의 칸 나눔이 다름"
    if layers > 1:
        return None, "두 겹 창이라 안쪽 창에도 갤러리인지 도면에 없음"
    area = sum(w*h for *_, w, h in cells)
    if area > it.width*it.height*.95:
        return None, "가로살 칸이 창 면적의 95%를 넘음"
    cut = area/1e6 * row["수량"] * layers if row.get("유리") else None
    if cut is not None and cut >= raw["유리"]:
        return None, "기존 유리 면적 이상"
    old = row.get("_유리주위코킹raw")
    new, count = old, row.get("유리칸")
    if old:
        if not org:
            return None, "형판과 그림의 위치 불일치"
        ox, oy = org
        gone = []
        for p in rects:
            x, y, r, b = p
            abs_p = (ox+x, oy+y, ox+r, oy+b)
            if not any(_overlap(abs_p, cell) for cell in cells):
                continue
            if p in vents or not any(_inside(abs_p, cell) for cell in cells):
                return None, "환기 장치나 옆 유리 칸과 겹침"
            gone.append(2*((r-x)+(b-y))/1000)
        count -= len(gone)
        new -= sum(gone)*factor
        if count <= 0 or new <= 0:
            return None, "남는 유리 칸이 없음"
    return (cells, cut, old, new, count), ""


def describe(cells, cut, old, new, count):
    sizes = ", ".join(f"{w:g}×{h:g}" for *_, w, h in cells)
    area = f"유리 {cut:,.2f}㎡ 뺌" if cut is not None else "유리 이름이 없어 면적 빈칸 유지"
    length = f"{old:,.2f} → {new:,.2f}m, 유리 칸 {count}개" if old else "빈칸 유지"
    return f"갤러리 칸(한 틀, mm) {sizes}. {area}, 유리주위코킹 {length}"


def apply(it, row, summ, raw, name, rects, vents, layers, factor, spec):
    try:
        from .glass_row import is_window
        if not is_window(it, spec) and getattr(it, "glass_review", None) is None:
            return
        if not (name or row.get("유리칸") or getattr(it, "glass_review", None) is not None or getattr(it, "pieces", None)
                or getattr(it, "glass_bands", None) or any("크기만 글 규격" in s for s in (getattr(it, "notes", None) or ()))):
            return
        result, why = _cut(it, row, raw, rects, vents, layers, factor)
        if why:
            row["갤러리 칸"] = why if why == BORROWED else f"{why} — 갤러리 칸을 빼지 않음(사람이 볼 것)"
        if not result:
            return
        cells, cut, old, new, count = result
        if cut is not None:
            area = raw["유리"] - cut
            label = f"{name} {area:.2f}m2"
    except Exception as ex:
        row["갤러리 칸"] = f"가로살 판독 오류({type(ex).__name__}) — 앞 값 그대로"
        return
    if cut is not None:
        summ[f"유리 {name} (m2)"] -= cut
        row["유리"], raw["유리"] = label, area
        if "_유리raw" in row:
            row["_유리raw"] = area
    if old:
        summ["유리주위코킹 (m)"] -= old-new
        row["유리칸"], row["유리주위코킹"], row["_유리주위코킹raw"] = count, round(new, 2), new
    row["_갤러리제외"] = True
    try:
        row["갤러리 칸"] = describe(*result)
    except Exception as ex:
        row["_유리행 글 오류"] = f"{it.code} 가로살 확인 글({type(ex).__name__})"
        row["갤러리 칸"] = "갤러리 칸 제외, 확인 글 오류"
