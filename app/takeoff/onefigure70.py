"""v70: 한 그림의 위와 아래(또는 그림 옆 빈자리)에 치수를 두 번 적은 것을 '두 줄로 나눠 그린 그림'으로 보고 폭을 두 번 더하지 않게 한다.
rules.json '일람표칸'.'한그림두치수줄'. 펼쳐 그린 그림의 줄 합(schedule2.development_width)에 넣기 전에, 다른 줄의 가로 범위 안에 드는 줄이
  (가) 위 줄과의 사이에 양 끝 창틀 세로선이 이어지고(사이의 60% 이상) 그 반대쪽에는 자기 그림(300 이상 세로선)이 없거나
  (나) 그림 높이 치수(끊기지 않고 이어진 세로 치수) 구간의 안쪽에 놓여 있으면
따로 그린 그림의 줄이 아니라고 보고 뺀다. 어느 쪽도 아니면 앞 버전대로 더한다."""

TOL = 60                       # 같은 줄로 보는 어긋남(schedule2.CHAIN_LINE_TOL 과 같음)


def _runs(spans, gap):
    out = []
    for a, b in sorted(spans):
        if out and a - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _row(r):
    x0, x1 = min(d["span"][0] for d in r), max(d["span"][1] for d in r)
    return x0, x1, min(d["ty"] for d in r), max(d["ty"] for d in r)


def repeated(rows, dims, segments, cell):
    """rows: 줄마다 더할 가로 치수 목록(위→아래). 돌려주는 값: 빼야 할 줄 번호 집합"""
    if len(rows) < 2:
        return set()
    left, top, right, bottom = cell
    at = [_row(r) for r in rows]
    unit = [abs(d["span"][1] - d["span"][0]) / d["val"] for r in rows for d in r if d["val"]]
    k = sorted(unit)[len(unit) // 2]                                    # 도면 길이 / mm
    vs = [(g[0], min(g[1], g[3]), max(g[1], g[3])) for g in segments
          if abs(g[0] - g[2]) <= .004 * abs(g[1] - g[3]) and abs(g[1] - g[3]) >= 30 * k and left <= g[0] <= right]
    tall = {}
    for d in dims:
        if d["o"] == "v":
            tall.setdefault(round(d["tx"] / max(TOL * k, 1e-9)), []).append((min(d["span"]), max(d["span"])))
    tall = [r for v in tall.values() for r in _runs(v, 20 * k)]
    out = set()
    for j, (b0, b1, by0, by1) in enumerate(at):
        for i, (a0, a1, ay0, ay1) in enumerate(at):
            m = max(30 * k, .01 * (a1 - a0))
            if i == j or i in out or b0 < a0 - m or b1 > a1 + m or (b1 - b0 >= a1 - a0 - m and j < i):
                continue
            if any(v0 + m < by0 and by1 < v1 - m and not v0 + m < ay0 < v1 - m for v0, v1 in tall):
                out.add(j)
                break
            lo, hi = (ay1, by0) if ay1 < by0 else (by1, ay0)
            ends = [_runs([(max(y0, lo), min(y1, hi)) for x, y0, y1 in vs if abs(x - e) <= m and y1 > lo and y0 < hi], 100 * k) for e in (b0, b1)]
            if not all(r and max(q[1] - q[0] for q in r) >= .6 * (hi - lo) for r in ends):
                continue
            far = (by1, min([y for _, _, y, _ in at if y > by1 + TOL * k] + [bottom])) if by0 > ay1 else (max([y for _, _, _, y in at if y < by0 - TOL * k] + [top]), by0)
            # 그 줄을 가로질러 지나가는 선(기둥 중심선)은 자기 그림이 아니다
            if not any(b0 - m <= x <= b1 + m and y0 >= far[0] - m and y1 <= far[1] + m and y1 - y0 >= 300 * k for x, y0, y1 in vs):
                out.add(j)
                break
    return out


def strip(dims, rows, sheet, cell):
    """(더할 치수, 뺀 줄 글 또는 '')"""
    drop = repeated(rows, dims, sheet.segments, cell)
    if not drop:
        return dims, ""
    ys = [min(d["ty"] for d in r) for r in rows]
    cut = [(ys[j] - TOL, ys[j + 1] - TOL if j + 1 < len(ys) else float("inf")) for j in drop]
    said = " / ".join("+".join(f"{d['val']:,.0f}" for d in rows[j]) for j in sorted(drop))
    return [d for d in dims if d["o"] != "h" or not any(a <= d["ty"] < b for a, b in cut)], said
