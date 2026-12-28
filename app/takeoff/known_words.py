"""v63: 새로 확정하는 자리(큰 틀 철물·강화도어, SSD-8E·17·31 식 유리 보류 풀기)의 근거 글을 아는 말로 끝까지 풀어 본다.
막을 낱말을 세지 않는다: 칸 글 하나하나가 아래 꼴에 처음부터 끝까지 맞아야 하고, 하나라도 아니면 그 글을 까닭에 적고 앞 버전(v62) 동작으로 둔다.
아는 말과 꼴은 이 파일에만 둔다. Q현장 창호일람표·도어일람표의 실제 글과 일람표 405묶음의 문 부호 글에서 뽑았다(근거 표: work/v63/보고_v63_가.md '보완 3').
새 현장에서 모르는 말이 나오면 도면에서 뜻을 확인하고 넣는다. 확정을 뒤집을 수 있는 말(변경·삭제·미적용·별도·참조·예정 따위)은 넣지 않는다."""
import re


def _rx(s):
    return re.compile(s, re.I)


MATERIAL = r"(?:스텐레스스틸|스테인레스|알루미늄|철제|목재|플라스틱)"
FORM = {False: "외여닫이문", True: "[쌍양]여닫이문"}                    # 외여닫이 / 두 짝 여닫이. 자동·미닫이·접이·회전 문은 모르는 말로 남아 보류된다
COLOR = "(?:불?투명|일반|칼라|로이|복층|접합|강화)"
GLASS = rf"(?:THK\d+(?:\.\d+)?|\d+(?:\.\d+)?T)?{COLOR}*유리"             # 두께 + 색·종류 + 유리
ROLE = r"(?:\((?:DOOR|세이프도어|고정창|FIX)\)|고정창)"                  # 유리의 용도
ZONE = "(?:[A-Z]구간:)?"
FLOOR = r"지[상하]\d+층?"
CODE = r"[A-Z]{0,3}D-?\d+[A-Z]?"                                       # 문 부호: SSD-08e, FSD-05, SD-01

CODES = _rx(rf"(?:(?>{CODE})[/,·~]?)++")                               # (?>…)·++ = 되돌아가 다시 나누지 않음(부호가 스무 개 넘게 붙은 칸에서 끝나지 않던 것)
SPEC = _rx(rf"{ZONE}{GLASS}{ROLE}?(?:[,/]{ZONE}{GLASS}{ROLE}?)*")
MAT = _rx(rf"{GLASS}{ROLE}?")
NAME = {p: _rx(rf"(?:{MATERIAL}?(?:{f}|고정창)(?:/|,|및|$))+") for p, f in FORM.items()}
# 도어일람표 HAND TYPE. Q현장: S/A-S·D/A-S(한 짝), D/A-D(두 짝), LH·RH·LHR·RHR(한 짝), RHR-A·RH-A(두 짝의 여는 짝). SLID 는 없다
HAND = {False: _rx(r"(?:(?:[SD]/A-S|[LR]HR?)(?:[/,]|$))*"), True: _rx(r"(?:(?:D/A-D|[LR]HR?-A)(?:[/,]|$))*")}
# 비고: 빈칸·줄표, 문턱 높이(FL_+100), 같은 문 형식을 다시 적은 것
REMARK = {p: _rx(rf"[-–—.]*|FL_?[+-]?\d+|{MATERIAL}?{f}") for p, f in FORM.items()}
# 그림 칸과 그 위 부호 줄의 글: 치수·기호·개소(층 : 자리). 부호는 자기 이름·앞 번호일 때만 따로 본다(cell)
CELL = _rx("|".join((r"[\d,.]+'?", r"\d+°", "F", r"G\d+", "[XY]", r"FL\.?", "~", "[A-Z]구간", "세이프도어",
                     rf"\d+개소(?:\({FLOOR}(?:~{FLOOR})?:(?:근생|홀)\))?")))
OWN = _rx(r"\(?([A-Z]{0,3}D)-?0*(\d+)[A-Z]?(?::\d+)?\)?")
# 문틀재료·부속재료 행(Q현장 문 부호 53칸의 글 세 가지)
FRAME = _rx(r"THK\d+(?:\.\d+)?SSTPLATE\(헤어라인\)|\d+X\d+X\d+(?:\.\d+)?T스텐레스스틸헤어라인마감|부속철물일체")


# 도어일람표의 번호·층·위치·개소·SET 칸은 자유로 적는 칸이라 아는 말로 다 풀 수 없다. 줄 자체를 없애는 글만 본다(보조)
VOID = _rx("삭제|취소|제외|미시공|DELETE|CANCEL")


def _bare(s):
    return re.sub(r"\s", "", s or "")


def tempered(mat):
    """재료 글 전체가 아는 유리 꼴이고 그 안에 '강화' 가 있는가. '강화유리 미사용'·'일반유리(강화 X)'·'반강화유리' 는 꼴에 안 맞는다."""
    s = _bare(mat)
    return bool(MAT.fullmatch(s)) and "강화" in s


def name_ok(name, pair):
    s = _bare(name)
    return bool(NAME[pair].fullmatch(s) and re.search(FORM[pair], s))


def _who(s):
    """문 부호 글의 이름과 앞 번호: 'SSD-08e', '(SSD08e: 900' → ('SSD', '8'). 문 부호 꼴이 아니면 None."""
    m = OWN.fullmatch(_bare(s))
    return m and (m[1].upper(), m[2])


def _bottom(sh, ev):
    """자기 칸의 아래끝: 유리 행 글 아래에서 칸 폭을 다 지나는 첫 가로선(없으면 유리 행 글의 아래끝). Q현장에서 그 아래 줄은 다음 칸의 부호·개소 줄이다."""
    x0, _, x1, _ = ev.region
    return min((s[1] for s in sh.segments or () if abs(s[1] - s[3]) < 2 and s[1] > ev.box[3] and min(s[0], s[2]) <= x0 + 60 and max(s[0], s[2]) >= x1 - 60), default=ev.box[3])


def _legend(it, ev):
    """자기 그림 칸에 쓰인 유리 기호(G숫자)가 모두 범례에 있고, 그 글이 아는 유리 꼴로 끝까지 읽히고, 그 유리와 용도(고정창 / 문)가 사양 행과 부딪치지 않는가. 까닭 또는 ''.
    'G2 : THK12 강화유리(삭제)' 는 모르는 말, 'G2 - THK12 …' 는 범례로 못 읽은 글(기호를 못 찾음), 'G2 : THK12 강화유리(고정창)' 은 사양 행이 '12T 강화유리(DOOR)' 이면 부딪친다."""
    from .glass_review import _bare as mat, _inside, legend_table, spec_roles
    same = lambda s: re.sub(r"^(\d+(?:\.\d+)?)T", r"THK\1", mat(s).upper()).removesuffix("고정창")       # '12T' 와 'THK12' 는 같은 두께
    (leg, why), roles = legend_table(it.region_sheet), spec_roles((ev.glass or "").upper())
    fixed = {same(m) for m in roles["fixed"] + roles["other"] if m in roles["fixed"] or m.endswith("고정창")}      # 괄호 없이 적은 'THK24로이복층유리고정창' 도 고정창
    door = {same(m) for m in roles["door"] + roles["other"] if not m.endswith("고정창")}                            # 용도를 안 적은 유리는 문일 수 있다
    for k in sorted({s for v in it.region_sheet.texts if _inside(v.cx, v.cy, ev.region) and re.fullmatch(r"G\d+", s := _bare(v.text).upper())}):
        if k not in leg:
            return f"그림의 유리 기호 {k} 를 범례에서 읽지 못함" + (f"({why})" if why else "")
        s = _bare(leg[k])
        if not MAT.fullmatch(s):
            return f"범례 '{k} : {leg[k]}' 에 모르는 말이 있음"
        for_fix, for_door = re.search(r"\((?:고정창|FIX)\)$|고정창$", s, re.I), re.search(r"\((?:DOOR|세이프도어)\)$", s, re.I)
        if same(s) not in door | fixed or for_fix and same(s) in door or for_door and same(s) not in door:
            return f"범례 '{k} : {leg[k]}' 이 사양 행 '{ev.glass}' 과 다름"
    return ""


def cell(it, ev, pair):
    """부호 it 의 일람표 칸(부호·개소 줄, 그림 칸, 그 아래 명칭·문틀재료·부속재료·유리 행)이 아는 말로 다 풀리고 문 형식이 그림에서 읽은 문(pair: 두 짝 / 아니면 외여닫이)과 같은가. 까닭 또는 ''."""
    kind = "두 짝 여닫이문" if pair else "외여닫이문"
    if not name_ok(ev.name, pair):
        return f"명칭 '{ev.name}' 을 {kind}(과 고정창)으로 끝까지 읽지 못함"
    if not SPEC.fullmatch(_bare(ev.glass)):
        return f"사양 행 '{ev.glass}' 에 모르는 말이 있음"
    bad = _legend(it, ev)
    if bad:
        return bad
    (x0, y0, x1, _), low, me = ev.region, _bottom(it.region_sheet, ev), _who(it.code)
    for v in it.region_sheet.texts:
        h, s = max(v.y1 - v.y0, 1), _bare(v.text)
        if not (s and x0 <= v.cx <= x1 and y0 - 5 * h < v.cy <= low):
            continue
        who = _who(s)
        if who != me if who else not any(p.fullmatch(s) for p in (CELL, SPEC, NAME[pair], FRAME)):
            return f"창호일람표 자기 칸에 모르는 글 '{v.text.strip()}' 이 있음"
    return ""


def rows(door_rows, pair):
    """이 부호의 도어일람표 줄: 부호 칸이 부호로 끝까지 읽히고, 문 형식(HAND TYPE)이 그림에서 읽은 문과 같고, 비고가 아는 말뿐인가. 까닭 또는 ''.
    문 형식·비고의 빈칸은 통과. 자유로 적는 칸(번호·층·위치·개소·SET)은 줄을 없애는 글(VOID)이 있을 때만 막는다."""
    for r in door_rows or ():
        for k in ("no", "frm", "to", "qty_raw", "set_raw", "floor"):
            if VOID.search(_bare(str(r.get(k) or ""))):
                return f"도어일람표 이 부호의 줄에 '{str(r[k]).strip()}' 글이 있음"
        if not CODES.fullmatch(_bare(r["type"])):
            return f"도어일람표 부호 칸 '{r['type']}' 을 부호로 끝까지 읽지 못함"
        if not HAND[pair].fullmatch(_bare(r.get("hand"))):
            return f"도어일람표 HAND TYPE '{r['hand']}' 을 그림의 {'두 짝' if pair else '외'}여닫이문으로 읽지 못함"
        if not REMARK[pair].fullmatch(_bare(r.get("remarks"))):
            return f"도어일람표 비고 '{r['remarks']}' 에 모르는 말이 있음"
    return ""
