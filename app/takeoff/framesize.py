"""v70 크기 검산 — 창틀 네 모서리로 폭·높이를 따로 읽는다(size_from_dims 를 쓰지 않는 둘째 읽기).

방법: 일람표 그림 칸의 치수(하나 또는 이어진 합)가 만드는 가로 구간 × 세로 구간마다 네모를 세워 본다.
  - 네 변이 실제로 그려진 선으로 덮이고
  - 네 모서리에서 세로선이 '끝나며'(기준선·중심선·바닥선은 모서리를 지나쳐 뻗는다) 가로선도 모서리에서 끝나는
  가장 큰 네모가 창틀이다. 이것만 '확실'(grade 2)로 친다.
쓰임(apply): 첫 읽기와 같으면 '두 방법이 같음'으로 적어 두고, 첫 읽기가 비었으면 채우고, 다르면
  - 글로 적힌 규격을 쓴 부호는 그대로(산출기준 3절: 글로 적힌 규격이 먼저)
  - 첫 읽기 네모에서 둘째 네모를 뺀 자리에 창틀로 보이는 선이 남아 있으면 바꾸지 않고 표시만
  - 남은 선이 없으면(기준선·바닥선까지 잰 것) 둘째 읽기로 바꾸고 앞 값을 적는다.
스위치: rules.json '일람표칸'.'창틀모서리검산'. 끄면 앞 버전과 같다."""
import bisect
import math
import re
import statistics
from types import SimpleNamespace

from . import pieces

MIN = 150                      # 창 한 변의 가장 작은 값(mm)
WRITTEN = re.compile(r"적힌 규격|나눠 씀|적힌 크기|작은 표|옆 표|단서 '|개구부|부호 숫자|물려받|글 규격|규격 글|W·H|같은 그림을 같이|괄호")


KEEP_BLANK = re.compile(r"두 값|후보만|나눠 씀|하나로 정하지 못함|작은 표|변형 부호|높이 비움: |물려받")      # 까닭이 있어 비운 칸: 채우지 않는다
CUT = re.compile(r"창틀 선이 없는|X표|빈 구간|빈 띠|구간 제외")     # 첫 읽기가 일부러 뺀 구간이 있음: 늘리지 않는다


WALL = re.compile(r"\s*(?:CON['’]?C|콘크리트|R\.?C\.?|조적|벽돌|블록|슬라브|SLAB|"
                  r"(?:조적|(?:철근)?콘크리트|옹|내력|S?\.?R\.?C\.?|ALC|블록|벽돌|석고보드|경량|철골|구조|독립)?\s*(?:벽체?|기둥|WALL|COL(?:UMN)?\.?)\s*(?:S?R?C\d{1,2}|\d[\d,]{2,5})?)\s*(?:\([^()]{0,8}\))?\s*", re.I)      # 창이 아닌 자리에 적는 글(글 전체가 이것일 때만)
PART = re.compile(r"\(?(?:F|FIX(?:ED)?|G\d*|고정창?|유리)\)?|.{0,10}(?:그릴|루버|갤러리|환기|LOUVER|GRILL|고정창|고정유리|FIX).{0,10}", re.I)      # 창틀에 드는 칸에 적는 글


def _bands(a, b, m):
    """네모 a 에서 네모 b 를 뺀 자리(왼·오른·위·아래 띠)"""
    return [q for q in ((a[0], a[1], min(b[0], a[2]), a[3]), (max(b[2], a[0]), a[1], a[2], a[3]), (a[0], a[1], a[2], min(b[1], a[3])), (a[0], max(b[3], a[1]), a[2], a[3])) if q[2] - q[0] > m and q[3] - q[1] > m]


def _says(sheet, box, pat):
    """네모 안에 그 글이 있는가(글 전체가 맞을 때만)"""
    return any(box[0] < t.cx < box[2] and box[1] < t.cy < box[3] and pat.fullmatch((t.text or "").strip()) for t in sheet.texts)


def _slant(sheet, box, m):
    """띠를 한쪽 끝에서 다른 쪽 끝까지(또는 꼭대기까지) 가로지르는 한 방향 사선(기운 윗변)이 있는가. X표(양쪽 사선이 같은 자리)는 아니다"""
    from .size_v67 import crossed
    l, t, r, b = box
    up = set()
    for g in sheet.segments:
        x0, x1, y0, y1 = min(g[0], g[2]), max(g[0], g[2]), min(g[1], g[3]), max(g[1], g[3])
        if x0 >= l - m and x1 <= r + m and y0 >= t - m and y1 <= b + m and x1 - x0 >= .4 * (r - l) and y1 - y0 >= .4 * (b - t):
            up.add(((g[2] - g[0]) * (g[3] - g[1]) > 0, x0, x1))
    return bool(up) and not crossed(up, 2 * m)


def _not_this(sheet, ev, w, h):
    """읽은 크기(w, h)를 둘째 네모로 바꾸면 안 되는 까닭: 새로 드는 띠에 벽·기둥 글이 있거나, 빠지는 띠에 고정·유리·그릴 글이나 기운 윗변이 있음"""
    s, new = ev["scale"], ev["box"]
    m = 20 / s
    xs = [c for c in ev["hs"] if abs(c[2] - w) <= 5 and c[0] < new[2] and c[1] > new[0]] if w else []
    ys = [c for c in ev["vs"] if abs(c[2] - h) <= 5 and c[0] < new[3] and c[1] > new[1]] if h else []
    for a in xs or [(new[0], new[2])]:                        # 읽은 값에 맞는 치수 줄이 없으면 그 방향은 견주지 않는다
        for c in ys or [(new[1], new[3])]:
            old = (a[0], c[0], a[1], c[1])
            if _inside(old, new, m) and any(_says(sheet, q, WALL) for q in _bands(new, old, m)):
                return "벽·기둥"
            if _inside(new, old, m) and any(_says(sheet, q, PART) or _slant(sheet, q, m) for q in _bands(old, new, m)):
                return "창틀에 드는 칸"
    return None


def _chains(ds, tol, cap=400):
    """이어진 치수 사슬: [(시작, 끝, 값, 치수 수)]. 같은 구간은 치수가 적은 쪽 하나만"""
    ds = sorted({(round(d["span"][0], 3), round(d["span"][1], 3), d.get("disp") or d["val"]) for d in ds})
    out, st, n = {}, [(a, b, v, 1) for a, b, v in ds], 0
    while st and n < 6000 and len(out) <= cap:
        nx = []
        for a, b, v, k in st:
            n += 1
            ka, kb = round(a / tol), round(b / tol)
            if any((ka + i, kb + j) in out for i in (0, -1, 1) for j in (0, -1, 1)):
                continue
            out[(ka, kb)] = (a, b, v, k)
            nx += [(a, d, v + w, k + 1) for c, d, w in ds if abs(c - b) <= tol and d > b + tol]
        st = nx
    return list(out.values())


class _Idx:
    """한 방향 선들: (자리, 시작, 끝)"""
    def __init__(self, lines):
        self.L = sorted(lines)
        self.k = [q[0] for q in self.L]
        self.m = {}

    def at(self, p, tol):
        return self.L[bisect.bisect_left(self.k, p - tol):bisect.bisect_right(self.k, p + tol)]

    def _runs(self, p, tol):
        """자리 p 의 선들을 이어 붙인 구간 [(시작, 끝)](서로 떨어진 것만 남음). 같은 자리를 여러 번 물으므로 남겨 둔다"""
        got = self.m.get((p, tol))
        if got is None:
            got = []
            for s, t in sorted((q[1], q[2]) for q in self.at(p, tol)):
                if got and s <= got[-1][1]:
                    if t > got[-1][1]:
                        got[-1][1] = t
                else:
                    got.append([s, t])
            self.m[(p, tol)] = got
        return got

    def cover(self, p, a, b, tol):
        return sum(min(t, b) - max(s, a) for s, t in self._runs(p, tol) if t > a and s < b) / max(b - a, 1e-9)

    def holes(self, p, a, b, tol):
        """a~b 사이에서 선이 없는 구간들"""
        out, e = [], a
        for s, t in self._runs(p, tol):
            if t > a and s < b:
                if s > e:
                    out.append((e, s))
                e = max(e, min(t, b))
        return out + [(e, b)] if b > e else out

    def ends(self, p, at, tol, te):
        E = self.m.get((p, tol, "끝"))
        if E is None:
            E = self.m[(p, tol, "끝")] = sorted({v for q in self.at(p, tol) for v in q[1:3]})
        i = bisect.bisect_left(E, at - te - 1e-6)
        while i < len(E) and E[i] <= at + te + 1e-6:
            if abs(E[i] - at) <= te:
                return True
            i += 1
        return False


def _sheet_lines(sheet):
    """장의 세로선·가로선(한 번만 나눈다)"""
    got = getattr(sheet, "_fs_lines", None)
    if got is None or got[0] != len(sheet.segments):
        V, H = [], []
        for x0, y0, x1, y1 in sheet.segments:
            dx, dy = abs(x0 - x1), abs(y0 - y1)
            if dx <= 0.004 * dy:
                V.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1)))
            elif dy <= 0.004 * dx:
                H.append(((y0 + y1) / 2, min(x0, x1), max(x0, x1)))
        got = (len(sheet.segments), _Idx(V), _Idx(H))
        try:
            sheet._fs_lines = got
        except Exception:
            pass
    return got[1], got[2]


def _by_left(sheet, lo, hi):
    """왼쪽 끝의 x 가 lo~hi 인 선들(장마다 한 번만 줄 세운다)"""
    got = getattr(sheet, "_fs_left", None)
    if got is None or got[0] is not sheet.segments or got[1] != len(sheet.segments):
        rows = sorted((g for g in sheet.segments if g[0] == g[0] and g[2] == g[2]), key=lambda g: min(g[0], g[2]))
        got = (sheet.segments, len(sheet.segments), rows, [min(g[0], g[2]) for g in rows])
        try:
            sheet._fs_left = got
        except Exception:
            pass
    return got[2][bisect.bisect_left(got[3], lo):bisect.bisect_right(got[3], hi)]


def _y_range(sheet):
    """장의 글·선이 있는 세로 범위(장마다 한 번만 잰다)"""
    key, got = (len(sheet.texts), len(sheet.segments)), getattr(sheet, "_fs_ys", None)
    if got is None or got[0] != key or got[1] is not sheet.segments or got[4] is not sheet.texts:
        ys = [v for t in sheet.texts for v in (t.y0, t.y1)] + [v for g in sheet.segments for v in (g[1], g[3])]
        got = (key, sheet.segments, min(ys), max(ys), sheet.texts)
        try:
            sheet._fs_ys = got
        except Exception:
            pass
    return got[2], got[3]


def _near_dims(sheet, region, h):
    l, t, r, b = region
    return [d for d in sheet.dims if l - h <= d["tx"] <= r + h and t - h <= d["ty"] <= b + h and d["val"] >= 1 and d["span"][1] - d["span"][0] > 1e-6]


def read(sheet, region, h, door=False, ds=None, shut=True, tol=6):
    """region(왼, 위, 오른, 아래) 안의 창틀. {'grade': 2/1/0, 'w', 'h', 'box', 'rects', …}. 치수가 없으면 None. ds: 쓸 치수를 따로 줄 때. tol: 치수 끝과 창틀 선이 어긋나도 되는 거리(mm). shut: 셔터인가(맨 위 X표 상자를 높이와 상관없이 뺀다)"""
    l, t, r, b = region
    ds = _near_dims(sheet, region, h) if ds is None else ds
    if not ds:
        return None
    s = statistics.median(d["val"] / (d["span"][1] - d["span"][0]) for d in ds)      # mm / 도면 단위
    if not s > 0:
        return None
    e = 3 / s
    V0, H0 = _sheet_lines(sheet)
    V = _Idx([q for q in V0.L[bisect.bisect_left(V0.k, l - h):bisect.bisect_right(V0.k, r + h)] if q[2] >= t - h and q[1] <= b + h])
    H = _Idx([q for q in H0.L[bisect.bisect_left(H0.k, t - h):bisect.bisect_right(H0.k, b + h)] if q[2] >= l - h and q[1] <= r + h])
    hs = [c for c in _chains([d for d in ds if d["o"] == "h"], e) if c[2] >= MIN]
    vs = [c for c in _chains([d for d in ds if d["o"] == "v"], e) if c[2] >= MIN]
    R = []
    for x0, x1, w, kw in hs:
        tw = max(tol / s, (x1 - x0) * .002)
        for y0, y1, q, kh in vs:
            th = max(tol / s, (y1 - y0) * .002)
            if V.cover(x0, y0, y1, tw) < .8 or V.cover(x1, y0, y1, tw) < .8 or H.cover(y0, x0, x1, th) < .8:
                continue
            if H.cover(y1, x0, x1, th) < .8 and not door:
                continue
            if any(min(q[1], u[1]) - max(q[0], u[0]) >= MIN / s for q in H.holes(y0, x0, x1, th) for u in H.holes(y1, x0, x1, th)):
                continue                           # 위·아래 변이 같은 자리에서 함께 끊겨 있으면 떨어진 두 틀이다
            ev = sum(V.ends(x, y, tw, th) for x in (x0, x1) for y in (y0, y1))
            eh = sum(H.ends(y, x, th, tw) for x in (x0, x1) for y in (y0, y1))
            ok = ev == 4 and (eh >= (2 if door else 3) or eh == 2 and _on_floor(H, x0, x1, y0, y1, s))
            R.append({"box": (x0, y0, x1, y1), "w": int(round(w)), "h": int(round(q)), "n": (kw, kh), "ev": ev, "eh": eh, "grade": 2 if ok else 1})
    out = {"grade": 0, "rects": R, "scale": s, "region": region, "hs": hs, "vs": vs, "V": V, "H": H}
    if R:
        g = max(q["grade"] for q in R)
        best = max((q for q in R if q["grade"] == g), key=lambda q: q["w"] * q["h"])
        if any(best["box"][0] < t.cx < best["box"][2] and best["box"][1] < t.cy < best["box"][3] and WALL.fullmatch((t.text or "").strip()) for t in sheet.texts):
            # 한쪽 끝 띠에 벽·기둥이라 적혀 있으면 그 띠를 뺀 네모(세 변은 같음)
            a = best["box"]
            sub = [q for q in R if q["grade"] == g and q is not best and sum(abs(u - v) <= 20 / s for u, v in zip(q["box"], a)) == 3 and _inside(q["box"], a, 20 / s)
                   and all(_says(sheet, z, WALL) for z in _bands(a, q["box"], 20 / s)) and not _says(sheet, q["box"], WALL)]
            best = max(sub, key=lambda q: q["w"] * q["h"], default=best)
        out.update(_without_box(sheet, best, R, s, 0 if shut else 350 / s))
    return out


def read_over(sheet, it, items, h, door=False):
    """칸 세로선이 없이 부호를 그림 위(아래)에 적은 양식: 가로 구간을 양옆 부호 사이로 넓히고, 자기 부호만 가로로 품으며 옆으로 이어지지 않는 네모만 쓴다"""
    y, tb = _span_y(sheet, it, items), getattr(it, "tag_box", None)
    if not y or y[1] - y[0] < 2 * h:
        return None
    row = [q for q in (getattr(o, "tag_box", None) for o in items if o is not it and getattr(o, "region_sheet", None) is sheet) if q and q[1] < tb[3] and q[3] > tb[1]]
    if not row:
        return None
    X0, _ = _sheet_lines(sheet)
    l, r = max([q[2] for q in row if q[2] <= tb[0]] or [min(X0.k, default=tb[0])]), min([q[0] for q in row if q[0] >= tb[2]] or [max(X0.k, default=tb[2])])
    reg = (l, y[0], r, y[1])
    ds = [d for d in sheet.dims if d["val"] >= 1 and d["span"][1] - d["span"][0] > 1e-6 and l <= d["tx"] <= r and y[0] - h <= d["ty"] <= y[1] + h]
    got = read(sheet, reg, h, door, ds, shut=_is_shutter(sheet, it))
    if not got or got["grade"] != 2:
        return None
    c, t = (tb[0] + tb[2]) / 2, 20 / got["scale"]
    x0, y0, x1, y1 = got["box"]
    if not x0 < c < x1 or any(q[0] < x1 + t and q[2] > x0 - t for q in row):
        return None
    if any(y0 - t <= q[0] <= y1 + t and (x1 - t <= q[1] <= x1 + 5 * t or x0 - 5 * t <= q[2] <= x0 + t) for q in got["H"].L):
        return None                                # 옆으로 이어 그린 그림(커튼월을 부호로 나눈 것)
    got["wide"] = (min(l, x0), y[0], max(r, x1), y[1])
    # 첫 읽기 값이 있으면: 그 폭이 이 네모의 폭에 떨어져 있는 옆 그림의 치수를 더한 것이고, 읽은 칸이 이 네모를 잘랐을 때만
    cut = x0 < it.region[0] - t or x1 > it.region[2] + t
    got["over"] = lambda w: cut and w and abs(w - 2 * got["w"]) > 5 and any(abs(got["w"] + d["val"] - w) <= 5 and (d["span"][0] > x1 + 5 * t or d["span"][1] < x0 - 5 * t) for d in sheet.dims if d["o"] == "h" and y[0] - h <= d["ty"] <= y[1] + h)
    return got


def _left_edge(V, tb, y):
    """부호 칸의 왼쪽 세로선: 부호 높이를 다 지나 그림 가운데까지 이어진 가장 가까운 선. 없으면 부호의 왼쪽 끝"""
    a, b = sorted(((tb[1] + tb[3]) / 2, (y[0] + y[1]) / 2))
    return next((x for x in reversed(V.k[:bisect.bisect_right(V.k, tb[0])]) if min(V.cover(x, tb[1], tb[3], 1e-3 * (b - a)), V.cover(x, a, b, 1e-3 * (b - a))) >= .95), tb[0])


def read_pitch(sheet, it, items, h, door=False):
    """크기를 못 읽은 부호: 칸을 잘못 자른 자리(보조선이 칸을 가로지르거나 부호 칸이 따로 있는 표).
    같은 줄의 부호부터 다음 부호까지(안 되면 부호 칸 왼쪽 선부터 다음 부호 칸 왼쪽 선까지) 창틀이 하나씩이고 첫 자리 왼쪽에는 없을 때만 그 창틀을 쓴다.
    치수선이 창틀에서 조금 어긋난 그림은 30mm 까지 받는다"""
    y, tb = _span_y(sheet, it, items), getattr(it, "tag_box", None)
    if not y or y[1] - y[0] < 2 * h:
        return None
    row = sorted({q for q in (tuple(o.tag_box) for o in items if getattr(o, "tag_box", None) and getattr(o, "region_sheet", None) is sheet) if q[1] < tb[3] and q[3] > tb[1]})
    k, V, shut = row.index(tuple(tb)), _sheet_lines(sheet)[0], _is_shutter(sheet, it)
    if not V.k:
        return None
    dim = [d for d in sheet.dims if d["val"] >= MIN and d["span"][1] - d["span"][0] > 1e-6 and y[0] - h <= d["ty"] <= y[1] + h]
    def last(E):
        g = max((b - a for a, b in zip(E, E[1:])), default=float("inf"))
        e = E[-1] + 2 * g
        return min(max(V.k), max([e] + [d["span"][1] + h for d in dim if d["o"] == "h" and E[-1] - h <= d["span"][0] < min(e, E[-1] + g) and e < d["span"][1]]))       # 줄 끝 부호의 자리: 옆 칸 간격의 두 배까지(멀리 있는 다른 표의 그림을 집지 않게)
    ways = [E + [last(E)] for E in ([_left_edge(V, q, y) for q in row], [q[0] for q in row])]
    ways = [E for E in ways if not any(d["o"] == "h" and d["tx"] < E[0] for d in dim) and all(any(d["o"] == "h" and a < d["tx"] < b for d in dim) for a, b in zip(E, E[1:]))]
    for tol, E in ((tol, E) for tol in (6, 30) for E in ways):
        l, r = E[k:k + 2]
        look = lambda t: read(sheet, (l, y[0], r, y[1]), h, door, [d for d in dim if l <= d["tx"] <= r and (d["o"] == "v" or l - h <= d["span"][0] and d["span"][1] <= r + h)], shut, t)
        got = look(tol)
        if not got or got["grade"] != 2:
            continue
        if tol > 6 and any(c[2] > got["w"] + 5 for c in got["hs"]):
            continue                               # 더 넓은 폭 치수가 있으면 그림의 일부만 맞은 것일 수 있음
        m, (x0, y0, x1, y1) = 20 / got["scale"], got["box"]
        if x0 < l or x1 > r or any(q["grade"] == 2 and (q["box"][0] > x1 - m or q["box"][2] < x0 + m or q["box"][1] > y1 - m or q["box"][3] < y0 + m) for q in got["rects"]):
            continue                               # 떨어진 창틀이 또 있음
        rg = it.region if getattr(it, "region_sheet", None) is sheet else None
        if rg and not it.width and not it.height and (x0 >= rg[2] - m or x1 <= rg[0] + m) and not any(rg[0] <= d["tx"] <= rg[2] and rg[1] <= d["ty"] <= rg[3] for d in dim):
            from .cellsides import _drawn
            VV, HH = _sheet_lines(sheet)
            if _drawn(SimpleNamespace(v=VV.L, h=HH.L), rg, m):
                continue                           # 자기 칸에는 치수 없는 그림이 따로 있고 이 창틀은 칸 밖(옆 상세도)이다: 비워 둔다
        same = lambda q: it.width and it.height and abs(q["w"] - it.width) <= 5 and abs(q["h"] - it.height) <= 5 and q["box"] != got["box"] and _inside(got["box"], q["box"], m)
        if tol == 6 and any(same(q) and q["grade"] == 2 for q in (look(30) or got)["rects"]):
            continue                               # 이미 읽은 크기의 네모가 이 네모를 품고, 30mm 까지 받으면 네 모서리가 맞음: 창틀 속 한 칸을 고른 것
        if any(a and abs(a - b) > 5 for a, b in ((it.width, got["w"]), (it.height, got["h"]))) and (sum(o.code == it.code for o in items) > 1 or not _part_of(sheet, it, got)):
            continue
        got["wide"], got["pitch"] = (l, y[0], r, y[1]), True
        return got
    return None


def _inside(a, b, m):
    return b[0] - m <= a[0] and b[1] - m <= a[1] and a[2] <= b[2] + m and a[3] <= b[3] + m


def _cut_mid(sheet, ev):
    """확실하다고 읽은 네모가 더 큰 창틀의 한 칸일 수 있는가: 윗변·아랫변이 네모의 왼쪽이나 오른쪽으로 이어진다"""
    x0, y0, x1, y1 = ev["box"]
    m, H = 20 / ev["scale"], _sheet_lines(sheet)[1]
    return any(H.cover(y0, a, b, m) >= .95 and H.cover(y1, a, b, m) >= .95 for a, b in ((x0 - 10 * m, x0), (x1, x1 + 10 * m)))


def _grown(ev, q, tb):
    """앞에서 읽은 네모(ev)를 새로 읽은 네모(q)로 바꿀 까닭이 있는가: 앞 네모가 q 의 한 칸이거나, 부호(tb)에서 볼 때 q 보다 먼 줄에 따로 그려진 다른 부호의 그림"""
    b = ev["box"]
    if _inside(b, q["box"], 20 / q["scale"]):
        return q["w"] - ev["w"] > 100 or q["h"] - ev["h"] > 100
    return b[1] > q["box"][3] >= tb[3] or b[3] < q["box"][1] <= tb[1]


def _part_of(sheet, it, ev):
    """이미 있는 크기가 이 창틀의 일부만(또는 창틀 밖까지) 잰 것임이 그림에서 확인되는가"""
    from .glass_row import MARK
    m, (x0, y0, x1, y1) = 20 / ev["scale"], ev["box"]
    if any(q["ev"] == 4 and min(q["w"], q["h"]) >= 300 and (q["box"][0] > x1 - m or q["box"][2] < x0 + m or q["box"][1] > y1 - m or q["box"][3] < y0 + m) for q in ev["rects"]):
        return False                               # 떨어져 그려진 네모(아랫줄·옆 칸 그림)
    if it.width and not any(abs(c[2] - it.width) <= 5 and (x0 - m <= c[0] and c[1] <= x1 + m or c[0] <= x0 + m and c[1] >= x1 - m) for c in ev["hs"]):
        return False
    mark = lambda a, b: any(MARK.match(t.text.strip()) and x0 < (t.x0 + t.x1) / 2 < x1 and a < (t.y0 + t.y1) / 2 < b for t in sheet.texts)
    mid = (x1 - x0) * .05
    post = lambda a, b: any(x0 + mid < q[0] < x1 - mid and y0 - m <= q[1] <= a + m and b - m <= q[2] <= y1 + m for q in ev["V"].L)
    if it.width and _not_this(sheet, ev, it.width, it.height if any(abs(c[2] - (it.height or 0)) <= 5 for c in ev["vs"]) else None) == "벽·기둥":
        return False
    if not it.height:
        return True
    own = [c for c in ev["vs"] if abs(c[2] - it.height) <= 5]
    if not own:
        return bool(it.width) and it.width < ev["w"] - 5 and it.height < ev["h"] - 5      # 읽은 높이를 적은 치수가 이 칸에 없음
    for c in own:
        if c[0] > y1 or c[1] < y0:
            continue
        more = [(a, b) for a, b in ((y0, c[0]), (c[1], y1)) if b - a > m]          # 새로 드는 띠: 칸 표시나 띠를 지나는 세로 창틀이 있어야(빈 띠는 새로 쌓는 벽일 수 있다)
        less = [(a, b) for a, b in ((c[0], y0), (y1, c[1])) if b - a > m]          # 빠지는 띠: 칸 표시가 없고 100mm 이상이어야(얇은 띠는 묻히는 밑틀일 수 있다)
        if all(mark(a, b) or post(a, b) for a, b in more) and not any(b - a < 5 * m or mark(a, b) for a, b in less):
            return True
    return False


def _without_box(sheet, best, R, s, least=0):
    """셔터 상자: 네모의 맨 위 한 구간이 모서리에서 모서리로 가는 X표뿐이면 그 구간을 뺀 네모를 쓴다(산출기준 3절: X표 구간은 창틀이 아님).
    least: 이보다 낮은 상자는 빼지 않는다(셔터가 아닌 문의 낮은 X표 상자는 자동문·미닫이문의 기계 덮개라 문틀에 든다)"""
    x0, y0, x1, y1 = best["box"]
    m = 40 / s
    for q in sorted(R, key=lambda q: -q["h"]):
        a = q["box"]
        if q["w"] != best["w"] or abs(a[0] - x0) > m or abs(a[3] - y1) > m or a[1] - y0 < 2 * m or a[1] - y0 <= least:
            continue
        diag = [g for g in _by_left(sheet, x0 - 3 * m, x0 + 3 * m) if abs(abs(g[0] - g[2]) - (x1 - x0)) <= 2 * m and abs(abs(g[1] - g[3]) - (a[1] - y0)) <= 2 * m
                and abs(min(g[0], g[2]) - x0) <= 2 * m and abs(min(g[1], g[3]) - y0) <= 2 * m]
        if len({(g[0] - g[2]) * (g[1] - g[3]) > 0 for g in diag}) == 2 and not _says(sheet, (x0, y0, x1, a[1]), PART):
            return dict(q, grade=best["grade"])
    return best


SHUTTER = re.compile(r"셔\s*[터타]|샤\s*[터타]|SHUTTER", re.I)
SHUT_TYPE = re.compile(r"(?:F|A|E|FA)?(?:SS|SH|RS|SST|SHT)")


def _is_shutter(sheet, it):
    l, t, r, b = it.region
    return bool(SHUT_TYPE.fullmatch(it.type or "")) or any(l <= q.cx <= r and t <= q.cy <= b and SHUTTER.search(q.text or "") for q in sheet.texts)


def _bare(sheet, ev, box):
    """box 안(변 자리는 빼고)에 창틀로 볼 것이 없는가: 가로·세로·비스듬한 선이 없고(네모 밖까지 뻗은 기준선은 빼고) 치수 숫자 말고 글이 없다"""
    x0, y0, x1, y1 = box
    m = 20 / ev["scale"]
    f0, g0, f1, g1 = ev.get("box") or box          # 창틀 전체: 그 안의 멀리언은 box 밖으로 이어져도 기준선이 아니다
    if any(x0 + m < q[0] < x1 - m and min(q[2], y1) - max(q[1], y0) > m and q[1] >= g0 - m and q[2] <= g1 + m for q in ev["V"].L):
        return False
    if any(y0 + m < q[0] < y1 - m and min(q[2], x1) - max(q[1], x0) > m and q[1] >= f0 - m and q[2] <= f1 + m for q in ev["H"].L):
        return False
    if any(x0 < t.cx < x1 and y0 < t.cy < y1 and not re.fullmatch(r"[\d,.\s]*", (t.text or "").strip()) for t in sheet.texts):
        return False
    return not any(abs(g[0] - g[2]) > m and abs(g[1] - g[3]) > m and min(g[0], g[2]) < x1 - m and max(g[0], g[2]) > x0 + m and min(g[1], g[3]) < y1 - m and max(g[1], g[3]) > y0 + m for g in sheet.segments)


def _whole_span(sheet, it, items, ev, h, door, shut):
    """폭을 못 읽은 칸: 둘째 네모를 담는 더 긴 가로 치수가 칸 밖까지 뻗어 있으면(칸을 좁게 자름) 그 치수까지 넓혀 다시 읽는다. 다시 읽어도 그 폭의 틀이 안 나오면 None(일부만 채우지 않는다)"""
    l, t, r, b = ev["region"]
    x0, y0, x1, y1 = ev["box"]
    m = 20 / ev["scale"]
    g = max(1500 / ev["scale"], 12 * h)              # 네모 위·아래로 이 안에 있는 치수만 이 그림의 것이다(넓힌 세로 범위에는 다른 줄 그림의 치수도 있다)
    big = [d["span"] for d in sheet.dims if d["o"] == "h" and max(t - h, y0 - g) <= d["ty"] <= min(b + h, y1 + g) and d["span"][0] <= x0 + m and d["span"][1] >= x1 - m
           and (d["span"][0] < l - m or d["span"][1] > r + m) and d["span"][1] - d["span"][0] > x1 - x0 + 4 * m]
    if not big:
        return ev
    a, c = min(q[0] for q in big), max(q[1] for q in big)
    tb = getattr(it, "tag_box", None)
    if any(q and q is not tb and tb and q[1] < tb[3] and q[3] > tb[1] and a < (q[0] + q[2]) / 2 < c for q in (getattr(o, "tag_box", None) for o in items if o is not it and getattr(o, "region_sheet", None) is sheet)):
        return None
    got = read(sheet, (min(l, a), t, max(r, c), b), h, door, shut=shut)
    if got and got["grade"] == 2 and got["box"][0] <= x0 + m and got["box"][2] >= x1 - m and got["box"][2] - got["box"][0] > x1 - x0 + 4 * m:
        got["wide"] = (min(l, a), t, max(r, c), b)
        return got
    return None


def _told(sheet, it, o, v):
    """이 칸에 그 값을 적은 치수가 있는가"""
    l, t, r, b = it.region
    return any(d["o"] == o and abs((d.get("disp") or d["val"]) - v) <= 1 and l <= d["tx"] <= r and t <= d["ty"] <= b for d in sheet.dims)


def _one_dim(sheet, it, ev, o, v):
    """읽은 값 v 를 적은 치수가 없을 때, 창틀 양 끝 가까이(60mm 안)를 한 번에 잰 치수 가운데 v 보다 크지 않고 30mm 안에서 가장 큰 값. 없으면 v"""
    k = 0 if o == "h" else 1
    if _told(sheet, it, o, v) or ev["n"][k] != 1:
        return v
    l, t, r, b = it.region
    m = 60 / ev["scale"]
    got = [int(round(d.get("disp") or d["val"])) for d in sheet.dims if d["o"] == o and l <= d["tx"] <= r and t <= d["ty"] <= b
           and abs(min(d["span"]) - ev["box"][k]) <= m and abs(max(d["span"]) - ev["box"][k + 2]) <= m]
    return max([q for q in got + [ev["wh"[k]]] if 2 < v - q <= 30], default=v)


def _keep_first(sheet, it, ev, h, door, shut):
    """둘째 네모로 바꾸기 전에: 첫 읽기가 맞는 자리인가(그렇다면 까닭, 아니면 None)"""
    x0, y0, x1, y1 = ev["box"]
    m = 20 / ev["scale"]
    same = [q for q in ev["rects"] if abs(q["w"] - it.width) <= 12 and abs(q["h"] - it.height) <= 12]
    # 네 모서리 바(75·100)의 가운데나 안쪽에서 잰 네모: 첫 읽기가 사방으로 똑같이 조금(한쪽 110mm 안) 크고 그 자리에도 창틀 바깥선이 있으면 첫 읽기
    lim, near = 110 / ev["scale"], 60 / ev["scale"]
    ring = lambda cs, v, p, q: [c for c in cs if abs(c[2] - v) <= 5 and 0 < p - c[0] <= lim and 0 < c[1] - q <= lim and abs((p - c[0]) - (c[1] - q)) <= near / 4]
    for a in ring(ev["hs"], it.width, x0, x1):
        for c in ring(ev["vs"], it.height, y0, y1):
            if min(ev["V"].cover(a[0], c[0], c[1], near), ev["V"].cover(a[1], c[0], c[1], near), ev["H"].cover(c[0], a[0], a[1], near), ev["H"].cover(c[1], a[0], a[1], near)) >= .8 \
                    and (any(q[0] <= a[0] + near / 4 and q[1] <= c[0] and q[2] >= c[1] for q in ev["V"].at(a[0], near))
                         or any(q <= c[0] + near / 4 and u >= c[1] - near / 4 for q, u in ev["V"]._runs(a[0], near / 4))):      # 이어 붙이면 한 줄
                return "모서리 바"
    if ev["h"] > it.height + 30 and abs(ev["w"] - it.width) <= 30:
        for q in same:
            a = q["box"]
            if abs(a[1] - y0) <= m and q["grade"] == 2 and q["eh"] == 4 and ev["n"][1] >= 2:      # 창틀은 위에서 닫혔고, 늘어난 아래 구간까지 잰 한 치수가 없다
                low = (x0, a[3], x1, y1)
                if min(ev["V"].cover(x, a[3], y1, m / 2) for x in (x0, x1)) < .8 or _bare(sheet, ev, low):
                    return "창틀 밑 띄운 구간"
            if shut and abs(a[3] - y1) <= m and _bare(sheet, ev, (x0, y0, x1, a[1])):
                return "셔터 상자"
    if door and ev["w"] < it.width - 30 and abs(ev["h"] - it.height) <= 330:
        # 미닫이문: 문짝 하나와 옆 벽 속 자리를 함께 잰 폭. 그 폭의 네모도 네 변이 그려져 있으면 첫 읽기 그대로
        if same:
            return "문짝 하나"
        l, t, r, b = it.region
        for d in ev["hs"]:
            if abs(d[2] - it.width) <= 5 and d[0] < x1 and d[1] > x0 and (d[0] < l - m or d[1] > r + m) and max(l - d[0], d[1] - r) < it.width / ev["scale"]:
                got = read(sheet, (min(l, d[0]), t, max(r, d[1]), b), h, door, shut=shut)
                if got and any(abs(q["w"] - it.width) <= 12 and abs(q["h"] - it.height) <= 12 for q in got["rects"]):
                    return "문짝 하나"
    return None


def _on_floor(H, x0, x1, y0, y1, s):
    """바닥선에 앉은 창: 윗변은 창틀 가로선이 두 모서리에서 끝나고, 아랫변(바닥선) 바로 위(120mm 안)에 안쪽 창틀 가로선들이 폭의 70% 이상 그려져 있다"""
    t, m = 6 / s, 120 / s
    if not (H.ends(y0, x0, max(t, (y1 - y0) * .002), max(t, (x1 - x0) * .002)) and H.ends(y0, x1, max(t, (y1 - y0) * .002), max(t, (x1 - x0) * .002))):
        return False
    c, e = 0.0, x0
    for a, b in sorted((q[1], q[2]) for q in H.at(y1 - m / 2, m / 2 - t / 2) if q[1] >= x0 - t and q[2] <= x1 + t):
        if b > e:
            c += b - max(a, e)
            e = b
    return c >= .7 * (x1 - x0)


def _span_y(sheet, it, items):
    """부호에서 그림이 있는 쪽으로 다음 부호 줄까지의 세로 범위(같은 가로 구간). 부호 상자나 방향을 모르면 None"""
    tb, rg, lay = getattr(it, "tag_box", None), it.region, getattr(it, "layout", None)
    if not tb or lay not in ("above", "below"):
        return None
    lo, hi = _y_range(sheet)
    for o in items:
        q = getattr(o, "tag_box", None)
        if o is it or not q or getattr(o, "region_sheet", None) is not sheet or q[2] < rg[0] or q[0] > rg[2]:
            continue
        if lay == "above" and q[3] <= tb[1]:
            lo = max(lo, q[3])
        if lay == "below" and q[1] >= tb[3]:
            hi = min(hi, q[1])
    return (lo, tb[1]) if lay == "above" else (tb[3], hi)


def read_wide(sheet, it, items, h, door=False):
    """칸을 잘못 자른 자리: 가로 구간은 그대로 두고 세로는 다음 부호 줄까지 넓혀 읽는다. 세로 치수가 칸 안에 없으면 같은 줄의 치수(여러 부호가 같이 쓰는 전체 높이)도 쓴다"""
    y = _span_y(sheet, it, items)
    if not y or y[1] - y[0] < 2 * h:
        return None
    l, _, r, _ = it.region
    reg = (l, y[0], r, y[1])
    ins = [d for d in sheet.dims if d["val"] >= 1 and d["span"][1] - d["span"][0] > 1e-6]
    hd = [d for d in ins if d["o"] == "h" and y[0] - h <= d["ty"] <= y[1] + h and l - h <= d["span"][0] and d["span"][1] <= r + h]
    vd = [d for d in ins if d["o"] == "v" and y[0] - h <= d["span"][0] and d["span"][1] <= y[1] + h]
    got = None
    own = [d for d in vd if l - h <= d["tx"] <= r + h]
    # 자기 칸에 세로 치수가 있으면 그것만(옆 칸 그림을 베껴 그린 것은 치수 글이 맞다: AD현장 SD-1 그림 2,400 / 글 2,200)
    for v in (own, [] if own or it.height else vd):
        if hd and v:
            got = read(sheet, reg, h, door, hd + v, shut=_is_shutter(sheet, it))
            if got and got["grade"] == 2:
                got["wide"] = reg
                return got
    return None


NO_SIZE = re.compile(r"VAR|가변|참조|N\.?T\.?S|현장\s*실측", re.I)


def measured(sheet, region, h, door=False):
    """가로 치수가 하나도 없는 칸: 세로 치수(축척을 준다)에 위·아래 변이 맞는 닫힌 네모가 한 자리에만 있으면 그 폭을 선에서 잰다. (폭, 높이) 또는 None"""
    l, t, r, b = region
    ds = _near_dims(sheet, region, h)
    if not ds or any(d["o"] == "h" for d in ds) or any(l <= q.cx <= r and t <= q.cy <= b and NO_SIZE.search(q.text or "") for q in sheet.texts):
        return None
    ks = [d["val"] / (d["span"][1] - d["span"][0]) for d in ds]
    s = statistics.median(ks)
    if not s > 0 or any(abs(k - s) > .01 * s for k in ks):          # 치수끼리 축척이 다르면(베껴 그린 그림) 잴 수 없다
        return None
    e = 6 / s
    V0, H0 = _sheet_lines(sheet)
    V = _Idx([q for q in V0.L if l < q[0] < r and q[2] >= t and q[1] <= b])
    H = _Idx([q for q in H0.L if t - h <= q[0] <= b + h and q[2] >= l and q[1] <= r])
    R = []
    for y0, y1, q, k in _chains(ds, e):
        if q < MIN:
            continue
        xs = []
        for x in V.k:
            if (not xs or x - xs[-1] > e) and V.cover(x, y0, y1, e) >= .95 and V.ends(x, y0, e, e) and V.ends(x, y1, e, e):
                xs.append(x)
        for i, x0 in enumerate(xs):
            for x1 in xs[i + 1:]:
                if (x1 - x0) * s >= MIN and all(H.cover(y, x0, x1, e) >= .95 and (door and y == y1 or H.ends(y, x0, e, e) and H.ends(y, x1, e, e)) for y in (y0, y1)):
                    R.append((x0, y0, x1, y1, q))
    if not R:
        return None
    a = max(R, key=lambda c: (c[2] - c[0]) * (c[3] - c[1]))
    if any(c[0] < a[0] - e or c[1] < a[1] - e or c[2] > a[2] + e or c[3] > a[3] + e for c in R):       # 네모가 여러 자리에 있음
        return None
    w = (a[2] - a[0]) * s
    return (int(round(w)), int(round(a[4]))) if abs(w - 5 * round(w / 5)) <= 1.5 else None


def _left_over(ev, big, small):
    """big 네모에서 small 네모를 뺀 자리에 창틀로 보이는 선(두 네모의 변·모서리를 지나쳐 뻗는 기준선이 아닌 것)이 있는가"""
    x0, y0, x1, y1 = big
    a0, b0, a1, b1 = small
    tol = max(20 / ev["scale"], 0.004 * max(x1 - x0, y1 - y0))
    need = 100 / ev["scale"]
    for idx, vert in ((ev["V"], True), (ev["H"], False)):
        lo, hi, l2, h2 = (y0, y1, b0, b1) if vert else (x0, x1, a0, a1)
        c0, c1, d0, d1 = (x0, x1, a0, a1) if vert else (y0, y1, b0, b1)
        for p, s, e in idx.L:
            if e - s < need or any(abs(p - q) <= tol for q in (c0, c1, d0, d1)) or not c0 < p < c1 or s < lo - tol or e > hi + tol:
                continue                           # 변과 같은 줄이거나 네모 밖까지 뻗은 기준선
            out = e - s if not d0 - tol <= p <= d1 + tol else (e - s) - max(0.0, min(e, h2) - max(s, l2))
            if out >= need and out >= .6 * (e - s):
                return True
    return False


def _split_dims(ev, w):
    """첫 읽기 폭 w 가 재는 자리에서 둘째 네모 밖에 있는 낱개 가로 치수(300mm 이상)의 수"""
    x0, _, x1, _ = ev["box"]
    e, best = 6 / ev["scale"], 0
    for a in ev["hs"]:
        if abs(a[2] - w) <= 5 and a[0] <= x0 + e and a[1] >= x1 - e:
            best = max(best, len({(round(c[0] / e), round(c[1] / e)) for c in ev["hs"] if c[3] == 1 and c[2] >= 300 and a[0] - e <= c[0] and c[1] <= a[1] + e
                                  and (c[1] <= x0 + e or c[0] >= x1 - e) and c[2] < .5 * w}))
    return best


def offset_ends(sheet, ev, w):
    """첫 읽기 폭 w 의 양 끝에 있는 '축선·벽에서 창까지 띄운 거리'(창틀이 없는 끝 구간). (남은 폭, 뺀 값들) 또는 None.
    끝 구간 바깥 끝에는 그림 위·아래로 지나쳐 뻗는 선(축선·치수 보조선)만 있거나 아무 선도 없고, 안쪽 끝에는 창틀 세로선이 있으며,
    구간 안에 세로선·사선·글이 없을 때만"""
    s, V = ev["scale"], ev["V"]
    m = 20 / s
    vs = [d for d in ev["vs"] if d[3] == 1]
    if not vs:
        return None
    y0, y1 = min(c[0] for c in vs), max(c[1] for c in vs)
    own = lambda q, t=m: q[1] >= y0 - t and q[2] <= y1 + t and q[2] - q[1] >= .15 * (y1 - y0)       # 그림 안에서 끝나는 세로선 = 창틀
    for a, b, v, k in ev["hs"]:
        if abs(v - w) > 5:
            continue
        one = [(d["span"][0], d["span"][1], d.get("disp") or d["val"]) for d in _near_dims(sheet, ev["region"], 0) if d["o"] == "h" and d["span"][1] - d["span"][0] < .3 * (b - a)]
        cut, lo, hi = [], a, b
        for end, inner in ((a, [c for c in one if abs(c[0] - a) <= m]), (b, [c for c in one if abs(c[1] - b) <= m])):
            for c in sorted(inner, key=lambda c: c[1] - c[0]):
                x = c[1] if end == a else c[0]
                p, q = min(end, x), max(end, x)
                if any(own(g, 5 * m) for g in V.at(end, m)) or not any(own(g) for g in V.at(x, m)):       # 문틀을 바닥 밑으로 조금 더 그린 것도 창틀로
                    continue
                if any(g[2] > y0 + m and g[1] < y1 - m and own(g) for g in V.L if p + m < g[0] < q - m):
                    continue
                if any(p < t.cx < q and y0 < t.cy < y1 and not re.fullmatch(r"[\d,.\s]+|[XY]\d+.*|.*F\.?\s?L\.?.*|", (t.text or "").strip()) for t in sheet.texts):
                    continue
                if any(min(max(g[0], g[2]), q) - max(min(g[0], g[2]), p) > .3 * (q - p) and min(g[1], g[3]) < y1 - m and max(g[1], g[3]) > y0 + m
                       and abs(g[0] - g[2]) > m and abs(g[1] - g[3]) > m for g in sheet.segments):
                    continue
                cut.append(int(round(c[2])))
                lo, hi = (x, hi) if end == a else (lo, x)
                break
        if not cut:
            return None
        left = [c for c in ev["hs"] if abs(c[0] - lo) <= m and abs(c[1] - hi) <= m]
        return (int(round(left[0][2])), cut) if left and abs(left[0][2] - (w - sum(cut))) <= 5 else None
    return None


def _next_cell(ev):
    """둘째 네모와 300mm 넘게 떨어진 나머지 그림이 모두 칸 끝에 걸려 잘려 있는가(옆 칸의 그림)"""
    if not ev.get("region"):
        return False
    l, _, r, _ = ev["region"]
    x0, y0, x1, y1 = ev["box"]
    g, t = 300 / ev["scale"], 20 / ev["scale"]
    far = [q for q in ev["H"].L if y0 - t <= q[0] <= y1 + t and q[2] - q[1] >= g / 3 and (q[1] >= x1 + g or q[2] <= x0 - g)]
    near = [q for q in ev["H"].L if y0 + t < q[0] < y1 - t and (x1 + t < q[1] < x1 + g or x0 - g < q[2] < x0 - t)]
    cut = [q for q in far if q[1] < r < q[2] or q[1] < l < q[2]]
    lc, rc = max((c[2] for c in cut if c[1] < l), default=None), min((c[1] for c in cut if c[2] > r), default=None)      # 왼쪽·오른쪽 칸 끝에서 잘린 것
    return bool(cut) and not near and all(rc is not None and q[2] >= rc - t if q[1] > x1 else lc is not None and q[1] <= lc + t for q in far)


def judge(ev, w, h):
    """첫 읽기 (w, h) 와 견준 결과: '같음' / '근소' / '일부' / '채움' / '바꿈' / '표시' / None(둘째 읽기가 확실하지 않음)"""
    if not ev or ev["grade"] != 2:
        return None
    if ev.get("over") and (w or h) and not ev["over"](w):
        return None
    # 첫 읽기 크기의 네모가 네 모서리에서 끝나게 그려져 있는가
    def drawn():
        m, a = 20 / ev["scale"], ev["box"]
        return any(q["ev"] == 4 and (not w or abs(q["w"] - w) <= 30) and (not h or abs(q["h"] - h) <= 30) and q["box"][0] <= a[0] + m and q["box"][1] <= a[1] + m
                   and q["box"][2] >= a[2] - m and q["box"][3] >= a[3] - m for q in ev["rects"])
    if not w or not h:
        if not (w and abs(ev["w"] - w) > 30) and not (h and abs(ev["h"] - h) > 30):
            return "채움"
        # 읽은 한 변과 다르면, 그 치수가 재는 자리에서 둘째 네모 밖에 창틀 선이 없을 때만 채운다(기준선에서 띄운 치수까지 더한 것)
        x0, y0, x1, y1 = ev["box"]
        big = [(min(a[0], x0), y0, max(a[1], x1), y1) for a in ev["hs"] if w and abs(a[2] - w) <= 5 and a[0] < x1 and a[1] > x0] + \
              [(x0, min(c[0], y0), x1, max(c[1], y1)) for c in ev["vs"] if h and abs(c[2] - h) <= 5 and c[0] < y1 and c[1] > y0]
        return "채움" if big and not any(_left_over(ev, q, ev["box"]) for q in big) and not drawn() else "표시"
    dw, dh = ev["w"] - w, ev["h"] - h
    if abs(dw) <= 30 and abs(dh) <= 30:
        return "같음"
    if -30 <= dw <= 100 and -30 <= dh <= 100:
        return "근소"                              # 모서리 바·틀 두께만큼 큰 것: 첫 읽기를 그대로 쓴다
    near = lambda c, v: abs(c[2] - v) <= 5
    x0, y0, x1, y1 = ev["box"]
    e = 6 / ev["scale"]
    if w <= ev["w"] + 5 and h <= ev["h"] + 5:
        return "바꿈"                              # 첫 읽기가 창틀의 일부만 잰 것
    # 첫 읽기의 네모 자리들(둘째 네모와 겹치는 것)과 둘째 네모를 함께 담는 네모에서, 둘째 네모 밖에 창틀 선이 남아 있는가
    big = [(min(a[0], x0), min(c[0], y0), max(a[1], x1), max(c[1], y1)) for a in ev["hs"] if near(a, w) for c in ev["vs"] if near(c, h)
           if a[0] < x1 - e and a[1] > x0 + e and c[0] <= y1 + e and c[1] >= y0 - e]
    if big and not any(_left_over(ev, q, ev["box"]) for q in big):
        return "바꿈"
    g = 300 / ev["scale"]
    if _next_cell(ev) and abs(w - 2 * ev["w"]) > 5 and any(abs(ev["w"] + a[2] - w) <= 5 for a in ev["hs"] if a[0] >= x1 + g or a[1] <= x0 - g):
        return "바꿈"                              # 이어지지 않는 옆 칸 그림의 치수를 더한 것
    # 창틀 선이 더 남아 있고 첫 읽기의 네모도 네 변이 그려져 있으면 둘째는 그 안의 한 짝: 말없이 첫 읽기 그대로
    return "일부" if any(q["ev"] == 4 and abs(q["w"] - w) <= 30 and abs(q["h"] - h) <= 30 for q in ev["rects"]) else "표시"


def outlined(ev, w, h):
    """둘째 네모가 읽은 크기의 안쪽 부분 틀(높이는 그대로, 폭만 좁음)이고, 읽은 크기의 네 변에도 모서리에서 끝나는 창틀 선이 있는가"""
    if not w or not h or ev.get("grade") != 2:
        return False
    s, V, H = ev["scale"], ev["V"], ev["H"]
    m = 40 / s
    x0, y0, x1, y1 = ev["box"]
    for a, b, v, _ in ev["hs"]:
        if abs(v - w) > 12 or v <= ev["w"] + 30 or a > x0 + m or b < x1 - m:
            continue
        for c, d, q, _ in ev["vs"]:
            if abs(q - h) > 12 or abs(c - y0) > m or abs(d - y1) > m:
                continue
            tw, th = max(6 / s, (b - a) * .002), max(6 / s, (d - c) * .002)
            if all(V.cover(x, c, d, tw) >= .9 and (V.ends(x, c, tw, th) or V.ends(x, d, tw, th)) for x in (a, b)) \
                    and all(H.cover(y, a, b, th) >= .9 and (H.ends(y, a, th, tw) or H.ends(y, b, th, tw)) for y in (c, d)):
                return True
    return False


def notched(sheet, ev, w, h):
    """읽은 크기 네모의 모서리에 선이 하나도 없는 큰 빈 자리(폭 1,500·높이 2,000 이상)가 있으면 그 (폭, 높이) 목록: 층마다 폭이 다른 계단 모양"""
    s = ev["scale"]
    m = 100 / s
    mid = [(ev["region"][0] + ev["region"][2]) / 2, (ev["region"][1] + ev["region"][3]) / 2]
    xs = [c for c in ev["hs"] if abs(c[2] - w) <= 5]
    ys = [c for c in ev["vs"] if abs(c[2] - h) <= 5]
    if not xs or not ys:
        return []
    x0, x1 = min(xs, key=lambda c: abs((c[0] + c[1]) / 2 - mid[0]))[:2]
    y0, y1 = min(ys, key=lambda c: abs((c[0] + c[1]) / 2 - mid[1]))[:2]
    segs, edge = [], []                        # 네모 안에서 끝나는 선만(축선·층선은 네모 밖까지 뻗는다). edge: 네모 변 위의 선
    for g in sheet.segments:
        a, b, c, d = min(g[0], g[2]), max(g[0], g[2]), min(g[1], g[3]), max(g[1], g[3])
        if x0 - m < a and b < x1 + m and y0 - m < c and d < y1 + m:
            (segs if b > x0 + m and a < x1 - m and d > y0 + m and c < y1 - m else edge).append((a, b, c, d))
    got = []
    for right in (False, True):
        for low in (False, True):
            pts = sorted((x1 - b if right else a - x0, y1 - d if low else c - y0) for a, b, c, d in segs)
            best, free = None, y1 - y0
            for dx, dy in pts + [(x1 - x0, 0)]:
                p, q = max(dx, 0) * s, max(free, 0) * s
                if p >= 1500 and q >= 2000 and (not best or p * q > best[0] * best[1]):
                    # 빈 자리의 바깥 두 변에 선이 없어야 창틀 밖(창틀 안의 큰 유리 칸은 바깥 변이 그려져 있다)
                    u, v = sorted((x1 if right else x0, (x1 - p / s) if right else (x0 + p / s))), sorted((y1 if low else y0, (y1 - q / s) if low else (y0 + q / s)))
                    ye, xe = y1 if low else y0, x1 if right else x0
                    on_y = sum(max(0, min(g[1], u[1]) - max(g[0], u[0])) for g in edge if abs(g[2] - ye) <= m and abs(g[3] - ye) <= m)
                    on_x = sum(max(0, min(g[3], v[1]) - max(g[2], v[0])) for g in edge if abs(g[0] - xe) <= m and abs(g[1] - xe) <= m)
                    if on_y < .2 * p / s and on_x < .2 * q / s:
                        best = (p, q)
                free = min(free, dy)
            if best:
                got.append((int(round(best[0])), int(round(best[1]))))
    return got


def blank_bands(sheet, ev):
    """창틀 네모를 가로지르는 '창틀 없는 띠': 세로 치수 하나가 재는 구간 안에 선·글이 하나도 없고(네모 밖까지 뻗은 기준선은 빼고) 위·아래에 온폭 가로 창틀이 있다.
    반환: 남은 조각 높이 목록(위에서 아래로) 또는 None. 산출기준 3절: 창틀이 없는 구간은 넣지 않는다"""
    x0, y0, x1, y1 = ev["box"]
    s = ev["scale"]
    m, mx = 30 / s, 0.01 * (x1 - x0)
    V, H, gaps = ev["V"], ev["H"], []
    vin = [q for q in V.L if x0 + mx < q[0] < x1 - mx and q[1] >= y0 - m and q[2] <= y1 + m]
    side = [q for q in V.L if min(abs(q[0] - x0), abs(q[0] - x1)) <= m and q[1] >= y0 - m and q[2] <= y1 + m]
    for a, b, v, k in ev["vs"]:
        if k != 1 or a < y0 + m or b > y1 - m:
            continue
        # 옆으로 긴 띠창에서 세로 창틀이 여럿인데 그 구간에만 없거나, 양옆 창틀 세로선도 그 구간에서 끊겨 있을 때만(유리 한 칸을 빈 띠로 보지 않게)
        if not (ev["w"] >= 4 * ev["h"] and len(vin) >= 6 or len(side) >= 4 and not any(min(q[2], b) - max(q[1], a) > m for q in side)):
            continue
        if min(H.cover(a, x0, x1, m / 3), H.cover(b, x0, x1, m / 3)) < .8:
            continue
        lo, hi = a + m, b - m
        if any(q[1] < hi and q[2] > lo for q in vin) or any(lo < q[0] < hi and q[2] > x0 + mx and q[1] < x1 - mx for q in H.L):
            continue
        if any(x0 < t.cx < x1 and lo < t.cy < hi for t in sheet.texts):
            continue
        if any(min(g[0], g[2]) < x1 - mx and max(g[0], g[2]) > x0 + mx and min(g[1], g[3]) < hi and max(g[1], g[3]) > lo and abs(g[0] - g[2]) > 1e-6 and abs(g[1] - g[3]) > 1e-6 for g in sheet.segments):
            continue
        gaps.append((a, b, v))
    if not gaps:
        return None
    gaps.sort()
    left = ev["h"] - sum(int(round(g[2])) for g in gaps)
    edges, out = [y0] + [v for g in gaps for v in g[:2]] + [y1], []
    for a, b in zip(edges[::2], edges[1::2]):
        one = [c for c in ev["vs"] if abs(c[0] - a) <= m and abs(c[1] - b) <= m]
        if not one:
            return None
        out.append(int(round(min(one, key=lambda c: c[3])[2])))
    return out if sum(out) == left and all(v >= MIN for v in out) else None


def arched(sheet, ev):
    """머리가 둥근 창·문: 확실한 네모의 위 두 모서리를 잇는 호가 있고, 호의 꼭대기에서 네모 아랫변까지 재는 세로 치수가 있으면 그 치수가 높이. 없으면 None"""
    x0, y0, x1, y1 = ev["box"]
    m = 40 / ev["scale"]
    tops = []
    for cx, cy, r, a0, a1, am in getattr(sheet, "arcs", None) or ():
        if not (x0 - m < cx < x1 + m) or r < (x1 - x0) / 2 - m:
            continue
        pt = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in (a0, a1, am)]
        e = sorted(pt[:2])
        if abs(e[0][0] - x0) > m or abs(e[1][0] - x1) > m or any(abs(q[1] - y0) > m for q in e) or pt[2][1] > y0 - m:
            continue
        got = [c for c in ev["vs"] if abs(c[0] - pt[2][1]) <= m and abs(c[1] - y1) <= m]
        if got:
            tops.append(int(round(min(got, key=lambda c: c[3])[2])))
    return max(tops, default=None)


def _borrowed(sheet, it, ev, o, seen):
    """읽은 폭(o='h')·높이(o='v')의 치수가 다른 부호 창틀의 것인가: 이 칸에서 그 값의 치수가 모두 다른 부호의 창틀 양 끝에 꼭 맞고, 이 부호 창틀과는 안 맞는다"""
    l, t, r, b = it.region
    val, i = (it.width, 0) if o == "h" else (it.height, 1)
    ds = [d for d in sheet.dims if d["o"] == o and abs(d["val"] - val) <= 1 and l <= d["tx"] <= r and t <= d["ty"] <= b]
    m = 30 / ev["scale"]
    fits = lambda d, box: abs(min(d["span"]) - box[i]) <= m and abs(max(d["span"]) - box[i + 2]) <= m
    return bool(ds) and all(not fits(d, ev["box"]) and any(x is not it and x.code != it.code and x.frame_check == "같음" and (x.width if o == "h" else x.height)
                                                             and abs((x.width if o == "h" else x.height) - val) <= 1 and fits(d, e["box"]) for x, e in seen) for d in ds)


def _undo_figure(it, region=True):
    """채운 크기를 되돌릴 때 같이 바꾼 조각(과 칸)도 앞으로"""
    was = getattr(it, "frame_was", None)
    if was:
        if region:
            it.region = was[0]
        if was[1] is None:
            it.__dict__.pop("b68_pieces", None)
        else:
            it.b68_pieces = was[1]


def apply(sheet, items, door_re, measure=False, trim=False, arch=False, inner=False, own=False, pitch=False):
    if not getattr(sheet, "dims", None) or not sheet.texts:
        return
    seen = []
    _apply(sheet, items, door_re, measure, trim, arch, seen, pitch)
    th = statistics.median([t.y1 - t.y0 for t in sheet.texts])
    for it in items:
        if getattr(it, "side_lost", False) and getattr(it, "region_sheet", None) is sheet and it.width and it.frame_check is None:
            l, t, r, b = it.region
            if any(d["o"] == "h" and abs(d["val"] - it.width) <= 1 and l <= d["tx"] <= r and t <= d["ty"] <= b and (d["span"][0] < l - th or d["span"][1] > r + th) for d in sheet.dims):
                it.notes.append(f"그림 줄에 칸막이가 없는 표: 폭 치수 {it.width:,} 이 부호 간격으로 정한 칸을 넘어감(옆 부호 그림이 아닌지 확인)")
    def away(x, box):                      # 부호에서 그림 쪽으로 이 네모까지의 거리. 그림 쪽이 아니거나 모르면 무한대
        q, lay = getattr(x, "tag_box", None), getattr(x, "layout", None)
        v = (q[1] - box[3] if lay == "above" else box[1] - q[3]) if q and lay in ("above", "below") else float("inf")
        return v if v >= -2 * th_ else float("inf")
    th_ = statistics.median([t.y1 - t.y0 for t in sheet.texts])
    lays = [getattr(x, "layout", None) for x in items if getattr(x, "region_sheet", None) is sheet]
    side_ = max(("above", "below"), key=lays.count)          # 이 장에서 그림이 놓인 쪽
    for it, ev in seen:                    # 다른 줄 부호의 그림으로 빈 크기를 채운 것(칸이 여러 줄에 걸친 부호): 같은 네모를 더 가까이 둔 부호가 있으면 되돌린다
        if it.frame_check != "채움" or not getattr(it, "frame_from", None):
            continue
        m = 20 / ev["scale"]
        own_ = [x for x, e in seen if x is not it and x.code != it.code and e.get("box") and all(abs(p - q) <= m for p, q in zip(e["box"], ev["box"]))
                and (away(x, ev["box"]) < away(it, ev["box"]) - 4 * th_ or getattr(x, "layout", None) == side_ != getattr(it, "layout", None) and away(x, ev["box"]) < float("inf"))]
        if own_:
            was = [int(v.replace(",", "")) if v != "-" else None for v in it.frame_from.split("×")]
            it.width, it.height = was
            _undo_figure(it)
            it.frame_check = "일부"
            it.notes[:] = [n for n in it.notes if not n.startswith("창틀 네 모서리에 맞는 치수")] + [f"칸 안의 그림은 부호 {own_[0].code} 의 것이라 크기를 채우지 않음"]
    if own:
        from . import pieces
        for it, ev in seen:
            if it.frame_check != "표시" or not it.width or not it.height or not ev.get("box") or pieces.piece_spec(it) or any(WRITTEN.search(n) for n in it.notes):
                continue
            w, h = abs(it.width - ev["w"]) > 30, abs(it.height - ev["h"]) > 30
            if (w or h) and (not w or _borrowed(sheet, it, ev, "h", seen)) and (not h or _borrowed(sheet, it, ev, "v", seen)):
                old = f"{it.width:,}×{it.height:,}"
                it.notes[:] = [n for n in it.notes if not n.startswith(("크기 확인: 창틀 네 모서리", "이어진 가로 치수", "이어진 세로 치수"))]
                it.width, it.height, it.frame_check = ev["w"], ev["h"], "바꿈"
                it.notes.append(f"읽은 {old} 의 치수는 다른 부호 창틀을 잰 것 → 이 부호 창틀 네 모서리에 맞는 {it.width:,}×{it.height:,} 를 씀")
    if inner:
        from . import innerframes
        for it, ev in seen:
            if it.frame_check in ("같음", "바꿈", "채움") and innerframes.apply(sheet, it, ev):
                it.frame_check = "두른선"
            elif it.frame_check == "채움" and any("폭 비움" in n for n in it.notes) and innerframes._torn(ev, ev["box"]):
                was = (it.frame_from or "").split("×")[-1].replace(",", "")
                it.width, it.frame_check = None, "일부"        # 가운데 빈 구간 때문에 비운 폭을 네모 치수로 채우지 않는다
                if was.isdigit():
                    it.height = int(was)                       # 읽은 높이가 있었으면 높이와 칸도 앞으로
                _undo_figure(it, region=was.isdigit())
                it.notes[:] = [n for n in it.notes if not n.startswith("창틀 네 모서리에 맞는 치수")]
    for it in items:
        if getattr(it, "region_sheet", None) is not sheet:
            continue
        # 뒤에서 고치거나 빼는 앞 메모: 바꾼 값에 '그대로 두고' 가 남지 않게, 폭 확정 때 지워지는 말로 맞춤
        it.notes[:] = [n.replace("(폭은 비워 둠)", "(폭 비움)") for n in it.notes]
        if getattr(it, "frame_from", None):
            it.notes[:] = [re.sub(r"→ ([\d,]+) 그대로 두고 확인 필요", lambda m: m.group(0) if int(m.group(1).replace(",", "")) in (it.width, it.height)
                                  else f"→ 앞 읽기 {m.group(1)}(크기는 뒤 글의 값), 확인 필요", n) for n in it.notes]
        # 여러 층 커튼월: 읽은 크기 네모에 창틀 없는 큰 모서리가 있으면 계단 모양 알림
        if it.width and it.height and it.width >= 6000 and it.height >= 12000 and it.region and not door_re.search(it.type or "") \
                and not any("계단" in n or "조각" in n for n in it.notes):
            try:
                ev = read(sheet, it.region, th_, shut=False)
                got = notched(sheet, ev, it.width, it.height) if ev else []
            except Exception:
                got = []
            if got:
                it.notes.append("계단 모양 커튼월일 수 있음: 크기 네모의 모서리에 창틀 선이 없는 자리 " + ", ".join(f"{p:,}×{q:,}" for p, q in got)
                                + " → 일람표 그림에서 층별 폭 확인(질문모음 57)")


def _apply(sheet, items, door_re, measure, trim, arch, seen, pitch=False):
    th = statistics.median([t.y1 - t.y0 for t in sheet.texts])
    for it in items:
        rg = getattr(it, "region", None)
        if not rg or getattr(it, "region_sheet", None) is not sheet or any("돌려 그린" in n for n in it.notes):
            continue
        if any("왼쪽부터 번호 순서로 나눠" in n for n in it.notes):
            continue                 # 한 칸의 그림을 부호마다 나눠 읽은 것(1,1A): 칸에서 가장 큰 네모는 옆 부호의 그림일 수 있다
        door = bool(door_re.search(it.type or ""))
        shut = _is_shutter(sheet, it)
        ev = read(sheet, rg, th, door, shut=shut)
        if (not ev or ev["grade"] != 2) and not getattr(it, "p1_fig", None):
            ev = read_wide(sheet, it, items, th, door) or read_over(sheet, it, items, th, door) or ev
        if pitch and not getattr(it, "p1_fig", None):
            q = read_pitch(sheet, it, items, th, door) if not ev or ev["grade"] != 2 or _cut_mid(sheet, ev) else None
            if q and (ev is None or ev["grade"] != 2 or _grown(ev, q, it.tag_box)):
                ev = q
        top = arched(sheet, ev) if arch and ev and ev["grade"] == 2 else None
        if top and it.width and abs(it.width - ev["w"]) <= 30 and it.height and abs(it.height - ev["h"]) <= 30 and not any(WRITTEN.search(n) for n in it.notes):
            it.notes[:] = [n for n in it.notes if not n.startswith("창틀 위·아래 끝에 맞는 치수")]
            it.notes.append(f"머리가 둥근 창: 호의 꼭대기까지 잰 높이 {top:,} (곧은 부분 {it.height:,}). 면적은 둥근 모서리를 빼지 않은 네모, 확인")
            it.height, it.frame_check = top, "둥근머리"
            continue
        if (getattr(sheet, "sched_rules", None) or {}).get("높은부분유지") and not door and ev and ev["grade"] == 2 and it.width and abs(it.width - ev["w"]) <= 30 and it.height and abs(it.height - ev["h"]) <= 30 \
                and not any(WRITTEN.search(n) for n in it.notes):
            from .size_v67 import sloped_part
            b = ev["box"]
            up = sloped_part(sheet, [dict(o="v", span=(c[0], c[1]), val=c[2]) for c in ev["vs"]], dict(o="v", span=(b[1], b[3]), val=ev["h"]), b[0], b[2])
            if up and up > it.height:
                it.notes.append(f"윗변이 기운 창틀: 낮은 쪽은 {it.height:,}, 가장 높은 곳까지 잰 {up:,} 를 높이로 씀(면적은 조금 크게 나옴)")
                it.height, it.frame_check = up, "기운윗변"
                continue
        if not it.width and measure and (not ev or ev["grade"] != 2) and not any(KEEP_BLANK.search(n) for n in it.notes):
            got = measured(sheet, rg, th, door)
            if got and (not it.height or abs(got[1] - it.height) <= 5):
                it.notes[:] = [n for n in it.notes if n != "치수 자동인식 실패"]
                it.notes.append(f"폭 치수가 도면에 없음: 그림의 창틀 폭을 세로 치수의 축척으로 잰 값 {got[0]:,} (확인 필요)")
                it.width, it.height = got[0], it.height or got[1]
                it.frame_check = "잼"
                continue
        if ev and ev["grade"] == 2 and not it.width:
            ev = _whole_span(sheet, it, items, ev, th, door, shut)
        how = judge(ev, it.width, it.height)
        inner_part = how == "표시" and outlined(ev, it.width, it.height)          # 읽은 크기의 틀이 그려져 있고 그 안의 부분 틀을 본 것
        if how == "바꿈" and (not ev.get("pitch") and _keep_first(sheet, it, ev, th, door, shut) or _not_this(sheet, ev, it.width, it.height)):
            how = "일부"
        it.frame_check = how
        if ev and ev["grade"] == 2:
            seen.append((it, ev))
        if how in (None, "표시", "일부") and trim and it.width and ev and ev.get("vs") and not any(WRITTEN.search(n) or CUT.search(n) for n in it.notes) \
                and not pieces.piece_spec(it):
            got = offset_ends(sheet, ev, it.width)
            if got:
                it.notes.append(f"폭 {it.width:,} 에서 축선·벽에서 창까지 띄운 거리 {'+'.join(f'{v:,}' for v in got[1])} 를 뺌(그 자리에 창틀 선이 없음) → {got[0]:,}")
                it.width, it.frame_check = got[0], "끝뺌"
                how = judge(ev, it.width, it.height)          # 남은 폭으로 다시 견준다(창대 높이까지 읽은 칸은 여기서 바뀐다)
                if how != "바꿈" or _not_this(sheet, ev, it.width, it.height):
                    continue
                it.frame_check = how
        st = getattr(it, "stepped", None)
        if how == "같음" and st and not st.get("by_dim") and st.get("ys"):
            m, (x0, y0, x1, y1) = 100 / ev["scale"], ev["box"]
            VV, HH = _sheet_lines(sheet)
            t = m / 5
            full = lambda S, at, a, b: _Idx([q for q in S.L if abs(q[0] - at) <= t and q[1] >= a - t and q[2] <= b + t]).cover(at, a, b, t) >= .98      # 네모 밖까지 뻗은 바닥선·벽선은 창틀이 아니다
            ring = all(full(HH, y, x0, x1) for y in (y0, y1)) and all(full(VV, x, y0, y1) for x in (x0, x1))      # 바깥 창틀 네모가 끊김 없이 그려짐: 안쪽 세로살이 짧은 띠도 온 높이다
            over = [(lo / ev["scale"] < y0 - m, hi / ev["scale"] > y1 + m) for lo, hi in st["ys"]]
            whole = [abs(lo / ev["scale"] - y0) <= m and abs(hi / ev["scale"] - y1) <= m for lo, hi in st["ys"]]
            if any(p and q for p, q in over) and all(p and q or f or ring and not p and not q for (p, q), f in zip(over, whole)):      # 높아 보인 띠는 네모난 창틀을 위아래로 지나는 기둥 중심선·치수선: 계단 모양이 아니다
                it.stepped = None
                it.notes[:] = [n for n in it.notes if not n.startswith("계단 모양 커튼월(띠마다")]
        if how == "같음" and not any(WRITTEN.search(n) for n in it.notes):
            # 이어진 치수를 더하다 생긴 1~2mm 우수리(1,199.5+1,200 → 2,399): 도면에 보이는 치수 글의 합으로
            w1, h1 = (b if a != b and abs(a - b) <= 2 and b % 5 == 0 and a % 5 else a for a, b in ((it.width, ev["w"]), (it.height, ev["h"])))
            if (w1, h1) != (it.width, it.height):
                it.notes.append(f"치수 글의 합 {w1:,}×{h1:,} 로 맞춤(잰 길이의 합 {it.width:,}×{it.height:,})")
                it.width, it.height = w1, h1
            # 30mm 안에서 다른데 읽은 값이 여러 치수의 합일 뿐이면(그 값을 적은 치수가 없음) 창틀 폭·높이를 한 번에 잰 치수 가운데 가장 큰 값
            w1, h1 = _one_dim(sheet, it, ev, "h", it.width), _one_dim(sheet, it, ev, "v", it.height)
            if (w1, h1) != (it.width, it.height):
                it.notes.append(f"창틀을 한 치수로 잰 {w1:,}×{h1:,} 를 씀(여러 치수의 합은 {it.width:,}×{it.height:,})")
                it.width, it.height = w1, h1
        if how in (None, "같음", "근소", "일부"):
            continue
        w, h = ev["w"], ev["h"]
        old = f"{format(it.width, ',') if it.width else '-'}×{format(it.height, ',') if it.height else '-'}"
        if any(WRITTEN.search(n) for n in it.notes) and it.width and it.height:
            it.frame_check = "글"
            continue
        if how == "채움" and any(KEEP_BLANK.search(n) for n in it.notes):
            it.frame_check = "비운 까닭 있음"
            continue
        if how == "바꿈" and it.width and _split_dims(ev, it.width) >= 3:
            how = it.frame_check = "표시"          # 뺄 자리에 나눈 치수가 여럿 있음: 창틀 선을 빠뜨리고 그린 창일 수 있다
        if how == "채움":                          # 빈 변만 채운다
            w = it.width if it.width and abs(w - it.width) <= 30 else w
            h = it.height if it.height and abs(h - it.height) <= 30 else h
        if how == "바꿈":                          # 바꾸더라도 30mm 안에서 같은 쪽은 한 치수로 잰 첫 값 그대로
            w = it.width if it.width and abs(w - it.width) <= 30 and _told(sheet, it, "h", it.width) and not _told(sheet, it, "h", w) else w
            h = it.height if it.height and abs(h - it.height) <= 30 and _told(sheet, it, "v", it.height) and not _told(sheet, it, "v", h) else h
        if how == "바꿈":
            grow = w >= (it.width or 0) - 5 and h >= (it.height or 0) - 5
            pc, bands = pieces.piece_spec(it, strict=True), blank_bands(sheet, ev)
            if pc and bands and sorted(q[1] for q in pc["pieces"]) == sorted(bands):
                if all(abs(q[0] - w) <= 30 for q in pc["pieces"]):
                    it.frame_check = "같음"
                    continue                       # 첫 읽기의 조각 규격이 이미 이 그림 그대로
                pc = None                          # 같은 두 조각을 폭만 기준선까지 재어 읽은 것
            if pc or grow and any(CUT.search(n) for n in it.notes):
                how = it.frame_check = "표시"
        if how == "표시" and inner_part:
            it.frame_check = "일부"                 # 읽은 크기의 네 변도 그려져 있음: 말없이 그대로
            continue
        if how == "표시":
            it.notes.append(f"크기 확인: 창틀 네 모서리에 맞는 치수는 {w:,}×{h:,} 인데 {old} 로 읽음(그 밖의 자리에도 선이 있어 바꾸지 않음)")
            continue
        it.notes[:] = [n for n in it.notes if n != "치수 자동인식 실패"]
        it.notes.append(f"창틀 네 모서리에 맞는 치수 {w:,}×{h:,} 를 크기로 씀 (치수만 보고 읽은 값 {old}" + (": 나머지 자리에는 창틀 선이 없음)" if how == "바꿈" else ")"))
        it.width, it.height = w, h
        it.frame_from = old
        it.frame_was = (it.region, getattr(it, "b68_pieces", None))
        bands = blank_bands(sheet, ev)
        if bands:
            it.b68_pieces = {"pieces": [(w, v) for v in bands], "w": w, "h": h, "src": f"일람표 그림에서 창틀이 없는 가로 띠(합 {h - sum(bands):,})를 뺀 조각"}
        if ev.get("wide"):                         # 그림이 칸 밖에 있던 것: 뒤의 유리·조각 읽기가 그 그림을 보게 칸을 넓힌다
            x, y, m = ev["box"], it.region, 4 * th
            it.region = (min(y[0], max(ev["wide"][0], x[0] - m)), min(y[1], max(ev["wide"][1], x[1] - m)), max(y[2], min(ev["wide"][2], x[2] + m)), max(y[3], min(ev["wide"][3], x[3] + m)))
