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


def screen_evidence(frames, items, kinds, plan_counts=None, skipped_files=None, jaryo=None):
    """반환 dict: rows(근거·단서 줄), codes(부호별 줄 또는 None), counts, scope(범위 글), metal_row(금속물량 한 줄),
    v45: metal_rows(금속물량 줄 목록), qty(3단계 수량 결과 또는 None), qty_cols(부호별 시트에 더할 칸 이름 또는 None).
    jaryo = rules '자료추정'. 그 안 '방충망' 이 꺼져 있으면 v44 와 같은 결과(metal_rows = [metal_row])."""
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
    if (screen_rule(jaryo) or {}).get("표제란띠_주기"):        # v68: 일람표 장 오른쪽 표제란 띠의 NOTE 는 그 장의 주기
        from .screen_note68 import band_texts
        from .screen_note68 import all_line
        for f, t in band_texts(frames, sched_ids, getattr(ds, "SCREEN_TEXTS", {})):
            # 도곽 밖 띠에서는 공통 주기 문장만 받는다(옆 상세도·표의 방충망 글이 붙지 않게)
            if SCREEN_RE.search(t.text or "") and (all_line(t.text) or NOTE_TARGET_RE.search(t.text or "")):
                add(f, t.cx, t.cy, t.text, False)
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
    metal_row = ("방충망", "방충망", "", None, None, "", None, basis)
    metal_rows, qcols = [metal_row], None
    qres = screen_quantity(items, cells, rows[:n_ev] if n_ev else [], plan_counts, jaryo) if screen_rule(jaryo) is not None else None
    if qres is not None:
        if qres["mode"] is not None:
            metal_rows = quantity_rows(qres, basis.replace("수량은 세는 방법 확인 뒤 → ", "근거 시트: "))
            outer = bool(qres.get("outline"))
            qcols = QTY_COLS_OUTER if outer else QTY_COLS
            if outer:
                # v52: 장마다 바깥벽 대조 줄을 근거 줄 뒤(검색 단서 앞)에. 근거 수(n_evidence)에는 넣지 않는다
                rows[n_ev:n_ev] = outline_rows(qres)
            if codes is None:
                # 공통 주기 현장: 부호별 시트가 없었다 → 대상 창 부호로 새로 만든다(칸 글은 없음)
                codes = []
                for c, rec in qres["recs"].items():
                    it_ = next((x for x in items if x.code == c), None)
                    f_ = getattr(it_, "region_sheet", None)
                    codes.append({"부호": c, "도곽": _frame_name(f_) if f_ is not None else "-", "상태": "공통 주기 대상(부호 칸 글 없음)",
                                  "원문": "", "같은 칸": "", "비고": "공통 주기: " + (qres["note"] or "")[:60]})
            for r in codes:
                r["_qty"] = _rec_cols(qres["recs"].get(r["부호"]), outer)
                if r["부호"] not in qres["recs"]:
                    r["_qty"][-2] = QS_NONE
        elif n_ev:
            metal_rows = [metal_row[:7] + (basis + " / 방충망 ㎡(자료 추정 기준)는 내지 않음: 부호 칸 표기나 '외부 개폐창' 공통 주기가 없음"
                                           "(그림 지시선·상세도·기타 표기만 — 이번 범위 밖)",)]
    res = {"rows": rows, "n_evidence": n_ev, "codes": codes, "counts": cnt, "scope": scope_txt, "by_kind": by_kind,
           "metal_row": metal_rows[0], "metal_rows": metal_rows, "qty": qres, "qty_cols": qcols}
    if qres is not None and qres.get("outline"):
        o_ = [r for r in qres["recs"].values() if r.get("outer")]
        n_ok = sum(1 for r in o_ if r["outer"]["ok"])
        res["qty_note_tail"] = ("공통 주기('외부에 면한 개폐창문은 방충망 설치')는 창호평면도의 벽·창 레이어 선으로 부호 자리마다 바깥벽 창인지 대조해 "
                                f"'바깥벽 대조' 칸에 적었다(전 자리 바깥 {n_ok}부호, 그 밖 {len(o_) - n_ok}부호). 대조는 표시만 하고 수량은 바꾸지 않아 전부 후보다"
                                "(문턱값은 R현장그림으로 정한 값이고 다른 현장에서 검증하지 않음).")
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


# ---------------------------------------------------------------- 3단계: 수량(㎡), v45 자료 추정 기준 ----
# 조사 docs/조사_v45_방충망/조사.md 6절, 검토 docs/검토_2026-12-08_방충망.md, 주 세션 지시(2026-12-09)로 좁힌 범위.
# 방충망 ㎡ = Σ(열리는 짝 폭 × 높이, 일람표 그림의 치수) × 평면도 수량. 확정은 아래가 전부 맞을 때만, 하나라도 아니면 후보 또는 빈칸+표시:
#   - 그 부호 칸에 방충망 글(제외·불가 문구 없음). 공통 주기형('외부에 면한 개폐창문은 방충망 설치')은 평면도 바깥벽과 대조하지 않았으므로 전부 후보.
#   - 문 부호가 아님(문 부호에 방충망 글이 있으면 자동 제외하지 않고 확인 대상 후보), 그림 외곽을 찾음, 짝마다 폭·높이 치수(takeoff.sashes 의 네 조건).
#   - 문짝이 아님: 바닥까지 닿는 1,500 이상 짝 + 그 부호 사양에 DOOR 유리 표기 = 제외, 둘 중 하나만 = 후보.
#   - 평면도 수량에 수량 경고가 없음(견적서 초안이 수량을 비우는 '보류' 표시: 층별 적용 확인 필요, 잠정 수량 등) → 있으면 후보, 경고 글을 옮긴다.
#   - 열림 표시가 없으면 고정창으로 단정하지 않고 빈칸 + '열리는 짝을 그림에서 못 찾음(미서기일 수 있음)'.
SCREEN_BASIS_HEAD = "자료 추정 기준"
NOTE_TARGET_RE = re.compile(r"외부.{0,12}(?:개폐|열리|여닫)")
WIN_CODE_RE = re.compile(r"^(?:AW|PW|CW|CAW|SSW|SW|W|AL)$")        # 공통 주기 현장의 창 부호(조사 6절과 같은 목록, 문 부호 제외)
DOOR_TYPE_RE = re.compile(r"D$|^D|DOOR")
DOOR_GLASS_RE = re.compile(r"DOOR\s*[:：]|\(\s*DOOR\s*\)|(?<![가-힣A-Za-z])문\s*[:：]", re.I)
# v67: '여닫이 문 T10 강화유리'·'출입문 10T 유리'·'문 T10 강화유리'. 두께 바로 뒤에 유리 낱말이 있어야 한다('창문'·'문틀'·'문짝 없음'·'문 T1.6 철판' 은 아니다)
# '창/문 24T 유리'·'창 및 문 …' 처럼 창과 문이 같이 쓰는 글, '문 2T 철판 24T 유리' 처럼 두께와 유리 사이에 다른 숫자나 줄바꿈이 있는 글도 아니다
_SHARED = "".join(f"(?<!{a}{b}{c}{d})" for a in ("창", "창호") for b in ("", " ") for c in ("[/·,&]", "및", "과", "와") for d in ("", " "))
DOOR_GLASS_NAMED_RE = re.compile(_SHARED + r"(?:(?<![가-힣A-Za-z])(?:(?:외|양)\s?)?(?:여닫이\s?)?문|(?<![가-힣])(?:(?:외|양)\s?)?여닫이\s?문|(?<![가-힣])출입\s?문)"
                                 r"[ \t]*(?:T\s?[=.]?\s?(?:[4-9]|[1-5]\d)|(?:[4-9]|[1-5]\d)\s?T)(?![\d.])(?:(?!\d\s?T|T\s?\d|철판|강판|판넬|패널)[^,/+\r\n]){0,10}?유리")

QS_OK = "확정"
QS_PART = "일부 확정"
QS_CAND = "후보"
QS_BLANK = "빈칸·확인"
QS_EXCL = "제외"
QS_NONE = "대상 아님"


def screen_rule(R):
    """rules '자료추정'.'방충망' 설정(꺼져 있으면 None)."""
    if not isinstance(R, dict) or not R.get("사용"):
        return None
    r = R.get("방충망")
    if not isinstance(r, dict) or not r.get("사용", True):
        return None
    return r


def _fmt(v):
    return f"{v:,.2f}".rstrip("0").rstrip(".") if v is not None else ""


def _qty_flags(items, plan_counts):
    """부호마다 견적서 초안과 같은 분류(estimate_out.classify_window)로 수량 경고를 가린다. 창호물량 '메모'·교차검증 칸과 같은 글을 만든다.
    반환 {부호: (상태, 보류 글들, 확인 글들)}."""
    from collections import Counter
    from ..estimate_out import ESTIMATE_BASIS, classify_window
    from .. import report as RP
    try:
        cc = RP.cross_check(items, plan_counts, [])
    except Exception:
        cc = {}
    hits = getattr(plan_counts, "elev_hits", {}) or {}
    tpls = getattr(plan_counts, "elev_templates", set()) or set()
    alt = getattr(plan_counts, "alt", None) or {}
    out = {}
    for it in items:
        tot, st, memo = cc.get(it.code, (None, "", ""))
        basis = getattr(it, "qty_basis", "") or ""
        is_door = bool(re.search(r"D$|DOOR|^D", it.type or "")) or getattr(it, "layout", "") == "doorlist"
        vf = ""
        try:
            if getattr(it, "layout", "") == "doorlist":
                vf = "검산 못 함: 문 일람표의 줄 수로 낸 수량(평면도에서 다시 세지 않음)"
            elif is_door:
                a2 = alt.get(it.code)
                vf = ("검산 못 함: 평면도에 부호 없음" if not a2 and not tot else
                      f"확정: 두 번째 집계도 {a2}" if a2 == it.qty else f"사람이 볼 것: 두 번째 집계 {a2} ≠ 채택 {it.qty:g}" if it.qty is not None else "")
            elif it.code in tpls:
                vf = RP._elev_verify(it, len(hits.get(it.code, [])), basis)
        except Exception:
            vf = ""
        texts = ["; ".join(it.notes), str(st or ""), basis, str(memo or ""), vf]
        out[it.code] = classify_window([ESTIMATE_BASIS.sub("", t) for t in texts], it.qty)
    return out


def _item_text(it):
    return " ".join(x for x in (getattr(it, "glass", "") or "", getattr(it, "frame", "") or "", getattr(it, "spec_text", "") or "") if x)


def _sizes_text(lst):
    """[(w, h)] → '1,150×600 ×7, 1,100×600 ×2' (모르는 값은 ?)."""
    order, cnt = [], {}
    for w, h in lst:
        k = (w, h)
        if k not in cnt:
            order.append(k)
            cnt[k] = 0
        cnt[k] += 1
    return ", ".join(f"{(f'{w:,}' if w else '?')}×{(f'{h:,}' if h else '?')}" + (f" ×{cnt[(w, h)]}" if cnt[(w, h)] > 1 else "") for w, h in order)


def screen_quantity(items, cells, rows, plan_counts, R):
    """3단계 수량. 반환 dict 또는 None(규칙이 꺼짐):
    mode('부호 칸'/'공통 주기'/None), recs{부호: dict}, conf(확정 ㎡), cand(후보 ㎡), n_conf, n_cand, n_blank, note(공통 주기 원문)."""
    r = screen_rule(R)
    if r is None:
        return None
    from .. import sashes as SA
    P = SA.params(r)
    by_cell = {c["code"]: c for c in cells}
    cell_mode = any(c["status"] in (ST_YES, ST_YES_NEG) for c in cells)
    note = next((x["원문"] for x in rows if str(x.get("종류", "")).startswith(KIND_NOTE) and NOTE_TARGET_RE.search(x.get("원문") or "")), None)
    every = None
    if not note and r.get("모든개폐창_주기"):        # v68: '모든 … 개폐창' 주기
        from .screen_note68 import all_note
        note = every = all_note(rows, KIND_NOTE)
    mode = KIND_CELL if cell_mode else (KIND_NOTE if note else None)
    res = {"mode": mode, "recs": {}, "conf": 0.0, "cand": 0.0, "n_conf": 0, "n_cand": 0, "n_blank": 0, "n_excl": 0,
           "note": note, "basis": r.get("근거") or "", "rule": r}
    if mode is None:
        return res
    try:
        flags = _qty_flags(items, plan_counts)
    except Exception as ex:
        flags = {}
        res["flag_fail"] = f"수량 경고 읽기 실패({type(ex).__name__}) — 모든 부호를 후보로"
    outl = None
    res["every"] = bool(every) and mode == KIND_NOTE
    if res["every"]:
        from .screen_note68 import LIMIT
        res["every"] = not LIMIT.search(every)
    if mode == KIND_NOTE and not res["every"]:
        # v52: 공통 주기형 — 평면도 부호 자리가 바깥벽 창인지 표시만 한다(수량은 계속 후보). '바깥벽_대조' 를 끄면 v51 과 같다
        from . import screen_outline as SO
        OP = SO.params(r.get("바깥벽_대조"))
        if OP is not None:
            targets = {it.code for it in items if getattr(it, "sheet", "") != "(평면도에만)"
                       and getattr(it, "layout", "") not in ("table", "doorlist")
                       and not DOOR_TYPE_RE.search(it.type or "") and WIN_CODE_RE.match(it.type or "")}
            try:
                outl = SO.judge(getattr(plan_counts, "plan_frames", None) or [], targets, plan_counts, OP)
            except Exception as ex:
                outl = {"frames": [], "codes": {}, "fail": f"바깥벽 대조 실패({type(ex).__name__})"}
            outl["P"] = OP
            res["outline"] = outl
    for it in items:
        if getattr(it, "sheet", "") == "(평면도에만)" or getattr(it, "layout", "") in ("table", "doorlist"):
            continue
        c = by_cell.get(it.code) or {}
        is_door = bool(DOOR_TYPE_RE.search(it.type or ""))
        if mode == KIND_CELL:
            if c.get("status") not in (ST_YES, ST_YES_NEG):
                continue
        else:
            if is_door or not WIN_CODE_RE.match(it.type or ""):
                continue
        rec = {"부호": it.code, "상태": QS_NONE, "짝": [], "conf": None, "cand": None, "why": [], "flag": [], "q": it.qty,
               "층 근거": (getattr(it, "qty_basis", "") or "")}
        res["recs"][it.code] = rec
        if mode == KIND_CELL and c.get("status") == ST_YES_NEG:
            rec["상태"] = QS_EXCL
            rec["why"].append(f"칸에 제외·불가 문구('{(c.get('text') or '')[:40]}') — 방충망을 달지 않는 것으로 읽음")
            rec["excl_why"] = rec["why"][-1]
            res["n_excl"] += 1
            continue
        code_cand = []                                  # 부호 전체를 후보로 돌리는 까닭
        if mode == KIND_NOTE and outl is not None:
            oc = _outer_summary(it, outl)
            rec["outer"] = oc
            limited = bool(r.get("공통주기_바깥벽_수량")) and any(       # 주기에 제외·일부 조건이 있으면 올리지 않음
                re.search(r"제\s*외|일\s*부", x.get("원문") or "") for x in rows if str(x.get("종류", "")).startswith(KIND_NOTE))
            if oc["ok"] and r.get("공통주기_바깥벽_수량") and not limited:
                rec["outer_fix"] = True                  # v67: 전 자리 바깥벽 대조된 부호는 아래 다른 조건을 다 맞으면 확정
            else:
                code_cand.append("공통 주기형 표기(외부에 면한 개폐창) — " + (
                f"평면도 전 자리 바깥벽 대조됨({oc['brief']}). " + ("공통 주기에 제외·일부 조건이 있어" if limited else "표시 단계라") + " 확정으로 올리지 않음" if oc["ok"] else
                f"평면도 바깥벽 대조 안 됨·일부 안({oc['brief']}): 확인"))
        elif res["every"]:
            code_cand.append("공통 주기('모든 개폐창에 방충망') — 주기만 있고 부호 칸 표기가 없어 확정으로 올리지 않음(자료 추정 기준)")
        elif mode == KIND_NOTE:
            code_cand.append("공통 주기형 표기(외부에 면한 개폐창) — 평면도 바깥벽과 대조하지 않음: 외벽 대조 필요")
        if is_door:
            code_cand.append("문 부호에 방충망 표기 — 문 제외 관례(자료추정 37)와 부딪쳐 자동 제외하지 않음: 확인 대상")
        fl = flags.get(it.code)
        if fl is None and "flag_fail" in res:
            code_cand.append(res["flag_fail"])
        elif fl is not None and fl[0] == "보류":
            rec["flag"] = list(fl[1])
            code_cand.append("평면도 수량 경고: " + " / ".join(fl[1]))
        elif fl is not None and fl[2]:
            rec["flag_check"] = list(fl[2])
        if it.qty is None:
            code_cand.append("평면도 수량 없음")
        a = SA.analyze(it, P)
        if not a["ok"]:
            rec["상태"] = QS_BLANK
            rec["why"].append(a["why"] + " — 열리는 짝을 읽지 못함")
            res["n_blank"] += 1
            continue
        rec["mode"] = a["mode"]
        if a["mode"] != SA.MODE_TPL:
            code_cand.append("일람표 그림 외곽(W×H)을 못 찾아 칸 전체에서 읽음(칸 경계가 틀릴 수 있음)")
        ss = a["sashes"]
        if not ss:
            rec["상태"] = QS_BLANK
            rec["why"].append("열리는 짝을 그림에서 못 찾음(미서기일 수 있음) — 고정창으로 단정하지 않음")
            res["n_blank"] += 1
            continue
        door_txt = bool(DOOR_GLASS_RE.search(_item_text(it)))
        # v67: 문 유리를 따로 적은 칸은 바닥까지 닿는 큰 짝(문짝 판정)에만 쓴다. 바닥에 닿지 않는 짝의 판정은 앞 그대로
        named = bool(r.get("문유리글_문짝")) and bool(DOOR_GLASS_NAMED_RE.search(_item_text(it)))
        q = it.qty if isinstance(it.qty, (int, float)) else None
        conf = cand = 0.0
        n_c = n_d = n_u = 0
        miss = 0
        for s in ss:
            s = dict(s)
            why = list(s["why"])
            # 문짝 판정: 바닥까지 닿는 큰 짝(높이 ≥ 문짝_최소높이) + 사양의 DOOR 유리 표기 → 제외. DOOR 표기가 '그 짝'에 해당할 수 있는 것은
            # 문 크기의 짝(높이 ≥ 문짝_최소높이)뿐이다(B현장 CW-1: 사양에 '문 :' 이 있어도 높이 600 프로젝트 짝은 문이 아님).
            big = s["gh"] >= P["문짝_최소높이_mm"]
            if s["floor"] and (door_txt or named and big) and not is_door:
                s["kind"] = "문짝(제외)"
                n_d += 1
                rec["짝"].append(s)
                continue
            if s["floor"] and door_txt:
                why.append("문 부호의 바닥까지 닿는 문짝(사양 DOOR 유리 표기)")
            elif s["floor"]:
                why.append("바닥까지 닿는 큰 짝인데 사양에 DOOR 유리 표기 없음(문짝인지 못 가림)")
            elif big and door_txt:
                why.append("사양에 DOOR 유리 표기가 있고 문 크기 짝이나 바닥까지 닿지 않음(어느 짝의 문 유리인지 못 가림)")
            area = s["w"] * s["h"] / 1e6 if s["w"] and s["h"] else None
            s["area"] = area
            if not why and not code_cand and area is not None and q:
                s["kind"] = "확정"
                conf += area * q
                n_c += 1
            else:
                s["kind"] = "후보"
                s["why"] = why
                if area is not None and q:
                    cand += area * q
                else:
                    miss += 1
                n_u += 1
            rec["짝"].append(s)
        rec["n_door"] = n_d
        rec["miss"] = miss
        rec["why"] += code_cand
        if n_c and n_u:
            # 한 창의 짝 가운데 일부만 정해졌으면 부호 전체를 후보로 둔다(모자란 값을 확정으로 내지 않는다. G현장234 AW-1)
            for s in rec["짝"]:
                if s.get("kind") == "확정":
                    s["kind"] = "후보"
                    s["why"] = ["같은 창의 다른 짝을 못 정함"]
            rec["why"].append("같은 창의 짝 일부만 치수를 정함 — 부호 전체를 후보로")
            cand += conf
            conf = 0.0
            n_u += n_c
            n_c = 0
        if n_c and not n_u:
            rec["상태"] = QS_OK
        elif n_c:
            rec["상태"] = QS_PART
        elif n_u:
            rec["상태"] = QS_CAND
        else:
            rec["상태"] = QS_EXCL
            rec["why"].append("열림 표시가 바닥까지 닿는 문짝(사양 DOOR 유리 표기)뿐")
            rec["excl_why"] = rec["why"][-1]
        if n_c:
            rec["conf"] = conf
            res["conf"] += conf
            res["n_conf"] += 1
        if n_u:
            rec["cand"] = cand if cand else None
            res["cand"] += cand
            res["n_cand"] += 1
        if rec["상태"] == QS_EXCL:
            res["n_excl"] += 1
        sw = sorted({w for s in rec["짝"] for w in s["why"]} if rec["짝"] else set())
        rec["sash_why"] = [w for w in sw]
    return res


def _outer_summary(it, outl):
    """v52: 부호 하나의 바깥벽 대조 요약. ok = 평면도 자리가 모두 '바깥' 이고 그 자리들이 놓인 장의 층별 수량 합(설명된 틀)이 평면도 수량과 같음."""
    d = (outl.get("codes") or {}).get(it.code)
    q = it.qty if isinstance(it.qty, (int, float)) else None
    if outl.get("fail"):
        return {"ok": False, "n_out": 0, "n_in": 0, "n_unk": 0, "q": q, "explained": 0.0, "brief": outl["fail"], "text": outl["fail"]}
    if not d:
        t = "평면도 부호 자리 없음(바깥벽 대조 못 함)"
        return {"ok": False, "n_out": 0, "n_in": 0, "n_unk": 0, "q": q, "explained": 0.0, "brief": t, "text": t}
    ex = d["explained"]
    ok = bool(d["out"]) and not d["in"] and not d["unk"] and q is not None and abs(ex - q) < 1e-6
    brief = f"평면도 자리 {d['out'] + d['in'] + d['unk']}곳 중 바깥 {d['out']}·안 {d['in']}·미판정 {d['unk']}, 틀 {_fmt(q) if q is not None else '?'} 중 {_fmt(ex) or 0} 설명"
    det = []
    for f, fl, t in d["places"]:
        if t["verdict"] != "바깥":
            det.append(f"{'·'.join(fl[:2])}{'…' if len(fl) > 2 else ''}(도곽 {getattr(f, 'index', '?')}) {t['verdict']}: {t['why'][:80]}")
    if not det and q is not None and abs(ex - q) >= 1e-6:
        det.append(f"바깥 자리로 설명된 틀 {_fmt(ex) or 0} ≠ 평면도 수량 {_fmt(q)}(다른 장·세대 타입 등에서 온 수량)")
    text = brief + ("; " + "; ".join(det[:4]) + (" …" if len(det) > 4 else "") if det else "")
    return {"ok": ok, "n_out": d["out"], "n_in": d["in"], "n_unk": d["unk"], "q": q, "explained": ex, "brief": brief, "text": text}


def outline_rows(qres):
    """v52: 방충망_근거 시트에 더할 '바깥벽 대조(평면도)' 줄(장마다). 대조를 안 했으면 []."""
    outl = (qres or {}).get("outline")
    if not outl:
        return []
    out = []
    if outl.get("fail"):
        return [{"종류": KIND_OUTER, "파일": "-", "도곽": "-", "위치": "-", "원문": qres.get("note") or "", "부호": "", "출처": "-",
                 "비고": outl["fail"]}]
    P = outl.get("P") or {}
    for r in outl.get("frames") or []:
        f = r["frame"]
        tg = r["tags"]
        n = {v: sum(1 for t in tg if t["verdict"] == v) for v in ("바깥", "안", "미판정")}
        codes = sorted({t["code"] for t in tg})
        out.append({"종류": KIND_OUTER, "파일": _file_of(f), "도곽": _frame_name(f), "위치": f"층 {'·'.join(r.get('floors') or ())}",
                    "원문": qres.get("note") or "", "부호": ", ".join(codes[:30]) + (" …" if len(codes) > 30 else ""),
                    "출처": f"자리 {len(tg)}곳",
                    "비고": f"자리 판정 바깥 {n['바깥']}·안 {n['안']}·미판정 {n['미판정']}; 벽·창 레이어 선 {r['n_wall']}, 유리선 {r['n_glass']}(창 {r['n_win']}개)"
                            + (f"; {r['why']}" if r.get("why") else "")
                            + f"; 문턱값(선 굵기 {'/'.join(f'{x:g}' for x in P.get('선_굵기_mm', []))}mm, 탐색 거리 {'/'.join(f'{x:g}' for x in P.get('탐색_거리_mm', []))}mm)은 R현장그림으로 정한 값, 다른 현장 미검증 — 수량은 바꾸지 않음(표시 단계)"})
    return out


KIND_OUTER = "바깥벽 대조(평면도)"
OUTER_COLS = ["바깥 자리 수", "안 자리 수", "미판정 자리 수", "틀 수(층 배수 포함) / 바깥 자리로 설명된 틀 수", "바깥벽 대조 결과"]


def _list_text(vals):
    """[값] → '0.69 ×7, 0.66 ×2' (나온 차례, 모르는 값은 ?)."""
    order, cnt = [], {}
    for v in vals:
        if v not in cnt:
            order.append(v)
            cnt[v] = 0
        cnt[v] += 1
    return ", ".join((_fmt(v) if v is not None else "?") + (f" ×{cnt[v]}" if cnt[v] > 1 else "") for v in order)


def _rec_cols(rec, outer=False):
    """방충망_부호별 시트에 더할 칸 값(QTY_COLS 차례). v52 outer=True 면 '판정' 앞에 바깥벽 대조 칸(OUTER_COLS)을 끼운다."""
    if rec is None:
        return [""] * (len(QTY_COLS) + (len(OUTER_COLS) if outer else 0))
    base = _rec_cols0(rec)
    if not outer:
        return base
    oc = rec.get("outer")
    if oc is None:
        oc_v = ["", "", "", "", "바깥벽 대조 대상 아님"]
    else:
        q = oc["q"]
        oc_v = [oc["n_out"], oc["n_in"], oc["n_unk"], f"{_fmt(q) if q is not None else '?'} / {_fmt(oc['explained']) or 0}",
                ("전 자리 바깥벽 대조됨 — " if oc["ok"] else "대조 안 됨·일부 안 — ") + oc["text"]]
    return base[:-2] + oc_v + base[-2:]


def _rec_cols0(rec):
    ss = [s for s in rec["짝"] if s.get("kind") != "문짝(제외)"]
    nd = rec.get("n_door", 0)
    if rec["짝"]:
        nsash = f"{len(ss)}" + (f" (+문짝 {nd} 제외)" if nd else "")
    elif rec["상태"] == QS_BLANK and any("못 찾음(미서기" in w for w in rec["why"]):
        nsash = "0 (열림 표시 못 찾음)"
    else:
        nsash = ""
    size = _sizes_text([(s["w"], s["h"]) for s in ss]) if ss else ""
    src = {}
    for s in ss:
        src[s["src"]] = src.get(s["src"], 0) + 1
    src_t = ", ".join(f"{k} {v}" for k, v in src.items())
    ar = [round(s["area"], 4) if s.get("area") is not None else None for s in ss]
    per = _list_text(ar) if ss else ""
    if ss and all(x is not None for x in ar) and len(ss) > 1:
        per += f" (틀당 {_fmt(sum(ar))})"
    why = list(rec["why"])
    sw = rec.get("sash_why") or []
    if sw:
        why.append("짝: " + "; ".join(sw))
    if rec.get("miss"):
        why.append(f"치수를 다 못 읽은 짝 {rec['miss']}장은 후보 ㎡ 에 넣지 않음(0 으로 보지 않음)")
    if rec.get("flag_check"):
        why.append("수량 참고(수량은 확정으로 봄): " + " / ".join(rec["flag_check"]))
    lay = rec["층 근거"]
    return [nsash, size, src_t, per, rec["q"] if rec["q"] is not None else "", lay[:160] + (" …" if len(lay) > 160 else ""),
            round(rec["conf"], 3) if rec["conf"] is not None else "", round(rec["cand"], 3) if rec["cand"] is not None else "",
            rec["상태"], "; ".join(why)]


QTY_COLS = ["열리는 짝 수", "짝 크기(폭×높이)", "치수 근거", "짝당 ㎡", "틀 수(평면도 수량)", "층·수량 근거", "확정 ㎡", "후보 ㎡", "판정", "까닭"]
QTY_COLS_OUTER = QTY_COLS[:-2] + OUTER_COLS + QTY_COLS[-2:]          # v52: 바깥벽 대조를 한 현장


def quantity_rows(qres, evidence_basis):
    """금속물량 줄 튜플 목록(수량 줄 + 후보 줄). qres 가 None(규칙 꺼짐)이면 None."""
    if qres is None:
        return None
    head = f"{SCREEN_BASIS_HEAD}(근거: {qres['basis'] or '㎡ 견적 640곳 중 501곳'})"
    if qres["mode"] is None:
        return None
    recs = qres["recs"].values()
    ok = [r for r in recs if r["상태"] in (QS_OK, QS_PART)]
    cand = [r for r in recs if r["상태"] in (QS_CAND, QS_PART)]
    blank = [r for r in recs if r["상태"] == QS_BLANK]
    excl = [r for r in recs if r["상태"] == QS_EXCL]
    conf, cm = qres["conf"], qres["cand"]
    pending = bool(cand or blank)
    if conf > 0 and pending:
        spec = f"확정분 소계 · 미확정분 있음(후보 {_fmt(cm)}㎡" + (f", ㎡ 못 낸 부호 {len(blank)}개" if blank else "") + ")"
    elif conf > 0:
        spec = "열리는 짝 면적(확정분 전부)"
    else:
        spec = f"확정분 없음 · 미확정분 있음(후보 {_fmt(cm)}㎡" + (f", ㎡ 못 낸 부호 {len(blank)}개" if blank else "") + ")"
    outer = bool(qres.get("outline"))
    fixed = [r for r in ok if r.get("outer_fix")]
    if fixed:
        head = (f"{SCREEN_BASIS_HEAD}(근거: {qres['rule'].get('공통주기_근거') or '공통 주기 + 평면도 바깥벽 대조'}; 확신 낮음) / " + head)
    if qres["mode"] == KIND_CELL:
        where = f"부호 칸 표기(일람표 '부속 철물' 행의 그 부호 칸에 방충망 글) 부호 {len(qres['recs'])}개"
    elif outer:
        n_ok = sum(1 for r in recs if (r.get("outer") or {}).get("ok"))
        where = (f"공통 주기 '{(qres['note'] or '')[:40]}' → 창 부호 {len(qres['recs'])}개("
                 + ("평면도 바깥벽 대조가 끝난 부호는 수량으로, 그 밖은 후보: " if qres["rule"].get("공통주기_바깥벽_수량") else
                    "평면도 바깥벽 대조는 표시만 하고 전부 후보: ")
                 + f"전 자리 바깥 {n_ok}부호, 대조 안 됨·일부 안 {len(qres['recs']) - n_ok}부호)")
    elif qres.get("every"):
        where = f"공통 주기 '{(qres['note'] or '')[:40]}' → 창 부호 {len(qres['recs'])}개(주기만 있어 전부 후보. 수량은 비우고 참고 면적만. 그릴창·문 부호는 넣지 않음)"
    else:
        where = f"공통 주기 '{(qres['note'] or '')[:40]}' → 창 부호 {len(qres['recs'])}개(외벽 대조 전이라 전부 후보)"
    parts = [head, "단위 관례: 열리는 짝 면적(문 제외, 미서기 창당 한 짝)", f"도면: {where}"]
    if ok:
        det = []
        for r in ok:
            ss = [s for s in r["짝"] if s.get("kind") == "확정"]
            det.append(f"{r['부호']} {_sizes_text([(s['w'], s['h']) for s in ss])} × {r['q']:g}틀 = {_fmt(r['conf'])}")
        parts.append(f"확정 부호 {len(ok)}개(짝 크기 = 일람표 그림의 짝 치수, 틀 수 = 평면도 수량): " + "; ".join(det[:20]) + (" …" if len(det) > 20 else ""))
    if pending:
        parts.append(f"미확정: 후보 부호 {len(cand)}개 {_fmt(cm)}㎡" + (f", ㎡ 못 낸 부호 {len(blank)}개(" + ", ".join(r['부호'] for r in blank[:10]) + (" …" if len(blank) > 10 else "") + ")" if blank else "")
                     + " → 아래 '방충망 후보' 줄과 방충망_부호별 시트")
    flagged = [r for r in recs if r.get("flag")]
    if flagged:
        parts.append("수량 경고가 있어 후보로 둔 부호: " + "; ".join(f"{r['부호']}({' / '.join(r['flag'])})" for r in flagged[:8]) + (" …" if len(flagged) > 8 else ""))
    if excl:
        parts.append(f"제외 {len(excl)}개: " + "; ".join(f"{r['부호']}({(r.get('excl_why') or '')[:50]})" for r in excl[:8]) + (" …" if len(excl) > 8 else ""))
    parts.append(f"표기 근거: {evidence_basis}")
    out = [("방충망 자료추정", "방충망", spec, "㎡", round(conf, 3) if conf > 0 else None, "", None, " / ".join(parts))]
    if pending and outer and qres["mode"] == KIND_NOTE:
        # v52: 후보 줄을 바깥벽 대조 결과로 둘로 나눈다. 수량 칸은 계속 비우고 ㎡ 는 근거 글 안에만
        for ok_, name, tail in ((True, "방충망 후보 (공통 주기, 평면도 전 자리 바깥벽 대조됨)",
                                 "평면도 부호 자리가 모두 바깥벽 창으로 대조됨(" + ("치수·수량·개폐 등 다른 조건을 못 맞춘 부호" if qres["rule"].get("공통주기_바깥벽_수량")
                                                                  else "표시 단계 — 확정으로 올리지 않음") + ")"),
                                (False, "방충망 후보 (공통 주기, 바깥벽 대조 안 됨·일부 안)",
                                 "평면도 부호 자리 중 안쪽·미판정이 있거나 틀 수가 설명되지 않음")):
            cg = [r for r in cand if bool((r.get("outer") or {}).get("ok")) == ok_]
            bg = [r for r in blank if bool((r.get("outer") or {}).get("ok")) == ok_]
            if not (cg or bg):
                continue
            m2 = sum(r["cand"] or 0 for r in cg)
            if ok_ and qres["rule"].get("공통주기_바깥벽_요약") and not qres["rule"].get("공통주기_바깥벽_수량"):
                # v67: 수량으로는 올리지 않되(기본 끔), 바깥벽 말고는 걸린 것이 없는 부호의 양을 따로 보임
                sure = [r for r in cg if r["why"] and all("표시 단계라" in w for w in r["why"])]
                if sure:
                    tail += f". 바깥벽 창으로 확인된 양 {_fmt(sum(r['cand'] or 0 for r in sure))}㎡(부호 {len(sure)}개)"
            det = [f"{r['부호']} {_fmt(r['cand']) or '?'}㎡({(r.get('outer') or {}).get('brief', '')[:70]})" for r in cg]
            det += [f"{r['부호']} ㎡ 빈칸({'; '.join(r['why'])[:50]})" for r in bg]
            out.append(("방충망 자료추정", name, "", "㎡", None, "", None,
                        f"후보 {_fmt(m2) or 0}㎡ (부호 {len(cg)}개, 합계·견적에 넣지 않음)" + (f" + ㎡ 못 낸 부호 {len(bg)}개" if bg else "")
                        + f" — {tail}: " + "; ".join(det[:25]) + (" …" if len(det) > 25 else "")
                        + " → 확인. 바깥벽 대조 문턱값은 R현장그림으로 정한 값(다른 현장 미검증), 부호별은 방충망_부호별 시트. " + head))
        return out
    if pending:
        det = []
        for r in cand:
            det.append(f"{r['부호']} {_fmt(r['cand']) or '?'}㎡({'; '.join((r['why'] + (r.get('sash_why') or []))[:2])[:90]})")
        for r in blank:
            det.append(f"{r['부호']} ㎡ 빈칸({'; '.join(r['why'])[:70]})")
        out.append(("방충망 자료추정", "방충망 후보 (수량 비움)", "", "㎡", None, "", None,
                    f"후보 {_fmt(cm)}㎡ (부호 {len(cand)}개, 합계·견적에 넣지 않음)" + (f" + ㎡ 못 낸 부호 {len(blank)}개" if blank else "")
                    + ": " + "; ".join(det[:25]) + (" …" if len(det) > 25 else "") + " → 확인. " + head))
    return out
