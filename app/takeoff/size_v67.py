"""v67 갈래 b1: 일람표 그림에서 크기를 읽는 자리의 보완(schedule2 가 부른다). 모두 rules.json '일람표칸' 스위치로 켜고 끈다.
근거가 모자라면 None/False 를 돌려 앞 버전 동작 그대로 둔다."""
import re

# 창틀 칸 안에 적힌 고정 표시(아는 글만): 'F', 'FIX', '고정' …
# 검토자 검수 1(2026-12-26): 'G1'·'AG-3'·'TG1' 같은 글은 유리 기호일 수도, 보·그릴창·유리난간 부호일 수도 있어 근거로 쓰지 않는다.
# 원 안에 든 글(축선 기호 'F')도 쓰지 않는다.
PANE_MARK = re.compile(r"^(?:F|FIX|FIXED|F\.I\.X|고정|고정창)$", re.I)


FLOOR_MARK = re.compile(r"^F\.?\s?L\.?$", re.I)


BUBBLE = 10          # 글 크기의 이 배수까지의 원 안에 든 글은 축선·부호 기호(검토자 2차 b1r-6: 5배 원 안의 F)


def _num(d):
    """치수의 적힌 값(disp 가 숫자가 아니면 val)."""
    v = d.get("disp")
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else d["val"]


def _in_bubble(sheet, t):
    """글이 작은 원 안에 들어 있는가(축선·부호 기호)."""
    cx, cy = (t.x0 + t.x1) / 2, (t.y0 + t.y1) / 2
    big = BUBBLE * max(t.x1 - t.x0, t.y1 - t.y0, 1e-9)
    for c in getattr(sheet, "circles", None) or ():
        if c[2] <= big and (c[0] - cx) ** 2 + (c[1] - cy) ** 2 <= c[2] ** 2:
            return True
    return False


def pane_marks(sheet, x0, x1, y0, y1, texts=None, pad=0.0):
    """네모 안(글 가운데가 안에 든 것)의 고정 표시 글 목록. texts 를 주면 그 목록에서만 찾는다(미리 걸러 둔 칸 안 글).
    pad: 위·아래 경계에서 이만큼 안쪽에 든 글만(경계 위에 놓인 글을 양쪽 조각의 근거로 쓰지 않게, 검토자 2차 b1r-6)."""
    out = []
    for t in (getattr(sheet, "texts", None) or ()) if texts is None else texts:
        cx, cy = (t.x0 + t.x1) / 2, (t.y0 + t.y1) / 2
        if x0 <= cx <= x1 and y0 + pad <= cy <= y1 - pad and PANE_MARK.match((t.text or "").strip()) and not _in_bubble(sheet, t):
            out.append(t)
    return out


def texts_in(sheet, x0, x1, y0, y1):
    """네모 안에 가운데가 든 글(빈 글 제외)."""
    return [t for t in getattr(sheet, "texts", None) or () if (t.text or "").strip()
            and x0 <= (t.x0 + t.x1) / 2 <= x1 and y0 <= (t.y0 + t.y1) / 2 <= y1]


def _side(d):
    """치수선 자리(px 가 없거나 비었으면 tx)."""
    v = d.get("px")
    return v if v is not None else d.get("tx")


def _unit(ds):
    """그림 좌표 / mm (치수의 그려진 길이 ÷ 적힌 값의 가운데 값). 1:1 로 그린 그림은 1. mm 로 정한 한계값을 좌표에 견줄 때 곱한다(검토자 검수 8)."""
    r = sorted((d["span"][1] - d["span"][0]) / d["val"] for d in ds if d.get("val", 0) > 0 and d["span"][1] - d["span"][0] > 0)
    return r[(len(r) - 1) // 2] if r else 1.0


def opts(sheet):
    """이 장의 v67 스위치 묶음(rules '일람표칸'). 규칙표가 없으면(단위 시험의 맨 장) 모두 꺼짐 = v66 동작."""
    r = getattr(sheet, "sched_rules", None) or {}
    o = {k: r.get(k) for k in ("이어진치수합유지", "전체치수유지", "창틀없는아래구간제외", "창틀치수밖끝잰값", "창틀없는세로구간제외", "위좁은띠유지", "높은부분유지", "문위고정창유지", "이어진전체치수") if r.get(k)}
    if o:
        o["_sheet"] = sheet
    return o


def chain_tight(good, tol, gaps, lines=None, bands=(), sheet=None, is_door=False):
    """(1) 높이를 '이어진 세로 치수 합'으로 정했을 때, 그 사슬의 치수가 모두 창틀 바깥 세로선에 양 끝까지 닿아 있는가.
    W현장 AW-202: 위 고정칸 520 + 아래 2,480 = 3,000 인데, 2,480 이 합의 80% 를 넘는다는 이유로 낱개 치수로 바뀌던 것.
    사슬은 schedule2._chain_or_max 가 고르는 것과 같은 방법(가장 큰 치수와 같은 쪽 치수선)으로 다시 찾는다.
    gaps(d) = 치수 d 의 양 끝에서 창틀 세로선이 모자라는 길이 (아래, 위). 반환: (사슬 치수 목록, '표시'|'문틀칸') 또는 None
    검토자 검수(2026-12-26) 6·7·8: 문의 '문틀칸' 은 큰 조각의 위쪽 조각에만(아래는 바닥 단차·문턱) 그리고 바깥 끝에 틀 가로선이 있을 때만,
    '경계에 가로틀이 없어 큰 칸이 이어짐' 은 큰 조각과 맞닿고 양쪽 끝 띠가 다 덮는 조각에만(문의 아래 조각은 안 됨), 한계값은 그림 축척으로 환산."""
    from . import schedule2 as S
    if not good or lines is None or len(bands) < 2:
        return None
    if any(_side(d) is None or "tx" not in d or "o" not in d for d in good):      # schedule2.chain_sums 는 tx 열쇠가 있어야 돈다
        return None
    dmax = max(good, key=lambda d: d["val"])
    u = _unit(good)
    near = max(dmax["val"] * 0.25, tol * 10) * u
    same = [d for d in good if d["o"] == dmax["o"] and abs(_side(d) - _side(dmax)) <= near]
    sums = S.chain_sums(same, members=True)
    if not sums:
        return None
    tot, mem = max(sums, key=lambda x: x[0])
    if len(mem) < 2 or tot <= int(round(dmax["val"])) + tol:
        return None
    for d in mem:
        g_ = gaps(d)
        if not g_ or max(g_) > max(30, d["val"] * 0.003) * u:
            return None
    # 창틀 바깥 세로선이 사슬의 양 끝에서 끝나야 한다(양쪽 끝 띠 모두). 사슬 밖으로 더 나가는 선은 벽·개구부 선이다
    # (L현장 AG-3: 그릴 600 아래 2,850 은 벽 구간인데 벽 선이 위아래로 길게 지나감)
    bands = sorted(bands)
    c0, c1 = min(d["span"][0] for d in mem), max(d["span"][1] for d in mem)
    e = max(30 * u, (c1 - c0) * 0.003) + lines.tol * 0.5      # 문턱 30 이 바닥선 아래로 그려진 문틀(W현장 FSD)까지는 같은 끝으로 본다
    ends, whole = [], 0
    for a_, b_ in bands:
        vs = [(a, b) for x, a, b in lines.v if a_ <= x <= b_ and b > c0 + e and a < c1 - e]
        if not vs:
            return None
        lo, hi = min(a for a, _ in vs), max(b for _, b in vs)
        if lo < c0 - e or hi > c1 + e:
            return None
        ends.append((lo, hi))
        whole += abs(lo - c0) <= e and abs(hi - c1) <= e
    if not whole:                           # 한쪽 끝 띠는 사슬 전체를 덮어야 한다(다른 쪽은 단이 져 짧을 수 있다)
        return None
    # 가장 큰 조각 말고 나머지 조각(위 고정칸 등)이 창틀 칸이라는 근거: 그 칸 안에 고정 표시 글(F 등).
    # 문은 표시가 없어도 위 칸 안에 안쪽 틀 가로선이 있으면(문 위 판넬) 합으로 내되 '문틀칸' 으로 알린다.
    # 근거가 없으면(셔터 상자 등) 앞 버전 그대로.
    main = max(mem, key=lambda d: d["val"])
    m0, m1 = main["span"]
    x0, x1 = min(a for a, _ in bands), max(b for _, b in bands)
    box = texts_in(sheet, x0, x1, c0, c1) if sheet is not None else []
    kind = "표시"
    for d in mem:
        if d is main:
            continue
        a, b = d["span"]
        m = max(lines.tol * 2, (b - a) * 0.04)
        if sheet is not None and pane_marks(sheet, x0, x1, a, b, box, min(m, (b - a) * 0.25)):
            continue
        above, below = abs(b - m0) <= m, abs(a - m1) <= m
        covers = all(lo <= a + e and hi >= b - e for lo, hi in ends)       # 양쪽 끝 띠의 세로선이 이 조각을 다 덮는가
        # 큰 조각과 만나는 경계에 가로 틀이 거의 없다(폭의 절반 미만) = 표시가 있는 큰 칸이 이 조각까지 이어져 있다.
        # 큰 조각과 맞닿은 조각이고 양쪽 끝 띠의 세로선이 이 조각을 다 덮을 때만(한쪽만 덮으면 단이 진 창의 셔터 상자일 수 있다), 문의 아래 조각은 안 됨
        if (above or below) and not (is_door and below) and covers:
            yb = b if above else a
            def hcov(yy):
                cov = sorted((max(p, x0), min(q, x1)) for y, p, q in lines.h if abs(y - yy) <= m and q > x0 and p < x1)
                tot_, end = 0.0, x0
                for p, q in cov:
                    tot_ += max(0.0, q - max(p, end))
                    end = max(end, q)
                return tot_
            got = hcov(yb)
            # 검토자 2차 b1r-6: 이 조각의 바깥 끝이 가로 틀선으로 닫혀 있고(폭의 70%) 조각 안에 사선·원(벽 해치·셔터 상자)이 없을 때만
            yo = a if above else b
            shut = hcov(yo) >= 0.7 * (x1 - x0)
            if got < 0.5 * (x1 - x0) and shut and S._drawn_in_box(lines, x0, x1, a + 5 * u, b - 5 * u) is False \
                    and sheet is not None and pane_marks(sheet, x0, x1, m0, m1, box, min(m, (m1 - m0) * 0.25)):
                continue
        if not is_door or not above or not covers:      # 문틀칸도 양쪽 끝 띠가 다 덮을 때만(검토자 2차 b1r-5)
            return None
        # 문 위 칸: 바깥 끝(위)에 틀 가로선이 있고, 거기서 틀 두께(120) 안에 안쪽 틀 가로선이 있고, 사선·원이 없다
        raw = getattr(lines, "raw", None)
        if raw is None:
            return None
        wid = x1 - x0
        ex = max(lines.tol * 2, 30 * u)                 # 이보다 길게 창 폭 밖으로 나간 가로선은 천장선·슬래브선이다(검토자 2차 b1r-5)
        fits = lambda p, q: min(q, x1) - max(p, x0) >= 0.7 * wid and p >= x0 - ex and q <= x1 + ex
        if not any(abs(y - a) <= lines.tol and fits(p, q) for y, p, q in lines.h):
            return None
        rows_ = [p for p in raw if abs(p[1] - p[3]) <= u and a + 5 * u < p[1] < b - 5 * u
                 and min(max(p[0], p[2]), x1) - max(min(p[0], p[2]), x0) >= 0.5 * wid]
        inner = [p for p in rows_ if abs(p[1] - a) <= 120 * u and fits(min(p[0], p[2]), max(p[0], p[2]))]
        if not inner or S._drawn_in_box(lines, x0, x1, a + 5 * u, b - 5 * u) is not False:
            return None
        if any(not fits(min(p[0], p[2]), max(p[0], p[2])) and max(p[0], p[2]) - min(p[0], p[2]) > wid + 2 * ex for p in rows_):
            return None                                 # 칸 안을 창 폭보다 길게 지나가는 가로선(천장 몰딩·슬래브 두께 선)
        ys_ = sorted(p[1] for p in rows_)
        if sum(1 for i_, y in enumerate(ys_) if i_ == 0 or y - ys_[i_ - 1] > 2 * u) > DOOR_HEAD_ROWS:
            return None                                 # 되풀이되는 가로 살(루버·셔터 슬랫)
        kind = "문틀칸"
    return mem, kind


UP_LOOK = 400            # 아래 빈 구간 판정: 사슬 위 끝에서 이만큼 위까지 창틀 선이 더 있는지 본다
DOOR_HEAD_ROWS = 4       # 문 위 판넬 칸 안의 가로선 줄 수 상한(위·아래 안쪽 틀선 두 줄씩). 넘으면 루버·셔터 살로 본다


def _chain_mem(good, tol):
    """schedule2._chain_or_max 가 높이로 고른 사슬의 치수 목록(없으면 None)."""
    from . import schedule2 as S
    if not good or any(_side(d) is None or "tx" not in d for d in good):
        return None
    dmax = max(good, key=lambda d: d["val"])
    near = max(dmax["val"] * 0.25, tol * 10) * _unit(good)
    same = [d for d in good if d["o"] == dmax["o"] and abs(_side(d) - _side(dmax)) <= near]
    sums = S.chain_sums(same, members=True)
    if not sums:
        return None
    tot, mem = max(sums, key=lambda x: x[0])
    if len(mem) < 2 or tot <= int(round(dmax["val"])) + tol:
        return None
    return sorted(mem, key=lambda d: d["span"][0])


def below_blank(lines, good, tol, x_lo, x_hi, sheet=None):
    """(5) 높이를 '이어진 세로 치수 합'으로 정했는데 아래쪽 조각에는 아무것도 그려져 있지 않은 그림(V현장 AG-2: 그릴 800 + 바닥까지 560).
    양옆 세로선이 벽 개구부 선이라(창 위로도 길게 지나감) 빈 구간까지 '창틀 선이 덮는 치수'로 읽히던 것.
    조건(모두): 양옆 세로선이 사슬 위 끝보다 한참(100 과 사슬의 5% 중 큰 값) 위로 지나간다(벽 선),
    아래쪽 조각의 안(양옆 선에서 10 안쪽)에 가로선·세로선·사선·원이 하나도 없다, 남는 조각마다 안쪽에 자기 세로선이 두 자리 이상 있다(창틀이 그려짐),
    남는 조각과 빈 조각의 경계에 폭의 90% 이상을 덮는 가로선이 있다.
    검토자 검수(2026-12-26) 4·8: 아래 조각 안에 글이 하나라도 있으면(고정 표시 F 등) 빈 구간이 아니다. 아래 끝이 폭에 꼭 맞는 가로선으로 닫혀 있고
    양옆 선이 그 아래로 더 내려가지 않으면(얇게 그린 창틀) 빼지 않는다. mm 한계값은 그림 축척으로 환산한다.
    반환 (남는 치수 목록, 빈 치수 목록) 또는 None"""
    raw = getattr(lines, "raw", None)
    mem = _chain_mem(good, tol)
    if raw is None or not mem or sheet is None:          # 글을 볼 수 없으면 판정하지 않는다(검토자 2차 b1s-7)
        return None
    u = _unit(mem)
    if not u or u <= 0:
        return None
    t2 = lines.tol * 2
    in_ = 10 * u
    xa, xb = x_lo + t2 + in_, x_hi - t2 - in_
    if x_hi - x_lo <= 40 * u or xa >= xb:
        return None
    c0, c1 = mem[0]["span"][0], mem[-1]["span"][1]
    over = max(100 * u, 0.05 * (c1 - c0))
    walls = []
    for xe in (x_lo + t2, x_hi - t2):                       # x_lo·x_hi 는 폭 치수 끝에서 선 판독 허용치 2배만큼 넓힌 값
        w_ = [x for x, a, b in lines.v if abs(x - xe) <= t2 and a <= c0 - over and b >= c1 - t2]
        if not w_:
            return None
        walls += w_
    # 검토자 2차 b1s-2: 양옆 벽 선 가까이(안쪽 여백 10 안)에 얇게 그린 틀선도 '그려진 것' 이다. 벽 선 자신(같은 자리의 세로선)만 뺀다
    mg = max(2 * u, lines.tol * 0.5)
    wide = [sg for sg in raw if max(sg[0], sg[2]) > x_lo and min(sg[0], sg[2]) < x_hi and max(sg[1], sg[3]) > c0 and min(sg[1], sg[3]) < c1]

    def thin(a, b):
        """조각 [a, b] 안에 벽 선 말고 그려진 선이 있는가(경계선 자신은 빼고, 여백 없이)."""
        for p, q, r, s in wide:
            if max(q, s) <= a + mg or min(q, s) >= b - mg:
                continue
            if abs(p - r) <= u and any(abs(p - wx) <= 1.5 * u for wx in walls):
                continue                                  # 벽 선
            if abs(q - s) <= u and (min(p, r) >= x_hi - t2 - mg or max(p, r) <= x_lo + t2 + mg):
                continue                                  # 벽 선 바깥쪽의 가로선
            return True
        return False
    near = [sg for sg in raw if max(sg[0], sg[2]) > xa and min(sg[0], sg[2]) < xb and max(sg[1], sg[3]) > c0 and min(sg[1], sg[3]) < c1]   # 칸 안 선만 한 번 거른다
    circ = [c for c in (getattr(lines, "circles", None) or ()) if c[0] + c[2] > xa and c[0] - c[2] < xb and c[1] + c[2] > c0 and c[1] - c[2] < c1]
    words = [t for t in texts_in(sheet, x_lo, x_hi, c0, c1) if not FLOOR_MARK.match(t.text.strip())] if sheet is not None else []   # 바닥 표시 'F.L' 은 빈 구간에도 적힌다

    def inside(a, b):
        """조각 [a, b] 의 안쪽에 그려진 선분 목록(세로선만 따로). 조각이 너무 낮아 안쪽을 볼 수 없으면 None."""
        ya, yb = a + in_, b - in_
        if ya >= yb:
            return None
        got, vert = [], set()
        for p, q, r, s in near:
            if max(p, r) <= xa or min(p, r) >= xb or max(q, s) <= ya or min(q, s) >= yb:
                continue
            got.append((p, q, r, s))
            if abs(p - r) <= u:
                vert.add(round(p / (5 * u)))
        if any(c[1] + c[2] > ya and c[1] - c[2] < yb for c in circ):
            got.append(None)
        return got, vert

    # 사슬의 위 끝 바로 위(벽 선이 지나가는 구간)에는 아무것도 그려져 있지 않아야 한다: 거기에 창틀이 더 있으면 이 사슬은 창의 일부만 잰 것이다
    # (검토자 2차 뒤 저장 묶음 확인: 위 600 칸 + 1,200 칸 창에서 1,200+950 사슬만 보고 1,200 으로 읽던 그림)
    um = max(in_, t2) + u                        # 창틀에서 10 떨어진 벽 개구부 위 선은 틀이 아니다
    for p, q, r, s in raw:                       # 가로·세로선만(위 끝에 걸친 지시선 사선은 틀이 아니다), 폭 밖으로 양쪽 다 나가는 가로선(개구부·층 선)은 빼고
        if (abs(p - r) <= u or abs(q - s) <= u) and max(p, r) > xa and min(p, r) < xb and max(q, s) > c0 - UP_LOOK * u and min(q, s) < c0 - um \
                and not (abs(q - s) <= u and min(p, r) < x_lo and max(p, r) > x_hi):
            return None
    drop = []
    for d in reversed(mem):
        a, b = d["span"]
        seen = inside(a, b)
        if seen is None or seen[0] or any(a <= (t.y0 + t.y1) / 2 <= b for t in words) or thin(a, b):
            break
        if drop and any(abs(q - s) <= u and abs(q - b) <= t2 and min(max(p, r), xb) - max(min(p, r), xa) > 0 for p, q, r, s in wide):
            break                                # 빼려는 두 조각 사이 경계에 가로선이 있다 = 아래 조각이 나뉘어 그려져 있다(검토자 2차 b1s-2)
        drop.insert(0, d)
    keep = [d for d in mem if not any(d is x for x in drop)]
    if not drop or not keep:
        return None
    for d in keep:
        seen = inside(*d["span"])
        if seen is None or len(seen[1]) < 2:
            return None
    yb_ = drop[0]["span"][0]
    wid = x_hi - x_lo

    def hcover(y):
        """높이 y 의 가로선이 폭 [x_lo, x_hi] 를 덮는 길이, 그리고 그 선들이 폭 밖으로 나간 길이의 최댓값."""
        cov = sorted((p, q) for yy, p, q in lines.h if abs(yy - y) <= t2 and q > x_lo and p < x_hi)
        tot, end, out = 0.0, x_lo, 0.0
        for p, q in cov:
            tot += max(0.0, min(q, x_hi) - max(p, end))
            end = max(end, min(q, x_hi))
            if min(q, x_hi) - max(p, x_lo) >= 0.5 * wid:          # 폭을 실제로 지나가는 선만(이웃 선의 끝이 걸친 것은 바닥선이 아니다)
                out = max(out, x_lo - p, q - x_hi)
        return tot, out

    if hcover(yb_)[0] < 0.9 * wid:
        return None
    tot, out = hcover(c1)
    if tot >= 0.9 * wid and out <= t2 and not any(abs(x - xe) <= t2 and b > c1 + t2 * 2 for xe in (x_lo + t2, x_hi - t2) for x, a, b in lines.v):
        return None                          # 아래 끝이 폭에 꼭 맞게 닫힌 틀(바닥선은 폭 밖으로 나가고, 벽 선은 더 내려간다)
    return keep, drop


def lines_circle(lines, x0, x1, y0, y1):
    return any(cx + r > x0 and cx - r < x1 and cy + r > y0 and cy - r < y1 for cx, cy, r in (getattr(lines, "circles", None) or ()))


def whole_chain(first, vb, good, sheet, x_lo, x_hi, tol):
    """v70: whole_dim 이 찾은 전체 치수 first 의 위아래로 같은 치수선에 전체 치수가 이어져 있고(층마다 하나씩 2,700 + 5,100), 그것도
    같은 조건(안의 치수들이 꼭 채우고, 창틀 선이 덮는 조각이 있고, 못 덮는 조각마다 고정 표시)이면 함께 쓴다. 반환 (전체 치수 목록 위→아래, 창틀 선 없는 조각)"""
    ct = tol * _unit(vb)
    got, off = [first[0]], list(first[1])
    rest = [d for d in vb if d is not first[0] and not any(d is g for g in good) and abs(d["tx"] - first[0]["tx"]) <= ct]
    rest.sort(key=lambda d: (-d["val"], d["span"]))        # 긴 치수부터(목록 순서와 무관하게)
    grew = True
    while grew:
        grew = False
        for d in rest:
            if any(d is g for g in got) or not (abs(d["span"][1] - got[0]["span"][0]) <= ct or abs(d["span"][0] - got[-1]["span"][1]) <= ct):
                continue
            more = whole_dim([x for x in vb if d["span"][0] - ct <= x["span"][0] and x["span"][1] <= d["span"][1] + ct], good, sheet, x_lo, x_hi, tol)
            if more and more[0] is d:
                got = sorted(got + [d], key=lambda x: x["span"][0])
                off += more[1]
                grew = True
    return got, off


def whole_dim(vb, good, sheet, x_lo, x_hi, tol):
    """(4) 창틀 세로선이 안 보이는 구간의 치수를 높이에서 뺐는데, 그 구간까지 잰 전체 치수가 따로 적혀 있고 그 구간에 고정 표시가 있는 그림
    (U현장 AW-1: 1,400+1,200+1,100 구간에 창틀 선이 없어 10,000 → 6,300 으로 읽던 것. 위 세 줄에도 F 표시가 있다).
    조건(모두): 창틀 선이 덮지 않는 세로 치수가 있다, 전체 치수 하나의 구간을 한 치수선의 이어진 치수들이 꼭 채우고 합이 전체 치수와 같다
    (치수선은 schedule2.chain_sums 가 가른다), 그 사슬에서 창틀 선이 덮지 않는 조각마다 그 높이 구간(폭 안)에 고정 표시 글이 있다, 덮는 조각이 하나 이상 있다.
    반환 (전체 치수, 창틀 선이 없는 조각 목록) 또는 None"""
    from . import schedule2 as S
    bad = [d for d in vb if not any(d is g for g in good)]
    if not bad or not good or sheet is None or any("tx" not in d or _side(d) is None for d in vb):
        return None
    ct = tol * _unit(vb)                          # tol 은 mm, 좌표에 견줄 때는 그림 축척으로 환산(검토자 2차 b1r-4)
    marks = pane_marks(sheet, x_lo, x_hi, min(d["span"][0] for d in vb), max(d["span"][1] for d in vb))
    if not marks:
        return None
    gid = {id(g) for g in good}
    for T in sorted(bad, key=lambda d: -d["val"])[:12]:
        t0, t1 = T["span"]
        inner = [d for d in vb if d is not T and d["span"][0] >= t0 - ct and d["span"][1] <= t1 + ct]
        if len(inner) < 2:
            continue
        for tot, mem in S.chain_sums(inner, members=True):
            if len(mem) < 2 or abs(tot - T["val"]) > max(3, tol):
                continue
            mem = sorted(mem, key=lambda d: d["span"][0])
            if abs(mem[0]["span"][0] - t0) > ct or abs(mem[-1]["span"][1] - t1) > ct:
                continue
            off = [d for d in mem if id(d) not in gid]
            on = [d for d in mem if id(d) in gid]
            if not off or not on:
                continue
            if all(pane_marks(sheet, x_lo, x_hi, d["span"][0], d["span"][1], marks, min(ct, (d["span"][1] - d["span"][0]) * 0.25)) for d in off):
                return T, off
    return None


def unfolded_short(sheet, region, width, dims):
    """(6) 모서리 각도 표시(90°)가 있는 펼친 그림인데 읽은 폭이 그림에 비해 훨씬 짧은가.
    V현장 ACW-1: 가로 5,100+10,700+21,700+9,350 = 46,850 을 펼쳐 그렸는데 가로 총치수가 없어 한 줄의 작은 치수 합 15,800 을 폭으로 읽었다.
    판정: 칸 안 고정 표시 글(F 등) 가운데 서로 이어져 놓인(사이가 읽은 폭 이하) 6개 이상이 놓인 가로 범위(그림 길이 × 치수 축척)가 읽은 폭의 1.5배를 넘는다.
    검토자 검수(2026-12-26) 12: 가로로 멀리 떨어진 표시(같은 칸의 평면 그림·범례)는 한 그림으로 치지 않고, 가로 치수의 축척이 섞여 있으면 판정하지 않는다.
    반환: 표시가 놓인 가로 범위(mm, 대략) 또는 None"""
    if not region or len(region) < 4 or not width:
        return None
    l, t, r, b = region[:4]
    marks = sorted(pane_marks(sheet, l, r, t, b), key=lambda m: m.x0)
    if len(marks) < 6:
        return None
    sc = sorted(d["val"] / (d["span"][1] - d["span"][0]) for d in dims if d.get("o") == "h" and d.get("val", 0) >= 300 and d["span"][1] - d["span"][0] > 0)
    if not sc or sc[-1] > sc[0] * 1.2:
        return None
    s = sc[(len(sc) - 1) // 2]
    runs, cur = [], [marks[0]]
    for m in marks[1:]:
        if (m.x0 - cur[-1].x1) * s > width:
            runs.append(cur)
            cur = [m]
        else:
            cur.append(m)
    runs.append(cur)
    best = max(runs, key=len)
    if len(best) < 6:
        return None
    spread = (max(m.x1 for m in best) - min(m.x0 for m in best)) * s
    return spread if spread > 1.5 * width else None


def side_overrun(lines, hs, d, y0, y1, sheet=None):
    """(7) 폭으로 고른 가로 치수 d 의 한쪽 끝에는 창틀이 없는 구간이 있고(그 구간만 잰 치수가 적혀 있음), 반대쪽 끝에서는 창틀이 치수 끝을
    조금 지나 끝나는 그림(E현장 ACW-1: 22,200 가운데 한쪽 800 은 창틀 없음, 반대쪽은 창틀이 187 더 나감 — 187 은 치수가 없다).
    창틀 길이를 그림에서 잰 값으로 돌려준다(적힌 치수로는 만들 수 없는 값이라 '잰 값' 으로 표시해야 한다).
    조건(모두): 창틀 위 끝·아래 끝 가로선(끝마다 한 높이의 선)이 같은 구간 [fa, fb] 에 그려져 있다(90% 이상), 한쪽 끝은 d 안쪽에서 끝나고
    그 빈 구간을 꼭 맞게 잰 치수(100 이상, 적힌 값이 그려진 길이와 같은 축척)가 있으며 빈 구간 안에 선·원·글이 없다,
    반대쪽 끝은 d 밖으로 나가되 그 길이가 d 의 3% 이하이고 선 판독 허용치보다 길며 그 끝에 창틀 세로선이 있다(검토자 검수 10).
    반환 (잰 창틀 길이 mm, 빈 구간 치수, 지나간 길이 mm) 또는 None"""
    if not getattr(lines, "tol", 0) or not d.get("val") or sheet is None:      # 글을 볼 수 없으면 판정하지 않는다(검토자 2차 b1s-7)
        return None
    tol = lines.tol * 0.5
    d0, d1 = d["span"]
    if y1 - y0 <= tol * 4 or d1 - d0 <= 0:
        return None
    sc = d["val"] / (d1 - d0)
    e = min(max(lines.tol * 6, 0.06 * (y1 - y0)), (y1 - y0) / 3)      # 위·아래를 찾는 범위가 겹치지 않게(검토자 2차 b1s-5)
    ends, ys = [], []
    for a_, b_ in ((y0 - tol, y0 + e), (y1 - e, y1 + tol)):
        rows = {}
        for y, a, b in lines.h:
            if a_ <= y <= b_ and b > d0 + tol and a < d1 - tol and (b - a) < 1.05 * (d1 - d0):
                key = next((k for k in rows if abs(k - y) <= tol), y)
                rows.setdefault(key, []).append((a, b))
        best = by_ = None
        for key_, xs in rows.items():                # 높이가 다른 선은 이어 붙이지 않는다: 한 높이의 선들만으로 90% 를 덮어야 한다
            xs.sort()
            fa, fb = xs[0][0], max(b for _, b in xs)
            cov, cb = 0.0, fa
            for a, b in xs:
                cov += max(0.0, b - max(a, cb))
                cb = max(cb, b)
            if cov >= 0.9 * (fb - fa) and (best is None or fb - fa > best[1] - best[0]):
                best, by_ = (fa, fb), key_
        if best is None:
            return None
        ends.append(best)
        ys.append(by_)
    (fa, fb), (ga, gb) = ends
    if abs(fa - ga) > tol or abs(fb - gb) > tol or ys[1] - ys[0] < 0.5 * (y1 - y0):      # 선 하나를 위·아래 틀선으로 두 번 읽지 않는다
        return None
    lim = 0.03 * (d1 - d0)
    # 검토자 2차 b1s-5: 지나간 길이는 선 판독 허용치보다 길어야 한다(허용치 안의 차이는 원래 끝 세로선과 가를 수 없다)
    if lines.tol < d0 - fa <= lim and fb < d1 - tol:
        over, g0, g1, far, near_ = d0 - fa, fb, d1, fa, d0
    elif lines.tol < fb - d1 <= lim and fa > d0 + tol:
        over, g0, g1, far, near_ = fb - d1, d0, fa, fb, d1
    else:
        return None
    gd = [o for o in hs if o is not d and o.get("val") is not None and abs(o["span"][0] - g0) <= tol and abs(o["span"][1] - g1) <= tol and o["val"] >= 100]
    if not gd or any(abs(o["val"] - gd[0]["val"]) > 2 for o in gd):
        return None                             # 같은 빈 구간을 잰 치수 글이 서로 다르면 믿을 수 없다
    if abs((g1 - g0) * sc - gd[0]["val"]) > max(10, gd[0]["val"] * 0.02):
        return None                             # 빈 구간 치수의 글이 그려진 길이와 어긋남(손으로 고친 치수): 잰 값을 믿을 수 없다
    fv = [(x, a, b) for x, a, b in lines.v if abs(x - far) <= tol and min(b, y1) - max(a, y0) >= 0.5 * (y1 - y0)]
    if not fv or any(a < y0 - e or b > y1 + e for x, a, b in fv):
        return None                             # 지나간 끝에 창틀 세로선이 없다(창대석·마감선) / 그 선이 창 높이 밖으로 길게 지나간다(벽 선)
    if any(abs(x - near_) <= tol and min(b, y1) - max(a, y0) >= 0.5 * (y1 - y0) and a >= y0 - e and b <= y1 + e for x, a, b in lines.v):
        return None                             # 치수 끝 자리에 창틀 높이의 세로선이 따로 있다: 창틀은 치수 끝에서 끝나고, 더 나간 것은 다른 선이다
    if any(y0 - tol <= y <= y1 + tol and b > g0 + tol and a < g1 - tol for y, a, b in lines.h) \
            or any(g0 + tol < x < g1 - tol and b > y0 + tol and a < y1 - tol for x, a, b in lines.v):
        return None
    raw = getattr(lines, "raw", None)
    if raw is None:
        return None
    bx0, bx1, by0, by1 = g0 + tol, g1 - tol, y0 + tol, y1 - tol
    if bx0 >= bx1 or by0 >= by1:
        return None                             # 빈 구간이 너무 좁아 안을 볼 수 없다(검토자 2차 b1s-6)
    for p, q, r, s in raw:                      # 사선(경사창)·짧은 가로·세로 선: 빈 구간 안에 걸친 선은 무엇이든
        if max(p, r) > bx0 and min(p, r) < bx1 and max(q, s) > by0 and min(q, s) < by1:
            return None
    if lines_circle(lines, bx0, bx1, by0, by1):
        return None
    own = {f"{int(round(v))}" for v in (gd[0]["val"], _num(gd[0]))}       # 빈 구간 치수 자신의 숫자 글은 그 안에 적혀 있을 수 있다
    if any((t.text or "").strip().replace(",", "") not in own for t in texts_in(sheet, bx0, bx1, by0, by1)):
        return None
    return int(round((fb - fa) * sc)), gd[0], int(round(over * sc))


def vbands(vb, lines, sheet, x_lo, x_hi):
    """v67 (나): 여러 층에 걸친 창 그림에서 세로 치수 사슬의 일부 구간(층 바닥 자리 700 등)에 창틀이 그려져 있지 않은 그림
    (T현장 ACW-109: 700+1,730+700+4,300+700+8,900+700+13,700+700+4,100+700 = 36,930 에서 700 여섯 곳은 빈 띠).
    v59 의 가로 방향 '창틀 없는 구간' 과 같은 생각: 높이 칸은 사슬 전체, 조각 규격·면적은 창틀이 그려진 조각만.
    조건(모두): 한 치수선에서 끝과 끝이 이어진 세로 치수 5개 이상, 조각마다 '창틀 조각' 이거나 '빈 띠' 로 가려진다(하나라도 못 가리면 None),
      빈 띠 = 그 높이 구간의 폭 안쪽에 선·원·글이 하나도 없다(글이 있으면 백패널·스팬드럴 표시일 수 있어 빈 띠가 아님),
              폭 안(양 끝 포함)을 지나가는 세로선도 없다,
      창틀 조각 = 안쪽에 세로선이 두 자리 이상 있고, 위·아래 끝에 폭의 90% 이상을 덮는 가로 틀선이 있다(닫힌 틀),
      창틀 조각이 둘 이상이고 그 사이에 빈 띠가 하나 이상 있다, 빈 띠끼리 맞닿지 않는다.
    반환 {"total": 사슬 합, "frames": [창틀 조각 높이…], "gaps": [빈 띠 높이…], "mem": 사슬 치수} 또는 None"""
    raw = getattr(lines, "raw", None)
    if raw is None or sheet is None or len(vb) < 5 or any(_side(d) is None for d in vb):
        return None
    u = _unit(vb)
    t2, in_ = lines.tol * 2, 10 * u
    xa, xb = x_lo + t2 + in_, x_hi - t2 - in_
    if xa >= xb:
        return None
    link = min(max(lines.tol, 3 * u), 5 * u)       # 치수 끝끼리 이어졌다고 보는 틈(검토자 2차 b1r-9: 선 판독 허용치가 커도 30 겹친 치수는 사슬이 아니다)
    rows = []
    for d in sorted(vb, key=_side):
        if rows and abs(_side(d) - _side(rows[-1][-1])) <= max(lines.tol, 60 * u):
            rows[-1].append(d)
        else:
            rows.append([d])
    best = None
    for row in rows:
        row = sorted(row, key=lambda d: d["span"][0])
        if len(row) < 5 or any(abs(q["span"][0] - p["span"][1]) > link for p, q in zip(row, row[1:])):
            continue
        if best is None or row[-1]["span"][1] - row[0]["span"][0] > best[-1]["span"][1] - best[0]["span"][0]:
            best = row
    if best is None:
        return None
    c0, c1 = best[0]["span"][0], best[-1]["span"][1]
    if any(d["span"][0] < c0 - t2 or d["span"][1] > c1 + t2 for d in vb):
        return None                              # 사슬 밖으로 나가는 다른 세로 치수가 있으면(다른 그림·다른 기준) 판정하지 않는다
    # 사슬 전체보다 훨씬 길게(양쪽으로 REF_OVER 이상) 위아래로 지나가는 세로선은 창틀 선이 아니다(창틀은 자기 높이 치수 밖으로 나갈 수 없다): 격자·기준선.
    # 검토자 2차 b1r-1·2·3: 조금(코핑·매입 10~수십) 더 나간 선은 이어진 멀리언일 수 있어 빼지 않고, 그런 긴 선이 창 폭 밖에도 있을 때만(격자) 뺀다.
    # 폭의 양 끝(바깥 창틀 선 자리)과 그 안쪽 여백의 세로선도 본다
    wid = x_hi - x_lo
    P = max(REF_OVER * u, t2 * 2)
    is_ref = lambda sg: abs(sg[0] - sg[2]) <= u and min(sg[1], sg[3]) <= c0 - P and max(sg[1], sg[3]) >= c1 + P
    grid = any(is_ref(sg) and (sg[0] < x_lo - t2 or sg[0] > x_hi + t2) and x_lo - wid <= sg[0] <= x_hi + wid for sg in raw)
    near = [sg for sg in raw if max(sg[0], sg[2]) >= x_lo - t2 and min(sg[0], sg[2]) <= x_hi + t2 and max(sg[1], sg[3]) > c0 - t2 and min(sg[1], sg[3]) < c1 + t2
            and not (grid and is_ref(sg))]
    # 창 폭보다 길게 양옆으로 지나가는 가로선은 층 바닥선(레벨 선)이다. 띠 안쪽을 볼 때만 뺀다(틀이 닫혔는지 볼 때는 near 그대로)
    level = lambda sg: abs(sg[1] - sg[3]) <= u and min(sg[0], sg[2]) < x_lo - t2 * 2 and max(sg[0], sg[2]) > x_hi + t2 * 2
    circ = [c for c in (getattr(lines, "circles", None) or ()) if c[0] + c[2] > xa and c[0] - c[2] < xb and c[1] + c[2] > c0 and c[1] - c[2] < c1]
    words = texts_in(sheet, x_lo, x_hi, c0, c1)

    def closed(y):
        cov = sorted((max(min(p, r), x_lo), min(max(p, r), x_hi)) for p, q, r, s in near if abs(q - s) <= u and abs(q - y) <= t2)
        tot, end = 0.0, x_lo
        for p, q in cov:
            tot += max(0.0, q - max(p, end))
            end = max(end, q)
        return tot >= 0.9 * wid

    kinds = []
    for d in best:
        a, b = d["span"]
        ya, yb = a + max(in_, t2), b - max(in_, t2)
        if ya >= yb:
            return None
        inner = [sg for sg in near if max(sg[0], sg[2]) > xa and min(sg[0], sg[2]) < xb and max(sg[1], sg[3]) > ya and min(sg[1], sg[3]) < yb and not level(sg)]
        through = [sg for sg in near if abs(sg[0] - sg[2]) <= u and max(sg[1], sg[3]) > ya and min(sg[1], sg[3]) < yb]     # 폭 안(양 끝·끝 여백 포함)에 걸친 세로선(지나가든 끊겼든)
        has_c = any(c[1] + c[2] > ya and c[1] - c[2] < yb for c in circ)
        has_t = any(a <= (t.y0 + t.y1) / 2 <= b for t in words)
        if not inner and not through and not has_c and not has_t:
            kinds.append("빈")
        elif len({round(sg[0] / (5 * u)) for sg in inner if abs(sg[0] - sg[2]) <= u
                  and min(sg[1], sg[3]) >= a - t2 and max(sg[1], sg[3]) <= b + t2}) >= 2 and closed(a) and closed(b):      # 이 조각 안에서 끝나는 자기 세로선 두 자리
            kinds.append("틀")
        else:
            return None
    if kinds.count("틀") < 2 or any(p == q == "빈" for p, q in zip(kinds, kinds[1:])):
        return None
    first, last = kinds.index("틀"), len(kinds) - 1 - kinds[::-1].index("틀")
    if "빈" not in kinds[first:last + 1]:
        return None
    # 맞닿은 창틀 조각은 한 조각으로 더한다
    frames, cur = [], 0
    for d, k in zip(best, kinds):
        if k == "틀":
            cur += int(round(_num(d)))
        elif cur:
            frames.append(cur)
            cur = 0
    if cur:
        frames.append(cur)
    gaps = [int(round(_num(d))) for d, k in zip(best, kinds) if k == "빈"]
    total = int(round(sum(_num(d) for d in best)))
    if sum(frames) + sum(gaps) != total or abs(sum(d["val"] for d in best) - (c1 - c0) / u) > max(3, 0.002 * total):
        return None                              # 치수 합이 그려진 사슬 길이와 어긋남(겹친 치수)
    return {"total": total, "frames": frames, "gaps": gaps, "mem": best}


REF_OVER = 300           # 세로선이 치수 사슬의 양 끝보다 이만큼(mm) 넘게 더 나가야 격자·기준선으로 본다(T현장 실측: 위 2,550 · 아래 850)
STOREY_MM = 2400


def storey_short(it, per_floor, rules=None):
    """v67 (가): 여러 층에 걸친 한 짝으로 판정한 창(평면도 n개 층에 찍힘)인데 읽은 높이가 (n-1)×2,400 보다 작으면 표시한다(크기·수량은 그대로).
    rules '일람표칸'.'여러층높이검산'. 반환: 붙인 글 또는 None"""
    if not ((rules or {}).get("일람표칸", {}) or {}).get("여러층높이검산", False):
        return None
    n = len([f for f, c in (per_floor or {}).items() if c])
    h = getattr(it, "height", None)
    if n < 2 or not h or h >= (n - 1) * STOREY_MM or getattr(it, "storey_short", None):
        return None
    it.storey_short = (n, int(h))
    msg = f"여러 층({n}개 층)에 걸친 창인데 읽은 높이 {int(h):,} 가 층 수에 못 미침 → 일람표 확인"
    if getattr(it, "notes", None) is None:
        it.notes = []
    it.notes.append(msg)
    return msg



# ── v67 x (2026-12-26): 상세 스케치 분리 · 위쪽 좁은 띠 · 치수 밖 위 고정창 ──────────────────────────
STRIP_EDGE = 100      # mm: 띠의 창틀 선과 칸 경계·치수 끝 사이의 틈 허용
SNAP_MM = 45          # mm: 띠의 창틀 끝과 적힌 치수 끝의 틈(한쪽) 허용


def detail_clip(rd, lines, sc, w=None):
    """창 위(아래)에 따로 그린 상세 스케치(T현장 '소방관진입창' 60·1410·60·540)를 가려 창의 세로 범위를 돌려준다. 아니면 None.
    조건(모두): 가장 큰 세로 치수와 맞닿아 이어지는 세로 치수 묶음이 있고, 그 밖의 세로 치수는 모두 떨어진 작은 치수(가장 큰 것의 15% 미만)이며
    한쪽(위 또는 아래)에만 있고, 그 자리에 제 가로 치수가 있다. 반환 (c0, c1)."""
    vs = [d for d in rd if d["o"] == "v" and d["val"] >= 1]
    if not vs or not sc:
        return None
    gap = STRIP_EDGE / sc
    main = max(vs, key=lambda d: d["val"])
    c0, c1 = main["span"]
    rest = [d for d in vs if d is not main]
    moved = True
    while moved:
        moved = False
        for d in list(rest):
            a, b = d["span"]
            if a <= c1 + gap and b >= c0 - gap:
                c0, c1 = min(c0, a), max(c1, b)
                rest.remove(d)
                moved = True
    if not rest or any(d["val"] >= 0.15 * (c1 - c0) * sc for d in rest):
        return None
    if not (all(d["span"][1] < c0 for d in rest) or all(d["span"][0] > c1 for d in rest)):
        return None
    r0, r1 = min(d["span"][0] for d in rest), max(d["span"][1] for d in rest)
    if r1 - r0 >= 0.3 * (c1 - c0):
        return None
    if not sketch_dims(rd, c0, c1, sc, w):
        return None
    return c0, c1


def sketch_dims(rd, c0, c1, sc, w=None):
    """detail_clip 의 세로 범위 [c0, c1] 밖에 따로 그린 스케치의 가로 치수 목록. 창 자신의 폭 치수는 스케치 근거가 아니다
    (검토자 r1-7): 값이 창 폭 w 와 같거나, 한 치수선에서 이어진 치수의 합이 w 인 것의 조각은 뺀다."""
    from . import schedule2 as S
    vs = [d for d in rd if d["o"] == "v" and d["val"] >= 1]
    rest = [d for d in vs if d["span"][1] < c0 or d["span"][0] > c1]
    if not rest:
        return []
    pad = 1000 / sc
    r0, r1 = min(d["span"][0] for d in rest), max(d["span"][1] for d in rest)
    hs = [d for d in rd if d["o"] == "h" and d["val"] >= 1]
    wid = w or float("-inf")          # 창 폭을 모르면 거를 것이 없다
    own = set()
    for d in hs:
        if abs(_num(d) - wid) <= 5:
            own.add(id(d))
        if d.get("py") is not None and "tx" in d:
            row = [o for o in hs if o.get("py") is not None and "tx" in o and abs(o["py"] - d["py"]) <= 10 / sc]
            for tot, mem in S.chain_sums(row, members=True) if len(row) > 1 else ():
                if abs(tot - wid) <= 5:
                    own.update(id(m) for m in mem)
    return [d for d in hs if id(d) not in own and d.get("py") is not None and r0 - pad <= d["py"] <= r1 + pad
            and not c0 <= d["py"] <= c1]


def clip_lines(lines, c0, c1):
    """세로 범위 [c0, c1] 밖의 선을 버린(걸친 세로선은 자른) 선 객체."""
    from .cells import Lines
    m = lines.tol
    segs = []
    for sg in lines.raw:
        x1, y1, x2, y2 = sg[:4]
        if max(y1, y2) < c0 - m or min(y1, y2) > c1 + m:
            continue
        if abs(x2 - x1) <= m:
            y1, y2 = min(max(y1, c0 - m), c1 + m), min(max(y2, c0 - m), c1 + m)
        elif min(y1, y2) < c0 - m or max(y1, y2) > c1 + m:
            continue
        segs.append((x1, y1, x2, y2) + tuple(sg[4:]))
    out = Lines(segs, tol=lines.tol)
    out.raw = segs
    out.circles = [c for c in (getattr(lines, "circles", None) or ()) if c0 - m <= c[1] <= c1 + m]
    return out


def snap_bands(sb, rd, height, sc):
    """띠의 그려진 창틀 높이를 적힌 값(낱개 치수 또는 창 전체 높이)으로: 양 끝 틈(SNAP_MM) 안에서만."""
    vals = [_num(d) for d in rd if d["o"] == "v" and d["val"] >= MIN_STRIP] + ([height] if height else [])
    out = []
    for val, hh, c in sb["bands"]:
        near = [v for v in vals if hh and abs(v - hh) <= 2 * SNAP_MM]
        out.append((val, int(round(min(near, key=lambda v: abs(v - hh)))) if near else hh, c))
    if all(hh for _, hh, _ in out):          # 다 갱신하거나 하나도 안 한다(검토자 r1-7)
        sb["bands"] = out
        sb["total_h"] = max(hh for _, hh, _ in out)
        sb["area"] = sum(v * hh for v, hh, _ in out) / 1e6
    return sb


MIN_STRIP = 300


def taller_part(lines, rd, kept, x_lo, x_hi):
    """윗변이 기울거나 단이 져 가운데만 높은 창틀인가(아이스크림 가게 앞 커튼월: 양 끝 2,710, 가운데 3,250). kept = 낮은 쪽 치수.
    kept 와 아래 끝이 같고 위로 더 긴 세로 치수의 위 끝에서 세로 창틀 선 둘 이상이 시작해 kept 구간까지 내려오고,
    그 둘 사이 위 끝에 창틀 가로선이 있으며 그 가로선은 그 세로선들 밖으로 나가지 않는다(바닥선·층선·기준선이 아님)."""
    k0, k1 = kept["span"]
    sc = _num(kept) / (k1 - k0) if k1 > k0 else 0
    if not sc:
        return False
    edge = 20 / sc
    for d in rd:
        a, b = d["span"]
        if d["o"] != "v" or abs(b - k1) > edge or k0 - a < 200 / sc:
            continue
        xs = sorted({x for x, s0, s1 in lines.v if x_lo <= x <= x_hi and abs(s0 - a) <= edge and min(s1, k1) - k0 >= .5 * (k1 - k0)})
        if len(xs) < 2 or xs[-1] - xs[0] < 300 / sc:
            continue
        c, e = 0.0, xs[0]
        for p, q in sorted((p, q) for y, p, q in lines.h if abs(y - a) <= edge and p >= xs[0] - 5 * edge and q <= xs[-1] + 5 * edge):
            c, e = c + max(0.0, min(q, xs[-1]) - max(p, e)), max(e, q)
        if c >= .9 * (xs[-1] - xs[0]):
            return True
    return False


FIXED_MARK = re.compile(r"F|FIX|FIXED|F\.?I\.?X\.?|G\d?|고정창?", re.I)


def crossed(lines, e):
    """[(오른쪽 아래로 가는 사선인가, 왼, 오른)] 가운데 같은 자리에서 엇갈리는 짝(X표)이 있는가"""
    return any(p[0] and not q[0] and abs(p[1] - q[1]) <= e and abs(p[2] - q[2]) <= e for p in lines for q in lines)


def sloped_part(sheet, rd, kept, x_lo, x_hi):
    """네모(kept) 위에 비스듬한 창틀로 닫힌 고정창이 있는가(박공·한쪽 경사). kept 와 아래 끝이 같고 위로 더 길거나 kept 바로 위에 이어진 세로 치수가 있고,
    kept 윗변에서 그 치수의 위 끝까지 가는 사선이 있으며(같은 자리에서 엇갈리는 X표가 아님) 그 구간에 고정·유리 표시 글이 있다.
    반환: 꼭대기까지의 높이 또는 None"""
    k0, k1 = kept["span"]
    sc = _num(kept) / (k1 - k0) if k1 > k0 else 0
    if not sc or sheet is None:
        return None
    e, best = 40 / sc, None
    segs = [g for g in sheet.segments if min(g[0], g[2]) >= x_lo - e and max(g[0], g[2]) <= x_hi + e and abs(max(g[1], g[3]) - k0) <= e]
    for d in rd:
        a, b = d["span"]
        if d["o"] != "v" or min(abs(b - k1), abs(b - k0)) > 20 / sc or k0 - a < 200 / sc:
            continue
        got = set()
        for g in segs:
            u0, u1, v0, v1 = min(g[0], g[2]), max(g[0], g[2]), min(g[1], g[3]), max(g[1], g[3])
            if u0 >= x_lo - e and u1 <= x_hi + e and u1 - u0 >= .2 * (x_hi - x_lo) and abs(v0 - a) <= e and abs(v1 - k0) <= e:
                got.add(((g[2] - g[0]) * (g[3] - g[1]) > 0, u0, u1))
        if got and not crossed(got, 2 * e) \
                and any(t.angle == 0 and x_lo < t.cx < x_hi and a < t.cy < k0 and FIXED_MARK.fullmatch(t.text.strip()) for t in sheet.texts):
            up = int(round(_num(d) + (0 if abs(b - k1) <= 20 / sc else _num(kept))))
            best = max(best or up, up)                         # 가장 높은 곳까지
    return best


def light_above(lines, rd, kept, h_old, x_lo, x_hi, sheet):
    """문 위 고정창(고정·유리 표시가 적힌 칸)을 문 높이에서 빼려는 자리인가. kept = 문짝 쪽 치수, h_old = 고정창까지 더한 높이.
    조건(모두): kept 바로 위에 맞닿은 세로 치수와 kept 의 합 = h_old, 그 구간 안에 고정·유리 표시 글, 구간 위 끝에 폭의 80% 이상인 창틀 가로선, 구간 양옆에 세로선."""
    k0, k1 = kept["span"]
    sc = _num(kept) / (k1 - k0) if k1 > k0 else 0
    if not sc or sheet is None:
        return False
    e = 30 / sc
    for d in rd:
        a, b = d["span"]
        if d["o"] != "v" or abs(b - k0) > e or abs(_num(d) + _num(kept) - h_old) > 3:
            continue
        if not any(t.angle == 0 and x_lo < t.cx < x_hi and a < t.cy < b and FIXED_MARK.fullmatch(t.text.strip()) for t in sheet.texts):
            continue
        if lines.h_full(x_lo, x_hi, a - e, a + e, cover=0.8) and all(lines.v_coverage(x - 2 * e, x + 2 * e, a, b) >= .8 for x in (x_lo, x_hi)):
            return True
    return False


def upper_strip(lines, rd, kept, h_old, x_lo, x_hi, sheet=None):
    """창틀 위·아래 끝에 맞는 치수(kept)로 높이를 줄이려는 자리에서, 버리는 구간의 일부 폭에 창틀이 이어지는지 본다
    (T현장 ACW-101: 위 7,280 구간의 왼쪽 2,220 · ACW-103: 650 띠).
    조건(모두): 버리는 구간이 kept 에 맞닿은 세로 치수 하나이고 둘의 합 = 앞 높이. 그 구간의 80% 이상을 덮는 세로선(바깥 끝을 넘지 않는 것)이 두 자리 이상,
    그 선들 사이를 덮는 가로선이 바깥 끝·안쪽 끝·그 사이에 있다(닫힌 띠), 띠 폭이 창 폭의 90% 미만.
    검토자 r1-4: 띠 안에 고정 표시 글이 있거나 아래 창틀에서 이어지는 창틀 두 줄(가까운 세로선 두 개)이 있을 때만 띠로 본다(아니면 None = 앞 동작).
    세로선 묶음이 셋 이상 조각으로 갈리면 조각마다 무엇이 그려져 있어야 한다(가운데가 빈 U 자 두 띠는 하나로 묶지 않고 unsure).
    반환 None(창틀 없음: 앞 동작) | {"zone": 구간 치수 값, "low": kept 값, "cols": (띠 왼, 띠 오른, 띠 폭 mm), "span": ...}
         | {"unsure": 까닭}."""
    if getattr(lines, "raw", None) is None:
        return None
    k0, k1 = kept["span"]
    sc = _num(kept) / (k1 - k0) if k1 > k0 else 0
    if not sc:
        return None
    edge = STRIP_EDGE / sc
    zs = [d for d in rd if d["o"] == "v" and d["val"] >= MIN_STRIP and abs(_num(d) + _num(kept) - h_old) <= max(3, h_old * 0.001)
          and (abs(d["span"][1] - k0) <= edge or abs(d["span"][0] - k1) <= edge)]
    if not zs:
        return None
    z = zs[0]
    a, b = z["span"]
    top = abs(b - k0) <= edge            # True: 구간이 kept 의 위(y 가 작은 쪽)
    outer, inner = (a, b) if top else (b, a)
    xs = []
    for x, s0, s1 in lines.v:
        if not x_lo <= x <= x_hi or min(s1, b) - max(s0, a) < 0.8 * (b - a):
            continue
        if (top and s0 < a - edge) or (not top and s1 > b + edge):
            continue                      # 바깥 끝을 넘어가는 선은 격자·벽 선
        xs.append(x)
    xs.sort()
    groups = []
    for x in xs:
        if not groups or x - groups[-1][-1] > 2 * edge:
            groups.append([x])
        else:
            groups[-1].append(x)
    if len(groups) < 2:
        return None
    xa, xb = xs[0], xs[-1]
    wid = x_hi - x_lo
    if xb - xa <= MIN_STRIP / sc or xb - xa >= 0.9 * wid:
        return None

    def cover(y0, y1):
        ys = {}
        for y, p, q in lines.h:
            if y0 <= y <= y1 and q > xa and p < xb:
                ys.setdefault(round(y / (lines.tol * 2)), []).append((max(p, xa), min(q, xb)))
        n = 0
        for segs in ys.values():
            tot, end = 0.0, xa
            for p, q in sorted(segs):
                tot += max(0.0, q - max(p, end))
                end = max(end, q)
            n += tot >= 0.9 * (xb - xa)
        return n

    if not cover(outer - edge, outer + edge) or not cover(inner - edge, inner + edge) or cover(a + edge, b - edge) < 2:
        return None
    marked = sheet is not None and pane_marks(sheet, xa, xb, a, b)
    if not marked and not _frame_continues(lines, xs, k0, k1, 2 * edge):
        return None
    for g0, g1 in zip(groups, groups[1:]) if len(groups) > 2 else ():
        if not (_filled(lines, sheet, g0[-1], g1[0], a + edge, b - edge, 2 * edge)
                or _framed_ends(lines, g0[-1], g1[0], a, b, edge, xa, xb)):
            return {"unsure": f"위·아래 {int(round(_num(z))):,} 구간의 창틀이 떨어진 띠로 그려짐(사이가 비어 있음) → 띠 폭을 하나로 묶지 않음"}
    # 띠의 폭: 가로 치수의 끝(칸 경계) 두 곳에 맞춘다
    ends = sorted({v for d in rd if d["o"] == "h" for v in d["span"]})
    near = lambda v: min(ends, key=lambda e: abs(e - v), default=None)
    ea, eb = near(xa), near(xb)
    out = {"zone": _num(z), "low": _num(kept), "top": top, "outer": outer, "kept": (k0, k1), "sc": sc}
    if ea is None or abs(ea - xa) > edge or abs(eb - xb) > edge or eb <= ea:
        return {"unsure": f"위·아래 {int(round(_num(z))):,} 구간의 일부 폭(약 {int(round((xb - xa) * sc / 10.0)) * 10:,})에 창틀이 이어지는데 띠 폭을 가로 치수로 확인 못 함"}
    out["cols"] = (ea, eb, int(round((eb - ea) * sc)))
    return out


def _frame_continues(lines, xs, k0, k1, gap):
    """띠의 창틀 두 줄(사이 gap 안의 서로 다른 세로선 xs)이 둘 다 아래 창틀 구간 [k0, k1] 의 절반 이상까지 이어지는가."""
    def goes(x):
        cov, end = 0.0, k0
        for s0, s1 in sorted((s0, s1) for q, s0, s1 in lines.v if abs(q - x) <= lines.tol * 0.5):
            cov += max(0.0, min(s1, k1) - max(s0, end))
            end = max(end, min(s1, k1))
        return cov >= 0.5 * (k1 - k0)
    return any(lines.tol * 0.5 < q - p <= gap and goes(p) and goes(q) for i, p in enumerate(xs) for q in xs[i + 1:i + 6])


def _framed_ends(lines, x0, x1, a, b, edge, xa, xb):
    """칸 [x0, x1] 의 위·아래 끝에 창틀 두 줄이 모두 닿아 있는가(띠 [xa, xb] 밖으로 지나가는 선은 창틀이 아니다)."""
    def double(y0, y1):
        ys = sorted(y for y, p, q in lines.h if y0 <= y <= y1 and p >= xa - edge and q <= xb + edge
                    and min(q, x1) - max(p, x0) >= 0.9 * (x1 - x0))
        return any(lines.tol * 0.5 < s - r <= edge for i, r in enumerate(ys) for s in ys[i + 1:])
    return double(a - lines.tol, a + edge) and double(b - edge, b + lines.tol)


def _filled(lines, sheet, x0, x1, y0, y1, gap):
    """세로선 묶음 사이 [x0, x1] 이 창틀 칸인가: 고정 표시 글, 사선(열림 표시), 또는 두 줄로 그린 가로 틀선(사이 gap 안)."""
    if sheet is not None and pane_marks(sheet, x0, x1, y0, y1):
        return True
    for p, q, r, s in getattr(lines, "raw", None) or ():
        if (abs(p - r) > lines.tol and abs(q - s) > lines.tol and x0 <= (p + r) / 2 <= x1 and y0 <= (q + s) / 2 <= y1
                and (p - r) ** 2 + (q - s) ** 2 >= 0.25 * ((x1 - x0) ** 2 + (y1 - y0) ** 2)):      # 짧은 해치 사선은 열림 표시가 아니다
            return True
    ys = sorted(y for y, p, q in lines.h if y0 <= y <= y1 and min(q, x1) - max(p, x0) >= 0.8 * (x1 - x0))
    return any(lines.tol * 0.5 < b - a <= gap for a, b in zip(ys, ys[1:]))


def strip_stepped(us, w, x0):
    """upper_strip 결과 → 단이 진 창(schedule2 의 stepped 자료)의 띠 목록. x0 = 폭을 정한 치수의 왼끝(그림 좌표).
    띠가 창 폭 밖이거나 조각 폭이 창 폭과 안 맞거나 조각이 하나면 None."""
    ea, eb, sw = us["cols"]
    sc, (k0, k1) = us["sc"], us["kept"]
    low, high = int(round(us["low"])), int(round(us["low"] + us["zone"]))
    left = int(round((ea - x0) * sc))
    right = w - left - sw
    if left < -5 or right < -5:          # 띠가 창 폭 밖: 확정하지 않는다(검토자 r1-1)
        return None
    left = 0 if left <= 5 else left
    right = 0 if right <= 5 else right
    cols = [(left, low), (w - left - right, high), (right, low)]
    cols = [(cw, ch) for cw, ch in cols if cw > 0]
    if len(cols) < 2 or abs(cols[1 if left else 0][0] - sw) > 5:
        return None
    lo_ys = (k0 * sc, k1 * sc)
    hi_ys = ((us["outer"] * sc, k1 * sc) if us["top"] else (k0 * sc, us["outer"] * sc))
    return {"stepped": True, "cut": False, "by_dim": True, "bands": [(cw, ch, False) for cw, ch in cols],
            "ys": [hi_ys if ch == high else lo_ys for _, ch in cols], "total_h": high,
            "area": sum(cw * ch for cw, ch in cols) / 1e6}


def over_top(lines, rd, height, x_lo, x_hi, sheet):
    """치수가 문 높이까지만 있고 창틀이 그 위로 더 그려진 그림(W현장 AW-B101: 2,160 위에 고정창 F).
    조건(모두): 높이 = 낱개 세로 치수 하나, 그 위 끝보다 150~900mm 위까지 창틀 선이 두 자리 이상 끊김 없이 올라가 같은 높이에서 끝나고,
    그 높이에 폭의 90% 이상을 덮는 가로선이 있으며, 그 구간에 고정 표시(F 등)가 있고, 그 구간을 재는 세로 치수가 없다.
    반환 (더 올라간 mm, 그려진 전체 높이 mm) 또는 None."""
    if getattr(lines, "raw", None) is None or sheet is None or not height:
        return None
    hd = [d for d in rd if d["o"] == "v" and abs(_num(d) - height) <= 0.5]
    if not hd:
        return None
    a, b = hd[0]["span"]
    sc = _num(hd[0]) / (b - a) if b > a else 0
    if not sc:
        return None
    tol = lines.tol * 2
    # 세로 치수가 문 높이 하나뿐인 그림만(치수 사슬이 있는 그림의 위쪽 선은 격자·벽 선일 수 있다: T현장 AD-103 꼴)
    if any(d["o"] == "v" and d["val"] >= MIN_STRIP and (abs(d["span"][0] - a) > tol or abs(d["span"][1] - b) > tol) for d in rd):
        return None
    wid = x_hi - x_lo - 4 * lines.tol

    def covered(y):
        cov, end = 0.0, x_lo
        for p, q in sorted((max(p, x_lo), min(q, x_hi)) for yy, p, q in lines.h if abs(yy - y) <= tol and q > x_lo and p < x_hi):
            cov += max(0.0, q - max(p, end))
            end = max(end, q)
        return cov >= 0.9 * wid

    # 검토자 r1-3: 문 위 끝에 가장 가까운 가로선(틀 두께 150 안의 줄들은 한 묶음)만 보고 그 위로는 넘어가지 않는다
    ys = sorted({y for y, p, q in lines.h if 150 / sc <= a - y <= 900 / sc and q > x_lo and p < x_hi and covered(y)}, reverse=True)
    if not ys:
        return None
    def reaches(q):
        """좌우 세로 창틀이 둘 다 가로선 q 에 닿는가. 위 틀(머리) 부재가 세로 창틀 위에 얹힌 그림은 두께 75 까지 닿은 것으로 본다."""
        return all(any(-tol <= (x - edge) * sign <= 200 / sc
                       and (s0 <= q + max(tol, 75 / sc) and s1 >= a or abs(s0 - q) <= tol and abs(s1 - y) <= tol)      # 뒤: 위 틀 부재의 마구리 선(q~y)
                       for x, s0, s1 in lines.v) for edge, sign in sides)
    sides = ((x_lo + 2 * lines.tol, 1), (x_hi - 2 * lines.tol, -1))
    y = ys[0]
    def frames_to(q):
        """좌우 모두 세로 창틀 두 줄이 가로선 q 까지 실제로 올라가는가."""
        got = [[x for x, s0, s1 in lines.v if -tol <= (x - edge) * sign <= 200 / sc and s0 <= q + tol and s1 >= a] for edge, sign in sides]
        return all(xs and max(xs) - min(xs) > lines.tol * 0.5 for xs in got)
    for q in ys[1:]:
        # 한도는 첫 선 기준(연쇄로 올라가지 않는다). 창틀 두 줄이 양쪽 다 그 선까지 올라간 때(가로바·창짝 틀 위의 바깥 틀)만 더 본다
        if ys[0] - q > 150 / sc and not (y - q <= 150 / sc and frames_to(q)):
            break
        if reaches(q):
            y = q
    if y == ys[0] and not reaches(y):       # 위로 올라간 선은 이미 확인했다
        return None
    # 치수선 자리의 가로선은 창틀이 아니다. 그 구간을 재는 세로 치수(300 미만도)가 있으면 창틀 밖 구간일 수 있다
    if any(d["o"] == "h" and d.get("ty") is not None and abs(d["ty"] - y) <= tol for d in rd):
        return None
    if any(d["o"] == "v" and min(d["span"][1], a) - max(d["span"][0], y) > tol for d in rd):
        return None
    # 올라가는 구간의 좌우가 창틀(두 줄)이어야 한다: 창 끝마다 200 안의 서로 다른 세로선 두 개, 하나는 아래 창에서 이어짐
    above = []                            # 그 가로선 위로 더 올라가는 세로선(창 끝마다)
    for edge, sign in sides:
        near = [(x, s0, s1) for x, s0, s1 in lines.v if -tol <= (x - edge) * sign <= 200 / sc
                and s0 >= a - 900 / sc and s1 <= b + 150 / sc and min(s1, a) - max(s0, y) >= 0.8 * (a - y)]
        if not near or max(x for x, _, _ in near) - min(x for x, _, _ in near) <= lines.tol * 0.5 or not any(s1 >= a + 0.8 * (b - a) for _, _, s1 in near):
            return None
        above.append([(x, s0) for x, s0, s1 in lines.v if -tol <= (x - edge) * sign <= 200 / sc and s0 < y - 150 / sc and s1 >= y - 150 / sc])
    # 세로 창틀 두 줄이 그 가로선 위로 더 올라가면(두 단 고정창 등) 그 선은 맨 위가 아니다 → 앞 동작.
    # 한 줄뿐이면 치수 보조선·벽선일 수 있다. 다만 양쪽 모두 한 줄씩 올라가 폭을 덮는 가로선에서 끝나면 창틀로 본다
    if any(any(lines.tol * 0.5 < p - q <= 200 / sc for p, _ in side for q, _ in side) for side in above):
        return None
    if all(above) and any(covered(yy) for yy in {yy for yy, _, _ in lines.h} if any(abs(yy - s0) <= tol for side in above for _, s0 in side)):
        return None
    if not pane_marks(sheet, x_lo, x_hi, y, a):
        return None
    return int(round((a - y) * sc / 10.0)) * 10, int(round((b - y) * sc / 10.0)) * 10


def _side_empty(lines, sheet, x0, x1, own, c0, c1, full, u):
    """창 옆 띠 [x0, x1] × [c0, c1] 에 창틀 선·글·원이 하나도 없는가. own = 창 쪽 경계(그 가까이 100 은 창 자신의 틀),
    full = 양옆 띠까지의 전체 가로 범위. 그림 밖으로 지나가는 선(격자 세로선: 사슬 양 끝을 REF_OVER 넘게 지남 / 층 바닥 가로선:
    전체 범위를 덮고 밖으로 150 넘게 나감)과 그 같은 자리의 선은 창틀이 아니다. 판정할 수 없으면 False."""
    raw = getattr(lines, "raw", None)
    if raw is None or x1 <= x0:
        return False
    m, edge = 10 * u, 100 * u
    if x1 - x0 <= edge + m:
        return False                        # 검사 폭이 남지 않는 얇은 띠는 비었다고 하지 않는다
    xa, xb = (x0 - m, own - edge) if own == x1 else (own + edge, x1 + m)
    grid = [p for p, q, r, s in raw if abs(p - r) <= u and min(q, s) <= c0 - REF_OVER * u and max(q, s) >= c1 + REF_OVER * u]
    level = [q for p, q, r, s in raw if abs(q - s) <= u and min(p, r) <= full[0] + m and max(p, r) >= full[1] - m
             and (min(p, r) < full[0] - 150 * u or max(p, r) > full[1] + 150 * u)]
    for p, q, r, s in raw:
        if max(p, r) < xa or min(p, r) > xb or max(q, s) <= c0 + m or min(q, s) >= c1 - m:
            if not (abs(q - s) <= u and max(p, r) >= xa and min(p, r) <= xb and c0 - m <= q <= c1 + m):
                continue                                   # 띠 밖(위·아래 끝에 걸친 가로선은 아래에서 본다)
        if abs(p - r) <= u:
            if not any(abs(p - g) <= m for g in grid):
                return False
        elif abs(q - s) <= u:
            if min(max(p, r), xb) - max(min(p, r), xa) > 0 and not any(abs(q - y) <= m for y in level):
                return False
        else:
            return False
    if any(c[0] + c[2] > xa and c[0] - c[2] < xb and c[1] + c[2] > c0 and c[1] - c[2] < c1 for c in (getattr(lines, "circles", None) or ())):
        return False
    return not texts_in(sheet, x0, x1, c0, c1)


def repeated_width(lines, rd, w, h, sheet):
    """한 폭 치수가 여러 높이에 되풀이되는데(창틀 폭) 양옆의 같은 띠 치수까지 더해 폭으로 읽고, 높이는 한 조각만 읽은 그림(T현장 ACW-105: 4,630 / 700+4,630+700=6,030 / 9,100).
    조건(모두): 가로 치수 W0 가 서로 다른 높이 3곳 이상에 같은 자리로 적혀 있고, 읽은 폭 = W0 + 양옆 같은 치수 둘(W0 양 끝에 맞닿음),
    W0 의 가로 범위로 본 세로 치수 사슬이 창틀 없는 띠 판정(vbands)을 통과하며 그 합이 읽은 높이의 2배 이상.
    검토자 r1-2: 되풀이 높이는 층 높이의 절반(1,200) 이상 떨어진 것만 세고, 양옆 띠(왼·오른쪽 하나씩)에 창틀 선·유리/고정 표시가
    하나도 없을 때만 뺀다(_side_empty). 무엇이 그려져 있으면 앞 폭 그대로.
    반환 (W0, vbands 결과) 또는 None."""
    if not w or not h or sheet is None:
        return None
    hs = [d for d in rd if d["o"] == "h" and d["val"] >= MIN_STRIP]
    for d in sorted(hs, key=lambda d: -d["val"]):
        a, b = d["span"]
        tol = lines.tol
        same = [o for o in hs if abs(o["span"][0] - a) <= tol and abs(o["span"][1] - b) <= tol]
        u = (b - a) / _num(d)               # 1mm 의 그림 길이
        if u <= 0:
            continue
        levels = []
        for y in sorted(v for v in (o.get("py") if o.get("py") is not None else o.get("ty") for o in same) if v is not None):
            if not levels or y - levels[-1] >= STOREY_MM / 2 * u:
                levels.append(y)
        if len(levels) < 3:
            continue
        def uniq(found):
            """같은 자리(허용 오차 tol)의 치수는 하나로."""
            out = []
            for o in found:
                if not any(abs(o["span"][0] - k["span"][0]) <= tol and abs(o["span"][1] - k["span"][1]) <= tol for k in out):
                    out.append(o)
            return out
        left = uniq([o for o in hs if abs(o["span"][1] - a) <= tol])
        right = uniq([o for o in hs if abs(o["span"][0] - b) <= tol])
        if len(left) != 1 or len(right) != 1:
            continue
        side = [left[0], right[0]]
        if abs(_num(side[0]) - _num(side[1])) > 1 or abs(_num(d) + 2 * _num(side[0]) - w) > 1 or _num(side[0]) > 0.3 * _num(d):
            continue
        vb = [o for o in rd if o["o"] == "v" and o["val"] >= MIN_STRIP]
        got = vbands(vb, lines, sheet, a - tol * 2, b + tol * 2)
        if got and got["total"] >= 2 * h:
            c0, c1 = got["mem"][0]["span"][0], got["mem"][-1]["span"][1]
            full = (side[0]["span"][0], side[1]["span"][1])
            if not (_side_empty(lines, sheet, side[0]["span"][0], a, a, c0, c1, full, u)
                    and _side_empty(lines, sheet, b, side[1]["span"][1], b, c0, c1, full, u)):
                continue
            return int(round(_num(d))), got
    return None
