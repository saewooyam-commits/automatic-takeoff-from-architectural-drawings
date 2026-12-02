"""v36 단위 검사: 일람표 그림 칸 안의 층 레벨 선(schedule2 LEVEL_LINE_EXT, _level_ext, _frame_span_ok).
실행: python\\python.exe app\\tests\\test_level_ext.py  (pytest 로도 돈다)

L현장 AW-23 을 줄여 본뜬 칸(좌표는 y 가 아래로 커짐, 글자 높이 200):
  칸 폭 x 0~10,000, 부호 줄 y -400~0, 처음 잡힌 칸 0~2,000 (y 2,000 = '지붕' 레벨 선이 칸 폭 전체를 가로지름)
  레벨 선 2,000 '지붕' / 5,000 '4층 F.L' / 8,000 '3층 F.L' / 11,000 '2층 F.L' (선마다 ▽ 삼각형), 11,500 = 속성 행 괘선(레벨 글 없음)
  창틀 x 3,000~7,000, y 2,000~10,300 (높이 8,300, 아래 700 은 창틀 없는 구간)
  치수: 폭 4,000 / 왼쪽 8,300 + 700 / 오른쪽 층 높이 사슬 3,000+3,000+2,300+700 = 9,000 (바닥~바닥, AW-23 의 11,100 에 해당)
- 레벨 선이 2개 이상 이어지고 창틀이 중간 레벨 선을 가로지르면 마지막 레벨 선(11,000)까지 늘린다. 그 아래 속성 행 괘선(11,500)은 넘지 않는다.
- 레벨 글이 칸 끝 선 하나뿐이면 늘리지 않는다.
- 늘릴 구간 안에 다른 부호 글이 있으면 늘리지 않는다.
- 창틀이 레벨 선을 가로지르지 않으면(층마다 따로 그린 창) 늘리지 않는다.
- 높이는 8,300 (창틀 양 끝에 맞는 치수). 층 높이 사슬 9,000 은 창틀 끝과 맞지 않아 고르지 않는다.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from takeoff import schedule2 as S2
from takeoff.cells import Lines


class _T:
    def __init__(self, text, x0, y0, x1, y1, angle=0):
        self.text, self.x0, self.y0, self.x1, self.y1, self.angle = text, x0, y0, x1, y1, angle
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.size = y1 - y0


class _S:
    def __init__(self, texts, segs, dims):
        self.texts, self.segments, self.dims, self.title, self.index = texts, segs, dims, "창호일람표-6", 11


H = 200.0
LEVELS = ((2000, "지붕"), (5000, "4층 F.L"), (8000, "3층 F.L"), (11000, "2층 F.L"))


def _vd(val, a, b, px):
    return {"o": "v", "val": val, "span": (a, b), "tx": px - 400, "ty": (a + b) / 2, "px": px, "py": (a + b) / 2, "disp": float(val)}


def _sheet(labels=True, other_tag_y=None, frame_cross=True):
    segs = [(0, -500, 0, 14000), (10000, -500, 10000, 14000), (0, 0, 10000, 0), (0, 11500, 10000, 11500), (0, 12000, 10000, 12000)]
    tx = []
    for y, nm in LEVELS:
        segs.append((0, y, 10000, y))                                    # 레벨 선: 칸 폭 전체, 양 벽에 닿음
        segs += [(8000, y, 7900, y - 120), (8000, y, 8100, y - 120)]     # ▽
        if labels or y == 2000:
            tx.append(_T(nm, 8300, y - 235, 8800, y - 35))
    if frame_cross:
        segs += [(3000, 2000, 3000, 10300), (7000, 2000, 7000, 10300), (5000, 2000, 5000, 10300)]
    else:                                                                # 층마다 따로 그린 창: 레벨 선에서 끊김
        for a, b in ((2000, 4500), (5000, 7500), (8000, 10300)):
            segs += [(3000, a, 3000, b), (7000, a, 7000, b)]
    segs += [(3000, 10300, 7000, 10300)]
    tx += [_T("4,000", 4700, 1300, 5300, 1500)]
    tx += [_T("FIX", 4000, 3000 + k * 3000, 4400, 3200 + k * 3000) for k in range(3)]
    tx += [_T("알루미늄고정창 및 프로젝트창", 500, 11650, 4000, 11850)]
    tt = _T("AW", 500, -200, 900, 0)
    nt = _T("23", 550, -450, 850, -250)
    tags = [("AW-23", "AW", "23", tt, nt)]
    if other_tag_y is not None:
        o_t = _T("AW", 500, other_tag_y, 900, other_tag_y + 200)
        o_n = _T("24", 550, other_tag_y - 250, 850, other_tag_y - 50)
        tx += [o_t, o_n]
        tags.append(("AW-24", "AW", "24", o_t, o_n))
    tx += [tt, nt]
    dims = [{"o": "h", "val": 4000.0, "span": (3000, 7000), "tx": 5000, "ty": 1500, "px": 5000, "py": 2000, "disp": 4000.0},
            _vd(8300, 2000, 10300, 3000), _vd(700, 10300, 11000, 3000),
            _vd(3000, 2000, 5000, 7000), _vd(3000, 5000, 8000, 7000), _vd(2300, 8000, 10300, 7000), _vd(700, 10300, 11000, 7000)]
    return _S(tx, segs, dims), tags


def _ext(sh, tags):
    lines = Lines(sh.segments, tol=H * 0.15)
    return S2._level_ext((0, 0, 10000, 2000), tags[0], tags, sh, lines, H, 14000, H * 1.5), lines


def test_extends_over_level_lines():
    sh, tags = _sheet()
    (c, note), _ = _ext(sh, tags)
    assert abs(c[3] - 11000) < 1, c                 # 마지막 레벨 선(2층 F.L)까지, 속성 행 괘선(11,500)은 넘지 않음
    assert note and "레벨 선 4개" in note and "삼각형 4개" in note, note


def test_single_level_line_not_extended():
    sh, tags = _sheet(labels=False)
    (c, note), _ = _ext(sh, tags)
    assert c == (0, 0, 10000, 2000) and note is None


def test_other_tag_inside_not_extended():
    sh, tags = _sheet(other_tag_y=6000)
    (c, note), _ = _ext(sh, tags)
    assert c == (0, 0, 10000, 2000) and note is None


def test_other_tag_at_far_edge_not_extended():
    sh, tags = _sheet(other_tag_y=11050)
    (c, note), _ = _ext(sh, tags)
    assert c == (0, 0, 10000, 2000) and note is None


def test_frame_not_crossing_not_extended():
    sh, tags = _sheet(frame_cross=False)
    (c, note), _ = _ext(sh, tags)
    assert c == (0, 0, 10000, 2000) and note is None


def test_height_is_frame_not_floor_chain():
    sh, tags = _sheet()
    lines = Lines(sh.segments, tol=H * 0.15)
    w, hgt, notes = S2.size_from_dims(sh.dims, False, lines)
    assert (w, hgt) == (4000, 8300), (w, hgt, notes)
    assert S2._frame_span_ok(lines, sh.dims, 8300)
    assert not S2._frame_span_ok(lines, sh.dims, 9000)     # 층 높이 사슬(바닥~바닥) = AW-23 의 11,100
    assert not S2._frame_span_ok(lines, sh.dims, 3000)     # 한 층 높이


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f()
            n += 1
            print("ok", k)
    print(f"{n}개 통과")
