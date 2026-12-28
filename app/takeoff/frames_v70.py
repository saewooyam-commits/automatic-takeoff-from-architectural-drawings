"""v70: 도곽 선·표제란이 없어 도면명 글자 간격으로 도곽을 추정한 파일에서, 추정한 도곽이 장과 장 사이 빈틈을 가로지르면
(장이 반 칸 밀려 잡힘, 크기가 다른 장 뒤로 제목 간격이 어긋남) 선·글자의 가로 덩어리로 도곽을 다시 잡는다. rules.json '도곽'.'빈틈도곽'."""
import re
from bisect import bisect_left, bisect_right

SPACED_TITLE = False
SIBLING = False
GAP_FRAMES = False
TITLE_BLOCK = False
GAP_RATIO = 0.04          # 장 폭의 4% 넘게 아무것도 없으면 장과 장 사이
SCHED = re.compile(r"일람표|창호도|부호도")      # 일람표 장의 도면명에만 쓴다(평면도·단면도의 도곽·제목은 건드리지 않는다)
KIND = re.compile(r"^[A-Z]{2,5}$")
GAP_Y = 0.15              # 위아래는 장 폭의 15% 넘게 비면 다른 것


def configure(rules):
    global GAP_FRAMES, SPACED_TITLE, SIBLING, TITLE_BLOCK
    TITLE_BLOCK = bool(((rules or {}).get("도곽") or {}).get("제목붙은표덩어리", False))
    SIBLING = bool(((rules or {}).get("도곽") or {}).get("형제도곽", False))
    SPACED_TITLE = bool(((rules or {}).get("도곽") or {}).get("띄어쓴제목", False))
    GAP_FRAMES = bool(((rules or {}).get("도곽") or {}).get("빈틈도곽", False))


def gap_frames(det, old, title_kw):
    """old(제목 간격으로 추정한 도곽)가 빈틈을 가로지를 때만 덩어리 도곽 목록, 아니면 None."""
    if len(old) < 2:
        return None
    ws = sorted(r[2] - r[0] for r in old)
    W = ws[len(ws) // 2]
    H = W / 1.414
    y0, y1 = min(r[1] for r in old), max(r[3] for r in old)
    if W <= 0 or y1 - y0 > H * 1.2:          # 도곽이 위아래 여러 줄인 파일은 건드리지 않는다
        return None
    lo, hi = y0 - H * 0.6, y1 + H * 0.6
    items = [(min(s[0], s[2]), max(s[0], s[2]), min(s[1], s[3]), max(s[1], s[3])) for s in det.segments
             if lo <= s[1] <= hi and lo <= s[3] <= hi]
    items += [(t.cx, t.cx, t.cy, t.cy) for t in det.texts if lo <= t.cy <= hi]
    if not items:
        return None
    items.sort()
    groups = [[items[0]]]
    right = items[0][1]
    for it in items[1:]:
        if it[0] - right > W * GAP_RATIO:
            groups.append([])
        groups[-1].append(it)
        right = max(right, it[1])
    boxes = [(min(i[0] for i in g), max(i[1] for i in g), min(i[2] for i in g), max(i[3] for i in g)) for g in groups]
    titles = [t for t in det.texts if title_kw.search(t.text) and len(t.text) <= 40 and lo <= t.cy <= hi]
    out, kept = [], []
    for x0, x1, a, b in boxes:
        w = x1 - x0
        if not (W * 0.6 <= w <= W * 2.5) or not any(x0 <= t.cx <= x1 for t in titles):
            continue
        # 위아래 범위: 이 덩어리의 가로 범위 안에서 옛 도곽 자리와 이어진 선·글자 전부(세워 놓았거나 축척이 큰 장은 더 높다)
        spans = sorted([(min(s[1], s[3]), max(s[1], s[3])) for s in det.segments if x0 <= s[0] <= x1 and x0 <= s[2] <= x1]
                       + [(t.cy, t.cy) for t in det.texts if x0 <= t.cx <= x1])
        runs = []
        for p, q in spans:
            if runs and p - runs[-1][1] <= W * GAP_Y:
                runs[-1][1] = max(runs[-1][1], q)
            else:
                runs.append([p, q])
        a, b = max(runs or [[a, b]], key=lambda r: min(r[1], y1) - max(r[0], y0))
        pad = W * GAP_RATIO / 4
        out.append((x0 - pad, a - pad, x1 + pad, b + pad))
        kept.append((x0, x1))
    # 옛 도곽 하나가 장으로 인정한 두 덩어리를 20% 넘게씩 걸치면 잘못 잡은 것(버릴 조각은 세지 않는다)
    if not any(sum(1 for x0, x1 in kept if min(r[2], x1) - max(r[0], x0) > W * 0.2) >= 2 for r in old):
        return None
    # 같은 크기의 장이 둘 이상 되풀이되고, 옛 도곽보다 많을 때만
    regular = sum(1 for r in out if 0.8 * W <= r[2] - r[0] <= 1.05 * W)
    if regular < 2 or len(out) <= len(old):
        return None
    return out


def spaced_title(sub, title_kw):
    """'창 호 일 람 표 - 1' 처럼 글자를 띄어 적은 도면명(제목을 못 정한 도곽에서만). 붙여 쓴 글 또는 ''. 가장 큰 글자."""
    best = None
    for t in sub.texts:
        han = [w for w in (t.text or "").split() if re.search(r"[가-힣]", w)]
        if len(han) < 3 or any(len(w) != 1 for w in han) or len(t.text) > 40:
            continue
        s = re.sub(r"\s", "", t.text)
        if SCHED.search(s) and not re.search(r"참조|참고", s) and (best is None or t.size > best[0]):
            best = (t.size, s)
    return best[1] if best else ""


def sibling_frames(det, frames, title_kw):
    """번호만 다른 도면명('창호도-1' … '창호도-5') 가운데 도곽이 둘 이상에서 같은 크기·같은 자리로 잡혔으면,
    도곽이 없거나 조각(60% 미만)만 잡힌 형제 도면명에도 같은 자리의 도곽을 둔다. 반환: 새 목록(바꿀 것이 없으면 None)."""
    groups = {}
    for t in det.texts:
        s = re.sub(r"\s", "", t.text or "")
        m = re.fullmatch(r"(.*?)-(\d{1,2})", s)
        if m and len(s) <= 30 and SCHED.search(m[1]):
            groups.setdefault((m[1], round(t.size)), []).append((t, int(m[2])))
    area = lambda r: max(r[2] - r[0], 0) * max(r[3] - r[1], 0)
    cross = lambda a, b: area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))) if min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1]) else 0
    out, changed = list(frames), False
    for key, ts in sorted(groups.items(), key=lambda kv: (-kv[0][1], kv[0][0])):
        if len({n for _, n in ts}) < 3:
            continue
        row_y = sorted(t.cy for t, _ in ts)[len(ts) // 2]
        # 글 저장 순서와 상관없게 왼쪽부터
        ts = sorted(((t, n) for t, n in ts if abs(t.cy - row_y) <= t.size), key=lambda q: (q[0].cx, q[0].cy))
        rel = []          # (도면명에서 본 도곽의 네 변)
        for t, _ in ts:
            got = [r for r in out if r[0] <= t.cx <= r[2] and r[1] <= t.cy <= r[3]]
            if got:
                r = min(got, key=area)
                rel.append((r[0] - t.cx, r[1] - t.cy, r[2] - t.cx, r[3] - t.cy))
        best = max(([b for b in rel if all(abs(x - y) <= 0.05 * (a[2] - a[0]) for x, y in zip(a, b))] for a in rel), key=len, default=[])
        if len(best) < 2:
            continue
        d = [sorted(v)[len(v) // 2] for v in zip(*best)]
        for t, _ in ts:
            new = (t.cx + d[0], t.cy + d[1], t.cx + d[2], t.cy + d[3])
            hit = [r for r in out if cross(r, new) > 0.2 * min(area(r), area(new))]
            if any(not (area(r) < 0.6 * area(new) and cross(r, new) > 0.9 * area(r)) for r in hit):
                continue
            out = [r for r in out if r not in hit] + [new]
            changed = True
        # 형제 도곽의 아래 테두리가 마지막 부호 줄(번호와 종류 사이)을 자른 경우: 바로 아래의 종류 글자까지 늘림
        for t, _ in ts:
            for i, r in enumerate(out):
                if not (r[0] <= t.cx <= r[2] and r[1] <= t.cy <= r[3]):
                    continue
                H = r[3] - r[1]
                kinds = {u.text for u in det.texts if KIND.match(u.text) and r[0] <= u.cx <= r[2] and r[1] <= u.cy <= r[3]}
                cut = [u for u in det.texts if KIND.match(u.text) and r[0] <= u.cx <= r[2] and r[3] < u.cy <= r[3] + H * 0.02
                       and any(r[1] <= n.cy <= r[3] and abs(n.cx - u.cx) <= (u.y1 - u.y0) and 0 < u.cy - n.cy <= (u.y1 - u.y0) * 4
                               and re.fullmatch(r"\d{1,3}[A-Za-z]?", n.text) for n in det.texts)]
                if (len(cut) >= 2 or any(u.text in kinds for u in cut)) and not any(q is not r and cross(q, (r[0], r[3], r[2], r[3] + H * 0.02)) > 0 for q in out):
                    out[i] = (r[0], r[1], r[2], max(u.y1 for u in cut) + (r[2] - r[0]) * 0.001)
                    changed = True
    return out if changed else None


NUMBERED = re.compile(r"[■□●◆▶\s]*(.*(?:일람표|창호도|부호도))\s*-?\s*\(?(\d{1,2})\)?")


DEAD = re.compile(r"폐\s*기(?!\s*물)|변경\s*전|구\s*도면|미\s*사용|사용\s*안\s*함|(참고\s*용|삭\s*제)")      # 쓰지 않는 옛 표에 적는 말(뒤의 둘은 큰 글자일 때만)


def _window_table(name):
    """도면명이 창호 일람표인가: 마감표·철물표, 층 이름이 든 '창호도'(평면도)는 아니다. '창호일람표'·'금속창호도'·'방화문일람표'"""
    from .frames import floors_from_title
    if re.search(r"평면|단면|입면|전개|하드웨어|철물|HARDWARE|유리|마감|재료|목록|범례", name, re.I) or "일람표" not in name and ("층" in name or floors_from_title(name)):
        return False
    return "창호" in name or bool(re.search(r"^부호도|문|창(?!고)|도어|DOOR|WINDOW|셔터|샷시|그릴|갤러리", name, re.I))


def _row_names(texts, labels):
    """표의 행 이름(형태·규격·수량…) 셋 이상이 세로나 가로로 한 줄에 늘어서 있는가. 일반사항 장에 흩어진 '유리'·'마감' 은 아니다"""
    q = [(t, w) for t in texts for w in [re.sub(r"\s", "", t.text or "")] if labels.match(w)][:400]
    return any(len({v for u, v in q if g(u, t)}) >= 3 for t, _ in q
               for g in (lambda u, t: min(abs(u.cx - t.cx), abs(u.x0 - t.x0)) <= 2 * t.size, lambda u, t: abs(u.cy - t.cy) <= t.size))


def _blocks(det, least):
    """서로 닿은 가로선·세로선 덩어리의 네모 [(왼, 위, 오른, 아래)]. least 보다 짧은 선은 보지 않는다"""
    H, V = [], []
    for a, b, c, d in det.segments:
        w, h = abs(a - c), abs(b - d)
        if w >= least and h <= w * .002:
            H.append(((b + d) / 2, min(a, c), max(a, c)))
        elif h >= least and w <= h * .002:
            V.append(((a + c) / 2, min(b, d), max(b, d)))
    H, V = sorted(set(H), key=lambda q: q[1] - q[2])[:3000], sorted(sorted(set(V), key=lambda q: q[1] - q[2])[:3000])      # 긴 것부터
    xs, up, t = [q[0] for q in V], list(range(len(H) + len(V))), least * .02
    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    for i, (y, a, b) in enumerate(H):
        for j in range(bisect_left(xs, a - t), bisect_right(xs, b + t)):
            if V[j][1] - t <= y <= V[j][2] + t:
                up[root(len(H) + j)] = root(i)
    box, n = {}, {}
    for i, q in enumerate([(a, y, b, y) for y, a, b in H] + [(x, p, x, q) for x, p, q in V]):
        k = root(i)
        o = box.get(k, q)
        box[k], n[k] = (min(o[0], q[0]), min(o[1], q[1]), max(o[2], q[2]), max(o[3], q[3])), n.get(k, 0) + 1
    return [b for k, b in box.items() if n[k] >= 6]


def title_blocks(det, frames):
    """바깥 테두리 없이 표만 있고 장마다 번호 붙은 도면명('창호도-1', '창호일람표-2')이 표 옆에 적힌 파일: 어느 도곽에도 들지 않은 도면명마다
    가장 가까운 표(서로 닿은 괘선 덩어리)를 도곽으로 한다. 도면명 둘 이상이 저마다 다른 표와 짝지어질 때만. 반환: 새 목록 또는 None.
    그 표들에 거의 다 덮이는 옛 도곽은 뺀다. 걸치기만 하는 옛 도곽이 있거나, 옛 도곽이 이미 표마다 있으면 손대지 않는다.
    옛 도곽 안의 부호가 새 도곽에 다 들지 않거나, 남는 옛 일람표에 같은 부호가 있거나, 표 곁에 '폐기' 같은 글이 있어도 손대지 않는다."""
    from .unread70 import codes
    from .frames import SCHED_LABELS
    area = lambda r: max(r[2] - r[0], 0) * max(r[3] - r[1], 0)
    cut = lambda a, b: (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])) if min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1]) else (0, 0, 0, 0)
    groups, frames, made, old = {}, list(frames), [], list(frames)
    for t in det.texts:
        m = NUMBERED.fullmatch(t.text or "") if len(t.text or "") <= 30 else None
        if m and _window_table(re.sub(r"\s", "", m[1])) and not any(r[0] <= t.cx <= r[2] and r[1] <= t.cy <= r[3] for r in frames):
            groups.setdefault((re.sub(r"\s", "", m[1]), round(t.size, 1)), []).append((t, int(m[2])))
    for key, ts in sorted(groups.items(), key=lambda kv: (-kv[0][1], kv[0][0])):
        if len({n for _, n in ts}) < 2 or len({n for _, n in ts}) != len(ts):
            continue
        gap = sorted(min(max(abs(a.cx - b.cx), abs(a.cy - b.cy)) for b, _ in ts if b is not a) for a, _ in ts)      # 도면명마다 가장 가까운 다른 도면명까지
        D = gap[len(gap) // 2]                    # 한두 장만 어긋나게 놓여도 장 크기를 잘못 재지 않게 가운데 값
        if key[1] <= 0 or gap[0] < 40 * key[1]:                       # 도면 목록처럼 다닥다닥 적은 것
            continue
        big = [b for b in _blocks(det, D * .05) if b[2] - b[0] >= .3 * D and b[3] - b[1] >= .2 * D and b[2] - b[0] <= 3 * D and b[3] - b[1] <= 3 * D]
        far = lambda b, t: max(b[0] - t.cx, t.cx - b[2], 0) + max(b[1] - t.cy, t.cy - b[3], 0)
        got = []
        for t, _ in ts:
            b = min(big, key=lambda b: (round(far(b, t) / D, 3), -area(b)), default=None)      # 거리가 같으면 큰 덩어리(표 안의 작은 칸이 아니라)
            if b and far(b, t) <= .35 * D:
                got.append((b, t))
        if len(got) < 2 or len({b for b, _ in got}) != len(got):
            continue
        new = []
        for b, t in got:
            p = .01 * (b[2] - b[0])
            new.append((min(b[0], t.x0) - p, min(b[1], t.y0) - p, max(b[2], t.x1) + p, max(b[3], t.y1) + p))
        if any(area(cut(a, b)) > .02 * min(area(a), area(b)) for i, a in enumerate(new) for b in new[i + 1:]):
            continue
        keep, bad = [], any(area(cut(a, b)) > .02 * min(area(a), area(b)) for a in new for b in made)      # 같은 표에 도면명을 두 번 적은 것
        for r in frames:
            c = sum(area(cut(r, q)) for q in new) / (area(r) or 1)
            if c < .03 and not any(area(cut(r, q)) > .03 * area(q) for q in new):
                keep.append(r)
            elif c < .8 or sum(area(cut(r, b)) for b, _ in got) < .5 * area(r):      # 어정쩡하게 걸쳤거나, 표가 아니라 표와 도면명 사이 여백에 있던 것
                bad = True
        if bad:
            continue
        inside = lambda r: [t for t in det.texts if r[0] <= t.cx <= r[2] and r[1] <= t.cy <= r[3]]
        have = [codes(inside(a)) for a in new]
        every = {c for q in have for c in q}
        for r in frames:
            if r not in keep:                     # 없어지는 옛 도곽의 부호는 새 도곽에 모두 있어야 한다(장 아래쪽의 작은 표)
                left = [t for t in inside(r) if not any(q[0] <= t.cx <= q[2] and q[1] <= t.cy <= q[3] for q in new)]
                bad = bad or bool(codes(left)) or bool(set(codes(inside(r))) - every)      # 두 표의 경계에 갈라지는 두 줄 부호도
            elif r in made:                       # 앞에서 새로 잡은 표와 같은 부호면 한쪽은 옛 판이다
                bad = bad or bool(every & set(codes(inside(r))))
            elif not bad:            # 이미 읽던 일람표(큰 도면명이 있거나 행 이름 셋 이상이 한 줄로 늘어섬)와 같은 부호면 옛 판이다
                tx = inside(r)
                s = [re.sub(r"\s", "", t.text or "") for t in tx if t.size >= .5 * key[1]]
                if any(len(q) <= 30 and SCHED.search(q) and ("창호" in q or _window_table(q)) and not re.search(r"참조|참고|평면", q) for q in s) \
                        or _row_names(tx, SCHED_LABELS):
                    bad = bool(every & set(codes(tx)))
        near = [(b[0] - .15 * D, b[1] - .15 * D, b[2] + .15 * D, b[3] + .15 * D) for b in new]
        for t in det.texts:
            dead = not bad and t.size >= .5 * key[1] and any(not m[1] or t.size >= .8 * key[1] for m in DEAD.finditer(t.text or ""))
            if dead and not any(r[0] <= t.cx <= r[2] and r[1] <= t.cy <= r[3] for r in keep) and any(q[0] <= t.cx <= q[2] and q[1] <= t.cy <= q[3] for q in near):
                bad = True
        # 옛 도곽이 이미 표를 잡고 있으면(도면명만 밖에 있음) 그대로 둔다: 통째로 빠진 표가 둘 이상이거나, 옛 도곽 하나가 표 둘에 걸쳤을 때만
        # 표로 치려면 안에 창호 부호 글이 있어야 한다(도면명이 적힌 표제란 칸이 아니라)
        lost = sum(all(area(cut(a, r)) < .05 * area(a) for r in frames) and bool(q) for a, q in zip(new, have))
        across = any(sum(area(cut(a, r)) > .2 * area(a) for a in new) >= 2 for r in frames)
        if not bad and (lost >= 2 or across):        # across: 옛 도곽 하나가 표 둘에 걸침
            frames, made = keep + new, made + new
    det.title_block_frames = made if len(old) == 1 else []      # 원래 한 장이던 파일만(남은 그 장이 파일 이름을 도면명으로 쓴다)
    return frames if made else None
