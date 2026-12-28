"""CAD 모델공간을 도곽(도면 테두리) 단위 Sheet로 나눈다.

도곽 후보: 가로세로비 1.25~1.65의 사각형(A판 비율) 중 충분히 큰 것.
겉테두리/안테두리가 겹치면 안쪽을, 여러 도곽을 감싸는 초대형 사각형은 버린다.
"""
import copy
import re
import statistics
from bisect import bisect_left, bisect_right

from .model import Sheet
from .tags import floors_from_title
from .dxf_source import _lay_center

TITLE_KW = re.compile(r"(평면도|일람표|입면도|단면도|상세도|창호도|안내도|부호도|배치도|전개도|계획도|목록|개요|구적도|산출)")


def _contains(a, b, tol=0.0):
    return a[0] - tol <= b[0] and a[1] - tol <= b[1] and b[2] <= a[2] + tol and b[3] <= a[3] + tol


def _rects_from_lines(sheet, th):
    """선 4개(또는 토막난 선)로 그린 도곽: 같은 x 범위의 긴 가로선 한 쌍 + 그 양 끝에 세로선이 서 있으면 사각형으로 본다."""
    from collections import defaultdict
    tol = max(th * 0.5, 1.0)
    H, V = defaultdict(list), defaultdict(list)
    for x0, y0, x1, y1 in sheet.segments:
        if abs(y0 - y1) <= tol and abs(x1 - x0) >= th * 40:
            H[(round(min(x0, x1) / tol), round(max(x0, x1) / tol))].append(y0)
        elif abs(x0 - x1) <= tol and abs(y1 - y0) >= th * 5:
            V[round(x0 / tol)].append((min(y0, y1), max(y0, y1)))

    def covered(x, ya, yb):
        """x 자리에 서 있는 세로선들이 ya~yb 를 90% 이상 덮는가"""
        segs = []
        for k in (round(x / tol) - 1, round(x / tol), round(x / tol) + 1):
            segs += V.get(k, [])
        segs = sorted(s for s in segs if s[1] > ya and s[0] < yb)
        cov, cur = 0.0, ya
        for a, b in segs:
            a = max(a, cur)
            if b > a:
                cov += b - a
                cur = b
        return cov >= 0.9 * (yb - ya)
    def touch(x, ya, yb):
        """x 자리에 ya~yb 구간과 닿는 세로선이 하나라도 있는가 (모서리 토막)"""
        for k in (round(x / tol) - 1, round(x / tol), round(x / tol) + 1):
            for a, b in V.get(k, []):
                if b > ya - tol and a < yb + tol:
                    return True
        return False
    labs = [(t.cx, t.cy) for t in sheet.texts if TITLE_LABEL.search(t.text) and len(t.text) <= 40]
    out, weak = [], []
    for (kx0, kx1), ys in H.items():
        if len(ys) < 2:
            continue
        x0, x1 = kx0 * tol, kx1 * tol
        w = x1 - x0
        ys = sorted(set(round(y / tol) * tol for y in ys))
        for i, ya in enumerate(ys):
            for yb in ys[i + 1:]:
                h = yb - ya
                if h < th * 40 or not (1.25 <= max(w, h) / min(w, h) <= 1.65):
                    continue
                c0, c1 = covered(x0, ya, yb), covered(x1, ya, yb)
                if c0 and c1:
                    out.append((x0, ya, x1, yb))
                elif sum(1 for lx, ly in labs if x0 <= lx <= x1 and ya <= ly <= yb) == 1:
                    # 세로 테두리가 없는 도곽(변환에서 빠졌거나 두꺼운 선·이미지로 그린 양식, N현장):
                    # 같은 폭의 가로선 한 쌍이 표제란 라벨을 품고 있으면 인정
                    weak.append((x0, ya, x1, yb))
    # 세로선 없이 잡은 후보끼리는 같은 폭에서 서로 품으면 바깥 것만 (표 괘선 쌍이 만든 안쪽 사각형은 도곽이 아니다)
    weak = [r for r in weak if not any(o is not r and o[0] == r[0] and o[2] == r[2] and o[1] <= r[1] and o[3] >= r[3] for o in weak)]
    # 같은 폭으로 위아래 이어 붙은 도곽끼리 살짝(10% 미만) 겹치면(표제란 선을 테두리로 잘못 짝지은 경우) 뒤 것을 앞 것 끝에서 시작
    weak.sort(key=lambda r: (r[0], r[2], r[1]))
    fixed = []
    for r in weak:
        if fixed and fixed[-1][0] == r[0] and fixed[-1][2] == r[2] and fixed[-1][3] > r[1] and \
                (fixed[-1][3] - r[1]) < 0.1 * (r[3] - r[1]):
            r = (r[0], fixed[-1][3], r[2], r[3])
            w_, h_ = r[2] - r[0], r[3] - r[1]
            if not (1.25 <= max(w_, h_) / min(w_, h_) <= 1.65):
                continue
        fixed.append(r)
    sheet._weak_rects = set(fixed)
    out += fixed
    return out


def _overlap_frac(a, b):
    # 수백만 번 불린다: min/max 를 비교문으로 풀어 썼다(값은 같다)
    a0, a1, a2, a3 = a[0], a[1], a[2], a[3]      # 4칸보다 긴 묶음도 앞 네 칸만
    b0, b1, b2, b3 = b[0], b[1], b[2], b[3]
    ix = (b2 if b2 < a2 else a2) - (b0 if b0 > a0 else a0)
    if not ix > 0.0:
        ix = 0.0
    iy = (b3 if b3 < a3 else a3) - (b1 if b1 > a1 else a1)
    if not iy > 0.0:
        iy = 0.0
    p = (a2 - a0) * (a3 - a1)
    q = (b2 - b0) * (b3 - b1)
    if q < p:
        p = q
    if 1e-9 > p:
        p = 1e-9
    return ix * iy / p


def _label_points(sheet, th):
    labels = [t for t in sheet.texts if TITLE_LABEL.search(t.text) and len(t.text) <= 40]
    pts = []
    for t in sorted(labels, key=lambda t: (t.cy, t.cx)):
        if not any(abs(t.cx - x) < th * 40 and abs(t.cy - y) < th * 15 for x, y in pts):
            pts.append((t.cx, t.cy))
    return pts


def _area(r):
    return (r[2] - r[0]) * (r[3] - r[1])


def _is_container(r, allc, lab_pts, th, geometric=True):
    """여러 도곽을 한꺼번에 감싸는 사각형인가.
    라벨(DRAWING TITLE/도면명) 묶음이 2개 이상 들어 있고 서로 멀리(폭·높이의 절반 이상) 떨어져 있으면 그렇다.
    geometric: 서로 겹치지 않는 큰 후보(면적 25% 이상)를 2개 이상 품어도 그렇다 (표 상자는 한 도곽 안에 여럿 있어도 작다)."""
    pts = [(x, y) for x, y in lab_pts if r[0] <= x <= r[2] and r[1] <= y <= r[3]]
    if len(pts) >= 2:
        xs_, ys_ = [p_[0] for p_ in pts], [p_[1] for p_ in pts]
        if max(xs_) - min(xs_) > 0.5 * (r[2] - r[0]) or max(ys_) - min(ys_) > 0.5 * (r[3] - r[1]):
            return True
    if not geometric:
        return False
    # 서로 겹치지 않는 안쪽 후보들이 면적의 85% 이상을 채우면(두 장이 꼭 맞게 들어 있으면) 여러 장을 감싼 테두리.
    # 한 장 안의 표 상자들은 서로 겹치고 면적도 그만큼 못 채운다
    inside = [q for q in allc if q is not r and _contains(r, q, th * 0.1) and _area(q) >= 0.2 * _area(r)]
    if len(inside) < 2:
        return False
    # 서로 겹치지 않는 안쪽 후보 묶음 중 면적 합이 가장 큰 것 (첫 후보를 바꿔 가며 큰 순서로 채움)
    need = 0.85 * _area(r)
    if need > 0 and sum([_area(q) for q in inside]) < need * (1 - 1e-9):     # 다 더해도 모자라면 어떤 묶음도 못 미친다
        return False
    inside.sort(key=lambda q: -_area(q))
    for first in inside[:40]:
        disjoint = [first]
        for q in inside:
            if q is not first:
                for d in disjoint:
                    if not _overlap_frac(q, d) < 0.05:
                        break
                else:
                    disjoint.append(q)
        if len(disjoint) >= 2 and sum(_area(q) for q in disjoint) >= need:
            return True                                                      # 하나라도 넘으면 가장 큰 것도 넘는다
    return 0.0 >= need


def _covered_by(r, q):
    """r 의 면적 중 q 와 겹치는 비율 (r 안에 든 작은 상자는 r 을 깎지 않는다)"""
    ix = max(0.0, min(r[2], q[2]) - max(r[0], q[0]))
    iy = max(0.0, min(r[3], q[3]) - max(r[1], q[1]))
    return ix * iy / max(_area(r), 1e-9)


def _text_count(sheet, r):
    xs = getattr(sheet, "_xs_sorted", None)
    if xs is None:
        xs = sorted((t.cx, i) for i, t in enumerate(sheet.texts))
        sheet._xs_sorted = xs
        sheet._xk = [x for x, _ in xs]
    lo, hi = bisect_left(sheet._xk, r[0]), bisect_right(sheet._xk, r[2])
    return sum(1 for _, i in xs[lo:hi] if r[1] <= sheet.texts[i].cy <= r[3])


PICTURE_BOX_FIX = True           # v67 (a1) 그림 둘레 네모를 도곽으로 잡지 않기 (rules.json '도면장'.'그림둘레네모', 끄면 v66 과 같음)
FORM_GRID = True                 # v68 b1 (rules.json '도면장'.'일람표칸네모', 끄면 앞 버전)
PICTURE_BOX_MAX = 0.5            # 그림 둘레 네모로 볼 안쪽 네모의 면적 상한(바깥 도곽 대비). 이보다 크면 '그림 영역 + 바깥 표제란 띠' 양식이라 손대지 않는다


def _picture_boxes(sheet, th, r, inner, poly=None):
    """v67 (a1): 도곽 후보 r 안의 큰 네모(inner) 가운데 '그림 둘레 네모'인 것.
    조건(모두): r 안에 표제란 라벨(도면명/DRAWING TITLE)이 있다 · 그 네모 안에는 라벨이 하나도 없다 ·
    r 의 라벨이 모두 그 네모 밖에 있다 · 네모 면적이 r 의 절반 이하(V현장 옥탑1층 창호평면도: 평면 둘레 네모 26.8%).
    라벨이 없는 양식, 그림 영역이 도곽의 대부분인 양식(표제란 띠가 바깥)은 해당하지 않아 앞 버전과 같다."""
    labs = [t for t in sheet.texts if TITLE_LABEL.search(t.text) and len(t.text) <= 40]
    in_r = [t for t in labs if r[0] <= t.cx <= r[2] and r[1] <= t.cy <= r[3]]
    if poly is not None:
        # r 안의 다른 도곽 후보(안쪽 큰 네모가 아닌 것) 속에 든 라벨은 그 후보의 표제란이지 r 의 것이 아니다
        sub = [o for o in poly if o is not r and o not in inner and _contains(r, o, th * 0.1)]
        in_r = [t for t in in_r if not any(o[0] <= t.cx <= o[2] and o[1] <= t.cy <= o[3] for o in sub)]
    if not in_r:
        return []
    out = []
    for o in inner:
        if _area(o) > PICTURE_BOX_MAX * _area(r):
            continue
        if any(o[0] <= t.cx <= o[2] and o[1] <= t.cy <= o[3] for t in labs):
            continue
        out.append(o)
    if poly is not None and len(out) >= 2:
        return []                                         # 큰 네모가 둘 이상 나란하면 저마다 도면 한 장일 수 있다 → 앞 버전대로 둔다
    return out


def _poly_frames(sheet, th, poly):
    """닫힌 사각형(폴리라인) 도곽: 예전 규칙 그대로 — 겹겹이면 안쪽(25% 넘는 안쪽 사각형이 없는 것)을 쓴다"""
    keep = []
    boxes = set()
    for r in poly:
        inner = [o for o in poly if o is not r and _contains(r, o, th * 0.1) and _area(o) > 0.25 * _area(r)]
        if inner and PICTURE_BOX_FIX:
            # v67 (a1): 안쪽 네모에 표제란 라벨이 없고 바깥에만 있으면 안쪽은 그림 둘레 네모다(_picture_boxes)
            pb = _picture_boxes(sheet, th, r, inner, poly)
            if pb:
                boxes.update(pb)
                inner = [o for o in inner if o not in pb]
        if not inner:
            keep.append(r)
    if boxes:
        kept_ = [r for r in keep if r not in boxes]
        gone = [o for o in keep if o in boxes and any(_contains(r, o, th * 0.1) for r in kept_)]
        if gone:
            keep = [r for r in keep if r not in gone]
            sheet._picture_boxes = gone
    # 도곽은 서로 비스듬히 겹치지 않는다. 같은 사각형(배경 도면 블록의 테두리 등)이 조금씩 어긋나 여러 번 겹쳐 놓인 묶음은
    # 표제란 라벨(도면명/DRAWING TITLE)을 품은 것만 남기고, 라벨이 하나도 없는 3개 이상 묶음은 도곽이 아니라고 본다.
    if len(keep) >= 3:
        lab_pts = _label_points(sheet, th)
        def has_lab(r):
            return any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for x, y in lab_pts)
        order = sorted(range(len(keep)), key=lambda i: keep[i][0])
        over = {i: [] for i in range(len(keep))}
        for a_, i in enumerate(order):
            ri = keep[i]
            for j in order[a_ + 1:]:
                rj = keep[j]
                if rj[0] >= ri[2]:
                    break
                if min(_covered_by(ri, rj), _covered_by(rj, ri)) > 0.05:
                    over[i].append(j)
                    over[j].append(i)
        drop = set()
        for i, lst in over.items():
            if not lst or has_lab(keep[i]):
                continue
            if any(has_lab(keep[j]) for j in lst) or len(lst) >= 2:
                drop.add(i)
        if drop:
            keep = [r for i, r in enumerate(keep) if i not in drop]
            sheet._overlap_dropped = len(drop)
    return keep


def _line_frames(sheet, th, line_rects, taken):
    """선 4개로 그린 도곽 후보 중 이미 잡힌 도곽(taken)과 겹치지 않는 것들을 고른다.
    표 괘선 쌍도 사각형으로 잡혀 서로 겹치는 후보가 많으므로,
      1) 라벨(DRAWING TITLE) 묶음을 멀리 떨어져 2개 이상 품거나, 서로 겹치지 않는 안쪽 후보가 85% 이상 채우는 것(여러 장을 감싼 테두리)은 뺀다
      2) 겹겹이 둘러싼 테두리는 안쪽을 쓰되, 안쪽 바깥 띠에 표제란이 있으면(표제란 띠가 옆에 붙은 양식) 바깥을 쓴다
      3) 표제란(라벨·도면명 글자)이 가장자리 띠에 있는 후보만 남기고,
      4) 서로 겹치지 않으면서 (라벨 하나를 품은 것에 가중치를 주어) 덮는 면적이 가장 큰 집합을 고른다"""
    allc = [r for r in line_rects if not any(_covered_by(r, q) > 0.2 or _covered_by(q, r) > 0.2 for q in taken)]
    if not allc:
        return []
    lab_pts = _label_points(sheet, th)
    allc_full = list(allc)
    allc = [r for r in allc if not _is_container(r, allc_full, lab_pts, th)]
    title_pts = [(t.cx, t.cy) for t in sheet.texts if TITLE_KW.search(t.text) and len(t.text) <= 40]
    drop = set()
    for r in allc:
        inner = [o for o in allc if o is not r and _contains(r, o, th * 0.1) and _area(o) > 0.25 * _area(r)]
        if not inner:
            continue
        o = max(inner, key=_area)
        if any(not _contains(o, q, th * 0.1) for q in inner if q is not o):
            continue
        others = [q for q in allc if q is not r and q is not o and not _contains(q, r, th * 0.1) and _overlap_frac(q, o) < 0.05]

        def in_strip(x, y):
            if not (r[0] <= x <= r[2] and r[1] <= y <= r[3]) or (o[0] <= x <= o[2] and o[1] <= y <= o[3]):
                return False
            return not any(q[0] <= x <= q[2] and q[1] <= y <= q[3] for q in others)
        has_title = any(in_strip(x, y) for x, y in lab_pts) or any(in_strip(x, y) for x, y in title_pts)
        if has_title and ((r[2] - r[0]) >= (o[2] - o[0]) * 1.08 or (r[3] - r[1]) >= (o[3] - o[1]) * 1.08):
            drop.add(id(o))
        else:
            drop.add(id(r))
    allc = [r for r in allc if id(r) not in drop]
    all_title = lab_pts + title_pts

    def near_edge(r, pts):
        W, H = r[2] - r[0], r[3] - r[1]
        return [(x, y) for x, y in pts if r[0] <= x <= r[2] and r[1] <= y <= r[3] and
                (x - r[0] < W * 0.15 or r[2] - x < W * 0.15 or y - r[1] < H * 0.15 or r[3] - y < H * 0.15)]
    if all_title:
        with_title = [r for r in allc if near_edge(r, all_title)]
        if with_title:
            allc = with_title

    def conflict(a, b):
        return _covered_by(a, b) > 0.02 or _covered_by(b, a) > 0.02

    def weight(r):
        n = sum(1 for x, y in lab_pts if r[0] <= x <= r[2] and r[1] <= y <= r[3])
        return _area(r) * (2.0 if n == 1 else 1.0)
    kept = []
    for r in sorted(allc, key=lambda r: -weight(r)):
        if not any(conflict(r, q) for q in kept):
            kept.append(r)
    changed = True
    while changed:
        changed = False
        for r in list(kept):
            others = [q for q in allc if q is not r and not any(conflict(q, k) for k in kept if k is not r) and conflict(q, r)]
            if not others:
                continue
            pick = []
            for q in sorted(others, key=lambda q: -weight(q)):
                if not any(conflict(q, p_) for p_ in pick):
                    pick.append(q)
            if sum(weight(q) for q in pick) > weight(r) * 1.02 or (len(pick) >= 2 and sum(_area(q) for q in pick) >= 0.9 * _area(r)):
                kept.remove(r)
                kept += pick
                changed = True
                break
    return kept


def _candidate_rects(sheet, th):
    """도곽 후보: 닫힌 사각형(폴리라인) 도곽을 먼저 잡고(예전 규칙), 그와 겹치지 않는 곳에서만 선 4개로 그린 도곽을 찾는다."""
    def ok(r):
        w, h = r[2] - r[0], r[3] - r[1]
        return w > 0 and h > 0 and 1.25 <= max(w, h) / min(w, h) <= 1.65 and min(w, h) >= th * 40
    poly = [tuple(r) for r in (getattr(sheet, "rects", []) or []) if ok(r)]
    poly = list({tuple(round(v, 1) for v in r): r for r in poly}.values())
    poly = [r for r in poly if _text_count(sheet, r) >= 20]
    frames = _poly_frames(sheet, th, poly)
    if sheet.segments:
        line_rects = [r for r in _rects_from_lines(sheet, th) if ok(r) and _text_count(sheet, r) >= 20]
        frames += _line_frames(sheet, th, line_rects, frames)
    return frames


def find_frames(sheet):
    hs = sorted(t.size for t in sheet.texts if t.size > 0)
    th = hs[len(hs) // 2] if hs else 1
    out = list(_candidate_rects(sheet, th))
    out.sort(key=lambda r: (round(r[1] / max(th * 100, 1)), r[0]))
    weak = getattr(sheet, "_weak_rects", set())
    nweak = sum(1 for r in out if tuple(r) in weak)
    if nweak:
        sheet.frame_method = f"세로 테두리 없는 도곽 {nweak}장을 가로선+표제란 라벨로 잡음"
    return out


LABEL_WORDS = re.compile(r"^(SCALE|DATE|DRAWN(\s*BY)?|CHECKED(\s*BY)?|APPROVED(\s*BY)?|DESIGNED(\s*BY)?|PROJECT(\s*(NO|TITLE)\.?)?|DRAWING(\s*NO)?\.?|"
                         r"SHEET(\s*NO)?\.?|REV(ISION)?\.?|NO\.?|DWG\.?(\s*NO)?\.?|RELEASE\s*DATE|JOB\s*NO\.?|"
                         r"축\s*척|도\s*면\s*번\s*호|일\s*자|설\s*계|승\s*인|검\s*토|작\s*성|공\s*사\s*명|도\s*면\s*명)(\s*[:：].*)?$", re.I)
TITLE_LABEL = re.compile(r"(DRAWING\s*TITLE|DRAWING\s*NAME|NAME\s*OF\s*DRAWING|DWG\.?\s*TITLE|도\s*면\s*명|도면\s*제목)", re.I)


def _title_from_label(sub):
    labs = [t for t in sub.texts if TITLE_LABEL.search(t.text) and len(t.text) <= 40]
    best = None
    for lab in labs:
        h = max(lab.size, 1)
        for t in sub.texts:
            if t is lab or TITLE_LABEL.search(t.text) or not re.search(r"[가-힣A-Za-z]", t.text):
                continue
            dx, dy = t.cx - lab.cx, t.cy - lab.cy
            if LABEL_WORDS.match(t.text.strip()):
                continue                       # 'SCALE', 'DRAWING NO.' 같은 표제란 항목 이름은 제목이 아니다
            # 라벨 오른쪽(같은 줄), 아래쪽, 또는 위쪽(항목 이름 줄이 맨 아래에 있고 값이 그 위에 적히는 양식)
            if (abs(dy) < h * 1.5 and 0 < dx < h * 60) or (abs(dy) < h * 15 and abs(dx) < h * 60):
                # 도면명 낱말이 없는 글자끼리는 라벨 아래·오른쪽 것을 먼저 (라벨 위에는 앞 항목인 공사명 값이 있기 쉽다)
                score = (TITLE_KW.search(t.text) is not None, dy > -h * 0.5, t.size, -(abs(dx) + abs(dy)))
                if best is None or score > best[0]:
                    best = (score, t)
    return best[1].text if best else ""


def guess_title(sub):
    t = _title_from_label(sub)
    if t:
        # 라벨 옆 글자가 도면 이름답지 않으면(사무소 이름 'ABC' 처럼, 표제란 값이 비어 있을 때) 도곽 안 제목 글자를 쓴다
        if not TITLE_KW.search(t) and not re.search(r"[가-힣]{2,}", t):
            alt = _guess_title_kw(sub)
            if alt:
                return alt
        return t
    return _guess_title_kw(sub)


def _guess_title_kw(sub):
    """도곽 안 제목: 표제란(우측/하단 25%) 안의 도면명 키워드 글자 우선, 없으면 가장 큰 키워드 글자."""
    t = _guess_title_kw_obj(sub)
    return t.text if t is not None else ""


def _guess_title_kw_obj(sub):
    """_guess_title_kw 가 고르는 글자 객체 (없으면 None). 고르는 규칙은 _guess_title_kw 와 같다."""
    x0, y0, x1, y1 = sub.bounds
    W, H = x1 - x0, y1 - y0
    kw = [t for t in sub.texts if TITLE_KW.search(t.text) and len(t.text) <= 40
          and not re.search(r"참조|참고|^\s*\d+[.)]|^\s*[※*]|바람|것$|함\.?$", t.text)]      # '2. 문의 개폐방향은 평면도 참조' 같은 주석은 제외
    if not kw:
        return None
    tb = [t for t in kw if t.cx > x0 + W * 0.75 or t.cy > y0 + H * 0.80]
    pool = tb or kw
    big = max(t.size for t in kw)
    bigs = {t.text for t in kw if t.size >= big * 0.95}
    if len(bigs) >= 2:
        # 가장 큰 도면명 글자가 여럿(한 도곽에 그림이 둘: '지상3층', '지상4층') → 그보다 작은 표제란 글자('지상3, 4층 창호평면도')를 제목으로
        smaller = [t for t in pool if t.size < big * 0.95]
        if smaller:
            return max(smaller, key=lambda t: (t.size, -len(t.text)))
    # 표제란 안에서는 '평면도'처럼 짧고 분명한 이름을 선호
    return max(pool, key=lambda t: (t.size, -len(t.text)))


SMALL_SYMBOL_TITLE_FIX = True          # v27 제목 고침을 켜고 끄는 스위치 (전후 대조용)
SYMBOL_TITLE = re.compile(r"\S{0,8}[단입]면도\s*-?\s*\d{1,2}")


def _strip_texts(sheet, sub, out):
    """도곽 바깥 띠(오른쪽 30%, 위·아래 25%)의 글자 중 다른 도곽 안에 있지 않은 것 (기존 '제목 없는 도곽' 처리와 같은 범위)."""
    x0, y0, x1, y1 = sub.bounds
    W, H = x1 - x0, y1 - y0
    others = [o.bounds for o in out if o is not sub]
    return [t for t in sheet.texts
            if ((x1 <= t.cx <= x1 + W * 0.3 and y0 - H * 0.1 <= t.cy <= y1 + H * 0.1) or
                (x0 - W * 0.1 <= t.cx <= x1 + W * 0.1 and (y1 <= t.cy <= y1 + H * 0.25 or y0 - H * 0.25 <= t.cy <= y0)))
            and not any(b[0] <= t.cx <= b[2] and b[1] <= t.cy <= b[3] for b in others)]


def _outside_title_for_symbol(sheet, sub, out):
    """sub 의 제목이 (a) _guess_title_kw 가 고른 글자이고 (b) 그 글자 높이가 도곽 안 글자 높이 중앙값보다 작고
    (c) '주단면도2' 처럼 '…[단입]면도 + 숫자'로 끝나는 짧은 기호 글자이면, 바깥 띠의 표제란 라벨 옆 제목.
    띠 안 라벨이 여럿이면 모두 같은 제목을 가리킬 때만(하나로 정해질 때만). 아니면 None."""
    if not sub.title or getattr(sub, "title_outside", False) or _title_from_label(sub):
        return None
    k = _guess_title_kw_obj(sub)
    if k is None or k.text != sub.title:
        return None
    s = k.text.strip()
    if len(s) > 12 or not SYMBOL_TITLE.fullmatch(s):
        return None
    hs = sorted(t.size for t in sub.texts if t.size > 0)
    if not hs or not k.size < statistics.median(hs):
        return None
    strip = _strip_texts(sheet, sub, out)
    labs = [t for t in strip if TITLE_LABEL.search(t.text) and len(t.text) <= 40]
    if not labs:
        return None
    x0, y0, x1, y1 = sub.bounds
    got = set()
    for lab in labs:
        others = [t for t in strip if not TITLE_LABEL.search(t.text) or t is lab]
        tmp = Sheet(source=sheet.source, index=sub.index, width=x1 - x0, height=y1 - y0, texts=others, segments=[])
        tmp.bounds = sub.bounds
        t = _title_from_label(tmp)
        if t:
            got.add(t)
    if len(got) != 1:
        return None
    t = next(iter(got))
    return t if TITLE_KW.search(t) else None


def frames_from_titles(sheet):
    """도곽 사각형이 없을 때의 대안: 표제란 라벨(DRAWING TITLE/도면명) 위치로 도곽을 추정한다.
    라벨은 도곽 우하단에 있으므로, 이웃 라벨 간격으로 도곽 크기를 잡고 라벨 기준 좌상 방향으로 상자를 만든다."""
    labs = [t for t in sheet.texts if TITLE_LABEL.search(t.text) and len(t.text) <= 40]
    if len(labs) < 2:
        return []
    # 같은 도곽의 라벨(DRAWING NO./TITLE 등)이 여럿이면 하나로 묶기
    th = max(statistics.median(t.size for t in labs), 1)
    pts = []
    for t in sorted(labs, key=lambda t: (t.cy, t.cx)):
        if not any(abs(t.cx - x) < th * 40 and abs(t.cy - y) < th * 15 for x, y in pts):
            pts.append((t.cx, t.cy))
    if len(pts) < 2:
        return []
    xs = sorted({round(x / th) * th for x, _ in pts})
    ys = sorted({round(y / th) * th for _, y in pts})
    dxs = [b - a for a, b in zip(xs, xs[1:]) if b - a > th * 50]
    dys = [b - a for a, b in zip(ys, ys[1:]) if b - a > th * 50]
    W = statistics.median(dxs) if dxs else None
    H = statistics.median(dys) if dys else None
    if W is None and H is None:
        return []
    if W is None:
        W = H * 1.414
    if H is None:
        H = W / 1.414
    out = []
    for x, y in pts:
        # 라벨은 우하단 표제란 안: 오른쪽 여백 ~3%, 아래 여백 ~4%
        x1, y1 = x + W * 0.08, y + H * 0.06
        out.append((x1 - W, y1 - H, x1, y1))
    return out


def _phase_edge(vals, pitch, lo, hi):
    """pitch 간격으로 반복되는 도곽의 경계 위치: 값들을 pitch 로 접었을 때 가장 비어 있는 자리."""
    import math
    if not vals or pitch <= 0:
        return lo
    nb = 60
    bins = [0] * nb
    for v in vals:
        bins[int(((v - lo) % pitch) / pitch * nb) % nb] += 1
    # 빈 구간(연속으로 0 또는 최소)의 가운데
    m = min(bins)
    best, cur, bi, bl = None, 0, 0, 0
    for i in range(2 * nb):
        if bins[i % nb] <= m:
            if cur == 0:
                bi = i
            cur += 1
            if cur > bl:
                bl, best = cur, bi
        else:
            cur = 0
    k = (best + (bl - 1) / 2) % nb if best is not None else 0
    return lo + (k + 0.5) / nb * pitch


def frames_from_title_texts(sheet):
    """도곽 사각형도 표제란 라벨도 없을 때(도곽이 외부참조 xref 라 파일에 없는 경우): 도면명 글자로 도곽을 추정한다.
    같은 줄(y)에 같은 간격으로 늘어선 도면명 글자들 → 간격이 도곽 폭, 높이는 A열 비율(1:1.414).
    도곽 경계 위치는 글자·선 좌표를 폭으로 접어 가장 비어 있는 자리로 잡는다."""
    cands = [t for t in sheet.texts if TITLE_KW.search(t.text) and len(t.text) <= 40
             and not re.search(r"참조|참고|^\s*[:\d]|상세도$", t.text)]
    if len(cands) < 2:
        return []
    rows = []
    for t in sorted(cands, key=lambda t: (t.cy, t.cx)):
        for r in rows:
            if abs(r[0] - t.cy) <= t.size * 0.6 and abs(r[1] - t.size) <= t.size * 0.2:
                r[2].append(t)
                break
        else:
            rows.append([t.cy, t.size, [t]])
    out = []
    xs_all = [t.cx for t in sheet.texts] + [s[0] for s in sheet.segments] + [s[2] for s in sheet.segments]
    rows = [r for r in rows if len(r[2]) >= 2]
    if any(len(r[2]) >= 3 for r in rows):
        rows = [r for r in rows if len(r[2]) >= 3]        # 둘뿐인 줄은 간격을 믿기 어렵다 (셋 이상인 줄이 있으면 뺀다)
    for cy, size, ts in rows:
        ts.sort(key=lambda t: t.cx)
        dxs = sorted(b.cx - a.cx for a, b in zip(ts, ts[1:]) if b.cx - a.cx > size * 10)
        if not dxs:
            continue
        W = statistics.median(dxs)
        # 간격의 정수배로 떨어진 것만 같은 줄의 도곽 (한 줄에 다른 크기 도곽이 섞이면 뺀다)
        ts = [t for t in ts if abs(((t.cx - ts[0].cx) / W) - round((t.cx - ts[0].cx) / W)) < 0.12]
        if len(ts) < 2:
            continue
        H = W / 1.414
        band = [t.cx for t in sheet.texts if abs(t.cy - cy) < H * 1.2]
        x_edge = _phase_edge(band or xs_all, W, ts[0].cx - W, ts[0].cx)
        ys = [u.cy for u in sheet.texts if ts[0].cx - W <= u.cx <= ts[-1].cx + W and abs(u.cy - cy) < H * 1.5]
        y_edge = _phase_edge(ys, H, cy - H, cy + H) if ys else cy - H * 0.9
        for t in ts:
            k = (t.cx - x_edge) // W
            x0 = x_edge + k * W
            k2 = (t.cy - y_edge) // H
            y0 = y_edge + k2 * H
            out.append((x0, y0, x0 + W, y0 + H))
    # 겹치는 상자(도면명 글자와 표제란 글자가 둘 다 잡힌 경우) 중복 제거: 글자가 많이 든 것부터 남긴다
    out.sort(key=lambda r: -_text_count(sheet, r))
    uniq = []
    for r in out:
        if not any(_overlap_frac(r, q) > 0.5 for q in uniq):
            uniq.append(r)
    uniq.sort(key=lambda r: (round(r[1] / max(r[3] - r[1], 1)), r[0]))
    return uniq


XREF_FORM_FRAMES = True          # v37 외부참조 양식 도곽 보충을 켜고 끄는 스위치 (전후 대조용)


def _frame_sort_key(th):
    return lambda r: (round(r[1] / max(th * 100, 1)), r[0])


def _xref_form_frames(sheet, det, frames, th):
    """v37: 본 도면 선으로 잡은 도곽이 2장 이상인데, 같은 도곽 양식이 외부참조로만 놓인 자리가 더 있으면 그 자리를 더한다.
    (L현장 A-10-001~ 평면도·A-50-001~ 천장평면도: 양식 외부참조 'Form(건축)' 이 6자리에 삽입됐는데 본 도면에 테두리가 있는 것은 2자리뿐)
    반환: (더할 사각형 목록, 출처 확인 여부, 후보 기록). 조건 — 모두 만족해야 한다:
      0) sheet.rects 앞부분이 native_rects 와 좌표·순서까지 같다(아니면 보충하지 않음)
      1) 외부참조로 합쳐 들어온 닫힌 사각형이고 A판 비율·크기 조건을 만족
      2) 기준 자리: 본 도면 도곽과 제자리(모서리 0.5%)·같은 크기(폭·높이 각 0.5%)로 겹치는 외부참조 사각형이 있다
      3) 후보는 기준 자리 사각형과 폭·높이가 각 0.5% 안에서 같다(v70: 출처를 알면 같은 양식이 다른 축척으로 놓인 것도)
      4) 출처를 알면(sheet.rect_src): 후보가 기준 자리와 같은 외부참조 이름이고, 후보 안의 표제란 라벨이 후보와 같은 삽입에서 왔다
         출처를 모르면 같은 크기 + 아무 외부참조 표제란 라벨 (방법 글에 '양식 출처 미확인')
      5) 이미 잡은 도곽·더하는 도곽과 20% 넘게 겹치지 않는다
      6) 안에 본 도면 글자가 20개 이상 있다"""
    log = []
    nr = getattr(sheet, "native_rects", None)
    allr = list(getattr(sheet, "rects", []) or [])
    if nr is None or len(allr) <= len(nr):
        return [], None, log
    if [tuple(r) for r in allr[:len(nr)]] != [tuple(r) for r in nr]:
        log.append("본 도면 사각형 목록이 앞부분과 다름 → 보충 안 함")
        return [], None, log
    src = getattr(sheet, "rect_src", None)
    known = src is not None and len(src) == len(allr)

    def ok(r):
        w, h = r[2] - r[0], r[3] - r[1]
        return w > 0 and h > 0 and 1.25 <= max(w, h) / min(w, h) <= 1.65 and min(w, h) >= th * 40
    # 같은 자리에 다른 외부참조의 같은 크기 사각형이 겹칠 수 있다(L현장: 'x-ref_평면도 원본' 에도 84000×59400 사각형 6개). 출처별로 따로 둔다.
    xr, seen = [], set()
    for i in range(len(nr), len(allr)):
        r = tuple(allr[i])
        s = src[i] if known else None
        k = (tuple(round(v, 1) for v in r), s)
        if not ok(r) or k in seen:
            continue
        seen.add(k)
        xr.append((r, s))
    if not xr:
        return [], known, log

    def dsize(a, b):
        wa, ha, wb, hb = a[2] - a[0], a[3] - a[1], b[2] - b[0], b[3] - b[1]
        return abs(wa - wb) / wb, abs(ha - hb) / hb

    def same_size(a, b):
        dw, dh = dsize(a, b)
        return dw <= 0.005 and dh <= 0.005

    def same_place(a, b):
        tol = 0.005 * max(b[2] - b[0], b[3] - b[1])
        return all(abs(a[i] - b[i]) <= tol for i in range(4))
    labs = [t for t in sheet.texts if getattr(t, "xref", False) and TITLE_LABEL.search(t.text) and len(t.text) <= 40]

    def own_label(q, s):
        """q 안에 표제란 라벨이 있고, 출처를 알면 그 라벨이 q 와 같은 삽입에서 왔는가"""
        inside = [t for t in labs if q[0] <= t.cx <= q[2] and q[1] <= t.cy <= q[3]]
        if known:
            return any(getattr(t, "xref_src", None) == s for t in inside)
        return bool(inside)
    # 기준 자리: 본 도면 도곽과 제자리·같은 크기이고, 그 안의 표제란 라벨이 같은 삽입에서 온 외부참조 사각형 (= 도곽 양식)
    anchors = [(q, s) for q, s in xr if any(same_place(q, f) and same_size(q, f) for f in frames) and own_label(q, s)]
    if not anchors:
        return [], known, log
    names = {s[0] for _, s in anchors if s}
    log.append({"anchors": [(tuple(round(v, 1) for v in q), s) for q, s in anchors]})
    add = []
    for q, s in sorted(xr, key=lambda x: (x[0][1], x[0][0])):
        if any(q == a for a, _ in anchors):
            continue
        dw, dh = min((dsize(q, a) for a, _ in anchors), key=lambda d: max(d))
        ov = max([max(_covered_by(q, f), _covered_by(f, q)) for f in list(frames) + add] or [0.0])
        nt = _text_count(det, q)
        lab_ok = own_label(q, s)
        src_ok = (s is not None and s[0] in names) if known else True
        why = []
        scaled = False
        if not (dw <= 0.005 and dh <= 0.005):
            # v70: 같은 양식 파일이 다른 축척으로 놓인 도곽(가로·세로가 같은 배율). 출처를 알 때만
            if FORM_ANY_SCALE and known and s is not None and s[0] in names:
                w_, h_ = q[2] - q[0], q[3] - q[1]
                scaled = any(abs(w_ / (a[2] - a[0]) / (h_ / (a[3] - a[1])) - 1) <= 0.005 and 0.1 <= w_ / (a[2] - a[0]) <= 10
                             for a, s_ in anchors if s_ and s_[0] == s[0])
            if not scaled:
                why.append("크기 다름")
        if not src_ok:
            why.append("다른 외부참조")
        if ov > 0.2:
            why.append("겹침")
        if not lab_ok:
            why.append("표제란 라벨 없음")
        if nt < 20:
            why.append("본 도면 글자 부족")
        log.append({"rect": tuple(round(v, 1) for v in q), "src": s, "dw": round(dw, 5), "dh": round(dh, 5),
                    "overlap": round(ov, 3), "native_texts": nt, "label": lab_ok, "added": not why, "why": why})
        if not why:
            add.append(q)
    return add, known, log


FORM_ANY_SCALE = False           # v70 같은 양식 외부참조가 다른 축척으로 놓인 자리도 도곽으로 더함 (rules.json '도면장'.'양식다른축척도곽')
XREF_FORM_ONLY = True            # v38 본 도면에서 도곽을 하나도 못 잡은 파일에서 양식 외부참조 테두리로 도곽 잡기 (전후 대조용 스위치)


def _sides_ok(r, segs, tol, need=0.9):
    """r 의 네 변이 segs 로 실제로 그려졌는가: 변마다 그 변 위(tol 안)에 놓인 선을 변 범위로 잘라 더한 길이가 need 이상."""
    x0, y0, x1, y1 = r

    def cover(fixed, lo, hi, horiz):
        iv = []
        for a0, b0, a1, b1 in segs:
            if horiz:
                if abs(b0 - fixed) <= tol and abs(b1 - fixed) <= tol:
                    p, q = sorted((a0, a1))
                else:
                    continue
            else:
                if abs(a0 - fixed) <= tol and abs(a1 - fixed) <= tol:
                    p, q = sorted((b0, b1))
                else:
                    continue
            p, q = max(p, lo), min(q, hi)          # 변 범위 밖으로 삐져나간 부분은 세지 않는다
            if q > p:
                iv.append((p, q))
        iv.sort()
        tot, cur = 0.0, lo
        for p, q in iv:
            p = max(p, cur)
            if q > p:
                tot += q - p
                cur = q
        return tot >= need * (hi - lo)
    return cover(y0, x0, x1, True) and cover(y1, x0, x1, True) and cover(x0, y0, y1, False) and cover(x1, y0, y1, False)


def _xref_form_only_frames(sheet, det, frames, th):
    """v38: 본 도면에서 도곽을 하나도 못 잡은 파일(O현장 A-202 평면도, L현장 입면도·단면도)에서, 테두리·표제란이 양식 외부참조에만 있으면 그 테두리로 도곽을 잡는다.
    양식 = 표제란 라벨(도면명/DRAWING TITLE) 글자가 그 삽입 자신에서 나온 외부참조 삽입. 배경 외부참조(X-PLAN-*, x-ref_평면도 원본)는
    자기 테두리가 있어도 표제란 라벨이 없으므로 후보가 되지 않는다.
    삽입마다 테두리 = (가) 그 삽입에서 온 닫힌 사각형, 또는 (나) 그 삽입의 선만으로 네 변이 모두 확인되는 사각형(변마다 90% 이상, 변 밖으로 삐진 선은 빼고 잼)
    중 A판 비율이고 그 삽입의 라벨을 품은 가장 큰 것. 세로선 없이 가로선 한 쌍만 있는 후보는 쓰지 않는다.
    더하는 조건: 같은 이름의 양식 삽입이 여럿이면 테두리 크기가 모두 같아야 함(0.5%), 안에 본 도면 글자 20개 이상, 서로 20% 넘게 겹치지 않음.
    반환: (더할 사각형, 양식 이름들, 기록, 출처 기록 있음 여부)"""
    log = []
    rsrc = getattr(sheet, "rect_src", None)
    ssrc = getattr(sheet, "seg_src", None)
    if rsrc is None or ssrc is None or len(rsrc) != len(sheet.rects):
        return [], set(), ["출처 기록 없음"], False

    def ok(r):
        w, h = r[2] - r[0], r[3] - r[1]
        return w > 0 and h > 0 and 1.25 <= max(w, h) / min(w, h) <= 1.65 and min(w, h) >= th * 40
    labs = {}
    for t in sheet.texts:
        s = getattr(t, "xref_src", None)
        if s and TITLE_LABEL.search(t.text) and len(t.text) <= 40:
            labs.setdefault(s, []).append(t)
    border, kind = {}, {}
    tol = max(th * 0.5, 1.0)
    for s, ls in labs.items():
        cands = [(tuple(r), "닫힌 사각형") for r, q in zip(sheet.rects, rsrc) if q == s and ok(r)]
        segs = [g for a, b, q in ssrc if q == s for g in sheet.segments[a:b]]
        n_weak = n_side = 0
        if segs:
            tmp = Sheet(source=sheet.source, index=0, width=sheet.width, height=sheet.height, texts=list(ls), segments=segs)
            tmp.bounds = sheet.bounds
            lr = _rects_from_lines(tmp, th)
            weak = getattr(tmp, "_weak_rects", set())
            for r in lr:
                r = tuple(r)
                if not ok(r):
                    continue
                if r in weak:
                    n_weak += 1
                    continue
                if not _sides_ok(r, segs, tol):
                    n_side += 1
                    continue
                cands.append((r, "네 변 확인"))
        cands = [(r, k) for r, k in cands if any(r[0] <= t.cx <= r[2] and r[1] <= t.cy <= r[3] for t in ls)]
        if cands:
            r, k = max(cands, key=lambda c: _area(c[0]))
            border[s], kind[s] = r, k
        else:
            log.append({"insert": s, "why": "라벨을 품은 A판 테두리 없음", "세로선 없는 후보": n_weak, "네 변 미확인 후보": n_side})
    byname = {}
    for s, r in border.items():
        byname.setdefault(s[0], []).append((s, r))
    add, names = [], set()
    for nm, lst in byname.items():
        w0, h0 = lst[0][1][2] - lst[0][1][0], lst[0][1][3] - lst[0][1][1]
        if any(abs((r[2] - r[0]) - w0) > 0.005 * w0 or abs((r[3] - r[1]) - h0) > 0.005 * h0 for _, r in lst):
            log.append({"name": nm, "why": "삽입마다 테두리 크기가 다름", "sizes": [(round(r[2] - r[0]), round(r[3] - r[1])) for _, r in lst]})
            continue
        for s, r in sorted(lst, key=lambda x: (x[1][1], x[1][0])):
            nt = _text_count(det, r)
            ov = max([max(_covered_by(r, f), _covered_by(f, r)) for f in list(frames) + add] or [0.0])
            why = []
            if nt < 20:
                why.append("본 도면 글자 부족")
            if ov > 0.2:
                why.append("겹침")
            log.append({"insert": s, "rect": tuple(round(v, 1) for v in r), "border": kind[s], "native_texts": nt,
                        "overlap": round(ov, 3), "added": not why, "why": why})
            if not why:
                add.append(r)
                names.add(nm)
    return add, names, log, True


def _separate_floor_titles(sheet, border, inside):
    """여러 장에 저마다 층 제목이 있고 바깥 표제란에는 도면명이 없으면 본 도면의 장을 유지한다."""
    if len(inside) < 2:
        return False
    groups = [[] for _ in inside]
    outside = []
    for t in sheet.texts_in(*border):
        if not (TITLE_KW.search(t.text) or TITLE_LABEL.search(t.text)):
            continue
        for r, group in zip(inside, groups):
            if r[0] <= t.cx <= r[2] and r[1] <= t.cy <= r[3]:
                group.append(t)
                break
        else:
            outside.append(t)
    sub = Sheet(source=sheet.source, index=0, width=sheet.width, height=sheet.height, texts=outside)
    if TITLE_KW.search(_title_from_label(sub)):
        return False
    floors = set()
    for bounds, texts in zip(inside, groups):
        sub.bounds, sub.texts = bounds, texts
        fl = tuple(floors_from_title(_guess_title_kw(sub)))
        if fl:
            floors.add(fl)
    return len(floors) > 1


_SCHED_ROW_NAMES = {"형태", "형태및치수", "명칭", "부속철물", "규격", "위치", "프레임", "유리", "부호", "수량"}


def _lone_plan_detail(sheet, border, box):
    """네모 하나가 그 자체로 '…평면 상세도' 이고 네모 밖에 '…단면 상세도' 가 따로 있는 상세 모음 장.
    합치면 평면 상세의 제목이 표제란 이름('주출입구 상세도')에 묻혀 금속 표시를 보던 평면이 사라진다 → 앞 버전대로 둔다."""
    name = [(t, re.sub(r"\s", "", t.text or "")) for t in sheet.texts_in(*border) if len(t.text or "") <= 40]
    inside = [s for t, s in name if box[0] <= t.cx <= box[2] and box[1] <= t.cy <= box[3]]
    outside = [s for t, s in name if not (box[0] <= t.cx <= box[2] and box[1] <= t.cy <= box[3])]
    rows_ = [{s for s in side if s in _SCHED_ROW_NAMES} for side in (inside, outside)]
    # v67 (x_m): '부호·규격', '위치·수량' 은 상세도에도 흔하다 → 일람표에만 쓰는 행 이름이 하나는 있어야 한다
    if any(len(r_) >= 2 and r_ & {"형태", "형태및치수", "명칭", "부속철물", "프레임"} for r_ in rows_):
        return False      # 네모 안이나 밖에 일람표의 행 이름이 있으면 이 예외를 쓰지 않는다(표가 도곽 밖으로 떨어지지 않게)
    return any(re.search(r"평면상세도$", s) for s in inside) and any(re.search(r"단면상세도$", s) for s in outside)


def _form_over_boxes(sheet, det, frames, th):
    """v67 (a1): 본 도면 선으로 잡은 '도곽'이 사실은 양식 외부참조 테두리 안의 그림 둘레 네모일 때 그 양식 테두리를 도곽으로 쓴다.
    (W현장 창호안내도: 한 장에 층 그림 네 개가 저마다 네모 안에 있고 표제란·테두리는 외부참조 X-FORM)
    양식 테두리 = 표제란 라벨이 그 삽입 자신에서 나온 외부참조 삽입의 A판 사각형 가운데 그 라벨을 품은 가장 큰 것(_xref_form_only_frames 와 같은 뜻).
    바꾸는 조건(모두): 테두리 안에 완전히 든 본 도면 도곽이 있고 · 그 도곽들 어디에도 표제란 라벨(본 도면·외부참조 모두)이 없고 ·
    하나하나가 테두리 면적의 절반 이하이고 · 테두리가 다른 도곽과 걸치지 않고 · 테두리 안에 본 도면 글자가 20개 이상.
    안쪽 제목들이 서로 다른 층을 가리키고 바깥 표제란에서 도면명을 못 읽으면 합치지 않는다.
    반환: (새 도곽 목록, 바꾼 기록 [(테두리, 뺀 네모 수)])"""
    rsrc = getattr(sheet, "rect_src", None)
    if rsrc is None or len(rsrc) != len(sheet.rects) or not frames:
        return frames, []

    def ok(r):
        w, h = r[2] - r[0], r[3] - r[1]
        return w > 0 and h > 0 and 1.25 <= max(w, h) / min(w, h) <= 1.65 and min(w, h) >= th * 40
    all_labs = [t for t in sheet.texts if TITLE_LABEL.search(t.text) and len(t.text) <= 40]
    labs = {}
    for t in all_labs:
        s = getattr(t, "xref_src", None)
        if s:
            labs.setdefault(s, []).append(t)
    borders = []
    for s, ls in labs.items():
        cands = [tuple(r) for r, q in zip(sheet.rects, rsrc) if q == s and ok(r)
                 and any(r[0] <= t.cx <= r[2] and r[1] <= t.cy <= r[3] for t in ls)]
        if cands:
            borders.append(max(cands, key=_area))
    out, done = [tuple(f) for f in frames], []
    for B in sorted(set(borders), key=lambda r: (_area(r), r[1], r[0])):     # 겹겹이면 안쪽(작은) 양식 테두리부터
        inside = [f for f in out if f != B and _contains(B, f, th * 0.1)]
        if not inside or any(f == B for f in out):
            continue
        if any(_area(f) > PICTURE_BOX_MAX * _area(B) for f in inside):
            continue
        if any(f[0] <= t.cx <= f[2] and f[1] <= t.cy <= f[3] for f in inside for t in all_labs):
            continue
        if any(f not in inside and (_covered_by(f, B) > 0.02 or _covered_by(B, f) > 0.02) for f in out):
            continue
        if _text_count(det, B) < 20:
            continue
        if _separate_floor_titles(sheet, B, inside):
            continue
        if len(inside) == 1 and _lone_plan_detail(sheet, B, inside[0]):
            continue
        out = [f for f in out if f not in inside] + [B]
        done.append((B, len(inside)))
    if not done:
        return frames, []
    return sorted(out, key=_frame_sort_key(th)), done


EDGE_TOL_DEFAULT = 1e-6    # v67 (a): 도곽 폭의 백만분의 일 이하로 벗어난 일람표 바깥 괘선(edge_parse 가 판독이 같을 때만 받음)
EDGE_TOL_REL = EDGE_TOL_DEFAULT  # 도면장.도곽경계여유 기본 켬. 끄면 0 (v66)


def _edge_segs(seg, sk, r, e):
    """도곽 r 안의 선(왼쪽 끝 순으로 정렬된 seg, 그 열쇠 sk). 테두리 바깥으로 e 이하 벗어난 선까지 받는다."""
    lo, hi = bisect_left(sk, r[0] - e), bisect_right(sk, r[2] + e)
    return [s for s in seg[lo:hi] if max(s[0], s[2]) <= r[2] + e and
            r[1] - e <= min(s[1], s[3]) and max(s[1], s[3]) <= r[3] + e]


def edge_parse(f, parse, log=print):
    """일람표 장 f 를 읽는다. 테두리에 걸친 선(edge_segs)이 있으면 넣은 것과 안 넣은 것을 사본으로 읽어 보고,
    부호·폭·높이·개수·사양 글·위치·프레임·양식·조각·띠·유리·철물이 모두 같을 때만 그 선을 받는다. 하나라도 다르면 앞 버전의 선으로 읽는다.
    칸 상자(region·tag_box)가 달라진 것은 받되 몇 부호인지 적는다."""
    more, f.edge_segs = getattr(f, "edge_segs", None), None
    if more:
        try:
            a, b = copy.copy(f), copy.copy(f)
            for s_ in (a, b):      # 읽는 쪽이 목록을 고쳐도 원본과 서로에게 번지지 않게
                for k, v in list(vars(s_).items()):
                    if isinstance(v, list):
                        setattr(s_, k, list(v))
            b.segments = list(more)
            fields = ("spec_text", "location", "frame", "layout", "stepped", "vbands", "glass", "hardware")
            key = lambda got: sorted(repr((it.code, it.width, it.height, it.qty) + tuple(getattr(it, k, None) for k in fields))
                                     for it in got)
            num = lambda v: v and [q if q is None else float(q) for q in v]      # 값만 견준다(같은 값이 다른 숫자 꼴로 담긴 것은 바뀐 것이 아니다)
            box = lambda got: {it.code: (num(getattr(it, "region", None)), num(getattr(it, "tag_box", None))) for it in got}
            ga = parse(a)
            ka, ba = key(ga), box(ga)
            gb = parse(b) if ka else []
            if ka and ka == key(gb):
                f.segments = more
                n = sum(1 for c, v in box(gb).items() if ba.get(c) != v)
                if n:
                    log(f"  도곽 테두리에 걸친 선을 넣어 읽음({getattr(f, 'title', '')}): 판독 값은 같고 칸 상자가 바뀐 부호 {n}개")
        except Exception:
            pass
    return parse(f)


class FrameList(list):
    """도곽 목록 (+ method: 도곽을 어떻게 나눴는지)"""
    method = ""


def split_frames(sheet):
    # 외부참조(xref)로 합쳐 들어온 선·사각형은 도곽 찾기에서 뺀다 (배경 도면의 자기 도곽이 겹쳐 들어오므로).
    # 글자·선 내용물은 그대로 쓴다.
    det = sheet
    nn = getattr(sheet, "native_n_segs", None)
    if nn is not None and nn < len(sheet.segments):
        det = Sheet(source=sheet.source, index=sheet.index, width=sheet.width, height=sheet.height,
                    texts=[t for t in sheet.texts if not getattr(t, "xref", False)], segments=sheet.segments[:nn])
        det.bounds = sheet.bounds
        det.rects = getattr(sheet, "native_rects", [])
        det.dims = getattr(sheet, "dims", [])
    frames = find_frames(det)
    sheet.frame_method = getattr(det, "frame_method", "") if det is not sheet else getattr(sheet, "frame_method", "")
    n_pb = len(getattr(det, "_picture_boxes", ()) or ())
    if PICTURE_BOX_FIX and det is not sheet and frames:
        # v67 (a1): 양식 외부참조 테두리 안의 그림 둘레 네모를 도곽으로 잡았으면 양식 테두리로 바꾼다
        try:
            hs_ = sorted(t.size for t in det.texts if t.size > 0)
            frames, done_ = _form_over_boxes(sheet, det, frames, hs_[len(hs_) // 2] if hs_ else 1)
            if done_:
                n_pb += sum(n for _, n in done_)
                sheet.form_over_boxes = done_
        except Exception as ex:
            sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + f"그림 둘레 네모 확인 실패(앞 버전대로 둠): {type(ex).__name__}"
    # v68 b1: 양식 테두리 안의 일람표 칸 네모는 도곽이 아니다(takeoff/form_grid.py)
    if FORM_GRID and det is not sheet and frames:
        try:
            from . import form_grid
            hs_ = sorted(t.size for t in det.texts if t.size > 0)
            frames, cut_, got_ = form_grid.apply(sheet, det, frames, hs_[len(hs_) // 2] if hs_ else 1)
            if got_:
                sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + \
                    f"일람표 칸 네모 {cut_}개는 도곽이 아니라고 보고 양식 테두리 {got_}장을 도곽으로 씀"
        except Exception as ex:
            sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + f"일람표 칸 네모 확인 실패(앞 버전대로 둠): {type(ex).__name__}"
    if n_pb:
        sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + \
            f"그림 둘레 네모 {n_pb}개는 도곽이 아니라고 보고 표제란이 딸린 바깥 테두리를 도곽으로 씀"
    # v37: 본 도면 도곽이 2장 이상이고, 같은 크기의 양식 외부참조가 다른 자리에도 놓여 있으면 그 자리도 도곽으로 더한다(_xref_form_frames).
    # 1장일 때는 아래의 제목 글자 추정이 먼저 돌도록 손대지 않는다.
    if XREF_FORM_FRAMES and det is not sheet and len(frames) >= 2:
        try:
            hs_ = sorted(t.size for t in det.texts if t.size > 0)
            th_ = hs_[len(hs_) // 2] if hs_ else 1
            add_, known_, log_ = _xref_form_frames(sheet, det, frames, th_)
            sheet.xref_form_log = log_
            if add_:
                frames = sorted(list(frames) + add_, key=_frame_sort_key(th_))
                note_ = f"본 도면 도곽 {len(frames) - len(add_)}장 + 같은 양식 외부참조 도곽 {len(add_)}장을 더함" + \
                        ("" if known_ else " (양식 출처 미확인)")
                sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + note_
                sheet.xref_form_frames = [tuple(r) for r in add_]
        except Exception as ex:
            sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + \
                f"외부참조 양식 도곽 보충 실패(확인 필요): {type(ex).__name__}"
    one_big = len(frames) == 1 and _text_count(det, frames[0]) >= 0.6 * max(len(det.texts), 1)
    if len(frames) <= 1 and not one_big:        # 도곽 하나가 글자 대부분을 품고 있으면 그게 진짜 도곽(한 장에 그림 여럿) → 그대로 둔다
        alt = frames_from_titles(det)
        if len(alt) > len(frames):
            frames = alt
            sheet.frame_method = "표제란 글자 위치로 추정"
        else:
            alt = frames_from_title_texts(det)
            if len(alt) > len(frames):
                frames = alt
                sheet.frame_method = "도곽 선·표제란이 없어(외부참조?) 도면명 글자 간격으로 도곽 추정"
                from . import frames_v70
                if frames_v70.GAP_FRAMES:
                    try:
                        gap_ = frames_v70.gap_frames(det, frames, TITLE_KW)
                        if gap_:
                            sheet.frame_method += f" / 추정한 도곽이 장 사이 빈틈을 가로질러, 빈틈으로 나눠 {len(gap_)}장으로 잡음"
                            frames = gap_
                    except Exception as ex:
                        sheet.frame_method += f" / 빈틈 도곽 확인 실패(앞 버전대로 둠): {type(ex).__name__}"
    # v38: 그래도 도곽이 0장이면, 표제란 라벨을 가진 양식 외부참조 삽입의 테두리로 도곽을 잡는다(_xref_form_only_frames).
    # 1장 이상 잡힌 파일은 건드리지 않는다.
    if XREF_FORM_ONLY and det is not sheet and not frames:
        try:
            hs_ = sorted(t.size for t in det.texts if t.size > 0)
            th_ = hs_[len(hs_) // 2] if hs_ else 1
            add_, names_, log_, known_ = _xref_form_only_frames(sheet, det, frames, th_)
            sheet.xref_form_only_log = log_
            if not known_:
                sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") +                     "도곽 0장: 외부참조 출처 기록 없음(양식 도곽 찾기 못 함, 확인 필요)"
            elif add_:
                frames = sorted(add_, key=_frame_sort_key(th_))
                note_ = f"도곽 테두리가 본 도면에 없어 양식 외부참조({', '.join(sorted(names_))}) 테두리로 도곽 {len(add_)}장을 잡음"
                sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + note_
                sheet.xref_form_only_frames = [tuple(r) for r in add_]
        except Exception as ex:
            sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") +                 f"양식 외부참조 도곽 찾기 실패(확인 필요): {type(ex).__name__}"
    # v70: 번호만 다른 도면명의 형제 도곽(takeoff/frames_v70.py)
    from . import frames_v70
    if frames_v70.SIBLING and len(frames) >= 2:
        try:
            sib_ = frames_v70.sibling_frames(det, frames, TITLE_KW)
            if sib_:
                hs_ = sorted(t.size for t in det.texts if t.size > 0)
                sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + f"번호만 다른 도면명의 형제 도곽을 맞춤({len(frames)} → {len(sib_)}장)"
                frames = sorted(sib_, key=_frame_sort_key(hs_[len(hs_) // 2] if hs_ else 1))
        except Exception as ex:
            sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + f"형제 도곽 확인 실패(앞 버전대로 둠): {type(ex).__name__}"
    if frames_v70.TITLE_BLOCK:               # v70: 테두리 없이 표만 있고 번호 붙은 도면명이 도곽 밖에 남은 파일
        try:
            blk_ = frames_v70.title_blocks(det, frames)
            if blk_:
                sheet.title_block_frames = det.title_block_frames
                hs_ = sorted(t.size for t in det.texts if t.size > 0)
                sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + f"테두리가 없어 번호 붙은 도면명 옆의 표를 도곽으로 잡음({len(frames)} → {len(blk_)}장)"
                frames = sorted(blk_, key=_frame_sort_key(hs_[len(hs_) // 2] if hs_ else 1))
        except Exception as ex:
            sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + f"도면명 옆 표 확인 실패(앞 버전대로 둠): {type(ex).__name__}"
    xs = sorted(range(len(sheet.texts)), key=lambda i: sheet.texts[i].cx)
    xk = [sheet.texts[i].cx for i in xs]
    seg = sorted(sheet.segments, key=lambda s: min(s[0], s[2]))
    sk = [min(s[0], s[2]) for s in seg]
    out = []
    # 금속 옆길(layered): 도곽이 정해진 뒤 원본 시트에서 중심 위치로 배분한다. 어느 도곽에도 안 드는 것(모형공간 한쪽의 xref 원본)은 버린다.
    lay_all = getattr(sheet, "layered", None) or []
    lay_c = []
    for q in lay_all:
        try:
            lay_c.append((_lay_center(q), q))
        except Exception:
            pass
    for n, r in enumerate(frames, 1):
        lo, hi = bisect_left(xk, r[0]), bisect_right(xk, r[2])
        texts = [sheet.texts[i] for i in xs[lo:hi] if r[1] <= sheet.texts[i].cy <= r[3]]
        lo, hi = bisect_left(sk, r[0]), bisect_right(sk, r[2])
        segs = [s for s in seg[lo:hi] if max(s[0], s[2]) <= r[2] and
                r[1] <= min(s[1], s[3]) and max(s[1], s[3]) <= r[3]]
        more = _edge_segs(seg, sk, r, EDGE_TOL_REL * (r[2] - r[0])) if EDGE_TOL_REL else segs      # v67 (a): 테두리 위에 놓여 소수점 오차로 빠진 선까지
        sub = Sheet(source=sheet.source, index=n, width=r[2] - r[0], height=r[3] - r[1],
                    texts=texts, segments=segs)
        sub.bounds = r
        sub.edge_segs = more if len(more) > len(segs) else None      # 바로 쓰지 않는다: 일람표를 읽을 때 edge_parse 가 판독이 같은지 보고 정한다
        sub.circles = getattr(sheet, "circles", ())
        sub.arcs = [q for q in getattr(sheet, "arcs", None) or () if r[0] <= q[0] <= r[2] and r[1] <= q[1] <= r[3]]
        sub.rects = [q for q in getattr(sheet, "rects", []) if _contains(r, q)]
        sub.dims = [d for d in getattr(sheet, "dims", []) if r[0] <= d["tx"] <= r[2] and r[1] <= d["ty"] <= r[3]]
        sub.clips = [c for c in getattr(sheet, "clips", []) if r[0] <= (c["screen"][0] + c["screen"][2]) / 2 <= r[2]
                     and r[1] <= (c["screen"][1] + c["screen"][3]) / 2 <= r[3]]
        sub.layered = [q for (cx, cy), q in lay_c if r[0] <= cx <= r[2] and r[1] <= cy <= r[3]]
        sub.title = guess_title(sub)
        out.append(sub)
    # 제목이 없는 도곽: 표제란 띠가 도곽 사각형 바깥(오른쪽/아래)에 붙은 양식 → 바깥 띠의 글자에서 제목을 찾는다
    for sub in out:
        if sub.title:
            continue
        x0, y0, x1, y1 = sub.bounds
        W, H = x1 - x0, y1 - y0
        others = [o.bounds for o in out if o is not sub]
        strip = [t for t in sheet.texts
                 if ((x1 <= t.cx <= x1 + W * 0.3 and y0 - H * 0.1 <= t.cy <= y1 + H * 0.1) or
                     (x0 - W * 0.1 <= t.cx <= x1 + W * 0.1 and (y1 <= t.cy <= y1 + H * 0.25 or y0 - H * 0.25 <= t.cy <= y0)))
                 and not any(b[0] <= t.cx <= b[2] and b[1] <= t.cy <= b[3] for b in others)]
        if strip:
            tmp = Sheet(source=sheet.source, index=sub.index, width=W, height=H, texts=strip, segments=[])
            tmp.bounds = sub.bounds
            t = _title_from_label(tmp)
            if t:
                sub.title = t
                sub.title_outside = True
    # v27: 도곽 안 키워드 글자로 정한 제목이 칸 안의 단면 표시 기호 글자('주단면도2', 높이가 도곽 글자 중앙값보다 작음)이면
    # 바깥 띠(표제란)에서 제목을 찾아, 하나로 정해질 때만 바꾼다 (R현장확대평면도 '-1' 도곽). 다른 경우는 그대로 둔다.
    if SMALL_SYMBOL_TITLE_FIX:
        for sub in out:
            try:
                nt = _outside_title_for_symbol(sheet, sub, out)
            except Exception:
                nt = None
            if nt:
                sub.title_symbol_text = sub.title
                sub.title = nt
                sub.title_outside = True
    # v70: 글자를 띄어 적은 도면명('창 호 일 람 표') — 제목을 못 정한 도곽만(takeoff/frames_v70.py)
    from . import frames_v70
    if frames_v70.SPACED_TITLE:
        for sub in out:
            if not sub.title:
                try:
                    sub.title = frames_v70.spaced_title(sub, TITLE_KW)
                except Exception as ex:
                    sheet.frame_method = (sheet.frame_method + " / " if sheet.frame_method else "") + f"띄어 쓴 제목 확인 실패(앞 버전대로 둠): {type(ex).__name__}"
                    break
    out = FrameList(out)
    out.method = getattr(sheet, "frame_method", "")
    return out


ELEV_KW = re.compile(r"(정면도|배면도|좌측면도|우측면도|측면도|입면도)")
SCHED_LABELS = re.compile(r"^(형\s*태|위\s*치|프\s*레\s*임|부\s*호|부속\s*철물|철\s*물|유\s*리|재료\s*및\s*(유리|종류)|"
                          r"마감\s*및\s*유리|문\s*/\s*유리|위치\s*및\s*(수량|개소)|개소\s*및\s*위치|수\s*량|규\s*격|명\s*칭|"
                          r"문틀\s*/\s*마감|문틀\s*및\s*창틀|유\s*리\s*,\s*마\s*감|명칭\s*및\s*위치\s*/\s*개소|개\s*구\s*부|명칭\s*,\s*위치|마\s*감|부\s*속|비\s*고|재\s*질|재\s*료|치\s*수|창호\s*(종류|명)|종\s*류)$")
EXCLUDE_PLAN = re.compile(r"(구조|배관|전등|전기|설비|배치도|단열|피난|배연|방화구획|조경|주차|오.?우수|천장|천정|가설|비계|산출|구적|기초)")


def classify(sub, tag_types=None):
    if getattr(sub, "detail_grid", False) and (getattr(sub, "sched_rules", None) or {}).get("상세도규격괘선", False):
        return "schedule"
    t = re.sub(r"\s", "", sub.title)
    labels = sum(1 for x in sub.texts if SCHED_LABELS.match(x.text.strip()))
    n_shape = sum(1 for x in sub.texts if re.sub(r"\s", "", x.text) in ("형태", "형태및치수"))
    if not t and n_shape and (getattr(sub, "sched_rules", None) or {}).get("내용일람표"):      # v70: 제목 없는 장은 행 이름을 띄어 적거나('부 속 철 물') '후레임' 이라 적어도 행 이름으로 센다
        kinds = {w for x in sub.texts for w in [re.sub(r"\s", "", x.text).replace("후레임", "프레임")] if SCHED_LABELS.match(w)}
        labels = max(labels, len(kinds))      # 이렇게 더 세는 것은 종류 수로만(단면 지시선 '후레임' 여러 개를 행 이름 여럿으로 보지 않는다)
    if ("일람표" in t and ("창호" in t or re.search(r"^(문|창|도어|DOOR|WINDOW|셔터|샷시|그릴|갤러리)|문\(DOOR\)|창\(WINDOW\)", t, re.I))
            and not re.search(r"하드웨어|철물|HARDWARE|유리|마감|재료", t, re.I)) or ("일람표" not in t and "평면" not in t and "단면" not in t and
                                          ((labels >= 6 and n_shape >= 2) or (not t and labels >= 4 and n_shape >= 1))):
        return "schedule"
    if re.search(r"창호도|부호도", t) and "평면" not in t and not floors_from_title(t) and labels >= 3:
        return "schedule"          # '창호도-1'/'창호 부호도-2'(표제란 오기) : 층 이름 없이 일람표 행 라벨(명칭·위치·부속철물…)이 있으면 창호 일람표
    if "창호" in t and "상세도" in t and "평면" not in t and labels >= 4 and (getattr(sub, "sched_rules", None) or {}).get("상세도제목창호도") \
            and not floors_from_title(t) and not re.search(r"안내도|배치도|키플랜|KEY", t, re.I) \
            and {"형태", "명칭", "부속철물"} <= {re.sub(r"\s", "", x.text or "") for x in sub.texts}:
        return "schedule"          # v67 x: 장 안의 작은 상세도 이름을 도면명으로 잡은 창호도(U현장 '창 호 도 - 6' → '시스템창호 상세도'). 표의 행 이름이 다 있다
    if "창호" in t and re.search(r"평면|창호도|부호도|안내도|배치도|키플랜|KEY", t, re.I):
        return "tagplan"           # 창호평면도 / 창호 안내도(층별 키플랜) : 부호 태그가 찍힌 평면
    if "평면도" in t and not EXCLUDE_PLAN.search(t):
        return "plan"
    if "목록" not in t and (ELEV_KW.search(t) or (not TITLE_KW.search(t) and
                                                 any(ELEV_KW.search(x.text) and len(x.text) < 12 for x in sub.texts))):
        return "elevation"
    return "other"


def _gap_cut(segments, lo, hi, y0, y1, n=400):
    """x가 lo~hi, y가 y0~y1 인 띠에서 선분이 없는 가장 넓은 빈 구간의 중앙 x.
    두 도면을 함께 가로지르는 긴 선(테두리·그리드선·치수선)은 무시한다. 빈 구간이 없으면 None."""
    step = (hi - lo) / n
    if step <= 0:
        return None
    cov = [False] * n
    for a, b, c, d in segments:
        sx0, sx1 = min(a, c), max(a, c)
        if sx1 < lo or sx0 > hi or sx1 - sx0 > (hi - lo) * 0.3:
            continue
        if not (y0 <= min(b, d) and max(b, d) <= y1):
            continue
        i0, i1 = max(0, int((sx0 - lo) / step)), min(n - 1, int((sx1 - lo) / step))
        for i in range(i0, i1 + 1):
            cov[i] = True
    best, i = (0, None), 0
    while i < n:
        if cov[i]:
            i += 1
            continue
        j = i
        while j < n and not cov[j]:
            j += 1
        if j - i > best[0]:
            best = (j - i, (i + j) / 2)
        i = j
    return lo + best[1] * step if best[1] is not None else None


SIDE_TITLES = False       # v70: rules.json '도면장'.'높이다른소제목'(sheets67.configure 가 켠다)


def _side_by_side(sheet, subs, rows, h, y0):
    """소제목 줄 rows(위→아래) 가운데, 줄 사이로 가로로 자르면 그림이 잘리는데 소제목들 사이에는 선이 없는 세로 틈이 있는 이웃 두 줄을 한 줄로 본다
    (옆으로 나란한 두 평면도의 제목 높이만 다른 장). 돌려주는 값: 줄 묶음 [[줄, …], …]"""
    groups = [[r] for r in rows]
    n = 0
    while n + 1 < len(groups):
        a, b = groups[n], groups[n + 1]
        cut, low = a[-1] + h * 1.5, b[-1] + h * 1.5
        top = groups[n - 1][-1] + h * 1.5 if n else y0
        ts = sorted([t for t in subs if any(abs(t.cy - r) <= h * 4 for r in a + b)], key=lambda t: t.cx)
        # 아랫줄 제목 밑까지 뻗는 선(테두리·표제란)은 그림이 아니다
        crossed = sum(1 for s in sheet.segments if min(s[1], s[3]) < cut - h * 1.5 and cut + h * 1.5 < max(s[1], s[3]) <= low and min(s[1], s[3]) >= top)
        if crossed >= 4 and all(q.cx - p.cx > h * 8 and _gap_cut(sheet.segments, p.cx, q.cx, top, low) is not None for p, q in zip(ts, ts[1:])):
            groups[n:n + 2] = [a + b]
        else:
            n += 1
    return groups


def split_by_subtitles(sheet, want):
    """한 도곽 안에 여러 도면(예: 층별 창호평면도 4개)이 있을 때 소제목으로 나눈다.
    want(text) -> bool 로 소제목을 고르고, 소제목은 각 그림 '아래'에 있다고 본다.
    가로 경계는 이웃 소제목 사이에서 선이 없는 가장 넓은 틈(도면 사이 여백)으로 잡는다
    (소제목이 그림 가운데가 아니라 왼쪽에 붙어 있어도 옆 도면을 침범하지 않도록).
    반환: [(소제목, Sheet)] / 소제목이 1개 이하이면 []."""
    subs = [t for t in sheet.texts if want(t.text) and t.angle == 0]
    if len(subs) < 2:
        return []
    big = max(t.size for t in subs)
    subs = [t for t in subs if t.size >= big * 0.8]          # 가장 큰 소제목 크기만(범례 글자 제외)
    x0, y0, x1, y1 = sheet.bounds
    h = big

    def cluster(vals, tol):
        out = []
        for v in sorted(vals):
            if out and v - out[-1][-1] <= tol:
                out[-1].append(v)
            else:
                out.append([v])
        return [sum(c) / len(c) for c in out]
    rows = cluster([t.cy for t in subs], h * 4)
    sets = _side_by_side(sheet, subs, rows, h, y0) if SIDE_TITLES else [[r] for r in rows]
    ycut = [y0] + [r[-1] + h * 1.5 for r in sets]            # 소제목 바로 아래까지가 그 그림
    out = []
    for ri, rys in enumerate(sets):
        ts = sorted([t for t in subs if any(abs(t.cy - ry) <= h * 4 for ry in rys)], key=lambda t: t.cx)
        by0, by1 = ycut[ri], ycut[ri + 1]
        xcut = [x0]
        for a, b in zip(ts, ts[1:]):
            g = _gap_cut(sheet.segments, a.cx, b.cx, by0, by1)
            xcut.append(g if g is not None else (a.cx + b.cx) / 2)
        xcut.append(x1)
        for ci, t in enumerate(ts):
            bx0, bx1 = xcut[ci], xcut[ci + 1]
            sub = Sheet(source=sheet.source, index=sheet.index, width=bx1 - bx0, height=by1 - by0,
                        texts=[u for u in sheet.texts if bx0 <= u.cx <= bx1 and by0 <= u.cy <= by1],
                        segments=[s for s in sheet.segments if bx0 <= min(s[0], s[2]) and max(s[0], s[2]) <= bx1
                                  and by0 <= min(s[1], s[3]) and max(s[1], s[3]) <= by1])
            sub.bounds = (bx0, by0, bx1, by1)
            sub.tag_rules = getattr(sheet, "tag_rules", {})
            sub.circles = getattr(sheet, "circles", ())
            sub.arcs = getattr(sheet, "arcs", ())
            sub.rects = getattr(sheet, "rects", ())
            sub.layered = []
            for q in getattr(sheet, "layered", None) or []:
                try:
                    cx, cy = _lay_center(q)
                except Exception:
                    continue
                if bx0 <= cx <= bx1 and by0 <= cy <= by1:
                    sub.layered.append(q)
            sub.title = t.text
            sub.parent_title = sheet.title
            sub.file = getattr(sheet, "file", "")
            out.append((t.text, sub))
    return out
