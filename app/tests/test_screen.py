"""v34 방충망 1단계 단위 검사. 실행: python\\python.exe app\\tests\\test_screen.py  (pytest 로도 돈다)

- dxf_source: MULTILEADER 글은 일반 texts 에 들어가지 않고 MLEADERS(방충망 탐색 전용)에만 모인다. 블록 안 것은 삽입마다 옮겨진다.
- screen.code_cells: 부속 철물 행의 부호 칸을 schedule2._hw_row 로 읽어 '있음 / 제외·불가 문구 / 글 없음 / 판독 불가' 를 가르고,
  한 칸을 같이 쓰는 부호를 잇는다.
- screen.screen_evidence: 공통 주기 묶기(출처 장 수), BIRD SCREEN 빼기, SCREEN 단서, 미발견 줄.
- (도면이 있으면) Q현장 창호상세도-3 의 MULTILEADER '롤방충망' 한 건.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from takeoff import dxf_source as ds
from takeoff.metal import screen as sc


class _T:
    def __init__(self, text, x0, y0, x1, y1, size=100.0):
        self.text, self.x0, self.y0, self.x1, self.y1, self.size, self.angle = text, x0, y0, x1, y1, size, 0
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2


class _S:
    def __init__(self, texts, segs, index=1, title="창호일람표-1", file="a.dxf", source="a.dxf", bounds=(0, 0, 20000, 10000)):
        self.texts, self.segments = list(texts), list(segs)
        self.index, self.title, self.file, self.source, self.bounds = index, title, file, source, bounds


class _It:
    def __init__(self, code, sheet, tag_box, region=None, layout="above"):
        self.code, self.region_sheet, self.tag_box, self.region, self.layout = code, sheet, tag_box, region, layout
        self.sheet = "일람표"


def _table(cells, label="부속 철물", extra_texts=(), title="창호일람표-1", index=1):
    """칸 폭 2000 의 표: 1행 = 부호 줄(y 0~400), 2행 = 부속 철물 행(y 400~1000). 왼쪽 행 이름 칸 x 0~1000.
    cells: [(부호들, 칸 글)] — 부호가 둘이면 한 칸(폭 4000)을 같이 쓴다."""
    segs, texts, items = [], [], []
    x = 1000
    xs = [0, 1000]
    for codes, _ in cells:
        x += 2000 * len(codes)
        xs.append(x)
    for y in (0, 400, 1000):
        segs.append((0, y, x, y))
    for xv in xs:
        segs.append((xv, 0, xv, 1000))
    sh = _S([], segs, index=index, title=title)
    sh.texts = texts                     # 아래에서 채우는 목록을 그대로 쓴다
    if label:
        texts.append(_T(label, 100, 650, 900, 750))
    cx0 = 1000
    for codes, txt in cells:
        for k, c in enumerate(codes):
            bx = cx0 + 2000 * k
            # 부호 태그(번호 위·종류 아래 두 줄): tag_box = (x0, y0, x1, y1)
            tb = (bx + 800, 100, bx + 1200, 300)
            texts.append(_T(c, tb[0], tb[1], tb[2], tb[3]))
            items.append(_It(c, sh, tb, region=(bx, -3000, bx + 2000, 0)))
        if txt:
            w = 2000 * len(codes)
            texts.append(_T(txt, cx0 + 100, 650, cx0 + w - 100, 750))
        cx0 += 2000 * len(codes)
    texts.extend(extra_texts)
    return sh, items


def test_code_cells_states():
    sh, items = _table([(["AW-1"], "부속철물일체, 개구부 방충망 설치"), (["AW-2"], "부속철물일체"),
                        (["AWD-4"], "방충망설치 2. 방충망 최대높이 3000 초과로 취부불가"), (["CAW-1", "CAW-2"], "부속철물일체, 개구부 방충망 설치")])
    got = {r["code"]: r for r in sc.code_cells(items)}
    assert got["AW-1"]["status"] == sc.ST_YES and got["AW-1"]["text"] == "부속철물일체, 개구부 방충망 설치"
    assert got["AW-2"]["status"] == sc.ST_NO and got["AW-2"]["text"] == "부속철물일체"
    assert got["AWD-4"]["status"] == sc.ST_YES_NEG
    assert got["CAW-1"]["status"] == sc.ST_YES and got["CAW-1"]["peers"] == ["CAW-2"] and got["CAW-2"]["peers"] == ["CAW-1"]
    assert got["AW-1"]["peers"] == []


def test_split_cell_without_divider():
    """G현장식: 반 장(괘선 x 1000~5000)에 부호 둘이 괘선 없이 나란하고, 부호 글자는 자기 칸 왼쪽 끝. 칸을 부호 글자 자리로 나눈다.
    v35: 칸 나누기는 schedule2._hw_resolve(HW_SPLIT) 로 옮겼다(test_hw_split.py). 여기서는 스위치를 끈 v34 동작(screen._split_by_tags)만 본다."""
    from takeoff import schedule2 as S2
    old = S2.HW_SPLIT
    S2.HW_SPLIT = False
    try:
        _split_cell_v34()
    finally:
        S2.HW_SPLIT = old


def _split_cell_v34():
    segs = [(0, y, 5000, y) for y in (0, 400, 1000)] + [(x, 0, x, 1000) for x in (0, 1000, 5000)]
    texts = [_T("부속철물", 100, 650, 900, 750), _T("AWD", 1050, 100, 1300, 300), _T("AW", 3050, 100, 3300, 300),
             _T("하드웨어 리스트 참조", 1400, 650, 2600, 750), _T("하드웨어 리스트 참조 및 방충망설치", 3400, 650, 4800, 750)]
    sh = _S(texts, segs)
    items = [_It("AWD-1", sh, (1050, 100, 1300, 300)), _It("AW-1", sh, (3050, 100, 3300, 300))]
    got = {r["code"]: r for r in sc.code_cells(items)}
    assert got["AWD-1"]["status"] == sc.ST_NO and got["AWD-1"]["text"] == "하드웨어 리스트 참조", got["AWD-1"]
    assert got["AW-1"]["status"] == sc.ST_YES and got["AW-1"]["text"] == "하드웨어 리스트 참조 및 방충망설치"
    assert got["AW-1"]["peers"] == [] and "나눠 읽음" in got["AW-1"]["why"]


def test_code_cells_no_label_is_unreadable():
    sh, items = _table([(["AW-1"], "방충망 설치")], label=None)
    r = sc.code_cells(items)[0]
    assert r["status"] == sc.ST_FAIL and "행 이름 없음" in r["why"]


def test_evidence_cell_note_clue_bird():
    note1 = _T("외부에 면한 개폐창문은 방충망 설치.", 15000, 5000, 19000, 5100)
    bird = _T("모든 그릴 후면에는 BIRD SCREEN 설치할 것.", 15000, 5300, 19000, 5400)
    lead = _T("방충망 (전창에 적용)", 1500, -1500, 2500, -1400)            # AW-1 그림 칸 안
    sh, items = _table([(["AW-1"], "부속철물일체, 개구부 방충망 설치"), (["AW-2"], "부속철물일체")], extra_texts=[note1, bird, lead])
    note2 = _T("외부에 면한 개폐창문은 방충망 설치.", 15000, 5000, 19000, 5100)
    sh2, items2 = _table([(["AW-3"], "부속철물일체")], extra_texts=[note2], title="창호일람표-2", index=2)
    det = _S([_T("ROLL SCREEN", 100, 100, 900, 200), _T("롤방충망", 100, 300, 900, 400), _T("롤방충망", 100, 500, 900, 600)], [],
             index=3, title="창호상세도-1")
    frames = [sh, sh2, det]
    res = sc.screen_evidence(frames, items + items2, {"schedule": [sh, sh2]})
    kinds = [r["종류"] for r in res["rows"]]
    assert res["n_evidence"] == 4, res["rows"]
    assert kinds.count(sc.KIND_CELL) == 1 and kinds.count(sc.KIND_FIG) == 1 and kinds.count(sc.KIND_NOTE) == 1 and kinds.count(sc.KIND_DETAIL) == 1
    cell = next(r for r in res["rows"] if r["종류"] == sc.KIND_CELL)
    assert cell["부호"] == "AW-1"
    note = next(r for r in res["rows"] if r["종류"] == sc.KIND_NOTE)
    assert note["출처"] == "2장" and note["부호"] == "" and note["원문"] == "외부에 면한 개폐창문은 방충망 설치."
    fig = next(r for r in res["rows"] if r["종류"] == sc.KIND_FIG)
    assert fig["부호"] == "" and fig["원문"] == "방충망 (전창에 적용)"
    detr = next(r for r in res["rows"] if r["종류"] == sc.KIND_DETAIL)
    assert detr["출처"] == "2곳"
    assert any(r["종류"] == sc.CLUE_TEXT and r["원문"] == "ROLL SCREEN" for r in res["rows"])
    assert not any("BIRD" in (r["원문"] or "") for r in res["rows"])
    assert "BIRD SCREEN 1곳" in res["scope"]
    assert res["counts"] == {"근거": 4, "있음": 1, "없음": 2, "불가": 0}
    mr = res["metal_row"]
    assert mr[0] == "방충망" and mr[3] is None and mr[4] is None and "수량은 세는 방법 확인 뒤" in mr[7]


def test_not_found_row():
    sh, items = _table([(["AW-1"], "부속철물일체")])
    res = sc.screen_evidence([sh], items, {"schedule": [sh]})
    assert res["n_evidence"] == 0 and res["codes"] is None
    assert res["rows"][0]["종류"] == sc.NOT_FOUND and res["rows"][0]["원문"] == sc.NOT_FOUND_TEXT
    assert "미발견" in res["metal_row"][7] and res["metal_row"][4] is None


def _mleader(layout, text, ins, tip):
    from ezdxf.math import Vec2
    from ezdxf.render import mleader
    ml = layout.add_multileader_mtext("Standard")
    ml.set_content(text)
    ml.add_leader_line(mleader.ConnectionSide.left, [Vec2(tip)])
    ml.build(insert=Vec2(ins))


def test_dxf_source_multileader_side_list():
    import ezdxf
    doc = ezdxf.new("R2018")
    doc.layers.add("PJ방충망")
    msp = doc.modelspace()
    msp.add_text("일반 글", dxfattribs={"height": 100, "insert": (0, 0)})
    _mleader(msp, "롤방충망", (1000, 1000), (500, 500))
    blk = doc.blocks.new("상세")
    _mleader(blk, "방충망", (100, 100), (0, 0))
    msp.add_blockref("상세", (5000, 0))
    msp.add_blockref("상세", (9000, 0))
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.dxf")
        doc.saveas(p)
        old_dirs = ds.XREF_DIRS
        ds.XREF_DIRS = []
        try:
            sh = ds.load_dxf(p)
        finally:
            ds.XREF_DIRS = old_dirs
        texts = [t.text for t in sh.texts]
        assert texts == ["일반 글"], texts                          # MULTILEADER 글은 일반 texts 에 없다
        ml = ds.MLEADERS[sh.source]
        got = sorted((m["text"], round(m["x"]), round(m["y"])) for m in ml)
        assert [g[0] for g in got] == ["롤방충망", "방충망", "방충망"], got
        xs = sorted(g[1] for g in got if g[0] == "방충망")
        assert abs(xs[0] - 5100) < 50 and abs(xs[1] - 9100) < 50, got     # 블록 안 것은 삽입마다 옮겨짐
        roll = next(m for m in ml if m["text"] == "롤방충망")
        assert roll["ends"] and abs(roll["ends"][0][0] - 500) < 1 and abs(roll["ends"][0][1] + 500) < 1   # 화면좌표(y 뒤집힘)
        assert "PJ방충망" in ds.SCREEN_INFO[sh.source]["layers"]
        assert ds.SCREEN_INFO[sh.source]["ml_fail"] == 0


BG_DETAIL = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                         "work", "조사_집수정", "dxf_cache", "Q현장_d30edb8f", "A30-031_033 창호상세도.dxf")


def test_site_q_detail_roll_screen_multileader():
    """Q현장 창호상세도-3: MULTILEADER '롤방충망' 한 건 (변환 캐시가 있을 때만). 일반 texts 에는 없다."""
    if not os.path.exists(BG_DETAIL):
        print("  (건너뜀: Q현장 변환 DXF 없음)")
        return
    old_dirs = ds.XREF_DIRS
    ds.XREF_DIRS = []
    try:
        sh = ds.load_dxf(BG_DETAIL)
    finally:
        ds.XREF_DIRS = old_dirs
    hits = [m for m in ds.MLEADERS[sh.source] if "방충망" in m["text"]]
    assert [m["text"] for m in hits] == ["롤방충망"], hits
    assert not any("방충망" in (t.text or "") for t in sh.texts)
    assert set(ds.SCREEN_INFO[sh.source]["layers"]) >= {"PJ방충망", "방충망"}


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            n += 1
            print("ok", k)
    print(f"모두 통과 ({n}개)")
