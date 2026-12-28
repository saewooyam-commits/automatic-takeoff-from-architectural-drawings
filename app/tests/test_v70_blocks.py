# -*- coding: utf-8 -*-
"""v70: 테두리 없이 표만 있는 파일의 도곽(frames_v70.title_blocks), 결과에 없는 부호 알림(unread70)"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
from takeoff import frames_v70 as V, unread70 as U


def T(x, y, s, h=300, w=None):
    w = w or h * .7 * len(s)
    return NS(x0=x, y0=y, x1=x + w, y1=y + h, cx=x + w / 2, cy=y + h / 2, text=s, size=h)


def table(x, y, w=40000, h=28000):
    return [(x, y + h * i / 7, x + w, y + h * i / 7) for i in range(8)] + [(x + w * i / 4, y, x + w * i / 4, y + h) for i in range(5)]


class Blocks(unittest.TestCase):
    def sheet(self, names, gap=50000):
        seg, tx = [], []
        for i, n in enumerate(names):
            seg += table(i * gap, 0)
            tx += [T(i * gap + 36000, 28500, n), T(i * gap + 5000, 2000, f"AW-{i + 1}")]
        return NS(segments=seg, texts=tx)

    def test_each_title_its_table(self):
        got = V.title_blocks(self.sheet(["창호도 -1", "창호도 -2", "창호도 -3"]), [])
        self.assertEqual(len(got), 3)
        self.assertTrue(all(b[0] <= i * 50000 and b[2] >= i * 50000 + 40000 and b[3] >= 28500 for i, b in enumerate(sorted(got))))

    def test_covered_frame_replaced(self):
        """표 하나에 딱 맞는 옛 도곽(도면명이 밖)은 새 도곽으로 바뀌고, 떨어진 옛 도곽은 남는다"""
        s = self.sheet(["창호도-1", "창호도-2", "창호도-3"])
        self.assertEqual(len(V.title_blocks(s, [(50000, 0, 90000, 28000), (-90000, 0, -50000, 28000)])), 4)
        self.assertEqual(len(V.title_blocks(s, [(20000, 0, 70000, 28000)])), 3)                       # 도곽 하나가 표 둘에 걸침(두 표 안에 다 듦)

    def test_already_framed(self):
        """표마다 이미 도곽이 있으면(도면명만 밖) 그대로 둔다. AA현장에서 맞던 커튼월을 틀리게 했다"""
        s = self.sheet(["창호도-1", "창호도-2", "창호도-3"])
        self.assertIsNone(V.title_blocks(s, [(i * 50000, 0, i * 50000 + 40000, 28000) for i in range(3)]))
        self.assertIsNone(V.title_blocks(s, [(i * 50000, 0, i * 50000 + 40000, 28000) for i in range(2)]))

    def test_refuse(self):
        s = self.sheet(["창호도-1", "창호도-2"])
        self.assertIsNone(V.title_blocks(s, [(20000, 0, 200000, 100000)]))                 # 도면명이 이미 도곽 안
        self.assertIsNone(V.title_blocks(s, [(20000, -60000, 70000, 20000)]))              # 어정쩡하게 걸친 도곽
        self.assertIsNone(V.title_blocks(self.sheet(["창호도-1"]), []))                    # 하나뿐
        self.assertIsNone(V.title_blocks(self.sheet(["창호도-1", "창호도-1"]), []))        # 번호가 같음
        lst = NS(segments=table(0, 0), texts=[T(1000, 500 * i, f"창호일람표-{i}") for i in range(1, 6)])
        self.assertIsNone(V.title_blocks(lst, []))                                          # 도면 목록


    def test_groups_apart(self):
        """이미 도곽이 있는 표들과 통째로 빠진 표들이 한 파일에 있으면 빠진 것만 더한다"""
        s, u = self.sheet(["창호도-1", "창호도-2"]), self.sheet(["부호도-1", "부호도-2"])
        s.segments += [(a, b + 90000, c, d + 90000) for a, b, c, d in u.segments]
        s.texts += [T(t.x0, t.y0 + 90000, t.text) for t in u.texts]
        old = [(0, 0, 42000, 28000), (50000, 0, 92000, 28000)]
        got = V.title_blocks(s, old)
        self.assertEqual((len(got), all(r in got for r in old)), (4, True))

    def test_small_cell_and_margin(self):
        """거리가 같으면 표 안의 작은 덩어리가 아니라 표 전체. 표와 도면명 사이 여백의 옛 도곽은 지우지 않는다"""
        s = self.sheet(["창호도-1", "창호도-2"])
        self.assertTrue(all(b[3] - b[1] > 28000 for b in V.title_blocks(s, [])))
        for q in s.texts[::2]:
            q.y0, q.y1, q.cy = q.y0 + 6000, q.y1 + 6000, q.cy + 6000
        self.assertIsNone(V.title_blocks(s, [(10000, 29000, 30000, 33000)]))

    def test_tie_takes_table(self):
        keep, V._blocks = V._blocks, lambda det, least: [(x + a, 0, x + b, c) for x in (0, 50000) for a, b, c in ((2000, 38000, 28000 * .3), (0, 40000, 28000))]
        try:
            s = NS(segments=[], texts=[T(18000, -2000, "창호도-1"), T(68000, -2000, "창호도-2"), T(5000, 2000, "AW-1"), T(55000, 2000, "AW-2")])
            self.assertTrue(all(b[3] >= 28000 for b in V.title_blocks(s, [])))
        finally:
            V._blocks = keep

    def test_title_box(self):
        """도면명이 적힌 표제란 칸(부호 글 없음)은 표가 아니다. 한 장만 가까이 놓여도 장 크기를 잘못 재지 않는다(AC현장)"""
        seg, tx, old = [], [], []
        for i, x in enumerate((0, 43500, 87000, 130500, 143000)):
            seg += [(a + x, b, c + x, d) for a, b, c, d in table(37000, 0, 3800, 4000)]
            tx.append(T(x + 37500, 1500, f"창호일람표-{i + 1}", 250))
        self.assertIsNone(V.title_blocks(NS(segments=seg, texts=tx), old))

    def test_only_window_tables(self):
        """층 이름이 든 창호도(평면도)·마감표·철물표의 도면명으로는 도곽을 만들지 않는다"""
        for n in ("지상1층 창호도", "실내재료마감일람표", "창호 하드웨어 일람표", "B1F 창호도", "벽체부호도"):
            self.assertIsNone(V.title_blocks(self.sheet([n + "-1", n + "-2"]), []), n)
        for n in ("창호일람표", "금속창호도", "도어일람표", "창호 부호도", "방화문 일람표", "지하층 창호일람표"):
            self.assertEqual(len(V.title_blocks(self.sheet([n + "-1", n + "-2"]), []) or []), 2, n)

    def test_old_version_tables(self):
        """'폐기' 라고 적힌 옛 표, 이미 읽던 일람표와 같은 부호의 표는 더하지 않는다"""
        s = self.sheet(["창호도-1", "창호도-2"])
        self.assertIsNotNone(V.title_blocks(s, []))
        for w, h in (("폐기 (변경 전)", 800), ("폐 기", 300), ("참고용(폐기)", 200)):
            s = self.sheet(["창호도-1", "창호도-2"])
            s.texts.append(T(20000, -2000, w, h))
            self.assertIsNone(V.title_blocks(s, []), w)
        s = self.sheet(["창호도-1", "창호도-2", "창호일람표-1", "창호일람표-2"])      # 두 묶음이 같은 부호: 한 묶음만
        for t, w in zip(s.texts[5::2], ("AW-1", "AW-2")):
            t.text = w
        self.assertEqual(len(V.title_blocks(s, [])), 2)
        s = self.sheet(["창호도-1", "창호도-2"])
        s.texts += [T(200000, 1000, "창호일람표"), T(200000, 5000, "AW-9")]
        self.assertEqual(len(V.title_blocks(s, [(190000, 0, 250000, 40000)])), 3)
        s.texts.append(T(200000, 9000, "AW-2"))
        self.assertIsNone(V.title_blocks(s, [(190000, 0, 250000, 40000)]))

    def test_small_notes(self):
        """작은 주석('창호일람표 참조', '폐기물 반출', '삭제')은 근거가 아니다. 제목 없는 옛 일람표는 행 이름으로 알아본다"""
        s, old = self.sheet(["창호도-1", "창호도-2"]), [(190000, 0, 250000, 40000)]
        s.texts += [T(200000, 1000, "※ 창호일람표 참조"), T(200000, 5000, "AW-2"), T(1000, 28600, "폐기물 반출"), T(9000, 28600, "방충망 삭제", 200), T(20000, 28600, "변경 전", 80)]
        self.assertEqual(len(V.title_blocks(s, old)), 3)
        s.texts += [T(195000 + 9000 * i, 9000 + 9000 * i, w) for i, w in enumerate(("유리", "개구부", "마감"))]      # 일반사항 장의 흩어진 말
        self.assertEqual(len(V.title_blocks(s, old)), 3)
        s.texts += [T(200000, 9000 + 900 * i, w) for i, w in enumerate(("형태", "규격", "수량"))]
        self.assertIsNone(V.title_blocks(s, old))

    def test_small_table_kept(self):
        """옛 도곽 안에 새 도곽이 덮지 못하는 부호가 있으면 옛 도곽을 지우지 않는다"""
        s, old = self.sheet(["창호도-1", "창호도-2"]), [(-200, -2000, 90200, 28200)]
        self.assertEqual(len(V.title_blocks(s, old)), 2)
        s.texts.append(T(30000, -1500, "SD-1"))
        self.assertIsNone(V.title_blocks(s, old))

    def test_zero_size(self):
        s = NS(segments=table(12, 0, 10, 6) + table(12, 10, 10, 6), texts=[T(0, 0, "창호도-1", 1), T(0, 10, "창호도-2", 1)])
        for t in s.texts:
            t.size = 0
        self.assertIsNone(V.title_blocks(s, []))


class Unread(unittest.TestCase):
    def test_order(self):
        a = [NS(x0=85, y0=95, x1=115, y1=105, cx=100, cy=100, text="SPD"), NS(x0=80, y0=123, x1=120, y1=133, cx=100, cy=128, text="FSPD"), NS(x0=97, y0=113, x1=103, y1=123, cx=100, cy=118, text="1")]
        self.assertEqual((set(U.codes(a)), set(U.codes(a[::-1]))), ({"FSPD-1"}, {"FSPD-1"}))

    def test_codes(self):
        got = U.codes([T(0, 0, "3a"), T(0, 500, "FSD"), T(9000, 0, "AW-01"), T(20000, 0, "THK"), T(20000, 500, "12"), T(30475, 0, "23.9X24"), T(31000, 500, "WD")])
        self.assertEqual(set(got), {"FSD-3A", "AW-1", "WD-23.9X24"})

    def test_width_below_kind(self):
        """부호 곁의 폭 치수(700·750·800)는 번호가 아니다"""
        self.assertEqual(set(U.codes([T(0, 0, "AW"), T(0, 500, "700"), T(5000, 0, "AW"), T(5000, 500, "750"), T(9000, 0, "AW"), T(9000, 500, "101")])), {"AW-101"})

    def test_look(self):
        f = NS(texts=[T(i * 5000, 0, f"AW-{i}") for i in range(1, 9)])
        self.assertEqual(U.look([f], [], [], {f"AW-{i}" for i in range(1, 9)})[0], {})
        miss, n = U.look([f], [], [], {"101동·AW-1", "AW-02", "AW-3(2)", "AW-4A"}, ["AW-5"])
        self.assertEqual((set(miss), n), ({"AW-6", "AW-7", "AW-8"}, 8))
        self.assertTrue(U.message(miss, n)[1])
        self.assertEqual(U.message({}, 8), (None, False))

    def test_other_sheets_only_when_nothing_read(self):
        f = NS(texts=[T(0, 0, "AW-1")])
        self.assertEqual((len(U.look([], [], [f], {"SD-1"})[0]), len(U.look([], [], [f], {"SD-1"}, read=False)[0])), (0, 1))


if __name__ == "__main__":
    unittest.main()
