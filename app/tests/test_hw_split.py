"""v35 단위 검사: 세로 괘선 없는 나란한 부호의 철물 칸(schedule2 HW_SPLIT)과 일람표 머리 층별 수량표(HEAD_QTY_TABLE, report.head_compare).
실행: python\\python.exe app\\tests\\test_hw_split.py  (pytest 로도 돈다)

- G현장식 반 장: 행 이름 칸과 첫 부호 사이, 두 부호 사이에 '부속 철물' 행 세로 괘선이 없다. 위 두 행(프레임·문/유리)에서 부호 → 짧은 선 → 사양 글이
  같은 배열로 반복되면 두 부호 칸을 각각 읽는다(둘 다 v34 에서는 '못찾음').
- N현장식 한 칸 부호 여럿: 부호 둘이 한 칸 안에 붙어 있고 사양 열이 하나뿐이면 나누지 않는다(공용 칸, 표시도 없음).
- 열 정렬이 어긋나면 나누지 않고 '공용 또는 경계 미확정' 표시.
- L현장식 머리 층별표: 계·층별 값을 비교 전용 it.head_qty 에 두고 it.qty 는 그대로. 합이 TOTAL 과 다르면 '표 판독 확인'.
- report.head_compare: 일람표/평면도 층별 글, 평면도 장 없는 층은 '?'.
"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from takeoff import schedule2 as S2
from takeoff.cells import Lines
from takeoff import report


class _T:
    def __init__(self, text, x0, y0, x1, y1):
        self.text, self.x0, self.y0, self.x1, self.y1, self.angle = text, x0, y0, x1, y1, 0
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.size = y1 - y0


class _S:
    def __init__(self, texts, segs, title="창호일람표-1", index=1):
        self.texts, self.segments, self.title, self.index = texts, segs, title, index


class _It:
    def __init__(self, code, tag_box, tt, hw_row=None):
        self.code, self.tag_box, self.hw_row = code, tag_box, hw_row
        self.hw_row_status = "못찾음" if hw_row is None else "찾음"
        self._hw_ctx = (tt, float("inf"))
        self.qty = None


H = 200.0


def _half(second_spec_x=3500, split_hw=True, left_line=False):
    """반 장(x 0~5000): 1행 프레임(y 0~400), 2행 문/유리(400~800), 3행 부속철물(800~1200). 행 이름 칸 x 0~1000(위 두 행에만 칸 선).
    부호 두 개: 번호(1행)·종류(2행) 글자가 x 1050 / 3050, 그 오른쪽 짧은 선(위 두 행에만) x 1400 / 3400, 사양 글 x 1500 / second_spec_x."""
    segs = [(0, y, 5000, y) for y in (0, 400, 800, 1200)] + [(0, 0, 0, 1200), (5000, 0, 5000, 1200),
                                                             (1000, 0, 1000, 1200 if left_line else 800), (1400, 0, 1400, 800), (3400, 0, 3400, 800)]
    tx = [_T("프레임", 100, 150, 700, 250), _T("문/유리", 100, 550, 700, 650), _T("부속철물", 100, 950, 900, 1050)]
    tags = []
    for code, typ, num, x in (("FSD-1", "FSD", "1", 1050), ("SD-1", "SD", "1", 3050)):
        n = _T(num, x + 100, 100, x + 200, 300)
        t = _T(typ, x, 500, x + 300, 700)
        tx += [n, t]
        tags.append((code, t, (x, 100, x + 300, 700)))
    tx += [_T("1.6 STL P 광명단위", 1500, 150, 2600, 250), _T("철제 방화문", 1500, 550, 2200, 650),
           _T("1.6 STL P 광명단위", second_spec_x, 150, second_spec_x + 1100, 250), _T("터닝도어", second_spec_x, 550, second_spec_x + 600, 650)]
    if split_hw:
        tx += [_T("하드웨어 리스트 참조", 1500, 950, 2600, 1050), _T("하드웨어 리스트 참조 및 방충망설치", 3500, 950, 4800, 1050)]
    sh = _S(tx, segs)
    lines = Lines(segs, tol=H * 0.15)
    labels = [t for t in tx if t.text == "부속철물"]
    items = []
    for code, t, tb in tags:
        hw, st = S2._hw_row(lines, sh, (None, None, None, t), labels, float("inf"), H)
        it = _It(code, tb, t, hw)
        it.hw_row_status = st
        items.append(it)
    return sh, lines, labels, items


def test_half_sheet_left_and_middle_recovered():
    sh, lines, labels, items = _half()
    assert all(it.hw_row is None for it in items)              # v34: 둘 다 왼쪽 괘선을 못 찾음
    S2._hw_resolve(items, sh, lines, labels, H)
    a, b = items
    assert a.hw_row == "하드웨어 리스트 참조" and b.hw_row == "하드웨어 리스트 참조 및 방충망설치", (a.hw_row, b.hw_row)
    assert a.hw_cell["split"] and b.hw_cell["split"] and a.hw_cell["box"][2] == b.hw_cell["box"][0]
    assert "사양 열 정렬" in a.hw_split_note and "SD-1" in a.hw_split_note


def test_merged_cell_split_when_left_line_exists():
    sh, lines, labels, items = _half(left_line=True)
    assert items[0].hw_row == items[1].hw_row == "하드웨어 리스트 참조 하드웨어 리스트 참조 및 방충망설치"   # v34: 한 칸으로 합침
    S2._hw_resolve(items, sh, lines, labels, H)
    assert [it.hw_row for it in items] == ["하드웨어 리스트 참조", "하드웨어 리스트 참조 및 방충망설치"]


def test_misaligned_columns_not_split():
    # 둘째 부호의 사양 글이 부호에서 훨씬 멀리 떨어짐(배열이 반복되지 않음) → 나누지 않고 표시
    sh, lines, labels, items = _half(second_spec_x=4200, left_line=True)
    before = [it.hw_row for it in items]
    S2._hw_resolve(items, sh, lines, labels, H)
    assert [it.hw_row for it in items] == before
    assert all("공용 또는 경계 미확정" in it.hw_split_note for it in items)


def test_shared_cell_two_tags_in_one_cell_untouched():
    """N현장식: 칸(x 1000~5000) 하나에 부호 둘(FSD-1, FSD-1-1)이 붙어 있고 사양 열은 하나."""
    segs = [(0, y, 5000, y) for y in (0, 400, 800, 1200)] + [(x, 0, x, 1200) for x in (0, 1000, 5000)]
    tx = [_T("부속철물", 100, 950, 900, 1050)]
    tags = []
    for code, x in (("FSD-1", 1050), ("FSD-1-1", 1500)):
        t = _T(code, x, 100, x + 400, 300)
        tx.append(t)
        tags.append((code, t, (x, 100, x + 400, 300)))
    tx += [_T("방화문", 2000, 550, 2600, 650), _T("STL", 2000, 150, 2600, 250), _T("방화문 여닫이문 제작일식", 2000, 950, 3500, 1050)]
    sh = _S(tx, segs)
    lines = Lines(segs, tol=H * 0.15)
    labels = [tx[0]]
    items = []
    for code, t, tb in tags:
        hw, st = S2._hw_row(lines, sh, (None, None, None, t), labels, float("inf"), H)
        it = _It(code, tb, t, hw)
        items.append(it)
    S2._hw_resolve(items, sh, lines, labels, H)
    assert [it.hw_row for it in items] == ["방화문 여닫이문 제작일식"] * 2
    assert not any(getattr(it, "hw_split_note", None) for it in items)
    assert items[0].hw_cell["box"] == items[1].hw_cell["box"] and not items[0].hw_cell["split"]


def _head_sheet(vals=("-", "2", "1", "3")):
    """머리 행 y 0~400: 부호 글자 x 1100~1400, 층별 표 x 3000~5800(열 700, 머리 글 y 50~150, 값 y 250~350), 칸 오른쪽 선 x 6000(아래로 이어짐)."""
    segs = [(0, 0, 10000, 0), (0, 400, 10000, 400), (0, 0, 0, 2000), (1000, 0, 1000, 2000), (6000, 0, 6000, 2000), (10000, 0, 10000, 2000),
            (3000, 200, 5800, 200)] + [(x, 0, x, 400) for x in (3000, 3700, 4400, 5100, 5800)]
    tx = [_T("1", 1200, 50, 1300, 150), _T("SSD", 1100, 250, 1400, 350)]
    for i, (hd, v) in enumerate(zip(("B1F", "1F", "2F", "TOTAL"), vals)):
        x = 3000 + 700 * i
        tx += [_T(hd, x + 200, 50, x + 500, 150), _T(v, x + 300, 250, x + 400, 350)]
    sh = _S(tx, segs)
    it = _It("SSD-1", (1100, 50, 1400, 350), tx[1])
    return sh, Lines(segs, tol=H * 0.15), it


def test_head_qty_table_read_compare_only():
    sh, lines, it = _head_sheet()
    S2._head_qty_table(it, sh, lines, H, [it])
    hq = it.head_qty
    assert hq["total"] == 3 and hq["floors"] == {"B1": 0, "1F": 2, "2F": 1} and hq["raw"]["B1F"] == "-"
    assert it.qty is None                                     # 비교 전용: 수량에 넣지 않음
    hc = report.head_compare(it, Counter({"1F": 3}), {"B1", "1F", "2F"})
    assert hc["diff"] and hc["fl"] == "1F: 2/3  2F: 1/0" and hc["floors"] == ["1F", "2F"]
    hc2 = report.head_compare(it, Counter({"1F": 2}), {"B1", "1F"})           # 2층 평면도 장 없음
    assert hc2["fl"] == "1F: 2/2  2F: 1/?" and not hc2["floors"]


def test_head_qty_table_sum_mismatch_is_issue():
    sh, lines, it = _head_sheet(vals=("-", "2", "1", "4"))
    S2._head_qty_table(it, sh, lines, H, [it])
    assert getattr(it, "head_qty", None) is None and "TOTAL" in it.head_qty_issue


def test_head_floor_key():
    assert [S2.head_floor_key(s) for s in ("B1F", "B2", "지하1층", "1F", "지상3층", "12층", "RF", "PH", "옥탑층", "TOTAL", "1F 홀")] == \
        ["B1", "B2", "B1", "1F", "3F", "12F", "RF", "PH", "PH", None, None]


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            n += 1
            print("ok", k)
    print(f"모두 통과 ({n}개)")
