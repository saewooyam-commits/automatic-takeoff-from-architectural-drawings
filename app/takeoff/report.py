"""결과 엑셀: 창호물량 / 교차검증 / 견적비교 시트."""
import re
from collections import Counter, defaultdict

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import xlsx_text  # noqa: F401  (도면 글의 제어 글자를 셀에 쓸 때 거른다)
from .tags import floors_matching

THIN = Side(style="thin", color="999999")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD = PatternFill("solid", fgColor="DCE6F1")
OK = PatternFill("solid", fgColor="E2EFDA")
WARN = PatternFill("solid", fgColor="FFF2CC")
BAD = PatternFill("solid", fgColor="F8CBAD")
FONT = "맑은 고딕"


def _glass_cell(it):
    """창호물량 '유리/마감' 칸. v58 (계획 4번): 유리 범위 검산을 거친 부호는 자기 칸 '유리 및 마감' 행과 같은 판정을 적는다.
    검산하지 않은 부호는 v57 그대로."""
    ev = getattr(it, "glass_review", None)
    if ev is None or getattr(ev, "extent", None) is None:
        return it.glass or getattr(ev, "glass", "")
    g = ev.glass or it.glass or ""
    if not ev.extent.get("ok"):
        return f"{g} [면적 빈칸(유리 범위 미확인)]"
    if ev.glass_label and ev.glass_label.startswith("종류 확인"):
        return f"{g} [{ev.glass_label}]"
    return g


def _sheet(wb, title, headers, widths):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for c in ws[1]:
        c.fill, c.font, c.border = HEAD, Font(name=FONT, bold=True), BOX
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    return ws


def _style_rows(ws):
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.border = BOX
            c.font = Font(name=FONT, size=10)
            c.alignment = Alignment(vertical="center", wrap_text=isinstance(c.value, str) and len(c.value) > 20)


HEAD_MULTI_FLOOR_NOTE = True  # v36: 다층 연속창도 머리표 층과 평면도 층이 다르면 '층 표기 다름' 설명을 남긴다 (끄면 v35)
HEAD_CMP = True     # v35: 일람표 머리 층별 수량표(schedule2 HEAD_QTY_TABLE, it.head_qty)를 평면도 태그 수와 견줘 표시 (채택 수량은 안 바꿈)


def _floor_order(f):
    m = re.match(r"^B(\d+)$", f)
    if m:
        return (0, -int(m.group(1)))
    m = re.match(r"^(\d+)F$", f)
    if m:
        return (1, int(m.group(1)))
    return (2, f)


def head_compare(it, per, used_floors):
    """일람표 머리 층별표(it.head_qty)와 평면도 층별 태그 수 비교. 반환 None 또는 dict(diff, fl, memo).
    평면도 장이 없는 층(used_floors 밖)은 '?' 로 쓰고 다름으로 치지 않는다."""
    hq = getattr(it, "head_qty", None)
    if not hq:
        return None
    pf = Counter()
    for f, v in per.items():
        pf[f] += v
    floors = sorted({f for f, v in hq["floors"].items() if v} | {f for f, v in pf.items() if v}, key=_floor_order)
    parts, diff, unknown = [], [], []
    for f in floors:
        hv = hq["floors"].get(f)
        has_plan = (not used_floors) or (f in used_floors)
        pv = pf.get(f, 0)
        parts.append(f"{f}: {hv if hv is not None else '?'}/{pv if has_plan else '?'}")
        if not has_plan:
            unknown.append(f)
        elif hv is None or hv != pv:
            diff.append(f)
    tot_p = sum(pf.values())
    memo = f"일람표 머리 층별표 계 {hq['total']} / 평면도 태그 {tot_p} ({hq['where']})"
    if unknown:
        memo += f"; 평면도 장이 없는 층 {', '.join(unknown)} 은 비교 못 함"
    return {"diff": bool(diff) or hq["total"] != tot_p and not unknown, "fl": "  ".join(parts), "memo": memo, "floors": diff}


def _is_multi(it, st=""):
    basis = getattr(it, "qty_basis", "") or ""
    return "다층 연속" in basis or "여러 층에 걸친" in basis or st == "다층 연속"


def head_mismatch(it, per, used_floors):
    """교차검증과 같은 기준으로 '일람표 머리 층별표 ≠ 평면도(또는 다층 연속창의 채택 수량)' 인지."""
    hc = head_compare(it, per, used_floors)
    if not hc:
        return False
    tot = it.head_qty["total"]
    if _is_multi(it):
        return it.qty is None or it.qty != tot
    sq = getattr(it, "sched_qty", None)
    return hc["diff"] or (sq is not None and sq != tot)


def cross_check(items, plan_counts, plan_notes):
    """일람표 계 vs 평면도 태그 수. 반환: code -> (plan_total, status, memo)."""
    out = _cross_check(items, plan_counts, plan_notes)
    if not HEAD_CMP:
        return out
    used = set(getattr(plan_counts, "used_floors", []) or [])
    for it in items:
        per = plan_counts.get(it.code, Counter())
        hc = head_compare(it, per, used)
        iss = getattr(it, "head_qty_issue", None)
        if hc is None and not iss:
            continue
        tot, st, memo = out[it.code]
        if hc is None:
            out[it.code] = (tot, st, "; ".join(x for x in (memo, f"일람표 층별 수량표 판독 확인: {iss}") if x))
            continue
        sq = getattr(it, "sched_qty", None)
        multi = _is_multi(it, st)
        notes = [hc["memo"]]
        if sq is not None and sq != getattr(it, "head_qty")["total"]:
            notes.append(f"일람표 개소 글 {sq:g} 와 머리 층별표 계 {it.head_qty['total']} 가 다름 — 둘 다 일람표, 확인")
        if memo == "일람표에 수량 표기 없음":
            memo = ""                         # 머리 층별표가 있으므로 이 말은 맞지 않다
        if multi:
            # 다층 연속창: 층마다 반복 찍힌 태그 수는 창 개수가 아니다 → 층별로 견주지 않고 계만 채택 수량과 견줌
            q = it.qty
            same = q is not None and q == it.head_qty["total"]
            if HEAD_MULTI_FLOOR_NOTE and hc["floors"]:
                # v36 (검토자 B): 계는 맞아도 머리표가 적은 층과 평면도에 부호가 찍힌 층이 다르면 설명으로 남긴다(수량 불일치로 치지 않음)
                hf = [f for f, v in sorted(it.head_qty["floors"].items(), key=lambda x: _floor_order(x[0])) if v]
                pf_ = [f for f, v in sorted(per.items(), key=lambda x: _floor_order(x[0])) if v]
                notes.append(f"층 표기 다름: 일람표 머리표 {'·'.join(hf) or '없음'} / 평면도 부호 {'·'.join(pf_) or '없음'}"
                             " (다층 연속창의 계는 견줌, 층 표기는 사람이 확인)")
            out[it.code] = (tot, st if same else "불일치",
                            "; ".join(x for x in (memo, notes[0] + f"; 다층 연속창이라 층별 태그 수는 견주지 않음, 채택 {q if q is not None else '없음'}"
                                                  + (" = 머리 층별표 계" if same else " ≠ 머리 층별표 계 → 확인")) + tuple(notes[1:]) if x))
            continue
        if hc["diff"] or len(notes) > 1:
            new_st = "불일치"
            extra = []
            if tot == 0:
                extra.append("평면도에 부호 없음")
            if hc["floors"]:
                extra.append("층별 다름: " + ", ".join(hc["floors"]))
            out[it.code] = (tot, new_st, "; ".join(notes + extra))
        else:
            out[it.code] = (tot, "일치", notes[0])
    # 같은 층에서 기준 부호가 일람표보다 많고 접미 부호(SSD-1 / SSD-1A)가 같은 수만큼 적으면 그 자리를 함께 확인하게 한다
    by = {it.code: it for it in items if getattr(it, "head_qty", None)}
    for it in list(by.values()):
        m = re.match(r"^(.*-\d+)[A-Za-z]$", it.code)
        if not m or m.group(1) not in by:
            continue
        base, sib = by[m.group(1)], it
        pb, ps = plan_counts.get(base.code, Counter()), plan_counts.get(sib.code, Counter())
        for f in sorted(set(base.head_qty["floors"]) | set(sib.head_qty["floors"]), key=_floor_order):
            if used and f not in used:
                continue
            k1 = pb.get(f, 0) - (base.head_qty["floors"].get(f) or 0)
            k2 = (sib.head_qty["floors"].get(f) or 0) - ps.get(f, 0)
            if k1 > 0 and k1 == k2:
                loc = getattr(sib, "head_loc", "") or "(위치 글 없음)"
                msg = (f"확인 위치: {f} 평면도의 {base.code} 자리 {k1}곳이 일람표의 {sib.code}(위치 '{loc}') 일 수 있음 — "
                       f"{f} {base.code} 일람표 {base.head_qty['floors'].get(f) or 0}/평면도 {pb.get(f, 0)}, {sib.code} 일람표 {sib.head_qty['floors'].get(f) or 0}/평면도 {ps.get(f, 0)}. 그 자리 부호 확인")
                for x in (base, sib):
                    t_, s_, m_ = out[x.code]
                    out[x.code] = (t_, s_, "; ".join(y for y in (m_, msg) if y))
    return out


# v65: 문 번호 목록(한 줄 = 문 하나)의 문은 평면도에서 세지 않은 것이지 평면도에 없는 것이 아니다(R현장두 판은 창호평면도에 번호가 있다)
DL_STATUS = "평면도에서 세지 않음"
DL_MEMO = "문 번호 목록의 층 범위·비고로 계산한 수량(평면도 번호는 여기서 세지 않음)"
# '문 일람표의 줄 수로 낸 수량' 은 견적서 초안(estimate_out.WIN_RULES)이 수량을 보류하는 근거로 찾는 글이다. 빼면 초안에 수량이 실린다
DL_VERIFY = "검산 못 함: 문 일람표의 줄 수로 낸 수량에 층 범위와 비고의 개소를 곱한 것(평면도 번호는 여기서 세지 않음)"


SIZE_VERIFY = "검산 못 함: 단위세대 평면도에서 센 부호라 층 평면도와 맞춰 보지 않음"


def _cross_check(items, plan_counts, plan_notes):
    out = {}
    size_q = (getattr(plan_counts, "size_units", None) or {}).get("qty", {})      # v68 크기부호: 층 평면도가 아니라 단위세대 평면도에서 셈
    for it in items:
        per = plan_counts.get(it.code, Counter())
        tot = sum(per.values())
        if it.code in size_q and not tot:
            n = size_q[it.code][0]
            out[it.code] = ((n, "세대 평면도", "단위세대 평면도 부호 × 세대수") if n is not None
                            else (0, "확인", "단위세대 평면도에 부호가 있으나 수량을 정하지 못함"))
            continue
        floors_with_tag = len([f for f, v in per.items() if v])
        sq = getattr(it, "sched_qty", it.qty)            # 일람표 원래 수량 (최종 채택값이 아니라)
        if sq is not None and getattr(it, "sched_qty_cmp_only", False):
            # v46 (3): 라벨 옆 맨숫자로 읽은 일람표 개수는 비교 전용(채택하지 않음)
            if tot == sq:
                out[it.code] = (tot, "일치", "일람표 수량 칸(단위 없는 숫자)과 같음")
            elif tot == 0:
                out[it.code] = (tot, "평면도 미표기", f"평면도에 부호 없음 — 일람표 수량 칸 {sq:g} 는 비교 전용(채택 안 함)")
            else:
                out[it.code] = (tot, "불일치", f"층별 수량 확인 필요 (일람표 수량 칸 {sq:g} 는 비교 전용, 수량은 평면도 기준)")
            continue
        if sq is None and tot:
            # 일람표에 수량을 안 적는 도면이 많다 → 평면도 집계가 정상 경로. '확인'은 정말 볼 것에만 쓴다
            out[it.code] = (tot, "평면도 집계", "일람표에 수량 표기 없음")
        elif sq is None:
            out[it.code] = (tot, "확인", "일람표·평면도 어디에도 수량 없음")
        elif tot == 0 and getattr(it, "layout", "") == "doorlist":
            out[it.code] = (None, DL_STATUS, DL_MEMO)          # 센 수가 없으므로 0 이 아니라 빈칸
        elif tot == sq:
            out[it.code] = (tot, "일치", "")
        elif tot == 0 and getattr(it, "struck_out", False) and it.qty is None:
            # v67 (a7): X표로 지운 일람표 칸 — 일람표 개수를 채택하지 않았다
            out[it.code] = (tot, "일람표에서 지워진 부호", f"평면도에 부호 없음, 일람표 칸에 X표 — 일람표 개수 {sq:g} 는 채택 안 함")
        elif tot == 0:
            # a11: 그림 수가 일람표와 같더라도 실제 채택한 근거를 쓴다. 초안에서 찾는 문구 뒤에 주석을 둔다.
            pw = (getattr(plan_counts, "planwin", None) or {}).get(it.code)
            note = f" (도면 주석: {plan_notes[0]})" if plan_notes else ""
            if pw and pw.get("qty") and it.qty == pw["qty"]:
                memo = "평면도에 부호 없음 → 층 평면도 창 그림 수 채택" + note
            else:
                memo = "평면도에 부호 없음" + note + " → 일람표 수량 채택"
            out[it.code] = (tot, "평면도 미표기", memo)
        elif tot > sq and floors_with_tag > 1 and \
                ((it.type in ("ACW", "CW", "SCW") and (it.height or 3000) >= 3000) or max(it.width or 0, it.height or 0) >= 10000):
            out[it.code] = (tot, "다층 연속", f"여러 층 평면에 반복 표기({floors_with_tag}개 층) - 한 덩어리 커튼월로 판단, 일람표 수량 채택")
        else:
            out[it.code] = (tot, "불일치", "층별 수량 확인 필요")
    return out


def _size_eq(it, e, tol=60):
    if not e.size_mm or not it.width or not it.height:
        return None
    ew, eh = e.size_mm
    return (abs(ew - it.width) <= tol and abs(eh - it.height) <= tol) or \
           (abs(eh - it.width) <= tol and abs(ew - it.height) <= tol)


def match_estimate(items, est):
    """부호 → 견적 항목.
    1차: 부호가 같고 크기도 맞음(또는 견적에 크기 없음)
    2차: 같은 종류 안에서 크기가 맞는 다른 번호('번호 어긋남') — 수량까지 같거나 같은 부호가 견적에 없을 때만
    3차: 부호만 같음 (크기 불일치 그대로 표시)
    끝으로 견적의 접미 글자 부호(FSD-1A)를 합쳐 도면 수량과 같으면 합산."""
    by_code = {}
    for e in est:
        if e.code and e.code not in by_code:
            by_code[e.code] = e
    from .schedule import code_variants
    matched, used = {}, set()
    for it in items:
        for v in code_variants(it.code):
            e = by_code.get(v)
            if e and id(e) not in used and _size_eq(it, e) in (True, None):
                matched[it.code] = (e, "부호" if v == it.code else f"부호 (표기 차이: 견적 {v})")
                used.add(id(e))
                break
    # 2차: 번호 어긋남 — 같은 종류(PD↔PD) 안에서 크기가 맞는 다른 번호. (견적서 개정으로 번호가 밀린 현장: E현장·G현장)
    #   남의 짝을 빼앗지 않도록: 수량까지 같거나, 이 부호와 같은 부호가 견적에 아예 없을 때만.
    #   (종류가 다른 것끼리는 안 붙인다: L현장 PD-1↔ASD-2. 크기만 같고 같은 부호가 견적에 있으면 3차로: O현장 AW-4↔AW-2)
    def _typ(code):
        m = re.match(r"^(?:.*·)?([A-Z]+)", code or "")
        return m.group(1) if m else ""
    def _own(it):
        return next((by_code[v] for v in code_variants(it.code) if v in by_code and id(by_code[v]) not in used), None)
    pool = [e for e in est if e.code and id(e) not in used]
    for it in items:
        if it.code in matched or not it.width:
            continue
        cands = [e for e in pool if id(e) not in used and _typ(e.code) == _typ(it.code) and _size_eq(it, e)]
        exact = [e for e in cands if e.qty == it.qty]
        pick = exact or ([] if _own(it) is not None else cands)
        if pick:
            e = pick[0]
            how = f"번호 어긋남: 견적 {e.code} ↔ 도면 {it.code} (크기{'·수량' if exact else ''} 일치)"
            matched[it.code] = (e, how)
            used.add(id(e))
    # 3차: 같은 부호인데 크기가 다름
    for it in items:
        if it.code in matched:
            continue
        for v in code_variants(it.code):
            e = by_code.get(v)
            if e and id(e) not in used:
                matched[it.code] = (e, "부호 (크기 다름)")
                used.add(id(e))
                break
    # 견적이 한 부호를 접미 글자로 나눠 적은 경우(FSD-1 64 + FSD-1A 58 = 도면 FSD-1 122): 합이 도면 수량과 같으면 합쳐서 비교
    import copy
    have = {it.code for it in items}
    for it in items:
        if it.code not in matched or it.qty is None:
            continue
        e, how = matched[it.code]
        if e.qty is None or e.qty == it.qty:
            continue
        subs = [x for x in est if x.code and id(x) not in used and x.code not in have
                and re.fullmatch(re.escape(e.code) + r"-?[A-Z]", x.code) and x.qty]
        if subs and e.qty + sum(x.qty for x in subs) == it.qty:
            m = copy.copy(e)
            m.qty = e.qty + sum(x.qty for x in subs)
            matched[it.code] = (m, how + f" + 견적 {', '.join(x.code for x in subs)} 합산({e.qty:g}+{'+'.join(f'{x.qty:g}' for x in subs)})")
            for x in subs:
                used.add(id(x))
    leftovers = [e for e in est if e.code and id(e) not in used]
    return matched, leftovers


def size_status(it, e):
    if not e.size_mm or not it.width or not it.height:
        return "확인", ""
    ew, eh = e.size_mm
    tol = 60
    if abs(ew - it.width) <= tol and abs(eh - it.height) <= tol:
        return "일치", ""
    if abs(eh - it.width) <= tol and abs(ew - it.height) <= tol:
        return "일치", "견적서는 H×W 순서로 표기"
    return "차이", f"도면 {it.width}×{it.height} / 견적 {ew}×{eh}"


# v39: 창·커튼월의 입면도 검산 칸은 무엇을 셌는지를 앞에 쓴다(조사 docs/조사_v39_2026-12-01/조사_입면도검산_확정표시.md,
# 검토 docs/검토_2026-12-01_입면도검산표시.md).
#  입면도 모양 찾기는 일람표 그림과 같은 크기·모양인 곳(후보)이 입면도에 몇 곳 있는지만 센다. 입면도에 부호 글자가 없는 현장이 많아
#  후보가 그 부호·그 층·그 자리의 창인지는 대조하지 않는다 → 창·커튼월에는 '확정' 을 쓰지 않는다.
#  두 수(후보 N곳 / 채택 M개)는 어느 경우에도 남긴다. 판단 재료는 elevmatch.match_elevations 가 붙이는 it.elev_profile.
ELEV_NOTE = "※ 채택 근거의 '입면도 후보 N곳'은 일람표 그림과 모양이 같은 곳을 입면도에서 센 수입니다. 부호·층·자리는 대조하지 않았습니다."
_ELEV_ADOPTED = re.compile(r"^입면도 모양 일치 \d+개 \(평면도에 부호 없음|입면도 \d+개 채택")


def _elev_why(pf):
    """구별 못 하는 이유(짝이면 상대 부호를 적는다)."""
    if pf.get("simple"):
        return "구별에 쓸 안쪽 선을 찾지 못함"
    tw = pf.get("twins") or {}
    if tw:
        lr = sorted(c for c, k in tw.items() if k == "좌우")
        same = sorted(c for c, k in tw.items() if k != "좌우")
        parts = []
        if lr:
            parts.append(f"{'·'.join(lr[:4])} 와 좌우 모양을 구별하기 어려움")
        if same:
            parts.append(f"{'·'.join(same[:4])} 와 모양을 구별하기 어려움")
        return ", ".join(parts)
    if pf.get("tied"):
        return f"입면도의 같은 자리에서 {'·'.join(pf['tied'][:4])} 와 구별하기 어려움"
    return "구별하기 어려움"


def _elev_verify(it, e_n, basis):
    """창·커튼월(형판 있음)의 검산 칸 문구. 두 수(입면도 후보 / 채택)는 항상 남긴다.
    v40: 열림 표시 때문에 후보에서 뺀 자리가 있는 줄에만 뒤에 '(일람표에는 없던 열림 표시가 있어 후보에서 N곳 제외)'."""
    t = _elev_verify_text(it, e_n, basis)
    pf = getattr(it, "elev_profile", None)
    if not isinstance(pf, dict):
        return t
    # v40 ①: 폭·칸 나눔이 비슷하고 높이만 조금 다른 부호가 있고 후보 수가 채택 수와 다를 때(입면도 높이가 일람표와 다르면 이름이 바뀌어 붙을 수 있음)
    near = pf.get("near_h") or []
    if near and it.qty is not None and e_n != it.qty:
        t += f" ({'·'.join(near[:3])} 과 폭·칸 나눔이 비슷해 높이 확인 필요)"
    ins = pf.get("inset") or {}
    if ins.get("found"):
        # found = 창틀 크기(안쪽 상자) 형판으로 찾은 자리 수. 원래 형판으로 찾은 자리와 섞여 있으면 그 수만 적는다
        t += f" (각 변에서 {ins['d']:.0f}mm 안쪽의 창틀 크기로 찾은 후보 {ins['found']}곳)"
    nd = len(pf.get("open_dropped") or ())
    return f"{t} (일람표에는 없던 열림 표시가 있어 후보에서 {nd}곳 제외)" if nd else t


def _elev_verify_text(it, e_n, basis):
    q = it.qty
    pf = getattr(it, "elev_profile", None)
    unk = list((pf or {}).get("unchecked") or [])
    cand = f"{'검사한 도곽에서 ' if unk else ''}입면도 후보 {e_n}곳"
    qt = f"채택 {q:g}개" if q is not None else "채택 수량 없음"
    skip = (f" (모양 비교를 못 한 입면도 도곽 {', '.join(str(x) for x in unk[:6])}{' …' if len(unk) > 6 else ''})" if unk else "")
    pair = f"{cand} / {qt}{skip}"
    if q is not None and _ELEV_ADOPTED.search(basis or ""):
        # 수량 자체를 입면도 후보 수로 정한 줄(pipeline_dxf: 평면도에 부호가 없어 입면도 수, 다층 연속창의 입면도 수 채택) → 두 수가 같아도 검산이 아니다
        return f"입면도 후보 수로 채택함 · 별도 검산 없음 | {pair}"
    if not isinstance(pf, dict) or pf.get("status") != "판정함" or "distinct" not in pf:
        return f"형판 구별 여부 미확인 | {pair}"
    if not pf["distinct"]:
        return f"부호별 검산 못 함 — {_elev_why(pf)} | {pair}"
    if q is not None and e_n != q:
        return f"사람이 볼 것: {cand} ≠ {qt} (부호·층·자리 미확인){skip}"
    return f"{pair} (부호·층·자리 미확인)"


def _places_memo(items, meta):
    """문일람표의 개소와 창호평면도의 그 번호 수가 다른 문 줄(철물 쪽이 견준 것) → {id(줄): [메모]}. 창호물량 시트에만 적는다(수량과 다른 판정은 그대로).
    장·번호·크기·층(층 글 + 실명)이 다 맞고 철물 줄과 창호 줄이 1:1 일 때만 적는다. 견적서 초안이 '확인 필요' 를 보고 수량을 비우므로 '확인' 이라고만 적는다."""
    sq = lambda t: re.sub(r"\s", "", t or "")

    def key(no):
        no = re.sub(r"[\s\-]", "", no or "").upper()
        return "D" + no if no.isdigit() else no
    doors = [it for it in items if getattr(it, "layout", "") == "doorlist" and getattr(it, "region_sheet", None) is not None]
    pairs = []
    for r in (meta.get("_hw_set") or {}).get("rows") or ():
        f = r.get("frame")
        got = [it for it in doors if f is not None and (it.region_sheet.source, it.region_sheet.index) == (f.source, f.index)
               and key(it.code) == key(r.get("no")) and (it.width, it.height) == (r.get("w"), r.get("h"))
               and r.get("floor") and sq(it.location) == sq(r["floor"]) + sq(r.get("room"))]
        pairs.append((r, got))
    used = Counter(id(it) for _, got in pairs for it in got)
    out = {}
    for r, got in pairs:
        m = re.match(r"목록 (\d+) / 평면도 (\d+)\(", r.get("places_cmp") or "")
        if m and m.group(1) != m.group(2) and len(r.get("fls") or ()) == 1 and len(got) == 1 and used[id(got[0])] == 1:
            out[id(got[0])] = [f"문일람표 {m.group(1)}개소 / 창호평면도에 이 번호 {m.group(2)}개 — 확인"]
    return out


def write_report(path, items, plan_counts, plan_notes, est, meta, derived=None, metal=None):
    wb = Workbook()
    wb.remove(wb.active)
    dup = meta.get("_dup_doors") or {}            # v65 나: 창호 부호와 두 번 든 문 번호 줄의 대조(dup_doors 가 만든 것만 적는다)
    void = dup.get("void") or {}                  # 비운 문 번호 줄 → 메모

    # 1. 창호물량
    floors = []
    for it in items:
        for k in it.qty_by_floor:
            if k != "계" and k not in floors:
                floors.append(k)
    if all(re.match(r"^(\S+ )?(B\d+|PIT|\d+F|RF|PH|ATTIC)$", f) for f in floors):
        from .tags import floor_sort_key
        floors.sort(key=floor_sort_key)       # 평면도 집계로 채운 층 이름은 지하→지상→지붕 순서로
    pieces_on = meta.get("_pieces") is not None        # v44 2단계: rules '자료추정'.'조각규격' 이 켜져 있을 때만 '조각 규격' 칸(맨 끝)
    ws = _sheet(wb, "창호물량",
                ["부호", "명칭", "위치", "W(mm)", "H(mm)", "면적(㎡/개)"] + floors +
                ["수량(계)", "총면적(㎡)", "둘레(m/개)", "프레임", "유리/마감", "부속철물", "근거도면", "메모"] + (["조각 규격"] if pieces_on else []),
                [9, 24, 20, 8, 8, 9] + [6] * len(floors) + [8, 10, 9, 36, 40, 26, 16, 36] + ([30] if pieces_on else []))
    places = _places_memo(items, meta)
    for it in items:
        per = ((getattr(it, "caulk_w", None) or it.width) + it.height) * 2 / 1000 if it.width and it.height else None
        if per and getattr(it, "caulk_per", None):       # v67(갈래 d): 조각 둘레로 낸 창(derived.piece_caulk)
            per = it.caulk_per["per"]
        pc = getattr(it, "pieces", None) if pieces_on else None
        area = it.area_m2
        if pc and pc.get("area_on"):
            area = pc["area"]                  # 면적은 조각 합(빈 구간 제외, 산출기준 3절). W·H·둘레는 그대로
        elif getattr(it, "shape_hold", None):  # 크기를 바로잡아 조각 모양을 잃은 창(dupsize): 바깥 네모로 내지 않는다
            area = None
        if pieces_on and getattr(it, "piece_hold", None):
            area = None                        # v68 n14: 조각이 지금 폭과 안 맞음 → 외곽 네모로 대신하지 않고 비움
        nd = 4 if pc and pc.get("area_on") else 3
        ws.append([it.code, it.name, it.location, it.width, it.height,
                   round(area, nd) if area else None] +
                  [it.qty_by_floor.get(f) for f in floors] +
                  [it.qty, round(area * it.qty, nd) if area and it.qty else None,
                   round(per, 2) if per else None,
                   it.frame, _glass_cell(it),
                   it.hardware, it.sheet, "; ".join(it.notes + places.get(id(it), []))] + ([pc["spec"] if pc else None] if pieces_on else []))
    _style_rows(ws)
    n = ws.max_row
    ws.append(["합계"] + [None] * (5 + len(floors)) +
              [f"=SUM({get_column_letter(7 + len(floors))}2:{get_column_letter(7 + len(floors))}{n})",
               f"=SUM({get_column_letter(8 + len(floors))}2:{get_column_letter(8 + len(floors))}{n})"])
    for c in ws[ws.max_row]:
        c.font = Font(name=FONT, bold=True)

    # 2. 교차검증
    size_q = (getattr(plan_counts, "size_units", None) or {}).get("qty", {})      # v68 크기부호
    cc = cross_check(items, plan_counts, plan_notes)
    elev = getattr(plan_counts, "elev", None)
    hits = getattr(plan_counts, "elev_hits", {}) or {}
    tpls = getattr(plan_counts, "elev_templates", set())
    ws = _sheet(wb, "교차검증(일람표-평면도)",
                ["부호", "일람표 계", "평면도 태그 수", "판정", "채택 수량", "채택 근거", "층별 (일람표/평면도)", "메모", "검산"] +
                (["입면도 모양일치 수(참고)", "입면도 위치(도곽:x,y)"] if elev is not None else []),
                [9, 10, 12, 12, 10, 40, 46, 60, 44] + ([14, 40] if elev is not None else []))
    alt = getattr(plan_counts, "alt", None) or {}
    verify = {}
    for it in items:
        tot, st, memo = cc[it.code]
        per = plan_counts.get(it.code, Counter())
        fl = []
        for lab, q in it.qty_by_floor.items():
            if lab == "계":
                continue
            pc = sum(v for f, v in per.items() if floors_matching(lab, f))
            if q or pc:
                fl.append(f"{lab}: {q:g}/{pc}" if q is not None else f"{lab}: ?/{pc}")
        # 검산: 문은 두 번째 집계(제목이 다른 평면도 장을 모두 더함)와, 창·커튼월은 입면도에서 센 값과 견준다. 근거가 있을 때만 '확정'.
        # v39: 창·커튼월의 입면도 결과는 '확정' 없이 '입면도 후보 N곳 / 채택 M개' (_elev_verify). 문의 '확정: 두 번째 집계도' 는 그대로.
        is_door = bool(re.search(r"D$|DOOR|^D", it.type or "")) or getattr(it, "layout", "") == "doorlist"
        if getattr(it, "layout", "") == "doorlist":
            vf = DL_VERIFY
        elif is_door and it.code in (getattr(plan_counts, "p3_moved", None) or {}):
            vf = f"사람이 볼 것: {plan_counts.p3_moved[it.code]} — 두 번째 집계(평면도 글) {alt.get(it.code, 0)}"
        elif is_door:
            a2 = alt.get(it.code)
            vf = (SIZE_VERIFY if it.code in size_q and not tot else
                  "검산 못 함: 평면도에 부호 없음" if not a2 and not tot else
                  f"확정: 두 번째 집계도 {a2}" if a2 == it.qty else f"사람이 볼 것: 두 번째 집계 {a2} ≠ 채택 {it.qty:g}" if it.qty is not None else "")
        elif it.code in size_q and not tot:
            vf = SIZE_VERIFY
        else:
            if it.code not in tpls:
                vf = "검산 못 함: 입면도에서 이 창 모양을 찾을 형판 없음"
            else:
                vf = _elev_verify(it, len(hits.get(it.code, [])), getattr(it, "qty_basis", ""))
        verify[it.code] = vf
        sq_show = getattr(it, "sched_qty", it.qty)
        if HEAD_CMP and getattr(it, "head_qty", None):
            # v35: 머리 층별표는 비교 전용. '일람표 계'·'층별 (일람표/평면도)' 칸만 그 값으로 (run.py 가 평면도 값으로 채운 qty_by_floor 를 일람표 값처럼 쓰지 않음)
            if sq_show is None:
                sq_show = it.head_qty["total"]
            hc = head_compare(it, per, set(getattr(plan_counts, "used_floors", []) or []))
            fl = [hc["fl"]] if hc else fl
        row = [it.code, sq_show, tot, st, it.qty, getattr(it, "qty_basis", ""), "  ".join(fl), memo, vf]
        if elev is not None:
            hs = hits.get(it.code, [])
            row += [len(hs) if it.code in tpls else "형판 없음",
                    ", ".join(f"{h[0]}:({h[2]:.0f},{h[3]:.0f})" for h in hs[:12])]
        if it.code in void:
            row[3], row[7], row[8] = "중복 제외", void[it.code], "문번호_대조 시트"
        ws.append(row)
        ws.cell(ws.max_row, 4).fill = {"일치": OK, "불일치": BAD}.get(st, WARN)
    _style_rows(ws)
    # v39: 검산 칸 머리에 메모로, 시트 끝에 안내 줄로 한 번 밝힌다(머리글 글자는 그대로 둔다: 다른 코드가 열 이름으로 찾음)
    if any(v and "입면도 후보" in v for v in verify.values()):
        try:
            from openpyxl.comments import Comment
            ws.cell(1, 9).comment = Comment(ELEV_NOTE, "창호물량")
        except Exception:
            pass
        ws.append([ELEV_NOTE])

    # 3. 견적비교
    if est is not None:
        matched, left = match_estimate([it for it in items if it.code not in void] if void else items, est)
        ws = _sheet(wb, "견적비교",
                    ["부호", "도면 W×H", "도면 수량", "견적 품목", "견적 규격", "견적 수량", "매칭 방법",
                     "수량 판정", "크기 판정", "메모", "견적 행"],
                    [9, 13, 9, 18, 30, 9, 22, 10, 10, 40, 8])
        for it in items:
            m = matched.get(it.code)
            if it.code in void:
                ws.append([it.code, f"{it.width}×{it.height}", it.qty, None, None, None, "-", "중복 제외", "-", void[it.code], None])
                ws.cell(ws.max_row, 8).fill = WARN
                continue
            if not m:
                ws.append([it.code, f"{it.width}×{it.height}", it.qty, None, None, None, "-",
                           "견적 없음", "-", "견적서에 해당 부호 없음", None])
                ws.cell(ws.max_row, 8).fill = BAD
                continue
            e, how = m
            qs = "일치" if e.qty == it.qty else "차이"
            ss, memo = size_status(it, e)
            ws.append([it.code, f"{it.width}×{it.height}", it.qty, e.name, e.spec, e.qty, how,
                       qs, ss, memo, e.row])
            ws.cell(ws.max_row, 8).fill = OK if qs == "일치" else BAD
            ws.cell(ws.max_row, 9).fill = OK if ss == "일치" else (WARN if ss == "확인" else BAD)
        for e in left:
            ws.append([None, None, None, e.name, e.spec, e.qty, "-", "도면 없음", "-",
                       "도면 일람표에 없는 견적 부호", e.row])
            ws.cell(ws.max_row, 8).fill = BAD
        _style_rows(ws)

    # 3-1. 파생물량
    if derived is not None:
        summ, detail = derived
        from .derived import hw_group
        ws = _sheet(wb, "파생물량", ["항목", "프로그램 값", "견적서 품목", "견적서 규격", "견적서 수량(합)", "비율(견적/프로그램)", "철물 묶음(참고)"],
                    [26, 13, 30, 36, 14, 14, 14])
        if est is not None:
            from .derived import match_estimate as match_derived
            rows = match_derived(summ, est)
        else:
            rows = [(k, v, [], None) for k, v in summ.items()]
        for k, v, lst, tot in rows:
            ws.append([k, round(v, 2) if v is not None else None, " / ".join(x[0] for x in lst)[:200],
                       " / ".join(str(x[1]) for x in lst)[:200], tot, round(tot / v, 2) if tot and v else None,
                       hw_group(k) if not str(k).startswith(("유리", "창호주위")) else None])
        ws.append(["※ 철물 줄 이름은 일람표 원문 낱말과 단위 그대로다(묶음은 참고). 개수가 적히지 않은 품목, 기본값(문짝당기본)은 넣지 않았다 → 파생물량_부호별 '철물 확인' 칸. "
                   "'적용 단위 확인' 줄은 양개문에 1EA·1조로 적힌 것(문 전체당인지 짝당인지 미확인)이라 확정 합계와 따로 둔다."])
        # v44 2단계: 조각 규격 창은 유리 면적·코킹 길이가 W×H 기준이라 실제와 다르다(값은 바꾸지 않고 표시만)
        pc_codes = {it.code: it.pieces for it in items if getattr(it, "pieces", None)} if meta.get("_pieces") is not None else {}
        from .pieces import glass_warn
        # v60 (다)19: 창틀 없는 구간을 빼고 유리를 못 낸 부호(유리 칸 빈칸)는 '유리 면적은 조각 합 사용' 줄에 넣지 않고 따로 적는다
        _gl = {d.get("부호"): d.get("유리") for d in detail}
        pc_blank = {c: p for c, p in pc_codes.items() if (p.get("frameless") or "frame_checks" in p)
                    and p.get("glass_on") and not _gl.get(c)}
        pc_codes_w = {c: p for c, p in pc_codes.items() if c not in pc_blank}
        if pc_blank:
            ws.append(["※ 조각 규격 창(창틀 없는 구간 제외): 창호 면적은 조각 합, 유리 면적은 미산출(유리_확인자리 판정 참고): "
                       + ", ".join(f"{c}({p['spec']})" for c, p in pc_blank.items())])
        if pc_codes_w:
            # v56: '파생유리_조각합사용' 이 켜져 있으면 유리 줄은 조각 합, 코킹 줄만 W×H (꺼져 있으면 v55 문구 그대로)
            g_on = any(p.get("glass_on") for p in pc_codes_w.values())
            # v62: 큰 틀 문짝을 뺀 부호는 조각 합 그대로가 아니다
            _dout = [f"{it.code} {it.glass_review.door_out:.2f}㎡" for it in items if it.code in pc_codes_w and getattr(getattr(it, "glass_review", None), "door_out", 0)]
            _dtxt = f"(문짝 유리를 뺀 부호는 조각 합에서 그 면적을 뺀 값: {', '.join(_dout)})" if _dout else ""
            # v67: 조각 둘레로 낸 부호가 있으면 첫머리의 '코킹 길이는 W×H 기준' 을 실제와 맞춘다
            _cp = [it for it in items if it.code in pc_codes_w and getattr(it, "caulk_per", None)]
            _head = glass_warn(g_on)
            if _cp:
                _way = ("코킹 길이는 조각 둘레 기준" if len(_cp) == len(pc_codes_w) else "코킹 길이는 부호마다 다름(뒤에 적음)")
                _head = (_head.replace("유리 면적·코킹 길이는 W×H 기준이라 실제와 다름, 확인", "유리 면적은 W×H 기준이라 실제와 다름, 확인. " + _way)
                         .replace("코킹 길이는 W×H 기준이라 실제와 다름, 확인", _way + ", 확인"))
            ws.append([f"※ {_head}: " + ", ".join(f"{c}({p['spec']})" for c, p in pc_codes_w.items())
                       + (" — 위 유리 줄에는 이 부호의 조각 합 면적" + _dtxt + (", 코킹 줄에는 조각 둘레로 낸 부호(" + ", ".join(it.code for it in items if getattr(it, "caulk_per", None)) + ")는 그 값" + ("" if len(_cp) == len(pc_codes_w) else ", 나머지는 W×H 둘레 값이 들어 있음") + "(파생물량_부호별 '조각 규격 확인' 칸)"
                                                                                  if any(getattr(it, "caulk_per", None) for it in items) else ", 코킹 줄에는 W×H 둘레 값이 들어 있음(파생물량_부호별 '조각 규격 확인' 칸)") if g_on
                          else " — 위 유리·코킹 줄에 이 부호의 W×H 값이 들어 있음(파생물량_부호별 '조각 규격 확인' 칸)")])
        # v44 3단계: 강화도어 줄(금속물량)의 문짝 유리가 위 유리 줄에도 들어 있다(빼지 않고 표시만)
        ov = meta.get("_tempered_overlap") or []
        tg = meta.get("_tempered_glass")
        if tg is not None:
            # v47: 강화도어 문짝 유리 뺌(사용자 확정 2026-12-09)·못 가른 부호·후보 문·강화도어 아닌 문 유리를 '※ [줄 이름] …' 로
            from .tempered_glass import note_lines
            for ln in note_lines(tg):
                ws.append([ln])
        elif ov:
            ws.append(["※ 강화도어 유리와 유리 줄이 겹칠 수 있음 — 금액 합산 전 확인: " + ", ".join(ov)
                       + " 의 문짝 유리가 위 유리 줄(W×H 면적)에 들어 있고 금속물량 '강화도어' 줄에도 문짝으로 있음(문짝 유리만 가를 수 없어 빼지 않음)"])
        from .notices import ROW_COLS, row_out, row_word
        try:
            gr_out = meta.get("_glass_row_out") or row_out(items, detail, meta.get("_rules"), summ=summ)      # v64: 유리 행의 글(notices.apply 가 확인사항과 같이 만들어 둔 것)
        except Exception:                          # 글 때문에 엑셀을 못 쓰지 않게(수량은 이미 위에 적었다)
            gr_out = {"notes": [], "sheet": []}
        for ln in gr_out["notes"]:
            ws.append([ln])
        for ln in meta.get("_size_notes") or ():      # v68 크기부호: 유리 섞임·빠짐(takeoff/sizecode.notices)
            ws.append(["※ " + ln])
        for ln in meta.get("_d_notes") or ():      # v67(갈래 d): 검산·유리주위코킹 빈 부호·창호주위코킹 갈래(takeoff/selfcheck.py)
            ws.append([ln])
        _style_rows(ws)
        pc_col = meta.get("_pieces") is not None
        row_col = any(d.get("유리 행 판정") for d in detail)          # v64: 유리 행 판정이 있는 현장에만
        ws2 = _sheet(wb, "파생물량_부호별", ["부호", "W", "H", "수량", "둘레(m/개)", "창호주위코킹", "창호주위충전",
                                          "유리", "유리겹", "유리칸", "유리주위코킹", "문짝", "철물", "철물 출처", "철물 확인"] + (["조각 규격 확인"] if pc_col else []) + (["유리 행 확인"] if row_col else []),
                     [9, 8, 8, 7, 10, 12, 12, 26, 7, 7, 12, 7, 40, 12, 70] + ([50] if pc_col else []) + ([60] if row_col else []))
        ovs = set(meta.get("_tempered_overlap") or []) if meta.get("_tempered_glass") is None else set()   # v47: 칸 글은 tempered_glass 가 이미 고침
        for d in detail:
            if d.get("부호") in ovs and d.get("유리"):
                d = dict(d, 유리=f"{d['유리']} [강화도어 줄과 겹칠 수 있음]")
            ws2.append([d.get(c) for c in ("부호", "W", "H", "수량", "둘레(m/개)", "창호주위코킹", "창호주위충전",
                                          "유리", "유리겹", "유리칸", "유리주위코킹", "문짝", "철물", "철물 출처", "철물 확인")]
                       + ([(f"{pc_codes[d.get('부호')].get('_glass_word') or glass_warn(pc_codes[d.get('부호')].get('glass_on'))} (조각 규격 {pc_codes[d.get('부호')]['spec']})"
                            + (f"; {d['조각 유리 확인']}" if d.get("조각 유리 확인") else "")
                            if d.get("부호") in pc_codes else None)] if pc_col else [])
                       + ([": ".join(x for x in (row_word(d), d.get("유리 행 확인")) if x) if d.get("유리 행 판정") else None] if row_col else []))
        _style_rows(ws2)
        # v50: 유리문(강화도어 포함) 문짝 유리를 뺀 근거 — 부호별(사용자 확정 2026-12-09). v50 스위치가 꺼져 있으면 시트 없음(v49 와 같음)
        if tg is not None and tg.get("door_on"):
            from .tempered_glass import SHEET_HEAD, SHEET_WIDTH, sheet_rows
            ws3 = _sheet(wb, "유리문_유리", SHEET_HEAD, SHEET_WIDTH)
            for r in sheet_rows(tg):
                ws3.append(r)
            _style_rows(ws3)

        from .glass_review import review_rows
        review = list(review_rows(items, derived, tg))
        glass_rows = gr_out["sheet"]               # v64: 유리 행 판정(채움·보류·뺌·확인·못읽음). 없으면 시트는 v63 과 같다
        if review or glass_rows:
            wg = _sheet(wb, "유리_확인자리",
                        ["부호", "근거도면", "채택 수량", "판정", "명칭 및 형식", "유리 및 마감 원문",
                         "뺀 면적 ㎡", "파생물량 유리", "판정 근거·확인할 점", "사양 좌표 X, Y"] + (ROW_COLS if glass_rows else []),
                        [14, 27, 10, 15, 36, 56, 12, 60, 60, 21] + ([20, 24, 18, 30, 16, 16] if glass_rows else []))
            for row in review:
                wg.append(row)
                wg.row_dimensions[wg.max_row].height = 76
            for row in glass_rows:                 # 행 높이는 글 길이로(부호가 많은 현장에서 시트가 길어지지 않게)
                wg.append(row)
                wg.cell(wg.max_row, len(row) - 1).number_format = "#,##0.00"
                wg.cell(wg.max_row, len(row)).number_format = "#,##0.000000"      # 반올림 전 값(초안의 합계가 물량 합계와 같게)
                n_ = max(-(-sum(2 if ord(ch) > 0x2000 else 1 for ch in str(row[k] or "")) // w) for k, w in ((4, 34), (5, 54), (7, 58), (8, 58), (13, 28)))
                wg.row_dimensions[wg.max_row].height = min(409, max(18, 14 * n_ + 4))
            _style_rows(wg)
            wg.auto_filter.ref = wg.dimensions

    # 3-2. 금속물량
    if metal is not None:
        ws = _sheet(wb, "금속물량", ["구분", "항목", "규격", "단위", "프로그램 값", "견적서 품목", "견적서 수량", "비율(견적/프로그램)", "근거"],
                    [14, 24, 26, 6, 13, 40, 13, 12, 60])
        for g, name, size, unit, v, en, eq, basis in metal:
            ws.append([g, name, size, unit, v, en, eq, round(eq / v, 2) if eq and v else None, basis])
            r = ws.max_row
            if eq and v:
                ratio = eq / v
                ws.cell(r, 8).fill = OK if 0.95 <= ratio <= 1.05 else (WARN if 0.8 <= ratio <= 1.25 else BAD)
        _style_rows(ws)

    # 3-3. 금속 확인 자리 (v27): 재료분리대·트렌치에서 사람이 볼 자리. 번호는 검토도면 PDF 금속 장의 동그라미 번호와 같다
    spots = meta.get("_metal_spots") or []
    if metal is not None and spots:
        ws = _sheet(wb, "금속_확인자리", ["번호", "구분", "내용(부호·일람표 폭·못 읽은 것)", "도면 파일", "도곽 번호·제목", "도곽 안 위치", "판정"],
                    [6, 26, 70, 28, 30, 40, 14])
        for n, sp in enumerate(spots, 1):
            ws.append([n, sp.get("구분"), sp.get("내용"), sp.get("도면 파일"), sp.get("도곽"), sp.get("위치"), sp.get("판정")])
        _style_rows(ws)
        ws.append(["※ 위치의 y 는 CAD 좌표(위쪽이 +). '도곽 왼쪽에서 %, 위에서 %' 로 도면에서 찾을 수 있다. 같은 번호의 빨간 동그라미가 검토도면 PDF 의 '[금속 확인 자리]' 장에 있다."])

    # 3-4. 철물 2차: 하드웨어 SET 양식의 문 줄 하나하나와 판정(확정 / 확인 필요 / 후보 / 못 읽음)
    hws = meta.get("_hw_set") or None
    if metal is not None and hws and hws.get("rows"):
        ws = _sheet(wb, "철물_문줄", ["번호", "도곽", "층", "문 번호", "부호(참조)", "크기", "위치·적용실", "문 수", "SET", "SET 품목(개수×품목)",
                                    "판정", "이유", "평면도 대조"], [6, 22, 16, 10, 18, 12, 30, 7, 8, 60, 22, 50, 40])
        sets = hws.get("sets") or {}
        for n, r in enumerate(hws["rows"], 1):
            s = r.get("set") or r.get("set_raw")
            set_items = " ; ".join(f"{q}×{d}" for q, c, d, m in (sets.get(r.get("set")) or {}).get("items", [])) if r.get("set") in sets else ""
            if "codes" in r:          # Q현장식
                code, loc, cnt = "/".join(r["codes"]) or r.get("type", ""), f"{r.get('frm', '')} → {r.get('to', '')}", r.get("qty_raw")
                size = f"{r['w']}x{r['h']}" if r.get("w") and r.get("h") else ""
            else:                     # R현장식
                code, loc, cnt = r.get("ref", ""), r.get("room", ""), None if r.get("places_why") else r.get("doors", r.get("n"))
                size = r.get("size", "")
            f = r.get("frame")
            ws.append([n, f"{getattr(f, 'index', '')}:{getattr(f, 'title', '')}", (r.get("floor") or "") + (" (이어짐)" if r.get("floor_note") else ""),
                       r.get("no"), code, size, loc, cnt, s, set_items, r.get("status"), r.get("why"), r.get("plan_cmp")])
            st = str(r.get("status") or "")
            ws.cell(ws.max_row, 11).fill = OK if st == "확정" else WARN if st.startswith("확정") or "후보" in st else BAD
        _style_rows(ws)
        # v63 ②: 큰 틀 문짝으로 확정한 줄이 있는 결과에만 그 판정의 뜻을 적는다
        big_ = ("'일람표 그림 문짝 N짝 = 도어일람표 N, 평면도 문 자리는 대조하지 않음' = 평면도에는 틀 하나로 적힌 큰 틀에서, "
                "일람표 그림의 문짝을 모두 확인한 수가 도어일람표 문 수와 같은 줄. "
                if any(str(r.get("status") or "").startswith("확정(일람표 그림 문짝") for r in hws["rows"]) else "")
        # v65: R현장식은 비고에 개소가 적힌 줄을 평면도 번호 자리 수와 견준다(Q현장식 결과의 글은 그대로)
        sc_ = str(hws.get("kind") or "").startswith("R현장식")
        ws.append([f"※ {hws.get('kind')}. 확정 = 같은 부호·층 묶음에서 도어일람표 문 수가 평면도 수량과 같은 줄(R현장식은 그 층 평면도에 문 번호가 있는 줄"
                   + (". 비고에 'N개소' 가 적힌 줄은 그 층 창호평면도에 찍힌 번호 자리 수가 N 과 같을 때만 문 N개로 확정하고, 다르면 문 수를 비우고 '목록 N / 평면도 M' 을 적는다. "
                      "비고에 개소가 없는 줄은 문 1개로 보며 번호 자리 수는 견주지 않는다" if sc_ else "") + "). "
                   "'SET 여럿' 은 문 수는 맞지만 어느 문이 어느 SET 인지 평면도로 대조할 수 없어 모든 SET 에 같은 개수로 든 품목만 확정했다. "
                   "노란 '확정(…)' 은 프로그램이 도면끼리 대조해 확정한 줄이다: '부호 묶음' = 도어일람표에 없는 접미 부호(FSD-3A 등)의 평면도 수를 더해 층별 수·실 이름 자리·규격·SET 가 모두 맞은 줄, "
                   "'단위세대 전개' = 단위세대 평면도의 부호 수 × 층 평면도의 세대 TYPE 수가 도어일람표·창호일람표 개소와 맞은 줄, "
                   "'16개 층' 등 = 기준층 묶음('지상 2~17층')의 문 번호가 묶음의 층별 창호평면도마다 같은 자리에 한 번씩 있는 줄" + ("(비고에 개소가 적힌 줄은 들지 않음)" if sc_ else "") + ". "
                   + big_ + "대조를 통과하지 못한 기준층 묶음은 층수 배 후보로만 두고 확정 합계에 넣지 않는다. 읽은 도곽: " + ", ".join(hws.get("frames") or [])])

    # 3-5. 금속 ③ 방충망 1단계 (v34): 근거 줄과 부호별 칸 표기. 수량은 내지 않는다(세는 방법 확인 전)
    scr = meta.get("_screen") or None
    if scr and scr.get("rows"):
        ws = _sheet(wb, "방충망_근거", ["번호", "근거 종류", "도면 파일", "도곽 번호·제목", "위치", "원문", "연결된 부호(확실할 때만)", "출처 장 수·곳 수", "비고"],
                    [6, 22, 28, 30, 40, 50, 18, 12, 50])
        n, n_o = 0, 0
        for r in scr["rows"]:
            # v52: '바깥벽 대조(평면도)' 줄은 표기 근거가 아니라 대조 결과라 번호를 '대조N' 으로 따로 매긴다(근거 수·견적서 초안 표시 횟수에 넣지 않음)
            if r.get("종류") == "바깥벽 대조(평면도)":
                n_o += 1
                no = f"대조{n_o}"
            else:
                n += 1
                no = n
            ws.append([no, r.get("종류"), r.get("파일"), r.get("도곽"), r.get("위치"), r.get("원문"), r.get("부호"), r.get("출처"), r.get("비고")])
            k_ = str(r.get("종류") or "")
            ws.cell(ws.max_row, 2).fill = WARN if k_.startswith(("검색 단서", "미발견")) else OK
        _style_rows(ws)
        ws.append(["※ 방충망이 도면 어디에 어떻게 적혀 있는지만 모았다. 수량·단위는 세는 방법을 확인한 뒤에 낸다. "
                   "연결된 부호는 일람표 '부속 철물' 행의 그 부호 칸에 적힌 것만 적었다(그림 지시선·공통 주기는 옆 부호에 배정하지 않음). "
                   "'검색 단서' 는 SCREEN 글·레이어·블록 이름이라 방충망 근거가 아니다(BIRD SCREEN 은 뺐다). " + (scr.get("scope") or "")])
    if scr and scr.get("codes"):
        qcols = scr.get("qty_cols") or []          # v45: rules '자료추정'.'방충망' 이 켜져 있고 수량을 낸 현장만 칸이 붙는다
        ws = _sheet(wb, "방충망_부호별", ["번호", "부호", "일람표 도곽", "상태", "칸 원문", "같은 칸을 쓰는 부호", "비고"] + list(qcols),
                    [6, 12, 26, 26, 60, 18, 50] + (([9, 30, 18, 22, 10, 40, 10, 10] + ([9, 9, 9, 16, 70] if len(qcols) == 15 else []) + [10, 70])[:len(qcols)]))
        for n, r in enumerate(scr["codes"], 1):
            ws.append([n, r.get("부호"), r.get("도곽"), r.get("상태"), r.get("원문"), r.get("같은 칸"), r.get("비고")] + (list(r.get("_qty") or [""] * len(qcols)) if qcols else []))
            st_ = str(r.get("상태") or "")
            ws.cell(ws.max_row, 4).fill = OK if st_.startswith("칸에 표기 있음") else (BAD if st_ == "칸 판독 불가" else WARN)
            if qcols:
                jd = str((r.get("_qty") or [""] * len(qcols))[-2] or "")
                if jd and jd != "대상 아님":
                    ws.cell(ws.max_row, 7 + len(qcols) - 1).fill = OK if jd == "확정" else (BAD if jd.startswith("빈칸") else WARN)
        _style_rows(ws)
        if qcols:
            ws.append(["※ 일람표 '부속 철물' 행의 그 부호 칸 글(공통 주기 현장은 주기)로 방충망 대상을 정하고, 일람표 그림의 열림 표시(꺾인 두 사선)마다 "
                       "그 짝을 품는 치수(폭·높이)를 읽어 ㎡ = Σ 짝 폭×높이 × 평면도 수량으로 냈다(자료 추정 기준: 단위 ㎡, 열리는 짝 면적, 문 제외). "
                       "확정 = 칸에 방충망 글·문 부호 아님·그림 외곽 찾음·짝마다 폭과 높이 치수가 짝 경계와 맞음·문짝 아님·평면도 수량 경고 없음이 모두 맞은 것. "
                       "후보 ㎡ 는 합계와 견적에 넣지 않는다. 열림 표시를 못 찾은 부호는 고정창으로 단정하지 않고 빈칸(미서기일 수 있음). "
                       + (scr.get("qty_note_tail") or "공통 주기('외부에 면한 개폐창문은 방충망 설치')는 평면도 바깥벽과 대조하지 않아 전부 후보.")])
        else:
            ws.append(["※ 일람표 '부속 철물' 행(위아래 가로 괘선)과 그 부호 칸(좌우 세로 괘선) 안의 가로 글을 읽은 결과. "
                       "'판독한 칸에 방충망 글 없음' 은 칸은 읽었고 방충망 글이 없다는 뜻이다. '제외·불가 문구' 는 같은 칸에 '없음·불가' 같은 말이 있어 "
                       "방충망을 다는지 반대로 읽힐 수 있는 칸. 열리는 짝 수·수량은 내지 않았다."])

    # 3-6. 금속 ④⑤ 근거 (2026-11-30): 사다리·우편함·배연창·난간이 도면 어디에 어떻게 적혀 있는지. 수량·단위는 내지 않는다
    evr = meta.get("_metal_evidence") or None
    if metal is not None and evr:
        cols = ["항목", "근거 종류", "파일", "도곽", "층·동", "위치·지시 끝", "부호", "원문", "상태", "관측값", "관측 단위"]
        ws = _sheet(wb, "금속_근거", ["번호"] + cols, [6, 16, 20, 24, 28, 14, 40, 10, 40, 50, 9, 22])
        for n, r in enumerate(evr, 1):
            ws.append([n] + [r.get(c) for c in cols])
            st_ = str(r.get("상태") or "")
            ws.cell(ws.max_row, 10).fill = (BAD if st_.startswith(("표기 미발견", "판독 못 함")) else
                                            WARN if st_.startswith(("근거는 있으나 귀속 미확정", "배 표기 발견", "같은 자리일 수 있음", "해당층 주기와 창호 결과의 층이 다름",
                                                                    "평면 대조 수와", "평면 대조 안 됨")) else OK)
        _style_rows(ws)
        ws.append(["※ 도면에 적힌 글·블록·주기를 모은 것이다. 수량·단위는 세는 방법을 확인한 뒤에 낸다(질문모음 41~56). "
                   "관측값은 도면에서 본 것 그대로이고(지시 자리, 개소, 세대, 높이, 창호 수, 짝, 표기 횟수, 블록 삽입) 서로 더하지 않으며 금속 합계와 잇지 않는다. "
                   "'해당 부호 전체 창호 수' 는 창호 결과의 수량이지 배연창 수량이 아니다. 같은 층 다른 도곽의 같은 글은 같은 자리일 수 있어 따로 적었다. "
                   "같은 도곽 안 같은 자리에 겹쳐 쓴 같은 글(원문·방향·글자 크기·자리 일치)은 한 번만 적었다."])

    # 3-7. v65 나: 문일람표 번호와 창호 부호로 두 번 든 문의 대조
    from .dup_doors import add_sheet, is_void
    if dup:
        add_sheet(wb, dup)

    # 문 번호 목록(문 일람표)에서 읽은 문을 같은 종류끼리 묶은 표: 재료 · 문 형태 · 크기 · 방화 구분이 같으면 한 줄
    doors = [it for it in items if getattr(it, "layout", "") == "doorlist"]
    if doors:
        groups = {}
        for it in doors:
            d = getattr(it, "door_cols", {}) or {}
            fire = next((x for x in re.split(r"[,/]", d.get("비고", "")) if "방화" in x), "").strip()
            key = (d.get("재료", ""), d.get("형태", ""), it.width, it.height, fire)
            g = groups.setdefault(key, {"qty": 0, "codes": [], "hw": {}, "rooms": {}})
            q = it.qty or 0
            g["qty"] += q
            g["codes"].append(it.code + ("(중복 제외)" if is_void(it) else ""))      # v65 나: 비운 줄은 수량 0
            hw = d.get("철물", "") or "(없음)"
            g["hw"][hw] = g["hw"].get(hw, 0) + ((it.sched_qty or 0) if is_void(it) else q)      # 철물은 문 번호 줄에서 그대로 세므로 비운 문도 비우기 전 수로(금속물량과 같게)
            if is_void(it):
                continue
            room = re.sub(r"^\S*층\s*", "", it.location or "").strip() or "-"
            g["rooms"][room] = g["rooms"].get(room, 0) + q
        ws = _sheet(wb, "문_종류별", ["재료", "문 형태", "W(mm)", "H(mm)", "방화 구분", "수량(계)", "면적(㎡)", "문 번호 수", "철물 SET NO별 수량", "적용실(많은 순)", "문 번호"],
                    [10, 9, 8, 8, 12, 9, 10, 9, 34, 50, 60])
        for key, g in sorted(groups.items(), key=lambda kv: (str(kv[0][4]) == "", str(kv[0][0]), str(kv[0][1]), kv[0][2] or 0, kv[0][3] or 0)):
            mat, typ, w_, h_, fire = key
            ws.append([mat or "(안 적힘)", typ or "(안 적힘)", w_, h_, fire or "-", g["qty"],
                       round((w_ or 0) * (h_ or 0) / 1e6 * g["qty"], 2), len(g["codes"]),
                       ", ".join(f"SET {k}: {v:g}" for k, v in sorted(g["hw"].items(), key=lambda kv: str(kv[0]))),
                       ", ".join(f"{k} {v:g}" for k, v in sorted(g["rooms"].items(), key=lambda kv: -kv[1])[:12]),
                       ", ".join(g["codes"][:60]) + (" …" if len(g["codes"]) > 60 else "")])
        _style_rows(ws)
        ws.append(["합계", None, None, None, None, sum(g["qty"] for g in groups.values())])
        ws.append(["※ 문 일람표의 한 줄 = 문 번호 하나. 수량은 일람표의 층 범위·비고('N개소')로 낸 값이며 평면도에서 다시 세어 검산한 값이 아님."
                   + (" '중복 제외' 문은 창호 부호 쪽에서 세므로 수량·면적·적용실에서 빼고, 문 번호 수와 철물 SET 수에는 넣었음." if any(is_void(it) for it in doors) else "")])

    # 4. 정보
    ws = wb.create_sheet("정보")
    for k, v in meta.items():
        if not k.startswith("_"):
            ws.append([k, v])
    # 0. 확인사항 (맨 앞 시트): 현장 신뢰도 + 이유 + 진단
    conf = meta.get("_confidence")
    if conf:
        grade, reasons = conf
        ws0 = wb.create_sheet("확인사항", 0)
        ws0.column_dimensions["A"].width = 120
        from .confidence import banner_text
        head, _ = banner_text(grade, reasons)
        ws0.append([head])
        ws0["A1"].font = Font(name=FONT, bold=True, size=13,
                              color={"높음": "1F7A1F", "보통": "B36B00", "낮음": "B00020"}.get(grade, "B00020"))
        LIM = 170

        def short(t):
            t = str(t)
            return t if len(t) <= LIM else t[:LIM].rstrip() + " … (전체는 '확인사항_상세' 시트)"

        def title(t):
            ws0.append([t])
            ws0[f"A{ws0.max_row}"].font = Font(name=FONT, bold=True)

        checks = meta.get("_checks") or []
        title("먼저 볼 것 — 도면 안에서 서로 안 맞거나 상식 범위를 벗어난 것 (견적서 없이 한 검사)")
        if checks:
            for c_ in checks:
                ws0.append(["▶ " + str(c_)])          # v63 ③2: 자르지 않는다 (잘린 뒤쪽에 큰 창이 있었다)
        else:
            ws0.append(["  없음"])
        ws0.append([""])
        title("신뢰도 이유")
        for r in reasons:
            ws0.append(["• " + str(r)])
        # v63 ③2: 메모 안에 ' / ' 가 있어도 토막 나지 않게 원래 목록을 그대로 쓴다 (목록이 없을 때만 합친 글을 가른다)
        diags = getattr(plan_counts, "diagnosis", None)
        diags = [d for d in (diags if diags is not None else (meta.get("진단") or "").split(" / ")) if d and d != "정상"]
        # 진단은 종류별로 묶어 한 줄씩만: 부호별로 되풀이되는 줄('AW-1: 일람표에 없고 …')은 개수만 적는다
        groups, singles = {}, []
        for d in diags:
            m_ = re.match(r"^[A-Z0-9가-힣'-]+(?:\s[A-Z0-9-]+)?: (일람표에 없고 평면도에만|.{0,12}?(?:불일치|중복))", d)
            if m_:
                groups.setdefault(m_.group(1), []).append(d.split(":")[0])
            else:
                singles.append(d)
        ws0.append([""])
        title(f"진단 요약 (프로그램이 읽으며 남긴 메모 {len(diags)}줄 — 전체는 '확인사항_상세' 시트)")
        for k_, cs in groups.items():
            ws0.append([f"• {k_}: {len(cs)}개 부호 ({', '.join(cs[:10])}{' …' if len(cs) > 10 else ''})"])
        for d in singles[:12]:
            ws0.append(["• " + short(d)])
        if len(singles) > 12:
            ws0.append([f"• … 그 밖에 {len(singles) - 12}줄"])
        for row in ws0.iter_rows():
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
                if not c.font.bold:
                    c.font = Font(name=FONT)
        # 상세: 줄이지 않은 전체
        ws1 = wb.create_sheet("확인사항_상세", 1)
        ws1.column_dimensions["A"].width = 14
        ws1.column_dimensions["B"].width = 160
        ws1.append(["구분", "내용"])
        for c_ in checks:
            ws1.append(["먼저 볼 것", c_])
        for r in reasons:
            ws1.append(["신뢰도 이유", r])
        for d in diags:
            ws1.append(["진단", d])
        for row in ws1.iter_rows():
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
                c.font = Font(name=FONT, bold=(c.row == 1))
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 90
    from . import wallword
    wallword.apply(wb)
    try:
        wb.save(path)
    except PermissionError:
        # 같은 이름의 결과가 엑셀에 열려 있으면 저장이 막힌다 → 다 돌린 결과를 버리지 않고 다른 이름으로 저장
        import os, datetime
        alt = os.path.splitext(path)[0] + "_" + datetime.datetime.now().strftime("%H%M%S") + ".xlsx"
        wb.save(alt)
        print(f"!! '{os.path.basename(path)}' 이(가) 열려 있어 저장하지 못했습니다 → '{os.path.basename(alt)}' 로 저장했습니다.")
        return alt
