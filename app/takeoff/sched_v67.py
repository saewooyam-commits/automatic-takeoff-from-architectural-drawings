"""v67 (갈래 b2): 일람표 칸의 글 읽기 세 가지. schedule2._parse_tag_schedule 이 부른다.

1. 지운 칸(mark_struck): 칸 테두리 모서리에서 모서리까지 가는 대각선 두 줄(X)이 있으면 it.struck_out / it.struck_note.
   수량·크기는 여기서 바꾸지 않는다(표시만).
2. 철물 행(hw_rows): 행 이름('철물'·'부속철물')이 칸마다 되풀이되는 양식, 부호가 철물 행 옆 자기 상자에 있는 양식에서
   그 부호의 철물 칸 글을 it.hw_row 로 읽는다. 행 이름이 왼쪽에 한 번 있고 부호가 그 위에 있는 기존 양식은 건드리지 않는다.
3. 변형 부호 글(split_variant_tags / add_variant_items): 그림 칸 구석의 작은 부호 + 'W= n x H= m' 글.
   글로 적힌 규격이 그 부호의 크기다(산출기준 3절). 그 부호는 줄·칸 찾기에서 빼서 윗칸 그림의 주인으로 읽히지 않게 한다.

근거가 모자라면 아무것도 바꾸지 않는다(앞 버전 결과 그대로).
"""
import re
from bisect import bisect_left, bisect_right

from .schedule import ScheduleItem

# ---------------------------------------------------------------------------------------------------------
class _Idx:
    """한 장의 괘선·글을 위치 순으로 한 번만 정렬해 두고 필요한 범위만 본다(선 5만·글 5천인 장에서도 빨리 끝나게)."""

    def __init__(self, sheet, lines):
        self.tol = lines.tol
        self.hs = sorted(lines.h)
        self.hy = [r[0] for r in self.hs]
        self.vs = sorted(lines.v)
        self.vx = [r[0] for r in self.vs]
        self.tx = sorted((t for t in sheet.texts if t.angle == 0 and (t.text or "").strip()), key=lambda t: t.cy)
        self.ty = [t.cy for t in self.tx]
        self._vat = {}

    def h_near(self, ya, yb):
        return self.hs[bisect_left(self.hy, ya):bisect_right(self.hy, yb)]

    def v_near(self, xa, xb):
        return self.vs[bisect_left(self.vx, xa):bisect_right(self.vx, xb)]

    def texts(self, ya, yb):
        return self.tx[bisect_left(self.ty, ya):bisect_right(self.ty, yb)]

    def v_at(self, y):
        """y 를 지나는 세로 괘선들의 x (cells.Lines.v_at 과 같은 기준, 같은 y 는 한 번만 계산)."""
        got = self._vat.get(y)
        if got is None:
            tol = self.tol
            got = self._vat[y] = [x for x, a, b in self.vs if a - tol <= y <= b + tol]
        return got


# ---------------------------------------------------------------------------------------------------------
# 3. 변형 부호 글
VAR_RE = re.compile(r"^\s*W\s*=\s*(\d{1,2},\d{3}|\d{3,5})\s*[xX×*]\s*H\s*=\s*(\d{1,2},\d{3}|\d{3,5})\s*(?:\(([^()]{0,40})\))?\s*$")


def _tag_geo(tg):
    """부호 글(종류·번호 두 글, 또는 한 글)의 (오른쪽 끝, 위 글 높이, 아래 글 높이, 글자 높이)."""
    tt, nt = tg[3], tg[4]
    return max(tt.x1, nt.x1), min(tt.cy, nt.cy), max(tt.cy, nt.cy), max(tt.y1 - tt.y0, nt.y1 - nt.y0, 1e-9)


def _reach(tg, t):
    """글 t 가 부호 tg 바로 오른쪽, 그 부호 글 높이에 있는가(부호 자신의 글자 높이로 잰다)."""
    x_end, ya, yb, hh = _tag_geo(tg)
    return ya - hh * 0.5 <= t.cy <= yb + hh * 0.5 and -hh * 0.5 <= t.x0 - x_end <= hh * 6


def _box_gap(tg, t):
    """부호 글 상자와 글 t 상자 사이의 거리(겹치면 0)."""
    tt, nt = tg[3], tg[4]
    x0, y0, x1, y1 = min(tt.x0, nt.x0), min(tt.y0, nt.y0), max(tt.x1, nt.x1), max(tt.y1, nt.y1)
    dx = max(t.x0 - x1, x0 - t.x1, 0.0)
    dy = max(t.y0 - y1, y0 - t.y1, 0.0)
    return (dx * dx + dy * dy) ** 0.5


def split_variant_tags(sheet, tags):
    """부호(종류·번호 두 글) 바로 오른쪽, 두 글 사이 높이에 'W= n x H= m' 글이 붙은 부호를 가른다.
    반환 (남은 부호 목록, [변형 정보]). 조건이 하나라도 안 맞으면 그 부호는 그대로 둔다.
    한 글을 두 부호가 가리킬 수 있거나(한 글짜리 부호 포함), 부호와 글 사이에 세로 괘선·다른 글이 있으면 정하지 않는다."""
    cands = [t for t in sheet.texts if t.angle == 0 and "=" in (t.text or "") and len(t.text) <= 80 and VAR_RE.match(t.text)]
    if not cands:
        return tags, []
    claims = {}
    for tg in tags:
        near = [t for t in cands if _reach(tg, t)]
        for t in near:
            claims.setdefault(id(t), []).append(tg)
    walls = None
    out = []
    for tg in tags:
        if tg[3] is tg[4]:
            continue
        near = [t for t in cands if _reach(tg, t)]
        if len(near) != 1:
            continue
        t = near[0]
        if len(claims.get(id(t), ())) != 1:       # 같은 글에 닿는 다른 부호가 있으면(나란한 부호 둘) 정하지 않는다
            continue
        m = VAR_RE.match(t.text)
        w, h_ = int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))
        if not (300 <= w <= 60000 and 300 <= h_ <= 40000):
            continue
        x_end, ya, yb, hh = _tag_geo(tg)
        # 부호와 글 사이의 세로 괘선(칸 벽): 바짝 붙어 있어도 본다
        if walls is None:
            walls = sorted((min(s[0], s[2]), min(s[1], s[3]), max(s[1], s[3])) for s in sheet.segments
                           if abs(s[0] - s[2]) <= abs(s[1] - s[3]) * 0.02 and s[1] != s[3])
            wx = [r[0] for r in walls]
            floors = sorted((min(s[1], s[3]), min(s[0], s[2]), max(s[0], s[2])) for s in sheet.segments
                            if abs(s[1] - s[3]) <= abs(s[0] - s[2]) * 0.02 and s[0] != s[2])
            fy = [r[0] for r in floors]
        lo, hi = min(x_end, t.x0) - hh * 0.1, max(x_end, t.x0) + hh * 0.1
        if any(b - a >= hh * 2 and a - hh * 0.2 <= t.cy <= b + hh * 0.2 for _, a, b in walls[bisect_left(wx, lo):bisect_right(wx, hi)]):
            continue
        # 글이 부호 두 글의 높이 범위를 벗어나 있을 때, 그 사이를 가르는 가로 괘선(부호와 글에 모두 걸치는 긴 선)
        fa, fb = (yb, t.cy) if t.cy > yb else (t.cy, ya) if t.cy < ya else (0.0, 0.0)
        if fb > fa and any(b - a >= hh * 2 and a <= x_end + hh * 0.1 and b >= t.x0 - hh * 0.1
                           for _, a, b in floors[bisect_left(fy, fa):bisect_right(fy, fb)]):
            continue
        # 부호와 글 사이에 끼어 있는 다른 글(다른 부호 글자 포함): 글의 세로 범위와 겹치면 정하지 않는다
        lo, hi = x_end + hh * 0.1, t.x0 - hh * 0.1
        if hi > lo and any(u is not t and u is not tg[3] and u is not tg[4] and (u.text or "").strip() and lo <= u.cx <= hi
                           and min(u.y1, t.y1) - max(u.y0, t.y0) > 0 for u in sheet.texts):
            continue
        # 그 글에 나보다 더 가까운 다른 부호가 있으면(글 바로 위·아래의 부호 등) 누구 글인지 모른다
        mine = max(t.x0 - x_end, 0.0)
        if any(o is not tg and _box_gap(o, t) < mine for o in tags):
            continue
        out.append({"tag": tg, "text": t, "w": w, "h": h_, "where": (m.group(3) or "").strip()})
    if not out or len(out) == len(tags):
        return tags, []
    ids = {id(v["tag"]) for v in out}
    return [t for t in tags if id(t) not in ids], out


def _wall_between(lines, cx, cy, rg, h):
    """점 (cx, cy) 와 그림 칸 rg 사이에 괘선(칸 벽)이 있는가. 점이 칸 안이면 False."""
    if lines is None:
        return False
    tol = lines.tol
    for lo, hi in (((cx, rg[0]) if cx < rg[0] else (rg[2], cx) if cx > rg[2] else None), ):
        if lo is not None and any(lo + tol < x <= hi + tol and b - a >= h * 2 and a - tol <= cy <= b + tol for x, a, b in lines.v):
            return True
    for lo, hi in (((cy, rg[1]) if cy < rg[1] else (rg[3], cy) if cy > rg[3] else None), ):
        if lo is not None and any(lo + tol < y <= hi + tol and b - a >= h * 2 and a - tol <= cx <= b + tol for y, a, b in lines.h):
            return True
    return False


def _variant_owner(items, cx, cy, h, lines):
    """변형 부호 글자가 든 그림 칸의 주인. 글자가 어느 항목의 칸 안에 있으면 그 항목(같은 부호여도),
    안에 든 칸이 없으면 가까운 칸 가운데 사이에 칸 벽이 없는 것 하나. 못 정하면 None."""
    cand = [it for it in items if getattr(it, "region", None) and getattr(it, "tag_box", None) and not getattr(it, "written_var", None)]
    inside = [it for it in cand if it.region[0] <= cx <= it.region[2] and it.region[1] <= cy <= it.region[3]]
    if inside:
        return inside[0] if len(inside) == 1 else None
    near = [it for it in cand if it.region[0] - h * 4 <= cx <= it.region[2] + h and it.region[1] - h * 2 <= cy <= it.region[3] + h
            and not _wall_between(lines, cx, cy, it.region, h)]
    return near[0] if len(near) == 1 else None


def add_variant_items(items, variants, sheet, h, lines=None):
    """변형 부호를 글 규격으로 올린다. 같은 부호가 이 장에 같은 크기로 이미 있으면 메모만, 다른 크기로 있으면 둘 다 남긴다
    (같은 장의 같은 부호·다른 크기는 pipeline 이 '부호(2)' 로 갈라 둘 다 올리고 확인 표시를 한다)."""
    for v in variants:
        code, typ, num, tt, nt = v["tag"]
        t = v["text"]
        raw = t.text.strip()
        box = (min(tt.x0, nt.x0), min(tt.y0, nt.y0), max(tt.x1, nt.x1), max(tt.y1, nt.y1))
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        same = [it for it in items if it.code == code]
        owner = _variant_owner(items, cx, cy, h, lines)
        where = f"{owner.code} 그림 칸" if owner else "그림 칸"
        note = f"글로 적힌 규격: {where} 구석의 변형 부호 '{code}' 옆 글 '{raw}' → {v['w']}×{v['h']}"
        hit = [it for it in same if it.width == v["w"] and it.height == v["h"]]
        if hit:
            hit[0].notes.append(note + " (이 부호 자기 칸의 그림 크기와 같음)")
            continue
        it = ScheduleItem(code=code, type=typ, number=num, name="", location="", width=v["w"], height=v["h"],
                          qty=None, frame="", glass="", hardware="", sheet=f"{sheet.title} (도곽 {sheet.index})",
                          width_candidates=[v["w"]], height_candidates=[v["h"]])
        it.written_var = (v["w"], v["h"], raw)
        it.tag_box, it.region_sheet = box, sheet
        it.width_src = "기타"
        if owner is not None and owner.type == typ:
            # 같은 종류 부호의 그림을 같이 쓰는 변형: 사양 글·철물 칸은 그 칸 것
            it.spec_text = getattr(owner, "spec_text", "")
            it.layout, it.region = getattr(owner, "layout", None), owner.region
            if getattr(owner, "hw_row", None) is not None:
                it.hw_row, it.hw_row_status = owner.hw_row, getattr(owner, "hw_row_status", None)
            note += f" (그림·사양은 {owner.code} 칸 것, 크기만 글 규격 — 그 그림과 크기가 다르면 유리 칸 나눔·유리주위코킹은 못 내거나 그 그림 기준이니 볼 것)"
        else:
            it.spec_text = ""
            note += (f" (종류가 다른 {owner.code} 칸 구석에 적힘 → 사양·유리는 이 글만으로 알 수 없음, 확인 필요)" if owner
                     else " (어느 그림 칸인지 정하지 못함 → 사양 확인 필요)")
        if v["where"]:
            note += f" / 글의 괄호 '{v['where']}'"
        it.notes.append(note)
        if same:
            sizes = ", ".join(f"{o.width or '-'}×{o.height or '-'}" for o in same)
            it.notes.append(f"같은 부호 {code} 가 이 장에 다른 크기({sizes})로도 있음 → 한 값으로 정하지 않고 둘 다 올림, 확인 필요")
            for o in same:
                o.notes.append(f"같은 부호 {code} 의 변형 글 '{raw}'({v['w']}×{v['h']})와 크기가 다름 → 한 값으로 정하지 않고 둘 다 올림, 확인 필요")
        items.append(it)
    return items


# ---------------------------------------------------------------------------------------------------------
# 1. 지운 칸
def struck_boxes(sheet, lines, h, idx=None):
    """칸 모서리에서 모서리로 가는 대각선으로 지운 칸의 상자 목록 [(x0, y0, x1, y1, 줄 수)].
    - 두 줄: 같은 상자의 두 대각선(╲ 와 ╱), 네 모서리가 모두 긴 괘선의 교차점.
    - 한 줄: 위와 같되 짝 대각선이 없고, 상자 모서리가 도곽 경계 모서리와 겹칠 때만
      (도곽을 나눌 때 경계에 걸친 선이 빠지는 일이 있다). 줄 수 1 로 돌려주어 표시 글이 구분된다."""
    if not (h and h > 0):
        return []
    tol = max(lines.tol * 2, h * 0.3)
    diag = []
    for s in sheet.segments:
        x0, y0, x1, y1 = s[:4]
        w, hh = abs(x1 - x0), abs(y1 - y0)
        if w < h * 20 or hh < h * 20 or w <= 0 or not (0.2 <= hh / w <= 5):
            continue
        diag.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), (x1 - x0) * (y1 - y0) > 0))
    if not diag:
        return []
    idx = idx or _Idx(sheet, lines)
    minlen = h * 2          # 괘선이 행마다 끊겨 그려진 표도 있다
    near = max(tol, h * 2)      # 두 줄로 그린 칸 벽의 가운데에서 끝나는 X표도 있다

    def rule_at(rows, at):
        return any(a - near <= at <= b + near and b - a >= minlen for _, a, b in rows)

    def corners_ok(b):
        """네 모서리 모두 가로·세로 괘선 가운데 하나는 지나고, 셋 이상은 둘 다 지난다(도곽 경계에 걸친 괘선은 빠질 수 있다)."""
        both = 0
        for x in (b[0], b[2]):
            vr = idx.v_near(x - near, x + near)
            for y in (b[1], b[3]):
                v_ = rule_at(vr, y)
                h_ = rule_at(idx.h_near(y - near, y + near), x)
                if not (v_ or h_):
                    return False
                both += bool(v_ and h_)
        return both >= 3

    def in_table(b):
        """상자가 표의 한 칸인가: 어느 모서리에서든 괘선이 상자 밖으로 이어져 나간다(이웃 칸이 있다).
        네 변이 모서리에서 다 끝나는 따로 선 네모는 그림 속 창틀·유리 한 장이다."""
        out_ = h * 2
        for x, sx in ((b[0], -1), (b[2], 1)):
            for y, sy in ((b[1], -1), (b[3], 1)):
                px, py = x + sx * out_, y + sy * out_
                if any(a - tol <= px <= b_ + tol for _, a, b_ in idx.h_near(y - near, y + near)):
                    return True
                if any(a - tol <= py <= b_ + tol for _, a, b_ in idx.v_near(x - near, x + near)):
                    return True
        return False

    g = tol * 2
    grid = {}
    for i, a in enumerate(diag):
        grid.setdefault((int(a[0] // g), int(a[1] // g)), []).append(i)
    out, done = [], set()
    bd = getattr(sheet, "bounds", None)
    for i, a in enumerate(diag):
        if i in done:
            continue
        kx, ky = int(a[0] // g), int(a[1] // g)
        mate = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid.get((kx + dx, ky + dy), ()):
                    b = diag[j]
                    if j != i and j not in done and b[4] != a[4] and all(abs(a[k] - b[k]) <= tol for k in range(4)):
                        mate = j if mate is None else min(mate, j)
        if mate is not None:
            done.update((i, mate))
            if corners_ok(a) and in_table(a):
                out.append(a[:4] + (2,))
            continue
        if bd is None:
            continue
        ends = ((0, 1), (2, 3)) if a[4] else ((0, 3), (2, 1))       # 남은 대각선 자신의 두 끝점
        if any(abs(a[kx_] - bd[kx_]) <= tol and abs(a[ky_] - bd[ky_]) <= tol for kx_, ky_ in ends) and corners_ok(a):
            out.append(a[:4] + (1,))
    return out


def mark_struck(items, sheet, lines, h):
    """지운 칸 안에 부호 글자와 그림 칸이 모두 든 항목에 struck_out 을 붙인다. 반환: 표시한 부호 목록."""
    got = []
    if not (h and h > 0):
        return got
    idx = _Idx(sheet, lines)
    boxes = struck_boxes(sheet, lines, h, idx)
    if not boxes:
        return got
    dims = [(d["ty"], d["tx"]) for d in (getattr(sheet, "dims", None) or ())]
    for it in items:
        tb, rg = getattr(it, "tag_box", None), getattr(it, "region", None)
        if not tb or not rg or getattr(it, "written_var", None):
            continue
        tcx, tcy = (tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2
        for b in boxes:
            if not (b[0] <= tcx <= b[2] and b[1] <= tcy <= b[3]):
                continue
            ix = min(rg[2], b[2]) - max(rg[0], b[0])
            iy = min(rg[3], b[3]) - max(rg[1], b[1])
            area = max(rg[2] - rg[0], 1e-9) * max(rg[3] - rg[1], 1e-9)
            if ix <= 0 or iy <= 0 or ix * iy < 0.9 * area:
                continue
            # 부호 글자가 그림 칸 안에 적혀 있고 X표 상자가 그 그림 칸과 같은 크기면, 그림 자체의 X표(고정창·개구부 표시)일 수 있다 → 표시하지 않는다
            if (rg[0] <= tcx <= rg[2] and rg[1] <= tcy <= rg[3]
                    and all(abs(b[k] - rg[k]) <= h * 2 for k in range(4))):
                continue
            # 한 상자에 다른 줄의 부호가 또 들어 있으면(여러 칸에 걸친 큰 선) 지운 칸으로 보지 않는다.
            # 같은 가로줄의 이웃 칸까지 한 X 로 지운 것은 둘 다 지운 칸으로 본다
            others = [o for o in items if o is not it and getattr(o, "tag_box", None) and not getattr(o, "written_var", None)
                      and b[0] <= (o.tag_box[0] + o.tag_box[2]) / 2 <= b[2] and b[1] <= (o.tag_box[1] + o.tag_box[3]) / 2 <= b[3]
                      and abs((o.tag_box[1] + o.tag_box[3]) / 2 - tcy) > h * 3]
            if others:
                continue
            # 칸이라면 그림 치수나 사양 글이 같이 들어 있다(입면 그림 속 X표 친 유리 한 장에 부호만 적힌 것은 칸이 아니다)
            n_dim = sum(1 for ty, tx in dims if b[0] <= tx <= b[2] and b[1] <= ty <= b[3])
            n_txt = sum(1 for t in idx.texts(b[1], b[3]) if b[0] <= t.cx <= b[2]
                        and not (tb[0] - 1 <= t.cx <= tb[2] + 1 and tb[1] - 1 <= t.cy <= tb[3] + 1))
            if n_dim < 1 and n_txt < 4:
                continue
            it.struck_out = True
            it.struck_note = "일람표 칸 전체에 X표" if b[4] == 2 else "일람표 칸 전체에 X표(대각선 한 줄만 읽힘, 짝 선은 도곽 경계에 걸려 빠진 것으로 봄)"
            it.struck_box = b[:4]
            it.notes.append(f"{it.struck_note} → 지운 칸으로 보임(평면도에 부호가 있는지 확인)")
            got.append(it.code)
            break
    return got


# ---------------------------------------------------------------------------------------------------------
# 2. 철물 행
def _band(idx, x, y, h):
    """(x, y) 를 지나는 자리의 위아래 가로 괘선."""
    tol = idx.tol
    ys = [yy for yy, a, b in idx.h_near(y - h * 4, y + h * 4) if a - tol <= x <= b + tol]
    up = [yy for yy in ys if y - h * 4 < yy < y - tol]
    dn = [yy for yy in ys if y + tol < yy < y + h * 4]
    if not up or not dn:
        return None
    return max(up), min(dn)


def _covers(idx, y, xa, xb):
    tol = idx.tol
    return any(a <= xa + tol * 2 and b >= xb - tol * 2 for _, a, b in idx.h_near(y - tol * 2, y + tol * 2))


_NUM_ONLY = re.compile(r"^\s*\d{1,3}(?:,\d{3})*\s*$")
_PLACES_ONLY = re.compile(r"^\s*[*※]?\s*\d{1,3}\s*개\s*소\s*$")


def _v_cont(idx, x, ya, yb, h):
    """x 자리의 세로 괘선이 ya 에서 yb 까지 (틈 h 이하로) 이어져 있는가."""
    tol = idx.tol
    segs = sorted((a, b) for _, a, b in idx.v_near(x - tol * 2, x + tol * 2) if b > ya and a < yb)
    reach = ya
    for a, b in segs:
        if a - reach > h:
            return False
        reach = max(reach, b)
    return reach >= yb - h


def _row_gaps(idx, ys, xa, xb, h):
    """가로줄 ys(행의 위·아래 괘선) 가운데 어느 것도 지나지 않는 x 구간들(xa~xb 안, h 넘는 것)."""
    tol = idx.tol
    segs = sorted((a, b) for y in ys for _, a, b in idx.h_near(y - tol * 2, y + tol * 2) if b > xa and a < xb)
    gaps, reach = [], xa
    for a, b in segs:
        if a - reach > h:
            gaps.append((reach, a))
        reach = max(reach, b)
    if xb - reach > h:
        gaps.append((reach, xb))
    return gaps


def _in_lines(ts, h):
    """글을 줄(가운데 높이 0.5h 안)로 묶어 줄마다 왼쪽부터."""
    out, row = [], []
    for t in sorted(ts, key=lambda t: t.cy):
        if row and t.cy - row[0].cy > h * 0.5:
            out += sorted(row, key=lambda u: u.x0)
            row = []
        row.append(t)
    return out + sorted(row, key=lambda u: u.x0)


def _skip(it, n):
    it.__dict__.setdefault("hw_v67_skip", n)


def _spans(idx, y0, y1):
    """그 행 안의 글들의 (x0, x1)."""
    return [(t.x0, t.x1) for t in idx.texts(y0, y1) if y0 < t.cy < y1]


def _cell_right(xs, start, h, tol, spans=()):
    """start 오른쪽 첫 세로 괘선(두 줄로 그린 괘선은 뒤 줄)과 그다음 칸 벽. 반환 (xl, xr) 또는 None.
    spans: 그 행의 글 (x0, x1). 값 칸 왼쪽 벽 바로 뒤(4h 안)에 또 세로선이 있을 때, 그 선을 넘어 적힌 글이 있으면
    칸 안을 지나가는 선이고, 없으면 좁은 칸이 따로 있는 것이라 값 칸을 정하지 않는다."""
    xs = sorted(x for x in xs if x >= start - tol)
    if not xs:
        return None
    x0 = xl = xs[0]
    for x in xs[1:]:
        if x - x0 <= h * 2:        # 두 줄 괘선은 첫 줄에서 2h 안만(줄줄이 이어 붙이지 않는다)
            xl = x
        else:
            break
    if any(xl + tol < x <= xl + h * 4 and not any(xl - tol <= a < x - tol and b > x + tol for a, b in spans) for x in xs):
        return None                # 바로 뒤에 또 벽: 좁은 칸이 따로 있다 → 어느 칸이 값 칸인지 모른다
    xr = min([x for x in xs if x > xl + h * 4], default=None)
    return (xl, xr) if xr is not None else None


def _norm(s):
    return re.sub(r"^[\-·•*※]+", "", re.sub(r"\s+", "", s or "")).lower()


def _dedup(got, h):
    """겹쳐 적힌 글(합친 글과 쪼갠 글, 공백만 다른 글, 조금 어긋난 복사본)은 긴 쪽 하나만 남긴다.
    겹쳤는데 한쪽이 다른 쪽에 들어 있지 않으면 어느 글이 맞는지 모른다 → None(그 칸은 읽지 않는다)."""
    drop = set()
    for i, t in enumerate(got):
        for j in range(i + 1, len(got)):
            u = got[j]
            oy = min(t.y1, u.y1) - max(t.y0, u.y0)
            ox = min(t.x1, u.x1) - max(t.x0, u.x0)
            hh_ = min(t.y1 - t.y0, u.y1 - u.y0)
            if oy <= 0.3 * hh_ or ox <= 0.5 * min(t.x1 - t.x0, u.x1 - u.x0):
                continue
            if oy <= 0.6 * hh_ and _norm(t.text) != _norm(u.text):
                return None        # 반쯤 겹친 두 글: 줄 간격이 좁은 두 줄인지 어긋난 복사본인지 모른다
            a_, b_ = _norm(t.text), _norm(u.text)
            if a_ in b_:
                drop.add(i if len(a_) < len(b_) else j)
            elif b_ in a_:
                drop.add(j)
            else:
                return None
    return [t for k, t in enumerate(got) if k not in drop]


def _only_tag_text(old, it):
    toks = old.split()
    names = {s for s in (it.type, it.number, it.code, f"{it.type or ''}{it.number or ''}") if s}
    return bool(toks) and all(k in names for k in toks)


def _has_tag_text(old, it):
    """앞 판독의 철물 글이 그 부호 자신의 글자를 읽은 것인가: 글 전체가 부호 글자(종류·번호·부호)뿐이거나,
    종류 글자(두 자 이상, 'FSD' 등)가 낱말로 들어 있을 때. 번호만 겹치는 것('1 EA' 의 1)은 부호 글자로 보지 않는다."""
    toks = old.split()
    names = {s for s in (it.type, it.number, it.code, f"{it.type or ''}{it.number or ''}") if s}
    if toks and all(k in names for k in toks):
        return True
    return bool(it.type) and len(it.type) >= 2 and it.type in toks


def hw_rows(items, sheet, lines, h, label_re):
    """철물 칸을 못 찾았거나(행 이름이 칸마다 되풀이), 부호 자기 상자를 철물 칸으로 읽은 항목만 다시 읽는다. 반환: 바꾼 부호 목록."""
    if not (h and h > 0):
        return []
    tol = lines.tol
    INF = float("inf")
    is_label = lambda t: bool(label_re.match(re.sub(r"\s", "", t.text or "")))
    labels = [t for t in sheet.texts if t.angle == 0 and is_label(t)]
    if not labels:
        return []
    tagged = [it for it in items if getattr(it, "tag_box", None) and getattr(it, "layout", None) in ("above", "below")
              and not getattr(it, "written_var", None)]
    todo = [it for it in tagged if getattr(it, "hw_row", None) is None or _has_tag_text(it.hw_row, it)]
    if not todo:
        return []                                     # 기존 양식으로 읽힌 칸: 그대로
    idx = _Idx(sheet, lines)
    mid = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    regs = [o for o in items if getattr(o, "region", None) and not getattr(o, "written_var", None)]
    alltag = [o for o in items if getattr(o, "tag_box", None) and not getattr(o, "written_var", None)]
    tag_y = sorted(o.tag_box[1] for o in items if getattr(o, "tag_box", None))      # 다음 부호 줄: 변형 부호·다른 배치의 부호도 센다
    changed = []
    for it in todo:
        tb = it.tag_box
        tcx, tcy = mid(tb)
        it.__dict__.pop("hw_v67_skip", None)
        k_ = bisect_right(tag_y, tb[3] + h * 2)
        y_next = tag_y[k_] if k_ < len(tag_y) else INF
        res = None
        # (나) 칸마다 행 이름: 부호 아래, 다음 부호 줄 위의 가장 가까운 행 이름. 그 이름 칸(세로 괘선 사이)에 부호가 들어 있어야 한다
        below = sorted((t for t in labels if tb[3] < t.cy < y_next and t.x0 < tb[2] + h * 20 and t.x1 > tb[0] - h * 20), key=lambda t: t.cy)
        for lb in below[:1]:
            # 부호와 행 이름 사이에 다른 부호의 그림 칸이 끼어 있으면 그 행은 아랫줄 부호의 것이다
            if any(o is not it and o.region[1] < lb.cy - tol and o.region[3] > tb[3] + tol
                   and (o.region[0] <= tcx <= o.region[2] or o.region[0] <= lb.cx <= o.region[2]) for o in regs):
                it.hw_v67_skip = 1
                continue
            bd = _band(idx, lb.cx, lb.cy, h)
            if bd is None:
                it.hw_v67_skip = 2
                continue
            y0, y1 = bd
            xs = idx.v_at((y0 + y1) / 2)
            xa = max([x for x in xs if x <= lb.x0 + tol], default=None)
            cr = _cell_right(xs, lb.x1, h, tol, _spans(idx, y0, y1))
            if xa is None or cr is None:
                it.hw_v67_skip = 3
                continue
            xb, xr = cr
            if not (xa - tol <= tcx <= xb + tol) or xb - xa > max(h * 24, (lb.x1 - lb.x0) * 4):
                it.hw_v67_skip = 4
                continue
            # 부호와 그 행이 떨어져 있으면 이름 칸의 벽(왼쪽이나 오른쪽)이 부호에서 행까지 이어져 있어야 한 칸이다
            # (아랫줄 부호의 행, 표 아래 범례 표의 행을 읽지 않게)
            if y0 > tb[3] + h and not (_v_cont(idx, xa, tb[3], y0, h) or _v_cont(idx, xb, tb[3], y0, h)):
                it.hw_v67_skip = 22
                continue
            # 같은 행의 다음 행 이름(옆 칸)이 값 칸 안에 있으면 그 이름 칸 앞까지만
            nxt = sorted((t for t in labels if t is not lb and abs(t.cy - lb.cy) <= h and t.x0 > xb), key=lambda t: t.x0)
            if nxt and nxt[0].x0 < xr:
                cut = max([x for x in xs if xb + h * 4 < x <= nxt[0].x0 + tol], default=None)
                if cut is None:
                    it.hw_v67_skip = 5
                    continue
                xr = cut
            # 값 칸이 행 이름 칸보다 위아래로 더 잘게 나뉘어 있으면 어느 줄이 이 부호 것인지 모른다
            # (그 줄 안의 가로선 위아래에 모두 글이 있을 때만. 글이 한쪽에만 있으면 그림 선이 지나간 것이다)
            xv = xb + min(h * 2, (xr - xb) / 2)
            cut_y = [yy for yy, a, b in idx.h_near(y0 + tol * 2, y1 - tol * 2) if a - tol <= xv <= b + tol]
            cell_t = [t.cy for t in idx.texts(y0, y1) if xb < t.cx < xr and y0 < t.cy < y1] if cut_y else []
            if any(any(c < yy for c in cell_t) and any(c > yy for c in cell_t) for yy in cut_y):
                it.hw_v67_skip = 6
                continue
            if _covers(idx, y0, xb, min(xr, xb + h * 4)) and _covers(idx, y1, xb, min(xr, xb + h * 4)):
                res = (xb, xr, y0, y1, lb, "칸마다 적힌 행 이름")
        # (가) 부호가 철물 행 옆 자기 상자에 있음: 행 이름은 부호 왼쪽, 그 행이 부호 글자 높이에 걸침
        if res is None:
            side = []
            for lb in labels:
                if lb.x1 >= tb[0]:
                    continue
                side.append((abs(lb.cy - tb[3]), lb))
            for _, lb in sorted(side, key=lambda s: s[0])[:1]:
                if not (tb[1] - h <= lb.cy <= tb[3] + h * 3):
                    _skip(it, 8)
                    continue
                cr = None
                for px in (lb.cx, tb[2] + h * 8):       # 행의 위아래 괘선: 행 이름 자리에서, 없으면 값 칸 자리에서
                    bd = _band(idx, px, lb.cy, h)
                    if bd is None:
                        _skip(it, 9)
                        continue
                    y0, y1 = bd
                    if min(tb[3], y1) - max(tb[1], y0) < -h * 0.5:
                        _skip(it, 10)
                        continue
                    if min(tb[3], y1) - max(tb[1], y0) <= tol:
                        # 부호가 그 행에 걸치지 않고 닿아만 있다: 둘 사이의 가로 괘선이 부호 자리를 지나가면 부호는 옆 행의 것이다
                        # (부호 칸이 괘선 없이 합쳐진 양식은 행 괘선이 부호 자리를 지나지 않는다)
                        ya_, yb_ = (tb[3], y0) if tcy < y0 else (y1, tb[1])
                        if any(a - tol <= tcx <= b + tol for _, a, b in idx.h_near(min(ya_, yb_) - tol * 2, max(ya_, yb_) + tol * 2)):
                            _skip(it, 24)
                            continue
                    cr = _cell_right([x for x in idx.v_at((y0 + y1) / 2) if x >= tb[2] - tol], tb[2], h, tol, _spans(idx, y0, y1))
                    if cr is not None:
                        break
                if cr is None:
                    _skip(it, 11)
                    continue
                xl, xr = cr
                # 행 이름은 세로로 합쳐져 있고 값 칸은 위아래로 나뉜 표: 값 칸 자리의 괘선으로 부호 높이의 줄을 다시 구한다
                # (부호 글자가 그 행 안에 있을 때만. 부호 상자가 여러 행에 걸쳐 있고 글자가 행 밖이면 행 이름의 행 그대로)
                bv = _band(idx, xl + min(h * 2, (xr - xl) / 2), tcy, h) if y0 + tol * 2 < tcy < y1 - tol * 2 else (y0, y1)
                if bv is None:
                    _skip(it, 12)
                    continue
                if bv[0] > y0 + tol * 2 or bv[1] < y1 - tol * 2:
                    if not (bv[0] - tol <= tcy <= bv[1] + tol and bv[0] >= y0 - tol * 2 and bv[1] <= y1 + tol * 2):
                        _skip(it, 13)
                        continue
                    y0, y1 = bv
                    # 좁힌 줄의 가운데 높이에서 칸 벽을 다시 본다(그 줄에만 있는 벽)
                    cr = _cell_right([x for x in idx.v_at((y0 + y1) / 2) if x >= tb[2] - tol], tb[2], h, tol, _spans(idx, y0, y1))
                    if cr is None:
                        _skip(it, 26)
                        continue
                    xl, xr = cr
                # 행 이름에서 값 칸까지 그 행의 위·아래 괘선이 이어져 있어야 같은 표다. 끊긴 자리는 괘선 없는 부호 칸(부호 글자가 든 자리)만
                x_lb = max(t.x1 for t in labels if abs(t.cy - lb.cy) <= h and t.x1 < tb[0])       # 그 행에서 부호 왼쪽 가장 가까운 행 이름
                gaps = _row_gaps(idx, (y0, y1), x_lb, xl, h)
                if any(not any(ga - h <= mid(o.tag_box)[0] <= gb + h and y0 - h * 30 <= mid(o.tag_box)[1] <= y1 + h * 30 for o in alltag)
                       for ga, gb in gaps):
                    _skip(it, 25)
                    continue
                if xl - tb[2] <= h * 6 and _covers(idx, y0, xl, min(xr, xl + h * 4)) and _covers(idx, y1, xl, min(xr, xl + h * 4)):
                    res = (xl, xr, y0, y1, lb, "부호가 철물 행 옆 자기 상자에 있음")
        if res is None:
            _skip(it, 14)
            continue
        xl, xr, y0, y1, lb, why = res
        in_band = [t for t in idx.texts(y0, y1) if t is not lb and y0 < t.cy < y1]
        # 글이 칸 벽을 넘어가면(칸 안에 그어진 보조선을 벽으로 본 것) 그 글이 끝나는 다음 괘선까지 넓힌다.
        # 넓힌 자리에서 따로 시작하는 글이 있으면 그 벽은 진짜 칸 벽이다(옆 칸 글) → 넓히지 않고 읽지도 않는다
        xs_all = [x for x in idx.v_at((y0 + y1) / 2) if x >= xl]
        for _ in range(8):
            over = [t for t in in_band if t.x0 < xr - tol and t.x1 > xr + tol and t.x0 > xl - tol]
            if not over:
                break
            nx = min([x for x in xs_all if x >= max(t.x1 for t in over) - tol], default=None)
            if nx is None or any(xr - tol <= t.x0 < nx for t in in_band):
                xr = None
                break
            xr = nx
        if xr is None:
            it.hw_v67_skip = 15
            continue
        # 같은 행의 행 이름들 간격보다 훨씬 넓은 칸은 표 밖(표제란)까지 넘어간 것
        row_lb = sorted(t.x0 for t in labels if abs(t.cy - lb.cy) <= h)
        gaps = [q - p_ for p_, q in zip(row_lb, row_lb[1:]) if q - p_ > h * 4]
        if why.startswith("칸마다") and gaps and xr - lb.x0 > 1.25 * min(gaps):
            it.hw_v67_skip = 16
            continue
        # 그 칸 안이나 그 칸 위 가까이에 다른 부호 글자가 있으면 내 칸이 아니다(칸 벽을 못 읽어 옆 칸까지 넓어진 것)
        if any(o is not it and xl < mid(o.tag_box)[0] < xr and (y0 < mid(o.tag_box)[1] < y1 or abs(mid(o.tag_box)[1] - tcy) <= h * 8)
               for o in alltag):
            it.hw_v67_skip = 17
            continue
        # 그 칸이 같은 가로줄의 다른 부호 그림 칸 아래(위)에 놓인 열이고 내 부호는 그 열 밖이면 옆 열의 칸이다
        xm = (xl + xr) / 2
        rg = getattr(it, "region", None)
        if rg and why.startswith("부호가") and (xl >= rg[2] - tol or xr <= rg[0] + tol) and any(
                      o is not it and o.region[0] <= xm <= o.region[2] and not (o.region[0] <= tcx <= o.region[2])
                      and min(o.region[3], rg[3]) - max(o.region[1], rg[1]) > 0.5 * min(o.region[3] - o.region[1], rg[3] - rg[1])
                      for o in regs):
            it.hw_v67_skip = 18
            continue
        got = _in_lines([t for t in in_band if xl < t.cx < xr], h)
        if any(is_label(t) for t in got) or any(t.x0 < xl - tol or t.x1 > xr + tol for t in got):
            it.hw_v67_skip = 19
            continue
        # 읽힌 글이 내 그림 칸 밖, 같은 가로줄의 옆 부호 그림 칸 열에 있으면 칸 벽이 빠져 옆 열까지 넓어진 것이다
        if rg and why.startswith("부호가") and any(
                not (rg[0] - tol <= t.cx <= rg[2] + tol) and any(
                    o is not it and o.region[0] <= t.cx <= o.region[2] and not (o.region[0] <= tcx <= o.region[2])
                    and min(o.region[3], rg[3]) - max(o.region[1], rg[1]) > 0.5 * min(o.region[3] - o.region[1], rg[3] - rg[1])
                    for o in regs) for t in got):
            it.hw_v67_skip = 27
            continue
        # 치수 숫자만 있는 글, 'N개소'만 있는 글(위치·개수 글)은 철물 글이 아니다. 같은 자리에 겹쳐 적힌 글은 긴 쪽 하나만.
        # 숫자만인 글도 같은 줄 바로 옆(2h 안)에 다른 글이 붙어 있으면 그 글의 일부다('정첩' '102', '1' 'EA')
        plain = [t for t in got if not _NUM_ONLY.match(t.text) and not _PLACES_ONLY.match(t.text)]
        got = [t for t in got if not _PLACES_ONLY.match(t.text) and (not _NUM_ONLY.match(t.text) or any(
            abs(u.cy - t.cy) <= h * 0.5 and max(u.x0 - t.x1, t.x0 - u.x1) <= h * 2 for u in plain))]
        got = _dedup(got, h)
        if not got:
            it.hw_v67_skip = 20
            continue                                  # 빈 칸이거나 겹친 글을 못 가림: 앞 값 그대로
        # 글 사이가 멀리 떨어져 있으면(칸 벽을 못 읽어 옆의 층별 수량표·표제란 글까지 들어온 것) 읽지 않는다
        sp = sorted((t.x0, t.x1) for t in got)
        reach, far = None, False
        for a_, b_ in sp:
            if reach is not None and a_ - reach > h * 8:
                far = True
            reach = b_ if reach is None else max(reach, b_)
        if far:
            it.hw_v67_skip = 21
            continue
        new = " ".join(t.text.strip() for t in got)
        old = getattr(it, "hw_row", None)
        if old is not None and not _only_tag_text(old, it):
            # 앞 글에 부호 글자 말고 다른 낱말도 있다: 앞 판독의 칸이 부호 글자가 든 자리(부호 자기 상자)였거나,
            # 새 글이 앞 글의 일부(부호 글자·옆 글을 덜어 낸 것)일 때만 바꾼다. 아니면 종류 글자와 같은 낱말이 든 정상 철물 글일 수 있다
            ow = set(old.split())
            nw = new.split()
            ob = (getattr(it, "hw_cell", None) or {}).get("box")
            own = bool(ob) and ob[0] - tol <= tcx <= ob[2] + tol and ob[2] <= xl + tol
            if it.type in nw or not (own or all(w_ in ow for w_ in nw)):
                it.hw_v67_skip = 28
                continue
        it.hw_row = new
        it.hw_row_status = f"찾음 ('{lb.text.strip()}' 행, 칸 x {xl:.0f}~{xr:.0f}; {why})"
        it.hw_cell = {"box": (xl, y0, xr, y1), "label": lb, "split": False}
        it.__dict__.pop("hw_split_note", None)
        if getattr(it, "hw_split_note", None) is not None:
            it.hw_split_note = None
        it.hw_v67 = why
        it.__dict__.pop("hw_v67_skip", None)
        changed.append(it.code)
    return changed
