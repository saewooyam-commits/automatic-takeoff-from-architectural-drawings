"""창호도(일람표) 모양을 입면도에서 찾아 위치와 개수를 센다.

CAD에서는 일람표 입면과 건물 입면이 모두 실제 치수(mm)로 그려지므로,
일람표 칸의 창 그림(외곽 + 멀리언/무창살 + 열림 표시 사선)을 '형판'으로 떼어
입면도 위에 대보고 선이 얼마나 겹치는지(길이 비율)로 판정한다.
좌우 대칭(열림 방향 반대) 형판도 함께 시험한다.
"""
import math
import re
from bisect import bisect_left, bisect_right
from collections import defaultdict
from operator import itemgetter


def _merge(intervals, gap):
    out = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


class SegIndex:
    """선분을 가로/세로/사선으로 나눠 격자 색인."""

    def __init__(self, segments, tol):
        self.tol = tol
        self.h = defaultdict(list)   # key(y) -> [(x0,x1,y)]
        self.v = defaultdict(list)   # key(x) -> [(y0,y1,x)]
        self.d = defaultdict(list)   # key(x,y of first end) -> [(x0,y0,x1,y1)]
        self.hlist = []
        for x0, y0, x1, y1 in segments:
            if abs(y0 - y1) <= tol * 0.5 and abs(x1 - x0) > tol:
                y = (y0 + y1) / 2
                a, b = min(x0, x1), max(x0, x1)
                self.h[round(y / tol)].append((a, b, y))
                self.hlist.append((a, b, y))
            elif abs(x0 - x1) <= tol * 0.5 and abs(y1 - y0) > tol:
                x = (x0 + x1) / 2
                self.v[round(x / tol)].append((min(y0, y1), max(y0, y1), x))
            elif math.hypot(x1 - x0, y1 - y0) > tol * 3:
                for (ax, ay) in ((x0, y0), (x1, y1)):
                    self.d[(round(ax / tol), round(ay / tol))].append((x0, y0, x1, y1))
        # 되풀이 계산 보관(선을 다 넣고 만든 색인만. 빈 색인은 나중에 바로 채워 쓰므로 보관하지 않는다)
        self.near = ({}, {}) if segments else None              # 가로 칸, 세로 칸 (결과 자체는 보관하지 않는다: 재어 보니 더 느렸다)
        self.rows = None                                        # find_in_sheet 용 긴 가로선 목록

    def _cover(self, table, key_val, a, b):
        k = round(key_val / self.tol)
        iv = []
        for kk in (k - 1, k, k + 1):
            for s0, s1, c in table.get(kk, ()):
                if abs(c - key_val) <= self.tol and s1 > a and s0 < b:
                    iv.append((max(s0, a), min(s1, b)))
        return sum(q - p for p, q in _merge(iv, self.tol))

    def _cover_near(self, table, near, key_val, a, b):
        """_cover 와 같은 값·형식. 시작점 순 늘어놓기는 후보를 거르는 데만 쓰고, 합치기·더하기는 _cover 그대로."""
        tol = self.tol
        k = round(key_val / tol)
        e = near.get(k)
        if e is None:
            # (넣은 순서 번호, s0, s1, c). 번호는 칸 k-1, k, k+1, 칸 안은 넣은 순서
            lst = [(n, *t) for n, t in enumerate(t for kk in (k - 1, k, k + 1) for t in table.get(kk, ()))]
            lst.sort(key=itemgetter(1))
            ends, top = [], -math.inf
            for t in lst:
                if t[2] > top:
                    top = t[2]
                ends.append(top)
            e = near[k] = (lst, [t[1] for t in lst], ends)
        lst, starts, ends = e
        hit = []
        for i in range(bisect_right(ends, a), bisect_left(starts, b)):
            t = lst[i]
            if t[2] > a and abs(t[3] - key_val) <= tol:
                hit.append(t)
        if not hit:
            return 0
        if len(hit) == 1:                                   # 하나뿐이면 _cover 의 sum 은 0 + (q - p) (형식까지 같다)
            _, s0, s1, _ = hit[0]
            return 0 + ((b if b < s1 else s1) - (a if a > s0 else s0))
        hit.sort()                                          # _cover 가 모으는 순서로 되돌린다
        iv = [(a if a > s0 else s0, b if b < s1 else s1) for _, s0, s1, _ in hit]      # max(s0, a), min(s1, b)
        return sum(q - p for p, q in _merge(iv, tol))

    def h_cover(self, y, a, b):
        m = self.near
        if m is not None and a <= b:
            try:
                return self._cover_near(self.h, m[0], y, a, b)
            except Exception:
                pass
        return self._cover(self.h, y, a, b)

    def v_cover(self, x, a, b):
        m = self.near
        if m is not None and a <= b:
            try:
                return self._cover_near(self.v, m[1], x, a, b)
            except Exception:
                pass
        return self._cover(self.v, x, a, b)

    def has_diag(self, x0, y0, x1, y1):
        k = (round(x0 / self.tol), round(y0 / self.tol))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for s in self.d.get((k[0] + dx, k[1] + dy), ()):
                    for (p, q) in (((s[0], s[1]), (s[2], s[3])), ((s[2], s[3]), (s[0], s[1]))):
                        if abs(p[0] - x0) <= self.tol * 1.5 and abs(p[1] - y0) <= self.tol * 1.5 and \
                                abs(q[0] - x1) <= self.tol * 1.5 and abs(q[1] - y1) <= self.tol * 1.5:
                            return True
        return False


def make_template(item, tol, origin=None, clip=False):
    """일람표 칸에서 창 그림 형판 추출 → (W, H, [(kind, 상대좌표...)]).
    clip: v70 유리칸바로잡기(derived). 외곽보다 양 끝이 2×tol 안으로만 긴 가로·세로 선은 버리지 않고 외곽에 맞춰 자른다.
    origin 에 빈 list 를 주면 외곽 왼쪽 위 (x0, y0) 를 담아 준다(v40 ① 여유선 치수 확인용)."""
    sh = getattr(item, "region_sheet", None)
    reg = getattr(item, "region", None)
    W, H = item.width, item.height
    if sh is None or reg is None or not W or not H:
        return None
    l, t, r, b = reg
    m = max(tol * 10, (b - t) * 0.04)
    l, t, r, b = l - m, t - m, r + m, b + m
    segs = [s for s in sh.segments if l <= min(s[0], s[2]) and max(s[0], s[2]) <= r and
            t <= min(s[1], s[3]) and max(s[1], s[3]) <= b]
    if not segs:
        return None
    ix = SegIndex(segs, tol)
    # 외곽 찾기: 길이≈W 가로선 + 그 끝에서 길이≈H 세로선
    tw, th = max(tol * 2, W * 0.012), max(tol * 2, H * 0.012)
    best = None
    span = getattr(item, "frame_yspan", None)      # v68 p2: 높이를 창틀 치수로 바꾼 창은 그 치수 범위 안의 외곽만
    for a, b_, y in ix.hlist:
        for (xa, xb) in ((a, b_),):
            if abs((xb - xa) - W) > tw:
                continue
            for y0 in (y, y - H):      # 이 선이 윗변 / 아랫변
                if span and not (span[0] - th <= y0 and y0 + H <= span[1] + th):
                    continue
                lc = ix.v_cover(xa, y0, y0 + H)
                rc = ix.v_cover(xa + W, y0, y0 + H)
                sc = (lc + rc) / (2 * H)
                if sc > 0.7 and (best is None or sc > best[0]):
                    best = (sc, xa, y0)
    if not best:
        return None
    _, x0, y0 = best
    if origin is not None:
        origin[:] = [x0, y0]
    parts = []
    for s in segs:
        sx0, sy0, sx1, sy1 = s
        if not (x0 - tol <= min(sx0, sx1) and max(sx0, sx1) <= x0 + W + tol and
                y0 - tol <= min(sy0, sy1) and max(sy0, sy1) <= y0 + H + tol):
            e = 2 * tol          # 조금 긴 창틀 선만. 바닥선·치수선·기둥 중심선은 더 길게 뻗는다
            flat, up = abs(sy0 - sy1) <= tol * 0.5, abs(sx0 - sx1) <= tol * 0.5
            ex, ey = e if flat else tol, e if up else tol      # 선의 길이 방향으로만 더 봐준다(창 밖 평행선은 받지 않음)
            if not (clip and (flat or up) and
                    x0 - ex <= min(sx0, sx1) and max(sx0, sx1) <= x0 + W + ex and
                    y0 - ey <= min(sy0, sy1) and max(sy0, sy1) <= y0 + H + ey):
                continue
            sx0, sx1 = (min(max(v, x0), x0 + W) for v in (sx0, sx1))
            sy0, sy1 = (min(max(v, y0), y0 + H) for v in (sy0, sy1))
        L = math.hypot(sx1 - sx0, sy1 - sy0)
        if L < min(W, H) * 0.04:
            continue
        if abs(sy0 - sy1) <= tol * 0.5:
            parts.append(("h", (sy0 + sy1) / 2 - y0, min(sx0, sx1) - x0, max(sx0, sx1) - x0))
        elif abs(sx0 - sx1) <= tol * 0.5:
            parts.append(("v", (sx0 + sx1) / 2 - x0, min(sy0, sy1) - y0, max(sy0, sy1) - y0))
        else:
            parts.append(("d", sx0 - x0, sy0 - y0, sx1 - x0, sy1 - y0))
    # 같은 선 중복 제거
    uniq = {}
    for p in parts:
        uniq[tuple(round(v / tol) if isinstance(v, float) else v for v in p)] = p
    return W, H, list(uniq.values())


def _mirror(parts, W):
    out = []
    for p in parts:
        if p[0] == "h":
            out.append(("h", p[1], W - p[3], W - p[2]))
        elif p[0] == "v":
            out.append(("v", W - p[1], p[2], p[3]))
        else:
            out.append(("d", W - p[1], p[2], W - p[3], p[4]))
    return out


# v40 ① 일람표 칸의 바깥 기준선(여유선). O현장 일람표는 창틀 바깥 10mm 에 기준선을 하나 더 긋고 일람표 크기(3,170 × 2,720)를
# 그 기준선 사이로 적는다(치수 10 / 1575 / 1575 / 10). 입면도 창은 창틀 크기(3,150 × 2,700)로 그려져 형판 세로선이 20mm 어긋난다.
# 일람표 칸에 (1) 바깥 상자 안에 네 변 모두 같은 간격 d(5~30mm)로 들어간 안쪽 상자가 그려져 있고 (2) 그 간격이 치수(값 d)로도
# 적혀 있을 때만, 안쪽 상자를 외곽으로 한 형판(W−2d × H−2d)으로도 찾는다. 같은 부호로 센다. 둘 중 하나라도 없으면 형판 그대로.
INSET_FRAME = True
INSET_MIN_MM, INSET_MAX_MM = 5.0, 30.0   # 간격 범위(run.py 치수 규칙의 '30mm 이하 여유치수'와 같은 상한)
INSET_COVER = 0.9                        # 안쪽 상자 네 변이 각각 그 변 길이의 90% 이상 그려져 있어야 함
INSET_SAME = 2.0                         # 네 변 간격의 최댓값 − 최솟값이 이 안(mm)이어야 함
INSET_DIM_TOL = 2.0                      # 치수 시작·끝이 바깥 상자 변·안쪽 상자 변에서 이 안(mm)이어야 함


def find_inset(tpl, tol):
    """형판에 네 변이 거의 같은 간격(최댓값 − 최솟값 ≤ INSET_SAME)으로 들어간 안쪽 상자가 있으면 그 간격(네 변이 0.5mm 안에서 같으면 윗변 값, 아니면 평균), 없으면 None.
    각 변은 실제로 그려진 길이(끊긴 선 사이 빈틈은 넣지 않음)가 그 변 길이의 INSET_COVER 이상이어야 한다."""
    W, H, parts = tpl

    def drawn(kind, pos, a, b):
        iv = [(max(p[2], a), min(p[3], b)) for p in parts
              if p[0] == kind and abs(p[1] - pos) <= 0.5 and p[3] > a and p[2] < b]
        return sum(q - p for p, q in _merge(iv, 0.5))           # 빈틈은 메우지 않는다(0.5mm 이하로 맞닿은 것만 잇기)

    def cands(vals):
        out = []
        for v in sorted(vals):
            if INSET_MIN_MM <= v <= INSET_MAX_MM and (not out or v - out[-1] > 0.5):
                out.append(v)
        return out
    top = cands(p[1] for p in parts if p[0] == "h")
    bot = cands(H - p[1] for p in parts if p[0] == "h")
    lef = cands(p[1] for p in parts if p[0] == "v")
    rig = cands(W - p[1] for p in parts if p[0] == "v")
    best = None
    for dt in top:
        for db in bot:
            for dl in lef:
                for dr in rig:
                    ds = (dt, db, dl, dr)
                    if max(ds) - min(ds) > INSET_SAME:
                        continue
                    xa, xb, ya, yb = dl, W - dr, dt, H - db
                    iw, ih = xb - xa, yb - ya
                    if iw <= 0 or ih <= 0:
                        continue
                    if (drawn("h", dt, xa, xb) >= INSET_COVER * iw and drawn("h", H - db, xa, xb) >= INSET_COVER * iw and
                            drawn("v", dl, ya, yb) >= INSET_COVER * ih and drawn("v", W - dr, ya, yb) >= INSET_COVER * ih):
                        d = dt if max(ds) - min(ds) <= 0.5 else sum(ds) / 4      # 네 변이 사실상 같으면 윗변 값, 아니면 평균
                        if best is None or d < best:
                            best = d
    return best


def inset_dims(item, origin, W, H, d):
    """그 부호의 일람표 칸 범위(item.region) 안에 있고, 그 칸 창의 바깥 변에서 안쪽 변까지(간격 d)를 재는 치수가 있는 변 목록
    ('위'·'아래'·'왼쪽'·'오른쪽'). 옆 칸의 같은 값 치수는 근거로 쓰지 않는다."""
    sh = getattr(item, "region_sheet", None)
    reg = getattr(item, "region", None)
    if sh is None or not origin or not reg:
        return []
    x0, y0 = origin
    l, t, r, b_ = reg
    found = set()
    T = INSET_DIM_TOL
    for dm in getattr(sh, "dims", None) or ():
        try:
            o = dm["o"]
            val = float(dm.get("disp") if dm.get("disp") is not None else dm["val"])
            a, b = sorted(float(v) for v in dm["span"])
            px = float(dm.get("px", dm.get("tx")))
            py = float(dm.get("py", dm.get("ty")))
        except Exception:
            continue
        if abs(val - d) > 1.0 or not (l <= px <= r and t <= py <= b_):
            continue                                              # 값이 다르거나 그 칸 밖(옆 칸)의 치수
        if o == "v":
            if abs(a - y0) <= T and abs(b - (y0 + d)) <= T:
                found.add("위")
            if abs(a - (y0 + H - d)) <= T and abs(b - (y0 + H)) <= T:
                found.add("아래")
        elif o == "h":
            if abs(a - x0) <= T and abs(b - (x0 + d)) <= T:
                found.add("왼쪽")
            if abs(a - (x0 + W - d)) <= T and abs(b - (x0 + W)) <= T:
                found.add("오른쪽")
    return sorted(found)


def inset_template(tpl, d, tol):
    """바깥 기준선을 빼고 안쪽 상자를 외곽으로 옮긴 형판 (W−2d, H−2d, parts)."""
    W, H, parts = tpl
    iw, ih = W - 2 * d, H - 2 * d
    out = {}
    for p in parts:
        if p[0] == "h":
            if p[1] < d - INSET_SAME or p[1] > H - d + INSET_SAME:
                continue                                  # 바깥 기준선
            a, b = max(p[2] - d, 0.0), min(p[3] - d, iw)
            q = ("h", min(max(p[1] - d, 0.0), ih), a, b)
        elif p[0] == "v":
            if p[1] < d - INSET_SAME or p[1] > W - d + INSET_SAME:
                continue
            a, b = max(p[2] - d, 0.0), min(p[3] - d, ih)
            q = ("v", min(max(p[1] - d, 0.0), iw), a, b)
        else:
            q = ("d", p[1] - d, p[2] - d, p[3] - d, p[4] - d)
        if q[0] in "hv" and q[3] - q[2] <= tol:
            continue
        out[tuple(round(v / tol) if isinstance(v, float) else v for v in q)] = q
    return iw, ih, list(out.values())


def _lengths(parts):
    """(선마다 길이, 전체 길이, 가장 큰 상대 좌표). _score 가 더하는 순서 그대로.
    길이가 음수인 선이 있으면 셋째 값이 None(남은 합이 상한이 아니므로 일찍 그만두지 않는다)."""
    out, tot, big = [], 0.0, 0.0
    for p in parts:
        L = p[3] - p[2] if p[0] in "hv" else math.hypot(p[3] - p[1], p[4] - p[2])
        out.append(L)
        tot += L
        big = max(big, *map(abs, p[1:]))
    return out, tot, None if any(L < 0 for L in out) else big


def _score(ix, parts, x0, y0, lens=None, floor=0.0):
    """floor: 남은 선이 다 맞아도 floor 에 못 미치는 것이 확실하면 그만두고 -1.0 (lens = _lengths(parts))."""
    tot = got = 0.0
    if lens and lens[2] is None:
        lens = None
    if lens:
        rest = lens[1]
        low = floor * rest - (abs(rest) * 1e-6 + 1e-6)     # 끝자리 오차 여유
        low -= len(parts) * 8 * math.ulp(max(abs(x0), abs(y0), lens[2], 1.0))     # 겹친 길이는 좌표 끝자리만큼 어긋난다
    for i, p in enumerate(parts):
        if lens:
            if got + rest < low:
                return -1.0
            rest -= lens[0][i]
        if p[0] == "h":
            L = p[3] - p[2]
            tot += L
            got += ix.h_cover(y0 + p[1], x0 + p[2], x0 + p[3])
        elif p[0] == "v":
            L = p[3] - p[2]
            tot += L
            got += ix.v_cover(x0 + p[1], y0 + p[2], y0 + p[3])
        else:
            L = math.hypot(p[3] - p[1], p[4] - p[2])
            tot += L
            if ix.has_diag(x0 + p[1], y0 + p[2], x0 + p[3], y0 + p[4]):
                got += L
    return got / tot if tot else 0.0


def _precision(ix, parts, x0, y0, W, H):
    """입면도에서 이 상자 안에 있는 가로/세로 선 길이 중 형판 선과 겹치는 비율."""
    tix = SegIndex([], ix.tol)
    for p in parts:
        if p[0] == "h":
            tix.h[round((y0 + p[1]) / ix.tol)].append((x0 + p[2], x0 + p[3], y0 + p[1]))
        elif p[0] == "v":
            tix.v[round((x0 + p[1]) / ix.tol)].append((y0 + p[2], y0 + p[3], x0 + p[1]))
    tot = got = 0.0
    m = ix.tol * 2
    for ky in range(round((y0 + m) / ix.tol), round((y0 + H - m) / ix.tol) + 1):
        for a, b, y in ix.h.get(ky, ()):
            a2, b2 = max(a, x0), min(b, x0 + W)
            if b2 - a2 > ix.tol and y0 + m <= y <= y0 + H - m:
                tot += b2 - a2
                got += tix.h_cover(y, a2, b2)
    for kx in range(round((x0 + m) / ix.tol), round((x0 + W - m) / ix.tol) + 1):
        for a, b, x in ix.v.get(kx, ()):
            a2, b2 = max(a, y0), min(b, y0 + H)
            if b2 - a2 > ix.tol and x0 + m <= x <= x0 + W - m:
                tot += b2 - a2
                got += tix.v_cover(x, a2, b2)
    return got / tot if tot else 1.0


def accept(rec, prec, min_score):
    """재현율이 아주 높거나, 재현율·정밀도가 둘 다 충분하면 채택."""
    return rec >= min_score or (rec >= 0.65 and prec >= 0.6)


def find_in_sheet(ix, tpl, min_score=0.8):
    W, H, parts = tpl
    variants = [parts, _mirror(parts, W)]
    tw = max(ix.tol * 2, W * 0.012)
    hits = []
    # 외곽 윗변/아랫변 후보: 길이≈W 가로선 (끊긴 선은 이어 붙여서). 이어 붙인 긴 선과 그 위 세로선은 색인마다 한 번만 만든다
    if ix.rows is None:
        rows = defaultdict(list)
        for a, b, y in ix.hlist:
            rows[round(y / ix.tol)].append((a, b, y))
        runs = []
        for k, lst in rows.items():
            y = sum(v[2] for v in lst) / len(lst)
            for a, b in _merge([(v[0], v[1]) for v in lst], ix.tol):
                runs.append([a, b, y, None])
        ix.rows = runs
    cands = set()
    for run in ix.rows:
        a, b, y, vx = run
        if b - a + tw >= W:
            # 이어진 긴 선 위의 모든 시작점 후보(세로선 위치)를 시도
            if vx is None:
                vx = run[3] = list(dict.fromkeys(
                    x for kk in range(round(a / ix.tol) - 1, round(b / ix.tol) + 2)
                    for s0, s1, x in ix.v.get(kk, ())
                    if a - ix.tol <= x and s0 - ix.tol <= y <= s1 + ix.tol))
            xs = {a}                                       # 넣는 순서가 앞 버전과 같아야 후보 도는 순서가 같다
            end = b - W + tw
            for x in vx:
                if x <= end:
                    xs.add(x)
            for x in xs:
                if x + W <= b + tw:
                    cands.add((round(x, 0), round(y, 0)))
    lens = [_lengths(v) for v in variants]
    for x, y in cands:
        for y0 in (y, y - H):
            # 빠른 거르기: 좌우 세로 외곽선
            if ix.v_cover(x, y0, y0 + H) < H * 0.6 or ix.v_cover(x + W, y0, y0 + H) < H * 0.6:
                continue
            best = None
            for v, ln in zip(variants, lens):
                rec = _score(ix, v, x, y0, ln, 0.6)
                if rec < 0.6:
                    continue
                prec = _precision(ix, v, x, y0, W, H)
                if accept(rec, prec, min_score):
                    sc = (rec + prec) / 2 if rec < min_score else max(rec, (rec + prec) / 2)
                    if best is None or sc > best:
                        best = sc
            if best is not None:
                hits.append((best, x, y0, W, H))
    return hits


def _iou(a, b):
    ax0, ay0, ax1, ay1 = a[1], a[2], a[1] + a[3], a[2] + a[4]
    bx0, by0, bx1, by1 = b[1], b[2], b[1] + b[3], b[2] + b[4]
    iw, ih = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    return inter / min((ax1 - ax0) * (ay1 - ay0), (bx1 - bx0) * (by1 - by0))


class _Result(defaultdict):
    """code -> hits, 그리고 .skipped(건너뛴 입면도 안내)"""
    def __init__(self):
        super().__init__(list)
        self.skipped = []


MAX_SEGS = 80000        # 이보다 선이 많은 입면도는 짧은 선(해칭)을 걸러낸 뒤에도 많으면 건너뜀
TIME_BUDGET_S = 90      # 입면도 한 장당 비교 시간 상한


# v39: 형판이 입면도에서 '그 부호만의 모양'으로 가려지는지(구별력). 찾은 자리·개수는 바꾸지 않고 검산 칸 표시에만 쓴다.
# accept() 는 재현율 0.8 이상이면 정밀도를 보지 않으므로, 안쪽 선이 없는 네모 형판은 같은 크기의 어느 창 외곽에도 맞고,
# 거울상도 같이 시험하므로 좌우 대칭 짝(R현장AW-23/AW-24 등)은 서로 가릴 수 없다(조사 docs/조사_v39_2026-12-01/).
# 아래 문턱값은 표본 33줄로 정한 잠정값이다.
PROFILE_BAND_MM = 150      # 외곽에서 이 거리(짧은 변의 15%가 더 작으면 그 값) 안의 가로·세로선은 창틀 테두리로 본다
PROFILE_DIV_RATIO = 0.25   # 테두리 띠 밖에서 폭(높이)의 25% 이상인 가로(세로)선을 창 나눔선으로 센다(끊어 그린 선은 이어서)
PROFILE_DIAG_RATIO = 0.10  # 짧은 변의 10% 이상인 사선을 열림 표시로 센다
PROFILE_TWIN = 0.95        # 같은 크기 두 형판을 서로 대 보아 양쪽 다 이 재현율 이상이면 같은 그림(짝)으로 본다
PROFILE_TIE = 0.05         # 같은 자리에서 같은 크기 다른 부호 형판 점수가 이만큼 안이면 '가릴 수 없음'(단순 형판 상대는 빼고)


def template_profile(tpl, tol):
    """형판 안쪽 모양: 나눔선(가로·세로 위치 수), 열림 표시 사선 수, 단순 여부(나눔선·사선 모두 없음)."""
    W, H, parts = tpl
    band = min(PROFILE_BAND_MM, 0.15 * min(W, H))
    rows, cols, diag = defaultdict(list), defaultdict(list), 0
    for p in parts:
        if p[0] == "h":
            if band < p[1] < H - band:
                rows[round(p[1] / (2 * tol))].append((p[2], p[3]))
        elif p[0] == "v":
            if band < p[1] < W - band:
                cols[round(p[1] / (2 * tol))].append((p[2], p[3]))
        elif math.hypot(p[3] - p[1], p[4] - p[2]) >= PROFILE_DIAG_RATIO * min(W, H):
            diag += 1

    def ndiv(groups, span):
        # 끊어 그린 선은 같은 줄끼리 이어 붙여 길이를 잰다. 붙어 있는 줄(창틀 두 줄)은 하나로 센다
        keys = sorted(k for k, iv in groups.items() if sum(b - a for a, b in _merge(iv, tol)) >= PROFILE_DIV_RATIO * span)
        n, last = 0, None
        for k in keys:
            if last is None or k - last > 1:
                n += 1
            last = k
        return n
    nh, nv = ndiv(rows, W), ndiv(cols, H)
    return {"div_h": nh, "div_v": nv, "diag": diag, "simple": nh == 0 and nv == 0 and diag == 0}


def _same_size(a, b, tol):
    """(W, H) 두 쌍이 입면도 찾기와 같은 허용(1.2%) 안인가. 큰 쪽 치수로 허용을 잡아 순서와 상관없이 같은 답."""
    return all(abs(a[i] - b[i]) <= max(tol * 2, max(abs(a[i]), abs(b[i])) * 0.012) for i in (0, 1))


def _seg_index_of(tpl, tol):
    segs = []
    for p in tpl[2]:
        segs.append((p[2], p[1], p[3], p[1]) if p[0] == "h" else (p[1], p[2], p[1], p[3]) if p[0] == "v" else (p[1], p[2], p[3], p[4]))
    return SegIndex(segs, tol)


def _fit(ta, ix_b):
    """형판 a 를 형판 b 의 선(색인) 위에 대 본 재현율 (원형, 거울상)."""
    return _score(ix_b, ta[2], 0, 0), _score(ix_b, _mirror(ta[2], ta[0]), 0, 0)


def _twins(tpls, tol):
    """같은 크기이고 서로 대 보아 양쪽 다 재현율 ≥ PROFILE_TWIN 인 부호 짝 → {부호: {상대: '좌우' 또는 '같음'}}.
    '같음' = 거울상 없이도 맞음, '좌우' = 거울상으로만 맞음(좌우 대칭 짝). 짝마다 한 번만 비교한다(부호 순서와 상관없음)."""
    out = defaultdict(dict)
    codes = sorted(tpls)
    ixs = {}
    for i, a in enumerate(codes):
        for b in codes[i + 1:]:
            ta, tb = tpls[a], tpls[b]
            if not _same_size(ta[:2], tb[:2], tol):
                continue
            if a not in ixs:
                ixs[a] = _seg_index_of(ta, tol)
            if b not in ixs:
                ixs[b] = _seg_index_of(tb, tol)
            ab, ba = _fit(ta, ixs[b]), _fit(tb, ixs[a])
            if ab[0] >= PROFILE_TWIN and ba[0] >= PROFILE_TWIN:
                kind = "같음"
            elif ab[1] >= PROFILE_TWIN and ba[1] >= PROFILE_TWIN:
                kind = "좌우"
            else:
                continue
            out[a][b] = kind
            out[b][a] = kind
    return out


def _annotate(items, tpls, tol, lost, shared, unchecked):
    """부호(item)마다 it.elev_profile 을 붙인다(표시용).
    {status: '판정함' 또는 '실패', div_h, div_v, diag, simple, twins: {상대: '좌우'/'같음'},
     tied: [같은 자리에서 점수가 비슷했던 같은 크기 다른 부호], distinct: 구별 가능 여부,
     unchecked: [이 부호의 모양 비교를 못 한 입면도 도곽 번호(선이 너무 많아 생략, 시간 초과)]}.
    한 부호의 계산이 실패해도 그 부호만 status='실패'(distinct 없음)이고 다른 부호는 계속 판정한다."""
    prof = {}
    for c, tp in tpls.items():
        try:
            prof[c] = template_profile(tp, tol)
        except Exception as ex:
            prof[c] = ex
    try:
        twins, twin_err = _twins(tpls, tol), None
    except Exception as ex:
        twins, twin_err = {}, ex
    for it in items:
        c = getattr(it, "code", None)
        if c not in tpls:
            continue
        try:
            if isinstance(prof[c], Exception):
                raise prof[c]
            if twin_err is not None:
                raise twin_err
            pf = dict(prof[c])
            pf["twins"] = dict(twins.get(c, {}))
            # 단순 형판은 어디에나 맞으므로 동점 상대로 치지 않는다(상대 판정이 실패했으면 상대로 친다)
            tied = set(lost.get(c, ())) | set(shared.get(c, ()))
            pf["tied"] = sorted(o for o in tied if not (isinstance(prof.get(o), dict) and prof[o].get("simple")))
            pf["distinct"] = not pf["simple"] and not pf["twins"] and not pf["tied"]
            pf["status"] = "판정함"
        except Exception as ex:
            pf = {"status": "실패", "error": f"{type(ex).__name__}: {str(ex)[:80]}"}
        pf["unchecked"] = sorted(unchecked.get(c, ()))
        try:
            it.elev_profile = pf
        except Exception:
            pass


# v40 ③ 열림 표시 견주기(조사 docs/조사_v40_2026-12-01/조사_입면도검산_개선.md 3절).
# 형판에 열림 사선이 하나도 없는 창(일람표에 전부 고정창으로 그린 칸)이 입면도에서 열림 표시(꼭짓점이 창틀·나눔선 위에 있는 두 사선,
# 삼각형·꺾쇠)가 그려진 창에 맞으면 그 자리는 그 부호의 후보에서 뺀다(Q현장 AW-7, L현장 AW-3·AW-10, G현장 AW-4).
#  - 일람표에 열림 사선을 그리는 사무소에서만 적용한다(문을 뺀 창 형판 중 열림 사선이 있는 것이 OPEN_MIN_TPL 개 이상).
#  - 문은 뺀다: 같은 부호를 양쪽 손잡이로 달고 문 열림 표시를 입면도에만 그리는 일이 있다.
#  - 겹침 정리 뒤에 뺀다: 그 자리를 다른 부호에 넘기지 않는다(그 부호의 후보만 줄고 다른 부호의 찾은 자리는 그대로).
#  - 반대 방향(형판에는 열림 사선이 있는데 입면도 자리에 없음)은 보지 않는다. 입면도에 열림 표시를 안 그리는 사무소가 많다
#    (형판 사선이 입면도 자리에도 있는 비율: R현장두 판 97~99%, L현장중앙 87%, L현장 45%, B현장 42%, N현장 19%, Q현장 8%, M현장·G현장 0%).
OPEN_MARK = True
OPEN_MIN_TPL = 3
OPEN_BEND_DEG = 20         # 두 사선이 꼭짓점에서 이루는 각이 20°~160° 여야 꺾쇠로 본다(한 직선이 끊긴 것 ≈180°, 겹쳐 그린 것 ≈0°는 아님)


def has_open_mark(ix, x, y, W, H, tol):
    """입면도 상자 안에 열림 표시가 있는가: 상자 안에 양 끝이 있는 사선(짧은 변의 10% 이상) 둘이 한 끝(꼭짓점)을 같이 쓰고,
    꼭짓점에서 실제로 꺾이며(두 사선이 꼭짓점에서 뻗는 방향의 각이 OPEN_BEND_DEG~180−OPEN_BEND_DEG),
    그 꼭짓점이 가로·세로선(창틀·나눔선) 위에 있다.
    빠지는 것: 상자 가운데에서 만나는 X 표시(꼭짓점이 선 위에 없음), 한 직선이 나눔선에서 둘로 끊긴 것(꺾이지 않음),
    같은 사선을 겹쳐 두 번 그린 것(같은 방향)."""
    lim = PROFILE_DIAG_RATIO * min(W, H)
    ds = set()
    for k, lst in ix.d.items():
        kx, ky = k[0] * ix.tol, k[1] * ix.tol
        if not (x - 2 * tol <= kx <= x + W + 2 * tol and y - 2 * tol <= ky <= y + H + 2 * tol):
            continue
        for s in lst:
            if (x - tol <= min(s[0], s[2]) and max(s[0], s[2]) <= x + W + tol and
                    y - tol <= min(s[1], s[3]) and max(s[1], s[3]) <= y + H + tol and
                    math.hypot(s[2] - s[0], s[3] - s[1]) >= lim):
                ds.add(s)
    ends = []
    for s in ds:
        ends.append(((s[0], s[1]), (s[2], s[3]), s))      # (이 끝, 다른 끝, 선)
        ends.append(((s[2], s[3]), (s[0], s[1]), s))
    r = tol * 1.5
    lo, hi = math.cos(math.radians(180 - OPEN_BEND_DEG)), math.cos(math.radians(OPEN_BEND_DEG))
    for i in range(len(ends)):
        (px, py), (pfx, pfy), s = ends[i]
        for j in range(i + 1, len(ends)):
            (qx, qy), (qfx, qfy), t = ends[j]
            if t is s or abs(px - qx) > r or abs(py - qy) > r:
                continue
            ax, ay = (px + qx) / 2, (py + qy) / 2
            ux, uy, vx, vy = pfx - ax, pfy - ay, qfx - ax, qfy - ay          # 꼭짓점에서 두 사선이 뻗는 방향
            nu, nv = math.hypot(ux, uy), math.hypot(vx, vy)
            if not nu or not nv:
                continue
            c = (ux * vx + uy * vy) / (nu * nv)
            if not (lo <= c <= hi):
                continue                                                  # 꺾이지 않음(한 직선이 끊김) 또는 같은 방향(겹쳐 그림)
            if ix.h_cover(ay, ax - r, ax + r) > 0 or ix.v_cover(ax, ay - r, ay + r) > 0:
                return True
    return False


def template_has_open_mark(tpl, tol):
    """일람표 형판에 열림 표시(입면도와 같은 판정: 꼭짓점이 선 위에 있는 꺾인 두 사선)가 있는가."""
    return has_open_mark(_seg_index_of(tpl, tol), 0.0, 0.0, tpl[0], tpl[1], tol)


def _open_fixed_codes(items, tpls, tol):
    """열림 표시 견주기를 적용할 부호(형판에 열림 사선이 하나도 없는 창).
    일람표에 열림 표시를 그리는 사무소(문을 뺀 창 형판 중 열림 표시가 있는 것이 OPEN_MIN_TPL 개 이상)가 아니면 빈 집합."""
    doors = {getattr(it, "code", None) for it in items
             if re.search(r"D$|DOOR|^D", getattr(it, "type", "") or "") or getattr(it, "layout", "") == "doorlist"}
    win = {c: tp for c, tp in tpls.items() if c not in doors}
    if sum(1 for tp in win.values() if template_has_open_mark(tp, tol)) < OPEN_MIN_TPL:
        return set()
    return {c for c, tp in win.items() if not template_profile(tp, tol)["diag"]}


# v40 ① 표시용: 같은 폭(1.2%)에 높이만 조금 다른(NEAR_H_RATIO 이내) 다른 창 부호가 있고 칸 나눔(세로선 자리, 사선 수, 가로선이 한 곳에서만 다름)이
# 비슷하면 입면도에서 두 부호는 주로 높이로 갈린다(열림 방향까지 같다는 근거는 없음). 입면도가 높이를 일람표와 다르게 그리면 이름이 바뀌어 붙을 수 있어
# 검산 칸에 '높이 확인 필요' 를 붙인다(O현장 AW-7 1,920 / AW-8 1,720).
NEAR_H_RATIO = 0.15


def _near_height_codes(items, tpls, tol):
    """부호 → [같은 폭·비슷한 높이·같은 나눔 모양의 다른 창 부호] (문 제외)."""
    doors = {getattr(it, "code", None) for it in items
             if re.search(r"D$|DOOR|^D", getattr(it, "type", "") or "") or getattr(it, "layout", "") == "doorlist"}
    win = {c: tp for c, tp in tpls.items() if c not in doors}
    def shape(tp):
        # 나눔 모양: 세로선 x 자리(tol*2 단위), 사선 수. 가로선 자리는 아래 one_cut 에서 견준다
        W, H, parts = tp
        xs = sorted({round(p[1] / (2 * tol)) for p in parts if p[0] == "v"})
        nd = sum(1 for p in parts if p[0] == "d")
        return tuple(xs), nd

    def hlines(tp):
        ys = []
        for y in sorted(p[1] for p in tp[2] if p[0] == "h"):
            if not ys or y - ys[-1] > tol:
                ys.append(y)
        return ys

    def one_cut(ta, tb):
        # 가로선이 한 곳(칸 하나의 높이)에서만 다르다: 위쪽 몇 줄은 위에서 잰 자리가 같고, 나머지 줄은 아래에서 잰 자리가 같다
        ya, yb = hlines(ta), hlines(tb)
        if len(ya) != len(yb):
            return False
        Ha, Hb = ta[1], tb[1]
        for k in range(len(ya) + 1):
            if all(abs(ya[i] - yb[i]) <= tol for i in range(k)) and \
                    all(abs((Ha - ya[i]) - (Hb - yb[i])) <= tol for i in range(k, len(ya))):
                return True
        return False
    prof = {}
    for c, tp in win.items():
        try:
            prof[c] = shape(tp)
        except Exception:
            pass
    out = defaultdict(list)
    cs = sorted(prof)
    for i, a in enumerate(cs):
        for b in cs[i + 1:]:
            Wa, Ha, Wb, Hb = win[a][0], win[a][1], win[b][0], win[b][1]
            if abs(Wa - Wb) > max(tol * 2, max(Wa, Wb) * 0.012):
                continue
            dh = abs(Ha - Hb)
            if dh <= max(tol * 2, max(Ha, Hb) * 0.012) or dh > NEAR_H_RATIO * max(Ha, Hb):
                continue
            if prof[a] != prof[b] or not one_cut(win[a], win[b]):
                continue
            out[a].append(b)
            out[b].append(a)
    return dict(out)


def match_elevations(items, elev_sheets, tol, min_score=0.8, log=None):
    """반환: {code: [(도곽번호, 점수, x, y, W, H)]} (겹치는 후보는 점수 높은 부호 하나만).
    v39: 각 부호(item)에 elev_profile(형판 구별력, 표시용)을 붙인다.
    v40 ③: 열림 사선 없는 창 형판이 입면도의 열림 표시가 있는 창에 맞은 자리는 그 부호에서 뺀다(OPEN_MARK)."""
    import time
    tpls = {}
    insets = {}                    # v40 ① 부호 → (간격 d, 안쪽 상자 형판, 치수가 있는 변)
    for it in items:
        org = []
        tp = make_template(it, tol, org)
        if tp and len(tp[2]) >= 4:
            tpls[it.code] = tp
            if INSET_FRAME:
                try:
                    d = find_inset(tp, tol)
                    sides = inset_dims(it, org, tp[0], tp[1], d) if d else []
                    if d and sides:
                        itp = inset_template(tp, d, tol)
                        if len(itp[2]) >= 4:
                            insets[it.code] = (d, itp, sides)
                except Exception:
                    pass
    open_fixed, open_dropped = set(), defaultdict(set)
    if OPEN_MARK:
        try:
            open_fixed = _open_fixed_codes(items, tpls, tol)
        except Exception as ex:
            if log:
                log(f"주의: 열림 표시 견주기 준비 실패({type(ex).__name__}: {ex}) → 적용 안 함")
            open_fixed = set()
    lost = defaultdict(set)        # 부호 → 같은 자리에서 동점으로 진 상대 부호들 (표시용)
    shared = defaultdict(set)      # 부호 → 같은 자리에서 동점으로 이긴 상대 부호들 (표시용)
    unchecked = defaultdict(set)   # 부호 → 모양 비교를 못 한 입면도 도곽 번호
    result = _Result()
    result_skipped = result.skipped
    min_dim = min([min(W, H) for W, H, _ in tpls.values()] or [300])
    for sh in elev_sheets:
        segs = sh.segments
        if len(segs) > MAX_SEGS:
            # 형판의 가장 짧은 변의 4% 미만인 선(해칭·질감)은 모양 판정에 기여하지 않으므로 제외
            lim = min_dim * 0.04
            segs = [s for s in segs if math.hypot(s[2] - s[0], s[3] - s[1]) >= lim]
            if len(segs) > MAX_SEGS * 2:
                result_skipped.append(f"도곽 {sh.index} {sh.title}: 선 {len(sh.segments):,}개(걸러낸 뒤 {len(segs):,}개)로 너무 많아 모양 비교 생략")
                for code in tpls:
                    unchecked[code].add(sh.index)
                continue
        ix = SegIndex(segs, tol)
        allhits = []
        t0 = time.time()
        timed_out = False
        for code, tp in tpls.items():
            if timed_out or time.time() - t0 > TIME_BUDGET_S:
                timed_out = True
                unchecked[code].add(sh.index)       # 이 도곽에서는 비교하지 못한 부호
                continue
            for h in find_in_sheet(ix, tp, min_score):
                allhits.append(h + (code,))
            if code in insets:
                # 창틀 크기 형판으로 찾은 자리(입면도에 그려진 창틀 위치·크기 그대로). 원래 형판과 같은 자리면 겹침 정리에서 하나만 남는다
                for h in find_in_sheet(ix, insets[code][1], min_score):
                    allhits.append(h + (code,))
        if timed_out:
            result_skipped.append(f"도곽 {sh.index} {sh.title}: {TIME_BUDGET_S}초 초과로 일부 부호만 비교")
        # 큰 창·높은 점수 우선으로 겹침 제거 (작은 창이 큰 창 안의 일부로 잡히는 것 방지)
        allhits.sort(key=lambda h: (-h[0] * 0 - h[3] * h[4] * h[0], -h[0]))
        kept = []
        clashes = []
        for h in allhits:
            clash = [k for k in kept if _iou(h, k) >= 0.5]
            if not clash:
                kept.append(h)
            else:
                clashes.append((h, clash))
        # v40 ③ 겹침 정리 뒤에 뺀다(그 자리는 다른 부호에 안 넘김: 이긴 부호가 빠지면 그 자리는 아무도 세지 않는다)
        dropped = set()
        for h in kept:
            if h[5] in open_fixed and has_open_mark(ix, h[1], h[2], h[3], h[4], tol):
                dropped.add(id(h))
                open_dropped[h[5]].add((sh.index, round(h[1]), round(h[2])))
        # v39 표시용: 겹친 자리마다 같은 크기 다른 부호와 점수가 비슷했는지 모두 본다(작은 창이 큰 창 안에서 잡힌 것은 치지 않음).
        # v40: 열림 표시 때문에 빠진 자리(이긴 쪽이 빠짐)는 아무도 세지 않으므로 동점 기록에도 남기지 않는다(제외 뒤 기준)
        for h, clash in clashes:
            for k in clash:
                if id(k) in dropped:
                    continue
                if k[5] != h[5] and _same_size(h[3:5], k[3:5], tol) and abs(h[0] - k[0]) <= PROFILE_TIE:
                    lost[h[5]].add(k[5])
                    shared[k[5]].add(h[5])
        for h in kept:
            if id(h) in dropped:
                continue
            sc, x, y, W, H, code = h
            result[code].append((sh.index, round(sc, 2), x, y, W, H))
    if log:
        for m in result_skipped:
            log("주의: " + m)
    try:
        _annotate(items, tpls, tol, lost, shared, unchecked)
        try:
            near_h = _near_height_codes(items, tpls, tol)
        except Exception:
            near_h = {}
        for it in items:
            pf = getattr(it, "elev_profile", None)
            if isinstance(pf, dict) and getattr(it, "code", None) in open_dropped:
                pf["open_dropped"] = sorted(open_dropped[it.code])          # 열림 표시가 있어 뺀 자리 (도곽, x, y)
            if isinstance(pf, dict) and pf.get("status") == "판정함" and it.code in near_h:
                pf["near_h"] = near_h[it.code]
            if isinstance(pf, dict) and getattr(it, "code", None) in insets:
                d, itp, sides = insets[it.code]
                # found = 찾은 자리 중 창틀 크기(안쪽 상자) 형판으로 찾은 곳 수 (검산 칸에 '바깥 기준선을 뺀 창틀 크기로 찾음' 표시용)
                nf = sum(1 for h in result.get(it.code, ()) if abs(h[4] - itp[0]) < 1 and abs(h[5] - itp[1]) < 1)
                pf["inset"] = {"d": d, "W": itp[0], "H": itp[1], "dims": sides, "found": nf}
    except Exception as ex:          # 표시용 정보라 실패해도 찾은 결과는 그대로 돌려준다(정보가 없는 부호의 검산 칸은 '미확인')
        if log:
            log(f"주의: 입면도 형판 구별 판정 실패({type(ex).__name__}: {ex}) → 검산 칸은 '형판 구별 여부 미확인'")
    return result, tpls
