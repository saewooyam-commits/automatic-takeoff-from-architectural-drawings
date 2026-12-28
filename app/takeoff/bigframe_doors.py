"""v62: 큰 틀 일람표 그림 안의 외여닫이 유리문 문짝과, 같은 그림을 두 번 놓은 그림 줄을 읽는다.

도면을 다시 읽지 않고 장(Sheet)의 선·글·치수·잘라 넣은 블록 기록과, 유리 칸 읽기(glass_review.pane_evidence)를 불러 쓴다.
쓰는 곳(rules '자료추정'.'유리문'.'큰틀문짝' 이 켜져 있을 때만, 끄면 v61 과 같음):
  - once: 같은 그림을 두 번 놓은 구간을 폭에서 한 번만 센다(glass_review.once_of → frameless·_check_extent). 새 근거가 모자라거나(블록 하나 안의 두 줄,
    그 밖의 글·선만 다름, 여러 쌍) 도면 폭이 둘 다 창으로 적은 값이면 v60 판정 그대로 둔다. 막는 것은 치수 값이나 유리 기호·F 가 다르거나 일부만 겹치거나 다른 자리일 때.
  - attach: 유리 범위 검산은 통과했으나 문짝을 못 뺀 부호에서 문짝을 확인해 ev.big 에 둔다 → tempered_glass.apply 가 유리 줄에서 뺀다.
    도어일람표 원래 줄과 수·규격이 같고, 남은 고정창 칸을 모두 나눌 수 있고, 그 칸들에 문·개폐 글이 없고 F 없는 칸에는 유리 기호·치수 말고 다른 글이나 떠 있는 선이 없을 때만. 유리주위코킹은 따로 판정한다(tempered_glass._caulk58).
    명칭이 고정창이고 모든 칸이 고정 칸인 부호는 사양 글에 문 표기가 있어도 고정창으로 표시한다(면적 그대로).
문이 평면도의 어느 벽에 있는지는 대조하지 않는다.

근거는 docs/조사_v62_큰틀문짝/조사.md (Q현장 일람표 문짝 66개)의 그림 모양이고, 문 규격 숫자는 넣지 않는다(폭·높이는 치수 글에서).
조건 하나라도 확인하지 못하면 그 문짝은 까닭과 함께 '보류'이고, 문짝 하나라도 보류면 그 부호 전체가 보류다.
"""
import re
from collections import Counter

from . import derived as D
from . import glass_review as G
from . import known_words as KW
from . import pieces as PC

TOL = 3                # 같은 자리로 보는 여유(mm). Q현장 문짝의 사선 끝·틀 선·치수 끝은 0.1 안에서 맞는다
FULL = 0.95            # 선이 문짝 높이(폭)를 '다 덮는다'고 보는 비율
SAME_BOX = 30          # 두 판독의 문짝 치수 상자를 같은 자리로 보는 여유(치수 끝이 두 줄 틀 가운데인 그림 ±30)
NO_ROW = "도어일람표에 이 부호의 줄이 없음"
OPENING = re.compile(r"개\s*폐|열\s*림|배\s*연|환\s*기|프로젝트|루\s*버|SWING|OPEN", re.I)      # 고정창이 아닐 수 있는 글
SINGLE = re.compile(r"외\s*여\s*닫\s*이\s*문")
DIM_TEXT = re.compile(r"[\d.,\s]+(?:mm)?", re.I)                    # 치수 숫자
MORE_DOOR = re.compile(r"도\s*아|출\s*입|피\s*난|비\s*상\s*구|잠\s*금|EXIT|ENTRANCE", re.I)
NOT_SINGLE = re.compile(r"[양쌍]\s*여\s*닫\s*이|양\s*개|자\s*동\s*문|미\s*닫\s*이|미\s*서\s*기|접\s*이|폴\s*딩|슬\s*라\s*이\s*딩|회\s*전\s*문", re.I)


def on(rules):
    """rules '자료추정'.'유리문'.'큰틀문짝'. 없으면 꺼짐(v61 과 같음)."""
    door = ((rules or {}).get("자료추정", {}) or {}).get("유리문", {}) or {}
    return bool(door.get("큰틀문짝", False))


# ---------------------------------------------------------------- 그림 줄과 부분 치수
def _leaf_rows(sh, region):
    """그림 줄마다 가장 잘게 나뉜 가로 치수. 반환 [dict(y=치수 줄 아래 끝, leaves=[(왼, 오른, 값)], bad=[서로 겹친 치수 글])] (위 줄부터).
    glass_review._dim_groups 의 앞부분과 같은 방법이다(세로로 1,500 넘게 떨어진 치수는 다른 그림 줄). 전체 치수와 맞는지는 보지 않는다:
    전체 치수가 어긋난 그림(Q현장 SSD-31)에서도 문짝 자리는 읽어 두기 위해서다. 부호 폭 검산은 유리 범위 검산이 따로 한다."""
    dims = sorted((d for d in sh.dims or [] if d.get("o") == "h" and G._inside(d["tx"], d["ty"], region) and d["val"] > 0), key=lambda d: d["ty"])
    bands = []
    for d in dims:
        if bands and d["ty"] - bands[-1][-1]["ty"] <= 1500:
            bands[-1].append(d)
        else:
            bands.append([d])
    out = []
    for band in bands:
        sp = [(min(d["span"]), max(d["span"]), d["val"]) for d in band]
        fine = [s for s in sp if not any(o is not s and o[0] >= s[0] - 2 and o[1] <= s[1] + 2 and o[1] - o[0] < s[1] - s[0] - 2 for o in sp)]
        leaves, bad = [], []
        for s in sorted(fine):
            if leaves and abs(s[0] - leaves[-1][0]) <= 2 and abs(s[1] - leaves[-1][1]) <= 2:
                if abs(s[2] - leaves[-1][2]) > 1:
                    bad.append(f"같은 구간의 치수 글이 {leaves[-1][2]:g}·{s[2]:g} 로 다름")
                continue
            if leaves and s[0] < leaves[-1][1] - 2:
                bad.append(f"부분 치수 {leaves[-1][2]:g}·{s[2]:g} 가 서로 겹침")
            leaves.append(s)
        out.append({"y": max(d["ty"] for d in band), "leaves": leaves, "bad": bad})
    return out


def _frame_of(sh, x, y, height):
    """치수 줄 y 아래, 가로 자리 x(치수 끝) 창틀 세로선의 (위, 아래). 치수 끝이 두 줄 틀 가운데면 옆 선."""
    return G._vcover(sh, x, y, y + height + 3000) or G._vcover(sh, x, y, y + height + 3000, tol=G.END_TOL)


def _row_frame(sh, row, height):
    """그림 줄의 창틀 (위, 아래): 높이가 부호 높이와 같은 치수 끝 세로선이 모두 같은 자리일 때만. 아니면 None."""
    got = [c for a, b, _ in row["leaves"] for x in (a, b) if (c := _frame_of(sh, x, row["y"], height)) and abs(c[1] - c[0] - height) <= 5]
    if not got or any(abs(c[k] - got[0][k]) > 5 for c in got for k in (0, 1)):
        return None
    return got[0]


# ---------------------------------------------------------------- (가) 같은 그림을 두 번 놓았는가
def _to_block(c, x, y):
    s, b = c["screen"], c["block"]
    return b[0] + (x - s[0]) * (b[2] - b[0]) / (s[2] - s[0]), b[1] + (s[3] - y) * (b[3] - b[1]) / (s[3] - s[1])


def _scale(c):
    """블록 1 이 화면 몇 mm 인가(삽입 배율). 1/1000 로 그려 1,000배로 넣은 블록이면 1000."""
    s, b = c["screen"], c["block"]
    return max((s[2] - s[0]) / (b[2] - b[0]), (s[3] - s[1]) / (b[3] - b[1]))


def _place(sh, box):
    """화면의 네모 box = (왼, 위, 오른, 아래)를 보여 주는 잘라 넣은 블록 하나. 반환 (기록, '') 또는 (None, 까닭).
    회전·반전·가로세로 다른 배율, 네모가 아니거나 뒤집힌 잘림, 그것을 모르는 기록, 둘 이상에 걸친 자리는 쓰지 않는다."""
    clips = list(getattr(sh, "clips", None) or [])
    if not clips:
        return None, "잘라 넣은 블록 기록 없음"
    near = [c for c in clips if min(c["screen"][2], box[2]) - max(c["screen"][0], box[0]) > TOL
            and min(c["screen"][3], box[3]) - max(c["screen"][1], box[1]) > TOL]
    if not near:
        return None, "잘라 넣은 블록 안에 있지 않음"
    if len(near) > 1:
        return None, f"잘라 넣은 블록 {len(near)}개에 걸쳐 있어 어느 것인지 하나로 못 정함"
    c = near[0]
    s, b = c["screen"], c["block"]
    if not (s[0] - TOL <= box[0] and box[2] <= s[2] + TOL and s[1] - TOL <= box[1] and box[3] <= s[3] + TOL):
        return None, "구간이 잘림 범위 밖으로 나감"
    if c.get("turn") is None or c.get("shape") is None:
        return None, "블록의 회전·반전이나 잘림 모양을 모름"
    if c["turn"]:
        return None, "블록이 회전·반전됐거나 가로세로 배율이 다름"
    if c["shape"] != "rect":
        return None, "뒤집힌 잘림" if c["shape"] == "inverted" else "네모가 아닌 잘림"
    if min(s[2] - s[0], s[3] - s[1], b[2] - b[0], b[3] - b[1]) <= 0:
        return None, "잘림 범위의 크기를 모름"
    return c, ""


def _inside_lines(sh, box, c):
    """네모 안의 선을 블록 좌표로: (세로선, 가로선, 사선) 목록. 네모 밖으로 나가는 세로·가로 부분은 자른다."""
    x0, y0, x1, y1 = box
    v = [(x, max(lo, y0), min(hi, y1)) for x, lo, hi in G.vruns(sh, x0 - TOL, x1 + TOL) if min(hi, y1) - max(lo, y0) > TOL]
    h = [(y, max(lo, x0), min(hi, x1)) for y, lo, hi in G.hruns(sh, y0 - TOL, y1 + TOL) if min(hi, x1) - max(lo, x0) > TOL]
    d = [s for s in sh.segments if abs(s[0] - s[2]) > 5 and abs(s[1] - s[3]) > 5
         and all(x0 - TOL <= px <= x1 + TOL and y0 - TOL <= py <= y1 + TOL for px, py in ((s[0], s[1]), (s[2], s[3])))]
    vb = [_to_block(c, x, lo) + _to_block(c, x, hi)[1:] for x, lo, hi in v]
    hb = [_to_block(c, lo, y)[::-1] + _to_block(c, hi, y)[:1] for y, lo, hi in h]
    db = [tuple(z for p in sorted((_to_block(c, s[0], s[1]), _to_block(c, s[2], s[3]))) for z in p) for s in d]
    return vb, hb, db


def _match(p, q, tol):
    """두 선 목록(블록 좌표)이 서로 빠짐없이 짝지어지는가(겹쳐 그린 같은 선은 한 번으로). tol = 여유(블록 단위)."""
    return all(any(all(abs(a - b) <= tol for a, b in zip(s, o)) for o in w) for u, w in ((p, q), (q, p)) for s in u)


def _door_word(s):
    """문·개폐·문 철물을 뜻하는 글인가(글자 사이 띄어쓰기는 상관없음)."""
    from .metal.jaryo3 import SLIDE_RE
    return any(r.search(t) for t in (s, re.sub(r"\s", "", s)) for r in (G.DOOR, G.DOOR_HW, OPENING, NOT_SINGLE, MORE_DOOR, SLIDE_RE))


def _same_order(a, b):
    """두 구간의 유리 기호·F [(글, 가운데 높이, 글자 높이)] 가 위에서부터 같은 순서인가. 같은 글끼리 위에서부터 짝지은 뒤 어느 두 글이라도 위아래가
    뒤바뀌었으면 다름. 두 구간 모두 글자 높이 안에서 나란한 글은 위아래를 정하지 않는다."""
    pair = [(p, q) for s in {t[0] for t in a} for p, q in zip(*(sorted((t for t in z if t[0] == s), key=lambda t: t[1]) for z in (a, b)))]
    for i, (p, q) in enumerate(pair):
        for u, w in pair[i + 1:]:
            d, e = p[1] - u[1], q[1] - w[1]
            if p[0] != u[0] and d * e < 0 and max(abs(d), abs(e)) > max(p[2], u[2]):
                return False
    return True


def _differ(sh, p, q):
    """블록 안 같은 자리인 두 구간의 그림이 서로 다른 점. 반환 ('', '') 같음 / ('hold', 까닭) 치수 값이나 유리 기호·고정 표시(F)의 구성·위아래 순서가 다름
    (한 번만 셀 수 없음) / ('unknown', 까닭) 그 밖의 글이나 선이 다름(무엇을 뜻하는지 가리지 않고, 새 근거로 쓰지 않음)."""
    if abs(p["val"] - q["val"]) > 1:
        return "hold", f"두 줄의 치수 글이 다름({p['val']:g}·{q['val']:g})"
    marks, rest = [], []
    for o in (p, q):
        x0, y0, x1, y1 = o["box"]
        ts = [(re.sub(r"\s", "", v.text).upper(), v.cy, v.y1 - v.y0) for v in sh.texts if x0 - 2 <= v.cx <= x1 + 2 and y0 - 5 <= v.cy <= y1 + 5]
        marks.append([t for t in ts if G.GLAZING.fullmatch(t[0]) or G.FIX.fullmatch(t[0])])
        rest.append([t for t in ts if t not in marks[-1]])

    def say(ts):
        return "·".join(sorted(t[0] for t in ts)) or "없음"
    if say(marks[0]) != say(marks[1]):
        return "hold", f"두 줄의 그 구간에 적힌 유리 기호·고정 표시가 다름({say(marks[0])} / {say(marks[1])})"
    if not _same_order(*marks):
        return "hold", "두 줄의 그 구간에 적힌 유리 기호·고정 표시의 위아래 순서가 다름"
    if say(rest[0]) != say(rest[1]):
        return "unknown", f"두 줄의 그 구간에 적힌 그 밖의 글이 다름({say(rest[0])} / {say(rest[1])})"
    for name, a, b in zip(("세로선", "가로선", "사선"), *(_inside_lines(sh, o["box"], o["clip"]) for o in (p, q))):
        if not _match(a, b, TOL / _scale(p["clip"])):
            return "unknown", f"두 줄의 그 구간에 그려진 {name}이 다름"
    return "", ""


def twice(sh, region, height):
    """그림 줄이 여럿인 그림에서, 서로 다른 줄의 치수 구간이 같은 원본 블록의 같은 자리인가(지시서 1~5항).
    반환 dict(state, why, pairs=[dict(kind='same'|'partial', a, b, differ=(정도, 까닭))], leaves=[dict(row, i, val, box, at=(블록 이름, 왼, 오른, 아래, 위), why)]).
    state: 'one' 그림 줄 하나 / 'noinfo' 블록 정보 없음(v60 여섯 조건 그대로) / 'unknown' 자리를 못 정했거나 그 밖의 글·선만 다름(새 근거로 안 씀)
           / 'distinct' 모두 다른 구간 / 'partial' 일부만 겹침(보류) / 'hold' 같은 자리이나 조건이 모자람(보류) / 'same' 한 번만 셀 구간 하나."""
    rows = _leaf_rows(sh, region)
    out = {"state": "one", "why": "", "pairs": [], "leaves": []}
    if len(rows) < 2:
        return out
    if not getattr(sh, "clips", None):
        return dict(out, state="noinfo", why="잘라 넣은 블록 기록 없음")
    for ri, row in enumerate(rows):
        fr = _row_frame(sh, row, height)
        for i, (a, b, val) in enumerate(row["leaves"]):
            q = {"row": ri, "i": i, "last": i == len(row["leaves"]) - 1, "val": val, "box": None, "clip": None, "at": None, "why": ""}
            out["leaves"].append(q)
            if fr is None:
                q["why"] = "그 그림 줄의 창틀 위·아래를 하나로 못 정함"
                continue
            q["box"] = (a, fr[0], b, fr[1])
            q["clip"], q["why"] = _place(sh, q["box"])
            if q["clip"]:
                (x0, y1), (x1, y0) = _to_block(q["clip"], a, fr[0]), _to_block(q["clip"], b, fr[1])
                q["at"] = (q["clip"]["name"], x0, x1, y0, y1)
    L = out["leaves"]
    lost = [q for q in L if q["at"] is None]
    if len(lost) == len(L) and all(q["why"] == "잘라 넣은 블록 안에 있지 않음" for q in lost):
        return dict(out, state="noinfo", why="그림이 잘라 넣은 블록이 아님")
    got = [q for q in L if q["at"]]
    if any(p["clip"] is q["clip"] and p["row"] != q["row"] for p in got for q in got):
        # 잘린 블록 하나(장 전체를 자른 외부참조, 그림을 통째로 넣은 블록) 안에 두 줄이 다 있으면 자리는 언제나 다르다 → 비교해도 뜻이 없음
        return dict(out, state="unknown", why="두 그림 줄이 잘라 넣은 블록 하나 안에 같이 있어 자리를 맞댈 수 없음")
    ks = [_scale(q["clip"]) for q in got]
    if ks and max(ks) > 1.001 * min(ks):
        return dict(out, state="unknown", why="그림 줄마다 블록을 넣은 배율이 달라 자리를 맞대지 못함")
    blocks = {(q["at"][0], q["clip"].get("xref")) for q in got}
    for i, p in enumerate(got):
        for q in got[i + 1:]:
            if len(blocks) > 1 or p["clip"] is q["clip"]:
                continue
            a, b, tol = p["at"], q["at"], TOL / _scale(p["clip"])      # 여유 TOL 은 화면 mm
            if min(a[2], b[2]) - max(a[1], b[1]) <= tol or min(a[4], b[4]) - max(a[3], b[3]) <= tol:
                continue                                          # 가로나 세로 자리가 다름 = 다른 구간
            same = all(abs(a[k] - b[k]) <= tol for k in (1, 2, 3, 4))
            out["pairs"].append({"kind": "same" if same else "partial", "a": p, "b": q, "differ": _differ(sh, p, q) if same else ("", "")})
    if lost:
        return dict(out, state="unknown", why="; ".join(dict.fromkeys(f"{q['row'] + 1}째 줄 {q['val']:g}: {q['why']}" for q in lost)))
    if len(blocks) > 1:
        return dict(out, state="unknown", why="그림 줄마다 원본 블록이 달라 자리를 맞대지 못함(" + ", ".join(sorted(b for b, _ in blocks)) + ")")
    part = [w for w in out["pairs"] if w["kind"] == "partial"]
    if part:
        return dict(out, state="partial", why="블록 안에서 일부만 겹치는 구간: " + ", ".join(f"{w['a']['val']:g}·{w['b']['val']:g}" for w in part))
    if not out["pairs"]:
        return dict(out, state="distinct", why="두 줄의 구간이 블록 안에서 모두 다른 자리")
    n = len(out["pairs"])
    w = next((w for w in out["pairs"] if w["b"]["row"] == w["a"]["row"] + 1 and w["a"]["last"] and w["b"]["i"] == 0), None)
    if w is None:
        return dict(out, state="hold", why=("블록 안 같은 자리" + (f"인 구간이 {n}쌍" if n > 1 else "")) + "이나 앞줄 끝과 다음 줄 처음이 아님")
    if w["differ"][0]:
        return dict(out, state=w["differ"][0], why=w["differ"][1])
    if n > 1:
        return dict(out, state="unknown", why=f"블록 안 같은 자리인 구간이 {n}쌍이라 어느 것을 한 번만 셀지 못 정함")
    return dict(out, state="same", why=f"구간 {w['a']['val']:g} 은 같은 그림을 두 번 놓은 것(블록 안 같은 자리)")


def once(sh, region, width, height):
    """twice 의 결과를 폭 검산에 쓸 판정으로 바꾼다. 반환 dict(state, why, …). state:
    'v60' 새 근거 없음(v60 여섯 조건과 확인 표시 그대로) / 'apart' 모두 다른 구간(여섯 조건을 만족해도 한 번으로 세지 않음) / 'hold' 보류
    / 'once' 한 번만 센다 — 그 구간이 자기 전체 치수로 따로 있고, 빼면 그림 치수의 합이 부호 폭과 같을 때만.
    그림 치수의 합이 이미 부호 폭과 같으면 도면이 둘 다 창이라고 적은 것이므로 'v60' 이고, 겹친 구간의 쌍만 both 에 남긴다(메모는 both_note).
    'once' 의 나머지 값: dup=[glass_extent 의 skip 꼴] 폭에서 뺄 조각, kept 남긴 쪽(같은 꼴, 종류 'ex'), seen=[(자리, 그 줄 치수 y)] 두 곳, note 메모 글."""
    tw = twice(sh, region, height)
    if tw["state"] == "distinct":
        return {"state": "apart", "why": tw["why"]}
    groups, problems = G._dim_groups(sh, region) if tw["pairs"] else (None, None)
    total = sum(g["total"] for g in groups or [])
    if groups and not problems and abs(total - width) <= 2:
        return {"state": "v60", "why": f"그림 치수의 합이 이미 부호 폭 {width:,.0f} 과 같음", "both": tw["pairs"], "width": width}
    if tw["state"] in ("one", "noinfo", "unknown"):
        return {"state": "v60", "why": tw["why"]}
    if tw["state"] != "same":
        return {"state": "hold", "why": tw["why"]}
    if not groups or problems:
        return {"state": "v60", "why": "치수 묶음을 읽지 못함"}         # 치수 묶음 문제는 부르는 쪽이 따로 적는다
    w = tw["pairs"][0]
    val = w["a"]["val"]

    def alone(q):
        return next((g for g in groups if g["band"] == q["row"] and abs(g["l"] - q["box"][0]) <= 2 and abs(g["r"] - q["box"][2]) <= 2), None)
    hit = [(g, o) for g, o in ((alone(w["a"]), w["b"]), (alone(w["b"]), w["a"])) if g]
    if not hit:
        return {"state": "hold", "why": f"같은 그림을 두 번 놓은 구간 {val:,.0f} 이 두 줄 모두 전체 치수 안에 있어 폭에서 따로 뺄 수 없음"}
    g, keep = hit[0]
    if abs(total - g["total"] - width) > 2:
        return {"state": "hold", "why": f"같은 그림을 두 번 놓은 구간 {val:,.0f} 을 한 번만 세면 그림 치수 합 {total - g['total']:,.0f} 이 부호 폭 {width:,.0f} 과 다름"}
    ys = {q["band"]: q["y"] for q in groups}
    b = keep["box"]
    return {"state": "once", "why": "", "dup": [(g["l"], None, g["r"], None, g["total"], "dup", g["y"], g["band"])],
            "kept": (b[0], b[1], b[2], b[3], val, "ex", ys[keep["row"]], keep["row"]), "seen": [(q["box"], ys[q["row"]]) for q in (w["a"], w["b"])],
            "note": f"{w['a']['row'] + 1}째 줄 끝과 {w['b']['row'] + 1}째 줄 처음의 구간 {val:,.0f}: 같은 그림을 두 번 놓은 것(블록 안 같은 자리), 폭에 한 번만 셈"}


# ---------------------------------------------------------------- (나) 문짝
def _on_line(p, a, b, tol=TOL):
    """점 p 가 선분 a~b 위에 있는가(여유 tol)."""
    n = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
    return (abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) <= tol * n
            and all(min(a[k], b[k]) - tol <= p[k] <= max(a[k], b[k]) + tol for k in (0, 1)))


def _ends(d):
    """사선 (왼, 위, 오른, 아래, 오른쪽으로 내려가는가)의 왼쪽 끝과 오른쪽 끝."""
    return ((d[0], d[1]), (d[2], d[3])) if d[4] else ((d[0], d[3]), (d[2], d[1]))


def _diagonals(sh, region):
    """그림 안 사선 (왼, 위, 오른, 아래, 오른쪽으로 내려가는가). 겹쳐 그린 것은 하나로, 끊긴 것은 잇는다. X표의 두 대각선은 뺀다."""
    out = []
    for x, y, a, b in sh.segments:
        if abs(x - a) <= 5 or abs(y - b) <= 5 or not (G._inside(x, y, region) and G._inside(a, b, region)):
            continue
        d = (min(x, a), min(y, b), max(x, a), max(y, b), (a - x) * (b - y) > 0)
        if not any(d[4] == o[4] and all(abs(d[k] - o[k]) <= TOL for k in range(4)) for o in out):
            out.append(d)
    out = G._merge_diag(out)
    out = [d for i, d in enumerate(out) if not any(j != i and (e[2] - e[0], j) > (d[2] - d[0], i) and all(_on_line(p, *_ends(e)) for p in _ends(d))
                                                   for j, e in enumerate(out))]      # 더 긴 사선 위에 겹쳐 그린 조각
    xs = G.xmark_list(sh, region, True)
    return [d for d in out if not any(all(abs(d[k] - x[k]) <= 5 for k in range(4)) for x in xs)]


def _vees(diag):
    """옆으로 누운 V: 위아래 두 사선이 좌우 끝이 같고 꼭짓점 하나를 같이 쓴다. 반환 (목록, 짝 없는 사선).
    V = dict(x0, x1, top, apex_y, bot, apex='오'|'왼'(꼭짓점 쪽), d=두 사선)."""
    out, used = [], set()
    for i, u in enumerate(diag):
        for j, w in enumerate(diag):
            if i == j or u[4] == w[4] or abs(u[0] - w[0]) > TOL or abs(u[2] - w[2]) > TOL or abs(u[3] - w[1]) > TOL:
                continue
            out.append({"x0": (u[0] + w[0]) / 2, "x1": (u[2] + w[2]) / 2, "top": u[1], "apex_y": (u[3] + w[1]) / 2, "bot": w[3],
                        "apex": "오" if u[4] else "왼", "d": (u, w)})
            used |= {i, j}
    return sorted(out, key=lambda v: (v["bot"], v["x0"])), [d for k, d in enumerate(diag) if k not in used]


def _stile(sh, x, side, y0, y1):
    """문짝 옆 세로틀: V 끝 x 자리의 안쪽 선과 그 바깥(side = -1 왼쪽, 1 오른쪽)에서 가장 가까운 선. 둘 다 문짝 높이를 다 덮는 선만.
    반환 (안쪽 선 또는 None, 바깥 선 또는 None(홑선))."""
    full = [p for p, lo, hi in G.vruns(sh, x - G.MULLION - TOL, x + G.MULLION + TOL) if min(hi, y1) - max(lo, y0) >= FULL * (y1 - y0)]
    ins = [p for p in full if abs(p - x) <= TOL]
    if not ins:
        return None, None
    out = [p for p in full if G.GAP_TOL < (p - x) * side <= G.MULLION]
    return min(ins, key=lambda p: abs(p - x)), min(out, key=lambda p: abs(p - x)) if out else None


def _across(sh, y0, y1, x0, x1):
    """y0~y1 에서 문짝 폭을 다 덮는 가로선 자리."""
    return [y for y, lo, hi in G.hruns(sh, y0, y1) if min(hi, x1) - max(lo, x0) >= FULL * (x1 - x0)]


def handle(sh, v):
    """문짝 안의 ㄴ자 손잡이: 떠 있는 가로 막대와, 벌어진 쪽(꼭짓점 반대쪽) 끝에서 위로 꺾인 짧은 다리. 반환 (왼, 위, 오른, 아래) 또는 None.
    Q현장 문짝 66개가 모두 이 모양이다(막대 440~530, 다리 130, 바닥에서 785~915, 벌어진 쪽 틀에서 85~115). 네모(두 끝이 다 꺾임)·홀로 있는 막대는 아니다."""
    x0, x1, y0, y1 = v["x0"], v["x1"], v["top"], v["bot"]
    w, h = x1 - x0, y1 - y0
    left = v["apex"] == "오"                                       # 벌어진 쪽이 왼쪽
    for y, lo, hi in G.hruns(sh, y0 + 0.2 * h, y1 - 0.2 * h):
        if lo <= x0 + G.GAP_TOL or hi >= x1 - G.GAP_TOL or hi - lo < 0.3 * w:
            continue
        near, far = (lo, hi) if left else (hi, lo)
        if abs(near - (x0 if left else x1)) > 0.25 * w:
            continue

        def drop(x):
            """막대 끝에서 아래로, 위로 이어진 세로선 길이."""
            r = [(q - y, y - p) for _, p, q in G.vruns(sh, x - TOL, x + TOL) if p <= y + TOL and q >= y - TOL]
            return max([d for d, _ in r] or [0]), max([u for _, u in r] or [0])
        (dn, un), (df, uf) = drop(near), drop(far)
        if 0.1 * (hi - lo) <= un < hi - lo and dn <= TOL and max(df, uf) < 0.5 * un and y - un > y0 + G.GAP_TOL:
            return lo, y - un, hi, y
    return None


def _text_why(sh, box):
    """문짝 칸에 유리 기호 말고 다른 글이 있는가(고정 표시·불투명 재료·모르는 글). 반환 까닭 또는 ''."""
    for t in sh.texts:
        s = (t.text or "").strip()
        if not s or not (box[0] < t.cx < box[2] and box[1] < t.cy < box[3]) or G.GLAZING.fullmatch(s):
            continue
        if G.FIX.fullmatch(s):
            return f"문짝 칸에 고정 표시 '{s}' 가 있음"
        if G.OTHER_MAT.search(s) or G.XF_TEXT.search(s):
            return f"문짝 칸에 유리가 아닌 재료 글 '{s}' 이 있음"
        return f"문짝 칸에 유리 기호가 아닌 글 '{s}' 이 있음(재료인지 확인 못 함)"
    return ""


def _runs(row, skip):
    """부분 치수를 뺄 구간(X표)·빈틈에서 끊은 토막 [(구간 목록, 끝인가)]."""
    out = []
    for q in row["leaves"]:
        if any(abs(q[0] - e[0]) <= 25 and abs(q[1] - e[2]) <= 25 and G._same_row(e, row) for e in skip):
            out.append(None)
        elif out and out[-1] and abs(q[0] - out[-1][-1][1]) <= 2:
            out[-1].append(q)
        else:
            out.append([q])
    return [(r, True) for r in out if r]


def _read_one(sh, region, v, rows, vees, skip, cache, height):
    """V 하나를 문짝으로 읽는다. 반환 dict(… 읽은 값, fails=[(조건, 까닭)])."""
    x0, x1, y0, y1 = v["x0"], v["x1"], v["top"], v["bot"]
    q = {k: v[k] for k in ("x0", "x1", "top", "apex_y", "bot", "apex")}
    q.update(row=None, left=None, right=None, rail=None, handle=None, hdim=None, vdim=None, mark=None, pane=None, above=[], w=None, h=None, fails=[])

    def no(cond, why):
        q["fails"].append((cond, why))
    if not 0.35 <= (v["apex_y"] - y0) / max(y1 - y0, 1) <= 0.65:
        no("사선", "꼭짓점이 문짝 높이의 가운데쯤에 있지 않음")
    # 세로틀
    q["left"], q["right"] = _stile(sh, x0, -1, y0, y1), _stile(sh, x1, 1, y0, y1)
    for name, s, side in (("왼쪽", q["left"], "왼"), ("오른쪽", q["right"], "오")):
        if s[0] is None:
            no("세로틀", ("꼭짓점" if side == v["apex"] else "벌어진 두 끝") + f"이 {name} 세로틀 선에 닿지 않음")
    # 이 문의 그림 줄: 바로 위에 있는 치수 줄
    above = [i for i, r in enumerate(rows) if r["y"] < y0]
    row = rows[above[-1]] if above else None
    q["row"] = above[-1] if above else None
    # 바닥과 가로틀
    fr = _row_frame(sh, row, height) if row else None
    raised = bool(fr) and abs(fr[1] - y1) > TOL                  # 그림 줄의 바닥에서 떨어진 사선(환기창, 유리 칸까지만 그린 문)
    if raised:
        no("바닥", f"사선 아래 끝이 그 그림 줄의 바닥에서 {abs(fr[1] - y1):.0f} 떨어짐")
    elif not _across(sh, y1 - TOL, y1 + TOL, x0, x1):
        no("바닥", "사선 아래 끝 자리에 바닥선이 없음")
    under = _across(sh, y0 - TOL, y0 + TOL, x0, x1)
    if not under:
        no("가로틀", "사선 위 끝 자리에 가로틀 선이 없음")
    else:
        up = _across(sh, y0 - G.H_MEMBER - G.WOBBLE, y0 - G.GAP_TOL, x0, x1)
        q["rail"] = (max(up) if up else min(under), max(under))    # (윗선, 아랫선). 홑선이면 같은 값
    # 폭 치수
    hold = [d for d in (row["leaves"] if row else []) if d[0] <= x0 + TOL and d[1] >= x1 - TOL]
    if not row or not hold:
        no("폭 치수", "이 문짝을 재는 폭 치수가 없음")
    elif len(hold) > 1:
        no("폭 치수", "이 문짝에 폭 치수가 둘 이상 겹침(" + "·".join(f"{d[2]:g}" for d in hold) + ")")
    else:
        a, b, val = hold[0]
        q["hdim"] = (val, a, b)
        more = [o for o in vees if o is not v and abs(o["bot"] - y1) <= G.CELL_GAP and min(o["x1"], b) - max(o["x0"], a) > TOL]
        if more:
            no("폭 치수", f"폭 치수 {val:g} 이 열림 표시 {len(more) + 1}개에 걸침")
        if abs(b - a - val) > 2:
            no("폭 치수", f"폭 치수 {val:g} 의 글과 치수선 길이({b - a:.0f})가 다름")
        for name, end, s, side in (("왼쪽", a, q["left"], -1), ("오른쪽", b, q["right"], 1)):
            if s[0] is None:
                continue
            out = s[1] if s[1] is not None else s[0]
            if not min(s[0], out) - TOL <= end <= max(s[0], out) + TOL:
                no("폭 여유", f"폭 치수 {val:g} 의 {name} 끝이 문틀 선에서 벗어남(안쪽 선에서 {abs(end - s[0]):.0f}"
                   + (f", 바깥 선까지는 {abs(out - s[0]):.0f})" if s[1] is not None else ", 바깥 선 없음)"))
        q["w"] = round(val)
    # 높이 치수: 이 문의 바닥에서 시작해 이 문의 가로틀 윗선에서 끝나는 세로 치수
    if q["rail"]:
        base = [d for d in sh.dims or [] if d.get("o") == "v" and G._inside(d["tx"], d["ty"], region) and abs(max(d["span"]) - y1) <= TOL]
        hit = [d for d in base if abs(min(d["span"]) - q["rail"][0]) <= TOL]
        if hit:
            d = hit[0]
            q["vdim"] = (d["val"], d["tx"], min(d["span"]), max(d["span"]))
            q["h"] = round(d["val"])
            if abs(max(d["span"]) - min(d["span"]) - d["val"]) > 2 or len({round(e["val"]) for e in hit}) > 1:
                no("높이 치수", "높이 치수의 글과 치수선 길이가 다르거나 같은 자리의 치수가 서로 다름")
        elif not raised:                                          # 바닥에서 떨어진 사선은 위의 까닭만(바닥에서 재는 치수가 맞을 수 없음)
            no("높이 치수", ("바닥" if fr else "사선 아래 끝") + "에서 시작하는 세로 치수" + (" " + "·".join(sorted({f"{d['val']:.0f}" for d in base})) + " 가운데 위 끝이 이 문의 가로틀 윗선"
               f"(바닥에서 {y1 - q['rail'][0]:.0f})과 맞는 것이 없음" if base else "가 없음"))
    from .tempered_glass import DOOR_MIN_H
    if q["h"] is not None and q["h"] < DOOR_MIN_H:
        no("높이 치수", f"높이 {q['h']:,} 이 문 최소 높이 {DOOR_MIN_H:,} 보다 낮음")
    q["handle"] = handle(sh, v)
    if q["handle"] is None:
        no("손잡이", "꼭짓점 반대쪽에 ㄴ자 손잡이가 없음")
    why = _text_why(sh, (x0, y0, x1, y1))
    if why:
        no("칸 글", why)
    # 실제 유리 칸(v61): 이 문짝이 칸 하나이고, 자기 치수 구간 하나 안에 있고, 가로틀 아래에 다른 칸이 없는가
    if q["hdim"] and row:
        run = next((r for r in _runs(row, skip) if any(abs(d[0] - q["hdim"][1]) <= 1 and abs(d[1] - q["hdim"][2]) <= 1 for d in r[0])), None)
        if run is None:
            no("겹침", "창틀 없는 구간(X표)으로 뺀 구간과 겹침")
            return q
        lv, last = run
        k = (id(row), lv[0][0])
        if k not in cache:
            cache[k] = fr and (fr, G.pane_evidence(sh, lv, fr[0], fr[1], G._row_texts(sh, lv[0][0], lv[-1][1], fr[0], fr[1]), last))
        if not cache[k]:
            no("그림 줄", "그 그림 줄의 창틀 위·아래를 하나로 못 정함")
            return q
        pe = cache[k][1]
        i = next(n for n, d in enumerate(lv) if abs(d[0] - q["hdim"][1]) <= 1)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        own = [p for p in pe["panes"] if p["box"][0] < cx < p["box"][2] and p["box"][1] < cy < p["box"][3]]
        if len(own) != 1 or not own[0]["door"] or own[0]["stile"]:
            no("칸", "문짝 자리를 실제 창틀 선으로 닫힌 문짝 칸 하나로 읽지 못함")
        else:
            p = own[0]
            q["pane"] = tuple(float(v) for v in p["box"])
            top = p["box"][1]                                     # 문짝 자신의 윗틀(Q현장 SSD-9 의 100)이 그려져 있으면 칸은 그 아래에서 시작한다
            own_rail = any(ax == "h" and abs(m0 - y0) <= TOL and abs(m1 - top) <= TOL for ax, m0, m1, *_ in pe["members"])
            if abs(p["box"][0] - x0) > TOL or abs(p["box"][2] - x1) > TOL or not (abs(top - y0) <= TOL or own_rail):
                no("칸", "실제 칸의 옆선·윗선이 사선 끝과 맞지 않음")
            if not all(p["edges"]):
                no("칸", "문짝 칸의 네 변 가운데 실제 선이 아닌 변이 있음")
            for _, w in p["bad"]:
                no("칸", w)
            if p["amb"]:
                no("유리 기호", "문짝 칸 경계에 걸친 유리 기호 " + "/".join(sorted(p["amb"])) + " 가 어느 칸 것인지 못 정함")
            if len(p["marks"]) > 1:
                no("유리 기호", "문짝 칸의 유리 기호가 둘 이상: " + "/".join(sorted(p["marks"])))
            elif p["marks"]:
                q["mark"] = next(iter(p["marks"]))
            rest = [o for o in pe["panes"] if o is not p and i in o["parts"]]
            low = [o for o in rest if q["rail"] and o["box"][3] > q["rail"][1] + TOL and min(o["box"][2], q["hdim"][2]) - max(o["box"][0], q["hdim"][1]) > TOL]
            if low:
                no("칸", f"폭 치수 {q['hdim'][0]:g} 안, 가로틀 아래에 다른 칸이 {len(low)}개 있음")
            q["above"] = sorted({m for o in rest if o not in low for m in (o["marks"] or ({"F"} if o["f"] else set()))})
    return q


def _again(sh, d, known):
    """사선 d 가 다른 잘림 범위에 온전히 보이는 사선(known = 폭 치수가 있는 문짝의 사선과 X표 대각선)이 잘린 채 다시 보이는 것인가:
    같은 원본 블록의 같은 자리에 놓인 그 사선의 일부일 때만. Q현장 SSD-27·28 첫 줄 오른쪽 끝의 문, SSD-23 둘째 줄 왼쪽 끝의 X표."""
    c, _ = _place(sh, d[:4])
    if c is None:
        return False
    for e in known:
        o, _ = _place(sh, e[:4])
        if o is not None and (o["name"], o.get("xref")) == (c["name"], c.get("xref")) and all(
                _on_line(_to_block(c, *p), *(_to_block(o, *q) for q in _ends(e)), tol=TOL / _scale(o)) for p in _ends(d)):
            return True
    return False


def read_doors(sh, region, height, skip=None):
    """그림 안 외여닫이 문짝을 모두 읽는다. skip = 창틀 없는 구간으로 뺀 구간·이어 그린 조각(frameless 의 excluded·dup).
    반환 dict(doors=[_read_one 결과], left=[문짝으로 설명되지 않는 열림 표시 글], again=다른 줄 문짝·X표가 잘린 채 다시 보이는 사선 수, small=작은 사선 수,
              lead=창틀 밖으로 나가는 사선 수, rows, why=[부호 단위 보류 까닭])."""
    skip = list(skip or [])
    rows = _leaf_rows(sh, region)
    out = {"doors": [], "left": [], "again": 0, "small": 0, "lead": 0, "rows": rows, "why": []}
    cache = {}
    from .tempered_glass import DOOR_MIN_H
    frames = [_row_frame(sh, r, height) for r in rows]

    def minor(d):
        """열림 표시로 보지 않는 사선: 창틀 위아래 밖에 있는 것(모서리 90도 표시·단면 화살표), 문 최소 높이의 1/10 보다 작은 것(Q현장 23×23, 87×150)."""
        off = frames and all(frames) and not any(min(d[3], f[1]) - max(d[1], f[0]) > TOL for f in frames)
        return off or max(d[2] - d[0], d[3] - d[1]) < 0.1 * DOOR_MIN_H
    vees, single = _vees(_diagonals(sh, region))
    n = len(vees) * 2 + len(single)
    vees = [v for v in vees if not all(minor(d) for d in v["d"])]
    single = [d for d in single if not minor(d)]
    out["small"] = n - len(vees) * 2 - len(single)

    def leader(d):
        """창틀 바깥선을 넘어가는 사선(지시선). 열림 표시는 창틀 안에서 끝난다."""
        for row, f in zip(rows, frames):
            if f and min(d[3], f[1]) - max(d[1], f[0]) > TOL:
                l, r, e = row["leaves"][0][0], row["leaves"][-1][1], G.END_TOL
                return d[1] < f[0] - e or d[3] > f[1] + e or d[0] < l - e < l + e < d[2] or d[0] < r - e < r + e < d[2]
        return False
    n = len(single)
    single = [d for d in single if not leader(d)]
    out["lead"] = n - len(single)
    ex = [e for e in skip if G._skip_kind(e) == "ex"]
    dup = [e for e in skip if G._skip_kind(e) == "dup"]
    for v in vees:
        q = _read_one(sh, region, v, rows, vees, ex, cache, height)
        q["_d"] = v["d"]
        if q["hdim"] and any(min(q["hdim"][2], e[2]) - max(q["hdim"][1], e[0]) > TOL and G._same_row(e, rows[q["row"]]) for e in dup):
            q["fails"].append(("겹침", "두 번 보이는 조각과 겹침"))
        out["doors"].append(q)
    ok = [q for q in out["doors"] if not q["fails"]]
    for i, p in enumerate(ok):
        for q in ok[i + 1:]:
            if p["row"] == q["row"] and min(p["hdim"][2], q["hdim"][2]) - max(p["hdim"][1], q["hdim"][1]) > TOL:
                for z in (p, q):
                    z["fails"].append(("겹침", "다른 문짝과 폭 치수 구간이 겹침"))

    known = [d for q in out["doors"] if q["hdim"] for d in q["_d"]]
    known += [x[:4] + (f,) for x in G.xmark_list(sh, region, True) for f in (True, False)]
    # 남은 열림 표시
    keep = []
    for q in out["doors"]:
        if q["hdim"] is None and all(_again(sh, d, known) for d in q["_d"]):
            out["again"] += len(q["_d"])
        else:
            keep.append(q)
    out["doors"] = keep
    left0 = min((r["leaves"][0][0] for r in rows), default=region[0])
    for d in single:
        if _again(sh, d, known):
            out["again"] += 1
        else:
            out["left"].append(f"사선 {d[2] - d[0]:.0f}×{d[3] - d[1]:.0f}(그림 왼쪽 끝에서 {d[0] - left0:,.0f})")
    if out["left"]:
        out["why"].append("문짝으로 설명되지 않는 열림 표시가 남음: " + ", ".join(out["left"]))
    n = sum(1 for q in out["doors"] if q["fails"])
    if n:
        out["why"].append(f"문짝 {len(out['doors'])}개 가운데 {n}개를 확인하지 못함")
    return out


def door_kind(doors, spec, mats):
    """문짝 유리 종류(지시서 12항). 반환 (기호 또는 None, 근거·까닭 글, 정했는가). mats = {기호: 범례 재료}."""
    marks = Counter(q["mark"] for q in doors)
    none = marks.pop(None, 0)
    if len(marks) > 1:
        return None, "문짝 유리 기호가 섞임(" + ", ".join(f"{k} {n}짝" for k, n in sorted(marks.items())) + ")", False
    if not marks:
        return None, "문짝 칸에 유리 기호가 하나도 없음", False
    k = next(iter(marks))
    if not none:
        return k, "문짝마다 자기 칸의 유리 기호", True
    door = {G._bare(m) for m in G.spec_roles(spec)["door"]}
    if len(door) == 1 and door == {G._bare(mats.get(k, ""))}:
        return k, f"문짝 유리 기호 없음 {none}짝. 사양 행과 나머지 {marks[k]}짝으로 판단", True
    return None, f"문짝 {none}짝에 유리 기호가 없고, 사양 행의 문 유리가 나머지 문짝 기호({k})의 재료 한 가지로 정해지지 않음", False


# ---------------------------------------------------------------- 도어일람표 원래 줄과 대조
def _row_codes(text):
    """도어일람표 부호 칸 원문을 창호 부호로. 'SSD-29~31' 같은 묶음 표기는 펼친다. 반환 (부호 목록, 다 읽지 못했는가)."""
    s, out = text or "", []

    def span(m):
        a, b = int(m[2]), int(m[4])
        if (m[3] and m[3].upper() != m[1].upper()) or not a <= b <= a + 200:
            return m[0]
        out.extend(f"{m[1]}-{n}" for n in range(a, b + 1))
        return " "
    s = re.sub(r"([A-Za-z]+)-?(\d+)\s*[~∼～〜]\s*(?:([A-Za-z]+)-?)?(\d+)(?![A-Za-z\d])", span, s)
    out += re.findall(r"[A-Za-z]+-?\d+[A-Za-z]?(?![A-Za-z\d])", s)
    rest = re.sub(r"[A-Za-z]+-?\d+[A-Za-z]?(?![A-Za-z\d])", " ", s)
    return out, not (text or "").strip() or bool(re.search(r"[^\s/,·、&+()]", rest))


def doorlist_check(code, doors, rows, qty):
    """그림에서 읽은 문짝의 수·규격 구성을 도어일람표 원래 줄과 맞댄다(지시서 10항). rows = None(도어일람표 없음) 또는 원래 줄 목록
    (metal.floor_metal._bg_door_rows 의 줄), qty = 이 큰 틀의 평면도 수량. 반환 dict(ok, why, rows=[이 부호의 줄], want, have).
    도어일람표의 개소는 문 개소다: 큰 틀이 여럿이면 그림 문짝 수 × 큰 틀 수와 맞아야 한다(차감할 때 다시 곱하지 않는다)."""
    out = {"ok": False, "why": "", "rows": [], "want": None, "have": None}
    if rows is None:
        return dict(out, why="도어일람표 없음")
    if not rows:
        return dict(out, why="도어일람표의 줄을 읽지 못함")
    key = G._key(code)

    def names(r):
        """줄의 부호 칸에 적힌 창호 부호. 칸을 부호 목록으로 못 읽은 줄도 원문에서 찾는다."""
        return [G._key(c) for c in (r.get("codes") or _row_codes(r.get("type"))[0])]
    mine = [r for r in rows if key and key in names(r)]
    out["rows"] = mine
    if not mine:
        # 부호 칸이 비었거나 원문을 부호로 다 읽지 못한 줄이 있으면 그 줄이 이 부호의 것일 수 있다 → '줄이 없음' 이라고 하지 않는다
        lost = [r for r in rows if not r.get("codes") and _row_codes(r.get("type"))[1]]
        if lost:
            raw = "·".join(dict.fromkeys((r.get("type") or "").strip() or "빈칸" for r in lost))
            return dict(out, why=f"도어일람표에 부호를 다 읽지 못한 줄이 {len(lost)}개({raw[:80]}) 있어 이 부호의 줄이 있는지 모름")
        return dict(out, why=NO_ROW)
    if any(len(set(names(r))) > 1 for r in mine):
        return dict(out, why="도어일람표의 한 줄이 여러 부호를 참조함(이 부호의 문 수를 못 나눔)")
    if any(not r.get("codes") or not all(isinstance(r.get(k), int) and r[k] > 0 for k in ("w", "h", "qty")) for r in mine):
        return dict(out, why="도어일람표 이 부호 줄의 규격이나 개소를 숫자로 읽지 못함")
    if not isinstance(qty, (int, float)) or qty < 1 or qty != int(qty):
        return dict(out, why="큰 틀의 평면도 수량을 몰라 문 개소와 맞대지 못함")
    have, one = Counter(), Counter((q["w"], q["h"]) for q in doors)
    for r in mine:
        have[r["w"], r["h"]] += r["qty"]
    want = Counter({k: n * int(qty) for k, n in one.items()})
    out.update(want=dict(want), have=dict(have))

    def say(c):
        return ", ".join(f"{w or '?'}×{h or '?'} {n}개" for (w, h), n in sorted(c.items(), key=str)) or "0개"
    if want != have:
        return dict(out, why=f"도어일람표({say(have)})와 그림의 열림 표시(문짝 후보)" + (f"×큰 틀 {int(qty)}개" if qty > 1 else "") + f"({say(want)})이 다름")
    return dict(out, ok=True, why=f"도어일람표와 수·규격 일치({say(have)})")


def judge(it, ev, doors, dl, hinges=None, glazed=1):
    """부호 하나의 문짝 판정. doors = read_doors 결과, dl = doorlist_check 결과, hinges = 하드웨어의 플로어힌지 수(모르면 None), glazed = 유리 겹 수.
    반환 (판정, 까닭 목록, 유리 기호). 판정: '문 없음' / '뺄 수 있음' / '보류'. 남은 고정창 칸은 여기서 보지 않는다(attach 가 빼기 전에 본다)."""
    ds = doors["doors"]
    if not ds and not doors["left"]:
        return "문 없음", [], None
    why = []
    name = ev.name if ev is not None else ""
    if not SINGLE.search(name) or NOT_SINGLE.search(name):
        why.append(f"명칭 '{name}' 이 외여닫이문이 아님")
    why += doors["why"]
    why += list(dict.fromkeys(f"문짝 조건({c}): {w}" for q in ds for c, w in q["fails"]))
    k, say, ok = door_kind(ds, ev.glass if ev is not None else "", ((ev.extent or {}).get("mats") or {}) if ev is not None else {})
    if not ok:
        why.append(say)
    if not dl["ok"]:
        why.append(dl["why"])
    ext = getattr(ev, "extent", None) if ev is not None else None
    if not ext or not ext.get("ok"):
        why.append("유리 범위 검산을 통과하지 못함" + (f"({ext['why']})" if ext and ext.get("why") else ""))
    elif ext.get("door_hold"):
        why.append(ext["door_hold"])
    if glazed != 1:
        why.append("유리가 두 겹이라 문짝도 두 겹인지 모름")
    if hinges is not None and dl.get("want") and hinges != sum(dl["want"].values()):
        why.append(f"플로어힌지 수 {hinges:g} 와 문짝 수 {sum(dl['want'].values())} 가 다름")
    return ("보류" if why else "뺄 수 있음"), list(dict.fromkeys(why)), k


# ---------------------------------------------------------------- v63 큰 틀 철물: 문짝 수를 그림에서 확인한 문 줄을 확정으로
def hw_on(rules):
    """rules '자료추정'.'철물'.'큰틀문짝확정'. '큰틀문짝'(v62)이 꺼져 있으면 같이 꺼진다."""
    j = (rules or {}).get("자료추정", {}) or {}
    h = j.get("철물", {}) or {}
    return on(rules) and bool(j.get("사용")) and bool(h.get("사용")) and bool(h.get("큰틀문짝확정", False))


def tempered_on(rules):
    """rules '자료추정'.'강화도어'.'큰틀문짝'. 문짝마다의 유리 기호·범례·사양 행이 모두 강화유리일 때 강화도어로 확정하는가. '큰틀문짝확정' 이 꺼져 있으면 쓰이지 않는다."""
    return hw_on(rules) and bool((((rules or {}).get("자료추정", {}) or {}).get("강화도어", {}) or {}).get("큰틀문짝", False))


ONLY_COUNT = re.compile(r"평면도 [\d.]+ / 도어일람표 [\d.]+")     # floor_metal._bg_hardware 가 문 수만 다를 때 적는 까닭
def _door_glass(it, ev, doors):
    """문짝마다의 유리 기호 → 그 장 범례 재료 → 자기 칸 사양 행의 문 유리. 셋이 한 가지로 맞을 때만 ok. 유리 범위 검산과 따로 보고, 강화도어 스위치와 상관없이 언제나 본다.
    반환 dict(ok, say 근거나 까닭, mat 재료, tempered 재료가 강화유리인가, sizes 문짝 크기 글, n 문짝 수(틀 하나당))."""
    legend, roles = G.legend_table(it.region_sheet)[0], G.spec_roles(ev.glass)
    k, say, ok = door_kind(doors, ev.glass, legend)
    mat, cnt = legend.get(k, "") if k else "", Counter(q["mark"] for q in doors)
    if not ok:
        say += ": " + ", ".join(f"{m or '기호 없음'}" + (f"({legend.get(m, '범례 없음')})" if m else "") + f" {n}짝" for m, n in sorted(cnt.items(), key=str))
    elif cnt[None] > 1 or cnt[None] and cnt[k] < 2:           # Q현장에서 본 것은 66짝 가운데 1짝뿐. 유리 빼기(door_kind)에는 걸지 않는다
        ok, say = False, f"유리 기호 없는 문짝 {cnt[None]}짝, 있는 문짝 {cnt[k]}짝 — 기호 없는 문짝은 1짝까지, 있는 문짝이 2짝 이상일 때만 사양 행으로 봄"
    elif roles["zone"]:
        ok, say = False, "구간별 사양이라 문짝 유리가 어느 구간 것인지 못 정함"
    elif not mat or {G._bare(m) for m in roles["door"]} != {G._bare(mat)}:
        ok, say = False, f"문짝 유리 기호 {k} 의 범례 재료 '{mat or '없음'}' 와 사양 행의 문 유리('{', '.join(roles['door']) or '없음'}')가 한 가지로 맞지 않음"
    else:
        if cnt[None]:
            say = f"문짝 {cnt[k]}짝은 자기 칸의 유리 기호, {cnt[None]}짝은 기호가 없어 사양 행으로 봄"
        say = f"{say}(기호 {k}, 범례 '{mat}', 자기 칸 사양 행의 문 유리와 일치)"
    return {"ok": ok, "say": say, "mat": mat if ok else "", "tempered": ok and KW.tempered(mat), "sizes": _size_word(doors) if doors else "", "n": len(doors)}


def _hw_why(it, ev, rs, plan, owner, door_rows, hinges):
    """부호 하나의 문 줄을 확정으로 올려도 되는가. 반환 (까닭 목록(빈 목록 = 올림), 문짝 읽기 결과, 큰 틀 수)."""
    key, r, why = G._key(it.code), rs[0], []
    if ev.split or ev.common or ev.fixed:
        why.append("다른 부호와 같이 쓰는 그림이거나 다른 방법으로 이미 읽은 문·고정창(이 부호만의 문짝 수라고 못 봄)")
    if len(rs) != 1 or len(r["codes"]) != 1 or r["issues"] or not r.get("set_ok") or owner[key] != 1:
        why.append("도어일람표에 이 부호의 줄이나 SET 가 하나로 정해지지 않음")
    if not ONLY_COUNT.fullmatch(r.get("why") or ""):
        why.append("문 수가 다른 것 말고 다른 까닭이 더 있음")
    why += [w for w in (KW.cell(it, ev, pair=False), KW.rows(rs, pair=False)) if w]
    n, fl = plan.get(key) or Counter(), r.get("fls") or []
    if len(n) != 1 or list(n) != list(fl):
        why.append(f"평면도의 층 {'·'.join(map(str, n)) or '없음'} 과 도어일람표의 층 {'·'.join(map(str, fl)) or '없음'} 이 한 층으로 같지 않음")
    q = sum(n.values())
    # it.qty 는 산출에 채택한 수(평면도에서 온 값일 수 있음)이고 it.sched_qty 가 일람표에 적힌 원래 개수다(run.py). 못 읽었으면 올리지 않는다
    sq = getattr(it, "sched_qty", None)
    if sq != q or it.qty != q:
        why.append(f"평면도 부호 {q:g} 와 창호일람표에 적힌 개소 {'(못 읽음)' if sq is None else f'{sq:g}'} 가 다름" if sq != q else f"평면도 부호 {q:g} 와 채택한 수량 {it.qty} 가 다름")
    fl_ = getattr(it, "frameless", None) if (getattr(it, "pieces", None) or {}).get("frameless") else None
    o = G.once_of(it, ev.region, True) or {}
    if o.get("state") == "hold":
        why.append(f"그림 두 줄에 겹치는 구간 보류({o['why']})")
    dup = o["dup"] if o.get("state") == "once" else (fl_ or {}).get("dup", [])
    rd = read_doors(it.region_sheet, ev.region, it.height, [tuple(e) for e in ((fl_["excluded"] if fl_ else []) + list(dup))])
    if not rd["doors"]:
        why.append("그림에서 문짝을 찾지 못함")
    why += rd["why"] + list(dict.fromkeys(f"문짝 조건({c}): {w}" for d in rd["doors"] for c, w in d["fails"]))
    dl = doorlist_check(it.code, rd["doors"], door_rows, q)
    if not dl["ok"]:
        why.append(dl["why"])
    if hinges.get(key) != r["qty"]:
        why.append(f"플로어힌지 수 {hinges[key]:g} 와 문짝 수 {r['qty']} 가 다름" if key in hinges else "플로어힌지 수를 모름(SET 에 플로어힌지가 없거나 못 읽음)")
    return list(dict.fromkeys(why)), rd, q


def hardware_doors(items, door_rows, hw_res, plan_counts, rules):
    """평면도의 부호 수(큰 틀 수)와 도어일람표의 문 수가 달라 '확인 필요' 가 된 문 줄을, 일람표 그림에서 문짝을 모두 확인했을 때만 확정으로 올린다.
    유리 범위 검산·문 유리 종류·남은 고정창 칸은 묻지 않는다(철물은 문짝 수만 쓴다). 문짝 유리는 강화도어 줄에 쓰도록 ev.hw_doors 에 둔다.
    부호마다 따로 판정하고 옮긴다: 한 부호에서 오류가 나면(까닭이 HW_ERR 로 시작) 그 부호만 그대로 두고 나머지는 올린다(confirm_rows 는 도중에 오류가 나면 아무것도 바꾸지 않는다).
    반환 [(부호, 올렸는가, 까닭, 문 수)]. 문 수 = 문짝 × 큰 틀 수(못 올린 부호는 그림에서 찾은 문짝 수, 오류면 None)."""
    out = []
    for it in items:
        ev = getattr(it, "glass_review", None)
        if ev is not None:
            ev.hw_doors = None
    if not hw_on(rules) or not hw_res or not door_rows or not hw_res.get("mism"):
        return out
    hinges, mine = hinge_counts(hw_res), {}
    for r in hw_res["rows"]:
        for c in {G._key(c) for c in r.get("codes") or []}:
            mine.setdefault(c, []).append(r)
    plan, owner = {}, Counter(G._key(it.code) for it in items)
    for c, by in (plan_counts or {}).items():
        for f, n in by.items():
            if n:
                plan.setdefault(G._key(c), Counter())[f] += n
    for it in items:
        key = G._key(it.code)
        rs = mine.get(key) or [] if key else []
        if not any(r.get("status") == "확인 필요" and ONLY_COUNT.fullmatch(r.get("why") or "") for r in rs):
            continue                                              # 수가 다른 것 말고 다른 까닭이 있는 줄은 건드리지 않는다
        ev = getattr(it, "glass_review", None)
        if ev is None or not it.width or not it.height or not getattr(it, "region_sheet", None):
            continue
        try:
            out.append((it.code, *_hw_one(it, ev, rs, plan, owner, door_rows, hinges, hw_res, tempered_on(rules))))
        except Exception as ex:
            ev.hw_doors = None
            out.append((it.code, False, f"{HW_ERR}({type(ex).__name__}: {str(ex)[:80]})", None))
    return out


HW_ERR = "확인하다가 오류"


def _hw_one(it, ev, rs, plan, owner, door_rows, hinges, hw_res, tempered):
    """부호 하나의 문 줄을 판정하고, 올릴 수 있으면 옮긴다. 반환 (올렸는가, 까닭, 문 수)."""
    from .metal import floor_metal as FM
    why, rd, q = _hw_why(it, ev, rs, plan, owner, door_rows, hinges)
    N, r = len(rd["doors"]), rs[0]
    if why:
        return False, "; ".join(why), N
    note = [f"평면도 부호 {q:g} = 큰 틀 수, 도어일람표 {r['qty']} = 문 수"]
    m = re.fullmatch(r"\s*([A-Z]?)(\d+)\s*[~∼～]\s*([A-Z]?)(\d+)\s*", r.get("to") or "")
    if m and (m[1] != m[3] or abs(int(m[4]) - int(m[2])) + 1 != r["qty"] or int(m[4]) < int(m[2])):
        note.append(f"위치 글 '{r['to']}' 의 호실 수가 문 수 {r['qty']} 와 다름(확인)")
    status = f"확정(일람표 그림 문짝 {N}짝" + (f" × 큰 틀 {q:g}" if q > 1 else "") + f" = 도어일람표 {r['qty']}, 평면도 문 자리는 대조하지 않음)"
    glass = _door_glass(it, ev, rd["doors"])
    FM.confirm_rows(hw_res, [(r, status, "; ".join(note))])
    ev.hw_doors = dict(glass, on=tempered, frames=q)
    return True, "", r["qty"]


def show_leaves(items, detail):
    """철물을 확정한 부호는 파생물량_부호별의 문짝 칸(폭으로 가정한 수, 표시용)도 그림에서 확인한 문짝 수(틀 하나당)로 맞춘다. 확정하지 못한 부호는 그대로."""
    n = {it.code: it.glass_review.hw_doors["n"] for it in items if getattr(getattr(it, "glass_review", None), "hw_doors", None)}
    for d in detail or []:
        if d["부호"] in n:
            d["문짝"] = n[d["부호"]]


# ---------------------------------------------------------------- 유리 줄에서 뺄 문짝으로 넘기기
def doorlist_rows(frames):
    """도어일람표의 원래 줄(철물 확정 여부와 상관없음). 도어일람표·하드웨어 일람표 장이 없으면 None, 장은 있으나 줄을 못 읽으면 []."""
    from .metal import floor_metal as FM
    fs = [f for f in frames or [] if FM.HW_TITLE.search(re.sub(r"\s", "", getattr(f, "title", "") or ""))
          or re.search(r"하드웨어|HARDWARE", getattr(f, "file", "") or "", re.I)]
    if not fs:
        return None
    return [r for f in sorted(fs, key=lambda f: (getattr(f, "file", "") or "", f.index)) for r in FM._bg_door_rows(f)]


def hinge_counts(hw_res):
    """하드웨어 SET 표로 본 부호별 플로어힌지 수(문 개소 × SET 의 개수) {부호키: 수}. 한 줄이라도 SET 를 못 읽었거나 플로어힌지가 없는 부호는 넣지 않는다."""
    from .metal.floor_metal import FH_SET_RE
    sets, out, bad = (hw_res or {}).get("sets") or {}, Counter(), set()
    for r in (hw_res or {}).get("rows") or []:
        ks = {G._key(c) for c in r.get("codes") or []}
        s = sets.get(r.get("set")) or {}
        if len(ks) != 1 or not s.get("items") or s.get("bad") or not isinstance(r.get("qty"), int):
            bad |= ks
            continue
        out[ks.pop()] += r["qty"] * sum(i[0] for i in s["items"] if FH_SET_RE.search(i[2] or ""))
    return {k: n for k, n in out.items() if k and n and k not in bad}


def _sizes(doors):
    return " + ".join(f"{w}×{h} {n}짝" for (w, h), n in sorted(Counter((q["w"], q["h"]) for q in doors).items()))


def _size_word(doors):
    """금속물량 강화도어 줄의 규격에 적을 문짝 크기. 한 가지면 '문짝 1,000×2,100', 짝마다 다르면 모두."""
    n = sorted(Counter((q["w"], q["h"]) for q in doors).items())
    return "문짝 " + " + ".join(f"{w:,}×{h:,}" + (f" {k}짝" if len(n) > 1 else "") for (w, h), k in n)


def _as_split(it, doors, k, kind, dl):
    """확인된 문짝들을 공통 그림 판독(ev.split)과 같은 꼴로. 좌표는 장 좌표 그대로(org 0,0)."""
    area = float(sum(q["w"] * q["h"] for q in doors))
    whole = PC.glass_area(it) or it.width * it.height / 1e6
    pp = sum(2 * ((q["pane"][2] - q["pane"][0]) + (q["pane"][3] - q["pane"][1])) for q in doors) / 1000
    how = (f"큰 틀 외여닫이 유리문 {len(doors)}짝(문마다 열림 사선·손잡이·폭과 높이 치수·유리 칸 확인), 문짝 치수 {_sizes(doors)} = {area / 1e6:.2f}㎡/개, {dl['why']}"
           + (f", {kind}" if any(q["mark"] is None for q in doors) else "") + f", 같은 틀 나머지 {whole - area / 1e6:.2f}㎡/개 는 남김, 문 위치는 평면도와 대조하지 않음")
    boxes = [tuple(float(v) for v in (q["hdim"][1], q["rail"][0], q["hdim"][2], q["bot"])) for q in doors]
    return {"ok": 0 < area < whole * 1e6, "why": "문짝 치수 합이 부호의 유리 면적보다 작지 않음", "mode": "일부", "area": area, "pp": pp, "pp_base": pp, "leaves": len(doors),
            "how": how, "v51": [], "big": True, "mark": k, "sizes": _size_word(doors),
            "_fig": {"org": (0, 0), "leaf_boxes": boxes, "leaf_panes": [q["pane"] for q in doors], "fixed_panes": []}}


def both_note(o, gone=()):
    """블록 안 겹치는 자리이지만 둘 다 창으로 센 구간의 메모 글(once 의 both). gone = 창틀 없는 구간(X표)으로 뺀 자리(glass_review.frameless 의 excluded):
    그 구간은 창으로 세지 않았으므로 적지 않는다. 남는 쌍이 없으면 ''."""
    def cut(q):
        return any(e[7] == q["row"] and min(e[2], q["box"][2]) - max(e[0], q["box"][0]) > TOL for e in gone)
    ws = [w for w in o.get("both") or () if not (cut(w["a"]) or cut(w["b"]))]
    if not ws:
        return ""
    a, b = ws[0]["a"], ws[0]["b"]
    say = f"{a['row'] + 1}째 줄 {a['val']:,.0f} 과 {b['row'] + 1}째 줄 {b['val']:,.0f}" + (f" 등 {len(ws)}쌍" if len(ws) > 1 else "")
    part = "일부 겹치는 자리" if any(w["kind"] == "partial" for w in ws) else "같은 자리"
    return f"일람표 그림 두 줄에 블록 안 {part}인 구간이 있음({say}). 그림 치수의 합이 부호 폭 {o['width']:,.0f} 과 같아 둘 다 창으로 셈"


def _other_texts(sh, box):
    """네모(왼, 위, 오른, 아래) 안에 조금이라도 들어온 글 가운데 고정 표시(F)·유리 기호·치수 숫자가 아닌 것."""
    l, t, r, b = box
    got = [v.text.strip() for v in sh.texts if (v.text or "").strip() and min(v.x1, r) - max(v.x0, l) > TOL and min(v.y1, b) - max(v.y0, t) > TOL]
    return [s for s in got if not (G.FIX.fullmatch(s) or G.GLAZING.fullmatch(s) or DIM_TEXT.fullmatch(s))]


def _floating(sh, box):
    """칸 안에서 네 변 어디에도 닿지 않고 떠 있는 선(움직임 화살표·막대 손잡이 같은 것). 반환 선마다 글."""
    x0, y0, x1, y1 = box
    e = G.GAP_TOL
    out = [f"세로 {hi - lo:,.0f}" for x, lo, hi in G.vruns(sh, x0 + e, x1 - e) if lo > y0 + e and hi < y1 - e and hi - lo > e]
    out += [f"가로 {hi - lo:,.0f}" for y, lo, hi in G.hruns(sh, y0 + e, y1 - e) if lo > x0 + e and hi < x1 - e and hi - lo > e]
    return out + [f"사선 {abs(x - a):,.0f}×{abs(y - b):,.0f}" for x, y, a, b in sh.segments if abs(x - a) > 1 and abs(y - b) > 1 and max(abs(x - a), abs(y - b)) > e
                  and all(x0 + e < p < x1 - e and y0 + e < q < y1 - e for p, q in ((x, y), (a, b)))]


def _left_open(sh, runs, boxes):
    """문짝 자리 boxes 를 뺀 나머지에 다른 문이나 열리는 창(자동문 가동짝 등)이 있을 수 있는 까닭 목록. 하나라도 있으면 부호 전체를 보류한다.
    (1) 그 그림 줄의 창틀 안에 문·개폐를 뜻하는 글 (2) 고정 표시(F)가 없는 칸 안에 유리 기호·치수 숫자가 아닌 글이나 떠 있는 선(무슨 뜻인지 가리지 않는다).
    F 가 있는 칸은 (2)로 막지 않는다."""
    words, other, frames = [], [], {}
    for t, b, rs, *where in runs:
        for leaves, last in rs:
            l, r = leaves[0][0], leaves[-1][1]
            k = next((q for q in frames if abs(q[0] - t) <= 5 and abs(q[1] - b) <= 5), (t, b))
            u = frames.get(k, (l, r))
            frames[k] = (min(l, u[0]), max(r, u[1]))
            for p in G.pane_evidence(sh, leaves, t, b, G._row_texts(sh, l, r, t, b), last, *where)["panes"]:
                x0, y0, x1, y1 = p["box"]
                if any(min(x1, d[2]) - max(x0, d[0]) > G.GAP_TOL and min(y1, d[3]) - max(y0, d[1]) > G.GAP_TOL for d in boxes) or any(
                        G.FIX.fullmatch((v.text or "").strip()) and x0 < v.cx < x1 and y0 < v.cy < y1 for v in sh.texts):
                    continue                                      # 문짝 자리이거나, 고정 표시가 적힌 칸(틀 선에 붙어 유리 근거로는 못 쓴 F 도 표시는 있는 것)
                got = [f"'{s}'" for s in _other_texts(sh, p["box"])] + _floating(sh, p["box"])
                if got:
                    other.append("구간 " + "+".join(f"{leaves[i][2]:g}" for i in p["parts"]) + " (" + ", ".join(dict.fromkeys(got)) + ")")
    for (t, b), (l, r) in frames.items():
        words += [s for s in _other_texts(sh, (l, t, r, b)) if _door_word(s)]
    out = []
    if words:
        out.append("문짝을 뺀 나머지 칸에 문·개폐를 뜻하는 글 " + "·".join(f"'{w}'" for w in dict.fromkeys(words)) + " 이 있음(다른 문이나 열리는 창일 수 있음)")
    if other:
        out.append("문짝을 뺀 나머지 칸에 고정 표시(F)가 없고 다른 글이나 떠 있는 선이 있음(다른 문이나 열리는 창일 수 있음): " + "; ".join(other))
    return out


def _left_panes(it, ev, big):
    """문짝을 빼기 전에, 남을 고정창 칸을 모두 실제 칸으로 본다. 반환 (칸을 나눌 수 있는가, 재료 확인이 필요한 까닭 또는 '' , 칸을 못 나눈 까닭)."""
    ext, roles = ev.extent, G.spec_roles(ev.glass)
    legend = G.legend_table(it.region_sheet)[0]
    keys = [k for k, v in legend.items() if len(roles["fixed"]) == 1 and G._bare(v) == G._bare(roles["fixed"][0])]
    kinds = (big["mark"], keys[0]) if len(keys) == 1 else ()
    ok, why, shape = G.fixed_panes_check(it.region_sheet, ext["runs"], big["_fig"]["leaf_boxes"], kinds)
    if shape:
        return False, "", why
    if not kinds:
        why = "; ".join(x for x in ("사양 행의 고정창 유리를 범례 기호 하나로 정하지 못함", why) if x)
    return True, why, ""


def _all_fixed(it, ev, door_rows):
    """문 표기가 사양 글에만 있는 고정창인가(열림 표시가 하나도 없는 부호에만 부른다): 명칭이 '…고정창' 뿐이고(문·개폐 표기나 '+' 로 붙은 다른 것이 없음), 모든 칸이 네 변이 실제 창틀 선이고
    고정 표시(F)와 유리 기호(G)가 다 있고, 창틀 안에 그 밖의 글(치수 숫자 말고)이나 떠 있는 선·사선이 하나도 없고, 부속 철물 칸이 비었고(무슨 철물인지 가리지 않는다),
    도어일람표를 다 읽었는데 이 부호의 줄이 없을 때만. 반환 근거 글 또는 '' (v61 그대로)."""
    sh, ext = it.region_sheet, ev.extent
    word = G.DOOR_ROLE.search(ev.glass or "")
    if (not word or not re.fullmatch(r"[가-힣A-Z\s]*고정창\s*", ev.name, re.I) or _door_word(ev.name)
            or re.sub(r"[\s.\-]|없음", "", getattr(it, "hw_row", None) or "") or doorlist_check(it.code, [], door_rows, 1)["why"] != NO_ROW):
        return ""
    n = 0
    for t, b, runs, *where in ext["runs"]:
        for leaves, last in runs:
            l, r = leaves[0][0], leaves[-1][1]
            if _other_texts(sh, (l, t, r, b)):
                return ""
            for p in G.pane_evidence(sh, leaves, t, b, G._row_texts(sh, l, r, t, b), last, *where)["panes"]:
                x0, y0, x1, y1 = p["box"]
                if not (p["closed"] and p["f"] and p["g"]) or p["door"] or p["bad"] or p["amb"] or _floating(sh, p["box"]) or any(
                        abs(s[0] - s[2]) > 1 and abs(s[1] - s[3]) > 1 and any(x0 < x < x1 and y0 < y < y1 for x, y in (s[:2], s[2:])) for s in sh.segments):
                    return ""
                n += 1
    return (f"명칭은 고정창이고 그림의 칸 {n}개 모두에 고정 표시(F)와 유리 기호가 있으며, 열림 표시·손잡이·도어일람표 줄이 없음. "
            f"사양 글에는 '{word[0]}' 표기가 있음") if n else ""


def attach(items, final_qty, door_rows, hinges, rules, plan=None):
    """유리 범위 검산을 통과한 부호의 큰 틀 문짝을 읽어 ev 에 둔다. door_rows = doorlist_rows 결과, hinges = hinge_counts 결과.
    문짝을 못 뺀 채 남은 부호(glass_review.R_* 셋): 뺄 수 있으면 ev.big, 문은 보이나 확인하지 못했으면 ev.big_why, 문이 없는 고정창이면 ev.fixed.
    공통 그림이나 앞 판독으로 이미 빼는 부호: 두 판독을 맞대도록 ev.big_ref 만 둔다(다시 빼지 않음). 반환: 뺄 문짝을 넘긴 부호 목록.
    plan = 평면도 층별 부호 수(v63: 앞 판독이 못 가른 두 짝 문을 볼 때 도어일람표의 층과 맞대는 데만 쓴다)."""
    out = []
    if not on(rules):
        return out
    for it in items:
        ev = getattr(it, "glass_review", None)
        ext = getattr(ev, "extent", None)
        if not ext or not ext.get("ok") or not it.width or not it.height:
            continue
        held = ev.reason in (G.R_XMARK, G.R_PIECES, G.R_SPEC) and not (ev.split or ev.common or ev.fixed)
        if not held and not (ev.split or ev.reason == "기존 판독"):
            continue
        ev.big, ev.big_why, ev.big_ref, ev.door_out = None, "", None, 0.0
        r = read_doors(it.region_sheet, ev.region, it.height, ext.get("excluded"))
        qty = (final_qty or {}).get(it.code, (it.qty,))[0]
        dl = doorlist_check(it.code, r["doors"], door_rows, qty)
        state, why, k = judge(it, ev, r, dl, hinges=(hinges or {}).get(G._key(it.code)), glazed=D.glass_layers(it))
        if state == "문 없음":
            say = _all_fixed(it, ev, door_rows) if held else ""
            if say:
                ev.fixed, ev.fixed_say = True, say
            continue
        roles, mats = G.spec_roles(ev.glass), ext.get("mats") or {}
        if k and roles["zone"]:
            state, why = "보류", why + ["구간별 사양이라 문짝 유리가 어느 구간 것인지 못 정함"]
        elif k and G._bare(mats.get(k, "")) not in {G._bare(m) for m in roles["door"] or roles["other"]}:
            state, why = "보류", why + [f"문짝 유리 기호 {k} 의 범례 재료가 사양 행의 문 유리와 다름"]
        if state == "뺄 수 있음":
            big = _as_split(it, r["doors"], k, door_kind(r["doors"], ev.glass, mats)[1], dl)
            if not big["ok"]:
                why = [big["why"]]
            elif not held:
                ev.big_ref = big
            else:
                more = _left_open(it.region_sheet, ext["runs"], big["_fig"]["leaf_boxes"])
                ok, big["fixed_why"], shape = _left_panes(it, ev, big)
                if more:
                    why = more
                elif ok:
                    ev.big = big
                    out.append(it)
                else:
                    why = [f"남은 고정창 칸 확인 못 함({shape})"]
        if held and not ev.big:
            ev.big_why = "; ".join(why)
        if ev.reason == "기존 판독" and not ev.big_ref:
            from .held_release import attempt
            ev.pair_why = ""
            if attempt(ev, _pair, it, ev, r, door_rows, qty, (hinges or {}).get(G._key(it.code)), plan, rules):
                out.append(it)
    return out


def _pair(it, ev, r, door_rows, qty, hinge, plan, rules):
    """v63: 앞 두 판독이 '짝 폭 치수 글 없음' 으로 못 가른 두 짝 문만 틀 폭 전체로 읽어 본다(held_release.whole_pair). 반환: 뺄 문짝을 넘겼는가."""
    from . import held_release as HR
    if not HR.on(rules):
        return False
    from .tempered_glass import split_glass_door
    min_w = ((rules or {}).get("유리주위코킹") or {}).get("최소유리폭", 150)
    old = split_glass_door(it, D.glass_key(it), D.glass_layers(it), min_w)
    if old["ok"] or HR.NO_WIDTH not in old["why"]:
        return False
    key, per = G._key(it.code), Counter()                     # 평면도에 'SSD17' 처럼 달리 적힌 같은 부호도 층마다 더한다
    for c, by in (plan or {}).items():
        if c == it.code or key and G._key(c) == key:
            per.update({f: n for f, n in by.items() if n})
    got, ev.pair_why = HR.whole_pair(it, ev, r, door_rows, qty, hinge, dict(per))
    if got:
        ev.big = got
    return bool(got)


def disagree(ref, sp):
    """이미 빼는 방법의 문짝(sp)과 큰 틀 판독(ref)이 다른 점(까닭 글) 또는 ''. 짝 수·면적·자리(치수 상자)를 본다."""
    if sp["leaves"] != ref["leaves"]:
        return f"문짝 수 {sp['leaves']}·{ref['leaves']}"
    if abs(sp["area"] - ref["area"]) > 1:
        return f"문짝 면적 {sp['area'] / 1e6:.2f}·{ref['area'] / 1e6:.2f}㎡/개"
    fig = sp.get("_fig") or {}
    if not fig.get("org"):
        return "문짝 자리를 맞대지 못함"
    ox, oy = fig["org"]
    a = sorted((x0 + ox, y0 + oy, x1 + ox, y1 + oy) for x0, y0, x1, y1 in fig["leaf_boxes"])
    b = sorted(ref["_fig"]["leaf_boxes"])
    return "" if len(a) == len(b) and all(abs(u - v) <= SAME_BOX for p, q in zip(a, b) for u, v in zip(p, q)) else "문짝 자리나 규격이 다름"
