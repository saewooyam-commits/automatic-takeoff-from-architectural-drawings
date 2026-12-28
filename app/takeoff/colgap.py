"""v67 갈래 b1 (3): X표 없이 '기둥' 글만 적힌, 창틀이 그려지지 않은 치수 구간.

펼쳐 그린 일람표 그림에서 가로 치수 구간 하나에 안쪽 창틀 선이 없고 그 구간 안에 '기둥'·'기둥구간'·'벽체 구간' 글이 있으면
v59 의 X표 구간(glass_review.frameless)과 같은 자료 구조로 돌려준다 → pieces.apply_frameless 가 조각 규격·조각 합 면적으로 낸다(폭 칸은 그대로).
글이 치수 구간 밖이면(중심선 표시 등) 쓰지 않는다. 층마다 기둥 폭이 따로 적힌 그림('1~3층 W=1000')은 층별 개수를 여기서 알 수 없어 빼지 않고 표시만 한다.
근거: L현장중앙 SSD-12(폭 3,600 중 1,000 이 기둥), 저장 묶음의 다른 건물 3곳(`기둥`, `기둥구간`, `건식벽체 구간`). rules '일람표칸'.'기둥글구간제외'."""
import re

COL_WORDS = {"기둥", "기둥구간", "벽체구간", "건식벽체구간", "COLUMN"}
PART_WORDS = {"구간"}                       # '기둥' 아래 줄에 따로 적힌 '구간'
BY_FLOOR = re.compile(r"\d{1,2}\s*(?:~|-)\s*\d{1,2}\s*층\s*W\s*=\s*[\d,]{3,6}")
NOTE_KIND = "기둥글"


def _norm(s):
    return re.sub(r"\s+", "", s or "").upper()


ONE_SIDE = 0.75          # 구간 경계 한쪽만 넘긴 글이라도 길이의 이 비율 이상이 구간 안에 있으면 그 구간의 글로 본다
EDGE = 5                 # 구간 경계선 자신으로 보는 여유. 이보다 안쪽의 세로선은 구간 안의 선이다
ROW_SEP = 1.5            # 가로선 두 줄을 다른 줄로 세는 최소 간격


def _clip_len(seg, x0, y0, x1, y1):
    """선분이 네모 안에 든 길이."""
    a, b, c, d = seg
    t0, t1 = 0.0, 1.0
    for p_, q_ in ((-(c - a), a - x0), (c - a, x1 - a), (-(d - b), b - y0), (d - b, y1 - b)):
        if p_ == 0:
            if q_ < 0:
                return 0.0
            continue
        r_ = q_ / p_
        if p_ < 0:
            t0 = max(t0, r_)
        else:
            t1 = min(t1, r_)
    return max(0.0, t1 - t0) * ((c - a) ** 2 + (d - b) ** 2) ** 0.5


def _pos(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def _total(it):
    """세어지고 있는 수량(양수인 숫자만): 총 개수, 없으면 층별 합. 없으면 0."""
    q = getattr(it, "qty", None)
    if _pos(q):
        return q
    return sum(v for v in (getattr(it, "qty_by_floor", None) or {}).values() if _pos(v))


def _refs(it):
    out = []
    for n in getattr(it, "notes", None) or []:
        m = REF_NOTE.search(str(n))
        if m:
            out += REF_CODE.findall(m.group(1)[:200])
    return list(dict.fromkeys(out))


def find(sh, region, width, height, tol=20):
    """반환: frameless 와 같은 dict(+ kind='기둥글') / {'hold': 까닭} / None(해당 없음)."""
    from . import glass_review as G
    if not width or not height or sh is None or not region or len(region) < 4 or sh.texts is None or sh.segments is None:
        return None
    l, t, r, b = region[:4]
    inreg = [v for v in sh.texts if l <= v.cx <= r and t <= v.cy <= b and (v.text or "").strip()]      # 칸 안 글·사선은 한 번만 거른다(검토자 검수 13)
    words = [v for v in inreg if _norm(v.text) in COL_WORDS]
    if not words:
        return None
    diag = [q for q in sh.segments if abs(q[0] - q[2]) >= 5 and abs(q[1] - q[3]) >= 5
            and max(q[0], q[2]) > l and min(q[0], q[2]) < r and max(q[1], q[3]) > t and min(q[1], q[3]) < b]
    groups, problems = G._dim_groups(sh, region)
    if not groups or problems:
        return None
    if abs(sum(g["total"] for g in groups) - width) > 2:
        return None
    rows = {}
    for g in groups:
        cov = [G._vcover(sh, x, g["y"], g["y"] + height + 3000) or G._vcover(sh, x, g["y"], g["y"] + height + 3000, tol=G.END_TOL)
               for x in (g["l"], g["r"])]
        if not all(cov) or any(abs((c[1] - c[0]) - height) > 5 for c in cov) or abs(cov[0][0] - cov[1][0]) > 5:
            return None                     # 그림 줄의 창틀 위·아래를 부호 높이로 못 읽으면 앞 버전 그대로
        if g["band"] in rows and (abs(rows[g["band"]][0] - cov[0][0]) > 5 or abs(rows[g["band"]][1] - cov[0][1]) > 5):
            return None
        rows[g["band"]] = cov[0]
    out = {"excluded": [], "conflict": [], "unsure": [], "gapx": [], "pieces": [], "rows": rows, "dup": [], "kind": NOTE_KIND}
    try:
        xb = G.xmark_list(sh, region, True)
    except Exception:
        xb = []
    used, seen = set(), set()
    em = min(tol, EDGE)
    for v in words:
        hit = [(a, bb, val, g) for g in groups for a, bb, val in g["leaves"]
               if a + 5 < v.cx < bb - 5 and rows[g["band"]][0] + 5 < v.cy < rows[g["band"]][1] - 5]
        if len(hit) != 1:
            continue                        # 글이 치수 구간(창틀 높이 안) 밖: 쓰지 않는다
        a, bb, val, g = hit[0]
        ft, fb = rows[g["band"]]
        key = (g["band"], round(a), round(bb))
        if key in used or key in seen:
            continue
        seen.add(key)
        why = []
        w_, h_ = bb - a, fb - ft
        # 검토자 2차 b1s-3: 구간 경계에서 20 안쪽에 그린 안쪽 틀선도 본다(경계선 자신과 가를 수 있는 5 안쪽부터)
        if any(a + em < pos < bb - em and min(hi, fb) - max(lo, ft) > 0.3 * h_ for pos, lo, hi in G.vruns(sh, a + em, bb - em)):
            why.append("구간 안에 창틀 세로선이 있음")
        if any(min(hi, bb) - max(lo, a) > 0.3 * w_ for pos, lo, hi in G.hruns(sh, ft + G.CELL_GAP + 1e-6, fb - G.CELL_GAP - 1e-6)):
            why.append("구간 안에 중간 가로틀이 있음")
        # 검토자 검수 5(2026-12-26): 창틀 위·아래 가로선이 이 구간을 끊김 없이 지나가면 기둥 앞을 지나가는 창이다(창틀이 없는 구간이 아님).
        # 바깥 선 한 줄만 지나가는 것은 벽 개구부 위 선·바닥선일 수 있다(L현장중앙 SSD-12: 바깥 선은 지나가고 60 안쪽 틀선은 기둥에서 끊김).
        # 위나 아래에서 틀 두께 안의 두 줄(바깥 선 + 안쪽 틀선)이 함께 지나가면 창틀이 이어진 것으로 본다
        # 검토자 2차 b1s-3: 줄은 5 단위로 묶지 않고 1.5 넘게 떨어지면 다른 줄로 세고, 구간 폭의 80% 를 덮으면 지나가는 선으로 본다(모서리가 떨어진 안쪽 틀선)
        for y0_, y1_ in ((ft - tol, ft + G.CELL_GAP), (fb - G.CELL_GAP, fb + tol)):
            ps_ = sorted(pos for pos, lo, hi in G.hruns(sh, y0_, y1_) if min(hi, bb) - max(lo, a) >= 0.8 * w_)
            if sum(1 for i_, pos in enumerate(ps_) if i_ == 0 or pos - ps_[i_ - 1] > ROW_SEP) >= 2:
                why.append("창틀 위·아래 틀선(두 줄)이 구간을 끊김 없이 지나감(기둥 앞을 지나가는 창일 수 있음)")
                break
        # 그 구간을 꼭 채우는 X표(네 모서리를 잇는 두 대각선)는 같은 뜻의 표시라 사선으로 치지 않는다(S/105 SSW-1: X표 + '기둥')
        xbox = [q for q in (xb or ()) if abs(q[0] - a) <= tol and abs(q[2] - bb) <= tol and abs(q[1] - ft) <= tol and abs(q[3] - fb) <= tol]
        for sx, sy, ex, ey in diag:
            # 검토자 2차 b1s-3: 옆 칸에서 넘어온 사선도 이 구간 안을 지나가면(구간 안에 든 길이가 폭·높이의 작은 쪽 30% 이상) 사선이다
            if min(sx, ex) < bb - tol and max(sx, ex) > a + tol \
                    and min(sy, ey) < fb - tol and max(sy, ey) > ft + tol \
                    and (all(a - tol <= px <= bb + tol for px in (sx, ex))
                         or _clip_len((sx, sy, ex, ey), a + tol, ft + tol, bb - tol, fb - tol) >= 0.3 * min(w_, h_)) \
                    and not any(G._on_diag((sx, sy, ex, ey), q, 3) for q in xbox):
                why.append("구간 안에 사선(열림 표시 등)이 있음")
                break
        for u in inreg:
            if u is v or not (a + 5 < u.cx < bb - 5 and ft + 5 < u.cy < fb - 5):
                continue
            if (u.x0 < a - 5) != (u.x1 > bb + 5) and min(u.x1, bb) - max(u.x0, a) < ONE_SIDE * (u.x1 - u.x0):
                continue                    # 구간 경계 한쪽에만 걸친 글(옆 칸을 가리키는 지시선 글 '강화도어 12T')은 이 구간의 글이 아니다. 양쪽을 다 넘는 글은 좁은 칸 가운데에 적힌 이 구간의 글이다.
                                            # 검토자 2차 b1s-3: 한쪽만 넘겼어도 글의 대부분이 이 구간 안에 있으면 이 구간의 글이다
            s = _norm(u.text)
            if s in COL_WORDS or s in PART_WORDS:
                continue
            why.append(f"구간 안에 다른 글 '{u.text.strip()[:20]}'")      # 아는 글(기둥·구간)뿐일 때만 뺀다
            break
        if why:
            out["unsure"].append(((a, ft, bb, fb), val, "'기둥' 글 구간을 빼지 않음: " + "; ".join(why)))
            continue
        out["excluded"].append((a, ft, bb, fb, val, "ex", g["y"], g["band"]))
        used.add(key)
    if not out["excluded"]:
        return out if out["unsure"] else None
    if any(BY_FLOOR.search(u.text or "") for u in inreg):
        ex = "·".join(f"{int(round(e[4])):,}" for e in sorted(out["excluded"]))
        return {"hold": f"'기둥' 글이 적힌 창틀 없는 구간 {ex} 이 폭에 들어 있으나 층마다 기둥 폭이 따로 적혀 있음 → 층별 개수를 일람표만으로 못 갈라 빼지 않음(창 크기는 총폭 그대로, 과다 가능)"}
    # 같은 그림 줄에 창호 구간이 남아야 한다
    leaves = [(a, bb, val, g) for g in groups for a, bb, val in g["leaves"]]
    for bi in {k[0] for k in used}:
        if not any(g["band"] == bi and (bi, round(a), round(bb)) not in used for a, bb, val, g in leaves):
            return None
    pcs = []
    for bi in sorted({g["band"] for g in groups}):
        cur, prev = 0, None
        for a, bb, val in sorted((a, bb, val) for a, bb, val, g in leaves if g["band"] == bi):
            if (bi, round(a), round(bb)) in used:
                if cur:
                    pcs.append(cur)
                cur, prev = 0, bb
                continue
            if prev is not None and a - prev > 2 and cur:
                pcs.append(cur)
                cur = 0
            cur += int(round(val))
            prev = bb
        if cur:
            pcs.append(cur)
    ex_sum = sum(int(round(e[4])) for e in out["excluded"])
    if abs(sum(pcs) + ex_sum - width) > 3:
        return None
    out["pieces"] = [(p, int(round(height))) for p in pcs]
    return out


BLANK_MIN = 300          # 이보다 좁은 표시 없는 구간(굵은 틀·모서리 200 등)은 알리지 않는다


def blank_note(sh, region, width, height, tol=20):
    """글도 X표도 없지만 기둥일 수 있는 구간을 알리는 글(수량·크기는 그대로) 또는 None.
    T현장 SSD-108: 가로 치수 3,250 | 700 | 3,250 … 에서 700 구간에는 하위 치수·F 표시·창틀 세로선이 모두 없다(1층 평면도에서는 기둥).
    일람표만으로는 기둥인지 알 수 없어 빼지 않고, 평면도에서 볼 자리로만 적는다.
    조건: 가로 치수 묶음들의 합 = 폭, 그 묶음은 하위 치수가 없고 폭 BLANK_MIN 이상, 그 구간 그림 안에 유리·고정 표시 글이 없고 안쪽 세로선이 없다,
    다른 묶음 둘 이상에는 하위 치수와 유리·고정 표시가 있다."""
    from . import glass_review as G
    from .size_v67 import pane_marks
    if not width or not height or sh is None or not region or len(region) < 4 or sh.texts is None or sh.segments is None:
        return None
    groups, problems = G._dim_groups(sh, region)
    if not groups or problems or len(groups) < 3 or abs(sum(g["total"] for g in groups) - width) > 2:
        return None
    l, t, r, b = region[:4]
    full, blank = 0, []
    for g in groups:
        y0 = g["y"]
        marks = pane_marks(sh, g["l"] + 5, g["r"] - 5, y0, min(b, y0 + height + 3000))
        if len(g["leaves"]) >= 2 and marks:
            full += 1
        elif len(g["leaves"]) == 1 and not marks and g["total"] >= BLANK_MIN:
            if any(g["l"] + tol < pos < g["r"] - tol and hi - lo > 0.3 * height
                   for pos, lo, hi in G.vruns(sh, g["l"] + tol, g["r"] - tol) if lo < y0 + height + 3000 and hi > y0):
                continue
            if any(g["l"] + 5 < u.cx < g["r"] - 5 and y0 < u.cy < min(b, y0 + height + 3000) and (u.text or "").strip() for u in sh.texts):
                continue
            blank.append(int(round(g["total"])))
    if full < 2 or not blank or max(blank) > 0.5 * max(g["total"] for g in groups):
        return None
    cnt = {}
    for v in blank:
        cnt[v] = cnt.get(v, 0) + 1
    ex = "·".join(f"{v:,}×{n}" if n > 1 else f"{v:,}" for v, n in sorted(cnt.items()))
    return (f"일람표 그림의 가로 치수 구간 {ex} 에는 창틀 선·유리(고정) 표시·하위 치수가 없음(합 {sum(blank):,}, 높이 {height:,} 이면 {sum(blank) * height / 1e6:.2f}㎡/개): "
            "기둥·벽 자리일 수 있으나 일람표에 글·X표가 없어 빼지 않음 → 폭은 총폭 그대로, 평면도에서 볼 것")


REF_NOTE = re.compile(r"그림 칸 안의 다른 부호 (.+?) 는 그림 속 참조 표시로 보고")
REF_CODE = re.compile(r"([A-Za-z가-힣]{1,5}-?\d{1,3}[A-Za-z]?(?:-\d{1,2})?)\(\d+곳\)")
DOOR_KIND = "문자리"
DOOR_TYPE = re.compile(r"^(?!.*W)[A-Z]{0,3}D$")      # 문 부호 종류(SSD·AD·SD·FSD·PD …). 'D' 가 든 다른 말(WINDOW·SLIDING·WD·DW)은 문으로 치지 않는다(검토자 검수 3)


def _plan_fig(sh, region, g, code, y0, y1):
    """치수 줄 g 의 그림 자리(폭 g, 높이 y0~y1: 치수 줄에서 그 그림 세로선 끝까지) 안에 그 문 부호(한 글이거나 종류 글과 번호 글이 위아래로)가
    찍혀 있고 고정 표시(F 등)가 하나도 없으면 평면 그림으로 본다. 위·아래 다른 그림의 글은 보지 않는다."""
    from .size_v67 import pane_marks
    m = re.match(r"^([A-Z]+)-?(\w+)$", _norm(code).upper())
    l, t, r, b = region[:4]
    t, b = max(t, y0), min(b, y1)
    if not m or pane_marks(sh, g["l"], g["r"], t, b):
        return False
    us = [(u, _norm(u.text).upper()) for u in sh.texts if g["l"] <= u.cx <= g["r"] and t <= u.cy <= b and (u.text or "").strip()]
    if any(w in (m.group(1) + m.group(2), m.group(1) + "-" + m.group(2)) for _, w in us):
        return True
    return any(w == m.group(1) and any(n == m.group(2) and max(abs(v.cx - u.cx), abs(v.cy - u.cy)) <= 4 * max(1.0, u.y1 - u.y0) for v, n in us) for u, w in us)


def door_spot(it, by_code, tol=20):
    """v67 (9): 창 그림 가운데의 문 자리가 다른 부호의 문일 때 그 구간을 뺀다(N현장 AW-9: 펼친 입면 2,000 | 500+2,400+500 | 2,500 의 2,400 은
    평면 그림에 SSD-3 부호가 찍힌 문 자리이고 SSD-3 은 2,400×3,000 으로 따로 센다 → 그 자리를 AW-9 에도 넣으면 두 번 센다).
    조건(모두): 이 칸 그림 안에 다른 부호가 하나 찍혀 있다(일람표 판독이 '그림 속 참조 표시' 로 적어 둔 것), 그 부호는 문이고 크기를 읽었고 수량이 세어지고 있다,
    가로 치수 묶음들의 합 = 폭이고 그 부호의 폭과 같은 부분 치수가 딱 하나, 그 부호 높이 ≤ 이 창 높이, 그 구간 그림에 유리·고정 표시가 없고 문 열림 사선이 있다,
    다른 구간에는 유리·고정 표시가 있다. 반환: frameless 와 같은 dict(kind='문자리', ref=부호) 또는 None"""
    from . import glass_review as G
    from .size_v67 import pane_marks
    sh, region = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not region or len(region) < 4 or not it.width or not it.height or sh.texts is None or sh.segments is None:
        return None
    refs = _refs(it)
    if len(refs) != 1:
        return None
    other = by_code.get(refs[0])
    if other is None or other is it or not DOOR_TYPE.match((other.type or "").upper()) or not other.width or not other.height:
        return None
    # 검토자 2차 b1s-4: 문이 실제로(양수로) 세어지고 있고, 이 창의 수량보다 적지 않고, 같은 문을 참조하는 다른 창이 없을 때만
    if not _total(other) or _total(it) > _total(other):
        return None
    if any(x is not it and x is not other and refs[0] in _refs(x) for x in by_code.values()):
        return None
    if abs(other.height - it.height) > 5:
        return None                         # 문이 창보다 낮으면 문 위 칸(트랜섬)을 따로 가려야 하는데 그 근거를 여기서 읽지 않는다(검토자 검수 2)
    groups, problems = G._dim_groups(sh, region)
    if not groups or problems:
        return None
    if abs(sum(g["total"] for g in groups) - it.width) > 2:
        # 같은 칸의 평면 그림 치수(N현장 AW-9 의 3,300)는 뺀다: 끝이 맞닿아 이어진 묶음들의 합이 폭과 같은 줄이 딱 하나일 때만
        runs, cur = [], []
        for q in sorted(groups, key=lambda q: (q["band"], q["l"])):
            if cur and q["band"] == cur[-1]["band"] and abs(q["l"] - cur[-1]["r"]) <= 2:
                cur.append(q)
            else:
                if cur:
                    runs.append(cur)
                cur = [q]
        runs.append(cur)
        ok = [rn for rn in runs if abs(sum(q["total"] for q in rn) - it.width) <= 2]
        if len(ok) != 1:
            return None
        # 검토자 2차 b1s-4: 뺀 치수 줄이 평면 그림이 아니라 또 하나의 입면(양 끝에 창 높이의 절반 넘는 세로선)이면 이 폭이 무엇의 합인지 알 수 없다
        for q in groups:
            if any(q is x for x in ok[0]):
                continue
            covs = [c_ for c_ in (G._vcover(sh, x, q["y"], q["y"] + it.height + 3000) or G._vcover(sh, x, q["y"], q["y"] + it.height + 3000, tol=G.END_TOL)
                                  for x in (q["l"], q["r"])) if c_]
            if any(abs((c_[1] - c_[0]) - it.height) <= 5 for c_ in covs):
                return None                 # 검토자 n2-4: 세로선이 창 높이와 같으면 문 부호가 적혀 있어도 또 하나의 입면이다
            if covs and _plan_fig(sh, region, q, refs[0], q["y"], max(c_[1] for c_ in covs) + tol):
                continue                    # 그 문 부호가 찍힌 평면 그림(벽선이 창 높이의 절반을 넘어도 입면이 아니다. N현장 AW-9 의 3,300 × 2,520)
            if any(c_[1] - c_[0] >= 0.5 * it.height for c_ in covs):
                return None
        groups = ok[0]
    leaves = [(a, b, v, g) for g in groups for a, b, v in g["leaves"]]
    hit = [x for x in leaves if abs(x[2] - other.width) <= 2]
    if len(hit) != 1:
        return None
    a, b, val, g = hit[0]
    rows = {}
    for bi in sorted({q["band"] for q in groups}):          # 그림 줄마다 창틀 위·아래를 읽는다(검토자 검수 11: 다른 줄의 조각을 첫 줄의 높이에서 찾지 않는다)
        qs = [q for q in groups if q["band"] == bi]
        y = min(q["y"] for q in qs)
        cov = [G._vcover(sh, x, y, y + it.height + 3000) or G._vcover(sh, x, y, y + it.height + 3000, tol=G.END_TOL)
               for x in (min(q["l"] for q in qs), max(q["r"] for q in qs))]
        if not all(cov) or any(abs((c[1] - c[0]) - it.height) > 5 for c in cov) or abs(cov[0][0] - cov[1][0]) > 5:
            return None
        rows[bi] = cov[0]
    ft, fb = rows[g["band"]]
    l_, t_, r_, b_ = region[:4]
    inreg = [u for u in sh.texts if l_ <= u.cx <= r_ and t_ <= u.cy <= b_ and (u.text or "").strip()]
    if any(a - tol < u.cx < b + tol and ft < u.cy < fb for u in inreg):
        return None                         # 그 구간 그림 안에 글이 하나라도 있으면(고정 표시·'PJ'·유리 글 등) 다른 부호의 문 자리로 보지 않는다(검토자 검수 3)
    sw = [(min(sy, ey), max(sy, ey)) for sx, sy, ex, ey in sh.segments
          if max(sx, ex) >= a - tol and min(sx, ex) <= b + tol
          and abs(sx - ex) >= 5 and abs(sy - ey) >= 5 and a - tol <= min(sx, ex) and max(sx, ex) <= b + tol
          and ft - tol <= min(sy, ey) and max(sy, ey) <= fb + tol and abs(sy - ey) >= 0.2 * (fb - ft)]
    # 검토자 2차 b1s-1: 문 열림 사선은 둘 이상이 모여 문 높이의 대부분(70%)에 걸친다. 사선 하나·아래 절반뿐이면 여닫이·프로젝트 창일 수 있다
    if len(sw) < 2:
        return None
    s0, s1 = min(s_ for s_, _ in sw), max(e for _, e in sw)
    if s1 - s0 < 0.7 * (fb - ft) or s1 < fb - G.CELL_GAP:
        return None
    # 검토자 n2-1: 여닫이문의 두 사선은 옆변의 세로 가운데에서 만나 하나가 전체의 절반쯤이다. 사선 하나가 전체를 다 지나면(^·V·X) 위·아래로 여는 창(배연창)일 수 있다
    if any(e - s_ > 0.75 * (s1 - s0) for s_, e in sw):
        return None
    # 열림 사선이 차지하는 높이 안을 가로지르는 중간 가로틀이 있으면 한 짝 문 자리가 아니다(위 고정 + 아래 창).
    # 사선 위의 가로틀은 문 위 고정칸이다(N현장 AW-9: 문 2,370 + 위 고정칸 600 = SSD-3 의 높이 3,000)
    if any(min(hi, b) - max(lo, a) > 0.5 * (b - a) for pos, lo, hi in G.hruns(sh, s0 + G.CELL_GAP + 1e-6, fb - G.CELL_GAP - 1e-6)):
        return None
    rest = [x for x in leaves if x is not hit[0]]
    if not rest or not all(pane_marks(sh, p + 5, q - 5, rows[x["band"]][0], rows[x["band"]][1], inreg) for p, q, _, x in rest):
        return None
    pcs = []
    for bi in sorted({q["band"] for q in groups}):
        for q in sorted((q for q in groups if q["band"] == bi), key=lambda q: q["l"]):
            cur = 0
            for p, e, v in sorted(q["leaves"]):
                if q is g and abs(p - a) <= 2 and abs(e - b) <= 2:
                    if cur:
                        pcs.append(cur)
                    cur = 0
                    continue
                cur += int(round(v))
            if cur:
                pcs.append(cur)
    if abs(sum(pcs) + int(round(val)) - it.width) > 3:
        return None
    return {"excluded": [(a, ft, b, fb, val, "ex", g["y"], g["band"])], "conflict": [], "unsure": [], "gapx": [], "dup": [],
            "rows": rows, "pieces": [(p, int(round(it.height))) for p in pcs], "kind": DOOR_KIND, "ref": refs[0],
            "ref_size": (other.width, other.height)}
