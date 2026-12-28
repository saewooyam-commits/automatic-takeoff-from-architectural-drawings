"""v68 (p6): 집수정. rules '자료추정'.'집수정' 의 스위치(끄면 v67).
(1) 글밖_X표_하나: 지시선이 없고 집수정 글 1m 안에 X표 정사각형이 하나뿐이면 센다(글이 사각형 밖 위에 있는 평면도).
(2) 상세도_재질: 평면에 재질 글이 없으면 '집수정 … 상세(도)' 그림 위의 재질(무늬강판 등)을 쓴다(하나로 정해질 때만)."""
import re

TITLE = re.compile(r"집\s*수\s*정.{0,14}상세")
# 도면 번호(A-501, S-501)가 붙은 글은 상세도를 가리키는 글. 'SP-01' 같은 집수정 기호는 도면 번호로 보지 않는다
REF = re.compile(r"참\s*조|참\s*고|별\s*도|(?<![A-Z])(?:A\s*-\s*\d{2,4}|[A-Z]{1,2}\s*-\s*\d{3,4})")
DETAIL = re.compile(r"상\s*세\s*(?:도|[-\d]*\s*$)")     # 상세도 제목(집수정이 아닌 것 포함)
# 집수정이 아닌 X표를 뜻하는 설비·개구부 글(OPEN TRENCH 는 트렌치라 뺌, SUMP PIT 는 집수정이라 PIT 는 E/V 만)
OTHER = re.compile(r"(?<![A-Z])(?:E?PS|EPS|TPS|PD|AD|DA|D\.A\.?|A\.D\.?|OPEN(?!\s*(?:TR|트)))(?![A-Z])|E/?V\s*PIT|ELEV(?!ATION|\.?\s*[=:+±-]\s*\d[\d,.]{2})|(?<![A-Z0-9.])(?<!\d )M\.?H(?![A-Z])|점검구|샤프트|맨\s*홀", re.I)
OWN_HOLE = re.compile(r"집\s*수\s*정\s*(?:용\s*)?맨\s*홀")      # 집수정 자신의 맨홀 뚜껑
SIZE = re.compile(r"(\d,?\d{3}|\d{3})\s*[xX×*]\s*(\d,?\d{3}|\d{3})")


def loose_block(f, poly, bx, s, w_mm):
    """글 밖 X표 정사각형을 확정하면 안 되는 까닭(없으면 None). s = 도면 단위→mm. 사각형·글에서 1m 안의 글을 본다."""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    boxes = [(min(xs), min(ys), max(xs), max(ys)), (bx.x0, bx.y0, bx.x1, bx.y1)]
    for t in f.texts:
        txt = t.text or ""
        oth, sz = OTHER.search(OWN_HOLE.sub(" ", txt)), SIZE.search(txt)
        if not (oth or sz):
            continue
        d = min(((max(a - t.x1, 0, t.x0 - c)) ** 2 + (max(b - t.y1, 0, t.y0 - e)) ** 2) ** 0.5 for a, b, c, e in boxes) * s
        if d > 1000:
            continue
        if oth:
            return f"가까이에 다른 설비·개구부 글 '{txt.strip()[:20]}'"
        dims = [float(v.replace(",", "")) for v in sz.groups()]
        if any(abs(v - w_mm) > 0.1 * w_mm for v in dims):
            return f"가까이 적힌 규격 '{txt.strip()[:20]}' 이 X표 정사각형 {w_mm:,.0f} 과 다름"
    return None


def _below(titles, f):
    """상세도 제목이 그림 아래에 적힌 장이면 True, 위에 적힌 장이면 False, 모르면 None.
    맨 윗줄 제목 위와 맨 아랫줄 제목 아래(글자 높이 60배 안) 가운데 한쪽에만 그림 글이 있으면 그것으로 정한다."""
    top, bot = min(titles, key=lambda t: t.cy), max(titles, key=lambda t: t.cy)
    def n(t, sign):
        h = max(t.size or 1, 1e-9)
        return sum(1 for u in f.texts if u is not t and 3 * h < sign * (u.cy - t.cy) <= 60 * h and abs(u.cx - t.cx) <= 40 * h)
    up, dn = n(top, -1), n(bot, 1)
    return True if up >= 3 and not dn else False if dn >= 3 and not up else None


def detail_material(frames, mat_re):
    """상세도 제목 둘레(제목 글자 높이의 100배 옆, 위·아래 60배 안)의 재질 글 → 하나뿐일 때 그 글, 아니면 None.
    제목이 그림 위인지 아래인지 알면(_below) 그쪽에서 가장 가까운 제목의 것으로 보고, 모르면 양쪽을 다 본다.
    서로 다르면 정하지 않는다. 제목 자체의 재질도 본다. 다른 상세도 제목에 더 가까운 글은 그 상세도 것으로 보고 뺀다.
    '… 상세도 참조' 글·도면목록은 제목이 아니다."""
    got = set()
    for f in frames:
        if re.search(r"목\s*록|목\s*차", getattr(f, "title", None) or ""):
            continue
        titles = [t for t in f.texts if TITLE.search(t.text or "") and not REF.search(t.text or "")]
        others = [t for t in f.texts if DETAIL.search(t.text or "") and not TITLE.search(t.text or "") and not REF.search(t.text or "")]
        # 장 제목(도곽 이름과 같은 글)은 그림 하나의 제목이 아니라서 제목 방향의 근거로 쓰지 않는다
        sheet = re.sub(r"\s", "", getattr(f, "title", None) or "")
        figs = [o for o in others if re.sub(r"\s", "", o.text) != sheet]
        side = _below(titles + figs, f) if titles and figs else None
        for t in titles:
            h = max(t.size or 1, 1e-9)
            for u in f.texts:
                if abs(u.cx - t.cx) <= 100 * h and abs(t.cy - u.cy) <= 60 * h:
                    if side is not None and u is not t and (u.cy < t.cy) != side:
                        continue
                    d = (u.cx - t.cx) ** 2 + (u.cy - t.cy) ** 2
                    if any((u.cx - o.cx) ** 2 + (u.cy - o.cy) ** 2 < d for o in others if side is None or (u.cy < o.cy) == side):
                        continue
                    got.update(m.group(0).strip(" .") for m in mat_re.finditer(u.text or ""))
    return got.pop() if len(got) == 1 else None
