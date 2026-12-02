"""금속 ④⑤ 근거 줄 (2026-11-30): 사다리·우편함·배연창·난간이 도면 어디에 어떻게 적혀 있는지 모은다. 수량·단위는 내지 않는다.

사용자 답 대기(질문모음 41~56). 조사 `docs/조사_배연창_사다리_우편함_2026-11-30.md`, `docs/조사_난간_2026-11-30.md`,
검토 `docs/검토_2026-11-30_배연창등_난간.md`(A~E). 선례는 방충망 1단계(screen.py).

엑셀 시트 '금속_근거' 한 장(항목마다 시트를 만들지 않는다). 열:
  항목 | 근거 종류 | 파일 | 도곽 | 층·동 | 위치·지시 끝 | 부호 | 원문 | 상태 | 관측값 | 관측 단위
  - 관측값·관측 단위는 도면에서 본 것을 그대로 적은 것이다(지시 자리, 개소, 세대, mm(높이), 창틀, 짝, 블록 삽입 …).
    서로 더하지 않고 금속 합계와 잇지 않는다. 상세 제목·일반 주기·상세도 개소·평면 자리는 각각 따로 둔다.
  - 상태: '지시 자리 후보' / '같은 자리일 수 있음' / '상세 제목(개소 아님)' / '일반 주기(개소 아님)' / '도면 명시값' /
    '근거는 있으나 귀속 미확정' / '표기 미발견' / '판독 못 함' …
금속물량 시트에는 항목마다 줄 하나(수량·단위 비움, 근거 요약).
"""
import os
import re
from collections import defaultdict

from .dxf_metal import overlap_key

# ---------------------------------------------------------------- 공통 ----

ITEM_LADDER = "사다리"
ITEM_EVAC = "피난사다리"
ITEM_MAIL = "우편함"
ITEM_PARCEL = "택배함"

LADDER_RE = re.compile(r"사\s*다\s*리|LADDER", re.I)
LADDER_EXCL = re.compile(r"사\s*다\s*리\s*꼴")
EVAC_RE = re.compile(r"피\s*난\s*사\s*다\s*리")
ELEV_RE = re.compile(r"ELEV|E\s*/\s*V|승\s*강\s*기|엘\s*리\s*베\s*이\s*터|핏\s*트", re.I)
MAIL_RE = re.compile(r"우\s*편\s*함|우\s*편\s*물\s*수\s*취\s*함|MAIL\s*-?\s*BOX|POST\s*BOX", re.I)
MAIL_SPLIT_A = re.compile(r"^\s*우\s*편\s*물\s*$")
MAIL_SPLIT_B = re.compile(r"^\s*수\s*취\s*함")
PARCEL_RE = re.compile(r"택\s*배\s*(보\s*관\s*)?함|무\s*인\s*택\s*배", re.I)

NOTE_RE = re.compile(r"(할\s*것|하여야|한다|하며|바람|않는다|있다|참조할|설치할|경우|\.$)")
LEGAL_TITLE = re.compile(r"계획도|구획도|구적도|산출|조경|배치도|오\s*수|우\s*수|범죄|장애인|소방|피난\s*계획|면적|일조|주차대수|구조|배관|설비|전기|기계|위생|공조")
DETAIL_TITLE = re.compile(r"상세")
SECTION_TITLE = re.compile(r"단면")
ELEV_TITLE = re.compile(r"입면|측\s*면\s*도|정\s*면\s*도|배\s*면\s*도")
PLAN_TITLE = re.compile(r"평면")
TITLE_LIKE = re.compile(r"상세|입면도|단면도|평면도|시방서")

K_PLAN = "평면 지시 글"
K_PLAN_X = "확대평면 지시 글"
K_SECTION = "단면 지시 글"
K_ELEV = "입면 지시 글"
K_DETAIL_T = "상세 제목"
K_DETAIL = "상세도 글"
K_DETAIL_V = "상세도 명시값"
K_NOTE = "일반 주기"
K_SCHED = "일람표 글"
K_LEGAL = "참고 도면 글(법규·계획도·구조·설비)"
K_OTHER = "기타 도면 글"
K_NF = "미발견"

ST_SPOT = "지시 자리 후보"
ST_MAYBE = "같은 자리일 수 있음"
ST_TITLE = "상세 제목(개소 아님)"
ST_NOTE = "일반 주기(개소 아님)"
ST_VAL = "도면 명시값"
ST_REF = "참고(개소로 세지 않음)"
ST_UNASSIGNED = "근거는 있으나 귀속 미확정"
ST_NF = "표기 미발견"
ST_FAIL = "판독 못 함"

COLS = ["항목", "근거 종류", "파일", "도곽", "층·동", "위치·지시 끝", "부호", "원문", "상태", "관측값", "관측 단위"]

LAST = {}


def _norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def _file_of(f):
    return getattr(f, "file", "") or os.path.basename(getattr(f, "source", "") or "")


def _frame_name(f):
    if f is None:
        return "(도곽 밖)"
    return f"{getattr(f, 'index', '?')} {(getattr(f, 'title', '') or '(제목 없음)').strip()}"


def _pos(f, x, y):
    try:
        x0, y0, x1, y1 = f.bounds
        return (f"x={x:,.0f}, y={-y:,.0f} (도곽 왼쪽에서 {(x - x0) / max(x1 - x0, 1e-9) * 100:.0f}%, "
                f"위에서 {(y - y0) / max(y1 - y0, 1e-9) * 100:.0f}%)")
    except Exception:
        return f"x={x:,.0f}, y={-y:,.0f}"


def _in(b, x, y):
    return b[0] <= x <= b[2] and b[1] <= y <= b[3]


def _floor_of_title(title):
    """제목 글 → (동, 층 튜플) 또는 None. 지붕·옥탑지붕·옥탑층은 floors_from_title 에서 모두 RF 가 되므로 제목 낱말로 가른다."""
    from ..tags import floors_from_title
    t = re.sub(r"\s", "", title or "")
    fl = tuple(floors_from_title(title or ""))
    if fl == ("RF",):
        fl = ("옥탑지붕",) if re.search(r"옥탑지붕|옥탑층?지붕", t) else ("옥탑",) if "옥탑" in t else ("지붕",) if "지붕" in t else fl
    if not fl and re.search(r"PIT|피트", t, re.I):
        fl = ("PIT",)
    elif fl and fl != ("RF",) and "지붕" in t and not re.search(r"옥탑|^지붕", t):
        fl = tuple(f"{x} 지붕" for x in fl)            # '지상9층 지붕 평면도' 는 9층 평면과 다른 장
    if not fl:
        return None
    try:
        from ..buildings import building_of
        b = building_of(title or "")
    except Exception:
        b = None
    return (b, fl)


_SUBS = {}


def _subtitles(f):
    """도곽 안 층 이름이 든 평면 소제목 글 [(글, 층 열쇠)] (한 도곽에 여러 층 평면이 있는 장: M현장 계단평면도, K현장 지하2층/지상1층)"""
    if id(f) not in _SUBS:
        out = []
        for t in getattr(f, "texts", []) or []:
            s = _norm(t.text)
            if len(s) <= 30 and re.search(r"평면|부호도|안내도", s):
                k = _floor_of_title(s)
                if k:
                    out.append((t, k))
        if out:
            big = max(t.size or 0 for t, _ in out)
            out = [(t, k) for t, k in out if (t.size or 0) >= 0.5 * big]
        _SUBS[id(f)] = (f, out)
    return _SUBS[id(f)][1]


def _floor_key(f, x=None, y=None):
    """글 자리의 층 열쇠 (동, 층 튜플). 도곽 안에 층이 다른 소제목이 둘 이상이면 글에서 가장 가까운 소제목, 아니면 도곽 제목."""
    subs = _subtitles(f)
    if x is not None and len({k for _, k in subs}) >= 2:
        t, k = min(subs, key=lambda tk: (tk[0].cx - x) ** 2 + (tk[0].cy - y) ** 2)
        return k
    k = _floor_of_title(getattr(f, "title", "") or "")
    if k is None and len({k for _, k in subs}) == 1:
        k = subs[0][1]
    return k


def _floor_txt(f, x=None, y=None):
    k = _floor_key(f, x, y)
    if not k:
        return ""
    b, fl = k
    s = ",".join(fl) if len(fl) <= 3 else f"{fl[0]}~{fl[-1]}({len(fl)}개 층)"
    subs = _subtitles(f)
    via = " (가장 가까운 소제목 기준)" if x is not None and len({kk for _, kk in subs}) >= 2 else ""
    return (f"{b} " if b else "") + s + via


def _frame_kind(f, sched_ids):
    t = re.sub(r"\s", "", getattr(f, "title", "") or "")
    if id(f) in sched_ids:
        return "schedule"
    if LEGAL_TITLE.search(t):
        return "legal"
    if DETAIL_TITLE.search(t):
        return "detail"
    if SECTION_TITLE.search(t) and not PLAN_TITLE.search(t):
        return "section"
    if ELEV_TITLE.search(t) and not PLAN_TITLE.search(t):
        return "elev"
    if PLAN_TITLE.search(t) or re.search(r"부호도|안내도", t):
        return "planx" if "확대" in t else "plan"
    return "other"


def owner_map(frames):
    """글 개체 id → 그 글을 담은 도곽 중 가장 작은 도곽 (도곽이 포개져 한 글 개체가 두 도곽에 들어온 경우를 한 번만 보려고:
    E현장 도곽 1 '대지 종, 횡 단면도' 범위가 평면도·일람표 도곽을 덮는다). 같은 원본 개체인지는 개체 id 로 본다."""
    own = {}
    for f in frames:
        try:
            x0, y0, x1, y1 = f.bounds
            a = (x1 - x0) * (y1 - y0)
        except Exception:
            a = float("inf")
        for t in getattr(f, "texts", []) or []:
            k = id(t)
            if k not in own or a < own[k][1]:
                own[k] = (f, a)
    return {k: v[0] for k, v in own.items()}


def _is_note(text):
    s = _norm(text)
    return len(s) >= 22 or bool(NOTE_RE.search(s))


def _ml_frames(frames):
    """dxf_source.MLEADERS_ALL(같은 글·같은 자리 묶기 전 원목록) → [(도곽 또는 None, 첫 도곽, 항목)].
    같은 개체가 두 번 모인 것(글·자리·화살 끝이 모두 같음)만 하나로 둔다. 글이 같아도 화살 끝이 다르면 따로 남긴다."""
    from .. import dxf_source as ds
    by_src = defaultdict(list)
    for f in frames:
        by_src[getattr(f, "source", None)].append(f)
    out = []
    for src, fs in by_src.items():
        lst = ds.MLEADERS_ALL.get(src)
        if lst is None:
            lst = ds.MLEADERS.get(src, []) or []
        seen = set()
        for m in lst:
            k = (m["text"], round(m["x"], 2), round(m["y"], 2), tuple((round(a, 1), round(b, 1)) for a, b in m.get("ends") or []))
            if k in seen:
                continue
            seen.add(k)
            cand = [f for f in fs if getattr(f, "bounds", None) and _in(f.bounds, m["x"], m["y"])]
            f = min(cand, key=lambda f: (f.bounds[2] - f.bounds[0]) * (f.bounds[3] - f.bounds[1])) if cand else None
            out.append((f, fs[0], m))
    return out


def _scope(frames, plan_counts=None, skipped_files=None, what="글"):
    from .. import dxf_source as ds
    srcs = []
    for f in frames:
        s = getattr(f, "source", None)
        if s and s not in srcs:
            srcs.append(s)
    x_miss, ml_fail = [], []
    for s in srcs:
        info = ds.SCREEN_INFO.get(s) or {}
        fn = os.path.basename(s)
        for x in info.get("xref_missing", []):
            x_miss.append(f"{fn}: {x}")
        if info.get("ml_fail"):
            ml_fail.append(fn)
    unread = list(getattr(plan_counts, "unread_files", None) or []) if plan_counts is not None else []
    out = [f"읽은 범위: DXF {len(srcs)}개 파일, 도곽 {len(frames)}장의 모델공간 {what}(블록·외부참조 안 포함)과 MULTILEADER 글. 종이공간·도곽 밖 글은 보지 않음"]
    if unread:
        out.append(f"읽지 못한 파일 {len(unread)}개: " + ", ".join(unread[:8]))
    if skipped_files:
        out.append(f"이름으로 뺀 파일 {len(skipped_files)}개(구조·설비 등): " + ", ".join(list(skipped_files)[:8]) + (" …" if len(skipped_files) > 8 else ""))
    if x_miss:
        out.append(f"찾지 못한 외부참조 {len(x_miss)}개: " + ", ".join(x_miss[:6]) + (" …" if len(x_miss) > 6 else ""))
    if ml_fail:
        out.append("MULTILEADER 일부 읽기 실패: " + ", ".join(ml_fail[:6]))
    return " / ".join(out)


def _row(item, kind, f, x, y, text, status, val=None, unit="", code="", ends=None, extra=""):
    extra = (extra or "").strip().lstrip(";").strip()
    loc = _pos(f, x, y) if f is not None else f"x={x:,.0f}, y={-y:,.0f}"
    if ends:
        loc += " / 지시 끝 " + ", ".join(f"x={a:,.0f}, y={-b:,.0f}" for a, b in ends[:4]) + (f" 외 {len(ends) - 4}" if len(ends) > 4 else "")
    return {"항목": item, "근거 종류": kind, "파일": _file_of(f) if f is not None else "", "도곽": _frame_name(f),
            "층·동": _floor_txt(f, x, y) if f is not None else "", "위치·지시 끝": loc, "부호": code, "원문": _norm(text),
            "상태": status + (f" — {extra}" if extra else ""), "관측값": val, "관측 단위": unit, "_f": f, "_x": x, "_y": y}


# ---------------------------------------------------------------- ② 사다리·우편함 ----

def _ladder_sub(text, f):
    if EVAC_RE.search(text):
        return ITEM_EVAC
    ctx = f"{text} {getattr(f, 'title', '') or ''} {_file_of(f)}"
    return "승강기 PIT 사다리" if ELEV_RE.search(ctx) else "점검 사다리"


def _match_item(text):
    """글 → (항목, 세부 종류) 또는 None"""
    s = text or ""
    if EVAC_RE.search(s):
        return ITEM_EVAC, ITEM_EVAC
    if LADDER_RE.search(s) and not LADDER_EXCL.search(s):
        return ITEM_LADDER, None
    if MAIL_RE.search(s):
        return ITEM_MAIL, "우편함"
    if PARCEL_RE.search(s):
        return ITEM_PARCEL, "택배함"
    return None


def _mail_split(f):
    """'우편물' + 바로 아래(또는 오른쪽) '수취함' 으로 나뉘어 쓰인 글 → [(앞 글, 뒤 글)]"""
    a = [t for t in f.texts if MAIL_SPLIT_A.match(t.text or "")]
    if not a:
        return []
    b = [t for t in f.texts if MAIL_SPLIT_B.match(t.text or "")]
    out = []
    for t in a:
        h = max(t.size or (t.y1 - t.y0), 1e-9)
        best = None
        for u in b:
            below = abs(u.cx - t.cx) <= 3 * h and 0 < u.cy - t.cy <= 3 * h
            right = abs(u.cy - t.cy) <= 0.6 * h and 0 < u.x0 - t.x1 <= 2 * h
            if below or right:
                d = abs(u.cx - t.cx) + abs(u.cy - t.cy)
                if best is None or d < best[0]:
                    best = (d, u)
        if best:
            out.append((t, best[1]))
    return out


def _detail_values(f, item, hits):
    """상세도 안에서 이 항목 상세에 딸린 명시값(개소·SIZE(H)·세대수). 귀속: 값 글에서 가장 가까운 '제목 같은 글'(상세·입면도·단면도·
    평면도·시방서가 든 짧은 글)이 이 항목의 글일 때만. 반환 [(값 글, 원문, 관측값, 단위, 출처 제목)]"""
    titles = [t for t in f.texts if TITLE_LIKE.search(t.text or "") and len(_norm(t.text)) <= 30]
    if not titles:
        return []
    mine = {id(t) for t in hits}

    def owner(v):
        t = min(titles, key=lambda t: (t.cx - v.cx) ** 2 + (t.cy - v.cy) ** 2)
        return t if id(t) in mine or (_match_item(t.text) or (None,))[0] == item else None
    out = []
    for v in f.texts:
        s = _norm(v.text)
        m = re.fullmatch(r"(\d+)\s*개\s*소", s)
        if m:
            o = owner(v)
            if o is not None:
                out.append((v, s, int(m.group(1)), "개소", _norm(o.text)))
            continue
        m = re.search(r"세\s*대\s*수\s*[:：]?\s*(\d+)\s*세\s*대", s)
        if m:
            o = owner(v)
            if o is not None:
                out.append((v, s, int(m.group(1)), "세대", _norm(o.text)))
            continue
        if re.fullmatch(r"SIZE\s*\(\s*H\s*\)", s, re.I):
            h = max(v.size or 1, 1e-9)
            below = [u for u in f.texts if abs(u.cx - v.cx) <= 2 * h and 0 < u.cy - v.cy <= 3 * h and re.fullmatch(r"[\d,]{3,6}", _norm(u.text))]
            if below:
                u = min(below, key=lambda u: u.cy - v.cy)
                o = owner(v)
                if o is not None:
                    out.append((v, f"{s} {_norm(u.text)}", int(_norm(u.text).replace(",", "")), "mm(높이)", _norm(o.text)))
    return out


def ladder_mail_evidence(frames, kinds, plan_counts=None, skipped_files=None):
    """사다리·피난사다리·우편함·택배함 근거 줄. 반환 (rows, summary{항목: 글})."""
    sched_ids = {id(f) for f in (kinds.get("schedule") or [])}
    old_files = set(kinds.get("old_revision") or [])
    hits = []           # dict(item, sub, f, t(글 또는 None), x, y, text, raw, ends, ml)
    own = owner_map(frames)
    for f in frames:
        ts = [t for t in (getattr(f, "texts", []) or []) if own.get(id(t)) is f]
        split = _mail_split(f)
        split_b = {id(b) for _, b in split}
        groups = defaultdict(list)
        for t in ts:
            mi = _match_item(t.text)
            if mi is None or id(t) in split_b:
                continue
            groups[overlap_key(t)].append(t)
        for a, b in split:
            groups[("_split", id(a))].append(a)
        for k, lst in groups.items():
            t = lst[0]
            if k[0] == "_split":
                b = next(bb for aa, bb in split if aa is t)
                text, item, sub = f"{_norm(t.text)} {_norm(b.text)}", ITEM_MAIL, "우편함"
                note = "두 글자('우편물' + '수취함')로 나뉘어 쓰임"
            else:
                item, sub = _match_item(t.text)
                text, note = t.text, ""
            if item == ITEM_LADDER:
                sub = _ladder_sub(text, f)
            hits.append(dict(item=item, sub=sub, f=f, t=t, x=t.cx, y=t.cy, text=text, raw=len(lst), ends=None, ml=False, note=note))
    for f, f0, m in _ml_frames(frames):
        mi = _match_item(m["text"])
        if mi is None:
            continue
        item, sub = mi
        if item == ITEM_LADDER:
            sub = _ladder_sub(m["text"], f or f0)
        hits.append(dict(item=item, sub=sub, f=f, f0=f0, t=None, x=m["x"], y=m["y"], text=m["text"], raw=1,
                         ends=m.get("ends") or [], ml=True, note=""))

    rows = []
    # 평면 지시 글: 층별로 묶어 '같은 층 다른 도곽' 을 표시한다 (좌표·축선 대응은 확인하지 않으므로 합치지 않는다)
    spot_kinds = {"plan": K_PLAN, "planx": K_PLAN_X, "section": K_SECTION, "elev": K_ELEV}
    per_floor = defaultdict(lambda: defaultdict(int))     # (항목, 세부, 층 열쇠) → {도곽 id: 수}
    for h in hits:
        f = h["f"]
        if f is None:
            continue
        fk = _frame_kind(f, sched_ids)
        h["fk"] = fk
        if fk in ("plan", "planx") and not _is_note(h["text"]):
            k = _floor_key(f, h["x"], h["y"])
            if k:
                per_floor[(h["item"], h["sub"], k)][id(f)] += 1
    for h in hits:
        f = h["f"]
        item, sub, text = h["item"], h["sub"], h["text"]
        lab = item if item == sub or sub is None else f"{item}({sub})"
        tag = " (MULTILEADER)" if h["ml"] else ""
        ex = []
        if h["raw"] > 1:
            ex.append(f"같은 자리에 같은 글 {h['raw']}번 겹쳐 쓰임 → 1로 셈")
        if h["note"]:
            ex.append(h["note"])
        if getattr(f, "file", "") in old_files:
            ex.append("일람표 개정본 중복으로 쓰지 않은 파일")
        if f is None:
            rows.append(_row(lab, K_OTHER + tag + "(도곽 밖)", None, h["x"], h["y"], text, ST_REF, ends=h["ends"]))
            continue
        fk = h["fk"]
        if fk == "schedule":
            rows.append(_row(lab, K_SCHED + tag, f, h["x"], h["y"], text, ST_REF, ends=h["ends"], extra="; ".join(ex)))
            continue
        if _is_note(text):
            rows.append(_row(lab, K_NOTE + tag, f, h["x"], h["y"], text, ST_NOTE, ends=h["ends"], extra="; ".join(ex)))
            continue
        if fk == "legal":
            rows.append(_row(lab, K_LEGAL + tag, f, h["x"], h["y"], text, ST_REF, ends=h["ends"],
                             extra="; ".join(ex + ["법규·계획도·구조·설비 도면에 되풀이된 그림 — 개소로 세지 않음"])))
            continue
        if fk == "detail" or (TITLE_LIKE.search(text) and DETAIL_TITLE.search(text)):
            is_title = bool(DETAIL_TITLE.search(text)) or (h["t"] is not None and h["t"].size >= max((t.size for t in f.texts if TITLE_LIKE.search(t.text or "")), default=0) * 0.8)
            rows.append(_row(lab, (K_DETAIL_T if is_title else K_DETAIL) + tag, f, h["x"], h["y"], text,
                             ST_TITLE if is_title else ST_REF, ends=h["ends"], extra="; ".join(ex)))
            continue
        if fk in spot_kinds:
            st = ST_SPOT
            if fk in ("plan", "planx"):
                k = _floor_key(f, h["x"], h["y"])
                if not k:
                    ex.append("도곽 제목에서 층을 못 읽음")
                else:
                    others = [i for i in per_floor[(item, sub, k)] if i != id(f)]
                    if others:
                        st = ST_MAYBE
                        names = [_frame_name(g) for g in frames if id(g) in others][:4]
                        ex.append("같은 층 다른 도곽에도 같은 종류 글: " + ", ".join(names) + " (축선·기호 대응은 확인 안 함, 더하지 않음)")
            rows.append(_row(lab, spot_kinds[fk] + tag, f, h["x"], h["y"], text, st, val=1, unit="지시 자리", ends=h["ends"], extra="; ".join(ex)))
            continue
        rows.append(_row(lab, K_OTHER + tag, f, h["x"], h["y"], text, ST_REF, ends=h["ends"], extra="; ".join(ex)))
    # 상세도 명시값 (개소·SIZE(H)·세대수): 이 항목 글이 있는 상세도 도곽에서만
    by_f = defaultdict(list)
    for h in hits:
        if h["f"] is not None and h["t"] is not None and h.get("fk") == "detail":
            by_f[(id(h["f"]), h["item"])].append(h)
    for (fid, item), hs in by_f.items():
        f = hs[0]["f"]
        for v, s, val, unit, src in _detail_values(f, item, [h["t"] for h in hs]):
            sub = next((h["sub"] for h in hs if _norm(h["text"]) == src), hs[0]["sub"])
            lab = item if item == sub or sub is None else f"{item}({sub})"
            rows.append(_row(lab, K_DETAIL_V, f, v.cx, v.cy, s, ST_VAL, val=val, unit=unit,
                             extra=f"가장 가까운 상세 제목 '{src}' 에 딸린 값으로 봄(표·그림 칸 귀속은 사람이 확인)"))
    # 요약
    scope = _scope(frames, plan_counts, skipped_files)
    summary = {}
    for item in (ITEM_LADDER, ITEM_EVAC, ITEM_MAIL, ITEM_PARCEL):
        rs = [r for r in rows if r["항목"].split("(")[0] == item]
        if not rs:
            if item in (ITEM_LADDER, ITEM_MAIL):
                rows.append({"항목": item, "근거 종류": K_NF, "파일": "-", "도곽": "-", "층·동": "", "위치·지시 끝": "-", "부호": "",
                             "원문": f"읽은 도면 범위에서 {item} 표기 미발견", "상태": ST_NF + " — " + scope, "관측값": None, "관측 단위": ""})
                summary[item] = f"읽은 도면 범위에서 {item} 표기 미발견 ({scope})"
            continue
        summary[item] = _summ(rs)
    LAST["ladder_mail"] = rows
    return rows, summary


def _summ(rs):
    """항목 하나의 근거 줄 → 금속물량 근거 칸 요약(서로 더하지 않음)."""
    parts = []
    subs = sorted({r["항목"] for r in rs})
    for lab in subs:
        g = [r for r in rs if r["항목"] == lab]
        spots = [r for r in g if r["상태"].startswith((ST_SPOT, ST_MAYBE))]
        p = []
        if spots:
            plan = [r for r in spots if r["근거 종류"].startswith((K_PLAN, K_PLAN_X))]
            sec = [r for r in spots if r["근거 종류"].startswith((K_SECTION, K_ELEV))]
            if plan:
                # 층별: 같은 층의 다른 도곽은 같은 자리일 수 있으므로 적게 보면 층마다 가장 많은 도곽의 수, 많게 보면 도곽별 합
                byk = defaultdict(lambda: defaultdict(int))
                for r in plan:
                    k = _floor_key(r["_f"], r["_x"], r["_y"]) or ("?", id(r["_f"]))
                    byk[k][id(r["_f"])] += 1
                lo = sum(max(d.values()) for d in byk.values())
                hi = sum(sum(d.values()) for d in byk.values())
                p.append(f"평면 지시 자리 후보 {lo}곳" + (f"(같은 층 다른 도곽을 따로 보면 {hi}곳)" if hi != lo else ""))
            if sec:
                p.append(f"단면·입면 지시 글 {len(sec)}곳(평면 자리와 같은 것일 수 있어 더하지 않음)")
        vals = [r for r in g if r["상태"].startswith(ST_VAL)]
        if vals:
            p.append("상세도 명시 " + ", ".join(f"'{r['원문']}'" for r in vals[:4]))
        for st, nm in ((ST_TITLE, "상세 제목"), (ST_NOTE, "일반 주기")):
            n = sum(1 for r in g if r["상태"].startswith(st))
            if n:
                p.append(f"{nm} {n}")
        n = sum(1 for r in g if r["상태"].startswith(ST_REF))
        if n:
            p.append(f"참고 글 {n}(일람표·법규·계획도 등)")
        parts.append(f"{lab}: " + ", ".join(p))
    return " / ".join(parts) + " → 금속_근거 시트 (수량·단위는 세는 방법 확인 뒤)"


def metal_rows(summary, items_order=(ITEM_LADDER, ITEM_EVAC, ITEM_MAIL, ITEM_PARCEL)):
    """금속물량 시트 줄 (구분, 항목, 규격, 단위, 값, 견적 품목, 견적 수량, 근거). 수량·단위는 비운다."""
    out = []
    for item in items_order:
        if item in summary:
            out.append(("금속 근거", item, "", None, None, "", None, summary[item]))
    return out


def sheet_rows(rows):
    return [{k: r.get(k) for k in COLS} for r in rows]


# ---------------------------------------------------------------- ③ 배연창 ----

ITEM_SMOKE = "배연창"
SMOKE_RE = re.compile(r"배\s*연\s*창")
SMOKE_ANY = re.compile(r"배\s*연")
FLOOR_NOTE_RE = re.compile(r"배\s*연\s*창?\s*해\s*당\s*층\s*[:：]?\s*(.*)")
BAE_ONLY = re.compile(r"^\s*배\s*$")
LEGEND_RE = re.compile(r"(?:^|[\s.\d)])배\s*[:=：]\s*배\s*연\s*창")
NEG_SMOKE = re.compile(r"불\s*필\s*요|제\s*외|해당\s*없음|미\s*설\s*치")
AREA_TITLE = re.compile(r"배\s*연|면\s*적\s*산\s*출|산출\s*근거")


def _legend_pairs(f):
    """도곽 안 범례: 한 글 '배 : 배연창' / '배 = 배연창', 또는 '배' 바로 오른쪽(같은 줄)에 '배연창' 이 있는 짝.
    반환 (범례 글 목록, 범례에 쓰인 글 id 집합)"""
    leg, used = [], set()
    ts = list(getattr(f, "texts", []) or [])
    for t in ts:
        if LEGEND_RE.search(" " + (t.text or "")):
            leg.append(t)
            used.add(id(t))
    bae = [t for t in ts if BAE_ONLY.match(t.text or "")]
    smk = [t for t in ts if re.match(r"\s*[=:：]?\s*배\s*연\s*창", t.text or "")]
    for b in bae:
        h = max(b.size or 1, 1e-9)
        for s in smk:
            if abs(s.cy - b.cy) <= 0.5 * h and 0 < s.x0 - b.x1 <= 10 * h:
                leg.append(b)
                used.update((id(b), id(s)))
                break
    return leg, used


def _legend_partial(f, leg_used):
    """범례 줄 ': 배연창 (…)' 은 있는데 왼쪽 기호 글자('배')를 글로 읽지 못한 것 (R현장NOTE 10: '10.' 과 ': 배연창' 사이 기호가 글이 아님)."""
    return [t for t in getattr(f, "texts", []) or [] if id(t) not in leg_used and re.match(r"\s*[=:：]\s*배\s*연\s*창", t.text or "")]


def _sched_owner(items_on, x, y):
    """일람표 장의 글 자리 → (부호, 근거): 그 부호 그림 칸(region) 안이면 그 부호."""
    inside = [it for it in items_on if getattr(it, "region", None) and _in(it.region, x, y)]
    if len(inside) == 1:
        return inside[0], "그림 칸 안"
    if len(inside) > 1:
        it = min(inside, key=lambda it: (it.region[2] - it.region[0]) * (it.region[3] - it.region[1]))
        return it, "그림 칸 안(겹친 칸 중 가장 작은 칸)"
    return None, ""


def _note_owner(items_on, t):
    """'*배연창 해당층 : …' 처럼 칸 위에 적힌 주기 → 같은 세로 칸(그림 칸 가로 범위 안)에서 글 바로 아래 부호."""
    h = max(t.size or 1, 1e-9)
    near = [it for it in items_on if getattr(it, "region", None) and getattr(it, "tag_box", None)
            and it.region[0] - h <= t.cx <= it.region[2] + h and 0 <= it.tag_box[1] - t.cy <= 4 * h]
    if near:
        # 부호 글자 바로 위(글자 높이 4배 안)에 적힌 주기는 그 부호 것 — 위 칸 그림 범위(region)가 아래 칸 부호 바로 위까지 내려와 있어도
        # (R현장창호일람표-4: '*배연창 해당층' 주기가 AW-45 그림 범위 아래 끝, AW-52 부호 바로 위)
        return min(near, key=lambda it: it.tag_box[1] - t.cy), "칸 위 주기(부호 바로 위)"
    own, why = _sched_owner(items_on, t.cx, t.cy)
    if own is not None:
        return own, why
    cand = [it for it in items_on if getattr(it, "region", None) and getattr(it, "tag_box", None)
            and it.region[0] - h <= t.cx <= it.region[2] + h and it.tag_box[1] >= t.cy]
    if not cand:
        return None, ""
    it = min(cand, key=lambda it: it.tag_box[1] - t.cy)
    if it.tag_box[1] - t.cy > 12 * h:
        return None, ""
    return it, "칸 위 주기(같은 세로 칸에서 바로 아래 부호)"


def _parse_floor_list(s):
    """'3F, 5F, …, 17F' / '2F~17F' / '2층~17층' → 층 집합('…' 은 앞 두 층의 간격으로 채운다). 못 읽으면 None"""
    s = (s or "").replace("…", "...").replace("ㆍ", ",")
    nums = [int(m) for m in re.findall(r"(\d{1,2})\s*(?:F|층)", s, re.I)]
    if not nums:
        return None
    out = set(nums)
    for a, b in re.findall(r"(\d{1,2})\s*(?:F|층)?\s*[~\-]\s*(\d{1,2})\s*(?:F|층)", s, re.I):
        out.update(range(int(a), int(b) + 1))
    if "..." in s and len(nums) >= 3 and nums[1] > nums[0]:
        out.update(range(nums[0], nums[-1] + 1, nums[1] - nums[0]))
    return {f"{n}F" for n in out}


def _tag_points(plan_counts):
    """평면도 태그 자리 {도곽 id: [(부호, 태그 열쇠, x, y)]} (plan_counts.positions 의 상대 좌표를 도곽 좌표로)."""
    pf = {}
    for f, fl, _ in getattr(plan_counts, "plan_frames", []) or []:
        pf.setdefault(getattr(f, "index", None), []).append(f)
    out = defaultdict(list)
    for code, lst in (getattr(plan_counts, "positions", None) or {}).items():
        for i, p in enumerate(lst):
            try:
                fi, rx, ry = p[0], float(p[1]), float(p[2])
            except Exception:
                continue
            for f in pf.get(fi, []):
                x0, y0, x1, y1 = f.bounds
                out[id(f)].append((code, (fi, i), x0 + rx * (x1 - x0), y0 + ry * (y1 - y0)))
    return out


def smoke_evidence(frames, kinds, items, plan_counts=None, skipped_files=None):
    """배연창 근거 줄. 반환 (rows, summary 글). 창호 수량·금속 합계는 바꾸지 않는다(읽기만).
    (가) 일람표 칸(그림 칸 안, 또는 일람표 읽기가 그 부호 사양으로 읽은 글)에 '배연창' 글이 있는 부호
    (나) 단독 글자 '배': 같은 일람표 장에 '배 : 배연창' 범례가 있고, 그 부호 그림 칸 안에 있을 때만(제외 문구가 같은 칸에 있으면 미확정)
    별도 줄: 해당 부호 전체 창호 수(창호 결과), '*배연창 해당층' 원문과 창호 결과 층 비교, 그림의 '배' 짝 수, 평면 대조.
    평면 대조: 창호 집계에 쓴 층별 평면도의 '배연창' 글, 또는 같은 도곽에 범례가 있을 때의 단독 '배' 를 가장 가까운 창호 태그에 붙인다
    (8×글자 높이 안, 둘째로 가까운 다른 부호가 1.5배 넘게 멀 때만). 태그 수 × 그 도곽 층수가 창호 수와 같으면 '평면 기호로 대조된 창'."""
    import math
    rows = []
    sched = list(kinds.get("schedule") or [])
    sched_ids = {id(f) for f in sched}
    by_sheet = defaultdict(list)
    for it in items:
        sh = getattr(it, "region_sheet", None)
        if sh is not None:
            by_sheet[id(sh)].append(it)
    codes = {}

    def C(it):
        return codes.setdefault(it.code, {"it": it, "texts": [], "bae": [], "bae_unk": [], "floor": [], "why": set(), "frame": it.region_sheet})
    for f in sched:
        on = by_sheet.get(id(f), [])
        leg, leg_used = _legend_pairs(f)
        part = [] if leg else _legend_partial(f, leg_used)
        for t in part:
            leg_used.add(id(t))
            rows.append(_row(ITEM_SMOKE, "일람표 범례(기호 판독 못 함)", f, t.cx, t.cy, _norm(t.text),
                             ST_FAIL + " — 범례 줄은 있으나 왼쪽 기호 글자를 글로 읽지 못함(단독 '배' 를 이 범례로 확정하지 않음)"))
        uniq = {}
        for t in f.texts:
            if SMOKE_ANY.search(t.text or "") or BAE_ONLY.match(t.text or ""):
                uniq.setdefault(overlap_key(t), t)
        for t in uniq.values():
            s = _norm(t.text)
            if any(t is q for q in part):
                continue
            if id(t) in leg_used:
                rows.append(_row(ITEM_SMOKE, "일람표 범례", f, t.cx, t.cy, s, "범례(이 장의 단독 글자 '배' 를 배연창으로 읽는 근거)"))
                continue
            m = FLOOR_NOTE_RE.search(s)
            if m:
                it, why = _note_owner(on, t)
                if it is None:
                    rows.append(_row(ITEM_SMOKE, "일람표 해당층 주기", f, t.cx, t.cy, s, ST_UNASSIGNED, extra="어느 부호 칸 위인지 못 가림"))
                else:
                    C(it)["floor"].append((t, s, why))
                continue
            if BAE_ONLY.match(s):
                it, why = _sched_owner(on, t.cx, t.cy)
                if not leg:
                    if it is not None and part:
                        C(it)["bae_unk"].append(t)
                        continue
                    rows.append(_row(ITEM_SMOKE, "일람표 단독 글자 '배'", f, t.cx, t.cy, s, "배 표기 발견·뜻 미확정",
                                     extra="이 일람표 장에 '배 : 배연창' 범례 없음 — 부호에 붙이지 않음" + (f" (그림 칸: {it.code})" if it else "")))
                    continue
                if it is None:
                    rows.append(_row(ITEM_SMOKE, "일람표 단독 글자 '배'", f, t.cx, t.cy, s, ST_UNASSIGNED, extra="그림 칸 밖 — 부호에 붙이지 않음"))
                    continue
                C(it)["bae"].append(t)
                C(it)["why"].add(f"단독 글자 '배' {why} + 같은 장 범례 '{_norm(leg[0].text)}'")
                continue
            if _is_note(s) and not re.match(r"^\(?\s*배\s*연\s*창", s):
                rows.append(_row(ITEM_SMOKE, "일람표 공통 주기", f, t.cx, t.cy, s, "공통 주기(부호에 배정하지 않음)"
                                 + (" — 제외 문구" if NEG_SMOKE.search(s) else "")))
                continue
            it, why = _sched_owner(on, t.cx, t.cy)
            if it is None:
                k = re.sub(r"\s", "", s)
                hit = [x for x in on if k and k in re.sub(r"\s", "", (getattr(x, "spec_text", "") or "") + (getattr(x, "frame", "") or ""))]
                if len(hit) == 1:
                    it, why = hit[0], "일람표 읽기가 이 부호의 사양 칸으로 읽은 글"
            if it is None:
                rows.append(_row(ITEM_SMOKE, "일람표 글", f, t.cx, t.cy, s, ST_UNASSIGNED, extra="그림 칸 밖이고 사양 글로도 한 부호에 못 붙임"))
                continue
            if NEG_SMOKE.search(s):
                C(it)["why"].add(f"제외 문구 '{s}'")
            C(it)["texts"].append(t)
            C(it)["why"].add(why)
    # 평면 대조
    tags = _tag_points(plan_counts) if plan_counts is not None else {}
    plan_marks = defaultdict(list)
    nolegend, amb = [], []
    for f, fl, _ in (getattr(plan_counts, "plan_frames", []) or []):
        leg, leg_used = _legend_pairs(f)
        marks, seen = [], set()
        for t in f.texts:
            s = _norm(t.text)
            if id(t) in leg_used or overlap_key(t) in seen:
                continue
            if re.fullmatch(r"배\s*연\s*창", s) or BAE_ONLY.match(s):
                seen.add(overlap_key(t))
                marks.append(t)
        if not marks:
            continue
        bae = [t for t in marks if BAE_ONLY.match(t.text)]
        if bae and not leg:
            nolegend.append((f, fl, bae))
            marks = [t for t in marks if not BAE_ONLY.match(t.text)]
        pts = tags.get(id(f), [])
        for t in marks:
            h = max(t.size or 1, 1e-9)
            d = sorted((math.hypot(x - t.cx, y - t.cy), c, k) for c, k, x, y in pts)
            if not d or d[0][0] > 8 * h:
                amb.append((f, t, "8×글자 높이 안에 창호 부호 없음"))
                continue
            d2 = next((e for e in d[1:] if e[1] != d[0][1]), None)
            if d2 is not None and d2[0] < 1.5 * d[0][0]:
                amb.append((f, t, f"{d[0][1]}({d[0][0]:,.0f})·{d2[1]}({d2[0]:,.0f}) 사이"))
                continue
            plan_marks[d[0][1]].append((f, len(fl) or 1, d[0][2], t))
    for f, t, why in amb:
        rows.append(_row(ITEM_SMOKE, "평면 표기", f, t.cx, t.cy, _norm(t.text), ST_UNASSIGNED, extra=f"부호에 못 붙임: {why}"))
    for code, d in sorted(codes.items()):
        it, f = d["it"], d["frame"]
        first = (d["texts"] or d["bae"] or [t for t, _, _ in d["floor"]] or [None])[0]
        if first is not None:
            if d["floor"] and not d["texts"] and not d["bae"]:
                d["why"].add("칸 위 '*배연창 해당층' 주기(이 부호 칸)")
            txt = "; ".join(dict.fromkeys(_norm(t.text) for t in d["texts"])) or (f"단독 글자 '배' {len(d['bae'])}개" if d["bae"] else "; ".join(s_ for _, s_, _ in d["floor"]))
            neg = any(w.startswith("제외 문구") for w in d["why"])
            rows.append(_row(ITEM_SMOKE, "일람표 부호 칸", f, first.cx, first.cy, txt,
                             "배연창 표기 부호" if not neg else ST_UNASSIGNED + "(같은 칸에 제외 문구)",
                             val=it.qty, unit="해당 부호 전체 창호 수(창호 결과, 배연창 수량 아님)", code=code, extra="; ".join(sorted(d["why"]))))
        if d["bae_unk"]:
            rows.append(_row(ITEM_SMOKE, "일람표 그림 짝", f, d["bae_unk"][0].cx, d["bae_unk"][0].cy, f"단독 글자 '배' {len(d['bae_unk'])}개",
                             ST_UNASSIGNED + " — 그림 칸 안 '배' 이나 같은 장 범례의 기호 글자를 못 읽어 배연 짝으로 확정하지 않음(참고 값)",
                             val=len(d["bae_unk"]), unit="그림의 '배' 글자(참고)", code=code))
        if d["bae"]:
            rows.append(_row(ITEM_SMOKE, "일람표 그림 짝", f, d["bae"][0].cx, d["bae"][0].cy, f"단독 글자 '배' {len(d['bae'])}개",
                             "그림에서 식별한 배연 짝(1틀 기준)", val=len(d["bae"]), unit="그림에 표시된 짝", code=code))
        for t, s, why in d["floor"]:
            fs = _parse_floor_list(FLOOR_NOTE_RE.search(s).group(1))
            got = {k for k, v in (getattr(it, "qty_by_floor", None) or {}).items() if k != "계" and v}
            note, st = why, "해당층 주기(원문)"
            if fs is None:
                note += "; 층 목록을 못 읽음"
            elif got:
                gotf = {g for g in got if re.fullmatch(r"\d+F", g)}
                miss = sorted(fs - gotf, key=lambda s: int(s[:-1]))
                more = sorted(gotf - fs, key=lambda s: int(s[:-1]))
                if miss or more:
                    st = "해당층 주기와 창호 결과의 층이 다름"
                    note += ("; 주기에만 있는 층 " + ",".join(miss) if miss else "") + ("; 창호 결과에만 있는 층 " + ",".join(more) if more else "")
                else:
                    note += "; 창호 결과의 층과 같음"
            if _norm(getattr(it, "location", "")):
                note += f"; 일람표 위치 칸 '{_norm(it.location)}'"
            rows.append(_row(ITEM_SMOKE, "일람표 해당층 주기", f, t.cx, t.cy, s, st, code=code, extra=note))
        pm = plan_marks.get(code, [])
        if pm:
            ut = {}
            for g, nfl, tk, t in pm:
                ut.setdefault((id(g), tk), (g, nfl))
            n = sum(nfl for g, nfl in ut.values())
            ftxt = ", ".join(dict.fromkeys(f"{getattr(g, 'index', '')} {(g.title or '').strip()}" for g, _, _, _ in pm))
            same = it.qty is not None and abs(n - it.qty) < 1e-9
            legs = [g for g, _, _, t in pm if BAE_ONLY.match(t.text or "")]
            rows.append(_row(ITEM_SMOKE, "평면 대조", pm[0][0], pm[0][3].cx, pm[0][3].cy,
                             f"평면 배연 표기 {len(pm)}곳(태그 {len(ut)}개) × 도곽 층수",
                             "평면 기호로 대조된 창" if same else "평면 대조 수와 창호 수가 다름",
                             val=n, unit="창(틀)", code=code, extra=f"평면도 {ftxt}; 창호 결과 {it.qty}"
                             + ("; 단독 '배' 는 같은 도곽 범례('배'+'배연창')로 읽음" if legs else "") + ("" if same else " — 확인")))
        elif first is not None:
            rows.append(_row(ITEM_SMOKE, "평면 대조", f, first.cx, first.cy, "창호 집계 평면도에서 이 부호 옆 배연 표기를 못 찾음", "평면 대조 안 됨",
                             code=code, extra="평면에 배연 표기가 없거나 범례 없는 '배' 뿐이거나 귀속 미확정"))
    for code, pm in sorted(plan_marks.items()):
        if code in codes:
            continue
        g, nfl, tk, t = pm[0]
        rows.append(_row(ITEM_SMOKE, "평면 표기", g, t.cx, t.cy, _norm(t.text), "평면에만 배연 표기(일람표 그 부호 칸에 없음)",
                         val=len(pm), unit="평면 표기(층 곱 전)", code=code))
    area = [g for g in frames if AREA_TITLE.search(re.sub(r"\s", "", g.title or "")) and SMOKE_RE.search(g.title or "")]
    area_txt = ("; 뜻은 범례가 아니라 면적산출 도면에만 나옴: " + ", ".join(_frame_name(g) for g in area[:4])) if area else ""
    for f, fl, bae in nolegend:
        rows.append(_row(ITEM_SMOKE, "평면 단독 글자 '배'", f, bae[0].cx, bae[0].cy, f"단독 글자 '배' {len(bae)}개", "배 표기 발견·뜻 미확정",
                         val=len(bae), unit="평면 표기(층 곱 전)", extra="이 도곽에 '배 : 배연창' 범례 없음 — 부호에 붙이지 않음" + area_txt))
    # 그 밖의 도면: 입면 지시 글, 면적산출, 제외 문구
    plan_ids = {id(f) for f, _, _ in (getattr(plan_counts, "plan_frames", []) or [])}
    other = defaultdict(list)
    own = owner_map(frames)
    for f in frames:
        if id(f) in sched_ids or id(f) in plan_ids:
            continue
        for t in f.texts:
            if SMOKE_RE.search(t.text or "") and own.get(id(t)) is f:
                other[id(f)].append((f, t.cx, t.cy, t.text, None, t))
    for f, f0, m in _ml_frames(frames):
        if SMOKE_RE.search(m["text"]) and (f is None or id(f) not in sched_ids):
            other[id(f) if f is not None else ("x", id(f0))].append((f, m["x"], m["y"], m["text"], m.get("ends") or [], None))
    for key, lst in other.items():
        f = lst[0][0]
        if f is None:
            for _, x, y, s, ends, _t in lst:
                rows.append(_row(ITEM_SMOKE, "기타 도면 글(MULTILEADER, 도곽 밖)", None, x, y, s, ST_REF, ends=ends))
            continue
        fk = _frame_kind(f, sched_ids)
        t_ = re.sub(r"\s", "", f.title or "")
        groups, seen = defaultdict(list), set()
        for _, x, y, s, ends, tt in lst:
            if tt is not None:
                k = overlap_key(tt)
                if k in seen:
                    continue
                seen.add(k)
            groups[(_norm(s), ends is not None)].append((x, y, ends))
        for (s, is_ml), pts in groups.items():
            x, y, ends = pts[0]
            tag = " (MULTILEADER)" if is_ml else ""
            more = ("; 다른 자리 " + " / ".join(_pos(f, a, b) for a, b, _ in pts[1:4]) + (" …" if len(pts) > 4 else "")) if len(pts) > 1 else ""
            if NEG_SMOKE.search(s):
                rows.append(_row(ITEM_SMOKE, K_NOTE + tag, f, x, y, s, "제외 문구(이 자리는 배연창이 필요 없다는 표기)", val=len(pts), unit="표기 횟수", extra=more))
            elif AREA_TITLE.search(t_):
                rows.append(_row(ITEM_SMOKE, "면적산출 도면 글" + tag, f, x, y, s, ST_REF + " — 법규 면적 산출 도면(배연창 뜻의 근거)", val=len(pts), unit="표기 횟수"))
            elif fk == "elev":
                rows.append(_row(ITEM_SMOKE, K_ELEV + tag, f, x, y, s, "입면 지시 글(어느 부호인지 도면에 없음)", val=len(pts), unit="표기 횟수", ends=ends, extra=more))
            elif _is_note(s):
                rows.append(_row(ITEM_SMOKE, K_NOTE + tag, f, x, y, s, ST_NOTE, val=len(pts), unit="표기 횟수"))
            else:
                kind = {"plan": K_PLAN, "planx": K_PLAN_X, "section": K_SECTION, "detail": K_DETAIL, "legal": K_LEGAL}.get(fk, K_OTHER)
                rows.append(_row(ITEM_SMOKE, kind + tag, f, x, y, s, ST_REF + " — 창호 집계에 쓰지 않은 도곽", val=len(pts), unit="표기 횟수", ends=ends, extra=more))
    if not rows:
        scope = _scope(frames, plan_counts, skipped_files)
        rows.append({"항목": ITEM_SMOKE, "근거 종류": K_NF, "파일": "-", "도곽": "-", "층·동": "", "위치·지시 끝": "-", "부호": "",
                     "원문": "읽은 도면 범위에서 배연창 표기 미발견", "상태": ST_NF + " — " + scope, "관측값": None, "관측 단위": ""})
        summ = f"읽은 도면 범위에서 배연창 표기 미발견 ({scope})"
    else:
        parts = []
        cs = [r for r in rows if r["상태"].startswith("배연창 표기 부호")]
        if cs:
            parts.append(f"배연창 표기 부호 {len(cs)}개: " + ", ".join(f"{r['부호']}(창호 {r['관측값']})" for r in cs))
        pl = [r for r in rows if r["근거 종류"] == "평면 대조" and r["관측값"] is not None]
        if pl:
            parts.append("평면 대조 " + ", ".join(f"{r['부호']} {r['관측값']}틀" + ("" if r["상태"].startswith("평면 기호로 대조된 창") else "(창호 수와 다름)") for r in pl))
        bad = [r["부호"] for r in rows if r["상태"].startswith("해당층 주기와 창호 결과의 층이 다름")]
        if bad:
            parts.append("해당층 주기와 창호 결과 층 불일치 " + ", ".join(bad))
        und = sum(1 for r in rows if r["상태"].startswith(("배 표기 발견·뜻 미확정", ST_UNASSIGNED)))
        if und:
            parts.append(f"근거는 있으나 귀속·뜻 미확정 {und}줄")
        n_el = sum(1 for r in rows if r["근거 종류"].startswith(K_ELEV))
        if n_el:
            parts.append(f"입면 지시 글 {n_el}줄(부호 없음)")
        n_neg = sum(1 for r in rows if r["상태"].startswith("제외 문구"))
        if n_neg:
            parts.append(f"제외 문구 {n_neg}줄")
        summ = " / ".join(parts or [f"근거 {len(rows)}줄"]) + " → 금속_근거 시트 (배연창 수량·단위는 세는 방법 확인 뒤. 창호 수는 배연창 수량이 아님)"
    LAST["smoke"] = rows
    return rows, summ


# ---------------------------------------------------------------- ④ 난간 표기 목록 ----

ITEM_RAIL = "난간"
RAIL_RE = re.compile(r"난\s*간|핸\s*드\s*레\s*일|손\s*스\s*침|HAND\s*-?\s*RAIL|가\s*드\s*레\s*일|파\s*라\s*펫|PARAPET", re.I)
RAIL_STAIR_RE = re.compile(r"난\s*간|핸\s*드\s*레\s*일|손\s*스\s*침|HAND\s*-?\s*RAIL", re.I)
RAIL_EXCL_PARTS = re.compile(r"파\s*라\s*펫\s*트?\s*(링|마\s*감|두\s*께|배\s*수|레\s*벨|LEVEL|상\s*단|하\s*단|높\s*이)|PARAPET\s*(RING|LEVEL)", re.I)
RAIL_EXCL_GUIDE = re.compile(r"가\s*이\s*드\s*레\s*일|GUIDE\s*RAIL|셔\s*터", re.I)
RAIL_LAW = re.compile(r"법\s*[(（第]|법\s*제|시\s*행\s*령|시\s*행\s*규\s*칙|규\s*칙\s*제|기준에\s*(의|따)|이상으로\s*하여야|이하로\s*하여야|하여야\s*한다|설치하여야")
CONC_RE = re.compile(r"콘\s*크\s*리\s*트|CONC", re.I)
PARAPET_RE = re.compile(r"파\s*라\s*펫|PARAPET", re.I)
MAT_RE = re.compile(r"SST|STS|STL|ST'?S|스\s*텐|스\s*테\s*인\s*리\s*스|강\s*화\s*(안\s*전\s*)?유\s*리|유\s*리|AL\.?|알\s*루\s*미\s*늄|철\s*재|평\s*철|STEEL|PIPE|파\s*이\s*프|우레탄|투\s*시\s*형|R\d+\s*STL\s*ROD", re.I)
H_RE = re.compile(r"(?:\bH|높\s*이)\s*[:=]?\s*(?:FL\s*)?([\d,]{3,5})|FL\s*([\d,]{3,5})", re.I)


def _rail_attr(s):
    """원문 → (높이 글, 재질 글, 분류). 분류: '명시된 콘크리트 부분' / '재질 미상(파라펫)' / ''"""
    hs = [a or b for a, b in H_RE.findall(s)]
    h = ", ".join(dict.fromkeys(x for x in hs if x))
    mats = ", ".join(dict.fromkeys(_norm(m.group(0)) for m in MAT_RE.finditer(s)))
    cls = ""
    if CONC_RE.search(s):
        cls = "명시된 콘크리트 부분"
    elif PARAPET_RE.search(s) and not RAIL_STAIR_RE.search(s):
        cls = "재질 미상(파라펫)"
    return h, mats, cls


def rail_evidence(frames, kinds, plan_counts=None, skipped_files=None):
    """난간 표기 목록. 반환 (rows, summary). 같은 도곽·같은 원문은 한 줄(관측값 = 표기 횟수, 겹쳐 쓴 글은 한 번)."""
    from .. import dxf_source as ds
    sched_ids = {id(f) for f in (kinds.get("schedule") or [])}
    tag_ids = {id(f) for f in (kinds.get("tagplan") or [])}
    own = owner_map(frames)
    groups = {}
    excluded = defaultdict(int)

    def add(f, kind, s, x, y, ends=None):
        k = (id(f), kind, _norm(s))
        g = groups.get(k)
        if g is None:
            g = groups[k] = {"f": f, "kind": kind, "s": _norm(s), "pts": [], "ends": []}
        g["pts"].append((x, y))
        if ends:
            g["ends"] += list(ends)

    def classify(f, s, is_ml):
        if RAIL_EXCL_PARTS.search(s) and not RAIL_STAIR_RE.search(s):
            excluded["파라펫 부속·치수 글(파라펫링·마감선·두께 등)"] += 1
            return None
        ft = re.sub(r"\s", "", getattr(f, "title", "") or "")
        if RAIL_EXCL_GUIDE.search(s) or (re.search(r"가\s*드\s*레\s*일", s) and not RAIL_STAIR_RE.search(s)
                                          and (id(f) in sched_ids or id(f) in tag_ids or re.search(r"창호|셔터|일람", ft)
                                               or re.search(r"JAMB|FRAME|HEAD|SIZE|형태", s, re.I))):
            excluded["셔터 가이드레일(일 수 있는) 글"] += 1
            return None
        if RAIL_LAW.search(s) or (_is_note(s) and re.search(r"편의|법규|설치\s*기준|기준표", ft)):
            excluded["법규 문장"] += 1
            return None
        if is_ml:
            return "MULTILEADER 글"
        if DETAIL_TITLE.search(s) and len(_norm(s)) <= 30 and not re.search(r"참\s*조", s):
            return "상세 제목"
        if _is_note(s):
            return "일반 주기"
        return "일반 글"
    for f in frames:
        seen = set()
        for t in getattr(f, "texts", []) or []:
            s = t.text or ""
            if not RAIL_RE.search(s) or own.get(id(t)) is not f:
                continue
            k = overlap_key(t)
            if k in seen:
                excluded["같은 자리에 겹쳐 쓴 같은 글"] += 1
                continue
            seen.add(k)
            kind = classify(f, s, False)
            if kind:
                add(f, kind, s, t.cx, t.cy)
    for f, f0, m in _ml_frames(frames):
        s = m["text"]
        if not RAIL_RE.search(s):
            continue
        kind = classify(f or f0, s, True)
        if kind:
            add(f, kind + ("" if f is not None else "(도곽 밖)"), s, m["x"], m["y"], m.get("ends") or [])
    # 실제로 삽입된 난간 이름 블록 (블록 정의만 있는 것은 세지 않음)
    by_src = defaultdict(list)
    for f in frames:
        by_src[getattr(f, "source", None)].append(f)
    ins_srcs, def_only = set(), []
    for src, fs in by_src.items():
        for r in ds.RAIL_INSERTS.get(src, []) or []:
            cand = [f for f in fs if getattr(f, "bounds", None) and _in(f.bounds, r["x"], r["y"])]
            f = min(cand, key=lambda f: (f.bounds[2] - f.bounds[0]) * (f.bounds[3] - f.bounds[1])) if cand else None
            if f is None:
                excluded["도곽 밖 블록 삽입"] += 1
                continue
            add(f, "블록 삽입", r["name"], r["x"], r["y"])
            ins_srcs.add((src, r["name"]))
        info = ds.EVID_INFO.get(src) or {}
        for nm in info.get("rail_block_defs", []):
            base = nm.split(": ")[-1]
            if not any(s_ == src and n_ == base for s_, n_ in ins_srcs):
                def_only.append((fs[0], nm))
    rows = []
    sk = {"일반 글": 0, "MULTILEADER 글": 1, "블록 삽입": 2, "상세 제목": 3, "일반 주기": 4}
    for g in sorted(groups.values(), key=lambda g: (sk.get(g["kind"].split("(")[0], 5), getattr(g["f"], "index", 0) or 0)):
        f, s, pts = g["f"], g["s"], g["pts"]
        h, mats, cls = _rail_attr(s)
        unit = "블록 삽입" if g["kind"] == "블록 삽입" else "표기 횟수"
        if g["kind"] == "블록 삽입":
            st = "입면·평면에 실제로 삽입된 난간 이름 블록(블록 삽입 횟수, 길이 아님)" if _frame_kind(f, sched_ids) != "elev" else "입면 블록 삽입 횟수(길이 아님)"
        elif g["kind"].startswith("상세 제목"):
            st = "상세 제목(자리·길이 아님)"
        elif g["kind"].startswith("일반 주기"):
            st = "일반 주기(자리·길이 아님)"
        else:
            st = "난간 표기(수량 아님)"
        bits = []
        if re.search(r"상\s*세.{0,4}참\s*조|참\s*조", s):
            bits.append("상세도 참조 표기(선이 그려졌다는 뜻 아님)")
        if cls:
            bits.append(cls)
        if h:
            bits.append(f"높이 {h}")
        if mats:
            bits.append(f"재질 글 {mats}")
        if len(pts) > 1:
            bits.append("다른 자리 " + " / ".join(_pos(f, a, b) for a, b in pts[1:3]) + (" …" if len(pts) > 3 else ""))
        rows.append(_row(ITEM_RAIL, g["kind"], f, pts[0][0], pts[0][1], s, st, val=len(pts), unit=unit,
                         ends=g["ends"] or None, extra="; ".join(bits)))
    for f0, nm in def_only:
        rows.append({"항목": ITEM_RAIL, "근거 종류": "블록 정의만(삽입 없음)", "파일": _file_of(f0), "도곽": "-", "층·동": "", "위치·지시 끝": "-",
                     "부호": "", "원문": nm, "상태": "블록 정의에 이름만 있음 — 도면에 삽입되지 않아 세지 않음", "관측값": None, "관측 단위": ""})
    scope = _scope(frames, plan_counts, skipped_files)
    ex_txt = ", ".join(f"{k} {v}" for k, v in excluded.items())
    n_ev = sum(1 for r in rows if not r["근거 종류"].startswith("블록 정의만"))
    if not n_ev:
        rows.append({"항목": ITEM_RAIL, "근거 종류": K_NF, "파일": "-", "도곽": "-", "층·동": "", "위치·지시 끝": "-", "부호": "",
                     "원문": "읽은 도면 범위에서 난간 표기 미발견", "상태": ST_NF + " — " + scope, "관측값": None, "관측 단위": ""})
        summ = f"읽은 도면 범위에서 난간 표기 미발견 ({scope})"
    else:
        byk = defaultdict(int)
        for r in rows:
            if r["관측값"]:
                byk[r["근거 종류"]] += r["관측값"]
        kinds_ = sorted({r["원문"] for r in rows if r["근거 종류"] in ("일반 글", "MULTILEADER 글", "블록 삽입")})
        conc = sum(1 for r in rows if "명시된 콘크리트 부분" in r["상태"])
        par = sum(1 for r in rows if "재질 미상(파라펫)" in r["상태"])
        summ = (f"난간 표기 {n_ev}줄(도곽·원문별): " + ", ".join(f"{k} {v}회" for k, v in byk.items())
                + f" / 원문 {len(kinds_)}종: " + ", ".join(f"'{k}'" for k in kinds_[:8]) + (" …" if len(kinds_) > 8 else "")
                + (f" / 명시된 콘크리트 부분 {conc}줄" if conc else "") + (f" / 재질 미상 파라펫 {par}줄" if par else "")
                + (f" / 뺀 글: {ex_txt}" if ex_txt else "")
                + " → 금속_근거 시트 (난간 길이는 세는 방법 확인 뒤. 계단 핸드레일은 위 '계단' 줄)")
    LAST["rail"] = rows
    LAST["rail_excluded"] = dict(excluded)
    return rows, summ


def stair_rail_notes(stair_rows, frames, layer=None):
    """계단 핸드레일 줄(dxf_metal.stair_handrail_dxf 결과)의 근거 칸에 그 단면 도곽의 난간 원문을 붙인다(길이·채택은 그대로).
    글 자리(MULTILEADER 는 지시 끝까지)가 계단 그림 범위(가로 ±1m, 세로 ±1.5m) 안에 드는 계단이 꼭 하나면 그 계단 것으로,
    아니면(범위 밖이거나 여러 계단에 걸림) '같은 단면의 공통 주기'.
    주기·SHOP DWG·상세참조는 '선이 그려졌다' 는 판정이 아니다. 반환: 붙인 줄 수."""
    own = owner_map(frames)
    by_f = defaultdict(list)
    for r in stair_rows:
        if r.get("frame") is not None and r.get("기하") and r.get("수량") is not None:
            by_f[id(r["frame"])].append(r)
    ml = defaultdict(list)
    for f, f0, m in _ml_frames(frames):
        if f is not None and RAIL_STAIR_RE.search(m["text"]):
            ml[id(f)].append(m)
    n = 0
    for fid, rs in by_f.items():
        f = rs[0]["frame"]
        seen, txts = set(), []
        for t in f.texts:
            if RAIL_STAIR_RE.search(t.text or "") and own.get(id(t)) is f and not RAIL_LAW.search(t.text or ""):
                k = overlap_key(t)
                if k not in seen:
                    seen.add(k)
                    txts.append((_norm(t.text), t.cx, t.cy, "", None))
        for m in ml.get(fid, []):
            txts.append((_norm(m["text"]), m["x"], m["y"], " (MULTILEADER)", m.get("ends") or []))
        assign = defaultdict(list)
        for s_, x, y, tag, ends in txts:
            pts = [(x, y)] + list(ends or [])
            inside = []
            for r in rs:
                g = r["기하"]
                ya, yb = sorted((g.get("ymin", 0), g.get("ymax", 0)))
                if any(g["x"][0] - 1000 <= px <= g["x"][1] + 1000 and ya - 1500 <= py <= yb + 1500 for px, py in pts):
                    inside.append(r)
            if len(inside) == 1:
                assign[id(inside[0])].append((s_, x, y, tag))
            else:
                assign["공통"].append((s_, x, y, tag))

        def fmt(lst):
            cnt = defaultdict(list)
            for s, x, y, tag in lst:
                cnt[s + tag].append((x, y))
            return "; ".join(f"'{s}'" + (f" ×{len(p)}" if len(p) > 1 else "") + f" (x={p[0][0]:,.0f}, y={-p[0][1]:,.0f})" for s, p in list(cnt.items())[:5]) + (" …" if len(cnt) > 5 else "")
        for r in rs:
            mine = assign.get(id(r), [])
            com = assign.get("공통", [])
            add = []
            if mine:
                add.append(f"이 단면의 난간 원문(도곽 {f.index}): " + fmt(mine))
            if com:
                add.append(f"같은 단면의 공통 주기(도곽 {f.index}, 글·지시 끝이 이 계단 그림 범위 밖이거나 여러 계단에 걸림): " + fmt(com))
            if not mine and not com:
                add.append(f"이 단면 도곽 {f.index} 에 난간 글자 없음")
            lc = (layer or {}).get(id(r))
            if lc is not None and lc[0]:
                add.append(lc[0])
            # 판별 검사로 판 위 난간선이 하나도 확인되지 않았고(검사 못 함 포함) 난간 글만 있으면: 주기만 있는 계단일 수 있다
            if (mine or com) and (lc is None or not lc[1]):
                notes_ = [s_ for s_, _, _, _ in (mine or com)]
                add.append("디딤판 기준 기존 산출 / 단면 난간선 미확인(판별 검사로 판 위 난간 선 확인 안 됨) / 주기 '"
                           + "', '".join(list(dict.fromkeys(notes_))[:2]) + "' / 주기만 있는 계단을 세는지는 질문 50 대기")
            r["근거"] += " / " + " / ".join(add) + " (난간 원문은 표기일 뿐 선이 그려졌다는 판정이 아님)"
            n += 1
    return n


# ---------------------------------------------------------------- ⑤ 계단판별 난간 선 검사(근거만) ----
# v37: 판별 검사는 dxf_metal.rail_by_flight / rail_verdict 가 계단 줄을 만들 때 하고(난간 레이어 선 + 판과 나란한 두 줄),
# 결과 글은 그때 근거 칸에 이미 적힌다. 여기서는 stair_rail_notes 가 쓰는 '그려진 판 수'만 넘긴다.


def stair_layer_check(stair_rows, frames=None):
    """{id(줄): (덧붙일 글, 난간 선이 확인된 판 수)}. 덧붙일 글은 비움(근거 칸에 이미 있음). 판별 결과가 없는 줄은 넣지 않는다.
    계단의 채택·측수·길이·합계는 바꾸지 않는다."""
    out = {}
    for r in stair_rows:
        v = r.get("난간판정")
        if v is not None and r.get("수량") is not None:
            out[id(r)] = ("", v["그려진 판"])
    return out
