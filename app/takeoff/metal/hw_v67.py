"""v67 철물 자료 추정 기준(도면만으로 정해서 만든다, 2026-12-25 사용자 결정). 근거 work/v67/조사/기준_철물, 되짚기_기준.

개수가 적힌 도면은 적힌 대로이고, 여기 것은 이름만 있거나 그림에만 표시가 있는 자리, 또는 두 짝 문에 '1' 로 적힌 것의 단위를
그림으로 가를 수 있는 자리다. 항목마다 rules.json '자료추정'.'철물한짝문' / '강화도어' 아래 스위치가 있고 모두 끄면 v66 과 같다.
새 판독은 감싸서 오류가 나면 그 부호만 앞 버전 결과로 둔다. 합계를 바꾸는 계산(derived)은 사본에서 끝내고 한꺼번에 옮긴다.
"""
import re
from collections import Counter, defaultdict

from .. import derived as D
from .evidence import JARYO_HEAD, jaryo
from .jaryo3 import FH_GROUP, FH_TXT_RE, SAFE_RE, SIZE_UNKNOWN, SLIDE_RE, _txt

KIND = "철물 자료추정"
CLOSER, LOCK, PIVOT, STOP, HANDLE = "도어클로저", "도어록", "피봇힌지", "도어스톱", "손잡이"
SET_SRC = "하드웨어 SET"
HINGE_EXCL = re.compile(r"오토\s{0,8}힌지|AUTO\s{0,8}HINGE|플로어\s{0,8}힌지|후로아\s{0,8}힌지|FLOOR\s{0,8}(?:HINGE|CLOSERS?)", re.I)
FLUSH_RE = re.compile(r"플[러래]\s{0,8}시\s{0,8}볼\s{0,8}트|FLUSH\s{0,8}BOLT", re.I)
# 문짝 유리 글: 한 겹 강화유리를 적은 글 한 덩이가 처음부터 끝까지 이 꼴일 때만
TEMPERED_RE = re.compile(r"\s{0,8}(?:DOOR\s{0,8}[:：]\s{0,8})?(?:THK\s{0,8}\.?\s{0,8}|T\s{0,8}=?\s{0,8})?(\d{1,2}(?:\.\d)?)\s{0,8}(?:MM|T|㎜)?\s{0,8}(?:투명\s{0,8})?강화\s{0,8}(?:유리)?\s{0,8}", re.I)
GLASS_TOKEN_RE = re.compile(r"유\s{0,8}리|GLASS|강화|복층|삼중", re.I)
ALUM_RE = re.compile(r"알루미늄|(?<![A-Za-z])AL(?![A-Za-z])", re.I)
LAMINATED_DOOR_RE = re.compile(r"(?:DOOR|도어|문짝|(?<![가-힣])문)\s{0,8}[:：][^/,;]{0,40}(?:복층|삼중|접합)", re.I)
FH_ONLY_WHY = re.compile(r"플로어힌지 개수 표기 없음\('[^']*'\)")
DOUBLE_NOTE_RE = re.compile(r"양\s{0,8}여\s{0,8}닫\s{0,8}이|양개|양문")
# 스텐 계열은 문 종류 이름(스텐레스 스틸문)·문틀 재료를 말하므로 지우고 나서 다른 재료를 본다(견적 6곳 중 6곳이 강화도어).
STAINLESS_RE = re.compile(r"(?<![A-Za-z])(?:스텐(?:레스)?|스테인(?:리스|레스)?|STS|SUS)(?![A-Za-z])(?:\s{0,8}(?:스틸|STEEL(?![A-Za-z])))?", re.I)
REINF_RE = re.compile(r"(?:내부\s{0,8})?(?<![A-Za-z])ST(?:'?L|EEL)?\s{0,8}PLATE\s{0,8}[\d.]*\s{0,8}T?\s{0,8}보강", re.I)   # 힌지 자리 보강판
MATERIAL_RE = re.compile(r"(?<![A-Za-z])(?:WD|PVC|STEEL|STL|ST'L)(?![A-Za-z])|스틸|철재|철제|방화|갑종|을종|목재|목문|플라스틱|회전", re.I)
# 문짝이 금속판인 문: 금속판 글, 또는 문짝(DOOR/LEAF/몸체/판) 재료 자리에 적힌 금속
LEAF_METAL_RE = re.compile(r"PLATE|SHEET|철판|강판|금속판|판넬|패널|PANEL|갈바|(?<![A-Za-z])EGI(?![A-Za-z])|"
                           r"(?:DOOR|LEAF|문짝|몸체|문\s{0,8}판)(?:\s{0,8}(?:및\s{0,8}마감|재료))?\s{0,8}[:：]?(?:(?!유리|FRAME|프레임|후레임|틀)[^:：]){0,20}?"
                           r"(?:스텐|스테인|STS|SUS|알루미늄|(?<![A-Za-z])(?:ST|AL)(?![A-Za-z]))", re.I)
MIXED_RE = re.compile(r"복층|삼중|페어|로이|LOW|(?<![\d,.])\d{1,2}\s{0,8}A(?![A-Za-z])|접합|PVB|필름|망입|방화", re.I)
# '강화도어 12T' 처럼 문짝을 이름으로 적은 글
_THICK = r"(?:(?:THK[ \t]{0,4}\.?|T[ \t]{0,4}=?)[ \t]{0,4}\d{1,2}(?:\.\d)?(?:[ \t]{0,4}(?:MM|T|㎜))?|\d{1,2}(?:\.\d)?[ \t]{0,4}(?:MM|T|㎜))"
DOOR_NAMED_RE = re.compile(rf"(?:강화[ \t]{{0,4}}도어[ \t]{{0,8}}{_THICK}|{_THICK}[ \t]{{0,8}}강화[ \t]{{0,4}}도어)", re.I)
DOOR_HEAD_RE = re.compile(r"(?:DOOR|도어|문짝|문)[ \t]{0,8}[:：]", re.I)
_HEAD_SPLIT = re.compile(r"[\r\n/,]|(?<![가-힣A-Z])(?=(?:DOOR|도어|문짝|문|FRAME|프레임|후레임|문틀|틀|HARDWARE|철물|유리|FIX|고정창|마감)[ \t]{0,8}[:：])", re.I)
_LAYERED = r"(?:복층(?![ \t]{0,4}(?:세대|주택))|삼중|접합(?![ \t]{0,4}(?:부|용접)))"   # 접합부·복층세대는 유리가 아님
COMPOSITE_RE = re.compile(_LAYERED + r"|PVB|공기\s?층|페어[ \t]{0,4}(?:유리|글라스|GLASS)", re.I)
OTHER_HEAD_RE = re.compile(r"(?:(?:상부|하부|측면|측부|좌측|우측|양측|양옆|주변|옆|위)[ \t]{0,4})?(?:FIX|고정창|FRAME|프레임|후레임|문틀|틀)(?:[ \t]{0,4}(?:창|유리|부분|부))?"
                           r"(?:[ \t]{0,4}\([^)\r\n]{1,12}\))?[ \t]{0,8}[:：]", re.I)
_COLOR = re.compile(r"(?:반투명|불투명|투명)$")
LOCK_SAID_RE = re.compile(r"도[어아]\s{0,8}[록락]|잠금|LOCK|시건|실린더|모티스|레버\s{0,8}정|튜블러|데드\s{0,8}볼트|(?:디지털|번호|보조|하부)\s{0,8}키|(?<![가-힣])키(?![즈친]|오스크)|열쇠", re.I)
HANDLE_SAID_RE = re.compile(r"손잡이|핸들|HANDLE|PULL|풀\s{0,8}바|(?<![A-Za-z])H-?BAR|그립|GRIP", re.I)   # PUSHBAR 는 손잡이가 아님
DOOR_TYPE_RE = re.compile(r"(?!FIX)[A-Z]{0,3}D")
HAND_WORDS_RE = re.compile(r"손잡이|핸들|공\s{0,8}레버|더미|보조\s{0,8}키|PULL|HANDLE|DUMMY|풀\s{0,8}바|(?<![A-Za-z])H-?BAR|그립|GRIP", re.I)
SET_HANDLE_RE = HANDLE_SAID_RE


def sw(R, group, key):
    """rules '자료추정'.<group>.<key> 가 켜져 있나(묶음이 꺼져 있으면 꺼짐)."""
    g = jaryo(R, group)
    return g is not None and bool(g.get(key))


def _doors(items, detail):
    """철물을 따로 세지 않은(하드웨어 SET 가 아닌) 문 부호: (부호, 일람표 항목, 상세 줄, 수량)."""
    by_code = {it.code: it for it in items}
    for d in sorted(detail or [], key=lambda x: str(x.get("부호"))):
        it = by_code.get(d.get("부호"))
        if it is None or "_hw_ok" not in d or str(d.get("철물 출처", "")).startswith(SET_SRC) or not d.get("수량"):
            continue
        yield d["부호"], it, d, d["수량"]


def _groups(d, *keys):
    return {x["group"] for k in (keys or ("_hw_ok", "_hw_unit", "_hw_nameonly")) for x in d.get(k) or []}


def _hw_text(it):
    """철물 읽기가 보는 글(derived._hardware_row 와 같은 차례)."""
    hwr = getattr(it, "hw_row", None)
    return hwr if hwr is not None else (getattr(it, "hardware", "") or D.spec_of(it))


def ambiguous_codes(items):
    """같은 부호의 일람표 칸이 여럿이고 크기·문짝 수가 서로 다른 부호(어느 칸의 문인지 못 정함)."""
    by = {}
    for it in items:
        by.setdefault(it.code, []).append(it)
    out = set()
    for code, its in by.items():
        if len(its) < 2:
            continue
        try:
            from ..doorleaf import figure_leaves, figure_two_leaves
            if len({(i.width, i.height, figure_leaves(i)[0], figure_two_leaves(i)[0]) for i in its}) > 1:
                out.add(code)
        except Exception:
            out.add(code)
    return out


def _codes(lst, n=14):
    return ", ".join(lst[:n]) + (f" … 모두 {len(lst)}개" if len(lst) > n else "")


def _row(item, qty, unit, basis, spec=""):
    return (KIND, item, spec, unit, qty, "", None, basis)


# 검토자 검수 뒤: 새로 확정하는 자리의 철물 글은 그 품목이 든 토막을 아는 이름·덧말로 끝까지 읽을 때만(known_words 방식)
_NAMES = {PIVOT: r"(?:피[봇벗]\s{0,8}힌지|PIVOT(?:\s{0,8}HINGE)?)", STOP: r"(?:도[어아]\s{0,8}스(?:[톱탑]|토[퍼파])|DOOR\s{0,8}STOP(?:PER)?|말굽)",
          CLOSER: r"(?:도[어아오]\s{0,8}체크|도어첵|도[어아]\s{0,8}클로[저져]|DOOR\s{0,8}CLOSER|자동\s{0,8}폐쇄\s{0,8}장치)",
          FH_GROUP: r"(?:(?:플로어|후로아)\s{0,8}힌지|FLOOR\s{0,8}(?:HINGE|CLOSER)S?)", "플러시볼트": r"(?:플[러래]\s{0,8}시\s{0,8}볼\s{0,8}트|FLUSH\s{0,8}BOLT)"}
_MOD = r"(?:(?:방화용|황동|스텐(?:레스)?|스테인(?:레)?스|SUS|STS|상하부|매입|K\d+)\s{0,8})?(?:(?:상하부|매입)\s{0,8})?"
_PAREN = r"(?:\s{0,8}\(\s{0,8}(?:볼형|방화용|황동|SUS|STS|상하부|매입|자동\s{0,8}폐쇄\s{0,8}장치|\d{2,3}\s{0,8}[º°])\s{0,8}\))?"
_COUNT = r"(?:\s{0,8}[:x×*]?\s{0,8}(?:일식\s{0,8})?\d{1,4}\s{0,8}(?:조|개소|개|EA|SETS|SET))?"
_TAIL = r"(?:\s{0,8}(?:기타\s{0,8})?(?:부속\s{0,8})?철물(?:류)?\s{0,8}(?:일식|일체))?"
_HEAD = r"(?:제작(?:자)?\s{0,8}일식\s+)?"  # 같은 줄에 붙어 읽힌 일괄 표기 머리
_NAME_SEG = {k: re.compile(rf"\s{{0,8}}{_HEAD}{_MOD}{v}{_PAREN}{_COUNT}{_TAIL}\s{{0,8}}", re.I) for k, v in _NAMES.items()}
_NAME_ANY = {k: re.compile(v, re.I) for k, v in _NAMES.items()}
_LUMP_SEG = re.compile(r"\s{0,8}(?:(?:방화문|플라스틱|철제|목재|스텐레스)\s{0,8})?(?:(?:외|양)?여닫이문?\s{0,8})?(?:(?:부속|기타|보강|잠금)\s{0,8}){0,3}"
                       r"(?:철물(?:류)?\s{0,8})?(?:제작(?:자)?\s{0,8})?(?:일식|일체)(?:\s{0,8}제작)?\s{0,8}")
_LUMP_ANY = re.compile(r"일식|일체|철물")


_REF_NOTE = re.compile(r"\([ \t]{0,8}별[ \t]?도[ \t]{0,8}(?:상세|도면|참조|지정)(?:[ \t]{0,8}참조)?[ \t]{0,8}\)")


def _segs(text):
    return D._split_hw(_REF_NOTE.sub(" ", D._NOTE_PAREN.sub(" ", text or "")))


_SEPARATE = r"별[ \t]?도(?![ \t]{0,8}(?:도면|상세|참조|지정))"
NEG_RE = re.compile(_SEPARATE + r"|(?<![철목강])제외|없\s?음|미\s?설치|미\s?시공|미\s?포함|불\s?포함|재사용|기존|지급|관급|존치|철거")
_SPEC_ITEM = r"(?:철물|창호|(?:(?<![가-힣])|(?<=유리)|(?<=출입)|(?<=현관))문|도어)"
_REPLACE = r"(?:철거|해체)[ \t]{0,8}후[ \t]{0,8}(?:신설|설치|교체)"
NEG_SPEC_RE = re.compile(
    _SPEC_ITEM + r"(?:[ \t]{0,8}공사)?(?:[ \t]{0,8}[:：(\[])?[ \t]{0,8}"
    r"(?:(?:건축주|발주처|본[ \t]{0,4}공사|금회|타공종|인테리어)[ \t]{0,8})?"
    r"(?!" + _REPLACE + r")(?:" + _SEPARATE + r"|제외|없음|지급|미[ \t]?(?:설치|시공|포함)|불[ \t]?포함|관급|존치|기존(?![ \t]{0,4}(?:과|와)[ \t]{0,4}(?:동일|같)(?![^,/\r\n]{0,8}존치))|철거)|재사용|"
    r"(?<![가-힣])기존[ \t]{0,8}(?:강화)?(?:유리|출입|현관)?[ \t]{0,8}(?:문|창호|도어)(?![ \t]{0,8}(?:교체|" + _REPLACE + r"))")
# '도어 : 기존과 동일' 은 사양을 기존에 맞춘다는 말이지 기존 문이 아니다
SAME_AS_RE = re.compile(r"(?:창호|(?<![가-힣])문|도어)[ \t]{0,8}[:：][ \t]{0,8}기존[ \t]{0,4}(?:과|와)[ \t]{0,4}(?:동일|같음|같은)(?![^,/\r\n]{0,8}존치)")
# '도어록 외 철물 별도'·'도어록 등 전체 별도' 는 적힌 품목 말고도 별도
ALL_SEPARATE_RE = re.compile(r"(?<![부옥야제])(?:이?외|등)(?:의)?[ \t]{0,8}(?:전체|모든|나머지|기타|철물|일체|부속)")
# 'FRAME : STEEL  DOOR : …' 처럼 한 줄에 이어 적은 문틀 재료(문짝 재료가 아니다)
FRAME_MAT_RE = re.compile(r"((?:FRAME|프레임|후레임|문틀|창틀|(?<![가-힣])틀)(?:[ \t]{0,8}[:：]|[ \t]{1,8})(?:(?!DOOR|도어|문짝)[^:：/,;\r\n]){0,30}?)"
                          r"(?:목[재제]|철[재제]|스틸|STEEL|WOOD|금속(?:[ \t]{0,4}제)?)(?=[ \t]{0,8}(?:유리[ \t]{0,8})?(?:DOOR|도어|문짝|문)[ \t]{0,8}[:：])", re.I)
# 재질 뒤에 문틀·문선·부속 이름이 이어지면 문짝 재질이 아니다. 다른 줄의 머리글과도 잇지 않는다.
FH_DOOR_EXCL_RE = re.compile(
    r"방화[ \t]{0,8}(?:유리|문|도어(?![ \t]?(?:체크|클로)))|갑종|을종|목문|내화[ \t]{0,4}(?:유리)?[ \t]{0,4}(?:문|도어)|"
    r"(?:목[재제]|철[재제]|스틸|STEEL|WOOD|금속(?:[ \t]{0,4}제)?)[ \t]{0,8}(?:유리[ \t]{0,8})?(?:문|도어|DOOR)"
    r"(?![ \t]{0,8}(?:틀|선|FRAME|프레임|후레임|체크|클로|스톱|록|락|핸들|손잡이|부속|HANDLE|PULL|HARDWARE))", re.I)
FH_THIN_RE = re.compile(r"(?:DOOR|도어|문짝)[ \t]{0,8}(?:[:：][ \t]{0,8})?(?:(?:THK|T)[ \t]{0,8})?(?:\.[ \t]{0,8})?"
                        r"(?<![\d.])[1-9](?:\.\d)?[ \t]{0,8}(?:(?:MM|T)[ \t]{0,8})?(?:(?:투명|반투명|불투명)[ \t]{0,8})?강화", re.I)
_SPECIFIC = (*_NAME_ANY.values(), LOCK_SAID_RE, HANDLE_SAID_RE, HINGE_EXCL,
             re.compile(r"전기정|출입통제장치|경첩|정첩|패닉바|BUTT HINGE|PANIC BAR|(?:PUSH|TOUCH|CRASH)\s?-?BAR", re.I))


def _all_separate(part):
    """'도어록 외 철물 별도' 처럼 '나머지 철물' 뒤에 별도·제외가 오는가('디지털도어록(별도) 외 철물 일체' 는 나머지를 넣는다는 말)."""
    m = ALL_SEPARATE_RE.search(part)
    return bool(m and NEG_RE.search(part, m.end()))


def _blocked(text, own):
    """다른 특정 철물만 제외한 토막 이외에는 모두 보류한다. 떨어져 적힌 '별도'도 전체에 적용한다."""
    for part in D._split_hw(SAME_AS_RE.sub(" ", text or "")):
        if NEG_RE.search(part) and (own.search(part) or _all_separate(part) or not any(rx.search(part) for rx in _SPECIFIC)):
            return True
    return False


def named_segs(text, key):
    """(품목이 든 토막들, 모두 끝까지 읽히는가). 토막이 없으면 (…, False)."""
    segs = [x for x in _segs(text) if _NAME_ANY[key].search(x)]
    return segs, bool(segs) and not _blocked(text, _NAME_ANY[key]) and all(_NAME_SEG[key].fullmatch(x) for x in segs)


def lump_ok(text):
    """'일식' 뭉뚱그림 토막이 있고 모두 아는 말로 끝까지 읽히는가('일식 별도', '일식(제외)' 는 아님)."""
    segs = [x for x in _segs(text) if _LUMP_ANY.search(x) and not any(rx.search(x) for rx in _NAME_ANY.values())]
    return any("일식" in x for x in segs) and not _blocked(text, _LUMP_ANY) and all(_LUMP_SEG.fullmatch(x) for x in segs)


def _min_h(conf, log=print):
    v = (conf or {}).get("도어체크_최소높이_초과_mm")
    if v is None:
        return 1800.0
    try:
        return float(v)
    except (TypeError, ValueError):
        log(f"'도어체크_최소높이_초과_mm' 값 '{v}' 을 숫자로 못 읽어 1800 을 씀")
        return 1800.0


def _fails(log, what, code, ex):
    log(f"철물 자료 추정({what}) 오류 — {code} 은 앞 버전 결과로 둠: {type(ex).__name__} {ex}")


# ---------------------------------------------------------------- ⑥ 하드웨어 SET 여럿: 도어일람표의 SET 별 문 수
def distribute_sets(res, R, log=print):
    """같은 층 묶음에 SET 가 여럿이라 개수가 다른 품목이 후보이던 줄: 평면도 수 = 도어일람표 수는 이미 맞은 줄이므로
    도어일람표가 문 줄마다 적은 SET 와 문 수로 품목을 확정으로 옮긴다. 층 묶음(같은 sset) 단위로, 묶음의 모든 줄이 온전할 때만.
    줄과 합계는 사본에서 끝내고 마지막에 한꺼번에 바꾼다."""
    if not res or not sw(R, "철물한짝문", "SET배분_사용"):
        return 0
    try:
        from collections import defaultdict
        from .floor_metal import _fhc, _hw_item_key
        sets = res["sets"]
        conf, cand = dict(res["conf"]), dict(res["cand"])
        why = {k: set(v) for k, v in res["cand_why"].items()}
        src = {k: dict(v) for k, v in res["conf_src"].items()}
        groups = {}
        for r in res["rows"]:
            if r.get("sset") and len(r["sset"]) > 1:
                groups.setdefault(id(r["sset"]), []).append(r)
        commit = []                                             # (원래 줄, 바꾼 사본)
        for rs in groups.values():
            try:
                sset = rs[0]["sset"]
                if not all(str(r.get("status", "")).startswith("확정(SET 여럿") and "SET 별 문 수" not in r["status"]
                           and (r.get("qty") or 0) > 0 and r.get("set_ok") and r.get("set") in sset for r in rs) or not all(s in sets for s in sset):
                    continue
                c2, k2 = dict(conf), dict(cand)
                src2 = {k: dict(v) for k, v in src.items()}
                shadow = [(r, dict(r)) for r in rs]
                keys = {_hw_item_key(it) for s in sset for it in sets[s]["items"]}
                for key in sorted(keys, key=str):
                    per = {s: sum(it[0] for it in sets[s]["items"] if _hw_item_key(it) == key) for s in sset}
                    if len(set(per.values())) == 1:
                        continue                                # 같은 개수는 이미 확정
                    for _r, new in shadow:
                        v = per[new["set"]] * new["qty"]
                        if not v:
                            continue
                        if k2.get(key, 0) - v < -1e-6:
                            raise ValueError(f"후보 합계보다 많이 옮기려 함: {key}")
                        k2[key] = k2.get(key, 0) - v
                        c2[key] = c2.get(key, 0) + v
                        src2.setdefault(key, {})
                        src2[key][new["set"]] = src2[key].get(new["set"], 0) + new["qty"]
                        _fhc(new, key, v)
                for _r, new in shadow:
                    new["status"] = "확정(SET 여럿: 도어일람표의 SET 별 문 수)"
                    new["why"] = (f"{new.get('why', '')} — 자료 추정 기준(근거: 도어일람표가 문마다 SET 를 적음, 층·부호의 문 수 합이 평면도와 같음). "
                                  "평면도에는 SET 표시가 없어 자리는 대조하지 않음, 확신 중간")
                conf, cand, src = c2, k2, src2
                commit += shadow
            except Exception as ex:
                _fails(log, "SET 배분", "SET 여럿 묶음 하나", ex)
        if not commit:
            return 0
        for key in list(cand):
            if cand[key] < 1e-6:
                del cand[key]
                why.pop(key, None)
        new_src = {k: defaultdict(float, v) for k, v in src.items()}
        for k, v in (("conf", conf), ("cand", cand), ("cand_why", why), ("conf_src", new_src)):
            res[k].clear()
            res[k].update(v)
        for r, new in commit:
            r.update(new)
        log(f"철물 SET 여럿 {len(commit)}줄: 도어일람표의 SET 별 문 수로 확정")
        return len(commit)
    except Exception as ex:
        _fails(log, "SET 배분", "SET 여럿 줄", ex)
        return 0


# ---------------------------------------------------------------- ⑤ 두 짝 문에 '1' 로 적힌 품목의 단위(그림 표시가 있는 도면)
def _pivot_pair(it):
    """PIVOT 지시선이 닿은 위 모서리 네모와 반대쪽의 같은 네모. 도어체크 보강판은 더 크다."""
    from ..doorleaf import _labels, _near, _door_box, _leader_ends, TOL
    labs = _labels(it, _NAME_ANY[PIVOT])
    if not labs:
        return False
    box = _door_box(it, TOL)
    if not box:
        return False
    x, y, w, h = box
    near = _near(it)
    verts, lines = [], []
    for a, b, c, d in near:
        if max(b, d) < y - .3 * h or min(b, d) > y + .15 * h:      # 아래에서 위로 저장한 세로선도 본다
            continue
        if abs(a - c) <= 1:
            verts.append((a, min(b, d), max(b, d)))
        if abs(b - d) <= 1 and 30 <= abs(c - a) < 150:
            lines.append((min(a, c), max(a, c), b))
    rects = []
    for l, r, top in lines:
        if not (x - 2 <= l < r <= x + w + 2 and min(r - x, x + w - l) < .2 * w):
            continue
        for a, c, bottom in lines:
            if abs(l - a) <= 3 and abs(r - c) <= 3 and 10 <= bottom - top < 80 and all(
                    any(abs(v - edge) <= 3 and lo <= top + 3 and hi >= bottom - 3 for v, lo, hi in verts) for edge in (l, r)) \
                    and any(abs(v - (r if r - x <= x + w - l else l)) <= 3 and lo <= top + 3 and hi >= bottom - 3 and hi - lo <= 86
                            for v, lo, hi in verts):            # 안쪽 세로 변은 짧은 선(긴 선 둘이면 문틀 모서리)
                rects.append((l, r, top, bottom))
    for lab in labs:
        for ex, ey in _leader_ends(near, lab):
            ends = [(ex, ey)] + [(v, hi) for v, lo, hi in verts if abs(v - ex) <= 3 and abs(lo - ey) <= 3]
            for l, r, a, b in rects:
                if any(l - 5 <= u <= r + 5 and a - 5 <= v <= b + 5 for u, v in ends) and any(
                        abs((x + w - r) - (u - x)) <= 15 and abs((r - l) - (v - u)) <= 5
                        and abs(a - top) <= 5 and abs(b - bottom) <= 5 for u, v, top, bottom in rects):
                    return True
    return False


def per_leaf(items, derived, R, log=print):
    """반환 (derived, 금속물량 줄). 일람표 그림이 '두 짝 문에 도어체크 1 이라 적고 표시는 두 개'로 그린 도면에서만:
    두 짝 문의 도어체크 = 표시 수, 피봇힌지 = 자기 그림에 두 표시가 있을 때만 문짝마다, 도어록 = 1 + 잠금 없는 손잡이 1. 표시가 없는 작은 문의 도어체크는 후보."""
    if not derived or not sw(R, "철물한짝문", "그림표시_문짝당_사용"):
        return derived, []
    from ..doorleaf import closer_marks, two_leaf_marks
    min_h = _min_h(jaryo(R, "철물한짝문"), log)
    info, proof = [], {}                    # proof: 일람표(시트)마다 근거 부호
    amb = ambiguous_codes(items)
    for code, it, d, q in _doors(items, derived[1]):
        if code in amb:
            continue
        try:
            two = two_leaf_marks(it) is not None
            marks = closer_marks(it)[0] if CLOSER in _groups(d, "_hw_ok", "_hw_unit") else None
        except Exception as ex:
            _fails(log, "그림 표시", code, ex)
            continue
        info.append((code, two, marks, it, d, q))
        sheet = getattr(it, "region_sheet", None)
        if sheet is not None and two and marks == 2 and any(x["group"] == CLOSER and x["n"] == 1 for x in d.get("_hw_unit") or []):
            proof.setdefault(id(sheet), []).append(code)
    if not proof:
        return derived, []
    summ, detail = dict(derived[0]), list(derived[1])
    at = {id(d): i for i, d in enumerate(derived[1])}
    pivot_on = sw(R, "철물한짝문", "피봇힌지_표시대조_사용")
    small_on = sw(R, "철물한짝문", "작은문_도어체크_후보_사용")
    handle, handle_codes, changed = 0.0, [], []
    for code, two, marks, it, d0, q in info:
        try:
            pf = proof.get(id(getattr(it, "region_sheet", None)))
            h = it.height
            small = isinstance(h, (int, float)) and 0 < h <= min_h
            if not pf or (not two and not small):
                continue
            entries = [(x, False) for x in d0.get("_hw_ok") or []] + [(x, True) for x in d0.get("_hw_unit") or []]
            locks = [x for x, _u in entries if x["group"] == LOCK]
            has_hand = (HANDLE in _groups(d0) or HAND_WORDS_RE.search(_hw_text(it) + " " + _txt(it)) is not None
                        or len(locks) != 1 or any(x["group"] == LOCK for x in d0.get("_hw_nameonly") or []))
            ok, unit, notes, lock_here, moves = [], [], [], False, []
            flags = []                      # 수량은 적힌 대로 두고 확인 표시만
            for x, is_unit in entries:
                new, to = dict(x), ("unit" if is_unit else "ok")
                per_door = (x["n"] == 1 and x.get("unit") in ("조", "개", "EA")             # 'SET' 단위는 그대로
                            and sum(1 for e, _u in entries if e["group"] == x["group"]) == 1)     # 같은 품목이 두 항목이면 적힌 대로
                if per_door and x["group"] == CLOSER and two and marks == 2:
                    new["n"], to = 2.0, "ok"
                    notes.append(f"'{x['raw']}' 1{x['unit']} → 문마다 2(그림의 보강 표시 2개)")
                elif per_door and x["group"] == CLOSER and marks is None and small and small_on:
                    to = "cand"
                    notes.append(f"'{x['raw']}' 1{x['unit']} 은 후보(높이 {h:,.0f} 작은 문이고 그림에 보강 표시가 없음, 확신 낮음)")
                elif per_door and x["group"] == CLOSER and marks is None and small:
                    flags.append(f"'{x['raw']}' 1{x['unit']} 은 적힌 대로: 그림에 보강 표시 없음, 확인")
                elif per_door and x["group"] == PIVOT and two:
                    # 기존 52번도 자기 그림의 양쪽 표시만 본다. 피봇 직접 대조를 켜면 보강 네모로 대신하지 않는다.
                    pair = _pivot_pair(it) if pivot_on else closer_marks(it)[0] == 2
                    to = "ok"
                    if pair:
                        new["n"] = 2.0
                        mark_name = "피봇" if pivot_on else "보강"
                        notes.append(f"'{x['raw']}' 1{x['unit']} → 문짝마다(자기 그림 양쪽 {mark_name} 표시, 문마다 2)")
                    else:
                        notes.append(f"'{x['raw']}' 문마다 1{x['unit']} 그대로(양쪽 피봇 표시 미확인, 확인)")
                elif (per_door and x["group"] == LOCK and two and not has_hand and FH_GROUP not in _groups(d0)
                      and not FH_TXT_RE.search(_hw_text(it) + " " + _txt(it))):     # 플로어힌지 문(유리문 하부키)은 jaryo3 처럼 뺌
                    to = "ok"
                    lock_here = True
                moves.append((x, is_unit, new, to))
            if not flags and not notes and not lock_here:
                continue
            d, s2 = dict(d0), dict(summ)
            if flags:
                d["철물 확인"] = "; ".join([p for p in (str(d.get("철물 확인") or ""),) if p] + flags)
            if notes or lock_here:
                for x, is_unit, new, to in moves:
                    (ok if to == "ok" else unit if to == "unit" else []).append(new)
                    if to != ("unit" if is_unit else "ok") or new["n"] != x["n"]:
                        k = f"{x['raw']} ({x['unit']})" + (" — 적용 단위 확인" if is_unit else "")
                        s2[k] = s2.get(k, 0) - x["n"] * q
                        if abs(s2[k]) < 1e-9:
                            del s2[k]
                        k = f"{new['raw']} ({new['unit']})" + {"ok": "", "unit": " — 적용 단위 확인",
                                                              "cand": " — 후보(그림에 보강 표시 없는 작은 문)"}[to]
                        s2[k] = s2.get(k, 0) + new["n"] * q
                if lock_here:
                    notes.append("양개문 도어록 1 + 잠금 없는 손잡이 1")
                d["_hw_ok"], d["_hw_unit"] = ok, unit
                txt = ", ".join([D._hw_fmt(x) for x in ok] + [D._hw_fmt(x) + "[적용 단위 확인]" for x in unit])
                if txt:
                    d["철물"] = txt
                else:
                    d.pop("철물", None)
                gone = [x for x, iu, _n, to in moves if iu and to != "unit"]
                parts = [p for p in str(d.get("철물 확인") or "").split("; ")
                         if p and not any(p.startswith(f"양개문에 '{x['raw']} ") for x in gone)]
                parts.append("자료 추정 기준(근거: 같은 일람표의 두 짝 문 " + ", ".join(pf[:3])
                             + " 이 도어체크를 1 로 적고 그림에는 2개를 그림): " + " / ".join(notes))
                d["철물 확인"] = "; ".join(parts)
            # 여기까지 끝난 부호만 옮긴다
            if lock_here:
                d["_lock2"] = True
            summ, detail[at[id(d0)]] = s2, d
            if lock_here:
                handle += q
                handle_codes.append(f"{code} {q:g}")
            if notes or lock_here:
                changed.append(code)
        except Exception as ex:
            _fails(log, "두 짝 문 단위", code, ex)
    rows = []
    if handle:
        rows.append(_row("잠금 없는 손잡이 (적힌 도어록 양개문, 둘째 짝)", handle, "개",
                         f"{JARYO_HEAD}(근거: 사용자 확인 2026-12-09 \"보통 양개문은 한쪽은 잠금없는 손잡이\", 견적의 도어록 수 = 문짝 수) / 도면: 도어록 1 이 적힌 두 짝 문"
                         f"(일람표 그림)에 문마다 1개: {_codes(handle_codes)}"))
    if changed:
        log("철물 두 짝 문 단위(그림 표시 근거): " + ", ".join(changed))
    return (summ, detail), rows


# ---------------------------------------------------------------- ⑤ 그림에만 있는 표시: 도어체크 네모, 도어록 지시선
def _joint_lock(it, items, lock_label):
    """공동 개수로 판정되고 실제로 같은 철물 칸을 쓰는 부호끼리만 도어록 지시 글을 공유한다."""
    cell = getattr(it, "hw_cell", None) or {}
    if not cell.get("box") or cell.get("split") or getattr(it, "hw_split_note", None):
        return False
    for o in items:
        other = getattr(o, "hw_cell", None) or {}
        joint = getattr(o, "qty_joint", None) or getattr(it, "qty_joint", None) or ()
        if (o is not it and it.code in joint and o.code in joint and getattr(o, "region_sheet", None) is getattr(it, "region_sheet", None)
                and other.get("box") == cell["box"] and not other.get("split") and not getattr(o, "hw_split_note", None)
                and getattr(o, "hw_row", None) == getattr(it, "hw_row", None) and lock_label(o)):
            return True
    return False


def figure_rows(items, detail, R, log=print):
    rows = []
    use_dc = sw(R, "철물한짝문", "그림표시_도어체크_사용")
    use_lock = sw(R, "철물한짝문", "그림표시_도어록_사용")
    if not (use_dc or use_lock):
        return rows
    from ..doorleaf import closer_marks, lock_label, two_leaf_marks
    dc_n, dc_codes = 0.0, []
    lk_n, lk_codes, hd_n, hd_codes, lk_miss = 0.0, [], 0.0, [], []
    lk_note, lock2 = [], []
    amb = ambiguous_codes(items)
    for code, it, d, q in _doors(items, detail):
        if code in amb:
            continue
        try:
            n_dc, lock, two, said, miss = 0, False, False, None, False
            text = _hw_text(it) or ""
            if use_dc and CLOSER not in _groups(d) and not HINGE_EXCL.search(_txt(it) + " " + text) and not _NAME_ANY[CLOSER].search(text) and not _blocked(text, _NAME_ANY[CLOSER]):
                n_dc = closer_marks(it)[0] or 0
            own = getattr(it, "hw_row", None) or getattr(it, "hardware", "") or ""          # 사양 글의 '일식' 은 보지 않음
            if use_lock and not _groups(d) and lump_ok(own) and not _blocked(own, LOCK_SAID_RE):
                if lock_label(it) or _joint_lock(it, items, lock_label):
                    lock = True
                    two = two_leaf_marks(it) is not None
                    add_handle = two and not _blocked(own, HANDLE_SAID_RE)
                    if not two:
                        said = next((t for t in _column(it, items)[1] if DOUBLE_NOTE_RE.search(t)), None)
                else:
                    miss = True
            tot_dc = n_dc * q
        except Exception as ex:
            _fails(log, "그림 표시", code, ex)
            continue
        if n_dc:
            dc_n += tot_dc
            dc_codes.append(f"{code} {n_dc}×{q:g}")
        if lock:
            if add_handle:
                lock2.append(d)
            lk_n += q
            lk_codes.append(f"{code} {q:g}")
            if add_handle:
                hd_n += q
                hd_codes.append(f"{code} {q:g}")
            elif said:
                lk_note.append(f"{code}('{said.strip()[:40]}')")
        if miss:
            lk_miss.append(f"{code} {q:g}")
    if dc_codes:
        rows.append(_row("도어체크 (그림 표시 수, 칸 글에 없음)", dc_n, "개",
                         f"{JARYO_HEAD}(근거: 그림에 표시가 있는 도면은 표시 수 = 견적 수, 확신 중간) / 도면: 일람표 문 그림의 도어체크 표시 네모를 문짝마다 셈"
                         f"(부호 개수×문 수): {_codes(dc_codes)} / 칸 글에 도어체크가 적힌 문은 적힌 대로라 넣지 않음"))
    if lk_codes:
        rows.append(_row("도어록 (그림 지시선, 문마다 1개)", lk_n, "개",
                         f"{JARYO_HEAD}(근거: 견적의 도어록 수 = 문 수, 확신 중간) / 도면: 칸 글은 '일식' 이고 문 그림이 '도어록' 을 가리키는 부호에 문마다 1개: {_codes(lk_codes)}"
                         + (f" / 확인: 칸에 양개문이라는 글이 있으나 그림은 한 짝이라 둘째 손잡이를 넣지 않음: {_codes(lk_note)}" if lk_note else "")))
    if hd_codes:
        rows.append(_row("잠금 없는 손잡이 (그림 도어록 문, 둘째 짝)", hd_n, "개",
                         f"{JARYO_HEAD}(근거: 사용자 확인 2026-12-09 \"보통 양개문은 한쪽은 잠금없는 손잡이\") / 도면: 위 도어록 문 가운데 두 짝 문: {_codes(hd_codes)}"))
    if lk_codes and lk_miss:
        rows.append(_row("도어록 후보 (수량 비움: 그림에서 '도어록' 글을 못 찾음)", None, "개",
                         f"같은 일람표의 다른 문 그림에는 '도어록' 이 적혀 있음. 이 부호 칸에서는 못 찾음(그림을 다른 부호와 같이 쓰는 칸일 수 있음) → 확인: {_codes(lk_miss)}"))
    for d in lock2:                          # 줄을 다 만든 뒤에만 표시(중간에 실패하면 상세는 앞 그대로)
        d["_lock2"] = True
    return rows


def closer_left(items, detail, rows, R, log=print):
    """v67 x_b: 문 그림에는 도어체크 표시 글이 있는데 어느 줄에도 안 셌고 후보로도 안 적힌 문 → 수량 비운 확인 줄.
    (변형 부호가 원래 칸의 그림을 같이 쓰면 칸 글에 도어체크가 없어 표시가 사라진다.) rows: 지금까지의 철물 줄."""
    if not sw(R, "철물한짝문", "그림표시_도어체크_후보_표시"):
        return []
    from ..doorleaf import closer_label
    said = " ".join(str(r[7]) for r in rows if "도어체크" in r[1] or "도어클로저" in r[1])
    codes = []
    for code, it, d, q in _doors(items, detail):
        try:
            if (_groups(d, "_hw_ok", "_hw_unit", "_hw_nameonly") & {CLOSER} or not closer_label(it)
                    or HINGE_EXCL.search(_txt(it) + " " + (_hw_text(it) or ""))
                    or re.search(r"(?<![A-Za-z0-9-])" + re.escape(code) + r"(?![A-Za-z0-9-])", said)):
                continue
            codes.append(f"{code} {q:g}")
        except Exception as ex:
            _fails(log, "도어체크 표시 글", code, ex)
    if not codes:
        return []
    return [_row("도어체크 후보 (수량 비움: 그림에 도어체크 표시 글, 개수 없음)", None, "개",
                 f"일람표 문 그림에 '도어체크' 글이 있으나 개수를 못 정함(부호, 문 수): {_codes(codes)} → 확인", "도어체크")]


# ---------------------------------------------------------------- ②⑦ 이름만 있는 피봇힌지·도어스톱·플러시볼트
def nameonly_extra(items, detail, R, log=print):
    r = jaryo(R, "철물한짝문")
    use = {PIVOT: sw(R, "철물한짝문", "피봇힌지_사용"), STOP: sw(R, "철물한짝문", "도어스톱_사용"),
           "플러시볼트": sw(R, "철물한짝문", "플러시볼트_사용")}
    if r is None or not any(use.values()):
        return []
    from ..doorleaf import figure_leaves, figure_two_leaves
    min_h = _min_h(r, log)
    tot = {k: {"n": 0.0, "codes": [], "raws": []} for k in use}
    skip = {k: {} for k in use}
    dup = _dups(items, detail)

    for code, it, d, q in _doors(items, detail):
        adds, holds = [], []                    # 이 부호가 끝까지 읽힌 뒤에 한꺼번에 옮긴다
        try:
            have = _groups(d, "_hw_ok", "_hw_unit")
            names = {}
            for x in d.get("_hw_nameonly") or []:
                names.setdefault(x["group"], []).append(x["raw"])
            text = _hw_text(it)
            want = []
            for k in (PIVOT, STOP):
                if use[k] and k in names and k not in have:
                    if named_segs(text, k)[1]:
                        want.append(k)
                    else:
                        holds.append((k, "품목 글을 끝까지 못 읽음(제외·별도·없음일 수 있음)"))
            flush = None
            if use["플러시볼트"] and "플러시볼트" not in have and FLUSH_RE.search(text):
                segs, ok_ = named_segs(text, "플러시볼트")
                if not ok_:
                    holds.append(("플러시볼트", "품목 글을 끝까지 못 읽음(제외·별도·개수 앞섬일 수 있음)"))
                elif any(re.search(r"\d\s{0,8}(?:조|개|EA|SET)", x, re.I) for x in segs):
                    holds.append(("플러시볼트", "개수가 적힌 플러시볼트 글이 있음"))
                else:
                    flush = FLUSH_RE.search(segs[0]).group(0)
                    want.append("플러시볼트")
            if want:
                one = figure_leaves(it)[0]
                two = 2 if one != 1 and figure_two_leaves(it)[0] == 2 else None
                leaves = 1 if one == 1 else two
                full = _spec_lines(it) + "\n" + _column(it, items)[0]
                slide = SLIDE_RE.search(full)
                if dup[code] > 1:
                    holds += [(k, "같은 부호 줄이 여럿(문 수를 못 정함)") for k in want]
                    want = []
                elif NEG_SPEC_RE.search(full):
                    holds += [(k, f"'{NEG_SPEC_RE.search(full).group(0)}' 표기") for k in want]
                    want = []
            if PIVOT in want:
                ex = HINGE_EXCL.search(full)
                if ex or slide:
                    holds.append((PIVOT, f"'{(ex or slide).group(0)}' 표기"))
                elif not leaves:
                    holds.append((PIVOT, "그림에서 문짝 수를 못 정함"))
                else:
                    adds.append((PIVOT, leaves * q, f"{code} {leaves}×{q:g}", names[PIVOT]))
            if STOP in want:
                if slide:
                    holds.append((STOP, f"'{slide.group(0)}' 표기"))
                elif leaves != 1:
                    holds.append((STOP, "두 짝 문(1개인지 2개인지 도면마다 다름)" if leaves == 2 else "그림에서 한 짝 문으로 확인 못 함"))
                elif not (it.height or 0) > min_h:
                    holds.append((STOP, f"높이 {min_h:g} 이하 작은 문"))
                else:
                    adds.append((STOP, q, f"{code} {q:g}", names[STOP]))
            if "플러시볼트" in want:
                if leaves == 2 and not slide:
                    adds.append(("플러시볼트", 2 * q, f"{code} 2×{q:g}", [flush]))
                else:
                    holds.append(("플러시볼트", "그림에서 두 짝 여닫이문으로 확인 못 함"))
        except Exception as ex:
            _fails(log, "이름만 철물", code, ex)
            continue
        for k, n, label, raws in adds:
            tot[k]["n"] += n
            tot[k]["codes"].append(label)
            tot[k]["raws"] += [x for x in raws if x not in tot[k]["raws"]]
        for k, w in holds:
            skip[k].setdefault(w, []).append(code)
    spec = {PIVOT: (f"{PIVOT} (이름만 표기, 문짝마다 1조)", "조",
                    "도면에 개수를 적은 두 벌은 문짝마다 1. 견적에는 이 줄을 두지 않는 일이 많음(줄이 있는 곳 약 29%), 확신 중간",
                    "일람표 그림의 문짝 수(한 짝 1, 두 짝 2) × 문 수. 오토힌지·플로어힌지·자동문 칸은 뺌"),
            STOP: (f"{STOP} (이름만 표기, 한 짝 문 1개)", "개",
                   "개수를 적은 도면의 한 짝 문은 모두 1. 견적에는 이 줄이 없는 곳이 많음, 확신 낮음",
                   f"일람표 그림에서 한 짝 여닫이문이고 높이 {min_h:g} 초과"),
            "플러시볼트": ("플러시볼트 (이름만 표기, 두 짝 문 2개)", "개", "SET 도면 3곳의 두 짝 문 2개, 확신 중간",
                      "일람표 그림에서 두 짝 여닫이문")}
    rows = []
    for k, (label, unit, basis, how) in spec.items():
        if tot[k]["codes"]:
            raws = "·".join(f"'{x}'" for x in tot[k]["raws"])
            rows.append(_row(label, tot[k]["n"], unit,
                             f"{JARYO_HEAD}(근거: {basis}) / 도면: 일람표에 {raws} 이름만(개수 없음), {how}: {_codes(tot[k]['codes'])}"))
        if skip[k]:
            rows.append(_row(f"{k} 후보 (수량 비움: 이름만 표기, 조건을 못 맞춤)", None, unit,
                             " / ".join(f"{w}: {_codes(v)}" for w, v in skip[k].items())[:1200] + " → 확인"))
    return rows


# ---------------------------------------------------------------- v67 x_b: 그림의 문짝 수, 문짝 재료, 끊긴 괘선의 철물 칸
def _drawn(it, log=print):
    """(일람표 그림에서 확정한 문짝 수 또는 None, 보인 열림 표시 수 또는 None)."""
    try:
        from ..doorleaf import drawn_leaves
        n, _why, seen = drawn_leaves(it)
        return n, seen
    except Exception as ex:
        _fails(log, "그림의 문짝 수", it.code, ex)
        return None, None


LEAF_ROW_RE = re.compile(r"\s{0,8}문\s{0,8}짝\s{0,8}")


def leaf_material(it):
    """일람표의 '문 짝' 재료 줄에서 이 부호 칸에 적힌 글. 행 이름이나 글을 못 찾으면 ''."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg:
        return ""
    l, t, r, b = rg
    labs = [x for x in sh.texts if LEAF_ROW_RE.fullmatch(x.text or "") and x.cx < l and t < x.cy <= b + (b - t)]
    if not labs:
        return ""
    lab = min(labs, key=lambda x: (x.cy, l - x.cx))
    h = max(lab.y1 - lab.y0, 1.0)
    return " ".join(x.text.strip() for x in sorted(sh.texts, key=lambda x: x.cx)
                    if x is not lab and l <= x.cx <= r and abs(x.cy - lab.cy) <= h)


_ROW_LABEL = re.compile(r"(?:비고|특기(?:사항)?|마감|유리(?:및마감)?|철물|부속철물|위치(?:/개소)?|개소|수량|창호명|문틀|문짝|FRAME|GLASS|FINISH|REMARKS?)[:：]?", re.I)


def _same_band(rg, other):
    if not other:
        return False
    margin = .15 * min(rg[3] - rg[1], other[3] - other[1])
    return abs(rg[1] - other[1]) <= margin and abs(rg[3] - other[3]) <= margin


def _read_row(sh, lab, h, right, word):
    """행 이름부터 값 칸 끝까지. 이름 옆 첫 세로선은 그 앞에 값이 없고 이름 칸 안일 때만 건너뛴다."""
    near = [x for x in sh.texts if x is not lab and abs(x.cy - lab.cy) <= 2.5 * h
            and lab.x1 <= x.x0 and x.cx <= right + .5 * h and (x.text or "").strip()]
    row = sorted((x for x in near if abs(x.cy - lab.cy) <= .6 * h), key=lambda x: x.x0)
    if not row:
        return ""
    walls = sorted({round(a, 1) for a, b, c, d in getattr(sh, "segments", None) or ()
                    if abs(a - c) <= 1 and min(b, d) <= lab.cy <= max(b, d) and lab.x1 < a < right})
    if walls and walls[0] <= row[0].x0 and walls[0] - lab.x1 <= max(2 * h, lab.x1 - lab.x0):
        walls = [v for v in walls if v > walls[0] + 2]
    stop = walls[0] if walls else right
    for x in row:
        label = re.sub(r"\s", "", x.text)
        if label == word or _ROW_LABEL.fullmatch(label):
            stop = min(stop, x.x0)
            break
    if any(x.x0 < stop <= x.cx for x in row):  # 경계에 걸친 토막을 버린 채 앞부분만 읽지 않는다
        return ""
    got = [x for x in row if x.cx < stop]
    if not got or any(x.x1 > stop + (.5 * h if stop == right else 0) for x in got):
        return ""
    def other_row(x):        # 그 높이의 행 이름 칸에 다른 행 이름이 있으면 철물의 둘째 줄이 아니라 다른 행
        return any(t is not lab and t.x0 < lab.x1 and abs(t.cy - x.cy) <= .6 * h and abs(t.cx - lab.cx) <= max(h, lab.x1 - lab.x0)
                   and _ROW_LABEL.fullmatch(re.sub(r"\s", "", t.text or "")) for t in sh.texts)

    if any(.6 * h < abs(x.cy - lab.cy) and x.cx < stop and not other_row(x) for x in near):
        return ""
    text = " ".join(x.text.strip() for x in got)
    return "" if NEG_RE.search(text) else text


def fill_hw_rows(items, R, log=print):
    """칸의 가로 괘선이 빠져 '철 물' 칸을 못 찾은 부호: 같은 장의 다른 칸이 읽힌 그 행 이름과 같은 높이에 있는, 이 칸의 행 이름 옆 글을 읽는다.
    반환: 채운 부호. rules '철물'.'괘선없는_칸_읽기' 가 꺼지면 아무것도 안 한다."""
    from ..doorleaf import shared_figures
    shared = shared_figures(items)  # 이 뒤 파생물량에서 그림으로 문짝 수를 읽기 전에 공통 그림을 표시
    if not ((R or {}).get("철물") or {}).get("괘선없는_칸_읽기"):
        return []
    used = {(id(getattr(o, "region_sheet", None)), label.cx, label.cy)
            for o in items if (label := (getattr(o, "hw_cell", None) or {}).get("label")) is not None}
    done = []
    for it in items:
        try:
            rg, sh = getattr(it, "region", None), getattr(it, "region_sheet", None)
            if (getattr(it, "hw_row", None) is not None or it.hardware or not rg or sh is None or id(it) in shared
                    or D.parse_hardware(D.spec_of(it))["items"]):
                continue
            donors = [(o.hw_cell["label"], o) for o in items if o is not it and getattr(o, "region_sheet", None) is sh
                      and getattr(o, "hw_row", None) and isinstance(getattr(o, "hw_cell", None), dict) and o.hw_cell.get("label") is not None]
            l, t, r, b = rg
            found = []
            next_top = min((o.region[1] for o in items if getattr(o, "region_sheet", None) is sh
                            and getattr(o, "region", None) and o.region[1] >= b - .1 * (b - t) and o.region[0] < r and o.region[2] > l),
                           default=b + (b - t))
            for lab0, other in donors:
                word = re.sub(r"\s", "", lab0.text or "")
                h = max(lab0.y1 - lab0.y0, 1.0)
                for x in sh.texts:
                    if (l <= x.cx <= r and t < x.cy < min(max(next_top, b), b + (b - t)) and abs(x.cy - lab0.cy) <= h * .5
                            and (x.cy <= b or _same_band(rg, getattr(other, "region", None)))
                            and (id(sh), x.cx, x.cy) not in used and re.sub(r"\s", "", x.text or "") == word):
                        found.append((x, h, word))
            uniq = {id(x): (x, h, word) for x, h, word in found}
            if len(uniq) != 1:
                continue
            lab, h, word = next(iter(uniq.values()))
            text = _read_row(sh, lab, h, r, word)
            if not D.parse_hardware(text, prefix=True)["items"]:
                continue
            used.add((id(sh), lab.cx, lab.cy))
            it.hw_row = text
            it.hw_row_status = f"찾음 ('{lab.text.strip()}' 행, 칸 괘선이 없어 같은 행 높이의 행 이름 옆 글)"
            it.hw_split_note = "이 칸은 가로 괘선이 없어 같은 행 높이의 행 이름 옆 글로 읽음 — 확인"
            done.append(it.code)
        except Exception as ex:
            _fails(log, "괘선 없는 철물 칸", it.code, ex)
    if done:
        log("철물 칸(가로 괘선 없음)을 같은 행 이름 옆 글로 읽음: " + ", ".join(done))
    return done


def leaf_check(t_rows, t_info, items, derived, R, log=print):
    """플로어힌지가 개수로 적힌 문: 그림에서 문짝 수가 확정되고 그 수가 다르면 강화도어는 그림의 문짝 수로, 못 정하면 그대로 두고 표시.
    플로어힌지 개수는 적힌 대로. t_rows 는 사본을 고쳐 돌려준다."""
    out = list(t_rows)
    if not sw(R, "강화도어", "그림_문짝수_사용") or not derived:
        return out
    by_code = {it.code: it for it in items}
    dd = {d.get("부호"): d for d in derived[1]}
    from ..doorleaf import shared_figures
    shared_figures(items)
    duplicates = _dups(items, derived[1])
    for code, c in sorted(((t_info or {}).get("confirmed") or {}).items()):
        try:
            if duplicates[code] > 1:
                continue
            it, d, i = by_code.get(code), dd.get(code), c["row"]
            r = out[i]
            q = float((d or {}).get("수량") or 0)
            if it is None or not q or d.get("_std_say") or "일람표 " not in r[7] or "하드웨어 SET" in r[7] or getattr(getattr(it, "glass_review", None), "hw_doors", None):
                continue                                  # SET·큰 틀 문짝으로 센 줄은 그대로
            per = c["n"] / q
            n, seen = _drawn(it, log)
            if n is not None and abs(n - per) < 1e-9:
                continue
            if n is None:
                note = "그림의 문짝 수 미확인, 확인"
                say = "그림의 문짝 수 미확인" + (f": 열림 표시 {seen}개가 보이나 확정하지 않음, 적힌 플로어힌지는 문마다 {per:g}개" if seen else "")
                out[i] = (r[0], f"{r[1]}({note})", r[2], r[3], r[4], r[5], r[6], f"{r[7]} / {say}")
            else:
                note = f"그림의 문짝 {n}짝과 적힌 플로어힌지 {per:g}개가 다름, 확인"
                say = f"일람표 그림의 문짝 {n}짝 × 문 {q:g} = {n * q:g} 로 셈. 플로어힌지는 적힌 {per:g}개 × {q:g} 그대로"
                out[i] = (r[0], f"{r[1]}({note})", r[2], r[3], n * q, r[5], r[6], f"{r[7]} / {say}")
            d["철물 확인"] = "; ".join(x for x in (d.get("철물 확인"), f"플로어힌지·손잡이는 적힌 개수, {note}") if x)
        except Exception as ex:
            _fails(log, "그림의 문짝 수", code, ex)
    return out


def standard_text(items, derived, R, log=print):
    """여러 칸에 똑같이 적힌 철물 개수 글이 그림에서 확정한 문짝 수와 두 칸 이상 다르면 표준 문AA현장 보고, 그 묶음의 플로어힌지·손잡이를
    그림의 열림 표시 문짝 수로 바꾼다(강화도어는 이 플로어힌지 수를 따른다). derived 는 사본을 고쳐 돌려준다."""
    if not derived or not sw(R, "강화도어", "표준문구_그림문짝_사용"):
        return derived
    from ..doorleaf import drawn_leaves, leaf_marks, shared_figures
    from .hw_conv import figure_marks, shared_with
    shared = shared_figures(items)
    narrow = set()                      # 좁은 부호 칸들이 그림 하나를 같이 쓰는 모양: 그림의 문짝 수를 한 부호에 줄 수 없다
    for it in items:
        mates = shared_with(it, items) if it.region and it.region[2] - it.region[0] >= 800 else []     # 그림 칸(넓은 칸) 기준
        if mates:
            narrow |= {id(it)} | {id(o) for o in mates}
    amb, dups = ambiguous_codes(items), _dups(items, derived[1])
    groups = defaultdict(list)
    for code, it, d, q in _doors(items, derived[1]):
        fh = [x for k in ("_hw_ok", "_hw_unit") for x in d.get(k) or [] if x["group"] == FH_GROUP]
        if len(fh) != 1 or code in amb or dups[code] > 1 or id(it) in narrow or SLIDE_RE.search(_txt(it)):
            continue
        groups[re.sub(r"\s+", "", _hw_text(it))].append((code, it, d, q, fh[0]))
    summ, detail = dict(derived[0]), list(derived[1])
    at = {id(d): i for i, d in enumerate(derived[1])}
    marks, changed = None, []
    for text, members in sorted(groups.items()):
        try:
            if not text or len(members) < 2:
                continue
            drawn = {code: drawn_leaves(it)[0] for code, it, *_ in members}
            if len({(id(it.region_sheet), tuple(it.region)) for code, it, _d, _q, fh in members if drawn[code] and drawn[code] != fh["n"]}) < 2:
                continue
            if marks is None:
                marks = figure_marks(items)[0]
            for code, it, d0, q, fh in members:
                k = drawn[code]
                if not k and id(it) not in shared:                # 셋 이상: 따로 읽은 두 수(칸 안 표시, 그림 범위 표시)가 같을 때만
                    own, stray = leaf_marks(it.region_sheet.segments, it.region)
                    if own and not stray and len(own) == len(marks.get(id(it)) or []) and max(m[3] for m in own) - min(m[3] for m in own) <= 100:
                        k = len(own)
                d, s2, was, gone = dict(d0), dict(summ), fh["n"], set()
                if k:
                    ok, unit = [], []
                    for key, dst in (("_hw_ok", ok), ("_hw_unit", unit)):
                        for x in d0.get(key) or []:
                            if x["group"] not in (FH_GROUP, HANDLE) or x["n"] != was:
                                dst.append(x)
                                continue
                            if key == "_hw_unit":             # 수로 바꾼 품목의 '원문 값 그대로' 확인 글은 지운다
                                gone.add(f"양개문에 '{x['raw']} ")
                            for name, add in ((f"{x['raw']} ({x['unit']})" + (" — 적용 단위 확인" if key == "_hw_unit" else ""), -was * q),
                                              (f"{x['raw']} ({x['unit']})", k * q)):
                                s2[name] = s2.get(name, 0) + add
                                if abs(s2[name]) < 1e-9:
                                    del s2[name]
                            ok.append(dict(x, n=float(k)))
                    d["_hw_ok"], d["_hw_unit"] = ok, unit
                    d["철물"] = ", ".join([D._hw_fmt(x) for x in ok] + [D._hw_fmt(x) + "[적용 단위 확인]" for x in unit])
                    d["철물 확인"] = "; ".join(p for p in str(d0.get("철물 확인") or "").split("; ") if p and not p.startswith(tuple(gone)))
                    d["_std_say"] = (f"철물 칸 원문 '{_hw_text(it).strip()[:80]}' 는 {len(members)}칸에 똑같이 적힌 표준 문구(그림의 문짝 수와 다른 칸이 둘 이상): "
                                     f"일람표 그림의 문짝 {k}짝")
                    note = f"{d['_std_say']}, 플로어힌지·손잡이를 적힌 {was:g} 대신 {k} 로 셈, 확인"
                    changed.append(f"{code} {was:g}→{k}")
                else:
                    note = f"같은 철물 글이 여러 칸에 적힌 표준 문AA현장 보이나 그림의 문짝 수를 못 정해 적힌 {was:g} 그대로, 확인"
                d["철물 확인"] = "; ".join(x for x in (str(d.get("철물 확인") or ""), note) if x)
                summ, detail[at[id(d0)]] = s2, d
        except Exception as ex:
            _fails(log, "표준 문구 문짝 수", members[0][0], ex)
    if changed:
        log("표준 문구 철물 → 그림의 문짝 수: " + ", ".join(changed))
    return summ, detail


def left_out(rows, t_rows):
    """합계 줄(강화도어 손잡이·이름만 플로어힌지)의 근거에 후보로 남긴 부호를 적는다. 새 rows 를 돌려준다."""
    codes = []
    for r in t_rows:
        if r[0] != "강화도어" or "후보" not in r[1]:
            continue
        if r[2]:
            codes.append(r[2].split(" · ")[0])
        elif "→ 확인: " in str(r[7]):
            codes += re.findall(r"(?:^|, )([A-Za-z]{1,6}-?[0-9][0-9A-Za-z-]{0,8})\(", str(r[7]).split("→ 확인: ", 1)[1])
    codes = sorted({re.sub(r"[()]", " ", c).strip() for c in codes if c})
    if not codes:
        return rows
    said = f"(후보로 남긴 부호: {', '.join(codes[:14])}" + (f" 등 {len(codes)}개" if len(codes) > 14 else "") + " — 이 합계에 없음. 근거: "
    return [(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7].replace("(근거: ", said, 1))
            if r[0] == KIND and r[4] is not None and r[1].startswith(("강화도어 손잡이", "플로어힌지")) else r for r in rows]


# ---------------------------------------------------------------- ③④ 강화도어
def _dups(items, detail):
    """부호마다 일람표 항목 수와 파생물량 줄 수 가운데 큰 것."""
    a, b = Counter(it.code for it in items), Counter(d.get("부호") for d in detail or [])
    return Counter({c: max(a[c], b[c]) for c in set(a) | set(b)})


def _column(it, items=()):
    """그림 칸과 그 아래 사양 줄의 글. 아래에 다른 그림 칸이 시작하면 거기까지만(남의 칸 글로 이 문을 막거나 확정하지 않음)."""
    sh, rg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if sh is None or not rg:
        return "", []
    l, t, r, b = rg
    h = b - t
    end = min([o.region[1] for o in items if o is not it and getattr(o, "region_sheet", None) is sh and getattr(o, "region", None)
               and o.region[0] < r and o.region[2] > l and o.region[1] >= b - 0.1 * h] + [b + 0.6 * h])
    # 다음 그림 위의 부호·창호명 행도 이 칸의 사양이 아니다.
    end = min([o.tag_box[1] for o in items if o is not it and getattr(o, "region_sheet", None) is sh
               and getattr(o, "tag_box", None) and o.tag_box[0] < r and o.tag_box[2] > l and o.tag_box[1] > b] + [end])
    toks = [x.text for x in sh.texts if l <= x.cx <= r and t <= x.cy <= max(b, end)]
    return "\n".join(toks), toks


def _own_glass(it, items):
    """자기 칸의 강화유리 글. 그림 칸 안이거나, 그림 아래 사양 줄(유리 다음에 철물 '일식')이고 그 사이에 다른 그림 칸이 시작하지 않는 것."""
    l, t, r, b = it.region
    col = [x for x in it.region_sheet.texts if l <= x.cx <= r and x.cy >= t]
    end = min((x.cy for x in col if "일식" in (x.text or "")), default=None)      # 자기 칸의 철물 줄
    if end is not None and (end > b + 0.6 * (b - t) or any(
            o is not it and getattr(o, "region_sheet", None) is it.region_sheet and o.region
            and o.region[0] < r and o.region[2] > l and b - 0.1 * (b - t) <= o.region[1] <= end for o in items)):
        end = None
    return [x.text for x in col if TEMPERED_RE.fullmatch(x.text or "") and x.cy <= (b if end is None else max(b, end))]


def _spec_lines(it):
    return "\n".join(getattr(it, k, "") or "" for k in ("name", "glass", "spec_text", "frame", "hardware", "hw_row"))


def _door_glass(it, items):
    """문짝 글이 있으면 그 글끼리, 없으면 칸 전체에서 가장 얇은 강화유리를 고른다."""
    explicit, other = [], []
    named = False                                     # '강화도어 12T' 처럼 문을 이름으로 적은 글이 있음
    composite = bool(re.search(_LAYERED + r".{0,12}(?:도어|문)", getattr(it, "name", "") or ""))
    for text in [*_column(it, items)[1], getattr(it, "glass", ""), getattr(it, "spec_text", "")]:
        glass_before = False                          # 같은 글에서 앞에 유리가 적혔는가
        for part in _HEAD_SPLIT.split(text or ""):
            plus = glass_before and part.lstrip().startswith("+")      # '10T 강화 / + 12T 공기층 / …' 처럼 겹쳐 적은 유리
            part = part.strip(" \t+")
            head = DOOR_HEAD_RE.match(part)
            body = part[head.end():].strip() if head else part
            if not head and not OTHER_HEAD_RE.match(part) and (COMPOSITE_RE.search(part) or plus and GLASS_TOKEN_RE.search(part)):
                composite = True
            glass_before = glass_before or bool(GLASS_TOKEN_RE.search(part) or COMPOSITE_RE.search(part))
            if not (GLASS_TOKEN_RE.search(body) or (head and MIXED_RE.search(body))):
                continue
            body = _COLOR.sub("", body).strip()
            if len(body) <= 80 and (DOOR_NAMED_RE.fullmatch(body) or TEMPERED_RE.fullmatch(body)):
                named = named or bool(DOOR_NAMED_RE.fullmatch(body))
                mm = float(re.search(r"\d{1,2}(?:\.\d)?", body).group())
                (explicit if head else other).append((mm, part))
            elif head:
                return None
    if composite and not (explicit or named):
        return None                                   # 문짝이 복층·접합일 수 있음: 문 글이 따로 없으면 확정하지 않음
    return min(explicit or other, default=None)


def door_glass_ok(it, items):
    got = _door_glass(it, items)
    return bool(got and got[0] >= 10)


def _leaf_record(tg_res, code, q):
    """문짝 유리 빼기가 실제로 성공한 기록에서 문짝 수(/문). 없으면 None."""
    for e in (tg_res or {}).get("door_removed") or []:
        if e[0] == code and (e[2] or e[3]) and e[5] and abs(float(e[4] or 0) - float(q)) < 1e-9:
            return int(e[5]), bool(e[2])
    return None


def tempered_more(t_rows, t_info, items, derived, tg_res, R, log=print):
    """이름만 있는 플로어힌지(②), 칸이 '일식' 뿐인 강화유리 문(③)을 강화도어 확정으로. t_rows 를 사본에서 고쳐 (새 t_rows, 철물 줄) 반환."""
    out, extra = list(t_rows), []
    if jaryo(R, "강화도어") is None or not derived:
        return out, extra
    dd = {d.get("부호"): d for d in derived[1]}
    by_code = {it.code: it for it in items}
    known = set((t_info or {}).get("confirmed") or {}) | set((t_info or {}).get("candidates") or {})
    for m in (t_info or {}).get("multi") or []:
        known |= set(m[1])
    from ..doorleaf import shared_figures
    shared = shared_figures(items)
    seen = _dups(items, derived[1])
    if sw(R, "강화도어", "이름만_플로어힌지_사용"):
        fh_n, fh_codes = 0.0, []
        for code, why in sorted(((t_info or {}).get("candidates") or {}).items()):
            try:
                it, d = by_code.get(code), dd.get(code)
                if it is None or d is None or seen.get(code) != 1 or not FH_ONLY_WHY.fullmatch(why or ""):
                    continue                              # 같은 부호 줄이 여럿이면 문 수를 못 정해 후보 그대로
                q = float(d.get("수량") or 0)
                rec = _leaf_record(tg_res, code, q)
                if id(it) in shared and rec and _drawn(it, log)[0] != rec[0]:
                    continue
                drawn = None
                if q and not rec and sw(R, "강화도어", "후보문_그림확정_사용"):
                    drawn = _drawn(it, log)[0]             # 유리 빼기가 문짝을 못 가른 문: 그림의 열림 표시로 문짝 수
                if not q or not ((rec and rec[1]) or drawn):
                    continue
                full = _spec_lines(it) + "\n" + _column(it, items)[0]
                glass_spec = _door_glass(it, items)
                if (not glass_spec or glass_spec[0] < 10 or ALUM_RE.search(full) or SLIDE_RE.search(full)
                        or FH_DOOR_EXCL_RE.search(FRAME_MAT_RE.sub(r"\1 ", STAINLESS_RE.sub(" ", full))) or FH_THIN_RE.search(full) or NEG_SPEC_RE.search(full)
                        or str(d.get("철물 출처", "")).startswith(SET_SRC) or FH_GROUP in _groups(d, "_hw_ok", "_hw_unit")
                        or not named_segs(_hw_text(it), FH_GROUP)[1]):
                    continue
                i = next((i for i, r in enumerate(out) if r[0] == "강화도어" and "후보" in r[1] and r[2].startswith(code + " · ")), None)
                if i is None:
                    continue
                per = rec[0] if rec and rec[1] else drawn
                n = q * per
                name = out[i][1].split(" 후보")[0]
                row = ("강화도어", name, out[i][2], "EA", n, "", None,
                       f"{JARYO_HEAD}(근거: 견적의 강화도어 수 = 플로어힌지 수, 플로어힌지가 이름만인 도면 1곳에서 문짝 수가 견적과 2짝 차이, 확신 중간) / "
                       f"도면: 플로어힌지 이름만(개수 없음), 일람표 그림에서 가른 유리 문짝 {per}짝 × 문 {q:g}(이 문짝 유리는 유리 줄에서 뺐음, 유리문_유리 시트) / 손잡이는 '강화도어 손잡이' 줄")
                if drawn:
                    glass_in = "이 문짝 유리는 유리 줄에서 빼지 못해 겹칠 수 있음"
                    mine = glass_spec[1]
                    row = ("강화도어", f"{name}(문짝 유리를 유리 줄에서 못 뺌, 확인)", out[i][2], "EA", n, "", None,
                           f"{JARYO_HEAD}(근거: 견적의 강화도어 수 = 플로어힌지 수, 확신 중간) / 도면: 플로어힌지 이름만, 자기 칸의 문 유리 글 '{mine[:40]}', "
                           f"일람표 그림에 문짝 모양 열림 표시 {per}짝 × 문 {q:g} / {glass_in}, 확인 / 손잡이는 '강화도어 손잡이' 줄")
                label = f"{code} {per}×{q:g}"
            except Exception as ex:
                _fails(log, "강화도어(이름만 플로어힌지)", code, ex)
                continue
            out[i] = row
            fh_n += n
            fh_codes.append(label)
        if fh_codes:
            extra.append(_row("플로어힌지 (이름만 표기, 유리 문짝마다 1개)", fh_n, "개",
                              f"{JARYO_HEAD}(근거: 견적의 플로어힌지 수 = 강화도어 수) / 도면: 플로어힌지 이름만(개수 없음), 그림에서 가른 유리 문짝마다 1개: {_codes(fh_codes)}"))
    if sw(R, "강화도어", "일식_유리문짝_사용"):
        held = []
        for code, it, d, q in _doors(items, derived[1]):
            try:
                if code in known or _groups(d) or not DOOR_TYPE_RE.fullmatch(it.type or ""):
                    continue
                hw = _hw_text(it)
                if "일식" not in hw or D.parse_hardware(hw)["items"]:
                    continue
                col, toks = _column(it, items)
                glass = [t for t in toks if GLASS_TOKEN_RE.search(t)]
                if getattr(it, "match_joined", False):          # v70: 두 그림을 합친 창은 칸이 하나가 아니다
                    if not any(re.search(r"(?<!반)강화|TEMPERED|(?<![A-Z])T\.?G(?![A-Z])", t, re.I) for t in glass + [_spec_lines(it)]):
                        continue                               # 강화유리 글이 없는 문은 알리지 않는다
                    held.append(f"{code}(두 그림으로 나눠 그린 창: 문짝은 그림마다 읽었으나 강화도어 확정은 하지 않음)" if _leaf_record(tg_res, code, q)
                                else f"{code}(두 그림으로 나눠 그린 창: 문짝을 그림에서 세지 않음)")
                    continue
                l, t_, r_, b = it.region
                mine = _own_glass(it, items)
                if not any(TEMPERED_RE.fullmatch(t) for t in glass):
                    continue
                full = _spec_lines(it) + "\n" + col
                rec = _leaf_record(tg_res, code, q)
                bad = [t for t in glass if not TEMPERED_RE.fullmatch(t)]
                plain = REINF_RE.sub(" ", full)
                leaf = LEAF_METAL_RE.search(plain)
                mat, mix = MATERIAL_RE.search(STAINLESS_RE.sub(" ", plain)), MIXED_RE.search(full)
                thick = {TEMPERED_RE.fullmatch(t).group(1) for t in glass if TEMPERED_RE.fullmatch(t)}
                why = ("같은 부호 줄이 여럿" if seen.get(code) != 1 else
                       "자동문·미닫이·접이 표기" if SLIDE_RE.search(full) else
                       "알루미늄 틀 표기" if ALUM_RE.search(full) else
                       f"문 재료 '{mat.group(0)}' 표기" if mat else
                       f"문짝이 금속판일 수 있는 글('{leaf.group(0)[:30]}')" if leaf else
                       f"'{mix.group(0)}' 표기(한 겹 강화유리가 아닐 수 있음)" if mix else
                       "접합·복층 문 표기" if LAMINATED_DOOR_RE.search(full) else
                       f"'{NEG_SPEC_RE.search(full).group(0)}' 표기" if NEG_SPEC_RE.search(full) else
                       f"칸에 다른 유리 글('{bad[0][:40]}')" if bad else
                       "칸의 유리 두께가 여럿" if len(thick) > 1 else
                       "유리 두께 10mm 미만" if min(float(x) for x in thick) < 10 else
                       "강화유리 글이 자기 칸 밖(아래 칸일 수 있음)" if not mine else
                       "그림에서 문짝을 못 가름" if not rec else
                       "공통 그림에서 이 부호의 문짝 수를 못 정함" if id(it) in shared and _drawn(it, log)[0] != rec[0] else
                       "문짝 유리를 유리 면적에서 못 뺌(두 번 셀 수 있음)" if not rec[1] and d.get("유리") else None)
                if why:
                    held.append(f"{code}({why})")
                    continue
                th = next(iter(thick))
                name = "세이프도어" if SAFE_RE.search(full) else "강화도어"
                border = "(문짝 테두리 재료도 스텐일 수 있음)"
                if sw(R, "강화도어", "문짝재료_표시"):
                    said = leaf_material(it)
                    border = ""
                    if said and STAINLESS_RE.search(said):
                        border = f". 일람표 문짝 재료 칸에 '{said}' 이라고 적혀 있음 — 강화도어인지 확인"
                        name += "(일람표 문짝 재료 칸에 스텐레스 스틸 이라고 적혀 있음, 강화도어인지 확인)"
                row = ("강화도어", name, f"{code} · THK{th} · {SIZE_UNKNOWN}", "EA", q * rec[0], "", None,
                       f"{JARYO_HEAD}(근거: 견적 6곳 중 6곳, 반례는 알루미늄 틀 문). "
                       f"{'틀 재료 스텐' if STAINLESS_RE.search(full) else '틀 재료 표기 없음'}, 문짝 유리 {th}T 강화{border}. 확신 중간 / "
                       f"도면: 칸의 유리 글 '{mine[0].strip()}', 일람표 그림에서 가른 문짝 {rec[0]}짝 × 문 {q:g} / 손잡이는 '강화도어 손잡이' 줄")
                if not lump_ok(hw):
                    held.append(f"{code}(철물 글을 끝까지 못 읽음: 별도·제외일 수 있음)")
                    continue
                out.append(row)
                known.add(code)
            except Exception as ex:
                _fails(log, "강화도어(일식)", code, ex)
        if held:
            out.append(("강화도어", "강화도어 후보 (수량 비움)", "", "EA", None, "", None,
                        f"칸이 '일식' 이고 강화유리 글이 있으나 확정 조건을 못 맞춤 → 확인: {_codes(held)}"))
    return out, extra


def handle_rows(t_rows, detail, hw_res, R, log=print, items=()):
    """④ 확정한 강화도어 수만큼 손잡이 한 줄. 손잡이 개수가 적힌 문, SET 에 손잡이가 든 문은 뺀다(두 번 세지 않음).
    묶음 줄에서 일부 부호만 걸리면 나눌 수 없어 그 줄은 수량을 비운 확인 줄로 낸다."""
    if not sw(R, "강화도어", "손잡이_사용"):
        return []
    try:
        dd = {}
        for d in detail or []:
            dd.setdefault(d.get("부호"), []).append(d)
        sets = (hw_res or {}).get("sets") or {}
        with_handle = {s for s, v in sets.items() if any(SET_HANDLE_RE.search(" ".join(str(x) for x in it[1:])) for it in v.get("items") or [])}
        in_set = set()
        for r in (hw_res or {}).get("rows") or []:
            if r.get("set") in with_handle:
                in_set |= {c for c in list(r.get("codes") or []) + [r.get("ref")] if c}
                if r.get("no"):
                    in_set.add(f"{r.get('floor') or '?'} {r.get('no')}".strip())
        # 이름만 적힌 손잡이는 '철물한짝문'.'품목' 에 손잡이가 있을 때만 다른 줄(jaryo3)이 센다
        keys = ("_hw_ok", "_hw_unit") + (("_hw_nameonly",) if HANDLE in ((jaryo(R, "철물한짝문") or {}).get("품목") or []) else ())
        excluded = {it.code for it in items if _blocked(_hw_text(it), HANDLE_SAID_RE)}
        amb = ambiguous_codes(items)
        held = {c for c, ds in dd.items() if any(d.get("_handle_held") for d in ds)}
    except Exception as ex:
        _fails(log, "강화도어 손잡이", "손잡이 줄", ex)
        return []

    def has(c):
        return c in in_set or c in excluded or any(
            d.get("_lock2") or HANDLE in _groups(d, *(("_hw_ok", "_hw_unit") if d.get("_handle_skipped") else keys))    # jaryo3 가 안 센 문은 여기서
            for d in dd.get(c, []))

    total, codes, part = 0.0, [], []
    for r in t_rows:
        try:
            if r[0] != "강화도어" or not r[4] or "후보" in r[1]:
                continue
            n = float(r[4])
            code = r[2].split(" · ")[0]
            m = re.search(r"\(([^()]*)\)\s{0,8}$", code)
            refs = [x.strip() for x in re.split(r"[/,]", m.group(1) if m else code) if x.strip()]
            refs = refs if m or len(refs) > 1 else []
            base = code[:m.start()].strip() if m else code
            if (amb | held).intersection([code, base, *refs]):
                part.append(f"{code}(같은 부호의 칸이 서로 다르거나 손잡이 따로 표기, 확인)")
                continue
            if has(code) or has(base):
                continue
            hit = [c for c in refs if has(c)]
            if hit and len(hit) < len(refs):
                part.append(f"{code} {n:g}(손잡이가 이미 있거나 별도인 부호: {', '.join(hit)})")
                continue
            if hit:
                continue
            total += n
            codes.append(f"{code} {n:g}")
        except Exception as ex:
            _fails(log, "강화도어 손잡이", str(r[2] if len(r) > 2 else r), ex)
    rows = []
    if codes:
        rows.append(_row("강화도어 손잡이", int(total) if total == int(total) else total, "개",
                         f"{JARYO_HEAD}(근거: 손잡이 줄이 있는 견적 10곳 중 9곳이 강화도어와 같은 수) / 도면: 확정한 강화도어와 같은 수(손잡이 개수가 적혔거나 SET 에 손잡이가 든 문은 뺌): {_codes(codes)}"))
    if part:
        rows.append(_row("강화도어 손잡이 후보 (수량 비움: 손잡이 적용 범위 확인)", None, "개", f"확인: {_codes(part)}"))
    return rows


# ---------------------------------------------------------------- ⑧ 연동제어기·전원반
def control_rows(metal, items, R, log=print):
    """배연창 줄이 있으면 연동제어기·전원반은 수량을 비우고 참고값만(도면 표기 없음)."""
    if not sw(R, "철물한짝문", "연동제어기_참고_사용"):
        return []
    try:
        rows = [r for r in metal or [] if r[0] == "배연창" and str(r[1]).startswith("배연창")]
        if not rows:
            return []
        use = [r for r in rows if r[4]] or rows
        by_code = {it.code: it for it in items}
        floors, names = set(), []
        for r in use:
            code = str(r[2] or "").split(" · ")[0]
            if code:
                names.append(code)
            qbf = getattr(by_code.get(code), "qty_by_floor", None) or {}
            for k, v in qbf.items():
                try:
                    if str(k).strip().lower() not in ("계", "합계", "소계", "총계", "total") and float(v) > 0:
                        floors.add(k)
                except (TypeError, ValueError):
                    pass
        n = len(floors)
        src = "배연창 확정 줄" if any(r[4] for r in rows) else "배연창 후보 줄"
        why = "도면에 연동제어기·전원반 글이 없음(도면 표기 없음) → 수량을 비움. "
        out = [("배연창", "연동제어기 후보 (참고값만, 수량 비움)", f"참고값 {n if n else '없음'}(배연창이 있는 층 수)", "EA", None, "", None,
                why + f"참고값 = {src}의 부호가 있는 층 수(견적 6곳 중 4곳이 같은 수, 확신 낮음): " + ", ".join(names)),
               ("배연창", "전원반(수신반) 후보 (참고값만, 수량 비움)", "참고값 1(현장에 1)", "EA", None, "", None,
                why + "참고값 1(견적 6곳 중 5곳이 현장에 1개, 확신 낮음)")]
        others = " ".join(str(r[1]) for r in metal or [] if "참고값만" not in str(r[1]))
        return [x for x, rx in zip(out, (r"연동\s{0,8}제어", r"전원반|수신반")) if not re.search(rx, others)]
    except Exception as ex:
        _fails(log, "연동제어기", "참고 줄", ex)
        return []
