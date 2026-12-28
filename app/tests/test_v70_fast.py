# -*- coding: utf-8 -*-
"""v70: 선이 많은 장에서 선 찾기를 빠르게 바꾼 것(cells.Lines, framesize, glass_row._Frame). 전부 훑는 셈과 답이 같아야 하고, 선이 수십만 개여도 금방 끝나야 한다"""
import copy
import random
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
from takeoff import framesize as F, glass_row as G
from takeoff.cells import Lines, column_bounds

INF = float("inf")


def v_at(L, y, a, b):
    return sorted(x for x, p, q in L.v if p - L.tol <= y <= q + L.tol and a <= x <= b)


def has_v(L, x, y):
    return any(abs(v - x) <= L.tol * 2 and p - L.tol <= y <= q + L.tol for v, p, q in L.v)


def bounds(L, t, y, a, b):
    xs = v_at(L, (t[1] + t[3]) / 2, a, b)
    left = [x for x in xs if x <= t[0] + L.tol and has_v(L, x, y)]
    right = [x for x in xs if x >= t[2] - L.tol and has_v(L, x, y)]
    return (max(left), min(right)) if left and right else None


def grid(R, n, g=1.0):
    out = []
    for _ in range(n):
        x, y, l = R.randint(0, 40) * g, R.randint(0, 40) * g, R.randint(0, 40) * g
        out.append((x, y, x + R.choice((0, 0, .1)), y + l) if R.random() < .5 else (x, y, x + l, y + R.choice((0, 0, .1))))
    return out


class Same(unittest.TestCase):
    def test_lines(self):
        R, hit = random.Random(3), 0
        for _ in range(300):
            L = Lines(grid(R, R.randint(0, 80)), R.choice((.15, .3, .5)))
            for _ in range(12):
                x, y = R.randint(0, 40), R.randint(0, 40)
                a, b = R.choice(((-INF, INF), (x, x + 9), (x + 3, x), (float("nan"), 9)))
                self.assertEqual(L.v_at(y, a, b), v_at(L, y, a, b))
                self.assertEqual(L.has_v(x + 2 * L.tol, y), has_v(L, x + 2 * L.tol, y))
                t = (x, y, x + 2, y + 1)
                self.assertEqual(column_bounds(L, t, 20, 0, 40), bounds(L, t, 20, 0, 40))
                hit += bounds(L, t, 20, 0, 40) is not None
        self.assertGreater(hit, 200)

    def test_other_list(self):
        """사본에서 선 목록을 바꾸면 바뀐 목록으로 답한다"""
        L = Lines([(1, 0, 1, 9), (5, 0, 5, 9)], .1)
        self.assertTrue(L.has_v(1, 3))
        M = copy.copy(L)
        M.v = [(3, 0, 9), (4, 0, 9)]
        self.assertEqual((M.v_at(3, 0, 9), L.v_at(3, 0, 9)), ([3, 4], [1, 5]))
        L.v.append((2, 0, 9))
        self.assertEqual(L.v_at(3, 0, 9), [1, 2, 5])

    def test_y_range(self):
        T = lambda a, b: NS(y0=a, y1=b, x0=0, x1=1)
        s = NS(texts=[T(100, 110)], segments=[(0, 100, 10, 200)])
        self.assertEqual(F._y_range(s), (100, 200))
        s.texts = [T(0, 10)]
        self.assertEqual(F._y_range(s), (0, 200))

    def test_same_box(self):
        """테두리 선을 넣어도 값이 같으면(숫자 꼴만 다름) 칸 상자가 바뀌었다고 적지 않는다"""
        import numpy as np
        from takeoff.frames import edge_parse
        for x, n in ((1.0, 0), (1.5, 1)):
            f, said = NS(segments=[1], edge_segs=[1, 2], title="표"), []
            got = lambda s, v=x: [NS(code="AW-1", width=1, height=2, qty=1, region=(np.float64(v) if len(s.segments) > 1 else 1.0, 0, 5, 5), tag_box=None)]
            edge_parse(f, got, said.append)
            self.assertEqual((len(f.segments), len(said)), (2, n))

    def test_shutter_box(self):
        """맨 위 X표 상자: 좌표가 숫자가 아닌 선이 섞여도 찾는다"""
        R = [{"box": (0, 100, 100, 200), "w": 100, "h": 100}]
        best = {"box": (0, 0, 100, 200), "w": 100, "h": 200, "grade": 2}
        s = NS(texts=[], segments=[(200, 0, 300, 100)] * 4 + [(float("nan"), 0, 10, 10), (0, 0, 100, 100), (100, 0, 0, 100)])
        self.assertEqual(F._without_box(s, best, R, 1.0)["h"], 100)
        s.segments = s.segments[:-1]
        self.assertEqual(F._without_box(s, best, R, 1.0)["h"], 200)

    def test_frame(self):
        """창틀 상자 네 변의 거리·빈 구간·지나친 길이: 전부 훑은 셈과 같다"""
        R = random.Random(5)
        whole = lambda ln, lo, hi: ln
        over = 0
        for _ in range(400):
            pts = [0, 20, 60, 1000, 1040, 1100, 1900, 1960, 2000, 2300]
            seg = []
            for _ in range(R.randint(5, 60)):
                x, a, b = R.choice(pts), *sorted(R.sample(pts, 2))
                seg.append((x, a, x, b) if R.random() < .5 else (a, x, b, x))
            L = Lines(seg, 3)
            L.v.sort()
            L.h.sort()
            a = (NS(lines=L), (0, R.choice((1000, 2000))), (R.choice((0, 60)), 2000), 1000, 2000)
            f = G._Frame(*a)
            keep, G._cut = G._cut, whole
            try:
                g = G._Frame(*a)
            finally:
                G._cut = keep
            self.assertEqual((f.off, f.gap, f.over, f.void), (g.off, g.gap, g.over, g.void))
            over += bool(f.over)
        self.assertGreater(over, 5)


class Fast(unittest.TestCase):
    def test_many_lines(self):
        """선 20만 개, 물음 2천 번: 전부 훑으면 몇 분이 걸린다"""
        L = Lines([(i % 5000, i // 50, i % 5000, i // 50 + 5) for i in range(200000)], .2)
        t = time.process_time()
        for i in range(2000):
            L.has_v(i, 9000)
            L.v_coverage(i - .4, i + .4, 0, 10)
        self.assertLess(time.process_time() - t, 8)


if __name__ == "__main__":
    unittest.main()
