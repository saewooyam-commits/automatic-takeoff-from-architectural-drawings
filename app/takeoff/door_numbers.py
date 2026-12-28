"""v65 1~4단계 (2026-12-24~25): 문일람표의 문 번호 줄과 창호 부호가 같은 문인지 읽는다. **수량은 바꾸지 않는다**(판정과 까닭만 낸다).

문일람표(한 줄 = 문 하나) 비고·상세 칸에 '창호입면도참조 (SSD-1)' 이 적힌 줄은 그 문이 창호일람표의 부호로도 세어져 두 번 들 수 있다(R현장두 판).
같은 문인지는 도면에 그려진 선으로만 정한다. 두 글 사이 거리와 개수 일치는 근거로 쓰지 않는다(지시서 work/v65/지시서_v65_2단계.md·지시서_v65_3단계.md).
바탕이 되는 원칙: 다른 답이 있다는 표시를 못 읽었으면 '없음' 이 아니라 '못 읽음' 이고, 못 읽었으면 보류한다.

읽는 것
  1. 문일람표 줄      read_door_rows   : 판·장·동·층·번호·크기·개소·가리키는 부호(참조 칸은 남는 글 없이 끝까지 읽힐 때만)·자리·빗금. 크기가 없는 줄도 읽는다.
                                         지금 수량에 든 줄(ScheduleItem)과는 장·자리·번호·크기·층이 다 같을 때만 잇는다(_link).
  2. 평면도           PlanReader       : 문 번호 글·창호 부호 글(돌려 적거나 두 줄로 적은 것, 테두리가 없는 것 포함)의 테두리와 지시선, 문 그림(문짝 선 + 여는 호),
                                         양쪽 문틀(닫힌 도형 한 쌍), 레이어마다 벽인가·벽이 아닌가(sort_layers. 이름은 보지 않는다)
     도형             read_shapes      : 화면에 보이는 선·호·칠. 못 읽은 도형은 bad 에 남기고, 그런 것이 있는 평면도에서는 확정하지 않는다.
                                         호로 읽지 못한 문 크기의 굽은 선(타원·스플라인·옛 폴리라인)은 odd 에 남겨 '문인지 못 가린 호' 로 본다.
  3. 창호일람표 그림  figure_labels    : 부호 그림 칸 안의 문 번호와 지시선이 닿는 문짝, 문짝 양옆 틀 두께. figure_basis: 폭 치수가 틀의 어디에서 어디까지인가
판정(Reading.judge). '같은 문 확정' 은 지금 수량에 든 줄의 문마다 아래를 하나도 빠짐없이 갖춘 때만이고, 모자라면 '두 번 들었을 수 있음' 과 못 갖춘 조건을 남긴다.
  앞서 보는 것         층 글·동 이름이 끝까지 읽히고, 새로 읽은 개소 × 층 수 = 지금 수량 = 평면도의 번호 글 수.
  조건 1 참조·크기     부호 하나를 가리키고, 두 일람표의 폭과 높이가 같고, 산출 범위를 나누는 글(틀만·문짝만·별도·제외)이 없다.
  조건 2 부호 원과 문  부호 원 안에 여는 호나 문짝 선의 일부가 들어온(또는 지시선 끝이 닿은) 문이 꼭 하나다. 다른 문·다른 부호 글이 걸리지 않고, 문에 닿지 않은 같은 부호 원이 벽 없이 이어지지 않는다.
  조건 3 문 폭         평면도에 그려진 양쪽 문틀로 잰 폭이 문일람표 폭과 같다(일람표 그림의 치수 기준으로). 호 반지름으로 정하지 않는다.
  조건 4 번호와 문     번호 테두리가 문 그림에 겹치거나, 문 폭 안에서 마주 보고 사이에 벽·벽인지 못 가린 선·다른 문·개구부가 없다(sight). 그 번호를 설명할 다른 문이 없고 실명이 부딪치지 않는다.
                       다른 문을 후보에서 지우는 근거(벽 너머, 폭이 다름)는 확실한 것만 쓰고(parted, Door.may_be), 확정하는 근거는 못 가린 선까지 없어야 한다.
                       테두리에 딱 붙지 않은 지시선일 수 있는 선(Outline.loose)이 번호나 부호 원 옆에서 시작해 다른 데로 가면 보류한다(astray).
                       마주 보기만 한 번호(지시선도 겹침도 없는 것. 실명이 같아도)는 두 가지를 더 본다. 벽 없이 이어지는 옆문·맞은편 문에 자기 번호가 있는 것이 확인될 것
                       (unowned. 여는 호가 없는 미닫이·자동문·셔터일 수 있는 개구부도 센다: slots),
                       그 부호를 참조하는 문·평면도의 부호·평면도의 문 번호 수가 맞을 것(bundle). 수가 맞는 것은 막는 조건일 뿐 확정하는 근거가 아니다.
  조건 5 하나씩        번호 글·문·집계된 부호 글이 하나씩 이어지고, 그 문에 다른 번호꼴 글이 겹쳐 적혀 있지 않다. 겹치는 문끼리만 함께 보류한다.
  큰 틀 안의 문(부호 그림의 문짝에 그 번호가 지시선으로 붙어 있는 것)은 조건 2 를 부호 지시선이 따라간 틀의 길로 본다(path_gaps).
                       틀 선은 문틀을 그린 레이어의 선뿐이고, 끊긴 자리는 양쪽 틀 선이 그 문의 문틀에 닿을 때만 문이 채운 것으로 본다. 두 문틀 사이에 벽일 수 있는 선이 지나가면 보류한다(spot_taken).
                       틀 하나에 출입구가 둘 이상이면(그림이든 평면도든) 어느 번호가 어느 출입구인지 가리지 않고 보류한다.
줄마다 따로 감싸, 한 줄에서 오류가 나면 그 줄만 보류한다(faults). 도면의 여는 호(ARC)는 dxf_source 가 읽지 않으므로 여기서 DXF 를 따로 읽는다(기존 읽기 결과에는 손대지 않는다)."""
import math
import os
import re
from collections import defaultdict

from .dxf_source import _inside
from .schedule import normalize_code
from .tags import floors_from_title

CONFIRM, MAYBE, OTHER, NONE = "같은 문 확정", "두 번 들었을 수 있음", "다른 문", "근거 없음"

# --- 그림을 읽는 값(mm). 문 번호와 부호 사이의 거리 한계는 없다 ---
R_MIN, R_MAX = 350, 1600          # 여는 호 반지름(문짝 폭)
SWEEP = (15, 130)                 # 여는 호 각도
OPEN_MAX = 200                    # 이보다 덜 돌아간 문 크기의 호는(180도로 열린 문 따위) 여는 호로 읽지는 않아도 '못 가린 호' 로 남긴다
LEAF_COVER = 0.75                 # 경첩~호 끝 사이를 문짝 선이 덮는 비율
LEAF_BAND = 80                    # 문짝 두께(문짝 선이 경첩~호 끝 직선에서 벗어날 수 있는 폭)
TOUCH = 150                       # 지시선 끝이 문 그림에 '닿았다': 문틀 깊이 안
FRAME_DEPTH = 300                 # 틀 앞면에서 문짝 중심선까지(틀 깊이 200 안팎)
WALL_MIN = 50                     # 벽 두 겉면 사이(이보다 가까운 두 줄은 한 겹으로 본다)
WALL_MAX = 600                    # 벽 두 겉면 사이(이보다 먼 두 줄은 벽 하나의 두 겉면으로 보지 않는다)
PLY_MIN = 20                      # 벽이 아니라던 레이어의 두 줄이 이만큼 떨어져 있으면 칸막이·벽의 두 겉면일 수 있다
PAIR = 5                          # 양여닫이: 두 여는 호의 끝이 만난다(사이에 틀이 있으면 문 둘)
JOIN = 1.0                        # 선 끝이 이어졌다고 보는 틈
LEAD_GAP = 30                     # 지시선이 테두리에서 떨어지거나 안으로 들어간 틈(1/100 도면에서 0.3mm, 눈으로는 붙어 보인다). R현장두 판의 지시선은 모두 0 이고, 지시선이 아닌데 여기에 걸려 남는 선이 있는 테두리는 1,229개 가운데 23개(벽만 그린 레이어를 빼면 19개)다
PARALLEL = 0.17                   # 문이 닫힌 자리와 틀 선의 기울기 차(10도): 호의 중심이 문짝 모서리라 조금 어긋난다
SIZE_TOL = 1.0                    # 작도 반올림

_sp = lambda s: re.sub(r"\s", "", s or "")
norm_no = lambda s: re.sub(r"[\s\-]", "", s or "").upper()
HEAD_RE = re.compile(r"^(문번호|도어번호|DOORNO\.?|DOORNUMBER|문NO\.?)$", re.I)
NO_RE = re.compile(r"^\s*+([A-Z]{0,2})\s*+-?\s*+(\d{2,4}[A-Z]?)\s*$")      # *+ : 빈칸만 긴 글에서 되짚느라 멈추지 않게
RANGE_RE = re.compile(r"^\s*([A-Z]{0,2})(\d{2,4})\s*[~∼]\s*([A-Z]{0,2})(\d{2,4})\s*$")
SIZE_RE = re.compile(r"(\d{1,2},?\d{3}|\d{3})\s*[xX×*]\s*(\d{1,2},?\d{3}|\d{3})")
QTY_RE = re.compile(r"(\d+)\s*(?:개\s*소|개|EA|SET|세트|틀|조|짝)(?![가-힣A-Za-z])", re.I)
CODE_RE = re.compile(r"(?<![A-Z0-9])([A-Z]{2,5})\s*-\s*(\d+(?:-\d+)?[A-Z]?)(?![A-Z0-9])")
SCOPE_RE = re.compile(r"틀\s*만|문짝\s*만|별도|제외")        # 산출 범위를 나누는 비고
REF_WORD = re.compile(r"창호.*참조|(?:입면도|일람표|창호도)\s*참조")
REF_FULL = re.compile(r"(?:창호(?:입면도?|일람표|도)?|입면도|일람표)(?:를|을)?참조[:：]?(?:[(（]{0}[)）]|{0})".format(r"[A-Z]{2,5}-\d+(?:-\d+)?[A-Z]?"))      # 참조 칸은 이 꼴로 남는 글 없이 읽혀야 한다
ZOOM_RE = re.compile(r"(?=.*(?:확대|상세|부분)).*도면?(?:\([^()]*\))?(?:(?:축척|S(?:CALE)?)?[:=]?1[/:]\d+)?", re.I)      # 확대·상세·부분 그림의 제목('… 상세도 참조' 는 아니다)
FLOOR_RE = re.compile(r"(지하|지상|B)?(\d{1,2})(층|F)?(?:[~∼～〜\-–](지하|지상|B)?(\d{1,2})(층|F)?)?")
_dist = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])


def _j(w, a, b):
    """글 w 뒤의 조사(받침이 있으면 a, 없으면 b). 숫자·영문은 읽는 소리로 본다: _j('SSD-1', '을', '를') = 'SSD-1 을'."""
    c = w[-1:]
    return f"{w} {a if c and (c in '013678LMNR' or '가' <= c <= '힣' and (ord(c) - 0xAC00) % 28) else b}"


# ------------------------------------------------------------------------------------------------ 1. 문일람표 줄
def note_text(note, counted):
    """겹침 묶음 글. counted = [(부호, 평면도의 수, 뺀 문의 부호 글 묶음)]."""
    parts = [f"{c} {n - len(ids)}개" + (f"(같은 문으로 확정한 {len(ids)}개를 뺀 것)" if ids else "") for c, n, ids in counted]
    return f"{note['머리']}가 {'·'.join(parts)}와 겹쳐 세어졌을 수 있음"


def _refs_of(text):
    """참조 칸의 글 → (적힌 부호 모두, 끝까지 읽혔는가). '창호입면도참조 (SSD-1)' 처럼 참조 말과 부호 하나로 남는 글 없이 읽혀야 한다('삭제'·'유사'·다른 부호가 덧붙으면 못 읽은 것)."""
    codes = list(dict.fromkeys(normalize_code(a, b) for a, b in CODE_RE.findall(text.upper())))
    return codes, bool(REF_FULL.fullmatch(_sp(text).upper()))


def read_floors(text):
    """층 칸의 글(동 이름은 뺀 것)을 끝까지 읽는다 → 층 이름 목록. 남는 글이 있으면 None.
    '지상 2~17층' → 2F…17F, '지하1층, 지상 2~3층' → B1·2F·3F, '지하 1층~지상 2층' → B1·1F·2F."""
    t, out = _sp(text).upper(), []
    if re.fullmatch(r"옥탑(?:지붕)?\d*층?|옥상층?|지붕층?|PH\d*F?|RF", t):
        return ["RF"]
    parts = re.split(r"[,/·&、]|및", t)
    for k, w in enumerate(parts):
        m = FLOOR_RE.fullmatch(w)
        if not m or not (m.group(3) or m.group(6) or m.group(1) == "B" or m.group(4) == "B"):
            return None
        a, x, fa, b, y, _ = m.groups()
        if k and a is None and any(re.match("지하|B", q) for q in parts[:k]):
            return None                                    # '지하1,2층' 의 2층이 지하인지 지상인지 모름
        lo = -int(x) if a in ("지하", "B") else int(x)
        if lo < 0 and not fa and b is None and m.group(6) == "F":
            return None                                    # 'B1~2F' 의 2F 가 지하인지 지상인지 모름
        if y is None:
            hi = lo
        elif b is None:
            hi = -int(y) if lo < 0 and not fa else int(y)      # '지하1~3층' 은 지하, '지하1층~3층' 은 지상 3층
        else:
            hi = -int(y) if b in ("지하", "B") else int(y)
        out += [f"B{-i}" if i < 0 else f"{i}F" for i in range(min(lo, hi), max(lo, hi) + 1) if i]
    return list(dict.fromkeys(out))


def floor_key(text):
    """층 글 → (동, 층 이름들). 끝까지 읽지 못하면 None. '1층'·'지하 1층'·'11층'·'101동 1층' 은 모두 다르다."""
    bd, cell = _building(text)
    fl = read_floors(cell) if cell else None
    return (bd, tuple(sorted(fl))) if fl else None


def range_keys(text):
    """번호 범위로 적은 줄 'A41~A54' → 번호 하나하나. 범위가 아니거나 못 풀면 []."""
    r = RANGE_RE.match(text.upper())
    if not r or r.group(3) not in ("", r.group(1)) or not 0 < int(r.group(4)) - int(r.group(2)) < 500:
        return []
    return [f"{r.group(1)}{i:0{len(r.group(2))}d}" for i in range(int(r.group(2)), int(r.group(4)) + 1)]


def _building(text):
    """'101동 지하1층' → ('101', '지하1층'), '지하 1층' → ('', '지하 1층'). 동 이름은 통째로 읽는다."""
    for m in re.finditer(r"(?:^|(?<=\s))(\S+?)\s*동(?=\s|$|지하|지상|옥탑|옥상|지붕|\d)", text.strip()):
        return m.group(1).upper(), (text.strip()[:m.start()] + " " + text.strip()[m.end():]).strip()
    return "", text.strip()


def _column(sheet, x, y0, y1):
    """글 자리 x 를 감싸는 표 세로 괘선 두 개(표 높이의 3% 넘는 세로선만). 없으면 None."""
    need = max((y1 - y0) * 0.03, 1e-6)
    V = sorted({round((a + c) / 2, 1) for a, b, c, d in sheet.segments
                if abs(a - c) < 1 and abs(b - d) >= need and min(b, d) < y1 and max(b, d) > y0})
    lo, hi = [v for v in V if v < x], [v for v in V if v > x]
    return (lo[-1], hi[0]) if lo and hi else None


def _strikes(sheet, x0, x1, pitch):
    """줄을 지우는 X 빗금의 세로 범위 [(위, 아래)]. 표 폭의 절반을 넘는, 살짝 기운 선 두 개가 서로 엇갈린 것."""
    w = x1 - x0
    L = [((a, b), (c, d)) if a <= c else ((c, d), (a, b)) for a, b, c, d in sheet.segments
         if abs(a - c) >= 0.5 * w and 0.1 * pitch <= abs(b - d) <= 8 * pitch and min(a, c) < x1 and max(a, c) > x0
         and (min(a, c) + max(a, c)) / 2 > x0 and (min(a, c) + max(a, c)) / 2 < x1]
    out = []
    for i, p in enumerate(L):
        for q in L[i + 1:]:
            if (p[1][1] - p[0][1]) * (q[1][1] - q[0][1]) < 0:
                lo = min(p[0][1], p[1][1], q[0][1], q[1][1])
                hi = max(p[0][1], p[1][1], q[0][1], q[1][1])
                if max(min(p[0][1], p[1][1]), min(q[0][1], q[1][1])) < min(max(p[0][1], p[1][1]), max(q[0][1], q[1][1])):
                    out.append((lo, hi))
    return out


def read_door_rows(frames, edition=""):
    """문일람표 도곽들 → 줄 목록(dict). 크기 없는 줄, 참조가 둘인 줄, 빗금 줄도 모두 남긴다.
    참조·층·수량 글을 끝까지 읽지 못했으면 '못읽음' 에 그 글을 적는다(없는 것이 아니라 못 읽은 것이다).
    첫 층 글보다 위에 있는 줄은 앞 표(앞 장의 마지막 표)의 층을 이어받고 '층근거' 에 그렇게 적는다."""
    rows, prev = [], dict(fl=[], bd="", raw="", cell="", bad="")
    for f in frames:
        heads = sorted([t for t in f.texts if t.angle == 0 and HEAD_RE.match(_sp(t.text))], key=lambda t: t.cx)
        bx = getattr(f, "bounds", (0, 0, f.width, f.height))
        for hi, hd in enumerate(heads):
            hh = max(hd.y1 - hd.y0, 1e-6)
            nos = sorted([t for t in f.texts if t.angle == 0 and t.cy > hd.cy + hh and abs(t.cx - hd.cx) <= hh * 5
                          and (NO_RE.match(t.text) or RANGE_RE.match(t.text))], key=lambda t: t.cy)
            if len(nos) < 2:
                continue
            gaps = sorted(b.cy - a.cy for a, b in zip(nos, nos[1:]) if b.cy - a.cy > hh * 0.5)
            pitch = gaps[len(gaps) // 2] if gaps else hh * 3
            fl_h = [t for t in f.texts if _sp(t.text) in ("층별", "층", "FLOOR") and abs(t.cy - hd.cy) <= hh * 2.5 and t.cx < hd.cx
                    and (hi == 0 or t.cx > heads[hi - 1].cx)]
            fl_h = max(fl_h, key=lambda t: t.cx) if fl_h else None
            nx = heads[hi + 1].cx if hi + 1 < len(heads) else bx[2]
            left = fl_h.cx if fl_h else hd.cx - hh * 4
            hdr = sorted([t for t in f.texts if t.angle == 0 and abs(t.cy - hd.cy) <= hh * 2.5 and hd.cx <= t.cx < nx - (hd.cx - left) * 0.5
                          and t.cy < nos[0].cy - pitch * 0.4], key=lambda t: t.cx)
            note = next((t for t in reversed(hdr) if _sp(t.text) == "비고"), None)
            right = nx - (hd.cx - left) - hh
            if note is not None:
                c = _column(f, note.cx, hd.cy, nos[-1].cy + pitch)
                right = min(right, c[1] + hh * 2) if c else right
            half = pitch * 0.5
            floor_texts = sorted([t for t in f.texts if fl_h is not None and t.angle == 0 and abs(t.cx - fl_h.cx) <= (hd.cx - fl_h.cx) * 0.6
                                  and t.cy > nos[0].cy - pitch and re.search(r"층|동$|[BP]\d|RF|PH", t.text.strip())], key=lambda t: t.cy)
            # 층 칸 한 묶음 = 동 글 하나 + 층 글 하나까지. 층 글 다음에 또 층 글이 오면 새 묶음(다음 층)이다
            blocks = []
            for t in floor_texts:
                raw, last = t.text.strip(), blocks[-1] if blocks else None
                bd, cell = _building(raw)
                fl = read_floors(cell) if cell else []
                one = dict(y0=t.cy, y1=t.cy, fl=fl if fl is not None else floors_from_title(cell), bd=bd, raw=raw, cell=cell, bad=raw if fl is None else "")
                near = last and t.cy - last["y1"] <= pitch * 1.5
                if near and not (last["cell"] and cell) and not (last["bd"] and bd):
                    last.update(y1=t.cy, **{k: last[k] or one[k] for k in ("fl", "bd", "cell", "bad")}, raw=last["raw"] + " " + raw)
                elif near and t.cy - last["y1"] < pitch * 0.75:        # 한 칸에 층 글이 두 줄: 줄 하나보다 좁은 간격이라 다음 층 칸이 아니다
                    last.update(y1=t.cy, raw=last["raw"] + " " + raw, bad=last["raw"] + " " + raw)
                else:
                    blocks.append(one)
            strikes = _strikes(f, left, right, pitch)
            line_of = defaultdict(list)
            for u in f.texts:
                if u.angle != 0 or not (hd.cx + hh < u.cx < right):
                    continue
                k = min(range(len(nos)), key=lambda i: abs(nos[i].cy - u.cy))
                if abs(nos[k].cy - u.cy) < half and u is not nos[k]:
                    line_of[k].append(u)
            for k, t in enumerate(nos):
                line = sorted(line_of[k], key=lambda u: u.cx)
                above = [b for b in blocks if b["y0"] <= t.cy + half]
                b, why = (above[-1], "층 칸 글") if above else (prev, "앞 표에서 이어짐(이 줄 위에 층 글이 없음)")
                txt = " ".join(u.text.strip() for u in line)
                bad = [f"층 글 '{b['bad']}'"] if b["bad"] else []
                refs, ref_txt = [], ""
                word = next((u for u in line if REF_WORD.search(u.text)), None)
                if word is not None:                       # 참조 칸의 글은 조각이 여럿이면 이어서 끝까지 읽는다
                    c = _column(f, word.cx, hd.cy, nos[-1].cy + pitch)
                    cell = [u for u in line if c[0] < u.cx < c[1]] if c else [u for u in line if u.cx >= word.cx or CODE_RE.search(u.text.upper())]
                    ref_txt = " ".join(u.text.strip() for u in sorted(cell, key=lambda u: (round((u.cy - t.cy) / hh), u.cx)))
                    refs, good = _refs_of(ref_txt)
                    bad += [] if good else [f"참조 글 '{ref_txt}'"]
                sz = next((m for u in line for m in [SIZE_RE.fullmatch(u.text.strip())] if m), None)
                qty = {}                                   # 개소: 수량 칸의 글은 통째로, 다른 칸은 '3개소' 꼴만
                for u in line:
                    h = min(hdr, key=lambda h: abs(h.cx - u.cx), default=None)
                    col = h is not None and re.search(r"수량|개소|QTY|Q'TY", _sp(h.text), re.I)
                    m = re.fullmatch(r"(\d+)(?:개소?|EA|SET|세트|틀|조|짝)?", _sp(u.text), re.I) if col else None
                    for v in [m.group(1)] if m else QTY_RE.findall(u.text):
                        qty.setdefault(int(v), u.text.strip())
                    if col and m is None and re.search(r"\d", u.text):
                        bad.append(f"수량 글 '{u.text.strip()}'")
                if len(qty) > 1:
                    bad.append("수량 글 " + "·".join(f"'{v}'" for v in qty.values()))
                m, keys = NO_RE.match(t.text), range_keys(t.text)
                rows.append(dict(
                    판=edition, 장=f"{f.title} (도곽 {f.index})", 표=hi + 1, 줄=k + 1, 자리=(round(t.cx, 1), round(t.cy, 1)),
                    동=b["bd"], 층=list(b["fl"]), 층글=b["raw"], 층칸=b["cell"], 층근거=why, 번호=_sp(t.text), 키=norm_no(t.text), 범위=bool(RANGE_RE.match(t.text)), 번호들=keys or [norm_no(t.text)], 문수=len(keys) or 1,
                    부호꼴=f"{m.group(1) or 'D'}-{m.group(2)}" if m else "",
                    w=int(sz.group(1).replace(",", "")) if sz else None, h=int(sz.group(2).replace(",", "")) if sz else None,
                    개소=next(iter(qty), 1), 개소글=bool(qty), 참조=refs, 참조글=ref_txt, 못읽음=bad, 도곽=f,
                    다른부호=[x for x in dict.fromkeys(normalize_code(*m) for m in CODE_RE.findall(txt.upper())) if x not in refs],
                    실=next((u.text.strip() for u in line if re.search(r"[가-힣A-Za-z]", u.text)), ""), 글=txt,
                    빗금=any(a <= t.cy <= b for a, b in strikes)))
            if blocks:
                prev = blocks[-1]
    return rows


# ------------------------------------------------------------------------------------------------ 2. 도면 그림
def sort_layers(plans):
    """한 판의 평면도들에서 벽 레이어와 벽이 아닌 레이어를 그림으로 정한다. 이름은 보지 않는다.
    벽 = 문 옆으로 두 겹(벽 두 겉면)이 나가는 쪽이 넷 이상이고, 문이 닫히는 자리를 가로지르는 선이 하나도 없는 레이어.
    섞인 벽 = 벽 가운데 그 레이어의 선이 문짝 자리를 덮거나 닫히는 자리 앞을 통째로 막는 문이, 두 겹으로 나가는 문보다 많은 레이어(문·창대도 같이 그린 레이어).
    벽이 아님 = 그 레이어의 선이 가로지르는 문이 둘 이상이고, 두 겹으로 나가는 쪽보다 많은 레이어(벽은 문을 가로지르지 않는다).
    문틀을 그린 레이어는 어느 쪽에도 넣지 않고, 열린 문짝 자리에 선이 있는 레이어는 '벽이 아님' 에 넣지 않는다(창·문이 막는 선일 수 있다).
    나머지는 '벽인지 못 가린 선' 이다."""
    pair, cross, own, leaf, over = defaultdict(set), defaultdict(set), set(), set(), defaultdict(set)
    for p in plans:
        a, b, c, e, h = p.measure()
        for k, v in h.items():
            over[k] |= v
        for k, v in a.items():
            pair[k] |= v
        for k, v in b.items():
            cross[k] |= v
        own |= c
        leaf |= e
    walls = {k for k, v in pair.items() if len(v) >= 4 and not cross.get(k)} - own
    mixed = {k for k in walls if len({x[0] for x in pair[k]}) < len(over.get(k, ()))}
    free = {k for k, v in cross.items() if len(v) >= 2 and len(v) > len(pair.get(k, ()))} - own - leaf
    for p in plans:
        p.walls, p.mixed, p.free, p.own, p._ready = walls, mixed, free, own, True
    return walls, free


def _floor_ko(x):
    m = re.fullmatch(r"(B?)(\d+)F?", x)
    return x if not m else f"지하{m.group(2)}층" if m.group(1) else f"{m.group(2)}층"


class Shapes:
    """한 DXF 파일의 화면에 보이는 선(레이어·도형 번호 포함)·호·원. 좌표는 dxf_source 와 같은 화면 좌표(y 아래로).
    odd = 문 크기인데 여는 호로 읽지 못한 굽은 선, fills = 칠·면·큰 곡선의 가장자리(번호와 문 사이를 막는지 볼 때만 쓴다),
    bad = 못 읽은 도형 [(자리 또는 None, 글)], words = 짧은 글자 [(x, y, 글, 레이어, 안 보이는가)], guides = 지시선 도형(LEADER·MULTILEADER)의 도형 번호."""

    def __init__(self, segs=(), arcs=(), circles=(), bad=(), odd=(), fills=(), words=(), guides=()):
        self.segs = list(segs)          # (x0, y0, x1, y1, 레이어, 도형 번호, 블록 경로)
        self.arcs = list(arcs)          # (cx, cy, r, 시작점, 가운데점, 끝점, 각도[, 블록 경로])
        self.circles = list(circles)    # (cx, cy, r[, 블록 경로])
        self.bad, self.odd, self.words = list(bad), list(odd), list(words)
        self.fills = Shapes(fills) if fills else None
        self.guides = set(guides)
        self._words = None
        self.cell = 1000.0
        self._loops = None
        self._ends, self._grid = defaultdict(list), defaultdict(list)
        for i, s in enumerate(self.segs):
            for p in (s[:2], s[2:4]):
                self._ends[self._key(p)].append((p, i))
            x0, x1, y0, y1 = min(s[0], s[2]), max(s[0], s[2]), min(s[1], s[3]), max(s[1], s[3])
            n = (x1 - x0 + y1 - y0) / self.cell
            if n < 60:
                for kx in range(int(x0 // self.cell), int(x1 // self.cell) + 1):
                    for ky in range(int(y0 // self.cell), int(y1 // self.cell) + 1):
                        self._grid[kx, ky].append(i)
            else:
                self._grid["long"].append(i)

    def _key(self, p):
        return int(p[0] // self.cell), int(p[1] // self.cell)

    def ends_near(self, p, r):
        out = []
        for kx in range(int((p[0] - r) // self.cell), int((p[0] + r) // self.cell) + 1):
            for ky in range(int((p[1] - r) // self.cell), int((p[1] + r) // self.cell) + 1):
                out += [(q, i) for q, i in self._ends.get((kx, ky), ()) if _dist(q, p) <= r]
        return out

    def ends_in_strip(self, p, n, far, wide):
        """p 에서 n 쪽으로 far 까지, 양옆 wide 안에 든 선 끝 [(점, 선 번호)]."""
        out, step = {}, self.cell
        for t in range(int(far // step) + 2):
            c = (p[0] + n[0] * t * step, p[1] + n[1] * t * step)
            for q, i in self.ends_near(c, step + wide):
                w = (q[0] - p[0]) * n[0] + (q[1] - p[1]) * n[1]
                if 0 < w <= far and abs((q[0] - p[0]) * n[1] - (q[1] - p[1]) * n[0]) <= wide:
                    out[i] = (q, i)
        return list(out.values())

    @property
    def loops(self):
        """닫힌 도형 {도형 번호: 꼭짓점}. 한 도형(이어 그린 선)의 끝이 처음과 만나는 것만."""
        if self._loops is None:
            by = defaultdict(list)
            for g in self.segs:
                by[g[5]].append(g)
            self._loops = {k: [g[:2] for g in gs] for k, gs in by.items() if 3 <= len(gs) <= 40 and _dist(gs[-1][2:4], gs[0][:2]) <= JOIN
                           and all(_dist(a[2:4], b[:2]) <= JOIN for a, b in zip(gs, gs[1:]))}
        return self._loops

    def segs_along(self, a, b):
        """선분 ab 가 지나는 칸들에 든 선."""
        ids, ks = set(self._grid.get("long", ())), {0.0, 1.0}
        for i in (0, 1):
            lo, hi = sorted((a[i], b[i]))
            for k in range(int(lo // self.cell) + 1, int(hi // self.cell) + 1):
                if b[i] != a[i]:
                    ks.add((k * self.cell - a[i]) / (b[i] - a[i]))
        ks = sorted(ks)
        for x, y in zip(ks, ks[1:]):
            m = (x + y) / 2
            ids.update(self._grid.get(self._key((a[0] + (b[0] - a[0]) * m, a[1] + (b[1] - a[1]) * m)), ()))
        return [self.segs[i] for i in ids]

    def segs_in(self, x0, y0, x1, y1):
        ids = set(self._grid.get("long", ()))
        for kx in range(int(x0 // self.cell), int(x1 // self.cell) + 1):
            for ky in range(int(y0 // self.cell), int(y1 // self.cell) + 1):
                ids.update(self._grid.get((kx, ky), ()))
        return [self.segs[i] for i in ids if max(self.segs[i][0], self.segs[i][2]) >= x0 and min(self.segs[i][0], self.segs[i][2]) <= x1
                and max(self.segs[i][1], self.segs[i][3]) >= y0 and min(self.segs[i][1], self.segs[i][3]) <= y1]

    def barriers(self, x0, y0, x1, y1):
        """사이를 막을 수 있는 선: 선 + 칠·면·큰 곡선의 가장자리."""
        return self.segs_in(x0, y0, x1, y1) + (self.fills.segs_in(x0, y0, x1, y1) if self.fills else [])

    def word(self, t):
        """도곽의 글 t 가 적힌 레이어와 화면에 보이는지 → (레이어, 보임). 도면의 글자를 따로 읽지 않았으면 (None, True)."""
        if self._words is None:
            self._words = defaultdict(list)
            for w in self.words:
                self._words[w[2]].append(w)
        h = max(t.size or 0, min(t.x1 - t.x0, t.y1 - t.y0), 1)
        got = [w for w in self._words.get(_sp(t.text), ()) if t.x0 - h <= w[0] <= t.x1 + h and t.y0 - h <= w[1] <= t.y1 + h]
        seen = [w for w in got if not w[4]]
        return (seen or got)[0][3] if got else None, bool(seen) or not got

    @property
    def notes(self):
        return sorted({w for _, w in self.bad})


_CACHE = {}


SEEN = {"LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "INSERT", "ELLIPSE", "SPLINE", "LEADER", "MLINE", "MULTILEADER", "MLEADER", "SOLID", "TRACE", "3DFACE", "HATCH", "MPOLYGON"}
PLAIN = {"POINT", "ATTDEF", "DIMENSION", "ARC_DIMENSION", "LARGE_RADIAL_DIMENSION", "WIPEOUT", "VIEWPORT", "TOLERANCE", "IMAGE", "OLE2FRAME", "RAY", "XLINE"}      # 벽·문을 그리는 도형이 아니다


def read_shapes(path):
    """DXF 파일 하나의 선·호·원을 블록까지 펼쳐 읽는다. 얼리거나 끈 레이어의 도형은 화면에 보이지 않으므로 근거로 쓰지 않는다(글자는 보이지 않는 글이라고 적어 둔다).
    읽지 못한 것(외부참조 안, 여섯 단계보다 깊은 블록, 오류, 모르는 도형)은 자리와 함께 bad 에 남긴다."""
    st = os.stat(path)
    key = (path, st.st_mtime_ns, st.st_size)
    if key in _CACHE:
        return _CACHE[key]
    from ezdxf import recover
    from .dxf_source import _clean, _clip_polygon, _ensure_eof, _tolerant_ezdxf
    _tolerant_ezdxf()
    doc, _ = recover.readfile(_ensure_eof(path))
    state = {v.dxf.name.lower(): (v.is_off(), v.is_frozen()) for v in doc.layers}
    segs, arcs, circles, bad, odd, fills, words, guides, n_ent = [], [], [], [], [], [], [], [], [0]
    flat = lambda p: (p[0], -p[1])

    def place(e):
        for k in ("insert", "start", "center", "location"):
            if e.dxf.hasattr(k):
                return flat(e.dxf.get(k))
        return None

    def edges(pts, lay, k, chain, clips):
        """칠·면·굽은 선의 가장자리(보이는 도막)."""
        got = [(*u, *v, lay, k, chain) for a, b in zip(pts, pts[1:]) if a != b for u, v in (_cut(a, b, clips) if clips else ((a, b),))]
        fills.extend(got)
        return got

    def curve(pts, lay, k, chain, clips):
        """굽은 선 하나: 문 크기의 호 꼴이면 못 읽은 여는 호로, 크면 사이를 막는 선으로 남긴다."""
        if math.hypot(max(p[0] for p in pts) - min(p[0] for p in pts), max(p[1] for p in pts) - min(p[1] for p in pts)) >= R_MIN and edges(pts, lay, k, chain, clips):
            a = _bow(pts)
            if a:
                odd.append(a)

    def walk(ents, chain, lay0, depth, clips, gone, at):
        ok = lambda p: all(_inside(c, *p) for c in clips)
        for e in ents:
            t = e.dxftype()
            if t in PLAIN or gone and t not in ("INSERT", "TEXT", "MTEXT", "ATTRIB"):
                continue
            try:
                lay = e.dxf.get("layer", "0") or "0"
                if lay == "0" and depth:
                    lay = lay0
                off, frozen = state.get(lay.lower(), (False, False))
                unseen = bool(e.dxf.get("invisible", 0))
                hid = gone or off or frozen or unseen
                if t in ("TEXT", "MTEXT", "ATTRIB"):
                    w = _sp(_clean(e.plain_text() if t == "MTEXT" else e.dxf.text))
                    if 0 < len(w) <= 20:
                        p = e.dxf.align_point if t != "MTEXT" and e.dxf.hasattr("align_point") and (e.dxf.get("halign", 0) or e.dxf.get("valign", 0)) else e.dxf.insert
                        p = p if t == "MTEXT" else e.ocs().to_wcs(p)
                        words.append((*flat(p), w, lay, hid))
                    continue
                n_ent[0] += 1
                k = n_ent[0]
                if t == "INSERT":
                    here = flat(e.dxf.insert) if at is None else at
                    walk(e.attribs, chain, lay, depth + 1, clips, gone or frozen or unseen, here)
                    blk = doc.blocks.get(e.dxf.name)
                    if blk is None or blk.block.is_xref:
                        if not hid:
                            bad.append((None, f"외부참조 '{e.dxf.name}' 안을 읽지 못함"))
                    elif depth >= 6:
                        if not hid and len(blk):
                            bad.append((here, "여섯 단계보다 깊은 블록은 읽지 못함"))
                    else:
                        for one in e.multi_insert() if e.mcount > 1 else (e,):
                            poly = _clip_polygon(one)
                            walk(one.virtual_entities(), chain + (k,), lay, depth + 1, clips + ((poly,) if poly else ()), gone or frozen or unseen, here)
                    continue
                if hid:
                    continue
                if t not in SEEN:
                    bad.append((place(e) or at, f"읽지 못하는 도형({t})"))
                    continue
                if t in ("LEADER", "MULTILEADER", "MLEADER"):
                    guides.append(k)
                if t in ("MLINE", "MULTILEADER", "MLEADER"):
                    walk(e.virtual_entities(), chain + (k,), lay, depth or 1, clips, gone, place(e) or at)
                    continue
                if t in ("SOLID", "TRACE", "3DFACE"):
                    pts = [flat(p) for p in e.wcs_vertices()]
                    edges(pts + pts[:1], lay, k, chain, clips)
                    continue
                if t in ("HATCH", "MPOLYGON"):
                    o, z = e.ocs(), e.dxf.elevation[2]
                    for path_ in e.paths:
                        v = [(p[0], p[1]) for p in getattr(path_, "vertices", ())]
                        for a, b in list(zip(v, v[1:] + v[:1])) + [(g.start_point if hasattr(g, "start_point") else g.start, g.end_point if hasattr(g, "end_point") else g.end) for g in getattr(path_, "edges", ())]:
                            edges([flat(o.to_wcs((a[0], a[1], z))), flat(o.to_wcs((b[0], b[1], z)))], lay, k, chain, clips)
                    continue
                if t == "ELLIPSE":
                    if (e.dxf.end_param - e.dxf.start_param) % (2 * math.pi) > 1e-6:
                        curve([flat(v) for v in e.vertices(e.params(9))], lay, k, chain, clips)
                    continue
                if t == "SPLINE":
                    pts = [flat(v) for v in (e.control_points if len(e.control_points) else e.fit_points)]
                    if len(pts) >= 3 and max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in (0, 1)) >= R_MIN / 2:
                        s = e.construction_tool()
                        curve([flat(v) for v in s.points(s.params(8))], lay, k, chain, clips)
                    continue
                if t == "LINE":
                    pts = [flat(e.dxf.start), flat(e.dxf.end)]
                elif t == "LEADER":
                    pts = [flat(v) for v in e.vertices]
                elif t in ("LWPOLYLINE", "POLYLINE"):
                    if t == "POLYLINE" and not (e.is_2d_polyline or e.is_3d_polyline):
                        walk(e.virtual_entities(), chain, lay, depth or 1, clips, gone, place(e) or at)
                        continue
                    pts = [flat(v) for v in (e.vertices_in_wcs() if t == "LWPOLYLINE" else e.points_in_wcs())]
                    if e.has_arc:
                        walk([a for a in e.virtual_entities() if a.dxftype() == "ARC"], chain, lay, depth or 1, clips, gone, at)
                elif t == "ARC":
                    p = [flat(v) for v in e.vertices(e.angles(3))]
                    c = flat(e.ocs().to_wcs(e.dxf.center))
                    if ok(p[0]) and ok(p[2]):
                        arcs.append((*c, e.dxf.radius, *p, (e.dxf.end_angle - e.dxf.start_angle) % 360, chain))
                        if e.dxf.radius > R_MAX:                  # 굽은 벽일 수 있는 큰 호
                            edges([flat(v) for v in e.vertices(e.angles(9))], lay, k, chain, clips)
                    elif clips:                                   # 자른 경계에 걸쳐 일부만 보이는 호
                        curve([flat(v) for v in e.vertices(e.angles(9))], lay, k, chain, clips)
                    continue
                else:
                    c = flat(e.ocs().to_wcs(e.dxf.center))
                    if ok(c):
                        circles.append((*c, e.dxf.radius, chain))
                    continue
                if t in ("LWPOLYLINE", "POLYLINE") and e.is_closed and pts:
                    pts.append(pts[0])
                for a, b in zip(pts, pts[1:]):
                    if a != b:
                        segs.extend((*u, *v, lay, k, chain) for u, v in (_cut(a, b, clips) if clips else ((a, b),)))      # 자른 경계에 걸친 선은 보이는 데까지
            except Exception as ex:
                if not gone:
                    bad.append((at, f"읽다가 오류가 난 도형({t}: {type(ex).__name__})"))
    walk(doc.modelspace(), (), "0", 0, (), False, None)
    for old in [q for q in _CACHE if q[0] == path]:
        del _CACHE[old]
    _CACHE[key] = Shapes(segs, arcs, circles, bad, odd, fills, words, guides)
    return _CACHE[key]


def _bow(pts):
    """굽은 선의 점들이 문 크기의 호 꼴이면 (중심, 한 끝, 가운데, 다른 끝), 아니면 None. 세 점을 지나는 원에서 반지름의 1/6 까지 벗어난 것(늘린 블록의 타원 호)도 받는다."""
    a, m, b = pts[0], pts[len(pts) // 2], pts[-1]
    d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1]))
    if abs(d) < 1e-6:
        return None
    q = [p[0] * p[0] + p[1] * p[1] for p in (a, m, b)]
    c = ((q[0] * (m[1] - b[1]) + q[1] * (b[1] - a[1]) + q[2] * (a[1] - m[1])) / d, (q[0] * (b[0] - m[0]) + q[1] * (a[0] - b[0]) + q[2] * (m[0] - a[0])) / d)
    r = _dist(c, a)
    if not (R_MIN * 5 / 6 <= r <= R_MAX * 7 / 6) or any(abs(_dist(c, p) - r) > r / 6 for p in pts):
        return None
    return (c, a, m, b) if SWEEP[0] <= math.degrees(_turn(c, a, m) + _turn(c, m, b)) <= OPEN_MAX else None


def _cut(a, b, polys):
    """선분 ab 가운데 자른 범위(polys, XCLIP 다각형들) 안에 보이는 도막들."""
    out = [(a, b)]
    for c in polys:
        rest = []
        for p, q in out:
            if max(p[0], q[0]) < min(v[0] for v in c) or min(p[0], q[0]) > max(v[0] for v in c) or max(p[1], q[1]) < min(v[1] for v in c) or min(p[1], q[1]) > max(v[1] for v in c):
                continue
            L, ks = _dist(p, q), {0.0, 1.0}
            for u, v in zip(c, c[1:] + c[:1]):
                z = _meet(p, q, (*u, *v))
                if z:
                    ks.add(_dist(p, z) / L)
            at = lambda k: (p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k)
            for x, y in zip(sorted(ks), sorted(ks)[1:]):
                if (y - x) * L > 1e-6 and _inside(c, *at((x + y) / 2)):
                    if rest and rest[-1][1] == at(x):
                        rest[-1] = (rest[-1][0], at(y))
                    else:
                        rest.append((at(x), at(y)))
        out = rest
    return out


def _turn(c, a, b):
    """c 를 중심으로 a 에서 b 까지 돌아간 각(0~π)."""
    return abs((math.atan2(b[1] - c[1], b[0] - c[0]) - math.atan2(a[1] - c[1], a[0] - c[0]) + math.pi) % (2 * math.pi) - math.pi)


class Outline:
    """부호 글 테두리: 원(반지름만), 알약꼴(양 끝 반원), 네모. core = 안쪽 뼈대, r = 뼈대에서 테두리까지."""

    def __init__(self, kind, x0, y0, x1, y1, r, chain=()):
        self.kind, self.core, self.r = kind, (x0, y0, x1, y1), r
        self.chain = chain              # 테두리를 그린 블록(기호 하나). 빈 것이면 도면에 바로 그린 것
        self.corner = False             # 테두리에 닿은 것이 선의 끝인지 꺾인 모서리인지 못 가린 지시선이 있는가(leaders)
        self.loose = []                 # 테두리에 딱 붙지 않은, 지시선일 수 있는 선 [(점 목록, 끝이 분명한가, 레이어. 지시선 도형·화살촉이면 None)](leaders). 막는 데만 쓴다

    def near(self, p):
        x0, y0, x1, y1 = self.core
        return min(max(p[0], x0), x1), min(max(p[1], y0), y1)

    def gap(self, p):
        """테두리까지 거리(밖이 +)."""
        if self.kind == "네모":
            x0, y0, x1, y1 = self.core
            dx, dy = max(x0 - p[0], p[0] - x1), max(y0 - p[1], p[1] - y1)
            return math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0)
        return _dist(p, self.near(p)) - self.r

    @property
    def center(self):
        return (self.core[0] + self.core[2]) / 2, (self.core[1] + self.core[3]) / 2


def find_outline(sh, t, size=None, rects=()):
    """글 t(여러 글이면 묶은 상자)를 감싼 테두리. 글 높이의 6배보다 큰 것은 테두리로 보지 않는다."""
    h = max(size or 0, min(t[3] - t[1], t[2] - t[0]), 1e-6)
    cx, cy = (t[0] + t[2]) / 2, (t[1] + t[3]) / 2
    best = [Outline("원", c[0], c[1], c[0], c[1], *c[2:4]) for c in sh.circles
            if 0.8 * h <= c[2] <= 6 * h and _dist(c, (cx, cy)) < c[2] * 0.9]
    caps = [a for a in sh.arcs if 0.5 * h <= a[2] <= 3 * h and 175 <= a[6] <= 185 and abs(a[1] - cy) < a[2] and abs(a[0] - cx) < 12 * h]
    for a in caps:
        for b in caps:
            if a[0] < b[0] and abs(a[1] - b[1]) < 1 and abs(a[2] - b[2]) < 1 and a[0] - a[2] < cx < b[0] + b[2] and b[0] - a[0] < 12 * h:
                best.append(Outline("알약", a[0], a[1], b[0], b[1], a[2], *a[7:8]))
    caps = [a for a in sh.arcs if 0.5 * h <= a[2] <= 3 * h and 175 <= a[6] <= 185 and abs(a[0] - cx) < a[2] / 2 and abs(a[1] - cy) < 12 * h]
    for a in caps:                                      # 세워 적은 글: 위아래가 둥근 알약꼴
        for b in caps:
            if a[1] < b[1] and abs(a[0] - b[0]) < 1 and abs(a[2] - b[2]) < 1 and a[4][1] < a[1] and b[4][1] > b[1] and a[1] - a[2] < cy < b[1] + b[2] and b[1] - a[1] < 12 * h:
                best.append(Outline("알약", a[0], a[1], b[0], b[1], a[2], *a[7:8]))
    for x0, y0, x1, y1 in rects:
        if x0 <= t[0] and t[2] <= x1 and y0 <= t[1] and t[3] <= y1 and y1 - y0 <= 6 * h and x1 - x0 <= 12 * h:      # 글이 통째로 든 네모만
            best.append(Outline("네모", x0, y0, x1, y1, 0))
    return min(best, key=lambda o: (o.core[2] - o.core[0] + 2 * o.r) * (o.core[3] - o.core[1] + 2 * o.r), default=None)


def leaders(sh, ol, others=(), max_steps=40):
    """테두리에 한쪽 끝이 닿아 있고 다른 끝은 바깥에 있는 선을 끝까지 따라간다 → [(점 목록(테두리 쪽부터), 끝이 분명한가)]. 나가는 각도는 보지 않는다.
    테두리를 그냥 지나가는 벽·무늬·중심선은 끝이 테두리에 있지 않다: 같은 레이어·같은 블록의 선이 그 점에서 다른 방향으로 이어지면 끝이 아니라 꺾인 모서리이고,
    그 가운데 하나라도 테두리 안쪽을 가로지르면 지나가는 선이다. 둘 다 바깥으로만 나가면 두 갈래 지시선일 수도 있어 지시선으로 두고 ol.corner 에 표시한다.
    같은 레이어·같은 블록의 선만 잇고, 이어질 선이 둘 이상이면 거기서 멈추고 '끝이 분명하지 않음' 으로 둔다.
    따라가다 다른 글의 테두리(others, 비슷한 크기의 원)에 이르면 두 지시선이 한 점에서 만난 것이다: 도형이 바뀌는 곳이 하나면 거기서 끊고, 아니면 분명하지 않다.
    정확히 붙지 않은 것은 지시선으로 읽지 않고 ol.loose 에 남긴다: 테두리에서 LEAD_GAP 안에서 홀로 끝나는 선(첫 선이 20 보다 짧게 꺾인 것 포함, 두 겹으로 그린 판의 겉면은 뺀다), 지시선 도형이거나 끝에 화살촉이 있으면
    테두리 반지름만큼 떨어지거나 테두리 안 어디에서 시작한 것까지."""
    rings = [c for c in sh.circles if 0.5 * ol.r <= c[2] <= 2 * ol.r and not (ol.kind == "원" and _dist(c, ol.center) <= JOIN)]

    def on_other(p):
        return (any(o is not ol and abs(o.gap(p)) <= max(JOIN, 0.003 * o.r) for o in others)
                or any(abs(_dist(c, p) - c[2]) <= max(JOIN, 0.003 * c[2]) for c in rings))
    touch = max(JOIN, 0.003 * ol.r)

    def follow(p, q, i):
        """선 i 를 p 에서 q 쪽으로, 이어지는 끝까지."""
        s = sh.segs[i]
        path, used, clear, ids = [p, q], {i}, True, [s[5]]
        for _ in range(max_steps):
            cur = path[-1]
            nxt = {}
            for a, j in sh.ends_near(cur, JOIN):
                g = sh.segs[j]
                if j in used or g[4] != s[4] or g[6] != s[6]:
                    continue
                b = g[2:4] if a == g[:2] else g[:2]
                if _dist(b, cur) <= JOIN or _dist(b, path[-2]) <= JOIN:      # 같은 자리에 겹쳐 그린 선
                    used.add(j)
                    continue
                nxt[round(b[0]), round(b[1])] = (b, j, g[5])
            same = [v for v in nxt.values() if v[2] in {sh.segs[u][5] for u in used}]
            pick = same if len(same) == 1 else list(nxt.values())
            if not pick:
                break
            if len(pick) > 1:
                clear = False
                break
            path.append(pick[0][0])
            used.add(pick[0][1])
            ids.append(pick[0][2])
        if on_other(path[-1]):
            cut = [k for k in range(1, len(ids)) if ids[k] != ids[k - 1]]
            if len(cut) == 1:
                path = path[:cut[0] + 1]
            else:
                clear = False
        return path, clear

    def barbed(path):
        """길의 끝에 화살촉(되돌아오는 짧은 선 둘, 칠한 세모의 두 변)이 있는가."""
        q, p = path[-1], path[-2]
        L, got = _dist(p, q), set()
        for sheet in (sh, sh.fills):
            for a, j in sheet.ends_near(q, JOIN) if sheet and L > JOIN else ():
                g = sheet.segs[j]
                t = g[2:4] if a == g[:2] else g[:2]
                w = _dist(q, t)
                if JOIN < w < 2 * ol.r and 0.7 < ((t[0] - q[0]) * (p[0] - q[0]) + (t[1] - q[1]) * (p[1] - q[1])) / (w * L) < 0.9998:
                    got.add((round(t[0]), round(t[1])))
        return len(got) >= 2

    def panel(i):
        """선 i 가 두 겹(WALL_MIN 안)으로 그려 직각 막음 선으로 이은 판(칸막이·가구)의 겉면인가. 지시선은 한 줄이다."""
        s = sh.segs[i]
        for e, f in ((s[:2], s[2:4]), (s[2:4], s[:2])):
            for a, j in sh.ends_near(e, JOIN):
                t = sh.segs[j][2:4] if a == sh.segs[j][:2] else sh.segs[j][:2]
                if sh.segs[j][4] == s[4] and JOIN < _dist(a, t) <= WALL_MIN and abs((t[0] - a[0]) * (f[0] - e[0]) + (t[1] - a[1]) * (f[1] - e[1])) <= PARALLEL * _dist(a, t) * _dist(e, f):
                    for b, k in sh.ends_near(t, JOIN):
                        z = sh.segs[k][2:4] if b == sh.segs[k][:2] else sh.segs[k][:2]
                        if sh.segs[k][4] == s[4] and (z[0] - b[0]) * (f[0] - e[0]) + (z[1] - b[1]) * (f[1] - e[1]) > 0.99 * _dist(b, z) * _dist(e, f) > 0:
                            return True
        return False
    out, seen, loose = [], set(), {}
    c, reach = ol.center, max(ol.core[2] - ol.core[0], ol.core[3] - ol.core[1]) / 2 + 2 * ol.r + 5
    reach = math.hypot(reach, reach)
    for p, i in sh.ends_near(c, reach):
        s = sh.segs[i]
        q = s[2:4] if p == s[:2] else s[:2]
        L, off = _dist(p, q), ol.gap(p)
        if abs(off) > touch or L < 20:                       # 딱 붙지 않았거나 첫 선이 아주 짧음
            if off > max(ol.r, LEAD_GAP) or s[5] in sh.loops or L <= JOIN:
                continue
            path, clear = follow(p, q, i)
            if ol.gap(path[-1]) < max(20, off + JOIN):         # 테두리 둘레에서 끝난 토막
                continue
            sure = s[5] in sh.guides or any(k in sh.guides for k in s[6]) or barbed(path)
            if sure or abs(off) <= LEAD_GAP and not panel(i) and all(frozenset((g[:2], g[2:4])) == frozenset((s[:2], s[2:4])) for _, j in sh.ends_near(p, JOIN) for g in [sh.segs[j]]):
                loose.setdefault((round(p[0]), round(p[1]), round(path[-1][0]), round(path[-1][1])), (path, clear, None if sure else s[4]))
            continue
        if ol.gap(q) <= touch or (s[5], p) in seen:
            continue
        seen.add((s[5], p))
        rest = [t for a, j in sh.ends_near(p, JOIN) for g in [sh.segs[j]] if g[4] == s[4] and g[6] == s[6] for t in [g[2:4] if a == g[:2] else g[:2]]
                if _dist(p, t) > JOIN and abs(ol.gap(t)) > touch and (t[0] - p[0]) * (q[0] - p[0]) + (t[1] - p[1]) * (q[1] - p[1]) < 0.9998 * _dist(p, t) * L]      # 그 점에서 다른 방향으로 이어지는 선(테두리 자신의 변·칸막이 줄은 뺀다)
        if rest and any(ol.gap((p[0] + (t[0] - p[0]) * k, p[1] + (t[1] - p[1]) * k)) < -JOIN for t in rest + [q] for d in [_dist(p, t)] for k in (min(20 / d, 1), 0.5, 1)):
            continue
        ol.corner = ol.corner or bool(rest)
        out.append(follow(p, q, i))
    ol.loose = list(loose.values())
    uniq = {}
    for path, clear in out:
        uniq.setdefault((round(path[0][0]), round(path[0][1]), round(path[-1][0]), round(path[-1][1])), (path, clear))
    return list(uniq.values())


def _pt_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    k = 0 if n == 0 else min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n, 0), 1)
    return _dist(p, (a[0] + k * dx, a[1] + k * dy))


def _arc(c, a, m, b, step=2.0):
    """여는 호를 실제 원호를 따라 step(mm) 간격으로 찍은 점(가운데 점을 지나는 쪽으로 돈다). 두 직선으로 바꾸지 않는다."""
    r, t0 = _dist(c, a), math.atan2(a[1] - c[1], a[0] - c[0])
    d = _turn(c, a, m) + _turn(c, m, b)
    if (a[0] - c[0]) * (m[1] - c[1]) - (a[1] - c[1]) * (m[0] - c[0]) < 0:
        d = -d
    n = max(int(abs(d) * r / step), 2)
    return [(c[0] + r * math.cos(t0 + d * k / n), c[1] + r * math.sin(t0 + d * k / n)) for k in range(n + 1)]


def _arc_gap(p, c, a, m, b):
    """점 p 에서 실제 원호까지의 거리."""
    if any(_turn(c, x, p) + _turn(c, p, y) <= _turn(c, x, y) + 1e-6 for x, y in ((a, m), (m, b))):
        return abs(_dist(p, c) - _dist(c, a))
    return min(_dist(p, a), _dist(p, b))


def _deep_line(ol, a, b):
    """선분이 테두리 안으로 들어온 깊이(밖이면 −거리). 테두리까지 거리는 선분을 따라 한 번만 줄었다 늘므로 셋으로 나눠 찾는다."""
    lo, hi = 0.0, 1.0
    at = lambda k: ol.gap((a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))
    for _ in range(40):
        x, y = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        lo, hi = (lo, y) if at(x) <= at(y) else (x, hi)
    return -min(at(lo), at(0), at(1))


def _deep_arc(ol, arc):
    c, a, m, b = arc
    if abs(ol.gap(c)) > 3 * _dist(c, a) + 6 * (ol.r + ol.core[2] - ol.core[0] + ol.core[3] - ol.core[1]):
        return -ol.gap(a)
    return -min(ol.gap(p) for p in _arc(c, a, m, b))


def _cross(a, b, c, d):
    """선분 ab 와 cd 가 만나는가(끝점이 닿는 것 포함)."""
    o = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) <= 0 and o(c, d, a) * o(c, d, b) <= 0 and not (o(a, b, c) == o(a, b, d) == 0)


def _meet(a, b, g):
    """선분 ab 가 선 g 와 만나는 점. 만나지 않으면 None."""
    if not _cross(a, b, g[:2], g[2:4]):
        return None
    x = (b[0] - a[0]) * (g[1] - a[1]) - (b[1] - a[1]) * (g[0] - a[0])
    y = (b[0] - a[0]) * (g[3] - a[1]) - (b[1] - a[1]) * (g[2] - a[0])
    t = x / (x - y) if x != y else 0
    return g[0] + (g[2] - g[0]) * t, g[1] + (g[3] - g[1]) * t


def _two_ply(segs, width):
    """문 폭의 절반 넘게 가로지르는 나란한 두 줄(벽·칸막이의 두 겉면일 수 있는 것)이 있는가. segs = 문의 축으로 옮긴 선분들."""
    rows = []                                              # [방향각, 원점에서 떨어진 거리, 가로 구간들]
    for a, b in segs:
        a, b = sorted((a, b))
        L = _dist(a, b)
        if L <= JOIN:
            continue
        th, off = math.atan2(b[1] - a[1], b[0] - a[0]), (a[1] * (b[0] - a[0]) - a[0] * (b[1] - a[1])) / L
        for r in rows:
            if abs(r[0] - th) <= 0.01 and abs(r[1] - off) <= 2 * JOIN:
                r[2].append((a[0], b[0]))
                break
        else:
            rows.append([th, off, [(a[0], b[0])]])
    full = [r for r in rows if _union(r[2]) > width / 2]
    return any(abs(r[0] - s[0]) <= 0.02 and PLY_MIN <= abs(r[1] - s[1]) <= WALL_MAX for i, r in enumerate(full) for s in full[i + 1:])


def _union(iv):
    """구간들이 덮는 길이."""
    cov, cur = 0.0, -math.inf
    for a, b in sorted(iv):
        cov += max(b - max(a, cur), 0)
        cur = max(cur, b)
    return cov


class Frame:
    """평면도에 그려진 문틀: 닫히는 자리를 사이에 두고 마주 선, 두께·깊이가 같은 닫힌 도형 둘.
    축 = 틀 도형의 변 방향, 원점 = 경첩. in0·in1 = 안쪽 면, out0·out1 = 바깥 끝, v0·v1 = 틀 깊이."""

    def __init__(self, o, u, in0, in1, out0, out1, v0, v1, layers=()):
        self.layers = set(layers)
        self.o, self.u, self.in0, self.in1, self.out0, self.out1, self.v0, self.v1 = o, u, in0, in1, out0, out1, v0, v1
        self.안, self.바깥 = in1 - in0, out1 - out0
        self.가운데 = (self.안 + self.바깥) / 2

    def loc(self, p):
        d = (p[0] - self.o[0], p[1] - self.o[1])
        return d[0] * self.u[0] + d[1] * self.u[1], -d[0] * self.u[1] + d[1] * self.u[0]

    def at(self, k, s=0.0):
        return self.o[0] + self.u[0] * k - self.u[1] * s, self.o[1] + self.u[1] * k + self.u[0] * s

    def beside(self, g):
        """문틀 깊이 안에서 문이 닫히는 줄과 나란한 선(문이 든 큰 틀의 선)."""
        p, q = self.loc(g[:2]), self.loc(g[2:4])
        return all(self.v0 - JOIN <= t[1] <= self.v1 + JOIN for t in (p, q)) and abs(p[1] - q[1]) <= PARALLEL * abs(p[0] - q[0])

    def __str__(self):
        return f"문틀 바깥 끝 사이 {self.바깥:.0f}·틀 가운데 사이 {self.가운데:.0f}·안쪽 {self.안:.0f}"


def _axis(pts, u):
    """닫힌 도형의 가장 긴 변으로 정한, u 에 가까운 방향의 축. 변이 u 와 나란하지도 직각이지도 않으면 None."""
    a, b = max(zip(pts, pts[1:] + pts[:1]), key=lambda e: _dist(*e))
    L = _dist(a, b)
    if L <= 0:
        return None
    e = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    if abs(e[0] * u[0] + e[1] * u[1]) < 0.5:
        e = (-e[1], e[0])
    k = e[0] * u[0] + e[1] * u[1]
    e = e if k > 0 else (-e[0], -e[1])
    return e if abs(e[0] * u[1] - e[1] * u[0]) <= PARALLEL else None


def _frame_on(sh, p, q):
    """닫힌 자리일 수 있는 선분 p(경첩)~q 의 양쪽 문틀 → [Frame]. 두께를 정해 두지 않고, 양쪽에 같은 꼴로 그려진 것만 문틀로 본다."""
    L = _dist(p, q)
    u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
    side = []
    for z, sg in ((p, 1), (q, -1)):
        got = {}
        for g in sh.segs_in(z[0] - LEAF_BAND, z[1] - LEAF_BAND, z[0] + LEAF_BAND, z[1] + LEAF_BAND):
            pts = sh.loops.get(g[5])
            e = _axis(pts, u) if pts else None
            if e is None:
                continue
            k = [((t[0] - z[0]) * e[0] + (t[1] - z[1]) * e[1]) * sg for t in pts]       # 문에서 벽 쪽이 −
            s = [-(t[0] - z[0]) * e[1] + (t[1] - z[1]) * e[0] for t in pts]
            # 문이 닫히는 줄을 가로막고 서 있고, 안쪽 면이 경첩(호 끝)에서 문짝 두께 안에 있는 도형
            if -LEAF_BAND <= max(k) <= JOIN and min(s) <= 0 <= max(s):
                got[round(min(k)), round(max(k)), round(min(s)), round(max(s))] = (e, pts, max(k) - min(k), max(s) - min(s), g[4])
        side.append(list(got.values()))
    out = {}
    for ea, pa, ta, da, la in side[0]:
        for eb, pb, tb, db, lb in side[1]:
            if abs(ta - tb) > JOIN or abs(da - db) > JOIN or abs(ea[0] * eb[1] - ea[1] * eb[0]) * L > JOIN:
                continue
            f = Frame(p, ea, 0, 0, 0, 0, 0, 0)
            A, B = [f.loc(t) for t in pa], [f.loc(t) for t in pb]
            f = Frame(p, ea, max(t[0] for t in A), min(t[0] for t in B), min(t[0] for t in A), max(t[0] for t in B),
                      min(t[1] for t in A + B), max(t[1] for t in A + B), (la, lb))
            out[round(f.in0), round(f.in1), round(f.out0), round(f.out1)] = f
    return list(out.values())


def _hole_on(sh, p, q):
    """문틀이 없는 문: 닫힌 자리 양 끝에 벽(칸막이) 두 겹이 끝나며 막음 선이 그려진 자리 사이의 폭. 없으면 None."""
    L = _dist(p, q)
    u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
    ends = []
    for z, sg in ((p, 1), (q, -1)):
        f = lambda t: (((t[0] - z[0]) * u[0] + (t[1] - z[1]) * u[1]) * sg, -(t[0] - z[0]) * u[1] + (t[1] - z[1]) * u[0])
        near = [(f(g[:2]), f(g[2:4])) for g in sh.segs_in(z[0] - LEAF_BAND, z[1] - LEAF_BAND, z[0] + LEAF_BAND, z[1] + LEAF_BAND)]
        got = set()
        for a, b in near:
            if abs(a[0] - b[0]) <= JOIN and abs(a[1] - b[1]) > JOIN and -LEAF_BAND <= a[0] <= JOIN and min(a[1], b[1]) <= JOIN and max(a[1], b[1]) >= -JOIN:
                # 막음 선 양 끝에서 벽 겉면 두 줄이 문 반대쪽으로 나간다
                if all(any(_dist(e, x) <= JOIN and y[0] < x[0] - JOIN and abs(y[1] - x[1]) <= PARALLEL * abs(y[0] - x[0])
                           for g in near for x, y in (g, g[::-1])) for e in (a, b)):
                    got.add(round(a[0], 1))
        if len(got) != 1:
            return None
        ends.append(got.pop())
    return L - ends[0] - ends[1]


class Door:
    """문 그림: 여는 호 하나(외여닫이) 또는 마주 보는 둘(양여닫이). leaves = [(경첩, 호 한 끝, 호 가운데, 호 다른 끝)]."""

    def __init__(self, leaves, spans):
        self.leaves, self.spans = leaves, spans      # spans: 문이 닫힌 자리일 수 있는 선분들 [(점, 점)]
        self.id = None
        rs = [(l[0], max(_dist(l[0], l[1]), _dist(l[0], l[3]))) for l in leaves]
        self.box = min(c[0] - r for c, r in rs), min(c[1] - r for c, r in rs), max(c[0] + r for c, r in rs), max(c[1] + r for c, r in rs)
        self.frame, self.frame_why, self.hole, self.leaf_lines, self.shut_lines = None, "문틀을 아직 재지 않음", None, [], []
        self.leaf_layers = set()
        self.slack = None               # 이 도면에 그려진 가장 두꺼운 문틀(문틀을 하나도 못 쟀으면 None)

    def measure(self, sh):
        """그려진 선으로 재는 것: 양쪽 문틀(있는 쪽이 닫히는 자리), 벽에 뚫린 폭, 실제 문짝 선."""
        two = len(self.leaves) == 2
        c, a, _, b = self.leaves[0]
        sides = [self.spans[0]] if two else [(c, a), (c, b)]
        got = [(s, f) for s in sides for f in _frame_on(sh, *s)]
        if len(got) == 1:
            shut, self.frame = got[0]
            self.frame_why = ""
        else:
            shut = sides[0] if two else None
            self.frame_why = ("닫히는 자리 양쪽에 짝이 맞는 문틀 도형을 못 찾음 → 폭을 잴 수 없음" if not got else
                              f"문틀로 볼 수 있는 도형 짝이 {len(got)}개 → 어느 것이 문틀인지 못 가림")
        if self.frame is None:
            h = [(s, w) for s in sides for w in [_hole_on(sh, *s)] if w]
            if len(h) == 1:
                self.hole = h[0][1]
        for c, a, _, b in self.leaves:
            for e in (a, b):
                closed = shut is not None and (_pt_seg(e, *shut) <= LEAF_BAND)
                got = _leaf_segs(sh, c, e)
                for g in got:
                    (self.leaf_lines if not closed and _leaf_span(c, e, g) else self.shut_lines).append(g[:2])
                self.leaf_layers |= set() if closed else {g[2] for g in got}
                if self.frame and not closed and _leaf_cover(c, e, got) < LEAF_COVER:
                    self.frame, self.frame_why = None, "열린 자리에 경첩에서 여는 호 끝까지 가는 문짝 선이 없음(닫히는 자리를 지나는 선만 있음) → 어느 쪽이 닫히는 자리인지 모름"

    def deep(self, ol, wide=False):
        """테두리 안으로 여는 호나 문짝 선이 들어온 깊이(mm, 밖이면 −거리). wide: 닫힌 자리의 선까지(다른 문이 걸렸는지 볼 때)."""
        c, b = ol.center, self.box
        far = math.hypot(max(b[0] - c[0], c[0] - b[2], 0), max(b[1] - c[1], c[1] - b[3], 0)) - ol.r - max(ol.core[2] - ol.core[0], ol.core[3] - ol.core[1])
        if far > 2 * R_MAX:                          # 멀리 떨어진 문: 가장 가까울 수 있는 거리로 충분하다
            return -far
        v = [_deep_arc(ol, l) for l in self.leaves] + [_deep_line(ol, *g) for g in self.leaf_lines]
        if wide:
            v += [_deep_line(ol, *g) for g in self.shut_lines + self.spans]
        return max(v)

    def may_be(self, w):
        """폭 w 인 문일 수 있는가(후보에서 뺄 때만 쓴다). 어디에서 어디까지 적었는지, 문틀을 바르게 쟀는지 모르므로 그 문에 그려진 틀 두께만큼 여유를 둔다:
        문틀을 쟀으면 안쪽 폭 − 두께 ≤ w ≤ 바깥 끝 사이 + 두께, 벽에 뚫린 폭만 있으면 w ≤ 그 폭 + 이 도면에 그려진 가장 두꺼운 문틀 두 쪽(self.slack). 못 쟀으면 그럴 수 있다."""
        if not w:
            return True
        if self.frame:
            t = (self.frame.바깥 - self.frame.안) / 2
            return self.frame.안 - t - JOIN <= w <= self.frame.바깥 + t + JOIN
        return self.hole is None or self.slack is None or w <= self.hole + 2 * self.slack + JOIN

    def in_leaf(self, g):
        """선 g 가 열린 문짝이 놓인 자리(경첩~호 끝, 문짝 두께) 안에 통째로 들어 있는가."""
        for c, a, _, b in self.leaves:
            for e in (a, b):
                L = _dist(c, e)
                if self.frame and _pt_seg(e, *self.shut()[0]) > LEAF_BAND and all(
                        -LEAF_BAND <= ((p[0] - c[0]) * (e[0] - c[0]) + (p[1] - c[1]) * (e[1] - c[1])) / L <= L + LEAF_BAND
                        and abs((p[1] - c[1]) * (e[0] - c[0]) - (p[0] - c[0]) * (e[1] - c[1])) / L <= LEAF_BAND for p in (g[:2], g[2:4])):
                    return True
        return False

    def shut(self):
        """문이 닫히는 줄 [(점, 점)]. 문틀을 쟀으면 바깥 끝에서 바깥 끝까지 하나, 못 쟀으면 그럴 수 있는 줄 모두."""
        if self.frame:
            return [(self.frame.at(self.frame.out0), self.frame.at(self.frame.out1))]
        return self.spans if len(self.leaves) == 2 else [(l[0], e) for l in self.leaves for e in (l[1], l[3])]

    def width_text(self):
        return str(self.frame) if self.frame else f"벽에 뚫린 폭 {self.hole:.0f}" if self.hole else "폭을 못 잼"

    def gap(self, p):
        """점 p 에서 문 그림(경첩~호 끝 두 줄과 실제 여는 호)까지의 거리."""
        return min(min(_pt_seg(p, c, a), _pt_seg(p, c, b), _arc_gap(p, c, a, m, b)) for c, a, m, b in self.leaves)

    @property
    def center(self):
        xs = [q for l in self.leaves for q in l]
        return sum(q[0] for q in xs) / len(xs), sum(q[1] for q in xs) / len(xs)

    def points(self):
        out = []
        for c, a, m, b in self.leaves:
            for p, q in ((c, a), (c, b), (a, m), (m, b)):
                out += [(p[0] + (q[0] - p[0]) * k / 8, p[1] + (q[1] - p[1]) * k / 8) for k in range(9)]
        return out

    def __str__(self):
        c = self.center
        return f"문그림#{self.id}({'양여닫이' if len(self.leaves) == 2 else '외여닫이'}, 문짝 {'+'.join(f'{_dist(l[0], l[1]):.0f}' for l in self.leaves)}, 자리 {c[0]:.0f},{c[1]:.0f})"


def _leaf_segs(sh, c, e):
    """경첩 c ~ 호 끝 e 의 문짝 두께 안에 나란히 그려진 선들(그려진 그대로). 문짝보다 길게 지나가는 벽선은 뺀다."""
    L, out = _dist(c, e), []
    u = ((e[0] - c[0]) / L, (e[1] - c[1]) / L)
    f = lambda p: ((p[0] - c[0]) * u[0] + (p[1] - c[1]) * u[1], -(p[0] - c[0]) * u[1] + (p[1] - c[1]) * u[0])
    for s in sh.segs_in(min(c[0], e[0]) - LEAF_BAND, min(c[1], e[1]) - LEAF_BAND, max(c[0], e[0]) + LEAF_BAND, max(c[1], e[1]) + LEAF_BAND):
        a, b = f(s[:2]), f(s[2:4])
        if (abs(a[1] - b[1]) <= PARALLEL * abs(a[0] - b[0]) and max(abs(a[1]), abs(b[1])) <= LEAF_BAND
                and min(a[0], b[0]) >= -LEAF_BAND and max(a[0], b[0]) <= L + LEAF_BAND):
            out.append((s[:2], s[2:4], s[4]))
    return out


def _leaf_span(c, e, s):
    """문짝 자리의 선 s 가 경첩 c 에서 재어 어디에서 어디까지인가. 경첩 뒤로 문짝 두께의 반 넘게 나간 짧은 선은 문짝이 아니라 문틀의 변이므로 None."""
    L = _dist(c, e)
    a, b = sorted(((p[0] - c[0]) * (e[0] - c[0]) + (p[1] - c[1]) * (e[1] - c[1])) / L for p in s[:2])
    return (a, b) if a >= -LEAF_BAND / 2 or b > L / 2 else None


def _leaf_cover(c, e, segs):
    """경첩 c ~ 호 끝 e 를 문짝 선들(_leaf_segs 가 고른 것)이 덮는 비율. 경첩 쪽에서 시작해 호 끝 쪽에서 끝나지 않으면 0."""
    L = _dist(c, e)
    iv = sorted(v for s in segs for v in [_leaf_span(c, e, s)] if v)
    if not iv or iv[0][0] > LEAF_BAND or max(b for _, b in iv) < L - LEAF_BAND:
        return 0.0
    cov = cur = 0.0
    for a, b in iv:
        a, b = max(a, cur), min(b, L)
        if b > a:
            cov, cur = cov + b - a, b
    return cov / L


def _in_front(g, p, q, f=None):
    """선 g 가 문이 닫히는 줄 p~q 바로 앞(문틀 깊이 안)에서 문 폭(문틀 f 를 쟀으면 문틀 안쪽)을 통째로 막는가. 벽이면 드나들 수 없으므로 벽이 아니라 문턱·창대·문 자신의 선이다."""
    w = _dist(p, q)
    lo, hi = (f.in0 - f.out0 + JOIN, f.in1 - f.out0 - JOIN) if f else (LEAF_BAND, w - LEAF_BAND)
    u = ((q[0] - p[0]) / w, (q[1] - p[1]) / w)
    k, s = zip(*[((t[0] - p[0]) * u[0] + (t[1] - p[1]) * u[1], -(t[0] - p[0]) * u[1] + (t[1] - p[1]) * u[0]) for t in (g[:2], g[2:4])])
    return max(map(abs, s)) <= FRAME_DEPTH and min(k) <= lo and max(k) >= hi


def find_doors(sh, box):
    """도곽 안의 문 그림 → (문 목록, 문짝 선을 못 찾은 호 목록). 여는 호 + 경첩에서 호 끝까지 가는 문짝 선이 있어야 문이다."""
    inside = lambda c: box[0] <= c[0] <= box[2] and box[1] <= c[1] <= box[3]
    one, odd = {}, [a for a in sh.odd if inside(a[0])]
    for cx, cy, r, a, m, b, sw, *_ in sh.arcs:
        if not (R_MIN <= r <= R_MAX and SWEEP[0] <= sw <= OPEN_MAX and inside((cx, cy))):
            continue
        if sw > SWEEP[1]:
            odd.append(((cx, cy), a, m, b))
            continue
        k = (round(cx / 5), round(cy / 5), *sorted([(round(a[0] / 5), round(a[1] / 5)), (round(b[0] / 5), round(b[1] / 5))]))
        if k in one:
            continue
        c = (cx, cy)
        ca, cb = _leaf_cover(c, a, _leaf_segs(sh, c, a)), _leaf_cover(c, b, _leaf_segs(sh, c, b))      # 닫힌 자리를 지나가는 긴 선(벽선·중심선)은 문짝이 아니다
        if max(ca, cb) < LEAF_COVER:
            odd.append((c, a, m, b))
            continue
        # 닫힌 자리: 문짝 선이 있는 쪽의 반대. 둘 다 선이 있으면(틀 선) 둘 다 남긴다
        spans = [(c, b)] if cb < LEAF_COVER else [(c, a)] if ca < LEAF_COVER else [(c, a), (c, b)]
        one[k] = Door([(c, a, m, b)], spans)
    ds, used, out = list(one.values()), set(), []
    for i, d in enumerate(ds):
        if i in used:
            continue
        c, a, _, b = d.leaves[0]
        mate = []
        for j in range(i + 1, len(ds)):
            if j in used:
                continue
            c2, a2, _, b2 = ds[j].leaves[0]
            for e in (a, b):
                for e2 in (a2, b2):
                    # 두 호의 끝이 만나고 두 경첩이 그 점을 사이에 두고 한 줄이면 마주 보는 두 짝
                    if _dist(e, e2) <= PAIR and _dist(c, c2) > 0.95 * (_dist(c, e) + _dist(e2, c2)) and _pt_seg(e, c, c2) <= 60:
                        mate.append((j, c2))
        if len({m[0] for m in mate}) == 1:
            j, c2 = mate[0]
            used.add(j)
            out.append(Door(d.leaves + ds[j].leaves, [(c, c2)]))
        else:
            out.append(d)
    for k, d in enumerate(sorted(out, key=lambda d: (round(d.center[1]), round(d.center[0]))), 1):
        d.id = k
    return out, odd


class Mark:
    """평면도의 문 번호 글 또는 창호 부호 글 하나."""

    def __init__(self, name, box, size, ol, lds, counted=None, shown=True):
        self.name, self.box, self.size, self.outline, self.leaders, self.counted, self.shown = name, box, size, ol, lds, counted, shown
        self.pos = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        self.zone = ol or Outline("네모", *box, 0)      # 테두리를 못 읽었으면 글 상자(부호는 PlanReader 가 이 도면의 부호 원만 한 원으로 바꾼다)

    @property
    def tips(self):
        return [(p[-1], ok) for p, ok in self.leaders]

    @property
    def led(self):
        """지시선이 분명히 있는가(테두리에 모서리가 닿은 선만 있는 것은 아니다)."""
        return bool(self.leaders) and not self.outline.corner


class PlanReader:
    """창호평면도 한 장. used = 프로그램이 평면도 집계에 넣은 부호 [(부호, 종류, 번호, 글, 글)] (plan_counts.plan_frames 의 세 번째)."""

    def __init__(self, frame, floors, used, numbers, codes, shapes=None, kinds=()):
        self.frame, self.floors, self.title = frame, tuple(floors), f"{frame.title} (도곽 {frame.index})"
        self.sh = sh = shapes if shapes is not None else read_shapes(frame.source)
        box = frame.bounds
        self.bad = sorted({w for p, w in sh.bad if p is None or box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]})     # 이 도곽에서 못 읽은 도형(자리를 모르는 것 포함)
        self.doors, self.odd = find_doors(sh, box)      # odd: 문 크기의 호인데 문짝 선을 못 찾았거나 호로 읽지 못해 문인지 못 가린 것
        rects = [r for r in getattr(frame, "rects", ()) or ()]
        texts = [t for t in frame.texts if not getattr(t, "dimension", False)]      # 돌려 적은 글도 본다

        def mark(name, ts, counted=None):
            b = (min(t.x0 for t in ts), min(t.y0 for t in ts), max(t.x1 for t in ts), max(t.y1 for t in ts))
            size = min(min(t.y1 - t.y0, t.x1 - t.x0) for t in ts)
            return Mark(name, b, size, find_outline(sh, b, size, rects), [], counted, all(sh.word(t)[1] for t in ts))
        self.zoom = next((w for w in [frame.title] + [t.text for t in texts if sh.word(t)[1]] if ZOOM_RE.fullmatch(_sp(w))), "")
        # 창호 부호 글: 집계에 든 것(used)과, 그 밖에 이 층에 적힌 것 모두(세워 적은 것, 두 줄로 적은 것, 하이픈이나 테두리가 없는 것. 참조·일람표에 없는 부호도)
        self.codes, self.others, seen = [], [], set()
        put = lambda m: (self.codes if m.name in codes else self.others).append(m)
        for code, _, _, a, b in used:
            if id(a) not in seen or id(b) not in seen:
                put(mark(code, [a] if a is b else [a, b], True))
                seen |= {id(a), id(b)}
        kinds = set(kinds) | {u[0].split("-")[0] for u in used}
        tops, nums, plain = [], [], []
        twin = lambda m, k: any(g.name == m.name and _dist(g.pos, m.pos) <= max(k * g.size, 1) for g in self.codes + self.others)
        for t in texts:
            w = t.text.strip().upper()
            m = CODE_RE.fullmatch(w) or re.fullmatch(r"([A-Z]{2,5})\s*(\d{1,3}(?:-\d+)?[A-Z]?)", w)
            if id(t) in seen or norm_no(w) in numbers or not sh.word(t)[1]:
                if id(t) not in seen and sh.word(t)[1]:
                    plain.append(t)
                continue
            known = m and (m.group(1) in kinds or m.group(1)[-1] in "DW")       # 창호 부호의 종류 글자(이 도면·일람표에 쓰인 것, 문 D·창 W)
            if m:
                g = mark(normalize_code(*m.groups()), [t], False)
                if known or "-" in w and g.outline:
                    if not twin(g, 1):
                        put(g)
                    continue
            if re.fullmatch(r"[A-Z]{2,5}", w):
                tops.append(t)
            elif re.fullmatch(r"\d{1,3}(-\d+)?[A-Z]?", w):
                nums.append(t)
            plain.append(t)
        for t in tops:                        # 종류와 번호를 두 줄로 적은 부호
            m, w = mark(t.text.strip().upper(), [t], False), t.text.strip().upper()
            n = ([u for u in nums if m.outline.gap((u.cx, u.cy)) < 0] if m.outline else
                 [u for u in nums if w in kinds and u.angle == t.angle and _dist((u.cx, u.cy), m.pos) <= 2.5 * m.size])
            if len(n) == 1 or n and w in kinds:
                m.name = normalize_code(w, n[0].text.strip().upper()) if len(n) == 1 else f"{w}-?"
                if not twin(m, 3):
                    put(m)
        rs = sorted(m.outline.r for m in self.codes + self.others if m.outline and m.outline.kind == "원")
        for m in self.codes + self.others:
            if m.outline is None and rs:
                m.zone = Outline("원", *m.pos, *m.pos, rs[len(rs) // 2])
        # 문 번호 글. bare = 테두리 없는 같은 글(숫자만이면 치수·실 번호와 가릴 수 없어 문 번호로 세지 않고 따로 둔다)
        self.numbers, self.bare, self.strays, loose = [], [], [], []
        for t in plain:
            k = norm_no(t.text)
            if k in numbers and NO_RE.match(t.text):
                m = mark(k, [t])
                (self.numbers if m.outline else self.bare).append(m)
            elif NO_RE.match(t.text) or RANGE_RE.match(t.text):
                loose.append(mark(k, [t]))
        # strays = 문일람표에 없거나 테두리를 못 읽은 번호꼴 글: 문 번호와 같은 꼴의 테두리가 있거나 영문자로 시작하는 것(숫자뿐인 맨글은 치수일 수 있다)
        rims = {m.outline.kind for m in self.numbers} - {"네모"}
        self.strays = [m for m in loose + self.bare if re.match(r"[A-Z]", m.name) or m.outline and m.outline.kind in rims]
        self._ready, self.walls, self.mixed, self.free, self._gaps, self._rooms, self._near, self._over, self._shut = False, set(), set(), set(), None, None, {}, {}, {}
        self.own, self._slots = set(), None
        marks = self.numbers + self.codes + self.others + self.strays
        lines = [m.outline for m in marks if m.outline]
        for m in marks:
            m.leaders = leaders(sh, m.outline, lines) if m.outline else []
        self._lead = {frozenset((a, b)) for m in marks for path, _ in m.leaders for a, b in zip(path, path[1:])}
        self._rings = defaultdict(list)        # 칸마다 그 칸에 걸친 글 테두리
        for o in {id(m.outline): m.outline for m in marks if m.outline}.values():
            a, b = sh._key((o.core[0] - o.r - 1, o.core[1] - o.r - 1)), sh._key((o.core[2] + o.r + 1, o.core[3] + o.r + 1))
            for kx in range(a[0], b[0] + 1):
                for ky in range(a[1], b[1] + 1):
                    self._rings[kx, ky].append(o)

    # -- 지시선 끝이 닿는 문
    def touched(self, tip):
        return [d for d in self.doors if d.gap(tip) <= TOUCH]

    def odd_near(self, p, r):
        return any(_arc_gap(p, *a) <= r for a in self.odd)

    def linked(self, mark):
        """지시선으로 이어진 문 → (문 목록, 까닭). 까닭이 ''이면 지시선마다 문이 꼭 하나씩 정해진 것."""
        if mark.outline is None:
            return [], "테두리를 못 찾음"
        if not mark.leaders:
            return [], "지시선 없음"
        out = []
        for tip, clear in mark.tips:
            if not clear:
                return out, "지시선이 갈라져 끝이 분명하지 않음"
            ds = self.touched(tip)
            if self.odd_near(tip, TOUCH):
                return out + ds, f"지시선 끝({tip[0]:.0f},{tip[1]:.0f}) 둘레에 문인지 못 가린 호가 있음(문짝 선을 못 찾음)"
            if len(ds) != 1:
                return out + ds, (f"지시선 끝({tip[0]:.0f},{tip[1]:.0f}) 둘레에 문 후보 {len(ds)}개" if ds
                                  else f"지시선 끝({tip[0]:.0f},{tip[1]:.0f})에 문 그림(문짝 선 + 여는 호)이 없음")
            out += [d for d in ds if d not in out]
        return out, ""

    def led_to(self, mark, d):
        """글 mark 의 지시선(딱 붙지 않은 것 포함) 가운데 끝이 문 d 에 닿은 것이 있는가."""
        return any(d in self.touched(path[-1]) for path, *_ in mark.leaders + (mark.outline.loose if mark.outline else []))

    def astray(self, mark, d):
        """글 mark 의 테두리에 딱 붙지는 않았지만 지시선일 수 있는 선(Outline.loose)이 문 d 하나를 가리키지 않으면 그 글(없으면 빈 글).
        벽만 그린 레이어의 선은 벽 끝이 테두리 옆에 온 것이므로 뺀다(지시선 도형이거나 화살촉이 있으면 뺀 것 없이 본다)."""
        for path, ok, lay in mark.outline.loose if mark.outline else ():
            p, q = path[0], path[-1]
            if lay not in self.walls - self.mixed and not (ok and self.touched(q) == [d]):
                return (f"{mark.name} 테두리에 딱 붙지 않은, 지시선일 수 있는 선이 있음({p[0]:.0f},{p[1]:.0f} 에서 {q[0]:.0f},{q[1]:.0f} 까지"
                        + ("" if ok else ", 끝이 갈라짐") + ") → 지시선이면 " + ("이 문이 아닐 수 있음" if d is not None else "틀의 범위가 달라질 수 있음"))
        return ""

    # -- 그려진 선으로 재기(판정할 때만 한 번)
    def measure(self):
        """문마다 문틀·문짝 선을 재고, 레이어마다 벽·벽 아님의 근거를 센다 → ({레이어: 문 옆으로 두 겹이 나가는 쪽들}, {레이어: 가로질리는 문들}, 문틀 레이어,
        열린 문짝 자리의 레이어, {레이어: 문짝 자리를 덮거나 닫히는 자리 앞을 통째로 막는 문들})."""
        pair, cross, own, leaf, over = defaultdict(set), defaultdict(set), set(), set(), defaultdict(set)
        for d in self.doors:
            d.measure(self.sh)
        slack = max(((d.frame.바깥 - d.frame.안) / 2 for d in self.doors if d.frame), default=None)
        for d in self.doors:
            d.slack = slack
            f = d.frame
            own |= f.layers if f else set()
            leaf |= d.leaf_layers
            for c, a, _, b in d.leaves:
                for e in (a, b):
                    by = defaultdict(list)
                    for g in _leaf_segs(self.sh, c, e):
                        by[g[2]].append(g)
                    for lay, x in by.items():
                        if _leaf_cover(c, e, x) >= LEAF_COVER:
                            over[lay].add(id(d))
            if f:
                p, q = d.shut()[0]
                for g in self.sh.segs_in(min(p[0], q[0]) - FRAME_DEPTH, min(p[1], q[1]) - FRAME_DEPTH, max(p[0], q[0]) + FRAME_DEPTH, max(p[1], q[1]) + FRAME_DEPTH):
                    if _in_front(g, p, q, f):
                        over[g[4]].add(id(d))
            for p, q in d.shut():
                for z, w in ((p, q), (q, p)):
                    L = _dist(z, w)
                    u, v = ((z[0] - w[0]) / L, (z[1] - w[1]) / L), defaultdict(list)
                    for e, i in self.sh.ends_near(z, FRAME_DEPTH):
                        g = self.sh.segs[i]
                        t = g[2:4] if e == g[:2] else g[:2]
                        k = (t[0] - e[0]) * u[0] + (t[1] - e[1]) * u[1]
                        if (k > FRAME_DEPTH and (e[0] - z[0]) * u[0] + (e[1] - z[1]) * u[1] >= -LEAF_BAND
                                and abs(-(t[0] - e[0]) * u[1] + (t[1] - e[1]) * u[0]) <= PARALLEL * k):
                            v[g[4]].append(-(e[0] - z[0]) * u[1] + (e[1] - z[1]) * u[0])
                    for lay, x in v.items():
                        if max(x) - min(x) >= WALL_MIN:
                            pair[lay].add((id(d), round(z[0]), round(z[1])))
            if f:
                a, b = f.at(f.in0 + JOIN), f.at(f.in1 - JOIN)
                for g in self.sh.segs_along(a, b):
                    x, y = f.loc(g[:2]), f.loc(g[2:4])
                    if min(x[1], y[1]) < f.v0 - JOIN and max(x[1], y[1]) > f.v1 + JOIN and _cross(a, b, g[:2], g[2:4]):
                        cross[g[4]].add(id(d))
        return pair, cross, own, leaf, over

    def _caps(self):
        """벽이 끝나는 곳 [(가운데 점, 벽이 없는 쪽 방향, 반 두께, 막음 선이 있는가)]: 막음 선(벽 선의 양 끝에서 벽 겉면 두 줄이 같은 쪽으로만 나가는 것)과, 막음 선 없이 겉면 두 줄이 나란히 끝난 곳."""
        out, tips = [], []
        for g in self.sh.segs_in(*self.frame.bounds):
            L = _dist(g[:2], g[2:4])
            if g[4] not in self.walls or L <= 20:
                continue
            u = ((g[2] - g[0]) / L, (g[3] - g[1]) / L)
            if L <= 1000:
                n, side = (u[1], -u[0]), []
                for e in (g[:2], g[2:4]):
                    v = set()
                    for p, i in self.sh.ends_near(e, JOIN):
                        h = self.sh.segs[i]
                        q = h[2:4] if p == h[:2] else h[:2]
                        w = _dist(p, q)
                        if h[4] in self.walls and w > JOIN:
                            k = ((q[0] - p[0]) * n[0] + (q[1] - p[1]) * n[1]) / w
                            if abs(k) >= 0.985:
                                v.add(1 if k > 0 else -1)
                    side.append(v)
                if side[0] == side[1] and len(side[0]) == 1:
                    k = -next(iter(side[0]))
                    out.append((((g[0] + g[2]) / 2, (g[1] + g[3]) / 2), (n[0] * k, n[1] * k), L / 2, True))
            for e, d in ((g[:2], (-u[0], -u[1])), (g[2:4], u)):           # 겉면 선이 다른 벽 선과 이어지지 않고 끝난 곳
                near = [h for h in self.sh.segs_in(e[0] - JOIN, e[1] - JOIN, e[0] + JOIN, e[1] + JOIN) if h[4] in self.walls and _pt_seg(e, h[:2], h[2:4]) <= JOIN]
                if all((x[0] - e[0]) * d[0] + (x[1] - e[1]) * d[1] <= -0.985 * _dist(x, e) for h in near for x in (h[:2], h[2:4]) if _dist(x, e) > JOIN):
                    tips.append((*e, *e, d, 0, ()))
        T, used = Shapes(tips), set()
        for i, t in enumerate(tips):
            e, d = t[:2], t[4]
            mate = [(w, j) for q, j in T.ends_near(e, WALL_MAX) for w in [_dist(q, e)] if w > PLY_MIN and abs((q[0] - e[0]) * d[0] + (q[1] - e[1]) * d[1]) <= JOIN
                    and tips[j][4][0] * d[0] + tips[j][4][1] * d[1] > 0.985]
            if mate:
                w, j = min(mate)
                if frozenset((i, j)) not in used:
                    used.add(frozenset((i, j)))
                    out.append((((e[0] + tips[j][0]) / 2, (e[1] + tips[j][1]) / 2), d, w / 2, False))
        return out

    def _find_gaps(self):
        """문 없는 개구부: 한 벽이 끊긴 자리 [(벽 끝, 벽 끝)]. 벽 끝 둘이 마주 보고 사이에 다른 벽 선이 없다. 두 벽 끝이 한 줄이거나(어긋남 ≤ JOIN),
        벽 두께가 달라 가운데가 어긋나도 두 벽의 띠가 겹치면 문이 들어갈 폭까지 개구부로 본다. 문이 있는 자리는 뺀다(문은 따로 본다).
        벽 끝마다 앞으로 나아가 처음 만나는 벽 선까지만 살핀다. 레이어 자리에는 벽의 반 두께를 넣는다."""
        caps, out = self._caps(), []
        C = Shapes([(*p, *p, "", i, ()) for i, (p, *_) in enumerate(caps)])
        thick, size = max((c[2] for c in caps), default=0), max(self.frame.bounds[2] - self.frame.bounds[0], self.frame.bounds[3] - self.frame.bounds[1])
        for i, (p, n, h, shut) in enumerate(caps):
            far, k = size, 2 * JOIN
            while k < size:
                a, b = (p[0] + n[0] * k, p[1] + n[1] * k), (p[0] + n[0] * (k + 2 * R_MAX), p[1] + n[1] * (k + 2 * R_MAX))
                hit = [_dist(p, z) for g in self.sh.segs_along(a, b) if g[4] in self.walls for z in [_meet(a, b, g)] if z]
                if hit:
                    far = min(hit)
                    break
                k += 2 * R_MAX
            for wide, end in ((JOIN, far + 2 * JOIN), (h + thick, 2 * R_MAX)):
                near = []                                   # 앞쪽에 있는, 띠가 겹치는 나란한 벽의 끝들(막음 선이 없는 벽은 가운데 줄이 벽 선에 닿지 않으므로 다음 벽 끝에서 멈춘다)
                for q, j in C.ends_in_strip(p, n, end, wide):
                    _, m, v, _ = caps[j]
                    w, off = (q[0] - p[0]) * n[0] + (q[1] - p[1]) * n[1], (q[0] - p[0]) * n[1] - (q[1] - p[1]) * n[0]
                    if j != i and abs(n[0] * m[0] + n[1] * m[1]) > 0.985 and w > 2 * JOIN and (abs(off) <= JOIN or wide > JOIN and abs(off) < h + v - JOIN):
                        near.append((w, off, j, q, v))
                for w, off, j, q, v in near:
                    if j < i or w > min(near)[0] + 2 * JOIN and not (shut and caps[j][3] and abs(off) <= JOIN) or n[0] * caps[j][1][0] + n[1] * caps[j][1][1] > 0:
                        continue
                    s = 0 if abs(off) <= JOIN else (max(-h, off - v) + min(h, off + v)) / 2          # 두 벽 띠가 겹치는 자리의 가운데
                    a, b = [(p[0] + n[0] * t + n[1] * s, p[1] + n[1] * t - n[0] * s) for t in (JOIN, w - JOIN)]
                    mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                    if not self.walled(a, b) and not any(_pt_seg(mid, *z) <= LEAF_BAND + max(h, v) for d in self.doors for z in d.shut()):
                        out.append((*p, *q, max(h, v), len(out), ()))
        return Shapes(out)

    def openings(self, a, b):
        """a~b 가 문 없는 개구부를 지나는가."""
        if self._gaps is None:
            self._gaps = self._find_gaps()
        return any(_cross(a, b, g[:2], g[2:4]) for g in self._gaps.segs_along(a, b))

    def slots(self):
        """여는 호가 없는 문(미닫이·자동문·셔터, 호 없이 문틀만 그린 문)이 있을 수 있는 자리 [(한 끝, 다른 끝, 가장 좁은 문, 가장 넓은 문)]. 종류는 가리지 않고 '다른 문일 수 있는 것' 으로만 쓴다.
        벽이 끊긴 자리: 선이 가로질러 그려져 있으면(닫힌 문짝·셔터·문틀) 그 안에 들어가는 어떤 폭의 문일 수도 있고, 비어 있으면 폭이 꼭 맞는 문만. 기둥이 벽을 끊은 자리는 막힌 곳이다.
        벽이 아닌 곳(유리 칸막이 따위): 문틀 레이어에 같은 꼴로 마주 선 닫힌 도형 한 쌍."""
        if self._slots is not None:
            return self._slots
        if self._gaps is None:
            self._gaps = self._find_gaps()
        thick, got, sh = 2 * max((d.slack or 0 for d in self.doors), default=0) + JOIN, {}, self.sh

        def across(a, b, h, wall=False):
            """자리 a~b 를 벽 두께 안에서 나란히 지나는 선이 폭의 절반 넘게 덮는가. wall=True 면 벽 선만 보고, 양쪽 겉면이 다 덮여야 벽이다(한쪽에만 있는 선은 문턱일 수 있다)."""
            L, iv = _dist(a, b), ([], [])
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            for g in sh.segs_in(min(a[0], b[0]) - h, min(a[1], b[1]) - h, max(a[0], b[0]) + h, max(a[1], b[1]) + h):
                (x, s), (y, t) = [((p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1], -(p[0] - a[0]) * u[1] + (p[1] - a[1]) * u[0]) for p in (g[:2], g[2:4])]
                if max(abs(s), abs(t)) <= h + JOIN and -L <= min(x, y) and max(x, y) <= 2 * L and (g[4] in self.walls or not wall):
                    iv[wall and s > 0].append((max(min(x, y), 0), min(max(x, y), L)))
            return all(_union([v for v in w if v[1] > v[0]]) > L / 2 for w in iv[:1 + wall])
        for g in self._gaps.segs:
            a, b, h = g[:2], g[2:4], g[4]
            L, mid = _dist(a, b), ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            full = False
            for k in {s[5] for s in sh.segs_in(mid[0] - L, mid[1] - L, mid[0] + L, mid[1] + L)} & set(sh.loops):
                x, y = zip(*[((p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1], -(p[0] - a[0]) * u[1] + (p[1] - a[1]) * u[0]) for p in sh.loops[k]])
                full = full or min(x) <= JOIN and max(x) >= L - JOIN and max(y) - min(y) >= max(R_MIN, 2 * h) and min(y) <= 0 <= max(y)      # 벽보다 두껍게 자리를 다 채운 도형(기둥)
            if not full and L + thick >= R_MIN:
                got.setdefault((*map(round, mid), round(L)), (a, b, R_MIN if across(a, b, h) else L - thick, L + thick))
        lay = {g[5]: g[4] for g in sh.segs}
        jambs = {(sum(p[0] for p in v) / 4, sum(p[1] for p in v) / 4) for k, v in sh.loops.items() if lay[k] in self.own and len(v) == 4 and max(_dist(v[0], v[1]), _dist(v[1], v[2])) <= FRAME_DEPTH}
        J = Shapes([(*c, *c, "", i, ()) for i, c in enumerate(jambs)])
        shut = [z for d in self.doors for z in d.shut()]
        for c in jambs:
            for q, _ in J.ends_near(c, 2 * R_MAX + FRAME_DEPTH):
                L = _dist(c, q)
                if c < q and L > R_MIN:
                    u = ((q[0] - c[0]) / L, (q[1] - c[1]) / L)
                    a, b, mid = (c[0] + u[0] * LEAF_BAND, c[1] + u[1] * LEAF_BAND), (q[0] - u[0] * LEAF_BAND, q[1] - u[1] * LEAF_BAND), ((c[0] + q[0]) / 2, (c[1] + q[1]) / 2)
                    for f in _frame_on(sh, a, b):
                        t = (f.바깥 - f.안) / 2
                        if (not any(_pt_seg(mid, *z) <= FRAME_DEPTH for z in shut) and not any(JOIN < _dist(e, c) < L - JOIN and _pt_seg(e, c, q) <= LEAF_BAND for e, _ in J.ends_near(mid, L / 2))
                                and not across(c, q, (f.v1 - f.v0) / 2, True)):
                            got.setdefault((*map(round, mid), round(L)), (c, q, f.안 - t - JOIN, f.바깥 + t + JOIN))
        self._slots = list(got.values())
        return self._slots

    def rival_slot(self, m, w):
        """마주 보기만 한 번호 m(문일람표 폭 w)이, 여는 호가 없는 다른 문의 번호일 수 있으면 그 글(없으면 빈 글). 벽이나 닫힌 문을 지나지 않고 보이는 자리만 본다.
        다른 번호가 그 자리에 겹쳐 적혀 있거나 지시선으로 닿아 있으면 그 번호의 문이다."""
        c, (x0, y0, x1, y1) = m.outline.center, m.outline.core
        shut = [z for d in self.doors if d.frame or len(d.leaves) == 2 for z in d.shut()]
        for a, b, lo, hi in self.slots():
            L = _dist(a, b)
            k, more = ((c[0] - a[0]) * (b[0] - a[0]) + (c[1] - a[1]) * (b[1] - a[1])) / L, max(L, w or 0)
            if w and not lo <= w <= hi or not -more <= k <= L + more:
                continue
            if any(o is not m and (any(ok and _pt_seg(t, a, b) <= TOUCH for t, ok in o.tips) if o.leaders else _deep_line(o.outline, a, b) > JOIN) for o in self.numbers):
                continue
            for p in {c, (x0, y0), (x1, y1)}:
                for i in range(1, 6):
                    q = (a[0] + (b[0] - a[0]) * i / 6, a[1] + (b[1] - a[1]) * i / 6)
                    if not any(self.parted(g, p, q) and not _in_front(g, a, b) for s in (self.sh, self.sh.fills) if s for g in s.segs_along(p, q)) and not any(_cross(p, q, *z) for z in shut):
                        return f"벽 없이 이어지는 자리에 여는 호가 없는 문(미닫이·자동문·셔터 따위)일 수 있는 폭 {L:.0f} 의 자리({(a[0] + b[0]) / 2:.0f},{(a[1] + b[1]) / 2:.0f})가 있고 그 번호를 확인 못 함"
        return ""

    def mine(self, g, door=None, strip=False):
        """번호와 문 사이를 막는 선이 아닌 것: 글의 지시선, 기호의 선(테두리와 한 블록에 그린 것, 테두리를 가로지르는 칸막이 줄), 그 문 자신의 문짝 선(열린 문짝 자리 안에 통째로 든 선 포함).
        strip=True(큰 틀에 든 문): 문이 닫히는 줄과 나란하고 문틀 깊이 안에 있는, 문이 든 그 틀의 선(벽 레이어의 창대 선도)."""
        z = frozenset((g[:2], g[2:4]))
        return (z in self._lead or door is not None and (strip and door.frame and door.frame.beside(g) or z in map(frozenset, door.leaf_lines) or g[4] not in self.walls and door.in_leaf(g))
                or any(o.chain and o.chain == g[6] and o.gap(g[:2]) <= JOIN and o.gap(g[2:4]) <= JOIN or
                       abs(o.gap(g[:2])) <= JOIN and abs(o.gap(g[2:4])) <= JOIN for o in self._rings.get(self.sh._key(g[:2]), ())))

    def crossing(self, a, b, door):
        """a~b 를 가로지르는 선의 레이어들. door 의 두 문틀 사이·틀 깊이 안에서 만나는 선은 뺀다(문이 닫히는 자리에 그린 문턱 따위)."""
        out, f = [], door.frame
        for g in self.sh.segs_along(a, b):
            z = _meet(a, b, g)
            if z is None or self.mine(g, door):
                continue
            if f and g[4] not in self.walls:
                k, v = f.loc(z)
                if f.in0 - JOIN <= k <= f.in1 + JOIN and f.v0 - JOIN <= v <= f.v1 + JOIN:
                    continue
            out.append(g[4])
        return out

    def walled(self, a, b):
        """a~b 가 벽 레이어의 선(칠의 가장자리 포함)을 지나는가."""
        return any(g[4] in self.walls and _cross(a, b, g[:2], g[2:4]) for s in (self.sh, self.sh.fills) if s for g in s.segs_along(a, b))

    def at_door(self, z):
        """점 z 가 어느 문(문짝을 못 찾은 호 포함)의 닫히는 자리 바로 앞이나 문짝·여는 호 자리인가."""
        for d in self.doors + self.odd:
            if isinstance(d, Door):
                if not (d.box[0] - FRAME_DEPTH <= z[0] <= d.box[2] + FRAME_DEPTH and d.box[1] - FRAME_DEPTH <= z[1] <= d.box[3] + FRAME_DEPTH):
                    continue
                near, lines = d.gap(z), d.shut()
            else:
                if _dist(z, d[0]) > _dist(d[0], d[1]) + FRAME_DEPTH:
                    continue
                near, lines = _arc_gap(z, *d), [(d[0], d[1]), (d[0], d[3])]
            if near <= LEAF_BAND or any(_pt_seg(z, *s) <= FRAME_DEPTH for s in lines):
                return True
        return False

    def sill(self, g, line, d):
        """벽 레이어의 선 g 가 문 d 의 닫히는 줄 line 바로 앞에 그린 문턱·창대 따위인가(그 문을 막는 벽이 아니다). 문틀을 못 재 닫히는 줄을 모르는 문은,
        벽만 그린 레이어의 선이 한쪽 줄만 막고 있으면 그쪽은 문짝이 벽에 붙어 열린 자리이므로 벽으로 센다."""
        f = d.frame if isinstance(d, Door) else None
        if not _in_front(g, *line, f):
            return False
        if f:
            return True
        if id(d) not in self._shut:
            lines = d.shut() if isinstance(d, Door) else [(d[0], d[1]), (d[0], d[3])]
            self._shut[id(d)] = all(any(h[4] in self.walls and h[4] not in self.mixed and _in_front(h, p, q) for h in
                                        self.sh.segs_in(min(p[0], q[0]) - FRAME_DEPTH, min(p[1], q[1]) - FRAME_DEPTH, max(p[0], q[0]) + FRAME_DEPTH, max(p[1], q[1]) + FRAME_DEPTH)) for p, q in lines)
        return self._shut[id(d)]

    def parted(self, g, a, b, line=None, d=None):
        """벽 레이어의 선 g 가 a~b 사이를 갈라 '그 너머의 문은 이 번호의 문이 아니다' 라고 할 수 있는가. 다른 답을 지우는 데 쓰므로 확실한 것만 센다:
        볼 문 d 의 닫히는 줄 line 바로 앞에 그린 문턱·창대와, 문·창대도 같이 그린 레이어의 선 가운데 문 자리에 있는 것은 세지 않는다."""
        z = _meet(a, b, g) if g[4] in self.walls else None
        return z is not None and not (line and self.sill(g, line, d)) and not (g[4] in self.mixed and self.at_door(z))

    def doors_between(self, a, b):
        """a~b 가 닫히는 줄을 지나는 문."""
        return [d for d in self.doors if min(_pt_seg(l[0], a, b) - _dist(l[0], l[1]) for l in d.leaves) <= LEAF_BAND + TOUCH and any(_cross(a, b, *z) for z in d.shut())]

    def sight(self, m, line, door=None, strip=False, arc=None):
        """번호 m 과 문이 닫히는 줄 line 사이를 문 폭 안에서 본다 → (이 번호의 문일 수 있는가, 사이에 아무것도 없는 것이 확인됐는가, 확인 못 한 까닭).
        일 수 있는가: 번호 글 줄에서 문 폭 안의 자리로 곧은 줄을 여럿 그어, 하나라도 벽·다른 문에 막히지 않으면 그럴 수 있다(후보로 남긴다).
        확인: 번호 글 줄과 문 사이(문 안쪽 폭 안)에 든 벽·못 가린 선·다른 문을 문 쪽으로 비추어, 가리지 않은 곳이 한 곳에 가장 좁은 문짝(R_MIN)만큼은 이어져 있고
        글 줄에서 그리로 곧게 갈 수 있어야 한다. 무늬 사이의 좁은 빈틈으로는 '막는 것 없음' 이라 하지 않는다. 벽이 아니라던 레이어의 선도 두 겹으로 가로지르면 벽일 수 있다.
        줄은 테두리가 아니라 글 가운데 줄에서 시작한다(테두리에 닿거나 걸쳐 지나가는 벽 너머의 문을 자기 문으로 보지 않게)."""
        p, q = line
        w = _dist(p, q)
        u = ((q[0] - p[0]) / w, (q[1] - p[1]) / w)
        loc = lambda t: ((t[0] - p[0]) * u[0] + (t[1] - p[1]) * u[1], -(t[0] - p[0]) * u[1] + (t[1] - p[1]) * u[0])
        at = lambda k, s=0.0: (p[0] + u[0] * k - u[1] * s, p[1] + u[1] * k + u[0] * s)
        ol, c = m.outline, m.outline.center
        f = door.frame if door is not None else None
        lo, hi = (f.in0 - f.out0, f.in1 - f.out0) if f else (0.0, w)
        side, far = (1 if loc(c)[1] > 0 else -1), abs(loc(c)[1])
        if far <= JOIN:
            return True, False, "번호가 문이 닫히는 줄 위에 있어 어느 쪽 번호인지 모르는 자리가"
        x0, y0, x1, y1 = ol.core
        src = [c] + [t for k in range(7) for t in [(x0 + (x1 - x0) * k / 6, y0 + (y1 - y0) * k / 6)] if lo <= loc(t)[0] <= hi and (x1 - x0 > JOIN or y1 - y0 > JOIN)]
        rays = [(a, b) for a in src for b in [at(loc(a)[0])] * (lo <= loc(a)[0] <= hi) + [at(lo + (hi - lo) * k / 12) for k in range(1, 12)]]
        box = [t for r in rays for t in r] + [at(k, s) for k in (lo, hi) for s in (0, far * side)]
        bx = min(t[0] for t in box), min(t[1] for t in box), max(t[0] for t in box), max(t[1] for t in box)
        segs = [g for g in self.sh.barriers(*bx) if not self.mine(g, door, strip)]
        W = [g for g in segs if g[4] in self.walls and not self.sill(g, line, door or arc)]
        for g in W:                                        # 문 폭을 통째로 막는 벽 선이 하나라도 있으면 더 볼 것 없다
            a, b = loc(g[:2]), loc(g[2:4])
            if min(a[0], b[0]) <= min(lo, loc(c)[0]) - JOIN and max(a[0], b[0]) >= max(hi, loc(c)[0]) + JOIN and all(0 < t[1] * side < far for t in (a, b)):
                if g[4] not in self.mixed and all(_cross(a2, b2, g[:2], g[2:4]) for a2, b2 in rays):
                    return False, False, "벽"
        near = [d for d in self.doors if d is not door and d.box[0] <= bx[2] and d.box[2] >= bx[0] and d.box[1] <= bx[3] and d.box[3] >= bx[1]]
        shut = [z for d in near if d.frame or len(d.leaves) == 2 for z in d.shut()]       # 닫히는 줄을 모르는 문은 막는다고 하지 않는다
        if not any(not any(_cross(*r, g[:2], g[2:4]) and (g[4] not in self.mixed or self.parted(g, *r)) for g in W) and not any(_cross(*r, *z) for z in shut) for r in rays):
            return False, False, "벽이나 다른 문"

        def inside(a, b, s0):
            """선분 가운데 번호 글 줄과 문 사이(문 안쪽 폭, 문에서 s0 넘게 떨어진 곳)에 든 부분 → 문의 축으로 옮긴 두 끝."""
            a, b, t0, t1 = loc(a), loc(b), 0.0, 1.0
            for x, y, z0, z1 in ((a[0], b[0], lo, hi), (a[1] * side, b[1] * side, s0, far)):
                if abs(y - x) < 1e-9:
                    if not z0 <= x <= z1:
                        return None
                    continue
                r0, r1 = sorted(((z0 - x) / (y - x), (z1 - x) / (y - x)))
                t0, t1 = max(t0, r0), min(t1, r1)
            return None if t0 > t1 else [(a[0] + (b[0] - a[0]) * t, (a[1] + (b[1] - a[1]) * t) * side) for t in (t0, t1)]
        face = (f.v1 if side > 0 else -f.v0) + JOIN if f else JOIN         # 문틀 앞면까지는 문이 닫히는 자리에 그린 선(문턱 따위)
        cover, plain, odd = [], [], set()
        for g in segs:
            wall = g[4] in self.walls
            z = inside(g[:2], g[2:4], 0.0 if wall else face)
            if z and g[4] in self.free:
                plain.append(z)
            elif z:
                cover.append(sorted((z[0][0], z[1][0])))
                odd |= set() if wall else {g[4].split("$")[-1]}
        other = None
        for d in near:
            for z in d.shut() + d.leaf_lines + [t for l in d.leaves for pts in [_arc(*l, step=20.0)] for t in zip(pts, pts[1:])]:
                z = inside(*z, 0.0)
                if z:
                    other = d
                    cover.append(sorted((z[0][0], z[1][0])))
        cur, clear = lo, (0.0, lo, lo)
        for a, b in sorted(cover) + [[hi, hi]]:
            clear, cur = max(clear, (a - cur, cur, a)), max(cur, b)
        stop = [g for g in segs if g[4] not in self.free]
        if clear[0] <= R_MIN or all(any(_cross(a, z, g[:2], g[2:4]) for g in stop) for a in src for i in range(1, 6)
                                        for z in [at(clear[1] + clear[0] * i / 6, face * side)]):
            return True, False, f"벽인지 못 가린 선(레이어 {', '.join(sorted(odd))})" if odd else f"다른 {other}" if other else "문 폭을 가리는 벽"
        if _two_ply(plain, hi - lo):
            return True, False, "벽이 아닌 것으로 본 레이어에 그린 두 겹 선"
        if any(self.openings(at(k, far * side), at(k)) for i in range(1, 6) for k in [clear[1] + clear[0] * i / 6]):
            return True, False, "문 없는 개구부"
        return True, True, ""

    def meets(self, m, d):
        """번호 m 이 문 d 의 번호일 수 있는가 → (후보인가, 확인됐는가, 글). d 가 호 (경첩, 끝, 가운데, 끝) 이면 문짝을 못 찾은 호.
        확인: 번호 테두리가 여는 호·문짝 선에 겹치거나, 문 폭 안에서 문을 마주 보고 사이에 벽·다른 문·개구부가 없다.
        후보: 확인되지 않아도 벽이나 다른 문으로 막혀 있지 않으면 후보로 남긴다."""
        ol, c = m.outline, m.outline.center
        door = d if isinstance(d, Door) else None
        if door is None:
            if _deep_arc(ol, d) >= -JOIN:
                return True, False, "문짝을 못 찾은 호에 번호가 겹침"
            lines = [(d[0], d[1]), (d[0], d[3])]
        else:
            k = door.deep(ol)
            if k > JOIN and self.over_wall(ol, door):
                return True, False, "번호 테두리가 벽이나 벽인지 못 가린 선 너머로만 문 그림에 겹침"
            if k > JOIN:
                return True, True, f"번호 테두리 안에 문의 호·문짝 선이 {k:.0f}mm 들어옴"
            if door.deep(ol, wide=True) >= -JOIN:
                return True, False, "번호 테두리가 문의 경계나 닫힌 자리의 선에만 닿음"
            lines = door.shut()
        best = (False, False, "")
        for p, q in lines:
            w = _dist(p, q)
            u = ((q[0] - p[0]) / w, (q[1] - p[1]) / w)
            k = (c[0] - p[0]) * u[0] + (c[1] - p[1]) * u[1]
            if not 0 <= k <= w:
                continue
            open_, clear, why = self.sight(m, (p, q), door, arc=d)
            if not open_:
                continue                                   # 벽이나 다른 문 너머: 이 번호의 문이 아니다
            if door is None:
                return True, False, "문짝을 못 찾은 호를 마주 봄"
            s = abs(-(c[0] - p[0]) * u[1] + (c[1] - p[1]) * u[0])
            txt = f"문 폭 안({k:.0f}/{w:.0f})에서 마주 봄, 번호 가운데에서 {s:.0f}"
            best = (True, clear and door.frame is not None, txt + (f" / 사이에 {why} 있음" if why else ", 사이에 벽·다른 문·개구부 없음" if door.frame else " / 문틀을 못 재 닫히는 자리를 모름"))
            if best[1]:
                break
        return best

    def blocked(self, ol, d):
        """원 ol 과 문 d 사이를 벽이 막는가(떠 있는 원을 볼 때). 원 둘레·가운데에서 문의 닫히는 줄·호 어디로든 벽 선을 지나지 않는 곧은 줄이 있으면 막히지 않은 것."""
        c = ol.center
        r = ol.r or min(ol.core[2] - ol.core[0], ol.core[3] - ol.core[1]) / 2
        A = [c] + [(c[0] + r * math.cos(k * math.pi / 4), c[1] + r * math.sin(k * math.pi / 4)) for k in range(8)]
        B = [(p[0] + (q[0] - p[0]) * k / 6, p[1] + (q[1] - p[1]) * k / 6) for p, q in d.shut() for k in range(1, 6)] + [q for l in d.leaves for q in l[1:]]
        lines = d.shut()
        cut = lambda a, b: any(self.parted(g, a, b, z, d) for s in (self.sh, self.sh.fills) if s for g in s.segs_along(a, b) for z in [min(lines, key=lambda l: _pt_seg(b, *l))])
        return all(cut(a, b) for a in A for b in B)

    def room_texts(self, names):
        """평면도의 실 이름 글 [(이름, 자리, 글 상자의 가운데와 네 변 쪽 점)]. 문일람표의 실 이름(names)이 적힌 레이어(모르면 글자 크기)와 같은 꼴의 한글 글은 문일람표에 없는 이름이라도 실 이름이다.
        본보기가 한 곳도 없으면 한글 두 자 넘는 글을 모두 실 이름일 수 있는 글로 본다."""
        if self._rooms is None:
            ko = [(t, _sp(t.text), *self.sh.word(t)) for t in self.frame.texts if re.search(r"[가-힣]{2}", _sp(t.text)) and not getattr(t, "dimension", False)]
            ko = [(t, n, lay) for t, n, lay, shown in ko if shown]
            form = {lay or round(t.size / 10) for t, n, lay in ko if n in names}
            self._rooms = [(n, (t.cx, t.cy), [(t.x0 + (t.x1 - t.x0) * k, t.y0 + (t.y1 - t.y0) * j) for k, j in ((0.5, 0.5), (0.05, 0.5), (0.95, 0.5), (0.5, 0.05), (0.5, 0.95))])
                           for t, n, lay in ko if n in names or not form or (lay or round(t.size / 10)) in form]
        return self._rooms

    def rooms(self, d, names):
        """문 양쪽에 있는 실 이름 글 → (분명히 보이는 것, 보일 수 있는 것).
        둘 다 문 바로 앞에서 벽·닫힌 문을 지나지 않고 글의 어느 한쪽에라도 닿는 것이다. 분명히 = 벽인지 못 가린 선(칸막이 따위)도 사이에 없음."""
        f, sure, may = d.frame, set(), set()
        for n, _, pts in self.room_texts(names):
            if n in sure:
                continue
            for p in pts:
                v = f.v0 - TOUCH if f.loc(p)[1] < (f.v0 + f.v1) / 2 else f.v1 + TOUCH
                for k in (0.2, 0.5, 0.8):
                    a = f.at(f.in0 + f.안 * k, v)
                    if n in sure or any(self.parted(g, a, p) for g in self.sh.segs_along(a, p)) or self.doors_between(a, p):
                        continue
                    may.add(n)
                    if all(lay in self.free for lay in self.crossing(a, p, d)):
                        sure.add(n)
        return sure, may

    # -- 지시선 두 끝이 묶는 범위(큰 틀, 여러 문)
    def frame_path(self, mark):
        """부호 지시선이 따라가는 틀의 길 → [(시작점, 방향, 처음, 끝, 틀 쪽 부호)]. 지시선을 그 끝이 닿은 틀 쪽으로 나란히 옮긴 꺾은선이다
        (두 끝을 잇는 직선이 아니다). 모서리는 옮긴 두 선이 만나는 점."""
        out = []
        for path, _ in mark.leaders:
            pts = [mark.outline.center] + list(path[1:])
            if len(pts) < 3:
                main, tip, off = [pts], pts[-1], 0.0
            else:
                main, tip = [pts[i:i + 2] for i in range(len(pts) - 2)], pts[-1]
                a, b = main[-1]
                L = _dist(a, b)
                off = (-(tip[0] - a[0]) * (b[1] - a[1]) + (tip[1] - a[1]) * (b[0] - a[0])) / L
            lines = []
            for a, b in main:
                L = _dist(a, b)
                u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
                lines.append(((a[0] - u[1] * off, a[1] + u[0] * off), u, L))
            for i, (o, u, L) in enumerate(lines):
                lo, hi = 0.0, L
                for j, end in ((i - 1, 0), (i + 1, 1)):
                    if 0 <= j < len(lines):
                        o2, v, _ = lines[j]
                        det = u[0] * v[1] - u[1] * v[0]
                        if abs(det) > 0.05:
                            k = ((o2[0] - o[0]) * v[1] - (o2[1] - o[1]) * v[0]) / det
                            lo, hi = (k, hi) if end == 0 else (lo, k)
                if i == len(lines) - 1:
                    hi = (tip[0] - o[0]) * u[0] + (tip[1] - o[1]) * u[1]
                out.append((o, u, min(lo, hi), max(lo, hi), i == 0, 1 if off >= 0 else -1))
        return out

    def path_gaps(self, mark, d):
        """부호의 지시선이 따라간 길에 틀 선이 없는 구간의 길이들과, 그 틀 안의 문 d(번호가 고른 문)가 채운 틈의 길이들 → ([mm], [mm]).
        틀 선: 길과 나란하고 문틀 깊이 안에 있는, d 의 문틀을 그린 레이어의 선. 다른 레이어의 선(바닥의 트렌치·바닥선·면적 구획선·벽, 유리선)은 틀을 잇는 근거로 쓰지 않는다.
        d 의 문틀 바깥 끝 사이에 든 선(문틀·문턱)은 d 의 것이라 틀 선으로 치지 않는다. 깊이보다 짧은 틈은 모서리 기둥으로 보고 뺀다.
        문이 채운 틈: 양쪽 틀 선이 d 의 두 문틀에 실제로 닿아서 멈춘 것. 그 자리에 다른 문·틀·벽이 없는지는 spot_taken 이 본다."""
        f, out, by_door = d.frame, [], []
        depth = f.v1 - f.v0
        for o, u, lo, hi, _, _ in self.frame_path(mark):
            loc = lambda t: ((t[0] - o[0]) * u[0] + (t[1] - o[1]) * u[1], -(t[0] - o[0]) * u[1] + (t[1] - o[1]) * u[0])
            box = [loc(f.at(k, v)) for k in (f.out0, f.out1) for v in (f.v0, f.v1)]
            k0, k1, s0, s1 = min(z[0] for z in box), max(z[0] for z in box), min(z[1] for z in box), max(z[1] for z in box)
            here = max(-s0, s1) <= depth + JOIN                    # d 의 문틀 둘이 이 변의 틀 위에 있다
            if here and lo < k1:
                lo = min(lo, k0)                                  # 부호 글이 문 앞에 적혀 두 지시선이 문 자리에서 갈라졌으면 문틀 끝부터 이어서 본다
            a, b = (o[0] + u[0] * lo, o[1] + u[1] * lo), (o[0] + u[0] * hi, o[1] + u[1] * hi)
            iv = []
            for g in self.sh.segs_in(min(a[0], b[0]) - depth, min(a[1], b[1]) - depth, max(a[0], b[0]) + depth, max(a[1], b[1]) + depth):
                p, q = loc(g[:2]), loc(g[2:4])
                x, y = sorted((p[0], q[0]))
                if g[4] in f.layers and max(abs(p[1]), abs(q[1])) <= depth + JOIN and abs(p[1] - q[1]) <= 0.01 * (y - x) + JOIN / 10 and not (
                        frozenset((g[:2], g[2:4])) in self._lead or here and k0 - JOIN <= x and y <= k1 + JOIN):
                    iv.append((x, y, p[1]))
            cur, t = lo, (f.바깥 - f.안) / 2
            for x, y, _ in sorted(iv) + [(hi, hi, 0)]:
                x = min(x, hi)
                if x - cur > depth:
                    mine = -JOIN <= cur - k0 <= t + JOIN and -JOIN <= k1 - x <= t + JOIN and all(
                        any(abs(z[i] - w) <= JOIN and s0 - JOIN <= z[2] <= s1 + JOIN for z in iv) for i, w in ((1, cur), (0, x)))
                    (by_door if mine else out).append(round(x - cur))
                cur = max(cur, y)
        return out, by_door

    def in_spot(self, f):
        """문틀 f 의 두 문틀 안쪽 면 사이, 틀 깊이 안에 조금이라도 든 선들(칠의 가장자리 포함)."""
        c = [f.at(k, v) for k in (f.in0, f.in1) for v in (f.v0, f.v1)]
        a, b = f.at(f.in0 + JOIN, (f.v0 + f.v1) / 2), f.at(f.in1 - JOIN, (f.v0 + f.v1) / 2)
        out = []
        for s in (self.sh, self.sh.fills):
            for g in s.segs_in(min(t[0] for t in c), min(t[1] for t in c), max(t[0] for t in c), max(t[1] for t in c)) if s else ():
                (x0, y0), (x1, y1) = f.loc(g[:2]), f.loc(g[2:4])
                t0, t1 = 0.0, 1.0
                for p, q, lo, hi in ((x0, x1, f.in0 + JOIN, f.in1 - JOIN), (y0, y1, f.v0 - JOIN, f.v1 + JOIN)):
                    if abs(q - p) < 1e-9:
                        t0, t1 = (t0, t1) if lo <= p <= hi else (1.0, 0.0)
                    else:
                        r0, r1 = sorted(((lo - p) / (q - p), (hi - p) / (q - p)))
                        t0, t1 = max(t0, r0), min(t1, r1)
                if t0 <= t1:
                    out.append(g)
        return out

    def spot_taken(self, d):
        """큰 틀 안의 문 d 의 두 문틀 사이가 이 문 하나의 자리라고 할 수 없는 까닭(없으면 빈 글): 다른 문이 겹쳐 있거나, 틀 깊이를 가로질러 선 문틀 레이어의 선(다른 문틀)이 있거나,
        벽 두 겉면만큼 벌어진 선이 있음. 두 문틀을 다 지나 이어지는 줄은 위층 벽·창대·바닥선일 수도 있지만 남겨 둔 벽일 수도 있고, 평면도의 선만으로는 가르지 못하므로 벽일 수 있다고 본다."""
        f, v, who = d.frame, [], set()
        for e in self.doors:
            for z in e.shut() if e is not d else ():
                (x0, y0), (x1, y1) = f.loc(z[0]), f.loc(z[1])
                if min(x0, x1) < f.in1 - JOIN and max(x0, x1) > f.in0 + JOIN and all(f.v0 - JOIN <= y <= f.v1 + JOIN for y in (y0, y1)):
                    return f"그 자리에 다른 문({e})도 겹쳐 그려져 있음"
        for g in self.in_spot(f):
            y0, y1 = sorted(f.loc(q)[1] for q in (g[:2], g[2:4]))
            if g[4] in f.layers and y1 - y0 >= WALL_MIN:
                return "두 문틀 사이에 다른 문틀일 수 있는 선이 서 있음"
            if g[4] not in f.layers and not self.mine(g, d):
                v += [y0, y1]
                who.add(g[4].split("$")[-1])
        return f"{SPOT_WALL}(레이어 {', '.join(sorted(who))})이 지나감(위층 벽·창대·바닥선인지 평면도만으로는 못 가림)" if v and max(v) - min(v) >= WALL_MIN else ""

    def spanned(self, mark, row=False):
        """부호의 지시선이 틀(또는 문 줄)을 따라가다 양 끝에 닿는 표기 → 그 범위에 든 문 [(문, 닫힌 자리)], 까닭.
        row=True(대표 표기 세기, 표시 전용): 두 끝을 잇는 줄이 문 그림(문짝·여는 호)을 지나가는 문까지 든다. 확정에는 쓰지 않는다."""
        if mark.outline is None or len(mark.leaders) != 2 or not all(ok for _, ok in mark.leaders):
            return [], "부호 지시선 두 끝을 못 읽음(범위를 못 정함)"
        found = {}
        for o, u, lo, hi, first, sg in self.frame_path(mark):
            if first:
                lo -= mark.outline.r
            for d in self.doors:
                for p, q in d.spans if row or not self._ready else d.shut():
                    w = _dist(p, q)
                    if abs((q[0] - p[0]) * u[1] - (q[1] - p[1]) * u[0]) > PARALLEL * w:
                        continue
                    k = sorted((z[0] - o[0]) * u[0] + (z[1] - o[1]) * u[1] for z in (p, q))
                    mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                    s = (-(mid[0] - o[0]) * u[1] + (mid[1] - o[1]) * u[0]) * sg
                    deep = [-(z[0] - o[0]) * u[1] + (z[1] - o[1]) * u[0] for z in d.points()] if row else [1]
                    if k[0] >= lo - TOUCH and k[1] <= hi + TOUCH and (-TOUCH / 2 <= s <= FRAME_DEPTH or min(deep) <= 0 <= max(deep)):
                        found.setdefault(d.id, (d, (p, q)))
        return list(found.values()), ""

    def facing(self, mark, only=None, strip=False, raw=False):
        """번호 글이 문 폭 안에서 마주 보는 가장 가까운 문 → (문, 사이에 다른 선이 없는가). only: [(문, 닫힌 자리)] 만 본다.
        문 쪽에서 건너뛰는 것은 그 문의 두 문틀 사이에 그린 선뿐이다(strip: 그 문이 든 큰 틀의 선까지). 문이 닫히는 자리를 통과하는 것이 확인된 레이어의 선은 벽이 아니다."""
        c = mark.outline.center if mark.outline else mark.pos
        best = None
        for d, spans in ([(d, d.shut() if self._ready and not raw else d.spans) for d in self.doors] if only is None else [(d, [s]) for d, s in only]):
            for p, q in spans:
                w = _dist(p, q)
                u = ((q[0] - p[0]) / w, (q[1] - p[1]) / w)
                k = (c[0] - p[0]) * u[0] + (c[1] - p[1]) * u[1]
                s = abs(-(c[0] - p[0]) * u[1] + (c[1] - p[1]) * u[0])
                if 0 <= k <= w and (best is None or s < best[0]):
                    best = (s, d, (p[0] + u[0] * k, p[1] + u[1] * k))
        if best is None:
            return None, False
        s, d, foot = best
        if raw or not self._ready or mark.outline is None:
            return d, False
        line = next(z for z in (d.shut() if only is None else [s for x, s in only if x is d]) if _pt_seg(foot, *z) <= JOIN)
        _, clear, self.last = self.sight(mark, line, d, strip)
        return d, clear

    def nearest(self, mark):
        """글 테두리(없으면 글 자리)에서 가장 가까운 문 그림(참고용. 판정에는 쓰지 않는다)."""
        if id(mark) not in self._near:
            c = mark.outline.center if mark.outline else mark.pos
            self._near[id(mark)] = min(self.doors, key=lambda d: d.gap(c), default=None)
        return self._near[id(mark)]

    def owned(self, d, but):
        """문 d 에만 겹쳐 적힌 다른 문 번호가 있는가(그 문은 이 번호의 문이 아니다)."""
        return any(m.name != but.name and not m.leaders and d in self.overlapped(m) and len(self.overlapped(m)) == 1 for m in self.numbers)

    def over_wall(self, ol, d):
        """테두리와 문 그림이 겹친 자리가 모두 글자 가운데에서 벽이나 벽인지 못 가린 선 너머인가."""
        pts = [q for l in d.leaves for q in _arc(*l, step=5.0)] + [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for a, b in d.leaf_lines for n in [int(_dist(a, b) / 5) + 1] for i in range(n + 1)]
        pts = [q for q in pts if ol.gap(q) < 0]
        return bool(pts) and all(self.walled(ol.center, q) or any(k not in self.free for k in self.crossing(ol.center, q, d)) for q in pts)

    def overlapped(self, mark):
        """테두리 안에 여는 호나 문짝 선이 실제로 들어온 문(원이 문을 통째로 감싼 것 포함, 경계에 닿기만 한 것과 벽 너머로만 겹친 것 제외)."""
        if not self._ready:
            return [d for d in self.doors if mark.outline and d.deep(mark.outline) > JOIN]
        if id(mark) not in self._over:
            self._over[id(mark)] = [d for d in self.doors if mark.outline and d.deep(mark.outline) > JOIN and not self.over_wall(mark.outline, d)]
        return self._over[id(mark)]

    def pointing(self, d, but=()):
        """문 d 를 가리킬 수 있는 창호 부호 글(but 은 뺀다): 테두리(못 읽었으면 이 도면의 부호 원만 한 원)가 문에 닿거나 지시선 끝이 문에 닿은 것. 이름이 같아도 센다."""
        return [o for o in self.codes + self.others if all(o is not b for b in but)
                and (d.deep(o.zone, wide=True) >= -JOIN or self.led_to(o, d))]


# ------------------------------------------------------------------------------------------------ 3. 창호일람표 그림의 문 번호
def _figure_doors(sh, box):
    """그림 칸 안의 여닫이 문짝(V 표시) → [{x0, x1, top, bot(화면 y), 틀}]. 꼭짓점이 바깥이고 벌어진 쪽이 맞닿은 두 짝은 한 문."""
    slant = {}
    for s in sh.segs_in(*box):
        a, b = s[:2], s[2:4]
        if abs(a[0] - b[0]) >= 200 and abs(a[1] - b[1]) >= 400 and all(box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3] for p in (a, b)):
            slant[tuple(sorted(((round(a[0]), round(a[1])), (round(b[0]), round(b[1])))))] = (a, b)
    S, leaf = list(slant.values()), []
    for i, p in enumerate(S):
        for q in S[i + 1:]:
            for a, ra in (p, p[::-1]):
                for b, rb in (q, q[::-1]):
                    if _dist(a, b) <= 2 and abs(ra[0] - rb[0]) <= 2 and (ra[1] - a[1]) * (rb[1] - a[1]) < 0:
                        leaf.append(dict(apex=a[0], free=ra[0], top=min(ra[1], rb[1]), bot=max(ra[1], rb[1])))
    out, used = [], set()
    for i, p in enumerate(leaf):
        if i in used:
            continue
        mate = [j for j, q in enumerate(leaf) if j > i and j not in used and abs(q["top"] - p["top"]) <= 2 and abs(q["bot"] - p["bot"]) <= 2
                and (q["free"] - q["apex"]) * (p["free"] - p["apex"]) < 0 and abs(q["free"] - p["free"]) <= 60
                and (p["free"] - p["apex"]) * (q["apex"] - p["apex"]) > 0]
        xs = [p["apex"], p["free"]]
        if len(mate) == 1:
            used.add(mate[0])
            xs = [p["apex"], leaf[mate[0]]["apex"]]
        out.append(dict(x0=min(xs), x1=max(xs), top=p["top"], bot=p["bot"], 짝=1 + len(mate[:1])))
    for d in out:
        V, H = [], []
        for s in sh.segs_in(d["x0"] - 250, d["top"] - 250, d["x1"] + 250, d["bot"]):
            if abs(s[0] - s[2]) < 1 and min(s[1], s[3]) <= d["top"] + 5 and max(s[1], s[3]) >= d["bot"] - 5:
                V.append((s[0] + s[2]) / 2)
            if abs(s[1] - s[3]) < 1 and min(s[0], s[2]) <= d["x0"] + 5 and max(s[0], s[2]) >= d["x1"] - 5:
                H.append((s[1] + s[3]) / 2)
        d["틀"] = (min((d["x0"] - v for v in V if 5 < d["x0"] - v <= 200), default=None),
                  min((v - d["x1"] for v in V if 5 < v - d["x1"] <= 200), default=None),
                  min((d["top"] - v for v in H if 5 < d["top"] - v <= 200), default=None))
    return out


def figure_labels(items, numbers, shapes=None):
    """창호일람표의 살아 있는 부호 그림 칸에 적힌 문 번호 → {번호: [{부호, 문(문짝) 또는 None, 까닭, 치수}]}. 지운(VOID) 칸은 items 에 없으므로 빠진다."""
    out = defaultdict(list)
    for it in items:
        f, reg = getattr(it, "region_sheet", None), getattr(it, "region", None)
        if f is None or not reg or getattr(it, "layout", "") in ("doorlist", "table"):
            continue
        ts = [t for t in f.texts if t.angle == 0 and norm_no(t.text) in numbers and NO_RE.match(t.text)
              and reg[0] <= t.cx <= reg[2] and reg[1] <= t.cy <= reg[3]]
        if not ts:
            continue
        sh = shapes if shapes is not None else read_shapes(f.source)
        doors = _figure_doors(sh, tuple(float(v) for v in reg))
        for t in ts:
            rec = dict(부호=it.code, 문=None, 까닭="", 치수=None, 자리=(round(t.cx), round(t.cy)), 문짝수=sum(d["짝"] for d in doors), 출입구=len(doors))
            ol = find_outline(sh, (t.x0, t.y0, t.x1, t.y1), t.y1 - t.y0, getattr(f, "rects", ()) or ())
            lds = leaders(sh, ol) if ol else []
            if len(lds) != 1 or not lds[0][1]:
                rec["까닭"] = f"그림 칸의 번호에 지시선이 {len(lds)}개"
            else:
                tip = lds[0][0][-1]
                hit = [d for d in doors if d["x0"] <= tip[0] <= d["x1"] and d["top"] <= tip[1] <= d["bot"]]
                if len(hit) == 1:
                    rec["문"] = d = hit[0]
                    dims = [x["val"] for x in getattr(f, "dims", ()) or () if x["o"] == "h" and x["span"][0] <= d["x0"] + 5 and x["span"][1] >= d["x1"] - 5
                            and reg[0] <= x["tx"] <= reg[2] and reg[1] - 500 <= x["ty"] <= reg[3]]
                    rec["치수"] = round(min(dims)) if dims else None
                    rec["끝"] = (round(tip[0]), round(tip[1]))
                else:
                    rec["까닭"] = f"지시선 끝이 닿은 문짝 {len(hit)}개"
            out[norm_no(t.text)].append(rec)
    return out


def explain_size(w, h, d):
    """문일람표 크기 w×h 가 그림 문짝 d 와 양옆·위 틀 두께로 설명되는가 → (예/아니오, 설명 글, 폭의 기준 '바깥'/'가운데'/'안'/''). 허용 한도를 따로 두지 않는다."""
    L, R, T = d["틀"]
    iw, ih = d["x1"] - d["x0"], d["bot"] - d["top"]
    ws = {"문짝 폭(틀 안쪽)": (iw, "안")}
    if L and R:
        ws["틀 가운데 사이"] = iw + (L + R) / 2, "가운데"
        ws["양옆 틀 바깥 끝 사이"] = iw + L + R, "바깥"
    hs = {"문짝 높이(틀 안쪽)": ih}
    if T:
        hs["위 틀 가운데까지"], hs["위 틀 위 끝까지"] = ih + T / 2, ih + T
    gw = [k for k, v in ws.items() if abs(v[0] - w) <= SIZE_TOL]
    gh = [k for k, v in hs.items() if abs(v - h) <= SIZE_TOL]
    fmt = lambda v: "못 읽음" if v is None else f"{v:.0f}"
    base = f"그림: 문짝 {iw:.0f}×{ih:.0f}, 틀 두께 왼 {fmt(L)}·오른 {fmt(R)}·위 {fmt(T)}"
    if gw and gh:
        return True, f"문 크기 {w}×{h} = {gw[0]} × {gh[0]} ({base})", ws[gw[0]][1]
    return False, f"문 크기 {w}×{h} 가 그림의 문짝·틀 두께로 설명되지 않음 ({base})", ""


def figure_basis(it, shapes=None):
    """창호일람표 그림이 부호의 폭을 어디에서 어디까지로 적었는가 → '바깥' / '가운데' / '안' / None(못 읽음).
    폭 치수선의 두 끝을 그림에 그려진 문짝·틀 선과 견준다. 그림에 문이 하나일 때만."""
    f, reg = getattr(it, "region_sheet", None), getattr(it, "region", None)
    if f is None or not reg or not it.width:
        return None
    ds = _figure_doors(shapes if shapes is not None else read_shapes(f.source), tuple(float(v) for v in reg))
    if len(ds) != 1 or not ds[0]["틀"][0] or not ds[0]["틀"][1]:
        return None
    d, (L, R, _) = ds[0], ds[0]["틀"]
    got = set()
    for x in getattr(f, "dims", ()) or ():
        if x["o"] == "h" and abs(x["val"] - it.width) <= SIZE_TOL and reg[0] <= x["tx"] <= reg[2] and reg[1] - 500 <= x["ty"] <= reg[3]:
            for k, t in (("바깥", 1.0), ("가운데", 0.5), ("안", 0.0)):
                if abs(x["span"][0] - (d["x0"] - L * t)) <= SIZE_TOL and abs(x["span"][1] - (d["x1"] + R * t)) <= SIZE_TOL:
                    got.add(k)
    return got.pop() if len(got) == 1 else None


def scope_note(row, it, items):
    """줄이나 부호 칸에 산출 범위를 나누는 글(틀만·문짝만·별도·제외)이 있으면 그 글. **도면 글만 본다**: 프로그램이 붙인 메모(it.notes)는 부르는 때에 따라 달라지므로 읽지 않고,
    메모에 옮겨 적힌 도면 글(부호 옆 규격 글, 옆 표의 글)은 그 장의 글에서 바로 읽는다. 부호 칸은 부호 글과 그림 칸부터 같은 줄기의 다음 부호 칸 위까지 본다."""
    if SCOPE_RE.search(row["글"]):
        return f"문일람표 줄에 '{row['글']}'"
    f, reg, tag = getattr(it, "region_sheet", None), getattr(it, "region", None), getattr(it, "tag_box", None)
    own = SCOPE_RE.search(" ".join(str(getattr(it, k, "") or "") for k in ("spec_text", "frame", "glass", "hardware", "name", "location")))
    if own:
        return f"{it.code} 칸에 '{own.group()}'"
    if f is None or not reg:
        return ""
    y0 = min(reg[1], tag[1]) if tag and reg[0] <= (tag[0] + tag[2]) / 2 <= reg[2] else reg[1]
    below = [o.region[1] for o in items if getattr(o, "region_sheet", None) is f and getattr(o, "region", None)
             and o.region[1] > reg[3] - JOIN and o.region[0] < reg[2] and o.region[2] > reg[0]]
    y1 = min(below) if below else getattr(f, "bounds", (0, 0, 0, reg[3]))[3]
    named = lambda t: it.code in {normalize_code(*m) for m in re.findall(r"([A-Z]{2,5})\s*-?\s*(\d{1,3}(?:-\d+)?[A-Z]?)(?![A-Z0-9])", t.text.upper())}      # 옆 표처럼 칸 밖에 부호와 같이 적은 글
    return next((f"{it.code} 칸에 '{t.text.strip()}'" for t in f.texts if SCOPE_RE.search(t.text) and (reg[0] <= t.cx <= reg[2] and y0 <= t.cy <= y1 or named(t))), "")


# ------------------------------------------------------------------------------------------------ 4. 판정
SPOT_WALL = "그 자리를 벽일 수 있는 선"            # spot_taken 의 까닭 가운데 일람표 그림 칸 근거(v67)로 넘길 수 있는 것
CELL_NOTE = "같은 현장 두 판에서만 확인한 방법"
CONDS = {1: "참조·크기", 2: "부호 원과 문", 3: "문 폭", 4: "번호와 문", 5: "하나씩"}
GRADES = ["겹침", "지시선", "마주 봄 + 실명 같음", "마주 봄"]         # 번호와 문을 이은 근거. 뒤로 갈수록 약하다


class Reading:
    """한 판(도면 한 벌)의 읽기 결과. rows 의 줄마다 '판정'·'까닭'·'근거'·'참고' 가 붙는다."""

    def __init__(self, frames, items, plan_counts, edition="", shapes_of=None, opts=None):
        self.edition, self.opts, self.fit_log = edition, opts if isinstance(opts, dict) else {}, []
        self.items = {it.code: it for it in items if getattr(it, "layout", "") != "doorlist"}
        self.door_items = [it for it in items if getattr(it, "layout", "") == "doorlist"]            # 지금 창호 수량에 든 문 번호 줄
        self.listed = {it.code: it for it in self.door_items}
        self.void = {c for f in frames for c in getattr(f, "void_codes", [])} - set(self.items)
        self.rows = read_door_rows([f for f in frames if any(t.angle == 0 and HEAD_RE.match(_sp(t.text)) for t in f.texts)], edition)
        self._link()
        self.plans, self.counts, self.groups, self.diffs, self.overlaps, self.notes = [], {}, [], [], [], []
        self.fig, self.claims, self.basis, self.faults = {}, [], {}, []
        self.bundles = {}               # (부호, 층, 동) → 묶음 닫힘(bundle)
        self._door_of = {}
        # 실 이름 = 문일람표 실명 칸의 글(참조 글·크기·부호는 아니다)
        self.room_names = {_sp(r["실"]) for r in self.rows if re.search(r"[가-힣]{2}", r["실"]) and not REF_WORD.search(r["실"])}
        if not any(r["참조"] or r["참조글"] for r in self.rows):
            return                      # 참조 줄이 없는 현장: 평면도를 읽지 않는다
        self.counts = getattr(plan_counts, "counts", plan_counts)
        numbers = {k for r in self.rows for k in r["번호들"]}
        codes = {c for r in self.rows for c in r["참조"]} | {c for c in self.items}
        self.widths = defaultdict(set)  # (번호, 층) → 문일람표 폭들
        for r in self.rows:
            for k in r["번호들"] if not r["빗금"] else ():
                for fl in r["층"]:
                    self.widths[k, fl].add(r["w"])
        shp = shapes_of or (lambda f: None)
        for f, fl, tg in getattr(plan_counts, "plan_frames", ()):
            try:
                p = PlanReader(f, fl, tg, numbers, codes, shp(f), {c.split("-")[0] for c in codes})
            except Exception as ex:                # 이 장을 못 읽었으면 이 장의 줄만 보류한다
                self.faults.append(f"{f.title}: {type(ex).__name__} {ex}")
                p = PlanReader(f, fl, tg, set(), codes, Shapes(bad=[(None, f"평면도를 읽다 오류가 남({type(ex).__name__}: {ex})")]))
            self.plans.append(p)
        self.walls, self.free = sort_layers(self.plans)
        its = list(self.items.values())
        self.shapes = shp(None) if shapes_of else None
        self.fig = figure_labels(its, numbers, self.shapes)
        for r in self.rows:
            if r["참조"] or r["참조글"]:
                n = len(self.claims)
                try:
                    r.update(self.judge(r))
                except Exception as ex:            # 한 줄의 오류가 다른 줄을 지우지 않게 한다
                    del self.claims[n:]
                    self._fault(r, ex)
        for step in (self._one_to_one, self._fit, self._bundles, self._notes, self._groups, self._diffs, self._overlaps):
            try:
                step()
            except Exception as ex:
                self.faults.append(f"{step.__name__}: {type(ex).__name__} {ex}")
                if step == self._one_to_one:       # 하나씩 이어지는지 다 보지 못했으면 확정을 남기지 않는다
                    for a in self.claims:
                        self._fault(a["줄"], ex)

    def _fault(self, r, ex):
        """판독 오류가 난 줄: 보류로 두고 까닭을 적는다."""
        self.faults.append(f"{r['번호']}: {type(ex).__name__} {ex}")
        keep = {k: r.get(k) or [] for k in ("참고", "조건", "잰값")}
        r.update(판정=MAYBE if r["수량줄"] or r["어긋남"] else NONE, 까닭=[f"이 줄을 판독하다 오류가 남({type(ex).__name__}: {ex}) → 확인 필요"], 근거=[], 그림조건=False, **{"등급": "", "거리": [], **keep})

    def _link(self):
        """문일람표 줄을 지금 창호 수량에 든 실제 줄(ScheduleItem)과 번호만이 아니라 장·부호 상자 자리로 잇는다(같은 번호가 두 층에 있으면 수량에는 한 줄만 들어 있다).
        r['item'] = 이어진 줄(번호·크기·층도 같을 때만), r['수량줄'] = 이어졌는가, r['이음'] = 못 이은 까닭, r['어긋남'] = 자리는 맞으나 번호·크기·층이 다르거나 그 자리에 수량 줄이 여럿."""
        at = defaultdict(list)
        for it in self.door_items:
            f, b = getattr(it, "region_sheet", None), getattr(it, "tag_box", None)
            if f is not None and b:
                at[f.source, f.title, f.index, round((b[0] + b[2]) / 2, 1), round((b[1] + b[3]) / 2, 1)].append(it)
        for r in self.rows:
            f = r["도곽"]
            got = at.get((f.source, f.title, f.index, *r["자리"]), [])
            it, why, off = got[0] if got else None, "", False
            if it is not None:
                if len(got) > 1:
                    why, off = f"이 자리에 수량에 든 줄이 {len(got)}개({', '.join(o.code for o in got)})", True
                elif it.code != r["부호꼴"]:
                    why, off = f"수량에 든 줄의 번호 {it.code} 와 새로 읽은 번호 {r['번호']} 가 다름", True
                elif (it.width, it.height) != (r["w"], r["h"]):
                    why, off = f"수량에 든 줄의 크기 {it.width}×{it.height} 와 새로 읽은 크기 {r['w']}×{r['h']} 가 다름", True
                else:                                      # 수량 줄의 자리 글 = 층 글 + 실명. 이어받은 층(앞 표)은 수량 줄에 층 글이 없으면 견줄 것이 없다
                    fl = it.location[:-len(r["실"])].strip() if r["실"] and it.location.endswith(r["실"]) else it.location
                    key = floor_key(fl)
                    if (fl or r["층근거"] == "층 칸 글") and not r["못읽음"] and (key != (r["동"], tuple(sorted(r["층"]))) or r["층근거"] == "층 칸 글" and _sp(r["층칸"]) not in _sp(it.location)):
                        why, off = f"수량에 든 줄의 층 '{fl or '없음'}' " + (f"과 새로 읽은 층 '{r['층글']}' 이 다름" if key else "을 끝까지 못 읽음"), True
            elif not (r["w"] and r["h"]):
                why = "크기 없는 줄이라 지금 창호 수량에 들지 않음(두 번 셈 아님)"
            elif r["부호꼴"] in self.listed:
                o = self.listed[r["부호꼴"]]
                why = f"지금 창호 수량에 든 {r['번호']} 은 다른 자리의 줄({o.location or o.sheet})이고 이 줄은 수량에 들지 않음"
            else:
                why = "이 줄은 지금 창호 수량에 들지 않음"
            r.update(item=None if why else it, 수량줄=not why, 이음=why, 어긋남=off)

    @staticmethod
    def split_floor(x):
        """집계의 층 이름 '가동 3F(2)' → ('가동', '3F')."""
        pre, _, name = x.rpartition(" ")
        return pre, re.sub(r"\(\d+\)$", "", name)

    def plan_of(self, floor, bd=""):
        """그 층 창호평면도들. 동 이름은 통째로 견주고('101' ≠ '201'), 줄이나 도면 한쪽에만 동이 있으면 넣어 둔다(judge 가 보류한다)."""
        out = []
        for p in self.plans:
            for pre, name in map(self.split_floor, p.floors):
                pre = re.sub(r"\s*동$", "", pre).upper()
                if name == floor and (not pre or not bd or bd == pre) and p not in out:
                    out.append(p)
        return out

    # -- 줄 하나
    def judge(self, r):
        res = dict(판정=NONE, 까닭=[], 근거=[], 참고=[], 조건=[], 잰값=[], 등급="", 거리=[], 그림조건=False)
        why, ref = res["까닭"], res["참고"]
        maybe = MAYBE if r["수량줄"] or r["어긋남"] else NONE

        def hold(txt, verdict=maybe):
            why.append(txt)
            res["판정"] = verdict
            return res
        if r["이음"]:
            ref.append(r["이음"])
        if r["빗금"]:
            return hold("X 빗금으로 지운 줄", NONE)
        if r["어긋남"]:
            return hold(f"{r['이음']} → 어느 줄을 비울지 정할 수 없음")
        if len(r["참조"]) > 1:
            return hold(f"참조 부호가 둘 이상({', '.join(r['참조'])}) → 어느 부호의 문인지 줄 하나로 정할 수 없음")
        if not r["참조"] or r["못읽음"]:
            return hold(" / ".join(f"{w} 을 끝까지 못 읽음" for w in r["못읽음"]) or f"참조 글을 못 읽음: '{r['참조글']}'")
        also = [c for c in r["다른부호"] if c in self.items]
        if also:
            return hold(f"참조 칸 밖에 다른 창호 부호({', '.join(also)})도 적혀 있음 → 어느 부호의 문인지 줄 하나로 정할 수 없음")
        if not r["층"]:
            return hold(f"층을 못 읽음: '{r['층글']}'")
        if r["범위"]:
            return hold(f"번호 범위로 적은 줄({r['번호']}) → 문마다 짝을 볼 수 없음")
        code = r["참조"][0]
        it = self.items.get(code)
        if it is None:
            return hold(f"{_j(code, '이', '가')} 창호일람표에 살아 있지 않음" + ("(VOID 로 지움)" if code in self.void else ""), NONE)
        if r["수량줄"]:                      # 새로 읽은 개소 × 층 수 = 지금 수량
            off = self.count_off(r)
            if off:
                return hold(f"{off} → 줄의 문 수를 모름")
        twin = [o for o in self.rows if o is not r and set(o["번호들"]) & set(r["번호들"]) and set(o["층"]) & set(r["층"]) and not o["빗금"]]
        plans, oks = [], []
        for fl in r["층"]:
            ps = self.plan_of(fl, r["동"])
            if len(ps) != 1:
                return hold(f"{fl} 창호평면도가 {len(ps)}장" + (" → 층을 하나로 정할 수 없음" if ps else " → 대조할 도면을 못 읽음"))
            pre = [a for a, b in map(self.split_floor, ps[0].floors) if b == fl]
            if any(o["동"] == r["동"] or not o["동"] or not r["동"] or not any(pre) for o in twin):
                return hold("같은 층에 같은 문 번호 줄이 둘 이상(동이 달라도 도면에서 동을 가릴 수 없으면 포함) → 어느 줄의 문인지 모름")
            if any(pre) != bool(r["동"]):
                return hold(f"{ps[0].title} 은 {pre[0]} 도면인데 줄에는 동이 적혀 있지 않음" if any(pre) else
                            f"줄에는 {r['동']}동이 적혀 있는데 {ps[0].title} 에는 동이 없음 → 그 동의 문인지 정할 수 없음")
            if ps[0] not in plans:
                plans.append(ps[0])
        for p in plans:
            if p.bad:
                return hold(f"{p.title} 에 읽지 못한 것이 있음({', '.join(p.bad[:3])}) → 못 본 벽이나 문이 있을 수 있음")
            if p.zoom:
                return hold(f"{p.title} 에 확대·상세 그림 제목이 있음('{p.zoom.strip()}') → 번호와 부호가 어느 그림의 것인지 못 가림")
            if not p.walls:
                return hold(f"{p.title}: 벽 선을 하나도 못 찾음 → 번호와 문 사이에 벽이 없다고 말할 수 없음")
        n_code = sum(1 for p in plans for m in p.codes if m.name == code and m.counted)
        if not n_code:
            left = [m for p in plans for m in p.codes if m.name == code]
            return hold(f"{code} 글 {len(left)}개가 평면도에 있으나 집계에 들어가지 않음 → 줄을 빼면 0 이 됨" if left else
                        f"{'·'.join(r['층'][:3])} 창호평면도 집계에 {_j(code, '이', '가')} 없음", NONE)
        for p in plans:
            marks = [m for m in p.numbers if m.name == r["키"]]
            bare = [m for m in p.bare if m.name == r["키"]]
            if marks and bare:
                why.append(f"{p.title}: 테두리 없는 같은 번호 {r['번호']} 글이 {len(bare)}개 더 있음 → 문이 더 있는지 확인 필요")
                oks.append(MAYBE)
                continue
            if not marks:
                why.append(f"{p.title} 에 문 번호 {r['번호']} 글이 없음" + (f"(테두리 없는 같은 글 {len(bare)}개는 치수·실 번호와 가릴 수 없음)" if bare else ""))
                oks.append(NONE)
                continue
            if len(marks) != r["개소"]:
                why.append(f"{p.title}: 문일람표 {r['개소']}개소 / 평면도 번호 글 {len(marks)}개 → 줄의 문이 다 겹치는지 알 수 없음")
                oks.append(MAYBE)
                continue
            tags = [m for m in p.codes if m.name == code]
            if any(self.counts.get(code, {}).get(x, 0) < sum(1 for m in tags if m.counted) for x in p.floors if self.split_floor(x)[1] in r["층"]):
                why.append(f"{p.title}: {code} 를 층마다 일부만 세었음 → 이 번호의 자리가 세어진 층인지 확인 필요")
                oks.append(MAYBE)
                continue
            for m in marks:
                oks.append(self._judge_mark(r, it, p, m, tags, marks, res))
        got = [v for v in res["잰값"] if v.get("등급")]
        res["등급"], res["거리"] = max((v["등급"] for v in got), key=GRADES.index, default=""), [v["거리"] for v in got]      # 줄의 등급 = 가장 약한 문의 등급
        if all(o == CONFIRM for o in oks):
            res["그림조건"] = True
            if not r["수량줄"]:                  # 수량에 없는 줄은 비울 것도 없으므로 확정이라 적지 않는다
                ref.append("그림으로는 같은 문의 조건을 다 갖춤")
                return res
            res["판정"] = CONFIRM
        elif all(o == OTHER for o in oks):
            res["판정"] = OTHER
        elif all(o == NONE for o in oks):
            res["판정"] = NONE
        else:
            res["판정"] = maybe
            if len(oks) > 1 and CONFIRM in oks:
                why.append(f"문 {len(oks)}개 가운데 {oks.count(CONFIRM)}개만 같은 문으로 확인 → 줄을 비우지 않음")
        return res

    def _hint(self, p, m, tags, ref):
        """판정에 쓰지 않는 참고: 번호와 참조 부호 글에서 가장 가까운 문 그림이 같은가(거리는 근거가 아니다)."""
        d = p.nearest(m)
        if d is None:
            ref.append("평면도에서 문 그림을 못 찾음")
            return
        g = [t for t in tags if p.nearest(t) is d]
        ref.append(f"번호에서 가장 가까운 {d}" + (f" = {g[0].name} 글({', '.join(f'{t.pos[0]:.0f},{t.pos[1]:.0f}' for t in g)})에서도 가장 가까운 문" if g else " (참조 부호 글에서 가장 가까운 문은 다른 문)"))

    def room_clash(self, r, p, door, val, ref):
        """문일람표 실명과 문 양쪽 방 이름이 부딪치면 그 글. 한쪽이라도 같으면 부딪치지 않는다. 견준 결과는 val['실명'] 에 남긴다."""
        sure, may = p.rooms(door, self.room_names) if door.frame else (set(), set())
        val["실"], room = (sorted(sure), sorted(may)), _sp(r["실"])
        clash = room in self.room_names and room not in sure and (sure or room not in may and may)
        if clash:
            return f"문일람표 실명 '{r['실']}' 과 평면도에서 그 문이 드나드는 방({', '.join(sorted(clash))})이 부딪침"
        val["실명"] = "같음" if room in sure else "같은 이름이 문 한쪽에 있으나 사이에 벽인지 못 가린 선이 있음" if room in may else "문 양쪽에서 실 이름 글을 못 찾아 견주지 못함"
        if room not in sure:
            ref.append(f"{door}: 실명 '{r['실']}' {val['실명']}")
        return ""

    def _judge_mark(self, r, it, p, m, tags, marks, res):
        labels = self.fig.get(r["키"], [])
        mine = [x for x in labels if x["부호"] == it.code]
        cond = {k: ["", ""] for k in CONDS}
        val = dict(번호자리=tuple(round(v) for v in m.pos), 문=None, 폭="", 부호원=[], 후보=[], 실=None)
        res["조건"].append(cond)
        res["잰값"].append(val)
        ok = (self._judge_frame(r, it, p, m, tags, marks, mine, labels, res, cond, val) if mine else
              self._judge_door(r, it, p, m, tags, res, cond, val))
        if ok != CONFIRM:
            res["까닭"] += [f"{r['번호']}({m.pos[0]:.0f},{m.pos[1]:.0f}) 조건 {k} {CONDS[k]}: {t}" for k, (a, t) in cond.items() if a == "안 됨"]
        return ok

    @staticmethod
    def grade(m, d, val):
        """번호 m 과 문 d 를 이은 근거의 등급(GRADES)과, 번호 가운데에서 문이 닫히는 줄까지의 거리를 val 에 적는다."""
        val["등급"] = GRADES[1] if m.led else GRADES[0] if d.deep(m.outline) > JOIN else GRADES[2] if val.get("실명") == "같음" else GRADES[3]
        val["거리"] = round(min(_pt_seg(m.outline.center, *z) for z in d.shut()))
        return val["등급"]

    def bundle(self, code, fl, bd, p):
        """묶음 닫힘: 층 fl 에서 부호 code 를 참조하는 문일람표의 문 수와 평면도 p 의 그 부호 수가 같은가 → dict(닫힘, 문, 부호, 번호, 까닭).
        **확정을 막는 데만 쓴다.** 닫혔어도 부호 글이 빠진 같은 문이 하나 더 있으면 번호와 문의 짝이 틀릴 수 있으므로 근거가 되지 않는다.
        세지 못한 줄, 크기가 없거나 수량에 들지 않은 줄, 평면도에 번호가 그 수만큼 없는 줄, 이름을 다 못 읽은 부호 글이 하나라도 있거나, 줄마다 크기가 다르거나, 평면도 집계가 글 수와 다르면 닫혔다고 하지 않는다."""
        if (code, fl, bd) not in self.bundles:
            n, nos, sizes, bad = 0, [], set(), []
            for r in self.rows:
                lost, blur = [any(w.startswith(k) for w in r["못읽음"]) for k in ("층 글", "참조 글")]
                if r["빗금"] or r["층"] and fl not in r["층"] and not lost or r["동"] and bd and r["동"] != bd:
                    continue
                if code in r["참조"] + r["다른부호"] or blur:
                    n += r["개소"] * r["문수"]
                    nos.append(r["번호"])
                    if r["w"]:
                        sizes.add((r["w"], r["h"]))
                    k = sum(m.name in r["번호들"] for m in p.numbers)
                    if r["못읽음"] or not r["층"] or any(c in self.items for c in r["다른부호"]):
                        bad.append(f"{r['번호']} 줄이 어느 층·부호의 문 몇 개인지 다 읽지 못함")
                    elif not r["수량줄"] or self.count_off(r):
                        bad.append(f"{r['번호']}: {r['이음'] or self.count_off(r)}")
                    elif k != r["개소"] * r["문수"]:
                        bad.append(f"평면도에 문 번호 {_j(r['번호'], '이', '가')} {k}개(문일람표 {r['개소'] * r['문수']}개)")
            tags = [m for m in p.codes if m.name == code and m.shown]
            for x in p.floors:
                k = self.counts.get(code, {}).get(x, 0)
                if self.split_floor(x)[1] == fl and k != len(tags):
                    bad.append(f"평면도 집계 {k:g} ≠ 평면도의 {code} 글 {len(tags)}개")
            if any(m.name == code.split("-")[0] + "-?" for m in p.codes + p.others):
                bad.append("번호를 못 읽은 같은 종류의 부호 글이 있음")
            if len(sizes) > 1:
                bad.append("줄 크기가 서로 다름(" + ", ".join(f"{w}×{h}" for w, h in sorted(sizes)) + ")")
            if n != len(tags):
                bad.insert(0, f"참조하는 문 {n}개 ≠ 평면도 {len(tags)}개")
            self.bundles[code, fl, bd] = dict(닫힘=not bad, 문=n, 부호=len(tags), 번호=nos, 까닭=bad)
        return self.bundles[code, fl, bd]

    def _bundles(self):
        """줄이 가리키는 부호마다 묶음 닫힘을 센다(판정에 쓰지 않은 것까지, 표시용). 그림에 문 번호가 적힌 부호(큰 틀)는 문짝 수로 보므로 뺀다."""
        big = {x["부호"] for v in self.fig.values() for x in v}
        for r in self.rows:
            for code, fl in [(c, x) for c in r["참조"] for x in r["층"]]:
                ps = self.plan_of(fl, r["동"])
                if len(ps) == 1 and code in self.items and code not in big:
                    self.bundle(code, fl, r["동"], ps[0])

    def number_door(self, p, m, w):
        """번호 → 문. 지시선이 있으면 지시선 끝의 문, 없으면 겹치거나 마주 보는 문(부호 원과 따로 본다) → (문 또는 None, 까닭 또는 근거 글, 후보 글들)."""
        only = None
        if m.leaders or m.outline is None:
            ds, bad = p.linked(m)
            if bad or len(ds) != 1:
                return None, bad or f"번호 지시선이 문 {len(ds)}개를 가리킴", [str(d) for d in ds]
            if m.led:
                bad = p.astray(m, ds[0])
                return None if bad else ds[0], bad or f"번호 지시선 끝이 {ds[0]} 에 닿음", [str(ds[0])]
            only = ds[0]                                  # 지시선인지 테두리에 모서리가 닿은 다른 선인지 못 가림: 지시선이 아니라고 읽어도 같은 문이어야 한다
        rel = [(d, *p.meets(m, d)) for d in p.doors]
        odd = [t for a in p.odd for c, _, t in [p.meets(m, a)] if c]
        cand = [(d, ok, t) for d, c, ok, t in rel if c]
        # 폭이 다른 문은 후보에서 빼지만, 번호가 그 문 그림에 직접 겹쳐 있으면 폭이 달라도 그 문의 번호일 수 있다
        live = [(d, ok, t) for d, ok, t in cand if d.may_be(w) or d.deep(m.outline) > JOIN]
        names = [f"{d}: {t}, {d.width_text()}" + ("" if d.may_be(w) else f" → 폭 {w} 인 문일 수 없음") for d, ok, t in cand] + odd
        good = [(d, t) for d, ok, t in live if ok]
        if not live:
            wrong = [d for d, ok, _ in cand if ok]
            if len(cand) == 1 and wrong and not odd:           # 이 번호가 붙은 문은 하나인데 폭이 다르다: 폭 조건에서 떨어지게 그대로 넘긴다
                return cand[0][0], cand[0][2], names
            if odd:
                return None, "이 번호를 설명할 수 있는 것이 문짝을 못 찾은 호뿐: " + " / ".join(odd), names
            return None, "번호가 여는 호·문짝 선에 겹치지도, 어느 문의 폭 안에서 마주 보지도 않음" + ("(막히지 않은 다른 문은 폭이 맞지 않음)" if cand else ""), names
        if len(live) + len(odd) > 1:
            return None, "이 번호를 설명할 수 있는 문이 둘 이상: " + " / ".join([str(d) for d, _, _ in live] + odd), names
        if not good:
            return None, f"{live[0][0]}: {live[0][2]}", names
        d, txt = good[0]
        bad = self.closer(p, m, d, w) or p.astray(m, d) or only not in (None, d) and f"테두리에 닿아 꺾인 선이 지시선이면 {only}, 아니면 {d} → 못 정함"
        return (None, bad, names) if bad else (d, f"{d}: {txt}", names)

    def width(self, p, key):
        """평면도 p 의 층에서 번호 key 의 문일람표 폭(한 가지로 정해지지 않으면 None)."""
        ws = set().union(*(self.widths.get((key, self.split_floor(x)[1]), ()) for x in p.floors))
        return ws.pop() if len(ws) == 1 else None

    def owner(self, p, e, m):
        """문 e 가 다른 번호의 문인 것이 확인됐는가: 지시선·겹침·마주 봄으로 e 하나에만 이어지고, 문일람표 폭이 e 와 맞고, m 보다 e 에 가까운(지시선이면 거리는 안 본다) 번호가 있다."""
        for o in p.numbers:
            if o is not m:
                if id(o) not in self._door_of:
                    d = self.number_door(p, o, self.width(p, o.name))[0]
                    self._door_of[id(o)] = d if d is not None and d.may_be(self.width(p, o.name)) else None
                if self._door_of[id(o)] is e and (o.led or e.deep(o.outline, wide=True) > e.deep(m.outline, wide=True)):
                    return True
        return False

    def unowned(self, p, m, d, w, only=None):
        """문 d 를 마주 보기만 한 번호 m 이, 비켜 적힌 다른 문의 번호일 수 있으면 그 글(없으면 빈 글). only: 이 문들만 본다.
        볼 문: 폭 w 일 수 있고 번호에서 벽 없이 이어지는 옆문·맞은편 문 가운데, 번호가 그 문의 폭 하나 안으로 비켜 있는 것. R현장두 판에서 문 폭 밖으로 비켜 적은 번호 6개가
        문 끝에서 141~974mm(모두 그 문의 폭 1,000~1,100 안)에 있는 것이 근거다. 문까지의 거리는 벽이 막을 때까지 보고 따로 한도를 두지 않는다(마주 보는 문을 찾을 때와 같다).
        주인(다른 번호)이 확인된 문만 뺀다. 문짝을 못 찾은 호는 주인을 확인할 수 없다."""
        c = m.outline.center

        def near(lines):
            for a, b in lines:
                L = _dist(a, b)
                k = ((c[0] - a[0]) * (b[0] - a[0]) + (c[1] - a[1]) * (b[1] - a[1])) / L
                slack = max(L, w or 0)                     # 문틀을 못 잰 문은 닫히는 줄이 문 폭보다 짧다
                if -slack <= k <= L + slack:
                    return True
            return False
        for e in p.doors if only is None else only:
            if e is not d and e.may_be(w) and near(e.shut()) and not p.blocked(m.outline, e) and not self.owner(p, e, m):
                return f"벽 없이 이어지는 자리에 같은 폭일 수 있는 다른 문({e})이 있고 그 문의 번호를 확인 못 함"
        if only is None and any(near([(a[0], a[1]), (a[0], a[3])]) and not all(p.walled(c, q) for q in a[:4]) for a in p.odd):
            return "벽 없이 이어지는 자리에 문짝을 못 찾은 호가 있음"
        return p.rival_slot(m, w) if only is None else ""

    def _cell_basis(self, r, it, p, x, tags, dd):
        """v67 (rules.json '문번호대조'.'그림칸기준'): 창호일람표 그림 칸만으로 '이 문은 이 틀 안의 문' 이 닫히는가 → 근거 글(아니면 빈 글).
        ① 문 번호의 지시선이 그림의 문짝에 닿고(x['문']) ② 그 문짝이 부호의 전체 폭 치수 안에 그려져 있고 ③ 문일람표 크기가 그림의 문짝·틀 두께로 설명되고
        ④ 그림의 출입구 1 = 이 층에서 그 부호를 참조하는 문 1 = 평면도의 그 부호 글 1(집계 1) = 틀 안의 문 그림 1.
        이때는 평면도에서 틀 선을 따라가다 끊기거나(path_gaps) 문 자리에 벽인지 못 가린 선이 지나가도(spot_taken) 막지 않는다. 나머지 조건(번호가 그 문 바로 앞, 문짝 수, 문틀 폭)은 그대로 본다."""
        g = self.opts.get("그림칸기준")
        if not isinstance(g, dict) or g.get("사용") is not True:
            return ""
        d, f, reg = x.get("문"), getattr(it, "region_sheet", None), getattr(it, "region", None)
        if d is None or f is None or not reg or not it.width or not (r["w"] and r["h"]) or x["출입구"] != 1 or len(tags) != 1 or len(dd) != 1:
            return ""
        whole = [v for v in getattr(f, "dims", ()) or () if v["o"] == "h" and abs(v["val"] - it.width) <= SIZE_TOL and v["span"][0] <= d["x0"] + JOIN and v["span"][1] >= d["x1"] - JOIN
                 and abs(v["span"][1] - v["span"][0] - it.width) <= SIZE_TOL and reg[0] <= v["tx"] <= reg[2] and reg[1] - 500 <= v["ty"] <= reg[3]]
        if not whole or not explain_size(r["w"], r["h"], d)[0]:
            return ""
        fls = set(r["층"])
        n = sum(o["개소"] * o["문수"] for o in self.rows if not o["빗금"] and it.code in o["참조"] + o["다른부호"] and (set(o["층"]) & fls or not o["층"]) and (not o["동"] or not r["동"] or o["동"] == r["동"]))
        if n != 1 or len(r["층"]) != 1 or any(self.counts.get(it.code, {}).get(k, 0) != 1 for k in p.floors if self.split_floor(k)[1] in fls):
            return ""
        return (f"{it.code} 그림 칸의 전체 폭 {it.width} 치수 안에 그려진 문짝({d['x1'] - d['x0']:.0f})에 문 번호 지시선이 닿음, 그림의 출입구 1 = 이 층의 참조 문 1 = 평면도 {it.code} 1")

    @staticmethod
    def count_off(r):
        """수량에 든 줄 r 의 새로 읽은 개소 × 층 수가 지금 수량과 다르면 그 글."""
        n, now = r["개소"] * len(r["층"]), {float(v) for v in (getattr(r["item"], "sched_qty", None), r["item"].qty) if v is not None}
        return "" if now == {float(n)} else f"새로 읽은 문 수 {r['개소']}개소 × {len(r['층'])}개 층 = {n} 과 지금 수량 {'·'.join(f'{v:g}' for v in sorted(now)) or '없음'} 이 다름"

    @staticmethod
    def closer(p, m, d, w):
        """검산: 번호 m 에서 문 d 보다 가까운 곳에 같은 폭일 수 있는 다른 문이 벽에 막히지 않고 있으면 정하지 않는다(가깝다는 것은 확정 근거로 쓰지 않는다)."""
        near = -d.deep(m.outline, wide=True)
        for e in p.doors:
            if e is not d and e.may_be(w) and -e.deep(m.outline, wide=True) < near and not p.blocked(m.outline, e):
                return f"{d} 를 마주 보지만 더 가까운 곳에 같은 폭일 수 있는 {e} 가 있음"
        if any(-_deep_arc(m.outline, a) < near for a in p.odd):
            return f"{d} 보다 가까운 곳에 문짝을 못 찾은 호가 있음"
        return ""

    def tag_doors(self, p, t):
        """부호 글 → 문들, 못 정한 까닭(문을 하나로 정했어도 지시선일 수 있는 선이 다른 데로 가면 까닭을 남긴다). 지시선이 있으면 지시선 끝의 문, 없으면 원 안에 든 문. 지시선인지 테두리에 모서리가 닿은 다른 선인지 못 가리면 두 가지로 읽어 같아야 한다."""
        if t.led:
            ds, bad = p.linked(t)
            return ds, bad or p.astray(t, ds[0])
        got = p.overlapped(t) if t.outline else []
        if t.leaders:
            ds, bad = p.linked(t)
            if bad or {id(d) for d in ds} != {id(d) for d in got}:
                return got + [d for d in ds if d not in got], "원에 닿아 꺾인 선이 지시선인지 못 가림" + (f"({bad})" if bad else "(지시선이면 다른 문)")
        return got, p.astray(t, got[0] if got else None) if t.outline else "테두리를 못 찾음"

    def _judge_door(self, r, it, p, m, tags, res, cond, val):
        """독립된 문: 조건 1~4 를 하나도 건너뛰지 않고 다 본다(5 는 모든 줄을 본 뒤 _one_to_one 에서)."""
        code, ev, ref = it.code, res["근거"], res["참고"]

        def put(k, bad, good=""):
            cond[k] = ["안 됨", bad] if bad else ["됨", good]
        # 1. 참조와 크기 (참조 하나·층·살아 있음은 앞에서 걸렀다)
        note = scope_note(r, it, list(self.items.values()))
        put(1, "문일람표 줄에 크기가 없어 견줄 수 없음" if not (r["w"] and r["h"]) else
            f"크기 다름: 문일람표 {r['w']}×{r['h']} / {code} {it.width}×{it.height}" if (it.width, it.height) != (r["w"], r["h"]) else
            f"산출 범위를 나누는 글이 있음({note})" if note else "", f"{code} 하나를 가리킴, 두 일람표 크기 {r['w']}×{r['h']} 같음")
        # 부호 글마다 닿은 문
        links = [(t, *self.tag_doors(p, t)) for t in tags]
        val["부호원"] = [((round(t.pos[0]), round(t.pos[1])), [d.id for d in dd], b) for t, dd, b in links]
        # 4. 번호와 문
        door, txt, names = self.number_door(p, m, r["w"])
        val["후보"] = names
        if door is None:
            put(4, txt)
            for k in (2, 3, 5):
                put(k, "번호의 문이 정해지지 않아 볼 수 없음")
            self._hint(p, m, tags, ref)
            return MAYBE
        val["문"], val["폭"] = door.id, door.width_text() if door.frame else door.frame_why
        clash = self.room_clash(r, p, door, val, ref)
        val["묶음"] = {fl: self.bundle(code, fl, r["동"], p) for fl in r["층"] if fl in {self.split_floor(x)[1] for x in p.floors}}
        face = self.grade(m, door, val) in GRADES[2:]      # 실명이 같아도 그 방에 출입문이 여럿일 수 있어 마주 보기만 한 줄과 똑같이 본다
        lone = self.unowned(p, m, door, r["w"]) if face else ""
        weak = [f"{_floor_ko(fl)}: {', '.join(b['까닭'])}" for fl, b in val["묶음"].items() if face and not b["닫힘"]]
        put(4, f"{txt} / {clash}" if clash else f"{txt} / 번호가 마주 보기만 하는데 {lone}" if lone else
            f"{txt} / 번호가 마주 보기만 하는데 {_j(code, '을', '를')} 참조하는 문과 평면도의 {code} 수를 맞춰 볼 수 없음({' / '.join(weak)})" if weak else "",
            f"{txt} / 문일람표 실명 '{r['실']}': {val.get('실명')}")
        # 2. 부호 원과 문
        tied = [(t, dd, b) for t, dd, b in links if door in dd]
        bad = good = ""
        if m.led and not tied and links and all(t.led and not b for t, _, b in links):
            put(2, f"{code} 글의 지시선은 모두 다른 문을 가리킴")
            res["까닭"].append(f"문 번호 지시선 끝은 {door}, {code} 글의 지시선은 모두 다른 문을 가리킴")
            return OTHER
        if not tied:
            near = max(((door.deep(t.outline), door.deep(t.outline, wide=True), t) for t in tags if t.outline), key=lambda z: z[1], default=None)
            bad = f"{code} 원 {len(tags)}개 가운데 이 문({door})의 여는 호·문짝 선이 안에 들어온 것이 없음"
            if near and near[0] > JOIN:
                bad += "(가장 가까운 원은 " + ("지시선이 있어 그 끝을 따름)" if near[2].leaders else "벽 너머로만 겹침)")
            elif near and near[1] > JOIN:
                bad += f"(가장 가까운 원은 닫힌 자리의 선에만 {near[1]:.0f}mm 걸치고 여는 호·열린 문짝과는 {-near[0]:.1f}mm 떨어짐)"
            elif near:
                bad += f"(가장 가까운 원까지 {-near[1]:.1f}mm)"
        elif len(tied) > 1:
            bad = f"같은 문에 {code} 글 {len(tied)}개가 걸림"
        else:
            t, dd, b = tied[0]
            where = f"{code} 글({t.pos[0]:.0f},{t.pos[1]:.0f})"
            more = [d for d in p.doors if d is not door and (d in dd or not t.led and d.deep(t.outline, wide=True) >= -JOIN)]
            odd = [a for a in p.odd if not t.led and _deep_arc(t.outline, a) >= -JOIN]
            hit = p.pointing(door, [t])                     # 이름이 같은 부호 글도 뺀 것 없이 본다
            loose = [o for o, d2, b2 in links if o is not t and (not d2 or b2) and not p.blocked(o.zone, door)]
            if b:
                bad = f"{where}: {b}"
            elif more:
                bad = f"{where} 에 다른 문도 걸림({', '.join(str(d) for d in more)})"
            elif odd:
                bad = f"{where} 에 문짝을 못 찾은 호도 걸림"
            elif [o for o in hit if o.name != code]:
                bad = f"다른 창호 부호도 이 문을 가리킴({', '.join(sorted({o.name for o in hit if o.name != code}))})"
            elif hit:
                bad = f"같은 문에 다른 {code} 글의 원도 닿음"
            elif not t.shown:
                bad = f"{where} 이 얼리거나 끈 레이어에 있어 화면에 보이지 않음(집계에는 들어 있음)"
            elif not t.counted:
                bad = f"{where} 이 평면도 집계에 들어가지 않음 → 줄을 빼면 0 이 됨"
            elif loose:
                bad = (f"같은 층에 문에 닿지 않은 {code} 원이 있고({', '.join(f'{o.pos[0]:.0f},{o.pos[1]:.0f}' for o in loose)}) "
                       f"이 문({door})과 사이에 벽이 없음 → 이 문의 부호가 어느 원인지 정할 수 없음")
            else:
                good = (f"{where} 지시선 끝이 {door} 하나에 닿음" if t.led else f"{where} 원 안에 {door} 의 여는 호·문짝 선이 {door.deep(t.outline):.0f}mm 들어옴") + ", 집계에 1개"
        put(2, bad, good)
        # 3. 문 폭
        f, w = door.frame, r["w"]
        if f is None:
            put(3, door.frame_why)
        elif not w:
            put(3, "문일람표 줄에 폭이 없음")
        else:
            if code not in self.basis:
                self.basis[code] = figure_basis(it, self.shapes)
            k = self.basis[code]
            label = {"바깥": "문틀 바깥 끝 사이", "가운데": "틀 가운데 사이", "안": "문틀 안쪽"}
            got, head = getattr(f, k or "바깥"), f"일람표 그림의 {it.width} 은 {label[k]}, " if k else ""
            same = [label[x] for x in label if abs(getattr(f, x) - w) <= SIZE_TOL and x != (k or "바깥")]
            put(3, "" if abs(got - w) <= SIZE_TOL else f"{head}평면도 {label[k or '바깥']} {got:.0f} ≠ {w} ({f})" + (f" → {same[0]} 기준이면 {w} 로 맞지만 일람표 그림의 치수는 그 기준이 아니라서 차이가 설명되지 않음" if same and k else ""),
                f"{head}평면도 {label[k or '바깥']} {got:.0f} = {w} ({f})")
        if any(cond[k][0] == "안 됨" for k in (1, 2, 3, 4)):
            cond[5] = ["안 됨", "앞 조건을 못 갖춰 하나씩 잇지 못함"]
            return MAYBE
        self.claims.append(dict(줄=r, 결과=res, 조건=cond, 도면=p, 번호=m, 문=door, 부호=tied[0][0], 큰틀=False))
        ev.append(f"{p.title}: {cond[4][1]} / {cond[2][1]} / {cond[3][1]}")
        return CONFIRM

    def _judge_frame(self, r, it, p, m, tags, marks, mine, labels, res, cond, val):
        """큰 틀 안의 문: 부호 그림의 문짝에 번호가 붙어 있고 평면도의 그 틀 안 문 앞에 번호가 있는가.
        틀의 범위는 지시선이 따라간 길(꺾인 틀이면 꺾인 대로)이고, 그 길에 실제 틀 선이 그려져 있어야 한다."""
        code, ev, ref = it.code, res["근거"], res["참고"]

        def no(k, txt):
            cond[k] = ["안 됨", txt]
            return MAYBE
        live = sorted({x["부호"] for x in labels} - {code})
        if live:
            return no(4, f"번호 {_j(r['번호'], '이', '가')} 다른 부호 그림에도 적혀 있음({', '.join(live)})")
        if len(mine) != 1 or mine[0]["문"] is None:
            return no(4, f"{code} 그림 칸의 번호 {r['번호']}: " + (f"{len(mine)}곳에 적힘" if len(mine) != 1 else mine[0]["까닭"]))
        x = mine[0]
        note = scope_note(r, it, list(self.items.values()))
        if note:
            return no(1, f"산출 범위를 나누는 글이 있음({note})")
        span = [(t, *p.spanned(t)) for t in tags]
        val["부호원"] = [((round(t.pos[0]), round(t.pos[1])), [d.id for d, _ in dd], b) for t, dd, b in span]
        bad = [b for _, _, b in span if b]
        if bad:
            return no(2, f"평면도 {code}: {bad[0]}")
        front, _ = p.facing(m)
        inside = [(t, dd) for t, dd, _ in span if front is not None and front.id in {z.id for z, _ in dd}]
        if len(inside) != 1:
            self._hint(p, m, tags, ref)
            return no(4, f"평면도에서 번호 {r['번호']} 앞의 문이 {code} 틀(지시선 두 끝 사이) 안에 있는지 확인 못 함")
        (t, dd), d = inside[0], front
        _, clear = p.facing(m, dd, strip=True)
        val["문"], val["폭"], val["후보"] = d.id, d.width_text() if d.frame else d.frame_why, [str(d)]
        c = m.outline.center
        if p.odd_near(c, d.gap(c)):
            return no(4, f"번호 {r['번호']} 에 더 가까운 곳에 문인지 못 가린 호가 있음(문짝 선을 못 찾음)")
        if not clear:
            return no(4, f"번호 {_j(r['번호'], '과', '와')} {code} 틀의 문 사이에 {p.last} 있음")
        if m.leaders:
            own, b = p.linked(m)
            if b or own != [d]:
                return no(4, f"평면도 번호의 지시선이 이 문과 부딪침: {b or '지시선 끝은 ' + ', '.join(str(z) for z in own)}")
        if p.astray(m, d):
            return no(4, p.astray(m, d))
        if not m.led:                                      # 번호가 가리킬 수 있는 다른 문
            rival = [str(e) for e in p.doors if e is not d and e.may_be(r["w"]) and p.meets(m, e)[0] and not p.owned(e, m)] + [t2 for a in p.odd for c2, _, t2 in [p.meets(m, a)] if c2]
            if rival or self.closer(p, m, d, r["w"]):
                return no(4, f"번호 {r['번호']} 을 설명할 수 있는 다른 문도 있음({', '.join(rival)})" if rival else self.closer(p, m, d, r["w"]))
        clash = self.room_clash(r, p, d, val, ref)
        if clash:
            return no(4, clash)
        lone = self.unowned(p, m, d, r["w"], [z for z, _ in dd]) if self.grade(m, d, val) in GRADES[2:] else ""       # 틀 밖의 문은 이 번호의 문이 아니다: 창호일람표의 이 틀 그림에 번호가 적혀 있다
        if lone:
            return no(4, f"번호가 마주 보기만 하는데 {lone}")
        hit = p.pointing(d, [t]) + [o for o in p.codes + p.others if o is not t and len(o.leaders) == 2 and d.id in {z.id for z, _ in p.spanned(o)[0]}]
        if hit:
            return no(2, f"{code} 틀 안의 이 문을 다른 창호 부호도 가리킴({', '.join(sorted({o.name for o in hit}))})")
        with_no = {id(t2) for t2, d2, _ in span for m2 in marks if p.facing(m2)[0] is not None and p.facing(m2)[0].id in {z.id for z, _ in d2}}
        if len(with_no) != len(tags):
            return no(4, f"평면도의 {code} 틀 {len(tags)}개 / 번호가 든 틀 {len(with_no)}개")
        two = sorted({m2.name for m2 in p.numbers if m2 is not m and p.facing(m2)[0] is d and p.facing(m2, dd, strip=True)[1]})
        if two:
            return no(4, f"{code} 틀의 같은 문 앞에 다른 문 번호도 있음({', '.join(two)})")
        cond[4] = ["됨", f"{code} 그림의 문짝에 지시선으로 {r['번호']}(끝 {x['끝'][0]},{x['끝'][1]}), 평면도 번호가 틀 안의 {d} 바로 앞" + ("" if m.leaders else "(평면도 번호에는 지시선 없음)")]
        if not t.shown:
            return no(2, f"{code} 글이 얼리거나 끈 레이어에 있어 화면에 보이지 않음(집계에는 들어 있음)")
        if not t.counted:
            return no(2, f"{code} 글이 평면도 집계에 들어가지 않음 → 줄을 빼면 0 이 됨")
        if d.frame is None:
            return no(2, f"{code} 틀 안의 이 문: {d.frame_why} → 어느 선이 틀 선인지 몰라 문이 그 틀 안에 있는지 확인 못 함")
        cell, passed = self._cell_basis(r, it, p, x, tags, dd), []       # v67: 일람표 그림 칸이 이 문을 그 틀 안에 그려 놓았는가(평면도 틀 선 따라가기를 대신한다)
        for taken in (p.spot_taken(d), p.astray(t, None)):
            if taken and not (cell and (taken.startswith(SPOT_WALL) or taken.startswith(f"{t.name} 테두리에 딱 붙지 않은"))):
                return no(2, f"{code} 틀 안의 이 문({d}): {taken}")
            passed += [taken] if taken else []
        gaps, fill = p.path_gaps(t, d)
        if gaps and not cell:
            return no(2, f"{code} 지시선이 따라간 길에 틀 선이 없는 구간이 있음({'·'.join(str(g) for g in gaps)}mm) → 문이 그 틀 안에 있는지 확인 못 함")
        if gaps:
            passed.append(f"지시선이 따라간 길에 틀 선이 없는 구간({'·'.join(str(g) for g in gaps)}mm)")
        more = sum(any(abs(-(a[0][0] - o[0]) * u[1] + (a[0][1] - o[1]) * u[0]) <= FRAME_DEPTH and lo <= (a[0][0] - o[0]) * u[0] + (a[0][1] - o[1]) * u[1] <= hi for o, u, lo, hi, _, _ in p.frame_path(t)) for a in p.odd)
        if x["출입구"] != 1 or len(dd) != 1 or more:         # 정밀하게 짝짓지 않는다: 문짝 총수나 폭 하나가 같아도 어느 번호가 어느 출입구인지는 모른다
            return no(2, f"{code} 틀 하나에 출입구가 하나가 아님(일람표 그림 {x['출입구']}개 / 평면도 {len(dd)}개" + (f", 문인지 못 가린 호 {more}개" if more else "") + ") → 어느 출입구의 번호인지 못 정함")
        n_fig, n_plan = x["문"]["짝"], len(d.leaves)
        if n_fig != n_plan:
            return no(2, f"문짝 수가 다름: 일람표 그림 {n_fig}짝 / 평면도 {n_plan}짝")
        ends = [q for q, _ in t.tips]
        if passed:                                         # v67: 평면도에서는 틀 선을 끝까지 못 따라갔으나 일람표 그림 칸이 근거
            res["그림칸"] = cell + " / 평면도에서 못 가린 것: " + " / ".join(passed)
        cond[2] = ["됨", f"{code} 지시선 두 끝(" + ", ".join(f"{q[0]:.0f},{q[1]:.0f}" for q in ends) + f")이 묶는 틀 안의 문, " + (f"일람표 그림 칸 기준({CELL_NOTE}): {cell}" if passed else "틀 선이 끊기지 않음") + (f"(문이 든 자리 {fill[0]}mm 는 이 문의 두 문틀 사이)" if fill else "") + f", 문짝 수 일람표 {n_fig} = 평면도 {n_plan}, 집계에 1개"
                   + (f", 두 끝 사이 {_dist(*ends):.0f} = 창호일람표 폭 {it.width}" if it.width and abs(_dist(*ends) - it.width) <= SIZE_TOL else "")]
        if r["w"]:
            ok, txt, k = explain_size(r["w"], r["h"], x["문"])
            diff = "" if x["치수"] is None or x["치수"] == r["w"] else f" / 그림 치수 {x['치수']} 와 {abs(r['w'] - x['치수'])}mm 다름"
            if not ok:
                return no(1, txt + diff)
            cond[1] = ["됨", txt + diff]
            f = d.frame
            if f is None:
                return no(3, d.frame_why)
            label = {"바깥": "문틀 바깥 끝 사이", "가운데": "틀 가운데 사이", "안": "문틀 안쪽"}[k]
            if abs(getattr(f, k) - r["w"]) > SIZE_TOL:
                return no(3, f"평면도 {label} {getattr(f, k):.0f} ≠ {r['w']} ({f})")
            cond[3] = ["됨", f"평면도 {label} {getattr(f, k):.0f} = {r['w']} ({f})"]
        else:
            cond[1] = ["됨", "크기 없는 줄(크기는 견주지 않음)"]
            cond[3] = ["됨", f"견줄 폭이 없음({val['폭']})"]
            ref.append("줄에 크기가 없어 크기는 견주지 않음")
        wide = x["문"]["x1"] - x["문"]["x0"]
        if abs(wide - d.frame.안) > SIZE_TOL:
            return no(3, f"일람표 그림의 문짝 폭 {wide:.0f} ≠ 평면도 문틀 안쪽 {d.frame.안:.0f}")
        self.claims.append(dict(줄=r, 결과=res, 조건=cond, 도면=p, 번호=m, 문=d, 부호=t, 큰틀=True))
        ev.append(f"{p.title}: {cond[4][1]} / {cond[2][1]} / {cond[1][1]}" + (f" / {cond[3][1]}" if r["w"] else ""))
        return CONFIRM

    # -- 5. 하나씩: 번호 글 하나·문 하나·집계된 부호 글 하나. 겹치면 그 문끼리만 함께 보류한다
    def _one_to_one(self):
        for a in self.claims:
            p, d, bad = a["도면"], a["문"], []
            for b in self.claims:
                if b is a or b["도면"] is not p:
                    continue
                if b["문"] is d:
                    bad.append(f"문 번호 {b['줄']['번호']} 도 이 문({d})으로 이어짐")
                elif b["부호"] is a["부호"] and not (a["큰틀"] and b["큰틀"]):
                    bad.append(f"문 번호 {b['줄']['번호']} 도 같은 {a['부호'].name} 글로 이어짐")
            for m in p.numbers:
                if m is not a["번호"] and (p.led_to(m, d) or not m.led and (d.deep(m.outline) > JOIN or p.meets(m, d)[0] and d.may_be(self.width(p, m.name)))):
                    bad.append(f"다른 문 번호 {m.name}({m.pos[0]:.0f},{m.pos[1]:.0f})도 이 문({d})을 가리킬 수 있음")
            for m in p.strays:                              # 문일람표에 없거나 테두리를 못 읽은 번호꼴 글: 폭을 견줄 수 없으므로 문에 닿거나 마주 보면 그 문의 번호일 수 있다
                if d.deep(m.zone, wide=True) >= -JOIN or p.led_to(m, d) or not m.led and m.outline and m.outline.kind != "네모" and p.meets(m, d)[0]:
                    bad.append(f"번호꼴 글 {m.name}({m.pos[0]:.0f},{m.pos[1]:.0f}, 문일람표에 없거나 테두리를 못 읽음)도 이 문({d})을 가리킬 수 있음")
            a["조건"][5] = ["안 됨", " / ".join(dict.fromkeys(bad))] if bad else ["됨", "번호 글·문·부호 글이 하나씩 이어지고 다른 번호·부호가 이 문을 가리키지 않음"]
        for a in self.claims:
            if a["조건"][5][0] == "안 됨":
                r, m = a["줄"], a["번호"]
                a["결과"]["까닭"].append(f"{r['번호']}({m.pos[0]:.0f},{m.pos[1]:.0f}) 조건 5 {CONDS[5]}: {a['조건'][5][1]}")
                r["그림조건"] = False
                if r["판정"] == CONFIRM:
                    r.update(판정=MAYBE, 근거=[])

    def _fit(self):
        """v67: 앞 조건으로 못 가린 혼자 서 있는 문을 층·부호 묶음 단위로 한꺼번에 맞춰 본다(door_fit, rules.json '문번호대조'.'한장맞춤'). 꺼져 있으면 아무것도 하지 않는다."""
        import sys
        from . import door_fit
        self.fit_log = door_fit.fit(self, sys.modules[__name__], self.opts)

    def _notes(self):
        """확정하지 못한 줄을 층·부호로 묶은 글. 어느 번호가 어느 부호 글과 같은 문인지는 단정하지 않는다."""
        by = defaultdict(list)
        for r in self.rows:
            if r["수량줄"] and r.get("판정") == MAYBE and r["참조"] and r["w"] and r["h"]:
                for fl in r["층"] or ["?"]:
                    by[fl, r["동"], tuple(r["참조"])].append(r)
        for (fl, bd, codes), rs in by.items():
            area = [r["w"] * r["h"] / 1e6 for r in rs]
            each = f"{area[0]:.2f}㎡씩" if len({round(a, 4) for a in area}) == 1 else "·".join(f"{a:.2f}" for a in area) + "㎡"
            counted, name = [], "·".join(codes)
            for c in codes:
                n = max([self.counts.get(c, {}).get(x, 0) for p in self.plan_of(fl, bd) for x in p.floors if self.split_floor(x)[1] == fl] or [0])
                counted.append((c, n, {id(a["부호"]) for a in self.claims if a["부호"].name == c and a["줄"].get("그림조건") and fl in a["줄"]["층"]}))
            note = dict(층=fl, 부호=name, 번호=[r["번호"] for r in rs], 면적=round(sum(area), 2), 셈=counted,
                        머리=f"{bd + '동 ' if bd else ''}{_floor_ko(fl)} {_j(name, '을', '를')} 참조하는 문 번호 {'·'.join(r['번호'] for r in rs)}({each})")
            self.notes.append(dict(note, 글=note_text(note, counted)))

    # -- 부호 글 하나가 여러 문을 대표하는 표기(SSD-3 꼴), 수 차이, 참조 글 없는 겹침
    def _groups(self):
        by = defaultdict(list)
        for r in self.rows:
            for c in r["참조"]:
                if not r["빗금"]:
                    by[c].append(r)
        for code, rs in by.items():
            it = self.items.get(code)
            if it is None or any(x["부호"] == code for r in rs for x in self.fig.get(r["키"], [])):
                continue                    # 큰 틀 하나에 문이 여럿 든 부호는 대표 표기가 아니다
            for p in self.plans:
                keys = {r["키"] for r in rs if set(r["층"]) & {self.split_floor(x)[1] for x in p.floors}}
                tags = [m for m in p.codes if m.name == code]
                if not keys or not tags:
                    continue
                tied, per = {}, []
                for t in tags:
                    dd, b = p.spanned(t, row=True)
                    dd = dd + [(d, None) for q, _ in t.tips for d in p.touched(q) if d.id not in {z.id for z, _ in dd}]
                    dd = list({d.id: (d, sp) for d, sp in dd}.values())
                    per.append((tuple(round(v) for v in t.pos), len(dd), b, [tuple(round(v) for v in q) for q, _ in t.tips]))
                    tied.update({d.id: d for d, _ in dd})
                if not any(n >= 2 for _, n, _, _ in per):
                    continue
                front = {}
                for m in p.numbers:
                    d, _ = p.facing(m, raw=True)
                    if d is not None:
                        front.setdefault(m.name, set()).add(d.id)
                tied_no = {k for k in keys if front.get(k, set()) & set(tied)}
                seen = {m.name for m in p.numbers}
                self.groups.append(dict(부호=code, 층="·".join(p.floors[:2]), 도면=p.title, 부호글=len(tags), 묶인문=len(tied), 부호별=per,
                                        참조번호=len(keys), 평면도번호=len(keys & seen), 묶인번호=len(tied_no),
                                        묶음밖=sorted((keys & seen) - tied_no), 평면도에없음=sorted(keys - seen),
                                        번호없는문=len({i for i in tied if not any(i in front.get(k, ()) for k in keys)})))

    def _diffs(self):
        for r in self.rows:
            if r["범위"] or r["빗금"] or not r["층"]:
                continue
            for p in {id(p): p for fl in r["층"] for p in self.plan_of(fl, r["동"])}.values():
                n = sum(1 for m in p.numbers if m.name == r["키"])
                if n != r["개소"]:
                    self.diffs.append(dict(층="·".join(p.floors[:2]), 도면=p.title, 번호=r["번호"], 목록=r["개소"], 평면도=n,
                                           자리=[tuple(round(v) for v in m.pos) for m in p.numbers if m.name == r["키"]],
                                           테두리없음=sum(1 for m in p.bare if m.name == r["키"])))

    def _overlaps(self):
        """참조 글이 없는데 문 번호와 문 종류 부호가 한 문 그림에 같이 붙어 보이는 곳. 표시만 한다."""
        rows = {(r["키"], fl): r for r in self.rows if r["수량줄"] and not r["참조글"] and not r["빗금"] for fl in r["층"]}
        for p in self.plans:
            tags = [(t, p.overlapped(t)) for t in p.codes if t.counted and re.search(r"D$", t.name.split("-")[0])]
            for m in p.numbers:
                r = next((rows[m.name, fl] for _, fl in map(self.split_floor, p.floors) if (m.name, fl) in rows), None)
                if r is None:
                    continue
                d = p.nearest(m)
                for t, dd in tags:
                    if d is not None and d in dd:
                        it = self.items.get(t.name)
                        self.overlaps.append(dict(층="·".join(p.floors[:2]), 번호=r["번호"], 부호=t.name, 판정=MAYBE, 문=str(d),
                                                  크기=f"{r['w']}×{r['h']} / {it.width}×{it.height}" if it else "",
                                                  까닭="문일람표에 참조 글이 없음 / 번호 " + (p.linked(m)[1] or "지시선 있음") + f" / {t.name} " + (p.linked(t)[1] or "지시선 있음")))


def analyze(frames, items, plan_counts, edition="", shapes_of=None, opts=None):
    """2단계에서 부를 진입점. 실패해도 물량 계산을 멈추지 않도록 오류는 .error 에 남긴다. opts = rules.json '문번호대조'(v67 의 새 판독 스위치. 없으면 v66 과 같다)."""
    try:
        r = Reading(frames, items, plan_counts, edition, shapes_of, opts)
        r.error = ""
        return r
    except Exception as ex:
        import traceback
        r = Reading.__new__(Reading)
        r.edition, r.rows, r.plans, r.groups, r.diffs, r.overlaps, r.notes, r.claims, r.fig, r.bundles, r.faults = edition, [], [], [], [], [], [], [], {}, {}, [str(ex)]
        r.error = f"{ex}\n{traceback.format_exc()}"
        return r
