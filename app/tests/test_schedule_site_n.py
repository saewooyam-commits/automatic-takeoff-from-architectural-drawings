"""v33 N현장 일람표 고침 단위 검사 (도면 없이 작은 합성 입력).
실행: python\\python.exe app\\tests\\test_schedule_site_n.py  (pytest 로도 돈다)

① REF_IN_FIG  : 그림 칸 속 참조 부호(AW-9 칸 안의 '3/SSD' 두 개)를 일람표 줄에서 빼고 줄 간격을 다시 계산
② QTY_ROW_FILL: '위치및 개소' 행 한 칸에서 머리 부호 하나와 남은 'N개소' 하나가 서로 대응할 때만 개수를 채움
③ SHOWN_DIM   : 덮어쓰지 않은 치수는 도면에 보이는 숫자(측정 999.66 → '1000')로 더함
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from takeoff import schedule2 as s2
from takeoff.cells import Lines
from takeoff.model import Sheet, Text

H = 200.0          # 글자 높이


def tag(num, typ, x, y):
    """번호(위) + 종류(아래) 태그 글자 두 개. (x, y) = 번호 글자 왼쪽 위."""
    return [Text(x, y, x + 200, y + H, num), Text(x - 50, y + 300, x + 350, y + 300 + H, typ)]


def hl(y, x0=0, x1=20000):
    return (x0, y, x1, y)


def vl(x, y0, y1):
    return (x, y0, x, y1)


def table(ref_x=4900, extra_texts=(), owner_num="9"):
    """두 단(머리 줄 + 그림 칸 + 개소 행 + 철물 행)짜리 일람표. 첫 단 AW-9 그림 칸 안에 SSD-3 참조 표시 두 개."""
    texts = []
    texts += tag(owner_num, "AW", 2400, 100) + tag("10", "AW", 11400, 100)
    texts += tag("3", "SSD", ref_x + 100, 2000) + tag("3", "SSD", ref_x + 100, 5300)
    texts += [Text(200, 6050, 1800, 6250, "위치및 개소"), Text(9700, 6050, 10300, 6250, "1개소"), Text(18700, 6050, 19300, 6250, "3개소"),
              Text(200, 6350, 1800, 6550, "부속 철물")]
    texts += tag("11", "AW", 2400, 6700) + tag("12", "AW", 11400, 6700)
    texts += [Text(200, 12650, 1800, 12850, "위치및 개소"), Text(9700, 12650, 10300, 12850, "1개소"), Text(18700, 12650, 19300, 12850, "2개소"),
              Text(200, 12950, 1800, 13150, "부속 철물")]
    texts += list(extra_texts)
    segs = [hl(y) for y in (0, 700, 6000, 6300, 6600, 7300, 12600, 12900, 13200)]
    segs += [vl(x, 0, 13200) for x in (0, 2000, 11000, 20000)]
    sh = Sheet(source="합성", index=1, width=20000, height=13200, texts=texts, segments=segs, title="창호 일람표-3")
    sh.bounds = (0, 0, 20000, 13200)
    sh.dims = []
    return sh


def items_by_code(items):
    out = {}
    for it in items:
        out.setdefault(it.code, []).append(it)
    return out


# ---------- ① 그림 칸 속 참조 부호 ----------

def test_ref_tags_removed_and_qty_read():
    got = items_by_code(s2.parse_tag_schedule(table()))
    assert "SSD-3" not in got, "그림 칸 속 참조 부호가 일람표 줄로 남음"
    assert [it.qty for it in got["AW-9"]] == [1.0]
    assert [it.qty for it in got["AW-10"]] == [3.0]
    assert [it.qty for it in got["AW-11"]] == [1.0]
    assert [it.qty for it in got["AW-12"]] == [2.0]
    assert any("그림 속 참조 표시" in n for n in got["AW-9"][0].notes)


def test_ref_tags_kept_when_flag_off():
    s2.REF_IN_FIG = False
    try:
        got = items_by_code(s2.parse_tag_schedule(table()))
        assert "SSD-3" in got           # v32 동작: 참조 부호가 줄로 잡힘
    finally:
        s2.REF_IN_FIG = True


def test_ref_tag_kept_when_column_aligned_with_owner():
    # 칸 안 부호가 주인과 같은 가로 자리: 행 괘선이 빠진 다음 줄 머리 부호일 수 있다 → 빼지 않음
    got = items_by_code(s2.parse_tag_schedule(table(ref_x=2300)))
    assert "SSD-3" in got


def test_ref_tag_kept_when_own_qty_text():
    # 칸 안 부호 바로 옆에 개수 글: 자기 개소일 수 있다 → 빼지 않음
    got = items_by_code(s2.parse_tag_schedule(table(extra_texts=[Text(5600, 2350, 6200, 2550, "2개소")])))
    assert "SSD-3" in got


def test_ref_tag_kept_when_pair_names_it():
    # 'N개소 (3/SSD)' 처럼 그 부호의 개소가 따로 적혀 있으면 독립 항목 → 빼지 않음
    got = items_by_code(s2.parse_tag_schedule(table(extra_texts=[Text(12000, 12650, 14000, 12850, "2개소 (3/SSD)")])))
    assert "SSD-3" in got


def test_grouped_owner_not_used():
    # 묶음 태그('9,13') 칸 안의 부호는 개별 그림 태그일 수 있다 → 빼지 않음
    got = items_by_code(s2.parse_tag_schedule(table(owner_num="9,13")))
    assert "SSD-3" in got


def test_related_code():
    assert s2._related_code("AW-2", "AW-2-1")
    assert s2._related_code("FSD-07", "FSD-07a")
    assert not s2._related_code("AW-9", "SSD-3")
    assert not s2._related_code("AW-9", "AW-10")


# ---------- ② 개소 행 칸 ----------

class _It:
    def __init__(self, code, box, qty=None):
        self.code, self.tag_box, self.qty, self.notes = code, box, qty, []


def qty_case(right_wall=False, short_next=False, two_heads=False, label="위치및 개소"):
    """머리 줄(y 0~700) 아래 개소 행(6000~6300). 왼쪽 벽 x=11000, 오른쪽 벽은 없음(right_wall=False)."""
    texts = tag("5", "AW", 2400, 100) + tag("6", "AW", 11400, 100)
    if two_heads:
        texts += tag("7", "AW", 15400, 100)
    q = Text(18700, 6050, 19300, 6250, "2개소")
    texts += [Text(200, 6050, 1800, 6250, label), Text(9700, 6050, 10300, 6250, "1개소"), q]
    segs = [hl(y) for y in (0, 700, 6000, 6300)] + [hl(6600, 0, 19500 if short_next else 20000)]
    segs += [vl(x, 0, 6600) for x in (0, 2000, 11000)] + ([vl(20000, 0, 6600)] if right_wall else [])
    sh = Sheet(source="합성", index=1, width=20000, height=6600, texts=texts, segments=segs)
    tags = s2.find_tags(sh)
    lines = Lines(segs, tol=H * 0.15)
    items = [_It(t[0], (min(t[3].x0, t[4].x0), t[4].y0, max(t[3].x1, t[4].x1), t[3].y1)) for t in tags]
    used = {id(t) for t in texts if t.text == "1개소"}            # AW-5 가 이미 쓴 글
    return sh, tags, items, lines, used, q


def _qty(items, code):
    return next(it.qty for it in items if it.code == code)


def test_qty_fill_open_right_cell():
    sh, tags, items, lines, used, q = qty_case()
    s2._qty_row_fill(sh, tags, items, lines, H, used)
    assert _qty(items, "AW-6") == 2.0
    assert _qty(items, "AW-5") is None          # 이미 쓴 '1개소' 는 다시 쓰지 않는다
    assert id(q) in used


def test_qty_fill_closed_cell():
    sh, tags, items, lines, used, _ = qty_case(right_wall=True)
    s2._qty_row_fill(sh, tags, items, lines, H, used)
    assert _qty(items, "AW-6") == 2.0


def test_qty_not_filled_when_next_row_rule_ends_elsewhere():
    # 오른쪽이 열린 칸: 바로 아래 행 괘선의 오른쪽 끝이 다르면 표의 오른쪽 끝인지 모름 → 비움
    sh, tags, items, lines, used, _ = qty_case(short_next=True)
    s2._qty_row_fill(sh, tags, items, lines, H, used)
    assert _qty(items, "AW-6") is None


def test_qty_not_filled_when_two_heads():
    sh, tags, items, lines, used, _ = qty_case(two_heads=True)
    s2._qty_row_fill(sh, tags, items, lines, H, used)
    assert _qty(items, "AW-6") is None and _qty(items, "AW-7") is None


def test_qty_not_filled_when_text_already_used():
    # 공동 개수·P4 쌍 줄처럼 이미 쓰인(건너뛴) 글은 가져오지 않는다
    sh, tags, items, lines, used, q = qty_case()
    used.add(id(q))
    s2._qty_row_fill(sh, tags, items, lines, H, used)
    assert _qty(items, "AW-6") is None


def test_qty_not_filled_without_qty_row_label():
    sh, tags, items, lines, used, _ = qty_case(label="비고")
    s2._qty_row_fill(sh, tags, items, lines, H, used)
    assert _qty(items, "AW-6") is None


def test_qty_not_filled_when_item_has_qty_or_joint():
    sh, tags, items, lines, used, _ = qty_case()
    for it in items:
        if it.code == "AW-6":
            it.qty_joint = ["AW-6", "AW-6-1"]
    s2._qty_row_fill(sh, tags, items, lines, H, used)
    assert _qty(items, "AW-6") is None


# ---------- ③ 보이는 치수 ----------

def _dim(a, b, val, disp):
    return {"o": "h", "val": val, "span": (a, b), "tx": (a + b) / 2, "ty": -500, "px": (a + b) / 2, "py": 0, "disp": disp}


def test_shown_dims_sum():
    dims = [_dim(0, 999.66, 999.66, 1000.0), _dim(999.66, 1999.32, 999.66, 1000.0)]
    w, _, notes = s2.size_from_dims(dims, True)
    assert w == 2000, w
    assert any("이어진 가로 치수 합 2000" in n for n in notes)


def test_shown_dims_off_or_missing():
    dims = [_dim(0, 999.66, 999.66, None), _dim(999.66, 1999.32, 999.66, None)]
    assert s2.size_from_dims(dims, True)[0] == 1999          # 보이는 숫자를 못 읽으면 측정값 그대로
    dims = [_dim(0, 999.66, 999.66, 1000.0), _dim(999.66, 1999.32, 999.66, 1000.0)]
    s2.SHOWN_DIM = False
    try:
        assert s2.size_from_dims(dims, True)[0] == 1999
    finally:
        s2.SHOWN_DIM = True


def test_shown_dims_exact_total_keeps_measured():
    """R현장2021 AW-12: 10,300 | 350+1,100+…+683.333×6+200 (측정 합 14,800 정확). 나눠 그린 '683'×6 을 더하면 14,798 이 되므로 측정값."""
    row1 = [_dim(0, 10300, 10300.0, 10300.0), _dim(10300, 14800, 4500.0, 4500.0)]
    x, row2 = 0.0, []
    for v, dp in [(10100.0, 10100.0), (200.0, 200.0), (200.0, 200.0)] + [(4100 / 6, 683.0)] * 6 + [(200.0, 200.0)]:
        d = _dim(x, x + v, v, dp)
        d["ty"] = d["py"] = -200
        row2.append(d)
        x += v
    for dims in (row2 + row1, row1 + row2, row2):
        w, _, _ = s2.size_from_dims(dims, False)
        assert w == 14800, w
    assert s2._chain_pieces(row2)[3:9] == [4100 / 6] * 6


def test_shown_dims_mixed_chain_keeps_measured():
    # 보이는 숫자를 읽은 조각과 못 읽은 조각(덮어쓴 글자 등)이 섞인 사슬은 측정값(덮어쓴 숫자 포함) 그대로
    dims = [_dim(0, 999.66, 999.66, 1000.0), _dim(999.66, 1999.32, 999.66, None)]
    assert s2.size_from_dims(dims, True)[0] == 1999


def test_dim_record_reads_rendered_text():
    """ezdxf 로 만든 실제 치수: 치수 블록에 그려진 글자로 보이는 숫자를 읽는다."""
    import ezdxf
    from takeoff import dxf_source as ds
    doc = ezdxf.new("R2010", setup=True)
    msp = doc.modelspace()
    out = []
    for over, expect_val, expect_disp in (({"dimdec": 0}, 999.66, 1000.0),          # 소수 없이 표시 → 1000
                                           ({"dimdec": 2, "dimdsep": 46}, 999.66, 999.66),   # 소수 둘째 자리 표시 → 999.66
                                           ({"dimdec": 0, "dimlfac": 2.0}, 999.66, None)):   # 배율 표시(1999) 는 측정값의 반올림이 아님 → 쓰지 않음
        dm = msp.add_linear_dim(base=(0, 500), p1=(0, 0), p2=(999.66, 0), dimstyle="Standard", override=over)
        dm.render()
        rec = []
        ds._dim_record(dm.dimension, rec)
        assert len(rec) == 1
        assert abs(rec[0]["val"] - expect_val) < 1e-6
        out.append(rec[0]["disp"])
        assert (rec[0]["disp"] is None) == (expect_disp is None) and (expect_disp is None or abs(rec[0]["disp"] - expect_disp) < 1e-6), (over, rec[0])
    # 글자를 덮어쓴 치수('<>' 아님)는 보이는 숫자를 따로 두지 않는다(기존 덮어쓰기 해석 그대로)
    dm = msp.add_linear_dim(base=(0, 500), p1=(0, 0), p2=(999.66, 0), dimstyle="Standard", text="1,050", override={"dimdec": 0})
    dm.render()
    rec = []
    ds._dim_record(dm.dimension, rec)
    assert rec[0]["val"] == 1050.0 and rec[0]["disp"] is None


if __name__ == "__main__":
    n = 0
    for k, f in sorted(globals().items()):
        if k.startswith("test_") and callable(f):
            f()
            n += 1
            print("ok", k)
    print(f"{n}개 통과")
