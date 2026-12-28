"""v70: 전체를 두른 선 한 줄(천장·벽 끝 선) 안에 창틀이 따로따로 그려진 그림. 창틀과 창틀 사이, 창틀 위의 빈자리를 창 크기에서 뺀다.
산출기준 3절 '창틀이 없는 구간은 넣지 않는다'. rules.json '일람표칸'.'두른선속창틀'. 조건(모두):
  - 읽은 크기가 두른 네모와 같고, 그 네모의 윗변 바로 안쪽에 나란한 선이 없거나 300 이상 끊겨 있다(창틀은 두께가 있어 두 줄로 그린다)
  - 안쪽 네모(창틀)는 치수로 재어지고 네 모서리에서 선이 끝나며, 윗변 바로 안쪽에 나란한 선이 이어지고, 유리·고정 표시가 있다
  - 창틀 밖 빈자리에는 글(치수 글은 빼고)·가로선·사선이 없고, 세로선은 네모 밖까지 뻗은 치수 보조선뿐이다
    (창틀과 창틀 사이에 X표만 있으면 산출기준 3절의 '창틀이 없는 구간'이므로 빈자리로 본다)"""
import re

MIN_GAP = 300                  # 이보다 좁은 틈은 굵은 틀일 수 있어 빼지 않는다(mm)
THICK = 120                    # 창틀 두께로 보는 가장 큰 값(mm)
MARK = re.compile(r"^\(?(?:F|FIX(?:ED)?|G\d*|고정창?|유리)\)?$", re.I)


BAND_SPEC = re.compile(r"(?:상부|상단|하부|하단)\s*[\d,]*\s*(?:mm)?\s*[^,/]{0,12}(?:유리|FIX|고정)", re.I)


def _torn(ev, box):
    """윗변 바로 안쪽(창틀 두께)에 나란한 가로선이 없거나 300 이상 끊긴 자리가 있는가. 한 창틀이면 유리 칸 사이(세로틀 두께)에서만 끊긴다"""
    x0, y0, x1, y1 = box
    s = ev["scale"]
    return any(b - a >= MIN_GAP / s for a, b in ev["H"].holes(y0 + (THICK + 8) / 2 / s, x0, x1, (THICK - 8) / 2 / s))


def find(sheet, ev):
    """두른 네모 ev['box'] 안의 창틀 목록(왼쪽부터) 또는 None"""
    if not ev or ev["grade"] != 2 or not ev.get("box"):
        return None
    x0, y0, x1, y1 = ev["box"]
    s = ev["scale"]
    m = 30 / s
    if not _torn(ev, ev["box"]):
        return None
    inside = [q for q in ev["rects"] if q["grade"] == 2 and q["box"][0] >= x0 - m and q["box"][2] <= x1 + m and q["box"][1] >= y0 - m and q["box"][3] <= y1 + m
              and not _torn(ev, q["box"])]
    figs = []
    for q in sorted(inside, key=lambda q: -q["w"] * q["h"]):
        a = q["box"]
        if all(a[2] <= b[0] + m or a[0] >= b[2] - m for b in (f["box"] for f in figs)):
            figs.append(q)
        elif not any(a[0] >= b[0] - m and a[2] <= b[2] + m and a[1] >= b[1] - m and a[3] <= b[3] + m for b in (f["box"] for f in figs)):
            return None                            # 서로 걸치는 네모: 창틀을 하나로 못 정함
    figs.sort(key=lambda q: q["box"][0])
    if not figs:
        return None
    # 한쪽 끝의 한 줄 띠는 빼고 반대쪽 끝에는 같은 띠가 남으면(150 이상) 어디까지가 창틀인지 못 정함
    one = lambda a, left: any(b - c >= 150 / s and (c <= a[0] + m if left else b >= a[2] - m) for c, b in ev["H"].holes(a[1] + (THICK + 8) / 2 / s, a[0], a[2], (THICK - 8) / 2 / s))
    p, q = figs[0]["box"], figs[-1]["box"]
    if p[0] - x0 > m and one(q, False) or x1 - q[2] > m and one(p, True):
        return None
    vals = [d.get('disp') or d['val'] for d in sheet.dims]
    dim = {f"{v:.1f}".removesuffix(".0") for v in vals} | {str(int(v + .5)) for v in vals}      # 120.5 → '120.5'·'121'(10배 숫자 '1205' 아님)
    word = [t for t in sheet.texts if x0 < t.cx < x1 and y0 < t.cy < y1]
    for q in figs:
        a = q["box"]
        if not any(a[0] < t.cx < a[2] and a[1] < t.cy < a[3] and MARK.match(t.text.strip()) for t in word):
            return None
    # 창틀 밖 빈자리: 창틀 사이(온 높이)와 창틀 위·아래
    holes, e = [], x0
    for q in figs + [None]:
        a = q["box"] if q else (x1, y0, x1, y1)
        if a[0] - e > m:
            holes.append((e, y0, a[0], y1))
        if q:
            e = a[2]
            if a[1] - y0 > m:
                holes.append((a[0], y0, a[2], a[1]))
            if y1 - a[3] > m:
                holes.append((a[0], a[3], a[2], y1))
    if any(b[2] - b[0] < MIN_GAP / s if b[1] <= y0 and b[3] >= y1 else b[3] - b[1] < MIN_GAP / s for b in holes) or not holes:
        return None
    for l, t, r, b in holes:
        slopes = set()
        if any(l < w.cx < r and t < w.cy < b and not getattr(w, "dimension", False) and re.sub(r"[,\s]", "", w.text).removesuffix(".0") not in dim for w in word):
            return None
        for g in sheet.segments:
            u0, u1, v0, v1 = min(g[0], g[2]), max(g[0], g[2]), min(g[1], g[3]), max(g[1], g[3])
            if u1 <= l + m or u0 >= r - m or v1 <= t + m or v0 >= b - m:
                continue
            if u1 - u0 <= .004 * (v1 - v0) and v0 < y0 - m:
                continue                           # 네모 위로 뻗은 치수 보조선
            if t <= y0 and b >= y1 and u1 - u0 >= .8 * (r - l) and v1 - v0 >= .8 * (b - t) and u1 <= r + m and u0 >= l - m:
                slopes.add((g[2] - g[0]) * (g[3] - g[1]) > 0)
                continue                           # 창틀 사이 온 자리를 가로지르는 X표의 한 획
            return None
        if len(slopes) == 1:
            return None                            # 사선 하나는 X표가 아니다
    return figs


def apply(sheet, it, ev):
    """크기를 창틀만으로 바꾸고 조각을 붙인다. 바꿨으면 True"""
    from . import pieces
    from .framesize import WRITTEN
    if not it.width or not it.height or abs(it.width - ev["w"]) > 30 or abs(it.height - ev["h"]) > 30 or pieces.piece_spec(it):
        return False
    figs = find(sheet, ev)
    if not figs:
        return False
    if any(BAND_SPEC.search(s or "") for s in (getattr(it, "spec_text", ""), it.glass, it.name, it.frame)):
        return False                               # 사양 글이 위·아래 구간의 유리를 따로 적은 창: 한 줄로 그린 띠도 창이다
    old, w, h = f"{it.width:,}×{it.height:,}", sum(q["w"] for q in figs), max(q["h"] for q in figs)
    pcs = [(q["w"], q["h"]) for q in figs]
    if any(WRITTEN.search(n) for n in it.notes):          # 글로 적힌 규격이 먼저(산출기준 3절): 표시만
        it.notes.append(f"크기 확인: 그림에는 창틀 {len(figs)}개(폭 합 {w:,}, 높이 {h:,})가 떨어져 그려져 있으나 글로 적힌 규격 {old} 를 그대로 둠")
        return False
    it.notes[:] = [n for n in it.notes if not n.startswith(("이어진 가로 치수", "이어진 세로 치수", "창틀 네 모서리에 맞는 치수"))]
    it.notes.append(f"읽은 크기 {old} 안에 창틀이 따로 그려져 있음: 창틀 {len(figs)}개의 폭 합 {w:,}, 높이 {h:,} 를 크기로 씀"
                    "(창틀 사이·위의 빈자리는 창틀 선도 글도 없어 뺌), 확인")
    it.width, it.height = w, h
    if len(pcs) > 1:
        it.b68_pieces = {"pieces": pcs, "w": w, "h": h, "src": "일람표 그림에서 따로 그린 창틀마다 한 조각(사이의 빈자리는 뺌)"}
    return True
