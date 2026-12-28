"""v68 b1: 일람표에서 종류를 하나도 못 읽어 평면도 부호가 말없이 빠지는 것을 막는다.

평면도 부호는 일람표에서 읽은 종류만 찾는다(pipeline_dxf.plan_tags). 그래서 일람표를 못 읽은 종류는
평면도에 아무리 많이 찍혀 있어도 결과에도 확인사항에도 남지 않았다.
여기서는 종류를 가리지 않고 한 번 더 읽어, 일람표에 그 종류가 하나도 없는 부호를 모은다.

  · 줄(수량): 창호평면도에서, 알려진 창호 종류이고, 원·네모 부호 도형 안(또는 'FSD-1' 한 덩어리 글자)인 부호.
    같은 종류가 두 자리 이상일 때. 수량은 평면도에서 센 값, 크기는 비움. 커튼월은 층마다 세지 않으므로 줄을 만들지 않는다.
  · 알림만: 일반 평면도에서만 보인 것, 커튼월, 모르는 종류 글자(창호평면도에서 번호 2개·3곳 이상).
스위치: rules.json '빠진종류' (끄면 앞 버전과 같음).
"""
import re
from collections import Counter, defaultdict

from . import schedule2 as s2

# 창호 종류 글자. 설비·실번호와 겹치기 쉬운 것(PS, EPS, EV, ELEV, DA)은 넣지 않는다.
KNOWN = frozenset("""AW PW WW SW CW ACW SCW CAW SSW FSW PSW SSD FSD SD AD PD WD ASD ATD SID PSD ABS STD STSD FD
AG SG LV FDSH FSS SHD OHD AFSD SAD FSSD AL SH""".split())
CURTAIN = frozenset({"CW", "ACW", "SCW", "CAW"})
# 설비 샤프트·바닥배수 표기와 글자가 같은 종류('PD-1' 파이프 덕트, 'AD-1' 에어 덕트, 'FD-1' 배수구):
# 글자 한 덩어리만으로는 창호 부호로 보지 않고 원·네모 안일 때만 줄로 낸다(아니면 알림).
AMBIGUOUS = frozenset({"AD", "PD", "FD", "SH", "AL"})
# 문 번호 목록형 일람표가 있으면 문은 그 목록에서 이미 셌을 수 있다 → 문 종류는 줄을 만들지 않고 알림만
DOORS = frozenset("FSD SD SSD AD PD WD ASD ATD SID PSD ABS STD STSD FD AFSD SAD FSSD SHD OHD".split())
# '2~9F : 실외기실 AG-2', '10F : 실외기실 AG-3'
FLOOR_NOTE = re.compile(r"^(?:지상\s*)?(\d{1,2})\s*(?:(?:F|층)?\s*[~∼]\s*(?:지상\s*)?(\d{1,2})\s*)?(?:F|층)\s*[:：][^:：]*?"
                        r"(?<![A-Z0-9])([A-Z]{2,5}-\d+)$")
SAMPLE = re.compile(r"^[A-Z]{1,5}-?0{2,}$")           # 기호 견본의 자리표시 'CAW-000', 'D-00000'
LETTER = re.compile(r"^[A-Z]{1,2}$")
CFG = {"알림": False, "줄추가": False, "층주기": False, "일람표못읽은부호": False}


def configure(rules):
    sec = (rules or {}).get("빠진종류") or {}
    for k in CFG:
        CFG[k] = sec.get(k) is True or sec.get(k) == 1


def read(sheet):
    """종류 제한 없이 읽은 부호 가운데 부호 도형 안이거나 한 덩어리 글자인 것.
    그 종류를 주로 도형 안에 적는 장에서는 도형 밖 글(주기·상세 인출)을 뺀다."""
    st = dict(s2.STACKED)                      # 겹친 글자 진단에 흔적을 남기지 않는다
    try:
        tags = s2.find_tags(sheet, probe=True)
    finally:
        s2.STACKED.clear()
        s2.STACKED.update(st)
    sheet.letter_codes = letter_codes(sheet, tags)
    marks = [x for x in sheet.texts if SAMPLE.match(x.text.strip())]
    out = []
    for t in tags:
        h = s2._height(t[3])
        if any(abs(t[3].cx - m.cx) <= 10 * h and abs(t[3].cy - m.cy) <= 3 * h for m in marks):
            continue                                       # 도면 밖에 늘어놓은 기호 견본('CAW-000' 옆의 '1/CAW')
        boxed = s2._enclosed(sheet, t[3], t[4], s2._height(t[3]))
        if boxed or t[3] is t[4]:
            out.append(tuple(t) + (bool(boxed),))          # 끝 칸: 원·네모 안인가
    n_in, n_out = Counter(t[1] for t in out if t[5]), Counter(t[1] for t in out if not t[5])
    inside = {t[0] for t in out if t[5]}
    keep = []
    for t in out:
        if t[5] or n_in[t[1]] < max(n_out[t[1]], 2):
            keep.append(t)
        elif t[0] not in inside:
            keep.append(t[:5] + (None,))                   # 도형 밖에만 있는 부호: 세지 않고 알림에만(끝 칸 None)
    return keep


def letter_codes(sheet, tags):
    """번호 자리에 숫자 대신 글자만 적힌 부호('E' 아래 'FSD' = 승강기 문). 부호로 읽지 않으므로 알리기만 한다.
    같은 장의 다른 부호(3개 이상)에서 번호가 종류 글자의 어느 쪽에 얼마나 떨어져 있는지 재고, 그 자리에 있는 한두 글자만 본다."""
    pairs = [(t[3], t[4]) for t in tags if t[3] is not t[4]]
    if len(pairs) < 3:
        return Counter()
    med = lambda v: sorted(v)[len(v) // 2]
    dx, dy = med([u.cx - t.cx for t, u in pairs]), med([u.cy - t.cy for t, u in pairs])
    used, out = {id(x) for p in pairs for x in p}, Counter()
    letters = [u for u in sheet.texts if LETTER.match(u.text.strip()) and u.text.strip() not in KNOWN and id(u) not in used]
    for t in sheet.texts:
        if id(t) in used or t.text.strip() not in KNOWN:
            continue
        h = s2._height(t)
        for u in letters:
            if abs(u.cx - t.cx - dx) <= .6 * h and abs(u.cy - t.cy - dy) <= .6 * h and .6 <= s2._height(u) / max(h, 1e-9) <= 1.7 \
                    and s2._enclosed(sheet, t, u, h):
                out[f"{t.text.strip()}-{u.text.strip()}"] += 1
                break
    return out


def _noted_floors(floors, codes, texts):
    """층이 여러 개인 장에 같은 종류 부호가 둘 이상 같은 수로 찍혀 있고, 장 안의 글 '층 : … 부호' 가
    그 장의 층을 부호끼리 겹침 없이 빠짐 없이 나누면 {부호: (층 목록, 글)}. 하나라도 어긋나면 {}.
    글에 나오지 않는 부호(모든 층에 있는 것)는 보지 않는다. 동 이름이 앞에 붙은 부호('101동·AG-2')는 뗀 이름으로 찾는다."""
    if len(codes) < 2 or not all(re.fullmatch(r"\d+F", x) for x in floors):
        return {}
    have = {int(x[:-1]) for x in floors}
    plain = Counter(c.split("·")[-1] for c in codes)
    got = {c.split("·")[-1]: (set(), []) for c in codes if plain[c.split("·")[-1]] == 1}
    for text in texts:
        m = FLOOR_NOTE.match(text.strip())
        if m and m.group(3) in got:
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
            got[m.group(3)][0].update(have & set(range(min(a, b), max(a, b) + 1)))
            got[m.group(3)][1].append(text.strip())
    got = {c: got[c.split("·")[-1]] for c in codes if got.get(c.split("·")[-1], (0, 0))[1]}
    sets = [v[0] for v in got.values()]
    if len(got) < 2 or len({codes[c] for c in got}) != 1 or not all(sets) or sum(len(v) for v in sets) != len(have) or set().union(*sets) != have:
        return {}
    return {c: ([x for x in floors if int(x[:-1]) in s], n[0]) for c, (s, n) in got.items()}


def pick(per_frame, have_types, door_list=False, unused=(), noted=None):
    """per_frame: [(창호평면도인가, 층 목록, [(부호, 종류[, 원·네모 안인가])][, 장 안의 글])] — 층이 같은 장은 이미 한 장으로 골라져 있어야 한다.
    have_types: 일람표에서 부호를 하나라도 읽은 종류. door_list: 문 번호 목록형 일람표가 있음.
    unused: 수량에 쓰지 않은 평면도 장의 [(부호, 종류, …)] — 거기에만 있는 부호는 알림.
    noted: dict 를 주면 '층 : 부호' 글로 층을 좁힌 부호 → 글 을 담는다.
    반환: (줄로 낼 {부호: {층: 수}}, 알림만 할 {종류: {부호: 자리 수}})"""
    seen = defaultdict(lambda: [Counter(), Counter()])          # 종류 → [창호평면도 부호별 자리, 그 밖 평면도 부호별 자리]
    boxed = Counter()                                           # 샤프트 표기와 헷갈리는 종류: 창호평면도의 원·네모 안 자리 수
    total = Counter()                                           # 층 수를 곱한 자리(기준층 한 곳도 여러 개다)
    loose = defaultdict(Counter)                                # 도형 밖에만 적힌 부호(세지 않음)
    for is_tagplan, floors, tags, *_ in per_frame:
        for code, typ, *box in tags:
            if typ not in have_types and box and box[0] is None:
                loose[typ][code] += 1
            elif typ not in have_types:
                total[typ] += max(1, len(floors))
                seen[typ][0 if is_tagplan else 1][code] += 1
                if is_tagplan and (not box or box[0]):
                    boxed[typ] += 1
    rows, warn = defaultdict(Counter), {}
    add = set()
    for typ, (tp, other) in seen.items():
        both = tp + other
        if typ in KNOWN:
            if total[typ] < 2:
                continue
            n_tp = boxed[typ] if typ in AMBIGUOUS else sum(tp.values())
            if n_tp >= 2 and typ not in CURTAIN and not (door_list and typ in DOORS):
                add.add(typ)
                if other:                                       # 창호평면도가 없는 층에만 있는 자리는 줄에 못 넣으므로 알린다
                    warn[typ] = dict(other)
            else:
                warn[typ] = dict(both)
        elif len(tp) >= 2 and sum(tp.values()) >= 3:
            warn[typ] = dict(tp)
    for is_tagplan, floors, tags, *texts in per_frame:
        if not is_tagplan:
            continue
        by_type = defaultdict(Counter)
        for code, typ, *box in tags:
            if typ in add and not (box and box[0] is None) and (typ not in AMBIGUOUS or not box or box[0]):
                by_type[typ][code] += 1
        for typ, codes in by_type.items():
            only = _noted_floors(floors, codes, texts[0]) if texts and CFG["층주기"] else {}
            for code, n in codes.items():
                fl, text = only.get(code, (floors, ""))
                if text and noted is not None:
                    noted[code] = text
                for x in fl:
                    rows[code][x] += n
    for typ, codes in loose.items():
        left = {c: n for c, n in codes.items() if c not in rows and c not in warn.get(typ, ())}
        if typ in KNOWN and left:
            warn.setdefault(typ, {}).update(left)
    extra = defaultdict(Counter)                                # 수량에 쓰지 않은 장에만 있는 부호
    for code, typ, *_ in unused:
        if typ in KNOWN and typ not in have_types and code not in rows and code not in warn.get(typ, ()):
            extra[typ][code] += 1
    for typ, codes in extra.items():
        if sum(codes.values()) >= 2 or typ in add:
            warn.setdefault(typ, {}).update(codes)
    return dict(rows), warn


def letter_message(per_sheet, have_codes=()):
    """per_sheet: [(층 목록, letter_codes)] → 확인사항 글 또는 None. 한 장에 두 곳뿐이어도 층마다 있으면 알린다(모두 2곳 이상)."""
    n = Counter()
    for floors, got in per_sheet:
        for c, k in (got or {}).items():
            if c not in have_codes:
                n[c] += k * max(1, len(floors))
    n = {c: k for c, k in n.items() if k >= 2}
    if not n:
        return None
    return ("번호 자리에 글자만 적힌 부호는 읽지 않아 결과에 없음: " + ", ".join(f"{c} {k}곳" for c, k in sorted(n.items()))
            + (" (E 는 승강기 문인 때가 많음)" if any(c.endswith("-E") for c in n) else "") + " → 창호 범위에 드는지 도면 확인")


def messages(rows, warn):
    """확인사항에 올릴 글."""
    def brief(by_code):
        codes = sorted(by_code)
        return ", ".join(codes[:8]) + (" …" if len(codes) > 8 else "")
    out = []
    if rows:
        by = defaultdict(Counter)
        for code, fl in rows.items():
            by[code.split("·")[-1].split("-")[0]][code] += sum(fl.values())
        out.append("평면도에 부호가 있는데 일람표에서 그 종류를 못 읽음 → '크기 없음' 줄로 수량만 냄(크기·재질은 도면에서 확인): "
                   + "; ".join(f"{t} {sum(c.values())}곳({brief(c)})" for t, c in sorted(by.items())))
    if warn:
        out.append("평면도에 부호가 있는데 일람표에서 그 종류를 못 읽어 결과에 없음: "
                   + "; ".join(f"{t} {sum(c.values())}곳({brief(c)})" for t, c in sorted(warn.items())) + " → 도면 확인")
    return out
