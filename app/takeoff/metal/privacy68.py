"""v68 (p6): 평면도의 차면시설 표시. rules '자료추정'.'차면시설' (끄면 v67).
(가) 한 글자 '차': 같은 도면 파일에 범례('차' 옆에 '차면시설 …')가 있을 때만, 창호 집계에 쓴 층 평면도의 '차' 수 × 층 수(창호 세는 방법과 같음).
(나) '차면시설' 낱말만 적힌 현장: 지시선 하나가 창을 몇 개 가리키는지 모르므로 수량은 비우고 참고값(글 수 × 층)만."""
import re

from .sides import sides, whole

ONE = re.compile(r"^\s*차\s*$")
WORD = re.compile(r"차\s*면\s*시\s*설")
ITEM = "차면시설"


def _near(a, b):
    """b 가 a 의 같은 줄 바로 오른쪽."""
    h = max(a.size or 1, 1e-9)
    return abs(b.cy - a.cy) <= 0.8 * h and 0 < b.x0 - a.x1 <= 8 * h


LEG_ONE = re.compile(r"^\s*차\s*[:=：]\s*차\s*면\s*시\s*설", re.M)     # 여러 줄 글의 한 줄도
NOT_ITEM = re.compile(r"제\s*외|없\s*음|미\s*설치|삭\s*제|상\s*세|범\s*례|참\s*조")
NOT_LEG = re.compile(r"제\s*외|없\s*음|미\s*설치|삭\s*제")     # 범례로 쓰지 않는 말
HANGUL = re.compile(r"^\s*[가-힣]\s*$")
AXIS = "가나다라마바사아자카타파하"


def _legend(f):
    """그 장의 범례에 쓰인 글 id 집합. 범례 = '차' + 바로 오른쪽 '차면시설' 글, 또는 한 글 '차 : 차면시설'."""
    out = set()
    words = [t for t in f.texts if WORD.search(t.text or "") and not NOT_LEG.search(t.text or "")]
    for t in f.texts:
        s = t.text or ""
        if any(LEG_ONE.search(x) and not NOT_LEG.search(x) for x in s.split("\n")):
            out.add(id(t))
        elif ONE.match(s):
            w = next((w for w in words if _near(t, w)), None)
            if w is not None:
                out.update((id(t), id(w)))
    return out


def _sheet(f):
    """도면 한 장(도곽). 한 도곽을 층별 그림으로 나눈 것들은 같은 장이라 범례를 같이 쓴다."""
    i = getattr(f, "index", None)
    return (getattr(f, "source", None), i) if i is not None else id(f)


def _uniq(ts):
    """겹쳐 쓴 글(글자 높이 절반 안)은 하나."""
    out = []
    for t in ts:
        r = 0.5 * max(t.size or 1, 1e-9)
        if not any(abs(t.cx - u.cx) <= r and abs(t.cy - u.cy) <= r for u in out):
            out.append(t)
    return out


def _not_mark(t, singles):
    """자간을 벌린 낱말('주 차 장', '단 차', '차 도', 세로쓰기 포함)의 '차', 열 기호('가~하')의 '차'."""
    h = max(t.size or 1, 1e-9)
    for u in singles:
        dx, dy = abs(u.cx - t.cx), abs(u.cy - t.cy)
        if u is not t and u.text.strip() in "주장량단도" and min(dx, dy) <= 0.5 * h and max(dx, dy) <= 15 * h:
            return True
    for k in (0, 1):
        line = {u.text.strip() for u in singles if u is not t and u.text.strip() in AXIS
                and abs((u.cy - t.cy) if k == 0 else (u.cx - t.cx)) <= 0.5 * h}
        # '자'·'카' 는 '차' 의 앞뒤 열 기호라 둘만 나란해도 열 기호로 본다(분할 평면)
        if len(line) >= 3 or {"자", "카"} <= line:
            return True
    return False


def rows(frames, plan_counts, jaryo):
    """금속물량 줄 튜플 목록(없으면 빈 목록). 범례는 그 장(도곽)에 있을 때만 그 장의 '차' 를 센다."""
    if not isinstance(jaryo, dict) or not jaryo.get("사용"):
        return []
    r = jaryo.get("차면시설")
    if not isinstance(r, dict) or not r.get("사용", True):
        return []
    plans = getattr(plan_counts, "plan_frames", None) or []
    legs = {}
    for f in list(frames) + [p[0] for p in plans]:
        legs.setdefault(_sheet(f), set()).update(_legend(f))
    known = any(legs.values())
    marks, loose, words = [], [], []
    for f, fl, _ in sides(plan_counts, plans):      # v68 n14: 갈린 장은 자기 쪽 표시만(범례는 위에서 장 전체)
        used = legs.get(_sheet(f), set())
        ones = [t for t in f.texts if ONE.match(t.text or "") and id(t) not in used]
        if known and ones:
            singles = [t for t in whole(f).texts if HANGUL.match(t.text or "") and id(t) not in used]
            m = _uniq([t for t in ones if not _not_mark(t, singles)])
            if m:
                # 그 장에 범례가 있고 층을 알 때만 수량, 아니면 후보
                (marks if used and fl else loose).append((f, len(fl) or 1, len(m)))
        w = _uniq([t for t in f.texts if WORD.search(t.text or "") and len((t.text or "").strip()) <= 24
                   and not NOT_ITEM.search(t.text or "") and not LEG_ONE.search(t.text or "") and id(t) not in used])
        if w and not any(whole(x[0]) is whole(f) for x in marks + loose):
            words.append((f, len(fl) or 1, len(w)))

    def desc(lst):
        return ", ".join(f"{(f.title or '').strip()} {c}개×{n}층" for f, n, c in lst)
    out = []
    if marks:
        total = sum(n * c for _, n, c in marks)
        out.append((ITEM, ITEM, "평면 '차' 표시", "개소", total, "", None,
                    f"자료 추정 기준(근거: 범례 '차 : 차면시설 설치') / 도면: {desc(marks)} = {total}곳. 층 곱하기는 창호와 같음. 가리키는 창의 크기·재료는 도면에 없음 → 확인"))
    if loose:
        total = sum(n * c for _, n, c in loose)
        out.append((ITEM, f"{ITEM} 후보 (수량 비움)", "평면 '차' 표시", "개소", None, "", None,
                    f"참고값 {total}: {desc(loose)}. 그 장에 범례가 없거나 층을 모름 → 확인"))
    if words and r.get("글_낱말후보"):
        total = sum(n * c for _, n, c in words)
        out.append((ITEM, f"{ITEM} 후보 (수량 비움)", "'차면시설' 글", "개소", None, "", None,
                    f"참고값 {total}: {desc(words)}. 글 하나가 창을 몇 개 가리키는지, 크기·재료는 도면에서 읽지 못함 → 확인"))
    return out
