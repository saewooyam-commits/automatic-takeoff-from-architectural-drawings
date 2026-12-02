"""좌우 반전 삽입 안의 좌표 시험 (v26, 산출기준과 무관한 도면 읽기 시험).

dxf_source._walk 가 블록을 virtual_entities() 로 펼쳐 읽은 선 끝점·폴리선 꼭짓점·글자 외곽·치수 글자 위치·금속 옆길(layered) 좌표가
블록 정의 × 삽입 행렬(matrix44)로 직접 계산한 자리와 같은지 본다. 경우: 일반 삽입, 한 번 반전, 두 번 중첩 반전, 회전+반전.
OCS_FIX 를 끈 것과 켠 것을 같이 돌려, 어긋남이 어느 단계(OCS→WCS)에서 생기는지 보여 준다.

사용: python app\\tests\\tools\\ocs_check.py      (틀린 것이 있으면 종료코드 1)
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

import ezdxf  # noqa: E402
from ezdxf.math import Matrix44  # noqa: E402
from takeoff import dxf_source as ds  # noqa: E402

TOL = 1e-6


def make_doc():
    doc = ezdxf.new("R2010", setup=True)
    doc.layers.add("003-트렌치")
    # 안쪽 블록: 좌우가 구별되는 모양 (오른쪽으로 긴 ㄱ자 폴리선, 왼쪽 끝 글자)
    b = doc.blocks.new("B")
    b.add_line((0, 0), (100, 0), dxfattribs={"layer": "003-트렌치"})
    b.add_lwpolyline([(10, 10), (60, 10), (60, 40)], dxfattribs={"layer": "003-트렌치"})
    b.add_lwpolyline([(0, 60), (30, 60), (30, 70), (0, 70)], close=True)          # 축과 나란한 사각형 (rects)
    b.add_text("AB", dxfattribs={"height": 10, "insert": (20, 50)})
    t2 = b.add_text("RC", dxfattribs={"height": 8, "rotation": 90})
    t2.set_placement((80, 20), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    dim = b.add_linear_dim(base=(0, -20), p1=(0, 0), p2=(100, 0))
    dim.render()
    # 바깥 블록: 안쪽 블록을 반전해 넣는다 (두 번 중첩 반전용)
    n = doc.blocks.new("N")
    n.add_blockref("B", (300, 0), dxfattribs={"xscale": -1})
    n.add_line((0, 0), (0, 50))
    return doc


CASES = [
    ("일반 삽입", "B", dict(insert=(1000, 1000))),
    ("한 번 반전", "B", dict(insert=(5000, 1000), xscale=-1)),
    ("두 번 중첩 반전", "N", dict(insert=(9000, 1000), xscale=-1)),
    ("회전+반전", "B", dict(insert=(13000, 1000), xscale=-1, rotation=30)),
    ("y 반전+축척", "B", dict(insert=(17000, 1000), yscale=-2, xscale=2)),
]


def expected(doc, name, M, out):
    """블록 정의를 직접 행렬로 펼친 기준값: 선분(화면좌표), 글자 외곽, 치수 글자 위치, 금속 레이어 꼭짓점."""
    for e in doc.blocks.get(name):
        t = e.dxftype()
        if t == "LINE":
            a, b = M.transform(e.dxf.start), M.transform(e.dxf.end)
            out["segs"].append((a[0], -a[1], b[0], -b[1]))
            if "트렌치" in e.dxf.layer:
                out["lay"].append([(a[0], -a[1]), (b[0], -b[1])])
        elif t == "LWPOLYLINE":
            o = e.ocs()
            el = e.dxf.get("elevation", 0)
            p = [M.transform(o.to_wcs((q[0], q[1], el))) for q in e.get_points("xy")]
            ring = p + [p[0]] if e.closed else p
            out["segs"] += [(a[0], -a[1], b[0], -b[1]) for a, b in zip(ring, ring[1:])]
            if "트렌치" in e.dxf.layer:
                out["lay"].append([(q[0], -q[1]) for q in p])
        elif t == "TEXT":
            s = e.dxf.text
            h = e.dxf.height
            ha, va = ds.H_ALIGN.get(e.dxf.get("halign", 0), "left"), ds.V_ALIGN.get(e.dxf.get("valign", 0), "baseline")
            p0 = e.dxf.align_point if (ha != "left" or va != "baseline") and e.dxf.hasattr("align_point") else e.dxf.insert
            w = ds._text_width(s, h) * (e.dxf.get("width", 1) or 1)
            rot = e.dxf.get("rotation", 0)
            dx = {"left": 0, "center": -w / 2, "right": -w}[ha]
            dy = {"baseline": 0, "bottom": 0, "middle": -h / 2, "top": -h}[va]
            c, sn = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            o = e.ocs()
            xs, ys = [], []
            for px, py in ((dx, dy), (dx + w, dy), (dx + w, dy + h), (dx, dy + h)):
                q = M.transform(o.to_wcs((p0[0] + px * c - py * sn, p0[1] + px * sn + py * c, 0)))
                xs.append(q[0]); ys.append(-q[1])
            out["texts"].append((s, (min(xs), min(ys), max(xs), max(ys))))
        elif t == "DIMENSION":
            tm = e.dxf.get("text_midpoint", None)
            if tm is not None:
                q = M.transform(e.ocs().to_wcs(tm))
                out["dimtx"].append((q[0], -q[1]))
        elif t == "INSERT":
            expected(doc, e.dxf.name, e.matrix44() @ M, out)


def program(doc):
    texts, segs, rects, dims, lay = [], [], [], [], []
    ds._walk(doc.modelspace(), texts, segs, 0, rects, dims, lay)
    return {"texts": [(t.text, (t.x0, t.y0, t.x1, t.y1)) for t in texts], "segs": segs,
            "dimtx": [(d["tx"], d["ty"]) for d in dims], "lay": [r["pts"] for r in lay if r["k"] == "poly"]}


def _close(a, b, tol=TOL):
    return all(abs(x - y) <= tol * max(1.0, abs(x), abs(y)) for x, y in zip(a, b))


def _seg_key(s):
    a, b = (s[0], s[1]), (s[2], s[3])
    return tuple(round(v, 4) for v in (min(a, b) + max(a, b)))


def compare(exp, got):
    bad = []
    es, gs = sorted(_seg_key(s) for s in exp["segs"]), sorted(_seg_key(s) for s in got["segs"])
    # 치수는 펼친 블록 안의 선(치수선)도 segs 로 오지 않는다(_walk 가 치수선을 도형에서 뺌) → 기준값도 치수 블록 선을 넣지 않았다
    miss = [s for s in es if not any(_close(s, g) for g in gs)]
    extra = [g for g in gs if not any(_close(s, g) for s in es)]
    if miss or extra:
        bad.append(f"선분 {len(miss)}개 다른 자리 (예: 기준 {miss[:1]} / 프로그램 {extra[:1]})")
    for s, bx in exp["texts"]:
        cand = [b for t, b in got["texts"] if t == s]
        if not any(_close(bx, b, 1e-4) for b in cand):
            bad.append(f"글자 '{s}' 외곽: 기준 {tuple(round(v, 2) for v in bx)} / 프로그램 {[tuple(round(v, 2) for v in b) for b in cand]}")
    for p in exp["dimtx"]:
        if not any(_close(p, q, 1e-4) for q in got["dimtx"]):
            bad.append(f"치수 글자 위치: 기준 {tuple(round(v, 2) for v in p)} / 프로그램 {[tuple(round(v, 2) for v in q) for q in got['dimtx']]}")
    for pts in exp["lay"]:
        if not any(len(pts) == len(q) and all(_close(a, b) for a, b in zip(pts, q)) for q in got["lay"]):
            bad.append(f"금속 옆길 꼭짓점: 기준 {[tuple(round(v, 2) for v in a) for a in pts]} / 프로그램 {[[tuple(round(v, 2) for v in a) for a in q] for q in got['lay']]}")
    return bad


def run_case(label, name, attrs, fix):
    doc = make_doc()
    ins = doc.modelspace().add_blockref(name, attrs.pop("insert"), dxfattribs=attrs)
    exp = {"segs": [], "texts": [], "dimtx": [], "lay": []}
    expected(doc, name, ins.matrix44(), exp)
    ds.OCS_FIX = fix
    got = program(doc)
    return compare(exp, got)


def main():
    old = ds.OCS_FIX
    fails = 0
    try:
        for fix in (False, True):
            print(f"== OCS_FIX = {fix}")
            for label, name, attrs in CASES:
                bad = run_case(label, name, dict(attrs), fix)
                lay_bad = [b for b in bad if b.startswith("금속")]
                print(f"  {label:10s}: " + ("맞음" if not bad else f"틀림 {len(bad)}건"))
                for b in bad:
                    print("     - " + b)
                if fix and bad:
                    fails += 1
                if not fix and lay_bad:
                    fails += 1            # 금속 옆길은 OCS_FIX 와 상관없이 맞아야 한다
    finally:
        ds.OCS_FIX = old
    print("결과:", "모두 맞음 (OCS_FIX=True, 금속 옆길은 두 경우 모두)" if not fails else f"틀린 경우 {fails}개")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
