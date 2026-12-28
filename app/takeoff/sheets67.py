"""v67 갈래 a: 도면 장·평면도 세기의 보강 모음.

스위치는 rules.json '도면장' 에 있다(모두 끄면 v66 과 같은 값). configure(rules) 가 run.py 에서 한 번 불린다.
새 판독은 근거가 모자라면 앞 버전 동작으로 돌아가고 표시만 남긴다.
"""
import math
import re

DEFAULTS = {
    "그림둘레네모": True,        # a1 그림 둘레 네모를 도곽으로 잡지 않기 (frames.PICTURE_BOX_FIX)
    "일람표칸네모": False,       # v68 b1 양식 테두리 안의 일람표 칸 네모는 도곽이 아님 (frames.FORM_GRID). 규칙표에 없으면 끈다
    "제목없는장경고": True,      # a2 제목 없는 도곽에 창호 부호가 여럿 / 부호를 못 읽은 일람표 장
    "글자번호부호": True,        # a3 번호가 영문 한 글자로 시작하는 부호 (AW-B101, AW-R01)
    "크기없는커튼월층마다안셈": True,   # a4 예전 이름 유지. 지금은 같은 자리에 찍힌 커튼월 확인 표시
    "크기없는커튼월_한장수": False,    # 표시가 켜져 있을 때 한 장의 최대 수로 줄임
    "범례견본제외": True,        # a5 평면도 범례 표 안의 견본 부호
    "부호옆배수": True,          # a6 부호 옆 X2
    "부호옆배수글대로": True,    # a6 지시선이 갈라지는 것을 못 봐도 X2 글대로 세고 표시(끄면 1개로 세고 후보)
    "지운칸": True,              # a7 X표로 지운 일람표 칸
    "일람표수량뿐알림": True,    # a8 평면도 부호를 하나도 못 세었을 때 알림(글만)
    "일람표만있는창": True,      # a9 평면도에 없는 부호의 표시(글만)
    "일람표만있는창_같은자리": True,  # a9 일람표 위치가 평면도에서 센 다른 부호의 위치에 들어 있으면 견적서 초안 칸을 비움
    "그림안제목층": True,        # a10 표제란과 그림 안 제목의 층이 다를 때
    "도곽경계여유": True,        # 일람표 바깥 괘선이 도곽 폭의 백만분의 일 이하로 벗어나도 포함
    "층평면도창그림": True,      # a11 층 평면도에 부호 없이 창 그림만 있는 세대 창 (takeoff/planwin67.py)
    "묶음선태그": True,          # 묶음선(긴 가로대)으로 창 여러 개를 가리키는 부호 표시
    "묶음선창세기": True,         # 묶음선 현장에서만 실제 그림을 센다
    "묶음선일람표개수": False,   # 표시가 켜져 있을 때 일람표 개수로 바꿈(여러 층 창 제외)
    # v68 P4 (takeoff/bracket67.py·bracket_tree.py). 규칙표에 없으면 끈다(v67 과 같음)
    "묶음선_문갈래세기": False,      # 문 부호의 지시선을 끝까지 따라가 갈래 끝이 닿은 문 그림을 셈
    "묶음선_창끝넓힘": False,        # 가로대 끝과 창 중심의 허용을 폭의 6.5% → 11%
    "묶음선_밀린가로대": False,      # 가로대 길이는 창 줄과 같고 통째로 밀려 그려진 경우(폭의 25% 까지)
    "묶음선_자리별표시": False,      # 못 읽은 자리를 자리별로 적음(글만)
    "묶음선_갈래끝사이문": False,   # 갈래 끝 판독이 가로대 방식의 두 문을 모두 담고 사이에 문을 더 읽으면 갈래 끝 수를 씀
    "묶음선_십자부호창": False,     # v70: 십자 모양 부호의 지시선이 갈래로 창 여럿을 가리키면 갈래 끝의 창을 셈(일람표 개수와 같을 때만)
    "묶음선_문그림수우선": False,    # 갈래 끝으로 센 문 수가 일람표와 달라도 그림 수를 쓰고 표시
    "변형부호_짝후보_합치지않기": False,  # 502-1 처럼 번호 뒤에 -1 이 붙은 부호는 일람표에 평면도에 없는 502A 가 있으면 502 에 합치지 않음
    "파일이름층": False,            # v68 planname68.filename_floor: 제목에 층이 없는 한 장짜리 창호평면도는 파일 이름의 층
    "지운문줄": True,            # 문 번호 목록에서 X 선으로 지운 줄(평면도에 번호 없음)은 수량에서 뺀다
    "해당층_부호없음": True,       # x_h 일람표의 층 목록('3F, 5F, …') 가운데 평면도에 그 부호가 없는 층 표시(배연창은 확정으로 올리지 않음)
    "해당층_같은자리_창그림": True,   # x_h 위 표시에 '같은 자리에 부호 없는 창 그림 있음' 을 덧붙임
    "둥근창_표시": True,          # x_h 일람표 그림의 창틀 위 끝이 원호(반지름 ≈ 폭의 절반)면 표시(수량·면적은 그대로)
    "양식다른축척도곽": False,    # v70 같은 양식 외부참조가 다른 축척으로 놓인 자리도 도곽(frames.FORM_ANY_SCALE)
    "속성정의글자": False,       # v70 도면 바닥에 남은 속성 정의(ATTDEF)의 꼬리표를 글자로 읽음(dxf_source._emit_attdef)
    "공기층두자리": True,        # 유리 글의 공기층 'nA' 는 1~2자리 숫자만('1000 x 2100 A STL' 의 2100 A 는 문 형태)
}
CFG = dict(DEFAULTS)
MULTI_RULES = {}


def configure(rules):
    """없는 키는 항목별 기본값. 도면장이 사전이 아니거나 스위치가 참·거짓 또는 정수 0·1이 아니면 모두 끈다."""
    global MULTI_RULES
    MULTI_RULES = {"다층창호": rules["다층창호"]} if isinstance(rules, dict) and "다층창호" in rules else {}
    CFG.clear()
    CFG.update(DEFAULTS)
    sec = None
    try:
        sec = {} if rules is None else rules.get("도면장", {})
        if not isinstance(sec, dict):
            raise TypeError("도면장")
        for k in DEFAULTS:
            if k in sec:
                if not isinstance(sec[k], (bool, int)) or sec[k] not in (0, 1):
                    raise TypeError(k)
                CFG[k] = bool(sec[k])
    except Exception:
        # 규칙표가 이상하면 이 묶음을 모두 끈다(v66 과 같게)
        for k in DEFAULTS:
            CFG[k] = False
        CFG["_오류"] = True
    try:
        from . import derived as _dv
        _dv.AIR_TWO_DIGITS = bool(CFG["공기층두자리"])
    except Exception:
        pass
    try:
        from . import frames as _fr
        _fr.PICTURE_BOX_FIX = bool(CFG["그림둘레네모"])
        _fr.FORM_GRID = bool(CFG["일람표칸네모"])
        _fr.FORM_ANY_SCALE = bool(CFG["양식다른축척도곽"])
        extra = sec if isinstance(sec, dict) and not CFG.get("_오류") else {}      # 규칙표가 이상하면 v70 스위치도 끈다
        _fr.SIDE_TITLES = bool(extra.get("높이다른소제목", False))
        _fr.EDGE_TOL_REL = _fr.EDGE_TOL_DEFAULT if CFG["도곽경계여유"] else 0
        from . import dxf_source as _dx, planwin67 as _pw
        _dx.WIN_KEEP = _pw.keep if CFG["층평면도창그림"] else None
        _dx.ATTDEF_TEXT = bool(CFG["속성정의글자"])
        from . import tags as _tg
        _tg.ROOFTOP_GUIDE = bool(CFG["그림둘레네모"])
        _tg.REPEATED_FLOOR_RANGE = bool((sec if isinstance(sec, dict) else {}).get("층범위반복표기", True))
        _tg.HANGUL_FLOOR = bool(extra.get("한글층", False))
    except Exception:
        pass
    return CFG


def on(key):
    return bool(CFG.get(key, DEFAULTS.get(key, True)))


# ---------------------------------------------------------------- 문 번호 목록에서 X 로 지운 줄
def cross_boxes(segments, h):
    """X 표: 가로로 긴 두 빗선이 같은 상자의 두 대각선인 것 → [(x0, y0, x1, y1)]. h 는 글자 높이.
    한 대각선이 토막 나 있으면(가운데가 조금 끊김) 같은 직선의 토막을 잇는다. 한 줄만 그은 사선(빈 칸 표시)은 짝이 없어 잡히지 않는다."""
    lines = []      # [x0, x1, 기울기, 절편]
    for x0, y0, x1, y1 in (s[:4] for s in segments):
        dx, dy = x1 - x0, y1 - y0
        if abs(dy) < h * 0.05 or abs(dx) < h * 8 or abs(dy) > abs(dx) * 0.5:      # 가로줄·세로줄·짧은 선·가파른 선(그림)은 아니다
            continue
        k = dy / dx
        lines.append([min(x0, x1), max(x0, x1), k, y0 - k * x0])
    if len(lines) > 4000:          # 빗선이 아주 많은 장(그림)은 보지 않는다
        return []
    lines.sort()
    merged = []
    for a in lines:
        for m in merged:
            # 토막 잇기: 새 토막의 양 끝이 모두 앞 직선 위에 있고 끊긴 틈이 글자 높이 3배 이하일 때만
            if (m[2] > 0) == (a[2] > 0) and a[0] - m[1] <= h * 3 \
                    and all(abs(m[2] * x + m[3] - (a[2] * x + a[3])) <= h * 0.3 for x in (a[0], a[1])):
                if a[1] > m[1]:
                    ya, yb = m[2] * m[0] + m[3], a[2] * a[1] + a[3]
                    k = (yb - ya) / (a[1] - m[0])
                    m[1], m[2], m[3] = a[1], k, ya - k * m[0]
                break
        else:
            merged.append(list(a))
    boxes = []
    for i, a in enumerate(merged):
        for b in merged[i + 1:]:
            if (a[2] > 0) == (b[2] > 0) or abs(a[0] - b[0]) > h * 3 or abs(a[1] - b[1]) > h * 3:
                continue
            ya = sorted((a[2] * a[0] + a[3], a[2] * a[1] + a[3]))
            yb = sorted((b[2] * b[0] + b[3], b[2] * b[1] + b[3]))
            if abs(ya[0] - yb[0]) <= h * 0.6 and abs(ya[1] - yb[1]) <= h * 0.6:
                boxes.append((min(a[0], b[0]), min(ya[0], yb[0]), max(a[1], b[1]), max(ya[1], yb[1])))
    return boxes


def crossed_door_rows(items, plan_frames, log=print):
    """문 번호 목록의 줄이 X 선으로 지워졌고 그 번호가 평면도에 없으면 items 에서 뺀다. 반환: 확인사항 줄 목록.
    평면도에 그 번호가 있거나, 평면도에 문 번호를 적는 현장인지 알 수 없으면 빼지 않고 표시만 한다. 오류가 나면 그 줄은 그대로."""
    if not on("지운문줄"):
        return []
    door = {c: it for c, it in items.items() if getattr(it, "layout", "") == "doorlist"}
    if not door:
        return []
    words = set()
    for f in plan_frames:
        for t in f.texts:
            if not t.text:
                continue
            if len(t.text) <= 12:
                words.add(re.sub(r"[\s\-]", "", t.text).upper())
            head = re.split(r"[\s(/]", t.text.strip()[:40], maxsplit=1)[0]      # 'A-01(900x2100)' → 'A-01'
            if head and len(head) <= 12:
                words.add(head.replace("-", "").upper())
    words |= {_bare_code(w) for w in words}
    # 문 번호의 여러 꼴. D 형은 'D' 를 붙인 꼴과 뗀 꼴 둘 다
    forms = {}
    for c, it in door.items():
        num = str(it.number).upper().replace("-", "")
        forms[c] = {num, "D" + num} if it.type == "D" else {f"{it.type}{num}".upper()}
    on_plan = {c: bool((w | {_bare_code(x) for x in w}) & words) for c, w in forms.items()}
    # 줄 높이: 글자 높이는 장의 가운데 값, 줄 간격은 같은 칸(x)의 이웃 번호 사이 거리
    sheets = {}
    for c, it in door.items():
        try:
            tx0, ty0, _, ty1 = it.tag_box
            sheets.setdefault(id(it.region_sheet), []).append((tx0, (ty0 + ty1) / 2, ty1 - ty0, c))
        except Exception:
            pass
    heights = {k: max(sorted(r[2] for r in v)[len(v) // 2], 1e-9) for k, v in sheets.items()}
    cache, crossed, unsure = {}, [], []
    for c, it in door.items():
        try:
            sh, (tx0, ty0, _, ty1), right = it.region_sheet, it.tag_box, it.region[2]
            h = heights[id(sh)]
            if id(sh) not in cache:
                cache[id(sh)] = cross_boxes(sh.segments, h)
            cy = (ty0 + ty1) / 2
            hit = [b for b in cache[id(sh)]
                   if b[0] <= tx0 and b[2] >= right and b[2] - b[0] >= 2.5 * (right - tx0) and b[1] + h * 0.2 < cy < b[3] - h * 0.2]
            if not hit:
                continue
            ys = sorted(r[1] for r in sheets[id(sh)] if abs(r[0] - tx0) <= h * 2)      # 같은 칸의 번호들
            steps = sorted(q - p for p, q in zip(ys, ys[1:]) if q - p > h * 0.5)
            near = [abs(y - cy) for y in ys if abs(y - cy) > h * 0.5]
            pitch = min(min(near), steps[len(steps) // 2]) if near and steps else None
            # 한 줄짜리 X 는 X 의 가운데에 가장 가까운 번호의 줄만(옆 줄로 조금 넘어온 X 로 지우지 않은 줄을 빼지 않는다)
            if pitch and any(b[3] - b[1] <= 1.6 * pitch and abs(cy - (b[1] + b[3]) / 2) <= min(abs(y - (b[1] + b[3]) / 2) for y in ys)
                             # 여러 줄을 한 번에 지운 X(R현장 두 줄): 위·아래 끝이 줄 경계에 맞을 때만
                             or all(any(abs(y - e) <= pitch * 0.15 for y in ys)
                                    for e in (b[1] + pitch / 2, b[3] - pitch / 2))
                             for b in hit):
                crossed.append(c)
            else:
                unsure.append(c)
        except Exception as ex:
            log(f"  !! {c}: 일람표의 X 표 검사 실패 → 그대로 셈({type(ex).__name__})")
    if not crossed and not unsure:
        return []
    # 평면도에 문 번호를 적는 현장인가. 숫자 1~3자리만인 글은 축선·실 번호일 수 있어 세지 않는다
    shown = sum(1 for c, w in forms.items() if c not in crossed
                and any(x in words and not re.fullmatch(r"\d{1,3}", x) for x in w | {_bare_code(u) for u in w}))      # on_plan 과 같은 견주기
    gone, kept = [], []
    for c in unsure:
        items[c].notes.append("일람표에 X 선이 있으나 어느 줄을 지운 것인지 판단 못 해 수량에서 빼지 않음, 확인")
        kept.append(c)
    for c in crossed:
        if on_plan[c] or shown < 5:
            why = "평면도에 그 번호가 있어" if on_plan[c] else "평면도에서 문 번호를 견줄 수 없어"
            items[c].notes.append(f"일람표에서 X 선으로 지운 줄로 보이나 {why} 수량에서 빼지 않음, 확인")
            kept.append(c)
        else:
            gone.append(f"{c}({items[c].width}×{items[c].height})")
            del items[c]
    out = []
    if gone:
        out.append(f"일람표에서 X 로 지운 문 {len(gone)}개는 수량에서 뺌(줄을 덮는 두 대각선, 평면도에 번호 없음): " + ", ".join(gone) + " — 확인")
    if kept:
        out.append(f"일람표에서 X 로 지운 것으로 보이는 문 {len(kept)}개는 그대로 셈(" + ", ".join(kept) + ") — 확인")
    return out


# ---------------------------------------------------------------- a3: 번호가 영문 한 글자로 시작하는 부호
# 영문 한 글자(로마숫자로 읽힐 I·V·X 는 뺌) + 숫자 2~3자리. 숫자 한 자리(A1 축선 기호)와 붙임표가 든 문 번호(A-01)는 받지 않는다
LETTER_NUM_RE = re.compile(r"^[A-HJ-UWYZ]\d{2,3}$")


def letter_number_tags(sheet, labels, texts, tags, used, rotate, types, codes):
    """find_tags 가 짝을 못 찾은 종류 글자(AW 등)에 'B101'·'R01' 같은 번호 글자를 짝짓는다.
    조건(모두): 종류 글자 위에 번호 글자가 보통 부호와 같은 거리로 놓였다 · 두 글자가 한 원이나 닫힌 작은 네모 안에 같이 있다 ·
    평면도에서는 그렇게 만든 부호가 일람표에 있다. 실 번호(B101 호)·축선 기호·문 번호는 종류 글자와 한 원 안에 있지 않아 걸리지 않는다.
    반환: 더한 부호 수"""
    if not on("글자번호부호"):
        return 0
    cands = [u for u in texts if LETTER_NUM_RE.match(u.text.strip()) and not getattr(u, "dimension", False)]
    if not cands:
        return 0
    from . import schedule2 as S
    from .schedule import normalize_code
    taken = {id(v) for tg in tags for v in tg[3:]}
    n = 0
    for t in labels:
        if id(t) in taken:
            continue
        best = None
        for u in cands:
            if id(u) in used or id(u) in taken:
                continue
            d = S._pair_distance(t, u, rotate)
            if d is not None and (best is None or d < best[0]):
                best = (d, u)
        if not best:
            continue
        u = best[1]
        if not S._enclosed(sheet, t, u, S._height(t)):
            continue
        num = u.text.strip()
        code = normalize_code(t.text, num)
        if types is not None and (codes is None or code not in codes):      # 평면도에서 일람표 부호 목록이 없으면 만들지 않는다
            continue
        used.add(id(u))
        taken.add(id(u))
        tags.append((code, t.text, num, t, u))
        n += 1
    return n


# ---------------------------------------------------------------- 평면도 부호 주변의 선 읽기(a5·a6 공용)
def _segs(f):
    """도곽의 선을 numpy 배열로(한 번만). 열: x0, y0, x1, y1"""
    a = getattr(f, "_s67_segs", None)
    if a is None:
        import numpy as np
        a = np.asarray(f.segments, dtype=float).reshape(-1, 4) if len(f.segments) else np.zeros((0, 4))
        f._s67_segs = a
    return a


def _near_segs(f, x, y, d):
    """(x, y) 에서 d 안에 한 끝이라도 걸치는 선들"""
    a = _segs(f)
    if not len(a):
        return a
    bx = getattr(f, "_s67_box", None)
    if bx is None or len(bx[0]) != len(a):               # 선마다 가로·세로 범위는 한 번만 구한다
        import numpy as np
        bx = (np.minimum(a[:, 0], a[:, 2]), np.maximum(a[:, 0], a[:, 2]), np.minimum(a[:, 1], a[:, 3]), np.maximum(a[:, 1], a[:, 3]))
        f._s67_box = bx
    m = (bx[0] <= x + d) & (bx[1] >= x - d) & (bx[2] <= y + d) & (bx[3] >= y - d)
    return a[m]


def _circ(f):
    """도곽의 원을 numpy 배열로(한 번만). 열: cx, cy, r"""
    c = getattr(f, "_s67_circ", None)
    n = len(getattr(f, "circles", ()) or ())
    if c is None or len(c) != n:
        import numpy as np
        c = np.asarray([tuple(v)[:3] for v in f.circles], dtype=float).reshape(-1, 3) if n else np.zeros((0, 3))
        f._s67_circ = c
    return c


def _tag_circle(f, t, u, h):
    """부호 두 글자를 둘러싼 원 (cx, cy, r). 없으면 None"""
    import math
    x, y = (t.cx + u.cx) / 2, (t.cy + u.cy) / 2
    c = _circ(f)
    if not len(c):
        return None
    import numpy as np
    m = (c[:, 2] >= h) & (c[:, 2] <= 3.5 * h) & (np.hypot(c[:, 0] - x, c[:, 1] - y) <= .5 * h)
    if not m.any():
        return None
    c = c[m]
    k = int(np.argmin(c[:, 2]))
    return (float(c[k, 0]), float(c[k, 1]), float(c[k, 2]))


def _pt_seg(px, py, s):
    import math
    x0, y0, x1, y1 = s
    dx, dy = x1 - x0, y1 - y0
    L2 = dx * dx + dy * dy
    k = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / L2))
    return math.hypot(px - (x0 + k * dx), py - (y0 + k * dy))


def leader_graph(f, t, u, h, reach=45, limit=14):
    """부호 원에서 뻗은 지시선을 따라간다. 반환 None(원·지시선 없음) 또는 {'n': 선 수, 'leaves': 끝점 목록, 'big': 너무 큼}.
    원 둘레에 한 끝이 닿은 선에서 시작해, 끝점이 다른 선 위(끝이나 중간)에 닿으면 이어 간다. 부호에서 reach×글자 높이 안, 선 limit 개까지."""
    import math
    c = _tag_circle(f, t, u, h)
    if c is None:
        return None
    cx, cy, r = c
    tol = 0.15 * h
    pool = [tuple(s) for s in _near_segs(f, cx, cy, reach * h)]
    start = []
    for s in pool:
        d0, d1 = math.hypot(s[0] - cx, s[1] - cy), math.hypot(s[2] - cx, s[3] - cy)
        if (abs(d0 - r) <= 0.3 * h and d1 > r + 0.5 * h) or (abs(d1 - r) <= 0.3 * h and d0 > r + 0.5 * h):
            start.append(s)
    if not start:
        return None
    seen, todo = set(start), list(start)
    while todo and len(seen) <= limit:
        s = todo.pop()
        for q in pool:
            if q in seen:
                continue
            # 새 선의 끝이 지금 선 위에 놓일 때만 잇는다(가지가 줄기에서 갈라짐). 줄기 끝이 벽 선의 중간에 닿은 것은 따라가지 않는다
            if any(_pt_seg(px, py, s) <= tol for px, py in ((q[0], q[1]), (q[2], q[3]))) or \
                    (math.hypot(q[2] - q[0], q[3] - q[1]) <= 25 * h and any(_pt_seg(px, py, q) <= tol for px, py in ((s[0], s[1]), (s[2], s[3])))):
                seen.add(q)
                todo.append(q)
    big = len(seen) > limit
    leaves = []
    for s in seen:
        for px, py in ((s[0], s[1]), (s[2], s[3])):
            if abs(math.hypot(px - cx, py - cy) - r) <= 0.3 * h:
                continue
            if any(q is not s and _pt_seg(px, py, q) <= tol for q in seen):
                continue
            if not any(math.hypot(px - a, py - b) <= 2 * h for a, b in leaves):      # 화살촉의 두 날개는 한 끝으로
                leaves.append((px, py))
    return {"n": len(seen), "leaves": leaves, "big": big, "circle": c, "segs": list(seen)}


def leader_fork(f, t, u, h):
    """부호 원에서 나온 지시선이 둘로 갈라지는가. True(갈라짐 확인) / False(원·지시선은 있으나 갈라짐 못 봄) / None(원이나 지시선 없음).
    갈라짐 = 원 둘레에서 시작한 선의 먼 끝이 (가) 그 선과 60도 넘게 꺾인 가로대(글자 높이 2~40배, 양 끝이 열린 긴 묶음선 제외)의 중간에 닿거나
    (나) 그 끝에서 서로 다른 방향의 선 둘이 새로 시작한다."""
    import math
    c = _tag_circle(f, t, u, h)
    if c is None:
        return None
    cx, cy, r = c
    tol = 0.15 * h
    pool = [tuple(s) for s in _near_segs(f, cx, cy, 12 * h)]
    stems = []
    for s in pool:
        d0, d1 = math.hypot(s[0] - cx, s[1] - cy), math.hypot(s[2] - cx, s[3] - cy)
        if abs(d0 - r) <= 0.3 * h and d1 > r + 0.5 * h:
            stems.append((s, (s[2], s[3]), (s[0], s[1])))
        elif abs(d1 - r) <= 0.3 * h and d0 > r + 0.5 * h:
            stems.append((s, (s[0], s[1]), (s[2], s[3])))
    if not stems:
        return None

    def ang(a, b):
        va, vb = (a[2] - a[0], a[3] - a[1]), (b[2] - b[0], b[3] - b[1])
        la, lb = math.hypot(*va), math.hypot(*vb)
        if la <= 0 or lb <= 0:
            return 0.0
        k = abs(va[0] * vb[0] + va[1] * vb[1]) / (la * lb)
        return math.degrees(math.acos(max(-1.0, min(1.0, k))))
    for s, far, near in stems:
        # 줄기가 원에서 바깥으로 곧게 뻗은 것만(원을 스치는 벽 선은 줄기가 아니다)
        vx, vy = far[0] - near[0], far[1] - near[1]
        rx, ry = near[0] - cx, near[1] - cy
        L = math.hypot(vx, vy)
        if L <= 0 or (vx * rx + vy * ry) / (L * max(math.hypot(rx, ry), 1e-9)) < 0.85:
            continue
        starts = []
        for q in pool:
            if q == s:
                continue
            lq = math.hypot(q[2] - q[0], q[3] - q[1])
            e0, e1 = math.hypot(q[0] - far[0], q[1] - far[1]), math.hypot(q[2] - far[0], q[3] - far[1])
            if 2 * h <= lq <= 40 * h and ang(s, q) >= 60 and _pt_seg(far[0], far[1], q) <= tol and min(e0, e1) >= 0.5 * h \
                    and not _twin_line(pool, q, s, h, c):
                # 긴 선 하나로는 창틀·묶음선과 구별할 수 없다. X2는 기존 확인 대상으로 둔다.
                if lq >= BRACKET_MIN_H * h and _open_ends(f, q, s, tol):
                    continue
                return True
            if min(e0, e1) <= tol and lq >= h and ang(s, q) >= 20:
                # 줄기 끝에서 되돌아오는 선(화살촉 날개)은 가지가 아니다
                ox, oy = (q[2], q[3]) if e0 <= e1 else (q[0], q[1])
                if ((ox - far[0]) * vx + (oy - far[1]) * vy) / (lq * L) < -0.17:
                    continue
                starts.append(q)
        if len(starts) >= 2 and any(ang(a, b) >= 20 for a in starts for b in starts if a is not b):
            return True
    return False


def _twin_line(pool, q, s, h, circle=None):
    """q 와 길이가 비슷한(0.7~1.4배) 나란한 선이 바로 옆(글자 높이 0.3~4배)에 q 길이의 70% 이상 겹쳐 있는가 — 벽·창틀의 두 줄 선이지 지시선의 가로대가 아니다"""
    import math
    lq = math.hypot(q[2] - q[0], q[3] - q[1])
    if lq <= 0:
        return False
    ux, uy = (q[2] - q[0]) / lq, (q[3] - q[1]) / lq
    for o in pool:
        if o == q or o == s:
            continue
        if circle is not None and all(math.hypot(px - circle[0], py - circle[1]) <= circle[2] + 0.3 * h for px, py in ((o[0], o[1]), (o[2], o[3]))):
            continue                                      # 부호 원 안의 가름선
        lo = math.hypot(o[2] - o[0], o[3] - o[1])
        if lo < 0.7 * lq or lo > 1.4 * lq or abs((o[2] - o[0]) * uy - (o[3] - o[1]) * ux) > 0.09 * lo:
            continue
        d = abs((o[0] - q[0]) * uy - (o[1] - q[1]) * ux)
        if not (0.3 * h <= d <= 4 * h):
            continue
        a, b = sorted(((o[0] - q[0]) * ux + (o[1] - q[1]) * uy, (o[2] - q[0]) * ux + (o[3] - q[1]) * uy))
        if min(b, lq) - max(a, 0.0) >= 0.7 * lq:
            return True
    return False


def _own_circle(f, x):
    """글자 x 가 자기만의 작은 원 안에 들어 있는가(축선 기호)"""
    import math
    hx = max(x.y1 - x.y0, 1e-9)
    c = _circ(f)
    if not len(c):
        return False
    import numpy as np
    return bool(((c[:, 2] >= 0.5 * hx) & (c[:, 2] <= 2.5 * hx) & (np.hypot(c[:, 0] - x.cx, c[:, 1] - x.cy) <= 0.4 * hx)).any())


# ---------------------------------------------------------------- a6: 부호 옆 X2
X_MULT_RE = re.compile(r"^[xX×]\s*([2-9])$")


def multipliers(f, tags):
    """부호에 바로 붙은 'X2'·'x2'·'×2'. 반환 [(태그 번호, 배수, 확정 여부, 글)].
    '바로 붙은' = 부호 두 글자의 가운데에서 오른쪽으로 글자 높이의 1.8~4.2배, 위아래로 0.8배 안(원 바로 옆). 한 글자는 가장 가까운 부호 하나에만.
    확정은 지시선이 둘로 갈라진 것을 본 때(leader_fork)이고 배수가 2일 때만. 못 보면 후보(곱하지 않음)."""
    if not on("부호옆배수"):
        return []
    from . import schedule2 as S
    part = {id(v) for tg in tags for v in tg[3:5]}        # 부호를 이루는 글자(옆 부호의 번호 글자 X2 등)는 배수 글이 아니다
    marks = [x for x in f.texts if id(x) not in part and X_MULT_RE.match(x.text.strip()) and not _own_circle(f, x)]
    if not marks:
        return []
    out, used = [], set()
    for x in marks:
        best = None
        for i, tg in enumerate(tags):
            t, u = tg[3], tg[4]
            if t is u or i in used:                        # 이미 다른 배수 글이 붙은 부호는 건너뛰고 다음으로 가까운 부호를 본다
                continue
            h = S._height(t)
            cx, cy = (t.cx + u.cx) / 2, (t.cy + u.cy) / 2
            dx, dy = x.cx - cx, x.cy - cy
            if 1.8 * h <= dx <= 4.2 * h and abs(dy) <= 0.8 * h and 0.4 <= S._height(x) / h <= 1.3:
                if best is None or dx < best[0]:
                    best = (dx, i, h)
        if best is None or best[1] in used:
            continue
        i = best[1]
        used.add(i)
        n = int(X_MULT_RE.match(x.text.strip()).group(1))
        try:
            fork = leader_fork(f, tags[i][3], tags[i][4], best[2])
        except Exception:
            fork = None
        sure = bool(fork) and n == 2
        out.append((i, n, sure, x.text.strip()))
    return out


# ---------------------------------------------------------------- a5: 평면도 범례 표 안의 견본 부호
LEGEND_WORD = re.compile(r"번\s*호|부\s*호|재\s*질|범\s*례|체\s*계|LEGEND|예\s*시", re.I)


def _in_ruled_table(f, x, y, h):
    """(x, y) 가 괘선 표 안에 있는가: 같은 가로 범위의 가로 괘선이 셋 이상 쌓여 있고 그 자리 위·아래에 모두 있다. 반환 (x0, x1) 또는 None"""
    a = _near_segs(f, x, y, 14 * h)
    groups = {}
    for x0, y0, x1, y1 in a:
        if abs(y0 - y1) > 0.05 * h:
            continue
        lo, hi = min(x0, x1), max(x0, x1)
        if not (lo <= x - 2 * h and hi >= x + 2 * h) or not (10 * h <= hi - lo <= 200 * h) or abs(y0 - y) > 14 * h:
            continue
        groups.setdefault((round(lo / h), round(hi / h)), []).append((y0, lo, hi))
    for ys in groups.values():
        lv = sorted({round(v[0] / (0.5 * h)) for v in ys})
        if len(lv) >= 3 and any(v[0] < y for v in ys) and any(v[0] > y for v in ys):
            lo, hi = ys[0][1], ys[0][2]
            # 표의 옆 테두리: 그 자리의 바로 위·아래 가로 괘선 사이를 잇는 세로 괘선이 가로 괘선의 왼쪽 끝이나 오른쪽 끝에 있어야 표다
            # (가로선만 쌓인 계단 디딤판·벽 선 묶음은 표가 아니다)
            up = max(v[0] for v in ys if v[0] < y)
            dn = min(v[0] for v in ys if v[0] > y)
            for ex in (lo, hi):
                for x0, y0, x1, y1 in _near_segs(f, ex, (up + dn) / 2, 1.0 * h):
                    if abs(x0 - x1) <= 0.05 * h and abs(x0 - ex) <= 0.5 * h and min(y0, y1) <= up + 0.3 * h and max(y0, y1) >= dn - 0.3 * h:
                        return lo, hi
    return None


def legend_samples(frames_tags):
    """창호평면도 장마다 같은 자리의 표 칸 안에 되풀이되는 견본 부호. frames_tags: [(도곽, 태그 목록)]. 반환 {도곽 번호(목록 순서): {태그 번호}}.
    조건(모두): 평면도 장이 셋 이상 · 같은 부호가 모든 장의 같은 자리(도곽 안 상대 위치, 글자 높이 안)에 있다 ·
    장마다 그 자리가 괘선 표 안이다 · 장마다 그 표 안 가까이(글자 높이 6배)에 '번호'·'부호'·'재질'·'범례'·'체계' 같은 설명 글이 있다.
    층마다 같은 자리에 있는 계단실 문은 표 안이 아니어서 걸리지 않는다."""
    if not on("범례견본제외") or len(frames_tags) < 3:
        return {}
    from . import schedule2 as S
    f0, tags0 = frames_tags[0]
    out = {}
    words = {}
    for i0, tg in enumerate(tags0):
        t = tg[3]
        h = S._height(t)
        rel = (t.cx - f0.bounds[0], t.cy - f0.bounds[1])
        hit = [(0, i0)]
        for k, (f, tags) in enumerate(frames_tags[1:], 1):
            j = next((j for j, g in enumerate(tags) if g[0] == tg[0] and abs((g[3].cx - f.bounds[0]) - rel[0]) <= h
                      and abs((g[3].cy - f.bounds[1]) - rel[1]) <= h), None)
            if j is None:
                break
            hit.append((k, j))
        if len(hit) != len(frames_tags):
            continue
        ok = True
        for k, j in hit:
            f, tags = frames_tags[k]
            g = tags[j]
            x, y = (g[3].cx + g[4].cx) / 2, (g[3].cy + g[4].cy) / 2
            if id(f) not in words:                        # 설명 글은 장마다 한 번만 추린다
                words[id(f)] = [w for w in f.texts if len(w.text) <= 20 and LEGEND_WORD.search(w.text)]
            near = [w for w in words[id(f)] if abs(w.cy - y) <= 6 * h and abs(w.cx - x) <= 200 * h and w is not g[3] and w is not g[4]]
            tb = _in_ruled_table(f, x, y, h) if near else None      # 표는 폭이 글자 높이 200배까지라 그 밖의 글은 볼 필요가 없다
            if tb is None or not any(tb[0] <= w.cx <= tb[1] for w in near):
                ok = False
                break
        if ok:
            for k, j in hit:
                out.setdefault(k, set()).add(j)
    return out


def adjust_plan_tags(frames, raw):
    """평면도 태그 목록(raw: {id(도곽): [태그]})을 그 자리에서 고친다: 범례 견본을 빼고(a5), 확정된 X2 자리는 하나 더 넣는다(a6).
    반환 {'legend': {부호: 뺀 수}, 'x_sure': {부호: 더한 수}, 'x_cand': {부호: 후보 자리 수}, 'notes': {부호: 글}}. 오류가 나면 그 항목만 앞 버전대로."""
    from collections import Counter
    info = {"legend": Counter(), "x_sure": Counter(), "x_cand": Counter(), "notes": {}, "errors": []}
    ft = [(f, raw[id(f)]) for f in frames if id(f) in raw]
    try:
        leg = legend_samples(ft)
        for k, idxs in leg.items():
            f, tags = ft[k]
            for j in sorted(idxs, reverse=True):
                info["legend"][tags[j][0]] += 1
                del tags[j]
    except Exception as ex:
        info["errors"].append(f"범례 견본 찾기 실패(앞 버전대로 둠): {type(ex).__name__}: {ex}")
    for f, tags in ft:
        try:
            ms = multipliers(f, tags)
        except Exception as ex:
            info["errors"].append(f"부호 옆 X2 읽기 실패(도곽 {getattr(f, 'index', '?')}, 앞 버전대로 둠): {type(ex).__name__}: {ex}")
            continue
        add = []
        for i, n, sure, txt in ms:
            code = tags[i][0]
            if sure:
                add += [tags[i]] * (n - 1)
                info["x_sure"][code] += n - 1
            else:
                info["x_cand"][(code, n)] += 1
                as_written = on("부호옆배수글대로")
                if as_written:
                    add += [tags[i]] * (n - 1)          # 도면에 적힌 글대로 센다(지시선이 갈라지는 것은 못 봄 → 표시)
                try:
                    t, u = tags[i][3], tags[i][4]
                    f.tag_candidates.append((code, (t.cx + u.cx) / 2, (t.cy + u.cy) / 2, max(t.y1 - t.y0, 1),
                                             f"부호 옆 {txt} — " + ("글대로 셈, 가리키는 문 확인" if as_written else "지시선이 갈라지는지 못 봄")))
                except Exception:
                    pass
        tags.extend(add)
    for code, n in info["x_sure"].items():
        info["notes"][code] = f"부호 옆 X2 {n}곳은 2개씩 셈(지시선이 둘로 갈라짐)"
    cand = Counter()
    for (code, n), k in info["x_cand"].items():
        cand[code] += k * (n - 1)
    for code, extra in cand.items():
        k = sum(v for (c, _), v in info["x_cand"].items() if c == code)
        if on("부호옆배수글대로"):
            msg = f"부호 옆 X2 {k}곳(+{extra}개)은 X2 글대로 셈, 가리키는 문 확인"
        else:
            msg = f"부호 옆 X2 {k}곳은 지시선이 갈라지는지 못 봐 1개씩만 셈 — 표기대로면 +{extra}개, 확인 필요"
        info["notes"][code] = (info["notes"][code] + "; " if code in info["notes"] else "") + msg
    for code, n in info["legend"].items():
        msg = f"범례 표 안의 견본 부호 {n}개는 세지 않음"
        info["notes"][code] = (info["notes"][code] + "; " if code in info["notes"] else "") + msg
    return info


# ---------------------------------------------------------------- 묶음선 부호
BRACKET_MIN_H = 6


def _open_ends(f, q, s, tol):
    """가로대 q의 양 끝에 줄기 s 외의 다른 선이 하나도 닿지 않는가."""
    for ex, ey in ((q[0], q[1]), (q[2], q[3])):
        for o in _near_segs(f, ex, ey, 2 * tol):
            o = tuple(o)
            if o != q and o != s and _pt_seg(ex, ey, o) <= tol:
                return False
    return True


def _stem_crosses(near, far, q, margin):
    """줄기(near→far)가 가로대 q 를 뚫고 지나가는가(줄기 시작점에서 margin 넘게 떨어진 곳, 가로대의 두 끝이 아닌 안쪽에서)."""
    import math
    ax, ay, bx, by = near[0], near[1], far[0], far[1]
    cx, cy, dx, dy = q
    den = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx)
    if abs(den) < 1e-9:
        return False
    tt = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / den
    uu = ((cx - ax) * (by - ay) - (cy - ay) * (bx - ax)) / den
    L = math.hypot(bx - ax, by - ay)
    lq = math.hypot(dx - cx, dy - cy)
    # 줄기가 가로대를 조금(시작점 여유 margin 의 세 배 남짓) 넘어선 때만: 평면의 선들을 길게 가로지르는 지시선은 받지 않는다
    return margin <= tt * L <= L and L - tt * L <= 3.4 * margin and margin <= uu * lq <= lq - margin


def bracket_line(f, t, u, h):
    """부호에서 나온 줄기 끝에 묶음선(양 끝이 열린 긴 가로대)이 있는가. 반환: 가로대 길이(없으면 0).
    줄기 = 부호 가운데에서 글자 높이 1~3.3배 떨어진 곳에서 시작해 바깥으로 곧게 뻗은 선.
    가로대 = 줄기 먼 끝이 닿은 선으로 줄기와 60도 넘게 꺾였고 길이가 글자 높이 6배 이상, 두 끝 어디에도 다른 선이 닿지 않는다(벽 선은 모서리에서 다른 선과 만난다)."""
    import math
    return max((math.dist(q[:2], q[2:]) for q, _ in _bars(f, t, u, h)), default=0.0)


def _bars(f, t, u, h, trace=False):
    """현장 판정은 종전 그대로. 그림을 대조할 때만 짧거나 양 끝에 갈래가 달린 선도 돌려준다."""
    import math
    x, y = (t.cx + u.cx) / 2, (t.cy + u.cy) / 2
    tol = 0.15 * h
    pool = [tuple(s) for s in _near_segs(f, x, y, 10 * h)]
    for s in pool:
        d0, d1 = math.hypot(s[0] - x, s[1] - y), math.hypot(s[2] - x, s[3] - y)
        near, far = ((s[0], s[1]), (s[2], s[3])) if d0 < d1 else ((s[2], s[3]), (s[0], s[1]))
        dn, df = min(d0, d1), max(d0, d1)
        if not (1.0 * h <= dn <= 3.3 * h) or df < dn + 0.5 * h or df > 10 * h:
            continue
        vx, vy = far[0] - near[0], far[1] - near[1]
        L = math.hypot(vx, vy)
        if L <= 0 or (vx * (near[0] - x) + vy * (near[1] - y)) / (L * max(dn, 1e-9)) < 0.85:
            continue
        wide = [tuple(q) for q in _near_segs(f, far[0], far[1], 0.5 * h)]
        if L > 0.5 * h:
            wide += [tuple(q) for q in _near_segs(f, (near[0] + far[0]) / 2, (near[1] + far[1]) / 2, L / 2) if tuple(q) not in wide]
        for q in wide:
            if q == s:
                continue
            lq = math.hypot(q[2] - q[0], q[3] - q[1])
            if lq < (2 if trace else BRACKET_MIN_H) * h or (_pt_seg(far[0], far[1], q) > tol and not _stem_crosses(near, far, q, 0.3 * h)):
                continue
            # 줄기가 가로대의 끝에 닿은 것(ㄱ자로 꺾인 지시선)은 묶음선이 아니다: 닿은 자리가 두 끝에서 글자 높이만큼은 안쪽이어야 한다
            if min(math.hypot(q[0] - far[0], q[1] - far[1]), math.hypot(q[2] - far[0], q[3] - far[1])) < 1.0 * h and \
                    not _stem_crosses(near, far, q, 0.3 * h):
                continue
            k = abs(vx * (q[2] - q[0]) + vy * (q[3] - q[1])) / (L * lq)
            if k > 0.5:
                continue
            if trace or _open_ends(f, q, s, tol):
                yield q, s


def bracket_codes(plan_counts, codes):
    """codes 가운데 묶음선 부호가 있는 것: {부호: (묶음선 부호 수, 부호 수)}"""
    out = {}
    if not on("묶음선태그") or not codes:
        return out
    from . import schedule2 as S
    for f, fl, tg in getattr(plan_counts, "plan_frames", []) or []:
        for g in tg:
            if g[0] not in codes or g[3] is g[4]:
                continue
            try:
                b = bracket_line(f, g[3], g[4], S._height(g[3]))
            except Exception:
                b = 0
            n, m = out.get(g[0], (0, 0))
            out[g[0]] = (n + (1 if b else 0), m + 1)
    out = {c: v for c, v in out.items() if v[0] and 4 * v[0] >= v[1]}       # 그 부호 자리의 넷에 하나는 묶음선일 때만(스무 곳에 한 곳 닮은 모양은 받지 않는다. W현장은 3곳에 1곳도 있음)
    # 현장 조건: 묶음선으로 그리는 현장은 여러 부호에서 한결같이 나온다. 한두 부호에서 비슷한 모양(갈라진 지시선, 치수선에 닿은 지시선)이
    # 나온 현장은 묶음선 현장이 아니라고 보고 앞 버전대로 평면도 부호 수를 쓴다
    tagged = {g[0] for f, fl, tg in getattr(plan_counts, "plan_frames", []) or [] for g in tg}
    plan_counts.bracket_site = (len(out), len(tagged))
    if len(out) < BRACKET_SITE_MIN or len(out) < BRACKET_SITE_RATIO * len(tagged):
        return {}
    return out


BRACKET_SITE_MIN = 5         # 묶음선 부호(일람표 개수 > 평면도 부호 수이고 묶음선이 달린 부호)가 이만큼은 있어야 묶음선 현장으로 본다
BRACKET_SITE_RATIO = 0.10    # 그리고 평면도에 찍힌 부호 종류의 이 비율 이상


# ---------------------------------------------------------------- 수량 정하기에 끼우는 것 (pipeline_dxf.final_quantities)
def _same_spot(plan_counts, code, tol=0.03):
    """평면도 여러 장에서 이 부호가 같은 자리(도곽 안 상대 위치)에 찍혔는가. 반환 (같은 자리 여부, 장 수, 한 장 최대 수)"""
    pos = (getattr(plan_counts, "positions", None) or {}).get(code) or []
    by = {}
    for idx, rx, ry in pos:
        by.setdefault(idx, []).append((rx, ry))
    if len(by) < 2:
        return False, len(by), max((len(v) for v in by.values()), default=0)
    top = max(by.values(), key=len)
    ok = all(any(abs(rx - a) <= tol and abs(ry - b) <= tol for a, b in top) for v in by.values() for rx, ry in v)
    return ok, len(by), len(top)


CW_MARK = "일람표에서 크기를 못 읽은 커튼월이 평면도"


def quantity_override(c, it, sq, pq, per, E, plan_counts, rules, review_notes=None):
    """수량 변경은 (수량, 근거, 일람표 수, 평면도 수)로 반환. 표시만 할 때는 review_notes에 담고 None(앞 버전대로)."""
    # a7: X표로 지운 일람표 칸 + 평면도에 부호 없음 → 일람표 개수·입면도 추정 개수를 쓰지 않는다
    if on("지운칸") and it is not None and getattr(it, "struck_out", False) and not pq:
        why = getattr(it, "struck_note", "") or "일람표 칸 전체에 X표"
        was = []
        if sq is not None:
            was.append(f"일람표 개수 {sq:g}")
        if E:
            was.append(f"입면도 모양 일치 {E}개")
        return (None, f"수량 없음 — 일람표에서 지워진 부호({why}), 평면도에 부호 없음" + (f": {'·'.join(was)} 는 쓰지 않음" if was else ""), sq, pq)
    # a11: 층 평면도에 부호 글자 없이 창 그림만 있는 세대 창 (네 조건을 다 통과한 것만, takeoff/planwin67.py)
    if on("층평면도창그림") and not pq and it is not None:
        pw = (getattr(plan_counts, "planwin", None) or {}).get(c)
        if pw and pw.get("qty"):
            return (pw["qty"], pw["note"], sq, pq)
    typ = c.split("·")[-1].split("-")[0]
    R = (rules or {}).get("다층창호", {})
    # a4: 같은 자리만으로는 한 창인지 확정할 수 없다.
    if on("크기없는커튼월층마다안셈") and pq and it is None and typ in R.get("항상종류", ["ACW", "CW", "SCW"]):
        same, n_fr, top = _same_spot(plan_counts, c)
        if same and n_fr >= 2 and top < pq:
            mark = f"{CW_MARK} {n_fr}장의 같은 자리에 찍힘"
            if on("크기없는커튼월_한장수"):
                return (top, f"평면도 집계({mark} → 층마다 더하지 않고 한 장에 찍힌 {top}곳, "
                             f"반복 표기 합 {pq}; 여러 층에 걸친 창인지 일람표·입면도 확인 필요)", sq, pq)
            if review_notes is not None:
                review_notes[c] = f"{mark} — 여러 층에 걸친 창이면 {top}개, 확인 필요"
    # 묶음선 부호: 실제 부호 자리 수(br[1])와 층수를 반영한 평면도 집계(pq)는 다를 수 있다.
    counted = (getattr(plan_counts, "bracket_notes", None) or {}).get(c)
    if counted and pq:
        # 일람표와 다를 때에도 그림으로 확인한 평면도 수를 쓴다. 일치·입면 검산은 기존 판정 뒤에 덧붙인다.
        # 검토자 p2-1: 일람표와 입면도 검산이 서로 같고 그림으로 센 수만 다르면 종전 대조에 맡겨 확인 글을 남긴다(수는 평면도 수 그대로).
        if sq is not None and sq != pq and E != pq and E != sq:
            return (pq, f"평면도 집계 ({counted})", sq, pq)
        if review_notes is not None:
            review_notes[c] = counted
        return None
    pending = (getattr(plan_counts, "bracket_pending", None) or {}).get(c)
    if on("묶음선태그") and pq and (pending or (sq is not None and sq > pq)) and getattr(it, "layout", "") != "doorlist":
        br = (getattr(plan_counts, "bracket", None) or {}).get(c)
        if br:
            from .pipeline_dxf import is_multistorey
            mark = f"평면도 부호 {br[1]}개 가운데 {br[0]}개가 묶음선으로 창 여러 개를 가리킴"
            if on("묶음선일람표개수") and sq is not None and sq > pq and not is_multistorey(it, per, rules):
                return (sq, f"일람표 ({mark} — 선이 가리키는 창 수를 세지 못해 "
                            f"일람표 개수 {sq:g} 로 냄, 평면도 부호 수는 {pq}; 확인 필요)", sq, pq)
            if review_notes is not None:
                schedule = f"일람표 {sq:g}개" if sq is not None else "일람표 수량 미표기"
                review_notes[c] = f"{mark} — 실제 창 수는 더 많을 수 있음({schedule}), 확인 필요"
                if pending:
                    review_notes[c] += f" ({pending})"
    return None


# ---------------------------------------------------------------- x_h: 위가 반원인 창
ROUND_SAY = "위가 둥근 창 — 면적·유리·코킹은 네모 기준"


def round_top(it):
    """일람표 그림 칸에 창 폭의 절반쯤을 반지름으로 하는 위쪽 원호가 있고, 그 양 끝에서 창틀 세로선이 내려가는가."""
    f, reg, w = getattr(it, "region_sheet", None), getattr(it, "region", None), it.width
    if f is None or not reg or not w or not getattr(f, "arcs", None):
        return False
    x0, y0, x1, y1 = reg
    mine = [a for a in f.arcs if x0 <= a[0] <= x1 and y0 <= a[1] - a[2] <= y1]
    if not mine:
        return False
    # 도면 1단위의 mm: 칸 안 가로 치수에서. 없으면 1:1
    sc = sorted(d["val"] / (d["span"][1] - d["span"][0]) for d in (getattr(f, "dims", None) or ())
                if d.get("o") == "h" and d["span"][1] > d["span"][0] and x0 <= d.get("tx", x0 - 1) <= x1 and y0 <= d.get("ty", y0 - 1) <= y1)
    k = sc[len(sc) // 2] if sc else 1.0
    for cx, cy, r, a0, a1, am in mine:
        if abs(2 * r * k - w) > 0.1 * w:
            continue
        ends = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in (a0, a1)]
        chord = abs(ends[0][0] - ends[1][0])
        if not (250 <= am <= 290 and abs(ends[0][1] - ends[1][1]) <= 0.05 * r and chord >= 1.8 * r):     # 화면 좌표에서 위 = 270도
            continue
        if all(any(abs(s[0] - s[2]) <= 0.01 * r and abs(s[0] - ex) <= 0.05 * r and abs(s[1] - s[3]) >= 0.2 * r
                   and min(s[1], s[3]) <= ey + 0.05 * r and max(s[1], s[3]) >= ey + 0.2 * r for s in f.segments) for ex, ey in ends):
            return True
    return False


# ---------------------------------------------------------------- x_h: 일람표가 말하는 층에 부호가 없는 창
_FL = r"\d{1,2}(?:F|층)(?:[,~∼\-]\d{1,2}(?:F|층))*"
_NOTE_LIST = re.compile(r"해당층[:：](" + _FL + r")(?![,~∼\-.…\d])")       # 빈칸을 모두 뺀 글에서
_LOC_LIST = re.compile(r"[가-힣]\((" + _FL + r")\)")                        # 'A동 복도(3F,5F)'. 'C-TYPE(3F,…)' 는 아니다


_PAIR_TAIL = re.compile(r"(?<=\d)[A-Za-z]$")


def _floor_set(s):
    out = set()
    for part in s.split(","):
        ns = [int(x) for x in re.findall(r"\d{1,2}", part)]
        if ns:
            out.update(range(min(ns), max(ns) + 1))
    return {f"{n}F" for n in out}


def listed_floors(text):
    """일람표 칸 글의 층 목록 → 층 집합. 해당층 주기가 여럿이면 모두에 든 층만, 위치 글의 목록도 같은 방법. 못 읽으면 빈 집합.
    주기와 위치가 둘 다 있으면 양쪽에 든 층만(R현장2021 AW-53A: 주기 '2F,4F…16F'·위치 '2F' 는 2F. 4F~16F 는 AW-53 의 자리)."""
    t = re.sub(r"\s+", "", text or "")
    got = []
    for rx in (_NOTE_LIST, _LOC_LIST):
        sets = [_floor_set(m.group(1)) for m in rx.finditer(t)]
        if rx is _NOTE_LIST and len(sets) != t.count("해당층"):
            # 끝까지 못 읽는 해당층 주기('C-TYPE(4F…)')가 있으면 주기는 쓰지 않는다. 남는 목록이 옆 칸 것일 수 있다(R현장2020 AW-45)
            continue
        if sets:
            got.append(set.intersection(*sets))
    return set.intersection(*got) if got else set()


def _same_drawing(src, spos, dst, dpos, half, width):
    """src 도곽의 spos 둘레(±half)의 선이 dst 도곽의 dpos 둘레에도 같게 그려져 있고, 그 안에 창 폭 길이의 선이 있는가."""
    def near(f, p):
        return [(a - p[0], b - p[1], c - p[0], d - p[1]) for a, b, c, d in f.segments
                if abs(a - p[0]) <= half and abs(c - p[0]) <= half and abs(b - p[1]) <= half and abs(d - p[1]) <= half
                and abs(a - c) + abs(b - d) >= 30]
    A, B = near(src, spos), near(dst, dpos)
    need = 0.8
    if len(A) < 8 and half < 3500:
        # 부호 글자가 창에서 떨어져 찍혀 둘레에 선이 거의 없다(R현장2021 AW-52 는 창에서 3m). 넓혀 보고, 창 하나가 빠져도 넘지 않게 95% 를 요구
        half, need = 3500.0, 0.95
        A, B = near(src, spos), near(dst, dpos)
    if len(A) < 8 or len(A) > 4000 or len(B) > 4000:
        return False
    grid = {}
    for s in B:
        grid.setdefault((int((s[0] + s[2]) // 200), int((s[1] + s[3]) // 200)), []).append(s)

    def has(s):
        i, j = int((s[0] + s[2]) // 200), int((s[1] + s[3]) // 200)
        for u in (v for x in (i - 1, i, i + 1) for y in (j - 1, j, j + 1) for v in grid.get((x, y), ())):
            for w in (u, (u[2], u[3], u[0], u[1])):
                if all(abs(s[k] - w[k]) <= 30 for k in range(4)):
                    return True
        return False
    hit = [s for s in A if has(s)]
    return len(hit) >= need * len(A) and (width is None or any(width - 200 <= ((s[0] - s[2]) ** 2 + (s[1] - s[3]) ** 2) ** 0.5 <= width + 100 for s in hit))


def _unmarked_window(it, plan_frames, floor):
    """floor 의 평면도에서 다른 층에 it.code 가 찍힌 것과 같은 자리(같은 부호끼리로 두 장을 맞춤)에 부호 없이 같은 그림이 있는가."""
    target = next(((f, tg) for f, fl, tg in plan_frames if floor in fl), None)
    if target is None or not it.width:
        return False
    df, dtg = target
    rel = lambda f, t: (t.cx - f.bounds[0], t.cy - f.bounds[1])
    for sf, _fl, stg in plan_frames:
        mine = [t for t in stg if t[0] == it.code]
        if sf is df or not mine:
            continue
        votes = {}
        for a in stg:
            for b in dtg:
                if a[0] == b[0]:
                    p, q = rel(sf, a[3]), rel(df, b[3])
                    d = (q[0] - p[0], q[1] - p[1])
                    votes.setdefault((round(d[0] / 200), round(d[1] / 200)), []).append(d)
        best = max(votes.values(), key=len, default=[])
        if len(best) < 3:
            continue
        ox, oy = sum(d[0] for d in best) / len(best), sum(d[1] for d in best) / len(best)
        for t in mine:
            sp = (t[3].cx, t[3].cy)
            r = rel(sf, t[3])
            dp = (r[0] + ox + df.bounds[0], r[1] + oy + df.bounds[1])
            if any(((u[3].cx - dp[0]) ** 2 + (u[3].cy - dp[1]) ** 2) ** 0.5 <= max(600, it.width / 2) for u in dtg):
                continue                    # 그 자리에 다른 부호가 있다
            if _same_drawing(sf, sp, df, dp, float(it.width), float(it.width)):
                return True
    return False


def floor_gap_checks(items, plan_counts, log=print):
    """일람표의 층 목록에 있으나 평면도 집계가 0인 층 → 그 부호의 메모에 표시(수량은 그대로), it.floor_gap 에 층을 남긴다."""
    if not on("해당층_부호없음"):
        return []
    from .pipeline_dxf import is_multistorey
    pfs = list(getattr(plan_counts, "plan_frames", None) or [])
    covered = {x for _, fl, _ in pfs for x in fl}
    out = []
    for it in items:
        try:
            if getattr(it, "layout", "") == "doorlist":
                continue
            per = plan_counts.get(it.code) or {}
            if sum(per.values()) <= 0 or is_multistorey(it, per, MULTI_RULES):
                continue
            want = listed_floors(" ".join(str(getattr(it, k, "") or "") for k in ("spec_text", "location", "frame")))
            # 끝 글자만 다른 짝 부호(AW-53 · AW-53A)가 그 층에 있으면 주기가 짝을 함께 적은 것일 수 있어 빠진 층으로 보지 않는다
            base = _PAIR_TAIL.sub("", it.code)
            paired = {fl for c, n in plan_counts.items() if c != it.code and _PAIR_TAIL.sub("", c) == base
                      for fl, k in n.items() if k}
            miss = sorted((x for x in want & covered if not per.get(x) and x not in paired), key=lambda x: int(x[:-1]))
            if not miss:
                continue
            it.floor_gap = miss
            ko = ", ".join(x[:-1] + "층" for x in miss)
            say = f"일람표 해당층 {', '.join(miss)} 인데 {ko} 평면도에 부호 없음 — 창이 더 있을 수 있음"
            if on("해당층_같은자리_창그림"):
                try:
                    drawn = [x for x in miss if _unmarked_window(it, pfs, x)]
                except Exception as ex:
                    drawn = []
                    log(f"  !! {it.code}: 같은 자리 창 그림 확인 실패({type(ex).__name__})")
                if drawn:
                    say += f"; {', '.join(x[:-1] + '층' for x in drawn)} 같은 자리에 부호 없는 창 그림 있음"
            it.notes.append(say)
            out.append(f"{it.code}: {say}")
        except Exception as ex:
            log(f"  !! {it.code}: 해당층 점검 실패(표시 없이 둠): {ex}")
    return out


# ---------------------------------------------------------------- x_h: 번호를 묶어 적은 문 줄
def door_range_checks(frames, kinds, items):
    """확인사항 맨 위에 올릴 글: 못 편 범위 줄, 편 번호가 평면도에 없거나 일부만 있는 범위. 편 문의 메모에도 적는다. 수량은 바꾸지 않는다."""
    out = list(dict.fromkeys(m for f in frames for m in (getattr(f, "door_range_unread", None) or ())))
    groups = {}
    for it in items:
        if getattr(it, "door_range", ""):
            groups.setdefault((it.door_range, it.sheet), []).append(it)
    if not groups:
        return out
    words = {re.sub(r"[\s\-]", "", t.text).upper() for k in ("plan", "tagplan") for f in kinds.get(k, []) for t in f.texts if len(t.text) <= 12}
    for (text, _), got in groups.items():
        miss = [it.door_range_word for it in got if it.door_range_word.upper() not in words]
        if not miss:
            continue
        if len(miss) == len(got):
            say = f"번호 범위 줄 '{text}' 의 번호가 평면도에 하나도 없음 → 수량은 목록대로 둠, 확인"
        else:
            say = f"번호 범위 줄 '{text}' 의 번호 가운데 평면도에 없는 것: {', '.join(miss)} → 수량은 목록대로 둠, 확인"
        out.append(say)
        for it in got:
            it.notes.append(say)
    return out


# ---------------------------------------------------------------- 평면도 집계 뒤 점검 (pipeline_dxf.run_dxf 끝)
def finish(frames, kinds, items, plan_counts, adj, plan_tags, title_floors, diag, log=print):
    """run_dxf 끝에서 한 번: a5·a6 근거 글, a2 경고(제목 없는 장의 부호, 부호를 못 읽은 일람표 장), a8(평면도 부호 0), 묶음선 부호.
    결과는 plan_counts.a67_top(확인사항 맨 위 글), a67_reasons(신뢰도 까닭)에 둔다."""
    import os
    from . import schedule2 as S
    from .frames import TITLE_KW
    top, reasons = [], []
    plan_counts.a67_top, plan_counts.a67_reasons = top, reasons
    # a5·a6
    adj = adj or {}
    for e in adj.get("errors", []):
        log("  !! " + e)
        diag.append(e)
    fr_ = plan_counts.floor_rule
    for code, msg in (adj.get("notes") or {}).items():
        for full in [k for k in plan_counts if k == code or k.split("·")[-1] == code] or [code]:
            fr_[full] = (fr_[full] + "; " if fr_.get(full) else "") + msg
    if CFG.get("_오류"):
        top.append("rules.json 의 '도면장' 값을 읽지 못해 그 묶음을 모두 끄고 계산함(v66 방식) → 규칙표 확인")
    if adj.get("legend"):
        m = "평면도 범례 표 안의 견본 부호는 세지 않음: " + ", ".join(f"{c} {n}개" for c, n in sorted(adj["legend"].items())) + " (장마다 같은 자리의 표 칸 안, 옆에 설명 글)"
        diag.append(m)
        top.append(m + " → 범례가 맞는지 확인")
    if adj.get("x_sure"):
        diag.append("부호 옆 X2 를 2개로 셈(지시선이 둘로 갈라짐): " + ", ".join(f"{c} +{n}" for c, n in sorted(adj["x_sure"].items())))
        top.append(diag[-1] + " → 그 자리의 문·창 수를 평면도에서 확인")
    if adj.get("x_cand"):
        from collections import Counter
        cc = Counter()
        for (code, n), k in adj["x_cand"].items():
            cc[code] += k * (n - 1)
        if on("부호옆배수글대로"):
            m = "부호 옆 X2 를 글대로 셈(지시선이 갈라지는 것은 못 봄): " + ", ".join(f"{c} +{n}개" for c, n in sorted(cc.items()))
        else:
            m = "부호 옆 X2 가 있으나 지시선이 갈라지는지 못 봐 1개씩만 센 자리: " + ", ".join(f"{c} (표기대로면 +{n}개)" for c, n in sorted(cc.items()))
        diag.append(m)
        top.append(m + " → 그 자리의 문·창 수를 평면도에서 확인")
    top += [d for d in diag if d.startswith("표제란과 그림 안 제목의 층이 다름")]          # a10
    try:
        for m in door_range_checks(frames, kinds, items):
            diag.append(m)
            top.insert(0, m)
    except Exception as ex:
        log(f"  !! 문 번호 범위 줄 점검 실패: {ex}")
    if on("둥근창_표시"):
        round_ = []
        for it in items:
            try:
                if round_top(it):
                    it.notes.append(ROUND_SAY)
                    round_.append(it.code)
            except Exception as ex:
                log(f"  !! {it.code}: 둥근 창 확인 실패({type(ex).__name__})")
        if round_:
            m = f"{ROUND_SAY}: {', '.join(round_[:30])}" + (" …" if len(round_) > 30 else "")
            diag.append(m)
            top.append(m + " → 실제 모양대로 면적·코킹을 따로 확인")
    try:
        gaps = floor_gap_checks(items, plan_counts, log=log)
        if gaps:
            m = f"일람표의 해당층에 평면도 부호가 없는 창 {len(gaps)}줄: " + " / ".join(gaps[:12]) + (" …" if len(gaps) > 12 else "")
            diag.append(m)
            top.append(m + " → 수량은 평면도 집계 그대로")
    except Exception as ex:
        log(f"  !! 해당층 점검 실패: {ex}")
    # a8: 평면도 부호를 하나도 못 셈
    counted = [it for it in items if getattr(it, "layout", "") != "doorlist"]
    n_plan = sum(sum(v.values()) for v in plan_counts.values())
    if on("일람표수량뿐알림") and counted and n_plan == 0:
        n_q = sum(1 for it in counted if it.qty is not None)
        m = (f"평면도에서 창호 부호를 하나도 세지 못함 → 수량은 전부 일람표에 적힌 개수({n_q}부호)이고 일람표에 개수가 없는 {len(counted) - n_q}부호는 수량 없음. "
             "창호평면도(안내도) 장을 못 찾았거나 부호 양식을 못 읽은 것 — 평면도와 대조할 것")
        top.insert(0, m)
        reasons.append((2, "평면도에서 창호 부호를 하나도 세지 못해 수량이 전부 일람표 개수"))
        diag.append(m)
    # a2: 제목 없는(분류 안 된) 도곽에 창호 부호가 여럿 / 제목은 창호일람표인데 부호를 못 읽은 장
    if on("제목없는장경고"):
        st_ = dict(S.STACKED)
        lost = []
        used_ids = {id(f) for k in ("plan", "tagplan", "schedule", "elevation") for f in kinds.get(k, [])}
        for f in frames:
            if id(f) in used_ids:
                continue
            title = (getattr(f, "title", "") or "").strip()
            if title and TITLE_KW.search(title) and not getattr(f, "title_from_file", False):
                continue
            try:
                tg = plan_tags(f, probe=True) if items else S.find_tags(f, probe=True)
            except Exception:
                continue
            if len(tg) >= 3 and len({g[0] for g in tg}) >= 2:
                lost.append((title, f.index, getattr(f, "file", "") or "", len(tg)))
        S.STACKED.clear()
        S.STACKED.update(st_)
        if lost:
            m = (f"제목이 없거나 분류하지 못한 도곽 {len(lost)}장에 창호 부호가 여럿 있음: "
                 + ", ".join(f"'{t or '(제목 없음)'}'(도곽 {i}" + (f", {os.path.splitext(fn)[0]}" if fn else "") + f") 부호 {n}개" for t, i, fn, n in lost[:8])
                 + (" …" if len(lost) > 8 else "") + " → 창호평면도·일람표인데 빠진 것인지 도면 확인(이 장의 부호는 수량에 들어 있지 않음)")
            top.append(m)
            reasons.append((1, f"제목 없는 도곽 {len(lost)}장에 창호 부호가 있음(평면도·일람표가 빠졌을 수 있음)"))
            diag.append(m)
        plan_counts.untitled_tag_frames = lost
        empty = [(f.title, f.index, getattr(f, "file", "") or "") for f in kinds.get("schedule", []) if getattr(f, "_s67_n_items", None) == 0]
        if empty:
            m = (f"제목은 창호일람표인데 부호를 하나도 못 읽은 장 {len(empty)}장: "
                 + ", ".join(f"'{t}'(도곽 {i}" + (f", {os.path.splitext(fn)[0]}" if fn else "") + ")" for t, i, fn in empty[:8]) + (" …" if len(empty) > 8 else "")
                 + " → 그 장의 창호는 결과에 없음, 도면 확인")
            top.append(m)
            reasons.append((1, f"부호를 못 읽은 창호일람표 장 {len(empty)}장"))
            diag.append(m)
        plan_counts.empty_schedule_frames = empty
    # 현장 판정은 종전과 같다. 통과한 현장에서는 일람표 개수에 관계없이 모든 자리의 선을 본다.
    try:
        need = {it.code: it.qty for it in counted if it.qty is not None and 0 < sum(plan_counts.get(it.code, {}).values()) < it.qty}
        plan_counts.bracket = bracket_codes(plan_counts, set(need))
        if plan_counts.bracket and on("묶음선창세기"):
            try:
                from . import bracket67
                result = bracket67.evaluate(plan_counts, counted, log)
                if result is not None:
                    updates, fc, notes, pending, failed, _ = result
                    plan_counts.update(updates)
                    plan_counts.frame_counts = fc
                    plan_counts.bracket_notes = notes
                    plan_counts.bracket = pending
                    plan_counts.bracket_pending = failed
                    if notes:
                        diag.append(f"묶음선 그림 집계 {len(notes)}부호 — " + ", ".join(
                            f"{c} {sum(updates[c].values())}개" for c in sorted(notes)))
            except Exception as ex:
                log(f"  !! 묶음선 창 세기 실패(앞 버전대로 둠): {ex}")
        try:
            from . import bracket67
            for c, (per, sheets_, say) in bracket67.forked(plan_counts, counted).items():      # v70
                plan_counts[c] = per
                for fl, q in sheets_.items():
                    if fl in getattr(plan_counts, "frame_counts", {}):
                        plan_counts.frame_counts[fl][1][c] = q
                plan_counts.bracket_notes = {**(getattr(plan_counts, "bracket_notes", None) or {}), c: say}
                plan_counts.bracket.pop(c, None)
                diag.append(f"{c}: {say}")
        except Exception as ex:
            log(f"  !! 십자 부호 갈래 세기 실패(앞 버전대로 둠): {ex}")
        if plan_counts.bracket:
            schedule = {it.code: it.qty for it in counted}
            pairs = ", ".join(f"{c} 평면도 {sum(plan_counts.get(c, {}).values()):g} / 일람표 "
                              + (f"{schedule[c]:g}" if schedule.get(c) is not None else "미표기")
                              for c in sorted(plan_counts.bracket))
            mode = "여러 층에 걸친 창 외에는 일람표 개수로 냄" if on("묶음선일람표개수") else "묶음선만으로 수량을 바꾸지 않음"
            m = f"묶음선 부호 {len(plan_counts.bracket)}개({mode}) — {pairs} → 선이 가리키는 실제 창 수 확인 필요"
            top.append(m)
            reasons.append((1, m))
            diag.append(m)
    except Exception as ex:
        plan_counts.bracket = {}
        log(f"  !! 묶음선 부호 찾기 실패(앞 버전대로 둠): {ex}")
    # a11: 층 평면도에 부호 없이 창 그림만 있는 세대 창
    plan_counts.planwin = {}
    if on("층평면도창그림"):
        try:
            from . import planwin67 as _pw
            plan_counts.planwin = _pw.evaluate(frames, counted, plan_counts, plan_tags, title_floors) or {}
            ok = {c: v for c, v in plan_counts.planwin.items() if v.get("qty")}
            no = {c: v for c, v in plan_counts.planwin.items() if not v.get("qty")}
            if ok:
                m = ("층 평면도의 창 그림으로 센 세대 창(평면도에 부호 글자 없음, 세대 형 글자·형 평면도와 맞음): "
                     + ", ".join(f"{c} {v['qty']}" for c, v in sorted(ok.items())) + " — 한 현장에서만 확인한 방법, 일람표 개수와 다르면 평면도 확인")
                top.append(m)
                diag.append(m)
            by = {it.code: it for it in counted}
            for c, v in no.items():
                if v.get("note") and c in by:
                    by[c].notes.append(v["note"])
            if no:
                diag.append("층 평면도 창 그림으로 수량을 정하지 못한 세대 창: " + "; ".join(f"{c} — {v['note']}" for c, v in sorted(no.items()))[:600])
        except Exception as ex:
            plan_counts.planwin = {}
            log(f"  !! 층 평면도 창 그림 세기 실패(앞 버전대로 둠): {ex}")


# ---------------------------------------------------------------- 수량을 정한 뒤 (run.py)
UNIT_NOTE = "층 평면도에는 부호가 없고 단위세대 평면도에 부호가 있음"


def _bare_code(c):
    """'FSD-09' 와 'FSD-9' 를 같이 본다."""
    return re.sub(r"(?<!\d)0+(?=\d)", "", str(c).split("·")[-1])


# 일람표의 '위치' 글에서 '층 + 곳 이름' 토막을 뽑는다. 곳 이름 뒤에 사양·재료 글이 이어지면 거기서 끊는다
_PLACE_RE = re.compile(r"((?:지하|지상)?[ \t]?\d{1,2}[ \t]?층|지하층|각[ \t]?층|옥탑[ \t]?층?|옥상[ \t]?층?|지붕[ \t]?층?)((?:[ \t]{0,3}[가-힣]{1,12}){1,6})")
_PLACE_STOP = re.compile(r"^(?:제작|일식|부속|알루미늄|스틸|스텐|강화|조합|정전|업체|지정|사양|색상|두께|철판|유리|도장|제품|상세|참조|개소|일체|[TW]$)")
_PLACE_WIDE = {"홀", "실", "문", "창", "출입문", "방화문", "창호", "내부", "외부", "전면", "후면", "측면", "일부", "각실", "각", "출입구", "부분"}


# 위치 글 뒤에 이어지는 사양 글의 첫머리(두께), 그리고 그 뒤에 남으면 안 되는 층 표기
_PLACE_SPEC = re.compile(r"(?:THK\.?|T)[ \t]{0,3}[=:]?[ \t]{0,3}\d", re.I)
_PLACE_FLOOR = re.compile(r"\d[ \t]{0,3}층|지하|옥탑|옥상|지붕|각[ \t]?층|(?<![A-Za-z0-9])(?:B?\d{1,2}F|RF(?![ \t]{0,3}(?:유리|복층|반사|강화|카드|태그|도어))|PH(?:\d{1,2}F?)?(?![ \t]{0,3}(?:충진|패닉|핸들|[-(])))(?![A-Za-z0-9])")
_PLACE_SEP = re.compile(r"[\s,，·]*")


def _places(it):
    """[(층 글, (곳 이름 낱말…))] — 위치 글이 끝까지 읽힐 때만. 숫자·영문·괄호·층 범위가 남거나,
    넓은 말('홀'·'출입문' 등)만 있는 토막이 하나라도 있으면 빈 목록(어느 자리인지 다 알 수 없음)."""
    text = str(getattr(it, "location", "") or getattr(it, "frame", "") or "")
    if len(text) > 2000:
        return []
    out, pos, rest = [], 0, None
    while rest is None:
        pos = _PLACE_SEP.match(text, pos).end()
        if pos >= len(text):
            break
        m = _PLACE_RE.match(text, pos)
        if not m:
            if not (out and (_PLACE_STOP.match(text[pos:pos + 12].split()[0]) or _PLACE_SPEC.match(text, pos))):
                return []
            rest = pos
            break
        words = []
        for w in re.finditer(r"\S+", m.group(2)):
            if _PLACE_STOP.match(w.group()):
                rest = m.start(2) + w.start()      # 여기부터 사양 글
                break
            words.append(w.group())
        if not any(w not in _PLACE_WIDE for w in words):
            return []
        out.append((re.sub(r"\s|지상", "", m.group(1)), tuple(words)))
        pos = m.end()
    if rest is not None and _PLACE_FLOOR.search(text, rest):
        return []
    return out


def _door_or_window(code):
    """'문' / '창' / None(모름). 부호의 영문 끝 글자: …D 문, …W 창. D 와 W 가 같이 든 부호(ADW)는 모름."""
    m = re.match(r"[A-Z]+", str(code).split("·")[-1].upper())
    s = m.group() if m else ""
    if s in ("WD", "PWD"):              # v67 (x_m): 나무문. 'ADW'(문+창)·'AWD' 는 뜻이 갈려 모름
        return "문"
    if s.endswith("D") and "W" not in s:
        return "문"
    if s.endswith("W") and "D" not in s:
        return "창"
    return None


def same_place(it, items, plan_counts):
    """평면도에 부호가 없는 창 it 의 위치 토막이 모두, 평면도에서 센 다른 부호 하나의 위치 글에 같은 층·같은 낱말로 있으면 (그 부호, 토막 글).
    문과 창은 서로 같은 자리로 보지 않는다. '각층' 은 상대를 센 층 수가 일람표 개수와 같을 때만."""
    mine = _places(it)
    kind = _door_or_window(it.code)
    if not mine or not kind:
        return None
    from .tags import floors_from_title
    for other in items:
        cnt = plan_counts.get(other.code) or {}
        if other.code == it.code or not sum(cnt.values()) or _door_or_window(other.code) != kind:
            continue
        if not set(mine) <= set(_places(other)):
            continue
        on_floor = {f for k, v in cnt.items() if v for f in (floors_from_title(str(k)) or str(k).split()[-1:])}
        if all((len(on_floor) >= 2 and len(on_floor) == getattr(it, "qty", None)) if fl == "각층"
               else set(floors_from_title(fl)) & on_floor for fl, _ in mine):
            return other.code, ", ".join(f"{fl} {' '.join(w)}" for fl, w in mine)
    return None


def top_checks(items, plan_counts, fq, log=print):
    """확인사항 맨 위에 올릴 글. a9(평면도에서 못 찾아 일람표 개수로 낸 창)의 표시도 여기서 붙인다."""
    out = list(getattr(plan_counts, "a67_top", None) or [])
    n_plan = sum(sum(v.values()) for v in plan_counts.values())
    struck = [it for it in items if getattr(it, "struck_out", False) and (fq.get(it.code) or (None, ""))[1].startswith("수량 없음 — 일람표에서 지워진 부호")]
    if struck:
        out.append(f"일람표에서 지워진(X표) 부호 {len(struck)}개는 평면도에도 없어 수량을 내지 않음: " + ", ".join(it.code for it in struck)
                   + " → 정말 없어진 창호인지 확인")
    mark, same = on("일람표만있는창"), on("일람표만있는창_같은자리")      # 표시(글)와 같은 자리 확인(초안 비움)은 따로 끈다
    if (mark or same) and n_plan:
        rows, seen, qty_of = [], set(), {}
        for it in items:
            q, basis, sq, pq = fq.get(it.code, (None, "", None, None))
            if getattr(it, "layout", "") == "doorlist" or basis != "일람표" or q is None or pq or getattr(it, "struck_out", False):
                continue
            if it.code in seen:
                continue            # 같은 부호가 두 줄이면 한 번만
            seen.add(it.code)
            qty_of[it.code] = q
            if any("옆 표" in n or "공동 개수" in n for n in it.notes):
                continue            # 개수가 자기 칸 글이 아니라 옆 표·공동 표에서 온 것은 앞 버전대로 둔다
            rows.append(it)
        if mark:
            for it in rows:
                it.notes.append("평면도에서 못 찾아 일람표 개수로 냄")
            unit = {_bare_code(c) for v in (getattr(plan_counts, "unit_types", None) or {}).values() for c in v}
            in_unit = [it for it in rows if _bare_code(it.code) in unit]
            for it in in_unit:
                it.notes.insert(0, UNIT_NOTE)
            if rows:
                area = sum((it.width or 0) * (it.height or 0) / 1e6 * (qty_of.get(it.code) or 0) for it in rows)
                out.append(f"평면도에서 못 찾아 일람표 개수로 낸 창호 {len(rows)}줄(창호 면적 합 {area:,.1f}㎡): "
                           + ", ".join(f"{it.code} {qty_of[it.code]:g}" for it in rows[:30]) + (" …" if len(rows) > 30 else "")
                           + (f" (이 가운데 {', '.join(it.code for it in in_unit)} 는 단위세대 평면도에 부호가 있음)" if in_unit else "")
                           + " → 자료 추정 기준(확신 보통). 평면도에 그 부호가 정말 없는지 확인")
            plan_counts.sched_only_rows = [it.code for it in rows]
        if same:
            dup = []
            for it in rows:
                hit = same_place(it, items, plan_counts)
                if hit:
                    # 이 글이 '수량 근거' 뒤에 붙어 견적서 초안은 그 줄의 수량을 채우지 않는다(estimate_out.fill_release)
                    it.notes.append(f"일람표에서 {hit[0]} 와 같은 자리({hit[1]}) — 두 번 세는지 확인")
                    dup.append(f"{it.code} = {hit[0]} ({hit[1]})")
            if dup:
                out.append(f"일람표 위치가 평면도에서 센 다른 부호와 같은 자리인 창호 {len(dup)}줄: " + ", ".join(dup)
                           + " → 두 번 세는지 확인. 견적서 초안의 수량 칸은 비움")
    # a4: 층별 합과 한 장 수를 구분한다. 표시만 할 때는 채택 수를 한 장 수로 쓰지 않는다.
    cut = []
    for c, v in sorted(fq.items()):
        if not v or not isinstance(v[1], str) or CW_MARK not in v[1]:
            continue
        _, basis, _, pq = v
        if "층마다 더하지 않고" in basis:
            cut.append(c)
        else:
            out.append(f"{c} 평면도 {pq}개 — {basis[basis.index(CW_MARK):]}")
    if cut:
        out.append("일람표에서 크기를 못 읽은 커튼월을 층마다 더하지 않고 한 장의 최대 수로 낸 부호: " + ", ".join(f"{c} {fq[c][0]:g}(반복 표기 합 {fq[c][3]})" for c in cut)
                   + " → 여러 층에 걸친 창인지 일람표·입면도 확인")
    return out


# ---------------------------------------------------------------- a10: 표제란 제목과 그림 안 큰 제목의 층이 다름
_PLAN_WORD = re.compile(r"평면도|안내도|부호도")
_SUB_WORD = re.compile(r"확대|부분|참조|참고|키\s*플랜|KEY\s*PLAN", re.I)       # 한 장 안의 확대도 제목·다른 장을 가리키는 글은 그 장의 제목이 아니다
_FLOOR_PART = re.compile(r"지상|지하|옥탑|지붕|기준|[0-9BFR~\-,·.\s]|층")


def _plan_kind(title):
    """제목에서 층을 뺀 나머지('지상1층 창호평면도' → '창호평면도')"""
    return _FLOOR_PART.sub("", title or "")


def figure_title_floors(plan_frames, floors_from_title):
    """평면도 장마다 표제란 제목의 층과 그림 안 큰 제목의 층을 견준다. 반환 ({id(도곽): (층 목록, 글)}, [표시 글]).
    그림 안 큰 제목 = 그 장 안의 '…층 …평면도' 글 가운데 표제란 제목 글자보다 1.5배 이상 크고 층이 읽히는 것(층이 하나로 정해질 때만).
    표제란 층과 다르면 그림 안 제목의 층으로 읽고 표시한다(표제란은 앞 장을 복사해 안 고친 일이 있다: U현장 두 장).
    다만 그림 안 제목의 층을 표제란과 그림 안 제목에 똑같이 가진 다른 장이 이미 있으면 표제란대로 두고 표시만 한다."""
    if not on("그림안제목층"):
        return {}, []
    found = {}
    for f in plan_frames:
        title = (getattr(f, "title", "") or "").strip()
        tf = tuple(floors_from_title(title))
        if not tf or getattr(f, "parent_title", None) is not None:
            continue
        mine = [t for t in f.texts if t.text.strip() == title]
        if not mine:
            continue
        base = max(t.size for t in mine)
        big = [t for t in f.texts if t.angle == 0 and len(t.text) <= 30 and t.size >= 1.5 * base and _PLAN_WORD.search(t.text)
               and not _SUB_WORD.search(t.text) and floors_from_title(t.text)]
        sets = {tuple(floors_from_title(t.text)) for t in big}
        if len(sets) != 1:
            continue
        ff = next(iter(sets))
        if ff != tf:
            found[id(f)] = (f, tf, ff, big[0].text.strip())
    out, notes = {}, []
    titles = {}
    for f in plan_frames:
        titles.setdefault((getattr(f, "file", ""), tuple(floors_from_title(getattr(f, "title", "") or ""))), []).append(f)
    for fid, (f, tf, ff, txt) in found.items():
        taken = [g for g in titles.get((getattr(f, "file", ""), ff), []) if id(g) not in found]
        # 층마다 파일이 따로인 현장: 다른 파일에 같은 종류의 평면도가 그 층을 이미 갖고 있으면 표제란대로 둔다
        kind = _plan_kind(f.title)
        taken += [g for g in plan_frames if g is not f and id(g) not in found and getattr(g, "file", "") != getattr(f, "file", "")
                  and _plan_kind(getattr(g, "title", "")) == kind and set(floors_from_title(getattr(g, "title", "") or "")) & set(ff)]
        name = f"도곽 {f.index} 표제란 '{f.title}' / 그림 안 제목 '{txt}'"
        if not taken:
            msg = f"표제란과 그림 안 제목의 층이 다름: {name} → 그림 안 제목의 층({'·'.join(ff)})으로 읽음, 확인"
            out[fid] = (list(ff), msg)
        else:
            msg = f"표제란과 그림 안 제목의 층이 다름: {name} → 표제란의 층({'·'.join(tf)})으로 둠, 어느 쪽이 맞는지 확인"
        notes.append(msg)
    return out, notes
