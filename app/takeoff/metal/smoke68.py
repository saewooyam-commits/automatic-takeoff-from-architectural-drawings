"""v68 (p6): 범례 없는 평면도의 '배' 표시를 배연창으로 읽는다. rules '자료추정'.'배연창'.'평면표시_면적산출' (끄면 v67).
뜻: 도면명에 '배연' 이 든 면적산출 도면에 같은 '배' 표시와 '배연창' 글(유효면적 식)이 있을 때만.
수량: 창호 집계에 쓴 층 평면도의 '배' 수 × 그 도곽 층 수. 둘째 근거: 세대 타입 평면도마다 '배' 가 꼭 1개이고 세대수(일람표 수량으로 정한 값)와 같음.
둘이 같으면 확정, 아니면 참고값만 적고 수량을 비운다. 부호에는 잇지 않는다(타입마다 다른 창에 찍힘)."""
import re

BAE = re.compile(r"^\s*배\s*$")
UNIT_TITLE = re.compile(r"TYPE|타입|단위\s*세대", re.I)
NOT_UNIT = re.compile(r"면적|산출|설비|배관|전기|기계|소방|통신|마감|창호|일람")


def _marks(f):
    """장 안 '배' 글의 서로 다른 자리 수(같은 자리에 겹쳐 쓴 글은 하나)."""
    out = []
    for t in f.texts:
        if BAE.match(t.text or ""):
            r = 0.5 * max(t.size or 1, 1e-9)
            if not any(abs(t.cx - u.cx) <= r and abs(t.cy - u.cy) <= r for u in out):
                out.append(t)
    return len(out)


def plan_marks(frames, plan_counts, nolegend):
    """nolegend = [(장, 층 목록, '배' 글 목록)] (창호 집계 평면도 가운데 범례 없는 장). 반환 dict 또는 None."""
    if not nolegend:
        return None
    mean = None
    for f in frames:
        t_ = re.sub(r"\s", "", f.title or "")
        if re.search(r"배연창?.*면적|면적산출.*배연|배연.*산출", t_):
            tx = [t.text or "" for t in f.texts]
            if any(BAE.match(s) for s in tx) and any(re.search(r"배\s*연\s*창", s) for s in tx):
                mean = f
                break
    if mean is None:
        return None
    total = sum(len(b) * (len(fl) or 1) for _, fl, b in nolegend)
    detail = ", ".join(f"{(f.title or '').strip()} {len(b)}개×{len(fl) or 1}층" for f, fl, b in nolegend)
    per_unit = []
    for f in frames:
        if UNIT_TITLE.search(f.title or "") and not NOT_UNIT.search(f.title or ""):
            per_unit.append(_marks(f))       # 0개인 타입도 넣는다(그 타입에 배연창이 없으면 세대수와 곱할 수 없음)
    units = getattr(plan_counts, "unit_count", None)
    ok = all(fl for _, fl, _ in nolegend) and bool(units) and len(per_unit) >= 2 and all(n == 1 for n in per_unit) and units == total
    second = (f"세대 타입 평면도 {len(per_unit)}장의 '배' 가 각각 1개, 세대수 {units} = 평면 표시 합" if ok else
              f"둘째 근거 없음(세대 타입 평면도의 '배' {per_unit or '없음'}, 세대수 {units if units else '모름'}, 평면 표시 합 {total})")
    return {"n": total, "ok": ok, "detail": detail, "second": second, "mean": (mean.title or "").strip()}
