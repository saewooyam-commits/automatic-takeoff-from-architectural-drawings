"""v44 2단계(질문모음 57·58): 조각으로 나뉜 창의 조각 규격과 면적.

근거: 산출기준 3절(나눠 그린 창은 조각을 합친다, 창틀이 그려지지 않은 구간은 넣지 않는다 — 사용자 확인) +
사용자 확정(2026-12-09, 질문모음 '다' 답 "네"): 규격을 `A*B+C*D` 로 적고 면적은 조각 합. v44~v46 에서는 자료 추정 기준(견적 1곳의 표기)이었다.
검토 docs/검토_2026-12-08_자료추정기준.md '57·58 복합 창'.

조각을 아는 곳은 둘뿐이다. 그 둘이 확인한 경우에만 조각 규격을 낸다(나머지는 빈칸).
  (1) v37 schedule2._stepped_bands → it.stepped: 계단 모양 띠. 띠끼리 높이가 다르고(stepped), 칸 밖으로 이어지는 띠가 없고(cut 아님),
      모든 띠의 창틀 높이를 읽었을 때만(CAW-1 처럼 칸이 잘린 것은 빼고).
  (2) v42 schedule2._split_piece_note → 메모 '현재 규격 W×H 은 일부만 반영. 창틀 조각 a×b 이 gmm 떨어져 있음': 빈 구간을 두고 떨어진 창틀 조각.
기존 W·H 칸은 바꾸지 않는다. 면적은 조각 면적의 합(빈 구간 제외). 코킹 길이(둘레)는 이 값으로 바꾸지 않는다.
v56: 파생물량 유리 면적은 '파생유리_조각합사용'(기본 켜짐)이면 조각 합(glass_area), 끄면 v55 처럼 W×H.
"""
import re

SPLIT_RE = re.compile(r"현재 규격\s*([\d,]+)×([\d,]+)\s*은 일부만 반영\.\s*(.*?)\.\s*한 줄 합산")
PIECE_RE = re.compile(r"창틀 조각\s*([\d,]+)×([\d,]+)\s*이\s*([\d,]+)mm 떨어져 있음")
# v47: 질문모음 '다'에 사용자 답 "네"(2026-12-09) → 자료 추정 기준에서 사용자 확정으로 바꿈(값은 그대로)
USER_DATE = "2026-12-09"
MARK = f"사용자 확정({USER_DATE}): 조각 규격 'A*B+C*D', 면적은 조각 합"
GLASS_WARN = "조각 규격 창: 유리 면적·코킹 길이는 W×H 기준이라 실제와 다름, 확인"
# v56: rules '자료추정'.'조각규격'.'파생유리_조각합사용' 이 켜져 있으면 파생물량 유리 면적은 조각 합(derived.compute, tempered_glass._a0)
GLASS_WARN_PC = "조각 규격 창: 유리 면적은 조각 합 사용(사용자 확정 2026-12-09), 코킹 길이는 W×H 기준이라 실제와 다름, 확인"


def glass_on(R):
    """rules '자료추정' dict → 조각 규격 창의 파생물량 유리를 조각 합으로 낼지(조각 규격·면적이 켜져 있고 '파생유리_조각합사용' 이 꺼지지 않았을 때)."""
    if not (isinstance(R, dict) and R.get("사용") and isinstance(R.get("조각규격"), dict)):
        return False
    P = R["조각규격"]
    return bool(P.get("사용", True) and P.get("면적", True) and P.get("파생유리_조각합사용", True))


def glass_warn(on):
    return GLASS_WARN_PC if on else GLASS_WARN


def glass_area(it):
    """v56: 이 부호의 파생물량 유리에 쓸 조각 합 면적(㎡/개). 조각 규격이 확정되고 apply 가 조각 합 유리를 켰을 때만, 아니면 None."""
    p = getattr(it, "pieces", None)
    if isinstance(p, dict) and p.get("glass_on") and p.get("area"):
        return float(p["area"])
    return None


def _n(s):
    return int(str(s).replace(",", ""))


HOLD_MARK = "조각 규격·면적·유리를 보류"
FAIL_MARK = "조각 규격 계산이 멈춤"


def _step_off(it):
    """v68 n14: 옆으로 나란한 띠(계단 모양)를 지금 크기에 쓸 수 없는 까닭(폭 합이 다름, 띠를 읽은 뒤 높이가 바뀜). 쓸 수 있으면 None."""
    sb = getattr(it, "stepped", None)
    if not (isinstance(sb, dict) and sb.get("stepped") and not sb.get("cut") and it.width):
        return None
    bands = sb.get("bands") or []
    if len(bands) < 2 or not all(hh and not c for _, hh, c in bands):
        return None
    s = sum(int(v) for v, _, _ in bands)
    if abs(s - it.width) > max(5, it.width * 0.003):
        return f"띠 폭 합 {s:,} ≠ 폭 {it.width:,}"
    h = sb.get("h")                     # 띠를 읽을 때의 높이 칸. 띠 높이의 최댓값과는 다를 수 있다(위아래로 어긋난 띠)
    if h and it.height and abs(it.height - h) > max(5, h * 0.003):
        return f"띠를 읽은 높이 {h:,} ≠ 지금 {it.height:,}"
    return None


def stale(it):
    """v68 n14: 조각을 읽은 뒤 크기가 바뀌어 지금 크기와 맞지 않는 까닭. 맞거나 조각이 없으면 None.
    창틀 없는 구간을 뺀 창(폭 > 조각 합, apply_frameless)은 여기서 보지 않는다."""
    if any(("90° 돌려" in n) or ("90° 눕혀" in n) for n in getattr(it, "notes", None) or []):
        return None
    s = _step_off(it)
    if s:
        return s
    size = lambda w, h: f"{w or 0:,}×{h or 0:,}"
    bp = getattr(it, "b68_pieces", None)
    if isinstance(bp, dict) and (it.width, it.height) != (bp["w"], bp["h"]):
        return f"조각을 읽은 크기 {size(bp['w'], bp['h'])} ≠ 지금 {size(it.width, it.height)}"
    vb = getattr(it, "vbands", None)
    if isinstance(vb, dict) and vb.get("frames") and (it.width, it.height) != (vb.get("w"), vb.get("total")):
        return f"조각을 읽은 크기 {size(vb.get('w'), vb.get('total'))} ≠ 지금 {size(it.width, it.height)}"
    for n in getattr(it, "notes", None) or []:
        m = SPLIT_RE.search(str(n))
        if m and PIECE_RE.search(m.group(3)) and (_n(m.group(1)), _n(m.group(2))) != (it.width, it.height):
            return f"조각을 읽은 크기 {size(_n(m.group(1)), _n(m.group(2)))} ≠ 지금 {size(it.width, it.height)}"
    return None


def _cell(it, fn, out, failed):
    """v68 n14: 한 칸을 처리하다 오류가 나면 그 칸만 처음 상태로 되돌리고 failed 에 적는다(failed 가 없으면 앞과 같이 오류를 낸다)."""
    if failed is None:
        return fn(it)
    old = {k: (v, list(v) if isinstance(v, list) else None) for k, v in vars(it).items()}
    n = len(out)
    try:
        fn(it)
    except Exception as ex:
        vars(it).clear()
        for k, (v, items_) in old.items():
            if items_ is not None:
                v[:] = items_
            vars(it)[k] = v
        del out[n:]
        it.notes.append(f"{FAIL_MARK}: 이 부호는 앞 값(폭×높이) 그대로, 면적 확인")
        failed.append((it, ex))


def piece_spec(it, strict=False):
    """부호 하나 → {"spec": '3100*2200+3100*400', "pieces": [(폭, 높이)], "area": ㎡/개, "src": 글} 또는 None."""
    sb = getattr(it, "stepped", None)
    # 90° 눕혀 그린 그림(폭·높이를 바꾼 것)은 띠 판정이 다른 축을 읽는다: Q현장 CW-1 은 1,950 띠도 43,000 전체에 그려져 있는데
    # 띠 높이를 13,840 으로 읽었다(그림 확인 2026-12-08, 메모 '도곽을 90° 돌려 그린 일람표') → 조각 규격을 내지 않는다
    rotated = any(("90° 눕혀 그린" in str(n)) or ("90° 돌려 그린" in str(n)) for n in (getattr(it, "notes", None) or []))
    if isinstance(sb, dict) and sb.get("stepped") and not sb.get("cut") and not rotated and not (strict and _step_off(it)):
        bands = sb.get("bands") or []
        if len(bands) >= 2 and all(hh for _, hh, c in bands) and not any(c for _, _, c in bands):
            pcs = [(int(v), int(hh)) for v, hh, _ in bands]
            return {"pieces": pcs, "spec": "+".join(f"{a}*{b}" for a, b in pcs), "area": sum(a * b for a, b in pcs) / 1e6,
                    "src": "일람표 그림의 단이 진 띠(띠마다 창틀 위·아래 끝에 맞춰 적힌 세로 치수가 다름)" if sb.get("by_dim") else
                           "일람표 그림의 계단 모양 띠(띠마다 창틀 높이가 다름, 모든 띠의 창틀 높이를 읽음)"}
    bp = getattr(it, "b68_pieces", None)
    if isinstance(bp, dict) and it.width == bp["w"] and it.height == bp["h"] and not rotated:
        # v68 p7: 창틀이 없는 빈자리를 뺀 조각(size_b68)
        pcs = list(bp["pieces"])
        return {"pieces": pcs, "spec": "+".join(f"{a}*{b}" for a, b in pcs), "area": sum(a * b for a, b in pcs) / 1e6, "src": bp["src"]}
    vbd = getattr(it, "vbands", None)
    if isinstance(vbd, dict) and vbd.get("frames") and it.width and it.height == vbd.get("total") and int(it.width) == vbd.get("w") and not rotated:
        # v67 (나): 세로 치수 사슬에서 창틀이 그려진 조각만(size_v67.vbands). 높이 칸은 사슬 전체 그대로
        pcs = [(int(it.width), int(v)) for v in vbd["frames"]]
        return {"pieces": pcs, "spec": "+".join(f"{a}*{b}" for a, b in pcs), "area": sum(a * b for a, b in pcs) / 1e6, "vbands": True,
                "src": f"일람표 그림의 세로 치수 사슬에서 창틀이 그려진 조각(창틀·글이 없는 띠 {len(vbd['gaps'])}곳 합 {sum(vbd['gaps']):,} 은 뺌. 그림 판독, 자료 추정 기준)"}
    for n in getattr(it, "notes", None) or []:
        m = SPLIT_RE.search(str(n))
        if not m:
            continue
        w, h = _n(m.group(1)), _n(m.group(2))
        extra = [(_n(a), _n(b)) for a, b, _g in PIECE_RE.findall(m.group(3))]
        if not extra or not it.width or not it.height or (w, h) != (it.width, it.height):
            continue
        pcs = [(w, h)] + extra
        gaps = ", ".join(f"{_n(g):,}mm" for _a, _b, g in PIECE_RE.findall(m.group(3)))
        return {"pieces": pcs, "spec": "+".join(f"{a}*{b}" for a, b in pcs), "area": sum(a * b for a, b in pcs) / 1e6,
                "src": f"일람표 그림에서 빈 구간({gaps}, 창틀 없음)을 두고 떨어진 같은 폭의 창틀 조각"}
    return None


FL_SRC = "일람표 그림에서 창틀이 그려지지 않은 구간(X표)을 뺀 창호 조각(산출기준 3절. 그림 줄 안에서 뺀 구간·치수 밖 X표로 끊음)"
# v60 (다)19: 사용자 확정은 조각 규격 표기와 면적 합산 방식까지. X표 구간 제외는 프로그램의 일람표 그림 판독이다
MARK_FL = (f"조각 규격 표기·면적 합산은 사용자 확정({USER_DATE}); X표 구간 제외는 일람표 그림 판독(평면도 확인 필요, 사용자 확정 아님)")


# v67 (3): X표 없이 '기둥' 글이 적힌 창틀 없는 구간(colgap)
FL_SRC_COL = "일람표 그림에서 창틀이 그려지지 않고 '기둥' 글이 적힌 구간을 뺀 창호 조각(산출기준 3절)"
MARK_FL_COL = (f"조각 규격 표기·면적 합산은 사용자 확정({USER_DATE}); 기둥 글 구간 제외는 일람표 그림 판독(자료 추정 기준, 사용자 확정 아님)")


# v68 p2 (2): 하위 치수·유리/고정 표시·창틀 선이 하나도 없는 구간(size_a68.empty_columns)
FL_SRC_BLANK = "일람표 그림에서 하위 치수·유리 표시·창틀 선이 하나도 없는 구간을 뺀 창호 조각(산출기준 3절)"
MARK_FL_BLANK = (f"조각 규격 표기·면적 합산은 사용자 확정({USER_DATE}); 표시 없는 구간 제외는 일람표 그림 판독(평면도에서 기둥인지 확인, 사용자 확정 아님)")


# v67 (9): 창 그림 가운데의 문 자리가 따로 세는 다른 부호의 문일 때(colgap.door_spot)
FL_SRC_DOOR = "일람표 그림에서 다른 부호 {} 의 문 자리(그 부호로 따로 셈)를 뺀 창호 조각"
MARK_FL_DOOR = (f"조각 규격 표기·면적 합산은 사용자 확정({USER_DATE}); 다른 부호의 문 자리 제외는 일람표 그림 판독(자료 추정 기준, 사용자 확정 아님)")


def _door_spot(it, by_code, tol):
    """colgap.door_spot 을 감싼다: 오류가 나면 이 부호는 앞 버전 그대로."""
    try:
        from . import colgap
        return colgap.door_spot(it, by_code, tol)
    except Exception:
        return None


def frameless_glass_word(it, d):
    """v60 (다)19: 창틀 없는 구간(X표)을 뺀 조각 규격 창의 유리 문구를 실제 결과(파생물량_부호별 유리 칸)대로.
    조각 합(고정창으로 정한 부호는 사양 글에 문 표기가 있어도, v62) / 조각 합 + 문짝 포함(차감 보류) / 조각 합 − 확인된 큰 틀 문짝(v62) / 재료 충돌·범위 미확인으로 미산출."""
    ev = getattr(it, "glass_review", None)
    if not (d or {}).get("유리"):
        ext = getattr(ev, "extent", None) or {}
        why = ext.get("why") or ""
        if (getattr(it, "frameless", None) or {}).get("conflict") and ("X표" in why or not why):
            why = "X표 충돌 구간의 재료 미확인"
        return ("조각 규격 창: 창호 면적은 조각 합, 유리 면적 미산출(" + (why[:80] or "유리 범위 미확인")
                + "), 코킹 길이는 W×H 기준이라 실제와 다름, 확인")
    if ev is not None and getattr(ev, "pieces_hold", False):
        from .glass_review import DOOR
        if getattr(ev, "door_out", 0):
            return (f"조각 규격 창: 유리 면적은 조각 합에서 확인된 문짝 유리 {ev.door_out:.2f}㎡ 를 뺀 값(조각 합산은 사용자 확정 {USER_DATE}, 문짝은 유리문_유리 시트), "
                    "코킹 길이는 W×H 기준이라 실제와 다름, 확인")
        if not ev.fixed and DOOR.search((ev.name or "") + (ev.glass or "")):
            return f"조각 규격 창: 유리 면적은 조각 합(조각 합산은 사용자 확정 {USER_DATE}, 문짝 유리 포함·차감 보류), 코킹 길이는 W×H 기준이라 실제와 다름, 확인"
    return f"조각 규격 창: 유리 면적은 조각 합(조각 합산은 사용자 확정 {USER_DATE}), 코킹 길이는 W×H 기준이라 실제와 다름, 확인"


def finalize_frameless_notes(items, derived):
    """v60 (다)19: apply_frameless 가 적어 둔 유리 문구(유리 결과를 알기 전)를 파생물량 결과대로 바꾼다. 반환: 바꾼 부호 수."""
    detail = {d["부호"]: d for d in ((derived or (None, []))[1] or [])}
    n = 0
    for it in items:
        p = getattr(it, "pieces", None) or {}
        old = p.get("_warn_txt")
        if "frame_checks" in p and p.get("glass_on") and not detail.get(it.code, {}).get("유리"):
            old = glass_warn(True)
            new = "조각 규격 창: 창호 면적은 조각 합, 유리 면적은 미산출(파생물량_부호별 참고), 코킹 길이는 W×H 기준이라 실제와 다름, 확인"
            p["_glass_word"] = new
            it.notes = [x.replace(old, new) if isinstance(x, str) else x for x in it.notes]
            n += 1
            continue
        if not p.get("frameless") or not old:
            continue
        new = frameless_glass_word(it, detail.get(it.code))
        p["_glass_word"] = new
        it.notes = [x.replace(old, new) if isinstance(x, str) else x for x in it.notes]
        n += 1
    return n


def apply_frameless(items, rules, failed=None):
    """v59 (나): 펼쳐 그린 그림의 창틀 없는 구간(X표)을 뺀 조각 규격(세 번째 출처). rules '일람표칸'.'창틀없는구간제외' 와
    '자료추정'.'조각규격' 이 둘 다 켜져 있을 때만. 폭·높이 칸과 수량은 그대로, 면적은 조각 합. 반환: 조각 규격을 붙인 부호 목록(꺼지면 None)."""
    from .glass_review import frameless, frameless_cfg, once_note, once_of, XF_NOTE
    from .bigframe_doors import on as big_on
    on, tol = frameless_cfg(rules)
    big = big_on(rules)
    R = (rules or {}).get("자료추정")
    it_on = isinstance(R, dict) and R.get("사용") and isinstance(R.get("조각규격"), dict) and R["조각규격"].get("사용", True)
    if not (on and it_on):
        return None
    area_on = bool(R["조각규격"].get("면적", True))
    g_on = glass_on(R)
    col_on = bool(((rules or {}).get("일람표칸", {}) or {}).get("기둥글구간제외", False))
    door_on = bool(((rules or {}).get("일람표칸", {}) or {}).get("다른부호문자리제외", False))
    by_code = {}
    for it in items:
        by_code.setdefault(it.code, it)
    out = []

    def one(it):
        sh, reg = getattr(it, "region_sheet", None), getattr(it, "region", None)
        if getattr(it, "pieces", None) or sh is None or not reg or not it.width or not it.height:
            return
        vb = getattr(it, "vbands", None)
        if getattr(it, "piece_hold", None) and (_step_off(it) or getattr(it, "b68_pieces", None) or isinstance(vb, dict) and vb.get("frames")):
            return                        # 네모가 아닌 창(띠마다 높이가 다름, 빈자리를 뺀 조각): 한 높이 조각으로 덮어 보류를 풀지 않는다
        r = frameless(sh, reg, it.width, it.height, tol, once=lambda: once_of(it, reg, big))
        if col_on and not (r and (r.get("mismatch") or r["excluded"] or r["conflict"])):
            # v67 (3): X표가 없어도 '기둥' 글이 적힌 창틀 없는 구간(colgap). 오류가 나면 이 부호는 앞 버전 그대로
            try:
                from . import colgap
                c_ = colgap.find(sh, reg, it.width, it.height, tol)
            except Exception:
                c_ = None
            if c_ and c_.get("hold"):
                it.notes.append("일람표 그림의 기둥 구간: " + c_["hold"] + ", 확인")
            elif c_ and c_.get("excluded"):
                r = c_
            elif c_ and c_.get("unsure"):
                it.notes.append("일람표 그림의 기둥 구간: " + "; ".join(dict.fromkeys(w for *_, w in c_["unsure"])) + " (창 크기에 포함한 채 둠), 확인")
            elif not c_ and not r and door_on and (d_ := _door_spot(it, by_code, tol)):
                r = d_
            elif not c_ and not r:
                try:
                    bn_ = colgap.blank_note(sh, reg, it.width, it.height, tol)
                except Exception:
                    bn_ = None
                if bn_:
                    it.notes.append(bn_)
                    it.blank_spans = bn_
        if ((rules or {}).get("일람표칸", {}) or {}).get("빈칸기둥구간제외") and not (r and (r.get("mismatch") or r.get("excluded") or r.get("conflict"))):
            # v68 p2 (2): 하위 치수·표시·틀선이 하나도 없는 구간. 오류가 나면 이 부호는 앞 동작 그대로
            try:
                from . import size_a68
                e_ = size_a68.empty_columns(sh, reg, it.width, it.height, tol=tol,
                                            min_w=rules["일람표칸"].get("빈칸기둥_최소폭", size_a68.MIN_W))
            except Exception:
                e_ = None
            if e_:
                r = e_
                it.notes = [n for n in it.notes if not str(n).startswith("일람표 그림의 가로 치수 구간 ")]
                it.blank_spans = None
        if r and r.get("mismatch"):
            # v59 보완 3: 총폭 ≠ 조각 합 + 뺀 구간 → 조각 규격 없이 후보 표시만(면적·유리는 그대로 W×H 쪽 판정)
            it.frameless = r
            it.notes.append("일람표 그림의 X표 구간: " + r["mismatch"] + " — 조각 규격을 내지 않음")
            return
        if not r or not (r["excluded"] or r["conflict"]):
            return
        it.frameless = r
        if r["conflict"]:
            # v60 (나)12: 재료 글 충돌(XF_NOTE)과 부호·지시선·같은 줄 판독 문제(XF_NOTE2)를 실제 사유대로
            heads = list(dict.fromkeys(w.split(': ', 1)[0] for *_, w in r["conflict"]))
            it.notes.append("일람표 그림의 X표 구간 " + "·".join(f"{int(round(v)):,}" for _, v, _ in r["conflict"])
                            + f" — {' / '.join(heads)}(창 크기에 포함한 채 둠: " + "; ".join(dict.fromkeys(w.split(': ', 1)[-1] for *_, w in r["conflict"])) + ")")
        if not r["excluded"]:
            return
        pcs = r["pieces"]
        col_ = r.get("kind") == "기둥글"
        bl_ = r.get("kind") == "빈칸"
        dr_ = r.get("kind") == "문자리"
        p = {"pieces": pcs, "spec": "+".join(f"{a}*{b}" for a, b in pcs), "area": sum(a * b for a, b in pcs) / 1e6,
             "src": (FL_SRC_DOOR.format(r["ref"]) if dr_ else FL_SRC_COL if col_ else FL_SRC_BLANK if bl_ else FL_SRC), "area_on": area_on, "glass_on": g_on, "frameless": True}
        it.pieces = p
        ex = "·".join(f"{int(round(e[4])):,}" for e in sorted(r["excluded"]))
        it.notes.append(f"일람표 전개 총폭 {it.width:,}. " + (f"다른 부호 {r['ref']}({r['ref_size'][0]:,}×{r['ref_size'][1]:,}, 따로 셈)의 문 자리" if dr_ else
                                                    f"창틀 없는 구간({'기둥 글' if col_ else '표시 없음' if bl_ else 'X표'})")
                        + f" {ex} 제외, 창호 유효 폭 합 {sum(a for a, _ in pcs):,} "
                        + ("(일람표 그림 기준. 그 문이 이 창 가운데 문인지 평면도에서 볼 것)" if dr_ else "(일람표 그림 기준. 평면도에서 벽·기둥인지 확인)")
                        + ("" if area_on else " — 'rules 조각규격.면적' 꺼짐: 창호 면적은 제외 전 총폭(W×H) 기준, 제외는 조각 규격 칸 표시만")
                        + ("; " + r["dup_note"] if r.get("dup") and r.get("dup_note") else
                           ("; 그림 줄 끝 너머에 이어 그린 조각 " + "·".join(f"{int(round(e[4])):,}" for e in r["dup"])
                            + " 은 다른 그림 줄의 첫(끝) 조각과 같은 값이라 한 번만 셈(총폭에도 없음)" if r.get("dup") else "")))
        txt = f"조각 규격 칸: {p['spec']} — {p['src']}. {MARK_FL_DOOR if dr_ else MARK_FL_COL if col_ else MARK_FL_BLANK if bl_ else MARK_FL}"
        if area_on:
            p["_warn_txt"] = glass_warn(g_on)          # v60 (다)19: 유리 결과가 나온 뒤 finalize_frameless_notes 가 실제 결과 문AA현장 바꿈
            txt += f". 조각 합 면적(산출기준 3절) {p['area']:.4f}㎡/개(W×H {it.width * it.height / 1e6:.4f}㎡ 아님). {glass_warn(g_on)}"
        else:
            txt += ". (rules '조각규격'.'면적' 꺼짐: 면적은 W×H)"
        it.notes.append(txt)
        out.append(it)
    for it in items:
        _cell(it, one, out, failed)
    for it in out:
        if getattr(it, "piece_hold", None):       # 지금 크기의 그림에서 새로 읽었으면 앞의 보류는 푼다
            del it.piece_hold
            it.notes = [x for x in it.notes if HOLD_MARK not in str(x)]
    for it in items:
        if (getattr(it, "twice", None) or {}).get("both"):
            once_note(it)                              # v62: 블록 안 같은 자리이지만 둘 다 센 구간(폭과 맞음). X표로 뺀 구간은 빼고 적으므로 다 정한 뒤에
    return out


def apply(items, R, failed=None):
    """rules '자료추정'.'조각규격' 이 켜져 있으면 부호마다 it.pieces 를 붙인다. 반환: 조각 규격을 붙인 부호 목록."""
    it_on = isinstance(R, dict) and R.get("사용") and isinstance(R.get("조각규격"), dict) and R["조각규격"].get("사용", True)
    if not it_on:
        return None
    area_on = bool(R["조각규격"].get("면적", True))
    g_on = glass_on(R)
    out = []
    hold_on = area_on and bool(R["조각규격"].get("폭불일치보류", True))

    def one(it):
        p = piece_spec(it, strict=hold_on)
        if p is None and area_on and getattr(it, "unfolded_blank", None):
            from .size_c68 import band_spec
            p = band_spec(it)
        if p is None and area_on:
            from . import frame_bands
            p = frame_bands.read(it, items)
        if p is None:
            why = stale(it) if hold_on else None
            if why:
                it.piece_hold = why
                it.notes.append(f"조각 폭이 지금 크기와 맞지 않아 {HOLD_MARK}({why}) → 도면에서 크기·모양 확인")
            return
        p["area_on"] = area_on
        p["glass_on"] = g_on
        it.pieces = p
        bp = getattr(it, "b68_pieces", None)
        if area_on and isinstance(bp, dict) and bp.get("full") and p["src"] == bp["src"]:
            # v68 q2: 띠 조각 커튼월의 폭 칸 = 그림 전체 폭. 창호주위코킹·충전도 같은 폭(직각으로 이어진 띠의 바깥 둘레는 전체 네모 둘레보다 짧을 수 없음)
            old, it.width = it.width, bp["full"]
            was = "는 한 띠의 폭" if bp.get("band") else " 에서 바꿈"
            it.notes.append(f"폭 칸은 그림 전체 폭 {it.width:,}(앞에 읽은 {old:,}{was}). 면적은 조각 합, 창호주위코킹·충전은 전체 폭 기준"
                            " — 계단 모양의 실제 둘레는 이보다 길 수 있음, 확인")
        txt = f"조각 규격 칸: {p['spec']} — {p['src']}. {MARK}"
        if area_on:
            # v56: 높이·폭이 비어 있어도 조각 규격 계산 전체가 멈추지 않게(W×H 비교 글만 바꿈)
            wh = (f"W×H {it.width * it.height / 1e6:.4f}㎡ 아님" if it.width and it.height else "W×H 는 폭 또는 높이가 비어 계산 못 함")
            txt += f". 조각 합 면적(산출기준 3절) {p['area']:.4f}㎡/개({wh}). {glass_warn(g_on)}"
        else:
            txt += ". (rules '조각규격'.'면적' 꺼짐: 면적은 W×H)"
        it.notes.append(txt)
        out.append(it)

    for it in items:
        _cell(it, one, out, failed)
    return out
