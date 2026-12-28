"""금속 ① 트렌치·재료분리대 (v25, 2026-11-25).

도면에 그려진 대로만 낸다. 길이를 모르거나 문을 못 가린 것은 수량 칸을 비우거나(None) '(확인 필요)' 줄로 보낸다.
회사 기준(docs/회사_산출기준.md 5-2):
  - 트렌치: 종류·폭별 줄, 단위 m. 토목·조경 측구는 넣지 않는다.
  - 재료분리대: 길이 = 문틀 안쪽 폭 − 플로어힌지 길이(하나당 rules '플로어힌지_길이_mm', 임시 307) × 힌지 수.
    방화문에는 없다(그려져 있어도 세지 않고 표시만). 플로어힌지도 방화문도 아닌 문은 안쪽 폭 그대로 + 확인 필요.

도면 읽기는 dxf_source 의 옆길(Sheet.layered: 레이어 이름이 트렌치·재료분리대인 선, 무소음트렌치 블록)과 도곽 글자를 쓴다.
같은 것이 여러 도곽(평면도·확대평면도·창호평면도, 개정본)에 반복되므로 같은 층 도곽끼리 겹침을 확인해 한 번만 센다.

v26 (2026-11-25 사용자 답 반영):
  - FLOOR CLOSER = 플로어힌지.
  - 트렌치 꺾임은 두 직선의 합. 기둥을 피한 짧은 턱(횡구간 ≤ rules 트렌치.턱_한계_mm)은 턱 길이를 뺀다. 폐합선은 직사각형(긴 변)과
    한 번 꺾인 ㄴ자 띠(a + b − w)만 길이를 낸다.
  - 한 도곽에 서로 다른 외부참조를 잘라 넣은 '상세 모음 도곽'은 합계에 넣지 않고 근거에만 적는다.
  - 금속이 아닌 재료분리대(화강석 등)와 황동은 재질별 별도 줄(수량 없음).
"""
import math
import re
import statistics
from collections import Counter, defaultdict

from ..buildings import building_of
from ..schedule2 import door_span, read_places
from ..tags import floors_from_title, floor_sort_key
from .sides import sides, whole

TRENCH_LAYER = re.compile(r"트렌치|트랜치|TRENCH", re.I)
DIV_LAYER = re.compile(r"재료\s*분리대", re.I)
SYMBOL_BLOCK = re.compile(r"트[렌랜]치|TRENCH", re.I)          # 덮개·단면 기호 블록: 그 안의 선은 길이에 넣지 않는다
PLAN_EXCL = re.compile(r"단면|일람|계단|배치|조경|오.?우수|구조|설비|전기|배관|전등|방화구획|피난|단열|천장|천정|가설|비계|구적|기초|산출|"
                       r"배연|장애인|대지|교통|광고|도로|입면|전개")
# FLOOR CLOSER = 플로어힌지 (2026-11-25 사용자 확인, R현장하드웨어 일람표 표기). 영문 단어 경계: UNDERFLOOR CLOSER·DOOR CLOSER·단독 CLOSER 는 아님.
# 공백·줄바꿈·붙여쓰기(FLOORCLOSER)는 인정.
_FC = r"(?<![A-Z])FLOOR\s*CLOSERS?(?![A-Z])"
FH_RE = re.compile(r"플로어\s*힌지|후로아\s*힌지|FLOOR\s*HINGE|" + _FC, re.I)
FH_N_RE = re.compile(r"(?:플로어\s*힌지|후로아\s*힌지|FLOOR\s*HINGE|" + _FC + r")\s*(?:\([^)]*\))?\s*(\d{1,2})\s*(?:조|개|EA|SET)", re.I)
JOG_TOL_MM = 2.0          # 턱 판정의 좌표 허용오차(mm). 턱 한계(rules 트렌치.턱_한계_mm)와 별개
BAND_TOL_MM = 2.0         # ㄴ자 띠 판정의 치수 허용오차(mm)
SLIDE_RE = re.compile(r"미닫이|자동\s*문|슬라이딩|행거|SLIDING|AUTO", re.I)
SINGLE_RE = re.compile(r"외\s*여닫이|편개|외짝|외\s*개", re.I)
DOUBLE_RE = re.compile(r"양\s*여닫이|쌍\s*여닫이|양개|쌍문|쌍\s*개", re.I)
GENERIC_HW = re.compile(r"^\s*(부속\s*철물\s*일체|철물\s*일체|일체|-|)\s*$")

TR_TXT = re.compile(r"트[렌랜]치|TRENCH", re.I)
# v46 (7): 삭제 대상이 트렌치로 명시된 개정 주기('● 오픈트렌치 삭제/2024.04.23.') — 설치 단서 수에서 뺀다. 글 전체가 '<트렌치> 삭제[/날짜]' 꼴일 때만
TR_DEL = True
TR_DEL_RE = re.compile(r"^[\s●○◎•·※*\-]*((?:오픈|OPEN|무소음|커버|COVER|스틸\s*그레이팅|라인)?\s*(?:트[렌랜]치|TRENCH))\s*삭제\s*(?:[/(]\s*[\d.\s/-]*\)?)?\s*$", re.I)
TR_DEL_MIX_RE = re.compile(r"삭제", re.I)            # 위 꼴이 아닌데 '삭제' 가 든 트렌치 글(삭제 후 신설 등): 빼지 않고 원문 표시
# v46 (2): 한 도곽에 서로 다른 층의 평면 그림이 둘 이상(소제목 '지하3층 평면도' + '지하2층 평면도')이면, 그림 사이 빈 틈으로 확실히 나뉘고
# 금속 도형(트렌치·재료분리대 레이어)이 한쪽 그림에만 있을 때만 나눠 층마다 따로 본다. 못 나누면 금속 기준 도곽 후보에서 뺀다(중간점 추정 안 함)
MF_SPLIT = True
MF_SUB_RE = re.compile(r"평면도|창호도|안내도|부호도")
MF_MIN_SEGS = 100           # 나눈 조각마다 이만큼 선이 있어야 '그림'으로 본다
CIVIL_TXT = re.compile(r"측구|토목|U\s*형|조경", re.I)
DIV_TXT = re.compile(r"재료\s*분리대", re.I)
NOTE_TXT = re.compile(r"설치|상이|이질|만나는|사용|시공", re.I)
W_RE = re.compile(r"W\s*[=:：]?\s*(\d{2,4})(?!\d)", re.I)


def _fmt(v):
    return f"{v:,.0f}"


def _m(v_mm):
    return round(v_mm / 1000.0, 2)


def _flabel(fl):
    """층 튜플 → 사람이 읽는 이름 ('B1' → 지하1층, ('4F'…'17F') → 4~17층)."""
    def one(x):
        if x.startswith("B"):
            return f"지하{x[1:]}층"
        if x.endswith("F") and x[:-1].isdigit():
            return f"{x[:-1]}층"
        return {"RF": "지붕·옥탑", "PIT": "PIT층", "ATTIC": "다락"}.get(x, x)
    if not fl:
        return "층 미상"
    if len(fl) == 1:
        return one(fl[0])
    return f"{one(fl[0]).rstrip('층')}~{one(fl[-1])}"


def _ftitle(f):
    t = (getattr(f, "title", "") or "").strip()
    return f"{t or '(제목 없음)'}(도곽 {getattr(f, 'index', '?')})"


def _scale(f):
    """도곽의 치수값/실제 거리 비율 (mm/도면단위). 믿을 만하지 않으면 (1.0, False)."""
    rs = Counter()
    for d in getattr(f, "dims", []) or []:
        g = d["span"][1] - d["span"][0]
        if g > 1e-6 and d.get("val", 0) > 0:
            rs[round(d["val"] / g, 2)] += 1
    if not rs:
        return 1.0, False
    v, n = rs.most_common(1)[0]
    if n >= 5 and n >= 0.5 * sum(rs.values()) and v > 0:
        return (1.0 if abs(v - 1) < 0.02 else v), True
    return 1.0, False


def _is_metal_plan(f, classify=None):
    t = re.sub(r"\s", "", getattr(f, "title", "") or "")
    if not t:
        return False
    if PLAN_EXCL.search(t):
        return False
    if "평면" in t:
        return True
    if classify is not None:
        try:
            return classify(f) == "tagplan"
        except Exception:
            return False
    return bool(re.search(r"창호도|안내도|부호도", t))


def _mf_subtitles(f):
    """도곽 안 층 평면 소제목 [(글, 층)] (층이 하나로 읽히는 '…평면도' 글 중 가장 큰 글자 크기의 것)."""
    subs = []
    for t in getattr(f, "texts", []) or []:
        if getattr(t, "angle", 0) or not t.text or not MF_SUB_RE.search(re.sub(r"\s", "", t.text)):
            continue
        fl = floors_from_title(t.text)
        if len(fl) == 1:
            subs.append((t, fl[0]))
    if not subs:
        return []
    big = max(getattr(t, "size", 0) or (t.y1 - t.y0) for t, _ in subs)
    return [(t, fl) for t, fl in subs if (getattr(t, "size", 0) or (t.y1 - t.y0)) >= big * 0.8]


def _mf_gap(segs, lo, hi, y0, y1, n=400):
    """x 가 lo~hi 인 띠에서 선이 없는 가장 넓은 빈 구간 (가운데 x, 폭). 긴 선(띠 폭 30% 넘는 테두리·치수선)은 무시. 없으면 None."""
    step = (hi - lo) / n
    if step <= 0:
        return None
    cov = [False] * n
    for a, b, c, d in segs:
        sx0, sx1 = min(a, c), max(a, c)
        if sx1 < lo or sx0 > hi or sx1 - sx0 > (hi - lo) * 0.3 or not (y0 <= min(b, d) and max(b, d) <= y1):
            continue
        for i in range(max(0, int((sx0 - lo) / step)), min(n - 1, int((sx1 - lo) / step)) + 1):
            cov[i] = True
    best, i = (0, None), 0
    while i < n:
        if cov[i]:
            i += 1
            continue
        j = i
        while j < n and not cov[j]:
            j += 1
        if j - i > best[0]:
            best = (j - i, (i + j) / 2)
        i = j
    return (lo + best[1] * step, best[0] * step) if best[1] is not None else None


def _lay_box(r):
    if r.get("k") == "ins":
        return (r["cx"] - r["w"] / 2, r["cy"] - r["h"] / 2, r["cx"] + r["w"] / 2, r["cy"] + r["h"] / 2)
    xs, ys = [p[0] for p in r["pts"]], [p[1] for p in r["pts"]]
    return (min(xs), min(ys), max(xs), max(ys))


def _mf_split(f):
    """v46 (2): 여러 층 소제목이 든 도곽 f 를 층별 조각으로 나눈다.
    반환 (조각 목록, 층 목록, 못 나눈 까닭). 층 소제목이 2층 미만이면 (None, [], '')."""
    subs = _mf_subtitles(f)
    floors = sorted({fl for _, fl in subs}, key=floor_sort_key)
    if len(floors) < 2:
        return None, [], ""
    if len(subs) != len(floors):
        return [], floors, "같은 층 소제목이 둘 이상이라 어느 그림의 것인지 못 정함"
    subs.sort(key=lambda x: x[0].cx)
    h = max(t.y1 - t.y0 for t, _ in subs)
    if max(t.cy for t, _ in subs) - min(t.cy for t, _ in subs) > h * 4:
        return [], floors, "소제목이 한 줄로 나란하지 않음(위아래로 쌓인 그림: 소제목이 어느 그림 것인지 못 정함)"
    x0, y0, x1, y1 = f.bounds
    cuts = []
    for (a, _), (b, _) in zip(subs, subs[1:]):
        g = _mf_gap(f.segments, a.cx, b.cx, y0, y1)
        if g is None or g[1] < h * 2:
            return [], floors, "두 그림 사이에 선이 없는 빈 틈이 없음"
        cuts.append(g[0])
    xs = [x0] + cuts + [x1]
    lays = list(getattr(f, "layered", None) or [])
    for r in lays:
        try:
            if not (r.get("k") == "ins" or TRENCH_LAYER.search(r.get("layer", "")) or DIV_LAYER.search(r.get("layer", ""))):
                continue
            bx = _lay_box(r)
        except Exception:
            continue
        if any(bx[0] < c < bx[2] for c in cuts):
            return [], floors, "트렌치·재료분리대 도형이 두 그림에 걸침"
    import copy
    parts = []
    for k, (t, fl) in enumerate(subs):
        a, b = xs[k], xs[k + 1]
        segs = [s for s in f.segments if a <= min(s[0], s[2]) and max(s[0], s[2]) <= b]
        if len(segs) < MF_MIN_SEGS:
            return [], floors, f"'{t.text.strip()}' 쪽 조각에 그림 선이 거의 없음"
        p = copy.copy(f)
        p.segments = segs
        p.texts = [u for u in f.texts if a <= u.cx <= b]
        lp = []
        for r in lays:
            try:
                bx = _lay_box(r)
            except Exception:
                continue
            if a <= (bx[0] + bx[2]) / 2 <= b:
                lp.append(r)
        p.layered = lp
        p.bounds = (a, y0, b, y1)
        p.width = b - a
        p.title = t.text.strip()
        p.mf_parent = f
        parts.append(p)
    return parts, floors, ""


def _mf_clues(f):
    """뺀 도곽 안의 금속 단서(글자 원문 일부·트렌치 레이어 도형 수). 사람이 그 도곽을 볼 때 무엇을 찾을지 알리려는 것."""
    try:
        ws = []
        for t in getattr(f, "texts", []) or []:
            s = (t.text or "").strip()
            if s and re.search(r"트[렌랜]치|TRENCH|집수정|SUMP|재료\s*분리", s, re.I) and s not in ws:
                ws.append(s)
        n_lay = sum(1 for r in (getattr(f, "layered", None) or []) if TRENCH_LAYER.search(r.get("layer", "") or ""))
        if not ws and not n_lay:
            return ""
        out = f" (이 도곽 안 금속 단서: 글자 {len(ws)}개"
        if ws:
            out += " — " + ", ".join(f"'{s[:30]}'" for s in ws[:6]) + (" …" if len(ws) > 6 else "")
        if n_lay:
            out += f", 트렌치 레이어 도형 {n_lay}개"
        return out + ")"
    except Exception:
        return ""


def _candidate_frames(frames, plan_frames):
    """금속 표시를 볼 평면 종류 도곽. 소제목으로 나눈 창호평면도 조각(plan_frames 에만 있음)은 부모 대신 쓴다."""
    try:
        from ..frames import classify
    except Exception:
        classify = None
    ids = {id(f) for f in frames}
    subs = [f for f, _, _ in plan_frames if id(f) not in ids]
    split_parents = {getattr(s, "index", None) for s in subs}
    out = [f for f in frames if _is_metal_plan(f, classify) and getattr(f, "index", None) not in split_parents]
    seen = set()
    for s in subs:
        if id(s) not in seen:
            seen.add(id(s))
            out.append(s)
    return out


# ---------------------------------------------------------------------------------------------------------
# 도형 정리
def _plen(pts, closed=False):
    ring = pts + [pts[0]] if closed else pts
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(ring, ring[1:]))


def _rect_info(pts, axis_only=False, tol=0.6):
    """닫힌 4점이 직사각형이면 (긴 변, 짧은 변, 중심, 긴 변 방향 단위벡터, 축과 나란한지). 아니면 None."""
    if len(pts) != 4:
        return None
    v = [(pts[(i + 1) % 4][0] - pts[i][0], pts[(i + 1) % 4][1] - pts[i][1]) for i in range(4)]
    L = [math.hypot(*a) for a in v]
    if min(L) < 1e-6:
        return None
    for i in range(4):
        a, b = v[i], v[(i + 1) % 4]
        if abs(a[0] * b[0] + a[1] * b[1]) > 0.01 * L[i] * L[(i + 1) % 4]:
            return None
    if abs(L[0] - L[2]) > tol or abs(L[1] - L[3]) > tol:
        return None
    long_i = 0 if L[0] >= L[1] else 1
    lv = (v[long_i][0] / L[long_i], v[long_i][1] / L[long_i])
    axis = abs(lv[0]) < 1e-3 or abs(lv[1]) < 1e-3
    if axis_only and not axis:
        return None
    cx = sum(p[0] for p in pts) / 4
    cy = sum(p[1] for p in pts) / 4
    return max(L[0], L[1]), min(L[0], L[1]), (cx, cy), lv, axis


def _chains(rs):
    """열린 선들 중 끝점이 정확히 같은 것끼리 한 줄로 잇는다(가까울 뿐인 끝점은 잇지 않음). 세 개 이상 만나는 점(갈래)에서는 끊는다.
    클립에 잘린 조각은 잇지 않고 그대로 둔다. 반환 [(점 목록, 잘린 조각인가)]"""
    def key(p):
        return (round(p[0], 3), round(p[1], 3))
    pieces = [list(r["pts"]) for r in rs]
    cut = [bool(r.get("cut")) for r in rs]
    ends = defaultdict(list)
    for i, p in enumerate(pieces):
        if not cut[i] and len(p) >= 2:
            ends[key(p[0])].append(i)
            ends[key(p[-1])].append(i)
    used = [False] * len(pieces)
    out = []
    for i in range(len(pieces)):
        if used[i]:
            continue
        used[i] = True
        ch = list(pieces[i])
        if not cut[i] and len(ch) >= 2:
            for fwd in (True, False):
                while True:
                    end = key(ch[-1] if fwd else ch[0])
                    if len(ends[end]) != 2:
                        break
                    nxt = [j for j in ends[end] if not used[j]]
                    if len(nxt) != 1:
                        break
                    j = nxt[0]
                    used[j] = True
                    pj = pieces[j]
                    if fwd:
                        ch += (pj if key(pj[0]) == end else pj[::-1])[1:]
                    else:
                        ch = (pj if key(pj[-1]) == end else pj[::-1])[:-1] + ch
        out.append((ch, cut[i]))
    return out


def _jogs(pts, s, lim_mm, tol_mm=JOG_TOL_MM):
    """한 줄(점 목록) 안의 턱: '앞 본선 → 짧은 횡구간 → 진행 구간 → 반대 방향 횡구간 → 뒤 본선' 이고
    횡구간이 본선과 직각, 두 횡구간 길이가 같고(허용오차 tol), 앞뒤 본선이 같은 직선 위에서 같은 방향으로 이어지는 것.
    반환 (뺄 길이 mm, 턱 수, [한계를 넘은 같은 무늬의 횡구간 길이 mm]). 한 구간을 두 번 빼지 않는다.
    앞뒤 본선이 있어야 하므로 줄의 첫·끝 구간(클립에 잘린 끝 포함)은 횡구간이 될 수 없다."""
    P = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - P[-1][0], p[1] - P[-1][1]) > 1e-9:
            P.append(p)
    seg = []
    for a, b in zip(P, P[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        seg.append(((b[0] - a[0]) / L, (b[1] - a[1]) / L, L, a))
    n = len(seg)
    cut_mm, cnt, over = 0.0, 0, []
    i = 1
    while i + 3 < n:
        pre, t1, mid, t2, post = seg[i - 1], seg[i], seg[i + 1], seg[i + 2], seg[i + 3]

        def dot(a, b):
            return a[0] * b[0] + a[1] * b[1]
        ok = (abs(dot(pre, t1)) < 0.01 and dot(mid, pre) > 0.9999 and dot(t2, t1) < -0.9999 and dot(post, pre) > 0.9999
              and abs(t1[2] - t2[2]) * s <= tol_mm)
        if ok:
            # 뒤 본선의 시작점이 앞 본선의 직선 위에 있는가
            ax, ay = pre[3]
            bx, by = post[3]
            off = abs(pre[0] * (by - ay) - pre[1] * (bx - ax)) * s
            ok = off <= tol_mm
        if ok:
            d1, d2 = t1[2] * s, t2[2] * s
            if d1 <= lim_mm + 0.5 and d2 <= lim_mm + 0.5:
                cut_mm += d1 + d2
                cnt += 1
            else:
                over.append(round(max(d1, d2)))
            i += 4                       # 뒤 본선은 다음 턱의 앞 본선이 될 수 있다
            continue
        i += 1
    return cut_mm, cnt, over


def _clean_ring(pts, s):
    """닫힌 다각형의 중복점·일직선 중간점 정리."""
    P = []
    for p in pts:
        if not P or math.hypot(p[0] - P[-1][0], p[1] - P[-1][1]) * s > 0.5:
            P.append(p)
    if len(P) > 1 and math.hypot(P[0][0] - P[-1][0], P[0][1] - P[-1][1]) * s <= 0.5:
        P.pop()
    changed = True
    while changed and len(P) >= 3:
        changed = False
        for i in range(len(P)):
            a, b, c = P[i - 1], P[i], P[(i + 1) % len(P)]
            u = (b[0] - a[0], b[1] - a[1])
            v = (c[0] - b[0], c[1] - b[1])
            lu, lv = math.hypot(*u), math.hypot(*v)
            if lu * lv == 0 or (abs(u[0] * v[1] - u[1] * v[0]) / (lu * lv) < 1e-4 and u[0] * v[0] + u[1] * v[1] > 0):
                P.pop(i)
                changed = True
                break
    return P


def _seg_cross(p1, p2, p3, p4):
    def o(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = o(p3, p4, p1), o(p3, p4, p2), o(p1, p2, p3), o(p1, p2, p4)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def _lband(pts, s, tol_mm=BAND_TOL_MM):
    """한 번 꺾인 ㄴ자 띠(폭 일정)의 윤곽이면 (길이 mm = a + b − w, w, a, b), 아니면 (None, 사유).
    조건: 정리 후 꼭짓점 6개, 자기교차 없음, 오목 꼭짓점 1개, 모든 모서리 직각(변 사이 각도로, 도면 축과 무관),
    두 팔의 폭이 같은 w, 양 끝 마구리 길이가 w. a, b = 바깥 두 변."""
    P = _clean_ring(list(pts), s)
    if len(P) == 4:
        ri = _rect_info(P)
        if ri:
            ang = math.degrees(math.atan2(ri[3][1], ri[3][0])) % 180
            return None, f"축과 나란하지 않은 직사각형({_fmt(ri[0] * s)}×{_fmt(ri[1] * s)}, 기울기 {ang:.1f}°)"
    if len(P) != 6:
        return None, f"꼭짓점 {len(P)}개"
    E = [(P[(i + 1) % 6][0] - P[i][0], P[(i + 1) % 6][1] - P[i][1]) for i in range(6)]
    Ls = [math.hypot(*e) for e in E]
    for i in range(6):
        a, b = E[i], E[(i + 1) % 6]
        if abs(a[0] * b[0] + a[1] * b[1]) > 0.002 * Ls[i] * Ls[(i + 1) % 6]:
            return None, "직각이 아닌 모서리"
    for i in range(6):
        for j in range(i + 2, 6):
            if i == 0 and j == 5:
                continue
            if _seg_cross(P[i], P[(i + 1) % 6], P[j], P[(j + 1) % 6]):
                return None, "자기교차"
    area = sum(P[i][0] * P[(i + 1) % 6][1] - P[(i + 1) % 6][0] * P[i][1] for i in range(6)) / 2
    refl = [i for i in range(6) if (E[i - 1][0] * E[i][1] - E[i - 1][1] * E[i][0]) * area < 0]
    if len(refl) != 1:
        return None, f"오목 꼭짓점 {len(refl)}개"
    r = refl[0]

    def e(k):
        return k % 6

    def dist(i, j):          # 평행한 두 변 i, j 의 직선 사이 거리
        ux, uy = E[i][0] / Ls[i], E[i][1] / Ls[i]
        return abs(ux * (P[j][1] - P[i][1]) - uy * (P[j][0] - P[i][0]))
    a, b = Ls[e(r + 3)], Ls[e(r + 2)]
    w1, w2 = dist(e(r + 3), e(r - 1)), dist(e(r + 2), e(r))
    c1, c2 = Ls[e(r + 4)], Ls[e(r + 1)]
    ws = [w1 * s, w2 * s, c1 * s, c2 * s]
    if max(ws) - min(ws) > tol_mm:
        return None, "폭 " + "/".join(_fmt(x) for x in ws) + "(팔 폭 2·마구리 2가 다름)"
    w = sum(ws) / 4
    return ((a + b) * s - w, w, a * s, b * s), ""


def _in_symbol_block(r):
    return any(SYMBOL_BLOCK.search(n or "") for n in r.get("chain", ()))


def _frame_metal(f, s):
    """도곽 하나의 금속 도형을 종류별로 나눈다. 길이는 도면 단위(×s 하면 mm)."""
    out = {"tr_open": [], "tr_cutclosed": [], "tr_rect": [], "tr_bent": [], "tr_ins": [], "tr_ins_small": [],
           "tr_inblk": 0, "dv_rect": [], "dv_other": [], "dv_cut": 0, "small_tr": 0, "small_dv": 0}
    seen_ins = set()
    for r in getattr(f, "layered", None) or []:
        try:
            if r["k"] == "poly" and abs(r.get("sc", 1.0) - 1) > 0.05:
                # 축소·확대 삽입한 그림(키플랜 등) 속의 선: 실제 크기가 아니므로 세지 않는다
                if TRENCH_LAYER.search(r.get("layer", "")):
                    out["small_tr"] += 1
                elif DIV_LAYER.search(r.get("layer", "")):
                    out["small_dv"] += 1
                continue
            if r["k"] == "ins":
                key = (round(r["cx"]), round(r["cy"]), round(r["w"]), round(r["h"]))
                if key in seen_ins:
                    out.setdefault("ins_dup", 0)
                    out["ins_dup"] += 1          # 같은 자리에 겹쳐 그린 같은 블록: 한 번만
                    continue
                seen_ins.add(key)
                big = max(r["w"], r["h"]) * s
                real = abs(abs(r.get("sx", 1)) - 1) < 0.05 and abs(abs(r.get("sy", 1)) - 1) < 0.05 and big >= 200
                (out["tr_ins"] if real else out["tr_ins_small"]).append(r)
                continue
            lay = r.get("layer", "")
            if TRENCH_LAYER.search(lay):
                if _in_symbol_block(r):
                    out["tr_inblk"] += 1
                    continue
                if r["closed"]:
                    ri = _rect_info(r["pts"], axis_only=True)
                    if ri:
                        out["tr_rect"].append((r, ri))
                    else:
                        out["tr_bent"].append(r)
                elif r.get("was_closed"):
                    out["tr_cutclosed"].append(r)
                else:
                    out["tr_open"].append(r)
            elif DIV_LAYER.search(lay):
                if r["closed"]:
                    ri = _rect_info(r["pts"])
                    if ri and ri[1] * s <= 300 and ri[0] >= 3 * ri[1]:
                        out["dv_rect"].append((r, ri))
                        continue
                if r.get("cut"):
                    out["dv_cut"] += 1
                out["dv_other"].append(r)
        except Exception:
            continue
    return out


# ---------------------------------------------------------------------------------------------------------
# 같은 층 도곽끼리 겹침 (평면도와 확대평면도, 개정본): 90도 단위 회전·평행 이동으로 한쪽이 다른 쪽에 다 들어가면 같은 것
def _segs_of(polys):
    out = []
    for r in polys:
        pts = r["pts"]
        ring = pts + [pts[0]] if r.get("closed") else pts
        out += [(a[0], a[1], b[0], b[1]) for a, b in zip(ring, ring[1:]) if (a[0], a[1]) != (b[0], b[1])]
    return out


def _uniq_texts(f, boiler=()):
    c = Counter(t.text for t in f.texts)
    return {t.text: t for t in f.texts if c[t.text] == 1 and len(t.text) >= 2 and t.text not in boiler
            and not re.fullmatch(r"[\d,.\s\-+=×xX*/()]+", t.text)}


ROTS = ((1, 0), (0, 1), (-1, 0), (0, -1))          # 회전 (cos, sin): 0·90·180·270도. 확대평면도는 평면도를 돌려 그리는 일이 있다


def _tf(T, x, y):
    """T = (cos, sin, dx, dy): 회전 뒤 평행 이동."""
    c, s, dx, dy = T
    return c * x - s * y + dx, s * x + c * y + dy


def _tf_inv(T, x, y):
    c, s, dx, dy = T
    x, y = x - dx, y - dy
    return c * x + s * y, -s * x + c * y


def _offsets(fa, fb, ga, gb, boiler=()):
    """fa 좌표 → fb 좌표 변환 후보 [((cos, sin, dx, dy), 표 수)] (많이 맞는 순). 90도 단위 회전 + 평행 이동.
    boiler: 표제란처럼 거의 모든 도곽에 같은 자리로 있는 글자(도곽끼리의 이동만 알려 주므로 뺀다)."""
    votes = Counter()

    def vote(rot, ax, ay, bx, by, w=1):
        c, s = rot
        X, Y = c * ax - s * ay, s * ax + c * ay
        votes[(c, s, round((bx - X) / 5) * 5, round((by - Y) / 5) * 5)] += w
    ua, ub = _uniq_texts(fa, boiler), _uniq_texts(fb, boiler)
    for k, ta in ua.items():
        tb = ub.get(k)
        if tb is not None:
            for rot in ROTS:
                vote(rot, ta.cx, ta.cy, tb.cx, tb.cy)
    sa = _segs_of([r for r in ga["tr_open"] + ga["tr_cutclosed"] + ga["tr_bent"]] + [r for r, _ in ga["tr_rect"]])
    sb = _segs_of([r for r in gb["tr_open"] + gb["tr_cutclosed"] + gb["tr_bent"]] + [r for r, _ in gb["tr_rect"]])
    byl = defaultdict(list)
    for t in sb:
        byl[round(math.hypot(t[2] - t[0], t[3] - t[1]))].append(t)
    for sg in sorted(sa, key=lambda q: -math.hypot(q[2] - q[0], q[3] - q[1]))[:150]:
        L = round(math.hypot(sg[2] - sg[0], sg[3] - sg[1]))
        if L < 300:
            continue
        vx, vy = sg[2] - sg[0], sg[3] - sg[1]
        for t in byl.get(L, [])[:60]:
            wx, wy = t[2] - t[0], t[3] - t[1]
            for rot in ROTS:
                c, s = rot
                rx, ry = c * vx - s * vy, s * vx + c * vy
                if abs(rx - wx) < 1 and abs(ry - wy) < 1:
                    vote(rot, sg[0], sg[1], t[0], t[1], 2)
                elif abs(rx + wx) < 1 and abs(ry + wy) < 1:
                    vote(rot, sg[0], sg[1], t[2], t[3], 2)
    for key in ("dv_rect", "tr_rect"):
        for ra, ia in ga[key]:
            for rb, ib in gb[key]:
                if abs(ia[0] - ib[0]) < 2 and abs(ia[1] - ib[1]) < 2:
                    for rot in ROTS:
                        c, s = rot
                        lx, ly = c * ia[3][0] - s * ia[3][1], s * ia[3][0] + c * ia[3][1]
                        if abs(abs(lx * ib[3][0] + ly * ib[3][1]) - 1) < 1e-3:
                            vote(rot, ia[2][0], ia[2][1], ib[2][0], ib[2][1])
    for ra in ga["tr_ins"]:
        for rb in gb["tr_ins"]:
            if abs(ra["w"] - rb["w"]) < 2 and abs(ra["h"] - rb["h"]) < 2:
                for rot in ROTS:
                    vote(rot, ra["cx"], ra["cy"], rb["cx"], rb["cy"])
    # 5 단위 반올림 경계에 걸린 표를 이웃끼리 합친다
    merged = Counter()
    for (c, s, x, y), n in votes.items():
        merged[(c, s, x, y)] = sum(votes.get((c, s, x + dx, y + dy), 0) for dx in (-5, 0, 5) for dy in (-5, 0, 5))
    return [(k, n) for k, n in merged.most_common(8) if n >= 3]


def _covered_frac(sa, sb, T, tol=3.0):
    """sa 선분들(T 로 옮김)이 sb 선분 위에 놓인 길이 비율."""
    if not sa:
        return 1.0
    G = 2000.0
    grid = defaultdict(list)
    for s in sb:
        x0, x1 = sorted((s[0], s[2])); y0, y1 = sorted((s[1], s[3]))
        for gx in range(int(x0 // G), int(x1 // G) + 1):
            for gy in range(int(y0 // G), int(y1 // G) + 1):
                grid[(gx, gy)].append(s)
    tot = cov = 0.0
    for s in sa:
        ax, ay = _tf(T, s[0], s[1])
        bx, by = _tf(T, s[2], s[3])
        L = math.hypot(bx - ax, by - ay)
        if L < 1e-6:
            continue
        tot += L
        ux, uy = (bx - ax) / L, (by - ay) / L
        cand = set()
        x0, x1 = sorted((ax, bx)); y0, y1 = sorted((ay, by))
        for gx in range(int((x0 - tol) // G), int((x1 + tol) // G) + 1):
            for gy in range(int((y0 - tol) // G), int((y1 + tol) // G) + 1):
                for t in grid.get((gx, gy), ()):
                    cand.add(t)
        ivs = []
        for t in cand:
            # t 의 두 끝이 s 의 직선 위(tol 안)에 있어야 같은 선
            d0 = abs((t[0] - ax) * uy - (t[1] - ay) * ux)
            d1 = abs((t[2] - ax) * uy - (t[3] - ay) * ux)
            if d0 > tol or d1 > tol:
                continue
            p0 = (t[0] - ax) * ux + (t[1] - ay) * uy
            p1 = (t[2] - ax) * ux + (t[3] - ay) * uy
            lo, hi = max(0.0, min(p0, p1) - tol), min(L, max(p0, p1) + tol)
            if hi > lo:
                ivs.append((lo, hi))
        ivs.sort()
        c, cur = 0.0, None
        for lo, hi in ivs:
            if cur is None or lo > cur[1]:
                if cur:
                    c += cur[1] - cur[0]
                cur = [lo, hi]
            else:
                cur[1] = max(cur[1], hi)
        if cur:
            c += cur[1] - cur[0]
        cov += min(c, L)
    return cov / tot if tot else 1.0


def _contained(ga, gb, fam, T):
    """가족 fam 의 ga 도형이 T 로 옮긴 뒤 gb 안에 다 있는가."""
    if fam == "tr_line":
        sa = _segs_of(ga["tr_open"] + ga["tr_cutclosed"])
        sb = _segs_of(gb["tr_open"] + gb["tr_cutclosed"] + gb["tr_bent"] + [r for r, _ in gb["tr_rect"]])
        return _covered_frac(sa, sb, T) >= 0.98
    if fam == "tr_closed":
        sa = _segs_of(ga["tr_bent"] + [r for r, _ in ga["tr_rect"]])
        sb = _segs_of(gb["tr_bent"] + [r for r, _ in gb["tr_rect"]] + gb["tr_open"] + gb["tr_cutclosed"])
        return _covered_frac(sa, sb, T) >= 0.98
    if fam == "dv_rect":
        for ra, ia in ga[fam]:
            X, Y = _tf(T, *ia[2])
            if not any(abs(ia[0] - ib[0]) < 2 and abs(ia[1] - ib[1]) < 2 and math.hypot(ib[2][0] - X, ib[2][1] - Y) < 5 for rb, ib in gb[fam]):
                return False
        return True
    if fam == "tr_ins":
        for ra in ga[fam]:
            X, Y = _tf(T, ra["cx"], ra["cy"])
            if not any(abs(ra["w"] - rb["w"]) < 2 and abs(ra["h"] - rb["h"]) < 2 and math.hypot(rb["cx"] - X, rb["cy"] - Y) < 5 for rb in gb[fam]):
                return False
        return True
    return False


def _local_ok(fa, fb, T, pt, R):
    """fa 의 점 pt 둘레(반경 R)의 일반 선이 T 로 옮긴 뒤 fb 의 선 위에 대부분(80%) 놓이는가 (문틀·벽 선으로 같은 자리인지 확인)."""
    x, y = pt
    sa = [s for s in fa.segments if abs((s[0] + s[2]) / 2 - x) < R and abs((s[1] + s[3]) / 2 - y) < R]
    sa = [s for s in sa if math.hypot(s[2] - s[0], s[3] - s[1]) > 1]
    if len(sa) < 8:
        return False
    X, Y = _tf(T, x, y)
    sb = [s for s in fb.segments if abs((s[0] + s[2]) / 2 - X) < R * 1.5 and abs((s[1] + s[3]) / 2 - Y) < R * 1.5]
    if _covered_frac(sa[:600], sb, T) >= 0.8:
        return True
    # 한쪽(확대평면도)이 더 자세하면 반대 방향으로 본다: fb 의 둘레 선이 fa 에 다 있는가
    sb2 = [s for s in sb if abs((s[0] + s[2]) / 2 - X) < R and abs((s[1] + s[3]) / 2 - Y) < R and math.hypot(s[2] - s[0], s[3] - s[1]) > 1]
    if len(sb2) < 8:
        return False
    c, s_, dx, dy = T
    Ti = (c, -s_) + tuple(_tf_inv(T, 0, 0))
    sa2 = [s for s in fa.segments if abs((s[0] + s[2]) / 2 - x) < R * 1.5 and abs((s[1] + s[3]) / 2 - y) < R * 1.5]
    return _covered_frac(sb2[:600], sa2, Ti) >= 0.8


def _fam_size(g, fam):
    if fam == "tr_line":
        return sum(_plen(r["pts"]) for r in g["tr_open"] + g["tr_cutclosed"])
    if fam == "tr_closed":
        return sum(_plen(r["pts"], True) for r in g["tr_bent"]) + sum(_plen(r["pts"], True) for r, _ in g["tr_rect"])
    return len(g[fam])


def _xref_key(p):
    p = (p or "").replace("\\", "/").rstrip("/")
    return re.sub(r"\.(dwg|dxf)$", "", p.rsplit("/", 1)[-1], flags=re.I).strip().lower()


def _multi_detail(f):
    """한 도곽 안에 서로 다른 외부참조 파일을 실제 크기로 잘라(XCLIP) 넣은 것이 둘 이상이면 그 파일 이름들, 아니면 None.
    (Q현장 '지상1층 휀룸#1 확대평면도': 지하5~2층·지하1층·지상1층 xref 를 잘라 한 장에 모은 상세 → 제목의 층으로 셀 수 없다)
    축소 삽입(키플랜 등, 축척이 1에서 5% 넘게 다름)은 보지 않는다."""
    xs = set()
    for c in getattr(f, "clips", None) or []:
        xp = c.get("xref") or ""
        if not xp:
            continue
        try:
            if abs(abs(float(c.get("sx", 1))) - 1) > 0.05 or abs(abs(float(c.get("sy", 1))) - 1) > 0.05:
                continue
        except (TypeError, ValueError):
            continue
        k = _xref_key(xp)
        if k:
            xs.add(k)
    return sorted(xs) if len(xs) >= 2 else None


class _Ctx:
    """현장 한 곳의 금속 도곽 정리 결과 (두 함수가 같이 쓴다)."""
    def __init__(self, frames, plan_frames):
        merged = {}      # v68 n14: '기준층' 소제목으로 두 번 든 장은 태그를 합쳐 한 장으로(반쪽 태그만 보이던 것)
        for e in plan_frames or []:
            old = merged.get(id(e[0]))
            merged[id(e[0])] = e if old is None else (old[0], old[1], list(old[2]) + list(e[2]))
        self.plan_frames = list(merged.values())
        self.plan_ids = {id(f) for f, _, _ in self.plan_frames}
        cands = _candidate_frames(frames, self.plan_frames)
        # v46 (2): 제목에 층이 하나인데 안에 다른 층 평면 그림이 같이 든 도곽(마리아동탄 주차계획도 도곽 16: 지하3층 + 지하2층)
        self.mf_notes, self.mf_excluded = [], []
        if MF_SPLIT:
            out_ = []
            for f in cands:
                if not floors_from_title(getattr(f, "title", "") or "") or id(f) in self.plan_ids:
                    out_.append(f)
                    continue
                try:
                    parts, fls, why = _mf_split(f)
                except Exception as ex:
                    parts, fls, why = None, [], ""
                    self.mf_notes.append(f"{_ftitle(f)} 여러 층 도곽 검사 실패: {ex}")
                if parts is None:
                    out_.append(f)
                elif parts:
                    out_ += parts
                    self.mf_notes.append(f"{_ftitle(f)} 안의 층별 평면 그림 {len(parts)}개(" + ", ".join(p.title for p in parts)
                                         + ")를 그림 사이 빈 틈으로 나눠 층마다 따로 봄(금속 도형은 모두 한쪽 그림 안)")
                else:
                    self.mf_excluded.append((f, fls, why))
                    self.mf_notes.append(f"{_ftitle(f)} 에 {', '.join(_flabel((x,)) for x in fls)} 평면 그림이 같이 있는데 나누지 못함({why}) "
                                         "→ 금속(트렌치·집수정·재료분리대) 기준 도곽 후보에서 뺌, 이 도곽의 표시는 확인 필요"
                                         + _mf_clues(f))
            cands = out_
            for f, fls, _w in self.mf_excluded:
                alone = [x for x in fls if not any(tuple(floors_from_title(getattr(g, "title", "") or "")) == (x,) for g in cands)]
                if alone:
                    self.mf_notes.append(f"{_ftitle(f)} 을 빼면 {', '.join(_flabel((x,)) for x in alone)} 은 금속을 볼 다른 평면도가 없음 → 그 층 금속 물량 미확정")
        # 여러 상세를 모은 도곽은 합계·대표 도곽 고르기에서 뺀다 (근거에만 적는다) (v26)
        self.multi = []
        for f in cands:
            try:
                xs = _multi_detail(f)
            except Exception:
                xs = None
            if xs:
                self.multi.append((f, xs))
        mids = {id(f) for f, _ in self.multi}
        self.frames = [f for f in cands if id(f) not in mids]
        self.info = {}
        for f in cands:
            s, ok = _scale(f)
            self.info[id(f)] = {"f": f, "s": s, "s_ok": ok, "fl": tuple(floors_from_title(getattr(f, "title", "") or "")),
                                "g": _frame_metal(f, s)}
        self._off_cache = {}
        self._cont_cache = {}
        self.src_bounds = defaultdict(list)          # 원본 DXF → 그 파일 도곽들의 범위 (도곽 옆 범례를 다른 도곽 것과 가르는 데)
        for f in frames:
            try:
                self.src_bounds[getattr(f, "source", None)].append(tuple(f.bounds))
            except Exception:
                pass
        # 표제란 글자: 금속 도곽의 40% 이상에 나오는 글자
        cnt = Counter()
        for f in cands:                              # (상세 모음 도곽까지 포함: v25 와 같은 기준)
            cnt.update({t.text for t in f.texts})
        n = len(cands)
        self.boiler = {k for k, v in cnt.items() if n >= 4 and v >= 0.4 * n}

    def side_texts(self, f):
        """도곽 오른쪽 바깥 표제란 띠(도곽 폭의 30% 안, 같은 높이, 다른 도곽 밖)에 있는 재료분리대 범례용 글자.
        도곽·표제란을 외부참조로 그려 도곽을 글자 간격으로 추정한 현장(L현장)은 범례가 도곽 사각형 밖에 놓인다."""
        try:
            from .. import dxf_source as _ds
            src = getattr(f, "source", None)
            lst = _ds.SIDE_TEXTS.get(src) or []
            if not lst:
                return []
            x0, y0, x1, y1 = f.bounds
            W = x1 - x0
            others = [b for b in self.src_bounds.get(src, []) if b != tuple(f.bounds)]
            return [t for t in lst if x1 < t.cx <= x1 + 0.3 * W and y0 <= t.cy <= y1
                    and not any(b[0] <= t.cx <= b[2] and b[1] <= t.cy <= b[3] for b in others)]
        except Exception:
            return []

    def multi_note(self, fam=None, texts=None):
        """상세 모음 도곽 중 fam 도형(또는 texts(f) 가 돌려주는 글자)이 있는 것의 근거 글. 없으면 ''."""
        out = []
        for f, xs in self.multi:
            inf = self.info[id(f)]
            g, s = inf["g"], inf["s"]
            if fam == "tr_line":
                v = sum(_plen(r["pts"]) for r in g["tr_open"]) * s
                what = f"선 {_fmt(v)}" if v > 0 else ""
            elif fam == "tr_ins":
                what = f"덮개 블록 {len(g['tr_ins'])}장" if g["tr_ins"] else ""
            elif fam == "tr_closed":
                what = (f"사각형 {len(g['tr_rect'])}개, 꺾인 폐합선 {len(g['tr_bent'])}개") if (g["tr_rect"] or g["tr_bent"]) else ""
            elif fam == "dv_rect":
                what = f"사각형 {len(g['dv_rect'])}개" if g["dv_rect"] else ""
            elif texts is not None:
                n = len(texts(f))
                what = f"글자·기호 {n}회" if n else ""
            else:
                what = ""
            if what:
                out.append(f"{_ftitle(f)} {what} (잘라 넣은 외부참조 {', '.join(xs)})")
        return ("상세 모음 도곽(층별 평면도와 겹침, 합계에 넣지 않음): " + "; ".join(out)) if out else ""

    def offsets(self, fa, fb):
        k = (id(fa), id(fb))
        if k not in self._off_cache:
            try:
                self._off_cache[k] = _offsets(fa, fb, self.info[id(fa)]["g"], self.info[id(fb)]["g"], self.boiler)
            except Exception:
                self._off_cache[k] = []
        return self._off_cache[k]

    def contained_in(self, fa, fb, fam):
        """fa 의 fam 도형이 fb 에 다 들어가면 그 변환(T), 아니면 None.
        후보 변환: 글자·도형 표가 3 이상인 것 + 도곽 위치 차이(같은 그림을 같은 자리에 둔 개정본).
        재료분리대처럼 도형이 한두 개뿐이면 우연히 맞을 수 있으므로, 표가 모자란 변환은 사각형 둘레의 일반 선까지 맞는지 본다."""
        key = (id(fa), id(fb), fam)
        if key in self._cont_cache:
            return self._cont_cache[key]
        ia, ib = self.info[id(fa)], self.info[id(fb)]
        res = None
        # v27: 치수 비율로 잰 축척이 5% 안에서만 다르면(R현장확대평면도 '-1' 도곽 1.03 / 창호평면도 1) 도면 단위 그대로의 도형이
        # 다른 도곽에 다 들어가는지로 같은 그림인지 본다 (도형 비교는 원래 도면 단위로 한다)
        if abs(ia["s"] - ib["s"]) <= 1e-6 or abs(ia["s"] - ib["s"]) <= 0.05 * max(ia["s"], ib["s"]):
            cands = [(T, n) for T, n in self.offsets(fa, fb)]
            try:
                fT = (1, 0, round(fb.bounds[0] - fa.bounds[0]), round(fb.bounds[1] - fa.bounds[1]))
                if all(abs(fT[2] - T[2]) > 5 or abs(fT[3] - T[3]) > 5 or T[:2] != (1, 0) for T, _ in cands):
                    cands.append((fT, 0))
            except Exception:
                pass
            for T, n in cands:
                if not _contained(ia["g"], ib["g"], fam, T):
                    continue
                if fam == "dv_rect" and (n < 3 + len(ia["g"]["dv_rect"])):
                    # 표가 사각형 자신에게서만 나왔을 수 있다 → 사각형 둘레의 일반 선이 같은지 확인
                    if not all(_local_ok(fa, fb, T, ri[2], 1500.0 / ia["s"]) for _, ri in ia["g"]["dv_rect"]):
                        continue
                res = T
                break
            if res is None and fam == "dv_rect" and ia["g"]["dv_rect"]:
                # 사각형끼리만 맞춰 본 변환(표가 적어 후보에 없던 것)도 둘레 선이 같으면 쓴다
                r0 = ia["g"]["dv_rect"][0][1]
                for _, ib0 in ib["g"]["dv_rect"]:
                    if abs(r0[0] - ib0[0]) >= 2 or abs(r0[1] - ib0[1]) >= 2:
                        continue
                    for c, s_ in ROTS:
                        lx, ly = c * r0[3][0] - s_ * r0[3][1], s_ * r0[3][0] + c * r0[3][1]
                        if abs(abs(lx * ib0[3][0] + ly * ib0[3][1]) - 1) > 1e-3:
                            continue
                        X, Y = c * r0[2][0] - s_ * r0[2][1], s_ * r0[2][0] + c * r0[2][1]
                        T = (c, s_, ib0[2][0] - X, ib0[2][1] - Y)
                        if _contained(ia["g"], ib["g"], fam, T) and \
                                all(_local_ok(fa, fb, T, ri[2], 1500.0 / ia["s"]) for _, ri in ia["g"]["dv_rect"]):
                            res = T
                            break
                    if res is not None:
                        break
        self._cont_cache[key] = res
        return res

    def pick(self, fam):
        """가족 fam 이 있는 도곽을 층별로 묶어 한 번만 셀 도곽을 고른다.
        반환: (kept: [(층, [도곽…])], dups: {id(도곽): (같은 것으로 본 도곽, 같은 것인지 일부인지)}, nofloor: [도곽])"""
        groups = defaultdict(list)
        nofloor = []
        for f in self.frames:
            inf = self.info[id(f)]
            if _fam_size(inf["g"], fam) <= 0:
                continue
            (groups[inf["fl"]] if inf["fl"] else nofloor).append(f)
        kept, dups = [], {}
        for fl, fs in groups.items():
            fs.sort(key=lambda f: (0 if id(f) in self.plan_ids else 1, -_fam_size(self.info[id(f)]["g"], fam)))
            keep = []
            for f in fs:
                hit = None
                for k in keep:
                    if self.contained_in(f, k, fam) is not None:
                        hit = k
                        break
                if hit is not None:
                    dups[id(f)] = hit
                else:
                    keep.append(f)
            # 먼저 고른 도곽이 나중 도곽에 다 들어가면(앞 도곽이 일부만 그림) 앞 도곽을 뺀다
            changed = True
            while changed and len(keep) > 1:
                changed = False
                for a in list(keep):
                    for b in keep:
                        if a is not b and self.contained_in(a, b, fam) is not None:
                            keep.remove(a)
                            dups[id(a)] = b
                            for k_, v_ in list(dups.items()):
                                if v_ is a:
                                    dups[k_] = b
                            changed = True
                            break
                    if changed:
                        break
            kept.append((fl, keep))
        kept.sort(key=lambda x: floor_sort_key(x[0][0]))
        return kept, dups, nofloor

    def tags_for(self, f):
        """도곽 f 의 문 부호 태그 [(부호, x, y)]. f 가 창호평면도가 아니면 같은 층 창호평면도의 태그를 평행 이동해 가져온다."""
        for pf, fl, tg in self.plan_frames:
            if pf is f:
                return [(t[0], t[3].cx, t[3].cy) for t in tg], None
        fl = self.info[id(f)]["fl"]
        for pf, pfl, tg in self.plan_frames:
            if tuple(floors_from_title(getattr(pf, "title", "") or "")) != fl or id(pf) not in self.info:
                continue
            T = self.contained_in(f, pf, "dv_rect")
            if T is not None:
                return [(t[0],) + tuple(_tf_inv(T, t[3].cx, t[3].cy)) for t in tg], pf
        return [], None


# ---------------------------------------------------------------------------------------------------------
# 하드웨어 일람표 (Q현장식): 문 목록(DOOR TYPE … H/W SET) → SET 표(SET NO. | Q'TY | CODE | DESCRIPTION)의 FLOOR HINGE 개수
HW_TITLE = re.compile(r"하드웨어|HARDWARE|도어\s*일람|DOOR\s*SCHEDULE", re.I)
SET_NO = re.compile(r"^\s*(\d{3}[A-Z]{0,3})\s*$")
SET_HDR = re.compile(r"^\s*SET\s*NO\.?\s*$", re.I)
QTY_HDR = re.compile(r"^\s*Q\s*['`’]?\s*TY\s*$", re.I)


def _code_key(c):
    """부호 비교용: 띄어쓰기·하이픈 없애고 숫자 앞 0 을 뗀다 (일람표 'FSD-05' = 평면도 'FSD-5')."""
    k = re.sub(r"[\s\-]", "", c or "").upper()
    return re.sub(r"(?<=[A-Z])0+(?=\d)", "", k)


def _read_set_table(f):
    """SET 표 도곽 → {SET 번호: FLOOR HINGE 개수 합(없으면 0) 또는 None(못 읽음)}.
    SET 칸의 경계는 표의 가로선으로 정한다(번호 글자는 칸 가운데쯤에 있고 품목 줄은 그 위아래로 퍼져 있다)."""
    out = {}
    hdrs = sorted([t for t in f.texts if SET_HDR.match(t.text)], key=lambda t: t.cx)
    if not hdrs:
        return out
    qtys = [t for t in f.texts if QTY_HDR.match(t.text)]
    hsegs = [(min(x0, x1), max(x0, x1), (y0 + y1) / 2) for x0, y0, x1, y1 in f.segments if abs(y1 - y0) < 1 and abs(x1 - x0) > 1]
    for i, h in enumerate(hdrs):
        nx = hdrs[i + 1].cx if i + 1 < len(hdrs) else f.bounds[2]
        q = [t for t in qtys if h.cx < t.cx < nx and abs(t.cy - h.cy) < 3 * max(h.y1 - h.y0, 1)]
        if not q:
            continue
        qx = min(q, key=lambda t: t.cx - h.cx).cx
        lo = h.cx - (qx - h.cx)
        ys = sorted({round(y) for x0, x1, y in hsegs if x0 <= h.cx and x1 >= qx and y > h.cy})
        if len(ys) < 2:
            continue
        col = [t for t in f.texts if lo <= t.cx < nx - (qx - h.cx) and t.cy > h.cy]
        for t in col:
            m = SET_NO.match(t.text)
            if not m or abs(t.cx - h.cx) > abs(qx - h.cx) * 0.8:
                continue
            up = [y for y in ys if y < t.cy]
            dn = [y for y in ys if y > t.cy]
            if not up or not dn:
                continue
            y0, y1 = max(up), min(dn)
            rows = [u for u in col if y0 < u.cy < y1]
            n = 0
            for u in rows:
                if FH_RE.search(u.text):
                    hh = max(u.y1 - u.y0, 1)
                    qq = [v for v in rows if abs(v.cy - u.cy) < hh * 0.6 and abs(v.cx - qx) < (qx - h.cx) * 0.6 and re.fullmatch(r"\s*\d{1,2}\s*", v.text)]
                    if len(qq) != 1:
                        n = None
                        break
                    n += int(qq[0].text)
            sno = m.group(1).upper()
            out[sno] = None if (sno in out and out[sno] != n) else n
    return out


def hardware_floor_hinges(frames, codes):
    """하드웨어 일람표에서 {문 부호: (SET 번호들, 플로어힌지 개수, 근거)}.
    끝까지 연결된 부호만 돌려준다: 문 목록의 그 부호 줄마다 H/W SET 번호 → SET 표에서 그 번호 칸의 FLOOR HINGE 줄과 개수.
    한 부호의 줄들이 서로 다른 개수의 SET 을 가리키면 쓰지 않는다. 문 번호로 적는 양식(R현장A62→A63)은 하지 않는다."""
    out = {}
    hw = [f for f in frames if HW_TITLE.search(re.sub(r"\s", "", getattr(f, "title", "") or ""))
          or re.search(r"하드웨어|HARDWARE", getattr(f, "file", "") or "", re.I)]
    if not hw:
        return out, "하드웨어 일람표 도곽 없음"
    norm = {_code_key(c): c for c in codes}
    sets = {}
    links = defaultdict(list)          # 부호 → [SET 번호] (문 목록 줄마다)
    door_w = defaultdict(set)          # 부호 → {문 목록 DOOR SIZE W}
    for f in hw:
        try:
            for k, v in _read_set_table(f).items():
                sets[k] = None if (k in sets and sets[k] != v) else v
        except Exception:
            pass
        # 문 목록: DOOR TYPE 칸의 부호(한 칸에 'SSD-12 / SSD-12a /' 처럼 여러 줄로 적히기도 함) → 같은 줄의 H/W SET 칸
        set_cols = sorted(t.cx for t in f.texts if re.fullmatch(r"\s*SET\s*", t.text, re.I))
        if not set_cols:
            continue
        lines = []
        for t in f.texts:
            parts = [x for x in re.split(r"[/,]", t.text) if x.strip()]
            cs = [norm.get(_code_key(x)) for x in parts]
            if parts and all(cs):
                lines.append((t, cs))
        lines.sort(key=lambda a: (round(a[0].cx), a[0].cy))
        cells = []
        for t, cs in lines:
            h = max(t.y1 - t.y0, 1)
            c = cells[-1] if cells else None
            if c and abs(c["x"] - t.cx) < h and t.cy - c["y1"] <= 1.6 * h and c["open"]:
                c["codes"] += cs; c["y1"] = t.cy; c["open"] = t.text.rstrip().endswith(("/", ","))
            else:
                cells.append({"x": t.cx, "y0": t.cy, "y1": t.cy, "h": h, "codes": list(cs), "open": t.text.rstrip().endswith(("/", ","))})
        w_cols = sorted(t.cx for t in f.texts if re.fullmatch(r"\s*W\s*", t.text))
        for c in cells:
            right = [x for x in set_cols if x > c["x"]]
            if not right:
                continue
            sx = min(right)
            wr = [x for x in w_cols if c["x"] < x < sx]
            if wr:
                wx = min(wr)
                ww = [u for u in f.texts if abs(u.cx - wx) < (wx - c["x"]) * 0.5 and c["y0"] - 0.6 * c["h"] <= u.cy <= c["y1"] + 0.6 * c["h"]
                      and re.fullmatch(r"\s*\d{1,2},?\d{3}\s*", u.text)]
                if len(ww) == 1:
                    for code in c["codes"]:
                        door_w[code].add(int(ww[0].text.replace(",", "")))
            w = (sx - c["x"]) * 0.3
            cand = [u for u in f.texts if abs(u.cx - sx) < w and c["y0"] - 0.6 * c["h"] <= u.cy <= c["y1"] + 0.6 * c["h"] and SET_NO.match(u.text)]
            if len(cand) == 1:
                for code in c["codes"]:
                    links[code].append(SET_NO.match(cand[0].text).group(1).upper())
    for c, ss in links.items():
        ns = {sets.get(s, "x") for s in ss}
        if len(ns) != 1:
            continue
        n = next(iter(ns))
        if n is None or n == "x":
            continue
        su = sorted(set(ss))
        out[c] = (su, n, f"{c} → SET {'/'.join(su)} → FLOOR HINGE {n}개" if n else f"{c} → SET {'/'.join(su)} (FLOOR HINGE 없음)")
    hardware_floor_hinges.door_w = {k: sorted(v) for k, v in door_w.items()}
    return out, (f"하드웨어 일람표 {len(hw)}장에서 SET {len(sets)}개(그중 못 읽음 {sum(1 for v in sets.values() if v is None)}), "
                 f"문 목록에서 부호→SET 연결 {len(links)}종, 끝까지 연결된 부호 {len(out)}종")


# ---------------------------------------------------------------------------------------------------------
# 하드웨어 일람표 (R현장식, v27): 문 번호 목록(문일람표 A62: 문 번호 | … | HDWE SET NO | 비고) → SET LIST(A63: HW SET | Q_TY | DESCRIPTION)
# 의 FLOOR CLOSER 줄 Q_TY = 플로어힌지 개수 (FLOOR CLOSER = 플로어힌지, 2026-11-25 사용자 확인).
# 'DBL/A'(양방향), 개폐방향 'D/A' 는 문짝 수가 아니므로 쓰지 않는다. SET 칸이 '일식'·빈칸인 문은 'SET 미판독'(힌지 0개로 치지 않음).
HW_SET_HDR = re.compile(r"^\s*H\s*/?\s*W\s*SET\s*$", re.I)
QTY_HDR2 = re.compile(r"^\s*Q\s*[_'`’]?\s*TY\s*$", re.I)
DOOR_NO_HEAD2 = re.compile(r"^(문번호|도어번호|DOORNO\.?|DOORNUMBER|문NO\.?)$", re.I)
DOOR_NO_RE2 = re.compile(r"^\s*([A-Z]{0,2})\s*-?\s*(\d{2,4}[A-Z]?)\s*$")
REF_RE = re.compile(r"창호\s*입면도\s*참조\s*\(\s*([A-Z]+)\s*-\s*(\d+[A-Z]?)\s*\)")
FRAME_TXT = re.compile(r"(문틀|FRAME)\s*[:：]?\s*([0-9]{2,3}\s*[X×*x]\s*[0-9]{2,3}(?:\s*[X×*x~]\s*[0-9.]+\s*T?)?)", re.I)
DOOR_TYPES = re.compile(r"^(F?A?S{0,2}D|F?SD|PD|AD|LD|FD|ASD|FASD|SSD|FSSD|ASSD|SGD|ABD|WD|STD|GD|FASSD)$")


def _read_set_list(f):
    """SET LIST 도곽 → {SET 번호(문자열): FLOOR CLOSER 개수 합(없으면 0) 또는 None(개수를 못 읽음)}."""
    out = {}
    heads = sorted([t for t in f.texts if HW_SET_HDR.match(t.text)], key=lambda t: t.cx)
    qtys = [t for t in f.texts if QTY_HDR2.match(t.text)]
    for h in heads:
        hh = max(h.y1 - h.y0, 1e-9)
        q = [t for t in qtys if t.cx > h.cx and abs(t.cy - h.cy) < hh * 0.6]
        if not q:
            continue
        qx = min(q, key=lambda t: t.cx).cx
        nx = min([o.cx for o in heads if o.cx > h.cx + hh], default=f.bounds[2])
        col = [t for t in f.texts if h.cx - hh * 3 <= t.cx < nx - hh * 3 and t.cy > h.cy + hh]
        nos = sorted([t for t in col if abs(t.cx - h.cx) < hh * 1.5 and re.fullmatch(r"\s*\d{1,2}\s*", t.text)], key=lambda t: t.cy)
        for k, n in enumerate(nos):
            y0 = n.cy - hh * 0.6
            y1 = nos[k + 1].cy - hh * 0.6 if k + 1 < len(nos) else float("inf")
            rows = [t for t in col if y0 <= t.cy < y1 and t.cx > qx + hh * 2]
            v = 0
            for it in rows:
                if re.search(_FC, it.text, re.I):
                    qq = [d for d in col if abs(d.cx - qx) < hh * 1.5 and abs(d.cy - it.cy) < hh * 0.6 and re.fullmatch(r"\s*\d{1,2}\s*", d.text)]
                    if len(qq) != 1 or v is None:
                        v = None
                    else:
                        v += int(qq[0].text)
            sno = n.text.strip()
            out[sno] = None if (sno in out and out[sno] != v) else v
    return out


def _read_door_numbers(f):
    """문일람표(문 번호 목록) 도곽의 모든 줄(크기 칸이 '창호입면도참조 (SSW-6A)' 뿐인 줄 포함) → [{no, cells{머리글: 값}, floor}].
    머리글 칸에 가장 가까운 칸으로 값을 나눈다."""
    out = []
    heads = sorted([t for t in f.texts if t.angle == 0 and DOOR_NO_HEAD2.match(re.sub(r"\s", "", t.text))], key=lambda t: t.cx)
    for hi, hd in enumerate(heads):
        hh = max(hd.y1 - hd.y0, 1e-9)
        nx = heads[hi + 1].cx if hi + 1 < len(heads) else f.bounds[2]
        fl = [t for t in f.texts if re.sub(r"\s", "", t.text) == "층별" and abs(t.cy - hd.cy) < hh * 2 and t.cx < hd.cx]
        left = max(fl, key=lambda t: t.cx).cx - hh * 3 if fl else hd.cx - hh * 8
        right = nx - (hd.cx - left)
        first = min([t.cy for t in f.texts if DOOR_NO_RE2.match(t.text) and abs(t.cx - hd.cx) <= hh * 3 and t.cy > hd.cy + hh * 2]
                    or [hd.cy + hh * 4])
        hcols = sorted([t for t in f.texts if abs(t.cy - hd.cy) <= hh * 3.5 and t.cy < first - hh * 0.7 and left <= t.cx < right and t.angle == 0
                        and re.search(r"[가-힣A-Za-z(]", t.text)], key=lambda t: t.cx)
        cols = []
        for t in hcols:
            for c in cols:
                if abs(c[0] - t.cx) < hh * 1.5:
                    c[1].append(t.text)
                    break
            else:
                cols.append([t.cx, [t.text]])
        cols = [(x, " ".join(v)) for x, v in cols]
        if not cols:
            continue
        floors = sorted([t for t in f.texts if fl and abs(t.cx - fl[0].cx) < hh * 4 and t.cy > hd.cy + hh and re.search(r"층|RF|PH", t.text)],
                        key=lambda t: t.cy)
        for t in f.texts:
            if not DOOR_NO_RE2.match(t.text) or abs(t.cx - hd.cx) > hh * 3 or t.cy <= hd.cy + hh * 2:
                continue
            line = sorted([u for u in f.texts if abs(u.cy - t.cy) <= hh * 0.6 and left <= u.cx < right and u is not t], key=lambda u: u.cx)
            cells = {}
            for u in line:
                c = min(cols, key=lambda c: abs(c[0] - u.cx))[1]
                cells.setdefault(c, []).append(u.text.strip())
            f_ = [x for x in floors if x.cy <= t.cy + hh]
            out.append({"no": re.sub(r"\s", "", t.text), "floor": f_[-1].text if f_ else "",
                        "cells": {k: " | ".join(v) for k, v in cells.items()}, "frame": f})
    return out


def door_hardware_sc(frames, by_code):
    """R현장식 문 번호 → 하드웨어 SET → FLOOR CLOSER 개수.
    반환 (doors {문 번호: {...}}, 요약 dict) — 양식이 없으면 ({}, None).
    doors[no] = {set, fc(개수 또는 None=SET 미판독), fire(비고·참조 부호로 방화문), note, w(폭 또는 None), wsrc, ref, room, whole(전체 폭으로 보임)}"""
    hw = [f for f in frames if any(HW_SET_HDR.match(t.text) for t in f.texts)]
    dl = [f for f in frames if any(t.angle == 0 and DOOR_NO_HEAD2.match(re.sub(r"\s", "", t.text)) for t in f.texts)]
    if not hw or not dl:
        return {}, None
    sets = {}
    for f in hw:
        for k, v in _read_set_list(f).items():
            sets[k] = None if (k in sets and sets[k] != v) else v
    if not sets:
        return {}, None
    rows = []
    for f in dl:
        rows += _read_door_numbers(f)
    doors, dup = {}, []
    for r in rows:
        c = r["cells"]
        txt = " ".join(c.values())
        m = REF_RE.search(txt)
        ref = f"{m.group(1)}-{m.group(2)}" if m else ""
        st = next((v for k, v in c.items() if re.search(r"HDWE|SET", k, re.I)), "").strip()
        szc = next((v for k, v in c.items() if re.search(r"문\s*크기|W\s*x\s*H", k, re.I)), "")
        sz = re.search(r"(\d{3,5})\s*[xX×]\s*(\d{3,5})", szc or "")
        w, wsrc, whole = (int(sz.group(1)), "문일람표 문 크기", False) if sz else (None, "", False)
        if w is None and ref:
            it = by_code.get(ref)
            if it is not None and it.width:
                w, wsrc = it.width, f"창호일람표 {ref} 폭"
                # 참조 부호가 창(SSW·AW 등, 문이 아닌 종류)이면 일람표 폭은 옆 고정창을 포함한 전체 폭일 수 있다
                whole = not DOOR_TYPES.match(it.type or "")
            else:
                wsrc = f"창호일람표에서 {ref} 폭 못 찾음"
        fire = bool(re.search(r"방화", txt)) or bool(re.match(r"^F", ref))
        if not re.fullmatch(r"\d{1,2}", st or "") or st not in sets:
            fc, fsrc = None, (f"SET 칸 '{st}'" if st else "SET 칸 비어 있음")
        elif sets[st] is None:
            fc, fsrc = None, f"SET {st}: FLOOR CLOSER 개수 못 읽음"
        else:
            fc, fsrc = sets[st], f"SET {st} FLOOR CLOSER {sets[st]}개"
        note = next((v for k, v in c.items() if "비고" in k), "")
        rec = {"no": r["no"], "set": st, "fc": fc, "fsrc": fsrc, "fire": fire, "note": note, "w": w, "wsrc": wsrc, "ref": ref,
               "room": next((v for k, v in c.items() if "적용실" in k), ""), "whole": whole, "floor": r["floor"]}
        if r["no"] in doors:
            if doors[r["no"]] != rec:
                # 철물 2차: 같은 번호가 다른 층 묶음에 또 나오면(예: 동마다 A01) 버리지 않고 '번호@층' 으로 따로 둔다
                # (예전에는 첫 기록만 남겨 조용히 빠졌다. R현장2020·2021판은 해당 없음)
                dup.append(r["no"])
                k2 = f"{r['no']}@{r['floor'] or '?'}"
                while k2 in doors:
                    k2 += "'"
                doors[k2] = rec
            continue
        doors[r["no"]] = rec
    fcd = [d for d in doors.values() if d["fc"]]
    unk = [d for d in doors.values() if d["fc"] is None]
    summ = {"n": len(doors), "rows": len(rows), "fc": len(fcd), "fc1": sum(1 for d in fcd if d["fc"] == 1), "fc2": sum(1 for d in fcd if d["fc"] == 2),
            "fc_other": sum(1 for d in fcd if d["fc"] not in (1, 2)), "fire_fc": [d["no"] for d in fcd if d["fire"]],
            "fire_n": sum(1 for d in doors.values() if d["fire"]),
            "unk": [d["no"] for d in unk], "sets": sets, "dup": dup,
            "hw_frames": [_ftitle(f) for f in hw], "dl_frames": [_ftitle(f) for f in dl]}
    return doors, summ


def _sc_hw_row(summ):
    """금속물량 '재료분리대' 참고 줄 (R현장식 하드웨어 일람표)."""
    ev = (f"FLOOR CLOSER 확인 문 번호 {summ['fc']}개(1개 {summ['fc1']}문, 2개 {summ['fc2']}문"
          + (f", 그 밖 {summ['fc_other']}문" if summ["fc_other"] else "") + f") / SET 미판독 {len(summ['unk'])}개"
          + (": " + ", ".join(summ["unk"]) if summ["unk"] else "")
          + f". 문일람표 문 번호 {summ['n']}개(줄 {summ['rows']}), 방화문 표기 문 {summ['fire_n']}개"
          + (f", FLOOR CLOSER 문 중 방화문 {len(summ['fire_fc'])}개({', '.join(summ['fire_fc'])})" if summ["fire_fc"] else ", FLOOR CLOSER 문 중 방화문 0")
          + (f", 같은 문 번호가 다른 내용으로 두 번 {len(summ['dup'])}개({', '.join(summ['dup'][:10])})" if summ["dup"] else "")
          + ". SET별 FLOOR CLOSER 개수: "
          + ", ".join(f"SET {k} {'?' if v is None else v}" for k, v in sorted(summ["sets"].items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 999) if v != 0)
          + " (나머지 SET 0). 'DBL/A'·개폐방향 'D/A' 는 문짝 수가 아니므로 쓰지 않음. SET 미판독 문은 힌지 0개로 치지 않음."
          + f" 문일람표 {', '.join(summ['dl_frames'])} / 하드웨어 일람표 {', '.join(summ['hw_frames'])}")
    return {"구분": "재료분리대", "항목": "플로어힌지 문(하드웨어 일람표, 참고)", "규격": "문 번호 → HDWE SET → FLOOR CLOSER", "단위": "개", "수량": None,
            "근거": ev}


def _bg_hw_row(hwmap, hwnote):
    """금속물량 '재료분리대' 참고 줄 (Q현장식 하드웨어 일람표: 부호 단위)."""
    fh = sorted((c, v) for c, v in hwmap.items() if v[1])
    no = sorted(c for c, v in hwmap.items() if not v[1])
    ev = (f"FLOOR HINGE 가 있는 SET 에 연결된 부호 {len(fh)}종: " + ", ".join(f"{c}({v[1]}개)" for c, v in fh)
          + (f" / FLOOR HINGE 없는 SET 에 연결된 부호 {len(no)}종" if no else "") + f". {hwnote}")
    return {"구분": "재료분리대", "항목": "플로어힌지 문(하드웨어 일람표, 참고)", "규격": "부호 → H/W SET → FLOOR HINGE", "단위": "종", "수량": None,
            "근거": ev}


# ---------------------------------------------------------------------------------------------------------
# 철물 2차 (2026-11-28): 하드웨어 SET 양식을 문 줄 단위로 읽는다 (조사 docs/조사_철물_2026-11-28, 검토자 검토 A·D4·D5).
#  - 표는 괘선(가로·세로 선)으로 칸을 나눈다. 글자 위치만으로 나누면 두 줄로 적힌 칸·병합 칸에서 조용히 틀린다.
#  - SET 품목 줄: 원문 DESCRIPTION 과 CODE·MODEL 그대로. 단위는 표에 없으므로(머리글 Q'TY) '개'로 쓰고 근거에 적는다.
#  - 문 수는 평면도 수량과 맞는 범위만 확정한다. 다르면 일람표 수는 근거에만 두고 그 문 줄은 '확인 필요'(수량 비움).
#  - 못 읽은 칸(SET 표에 없는 번호, 빈 SET 칸, 일식, 개수 못 읽음)은 0 이 아니라 '확인 필요'로 남긴다.
HW_ITEM_UNIT = "개"
HW_UNIT_NOTE = "단위: SET 표 Q'TY 칸 숫자(도면에 단위 글자 없음)"


def _grid(f):
    """도곽의 가로선 [(x0, x1, y)] 과 세로선 x 목록(중복 제거)."""
    H = [(min(a, c), max(a, c), (b + d) / 2) for a, b, c, d in f.segments if abs(b - d) < 1 and abs(a - c) > 1]
    V = sorted({round((a + c) / 2, 1) for a, b, c, d in f.segments if abs(a - c) < 1 and abs(b - d) > 1})
    return H, V


def _col_span(V, x):
    """x 를 감싸는 세로선 두 개 (왼쪽, 오른쪽). 못 찾으면 None."""
    lo = [v for v in V if v < x]
    hi = [v for v in V if v > x]
    return (max(lo), min(hi)) if lo and hi else None


def _uniq_y(ys, tol):
    out = []
    for y in sorted(ys):
        if not out or y - out[-1] > tol:
            out.append(y)
    return out


def _bg_set_items(f):
    """Q현장식 HARDWARE SET 표 도곽 → {SET 번호: {"items": [(개수, CODE, DESCRIPTION, MODEL)], "bad": [못 읽은 글]}}.
    SET 칸 경계는 가로 괘선, 열 경계는 세로 괘선."""
    out = {}
    H, V = _grid(f)
    hdrs = sorted([t for t in f.texts if SET_HDR.match(t.text)], key=lambda t: t.cx)
    for h in hdrs:
        hh = max(h.y1 - h.y0, 1)
        row = [t for t in f.texts if abs(t.cy - h.cy) < hh * 0.6 and t.cx > h.cx]
        q = min([t for t in row if QTY_HDR.match(t.text)], key=lambda t: t.cx, default=None)
        if q is None:
            continue
        nxt = min([o.cx for o in hdrs if o.cx > q.cx], default=f.bounds[2])
        heads = {}
        for t in row:
            if t.cx >= nxt:
                continue
            k = re.sub(r"[\s.]", "", t.text).upper()
            if k in ("CODE", "DESCRIPTION", "MODELNO"):
                heads[k] = t
        spans = {"set": _col_span(V, h.cx), "qty": _col_span(V, q.cx)}
        for k, t in heads.items():
            spans[k] = _col_span(V, t.cx)
        if not spans["set"] or not spans["qty"] or not all(spans.get(k) for k in ("CODE", "DESCRIPTION", "MODELNO")):
            continue
        x_l, x_r = spans["set"][0], spans["MODELNO"][1]
        ys = _uniq_y([y for x0, x1, y in H if x0 <= spans["set"][0] + 1 and x1 >= spans["qty"][1] - 1 and y > h.cy], hh * 0.3)
        col = [t for t in f.texts if x_l < t.cx < x_r and t.cy > h.cy + hh]
        for t in col:
            m = SET_NO.match(t.text)
            if not m or not (spans["set"][0] < t.cx < spans["set"][1]):
                continue
            up = [y for y in ys if y < t.cy]
            dn = [y for y in ys if y > t.cy]
            if not up or not dn:
                continue
            y0, y1 = max(up), min(dn)
            band = [u for u in col if y0 < u.cy < y1 and u is not t]
            items, bad, used = [], [], set()
            for v in sorted([u for u in band if spans["qty"][0] < u.cx < spans["qty"][1]], key=lambda u: u.cy):
                vh = max(v.y1 - v.y0, 1)
                ln = [u for u in band if abs(u.cy - v.cy) < vh * 0.6 and u.cx > spans["qty"][1]]
                cell = {k: " ".join(u.text.strip() for u in sorted(ln, key=lambda u: u.cx) if spans[k][0] < u.cx < spans[k][1])
                        for k in ("CODE", "DESCRIPTION", "MODELNO")}
                used.update(id(u) for u in ln)
                used.add(id(v))
                if not re.fullmatch(r"\s*\d{1,3}\s*", v.text) or not cell["DESCRIPTION"]:
                    bad.append(f"Q'TY '{v.text.strip()}' / 품목 '{cell['DESCRIPTION']}'")
                    continue
                items.append((int(v.text), cell["CODE"], cell["DESCRIPTION"], cell["MODELNO"]))
            for u in band:
                if id(u) not in used and spans["CODE"][0] < u.cx < x_r:
                    bad.append(f"개수 없는 품목 글 '{u.text.strip()}'")
            sno = m.group(1).upper()
            rec = {"items": items, "bad": bad}
            if sno in out and out[sno] != rec:
                out[sno] = {"items": [], "bad": [f"SET {sno} 가 내용이 다르게 두 번 나옴"]}
            else:
                out[sno] = rec
    return out


BG_CODE_RE = re.compile(r"^[A-Z]{1,5}-?\d{1,3}[A-Za-z]?$")


def _bg_door_rows(f):
    """Q현장식 도어일람표 도곽 → 문 줄 [{floor, no, type, codes, w, h, frm, to, hand, qty, qty_raw, set, set_raw, remarks, frame, y}].
    표 하나 = 'FLOOR' 머리글 하나(한 도곽에 둘이 나란히). 줄은 NO~SET 칸을 가로지르는 괘선, 층은 FLOOR 칸을 가로지르는 괘선으로 나눈다."""
    out = []
    H, V = _grid(f)
    fls = sorted([t for t in f.texts if re.fullmatch(r"\s*FLOOR\s*", t.text, re.I)], key=lambda t: t.cx)
    for i, fh in enumerate(fls):
        hh = max(fh.y1 - fh.y0, 1)
        xr = fls[i + 1].x0 if i + 1 < len(fls) else f.bounds[2]
        hdr = [t for t in f.texts if fh.x0 - hh <= t.cx < xr and abs(t.cy - fh.cy) <= hh * 3]
        low = sorted([t for t in hdr if t.cy > fh.cy + hh * 0.5], key=lambda t: t.cx)
        keys = {}
        n_type = 0
        for t in low:
            k = re.sub(r"\s", "", t.text).upper()
            if k == "TYPE":
                keys["type" if n_type == 0 else "hand"] = t
                n_type += 1
            elif QTY_HDR.match(t.text):
                keys["qty"] = t
            elif k in ("NO", "W", "H", "FROM", "TO", "SET"):
                keys[k.lower()] = t
        rem = next((t for t in hdr if re.sub(r"\s", "", t.text).upper() == "REMARKS"), None)
        if rem is not None:
            keys["remarks"] = rem
        if not all(k in keys for k in ("no", "type", "qty", "set")):
            continue
        sp = {k: _col_span(V, t.cx) for k, t in keys.items()}
        sp["floor"] = _col_span(V, fh.cx)
        if not all(sp.get(k) for k in ("no", "type", "qty", "set", "floor")):
            continue
        hdr_bot = max(t.y1 for t in keys.values())      # 머리글 칸 글자만(표 옆 표제란 글은 같은 높이에 있어도 빼고)
        rows_y = _uniq_y([y for x0, x1, y in H if x0 <= sp["no"][0] + 1 and x1 >= sp["set"][1] - 1 and y > hdr_bot - 1], hh * 0.3)
        fl_y = _uniq_y([y for x0, x1, y in H if x0 <= sp["floor"][0] + 1 and x1 >= sp["no"][0] and y > hdr_bot - 1], hh * 0.3)
        fl_txt = [t for t in f.texts if sp["floor"][0] < t.cx < sp["floor"][1] and t.cy > hdr_bot]
        floors = []
        for a, b in zip(fl_y, fl_y[1:]):
            tx = " ".join(t.text.strip() for t in sorted(fl_txt, key=lambda t: t.cy) if a < t.cy < b)
            floors.append((a, b, tx))
        x_l = sp["no"][0]
        x_r = (sp.get("remarks") or sp["set"])[1]
        for a, b in zip(rows_y, rows_y[1:]):
            band = [t for t in f.texts if x_l < t.cx < x_r and a < t.cy < b]
            if not band:
                continue
            cell = {}
            for k in ("no", "type", "w", "h", "from", "to", "hand", "qty", "set", "remarks"):
                s = sp.get(k)
                cell[k] = " ".join(t.text.strip() for t in sorted(band, key=lambda t: (t.cy, t.cx)) if s and s[0] < t.cx < s[1]).strip()
            if not (cell["type"] or cell["qty"] or cell["set"]):
                continue
            yc = (a + b) / 2
            fb_i = next((k for k, (fa, fb, tx) in enumerate(floors) if fa < yc < fb), None)
            fl = floors[fb_i][2] if fb_i is not None else ""
            # 표 맨 위 층 칸이 비어 있으면 앞 표(앞 도곽·왼쪽 표)의 마지막 층이 이어진 것 — 모으는 쪽에서 채운다
            lead = fb_i == 0 and not fl
            parts = [x.strip() for x in re.split(r"[/,\s]+", cell["type"]) if x.strip()]
            codes = parts if parts and all(BG_CODE_RE.match(x) for x in parts) else []
            qty = int(cell["qty"]) if re.fullmatch(r"\d{1,4}", cell["qty"]) else None
            sm = SET_NO.match(cell["set"]) if cell["set"] else None

            def num(s):
                s = (s or "").replace(",", "")
                return int(s) if re.fullmatch(r"\d{3,5}", s) else None
            out.append({"floor": fl, "no": cell["no"], "type": cell["type"], "codes": codes, "w": num(cell["w"]), "h": num(cell["h"]),
                        "frm": cell["from"], "to": cell["to"], "hand": cell["hand"], "qty": qty, "qty_raw": cell["qty"],
                        "set": sm.group(1).upper() if sm else None, "set_raw": cell["set"], "remarks": cell["remarks"],
                        "frame": f, "y": yc, "x": sp["no"][0], "lead": lead})
    return out


def _frame_wide(f, x0, x1):
    return (x1 - x0) > 0.8 * (f.bounds[2] - f.bounds[0])


def _sc_set_items(f):
    """R현장식 SET LIST 도곽 → {SET 번호: {"items": [(개수, '', DESCRIPTION, MODEL)], "bad": [...], "y": SET 번호 높이}}.
    품목 줄 = Q_TY 칸의 숫자 하나. SET 번호는 그 SET 첫 품목 줄 높이에 적혀 있고(첫 표는 SET 칸에 괘선이 없다) 다음 SET 번호 전까지가 그 SET.
    표 바닥은 Q_TY 칸을 가로지르는 마지막 괘선(도곽 테두리 제외) — 그 아래 NOTE·TEL·주기 숫자가 개수로 붙지 않게 한다."""
    out = {}
    H, V = _grid(f)
    heads = sorted([t for t in f.texts if HW_SET_HDR.match(t.text)], key=lambda t: t.cx)
    for h in heads:
        hh = max(h.y1 - h.y0, 1)
        row = [t for t in f.texts if abs(t.cy - h.cy) < hh * 0.8 and t.cx > h.cx]
        q = min([t for t in row if QTY_HDR2.match(t.text)], key=lambda t: t.cx, default=None)
        if q is None:
            continue
        nxt = min([o.cx for o in heads if o.cx > q.cx], default=f.bounds[2])
        dh = next((t for t in row if t.cx < nxt and re.sub(r"\s", "", t.text).upper() == "DESCRIPTION"), None)
        mh = next((t for t in row if t.cx < nxt and re.sub(r"[\s.]", "", t.text).upper() == "MODELNO"), None)
        sp_set, sp_q = _col_span(V, h.cx), _col_span(V, q.cx)
        sp_m = _col_span(V, mh.cx) if mh else None
        # 품목 칸: Q_TY 칸 오른쪽 선 ~ MODEL NO 칸 왼쪽 선 (품목 글은 왼쪽 정렬이라 머리글 자리의 칸과 다를 수 있다)
        sp_d = (sp_q[1], sp_m[0]) if (sp_q and sp_m and dh) else (_col_span(V, dh.cx) if dh else None)
        if not (sp_set and sp_q and sp_d):
            continue
        sp_set = (max(sp_set[0], f.bounds[0]), sp_set[1])
        bot = [y for x0, x1, y in H if x0 <= sp_q[0] + 1 and x1 >= sp_q[1] - 1 and not _frame_wide(f, x0, x1) and y > h.cy]
        y_end = max(bot) if bot else None
        x_r = sp_m[1] if sp_m else sp_d[1]
        col = [t for t in f.texts if sp_set[0] < t.cx < x_r and t.cy > h.cy + hh and (y_end is None or t.cy < y_end)]
        below = [t for t in f.texts if sp_set[0] < t.cx < x_r and y_end is not None and t.cy > y_end]
        nos = sorted([t for t in col if sp_set[0] < t.cx < sp_set[1] and re.fullmatch(r"\s*\d{1,2}\s*", t.text)], key=lambda t: t.cy)
        qs = sorted([t for t in col if sp_q[0] < t.cx < sp_q[1]], key=lambda t: t.cy)
        for k, n in enumerate(nos):
            nh = max(n.y1 - n.y0, 1)
            y0 = n.cy - nh * 0.6
            y1 = nos[k + 1].cy - nh * 0.6 if k + 1 < len(nos) else (y_end if y_end is not None else float("inf"))
            items, bad, used = [], [], set()
            for v in [u for u in qs if y0 <= u.cy < y1]:
                vh = max(v.y1 - v.y0, 1)
                ln = [u for u in col if abs(u.cy - v.cy) < vh * 0.6 and u.cx > sp_q[1]]
                d = " ".join(u.text.strip() for u in sorted(ln, key=lambda u: u.cx) if sp_d[0] < u.cx < sp_d[1])
                m = " ".join(u.text.strip() for u in sorted(ln, key=lambda u: u.cx) if sp_m and sp_m[0] < u.cx < sp_m[1])
                used.update(id(u) for u in ln)
                if not re.fullmatch(r"\s*\d{1,3}\s*", v.text) or not d:
                    bad.append(f"Q_TY '{v.text.strip()}' / 품목 '{d}'")
                    continue
                items.append((int(v.text), "", d, m))
            qrows = [u for u in qs if y0 <= u.cy < y1]
            gaps = sorted(b_.cy - a_.cy for a_, b_ in zip(qs, qs[1:]) if b_.cy - a_.cy > nh * 0.5)
            gap = gaps[len(gaps) // 2] if gaps else nh * 3
            last_q = max([u.cy for u in qrows], default=n.cy)
            tail = []
            for u in col:
                if y0 <= u.cy < y1 and id(u) not in used and sp_d[0] < u.cx < x_r:
                    if u.cy > last_q + gap * 1.5:
                        tail.append(u.text.strip())      # 마지막 품목 줄에서 빈 줄 하나 넘게 떨어진 글(표제란·NOTE 등): 개수로 붙이지 않고 기록만
                    else:
                        bad.append(f"개수 없는 품목 글 '{u.text.strip()}'")
            sno = n.text.strip()
            rec = {"items": items, "bad": bad, "below": (tail + [t.text.strip() for t in below])[:8] if k + 1 == len(nos) else tail[:8]}
            out[sno] = rec if sno not in out or out[sno]["items"] == items else {"items": [], "bad": [f"SET {sno} 가 내용이 다르게 두 번 나옴"], "below": []}
    return out


SC_FLOOR_TXT = re.compile(r"층|동$")
SC_RANGE_RE = re.compile(r"^\s*([A-Z]{0,2})(\d{2,4})\s*[~∼]\s*([A-Z]{0,2})(\d{2,4})\s*$")


def _span_on(f):
    return bool((getattr(f, "sched_rules", None) or {}).get("문번호범위펴기"))


def _span(text):
    """v67 (x_m): 창호 쪽과 같은 뜻(schedule2.door_span)의 번호 범위 → (머리 글자, 번호 목록). 못 펴는 글·오류는 None(앞 판정으로 둔다)."""
    try:
        sp = door_span(text)
    except Exception:
        return None
    return (sp[0], sp[1]) if sp and sp[1] else None


def _sc_door_rows(f):
    """R현장식 문일람표 도곽 → 문 줄 [{tbl, floor_raw(층 칸 글 목록), no, n(문 수: 번호 1개=1, 'A41~A54'=14), room, size, w, h, set_raw, note, ref, y, frame, lead}].
    줄은 문 번호~SET 칸을 가로지르는 괘선으로 나눈다. 층 칸은 괘선이 없거나(왼쪽 표) 줄마다 그어져 있어(오른쪽 표) 괘선으로 묶음을 못 정한다 →
    층 글(예: 'A동' + '지상 2~17층')이 적힌 줄부터 다음 층 글 전까지를 한 묶음으로 본다(소속 판단은 hardware 쪽에서 문 번호 머리 글자와 대조)."""
    out = []
    H, V = _grid(f)
    heads = sorted([t for t in f.texts if t.angle == 0 and DOOR_NO_HEAD2.match(re.sub(r"\s", "", t.text))], key=lambda t: t.cx)
    for i, hd in enumerate(heads):
        hh = max(hd.y1 - hd.y0, 1)
        xr = heads[i + 1].cx if i + 1 < len(heads) else f.bounds[2]
        fl_h = max([t for t in f.texts if re.sub(r"\s", "", t.text) == "층별" and abs(t.cy - hd.cy) < hh * 2 and t.cx < hd.cx], key=lambda t: t.cx, default=None)
        hdr = [t for t in f.texts if abs(t.cy - hd.cy) < hh * 2.5 and (fl_h.cx if fl_h else hd.cx) - hh <= t.cx < xr]
        def hx(rx):
            return next((t.cx for t in hdr if re.search(rx, re.sub(r"\s", "", t.text), re.I)), None)
        xs = {"floor": fl_h.cx if fl_h else None, "no": hd.cx, "room": hx(r"적용실"), "size": hx(r"문크기"), "open": hx(r"개폐"),
              "set": hx(r"^(HDWE|SETNO)$"), "note": hx(r"^비고$")}
        sp = {k: _col_span(V, x) for k, x in xs.items() if x is not None}
        if not all(sp.get(k) for k in ("no", "set")):
            continue
        x_l = (sp.get("floor") or sp["no"])[0]
        x_r = (sp.get("note") or sp["set"])[1]
        hdr_bot = max(t.y1 for t in hdr if x_l - hh <= t.cx <= x_r)      # 표 오른쪽 표제란 글(주소 등)은 빼고
        # 줄 괘선: 문 번호 칸을 가로지르는 선(개폐방향 칸처럼 여러 줄을 합친 칸에서는 선이 끊기므로 SET 칸까지 요구하지 않는다)
        rows_y = _uniq_y([y for x0, x1, y in H if x0 <= sp["no"][0] + 1 and x1 >= sp["no"][1] - 1 and not _frame_wide(f, x0, x1) and y > hdr_bot - 1], hh * 0.3)
        no_all = sorted([t for t in f.texts if sp["no"][0] < t.cx < sp["no"][1] and t.cy > hdr_bot and t.angle == 0
                         and (DOOR_NO_RE2.match(t.text) or SC_RANGE_RE.match(t.text) or (_span_on(f) and _span(t.text)))], key=lambda t: t.cy)
        if len(rows_y) < 3 and len(no_all) >= 2:
            # 줄 괘선이 없는 표(R현장문일람표 왼쪽 표): 문 번호 글자 간격의 가운데로 줄을 나눈다
            gaps = sorted(b.cy - a.cy for a, b in zip(no_all, no_all[1:]) if b.cy - a.cy > hh * 0.5)
            g = gaps[len(gaps) // 2] if gaps else hh * 3
            rows_y = _uniq_y([t.cy - g / 2 for t in no_all] + [t.cy + g / 2 for t in no_all], hh * 0.3)
            tbl_lines = False
        else:
            tbl_lines = True
        if not rows_y:
            continue
        fl_txt = sorted([t for t in f.texts if sp.get("floor") and sp["floor"][0] < t.cx < sp["floor"][1] and hdr_bot < t.cy < rows_y[-1]
                         and SC_FLOOR_TXT.search(t.text.strip())], key=lambda t: t.cy)
        for a, b in zip(rows_y, rows_y[1:]):
            band = [t for t in f.texts if sp["no"][0] < t.cx < x_r and a < t.cy < b]
            no_t = [t for t in band if sp["no"][0] < t.cx < sp["no"][1]]
            if not no_t:
                continue
            no = re.sub(r"\s", "", " ".join(t.text for t in no_t))
            cell = {k: " ".join(t.text.strip() for t in sorted(band, key=lambda t: t.cx) if sp.get(k) and sp[k][0] < t.cx < sp[k][1]).strip()
                    for k in ("room", "size", "set", "note")}
            rest = " ".join(t.text.strip() for t in sorted(band, key=lambda t: t.cx))
            m1, mr = DOOR_NO_RE2.match(no), SC_RANGE_RE.match(no)
            sp_ = _span(no) if _span_on(f) and not m1 else None
            if m1:
                n, kind = 1, "번호"
            elif sp_:                                   # v67 (x_m): 'A41-A42', 'A-41~A-42', 'A41～A42'
                n, kind = len(sp_[1]), "범위"
            elif mr and (mr.group(3) in ("", mr.group(1))) and int(mr.group(4)) > int(mr.group(2)):
                n, kind = int(mr.group(4)) - int(mr.group(2)) + 1, "범위"
            else:
                n, kind = None, "못 읽음"
            sz = re.search(r"(\d{3,5})\s*[xX×]\s*(\d{3,5})", cell["size"])
            rm = REF_RE.search(rest)
            yc = (a + b) / 2
            # 층 묶음: 두 줄 안에 붙어 적힌 층 글('A동' + '지상 2~17층')은 한 묶음. 묶음 첫 글이 적힌 줄부터 다음 묶음 전까지
            blocks = []
            for t in fl_txt:
                if blocks and t.cy - blocks[-1][-1].cy <= (b - a) * 2.2:
                    blocks[-1].append(t)
                else:
                    blocks.append([t])
            above = [bl for bl in blocks if bl[0].cy <= yc + hh * 0.6]
            grp = above[-1] if above else []
            out.append({"tbl": (f.index, i), "floor_raw": [t.text.strip() for t in grp], "lead": not above, "no": no, "n": n, "kind": kind,
                        "room": cell["room"], "size": cell["size"], "w": int(sz.group(1)) if sz else None, "h": int(sz.group(2)) if sz else None,
                        "set_raw": cell["set"], "note": cell["note"], "ref": f"{rm.group(1)}-{rm.group(2)}" if rm else "", "y": yc, "frame": f})
    return out


class _UF:
    def __init__(self):
        self.p = {}

    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[ra] = rb


def _fl_of(label):
    """층 글 → 층 목록(['B6'], ['4F', …, '17F'], ['RF']). 못 읽으면 []. 평면도 집계의 층 이름('B5', '3F', 'RF(2)')도 받는다."""
    s = re.sub(r"\(\d+\)$", "", re.sub(r"\s", "", label or ""))
    if re.fullmatch(r"B\d{1,2}|\d{1,2}F|RF|PIT|ATTIC", s):
        return [s]
    return floors_from_title(re.sub(r"[A-Z]동", "", label or ""))


def _hw_item_key(it):
    n, code, desc, model = it
    return (desc, code, model)


FH_SET_RE = re.compile(r"FLOOR\s*(?:HINGE|CLOSER)|플로어\s*힌지|후로아\s*힌지", re.I)


def _fhc(r, key, v):
    """v44 3단계(강화도어): 하드웨어 SET 에서 확정으로 센 플로어힌지(FLOOR HINGE·FLOOR CLOSER) 개수를 문 줄에도 적는다(r['fh_conf'])."""
    if FH_SET_RE.search(key[0] or ""):
        r["fh_conf"] = r.get("fh_conf", 0) + v


def _hw_set_text(sets, s):
    return " ; ".join(f"{n}×{d}" for n, c, d, m in sets[s]["items"])


# ---------------------------------------------------------------------------------------------------------
# 철물 3차 (2026-11-30): 도면끼리 스스로 맞춰 본 것만 철물 확정으로 올린다.
#   검토자 검토 docs/검토_2026-11-30_철물3차_방충망.md (A·B·C절).
#   (b) 접미사 부호 묶음(Q현장 FSD-03 / FSD-3A): 도어일람표에 없는 접미사 부호가 평면도에만 있을 때, 층별 수 합·줄마다의 실 이름 자리·규격·SET 이
#       모두 맞으면 철물 대조에서만 한 묶음으로 본다(창호 집계는 두 부호 그대로).
#   (a) 단위세대 전개(Q현장 FSD-09): 단위세대 창호평면도의 TYPE별 부호 수 × 층 평면도의 세대 TYPE 글자 수.
#   (c) R현장식 층 묶음(지상 2~17층): 묶음 층을 나눠 그린 창호평면도마다 같은 자리에 문 번호가 한 번씩 있을 때만 층수 배.

HW3_SIB = True       # (b) 접미사 부호 묶음을 쓴다 (False 면 v33 동작: 확인 필요)
HW3_UNIT = True      # (a) 단위세대 전개를 쓴다
HW3_SC_EVID = True   # (c) 1단계: R현장식 층 묶음 줄에 도면명·대표층·자리 근거를 적는다(수량 변화 없음)
HW3_SC_PROMOTE = True  # (c) 2단계: 근거가 맞는 줄만 층수 배로 확정


def _align_light(fa, fb):
    """두 도곽 위치 맞추기(_align 과 같은 조건: 표 1등 ≥ 2등×1.15, 3m 이상 떨어진 공통 표식 두 곳). 반환 (T 또는 None, 설명)."""
    from types import SimpleNamespace
    key = (id(fa), id(fb))
    if key not in _ALIGN_CACHE:
        _ALIGN_CACHE[key] = _align(SimpleNamespace(info={}, boiler=set(), _off_cache={}), fa, fb)
    return _ALIGN_CACHE[key]


_ALIGN_CACHE = {}


def _norm_room(s):
    return re.sub(r"[\s.·]", "", s or "").upper()


def _hlines(f, cache):
    if id(f) not in cache:
        cache[id(f)] = [(min(a, c), max(a, c), (b + d) / 2) for a, b, c, d in f.segments if abs(b - d) < 1 and abs(a - c) > 1]
    return cache[id(f)]


def _leader_point(f, t, cache):
    """실 이름 글자 t 가 가리키는 점. 글자를 감싼 상자(글자 위·아래 가로선)의 선과 한 줄로 이어져 상자 밖으로 나간 가로선(지시선)의 먼 끝.
    지시선이 없으면 글자 가운데(글자가 실 안에 적힌 것으로 봄). 지시선이 둘 이상이면 None(못 정함).
    반환 (x, y, 설명) 또는 None."""
    h = max(t.y1 - t.y0, 1e-6)
    tol = 0.08 * h
    H = [q for q in _hlines(f, cache) if t.y0 - 2 * h <= q[2] <= t.y1 + 2 * h]
    box = [(x0, x1, y) for x0, x1, y in H if x0 <= t.cx <= x1 and (x1 - x0) < 20 * h and t.y0 - 1.5 * h <= y <= t.y1 + 1.5 * h]
    cands = {}
    for bx0, bx1, by in box:
        for x0, x1, y in H:
            if abs(y - by) > tol or (x1 - x0) < h:
                continue
            if abs(x0 - bx1) <= tol and x1 > bx1 + h:
                cands[(round(x1 / h), round(y / h))] = (x1, y)
            elif abs(x1 - bx0) <= tol and x0 < bx0 - h:
                cands[(round(x0 / h), round(y / h))] = (x0, y)
    if len(cands) > 1:
        return None
    if not cands:
        return (t.cx, t.cy, "지시선 없음(글자 자리)")
    x, y = next(iter(cands.values()))
    return (x, y, "실 이름 지시선 끝")


def _room_frames(frames, pf):
    """창호평면도 pf 와 같은 층의 일반 평면도(실 이름이 적힌 도면) 목록."""
    key = tuple(floors_from_title(getattr(pf, "title", "") or ""))
    if not key:
        return []
    out = []
    for g in frames:
        t_ = re.sub(r"\s", "", getattr(g, "title", "") or "")
        if g is pf or "평면도" not in t_ or re.search(r"창호|확대|구조|일람|단면|입면|천장|부호|외벽|상세", t_):
            continue
        if tuple(floors_from_title(getattr(g, "title", "") or "")) == key:
            out.append(g)
    return out


def _bg_sibling_check(rs, base_keys, sib_key, plan_frames, frames):
    """(b) 도어일람표 줄 rs(같은 부호 묶음·층 묶음)를 평면도의 base 부호와 접미사 부호 sib_key 자리에 줄마다 대응시킨다.
    반환 (ok, 줄별 설명 {id(row): 글}, 실패 이유 글)."""
    keys = set(base_keys) | {sib_key}
    sets_ = {r["set"] for r in rs}
    sizes = {(r["w"], r["h"]) for r in rs}
    if len(sets_) != 1 or None in sets_:
        return False, {}, f"줄들의 SET 가 하나가 아님({', '.join(sorted(str(s) for s in sets_))})"
    if len(sizes) != 1 or (None, None) in sizes:
        return False, {}, "줄들의 규격(W×H)이 하나가 아님 또는 못 읽음"
    fl_all = {a for r in rs for a in r["fls"]}
    pfs = []
    for e in plan_frames or []:
        pf, pfl = e[0], [x for a in (e[1] or ()) for x in (_fl_of(str(a)) or [str(a)])]
        if pfl and set(pfl) <= fl_all:
            pfs.append((pf, set(pfl), e[2] if len(e) > 2 else []))
    note, used_rows, sib_rows = {}, set(), 0
    hcache = {}
    for pf, pfl, tg in pfs:
        rows_pf = [r for r in rs if set(r["fls"]) == pfl]
        if not rows_pf:
            return False, {}, f"창호평면도 '{pf.title}' 층에 맞는 도어일람표 줄이 없음"
        used_rows.update(id(r) for r in rows_pf)
        tags = [(_code_key(t[0]), (t[3].cx + t[4].cx) / 2, (t[3].cy + t[4].cy) / 2) for t in tg if _code_key(t[0]) in keys]
        if not tags:
            return False, {}, f"창호평면도 '{pf.title}' 에서 부호 자리를 못 찾음"
        s_mm = _scale(pf)[0]
        need = {}
        for r in rows_pf:
            k, rem = divmod(r["qty"], len(r["fls"]))
            if rem:
                return False, {}, f"{r['floor']} {r['no']} 문 수 {r['qty']} 가 층수 {len(r['fls'])} 로 나눠지지 않음"
            need[id(r)] = k
        rooms_ok = []
        for gf in _room_frames(frames, pf):
            T, _desc = _align_light(gf, pf)
            if T is None:
                continue
            lab = defaultdict(list)
            for t in gf.texts:
                lab[_norm_room(t.text)].append(t)
            assign = {}
            for r in rows_pf:
                pts = []
                for nm in (r["frm"], r["to"]):
                    ts = lab.get(_norm_room(nm), [])
                    if len(ts) != 1:
                        continue
                    lp = _leader_point(gf, ts[0], hcache)
                    if lp is None:
                        continue
                    X, Y = _tf(T, lp[0], lp[1])
                    pts.append((nm, X, Y, lp[2]))
                if not pts:
                    assign = None
                    break
                dc = {}
                for c, x, y in tags:
                    for nm, X, Y, how in pts:
                        d = math.hypot(x - X, y - Y) * s_mm
                        if c not in dc or d < dc[c][0]:
                            dc[c] = (d, nm, how)
                order = sorted(dc.items(), key=lambda kv: kv[1][0])
                if len(order) > 1 and order[1][1][0] < 2 * order[0][1][0]:
                    assign = None
                    break
                assign[id(r)] = (order[0][0], order[0][1], order[1][1][0] if len(order) > 1 else None)
            if assign is None:
                continue
            rooms_ok.append((gf, assign))
        if not rooms_ok:
            return False, {}, f"'{pf.title}' 층의 평면도에서 줄마다 실 이름 자리를 정하지 못함(실 이름·위치 맞추기·가까운 부호가 분명하지 않음)"
        asg = [{k: v[0] for k, v in a.items()} for _, a in rooms_ok]
        if any(a != asg[0] for a in asg[1:]):
            return False, {}, f"'{pf.title}' 층 평면도 여러 장이 줄의 자리를 다르게 가리킴"
        gf, a = rooms_ok[0]
        cnt_tag = Counter(c for c, x, y in tags)
        cnt_row = Counter()
        for r in rows_pf:
            cnt_row[a[id(r)][0]] += need[id(r)]
        if cnt_row != cnt_tag:
            return False, {}, (f"'{pf.title}' 부호 자리 수 " + ", ".join(f"{c} {n}" for c, n in sorted(cnt_tag.items()))
                               + " / 줄이 가리키는 자리 " + ", ".join(f"{c} {n}" for c, n in sorted(cnt_row.items())))
        for r in rows_pf:
            c, (d, nm, how), d2 = a[id(r)]
            if c == sib_key:
                sib_rows += 1
            note[id(r)] = (f"창호평면도 '{pf.title}'(도곽 {pf.index}) {c} 자리: 평면도 '{gf.title}'(도곽 {gf.index}) 실 '{nm}' {how}에서 {d / 1000:.1f}m"
                           + (f", 다른 부호 자리는 {d2 / 1000:.1f}m" if d2 is not None else ""))
    if used_rows != {id(r) for r in rs}:
        return False, {}, "창호평면도 층과 맞지 않는 도어일람표 줄이 있음"
    if not sib_rows:
        return False, {}, f"{sib_key} 자리를 가리키는 줄이 없음"
    return True, note, ""


UNIT_LABEL_RE = re.compile(r"^\s*([A-Z])\s*-\s*TYPE\s*$", re.I)          # 층 평면도의 세대 TYPE 글자 'A-Type' (범례 'A TYPE' 은 아님)
UNIT_TITLE_RE = re.compile(r"^\s*([A-Z])\s*-?\s*TYPE\b.*평면도", re.I)    # 단위세대 도면 소제목 'A-TYPE 창호 평면도'
UNIT_DUP_MM = 1500.0                                                       # 세대 TYPE 글자 두 개가 이보다 가까우면 한 자리 중복으로 본다


def _inside(b, B, tol=1.0):
    return B[0] - tol <= b[0] and B[1] - tol <= b[1] and b[2] <= B[2] + tol and b[3] <= B[3] + tol


def _unit_type_tags(frames):
    """단위세대 창호평면도 → ({TYPE 글자: Counter(부호키)}, 근거 글, 못 읽은 이유 {부호키 또는 '*'(전체): [글]}).
    한 도곽에 TYPE 그림이 여럿이면 소제목 밑줄(소제목을 가로지르는 긴 가로선)의 폭을 그 TYPE 그림의 폭으로 보고 부호를 나눈다.
    다른 도곽 안에 들어 있는 같은 파일의 작은 도곽(잘라 낸 조각)은 뺀다."""
    from ..schedule2 import find_tags
    cands = [f for f in frames if not floors_from_title(getattr(f, "title", "") or "")
             and any(UNIT_TITLE_RE.match(t.text or "") for t in f.texts)]
    cands = [f for f in cands if not any(g is not f and getattr(g, "file", "") == getattr(f, "file", "") and _inside(f.bounds, g.bounds)
                                         and tuple(g.bounds) != tuple(f.bounds) for g in cands)]
    per, ev, bad = defaultdict(Counter), [], defaultdict(list)
    for f in cands:
        try:
            tg = find_tags(f, probe=True)
        except Exception:
            tg = []
        if not tg:
            continue
        H = _hlines(f, {})
        cols = []
        for t in f.texts:
            m = UNIT_TITLE_RE.match(t.text or "")
            if not m:
                continue
            h = max(t.y1 - t.y0, 1e-6)
            w = max(t.x1 - t.x0, h)
            ul = [(x0, x1) for x0, x1, y in H if x0 <= t.cx <= x1 and (x1 - x0) >= 1.5 * w and abs(y - t.cy) <= 2.5 * h]
            if not ul:
                bad["*"].append(f"도곽 {f.index} 소제목 '{t.text.strip()}' 밑줄 없음")
                continue
            cols.append((m.group(1).upper(), max(ul, key=lambda u: u[1] - u[0])))
        if not cols:
            continue
        seen = Counter()
        for t in tg:
            x = (t[3].cx + t[4].cx) / 2
            hit = [c for c, (x0, x1) in cols if x0 <= x <= x1]
            if len(hit) != 1:
                bad[_code_key(t[0])].append(f"도곽 {f.index} 부호 {t[0]} 이 어느 TYPE 그림인지 못 정함")
                continue
            per[hit[0]][_code_key(t[0])] += 1
            seen[hit[0]] += 1
        for c, _ in cols:
            per.setdefault(c, Counter())
        ev.append(f"'{f.title}'(도곽 {f.index}, {getattr(f, 'file', '')}) TYPE " + ", ".join(sorted(c for c, _ in cols)))
    return per, "; ".join(ev), bad


def _floor_unit_labels(frames):
    """층 평면도의 세대 TYPE 글자 → {층 튜플: (Counter(TYPE), 근거 글)} 과 못 읽은 이유 {층 튜플: 글}.
    범례·면적표 글은 모양('A TYPE')이나 글자 크기가 달라 빠진다(가장 많은 글자 크기 묶음만 세대 자리로 본다). 확대·구조·창호 평면도는 보지 않는다.
    같은 층 평면도가 여러 장(개정본)이면 세대 글자 수가 같을 때만 쓴다."""
    by_fl = defaultdict(list)
    for f in frames:
        t_ = re.sub(r"\s", "", getattr(f, "title", "") or "")
        if "평면도" not in t_ or re.search(r"창호|확대|구조|일람|단면|입면|천장|부호|외벽|상세", t_):
            continue
        fl = tuple(floors_from_title(getattr(f, "title", "") or ""))
        if fl:
            by_fl[fl].append(f)
    out, bad = {}, {}
    for fl, fs in by_fl.items():
        res = []
        for f in fs:
            labs = [t for t in f.texts if UNIT_LABEL_RE.match(t.text or "")]
            if not labs:
                continue
            hc = Counter(round(t.y1 - t.y0, 1) for t in labs)
            h0 = hc.most_common(1)[0][0]
            units = [t for t in labs if round(t.y1 - t.y0, 1) == h0]
            s_mm = _scale(f)[0]
            dup = [(a.text.strip(), b.text.strip()) for i, a in enumerate(units) for b in units[i + 1:]
                   if math.hypot(a.cx - b.cx, a.cy - b.cy) * s_mm < UNIT_DUP_MM]
            if dup:
                bad[fl] = f"'{f.title}'(도곽 {f.index}) 한 자리에 세대 TYPE 글자가 둘({dup[0][0]}/{dup[0][1]} 등 {len(dup)}곳)"
                res = None
                break
            cnt = Counter(UNIT_LABEL_RE.match(t.text).group(1).upper() for t in units)
            res.append((f, cnt, len(labs) - len(units)))
        if res is None or not res:
            continue
        cs = {tuple(sorted(c.items())) for _, c, _ in res}
        if len(cs) != 1:
            bad[fl] = "같은 층 평면도 여러 장의 세대 TYPE 글자 수가 다름: " + "; ".join(f"도곽 {f.index} {dict(c)}" for f, c, _ in res)
            continue
        f, c, other = res[0]
        out[fl] = (c, f"'{f.title}'(도곽 {', '.join(str(g.index) for g, _, _ in res)}) " + ", ".join(f"{k} {v}" for k, v in sorted(c.items()))
                   + f" = {sum(c.values())}세대" + (f"(크기가 다른 TYPE 글자 {other}개는 범례·표로 보고 뺌)" if other else ""))
    return out, bad


def _sched_place_count(frames, key):
    """창호일람표에서 부호 key 칸 옆의 'N개소 (층: …)' 글 → (N, 층 목록, 원문) 또는 (None, [], 이유)."""
    found = {}
    for f in frames:
        if "창호일람표" not in re.sub(r"\s", "", getattr(f, "title", "") or ""):
            continue
        codes = [t for t in f.texts if BG_CODE_RE.match((t.text or "").strip())]
        for c in codes:
            if _code_key(c.text.strip()) != key:
                continue
            h = max(c.y1 - c.y0, 1e-6)
            nxt = min([u.cx for u in codes if u is not c and abs(u.cy - c.cy) < 1.5 * h and u.cx > c.cx], default=f.bounds[2])
            pl = [t for t in f.texts if abs(t.cy - c.cy) < 1.5 * h and c.cx < t.x0 < nxt and re.match(r"\s*\d+\s*개소", t.text or "")]
            for t in pl:
                found[t.text.strip()] = t
    if len(found) != 1:
        return None, [], ("창호일람표에서 개소 글을 못 찾음" if not found else "창호일람표 개소 글이 여럿: " + " / ".join(found))
    txt = next(iter(found))
    n = int(re.match(r"\s*(\d+)", txt).group(1))
    m = re.search(r"\(([^:)]*)", txt)
    rng = m.group(1) if m else ""
    m2 = re.match(r"\s*(지상|지하)\s*(\d+)\s*(?:층)?\s*~\s*(지상|지하)\s*(\d+)\s*층\s*$", rng)
    if m2 and m2.group(1) == m2.group(3):            # '지상3~지상17층' 처럼 뒤에도 지상을 쓴 범위
        rng = f"{m2.group(1)}{m2.group(2)}~{m2.group(4)}층"
    return n, (floors_from_title(rng) if rng else []), txt


def _bg_unit_expand(frames, plan_counts, rows):
    """(a) 층 창호평면도에 부호가 없는 도어일람표 부호를 단위세대 창호평면도로 전개한다.
    반환 {부호키: {"per": {층: 문 수}, "floors": 층 집합, "desc": 근거 글, "why": 못 쓰는 이유('' 이면 씀)}}.
    층별 문 수 = Σ(층 평면도의 TYPE별 세대 글자 수 × 그 TYPE 단위세대 도면의 부호 수). 모든 층 합이 창호일람표 개소·도어일람표 줄 합과 같아야 쓴다."""
    try:
        per_t, ev_t, bad_t = _unit_type_tags(frames)
    except Exception as ex:
        return {}
    if not per_t:
        return {}
    door_tot = defaultdict(float)
    for r in rows:
        if len(r["codes"]) == 1 and r["qty"] is not None:
            door_tot[_code_key(r["codes"][0])] += r["qty"]
    keys = {k for c in per_t.values() for k in c} & set(door_tot)
    if not keys:
        return {}
    labs, bad_f = _floor_unit_labels(frames)
    out = {}
    for key in keys:
        why = []
        direct = sorted({lab for c, per in (plan_counts or {}).items() if _code_key(c) == key for lab, n in (per or {}).items() if n})
        if direct:
            why.append(f"층 창호평면도에도 같은 부호가 있음({', '.join(direct)}) — 겹칠 수 있음")
        if bad_t.get("*") or bad_t.get(key):
            why.append("단위세대 도면: " + "; ".join(bad_t.get("*", []) + bad_t.get(key, [])))
        per, parts = {}, []
        for fl, (cnt, ev) in sorted(labs.items(), key=lambda kv: floor_sort_key(kv[0][0])):
            unk = sorted(set(cnt) - set(per_t))
            if unk:
                why.append(f"{'/'.join(fl)} 세대 TYPE {', '.join(unk)} 의 단위세대 도면이 없음(TYPE 모르는 세대)")
                continue
            n = sum(cnt[c] * per_t[c][key] for c in cnt)
            if not n:
                continue
            for a in fl:
                per[a] = n
            parts.append(f"{fl[0]}{'~' + fl[-1] if len(fl) > 1 else ''}: {ev} → 층마다 {n}개 × {len(fl)}개 층")
        for fl, b in bad_f.items():
            why.append(f"{'/'.join(fl)}: {b}")
        tot = sum(per.values())
        sn, sfl, stxt = _sched_place_count(frames, key)
        if sn is None:
            why.append(stxt)
        elif abs(sn - tot) > 1e-6:
            why.append(f"창호일람표 '{stxt}' {sn} / 단위세대 전개 합 {tot}")
        elif sfl and set(sfl) != set(per):
            why.append(f"창호일람표 '{stxt}' 의 층과 세대 글자를 센 층이 다름")
        if abs(door_tot[key] - tot) > 1e-6:
            why.append(f"도어일람표 줄 합 {door_tot[key]:g} / 단위세대 전개 합 {tot}")
        tcnt = ", ".join(f"{c}-TYPE {per_t[c][key]}" for c in sorted(per_t))
        desc = (f"단위세대 창호평면도 {ev_t}: 부호 수 {tcnt}. 층 평면도 세대 TYPE 글자: " + " / ".join(parts)
                + f". 합 {tot} = 창호일람표 '{stxt}' = 도어일람표 줄 합 {door_tot[key]:g}")
        out[key] = {"per": per, "floors": set(per), "desc": desc[:900], "why": "; ".join(why)[:600]}
    return out


def _bg_hardware(frames, plan_counts):
    """Q현장식: 도어일람표 문 줄 × HARDWARE SET. 반환 dict 또는 None(양식 없음)."""
    hw = [f for f in frames if HW_TITLE.search(re.sub(r"\s", "", getattr(f, "title", "") or ""))
          or re.search(r"하드웨어|HARDWARE", getattr(f, "file", "") or "", re.I)]
    sets, conflict = {}, []
    rows = []
    for f in sorted(hw, key=lambda f: (getattr(f, "file", "") or "", f.index)):
        for k, v in _bg_set_items(f).items():
            if k in sets and sets[k]["items"] != v["items"]:
                conflict.append(k)
                sets[k] = {"items": [], "bad": [f"SET {k} 가 두 곳에 다르게 적힘"]}
            else:
                sets[k] = v
        rows += _bg_door_rows(f)
    if not sets or not rows:
        return None
    last = ""
    for r in rows:
        r["floor_note"] = ""
        if r["floor"]:
            last = r["floor"]
        elif r["lead"] and last:
            r["floor"], r["floor_note"] = last, "층 칸 비어 있음 → 앞 표의 마지막 층이 이어진 것으로 봄"
        r["fls"] = _fl_of(r["floor"])
        iss = []
        if not r["codes"]:
            iss.append(f"부호 칸 못 읽음('{r['type']}')")
        if r["qty"] is None:
            iss.append(f"DOOR Q'TY 칸 못 읽음('{r['qty_raw']}')")
        if not r["set_raw"]:
            iss.append("H/W SET 칸 빈칸")
        elif r["set"] is None or r["set"] not in sets:
            iss.append(f"H/W SET '{r['set_raw']}' 가 HARDWARE SET 표에 없음")
        elif not sets[r["set"]]["items"] or sets[r["set"]]["bad"]:
            iss.append(f"SET {r['set']} 품목 못 읽음: " + "; ".join(sets[r["set"]]["bad"][:3]))
        if not r["fls"]:
            iss.append(f"층 칸 못 읽음('{r['floor']}')")
        r["issues"] = iss
        r["set_ok"] = not any(x.startswith(("H/W SET", "SET ")) for x in iss)
    # 평면도 수량: {부호키: [(층 목록, 수)]}
    plan = defaultdict(list)
    pname = {}                                 # 부호키 → 평면도 부호 표기
    for c, per in (plan_counts or {}).items():
        try:
            for lab, n in (per or {}).items():
                if n:
                    plan[_code_key(c)].append((_fl_of(lab) or [f"?{lab}"], n, lab))
                    pname.setdefault(_code_key(c), c)
        except AttributeError:
            continue
    # 부호 묶음(한 칸에 부호 여럿인 줄로 이어진 부호들) × 층 묶음 단위로 문 수를 맞춘다
    cu = _UF()
    for r in rows:
        ks = [_code_key(c) for c in r["codes"]]
        for k in ks:
            cu.find(k)
        for a, b in zip(ks, ks[1:]):
            cu.union(a, b)
    blocks = defaultdict(lambda: {"rows": [], "plan": [], "fu": _UF()})
    for r in rows:
        if not r["codes"]:
            continue
        comp = cu.find(_code_key(r["codes"][0]))
        blocks[comp]["rows"].append(r)
    for comp, B in blocks.items():
        keys = {k for k in cu.p if cu.find(k) == comp}
        for k in keys:
            B["plan"] += [(k,) + e for e in plan.get(k, [])]
        fu = B["fu"]
        for r in B["rows"]:
            fl = r["fls"] or [f"?{r['floor']}"]
            for a in fl:
                fu.find(a)
            for a, b in zip(fl, fl[1:]):
                fu.union(a, b)
        for k, fl, n, lab in B["plan"]:
            for a in fl:
                fu.find(a)
            for a, b in zip(fl, fl[1:]):
                fu.union(a, b)
    conf = defaultdict(float)                 # (desc, code, model) → 확정 수
    cand = defaultdict(float)                 # (desc, code, model) → 확인 필요(일람표 기준 후보) 수
    cand_why = defaultdict(set)
    conf_src = defaultdict(lambda: defaultdict(float))   # 근거: SET별 문 수
    mism = []                                  # 평면도 ≠ 도어일람표
    row_keys = {_code_key(c) for r in rows for c in r["codes"]}
    pframes = getattr(plan_counts, "plan_frames", None) or []
    bound_sibs = set()                         # (b) 철물 대조에서 묶은 접미사 부호(평면도 표기) → covered 에 넣는다
    unit = _bg_unit_expand(frames, plan_counts, rows) if HW3_UNIT else {}     # (a) 단위세대 전개 {부호키: {...}}
    for comp, B in blocks.items():
        fu = B["fu"]
        bkeys = {k for k in cu.p if cu.find(k) == comp}
        # (b) 도어일람표 줄이 없는 접미사 부호(FSD3 → FSD3A)의 평면도 수. 층 묶음에 안 들어가는 층이 있으면 묶지 않는다
        sibs = {}
        for sk, ents in plan.items():
            base = next((k for k in bkeys if re.fullmatch(re.escape(k) + r"[A-Z]", sk)), None)
            if base is None or sk in row_keys:
                continue
            per, stray = defaultdict(float), []
            for fl, n, lab in ents:
                if fl and all(a in fu.p for a in fl) and len({fu.find(a) for a in fl}) == 1:
                    per[fu.find(fl[0])] += n
                else:
                    stray.append(lab)
            sibs[sk] = (per, stray)
        groups = defaultdict(lambda: {"rows": [], "plan": 0.0, "plan_lab": []})
        for r in B["rows"]:
            fl = r["fls"] or [f"?{r['floor']}"]
            groups[fu.find(fl[0])]["rows"].append(r)
        for k, fl, n, lab in B["plan"]:
            g = groups[fu.find(fl[0])]
            g["plan"] += n
            g["plan_lab"].append(f"{k} {lab} {n:g}")
        codes = sorted({c for r in B["rows"] for c in r["codes"]})
        for gk, g in groups.items():
            rs = g["rows"]
            if not rs:
                continue
            fl_txt = "/".join(dict.fromkeys(r["floor"] or "?" for r in rs))
            sched = sum(r["qty"] or 0 for r in rs)
            bad = [r for r in rs if r["issues"]]
            why = None
            via = None                        # 철물 3차 확정 경로: ("sib", 부호, 줄 설명) / ("unit", 설명)
            plan_txt = f"[{fl_txt}] 평면도 {g['plan']:g}" if g["plan"] else f"[{fl_txt}] 평면도 없음"
            if any(r["qty"] is None or not r["fls"] for r in rs):
                why = "문 수량·층 못 읽은 줄이 있음"
            elif not g["plan"]:
                why = f"평면도에서 {'/'.join(codes)} 수량을 못 찾음(도어일람표 {sched:g})"
                u = unit.get(_code_key(codes[0])) if len(codes) == 1 else None
                if u is not None:
                    gfl = {a for r in rs for a in r["fls"]}
                    if u["why"]:
                        why += f"; 단위세대 전개 안 됨: {u['why']}"
                    elif not gfl <= u["floors"]:
                        why += f"; 단위세대 전개 안 됨: 층 {', '.join(sorted(gfl - u['floors'], key=floor_sort_key))} 은 세대 TYPE 글자를 센 층 평면도가 없음"
                    elif abs(sum(u["per"][a] for a in gfl) - sched) > 1e-6:
                        why += f"; 단위세대 전개 {sum(u['per'][a] for a in gfl):g} 가 도어일람표 {sched:g} 와 다름"
                    elif bad:
                        why += "; 같은 층 묶음에 SET 를 못 읽은 줄이 있음"
                    elif len({r["set"] for r in rs}) != 1:
                        why += "; 단위세대 전개는 층 합계만 대조하므로 줄마다 SET 가 다르면 SET별 문 수를 못 정함"
                    else:
                        via = ("unit", u)
                        why = None
                        _fs = sorted(gfl, key=floor_sort_key)
                        _vs = {u["per"][a] for a in _fs}
                        _ex = (f"{_fs[0]}{'~' + _fs[-1] if len(_fs) > 1 else ''} {next(iter(_vs)):g}개" + (f" × {len(_fs)}개 층" if len(_fs) > 1 else "")
                               if len(_vs) == 1 else " + ".join(f"{a} {u['per'][a]:g}" for a in _fs))
                        plan_txt = f"[{fl_txt}] 단위세대 전개 {_ex} = {sched:g} / 도어일람표 {sched:g}"
            elif abs(g["plan"] - sched) > 1e-6:
                why = f"평면도 {g['plan']:g} / 도어일람표 {sched:g}"
                hit = [(pname.get(sk, sk), per[gk]) for sk, (per, stray) in sibs.items() if per.get(gk)]
                if HW3_SIB and len(hit) == 1 and abs(g["plan"] + hit[0][1] - sched) < 1e-6:
                    sk, n_s = hit[0]
                    if sibs[_code_key(sk)][1]:
                        reason = f"{sk} 이 도어일람표 층 묶음에 없는 층({', '.join(sibs[_code_key(sk)][1])})에도 있음"
                    elif bad:
                        reason = "같은 층 묶음에 SET 를 못 읽은 줄이 있음"
                    else:
                        ok_s, note_s, reason = _bg_sibling_check(rs, bkeys, _code_key(sk), pframes, frames)
                        if ok_s:
                            via = ("sib", sk, note_s)
                            why = None
                            plan_txt = f"[{fl_txt}] 평면도 {'/'.join(codes)} {g['plan']:g} + {sk} {n_s:g} / 도어일람표 {sched:g}"
                    if via is None:
                        why += f" ({sk} {n_s:g} 을 더하면 같지만 묶지 않음: {reason})"
                if via is None:
                    mism.append(f"{'/'.join(codes)} [{fl_txt}] 평면도 {g['plan']:g} / 도어일람표 {sched:g}")
            elif bad:
                why = "같은 층 묶음에 SET 를 못 읽은 줄이 있음"
            for r in rs:
                r["plan_cmp"] = plan_txt if via else plan_txt + f" / 도어일람표 {sched:g}"
            ok_rows = [r for r in rs if r["set_ok"] and r["qty"] is not None]
            if why is None and via is not None:
                for r in ok_rows:
                    for it in sets[r["set"]]["items"]:
                        conf[_hw_item_key(it)] += it[0] * r["qty"]
                        _fhc(r, _hw_item_key(it), it[0] * r["qty"])
                        conf_src[_hw_item_key(it)][r["set"]] += r["qty"]
                if via[0] == "sib":
                    bound_sibs.add(via[1])
                    for r in rs:
                        r["status"] = f"확정(부호 묶음 {'/'.join(codes)} + {via[1]}, 철물 대조에서만)"
                        r["why"] = "평면도 표기가 다른 접미사 부호 자리를 이 줄의 실 이름으로 대조함: " + via[2].get(id(r), "")
                else:
                    for r in rs:
                        r["status"] = "확정(단위세대 전개)"
                        r["why"] = ("층 묶음 합계를 대조함(줄마다의 나눔은 도어일람표 값, 이 묶음은 SET 가 하나라 철물 합은 같음). " if len(rs) > 1 else "") + via[1]["desc"]
            elif why is None:
                sset = sorted({r["set"] for r in ok_rows})
                keys = {_hw_item_key(it) for s in sset for it in sets[s]["items"]}
                for key in keys:
                    q = {s: sum(it[0] for it in sets[s]["items"] if _hw_item_key(it) == key) for s in sset}
                    if len(set(q.values())) == 1:
                        for r in ok_rows:
                            conf[key] += q[r["set"]] * r["qty"]
                            _fhc(r, key, q[r["set"]] * r["qty"])
                            conf_src[key][r["set"]] += r["qty"]
                    else:
                        for r in ok_rows:
                            cand[key] += q[r["set"]] * r["qty"]
                        cand_why[key].add(f"{'/'.join(codes)} [{fl_txt}] SET 여럿({', '.join(sset)}) — SET별 배분은 평면도로 대조 못 함")
                for r in rs:
                    r["sset"] = sset          # v67: hw_v67.distribute_sets 가 SET 별 문 수를 나눌 때 본다
                    r["status"] = "확정" if len(sset) == 1 else "확정(SET 여럿: 모든 SET 에 같은 개수로 든 품목만)"
                    r["why"] = "" if len(sset) == 1 else f"같은 층 묶음 SET {', '.join(sset)}"
            else:
                for r in ok_rows:
                    for it in sets[r["set"]]["items"]:
                        cand[_hw_item_key(it)] += it[0] * r["qty"]
                        cand_why[_hw_item_key(it)].add(f"{'/'.join(codes)} [{fl_txt}] {why}")
                for r in rs:
                    r["status"] = "확인 필요"
                    r["why"] = "; ".join(r["issues"] + [why])
    for r in rows:
        if not r["codes"]:
            r["status"], r["why"], r["plan_cmp"] = "못 읽음", "; ".join(r["issues"]), ""
        if r["issues"] and r.get("status") != "확인 필요":
            r["status"] = "확인 필요"
            r["why"] = "; ".join(r["issues"] + ([r["why"]] if r.get("why") else []))
    # (b) 묶은 접미사 부호는 이 SET 로 셌으므로 창호일람표 글의 철물(1차)에서 빼도록 covered 에 넣는다(평면도 부호 표기 그대로)
    covered = {c for r in rows for c in r["codes"]} | bound_sibs
    return {"kind": "Q현장식(도어일람표 H/W SET × DOOR Q'TY)", "sets": sets, "rows": rows, "conf": conf, "conf_src": conf_src,
            "cand": cand, "cand_why": cand_why, "mism": mism, "covered": covered, "conflict": conflict,
            "frames": [_ftitle(f) for f in hw], "bound_sibs": sorted(bound_sibs)}


SC_SAME_SPOT_MM = 2500.0     # (c) 두 창호평면도의 같은 문 번호 글자 자리 차이 상한
SC_SAME_SPOT_RATIO = 0.5     # (c) 그리고 자기 번호까지 거리 ≤ 가장 가까운 다른 문 번호까지 거리 × 0.5 (글자를 옮겨 적은 문을 다른 문과 헷갈리지 않게)


def _range_nos(r):
    """v67 (x_h): 번호 범위 문 줄('B41~B44') → 번호 목록. 스위치(일람표칸.문번호범위펴기)가 꺼져 있거나 범위 줄이 아니면 []."""
    if r.get("kind") != "범위" or not (getattr(r.get("frame"), "sched_rules", None) or {}).get("문번호범위펴기"):
        return []
    no = r.get("no") or ""
    sp = _span(no)
    if not sp:
        return []
    dash = "-" if sp[0] and re.match(r"\s*[A-Z]+-", no) else ""      # 표에 'A-41' 꼴로 적었으면 번호 하나짜리 줄과 같은 꼴로
    return [f"{sp[0]}{dash}{n}" for n in sp[1]]


def _nos_safe(r):
    """v67 (x_m): _range_nos 가 오류를 내면 그 줄만 앞 동작(범위 줄 그대로)으로 두고 표시한다."""
    try:
        return _range_nos(r)
    except Exception as ex:
        r["nos_err"] = f"번호 범위 '{r.get('no')}' 를 펴지 못함({type(ex).__name__}: {ex}) → 범위 줄 그대로 둠, 확인"
        return []


def _no_key(s):
    m = DOOR_NO_RE2.match(s)
    return m.group(1) + m.group(2) if m else s


def _door_bld(r):
    """v67 (x_m): 문 줄이 든 일람표의 동. pipeline 이 도곽에 적은 door_bld(동이 2개 이상일 때만 값), 없으면 도곽 제목."""
    f = r.get("frame")
    return f.door_bld if hasattr(f, "door_bld") else building_of(getattr(f, "title", "") or "")


def _hw_counts(r):
    """v67 (x_m): 이 줄의 문이 철물 확정·후보 수에 들어가는가."""
    return r.get("set") is not None and r.get("mem") == "확실"


def _sc_overlaps(rows):
    """v67 (x_m): 번호 범위 줄이 다른 줄과 같은 번호를 가지면 창호(schedule2._door_list)와 같이 센다:
    번호 하나짜리 줄이 먼저, 그다음 앞에 적힌 범위 줄. 겹친 (번호, 층)은 뒤의 줄에서 뺀다(r['doors']=남은 번호 수, r['units']=남은 번호×층 수).
    두 줄의 SET 이나 층 묶음이 다르면 둘 다 확정하지 않는다(r['dup_hold']). SET 이 다르면 양쪽 철물을 모두 후보에 남긴다.
    층이 안 겹치면 겹침이 아니다. 번호 하나짜리 줄끼리는 앞 동작.
    동이 다른 일람표의 같은 번호는 겹침이 아니다(창호 쪽이 '101동·D-41' 로 따로 셈). 철물로 세지 않는 앞 줄(SET 빈칸·목록에 없음·소속 불명)은
    번호를 가져가지 않는다: 뒤 줄에 남기고 두 줄 모두 확정하지 않는다."""
    held = defaultdict(list)                        # (동, 번호) → [(줄, 층 집합)]
    live = [r for r in rows if r["n"] is not None and r["fls"] and _span_on(r.get("frame"))]
    for r in [r for r in live if r["kind"] == "번호"]:
        held[(_door_bld(r), _no_key(r["no"]))].append((r, set(r["fls"])))
    for r in [r for r in live if r["kind"] == "범위"]:
        nos = _nos_safe(r)
        if not nos:
            continue
        fls, units, left, gone = set(r["fls"]), 0, 0, []
        for no in nos:
            k = (_door_bld(r), _no_key(no))
            hit = [(q, qf) for q, qf in held[k] if qf & fls]
            took = [qf for q, qf in hit if _hw_counts(q) and (q["set_raw"] or "").strip() == (r["set_raw"] or "").strip()]
            rest = fls - set().union(*took) if took else fls
            units += len(rest)
            left += bool(rest)
            if hit:
                if took:
                    gone.append(no)
                for q, qf in hit:
                    diff = [w for w, bad in (("SET", (q["set_raw"] or "").strip() != (r["set_raw"] or "").strip()), ("층", qf != fls)) if bad]
                    if diff or not _hw_counts(q):
                        say = (f"겹친 번호 {no}: 두 줄의 {'·'.join(diff)} 이 달라 확정하지 않음" if _hw_counts(q) else
                               f"겹친 번호 {no}: 한 줄이 철물로 세지 않는 줄(SET·소속 확인)이라 번호를 빼지 않고 확정하지 않음")
                        for x in (q, r):
                            x["dup_hold"] = True
                            if say not in x["issues"]:
                                x["issues"].append(say)
            held[k].append((r, fls))
        if gone:
            r["doors"], r["units"] = left, units
            r["dup_note"] = f"번호 {', '.join(gone)} 은 목록의 다른 줄에서 세어 뺌(남은 번호 {left}개)"


def _sc_door_spots(rows, plan_frames, frames):
    """(c) R현장식 층 묶음 줄(층 2개 이상)과 적용실에 층이 적힌 줄: 묶음 층을 나눠 그린 창호평면도마다 문 번호를 찾아 자리를 맞춘다.
    대표층은 창호평면도 제목에서 읽는다(창호 집계에 쓴 도곽, 확대평면도는 세지 않고 몇 곳인지만 적는다).
    r["sc_ev"] = {"apply": 실제 적용층 목록, "ok": 조건 통과, "text": 근거 글, "why": [못 정한 이유]}."""
    pfs = []
    for e in plan_frames or []:
        pf = e[0] if isinstance(e, tuple) else e
        fl0 = list(e[1]) if isinstance(e, tuple) and len(e) > 1 and e[1] else []
        fl = [x for a in fl0 for x in (_fl_of(str(a)) or [str(a)])] or _fl_of(getattr(pf, "title", "") or "")
        if fl:
            pfs.append((pf, fl))
    pids = {id(whole(pf)) for pf, _ in pfs}
    others = [f for f in frames if id(f) not in pids and re.search(r"평면", getattr(f, "title", "") or "")
              and not re.search(r"일람|단면|입면", getattr(f, "title", "") or "")]
    cache = {}

    def nos(f):
        if id(f) not in cache:
            d = defaultdict(list)
            for t in f.texts:
                k = re.sub(r"\s", "", t.text)
                if DOOR_NO_RE2.match(k):
                    d[k].append(t)
            cache[id(f)] = d
        return cache[id(f)]
    for r in rows:
        fls = r.get("fls") or []
        fm_ = re.search(r"(\d{1,2})\s*층", r.get("room") or "")
        room_fl = f"{int(fm_.group(1))}F" if fm_ else None
        if len(fls) < 2 and not room_fl:
            continue
        nos_ = [r["no"]] if r.get("kind") == "번호" else _nos_safe(r)
        if not nos_:
            r["sc_ev"] = {"apply": [], "ok": False, "text": "", "why": ["번호 범위 줄(문 번호를 하나씩 찾지 않음)"]}
            continue

        def one(no):
            why, parts, hits = [], [], []
            cover = [(pf, fl) for pf, fl in pfs if set(fl) & set(fls)]
            cc = Counter(a for pf, fl in cover for a in fl if a in fls)
            miss = [a for a in fls if cc[a] != 1]
            if miss:
                why.append("묶음 층 중 창호평면도가 없거나 두 장 이상인 층: " + ", ".join(miss))
            for pf, fl in cover:
                if not set(fl) <= set(fls):
                    why.append(f"'{pf.title}' 의 층({fl[0]}~{fl[-1]})이 묶음 밖 층을 포함")
                ts = nos(pf).get(no, [])
                parts.append(f"'{pf.title}'(도곽 {pf.index}, 제목의 층 {fl[0]}{'~' + fl[-1] if len(fl) > 1 else ''}) {len(ts)}곳")
                if len(ts) > 1:
                    why.append(f"'{pf.title}' 에 {no} 가 {len(ts)}곳")
                elif ts:
                    hits.append((pf, fl, ts[0]))
            apply = sorted({a for pf, fl, t in hits for a in fl}, key=floor_sort_key)
            if len(hits) >= 2:
                ref = max(hits, key=lambda h: len(h[1]))
                for pf, fl, t in hits:
                    if pf is ref[0]:
                        continue
                    T, _d = _align_light(pf, ref[0])
                    if T is None:
                        why.append(f"'{pf.title}' 와 '{ref[0].title}' 위치 맞추기 안 됨")
                        continue
                    X, Y = _tf(T, t.cx, t.cy)
                    sm = _scale(pf)[0]
                    own = math.hypot(X - ref[2].cx, Y - ref[2].cy) * sm
                    oth = min((math.hypot(X - u.cx, Y - u.cy) * sm for k, lst in nos(ref[0]).items() if k != no for u in lst), default=float("inf"))
                    parts.append(f"{fl[0]}→{ref[1][0]} 자리 차이 {own / 1000:.1f}m(가장 가까운 다른 문 번호 {oth / 1000:.1f}m)")
                    if own > SC_SAME_SPOT_MM or own > SC_SAME_SPOT_RATIO * oth:
                        why.append(f"{fl[0]} 의 {no} 글자가 {ref[1][0]} 의 같은 문 자리인지 불분명({own / 1000:.1f}m, 다른 번호 {oth / 1000:.1f}m)")
            ext = sum(len(nos(f).get(no, [])) for f in others)
            if ext:
                parts.append(f"확대평면도 등 다른 평면 도곽에도 {ext}곳(층 계산에 넣지 않음)")
            exc = [x for x in (r.get("note"),) if x and re.search(r"층|해당", x)]
            if exc:
                why.append(f"비고 '{exc[0]}' 에 층 주기")
            want = [room_fl] if room_fl else fls
            if not why and apply != sorted(want, key=floor_sort_key):
                why.append(f"문 번호가 있는 층({', '.join(apply) or '없음'})이 " + (f"적용실의 층({room_fl})" if room_fl else f"묶음 층({fls[0]}~{fls[-1]})") + " 과 다름")
            ap_txt = (f"{apply[0]}~{apply[-1]} {len(apply)}개 층" if len(apply) > 1 else (apply[0] if apply else "없음"))
            return why, parts, apply
        if r.get("kind") == "번호":
            why, parts, apply = one(r["no"])
            text = "; ".join(parts)
        else:                                       # v67 (x_h): 편 번호마다 같은 조건을 모두 통과해야 확정
            got = [(no, *one(no)) for no in nos_]
            bad = [(no, w) for no, w, _p, _a in got if w]
            why = [f"{no}: {'; '.join(w)}" for no, w in bad[:4]] + ([f"그 밖 {len(bad) - 4}개 번호도 통과 못 함"] if len(bad) > 4 else [])
            apply = sorted(set.intersection(*[set(a_) for _n, _w, _p, a_ in got]), key=floor_sort_key)
            text = f"번호 {len(nos_)}개를 하나씩 대조해 {len(nos_) - len(bad)}개 통과; 예: {nos_[0]} — " + "; ".join(got[0][2])
        exc = [x for x in (r.get("note"),) if x and re.search(r"층|해당", x)]
        ap_txt = (f"{apply[0]}~{apply[-1]} {len(apply)}개 층" if len(apply) > 1 else (apply[0] if apply else "없음"))
        r["sc_ev"] = {"apply": apply, "ok": not why, "why": why, "room_fl": room_fl,
                      "text": text + (f"; 예외 주기: {exc[0]}" if exc else "; 예외 주기 없음") + f"; 문 번호가 있는 층 {ap_txt}"}


def _ringed(f, t):
    """글 t 가 문 번호 표시(글을 감싼 원·네모, 또는 위아래를 같은 길이로 감싼 두 가로선 = 알약꼴) 안에 있는가. 크기는 모두 글자 높이로 잰다."""
    h = max(t.y1 - t.y0, 1e-6)
    if any(0.8 * h <= c[2] <= 6 * h and math.hypot(c[0] - t.cx, c[1] - t.cy) < c[2] * 0.9 for c in getattr(f, "circles", None) or ()):
        return True
    if any(r[0] < t.x0 and t.x1 < r[2] and r[1] < t.y0 and t.y1 < r[3] and r[3] - r[1] <= 6 * h and r[2] - r[0] <= 12 * h for r in getattr(f, "rects", None) or ()):
        return True
    H = [(min(a, c), max(a, c), (b + d) / 2) for a, b, c, d in f.segments if abs(b - d) < 1 and abs((b + d) / 2 - t.cy) < 2.5 * h
         and min(a, c) < t.cx < max(a, c) and 0.5 * (t.x1 - t.x0) <= abs(a - c) <= 12 * h]
    return any(u[2] < t.cy < d[2] and 0.8 * h <= d[2] - u[2] <= 4 * h and abs(u[0] - d[0]) < 0.1 * h and abs(u[1] - d[1]) < 0.1 * h for u in H for d in H)


def _plan_spots(plans, fl, no):
    """v65: 층 fl 의 창호평면도(창호 집계에 쓴 장. 확대평면도 등 다른 장은 보지 않는다)에 문 번호 no 가 찍힌 자리 수 → (수 또는 None, 설명).
    같은 자리에 겹친 글은 하나로 세고, 숫자만 있는 번호('111')는 문 번호 표시(테두리) 안의 것만 센다."""
    own = [(pf, fls) for pf, fls in plans if fl in fls]
    if len(own) != 1:
        return None, f"{fl} 창호평면도가 " + (f"{len(own)}장" if own else "없음")
    pf, fls = own[0]
    if fls != [fl]:
        return None, f"'{pf.title}' 은 {fl} 만 그린 평면도가 아님"
    out, bare = [], 0
    for t in pf.texts:
        if re.sub(r"\s", "", t.text) != no or any(math.hypot(t.cx - u.cx, t.cy - u.cy) < min(t.y1 - t.y0, u.y1 - u.y0) for u in out):
            continue
        if no.isdigit() and not _ringed(pf, t):
            bare += 1
        else:
            out.append(t)
    return len(out), f"'{pf.title}' 의 문 번호 자리" + (f", 테두리 없는 같은 숫자 {bare}곳은 세지 않음" if bare else "")


def _has_no(cell, no, spread=False):
    """문 번호 칸 글 cell('B112' 또는 범위 'B110~B115')에 문 번호 no 가 들어 있는가."""
    m, k = SC_RANGE_RE.match(cell), DOOR_NO_RE2.match(no)
    if cell == no or bool(m and k and k.group(1) == m.group(1) and k.group(2).isdigit() and int(m.group(2)) <= int(k.group(2)) <= int(m.group(4))):
        return True
    sp = _span(cell) if spread else None
    return bool(sp and k and k.group(1) == sp[0] and k.group(2) in sp[1])


def _sc_places(r, plans, rows):
    """v65: 비고에 개소가 적힌 문 줄('갑종방화문, 2개소')의 문 수. 창호평면도의 번호 자리 수와 같을 때만 확정에 쓴다.
    r["doors"] = 철물 계산에 쓰는 문 수, r["places_why"] = 확정하지 못하는 까닭("" 이면 지금 하던 대로), r["places_cmp"] = 평면도와 견준 글."""
    r["doors"], r["places_why"], r["places_cmp"] = r["n"], "", ""
    got, cnt = read_places(r["note"])
    if got == "없음" or r["n"] is None:
        return
    at, raw, keep = f"{r['floor']} {r['no']}: ".lstrip(), (r["note"] or "").strip(), " (후보 수는 비고를 곱하지 않은 수)"
    if got == "모름":
        r["places_why"] = at + f"비고 '{raw}' 의 문 수를 정하지 못함" + keep
    elif r["kind"] != "번호":
        r["places_why"] = at + f"번호 범위와 비고 '{raw}' 가 같이 적혀 문 수를 못 정함" + keep
    elif sum(1 for q in rows if (not _span_on(r.get("frame")) or _door_bld(q) == _door_bld(r))
             and set(q["fls"]) & set(r["fls"]) and _has_no(q["no"], r["no"], _span_on(q.get("frame")))) > 1:
        r["places_why"] = at + f"같은 층에 같은 번호가 여러 줄인데 비고 '{raw}' 가 적혀 문 수를 못 정함" + keep
    elif not r["fls"]:
        r["places_why"] = at + f"층을 읽지 못해 비고 '{raw}' 를 평면도의 번호 자리 수와 견주지 못함" + keep
    elif len(r["fls"]) != 1:
        r["places_why"] = at + f"층 묶음과 비고 '{raw}' 가 같이 적혀 층마다의 수인지 모두 합한 수인지 모름" + keep
    else:
        m, say = _plan_spots(plans, r["fls"][0], r["no"])
        r["doors"], r["places_cmp"] = cnt, f"목록 {cnt} / 평면도 {'못 셈' if m is None else m}({say})"
        if m != cnt:
            r["places_why"] = at + f"비고 '{raw}' — " + r["places_cmp"]


def _sc_hardware(frames, plan_counts):
    """R현장식: 문일람표 문 번호 줄 × SET LIST. 문 번호 1줄 = 문 1개('A41~A54' 는 14개, 비고에 'N개소' 가 적힌 줄은 _sc_places). 반환 dict 또는 None."""
    hw = [f for f in frames if any(HW_SET_HDR.match(t.text) for t in f.texts)]
    dl = [f for f in frames if any(t.angle == 0 and DOOR_NO_HEAD2.match(re.sub(r"\s", "", t.text)) for t in f.texts)]
    if not hw or not dl:
        return None
    sets, conflict = {}, []
    for f in sorted(hw, key=lambda f: (getattr(f, "file", "") or "", f.index)):
        for k, v in _sc_set_items(f).items():
            if k in sets and sets[k]["items"] != v["items"]:
                conflict.append(k)
                sets[k] = {"items": [], "bad": [f"SET {k} 가 두 곳에 다르게 적힘"], "below": []}
            else:
                sets[k] = v
    rows = []
    for f in sorted(dl, key=lambda f: (getattr(f, "file", "") or "", f.index)):
        rows += _sc_door_rows(f)
    if not sets or not rows:
        return None
    # 평면도의 문 번호 글자: {번호: {층}}
    # 창호 집계에 쓴 층별 평면도(plan_frames: (도곽, 층 튜플, 태그))와 제목에 '평면'이 든 다른 도곽(확대평면도 등)
    found = defaultdict(set)
    pfs, seen_ids = [], set()
    for e in sides(plan_counts):      # v68 n14: 갈린 장은 자기 쪽 문 번호만
        pf, fl0 = (e[0], list(e[1]) if len(e) > 1 and e[1] else []) if isinstance(e, tuple) else (e, [])
        fl = [x for a in fl0 for x in (_fl_of(str(a)) or [str(a)])] or _fl_of(getattr(pf, "title", "") or "")
        pfs.append((pf, fl))
        seen_ids.add(id(whole(pf)))
    plans = list(pfs)
    for f in frames:
        tt = getattr(f, "title", "") or ""
        if id(f) not in seen_ids and re.search(r"평면", tt) and not re.search(r"일람|단면|입면", tt):
            pfs.append((f, _fl_of(tt)))
    for pf, fl in pfs:
        for t in pf.texts:
            k = re.sub(r"\s", "", t.text)
            if DOOR_NO_RE2.match(k):
                for a in (fl or ["?"]):
                    found[k].add(a)
    last_blk, seen = [], defaultdict(list)
    for r in rows:
        r["floor_note"] = ""
        if r["lead"] and last_blk:
            r["floor_raw"], r["floor_note"] = list(last_blk), "층 칸 위쪽이 비어 있음 → 앞 표의 마지막 층 묶음이 이어진 것으로 봄"
        if r["floor_raw"]:
            last_blk = r["floor_raw"]
        lab = " ".join(r["floor_raw"])
        r["floor"] = lab
        r["fls"] = _fl_of(lab)
        dong = re.search(r"([A-Z])동", lab)
        iss, mem = [], "확실"
        if r["n"] is None:
            iss.append(f"문 번호 '{r['no']}' 를 문 수로 못 읽음")
        if not r["fls"]:
            iss.append(f"층 칸 못 읽음('{lab}')")
            mem = "불명"
        if dong and not re.match(r"R?" + dong.group(1), r["no"]):
            mem = "불명"
            iss.append(f"문 번호 '{r['no']}' 머리 글자가 층 묶음 '{dong.group(0)}' 과 다름")
        fm_ = re.search(r"(\d{1,2})\s*층", r["room"] or "")
        if fm_ and r["fls"] and f"{int(fm_.group(1))}F" in r["fls"] and len(r["fls"]) > 1:
            mem = "불명"
            iss.append(f"적용실 '{r['room']}' 에 층이 적혀 있어 '{lab}' 묶음 전체에 있는지 불명")
        st = (r["set_raw"] or "").strip()
        if not st:
            iss.append("HDWE SET 칸 빈칸")
        elif re.search(r"일식", st):
            iss.append(f"HDWE SET 칸 '{st}'(품목 없음)")
        elif st not in sets:
            iss.append(f"HDWE SET '{st}' 가 SET LIST 에 없음")
        elif not sets[st]["items"] or sets[st]["bad"]:
            iss.append(f"SET {st} 품목 못 읽음: " + "; ".join(sets[st]["bad"][:3]))
        r["set"] = st if st in sets and sets[st]["items"] and not sets[st]["bad"] else None
        r["mem"] = mem
        r["issues"] = iss
        seen[(lab, r["no"])].append(r)
    for (lab, no), lst in seen.items():
        if len(lst) > 1:
            for r in lst:
                r["issues"].append(f"같은 층 묶음에 문 번호 {no} 가 {len(lst)}번")
    for r in rows:
        _sc_places(r, plans, rows)
        if r["places_why"]:
            r["issues"].append(r["places_why"])
    _sc_overlaps(rows)
    conf = defaultdict(float)
    cand = defaultdict(float)
    cand_why = defaultdict(set)
    cand16 = defaultdict(float)
    conf_src = defaultdict(lambda: defaultdict(float))
    if HW3_SC_EVID:
        try:
            _sc_door_spots(rows, sides(plan_counts), frames)
        except Exception as ex:
            for r in rows:
                if len(r.get("fls") or []) > 1:
                    r["sc_ev"] = {"apply": [], "ok": False, "text": "", "why": [f"층별 자리 대조 실패({ex})"]}
    for r in rows:
        s = r["set"]
        nf = len(r["fls"])
        n = r["doors"]                    # 문 수. 확정·후보·SET별 문 수·플로어힌지 근거에 모두 이 수를 쓴다
        tot = r.get("units", n * nf if n is not None else None)      # v67 (x_m): 겹친 번호를 뺀 문×층 수
        if tot == 0 and r.get("dup_note") and not r.get("dup_hold"):
            r["status"], r["why"], r["plan_cmp"] = "다른 줄에서 셈", "; ".join(r["issues"]), ""
            continue
        ev = r.get("sc_ev")
        ev_txt = (" | 층별 근거: " + ev["text"] + ("" if ev["ok"] else " | 못 정한 이유: " + "; ".join(ev["why"]))) if ev else ""
        only_room = bool(r["issues"]) and not r["places_why"] and all(x.startswith("적용실 ") for x in r["issues"])
        if (HW3_SC_PROMOTE and only_room and not r.get("dup_hold") and ev and ev["ok"] and ev.get("room_fl") and s is not None and n is not None):
            # A30·A31 처럼 적용실에 층이 적힌 문: 그 층 창호평면도에만 문 번호가 한 번 있으면 그 층 1배로 확정
            r["status"] = f"확정({ev['room_fl']} 1개 층: 적용실의 층, 그 층 창호평면도에만 문 번호)"
            r["why"] = "; ".join(r["issues"]) + " → 묶음 층 창호평면도를 대조해 그 층에만 있음을 확인"
            r["plan_cmp"] = ev["text"]
            for it in sets[s]["items"]:
                conf[_hw_item_key(it)] += it[0] * n
                _fhc(r, _hw_item_key(it), it[0] * n)
                conf_src[_hw_item_key(it)][s] += n
            continue
        if r["issues"] and (s is None or n is None or r["mem"] != "확실" or r["places_why"] or r.get("dup_hold") or any("번" in x and "같은 층" in x for x in r["issues"])):
            r["status"], r["why"] = ("못 읽음" if s is None else "확인 필요"), "; ".join(r["issues"])
            r["plan_cmp"] = ev_txt[3:] if ev_txt else r["places_cmp"]
            if s is not None and n is not None and r["mem"] == "확실" and tot != 0:
                for it in sets[s]["items"]:
                    cand[_hw_item_key(it)] += it[0] * tot
                    cand_why[_hw_item_key(it)].add("; ".join(r["issues"]))
            continue
        fnd = found.get(r["no"], set())
        nos_ = _nos_safe(r)                         # v67 (x_h): 범위 줄은 편 번호가 모두 있는 층
        if nos_:
            fnd = set.intersection(*[set(found.get(x, set())) for x in nos_])
        if nf == 1:
            if r["fls"][0] in fnd:
                r["status"], r["why"], r["plan_cmp"] = "확정", "", f"평면도 {r['fls'][0]} 에 문 번호 있음" + (f". {r['places_cmp']}" if r["places_cmp"] else "")
                for it in sets[s]["items"]:
                    conf[_hw_item_key(it)] += it[0] * n
                    _fhc(r, _hw_item_key(it), it[0] * n)
                    conf_src[_hw_item_key(it)][s] += n
            else:
                r["status"], r["plan_cmp"] = "확인 필요", (f"평면도 {r['fls'][0]} 에서 문 번호 못 찾음" + (f"(다른 층 {', '.join(sorted(fnd))} 에 있음)" if fnd else ""))
                r["why"] = r["plan_cmp"]
                for it in sets[s]["items"]:
                    cand[_hw_item_key(it)] += it[0] * n
                    cand_why[_hw_item_key(it)].add(r["why"])
        elif HW3_SC_PROMOTE and ev and ev["ok"] and set(ev["apply"]) == set(r["fls"]):
            # (c) 묶음 층을 나눠 그린 창호평면도마다 같은 자리에 문 번호가 한 번씩 → 층수 배 확정
            r["status"] = f"확정({nf}개 층: 층마다 같은 자리 확인)"
            r["why"] = f"'{r['floor']}' 묶음 = {nf}개 층. 창호평면도마다 같은 자리에 문 번호가 한 번씩 있음"
            r["plan_cmp"] = ev["text"]
            for it in sets[s]["items"]:
                conf[_hw_item_key(it)] += it[0] * tot
                _fhc(r, _hw_item_key(it), it[0] * tot)
                conf_src[_hw_item_key(it)][s] += tot
        else:
            inb = sorted(fnd & set(r["fls"]))
            r["status"] = f"{nf}배 후보(층별 적용 확인 필요)"
            r["why"] = f"'{r['floor']}' 묶음 = {nf}개 층. " + ("층마다 같은 자리에 있는지 확인 안 함" if not ev else
                                                          ("층별 근거는 맞으나 확정 단계를 끔" if ev["ok"] else "층별 자리 대조를 통과 못 함: " + "; ".join(ev["why"])))
            r["plan_cmp"] = ev["text"] if ev else (f"평면도 {', '.join(inb)} 에 문 번호 있음" if inb else "묶음 층의 평면도에서 문 번호 못 찾음")
            for it in sets[s]["items"]:
                cand16[_hw_item_key(it)] += it[0] * tot
    for r in rows:                                  # v67 (x_m): 줄 메모(뺀 번호, 못 편 번호)
        for say in (r.get("dup_note"), r.get("nos_err")):
            if say:
                r["why"] = "; ".join(x for x in (r.get("why"), say) if x)
    covered = {r["ref"] for r in rows if r["ref"] and r["set"]}
    return {"kind": "R현장식(문일람표 문 번호 × SET LIST)", "sets": sets, "rows": rows, "conf": conf, "conf_src": conf_src,
            "cand": cand, "cand_why": cand_why, "cand16": cand16, "mism": [], "covered": covered, "conflict": conflict,
            "frames": [_ftitle(f) for f in hw + dl]}


LAST_HARDWARE = {}


def hardware_set_read(frames, plan_counts):
    """철물 2차: 하드웨어 SET 양식(Q현장식·R현장식)을 읽는다. 결과는 LAST_HARDWARE 에도 둔다(run.py 가 엑셀 시트에 쓴다).
    반환 dict 또는 None(양식 없음). 실패는 예외로 올린다."""
    LAST_HARDWARE.clear()
    _ALIGN_CACHE.clear()          # 도곽 id 로 맞춘 위치 맞추기 결과: 다른 현장 도곽과 id 가 겹치지 않게 매번 비운다
    res = None
    sc = _sc_hardware(frames, plan_counts)
    bg = None if sc else _bg_hardware(frames, plan_counts)
    res = sc or bg
    if res:
        LAST_HARDWARE.update(res)
    return res


def confirm_rows(res, picks):
    """v63: 평면도 수와 도어일람표 수만 달라 '확인 필요' 였던 문 줄들을 확정으로 옮긴다(bigframe_doors.hardware_doors 가 문짝을 그림에서 모두 확인한 줄만).
    picks = [(문 줄, 새 판정 글, 이유 글)]. 바뀔 합계와 문 줄을 모두 사본에서 계산한 뒤 한꺼번에 바꾼다. 하나라도 맞지 않거나 도중에 오류가 나면 아무것도 바뀌지 않는다."""
    new = {"cand": dict(res["cand"]), "conf": dict(res["conf"]), "cand_why": {k: set(v) for k, v in res["cand_why"].items()},
           "conf_src": {k: defaultdict(float, v) for k, v in res["conf_src"].items()}}
    cand, conf, why_, src = new.values()
    mism, big, rows = list(res["mism"]), {s: list(v) for s, v in (res.get("big_doors") or {}).items()}, []
    for r, status, why in picks:
        s = res["sets"].get(r.get("set")) or {}
        if r.get("status") != "확인 필요" or not s.get("items") or not isinstance(r.get("qty"), int):
            raise ValueError(f"확정으로 옮길 수 없는 문 줄: {'/'.join(r.get('codes') or [])} {r.get('status')}")
        old = f"{'/'.join(r['codes'])} [{r['floor']}] {r['why']}"
        if old not in mism:
            raise ValueError(f"문 수가 다른 부호 목록에 없는 문 줄: {old}")
        mism.remove(old)
        nr = dict(r, status=status, why=why)
        for it in s["items"]:
            k, v = _hw_item_key(it), it[0] * r["qty"]
            cand[k] = cand.get(k, 0) - v
            if cand[k] < -1e-6:
                raise ValueError(f"후보 합계보다 많이 옮기려 함: {k}")
            why_.get(k, set()).discard(old)
            conf[k] = conf.get(k, 0) + v
            _fhc(nr, k, v)
        for k in {_hw_item_key(it): 1 for it in s["items"]}:
            src.setdefault(k, defaultdict(float))[r["set"]] += r["qty"]
        big.setdefault(r["set"], []).append(("/".join(r["codes"]), r["qty"]))
        rows.append((r, nr))
    new["cand"] = {k: v for k, v in cand.items() if v >= 1e-6}
    for k, v in new.items():
        res[k].clear()
        res[k].update(v)
    res["mism"][:], res["big_doors"] = mism, big
    for r, nr in rows:
        r.update(nr)


def _count_note(res, src):
    """확정 줄의 문 수가 어디서 온 것인지. src = {SET: 문 수}."""
    if str(res.get("kind") or "").startswith("R현장식"):
        return "문 수는 그 층 창호평면도에 문 번호가 있는 줄만(비고에 개소가 적힌 줄은 평면도의 번호 자리 수가 같은 것만)"
    bd = [x for s in sorted(src) for x in (res.get("big_doors") or {}).get(s, [])]
    if not bd:
        return "문 수는 평면도와 맞은 것만"
    return (f"문 수는 평면도와 맞은 것 {sum(src.values()) - sum(n for _, n in bd):g}짝과, 평면도에는 틀 하나로 적힌 부호 {len(bd)}개 {sum(n for _, n in bd):g}짝"
            f"(일람표 그림의 문짝 수 = 도어일람표, 평면도 문 자리는 대조하지 않음: " + ", ".join(f"{c} {n:g}" for c, n in bd) + ")")


def hardware_set_rows(res):
    """금속물량 '철물' 줄 [{구분, 항목, 규격, 단위, 수량, 근거}]. 확정 / 확인 필요 / 후보 / 못 읽은 줄을 따로 낸다(못 읽은 것은 0 이 아니라 수량 비움)."""
    if not res:
        return []
    out = []
    keys = sorted(set(res["conf"]) | set(res["cand"]) | set(res.get("cand16", {})), key=lambda k: (k[0], k[1], k[2]))
    def spec(k):
        return " ".join(x for x in (k[1], k[2]) if x)
    for k in keys:
        if res["conf"].get(k):
            src = res["conf_src"][k]
            out.append({"구분": "철물", "항목": k[0], "규격": spec(k), "단위": HW_ITEM_UNIT, "수량": round(res["conf"][k], 3),
                        "근거": f"{res['kind']}. SET별 문 수: " + ", ".join(f"SET {s} {n:g}" for s, n in sorted(src.items()))
                        + f". {_count_note(res, src)}. {HW_UNIT_NOTE}"})
    for k in keys:
        if res["cand"].get(k):
            out.append({"구분": "철물", "항목": f"{k[0]} (확인 필요)", "규격": spec(k), "단위": HW_ITEM_UNIT, "수량": None,
                        "근거": f"일람표 기준 후보 {res['cand'][k]:g}{HW_ITEM_UNIT}(확정 합계에 넣지 않음). 이유: " + " / ".join(sorted(res["cand_why"][k]))[:900]})
    for k in keys:
        if res.get("cand16", {}).get(k):
            out.append({"구분": "철물", "항목": f"{k[0]} (기준층 배수 후보, 층별 적용 확인 필요)", "규격": spec(k), "단위": HW_ITEM_UNIT, "수량": None,
                        "근거": f"후보 {res['cand16'][k]:g}{HW_ITEM_UNIT} = 문 번호 × 층 묶음 층수(예: '지상 2~17층' = 16개 층). 층마다 같은 자리에 있는지 도면으로 확인 안 함 → 확정 합계 제외"})
    bad = defaultdict(list)
    for r in res["rows"]:
        if (r["status"] == "못 읽음" or not r.get("set_ok", r.get("set") is not None) or r.get("qty", 0) is None
                or r.get("mem") == "불명"):          # R현장식 층 묶음 소속 불명(배수 비움)도 이 줄로 보인다
            for x in r["issues"] or [r.get("why") or "못 읽음"]:
                kind = re.sub(r"'[^']*'", "''", x)
                bad[kind].append(f"{r['floor'] or '?'} {r['no']}" + (f"({'/'.join(r['codes'])})" if r.get("codes") else ""))
    for kind, lst in bad.items():
        out.append({"구분": "철물", "항목": "철물 못 읽은 문 줄 (확인 필요)", "규격": kind, "단위": "줄", "수량": None,
                    "근거": f"{len(lst)}줄: " + ", ".join(lst[:30]) + (" …" if len(lst) > 30 else "")})
    if res.get("mism"):
        out.append({"구분": "철물", "항목": "평면도와 도어일람표 문 수가 다른 부호 (확인 필요)", "규격": "", "단위": "건", "수량": None,
                    "근거": "; ".join(res["mism"])[:1500] + ". 일람표 수는 근거로만 두고 그 문 줄의 철물은 '확인 필요' 줄로 보냄"})
    return out


# ---------------------------------------------------------------------------------------------------------
def _hw_text(it):
    """힌지 판정에 쓰는 일람표 글과 덧붙일 설명.
    v28: 일람표 '부속 철물' 행에서 그 부호 칸 글(it.hw_row)을 따로 읽었으면 그것만 쓴다 (넓은 사양 글을 다시 붙이면 윗칸 힌지가 되살아난다:
    N현장 AD-1·PD-1). 행 이름은 있는데 칸을 못 찾은 부호는 예전처럼 넓은 글로 판정하고 그 사실을 설명에 붙인다."""
    r = getattr(it, "hw_row", None)
    if r is not None:
        return r, ""
    t = " ".join(x for x in (getattr(it, "hardware", ""), getattr(it, "spec_text", "")) if x)
    if getattr(it, "hw_row_status", None) == "못찾음":
        return t, " (부속 철물 행에서 이 부호 칸을 못 찾아 넓은 글 범위로 판정)"
    return t, ""


def _hinge_count(it):
    """일람표 글자에서 플로어힌지 수. (개수 또는 None, 설명)"""
    hw, extra = _hw_text(it)
    src = "일람표 '부속 철물' 행 " if getattr(it, "hw_row", None) is not None else "일람표 "
    m = FH_N_RE.search(hw)
    if m:
        return int(m.group(1)), f"{src}'{m.group(0).strip()}'{extra}"
    # 외/양여닫이는 철물이 아니라 문 형식이므로 이름·사양 글 전체에서 본다 ('부속 철물' 행만 읽은 경우에도)
    txt = " ".join(x for x in (getattr(it, "name", ""), hw, getattr(it, "spec_text", "")) if x)
    if SINGLE_RE.search(txt) and not DOUBLE_RE.search(txt):
        return 1, "일람표 외여닫이 표기" + extra
    if DOUBLE_RE.search(txt) and not SINGLE_RE.search(txt):
        return 2, "일람표 양여닫이 표기" + extra
    return None, "힌지 수를 일람표에서 못 정함" + extra


def _is_fire(it):
    """방화문인가: 종류가 FSD 계열이거나 명칭에 방화. (철물 설명의 '방화용도어체크' 같은 글자는 보지 않는다)"""
    return bool(re.match(r"^F\w*SD", it.type or "") or re.match(r"^FSD", it.code or "") or "방화" in (it.name or ""))


# ---------------------------------------------------------------------------------------------------------
# v27: 글자·기호로만 표시된 재료분리대 → 문, 글자 트렌치 → 후보 선.
# v30: 확정된 문은 일람표 폭 − 일람표 문틀 글자 앞 숫자×2 − 플로어힌지 길이×힌지 수로 길이를 낸다(_door_info). 못 내면 이유를 남긴다.
# 사람이 볼 자리는 LAST_SPOTS 에 모아 run.py 가 엑셀 '금속_확인자리' 시트와 검토도면 PDF 에 표시한다.
LAST_SPOTS = {"재료분리대": [], "트렌치": []}
WINDOW_TYPES = re.compile(r"^(AW|SW|FW|PW|CW|AG|SSW|ACW|AL|SS|GW|FIX|PJ|LV|AWD)$")
MARK_D1_MM = 1000.0           # 문 확정: 가장 가까운 부호까지
MARK_SEP_MM = 700.0           # 다음 부호까지 d2 ≥ max(2·d1, d1 + 700)
MARK_FAR_MM = 3000.0          # 이 안에 부호가 없으면 '못 찾음'
MARK_DUP_MM = 300.0           # 서로 다른 도곽의 같은 표시(옮긴 자리 차)
SHIFT_RATIO = 1.15            # 위치 맞추기 1등 표 / 2등 표
LANDMARK_TOL_MM = 300.0       # 공통 표식(같은 글자) 검산 허용
LANDMARK_APART_MM = 3000.0    # 공통 표식 두 곳이 떨어져 있어야 하는 거리


def _spot(kind, f, x, y, content, verdict, label, extra=None):
    """금속 확인 자리 하나. x, y 는 도곽 f 의 도면 좌표(화면좌표)."""
    f = getattr(f, "mf_parent", None) or f       # v46 (2): 층별로 나눈 조각이면 자리는 원래 도곽 기준으로 적는다
    try:
        x0, y0, x1, y1 = f.bounds
        px = (x - x0) / max(x1 - x0, 1e-9) * 100
        py = (y - y0) / max(y1 - y0, 1e-9) * 100
    except Exception:
        px = py = None
    import os as _os
    src = getattr(f, "file", "") or _os.path.basename(getattr(f, "source", "") or "")
    d = {"구분": kind, "내용": content, "도면 파일": src, "도곽": f"{getattr(f, 'index', '?')} {(getattr(f, 'title', '') or '(제목 없음)').strip()}",
         "위치": (f"x={x:,.0f}, y={-y:,.0f} (도곽 왼쪽에서 {px:.0f}%, 위에서 {py:.0f}%)" if px is not None else f"x={x:,.0f}, y={-y:,.0f}"),
         "판정": verdict, "_frame": f, "_x": x, "_y": y, "_label": label}
    if extra:
        d.update(extra)
    return d


class _SegGrid:
    def __init__(self, segs, G):
        self.G = G
        self.segs = segs
        self.g = defaultdict(list)
        for i, s in enumerate(segs):
            for gx in range(int(min(s[0], s[2]) // G), int(max(s[0], s[2]) // G) + 1):
                for gy in range(int(min(s[1], s[3]) // G), int(max(s[1], s[3]) // G) + 1):
                    self.g[(gx, gy)].append(i)

    def near(self, x, y, R):
        G = self.G
        seen, out = set(), []
        for gx in range(int((x - R) // G), int((x + R) // G) + 1):
            for gy in range(int((y - R) // G), int((y + R) // G) + 1):
                for i in self.g.get((gx, gy), ()):
                    if i in seen:
                        continue
                    seen.add(i)
                    d = _pt_seg(x, y, self.segs[i])
                    if d <= R:
                        out.append((d, i))
        out.sort()
        return out


def _pt_seg(x, y, s):
    x0, y0, x1, y1 = s[:4]
    L2 = (x1 - x0) ** 2 + (y1 - y0) ** 2
    u = 0 if L2 == 0 else max(0, min(1, ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / L2))
    return math.hypot(x0 + u * (x1 - x0) - x, y0 + u * (y1 - y0) - y)


def _grid_of(ctx, f):
    k = ("grid", id(f))
    if k not in ctx._off_cache:
        s = ctx.info[id(f)]["s"] if id(f) in ctx.info else 1.0
        ctx._off_cache[k] = _SegGrid([q for q in f.segments if (q[0], q[1]) != (q[2], q[3])], 400.0 / s)
    return ctx._off_cache[k]


def _others(f, b):
    """지시선 시작점 판정용: 표시 상자 b 에 들어가지 않은 도곽 글자 (글자 높이가 비슷한 것만)."""
    mem = set(id(x) for x in getattr(b, "members", [b]))
    h = b.size or 1
    return [o for o in f.texts if id(o) not in mem and o.text.strip() and 0.5 * h <= (o.size or 0) <= 2.0 * h]


class _Box:
    """여러 줄 글자(MTEXT 가 줄마다 나뉜 것)를 한 상자로 묶은 것."""
    def __init__(self, ts):
        self.x0 = min(t.x0 for t in ts); self.x1 = max(t.x1 for t in ts)
        self.y0 = min(t.y0 for t in ts); self.y1 = max(t.y1 for t in ts)
        self.size = max(t.size or 0 for t in ts)
        self.angle = ts[0].angle
        self.text = " ".join(t.text for t in sorted(ts, key=lambda t: t.y0))
        self.members = list(ts)
        self.cx, self.cy = (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2


def _label_box(f, t):
    """표시 글자 t 와 위아래로 바로 붙은 줄(왼쪽 끝이 맞거나 가로로 겹치는 같은 방향 글자, 줄 간격 글자 높이 이하)을 한 상자로."""
    if t.angle != 0:
        return t
    h = t.size if t.size and t.size > 0 else max(t.y1 - t.y0, 1e-9)
    grp = [t]
    changed = True
    while changed and len(grp) < 4:
        changed = False
        y0, y1 = min(g.y0 for g in grp), max(g.y1 for g in grp)
        x0, x1 = min(g.x0 for g in grp), max(g.x1 for g in grp)
        for u in f.texts:
            if u in grp or u.angle != 0 or abs((u.size or h) - h) > 0.3 * h:
                continue
            gap = max(u.y0 - y1, y0 - u.y1)
            if -0.2 * h <= gap <= 1.0 * h and (abs(u.x0 - x0) < 1.5 * h or min(u.x1, x1) - max(u.x0, x0) > 0):
                grp.append(u)
                changed = True
                break
    return _Box(grp) if len(grp) > 1 else t


def _follow_leader(G, t, s, others=()):
    """글자 t 에서 시작하는 지시선을 끝점이 정확히 이어지는 대로 따라가 글자에서 먼 끝을 돌려준다(레이어 정보 없이).
    반환 (끝점, 지나온 점들, 사유). 못 찾거나 갈라지면 끝점 None 과 사유('지시선 못 찾음' / '지시선이 갈라짐').
    시작: 글자 상자 둘레(글자 높이 1.5배 안)에 한 끝이 있고 그 끝이 글자의 앞·뒤 끝 가까이(2.5배 안)인 선."""
    h = t.size if t.size and t.size > 0 else max(min(t.y1 - t.y0, t.x1 - t.x0), 1e-9)
    tol = 2.0 / s
    vert = t.angle in (90, 270)
    cx, cy = t.cx, t.cy
    R = max(h * 4, (max(t.x1 - t.x0, t.y1 - t.y0)) / 2 + h * 4.5)
    cands = []
    for d, i in G.near(cx, cy, R):
        q = G.segs[i]
        for a, b in (((q[0], q[1]), (q[2], q[3])), ((q[2], q[3]), (q[0], q[1]))):
            dx = max(t.x0 - a[0], 0, a[0] - t.x1)
            dy = max(t.y0 - a[1], 0, a[1] - t.y1)
            da = math.hypot(dx, dy)
            near_end = (min(abs(a[1] - t.y0), abs(a[1] - t.y1)) if vert else min(abs(a[0] - t.x0), abs(a[0] - t.x1))) <= h * 3.5
            # 시작점은 글자 상자의 앞·뒤 끝 바깥(글자 줄 가운데를 가로지르는 선이 아님), 첫 선은 상자에서 멀어지는 쪽
            mid = (t.y0 + h * 0.5 < a[1] < t.y1 - h * 0.5) if vert else (t.x0 + h * 0.5 < a[0] < t.x1 - h * 0.5)
            dbx = math.hypot(max(t.x0 - b[0], 0, b[0] - t.x1), max(t.y0 - b[1], 0, b[1] - t.y1))
            if da <= h * 3.5 and near_end and not mid and dbx > da:
                # 다른 글자 상자에 더 가까운 시작점은 그 글자의 지시선이다
                if any(math.hypot(max(o.x0 - a[0], 0, a[0] - o.x1), max(o.y0 - a[1], 0, a[1] - o.y1)) < da - 1e-9
                       for o in others if abs(o.cx - a[0]) < R * 2 and abs(o.cy - a[1]) < R * 2):
                    continue
                cands.append((da, i, a, b))
    if not cands:
        return None, None, "지시선 못 찾음"
    cands.sort()
    dmin = cands[0][0]
    paths = []
    for da, i, a, b in [c for c in cands if c[0] <= dmin + h * 0.5][:6]:
        path, used, cur, branched = [a, b], {i}, b, False
        for _ in range(12):
            nxt = []
            for d, j in G.near(cur[0], cur[1], tol):
                if j in used:
                    continue
                q = G.segs[j]
                if math.hypot(q[0] - cur[0], q[1] - cur[1]) <= tol:
                    nxt.append((j, (q[2], q[3])))
                elif math.hypot(q[2] - cur[0], q[3] - cur[1]) <= tol:
                    nxt.append((j, (q[0], q[1])))
            if len(nxt) > 1:
                branched = True
                break
            if not nxt:
                break
            used.add(nxt[0][0])
            cur = nxt[0][1]
            path.append(cur)
        far = path[-1]
        if len(path) > 3 and math.hypot(far[0] - path[0][0], far[1] - path[0][1]) <= tol:
            continue                      # 시작점으로 되돌아오는 닫힌 선(기둥·벽 윤곽)은 지시선이 아니다
        paths.append((math.hypot(far[0] - cx, far[1] - cy), far, path, branched))
    if not paths:
        return None, None, "지시선 못 찾음"
    paths.sort(key=lambda p: -p[0])
    # 중간에 갈라지는 선(벽·문틀 모서리로 이어지는 선)은 지시선이 아닌 것으로 보고 빼고, 끝이 깨끗한 선만 본다
    clean = [p for p in paths if not p[3] and p[0] >= h * 2]
    if not clean:
        if any(p[3] for p in paths):
            return None, paths[0][2], "지시선이 갈라짐"
        return None, paths[0][2], "지시선 못 찾음(글자 옆 짧은 선뿐)"
    best = clean[0]
    others = [p for p in clean[1:] if math.hypot(p[1][0] - best[1][0], p[1][1] - best[1][1]) * s > 300]
    if others:
        return None, best[2], "지시선이 갈라짐(글자에서 시작하는 선이 둘 이상)"
    return best[1], best[2], ""


def _long_pts(segs, Lmin):
    pts = []
    for q in segs:
        dx, dy = abs(q[2] - q[0]), abs(q[3] - q[1])
        L = math.hypot(dx, dy)
        if L >= Lmin and (dx < 1e-3 * L or dy < 1e-3 * L):
            pts.append((q[0], q[1]))
            pts.append((q[2], q[3]))
    return pts


def _shift(fa, fb, s, q_mm=20.0, Lmin_mm=1500.0, limit=2500, limit_b=6000):
    """두 도곽 위치 맞추기: 긴 수평·수직선 끝점 짝 투표 (0/90/180/270도 회전). 조사 pairlib.shift 와 같은 방법(넘파이로).
    반환 {'T': (cos, sin, dx, dy) fa→fb, 'votes', 'second', 'n'} 또는 None."""
    import numpy as np
    ap = _long_pts(fa.segments, Lmin_mm / s)
    bp = _long_pts(fb.segments, Lmin_mm / s)
    if len(ap) < 6 or len(bp) < 6:
        return None
    if len(ap) > limit:
        ap = ap[:: len(ap) // limit + 1]
    if len(bp) > limit_b:
        bp = bp[:: len(bp) // limit_b + 1]
    A = np.array(ap, dtype=float)
    B = np.array(bp, dtype=float)
    q = q_mm / s
    best = []
    for c, sn in ROTS:
        px = A[:, 0] * c - A[:, 1] * sn
        py = A[:, 0] * sn + A[:, 1] * c
        dx = np.rint((B[None, :, 0] - px[:, None]) / q).astype(np.int64).ravel()
        dy = np.rint((B[None, :, 1] - py[:, None]) / q).astype(np.int64).ravel()
        key = dx * 4000003 + dy
        u, n = np.unique(key, return_counts=True)
        top = np.argsort(-n)[:6]
        for k in top:
            kk = int(u[k])
            ddx = (kk + 2000001) // 4000003
            ddy = kk - ddx * 4000003
            best.append((int(n[k]), (c, sn), ddx * q, ddy * q))
    best.sort(key=lambda b: -b[0])
    top = best[0]
    sec = next((b for b in best[1:] if math.hypot(b[2] - top[2], b[3] - top[3]) * s > 200 or b[1] != top[1]), (0,))
    return {"T": (top[1][0], top[1][1], top[2], top[3]), "votes": top[0], "second": sec[0], "n": len(ap)}


def _landmarks(fa, fb, T, s, boiler=()):
    """변환 T 로 옮긴 fa 의 글자가 fb 의 같은 글자와 자리까지 맞는 곳 [(글자, (x, y) fa 좌표)]."""
    skip = re.compile(r"^[\d.,\-+=~xX*×±()/\s]+$")
    byb = defaultdict(list)
    for t in fb.texts:
        byb[t.text.strip()].append(t)
    tol = LANDMARK_TOL_MM / s
    out = []
    for t in fa.texts:
        k = t.text.strip()
        if len(k) < 2 or skip.match(k) or k in boiler or k not in byb:
            continue
        X, Y = _tf(T, t.cx, t.cy)
        if any(math.hypot(u.cx - X, u.cy - Y) <= tol for u in byb[k]):
            out.append((k, (t.cx, t.cy)))
    return out


def _line_regions(fa, fb, T, s, Lmin_mm=1500.0, tol_mm=30.0):
    """긴 수평·수직선 끝점을 표시 도곽 안 3×3 구역으로 나눠, 변환 T 로 옮긴 끝점의 절반 이상이 창호평면도 끝점과 맞는 구역의 중심 목록.
    (끝점 4개 이상인 구역만 본다)"""
    import numpy as np
    ap = _long_pts(fa.segments, Lmin_mm / s)
    bp = _long_pts(fb.segments, Lmin_mm / s)
    if len(ap) < 8 or len(bp) < 8:
        return []
    A = np.array(ap, dtype=float)
    B = np.array(bp, dtype=float)
    c, sn, dx, dy = T
    X = A[:, 0] * c - A[:, 1] * sn + dx
    Y = A[:, 0] * sn + A[:, 1] * c + dy
    x0, x1 = A[:, 0].min(), A[:, 0].max()
    y0, y1 = A[:, 1].min(), A[:, 1].max()
    gx = np.minimum(((A[:, 0] - x0) / max(x1 - x0, 1e-9) * 3).astype(int), 2)
    gy = np.minimum(((A[:, 1] - y0) / max(y1 - y0, 1e-9) * 3).astype(int), 2)
    tol = tol_mm / s
    out = []
    for i in range(3):
        for j in range(3):
            m = (gx == i) & (gy == j)
            n = int(m.sum())
            if n < 4:
                continue
            xs, ys = X[m], Y[m]
            if n > 400:
                xs, ys = xs[:: n // 400 + 1], ys[:: n // 400 + 1]
            ok = 0
            for k in range(0, len(xs), 200):
                d = np.hypot(B[None, :, 0] - xs[k:k + 200, None], B[None, :, 1] - ys[k:k + 200, None]).min(axis=1)
                ok += int((d <= tol).sum())
            if ok >= 0.5 * len(xs):
                out.append((f"선 묶음 {i + 1}-{j + 1}", (float(A[m, 0].mean()), float(A[m, 1].mean()))))
    return out


def _align(ctx, fa, fb):
    """fa(표시 도곽) → fb(창호평면도) 변환. 채택: 1등 표 ≥ 2등 × 1.15 이고, 서로 3m 이상 떨어진 공통 표식(같은 글자) 두 곳 이상이 맞을 때.
    반환 (T 또는 None, 설명)."""
    key = ("align", id(fa), id(fb))
    if key in ctx._off_cache:
        return ctx._off_cache[key]
    if fa is fb:
        res = ((1, 0, 0.0, 0.0), "같은 도곽")
    else:
        sa = ctx.info[id(fa)]["s"] if id(fa) in ctx.info else _scale(fa)[0]
        sb = ctx.info[id(fb)]["s"] if id(fb) in ctx.info else _scale(fb)[0]
        if abs(sa - sb) > 1e-6:
            res = (None, f"축척 다름({sa:g}/{sb:g})")
        else:
            try:
                sh = _shift(fa, fb, sa)
            except Exception as ex:
                sh = None
                why = f"위치 맞추기 실패({ex})"
            if sh is None:
                res = (None, locals().get("why", "위치 맞추기에 쓸 긴 선이 모자람"))
            else:
                v, v2 = sh["votes"], sh["second"]
                lm = _landmarks(fa, fb, sh["T"], sa, ctx.boiler)
                nt = len(lm)
                lm = lm + _line_regions(fa, fb, sh["T"], sa)
                far = 0.0
                for i in range(len(lm)):
                    for j in range(i + 1, len(lm)):
                        far = max(far, math.hypot(lm[i][1][0] - lm[j][1][0], lm[i][1][1] - lm[j][1][1]) * sa)
                desc = (f"위치 맞추기 표 {v}/{v2}, 공통 표식: 같은 글자 {nt}곳" + (f"({', '.join(sorted({k for k, _ in lm[:nt]})[:4])})" if nt else "")
                        + f", 맞는 선 묶음 {len(lm) - nt}구역")
                if v2 and v < SHIFT_RATIO * v2:
                    res = (None, desc + " — 1등 표가 2등의 1.15배 미만")
                elif len(lm) < 2 or far < LANDMARK_APART_MM:
                    res = (None, desc + " — 서로 3m 이상 떨어진 공통 표식 두 곳으로 검산 안 됨")
                else:
                    res = (sh["T"], desc)
    ctx._off_cache[key] = res
    return res


def _floor_key(title):
    fl = tuple(floors_from_title(title or ""))
    if fl:
        return fl
    m = re.match(r"\s*((?:지하|지상)?\s*\d*\s*층)", re.sub(r"\s", "", title or ""))
    return (m.group(1),) if m and m.group(1) not in ("층",) else ()


def _plan_targets(ctx, f, all_frames):
    """표시 도곽 f 의 문 부호를 찾을 창호평면도 후보 [(도곽, [(부호, x, y)])]. f 자신이 창호평면도면 자신만."""
    from ..schedule2 import find_tags
    for pf, pfl, tg in ctx.plan_frames:
        if pf is f:
            return [(pf, [(t[0], (t[3].cx + t[4].cx) / 2, (t[3].cy + t[4].cy) / 2) for t in tg])]
    key = _floor_key(getattr(f, "title", ""))
    if not key:
        return []
    out = [(pf, [(t[0], (t[3].cx + t[4].cx) / 2, (t[3].cy + t[4].cy) / 2) for t in tg]) for pf, pfl, tg in ctx.plan_frames
           if _floor_key(getattr(pf, "title", "")) == key]
    if out:
        return out
    try:
        from ..frames import classify
    except Exception:
        classify = None
    for g in all_frames:
        if g is f or _floor_key(getattr(g, "title", "")) != key:
            continue
        t_ = re.sub(r"\s", "", getattr(g, "title", "") or "")
        if not (re.search(r"창호.*(평면|부호|안내)|부호도", t_) or (classify is not None and classify(g) == "tagplan")):
            continue
        tg = find_tags(g, probe=True)
        if tg:
            out.append((g, [(t[0], (t[3].cx + t[4].cx) / 2, (t[3].cy + t[4].cy) / 2) for t in tg]))
    return out[:3]


def _door_no_tags(pf, sc_doors):
    """R현장식: 창호평면도 안의 문 번호 글자(문일람표에 있는 번호) [(번호, x, y)]."""
    if not sc_doors:
        return []
    return [(re.sub(r"\s", "", t.text), t.cx, t.cy) for t in pf.texts if re.sub(r"\s", "", t.text) in sc_doors]


def _judge(cands, s):
    """cands: [(거리 도면단위, 부호)] 가까운 순. 반환 (판정, 부호 또는 None, 근거)."""
    if not cands or cands[0][0] * s > MARK_FAR_MM:
        return "못 찾음", None, f"옮긴 자리 {MARK_FAR_MM / 1000:g}m 안에 문 부호 없음"
    d1, c1 = cands[0][0] * s, cands[0][1]
    d2, c2 = (cands[1][0] * s, cands[1][1]) if len(cands) > 1 else (None, None)
    why = f"가장 가까운 {c1} {d1:,.0f}mm" + (f", 다음 {c2} {d2:,.0f}mm" if d2 is not None else ", 다음 부호 없음")
    if d1 <= MARK_D1_MM and (d2 is None or d2 >= max(2 * d1, d1 + MARK_SEP_MM)):
        typ = re.split(r"[-\s]", c1)[0]
        if WINDOW_TYPES.match(typ):
            return "확신 못 함", None, why + " — 가장 가까운 부호가 창 부호"
        return "확정", c1, why
    return "확신 못 함", None, why + (f" — 확정 조건(d1 ≤ {MARK_D1_MM:,.0f}, d2 ≥ max(2·d1, d1+{MARK_SEP_MM:,.0f})) 안 맞음")


def _frame_txt(it):
    if it is None:
        return ""
    for a in ("frame", "spec_text", "hardware", "name", "glass"):
        m = FRAME_TXT.search(getattr(it, a, "") or "")
        if m:
            return m.group(0).strip()
    return ""


# v30: 일람표 문틀 규격 글자 → 한쪽 문틀 두께 (회사 기준 5-2, 2026-11-28 사용자 확인: '45x100', '45*150', '45X150~260' 의 앞 숫자)
# 치수 하나: 앞 숫자 2~3자리 × 뒤 숫자 2~3자리(4자리 문 크기 '900X2100' 은 아님), 뒤에 '~260' 범위, 'X1.6'·'XTHK1.6'·'x1.2T' 판 두께 꼬리, 'MM'
FT_DIM = re.compile(r"(?<![\d.])(\d{2,3})\s*[X×*x]\s*(\d{2,3})(?!\d)(?:\s*[~∼]\s*\d{2,4})?"
                    r"(?:\s*[X×*x]\s*(?:THK\.?\s*)?\d+(?:\.\d+)?\s*T?)?(?:\s*MM)?", re.I)
FT_LABEL = r"(?:문\s*틀|DOOR\s*FRAME|FRAME|프레임|후레임)"
FT_BEFORE = re.compile(FT_LABEL + r"\s*[:：]?\s*$", re.I)                         # 치수 바로 앞이 문틀 낱말
FT_NOT_BEFORE = re.compile(r"(?:문\s*선|유리|GLASS|문\s*짝|판\s*넬|PANEL|손잡이|HANDLE|THK|두께|창\s*틀|창\s*호)\s*[:：.]?\s*$", re.I)
FT_AFTER = re.compile(r"^[^0-9:：]{0,20}?" + FT_LABEL + r"(?!\s*[:：]?\s*\d)", re.I)  # 치수 뒤 20자 안에 문틀 낱말(그 낱말 뒤에 다른 치수가 붙지 않음)
FT_MIN, FT_MAX = 20, 80


FT_ROW_LABEL = re.compile(r"^(후레임|프레임|FRAME|문틀)$", re.I)
_FT_ROW_CACHE = {}
_FT_PEERS = []          # divider_rows 가 채우는 일람표 항목 전체 (같은 일람표 장의 다른 부호 위치를 알기 위해)


def _frame_row_cell(it, peers):
    """schedule2 그림 일람표: 표 왼쪽의 '후 레 임'(프레임) 행 이름 → 그 행(위아래 가로 괘선 사이) × 이 부호 칸(세로 괘선 사이) 안의 글.
    '부속 철물' 행을 읽는 schedule2._hw_row 와 같은 방법(행 이름만 다름). 반환 (글 또는 None, 상태). None = 프레임 행을 확인하지 못함."""
    sheet, tb = getattr(it, "region_sheet", None), getattr(it, "tag_box", None)
    if sheet is None or not tb or getattr(it, "layout", "") in ("table", "doorlist"):
        return None, "프레임 행 없음"
    try:
        from types import SimpleNamespace
        from ..schedule2 import _hw_row
        from ..cells import Lines
    except Exception as ex:                                     # pragma: no cover
        return None, f"프레임 행 읽기 실패({ex})"
    same = [p for p in peers if getattr(p, "region_sheet", None) is sheet and getattr(p, "tag_box", None)]
    h = (tb[3] - tb[1]) / 2.0 if (tb[3] - tb[1]) > 0 else 1.0
    try:
        h = statistics.median([(p.tag_box[3] - p.tag_box[1]) / 2.0 for p in same if p.tag_box[3] > p.tag_box[1]]) or h
    except statistics.StatisticsError:
        pass
    key = id(sheet)
    if key not in _FT_ROW_CACHE:
        min_x0 = min([p.tag_box[0] for p in same] or [tb[0]])
        lines = Lines(sheet.segments, tol=h * 0.15) if getattr(sheet, "segments", None) else None
        labels = [t for t in sheet.texts if t.angle == 0 and FT_ROW_LABEL.match(re.sub(r"\s", "", t.text))
                  and lines is not None and t.x1 <= min_x0 + lines.tol]
        _FT_ROW_CACHE[key] = (sheet, lines, labels)
    _, lines, labels = _FT_ROW_CACHE[key]
    if lines is None or not labels:
        return None, "표 왼쪽에 '후레임/프레임' 행 이름 없음"
    tt = SimpleNamespace(cx=(tb[0] + tb[2]) / 2.0, cy=tb[3] - h / 2.0)
    nxt = [p.tag_box[3] - h / 2.0 for p in same if p.tag_box[3] - h / 2.0 > tt.cy + h * 2]
    y_next = min(nxt) if nxt else float("inf")
    return _hw_row(lines, sheet, (None, None, None, tt), labels, y_next, h)


def _title_cell(it, peers):
    """schedule2 그림 일람표: 부호 글자와 같은 줄 오른쪽(다음 부호 전까지)에 적힌 명칭 글 (예: '스텐레스 스틸 자동 미닫이문 (행거도어)').
    schedule2 항목은 name 이 비어 있어 미닫이·자동문 충돌을 보려면 이 글이 필요하다. 못 찾으면 ''."""
    sheet, tb = getattr(it, "region_sheet", None), getattr(it, "tag_box", None)
    if sheet is None or not tb or getattr(it, "layout", "") in ("table", "doorlist"):
        return ""
    h = max((tb[3] - tb[1]) / 2.0, 1e-9)
    same = [p.tag_box for p in peers if getattr(p, "region_sheet", None) is sheet and getattr(p, "tag_box", None)]
    row = sorted(b[0] for b in same if abs((b[1] + b[3]) / 2 - (tb[1] + tb[3]) / 2) <= h * 2 and b[0] > tb[2] + h)
    xs = sorted({round(b[0]) for b in same})
    pitch = statistics.median([b - a for a, b in zip(xs, xs[1:]) if b - a > h * 5] or [h * 40])
    right = row[0] if row else tb[0] + pitch
    got = sorted([t for t in sheet.texts if t.angle == 0 and tb[1] - h * 0.5 <= t.cy <= tb[3] + h * 0.5 and tb[2] < t.x0 < right],
                 key=lambda t: t.x0)
    return " ".join(t.text.strip() for t in got)


def _frame_row_text(it, peers=()):
    """그 문의 '프레임' 행에서 온 글이 확인되는 것만.
    schedule.py(행 이름 '프레임' 으로 읽은 칸)는 it.frame 이 프레임 행 글이다.
    schedule2 는 frame 이 비어 있고 run.py 가 넓은 사양 글(spec_text)을 frame 에 복사해 넣는다 → 그 글은 프레임 행인지 가릴 수 없으므로
    표 왼쪽 '후 레 임' 행 이름과 괘선으로 그 칸을 다시 읽어(_frame_row_cell) 찾은 것만 프레임 행 글로 쓴다."""
    fr = (getattr(it, "frame", "") or "").strip()
    sp = (getattr(it, "spec_text", "") or "").strip()
    if fr and not (sp and fr == sp):
        return fr
    if not hasattr(it, "_ft_row"):
        try:
            it._ft_row = _frame_row_cell(it, peers or [it])
        except Exception as ex:
            it._ft_row = (None, f"프레임 행 읽기 실패({ex})")
    return it._ft_row[0] or ""


def _frame_cands(it):
    """일람표 항목 하나에서 문틀 규격 후보 [(앞 숫자, 원문, 출처)]. 낱말이 붙은 것(앞·뒤)과, 프레임 행이 확인된 칸의 낱말 없는 치수만."""
    out = []
    if it is None:
        return out
    row = _frame_row_text(it, _FT_PEERS)
    fields = [("프레임 행", row, True)] if row else []
    for a, nm in (("spec_text", "사양 글"), ("hardware", "철물 글"), ("glass", "유리/마감 글"), ("name", "명칭"), ("frame", "프레임 칸")):
        t = getattr(it, a, "") or ""
        if not t or (a == "frame" and (row or t.strip() == (getattr(it, "spec_text", "") or "").strip())):
            continue
        fields.append((nm, t, False))
    seen = set()
    for nm, t, rowok in fields:
        if out and not rowok:
            break                   # 프레임 행 칸에서 읽었으면 넓은 사양 글(옆 부호 칸 글이 섞일 수 있음)은 보지 않는다
        for m in FT_DIM.finditer(t):
            pre, post = t[max(0, m.start() - 14):m.start()], t[m.end():m.end() + 30]
            if FT_NOT_BEFORE.search(pre):
                continue
            ok = bool(FT_BEFORE.search(pre)) or bool(FT_AFTER.match(post)) or rowok
            if not ok:
                continue
            lab = FT_BEFORE.search(pre)
            raw = ((lab.group(0) if lab else "") + m.group(0)).strip()
            aft = FT_AFTER.match(post)
            if aft and not lab:
                raw = (m.group(0) + aft.group(0)).strip()
            k = (int(m.group(1)), re.sub(r"\s", "", raw.upper()))
            if k in seen:
                continue
            seen.add(k)
            out.append((int(m.group(1)), raw, nm))
    return out


def _frame_pick(its):
    """같은 부호의 일람표 항목들 → (두께 또는 None, 근거, 못 낸 이유 또는 '', 원문 목록)."""
    cands = []
    for it in its:
        cands += _frame_cands(it)
    if not cands:
        st = "; ".join(sorted({(f"프레임 행 칸 '{it._ft_row[0]}'" if it._ft_row[0] else f"프레임 행 {it._ft_row[1]}")
                               for it in its if getattr(it, "_ft_row", None)}))
        return None, "", "문틀 두께 못 읽음(일람표 그 칸에 문틀 규격 글자 없음" + (f"; {st}" if st else "") + ")", []
    raws = [f"'{r}'({src})" for _, r, src in cands]
    bad = [c for c in cands if not (FT_MIN <= c[0] <= FT_MAX)]
    good = sorted({c[0] for c in cands if FT_MIN <= c[0] <= FT_MAX})
    if bad:
        return None, "", f"문틀 글자 이상값(앞 숫자가 {FT_MIN}~{FT_MAX}mm 밖: " + ", ".join(f"'{r}'" for _, r, _ in bad) + ")", raws
    if len(good) > 1:
        return None, "", "문틀 글자 여럿의 앞 숫자가 서로 다름: " + ", ".join(raws), raws
    one = [c for c in cands if c[0] == good[0]]
    return good[0], "일람표 문틀 글자 " + ", ".join(f"'{r}'" for _, r, _ in one) + f"({one[0][2]})", "", raws


OTHER_HINGE = re.compile(r"피봇|피벗|PIVOT|정첩|경첩|BUTT|힌지|HINGE", re.I)


def _same_code_conflict(its):
    """같은 부호의 일람표 항목이 여럿이고 폭이나 문틀 앞 숫자가 서로 다르면 그 설명(아니면 '')."""
    if len(its) < 2:
        return ""
    ws = sorted({it.width for it in its if it.width})
    fts = sorted({c[0] for it in its for c in _frame_cands(it)})
    if len(ws) > 1 or len(fts) > 1:
        return (f"같은 부호의 일람표 항목 {len(its)}개가 서로 다름(" + (f"폭 {'/'.join(_fmt(w) for w in ws)}" if len(ws) > 1 else "")
                + (", " if len(ws) > 1 and len(fts) > 1 else "") + (f"문틀 앞 숫자 {'/'.join(str(x) for x in fts)}" if len(fts) > 1 else "")
                + "; " + ", ".join(getattr(it, "sheet", "") or "?" for it in its) + ")")
    return ""


def _door_info(code, by_code, hwmap, sc_doors, by_codes=None, HL=307):
    """확정된 문의 일람표 정보와 재료분리대 길이 (v30).
    반환 dict: 부호, 폭(일람표), 힌지(개수·근거·종류 fhk), 방화, 문틀 두께(ft, ftsrc — 나중에 평면도에서 잰 값이 들어오면 ft_plan 으로 대조),
    길이(L mm 또는 None), 줄(line: 'fh' 플로어힌지 문 / 'chk' 확인 필요 / None 길이 못 냄), 산식(expr), 못 낸 이유(why).
    fhk: 'n' 플로어힌지 개수 확인 / 'n?' 플로어힌지 있음·개수 미상 / 'set?' SET 미판독 / 'none_row' 부속 철물 행에 표기 없음 /
         'none_set' 하드웨어 일람표 SET 에 없음 / 'other' 다른 힌지만 / 'unk' 프로그램이 읽은 글자에 표기 없음(못 가림) / 'slide' 미닫이·자동문 충돌"""
    by_codes = by_codes or {}
    d = {"code": code, "w": None, "wsrc": "", "fh": None, "fhsrc": "", "fhk": None, "fire": False, "frame": "", "whole": False, "ref": "",
         "ft": None, "ftsrc": "", "ftwhy": "", "ft_plan": None, "multi": "", "L": None, "line": None, "expr": "", "why": ""}
    fit = None                      # 문틀 글자를 읽을 일람표 항목
    if sc_doors and code in sc_doors:
        r = sc_doors[code]
        d.update(w=r["w"], wsrc=r["wsrc"], fire=r["fire"], whole=r["whole"], ref=r["ref"])
        d["fh"], d["fhsrc"] = r["fc"], (r["fsrc"] if r["fc"] is not None else f"SET 미판독({r['fsrc']})")
        d["fhk"] = "set?" if r["fc"] is None else ("n" if r["fc"] > 0 else "none_set")
        if r["fc"] == 0:
            d["fhsrc"] = r["fsrc"] + " → FLOOR CLOSER 없음"
        fit = r["ref"] or None
        it = by_code.get(r["ref"]) if r["ref"] else None
        if it is not None and r["fc"] and SLIDE_RE.search(" ".join(x for x in (it.name, _hw_text(it)[0]) if x)):
            d["fhk"] = "slide"
        if r["note"]:
            d["note"] = r["note"]
    else:
        it = by_code.get(code)
        if it is not None:
            fit = code
            d["w"] = it.width
            d["wsrc"] = "일람표 폭"
            d["fire"] = _is_fire(it)
            d["whole"] = bool(it.type) and not DOOR_TYPES.match(it.type or "")
            hwtxt, extra = _hw_text(it)
            if FH_RE.search(hwtxt):
                d["fh"], d["fhsrc"] = _hinge_count(it)
                d["fhk"] = "n" if d["fh"] else "n?"
                if d["fh"] is None:
                    d["fhsrc"] = "플로어힌지 있음, " + d["fhsrc"]
                try:
                    ttl = it.name or _title_cell(it, _FT_PEERS)
                except Exception:
                    ttl = it.name or ""
                sm = SLIDE_RE.search(" ".join(x for x in (ttl, hwtxt) if x))
                if sm:
                    d["fhk"] = "slide"
                    d["fhsrc"] += f"; 일람표 명칭 '{ttl.strip()[:40]}'"
            elif code in hwmap:
                sno, n, why = hwmap[code]
                d["fh"], d["fhsrc"] = n, f"하드웨어 일람표 SET {'/'.join(sno)} FLOOR HINGE {n}개"
                d["fhk"] = "n" if n else "none_set"
            else:
                d["fh"] = 0
                if OTHER_HINGE.search((it.hw_row if getattr(it, "hw_row", None) is not None else getattr(it, "hardware", "")) or ""):
                    d["fhk"], d["fhsrc"] = "other", "일람표 철물에 다른 힌지만 있음(플로어힌지·방화문 아님)"
                elif getattr(it, "hw_row", None) is not None:
                    d["fhk"], d["fhsrc"] = "none_row", "일람표 '부속 철물' 행에 플로어힌지 표기 없음"
                else:
                    d["fhk"], d["fhsrc"] = "unk", "플로어힌지 여부 못 가림(프로그램이 읽은 일람표 글자에 플로어힌지 표기 없음, '부속 철물' 행은 따로 못 읽음" + extra + ")"
        else:
            d["wsrc"] = "일람표에 없는 부호"
    its = list(by_codes.get(fit, [])) if fit else []
    if fit and not its and by_code.get(fit) is not None:
        its = [by_code[fit]]
    if its:
        d["ft"], d["ftsrc"], d["ftwhy"], raws = _frame_pick(its)
        d["frame"] = ", ".join(raws)
        d["multi"] = _same_code_conflict(its)
    else:
        d["ftwhy"] = "문틀 두께 못 읽음(" + ("참조 부호 없음" if sc_doors and code in sc_doors else "일람표 항목 없음") + ")"
    _door_len(d, HL)
    return d


def _door_len(d, HL):
    """d 에 L·line·expr·why 를 채운다. 길이 = 일람표 폭 − 문틀×2 − 플로어힌지 길이×힌지 수 (회사 기준 5-2)."""
    why = []
    if d["fire"]:
        why.append("방화문(재료분리대 넣지 않음, 회사 기준 5-2)")
    if d["multi"]:
        why.append(d["multi"])
    if d["w"] is None:
        why.append(f"일람표 폭 못 읽음({d['wsrc'] or '-'})")
    if d["whole"]:
        why.append("일람표 폭이 고정창 포함 전체 폭으로 보임(문짝 폭 미확인)")
    if d["ft"] is None:
        why.append(d["ftwhy"] or "문틀 두께 못 읽음")
    k = d["fhk"]
    if k == "n?":
        why.append(f"플로어힌지는 있으나 개수 미상({d['fhsrc']})")
    elif k == "set?":
        why.append(f"하드웨어 SET 미판독({d['fhsrc']})")
    elif k == "slide":
        why.append(f"미닫이·자동문인데 플로어힌지 표기(일람표 충돌, {d['fhsrc']})")
    elif k is None:
        why.append("플로어힌지 여부 못 가림(일람표 항목 없음)")
    if not why:
        nh = d["fh"] if k == "n" else 0
        v = d["w"] - 2 * d["ft"] - HL * nh
        expr = f"{_fmt(d['w'])} − {d['ft']}×2(근거: {d['ftsrc']})" + (f" − {HL}×{nh}(근거: {d['fhsrc']})" if nh else "") + f" = {_fmt(v)}"
        if v <= 0:
            why.append(f"계산값 0 이하({expr})")
        else:
            d["L"], d["expr"] = v, expr
            if nh:
                d["line"] = "fh"
            else:
                d["line"] = "chk"
                d["expr"] += f" [확인 필요: 힌지를 빼지 않고 문틀 안쪽 폭 그대로 — {d['fhsrc']}]"
            if d["ft_plan"] is not None and d["ft_plan"] != d["ft"]:
                d["expr"] += f" [문틀 두께 불일치: 평면도 {d['ft_plan']} / 일람표 글자 {d['ft']}]"
    d["why"] = "; ".join(why)
    return d


def _door_text(d):
    w = f"폭 {_fmt(d['w'])}({d['wsrc']})" if d["w"] else f"폭 못 읽음({d['wsrc'] or '-'})"
    fh = (f"플로어힌지 {d['fh']}개({d['fhsrc']})" if d["fh"] else
          (f"플로어힌지 없음({d['fhsrc']})" if d["fh"] == 0 else f"플로어힌지 개수 미상({d['fhsrc'] or '-'})"))
    head = f"{d['code']}" + (f"(참조 {d['ref']})" if d.get("ref") else "")
    if d.get("L") is not None:
        return f"{head} {d['expr']}" + (", 방화문" if d["fire"] else "")
    return (f"{head} {w}, {fh}" + (", 방화문" if d["fire"] else "")
            + (f", 문틀 글자 {d['frame']}" if d["frame"] else "") + f" [길이 미산출: {d['why']}]")


def _match_marks(ctx, all_frames, marks, by_code, hwmap, sc_doors, by_codes=None, HL=307):
    """표시 [(도곽, 글자, 종류)] → 문 짝짓기. 반환 [rec] (rec: f, t, kind, pt, path, status, code, why, target, mapped, dup_of, info)."""
    recs = []
    for f, t, kind in marks:
        s = ctx.info[id(f)]["s"] if id(f) in ctx.info else 1.0
        rec = {"f": f, "t": t, "kind": kind, "pt": None, "path": None, "status": None, "code": None, "why": "", "target": None,
               "mapped": None, "dup_of": None, "info": None, "s": s, "overlap": None}
        if t.text.strip() == "재":
            rec["pt"] = (t.cx, t.cy)
        else:
            bx = _label_box(f, t)
            tip, path, why = _follow_leader(_grid_of(ctx, f), bx, s, _others(f, bx))
            rec["path"] = path
            if tip is None:
                rec.update(status="못 찾음", why=why)
                recs.append(rec)
                continue
            rec["pt"] = tip
        targets = _plan_targets(ctx, f, all_frames)
        if not targets:
            rec.update(status="문 대응 못 함", why="같은 층 창호평면도를 못 찾음")
            recs.append(rec)
            continue
        got, whys = None, []
        for pf, tg in targets:
            T, desc = _align(ctx, f, pf)
            if T is None:
                whys.append(f"{_ftitle(pf)}: {desc}")
                continue
            nums = _door_no_tags(pf, sc_doors)
            pts = nums if len(nums) >= 3 else tg
            got = (pf, T, pts, desc + (", 문 번호로 짝지음" if pts is nums else ""))
            break
        if got is None:
            rec.update(status="문 대응 못 함", why="위치 맞추기 안 됨: " + "; ".join(whys))
            recs.append(rec)
            continue
        pf, T, pts, desc = got
        X, Y = _tf(T, *rec["pt"])
        cands = sorted(((math.hypot(x - X, y - Y), c) for c, x, y in pts), key=lambda a: a[0])
        st, code, why = _judge(cands[:4], s)
        rec.update(target=pf, mapped=(X, Y), status=st, code=code, why=why + f" ({_ftitle(pf)}로 옮김: {desc})")
        if code:
            rec["info"] = _door_info(code, by_code, hwmap, sc_doors, by_codes, HL)
        recs.append(rec)
    # 겹친 도곽: 같은 창호평면도로 옮긴 자리가 300mm 안 — 둘 다 같은 부호로 확정일 때만 같은 문으로 한 번만 센다
    for i, r in enumerate(recs):
        if r["mapped"] is None:
            continue
        for q in recs[:i]:
            if q["mapped"] is None or q["target"] is not r["target"] or q["f"] is r["f"] or q["dup_of"] is not None:
                continue
            if math.hypot(q["mapped"][0] - r["mapped"][0], q["mapped"][1] - r["mapped"][1]) * r["s"] <= MARK_DUP_MM:
                if r["status"] == "확정" and q["status"] == "확정" and r["code"] == q["code"]:
                    r["dup_of"] = q
                else:
                    r["overlap"] = q
                break
    return recs


def _mark_label(r):
    f = r["f"]
    return f"{_ftitle(f)} '{r['t'].text.strip()[:20]}'"


def _divider_marks_rows(ctx, all_frames, per, by_code, hwmap, sc_doors, v26_head, v26_ev, by_codes=None, HL=307, has_rects=False):
    """글자·기호 재료분리대 표시의 문 짝짓기 줄 (v27). per: [(f, d)] (d = _div_texts 결과).
    v30: 확정 문은 일람표 폭 − 문틀 글자 앞 숫자×2 − 플로어힌지 길이×힌지 수로 길이를 낸다(_door_info). 못 내면 이유를 남긴다.
    반환 (rows, mat_notes{재질: 근거 글}, fire_notes[글], spots)."""
    marks = []
    for f, d in per:
        for t in d["pointer"]:
            marks.append((f, t, None))
        for t in d["symbol"]:
            marks.append((f, t, None))
        for m, lst in d["mat"].items():
            for t in lst:
                marks.append((f, t, m))
    recs = _match_marks(ctx, all_frames, marks, by_code, hwmap, sc_doors, by_codes, HL)
    spots, rows, mat_notes, fire_notes = [], [], defaultdict(list), []
    conf = [r for r in recs if r["kind"] is None and r["status"] == "확정" and r["dup_of"] is None and not r["info"]["fire"]]
    fire = [r for r in recs if r["status"] == "확정" and r["dup_of"] is None and r["info"]["fire"]]
    unsure = [r for r in recs if r["kind"] is None and r["status"] != "확정" and r["dup_of"] is None]
    dups = [r for r in recs if r["dup_of"] is not None]
    metal = [r for r in recs if r["kind"] is None]
    n_doors = len([r for r in metal if r["dup_of"] is None])
    head = (f"표시 {len(metal)}회(도곽별 합), 같은 문을 두 도곽에서 가리킨 것 {sum(1 for r in dups if r['kind'] is None)}회는 한 번만 → 문 기준 {n_doors}: "
            f"확정 {len([r for r in metal if r['status'] == '확정' and r['dup_of'] is None])}(그중 방화문 {len([r for r in fire if r['kind'] is None])}은 방화문 줄로), "
            + ", ".join(f"{k} {v}" for k, v in sorted(Counter(r["status"] for r in metal if r["status"] != "확정" and r["dup_of"] is None).items()))
            + ". 확정 조건: 같은 층 창호평면도와 위치 맞추기(긴 선 끝점 투표 1등 ≥ 2등×1.15, 떨어진 공통 글자 두 곳 검산) 뒤, 옮긴 자리에서 가장 가까운 부호 ≤ 1,000mm 이고 "
            "다음 부호(같은 부호 포함)가 max(2배, +700mm) 이상 떨어짐")
    def nfl(r):
        fl = ctx.info[id(r["f"])]["fl"] if id(r["f"]) in ctx.info else ()
        return len(fl) if len(fl) > 1 else 1
    got_fh = [r for r in conf if r["info"]["line"] == "fh"]
    got_chk = [r for r in conf if r["info"]["line"] == "chk"]
    blank = [r for r in conf if r["info"]["line"] is None]
    dbl = (" 이 현장은 재료분리대 레이어 사각형도 있어 같은 문을 두 번 셀 수 있으므로 합계(수량)에는 넣지 않음(확인 필요)." if has_rects else "")
    djm = DIV_JARYO
    firm = bool(djm and djm.get("표시된문_수량", True) and not has_rects)          # v67: 표시가 있는 문(방화문 제외)은 수량
    no_fh = [r for r in got_chk if firm and r["info"].get("fhk") in ("none_set", "none_row", "other")]   # 힌지 없음이 확인된 문
    got_chk = [r for r in got_chk if not any(r is x for x in no_fh)]
    for lst, name, spec in ((got_fh, "재료분리대 (플로어힌지 문, 도면 표시)" if firm else "재료분리대 (플로어힌지 문, 글자·기호 표시)", "일람표 폭−문틀×2−플로어힌지"),
                            (no_fh, "재료분리대 (표시된 문, 힌지 없음)", "일람표 폭−문틀×2(힌지 안 뺌)"),
                            (got_chk, "재료분리대 (확인 필요, 글자·기호 표시)", "일람표 폭−문틀×2(힌지 안 뺌)")):
        if not lst:
            continue
        grp = defaultdict(int)
        for r in lst:
            grp[(r["code"], r["info"]["L"], _door_text(r["info"]))] += nfl(r)
        tot = sum(r["info"]["L"] * nfl(r) for r in lst)
        ev = [f"{t} ×{n}" for (c, L, t), n in sorted(grp.items())]
        flm = [f"{_mark_label(r)} ×{nfl(r)}층" for r in lst if nfl(r) > 1]
        rows.append({"구분": "재료분리대", "항목": name + (" (레이어와 겹칠 수 있음, 확인 필요)" if has_rects and "확인 필요" not in name else ""),
                     "규격": spec, "단위": "M", "수량": None if has_rects else _m(tot),
                     "근거": (f"자료 추정 기준(근거: {djm.get('근거')}) / 문 종류로 가르지 않고 도면 표시가 있는 문(방화문 제외) / "
                              if firm and lst is not got_chk else "")
                             + "문마다(같은 문 묶음): " + "; ".join(ev)
                             + (f". 여러 층 도곽이라 층수만큼 곱한 표시: {', '.join(flm)}" if flm else "")
                             + f". 힌지 하나당 {HL}mm(rules.json 재료분리대, 임시값). 문틀 두께는 그 문 일람표 칸의 문틀 규격 글자 앞 숫자(회사 기준 5-2, 2026-11-28)." + dbl
                             + " 표시 위치: " + "; ".join(_mark_label(r) for r in lst)})
    if blank:
        byc = Counter(r["code"] for r in blank)
        ev = [f"{_mark_label(r)} → {_door_text(r['info'])}" for r in blank]
        rows.append({"구분": "재료분리대", "항목": "재료분리대 표시 — 문 확정(길이 미산출, 확인 필요)", "규격": "글자·기호 → 문 부호", "단위": "M",
                     "수량": None,
                     "근거": "부호별: " + ", ".join(f"{c} ×{n}" for c, n in sorted(byc.items())) + ". 문마다: " + "; ".join(ev)})
    if rows:
        rows[0]["근거"] = head + ". " + rows[0]["근거"]
    if unsure:
        ev = []
        for r in unsure:
            ev.append(f"{_mark_label(r)}: {r['status']} — {r['why']}" + (f" (겹침 가능: {_mark_label(r['overlap'])} 와 같은 자리)" if r["overlap"] else ""))
        rows.append({"구분": "재료분리대", "항목": "재료분리대 표시 — 문 확신 못 함·못 찾음(확인 필요)", "규격": "글자·기호", "단위": "M", "수량": None,
                     "근거": (head + ". " if not conf else "") + "; ".join(ev)})
    if rows:
        rows[-1]["근거"] += f" / v26 표시 횟수: {v26_head}: " + "; ".join(v26_ev)
    for r in fire:
        fire_notes.append(f"{_mark_label(r)} → {_door_text(r['info'])}")
    for r in recs:
        if r["kind"] is not None and r["dup_of"] is None:
            if r["status"] == "확정" and not r["info"]["fire"]:
                mat_notes[r["kind"]].append(f"{_mark_label(r)} → 확정 {_door_text(r['info'])}")
            elif r["status"] != "확정":
                mat_notes[r["kind"]].append(f"{_mark_label(r)} → {r['status']} ({r['why']})")
    for r in recs:
        if r["dup_of"] is not None or r["pt"] is None and r["status"] is None:
            continue
        f = r["f"]
        x, y = r["pt"] if r["pt"] is not None else (r["t"].cx, r["t"].cy)
        mat = f"{r['kind']} " if r["kind"] else ""
        if r["status"] == "확정":
            dd = r["info"]
            if dd["fire"]:
                kind = f"{mat}재료분리대 방화문 표시(세지 않음)"
                lab = f"{dd['code']} 폭 {_fmt(dd['w']) if dd['w'] else '?'} 방화문"
            elif dd["line"] is None:
                kind = f"{mat}재료분리대 문 확정(길이 미산출)"
                lab = f"{dd['code']} 폭 {_fmt(dd['w']) if dd['w'] else '?'} " + ("문틀 미확인" if dd["ft"] is None else "길이 미산출")
            elif r["kind"] is None and dd["line"] == "fh" and not has_rects:
                kind = "재료분리대 문 확정(길이 산출)"          # 산식만 보여 준다(확인 필요 아님)
                lab = f"{dd['code']} {_fmt(dd['L'])}"
            else:
                kind = f"{mat}재료분리대 문 확정(길이 산출, 확인 필요)"
                lab = f"{dd['code']} {_fmt(dd['L'])} 확인"
            content = _door_text(dd)
        else:
            kind = f"{mat}재료분리대 {r['status']}"
            content = r["why"]
            lab = f"재료분리대 {r['status']}"
        if r["overlap"] is not None:
            content += f" (겹침 가능: {_mark_label(r['overlap'])})"
        spots.append(_spot(kind, f, x, y, f"'{r['t'].text.strip()[:30]}' {content}", r["status"], lab,
                           {"_path": r["path"] if r["pt"] is not None else None}))
    return rows, mat_notes, fire_notes, spots


def divider_rows(frames, plan_counts, items, rules):
    """재료분리대 줄. [{구분, 항목, 규격, 단위, 수량, 근거}]"""
    global DIV_JARYO
    DIV_JARYO = _div_jaryo(rules)
    R = (rules or {}).get("재료분리대", {}) or {}
    HL = R.get("플로어힌지_길이_mm", 307)
    plan_frames = getattr(plan_counts, "plan_frames", []) or []
    ctx = _Ctx(frames, plan_frames)
    rows = []
    LAST_SPOTS["재료분리대"] = spots = []
    by_code = {it.code: it for it in items}
    _FT_PEERS[:] = list(items)
    _FT_ROW_CACHE.clear()
    kept, dups, nofloor = ctx.pick("dv_rect")
    hwmap, hwnote, door_w = ({}, "", {})
    try:
        hardware_floor_hinges.door_w = {}
        hwmap, hwnote = hardware_floor_hinges(frames, list(by_code))
        door_w = getattr(hardware_floor_hinges, "door_w", {}) or {}
    except Exception as ex:
        hwnote = f"하드웨어 일람표 읽기 실패: {ex}"
    fh_grp, chk_grp, fire_grp = defaultdict(int), defaultdict(int), defaultdict(int)   # (층, 부호, 길이, 힌지수/사유) → 개수
    fh_tot = chk_tot = 0.0
    dj = _div_jaryo(rules)                                        # v67 '자료추정'.'재료분리대' (꺼지면 None)
    fire_n = 0
    frame_notes = []
    mult_note = []
    for fl, fs in kept:
        n_fl = len(fl)
        flb = _flabel(fl)
        if len(fs) > 1:
            frame_notes.append(f"{flb}: 재료분리대 사각형이 든 도곽 {len(fs)}장의 구성이 서로 달라 모두 더함(한 층을 나눠 그린 것인지 겹침 확인 필요): "
                               + ", ".join(_ftitle(f) for f in fs))
        for f in fs:
            inf = ctx.info[id(f)]
            s = inf["s"]
            rects = inf["g"]["dv_rect"]
            tags, via = ctx.tags_for(f)
            dd = [_ftitle(g["f"]) for g in ctx.info.values() if dups.get(id(g["f"])) is f]
            frame_notes.append(f"{flb} {_ftitle(f)}: 사각형 {len(rects)}개" + (f" ×{n_fl}층" if n_fl > 1 else "")
                               + (f" (문 부호는 {_ftitle(via)} 에서 옮겨 씀)" if via is not None else "")
                               + (f" / 같은 것으로 보고 세지 않은 도곽: {', '.join(dd)}" if dd else ""))
            if not inf["s_ok"]:
                frame_notes.append(f"  {_ftitle(f)}: 치수 비율을 못 읽어 도면 단위를 mm 로 봄")
            # 1) 사각형마다 가까운 문 부호
            lim = 3000.0 / s
            best = []
            for r, ri in rects:
                cx, cy = ri[2]
                cand = sorted(((math.hypot(x - cx, y - cy), c, (x, y)) for c, x, y in tags), key=lambda a: a[0])
                cand = [a for a in cand if a[0] <= lim]
                best.append(cand)
            claim = Counter(c[0][2] for c in best if c)
            for (r, ri), cand in zip(rects, best):
                L = ri[0] * s
                key_fl = flb
                reason, code, it = None, None, None
                if not cand:
                    reason = "문 못 가림(3m 안에 문 부호 없음)"
                else:
                    d1, c1, p1 = cand[0]
                    other = [a for a in cand[1:] if a[1] != c1]
                    if other and other[0][0] < 1.3 * d1:
                        # 두 후보가 모두 방화문이면 어느 쪽이든 방화문 자리다 → 세지 않는 쪽으로 (부호는 둘 다 적는다)
                        i1, i2 = by_code.get(c1), by_code.get(other[0][1])
                        if i1 is not None and i2 is not None and _is_fire(i1) and _is_fire(i2):
                            fire_grp[(key_fl, n_fl, f"{c1} 또는 {other[0][1]}(둘 다 방화문)", round(L))] += 1
                            fire_n += n_fl
                            spots.append(_spot("재료분리대 방화문 표시(세지 않음, 레이어 사각형)", f, ri[2][0], ri[2][1],
                                               f"사각형 {_fmt(L)}, {c1} 또는 {other[0][1]}(둘 다 방화문)", "방화문(세지 않음)", f"{c1}/{other[0][1]} 방화문"))
                            continue
                        reason = f"문 못 가림(가까운 부호 {c1} {d1 * s:,.0f} / {other[0][1]} {other[0][0] * s:,.0f})"
                    elif claim[p1] > 1:
                        reason = f"문 못 가림(부호 {c1} 하나를 사각형 {claim[p1]}개가 가리킴)"
                    else:
                        code = c1
                        it = by_code.get(c1)
                        if it is None:
                            reason = f"문 대응 확인 필요(가까운 부호 {c1} 가 일람표에 없음)"
                wsrc = ""
                if reason is None:
                    ws = [w for w in [it.width] + list(getattr(it, "width_candidates", []) or []) if w]
                    dw = list(door_w.get(code, []))
                    ok = [w for w in ws if 55 <= w - L <= 105]
                    okd = [w for w in dw if 55 <= w - L <= 105]
                    if ok:
                        wsrc = f"일람표 폭 {_fmt(ok[0])}"
                    elif okd:
                        wsrc = f"하드웨어 일람표 문 목록 DOOR SIZE W {_fmt(okd[0])}, 창호일람표 전체 폭 {'/'.join(_fmt(w) for w in sorted(set(ws))) or '-'}"
                    else:
                        reason = (f"문 대응 확인 필요(사각형 {_fmt(L)} / 가까운 부호 {code} 일람표 "
                                  + ("/".join(_fmt(w) for w in sorted(set(ws))) if ws else "폭 못 읽음")
                                  + (f", 문 목록 DOOR SIZE W {'/'.join(_fmt(w) for w in dw)}" if dw else "")
                                  + (" — 일람표 폭이 옆 고정창을 포함한 전체 폭일 수 있음" if ws and min(ws) - L > 105 and not dw else "") + ")")
                if reason is not None:
                    chk_grp[(key_fl, n_fl, code or "-", round(L), reason)] += 1
                    chk_tot += L * n_fl
                    spots.append(_spot("재료분리대 사각형 " + ("문 못 가림" if reason.startswith("문 못 가림") else "문 대응 확인 필요"), f, ri[2][0], ri[2][1],
                                       f"사각형 {_fmt(L)} ({flb}): {reason}", "확인 필요", ("문 못 가림" if reason.startswith("문 못 가림") else f"{code or ''} 대응 확인")))
                    continue
                # 2) 문이 확정된 사각형
                fire = _is_fire(it)
                if fire:
                    fire_grp[(key_fl, n_fl, code, round(L))] += 1
                    fire_n += n_fl
                    spots.append(_spot("재료분리대 방화문 표시(세지 않음, 레이어 사각형)", f, ri[2][0], ri[2][1], f"사각형 {_fmt(L)}, {code} 방화문",
                                       "방화문(세지 않음)", f"{code} 방화문"))
                    continue
                hwtxt, _ = _hw_text(it)          # v28: '부속 철물' 행을 따로 읽었으면 그 칸 글만
                has_fh, src, nh = False, "", None
                if FH_RE.search(hwtxt):
                    has_fh = True
                    nh, src = _hinge_count(it)
                elif code in hwmap:
                    sno, n, why = hwmap[code]
                    if n > 0:
                        has_fh, nh, src = True, n, f"하드웨어 일람표 SET {'/'.join(sno)} FLOOR HINGE {n}개"
                    else:
                        chk_grp[(key_fl, n_fl, code, round(L), f"하드웨어 일람표 SET {'/'.join(sno)} 에 FLOOR HINGE 없음·방화문 아님 → 안쪽 폭 그대로")] += 1
                        chk_tot += L * n_fl
                        continue
                if has_fh and SLIDE_RE.search(" ".join(x for x in (it.name, hwtxt) if x)):
                    chk_grp[(key_fl, n_fl, code, round(L), "미닫이·자동문인데 플로어힌지 표기(일람표 충돌)")] += 1
                    chk_tot += L * n_fl
                    continue
                if has_fh and nh:
                    v = L - HL * nh
                    if v <= 0:
                        chk_grp[(key_fl, n_fl, code, round(L), f"힌지 {nh}개를 빼면 0 이하")] += 1
                        chk_tot += L * n_fl
                        continue
                    fh_grp[(key_fl, n_fl, code, round(L), nh, src + (f"; 문 폭 대조: {wsrc}" if wsrc else ""))] += 1
                    fh_tot += v * n_fl
                    continue
                if has_fh:
                    chk_grp[(key_fl, n_fl, code, round(L), f"플로어힌지 있음, {src}")] += 1
                elif re.search(r"피봇|피벗|PIVOT|정첩|경첩|BUTT|힌지|HINGE", (it.hw_row if getattr(it, "hw_row", None) is not None
                                                                     else getattr(it, "hardware", "")) or "", re.I):
                    chk_grp[(key_fl, n_fl, code, round(L), "일람표 철물에 다른 힌지만 있음(플로어힌지·방화문 아님) → 안쪽 폭 그대로")] += 1
                else:
                    chk_grp[(key_fl, n_fl, code, round(L), "플로어힌지 여부 못 가림(일람표에 '부속철물일체' 등만 있음"
                             + (", 하드웨어 일람표에서 이 부호를 끝까지 연결 못 함)" if "하드웨어 일람표 도곽 없음" not in hwnote else ")"))] += 1
                chk_tot += L * n_fl
    for f in nofloor:
        g = ctx.info[id(f)]["g"]
        frame_notes.append(f"층 미상 {_ftitle(f)}: 사각형 {len(g['dv_rect'])}개 (층을 못 읽어 합계에 넣지 않음)")

    def _key(k):
        return (floor_sort_key(_floor_code(k[0])), str(k[2]))
    if fh_grp:
        ev = []
        for k in sorted(fh_grp, key=_key):
            flb, n_fl, code, L, nh, src = k
            n = fh_grp[k]
            ev.append(f"{flb} {code} {_fmt(L)}−{HL}×{nh}={_fmt(L - HL * nh)} ×{n}" + (f"×{n_fl}층" if n_fl > 1 else "") + f" ({src})")
        rows.append({"구분": "재료분리대", "항목": "재료분리대 (플로어힌지 문)", "규격": "레이어 사각형(문틀 안쪽 폭)−플로어힌지", "단위": "M",
                     "수량": _m(fh_tot), "근거": "; ".join(ev) + f". 힌지 하나당 {HL}mm(rules.json 재료분리대, 임시값)"})
    if dj and dj.get("표시된문_수량", True):
        # v67: 문이 확정되고 방화문이 아니고 플로어힌지가 없는 것으로 읽힌 사각형 = 도면에 그려진 재료분리대(안쪽 폭 그대로)
        nofh = {k: v for k, v in chk_grp.items() if k[4].startswith(("하드웨어 일람표 SET", "일람표 철물에 다른 힌지만"))}
        if nofh:
            try:
                tot_n = sum(k[3] * v * k[1] for k, v in nofh.items())
                ev = [f"{k[0]} {k[2]} {_fmt(k[3])} ×{v}" + (f"×{k[1]}층" if k[1] > 1 else "") + f" [{k[4]}]" for k, v in sorted(nofh.items(), key=lambda a: _key(a[0]))]
                new_row = {"구분": "재료분리대", "항목": "재료분리대 (표시된 문, 힌지 없음)", "규격": "레이어 사각형(문틀 안쪽 폭 그대로)", "단위": "M",
                           "수량": _m(tot_n), "근거": f"자료 추정 기준(근거: {dj.get('근거')}) / 도면에 그려진 문 밑 재료분리대, 방화문 제외: " + "; ".join(ev)}
            except Exception:
                new_row = None                      # 새 판독이 안 되면 앞 버전 줄 그대로
            if new_row:
                for k in nofh:
                    del chk_grp[k]
                chk_tot -= tot_n
                rows.append(new_row)
    if chk_grp:
        ev = []
        for k in sorted(chk_grp, key=_key):
            flb, n_fl, code, L, why = k
            n = chk_grp[k]
            ev.append(f"{flb} {code} {_fmt(L)} ×{n}" + (f"×{n_fl}층" if n_fl > 1 else "") + f" [{why}]")
        rows.append({"구분": "재료분리대", "항목": "재료분리대 (확인 필요)", "규격": "레이어 사각형(문틀 안쪽 폭 그대로)", "단위": "M",
                     "수량": _m(chk_tot), "근거": "안쪽 폭을 그대로 셈: " + "; ".join(ev)})
    if fire_grp:
        ev = [f"{k[0]} {k[2]} {_fmt(k[3])} ×{fire_grp[k]}" + (f"×{k[1]}층" if k[1] > 1 else "") for k in sorted(fire_grp, key=_key)]
        rows.append({"구분": "재료분리대", "항목": "방화문 밑 재료분리대 표시(세지 않음)", "규격": "레이어 사각형", "단위": "M", "수량": None,
                     "근거": f"방화문에는 재료분리대를 넣지 않음(회사 기준 5-2). 도면에 그려진 것 {fire_n}개: " + "; ".join(ev)})
    fire_row = rows[-1] if fire_grp else None
    mn = ctx.multi_note("dv_rect")
    if mn:
        frame_notes.append(mn)
        if not rows:
            rows.append({"구분": "재료분리대", "항목": "재료분리대 레이어 사각형 (상세 모음 도곽에만 있음, 확인 필요)", "규격": "", "단위": "M",
                         "수량": None, "근거": mn})
    if rows:
        rows[-1]["근거"] += " / 도곽: " + " | ".join(frame_notes) + (f" / {hwnote}" if hwnote else "")
    # 하드웨어 일람표 참고 줄 (v27): R현장식(문 번호 → SET → FLOOR CLOSER) 또는 Q현장식(부호 → SET → FLOOR HINGE)
    sc_doors, sc_summ = {}, None
    try:
        sc_doors, sc_summ = door_hardware_sc(frames, by_code)
    except Exception as ex:
        rows.append({"구분": "재료분리대", "항목": "플로어힌지 문(하드웨어 일람표, 읽기 실패, 확인 필요)", "규격": "", "단위": "", "수량": None, "근거": str(ex)})
    if sc_summ:
        rows.append(_sc_hw_row(sc_summ))
    elif hwmap:
        rows.append(_bg_hw_row(hwmap, hwnote))
    # 글자·기호 (N현장 글자, L현장·R현장'재' 기호)
    try:
        by_codes = defaultdict(list)
        for it in items:
            by_codes[it.code].append(it)
        trows, fire_notes, tspots = _divider_text_row(ctx, has_rects=bool(fh_grp or chk_grp or fire_grp), all_frames=frames, by_code=by_code,
                                                      hwmap=hwmap, sc_doors=sc_doors, by_codes=by_codes, HL=HL)
        rows += trows
        spots += tspots
        if fire_notes:
            txt = f"글자·기호 표시 중 방화문으로 확정된 문 {len(fire_notes)}곳(세지 않음): " + "; ".join(fire_notes)
            if fire_row is not None:
                fire_row["근거"] += " / " + txt
            else:
                rows.append({"구분": "재료분리대", "항목": "방화문 밑 재료분리대 표시(세지 않음)", "규격": "글자·기호", "단위": "M", "수량": None,
                             "근거": "방화문에는 재료분리대를 넣지 않음(회사 기준 5-2). " + txt})
    except Exception as ex:
        import traceback
        rows.append({"구분": "재료분리대", "항목": "재료분리대 글자·기호 (읽기 실패, 확인 필요)", "규격": "", "단위": "", "수량": None,
                     "근거": f"{ex} {traceback.format_exc().splitlines()[-3:]}"})
    if not rows:
        rows.append({"구분": "재료분리대", "항목": "재료분리대 (평면도에서 표시 못 찾음, 확인 필요)", "규격": "", "단위": "M", "수량": None,
                     "근거": f"평면 종류 도곽 {len({id(getattr(_f, 'mf_parent', None) or _f) for _f in ctx.frames})}장에서 재료분리대 레이어 사각형·글자·'재' 기호를 못 찾음 (도면에 없다는 뜻은 아님)"})
        dj_ = DIV_JARYO
        if dj_ and dj_.get("표시없으면_힌지문_후보", True):
            try:
                r_ = _div_fh_candidates(items, hwmap, sc_doors, HL, dj_)
                if r_:
                    rows.append(r_)
            except Exception as ex:
                rows.append({"구분": "재료분리대", "항목": "재료분리대 후보 (플로어힌지 문, 읽기 실패, 확인 필요)", "규격": "", "단위": "M", "수량": None, "근거": str(ex)})
    return rows


DIV_JARYO = None


def _div_jaryo(rules):
    """v67 '자료추정'.'재료분리대' 설정(꺼져 있으면 None)."""
    J = (rules or {}).get("자료추정")
    if not isinstance(J, dict) or not J.get("사용"):
        return None
    r = J.get("재료분리대")
    return r if isinstance(r, dict) and r.get("사용", True) else None


def _div_fh_candidates(items, hwmap, sc_doors, HL, dj):
    """표시가 하나도 없는 현장: 플로어힌지가 확인된 문(방화문 제외)의 재료분리대 길이를 후보로만."""
    by_code = {it.code: it for it in items}
    by_codes = defaultdict(list)
    for it in items:
        by_codes[it.code].append(it)
    got, blank, tot = [], [], 0.0
    for it in items:
        if not it.qty or _is_fire(it):
            continue
        hw = _hw_text(it)[0]
        if not (FH_RE.search(hw) or (hwmap.get(it.code) and hwmap[it.code][1])):
            continue
        d = _door_info(it.code, by_code, hwmap, sc_doors, by_codes, HL)
        if d["L"] is not None:
            got.append(f"{it.code} {_fmt(d['L'])} × {it.qty:g}")
            tot += d["L"] * it.qty
        else:
            blank.append(f"{it.code} × {it.qty:g}({d['why'][:40]})")
    if not (got or blank):
        return None
    return {"구분": "재료분리대", "항목": "재료분리대 후보 (플로어힌지 문, 도면 표시 없음)", "규격": "일람표 폭−문틀×2−플로어힌지", "단위": "M", "수량": None,
            "근거": "도면에 재료분리대 표시가 없어 수량으로 넣지 않음. " + (f"플로어힌지 문 길이 후보 합 {_m(tot)}m: " + "; ".join(got) if got else "플로어힌지 문 가운데 길이를 낸 것 없음")
                    + (" / 길이 못 낸 문: " + "; ".join(blank) if blank else "")}


def _floor_code(flb):
    m = re.match(r"지하(\d+)", flb)
    if m:
        return f"B{m.group(1)}"
    m = re.match(r"(\d+)", flb)
    if m:
        return f"{m.group(1)}F"
    return "RF" if "지붕" in flb else "1F"


def _text_dups(ctx, fa, fb, pick):
    """같은 층 두 도곽에서 같은 자리(글자로 찾은 평행 이동 후)의 대상 글자 수."""
    offs = ctx.offsets(fa, fb)
    if not offs or offs[0][1] < 4:
        return 0
    T = offs[0][0]                   # 가장 많이 맞는 변환 하나만 (엉뚱한 이동으로 우연히 맞는 것을 막는다)
    ta, tb = pick(fa), pick(fb)
    n = 0
    for a in ta:
        h = max(min(a.y1 - a.y0, a.x1 - a.x0), 1)
        X, Y = _tf(T, a.cx, a.cy)
        if any(abs(b.cx - X) < 2 * h and abs(b.cy - Y) < 2 * h and b.text == a.text for b in tb):
            n += 1
    return n


# 재료분리대 재질 (v26, 사용자 확인 2026-11-25: 금속이 아닌 것은 버리지 않고 재질별로 따로). 앞에 있는 것부터 본다(인조대리석 → 대리석).
DIV_MATERIALS = (("인조대리석", r"인조\s*대리석"), ("대리석", r"대리석"), ("화강석", r"화강석|화강암"), ("테라조", r"테라[조죠]"),
                 ("인조석", r"인조석"), ("석재", r"석재"), ("고무", r"고무"), ("우레탄", r"우레탄"), ("PVC", r"PVC|비닐"),
                 ("목재", r"목재"), ("황동", r"황동|신주"))
METAL_MATERIALS = {"황동"}          # 금속이지만 스텐과 합치지 않고 따로 보존 (확인 필요)


def _div_material(s):
    for name, pat in DIV_MATERIALS:
        if re.search(pat, s or "", re.I):
            return name
    return None


def _legend_pairs(texts):
    """'재' 기호와 그 오른쪽에 붙은 재료분리대 설명 글자의 짝: [(기호, [설명 글자])]."""
    out = []
    for t in texts:
        if t.text.strip() != "재":
            continue
        h = max(t.y1 - t.y0, 1)
        right = [u for u in texts if u is not t and abs(u.cy - t.cy) < h and 0 < u.x0 - t.x1 < 12 * h and DIV_TXT.search(u.text)]
        if not right:
            # v27: ': 재료분리대' 글자 상자(앞 공백까지 잡힌 폭)가 기호 위에 겹쳐 있는 범례 (L현장중앙)
            right = [u for u in texts if u is not t and re.match(r"^\s*[:：]", u.text) and DIV_TXT.search(u.text)
                     and abs(u.cy - t.cy) < 1.5 * h and u.x1 > t.x1 and u.x0 - t.x1 < 12 * h and u.x0 <= t.cx]
        if right:
            out.append((t, right))
    return out


def _div_texts(f, side=()):
    """도곽 f 의 재료분리대 글자·기호 분류. side: 도곽 바깥 옆 표제란 띠의 글자(범례만 본다).
    {'pointer': 재질 없는 위치 표시 글자, 'symbol': 재질 없는 '재' 기호, 'legend': 범례, 'note': 일반 주기, 'other': 상세 제목,
     'mat': {재질: [위치 표시 글자·기호]}, 'sym_why': 기호 재질을 정한 근거 또는 못 정한 사유}
    먼저 범례 / 상세 제목 / 일반 주기 / 위치 표시를 가르고, 재질은 그 표시 글자가 직접 말하거나(예: '화강석잔다듬 재료분리대(W=100)')
    그 도곽 범례에서 '재' 기호의 뜻이 하나로 정해질 때만(예: L현장 '재 : 화강석잔다듬재료분리대') 붙인다. 한 위치는 한 줄에만 들어간다."""
    out = defaultdict(list)
    out["mat"] = defaultdict(list)
    used = set()                       # 범례 기호 옆 설명 글자(': 재료분리대')는 범례 한 개로만 센다
    leg_mats = []
    pairs = _legend_pairs(f.texts)
    legend_syms = {id(t) for t, _ in pairs}
    for t, right in pairs:
        out["legend"].append(t)
        used.update(id(u) for u in right)
        leg_mats.append(_div_material(" ".join(u.text for u in right)))
    syms = [t for t in f.texts if t.text.strip() == "재" and id(t) not in legend_syms]
    side_pairs = _legend_pairs(list(side or ()))
    for t, right in side_pairs:
        out["legend_side"].append(t)
        leg_mats.append(_div_material(" ".join(u.text for u in right)))
    meanings = set(leg_mats)
    sym_mat = None
    if len(meanings) == 1:
        sym_mat = next(iter(meanings))
        if sym_mat:
            out["sym_why"] = [f"{'도곽 옆 표제란 띠의 ' if side_pairs and not pairs else ''}범례 '재 : {sym_mat}…재료분리대'"]
    elif len(meanings) > 1:
        out["sym_why"] = ["범례가 서로 다른 뜻으로 둘 이상이라 '재' 기호의 재질을 못 가림(" + "/".join(m or "재질 없음" for m in sorted(meanings, key=str)) + ")"]
    for t in syms:
        (out["mat"][sym_mat] if sym_mat else out["symbol"]).append(t)
    for t in f.texts:
        s = t.text.strip()
        if s == "재" or id(t) in used or not DIV_TXT.search(s):
            continue
        if re.match(r"^\s*[:：]", s):
            out["legend"].append(t)
        elif "상세" in s:
            out["other"].append(t)
        elif NOTE_TXT.search(s):
            out["note"].append(t)
        else:
            m = _div_material(s)
            (out["mat"][m] if m else out["pointer"]).append(t)
    return out


def _divider_text_row(ctx, has_rects, all_frames=(), by_code=None, hwmap=None, sc_doors=None, by_codes=None, HL=307):
    """재료분리대 글자·기호 줄들: 금속(재질 없음) 위치 표시 + 재질이 붙은 위치 표시는 재질별로 한 줄씩 (v26).
    v27: 위치 표시마다 같은 층 창호평면도와 위치를 맞춰 문을 짝짓는다(길이는 내지 않음). 반환 (rows, 방화문 확정 글, 확인 자리)."""
    per = []
    tot = Counter()
    mtot = Counter()
    cache = {}

    def dt(f):
        if id(f) not in cache:
            cache[id(f)] = _div_texts(f, ctx.side_texts(f))
        return cache[id(f)]
    for f in ctx.frames:
        d = dt(f)
        if not any(v for k, v in d.items() if k not in ("sym_why", "legend_side")):
            continue
        per.append((f, d))
        for k, v in d.items():
            if k == "mat":
                for m, lst in v.items():
                    mtot[m] += len(lst)
            elif k not in ("sym_why", "legend_side"):
                tot[k] += len(v)
    if not per:
        return [], [], []
    byfl = defaultdict(list)
    for f, d in per:
        byfl[ctx.info[id(f)]["fl"]].append((f, d))
    fl_order = sorted(byfl, key=lambda x: floor_sort_key(x[0]) if x else (" ", -999))

    def dup_of(lst, i, pick):
        """같은 층의 앞 도곽에 같은 자리로 있는 수(첫 번째로 겹치는 도곽 하나만)."""
        f, d = lst[i]
        if not pick(f):
            return 0, ""
        for g, dg in lst[:i]:
            if not pick(g):
                continue
            n = _text_dups(ctx, f, g, pick)
            if n:
                return n, f" (그중 {n}회는 {_ftitle(g)} 와 같은 자리 = 중복 확인)"
        return 0, ""
    rows = []
    multi = ctx.multi_note(texts=lambda x: [t for t in x.texts if DIV_TXT.search(t.text) or t.text.strip() == "재"])
    if not (has_rects and not (tot["pointer"] or tot["symbol"])):      # 레이어 사각형이 있는 현장의 일반 주기는 따로 줄을 만들지 않는다
        ev, dup_tot = [], 0
        for fl in fl_order:
            lst = byfl[fl]
            for i, (f, d) in enumerate(lst):
                parts = []
                if d["pointer"]:
                    parts.append(f"문 위치를 가리키는 글자 {len(d['pointer'])}회")
                if d["symbol"]:
                    parts.append(f"'재' 기호 {len(d['symbol'])}회")
                if d["legend"]:
                    parts.append(f"범례 {len(d['legend'])}")
                if d["legend_side"] and parts:
                    parts.append(f"도곽 옆 범례 {len(d['legend_side'])}")
                if d["note"]:
                    parts.append(f"일반 주기 {len(d['note'])}")
                if d["mat"]:
                    parts.append("재질이 적힌 표시 " + ", ".join(f"{m} {len(v)}회" for m, v in sorted(d["mat"].items())) + "(따로 분류한 줄에 적음)")
                if d["other"]:
                    parts.append(f"상세 제목 {len(d['other'])}(세지 않음)")
                if d.get("sym_why") and not d["mat"]:
                    parts.append(d["sym_why"][0])
                dn = ""
                if fl and (d["pointer"] or d["symbol"]):
                    n, dn = dup_of(lst, i, lambda x: dt(x)["pointer"] + dt(x)["symbol"])
                    dup_tot += n
                if parts:
                    ev.append(f"{_flabel(fl)} {_ftitle(f)}: " + ", ".join(parts) + dn)
        head = (f"길이가 그려져 있지 않아 길이를 내지 않음. 문 위치 표시 글자 {tot['pointer']}회, '재' 기호 {tot['symbol']}회"
                f" (도곽별 합, 중복 확인 전)" + (f", 그중 같은 자리 중복 확인 {dup_tot}회" if dup_tot else "")
                + ". 확대도 -1/-2 가 겹치면 같은 문을 두 번 가리킬 수 있음. 범례·일반 주기는 위치 표시가 아니라 따로 적음")
        v26 = (head, ev + ([multi] if multi else []))
        if not (tot["pointer"] or tot["symbol"]):
            rows.append({"구분": "재료분리대", "항목": "재료분리대 표시(길이 미산출, 확인 필요)", "규격": "글자·기호", "단위": "M", "수량": None,
                         "근거": head + ": " + "; ".join(ev) + (" / " + multi if multi else "")})
    else:
        v26 = ("레이어 사각형이 있는 현장(글자 표시는 재질 줄에만)", [])
    # v27: 위치 표시 → 문 짝짓기 (금속 표시와 재질 표시 모두)
    mrows, mat_notes, fire_notes, spots = [], {}, [], []
    if tot["pointer"] or tot["symbol"] or sum(mtot.values()):
        try:
            mrows, mat_notes, fire_notes, spots = _divider_marks_rows(ctx, all_frames, per, by_code or {}, hwmap or {}, sc_doors or {}, v26[0], v26[1],
                                                                      by_codes, HL, has_rects)
        except Exception as ex:
            import traceback
            mrows = [{"구분": "재료분리대", "항목": "재료분리대 표시 문 짝짓기 (읽기 실패, 확인 필요)", "규격": "", "단위": "", "수량": None,
                      "근거": f"{ex} {traceback.format_exc().splitlines()[-3:]} / {v26[0]}: " + "; ".join(v26[1])}]
    if (tot["pointer"] or tot["symbol"]) and not mrows:
        rows.append({"구분": "재료분리대", "항목": "재료분리대 표시(길이 미산출, 확인 필요)", "규격": "글자·기호", "단위": "M", "수량": None,
                     "근거": v26[0] + ": " + "; ".join(v26[1])})
    rows += [r for r in mrows]
    # 재질별 줄 (금속이 아닌 것은 금속 수량에 넣지 않음, 황동은 금속이지만 스텐과 합치지 않고 보존)
    for m in sorted(mtot, key=lambda k: (k in METAL_MATERIALS, k)):
        if not mtot[m]:
            continue
        ev, dup_tot = [], 0
        for fl in fl_order:
            lst = byfl[fl]
            for i, (f, d) in enumerate(lst):
                items = d["mat"].get(m, [])
                if not items:
                    continue
                n_sym = sum(1 for t in items if t.text.strip() == "재")
                n, dn = dup_of(lst, i, lambda x, m=m: dt(x)["mat"].get(m, []))
                dup_tot += n
                why = f" [{d['sym_why'][0]}]" if n_sym and d.get("sym_why") else ""
                ev.append(f"{_flabel(fl)} {_ftitle(f)}: {len(items)}회" + (f"('재' 기호 {n_sym}, 글자 {len(items) - n_sym})" if n_sym else "") + why + dn)
        metal = m in METAL_MATERIALS
        rows.append({"구분": "재료분리대",
                     "항목": f"{m} 재료분리대 표시(따로 분류, " + ("확인 필요)" if metal else "금속 수량에 넣지 않음)"),
                     "규격": "글자·기호", "단위": "M", "수량": None,
                     "근거": (f"{m}은(는) 금속이지만 스텐 재료분리대와 합치지 않고 따로 둠(공종 확인 필요). " if metal else
                            f"{m} 재료분리대는 금속이 아니어서 따로 분류함(회사 기준 5-2). ")
                             + f"길이가 그려져 있지 않아 길이를 내지 않음. 위치 표시 {mtot[m]}회(도곽별 합"
                             + (f", 그중 같은 자리 중복 확인 {dup_tot}회" if dup_tot else ", 중복 확인 전") + "): " + "; ".join(ev)
                             + (" / 문 짝짓기(v27, 확정 문의 v30 길이 산식은 참고로만 적고 이 줄 수량에는 넣지 않음): 확정 " + str(sum(1 for x in mat_notes.get(m, []) if '→ 확정' in x))
                                + f", 그 밖 {sum(1 for x in mat_notes.get(m, []) if '→ 확정' not in x)}: " + "; ".join(mat_notes.get(m, [])) if mat_notes.get(m) else "")})
    return rows, fire_notes, spots


# ---------------------------------------------------------------------------------------------------------
def _trench_kind(s):
    if re.search(r"무소음", s):
        return "무소음트렌치"
    if re.search(r"오픈|OPEN", s, re.I):
        return "오픈트렌치"
    if re.search(r"커버|COVER|그레이[팅칭]|GRATING", s, re.I):
        return "커버·그레이팅 트렌치"
    return "트렌치(종류 없음)"


def _tr_deleted(s):
    """v46 (7): 삭제 대상이 트렌치로 명시된 개정 주기면 True ('● 오픈트렌치 삭제/2024.04.23.')."""
    return bool(TR_DEL and TR_DEL_RE.match(s or ""))


def _trench_texts(f, deleted=None, mixed=None):
    """도곽 f 의 트렌치 글자: ([(종류, W 또는 None, 글자)], 토목·조경 수, 상세 참조 수)
    v46 (7): 트렌치 삭제 개정 주기는 빼고 deleted 목록에 글을 담는다. '삭제' 가 섞인 다른 글은 그대로 세고 mixed 에 담는다."""
    out, civil, det = [], 0, 0
    for t in f.texts:
        s = t.text.strip()
        if not TR_TXT.search(s):
            continue
        if CIVIL_TXT.search(s):
            civil += 1
            continue
        if "상세" in s:
            det += 1
            continue
        if _tr_deleted(s):
            if deleted is not None:
                deleted.append(s)
            continue
        if TR_DEL and mixed is not None and TR_DEL_MIX_RE.search(s):
            mixed.append(s)
        m = W_RE.search(s)
        w = int(m.group(1)) if m else None
        if w is None:
            h = max(t.y1 - t.y0, 1)
            near = [u for u in f.texts if u is not t and abs(u.cy - t.cy) < 2.5 * h and not TR_TXT.search(u.text)
                    and min(u.x1, t.x1) - max(u.x0, t.x0) > -h and W_RE.search(u.text)]
            if near:
                w = int(W_RE.search(min(near, key=lambda u: abs(u.cy - t.cy)).text).group(1))
        out.append((_trench_kind(s), w, s, t))
    return out, civil, det


def _seg_len(q):
    return math.hypot(q[2] - q[0], q[3] - q[1])


def _collinear_ext(G, q, s, tol_mm=5.0, gap_mm=10.0):
    """선 q 가 같은 직선 위의 다른 선과 끝에서 이어지는가 (더 긴 일직선의 일부 → 벽·마감선 의심)."""
    L = _seg_len(q)
    if L <= 0:
        return False
    ux, uy = (q[2] - q[0]) / L, (q[3] - q[1]) / L
    for (ex, ey) in ((q[0], q[1]), (q[2], q[3])):
        for d, j in G.near(ex, ey, gap_mm / s):
            r = G.segs[j]
            if r is q or _seg_len(r) * s < 50:
                continue
            Lr = _seg_len(r)
            vx, vy = (r[2] - r[0]) / Lr, (r[3] - r[1]) / Lr
            if abs(ux * vy - uy * vx) > 0.002:
                continue
            off = abs((r[0] - q[0]) * uy - (r[1] - q[1]) * ux) * s
            if off > tol_mm:
                continue
            p0 = (r[0] - q[0]) * ux + (r[1] - q[1]) * uy
            p1 = (r[2] - q[0]) * ux + (r[3] - q[1]) * uy
            if max(p0, p1) > L + 1.0 / s or min(p0, p1) < -1.0 / s:
                return True
    return False


def _cap_ends(G, qa, qb, lo_hi, ua, tip, s):
    """두 선 사이를 잇는 마구리 선(두 선에 각각 30mm 안으로 닿는 짧은 선)이 겹친 구간의 양 끝(60mm 안)에 있는가 → 0/1/2."""
    n = 0
    for pe in lo_hi:
        x, y = tip[0] + ua[0] * pe, tip[1] + ua[1] * pe
        hit = False
        for d, j in G.near(x, y, 400 / s):
            r = G.segs[j]
            if r is qa or r is qb:
                continue
            a_ok = (_pt_seg(r[0], r[1], qa) * s <= 30 and _pt_seg(r[2], r[3], qb) * s <= 30) or \
                   (_pt_seg(r[0], r[1], qb) * s <= 30 and _pt_seg(r[2], r[3], qa) * s <= 30)
            if not a_ok:
                continue
            mx, my = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            if abs((mx - tip[0]) * ua[0] + (my - tip[1]) * ua[1] - pe) * s <= 60:
                hit = True
                break
        n += hit
    return n


def _trench_pairs(G, tip, W, s):
    """지시선 끝 둘레의 '나란한 두 선' 후보 (조사 t4_trench.pairs_at 와 같은 조건, mm 단위 판정)."""
    lo, hi = (W * 0.6, W * 1.4) if W else (80.0, 500.0)
    R = max(hi * 1.5, 400.0) / s
    cand = [(d, i) for d, i in G.near(tip[0], tip[1], R) if _seg_len(G.segs[i]) * s >= 800]
    out = []
    for a in range(len(cand)):
        sa = G.segs[cand[a][1]]
        La_ = _seg_len(sa)
        ua = ((sa[2] - sa[0]) / La_, (sa[3] - sa[1]) / La_)
        for b in range(a + 1, len(cand)):
            sb = G.segs[cand[b][1]]
            Lb_ = _seg_len(sb)
            ub = ((sb[2] - sb[0]) / Lb_, (sb[3] - sb[1]) / Lb_)
            if abs(ua[0] * ub[1] - ua[1] * ub[0]) > 0.035:
                continue
            nx, ny = -ua[1], ua[0]
            oa = (sa[0] - tip[0]) * nx + (sa[1] - tip[1]) * ny
            ob = (sb[0] - tip[0]) * nx + (sb[1] - tip[1]) * ny
            sep = abs(oa - ob) * s
            if not (lo <= sep <= hi):
                continue
            if not (min(oa, ob) * s - 50 <= 0 <= max(oa, ob) * s + 50):
                continue
            pa = sorted(((sa[0] - tip[0]) * ua[0] + (sa[1] - tip[1]) * ua[1], (sa[2] - tip[0]) * ua[0] + (sa[3] - tip[1]) * ua[1]))
            pb = sorted(((sb[0] - tip[0]) * ua[0] + (sb[1] - tip[1]) * ua[1], (sb[2] - tip[0]) * ua[0] + (sb[3] - tip[1]) * ua[1]))
            ov = (min(pa[1], pb[1]) - max(pa[0], pb[0])) * s
            if ov <= 0 or not (max(pa[0], pb[0]) * s - 50 <= 0 <= min(pa[1], pb[1]) * s + 50):
                continue
            out.append({"sep": sep, "La": (pa[1] - pa[0]) * s, "Lb": (pb[1] - pb[0]) * s, "ov": ov,
                        "end": max(abs(pa[0] - pb[0]), abs(pa[1] - pb[1])) * s, "qa": sa, "qb": sb, "ua": ua,
                        "rng": (max(pa[0], pb[0]), min(pa[1], pb[1]))})
    return out


def _lay_hit(g, s, qa, qb):
    """두 선이 전용 레이어(트렌치) 선 위에 있으면 그 레이어 이름."""
    for r in g["tr_open"] + g["tr_cutclosed"] + g["tr_bent"] + [x for x, _ in g["tr_rect"]]:
        pts = r["pts"]
        ring = pts + [pts[0]] if r.get("closed") else pts
        segs = [(a[0], a[1], b[0], b[1]) for a, b in zip(ring, ring[1:])]
        def on(q):
            return any(_pt_seg(q[0], q[1], t) * s <= 50 and _pt_seg(q[2], q[3], t) * s <= 50 for t in segs)
        if on(qa) or on(qb):
            return r.get("layer", "")
    return None


def _trench_text_candidates(ctx, frames_texts):
    """글자 트렌치: 글자 → 지시선 → 끝 → W 간격의 나란한 두 선 후보. 수량은 내지 않고 근거·확인 자리에만.
    frames_texts: [(도곽, [(글자 객체, 종류, W)])]. 반환 (근거 글, 확인 자리, 후보 합 mm, 묶음 수)."""
    recs = []
    for f, lst in frames_texts:
        s = ctx.info[id(f)]["s"]
        G = _grid_of(ctx, f)
        g = ctx.info[id(f)]["g"]
        for t, kind, W in lst:
            rec = {"f": f, "t": t, "kind": kind, "W": W, "tip": None, "status": "", "why": "", "pick": None, "group": None, "s": s}
            bx = _label_box(f, t)
            tip, path, why = _follow_leader(G, bx, s, _others(f, bx))
            if tip is None:
                rec.update(status="못 찾음", why=why)
                recs.append(rec)
                continue
            rec["tip"] = tip
            ps = _trench_pairs(G, tip, W, s)
            good, notes = [], []
            for p in ps:
                okW = (abs(p["sep"] - W) <= W * 0.1) if W else True
                okOv = p["ov"] >= 0.9 * min(p["La"], p["Lb"])
                caps = _cap_ends(G, p["qa"], p["qb"], p["rng"], p["ua"], tip, s)
                wall = _collinear_ext(G, p["qa"], s) or _collinear_ext(G, p["qb"], s)
                lay = _lay_hit(g, s, p["qa"], p["qb"])
                p.update(caps=caps, wall=wall, lay=lay, okW=okW, okOv=okOv)
                judge = ["두 선 사이", ("간격 일치" if okW else f"간격 {p['sep']:,.0f}(W와 다름)"),
                         f"끝 차 {p['end']:,.0f}mm", "마구리 실선 " + {2: "양끝 있음", 1: "한쪽만 있음", 0: "없음"}[caps]]
                if wall:
                    judge.append("벽·마감선 의심(더 긴 일직선의 일부)")
                if not okOv:
                    judge.append("두 선 겹침 짧음")
                p["txt"] = (f"{_ftitle(f)} / {kind} W{W if W else '?'} / 두 선 {_fmt(p['La'])}·{_fmt(p['Lb'])} (겹친 길이 {_fmt(p['ov'])}) / 레이어 "
                            + (f"{lay}(전용 레이어, 레이어로 이미 셈)" if lay else "미확인(프로그램 도형에 레이어 정보 없음)") + " / 판정(" + ", ".join(judge) + ")")
                if okW and okOv:
                    good.append(p)
                else:
                    notes.append(p)
            if not ps:
                rec.update(status="짝 없음", why="끝 둘레에 W 간격의 나란한 두 선 없음")
            elif len(good) == 1 or (good and len({round(p["sep"] / 10) for p in good}) == 1 and len({round(p["ov"]) for p in good}) == 1):
                rec.update(status="후보 하나", pick=good[0], why=good[0]["txt"])
            elif good:
                rec.update(status="후보 여럿", why=f"조건 맞는 짝 {len(good)}개: " + " | ".join(p["txt"] for p in good[:4]))
            else:
                rec.update(status="불분명", why="조건 안 맞는 짝만: " + " | ".join(p["txt"] for p in notes[:3]))
            recs.append(rec)
    # 같은 트렌치 묶기: 같은 도곽은 같은 두 선, 다른 도곽(같은 층)은 위치 맞추기 뒤 두 선이 50mm 안에서 겹치면 한 곳
    groups = []
    for r in recs:
        if r["status"] != "후보 하나":
            continue
        p = r["pick"]
        hit = None
        for gi, gr in enumerate(groups):
            q0 = gr[0]
            if q0["f"] is r["f"]:
                if {id(p["qa"]), id(p["qb"])} == {id(q0["pick"]["qa"]), id(q0["pick"]["qb"])}:
                    hit = gi
                    break
                continue
            if _floor_key(getattr(q0["f"], "title", "")) != _floor_key(getattr(r["f"], "title", "")) or not _floor_key(getattr(r["f"], "title", "")):
                continue
            T, desc = _align(ctx, r["f"], q0["f"])
            if T is None:
                continue
            qa, qb = q0["pick"]["qa"], q0["pick"]["qb"]
            def mp(q):
                a, b = _tf(T, q[0], q[1]), _tf(T, q[2], q[3])
                return (a[0], a[1], b[0], b[1])
            ma, mb = mp(p["qa"]), mp(p["qb"])
            def on(m, t):
                return _pt_seg(m[0], m[1], t) * r["s"] <= 50 and _pt_seg(m[2], m[3], t) * r["s"] <= 50
            if (on(ma, qa) or on(ma, qb)) and (on(mb, qa) or on(mb, qb)):
                hit = gi
                break
        if hit is None:
            groups.append([r])
        else:
            groups[hit].append(r)
    total = sum(gr[0]["pick"]["ov"] for gr in groups if not gr[0]["pick"]["lay"])
    ev, spots = [], []
    for k, gr in enumerate(groups, 1):
        p = gr[0]["pick"]
        ev.append(f"[후보 {k}] " + p["txt"] + (f" — 같은 곳을 가리킨 글자 {len(gr)}개(" + ", ".join(_ftitle(x["f"]) for x in gr) + ")" if len(gr) > 1 else ""))
        for x in gr[:1]:
            spots.append(_spot("트렌치 후보(수량 아님)", x["f"], x["tip"][0], x["tip"][1], f"[후보 {k}] {p['txt']}",
                               "후보(확인 필요)" if not p["lay"] else "레이어로 이미 셈", f"트렌치 후보{k} {x['kind']} W{x['W'] or '?'} {_fmt(p['ov'])}"))
    for r in recs:
        if r["status"] == "후보 하나":
            continue
        ev.append(f"{_ftitle(r['f'])} '{r['t'].text.strip()[:24]}': {r['status']} — {r['why']}")
        x, y = r["tip"] if r["tip"] else (r["t"].cx, r["t"].cy)
        spots.append(_spot(f"트렌치 글자 {r['status']}", r["f"], x, y, f"'{r['t'].text.strip()[:30]}' {r['why']}", r["status"],
                           f"트렌치 {r['status']}"))
    head = (f"지시선 끝 후보(수량 아님, v27): 글자 {len(recs)}개 → 같은 곳 묶은 뒤 후보 {len(groups)}곳, 후보 합 {_fmt(total)}mm({_m(total)}m, 전용 레이어로 이미 센 것 제외)"
            f"; 후보 아님 {sum(1 for r in recs if r['status'] != '후보 하나')}개")
    return head + ": " + "; ".join(ev), spots, total, len(groups)


# ---------------------------------------------------------------------------------------------------------
# v31 (2026-11-28): 글자 트렌치 — 지시선 끝이 한 선에 분명히 닿으면 그 선과 같은 레이어로 이어진 선을 따라간다. 수량은 내지 않고 후보만.
# (주 세션 결정: 단순 고리/한 줄 조건을 통과해도 트렌치가 아닌 레이어가 통과한 예(R현장2021 단면재료 레이어 47m)가 있어 전부 후보)
# 순서: 지시선 레이어 우선 끝 찾기 → 끝 2mm 안의 한 선(레이어 하나, 합친 직선 하나) → 같은 레이어 선 합치기(겹침 한 번) →
#       T자·교차에서 쪼개기 → 닫힌 사각형(집수정, 문 앞 사각형) 떼기(본선과 공유하는 변은 남김) → 덩어리 판정.
LEADER_LAYER_RE = re.compile(r"지시|LEADER|LEAD|LDR|(^|[-_ $])LED($|[-_ ])|화살|ARROW", re.I)
TT_TIP_MM = 2.0             # 지시선 끝과 선의 허용 거리 (좌표 오차 수준)
TT_TOL_MM = 1.0             # 선 합치기·점 합치기 허용
TT_MAX_LINES = 600          # 닿은 레이어의 합친 직선이 이보다 많으면 따라가지 않음(벽·마감 레이어 전체일 가능성)
TT_NAME_RE = re.compile(r"트[렌랜]치|TRENCH|TREN", re.I)


def _seg_layers_for(frames_need):
    """도곽들의 선 레이어 목록 {id(도곽): [레이어 또는 None …] (f.segments 순서)}. dxf_source 가 읽을 때 남긴 SEG_LAYERS
    (트렌치 글자가 있는 파일만, 그 파일 segments 와 같은 순서)에서 같은 선 객체를 찾아 옮긴다.
    도곽의 선이 그 목록에 없거나 레이어를 모르는 선이 1% 넘으면 그 도곽은 레이어 정보 없음(None)."""
    from .. import dxf_source as _ds
    out, by = {}, defaultdict(list)
    for f in frames_need:
        by[getattr(f, "source", None)].append(f)
    for src, fs in by.items():
        ent = _ds.SEG_LAYERS.get(src) if src else None
        idx = {id(q): i for i, q in enumerate(ent[0])} if ent else None
        for f in fs:
            if not idx:
                out[id(f)] = None
                continue
            la = ent[1]
            lays = [la[idx[id(q)]] if id(q) in idx else None for q in f.segments]
            miss = sum(1 for L in lays if L is None)
            out[id(f)] = lays if miss <= 0.01 * max(len(lays), 1) else None
        idx = None
    return out


def _tt_leader(f, segs, lays, bx, s):
    """지시선 끝 찾기. 지시선 레이어 선이 글자 옆에 있으면 그 레이어 선만으로 따라가고, 없으면 지금 방식(_follow_leader)의 경로를 쓴다.
    반환 (끝, 경로 점들, 지시선 레이어 집합, 쓴 선 번호 집합, 방식 글, 사유)."""
    idx = [i for i, L in enumerate(lays) if L and LEADER_LAYER_RE.search(L)]
    h = bx.size if bx.size and bx.size > 0 else max(min(bx.y1 - bx.y0, bx.x1 - bx.x0), 1e-9)
    if idx:
        sub = [segs[i] for i in idx]
        G = _SegGrid(sub, 400.0 / s)
        # 같은 레이어끼리만 이어지게: 지시선 레이어가 여럿이면 레이어마다 따로 보고, 끝을 찾은 레이어가 하나일 때만 쓴다
        found = []
        for L0 in sorted({lays[i] for i in idx}):
            ii = [i for i in idx if lays[i] == L0]
            G = _SegGrid([segs[i] for i in ii], 400.0 / s)
            tip, path, why = _follow_leader(G, bx, s, _others(f, bx))
            if tip is not None:
                found.append((L0, tip, path, ii, G))
        if len(found) == 1:
            L0, tip, path, ii, G = found[0]
            used = set()
            for a, b in zip(path, path[1:]):
                for d, k in G.near((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.5 / s):
                    used.add(ii[k])
            return tip, path, {L0}, used, f"지시선 레이어 {L0}", ""
        if len(found) > 1:
            return None, None, set(), set(), "", "지시선 레이어 여럿에서 끝이 나옴(" + ", ".join(x[0] for x in found) + ")"
    G = _SegGrid(segs, 400.0 / s)
    tip, path, why = _follow_leader(G, bx, s, _others(f, bx))
    if tip is None:
        return None, path, set(), set(), "", why
    used = set()
    for a, b in zip(path, path[1:]):
        for d, k in G.near((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.5 / s):
            q = segs[k]
            if _pt_seg(a[0], a[1], q) * s < 1 and _pt_seg(b[0], b[1], q) * s < 1:
                used.add(k)
    ll = {lays[k] for k in used if lays[k]}
    return tip, path, ll, used, "지시선 레이어 이름 없음 → 지금 방식 경로(레이어 " + ", ".join(sorted(ll)) + ")", ""


def _tt_merge(qs, s, tol_mm=TT_TOL_MM):
    """같은 직선 위 겹치거나 이어진 선을 하나로 → [(시작점, 끝점)]."""
    tol = tol_mm / s
    groups = defaultdict(list)
    for q in qs:
        L = _seg_len(q)
        if L * s < 0.5:
            continue
        ux, uy = (q[2] - q[0]) / L, (q[3] - q[1]) / L
        if ux < -1e-9 or (abs(ux) < 1e-9 and uy < 0):
            ux, uy = -ux, -uy
        groups[round(math.degrees(math.atan2(uy, ux)) * 20)].append((q, ux, uy))
    out = []
    for lst in groups.values():
        ux, uy = lst[0][1], lst[0][2]
        items = sorted((-uy * q[0] + ux * q[1], min(ux * q[0] + uy * q[1], ux * q[2] + uy * q[3]),
                        max(ux * q[0] + uy * q[1], ux * q[2] + uy * q[3])) for q, _, _ in lst)
        cl, cur = [], []
        for it in items:
            if cur and abs(it[0] - cur[-1][0]) > tol:
                cl.append(cur); cur = []
            cur.append(it)
        if cur:
            cl.append(cur)
        P = lambda c, t: (ux * t - uy * c, uy * t + ux * c)
        for grp in cl:
            c = sum(g[0] for g in grp) / len(grp)
            iv = sorted((g[1], g[2]) for g in grp)
            a, b = iv[0]
            for p, q_ in iv[1:]:
                if p <= b + tol:
                    b = max(b, q_)
                else:
                    out.append((P(c, a), P(c, b))); a, b = p, q_
            out.append((P(c, a), P(c, b)))
    return out


class _TGraph:
    """합친 직선들 → 끝점이 다른 직선 중간에 닿는 T자·가로지르는 X자에서 쪼갠 그래프."""
    def __init__(self, lines, s, tol_mm=TT_TOL_MM):
        self.s, self.tol, self.lines = s, tol_mm / s, lines
        tol = self.tol
        cuts = [{0.0, 1.0} for _ in lines]
        bb = [(min(a[0], b[0]) - tol, min(a[1], b[1]) - tol, max(a[0], b[0]) + tol, max(a[1], b[1]) + tol) for a, b in lines]
        for i, (a, b) in enumerate(lines):
            La = math.hypot(b[0] - a[0], b[1] - a[1])
            if La <= 0:
                continue
            for j, (c, d) in enumerate(lines):
                if i == j or bb[j][0] > bb[i][2] or bb[j][2] < bb[i][0] or bb[j][1] > bb[i][3] or bb[j][3] < bb[i][1]:
                    continue
                for p in (c, d):
                    if _pt_seg(p[0], p[1], (a[0], a[1], b[0], b[1])) <= tol:
                        t = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / (La * La)
                        if tol / La < t < 1 - tol / La:
                            cuts[i].add(t)
                r_ = (b[0] - a[0], b[1] - a[1]); q_ = (d[0] - c[0], d[1] - c[1])
                den = r_[0] * q_[1] - r_[1] * q_[0]
                if abs(den) > 1e-12:
                    t = ((c[0] - a[0]) * q_[1] - (c[1] - a[1]) * q_[0]) / den
                    u = ((c[0] - a[0]) * r_[1] - (c[1] - a[1]) * r_[0]) / den
                    if 1e-9 < t < 1 - 1e-9 and -1e-9 <= u <= 1 + 1e-9:
                        cuts[i].add(t)
        self.nodes, self._g, self.edges = [], defaultdict(list), []
        for i, (a, b) in enumerate(lines):
            prev = None
            for t in sorted(cuts[i]):
                n = self.node((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
                if prev is not None and prev != n:
                    self.edges.append((prev, n, i))
                prev = n

    def node(self, p):
        tol = self.tol
        gx, gy = int(p[0] // (tol * 4)), int(p[1] // (tol * 4))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for k in self._g[(gx + dx, gy + dy)]:
                    q = self.nodes[k]
                    if math.hypot(q[0] - p[0], q[1] - p[1]) <= tol:
                        return k
        self.nodes.append(p)
        self._g[(gx, gy)].append(len(self.nodes) - 1)
        return len(self.nodes) - 1

    def elen(self, e):
        a, b = self.nodes[self.edges[e][0]], self.nodes[self.edges[e][1]]
        return math.hypot(b[0] - a[0], b[1] - a[1])

    def adj(self, alive):
        A = defaultdict(list)
        for k, (u, v, _) in enumerate(self.edges):
            if alive[k]:
                A[u].append((v, k)); A[v].append((u, k))
        return A

    def _near(self, p):
        """점 p 에서 tol 안인 직선 번호(오름차순). 점마다 한 번만 훑는다. 경계 상자는 넓게 거르기만, 판정은 _pt_seg."""
        memo = self.__dict__.get("_near_memo")
        if memo is None:
            big = max((abs(v) for a, b in self.lines for v in (a[0], a[1], b[0], b[1])), default=0.0)
            pad = self.tol * 1.001 + 1e-5 + 1e-12 * big          # 좌표가 크면 끝자리 오차도 크다
            self._boxes = [(min(a[0], b[0]) - pad, min(a[1], b[1]) - pad, max(a[0], b[0]) + pad, max(a[1], b[1]) + pad, (a[0], a[1], b[0], b[1]))
                           for a, b in self.lines]
            memo = self._near_memo = {}                          # 상자를 다 만든 뒤에(도중 오류 때 반쪽 상태가 남지 않게)
        got = memo.get(p)
        if got is None:
            x, y = p[0], p[1]
            got = memo[p] = [(i, s_) for i, (x0, y0, x1, y1, s_) in enumerate(self._boxes)
                             if not (x < x0 or x > x1 or y < y0 or y > y1) and _pt_seg(x, y, s_) <= self.tol]
        return got

    def covered(self, p, q):
        """p, q 가 함께 올라 있는 첫 직선 번호(없으면 None)."""
        try:
            near = self._near(p)
        except Exception:
            return self._covered_all(p, q)
        for i, s_ in near:
            if _pt_seg(q[0], q[1], s_) <= self.tol:
                return i
        return None

    def _covered_all(self, p, q):
        for i, (a, b) in enumerate(self.lines):
            s_ = (a[0], a[1], b[0], b[1])
            if _pt_seg(p[0], p[1], s_) <= self.tol and _pt_seg(q[0], q[1], s_) <= self.tol:
                return i
        return None


def _tt_on_poly(p, poly, tol):
    return any(_pt_seg(p[0], p[1], (poly[k][0], poly[k][1], poly[(k + 1) % 4][0], poly[(k + 1) % 4][1])) <= tol for k in range(4))


def _tt_rects(G, min_mm=50.0, max_mm=6000.0):
    """그래프 점으로 만든 닫힌 직사각형(네 변이 다 같은 레이어 직선 위). [(꼭짓점 4, 짧은 변 mm, 긴 변 mm)]"""
    s, P = G.s, G.nodes
    A = G.adj([True] * len(G.edges))
    out, seen = [], set()

    def ray(n, k0):
        u, v, _ = G.edges[k0]
        cur = v if u == n else u
        d0 = (P[cur][0] - P[n][0], P[cur][1] - P[n][1]); L0 = math.hypot(*d0)
        ux, uy = d0[0] / L0, d0[1] / L0
        res, prev, dist = [(cur, L0)], n, L0
        for _ in range(200):
            nxt = None
            for w, kk in A[cur]:
                if w == prev:
                    continue
                dx, dy = P[w][0] - P[cur][0], P[w][1] - P[cur][1]
                Lw = math.hypot(dx, dy)
                if Lw > 0 and abs(dx / Lw * uy - dy / Lw * ux) < 1e-4 and dx * ux + dy * uy > 0:
                    nxt = (w, Lw); break
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            dist += nxt[1]
            if dist * s > max_mm:
                break
            res.append((cur, dist))
        return (ux, uy), res
    for n in range(len(P)):
        rays = [ray(n, k) for _, k in A[n]]
        # 변 길이가 범위 밖인 점은 미리 뺀다(순서 그대로)
        rays = [(u, [(a, d) for a, d in r if min_mm <= d * s <= max_mm]) for u, r in rays]
        for (u1, r1) in rays:
            for (u2, r2) in rays:
                if abs(u1[0] * u2[0] + u1[1] * u2[1]) > 1e-4 or (u1[0] * u2[1] - u1[1] * u2[0]) <= 0:
                    continue
                for a, da in r1:
                    for b, db in r2:
                        cn = (P[n][0] + u1[0] * da + u2[0] * db, P[n][1] + u1[1] * da + u2[1] * db)
                        if G.covered(P[a], cn) is None or G.covered(P[b], cn) is None:
                            continue
                        key = tuple(sorted((round(x * s), round(y * s)) for x, y in (P[n], P[a], P[b], cn)))
                        if key in seen:
                            continue
                        seen.add(key)
                        w_, l_ = sorted((da * s, db * s))
                        out.append(([P[n], P[a], cn, P[b]], w_, l_))
    return out


def _tt_detach(G, rects, alive, e0):
    """사각형의 본선과 공유하지 않는 변과 안쪽 선을 뗀다. 시작 변이 든 사각형은 떼지 않는다(그 사각형 자체가 트렌치일 수 있음).
    반환 [(꼭짓점, 짧은 변, 긴 변, 공유 변 수)] (뗀 것만)."""
    tol = G.tol
    pk, qk = G.nodes[G.edges[e0][0]], G.nodes[G.edges[e0][1]]
    res = []
    for poly, w, l in rects:
        if _tt_on_poly(pk, poly, tol) and _tt_on_poly(qk, poly, tol):
            continue
        area = sum(poly[k][0] * poly[(k + 1) % 4][1] - poly[(k + 1) % 4][0] * poly[k][1] for k in range(4))
        if area < 0:
            poly = poly[::-1]

        def inside(x, y):
            for k in range(4):
                a, b = poly[k], poly[(k + 1) % 4]
                if (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) < -tol * math.hypot(b[0] - a[0], b[1] - a[1]):
                    return False
            return True
        keep = []
        for k in range(4):
            a, b = poly[k], poly[(k + 1) % 4]
            li = G.covered(a, b)
            la, lb = G.lines[li]
            Lab = math.hypot(b[0] - a[0], b[1] - a[1])
            ux, uy = (b[0] - a[0]) / Lab, (b[1] - a[1]) / Lab
            ta = [(p[0] - a[0]) * ux + (p[1] - a[1]) * uy for p in (la, lb)]
            keep.append(min(ta) < -tol or max(ta) > Lab + tol)
        for e, (u, v, _) in enumerate(G.edges):
            if not alive[e] or e == e0:
                continue
            p, q = G.nodes[u], G.nodes[v]
            m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            if not (inside(*p) and inside(*q) and inside(*m)):
                continue
            side = None
            for k in range(4):
                a, b = poly[k], poly[(k + 1) % 4]
                if _pt_seg(p[0], p[1], (a[0], a[1], b[0], b[1])) <= tol and _pt_seg(q[0], q[1], (a[0], a[1], b[0], b[1])) <= tol:
                    side = k
            if side is not None and keep[side]:
                continue
            alive[e] = False
        res.append((poly, w, l, sum(keep)))
    return res


def _tt_component(G, alive, e0, det):
    """떼어 낸 도형을 점 하나로 줄여 본 연결 덩어리 (선 끝이 도형 변 위에서 끝나면 도형으로 들어간 것으로 본다).
    반환 (점들, 변들, 차수, 도형 {이름: 도형})."""
    A = G.adj(alive)
    deg1 = [n for n in A if len(A[n]) == 1]
    figs = {}
    for k, d in enumerate(det):
        att = [n for n in deg1 if _tt_on_poly(G.nodes[n], d[0], G.tol)]
        if att:
            figs[("F", k)] = d
            for n in att:
                A[n].append((("F", k), None)); A[("F", k)].append((n, None))
    u0 = G.edges[e0][0]
    seen_n, seen_e, st = {u0}, set(), [u0]
    while st:
        n = st.pop()
        for w, k in A[n]:
            if k is not None:
                seen_e.add(k)
            if w not in seen_n:
                seen_n.add(w); st.append(w)
    deg = {n: len(A[n]) for n in seen_n}
    return seen_n, seen_e, deg, {k: v for k, v in figs.items() if k in seen_n}


def _tt_pieces(G, es):
    """덩어리 변을 이어진 조각(점 목록)들로."""
    A = defaultdict(list)
    for k in es:
        u, v, _ = G.edges[k]
        A[u].append((v, k)); A[v].append((u, k))
    used, out = set(), []
    while len(used) < len(es):
        rest = {n for k in es if k not in used for n in G.edges[k][:2]}
        ends = [n for n in rest if sum(1 for w, k in A[n] if k not in used) == 1]
        cur = ends[0] if ends else min(rest, key=lambda n: G.nodes[n])
        order = [cur]
        while True:
            nxt = [(w, k) for w, k in A[cur] if k not in used]
            if not nxt:
                break
            w, k = nxt[0]
            used.add(k); order.append(w); cur = w
        out.append([G.nodes[n] for n in order])
    return out


def _tt_runs(pts, s):
    """점 목록 → 같은 직선 구간을 합친 [(시작, 끝, mm)]"""
    out, i = [], 0
    while i < len(pts) - 1:
        j = i + 1
        d0 = (pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]); L0 = math.hypot(*d0)
        while j + 1 < len(pts):
            d1 = (pts[j + 1][0] - pts[j][0], pts[j + 1][1] - pts[j][1]); L1 = math.hypot(*d1)
            if L1 > 0 and L0 > 0 and abs(d0[0] / L0 * d1[1] / L1 - d0[1] / L0 * d1[0] / L1) < 1e-4 and d0[0] * d1[0] + d0[1] * d1[1] > 0:
                j += 1
            else:
                break
        out.append((pts[i], pts[j], math.hypot(pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]) * s))
        i = j
    return out


def _tt_trace(G, rects, e0, clips=()):
    """시작 변 e0 에서 따라간 결과 dict."""
    s = G.s
    alive = [True] * len(G.edges)
    det = _tt_detach(G, rects, alive, e0)
    nodes, es, deg, figs = _tt_component(G, alive, e0, det)
    order = lambda n: (1, n[1], 0.0, 0.0) if isinstance(n, tuple) else (0, 0, G.nodes[n][0], G.nodes[n][1])
    branch = sorted((n for n in nodes if deg[n] > 2), key=order)          # 확인 자리 순서가 실행마다 같게
    ends = sorted((n for n in nodes if deg[n] == 1), key=order)
    L = sum(G.elen(e) for e in es) * s
    pieces = _tt_pieces(G, es)
    cl_ends = []
    for c in clips or ():
        x0, y0, x1, y1 = c["screen"]
        for n in ends:
            if isinstance(n, int):
                p = G.nodes[n]
                if min(abs(p[0] - x0), abs(p[0] - x1), abs(p[1] - y0), abs(p[1] - y1)) * s <= 5:
                    cl_ends.append(n)
    if branch:
        kind = "갈림"
    elif cl_ends:
        kind = "클립 절단"
    elif not ends:
        kind = "단순 고리"
    elif len(ends) == 2:
        kind = "한 줄"
    else:
        kind = "끊김"
    band = None
    if kind == "단순 고리" and not figs and len(pieces) == 1:
        rr = _tt_runs(pieces[0], s)
        if len(rr) == 5 and abs(rr[0][2] + rr[4][2] - rr[2][2]) < 2:        # 시작점이 변 중간이면 첫·끝 구간이 한 변
            rr = [(rr[4][0], rr[0][1], rr[0][2] + rr[4][2])] + rr[1:4]
        Ls = sorted(x[2] for x in rr)
        if len(rr) == 4 and abs(Ls[0] - Ls[1]) < 2 and abs(Ls[2] - Ls[3]) < 2 and Ls[0] <= 600:
            band = (Ls[0], Ls[2])
    return {"alive": alive, "det": det, "es": es, "branch": branch, "ends": ends, "deg": deg, "figs": figs,
            "L": L, "pieces": pieces, "kind": kind, "band": band, "cl_ends": cl_ends}


def _tt_frame_texts(ctx, f, lays, lst):
    """도곽 f 의 트렌치 글자들 [(글자, 종류, W)] → 기록 목록. lays: f.segments 순서의 레이어 또는 None."""
    s = ctx.info[id(f)]["s"]
    recs = []
    if lays is None:
        for t, kind, W in lst:
            recs.append({"f": f, "t": t, "kind": kind, "W": W, "s": s, "tip": None, "status": "레이어 정보 없음",
                         "why": "이 도곽 선의 레이어를 다시 읽지 못함(또는 1% 넘게 어긋남)"})
        return recs
    segs, sl = [], []
    for q, L in zip(f.segments, lays):
        if (q[0], q[1]) != (q[2], q[3]):
            segs.append(q); sl.append(L or "")
    Gs = _SegGrid(segs, 400.0 / s)
    gcache = {}
    for t, kind, W in lst:
        r = {"f": f, "t": t, "kind": kind, "W": W, "s": s, "tip": None, "status": "", "why": ""}
        recs.append(r)
        bx = _label_box(f, t)
        tip, path, llays, used, mode, why = _tt_leader(f, segs, sl, bx, s)
        r.update(tip=tip, lpath=path, mode=mode)
        if tip is None:
            r.update(status="지시선 못 찾음", why=why)
            continue
        near = []
        for d, i in Gs.near(tip[0], tip[1], 3000.0 / s):
            if i in used or sl[i] in llays or LEADER_LAYER_RE.search(sl[i]):
                continue
            near.append((d * s, sl[i], i))
        if not near:
            r.update(status="끝 둘레에 선 없음", why="지시선 끝 3m 안에 다른 선 없음")
            continue
        close = [x for x in near if x[0] <= TT_TIP_MM]
        if not close:
            r.update(status="끝이 선에 안 닿음", why=f"지시선 끝에서 가장 가까운 선 {near[0][0]:,.0f}mm({near[0][1]})", near=near[0])
            continue
        hl = sorted({x[1] for x in close})
        if len(hl) > 1:
            r.update(status="끝에 여러 레이어", why="지시선 끝 2mm 안에 여러 레이어 선: " + ", ".join(hl))
            continue
        HL = hl[0]
        hit = _tt_merge([segs[i] for _, _, i in close], s)
        if len(hit) > 1:
            r.update(status="끝에 여러 선", why=f"지시선 끝 2mm 안에 레이어 {HL} 의 서로 다른 직선 {len(hit)}개(어느 선인지 하나로 안 정해짐)")
            continue
        if HL not in gcache:
            mine = [segs[i] for i in range(len(segs)) if sl[i] == HL]
            lines = _tt_merge(mine, s)
            if len(lines) > TT_MAX_LINES:
                gcache[HL] = (None, len(lines))
            else:
                G = _TGraph(lines, s)
                gcache[HL] = (G, _tt_rects(G))
        G, rects = gcache[HL]
        if G is None:
            r.update(status="따라가지 않음", why=f"닿은 레이어 {HL} 의 직선이 {rects}개로 너무 많음(벽·마감 레이어 전체일 수 있음)", layer=HL)
            continue
        e0 = min(range(len(G.edges)), key=lambda e: _pt_seg(tip[0], tip[1], G.nodes[G.edges[e][0]] + G.nodes[G.edges[e][1]]))
        tr = _tt_trace(G, rects, e0, getattr(f, "clips", None))
        r.update(status="닿음", layer=HL, G=G, e0=e0, tr=tr, why=r.get("why", ""))
    return recs


def _tt_verdict(tr):
    nb, ne = len(tr["branch"]), len(tr["ends"])
    if tr["band"]:
        return f"좁은 닫힌 사각형 {_fmt(tr['band'][0])}×{_fmt(tr['band'][1])}(띠 윤곽: 둘레가 아니라 긴 변 {_fmt(tr['band'][1])}로 봄)"
    if tr["kind"] == "단순 고리":
        return "단순 고리(한 바퀴 돌아 시작점으로)"
    if tr["kind"] == "한 줄":
        return "양 끝이 있는 한 줄(끝이 진짜 끝인지, 그리다 끊긴 자리인지는 확인 못 함)"
    if tr["kind"] == "클립 절단":
        return f"도면 잘라 넣은 경계에서 끊김 {len(tr['cl_ends'])}곳"
    return f"갈림 {nb}곳, 끊긴 끝 {ne}곳" if nb else f"끊긴 끝 {ne}곳"


LAST_TREN = []          # v67: 레이어 이름 트렌치로 수량을 낸 (도곽, 선, 축척) — 그림 확인용
LAST_PROMOTED = []      # v67: 지시선 덩어리에서 수량을 낸 (도곽, G, 덩어리, mm) — 그림 확인용


def _trench_follow(ctx, frames_texts, r67=None):
    """_trench_follow_run 을 부름. v67 판독에서 오류가 나면 전역 목록을 비우고 앞 버전 방식 그대로."""
    LAST_TREN.clear()
    LAST_PROMOTED.clear()
    if r67 is not None:
        try:
            return _trench_follow_run(ctx, frames_texts, r67)
        except Exception as ex_:
            LAST_TREN.clear()
            LAST_PROMOTED.clear()
            rows, spots, notes, summ = _trench_follow_run(ctx, frames_texts, None)
            return rows, spots, notes, summ + f" (v67 지시선 판독 실패, 앞 방식으로: {ex_})"
    return _trench_follow_run(ctx, frames_texts, None)


def _trench_follow_run(ctx, frames_texts, r67=None):
    """v31 글자 지시선 따라가기 (후보만). frames_texts: [(도곽, [(글자, 종류, W)])].
    반환 (줄들, 확인 자리들, {id(글자): 안내 글}, 요약 글)."""
    need = [f for f, lst in frames_texts if lst]
    if not need:
        return [], [], {}, ""
    layers = _seg_layers_for(need)
    recs = []
    for f, lst in frames_texts:
        if lst:
            recs += _tt_frame_texts(ctx, f, layers.get(id(f)), lst)
    hits = [r for r in recs if r["status"] in ("닿음",)]
    # 같은 곳 묶기: 같은 도곽은 같은 덩어리(시작 변이 서로의 덩어리에 들어감), 다른 도곽(같은 층)은 _align 으로 끝을 옮겨 상대 덩어리 위(30mm)면 한 곳
    groups = []
    for r in hits:
        hit = None
        for gi, gr in enumerate(groups):
            q = gr[0]
            if q["layer"] != r["layer"] and q["f"] is r["f"]:
                continue
            if q["f"] is r["f"]:
                if r["e0"] in q["tr"]["es"] or q["e0"] in r["tr"]["es"]:
                    hit = gi; break
                continue
            fk = _floor_key(getattr(r["f"], "title", ""))
            if not fk or fk != _floor_key(getattr(q["f"], "title", "")):
                continue
            T, _d = _align(ctx, r["f"], q["f"])
            if T is None:
                continue
            X, Y = _tf(T, r["tip"][0], r["tip"][1])
            Gq = q["G"]
            if any(_pt_seg(X, Y, Gq.nodes[Gq.edges[e][0]] + Gq.nodes[Gq.edges[e][1]]) * q["s"] <= 30 for e in q["tr"]["es"]):
                hit = gi; break
        if hit is None:
            groups.append([r])
        else:
            groups[hit].append(r)
    rows, spots, notes = [], [], {}
    # v67 (자료추정.트렌치_지시선): 레이어 이름 트렌치 → 그 레이어 줄 / 조건을 다 갖춘 덩어리 → '지시선이 닿은 구간만' 수량
    LAST_PROMOTED.clear()
    used_layers, held, promo, in_layer = set(), {}, [], []
    if r67 is not None:
        from . import tren67 as T67
        lr, used_layers = T67.layer_rows(ctx, recs, r67)
        rows += lr
        covered = {x for f_, _, _ in LAST_TREN if id(f_) in ctx.info for x in ctx.info[id(f_)]["fl"]}
        rest = []
        for gr in groups:
            lay = gr[0]["layer"]
            gfl = set(ctx.info[id(gr[0]["f"])]["fl"]) if id(gr[0]["f"]) in ctx.info else set()
            if lay in used_layers and (not covered or not gfl or gfl & covered):
                in_layer.append(gr)          # 후보 줄은 만들지 않지만 닿은 닫힌 사각형(그레이팅 추정)은 남김
                continue
            if TRENCH_LAYER.search(lay):
                rest.append(gr)
                continue
            try:
                L, why = T67.judge(ctx, gr, layers, r67.get("_jog_mm", 200.0))
            except Exception as ex_:
                L, why = None, f"판정 실패: {ex_}"
            if L is None:
                held[id(gr)] = why
                rest.append(gr)
            else:
                promo.append((gr, L, why))
        # 같은 층의 건축 평면도에서 올린 것이 있으면 확대·부분 도면의 덩어리는 올리지 않음(같은 트렌치일 수 있음)
        floors_of = lambda g_: set(ctx.info[id(g_[0]["f"])]["fl"]) or {None}
        base_fl = {x for g_, _, _ in promo if T67.is_base_plan(g_[0]["f"]) for x in floors_of(g_)}
        for item in list(promo):
            if not T67.is_base_plan(item[0][0]["f"]) and floors_of(item[0]) & base_fl:
                promo.remove(item)
                held[id(item[0])] = "같은 층 건축 평면도에서 센 것이 있는 확대·부분 도면"
                rest.append(item[0])
        groups = rest
    counted = []                                       # (층, mm, 도곽): 같은 층을 다시 그린 도곽의 같은 길이(3% 안)는 한 번
    bytyp = defaultdict(list)
    for gr, L, why in promo:
        bytyp[(gr[0]["kind"], gr[0]["W"])].append((gr, L, why))
    for (kind, W), lst in sorted(bytyp.items(), key=lambda a: (a[0][0], a[0][1] or 0)):
        ev, tot, more = [], 0.0, False
        for gr, L, why in sorted(lst, key=lambda a: len(ctx.info[id(a[0][0]["f"])]["fl"])):
            r0 = gr[0]
            f = r0["f"]
            fls = list(ctx.info[id(f)]["fl"]) or [None]
            new = [x for x in fls if not any(a == x and b != id(f) and abs(L - c) <= 0.03 * max(L, c) for a, c, b in counted)]
            if not new:
                ev.append(f"{_ftitle(f)} 글자 '{r0['t'].text.strip()[:30]}' {_fmt(L)}mm 는 같은 층의 다른 도곽과 같은 길이라 다시 세지 않음")
                continue
            counted += [(x, L, id(f)) for x in fls]
            nfl = len(new)
            tot += L * nfl
            LAST_PROMOTED.append((f, r0["G"], r0["tr"], L, r0["tip"], r0["s"]))
            typ = any(re.search(r"TYP", x["t"].text, re.I) for x in gr)
            more = more or typ
            ev.append(f"{_ftitle(f)} 글자 '{r0['t'].text.strip()[:30]}' / 레이어 {r0['layer']} / {_fmt(L)}mm" + (f"×{nfl}층" if nfl > 1 else "")
                      + f" ({why})" + (" (TYP 표기: 같은 트렌치가 더 있을 수 있음)" if typ else ""))
        unread = [x for x in recs if x["status"] != "닿음" and x["W"] == W and x["kind"] == kind]
        if not tot:
            continue
        note = (f" 전체 길이는 이보다 김(" + ("TYP 표기, " if more else "") + (f"닿은 곳을 못 정한 글 {len(unread)}개" if unread else "지시선이 닿은 곳만") + ")")
        rows.append({"구분": "트렌치", "항목": f"{kind} W{W} · 지시선이 닿은 구간만, 일부 (확인 필요)", "규격": f"W={W} / 지시선이 닿은 구간만",
                     "단위": "M", "수량": _m(tot),
                     "근거": f"자료 추정 기준(근거: {r67.get('근거')}; 확신 보통~낮음) / 지시선 끝이 닿은 선을 같은 레이어로 따라간 구간만." + note + ": " + "; ".join(ev)})
    bykind = defaultdict(list)
    for k, gr in enumerate(groups, 1):
        bykind[(gr[0]["kind"], gr[0]["W"])].append((k, gr))
    grat = []
    for k, gr in enumerate(in_layer, len(groups) + 1):
        r0 = gr[0]
        f, G, tr, W = r0["f"], r0["G"], r0["tr"], r0["W"]
        if W:
            comp_pts = [G.nodes[n] for n in set(u for e in tr["es"] for u in G.edges[e][:2])]
            for poly, w, l, sh in tr["det"]:
                if abs(w - W) <= 2 and l >= 3 * w and any(_tt_on_poly(p, poly, G.tol) for p in comp_pts):
                    grat.append((k, f, poly, w, l))
    for (kind, W), lst in sorted(bykind.items(), key=lambda a: (a[0][0], a[0][1] or 0)):
        label = f"{kind} " + (f"W{W}" if W else "(W 없음)") + " (글자 지시선 근거, 후보·확인 필요)"
        ev = []
        for k, gr in lst:
            r0 = gr[0]
            f, G, tr, s = r0["f"], r0["G"], r0["tr"], r0["s"]
            L = tr["band"][1] if tr["band"] else tr["L"]
            L0 = L
            # v32: 덩어리 선분이 집수정 사각형 자신의 변(같은 레이어)이면 길이에서 뺀다. 다른 레이어의 집수정과 겹치면 빼지 않고 표시
            sump_txt = ""
            try:
                if not tr["band"]:
                    E_ = [(G.nodes[G.edges[e][0]][0], G.nodes[G.edges[e][0]][1], G.nodes[G.edges[e][1]][0], G.nodes[G.edges[e][1]][1]) for e in tr["es"]]
                    subs, flags = _chunk_sump_parts(_sump_polys_for(ctx, f), f, r0["layer"], E_, s)
                    if subs:
                        sub = sum(x[2] for x in subs)
                        sump_txt += (f" / 따라간 선 {_m(L)}m 중 집수정(" + ", ".join(f"{_fmt(it_['w'])}×{_fmt(it_['l'])}" + (", 집수정 후보 기준" if it_["status"] != "확정" else "")
                                                                          for _, it_, _ in subs)
                                     + f") 변 {_m(sub)}m 제외 → {_m(L - sub)}m")
                        for poly_, it_, Lo in subs:
                            c_ = _pg_center(poly_)
                            spots.append(_spot("집수정·트렌치 후보 변 제외", f, c_[0], c_[1],
                                               f"[후보 {k}] 덩어리에 남은 집수정 {_fmt(it_['w'])}×{_fmt(it_['l'])}({it_['status']}) 자신의 변 {_fmt(Lo)}mm 를 덩어리 길이에서 뺌",
                                               "확인 필요", f"후보{k} 집수정 변 {_m(Lo)}m 뺌", {"_path": list(poly_) + [poly_[0]]}))
                        L = L - sub
                    for poly_, it_, Lo in flags:
                        c_ = _pg_center(poly_)
                        sump_txt += f" / 집수정({_fmt(it_['w'])}×{_fmt(it_['l'])}, 레이어 {it_.get('layer') or '모름'}) 변과 겹치는 구간 {_m(Lo)}m(빼지 않음, 확인 필요)"
                        spots.append(_spot("집수정·트렌치 후보 겹침", f, c_[0], c_[1],
                                           f"[후보 {k}] 덩어리(레이어 {r0['layer']})가 다른 레이어로 그린 집수정 {_fmt(it_['w'])}×{_fmt(it_['l'])}({it_['status']}) 안·변 위를 "
                                           f"{_fmt(Lo)}mm 지남: 트렌치가 집수정 옆을 따로 지나는지 집수정에서 끊기는지 선만으로 모름. 빼지 않음",
                                           "확인 필요", f"후보{k} 집수정 겹침 {_m(Lo)}m", {"_path": list(poly_) + [poly_[0]]}))
            except Exception as ex_:
                sump_txt = f" / 집수정 겹침 확인 실패: {ex_}"
            fig_txt = []
            for key, d in tr["figs"].items():
                fig_txt.append(f"{_fmt(d[1])}×{_fmt(d[2])}")
            det_all = Counter(f"{_fmt(d[1])}×{_fmt(d[2])}" for d in tr["det"])
            caution = "" if TT_NAME_RE.search(r0["layer"]) else f" ※ 닿은 선의 레이어 '{r0['layer']}' 는 트렌치 이름 레이어가 아님(마감선·벽 등일 수 있음)"
            ev.append(f"[글자 트렌치 후보 {k}] {_ftitle(f)} 글자 '{r0['t'].text.strip()[:30]}'"
                      + (f" 외 {len(gr) - 1}개(" + ", ".join(f"{_ftitle(x['f'])} '{x['t'].text.strip()[:20]}'" for x in gr[1:]) + " — 같은 선을 가리켜 한 번만)" if len(gr) > 1 else "")
                      + f" / 지시선: {r0['mode']} / 끝이 닿은 선 레이어 {r0['layer']} / 따라간 덩어리 {_fmt(L0)}mm({_m(L0)}m)"
                      + f" / 판정: {_tt_verdict(tr)}"
                      + (f" / 떼어 낸 닫힌 사각형: " + ", ".join(f"{a} {n}개" for a, n in sorted(det_all.items())) if det_all else "")
                      + (f" (그중 선이 들어갔다 나오는 도형 {', '.join(fig_txt)})" if fig_txt else "") + sump_txt + caution
                      + (f" / 수량으로 안 올린 까닭: {held[id(gr)]}" if id(gr) in held else ""))
            for x in gr:
                notes[id(x["t"])] = f"후보 {k}"
            pieces = sorted(tr["pieces"], key=lambda p: -len(p))
            spots.append(_spot("트렌치 글자 후보(수량 아님)", f, r0["tip"][0], r0["tip"][1], ev[-1], "후보(확인 필요)",
                               f"트렌치 후보{k} {kind} {_m(L)}m", {"_path": pieces[0] if pieces else None}))
            for n in tr["branch"]:
                if isinstance(n, int):
                    p = G.nodes[n]
                    spots.append(_spot("트렌치 후보 갈림", f, p[0], p[1], f"[후보 {k}] 같은 레이어 선이 여기서 갈라짐: 어느 쪽이 트렌치인지 확인", "확인 필요",
                                       f"후보{k} 갈림"))
                else:
                    d = tr["figs"][n]
                    c = (sum(p[0] for p in d[0]) / 4, sum(p[1] for p in d[0]) / 4)
                    spots.append(_spot("트렌치 후보 갈림", f, c[0], c[1], f"[후보 {k}] 도형 {_fmt(d[1])}×{_fmt(d[2])} 에 선이 셋 이상 닿음", "확인 필요", f"후보{k} 갈림"))
            for n in tr["ends"]:
                if isinstance(n, int):
                    p = G.nodes[n]
                    spots.append(_spot("트렌치 후보 끊긴 끝", f, p[0], p[1], f"[후보 {k}] 같은 레이어 선이 여기서 끝남: 이 선도 트렌치인지 확인", "확인 필요",
                                       f"후보{k} 끝"))
            # 그레이팅 추정: 따라간 덩어리에 닿아 있고 짧은 변이 W 와 같은 닫힌 사각형 (안쪽에 겹쳐 그린 작은 사각형은 같은 것)
            if W:
                comp_pts = [G.nodes[n] for n in set(u for e in tr["es"] for u in G.edges[e][:2])]
                for poly, w, l, sh in tr["det"]:
                    if abs(w - W) > 2 or l < 3 * w:
                        continue
                    if not any(_tt_on_poly(p, poly, G.tol) for p in comp_pts):
                        continue
                    grat.append((k, f, poly, w, l))
        rows.append({"구분": "트렌치", "항목": label, "규격": f"글자 {kind}" + (f" W={W}" if W else ""), "단위": "M", "수량": None,
                     "근거": "글자 지시선 끝이 한 선에 닿은 곳만, 그 선과 같은 레이어로 이어진 선을 따라감(겹친 선 한 번, T자·교차는 갈림, "
                             "집수정 같은 닫힌 사각형은 떼고 본선과 공유하는 변은 남김). v31 에서는 수량으로 올리지 않음(트렌치가 아닌 레이어가 "
                             "조건을 통과한 예가 있어 사람이 확인): " + "; ".join(ev)})
    if grat:
        c = Counter((round(w), round(l)) for _, _, _, w, l in grat)
        ev = []
        for (w, l), n in sorted(c.items()):
            ev.append(f"{_fmt(w)}×{_fmt(l)}, {n}곳, 긴 변 합 {l * n / 1000:.2f}m")
        for k, f, poly, w, l in grat:
            cx, cy = sum(p[0] for p in poly) / 4, sum(p[1] for p in poly) / 4
            spots.append(_spot("그레이팅 트렌치(추정)", f, cx, cy, f"[후보 {k}] 덩어리에 닿은 닫힌 사각형 {_fmt(w)}×{_fmt(l)} (짧은 변 = 글자 W)",
                               "추정(확인 필요)", f"그레이팅 추정 {_fmt(w)}×{_fmt(l)}", {"_path": list(poly) + [poly[0]]}))
        rows.append({"구분": "트렌치", "항목": "그레이팅 트렌치(추정, 확인 필요)", "규격": ", ".join(f"{_fmt(w)}×{_fmt(l)}" for (w, l) in sorted(c)),
                     "단위": "M", "수량": None,
                     "근거": "글자 트렌치 후보 덩어리에 닿아 있고 짧은 변이 글자 W 와 같은 닫힌 사각형(안쪽에 겹쳐 그린 작은 사각형은 같은 것으로 한 번만): "
                             + "; ".join(ev) + ". 그레이팅이라는 것은 추정(사용자 말 2026-11-28: 그레이팅 같은 걸 깐 것 같다). 수량은 비움" + (" / 레이어 이름 트렌치 줄의 길이와 겹칠 수 있음" if in_layer else "")})
    miss = [r for r in recs if r["status"] != "닿음"]
    summ = (f"v31 지시선 끝 선 따라가기: 글자 {len(recs)}개 중 끝이 한 선에 닿은 것 {len(hits)}개 → 같은 곳 묶어 후보 {len(groups)}곳"
            + (" (→ 줄 '" + "', '".join(r['항목'] for r in rows) + "')" if rows else "")
            + (f"; 닿지 않음 {len(miss)}개: " + "; ".join(f"{_ftitle(r['f'])} '{r['t'].text.strip()[:20]}' {r['status']}({r['why']})" for r in miss) if miss else ""))
    return rows, spots, notes, summ


# ---------------------------------------------------------------------------------------------------------
# v32 (2026-11-28): 집수정 뚜껑. 사용자 기준 "집수정은 그레이팅 뚜껑이고 트렌치가 아니다"(2026-11-28).
# 조사: docs/조사_집수정_2026-11-28/조사.md, 검토: docs/검토_2026-11-28_집수정.md.
#   확정: 글자(집수정·SUMP PIT)의 지시선 끝이 닿은 닫힌 사각형 / 이름에 SUMP·집수정 이 든 레이어의 닫힌 사각형(외곽 하나).
#   후보: 지시선이 없고(찾지 못함), 글자를 감싸거나 1m 안의 X표 사각형(두 대각선이 맞은편 꼭짓점을 이음)이 정확히 하나.
#         기둥·개구부 레이어면 보류(못 가림). 지시선이 있는데 끝을 못 읽은 글자는 후보로 낮추지 않는다.
#   못 가림: 그 밖. 확인 자리에만.
#   크기 범위는 조건으로 쓰지 않는다.
#   층마다 그 층 전체를 덮는 평면도 한 장(기준 도곽)으로 센다. 다른 도곽(확대평면도 등)의 확정 집수정은 기준 도곽의 같은 자리·크기
#   사각형과 맞으면 같은 것으로 한 번만, 못 맞추면 확인 자리로.
SUMP_TXT = re.compile(r"집\s*수\s*정|SUMP\s*PIT", re.I)
SUMP_LAYER = re.compile(r"SUMP|집\s*수\s*정", re.I)
SUMP_MAT = re.compile(r"[^\s,/()]*(?:그레이?팅|GRATING|체크\s*플레이트|CHECK(?:ER|ED)?\s*PLATE|무늬\s*강판)[^\s,/()]*", re.I)
SUMP_BLOCK_LAY = re.compile(r"COL|기둥|OPEN|개구|면적|HAT|해치|STR|구조|DUCT|덕트|ELEV|E/V|(^|[-_ $])EV($|[-_ ])", re.I)
SUMP_DETAIL = re.compile(r"상세|단면|DETAIL|SECTION", re.I)
SUMP_NOFULL = re.compile(r"확대|부분|상세|코어|코아|계단|램프|화장실")
SUMP_SIZE_RE = re.compile(r"(\d[\d,]{2,5})\s*[xX×*]\s*(\d[\d,]{2,5})(?:\s*[xX×*]\s*(\d[\d,]{2,5}))?")
SUMP_MAT_DEFAULT = "그레이팅(사용자 기준 2026-11-28, 도면 표기 없음)"
SUMP_NEAR_MM = 1000.0          # 후보: 글자에서 X표 사각형까지
SUMP_EDGE_MM = 5.0             # 지시선 끝이 사각형 변 위로 보는 거리
SUMP_MATCH_MM = 300.0          # 다른 도곽 집수정을 기준 도곽 사각형과 맞출 때 중심 거리
SUMP_SIZE_TOL = 0.03           # 크기 맞춤 허용(3%, 최소 30mm)
SUMP_JARYO_HEAD = "자료 추정 기준"


def _sump_jaryo(ctx):
    """v44: rules '자료추정'.'집수정' 설정(꺼져 있으면 None). trench_rows 가 ctx.jaryo 에 rules '자료추정' 묶음을 넣는다."""
    R = getattr(ctx, "jaryo", None)
    if not isinstance(R, dict) or not R.get("사용"):
        return None
    r = R.get("집수정")
    if not isinstance(r, dict) or not r.get("사용", True):
        return None
    return r


def _pg_ccw(poly):
    a = sum(poly[k][0] * poly[(k + 1) % 4][1] - poly[(k + 1) % 4][0] * poly[k][1] for k in range(4))
    return list(poly) if a > 0 else list(poly)[::-1]


def _pg_inside(poly, x, y, tol=0.0):
    P = _pg_ccw(poly)
    for k in range(4):
        a, b = P[k], P[(k + 1) % 4]
        if (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) < -tol * math.hypot(b[0] - a[0], b[1] - a[1]):
            return False
    return True


def _pg_bdist(poly, x, y):
    return min(_pt_seg(x, y, (poly[k][0], poly[k][1], poly[(k + 1) % 4][0], poly[(k + 1) % 4][1])) for k in range(4))


def _pg_dist(poly, x, y):
    return 0.0 if _pg_inside(poly, x, y) else _pg_bdist(poly, x, y)


def _pg_center(poly):
    return (sum(p[0] for p in poly) / 4, sum(p[1] for p in poly) / 4)


def _seg_on_poly_len(q, poly, tol):
    """선 q 중 사각형 변 위(변과 같은 직선, 거리 tol 안)에 놓인 길이(도면 단위)."""
    tot = 0.0
    for k in range(4):
        a, b = poly[k], poly[(k + 1) % 4]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L <= 0:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        d0 = abs(-(q[0] - a[0]) * uy + (q[1] - a[1]) * ux)
        d1 = abs(-(q[2] - a[0]) * uy + (q[3] - a[1]) * ux)
        if d0 > tol or d1 > tol:
            continue
        t0 = (q[0] - a[0]) * ux + (q[1] - a[1]) * uy
        t1 = (q[2] - a[0]) * ux + (q[3] - a[1]) * uy
        lo, hi = max(min(t0, t1), 0.0), min(max(t0, t1), L)
        if hi > lo:
            tot += hi - lo
    return tot


def _seg_in_poly_len(q, poly, tol):
    """선 q 중 사각형 안(변 포함, tol 만큼 넓힘)에 든 길이(도면 단위). 볼록 다각형 자르기."""
    P = _pg_ccw(poly)
    x0, y0, x1, y1 = q[:4]
    dx, dy = x1 - x0, y1 - y0
    t_lo, t_hi = 0.0, 1.0
    for k in range(4):
        a, b = P[k], P[(k + 1) % 4]
        ex, ey = b[0] - a[0], b[1] - a[1]
        L = math.hypot(ex, ey)
        if L <= 0:
            continue
        nx, ny = -ey / L, ex / L                      # 안쪽 법선 (반시계)
        f0 = nx * (x0 - a[0]) + ny * (y0 - a[1]) + tol
        fd = nx * dx + ny * dy
        if abs(fd) < 1e-15:
            if f0 < 0:
                return 0.0
            continue
        t = -f0 / fd
        if fd > 0:
            t_lo = max(t_lo, t)
        else:
            t_hi = min(t_hi, t)
        if t_lo >= t_hi:
            return 0.0
    return (t_hi - t_lo) * math.hypot(dx, dy)


def _x_marked(poly, segs, s, tol_mm=30.0, need=0.9):
    """사각형의 두 대각선(맞은편 꼭짓점을 잇는 선)이 각각 need 이상 그려져 있나. segs: [(q, 레이어)]. 반환 (참/거짓, 덮힘 두 개, 대각선 레이어들)."""
    cov, lays = [], set()
    tol = tol_mm / s
    for a, b in ((poly[0], poly[2]), (poly[1], poly[3])):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L <= 0:
            return False, (0, 0), set()
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        iv = []
        for q, Lr in segs:
            if _pt_seg(q[0], q[1], (a[0], a[1], b[0], b[1])) <= tol and _pt_seg(q[2], q[3], (a[0], a[1], b[0], b[1])) <= tol:
                t0 = (q[0] - a[0]) * ux + (q[1] - a[1]) * uy
                t1 = (q[2] - a[0]) * ux + (q[3] - a[1]) * uy
                lo, hi = max(0.0, min(t0, t1)), min(L, max(t0, t1))
                if hi - lo > 0.05 * L:
                    iv.append((lo, hi)); lays.add(Lr or "")
        iv.sort()
        tot, cur = 0.0, None
        for lo, hi in iv:
            if cur is None or lo > cur[1]:
                if cur:
                    tot += cur[1] - cur[0]
                cur = [lo, hi]
            else:
                cur[1] = max(cur[1], hi)
        if cur:
            tot += cur[1] - cur[0]
        cov.append(tot / L)
    return min(cov) >= need, tuple(cov), lays


def _sump_rects(segs, s, min_mm=300.0, max_mm=6000.0, lay_ok=None):
    """[(q, 레이어)] → 레이어별 닫힌 직사각형 [(꼭짓점4, 짧은 변 mm, 긴 변 mm, 레이어)] (같은 자리·크기는 하나)."""
    by = defaultdict(list)
    for q, L in segs:
        if (q[0], q[1]) == (q[2], q[3]):
            continue
        if lay_ok is not None and not lay_ok(L or ""):
            continue
        by[L or ""].append(q)
    out, seen = [], set()
    for L, qs in by.items():
        lines = _tt_merge(qs, s)
        if len(lines) > TT_MAX_LINES * 3:
            continue
        G = _TGraph(lines, s)
        for poly, w, l in _tt_rects(G, min_mm, max_mm):
            c = _pg_center(poly)
            key = (round(c[0] * s / 5), round(c[1] * s / 5), round(w / 5), round(l / 5), L)
            if key in seen:
                continue
            seen.add(key)
            out.append((poly, w, l, L))
    return out


def _pg_contains(big, small, tol):
    return all(_pg_inside(big, p[0], p[1], tol) for p in small)


def _size_eq(a, b):
    return abs(a - b) <= max(30.0, SUMP_SIZE_TOL * max(a, b))


class _SumpFrame:
    """도곽 하나의 집수정 찾기 결과."""
    def __init__(self, f, s, lays_ok):
        self.f, self.s, self.lays_ok = f, s, lays_ok
        self.items = []          # {poly, w, l, layer, status(확정/후보), how, texts, spec, mat, x}
        self.unk = []            # 못 가림 글자 {x, y, text, why}
        self.notes = []


def _sump_text_box_dist(poly, bx):
    """사각형과 글자 상자 사이 거리(도면 단위). 글자 중심이 사각형 안이면 0."""
    cx, cy = (bx.x0 + bx.x1) / 2, (bx.y0 + bx.y1) / 2
    if _pg_inside(poly, cx, cy):
        return 0.0
    d = min(math.hypot(max(bx.x0 - p[0], 0, p[0] - bx.x1), max(bx.y0 - p[1], 0, p[1] - bx.y1)) for p in poly)
    for p in ((bx.x0, bx.y0), (bx.x1, bx.y0), (bx.x0, bx.y1), (bx.x1, bx.y1), (cx, cy)):
        d = min(d, _pg_dist(poly, *p))
    return d


def _sump_mat_spec(bx, f=None):
    """글자 묶음의 재질(그레이팅·체크플레이트 등 원문)과 집수정 표기 규격. f 가 있으면 묶음 바로 위·아래 줄(글자 높이 3배 안,
    가로로 겹치거나 왼쪽 끝이 맞는 같은 방향 글자)의 재질 글자도 본다(R현장: 'SUMP PIT (1200X1200X2000)' 아래 '아연도스틸그레이팅')."""
    txt = getattr(bx, "text", "") or ""
    if f is not None:
        h = getattr(bx, "size", None) or max(bx.y1 - bx.y0, 1e-9)
        mem = {id(m) for m in getattr(bx, "members", [bx])}
        for u in f.texts:
            if id(u) in mem or getattr(u, "angle", 0) != getattr(bx, "angle", 0) or not SUMP_MAT.search(u.text or ""):
                continue
            gap = max(u.y0 - bx.y1, bx.y0 - u.y1)
            if -0.2 * h <= gap <= 3.0 * h and (abs(u.x0 - bx.x0) < 3.0 * h or min(u.x1, bx.x1) - max(u.x0, bx.x0) > 0):
                txt += " " + u.text
    mats = []
    for m in SUMP_MAT.finditer(txt):
        v = m.group(0).strip()
        if v and v not in mats:
            mats.append(v)
    sp = SUMP_SIZE_RE.search(txt)
    spec = None
    if sp:
        spec = "×".join(g.replace(",", "") for g in sp.groups() if g)
    return mats, spec


def _sump_expand(rects, chosen, s, segs):
    """고른 사각형을 감싸는 집수정 외곽(같은 집수정의 격자 뚜껑·안쪽 테두리를 하나로): SUMP 레이어(3배 안) 또는 X표(1.5배 안)."""
    poly, w, l, L = chosen
    best = chosen
    for r in rects:
        if r is chosen or r[2] * r[1] <= best[2] * best[1]:
            continue
        if not _pg_contains(r[0], poly, 2.0 / s):
            continue
        if SUMP_LAYER.search(r[3] or "") and r[2] <= 3.0 * l:
            best = r
        elif r[2] <= 1.5 * l and _x_marked(r[0], segs, s)[0]:
            best = r
    return best


def _sump_frame(ctx, f, lays):
    """도곽 f 의 집수정. lays: f.segments 순서 레이어 목록 또는 None(레이어 모름: 모든 선을 한 레이어로 보고 찾는다)."""
    s = ctx.info[id(f)]["s"] if id(f) in ctx.info else _scale(f)[0]
    res = _SumpFrame(f, s, lays is not None)
    segs, sl = [], []
    for i, q in enumerate(f.segments):
        if (q[0], q[1]) != (q[2], q[3]):
            segs.append(q); sl.append((lays[i] if lays is not None else "") or "")
    grid = _SegGrid(segs, 400.0 / s)

    def local(x, y, R_mm, skip=()):
        return [(segs[i], sl[i]) for d, i in grid.near(x, y, R_mm / s) if i not in skip]
    res.local = local
    found = []
    # 1) 글자
    done = set()
    for t in f.texts:
        if id(t) in done or not SUMP_TXT.search(t.text or ""):
            continue
        bx = _label_box(f, t)
        for m in getattr(bx, "members", [t]):
            done.add(id(m))
        text = (getattr(bx, "text", None) or t.text).strip()
        if SUMP_DETAIL.search(text) or len(text) > 40:
            res.notes.append(f"'{text[:30]}'(상세·주기 글자, 세지 않음)")
            continue
        mats, spec = _sump_mat_spec(bx, f)
        cx, cy = (bx.x0 + bx.x1) / 2, (bx.y0 + bx.y1) / 2
        tip, path, llays, used, mode, why = _tt_leader(f, segs, sl, bx, s)
        base = {"texts": [text], "mat": mats, "spec": spec, "tx": (cx, cy)}
        tip_why = None
        if tip is not None:
            loc = [(q, L) for q, L in local(tip[0], tip[1], 2500.0, set(used)) if not (L and L in llays) and not LEADER_LAYER_RE.search(L or "")]
            rects = _sump_rects(loc, s, 300.0, 6000.0)
            on = [r for r in rects if _pg_bdist(r[0], *tip) * s <= SUMP_EDGE_MM]
            if not on:
                on = [r for r in rects if _pg_inside(r[0], tip[0], tip[1], SUMP_EDGE_MM / s)]
            if not on:
                # 끝에 사각형이 없다: 아래에서 글자가 X표 사각형 안에 있거나 '지시선'이 그 사각형 자신의 선인 경우만 후보로 본다
                tip_why = "지시선 끝에 닫힌 사각형 없음"
                why = tip_why
        if tip is not None and tip_why is None:
            on.sort(key=lambda r: (not _x_marked(r[0], loc, s)[0], r[1] * r[2]))
            r = _sump_expand(rects, on[0], s, loc)
            if res.lays_ok and SUMP_BLOCK_LAY.search(r[3] or "") and not SUMP_LAYER.search(r[3] or ""):
                # 지시선 끝이 기둥·개구부 레이어 사각형에 닿음(지시선을 잘못 따라갔거나 다른 것을 가리킴) → 확정하지 않는다
                res.unk.append({"x": tip[0], "y": tip[1], "text": text,
                                "why": f"지시선 끝이 닿은 사각형 {_fmt(r[1])}×{_fmt(r[2])} 의 레이어 '{r[3]}' 가 기둥·개구부 쪽이라 보류"})
                continue
            found.append(dict(base, poly=r[0], w=r[1], l=r[2], layer=r[3], status="확정", how="글자 지시선 끝이 닿은 사각형",
                              x=_x_marked(r[0], loc, s)[0], tip=tip))
            continue
        # 지시선 없음/못 읽음
        loc = local(cx, cy, SUMP_NEAR_MM + max(bx.x1 - bx.x0, bx.y1 - bx.y0) * s / 2 + 3000.0)
        rects = _sump_rects(loc, s, 300.0, 6000.0)
        xr = []
        for r in rects:
            d = _sump_text_box_dist(r[0], bx) * s
            if d <= SUMP_NEAR_MM:
                ok, cov, dl = _x_marked(r[0], loc, s)
                if ok:
                    xr.append((d, r))
        # 같은 집수정을 겹쳐 그린 안쪽 사각형(안쪽 테두리·해치)은 바깥 하나로
        outer = [x for x in xr if not any(y is not x and y[1][2] * y[1][1] > x[1][2] * x[1][1] and _pg_contains(y[1][0], x[1][0], 2.0 / s)
                                          and y[1][2] <= 1.5 * x[1][2] for y in xr)]
        no_leader = why.startswith("지시선 못 찾음") and not path
        enclosed = [x for x in outer if x[0] == 0.0 and _pg_inside(x[1][0], cx, cy)]
        own_line = False
        if not no_leader and path and len(path) >= 2:
            # 지시선으로 잡힌 첫 선이 바로 옆 X표 사각형 자신의 변·대각선이면 지시선이 아니다(사각형 선을 지시선으로 오인)
            a_, b_ = path[0], path[1]
            for d_, r in xr:
                P_ = r[0]
                lines = [(P_[k], P_[(k + 1) % 4]) for k in range(4)] + [(P_[0], P_[2]), (P_[1], P_[3])]
                if any(_pt_seg(a_[0], a_[1], (u[0], u[1], v[0], v[1])) * s <= 2 and _pt_seg(b_[0], b_[1], (u[0], u[1], v[0], v[1])) * s <= 2
                       for u, v in lines):
                    own_line = True
                    break
        if own_line:
            no_leader = True
        if not no_leader and not enclosed:
            if tip_why:
                res.unk.append({"x": tip[0], "y": tip[1], "text": text, "why": tip_why})
            else:
                res.unk.append({"x": cx, "y": cy, "text": text, "why": f"지시선을 찾았으나 끝을 못 읽음({why}) — 후보로 낮추지 않음"})
            continue
        pick = enclosed if (enclosed and not no_leader) else outer
        JL = _sump_jaryo(ctx)
        loose = JL is not None and bool(JL.get("글밖_X표_하나")) and no_leader and not enclosed
        if loose and len(pick) > 1:
            # v68: 가까운 X표 사각형이 여럿이어도 정사각형이 하나뿐이면 그것(긴 X표는 개구부·주차칸)
            sq_ = [x for x in pick if abs(x[1][1] - x[1][2]) <= float(JL.get("정사각형_허용비", 0.03) or 0) * max(x[1][1], x[1][2])]
            if len(sq_) == 1:
                pick = sq_
        if len(pick) != 1:
            res.unk.append({"x": cx, "y": cy, "text": text,
                            "why": ("글자 1m 안에 X표 사각형 없음" if not pick else f"글자 1m 안에 X표 사각형 {len(pick)}개(어느 것인지 못 정함)")
                                   + ("" if no_leader else f"; 지시선: {why}")})
            continue
        d, r = pick[0]
        if res.lays_ok and SUMP_BLOCK_LAY.search(r[3] or ""):
            res.unk.append({"x": cx, "y": cy, "text": text, "why": f"가까운 X표 사각형 {_fmt(r[1])}×{_fmt(r[2])} 의 레이어 '{r[3]}' 가 기둥·개구부 쪽이라 보류"})
            continue
        how = (("글자가 X표 사각형 안에 있음" if _pg_inside(r[0], cx, cy) or _sump_jaryo(ctx) is None else "글자 상자가 X표 사각형에 닿음(글자 중심은 밖)")
               if d == 0.0 else f"지시선 없음, 글자에서 {_fmt(d)}mm 의 X표 사각형 하나") \
            + (f" (지시선으로 잡힌 선이 그 X표 사각형 자신의 선: '{why}')" if own_line else "") \
            + ("" if no_leader else f" (지시선 판정 '{why}' 는 사각형 선 때문일 수 있음)")
        st, jr = "후보", False
        JR = _sump_jaryo(ctx)
        if JR is not None and d == 0.0 and _pg_inside(r[0], cx, cy):
            # v44 자료 추정 기준(23번): 글자 중심이 X표 (정)사각형 안이면 확정. 1m 안 하나뿐인 것은 후보 그대로.
            # 글자가 X표 안에 있으면 대각선이 글자를 지나 '지시선'(갈라짐·끝에 사각형 없음)으로 잡힌다. 다만 지시선 끝을 읽었고
            # 그 끝이 이 사각형에서 멀면(반 변 넘게) 다른 것을 가리키는 진짜 지시선일 수 있어 후보로 둔다
            sq = abs(r[1] - r[2]) <= float(JR.get("정사각형_허용비", 0.03) or 0) * max(r[1], r[2])
            far_tip = tip is not None and _pg_dist(r[0], tip[0], tip[1]) * s > 0.5 * max(r[1], r[2])
            if far_tip:
                how += f" (지시선 끝이 이 사각형에서 {_fmt(_pg_dist(r[0], tip[0], tip[1]) * s)}mm 떨어져 자료 추정 기준 확정에서 뺌)"
            elif sq or not JR.get("정사각형만", True):
                st, jr = "확정", True
                how += f" → 확정: {SUMP_JARYO_HEAD}(근거: {JR.get('근거') or '글자를 감싼 X표 사각형'})"
            else:
                how += f" (정사각형이 아니라 자료 추정 기준 확정에서 뺌: {_fmt(r[1])}×{_fmt(r[2])})"
        lo = False
        if st == "후보" and loose and abs(r[1] - r[2]) <= float(JR.get("정사각형_허용비", 0.03) or 0) * max(r[1], r[2]):
            from .sump68 import loose_block
            stop = loose_block(f, r[0], bx, s, r[1])
            if stop:
                how += f" (글 밖 X표 하나 확정에서 뺌: {stop})"
            else:
                st, jr, lo = "확정", True, True
                how += f" → 확정: {SUMP_JARYO_HEAD}(근거: 지시선 없이 글 1m 안에 X표 정사각형이 하나뿐)"
        found.append(dict(base, poly=r[0], w=r[1], l=r[2], layer=r[3], status=st, how=how, x=True, tip=None, jaryo=jr, loose=lo))
    # 2) 집수정 이름 레이어 (글자 없어도)
    if res.lays_ok:
        sidx = [i for i, L in enumerate(sl) if SUMP_LAYER.search(L)]
        if sidx:
            ssegs = [(segs[i], sl[i]) for i in sidx]
            rects = _sump_rects(ssegs, s, 300.0, 6000.0)
            outer = [r for r in rects if not any(o is not r and o[1] * o[2] > r[1] * r[2] and _pg_contains(o[0], r[0], 2.0 / s) for o in rects)]
            for r in outer:
                loc = local(*_pg_center(r[0]), max(r[2], 500.0))
                found.append({"texts": [], "mat": [], "spec": None, "poly": r[0], "w": r[1], "l": r[2], "layer": r[3], "status": "확정",
                              "how": f"레이어 '{r[3]}'(이름에 SUMP·집수정)의 닫힌 사각형 외곽", "x": _x_marked(r[0], loc, s)[0], "tip": None})
    # 3) 같은 집수정 합치기 (여러 글자가 같은 사각형, 글자 사각형과 레이어 사각형): 한쪽이 다른 쪽을 감싸면(3배 안) 바깥 것으로
    rank = {"확정": 0, "후보": 1}
    merged = []
    for it in sorted(found, key=lambda a: -(a["w"] * a["l"])):
        hit = None
        for m in merged:
            if (_pg_contains(m["poly"], it["poly"], 2.0 / s) and m["l"] <= 3.0 * it["l"]) or \
                    (math.hypot(*(a - b for a, b in zip(_pg_center(m["poly"]), _pg_center(it["poly"])))) * s <= 50 and _size_eq(m["w"], it["w"]) and _size_eq(m["l"], it["l"])):
                hit = m; break
        if hit is None:
            merged.append(dict(it, hows=[it["how"]]))
        else:
            for k in ("texts", "mat"):
                for v in it[k]:
                    if v not in hit[k]:
                        hit[k].append(v)
            hit["spec"] = hit["spec"] or it["spec"]
            if it["how"] not in hit["hows"]:
                hit["hows"].append(it["how"])
            if rank[it["status"]] < rank[hit["status"]]:
                hit["status"] = it["status"]
                hit["jaryo"] = bool(it.get("jaryo"))
            elif it["status"] == "확정" and not it.get("jaryo"):
                hit["jaryo"] = False            # 지시선·레이어로도 확정된 같은 뚜껑: 자료 추정 기준이 아니다(한 개만)
    res.items = merged
    # 같은 자리에 겹쳐 쓴 같은 글자(복사된 글자 객체)의 못 가림은 한 번만
    seen_u, uq = set(), []
    for u in res.unk:
        k_ = (round(u["x"] * s), round(u["y"] * s), u["text"])
        if k_ not in seen_u:
            seen_u.add(k_); uq.append(u)
    res.unk = uq
    return res


def _align_any(ctx, fa, fb):
    """fa → fb 변환 (축척 값이 달라도). 반환 (함수 p→p' 또는 None, 설명, 크기 배율).
    크기 배율: fa 에서 잰 mm(×sa) 를 fb 의 mm(×sb) 로 바꾸는 값. 축척 값이 다르면 치수 비율로 키운 그림과 그대로(1:1) 둔 그림을
    둘 다 맞춰 보고, 검산을 통과한 쪽을 쓴다(R현장확대-1 처럼 치수 비율 1.03 이 나왔지만 그림은 평면도와 1:1 로 겹치는 도곽이 있다)."""
    key = ("align_any", id(fa), id(fb))
    if key in ctx._off_cache:
        return ctx._off_cache[key]
    sa = ctx.info[id(fa)]["s"] if id(fa) in ctx.info else _scale(fa)[0]
    sb = ctx.info[id(fb)]["s"] if id(fb) in ctx.info else _scale(fb)[0]
    if abs(sa - sb) <= 1e-6:
        T, d = _align(ctx, fa, fb)
        res = ((lambda p, T=T: _tf(T, p[0], p[1])) if T is not None else None, d, 1.0)
    else:
        tries = []
        for k in (sa / sb, 1.0):
            class _P:
                pass

            class _Tx:
                def __init__(self, t, k=k):
                    self.text, self.cx, self.cy = t.text, t.cx * k, t.cy * k
            P = _P()
            P.segments = [(q[0] * k, q[1] * k, q[2] * k, q[3] * k) for q in fa.segments]
            P.texts = [_Tx(t) for t in fa.texts]
            try:
                sh = _shift(P, fb, sb)
            except Exception:
                sh = None
            if sh is None:
                tries.append((None, f"도곽 그림 {k:g}배: 위치 맞추기에 쓸 긴 선이 모자람", k))
                continue
            v, v2 = sh["votes"], sh["second"]
            lm = _landmarks(P, fb, sh["T"], sb, ctx.boiler)
            nt = len(lm)
            lm = lm + _line_regions(P, fb, sh["T"], sb)
            far = 0.0
            for i in range(len(lm)):
                for j in range(i + 1, len(lm)):
                    far = max(far, math.hypot(lm[i][1][0] - lm[j][1][0], lm[i][1][1] - lm[j][1][1]) * sb)
            desc = f"축척 값 {sa:g}/{sb:g}, 도곽 그림 {k:g}배로 맞춤: 위치 맞추기 표 {v}/{v2}, 같은 글자 {nt}곳, 맞는 선 묶음 {len(lm) - nt}구역"
            if (v2 and v < SHIFT_RATIO * v2) or len(lm) < 2 or far < LANDMARK_APART_MM:
                tries.append((None, desc + " — 검산 안 됨", k))
            else:
                T = sh["T"]
                tries.append(((lambda p, T=T, k=k: _tf(T, p[0] * k, p[1] * k)), desc, k))
        ok = [t for t in tries if t[0] is not None]
        if len(ok) == 1:
            fn, desc, k = ok[0]
            res = (fn, desc + (" (치수 비율과 달리 그림은 1:1 — 이 도곽 축척 값 확인 필요)" if k == 1.0 else ""), k * sb / sa)
        elif len(ok) > 1:
            res = (None, "두 배율 모두 맞아 어느 쪽인지 못 정함: " + "; ".join(t[1] for t in ok), 1.0)
        else:
            res = (None, "; ".join(t[1] for t in tries), 1.0)
    ctx._off_cache[key] = res
    return res


def _sump_find_in(sf, poly_mm_center, w, l):
    """기준 도곽 결과 sf 에서 (중심, 크기)가 맞는 것: 이미 찾은 집수정 또는 같은 크기 닫힌 사각형. 반환 ('item', it) / ('rect', r) / None."""
    s = sf.s
    cx, cy = poly_mm_center
    for it in sf.items:
        c = _pg_center(it["poly"])
        if math.hypot(c[0] - cx, c[1] - cy) * s <= SUMP_MATCH_MM and \
                ((_size_eq(it["w"], w) and _size_eq(it["l"], l)) or (_size_eq(it["w"], l) and _size_eq(it["l"], w))):
            return ("item", it)
    loc = sf.local(cx, cy, max(l, 500.0) + SUMP_MATCH_MM)
    best = None
    for r in _sump_rects(loc, s, 300.0, 6000.0):
        c = _pg_center(r[0])
        d = math.hypot(c[0] - cx, c[1] - cy) * s
        if d <= SUMP_MATCH_MM and _size_eq(r[1], w) and _size_eq(r[2], l) and (best is None or d < best[0]):
            best = (d, r)
    return ("rect", best[1]) if best else None


def _sump_survey(ctx):
    """현장 전체 집수정 찾기 → ctx.sump (결과 dict). 트렌치 글자 유무와 무관하게 금속 평면 도곽 전부."""
    out = {"frames": {}, "floors": [], "nofloor": [], "unk": [], "notes": []}
    need = []
    for f in ctx.frames:
        if any(SUMP_TXT.search(t.text or "") for t in f.texts):
            need.append(f)
    try:
        from .. import dxf_source as _ds
        srcs = set(_ds.SEG_LAYERS)
    except Exception:
        srcs = set()
    lay_all = _seg_layers_for([f for f in ctx.frames if getattr(f, "source", None) in srcs] + need)
    for f in ctx.frames:
        lays = lay_all.get(id(f))
        has_txt = f in need
        has_lay = lays is not None and any(SUMP_LAYER.search(L or "") for L in set(lays))
        if not (has_txt or has_lay):
            continue
        out["frames"][id(f)] = _sump_frame(ctx, f, lays)
    ctx.sump = out
    # 층별 기준 도곽
    byfl = defaultdict(list)
    for f in ctx.frames:
        fl = ctx.info[id(f)]["fl"]
        if id(f) in out["frames"] or (fl and not SUMP_NOFULL.search(re.sub(r"\s", "", getattr(f, "title", "") or ""))):
            byfl[fl].append(f)
    for fl, fs in byfl.items():
        with_sump = [f for f in fs if id(f) in out["frames"] and (out["frames"][id(f)].items or out["frames"][id(f)].unk)]
        if not with_sump:
            continue
        if not fl:
            out["nofloor"] += with_sump
            continue
        full = [f for f in fs if not SUMP_NOFULL.search(re.sub(r"\s", "", getattr(f, "title", "") or ""))]

        def score(f):
            sf = out["frames"].get(id(f))
            if sf is None:
                return (0, 0, 0, 0, -getattr(f, "index", 0))
            return (sum(1 for it in sf.items if it["status"] == "확정"), sum(1 for it in sf.items if it["status"] == "후보"),
                    len(sf.unk), 1 if sf.lays_ok else 0, -getattr(f, "index", 0))
        rec = {"fl": fl, "base": None, "items": [], "others": [], "unmatched": [], "undetermined": None}
        if not full:
            best = max(with_sump, key=score)
            sf = out["frames"][id(best)]
            n = sum(1 for it in sf.items if it["status"] == "확정")
            rec["undetermined"] = (best, n, [f for f in with_sump if f is not best])
            rec["items"] = [(it, best) for it in sf.items]
            out["floors"].append(rec)
            continue
        base = max(full, key=score)
        if id(base) not in out["frames"]:
            lays = lay_all.get(id(base))
            out["frames"][id(base)] = _sump_frame(ctx, base, lays)
        bsf = out["frames"][id(base)]
        rec["base"] = base
        for it in bsf.items:
            it.setdefault("src", [f"{_ftitle(base)} {it['how']}"])
        for g in fs:
            if g is base or id(g) not in out["frames"]:
                continue
            gsf = out["frames"][id(g)]
            if not gsf.items:
                continue
            tf, why, kz = _align_any(ctx, g, base)
            for it in gsf.items:
                if tf is None:
                    rec["unmatched"].append((g, it, f"기준 도곽 {_ftitle(base)} 과 위치를 맞추지 못함({why})"))
                    continue
                pts = [tf(p) for p in it["poly"]]
                c = _pg_center(pts)
                hit = _sump_find_in(bsf, c, it["w"] * kz, it["l"] * kz)
                if hit is None:
                    rec["unmatched"].append((g, it, f"기준 도곽 {_ftitle(base)} 의 같은 자리(옮긴 중심)에 같은 크기 사각형이 없음"))
                    continue
                kind, obj = hit
                if kind == "rect":
                    obj = {"texts": [], "mat": [], "spec": None, "poly": obj[0], "w": obj[1], "l": obj[2], "layer": obj[3],
                           "status": it["status"], "how": f"{_ftitle(g)} 의 {it['status']} 집수정과 자리·크기가 맞는 사각형",
                           "hows": [], "x": _x_marked(obj[0], bsf.local(*_pg_center(obj[0]), obj[2]), bsf.s)[0], "tip": None,
                           "src": [f"{_ftitle(base)} 사각형(글자 없음)"], "jaryo": bool(it.get("jaryo"))}
                    bsf.items.append(obj)
                else:
                    if it["status"] == "확정" and obj["status"] != "확정":
                        obj["status"] = "확정"
                        obj["jaryo"] = bool(it.get("jaryo"))
                    elif it["status"] == "확정" and not it.get("jaryo"):
                        obj["jaryo"] = False
                for kk in ("texts", "mat"):
                    for v in it[kk]:
                        if v not in obj[kk]:
                            obj[kk].append(v)
                obj["spec"] = obj["spec"] or it["spec"]
                obj.setdefault("src", []).append(f"{_ftitle(g)} {it['how']}")
                if it.get("tip") is not None or it["status"] == "확정":
                    obj.setdefault("from_frames", []).append((g, it))
        rec["items"] = [(it, base) for it in bsf.items]
        out["floors"].append(rec)
    out["floors"].sort(key=lambda r: floor_sort_key(r["fl"][0]))
    return out


def _sump_polys_for(ctx, f):
    """도곽 f 위에 놓인 집수정(확정·후보) 사각형들 [(꼭짓점, 항목, 기준 도곽)]: f 자신의 것 + 같은 층 기준 도곽의 것을 옮긴 것."""
    sv = getattr(ctx, "sump", None)
    if not sv:
        return []
    out = []
    sf = sv["frames"].get(id(f))
    if sf:
        out += [(it["poly"], it, f) for it in sf.items]
    fl = ctx.info[id(f)]["fl"] if id(f) in ctx.info else ()
    for rec in sv["floors"]:
        b = rec["base"]
        if rec["fl"] != fl or b is None or b is f:
            continue
        tf, _why, _kz = _align_any(ctx, b, f)
        if tf is None:
            continue
        for it, _b in rec["items"]:
            pts = [tf(p) for p in it["poly"]]
            if not any(math.hypot(*(a - c for a, c in zip(_pg_center(pts), _pg_center(o[0])))) * ctx.info[id(f)]["s"] <= 50 for o in out):
                out.append((pts, it, b))
    return out


def _sump_rows(ctx, plan_counts):
    """집수정 뚜껑 줄과 확인 자리. 반환 (줄들, 자리들)."""
    sv = ctx.sump
    rows, spots = [], []
    if not sv["frames"]:
        return rows, spots
    groups = defaultdict(lambda: {"n": 0, "nj": 0, "nl": 0, "left": 0, "ev": [], "undet": False, "spec": set(), "mat": None})
    floor_ev = []
    n_cand = n_unk = n_unm = 0
    for rec in sv["floors"]:
        fl = rec["fl"]
        mul = len(fl)
        if rec["undetermined"] is not None:
            best, n, rest = rec["undetermined"]
            for it, f in rec["items"]:
                if it["status"] != "확정":
                    continue
                key = (round(it["w"] / 10) * 10, round(it["l"] / 10) * 10, " / ".join(it["mat"]) or None)
                g = groups[key]
                g["undet"] = True
                if it["spec"]:
                    g["spec"].add(it["spec"])
            floor_ev.append(f"{_flabel(fl)}: 그 층 전체 평면도가 없어 가장 많은 도곽 {_ftitle(best)} 에서 확인한 {n}개, 층 합계 미확정"
                            + (f" (다른 도곽: {', '.join(_ftitle(x) for x in rest)})" if rest else ""))
            for it, f in rec["items"]:
                c = _pg_center(it["poly"])
                spots.append(_spot("집수정 뚜껑 층 합계 미확정", f, c[0], c[1],
                                   f"{_flabel(fl)} 전체 평면도 없음: {_ftitle(f)} 집수정 {_fmt(it['w'])}×{_fmt(it['l'])} ({it['status']}, {it['how']})",
                                   "확인 필요", f"집수정 {_flabel(fl)} 미확정", {"_path": list(it["poly"]) + [it["poly"][0]]}))
            continue
        base = rec["base"]
        conf = [it for it, _ in rec["items"] if it["status"] == "확정"]
        cand = [it for it, _ in rec["items"] if it["status"] == "후보"]
        for it in conf:
            key = (round(it["w"] / 10) * 10, round(it["l"] / 10) * 10, " / ".join(it["mat"]) or None)
            g = groups[key]
            g["n"] += mul
            if it.get("jaryo"):
                g["nj"] += mul
            if it.get("loose") and it.get("jaryo"):          # 지시선·레이어로도 확정된 뚜껑(jaryo=False)은 글 밖 X표 하나로 센 것이 아니다
                g["nl"] += mul
                g["left"] = max(g["left"], len(sv["frames"][id(base)].unk) if id(base) in sv["frames"] else 0)
            if it["spec"]:
                g["spec"].add(it["spec"])
            g["ev"].append(f"{_flabel(fl)} 집수정 {conf.index(it) + 1}: " + ", ".join(dict.fromkeys(it.get("src") or [it["how"]])) + (f" ×{mul}층" if mul > 1 else ""))
        for it in cand:
            n_cand += 1
            c = _pg_center(it["poly"])
            spots.append(_spot("집수정 후보(수량 아님)", base, c[0], c[1],
                               f"{_flabel(fl)} 집수정 후보 {_fmt(it['w'])}×{_fmt(it['l'])} 레이어 {it['layer'] or '모름'}: {it['how']}, 글자 '{'/'.join(it['texts'])[:30]}'",
                               "후보(확인 필요)", f"집수정 후보 {_fmt(it['w'])}×{_fmt(it['l'])}", {"_path": list(it["poly"]) + [it["poly"][0]]}))
        for g_, it, why in rec["unmatched"]:
            n_unm += 1
            c = _pg_center(it["poly"])
            spots.append(_spot("집수정 기준 도곽에 없는 자리", g_, c[0], c[1],
                               f"{_flabel(fl)} {_ftitle(g_)} 의 {it['status']} 집수정 {_fmt(it['w'])}×{_fmt(it['l'])}: {why}. 개수에 넣지 않음",
                               "확인 필요", f"집수정 기준도곽 밖", {"_path": list(it["poly"]) + [it["poly"][0]]}))
        floor_ev.append(f"{_flabel(fl)} 기준 도곽 {_ftitle(base)}: 확정 {len(conf)}" + (f"×{mul}층" if mul > 1 else "")
                        + (f", 후보 {len(cand)}(수량 아님)" if cand else "") + (f", 기준 도곽에 없는 자리 {len(rec['unmatched'])}(수량 아님)" if rec["unmatched"] else ""))
    # 못 가림 글자 (기준 도곽이든 아니든 모든 도곽)
    for fid, sf in sv["frames"].items():
        for u in sf.unk:
            n_unk += 1
            spots.append(_spot("집수정 못 가림", sf.f, u["x"], u["y"], f"글자 '{u['text'][:30]}': {u['why']}. 개수에 넣지 않음", "확인 필요", "집수정 못 가림"))
    for f in sv["nofloor"]:
        sf = sv["frames"][id(f)]
        nconf = sum(1 for it in sf.items if it["status"] == "확정")
        floor_ev.append(f"층 미상 {_ftitle(f)}: 확정 {nconf}, 후보 {sum(1 for it in sf.items if it['status'] == '후보')} (합계에 넣지 않음)")
        for it in sf.items:
            c = _pg_center(it["poly"])
            spots.append(_spot("집수정 층 미상 도곽", f, c[0], c[1], f"층을 모르는 도곽의 집수정 {_fmt(it['w'])}×{_fmt(it['l'])} ({it['status']}): 합계에 넣지 않음",
                               "확인 필요", "집수정 층 미상", {"_path": list(it["poly"]) + [it["poly"][0]]}))
    # 진단: 예전 '집수정 글자 수(참고)' (창호 집계 평면도의 '집수정' 글자 × 층수)
    per = []
    for f, fl, _ in sides(plan_counts):
        n = sum(1 for t in f.texts if re.search(r"집수정", t.text or ""))
        if n:
            per.append((f.title, len(fl), n))
    diag = ("예전 '집수정 글자 수(참고)' 값(진단, 창호 집계 평면도의 '집수정' 글자×층수): " +
            (", ".join(f"{ti} {n}" + (f"×{m}층" if m > 1 else "") for ti, m, n in per) + f" = {sum(n * m for _, m, n in per)}" if per else "글자 없음"))
    unresolved = f" / 확인 자리: 후보 {n_cand}, 못 가림 {n_unk}, 기준 도곽에 없는 자리 {n_unm} (모두 수량에 넣지 않음)"
    head = ("집수정 = 그레이팅 뚜껑(사용자 기준 2026-11-28). 확정: 글자 지시선 끝이 닿은 닫힌 사각형 또는 이름에 SUMP·집수정 이 든 레이어의 사각형 외곽. "
            "층마다 전체 평면도 한 장(기준 도곽)으로 세고, 확대평면도 등의 같은 집수정은 자리·크기로 맞춰 한 번만. "
            "크기는 그려진 사각형(축척 적용), 뚜껑 규격이 따로 없으면 집수정 크기 기준")
    if not groups:
        rows.append({"구분": "집수정", "항목": "집수정 뚜껑 (확정 없음, 확인 필요)", "규격": "", "단위": "EA", "수량": None,
                     "근거": head + ". 층별: " + "; ".join(floor_ev) + unresolved + " / " + diag})
    dmat = None
    JR0 = _sump_jaryo(ctx)
    if JR0 is not None and JR0.get("상세도_재질"):
        from .sump68 import detail_material
        dmat = detail_material(getattr(ctx, "all_frames", None) or [], SUMP_MAT)
    for (w, l, mat), g in sorted(groups.items(), key=lambda a: (a[0][0], a[0][1], a[0][2] or "")):
        mat = mat or (f"{dmat}(집수정 상세도 글)" if dmat else None)
        spec_txt = f"그려진 크기 {_fmt(w)}×{_fmt(l)}" + (f" / 집수정 표기 {', '.join(sorted(g['spec']))}" if g["spec"] else "") \
                   + " / 뚜껑 규격 미확인(집수정 크기 기준) / 재질 " + (mat or SUMP_MAT_DEFAULT)
        q = None if g["undet"] else g["n"]
        JR = _sump_jaryo(ctx)
        jtxt = ""
        n_in = g["nj"] - g["nl"]
        if n_in and q and JR is not None:
            jtxt = (f"{SUMP_JARYO_HEAD}(근거: {JR.get('근거') or '글자를 감싼 X표 사각형'}; 이 줄 {q:g}개 중 {n_in:g}개는 지시선 없이 "
                    f"'집수정' 글자 중심이 X표 정사각형 안에 있어 확정) / ")
        if g["nl"] and q:
            jtxt += (f"{SUMP_JARYO_HEAD}(이 줄 {q:g}개 중 {g['nl']:g}개는 지시선 없이 글 1m 안의 X표 정사각형이 하나뿐이라 셈, "
                     f"견적 대조 근거는 없음 → 확인) / ")
        part = bool(g["nl"] and g["left"])
        if part:
            jtxt = f"일부만 셌을 수 있음: 기준 도곽에 못 가린 '집수정' 글 {g['left']}곳(금속_확인자리) / " + jtxt
        head_m = head
        if dmat and mat and mat.startswith(dmat) and "그레이팅" not in dmat:
            warn = f"상세도 재질 '{dmat}' 는 사용자 기준(그레이팅 뚜껑, 2026-11-28)과 다름 → 확인"
            spec_txt += f" / {warn}"
            head_m = head.replace("집수정 = 그레이팅 뚜껑(사용자 기준 2026-11-28). ", warn + ". ")
        rows.append({"구분": "집수정", "항목": "집수정 뚜껑" + (" (층 합계 미확정, 확인 필요)" if g["undet"] else " (일부만 셈, 확인 필요)" if part else ""), "규격": spec_txt, "단위": "EA",
                     "수량": q if q else None,
                     "근거": jtxt + head_m + (f". 재질은 도면 글자 원문" if mat else ". 재질 글자 없음 → 사용자 기준 그레이팅") + ": " + "; ".join(g["ev"])
                             + " / 층별: " + "; ".join(floor_ev) + unresolved + " / " + diag})
    return rows, spots


def _chunk_sump_parts(polys, f, layer, edges, s):
    """글자 후보 덩어리 선분 edges 와 집수정 사각형들 polys [(꼭짓점, 항목, 그 사각형을 찾은 도곽)].
    반환 (뺄 것 [(꼭짓점, 항목, mm)]: 같은 도곽·같은 레이어로 그린 집수정 자신의 변 위 구간,
          표시만 할 것 [(꼭짓점, 항목, mm)]: 그 밖에 집수정 안·변 위를 지나는 구간)."""
    subs, flags = [], []
    for poly_, it_, b_ in polys:
        same = b_ is f and (it_.get("layer") or "") == (layer or "")
        on_ = sum(_seg_on_poly_len(q_, poly_, 1.0 / s) for q_ in edges) * s
        in_ = sum(_seg_in_poly_len(q_, poly_, 0.5 / s) for q_ in edges) * s
        if same and on_ > 0.5:
            subs.append((poly_, it_, on_))
        elif in_ > SUMP_EDGE_MM:            # 끝점이 변에 닿기만 한 선(좌표 오차·넓힌 폭)은 지나간 것으로 보지 않는다
            flags.append((poly_, it_, in_))
    return subs, flags


def _sump_overlap_note(ctx, f, segs, s, label):
    """선들(도면 좌표 [(x0,y0,x1,y1)])이 도곽 f 위 집수정 사각형 안·변 위를 지나는 길이. 반환 [(꼭짓점, 항목, mm)]."""
    out = []
    for poly, it, _b in _sump_polys_for(ctx, f):
        L = sum(_seg_in_poly_len(q, poly, 0.5 / s) for q in segs) * s
        if L > SUMP_EDGE_MM:
            out.append((poly, it, L))
    return out


def _double_rects(rects, s, gap_min=5.0, gap_max=40.0, tol=3.0):
    """안팎 겹 사각형: 중심이 같고 방향이 같고(정사각형은 90° 돌아가도 같음), 네 변 간격이 일정(긴 변 차 = 짧은 변 차 = 간격×2)하며 간격이 gap_min~gap_max mm.
    {안쪽 번호: (가장 바깥 긴 변, 가장 바깥 짧은 변) 도면 단위}. 세 겹·안쪽을 두 번 그린 것도 가장 바깥 하나만 남는다."""
    up = {}
    for i, (_, a) in enumerate(rects):
        for j, (_, b) in enumerate(rects):
            dw, dl = (b[1] - a[1]) * s, (b[0] - a[0]) * s
            if i == j or not (gap_min * 2 <= dw <= gap_max * 2 and abs(dw - dl) <= tol):
                continue
            square = abs(a[0] - a[1]) * s <= tol
            dot = abs(a[3][0] * b[3][0] + a[3][1] * b[3][1])
            if math.hypot(a[2][0] - b[2][0], a[2][1] - b[2][1]) * s > tol or not (abs(dot - 1) <= 1e-3 or square and dot <= 1e-3):
                continue
            if i not in up or b[1] > rects[up[i]][1][1]:
                up[i] = j
    out = {}
    for i in up:
        k = i
        while k in up:                      # 바깥일수록 짧은 변이 커서 고리가 생기지 않음
            k = up[k]
        out[i] = (rects[k][1][0], rects[k][1][1])
    return out


def trench_rows(frames, plan_counts, rules):
    """트렌치 줄. [{구분, 항목, 규격, 단위, 수량, 근거}]"""
    plan_frames = getattr(plan_counts, "plan_frames", []) or []
    ctx = _Ctx(frames, plan_frames)
    ctx.jaryo = (rules or {}).get("자료추정")      # v44 자료 추정 기준(집수정 23번)
    ctx.all_frames = frames                        # v68: 집수정 상세도 재질
    rows = []
    LAST_SPOTS["트렌치"] = []
    # v32: 집수정 먼저 찾는다(트렌치 선·후보 덩어리와 겹침을 보려고). 실패해도 트렌치는 그대로 낸다
    sump_rows, sump_err = [], None
    try:
        _sump_survey(ctx)
    except Exception as ex:
        import traceback
        ctx.sump = None
        sump_err = f"{ex} {traceback.format_exc().splitlines()[-3:]}"

    def dup_note(f, dups):
        dd = [_ftitle(g["f"]) for g in ctx.info.values() if dups.get(id(g["f"])) is f]
        return f" (같은 선으로 보고 세지 않은 도곽: {', '.join(dd)})" if dd else ""

    TR = (rules or {}).get("트렌치", {}) or {}
    try:
        JOG_LIM = float(TR.get("턱_한계_mm", 100) or 0)
    except (TypeError, ValueError):
        JOG_LIM = 100.0

    def add_multi(n0, fam, label):
        """이 가족의 줄(rows[n0:])에 상세 모음 도곽 근거를 붙인다. 줄이 없으면 근거만 담은 줄을 만든다."""
        note = ctx.multi_note(fam)
        if not note:
            return
        if len(rows) > n0:
            rows[n0]["근거"] += " / " + note
        else:
            rows.append({"구분": "트렌치", "항목": f"{label} (상세 모음 도곽에만 있음, 확인 필요)", "규격": "", "단위": "M", "수량": None, "근거": note})

    # 1) 전용 레이어의 열린 선. 꺾이는 곳은 두 직선의 합(더하거나 빼지 않음), 기둥을 피한 짧은 턱은 턱 길이를 빼고 곧은 한 줄로 (회사 기준 5-2)
    n0 = len(rows)
    try:
        kept, dups, nofloor = ctx.pick("tr_line")
        if kept or nofloor:
            tot, ev, warn = 0.0, [], []
            drawn_tot, jog_tot, jog_n_tot = 0.0, 0.0, 0
            for fl, fs in kept:
                if len(fs) > 1:
                    warn.append(f"{_flabel(fl)} 도곽 {len(fs)}장의 선 구성이 달라 모두 더함(겹침 확인 필요)")
                for f in fs:
                    inf = ctx.info[id(f)]
                    g = inf["g"]
                    L = sum(_plen(r["pts"]) for r in g["tr_open"]) * inf["s"]
                    Lc = sum(_plen(r["pts"]) for r in g["tr_cutclosed"]) * inf["s"]
                    jcut, jn, over = 0.0, 0, []
                    for pts, _cut in _chains(g["tr_open"]):
                        if len(pts) >= 6:
                            a_, b_, c_ = _jogs(pts, inf["s"], JOG_LIM)
                            jcut += a_; jn += b_; over += c_
                    Z = L - jcut
                    tot += Z * len(fl)
                    drawn_tot += L * len(fl); jog_tot += jcut * len(fl); jog_n_tot += jn * len(fl)
                    oc = Counter(over)
                    # v32: 이 선이 집수정 사각형 안·변 위를 지나는 길이는 빼지 않고 적는다(검토자 E: 시험할 사례가 없어 자동 차감 보류)
                    ov_txt = ""
                    try:
                        tq = [(a_[0], a_[1], b_[0], b_[1]) for r_ in g["tr_open"] for a_, b_ in zip(r_["pts"], r_["pts"][1:])]
                        ovs = _sump_overlap_note(ctx, f, tq, inf["s"], "트렌치 레이어 선")
                        for poly_, it_, Lo in ovs:
                            c_ = _pg_center(poly_)
                            LAST_SPOTS["트렌치"].append(_spot("집수정·트렌치 선 겹침", f, c_[0], c_[1],
                                                              f"전용 레이어 트렌치 선이 집수정 {_fmt(it_['w'])}×{_fmt(it_['l'])}({it_['status']}) 안·변 위를 {_fmt(Lo)}mm 지남 (빼지 않음, 확인 필요)",
                                                              "확인 필요", f"트렌치·집수정 겹침 {_m(Lo)}m", {"_path": list(poly_) + [poly_[0]]}))
                        if ovs:
                            ov_txt = " (집수정 " + ", ".join(f"{_fmt(it_['w'])}×{_fmt(it_['l'])} 안·변 위 {_fmt(Lo)}" for _, it_, Lo in ovs) + " 지남, 빼지 않음·확인 필요)"
                    except Exception as ex_:
                        ov_txt = f" (집수정 겹침 확인 실패: {ex_})"
                    ev.append(f"{_flabel(fl)} {_ftitle(f)} 그려진 길이 {_fmt(L)}, 턱 {jn}개 {_fmt(jcut)} 제외 → {_fmt(Z)}" + ov_txt
                              + (f"×{len(fl)}층" if len(fl) > 1 else "")
                              + (f", 턱 후보 {len(over)}개(한계 초과, 빼지 않음: 횡구간 " + ", ".join(f"{_fmt(k)}×{v}" for k, v in sorted(oc.items())) + ")" if over else "")
                              + (f" (블록 안 선 {g['tr_inblk']}개 제외)" if g["tr_inblk"] else "")
                              + (f" (클립에 잘린 폐합선 조각 {_fmt(Lc)} 은 넣지 않음)" if Lc else "") + dup_note(f, dups))
            for f in nofloor:
                inf = ctx.info[id(f)]
                ev.append(f"층 미상 {_ftitle(f)} {_fmt(sum(_plen(r['pts']) for r in inf['g']['tr_open']) * inf['s'])} (합계에 넣지 않음)")
            if tot > 0:
                lays = sorted({r["layer"] for f in ctx.frames for r in ctx.info[id(f)]["g"]["tr_open"]})
                # v31: 사용자 답(2026-11-28 1~3번: 벽을 따라 붙은 트렌치·휀룸 앞도 잰다, 200 넘는 턱·벽기둥 ㄷ자는 그려진 대로)으로
                # 길이에는 확인 필요를 붙이지 않는다. 종류·폭은 평면 선에 표시가 없어 규격 칸에 남긴다.
                rows.append({"구분": "트렌치", "항목": "트렌치 (전용 레이어 선)", "규격": "레이어 " + ", ".join(lays[:3]) + " / 종류·폭 확인 필요",
                             "단위": "M", "수량": _m(tot),
                             "근거": f"전용 레이어 선 길이. 꺾이는 곳은 두 직선의 합, 기둥을 피해 짧게(횡구간 {_fmt(JOG_LIM)}mm 이하, rules.json 트렌치.턱_한계_mm) "
                                     f"들어갔다 같은 줄로 돌아오는 턱은 턱 길이를 빼고 곧은 한 줄로 잼(회사 기준 5-2: {_fmt(JOG_LIM)}mm 이하는 곧은 한 줄(2026-11-26), "
                                     f"{_fmt(JOG_LIM)}mm 초과는 그려진 대로(2026-11-28 사용자 확인)). "
                                     f"합: 그려진 길이 {_fmt(drawn_tot)}, 턱 {jog_n_tot}개 {_fmt(jog_tot)} 제외 → {_fmt(tot)}. 중심선인지 테두리인지 미확인: "
                                     + "; ".join(ev) + ("; " + "; ".join(warn) if warn else "")})
    except Exception as ex:
        rows.append({"구분": "트렌치", "항목": "트렌치 레이어 선 (읽기 실패, 확인 필요)", "규격": "", "단위": "", "수량": None, "근거": str(ex)})
    add_multi(n0, "tr_line", "트렌치 레이어 선")

    # 2) 무소음트렌치 블록 (실제 크기 삽입만)
    n0 = len(rows)
    try:
        kept, dups, nofloor = ctx.pick("tr_ins")
        grp = defaultdict(lambda: [0.0, []])      # (폭, 길이) → [합 mm, 근거]
        small = []
        for fl, fs in kept:
            for f in fs:
                inf = ctx.info[id(f)]
                c = Counter()
                for r in inf["g"]["tr_ins"]:
                    w, h = sorted((r["w"] * inf["s"], r["h"] * inf["s"]))
                    c[(round(w), round(h), r["name"])] += 1
                for (w, h, nm), n in sorted(c.items()):
                    grp[(w, h)][0] += n * h * len(fl)
                    grp[(w, h)][1].append(f"{_flabel(fl)} {_ftitle(f)} {n}장" + (f"×{len(fl)}층" if len(fl) > 1 else "")
                                          + (" (겹침 확인 필요)" if len(fs) > 1 else "") + dup_note(f, dups))
        for f in ctx.frames:
            sm = ctx.info[id(f)]["g"]["tr_ins_small"]
            if sm:
                small.append(f"{_ftitle(f)} {len(sm)}장")
        for f in nofloor:
            grp_n = len(ctx.info[id(f)]["g"]["tr_ins"])
            small.append(f"층 미상 {_ftitle(f)} 실제 크기 {grp_n}장(합계에 넣지 않음)")
        for (w, h), (tot, ev) in sorted(grp.items()):
            rows.append({"구분": "트렌치", "항목": f"무소음트렌치 W{w} (덮개 블록 장수×길이, 확인 필요)", "규격": f"블록 {h}×{w}", "단위": "M",
                         "수량": _m(tot), "근거": f"블록 '무소음트렌치' 실제 크기 삽입 장수 × 긴 변 {h}: " + "; ".join(ev)
                                                 + (f" / 축소 삽입 등(세지 않음): {', '.join(small)}" if small else "")})
        if not grp and small:
            rows.append({"구분": "트렌치", "항목": "무소음트렌치 블록 (실제 크기 삽입 없음, 확인 필요)", "규격": "", "단위": "M", "수량": None,
                         "근거": "축소 삽입 등: " + ", ".join(small)})
    except Exception as ex:
        rows.append({"구분": "트렌치", "항목": "무소음트렌치 블록 (읽기 실패, 확인 필요)", "규격": "", "단위": "", "수량": None, "근거": str(ex)})
    add_multi(n0, "tr_ins", "무소음트렌치 블록")

    # 3) 전용 레이어의 폐합선: 축과 나란한 사각형 = 긴 변, 한 번 꺾인 ㄴ자 띠 = a + b − w ("ㅣ과 ㅡ이 맞닿은 느낌", 회사 기준 5-2).
    #    그 밖(폭이 변함, 끝이 비스듬함, T자·분기, 두 번 이상 꺾임)은 길이 미산출로 근거에만
    n0 = len(rows)
    J67 = (rules or {}).get("자료추정")
    dbl_on = bool(isinstance(J67, dict) and J67.get("사용") and isinstance(J67.get("트렌치_두겹"), dict) and J67["트렌치_두겹"].get("사용"))
    dbl_ev = []
    try:
        kept, dups, nofloor = ctx.pick("tr_closed")
        if kept or nofloor:
            byw = defaultdict(lambda: [0.0, []])
            band_w = set()                # ㄴ자 띠가 들어간 폭
            bent_n, bent_len, bent_ev = 0, 0.0, []
            for fl, fs in kept:
                for f in fs:
                    inf = ctx.info[id(f)]
                    s = inf["s"]
                    c = Counter()
                    try:
                        inner = _double_rects(inf["g"]["tr_rect"], s) if dbl_on else {}   # v67: 안팎 두 겹은 바깥 것만
                    except Exception:
                        inner = {}
                    for i_, (r, ri) in enumerate(inf["g"]["tr_rect"]):
                        if i_ in inner:
                            dbl_ev.append(f"{_ftitle(f)} 안쪽 {_fmt(ri[0] * s)}×{_fmt(ri[1] * s)} → 바깥 {_fmt(inner[i_][0] * s)}×{_fmt(inner[i_][1] * s)} 와 한 트렌치")
                            continue
                        c[(round(ri[1] * s), round(ri[0] * s))] += 1
                    for (w, L), n in sorted(c.items()):
                        byw[w][0] += n * L * len(fl)
                        byw[w][1].append(f"{_flabel(fl)} {_ftitle(f)} 사각형 {_fmt(L)}×{w} {n}개" + (f"×{len(fl)}층" if len(fl) > 1 else "")
                                         + (" (겹침 확인 필요)" if len(fs) > 1 else "") + dup_note(f, dups))
                    b = inf["g"]["tr_bent"]
                    rest, why = [], Counter()
                    for r in b:
                        ti = _rect_info(r["pts"], axis_only=False)
                        if ti:                       # 도면 축에서 기울어진 직사각형: 긴 변이 길이인 것은 축과 나란한 사각형과 같다
                            w = round(ti[1] * s)
                            byw[w][0] += ti[0] * s * len(fl)
                            byw[w][1].append(f"{_flabel(fl)} {_ftitle(f)} 기울어진 사각형 {_fmt(ti[0] * s)}×{w} 1개" + (f"×{len(fl)}층" if len(fl) > 1 else "")
                                             + (" (겹침 확인 필요)" if len(fs) > 1 else "") + dup_note(f, dups))
                            continue
                        res, reason = _lband(r["pts"], s)
                        if res is None:
                            rest.append(r)
                            why[reason] += 1
                            continue
                        Lb, wb, aa, bb = res
                        w = round(wb)
                        band_w.add(w)
                        byw[w][0] += Lb * len(fl)
                        byw[w][1].append(f"{_flabel(fl)} {_ftitle(f)} ㄴ자 띠 바깥 변 {_fmt(aa)}+{_fmt(bb)}−폭 {_fmt(wb)}={_fmt(Lb)}"
                                         + (f"×{len(fl)}층" if len(fl) > 1 else "") + (" (겹침 확인 필요)" if len(fs) > 1 else "") + dup_note(f, dups))
                    if rest:
                        bl = sum(_plen(r["pts"], True) for r in rest) * s
                        bent_n += len(rest) * len(fl)
                        bent_len += bl * len(fl)
                        bent_ev.append(f"{_flabel(fl)} {_ftitle(f)} 꺾인 폐합선 {len(rest)}개 둘레 합 {_fmt(bl)}" + (f"×{len(fl)}층" if len(fl) > 1 else "")
                                       + " (ㄴ자 띠가 아님: " + ", ".join(f"{k} {v}개" for k, v in why.most_common()) + ")" + dup_note(f, dups))
            for f in nofloor:
                g = ctx.info[id(f)]["g"]
                bent_ev.append(f"층 미상 {_ftitle(f)} 사각형 {len(g['tr_rect'])}개, 꺾인 폐합선 {len(g['tr_bent'])}개 (합계에 넣지 않음)")
            part = " 부분합: 같은 레이어의 꺾인 폐합선 중 ㄴ자 띠가 아닌 것은 길이 미산출" if bent_n else ""
            for w, (tot, ev) in sorted(byw.items()):
                rows.append({"구분": "트렌치", "항목": f"트렌치 W{w} (레이어 {'폐합선' if w in band_w else '사각형 긴 변'}, 종류 확인 필요" + (", 부분합)" if bent_n else ")"),
                             "규격": f"폭 {w}", "단위": "M", "수량": _m(tot),
                             "근거": "전용 레이어의 닫힌 윤곽: 축과 나란한 사각형은 긴 변, 한 번 꺾인 ㄴ자 띠는 바깥 두 변의 합 − 폭: "
                                     + "; ".join(ev) + ("." + part if part else "")})
            if dbl_ev:
                rows.append({"구분": "트렌치", "항목": "안팎 두 겹으로 그린 트렌치 사각형 (한 번만 셈, 참고)", "규격": "", "단위": "", "수량": None,
                             "근거": f"자료 추정 기준(근거: {J67['트렌치_두겹'].get('근거')}) / " + "; ".join(dbl_ev)})
            if bent_ev:
                rows.append({"구분": "트렌치", "항목": "트렌치 (레이어 꺾인 폐합선, 길이 미산출, 확인 필요)", "규격": "", "단위": "M", "수량": None,
                             "근거": f"꺾인 폐합선 {bent_n}개 둘레 합 {_fmt(bent_len)} (길이 미산출): " + "; ".join(bent_ev)})
    except Exception as ex:
        rows.append({"구분": "트렌치", "항목": "트렌치 레이어 폐합선 (읽기 실패, 확인 필요)", "규격": "", "단위": "", "수량": None, "근거": str(ex)})
    add_multi(n0, "tr_closed", "트렌치 레이어 폐합선")

    # 4) 글자
    try:
        per, civil_tot, kinds = [], 0, Counter()
        byfl = defaultdict(list)
        del_ev, mix_ev = [], []
        for f in ctx.frames:
            dl_, mx_ = [], []
            got, civil, det = _trench_texts(f, dl_, mx_)
            if got or civil or det:
                byfl[ctx.info[id(f)]["fl"]].append((f, got, civil, det))
            if dl_:
                del_ev.append(f"{_flabel(ctx.info[id(f)]['fl'])} {_ftitle(f)} {len(dl_)}회(" + ", ".join(f"'{x}'" for x in sorted(set(dl_))[:3]) + ")")
            if mx_:
                mix_ev.append(f"{_ftitle(f)}: " + ", ".join(f"'{x}'" for x in sorted(set(mx_))[:3]))
        ev = []
        dup_tot = 0
        for fl in sorted(byfl, key=lambda x: floor_sort_key(x[0]) if x else (" ", -999)):
            lst = byfl[fl]
            for i, (f, got, civil, det) in enumerate(lst):
                c = Counter((k, w) for k, w, *_ in got)
                for k_, n in c.items():
                    kinds[k_] += n
                civil_tot += civil
                parts = [f"{k}" + (f" W={w}" if w else " (W 없음)") + f" {n}회" for (k, w), n in sorted(c.items(), key=lambda a: (a[0][0], a[0][1] or 0))]
                if civil:
                    parts.append(f"토목·조경 {civil}회 제외")
                if det:
                    parts.append(f"상세 참조 글자 {det}회(세지 않음)")
                dn = ""
                if fl and got:
                    for g, gg, _, _ in lst[:i]:
                        if not gg:
                            continue
                        n = _text_dups(ctx, f, g, lambda x: [t for t in x.texts if TR_TXT.search(t.text) and not CIVIL_TXT.search(t.text) and not _tr_deleted(t.text.strip())])
                        if n:
                            dn = f" (그중 {n}회는 {_ftitle(g)} 와 같은 자리 = 중복 확인)"
                            dup_tot += n
                            break
                ev.append(f"{_flabel(fl)} {_ftitle(f)}: " + ", ".join(parts) + dn)
        if ev:
            head = ("글자와 지시선만으로는 길이를 내지 않음(지시선 끝 선 찾기는 아직 안 함). 종류·폭은 사람이 정할 단서: "
                    + ", ".join(f"{k}" + (f" W={w}" if w else "") + f" {n}회" for (k, w), n in sorted(kinds.items(), key=lambda a: (a[0][0], a[0][1] or 0)))
                    + (f" (도곽별 합, 같은 자리 중복 확인 {dup_tot}회)" if dup_tot else " (도곽별 합, 중복 확인 전)"))
            mt = ctx.multi_note(texts=lambda x: [t for t in x.texts if TR_TXT.search(t.text) and not CIVIL_TXT.search(t.text) and not _tr_deleted(t.text.strip())])
            cand_txt = ""
            try:
                ft = [(f, [(t, k, w) for k, w, _, t in got]) for fl in byfl for f, got, _, _ in byfl[fl] if got]
                cand_txt, tsp, _tot, _ng = _trench_text_candidates(ctx, ft)
                LAST_SPOTS["트렌치"] += tsp
            except Exception as ex:
                import traceback
                cand_txt = f"지시선 끝 후보 찾기 실패: {ex} {traceback.format_exc().splitlines()[-3:]}"
            # v31: 지시선 끝이 한 선에 닿으면 같은 레이어로 따라간 덩어리를 후보 줄로 (수량 없음)
            f_rows, f_txt = [], ""
            try:
                try:
                    from . import tren67 as T67
                    r67_ = T67.rule(rules)
                except Exception:
                    r67_ = None
                f_rows, f_sp, _notes, f_txt = _trench_follow(ctx, ft, dict(r67_, _jog_mm=JOG_LIM) if r67_ is not None else None)
                LAST_SPOTS["트렌치"] += f_sp
            except Exception as ex:
                import traceback
                f_txt = f"v31 지시선 끝 선 따라가기 실패: {ex} {traceback.format_exc().splitlines()[-3:]}"
            rows.append({"구분": "트렌치", "항목": "트렌치 글자 (길이 미산출, 확인 필요)", "규격": "글자", "단위": "M", "수량": None,
                         "근거": head.replace("(지시선 끝 선 찾기는 아직 안 함)", "(지시선 끝의 나란한 두 선은 후보로만 아래에 적음)") + ": " + "; ".join(ev)
                         + (" / " + mt if mt else "") + (" / " + cand_txt if cand_txt else "") + (" / " + f_txt if f_txt else "")
                         + (" / 트렌치 삭제 개정 주기(설치 단서에서 뺌, 선·다른 주기는 그대로): " + "; ".join(del_ev) if del_ev else "")
                         + (" / '삭제' 가 섞인 트렌치 글(빼지 않고 원문 표시, 확인 필요): " + "; ".join(mix_ev) if mix_ev else "")})
            rows += f_rows
    except Exception as ex:
        rows.append({"구분": "트렌치", "항목": "트렌치 글자 (읽기 실패, 확인 필요)", "규격": "", "단위": "", "수량": None, "근거": str(ex)})
    if not rows:
        rows.append({"구분": "트렌치", "항목": "트렌치 (평면도에서 표시 못 찾음, 확인 필요)", "규격": "", "단위": "M", "수량": None,
                     "근거": f"평면 종류 도곽 {len({id(getattr(_f, 'mf_parent', None) or _f) for _f in ctx.frames})}장에서 트렌치 레이어·무소음트렌치 블록·트렌치 글자를 못 찾음 (도면에 없다는 뜻은 아님)"})
    if getattr(ctx, "mf_notes", None):
        # v46 (2): 한 도곽에 여러 층 평면 그림이 든 장을 나눴거나 기준 도곽 후보에서 뺀 것 (수량 없음, 근거만)
        rows.append({"구분": "트렌치", "항목": "여러 층 평면이 든 도곽 (트렌치·집수정 기준 도곽 처리, 확인 필요)", "규격": "", "단위": "", "수량": None,
                     "근거": "; ".join(ctx.mf_notes)})
    # v32: 집수정 뚜껑 줄
    if sump_err:
        rows.append({"구분": "집수정", "항목": "집수정 뚜껑 (읽기 실패, 확인 필요)", "규격": "", "단위": "EA", "수량": None, "근거": sump_err})
    elif getattr(ctx, "sump", None):
        try:
            s_rows, s_sp = _sump_rows(ctx, plan_counts)
            rows += s_rows
            LAST_SPOTS["트렌치"] += s_sp
        except Exception as ex:
            import traceback
            rows.append({"구분": "집수정", "항목": "집수정 뚜껑 (읽기 실패, 확인 필요)", "규격": "", "단위": "EA", "수량": None,
                         "근거": f"{ex} {traceback.format_exc().splitlines()[-3:]}"})
    return rows
