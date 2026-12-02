"""금속 ④⑤ 근거(2026-11-30) 단위 검사. 실행: python\\python.exe app\\tests\\test_evidence.py  (pytest 로도 돈다)

- dxf_metal.keyword_inventory: 같은 도곽 안 겹쳐 쓴 같은 글은 한 번(원문·방향·크기·자리 일치). 크기·원문이 다르거나 다른 도곽이면 따로.
  피난사다리는 '옥상·점검 사다리' 에서 빠지고 '피난사다리 표기(공종 미확정)' 줄로 간다.
- evidence.ladder_mail_evidence: 평면 지시 자리, 같은 층 다른 도곽은 '같은 자리일 수 있음', 일반 주기·상세 제목은 개소로 세지 않음,
  나뉘어 쓰인 '우편물'+'수취함', 상세도 '2 개소'·'세대수 : 124세대' 명시값, 미발견 줄.
- evidence.smoke_evidence: 그림 칸 안 '배연창' 글, 범례가 있을 때만 단독 '배', 범례 없는 '배' 는 뜻 미확정, 해당층 주기와 창호 층 비교.
- evidence.rail_evidence: 파라펫링·법규 문장 빼기, 콘크리트 명시, 단순 파라펫 재질 미상.
- evidence.owner_map: 포개진 도곽에 같은 글 개체가 두 번 들어오면 작은 도곽 것으로 한 번.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from takeoff.metal import dxf_metal as dm
from takeoff.metal import evidence as ev
from takeoff import dxf_source as ds


class _T:
    def __init__(self, text, x, y, size=100.0, angle=0):
        w = size * max(len(text), 1)
        self.text, self.size, self.angle = text, size, angle
        self.x0, self.y0, self.x1, self.y1 = x - w / 2, y - size / 2, x + w / 2, y + size / 2
        self.cx, self.cy = x, y


class _F:
    def __init__(self, texts, index=1, title="1층 평면도", file="a.dxf", bounds=(0, 0, 100000, 60000), segs=()):
        self.texts, self.segments = list(texts), list(segs)
        self.index, self.title, self.file, self.source, self.bounds = index, title, file, file, bounds


class _PC:
    def __init__(self, plan_frames=(), positions=None):
        self.plan_frames = list(plan_frames)
        self.positions = positions or {}
        self.unread_files = []


class _It:
    def __init__(self, code, sheet, region, tag_box, qty, qbf=None, location=""):
        self.code, self.region_sheet, self.region, self.tag_box, self.qty = code, sheet, region, tag_box, qty
        self.qty_by_floor = qbf or {}
        self.location, self.spec_text, self.frame = location, "", ""


def _clear_side():
    for d in (ds.MLEADERS, ds.MLEADERS_ALL, ds.SCREEN_INFO, ds.RAIL_INSERTS, ds.EVID_INFO):
        d.clear()


def test_inventory_overlap_and_evac():
    a = _T("피난사다리", 1000, 1000, 300)
    b = _T("피난사다리", 1000, 1000, 300)          # 같은 자리 같은 크기 → 하나
    c = _T("하향식피난사다리", 1000, 1500, 250)
    d = _T("점검사다리", 5000, 5000, 250)
    e = _T("우편함", 2000, 2000, 500)
    e2 = _T("우편함", 2000, 2010, 250)             # 크기가 다른 겹친 글 → 따로(기준: 크기 일치)
    f1 = _F([a, b, c, d, e, e2], index=1, title="4~17층 평면도")
    f2 = _F([_T("피난사다리", 1000, 1000, 300)], index=2, title="3층 평면도")   # 다른 도곽 → 따로
    rows = {r["항목"]: r for r in dm.keyword_inventory([(f1, tuple(range(14)), None), (f2, (1,), None)])}
    assert rows["옥상·점검 사다리"]["수량"] == 14, rows["옥상·점검 사다리"]      # 점검사다리 1 × 14층
    assert "피난사다리 글자 4개는 빼고" in rows["옥상·점검 사다리"]["근거"]
    # 피난: 도곽1 = 피난사다리(겹침 2→1) + 하향식 1 = 2 × 14, 도곽2 = 1
    assert rows["피난사다리 표기(공종 미확정)"]["수량"] == 2 * 14 + 1
    assert "원시 3, 겹친 글자 1 뺌" in rows["피난사다리 표기(공종 미확정)"]["근거"]
    assert rows["우편함"]["수량"] == 2 * 14                              # 크기가 다른 두 글은 따로


def test_ladder_mail_rows():
    _clear_side()
    p1 = _F([_T("점검사다리", 10000, 10000, 200), _T("우편물", 30000, 30000, 200), _T("수취함", 30000, 30300, 200)],
            index=1, title="지하1층 평면도")
    p2 = _F([_T("점검사다리", 10000, 10000, 200)], index=2, title="지하1층 창호평면도", file="b.dxf")
    det = _F([_T("옥탑 점검사다리 상세도", 5000, 5000, 40), _T("SIZE(H)", 7000, 5300, 35), _T("4,850", 7000, 5390, 35),
              _T("2 개소", 7300, 5390, 35), _T("사다리는 지정된 위치에 설치하여야 한다.", 9000, 9000, 20)],
             index=3, title="잡상세도-13", file="c.dxf")
    rows, summ = ev.ladder_mail_evidence([p1, p2, det], {"schedule": []}, _PC())
    lad = [r for r in rows if r["항목"].startswith("사다리")]
    assert sum(1 for r in lad if r["상태"].startswith("같은 자리일 수 있음")) == 2
    assert any(r["상태"].startswith("상세 제목") for r in lad)
    assert any(r["상태"].startswith("일반 주기") for r in lad)
    vals = {(r["원문"], r["관측 단위"]) for r in lad if r["상태"].startswith("도면 명시값")}
    assert ("2 개소", "개소") in vals and ("SIZE(H) 4,850", "mm(높이)") in vals, vals
    mail = [r for r in rows if r["항목"] == "우편함"]
    assert mail and mail[0]["원문"] == "우편물 수취함" and "나뉘어" in mail[0]["상태"]
    assert "평면 지시 자리 후보 1곳(같은 층 다른 도곽을 따로 보면 2곳)" in summ["사다리"]
    # 미발견
    rows2, summ2 = ev.ladder_mail_evidence([_F([_T("거실", 1, 1)])], {"schedule": []}, _PC())
    assert any(r["원문"] == "읽은 도면 범위에서 사다리 표기 미발견" for r in rows2)
    assert summ2["우편함"].startswith("읽은 도면 범위에서 우편함 표기 미발견")


def test_mailbox_detail_households():
    _clear_side()
    det = _F([_T("우편함 전체입면도", 5000, 9000, 80), _T("세대수 : 124세대", 4000, 7000, 80), _T("주차장 상세도", 60000, 9000, 80),
              _T("세대수 : 99세대", 60000, 7000, 80)], index=1, title="일반상세도-13")
    rows, _ = ev.ladder_mail_evidence([det], {"schedule": []}, _PC())
    v = [r for r in rows if r["상태"].startswith("도면 명시값")]
    assert [(r["관측값"], r["관측 단위"]) for r in v] == [(124, "세대")], v       # 다른 상세 제목 옆 값은 붙이지 않음


def test_smoke_schedule_and_legend():
    _clear_side()
    sh = _F([_T("배연창(유효면적 : 1.01M2)", 1500, 2000, 100),
             _T("배", 4500, 2000, 100),                              # 범례가 있는 장의 단독 '배' → AW-2
             _T("*배연창 해당층 : 3F, 5F, …, 9F", 4500, -300, 80),
             _T("10. 배 : 배연창 (2층~17층 해당)", 9000, 9000, 100)],
            index=5, title="창호일람표-1", bounds=(0, -2000, 20000, 10000))
    a = _It("AW-1", sh, (1000, 1000, 3000, 3000), (1800, 400, 2200, 800), 64, {"3F": 8, "계": 64})
    b = _It("AW-2", sh, (4000, 1000, 6000, 3000), (4800, 400, 5200, 800), 7, {"5F": 1, "7F": 1, "9F": 1, "11F": 1, "계": 7})
    rows, summ = ev.smoke_evidence([sh], {"schedule": [sh]}, [a, b], _PC())
    codes = {r["부호"] for r in rows if r["상태"].startswith("배연창 표기 부호")}
    assert codes == {"AW-1", "AW-2"}, rows
    fl = [r for r in rows if r["근거 종류"] == "일람표 해당층 주기"]
    assert fl and fl[0]["부호"] == "AW-2" and fl[0]["상태"].startswith("해당층 주기와 창호 결과의 층이 다름")
    assert "주기에만 있는 층 3F" in fl[0]["상태"] and "창호 결과에만 있는 층 11F" in fl[0]["상태"]
    one = [r for r in rows if r["부호"] == "AW-1" and r["상태"].startswith("배연창 표기 부호")][0]
    assert one["관측값"] == 64 and "배연창 수량 아님" in one["관측 단위"]
    # 범례 없는 장의 단독 '배' 는 부호에 붙이지 않는다
    sh2 = _F([_T("배", 1500, 2000, 100)], index=6, title="창호일람표-2", bounds=(0, -2000, 20000, 10000))
    c = _It("AW-3", sh2, (1000, 1000, 3000, 3000), (1800, 400, 2200, 800), 3)
    rows2, _ = ev.smoke_evidence([sh2], {"schedule": [sh2]}, [c], _PC())
    assert not any(r["상태"].startswith("배연창 표기 부호") for r in rows2)
    assert any(r["상태"].startswith("배 표기 발견·뜻 미확정") for r in rows2)


def test_smoke_plan_match():
    _clear_side()
    pf = _F([_T("배", 1000, 1000, 270), _T("배연창", 2800, 1000, 270),          # 범례 짝
             _T("배", 30000, 30000, 270)], index=13, title="지상 2 층 평면도", bounds=(0, 0, 100000, 100000))
    sh = _F([_T("(배연창)", 1500, 2000, 100)], index=5, title="창호일람표", bounds=(200000, 0, 220000, 10000))
    sh.texts[0].cx += 200000
    a = _It("ACW-5", sh, (201000, 1000, 203000, 3000), (201800, 400, 202200, 800), 2, {"2F": 2, "계": 2})
    pc = _PC([(pf, ("2F", "3F"), None)], {"ACW-5": [(13, 0.3005, 0.3005)], "WD-1": [(13, 0.9, 0.9)]})
    rows, summ = ev.smoke_evidence([pf, sh], {"schedule": [sh]}, [a], pc)
    pl = [r for r in rows if r["근거 종류"] == "평면 대조"]
    assert pl and pl[0]["관측값"] == 2 and pl[0]["상태"].startswith("평면 기호로 대조된 창"), rows


def test_rail_classes():
    _clear_side()
    f = _F([_T("노출콘크리트파라펫 (H:1200)", 1000, 1000), _T("파라펫", 3000, 3000), _T("파라펫링", 5000, 5000),
            _T("유리난간(H1200)", 7000, 7000), _T("유리난간(H1200)", 7000, 7000),
            _T("난간의 높이는 1.2m 이상으로 하여야 한다(건축법 시행령)", 9000, 9000), _T("계단 난간상세도", 11000, 11000)],
           index=1, title="단면도")
    rows, summ = ev.rail_evidence([f], {"schedule": []}, _PC())
    by = {r["원문"]: r for r in rows}
    assert "명시된 콘크리트 부분" in by["노출콘크리트파라펫 (H:1200)"]["상태"]
    assert "재질 미상(파라펫)" in by["파라펫"]["상태"]
    assert "파라펫링" not in by and not any("법" in k for k in by)
    assert by["유리난간(H1200)"]["관측값"] == 1                    # 겹쳐 쓴 같은 글은 한 번
    assert by["계단 난간상세도"]["근거 종류"] == "상세 제목"
    assert "법규 문장 1" in summ and "파라펫 부속" in summ


def test_rail_block_inserts():
    _clear_side()
    f = _F([], index=1, title="정면도", file="e.dxf")
    ds.RAIL_INSERTS["e.dxf"] = [{"name": "대피난간", "x": 100, "y": 100, "layer": "0", "chain": (), "handle": "1"},
                                {"name": "대피난간", "x": 900, "y": 100, "layer": "0", "chain": (), "handle": "2"}]
    ds.EVID_INFO["e.dxf"] = {"rail_block_defs": ["대피난간", "안쓰는난간"]}
    rows, _ = ev.rail_evidence([f], {"schedule": []}, _PC())
    ins = [r for r in rows if r["근거 종류"] == "블록 삽입"]
    assert ins and ins[0]["관측값"] == 2 and ins[0]["관측 단위"] == "블록 삽입"
    assert any(r["근거 종류"].startswith("블록 정의만") and r["원문"] == "안쓰는난간" for r in rows)
    _clear_side()


def test_owner_map_overlapping_frames():
    t = _T("배연창", 500, 500)
    big = _F([t], index=1, title="대지 종, 횡 단면도", bounds=(0, 0, 100000, 100000))
    small = _F([t], index=2, title="2층 평면도", bounds=(0, 0, 1000, 1000))
    own = ev.owner_map([big, small])
    assert own[id(t)] is small


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            n += 1
            print("ok", k)
    print(f"{n}개 통과")
