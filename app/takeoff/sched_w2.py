"""v70 (w2): 글로 적힌 규격, 이어 그린 그림, 가짜 부호.

각 규칙은 rules.json 스위치 하나(없으면 꺼짐 = 앞 동작).
  창호부호.한글자번호       번호 자리가 영문 한 글자인 부호(E / FSD)
  일람표칸.맞춤선나눠그림   MATCH LINE 으로 두 그림에 나눠 그린 한 창
  일람표칸.WH글규격         명칭 칸의 '(W6950XH3700)'
  일람표칸.옆표규격         그림 옆 '구분 | 규격' 표
  일람표칸.삭제X표          X 표 + VOID·VODE·삭제 글로 지운 칸
  일람표칸.한줄장칸늘리기   부호 줄이 하나뿐인 장의 잘린 칸
  일람표칸.그림밑부호거꾸로 그림 밑 부호가 위, 명칭 칸 부호가 아래인 칸
  일람표칸.부호아래그림치수 그림 칸 위쪽에 부호를 적고 그림이 그 아래인 칸의 높이
"""
import math
import re
import statistics

from .schedule import ScheduleItem, normalize_code


def _h(t):
    return max(getattr(t, "exact_size", None) or t.size or (t.y1 - t.y0), 1e-9)


def _th(sheet):
    return statistics.median([t.y1 - t.y0 for t in sheet.texts]) if sheet.texts else 1.0


def _sw(sheet, key):
    return bool((getattr(sheet, "sched_rules", None) or {}).get(key, False))


def _guard(sheet, name, fn):
    try:
        fn()
    except Exception as ex:
        sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"{name} 실패: {type(ex).__name__}: {ex}"]


# ---------------------------------------------------------------- 번호 자리가 영문 한 글자
def letter_tags(sheet, labels, texts, tags, types, codes):
    """일람표의 다른 부호(3개 이상)와 같은 상대 자리에, 같은 크기의 원 안에, 그 부호들과 같은 종류 글자와 함께
    영문 한 글자가 있을 때만. 원이 없으면(표제란·범례의 글자) 받지 않는다. 평면도에서는 일람표에 있는 부호만."""
    pairs = [(t[3], t[4]) for t in tags if t[3] is not t[4]]
    if len(pairs) < 3:
        return
    circles = getattr(sheet, "circles", None) or []
    if not len(circles):
        return

    def circle_of(t, u):
        x, y, h = (t.cx + u.cx) / 2, (t.cy + u.cy) / 2, _h(t)
        for cx, cy, r in (tuple(c)[:3] for c in circles):
            if h <= r <= 3.5 * h and math.hypot(cx - x, cy - y) <= .5 * h:
                return r / h
        return None
    rs = [r for r in (circle_of(t, u) for t, u in pairs) if r]
    if len(rs) < 3:
        return
    r0 = statistics.median(rs)
    dx = statistics.median([(u.cx - t.cx) / _h(t) for t, u in pairs])
    dy = statistics.median([(u.cy - t.cy) / _h(t) for t, u in pairs])
    kinds = {tg[1] for tg in tags} if types is None else set(types)
    used = {id(x) for tg in tags for x in tg[3:5]}
    letters = [u for u in texts if re.fullmatch(r"[A-Z]", u.text.strip()) and id(u) not in used]
    for t in labels:
        if id(t) in used or t.text not in kinds or len(t.text) < 2:
            continue
        h = _h(t)
        for u in letters:
            if id(u) in used or abs((u.cx - t.cx) / h - dx) > .6 or abs((u.cy - t.cy) / h - dy) > .6 or not .6 <= _h(u) / h <= 1.67:
                continue
            r = circle_of(t, u)
            if not r or abs(r - r0) > .2 * r0:
                continue
            code = normalize_code(t.text, u.text.strip())
            if types is not None and (codes is None or code not in codes):
                continue
            used.update((id(t), id(u)))
            tags.append((code, t.text, u.text.strip(), t, u))
            break


# ---------------------------------------------------------------- 한 줄뿐인 장의 칸 아래끝
def extend_bottom(sheet, left, right, bottom, h, ymax):
    """칸 아래끝(도곽 높이의 60%)이 세로 치수 사슬의 가운데를 자르면, 이어진 치수의 끝까지 늘린다."""
    vs = [d for d in (getattr(sheet, "dims", None) or []) if d["o"] == "v" and left <= d["tx"] <= right]
    inside = [d for d in vs if d["ty"] <= bottom]
    if not inside:
        return bottom
    end = max(max(d["span"]) for d in inside)
    tol = h * 0.3
    while True:                 # 사슬이 끝난 자리와 같은 치수 열에서만 잇는다(글을 비켜 적은 몫 4h)
        cols = [d["tx"] for d in vs if abs(max(d["span"]) - end) <= tol]
        nxt = [max(d["span"]) for d in vs if d["ty"] > bottom - h and abs(min(d["span"]) - end) <= tol and max(d["span"]) > end + tol
               and any(abs(d["tx"] - x) <= 4 * h for x in cols)]
        if not nxt:
            break
        end = max(nxt)
    return bottom if end <= bottom else min(ymax, end + h * 2)


# ---------------------------------------------------------------- 그림 밑 부호가 위, 명칭 칸 부호가 아래
def reverse_fig(sheet, tags, fig_of, fig_ids, lines, h, fig_box):
    """_figure_tags 는 위의 부호를 머리, 아래를 그림 부호로 본다. 아래 부호가 다른 부호들과 같은 명칭 줄에 있고
    위 부호 바로 위에 폭·높이 치수가 맞는 틀이 있으면 거꾸로 본다. 반환: 거꾸로 본 그림 부호 id 집합"""
    rev = set()
    if not fig_of:
        return rev
    byid = {id(t): t for t in tags}
    peers = lambda t: len({o[0] for o in tags if o[0] != t[0] and abs(o[3].cy - t[3].cy) <= h * 1.5})
    for hid, lst in list(fig_of.items()):
        if len(lst) != 1:
            continue
        up, (low, rule_y) = byid.get(hid), lst[0]
        if up is None or peers(low) < 2 or peers(up) >= peers(low):
            continue
        dims = getattr(sheet, "dims", None) or []
        now = fig_box(lines, dims, low, rule_y, h)          # 앞 방식이 그림을 정하면 손대지 않는다
        if now["box"] and now["W"] and now["H"]:
            continue
        ylim = min(up[3].y0, up[4].y0) - h * 40
        got = fig_box(lines, dims, up, ylim, h, deep=True)
        if not (got["box"] and got["W"] and got["H"]):
            continue
        del fig_of[hid]
        fig_of[id(low)] = [(up, ylim)]
        fig_ids.discard(id(low))
        fig_ids.add(hid)
        rev.add(id(up))
    return rev


# ---------------------------------------------------------------- 다 읽은 뒤
WH_TEXT = re.compile(r"(?<![A-Za-z])W\s*[=:]?\s*(\d{1,2},?\d{3}|\d{3})\s*[xX×*]\s*H\s*[=:]?\s*(\d{1,2},?\d{3}|\d{3})(?!\d)", re.I)
WH_SKIP = re.compile(r"문짝|유리|개구|THK|@|점검|손잡이|유효|통과|방충|스크린|SCREEN|배연|그릴|GRILL|루버|LOUVER|갤러리|부속|철물|하드웨어|롤러|블라인드|커튼박스|기둥|벽체", re.I)      # 창 크기가 아니라 부속품·딸린 것의 규격임을 알리는 말
DROP_NOTE = "치수 자동인식 실패"


def _set_size(it, w, h, note):
    it.width, it.height = w, h
    it.notes[:] = [n for n in it.notes if n != DROP_NOTE]
    it.notes.append(note)


def wh_text(sheet, items):
    boxed = [(it, ((it.tag_box[0] + it.tag_box[2]) / 2, (it.tag_box[1] + it.tag_box[3]) / 2), it.tag_box[3] - it.tag_box[1])
             for it in items if getattr(it, "tag_box", None)]
    if not boxed:
        return
    got = {}
    for t in sheet.texts:
        m = WH_TEXT.findall(t.text)
        if len(m) != 1 or WH_SKIP.search(t.text):
            continue
        x, y = (t.x0 + t.x1) / 2, (t.y0 + t.y1) / 2
        it, (cx, cy), th = min(boxed, key=lambda q: math.hypot(q[1][0] - x, q[1][1] - y))
        h = _h(t)               # 여러 줄·세운 글은 상자 높이가 커진다
        rg = getattr(it, "region", None)
        if abs(y - cy) > 6 * h or abs(x - cx) > 40 * h or (rg and not rg[0] - h <= x <= rg[2] + h):
            continue
        w, hg = (int(v.replace(",", "")) for v in m[0])
        if 300 <= w <= 60000 and 300 <= hg <= 40000:
            got.setdefault(id(it), (it, set(), t.text.strip()))[1].add((w, hg))
    for it, sizes, txt in got.values():
        if len(sizes) != 1:
            continue
        w, hg = sizes.pop()
        old = (it.width, it.height)
        if old == (w, hg):
            continue
        note = f"글로 적힌 규격 {w}×{hg} 사용 (그림 치수 {old[0] or '-'}×{old[1] or '-'}; '{txt[:30]}')"
        if all(old) and (abs(old[0] - w) > .05 * w or abs(old[1] - hg) > .05 * hg):
            note += " → 글과 그림이 5% 넘게 다름, 확인 필요"
        _set_size(it, w, hg, note)


SIZE_CELL = re.compile(r"^(\d{1,2},?\d{3}|\d{3})\s*[xX×*]\s*(\d{1,2},?\d{3}|\d{3})$")
ROW_CODE = re.compile(r"^(?:(\d{1,3}[A-Za-z]?)\s*-\s*([A-Z]{1,4}(?:D|W|SH|G|S|ST))|([A-Z]{1,4}(?:D|W|SH|G|S|ST))\s*-\s*(\d{1,3}[A-Za-z]?))$")


def side_table(sheet, items):
    """머리에 '구분(부호) | 규격' 이 있는 작은 표: 줄마다 부호와 'A X B'. 그 종류 글자가 장의 다른 곳(그림 칸 머리)에도 있을 때만."""
    word = lambda t: re.sub(r"\s", "", t.text)
    tx = [t for t in sheet.texts if getattr(t, "angle", 0) == 0]
    rows = {}
    for spec in (t for t in tx if word(t) in ("규격", "크기", "SIZE")):
        h = _h(spec)
        head = [t for t in tx if word(t) in ("구분", "부호", "기호", "창호번호") and abs(t.cy - spec.cy) <= h and 0 < spec.cx - t.cx <= 25 * h]
        if not head:
            continue
        key = max(head, key=lambda t: t.cx)
        gap = spec.cx - key.cx
        y = spec.cy
        from .newform import accessory_table
        if accessory_table(tx, key, key, spec, h):
            continue                               # 표 제목이 방충망 같은 딸린 것의 규격표
        for t in sorted((t for t in tx if t.cy > spec.cy + .5 * h and abs(t.cx - key.cx) <= .4 * gap), key=lambda t: t.cy):
            if t.cy - y > 4 * h:
                break
            y = t.cy
            m = ROW_CODE.match(t.text.strip())
            if not m:
                continue
            num, typ = (m[1], m[2]) if m[1] else (m[4], m[3])
            val = [SIZE_CELL.match(v.text.strip()) for v in tx if abs(v.cy - t.cy) <= .6 * h and abs(v.cx - spec.cx) <= .4 * gap]
            val = [v for v in val if v]
            if len(val) != 1:
                continue
            if not any(word(o) == typ for o in tx):
                continue
            w, hg = int(val[0][1].replace(",", "")), int(val[0][2].replace(",", ""))
            if 300 <= w <= 60000 and 300 <= hg <= 40000:
                rows.setdefault(normalize_code(typ, num), []).append((typ, num, w, hg, t))
    for code, got in rows.items():
        if len({q[2:4] for q in got}) != 1:
            continue
        typ, num, w, hg, t = got[0]
        note = f"그림 옆 '구분 | 규격' 표의 {w:,}×{hg:,} 사용"
        have = [it for it in items if it.code == code]
        if have:
            for it in have:
                if (it.width, it.height) != (w, hg):
                    far = it.width and it.height and (abs(it.width - w) > .05 * w or abs(it.height - hg) > .05 * hg)
                    _set_size(it, w, hg, note + f" (그림에서 읽은 값 {it.width or '-'}×{it.height or '-'})"
                              + (" → 표와 그림이 5% 넘게 다름, 확인 필요" if far else ""))
            continue
        it = ScheduleItem(code=code, type=typ, number=num, name="", location="", width=w, height=hg, qty=None,
                          frame="", glass="", hardware="", sheet=f"{sheet.title} (도곽 {sheet.index})",
                          width_candidates=[w], height_candidates=[hg])
        it.spec_text = ""
        it.row_box = (t.x0, t.y0, t.x1, t.y1)          # 삭제 X 표 확인용(tag_box 는 그림 칸 부호라 두지 않는다)
        it.notes.append(note)
        items.append(it)


def sub_below(sheet, items):
    """그림 칸 위쪽에 부호를 적고 그림은 그 아래인 칸: 폭만 읽혔고, 부호 아래에 그 폭의 가로선 틀과
    틀 높이에 끝이 맞는 세로 치수가 하나로 정해질 때 그 높이를 쓴다."""
    h = _th(sheet)
    for it in items:
        tb, rg, W = getattr(it, "tag_box", None), getattr(it, "region", None), it.width
        if not tb or not rg or not W or it.height or rg[3] > tb[3] + h * 2:     # 읽은 칸이 부호 위쪽인 것만
            continue
        cx, by = (tb[0] + tb[2]) / 2, tb[3]
        hs = [d for d in sheet.dims if d["o"] == "h" and abs(d["val"] - W) <= 1 and rg[0] - h <= d["tx"] <= rg[2] + h and rg[1] - h <= d["ty"] <= rg[3] + h]
        spans = {(round(min(d["span"])), round(max(d["span"]))) for d in hs}
        near = [d for d in sheet.dims if d["o"] == "h" and abs(d["val"] - W) <= 1 and abs(d["tx"] - cx) <= 40 * h and abs(d["ty"] - by) <= 20 * h]
        spans |= {(round(min(d["span"])), round(max(d["span"]))) for d in near}
        spans = {(a, b) for a, b in spans if rg[0] - h <= a and b <= rg[2] + h}       # 옆 칸 그림의 틀은 안 쓴다
        flat = [s for s in sheet.segments if abs(s[1] - s[3]) < 1e-6 and by < s[1] < by + 60 * h] if spans else []
        found = set()
        for a, b in spans:
            tol = max((b - a) * .01, h * .3)
            ys = sorted(s[1] for s in flat if abs(min(s[0], s[2]) - a) <= tol and abs(max(s[0], s[2]) - b) <= tol)
            if len(ys) < 2:
                continue
            for d in sheet.dims:
                if d["o"] == "v" and a - 30 * h <= d["tx"] <= b + 10 * h and abs(min(d["span"]) - ys[0]) <= tol and abs(max(d["span"]) - ys[-1]) <= tol:
                    found.add(int(round(d["val"])))
        if len(found) == 1 and min(found) >= 300:
            v = found.pop()
            _set_size(it, W, v, f"부호 아래에 그린 그림 틀의 세로 치수 {v:,} 를 높이로 씀, 확인")


VOID_WORD = re.compile(r"^(?:VOID|VODE|삭\s*제)$", re.I)


OTHER_WORK = re.compile(r"(인테리어|별도|타)공사|공사분$|지급자재|입주자?공사")


def x_boxes(segments, h):
    """큰 두 대각선이 같은 상자의 대각선인 것 → [(x0, y0, x1, y1)]"""
    d = []
    for x0, y0, x1, y1 in segments:
        if abs(x1 - x0) > 10 * h and abs(y1 - y0) > 5 * h:
            if x0 > x1:
                x0, y0, x1, y1 = x1, y1, x0, y0
            d.append((x0, min(y0, y1), x1, max(y0, y1), y1 > y0))
    order = sorted(range(len(d)), key=lambda i: d[i][0])
    pairs = []
    for p, i in enumerate(order):
        a = d[i]
        for j in order[p + 1:]:
            b = d[j]
            if b[0] - a[0] > 2 * h:
                break
            if a[4] != b[4] and all(abs(a[k] - b[k]) <= 2 * h for k in range(4)):
                pairs.append((min(i, j), max(i, j)))
    return [d[i][:4] for i, _ in sorted(pairs)]


def deleted(sheet, items):
    """큰 X 표 + VOID·VODE·삭제 글 → 뺌. X 표만 있으면 빼지 않고 표시(글이 없는 X 는 지운 칸이 아닐 수도 있다)."""
    words = [t for t in sheet.texts if VOID_WORD.match(t.text.strip())]
    boxes = x_boxes(sheet.segments, _th(sheet))
    if not words and not boxes:
        return
    said = [b for b in boxes if any(b[0] <= (t.x0 + t.x1) / 2 <= b[2] and b[1] <= (t.y0 + t.y1) / 2 <= b[3] for t in words)]
    inside = lambda tb, bs: any(b[0] <= (tb[0] + tb[2]) / 2 <= b[2] and b[1] <= (tb[1] + tb[3]) / 2 <= b[3] for b in bs)
    gone, keep = [], []
    for it in items:
        if words and it.type in ("VOID", "VODE"):          # 삭제 글이 부호 종류로 읽힌 것
            continue
        tb = getattr(it, "tag_box", None) or getattr(it, "row_box", None)
        if tb and inside(tb, said):
            gone.append(it.code)
            continue
        if tb and inside(tb, boxes) and not any("X표" in n or "X 표" in n for n in it.notes):
            mine = [b for b in boxes if inside(tb, [b])]
            other = next((t.text.strip() for t in sheet.texts if OTHER_WORK.search(re.sub(r"\s", "", t.text)) and any(b[0] <= t.cx <= b[2] and b[1] <= t.cy <= b[3] for b in mine)), None)
            it.notes.append(f"칸을 덮는 큰 X 표와 '{other[:20]}' 글이 있음 → 다른 공사 몫으로 보임, 확인(수량에서는 빼지 않음)" if other else
                            "칸을 덮는 큰 X 표가 있음 → 지운 칸인지 확인(삭제 글이 없어 빼지 않음)")
        keep.append(it)
    items[:] = keep
    if gone:
        sheet.void_codes = sorted(set(getattr(sheet, "void_codes", [])) | set(gone))


# ---------------------------------------------------------------- MATCH LINE 으로 두 그림에 나눠 그린 창
HALF_NOTE = "MATCH LINE 한쪽 그림"
MATCH_RE = re.compile(r"^MATCH\s*LINE$", re.I)


def mark_match(sheet, items):
    """칸 안의 MATCH LINE 표시와, 그 표시 자리에서 한쪽 끝이 시작하는 가장 큰 가로 치수 → it.match_part = (쪽, 그 치수)"""
    marks = [t for t in sheet.texts if MATCH_RE.match(t.text.strip())]
    if not marks:
        return
    for it in items:
        rg = getattr(it, "region", None)
        if not rg:
            continue
        got = set()
        for t in marks:
            h = _h(t)
            x, y = (t.x0 + t.x1) / 2, (t.y0 + t.y1) / 2
            if not (rg[0] - h <= x <= rg[2] + h and rg[1] - h <= y <= rg[3] + h):
                continue
            ds = [d for d in sheet.dims if d["o"] == "h" and y < d["ty"] <= max(y + 15 * h, rg[3] + 2 * h) and rg[0] - h <= d["tx"] <= rg[2] + h and min(abs(e - x) for e in d["span"]) <= 3 * h]
            if ds:
                d = max(ds, key=lambda d: d["val"])
                far = max(d["span"], key=lambda e: abs(e - x))
                got.add(("왼" if far < x else "오른", int(round(d["val"]))))
        if len(got) != 1:
            if got or any(rg[0] <= t.cx <= rg[2] and rg[1] <= t.cy <= rg[3] for t in marks):
                it.notes.append("MATCH LINE 이 있는 그림: 나눠 그린 창인지 정하지 못함, 확인")
            continue
        side, w = got.pop()
        if it.width and abs(it.width - w) <= .02 * w + 300:
            it.match_part = (side, w)
        else:
            it.notes.append("MATCH LINE 이 있는 그림: 나눠 그린 창인지 정하지 못함, 확인")


def join_match(a, b):
    """같은 부호의 두 그림(한쪽은 오른쪽 끝, 다른 쪽은 왼쪽 끝에 맞춤선, 높이 같음)을 a 에 합친다. 합쳤으면 True"""
    pa, pb = getattr(a, "match_part", None), getattr(b, "match_part", None)
    if not pa or not pb or a.code != b.code or pa[0] == pb[0] or getattr(a, "match_joined", False):
        return False
    if a.qty and b.qty and a.qty != b.qty:
        return False
    ha, hb = a.height, b.height
    if not ha or not hb:
        return False
    ea, eb = (any("비례로" in n for n in it.notes) for it in (a, b))
    if abs(ha - hb) > 60 and (ea == eb or abs(ha - hb) > .03 * max(ha, hb)):
        return False
    hg = (hb if ea else ha) if ea != eb else max(ha, hb)
    left, right = (pa[1], pb[1]) if pa[0] == "왼" else (pb[1], pa[1])
    halves = [(getattr(it, "region", None), getattr(it, "region_sheet", None), p[1], it.height)    # 문짝은 그림마다 따로 읽는다(halves70)
              for it, p in sorted(((a, pa), (b, pb)), key=lambda q: q[1][0] != "왼")]
    written = next((it.width for it in (a, b) if it.width and any("글로 적힌 규격" in n or "규격' 표의" in n for n in it.notes)), None)
    a.width, a.height, a.qty = left + right, hg, a.qty or b.qty
    stale = lambda n: "비례로" in n or "창틀 네 모서리" in n or n.startswith(("크기 확인", HALF_NOTE))
    a.notes[:] = [n for n in a.notes if not stale(n)]
    a.notes += [n for n in b.notes if not stale(n) and n not in a.notes]
    for nm in ("name", "location", "frame", "glass", "hardware", "spec_text"):
        if not getattr(a, nm, None) and getattr(b, nm, None):
            setattr(a, nm, getattr(b, nm))
    if ha != hb and ea == eb:
        a.notes.append(f"두 그림의 높이가 {min(ha, hb):,} / {max(ha, hb):,} 로 다름 → 큰 값, 확인")
    if written and abs(written - a.width) > 10:
        a.notes.append(f"적힌 규격의 폭 {written:,} 과 다름, 확인")
    a.notes.append(f"MATCH LINE 으로 나눠 그린 두 그림을 한 창으로: {left:,} + {right:,} = {a.width:,}. 유리·문짝은 두 그림을 따로 읽어 더함(못 읽으면 빼지 않고 표시), 확인")
    for nm in ("pieces", "stepped", "vbands", "b68_pieces", "match_part"):
        if hasattr(a, nm):
            delattr(a, nm)
    a.region = a.region_sheet = None            # 한쪽 그림만 보고 문 수·유리를 세지 않게
    a.halves = halves if all(h[0] and h[1] is not None for h in halves) else None
    a.width_candidates, a.height_candidates, a.match_joined = [a.width], [a.height], True
    return True


def match_lines(sheet, items):
    by = {}
    for it in items:
        if getattr(it, "match_part", None):
            by.setdefault(it.code, []).append(it)
    for pair in by.values():
        if len(pair) == 2 and join_match(*pair):
            items[:] = [it for it in items if it is not pair[1]]
    for it in items:
        if getattr(it, "match_part", None) and not getattr(it, "match_joined", False):
            it.notes.append(f"{HALF_NOTE}: 이 장에서 짝 그림과 합치지 못함, 폭 확인")


# 맞춤선 표시는 다른 규칙이 폭을 바꾸기 전에 그림 치수로 읽는다
STEPS = (("맞춤선나눠그림", "MATCH LINE 읽기", mark_match),
         ("옆표규격", "옆 규격 표 읽기", side_table), ("WH글규격", "W·H 글 규격 읽기", wh_text),
         ("부호아래그림치수", "부호 아래 그림 치수 읽기", sub_below), ("삭제X표", "삭제 X 표 확인", deleted),
         ("맞춤선나눠그림", "MATCH LINE 잇기", match_lines))


def post(sheet, items):
    for key, name, fn in STEPS:
        if _sw(sheet, key):
            _guard(sheet, name, lambda: fn(sheet, items))
