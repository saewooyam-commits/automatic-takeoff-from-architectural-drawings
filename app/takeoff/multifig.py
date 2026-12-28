"""v70 한 칸에 떨어져 그린 그림이 여럿인 부호 — 폭을 더하기 전에 그림마다 이름이 있는지 본다.

첫 읽기는 떨어진 그림들을 '한 창의 조각'으로 보고 폭을 더한다. 모서리에서 꺾어 펼친 큰 창은 그것이 맞지만, 그림마다 이름이 따로 적힌 칸은
서로 다른 창이거나 같은 창을 두 번 그린 것이다. 그림은 framesize 의 '확실한' 네모(네 모서리에서 창틀 선이 끝남)만 쓴다.
  ① 그림마다 층 글('2층', '3~5층' …): 층마다 크기가 다른 창 → 그림마다 한 줄(부호, 부호(2) …), 층 글을 위치로 남겨 평면도 층으로 수량을 나눈다
  ② '(외측)' '(내측)': 이중창을 바깥·안쪽에서 본 같은 창 → 한 그림의 크기
  ③ 그림마다 변형 부호(14a, 14b): 변형 부호마다 자기 그림의 크기. 머리 부호는 크기가 모두 같을 때만 그 크기
  ④ 그 밖의 서로 다른 이름: 크기가 모두 같으면 그 크기(변형), 다르면 비우고 크기를 적는다. '정면·측면' 처럼 한 창의 면 이름이면 손대지 않는다
  ⑤ 이름이 없고 그림 사이·앞이 창틀 없는 벽인데 그 폭까지 더해 읽은 칸: 그림마다 조각으로
  ⑥ 그림마다 층 바닥 표시(16FL … 13FL / 13FL … 8FL)가 있고 앞 그림의 맨 아래층이 다음 그림의 맨 위층: 층을 나눠 옆으로 늘어놓은 한 창 → 폭은 그대로, 높이를 더한다
스위치: rules.json '일람표칸'.'칸안여러그림'. 끄면 앞 버전과 같다."""
import copy
import re
import statistics

from . import framesize, pieces
from .dupsize import floors_in

FLOOR = re.compile(r"^[\(\[<]?(지상|지하|B)?\d{1,2}(층|F)?([~,·\-∼](지상|지하|B)?\d{1,2}(층|F)?)*(층|F)?[\)\]>]?$", re.I)
OUT, IN = re.compile(r"^\(?(외측|외부|실외|바깥쪽?|OUT(SIDE)?)\)?$", re.I), re.compile(r"^\(?(내측|내부|실내|안쪽?|IN(SIDE)?)\)?$", re.I)
FACE = re.compile(r"정면|측면|배면|전면|후면|좌|우|[A-Z가-라]\s*면|전개|단면|평면|입면|MATCH|이어|[동서남북]{1,2}\s*(?:측|쪽|향|면)|\b(?:EAST|WEST|SOUTH|NORTH|FRONT|SIDE|REAR|LEFT|RIGHT)\b", re.I)
ANGLE = re.compile(r"^\d{2,3}(?:\.\d+)?\s*(?:°|˚|º|%%[dD]|도)$")          # 그림 사이에 적은 꺾인 각도: 한 창을 펼친 것
OWN_SPEC = re.compile(r"적힌 규격|적힌 크기|글 규격|규격 글")
word = lambda t: re.sub(r"\s", "", t.text)


say = lambda qs: " / ".join(f"{q['w']:,}×{q['h']:,}" for q in qs)
named = lambda ws, qs: ", ".join(f"{w} {q['w']:,}×{q['h']:,}" for w, q in zip(ws, qs))


def figures(ev):
    """서로 100mm 넘게 떨어진 확실한 네모들(큰 것부터 골라 왼쪽부터 늘어놓음)"""
    g, out = 100 / ev["scale"], []
    for q in sorted((q for q in ev["rects"] if q["grade"] == 2), key=lambda q: -q["w"] * q["h"]):
        a = q["box"]
        if all(a[0] > b[2] + g or a[2] < b[0] - g or a[1] > b[3] + g or a[3] < b[1] - g for b in (p["box"] for p in out)):
            out.append(q)
    return sorted(out, key=lambda q: (q["box"][0], q["box"][1]))


def side_by_side(figs):
    return all(p["box"][2] < q["box"][0] for p, q in zip(figs, figs[1:]))


def labels(sheet, region, figs, h):
    """그림마다 하나씩, 같은 높이에 적힌 서로 다른 이름 줄. 가장 가까운 줄의 글 목록 또는 None"""
    l, t, r, b = region
    y0, y1 = min(q["box"][1] for q in figs), max(q["box"][3] for q in figs)
    cand = [x for x in sheet.texts if x.angle == 0 and l - h <= x.cx <= r + h and t - 6 * h <= x.cy <= b + h and not y0 < x.cy < y1
            and re.search(r"[가-힣A-Za-z]", x.text)]
    rows = []
    for x in sorted(cand, key=lambda x: x.cy):
        if rows and abs(rows[-1][0].cy - x.cy) <= .5 * h:
            rows[-1].append(x)
        else:
            rows.append([x])
    best = None
    for row in rows:
        own = [[x for x in row if q["box"][0] - 2 * h <= x.cx <= q["box"][2] + 2 * h] for q in figs]
        if any(len(o) != 1 for o in own) or len(row) != len(figs) or len({word(o[0]) for o in own}) != len(figs):
            continue
        y = row[0].cy
        d = min(abs(y - y0), abs(y - y1))
        if d <= 25 * h and (best is None or d < best[0]):
            best = (d, [o[0] for o in own])
    return best and best[1]


def _set(it, w, h, note):
    it.width, it.height = w, h
    it.notes[:] = [n for n in it.notes if not n.startswith(("한 칸에 조각으로 나눠", "크기 확인: 창틀 네 모서리", "펼쳐 그린 그림")) and n != "치수 자동인식 실패"]
    it.notes.append(note)
    for k in ("b68_pieces", "vbands", "stepped", "pieces"):
        if getattr(it, k, None):
            setattr(it, k, None)


def _near(fig, region, h):
    a, m = fig["box"], 6 * h
    return (max(region[0], a[0] - m), region[1], min(region[2], a[2] + m), region[3])


def _variants(it, items, region):
    """칸 안에 있는, 이 부호에 글자를 붙인 변형 부호(14 → 14a, 14b)"""
    inside = lambda b: region[0] <= (b[0] + b[2]) / 2 <= region[2] and region[1] <= (b[1] + b[3]) / 2 <= region[3]
    return [o for o in items if o is not it and getattr(o, "tag_box", None) and o.type == it.type
            and re.fullmatch(re.escape(it.code) + r"-?[A-Za-z]", o.code) and inside(o.tag_box)]


LEVEL = re.compile(r"(ROOF|RF|(?:지상)?(\d{1,2})(?:ST|ND|RD|TH|층)?)\.?F?\.?L\.?", re.I)


def _levels(sheet, region, h):
    """그림마다의 층 바닥 표시 줄: [(왼쪽 x, 층 목록(위 → 아래), 맨 위 y, 맨 아래 y)]. 앞 그림의 맨 아래층 = 다음 그림의 맨 위층일 때만, 아니면 []"""
    l, t, r, b = region
    cols = []
    for x in sorted((x for x in sheet.texts if x.angle == 0 and l <= x.cx <= r and t <= x.cy <= b), key=lambda x: x.x0):
        m = LEVEL.fullmatch(word(x))
        if not m:
            continue
        n = int(m.group(2)) if m.group(2) else 99
        c = next((c for c in cols if abs(c[0] - x.x0) <= 4 * h), None)
        if c:
            c[1].append((x.cy, n))
        else:
            cols.append((x.x0, [(x.cy, n)]))
    cols = [(x, [n for _, n in sorted(v)], min(v)[0], max(v)[0]) for x, v in cols if len(v) >= 2]
    if len(cols) < 2 or any(a <= b for _, v, _, _ in cols for a, b in zip(v, v[1:])) or any(p[1][-1] != q[1][0] for p, q in zip(cols, cols[1:])):
        return []
    return cols


def by_level(sheet, it, region, h):
    """⑥ 층을 나눠 늘어놓은 한 창: (폭, [그림마다 높이], 층 글), (폭, 적힌 전체 높이, 층 글) 또는 (None, [(폭, 높이)], 층 글). 그런 칸이 아니거나 치수를 다 못 찾으면 None"""
    cols = _levels(sheet, region, h)
    if not cols:
        return None
    ds = [d for d in sheet.dims if d["val"] >= 1 and d["span"][1] - d["span"][0] > 1e-6 and region[1] - h <= d["ty"] <= region[3] + h]
    ends = [c[0] for c in cols[1:]] + [region[2]]
    got = []
    for (x, fl, y0, y1), x1 in zip(cols, ends):
        near = [d for d in ds if x <= d["tx"] <= x1]
        if not near:
            return None
        s = statistics.median(d["val"] / (d["span"][1] - d["span"][0]) for d in near)
        hs = framesize._chains([d for d in near if d["o"] == "h"], 3 / s)
        vs = [c for c in framesize._chains([d for d in near if d["o"] == "v"], 3 / s) if c[0] <= y0 + 3 * h and c[1] >= y1 - 3 * h]
        if not hs or not vs:
            return None
        _, H = framesize._sheet_lines(sheet)
        m = 40 / s
        top, low = min(c[0] for c in vs), max(c[1] for c in vs)
        # 폭: 양 끝에서 창틀 가로대들이 끝나는 줄 가운데 가장 넓은 것(축선까지 잰 줄은 그 끝에 가로대가 없다)
        def bars(a, b):                             # 폭 안에 들어 있으면서 왼쪽 끝·오른쪽 끝에 닿는 가로대가 각각 셋 이상(층 바닥 표시선은 폭 밖으로 나간다)
            inn = [q for q in H.L if top - m <= q[0] <= low + m and q[1] >= a - 2.5 * m and q[2] <= b + 2.5 * m]
            return sum(1 for q in inn if q[1] <= a + 2.5 * m) >= 3 and sum(1 for q in inn if q[2] >= b - 2.5 * m) >= 3
        w = max([c for c in hs if bars(c[0], c[1])] or hs, key=lambda c: (round(c[2]), -c[3]))
        # 높이: 양 끝에 창틀 가로선이 있는 줄, 치수 하나로 잰 줄, 긴 줄부터
        idx = framesize._Idx([q for q in H.L if q[2] >= w[0] and q[1] <= w[1]])
        drawn = [c for c in vs if min(idx.cover(y, w[0], w[1], m) for y in c[:2]) >= .5]
        # 다음 그림과 만나는 층에서는 그 층 표시에 가까운 줄(그 아래로 조금 더 그린 이음 자리를 두 번 재지 않게)
        first, last = x == cols[0][0], x == cols[-1][0]
        gap = lambda c: round(((0 if first else abs(c[0] - y0)) + (0 if last else abs(c[1] - y1))) * s / 200)
        v = min(drawn or vs, key=lambda c: (gap(c), -round(c[2], -2), c[3]))
        same = lambda p, q: abs(v[0] - p) <= 3 * h and abs(v[1] - q) <= 3 * h
        if not same(y0, y1) and any(same(c[2], c[3]) for c in cols if c[0] != x):
            return None                             # 옆 그림의 세로 치수가 넘어온 것(치수를 층 글 왼쪽에 적은 그림)
        got.append((int(round(w[2])), int(round(v[2])), (v[1] - v[0]) * s, f"{'옥상' if fl[0] == 99 else str(fl[0])}~{fl[-1]}층", [c[2] for c in vs if c[3] == 1 and c[2] > 1.2 * (c[1] - c[0]) * s]))
    names = [g[3] for g in got]
    real = sum(g[2] for g in got)
    whole = {int(round(v)) for g in got for v in g[4] if abs(v - real) <= .05 * real}
    one_width = max(g[0] for g in got) - min(g[0] for g in got) <= 30
    if whole:                                       # 나눠 그린 그림마다 전체 높이를 적은 도면: 그 높이를 쓰고 조각은 만들지 않는다
        return (got[0][0], whole.pop(), names) if len(whole) == 1 and one_width else None    # 적힌 전체 높이가 서로 다르면 더하지 않는다
    if one_width:
        return got[0][0], [g[1] for g in got], names
    return None, [(g[0], g[1]) for g in got], names


def apply(sheet, items, door_re, level=False):
    if not getattr(sheet, "dims", None) or not sheet.texts:
        return
    h = statistics.median([t.y1 - t.y0 for t in sheet.texts])
    for it in sorted(items, key=lambda i: len(i.code)):     # 머리 부호(14)를 변형 부호(14a)보다 먼저: 목록 순서와 무관하게
        rg = getattr(it, "region", None)
        if not rg or getattr(it, "region_sheet", None) is not sheet or any(framesize.WRITTEN.search(n) or "돌려 그린" in n for n in it.notes):
            continue
        ev = framesize.read(sheet, rg, h, bool(door_re.search(it.type or "")))
        lv = by_level(sheet, it, rg, h) if level and not getattr(it, "fold_marks", None) else None
        if lv and lv[0] and isinstance(lv[1], int):
            if (it.width, it.height) != lv[:2]:
                _set(it, lv[0], lv[1], f"층을 나눠 옆으로 늘어놓은 한 창({', '.join(lv[2])}): 그림에 적힌 전체 높이 {lv[1]:,} 를 씀. 층마다 폭이 다른 자리(계단 모양)는 반영하지 않음, 확인")
            continue
        if lv and lv[0]:
            w, hs, ws = lv
            _set(it, w, sum(hs), f"층을 나눠 옆으로 늘어놓은 한 창({', '.join(f'{n} {w:,}×{v:,}' for n, v in zip(ws, hs))}) → 높이를 더함. 층마다 폭이 다른 자리(계단 모양)는 반영하지 않음, 확인")
            it.b68_pieces = {"pieces": [(w, v) for v in hs], "w": w, "h": sum(hs), "src": "층을 나눠 옆으로 늘어놓은 그림마다 한 조각"}
            continue
        if lv:
            _set(it, None, None, f"층을 나눠 옆으로 늘어놓은 한 창인데 그림마다 폭이 다름({', '.join(f'{n} {w:,}×{v:,}' for n, (w, v) in zip(lv[2], lv[1]))}) → 크기를 정하지 못해 비움, 확인")
            continue
        figs = figures(ev) if ev and ev["grade"] == 2 else []
        if len(figs) < 2 or not side_by_side(figs):
            continue
        sizes = {(q["w"], q["h"]) for q in figs}
        big = max(figs, key=lambda q: q["w"] * q["h"])
        subs = _variants(it, items, rg)
        if len(subs) == len(figs):
            subs.sort(key=lambda o: (o.tag_box[0] + o.tag_box[2]) / 2)
            got = list(zip(subs, figs))
            if all(min(figs, key=lambda q: abs((q["box"][0] + q["box"][2]) / 2 - (o.tag_box[0] + o.tag_box[2]) / 2)) is q for o, q in got) or \
                    all((q["box"][2] < (o.tag_box[0] + o.tag_box[2]) / 2 and (n is None or (o.tag_box[0] + o.tag_box[2]) / 2 < n["box"][0]))
                        for (o, q), n in zip(got, figs[1:] + [None])):
                for o, q in got:
                    if not (o.width and o.height and any(OWN_SPEC.search(n) for n in o.notes)):     # 글로 적힌 규격이 먼저(그림 칸은 그래도 자기 것)
                        _set(o, q["w"], q["h"], f"{it.code} 칸 안에 그림마다 변형 부호가 있음 → 이 부호의 그림 {q['w']:,}×{q['h']:,}")
                    o.region, o.region_sheet = _near(q, rg, h), sheet
                one = len(sizes) == 1
                _set(it, big["w"] if one else None, big["h"] if one else None,
                     f"이 칸의 그림은 변형 부호 {', '.join(o.code for o in subs)} 의 것({say(figs)})" + ("" if one else " → 크기를 비움") + ", 일람표 개수는 변형 부호를 모두 합친 수")
                it.split_codes = [o.code for o in subs]
                it.qty = None
            continue
        if subs:
            continue
        tx = labels(sheet, rg, figs, h)
        if tx:
            ws = [word(x) for x in tx]
            fl = [floors_in(w if "층" in w else re.sub(r"F", "층", w.upper())) for w in ws]
            if all(FLOOR.match(w) for w in ws) and all(fl) and not any(a & b for i, a in enumerate(fl) for b in fl[i + 1:]):
                if len(sizes) == 1:
                    _set(it, big["w"], big["h"], f"층마다 그림이 따로 있고 크기는 같음({', '.join(ws)}: {big['w']:,}×{big['h']:,})")
                    continue
                _by_floor(it, items, figs, ws, fl, rg, h)
                continue
            if len(figs) == 2 and (OUT.match(ws[0]) and IN.match(ws[1]) or IN.match(ws[0]) and OUT.match(ws[1])) and len(sizes) == 1:
                if it.width and abs(it.width - 2 * big["w"]) <= 60:      # 두 그림의 합으로 읽힌 폭을 접으면 유리 겹수(twin)가 알게 남긴다
                    it.inout_pair = {"width": big["w"], "read": it.width, "labels": tuple(re.sub(r"[()]", "", w) for w in ws), "fixed": True}
                _set(it, big["w"], big["h"], f"외측·내측에서 본 같은 창을 두 번 그림 → 한 그림의 크기 {big['w']:,}×{big['h']:,}")
                continue
            if any(FACE.search(w) for w in ws):
                continue
            y0, y1 = min(q["box"][1] for q in figs), max(q["box"][3] for q in figs)      # 그림 띠에서 떨어진 평면도의 문 열림 각도도 아니다
            if any(rg[1] - h <= t.cy <= rg[3] + h and y0 - 4 * h <= t.cy <= y1 + 4 * h and figs[0]["box"][0] <= t.cx <= figs[-1]["box"][2] and ANGLE.match(t.text.strip())
                   and not any(q["box"][0] < t.cx < q["box"][2] and q["box"][1] < t.cy < q["box"][3] for q in figs) for t in sheet.texts):      # 그림 안의 각도는 문 열림 각도
                continue                           # 모서리에서 꺾어 펼친 한 창
            if len(sizes) == 1:
                _set(it, big["w"], big["h"], f"그림마다 이름이 다름({' / '.join(ws)}), 크기는 같음 → 한 그림의 크기 {big['w']:,}×{big['h']:,}")
            elif it.width and abs(it.width - sum(q["w"] for q in figs)) <= 30:
                _set(it, None, None, f"한 칸에 이름이 다른 그림 {len(figs)}개({named(ws, figs)}) → 어느 크기인지 정하지 못해 비움, 확인")
            continue
        _walls(sheet, it, ev, figs)


def _by_floor(it, items, figs, ws, fl, rg, h):
    """층마다 크기가 다른 그림 → 그림마다 한 줄"""
    if any(o.code.startswith(it.code + "(") for o in items):
        return
    by = dict(getattr(it, "qty_by_floor", None) or {})
    head = f"층마다 크기가 다른 그림({named(ws, figs)})"
    base, at = it.code, items.index(it)
    notes = list(it.notes)
    for k, (q, w, f) in enumerate(zip(figs, ws, fl)):
        o = it if k == 0 else copy.copy(it)
        if k:
            o.notes = list(notes)
            o.code = f"{base}({k + 1})"
            o.dup_sheet_variant = True
        _set(o, q["w"], q["h"], f"{head} → 이 줄은 {w} 그림")
        o.location, o.floor_fig = w, True
        o.region = _near(q, rg, h)
        n = sum(v for c, v in by.items() if c in f)
        o.qty_by_floor = {c: v for c, v in by.items() if c in f}
        o.qty = n or None
        if k:
            items.insert(at + k, o)


def _below_blank(sheet, ev, figs, h):
    """읽은 높이 h 가 그림들과 그 아래(위) 바닥선까지의 빈자리를 함께 잰 것인가"""
    x0, x1, y0, y1 = figs[0]["box"][0], figs[-1]["box"][2], figs[0]["box"][1], figs[0]["box"][3]
    m = 30 / ev["scale"]
    for c in ev["vs"]:
        if abs(c[2] - h) > 5 or c[0] > y0 + m or c[1] < y1 - m or h <= figs[0]["h"]:
            continue
        a, b = (y1, c[1]) if c[1] - y1 > m else (c[0], y0)
        if (c[1] - y1 > m) == (y0 - c[0] > m):       # 위·아래 한쪽으로만 뻗은 치수여야 빈자리가 있다
            continue
        # 세로선: 빈자리 안의 선, 그리고 창에서 빈자리로 이어져 내려간(올라간) 창틀 선(빈자리 끝을 지나치는 기준선은 빼고)
        if any(x0 < q[0] < x1 and q[1] >= min(a, y0) - m and q[2] <= max(b, y1) + m and (q[1] >= a - m and q[2] <= b + m or min(q[2], b) - max(q[1], a) > m) for q in ev["V"].L) or \
                any(a + m < q[0] < b - m and min(q[2], x1) - max(q[1], x0) > m for q in ev["H"].L) or any(x0 < t.cx < x1 and a < t.cy < b for t in sheet.texts):
            continue
        return True
    return False


def _walls(sheet, it, ev, figs):
    """이름 없는 떨어진 그림: 첫 읽기가 그림 밖(창틀 없는 벽)의 치수까지 더했을 때만 그림마다 조각으로"""
    if getattr(it, "fold_marks", None) or pieces.piece_spec(it):
        return                                      # 모서리에서 꺾어 펼친 큰 틀이거나 첫 읽기가 이미 조각으로 갈라 읽은 칸: 뺄 구간은 그쪽 판독이 정한다
    if not it.width or not it.height or len({q["h"] for q in figs}) != 1 or abs(it.height - figs[0]["h"]) > 30 and not _below_blank(sheet, ev, figs, it.height):
        return
    total = sum(q["w"] for q in figs)
    if it.width <= total + 30:
        return
    x0, x1 = min(a[0] for a in ev["hs"]), max(a[1] for a in ev["hs"])
    y0, y1 = figs[0]["box"][1], figs[0]["box"][3]
    m = 30 / ev["scale"]
    edges = [min(x0, figs[0]["box"][0])] + [v for q in figs for v in (q["box"][0], q["box"][2])] + [max(x1, figs[-1]["box"][2])]
    for a, b in zip(edges[::2], edges[1::2]):       # 그림 밖 자리마다: 창틀 선(기준선처럼 그림을 지나쳐 뻗지 않는 선)과 글이 없어야 벽이다
        if b - a <= 2 * m:
            continue
        if any(a + m < q[0] < b - m and q[1] < y1 - m and q[2] > y0 + m and q[1] >= y0 - m and q[2] <= y1 + m for q in ev["V"].L):
            return
        if any(y0 - m <= q[0] <= y1 + m and min(q[2], b) - max(q[1], a) > m and q[1] >= a - m and q[2] <= b + m for q in ev["H"].L):
            return
        if any(a < t.cx < b and y0 < t.cy < y1 for t in sheet.texts):
            return
    old = f"{it.width:,}×{it.height:,}"
    _set(it, total, figs[0]["h"], f"떨어진 창틀 {len(figs)}개({say(figs)}), 사이·옆은 창틀 없는 벽 → 창틀만 더함(치수를 모두 더하면 {old})")
    it.b68_pieces = {"pieces": [(q["w"], q["h"]) for q in figs], "w": total, "h": figs[0]["h"], "src": "일람표 그림에서 서로 떨어진 창틀마다 한 조각"}
