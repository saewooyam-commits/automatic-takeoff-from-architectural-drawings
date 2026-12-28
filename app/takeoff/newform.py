"""v70: 처음 보는 양식에서 부호와 일람표 장을 찾는다.

1) offset_tags — 종류 글자('SSD')와 번호('1')가 늘 같은 간격으로 떨어져 적혀 있으면(한 장에서 되풀이되는 상대 위치) 그 간격으로 짝짓는다.
   원 안에 비스듬히 적거나(번호 왼쪽 위, 종류 오른쪽 아래) 칸을 나눠 멀리 적은 양식은 정해진 거리 안에서만 찾는 기본 방법으로는 하나도 못 찾는다.
   기본 방법이 하나도 못 찾았거나, 되풀이되는 간격이 기본 방법의 짝을 모두 담고 더 많이 짝지을 때만 쓴다.
2) content_schedules — 제목이 '창호도'인데 표의 행 이름(형태·유리…)이 없는 장을 내용(부호가 한 번씩만, 부호마다 치수, 사양 글)으로 일람표로 본다.
3) tag_size — 부호 원 안에 번호·크기·종류를 세 줄로 적은 양식('1' / '16.55X2.8' / 'AW')의 크기 글. 글로 적힌 규격이므로 치수를 못 읽었거나 어긋나면 쓴다.
4) wh_table — 머리 줄에 W·H(또는 폭·높이) 열이 있고 아래 줄마다 부호와 숫자를 적은 표. 표에 적힌 규격이므로 그림 치수보다 먼저 쓴다.
5) label_direction — 표 왼쪽 행 이름의 순서로 그림이 부호 줄의 위인지 아래인지 정한다('형태'가 맨 처음이면 그림이 위).
스위치: rules.json '창호부호'.'되풀이간격', '일람표칸'.'내용일람표'. 끄면 앞 버전과 같다.
"""
import math
import re

from .schedule import normalize_code
from . import codeform70 as _cf70

KIND_RE = re.compile(r"^(?!NO$|TYPE$|SCALE$|DWG$|THK$)[A-Z]{0,4}(?:D|W|SH|G|S|ST)$")


def _h(t):
    return max(getattr(t, "exact_size", None) or t.size or (t.y1 - t.y0), 1e-9)


def offset_vector(labels, nums, reach=6.0, tol=0.5):
    """[(종류 글자, 번호 글자)] 와 간격. 종류 글자의 60% 이상(적어도 3개)이 같은 간격에 자기만의 번호를 가질 때만."""
    vec = {}
    for i, t in enumerate(labels):
        h = _h(t)
        for u in nums:
            if u is t or not 0.6 <= _h(u) / h <= 1.67:
                continue
            dx, dy = (u.cx - t.cx) / h, (u.cy - t.cy) / h
            if math.hypot(dx, dy) <= reach:
                vec.setdefault(i, []).append((dx, dy, u))
    if len(vec) < 3:
        return None
    found = []
    for v in sorted({(round(dx * 4) / 4, round(dy * 4) / 4) for l in vec.values() for dx, dy, _ in l}):
        pairs = []
        for i, l in vec.items():
            hit = [q for q in l if abs(q[0] - v[0]) <= tol * 1.6 and abs(q[1] - v[1]) <= tol]
            if hit:
                pairs.append((i, min(hit, key=lambda q: math.hypot(q[0] - v[0], q[1] - v[1]))[2]))
        if len({id(u) for _, u in pairs}) == len(pairs):              # 번호 하나를 둘이 나눠 갖지 않는다
            found.append((len(pairs), -math.hypot(*v), v, pairs))
    if not found:
        return None
    found.sort(key=lambda q: q[:2], reverse=True)
    n, d, v, pairs = found[0]
    if n < 3 or n < 0.6 * len(labels):
        return None
    for m, e, w, q in found[1:]:
        # 뚜렷이 다른 간격이 거의 같은 수로 되풀이되면(어느 쪽이 제 번호인지 모름) 정하지 않는다. 훨씬 가까운 쪽이면 그쪽
        other = max(abs(w[0] - v[0]) / 1.6, abs(w[1] - v[1])) > 2 * tol or not {id(u) for _, u in pairs} & {id(u) for _, u in q}      # 간격이 가까워도 번호가 하나도 안 겹치면(좌우 대칭) 다른 간격
        if m >= 0.8 * n and other and -e < 1.5 * -d:
            return None
    return v, pairs


def offset_tags(labels, nums, codes=None, tags=()):
    ls = [t for t in labels if KIND_RE.match(t.text)]
    got = offset_vector(ls, nums)
    if not got:
        return None, []
    out = []
    for i, u in got[1]:
        for num in re.split(r"\s*[,/]\s*", u.text):
            code = (_cf70.code if _cf70.LOWER_TYPE.match(ls[i].text) else normalize_code)(ls[i].text, num)
            if codes is None or code in codes:
                out.append((code, ls[i].text, num, ls[i], u))
    if not out:
        return None, []
    if tags:
        # 일람표에 있는 부호로 남는 짝(out)끼리 견준다. 기본 방법의 짝을 모두 담고 두 짝 이상·1.3배 이상 늘 때만. 기본 짝을 바꾸게 되면 네 배 이상일 때만(어쩌다 하나 맞은 짝)
        mine = {id(q[3]): id(q[4]) for q in out}
        base = {id(t[3]): id(t[4]) for t in tags}
        lost = sum(mine.get(a) != b for a, b in base.items())
        if len(mine) < len(base) + 2 or len(mine) < 1.3 * len(base) or (lost and len(mine) < 4 * len(base)):
            return None, []
    return got[0], out


SIZE_M = re.compile(r"^\(?\s*(\d{1,2}\.\d{1,3}|\d{1,2})\s*[xX×*]\s*(\d{1,2}\.\d{1,3}|\d{1,2})\s*\)?$")      # 16.55X2.8 (미터)
SIZE_MM = re.compile(r"^\(?\s*(\d{1,2},?\d{3}|\d{3})\s*[xX×*]\s*(\d{1,2},?\d{3}|\d{3})\s*\)?$")          # 1,000x2,100


def tag_size(sheet, t, u):
    """번호 글자와 종류 글자 사이(같은 부호 원 안)에 적힌 크기 글 → (폭, 높이, 한 자리의 크기, 글). 없으면 None"""
    h = _h(t)
    lo, hi = sorted((t.cy, u.cy))
    if t is u or hi - lo < 2.2 * h:
        return None
    hit = [q for q in sheet.texts if q is not t and q is not u and lo < q.cy < hi and abs(q.cx - (t.cx + u.cx) / 2) <= 1.2 * h and abs(q.cy - (lo + hi) / 2) <= h]
    if len(hit) != 1:
        return None
    s = hit[0].text.strip()
    m = SIZE_M.match(s)
    if m and "." in s:
        return round(float(m[1]) * 1000), round(float(m[2]) * 1000), [1000 / 10 ** max(1, len(x.partition(".")[2])) for x in m.groups()], s
    m = SIZE_MM.match(s)
    if m:
        return int(m[1].replace(",", "")), int(m[2].replace(",", "")), [1, 1], s
    return None


def apply_tag_sizes(sheet, items, find_tags, chain_sums, shown):
    """부호 안에 크기를 적은 장: 읽은 폭·높이가 그 글과 (글의 자릿수 안에서) 같으면 그대로, 다르거나 비면 글의 크기로.
    글이 반올림된 것이면(12.85 = 12,843) 그 그림의 치수(하나 또는 이어진 합) 가운데 맞는 값을 쓴다."""
    size = {}
    for code, _, _, t, u in find_tags(sheet):
        got = tag_size(sheet, t, u)
        if got:
            size.setdefault(code, []).append(got)
    if len(size) < 3 and len(size) < 0.6 * max(len(items), 1):
        return                                      # 한두 부호에만 있으면 양식이 아니다
    for it in items:
        ss = size.get(it.code)
        if not ss or len({q[:2] for q in ss}) != 1:
            continue
        w, h, unit, txt = ss[0]
        def near(v, a, one):
            return v is not None and abs(v - a) <= 0.55 * one + 5
        if near(it.width, w, unit[0]) and near(it.height, h, unit[1]):
            continue
        old = (it.width, it.height)
        vals = {"h": [], "v": []}
        rg = getattr(it, "region", None)
        if rg:
            box = [d for d in sheet.dims if rg[0] <= d["tx"] <= rg[2] and rg[1] <= d["ty"] <= rg[3]]
            for o in "hv":
                ds = [d for d in box if d["o"] == o and d["val"] >= 1]
                vals[o] = [shown(d) for d in ds] + list(chain_sums(ds) or [])
        def pick(cur, a, one, vs):
            if near(cur, a, one):
                return cur
            c = sorted({round(v) for v in vs if near(v, a, one)}, key=lambda v: abs(v - a))
            return c[0] if c else a
        it.width, it.height = pick(it.width, w, unit[0], vals["h"]), pick(it.height, h, unit[1], vals["v"])
        it.notes.append(f"부호 원 안에 적힌 크기 '{txt}' 사용 → {it.width:,}×{it.height:,}"
                        + (f" (그림 치수로 읽은 값 {old[0] or '-'}×{old[1] or '-'})" if any(old) else " (그림 치수로는 못 읽음)"))


HEAD_W = re.compile(r"^(?:W|폭|가로|너비|W\(mm\)|폭\(W\)|W\(폭\)|WIDTH)$", re.I)
HEAD_H = re.compile(r"^(?:H|높이|세로|H\(mm\)|높이\(H\)|H\(높이\)|HEIGHT)$", re.I)
HEAD_ANY = re.compile(r"^(?:구분|부호|기호|번호|창호번호|창호부호|개소|수량|개수|위치|설치위치|비고|규격|형태|재질|명칭|재료|마감)$")
HEAD_Q = re.compile(r"^(?:개소|수량|개수|합계|계)$")
HEAD_CODE = re.compile(r"^(?:부호|기호|번호|창호번호|창호부호)$")
VAL = re.compile(r"^\d{1,2},?\d{3}$|^\d{3}$")


ACCESSORY = re.compile(r"방충|블라인드|버티칼|롤\s*스크린|커튼\s*박스", re.I)


WINDOWS = r"(?:창호|(?<!방충)창|방화문|강화도어|(?<![A-Z])DOORS?(?![A-Z])|(?<!강화)도어)"
AND, ACC = r"\s*(?:및|와|과|,|/|·|&|\+)\s*", r"(?:방충|블라인드|버티칼|롤\s*스크린|커튼\s*박스)"
AND_ACC = re.compile(rf"{WINDOWS}\s*(?:상세도?|일람표|규격표?|리스트|LIST|SCHEDULE)?{AND}{ACC}|{ACC}[^\s(),/·&+]{{0,3}}{AND}{WINDOWS}", re.I)
WITH_ACC = re.compile(rf"{ACC}[^\s()]{{0,3}}\s*(?:\([^()]*\))?\s*(?:을|를|도)?\s*포함")


def accessory_title(text):
    """방충망 같은 딸린 것만의 제목인가. '창호 및 방충망 일람표'(창호도 든 표)와 '방충망 포함'(비고 글)은 아니다. '방충망 (틀 포함)' 은 제목이다"""
    return bool(ACCESSORY.search(text or "")) and not AND_ACC.search(text) and not WITH_ACC.search(text)


def accessory_table(texts, key, w, hh, h):
    """부호(key)·W·H 머리 위에 방충망 같은 딸린 것의 표 제목이 있는가(8줄 높이 안): 제작 규격표·치수표라고 적은 제목이거나 W·H 바로 위의 묶음 머리"""
    gap = hh.cx - w.cx
    for t in texts:
        if accessory_title(t.text) and -8 * h <= t.cy - w.cy < -.5 * h:
            if w.cx - .5 * gap < t.cx < hh.cx + .5 * gap or key.cx - gap < t.cx < hh.cx + 4 * gap and re.search(r"규격|치수|크기|상세|제작|일람|SIZE|표\s*$", t.text, re.I):
                return True
    return False


def wh_table(sheet, tags):
    """{부호: (폭, 높이, 개소 또는 None)}. 한 줄에 W·H 머리와 다른 열 이름이 하나 이상 있고, 부호 줄의 숫자가 그 열 아래에 있을 때만"""
    out, twice = {}, set()
    tx = [t for t in sheet.texts if getattr(t, "angle", 0) == 0 and not getattr(t, "dimension", False)]
    word = lambda t: re.sub(r"\s", "", t.text)
    for w in (t for t in tx if HEAD_W.match(word(t))):
        h = _h(w)
        row = sorted((t for t in tx if abs(t.cy - w.cy) <= h), key=lambda t: t.cx)
        hs = [t for t in row if HEAD_H.match(word(t)) and t.cx > w.cx]
        near_any = [t for t in row if HEAD_ANY.match(word(t)) and abs(t.cx - w.cx) <= 60 * h]
        if not hs or not near_any:
            continue
        hh = hs[0]
        gap = hh.cx - w.cx
        if gap > 25 * h or accessory_table(tx, min(near_any, key=lambda t: t.cx), w, hh, h):
            continue
        nxt = min((t.cx for t in row if t.cx > hh.cx and (HEAD_W.match(word(t)) or HEAD_CODE.match(word(t)))), default=float("inf"))      # 옆 표의 머리
        q = next((t for t in row if HEAD_Q.match(word(t)) and hh.cx < t.cx < nxt), None)
        below = [t for t in tags if t[3].cy > w.cy and max(t[3].cx, t[4].cx) < w.cx - 0.3 * gap and w.cx - t[3].cx <= 60 * h]
        # 이 표의 줄만: 부호가 한 세로줄에 서 있고 줄 사이가 고른 것(다음 머리 줄이 나오면 끝)
        stop = min([t.cy for t in tx if t.cy > w.cy + 3 * h and HEAD_W.match(word(t)) and abs(t.cx - w.cx) <= gap], default=float("inf"))
        got_rows, wide = [], {}
        for code, _, _, a, b in sorted(below, key=lambda t: t[3].cy):
            cy, tall = (a.cy + b.cy) / 2, max(_h(a), abs(a.cy - b.cy))
            if cy >= stop:
                continue
            def val(cx, rx):
                got = [t for t in tx if abs(t.cy - cy) <= tall and abs(t.cx - cx) <= 0.45 * gap and rx.match(t.text.strip())]
                return int(got[0].text.strip().replace(",", "")) if len(got) == 1 else None
            wv, hv = val(w.cx, VAL), val(hh.cx, VAL)
            if not wv or not hv:
                continue
            wide[max(a.cx, b.cx)] = (min(a.x0, b.x0), max(a.x1, b.x1))
            got_rows.append((max(a.cx, b.cx), code, (wv, hv, val(q.cx, re.compile(r"^\d{1,3}$")) if q else None)))
        # 머리 줄의 '부호' 열 아래에 부호 세로줄이 있으면 그 줄만(가운데 그림·비고 칸의 부호 하나가 W 에 더 가까워도)
        head = max((t.cx for t in row if HEAD_CODE.match(word(t)) and t.cx < w.cx), default=None)
        if head is not None and any(head < t.cx < w.cx and (HEAD_W.match(word(t)) or HEAD_H.match(word(t))) for t in row):
            head = None                                    # 사이에 다른 W·H 머리가 있으면 옆 표의 '부호'
        if head is not None:
            runs = []                                      # 부호 세로줄: 이어진 묶음(부호 길이가 달라 가운데가 조금씩 어긋남)
            for g in sorted(got_rows, key=lambda g: g[0]):
                last = runs[-1][-1][0] if runs else 0      # 가운데가 가깝거나(2.5줄), 글이 가로로 겹치는(4줄까지) 부호는 한 세로줄
                if runs and (g[0] - last <= 2.5 * h or g[0] - last <= 4 * h and wide[g[0]][0] < wide[last][1]):
                    runs[-1].append(g)
                else:
                    runs.append([g])
            dist = lambda r: min(abs(g[0] - head) for g in r)
            near = [r for r in runs if dist(r) <= 8 * h]
            if near:                                       # 머리 아래 묶음 가운데 줄이 가장 많은 것(그림·비고의 부호 하나가 아니라)
                under = [r for r in near if dist(r) <= 2 * h and len(r) >= 2]      # 머리 바로 아래의 줄이 둘 이상이면 그것이 먼저
                got_rows = max(under or near, key=lambda r: (len(r), -dist(r)))
        # 숫자 줄에 걸린 부호가 여러 세로줄이면 W 에 가장 가까운 줄만(왼쪽 그림·옆 표의 부호가 같은 높이에 있는 것)
        edge = max((x for x, _, _ in got_rows), default=0)
        for x in sorted((x for x, _, _ in got_rows), reverse=True):
            if edge - x > 4 * h:
                break
            edge = x
        for x, code, row_ in got_rows:
            if x < edge:
                continue
            if out.get(code, row_) != row_:
                twice.add(code)
            out[code] = row_
    return {c: v for c, v in out.items() if c not in twice}


def apply_wh_table(sheet, items, find_tags):
    tab = wh_table(sheet, find_tags(sheet))
    for it in items:
        v = tab.get(it.code)
        if not v:
            continue
        old = (it.width, it.height)
        if it.qty is None and v[2] is not None:
            it.qty = v[2]
        if old == v[:2]:
            continue
        it.width, it.height = v[:2]
        it.notes[:] = [n for n in it.notes if n != "치수 자동인식 실패"]
        it.notes.append(f"표의 W·H 열에 적힌 규격 {v[0]:,}×{v[1]:,} 사용" + (f" (그림에서 읽은 값 {old[0] or '-'}×{old[1] or '-'})" if any(old) else ""))


SHAPE = re.compile(r"^(?:형태|형상|입면|입면도|형태및치수|치수및형태|형태및크기|형태/치수|형태\(치수\))$")
ROWS = re.compile(r"^(?:형식|부호|기호|창호번호|명칭|명칭및위치|위치|위치및개소|위치및수량|개소|개소및위치|수량|설치위치|문틀|창틀|문틀및창틀|문짝|문짝/유리|문짝,유리|유리|유리및문짝|유리/마감|유리및마감|마감및유리|"
                  r"프레임|후레임|재료|재질|마감|철물|부속|부속철물|기타부속철물|비고|규격|크기|창호크기)$")


def _on_cross(slants, t, h):
    """부호가 X표(같은 네모의 두 대각선) 한가운데 적혀 있는가. slants: 가로도 세로도 아닌 선만"""
    x, y = (min(t[3].x0, t[4].x0) + max(t[3].x1, t[4].x1)) / 2, (t[3].cy + t[4].cy) / 2
    up, dn = [], []
    for a, b, c, d in slants:
        w, k = abs(c - a), abs(d - b)
        if w >= 5 * h and k >= 5 * h and abs((a + c) / 2 - x) <= .15 * w and abs((b + d) / 2 - y) <= .15 * k:
            ((up if (c - a) * (d - b) > 0 else dn)).append((min(a, c), max(a, c), min(b, d), max(b, d)))
    return any(all(abs(p - q) <= .05 * max(u[1] - u[0], u[3] - u[2]) for p, q in zip(u, v)) for u in up for v in dn)


def tags_in_figure(sheet, tags):
    """{그림 속 참조 부호 태그 id: 그 칸 주인 태그}. 표 왼쪽 행 이름에 '부호' 줄과 '형태' 줄이 있고 '부호' 줄마다 부호가 있으면,
    '형태' 줄(앞뒤 행 이름 사이)의 X표 한가운데 적힌 부호는 그 자리에 다는 다른 문(자동문 등)이지 이 표의 줄이 아니다."""
    word = lambda t: re.sub(r"\s", "", t.text)
    left = min((min(t[3].x0, t[4].x0) for t in tags), default=0)
    lab = [(t.cx, t.cy, word(t), _h(t)) for t in sheet.texts if t.angle == 0 and t.x1 <= left and (SHAPE.match(word(t)) or ROWS.match(word(t)))]
    side = label_direction(sheet, tags)
    if not side or not lab:
        return {}
    h, x = sorted(q[3] for q in lab)[len(lab) // 2], max(q[0] for q in lab)
    lab = sorted((y, w) for cx, y, w, _ in lab if abs(cx - x) <= 3 * h)
    code = [y for y, w in lab if w in ("부호", "기호", "창호번호")]
    at = lambda t: (t[3].cy + t[4].cy) / 2
    row = {y: [t for t in tags if abs(at(t) - y) <= 4 * h] for y in code}
    if not code or not all(row.values()):
        return {}
    slants = [s for s in sheet.segments if abs(s[2] - s[0]) >= 5 * h and abs(s[3] - s[1]) >= 5 * h]
    walls = {}                                                # 부호 줄 높이를 지나는 세로선(같은 자리는 하나)
    for a, b, c, d in sheet.segments:
        if abs(c - a) <= .05 * h and abs(d - b) >= h and any(min(b, d) < y + 4 * h and max(b, d) > y - 4 * h for y in code):
            walls.setdefault(round(a / (.1 * h)), []).append((a, min(b, d), max(b, d)))

    def owner(t, heads):
        """부호 줄 높이에서 t 와의 사이에 세로선이 가장 적은 부호(가운데 정렬한 표: 자기 칸이면 부호 상자의 옆선뿐, 옆 칸이면 칸 선이 더 있다). 하나로 못 정하면 왼쪽에서 가장 가까운 부호"""
        def far(o):
            lo, hi = sorted((o[3].cx, t[3].cx))
            got = [max(q - p for x, p, q in w) for w in walls.values() if any(lo < x < hi and p < at(o) < q for x, p, q in w)]
            return len(got), max(got, default=0)
        n = {id(o): far(o) for o in heads}
        same = [o for o in heads if n[id(o)] == min(n.values())]
        if len(same) == 1:
            return same[0]
        return max((o for o in heads if o[3].x0 <= t[3].x0), key=lambda o: o[3].x0, default=None)
    out = {}
    for i, (y, w) in enumerate(lab):
        if not SHAPE.match(w) or i == 0 and side == "below" or i == len(lab) - 1 and side == "above":
            continue
        own = max((q for q in code if q < y), default=None) if side == "below" else min((q for q in code if q > y), default=None)
        if own is None:
            continue
        a, b = lab[i - 1][0] if i else float("-inf"), lab[i + 1][0] if i + 1 < len(lab) else float("inf")
        far = abs(own - y) + 4 * h                             # 첫·마지막 '형태' 줄의 바깥쪽: '형태' 글은 줄 가운데 있으므로 부호 줄까지의 거리만큼(표 밖의 상세도는 아니다)
        a, b = a if i else y - far, b if i + 1 < len(lab) else y + far
        for t in tags:
            if a + 2 * h < at(t) < b - 2 * h and not any(abs(at(t) - q) <= 6 * h for q in code) and _on_cross(slants, t, h):
                head = owner(t, row[own])
                if head is not None and head[0] != t[0]:
                    out[id(t)] = head
    return out


def label_direction(sheet, tags):
    """'above'(그림이 부호 줄 위) / 'below' / None(행 이름이 없거나 순서로 못 정함).
    표 왼쪽에 세로로 늘어선 행 이름 가운데 '형태' 와 부호 줄의 위아래 순서를 본다: 형태마다 그 아래(다음 형태 전)에 부호 줄이 있고
    첫 형태보다 위에는 부호 줄이 없으면 above, 형태마다 그 위에 부호 줄이 있고 마지막 형태보다 아래에는 없으면 below."""
    word = lambda t: re.sub(r"\s", "", t.text)
    lab = [(t, bool(SHAPE.match(word(t)))) for t in sheet.texts if t.angle == 0 and (SHAPE.match(word(t)) or ROWS.match(word(t)))]
    if not lab or not tags:
        return None
    h = sorted(_h(t) for t, _ in lab)[len(lab) // 2]
    cols = []
    for t, k in sorted(lab, key=lambda q: q[0].cx):
        for c in cols:
            if abs(c[0] - t.cx) <= 3 * h:
                c[1].append((t.cy, k, word(t)))
                break
        else:
            cols.append((t.cx, [(t.cy, k, word(t))]))
    say = []
    for x, c in cols:
        ss = sorted(y for y, k, _ in c if k)
        if not ss or sum(not k for _, k, _ in c) < 2:
            continue
        ys = sorted((t[3].cy + t[4].cy) / 2 for t in tags if min(t[3].cx, t[4].cx) > x)
        if not ys:
            continue
        code_rows = [y for y, k, w in c if not k and w in ("부호", "기호", "창호번호")]
        on_row = [y for y in ys if any(abs(y - q) <= 4 * h for q in code_rows)]
        ny = sorted(y for y, _, _ in c)
        zone = [(max((y for y in ny if y < q), default=float("-inf")), min((y for y in ny if y > q), default=float("inf"))) for q in ss]      # '형태' 줄이 차지하는 자리
        nx = min((x2 for x2, c2 in cols if x2 > x + 3 * h and any(k for _, k, _ in c2) and sum(not k for _, k, _ in c2) >= 2), default=float("inf"))      # 오른쪽 다른 표의 행 이름 열
        mine = sorted((t[3].cy + t[4].cy) / 2 for t in tags if x < min(t[3].cx, t[4].cx) < nx)
        other = [y for y in mine if y not in on_row and ny[0] - 4 * h <= y <= ny[-1] + 4 * h and not any(p < y < q for p, q in zone)]      # 그림 줄도 부호 줄도 아닌 글 줄의 부호가 더 많으면 '부호' 글을 믿지 않는다
        if on_row and len(other) <= len(on_row) and 2 * sum(any(abs(y - q) <= 4 * h for y in ys) for q in code_rows) > len(code_rows):
            ys = on_row                                   # '부호' 라고 적힌 행이 있으면 그 줄의 부호만(그림 속에 적힌 다른 부호는 뺀다)
        near = 1.5 * h                                    # 부호가 '형태' 글자와 같은 높이면 순서를 말할 수 없다
        if any(abs(y - q) <= near for y in ys for q in ss):
            return None
        rs = sorted((y, w) for y, k, w in c if not k)
        if any(any(0 < q - y <= 3 * h for y, _ in rs) and any(0 < y - q <= 3 * h for y, _ in rs) for q in ss):
            return None                                   # '형태' 글자가 다른 행 이름 줄 사이에 끼어 있음: 자리를 옮겨 적은 글이라 순서를 말하지 못한다
        at_tag = lambda y: any(abs(y - q) <= 4 * h for q in ys)
        head = {w for y, w in rs if any(abs(y - q) <= 2 * h for q in ys)} - {w for y, w in rs if ss[0] < y < ss[-1] and not at_tag(y)}      # 부호 줄에만 붙는 행 이름
        if any(w in head and not at_tag(y) and (y > ss[-1] or y < ss[0]) for y, w in rs):
            return None                                   # 끝에 부호를 못 읽은(또는 빈) 묶음이 더 있음: 첫·마지막 '형태' 의 짝을 모른다
        if any(w == "부호" and any(abs(y - q) <= 2 * h for q in ys) for y, w in rs):
            ys = sorted(ys + [y for y, w in rs if w == "부호"])      # '부호' 라고 적힌 행은 부호를 못 읽었어도 부호 줄이다
        up = not any(y < ss[0] for y in ys) and all(any(q < y < r for y in ys) for q, r in zip(ss, ss[1:] + [float("inf")]))
        dn = not any(y > ss[-1] for y in ys) and all(any(r < y < q for y in ys) for r, q in zip([float("-inf")] + ss, ss))
        if not up and not dn and not any(z - y > 8 * h and not any(y < q < z for q in ss) for y, z in zip(ys, ys[1:])):
            up, dn = ys[0] > ss[0] and ys[-1] > ss[-1], ys[0] < ss[0] and ys[-1] < ss[-1]      # 부호 없는 묶음(빈 칸)이 섞인 장: 맨 위와 맨 아래가 무엇인가로 본다. 두 부호 줄 사이에 '형태' 가 빠진 열은 쓰지 않는다
        say.append(("above" if up else "below" if dn else "?", len(ss)))
    sure, no = [q for q in say if q[0] != "?"], max((n for q, n in say if q == "?"), default=0)
    return sure[0][0] if len({q for q, _ in sure}) == 1 and max(n for _, n in sure) > no else None      # 못 정한 행 이름 열이 있어도 '형태' 가 더 많은 열이 분명하면 그것을 따른다


def dims_direction(sheet, rows, col_bounds, h):
    """부호마다 그 열에서 앞뒤 부호 줄까지 사이에 가로·세로 치수가 함께 있는가로 그림이 부호 위인지 아래인지.
    80% 이상의 부호가 그쪽에 치수를 갖고, 반대쪽이라면 치수가 하나도 없을 끝줄(위쪽이면 마지막 줄 아래, 아래쪽이면 첫 줄 위)이 정말 비어 있을 때만 답한다"""
    n, up, dn, first, last = 0, 0, 0, 0, 0
    ys = [r[0] for r in rows]
    for k, r in enumerate(rows):
        for tg in r[1]:
            a, b = col_bounds(tg, r)
            hit = lambda y0, y1: {d["o"] for d in sheet.dims if a <= d["tx"] <= b and y0 < d["ty"] < y1} >= {"h", "v"}
            n += 1
            a_, b_ = hit(ys[k - 1] if k else float("-inf"), r[0] - h), hit(r[0] + h, ys[k + 1] if k + 1 < len(ys) else float("inf"))
            up, dn = up + a_, dn + b_
            first, last = first + (a_ and k == 0), last + (b_ and k == len(rows) - 1)
    if n < 4 or len(rows) < 2:
        return None
    if not last and up >= .8 * n and dn < up:
        return "above"
    return "below" if not first and dn >= .8 * n and up < dn else None


SPEC = re.compile(r"프\s*레\s*임|후\s*레\s*임|유\s*리|철\s*물|닫이|미서기|미닫이|고정창|자동문|방화문|셔터|그릴|갤러리|강판")
PLANISH = re.compile(r"평면|안내도|배치도|키플랜|KEY|단면|입면|상세", re.I)


def looks_schedule(f, tags):
    """부호가 거의 한 번씩만 나오고(평면도는 같은 부호가 되풀이), 부호마다 치수와 사양 글이 딸린 장"""
    codes = [t[0] for t in tags]
    n = len(set(codes))
    if n < 3 or n < 0.8 * len(codes):
        return False
    if len(getattr(f, "dims", None) or ()) < 2 * n:
        return False
    return sum(1 for t in f.texts if SPEC.search(t.text)) >= 2 * n


def content_schedules(frames, kinds, floors_from_title, find_tags, parse):
    """제목에 '창호도'·'부호도' 가 있고 평면도·층 이름이 없는데 일람표로 안 잡힌 장 → 내용으로 일람표인 것"""
    out = []
    for kind in ("tagplan", "other"):
        for f in kinds.get(kind, ()):
            t = re.sub(r"\s", "", f.title or "")
            if not re.search(r"창호도|부호도|창호일람|창호표", t) or PLANISH.search(t) or floors_from_title(t):
                continue
            tg = find_tags(f, probe=True)
            if not looks_schedule(f, tg):
                continue
            got = parse(f)
            if len(got) >= 3 and sum(1 for i in got if i.width and i.height) >= 0.6 * len(got):
                out.append((kind, f))
    return out
