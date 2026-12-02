"""v39 단위 검사: 입면도 형판 구별 판정(elevmatch.template_profile·_same_size·_twins·_annotate·match_elevations)과
교차검증 검산 칸 문구(report._elev_verify).
실행: python\\python.exe app\\tests\\test_elev_profile.py  (pytest 로도 돈다)

- 문턱 바로 아래·위: 열림 사선(짧은 변의 10%), 나눔선(폭·높이의 25%), 외곽 띠(150mm 또는 짧은 변 15%) 안의 선.
- 끊어 그린 나눔선은 이어 붙여 길이를 잰다.
- 좌우 거울 짝은 '좌우', 똑같은 그림은 '같음' 짝. 부호(형판) 순서를 뒤집어도 같은 답. _same_size 는 순서와 상관없음.
- 한 부호의 판정이 실패해도 그 부호만 '실패', 다른 부호는 판정한다. 찾은 자리·개수는 판정과 상관없다.
- 검산 칸: 정보 없음·실패 → '형판 구별 여부 미확인', 짝·단순 → '부호별 검산 못 함', 입면도 수로 채택 → '별도 검산 없음',
  일부 도곽 생략 → '검사한 도곽에서'. 어느 경우에도 두 수(후보·채택)가 남고 '확정' 은 나오지 않는다.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from takeoff import elevmatch as E
from takeoff import report as R

TOL = 15


def _box(W, H):
    return [("h", 0.0, 0.0, W), ("h", H, 0.0, W), ("v", 0.0, 0.0, H), ("v", W, 0.0, H)]


# ---------- template_profile: 문턱 ----------

def test_empty_box_is_simple():
    pf = E.template_profile((1000.0, 2000.0, _box(1000.0, 2000.0)), TOL)
    assert pf["simple"] and pf["div_h"] == pf["div_v"] == pf["diag"] == 0


def test_diag_threshold():
    W, H = 1000.0, 2000.0            # 짧은 변 1000 → 열림 사선 문턱 100
    below = _box(W, H) + [("d", 300.0, 300.0, 300.0 + 99.0, 300.0)]
    above = _box(W, H) + [("d", 300.0, 300.0, 300.0 + 101.0, 300.0)]
    assert E.template_profile((W, H, below), TOL)["simple"]
    pf = E.template_profile((W, H, above), TOL)
    assert pf["diag"] == 1 and not pf["simple"]


def test_division_threshold_and_band():
    W, H = 1000.0, 2000.0            # 가로 나눔선 문턱 = 폭의 25% = 250, 띠 = min(150, 150) = 150
    below = _box(W, H) + [("h", 1000.0, 0.0, 249.0)]
    above = _box(W, H) + [("h", 1000.0, 0.0, 251.0)]
    in_band = _box(W, H) + [("h", 140.0, 0.0, W)]            # 외곽 띠 안(창틀 두 줄)은 나눔선이 아님
    assert E.template_profile((W, H, below), TOL)["div_h"] == 0
    assert E.template_profile((W, H, above), TOL)["div_h"] == 1
    assert E.template_profile((W, H, in_band), TOL)["simple"]


def test_band_uses_smaller_of_150_and_15pct():
    W, H = 600.0, 700.0              # 짧은 변 600 → 띠 = min(150, 90) = 90
    pf = E.template_profile((W, H, _box(W, H) + [("v", 100.0, 0.0, H)]), TOL)     # 100 > 90 → 나눔선
    assert pf["div_v"] == 1


def test_broken_division_line_is_joined():
    W, H = 1000.0, 2000.0            # 세로 나눔선 문턱 = 높이의 25% = 500
    pieces = _box(W, H) + [("v", 500.0, 0.0, 300.0), ("v", 500.0, 310.0, 610.0)]     # 300 + 300 (틈 10 < tol)
    one_piece = _box(W, H) + [("v", 500.0, 0.0, 300.0)]
    assert E.template_profile((W, H, pieces), TOL)["div_v"] == 1
    assert E.template_profile((W, H, one_piece), TOL)["div_v"] == 0


def test_double_line_counts_once():
    W, H = 1000.0, 2000.0
    pf = E.template_profile((W, H, _box(W, H) + [("v", 500.0, 0.0, H), ("v", 520.0, 0.0, H)]), TOL)   # 붙은 두 줄(멀리언)
    assert pf["div_v"] == 1


# ---------- _same_size, _twins: 순서 ----------

def test_same_size_is_symmetric():
    a, b = (3000.0, 2000.0), (3036.2, 2000.0)     # 3000 의 1.2% = 36.0, 3036.2 의 1.2% = 36.43
    assert E._same_size(a, b, TOL) == E._same_size(b, a, TOL) == True
    c = (3040.0, 2000.0)
    assert E._same_size(a, c, TOL) == E._same_size(c, a, TOL) == False


def _window(W, H, open_left=True):
    """2칸 창: 가운데 멀리언 + 한쪽 칸에 열림 사선 둘."""
    x0, x1 = (0.0, W / 2) if open_left else (W / 2, W)
    tip = x1 if open_left else x0
    return _box(W, H) + [("v", W / 2, 0.0, H), ("d", x0 if open_left else x1, 0.0, tip, H / 2), ("d", tip, H / 2, x0 if open_left else x1, H)]


def test_twins_mirror_and_same_and_order():
    W, H = 1500.0, 2100.0
    tpls = {"AW-21": (W, H, _window(W, H, True)), "AW-22": (W, H, _window(W, H, False)),
            "AW-29": (W, H, _window(W, H, True)), "AW-90": (W, H + 400.0, _window(W, H + 400.0, True))}
    tw = E._twins(tpls, TOL)
    assert tw["AW-21"] == {"AW-22": "좌우", "AW-29": "같음"}
    assert tw["AW-22"] == {"AW-21": "좌우", "AW-29": "좌우"}
    assert "AW-90" not in tw                     # 크기가 다르면 짝이 아님
    rev = E._twins(dict(reversed(list(tpls.items()))), TOL)
    assert {k: dict(v) for k, v in rev.items()} == {k: dict(v) for k, v in tw.items()}


def test_subset_is_not_twin():
    W, H = 1500.0, 2100.0                        # 빈 네모는 2칸 창에 재현율 1.0 이지만, 반대로는 낮다 → 짝 아님(단순으로 따로 잡힘)
    tw = E._twins({"A": (W, H, _box(W, H)), "B": (W, H, _window(W, H))}, TOL)
    assert not tw


# ---------- _annotate: 실패는 그 부호만 ----------

class _It:
    def __init__(self, code):
        self.code = code


def test_annotate_failure_is_per_code():
    W, H = 1500.0, 2100.0
    tpls = {"A": (W, H, _window(W, H)), "B": (W, H, "깨진 형판"), "C": (W + 900.0, H, _box(W + 900.0, H))}
    items = [_It("A"), _It("B"), _It("C"), _It("X")]
    try:
        E._annotate(items, tpls, TOL, {}, {}, {"C": {7}})
    except Exception as ex:                      # _twins 가 깨진 형판 때문에 실패해도 예외가 밖으로 나오면 안 된다
        raise AssertionError(f"예외가 밖으로 나옴: {ex}")
    a, b, c = items[0].elev_profile, items[1].elev_profile, items[2].elev_profile
    assert b["status"] == "실패" and "distinct" not in b
    assert not hasattr(items[3], "elev_profile")                     # 형판 없는 부호는 정보 없음
    # 깨진 형판이 짝 비교 전체를 막으면 나머지도 '실패' 가 되는데, 그때도 부호마다 상태가 남아야 한다
    assert a["status"] in ("판정함", "실패") and c["status"] in ("판정함", "실패")
    assert c["unchecked"] == [7]


def test_annotate_ok_codes_survive_bad_profile(monkeypatch=None):
    W, H = 1500.0, 2100.0
    tpls = {"A": (W, H, _window(W, H)), "B": (W, H, _box(W, H)), "C": (W, H, _window(W, H, False))}
    orig = E.template_profile

    def bad(tpl, tol):
        if tpl is tpls["B"]:
            raise ValueError("시험용 실패")
        return orig(tpl, tol)
    E.template_profile = bad
    try:
        items = [_It("B"), _It("A"), _It("C")]          # 실패하는 부호를 앞에 둔다
        E._annotate(items, tpls, TOL, {"A": {"B"}}, {}, {})
    finally:
        E.template_profile = orig
    b, a, c = (it.elev_profile for it in items)
    assert b["status"] == "실패" and "시험용 실패" in b["error"]
    assert a["status"] == c["status"] == "판정함"
    assert a["twins"] == {"C": "좌우"} and not a["distinct"]
    assert a["tied"] == ["B"]                            # 판정이 실패한 상대는 단순인지 모르므로 상대로 친다


# ---------- match_elevations: 찾은 자리와 판정 ----------

class _Sheet:
    def __init__(self, segs, index=1, title="정면도"):
        self.segments, self.index, self.title = segs, index, title


def _segs_of(parts, ox, oy):
    out = []
    for p in parts:
        if p[0] == "h":
            out.append((ox + p[2], oy + p[1], ox + p[3], oy + p[1]))
        elif p[0] == "v":
            out.append((ox + p[1], oy + p[2], ox + p[1], oy + p[3]))
        else:
            out.append((ox + p[1], oy + p[2], ox + p[3], oy + p[4]))
    return out


class _Item:
    def __init__(self, code, W, H, parts, ox):
        self.code, self.width, self.height = code, W, H
        self.region = (ox, 0.0, ox + W, H)
        self.region_sheet = _Sheet(_segs_of(parts, ox, 0.0), index=99, title="창호일람표")


def _run(order):
    W, H = 1500.0, 2100.0
    left, right = _window(W, H, True), _window(W, H, False)
    items = {"AW-21": _Item("AW-21", W, H, left, 0.0), "AW-22": _Item("AW-22", W, H, right, 5000.0),
             "AW-5": _Item("AW-5", 2400.0, H, _box(2400.0, H), 10000.0)}
    # 입면도: 왼쪽 열림 창 2개(층 둘), 빈 네모 2,400 하나
    elev = _Sheet(_segs_of(left, 0.0, 0.0) + _segs_of(left, 0.0, 3000.0) + _segs_of(_box(2400.0, H), 4000.0, 0.0), index=5)
    its = [items[c] for c in order]
    res, tpls = E.match_elevations(its, [elev], tol=TOL)
    return res, items


def test_match_hits_unchanged_by_profile_and_order():
    r1, it1 = _run(["AW-21", "AW-22", "AW-5"])
    r2, it2 = _run(["AW-5", "AW-22", "AW-21"])
    n1 = {c: len(v) for c, v in r1.items()}
    n2 = {c: len(v) for c, v in r2.items()}
    assert sum(n1.values()) == sum(n2.values()) == 3          # 창 2 + 네모 1, 거울 짝이 같은 자리를 두 번 세지 않음
    assert n1.get("AW-5") == n2.get("AW-5") == 1
    for it in (it1, it2):
        a, b, s = it["AW-21"].elev_profile, it["AW-22"].elev_profile, it["AW-5"].elev_profile
        assert a["twins"] == {"AW-22": "좌우"} and b["twins"] == {"AW-21": "좌우"}
        assert not a["distinct"] and not b["distinct"]
        assert s["simple"] and not s["distinct"] and s["status"] == "판정함"


def test_skipped_sheet_marks_unchecked():
    W, H = 1500.0, 2100.0
    it = _Item("AW-1", W, H, _window(W, H), 0.0)
    old = E.MAX_SEGS
    E.MAX_SEGS = 1                              # 선이 많아 생략되는 도곽을 흉내
    try:
        res, _ = E.match_elevations([it], [_Sheet(_segs_of(_window(W, H), 0.0, 0.0) * 3, index=8)], tol=TOL)
    finally:
        E.MAX_SEGS = old
    assert not res.get("AW-1") and it.elev_profile["unchecked"] == [8]


# ---------- v40 ③ 열림 표시 견주기 ----------

def _fixed(W, H):
    """고정창: 가운데 멀리언만(열림 사선 없음)."""
    return _box(W, H) + [("v", W / 2, 0.0, H)]


def _opening(W, H):
    """같은 크기·같은 나눔 + 왼쪽 칸에 열림 꺾쇠(꼭짓점이 멀리언 위)."""
    return _fixed(W, H) + [("d", 0.0, 0.0, W / 2, H / 2), ("d", W / 2, H / 2, 0.0, H)]


def _x_panel(W, H):
    """같은 크기·같은 나눔 + 왼쪽 칸 가운데에서 만나는 X(네 토막). 꼭짓점이 선 위에 없다."""
    cx, cy = W / 4, H / 2
    return _fixed(W, H) + [("d", 0.0, 0.0, cx, cy), ("d", cx, cy, W / 2, H), ("d", W / 2, 0.0, cx, cy), ("d", cx, cy, 0.0, H)]


def test_has_open_mark_chevron_vs_x():
    W, H = 1600.0, 2000.0
    ix = E.SegIndex(_segs_of(_opening(W, H), 0.0, 0.0), TOL)
    assert E.has_open_mark(ix, 0.0, 0.0, W, H, TOL)
    ix2 = E.SegIndex(_segs_of(_x_panel(W, H), 0.0, 0.0), TOL)
    assert not E.has_open_mark(ix2, 0.0, 0.0, W, H, TOL)
    ix3 = E.SegIndex(_segs_of(_fixed(W, H), 0.0, 0.0), TOL)
    assert not E.has_open_mark(ix3, 0.0, 0.0, W, H, TOL)
    short = _fixed(W, H) + [("d", 0.0, 900.0, 100.0, 1000.0), ("d", 100.0, 1000.0, 0.0, 1100.0)]   # 짧은 변 10%(160) 미만
    assert not E.has_open_mark(E.SegIndex(_segs_of(short, 0.0, 0.0), TOL), 0.0, 0.0, W, H, TOL)


class _TItem(_Item):
    def __init__(self, code, W, H, parts, ox, typ="AW"):
        super().__init__(code, W, H, parts, ox)
        self.type = typ


def _open_case(n_diag_tpl, typ="AW"):
    """일람표: 고정창 FX-1 + 열림 사선이 있는 형판 n 개(크기 다름). 입면도: 고정창 1곳 + 열림 표시 있는 같은 크기 창 1곳."""
    W, H = 1600.0, 2000.0
    items = [_TItem("FX-1", W, H, _fixed(W, H), 0.0, typ)]
    for i in range(n_diag_tpl):
        w2 = 900.0 + 300.0 * i
        items.append(_TItem(f"PJ-{i + 1}", w2, 1200.0, _opening(w2, 1200.0), 10000.0 + 5000.0 * i))
    elev = _Sheet(_segs_of(_fixed(W, H), 0.0, 0.0) + _segs_of(_opening(W, H), 3000.0, 0.0), index=5)
    res, _ = E.match_elevations(items, [elev], tol=TOL)
    return res, items


def test_open_mark_drops_fixed_hit_when_schedule_draws_marks():
    res, items = _open_case(3)
    hs = res.get("FX-1", [])
    assert [round(h[2]) for h in hs] == [0]                          # 열림 표시 있는 3000 자리는 빠짐
    assert items[0].elev_profile["open_dropped"] == [(5, 3000, 0)]
    assert not any(h[2] == 3000.0 for c, v in res.items() for h in v)  # 그 자리를 다른 부호에 넘기지 않음


def test_open_mark_not_applied_below_min_templates():
    res, items = _open_case(2)                                       # 열림 사선 형판 2개 < 3 → 적용 안 함(예전과 같음)
    assert sorted(round(h[2]) for h in res.get("FX-1", [])) == [0, 3000]
    assert "open_dropped" not in items[0].elev_profile


def test_open_mark_not_applied_to_doors():
    res, items = _open_case(3, typ="SD")                             # 문은 뺀다
    assert sorted(round(h[2]) for h in res.get("FX-1", [])) == [0, 3000]


def _broken_line(W, H):
    """한 직선(대각선)이 멀리언에서 둘로 끊김: 꼭짓점이 선 위에 있지만 꺾이지 않는다."""
    return _fixed(W, H) + [("d", 0.0, 0.0, W / 2, H / 2), ("d", W / 2, H / 2, W, H)]


def _double_drawn(W, H):
    """같은 사선을 반대 방향으로 두 번 겹쳐 그림."""
    return _fixed(W, H) + [("d", 0.0, 0.0, W / 2, H / 2), ("d", W / 2, H / 2, 0.0, 0.0)]


def test_has_open_mark_needs_real_bend():
    W, H = 1600.0, 2000.0
    for parts in (_broken_line(W, H), _double_drawn(W, H)):
        assert not E.has_open_mark(E.SegIndex(_segs_of(parts, 0.0, 0.0), TOL), 0.0, 0.0, W, H, TOL)
    assert E.has_open_mark(E.SegIndex(_segs_of(_opening(W, H), 0.0, 0.0), TOL), 0.0, 0.0, W, H, TOL)


def test_open_mark_keeps_broken_and_double_lines_drops_only_chevron():
    W, H = 1600.0, 2000.0
    items = [_TItem("FX-1", W, H, _fixed(W, H), 0.0)]
    for i in range(3):
        w2 = 900.0 + 300.0 * i
        items.append(_TItem(f"PJ-{i + 1}", w2, 1200.0, _opening(w2, 1200.0), 10000.0 + 5000.0 * i))
    elev = _Sheet(_segs_of(_broken_line(W, H), 0.0, 0.0) + _segs_of(_double_drawn(W, H), 3000.0, 0.0)
                  + _segs_of(_opening(W, H), 6000.0, 0.0), index=5)
    res, _ = E.match_elevations(items, [elev], tol=TOL)
    assert sorted(round(h[2]) for h in res.get("FX-1", [])) == [0, 3000]     # 끊긴 직선·겹친 사선은 후보에 남음
    assert items[0].elev_profile["open_dropped"] == [(5, 6000, 0)]           # 실제 꺾쇠만 빠짐


def test_template_count_uses_same_open_mark_rule():
    W, H = 1600.0, 2000.0
    assert E.template_has_open_mark((W, H, _opening(W, H)), TOL)
    assert not E.template_has_open_mark((W, H, _broken_line(W, H)), TOL)    # 긴 사선 한 줄(끊김)은 열림 표시로 안 셈
    assert not E.template_has_open_mark((W, H, _fixed(W, H) + [("d", 0.0, 0.0, W / 2, H)]), TOL)

    def case(kinds):
        items = [_TItem("FX-1", W, H, _fixed(W, H), 0.0)]
        for i, typ in enumerate(kinds):
            w2 = 900.0 + 300.0 * i
            items.append(_TItem(f"{typ}-{i + 1}", w2, 1200.0, _opening(w2, 1200.0), 10000.0 + 5000.0 * i, typ))
        return E._open_fixed_codes(items, {it.code: (it.width, it.height, _fixed(W, H) if it.code == "FX-1" else _opening(it.width, it.height))
                                           for it in items}, TOL)
    assert case(["PJ", "PJ", "SD"]) == set()               # 창 2부호 + 문 1부호 → 꺼짐
    assert case(["PJ", "PJ", "PJ"]) == {"FX-1"}            # 창 3부호 → 켜짐
    # 길게 끊긴 사선만 있는 창 형판은 세지 않는다
    items = [_TItem("FX-1", W, H, _fixed(W, H), 0.0)] + [_TItem(f"PJ-{i}", 900.0 + 300 * i, 1200.0, [], 0.0) for i in range(3)]
    tp = {"FX-1": (W, H, _fixed(W, H))}
    tp.update({f"PJ-{i}": (900.0 + 300 * i, 1200.0, _broken_line(900.0 + 300 * i, 1200.0)) for i in range(3)})
    assert E._open_fixed_codes(items, tp, TOL) == set()


def test_open_mark_tie_winner_dropped_leaves_no_tie_record():
    """같은 자리 동점에서 이긴 고정창 부호가 열림 표시로 빠지면, 그 자리는 양쪽 다 세지 않고 동점 기록에도 남지 않는다."""
    W, H = 1600.0, 2000.0
    items = [_TItem("FX-1", W, H, _fixed(W, H), 0.0), _TItem("TW-1", W, H, _opening(W, H), 4000.0)]
    for i in range(2):
        w2 = 900.0 + 300.0 * i
        items.append(_TItem(f"PJ-{i + 1}", w2, 1200.0, _opening(w2, 1200.0), 10000.0 + 5000.0 * i))
    elev = _Sheet(_segs_of(_fixed(W, H), 0.0, 0.0) + _segs_of(_opening(W, H), 3000.0, 0.0), index=5)
    res, _ = E.match_elevations(items, [elev], tol=TOL)
    assert [round(h[2]) for h in res.get("FX-1", [])] == [0]
    assert not res.get("TW-1")                                              # 진 쪽도 그 자리를 세지 않음
    fx, tw = items[0].elev_profile, items[1].elev_profile
    assert fx["open_dropped"] == [(5, 3000, 0)]
    assert "TW-1" not in fx["tied"] and "FX-1" not in tw["tied"]


def test_verify_open_dropped_suffix():
    v = R._elev_verify
    base = v(_Q(1, OK), 0, "")
    assert base == "사람이 볼 것: 입면도 후보 0곳 ≠ 채택 1개 (부호·층·자리 미확인)"
    assert v(_Q(1, dict(OK, open_dropped=[(84, 1, 2)])), 0, "") == base + " (일람표에는 없던 열림 표시가 있어 후보에서 1곳 제외)"
    simple = dict(OK, simple=True, distinct=False, open_dropped=[(40, 1, 2), (40, 3, 4)])
    assert v(_Q(1, simple), 4, "").endswith("| 입면도 후보 4곳 / 채택 1개 (일람표에는 없던 열림 표시가 있어 후보에서 2곳 제외)")
    assert v(_Q(1, dict(OK, open_dropped=[])), 1, "") == "입면도 후보 1곳 / 채택 1개 (부호·층·자리 미확인)"


# ---------- v40 ① 일람표 바깥 기준선(여유선) ----------

def _boxd(W, H, d):
    return [("h", d, d, W - d), ("h", H - d, d, W - d), ("v", d, d, H - d), ("v", W - d, d, H - d)]


class _DSheet(_Sheet):
    def __init__(self, segs, index=1, title="창호일람표", dims=()):
        super().__init__(segs, index, title)
        self.dims, self.texts = list(dims), []


class _DItem(_Item):
    def __init__(self, code, W, H, parts, ox, dims=()):
        super().__init__(code, W, H, parts, ox)
        self.region_sheet = _DSheet(_segs_of(parts, ox, 0.0), 99, "창호일람표", dims)
        self.type = "AW"


def _dim(d, a=0.0, o="h"):
    return {"o": o, "val": d, "span": (a, a + d), "px": a, "py": 5.0, "tx": a, "ty": 5.0}      # 칸 안(아래 변 쪽)


def test_inset_bounds():
    W, H = 3170.0, 2720.0
    mid = [("v", 1585.0, 10.0, H - 10.0)]
    for d, ok in ((4.0, False), (5.0, True), (10.0, True), (30.0, True), (31.0, False)):
        got = E.find_inset((W, H, _box(W, H) + _boxd(W, H, d) + mid), TOL)
        assert (got == d) if ok else (got is None), (d, got)
    # 네 변 간격 차: 2mm 까지는 같은 간격으로, 넘으면 아님
    uneven = lambda e: _box(W, H) + [("h", 10.0, 10.0, W - 10.0), ("h", H - 10.0 - e, 10.0, W - 10.0),
                                     ("v", 10.0, 10.0, H - 10.0), ("v", W - 10.0, 10.0, H - 10.0)] + mid
    assert E.find_inset((W, H, uneven(2.0)), TOL) == 10.5              # 10/10/10/12 → 네 변 평균
    assert E.find_inset((W, H, uneven(3.0)), TOL) is None
    # 변이 90% 이상 그려져야 함
    def partial(frac):
        L = (W - 20.0) * frac
        return _box(W, H) + [("h", 10.0, 10.0, 10.0 + L), ("h", H - 10.0, 10.0, W - 10.0),
                             ("v", 10.0, 10.0, H - 10.0), ("v", W - 10.0, 10.0, H - 10.0)] + mid
    assert E.find_inset((W, H, partial(0.91)), TOL) == 10.0
    assert E.find_inset((W, H, partial(0.85)), TOL) is None


def test_inset_needs_dimension_and_finds_frame_size_window():
    W, H, d = 3170.0, 2720.0, 10.0
    sched = _box(W, H) + _boxd(W, H, d) + [("v", 1585.0, d, H - d)]
    elev = _Sheet(_segs_of(_box(W - 2 * d, H - 2 * d) + [("v", 1575.0, 0.0, H - 2 * d)], 5000.0, 0.0), 5)
    it = _DItem("AW-2", W, H, sched, 0.0, dims=[_dim(d)])
    res, _ = E.match_elevations([it], [elev], tol=TOL)
    assert len(res.get("AW-2", [])) == 1 and it.elev_profile["inset"]["d"] == d and it.elev_profile["inset"]["found"] == 1
    no_dim = _DItem("AW-2", W, H, sched, 0.0)                        # 치수가 없으면(G현장 문틀 두 줄) 형판 그대로 → 못 찾음
    res, _ = E.match_elevations([no_dim], [elev], tol=TOL)
    assert not res.get("AW-2") and "inset" not in no_dim.elev_profile
    other = _DItem("AW-2", W, H, sched, 0.0, dims=[_dim(25.0)])      # 값이 다른 치수는 근거가 아님
    res, _ = E.match_elevations([other], [elev], tol=TOL)
    assert not res.get("AW-2")


def test_near_height_codes_one_cut_only():
    W = 1220.0

    def win(H, top):
        # 위 고정칸 높이 top, 아래 프로젝트 칸 1,200 (O현장 AW-7 / AW-8 꼴)
        return (W, H, _box(W, H) + [("h", top, 0.0, W), ("v", W / 2, 0.0, H),
                                    ("d", 0.0, top, W / 2, top + 600.0), ("d", W / 2, top + 600.0, 0.0, H)])
    tp = {"AW-7": win(1920.0, 720.0), "AW-8": win(1720.0, 520.0), "AW-X": win(1720.0, 900.0)}
    items = [_TItem(c, t[0], t[1], t[2], 0.0) for c, t in tp.items()]
    near = E._near_height_codes(items, tp, TOL)
    assert near.get("AW-7") == ["AW-8"] and near.get("AW-8") == ["AW-7"]
    assert "AW-X" not in near                                          # 같은 높이 1,720 이지만 칸 나눔 자리가 달라 높이 한 칸 차이가 아님


def test_verify_inset_and_near_suffix():
    v = R._elev_verify
    pf = dict(OK, inset={"d": 10.0, "found": 3})
    assert v(_Q(3, pf), 3, "") == "입면도 후보 3곳 / 채택 3개 (부호·층·자리 미확인) (각 변에서 10mm 안쪽의 창틀 크기로 찾은 후보 3곳)"
    mixed = dict(OK, inset={"d": 9.99994, "found": 2})                # 원래 형판 1곳 + 창틀 크기 형판 2곳
    assert v(_Q(3, mixed), 3, "").endswith("(각 변에서 10mm 안쪽의 창틀 크기로 찾은 후보 2곳)")
    assert v(_Q(3, dict(OK, inset={"d": 10.0, "found": 0})), 3, "") == "입면도 후보 3곳 / 채택 3개 (부호·층·자리 미확인)"
    near = dict(OK, near_h=["AW-8"])
    assert v(_Q(4, near), 32, "").endswith("(AW-8 과 폭·칸 나눔이 비슷해 높이 확인 필요)")
    assert v(_Q(4, near), 4, "") == "입면도 후보 4곳 / 채택 4개 (부호·층·자리 미확인)"   # 수가 같으면 안 붙임


def test_inset_four_sides_spread_and_real_drawn_length():
    W, H = 3170.0, 2720.0
    mid = [("v", 1585.0, 20.0, H - 20.0)]

    def sides(dt, db, dl, dr):
        return _box(W, H) + [("h", dt, dl, W - dr), ("h", H - db, dl, W - dr), ("v", dl, dt, H - db), ("v", W - dr, dt, H - db)] + mid
    assert E.find_inset((W, H, sides(10.0, 10.0, 8.0, 12.0)), TOL) is None       # 8/10/12: 최댓값 − 최솟값 4 > 2 → 탈락
    assert E.find_inset((W, H, sides(10.0, 10.0, 9.0, 11.0)), TOL) == 10.0       # 9/10/11: 차 2 → 통과(네 변 평균)
    # 빈틈 14mm 마다 끊긴 윗변(그려진 길이 약 85%): 빈틈을 길이에 넣지 않으므로 탈락
    dashed = [("h", 10.0, x, min(x + 80.0, W - 10.0)) for x in [10.0 + 94.0 * i for i in range(int((W - 20.0) / 94.0) + 1)] if x < W - 10.0]
    s = _box(W, H) + dashed + [("h", H - 10.0, 10.0, W - 10.0), ("v", 10.0, 10.0, H - 10.0), ("v", W - 10.0, 10.0, H - 10.0)] + mid
    assert E.find_inset((W, H, s), TOL) is None


def test_inset_dimension_must_be_inside_its_cell():
    W, H, d = 3170.0, 2720.0, 10.0
    sched = _box(W, H) + _boxd(W, H, d) + [("v", 1585.0, d, H - d)]
    elev = _Sheet(_segs_of(_box(W - 2 * d, H - 2 * d) + [("v", 1575.0, 0.0, H - 2 * d)], 5000.0, 0.0), 5)
    # 옆 칸(같은 높이에 그린 다른 창)의 10mm 치수: 위 변을 재는 값·자리이지만 이 칸 범위 밖
    side = {"o": "v", "val": 10.0, "span": (0.0, 10.0), "px": W + 4000.0, "py": 5.0, "tx": W + 4000.0, "ty": 5.0}
    it = _DItem("AW-2", W, H, sched, 0.0, dims=[side])
    res, _ = E.match_elevations([it], [elev], tol=TOL)
    assert not res.get("AW-2") and "inset" not in it.elev_profile
    inside = dict(side, px=-0.0, tx=-0.0)                               # 같은 치수가 이 칸 안(왼쪽 변)에 있으면 근거
    it2 = _DItem("AW-2", W, H, sched, 0.0, dims=[inside])
    res, _ = E.match_elevations([it2], [elev], tol=TOL)
    assert len(res.get("AW-2", [])) == 1


def test_open_mark_switch_off():
    old = E.OPEN_MARK
    E.OPEN_MARK = False
    try:
        res, _ = _open_case(3)
    finally:
        E.OPEN_MARK = old
    assert sorted(round(h[2]) for h in res.get("FX-1", [])) == [0, 3000]


# ---------- report._elev_verify ----------

class _Q:
    def __init__(self, qty, pf="없음"):
        self.qty = qty
        if pf != "없음":
            self.elev_profile = pf


OK = {"status": "판정함", "simple": False, "twins": {}, "tied": [], "distinct": True, "unchecked": []}


def test_verify_texts():
    v = R._elev_verify
    assert v(_Q(1), 1, "") == "형판 구별 여부 미확인 | 입면도 후보 1곳 / 채택 1개"
    assert v(_Q(1, {"status": "실패", "error": "x", "unchecked": []}), 1, "") == "형판 구별 여부 미확인 | 입면도 후보 1곳 / 채택 1개"
    assert v(_Q(1, {"status": "판정함", "unchecked": []}), 1, "").startswith("형판 구별 여부 미확인")      # distinct 없음
    assert v(_Q(3, OK), 3, "평면도 집계 = 입면도 3개 (입면도 검산 일치)") == "입면도 후보 3곳 / 채택 3개 (부호·층·자리 미확인)"
    assert v(_Q(5, OK), 2, "") == "사람이 볼 것: 입면도 후보 2곳 ≠ 채택 5개 (부호·층·자리 미확인)"
    pair = dict(OK, twins={"AW-24": "좌우"}, distinct=False)
    assert v(_Q(8, pair), 0, "") == "부호별 검산 못 함 — AW-24 와 좌우 모양을 구별하기 어려움 | 입면도 후보 0곳 / 채택 8개"
    same = dict(OK, twins={"AW-2": "같음"}, distinct=False)
    assert v(_Q(5, same), 13, "") == "부호별 검산 못 함 — AW-2 와 모양을 구별하기 어려움 | 입면도 후보 13곳 / 채택 5개"
    simple = dict(OK, simple=True, distinct=False)
    assert v(_Q(1, simple), 16, "") == "부호별 검산 못 함 — 구별에 쓸 안쪽 선을 찾지 못함 | 입면도 후보 16곳 / 채택 1개"
    tied = dict(OK, tied=["AW-12"], distinct=False)
    assert "같은 자리에서 AW-12 와 구별하기 어려움" in v(_Q(1, tied), 1, "")
    assert v(_Q(1, OK), 1, "다층 연속창호: 평면도 3개 층에 같은 개수(1)로 반복 표기, 입면도 1개 채택") == \
        "입면도 후보 수로 채택함 · 별도 검산 없음 | 입면도 후보 1곳 / 채택 1개"
    assert v(_Q(4, OK), 4, "입면도 모양 일치 4개 (평면도에 부호 없음 → 추정, 확인 필요)").startswith("입면도 후보 수로 채택함 · 별도 검산 없음")
    part = dict(OK, unchecked=[12, 13])
    assert v(_Q(2, part), 2, "") == "검사한 도곽에서 입면도 후보 2곳 / 채택 2개 (모양 비교를 못 한 입면도 도곽 12, 13) (부호·층·자리 미확인)"
    assert v(_Q(None, OK), 30, "수량 없음 (입면도 모양 일치 30개는 믿을 수 없어 버림: …)") == "입면도 후보 30곳 / 채택 수량 없음 (부호·층·자리 미확인)"


def test_verify_never_says_confirmed():
    pfs = ["없음", OK, dict(OK, distinct=False, simple=True), dict(OK, twins={"B": "좌우"}, distinct=False),
           {"status": "실패", "error": "x", "unchecked": []}, dict(OK, unchecked=[3])]
    for pf in pfs:
        for q, n in ((1, 1), (2, 1), (None, 0), (0, 0)):
            for basis in ("", "평면도 집계 = 입면도 1개 (입면도 검산 일치)", "다층 연속창호: … 입면도 1개 채택"):
                t = R._elev_verify(_Q(q, pf), n, basis)
                assert "확정" not in t and f"후보 {n}곳" in t, t


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            n += 1
            print("ok", k)
    print(f"모두 통과 ({n}개)")
