"""v63 ③: 빠진 것을 알리는 글과 검토도면에 적을 글.

이 파일은 수량·면적·길이를 계산하거나 바꾸지 않는다. 이미 나온 결과를 읽어 글만 만든다.
- 유리 면적을 못 낸 창: 확인사항 맨 앞 줄(run.py → apply), 견적서 초안의 빈 줄(estimate_out), 검토도면의 '유리 못 읽음'(review)이
  모두 여기의 unread_glass 한 곳에서 고른 같은 목록을 쓴다.
- 문짝 유리를 뺀 부호: '유리문_유리' 시트와 같은 장부(tempered_glass.apply 의 ledger)에서 글을 만든다.

견적서 초안은 저장된 결과 엑셀만 읽으므로, 고르는 조건에는 엑셀에도 그대로 있는 칸(부호·명칭·프레임·유리/마감·수량·면적·유리)만 쓴다.
다른 모듈을 파일 첫머리에서 불러오지 않는다(estimate_out 을 혼자 실행할 때도 쓰인다).
"""
import re
from collections import namedtuple
from decimal import Decimal
from math import fsum

SEP = "·"                    # 여러 동 현장의 부호 구분('1동·PW-1'), buildings.SEP 와 같다
WIN_CODE = re.compile(r"^(?:AW|PW|PPW|WW|CW|ACW|CAW|SSW|FSW)(?![A-Z])")      # AWD(미서기문) 같은 문 부호는 창이 아니다(AD현장)
# 문 부호('SSDW' 유리문)·그릴('AGW')·피트('RSW') 로도 쓰는 부호: 글에 '창'·'커튼월' 이나 유리 글이 있고 문 이름이 없을 때만 창
WIN_CODE_SAID = re.compile(r"^(?:AGW|APW|AAW|ADW|SSDW|MW|SPW|RSW)(?![A-Z])")
DOOR_SAID = re.compile(r"(?<![A-Z])DOORS?(?![A-Z])|(?:루버|그릴|갤러리|셔터)\s*(?:도어|문(?!\s*틀))", re.I)    # 위 부호에서 문이라고 적은 말
EN_BLOCK = r"(?:GRILL|LOUVER|LOUVRE|LOUBER|SHUTTER)[A-Z]*"
NO_GLASS = re.compile(r"그릴|루버|갤러리|셔터|GALLERY|" + EN_BLOCK, re.I)
# 이름 낱말: '알루미늄 고정창', '커튼월', '미서기문' …  '문틀'·'문선'·'커튼월바' 처럼 뒤에 글자가 더 붙은 것과 '문 틀'·'커튼월 바' 는 이름이 아니다
# 영문은 그릴·루버·셔터와 WINDOW·CURTAIN WALL 만 본다. GALLERY 는 방 이름일 수 있고, 'DOOR : THK12 강화유리' 는 재료 줄이라(R현장) 이름으로 보지 않는다
NAME_WORD = re.compile(r"(?<![A-Z])(?:" + EN_BLOCK + r"|WINDOWS?|CURTAIN\s*WALL)(?:창호|창문|창|도어|문)?(?![A-Z가-힣])"
                       r"|[가-힣]*(?:커튼월(?!\s*(?:바|프레임)(?![가-힣]))|창호|창문|창|문(?!\s*틀)|도어|셔터|루버|그릴|갤러리)(?![가-힣])", re.I)
ADDED = r"\s*(?:[:：]|포함|일체|부착|설치|별도|겸)"      # 이 글이 뒤따르면 그 창의 이름이 아니라 딸린 것·재료 줄이다('GRILL 부착', '커튼월 도어 포함')
# '커튼월 도어' 처럼 바로 이어 적은 이름은 뒤쪽이 이름이다('커튼월 및 도어'·'커튼월, 자동문' 은 둘 다 있는 것)
CW_HEAD = re.compile(r"(?:커튼월|CURTAIN\s*WALL)\s+(?=(?:[가-힣]*(?:도어|(?<!창)문(?!\s*틀)|루버|그릴|갤러리|셔터)|" + EN_BLOCK + r")(?![A-Z가-힣])(?!" + ADDED + "))", re.I)
CW_DOOR = re.compile(r"(?:커튼월|CURTAIN\s*WALL)\s*DOORS?(?![A-Z가-힣])(?!" + ADDED + ")", re.I)
# 그릴·루버뿐인 이름인지 볼 때 쓰는 '유리가 있다' 는 글. 프레임 칸은 도면 글이 섞여 있어 '유리' 라는 칸 이름만으로는 보지 않는다
NOT_GLASS = re.compile(r"[가-힣]*유리\s*(?:는|은|가)?\s*[:：-]?\s*(?:없음|없슴|없는|미설치|無|무(?![가-힣]))|(?<![가-힣])무\s*유리|(?:NO|W/O|WITHOUT)\s*GLASS", re.I)
GLASS = re.compile(r"유리(?!섬유|면|솜)|글라스|GLASS|GLAZ|복층|로이|LOW-?E|접합|망입|강화", re.I)
GLASS_FRAME = re.compile(r"[가-힣]+유리(?!섬유|면|솜)|\d\s*(?:T|MM|㎜)?\s*유리|글라스|GLASS|GLAZ|복층|로이|LOW-?E", re.I)
FIXED = re.compile(r"(?<![A-Z0-9.])F(?![A-Z0-9.])|(?<![A-Z])FIX(?:ED)?(?![A-Z])(?!\s*(?:[가-힣]*(?:루버|그릴|갤러리)|" + EN_BLOCK + "))", re.I)     # 고정 유리 칸 표시(1 F.L.·2F 는 층)
PART = re.compile(r"일부|상부|하부|중앙|측면|부분")
# 문 부호에 고정 유리(또는 창)가 같이 있다는 글: '고정 및 외여닫이문'(O현장)·'고정창'·그림의 고정 유리 칸 표시 F(K현장)·FIX(L현장 SD-3).
# 재료 줄의 '투명유리(FIX)'(문짝 안 들창일 수 있음, L현장 PD)·'DOOR, FIX : 강화유리'(문짝만 있는 문에도 적힘, AD현장)와
# 문 종류 칸 '- F F STL STL -'·방 이름 F/R(R현장)은 고정 유리 표시가 아니다
FIXED_MARK = re.compile(r"고정\s*(?:및|[+·,/])\s*[가-힣]*(?:문|도어|창)(?![가-힣])|고정\s*(?:창(?!호)|유리)"
                        r"|(?<![A-Z0-9./])F(?![A-Z0-9./])(?!(?:\s+F(?![A-Z0-9./]))*\s+STL)"
                        r"|(?<![A-Z])(?<!유리\()(?<!유리 \()FIX(?:ED)?(?![A-Z])(?!\s*[:：])(?!\s*(?:[가-힣]*(?:루버|그릴|갤러리)|" + EN_BLOCK + "))", re.I)
# v67: 창 부호의 이름·사양에 문짝(문·자동문)이 들어 있다는 말. '도어클로저'·'문틀'·'창문' 같은 말은 아니다
LEAF_SAID = re.compile(r"(?<![A-Z])DOORS?(?![A-Z])(?!\s{0,3}(?:CLOSER|CHECK|STOP|LOCK|HANDLE))"
                       r"|자동\s{0,3}(?:문(?!\s{0,3}틀)|도어)|유리\s{0,3}(?:여닫이\s{0,3})?(?:문(?!\s{0,3}[틀선])|도어)|여닫이\s{0,3}(?:유리\s{0,3})?문(?!\s{0,3}[틀선])"
                       r"|(?<![가-힣])도어(?!\s{0,3}(?:클로|체크|스톱|스토퍼|록|락|핸들|아이|손잡))|강화\s{0,3}도어", re.I)
SIZE = "창 전체 크기(폭×높이×수량) 합"      # 유리를 못 낸 부호의 크기를 적을 때 쓰는 말(유리 면적이 아니다)
UNREAD = "유리 못 읽음"       # 검토도면의 그 부호 자리에 적는 글
BLANK = "면적 빈칸"           # 유리_확인자리 판정 낱말의 앞부분(이미 따로 알리는 부호)


# ---- v64 유리 행(glass_row.py, derived 의 '유리 행 판정'): 유리_확인자리 시트의 판정 낱말. 견적서 초안은 이 낱말로 v58 판정과 가른다
ROW = {"채움": "채움(유리 행)", "보류": "보류(유리 행)", "뺌": "뺌(유리 아님)", "확인": "확인(유리 여부)", "못읽음": "못 읽음(유리 행)"}
ROW_ZERO = "유리 아님(원래 빈칸)"      # 그릴·루버인데 앞 버전에서도 유리와 코킹이 비어 있어 뺄 값이 없던 부호
ROW_NOQTY = "읽음(수량 없어 합계에 없음)"      # 유리 종류와 범위는 읽었으나 수량을 못 정한 창
ROW_BLOCK = "읽음(유리를 비워 합계에 없음)"      # 읽었으나 다른 까닭(창틀 없는 구간 등)으로 유리를 비운 창
ROW_STATE = dict({v: k for k, v in ROW.items()}, **{ROW_NOQTY: "채움", ROW_BLOCK: "채움", ROW_ZERO: "뺌"})


def row_word(d):
    """파생물량 부호별 줄 d 의 판정 낱말. 뺀 값이 없는 '뺌' 은 원래 빈칸이던 부호다."""
    return ROW_ZERO if d["유리 행 판정"] == "뺌" and not (d.get("유리 뺀 면적") or d.get("유리주위코킹 뺀 길이")) else ROW[d["유리 행 판정"]]


ROW_COLS = ["읽은 유리 종류", "앞 값(유리 행을 읽기 전)", "참고 창 크기 ㎡(창 전체 크기, 유리 면적 아님)", "유리주위코킹", "채운 유리 면적 ㎡(합계에 더한 값)", "반올림 전 면적 ㎡(합계 계산용)"]
NO_SUM = "합계를 못 냄(반올림 전 면적이 없는 부호가 있음, 파생물량 유리 줄에서 확인)"
HOLD = "유리 보류"             # 검토도면의 보류 창에 적는 글의 앞부분
IS_GLASS = " 있어 유리인지 확인"
# 보류 까닭(긴 글) → 확인사항·초안·검토도면에 적는 짧은 글. 긴 글은 유리_확인자리 시트에 있다
SHORT = [(re.compile(a), b) for a, b in (
    (r"폭·높이가 없어", "크기를 못 읽음"), (r"빗금 친 칸", "그림에 빗금 친 칸이 있어 유리인지 확인"), (r"X표 \d+칸", "그림에 X표 친 칸이 있어 유리인지 확인"),
    (r"그림에 다른 재료 글이 붙어 있음", "그림에 다른 재료 글이 있어 유리인지 확인"), (r"사양 행에 다른 재료가", "사양 행에 다른 재료가 적힌 자리가 있어 유리 범위 확인"), (r"방화창 — ", "방화창이라 유리 사양 확인"),
    (r"이중창과 고정창이 한 틀", "이중창과 고정창이 한 틀이라 고정창의 겹수 확인"), (r"적힌 창에 (?:고정창|문)이 있음", "외부·내부 유리가 따로 적혀 있어 겹수 확인"),
    (r"이중창과 문이 한 틀", "이중창과 문이 한 틀이라 문짝 유리의 겹수 확인"), (r"이중창과 어긋나는 글", "이중창과 어긋나는 글이 있어 겹수 확인"),
    (r"유리 글에 다른 재료\('.+'\)가 같이 적힘", "유리와 그릴·루버가 한 줄에 적혀 유리 범위 확인"), (r"그릴·루버와 창이 한 칸에", "그릴·루버와 창이 같이 적힘"),
    (r"인데 유리 글이 같이 있음", "명칭이 그릴·루버·셔터"), (r"유리 글이 .+ 것뿐", "일부 칸의 유리만 적힘"),
    (r"짝 이름\(.+\)이 (?:창의 어느 칸|어느 유리)", "유리 글의 짝 이름이 어느 칸 것인지 모름"), (r"나머지 조각은 유리 범위", "조각 규격의 나머지 조각은 유리 범위를 못 봄"),
    (r"띠 \d+곳", "유리 표시 없는 띠가 있어 유리인지 확인"), (r"세로 구간 \d+곳", "유리 표시 없는 세로 구간이 있어 유리인지 확인"),
    (r"칸마다 .+표시가 없는 칸 \d+곳", "유리 표시 없는 칸이 있어 유리인지 확인"),
    (r"창틀인지 바닥선인지", "긴 가로선이 창틀인지 바닥선인지 구분하지 못함"), (r"문인지 여는 창인지", "문인지 여는 창인지 구분하지 못한 칸이 있음"),
    (r"창틀이 다름", "치수와 그림의 창틀이 다름"), (r"치수 끝 밖으로 이어짐", "창틀이 치수 밖으로 이어짐"),
    (r"한 부분만 폭·높이로", "창의 한 부분만 크기로 잡힘"), (r"유리 글이 적힌 칸 밖", "크기를 읽은 그림이 옆 칸에 있음"), (r"옆 부호에 더 가까움|유리 글 둘을 한 줄로", "유리 글이 옆 부호 것일 수 있음"),
    (r"두 줄 창틀이 아님", "치수 끝이 창틀 선이 아님"), (r"그려진 길이보다 큼", "중간을 줄여 그린 그림"),
    (r"비스듬히 이어지는", "비스듬히 이어진 창이 더 있음"), (r"의 것으로 보임", "그림이 다른 부호의 것으로 보임"),
    (r"칸에 적힌 크기", "칸에 적힌 크기와 다름"), (r"그림 비례로 추정한 값", "추정한 크기가 그림의 창틀과 다름"), (r"뜻을 모르는 말", "유리 글에 모르는 말이 있음"), (r"지시선 끝이 창틀 안인지", "유리 글의 지시선 끝을 못 잼"), (r"유리 범위를 재지 못함", "유리 범위를 못 잼"))]


def short_why(why):
    """보류 까닭의 짧은 글. 까닭이 여럿이면 모두(뺀 것 없이) 적는다."""
    got = [b for a, b in SHORT if a.search(why or "")]
    ask = [b for b in got if b.endswith(IS_GLASS)]       # '빗금 친 칸, X표 친 칸이 있어 유리인지 확인' : 되풀이하는 끝말은 한 번만
    got = [b for b in got if b not in ask] + [b[:-len(IS_GLASS) - 1] for b in ask[:-1]] + ask[-1:]
    return ", ".join(got) or (why or "").split(" — ")[0]


def _ro(word):
    """'강화' → '강화로', '두께혼합' → '두께혼합으로'. 한글로 끝나지 않으면 '로'."""
    k = ord(word[-1]) - 0xAC00 if word else -1
    return word + ("으로" if 0 <= k < 11172 and k % 28 not in (0, 8) else "로")


def hold_say(label, why):
    """'24T 복층로이로 적혀 있으나 그림에 빗금'"""
    return f"{_ro(label)} 적혀 있으나 {short_why(why)}"


def _safe(errs, what, fn, dflt):
    """v64 의 알림 글 하나를 만든다. 오류가 나면 그 글만 빼고(dflt) errs 에 남긴다. 수량을 정하는 판독이나 앞 버전 함수에는 쓰지 않는다."""
    try:
        return fn()
    except Exception as ex:
        errs.append(f"{what}({type(ex).__name__})")
        return dflt


def _exact(a, raw):
    """부호별 '유리' 칸에 적힌 면적 a(둘째 자리)의 반올림 전 값. 칸의 값과 맞지 않으면(다른 단계가 값을 고침) 칸의 값.
    엑셀은 숫자를 유효숫자 16자리로 적는다: 3.9949999999999997 은 3.995 로 읽혀 3.99 가 4.00 이 된다. 다시 읽어도 둘째 자리가 같은 16자리 값으로 골라, 물량 엑셀과 거기서 만든 초안이 같은 값을 더하게 한다."""
    if raw is None or not abs(float(raw) - a) < 0.0051:
        return a
    raw = float(raw)
    q = Decimal(f"{raw:.16g}")
    if round(float(q), 2) != round(raw, 2):
        q += Decimal((0, (1,), q.adjusted() - 15)) * (1 if float(q) < raw else -1)
    return float(q)


def _cell(text):
    """파생물량_부호별 '유리' 칸 → (유리 종류, ㎡) 또는 None."""
    m = re.match(r"(.+?) ([\d.]+)m2(?: \[|$)", str(text or "").strip())
    return (m.group(1), float(m.group(2))) if m else None


DOOR_IN = re.compile(r"(문짝 (\d+)칸|문으로 보이는 여는 칸 \d+곳)의 유리가 들어 있음")


Fill = namedtuple("Fill", "code kind area door guess alt exact ply")      # exact: area 가 반올림 전 값인가. ply 는 맨 뒤에 둔다


def _fill(code, cell, why, raw=None):
    """새로 채운 창 한 줄 → Fill(부호, 종류, ㎡, 문짝 글, 추정 수량 글, 다르게 볼 면적의 차이 ㎡, 반올림 전 값인가, 겹수 확인 글). 까닭 글은 derived 의 '유리 행 확인' 그대로.
    ㎡ 는 반올림 전 값(raw)이라 합계를 한 번만 반올림한다(물량 합계 = 확인사항 = 견적서 초안)."""
    k, a = _cell(cell)
    a = _exact(a, raw)
    d, g = DOOR_IN.search(why or ""), re.search(r"수량이 추정\([^()]*\)|평면도에 부호가 없어 일람표 개수 [\d.]+개로 낸 창", why or "")
    alt = [float(x.replace(",", "")) * (-1 if s == "−" else 1) for s, x in re.findall(r"유리 [\d,.]+㎡\(([−+])([\d,.]+)\)", why or "")]
    p = re.search(r"유리를 한 겹으로 냄\([^()]*\)", why or "")
    return Fill(code, k, a, d.group(1) if d else "", g.group(0) if g else "", alt[0] if alt else 0, raw is not None, p.group(0) if p else "")


def whole_lines(cells, filled, lines):
    """물량 합계의 유리 줄 가운데 새로 채운 창만으로 된 것 → {종류: 그 줄의 값(물량 합계에 적힌 그대로)}.
    글에 적는 합계는 여기 있으면 이 값을 그대로 쓴다. 부호마다의 면적을 다시 더하면 더하고 빼는 차례가 달라 반올림 경계에서 0.01 이 어긋날 수 있다.
    cells: [(부호, 파생물량_부호별 '유리' 칸)], filled: 새로 채운 부호들, lines: {'유리 24T 복층로이 (m2)': ㎡}."""
    by = {}
    for c, v in cells:
        k = _cell(v)
        if k:
            by.setdefault(k[0], set()).add(c)
    return {k: float(lines[f"유리 {k} (m2)"]) for k, cs in by.items() if cs <= set(filled) and lines.get(f"유리 {k} (m2)") is not None}


def _sum(fill, line=None):
    """새로 채운 창들(Fill)의 유리 합계 글 '8.50㎡'. line: whole_lines. 반올림 전 값이 없는 부호가 있으면 다시 더하지 않고 NO_SUM."""
    ks = {t.kind for t in fill}
    if len(ks) == 1 and ks <= set(line or ()):
        return f"{round(line[next(iter(ks))], 2):,.2f}㎡"
    return f"{fsum(t.area for t in fill):,.2f}㎡" if all(t.exact for t in fill) else NO_SUM


def row_groups(facts, lines=None):
    """유리 행 판정 묶음: 채움 = [Fill], 뺌 = [(부호, 뺀 유리 ㎡, 뺀 코킹 m)], 확인 = [(부호, 그대로 둔 유리 칸 글, 까닭, 유리주위코킹 m)], 줄 = whole_lines.
    lines: 물량 합계의 유리 줄 {'유리 24T 복층로이 (m2)': ㎡}."""
    out = {"채움": [], "뺌": [], "확인": []}
    for f in facts:
        st = f.get("row")
        if st == "채움" and _cell(f.get("cell")):
            out[st].append(_fill(f["code"], f["cell"], f.get("why"), f.get("raw")))
        elif st == "뺌":
            out[st].append((f["code"], f.get("cut") or 0, f.get("cut_caulk") or 0))
        elif st == "확인":
            out[st].append((f["code"], f.get("cell") or "", f.get("why") or "", f.get("caulk") or 0))
    out["줄"] = whole_lines([(f["code"], f.get("glass_cell")) for f in facts], [t.code for t in out["채움"]], lines or {})
    return out


def fill_kinds(fill, line=None):
    """새로 채운 창을 종류별로: '24T 복층로이 298.69㎡(AW-1, AW-2)'."""
    by = {}
    for t in fill:
        by.setdefault(t.kind, []).append(t)
    return "; ".join(f"{k} {_sum(v, line)}({', '.join(t.code for t in v)})" for k, v in by.items())


def fill_head(fill, line=None):
    return f"일람표의 유리 칸을 읽어 유리 면적을 넣은 창 {len(fill)}개 {_sum(fill, line)}"


def ply_notes(fill):
    """한 겹으로 냈으나 겹수를 확인할 부호: '유리를 한 겹으로 냄(겹수 확인. 두 겹이면 …): PW-1, PW-2'."""
    ply = {}
    for t in fill:
        if t.ply:
            ply.setdefault(t.ply, []).append(t.code)
    return [f"{p}: {', '.join(cs)}" for p, cs in ply.items()]


def ply_caulk(facts):
    """견적서 초안의 유리주위코킹 줄에 붙일 겹수 확인 글(m 로): 한 겹으로 냈으나 겹수를 확인할 창의 코킹 길이."""
    by = {}
    for f in facts:
        p = f.get("caulk") and f.get("row") == "채움" and _cell(f.get("cell")) and _fill(f["code"], f["cell"], f.get("why")).ply
        if p:
            by.setdefault("두 겹이면" in p, []).append(f)
    return [f"한 겹으로 냄(겹수 확인. 두 겹{'이면' if k else '인 부분이 있으면'} 이 창의 코킹 {sum(f['caulk'] for f in v):,.2f}m 도 {'두 배' if k else '더 늘어남'}): {', '.join(f['code'] for f in v)}"
            for k, v in by.items()]


def blank_caulk(src, u):
    """견적서 초안의 유리주위코킹 줄에 붙일 글: 유리 면적을 못 낸 창(u = unread_glass)의 코킹이 합계에 들어 있으면 그 수와 길이. 없거나 유리 행을 읽지 않은 결과(스위치 끔, 앞 버전 파일)면 ''."""
    codes, got, rows = {c for c, _ in u["win"]} | set(u["nosize"]), [], src.get("파생물량_부호별", [])
    for d in rows if any(str(e.get("판정") or "").strip() in ROW_STATE for e in src.get("유리_확인자리", [])) else ():
        try:
            v = float(str(d.get("유리주위코킹")).replace(",", ""))
        except ValueError:
            continue
        if str(d.get("부호") or "").strip() in codes and v > 0:
            got.append(v)
    return f"유리 면적을 못 낸 창 {len(got)}개의 유리주위코킹 {sum(got):,.2f}m 가 들어 있음" if got else ""


def fill_notes(fill):
    """새로 채운 창 가운데 더 볼 것: 한 겹으로 냈으나 겹수를 확인할 부호, 문짝 유리가 든 부호, 수량이 추정인 부호, 유리 범위를 다르게 볼 수 있는 부호(그때의 차이). 짧은 글 목록."""
    out = ply_notes(fill)
    out += [f"{t.code} {t.door}의 유리가 들어 있음" for t in fill if t.door]
    out += [f"{t.code} {t.area:,.2f}㎡ 는 {t.guess}" for t in fill if t.guess]
    alt = [f"{t.code}({'−' if t.alt < 0 else '+'}{abs(t.alt):,.2f}㎡)" for t in fill if t.alt]
    return out + ([f"유리 범위를 더 볼 창(괄호는 다르게 볼 때의 차이) {', '.join(alt)}"] if alt else [])


def cut_list(cut):
    say = [f"{c} " + "·".join(([f"유리 {g:,.2f}㎡"] if g else []) + ([f"코킹 {m:,.2f}m"] if m else [])) for c, g, m in cut if g or m]
    zero = [c for c, g, m in cut if not (g or m)]
    return ", ".join(say) + ((" / " if say else "") + f"원래 빈칸이라 뺄 값이 없던 부호 {len(zero)}개({', '.join(zero)})" if zero else "")


def cut_head(cut):
    """실제로 뺀 값이 있는 부호만 '뺀 부호' 라고 적는다. 앞 버전에서도 비어 있던 그릴·루버는 뺀 것이 없다."""
    g, m, n = sum(t[1] for t in cut), sum(t[2] for t in cut), sum(1 for t in cut if t[1] or t[2])
    say = "·".join(([f"유리 {g:,.2f}㎡"] if g else []) + ([f"유리주위코킹 {m:,.2f}m"] if m else []))
    return ", ".join(([f"유리가 아닌 것으로 보고 뺀 부호 {n}개({say})"] if n else []) + ([f"유리가 아닌 것으로 본 부호 {len(cut) - n}개(원래 빈칸이라 뺄 값 없음)"] if len(cut) > n else []))


def ask_list(ask):
    """유리 여부를 확인할 부호: 지금 유리 칸에 무엇이 있는지로 묶은 글 [(부호들, 지금 값 글, 까닭)] (까닭이 같은 것끼리)."""
    by = {}
    for c, v, w, m in ask:
        now = v.split(" [")[0] or ("유리 칸은 비었고 유리주위코킹만 합계에 있음" if m else "유리도 유리주위코킹도 합계에 없음")
        by.setdefault((now, w), []).append(c)
    return [(v, k[0], k[1]) for k, v in by.items()]


def row_lines(g):
    """확인사항에 넣을 줄. 반환 (앞에 둘 줄 목록, 맨 끝에 둘 줄 목록)."""
    first, last = [], []
    if g["채움"]:
        dn = fill_notes(g["채움"])
        first.append(f"{fill_head(g['채움'], g.get('줄'))}: {fill_kinds(g['채움'], g.get('줄'))}" + "".join(f". {t}" for t in dn) + " → 유리_확인자리 시트의 원문과 일람표를 대조")
    if g["뺌"]:
        first.append(f"{cut_head(g['뺌'])}: {cut_list(g['뺌'])} → 명칭·재료가 그릴·루버·셔터뿐이고 유리 글과 유리 표시가 없음, 유리_확인자리 시트")
    if g["확인"]:
        now = {}
        for cs, v, _ in ask_list(g["확인"]):
            now.setdefault(v, []).extend(cs)
        last.append(f"유리가 있는지, 어디까지 유리인지 확인할 부호 {len(g['확인'])}개(값은 바꾸지 않음): "
                    + " / ".join(f"{', '.join(cs)} {v}" for v, cs in now.items()) + " → 유리_확인자리 시트")
    return first, last


def _kinds(text):
    """이름 글의 낱말을 차례로 '창' / '문' / '막힘'(그릴·루버·셔터) / '커튼월' 로. 영문 낱말도 같은 이름으로."""
    text, out = CW_HEAD.sub("", CW_DOOR.sub("도어", text or "")), []
    for m in NAME_WORD.finditer(text):
        w = m.group()
        if NO_GLASS.search(w):
            if w.endswith("창") or not re.match(ADDED, text[m.end():]):
                out.append("막힘")
        elif w.endswith("도어") or (w.endswith("문") and not w.endswith("창문")):
            out.append("문")
        elif "커튼월" in w or w[:1] in "Cc":
            out.append("커튼월")
        else:
            out.append("창")
    return out


def _says_no_glass(glass):
    """유리 칸 글이 '유리 없음'·'루버' 뿐인가(R현장AG-4)."""
    left = NOT_GLASS.sub(" ", glass or "")            # '유리 없음 (루버)' 의 '유리' 는 유리가 있다는 글이 아니다
    return (left != (glass or "") or bool(NO_GLASS.search(left))) and not GLASS.search(left) and not PART.search(left)


def is_window(code, name="", frame="", glass=""):
    """유리가 있어야 하는 창인가. 이름 칸(명칭)이 비면 사양 글(프레임 칸)에 적힌 이름을 본다.
    창 부호: 이름이 문·그릴·루버·셔터뿐이면 창이 아니다(이름을 못 읽었으면 부호를 믿는다). 그릴·루버뿐이어도 유리 글이나 고정 유리 칸
    표시(F·FIX)가 있으면 유리와 섞인 창이다. 잘못 빼면 유리가 조용히 빠지므로 애매하면 창으로 둔다.
    그 밖의 부호: 이름이 커튼월로 시작하고 문·그릴 이름이 없을 때만(N현장 AC-1)."""
    bare = str(code or "").split(SEP)[-1].strip()
    if _says_no_glass(glass):
        return False
    ks = _kinds(name)
    text, ks = (name, ks) if ks else (frame or "", _kinds(frame))
    said = bool(WIN_CODE_SAID.match(bare)) and "문" not in ks and not DOOR_SAID.search(f"{name} / {frame}")     # 문과 섞인 것은 지금처럼 fixed_mark 가 따로 알린다
    if not (WIN_CODE.match(bare) or said):
        return ks[:1] == ["커튼월"] and "커튼월" in text and not {"문", "막힘"} & set(ks)
    if "창" in ks or "커튼월" in ks or (not ks and not said):
        return True
    if "문" in ks:                                    # '커튼월 도어' 인데 고정 유리 칸이 같이 있으면 커튼월로 둔다
        return bool((CW_HEAD.search(text) or CW_DOOR.search(text)) and FIXED.search(text))
    n, f, left = (NOT_GLASS.sub(" ", t or "") for t in (name, frame, glass))
    return bool(GLASS.search(n + " / " + left) or GLASS_FRAME.search(f) or FIXED.search(n + " / " + f))


def fixed_mark(name="", frame="", glass=""):
    """창 목록에 안 든 부호의 글에 고정 유리·창 표기가 있으면 (그 글, 이름이 창인가), 없으면 None.
    문짝만 있는 유리문(문짝 유리는 원래 합계에 넣지 않는다)과 셔터·그릴·루버는 None."""
    ks = _kinds(name) or _kinds(frame)
    if _says_no_glass(glass) or (ks and set(ks) == {"막힘"}):
        return None
    m = next((m for m in map(FIXED_MARK.search, (name or "", frame or "", glass or "")) if m), None)
    if m:
        return m.group().strip(), "창" in ks and "문" not in ks
    if "커튼월" in ks and "막힘" not in ks:                # '커튼월 및 도어' 처럼 문과 커튼월이 한 부호인 것
        return "커튼월", "문" not in ks
    return None


def unread_glass(facts):
    """facts: 부호마다 dict(code, name, frame, glass, qty, area, listed, read, told).
      area = 창 전체 크기 ㎡(폭×높이×수량, 조각 규격이 있으면 조각 합), 크기를 못 읽었으면 None
      listed = 파생물량_부호별 시트에 줄이 있는가, read = 그 줄의 유리 칸이 차 있는가, told = 이미 '면적 빈칸' 으로 알린 부호인가
      (v64) row = 유리 행 판정(없으면 빠져 있거나 None), label = 읽은 유리 종류, why = 까닭. 보류한 창은 이름과 상관없이 남기고, 뺌 은 넣지 않는다
    반환 dict: win = [(부호, 크기 ㎡)] 큰 것부터, nosize = 크기가 없어 유리도 없는 창,
      mixed = [(부호, 크기 ㎡ 또는 None, 이름이 창인가)] 고정 유리가 있다고 적힌 문 부호(큰 것부터), rest = 유리 칸이 빈 그 밖의 부호 수.
      say = {보류한 창: '24T 복층로이로 적혀 있으나 그림에 빗금'} (있을 때만)."""
    win, nosize, mixed, rest, say = [], [], [], 0, {}
    for f in facts:
        if not f["qty"] or f["read"] or f["told"]:
            continue
        if f.get("row") == "뺌":
            continue
        w = f.get("row") == "보류" or is_window(f["code"], f["name"], f["frame"], f["glass"])
        if f.get("row") == "보류" and f.get("label"):
            say[f["code"]] = _safe(f.setdefault("err", []), f"{f['code']} 보류 까닭", lambda: hold_say(f["label"], f.get("why")), f"{f['label']} 보류")
        if w and f["area"] is None:
            nosize.append(f["code"])
        elif w:
            win.append((f["code"], float(f["area"])))
        else:
            k = fixed_mark(f["name"], f["frame"], f["glass"])
            if k:
                mixed.append((f["code"], None if f["area"] is None else float(f["area"]), k[1]))
            elif f["listed"]:
                rest += 1
    win.sort(key=lambda t: -t[1])
    mixed.sort(key=lambda t: -(t[1] or 0))
    return dict({"win": win, "nosize": nosize, "mixed": mixed, "rest": rest}, **({"say": say} if say else {}))


def leaf_windows(facts, cut=()):
    """유리를 낸 창 부호 가운데 이름·사양에 문짝(DOOR·자동문 등)이 적힌 것 → [(부호, 유리 칸 글, 그 말)]. 문짝 유리를 이미 뺀 부호(cut)는 뺀다."""
    out = []
    for f in facts:
        if not f["qty"] or not f["read"] or f["code"] in cut or not WIN_CODE.match(str(f["code"]).split(SEP)[-1]):
            continue
        m = LEAF_SAID.search(" / ".join(str(f.get(k) or "")[:2000] for k in ("name", "frame", "glass")))
        if m:
            out.append((f["code"], str(f.get("glass_cell") or "").split(" [")[0], m.group().strip()))
    return out


def leaf_line(rows):
    if not rows:
        return ""
    return (f"이름·사양에 문(DOOR·자동문 등)이 적힌 창 부호 {len(rows)}개는 창 전체를 유리로 냄 — 문짝 유리가 섞여 있을 수 있음(면적은 바꾸지 않음): "
            + ", ".join(f"{c} {g}" for c, g, _ in rows[:30]) + (" …" if len(rows) > 30 else "") + " → 일람표 그림에서 문짝 확인")


def _m2(v):
    return f"{v:,.1f}㎡"


def _said(u, c):
    t = (u.get("say") or {}).get(c)
    return f"({t})" if t else ""


def win_list(u):
    return ", ".join(f"{c} {_m2(a)}{_said(u, c)}" for c, a in u["win"])


def nosize_list(u):
    return ", ".join(c + _said(u, c) for c in u["nosize"])


def marks(u):
    """검토도면 일람표 장에 적히는 표시 글: '유리 못 읽음', '유리 보류'."""
    say = u.get("say") or {}
    return "·".join(f"'{t}'" for t, on in ((UNREAD, any(c not in say for c, _ in u["win"])), (HOLD, bool(say))) if on)


def total(rows):
    """[(부호, 크기 ㎡ 또는 None, …)] 의 크기 합 글. 크기를 못 읽은 것이 있으면 몇 개인지도."""
    none = sum(1 for t in rows if t[1] is None)
    return _m2(sum(t[1] or 0 for t in rows)) + (f", 크기 없는 {none}개는 빠짐" if none else "")


def code_list(rows):
    return ", ".join(f"{t[0]} " + ("(크기 없음)" if t[1] is None else _m2(t[1])) for t in rows)


def mixed_head(u):
    """'문과 고정 유리가 섞인 부호 14개'. 일람표 이름이 창인 문 부호(AD현장 AD-19 '알루미늄 고정창')는 따로 적는다."""
    n, w = sum(1 for t in u["mixed"] if not t[2]), sum(1 for t in u["mixed"] if t[2])
    return ", ".join(([f"문과 고정 유리가 섞인 부호 {n}개"] if n else []) + ([f"이름이 창으로 적힌 문 부호 {w}개"] if w else []))


def unread_lines(u):
    """확인사항에 넣을 줄. 반환 (맨 앞에 둘 줄 목록, 맨 끝에 둘 줄 목록)."""
    first, last = [], []
    no = f"크기 없는 창 {len(u['nosize'])}개({', '.join(u['nosize'])})는 별도" if u["nosize"] else ""
    no = no.replace(", ".join(u["nosize"]), nosize_list(u)) if u.get("say") and no else no
    rest = (f"{u['rest']}개는 파생물량_부호별 시트(문·루버처럼 유리가 없는 것이 많지만, 글에 표시가 없어 못 가린 고정 유리 딸린 문도 있을 수 있음)" if u["rest"] else "")
    if u["win"]:
        t = (f"유리 면적을 못 낸 창 {len(u['win'])}개 — 유리 합계에 들어 있지 않음"
             f"({SIZE} {total(u['win'])}, 유리 면적 아님): {win_list(u)}")
        t += " → 일람표에서 유리 종류와 면적을 확인해 넣을 것(검토도면 일람표 장에 " + marks(u) + " 표시)"
        for x in (no, rest and "유리 칸이 빈 그 밖의 부호 " + rest):
            t += ". " + x if x else ""
        first.append(t)
    elif no:
        first.append(f"유리 면적을 못 낸 창 — 크기 없는 창 {len(u['nosize'])}개: {nosize_list(u)} → 유리 합계에 들어 있지 않음")
    if u["mixed"]:
        first.append(f"{mixed_head(u)}{'도' if first else '는'} 유리를 못 냄 — 유리 합계에 들어 있지 않음"
                     f"({SIZE} {total(u['mixed'])}, 유리 면적 아님): {code_list(u['mixed'])}"
                     " → 일람표에서 고정 유리 면적을 확인해 넣을 것(문짝 유리는 넣지 않음)")
    if rest and not u["win"]:
        last.append(f"유리 칸이 빈 {'그 밖의 ' if first else ''}부호 " + rest)
    return first, last


def confidence_reason(u):
    """신뢰도 이유 한 줄(짧게: 부호 목록은 확인사항 맨 앞 줄에만). 못 낸 창이 없으면 ''."""
    n, z, out = len(u["win"]), len(u["nosize"]), []
    if n:
        out.append(f"유리 면적을 못 낸 창 {n}개(창 전체 크기 합 {total(u['win'])}" + (f", 크기 없는 창 {z}개는 별도" if z else "") + ")")
    elif z:
        out.append(f"유리 면적을 못 낸 창 {z}개(크기도 못 읽음)")
    if u["mixed"]:
        out.append(("" if out else "유리 면적을 못 낸 것: ") + f"{mixed_head(u)}(창 전체 크기 합 {total(u['mixed'])})")
    return ", ".join(out) + " — 이 부호들의 유리는 합계에 들어 있지 않음" if out else ""


def lower_confidence(meta, u, g=None):
    """유리 면적을 못 낸 창(또는 고정 유리가 섞인 문 부호)이 있으면 신뢰도 이유 맨 앞에 적고 '높음' 을 '보통' 으로 낮춘다(보통·낮음은 그대로). 계산은 confidence.py 그대로.
    v64: 그 창을 새로 채웠거나 유리가 아니라고 보고 뺀 현장(g = row_groups)도 사람이 대조하기 전이므로 등급을 올리지 않고 같은 자리에 이유를 적는다."""
    why = [confidence_reason(u)]
    if g and g["채움"]:
        why.append(f"{fill_head(g['채움'], g.get('줄'))} — 일람표 원문과 대조 전(유리_확인자리 시트)")
    if g and g["뺌"]:
        why.append(f"{cut_head(g['뺌'])} — 유리_확인자리 시트")
    why = [t for t in why if t]
    if not why or not meta.get("_confidence"):
        return
    grade, reasons = meta["_confidence"]
    grade, reasons = {"높음": "보통"}.get(grade, grade), why + list(reasons)
    meta["_confidence"] = (grade, reasons)
    meta["현장 신뢰도"] = grade + " — " + "; ".join(reasons)


def frame_area(it):
    """창 전체 크기 ㎡(1개분). 조각 규격이 있으면 조각 합(창호물량 '면적' 칸과 같은 값), 크기를 못 읽었으면 None."""
    pc = getattr(it, "pieces", None) or {}
    if pc.get("area_on") and pc.get("area"):
        return float(pc["area"])
    return it.area_m2


def sheet_area(it):
    """창호물량 '총면적' 칸에 적히는 값(report.py 와 같은 자리로 반올림: 조각 합이면 넷째, 아니면 셋째 자리). 확인사항과 견적서 초안의 글이 같게."""
    a = frame_area(it)
    return round(a * it.qty, 4 if (getattr(it, "pieces", None) or {}).get("area_on") else 3) if a and it.qty else None


def item_facts(items, detail):
    """실행 중의 items 와 파생물량 부호별 줄(derived[1])에서 unread_glass 에 줄 facts."""
    from .report import _glass_cell
    by = {d.get("부호"): d for d in detail or []}
    out = []
    for it in items:
        d = by.get(it.code)
        out.append({"code": it.code, "name": it.name or "", "frame": it.frame or "", "glass": _glass_cell(it) or "", "qty": it.qty,
                    "area": sheet_area(it), "listed": d is not None, "read": bool(str((d or {}).get("유리") or "").strip()),
                    "told": getattr(it, "glass_review", None) is not None, "glass_cell": (d or {}).get("유리") or ""})
        errs = []
        out[-1].update(_safe(errs, f"{it.code} 유리 행 판정", lambda: _row_fact(it, d or {}), {}))
        if errs:
            out[-1].setdefault("err", []).extend(errs)
    return out


def _row_why(it, gr, errs):
    """파생물량 줄이 없는 부호(크기·수량을 못 읽음)의 '유리 행 확인' 글."""
    def more():
        from .glass_row import alt_say, flag_say
        return alt_say(it, it.qty, (gr or {}).get("layers", 1)) + flag_say(gr)
    return "; ".join(x for x in [(gr or {}).get("why")] + _safe(errs, f"{it.code} 확인 글", more, []) if x)


def _row_fact(it, d):
    """v64: 유리 행 판정이 있는 부호의 facts 칸. 파생물량 줄이 없는 부호(크기·수량을 못 읽음)는 glass_row 의 판정을 쓴다. err: 글을 만들다 난 오류."""
    gr, errs = getattr(it, "glass_row", None), []
    st = d.get("유리 행 판정") or (gr or {}).get("state")
    if not st:
        return {}
    return {"row": st, "label": (gr or {}).get("label") or "", "why": d.get("유리 행 확인") or _safe(errs, f"{it.code} 확인 글", lambda: _row_why(it, gr, errs), ""),
            "cell": d.get("유리") or "", "raw": d.get("_유리raw"), "cut": d.get("유리 뺀 면적") or 0, "cut_caulk": d.get("유리주위코킹 뺀 길이") or 0,
            "caulk": d.get("유리주위코킹") or 0, "err": errs + ([d["_유리행 글 오류"]] if d.get("_유리행 글 오류") else [])}


def row_sheet(items, detail, errs=None):
    """'유리_확인자리' 시트에 더할 유리 행 줄(v58 줄과 같은 열 + ROW_COLS). 부호마다 한 줄, 유리 행 판정이 없으면 빈 목록. 글을 만들다 오류가 난 부호는 부호·판정과 반올림 전 면적만 적는다."""
    by, out, errs = {}, [], [] if errs is None else errs
    for d in detail or []:
        by.setdefault(d.get("부호"), d)
    for it in items:
        d = by.get(it.code) or {}
        st = d.get("유리 행 판정") or (getattr(it, "glass_row", None) or {}).get("state")
        if st:
            line = _safe(errs, f"{it.code} 시트 줄", lambda: _row_line(it, d), None)
            if not line:
                a = _safe(errs, f"{it.code} 반올림 전 면적", lambda: _raw_area(d) if st == "채움" else None, None)
                line = [it.code, it.sheet, d.get("수량", it.qty), ROW.get(st, st), it.name, None, None, d.get("유리"), "확인 글을 만들다 오류가 나 빠짐(값은 그대로)"] \
                    + [None] * (1 + len(ROW_COLS) - 2) + [None if a is None else round(a, 2), a]
            out.append(line)
    return out


def _raw_area(d):
    """새로 채운 부호의 부호별 줄에서 반올림 전 유리 면적(합계에 더한 값). 유리 칸이 비었으면 None."""
    c = _cell(d.get("유리"))
    return _exact(c[1], d.get("_유리raw")) if c else None


def _row_line(it, d):
    """row_sheet 의 한 줄."""
    from .derived import spec_of
    f, out = _row_fact(it, d), []
    if f:
        gr, st, cell = getattr(it, "glass_row", None) or {}, f["row"], f["cell"] or None
        miss = "(읽다가 오류가 남)" if gr.get("fail") else "" if f["row"] == "확인" and "유리 글도" not in f["why"] else "(유리 글을 못 찾음)"      # 그릴창과 창이 한 틀인 부호는 유리 글이 있다(Q현장 AW-1)
        q = gr.get("text") or " / ".join(x for x in (miss, (spec_of(it) or "").strip()) if x)
        at = getattr(it, "glass_row_at", None) or ((lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2))(it.tag_box) if getattr(it, "tag_box", None) else None)
        why, caulk = f["why"], d.get("유리주위코킹")
        if st == "채움":
            # 크기를 글·조각 규격·같은 칸의 다른 부호 그림·창틀 선의 길이·그림 비례에서 가져온 부호는 '이 부호의 폭·높이 치수가 그림과 맞음' 이라고 하지 않는다
            from .glass_row import guessed
            fit = "" if guessed(it) or re.search(r"조각 규격|크기는 글로|와 같은 칸\(그림은|치수선 없이", why) else ", 그림의 창틀과 폭·높이 치수가 맞음"
            block = d.get("조각 유리 확인") if d.get("수량", it.qty) else None      # 수량이 있는데 유리가 비었으면 비운 까닭이 따로 있다
            none = "" if cell else "유리 종류와 범위는 읽었으나 " + ("수량을 못 정해" if not d.get("수량", it.qty) else "유리 칸을 비워 둔 부호라" if not block else f"다른 까닭으로 유리를 비워({block})") \
                + " 유리 합계에 넣지 못함" + (f"(1개 {gr['area'] * gr['layers']:,.2f}㎡)" if gr.get("area") else "")
            why = "; ".join(x for x in (none, why, "일람표의 자기 칸에서 유리 글을 읽음" + fit) if x)
        if caulk is not None:
            c = f"{caulk:,.2f}m" + (f" ({d['유리겹']})" if isinstance(d.get("유리겹"), str) else f" ({d['유리겹']}겹)" if d.get("유리겹") else "")
            c += f" (문짝 유리에 딸린 {d['문짝 코킹 뺌']:,.2f}m 를 뺀 값)" if d.get("문짝 코킹 뺌") else ""
            if caulk and st in ("보류", "못읽음", "확인") and not cell:
                c = f"유리 면적은 비었지만 이 부호의 유리주위코킹 {c} 는 합계에 들어 있음"
        elif st == "뺌":
            c = f"{f['cut_caulk']:,.2f}m 뺌" if f["cut_caulk"] else "없음"
        else:
            c = "못 냄(크기나 유리 칸 둘레를 못 읽음)" if it.qty else "못 냄(수량을 못 정함)"
        old = cell if st == "확인" else (f"{d['유리 뺀 이름']} {f['cut']:.2f}m2" if d.get("유리 뺀 이름") else None)
        word = ROW_ZERO if st == "뺌" and not (f["cut"] or f["cut_caulk"]) else ROW[st] if st != "채움" or cell else ROW_BLOCK if d.get("수량", it.qty) else ROW_NOQTY
        a = _raw_area(d) if st == "채움" else None
        out = [it.code, it.sheet, d.get("수량", it.qty), word, it.name, q, f["cut"] or None, cell, why, f"{at[0]:.0f}, {at[1]:.0f}" if at else None,
               f["label"] or None, old or "빈칸", sheet_area(it), c, None if a is None else round(a, 2), a]
    return out


def row_notes(items, detail, rules=None, summ=None):
    """파생물량 시트 끝에 붙일 '※ [줄 이름] 짧은 글 — 자세한 글' (새로 채운 창이 든 유리 줄과 유리주위코킹 줄). 견적서 초안은 ' — ' 앞의 짧은 글을 그 줄의 비고에 쓴다."""
    by, code = {}, {it.code: it for it in items}
    for d in detail or []:
        c = _cell(d.get("유리"))
        if d.get("유리 행 판정") == "채움" and c:
            by.setdefault(c[0], []).append((d, _raw_area(d)))
    from .glass_row import conf
    cfg = conf(rules)
    out, twin, bands = [], [], []
    line = whole_lines([(d.get("부호"), d.get("유리")) for d in detail or []], [d["부호"] for v in by.values() for d, _ in v], summ or {})
    for k, v in by.items():
        two = [(d, a) for d, a in v if d.get("유리겹") and not isinstance(d["유리겹"], str)]      # v67: 글 값(띠별 겹수)은 따로 말한다
        band = [(d, a) for d, a in v if isinstance(d.get("유리겹"), str)]
        bands += [d for d, _ in band if d.get("유리주위코킹") and d.get("_띠별코킹")]      # 띠별로 실제로 잰 것만 그렇게 말한다
        fill = {d["부호"]: _fill(d["부호"], d["유리"], d.get("유리 행 확인"), a) for d, a in v}
        twin += [d for d, _ in two if d.get("유리주위코킹")]
        basis = f"자료 추정 기준({cfg.get('이중창_유리근거') or '이중창 유리 두 겹'}) 이중창 {len(two)}개 부호 {_sum([fill[d['부호']] for d, _ in two], line if len(two) == len(v) else None)} 는 두 겹으로 셈. " if two else ""
        more = fill_notes(list(fill.values()))
        out.append(f"※ [유리 {k} (m2)] {basis}일람표의 유리 칸을 읽어 유리 면적을 넣은 창 {len(v)}개 {_sum(list(fill.values()), line)}(일람표와 한 번 대조할 것)"
                   + "".join(f", {t}" for t in more)
                   + " (유리_확인자리) — " + ", ".join(f"{d['부호']} {a:.2f}㎡" + (" 띠별 겹수" if isinstance(d.get("유리겹"), str) else " 두 겹" if d.get("유리겹") else "") for d, a in v))
    if bands:
        from .derived import INNER_PANES
        out.append(f"※ [유리주위코킹 (m)] 자료 추정 기준({cfg.get('이중창_코킹근거') or '이중창 유리주위코킹 두 겹'}) 단면도로 띠별 겹수를 낸 창 {len(bands)}개 부호 "
                   f"{sum(_exact(d['유리주위코킹'], d.get('_유리주위코킹raw')) for d in bands):,.2f}m 는 두 겹인 띠의 유리 칸만 두 번 셈, {INNER_PANES} — " + ", ".join(f"{d['부호']} {d['유리주위코킹']:.2f}m" for d in bands))
    if twin:
        from .derived import INNER_PANES
        out.append(f"※ [유리주위코킹 (m)] 자료 추정 기준({cfg.get('이중창_코킹근거') or '이중창 유리주위코킹 두 겹'}) 새로 채운 이중창 {len(twin)}개 부호 "
                   f"{sum(_exact(d['유리주위코킹'], d.get('_유리주위코킹raw')) for d in twin):,.2f}m 는 두 겹으로 셈, {INNER_PANES} — " + ", ".join(f"{d['부호']} {d['유리주위코킹']:.2f}m" for d in twin))
    return out


def row_out(items, detail, rules=None, errs=None, summ=None):
    """물량 엑셀에 쓸 유리 행의 글: {"notes": 파생물량 시트 끝줄, "sheet": 유리_확인자리 줄}. 글을 만들다 오류가 나도 엑셀은 저장돼야 하므로 그 글만 뺀다."""
    errs = [] if errs is None else errs
    return {"notes": _safe(errs, "파생물량 시트의 ※ 줄", lambda: row_notes(items, detail, rules, summ), []), "sheet": _safe(errs, "유리_확인자리 줄", lambda: row_sheet(items, detail, errs), [])}


def sheet_facts(src):
    """결과 엑셀(estimate_out.read_result 의 dict)에서 같은 facts. 파생물량_부호별 시트에 줄이 하나도 없으면(모든 부호의 크기를 못 읽은 현장)
    창호물량 줄로 센다. 시트 자체가 없는 옛 결과면 유리 칸을 볼 수 없으므로 빈 목록(→ no_sheet)."""
    def s(v):
        return "" if v is None else str(v).strip()

    def n(v):
        try:
            return float(str(v).replace(",", ""))
        except ValueError:
            return None
    if "파생물량_부호별" not in src:
        return []
    by = {s(d.get("부호")): d for d in src["파생물량_부호별"]}
    row = {s(e.get("부호")): e for e in src.get("유리_확인자리", []) if s(e.get("판정")) in ROW_STATE}
    from_name = {"이름 바로잡음", "유리 글 없음(면적 뺌)", "이름 두께혼합으로", "이름 확인"}      # v66 glass_rename.STATES: 이름 이야기라 '유리 면적을 이미 알린 부호' 가 아니다
    from_name |= {"겹수 두 겹으로", "겹수 한 겹으로", "겹수 확인"}      # v66 twin.STATES: 겹수 이야기도 마찬가지
    from_name |= {"겹수 두 겹 확인됨", "단면도로 띠별 겹수"}      # v67 twin.STATES 에 더한 낱말
    from_name |= {"갤러리 칸 제외", "갤러리 칸 확인"}      # 가로살 알림이 유리 이름 빈칸 알림을 가리지 않게 한다
    told = {s(e.get("부호")) for e in src.get("유리_확인자리", []) if s(e.get("판정")) not in from_name} - set(row)
    out = []
    for r in src.get("창호물량", []):
        code = s(r.get("부호"))
        if not code or code == "합계" or code.startswith("※"):
            continue
        d = by.get(code)
        out.append({"code": code, "name": s(r.get("명칭")), "frame": s(r.get("프레임")), "glass": s(r.get("유리/마감")),
                    "qty": n(r.get("수량(계)")), "area": n(r.get("총면적(㎡)")), "listed": d is not None,
                    "read": bool(s((d or {}).get("유리"))), "told": code in told, "glass_cell": s((d or {}).get("유리"))})
        e = row.get(code)
        said = re.match(r"([^:]+?)(?:: (.*))?$", s((d or {}).get("유리 행 확인")), re.S)
        if e is None and said and said.group(1) in ROW_STATE:      # 확인자리 줄을 못 만든 부호: 판정은 부호별 칸에 있고 반올림 전 면적은 없다
            out[-1].update(row=ROW_STATE[said.group(1)], label="", why=s(said.group(2)), cell=s((d or {}).get("유리")), cut=0, cut_caulk=0, caulk=n((d or {}).get("유리주위코킹")) or 0, raw=None)
        if e:
            m = re.match(r"([\d.,]+)m 뺌", s(e.get(ROW_COLS[3])))
            out[-1].update(row=ROW_STATE[s(e.get("판정"))], label=s(e.get(ROW_COLS[0])), why=s(e.get("판정 근거·확인할 점")), cell=s((d or {}).get("유리")),
                           cut=n(e.get("뺀 면적 ㎡")) or 0, cut_caulk=n(m.group(1)) if m else 0,
                           caulk=n((d or {}).get("유리주위코킹")) or 0, raw=n(e.get(ROW_COLS[5])))
    return out


def no_sheet(src):
    """파생물량_부호별 시트가 없는 옛 결과라 유리 면적을 못 낸 창이 있는지 볼 수 없는가(수량이 있는 창 부호가 있을 때만)."""
    return "파생물량_부호별" not in src and any(
        r.get("수량(계)") and WIN_CODE.match(str(r.get("부호") or "").split(SEP)[-1].strip()) for r in src.get("창호물량", []))


def caulk_blank(src):
    """결과 엑셀에서 유리 면적은 있는데 유리주위코킹 칸이 빈 부호(파생물량_부호별)."""
    out = []
    for d in src.get("파생물량_부호별", []):
        m = re.search(r"([\d.]+)m2", str(d.get("유리") or ""))
        if m and float(m.group(1)) > 0 and str(d.get("유리주위코킹") if d.get("유리주위코킹") is not None else "").strip() == "":
            out.append(str(d.get("부호")))
    return out


# ---------------------------------------------------------------- 확인사항의 다른 줄


def blank_codes(codes, items):
    """'면적 빈칸' 줄의 부호 목록: 부호마다 창 전체 크기를 붙이고 큰 것부터. 조각 규격이 있으면 조각 합."""
    by = {it.code: it for it in items}
    rows = []
    for c in codes:
        it = by.get(c)
        rows.append((c, sheet_area(it) if it is not None else None, bool((getattr(it, "pieces", None) or {}).get("area_on"))))
    rows.sort(key=lambda t: -(t[1] or 0))
    tot = sum(a for _, a, _ in rows if a)
    return (", ".join(c + (f" {_m2(a)}{'(조각 합)' if pc else ''}" if a else "(크기·수량 없음)") for c, a, pc in rows)
            + (f" ({SIZE} {_m2(tot)}, 유리 면적 아님)" if tot else ""))


def blank_sheet(src):
    """결과 엑셀에서 유리_확인자리 판정이 '면적 빈칸' 인 부호 [(부호, 크기 ㎡ 또는 None)] 큰 것부터. 창호물량의 총면적(조각 규격이면 조각 합)."""
    codes = {str(e.get("부호")).strip() for e in src.get("유리_확인자리", []) if str(e.get("판정") or "").strip().startswith(BLANK)}
    pc = {str(r.get("부호")).strip() for r in src.get("창호물량", []) if str(r.get("조각 규격") or "").strip()}
    return sorted(((f["code"] + ("(조각 합)" if f["code"] in pc else ""), f["area"]) for f in sheet_facts(src) if f["code"] in codes and f["qty"]),
                  key=lambda t: -(t[1] or 0))


def count_diff_line(fq):
    """일람표 수량과 평면도 집계가 다른 부호 줄. 채택 수량이 일람표와 다른 것을 먼저 전부 적고,
    여러 층에 걸친 창처럼 평면도에 되풀이해 찍힌 것은 뒤에 따로 적는다. fq: 부호 → (채택, 근거, 일람표, 평면도)."""
    diff = {c: v for c, v in fq.items() if v[2] is not None and v[3] is not None and v[2] != v[3]}
    if not diff:
        return None
    real = sorted(c for c, v in diff.items() if v[0] != v[2])
    same = [c for c in sorted(diff) if c not in real]
    # 일람표 글 '이 범위 전체가 1개' 를 믿은 창: 프로그램 스스로 입면도 확인을 요청한 것(L현장중앙 ACW-7~11)
    room = [c for c in same if "호실·층마다" in (diff[c][1] or "")]
    floor = [c for c in same if c not in room and re.search(r"여러 층에 걸친|다층 연속", diff[c][1] or "")]
    other = [c for c in same if c not in room and c not in floor]

    def q(v):
        return "없음" if v is None else f"{v:g}"
    parts = []
    if real:
        parts.append(f"수량을 확인할 부호 {len(real)}개(일람표/쓴 수량): " + ", ".join(f"{c}({q(diff[c][2])}/{q(diff[c][0])})" for c in real))
    if other:
        parts.append(f"일람표 수량을 쓴 부호 {len(other)}개(일람표/평면도): " + ", ".join(f"{c}({q(diff[c][2])}/{q(diff[c][3])})" for c in other))
    if room:
        parts.append(f"호실·층마다 반복, 입면도 확인 필요 {len(room)}개(일람표 수량을 씀): " + ", ".join(room))
    if floor:
        parts.append(f"여러 층에 걸친 창이라 층마다 반복해 찍힌 것 {len(floor)}개(쓴 수량은 일람표와 같음): " + ", ".join(floor))
    return f"일람표 수량과 평면도 집계가 다른 부호 {len(diff)}개 — " + " / ".join(parts) + " → 교차검증 시트"


# ---------------------------------------------------------------- 검토도면에 적을 글


def door_text(e):
    """유리문_유리 장부 한 줄 → '문짝 6짝 12.60㎡ 제외 · 남은 유리 102.64㎡'. 유리 면적을 빼지 않은 줄이면 ''.
    장부의 문짝 수는 창 1개분, 면적은 수량을 곱한 합계라 수량이 2 이상이면 '1짝×23개' 로 적는다."""
    if not e or not e.get("면적") or not e.get("문짝"):
        return ""
    q = e.get("문 수") or 1
    rest = e.get("남은면적")
    return (f"문짝 {e['문짝']:g}짝" + (f"×{q:g}개" if q != 1 else "") + f" {e['면적']:,.2f}㎡ 제외"
            + ("" if rest is None else f" · 남은 유리 {rest:,.2f}㎡" if rest > 0.005 else " · 남은 유리 없음"))


def door_cut(detail, ledger, items=()):
    """v64: 유리 행 판정이 있는 부호에서 문짝 유리·코킹을 뺐으면(유리문_유리 장부) 부호별 줄에 적어 둔다(반올림 전 면적은 tempered_glass 가 뺄 때 같이 고친다).
    새로 채운 창의 '문짝 N칸의 유리가 들어 있음' 은 뺀 뒤에는 사실이 아니므로 뺀 짝 수와 면적으로 바꾸고, 다르게 볼 때의 면적도 문짝을 뺀 값으로 다시 적는다."""
    by, code = {d.get("부호"): d for d in detail or [] if d.get("유리 행 판정")}, {it.code: it for it in items}
    for e in ledger:
        d = by.get(e.get("부호"))
        if d is None:
            continue
        if e.get("코킹"):
            d["문짝 코킹 뺌"] = round(float(e["코킹"]), 2)
        it = code.get(e.get("부호"))
        if e.get("면적") and it is not None and d.get("유리 행 판정") == "채움":
            from .glass_row import alt_say
            q, k = d.get("수량"), (getattr(it, "glass_row", None) or {}).get("layers", 1)
            for a, b in zip(alt_say(it, q, k), alt_say(it, q, k, float(e["면적"]))):
                d["유리 행 확인"] = (d.get("유리 행 확인") or "").replace(a, b)
        if e.get("면적") and e.get("문짝"):
            d["유리 행 확인"] = DOOR_IN.sub(lambda m: f"{m.group(1)} 가운데 {e['문짝']:g}짝 {e['면적']:,.2f}㎡ 는 뺐음(유리문_유리 시트)", d.get("유리 행 확인") or "") or None


def door_boxes(it):
    """문짝 자리(도면 좌표 상자). 그림에서 문짝 자리를 읽은 부호만, 없으면 빈 목록."""
    ev = getattr(it, "glass_review", None)
    for sp in (getattr(ev, "big", None), getattr(ev, "split", None)):
        fig = (sp or {}).get("_fig") or {}
        if fig.get("org") and fig.get("leaf_boxes"):
            ox, oy = fig["org"]
            return [(b[0] + ox, b[1] + oy, b[2] + ox, b[3] + oy) for b in fig["leaf_boxes"]]
    return []


def apply(items, derived, meta, checks, at=0, log=print):
    """run.py: 유리·문짝 결과가 다 정해진 뒤, 엑셀·검토도면을 쓰기 전에 한 번 부른다. 글과 표시만 더한다(못 낸 창이 있으면 신뢰도 등급도 '높음' → '보통').
    checks 의 at 번째에 '유리 면적을 못 낸 창' 줄(과 고정 유리가 섞인 문 부호 줄)을 넣고, 검토도면에 적을 글을 부호에 달아 둔다(it.review_glass, it.review_door, v64: it.review_row 채운 창, it.review_hold 보류 창)."""
    # 부호별 줄이 하나도 없어도(모든 부호의 크기를 못 읽은 현장) 창은 센다. 파생물량 계산 자체가 없을 때만 볼 수 없다
    errs = []                                   # v64 알림 글을 만들다 난 오류(그 글만 빠진다)
    meta = meta if isinstance(meta, dict) else {}
    if derived:
        _safe(errs, "문짝을 뺀 글", lambda: door_cut(derived[1], (meta.get("_tempered_glass") or {}).get("ledger") or [], items), None)
    facts = item_facts(items, derived[1]) if derived else []
    u = unread_glass(facts)
    errs += [x for f in facts for x in f.get("err") or ()]
    # v64: 유리 행을 새로 읽은 창·유리가 아니라고 보고 뺀 부호·유리 여부를 확인할 부호
    g = _safe(errs, "유리 행 부호 묶음", lambda: row_groups(facts, derived[0] if derived else None), {"채움": [], "뺌": [], "확인": []})
    first, last = unread_lines(u) if derived else (["유리 면적을 못 낸 창이 있는지 확인할 수 없음 — 파생물량을 계산하지 못함 → 일람표에서 유리 면적을 직접 확인"], [])
    add = _safe(errs, "확인사항 줄", lambda: row_lines(g), ([], []))
    # v66: 유리 이름을 바로잡은 부호(글은 glass_rename 이 만든다. 바뀐 것이 없으면 빈 목록)
    from . import glass_rename
    nm = _safe(errs, "유리 이름을 바로잡은 글", lambda: glass_rename.notices_out(items, derived, meta), {"first": [], "last": [], "sheet": [], "notes": []})
    add = (add[0] + nm["first"], add[1] + nm["last"])
    # v66: 이름이 있는 창의 겹수를 자기 칸 글로 다시 정한 부호(글은 twin 이 만든다. 바뀐 것도 확인할 것도 없으면 빈 목록)
    from . import twin
    tw = _safe(errs, "이중창 겹수를 알리는 글", lambda: twin.notices_out(items, derived, meta), {"first": [], "last": [], "sheet": [], "notes": []})
    add = (add[0] + tw["first"], add[1] + tw["last"])
    if _safe(errs, "신뢰도 이유", lambda: lower_confidence(meta, u, g) or True, False) is False:
        lower_confidence(meta, u)
    win = {c for c, _ in u["win"]} - set(u.get("say") or {})
    fill = {c: k for c, k, *_ in g["채움"]}
    hold = {f["code"]: _safe(errs, f"{f['code']} 검토도면 글", lambda: f"{HOLD} {f['label']}: {short_why(f['why'])}", f"{HOLD} {f['label']}") for f in facts if f["code"] in (u.get("say") or {})}
    if derived:
        got = row_out(items, derived[1], meta.get("_rules"), errs, derived[0])
        got = {k: got[k] + nm[k] + tw[k] for k in got}
        if got["notes"] or got["sheet"]:
            meta["_glass_row_out"] = got
    fail = [it.code for it in items if (getattr(it, "glass_row", None) or {}).get("fail")]
    if fail:
        add[0].insert(0, f"유리 행 읽기 실패 {len(fail)}개: {', '.join(fail)} — 읽다가 오류가 나 일람표에 유리 글이 있는지 모름, 유리 합계에 들어 있지 않음 → 일람표에서 직접 확인")
    if errs:
        errs = list(dict.fromkeys(errs))
        add[0].append(f"유리 행의 알림 글 {len(errs)}가지를 만들다 오류가 나 그 글만 빠짐(수량·면적은 그대로): {', '.join(errs[:6])}{' …' if len(errs) > 6 else ''} → 유리_확인자리·파생물량_부호별 시트에서 새로 채운 창을 직접 확인")
    first, last = first + add[0], last + add[1]
    ledger = _safe(errs, "문짝 유리 장부", lambda: [e for e in (meta.get("_tempered_glass") or {}).get("ledger") or [] if isinstance(e, dict)], [])
    cut_codes = {e.get("부호") for e in ledger if e.get("면적")}
    leaf = _safe(errs, "창 부호의 문짝 알림", lambda: leaf_line(leaf_windows(facts, cut_codes)), "")
    if leaf:
        first.append(leaf)
    checks[at:at] = first
    checks.extend(last)
    led = {}
    for e in ledger:
        code = e.get("부호")      # 부호 없는 원소는 그 줄만 건너뛴다
        if code and _safe(errs, "문짝 유리 알림", lambda: door_text(e), ""):
            led[code] = e
    for it in items:
        it.review_glass = UNREAD if it.code in win else ""
        it.review_row = f"유리 {fill[it.code]}" if it.code in fill else ""
        it.review_hold = hold.get(it.code, "")
        it.review_door = (door_text(led[it.code]), door_boxes(it)) if it.code in led else None
    for t in first:
        log("주의: " + t)
    return u
