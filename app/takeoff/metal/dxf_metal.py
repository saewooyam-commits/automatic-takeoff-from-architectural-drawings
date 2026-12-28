"""DWG/DXF 도면에서 나오는 금속 물량 (1차: 계단 핸드레일).

계단 단면도의 디딤판·챌판 지그재그 선을 찾아 판(flight)마다 높이·경사길이를 재고,
계단실별 총높이 × 경사계수 + 계단참 꺾임 으로 핸드레일 길이를 낸다. 글자(단높이 표기)에 기대지 않으므로
단면에 계단만 그려져 있으면 어느 사무소 도면이든 같은 식으로 읽힌다.

- 도곽 고르기: 제목에 '계단'과 '단면'이 있는 도곽 우선, 없으면 일반 단면도 중 계단 높이가 가장 큰 것(계단을 온전히 자른 단면)
- 한 도곽 안의 계단실 구분: 소제목(…계단실-1 단면…)이 여럿이면 가장 가까운 소제목으로 묶고, 소제목 하나에 절단 위치가 여럿이면 가장 높은 것 하나만
  (같은 계단을 두 방향으로 자른 그림을 두 번 세지 않도록)
- 길이: 계단 윗선(디딤판 코 선)을 아래층 바닥에서 위층 바닥까지 이어 잰 길이 = Σ판 경사길이 + Σ계단참 깊이(계단 옆 가로 치수 사슬에서 읽음).
  rules['계단난간']: 측수(1 편측/2 양측), 꺾임길이_m(계단참 치수를 못 읽었을 때 계단참 1개소당 길이)
"""
import math
import os
from collections import Counter
import re
import statistics
from collections import defaultdict

STAIR_TITLE = re.compile(r"계단")
SECTION_TITLE = re.compile(r"단면")
NOT_SECTION = re.compile(r"대지|배관|오.?우수|단열|상세도-?\d*$")


def stair_chains(segs, riser=(130, 230), tread=(220, 340), tol=3.0):
    """챌판(세로 선) 사이의 계단꼴 이어짐으로 판을 찾는다: 챌판 i 의 위 끝에서 디딤판 폭만큼 옆으로 간 자리에
    다음 챌판 j 의 아래 끝이 있으면 i→j. 디딤판 선이 다른 선에 잘려 있어도 되고, 앞판·뒷판이 겹쳐도 된다.
    반환: [{nV, riser, tread, x:(x0,x1), y:(y0,y1)}]"""
    V = []
    for x0, y0, x1, y1 in segs:
        if abs(x0 - x1) <= tol and riser[0] <= abs(y1 - y0) <= riser[1]:
            V.append((x0, min(y0, y1), max(y0, y1)))
    bybot = defaultdict(list)
    for i, v in enumerate(V):
        bybot[round(v[1] / tol)].append(i)
    adj = defaultdict(list)
    for i, (x, y0, y1) in enumerate(V):
        kk = round(y1 / tol)
        for k in (kk - 1, kk, kk + 1):
            for j in bybot.get(k, []):
                if tread[0] <= abs(V[j][0] - x) <= tread[1] and abs(V[j][1] - y1) <= tol:
                    adj[i].append(j)
                    adj[j].append(i)
    seen, chains = set(), []
    for i in range(len(V)):
        if i in seen:
            continue
        stack, comp = [i], []
        while stack:
            j = stack.pop()
            if j in seen:
                continue
            seen.add(j)
            comp.append(j)
            stack.extend(adj[j])
        if len(comp) >= 3:
            xs = [V[j][0] for j in comp]
            ys = [V[j][1] for j in comp] + [V[j][2] for j in comp]
            rh = statistics.median(V[j][2] - V[j][1] for j in comp)
            xsorted = sorted(set(round(x) for x in xs))
            steps = [b - a for a, b in zip(xsorted, xsorted[1:]) if tread[0] <= b - a <= tread[1]]
            tw = statistics.median(steps) if steps else (tread[0] + tread[1]) / 2
            # 오르는 방향: 챌판 x 가 y 와 함께 커지면 오른쪽으로 오르는 판(+1), 작아지면 왼쪽(-1)
            pts = sorted((V[j][1], V[j][0]) for j in comp)
            d = 1 if pts[-1][1] >= pts[0][1] else -1
            chains.append(dict(nV=len(comp), riser=rh, tread=tw, x=(min(xs), max(xs)), y=(min(ys), max(ys)), dir=d))
    return chains


def _columns(chains, gap=1500):
    """x 범위가 겹치는(또는 gap 안의) 사슬끼리 = 절단 위치 하나의 계단"""
    cols = []
    for c in sorted(chains, key=lambda c: c["x"][0]):
        for col in cols:
            if c["x"][0] <= col["x"][1] + gap and c["x"][1] >= col["x"][0] - gap:
                col["chains"].append(c)
                col["x"] = (min(col["x"][0], c["x"][0]), max(col["x"][1], c["x"][1]))
                break
        else:
            cols.append({"x": c["x"], "chains": [c]})
    return cols


def _bands(chains):
    """같은 높이 띠의 사슬(마감선/구조선, 앞뒤 판)은 판 하나로"""
    out = []
    for c in sorted(chains, key=lambda c: c["y"][0]):
        for b in out:
            ov = min(b["y"][1], c["y"][1]) - max(b["y"][0], c["y"][0])
            if ov > 0.6 * min(b["y"][1] - b["y"][0], c["y"][1] - c["y"][0]):
                b["chains"].append(c)
                b["y"] = (min(b["y"][0], c["y"][0]), max(b["y"][1], c["y"][1]))
                break
        else:
            out.append({"y": c["y"], "chains": [c]})
    return out


def _floor_lines(frame, x0, x1, min_len=4000):
    """계단 x 범위(양옆 3m 여유)에 걸치는 긴 가로선의 y 값들 = 바닥(슬래브) 선 후보"""
    ys = set()
    for a, b, c, d in frame.segments:
        if abs(b - d) <= 2 and abs(c - a) >= min_len and min(a, c) < x1 + 3000 and max(a, c) > x0 - 3000:
            ys.add(round(b))
    return sorted(ys)


def _landing_depths(frame, x0, x1, ymin, ymax, bands=()):
    """계단 옆의 가로 치수 사슬에서 계단참 깊이를 읽는다.
    판(디딤판 전체 길이)에 해당하는 치수 = 계단 x 범위와 절반 이상 겹치는 것, 그 양옆에 맞닿은 치수 = 왼쪽/오른쪽 계단참 깊이.
    bands: 디딤판 띠의 [(x0, x1)]. 계단 위·아래로 벗어난 치수는 어느 띠의 길이와 맞을 때만 판의 치수로 본다(기초 치수를 계단참으로 읽지 않게, v70).
    반환: [(ty, 왼쪽깊이 or None, 오른쪽깊이 or None)] (치수 사슬이 있는 높이마다)"""
    hd = [d for d in frame.dims if d.get("o") == "h" and d.get("span") and d.get("val")
          and x0 - 4000 <= d["tx"] <= x1 + 4000 and ymin - 4000 <= d["ty"] <= ymax + 4000]
    out = []
    for d in hd:
        a, b = d["span"]
        ov = min(b, x1) - max(a, x0)
        if ov < 0.5 * (b - a) or (b - a) < 1000:
            continue
        if bands and not ymin <= d["ty"] <= ymax and not any(abs(a - p) <= 400 and abs(b - q) <= 400 for p, q in bands):
            continue
        same = [e for e in hd if abs(e["ty"] - d["ty"]) <= 300 and e is not d]      # 가운데 치수 글자가 조금 비켜 적히기도 함
        left = [e for e in same if abs(e["span"][1] - a) <= 40]
        right = [e for e in same if abs(e["span"][0] - b) <= 40]
        L = left[0]["val"] if left and 500 <= left[0]["val"] <= 3500 else None
        Rr = right[0]["val"] if right and 500 <= right[0]["val"] <= 3500 else None
        if L or Rr:
            out.append((d["ty"], L, Rr))
    return out


def analyze_stairs(frame):
    """도곽 하나 → 절단 위치별 [{x, flights, H(m), riser, tread, risers, slope(m), k, ymin, ymax, coverage, ...}]
    계단 높이 H: 가장 아래 디딤판 바로 아래 바닥선 ~ 가장 위 디딤판 바로 위 바닥선 (긴 가로선 = 슬래브 선).
    바닥선을 못 찾으면 디딤판 범위(span). 뒷판이 난간만 그려져 챌판이 없는 도면은 Σ판높이 < span 이 되는데(coverage),
    그런 경우에도 바닥선 기준 H 는 맞는다."""
    res = []
    for col in _columns(stair_chains(frame.segments)):
        bs = _bands(col["chains"])
        if len(bs) < 2:
            continue
        ymin, ymax = min(b["y"][0] for b in bs), max(b["y"][1] for b in bs)
        span = (ymax - ymin) / 1000
        sumH = sum(b["y"][1] - b["y"][0] for b in bs) / 1000
        if span < 1.5:
            continue
        cov = sumH / span
        lines = _floor_lines(frame, col["x"][0], col["x"][1])
        below = [y for y in lines if ymin - 1500 <= y <= ymin + 150]
        above = [y for y in lines if ymax - 150 <= y <= ymax + 1500]
        lo = min(below, key=lambda y: abs(y - ymin)) if below else None
        hi = min(above, key=lambda y: abs(y - ymax)) if above else None
        floor_based = lo is not None and hi is not None and (hi - lo) / 1000 >= span * 0.95
        H = (hi - lo) / 1000 if floor_based else span
        r = statistics.median(c["riser"] for c in col["chains"])
        t = statistics.median(c["tread"] for c in col["chains"])
        med_band = statistics.median(b["y"][1] - b["y"][0] for b in bs)
        # 판 수: 챌판이 다 읽혔으면 읽힌 띠 수. 뒷판이 안 그려졌거나 챌판 일부가 빠진 도면은 높이 ÷ 읽힌 판 높이(중앙값)로 추정하되
        # 읽힌 판 수 이상, 그 두 배 이하로 둔다 (추정이므로 근거에 '확인' 표시)
        if cov >= 0.9 and H <= span * 1.05:
            flights = len(bs)
        else:
            flights = min(max(len(bs), round(H * 1000 / med_band)), 2 * len(bs))
        n = max(2, round(H * 1000 / r / flights))          # 판 하나의 챌판 수
        slope_one = math.hypot(t * (n - 1), r * n) / 1000
        slope = slope_one * flights
        boxes = [(min(c["x"][0] for c in b["chains"]), b["y"][0], max(c["x"][1] for c in b["chains"]), b["y"][1]) for b in bs]
        # 계단참: 판마다 끝나는 쪽(오른쪽으로 오르면 오른쪽) 계단참 깊이를 가장 가까운 치수 사슬에서 읽는다
        chains_d = _landing_depths(frame, col["x"][0], col["x"][1], ymin, ymax, [(q[0], q[2]) for q in boxes])
        landings, measured = [], 0
        for b in bs:
            d = 1 if sum(c.get("dir", 1) for c in b["chains"]) >= 0 else -1
            ytop = b["y"][1]
            if chains_d:
                ty, L, Rr = min(chains_d, key=lambda c: abs(c[0] - ytop))
                v = (Rr if d > 0 else L) or (L if d > 0 else Rr)
                if v:
                    landings.append(v / 1000)
                    measured += 1
                    continue
            landings.append(None)
        if measured and len(landings) < flights:          # 읽지 못한 판(뒷판)은 읽힌 값의 중앙값으로
            landings += [None] * (flights - len(landings))
        fill = statistics.median([v for v in landings if v]) if measured else None
        land_list = [v if v else fill for v in landings[:flights]] if measured else []
        res.append(dict(x=col["x"], flights=flights, H=H, span=span, floor_based=floor_based, riser=r, tread=t,
                        risers=n * flights, slope=slope, k=slope / H, ymin=lo if floor_based else ymin,
                        ymax=hi if floor_based else ymax, coverage=cov, read_flights=len(bs), bands=boxes,
                        landings=land_list, landing_measured=measured,
                        drawn_flights=flights))         # 단면에 그려진 구간(띠로 읽힌 것 + 높이로 추정한 것). 층 반복 곱하기 전
    return res


def _subtitles(frame):
    """도곽 안 계단 단면 소제목(가장 큰 글자 크기의 '계단…단면' 글자). 없으면 []"""
    subs = [t for t in frame.texts if STAIR_TITLE.search(t.text) and SECTION_TITLE.search(t.text) and t.angle == 0]
    if not subs:
        return []
    big = max(t.size for t in subs)
    subs = [t for t in subs if t.size >= big * 0.8]
    # 같은 글이 표제란에도 한 번 더 있으면(도면명) 그림 쪽 것만: 글자 위치가 다른 것끼리 묶어 x 순
    out, seen = [], set()
    for t in sorted(subs, key=lambda t: t.cx):
        k = t.text.replace(" ", "")
        if k in seen:
            continue
        seen.add(k)
        out.append(t)
    return out


EL_RE = re.compile(r"EL\.?\s*([+\-±]?)\s*(\d[\d,]*(?:\.\d+)?)")
STAIR_NAME_RE = re.compile(r"계단실?\s*[-#]?\s*(\d{1,2}|[A-Z])(?![\d층FfMm])")
LAST_WARNINGS = []


def _levels(frame):
    """도곽 안의 레벨 표기 [(x, y, EL m)]"""
    out = []
    for t in frame.texts:
        m = EL_RE.search(t.text)
        if not m or "TEL" in t.text.upper():
            continue
        try:
            v = float(m.group(2).replace(",", ""))
        except ValueError:
            continue
        if v >= 1000:
            v /= 1000.0                       # mm 로 적은 도면
        if m.group(1) == "-":
            v = -v
        if -60 <= v <= 400:
            out.append((t.cx, t.cy, v))
    return out


FLOOR_MARK_RES = [(re.compile(r"B\s*(\d{1,2})\s*(?:ST|ND|RD|TH|F)?\s*\.?\s*F?FL", re.I), -1),
                  (re.compile(r"지하\s*(\d{1,2})\s*층.*FL", re.I), -1),
                  (re.compile(r"(?<![B\d])(\d{1,2})\s*(?:ST|ND|RD|TH|F)\s*\.?\s*F?FL", re.I), 1),
                  (re.compile(r"지상\s*(\d{1,2})\s*층.*FL", re.I), 1)]
REPEAT_RE = re.compile(r"(\d{1,2},?\d{3})\s*[xX×*]\s*(\d{1,2})\s*개\s*층")


def _floor_marks(frame):
    """층 이름 표기 [(x, y, 층 번호)] — 지하는 음수 ('B5TH FFL' → -5, '지상10층 FL.' → 10)"""
    out = []
    for t in frame.texts:
        for rx, sign in FLOOR_MARK_RES:
            m = rx.search(t.text)
            if m:
                out.append((t.cx, t.cy, sign * int(m.group(1))))
                break
    return out


def _is_continuation(levels):
    """같은 레벨 값이 한 장 안에서 서로 다른 높이(2m 넘게)에 적혀 있으면: 한 계단을 아래·가운데·위로 나눠 옆으로 늘어놓은 장"""
    by = defaultdict(list)
    for x, y, v in levels:
        by[round(v, 1)].append(y)
    return any(max(ys) - min(ys) > 2000 for ys in by.values())


def _el_ranges(res, levels):
    """절단 위치마다 그 옆에 적힌 레벨 범위 (lo, hi) 또는 None. 레벨 표기가 그림 왼쪽에 있는지 오른쪽에 있는지는
    모든 절단 위치가 레벨을 가장 많이 갖게 되는 쪽으로 정한다."""
    cols = sorted(res, key=lambda r: r["x"][0])
    best = None
    for side in ("left", "right"):
        out = []
        for i, r in enumerate(cols):
            if side == "left":
                a = cols[i - 1]["x"][1] if i else r["x"][0] - 25000
                b = r["x"][0]
            else:
                a = r["x"][1]
                b = cols[i + 1]["x"][0] if i + 1 < len(cols) else r["x"][1] + 25000
            ys = sorted((r["ymin"], r["ymax"]))
            vs = [v for x, y, v in levels if a <= x <= b and ys[0] - 1500 <= y <= ys[1] + 1500]
            out.append((min(vs), max(vs)) if len(vs) >= 2 and max(vs) - min(vs) >= 1 else None)
        score = sum(1 for o in out if o)
        if best is None or score > best[0]:
            best = (score, out)
    return {id(r): rg for r, rg in zip(cols, best[1])}


def _sum_parts(parts):
    """이어지는 부분들을 한 계단으로 합친다"""
    parts = sorted(parts, key=lambda r: r["x"][0])
    H = sum(r["H"] for r in parts)
    slope = sum(r["slope"] for r in parts)
    flights = sum(r["flights"] for r in parts)
    read = sum(r["read_flights"] for r in parts)
    lands = [v for r in parts for v in (r["landings"] or [])] if all(r["landings"] for r in parts) else []
    big = max(parts, key=lambda r: r["H"])
    return dict(big, H=H, span=sum(r["span"] for r in parts), slope=slope, k=slope / H, flights=flights, read_flights=read,
                risers=sum(r["risers"] for r in parts), coverage=sum(r["coverage"] * r["H"] for r in parts) / H,
                floor_based=all(r["floor_based"] for r in parts), bands=[b for r in parts for b in r["bands"]],
                landings=lands, landing_measured=sum(r["landing_measured"] for r in parts), parts=parts,
                drawn_flights=sum(r.get("drawn_flights", r["flights"]) for r in parts))


def _clip_pieces(frame, r):
    """이 절단 위치가 잘라 넣은 블록(XCLIP) 안에 있으면 (블록 이름, 블록 안 x 중심, [블록 안 y 구간…]).
    한 줄기가 위아래 두 조각(중간 층 생략)으로 이어 붙여져 있으면 구간이 둘이다."""
    cx = (r["x"][0] + r["x"][1]) / 2
    ys = sorted((r["ymin"], r["ymax"]))
    span = max(ys[1] - ys[0], 1e-9)
    by_name = {}
    for c in getattr(frame, "clips", None) or []:
        sx0, sy0, sx1, sy1 = c["screen"]
        if not (sx0 <= cx <= sx1) or sx1 - sx0 < 1 or sy1 - sy0 < 1:
            continue
        a, b = max(ys[0], sy0), min(ys[1], sy1)
        if b - a < 1000:
            continue
        bx0, by0, bx1, by1 = c["block"]
        kx, ky = (bx1 - bx0) / (sx1 - sx0), (by1 - by0) / (sy1 - sy0)
        if not (0.9 <= kx <= 1.1 and 0.9 <= ky <= 1.1):
            continue                      # 축척을 바꿔 넣은 블록은 다루지 않는다
        f = lambda sy: by1 - (sy - sy0) * ky
        d = by_name.setdefault(c["name"], {"x": bx0 + (cx - sx0) * kx, "iv": [], "cov": 0.0})
        d["iv"].append(tuple(sorted((f(a), f(b)))))
        d["cov"] += b - a
    best = max(by_name.items(), key=lambda kv: kv[1]["cov"], default=None)
    if best is None or best[1]["cov"] < 0.8 * span:
        return None
    return (best[0], best[1]["x"], sorted(best[1]["iv"]))


def _union_len(ivs):
    tot, end = 0.0, None
    for lo, hi in sorted(ivs):
        if end is None or lo > end:
            tot += hi - lo
            end = hi
        elif hi > end:
            tot += hi - end
            end = hi
    return tot


def _union_by_clip(frame, res):
    """같은 블록의 같은 계단을 구간별로 잘라 늘어놓은 것끼리 묶어, 블록 안에서 실제로 덮는 높이만큼만 센다(겹쳐 보여 준 부분은 한 번).
    한 줄기 안에서 조각 사이가 떠 있으면(기준층 생략) 블록에는 그 층들이 다 그려져 있으므로 맨 아래부터 맨 위까지를 센다.
    반환: 묶은 뒤의 절단 위치 목록"""
    groups, rest = {}, []
    for r in res:
        c = _clip_pieces(frame, r)
        if c is None:
            rest.append(r)
            continue
        key = next((k for k in groups if k[0] == c[0] and abs(k[1] - c[1]) <= 3000), None)
        if key is None:
            key = (c[0], c[1])
            groups[key] = []
        groups[key].append((r, c[2]))
    out = list(rest)
    for key, lst in groups.items():
        stacked = any(len(iv) >= 2 for _, iv in lst)
        if len(lst) == 1 and not stacked:
            out.append(lst[0][0])
            continue
        ivs = [x for _, iv in lst for x in iv]
        union = _union_len(ivs) / 1000
        hull = (max(hi for _, hi in ivs) - min(lo for lo, _ in ivs)) / 1000
        H = hull if stacked else union
        m = _sum_parts([r for r, _ in lst]) if len(lst) > 1 else dict(lst[0][0], parts=[lst[0][0]])
        k_ = H / max(m["H"], 0.1)
        fl = max(1, round(m["flights"] * k_))
        # 그려진 구간: 겹쳐 보여 준 부분은 한 번(블록 안 실제로 덮는 높이 union), 사이에 생략된 층은 그려지지 않았으므로 넣지 않는다
        drawn = min(fl, max(1, round(m.get("drawn_flights", m["flights"]) * min(union / max(m["H"], 0.1), 1.0))))
        lands = list(m["landings"] or [])
        if lands:
            lands = lands[:fl] + [statistics.median(lands)] * max(0, fl - len(lands))
        own = "+".join(f"{r['H']:.1f}" for r, _ in lst)
        m.update(H=H, slope=m["slope"] * k_, flights=fl, risers=round(m["risers"] * k_), landings=lands, hull=stacked,
                 read_flights=min(m["read_flights"], fl), drawn_flights=drawn)
        m["k"] = m["slope"] / H
        m["note"] = (f"한 계단을 {len(lst)}구간으로 잘라 늘어놓은 장(블록 '{key[0]}') → 그림 높이 {own}m, 블록 안에서 실제로 덮는 높이 {union:.1f}m"
                     + (f", 사이에 생략된 층까지 {hull:.1f}m" if stacked else ""))
        out.append(m)
    return out


def _combine(frame, res):
    """한 계단(소제목 하나)에 딸린 절단 위치들 → 계단 하나의 기하.
    보통은 같은 계단을 여러 방향으로 자른 그림이므로 가장 높은 것 하나. 한 계단을 층 구간별로 나눠 그린 장이면 구간을 더한다:
      ① 같은 블록을 잘라(XCLIP) 늘어놓은 것 → 블록 안에서 실제로 덮는 높이
      ② 옆에 적힌 레벨(EL)·층 이름이 구간마다 다른 것 → 구간 합
    기준층을 생략하고 '2,900X14개층' 이라 적은 구간에는 생략된 층 높이를 더한다."""
    res = [dict(r) for r in res if r["H"] >= 1.5]
    if not res:
        return None
    fm = _floor_marks(frame)
    merged = _union_by_clip(frame, res) if len(res) > 1 or (getattr(frame, "clips", None) and res) else res
    frng = _el_ranges(merged, fm) if fm else {}
    for t in frame.texts:
        m = REPEAT_RE.search(t.text)
        if not m:
            continue
        fh, n = float(m.group(1).replace(",", "")) / 1000, int(m.group(2))
        near = [r for r in merged if min(r["ymin"], r["ymax"]) - 500 <= t.cy <= max(r["ymin"], r["ymax"]) + 500
                and not r.get("repeat") and not r.get("hull")]          # 블록에서 생략 구간까지 이미 센 것은 다시 더하지 않는다
        if not near or n < 2 or not (2.0 <= fh <= 6.0) or any(r.get("hull") for r in merged):
            continue
        wide = [r for r in near if frng.get(id(r)) and frng[id(r)][1] - frng[id(r)][0] >= n - 1]
        r = min(wide or near, key=lambda r: abs((r["x"][0] + r["x"][1]) / 2 - t.cx))
        add = fh * (n - 1)
        k_ = (r["H"] + add) / r["H"]
        per = r["flights"] / max(r["H"], 0.1)
        r.update(H=r["H"] + add, slope=r["slope"] * k_, flights=round(r["flights"] + per * add), risers=round(r["risers"] * k_),
                 repeat=f"기준층 생략 표기 '{t.text.strip()}' → {fh:.2f}m × {n - 1}개 층({add:.1f}m)을 더함")
        if r["landings"]:
            med = statistics.median(r["landings"])
            r["landings"] = list(r["landings"]) + [med] * max(0, r["flights"] - len(r["landings"]))
    if len(merged) == 1:
        r = merged[0]
        if r.get("repeat"):
            r["note"] = ((r.get("note") + "; ") if r.get("note") else "") + r["repeat"]
        return r
    if any(r.get("parts") for r in merged):
        return max(merged, key=lambda r: r["H"])      # 블록 기준으로 이미 묶였다: 나머지는 다른 방향 그림
    res = merged
    lv = _levels(frame)
    by_el = _is_continuation(lv)
    if not by_el:
        byf = defaultdict(list)
        for x, y, v in fm:
            byf[v].append(y)
        if not any(max(ys) - min(ys) > 2000 for ys in byf.values()):
            return max(res, key=lambda r: r["H"])
        lv = fm
    rng = _el_ranges(res, lv)
    if by_el and sum(1 for v in rng.values() if v) < 2:
        rng2 = _el_ranges(res, fm)                # 레벨 값은 한두 군데뿐이고 층 이름으로 적은 도면
        if sum(1 for v in rng2.values() if v) >= 2:
            rng, by_el = rng2, False
    known = sorted([r for r in res if rng.get(id(r))], key=lambda r: rng[id(r)][0])
    if len(known) < 2:
        return max(res, key=lambda r: r["H"])
    groups = []                       # 레벨 범위가 절반 넘게 겹치면 같은 구간을 다른 방향으로 자른 것 → 그중 높은 것
    for r in known:
        lo, hi = rng[id(r)]
        for g in groups:
            glo, ghi = g["rng"]
            ov = min(hi, ghi) - max(lo, glo)
            if ov > 0.5 * min(hi - lo, ghi - glo):
                g["rs"].append(r)
                g["rng"] = (min(lo, glo), max(hi, ghi))
                break
        else:
            groups.append({"rng": (lo, hi), "rs": [r]})
    parts = []
    for g in groups:
        r = max(g["rs"], key=lambda r: r["H"])
        span_el = g["rng"][1] - g["rng"][0]
        # 잘라 놓은 구간은 위아래로 이웃 구간과 조금씩 겹쳐 그려진다 → 그 구간에 적힌 레벨 범위까지만 센다
        if by_el and not r.get("repeat") and r["H"] > span_el + 0.3:
            k_ = span_el / r["H"]
            fl = max(1, round(r["flights"] * k_))
            r = dict(r, H=span_el, slope=r["slope"] * k_, flights=fl, risers=round(r["risers"] * k_),
                     read_flights=min(r["read_flights"], fl), landings=(r["landings"] or [])[:fl],
                     drawn_flights=min(r.get("drawn_flights", fl), fl))
        parts.append(r)
    if len(parts) == 1:
        return parts[0]
    out = _sum_parts(parts)
    if by_el:
        out["el"] = (min(g["rng"][0] for g in groups), max(g["rng"][1] for g in groups))
    out["note"] = (f"한 계단을 {len(parts)}구간으로 나눠 그린 장 → 구간 높이 " + "+".join(f"{r['H']:.1f}" for r in parts) + "m 를 더함 (" +
                   (f"레벨 EL {min(g['rng'][0] for g in groups):+.1f} ~ {max(g['rng'][1] for g in groups):+.1f}" if by_el else
                    f"층 표기 {min(g['rng'][0] for g in groups):g} ~ {max(g['rng'][1] for g in groups):g}층") + ")" +
                   "".join("; " + r["repeat"] for r in parts if r.get("repeat")))
    return out


def _stair_key(name):
    m = STAIR_NAME_RE.search(name.replace(" ", ""))
    return f"계단실#{m.group(1)}" if m else None


def _frame_stair_name(f):
    """도곽 안 글자에 계단실 이름이 한 가지만(두 번 이상) 적혀 있으면 그 이름. 여러 가지가 섞였거나 없으면 None"""
    ks = Counter(k for k in (_stair_key(t.text) for t in f.texts if len(t.text) <= 40) if k)
    if len(ks) == 1 and sum(ks.values()) >= 2:
        return next(iter(ks))
    return None


# ---- 계단판별 난간 선 검사 (v37, 2026-12-01) ----------------------------------------------------------------
# v36 까지는 도곽 전체에서 '나란한 두 줄 사선'을 모아 계단 경사 길이와 견줬다(_rail_pairs). 그 합에는 계단 밑 마감선·간살도 섞여
# 100% 를 넘기도 했고(L현장중앙·N현장), 판마다 그려졌는지는 알 수 없었다. 이제는 판(챌판이 읽힌 띠)마다 본다:
#   1. 판 상자 안 챌판(세로선)의 위 끝을 이어 디딤판 코 선을 맞춘다(기울기 부호 = 오르는 쪽).
#   2. 판과 같은 쪽으로 기울고(각도 차 6° 안) 판 가로 범위 안에서 코 선 위 450~1,500mm 에 양 끝이 다 드는 선만 난간 후보.
#      (계단 밑 마감·절단선은 코 선 아래, 수직 간살·디딤판·챌판은 각도, 반대쪽으로 오르는 앞/뒤 판의 난간은 기운 쪽으로 빠진다)
#   3. (a) 난간 이름 레이어 후보선, (b) 서로 1° 안으로 나란하고 겹치는 구간 양 끝에서 잰 간격이 둘 다 10~95mm 인 두 줄.
#      덮인 폭은 같은 높이(코 선 위 높이 60mm 안)의 선·짝끼리만 합친다(높이가 다른 짧은 선을 이어 붙이지 않는다).
#      판 가로 범위의 절반 넘게 덮으면 그 판에서 난간 선 확인. 10mm 는 L현장 잡상세도-12 손스침 F.B-40X12(두 줄 사이 12) 근거.
#   레이어 이름만으로는 세지 않는다(R현장A-SECT-HRAL 은 계단 절단 지그재그라 2번에서 빠진다).
#   위 범위(450~1,500, 10~95, 6°, 절반)는 후보를 찾는 범위다. 범위 밖이라고 '안 그려짐'으로 확정하지 않는다.
# 판 가로 폭 1,200mm 미만(챌판이 몇 단만 읽힌 판)이나 코 선을 못 맞춘 판(앞뒤 판 챌판이 한 띠에 섞임)은 검사하지 않는다.
RAIL_LAYER_RE = re.compile(r"난\s*간|HAND|RAIL|HRAL|손\s*스\s*침|BALUS", re.I)
RAIL_H_MM = (450, 1500)       # 디딤판 코 선에서 난간 후보선까지 세로 거리
RAIL_ANG_TOL = 6.0            # 판 기울기(단높이/단너비)와 선 기울기 차
RAIL_PAIR_MM = (10, 95)       # 나란한 두 줄 사이 거리(겹친 구간 양 끝에서 각각)
RAIL_PAIR_ANG = 1.0           # 두 줄 서로의 각도 차
RAIL_SAME_H = 60              # 같은 높이로 보는 차(코 선 위 높이, mm)
RAIL_MIN_W = 1200             # 이보다 좁은 판은 검사하지 않음
RAIL_COVER = 0.5              # 판 가로 범위를 이만큼 넘게 덮으면 확인


def _iv_union(ivs):
    tot, end = 0.0, None
    for lo, hi in sorted(ivs):
        if hi <= lo:
            continue
        if end is None or lo > end:
            tot += hi - lo
            end = hi
        elif hi > end:
            tot += hi - end
            end = hi
    return tot


def _fit_line(pts):
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    if sxx <= 0:
        return None
    m = sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx
    c0 = my - m * mx
    return m, c0, n, max(abs(p[1] - (m * p[0] + c0)) for p in pts)


def _nosing_line(f, box, riser, tol=3.0):
    """판 상자 안 챌판(단높이 ±20% 세로선)의 위 끝(같은 x 에 겹친 마감·구조 챌판은 가장 위)으로 디딤판 코 선 y = m·x + c0 를 맞춘다.
    코 선에서 단높이 절반 넘게 벗어난 점(난간 기둥 밑 등)은 한 번 빼고 다시 맞춘다. 반환 (m, c0, 점 수, 잔차 최대) 또는 None"""
    bx0, by0, bx1, by1 = box
    tops = {}
    for a, b, c, d in f.segments:
        if abs(a - c) <= tol and 0.8 * riser <= abs(d - b) <= 1.2 * riser and bx0 - 5 <= a <= bx1 + 5 \
                and by0 - 5 <= min(b, d) and max(b, d) <= by1 + 5:
            k = round(a / 20)
            tops[k] = min(tops.get(k, min(b, d)), min(b, d))
    pts = sorted((k * 20, y) for k, y in tops.items())
    if len(pts) < 3:
        return None
    fit = _fit_line(pts)
    if fit and fit[3] > 0.5 * riser:
        keep = [p for p in pts if abs(p[1] - (fit[0] * p[0] + fit[1])) <= 0.5 * riser]
        if len(keep) >= 3 and len(keep) >= 0.7 * len(pts):
            fit = _fit_line(keep) or fit
    return fit


def _best_level(items, w):
    """items [(코 선 위 높이, x0, x1, 쓴 높이들)] → 같은 높이(RAIL_SAME_H 안)끼리 묶어 가로 덮임이 가장 큰 묶음 (덮임 비, 쓴 높이들)"""
    best = (0.0, [])
    items = sorted(items, key=lambda q: q[0])
    i = 0
    while i < len(items):
        j = i
        while j + 1 < len(items) and items[j + 1][0] - items[i][0] <= RAIL_SAME_H:
            j += 1
        grp = items[i:j + 1]
        cov = _iv_union([(q[1], q[2]) for q in grp]) / w
        if cov > best[0]:
            best = (cov, [h for q in grp for h in q[3]])
        i = j + 1
    return best


def rail_by_flight(f, g, lays=None):
    """계단 기하 g(analyze_stairs 결과, bands = 판 상자)의 판마다 난간 선이 그려졌는지.
    lays: f.segments 와 같은 순서의 레이어 목록(없으면 None — 레이어 근거 없이 두 줄만 본다).
    반환 [{번호(1부터, bands 순서 = 그림 위→아래), w, 판정: '레이어'|'두 줄'|'못 찾음'|'짧은 판'|'코 선 못 맞춤', 덮음, 높이}]
    높이는 판정에 쓴 선들의 코 선 위 높이. 선의 양 끝 순서와 상관없다(왼쪽 끝을 앞으로 맞춘다)."""
    ang0 = math.degrees(math.atan2(g["riser"], g["tread"]))
    segs = []
    for i, (a, b, c, d) in enumerate(f.segments):
        dx = c - a
        L = math.hypot(dx, d - b)
        if dx == 0 or L < 300:
            continue
        if abs(math.degrees(math.atan(abs((d - b) / dx))) - ang0) > RAIL_ANG_TOL:
            continue
        if a > c:
            a, b, c, d = c, d, a, b
        segs.append((a, b, c, d, (d - b) / (c - a), lays[i] if lays else None, L))
    out = []
    for bi, box in enumerate(g.get("bands") or []):
        bx0, by0, bx1, by1 = box
        w = bx1 - bx0
        rec = {"번호": bi + 1, "w": w, "덮음": 0.0, "높이": []}
        if w < RAIL_MIN_W:
            rec["판정"] = "짧은 판"
            out.append(rec)
            continue
        p = _nosing_line(f, box, g["riser"])
        if p is None or p[3] > 1.5 * g["riser"]:
            rec["판정"] = "코 선 못 맞춤"
            out.append(rec)
            continue
        m, c0 = p[0], p[1]
        xc = (bx0 + bx1) / 2

        def H(q, x):                       # y 는 아래로 커지므로 코 선 y - 선 y = 코 선 위 높이
            return (m * x + c0) - (q[1] + q[4] * (x - q[0]))
        cand = []
        for q in segs:
            a, b, c, d, sl, lay, L = q
            if sl * m <= 0 or L < 0.3 * w:                     # 판과 같은 쪽으로 기운 선만, 판 폭의 30% 보다 짧은 선(간살 토막 등) 빼기
                continue
            if not (bx0 <= (a + c) / 2 <= bx1):
                continue
            xa, xb = max(a, bx0), min(c, bx1)
            ha, hb = H(q, xa), H(q, xb)
            if not (RAIL_H_MM[0] <= ha <= RAIL_H_MM[1] and RAIL_H_MM[0] <= hb <= RAIL_H_MM[1]):
                continue
            cand.append((q, xa, xb))
        lay_items = [(H(q, xc), xa, xb, [H(q, xa), H(q, xb)]) for q, xa, xb in cand if q[5] and RAIL_LAYER_RE.search(q[5])]
        pair_items = []
        for x in range(len(cand)):
            for y in range(x + 1, len(cand)):
                (s_, sa, sb), (t_, ta, tb) = cand[x], cand[y]
                if abs(math.degrees(math.atan(s_[4]) - math.atan(t_[4]))) > RAIL_PAIR_ANG:
                    continue
                x0, x1 = max(sa, ta), min(sb, tb)
                if x1 - x0 < 0.7 * min(sb - sa, tb - ta):
                    continue
                cosv = math.cos((math.atan(s_[4]) + math.atan(t_[4])) / 2)
                g0, g1 = H(s_, x0) - H(t_, x0), H(s_, x1) - H(t_, x1)
                if g0 * g1 <= 0:                                  # 겹친 구간 안에서 엇갈림
                    continue
                if not (RAIL_PAIR_MM[0] <= abs(g0) * cosv <= RAIL_PAIR_MM[1] and RAIL_PAIR_MM[0] <= abs(g1) * cosv <= RAIL_PAIR_MM[1]):
                    continue
                pair_items.append(((H(s_, xc) + H(t_, xc)) / 2, x0, x1, [H(s_, x0), H(s_, x1), H(t_, x0), H(t_, x1)]))
        cl, hl = _best_level(lay_items, w)
        cp, hp = _best_level(pair_items, w)
        if cl > RAIL_COVER:
            rec.update(판정="레이어", 덮음=cl, 높이=hl)
        elif cp > RAIL_COVER:
            rec.update(판정="두 줄", 덮음=cp, 높이=hp)
        else:
            rec.update(판정="못 찾음", 덮음=max(cl, cp))
        out.append(rec)
    return out


def rail_verdict(res, g, name, length, layer_note=""):
    """판별 결과 → {"판정", "글"(근거 칸), "경고"(확인사항, 없으면 ""), "그려진 판"}.
    분모는 '단면에 그려진 구간'(가: 띠로 읽힌 구간 + 나: 그려져 있으나 챌판을 못 읽어 높이로 추정한 구간, g['drawn_flights']).
    다: 단면에 그려지지 않고 기준층 반복·생략 표기로 곱해 산출에 넣은 구간(g['flights'] - 가 - 나)은 그림이 없어 검사 대상이 아니다.
    g 에 drawn_flights 가 없으면(가르지 못함) 산출에 쓴 전체 구간을 분모로 두고 '추정'을 적는다(느슨해지지 않게)."""
    nb = len(res)
    F = max(int(g.get("flights") or nb), nb)                       # 산출에 쓴 전체 구간
    nread = int(g.get("read_flights", nb))
    dr = g.get("drawn_flights")
    if dr is not None:
        N = min(max(int(dr), nb), F)                               # 단면에 그려진 구간(가+나)
        n_rep = F - N                                              # (다)
        n_est = N - nb                                             # (나)
        total_txt = (f"단면에 그려진 {N}구간(띠로 읽힌 {nb}" + (f", 챌판을 못 읽어 높이로 추정한 {n_est}" if n_est else "") + ")")
        rep_txt = (f" 같은 그림을 반복하는 층(기준층 반복·생략 표기) {n_rep}구간은 단면에 그림이 없어 검사 대상 아님(산출에는 전체 {F}구간)."
                   if n_rep else "")
    else:
        N, n_est, rep_txt = F, F - nb, ""
        est = nread < F or g.get("coverage", 1) < 0.9
        total_txt = f"전체 {N}구간" + (f"(추정: 챌판이 읽힌 구간 {nread}개, 나머지는 높이로 계산 — 그려지지 않은 반복 층인지 가르지 못함)" if est else "")
    chk = [x for x in res if x["판정"] in ("레이어", "두 줄", "못 찾음")]
    ok = [x for x in chk if x["판정"] != "못 찾음"]
    miss = [x for x in chk if x["판정"] == "못 찾음"]
    nl = sum(1 for x in ok if x["판정"] == "레이어")
    hs = sorted(round(h) for x in ok for h in x["높이"])
    nchk = len(chk)
    found = []
    if nl:
        found.append(f"난간 레이어 선 {nl}구간")
    if len(ok) > nl:
        found.append(f"난간 후보선(나란한 두 줄, 레이어 근거 없음) {len(ok) - nl}구간")
    unchk = [x for x in res if x not in chk]
    un_txt = ""
    if N - nchk > 0:
        parts = []
        if unchk:
            parts.append("읽힌 띠 중 " + ", ".join(f"{x['번호']}번 {'짧음' if x['판정'] == '짧은 판' else '코 선 못 맞춤'}" for x in unchk[:5])
                         + (" …" if len(unchk) > 5 else ""))
        if n_est > 0:
            parts.append(f"챌판이 안 읽힌 구간 {n_est}개")
        un_txt = f" 검사 못 한 구간 {N - nchk}개(" + "; ".join(parts) + ")."
    if nchk * 2 < N:
        v = "확신 못 함"
        warn = (f"은 {'단면에 그려진' if dr is not None else '전체'} {N}구간 중 {nchk}구간만 검사함(절반 미만)"
                + (f", 그중 {len(ok)}구간에서 난간 선 확인" if ok else ""))
    elif not miss:
        v, warn = "도면 기준 그려짐", ""
    elif ok:
        v = "확신 못 함"
        warn = (f"은 검사한 {nchk}구간 중 {len(ok)}구간에서만 난간 선 확인(못 찾은 구간: "
                + ", ".join(f"{x['번호']}번" for x in miss[:8]) + ("…" if len(miss) > 8 else "") + ")")
    else:
        v = "검사한 구간에서 난간 선 미확인"
        warn = f"은 검사한 {nchk}구간 모두에서 난간 선을 찾지 못함"
    body = f"{name} — {total_txt} 중 {nchk}구간 검사, {len(ok)}구간에서 난간 선 확인"
    if ok:
        body += f" ({', '.join(found)}; 확인한 선은 디딤판 코 선 위 {hs[0]:,}~{hs[-1]:,}mm)"
    body += "."
    if miss:
        body += " 선을 못 찾은 구간: " + ", ".join(f"{x['번호']}번" for x in miss[:8]) + ("…" if len(miss) > 8 else "") + "."
    body += un_txt + rep_txt
    tail = (f" {length:.1f}m 는 디딤판 기준" + (", 단면 확인 필요." if warn else ".")
            + " 구간 번호는 단면 그림에서 위→아래로 읽힌 띠 순서(1부터)." + layer_note)
    return {"판정": v, "그려진 판": len(ok), "경고": warn, "글": f"난간 선 판별 [{v}]: {body}{tail} (길이·채택은 그대로)"}


# v67: 도곽 밖에 그려진 계단 단면도는 읽지 못한다. 장 전체의 '계단 … 단면도' 제목을 모아 두고, 읽은 도곽에 없는 제목을 알린다(글만).
STAIR_SECT_TITLE = re.compile(r"[^\n]{0,12}?계단(?:실)?\s{0,2}(?:#\s{0,2}\d{1,2}(?:\s{0,2},\s{0,2}#?\d{1,2})?\s{0,2})?(?:확대\s{0,2})?(?:평\s{0,2}[,·]\s{0,2})?"
                              r"(?:단면\s{0,2}(?:상세\s{0,2})?도|상세\s{0,2}단면도)(?:\s{0,2}[-–_#]?\s{0,2}\(?\s{0,2}\d{1,2}\s{0,2}\)?)?")


def _title_norm(s):
    return re.sub(r"[\s\-–_()#·,.]", "", s)


def stair_section_titles(sheet):
    """장(모형 공간 전체)의 계단 단면도 제목 글 [(맞춤 글, 원문, x, y)]. 참조 글·목록·평면도 이름은 뺀다."""
    out = []
    for t in sheet.texts:
        s = t.text.strip()
        if len(s) <= 40 and "계단" in s and not re.search(r"평면|참조|목록|및", s) and STAIR_SECT_TITLE.fullmatch(s):
            out.append((_title_norm(s), s, t.cx, t.cy))
    return out


def unread_stair_titles(frames, rows):
    """계단을 읽은 도곽 어디에도 없는 계단 단면도 제목 → [(원문, 파일)]."""
    lists = {}
    for f in frames:
        ts = getattr(f, "file_stair_titles", None)
        if "목록" in getattr(f, "file", ""):      # 도면목록표의 도면 이름은 그려진 단면이 아니다
            continue
        if ts:
            lists.setdefault(getattr(f, "file", ""), ts)
    if not lists:
        return []
    inside = lambda f, x, y: f.bounds[0] <= x <= f.bounds[2] and f.bounds[1] <= y <= f.bounds[3]
    got = {id(r["frame"]): r["frame"] for r in rows if r.get("frame") is not None and r.get("수량") is not None}
    for f in frames:      # 읽었지만 채택하지 않은 단면(같은 계단의 다른 장, 부분 상세)도 읽은 것으로 본다
        if id(f) not in got and any(inside(f, x, y) for _, _, x, y in lists.get(getattr(f, "file", ""), ())) and analyze_stairs(f):
            got[id(f)] = f
    seen = {_title_norm(r.get("규격") or "") for r in rows if r.get("수량") is not None}
    for f in got.values():
        seen.update(n for n, _, x, y in lists.get(getattr(f, "file", ""), ()) if inside(f, x, y))
    out, done = [], set()
    for file, ts in sorted(lists.items()):
        for n, raw, x, y in ts:
            if n in seen or n in done or any(getattr(f, "file", "") == file and inside(f, x, y) for f in got.values()):
                continue
            done.add(n)
            out.append((raw, os.path.splitext(file)[0]))
    return out


def stair_handrail_dxf(frames, rules=None, n_floors=None):
    """도곽 목록 → 계단 핸드레일 행 [{항목, 규격, 단위, 수량, 근거, 도곽}]. 경고는 LAST_WARNINGS 에."""
    LAST_WARNINGS.clear()
    R = (rules or {}).get("계단난간", {})
    turn = R.get("꺾임길이_m", 0.4)
    sides = R.get("측수", 1)
    cand = []
    for f in frames:
        t = (f.title or "").replace(" ", "")
        is_stair_sheet = STAIR_TITLE.search(t) and re.search(r"단면|상세", t) and "평면" not in t      # 계단단면도, 계단상세도
        if not is_stair_sheet and (not SECTION_TITLE.search(t) or NOT_SECTION.search(t)):
            # 제목을 못 읽은 도곽이라도 계단실 이름이 한 가지만 적혀 있고 같은 파일의 다른 도곽이 단면도이면 계단 단면 후보
            if not (not t and _frame_stair_name(f) and any(SECTION_TITLE.search((g.title or "").replace(" ", "")) for g in frames
                                                      if g is not f and getattr(g, "file", None) == getattr(f, "file", None))):
                continue
        cand.append(f)
    def _select(cand):
        """단면 도곽 묶음 → [(이름, 도곽, 기하)]"""
        stair_frames = [f for f in cand if STAIR_TITLE.search(f.title or "") or _frame_stair_name(f)]
        stairs = []
        if stair_frames:
            for f in stair_frames:
                res = analyze_stairs(f)
                if not res:
                    continue
                nm = None if STAIR_TITLE.search(f.title or "") else _frame_stair_name(f)
                if nm:
                    # 제목에는 계단이 없지만('코어 확대 단면도-2') 도곽 안에 계단실 이름이 하나만 적힌 단면도 → 그 계단실의 단면
                    r = _combine(f, res)
                    if r:
                        stairs.append((f"{(f.title or '').strip()}({nm})".strip(), f, r))
                    continue
                subs = _subtitles(f)
                if len(subs) >= 2:
                    # 절단 위치를 가장 가까운 소제목에 붙이고, 소제목마다 가장 높은 것 하나
                    by_sub = {}
                    for r in res:
                        cx = (r["x"][0] + r["x"][1]) / 2
                        s_ = min(subs, key=lambda t: abs(t.cx - cx))
                        by_sub.setdefault(s_.text.strip(), []).append(r)
                    for k, rs in by_sub.items():
                        r = _combine(f, rs)
                        if r:
                            stairs.append((k, f, r))
                else:
                    r = _combine(f, res)
                    if r:
                        stairs.append((f.title.strip(), f, r))
            # 계단상세도가 일부 층만 자른 부분 상세이면(일반 단면도의 계단이 훨씬 높으면) 일반 단면도의 계단을 쓴다
            if len(stairs) == 1:
                best = None
                for f in cand:
                    if f in stair_frames:
                        continue
                    for r in analyze_stairs(f):
                        if best is None or r["H"] > best[1]["H"]:
                            best = (f, r)
                if best and best[1]["H"] > stairs[0][2]["H"] * 1.15:
                    stairs = [(f"{best[0].title.strip()} 속 계단", best[0], best[1])]
        else:
            # 계단 단면도가 없으면 일반 단면도 중 계단 높이가 가장 큰 것 하나 (계단을 온전히 자른 단면)
            best = None
            for f in cand:
                for r in analyze_stairs(f):
                    if best is None or r["H"] > best[1]["H"]:
                        best = (f, r)
            if best:
                stairs.append((f"{best[0].title.strip()} 속 계단", best[0], best[1]))
        return stairs

    # 여러 동이면 동마다 따로 고른다 ((1동) 주단면도 / (2동) 주단면도 …)
    from ..buildings import building_of
    groups = {}
    for f in cand:
        groups.setdefault(building_of(f.title), []).append(f)
    stairs = []
    if len([g for g in groups if g]) >= 2:
        for b, fs in sorted(groups.items(), key=lambda kv: (kv[0] is None, str(kv[0]))):
            for name, f, r in _select(fs):
                stairs.append((f"{b} {name}" if b and not building_of(name) else name, f, r))
    else:
        stairs = _select(cand)
    # 같은 계단 단면이 여러 파일에 들어 있으면(폴더 입력에서 같은 장이 중복) 한 번만 센다
    uniq, dup_notes = [], []
    for name, f, r in stairs:
        same = next((u for u in uniq if u[0].replace(" ", "") == name.replace(" ", "") and abs(u[2]["H"] - r["H"]) <= 0.01 * max(r["H"], 0.1)), None)
        if same:
            dup_notes.append(f"도곽 {f.index}{' ' + f.file if getattr(f, 'file', '') else ''}은 도곽 {same[1].index}와 같은 계단 단면 → 한 번만 셈")
            continue
        uniq.append((name, f, r))
    stairs = uniq
    # 같은 계단실 이름이 여러 장에 나오면 한 계단으로 묶는다: 레벨 범위가 이어지면(겹침 없음) 더하고, 아니면 가장 높은 장 하나만
    grouped, order = {}, []
    for name, f, r in stairs:
        k = _stair_key(name) or name.replace(" ", "")
        if k not in grouped:
            grouped[k] = []
            order.append(k)
        grouped[k].append((name, f, r))
    stairs = []
    for k in order:
        g = grouped[k]
        if len(g) == 1:
            stairs.append(g[0])
            continue
        rngs = []
        for name, f, r in g:
            if r.get("el"):
                rngs.append(r["el"])
            else:
                lv = [v for x, y, v in _levels(f)]
                rngs.append((min(lv), max(lv)) if len(lv) >= 2 else None)
        disjoint = all(rngs) and all(min(a[1], b[1]) - max(a[0], b[0]) <= 0.25 * min(a[1] - a[0], b[1] - b[0])
                                     for i, a in enumerate(rngs) for b in rngs[i + 1:])
        if disjoint:
            parts = [dict(r, _frame=f_) for _, f_, r in g]
            m = _sum_parts(parts)
            m["note"] = (f"{k} 가 {len(g)}장(도곽 {', '.join(str(f.index) for _, f, _ in g)})에 층 구간별로 나뉘어 있음 → 높이 " +
                         "+".join(f"{r['H']:.1f}" for r in parts) + "m 를 더함")
            stairs.append((g[0][0], g[0][1], m))
        else:
            name, f, r = max(g, key=lambda x: x[2]["H"])
            r = dict(r)
            r["note"] = ((r.get("note") + "; ") if r.get("note") else "") + \
                f"{k} 가 {len(g)}장(도곽 {', '.join(str(f_.index) for _, f_, _ in g)})에 그려져 있음 → 가장 높은 장(도곽 {f.index}) 하나만 셈"
            stairs.append((name, f, r))
    # 상식 검사 1: 계단 높이가 건물 높이를 넘으면 잘못 읽은 것 → 버리고 경고
    all_lv = [v for f in cand for x, y, v in _levels(f)]
    bld_h = (max(all_lv) - min(all_lv)) if len(all_lv) >= 4 and max(all_lv) - min(all_lv) >= 3 else (n_floors * 4.5 if n_floors else None)
    bad = []
    if bld_h:
        keep_ = []
        for name, f, r in stairs:
            if r["H"] > bld_h * 1.5 + 3.0:
                bad.append(name)
                LAST_WARNINGS.append(f"계단 핸드레일: '{name}'(도곽 {f.index}) 계단 높이 {r['H']:.1f}m 가 도면에 적힌 레벨 범위 {bld_h:.1f}m 의 1.5배를 넘음 → 잘못 읽은 것으로 보고 뺌 (계단 단면도 확인)")
            else:
                if r["H"] > bld_h * 1.25 + 2.0:
                    LAST_WARNINGS.append(f"계단 핸드레일: '{name}'(도곽 {f.index}) 계단 높이 {r['H']:.1f}m 가 도면에 적힌 레벨 범위 {bld_h:.1f}m 보다 꽤 큼 → 계단 단면도 확인")
                keep_.append((name, f, r))
        stairs = keep_
    rows = []
    for name, f, r in stairs:
        if r["landings"]:
            land = sum(r["landings"])
            land_txt = (f"계단참 {land:.1f}m(도면 치수 " + "+".join(f"{v:.2f}" for v in r["landings"][:4]) +
                        ("…" if len(r["landings"]) > 4 else "") + f", {len(r['landings'])}개소)")
        else:
            land = r["flights"] * turn
            land_txt = f"계단참 {turn}m×{r['flights']}개소(치수 없어 규칙값)"
        L = (r["slope"] + land) * sides
        warn = (f" ※ 판 {r['read_flights']}개만 챌판이 읽힘(디딤판 범위의 {r['coverage']:.0%}); 판 수는 높이÷판높이로 추정"
                if r["coverage"] < 0.9 else "")
        basis = "바닥선 기준" if r["floor_based"] else "디딤판 범위"
        rows.append({"항목": "계단 핸드레일", "규격": name, "단위": "M", "수량": round(L, 1),
                     "근거": f"도곽 {f.index} {f.title}: 계단 윗선 따라 — 경사 {r['slope']:.1f}m(판 {r['flights']}개, 챌판 약 {r['risers']}단 "
                             f"{r['riser']:.0f}×{r['tread']:.0f}) + {land_txt}" + (f" × {sides}측" if sides != 1 else "") +
                             f"; 계단 높이 {r['H']:.2f}m({basis})" + warn + (f" / {r['note']}" if r.get("note") else ""),
                     "도곽": f.index, "기하": r, "frame": f})
    if rows and dup_notes:
        rows[-1]["근거"] += " / " + "; ".join(dup_notes)
    # 핸드레일이 실제로 그려져 있는지(v37): 계단판마다 그 판 위 손스침 높이에 판과 같은 쪽으로 기운 난간 선이 있는지 본다(rail_by_flight).
    # 표시만 한다. 계단의 채택·측수·길이·합계는 바꾸지 않는다(주기만 있는 계단을 세는지는 질문 50 대기).
    lay_of, lay_fail = {}, False
    try:
        from .floor_metal import _seg_layers_for
        lay_of = _seg_layers_for(list({id(r["frame"]): r["frame"] for r in rows
                                       if r.get("frame") is not None and r.get("기하")}.values()))
    except Exception:
        lay_of, lay_fail = {}, True
    for r in rows:
        if r.get("frame") is None or not r.get("기하"):
            continue
        f = r["frame"]
        lays = lay_of.get(id(f))
        note = (" 레이어 조회 실패 — 레이어 근거 없이 선 모양으로만 봄." if lay_fail else
                "" if lays is not None else " 이 파일은 실행 중 선 레이어가 남지 않아 레이어 근거 없이 선 모양으로만 봄.")
        ttl = (f.title or "").strip()
        nm = f"{r['규격']}(도곽 {f.index}" + (f" {ttl}" if ttl and ttl.replace(" ", "") not in r["규격"].replace(" ", "") else "") + ")"
        try:
            v = rail_verdict(rail_by_flight(f, r["기하"], lays), r["기하"], nm, r["수량"] or 0, note)
        except Exception as ex:
            v = {"판정": "검사 실패(확신 못 함)", "그려진 판": 0,
                 "경고": f"은 난간 선 판별 중 오류({type(ex).__name__})로 검사하지 못함",
                 "글": f"난간 선 판별 [검사 실패(확신 못 함)]: {nm} — 판별 중 오류({type(ex).__name__}). "
                       f"{(r['수량'] or 0):.1f}m 는 디딤판 기준, 단면 확인 필요. (길이·채택은 그대로)"}
        r["난간판정"] = v
        r["근거"] += " / " + v["글"]
        if v["경고"]:
            LAST_WARNINGS.append(f"계단 핸드레일: '{r['규격']}'(도곽 {f.index}) {v['경고']} → 난간 선 판별 [{v['판정']}]. "
                                 f"길이 {r['수량'] or 0:.1f}m 는 디딤판 기준이라 확신 못 함 → 단면도 확인")
    # 상식 검사 2: 도면에 적힌 계단실 이름 수와 읽은 계단 수
    names = set()
    for f in frames:
        for txt in [f.title or ""] + [t.text for t in f.texts if "계단" in t.text and len(t.text) <= 30]:
            k = _stair_key(txt)
            if k:
                names.add(k)
    got = {_stair_key(r["규격"]) for r in rows if r["수량"] is not None} - {None}
    n_rows = sum(1 for r in rows if r["수량"] is not None)
    # 한 단면 그림에 계단실 이름이 둘 함께 적혀 있으면(R현장'계단실 #1' 바로 옆에 '계단실 #2') 그 그림이 두 계단실을 함께 나타낸다
    if len(names) >= 2:
        for mname in sorted(names - got):
            src = None
            for f in frames:
                mt = [t for t in f.texts if _stair_key(t.text) == mname and len(t.text) <= 30]
                for r in rows:
                    if r.get("frame") is not f or r["수량"] is None or _stair_key(r["규격"]) is None:
                        continue
                    ot = [t for t in f.texts if _stair_key(t.text) == _stair_key(r["규격"]) and len(t.text) <= 30]
                    pairs = sum(1 for a_ in mt if any(abs(a_.cx - b_.cx) + abs(a_.cy - b_.cy) <= 5 * max(a_.y1 - a_.y0, b_.y1 - b_.y0, 1) for b_ in ot))
                    if pairs and pairs == len(mt):
                        src = r
                        break
                if src:
                    break
            if src:
                rows.append({"항목": "계단 핸드레일", "규격": f"{mname} ({src['규격']} 그림에 이름이 함께 적힘)", "단위": "M", "수량": src["수량"],
                             "근거": f"도곽 {src['도곽']}: '{mname}' 단면도가 따로 없고 {_stair_key(src['규격'])} 단면 그림의 이름표 옆에 '{mname}' 가 함께 적혀 있음 → 같은 그림이 두 계단실을 나타내는 것으로 보고 같은 길이를 한 번 더 셈 (확신 못 함 → 확인)",
                             "도곽": src["도곽"], "기하": src.get("기하"), "frame": src.get("frame")})
                if src.get("난간판정"):          # 같은 그림이므로 판별 결과도 같다
                    rows[-1]["난간판정"] = src["난간판정"]
                    rows[-1]["근거"] += f" / ({_stair_key(src['규격'])} 과 같은 그림) " + src["난간판정"]["글"]
                    if src["난간판정"]["경고"]:
                        LAST_WARNINGS.append(f"계단 핸드레일: '{mname}'({_stair_key(src['규격'])} 과 같은 그림, 도곽 {src['도곽']}) "
                                             f"{src['난간판정']['경고']} → 난간 선 판별 [{src['난간판정']['판정']}] → 단면도 확인")
                got.add(mname)
                n_rows += 1
                LAST_WARNINGS.append(f"계단 핸드레일: '{mname}' 는 단면도가 따로 없고 {_stair_key(src['규격'])} 그림에 이름이 함께 적혀 있어 같은 길이({src['수량']}m)로 한 번 더 셈 → 확인")
    if len(names) >= 2:
        miss = sorted(names - got)
        if miss and len(got) == n_rows:       # 읽은 계단 이름이 모두 '계단실#N' 꼴일 때만 어느 것이 빠졌는지 말할 수 있다
            LAST_WARNINGS.append(f"계단 핸드레일: 도면에 계단실 이름이 {len(names)}개({', '.join(sorted(names))}) 있는데 단면에서 읽은 것은 {len(got)}개 → 못 읽은 계단실: {', '.join(miss)}")
        elif n_rows < len(names) and len(got) != n_rows:
            LAST_WARNINGS.append(f"계단 핸드레일: 도면에 계단실 이름이 {len(names)}개({', '.join(sorted(names))}) 있는데 단면에서 읽은 계단은 {n_rows}개")
    # 상식 검사 3: 계단 하나의 핸드레일 길이는 한쪽 기준으로 계단 높이의 1.5~4배쯤이다
    for r in rows:
        g = r.get("기하")
        if g and r["수량"] is not None and not (1.3 <= r["수량"] / sides / g["H"] <= 4.5):
            LAST_WARNINGS.append(f"계단 핸드레일: '{r['규격']}' 길이 {r['수량']}m 가 계단 높이 {g['H']:.1f}m 에 비해 이상함(높이의 {r['수량'] / sides / g['H']:.1f}배) → 확인")
    try:
        unread = unread_stair_titles(frames, rows)
    except Exception as ex:
        unread = []
        LAST_WARNINGS.append(f"계단 핸드레일: 못 읽은 계단 단면도 검사 실패({type(ex).__name__}) → 계단 단면도를 모두 읽었는지 확인")
    part = ""
    if unread:
        part = (("계단 일부만 읽음" if any(r["수량"] is not None for r in rows) else "계단을 읽지 못함") + f" — 못 읽은 계단 단면도 {len(unread)}개: "
                + ", ".join(f"'{t}'({fn})" for t, fn in unread[:6]) + (" …" if len(unread) > 6 else ""))
        LAST_WARNINGS.append(f"계단 핸드레일: {part} → 그 계단은 길이·합계에 없음, 단면도 확인")
        for r in rows:
            if r["수량"] is not None:
                r["근거"] += " / " + part
        if not rows:
            rows.append({"항목": "계단 핸드레일", "규격": "", "단위": "M", "수량": None, "근거": part, "도곽": None})
    if not rows and cand:
        rows.append({"항목": "계단 핸드레일", "규격": "", "단위": "M", "수량": None,
                     "근거": "단면도 " + ", ".join(f.title for f in cand[:4]) + " 에서 계단 윤곽(디딤판·챌판 지그재그)을 찾지 못함", "도곽": None})
    return rows


# ---- 글자 기반 금속 항목 집계 (참고용) -------------------------------------------------------------
# 평면도에 이름이 적히는 금속 품목. 도면마다 표기가 달라 '글자 수'일 뿐이므로 근거에 도곽·층별 개수를 적어 사람이 확인하게 한다.
#   종류 "층합": 층마다 따로 있는 것 → 사용한 층 평면도의 글자 수를 층수 곱해서 더함
#   종류 "최대": 한 줄기가 여러 층을 지나는 것(선홈통) → 평면도 가운데 글자가 가장 많은 한 장의 수
#   (2026-11-30) 여섯째 값: 이 무늬에 걸리는 글은 그 줄에서 뺀다. 피난사다리(하향식 피난구)는 점검 사다리와 다른 물건이라
#   '옥상·점검 사다리' 에서 빼고 '피난사다리 표기(공종 미확정)' 줄로 따로 낸다(조사 docs/조사_배연창_사다리_우편함_2026-11-30.md 3절,
#   검토자 검토 A(1)). 견적 공종에 드는지는 사용자 답 대기(질문 47).
EVAC_LADDER = r"피\s*난\s*사\s*다\s*리"
INVENTORY = [
    ("옥상·점검 사다리", r"사다리", "EA", "층합", r"사다리", EVAC_LADDER),
    ("피난사다리 표기(공종 미확정)", EVAC_LADDER, "EA", "층합", r"피난\s*사다리"),
    ("집수정", r"집수정", "EA", "층합", r"집수정"),
    ("우편함", r"우편함", "EA", "층합", r"우편함"),
    ("카스토퍼", r"카\s*스\s*토\s*퍼|카스타퍼|CAR\s*STOP", "EA", "층합", r"카스토퍼|카스타퍼"),
    ("청소용 고리", r"청소\s*용?\s*고리", "EA", "층합", r"청소\s*용?\s*고리"),
    ("점검구", r"점검구", "EA", "층합", r"점검구"),
    ("상자홈통", r"상자\s*홈통", "EA", "최대", r"상자\s*홈통"),
    ("선홈통(개소)", r"선\s*홈통|(?<![A-Z])R\.?D\.?(?![A-Z])", "EA", "최대", r"선\s*홈통"),
]


def overlap_key(t, nd=2):
    """겹쳐 쓴 같은 글자를 알아보는 열쇠 (2026-11-30, 검토자 검토 B).
    같은 도곽 안에서 전체 원문(공백만 정규화)·방향·글자 크기·글자 외곽 네 좌표가 모두 같으면 같은 글자를 여러 번 겹쳐 쓴 것으로 본다.
    좌표는 소수 둘째 자리(0.01 도면 단위)까지 같아야 한다 — '일치'를 기본으로 하고, 겹쳐 쓴 실제 표본(R현장창호평면도 '피난사다리')에서
    좌표가 흔들리는 것이 확인되기 전에는 넓히지 않는다. 원문이 다르면('우편함' / '우편함 상세참조') 다른 글이다.
    도곽이 다르면 열쇠가 같아도 합치지 않는다(이 함수는 한 도곽 안에서만 쓴다)."""
    return (re.sub(r"\s+", " ", t.text or "").strip(), t.angle, round(t.size or 0, 3),
            round(t.x0, nd), round(t.y0, nd), round(t.x1, nd), round(t.y1, nd))


def dedupe_overlaps(ts):
    """한 도곽의 글자 목록 → (겹침을 하나로 남긴 목록, 뺀 개수)"""
    seen, out = set(), []
    for t in ts:
        k = overlap_key(t)
        if k in seen:
            continue
        seen.add(k)
        out.append(t)
    return out, len(ts) - len(out)


LAST_INVENTORY = []        # 마지막 집계의 도곽별 내역 (확인용): [{항목, 도곽, 제목, 층수, 원시, 병합}]


def keyword_inventory(plan_frames, rules=None):
    """plan_frames: [(도곽, 층 튜플, 태그)] (창호 집계에 쓴 층별 평면도). → [{항목, 규격, 단위, 수량, 근거}]
    2026-11-30: 한 도곽 안에 겹쳐 쓴 같은 글자는 한 번만 센다(overlap_key). 뺀 수는 근거에 '(원시 n, 겹친 글자 k 뺌)' 으로 적는다.
    다른 층·다른 도곽의 같은 글은 그대로 따로 센다. 평면도 범위(plan_frames)는 바꾸지 않았다."""
    rows = []
    LAST_INVENTORY.clear()
    for spec in INVENTORY:
        name, pat, unit, mode, est_pat = spec[:5]
        excl = re.compile(spec[5], re.I) if len(spec) > 5 and spec[5] else None
        rx = re.compile(pat, re.I)
        per = []            # (도곽 제목, 층수, 글자 수, 원시 글자 수)
        n_ex = 0
        for f, fl, _ in plan_frames:
            if mode == "최대":
                f = getattr(f, "split_of", f)      # v68 n14: 한 장 최다는 갈린 장도 장 전체(앞과 같게)
            hit = [t for t in f.texts if rx.search(t.text) and not (excl and excl.search(t.text))]
            if excl is not None:
                n_ex += sum(1 for t in f.texts if rx.search(t.text) and excl.search(t.text))
            if not hit:
                continue
            uniq, _ = dedupe_overlaps(hit)
            per.append((f.title, len(fl), len(uniq), len(hit)))
            LAST_INVENTORY.append({"항목": name, "도곽": getattr(f, "index", None), "제목": f.title, "층수": len(fl),
                                   "원시": len(hit), "병합": len(uniq)})
        if not per:
            continue
        if mode == "층합":
            q = sum(n * m for _, m, n, _ in per)
        else:
            q = max(n for _, _, n, _ in per)
        ev = ", ".join(f"{ti} {n}" + (f"(원시 {r}, 겹친 글자 {r - n} 뺌)" if r != n else "") + (f"×{m}층" if m > 1 else "")
                       for ti, m, n, r in per)
        if mode == "최대":
            best = max(per, key=lambda p: p[2])
            ev += f" → 최다 한 장: {best[0]}"
        rows.append({"항목": name, "규격": "글자 수(참고)", "단위": unit, "수량": q,
                     "근거": f"평면도 글자 '{name.split('(')[0]}' {'층별 합' if mode == '층합' else '최다 한 장'}: {ev}"
                             + (f" (피난사다리 글자 {n_ex}개는 빼고 '피난사다리 표기(공종 미확정)' 줄로 따로)" if n_ex and spec[5] == EVAC_LADDER else ""),
                     "견적패턴": est_pat})
    return rows
