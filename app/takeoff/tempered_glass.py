"""v47 (2026-12-09): 강화도어 유리를 파생물량 유리 면적·유리주위코킹에서 뺀다.

사용자 확정(2026-12-09, 질문모음 나-3) 원문: "강화도어는 유리에 포함안되고 유리는 유리창에만 쓰는거야."
rules.json '자료추정'.'강화도어'.'유리에서_제외' 가 true 일 때만(false 거나 없으면 v46 과 같음: 빼지 않고 겹침 표시만).

범위(주 세션 지시 2026-12-09):
  - 빼는 것은 jaryo3.tempered_rows 가 **확정**으로 올린 강화도어·세이프도어 부호의 **문짝 유리**만.
  - 같은 틀에 고정창(옆창·상부창)이 있으면 그 유리는 남긴다. 문짝과 고정창을 가를 근거가 그림에 없으면 빼지 않고
    "강화도어 문짝 유리가 섞여 있을 수 있음, 확인" 표시. 지어내지 않는다.
  - 강화도어 **후보**(수량 비움) 줄의 문은 빼지 않고 표시만.
  - 강화도어가 아닌 유리문(문 부호의 유리)은 지금 그대로 두고 "문 유리 포함(강화도어 아님), 유리창만 낼지 확인" 표시와 면적 합만.
  - 유리주위코킹은 뺀 유리에 딸린 만큼(그 유리 칸의 둘레 × 면수 × 수량) 같이 뺀다.

문짝 유리를 가르는 방법(일람표 그림, takeoff.sashes 와 derived.pane_perimeter 를 불러 쓰기만 한다):
  1. 부호 하나의 문짝 수 L = 확정 플로어힌지 수 ÷ 그 부호 수량(정수가 아니면 못 가름).
  2. 그림의 열림 표시 중 바닥까지 닿는 짝(sashes 의 floor: 아랫변이 그림 아랫변에 닿고 높이 1,500 이상)이 정확히 L 개.
  3. 그 짝마다 열림 표시가 든 유리 칸(pane_perimeter 의 칸)이 하나씩, 서로 다름.
  4-가. 유리 칸이 모두 문짝 칸이면(고정창 칸 없음) 그 부호의 유리 전체가 문짝 유리 → 유리 면적(W×H)·유리주위코킹 전부 뺀다.
  4-나. 고정창 칸이 있으면 문짝 폭·높이를 치수 글로 다 읽은 짝(sashes 의 sure)일 때만 Σ(짝 폭×높이)를 유리 면적에서,
        문짝 칸 둘레를 유리주위코킹에서 뺀다. 아니면 못 가름(표시).
  유리가 두 겹(이중창)인 부호는 문짝도 두 겹인지 알 수 없어 못 가름.

v50 (2026-12-09): 강화도어가 아닌 유리문(틀 있는 유리문, 자동문 등)의 문짝 유리도 뺀다.
사용자 확정(2026-12-09) — 질문 "강화도어가 아닌 유리문(틀 있는 유리문, 자동문 등)의 유리도 유리 면적에서 빼야 하나요?" 에 "네 그들은 따로 입니다".
rules.json '자료추정'.'유리문'.'유리에서_제외' 가 true 일 때만(false 거나 없으면 v49 와 같음). 검토 docs/검토_2026-12-09_유리문유리.md 의 조건:
  - 대상: 문 부호(종류에 D 가 든 부호)와 문 번호 목록 양식의 문. v47 의 '문 유리 포함(강화도어 아님)' 표시 부호, 강화도어 후보 문.
    v47 확정 강화도어 중 v47 방법(플로어힌지 문짝 수)으로 못 가른 문 부호는 같은 문짝 수로 아래 방법을 한 번 더 쓴다.
    창 부호(AW 등)는 v47 확정 강화도어만(그대로).
  - 여닫이: 'D'·바닥 접촉·열림 사선만으로 빼지 않는다. 바닥까지 닿는 열림 짝(sashes floor)의 폭·높이를 치수 글로 읽고(가까운 두 치수가
    다 맞으면 경계선 검사를 통과하는 값이 하나일 때만), 높이가 문 높이(1,800) 이상이고, 그 치수 상자 안에 유리 칸이 있어야 문짝으로 본다.
    문짝 수는 바닥까지 닿는 열림 짝 수. doorleaf.figure_leaves(1)·figure_two_leaves(2)가 수를 정하면 그 수와 같아야 한다.
    평면도 열림호 대조는 하지 않는다(일람표 그림만).
  - 미닫이·자동문(글에 자동문·미닫이·슬라이딩·행거·접이 표기): 그림 안 글(OPEN·가동·FIX·고정)로 어느 짝이 움직이는지 특정될 때만
    그 짝을 뺀다. 이동 화살표·평면 상세는 아직 읽지 않는다 → 글로 특정 못 하면 미확인.
  - 부호 전체 차감: 유리 칸이 모두 문짝 치수 상자 안에 있고, 문짝 치수 합이 외곽 W×H 의 98~102% 일 때만.
    두께혼합 표기, 이중창, 글에 고정창 표기(FIX·고정창·'창 :')가 있는데 그림은 전부 문짝인 경우는 전체 차감 보류.
    v70: 다만 창틀 모서리로 확인한 W×H 를 열림 짝 그림이 거의 다(85%) 채우고 F 글 든 칸이 없으면(고정창 칸이 하나도 없음) 글에 창 유리가 있어도 빼고 어긋남을 표시.
  - 일부 차감: 문짝 치수 합(면적)과 문짝 치수 상자 안 유리 칸 둘레(코킹). 같은 틀의 고정창(옆창·상부창) 유리는 남긴다
    (조정 세션의 해석 — 사용자 확정은 '일반 유리문도 별도'까지).
  - 못 가르면 빼지 않고 '유리문 유리가 섞여 있을 수 있음, 확인' + 부호 전체 유리 면적(문짝 면적이 아님).
  - 문 번호 목록 양식(R현장·O현장)은 문 번호 → 참조 부호·상세 → 문짝이 이어질 때만. 지금은 목록 줄에 그림이 없어 모두 미확인.
  - 유리 면적 없이 유리주위코킹만 잡힌 문 부호(유리 사양 글이 없는 부호)도 같은 방법으로 코킹만 뺀다.

v51 (2026-12-12): 못 갈라 남은 문 유리 줄이기 — 그림을 못 읽던 곳만 보강(빼는 대상·조건은 v47·v50 그대로). 조사 docs/조사_v51_문유리/조사.md.
  - 한 틀에 양개문이 여럿이고 짝마다 폭 치수가 없으면 왼쪽부터 이웃 짝 둘을 한 폭 치수로(v50 의 '두 짝 한 치수'를 여러 쌍으로).
  - W×H 외곽 가로선이 나눔선마다 끊겨 형판을 못 찾으면 같은 높이 선 조각을 이어 길이 W 인 선을 찾는다(joined_template, 이 파일에서만).
  - 치수 끝과 짝 상자 사이 띠가 최소유리폭(150) 이하이고 다른 유리 칸이 걸치지 않으면 그 띠를 틀로 보고 끝 허용을 그 폭만큼 넓힌다
    (어느 치수도 보통 검사를 통과하지 못했을 때만, 가장 짧은 구간 하나).
  - 창 부호(R현장SSW·AW)라도 강화도어 확정 줄에 오른 것은 v47 방법으로 못 가르면 같은 문짝 수로 위 판독을 한 번 더 쓴다.

v62 (2026-12-24): 큰 틀(고정창 사이에 외여닫이 유리문이 여럿인 그림) 문짝. 문짝은 takeoff/bigframe_doors 가 읽어 ev.big 에 두고 여기서 뺀다
(rules '자료추정'.'유리문'.'큰틀문짝', 끄면 v61 과 같음).
  - 앞 방법(공통 그림·v47·v50)으로 이미 빼는 부호는 큰 틀 판독(ev.big_ref)과 문짝 수·자리·면적이 같을 때만 뺀다(두 번 빼지 않음).
  - 유리주위코킹은 면적과 따로: 산출돼 있고 그 문짝 유리 칸이 산출에 들어 있는 것이 확인될 때만 그 칸 둘레를 뺀다.
  - 확정 강화도어의 '부호 전체' 차감(split_door)은 문짝 높이 치수가 부호 높이와 같고 문 위에 고정 표시(F)나 따로 적힌 높이 치수가 없을 때만.
"""
import copy
import re
from collections import defaultdict

from . import derived as D
from . import pieces as PC

USER_DATE = "2026-12-09"
USER = f"사용자 확정({USER_DATE}): 강화도어 유리는 유리 면적에 넣지 않음"
MIXED = "강화도어 문짝 유리가 섞여 있을 수 있음, 확인"
CAND = "강화도어 후보 문의 유리 — 빼지 않음, 확인"
DOOR_GLASS = "문 유리 포함(강화도어 아님), 유리창만 낼지 확인"
USER_D = f"사용자 확정({USER_DATE}): 유리문 유리는 유리 면적에 넣지 않음(유리는 유리창에만)"
MIXED_D = "유리문 유리가 섞여 있을 수 있음, 확인"
NO_LEAF = "그림에 바닥까지 닿는 열림 짝(문짝)이 없음 — 문짝을 못 정함"
SHEET_LABEL = "유리문 유리(유리 면적 제외)"
CAULK_KEY = "유리주위코킹 (m)"
DOOR_TYPE_RE = re.compile(r"D")
TOL = 15
DOOR_MIN_H = 1800          # 바닥까지 닿는 열림 짝을 문짝으로 볼 최소 높이(치수 글). 철물한짝문 '작은문_높이_mm' 과 같은 값
FIX_TXT_RE = re.compile(r"고정창|FIX|픽스|(?<![가-힣])창\s*[:：]", re.I)
LBL_FIX_RE = re.compile(r"^\s*\(?\s*(?:F|FIX(?:ED)?|F\.?I\.?X|고정|고정창|픽스)\s*\)?\s*$", re.I)   # 유리 칸 안 홀로 쓴 'F' 도 고정창 표시(Q현장·E현장·G현장 일람표)
GLASS_WORD_RE = re.compile(r"유리|GLASS|강화|로이|LOW-?E|복층|투명|반사|접합|THK\s*\d+\s*(?:T|MM)?\s*(?:투명|강화)", re.I)
LBL_MOVE_RE = re.compile(r"^\s*\(?\s*(?:OPEN|가동|가동짝|개폐|SLIDING|SLIDE|AUTO)\s*\)?\s*$", re.I)


def enabled(R):
    """R = rules['자료추정']. 강화도어 줄이 켜져 있고 '유리에서_제외' 가 true 일 때만."""
    if not isinstance(R, dict) or not R.get("사용"):
        return False
    r = R.get("강화도어")
    return isinstance(r, dict) and r.get("사용", True) and bool(r.get("유리에서_제외", False))


def door_enabled(R):
    """v50: R = rules['자료추정']. '유리문'.'유리에서_제외' 가 true 일 때만(없으면 꺼짐 = v49 와 같음)."""
    if not isinstance(R, dict) or not R.get("사용"):
        return False
    r = R.get("유리문")
    return isinstance(r, dict) and r.get("사용", True) and bool(r.get("유리에서_제외", False))


def is_door(it):
    """v50 대상: 종류에 D 가 든 부호 또는 문 번호 목록 양식의 문."""
    return bool(DOOR_TYPE_RE.search(getattr(it, "type", "") or "")) or getattr(it, "layout", "") == "doorlist"


def _column_text(it):
    """일람표 그림 칸과 같은 세로 칸(그림 폭 안)의 글 — 그림 아래 사양 줄(R현장'THK12 투명강화유리' 처럼 칸 글로만 적힌 유리)."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg:
        return ""
    l, t, r, b = rg
    h = b - t
    return " ".join(x.text for x in getattr(sh, "texts", ()) if l <= x.cx <= r and t <= x.cy <= b + 0.6 * h)


def _ivs_fit(ivs, lo, hi, P, tol):
    """sashes.fit 과 같은 조건으로 [lo, hi] 를 품는 구간을 모두."""
    L = hi - lo
    return [iv for iv in ivs if iv[0] - tol * 3 <= lo and hi <= iv[1] + tol * 3
            and (iv[1] - iv[0]) - L <= max(P["치수_여유_mm"], P["치수_여유_비"] * (iv[1] - iv[0]))]


def _in_chain(ivs, iv, span, gap=20):
    """iv 가 0 에서 span 까지 빈틈 없이(gap 안) 이어지는 치수 구간들의 줄에 드는가."""
    def reach(x, goal):
        pts, todo = [x], [x]
        while todo:
            p = todo.pop()
            if abs(p - goal) <= gap:
                return True
            for a, b, *_ in ivs:
                if abs(a - p) <= gap and b > p + gap and b <= goal + gap and not any(abs(b - q) <= 1 for q in pts):
                    pts.append(b)
                    todo.append(b)
        return False
    return reach(0.0, iv[0]) and reach(iv[1], span)


def _slide_dim(ivs, r, axis, P, tol, rects, me, span):
    """미닫이·자동문의 움직이는 짝(유리 칸 r)의 치수. 짝틀이 두 겹이라 sashes.boundary_check 의 '구간 안 나눔선' 검사가 짝틀에 걸리므로,
    대신 치수 구간(과 다른 축의 칸 범위)이 다른 유리 칸을 10% 넘게 덮지 않는 값만 쓴다. 그런 값이 둘 이상이면 외곽 치수 줄에 든 값 하나일 때만."""
    lo, hi = (r[0], r[2]) if axis == "w" else (r[1], r[3])
    nm = "폭" if axis == "w" else "높이"
    cs = _ivs_fit(ivs, lo, hi, P, tol)
    if not cs:
        return None, f"짝 {nm} 치수 글 없음"
    ok = {}
    for iv in sorted(cs, key=lambda iv: iv[1] - iv[0]):
        bx = (iv[0], r[1], iv[1], r[3]) if axis == "w" else (r[0], iv[0], r[2], iv[1])
        if any(_ov_area(q, bx) > 0.1 * max((q[2] - q[0]) * (q[3] - q[1]), 1.0) for k, q in enumerate(rects) if k != me):
            continue
        ok.setdefault(iv[2], iv)
    if len(ok) > 1:
        ok = {v: iv for v, iv in ok.items() if _in_chain(ivs, iv, span)} or ok
    if len(ok) == 1:
        return next(iter(ok.values())), ""
    if not ok:
        return None, f"짝 {nm} 치수가 옆 유리 칸까지 함께 잼"
    return None, f"짝 {nm}에 맞는 치수가 둘 이상(" + "/".join(f"{v:g}" for v in sorted(ok)) + ")"


def _frame_strip(iv, box, axis, rects, tol, min_w):
    """v51: 치수 구간 끝과 짝 상자 사이의 띠(틀)가 유리를 품을 수 없는가. 띠 폭이 최소유리폭(min_w, 유리주위코킹 규칙의 값) 이하이고
    짝 자신의 유리 칸이 아닌 유리 칸이 그 띠에 걸치지 않으면, 그 띠는 창틀·문틀(그림에 그려진 틀 두께)로 본다.
    반환: 띠 폭 중 큰 값(mm) 또는 None(띠에 유리가 있을 수 있음). O현장 SSD-2: 치수 1,900 은 문틀 바깥까지, 짝 상자는 틀 안쪽 80."""
    if axis == "w":
        a, b, b0, b1, o0, o1 = iv[0], iv[1], box[0], box[2], box[1], box[3]
    else:
        a, b, b0, b1, o0, o1 = iv[0], iv[1], box[1], box[3], box[0], box[2]
    strips = [(a, b0), (b1, b)]
    wid = max(0.0, b0 - a, b - b1)
    if wid > min_w:
        return None
    for r in rects:
        ra = max((r[2] - r[0]) * (r[3] - r[1]), 1.0)
        if _ov_area(r, box) >= 0.5 * ra:
            continue                                            # 짝 자신의 유리 칸
        p0, p1, q0, q1 = (r[0], r[2], r[1], r[3]) if axis == "w" else (r[1], r[3], r[0], r[2])
        if min(q1, o1) - max(q0, o0) <= tol:
            continue                                            # 짝과 나란하지 않은 칸(위·아래)
        for s0, s1 in strips:
            if s1 - s0 > 0 and min(p1, s1) - max(p0, s0) > tol:
                return None
    return wid


def _leaf_dim(ix, ivs, box, axis, P, tol, rects=(), span=None, note=None, min_w=150):
    """짝 상자 box 의 폭(axis 'w')·높이('h') 치수 구간. 품는 치수 값이 둘 이상이면 경계선 검사(sashes.boundary_check)를
    통과하고, 구간 안에 짝과 다른 유리 칸(짝 그림 중심을 품지 않고 짝과 나란한 칸 — 상부창·옆창)을 통째로 품지 않는 값이
    하나일 때만 그 값. 반환 (구간 (a, b, 값, 글) 또는 None, 못 정한 까닭).
    v51: 경계선 검사가 '치수 끝에 짝 경계선 없음'으로 떨어지면, 치수 끝과 짝 상자 사이 띠가 틀(_frame_strip)일 때만 끝 허용을
    그 띠 폭만큼 넓혀 한 번 더 본다(상수 여유를 늘리지 않음). note(목록)에 그 띠 폭을 남긴다."""
    from .sashes import boundary_check
    lo, hi = (box[0], box[2]) if axis == "w" else (box[1], box[3])
    nm = "폭" if axis == "w" else "높이"
    cs = _ivs_fit(ivs, lo, hi, P, tol)
    if not cs:
        return None, f"짝 {nm} 치수 글 없음"
    ok, whys, end_fail = {}, [], {}
    for iv in sorted(cs, key=lambda iv: iv[1] - iv[0]):
        good, why = boundary_check(ix, iv, box, axis, P, tol)
        if good:
            ok.setdefault(iv[2], iv)
        else:
            whys.append(why)
            end_fail[id(iv)] = "끝(" in why and "짝 경계선" in why       # 끝점 검사에서 떨어짐(나눔선 거절이 아님)
    if not ok and rects:
        # 어느 치수도 경계선 검사를 통과하지 못했을 때만: 끝 쪽 띠가 틀이면 그 띠 폭만큼 '끝점 허용만' 넓혀 다시(나눔선 거절은 원래 허용 그대로).
        # 짝을 품는 가장 짧은 구간이 하나로 정해질 때 그 구간만(sashes.fit 과 같은 원칙: O현장 SSD-2 는 문틀 1,900 과 기준선까지 잰 1,920 중 1,900).
        # 그 구간이 안 되면 더 긴 구간으로 넘어가지 않는다(검토자 검토 2026-12-12).
        srt = sorted(cs, key=lambda iv: iv[1] - iv[0])
        iv = srt[0]
        uniq = len(srt) == 1 or (srt[1][1] - srt[1][0]) - (iv[1] - iv[0]) > tol
        wid = _frame_strip(iv, box, axis, rects, tol, min_w) if uniq and end_fail.get(id(iv)) else None
        if wid is not None and wid + tol > P["치수_끝_허용_mm"]:
            good2, _ = boundary_check(ix, iv, box, axis, P, tol, end_e=wid + tol)
            if good2:
                if note is not None:
                    note.append(f"{nm} 치수 {iv[2]:g} 의 끝과 짝 사이 띠 {wid:.0f}mm 는 유리 칸이 없는 틀로 봄")
                return iv, ""
    if len(ok) > 1 and rects:
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        o0, o1 = (box[1], box[3]) if axis == "w" else (box[0], box[2])     # 다른 축의 짝 범위

        def _swallow(iv):
            for r in rects:
                if r[0] - TOL <= cx <= r[2] + TOL and r[1] - TOL <= cy <= r[3] + TOL:
                    continue                                   # 짝 자신의 유리 칸
                a_, b_ = (r[0], r[2]) if axis == "w" else (r[1], r[3])
                p_, q_ = (r[1], r[3]) if axis == "w" else (r[0], r[2])
                if iv[0] - 60 <= a_ and b_ <= iv[1] + 60 and (min(q_, o1) - max(p_, o0)) >= 0.5 * (q_ - p_):
                    return True
            return False
        ok2 = {v: iv for v, iv in ok.items() if not _swallow(iv)}
        if len(ok2) == 1:
            return next(iter(ok2.values())), ""
        if len(ok2) > 1 and span:
            # 그래도 둘 이상이면(양개문의 '1,050 / 1,000': 틀 중심까지 잰 치수와 문짝 안쪽 치수) 외곽 0~W(H)를 이어 채우는
            # 치수 줄에 든 값 — 부호 W×H 와 같은 기준(외곽·나눔선 중심)으로 잰 값 — 이 하나일 때만 그 값
            ok3 = {v: iv for v, iv in ok2.items() if _in_chain(ivs, iv, span)}
            if len(ok3) == 1:
                return next(iter(ok3.values())), ""
    if len(ok) == 1:
        return next(iter(ok.values())), ""
    if not ok:
        return None, "; ".join(dict.fromkeys(whys))
    return None, f"짝 {nm}에 맞는 치수가 둘 이상(" + "/".join(f"{v:g}" for v in sorted(ok)) + ")"


def _inside(r, b, m=60):
    return b[0] - m <= r[0] and r[2] <= b[2] + m and b[1] - m <= r[1] and r[3] <= b[3] + m


def _ov_area(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def _per(r):
    return 2 * ((r[2] - r[0]) + (r[3] - r[1])) / 1000


JOINED_TXT = "이어 외곽을 찾음"


def _jmark(how, c_rm):
    """v51: 끊긴 외곽선을 이어 가른 부호는 원래 형판을 못 찾아 유리주위코킹이 계산되지 않았다 → 코킹은 빼지 않음을 근거 글에 밝힌다."""
    if JOINED_TXT in (how or "") and not c_rm:
        return how + "; 기존 코킹 미산출(코킹은 빼지 않음)"
    return how


def joined_template(item, tol=TOL):
    """v51: elevmatch.make_template 이 외곽을 못 찾을 때(외곽 가로선이 나눔선마다 끊겨 W 길이 선 하나가 없음: N현장 AD-1,
    R현장AW-12, Q현장 SSD-9·SSD-15, L현장 SSD-7 등) 같은 높이의 가로선 조각을 이어(틈 2×tol 안) 길이가 W 인 선을 찾고,
    그 양 끝 세로선이 높이 H 의 70% 이상 그려져 있으면 외곽으로 본다. 찾는 범위·형판 만드는 법은 make_template 과 같다.
    외곽 자리가 둘 이상(서로 다른 곳)이면 못 정한 것으로 None. 반환 (형판 (W, H, parts), [x0, y0]) 또는 None.
    유리문 문짝 가르기(이 파일)에서만 쓴다(입면도 검산·방충망·유리주위코킹 계산은 바꾸지 않는다)."""
    import math
    from .elevmatch import SegIndex, _merge
    sh = getattr(item, "region_sheet", None)
    reg = getattr(item, "region", None)
    W, H = item.width, item.height
    if sh is None or reg is None or not W or not H:
        return None
    l, t, r, b = reg
    m = max(tol * 10, (b - t) * 0.04)
    l, t, r, b = l - m, t - m, r + m, b + m
    segs = [s for s in sh.segments if l <= min(s[0], s[2]) and max(s[0], s[2]) <= r and
            t <= min(s[1], s[3]) and max(s[1], s[3]) <= b]
    if not segs:
        return None
    ix = SegIndex(segs, tol)
    tw = W * 0.012                                     # 이은 길이 허용: W 의 1.2% 이내(작은 폭에서 더 느슨해지지 않게 하한 없음)
    rows = defaultdict(list)
    for a, b_, y in ix.hlist:
        rows[round(y / tol)].append((a, b_, y))
    cands = []
    for lst in rows.values():
        y = sum(p[2] for p in lst) / len(lst)
        for xa, xb in _merge([(p[0], p[1]) for p in lst], tol * 2):
            if abs((xb - xa) - W) > tw:
                continue
            for y0 in (y, y - H):
                c0_, c1_ = ix.v_cover(xa, y0, y0 + H) / H, ix.v_cover(xa + W, y0, y0 + H) / H
                if c0_ > 0.7 and c1_ > 0.7:                 # 양 끝 세로선 각각 H 의 70% 넘게(평균이 아님, 검토자 검토 2026-12-12)
                    cands.append(((c0_ + c1_) / 2, xa, y0))
    if not cands:
        return None
    best = max(cands)
    if any(abs(c[1] - best[1]) > tol * 2 or abs(c[2] - best[2]) > tol * 2 for c in cands):
        return None
    _, x0, y0 = best
    parts = []
    for sx0, sy0, sx1, sy1 in segs:
        if not (x0 - tol <= min(sx0, sx1) and max(sx0, sx1) <= x0 + W + tol and
                y0 - tol <= min(sy0, sy1) and max(sy0, sy1) <= y0 + H + tol):
            continue
        if math.hypot(sx1 - sx0, sy1 - sy0) < min(W, H) * 0.04:
            continue
        if abs(sy0 - sy1) <= tol * 0.5:
            parts.append(("h", (sy0 + sy1) / 2 - y0, min(sx0, sx1) - x0, max(sx0, sx1) - x0))
        elif abs(sx0 - sx1) <= tol * 0.5:
            parts.append(("v", (sx0 + sx1) / 2 - x0, min(sy0, sy1) - y0, max(sy0, sy1) - y0))
        else:
            parts.append(("d", sx0 - x0, sy0 - y0, sx1 - x0, sy1 - y0))
    uniq = {}
    for p in parts:
        uniq[tuple(round(v / tol) if isinstance(v, float) else v for v in p)] = p
    return (W, H, list(uniq.values())), [x0, y0]


def _figure(it, tol=TOL):
    """문짝 가르기에 쓸 일람표 그림: (sashes.analyze 결과, 형판, [x0, y0], 외곽을 이어 찾았는가). make_template 이 외곽을 찾으면 그대로,
    못 찾으면 joined_template. 둘 다 못 찾으면 (analyze 결과, None, None, False)."""
    from .elevmatch import make_template
    from .sashes import MODE_TPL, analyze
    a = analyze(it)
    if a.get("ok") and a.get("mode") == MODE_TPL:
        org = []
        return a, make_template(it, tol, org), org, False
    jt = joined_template(it, tol)
    if not jt:
        return a, None, None, False
    a2 = analyze(it, given=jt)
    if not a2.get("ok"):
        return a, None, None, False
    a2["mode"] = MODE_TPL
    return a2, jt[0], jt[1], True


def leaf_cells(it, origin, min_w, tol):
    """문짝 유리 칸을 코킹 형판 좌표로 옮긴다."""
    if not origin or getattr(it, "halves", None):
        return []
    sp = split_glass_door(it, min_w=min_w, tol=tol)
    fig = sp.get("_fig") or {}
    if not fig.get("org"):
        return []
    dx, dy = fig["org"][0] - origin[0], fig["org"][1] - origin[1]
    return [(l+dx, t+dy, r+dx, b+dy) for l, t, r, b in fig["leaf_panes"]]


def split_glass_door(it, key=None, layers=1, min_w=150, expect=None, tol=TOL):
    """v50: 유리문 부호 하나(1개당)의 문짝 유리. 반환 dict:
    ok=True  → mode('전체'|'일부'), area(mm², 1개당), pp(m, 1개당 문짝 유리 칸 둘레), leaves(문짝 수/개), how(글)
    ok=False → why(못 가른 까닭). expect: 문짝 수가 따로 정해져 있으면(v47 플로어힌지) 그 수와 같아야 함."""
    if getattr(it, "halves", None):       # v70: MATCH LINE 으로 두 그림에 나눠 그린 창은 그림마다 읽어 더한다
        from .halves70 import split
        return split(split_glass_door, it, key, layers, min_w, expect, tol)
    from .elevmatch import make_template
    from .metal.jaryo3 import SLIDE_RE, _txt
    from .sashes import DEFAULTS, MODE_TPL, analyze, dim_texts, find_vs
    ev = getattr(it, "glass_review", None)
    if ev and ev.fixed:
        return {"ok": False, "why": "고정창 전용 그림과 문 철물 근거가 충돌함"}
    if ev and (ev.extent or {}).get("door_hold"):
        return {"ok": False, "why": ev.extent["door_hold"]}      # v61: 치수 경계에 세로틀이 없어 문짝과 옆 칸의 경계를 모름
    if ev and ev.split and layers == 1:
        if expect is not None and ev.split["leaves"] != expect:
            return {"ok": False, "why": "공통 그림과 플로어힌지의 문짝 수 불일치"}
        return ev.split
    if ev and getattr(ev, "big", None) and layers == 1:
        if expect is not None and ev.big["leaves"] != expect:
            return {"ok": False, "why": f"큰 틀 그림의 문짝 {ev.big['leaves']}짝 ≠ 플로어힌지 문짝 {expect:g}개"}
        return ev.big
    if ev and ev.reason and ev.reason != "기존 판독":
        return {"ok": False, "why": ev.reason + (f" / 큰 틀 문짝 판독 보류: {ev.big_why}" if getattr(ev, "big_why", "") else "")}
    if getattr(it, "layout", "") == "doorlist":
        return {"ok": False, "why": "문 번호 목록 줄 — 참조 부호·상세(문짝 그림)를 잇지 못함"}
    if layers > 1:
        return {"ok": False, "why": "이중 유리 부호(문짝도 두 겹인지 모름)"}
    W, H = it.width, it.height
    if not W or not H:
        return {"ok": False, "why": "폭·높이 없음"}
    try:
        a, tpl, org, joined = _figure(it, tol)
    except Exception as ex:
        return {"ok": False, "why": f"일람표 그림을 읽지 못함({type(ex).__name__})"}
    if not a.get("ok"):
        return {"ok": False, "why": a.get("why") or "일람표 그림을 읽지 못함"}
    if a.get("mode") != MODE_TPL or not tpl:
        return {"ok": False, "why": "일람표 그림의 W×H 외곽(형판)을 못 찾아 문짝 칸을 가를 수 없음"}
    P = DEFAULTS
    hs, vv = dim_texts(it, org, W, H)
    _, ix = find_vs(tpl, tol, P)
    rects = []
    D.pane_perimeter(it, min_w=min_w, rects=rects, tpl=tpl if joined else None)
    if not rects:
        return {"ok": False, "why": "그림에서 유리 칸을 못 찾음"}
    notes = ["W×H 외곽 가로선이 끊겨 있어 같은 높이 선 조각을 이어 외곽을 찾음"] if joined else []
    txt = _txt(it)
    sm = SLIDE_RE.search(txt)
    if not sm:
        # 일람표 그림 안에 적힌 'AUTO DOOR'·'자동문' 같은 글(B현장 AD-1)도 본다
        x0_, y0_ = org
        for t in it.region_sheet.texts:
            if -tol <= t.cx - x0_ <= W + tol and -tol <= t.cy - y0_ <= H + tol:
                sm = SLIDE_RE.search(t.text or "")
                if sm:
                    break
    leaves = []                  # [(치수 상자, w, h, 그림 짝 상자)]
    if sm:
        # 미닫이·자동문: 그림 안 글로 움직이는 짝을 특정
        x0, y0 = org
        lab = {}
        for t in it.region_sheet.texts:
            cx, cy = t.cx - x0, t.cy - y0
            kind = "fix" if LBL_FIX_RE.match(t.text or "") else ("move" if LBL_MOVE_RE.match(t.text or "") else None)
            if not kind:
                continue
            hit = [i for i, r in enumerate(rects) if r[0] <= cx <= r[2] and r[1] <= cy <= r[3]]
            if len(hit) == 1:
                lab.setdefault(hit[0], set()).add(kind)
        if any(len(v) > 1 for v in lab.values()):
            return {"ok": False, "why": f"자동문·미닫이('{sm.group(0)}'): 한 유리 칸에 FIX·OPEN 글이 함께 있음"}
        mv = [i for i, v in lab.items() if "move" in v]
        fx = [i for i, v in lab.items() if "fix" in v]
        if not mv and fx:
            mv = [i for i in range(len(rects)) if i not in fx and rects[i][3] >= H - max(150, 0.05 * H)]
            if len(fx) + len(mv) != len(rects):
                mv = []
        if not mv:
            return {"ok": False, "why": f"자동문·미닫이('{sm.group(0)}'): 어느 짝이 움직이는지 그림 안 글(OPEN·가동·FIX)로 특정 못 함"
                                        "(이동 화살표·평면 상세는 읽지 않음)"}
        for i in mv:
            r = rects[i]
            fw, ww = _slide_dim(hs, r, "w", P, tol, rects, i, W)
            fh, wh = _slide_dim(vv, r, "h", P, tol, rects, i, H)
            if not (fw and fh):
                return {"ok": False, "why": f"자동문·미닫이 움직이는 짝 치수를 다 읽지 못함({'; '.join(x for x in (ww, wh) if x)})"}
            leaves.append(((fw[0], fh[0], fw[1], fh[1]), fw[2], fh[2], [r]))
        kind_txt = f"자동문·미닫이('{sm.group(0)}'), 그림 안 글로 움직이는 짝 {len(mv)}개"
    else:
        fl = [s for s in a["sashes"] if s.get("floor")]
        if not fl:
            return {"ok": False, "why": NO_LEAF}
        if any(s.get("diamond") for s in fl):
            return {"ok": False, "why": "양개 문 마름모를 가르지 못함"}
        from .doorleaf import figure_leaves, figure_two_leaves
        n1, _ = figure_leaves(it)
        n2, _ = figure_two_leaves(it)
        for n in (n1, n2):
            if n is not None and n != len(fl):
                return {"ok": False, "why": f"바닥까지 닿는 열림 짝 {len(fl)}개 ≠ 일람표 그림 문짝 판정 {n}짝"}
        if expect is not None and len(fl) != expect:
            return {"ok": False, "why": f"그림에서 바닥까지 닿는 열림 짝 {len(fl)}개 ≠ 플로어힌지 문짝 {expect:g}개"}
        got = []
        for s in fl:
            b = s["box"]
            got.append((b,) + _leaf_dim(ix, hs, b, "w", P, tol, rects, W, notes, min_w) + _leaf_dim(ix, vv, b, "h", P, tol, rects, H, notes, min_w))
        pair = ""

        def _adj(b0, b1):
            # 맞붙은 두 짝: 사이 틈 120 이하, 크게 겹치지 않음(겹침 60 이하, 검토자 검토 2026-12-12), 위·아래 끝이 같음
            return -60 <= b1[0] - b0[2] <= 120 and abs(b0[1] - b1[1]) <= 60 and abs(b0[3] - b1[3]) <= 60
        NOW = "짝 폭 치수 글 없음"                      # 폭 치수가 '없어서' 못 정한 짝만 묶는다(여러 값 충돌·경계 불통과는 묶지 않음)
        if len(fl) == 2 and any(not g[1] for g in got) and all(g[3] for g in got) and got[0][3][2] == got[1][3][2]:
            # 양개문의 짝마다 폭 치수가 없고 두 짝을 한 치수로 잰 경우(L현장중앙 SSD-30 '1,840'): 나란히 붙은 두 짝을 한 상자로 보고
            # 그 상자를 품는 폭 치수 하나로 두 짝 면적을 한꺼번에 낸다(짝별로 나누지 않음)
            b0, b1 = sorted((got[0][0], got[1][0]), key=lambda b: b[0])
            if _adj(b0, b1):
                ub = (b0[0], min(b0[1], b1[1]), b1[2], max(b0[3], b1[3]))
                fw, ww = _leaf_dim(ix, hs, ub, "w", P, tol, rects, W, notes, min_w)
                if fw:
                    fh = got[0][3]
                    leaves.append(((fw[0], fh[0], fw[1], fh[1]), fw[2], fh[2], [got[0][0], got[1][0]]))
                    pair = f", 두 짝을 한 폭 치수 {fw[2]:g} 로 잼"
        elif len(fl) > 2 and any(not g[1] for g in got) and all(g[3] for g in got):
            # v51: 양개문이 한 틀에 여럿(R현장SSW-8 '800 / 1,800 / 1,400 / 1,800 / 800'): 왼쪽부터 보며 폭 치수가 있는 짝은 그대로,
            # 폭 치수가 없는 짝은 바로 오른쪽에 붙은 짝(그 짝도 폭 치수 없음, 높이 치수 같음)과 둘을 한 상자로 보고 그 상자를 품는 폭 치수 하나로 잰다.
            # 한 짝이라도 이렇게 못 잇으면 이 방법은 쓰지 않는다(아래에서 '치수를 다 읽지 못함').
            order = sorted(got, key=lambda g: g[0][0])
            tmp, vals, i = [], [], 0
            while i < len(order):
                b, fw, ww0, fh, _ = order[i]
                if fw:
                    tmp.append(((fw[0], fh[0], fw[1], fh[1]), fw[2], fh[2], [b]))
                    i += 1
                    continue
                if i + 1 >= len(order) or ww0 != NOW:
                    tmp = None
                    break
                b2, fw2, ww2, fh2, _ = order[i + 1]
                if fw2 or ww2 != NOW or fh2[2] != fh[2] or not _adj(b, b2):
                    tmp = None
                    break
                ub = (b[0], min(b[1], b2[1]), b2[2], max(b[3], b2[3]))
                fwu, _ = _leaf_dim(ix, hs, ub, "w", P, tol, rects, W, notes, min_w)
                if not fwu:
                    tmp = None
                    break
                tmp.append(((fwu[0], fh[0], fwu[1], fh[1]), fwu[2], fh[2], [b, b2]))
                vals.append(fwu[2])
                i += 2
            if tmp:
                leaves.extend(tmp)
                pair = f", 폭 치수가 없는 짝은 이웃 짝과 둘씩 한 폭 치수({'/'.join(f'{v:g}' for v in vals)})로 잼"
        if not leaves:
            for b, fw, ww, fh, wh in got:
                if not (fw and fh):
                    return {"ok": False, "why": f"문짝 폭·높이 치수를 다 읽지 못함({'; '.join(x for x in (ww, wh) if x)})"}
                leaves.append(((fw[0], fh[0], fw[1], fh[1]), fw[2], fh[2], [b]))
        kind_txt = f"여닫이 문짝 {len(fl)}짝(바닥까지 닿는 열림 표시{pair})"
    n_leaf = sum(len(lf[3]) for lf in leaves)
    if expect is not None and n_leaf != expect:
        return {"ok": False, "why": f"움직이는 짝 {n_leaf}개 ≠ 플로어힌지 문짝 {expect:g}개"}
    for box, w, h, _ in leaves:
        if h < DOOR_MIN_H:
            return {"ok": False, "why": f"바닥까지 닿는 짝 높이 {h:g} < {DOOR_MIN_H} — 문짝인지 창인지 못 정함"}
    for i in range(len(leaves)):
        for j in range(i + 1, len(leaves)):
            if _ov_area(leaves[i][0], leaves[j][0]) > 0.05 * min((leaves[i][1] * leaves[i][2]), (leaves[j][1] * leaves[j][2])):
                return {"ok": False, "why": "문짝 치수 상자 둘이 겹침"}
    own = defaultdict(list)
    fixed = []
    for k, r in enumerate(rects):
        ins = [i for i, lf in enumerate(leaves) if _inside(r, lf[0])]
        if len(ins) == 1:
            own[ins[0]].append(k)
            continue
        ra = max((r[2] - r[0]) * (r[3] - r[1]), 1.0)
        if any(_ov_area(r, lf[0]) > 0.1 * ra for lf in leaves):
            return {"ok": False, "why": "유리 칸이 문짝 치수 상자에 걸쳐 있음(문짝과 고정창 경계가 그림과 맞지 않음)"}
        fixed.append(k)
    for i, lf in enumerate(leaves):
        if not own.get(i):
            return {"ok": False, "why": f"문짝 {lf[1]:g}×{lf[2]:g} 치수 상자 안에 유리 칸이 없음"}
        for g in lf[3]:
            cx, cy = (g[0] + g[2]) / 2, (g[1] + g[3]) / 2
            if not any(rects[k][0] - TOL <= cx <= rects[k][2] + TOL and rects[k][1] - TOL <= cy <= rects[k][3] + TOL for k in own[i]):
                return {"ok": False, "why": "열림 짝 그림이 문짝 치수 상자 안 유리 칸과 맞지 않음"}
    area = sum(w * h for _, w, h, _ in leaves)
    if area > W * H * 1.02:
        return {"ok": False, "why": f"문짝 치수 합 {area / 1e6:.2f}㎡ 가 부호 전체 W×H {W * H / 1e6:.2f}㎡ 보다 큼"}
    dims = " + ".join(f"{w:g}×{h:g}" for _, w, h, _ in leaves)
    fig = {"org": org, "leaf_boxes": [lf[0] for lf in leaves], "leaf_panes": [rects[k] for v in own.values() for k in v],
           "fixed_panes": [rects[k] for k in fixed]}       # 눈 확인 그림용(형판 좌표)
    n_leaf_panes = sum(len(v) for v in own.values())
    if not fixed and area >= W * H * 0.98:
        said = FIX_TXT_RE.search(txt)
        # 전체 치수에 딸려 들어온 별도 칸은 문짝으로 단정하지 않는다.
        moving = [g for lf in leaves for g in lf[3]]
        if any(not any(_ov_area((l+min(tol, (r-l)/4), t+min(tol, (b-t)/4), r-min(tol, (r-l)/4), b-min(tol, (b-t)/4)), g) for g in moving) for l, t, r, b in rects):
            return {"ok": False, "why": "열림 표시가 닿지 않는 별도 유리 칸이 있음 — 전체 차감 보류"}
        for u in it.region_sheet.texts:
            x, y = u.cx-org[0], u.cy-org[1]
            if not (0 < x < W and 0 < y < H and FIX_SAY.search(re.sub(r"\s", "", u.text or ""))):
                continue
            # 최소 유리 폭보다 낮은 위 칸도 고정 글과 가로틀이 함께 있으면 보류
            if len(rects) > 1 or any(p[0] == "h" and p[2] < x < p[3] and y < p[1] <= min(g[1] for g in moving)+tol
                                     for p in tpl[2]):
                return {"ok": False, "why": "나뉜 유리 칸에 고정창 표시가 있음 — 전체 차감 보류"}
        # 창틀 네 모서리로도 확인한 W×H 이고, 그려진 열림 짝이 창틀을 거의 다 채우며 F(고정) 글이 든 칸이 없을 때만 '전부 문짝'으로 확인된 것
        sure = getattr(it, "frame_check", None) in ("같음", "바꿈", "채움") \
            and sum((g[2] - g[0]) * (g[3] - g[1]) for lf in leaves for g in lf[3]) >= W * H * 0.85 \
            and not any(LBL_FIX_RE.match(u.text or "") and any(r[0] <= u.cx - org[0] <= r[2] and r[1] <= u.cy - org[1] <= r[3] for r in rects)
                        for u in it.region_sheet.texts)
        clash = ""                                   # v70: 고정창 칸이 하나도 없으면 글에 창 유리가 있어도 뺀다
        half = getattr(it, "_half", False)           # v70: 나눠 그린 창의 한쪽: 글 때문의 보류·어긋남은 두 쪽을 합쳐 본 뒤(halves70.split)
        if sure and not half and (said or key and "두께혼합" in key):
            clash = (f"확인: 일람표 글에는 {'고정창·창 유리' if said else '창 유리 두께'}가 적혀 있으나 그림의 창틀 안은 전부 문짝"
                     "(고정창 칸 없음) — 글과 그림이 어긋남, 문짝 유리로 보고 뺌")
            notes.append(clash)
        hold = ""
        if not clash and key and "두께혼합" in key:
            hold = "그림은 전부 문짝으로 보이나 유리 표기가 문·창 두께 혼합 — 창 유리가 섞였을 수 있음(전체 차감 보류)"
        elif not clash and said:
            hold = f"글에 고정창 표기('{said.group(0)}')가 있는데 그림은 전부 문짝 — 전체 차감 보류"
        if hold and not half:
            return {"ok": False, "why": hold}
        pp = sum(_per(r) for r in rects)
        return {"ok": True, "hold": hold, "mode": "전체", "area": W * H, "pp": pp, "leaves": n_leaf, "_fig": fig, "v51": list(dict.fromkeys(notes)),
                "how": f"{kind_txt}, 문짝 치수 {dims} = 외곽 {W:g}×{H:g}, 유리 칸 {len(rects)}개 모두 문짝 안 → 부호 전체"
                       + "".join(f"; {n}" for n in dict.fromkeys(notes))}
    pp = sum(_per(rects[k]) for v in own.values() for k in v)
    rest = W * H - area
    return {"ok": True, "mode": "일부", "area": area, "pp": pp, "leaves": n_leaf, "_fig": fig, "v51": list(dict.fromkeys(notes)),
            "how": f"{kind_txt}, 문짝 치수 {dims}(문짝 안 유리 칸 {n_leaf_panes}개), 같은 틀 고정창 유리 칸 {len(fixed)}개"
                   + (f"·나머지 {rest / 1e6:.2f}㎡ 는 남김" if rest > 0 else "") + "".join(f"; {n}" for n in dict.fromkeys(notes))}


FIX_SAY = re.compile(r"^\(?F\)?$|FIX(?:ED)?(?![A-Z])|FIX(?:ED)?(?:GLASS|GLAZ|WINDOW)|F\.I\.X|고정(?:창|유리)|픽스|^\(?고정(?:\)|:|$)", re.I)      # v62: 고정창을 뜻하는 글('상부 고정창', 'FIX:강화유리' 도, 빈칸은 빼고 봄).
# '고정식 손잡이'·'고정형 방충망'·'하부고정/구동부' 처럼 다른 것을 고정한다는 글은 고정창이 아니다


def _own_dims(it, org):
    """v62: 그 부호 그림 자신의 치수·숫자 글만 담은 장(sashes.dim_texts 는 그림 둘레 3,000 안의 옆 부호 치수까지 모은다).
    부호 칸(it.region) 안이면 자신의 것이다. 칸이 그림에 바짝 붙게 잡히는 양식에서는 자기 치수가 칸 밖에 있기도 하므로, 칸 밖의 것은
    그림에서 그쪽으로 처음 만나는 세로선이 칸 경계이고 그 선보다 그림에 뚜렷이 가까울 때(그쪽에 세로선이 없을 때도)만 자신의 것으로 본다.
    옆 그림과의 사이에 있는 치수는 어느 쪽 것인지, 같이 쓰는 것인지 모르므로 쓰지 않는다(자기 치수를 놓치는 것은 문 위 근거가 없는 것일 뿐이다)."""
    from types import SimpleNamespace
    from .glass_review import _inside as in_box, vruns
    from .sashes import DIM_REACH
    sh, W, H, y0 = it.region_sheet, it.width, it.height, org[1]
    vl = [(x - org[0], lo < y0 - 500 and hi > y0 + H + 500) for x, lo, hi in vruns(sh, org[0] - 2 * DIM_REACH, org[0] + W + 2 * DIM_REACH)
          if min(hi, y0 + H) - max(lo, y0) > 200]                      # (자리, 그림 위아래로 길게 지나가는 칸 경계인가). 옆의 낮은 창도 옆 그림이다
    left, right = min(((-x, b) for x, b in vl if x < -TOL), default=None), min(((x - W, b) for x, b in vl if x > W + TOL), default=None)

    def mine(x, y):
        if in_box(x, y, it.region):
            return True
        x -= org[0]
        gap, first = (-x, left) if x < 0 else (x - W, right)
        return first is None or (first[1] and 2 * gap < first[0])
    return SimpleNamespace(region_sheet=SimpleNamespace(texts=[t for t in sh.texts if mine(t.cx, t.cy)], dims=[d for d in getattr(sh, "dims", None) or [] if mine(d["tx"], d["ty"])]))


def _over_door(it, org, fl, min_w, tol=TOL):
    """v62: 유리 칸이 모두 문짝으로 읽힌 그림에서 문 위에 문짝이 아닌 유리가 있다는 근거. (보류할 까닭, 덧붙일 글)
    문 위 가로틀이 그려지지 않으면 문 위 고정창까지 한 칸으로 읽히므로 문짝 높이 치수가 부호 높이와 유리 칸 하나(min_w) 넘게 다르거나(그보다 작은 차이는 문틀 두께), 문 위에 고정 표시 글이나 따로 적힌 높이 치수가 있으면 보류한다.
    문짝이 틀 위 끝까지로 읽힌 그림은 문짝 위 끝을 모르는 것이므로 고정 표시 글을 그림 안 어디서든 본다. 다만 홑글자 F 가 문짝 폭 안에서 바닥부터 문 최소 높이
    아래에 있으면 문짝 자신에 적힌 글이지 문 위 유리가 아니다(문짝 한가운데나 경첩 자리에 F 를 적은 일람표가 있음).
    높이 치수는 그 부호 자신의 것만 본다(_own_dims). 자기 높이 치수를 못 읽은 것은 문 위에 유리가 있다는 근거가 아니므로 글만 덧붙인다(두 문이 치수 하나를 같이 쓰는 그림이 있음).
    나뉜 자리 아래에 문 최소 높이가 남을 때만 문 위 치수다: 손잡이 높이로 나눈 치수(1,300/900)는 문 위에 아무것도 없는 그림에도 있다."""
    from .sashes import dim_texts, fit
    W, H = it.width, it.height
    vs = dim_texts(_own_dims(it, org), org, W, H)[1]
    hs = [(fit(vs, s["box"][1], s["box"][3])[0] or (0, 0, None))[2] for s in fl]
    if any(h and abs(h - H) > min_w for h in hs):
        return "문짝 높이 치수 " + "/".join(f"{h:g}" for h in sorted({h for h in hs if h})) + f" 가 부호 높이 {H:g} 와 다름", ""
    top = min(s["box"][1] for s in fl)
    where, low = ("문짝 위에", top) if top > min_w else ("그림 안에", H + tol)
    for t in it.region_sheet.texts:
        cx, cy = t.cx - org[0], t.cy - org[1]
        say = re.sub(r"\s", "", t.text or "")
        if -tol <= cx <= W + tol and -tol <= cy < low and FIX_SAY.search(say):
            if low > H and say.strip("()") in ("F", "f") and cy > H - DOOR_MIN_H and any(s["box"][0] <= cx <= s["box"][2] for s in fl):
                continue
            return f"{where} 고정 표시 '{t.text.strip()}' 가 있음", ""
    over = sorted({v[2] for v in vs if abs(v[0]) <= 60 and min_w < v[1] <= H - DOOR_MIN_H})
    if over:
        return f"문 위쪽 높이 치수 {'/'.join(f'{v:g}' for v in over)} 가 따로 적혀 있음", ""
    return "", "" if all(hs) else "; 문짝 높이 치수는 읽지 못함(문 위 고정창 표시도 없음)"


def split_door(it, leaves, min_w=150, layers=1, strict=False):
    """부호 하나(1개당)의 문짝 유리. 반환 dict:
    ok=True  → mode('전체'|'일부'), area(mm², 1개당 유리 면적에서 뺄 값), pp(m, 1개당 문짝 칸 둘레), how(글)
    ok=False → why(못 가른 까닭). strict(v62): 문 위에 문짝이 아닌 유리가 있다는 근거가 있으면 '전체' 로 빼지 않는다."""
    from .sashes import MODE_TPL, analyze
    ev = getattr(it, "glass_review", None)
    if ev and (ev.extent or {}).get("door_hold"):
        return {"ok": False, "why": ev.extent["door_hold"]}      # v61
    if layers > 1:
        return {"ok": False, "why": "이중 유리 부호(문짝도 두 겹인지 모름)"}
    try:
        a, tpl, _org, joined = _figure(it)              # v51: 외곽 가로선이 끊긴 그림은 선 조각을 이어 외곽을 찾음
    except Exception as ex:                          # 그림 읽기 실패는 '못 가름'으로(지어내지 않음)
        return {"ok": False, "why": f"일람표 그림을 읽지 못함({type(ex).__name__})"}
    if not a.get("ok"):
        return {"ok": False, "why": a.get("why") or "일람표 그림을 읽지 못함"}
    if a.get("mode") != MODE_TPL or not tpl:
        return {"ok": False, "why": "일람표 그림의 W×H 외곽(형판)을 못 찾아 문짝 칸을 가를 수 없음"}
    jn = "; W×H 외곽 가로선이 끊겨 있어 같은 높이 선 조각을 이어 외곽을 찾음" if joined else ""
    fl = [s for s in a["sashes"] if s.get("floor")]
    if len(fl) != leaves:
        return {"ok": False, "why": f"그림에서 바닥까지 닿는 열림 짝 {len(fl)}개 ≠ 플로어힌지 문짝 {leaves:g}개"}
    rects = []
    pp, n = D.pane_perimeter(it, min_w=min_w, rects=rects, tpl=tpl if joined else None)
    if not rects:
        return {"ok": False, "why": "그림에서 유리 칸을 못 찾음"}
    idx = []
    for s in fl:
        b = s["box"]
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        hit = [i for i, r in enumerate(rects) if r[0] - TOL <= cx <= r[2] + TOL and r[1] - TOL <= cy <= r[3] + TOL]
        if len(hit) != 1:
            return {"ok": False, "why": f"문짝 열림 표시가 든 유리 칸을 하나로 못 정함(맞는 칸 {len(hit)}개)"}
        idx.append(hit[0])
    if len(set(idx)) != len(idx):
        return {"ok": False, "why": "열림 짝 둘 이상이 한 유리 칸에 들어 있음"}
    dpp = sum(2 * ((rects[i][2] - rects[i][0]) + (rects[i][3] - rects[i][1])) / 1000 for i in idx)
    W, H = it.width, it.height
    if len(rects) == len(idx):
        over, more = _over_door(it, _org, fl, min_w) if strict else ("", "")
        if over:
            return {"ok": False, "over": True, "why": f"그림의 유리 칸은 모두 문짝으로 읽히나 {over} — 문 위나 옆에 고정창이 섞였을 수 있음(전체 차감 보류)"}
        return {"ok": True, "mode": "전체", "area": W * H, "pp": pp,
                "how": f"그림의 유리 칸 {len(rects)}개가 모두 문짝(열림 표시 {len(fl)}개, 바닥까지 닿음) → 부호 전체 W×H" + jn + more}
    bad = [s for s in fl if not (s.get("sure") and s.get("w") and s.get("h"))]
    if bad:
        why = "; ".join(dict.fromkeys(w for s in bad for w in (s.get("why") or ["치수 글 없음"])))
        return {"ok": False, "why": f"고정창 유리 칸 {len(rects) - len(idx)}개가 같은 틀에 있고 문짝 폭·높이 치수를 다 읽지 못함({why})"}
    area = sum(s["w"] * s["h"] for s in fl)
    if area >= W * H * 0.98:
        return {"ok": False, "why": f"문짝 치수 합 {area / 1e6:.2f}㎡ 가 부호 전체 W×H 와 거의 같거나 큼(고정창 칸과 맞지 않음)"}
    return {"ok": True, "mode": "일부", "area": area, "pp": dpp,
            "how": f"문짝 {len(fl)}짝 치수 글 " + " + ".join(f"{s['w']:g}×{s['h']:g}" for s in fl)
                   + f", 같은 틀 고정창 유리 칸 {len(rects) - len(idx)}개는 남김" + jn}


# v58 (계획 2번 D): 판정 낱말 — glass_review 의 ST_* 와 같은 글(서로 import 가 돌지 않게 여기 따로 둔다. test_v58 이 같은지 확인)
ST58_RANGE = "면적 빈칸(유리 범위 미확인)"
ST58_SIZE = "면적 빈칸(규격·수량)"
ST58_HOLD = "분리 보류(틀 전체 포함)"
ST58_PHOLD = "분리 보류(창호 조각 합에 문짝 포함)"
ST58_KIND = "종류 확인"
ST58_OUT = "문짝 제외"
ST58_FIXKIND = "문짝 제외(고정창 종류 확인)"


def _state58(ev, has_g):
    """문짝을 못 가른 부호의 판정 낱말(유리문_유리 시트 근거 맨 앞)."""
    if not has_g:
        return ST58_RANGE if not (ev.extent or {}).get("ok") else ST58_SIZE
    if (ev.glass_label or "").startswith("종류 확인"):
        return ST58_KIND
    return ST58_PHOLD if getattr(ev, "pieces_hold", False) else ST58_HOLD


def _door_panes_in_item(it, sp, tol=TOL):
    """v58: 문짝 판독(공통 그림·큰 틀)의 문짝 유리 칸이 그 부호 자신의 유리주위코킹 계산(derived.pane_perimeter, 부호 칸 형판)에 들어 있는가.
    모두 들어 있으면 그 계산의 칸 둘레 합(m, 1개당), 하나라도 없으면 None."""
    from .elevmatch import make_template
    fig = (sp or {}).get("_fig") or {}
    panes = fig.get("leaf_panes") or []
    if not panes or not fig.get("org"):
        return None
    try:
        org = []
        tp = make_template(it, tol, org)
    except Exception:
        return None
    own = getattr(it, "caulk_rects", None)       # v67(갈래 d): 조각마다 찾은 유리 칸(장 좌표, derived.piece_panes). 창 전체 형판을 못 찾는 조각 규격 창만
    if (not tp or not org) and not own:
        return None
    per = 0.0
    rects = []
    if tp and org and not own:      # own 은 창 전체 형판으로 유리 칸을 못 찾은 부호에만 붙으므로 있으면 그것을 쓴다
        D.pane_perimeter(it, rects=rects, tpl=tp)
        ix, iy = org[0], org[1]
    else:
        rects, ix, iy = list(own), 0, 0
    ox, oy = fig["org"]
    for x0, y0, x1, y1 in panes:
        sx = (x0 + ox, y0 + oy, x1 + ox, y1 + oy)
        hit = [r for r in rects if all(abs(a - b) <= 20 for a, b in zip(sx, (r[0] + ix, r[1] + iy, r[2] + ix, r[3] + iy)))]
        if not hit:
            return None
        per += _per(hit[0])
    return per


def apply(derived, items, info, rules):
    """_apply 를 사본에서 끝까지 계산하고, 성공했을 때만 합계·부호별 줄을 한꺼번에 바꾼다(부호별 판정·차감 기록은 실패하면 작업 전으로 되돌린다).
    v63 held_release 가 새로 채택한 부호(late_prev)의 문짝 유리를 못 뺐거나 계산 중 오류가 나면, 그 부호를 유리 빈칸으로 되돌리고 다시 계산한다.
    되돌린 부호는 late_prev 가 비므로 새 부호 수만큼만 되풀이한다. 새 부호가 남지 않았는데도 오류면 아무 문짝도 빼지 않은 상태로 두고 오류를 올린다."""
    if not derived:
        return _apply(derived, items, info, rules)
    from . import held_release as HR
    summ, detail = derived
    evs = [ev for ev in (getattr(it, "glass_review", None) for it in items) if ev is not None]
    while True:
        new = [it for it in items if getattr(getattr(it, "glass_review", None), "late_prev", None)]
        keep = [copy.deepcopy(ev.__dict__) for ev in evs]             # 도면 장이 딸린 it 은 뜨지 않는다
        work, err = (copy.copy(summ), copy.deepcopy(detail)), None
        try:
            res = _apply(work, items, info, rules)
        except Exception as ex:
            err = ex
        if err is None and all(it.glass_review.door_out for it in new):
            summ.clear()
            summ.update(work[0])
            for d, w in zip(detail, work[1]):
                d.clear()
                d.update(w)
            return res
        back = new if err else [it for it in new if not it.glass_review.door_out]
        for ev, old in zip(evs, keep):
            ev.__dict__.clear()
            ev.__dict__.update(old)
        if not back:
            raise err
        HR.undo(back, derived)
        for it in back if err else ():
            it.glass_review.late_why = f"문짝 유리를 빼는 중 오류({type(err).__name__}: {str(err)[:80]})"


def _apply(derived, items, info, rules):
    """derived = (summ, detail) — 제자리에서 고친다. info = tempered_rows(out=…) 가 채운 dict. rules = 전체 규칙(compute 에 준 것).
    반환: 보고용 dict(결과 엑셀 ※ 줄·부호별 칸·금속물량 근거 글·유리문_유리 시트·로그에 씀) 또는 None(꺼짐).
    v47(강화도어, enabled)과 v50(유리문, door_enabled) 스위치가 둘 다 꺼져 있으면 None. v50 이 꺼져 있으면 v49 와 같다."""
    rules = rules or {}
    J = rules.get("자료추정")
    on47, onD = enabled(J), door_enabled(J)
    from .bigframe_doors import on as big_on, disagree
    from .glass_rename import no_spec, settle
    strict = big_on(rules)               # v62: '큰틀문짝'
    if not derived or not (on47 or onD) or (info is None and not onD):
        return None
    info = info or {}
    summ, detail = derived
    by_code = {it.code: it for it in items}
    dd = {d["부호"]: d for d in detail}
    for it in items:
        ev = getattr(it, "glass_review", None)
        if ev is not None and getattr(ev, "pane_note", ""):
            ev.pane_note = ""                    # v61 보완: 다시 계산할 때 이전 확인 문구가 남지 않게
    RR = D.load_rules()
    for k in ("유리주위코킹",):
        if isinstance(rules.get(k), dict):
            RR[k].update(rules[k])
    faces = RR["유리주위코킹"].get("면수", 2)
    min_w = RR["유리주위코킹"].get("최소유리폭", 150)
    res = {"removed": [], "mixed": [], "cand": [], "other": [], "noglass": [],
           "glass_minus": defaultdict(float), "caulk_minus": 0.0, "deleted": [], "by_row": {},
           # v50
           "door_on": onD, "door_removed": [], "door_mixed": [], "door_glass_minus": defaultdict(float), "door_caulk_minus": 0.0,
           "ledger": [], "door_size": {}}               # v62 door_size: {금속물량 강화도어 줄: 그림에서 읽어 뺀 문짝 크기 글}

    def _area(d):
        m = re.search(r"([\d.]+)m2", str(d.get("유리") or ""))
        return float(m.group(1)) if m else 0.0

    def _a0(code, d):
        """compute 가 이 부호에 더한 반올림 전 유리 면적(검산용)."""
        it = by_code[code]
        q = d.get("수량") or 0
        if not d.get("유리"):
            return 0.0
        # v56: compute 가 조각 규격 창의 유리를 조각 합으로 냈으면 장부 기준 면적도 조각 합(G현장234 AD-1 8.06㎡)
        pa = PC.glass_area(it)
        return (pa if pa is not None else it.width * it.height / 1e6) * q * D.glass_layers(it)

    taken = set()
    res["guard"] = []

    def _c0(d):
        """v60 (다)17: 이 부호의 반올림 전 유리주위코킹(차감 한도). 없으면 표시값."""
        v = d.get("_유리주위코킹raw")
        return v if v is not None else d.get("유리주위코킹")

    def _csub(d, c_rm):
        """코킹을 뺀 뒤 표시값·반올림 전 값을 같이 고친다."""
        raw = max(float(_c0(d)) - c_rm, 0.0)
        d["_유리주위코킹raw"] = raw
        d["유리주위코킹"] = round(raw, 2)

    def _state(a_rm, c_rm, chold):
        """v60 (다)18: 실제 차감 결과(강화도어·유리문·공통 그림 같은 방식). 면적+코킹 / 면적만 / 코킹만 / 둘 다 못 함."""
        if a_rm and c_rm:
            return "면적+코킹"
        if a_rm:
            return "면적만(코킹 보류)" if chold else "면적만"
        if c_rm:
            return "코킹만(면적 미차감)"
        return "둘 다 못 함"

    def _take(key, a_rm, c_rm, tag, code=None, a0=None, c0=None):
        """유리 줄 key 에서 a_rm, 유리주위코킹에서 c_rm 를 뺀다. 반환 (실제로 뺀 면적, 실제로 뺀 코킹, 차감 보류 까닭, 코킹 보류 까닭).
        v58 (계획 5번): 같은 부호를 두 번 빼지 않고, 남은 양보다 많이 빼지 않는다(음수 방지). 막은 것은 res['guard'] 에 남긴다.
        v59 (가)3: 첫째 장치 = 그 부호의 차감 전 면적 a0·코킹 c0 를 넘으면 그 부호 차감을 보류(코킹은 코킹만 보류).
        둘째 장치 = 같은 종류 합계(남은 양). 모든 경로(강화도어·유리문·공통 그림)에 같은 검사. 음수를 0 으로 바꾸지 않는다."""
        got_a = got_c = 0.0
        hold = chold = ""
        a_rm, c_rm = float(a_rm or 0.0), float(c_rm or 0.0)      # 그림 좌표가 numpy 수일 수 있음(엑셀에 보통 수로)
        if code is not None:
            if code in taken:
                hold = "같은 부호를 두 번 빼려 함 — 두 번째는 빼지 않음"
                res["guard"].append((code, hold))
                return 0.0, 0.0, hold, ""
            taken.add(code)
            if a_rm and a0 is not None and a_rm > float(a0) + 1e-6:
                hold = f"차감 보류: 뺄 면적 {a_rm:.2f}㎡ 가 이 부호의 차감 전 유리 {float(a0):.2f}㎡ 보다 큼"
            elif a_rm and key in summ and a_rm > summ[key] + 1e-6:
                hold = f"차감 보류: 뺄 면적 {a_rm:.2f}㎡ 가 '{key}' 남은 양 {summ[key]:.2f}㎡ 보다 큼"
            if hold:
                res["guard"].append((code, hold))
                return 0.0, 0.0, hold, ""
            if c_rm and c0 is not None and c_rm > float(c0) + 1e-6:
                chold = f"코킹만 보류: 차감량이 이 부호 산출량보다 큼(코킹 {c_rm:.2f}m > {float(c0):.2f}m)"
            elif c_rm and CAULK_KEY in summ and c_rm > summ[CAULK_KEY] + 1e-6:
                chold = f"코킹만 보류: 차감량이 산출량보다 큼(코킹 {c_rm:.2f}m > {summ[CAULK_KEY]:.2f}m)"
            if chold:
                res["guard"].append((code, chold))
                c_rm = 0.0
        if a_rm and key in summ:
            summ[key] -= a_rm
            got_a = a_rm
            (res["glass_minus"] if tag == "t" else res["door_glass_minus"])[key] += a_rm
            if summ[key] < 1e-6:
                summ.pop(key)
                res["deleted"].append(key)
        if c_rm and CAULK_KEY in summ:
            summ[CAULK_KEY] -= c_rm
            got_c = c_rm
            if tag == "t":
                res["caulk_minus"] += c_rm
            else:
                res["door_caulk_minus"] += c_rm
        return got_a, got_c, hold, chold

    def _remaining(ev, key, d, a0, a_rm, it=None, sp=None):
        """문짝을 뺀 뒤 그 부호의 남은 유리. 반환 (줄 이름 글, 남은 면적, 고정창 종류 확인 글 또는 '').
        v58 (계획 5번 E, 유리 범위 검산이 켜진 부호만): 문짝 밖 모든 유리 칸에 고정창 기호만 있고 범례가 사양의 고정창 재료와 맞을 때만
        고정창 종류 줄로 옮긴다. 아니면 문짝과 고정창 종류가 다르다고 적힌 경우 남은 면적을 '고정창·종류 확인' 줄로. 그 부호의 남은 양만."""
        if ev is not None and getattr(ev, "extent", None) is not None:
            return _remaining58(ev, key, d, a0, a_rm, it, sp)
        rest = max(a0 - a_rm, 0.0) if ev and ev.split else max(_area(d) - a_rm, 0.0)
        if d.get("_유리raw") is not None:
            # v64: 유리 행을 읽어 채운 부호는 반올림 전 값에서 뺀다(합계와 같은 값). 이름이 있던 부호는 앞 버전 그대로
            rest = d["_유리raw"] = max(d["_유리raw"] - a_rm, 0.0)
        label = key[3:-5]
        if ev and ev.split and ev.fixed_label and a_rm and rest:
            # 문짝을 뺀 뒤, 공통 그림에서 G1로 확인된 잔량만 고정창 유리 줄로 이관.
            label = ev.fixed_label
            fixed_key = f"유리 {label} (m2)"
            if fixed_key != key:
                summ[key] -= rest
                summ[fixed_key] = summ.get(fixed_key, 0.0) + rest
                if abs(summ[key]) < 1e-6:
                    del summ[key]
                    res["deleted"].append(key)
        return label, rest, ""

    def _same_doors(it, ev, sp, key, layers, expect=None):
        """v62: 앞 방법으로 빼는 부호를 큰 틀 판독으로도 읽었으면(ev.big_ref) 문짝 수·면적·자리가 같을 때만 그대로 뺀다. 다르면 어느 쪽도 고르지 않고 보류."""
        ref = getattr(ev, "big_ref", None) if ev is not None else None
        if not ref or not sp["ok"]:
            return sp
        fig = sp if sp.get("_fig") else split_glass_door(it, key, layers, min_w, expect)
        why = disagree(ref, dict(fig, area=sp["area"])) if fig["ok"] else f"문짝 자리를 맞대지 못함({fig['why']})"
        return {"ok": False, "why": f"문짝을 읽은 두 방법이 서로 다름({why}) — 차감 보류"} if why else sp

    def _move(key, new_key, rest, code):
        """그 부호의 남은 양만 key → new_key 로 옮긴다. 남은 양이 모자라면 옮기지 않는다."""
        if new_key == key or rest <= 1e-9:
            return True
        if key not in summ or summ[key] < rest - 1e-6:
            res["guard"].append((code, f"'{key}' 남은 양이 이 부호 남은 유리 {rest:.2f}㎡ 보다 작아 종류를 옮기지 않음"))
            return False
        summ[key] -= rest
        summ[new_key] = summ.get(new_key, 0.0) + rest
        if abs(summ[key]) < 1e-6:
            del summ[key]
            res["deleted"].append(key)
        return True

    def _remaining58(ev, key, d, a0, a_rm, it, sp):
        from .glass_review import spec_roles, KEY_FIXKIND, _bare
        code = it.code if it is not None else None
        rest = max(a0 - a_rm, 0.0)
        label = key[3:-5]
        if not (a_rm and rest > 1e-9):
            return label, rest, ""
        roles = spec_roles(ev.glass)
        fixed_lab = D.glass_label(roles["fixed"][0]) if len(roles["fixed"]) == 1 else None
        door_lab = D.glass_label(roles["door"][0]) if len(roles["door"]) == 1 else None
        target, why = None, ""
        if ev.split and ev.fixed_label:
            # 공통 그림: 고정창 열마다 F·고정창 기호 수를 대조하고(_shared) 대표 그림의 실제 칸마다 확인함(v61, 실패하면 fixed_why)
            target, why = (None, ev.fixed_why) if ev.fixed_why else (ev.fixed_label, "")
            shape = bool(ev.fixed_why)
        elif (sp or {}).get("big"):
            # v62: 빼기 전에 남을 칸을 모두 실제 칸으로 나눠 봤다(bigframe_doors._left_panes). 재료만 못 정했으면 종류 확인 줄로
            why, shape = sp["fixed_why"], False
            if not why and roles["fixed"] and not fixed_lab:
                why = f"고정창 사양 '{roles['fixed'][0]}' 의 두께·종류를 못 읽음"
            target = None if why else fixed_lab or label
        else:
            ok, why, shape = _fixed_panes_ok(it, ev, sp)
            if ok and fixed_lab:
                target = fixed_lab
            elif ok:
                why = f"고정창 사양 '{roles['fixed'][0]}' 의 두께·종류를 못 읽음"
        if target:
            if _move(key, f"유리 {target} (m2)", rest, code):
                return target, rest, ""
            return label, rest, ""
        differ = (roles["door"] and roles["fixed"] and _bare(roles["door"][0]) != _bare(roles["fixed"][0])) or (roles["fixed"] and not fixed_lab)
        if shape and it is not None and not (sp or {}).get("_fig") and (strict or not differ):
            # 확정 강화도어의 앞 판독(split_door)은 문짝 자리를 넘기지 않는다 → 같은 그림에서 문짝 자리를 읽어 칸을 실제로 본다.
            # 까닭 글에만 쓴다(줄·수량·종류 확정은 바꾸지 않음). 뺀 문짝 면적과 다른 자리면 쓰지 않는다.
            sp2 = split_glass_door(it, D.glass_key(it), D.glass_layers(it), min_w)
            if not sp2["ok"]:
                why = f"문짝 자리를 그림에서 못 정함({sp2['why']})"
            elif abs(sp2["area"] - sp["area"]) > 1:
                why = "그림에서 읽은 문짝 자리와 뺀 문짝 면적이 다름"
            else:
                ok, why, shape = _fixed_panes_ok(it, ev, sp2)
                if ok:
                    why = "문짝을 뺀 판독(플로어힌지 문짝 수)이 문짝 자리를 넘기지 않아 고정 칸의 종류를 옮기지 않음"      # v62 18항
        if not differ and not (sp or {}).get("big"):
            if shape:
                ev.pane_note = f"고정 칸 확인 못 함: {why}"      # v61 (나)11: 줄·수량은 그대로, 칸 읽기 실패만 유리_확인자리에 남긴다
            return label, rest, ""                      # 문짝과 고정창 사양이 같음 → 같은 줄에 남겨도 종류가 맞음
        info = f"고정창 사양 '{roles['fixed'][0]}'" + ("" if fixed_lab and fixed_lab[0].isdigit() else "(두께 미상)") if roles["fixed"] else "고정창 사양 글 없음"
        note = f"고정창 종류 확인: {why or '고정창 칸의 유리 기호를 확인하지 못함'} — {info}"
        if _move(key, KEY_FIXKIND, rest, code):
            return KEY_FIXKIND[3:-5], rest, note
        return label, rest, note

    def _fixed_panes_ok(it, ev, sp):
        """문짝 밖 모든 고정 칸에 고정창 재료 근거가 있는가. 반환 (참/거짓, 까닭, 칸 읽기 실패인가).
        v61: 실제 그림 선으로 나눈 칸(glass_review.pane_evidence)에서 문짝 자리를 뺀 나머지를 하나씩 본다. 문짝 치수 상자의 변은
        창틀로 쓰지 않는다(문 위 가로틀이 실제로 없으면 '칸을 나누지 못함'). 문짝 판독의 고정창 네모 목록은 쓰지 않는다."""
        from .glass_review import fixed_panes_check
        fig = (sp or {}).get("_fig")
        ext = ev.extent or {}
        if it is None or not fig or not fig.get("org") or not ext.get("ok") or not ext.get("leaves"):
            return False, "문짝 판독 그림이나 유리 구간이 없음", True
        ox, oy = fig["org"]
        boxes = [(x0 + ox, y0 + oy, x1 + ox, y1 + oy) for x0, y0, x1, y1 in fig.get("leaf_boxes") or []]
        rows = ext.get("runs") or [(gt, gb, [(lv, True)]) for (_, _, gt, gb, _), lv in zip(ext["groups"], ext["leaves"])]
        ok, why, shape = fixed_panes_check(it.region_sheet, rows, boxes, ev.kinds)
        if not ev.kinds:
            legend = "범례에서 문짝·고정창 기호를 하나씩 정하지 못함"
            return False, f"{legend}; {why}" if shape else legend, shape
        return ok, why, shape

    def _caulk58(it, ev, d, q, layers, sp):
        """v58 (계획 6번 F): 공통 그림(v62: 큰 틀 판독 포함)으로 가른 부호의 문짝분 유리주위코킹. 반환 (뺄 길이, 표시 글)."""
        if d.get("유리주위코킹") is None:
            return 0.0, "유리주위코킹 미산출"
        pp, own = sp.get("pp_base"), ev.base or sp.get("big")          # 큰 틀 판독은 언제나 부호 자신의 그림
        if not own or not pp:
            return 0.0, "문짝분 코킹 차감 보류(변형 부호의 문짝 안 유리 칸이 대표 그림과 같다는 근거 없음)" if not own else "문짝분 코킹 차감 보류(문짝 유리 칸 둘레를 못 읽음)"
        inside = _door_panes_in_item(it, sp)
        if not inside:
            return 0.0, "문짝분 코킹 차감 보류(산출한 유리주위코킹에 문짝 유리 칸이 들어 있는지 확인 못 함)"
        c = (inside if sp.get("big") else pp) * faces * q * layers       # 큰 틀: 산출에 실제로 든 그 칸의 둘레만
        if c > float(_c0(d)) + 1e-6:
            return 0.0, "차감량이 산출량보다 커서 계산 보류"
        return c, ""

    # (1) 확정 강화도어(v47)
    for code, c in sorted(info.get("confirmed", {}).items()) if on47 else ():
        it, d = by_code.get(code), dd.get(code)
        if it is None or d is None or not d.get("유리"):
            res["noglass"].append(code)
            ev0 = getattr(it, "glass_review", None) if it is not None else None
            ext0 = getattr(ev0, "extent", None) if ev0 is not None else None
            # v58: 유리 범위 검산으로 면적을 비운 부호는 그 판정 낱말을 금속물량 근거에 남긴다
            res["by_row"][c["row"]] = ("noglass", code, ST58_RANGE if ext0 is not None and not ext0.get("ok") else None)
            continue
        key = D.glass_key(it)
        q = d.get("수량") or 0
        layers = D.glass_layers(it)
        L = c["n"] / q if q else 0
        sp = None
        ev = getattr(it, "glass_review", None)
        if not q or abs(L - round(L)) > 1e-9 or round(L) < 1:
            sp = {"ok": False, "why": f"확정 플로어힌지 {c['n']:g}개 ÷ 수량 {q:g} 가 정수 문짝 수가 아님"}
        elif ev and (ev.split or ev.fixed or ev.reason != "기존 판독"):
            sp = split_glass_door(it, key, layers, min_w, expect=round(L))
        else:
            sp = split_door(it, round(L), min_w, layers, strict)
        if sp["ok"] and sp["mode"] == "전체" and "두께혼합" in key:
            # 유리 표기가 문·창 두께를 함께 적었는데 그림에서는 전부 문짝으로 보인다 → 창 유리가 섞였을 수 있어 빼지 않는다(L현장 SSD-5)
            sp = {"ok": False, "why": "그림은 전부 문짝으로 보이나 유리 표기가 문·창 두께 혼합 — 창 유리가 섞였을 수 있음"}
        if not sp["ok"] and onD and q and abs(L - round(L)) <= 1e-9 and round(L) >= 1:
            # v50: 문 부호면 v50 문짝 판독(치수 상자·유리 칸)으로 같은 문짝 수를 한 번 더 본다.
            # v51: 창 부호(R현장SSW·AW)도 강화도어 확정 줄에 오른 것이면 같은 판독을 쓴다(빼는 대상은 v47 그대로 확정 강화도어 문짝, 읽는 방법만 같음)
            sp2 = split_glass_door(it, key, layers, min_w, expect=round(L))
            if sp.get("over") and sp2["ok"] and sp2["mode"] == "전체":
                sp2 = {"ok": False, "why": "이 판독도 그림의 유리 칸을 모두 문짝으로 봄"}        # v62: 문 위 확인이 안 된 부호는 전체를 빼지 않는다
            if sp2["ok"]:
                # v63: 큰 틀·두 짝 문 판독(big)의 근거 글에는 v50·v51 머리말을 붙이지 않는다
                sp = dict(sp2, how=("" if sp2.get("big") else "v50 문짝 판독: " if is_door(it) else "v51 문짝 판독(창 부호, 강화도어 확정): ") + sp2["how"])
            else:
                sp = dict(sp, why=sp["why"] + f" / v50 문짝 판독도 못 가름: {sp2['why']}")
        sp = _same_doors(it, ev, sp, key, layers, round(L))
        if not sp["ok"] or key not in summ:
            why = sp.get("why") if not sp["ok"] else f"유리 줄 '{key}' 을 찾지 못함"
            res["mixed"].append((code, key, _area(d), why))
            res["ledger"].append({"구분": "강화도어(못 가름)", "부호": code, "유리": key, "문 수": q, "문짝": None, "면적": 0.0, "코킹": 0.0,
                                  "방법": "못 가름(빼지 않음)", "남김": _area(d), "근거": why, "a0": _a0(code, d), "c0": _c0(d), "차감": "둘 다 못 함"})
            d["유리"] = f"{d['유리']} [{MIXED}: {why}]"
            res["by_row"][c["row"]] = ("mixed", code, why)
            continue
        a_rm = sp["area"] / 1e6 * q * layers
        c_rm = 0.0
        cmark = ""
        x58 = ev is not None and getattr(ev, "extent", None) is not None and bool(ev.split or sp.get("big"))
        if x58:
            c_rm, cmark = _caulk58(it, ev, d, q, layers, sp)
        elif d.get("유리주위코킹") is not None and sp["pp"]:
            c_rm = sp["pp"] * faces * q * layers
        a0, c0 = _a0(code, d), _c0(d)
        a_rm, c_rm, hold, chold = _take(key, a_rm, c_rm, "t", code, a0, c0)
        if not hold and not (a_rm or c_rm):
            # v60 (다)18: 실제로 뺀 양이 0 이면 제외 목록에 올리지 않는다(유리문 경로와 같게)
            hold = "뺀 양 없음: " + (chold or cmark or "문짝 유리·코킹 둘 다 0")
        if hold:
            # v59 (가)4: 차감 보류는 제외로 기록하지 않는다(못 가른 부호와 같이 빼지 않음)
            res["mixed"].append((code, key, _area(d), hold))
            res["ledger"].append({"구분": "강화도어(차감 보류)", "부호": code, "유리": key, "문 수": q, "문짝": None, "면적": 0.0, "코킹": 0.0,
                                  "방법": "못 가름(빼지 않음)", "남김": _area(d), "근거": hold, "a0": a0, "c0": c0, "차감": "둘 다 못 함"})
            d["유리"] = f"{d['유리']} [{MIXED}: {hold}]"
            res["by_row"][c["row"]] = ("mixed", code, hold)
            continue
        if chold:
            cmark = f"{cmark}; {chold}" if cmark else chold
        if c_rm:
            _csub(d, c_rm)
        st = _state(a_rm, c_rm, chold)
        if a_rm and sp.get("big"):
            ev.door_out = a_rm
            res["door_size"][c["row"]] = sp["sizes"]
        label, rest, fk = _remaining(ev, key, d, a0, a_rm, it, sp)
        d["유리"] = (f"{label} {rest:.2f}m2 [강화도어 문짝 유리 {a_rm:.2f}m2 뺌 — {USER}; {sp['how']}"
                    + (f"; 유리주위코킹 {c_rm:.2f}m 뺌" if c_rm else "") + (f"; {cmark}" if cmark else "")
                    + (f"; {fk}" if fk else "") + "]")
        res["removed"].append((code, key, a_rm, c_rm, q, round(L), sp["mode"], sp["how"]))
        res["ledger"].append({"구분": "강화도어" if a_rm else "강화도어(코킹만 제외)", "부호": code, "유리": key, "문 수": q, "문짝": round(L),
                              "면적": a_rm, "코킹": c_rm,
                              "방법": "전체" if sp["mode"] == "전체" else "문짝만", "남김": None,
                              "근거": ("" if a_rm else "코킹만 제외(면적 미차감): ") + _jmark(sp["how"], c_rm)
                              + (f" / {cmark}" if cmark else "") + (f" / {fk}" if fk else ""),
                              "a0": a0, "c0": c0, "남은면적": rest, "남은줄": label,
                              "고정창종류확인": fk, "코킹표시": cmark, "차감": st})
        res["by_row"][c["row"]] = ("removed", code, (a_rm, c_rm, sp["how"]))
    # (2) 한 문 줄이 여러 부호를 참조한 확정 줄: 부호별 문짝 수를 못 나눔
    for door, refs, n, row in info.get("multi", []) if on47 else ():
        why = f"하드웨어 SET 문 줄 {door} 이 여러 부호({'/'.join(refs)})를 참조 — 부호별 문짝 수를 못 나눔"
        for code in refs:
            d = dd.get(code)
            if d is not None and d.get("유리") and code not in {x[0] for x in res["mixed"]}:
                res["mixed"].append((code, D.glass_key(by_code[code]) if code in by_code else None, _area(d), why))
                res["ledger"].append({"구분": "강화도어(못 가름)", "부호": code, "유리": res["mixed"][-1][1], "문 수": d.get("수량"), "문짝": None,
                                      "면적": 0.0, "코킹": 0.0, "방법": "못 가름(빼지 않음)", "남김": _area(d), "근거": why,
                                      "a0": _a0(code, d) if code in by_code else None, "c0": _c0(d), "차감": "둘 다 못 함"})
                d["유리"] = f"{d['유리']} [{MIXED}: {why}]"
        res["by_row"][row] = ("mixed", "/".join(refs), why)
    done = {x[0] for x in res["removed"]} | {x[0] for x in res["mixed"]}
    cands = dict(info.get("candidates", {})) if on47 else {}
    # (3) 후보 줄의 문 — v50 이 켜져 있으면 문 부호는 (4)의 유리문 규칙으로(강화도어든 아니든 유리문)
    for code, why in sorted(cands.items()):
        d = dd.get(code)
        if code in done or d is None or not d.get("유리") or code not in by_code:
            continue
        if onD and is_door(by_code[code]):
            continue
        res["cand"].append((code, D.glass_key(by_code[code]), _area(d), why))
        d["유리"] = f"{d['유리']} [{CAND}]"
        done.add(code)
    # (4) 강화도어가 아닌 문 부호(와 v50 에서는 강화도어 후보 문)의 유리
    for code, d in dd.items():
        it = by_code.get(code)
        if code in done or it is None or not is_door(it):
            continue
        ev = getattr(it, "glass_review", None)
        if ev and ev.fixed and code in cands:
            # v58 (계획 7 G): 고정창 그림 판정과 강화도어 후보(플로어힌지·문 유리 표기)가 부딪치면 고정창으로 보지 않는다(빼지도 않음)
            ev.fixed = False
            ev.reason = f"고정창 그림 판정과 강화도어 후보({cands[code]})가 부딪침 — 고정창으로 보지 않음"
        if ev and ev.fixed:
            continue
        if ev and getattr(ev, "pieces_hold", False):
            from .glass_review import DOOR as _GDOOR
            if not _GDOOR.search(ev.name + ev.glass):
                continue          # v59 (나): 문 표기 없는 고정창 그림의 창호 조각 합 유리 — 문짝을 가를 것이 없음(유리문 표시 붙이지 않음)
        if not onD:
            if d.get("유리"):
                res["other"].append((code, D.glass_key(it), _area(d)))
                d["유리"] = f"{d['유리']} [{DOOR_GLASS}]"
            continue
        has_g, has_c = bool(d.get("유리")), d.get("유리주위코킹") is not None
        if not (has_g or has_c):
            continue
        key = D.glass_key(it) if has_g else None
        q = d.get("수량") or 0
        layers = D.glass_layers(it)
        tag = "강화도어 후보 문" if code in cands else "유리문"
        sp = split_glass_door(it, key, layers, min_w)
        if getattr(it, "layout", "") == "doorlist":
            refs = [c for c in dict.fromkeys(re.findall(r"[A-Z]{1,5}-?\d{1,3}[A-Z]?(?:-\d)?", getattr(it, "spec_text", "") or "")) if c in by_code and c != code]
            if refs:
                sp = {"ok": False, "why": f"문 번호 목록 줄이 일람표 부호 {'/'.join(refs)} 를 참조하나, 같은 문을 두 번 빼지 않게 목록 줄과 부호 수량을 나눌 근거가 없음(보류)"}
        if sp["ok"] and not has_g:
            # 유리 사양 글이 없어 코킹만 잡힌 문: 문짝 칸이 유리라는 글(유리·강화·로이·GLASS 등)이 그림·사양 어디에도 없으면
            # 철문 판넬을 유리 칸으로 잡은 것일 수 있다(G현장 ASD-1 '철재 여닫이문') — 빼지 않고 표시만
            from .metal.jaryo3 import _txt
            if not GLASS_WORD_RE.search(_txt(it) + " " + _column_text(it)):
                sp = {"ok": False, "why": "유리 사양 글이 없고 그림·사양에도 유리 표기가 없어 문짝 칸이 유리인지 모름(코킹만 잡힌 부호, 코킹 그대로)"}
        if sp["ok"] and has_g and key not in summ:
            sp = {"ok": False, "why": f"유리 줄 '{key}' 을 찾지 못함"}
        sp = _same_doors(it, ev, sp, key, layers)
        a0, c0 = _a0(code, d), _c0(d)
        x58 = ev is not None and getattr(ev, "extent", None) is not None
        nog = (f"({ST58_RANGE}, 코킹만)" if x58 and not has_g and not (ev.extent or {}).get("ok")
               else no_spec(it, rules))
        if not sp["ok"] and sp["why"] == NO_LEAF and code not in cands and (getattr(it, "glass_rename", None) or {}).get("has") is False:
            continue          # v66: 고정창 유리가 따로 적힌 부호의 그림에 문짝이 없다고 확인함(유리_확인자리에 까닭) — 문짝 유리가 섞였을 수 있는 목록·합계에 넣지 않음
        if not sp["ok"]:
            why = sp["why"] + (f" ({tag}: {cands[code]})" if code in cands else "")
            if x58:
                why = f"{_state58(ev, has_g)}: {why}"
            res["door_mixed"].append((code, key, _area(d), d.get("유리주위코킹"), why))
            res["ledger"].append({"구분": f"{tag}(못 가름)", "부호": code, "유리": key or nog, "문 수": q, "문짝": None,
                                  "면적": 0.0, "코킹": 0.0, "방법": "못 가름(빼지 않음)", "남김": _area(d) if has_g else None,
                                  "근거": why, "a0": a0, "c0": c0, "차감": "둘 다 못 함"})
            if has_g:
                d["유리"] = f"{d['유리']} [{MIXED_D}: {sp['why']}]"
            continue
        cmark = ""
        a_rm = sp["area"] / 1e6 * q * layers if has_g else 0.0
        if x58 and (ev.split or sp.get("big")):
            c_rm, cmark = _caulk58(it, ev, d, q, layers, sp) if has_c else (0.0, "유리주위코킹 미산출")
        else:
            c_rm = sp["pp"] * faces * q * layers if has_c and sp["pp"] else 0.0
        a_rm, c_rm, hold, chold = _take(key, a_rm, c_rm, "d", code, a0, c0)
        if chold:
            cmark = f"{cmark}; {chold}" if cmark else chold
        if hold or not (a_rm or c_rm):
            # v59 (가)4: 차감 보류·뺀 양 없음은 제외 목록에 올리지 않는다('문짝 제외 0㎡' 줄을 만들지 않음)
            why = hold or ("뺀 양 없음: " + (cmark or "문짝 유리·코킹 둘 다 0"))
            why = why + (f" ({tag}: {cands[code]})" if code in cands else "")
            if x58:
                why = f"{_state58(ev, has_g)}: {why}"
            res["door_mixed"].append((code, key, _area(d), d.get("유리주위코킹"), why))
            res["ledger"].append({"구분": f"{tag}(차감 보류)" if hold else f"{tag}(못 가름)", "부호": code, "유리": key or nog, "문 수": q,
                                  "문짝": None, "면적": 0.0, "코킹": 0.0, "방법": "못 가름(빼지 않음)", "남김": _area(d) if has_g else None,
                                  "근거": why, "a0": a0, "c0": c0, "차감": "둘 다 못 함"})
            if has_g:
                d["유리"] = f"{d['유리']} [{MIXED_D}: {hold or why}]"
            continue
        if c_rm:
            _csub(d, c_rm)
        st = _state(a_rm, c_rm, chold)
        fk, rest, label = "", None, None
        if a_rm and sp.get("big"):
            ev.door_out = a_rm
        if has_g:
            label, rest, fk = _remaining(ev, key, d, a0, a_rm, it, sp)
            d["유리"] = (f"{label} {rest:.2f}m2 [유리문 문짝 유리 {a_rm:.2f}m2 뺌 — {USER_D}; {sp['how']}"
                        + (f"; 유리주위코킹 {c_rm:.2f}m 뺌" if c_rm else "") + (f"; {cmark}" if cmark else "")
                        + (f"; {fk}" if fk else "") + "]")
        res["door_removed"].append((code, key, a_rm, c_rm, q, sp["leaves"], sp["mode"], sp["how"], tag))
        jm = _jmark(sp["how"], c_rm)
        if has_g and not a_rm:
            # v60 (다)18: 유리가 있는 부호에서 코킹만 뺀 경우는 '문짝 제외' 가 아니다
            jm = f"코킹만 제외(면적 미차감): {jm}"
        elif x58:
            jm = f"{ST58_FIXKIND if fk else ST58_OUT}: {jm}" if has_g else jm
        res["ledger"].append({"구분": tag if (a_rm or not has_g) else f"{tag}(코킹만 제외)", "부호": code, "유리": key or nog, "문 수": q,
                              "문짝": sp["leaves"],
                              "면적": a_rm, "코킹": c_rm, "방법": "전체" if sp["mode"] == "전체" else "문짝만", "남김": None,
                              "근거": jm + (f" / {cmark}" if cmark else "") + (f" / {fk}" if fk else ""),
                              "a0": a0, "c0": c0, "남은면적": rest, "남은줄": label,
                              "고정창종류확인": fk, "코킹표시": cmark, "차감": st})
    if strict:
        # v62: 판독이 compute 뒤에 붙으므로 '문짝' 칸(표시용, 폭으로 가정한 값)을 여기서 맞춘다. derived.compute 의 공통 그림 처리와 같은 뜻 — 철물 수량·합계·줄 이름은 그대로
        for code, d in dd.items():
            ev = getattr(by_code.get(code), "glass_review", None)
            if ev is None:
                continue
            if ev.fixed:
                d.pop("문짝", None)
            elif ev.big and ev.door_out:
                d["문짝"] = ev.big["leaves"]
                if ev.big["leaves"] == 1 and "양개문에 '" in (d.get("철물 확인") or ""):
                    d["철물 확인"] = d["철물 확인"].replace("양개문에 '", "폭 기준 문짝 2와 그림 판독(한 짝)이 다름 — '")
    if any(getattr(it, "glass_rename", None) for it in items):
        _settle_apart(settle, items, summ, dd, res, _a0)            # v66: 문짝을 뺀 뒤 남은 고정창 유리를 자기 칸 글의 이름으로 옮긴다(이름바로잡기가 꺼져 있으면 없음)
    res["glass_minus"] = dict(res["glass_minus"])
    res["door_glass_minus"] = dict(res["door_glass_minus"])
    return res


def _settle_apart(settle, items, summ, dd, res, raw):
    """settle(문짝을 뺀 뒤 유리 이름 옮기기)만 사본에서 한다. 오류가 나거나 적다 만 흔적이 있으면 옮기기만 모두 버리고 문짝 차감은 그대로 둔 채, 까닭을 res['renamed'] 에 부호별로 남긴다."""
    lists = ("mixed", "door_mixed", "cand", "other", "deleted")
    try:
        summ2, dd2 = dict(summ), {k: dict(v) for k, v in dd.items()}
        res2 = dict(res, ledger=[dict(e) for e in res.get("ledger") or ()], **{k: list(res[k]) for k in lists if k in res})
        settle(items, summ2, dd2, res2, raw)
        ren = res2.get("renamed") or []
        # 검산: 사본의 유리 줄과 부호별 칸은 '옮겼다' 고 적은 부호의 몫만큼만 달라야 한다(한 부호를 적다가 멈추면 어긋난다)
        want, done = dict(summ), {e["부호"] for e in ren if e.get("new")}
        for e in ren:
            if e.get("new"):
                want[f"유리 {e['old']} (m2)"] = want.get(f"유리 {e['old']} (m2)", 0.0) - e["area"]
                want[f"유리 {e['new']} (m2)"] = want.get(f"유리 {e['new']} (m2)", 0.0) + e["area"]
        if any(abs(want.get(k, 0.0) - summ2.get(k, 0.0)) > 1e-5 for k in set(want) | set(summ2)) or any(dd2[c] != dd[c] for c in dd if c not in done):
            raise ValueError("; ".join(e["why"] for e in ren if not e.get("new") and "오류" in e["why"]) or "옮긴 양이 검산과 다름")
    except Exception as ex:
        why = f"유리 이름을 옮기는 중 오류({type(ex).__name__}: {str(ex)[:80]}) — 이름 옮기기만 취소함"
        res["renamed"] = [{"부호": c, "old": q.get("old"), "new": None, "area": None, "why": why} for c, q in
                          {it.code: getattr(it, "glass_rename", None) for it in items}.items() if q and q.get("mode") in ("잔량", "혼합") and (dd.get(c) or {}).get("유리")]
        return
    summ.clear()
    summ.update(summ2)
    for k, d in dd.items():
        d.clear()
        d.update(dd2[k])
    for e, e2 in zip(res.get("ledger") or (), res2["ledger"]):
        e.update(e2)
    res.update({k: res2[k] for k in (*lists, "renamed") if k in res2})


def fix_metal_rows(rows, res, overlap_text):
    """tempered_rows 의 금속물량 줄 근거 글에서 v44 겹침 표시(overlap_text)를 v47 결과로 바꾼다. rows: 튜플 목록(제자리에서 바꿈).
    v62: 큰 틀 문짝을 읽어 실제로 뺀 줄은 규격 글의 '문짝 크기 미확인(…)' 을 읽은 크기로 바꾼다(수량은 그대로)."""
    if not res:
        return rows
    from .metal.jaryo3 import SIZE_UNKNOWN
    for i, (kind, code, val) in res["by_row"].items():
        if i >= len(rows):
            continue
        r = list(rows[i])
        if kind == "removed":
            a, c, how, *user = val
            new = f"{user[0] if user else USER} → 이 부호 문짝 유리 {a:.2f}㎡" + (f"·유리주위코킹 {c:.2f}m" if c else "") + f" 를 파생물량 유리 줄에서 뺐음({how})"
        elif kind == "mixed":
            new = f"{MIXED} — 유리 줄에서 빼지 않음: {val}"
        elif kind == "multi":
            new = f"여러 부호({code})를 함께 적은 문 줄이라 이 줄 몫의 문짝 유리는 못 나눔 — 부호별로 뺀 양은 유리문_유리 시트"
        else:
            new = "이 부호는 파생물량 유리 줄에 없음(뺄 유리 없음)"
            if val:
                new = f"이 부호는 유리 {val} — 뺄 유리 없음, 유리_확인자리 확인"
        r[7] = str(r[7]).replace(overlap_text, new)
        if (res.get("door_size") or {}).get(i):
            r[2] = str(r[2]).replace(SIZE_UNKNOWN, res["door_size"][i])
        rows[i] = tuple(r)
    return rows


def settle_overlap(rows, info, detail, res, overlap_text):
    """문짝 유리 빼기와 되돌리기가 모두 끝난 뒤 한 번 부른다(run.py). 금속물량 강화도어 줄의 겹침 글(overlap_text)을 실제 유리 칸(detail)과 실제로 뺀 기록(res)으로 정한다(제자리):
    뺐으면 뺀 양, 유리 칸이 비었으면 '유리 줄에 없음', 유리가 그대로면 까닭이나 겹침 글 그대로. 어느 스위치로 뺐는지, 빼기가 오류로 끝났는지(res None)는 상관없다.
    반환: 유리가 유리 줄에 그대로 들어 있는 부호(겹침 표시를 남길 것)."""
    info, res = info or {}, res or {}
    glass = {d["부호"] for d in detail or [] if d.get("유리")}
    gone = {x[0]: (x[2], x[3], x[7], user) for k, user in (("door_removed", USER_D), ("removed", USER)) for x in res.get(k) or () if x[2]}
    by_row, left = dict(res.get("by_row") or {}), []
    for codes, i in [([c], q["row"]) for c, q in (info.get("confirmed") or {}).items()] + [(refs, i) for _, refs, _, i in info.get("multi") or ()]:
        rest, kind = [c for c in codes if c in glass and c not in gone], by_row.get(i, ("",))[0]
        left += rest
        if rest:
            continue
        if not any(c in gone for c in codes):
            if kind != "noglass":
                by_row[i] = ("noglass", "/".join(codes), None)
        elif kind not in ("removed", "mixed"):          # 부호별 문짝 수를 못 나눈 줄은 그 까닭 글 그대로(뺀 양이 이 줄의 문 전부인지 모름)
            if len(codes) > 1:                              # 뺀 양은 부호마다의 문 전부라 이 줄의 문 몫이 아니다
                by_row[i] = ("multi", "/".join(codes), None)
                continue
            a, c, how, user = zip(*(gone[c] for c in codes if c in gone))
            by_row[i] = ("removed", "/".join(codes), (sum(a), sum(c), "; ".join(how), user[0]))
    fix_metal_rows(rows, dict(res, by_row=by_row), overlap_text)
    return sorted(set(left))


def note_lines(res):
    """결과 엑셀 파생물량 시트 끝에 붙일 '※ [줄 이름] 짧은 글 — 자세한 글' 줄 목록."""
    if not res:
        return []
    out = []
    gm = defaultdict(list)
    for code, key, a, c, q, L, mode, how in res["removed"]:
        gm[key].append(f"{code} {a:.2f}㎡({'전체' if mode == '전체' else '문짝만'}, 수량 {q:g}·문짝 {L}/개)")
    for key, lst in gm.items():
        tot = res["glass_minus"].get(key, 0.0)
        out.append(f"※ [{key}] {USER} (강화도어 문짝 유리 {tot:.2f}㎡ 뺌) — " + ", ".join(lst)
                   + (" / 이 줄은 남은 유리가 없어 없앰" if key in res["deleted"] else ""))
    if res["caulk_minus"]:
        out.append(f"※ [{CAULK_KEY}] {USER} (뺀 강화도어 문짝 유리에 딸린 유리주위코킹 {res['caulk_minus']:.2f}m 뺌) — "
                   + ", ".join(f"{code} {c:.2f}m" for code, key, a, c, *_ in res["removed"] if c))
    for label, lst in ((MIXED, res["mixed"]), (CAND, res["cand"])):
        by = defaultdict(list)
        for code, key, a, why in lst:
            by[key].append(f"{code} {a:.2f}㎡({why})" if label == MIXED else f"{code} {a:.2f}㎡")
        for key, items in by.items():
            if key:
                # v51: 못 가른 강화도어 부호의 전체 유리 면적 합을 짧은 글에도(견적서 초안 비고에 '섞여 있을 수 있음 N㎡' 로 나가게)
                tot = sum(a for code, k, a, why in lst if k == key)
                head = f"{label} (문짝 유리가 섞였을 수 있는 부호의 전체 유리 {tot:.2f}㎡, 빼지 않음)" if label == MIXED else label
                out.append(f"※ [{key}] {head} — " + ", ".join(items)[:1500])
    odd = [r["부호"] for r in res.get("ledger") or [] if r["방법"] != "못 가름(빼지 않음)" and "글과 그림이 어긋남" in (r.get("근거") or "")]
    if odd:
        out.append(f"※ [{CAULK_KEY}] 일람표 글에는 창 유리·고정창이 있으나 그림은 전부 문짝이라 유리·코킹을 뺀 부호, 확인 — " + ", ".join(dict.fromkeys(odd)))
    by = defaultdict(list)
    for code, key, a in res["other"]:
        by[key].append((code, a))
    for key, lst in by.items():
        if key:
            out.append(f"※ [{key}] {DOOR_GLASS} (문 부호 유리 {sum(a for _, a in lst):.2f}㎡ 들어 있음) — "
                       + ", ".join(f"{c} {a:.2f}㎡" for c, a in lst)[:1500] + " (부호 전체 면적, 같은 틀의 고정창 포함)")
    # v50: 유리문 문짝 유리 뺌 / 못 가름
    gm = defaultdict(list)
    for code, key, a, c, q, L, mode, how, tag in res.get("door_removed", []):
        if key and a:
            gm[key].append(f"{code} {a:.2f}㎡({'전체' if mode == '전체' else '문짝만'}, 수량 {q:g}·문짝 {L}/개)")
    for key, lst in gm.items():
        tot = res["door_glass_minus"].get(key, 0.0)
        out.append(f"※ [{key}] {USER_D} (유리문 문짝 유리 {tot:.2f}㎡ 뺌) — " + ", ".join(lst)[:1500]
                   + (" / 이 줄은 남은 유리가 없어 없앰" if key in res["deleted"] else "") + " (유리문_유리 시트)")
    if res.get("door_caulk_minus"):
        out.append(f"※ [{CAULK_KEY}] {USER_D} (뺀 유리문 문짝 유리에 딸린 유리주위코킹 {res['door_caulk_minus']:.2f}m 뺌) — "
                   + ", ".join(f"{code} {c:.2f}m" for code, key, a, c, *_ in res["door_removed"] if c)[:1500] + " (유리문_유리 시트)")
    by = defaultdict(list)
    cm = []
    for code, key, a, c, why in res.get("door_mixed", []):
        if key:
            by[key].append((code, a, why))
        if c:
            cm.append((code, c, why))
    for key, lst in by.items():
        out.append(f"※ [{key}] {MIXED_D} (문짝 유리가 섞였을 수 있는 부호의 전체 유리 {sum(a for _, a, _ in lst):.2f}㎡, 빼지 않음) — "
                   + ", ".join(f"{c} {a:.2f}㎡({w})" for c, a, w in lst)[:1500])
    if cm:
        out.append(f"※ [{CAULK_KEY}] {MIXED_D} (문짝 유리가 섞였을 수 있는 문 부호의 유리주위코킹 {sum(c for _, c, _ in cm):.2f}m, 빼지 않음) — "
                   + ", ".join(f"{code} {c:.2f}m" for code, c, _ in cm)[:1500])
    return out


SHEET_HEAD = ["구분", "부호", "유리 종류(파생물량 줄)", "문 수", "문짝 수(/개)", "뺀 면적 ㎡", "뺀 코킹 m", "방법(전체/문짝만)",
              "못 가른 부호 전체 유리 ㎡", "근거 글"]
SHEET_WIDTH = [20, 12, 40, 7, 9, 11, 11, 16, 14, 100]


def sheet_rows(res):
    """v50 '유리문_유리' 시트 줄. 강화도어(v47)와 유리문(v50)을 구분해, 뺀 것 → 못 가른 것 순. 맨 끝에 합계 줄.
    합계 줄의 뺀 면적·코킹 = 파생물량 유리·유리주위코킹 줄에서 실제로 뺀 양(반올림 전 합의 반올림)."""
    if not res:
        return []
    led = res.get("ledger") or []
    order = sorted(led, key=lambda r: (0 if r["방법"] != "못 가름(빼지 않음)" else 1, 0 if r["구분"].startswith("강화도어") else 1, -(r["면적"] or 0), r["부호"]))
    out = []
    for r in order:
        out.append([f"{SHEET_LABEL} — {r['구분']}" if r["방법"] != "못 가름(빼지 않음)" else r["구분"], r["부호"], r["유리"], r["문 수"], r["문짝"],
                    round(r["면적"], 2) if r["방법"] != "못 가름(빼지 않음)" else None,
                    round(r["코킹"], 2) if r["방법"] != "못 가름(빼지 않음)" else None, r["방법"],
                    round(r["남김"], 2) if r["남김"] is not None else None, r["근거"]])
    for code, key, a, why in res.get("cand", []):
        out.append(["강화도어 후보(빼지 않음)", code, key, None, None, None, None, "빼지 않음", round(a, 2), why])
    ta = sum(r["면적"] for r in led)
    tc = sum(r["코킹"] for r in led)
    tt = sum(r["면적"] for r in led if r["구분"] == "강화도어")
    out.append([f"합계(뺀 것): 강화도어 {tt:.2f}㎡ + 유리문 {ta - tt:.2f}㎡", None, None, None, None, round(ta, 2), round(tc, 2), None,
                round(sum(r["남김"] or 0 for r in led if r["방법"] == "못 가름(빼지 않음)"), 2) or None,
                f"{USER_D if res.get('door_on') else USER}. 같은 틀의 고정창(옆창·상부창) 유리를 남기는 것은 조정 세션의 해석"])
    return out
