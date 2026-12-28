"""v67 (2026-12-25) 트렌치: 글자 지시선·레이어 이름으로 수량을 낼 수 있는 선 고르기.

(가) 글자 지시선 덩어리(floor_metal._trench_follow)가 아래를 모두 만족할 때만 '지시선이 닿은 구간만(일부)' 수량
     - 갈림 없는 한 줄·단순 고리(또는 짧은 변이 W 인 닫힌 띠), 글에 W 가 있음, 창호평면도가 아님
     - 배수판 등 다른 글의 지시선 끝이 그 선에 닿지 않음
     - 벽·마감선(나란한 다른 선)이 W 만큼 떨어져 있는 구간이 길이의 80% 이상
(나) 선 레이어 이름이 트렌치(TRENCH 말고 TREN·TR 처럼 지금까지 전용 레이어로 안 읽던 이름)이고 트렌치 글자의 지시선이 그 레이어에 닿은 곳이
     있으면, 그 레이어의 선을 층마다 건축 평면도 한 장에서 읽는다. 커버 트렌치 띠·집수정과 겹치는 길이는 뺀다.
rules.json '자료추정'.'트렌치_지시선' 을 끄면 아무것도 하지 않는다."""
import math
import re
from collections import defaultdict

from . import floor_metal as FM
from ..tags import floor_sort_key

NAME_RE = re.compile(r"(?:^|[-_ $])(?:TREN|TR)(?:$|[-_ ])", re.I)          # 낱말 경계: STRENGTH·TREND 는 아님
OTHER_TXT = re.compile(r"배수|우수|측구|드레인|DRAIN|방수|마감|턱|단차|옹벽|경계|GUTTER|DECK|데크|레일|RAIL|관로|배관|닥트|덕트", re.I)
SKIP_LAYER = re.compile(r"DIM|IDEN|ANNO|TEXT|TAG|SYMB|HATCH|PATT|AXIS|CEN|지시|LEADER|LEAD|치수|중심", re.I)
BASE_PLAN = re.compile(r"평면")
NOT_BASE = re.compile(r"창호|확대|부분|코어|코아|계단|램프|화장실|천정|천장|구획|단열|방화|피난|상세|단면|일람|배치|조경|구조|설비|전기|철거|기존|소방|기계|통신|토목")


# 벽·기둥·콘크리트 이름의 레이어: 트렌치로 보지 않는다
WALL_LAYER = re.compile(r"(?:^|[-_ $])(?:A-?)?(?:WAL|COL|CONC)|WALL|벽|기둥|옹벽", re.I)
TREN_FULL = re.compile(r"(?:^|[-_ $])(?:TREN|TRENCH)(?:$|[-_ \d])|트렌치|트랜치", re.I)     # TR 두 글자만 든 이름은 다른 뜻일 수 있어 조건을 더 본다
TRENCH_EXACT = FM.TRENCH_LAYER                                  # 앞 버전이 이미 전용 레이어로 읽는 이름
OTHER_DISC = re.compile(r"^(?:E|S|M|P|F|EL|EP|EE|ME|ST|FP|L|LA|C|CV)[-_]", re.I)          # 전기·구조·설비·소방 레이어
NOT_PLAN_SHEET = re.compile(r"단면|일람|전개|입면|창호|설비|전기|소방|구조|천장|천정|철거|기존|기계|통신|토목|단열|방화|피난|조경")
SPLIT_SHEET = re.compile(r"(?<![\d:])[1-9]\s*/\s*[1-9](?!\d)|구\s*역|구\s*간|블\s*록|[동서남북]\s*측|\d\s*동(?!측)|[A-Z가나다라]\s*동(?!측)|ZONE|PART", re.I)


SHAPE_KEYS = ("tr_open", "tr_cutclosed", "tr_bent", "tr_rect", "tr_closed")


def rule(rules):
    J = (rules or {}).get("자료추정")
    if not isinstance(J, dict) or not J.get("사용"):
        return None
    r = J.get("트렌치_지시선")
    return r if isinstance(r, dict) and r.get("사용", True) else None


def is_base_plan(f):
    t = re.sub(r"\s", "", getattr(f, "title", "") or "")
    return bool(BASE_PLAN.search(t)) and not NOT_BASE.search(t)


def plan_title(title):
    """지시선 덩어리를 수량으로 볼 수 있는 도면인가: 평면도이고 단면·일람·전개·입면·창호 도면이 아님."""
    t = re.sub(r"\s", "", title or "")
    return "평면" in t and not NOT_PLAN_SHEET.search(t)


def self_paired(pieces, W, s):
    """덩어리 자신의 곧은 구간끼리 W(±10%) 떨어져 나란히 겹치는 길이가 전체의 10% 이상이면 양쪽 변을 함께 따라간 것."""
    runs = [(a, b, mm) for pts in pieces for a, b, mm in FM._tt_runs(pts, s) if mm >= 500]
    tot = sum(x[2] for x in runs)
    got = 0.0
    for i, (a, b, mm) in enumerate(runs):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        for c, d, m2 in runs[i + 1:]:
            if abs(ux * (d[1] - c[1]) - uy * (d[0] - c[0])) / math.hypot(d[0] - c[0], d[1] - c[1]) > 0.02:
                continue
            if not 0.9 * W <= abs(-uy * (c[0] - a[0]) + ux * (c[1] - a[1])) * s <= 1.1 * W:
                continue
            t0, t1 = sorted((ux * (c[0] - a[0]) + uy * (c[1] - a[1]), ux * (d[0] - a[0]) + uy * (d[1] - a[1])))
            got += max(0.0, min(L, t1) - max(0.0, t0)) * s
    return bool(tot) and 2 * got >= 0.1 * tot


def chunk_edges(G, es):
    return [(G.nodes[G.edges[e][0]][0], G.nodes[G.edges[e][0]][1], G.nodes[G.edges[e][1]][0], G.nodes[G.edges[e][1]][1]) for e in es]


def other_leader(ctx, f, segs, sl, edges, s):
    """이 덩어리에 끝이 닿는 다른 글(트렌치 아닌 배수판 등)의 지시선 → 그 글 또는 ''."""
    if not edges:
        return ""
    xs = [v for e in edges for v in (e[0], e[2])]
    ys = [v for e in edges for v in (e[1], e[3])]
    pad = 8000.0 / s
    x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    for t in f.texts:
        txt = t.text.strip()
        if not OTHER_TXT.search(txt) or FM.TR_TXT.search(txt) or not (x0 <= t.cx <= x1 and y0 <= t.cy <= y1):
            continue
        tip = FM._tt_leader(f, segs, sl, FM._label_box(f, t), s)[0]
        if tip is None:
            continue
        if any(FM._pt_seg(tip[0], tip[1], e) * s <= FM.TT_TIP_MM for e in edges):
            return txt[:30]
    return ""


def wall_cover(segs, sl, edges, pieces, W, s):
    """덩어리의 곧은 구간 가운데 W(±10%) 떨어진 나란한 선이 절반 이상 따라가는 구간의 길이 비율."""
    lo, hi = W * 0.9 / s, W * 1.1 / s
    own = {tuple(round(v, 1) for v in e) for e in edges}
    own |= {(e[2], e[3], e[0], e[1]) for e in own}
    cand = [q for q, L in zip(segs, sl) if not SKIP_LAYER.search(L or "") and math.hypot(q[2] - q[0], q[3] - q[1]) * s >= 200
            and tuple(round(v, 1) for v in q[:4]) not in own]
    tot = got = 0.0
    for pts in pieces:
        for a, b, mm in FM._tt_runs(pts, s):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if mm <= 200 or L <= 0:          # 200 이하 턱은 보지 않음(회사 기준 5-2)
                continue
            tot += mm
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            side = defaultdict(list)
            for q in cand:
                lq = math.hypot(q[2] - q[0], q[3] - q[1])
                if abs(ux * (q[3] - q[1]) - uy * (q[2] - q[0])) / lq > 0.02:
                    continue
                off = -uy * (q[0] - a[0]) + ux * (q[1] - a[1])
                if not lo <= abs(off) <= hi:
                    continue
                t0, t1 = sorted((ux * (q[0] - a[0]) + uy * (q[1] - a[1]), ux * (q[2] - a[0]) + uy * (q[3] - a[1])))
                t0, t1 = max(0.0, t0), min(L, t1)
                if t1 > t0:
                    side[off > 0].append((t0, t1))
            best = 0.0
            for iv in side.values():
                iv.sort()
                cur, acc = 0.0, 0.0
                for p, q_ in iv:
                    p = max(p, cur)
                    if q_ > p:
                        acc += q_ - p
                        cur = q_
                best = max(best, acc)
            got += min(best, L) * s          # 실제로 따라간 길이만
    return got / tot if tot else 0.0


def in_layer_row(ctx, f, tr, band, s):
    """레이어 줄(LAST_TREN)이 읽은 같은 층 평면도에 같은 기울기·같은 길이(3% 안)의 선이 있으면 같은 트렌치로 본다(덩어리 길이의 절반 이상)."""
    fl = set(ctx.info[id(f)]["fl"])
    others = []
    for g, lines, sc in FM.LAST_TREN:
        if id(g) in ctx.info and fl & set(ctx.info[id(g)]["fl"]):
            others += [(math.hypot(q[2] - q[0], q[3] - q[1]) * sc, math.atan2(q[3] - q[1], q[2] - q[0]) % math.pi) for q in lines]
    if not others:
        return False
    mine = []
    for pts in tr["pieces"]:
        for a, b, mm in FM._tt_runs(pts, s):
            if mm >= 500 and (not band or abs(mm - band[1]) <= 0.03 * band[1]):
                mine.append((mm, math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi))
    if not mine:
        return False

    def same(m, o):
        d = abs(m[1] - o[1])
        return min(d, math.pi - d) <= 0.0175 and abs(m[0] - o[0]) <= 0.03 * m[0]
    return sum(m[0] for m in mine if any(same(m, o) for o in others)) >= 0.5 * sum(m[0] for m in mine)


def judge(ctx, group, layers, jog_mm=200.0):
    """글자 지시선 덩어리 하나 → (수량으로 낼 길이 mm 또는 None, 까닭·근거 글)."""
    r0 = group[0]
    f, G, tr, s, W = r0["f"], r0["G"], r0["tr"], r0["s"], r0["W"]
    if re.search(r"창호", getattr(f, "title", "") or ""):
        return None, "창호평면도의 선"
    if not plan_title(getattr(f, "title", "")):
        return None, "평면도가 아닌 도면의 선"
    if not s or s <= 0:
        return None, "축척 모름"
    if not W:
        return None, "글에 W 가 없음"
    band = tr["band"]
    if not band and tr["kind"] not in ("한 줄", "단순 고리"):
        return None, f"갈림·끊김({tr['kind']})"
    if band and abs(band[0] - W) > 0.1 * W:
        return None, f"닫힌 띠의 짧은 변 {band[0]:,.0f} 이 W {W} 와 다름"
    if WALL_LAYER.search(r0["layer"].split("$")[-1]):
        return None, "벽 이름 레이어의 선(트렌치인지 확신 못 함)"
    short = r0["layer"].split("$")[-1]
    if SKIP_LAYER.search(short) or OTHER_DISC.search(short):
        return None, "주석·해치나 다른 공종 이름 레이어의 선"
    lays = layers.get(id(f))
    if lays is None:
        return None, "선 레이어 정보 없음"
    segs, sl = [], []
    for q, L in zip(f.segments, lays):
        if (q[0], q[1]) != (q[2], q[3]):
            segs.append(q)
            sl.append(L or "")
    edges = chunk_edges(G, tr["es"])
    who = other_leader(ctx, f, segs, sl, edges, s)
    if who:
        return None, f"다른 글 '{who}' 의 지시선도 같은 선에 닿음"
    if not is_base_plan(f):
        fl = set(ctx.info[id(f)]["fl"])
        if any(fl & set(ctx.info[id(g)]["fl"]) for g, _, _ in FM.LAST_TREN if id(g) in ctx.info):
            return None, "레이어 줄이 있는 층의 확대·부분 도면(같은 트렌치일 수 있음)"
        if any(fl & set(i_["fl"]) and any((i_.get("g") or {}).get(k) for k in SHAPE_KEYS) for i_ in ctx.info.values()):
            return None, "전용 레이어로 센 층의 확대·부분 도면(같은 트렌치일 수 있음)"
    g_ = ctx.info[id(f)].get("g") or {}
    shapes = []
    for rr in (g_.get("tr_open") or []) + (g_.get("tr_cutclosed") or []) + (g_.get("tr_bent") or []) + [x for x, _ in (g_.get("tr_rect") or [])] + (g_.get("tr_closed") or []):
        pts = (rr.get("pts") if isinstance(rr, dict) else None) or []
        if pts:
            pts = pts + ([pts[0]] if rr.get("closed") else [])
            shapes += [(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])]
    if shapes and edges:
        tot_ = sum(math.hypot(e[2] - e[0], e[3] - e[1]) for e in edges)
        same = sum(_merge_len(e, shapes, s, W * 1.1) for e in edges)
        if tot_ and same > 0.1 * tot_:
            return None, "전용 레이어로 이미 센 선과 같은 자리"
    if not band and self_paired(tr["pieces"], W, s):
        return None, "덩어리가 양쪽 변을 함께 따라감(닫힌 띠)"
    if in_layer_row(ctx, f, tr, band, s):
        return None, "트렌치 이름 레이어 줄에 이미 든 것으로 보임(같은 층 평면도에 같은 기울기·길이의 선)"
    lines_ = [q for g, ls, _ in FM.LAST_TREN if g is f for q in ls]
    if lines_ and edges:
        tot_ = sum(math.hypot(e[2] - e[0], e[3] - e[1]) for e in edges)
        if tot_ and sum(_merge_len(e, lines_, s, W * 1.1) for e in edges) >= 0.3 * tot_:
            return None, "트렌치 이름 레이어 줄의 선과 같은 자리(반대쪽 변일 수 있음)"
    if band and any(_in_rect(e, p_, 0.0) for p_, _, _ in FM._sump_polys_for(ctx, f) for e in edges):
        return None, "닫힌 띠가 집수정과 겹침(뺄 길이를 못 가름)"
    L = band[1] if band else tr["L"]
    how = "짧은 변이 W 인 닫힌 띠의 긴 변"
    if not band:
        cov = wall_cover(segs, sl, edges, tr["pieces"], W, s)
        if cov < 0.8:
            return None, f"벽·마감선이 W {W} 떨어져 따라가는 구간이 {cov:.0%} 뿐"
        how = f"벽·마감선과 W {W} 간격이 {cov:.0%}"
        jcut = 0.0
        for pts in tr["pieces"]:
            runs = FM._tt_runs(pts, s)
            line = [x[0] for x in runs] + ([runs[-1][1]] if runs else [])
            if len(line) >= 6 and jog_mm:
                jcut += FM._jogs(line, s, jog_mm)[0]
        if jcut:
            L -= jcut
            how += f", {jog_mm:g} 이하 턱 {FM._fmt(jcut)} 제외(회사 기준 5-2)"
        subs, _ = FM._chunk_sump_parts(FM._sump_polys_for(ctx, f), f, r0["layer"], edges, s)
        sub = sum(x[2] for x in subs)
        if sub:
            L -= sub
            how += f", 집수정 변 {FM._fmt(sub)} 제외"
    if L <= 0:
        return None, "턱·집수정을 빼면 남는 길이가 없음"
    return L, how


def _merge_len(q, others, s, tol_mm=2.0):
    """선 q 가 others(같은 직선, tol_mm 안) 에 덮이는 길이(도면 단위)."""
    L = math.hypot(q[2] - q[0], q[3] - q[1])
    if L <= 0:
        return 0.0
    ux, uy = (q[2] - q[0]) / L, (q[3] - q[1]) / L
    iv = []
    for r in others:
        if abs(-uy * (r[0] - q[0]) + ux * (r[1] - q[1])) * s > tol_mm or abs(-uy * (r[2] - q[0]) + ux * (r[3] - q[1])) * s > tol_mm:
            continue
        t0, t1 = sorted((ux * (r[0] - q[0]) + uy * (r[1] - q[1]), ux * (r[2] - q[0]) + uy * (r[3] - q[1])))
        t0, t1 = max(0.0, t0), min(L, t1)
        if t1 > t0:
            iv.append((t0, t1))
    iv.sort()
    cur = acc = 0.0
    for p, q_ in iv:
        p = max(p, cur)
        if q_ > p:
            acc += q_ - p
            cur = q_
    return acc


def pair_once(lines, widths, s, tol_mm=2.0):
    """트렌치 양쪽 변(W ±10% 떨어진 나란한 선)과 겹쳐 그린 선은 긴 쪽 하나만 남긴다. 반환 (남긴 선 조각, 뺀 길이 도면단위).
    겹쳐 그린 선은 먼저 본 모든 선과, 양쪽 변은 '남긴' 조각하고만 견주고 남긴 선의 한 구간은 반대변 하나만 지운다
    (지운 선이나 이미 짝이 있는 선이 옆 트렌치를 지우지 않게)."""
    seen, out, used, cut = [], [], [], 0.0
    for q in sorted(lines, key=lambda q: -math.hypot(q[2] - q[0], q[3] - q[1])):
        L = math.hypot(q[2] - q[0], q[3] - q[1])
        if L <= 0:
            continue
        ux, uy = (q[2] - q[0]) / L, (q[3] - q[1]) / L
        iv = []
        for r in seen:
            t = _near_span(q, r, s, lambda d: d <= tol_mm)
            if t:
                iv.append(t)
        for k, r in enumerate(out):
            t = _near_span(q, r, s, lambda d: any(0.9 * w <= d <= 1.1 * w for w in widths))
            if not t:
                continue
            a, b = (q[0] + ux * t[0], q[1] + uy * t[0]), (q[0] + ux * t[1], q[1] + uy * t[1])
            u = _span(r, (a[0], a[1], b[0], b[1]))          # 남긴 선 위의 구간
            if not u:
                continue
            free, cur = [], u[0]
            for x0, x1 in sorted(used[k]) + [(u[1], u[1])]:
                if min(x0, u[1]) > cur:
                    free.append((cur, min(x0, u[1])))
                cur = max(cur, x1)
            lr = math.hypot(r[2] - r[0], r[3] - r[1])
            vx, vy = (r[2] - r[0]) / lr, (r[3] - r[1]) / lr
            for x0, x1 in free:
                if (x1 - x0) * s <= tol_mm:
                    continue
                back = _span(q, (r[0] + vx * x0, r[1] + vy * x0, r[0] + vx * x1, r[1] + vy * x1))
                if back:
                    iv.append(back)
                    used[k].append((x0, x1))
        seen.append(q)
        cur = 0.0
        for a, b in sorted(iv) + [(L, L)]:
            if (a - cur) * s > 1e-3:
                out.append((q[0] + ux * cur, q[1] + uy * cur, q[0] + ux * a, q[1] + uy * a))
                used.append([])
            if b > cur:
                cut += max(0.0, min(b, L) - max(a, cur))
                cur = b
    return out, cut


def _near_span(q, r, s, ok):
    """나란한 선 r 이 q 위에 겹치는 구간. 겹치는 구간 양 끝 모두에서 두 선 사이 거리(mm)가 ok 일 때만 (t0, t1)."""
    L, lr = math.hypot(q[2] - q[0], q[3] - q[1]), math.hypot(r[2] - r[0], r[3] - r[1])
    if L <= 0 or lr <= 0:
        return None
    ux, uy = (q[2] - q[0]) / L, (q[3] - q[1]) / L
    if abs(ux * (r[3] - r[1]) - uy * (r[2] - r[0])) / lr > 0.02:
        return None
    t = _span(q, r)
    if not t:
        return None
    for x in t:
        px, py = q[0] + ux * x, q[1] + uy * x
        if not ok(abs((r[2] - r[0]) * (py - r[1]) - (r[3] - r[1]) * (px - r[0])) / lr * s):
            return None
    return t


def _span(q, r):
    """선 r 을 선 q 위에 내린 구간 (t0, t1) 또는 None (도면 단위)."""
    L = math.hypot(q[2] - q[0], q[3] - q[1])
    ux, uy = (q[2] - q[0]) / L, (q[3] - q[1]) / L
    t0, t1 = sorted((ux * (r[0] - q[0]) + uy * (r[1] - q[1]), ux * (r[2] - q[0]) + uy * (r[3] - q[1])))
    t0, t1 = max(0.0, t0), min(L, t1)
    return (t0, t1) if t1 > t0 else None


def drop_caps(lines, widths, s, touch_mm=10.0):
    """양쪽 변의 끝을 막은 마감선(길이 W, 두 끝이 서로 겹치며 나란한 두 선에 닿음)을 뺀다. 턱(꺾임)은 두 선이 겹치지 않아 남는다."""
    if not widths:
        return lines, 0, 0.0
    tol = touch_mm / s
    out, n, cut = [], 0, 0.0
    for i, q in enumerate(lines):
        L = math.hypot(q[2] - q[0], q[3] - q[1])
        w = next((w for w in widths if 0.9 * w <= L * s <= 1.1 * w), None)
        cap = False
        if w and L > 0:
            ends = []
            for p in ((q[0], q[1]), (q[2], q[3])):
                ends.append([o for j, o in enumerate(lines) if j != i and FM._pt_seg(p[0], p[1], o) <= tol
                             and abs((q[2] - q[0]) * (o[2] - o[0]) + (q[3] - q[1]) * (o[3] - o[1])) <= 0.02 * L * math.hypot(o[2] - o[0], o[3] - o[1])])
            for a in ends[0]:
                for b in ends[1]:
                    t = _span(a, b) if a != b else None
                    if t and (t[1] - t[0]) * s >= w:
                        cap = True
        if cap:
            n, cut = n + 1, cut + L
        else:
            out.append(q)
    return out, n, cut


def loose_pairs(lines, s, reach_mm=500.0):
    """남긴 선 가운데 아직 나란히 붙어 있는(2~500mm) 겹침 길이 mm: 글의 폭으로 설명되지 않는 양쪽 변."""
    got = 0.0
    for i, q in enumerate(lines):
        L = math.hypot(q[2] - q[0], q[3] - q[1])
        if L * s < 500:
            continue
        ux, uy = (q[2] - q[0]) / L, (q[3] - q[1]) / L
        for r in lines[i + 1:]:
            if math.hypot(r[2] - r[0], r[3] - r[1]) * s < 500:
                continue
            t = _near_span(q, r, s, lambda d: 2.0 < d <= reach_mm)
            if t and (t[1] - t[0]) * s >= 500:
                got += (t[1] - t[0]) * s
    return got


def drop_stubs(pieces, widths, s, touch_mm=10.0):
    """양쪽 변을 한 번만 세고 남은 토막, 슬리브 표시처럼 외따로 떨어진 짧은 선(폭의 1.5배 이하, 다른 선에 닿지 않음)을 뺀다. 반환 (남긴 선, 뺀 개수, 뺀 길이 도면단위)."""
    if not widths:
        return pieces, 0, 0.0
    short, tol = 1.5 * max(widths) / s, touch_mm / s
    out, n, cut = [], 0, 0.0
    for i, q in enumerate(pieces):
        L = math.hypot(q[2] - q[0], q[3] - q[1])
        if L <= short and not any(j != i and (FM._pt_seg(q[0], q[1], o) <= tol or FM._pt_seg(q[2], q[3], o) <= tol) for j, o in enumerate(pieces)):
            n, cut = n + 1, cut + L
            continue
        out.append(q)
    return out, n, cut


def _in_rect(q, poly, tol):
    """선 q 가 볼록 사각형(변 포함, tol 넓힘) 안에 있는 구간 (t0, t1) 또는 None (도면 단위)."""
    P = FM._pg_ccw(poly)
    dx, dy = q[2] - q[0], q[3] - q[1]
    lo, hi = 0.0, 1.0
    for k in range(len(P)):
        a, b = P[k], P[(k + 1) % len(P)]
        ex, ey = b[0] - a[0], b[1] - a[1]
        e = math.hypot(ex, ey)
        if e <= 0:
            continue
        nx, ny = -ey / e, ex / e
        f0, fd = nx * (q[0] - a[0]) + ny * (q[1] - a[1]) + tol, nx * dx + ny * dy
        if abs(fd) < 1e-15:
            if f0 < 0:
                return None
            continue
        t = -f0 / fd
        if fd > 0:
            lo = max(lo, t)
        else:
            hi = min(hi, t)
    L = math.hypot(dx, dy)
    return (lo * L, hi * L) if hi > lo else None


def _union(iv):
    cur = acc = 0.0
    for a, b in sorted(iv):
        a = max(a, cur)
        if b > a:
            acc += b - a
            cur = b
    return acc


def layer_rows(ctx, recs, r):
    """(나) 레이어 이름이 트렌치인 선. 반환 (줄 목록, 쓴 레이어 집합)."""
    FM.LAST_TREN.clear()
    touched = [x for x in recs if x.get("status") == "닿음"]
    names = []
    for n in sorted({x["layer"] for x in touched if x.get("layer")}):
        short = n.split("$")[-1]
        if not NAME_RE.search(short) and not TREN_FULL.search(short):
            continue
        if TRENCH_EXACT.search(short) or SKIP_LAYER.search(short) or WALL_LAYER.search(short) or OTHER_DISC.search(short):
            continue
        if not TREN_FULL.search(short) and sum(1 for x in touched if x["layer"] == n) < 2:
            continue                                                   # TR 만 있는 이름: 글 둘 이상이 닿아야
        names.append(n)
    if not names:
        return [], set()
    base = [f for f in ctx.frames if is_base_plan(f) and ctx.info[id(f)]["fl"] and (ctx.info[id(f)]["s"] or 0) > 0]
    layers = FM._seg_layers_for(base)
    text_fl = {fl for f in ctx.frames if id(f) in ctx.info and any(FM.TR_TXT.search(t.text or "") for t in getattr(f, "texts", []))
               for fl in ctx.info[id(f)]["fl"]}
    loose_names = {n for n in names if not TREN_FULL.search(n.split("$")[-1])}      # TR 만 있는 이름: 글이 있는 층만
    byfl = defaultdict(list)
    for f in base:
        lays = layers.get(id(f))
        if lays is None:
            continue
        s = ctx.info[id(f)]["s"]
        cache = {}
        for fl in ctx.info[id(f)]["fl"]:
            use = frozenset(n for n in names if n not in loose_names or fl in text_fl)
            if use not in cache:
                mine = [q for q, L in zip(f.segments, lays) if L in use]
                lines = [(a[0], a[1], b[0], b[1]) for a, b in FM._tt_merge(mine, s)] if mine else []
                cache[use] = (sum(math.hypot(q[2] - q[0], q[3] - q[1]) for q in lines) * s, lines)
            total, lines = cache[use]
            if lines:
                byfl[fl].append((total, f, lines, s))
    every = sorted({x["W"] for x in recs if x.get("W")})
    held, done = [], {}
    orphan = []                                  # v67 (x_h): (층들, 도곽, 길이 mm, 가장 긴 선) 커버·그레이팅으로 빼는데 어느 줄에도 안 든 길이
    for fl in sorted(byfl, key=floor_sort_key):
        lst = byfl[fl]
        own = [a for a in lst if tuple(ctx.info[id(a[1])]["fl"]) == (fl,)] or lst
        own = sorted(own, key=lambda a: -a[0])
        if sum(1 for a in own if SPLIT_SHEET.search(a[1].title or "")) >= 2:
            held.append(f"{FM._flabel((fl,))}: 같은 층을 나눠 그린 도면이 여럿({', '.join(FM._ftitle(a[1]) for a in own[:4])})")
            continue
        total, f, lines, s = own[0]
        if id(f) in done and done[id(f)]["src"] == lines:
            done[id(f)]["fl"].append(fl)
            continue
        here = sorted({x["W"] for x in recs if x.get("W") and x.get("f") is not None and id(x["f"]) in ctx.info and fl in ctx.info[id(x["f"])]["fl"]})
        widths = here or every                  # 그 층 글에 W 가 없으면 다른 층 폭을 쓰되 더 넓게 살핌
        src = lines
        if not widths:
            held.append(f"{FM._flabel((fl,))}: 트렌치 글에 폭(W)이 없어 양쪽 변을 가를 수 없음")
            continue
        if len(lines) > 3000:                   # 선을 서로 견주는 계산이 감당 안 되는 크기
            held.append(f"{FM._flabel((fl,))} {FM._ftitle(f)}: 선이 {len(lines)}개라 길이를 내지 않음")
            continue
        lines, n_cap, cap = drop_caps(lines, widths, s)
        lines, pair = pair_once(lines, widths, s)
        lines, n_stub, stub = drop_stubs(lines, widths, s)
        cap, pair, stub = cap * s, pair * s, stub * s
        L = sum(math.hypot(q[2] - q[0], q[3] - q[1]) for q in lines) * s
        loose = loose_pairs(lines, s, 500.0 if here else 1500.0)
        if loose > 0.1 * L:
            held.append(f"{FM._flabel((fl,))} {FM._ftitle(f)}: 글의 폭과 다른 간격의 나란한 선 {FM._fmt(loose)}(양쪽 변인지 모름)")
            continue
        g = ctx.info[id(f)]["g"]
        cover = []
        for rr in g["tr_open"] + g["tr_cutclosed"] + g["tr_bent"] + [x for x, _ in g["tr_rect"]] + [x for x in g.get("tr_closed") or [] if isinstance(x, dict)]:
            pts = rr.get("pts") or []
            pts = pts + ([pts[0]] if rr.get("closed") and pts else [])
            cover += [(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])]
        counted = []
        try:
            counted = _counted_cover({**g, "_s": s})
        except Exception:
            counted = None                       # 가를 수 없으면 알리지 않는다(수량은 그대로)
        polys = [p for p, _, _ in FM._sump_polys_for(ctx, f)]
        dup = sump = lost_mm = 0.0
        worst = None
        for q in lines:
            iv_c = [t for t in (_span(q, c) for c in cover if _near_parallel(q, c, s, widths)) if t]
            iv_s = [t for t in (_in_rect(q, p, 5.0 / s) for p in polys) if t]
            d_ = _union(iv_c) * s
            dup += d_
            if counted is not None and d_ > 0:
                o_ = d_ - _union([t for t in (_span(q, c) for c in counted if _near_parallel(q, c, s, widths)) if t]) * s
                if o_ > 1:
                    lost_mm += o_
                    if worst is None or o_ > worst[0]:
                        worst = (o_, q)
            sump += max(0.0, _union(iv_c + iv_s) * s - d_)
        v = max(0.0, L - dup - sump)
        if lost_mm >= 500 and r.get("빠진커버_알림", True):
            orphan.append((fl, f, lost_mm, worst[1]))
        done[id(f) if id(f) not in done else (id(f), fl)] = {"src": src, "f": f, "lines": lines, "s": s, "v": v, "fl": [fl], "others": len(lst) - 1,
                       "ev": (L + pair + stub + cap, pair, n_stub, stub, n_cap, cap, dup, sump)}
    tot, ev = 0.0, []
    for d in done.values():
        f, fl = d["f"], tuple(d["fl"])
        drawn, pair, n_stub, stub, n_cap, cap, dup, sump = d["ev"]
        v = d["v"]
        tot += v * len(fl)
        FM.LAST_TREN.append((f, d["lines"], d["s"]))
        ev.append(f"{FM._flabel(fl)} {FM._ftitle(f)} 그린 선 {FM._fmt(drawn)}" + (f" − 양쪽 변·겹친 선 {FM._fmt(pair)}" if pair > 1 else "")
                  + (f" − 끝 마감선 {n_cap}개 {FM._fmt(cap)}" if n_cap and cap > 1 else "")
                  + (f" − 외따로 떨어진 짧은 토막 {n_stub}개 {FM._fmt(stub)}" if n_stub and stub > 1 else "")
                  + (f" − 커버·그레이팅 띠와 같은 자리 {FM._fmt(dup)}" if dup > 1 else "")
                  + (f" − 집수정 안·변 위 {FM._fmt(sump)}" if sump > 1 else "") + f" = {FM._fmt(v)}" + (f"×{len(fl)}층" if len(fl) > 1 else "")
                  + (f" (같은 층의 다른 평면도 {d['others']}장은 세지 않음)" if d["others"] else ""))
    short = ", ".join(n.split("$")[-1] for n in names)
    lost = _no_floor_lines(ctx, frames_names=set(names)) if r.get("층없는장_알림", True) else []
    lost_txt = ", ".join(f"{(f.title or '').strip()} 의 같은 레이어 선 {mm / 1000:,.1f} m" for f, mm, _ in lost)
    lost_txt = lost_txt and lost_txt + " 는 넣지 않음(층 못 읽음), 확인"
    rows = []
    if tot > 0:
        rows.append({"구분": "트렌치", "항목": "트렌치 (레이어 이름이 트렌치인 선)", "규격": f"레이어 {short} / 종류·폭 확인 필요", "단위": "M", "수량": FM._m(tot),
                     "근거": f"자료 추정 기준(근거: {r.get('레이어_근거')}; 확신 보통~낮음) / 트렌치 글자 지시선이 닿은 레이어를 층마다 건축 평면도 한 장에서 읽음"
                             "(창호평면도·확대평면도의 선은 쓰지 않음). 트렌치 하나는 한 줄 길이로 셈: 글의 폭(W)만큼 떨어진 나란한 두 선은 양쪽 변으로 보고 긴 쪽 변 한 번만"
                             "(그린 변의 길이라 가운데 선과는 모서리마다 폭 안팎 차이): " + "; ".join(ev)})
    if held:
        rows.append({"구분": "트렌치", "항목": "트렌치 후보 (레이어 이름이 트렌치인 선, 수량 비움, 확인 필요)", "규격": f"레이어 {short}", "단위": "M", "수량": None,
                     "근거": "; ".join(held)})
    if lost:
        if rows:
            rows[0]["근거"] += " / " + lost_txt
        else:
            rows.append({"구분": "트렌치", "항목": "트렌치 후보 (레이어 이름이 트렌치인 선, 수량 비움, 확인 필요)", "규격": f"레이어 {short}", "단위": "M",
                         "수량": None, "근거": lost_txt})
        for f, mm, q in lost:
            FM.LAST_SPOTS["트렌치"].append(FM._spot("트렌치 층 미상 도곽", f, (q[0] + q[2]) / 2, (q[1] + q[3]) / 2,
                                               f"{(f.title or '').strip()} 의 같은 레이어 선 {mm / 1000:,.1f} m 는 넣지 않음(층 못 읽음)",
                                               "확인 필요", "트렌치 층 미상"))
    if orphan:
        rows.append({"구분": "트렌치", "항목": "트렌치 확인 (커버·그레이팅 띠와 같은 자리라 뺐으나 수량 줄이 없는 길이, 수량 비움)", "규격": f"레이어 {short}", "단위": "M",
                     "수량": None, "근거": "; ".join(f"{FM._flabel((fl,))} {FM._ftitle(f)} 약 {mm / 1000:,.1f} m" for fl, f, mm, _ in orphan)
                                            + " — 트렌치 선에서는 커버·그레이팅 몫이라 뺐는데, 그 커버·그레이팅 도형(꺾인 윤곽)은 길이를 못 낸 것이라 어느 수량에도 없음. 도면에서 길이를 확인"})
        for fl, f, mm, q in orphan:
            FM.LAST_SPOTS["트렌치"].append(FM._spot("트렌치 수량에 없는 길이", f, (q[0] + q[2]) / 2, (q[1] + q[3]) / 2,
                                               f"{FM._flabel((fl,))} 커버·그레이팅 몫으로 뺀 약 {mm / 1000:,.1f} m 가 어느 줄에도 없음", "확인 필요", "트렌치 빠진 길이"))
    return rows, (set(names) if tot > 0 or held else set())   # 확인 줄뿐이면 지시선 쪽을 막지 않는다


def _counted_cover(g):
    """g(_frame_metal)에서 길이를 수량 줄로 내는 도형의 선: 열린 선, 사각형, 기울어진 직사각형·ㄴ자 띠. 그 밖의 꺾인 폐합선·잘린 선은 아니다."""
    shapes = list(g["tr_open"]) + [x for x, _ in g["tr_rect"]] + [x for x in g["tr_bent"] if FM._rect_info(x["pts"], axis_only=False) or FM._lband(x["pts"], g["_s"])[0] is not None]
    out = []
    for rr in shapes:
        pts = rr.get("pts") or []
        pts = pts + ([pts[0]] if rr.get("closed") and pts else [])
        out += [(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])]
    return out


def _no_floor_lines(ctx, frames_names):
    """층을 못 읽어 합계에서 빠지는 평면도 장의 같은 레이어 선 → [(도곽, 길이 mm, 가장 긴 선)]."""
    lost = [f for f in ctx.frames if is_base_plan(f) and not ctx.info[id(f)]["fl"] and (ctx.info[id(f)]["s"] or 0) > 0]
    if not lost:
        return []
    layers = FM._seg_layers_for(lost)
    out = []
    for f in lost:
        lays, s = layers.get(id(f)), ctx.info[id(f)]["s"]
        if lays is None:
            continue
        mine = [q for q, L in zip(f.segments, lays) if L in frames_names]
        lines = [(a[0], a[1], b[0], b[1]) for a, b in FM._tt_merge(mine, s)] if mine else []
        mm = sum(math.hypot(q[2] - q[0], q[3] - q[1]) for q in lines) * s
        if mm > 0:
            out.append((f, mm, max(lines, key=lambda q: math.hypot(q[2] - q[0], q[3] - q[1]))))
    return out


def _near_parallel(q, c, s, widths, tol_mm=2.0):
    """커버 띠 선 c 가 q 와 같은 직선이거나 글의 폭만큼 떨어진 나란한 선(반대쪽 변)인가."""
    return _near_span(q, c, s, lambda d: d <= tol_mm or any(0.9 * w <= d <= 1.1 * w for w in widths)) is not None
