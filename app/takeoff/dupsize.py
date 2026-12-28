"""v68 P3: 일람표에 같은 부호가 다른 크기로 두 번(이상) 그려진 것.

① 다른 장에 그려진 둘째 크기를 버리지 않고 `부호(2)` 줄로 올린다(rules.json 부호짝.중복부호두줄).
② 평면도의 부호 자리를 크기별로 나눈다(부호짝.중복부호자리나누기). 자리마다
   - 그려진 창 폭: 창 레이어 선 묶음의 긴 변이 어느 크기의 폭과 맞는가(1.5% 안, 하나만)
   - 폭 글: 자리 둘레의 'frame w:4,000' 같은 글이 어느 크기의 폭과 같은가
   - 개수: 남은 자리는 일람표 개수 합이 자리 수와 같을 때만 남은 칸에 넣는다
   - 칸의 위치 글: 실명(계단실·경비실 …)이 그 자리 둘레의 글과 맞는가
   - 층: 다른 크기들의 층 범위가 그 자리 층을 빼는가
   서로 어긋나지 않는 근거가 있는 자리만 정한다. 모든 자리가 정해지고, 묶음 전체에서 근거가 하나 더 맞을 때
   (폭과 위치·층 글이 같은 자리에서 일치 / 칸의 층 범위 = 정해진 자리의 층 / 일람표 개수 = 나눈 개수)만 나눈다.
   하나라도 모자라면 앞 버전대로(첫 부호에 모두 셈) 두고 둘째 줄은 수량을 비워 확인사항 맨 위에 올린다.
"""
import copy
import functools
import math
import re
from collections import Counter, defaultdict

WIN_LAYER_RE = re.compile(r"(^|[$|_\-.\s])(WIN|WID|WINDOW|FIX|CW|GLASS|GLAZ|창호|창)\d*$", re.I)
ROOMS = ["계단실", "경비실", "옥상", "중정", "주출입구", "화장실", "기계실", "전기실", "발코니", "복도", "창고", "사무실",
         "관리실", "승강기홀", "현관", "대피공간", "주차장", "홀"]
WIN_SEGS = set()          # 창 레이어로 그린 선(좌표 값). dxf_source.load_dxf 가 keep 을 부른다


def on(rules, key):
    return bool(((rules or {}).get("부호짝") or {}).get(key))


def keep(sh, rec):
    """dxf_source.load_dxf 끝에서(바깥 파일만): 창 레이어 선의 좌표 값을 남긴다."""
    if not rec:
        return
    good = {L for L in set(rec.values()) if L and WIN_LAYER_RE.search(L)}
    if good:
        WIN_SEGS.update(q for q in sh.segments if rec.get(q) in good)


def atomic(fn):
    """수량을 옮기는 함수: 중간에 오류가 나면 부르기 전 상태로 되돌리고 오류를 다시 낸다(반쯤 옮긴 수량을 남기지 않는다)."""
    @functools.wraps(fn)
    def run(*args, **kw):
        pc = next(a for a in args if hasattr(a, "plan_frames") or hasattr(a, "positions"))
        items = next(a for a in args if a is not pc and isinstance(a, (dict, list)))
        counts = {k: Counter(v) for k, v in pc.items()}
        attrs = {k: _copy(v) for k, v in vars(pc).items() if k != "plan_frames"}
        tags = [(tg, list(tg)) for _, _, tg in getattr(pc, "plan_frames", ())]
        keys = list(items) if isinstance(items, dict) else None
        rows = [(it, list(it.notes), getattr(it, "dup_unresolved", None))
                for it in (items.values() if keys is not None else items)]
        try:
            return fn(*args, **kw)
        except Exception:
            pc.clear()
            pc.update(counts)
            for k in [k for k in vars(pc) if k not in attrs and k != "plan_frames"]:
                delattr(pc, k)
            for k, v in attrs.items():
                setattr(pc, k, v)
            for tg, old in tags:
                if list(tg) != old:
                    tg[:] = old
            if keys is not None:
                for k in [k for k in items if k not in keys]:
                    del items[k]
            for it, notes, unresolved in rows:
                it.notes[:] = notes
                if getattr(it, "dup_unresolved", None) != unresolved:
                    it.dup_unresolved = unresolved
            raise
    return run


def _copy(v):
    if isinstance(v, Counter):
        return Counter(v)
    if isinstance(v, dict):
        return {k: (set(x) if isinstance(x, set) else list(x) if isinstance(x, list) else x) for k, x in v.items()}
    if isinstance(v, (list, set)):
        return type(v)(v)
    return v


def moved_mark(plan_counts, code, why):
    """P3 가 평면도 수를 바꾼 부호: 교차검증에서 '확정: 두 번째 집계' 대신 까닭을 적는다(두 번째 집계 alt 는 건드리지 않는다)."""
    got = getattr(plan_counts, "p3_moved", None)
    if got is None:
        got = plan_counts.p3_moved = {}
    got[code] = why


def base_of(code):
    return re.sub(r"\(\d+\)$", "", code)


def differs(a, b):
    """두 크기가 읽기 오차가 아니라 다른 창이라고 볼 만큼 다른가(한 변이 10% 넘게, 또는 300mm 넘게)."""
    for x, y in ((a.width, b.width), (a.height, b.height)):
        if x and y and (abs(x - y) > 300 or max(x, y) / min(x, y) > 1.1):
            return True
    return False


def same_cell(a, b):
    """두 줄이 같은 파일의 같은 자리(부호 태그)를 다른 도곽으로 두 번 읽은 것인가(겹친 도곽 테두리)."""
    p, q = getattr(a, "tag_box", None), getattr(b, "tag_box", None)
    fa, fb = getattr(getattr(a, "region_sheet", None), "source", None), getattr(getattr(b, "region_sheet", None), "source", None)
    return bool(p and q and fa == fb and abs(p[0] - q[0]) < 1000 and abs(p[1] - q[1]) < 1000)


def add_variant(items, cur, it, diag_rows, hold=False):
    """다른 장의 같은 부호 · 다른 크기 → `부호(n)`. 이미 올린 변형과 크기가 같으면 그 줄로 본다. 반환: 처리했으면 True."""
    if not (cur.width and cur.height and it.width and it.height) or not differs(cur, it) or same_cell(cur, it):
        return False
    probe = copy.copy(it)                    # 긴 변을 창 선으로 바로잡으면 같은 크기인지 먼저 본다
    probe.notes = list(it.notes)
    _check_long_side(probe, [], hold)
    if not differs(cur, probe):
        cur.qty = cur.qty or it.qty
        cur.notes.append(f"'{it.code}' 가 다른 장({it.sheet})에는 {it.width}×{it.height} 로 읽혔으나 창 선 길이로 보면 같은 크기 "
                         f"{probe.width}×{probe.height} → 한 줄로 봄, 확인")
        return True
    base, n = it.code, 2
    while f"{base}({n})" in items:
        v = items[f"{base}({n})"]
        if not differs(v, probe):
            v.qty = v.qty or it.qty
            return True
        n += 1
    it.code = f"{base}({n})"
    it.dup_sheet_variant = True
    it.notes.append(f"'{base}' 부호가 다른 장에 다른 크기로 또 그려짐({cur.sheet} {cur.width}×{cur.height} / {it.sheet} {it.width}×{it.height}) "
                    f"→ {it.code} 로 따로 올림, 확인")
    items[it.code] = it
    _check_long_side(it, diag_rows, hold)
    say = f"{base} 부호가 일람표 두 장에 다른 크기로 그려짐 → {it.code} 줄로 따로 올림({cur.width}×{cur.height} / {it.width}×{it.height})"
    cur.notes.append(say)
    diag_rows.append(say)
    return True


def _check_long_side(it, diag_rows, hold=False):
    """새로 올리는 둘째 줄: 읽은 긴 변이 그 칸의 창 레이어 선보다 3% 넘게 길면(층 레벨까지 잰 치수일 수 있음),
    선 길이와 같은 치수 글이 있을 때만 그 값으로 바꾼다. 없으면 값은 두고 확인사항에 알린다."""
    sheet, region = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sheet is None or not region or not (it.width and it.height):
        return
    attr = "height" if it.height >= it.width else "width"
    read, short = getattr(it, attr), min(it.width, it.height)
    lines = defaultdict(list)       # (가로/세로, 그 선의 좌표) → 구간들: 중간 선대에서 끊어 그린 창 선을 이어서 잰다
    for s in sheet.segments:
        x0, y0, x1, y1 = s[:4]
        if s[:4] in WIN_SEGS and region[0] <= (x0 + x1) / 2 <= region[2] and region[1] <= (y0 + y1) / 2 <= region[3] \
                and min(abs(x1 - x0), abs(y1 - y0)) < 1:
            if abs(x1 - x0) >= abs(y1 - y0):
                lines["h", round(y0)].append(sorted((x0, x1)))
            else:
                lines["v", round(x0)].append(sorted((y0, y1)))
    long_ = 0.0
    for spans in lines.values():
        a = b = None
        for lo, hi in sorted(spans):
            if a is None or lo > b + 200:
                a, b = lo, hi
            else:
                b = max(b, hi)
            long_ = max(long_, b - a)
    if long_ <= 2 * short or read <= long_ * 1.03:      # 선이 긴 변이라 볼 만큼 길지 않거나, 읽은 값과 맞음
        return
    said = set()
    for t in sheet.texts:
        w = t.text.replace(",", "").strip()
        if region[0] <= t.cx <= region[2] and region[1] <= t.cy <= region[3] and re.fullmatch(r"\d{3,6}", w):
            said.add(int(w))
    fit = [v for v in said if abs(v - long_) <= 5]
    if len(fit) == 1:
        old = (it.width, it.height)
        setattr(it, attr, fit[0])
        say = f"{it.code}: {'높이' if attr == 'height' else '폭'} {read:g} 은 창 선보다 긺 → 창 선 길이와 같은 치수 {fit[0]} 를 씀, 확인"
        if hold and _old_shape(it, old):      # 앞 크기로 읽은 조각·빈자리: 버리고 바깥 네모로 조용히 계산하지 않는다
            it.stepped = it.vbands = None
            it.shape_hold = f"{old[0]:g}×{old[1]:g} 로 읽은 조각·빈자리 모양이 바로잡은 크기 {it.width:g}×{it.height:g} 와 맞지 않음 — 면적·유리 면적 빈칸, 도면에서 확인"
            say += f"; {it.shape_hold}"
            it.a_top_long = say
    else:
        say = f"{it.code}: {'높이' if attr == 'height' else '폭'} {read:g} 인데 그려진 창 선은 {long_:,.0f} → 면적·코킹이 크게 나왔을 수 있음, 도면에서 확인"
        it.a_top_long = say
    it.notes.append(say)
    diag_rows.append(say)


def _old_shape(it, old):
    """it 에 고치기 전 크기(old)를 바탕으로 읽은 조각 모양이 있는가(pieces.piece_spec 이 보는 것들)."""
    b, v, s = (getattr(it, k, None) for k in ("b68_pieces", "vbands", "stepped"))
    return bool(b and (b["w"], b["h"]) == old or v and (v.get("w"), v.get("total")) == old or s and s.get("stepped") and not s.get("cut"))


def recount(plan_counts, codes):
    """장별 수(frame_counts)는 codes 부호만 평면도 글에서 다시 센다(묶음선 그림으로 센 다른 부호의 수는 그대로)."""
    for f, fl, tg in plan_counts.plan_frames:
        if fl not in plan_counts.frame_counts:
            plan_counts.frame_counts[fl] = (f.index, Counter(t[0] for t in tg))
            continue
        idx, cnt = plan_counts.frame_counts[fl]
        cnt = Counter(cnt)
        for c in codes:
            cnt.pop(c, None)
        cnt.update(t[0] for t in tg if t[0] in codes)
        plan_counts.frame_counts[fl] = (idx, cnt)


# ---------------- 그려진 창 폭 ----------------
def _pt_seg(px, py, s):
    x0, y0, x1, y1 = s[:4]
    dx, dy = x1 - x0, y1 - y0
    l = dx * dx + dy * dy
    t = 0.0 if not l else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / l))
    return math.hypot(px - x0 - t * dx, py - y0 - t * dy)


def _clusters(segs, gap):
    par = list(range(len(segs)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    boxes = [(min(s[0], s[2]) - gap, min(s[1], s[3]) - gap, max(s[0], s[2]) + gap, max(s[1], s[3]) + gap) for s in segs]
    order = sorted(range(len(segs)), key=lambda i: boxes[i][0])
    active = []
    for i in order:
        a, b = segs[i], boxes[i]
        active = [j for j in active if boxes[j][2] >= b[0]]
        for j in active:
            q = boxes[j]
            if b[1] > q[3] or q[1] > b[3]:
                continue
            o = segs[j]
            d = min(_pt_seg(a[0], a[1], o), _pt_seg(a[2], a[3], o), _pt_seg(o[0], o[1], a), _pt_seg(o[2], o[3], a))
            if d <= gap:
                ri, rj = find(i), find(j)
                if ri != rj:
                    par[ri] = rj
        active.append(i)
    out = defaultdict(list)
    for i in range(len(segs)):
        out[find(i)].append(segs[i])
    return list(out.values())


def drawn_lengths(frame, x, y, reach=3000.0, slack=600.0):
    """(x, y) 둘레 창 레이어 선 묶음들의 긴 변 길이. 가장 가까운 묶음에서 slack 안의 것만."""
    near = [s[:4] for s in frame.segments
            if s[:4] in WIN_SEGS and abs((s[0] + s[2]) / 2 - x) < 20000 and abs((s[1] + s[3]) / 2 - y) < 20000]
    got = []
    for g in _clusters(near, 60.0):
        d = min(_pt_seg(x, y, s) for s in g)
        if d > reach:
            continue
        s0 = max(g, key=lambda s: math.hypot(s[2] - s[0], s[3] - s[1]))
        a = math.atan2(s0[3] - s0[1], s0[2] - s0[0])
        ux, uy = math.cos(a), math.sin(a)
        p = [px * ux + py * uy for s in g for px, py in ((s[0], s[1]), (s[2], s[3]))]
        got.append((d, max(p) - min(p)))
    if not got:
        return []
    lim = min(d for d, _ in got) + slack
    return [L for d, L in sorted(got) if d <= lim]          # 가까운 것부터


def width_hit(lengths, w, widths):
    """그려진 창 폭이 w 인지. 가장 가까운 묶음(후보 폭의 절반보다 짧은 조각은 뺌)이 어느 후보 폭에 10% 안으로 비슷하지만 맞지는 않는데
    더 먼 묶음이 다른 후보 폭과 맞으면(이웃 창) 쓰지 않는다."""
    tol = lambda v: max(15.0, 0.015 * v)
    long_ = [L for L in lengths if L >= 0.5 * min(widths)]
    if not any(abs(L - w) <= tol(w) for L in long_):
        return False
    if any(abs(long_[0] - v) <= tol(v) for v in widths):
        return True
    near = [v for v in widths if abs(long_[0] - v) <= 0.1 * v]
    return not near or w in near


# ---------------- 칸의 위치 글 ----------------
def _location_row(it):
    """일람표에서 이 칸 아래 '위 치' 줄의 글(칸의 가로 범위 안). 못 찾으면 빈 글."""
    sheet, region, tag = getattr(it, "region_sheet", None), getattr(it, "region", None), getattr(it, "tag_box", None)
    if sheet is None or not region or not tag:
        return ""
    block = _name_block(sheet, region, tag)     # 이 칸이 '명칭/위치' 양식이면 아래 다른 표의 '위 치' 줄을 읽지 않는다
    if block:
        return block
    labels = [t for t in sheet.texts if re.fullmatch(r"위\s*치", t.text.strip()) and t.cy > tag[3] and t.cx < region[0] + 1]
    if not labels:
        return ""
    lb = min(labels, key=lambda t: (t.cy, -t.cx))
    h = max(lb.y1 - lb.y0, 1.0)
    cell = [t for t in sheet.texts if t is not lb and region[0] <= t.cx <= region[2]]
    other_row = lambda t: any(u is not lb and abs(u.cx - lb.cx) < h * 6 and u.cx < region[0]     # 다른 항목 이름에 더 가까운 글
                              and (abs(u.cy - t.cy) <= h * 0.8 or abs(u.cy - t.cy) < abs(lb.cy - t.cy)) for u in sheet.texts)
    return " ".join(t.text for t in cell if abs(t.cy - lb.cy) <= h * 0.8      # 두 줄로 적은 위치: 층 글이 있고 다른 항목 줄이 아닐 때
                    or abs(t.cy - lb.cy) <= h * 2 and "층" in t.text and not other_row(t))


def _name_block(sheet, region, tag):
    """'명칭/위치' 한 칸 양식(부호 줄이 칸 맨 위, 위치 글은 그 아래 몇 줄 밑): 부호와 같은 높이의 라벨부터 칸 아래까지의 글.
    (화면 좌표: y 가 아래로 커짐. 실 이름·층 낱말만 가려 쓰므로 명칭·재료 글이 섞여도 된다.)"""
    for t in sheet.texts:
        if re.fullmatch(r"명\s*칭\s*/\s*위\s*치", t.text.strip()) and t.cx < region[0] + 1:
            h = max(t.y1 - t.y0, 1.0)
            if tag[1] - h * 3 <= t.cy <= tag[3] + h * 3:
                return " ".join(u.text for u in sheet.texts
                                if u is not t and t.cy - h <= u.cy <= t.cy + h * 11 and region[0] <= u.cx <= region[2])
    return ""


def _text_of(it):
    return " ".join(str(x) for x in (it.location or _location_row(it), getattr(it, "spec_text", ""), it.name) if x)


def floors_in(text):
    """'2~8층', '1층', '지상3~9층', '지하1층' → {'2F',…}. 층 글이 없으면 None."""
    out = set()
    t = re.sub(r"\s", "", text or "")
    t = re.sub(r"(?<![A-Z])B(\d{1,2})층?[~\-](?=[1-9]\d층)", r"지하\1~지상", t)     # 'B1~24층': 지하는 10층이 없으니 뒤는 지상층
    t = re.sub(r"(?<![A-Z])B1[,·](?=1(?:층|[~\-,·]))", "지하1층,지상", t)        # 'B1,1~5층': 지하1층 다음의 1 은 지상1층
    if re.search(r"(?<![A-Z])B\d{1,2}(?:층?[~\-]|[,·])\d{1,2}(?:[,·~\-]\d{1,2})*층", t):
        return None                       # 'B1~5층', 'B1,2층', 'B3,2,1층': 뒤의 B 없는 숫자가 지하인지 지상인지 가릴 수 없음
    t = re.sub(r"(?<![A-Z])B(?=\d{1,2}(?:층|[~\-,·]))", "지하", t)     # 'B2~B1층', 'B1,B2층'
    t = re.sub(r"(지하|지상)(\d{1,2})[,·](?=지하|지상)", r"\1\2층,", t)
    t = re.sub(r"(지하|지상)?(?<!\d)((?:\d{1,2}[,·])+)(?=\d{1,2}(?:층|[~\-]))",        # '2,3층' → '2층,3층'
               lambda m: "".join(f"{m.group(1) or ''}{n}층," for n in re.findall(r"\d+", m.group(2))) + (m.group(1) or ""), t)
    span = lambda pre, a, b: {f"{pre}{i}" if pre else f"{i}F" for i in range(min(a, b), max(a, b) + 1)}
    for m in re.finditer(r"(지하)?(\d{1,2})(층)?[~\-](지하|지상)?(\d{1,2})층|(지하)?(\d{1,2})층", t):
        if not m.group(2):
            out.add(f"B{m.group(7)}" if m.group(6) else f"{m.group(7)}F")
            continue
        under, a, floor_word, under2, b = m.group(1), int(m.group(2)), m.group(3), m.group(4), int(m.group(5))
        if under and under2 == "지상":
            out |= span("B", 1, a) | span("", 1, b)
        elif under and not under2 and floor_word and b > a:
            return None                       # '지하1층~3층': 지하인지 지상까지인지 가릴 수 없음
        else:
            out |= span("B" if under or under2 == "지하" else "", a, b)
    if out and re.search(r"옥탑|지붕", t):
        out.add("RF")
    return out or None


def _rooms(text):
    t = re.sub(r"\s", "", text or "")
    t = re.sub(r"(E/?V|EV|ELEV\.?|엘리베이터|엘레베이터)홀", "승강기홀", t, flags=re.I)
    t = re.sub(r"(맨|배수|점검|통기|드레인|핸드|스프링)홀", "", t)
    got = {w for w in ROOMS if w in t}
    if "승강기홀" in got:
        got.discard("홀")
    return got


def _floor_name(f):
    return f.split(" ")[-1].split("(")[0]


FRAME_W_RE = re.compile(r"frame\s*w\s*[:=]\s*([\d,]{3,6})", re.I)


def qty_of(it):
    return it.qty or getattr(it, "label_qty", None)


def decide_position(cands, lengths, near_text, fl):
    """한 자리의 크기. cands = [(부호, 폭, 층 집합 또는 None, 실명 집합)]. 반환 (번호 또는 None, {근거 이름: 번호})"""
    ev = {}
    widths = [c[1] for c in cands]
    hit = {i for i, w in enumerate(widths) if width_hit(lengths, w, widths)}
    tol = lambda v: max(15.0, 0.015 * v)      # 맞은 폭과 다른 폭의 차이가 허용 오차 둘을 합친 것보다 작으면 폭으로 가리지 않는다
    if len(hit) == 1 and all(abs(w - widths[k]) > tol(w) + tol(widths[k]) for k in hit for i, w in enumerate(widths) if i != k):
        ev["폭"] = hit.pop()
    said = {float(m.group(1).replace(",", "")) for s in near_text for m in FRAME_W_RE.finditer(s)}
    hit = {i for i, c in enumerate(cands) if any(abs(v - c[1]) <= max(10.0, 0.01 * c[1]) for v in said)}
    if len(hit) == 1:
        ev["폭글"] = hit.pop()
    shared = set.intersection(*[c[3] for c in cands]) if cands else set()
    near = _rooms(" ".join(near_text))
    if any(_floor_name(f) == "RF" for f in fl):
        near.add("옥상")
    by_room = {i for i, c in enumerate(cands) if (c[3] - shared) & near}
    if len(by_room) == 1:
        ev["실명"] = by_room.pop()
    floors = {_floor_name(f) for f in fl}
    alive = [i for i, c in enumerate(cands) if c[2] is None or floors & c[2]]
    if len(alive) == 1 and len(alive) < len(cands) and (cands[alive[0]][2] is None or floors <= cands[alive[0]][2]):
        ev["층"] = alive[0]
    got = set(ev.values())
    return (got.pop() if len(got) == 1 else None), ev


def amount(it, qty):
    """합계에서 빠지는 양의 글."""
    if not (it.width and it.height and qty):
        return f"일람표 개수 {qty:g}개" if qty else "개수 미상"
    return (f"{it.width}×{it.height} {qty:g}개 = 창호 면적 {it.width * it.height * qty / 1e6:,.2f}㎡, "
            f"창 둘레 {2 * (it.width + it.height) * qty / 1000:,.1f}m")


@atomic
def split(items, plan_counts, rules, log=print):
    """평면도 부호 자리를 크기별로 나눈다. plan_counts 를 바꾸고, 확인사항 맨 위에 올릴 글을 돌려준다."""
    by = {it.code: it for it in items}
    groups = defaultdict(list)
    for code in by:
        groups[base_of(code)].append(code)
    top = [it.a_top_long for it in items if getattr(it, "a_top_long", None)]
    for base, codes in sorted(groups.items()):
        if len(codes) < 2 or base not in codes:
            continue
        codes.sort(key=lambda c: (c != base, len(c), c))
        its = [by[c] for c in codes]
        cross = [it for it in its if getattr(it, "dup_sheet_variant", False)]
        total = sum((plan_counts.get(base) or {}).values())
        own = [it for it in its[1:] if plan_counts.get(it.code)]      # 평면도에 따로 찍힌 둘째 부호: 나눌 것도 뺄 것도 없다
        if own:
            cross = [it for it in cross if it not in own]
        if on(rules, "중복부호자리나누기"):
            why, filled = _split_group(base, its, plan_counts)
        else:
            why, filled = "자리 나누기 끔", 0
        if why is None:
            if filled:
                top.append(f"{base}: 크기가 다른 같은 부호를 나눔 — {filled}곳은 그 자리의 폭·실명 글이 없어 일람표 개수로 남은 크기에 넣음 → 확인")
            continue
        # 다른 장의 둘째 줄(cross)은 아래에서 어차피 수량을 비운다: 넘침 검사에 넣으면 첫 부호 줄까지 비어 평면도 자리가 통째로 빠진다
        dropped = _cap(base, [it for it in its if it not in cross and it not in own], total, plan_counts) if on(rules, "개수넘침막기") else []
        if on(rules, "한자리한줄"):
            dropped = _one_place(base, [it for it in its if it not in cross and it not in own], total, plan_counts, dropped)
        if dropped:
            top.append(f"{base}: 같은 부호가 크기 {len(its)}가지인데 평면도에는 {total}곳뿐이라 합계에서 뺀 것 — "
                       + " / ".join(f"{it.code} {amount(it, it.qty)}" for it in dropped)
                       + " (창호주위·유리주위코킹, 유리도 함께 빠짐; 어느 크기가 맞는지는 도면에서 확인)")
        if not cross:
            continue                 # 같은 장 중복은 앞 버전이 이미 (2) 줄과 확인 표시를 낸다
        for it in cross:
            if not getattr(it, "dup_unresolved", None):
                it.dup_unresolved = (f"수량 없음: 같은 부호 {base} 의 다른 크기 — 평면도 {total}곳을 크기별로 나누지 못함({why}). "
                                     f"지금은 모두 {base} 줄에 셈, 확인" + (f" (일람표 개수 {it.qty:g})" if it.qty else ""))
        top.append(f"{base}: 일람표에 크기가 다른 같은 부호가 있음("
                   + " / ".join(f"{it.code} {it.width}×{it.height}" for it in its)
                   + f"). 평면도 {total}곳을 나누지 못해({why}) 모두 {base} 에 셈 → 도면에서 어느 자리가 어느 크기인지 확인"
                   + "".join(f"; 합계에 없는 {it.code} {amount(it, it.qty)}" for it in cross if it.qty and it not in dropped))
    return top


def _cap(base, its, total, plan_counts):
    """평면 자리 수를 넘겨 일람표 개수를 더하지 않는다(O현장 SSD-16 두 칸: 평면 1곳인데 1 + 5). 반환: 수량을 비운 줄.
    혼자서도 평면 자리를 넘는 칸부터 비우고(칸을 읽은 순서와 무관), 남은 칸 합이 또 넘으면 첫 부호 줄만 남긴다."""
    rows = [it for it in its if it.qty]
    if not total or getattr(plan_counts, "plan_coverage", 1.0) < 0.6 or sum(it.qty for it in rows) <= total:
        return []
    fit = [it for it in rows if it.qty <= total]
    keep_ = fit if fit and sum(it.qty for it in fit) <= total else (fit or rows)[:1]
    out = [it for it in rows if it not in keep_]
    for it in out:
        it.dup_unresolved = (f"수량 없음: 같은 부호 {base} 가 크기 {len(its)}가지인데 평면도에는 {total}곳뿐 — "
                             f"일람표 개수 {it.qty:g} 를 더하지 않음. 부호 오기인지 확인")
    return out


def _one_place(base, its, total, plan_counts, dropped):
    """크기를 못 나눈 같은 장의 줄(its, 첫 부호가 맨 앞): 평면 자리 수는 한 줄에 꼭, 한 번만. 첫 부호 줄이 자리 수를 받아야 하면
    (일람표 개수 없음 / 개수 합이 자리 수를 넘음 / 넘침 막기 뒤 남은 합이 자리 수에 못 미침) 다른 줄의 일람표 개수는 더하지 않는다.
    반환: 수량을 비운 줄."""
    if len(its) < 2 or its[0].code != base or not total or getattr(plan_counts, "plan_coverage", 1.0) < 0.6:
        return dropped
    first = its[0]
    if first.qty is not None:
        kept = sum(it.qty or 0 for it in its if not getattr(it, "dup_unresolved", None))
        unknown = any(it.qty is None and not getattr(it, "dup_unresolved", None) for it in its[1:])
        if not (kept > total or (dropped or unknown) and kept < total):    # 개수를 모르는 줄이 있으면 남는 자리를 버리지 않는다
            return dropped
        first.dup_unresolved = None
        plan_counts.dup_codes = set(plan_counts.dup_codes) - {base}
    elif not any(it.qty and not getattr(it, "dup_unresolved", None) for it in its[1:]):
        return dropped
    out = [it for it in its[1:] if it.qty]
    for it in out:
        it.dup_unresolved = (f"수량 없음: 같은 부호 {base} 가 크기 {len(its)}가지 — 평면도 {total}곳은 {base} 줄에 한 번만 셈, "
                             f"일람표 개수 {it.qty:g} 를 더하지 않음. 어느 자리가 이 크기인지 확인")
    first.notes.append(f"같은 부호가 크기 {len(its)}가지 → 평면도 {total}곳을 이 줄에 모두 셈(크기별 배분 보류) → 확인")
    return out


def hold_variants(items, plan_counts, rules):
    """자리 나누기가 오류로 되돌려졌을 때: 둘째 크기 줄이 일람표 개수로 한 번 더 세지 않게 비운다. 반환: 확인사항 글."""
    if not on(rules, "한자리한줄"):
        return []
    by = {it.code: it for it in items}
    groups = defaultdict(list)
    for code in sorted(by, key=lambda c: (c != base_of(c), len(c), c)):
        groups[base_of(code)].append(by[code])
    top = []
    for base, its in groups.items():
        if len(its) < 2:
            continue
        total = sum((plan_counts.get(base) or {}).values())
        rest = [it for it in its if not (it.code != base and plan_counts.get(it.code))]
        cross = [it for it in rest if getattr(it, "dup_sheet_variant", False)]
        out = _one_place(base, [it for it in rest if it not in cross], total, plan_counts, [])
        for it in cross:
            if not getattr(it, "dup_unresolved", None):
                it.dup_unresolved = f"수량 없음: 같은 부호 {base} 의 다른 크기 — 자리 나누기 오류로 {base} 줄에 셈, 확인"
        if out or cross:
            top.append(f"{base}: 크기가 다른 같은 부호의 자리를 나누지 못함(오류) → {', '.join(it.code for it in cross + out)} 수량 비움, 도면에서 확인")
    return top


def _split_group(base, its, plan_counts):
    """반환 (못 나눈 까닭 또는 None, 일람표 개수로 채운 자리 수)."""
    if not all(it.width and it.height for it in its):
        return "크기를 못 읽은 줄이 있음", 0
    if any(plan_counts.get(it.code) for it in its[1:]):
        return "둘째 부호에도 평면도 글이 있음", 0
    cands = [(it.code, it.width, floors_in(_text_of(it)), _rooms(_text_of(it))) for it in its]
    frames_ = [(f, fl, [t for t in tg if t[0] == base]) for f, fl, tg in plan_counts.plan_frames]
    frames_ = [x for x in frames_ if x[2]]
    per = Counter()
    for f, fl, tg in frames_:
        for x in fl:
            per[x] += len(tg)
    if not frames_ or per != Counter(plan_counts.get(base) or {}):
        return "층별 개수가 평면도 부호 수와 달라(층별 적용 보정 등) 자리로 나눌 수 없음", 0
    placed, agree, evidence, open_ = [], False, [], []
    for f, fl, tg in frames_:
        for t in tg:
            x, y = t[3].cx, t[3].cy
            near = [u.text for u in f.texts if abs(u.cx - x) < 4000 and abs(u.cy - y) < 4000]
            k, ev = decide_position(cands, drawn_lengths(f, x, y), near, fl)
            if k is None:
                if ev:
                    return f"{'/'.join(fl)} 평면의 한 자리에서 근거가 서로 다름", 0
                open_.append((f, fl, t))
                continue
            placed.append((f, fl, t, k))
            evidence.append(ev)
            agree = agree or len(ev) >= 2
    # 도면 글·선으로 정한 자리(개수로 채운 것과 '층' 근거만인 것은 층 범위 확인에 쓰지 않는다: 자기가 자기를 확인하게 된다)
    direct = [p for p, ev in zip(placed, evidence) if set(ev) - {"층"}]
    def tally():                          # 일람표 개수와 견주는 수는 기준층 도면의 층 수를 곱한 것
        c = Counter()
        for _, fl, _, k in placed:
            c[k] += len(fl)
        return c
    counts = tally()
    qs = [qty_of(it) for it in its]
    total = sum(per.values())
    qty_fits = all(qs) and sum(qs) == total
    if open_:
        room = [i for i in range(len(its)) if qty_fits and qs[i] > counts.get(i, 0)]
        if not (qty_fits and len(room) == 1 and qs[room[0]] - counts.get(room[0], 0) == sum(len(fl) for _, fl, _ in open_) and placed
                and all(counts.get(i, 0) <= qs[i] for i in range(len(its)))
                and all(cands[room[0]][2] is None or {_floor_name(x) for x in fl} <= cands[room[0]][2] for _, fl, _ in open_)):
            return f"{'/'.join(open_[0][1])} 평면의 한 자리를 폭·실명·층·개수로 정하지 못함", 0
        for f, fl, t in open_:
            placed.append((f, fl, t, room[0]))
            evidence.append({"개수": room[0]})
        counts = tally()
    second = []
    if agree:
        second.append("한 자리에서 두 가지 근거가 일치")
    for i, c in enumerate(cands):
        floors = {_floor_name(x) for _, fl, _, k in direct if k == i for x in fl}
        if c[2] and len(floors) >= 2 and floors == c[2]:
            second.append(f"{c[0]} 칸의 층 범위와 평면도 층이 같음")
    if not open_ and qty_fits and all(counts.get(i, 0) == qs[i] for i in range(len(its))):
        second.append("일람표 개수와 같음")
    if not open_ and all(getattr(it, "floor_fig", False) for it in its):      # v70: 일람표가 그림마다 층을 적어 둠(칸안여러그림)
        second.append("일람표 그림마다 적힌 층")
    if not second:
        return ("일람표 개수로 채운 자리가 있는데 따로 확인할 근거가 없음" if open_ else "그려진 폭 말고 맞는 근거가 하나 더 없음"), 0
    _apply(base, its, placed, counts, evidence, second, plan_counts)
    return None, len(open_)


def _apply(base, its, placed, counts, evidence, second, plan_counts):
    counts = Counter(k for _, _, _, k in placed)          # 여기서는 자리 수
    codes = [it.code for it in its]
    new = [Counter() for _ in its]
    for _, fl, _, k in placed:
        for x in fl:
            new[k][x] += 1
    old_pos = plan_counts.positions.get(base, [])
    mult = plan_counts.code_mult
    plan_counts.pop(base, None)
    mult.pop(base, None)
    pos = defaultdict(list)
    for f, fl, t, k in placed:
        bx0, by0, bx1, by1 = f.bounds
        pos[k].append((f.index, (t[3].cx - bx0) / (bx1 - bx0), (t[3].cy - by0) / (by1 - by0)))
        mult.setdefault(codes[k], set()).add(len(fl))
    for k, code in enumerate(codes):
        if new[k]:
            plan_counts[code].update(new[k])
            plan_counts.positions[code] = pos[k]
        else:
            plan_counts.positions.pop(code, None)
        moved_mark(plan_counts, code, "같은 부호의 두 크기를 평면도 자리로 나눈 수량(두 번째 집계는 나누기 전 부호 기준)")
    moved = {id(t): codes[k] for _, _, t, k in placed}
    for f, fl, tg in plan_counts.plan_frames:
        tg[:] = [((moved[id(t)],) + tuple(t[1:])) if id(t) in moved else t for t in tg]
    recount(plan_counts, {base, *codes})
    plan_counts.dup_codes = set(plan_counts.dup_codes) - {base}
    kinds_ = Counter(k for ev in evidence for k in ev)
    basis = ", ".join(f"{k} {v}자리" for k, v in sorted(kinds_.items()))
    for k, it in enumerate(its):
        n = counts.get(k, 0)
        it.notes.append(f"같은 부호 {len(its)}가지 크기 → 평면도에 찍힌 {len(placed)}곳을 나눔: 이 줄 {n}곳(층을 곱하면 {sum(new[k].values())}) "
                        f"(자리 근거: {basis}; 확인 근거: {', '.join(second)})")
        if not n:
            it.dup_unresolved = f"수량 없음: 평면도 {len(placed)}곳이 모두 다른 크기의 {base} 로 정해짐, 이 크기의 자리를 확인"
