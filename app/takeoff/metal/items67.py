"""v67 (2026-12-25) 새 금속 줄: 청소용 고리(파라펫링)·자전거 거치대는 도면 글에 개수가 적힌 것만 EA,
루프드레인·상자홈통·반사경은 자리 수를 후보로만. rules.json '자료추정' 아래 '청소용고리'·'자전거거치대'·'지붕자리후보'.
도면 글에 없는 것은 줄을 만들지 않는다(없다는 뜻이 아님)."""
import re
from collections import Counter, defaultdict

from ..tags import floors_from_title

# 아는 꼴로 글 전체가 끝까지 읽힐 때만 셈. 그 밖의 말(제외·기존·철거·기준·합계·동 구분 등)이 섞이면 세지 않고 후보로
_HEAD = r"^[\s●■○▶*·\-]*"
HOOK_WORD = r"(?:청\s*소\s*용\s*(?:파\s*라\s*펫\s*트?\s*)?(?:고\s*리|링)|파\s*라\s*펫\s*트?\s*링)"
HOOK_RE = re.compile(_HEAD + HOOK_WORD + r"\s*\(\s*(\d{1,4})\s*(?:EA|개소|개)\s*\)\s*$", re.I)
HOOK_ANY = re.compile(HOOK_WORD + r".*\d\s*(?:EA|개)", re.I)
HOOK_GAP_RE = re.compile(r"(?:청\s*소\s*용\s*고\s*리|파\s*라\s*펫\s*트?\s*링)[^0-9]{0,8}(?:간\s*격|@)\s*[:：]?\s*(?:최\s*대\s*)?([\d.,]+\s*(?:m|M|mm)?)", re.I)
ROOF_RE = re.compile(r"지붕|옥상|옥탑|ROOF", re.I)
PLAN_RE = re.compile(r"평면|주차\s*계획|배치")
NOT_PLAN = re.compile(r"상세|계획서|구적|산출|범죄|생태|조경|방화|피난|개요|목록|심의")
_BIKE = r"자\s*전\s*거\s*(?:거\s*치\s*대|주\s*차\s*장|주\s*차\s*면|주\s*차|보\s*관\s*소|보\s*관\s*대)"
BIKE_PLAIN = re.compile(_HEAD + r"(?:\(\s*)?(?:\d\s*단\s*)?" + _BIKE + r"\s*[:：]?\s*(?:\(\s*)?(\d{1,4})\s*대\s*(?:설\s*치)?\s*\)?\s*$")
BIKE_CALC = re.compile(_HEAD + _BIKE + r"\s*[:：]\s*주\s*차\s*\d+\s*대\s*[x×X*]\s*\d+(?:\.\d+)?\s*%+\s*=\s*\d+(?:\.\d+)?\s*대\s*=\s*(\d{1,4})\s*대\s*설\s*치\s*$")
BIKE_ANY = re.compile(r"\d\s*대")
BIKE_LAW = re.compile(r"법|시행|조례|기준|확보|이상|이하")     # 법령·설치기준 글은 후보로도 내지 않음
# 이런 글이 가까이 있으면 그 대수 표시는 건물 전체의 요약(주차 계획 범례)이라 층별로 더하지 않고 견주기만
BIKE_SUMMARY = re.compile(_HEAD + r"주\s*차\s*면\s*[:：]\s*\d+\s*대", re.M)
OLD_SHEET = re.compile(r"철\s*거|기\s*존|현\s*황|해\s*체|참\s*고|대\s*안")     # 새로 다는 것이 아닌 도면
DETAIL_SHEET = re.compile(r"상\s*세|심\s*의|조\s*경|범\s*죄|생\s*태")
PART = re.compile(r"(?:\d{1,4}|[A-Z가나다라])동(?!측)|(?<!\d)[1-9]/[1-9](?!\d)|[동서남북]측")
BIKE_SITE = re.compile(r"배\s*치|주\s*차\s*계\s*획")     # 층 평면도가 있으면 더하지 않고 견주기만
BIKE_REDRAW = re.compile(r"확\s*대|창\s*호|코\s*[어아]|램\s*프|부\s*분|계\s*단")
_PIPE = r"(?:(?:[Ø∅ΦφO]\s*)?\d+\s*)?"
SPOT = (("루프드레인", re.compile(_HEAD + _PIPE + r"(?:R\s*\.\s*D|ROOF\s*DRAIN|루\s*프\s*드\s*레\s*인)(?:\s*\(\s*건축공사\s*\))?(?:\s*추가)?(?:\s*/\s*[\d.]+)?\s*$", re.I), True),
        ("상자홈통", re.compile(_HEAD + _PIPE + r"(?:(?:스\s*[테텐]\s*인?\s*[리레]\s*스|SST'?L)\s*)?(?:선|상\s*자)\s*홈\s*통\s*$", re.I), False),
        ("반사경", re.compile(_HEAD + r"반\s*사\s*경(?:\s*설\s*치)?(?:\s*\(\s*\))?(?:\s*설\s*치)?(?:\s*[:：]?\s*\d+\s*개소)?\s*$"), False))


def _conf(rules, key):
    J = (rules or {}).get("자료추정")
    if not isinstance(J, dict) or not J.get("사용"):
        return None
    r = J.get(key)
    return r if isinstance(r, dict) and r.get("사용", True) else None


def _key(f):
    t = re.sub(r"\s", "", f.title or "")
    fl = tuple(floors_from_title(f.title or ""))
    part = tuple(PART.findall(t))                # 동·나눠 그린 장은 서로 다른 곳
    if "옥탑" in t:
        return ("옥탑",) + fl + part
    return fl + part if fl else (t,)


def _texts(frames, rx):
    """rx 에 맞는 글 [(도곽, 글, match)] — 같은 자리에 겹쳐 쓴 같은 글은 한 번."""
    from .evidence import overlap_key, owner_map
    own = owner_map(frames)
    seen = set()
    for f in frames:
        for t in f.texts:
            m = rx.search(t.text or "")
            if not m or own.get(id(t), f) is not f:
                continue
            k = (id(f), overlap_key(t))
            if k not in seen:
                seen.add(k)
                yield f, t, m


def _name(f):
    return f"{(f.title or '').strip() or '(제목 없음)'}(도곽 {f.index})"


def _once(found):
    """(개수, 도곽, 글 개체, …) 목록에서 같은 장에 겹쳐 적은 같은 표시(같은 개수, 글자 크기의 10배 안)를 한 번으로."""
    out = []
    for x in found:
        n, f, t = x[:3]
        near = 10 * (getattr(t, "size", 0) or 0)
        if not any(y[1] is f and y[0] == n and abs(y[2].cx - t.cx) <= near and abs(y[2].cy - t.cy) <= near for y in out):
            out.append(x)
    return out


def _by_floor(found):
    """층마다 도곽별 개수 목록. 같은 층을 여러 장에 그렸으면 한 장이 다른 장을 품을 때만 그 장 → (층별 개수 목록, 엇갈린 층 여부)."""
    per = defaultdict(lambda: defaultdict(list))
    for x in found:
        per[_key(x[1])][id(x[1])].append(x[0])
    got, clash = {}, False
    for k, c in per.items():
        sheets = [Counter(v) for v in c.values()]
        best = max(sheets, key=lambda a: sum(n * m for n, m in a.items()))
        clash = clash or any(a != best for a in sheets)
        got[k] = sorted(best.elements(), reverse=True)
    return got, clash


def _total_in_parts(found):
    """한 장에 적힌 여러 대수 가운데 하나가 나머지의 합이면 합계와 구역별 표시가 같이 있는 것."""
    per = defaultdict(list)
    for x in found:
        per[id(x[1])].append(x[0])
    return any(len(v) > 2 and 2 * max(v) == sum(v) for v in per.values())


def _near(x, rx):
    n, f, t = x[:3]
    R = 30 * (getattr(t, "size", 0) or 0)
    return any(u is not t and abs(u.cx - t.cx) <= R and abs(u.cy - t.cy) <= R and rx.search(u.text or "") for u in f.texts)


def _other_floor(left, base):
    """다시 그린 도면이라 뺀 것 가운데, 뺀 도면의 층에 건축 평면도 표시가 하나도 없는 것(창호평면도는 빼고)."""
    keys = {_key(x[1]) for x in base}
    return [x for x in left if x not in base and "창호" not in (x[1].title or "") and _key(x[1]) not in keys
            and (floors_from_title(x[1].title or "") or "옥탑" in (x[1].title or ""))]


def hook_rows(frames, r):
    plan = lambda f: PLAN_RE.search(f.title or "") and not NOT_PLAN.search(f.title or "")
    found, odd = [], []
    for f, t, m in _texts(frames, re.compile(HOOK_WORD, re.I)):
        if not plan(f):
            continue
        g = HOOK_RE.search((t.text or "").strip())
        if OLD_SHEET.search(f.title or "") or DETAIL_SHEET.search(f.title or ""):
            continue
        if g and int(g.group(1)) > 0:
            found.append((int(g.group(1)), f, t))
        elif HOOK_ANY.search(t.text or ""):
            odd.append(f"{_name(f)} '{t.text.strip()[:30]}'")
    found = _once(found)
    out = []
    if odd:
        out.append(("청소용고리", "청소용 고리·파라펫링 후보 (개수를 그대로 못 읽는 글)", "", "EA", None, "", None,
                    "글에 다른 말이 섞였거나 0이라 세지 않음 → 확인: " + "; ".join(dict.fromkeys(odd))[:600]))
    if not found:
        gaps = [f"{_name(f)} '{t.text.strip()[:30]}'" for f, t, m in _texts(frames, HOOK_GAP_RE)]
        if gaps:
            out.append(("청소용고리", "청소용 고리·파라펫링 후보 (간격만 적힘)", "", "EA", None, "", None,
                        "개수가 적혀 있지 않고 간격만 있음 → 파라펫 길이 ÷ 간격은 확인: " + "; ".join(dict.fromkeys(gaps))[:600]))
        return out
    base = [x for x in found if not BIKE_SITE.search(x[1].title or "") and not BIKE_REDRAW.search(x[1].title or "")] or found
    roof = [x for x in base if "옥상" in (x[1].title or "")]      # 옥상 바닥과 그 위 지붕은 다른 곳
    got, clash = _by_floor([x for x in base if x not in roof])
    if roof:
        g2, c2 = _by_floor(roof)
        clash = clash or c2
        for k, v in g2.items():
            if got.get(k) != v:
                got[k + ("옥상",)] = v
    ev = "; ".join(dict.fromkeys(f"{_name(x[1])} '{x[2].text.strip()[:30]}'" for x in found))[:600]
    if odd or _total_in_parts(base) or _other_floor(found, base):
        return out + [("청소용고리", "청소용 고리·파라펫링 후보 (합계·못 읽는 글·다른 층의 부분도가 섞임)", "", "EA", None, "", None, "개수를 하나로 못 정함 → 확인: " + ev)]
    if clash:
        return out + [("청소용고리", "청소용 고리·파라펫링 후보 (도면마다 개수가 다름)", "", "EA", None, "", None, "같은 층의 도면끼리 개수가 다름 → 확인: " + ev)]
    tot = sum(sum(v) for v in got.values())
    return out + [("청소용고리", "청소용 고리·파라펫링", "도면에 적힌 개수", "EA", tot, "", None,
                   f"자료 추정 기준(근거: {r.get('근거')}) / 지붕·평면도에 개수가 적힌 글만, 같은 층의 같은 표시는 다른 도곽에 있어도 한 번: " + ev)]


def bike_rows(frames, r):
    found, odd = [], []                          # (대수, 도곽, 글 개체)
    for f, t, _ in _texts(frames, re.compile(r"자\s*전\s*거")):
        s = (t.text or "").strip()
        g = BIKE_PLAIN.search(s) or BIKE_CALC.search(s)
        if OLD_SHEET.search(f.title or ""):
            continue
        if g and int(g.group(1)) > 0:
            found.append((int(g.group(1)), f, t))
        elif BIKE_ANY.search(s) and not BIKE_LAW.search(s):
            odd.append(f"{_name(f)} '{s[:40]}'")
    found = _once(found)
    cand = lambda why, ev: [("자전거거치대", f"자전거 거치대 후보 ({why})", "", "EA", None, "", None, "대수를 하나로 못 정함 → 확인: " + ev)]
    if not found:
        return cand("개수를 그대로 못 읽는 글", "; ".join(dict.fromkeys(odd))[:600]) if odd else []
    ev = "; ".join(dict.fromkeys(f"{_name(x[1])} '{x[2].text.strip()[:40]}'" for x in found))[:600]
    if odd:
        return cand("개수를 그대로 못 읽는 글이 섞임", ev + " / " + "; ".join(dict.fromkeys(odd))[:300])
    main = [x for x in found if not DETAIL_SHEET.search(x[1].title or "")]
    if not main:
        return cand("상세도 등에만 적힘", ev)
    found = main
    plan = lambda f: bool(PLAN_RE.search(f.title or "")) and not NOT_PLAN.search(f.title or "")
    pl = [x for x in found if plan(x[1])]
    # 층 평면도가 있으면 그것만 층별로 더하고(확대·창호·코어·램프는 다시 그린 것), 배치도·주차계획도는 견주기만
    summary = [x for x in found if BIKE_CALC.search((x[2].text or "").strip()) or x in pl and _near(x, BIKE_SUMMARY)]
    floor = [x for x in pl if not BIKE_SITE.search(x[1].title or "") and x not in summary]
    base = [x for x in floor if not BIKE_REDRAW.search(x[1].title or "")] or floor
    sheets = defaultdict(list)
    if base:
        got, clash = _by_floor(base)
        n = sum(sum(v) for v in got.values())
        for x in found:
            if x not in floor:
                sheets[id(x[1])].append(x[0])
        differ = any(sum(v) != n and set(v) != {n} for v in sheets.values())     # 배치도·요약·개요는 장마다 같아야
        if clash or differ or _total_in_parts(base) or _other_floor(floor, base):
            return cand("도면 글의 대수가 서로 다름", ev)
    else:
        for x in found:
            sheets[id(x[1])].append(x[0])
        sums = {sum(v) for v in sheets.values()}
        if len(sums) != 1 or any(len(v) > len(set(v)) for v in sheets.values()) or _total_in_parts(found):
            return cand("도면 글의 대수가 서로 다름", ev)
        n = sums.pop()
    return [("자전거거치대", "자전거 거치대", f"{n}대", "EA", n, "", None,
             f"자료 추정 기준(근거: {r.get('근거')}) / 도면 글에 적힌 대수: {ev}")]


ADDED = re.compile(r"추\s*가")                 # 개정 안내 글('… R.D(건축공사) 추가 /날짜')
REDRAWN_WORD = re.compile(r"확\s*대|코\s*[어아]|부\s*분")
PIPE_KIND = (("선홈통", re.compile(r"선\s*홈\s*통")), ("상자홈통", re.compile(r"상\s*자\s*홈\s*통")))
PIPE_OTHER = re.compile(_HEAD + _PIPE + r"(?:(?:스\s*[테텐]\s*인?\s*[리레]\s*스|SST'?L)\s*)?(?:(?:우\s*수|처\s*마|물)\s*)?홈\s*통(?:\s*[Ø∅ΦφD]\s*\d{2,4})?\s*$", re.I)   # 선·상자가 안 적힌 홈통
REVISION = re.compile(r"\(\s*건\s*축\s*공\s*사\s*\)|/\s*\d{2,4}\s*\.\s*\d{1,2}")     # '추가' 가 개정 안내로 적힌 꼴
ZONE = re.compile(r"([A-Z]|\d{1,2}|[가나다라])구역|구역([A-Z]|\d{1,2}|[가나다라])(?![\d층])|코어[-_#]?([A-Z]|\d{1,2})(?![\d층F])|(?<![\dA-Z])([A-Z]|\d{1,2})코어")
NOTE_FILE = re.compile(r"일반\s*사항|범례")
EACH_NOTE = re.compile(r"(\d{1,4})\s*개소")


def _spot_key(f):
    """루프드레인 자리의 '같은 곳' 열쇠: 옥상과 그 위 지붕은 다른 곳, 확대·코어 평면도는 같은 이름의 평면도와 같은 곳."""
    base = REDRAWN_WORD.sub("", re.sub(r"\s", "", f.title or ""))
    k = _key(type("T", (), {"title": base})())
    return k + ("옥상",) if "옥상" in base else k


def _floor_roof_blowup(f):
    """층 번호가 있는 '옥상 확대' 제목."""
    t = re.sub(r"\s", "", f.title or "")
    return "옥상" in t and "확대" in t and bool(re.search(r"\d(?:층|F)", t))


def _zone(f):
    """제목의 구역·코어 번호(없으면 '')."""
    return "".join(x for m in ZONE.findall(re.sub(r"\s", "", f.title or "")) for x in m)


def _spot_keys(found):
    """도곽 id → 자리 열쇠. 같은 열쇠의 장이 모두 구역·코어 번호를 가진 부분 평면도이면 번호가 다른 장은 다른 곳.
    번호 없는 장(전체 평면도 등)이 하나라도 있으면 앞과 같이 한 곳(두 번 세지 않게)."""
    fs = {id(f): f for f, _ in found}
    keys = {i: _spot_key(f) for i, f in fs.items()}
    # 층 번호가 있는 '옥상 확대' 는 같은 층의 옥상 평면도가 있으면 그것과, 없으면 그 층 평면도와 같은 곳
    roof = {keys[i] for i, f in fs.items() if not _floor_roof_blowup(f)}
    keys = {i: k[:-1] if _floor_roof_blowup(fs[i]) and k not in roof else k for i, k in keys.items()}
    whole = {keys[i] for i, f in fs.items() if not _zone(f)}
    return {i: k if k in whole else k + ("구역 " + _zone(fs[i]),) for i, k in keys.items()}


def _drop_added(found):
    """한 장 안에서 개정 안내 꼴의 '추가' 글((건축공사)·날짜가 있는 것) 옆(두 글 가운데 큰 글 높이의 15배 안)에 같은 표시 글이 따로 있으면
    그 개정 글은 세지 않는다(한 자리에 개정 글 여럿 가능). 'R.D 추가' 만 적힌 글은 자리로 센다."""
    note = lambda t: bool(ADDED.search(t.text) and REVISION.search(t.text))
    size = lambda t: getattr(t, "size", 0) or 0
    return [(f, a) for f, a in found if not (note(a) and any(
        g is f and not note(b) and ((a.cx - b.cx) ** 2 + (a.cy - b.cy) ** 2) ** 0.5 <= 15 * max(size(a), size(b)) for g, b in found))]


def spot_rows(frames, r):
    out = []
    split, every = r.get("홈통_이름나눔", True), r.get("루프드레인_모든평면", True)
    once, said = r.get("루프드레인_겹침정리", True), r.get("글개소_비고", True)
    spots = []
    for name, rx, roof_only in SPOT:
        if name == "상자홈통" and split:
            spots += [(kind, rx, roof_only, only) for kind, only in PIPE_KIND]
            spots.append(("홈통(종류 안 적힘)", PIPE_OTHER, roof_only, None))
        else:
            spots.append((name, rx, roof_only, None))
    for name, rx, roof_only, only in spots:
        drain = name == "루프드레인"
        per = defaultdict(int)                  # (층, 도곽) → 글 수
        where = {}
        found = []
        for f, t, m in _texts(frames, re.compile(r"R\s*\.\s*D|ROOF|루\s*프|홈\s*통|반\s*사\s*경", re.I)):
            title = f.title or ""
            if not PLAN_RE.search(title) or NOT_PLAN.search(title) or not rx.search((t.text or "").strip()):
                continue
            if roof_only and not (drain and every) and not ROOF_RE.search(title):
                continue
            if drain and every and not ROOF_RE.search(title) and NOTE_FILE.search(getattr(f, "file", "") or ""):
                continue                        # 건축일반사항·범례 도면의 예시 그림은 자리가 아님
            if only and not only.search(t.text):
                continue
            found.append((f, t))
        if drain and once:
            found = _drop_added(found)
        keys = _spot_keys(found) if drain and once else {}
        for f, t in found:
            per[(keys[id(f)] if drain and once else _key(f), id(f))] += 1
            where[id(f)] = _name(f)
        if not per:
            continue
        best = {}                               # 층마다 글이 가장 많은 도곽 한 장
        for (k, fid), n in per.items():
            if n > best.get(k, (0, 0))[0]:
                best[k] = (n, fid)
        tot = sum(n for n, _ in best.values())
        out.append((name, f"{name} 후보 (도면 글 자리 수, 수량 비움)", "", "EA", None, "", None,
                    f"평면도의 글 자리 {tot}곳(층마다 가장 많은 도곽 한 장): " + "; ".join(f"{where[fid]} {n}곳" for n, fid in best.values())[:500]
                    + (" / 층마다 같은 관이 다시 적힌 것일 수 있음" if name == "선홈통" else "")
                    + (_said_each(found) if said and name == "반사경" else "")
                    + f" → 도면 확인. 수량·합계에 넣지 않음({r.get('근거')})"))
    return out


def _said_each(found):
    """표시 글에 적힌 개소(수량 칸에는 넣지 않고 비고에만)."""
    got = dict.fromkeys(f"{m.group(1)}개소" for _, t in found for m in [EACH_NOTE.search(t.text or "")] if m)
    return f" / 도면 글: {', '.join(got)}" if got else ""


def rows(frames, rules):
    out, errs = [], []
    for key, fn in (("청소용고리", hook_rows), ("자전거거치대", bike_rows), ("지붕자리후보", spot_rows)):
        r = _conf(rules, key)
        if r is None:
            continue
        try:
            out += fn(frames, r)
        except Exception as ex:
            errs.append(f"{key}: {ex}")
    return out, errs
