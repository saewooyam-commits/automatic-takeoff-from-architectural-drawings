"""v32 집수정 기하 단위 검사. 실행: python\\python.exe app\\tests\\test_sump.py  (pytest 로도 돈다)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from takeoff.metal import floor_metal as fm


def sq(x0, y0, w, h=None):
    h = w if h is None else h
    return [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]


def ring(poly):
    return [(poly[k][0], poly[k][1], poly[(k + 1) % 4][0], poly[(k + 1) % 4][1]) for k in range(4)]


class _T:
    def __init__(self, text, x0, y0, x1, y1, size=200.0):
        self.text, self.x0, self.y0, self.x1, self.y1, self.size, self.angle = text, x0, y0, x1, y1, size, 0
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2


class _F:
    def __init__(self, segs, texts=(), index=1, title="지하1층 평면도"):
        self.segments = [q for q, _ in segs]
        self.texts = list(texts)
        self.index, self.title = index, title
        self.bounds = (-50000, -50000, 50000, 50000)
        self.dims = []


class _Ctx:
    def __init__(self, frames):
        self.info = {id(f): {"s": 1.0, "fl": ("B1",), "f": f} for f in frames}
        self._off_cache = {}
        self.boiler = set()
        self.frames = list(frames)


def test_x_marked():
    p = sq(0, 0, 1000)
    both = [(q, "A") for q in ring(p)] + [((0, 0, 1000, 1000), "A"), ((1000, 0, 0, 1000), "A")]
    assert fm._x_marked(p, both, 1.0)[0]
    one = [(q, "A") for q in ring(p)] + [((0, 0, 1000, 1000), "A")]
    assert not fm._x_marked(p, one, 1.0)[0]
    # 대각선이 맞은편 꼭짓점이 아니라 변 가운데로 가면 X표가 아니다
    wrong = [(q, "A") for q in ring(p)] + [((0, 0, 1000, 500), "A"), ((1000, 0, 0, 500), "A")]
    assert not fm._x_marked(p, wrong, 1.0)[0]


def test_seg_on_and_in_poly():
    p = sq(0, 0, 1000)
    assert abs(fm._seg_on_poly_len((0, -500, 0, 1500), p, 1.0) - 1000) < 1e-6      # 변과 같은 직선, 사각형 밖으로 뻗음 → 변 길이만
    assert fm._seg_on_poly_len((10, -500, 10, 1500), p, 1.0) == 0.0                # 10 떨어진 나란한 선 → 변 위 아님
    assert abs(fm._seg_in_poly_len((-500, 500, 1500, 500), p, 0.5) - 1001) < 1.0     # 가로지르는 선 → 사각형 폭(넓힌 만큼 +1)
    assert fm._seg_in_poly_len((-500, 2000, 1500, 2000), p, 0.5) == 0.0             # 밖


def test_chunk_sump_parts_same_layer_side():
    """Q현장 지하6층 서남: 덩어리에 남은 집수정 자신의 변(같은 레이어)은 빼고, 다른 레이어 집수정과의 겹침은 표시만."""
    f = object()
    p = sq(0, 0, 1000)
    it_same = {"layer": "AA-FLXS-FINL", "w": 1000, "l": 1000, "status": "후보"}
    edges = [(0, -1750, 0, 0), (0, 0, 0, 1000), (200, 1000, 20000, 1000)]        # 창 앞 선 + 집수정 서쪽 변 + 집수정 위 변에서 시작하는 선
    subs, flags = fm._chunk_sump_parts([(p, it_same, f)], f, "AA-FLXS-FINL", edges, 1.0)
    assert len(subs) == 1 and abs(subs[0][2] - 1800) < 1e-6 and not flags          # 서쪽 변 1000 + 위 변 위 800 (200~1000)
    it_other = {"layer": "A-FLOR-SUMP PIT", "w": 1000, "l": 1000, "status": "확정"}
    subs, flags = fm._chunk_sump_parts([(p, it_other, f)], f, "A-FLOR-MARK-TREN", [(0, -5000, 0, 5000)], 1.0)
    assert not subs and len(flags) == 1 and abs(flags[0][2] - 1000) < 2.0
    # 다른 도곽에서 옮겨 온 사각형은 같은 레이어여도 빼지 않는다
    subs, flags = fm._chunk_sump_parts([(p, it_same, object())], f, "AA-FLXS-FINL", [(0, 0, 0, 1000)], 1.0)
    assert not subs and len(flags) == 1


def test_grid_cover_one_outline():
    """R현장2021식: SUMP PIT 레이어 외곽 1,200 + COVER 레이어 격자 칸 → 외곽 하나만 확정."""
    outer = sq(0, 0, 1200)
    segs = [(q, "A-FLOR-SUMP PIT") for q in ring(outer)]
    segs += [((0, 0, 1200, 1200), "A-FLOR-SUMP PIT"), ((1200, 0, 0, 1200), "A-FLOR-SUMP PIT")]
    cov = sq(150, 150, 900)
    segs += [(q, "A-FLOR-SUMP PIT COVER") for q in ring(cov)]
    for k in range(1, 3):
        segs.append(((150 + 300 * k, 150, 150 + 300 * k, 1050), "A-FLOR-SUMP PIT COVER"))
        segs.append(((150, 150 + 300 * k, 1050, 150 + 300 * k), "A-FLOR-SUMP PIT COVER"))
    f = _F(segs)
    ctx = _Ctx([f])
    res = fm._sump_frame(ctx, f, [L for _, L in segs])
    assert len(res.items) == 1, [(it["w"], it["l"], it["layer"]) for it in res.items]
    it = res.items[0]
    assert round(it["w"]) == 1200 and round(it["l"]) == 1200 and it["status"] == "확정"


def test_candidate_near_x_box():
    """지시선 없는 글자 옆(1m 안) X표 사각형 하나 → 후보. 기둥 레이어면 못 가림."""
    p = sq(0, 0, 1000)
    segs = [(q, "AA-FLXS-FINL") for q in ring(p)] + [((0, 0, 1000, 1000), "AA-FLXS-FINL"), ((1000, 0, 0, 1000), "AA-FLXS-FINL")]
    t = _T("1000×1000×1000 집수정", 1300, 400, 3800, 600)
    f = _F(segs, [t])
    res = fm._sump_frame(_Ctx([f]), f, [L for _, L in segs])
    assert len(res.items) == 1 and res.items[0]["status"] == "후보" and res.items[0]["spec"] == "1000×1000×1000", (res.items, res.unk)
    segs2 = [(q, "COL") for q, _ in segs]
    f2 = _F(segs2, [t])
    res2 = fm._sump_frame(_Ctx([f2]), f2, [L for _, L in segs2])
    assert not res2.items and len(res2.unk) == 1


def test_leader_tip_confirms():
    """지시선(레이어 지시선) 끝이 사각형 변에 닿으면 확정, 재질 글자는 같은 글자 묶음에서."""
    p = sq(0, 0, 1000)
    segs = [(q, "O-F-KIT") for q in ring(p)] + [((0, 0, 1000, 1000), "O-F-KIT"), ((1000, 0, 0, 1000), "O-F-KIT")]
    segs += [((1000, 500, 2000, -1500), "A11-지시선"), ((2000, -1500, 3000, -1500), "A11-지시선")]
    t1 = _T("영구배수 SUMP PIT", 3050, -1600, 5500, -1400)
    t2 = _T("아연도스틸그레이팅", 3050, -1350, 5500, -1150)
    f = _F(segs, [t1, t2])
    res = fm._sump_frame(_Ctx([f]), f, [L for _, L in segs])
    assert len(res.items) == 1, (res.items, res.unk)
    it = res.items[0]
    assert it["status"] == "확정" and it["mat"] == ["아연도스틸그레이팅"]


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            n += 1
            print("통과", k)
    print(f"집수정 단위 검사 {n}개 통과")
