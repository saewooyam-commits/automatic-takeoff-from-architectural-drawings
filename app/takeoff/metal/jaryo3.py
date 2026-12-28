"""v44 3단계 자료 추정 기준: 강화도어(질문모음 10)와 철물 이름만 있는 한 짝 문(질문모음 14).

docs/자료추정_기준_2026-12-08.md 1-1, 검토 docs/검토_2026-12-08_자료추정기준.md(10·14 행), 주 세션 지시(2026-12-08)로 좁힌 범위.

3-가 강화도어: 플로어힌지와 유리 문짝이 같은 문에서 확인될 때만.
  - 플로어힌지: 일람표 철물 칸에 개수와 함께 적힌 것(derived 의 확정 철물) 또는 하드웨어 SET 에서 확정으로 센 FLOOR HINGE·FLOOR CLOSER
    (floor_metal._fhc 가 문 줄에 적은 r['fh_conf']). 수 = 그 문의 확정 플로어힌지 수.
  - 유리 문짝: 그 부호 일람표 글에 문의 유리(DOOR : …유리, 강화유리, 유리문)가 적혀 있을 것.
  - 이름은 도면에 '세이프도어'(SAFETY DOOR)라고 적힌 문만 세이프도어, 아니면 강화도어. 규격은 도면의 유리 두께만, 문짝 크기는 비움(표시).
  - 후보(수량 비움): 플로어힌지 개수 없음·양개문 1조(적용 단위 확인)·SET 후보, 자동문·미닫이 표기, 유리문 표기 없음, SET 문 줄의 부호 참조 없음.
  - 손잡이 줄은 내지 않는다. 같은 문의 유리가 파생물량 유리 줄에도 있으니 양쪽에 겹침 표시를 단다(유리 면적은 빼지 않는다).
    v47: 사용자 확정(2026-12-09) "강화도어는 유리에 포함안되고 유리는 유리창에만 쓰는거야" → 확정 줄의 문짝 유리는
    takeoff/tempered_glass.py 가 파생물량 유리·유리주위코킹에서 뺀다(가를 수 있을 때만, 아니면 표시). 겹침 표시 글은 그쪽에서 바꾼다.
3-나 이름만 있는 철물: 일람표 그림에서 한 짝 여닫이문으로 확인된 부호(takeoff.doorleaf)에만, 품목은 rules '품목'(기본 도어록)만,
  문마다 1개. 하드웨어 SET 로 센 문, 개수가 적힌 품목, 높이 '작은문_높이_mm' 미만(점검구형), 그림으로 문짝 수를 못 정한 문은 빼고 표시.
  v48: 도어체크도 같은 방식으로(높이는 '도어체크_최소높이_초과_mm' 초과만, 플로어힌지·오토힌지·스프링힌지·자동문·미닫이·행거 표기 문 제외).
  근거 docs/조사_v47_철물관행/조사_도어체크_부호별.md 6-1. rules '도어체크_사용' 이 false 면 v47 과 같음.
  v49: 두 짝 여닫이문(그림 확정, takeoff.doorleaf.figure_two_leaves) + 도어록 이름만 → 도어록 1 + 잠금 없는 손잡이 1(문마다).
  사용자 확인(2026-12-09) "보통 양개문은 한쪽은 잠금없는 손잡이를 쓰긴해", 검토 docs/검토_2026-12-09_양개문도어록.md.
  같은 칸에 손잡이 표기가 따로 있으면 그 표기 우선(둘째 줄 없음). 플로어힌지 표기 문은 뺌. rules '두짝문_도어록_사용' 이 false 면 v48 과 같음.
"""
import re
from collections import defaultdict

from .evidence import JARYO_HEAD, jaryo

FH_GROUP = "플로어힌지"
GLASS_DOOR_RE = re.compile(r"(?:DOOR|도어|문짝|(?<![가-힣])문\s*(?=[:：]))\s*[:：]?\s*[^/;,]{0,30}?(?:강화|유리|GLASS)|강화\s*유리|강화\s*도어|유리\s*문|GLASS\s*DOOR", re.I)   # '세이프도어' 이름만으로는 유리문으로 보지 않는다(유리 글이 있어야)
SAFE_RE = re.compile(r"세이프|SAFETY|SAFE\s*DOOR", re.I)
SIZE_UNKNOWN = "문짝 크기 미확인(일람표 그림에서 문짝 치수를 읽지 않음, 부호 전체 폭을 쓰지 않음)"      # v62: 큰 틀 문짝을 읽어 뺀 부호는 tempered_glass.fix_metal_rows 가 읽은 크기로 바꾼다
SLIDE_RE = re.compile(r"자동\s*문|자동\s*도어|AUTO(?:MATIC)?\s*(?:SLIDING\s*)?DOOR|미닫이|미서기|슬라이딩|SLIDING|행거\s*도어|HANGER\s*DOOR|접이\s*문|FOLDING", re.I)   # '자동폐쇄장치'(도어체크)는 아님
TH_RE = [re.compile(r"(?:DOOR|도어|문짝|(?<![가-힣])문\s*(?=[:：]))\s*[:：]?\s*(?:THK|T)?\.?\s*(\d{1,2}(?:\.\d)?)\s*(?:MM|T)?\s*(?:투명|반투명|불투명)?\s*강화", re.I),
         re.compile(r"(?:THK|T)\.?\s*(\d{1,2}(?:\.\d)?)\s*(?:MM)?\s*(?:투명|반투명|불투명)?\s*강화", re.I),
         re.compile(r"(\d{1,2}(?:\.\d)?)\s*(?:MM|T)\s*(?:투명|반투명|불투명)?\s*강화", re.I),
         re.compile(r"강화\s*(?:유리|도어)?\s*(\d{1,2}(?:\.\d)?)\s*(?:T|MM)", re.I)]
OVERLAP = "강화도어 유리와 유리 줄이 겹칠 수 있음 — 금액 합산 전 확인"


def _txt(it):
    return " ".join(x for x in (getattr(it, "name", ""), getattr(it, "glass", ""), getattr(it, "spec_text", ""), getattr(it, "frame", ""),
                                getattr(it, "hardware", ""), getattr(it, "hw_row", None) or "") if x)


# '상부 : THK8 강화유리 / 하부 : THK12 강화유리': 바닥에 닿는 문짝은 하부 쪽
LOW_RE = re.compile(r"상\s{0,3}부\s{0,3}[:：]?[^/\n]{0,30}?강화[^/\n]{0,10}/\s{0,3}하\s{0,3}부\s{0,3}[:：]?\s{0,3}([^/\n]{0,30}?강화[^/\n]{0,10})")


def _thick(it, low=False):
    t = _txt(it)
    m = LOW_RE.search(t) if low else None
    if m and any(rx.search(m.group(1)) for rx in TH_RE):
        t = m.group(1)
    for rx in TH_RE:
        m = rx.search(t)
        if m:
            return f"THK{m.group(1)}"
    return None


def _door_part(glass):
    """사양 행에서 괄호 글이 문인 조각만(glass_review.spec_roles 와 같은 나눔). 'THK12 강화유리(세이프도어)' 는 괄호 글까지."""
    from ..glass_review import spec_roles
    return " ".join(s for s in re.split(r"[,/]", glass or "") if spec_roles(s)["door"])


def tempered_rows(items, detail, hw_res, R, final_qty=None, out=None):
    """금속물량 줄 튜플 목록과 겹침 표시를 붙일 부호 집합. 반환 (rows, overlap_codes).
    out: dict 를 주면 v47 강화도어 유리 빼기(takeoff/tempered_glass.py)에 쓸 것을 채운다(반환값은 그대로) —
      out['confirmed'] = {부호: {'n': 확정 플로어힌지 문짝 수(전체), 'name': 강화도어/세이프도어, 'row': rows 안 위치}},
      out['multi'] = [(문 줄 이름, [부호…], 문짝 수, rows 안 위치)]  (한 문 줄이 여러 부호를 참조: 부호별 문짝 수를 못 나눔),
      out['candidates'] = {부호: 후보 이유}  (수량 비운 후보 줄의 부호)."""
    r = jaryo(R, "강화도어")
    if r is None:
        return [], set()
    if out is not None:
        out.update({"confirmed": {}, "multi": [], "candidates": {}})
    basis = r.get("근거") or "견적 748곳 중 556곳에서 강화·세이프도어 수 = 플로어힌지 수, 회귀 8곳 중 8곳"
    by_code = {it.code: it for it in items}
    dd = {d["부호"]: d for d in (detail or [])}
    rec = defaultdict(lambda: {"n": 0.0, "src": [], "why": []})
    # (가) 일람표 철물 칸: 개수가 적힌 플로어힌지
    for code, d in dd.items():
        if str(d.get("철물 출처", "")).startswith("하드웨어 SET"):
            continue                                  # 하드웨어 SET 로 센 문은 (나)에서
        ok = [x for x in d.get("_hw_ok") or [] if x["group"] == FH_GROUP]
        un = [x for x in d.get("_hw_unit") or [] if x["group"] == FH_GROUP]
        no = [x for x in d.get("_hw_nameonly") or [] if x["group"] == FH_GROUP]
        if not (ok or un or no):
            continue
        q = d.get("수량") or 0
        e = rec[code]
        if ok:
            per = sum(x["n"] for x in ok)
            e["n"] += per * q
            e["std"] = bool(d.get("_std_say"))
            e["src"].append(f"{d['_std_say']} × 창호 수량 {q:g}" if e["std"] else f"일람표 {d.get('_hw_kind', '철물 칸')} '" + ", ".join(f"{x['raw']} {x['n']:g}{x['unit']}" for x in ok) + f"' × 창호 수량 {q:g}")
        if un:
            # v58 (계획 7 G): 그림으로 한 짝이 확인된 문(glass_review 문짝 판독 1짝)에는 '양개문' 사유를 붙이지 않는다(derived 와 같은 글, 수량은 그대로)
            _ev = getattr(by_code.get(code), "glass_review", None)
            _one = bool(_ev is not None and getattr(_ev, "split", None) and _ev.split.get("leaves") == 1)
            e["why"].append(("폭 기준 문짝 2와 그림 판독(한 짝)이 다름 — '" if _one else "양개문에 '") + ", ".join(f"{x['raw']} {x['n']:g}{x['unit']}" for x in un) + "' — 문 전체당인지 짝당인지 확인(적용 단위 확인)")
        if no:
            e["why"].append("플로어힌지 개수 표기 없음('" + ", ".join(x["raw"] for x in no) + "')")
    # (나) 하드웨어 SET: 확정 문 줄의 FLOOR HINGE·FLOOR CLOSER
    for row in (hw_res or {}).get("rows") or []:
        v = row.get("fh_conf")
        if not v:
            continue
        refs = [c for c in (row.get("codes") or ([row.get("ref")] if row.get("ref") else [])) if c]
        door = f"{row.get('floor') or '?'} {row.get('no') or ''}".strip()
        if len(refs) > 1 and all(c in by_code for c in refs):
            # 한 문 줄이 여러 부호(큰 틀을 나눈 부호)를 참조: 모두 유리문이고 자동문·미닫이 표기가 없으면 그 문 줄의 플로어힌지 수로(부호별로 나누지 않음)
            bad = [c for c in refs if not GLASS_DOOR_RE.search(_txt(by_code[c])) or SLIDE_RE.search(_txt(by_code[c]))]
            if not bad:
                e = rec[("MULTI", f"{door} ({'/'.join(refs)})", refs[0])]
                e["refs"] = refs
                e["n"] += v
                e["src"].append(f"하드웨어 SET {row.get('set')} 문 {door} FLOOR 힌지 {v:g}(참조 부호 {'/'.join(refs)} 모두 일람표에 문 유리 표기)")
                continue
        if len(refs) != 1:
            e = rec[("SET", door)]
            e["n"] += v
            e["why"].append("하드웨어 SET 문 줄의 창호 부호 참조가 " + ("없음" if not refs else "여럿(" + "/".join(refs) + ")") + " — 유리문인지 일람표로 확인 못 함")
            e["src"].append(f"문 {door} SET {row.get('set')} FLOOR 힌지 {v:g}")
            continue
        e = rec[refs[0]]
        e["n"] += v
        e["src"].append(f"하드웨어 SET {row.get('set')} 문 {door} FLOOR 힌지 {v:g}")
    rows, overlap = [], set()
    for key, e in sorted(rec.items(), key=lambda kv: str(kv[0])):
        code = key if isinstance(key, str) else None
        it = by_code.get(code) if code else (by_code.get(key[2]) if key[0] == "MULTI" else None)
        why = list(e["why"])
        name = "강화도어"
        th = None
        hd = getattr(getattr(it, "glass_review", None), "hw_doors", None) if code else None      # v63: 철물을 문짝 수로 확정한 큰 틀(bigframe_doors.hardware_doors)
        sure = False                                      # 문짝마다의 유리 기호·범례·사양 행이 모두 강화유리
        if it is not None:
            t = _txt(it)
            ev = it.glass_review if hd else None
            # 문짝 유리를 그림에서 한 가지로 정한 부호는 사양 행의 문 조각과 그 범례 재료만 본다(고정창의 '세이프유리' 로 세이프도어라 하지 않는다)
            if SAFE_RE.search(_door_part(ev.glass) + " " + hd["mat"] if hd and hd["ok"] else t):
                name = "세이프도어"
            if hd:
                leaves = f"문짝 {hd['n']}짝" + (f" × 큰 틀 {hd['frames']:g}" if hd["frames"] > 1 else "")
                # 문짝 유리가 섞였거나 강화유리가 아니면 스위치와 상관없이 후보. 글(사양 글 300자)만 보는 앞 판정으로 확정하지 않는다
                if not hd["ok"]:
                    why.append(f"{leaves}의 유리를 한 가지로 못 정함({hd['say']})")
                elif not hd["tempered"]:
                    why.append(f"문짝 유리 재료가 강화유리가 아님({hd['say']})")
                elif hd["on"]:
                    sure = True
                elif not GLASS_DOOR_RE.search(t):
                    why.append(f"문짝 유리는 강화유리로 읽었으나({hd['say']}) 이 근거로 확정하는 설정('강화도어'.'큰틀문짝')이 꺼져 있음")
            elif not GLASS_DOOR_RE.search(t):
                why.append("일람표 글에 문 유리(DOOR : …유리, 강화유리, 유리문) 표기 없음 — 유리문인지 확인 못 함")
            sm = SLIDE_RE.search(t)                       # 사양 글까지 본다(N현장 SSD-4: 철물은 후로아힌지인데 사양 글은 '자동 미닫이문 (행거도어)')
            if sm:
                why.append(f"자동문·미닫이 표기('{sm.group(0)}') — 플로어힌지 여닫이 유리문으로 보지 않음")
            th = _thick(it, r.get("상하부_하부두께_사용"))
            if hd and (hd["on"] or not hd["tempered"]):   # 두께도 문짝에서 읽은 재료로(스위치를 끄면 앞 버전처럼 사양 글로). 섞였거나 강화유리가 아니면 사양 글의 두께를 문짝 두께로 적지 않는다
                th = next((f"THK{m.group(1)}" for rx in TH_RE for m in [rx.search(hd["mat"])] if m), None)
        elif code:
            why.append("하드웨어 SET 의 참조 부호가 창호일람표에 없음")
        if not e["n"] and not why:
            why.append("확정 플로어힌지 수 없음")
        spec = " · ".join(x for x in ((code or key[1]), (th or "유리 두께 미확인"), (hd or {}).get("sizes") or SIZE_UNKNOWN) if x)
        src = "; ".join(e["src"])
        if why or not e["n"]:
            if out is not None:
                for c_ in (e.get("refs") or ([code] if code else ([key[2]] if key[0] == "MULTI" else []))):
                    if c_ in by_code:
                        out["candidates"].setdefault(c_, "; ".join(why) or "확정 플로어힌지 수 없음")
            rows.append(("강화도어", f"{name} 후보 (수량 비움)", spec, "EA", None, "", None,
                         "; ".join(why) + (f" / 플로어힌지 근거: {src}" if src else "") + f" → 확인. 강화도어 = 플로어힌지 문짝(자료 추정, {basis})"))
            continue
        if out is not None:
            if e.get("refs"):
                out["multi"].append((key[1], list(e["refs"]), e["n"], len(rows)))
            else:
                out["confirmed"][code] = {"n": e["n"], "name": name, "row": len(rows)}
        overlap.update(e.get("refs") or [code])
        rows.append(("강화도어", name + ("(표준 문구: 그림의 문짝 수, 확인)" if e.get("std") else ""), spec, "EA", e["n"], "", None,
                     f"{JARYO_HEAD}(근거: {basis}) / 도면: 플로어힌지 {e['n']:g}개 = {src}; " + (f"{leaves} 유리: {hd['say']}" if sure else "같은 부호 일람표에 문 유리 표기"
                     + (f" '{th}'" if th else "")) + f" / {OVERLAP} / 손잡이 줄은 아직 내지 않음"))
    return rows, overlap


DC_GROUP = "도어클로저"      # derived.HW 의 묶음 이름(도어체크·도오체크·도어클로저·DOOR CLOSER·자동폐쇄장치)
# v48: 도어체크를 붙이지 않는 문의 표기(조사 docs/조사_v47_철물관행/조사_도어체크_부호별.md 6-1 ③: SET 현장의 플로어힌지·스프링힌지·오토힌지 한 짝 문은 모두 도어체크 0)
DC_EXCL_DEFAULT = (r"플로어\s*힌지|후로아\s*힌지|FLOOR\s*(?:HINGE|CLOSER)|오토\s*힌지|AUTO\s*HINGE|스프링\s*힌지|SPRING\s*HINGE"
                   r"|자동\s*문|자동\s*도어|AUTO(?:MATIC)?\s*(?:SLIDING\s*)?DOOR|미닫이|미서기|슬라이딩|SLIDING|행거|HANGER|접이\s*문|FOLDING")


def _dc_conf(r):
    """v48 도어체크(한 짝 문 1개) 설정. rules '자료추정'.'철물한짝문'.'도어체크_사용' 이 true 일 때만(없으면 꺼짐 = v47 과 같음)."""
    if not r.get("도어체크_사용"):
        return None
    return {"h": float(r.get("도어체크_최소높이_초과_mm") or 1800),
            "excl": re.compile(r.get("도어체크_제외_표기") or DC_EXCL_DEFAULT, re.I),
            "basis": r.get("도어체크_근거") or "개수가 적힌 도면 7벌의 한 짝 문 415개 모두 1, 과거 견적 관례",
            "label": r.get("도어체크_줄이름") or "도어체크"}


FH_TXT_RE = re.compile(r"플로어\s*힌지|후로아\s*힌지|FLOOR\s*(?:HINGE|CLOSERS?)", re.I)
# v49: 같은 부호 칸에 잠금 없는 손잡이 역할의 표기가 따로 있으면(더미 트림·푸시풀 등) 그 표기를 우선하고 둘째 줄을 내지 않는다
HANDLE_TXT_RE = re.compile(r"더미|DUMMY|푸시\s*풀|PUSH\s*(?:&|/|AND)?\s*PULL|PUSH\s*PLATE|당김\s*손잡이|레버\s*핸들|LEVER\s*HANDLE", re.I)
TWO_HEAD_DEFAULT = '자료 추정 기준(근거: 사용자 확인 2026-12-09 "보통 양개문은 한쪽은 잠금없는 손잡이", 하드웨어 SET 도면 3곳)'


def _two_conf(r):
    """v49 두 짝 문 도어록(도어록 1 + 잠금 없는 손잡이 1) 설정. rules '자료추정'.'철물한짝문'.'두짝문_도어록_사용' 이 true 일 때만
    (없으면 꺼짐 = v48 과 같음)."""
    if not r.get("두짝문_도어록_사용"):
        return None
    return {"head2": r.get("두짝문_손잡이_근거머리") or TWO_HEAD_DEFAULT,
            "basis1": r.get("두짝문_도어록_근거") or "견적의 도어록 줄 = 문 수(양개 있는 견적 ÷문 1.00), 하드웨어 SET 도면 3곳의 두 짝 문 잠기는 도어록 1",
            "label2": r.get("두짝문_손잡이_줄이름") or "잠금 없는 손잡이 (양개문 둘째 짝, 문마다 1개)"}


def nameonly_rows(items, detail, R, final_qty=None):
    """3-나: 이름만 있는 철물 → 한 짝 여닫이문(그림 확인)에 문마다 1개. 반환 금속물량 줄 튜플 목록.
    v48: 도어체크(묶음 '도어클로저')도 — 한 짝(그림 확정) + 높이 '도어체크_최소높이_초과_mm' 초과 + 같은 칸·사양 글에
    플로어힌지·오토힌지·스프링힌지·자동문·미닫이·행거 표기 없음 + SET 문 아님 + 개수가 적힌 도어체크 없음일 때만 문마다 1개.
    도어록의 높이 조건('작은문_높이_mm' 미만 제외)은 그대로."""
    r = jaryo(R, "철물한짝문")
    if r is None:
        return []
    from ..doorleaf import figure_leaves
    dc = _dc_conf(r)
    groups = set(r.get("품목") or ["도어록"])
    if dc:
        groups.discard(DC_GROUP)                                  # 도어체크는 아래 따로(두 번 세지 않음)
    excl = re.compile(r.get("제외_원문") or r"잠금\s*장치", re.I)
    min_h = float(r.get("작은문_높이_mm") or 1800)
    basis = r.get("근거") or "전체 견적 도어록 ÷ 문 중앙 1.00(두 절반 같음)"
    by_code = {it.code: it for it in items}
    ok_tot = defaultdict(lambda: {"n": 0.0, "codes": []})
    skip = defaultdict(list)
    dc_tot = {"n": 0.0, "codes": [], "raws": []}
    dc_skip = defaultdict(list)
    leaves_cache = {}
    two = _two_conf(r)
    two_dc = bool(dc and r.get("두짝문_도어체크_사용"))             # v67
    dc2 = {}                                                        # (두 짝 폭이 같은가) → 줄
    two_tot = defaultdict(lambda: {"n": 0.0, "codes": []})
    two_handle = {"n": 0.0, "codes": []}
    two_handle_skip = []
    two_cache = {}
    lock2, unskipped, held = [], [], []                                        # 상세에 남길 표시는 줄을 다 만든 뒤에 한꺼번에
    from .hw_v67 import ambiguous_codes
    amb = ambiguous_codes(items)

    def _leaves(code, it):
        if code not in leaves_cache:
            leaves_cache[code] = figure_leaves(it)
        return leaves_cache[code]

    def _two(code, it):
        if code not in two_cache:
            from ..doorleaf import figure_two_leaves
            two_cache[code] = figure_two_leaves(it)
        return two_cache[code]

    for code, d in sorted((detail and {x["부호"]: x for x in detail} or {}).items()):
        if str(d.get("철물 출처", "")).startswith("하드웨어 SET"):
            continue
        it = by_code.get(code)
        q = d.get("수량") or 0
        have = {x["group"] for x in (d.get("_hw_ok") or []) + (d.get("_hw_unit") or [])}
        if code in amb:
            if d.get("_hw_nameonly"):
                skip["같은 부호 일람표 칸이 여럿이고 크기·문짝 수가 다름"].append(code)
            continue
        named_handles = [x for x in d.get("_hw_nameonly") or [] if x["group"] == "손잡이"]
        if any(excl.search(x["raw"]) for x in named_handles):
            held.append(d)
        # (가) 도어록 등 '품목'(v44, 그대로)
        no = [x for x in d.get("_hw_nameonly") or [] if x["group"] in groups and not excl.search(x["raw"])]
        no = [x for x in no if x["group"] not in have]          # 같은 품목이 개수와 함께 적혀 있으면 그 값(그대로)
        if no and it is not None and q:
            if (it.height or 0) < min_h:
                skip[f"높이 {it.height} < {min_h:g}(점검구형 작은 문일 수 있음)"].append(code)
            elif SLIDE_RE.search(_txt(it)):
                skip["자동문·미닫이·접이 표기"].append(code)
            else:
                n, why = _leaves(code, it)
                if n != 1 and not two and any(x["group"] == "손잡이" for x in no) and _two(code, it)[0] == 2:
                    unskipped.append(d)
                if n != 1 and two:
                    # v49: 한 짝이 아니면 두 짝 여닫이(그림 확정)인지 본다. 도어록 이름만 있는 문, 플로어힌지 표기 없음일 때만
                    n2, why2 = _two(code, it)
                    locks = [x for x in no if x["group"] == "도어록"]
                    if n2 == 2 and locks:
                        fh = FH_TXT_RE.search(_txt(it))
                        groups_all = {x["group"] for x in (d.get("_hw_ok") or []) + (d.get("_hw_unit") or []) + (d.get("_hw_nameonly") or [])}
                        if fh or FH_GROUP in groups_all:
                            skip[f"두 짝 여닫이문(그림 확정)이나 플로어힌지 표기('{fh.group(0) if fh else FH_GROUP}') — 두 짝 문 도어록 규칙에서 뺌"].append(code)
                        else:
                            for x in locks:
                                k = (x["group"], x["raw"])
                                two_tot[k]["n"] += q
                                two_tot[k]["codes"].append(f"{code} {q:g}")
                            hm = HANDLE_TXT_RE.search(_txt(it))
                            if hm or "손잡이" in groups_all:
                                hraw = hm.group(0) if hm else ", ".join(x["raw"] for x in (d.get("_hw_ok") or []) + (d.get("_hw_unit") or []) + (d.get("_hw_nameonly") or []) if x["group"] == "손잡이")
                                held.append(d)
                                two_handle_skip.append(f"{code}('{hraw}')")
                            else:
                                two_handle["n"] += q
                                lock2.append(d)                # v67: 이 문의 손잡이는 여기서 셈(강화도어 손잡이에서 뺌)
                                two_handle["codes"].append(f"{code} {q:g}")
                            rest = [x for x in no if x["group"] != "도어록"]
                            if rest:
                                skip["두 짝 여닫이문(그림 확정): 도어록 밖 품목(" + ", ".join(x["raw"] for x in rest) + ")은 두 짝 규칙 없음"].append(code)
                        n = 2                                   # 처리함(아래 한 짝 분기로 가지 않음, (나) 도어체크는 계속 봄)
                    elif n2 == 2:
                        if any(x["group"] == "손잡이" for x in no):
                            unskipped.append(d)  # 이름만 손잡이, 일반 줄에서 세지 않은 강화도어만
                        skip["두 짝 여닫이문(그림 확정)이나 이름만 있는 품목이 도어록이 아님"].append(code)
                        n = 2
                    elif "나눔선" in why:
                        why = f"{why}; 두 짝 판정: {why2}"
                if n == 2:
                    pass
                elif n != 1:
                    skip[why].append(code)
                else:
                    for x in no:
                        k = (x["group"], x["raw"])
                        ok_tot[k]["n"] += q
                        ok_tot[k]["codes"].append(f"{code} {q:g}")
        # (나) v48 도어체크
        if not dc:
            continue
        dno = [x for x in d.get("_hw_nameonly") or [] if x["group"] == DC_GROUP]
        if not dno or DC_GROUP in have or it is None or not q:   # 개수가 적힌 도어체크가 있으면 그 값(두 번 세지 않음)
            continue
        if not (it.height or 0) > dc["h"]:
            dc_skip[f"높이 {it.height} ≤ {dc['h']:g}(점검문일 수 있음: 개수가 적힌 도면의 높이 1,800 한 짝 문은 모두 도어체크 없음)"].append(code)
            continue
        m = dc["excl"].search(_txt(it))
        if m:
            dc_skip[f"같은 칸·사양 글에 '{m.group(0)}' 표기(플로어힌지·오토힌지·스프링힌지·자동문·미닫이·행거 문)"].append(code)
            continue
        n, why = _leaves(code, it)
        if n != 1:
            if two_dc and _two(code, it)[0] == 2:                   # v67: 두 짝 폭이 같으면 문마다 2, 다르면 1
                from ..doorleaf import two_leaf_widths
                from .hw_v67 import CLOSER, _hw_text, named_segs
                try:
                    wd = two_leaf_widths(it)
                    wl, wr = wd if wd else (0, 0)
                    sure = wl > 0 and wr > 0 and abs(wl + wr - it.width) <= 0.05 * it.width     # 폭을 mm 로 읽었을 때만
                    said = named_segs(_hw_text(it), CLOSER)[1]
                except Exception:
                    sure, said = False, False
                if not sure or not said:
                    dc_skip["두 짝 문: " + ("두 짝 폭을 못 읽음" if not sure else "도어체크 글을 끝까지 못 읽음(제외·별도일 수 있음)")].append(code)
                    continue
                same = abs(wl - wr) <= max(20.0, 0.02 * (wl + wr))
                e = dc2.setdefault(same, {"n": 0.0, "codes": [], "raws": []})
                e["n"] += (2 if same else 1) * q
                e["codes"].append(f"{code}({wl:.0f}+{wr:.0f}) {q:g}")
                e["raws"] += [x["raw"] for x in dno if x["raw"] not in e["raws"]]
                continue
            if two and _two(code, it)[0] == 2:
                why = "두 짝 여닫이문(그림 확정: 양쪽 칸 열림 표시) — 두 짝 문 도어체크는 보류"
            dc_skip[why].append(code)
            continue
        dc_tot["n"] += q
        dc_tot["codes"].append(f"{code} {q:g}")
        for x in dno:
            if x["raw"] not in dc_tot["raws"]:
                dc_tot["raws"].append(x["raw"])
    rows = []
    more = two_dc or any(r.get(k) for k in ("피봇힌지_사용", "도어스톱_사용", "플러시볼트_사용"))   # v67: 다른 품목은 따로 줄이 있다
    for (g, raw), v in sorted(ok_tot.items()):
        rows.append(("철물 자료추정", f"{raw} (이름만 표기, 한 짝 문 1개)", "", "개", v["n"], "", None,
                     f"{JARYO_HEAD}(근거: {basis}) / 도면: 일람표 철물 칸에 '{raw}' 이름만(개수 없음), 일람표 그림에서 한 짝 여닫이문(열림 표시 1개, 나눔선 없음)인 부호에 "
                     f"문마다 1개: " + ", ".join(v["codes"]) + " / 하드웨어 일람표·SET 에 개수가 있는 문, 개수가 적힌 품목은 이 줄에 넣지 않음"))
    # v49: 두 짝 여닫이문(그림 확정) — 도어록 1 + 잠금 없는 손잡이 1
    for (g, raw), v in sorted(two_tot.items()):
        rows.append(("철물 자료추정", f"{raw} (이름만 표기, 두 짝 문 1개)", "", "개", v["n"], "", None,
                     f"{JARYO_HEAD}(근거: {two['basis1']}) / 도면: 일람표 철물 칸에 '{raw}' 이름만(개수 없음), 일람표 그림에서 두 짝 여닫이문(전 높이 세로 나눔선 1개, "
                     f"가로 나눔선 없음, 양쪽 칸에 열림 표시 각 1개)이고 높이 {min_h:g} 이상, 자동문·미닫이·접이·플로어힌지 표기 없는 부호에 문마다 1개: "
                     + ", ".join(v["codes"]) + " / 둘째 짝은 '잠금 없는 손잡이' 줄" + ("" if more else ". 플러시볼트·두 짝 문 도어체크·피봇힌지는 내지 않음")
                     + (" / 같은 칸에 손잡이 표기가 따로 있는 부호(그 표기 우선, 잠금 없는 손잡이 줄에 넣지 않음): " + ", ".join(two_handle_skip) if two_handle_skip else "")))
    if two and two_handle["codes"]:
        rows.append(("철물 자료추정", two["label2"], "", "개", two_handle["n"], "", None,
                     f"{two['head2']} / 도면: 위 두 짝 문 도어록 줄과 같은 부호(일람표 그림에서 두 짝 여닫이문, 철물 칸에 도어록 이름만)에 문마다 1개: "
                     + ", ".join(two_handle["codes"]) + " / 같은 칸에 더미 트림·푸시풀 등 손잡이 표기가 있는 부호는 넣지 않음 / 과거 견적 '도아록 [공정]' 과 대응 추정"))
    if skip:
        rows.append(("철물 자료추정", f"이름만 표기 철물 후보 (수량 비움: 한 짝 문으로 확인 못 함)", ", ".join(sorted(groups)), "개", None, "", None,
                     " / ".join(f"{k}: {', '.join(v[:12])}" + (" …" if len(v) > 12 else "") for k, v in skip.items())[:1500]
                     + (" → 확인. 다른 품목은 따로 줄" if more else " → 확인. 다른 품목(힌지·도어스톱 등)은 이름만 있으면 지금처럼 비움(도어체크는 따로 줄)" if dc
                        else " → 확인. 다른 품목(도어체크·힌지·도어스톱 등)은 이름만 있으면 지금처럼 비움")))
    if dc and dc_tot["codes"]:
        rows.append(("철물 자료추정", f"{dc['label']} (이름만 표기, 한 짝 문 1개)", "", "개", dc_tot["n"], "", None,
                     f"{JARYO_HEAD}(근거: {dc['basis']}) / 도면: 일람표 철물 칸에 도어체크 이름만(개수 없음, 원문 "
                     + "·".join(f"'{x}'" for x in dc_tot["raws"])
                     + f"), 일람표 그림에서 한 짝 여닫이문(열림 표시 1개, 나눔선 없음)이고 높이 {dc['h']:g} 초과, 같은 칸·사양 글에 플로어힌지·오토힌지·스프링힌지·자동문·미닫이·행거 표기가 없는 부호에 "
                     f"문마다 1개: " + ", ".join(dc_tot["codes"]) + " / 하드웨어 일람표·SET 로 센 문, 개수가 적힌 도어체크는 이 줄에 넣지 않음. 두 짝 문·못 정한 문은 비움"))
    for same, e in sorted(dc2.items(), reverse=True):               # v67 두 짝 문 도어체크
        head = ("두 짝 폭이 같은 문은 문짝마다 1 — 도면과 견적이 있는 5곳. 반례 2곳은 문마다 1개로도 풀림. 확신 중간" if same
                else "두 짝 폭이 다른 문(큰 짝+작은 짝)은 문마다 1 — 1곳, 견적 전체로는 반반. 확신 낮음")
        rows.append(("철물 자료추정", f"{dc['label']} (이름만 표기, {'같은 폭 두 짝 문 2개' if same else '폭 다른 두 짝 문 1개'})", "", "개", e["n"], "", None,
                     f"{JARYO_HEAD}(근거: {head}) / 도면: 일람표 철물 칸에 " + "·".join(f"'{x}'" for x in e["raws"])
                     + f" 이름만(개수 없음), 일람표 그림에서 두 짝 여닫이문이고 높이 {dc['h']:g} 초과(짝 폭, 문 수): " + ", ".join(e["codes"])))
    if dc and dc_skip:
        rows.append(("철물 자료추정", f"{dc['label']} 후보 (수량 비움: 이름만 표기, 한 짝 문 1개 조건을 못 맞춤)", "도어체크", "개", None, "", None,
                     " / ".join(f"{k}: {', '.join(v[:12])}" + (" …" if len(v) > 12 else "") for k, v in dc_skip.items())[:1500]
                     + (" → 확인" if two_dc else " → 확인. 두 짝 문 도어체크는 도면 값이 1·2·0 으로 갈려 비움(조사 v47-2 4절)")))
    for d in lock2:
        d["_lock2"] = True
    for d in held:
        d["_handle_held"] = True
    for d in unskipped:                                              # 이름만 손잡이를 여기서 세지 않은 문
        d["_handle_skipped"] = True
    return rows
