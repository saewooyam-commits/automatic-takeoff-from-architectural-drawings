"""v67: 일람표 한 칸에 내창 그림과 외창 그림을 나란히 그린 이중창(rules.json 자료추정.유리행.나란한안팎그림. 끄면 앞 버전과 같다).

이런 칸은 두 그림의 폭을 더한 값이 창 폭으로 읽힌다(1,800 + 1,800 → 3,600). 그 폭에 이중창 두 겹을 곱하면 유리가 네 배가 된다.
그림으로 다음을 모두 확인한 칸만 폭을 한 벌로 고치고(apply), 유리는 두 그림 모두(두 겹)로 낸다(twin.py):
  - 자기 그림 칸의 가로 전체 치수가 꼭 둘이고, 값이 같고, 서로 겹치지 않고, 합이 읽힌 창 폭과 같다.
  - 창 높이와 같은 세로 치수가 두 그림 쪽에 하나씩 있다.
  - 한 그림 위에는 '내창', 다른 그림 위에는 '외창'(외상창·외하창) 이라는 글이 있다.
못 미치면 고치지 않는다(앞 값). 폭을 고치지 못한 채 두 겹이 곱해지는 것은 twin.py 가 따로 막는다."""
import re

from . import derived as D

_IN = re.compile(r"[<(\[]?\s*내\s*창\s*[>)\]]?")
_OUT = re.compile(r"[<(\[]?\s*외\s*(?:상|하)?\s*창\s*[>)\]]?")
NOTE = "내창·외창을 나란히 그린 칸"


def on(rules):
    return D.v67_switch(rules, "나란한안팎그림")


def detect(it):
    """나란히 그린 내창·외창 그림 → {"width": 한 벌의 폭, "read": 읽힌 폭, "labels": (안, 밖 글)} 또는 None."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg or not it.width or not it.height:
        return None
    dims = []
    for d in getattr(sh, "dims", None) or ():
        if not (rg[0] <= d["tx"] <= rg[2] and rg[1] <= d["ty"] <= rg[3] and d.get("val")):
            continue
        try:
            float(d["val"])
            lo, hi = min(d["span"]), max(d["span"])
        except (TypeError, ValueError):
            continue
        k = 0 if d["o"] == "h" else 1
        if rg[k] - 1 <= lo and hi <= rg[k + 2] + 1:      # 치수선이 자기 칸 안에 있는 것만(글만 칸 안에 걸친 이웃 그림의 치수는 버린다)
            dims.append(d)
    hs = [(min(d["span"]), max(d["span"]), float(d["val"]), d["ty"]) for d in dims if d["o"] == "h"]
    tol = lambda a, b: 0.02 * (b - a)
    top = [q for q in hs if not any(p is not q and p[0] - tol(*p[:2]) <= q[0] and q[1] <= p[1] + tol(*p[:2]) and (p[1] - p[0]) > (q[1] - q[0]) * 1.2 for p in hs)]
    top = sorted(set(top))
    if len(top) != 2:
        return None
    a, b = top
    if abs(a[2] - b[2]) > 1 or abs(a[2] + b[2] - it.width) > 2 or a[1] > b[0] + tol(*a[:2]):
        return None                                # 값이 같고, 합이 읽힌 폭이고, 겹치지 않는다
    wa, wb = a[1] - a[0], b[1] - b[0]
    if abs(wa - wb) > 0.05 * wa:
        return None                                # 두 그림이 같은 크기로 그려져 있다
    mid = (a[1] + b[0]) / 2
    vd = [d for d in dims if d["o"] == "v" and abs(float(d["val"]) - it.height) <= 1]
    vx = [d["tx"] for d in vd]
    if not (any(x < mid for x in vx) and any(x > mid for x in vx)) and not (len(vx) >= 2 and max(vx) - min(vx) > 0.5 * wa):
        return None                                # 창 높이 치수가 두 그림 쪽에 하나씩(두 그림 사이에 적힌 치수는 어느 쪽 것인지 몰라, 서로 떨어진 치수 둘이면 받아들인다)
    y0, y1 = min(min(d["span"]) for d in vd), max(max(d["span"]) for d in vd)      # 그림의 세로 범위(높이 치수선)
    hfig = y1 - y0
    if b[0] - a[1] > 1.5 * max(wa, hfig):
        return None                                # 두 그림이 바로 옆에 붙어 있다(좁은 창은 그림 높이에 견준다: 칸 안 그림 간격은 창 폭과 상관없이 일정하게 그려진다)
    if max(max(d["span"]) for d in vd) - min(max(d["span"]) for d in vd) > 0.1 * hfig or abs(a[3] - b[3]) > 0.25 * hfig:
        return None                                # 두 그림이 같은 줄에 그려져 있다(위아래로 놓인 다른 창이 아니다)
    if not all(y0 - 0.8 * hfig <= q[3] <= y1 + 0.8 * hfig for q in (a, b)):
        return None                                # 가로 치수가 그 그림 곁에 있다
    side = lambda t: 0 if a[0] - tol(*a[:2]) <= t.cx <= a[1] + tol(*a[:2]) else 1 if b[0] - tol(*b[:2]) <= t.cx <= b[1] + tol(*b[:2]) else None
    ins, outs = set(), set()
    said = []
    for t in sh.texts:
        if not (rg[0] <= t.cx <= rg[2] and rg[1] <= t.cy <= rg[3]):
            continue
        if not (y0 - 0.6 * hfig <= t.cy <= y1 + 0.6 * hfig):
            continue                                # 그림 곁의 글만(사양표 줄의 '내창'·'외창' 은 그림 이름이 아니다)
        s = (t.text or "").strip()
        k = side(t)
        if k is None:
            continue
        if _IN.fullmatch(s):
            ins.add(k)
            said.append(s)
        elif _OUT.fullmatch(s):
            outs.add(k)
            said.append(s)
    if len(ins) != 1 or len(outs) != 1 or ins == outs:
        return None                                # 한 그림에는 내창, 다른 그림에는 외창
    return {"width": int(round(a[2])) if abs(a[2] - round(a[2])) < 1e-6 else a[2], "read": it.width, "labels": tuple(dict.fromkeys(said))}


def say(p):
    return f"{NOTE}({' · '.join(p['labels'])}): 읽힌 폭 {p['read']:,.0f} 은 두 그림의 합, 창 한 벌의 폭은 {p['width']:,.0f}"


def apply(items, rules, log=print):
    """나란히 그린 칸의 창 폭을 한 벌로 고친다(it.inout_pair 에 근거를 남긴다). run_dxf 바로 뒤에서 부른다. 고친 부호 목록."""
    if not on(rules):
        return []
    done = []
    for it in items:
        if getattr(it, "inout_pair", None) or getattr(it, "pieces", None) or getattr(it, "mini_parent", None):
            continue
        try:
            p = detect(it)
        except Exception as ex:                    # 한 부호가 오류를 내면 그 부호만 앞 값
            log(f"나란한 내창·외창 그림 판독 오류 {it.code}: {type(ex).__name__} {ex}")
            continue
        if not p:
            continue
        try:                                       # 글과 메모를 다 만든 뒤에 한꺼번에 바꾼다. 오류가 나면 그 부호는 그대로
            notes = list(getattr(it, "notes", None) or []) + [f"{say(p)} 로 고침 — 폭 확인"]
            width = p["width"]
            if not isinstance(width, (int, float)) or isinstance(width, bool) or not 0 < width < it.width:
                raise ValueError("한 벌의 폭이 읽힌 폭보다 작은 수가 아님")
        except Exception as ex:
            log(f"나란한 내창·외창 그림 고치기 오류 {it.code}(이 부호만 앞 값 그대로): {type(ex).__name__} {ex}")
            continue
        it.inout_pair, it.width, it.notes = dict(p, fixed=True), width, notes
        done.append(it)
    if done:
        log("내창·외창을 나란히 그린 칸의 폭을 한 벌로 고침: " + ", ".join(f"{it.code} {it.inout_pair['read']:,.0f} → {it.width:,.0f}" for it in done))
    return done
