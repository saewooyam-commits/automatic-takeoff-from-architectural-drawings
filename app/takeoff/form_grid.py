"""v68 b1: 양식 외부참조 테두리 안의 일람표에서, 표의 칸 네모를 도곽으로 잡지 않는다.

v67 의 frames._form_over_boxes 는 네모가 테두리 안에 '완전히' 들어야 듣는다. 일람표의 칸 네모는 표가 테두리보다
조금 크게 그려져 테두리를 살짝 넘기도 하고, 그러면 칸 하나하나가 도곽이 되어 제목이 없어 버려지고 부호가 통째로 빠진다.
스위치: rules.json '도면장'.'일람표칸네모' (끄면 앞 버전과 같음).

바꾸는 조건(모두):
  · 테두리 = 표제란 라벨(도면명)이 그 삽입 자신에서 나온 외부참조 삽입의 A판 비율 닫힌 사각형 가운데 그 라벨을 품은 가장 큰 것
  · 네모 = 넓이의 97% 이상이 테두리 안에 든 본 도면 도곽. 그 가운데 크기가 같고 변을 맞대어 붙은 것이 3개 이상(표의 격자)
  · 안쪽 네모에는 표제란 라벨이 없고 테두리 면적의 절반 이하
  · 테두리가 다른 도곽과 걸치지 않고 본 도면 글자가 20개 이상
  · 한 곳에서 확인되면, 같은 이름의 양식이 놓인 다른 자리도 다른 도곽과 겹치지 않고 글자가 20개 이상일 때 도곽으로
"""
import re

from . import frames as F
from .model import Sheet

LIST_RE = re.compile(r"일람표|SCHEDULE|창호표|창호목록|창호상세|창호도|부호도|(?:DOOR|WINDOW)S?LIST", re.I)
NOT_LIST = re.compile(r"참조|참고|별도|평면도|(?:표|도)(?:를|을)?(?:반드시|꼭)?확인|^(?!.*(?:표|목록|LIST|SCHEDULE)).*층", re.I)          # '창호일람표 참조' 같은 주기, '1~3층 창호부호도' 같은 평면은 일람표 장이 아니다
GRID_MIN = 3          # 맞붙은 같은 크기 네모의 최소 수
INSIDE = 0.97         # 네모 넓이 가운데 테두리 안에 있어야 하는 몫


def _touch(a, b, tol):
    """같은 크기 네모 a, b 가 변 하나를 맞대고 있는가."""
    wa, ha = a[2] - a[0], a[3] - a[1]
    if abs(wa - (b[2] - b[0])) > tol or abs(ha - (b[3] - b[1])) > tol:
        return False
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    return (abs(dx - wa) <= tol and dy <= tol) or (abs(dy - ha) <= tol and dx <= tol)


def grid_size(boxes, tol):
    """맞붙어 이어진 같은 크기 네모 묶음 가운데 가장 큰 것의 개수."""
    left, best = list(boxes), 0
    while left:
        group = [left.pop()]
        i = 0
        while i < len(group):
            near = [b for b in left if _touch(group[i], b, tol)]
            left = [b for b in left if b not in near]
            group += near
            i += 1
        best = max(best, len(group))
    return best


def form_borders(sheet, th):
    """[(삽입, 테두리)] — 표제란 라벨이 그 삽입 자신에서 나온 외부참조 삽입의 A판 닫힌 사각형."""
    rsrc = getattr(sheet, "rect_src", None)
    if rsrc is None or len(rsrc) != len(sheet.rects):
        return []

    def ok(r):
        w, h = r[2] - r[0], r[3] - r[1]
        return w > 0 and h > 0 and 1.25 <= max(w, h) / min(w, h) <= 1.65 and min(w, h) >= th * 40
    labs = {}
    for t in sheet.texts:
        s = getattr(t, "xref_src", None)
        if s and F.TITLE_LABEL.search(t.text) and len(t.text) <= 40:
            labs.setdefault(s, []).append(t)
    out = []
    for s, ls in labs.items():
        cands = [tuple(r) for r, q in zip(sheet.rects, rsrc) if q == s and ok(r)
                 and any(r[0] <= t.cx <= r[2] and r[1] <= t.cy <= r[3] for t in ls)]
        if cands:
            out.append((s, max(cands, key=F._area)))
    return out


def apply(sheet, det, frames, th):
    """반환: (새 도곽 목록, 뺀 칸 네모 수, 더한 테두리 수). 조건이 모자라면 (frames, 0, 0)."""
    borders = form_borders(sheet, th)
    if not borders or not frames:
        return frames, 0, 0
    labs = [t for t in sheet.texts if F.TITLE_LABEL.search(t.text) and len(t.text) <= 40]
    out = [tuple(f) for f in frames]
    order = sorted(borders, key=lambda x: (F._area(x[1]), x[1][1], x[1][0]))

    def cells_in(B):
        """B 안의 네모. 큰 도곽·표제란이 든 도곽·걸친 도곽이 있으면 None(손대지 않음)."""
        inside = [f for f in out if f != B and F._covered_by(f, B) >= INSIDE]
        if any(F._area(f) > F.PICTURE_BOX_MAX * F._area(B) for f in inside):
            return None
        if any(f[0] <= t.cx <= f[2] and f[1] <= t.cy <= f[3] for f in inside for t in labs):
            return None
        if any(f not in inside and (F._covered_by(f, B) > 0.02 or F._covered_by(B, f) > 0.02) for f in out):
            return None
        return inside

    def is_list(B):
        """일람표 장인가. 한 장에 여러 층 평면을 나란히 그린 도면은 층별 도곽을 그대로 둔다."""
        words = [re.sub(r"\s", "", t.text or "") for t in sheet.texts if B[0] <= t.cx <= B[2] and B[1] <= t.cy <= B[3]]
        return any(len(w) <= 60 and LIST_RE.search(w) and not NOT_LIST.search(w) for w in words)

    names, removed, added = set(), 0, 0

    def take(s, B, inside):
        nonlocal out, removed, added
        out = [f for f in out if f not in inside] + [B]
        names.add(s[0])
        removed += len(inside)
        added += 1

    for s, B in order:
        inside = cells_in(B)
        if not inside or B in out or F._text_count(det, B) < 20:
            continue
        if grid_size(inside, max(th * 0.5, 1.0)) >= GRID_MIN and is_list(B):
            take(s, B, inside)
    for s, B in order:
        if s[0] not in names or B in out or F._text_count(det, B) < 20:
            continue
        inside = cells_in(B)
        if inside is not None and (not inside or is_list(B)):
            take(s, B, inside)
    if not added:
        return frames, 0, 0
    return sorted(out, key=F._frame_sort_key(th)), removed, added


def x_refs(sheet, tags):
    """일람표 그림의 X 표 한가운데 적은 한 덩어리 부호('SID-3') = 그 자리는 따로 있는 문이라는 참조.

    머리 부호가 아니다. 두 글자(번호/종류)로 적는 머리 부호가 같은 장에 2개 이상 있을 때만 본다.
    X 표 = 가운데가 같고 기울기 부호가 반대인 두 빗선(가로·세로 모두 글자 높이 3배 이상)의 교차점이 부호 가운데.
    반환: 뺄 태그의 id 집합."""
    if sum(1 for t in tags if t[3] is not t[4]) < 2:
        return set()
    singles = [t for t in tags if t[3] is t[4]]
    if not singles:
        return set()
    diag = []
    for s in sheet.segments:
        x0, y0, x1, y1 = s[:4]
        diag.append(((x0 + x1) / 2, (y0 + y1) / 2, abs(x1 - x0), abs(y1 - y0), (x1 - x0) * (y1 - y0) > 0))
    out = set()
    for tg in singles:
        t = tg[3]
        h = t.y1 - t.y0
        near = [d for d in diag if d[2] > h * 3 and d[3] > h * 3 and abs(d[0] - t.cx) <= h * 1.5 and abs(d[1] - t.cy) <= h * 1.5]
        if any(a[4] != b[4] and abs(a[0] - b[0]) <= h * 0.5 and abs(a[1] - b[1]) <= h * 0.5 for a in near for b in near):
            out.add(id(tg))
    return out
