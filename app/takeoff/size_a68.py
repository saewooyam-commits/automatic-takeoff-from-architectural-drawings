"""v68 갈래 p2: 일람표 그림에서 크기 읽기의 보정 네 가지. rules '일람표칸' 의 스위치 하나씩(없거나 끄면 v67 과 같음).

  (1) '밀려적힌치수합치기'  펼친 그림의 총치수 사슬에서 글만 한 줄 아래로 밀려 적힌 조각(치수선 자리는 같음)을 빠뜨리지 않는다.
  (2) '빈칸기둥구간제외'    치수 사슬의 한 구간에 하위 치수·유리/고정 표시 글·창틀 선·열림 표시가 하나도 없으면 창틀 없는 구간으로 뺀다
                            (산출기준 3절). 폭 칸은 총폭 그대로, 조각 규격·조각 합 면적(v59 와 같은 방식). 평면도에서 기둥인지 확인.
  (3) '창틀치수높이'        높이가 층 바닥~바닥 치수로 읽혔는데 그보다 짧은 세로 치수가 창틀·유리 표시 범위와 꼭 맞으면 그 치수.
  (4) '글그림다름표시'      글로 적힌 규격이 그림(총치수 = 부분 치수 합)과 크게 다르면 표시만 한다. 값은 글 그대로(산출기준 3절).
                            평면도의 창 자리 폭까지 대조해야 그림 값을 쓸 수 있는데 그 대조는 아직 없다.
오류가 나면 그 부호만 앞 동작 그대로 둔다."""
import re

DEV_NOTE = "줄·조각별 총치수"
MISMATCH = re.compile(r"글로 적힌 규격 (\d+)×(\d+) 사용 \(그림 치수 (\d+)×(\d+);.*글과 그림이 5% 넘게 다름")
SAME_WORD = re.compile(r"동일|SIM|상동", re.I)
MIN_W = 500


def _rule(sheet, key, default=False):
    return (getattr(sheet, "sched_rules", None) or {}).get(key, default)


def _inside(x, y, reg, pad=0):
    return reg[0] - pad <= x <= reg[2] + pad and reg[1] - pad <= y <= reg[3] + pad


def apply_items(items, sheet):
    """schedule2.parse_tag_schedule 끝에서 부른다."""
    steps = (("밀려적힌치수합치기", _displaced), ("사이치수합치기", _between), ("창틀치수높이", _frame_height),
             ("글그림다름표시", _picture_total), ("글그림다름표시", _partial_text),
             ("표폭불일치표시", _table_width))
    for it in items:
        sh = getattr(it, "region_sheet", None) or sheet
        if _rule(sh, "펼친그림총폭") and getattr(it, "unfolded_blank", None) and not it.width:
            try:
                _unfolded_width(it, sh)
            except Exception as ex:
                it.notes.append(f"크기 보정(펼친그림총폭) 실패, 앞 값 그대로: {type(ex).__name__}")
        for key, fn in steps:
            if not _rule(sh, key):
                continue
            try:
                if getattr(it, "region", None) and it.width and it.height:
                    fn(it, sh)
            except Exception as ex:
                it.notes.append(f"크기 보정({key}) 실패, 앞 값 그대로: {type(ex).__name__}")


# ---------- (5) 펼친 그림: 총폭은 윗줄 구간 합
def _unfolded_width(it, sh):
    reg = it.region
    hs = [d for d in sh.dims if d["o"] == "h" and reg[0] <= d["tx"] <= reg[2] and reg[1] - 3000 <= d["ty"] <= reg[3]]
    if not hs:
        return
    top = min(d["ty"] for d in hs)
    head = sorted((d for d in hs if d["ty"] - top <= 200), key=lambda d: d["span"][0])
    if len(head) < 3 or any(abs(a["span"][1] - b["span"][0]) > 5 for a, b in zip(head, head[1:])):
        return
    x0, x1 = head[0]["span"][0], head[-1]["span"][1]
    total = sum(d["val"] for d in head)
    pts = [t for t in sh.texts if t.text.strip() in ("F", "G") and reg[0] <= t.cx <= reg[2]]
    marks = [t.cx for t in pts if reg[1] <= t.cy <= reg[3]]
    if any(not x0 - 200 <= x <= x1 + 200 for x in marks):
        return                                   # 윗줄 치수 밖에도 그림이 있음
    if any(x0 < t.cx < x1 and top < t.cy < reg[1] for t in pts):
        return                                   # 치수와 이 칸 사이에 다른 그림 → 위 칸의 치수
    if not (_frame_side(sh, x0, 1, reg) and _frame_side(sh, x1, -1, reg)):
        return                                   # 치수 양 끝에 창틀(겹선)이 없음 → 벽·축선까지 잰 치수일 수 있음
    if abs((x1 - x0) - total) > 10 or not marks or min(marks) - x0 > 2000 or x1 - max(marks) > 2000 or total <= it.unfolded_blank[0]:
        return
    total = int(round(total))
    it.width, it.width_candidates = total, [total]
    it.notes.append(f"총폭 {total:,} = 윗줄 구간 치수 {'+'.join(f'{int(round(d[chr(118)+chr(97)+chr(108)])):,}' for d in head)} (유리·고정 표시가 그 양 끝 가까이까지 있음). "
                    "그림이 네모가 아니라 층·띠마다 폭·높이가 다름 → 높이와 면적은 비움, 띠별 조각을 일람표 그림에서 읽을 것")


def _frame_side(sh, x, way, reg):
    """x 에서 그림 안쪽(way)으로 150 안에 창틀 세로선이 두 줄 있는가."""
    from . import glass_review as G
    a, b = sorted((x - 10 * way, x + 150 * way))
    return len({round(v) for v, lo, hi in G.vruns(sh, a, b) if hi - lo >= 500 and hi > reg[1] and lo < reg[3]}) >= 2


# ---------- (1) 밀려 적힌 치수
def _displaced(it, sh):
    if not any(DEV_NOTE in n for n in it.notes):
        return
    from . import glass_review as G
    groups, problems = G._dim_groups(sh, it.region)
    if not groups or problems:
        return
    total = int(round(sum(g["total"] for g in groups)))
    add = total - it.width
    if add <= 2:
        return
    # 늘어난 만큼이 모두 '치수선 자리는 같고 글 높이만 다른' 치수일 때만
    hs = [d for d in sh.dims if d["o"] == "h" and d.get("py") is not None and _inside(d["tx"], d["ty"], it.region)]
    if not hs:
        return
    top_ty = min(d["ty"] for d in hs)
    head = [d for d in hs if d["ty"] - top_ty <= 100]          # 맨 윗줄(총치수 줄)
    moved = [d for d in hs if 40 < d["ty"] - top_ty <= 400 and d not in head
             and any(abs(e["py"] - d["py"]) <= 1 and (abs(e["span"][1] - d["span"][0]) <= 2 or abs(e["span"][0] - d["span"][1]) <= 2)
                     for e in head)
             and not any(e["span"][0] < d["span"][1] - 5 and e["span"][1] > d["span"][0] + 5 and abs(e["py"] - d["py"]) <= 1 for e in head)]
    if not moved or abs(sum(d["val"] for d in moved) - add) > 2:
        return
    old = it.width
    it.width = total
    it.width_candidates = [total]
    it.notes.append(f"치수 {'·'.join(f'{int(round(d['val'])):,}' for d in moved)} 은 같은 치수선에서 글만 아래로 밀려 적힘 → 총폭에 더함: {old:,} → {total:,}")


# ---------- (6) 총치수 줄의 틈을 아랫줄 치수가 정확히 메움
def _between(it, sh):
    if not any("이어진 가로 치수 합" in n for n in it.notes):
        return
    reg = it.region
    hs = [d for d in sh.dims if d["o"] == "h" and _inside(d["tx"], d["ty"], reg)]
    if not hs:
        return
    top = min(d["ty"] for d in hs)
    head = sorted((d for d in hs if d["ty"] - top <= 100), key=lambda d: d["span"][0])
    if len(head) < 2 or abs(sum(d["val"] for d in head) - it.width) > 2:
        return
    fill = []
    for a, b in zip(head, head[1:]):
        g0, g1 = a["span"][1], b["span"][0]
        if g1 - g0 <= 2:
            continue
        m = [d for d in hs if abs(d["span"][0] - g0) <= 2 and abs(d["span"][1] - g1) <= 2 and abs(d["val"] - (g1 - g0)) <= 2
             and d["ty"] - top <= 600]
        if g1 - g0 > 150 or not m or not _joined(sh, g0, g1, it.height, reg):
            return
        fill.append(m[0])
    total = int(round(it.width + sum(d["val"] for d in fill)))
    if not fill or abs(head[-1]["span"][1] - head[0]["span"][0] - total) > 3:
        return
    old = it.width
    it.width, it.width_candidates = total, [total]
    it.notes.append(f"총치수 줄 사이의 {'·'.join(f'{int(round(d['val'])):,}' for d in fill)} 은 아랫줄에만 적힌 구간 → 총폭에 더함: {old:,} → {total:,}")


def _joined(sh, g0, g1, height, reg):
    """창틀 위·아래 선(창 높이만큼 떨어진 두 가로선)이 틈을 지나는가. 아니면 따로 떨어진 두 창이다."""
    from . import glass_review as G
    ys = [y for y, a, b in G.hruns(sh, reg[1], reg[3]) if a <= g0 - 5 and b >= g1 + 5]
    return any(abs(q - p - height) <= 50 for p in ys for q in ys)


# ---------- (3) 층 높이 치수 대신 창틀 치수
def _frame_height(it, sh):
    if it.type and str(it.type).upper().endswith("D"):
        return                                   # 문은 바닥 턱까지가 높이일 수 있어 그대로
    if any("글로 적힌 규격" in n for n in it.notes):
        return
    reg, H = it.region, it.height
    hd = [d for d in sh.dims if d["o"] == "h" and _inside(d["tx"], d["ty"], reg)]
    vd = [d for d in sh.dims if d["o"] == "v" and _inside(d["tx"], d["ty"], reg)]
    if not hd or not any(abs(d["val"] - H) <= 1 for d in vd):
        return
    x0, x1 = min(d["span"][0] for d in hd), max(d["span"][1] for d in hd)
    rails = [(y1, a, b) for a, y1, b, y2 in _segs(sh) if abs(y1 - y2) <= 1
             for a, b in [(min(a, b), max(a, b))] if x0 - 5 <= a and b <= x1 + 5 and 200 <= b - a <= 3000 and reg[1] <= y1 <= reg[3]]
    marks = [t for t in sh.texts if x0 < t.cx < x1 and reg[1] <= t.cy <= reg[3] and t.text.strip() in ("F", "G")]
    if len(rails) < 8 or len(marks) < 4:
        return
    lo, hi = min(r[0] for r in rails), max(r[0] for r in rails)
    fit = [d for d in vd if 1000 <= d["val"] <= H - 500
           and d["span"][0] - 2 <= lo <= d["span"][0] + 100 and d["span"][1] - 100 <= hi <= d["span"][1] + 2
           and all(d["span"][0] <= t.cy <= d["span"][1] for t in marks)]
    if not fit or len({round(d["val"]) for d in fit}) != 1:
        return
    f0, f1 = fit[0]["span"]
    whole = [d["span"] for d in vd if abs(d["val"] - H) <= 1 and d["span"][0] - 100 <= f0 and f1 <= d["span"][1] + 100]
    if not whole:
        return
    for c0, c1 in ((whole[0][0], f0), (f1, whole[0][1])):      # 잘라 내는 위·아래 구간
        if c1 - c0 > 100 and (any(x0 < t.cx < x1 and c0 + 50 < t.cy < c1 - 50 and (t.text or "").strip() for t in sh.texts)
                              or _hatched(sh, x0, x1, c0 + 50, c1 - 50)
                              or _framed(sh, x0, x1, c0, c1, above=c1 == f0)):
            return                              # 그 구간에도 무엇(판넬 글·해치·창틀 선)이 그려져 있음 → 높이를 줄이지 않는다
    new = int(round(fit[0]["val"]))
    it.frame_yspan = (f0, f1)                   # 유리 칸을 읽는 형판도 이 범위 안에서 찾는다(elevmatch.make_template)
    it.notes.append(f"높이 {H:,} 는 창틀 밖(층 바닥 사이 등)까지 잰 치수: 창틀 가로선과 유리·고정 표시가 모두 {new:,} 치수 안에 있음 → {new:,} 사용. 잘라 낸 구간에 판넬이 없는지 그림 확인")
    it.height, it.height_candidates = new, [new]


def _framed(sh, x0, x1, c0, c1, above):
    """잘라 낼 띠에 사선이 있거나, 그 띠를 채우고 전체 높이의 바깥 끝에서 멈추는 세로선(창틀)이 있는가.
    층 바닥 사이의 안내선·벽선은 바깥 끝을 지나 더 이어진다."""
    from . import glass_review as G
    for a, b, c, d in _segs(sh):
        if abs(c - a) >= 5 and abs(d - b) >= 5 and x0 < (a + c) / 2 < x1 and c0 < (b + d) / 2 < c1:
            return True
    return any(min(hi, c1) - max(lo, c0) >= 0.8 * (c1 - c0) and (lo >= c0 - 100 if above else hi <= c1 + 100)
               for _, lo, hi in G.vruns(sh, x0 - 100, x1 + 100))


def _segs(sh):
    return sh.segments or []


def _hatched(sh, x0, x1, y0, y1):
    for q in getattr(sh, "hatches", None) or []:
        b = q.get("bbox") if isinstance(q, dict) else q
        if b and b[0] < x1 - 20 and b[2] > x0 + 20 and b[1] < y1 - 20 and b[3] > y0 + 20:
            return True
    return False


def frame_marks_missed(item, origin, rects):
    """높이를 창틀 치수로 바꾼 창: 창틀 안의 유리·고정 표시 가운데 읽은 유리 칸에 안 든 것의 수(일부만 읽었는지 보는 검사)."""
    sh = item.region_sheet
    ox, oy = origin
    n = 0
    for t in sh.texts:
        x, y = t.cx - ox, t.cy - oy
        if t.text.strip() in ("F", "G") and 0 < x < item.width and 0 < y < item.height \
                and not any(a <= x <= c and b <= y <= d for a, b, c, d in rects):
            n += 1
    return n


# ---------- (4) 글과 그림이 다름
def _bare_spec(sh, reg, ww, wh):
    """글 규격이 'W x H' 만 적힌 제목 글인가. 'a-3350x2500' 처럼 종류 표시가 붙은 글은 여러 규격 목록이라 그림으로 바꾸지 않는다."""
    rx = re.compile(r"\s*([\d,]{3,7})\s*[xX×]\s*([\d,]{3,7})\s*")
    for t in sh.texts:
        m = rx.fullmatch(t.text or "")
        if m and reg[0] - 200 <= t.cx <= reg[2] and reg[1] - 500 <= t.cy <= reg[3] + 3000 \
                and (int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))) == (ww, wh):
            return True
    return False


def _picture_total(it, sh):
    m = next((m for m in (MISMATCH.search(n) for n in it.notes) if m), None)
    if not m:
        return
    ww, wh, pw, ph = map(int, m.groups())
    if (it.width, it.height) != (ww, wh) or abs(ph - wh) > 0.05 * wh or abs(pw - ww) <= 0.1 * ww:
        return
    reg = it.region
    if not _bare_spec(sh, reg, ww, wh):
        return
    if any(SAME_WORD.search(t.text or "") and _inside(t.cx, t.cy, reg) for t in sh.texts):
        return
    # 치수선은 칸 위끝보다 조금 위에 그려지기도 한다
    hd = [d for d in sh.dims if d["o"] == "h" and reg[0] <= d["tx"] <= reg[2] and reg[1] - 1500 <= d["ty"] <= reg[3]]
    for t in (d for d in hd if abs(d["val"] - pw) <= 2):
        a, b = t["span"]
        parts = sorted((d for d in hd if d is not t and a - 2 <= d["span"][0] and d["span"][1] <= b + 2 and d["val"] < t["val"] - 2),
                       key=lambda d: d["span"][0])
        if len(parts) >= 3 and abs(parts[0]["span"][0] - a) <= 2 and abs(parts[-1]["span"][1] - b) <= 2 \
                and all(abs(p["span"][1] - q["span"][0]) <= 2 for p, q in zip(parts, parts[1:])) \
                and abs(sum(p["val"] for p in parts) - pw) <= 3:
            _differs(it, (ww, wh), (pw, ph), f"그림의 총치수 {pw:,} 와 부분 치수 {len(parts)}개의 합은 같음")
            return


def _partial_text(it, sh):
    """글 규격이 그림 두 덩이 중 첫 덩이 폭과만 같은 ㄱ자 그림(한 덩이 = 하위 치수 합 = 덩이 총치수)."""
    if getattr(it, "stepped", None) or not any("글로 적힌 규격" in n for n in it.notes):
        return
    from . import glass_review as G
    groups, problems = G._dim_groups(sh, it.region)
    if not groups or problems or len(groups) != 2 or any(len(g["leaves"]) < 2 for g in groups):
        return
    a, b = sorted(groups, key=lambda g: g["l"])
    if a["band"] != b["band"] or abs(a["r"] - b["l"]) > 2 or abs(a["total"] - it.width) > 2:
        return
    if not all(abs(sum(v for *_, v in g["leaves"]) - g["total"]) <= 3 for g in groups):
        return
    vd = [d for d in sh.dims if d["o"] == "v" and _inside(d["tx"], d["ty"], it.region)]
    big = lambda side: [d["val"] for d in vd if side(d["px"] if d.get("px") is not None else d["tx"])]
    left = max(big(lambda x: x < a["l"]), default=None)
    right = max(big(lambda x: x > b["r"]), default=None)
    if not left or not right or abs(left - it.height) > 2 or right - left < 300:
        return
    wa, wb, ha, hb = int(round(a["total"])), int(round(b["total"])), int(round(left)), int(round(right))
    _differs(it, (it.width, it.height), (wa + wb, hb),
             f"글 규격은 그림의 왼쪽 부분과만 맞음: 그림은 {wa:,}×{ha:,} + {wb:,}×{hb:,}, 부분 치수 합이 각 총치수와 같음")


def _differs(it, text, pic, why):
    it.size_differs = (text, pic)
    it.notes.append(f"글 {text[0]:,}×{text[1]:,} / 그림 치수 {pic[0]:,}×{pic[1]:,} 이 다름, 확인 ({why}. 평면도의 창 자리 폭은 대조하지 않아 글 값을 둠)")


def differ_checks(items):
    """확인사항에 넣을 줄(없으면 빈 목록)."""
    lst = [f"{it.code}(글 {t[0]:,}×{t[1]:,} / 그림 치수 {p[0]:,}×{p[1]:,})"
           for it in items for t, p in [getattr(it, "size_differs", None) or (None, None)] if t]
    return ["글로 적힌 규격과 그림 치수가 다른 부호: " + ", ".join(lst) + " — 글 값을 둠, 평면도의 창 자리 폭 확인"] if lst else []


# ---------- (7) 옆 폭 표와 그림 총치수가 다름(표시만)
TABLE_NOTE = re.compile(r"옆 표 '.*' 로 폭 (\d+)")


def _table_width(it, sh):
    m = next((m for m in (TABLE_NOTE.search(n) for n in it.notes) if m), None)
    if not m or int(m.group(1)) != it.width or re.search(r"\d[A-Za-z]$", it.code):
        return                                  # 변형 부호(SSD-9A 등)는 그림을 같이 쓰며 폭만 다른 것이 보통
    reg = it.region
    hd = [d for d in sh.dims if d["o"] == "h" and reg[0] - 500 <= min(d["span"]) <= reg[2] + 500 and reg[1] - 3000 <= d["ty"] <= reg[3]]
    if any(abs(d["val"] - it.width) <= 100 for d in hd):
        return                                  # 표와 맞는 치수가 있으면 큰 치수는 옆 칸 것일 수 있음
    for t in sorted(hd, key=lambda d: -d["val"]):
        a, b = t["span"]
        parts = sorted((d for d in sh.dims if d["o"] == "h" and d is not t and abs(d["ty"] - t["ty"]) <= 1500
                        and a - 2 <= d["span"][0] and d["span"][1] <= b + 2 and d["val"] < t["val"] - 2), key=lambda d: d["span"][0])
        if len(parts) >= 2 and abs(sum(p["val"] for p in parts) - t["val"]) <= 3 and abs(t["val"] - it.width) > 100:
            it.notes.append(f"옆 표의 폭 {it.width:,} 과 일람표 그림의 총치수 {int(round(t['val'])):,}(부분 치수 {len(parts)}개의 합과 같음)가 다름 → 표의 값을 둠, 확인")
            return


# ---------- (2) 아무것도 그려지지 않은 구간
def _cell_empty(sh, a, b, top, bot, left, right):
    """구간 안에 글·사선·창틀 세로선·그 구간만의 가로 틀선·가로대가 하나도 없는가. left, right = 그 그림 줄의 양 끝."""
    from . import glass_review as G
    if any(a + 5 < t.cx < b - 5 and top + 5 < t.cy < bot - 5 and (t.text or "").strip() for t in sh.texts):
        return False
    w, h = b - a, bot - top
    if _hatched(sh, a, b, top, bot):                           # 유리·판넬 해치
        return False
    # 그림 안에서 끝나며 칸을 관통하는 가로선 = 가로대(트랜섬). 층 바닥·벽 선은 그림 밖까지 이어진다
    if any(x0 <= a + 10 and x1 >= b - 10 and x0 >= left - 70 and x1 <= right + 70 for _, x0, x1 in G.hruns(sh, top + 30, bot - 30)):
        return False
    over = [y0 for x0, y0, x1, y1 in _segs(sh) if abs(y1 - y0) < 5 and min(x0, x1) <= a + 10 and max(x0, x1) >= b - 10]
    if any(20 <= y - top <= 150 for y in over) and any(20 <= bot - y <= 150 for y in over):
        return False                                           # 안쪽 창틀 선이 위·아래 모두 이 구간을 지나감
    for x0, y0, x1, y1 in _segs(sh):
        lx, rx, ly, ry = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        if rx - lx >= 5 and ry - ly >= 5:                      # 사선
            if lx < b - 20 and rx > a + 20 and ly < bot - 20 and ry > top + 20 and lx >= a - 70 and rx <= b + 70:
                return False
        elif ry - ly < 5:                                      # 가로선: 끝이 구간 안에서 맺는 틀선
            if a - 70 <= lx and rx <= b + 70 and rx - lx >= 0.3 * w and top + 30 < ly < bot - 30:
                return False
    # 창틀 위·아래 밖으로 삐져나가는 세로선은 치수 보조선·기둥 중심선으로 본다
    return not any(min(hi, bot) - max(lo, top) > 0.3 * h and lo >= top - 100 and hi <= bot + 100
                   for _, lo, hi in G.vruns(sh, a + 5, b - 5))


def _has_marks(sh, a, b, top, bot):
    return any(a < t.cx < b and top < t.cy < bot and t.text.strip() in ("F", "G") for t in sh.texts)


def empty_columns(sh, region, width, height, min_w=MIN_W, tol=20):
    """반환: glass_review.frameless 와 같은 dict(+ kind='빈칸') / None."""
    from . import glass_review as G
    if sh is None or not region or not width or not height or sh.texts is None or sh.segments is None:
        return None
    groups, problems = G._dim_groups(sh, region)
    if not groups or problems or len(groups) < 3 or abs(sum(g["total"] for g in groups) - width) > 2:
        return None
    # 그림 줄의 창틀 위·아래: 부호 높이와 같은 세로 치수의 측정 구간(줄마다 그 치수선 아래에서 가장 가까운 것)
    hv = [[(min(d["span"]), max(d["span"])) for d in sh.dims if d["o"] == "v" and abs(d["val"] - height) <= 1
           and _inside(d["tx"], d["ty"], region, pad)] for pad in (0, 1500)]
    rows = {}
    for g in groups:
        for found in hv:                       # 줄마다: 자기 칸 안의 것이 있으면 옆 칸 것은 보지 않음
            near = [s_ for s_ in found if -200 <= s_[0] - g["y"] <= 6000
                    and not any(g["y"] < q["y"] < s_[0] for q in groups)]     # 다른 그림 줄의 치수를 건너뛰면 그 줄의 높이
            if near:
                break
        if not near:
            return None
        rows[g["band"]] = min(near, key=lambda s_: abs(s_[0] - g["y"]))
    out = {"excluded": [], "conflict": [], "unsure": [], "gapx": [], "pieces": [], "rows": rows, "dup": [], "kind": "빈칸"}
    used, marked, big_marked = set(), 0, 0
    for g in groups:
        if g["band"] not in rows:
            return None
        ft, fb = rows[g["band"]]
        if _has_marks(sh, g["l"], g["r"], ft, fb):
            marked += 1
            big_marked += g["total"] >= min_w
        if len(g["leaves"]) != 1:
            continue
        a, b, val = g["leaves"][0]
        row = [q for q in groups if q["band"] == g["band"]]
        if val < min_w or abs(val - g["total"]) > 2 \
                or not _cell_empty(sh, a, b, ft, fb, min(q["l"] for q in row), max(q["r"] for q in row)):
            continue
        out["excluded"].append((a, ft, b, fb, val, "ex", g["y"], g["band"]))
        used.add((g["band"], round(a), round(b)))
    # 다른 구간들에는 유리·고정 표시가 적혀 있는 그림이어야 '표시 없음'이 뜻을 갖는다
    if not used or marked < 2 or big_marked < sum(g["total"] >= min_w for g in groups) - len(used):
        return None
    leaves = [(a, b, v, g) for g in groups for a, b, v in g["leaves"]]
    pcs = []
    for bi in sorted({g["band"] for g in groups}):
        cur, prev = 0, None
        for a, b, val in sorted((a, b, v) for a, b, v, g in leaves if g["band"] == bi):
            if (bi, round(a), round(b)) in used:
                if cur:
                    pcs.append(cur)
                cur, prev = 0, b
                continue
            if prev is not None and a - prev > 2 and cur:
                pcs.append(cur)
                cur = 0
            cur += int(round(val))
            prev = b
        if cur:
            pcs.append(cur)
    if not pcs or abs(sum(pcs) + sum(int(round(e[4])) for e in out["excluded"]) - width) > 3:
        return None
    out["pieces"] = [(p, int(round(height))) for p in pcs]
    out["piece_spans"] = G._piece_spans(sorted({g["band"] for g in groups}), leaves, used, pcs)
    return out
