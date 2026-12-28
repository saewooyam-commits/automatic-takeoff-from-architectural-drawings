"""v68(p7): 일람표 그림에서 크기를 다시 확인하는 규칙 묶음. 근거는 도면의 선·치수·글이다(산출기준 3절 '창틀이 없는 구간은 넣지 않는다').

parse_tag_schedule 이 한 장의 줄(items)을 다 읽은 뒤 apply(items, sheet) 를 한 번 부른다. 규칙마다 rules.json '일람표칸' 의 스위치가 따로 있고,
모두 끄면 아무것도 바뀌지 않는다(v67 과 같음). 근거 둘이 맞을 때만 값을 바꾸고, 모자라면 메모만 남긴다. 오류가 나면 그 부호만 앞 값 그대로.
좌표: 도면 y 는 아래로 커진다. 창틀 선 = 치수 사슬 위로 튀어나오지 않은 선(치수 보조선·층선은 창틀 밖까지 뻗는다).
"""
import math
import re

TOL = 30.0


# ── 선·치수 도구 ────────────────────────────────────────────────
def _rule(sheet, key):
    return bool((getattr(sheet, "sched_rules", None) or {}).get(key, False))


class _Fig:
    def __init__(self, sheet, region, pad=0.0):
        l, t, r, b = region
        self.l, self.t, self.r, self.b = l, t, r, b
        self.dims = [d for d in sheet.dims if l - pad <= d["tx"] <= r + pad and t - pad <= d["ty"] <= b + pad]
        self.V, self.H, self.D = [], [], []          # 세로 (x, y0, y1) · 가로 (y, x0, x1) · 사선
        for s in sheet.segments:
            x0, y0, x1, y1 = s[:4]
            if max(x0, x1) < l - 400 or min(x0, x1) > r + 400 or max(y0, y1) < t - 400 or min(y0, y1) > b + 400:
                continue
            if abs(x1 - x0) <= 2:
                self.V.append((x0, min(y0, y1), max(y0, y1)))
            elif abs(y1 - y0) <= 2:
                self.H.append((y0, min(x0, x1), max(x0, x1)))
            else:
                self.D.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))


def _union(iv):
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + TOL:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _cover(iv, a, b):
    """구간 [a,b] 가운데 iv 가 덮는 비율."""
    if b <= a:
        return 0.0
    return sum(max(0.0, min(q, b) - max(p, a)) for p, q in _union(iv)) / (b - a)


def _h_cover(f, y, x0, x1, tol=TOL):
    return _cover([(a, c) for yy, a, c in f.H if abs(yy - y) <= tol], x0, x1)


def _v_cover(f, x, y0, y1, top=None, tol=TOL):
    """x 자리 세로 창틀 선이 [y0,y1] 을 덮는 비율. top 보다 위로 뻗은 선(치수 보조선)은 빼고."""
    return _cover([(a, b) for xx, a, b in f.V if abs(xx - x) <= tol and (top is None or a >= top - TOL * 2)], y0, y1)


def _val(d):
    return int(round(d["val"]))


def _span(d):
    return min(d["span"]), max(d["span"])


def _wdims(f, w, o="h"):
    return [d for d in f.dims if d["o"] == o and abs(_val(d) - w) <= 1 and abs((_span(d)[1] - _span(d)[0]) - w) <= max(2, w * 0.01)]


def _sized(d, pct=0.01):
    """치수 글의 값이 실제 잰 길이와 맞음(글만 고친 치수가 아님)."""
    return abs((_span(d)[1] - _span(d)[0]) - _val(d)) <= max(5, _val(d) * pct)


def _same_col(a, b):
    """세로 치수 둘이 한 치수 줄에 있음(글 자리 또는 잰 자리가 같음). 옆 칸의 치수와 잇지 않는다."""
    return abs(a["tx"] - b["tx"]) <= 400 or abs(a.get("px", a["tx"]) - b.get("px", b["tx"])) <= TOL


def _chain2(f, T):
    """세로 치수 둘이 이어져 T 가 되는 짝 [(윗값, 아랫값, y0)]."""
    vs = [d for d in f.dims if d["o"] == "v" and _val(d) >= 20]
    out = []
    for a in vs:
        for b in vs:
            if a is not b and _same_col(a, b) and abs(_span(a)[1] - _span(b)[0]) <= TOL and abs(_val(a) + _val(b) - T) <= 2 \
                    and abs((_span(b)[1] - _span(a)[0]) - T) <= max(5, T * 0.01):
                got = (_val(a), _val(b), _span(a)[0])
                if got not in out:
                    out.append(got)
    return out


DOORCODE = re.compile(r"^(?:[A-Z]{0,3}D[A-Z]?)-?\d", re.I)
SHUTTER = re.compile(r"셔터|샷다|SHUTTER", re.I)


def _spec(it):
    return (getattr(it, "spec_text", "") or "") + " " + (getattr(it, "name", "") or "")


def _written(it):
    """글로 적힌 규격을 쓴 부호(산출기준 3절: 글로 적힌 규격이 있으면 그 값). 그림으로 크기를 다시 정하지 않는다."""
    return any("글로 적힌 규격" in str(n) for n in it.notes)


def _qty(it):
    """일람표의 개소. 못 읽었으면 명칭·사양의 'N개소' 글, 그것도 없으면 None. 나눠 적어 합을 모르면 0(1도 2도 아님)."""
    q = getattr(it, "qty", None)
    if q is None:
        got = set()
        for s in (getattr(it, "spec_text", ""), getattr(it, "name", "")):
            found = re.findall(r"(\d+)\s*개소", s or "")
            if len(found) > 1 and set(found) != {"1"}:      # '1층 2개소, 2층 2개소' 처럼 나눠 적은 것 → 모름
                return 0                                    # None 이면 '개소 글 없음' 으로 보여 한 그림 나눔이 지나감
            got.update(map(int, found))
        q = got.pop() if len(got) == 1 else (0 if got else None)        # 명칭·사양의 개소 글이 서로 다름 → 모름
    return q


def _drop(it, pattern):
    it.notes = [n for n in it.notes if not re.search(pattern, str(n))]


def _diag(f, x0, x1, y0, y1):
    return any(a >= x0 - 100 and c <= x1 + 100 and b >= y0 - 50 and d <= y1 + 50 and c - a > 200 and d - b > 200 for a, b, c, d in f.D)


# ── 3. 문 크기 ─────────────────────────────────────────────────
def door_step(it, f, sheet):
    """문틀 아래 턱(따로 적은 치수)만큼은 창틀이 없다 → 문틀 높이."""
    if not (it.width and it.height and DOORCODE.match(it.code or "")) or SHUTTER.search(_spec(it)) or _written(it):
        return
    for wd in _wdims(f, it.width):
        x0, x1 = _span(wd)
        for A, B, y0 in _chain2(f, it.height):
            if not (100 <= B <= 500 and B * 4 <= A):
                continue
            ya, yt = y0 + A, y0 + it.height
            if not _diag(f, x0, x1, y0, ya) or _diag(f, x0, x1, ya - 20, yt) and any(d > ya + TOL for _a, _b, _c, d in f.D):
                continue
            below = [1 for x, a, b in f.V if x0 - 150 <= x <= x1 + 150 and a >= y0 - TOL * 2 and min(b, yt - TOL) - max(a, ya + TOL) > 20]
            # 양쪽 문틀 선이 칸 위(벽·윗틀)에서 바닥까지 한 선으로 내려온 경우. 치수선까지 닿거나 바닥 밑으로 뻗는 선은 치수 보조선
            py = wd.get("py", wd["ty"])
            over = py + TOL if py < y0 - TOL * 2 else float("-inf")          # 폭 치수가 문 위에 있을 때만 치수선 위치를 본다
            jamb = [any(abs(x - e) <= TOL and over < a < y0 - TOL * 2 and ya + TOL < b <= yt + TOL and b >= yt - TOL
                        for x, a, b in f.V) for e in (x0, x1)]
            below = below or all(jamb)
            if below or _h_cover(f, ya, x0, x1) < 0.8 or _h_cover(f, yt, x0, x1) < 0.8:
                continue
            cands = [re.match(r"높이 후보 ([\d,]+) / ([\d,]+):", str(n)) for n in it.notes]
            if any(m and tuple(int(v.replace(",", "")) for v in m.groups()) != (it.height, A) for m in cands):
                continue                                    # 앞 버전이 본 두 값과 다른 높이 → 정하지 않음
            old = it.height
            _drop(it, rf"^높이 후보 |^이어진 세로 치수 합 {old} ")
            it.notes.append(f"문 아래 턱 {B:,} 은 창틀이 없음(치수가 {A:,}+{B:,} 로 따로 적혔고 그 아래에는 문틀 선이 없음) → 높이 {old:,} 대신 문틀 {A:,}")
            it.height = A
            return


def _cross(f, x0, x1, y0, y1):
    """칸 [x0,x1]×[y0,y1] 안을 크게 가로지르는 사선(X표 = 창틀 없는 곳, 산출기준 3절)."""
    return any(a >= x0 - TOL and c <= x1 + TOL and b >= y0 - TOL and d <= y1 + TOL and c - a >= (x1 - x0) * 0.35 and d - b >= (y1 - y0) * 0.35
               for a, b, c, d in f.D)


def closed_top(it, f, sheet):
    """문 위의 닫힌 칸(바깥 세로 창틀 두 개가 끝까지 올라가고 윗선이 닫힘)은 창틀 안이다."""
    if not (it.width and it.height and DOORCODE.match(it.code or "")) or SHUTTER.search(_spec(it)) or _written(it) \
            or any(str(n).startswith("높이 후보 ") for n in it.notes):
        return
    for wd in _wdims(f, it.width):
        x0, x1 = _span(wd)
        vs = [d for d in f.dims if d["o"] == "v"]
        for top in vs:
            for low in vs:
                A, M = _val(top), _val(low)
                if not (M == it.height and 100 <= A <= 500 and _same_col(top, low) and abs(_span(top)[1] - _span(low)[0]) <= TOL
                        and all(abs((_span(d)[1] - _span(d)[0]) - _val(d)) <= max(5, _val(d) * 0.01) for d in (top, low))):     # 글만 고친 치수는 쓰지 않음
                    continue
                y0, ya, yt = _span(top)[0], _span(top)[1], _span(low)[1]
                if all(_v_cover(f, x, y0, yt, top=y0) >= 0.98 for x in (x0, x1)) and _h_cover(f, y0, x0, x1) >= 0.97 \
                        and _h_cover(f, ya, x0, x1) >= 0.8 and not _cross(f, x0, x1, y0, ya) and not any(_v_cover(f, x, y0 - 200, y0 - TOL) > 0.3 for x in (x0, x1)):
                    _drop(it, rf"층 바닥선까지 잰 {A + M} 는 창틀 밖")
                    it.notes.append(f"문 위 {A:,} 칸이 바깥 문틀과 윗선으로 닫혀 있음 → 높이 {M:,} 에 더해 {A + M:,}")
                    it.height = A + M
                    return


def fixed_low(it, f, sheet):
    """명칭이 '고정창' 인데 문 부호라서 남긴 아래 빈 띠: 창이므로 창틀 높이를 쓴다."""
    s = _spec(it)
    if not (it.height and "고정창" in s) or _written(it) or re.search(r"여닫이|미닫이|자동문|회전문", s) or SHUTTER.search(s) \
            or re.search(r"(?<!창)문|도어|DOOR", getattr(it, "name", "") or "", re.I):       # 명칭이 문이면 아래 빈 띠는 문 규칙(그대로 둠)
        return
    for i, n in enumerate(it.notes):
        m = re.match(r"높이 후보 ([\d,]+) / ([\d,]+): 바깥 치수", str(n))
        if m and int(m.group(1).replace(",", "")) == it.height:
            low = int(m.group(2).replace(",", ""))
            it.notes[i] = (f"명칭이 '고정창' 이고 바깥 치수 {it.height:,} 의 아래 {it.height - low:,} 구간에 창틀 세로선이 없음 → "
                           f"창틀 높이 {low:,} 사용(산출기준 3절: 창틀이 없는 구간은 넣지 않음)")
            it.height = low
            return


def shutter_guide(it, f, sheet):
    """방화셔터 가로 치수 '가이드 + 개구부 + 가이드' 는 개구부가 폭(높이에서 셔터 상자를 빼는 것과 같은 기준)."""
    if not (it.width and SHUTTER.search(_spec(it))) or "출입문" in _spec(it) or _written(it):
        return
    hs = sorted((d for d in f.dims if d["o"] == "h" and _val(d) >= 20), key=lambda d: _span(d)[0])
    for i in range(len(hs) - 2):
        a, m, b = hs[i:i + 3]
        g = _val(a)
        if g == _val(b) and 50 <= g <= 200 and _val(m) >= 10 * g and 2 * g + _val(m) == it.width \
                and abs(_span(a)[1] - _span(m)[0]) <= TOL and abs(_span(m)[1] - _span(b)[0]) <= TOL \
                and _sized(a) and _sized(b) and all(abs(d.get("py", d["ty"]) - a.get("py", a["ty"])) <= TOL for d in (m, b)):
            # 한 치수 줄, 가이드 치수는 실제 길이. 개구부 글은 그림 길이와 달라도 씀(글 값이 크기)
            _drop(it, rf"^이어진 가로 치수 합 {it.width} ")
            l, t, r, b = it.region
            inside = [str(u.text) for u in sheet.texts if l <= u.cx <= r and t <= u.cy <= b]
            per = [v for v in inside if re.search(r"지하\s*\d+\s*층\s*\d,?\d{3}", v)]
            box = any("셔터박스" in v.replace(" ", "") or "셔터 박스" in v for v in inside)
            it.notes.append(f"셔터 가이드 {g:,}×2 는 폭에서 뺌(가로 치수 {g:,}+{_val(m):,}+{g:,}, 개구부 {_val(m):,}). 높이"
                            + (f"({it.height:,})" if it.height else "") + "는 바꾸지 않음"
                            + (" — 그림에 셔터박스 표시가 있어 높이에 상자가 들어 있는지 확인" if box else " — 셔터 상자가 들어 있는지 확인")
                            + (f". 그림에 {' · '.join(per)} 도 적힘(층별 높이 확인)" if per else ""))
            it.width = _val(m)
            return


# ── 4. 폭 빈칸 ─────────────────────────────────────────────────
def edge_width(it, f, sheet):
    """치수선이 칸 위 경계에 걸려 글이 칸 밖이라 못 읽은 폭: 그 치수 양 끝에 창틀 세로선이 있을 때만."""
    if it.width or not it.height or not getattr(it, "tag_box", None) or _written(it):
        return
    h = it.tag_box[3] - it.tag_box[1]
    got = {}
    for d in sheet.dims:
        if d["o"] != "h" or _val(d) < 300 or d.get("py") is None:
            continue
        a, b = _span(d)
        if not (f.t - h * 0.3 <= d["py"] <= f.t + h * 0.5 and f.l - TOL <= a and b <= f.r + TOL and d["ty"] < f.t
                and abs((b - a) - _val(d)) <= max(2, _val(d) * 0.01)):
            continue
        if any(o["o"] == "h" and _val(o) > _val(d) and _span(o)[0] <= a + TOL and _span(o)[1] >= b - TOL and f.l - TOL <= _span(o)[0]
               and _span(o)[1] <= f.r + TOL for o in sheet.dims):
            continue                                        # 이 치수를 품는 더 긴 치수가 있으면 부분 치수
        ends = []
        for x in (a, b):
            iv = _union([(p, q) for xx, p, q in f.V if abs(xx - x) <= 3 and p > d["py"] + h * 0.3])
            ends.append([(p, q) for p, q in iv if q - p >= it.height * 0.9 and q - p <= it.height * 1.1])
        if any(abs(p - u) <= TOL and abs(q - v) <= TOL for p, q in ends[0] for u, v in ends[1]):
            got[(round(a / TOL), round(b / TOL))] = (d, _val(d))
    if len(got) != 1:
        return
    (d, w), = got.values()
    a, b = _span(d)
    split = any(o["o"] == "h" and o.get("py") is not None and abs(o["py"] - d["py"]) <= TOL and f.l - TOL <= _span(o)[0] and _span(o)[1] <= f.r + TOL
                and (abs(_span(o)[0] - b) <= TOL or abs(_span(o)[1] - a) <= TOL) for o in sheet.dims)
    if not split:                                           # 같은 줄에 이어진 치수가 있으면 전체 폭의 한 조각
        it.width = w
        it.notes = [n for n in it.notes if n != "치수 자동인식 실패"]
        it.notes.append(f"폭 {it.width:,}: 치수선이 일람표 칸 위 경계에 걸려 있음. 치수 양 끝에 높이 {it.height:,} 의 창틀 세로선이 있어 읽음")


def twin_frames(it, f, sheet):
    """같은 폭의 창틀 두 개를 띄어 그린 칸: 한 틀의 폭."""
    two = _qty(it) == 2
    if it.width or not it.height or _written(it) or not (two or _rule(sheet, "띄어그린틀_평면도수확정")) or not any("창틀 가로선이 없음" in str(n) and "폭 비움" in str(n) for n in it.notes):
        return
    hs = sorted((d for d in f.dims if d["o"] == "h" and _val(d) >= 100), key=lambda d: _span(d)[0])
    if len(hs) != 3:
        return
    a, g, b = hs
    if not (_sized(a) and _sized(b)) or _val(a) != _val(b) or abs(_span(a)[1] - _span(g)[0]) > TOL or abs(_span(g)[1] - _span(b)[0]) > TOL:
        return
    y0s = [_span(d)[0] for d in f.dims if d["o"] == "v" and _val(d) == it.height]
    for y0 in y0s:
        if all(_h_cover(f, y, *_span(d)) >= 0.95 for d in (a, b) for y in (y0, y0 + it.height)) \
                and all(_v_cover(f, x, y0, y0 + it.height) >= 0.95 for d in (a, b) for x in _span(d)):
            if not two:          # 개소 글이 2 가 아니면 폭은 후보로만 둔다 → 평면도 부호 수와 맞을 때 confirm_twins 가 확정
                it.twin_candidate = (_val(a), _val(g))
                it.notes.append(f"같은 창틀 두 개({_val(a):,}×{it.height:,})를 {_val(g):,} 띄어 그림 — 일람표 개소와 다르므로 폭은 후보만, 평면도 부호 수 확인")
                return
            it.width = _val(a)
            _drop(it, r"^치수 자동인식 실패$|합을 폭으로 확정하지 않음")
            it.notes.append(f"같은 창틀({it.width:,}×{it.height:,}) 두 개를 {_val(g):,} 띄어 그림, 일람표 2개소와 맞음 → 한 틀의 폭 {it.width:,}, 확인")
            return


def confirm_twins(items, plan_counts, log=print):
    """띄어 그린 같은 틀 두 개(폭 후보): 부호가 있는 평면도 장(층)마다 부호가 틀 수(2)만큼 찍혔으면 한 틀의 폭으로 확정, 아니면 비운 채 둔다.
    층 배수를 곱한 합계(plan_counts)는 쓰지 않는다(기준층 한 장에 1개 × 2개 층도 2가 됨)."""
    for it in items:
        cand = getattr(it, "twin_candidate", None)
        if not cand or it.width:
            continue
        spots = [[t for t in tg if t[0] == it.code] for _f, _fl, tg in getattr(plan_counts, "plan_frames", None) or ()]
        per = [len(ts) for ts in spots if ts] or [0]
        if any(n != 2 for n in per):
            it.notes.append(f"폭 확정 못 함: 그림의 같은 틀은 2개인데 평면도 한 장(층)에 찍힌 부호는 {'·'.join(map(str, sorted(set(per))))}개 — 폭 비움, 확인")
            continue
        w, gap = cand
        # 두 부호의 사이가 그림의 틀 중심 간격(폭+띄움)과 비슷해야 부호 하나가 틀 하나(부호 하나가 두 틀 한 벌이면 이만큼 가까울 수 없음)
        far = [ts for ts in spots if ts and not (len(ts[0]) > 3 and 0.8 <= math.hypot(ts[0][3].cx - ts[1][3].cx, ts[0][3].cy - ts[1][3].cy) / (w + gap) <= 1.2)]
        if far:
            it.notes.append(f"폭 확정 못 함: 평면도의 두 부호 사이가 그림의 틀 간격 {w + gap:,} 과 달라 부호 하나가 틀 하나인지 알 수 없음 — 폭 비움, 확인")
            continue
        it.width = w
        it.notes = [n for n in it.notes if "폭 비움" not in str(n) and n != "치수 자동인식 실패" and "평면도 부호 수 확인" not in str(n)]
        it.notes.append(f"폭 {w:,} 확정(근거 두 가지): ① 일람표 그림에 같은 창틀 {w:,}×{it.height:,} 두 개를 {gap:,} 띄어 그림 "
                        f"② 평면도 {len(per)}장(층)마다 부호 2개가 그 간격으로 찍힘 → 틀 수와 같음. 일람표 개소 글은 다를 수 있음, 확인")
        log(f"  {it.code}: 띄어 그린 같은 틀 2개 = 평면도 한 장에 부호 2개 → 폭 {w:,}")


def split_figure(items, sheet):
    """한 가로 치수 사슬 그림이 틈(창틀 가로선이 건너가지 않는 구간)으로 토막 나 있고 토막마다 부호가 하나씩 적혀 있을 때."""
    by = {it.code.upper(): it for it in items}
    done = []
    for own in items:
        if not (own.width and own.region):
            continue
        l, t, r, b = own.region
        lab = {}                                        # 그림 안에 적힌 'n/AW' 표지 → 그 부호의 줄
        for u in sheet.texts:
            m = re.fullmatch(r"\s*(\d+[A-Z]?)\s*/\s*([A-Z]+)\s*", u.text or "")
            if m and l <= u.cx <= r and t <= u.cy <= b and f"{m.group(2)}-{m.group(1)}" in by:
                lab[f"{m.group(2)}-{m.group(1)}"] = u
        if len(lab) < 2 or own.code.upper() not in lab or max(u.cy for u in lab.values()) - min(u.cy for u in lab.values()) > 100:
            continue
        mates = [by[c] for c in lab]
        pos = {c: u.cx for c, u in lab.items()}
        f = _Fig(sheet, own.region)
        hs = sorted((d for d in f.dims if d["o"] == "h" and _val(d) < own.width), key=lambda d: _span(d)[0])
        if not hs or sum(map(_val, hs)) != own.width or any(abs(_span(p)[1] - _span(q)[0]) > TOL for p, q in zip(hs, hs[1:])):
            continue
        small = min(map(_val, hs))
        vs = [d for d in f.dims if d["o"] == "v"]
        if not vs:
            continue
        y0, y1 = min(_span(d)[0] for d in vs), max(_span(d)[1] for d in vs)

        def empty(d):
            a, c = _span(d)
            # 맨 위·아래 틀선(토막을 가로질러 긋기도 함)은 빼고 가운데 높이에서 가로선이 안 건너가야 틈
            return not any(y0 + (y1 - y0) * 0.2 < y < y1 - (y1 - y0) * 0.2 and min(q, c - 5) - max(p, a + 5) > (c - a) * 0.8 for y, p, q in f.H)

        gaps = [d for d in hs if _val(d) >= small * 2 and _val(d) <= 300 and empty(d)]
        if len(gaps) != len(mates) - 1:
            continue
        blocks, cur = [], []
        for d in hs:
            if any(d is g for g in gaps):
                blocks.append(cur)
                cur = []
            else:
                cur.append(d)
        blocks.append(cur)
        if not all(blocks):
            continue
        ext = [(_span(bk[0])[0], _span(bk[-1])[1]) for bk in blocks]
        pick = []
        for a, c in ext:
            inb = [o for o in mates if a <= pos[o.code.upper()] <= c]
            if len(inb) != 1:
                pick = None
                break
            pick.append(inb[0])
        if not pick or any(o is d for o in pick for d in done):
            continue
        qs = {_qty(o) for o in pick} - {None}
        if qs != {1} or any(_written(o) for o in pick):        # 토막은 부호마다 1개 → 적힌 개소가 1 이어야 함
            continue
        heights = []
        for a, c in ext:                                # 토막 높이 = 토막 안 세로 창틀(양 끝 겹선 안쪽) 길이의 가운데값이 적힌 세로 치수와 맞을 때만
            hh = sorted(q - p for x, p, q in f.V if a + 20 < x < c - 20 and p >= y0 - TOL and q <= y1 + TOL and q - p > (y1 - y0) * 0.6)
            val = [v for v in [_val(d) for d in vs] + [int(round(y1 - y0))] if hh and abs(v - hh[len(hh) // 2]) <= TOL]     # 이어진 치수 전체도
            got = val[0] if val else None
            was = next(o for o in pick if a <= pos[o.code.upper()] <= c).height
            # 부분 치수(창짝)보다 큰 앞 높이의 선이 토막 안에 둘 이상 있으면 앞 값
            if got and was and was > got + TOL and sum(abs((q - p) - was) <= TOL and a - TOL <= x <= c + TOL for x, p, q in f.V) >= 2:
                got = None
            heights.append(got)
        for o, (a, c), bk, hh in zip(pick, ext, blocks, heights):
            w = sum(map(_val, bk))
            o.fig_seg = (a, c)                          # 이 부호 토막의 가로 범위(문짝을 부호별로 가를 때)
            old = f"{o.width or '-'}×{o.height or '-'}"
            o.width = w
            if hh:
                o.height = hh
            o.notes = [n for n in o.notes if not re.search(r"치수 자동인식 실패|그림을 같이 씀|창대 높이로 보고 제외|끝자리가 5mm", str(n))]
            o.notes.append(f"한 그림을 {'·'.join(p.code for p in pick)} 가 나눠 씀: 부호가 적힌 토막의 폭 {w:,}(치수 {'+'.join(f'{_val(d):,}' for d in bk)})"
                           + (f"×높이 {hh:,}" if hh else ", 높이는 앞에 읽은 값")
                           + f". 토막 사이 {'·'.join(f'{_val(g):,}' for g in gaps)} 띠는 넣지 않음(읽기 전 {old}), 확인")
        done += pick
    return done


# ── 5. 커튼월 조각 규격 ──────────────────────────────────────────
def _big(it, f):
    """(x0, y0): 폭·높이 치수의 시작점. 둘 다 치수로 있을 때만. 전체 폭의 시작점을 모르면 x0 는 None."""
    if not (it.width and it.height and it.width >= 6000 and it.height >= 6000):
        return None
    ws = [d for d in f.dims if d["o"] == "h"]
    vs = [d for d in f.dims if d["o"] == "v"]
    if not ws or not vs:
        return None

    def start(ds, size):
        """전체 치수의 시작점. 없으면 치수들이 덮는 길이가 그 크기일 때만(남의 치수가 섞이면 None)."""
        whole = [_span(d)[0] for d in ds if abs(_val(d) - size) <= 1 and _sized(d)]
        lo = min(_span(d)[0] for d in ds)
        return min(whole) if whole else lo if abs(max(_span(d)[1] for d in ds) - lo - size) <= max(5, size * 0.01) else None

    y0 = start(vs, it.height)
    if y0 is None:
        return None
    x0 = start(ws, it.width)          # 폭 칸은 한 띠의 폭일 수 있다(marked_band 는 x0 를 쓰지 않음)
    return x0, y0


def _bounds(f, o):
    """치수 사슬의 눈금(그 방향 치수들의 양 끝)."""
    return [v for d in f.dims if d["o"] == o and abs((_span(d)[1] - _span(d)[0]) - _val(d)) <= max(5, _val(d) * 0.01) for v in _span(d)]


def notch(it, f, sheet):
    """바깥 세로 창틀이 중간에서 끊기고 그 안쪽이 아무 선도 없이 비어 있는 ㄷ자 모양 → 바깥 네모에서 빈자리를 뺀 조각."""
    o = _big(it, f)
    if not o or o[0] is None or _written(it):        # 바깥 네모의 왼쪽 끝을 모르면 빈자리를 빼지 않음
        return
    x0, y0 = o
    W, H = it.width, it.height
    x1, y1 = x0 + W, y0 + H
    inb = lambda a, b: a >= y0 - 150 and b <= y1 + 150
    V = [(x, a, b) for x, a, b in f.V if x0 - 50 <= x <= x1 + 50 and inb(a, b)]
    Hs = [(y, a, b) for y, a, b in f.H if a >= x0 - 150 and b <= x1 + 150 and y0 - 50 <= y <= y1 + 50]
    found, doubts = [], []
    for side in ("L", "R"):
        edge = x0 if side == "L" else x1
        iv = _union([(a, b) for x, a, b in V if abs(x - edge) <= 80])
        for (_, g0), (g1, _) in zip(iv, iv[1:]):
            if g1 - g0 < 2000:
                continue
            cross = [x for x, a, b in V if abs(x - edge) > 80 and min(b, g1) - max(a, g0) > 300]
            if not cross:
                continue
            xn = min(cross) if side == "L" else max(cross)
            nw = abs(xn - edge)
            lo, hi = sorted((edge, xn))
            if nw < 2000 or nw > W * 0.6 or _v_cover_list(V, xn, g0, g1) < 0.97:
                continue
            if any(lo - 40 <= x <= hi - 80 and min(b, g1 - 60) - max(a, g0 + 60) > 100 for x, a, b in V) and side == "L":
                continue
            if any(lo + 80 <= x <= hi + 40 and min(b, g1 - 60) - max(a, g0 + 60) > 100 for x, a, b in V) and side == "R":
                continue
            if any(g0 + 60 < y < g1 - 60 and min(b, hi - 80) - max(a, lo + 80) > 100 for y, a, b in Hs):
                continue
            if any(lo + 80 < u.cx < hi - 80 and g0 + 60 < u.cy < g1 - 60 and re.fullmatch(r"\s*[FG]\d?\s*", u.text or "") for u in sheet.texts):
                continue
            if not all(_cover([(a, b) for y, a, b in Hs if abs(y - g) <= 40], lo + 80, hi - 80) >= 0.9 for g in (g0, g1)):
                continue
            inner = lambda px, py: lo + 80 < px < hi - 80 and g0 + 60 < py < g1 - 60
            doubt = any(min(c, hi - 80) - max(a, lo + 80) > 100 and min(d, g1 - 60) - max(b, g0 + 60) > 100 for a, b, c, d in f.D) \
                or any(inner(u.cx, u.cy) and re.search(r"[가-힣A-Za-z]", str(u.text or "")) for u in sheet.texts)
            hx, vy = _bounds(f, "h"), _bounds(f, "v")
            xx = [v for v in hx if abs(v - xn) <= TOL]
            y_a = [v for v in vy if abs(v - g0) <= TOL]
            y_b = [v for v in vy if abs(v - g1) <= TOL]
            if doubt or not (xx and y_a and y_b):
                doubts.append(f"{'왼' if side == 'L' else '오른'}쪽에 창틀 선이 없는 자리(약 {nw:,.0f}×{g1 - g0:,.0f})가 있으나 "
                              + ("그 안에 글·사선이 있어" if doubt else "부분 치수로 크기가 닫히지 않아")
                              + f" 빼지 않음 → 바깥 네모 {W:,}×{H:,} 그대로, 면적 과다 가능")
                continue
            nw_, top = int(round(abs(xx[0] - edge))), int(round(y_a[0] - y0))
            low = H - int(round(y_b[0] - y0))
            if top <= 0 or low <= 0:
                continue
            found.append(([(W - nw_, H), (nw_, top), (nw_, low)],
                          f"일람표 그림에서 바깥 세로 창틀이 끊기고 창틀·창살이 하나도 없는 빈자리({nw_:,}×{H - top - low:,}, {'왼' if side == 'L' else '오른'}쪽)를 뺀 조각"))
    if len(found) == 1 and not doubts:
        _pieces(it, *found[0])
    elif found:
        it.notes.append(f"창틀 선이 없는 자리가 {len(found) + len(doubts)}곳 — 조각으로 확정하지 않음 → 바깥 네모 {W:,}×{H:,} 그대로, 면적 과다 가능")
    elif doubts:
        it.notes.append(doubts[0])


def _v_cover_list(V, x, a, b):
    return _cover([(p, q) for xx, p, q in V if abs(xx - x) <= TOL * 2], a, b)


_NOT_PANE = re.compile(r"\s*(?:CON['’]?C|R\.?C\.?|콘크리트|벽체?|기둥|조적벽?|슬라브|SLAB|WALL|COL(?:UMN)?\.?|(?:지하|지상|B|R|PH)?\s*\d{0,2}\s*(?:층|\.?\s*F\.?\s*L\.?)|EQ\.?|(?:GL|SL|EL)\.?\s*[+\-±]\s*[\d,.]+)\s*", re.I)


def marked_band(it, f, sheet):
    """모든 유리 칸에 F·G 표시가 있는 띠 모양 커튼월: 창틀 선이 그려진 칸만 더하고 가운데 빈 곳·바깥 빈 곳은 뺀다."""
    o = _big(it, f)
    if not o or _written(it):
        return
    x0, y0 = o
    y1 = y0 + it.height
    marks = [u for u in sheet.texts if f.l <= u.cx <= f.r and y0 < u.cy < y1 and re.fullmatch(r"\s*F\s*", u.text or "")]
    if len(marks) < 10:
        return
    V = [(x, a, b) for x, a, b in f.V if a >= y0 - 100 and b <= y1 + 100]
    H = [(y, a, b) for y, a, b in f.H if y0 - 50 <= y <= y1 + 50]
    cells = []
    for u in marks:
        le = [x for x, a, b in V if x < u.cx - 20 and a <= u.cy <= b]
        ri = [x for x, a, b in V if x > u.cx + 20 and a <= u.cy <= b]
        up = [y for y, a, b in H if y < u.cy - 20 and a <= u.cx <= b]
        dn = [y for y, a, b in H if y > u.cy + 20 and a <= u.cx <= b]
        if not (le and ri and up and dn):
            return
        c = (max(le), max(up), min(ri), min(dn))
        if c[2] - c[0] > 4000 or c[3] - c[1] > 4000:
            return
        # 유리 선에서 바깥 틀선(150 안쪽의 겹선)까지 넓힌다
        cells.append((min([x for x, a, b in V if c[0] - 150 <= x <= c[0] and a <= u.cy <= b]),
                      min([y for y, a, b in H if c[1] - 150 <= y <= c[1] and a <= u.cx <= b]),
                      max([x for x, a, b in V if c[2] <= x <= c[2] + 150 and a <= u.cy <= b]),
                      max([y for y, a, b in H if c[3] <= y <= c[3] + 150 and a <= u.cx <= b])))
    gap = 200.0                                          # 창틀(겹선) 두께까지는 이웃 칸과 붙은 것
    X0 = min(c[0] for c in cells)
    X1 = max(c[2] for c in cells)
    # 창틀 선은 모두 칸 언저리에 있어야 한다(표시 없는 유리 칸이 있으면 그 선이 밖에 남는다)
    def near(px, py):
        return any(c[0] - gap <= px <= c[2] + gap and c[1] - gap <= py <= c[3] + gap for c in cells)
    # 칸에 닿지 않는 선(키맵·범례)은 보지 않는다. 칸에 닿은 선이 칸 밖으로 뻗으면 표시 없는 유리 칸일 수 있어 그만둔다
    for x, a, b in V:
        pts = [near(x, a + (b - a) * k / 8) for k in range(9)]
        if b - a > 300 and any(pts) and not all(pts):
            return
    for y, a, b in H:
        pts = [near(a + (b - a) * k / 8, y) for k in range(9)]
        if b - a > 300 and any(pts) and not all(pts):
            return
    # 칸 밖의 닫힌 칸에 글자(유리·문·루버 표시 등, 숫자만인 글은 아님)가 있으면 F 칸만 더할 수 없다. 벽·기둥·층 글은 창이 아니다
    for u in sheet.texts:
        if f.l <= u.cx <= f.r and y0 < u.cy < y1 and re.search(r"[A-Za-z가-힣]", u.text or "") and not _NOT_PANE.fullmatch(u.text or "") \
                and not near(u.cx, u.cy) \
                and any(x < u.cx and a <= u.cy <= b for x, a, b in V) and any(x > u.cx and a <= u.cy <= b for x, a, b in V) \
                and any(y < u.cy and a <= u.cx <= b for y, a, b in H) and any(y > u.cy and a <= u.cx <= b for y, a, b in H):
            it.notes.append(f"F 칸 밖에 '{u.text.strip()}' 표시 칸이 있어 F 칸만 더한 띠 조각으로 확정하지 않음, 확인")
            return
    # 가로 띠로 자르기
    ys = sorted({y0, y1} | {c[1] for c in cells} | {c[3] for c in cells})
    edges = [y0]
    for v in ys[1:]:
        if v - edges[-1] > gap:
            edges.append(v)
    edges[-1] = y1
    marks_y = [v for d in f.dims if d["o"] == "v" for v in _span(d)]
    edges = [min((v for v in marks_y if abs(v - e) <= gap), key=lambda v: abs(v - e), default=e) for e in edges]
    if any(b - a < 10 for a, b in zip(edges, edges[1:])):      # 두 경계가 한 치수 끝에 겹쳐 붙음 → 높이를 모름
        return
    bands = []
    for a, b in zip(edges, edges[1:]):
        m = (a + b) / 2
        iv = []
        for p, q in sorted((c[0], c[2]) for c in cells if c[1] - gap / 2 <= m <= c[3] + gap / 2):
            if iv and p <= iv[-1][1] + gap:
                iv[-1][1] = max(iv[-1][1], q)
            else:
                iv.append([p, q])
        if not iv:
            return
        key = [(round(p, -2), round(q, -2)) for p, q in iv]
        if bands and bands[-1][0] == key:
            bands[-1][2] = b
        else:
            bands.append([key, a, b, iv])
            bands[-1] = [key, a, b, iv]
    dims = [d for d in f.dims if d["o"] == "h"]
    pcs, used = [], set()
    for _key, a, b, iv in bands:
        hh = int(round((b - a) / 10.0)) * 10
        for p, q in iv:
            w = q - p
            hit = [d for d in dims if abs(_val(d) - w) <= gap and abs(_span(d)[0] - p) <= gap and abs(_span(d)[1] - q) <= gap]
            if hit and w > 4000:                        # 그 띠 자리에 걸린 치수만
                d = min(hit, key=lambda d: (abs(_val(d) - w), id(d) in used))     # 폭이 같은 위·아래 띠는 저마다의 치수를
                w = _val(d)
                used.add(id(d))
            pcs.append((int(round(w / 10.0)) * 10, hh))
    area = sum(a * b for a, b in pcs)
    bbox = (X1 - X0) * it.height
    if len(used) < 2 or len(pcs) < 3 or area > bbox * 0.6:          # 따로 적힌 띠 총치수 둘 이상이 칸 폭 합과 맞고, 빈 곳이 클 때만
        return
    full = int(round((X1 - X0) / 10.0)) * 10
    why = f"일람표 그림의 F 표시 칸 {len(marks)}개만 더한 띠 모양(그림 전체 {full:,}×{it.height:,}, 창틀 없는 곳은 뺌; 적힌 띠 치수와 칸 폭 합이 맞음)"
    if _rule(sheet, "띠조각_폭칸전체") and it.width and it.width != full:
        old = it.width
        _pieces(it, pcs, why)
        # 폭 칸은 조각 면적을 실제로 쓸 때만 pieces.apply 가 넓힌다(조각 규격을 끄면 W×H 면적이 커지지 않게)
        it.b68_pieces["full"] = full
        it.b68_pieces["band"] = any(abs(p - old) <= 10 for p, _ in pcs)
        return
    _pieces(it, pcs, why)


def _pieces(it, pcs, why):
    it.b68_pieces = {"pieces": pcs, "w": it.width, "h": it.height, "src": why}


# ── 메모만 ─────────────────────────────────────────────────────
def notes_only(it, f, sheet):
    s = _spec(it)
    m = re.search(r"([\d\-]+)\s*/\s*([A-Z]+)\s*는\s*양\s*여닫이", s)
    if m and it.code.upper() == f"{m.group(2)}-{m.group(1)}" and it.width and it.width < 1500:
        it.notes.append(f"일람표 글에 '{it.code} 는 양여닫이문' 이라 적혔으나 그림·치수는 한 짝 폭 {it.width:,} → 실제 폭은 평면도에서 확인(크기 확정 아님)")
    per = re.findall(r"지하\s*\d\s*[~\-]\s*\d\s*층\s*(\d,?\d{3})", s)
    vals = sorted({int(v.replace(",", "")) for v in per})
    if len(vals) >= 2 and it.height in vals:
        it.notes.append(f"층마다 높이가 다르다고 적힘({' / '.join(f'{v:,}' for v in vals)}) — 칸에는 {it.height:,} 하나만 냄, 층별 수량을 나눠 확인")
    if not (it.width and it.height and DOORCODE.match(it.code or "")):
        return
    for wd in _wdims(f, it.width):
        x0, x1 = _span(wd)
        vt = [_span(d)[0] for d in f.dims if d["o"] == "v" and _val(d) == it.height]
        if not vt:
            continue
        y0, y1 = min(vt), min(vt) + it.height
        low = [b - y1 for x, a, b in f.V if min(abs(x - x0), abs(x - x1)) <= 3 and abs(a - y0) <= 5 and 10 <= b - y1 <= 45]
        if len(low) >= 2 and not any("더 그려져" in str(n) for n in it.notes):
            it.notes.append(f"바깥 문틀 세로선이 치수 {it.height:,} 아래로 {int(round(max(low))):,} 더 그려져 있음(바닥선 아래까지) → 높이는 치수값 그대로(넣을지는 기준 미정)")
        sub = sorted((d for d in f.dims if d["o"] == "h" and x0 - TOL <= _span(d)[0] and _span(d)[1] <= x1 + TOL and _val(d) < it.width),
                     key=lambda d: _span(d)[0])
        if "자동문" in s and len(sub) == 2 and _val(sub[0]) == _val(sub[1]) and sum(map(_val, sub)) == it.width:
            empty = [d for d in sub if not any(_span(d)[0] + 15 < x < _span(d)[1] - 15 and a >= y0 - TOL and min(b, y1) - max(a, y0) > it.height * 0.4
                                               for x, a, b in f.V) and not _diag(f, _span(d)[0], _span(d)[1], y0, y1)]
            if len(empty) == 1:
                it.notes.append(f"자동문 그림: 문짝·세로틀이 그려진 곳은 한쪽 {_val(sub[0]):,} 뿐이고 다른 {_val(empty[0]):,} 안에는 선이 없음(바깥 테두리만, 문이 들어가는 벽 속 자리일 수 있음) "
                                f"→ {it.width:,}×{it.height:,} 그대로 둠, 확인")
                return
        if len(sub) <= 1 and 500 <= it.width <= 1600 and not any(re.fullmatch(r"\s*OPEN\s*", u.text or "", re.I) and x1 < u.cx <= x1 + it.width * 1.5 and y0 < u.cy < y1
                                                               for u in sheet.texts):          # 문 치수 하나만 있고 틀이 옆으로 더 그려짐
            ends = [b for y, a, b in f.H if abs(y - y0) <= TOL and a <= x1 + 200 and b >= x1 + it.width * 0.5 and a >= x0 - 200]
            far = [e for e in ends if _v_cover(f, e, y0, y1, top=y0) >= 0.9]
            if far:
                it.notes.append(f"치수는 {it.width:,} 만 적혔으나 창틀은 그 옆으로 이어져 그림 폭 약 {int(round((max(far) - x0) / 100.0)) * 100:,} → "
                                "폭을 확정하지 말고 평면도에서 확인")
                return


RULES = (("문아래턱제외", door_step), ("닫힌윗칸포함", closed_top), ("고정창아래빈띠", fixed_low), ("셔터가이드제외", shutter_guide),
         ("칸경계치수읽기", edge_width), ("띄어그린같은틀", twin_frames), ("커튼월빈자리조각", notch), ("커튼월표시칸조각", marked_band),
         ("크기확인표시", notes_only))


def apply(items, sheet):
    split = []
    if _rule(sheet, "한그림부호나눔"):
        keep = [(it, it.width, it.height, list(it.notes)) for it in items]
        try:
            split = split_figure(items, sheet)
        except Exception as e:
            for it, w, h, notes in keep:
                it.width, it.height, it.notes = w, h, notes
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"한 그림 부호 나눔 실패: {type(e).__name__}: {e}"]
    on = [(k, fn) for k, fn in RULES if _rule(sheet, k)]
    if not on:
        return
    for it in items:
        # 한 그림을 나눠 쓴 부호는 칸(region)에 남의 토막이 섞여 있어 다른 규칙을 적용하지 않는다
        if any(it is o for o in split):
            continue
        try:
            if not getattr(it, "region", None) or any(("90°" in str(n)) for n in it.notes):
                continue
            f = _Fig(sheet, it.region)
        except Exception as e:
            sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"{it.code} 크기 확인 실패: {type(e).__name__}: {e}"]
            continue
        for k, fn in on:
            keep = (it.width, it.height, list(it.notes), getattr(it, "b68_pieces", None))
            try:
                fn(it, f, sheet)
            except Exception as e:
                it.width, it.height, it.notes, it.b68_pieces = keep
                sheet.v67_errors = getattr(sheet, "v67_errors", []) + [f"{it.code} {k} 실패: {type(e).__name__}: {e}"]
