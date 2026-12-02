"""금속 ③ 방충망 1단계 (v34, 2026-11-30): 수량은 내지 않고, 방충망이 도면 어디에 어떻게 적혀 있는지 근거를 찾아 표시한다.

단위·세는 방법은 사용자 답 대기(질문모음 33~40). 조사 `docs/조사_방충망_2026-11-30.md`, 검토 `docs/검토_2026-11-30_철물3차_방충망.md` D·E절.

1단계 근거 줄 (엑셀 '방충망_근거'):
  - 읽은 도곽 글(모델공간, 블록·외부참조 안 글 포함)과 MULTILEADER 글(dxf_source.MLEADERS, 일반 texts 와 따로 읽음)에서
    '방충망' 을 찾는다. 원문은 그대로 둔다('방충망 없음', '취부불가', '(전창에 적용)' 등).
  - 근거 종류: 부호 칸(일람표 부속 철물 행의 부호 칸) / 그림 지시선(일람표 표 안, 부속 철물 칸 밖) / 공통 주기(일람표 표 밖 주기,
    여러 장에 되풀이되면 한 줄로 묶고 출처 장 수) / 상세도(제목에 '상세') / 기타 도면.
  - 'BIRD SCREEN'(새막이망)은 뺀다. 'SCREEN'·'ROLL SCREEN' 만 있는 글, 레이어·블록 이름은 근거가 아니라 '검색 단서' 로 따로 적는다.
  - 근거를 하나도 못 찾으면 0 이 아니라 '읽은 도면 범위에서 방충망 표기 미발견' 줄. 읽지 못한 파일·찾지 못한 외부참조·
    MULTILEADER 읽기 실패가 있으면 그 범위를 붙인다.
  - 연결된 부호는 부호 칸일 때만 적는다. 그림 지시선·공통 주기는 옆 부호에 배정하지 않는다.

2단계 부호별 칸 표기 (엑셀 '방충망_부호별'): 부호 칸에 방충망 글이 하나라도 있는 현장만.
  - schedule2._hw_row(위아래 가로 괘선으로 '부속 철물' 행, 좌우 세로 괘선으로 그 부호 칸)를 그대로 불러 칸 글을 읽는다.
    일람표 사양 글 묶음(spec_text)은 쓰지 않는다(L현장 AW-20·23 누락).
  - 상태: '칸에 표기 있음'(원문) / '칸에 표기 있음(제외·불가 문구)' / '판독한 칸에 방충망 글 없음' / '칸 판독 불가'.
  - 한 칸을 같이 쓰는 부호(L현장 CAW-1·2)는 한 원문에 부호 둘을 잇는다. 수량·합계·열리는 짝 수는 내지 않는다.
"""
import os
import re
import statistics

SCREEN_RE = re.compile(r"방\s*충\s*망")
BIRD_RE = re.compile(r"BIRD\s*-?\s*SCREEN", re.I)
CLUE_RE = re.compile(r"SCREEN", re.I)
NEG_RE = re.compile(r"없\s*음|불\s*가|제\s*외|미\s*설\s*치|설치\s*안\s*함|않")
DETAIL_TITLE = re.compile(r"상세")

KIND_CELL = "부호 칸"
KIND_CELL_UNK = "부호 칸(부호 못 가림)"
KIND_FIG = "그림 지시선"
KIND_NOTE = "공통 주기"
KIND_DETAIL = "상세도"
KIND_OTHER = "기타 도면"
KIND_OLD = "일람표(개정본 중복으로 쓰지 않은 파일)"
CLUE_TEXT = "검색 단서(글자)"
CLUE_LAYER = "검색 단서(레이어 이름)"
CLUE_BLOCK = "검색 단서(블록 이름)"
NOT_FOUND = "미발견"
NOT_FOUND_TEXT = "읽은 도면 범위에서 방충망 표기 미발견"

ST_YES = "칸에 표기 있음"
ST_YES_NEG = "칸에 표기 있음(제외·불가 문구)"
ST_NO = "판독한 칸에 방충망 글 없음"
ST_FAIL = "칸 판독 불가"

LAST = {}            # 마지막 결과 (확인용)


def S2_HW_SPLIT():
    """schedule2.HW_SPLIT 스위치(v35)를 그때그때 읽는다."""
    from .. import schedule2
    return getattr(schedule2, "HW_SPLIT", False)


def _norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def _key(s):
    return re.sub(r"[\s.。]", "", s or "")


def _frame_name(f):
    return f"{getattr(f, 'index', '?')} {(getattr(f, 'title', '') or '(제목 없음)').strip()}"


def _file_of(f):
    return getattr(f, "file", "") or os.path.basename(getattr(f, "source", "") or "")


def _pos(f, x, y):
    """화면좌표(x, y) → '도곽 왼쪽에서 %, 위에서 %' (금속_확인자리와 같은 표기, y 는 CAD 좌표로 적는다)."""
    try:
        x0, y0, x1, y1 = f.bounds
        px = (x - x0) / max(x1 - x0, 1e-9) * 100
        py = (y - y0) / max(y1 - y0, 1e-9) * 100
        return f"x={x:,.0f}, y={-y:,.0f} (도곽 왼쪽에서 {px:.0f}%, 위에서 {py:.0f}%)"
    except Exception:
        return f"x={x:,.0f}, y={-y:,.0f}"


def _in(box, x, y, pad=0.0):
    return box[0] - pad <= x <= box[2] + pad and box[1] - pad <= y <= box[3] + pad


# ---------------------------------------------------------------- 2단계: 부호 칸 ----

def _sheet_ctx(sheet, same, cache):
    """일람표 장 하나의 괘선·행 이름·글자 높이 (floor_metal._frame_row_cell 과 같은 방법)."""
    key = id(sheet)
    if key in cache:
        return cache[key]
    from ..cells import Lines
    from ..schedule2 import HWROW_RE
    hs = [(p.tag_box[3] - p.tag_box[1]) / 2.0 for p in same if p.tag_box[3] > p.tag_box[1]]
    h = statistics.median(hs) if hs else 1.0
    lines = Lines(sheet.segments, tol=h * 0.15) if getattr(sheet, "segments", None) else None
    min_x0 = min(p.tag_box[0] for p in same)
    labels = [t for t in sheet.texts if t.angle == 0 and HWROW_RE.match(re.sub(r"\s", "", t.text or ""))
              and lines is not None and t.x1 <= min_x0 + lines.tol] if lines is not None else []
    cache[key] = (lines, labels, h)
    return cache[key]


def _cell_box(lines, tt, labels, y_next, h):
    """schedule2._hw_row 가 읽는 칸의 경계(같은 계산). 반환 ((xl, y0, xr, y1), 행 이름 글자) 또는 (None, None)."""
    lab = [t for t in labels if tt.cy < t.cy < y_next]
    if not lab:
        return None, None
    lb = min(lab, key=lambda t: t.cy)
    tol = lines.tol
    ys = [y for y, a, b in lines.h if a - tol <= tt.cx <= b + tol]
    up = [y for y in ys if lb.cy - h * 4 < y < lb.cy - tol]
    dn = [y for y in ys if lb.cy + tol < y < lb.cy + h * 4]
    if not up or not dn:
        return None, lb
    y0, y1 = max(up), min(dn)
    xs = lines.v_at((y0 + y1) / 2, lb.x1 - tol, float("inf"))
    left = [x for x in xs if x <= tt.cx]
    right = [x for x in xs if x >= tt.cx]
    if not left or not right:
        return None, lb
    return (max(left), y0, min(right), y1), lb


def _lower_row_cell(lines, sheet, tt, labels, h, same, it):
    """(가) 바로 아래 '부속 철물' 행에 이 부호 칸이 없을 때, 그 아래 행 이름을 차례로 _hw_row 로 읽는다.
    찾은 칸의 가로 범위 안에, 이 부호보다 아래이고 그 행보다 위인 다른 부호가 있으면 버린다(남의 칸). 반환 (글, 칸, 행 이름) 또는 (None, None, None)."""
    from types import SimpleNamespace
    from ..schedule2 import _hw_row
    below = sorted([t for t in labels if t.cy > tt.cy], key=lambda t: t.cy)
    for lb in below[1:]:
        txt, st = _hw_row(lines, sheet, (None, None, None, tt), [lb], float("inf"), h)
        box, _ = _cell_box(lines, tt, [lb], float("inf"), h)
        if txt is None or box is None:
            continue
        others = [p for p in same if p is not it and box[0] < (p.tag_box[0] + p.tag_box[2]) / 2.0 < box[2]
                  and tt.cy + h < p.tag_box[3] - h / 2.0 < box[1]]
        if others:
            return None, None, None
        return txt, box, lb
    return None, None, None


def _sheet_table_cell(lines, sheet, h):
    """(나) 표 왼쪽이 아닌 자리의 '부속 철물' 행 이름이 장에 꼭 하나일 때, 그 이름 칸 바로 오른쪽 칸의 글. 반환 (글, 칸, 행 이름)."""
    from types import SimpleNamespace
    from ..schedule2 import HWROW_RE, _hw_row
    labs = [t for t in sheet.texts if t.angle == 0 and HWROW_RE.match(re.sub(r"\s", "", t.text or ""))]
    if len(labs) != 1:
        return None, None, None
    lb = labs[0]
    xs = [x for x in lines.v_at(lb.cy, lb.x1 - lines.tol, float("inf"))]
    if not xs:
        return None, None, None
    tt = SimpleNamespace(cx=xs[0] + h, cy=lb.cy - h * 0.5)
    txt, st = _hw_row(lines, sheet, (None, None, None, tt), [lb], float("inf"), h)
    box, _ = _cell_box(lines, tt, [lb], float("inf"), h)
    if txt is None or box is None:
        return None, None, None
    return txt, box, lb


def _band(lines, tt, labels, y_next, h):
    """부호 아래 첫 '부속 철물' 행의 위아래 가로 괘선 (세로 괘선은 보지 않음). 반환 (y0, y1, 행 이름) 또는 None."""
    lab = [t for t in labels if tt.cy < t.cy < y_next]
    if not lab:
        return None
    lb = min(lab, key=lambda t: t.cy)
    tol = lines.tol
    ys = [y for y, a, b in lines.h if a - tol <= tt.cx <= b + tol]
    up = [y for y in ys if lb.cy - h * 4 < y < lb.cy - tol]
    dn = [y for y in ys if lb.cy + tol < y < lb.cy + h * 4]
    if not up or not dn:
        return None
    return max(up), min(dn), lb


def _split_by_tags(out, peers, cache):
    """(다) 같은 줄 부호들의 칸을 부호 글자 자리로 나눈다: 부호 i 의 칸 = [부호 i 글자 왼끝 − h, 다음 부호 글자 왼끝 − h),
    단 그 사이(부호 글자 오른끝 + 3h 이후)에 행을 덮는 세로 괘선이 있으면 거기까지. 마지막 부호는 다음 세로 괘선까지.
    대상: 같은 줄 부호 둘 이상이 _hw_row 에서 한 칸으로 읽혔거나, 칸을 못 찾은 부호가 있는 줄. 나눈 칸마다 글을 다시 모은다."""
    from types import SimpleNamespace
    by_sheet = {}
    for r in out:
        if r["sheet"] is not None and getattr(r["item"], "tag_box", None) and getattr(r["item"], "layout", "") not in ("table", "doorlist"):
            by_sheet.setdefault(id(r["sheet"]), []).append(r)
    for sid, recs in by_sheet.items():
        sh = recs[0]["sheet"]
        if id(sh) not in cache:
            continue
        lines, labels, h = cache[id(sh)]
        if lines is None or not labels:
            continue
        rows = []
        for r in sorted(recs, key=lambda r: r["item"].tag_box[3]):
            cy = r["item"].tag_box[3] - h / 2.0
            for row in rows:
                if abs(row[0] - cy) <= h:
                    row[1].append(r)
                    break
            else:
                rows.append([cy, [r]])
        same = peers.get(sid, [])
        for cy, row in rows:
            if len(row) < 2:
                continue
            row.sort(key=lambda r: r["item"].tag_box[0])
            merged = any(sum(1 for o in row if o.get("group") is not None and o.get("group") == r.get("group")) >= 2 for r in row)
            failed = any(r["status"] == ST_FAIL and r["box"] is None and "괘선을 못 찾음" in r["why"] for r in row)
            if not (merged or failed):
                continue
            tb0 = row[0]["item"].tag_box
            tt = SimpleNamespace(cx=(tb0[0] + tb0[2]) / 2.0, cy=cy)
            nxt = [p.tag_box[3] - h / 2.0 for p in same if p.tag_box[3] - h / 2.0 > cy + h * 2]
            band = _band(lines, tt, labels, min(nxt) if nxt else float("inf"), h)
            if band is None:
                continue
            y0, y1, lb = band
            # 행이 부호 줄 전체에 걸쳐 같은 높이인지(다른 부호 자리에서도 같은 괘선) 확인
            ok = True
            for r in row[1:]:
                tb = r["item"].tag_box
                b2 = _band(lines, SimpleNamespace(cx=(tb[0] + tb[2]) / 2.0, cy=cy), labels, min(nxt) if nxt else float("inf"), h)
                if b2 is None or abs(b2[0] - y0) > lines.tol * 2 or abs(b2[1] - y1) > lines.tol * 2:
                    ok = False
            if not ok:
                continue
            vs = lines.v_at((y0 + y1) / 2, -float("inf"), float("inf"))
            # 글 하나가 나눌 자리(다음 부호 글자 왼끝 − h)를 가로지르면 한 칸을 같이 쓰는 것(L현장식 공용 칸)이다: 나누지 않는다
            cuts = [r["item"].tag_box[0] - h for r in row[1:]]
            if any(t.angle == 0 and y0 < t.cy < y1 and t.x0 < c < t.x1 for t in sh.texts for c in cuts):
                continue
            for i, r in enumerate(row):
                tb = r["item"].tag_box
                a = tb[0] - h
                if i + 1 < len(row):
                    b = row[i + 1]["item"].tag_box[0] - h
                    inner = [v for v in vs if tb[2] + 3 * h < v < b]
                    if inner:
                        b = min(inner)
                else:
                    inner = [v for v in vs if v > tb[2] + 3 * h]
                    if not inner:
                        continue
                    b = min(inner)
                got = sorted([t for t in sh.texts if t.angle == 0 and t is not lb and a < t.cx < b and y0 < t.cy < y1],
                             key=lambda t: (round(t.cy / h), t.cx))
                txt = _norm(" ".join(t.text.strip() for t in got))
                r["box"], r["text"] = (a, y0, b, y1), txt
                r["group"] = (sid, id(lb), round(a / max(lines.tol, 1e-9)), round(b / max(lines.tol, 1e-9)))
                r["status"] = (ST_YES_NEG if NEG_RE.search(txt) else ST_YES) if SCREEN_RE.search(txt) else ST_NO
                r["why"] = "칸 사이 세로 괘선이 없어 부호 글자 자리로 칸을 나눠 읽음 — 확인" + ("; 칸이 비어 있음" if not txt else "")


def code_cells(items):
    """일람표 부호마다 부속 철물 행의 그 부호 칸을 읽는다. 반환: [dict(item, status, text, box, sheet, why, group)]."""
    from types import SimpleNamespace
    from ..schedule2 import _hw_row
    out, cache = [], {}
    peers = {}
    for it in items:
        sh = getattr(it, "region_sheet", None)
        if sh is not None and getattr(it, "tag_box", None):
            peers.setdefault(id(sh), []).append(it)
    for it in items:
        if getattr(it, "sheet", "") == "(평면도에만)":
            continue
        sh, tb = getattr(it, "region_sheet", None), getattr(it, "tag_box", None)
        rec = {"item": it, "code": it.code, "sheet": sh, "status": ST_FAIL, "text": None, "box": None, "why": "", "frame": sh}
        out.append(rec)
        lay = getattr(it, "layout", "")
        if lay in ("table", "doorlist"):
            rec["why"] = "표 양식 일람표·문 목록 줄: 부속 철물 칸을 괘선으로 읽지 않음"
            continue
        if sh is None or not tb:
            rec["why"] = "일람표 그림 칸 정보 없음(부호 자리를 모름)"
            continue
        same = peers.get(id(sh), [it])
        try:
            lines, labels, h = _sheet_ctx(sh, same, cache)
        except Exception as ex:
            rec["why"] = f"괘선 읽기 실패({ex})"
            continue
        if lines is None:
            rec["why"] = "일람표 장에 괘선 없음"
            continue
        tt = SimpleNamespace(cx=(tb[0] + tb[2]) / 2.0, cy=tb[3] - h / 2.0)
        note = ""
        cell = getattr(it, "hw_cell", None) if S2_HW_SPLIT() else None
        if cell is not None and getattr(it, "hw_row", None) is not None:
            # v35: 일람표 읽기(schedule2)가 정한 칸을 그대로 쓴다(철물과 같은 경계·같은 공용 묶음). 세로 괘선 없는 칸 나누기도 거기서 함.
            box, lb = cell["box"], cell["label"]
            txt = it.hw_row
            rec["box"], rec["text"] = box, _norm(txt)
            rec["group"] = (id(sh), id(lb), round(box[0] / max(lines.tol, 1e-9)), round(box[2] / max(lines.tol, 1e-9)))
            if SCREEN_RE.search(txt):
                rec["status"] = ST_YES_NEG if NEG_RE.search(txt) else ST_YES
            else:
                rec["status"] = ST_NO
            notes = []
            if getattr(it, "hw_split_note", None) and cell.get("split"):
                notes.append("칸 사이 세로 괘선이 없어 위 두 행의 사양 열 정렬로 칸을 정해 읽음 — 확인")
            elif getattr(it, "hw_split_note", None):
                notes.append(it.hw_split_note)
            if not rec["text"]:
                notes.append("칸이 비어 있음")
            rec["why"] = "; ".join(notes)
            continue
        if not labels:
            # (나) 장 하나에 속성 표 하나: 표 왼쪽이 아닌 자리에 '부속 철물' 행 이름이 꼭 하나 있고, 그 오른쪽 칸 하나를 이 장의 부호가 같이 쓴다
            # (L현장 창호일람표-7: CAW-1·2 그림 아래 오른쪽 속성 표, 그림 V1_L현장_창호일람표7_CAW.png)
            txt, box, lb = _sheet_table_cell(lines, sh, h)
            if txt is None:
                rec["why"] = "이 일람표 장의 표 왼쪽에 '부속 철물/철물' 행 이름 없음"
                continue
            note = "이 장의 '부속 철물' 칸이 하나뿐(그림 밖 속성 표) → 이 장의 부호 모두에 같은 칸으로 이음 — 확인"
        else:
            nxt = [p.tag_box[3] - h / 2.0 for p in same if p.tag_box[3] - h / 2.0 > tt.cy + h * 2]
            y_next = min(nxt) if nxt else float("inf")
            try:
                txt, st = _hw_row(lines, sh, (None, None, None, tt), labels, y_next, h)
                box, lb = _cell_box(lines, tt, labels, y_next, h)
                if txt is None or box is None:
                    # (가) 그림이 두 행에 걸친 부호(L현장 AW-23): 바로 아래 행에는 그 자리에 칸이 없고 그 아래 '부속 철물' 행에 칸이 있다.
                    # 아래 행 이름을 차례로 보되, 찾은 칸 안(가로)과 부호~그 행 사이(세로)에 다른 부호가 없을 때만 쓴다.
                    txt, box, lb = _lower_row_cell(lines, sh, tt, labels, h, same, it)
                    if txt is not None:
                        note = "부호 바로 아래 행은 그림이 이어져 칸이 없어, 그 아래 '부속 철물' 행의 같은 세로 칸을 읽음(사이에 다른 부호 없음) — 확인"
            except Exception as ex:
                rec["why"] = f"칸 읽기 실패({ex})"
                continue
        if txt is None or box is None:
            rec["why"] = "부호 아래 '부속 철물' 행 또는 그 부호 칸의 괘선을 못 찾음"
            continue
        rec["box"], rec["text"] = box, _norm(txt)
        rec["group"] = (id(sh), id(lb), round(box[0] / max(lines.tol, 1e-9)), round(box[2] / max(lines.tol, 1e-9)))
        if SCREEN_RE.search(txt):
            rec["status"] = ST_YES_NEG if NEG_RE.search(txt) else ST_YES
        else:
            rec["status"] = ST_NO
            if not rec["text"]:
                note = "; ".join(s for s in (note, "칸이 비어 있음") if s)
        old = getattr(it, "hw_row", None)
        if note:
            rec["why"] = note
        if old is not None and _norm(old) != rec["text"]:
            rec["why"] = "; ".join(s for s in (rec["why"], f"일람표 읽기(schedule2)의 철물 칸 글과 다름: '{_norm(old)[:60]}'") if s)
    # (다) 칸 사이 세로 괘선이 없는 양식(G현장: 부호 글자가 자기 칸 왼쪽 끝에 있고, 반 장에 부호 둘이 괘선 없이 나란함).
    # _hw_row 가 같은 줄 부호 둘 이상을 한 칸으로 읽었거나(같은 칸 + 같은 줄) 칸을 못 찾았으면, 부호 글자 자리로 칸을 나눠 다시 읽는다.
    # v35 HW_SPLIT: 칸 나누기는 schedule2._hw_resolve 가 한 번만 한다(철물·방충망이 같은 결과를 씀). 끄면 v34 처럼 여기서 나눔.
    if not S2_HW_SPLIT():
        _split_by_tags(out, peers, cache)
    # 같은 칸을 쓰는 부호 묶기
    grp = {}
    for r in out:
        if r.get("group") is not None:
            grp.setdefault(r["group"], []).append(r["code"])
    for r in out:
        g = r.get("group")
        r["peers"] = [c for c in grp.get(g, []) if c != r["code"]] if g is not None else []
    return out


# ---------------------------------------------------------------- 1단계: 근거 줄 ----

def _ml_by_frame(frames):
    """dxf_source.MLEADERS 의 글을 도곽에 나눈다 (같은 파일, 글자 자리를 품은 가장 작은 도곽). 도곽 밖은 (None, m)."""
    from .. import dxf_source as ds
    by_src = {}
    for f in frames:
        by_src.setdefault(getattr(f, "source", None), []).append(f)
    out = []
    for src, fs in by_src.items():
        for m in ds.MLEADERS.get(src, []) or []:
            cand = [f for f in fs if getattr(f, "bounds", None) and _in(f.bounds, m["x"], m["y"])]
            f = min(cand, key=lambda f: (f.bounds[2] - f.bounds[0]) * (f.bounds[3] - f.bounds[1])) if cand else None
            out.append((f, fs[0], m))
    return out


def screen_evidence(frames, items, kinds, plan_counts=None, skipped_files=None):
    """반환 dict: rows(근거·단서 줄), codes(부호별 줄 또는 None), counts, scope(범위 글), metal_row(금속물량 한 줄)."""
    from .. import dxf_source as ds
    sched_ids = {id(f) for f in (kinds.get("schedule") or [])}
    old_files = set(kinds.get("old_revision") or [])

    cells = code_cells(items)
    by_sheet = {}
    for r in cells:
        if r["sheet"] is not None:
            by_sheet.setdefault(id(r["sheet"]), []).append(r)
    ext = {}            # 일람표 도곽 → 표 범위(부호 자리·그림 칸·부속 철물 칸을 다 품는 상자)
    regions = {}
    for it in items:
        sh = getattr(it, "region_sheet", None)
        if sh is None:
            continue
        bx = [b for b in (getattr(it, "tag_box", None), getattr(it, "region", None)) if b]
        for b in bx:
            e = ext.get(id(sh))
            ext[id(sh)] = (min(b[0], e[0]), min(b[1], e[1]), max(b[2], e[2]), max(b[3], e[3])) if e else tuple(b)
        if getattr(it, "region", None):
            regions.setdefault(id(sh), []).append((it.region, it.code))
    for r in cells:
        if r["box"] is not None:
            b, e = r["box"], ext.get(id(r["sheet"]))
            ext[id(r["sheet"])] = (min(b[0], e[0]), min(b[1], e[1]), max(b[2], e[2]), max(b[3], e[3])) if e else tuple(b)

    # 부호 칸 근거: 방충망 글이 든 칸마다 한 줄 (같은 칸을 쓰는 부호는 한 줄에)
    rows, done_groups = [], set()
    for r in cells:
        if r["status"] not in (ST_YES, ST_YES_NEG):
            continue
        g = r.get("group")
        if g in done_groups:
            continue
        done_groups.add(g)
        codes = [r["code"]] + list(r["peers"])
        b = r["box"]
        rows.append({"종류": KIND_CELL, "파일": _file_of(r["frame"]), "도곽": _frame_name(r["frame"]),
                     "위치": _pos(r["frame"], (b[0] + b[2]) / 2, (b[1] + b[3]) / 2) + " (부속 철물 행의 부호 칸)",
                     "원문": r["text"], "부호": ", ".join(codes), "출처": "1곳",
                     "비고": ("제외·불가 문구가 같은 칸에 있음" if r["status"] == ST_YES_NEG else "")})

    excluded = 0
    notes = {}           # 공통 주기 묶음: 정규화 글 → dict
    grouped = {}         # 상세도·기타·단서 글: (종류, 파일, 도곽 번호, 정규화 글) → dict

    def classify(f, x, y, is_ml):
        if id(f) in sched_ids or (getattr(f, "file", "") in old_files and _sched_like(f)):
            if getattr(f, "file", "") in old_files and id(f) not in sched_ids:
                return KIND_OLD, ""
            inbox = [r for r in by_sheet.get(id(f), []) if r["box"] is not None and _in(r["box"], x, y)]
            if any(r["status"] in (ST_YES, ST_YES_NEG) for r in inbox):
                return KIND_CELL, inbox[0]["code"]
            if inbox:
                return KIND_FIG, "부속 철물 칸 안인데 칸 글 읽기(가로 글만)에 안 잡힘 — 확인"
            e = ext.get(id(f))
            if e is not None and _in(e, x, y) and any(abs(y - lb.cy) <= 2 * max(lb.y1 - lb.y0, 1e-9) for lb in _row_labels(f)):
                return KIND_CELL_UNK, "부속 철물 행 안이지만 어느 부호 칸인지 못 가림(부호에 배정하지 않음)"
            if e is not None and _in(e, x, y):
                inreg = [c for b, c in regions.get(id(f), []) if _in(b, x, y)]
                return KIND_FIG, ("그림 칸 안" if inreg else "표 안, 부속 철물 칸 밖")
            return KIND_NOTE, ""
        if DETAIL_TITLE.search(getattr(f, "title", "") or ""):
            return KIND_DETAIL, ""
        return KIND_OTHER, ""

    def add(f, x, y, text, is_ml, ml=None):
        nonlocal excluded
        if SCREEN_RE.search(text):
            kind, extra = classify(f, x, y, is_ml)
            if kind == KIND_CELL:
                return                      # 위의 부호 칸 줄에 이미 들어 있다
            tag = " (MULTILEADER)" if is_ml else ""
            end = ""
            if ml and ml.get("ends"):
                end = "리더 끝 " + ", ".join(f"x={a:,.0f}, y={-b:,.0f}" for a, b in ml["ends"][:3])
            if kind == KIND_NOTE:
                k = _key(text)
                d = notes.setdefault(k, {"종류": KIND_NOTE + tag, "원문": _norm(text), "frames": [], "first": (f, x, y), "n": 0})
                d["n"] += 1
                if (getattr(f, "source", ""), getattr(f, "index", "")) not in [(getattr(a, "source", ""), getattr(a, "index", "")) for a in d["frames"]]:
                    d["frames"].append(f)
                return
            if kind in (KIND_FIG, KIND_CELL_UNK):
                rows.append({"종류": kind + tag, "파일": _file_of(f), "도곽": _frame_name(f), "위치": _pos(f, x, y),
                             "원문": _norm(text), "부호": "", "출처": "1곳",
                             "비고": "; ".join(s for s in (extra + ("" if kind == KIND_CELL_UNK else " (옆 부호에 배정하지 않음)"), end, "제외 문구" if NEG_RE.search(text) else "") if s)})
                return
            k = (kind + tag, _file_of(f), getattr(f, "index", ""), _key(text))
            d = grouped.setdefault(k, {"종류": kind + tag, "f": f, "x": x, "y": y, "원문": _norm(text), "n": 0, "end": end})
            d["n"] += 1
            return
        if BIRD_RE.search(text):
            excluded += 1
            return
        if CLUE_RE.search(text):
            k = (CLUE_TEXT + (" (MULTILEADER)" if is_ml else ""), _file_of(f), getattr(f, "index", ""), _key(text))
            d = grouped.setdefault(k, {"종류": k[0], "f": f, "x": x, "y": y, "원문": _norm(text), "n": 0, "end": ""})
            d["n"] += 1

    for f in frames:
        for t in getattr(f, "texts", []) or []:
            s = t.text or ""
            if SCREEN_RE.search(s) or CLUE_RE.search(s):
                add(f, t.cx, t.cy, s, False)
    outside = []
    for f, f0, m in _ml_by_frame(frames):
        if f is None:
            if SCREEN_RE.search(m["text"]) or CLUE_RE.search(m["text"]):
                outside.append((f0, m))
            continue
        add(f, m["x"], m["y"], m["text"], True, m)
    for f0, m in outside:
        if BIRD_RE.search(m["text"]) and not SCREEN_RE.search(m["text"]):
            excluded += 1
            continue
        kind = (KIND_OTHER if SCREEN_RE.search(m["text"]) else CLUE_TEXT) + " (MULTILEADER, 도곽 밖)"
        rows.append({"종류": kind, "파일": _file_of(f0), "도곽": "(도곽 밖)", "위치": f"x={m['x']:,.0f}, y={-m['y']:,.0f}",
                     "원문": _norm(m["text"]), "부호": "", "출처": "1곳", "비고": ""})

    for d in notes.values():
        f, x, y = d["first"]
        fs = d["frames"]
        files = sorted({_file_of(a) for a in fs})
        rows.append({"종류": d["종류"], "파일": files[0] if len(files) == 1 else f"{len(files)}개 파일: " + ", ".join(files[:4]),
                     "도곽": ", ".join(_frame_name(a) for a in fs[:6]) + (" …" if len(fs) > 6 else ""),
                     "위치": "첫 장: " + _pos(f, x, y), "원문": d["원문"], "부호": "",
                     "출처": f"{len(fs)}장" + (f" ({d['n']}곳)" if d["n"] != len(fs) else ""),
                     "비고": "일람표 표 밖 주기 — 부호에 배정하지 않음" + ("; 제외 문구" if NEG_RE.search(d["원문"]) else "")})
    clue_rows = []
    for (kind, fn, idx, _), d in grouped.items():
        r = {"종류": d["종류"], "파일": fn, "도곽": _frame_name(d["f"]), "위치": _pos(d["f"], d["x"], d["y"]),
             "원문": d["원문"], "부호": "", "출처": f"{d['n']}곳", "비고": d["end"]}
        (clue_rows if kind.startswith("검색 단서") else rows).append(r)

    # 레이어·블록 이름 단서, 읽은 범위
    srcs = []
    for f in frames:
        s = getattr(f, "source", None)
        if s and s not in srcs:
            srcs.append(s)
    file_of_src = {}
    for f in frames:
        file_of_src.setdefault(getattr(f, "source", None), _file_of(f))
    ml_fail, x_miss = [], []
    for s in srcs:
        info = ds.SCREEN_INFO.get(s) or {}
        fn = file_of_src.get(s) or os.path.basename(s)
        for L in info.get("layers", []):
            clue_rows.append({"종류": CLUE_LAYER, "파일": fn, "도곽": "-", "위치": "-", "원문": L, "부호": "", "출처": "-",
                              "비고": "레이어 표의 이름(그 레이어에 그려진 것이 무엇인지는 확인하지 않음)"})
        for B in info.get("blocks", []):
            clue_rows.append({"종류": CLUE_BLOCK, "파일": fn, "도곽": "-", "위치": "-", "원문": B, "부호": "", "출처": "-",
                              "비고": "블록 정의 이름"})
        if info.get("ml_fail"):
            ml_fail.append(f"{fn}" + (f" (MULTILEADER {info['ml_fail']}개 읽기 실패)" if info["ml_fail"] > 0 else " (MULTILEADER 목록 만들기 실패)"))
        elif s not in ds.SCREEN_INFO:
            ml_fail.append(f"{fn} (MULTILEADER 읽은 기록 없음)")
        for x in info.get("xref_missing", []):
            x_miss.append(f"{fn}: {x}")
    unread = list(getattr(plan_counts, "unread_files", None) or []) if plan_counts is not None else []
    scope = [f"읽은 범위: DXF {len(srcs)}개 파일, 도곽 {len(frames)}장의 모델공간 글(블록·외부참조 안 글 포함)과 MULTILEADER 글. "
             "종이공간(배치)·도곽 밖 글은 보지 않음"]
    if unread:
        scope.append(f"읽지 못한 파일 {len(unread)}개: " + ", ".join(unread[:8]) + (" …" if len(unread) > 8 else ""))
    if skipped_files:
        scope.append(f"이름으로 뺀 파일 {len(skipped_files)}개(구조·설비 등): " + ", ".join(list(skipped_files)[:8]) + (" …" if len(skipped_files) > 8 else ""))
    if x_miss:
        scope.append(f"찾지 못한 외부참조 {len(x_miss)}개(그 부분 글은 못 읽음): " + ", ".join(x_miss[:8]) + (" …" if len(x_miss) > 8 else ""))
    if ml_fail:
        scope.append("MULTILEADER 미확인: " + ", ".join(ml_fail[:8]) + (" …" if len(ml_fail) > 8 else ""))
    if excluded:
        scope.append(f"뺀 글: BIRD SCREEN {excluded}곳(새막이망, 방충망 아님)")
    scope_txt = " / ".join(scope)

    n_ev = len(rows)
    if not rows:
        rows.append({"종류": NOT_FOUND, "파일": "-", "도곽": "-", "위치": "-", "원문": NOT_FOUND_TEXT, "부호": "", "출처": "-",
                     "비고": scope_txt})
    order = {KIND_CELL: 0, KIND_CELL_UNK: 0.5, KIND_FIG: 1, KIND_NOTE: 2, KIND_DETAIL: 3, KIND_OTHER: 4, KIND_OLD: 5}
    rows.sort(key=lambda r: order.get(r["종류"].split(" (")[0], 6))
    rows += clue_rows

    by_kind = {}
    for r in rows[:n_ev] if n_ev else []:
        k = r["종류"]
        by_kind[k] = by_kind.get(k, 0) + 1

    # 2단계 부호별: 부호 칸에 방충망 글이 있는 현장만
    codes = None
    if any(r["status"] in (ST_YES, ST_YES_NEG) for r in cells):
        codes = []
        for r in cells:
            codes.append({"부호": r["code"], "도곽": _frame_name(r["frame"]) if r["frame"] is not None else "-",
                          "상태": r["status"], "원문": r["text"] if r["text"] is not None else "",
                          "같은 칸": ", ".join(r["peers"]), "비고": r["why"]})
    cnt = {"근거": n_ev}
    if codes is not None:
        cnt["있음"] = sum(1 for r in codes if r["상태"] in (ST_YES, ST_YES_NEG))
        cnt["없음"] = sum(1 for r in codes if r["상태"] == ST_NO)
        cnt["불가"] = sum(1 for r in codes if r["상태"] == ST_FAIL)

    if n_ev:
        basis = f"표기 {n_ev}곳: " + ", ".join(f"{k} {v}" for k, v in by_kind.items())
        if codes is not None:
            basis += f" (부호별 칸: 표기 있음 {cnt['있음']}, 글 없음 {cnt['없음']}, 판독 불가 {cnt['불가']})"
        basis += " / 수량은 세는 방법 확인 뒤 → 방충망_근거" + (", 방충망_부호별" if codes is not None else "") + " 시트"
    else:
        basis = f"{NOT_FOUND_TEXT} ({scope_txt}) / 수량은 세는 방법 확인 뒤"
    if clue_rows:
        basis += f" / 검색 단서 {len(clue_rows)}개(SCREEN 글·레이어·블록 이름, 근거 아님)"
    res = {"rows": rows, "n_evidence": n_ev, "codes": codes, "counts": cnt, "scope": scope_txt, "by_kind": by_kind,
           "metal_row": ("방충망", "방충망", "", None, None, "", None, basis)}
    LAST.clear()
    LAST.update(res)
    return res


_ROWLAB = {}


def _row_labels(f):
    """도곽 안 '부속 철물/철물' 행 이름 글자 (위치 상관없이)."""
    if id(f) not in _ROWLAB:
        from ..schedule2 import HWROW_RE
        _ROWLAB[id(f)] = (f, [t for t in getattr(f, "texts", []) or [] if t.angle == 0 and HWROW_RE.match(re.sub(r"\s", "", t.text or ""))])
    return _ROWLAB[id(f)][1]


def _sched_like(f):
    try:
        from ..frames import classify
        return classify(f) == "schedule"
    except Exception:
        return False
