"""DXF(DWG) 한 파일 → 창호 물량.

1. 모델공간을 도곽별 도면으로 나누고 일람표/창호평면도/평면도를 분류
2. 일람표: 층별수량표형(A현장식) 먼저, 안 되면 부호 기준 범용 파서
3. 평면도: 층마다 한 장(부호가 가장 많은 것)만 골라 부호 태그를 세고,
   '2~4층'처럼 여러 층 대표 도면은 층수만큼 곱한다
4. 수량 = 일람표 수량(있으면) / 없으면 평면도 집계, 둘 다 있으면 교차검증
"""
import re
from collections import Counter, defaultdict

from .dxf_source import load_dxf
from . import readstore
from .frames import split_frames, classify, edge_parse
from .schedule import parse_schedule_sheet
from .schedule2 import parse_tag_schedule, find_tags
from .sched_w2 import join_match
from .tags import floors_from_title
from . import floors68
from . import dupsize as _dupsize
from . import varsize68 as _varsize
from . import pairing as _pairing

FLOORLESS_PLAN_WARN = True   # v46 (1): 층을 못 읽은 평면도 장을 확인사항 맨 위에 (모든 현장)
ROOFTOP_SAME_NOTE = True     # v46 (1): 옥상 평면도와 다른 RF 장의 부호 구성이 절반 넘게 겹치면 두 장 이름을 함께 표시
BASEMENT_PLAN_B1 = True      # v46 (7): 제목이 '지하층 (창호) 평면도'뿐인 장을 장 내용(B1FL 레벨 글)으로 B1 로 읽기 (False 면 v46 (6) 과 같음)

_BASEMENT_TITLE_RE = re.compile(r"지하층(?:창호)?평면도")                     # 공백을 지운 제목 '전체'와 맞아야 한다(fullmatch)
_B1FL_RE = re.compile(r"(?<![A-Z0-9])B1\.?F\.?L", re.I)                        # B1FL, B1 FL, B1.FL, B1F.L, B1FL+0, B1FL-180
_DEEPER_RE = re.compile(r"(?<![A-Z0-9])B[2-9]\.?F|지하[2-9]층|지하[이삼사]층", re.I)   # 지하2층 이하를 가리키는 레벨 글·한글 표기
_NUMBERED_BASEMENT_RE = re.compile(r"지하\d층|(?<![A-Z0-9])B\dF", re.I)


def _basement_b1_frames(frames, kinds):
    """v46 (7): 제목이 번호 없는 '지하층 (창호) 평면도'인 장을 B1 으로 읽을지. 반환: ({id(도곽): 근거 글}, [채택 못 한 까닭 글]).
    조건(검토자 검토 2026-12-09, 전부 맞을 때만):
      1. 공백을 지운 제목 전체가 '지하층(창호)?평면도' (확대·부분·코어·PIT·상세 같은 말이 붙으면 아님)
      2. 도면 벌 전체의 평면도 제목(과 평면 종류 장의 소제목)에 '지하N층'·'BnF' 같은 번호 붙은 지하층이 없다
      3. 그 장 안에 바닥 레벨 글 B1FL(공백·'.'·'+0' 변형)이 있고, B2·B3 이하 레벨 글이나 '지하2층' 같은 표기가 없다
         (B102 같은 실 번호만으로는 근거로 삼지 않는다)
      4. 그 장에 층 소제목이 둘 이상이거나 확대·부분·상세 그림이 섞여 있지 않다"""
    out, why = {}, []
    if not BASEMENT_PLAN_B1:
        return out, why
    cands = [f for f in kinds["plan"] + kinds["tagplan"]
             if _BASEMENT_TITLE_RE.fullmatch(re.sub(r"\s", "", f.title or "")) and not floors_from_title(f.title)]
    if not cands:
        return out, why
    numbered = []
    for f in frames:
        t = re.sub(r"\s", "", getattr(f, "title", "") or "")
        if "평면" in t and _NUMBERED_BASEMENT_RE.search(t):
            numbered.append(f"도곽 {f.index} '{f.title}'")
    for f in kinds["plan"] + kinds["tagplan"]:
        for x in f.texts:
            t = re.sub(r"\s", "", x.text or "")
            if len(t) <= 30 and "평면도" in t and _NUMBERED_BASEMENT_RE.search(t):
                numbered.append(f"도곽 {f.index} 소제목 '{x.text.strip()}'")
                break
    for f in cands:
        name = f"도곽 {f.index} '{f.title}'"
        if numbered:
            why.append(f"{name}: 번호 붙은 지하층 평면도 제목이 있음({', '.join(numbered[:3])}) → 몇 층인지 모름")
            continue
        texts = [re.sub(r"\s", "", x.text or "").upper() for x in f.texts]
        b1 = [t for t in texts if _B1FL_RE.search(t)]
        deeper = [t for t in texts if _DEEPER_RE.search(t)]
        if not b1:
            why.append(f"{name}: 장 안에 B1FL 레벨 글이 없음")
            continue
        if deeper:
            why.append(f"{name}: 지하2층 이하를 가리키는 글이 있음('{deeper[0]}')")
            continue
        subs = {re.sub(r"\s", "", x.text or "") for x in f.texts
                if len(re.sub(r"\s", "", x.text or "")) <= 30 and re.search(r"평면도|창호도", x.text or "")
                and (floors_from_title(x.text) or "지하층" in re.sub(r"\s", "", x.text or ""))}
        mixed = [x.text.strip() for x in f.texts
                 if len(re.sub(r"\s", "", x.text or "")) <= 30 and re.search(r"확대|부분평면|상세도|코어|PIT", re.sub(r"\s", "", x.text or ""), re.I)
                 and re.search(r"평면|상세", x.text or "")]
        if len(subs) >= 2:
            why.append(f"{name}: 층 소제목이 둘 이상({', '.join(sorted(subs)[:3])})")
            continue
        if mixed:
            why.append(f"{name}: 확대·부분·상세 그림 제목이 섞임('{mixed[0]}')")
            continue
        top = ", ".join(t for t, _ in Counter(b1).most_common(2))
        out[id(f)] = (f"제목 '{f.title}' → B1 (근거: 도곽 {f.index} 의 B1FL 레벨 글 {len(b1)}개({top} 등), 번호 붙은 지하층 제목 없음)")
    return out, why


class PlanCounts(defaultdict):
    """층별 부호 수 + 위치 정보(다층 연속창호 판정용)."""
    def __init__(self):
        super().__init__(Counter)
        self.positions = {}
        self.frame_counts = {}
        self.code_mult = {}      # code -> {도면 한 장이 대표하는 층수}


def load_frames(path, log=print, xref_acc=None, sched_rules=None):
    """DXF 한 파일 → 도곽 목록. 파일 이름을 도곽에 기록해 폴더 입력 때 출처를 구분한다.
    xref_acc: {'합침': Counter(xref 파일), '못찾음': {xref 이름: [도면 파일]}} — 폴더 입력 때 xref 줄을 파일마다 찍지 않고 모아서 한 번에 요약."""
    import os
    sheet = load_dxf(path)
    for w in getattr(sheet, "warnings", []):
        m_ok = re.match(r"xref '(.+?)' ← (.+?) 합침", w)
        m_no = re.match(r"xref '(.+?)' 파일을 찾지 못함", w)
        if xref_acc is not None and m_ok:
            xref_acc["합침"][m_ok.group(2)] += 1
        elif xref_acc is not None and m_no:
            xref_acc["못찾음"].setdefault(m_no.group(1), []).append(os.path.basename(path))
        else:
            log(f"주의 [{os.path.basename(path)}]: " + w)
    frames = split_frames(sheet)
    made_ = {tuple(b) for b in getattr(sheet, "title_block_frames", None) or ()}      # v70: 새로 잡은 표만 있는 장은 빼고 센다(파일 이름을 도면명으로 쓰던 한 장짜리 평면도가 이름을 잃지 않게)
    own_ = [f for f in frames if not getattr(f, "bounds", None) or tuple(f.bounds) not in made_]
    if made_ and len(own_) == 1 and not own_[0].title:
        own_[0].title = os.path.splitext(os.path.basename(path))[0]
        own_[0].title_from_file = True
    if len(frames) == 1 and not frames[0].title:       # 제목 없는 한 장은 파일 이름이 도면명 — 규격표를 따로 떼기 전에 붙여야 같은 표를 두 번 읽지 않는다
        frames[0].title = os.path.splitext(os.path.basename(path))[0]
        frames[0].title_from_file = True
    if sched_rules:
        from .detail_grid import supplement
        supplement(sheet, frames, sched_rules, log)
    try:                                   # v67: 도곽 밖 계단 단면도를 알리려고 장 전체의 제목을 남긴다
        from .metal.dxf_metal import stair_section_titles
        titles = stair_section_titles(sheet)
    except Exception:
        titles = []
    from . import sizecode as _sc
    unit_titles = [(t.text, t.x0, t.y0) for t in sheet.texts if _sc.unit_title_key(t.text) and len(t.text) <= 40]
    sub_titles = [(t.text, t.x0, t.y0) for t in sheet.texts if len(t.text) <= 40 and _sc.sub_caption(t.text)]
    from .unread70 import codes as _codes
    from .silent_drop import CFG as _sdcfg
    boxes_ = [f.bounds for f in frames if getattr(f, "bounds", None)]
    out_ = _codes([t for t in sheet.texts if not any(b[0] <= t.cx <= b[2] and b[1] <= t.cy <= b[3] for b in boxes_)]) if boxes_ and _sdcfg["일람표못읽은부호"] else {}      # v70: 도곽 밖에 있는 부호 글
    for f in frames:
        f.file_loose_codes = out_
        f.file_sub_titles = sub_titles
        f.file = os.path.basename(path)
        f.file_stair_titles = titles
        f.file_unit_titles = unit_titles
        # 도곽이 한 장뿐이고 제목이 없으면 파일 이름이 곧 도면명(P현장식 '창호도-1.dwg')
        if sum(not getattr(g, "detail_grid", False) for g in frames) == 1 and not f.title:
            f.title = os.path.splitext(f.file)[0]
            f.title_from_file = True
    frames.method = getattr(sheet, "frame_method", "")
    return frames


def _same_number_codes(used, unused):
    """개정본 안내 글에서만 쓴다: 두 파일의 {부호: 값} 을 앞자리 0 을 뗀 부호로 견줄 수 있게 바꾼다(Q현장 창호일람표 FSD-1 = 하드웨어일람표 FSD-01).
    반환: (쓴 쪽, 안 쓴 쪽) 각각 {앞자리 0 을 뗀 부호: (적힌 부호, 값)}. 한 파일 안에 둘 다 있으면 값이 적힌 쪽을 쓰고,
    둘 다 값이 있는데 서로 다르면 다른 부호로 보고 그 부호는 적힌 그대로 견준다."""
    plain = lambda c: re.sub(r"(?<!\d)0+(?=\d)", "", c)
    split = set()
    for d in (used, unused):
        seen = {}
        for c, v in d.items():
            if any(x is not None for x in v) and any(None not in p and p[0] != p[1] for p in zip(seen.setdefault(plain(c), v), v)):
                split.add(plain(c))
    out = []
    for d in (used, unused):
        m = {}
        for c in sorted(d, key=lambda c: (all(x is None for x in d[c]), c)):        # 값이 적힌 것부터
            m.setdefault(c if plain(c) in split else plain(c), (c, d[c]))
        out.append(m)
    return out


def _dedupe_schedule_files(kinds, log=print):
    """같은 창호일람표가 여러 파일에 들어 있으면 수정일이 최신인 파일 것만 남긴다. 반환: 진단 줄 목록."""
    import datetime as _dt
    by_file = defaultdict(list)
    for f in kinds["schedule"]:
        by_file[getattr(f, "file", "")].append(f)
    if len(by_file) < 2:
        return []
    def read(fs):
        d = {}
        for f in fs:
            try:
                for it in (parse_schedule_sheet(f) or parse_tag_schedule(f)):
                    d.setdefault(it.code, (it.width, it.height, it.qty))
            except Exception:
                pass
        return d
    data = {fn: read(fs) for fn, fs in by_file.items()}
    notes, dropped, partial = [], set(), set()
    files = sorted(by_file, key=lambda fn: -(getattr(by_file[fn][0], "mtime", None) or 0))      # 최신 먼저
    for i, a in enumerate(files):
        if a in dropped:
            continue
        for b in files[i + 1:]:
            if b in dropped:
                continue
            ca, cb = set(data[a]), set(data[b])
            if min(len(ca), len(cb)) < 3 or len(ca & cb) < 0.7 * min(len(ca), len(cb)):
                continue
            ma, mb = getattr(by_file[a][0], "mtime", None), getattr(by_file[b][0], "mtime", None)
            na, nb = getattr(by_file[a][0], "src_name", a), getattr(by_file[b][0], "src_name", b)
            if len(ca) < 0.7 * len(cb):
                # 새 파일이 옛 파일의 일부만 담고 있으면(부분 개정 도면: 계단창만 다시 그린 파일 등) 옛 파일을 버리지 않는다.
                # 겹치는 부호만 새 파일 것을 쓰도록 새 파일 도곽을 앞에 둔다.
                chg = [c for c in sorted(ca & cb) if data[a][c] != data[b][c]]
                notes.append(f"개정본 중복(창호일람표 일부): '{na}' 에 '{nb}' 의 부호 {len(ca & cb)}개가 다시 그려져 있음 → 그 부호만 '{na}' 것을 씀"
                             + (f" (달라진 부호 {len(chg)}개: {', '.join(chg)})" if chg else " (내용은 같음)") + " → 확인")
                partial.add(a)
                continue
            # v63 ③2: 확인할 부호(안 쓴 쪽에 다른 값이 적힌 것, 안 쓴 쪽에만 있는 것)는 자르지 않고 전부, 나머지는 개수만
            f_ = lambda v: f"{v[0] or '-'}×{v[1] or '-'}" + (f" {v[2]:g}개소" if v[2] is not None else "")
            ua, ub = _same_number_codes(data[a], data[b])      # 어느 파일을 쓸지는 위에서 적힌 부호(ca, cb)로 이미 정했다
            diffs = [f"{ua[c][0]} {f_(ua[c][1])} ↔ {ub[c][0] + ' ' if ub[c][0] != ua[c][0] else ''}{f_(ub[c][1])}" for c in sorted(ua.keys() & ub.keys())
                     if any(y is not None and x != y for x, y in zip(ua[c][1], ub[c][1]))]
            rest = len(ua) - sum(1 for c in ua.keys() & ub.keys() if ua[c][1] == ub[c][1]) - len(diffs)
            dtxt = "".join(f"; {t} {len(x)}개: {', '.join(x)}" for t, x in (
                ("크기나 개수가 다른 부호(쓴 쪽 ↔ 안 쓴 쪽)", diffs), ("안 쓴 쪽에만 있는 부호", sorted(ub[c][0] for c in ub.keys() - ua.keys()))) if x)
            dtxt = (dtxt + (f"; 안 쓴 쪽에는 없거나 크기·개수를 못 읽은 부호 {rest}개(빠진 것 아님)" if rest else "")) or "; 내용은 같음"
            if ma and mb and abs(ma - mb) >= 86400:
                notes.append(f"개정본 중복(창호일람표): '{na}'({_dt.date.fromtimestamp(ma)})와 '{nb}'({_dt.date.fromtimestamp(mb)})에 같은 일람표가 있음 "
                             f"→ 수정일이 최신인 '{na}' 사용{dtxt} → 어느 쪽이 최종본인지 확인")
            else:
                notes.append(f"개정본 중복(창호일람표): '{na}'와 '{nb}'에 같은 일람표가 있음(수정일로 구분 못 함) → '{na}' 사용{dtxt} → 확인")
            dropped.add(b)
    if partial:
        kinds["schedule"].sort(key=lambda f: 0 if getattr(f, "file", "") in partial else 1)
    if dropped:
        kinds["schedule"] = [f for f in kinds["schedule"] if getattr(f, "file", "") not in dropped]
        kinds["old_revision"] = list(dropped)
    return notes


DUP_RULES = {}      # rules.json '부호짝' (run.py 가 run_dxf 전에 채운다)


def run_dxf(path, log=print, tag_rules=None, sched_rules=None):
    """path: DXF 파일 또는 DXF 여러 개가 든 폴더(→ 도곽을 모두 합쳐 한 현장으로 처리)."""
    import os
    from . import schedule2 as _s2
    _s2.SINGLE_TYPES.clear()
    _s2.STACKED.clear()
    from . import sizecode as _sc0
    _sc0.reset(strict=(tag_rules or {}).get("크기부호_보수확인", True))
    bad = []
    if os.path.isdir(path):
        frames, methods = [], []
        files = sorted(f for f in os.listdir(path) if f.lower().endswith(".dxf") and "._eof" not in f and not f.startswith("_"))
        bad = []
        xacc = {"합침": Counter(), "못찾음": {}}
        readstore.prefetch([os.path.join(path, fn) for fn in files])   # v69: 여러 파일을 보조 프로세스로 미리 읽기(결과·순서는 그대로)
        for fn in files:
            try:
                fr = load_frames(os.path.join(path, fn), log=log, xref_acc=xacc, sched_rules=sched_rules)
            except Exception as ex:                      # 손상된 DXF 하나 때문에 전체를 멈추지 않는다
                log(f"  !! 읽기 실패 → 건너뜀: {fn} ({str(ex).splitlines()[0][:90]})")
                bad.append(fn)
                continue
            methods.append(getattr(fr, "method", ""))
            frames += fr
        # 원본 파일 수정일 (run.py 가 변환하며 적어 둔 _sources.json)
        try:
            import json as _json
            _src = _json.load(open(os.path.join(path, "_sources.json"), encoding="utf-8"))
        except Exception:
            _src = {}
        for i, f in enumerate(frames, 1):
            f.index = i
            info = _src.get(getattr(f, "file", ""), {})
            f.mtime = info.get("수정일")
            f.src_name = info.get("원본", getattr(f, "file", ""))
        if xacc["합침"]:
            log(f"외부참조(xref) {len(xacc['합침'])}종을 찾아 합침: " + ", ".join(f"{n} ×{c}" for n, c in xacc["합침"].most_common()))
        for xn, fl in xacc["못찾음"].items():
            log(f"주의: xref '{xn}' 파일을 찾지 못함 → 그 부분은 비어 있음 ({len(fl)}개 도면: " + ", ".join(fl[:4]) + (" …" if len(fl) > 4 else "") + ")")
        log(f"폴더 입력: 파일 {len(files)}개 → 도곽 {len(frames)}장" + (f" (읽기 실패 {len(bad)}개: {', '.join(bad)})" if bad else ""))
        frame_method = "; ".join(m for m in methods if m) + ((" / 읽기 실패: " + ", ".join(bad)) if bad else "")
        if not frames:
            raise RuntimeError("폴더의 DXF 를 하나도 읽지 못했습니다: " + ", ".join(bad))
    else:
        frames = load_frames(path, log=log, sched_rules=sched_rules)
        frame_method = getattr(frames, "method", "")
    kinds = defaultdict(list)
    for f in frames:
        f.tag_rules = tag_rules or {}
        f.sched_rules = sched_rules or {}
        kinds[classify(f)].append(f)
    # v70: 상세도 규격표 장은 개정본 중복 판정·'일람표가 하나도 없나' 판정에 넣지 않고 그 뒤에 더한다
    grids_ = [f for f in kinds["schedule"] if getattr(f, "detail_grid", False)]
    if grids_:
        kinds["schedule"] = [f for f in kinds["schedule"] if not getattr(f, "detail_grid", False)]
    # 개정본 중복(일람표): 같은 창호일람표가 여러 파일에 있으면(부호 70% 이상 겹침) 수정일이 최신인 파일 것만 쓴다.
    revision_notes = _dedupe_schedule_files(kinds, log)
    content_sched = []
    if (sched_rules or {}).get("내용일람표"):
        # v70: 제목이 '창호도-1' 인데 표의 행 이름이 없는 장(다른 장이 일람표로 잡혀 있어도 본다)
        try:
            from .newform import content_schedules
            for k_, f in content_schedules(frames, kinds, floors_from_title, find_tags, parse_tag_schedule):
                kinds[k_].remove(f)
                kinds["schedule"].append(f)
                content_sched.append(f)
        except Exception as ex:
            log(f"  !! 내용으로 일람표 찾기 실패(앞 버전대로 둠): {ex}")
    if not kinds["schedule"]:
        # 제목으로 일람표를 하나도 못 찾았을 때(처음 보는 표제란 양식·도면명 오기): 내용으로 판정한다.
        # 일람표는 부호가 한 번씩만 나오고(평면도는 같은 부호가 반복) 부호마다 크기 치수가 붙는다.
        for f in frames:
            if getattr(f, "detail_grid", False) or classify(f) in ("tagplan", "plan") or floors_from_title(f.title):
                continue
            try:
                tg = find_tags(f, probe=True)
                codes = [t[0] for t in tg]
                if len(set(codes)) < 3 or len(set(codes)) < 0.8 * len(codes):
                    continue
                got = parse_tag_schedule(f)
                sized = [it for it in got if it.width and it.height]
                if len(sized) >= 3 and len(sized) >= 0.6 * len(got):
                    content_sched.append(f)
            except Exception:
                continue
        for f in content_sched:
            for k in list(kinds):
                if f in kinds[k]:
                    kinds[k].remove(f)
            kinds["schedule"].append(f)
    from .sheets67 import on as _on67
    if not kinds["schedule"] and not grids_ and _on67("한장평면일람표"):
        from . import onesheet70
        for k_ in ("tagplan", "plan", "other"):
            for f in list(kinds[k_]):
                try:
                    two = onesheet70.split(f, parse_tag_schedule, find_tags)
                except Exception as ex:
                    log(f"  !! 도곽 {f.index} '{f.title}': 평면도·일람표 나누기 실패(앞 버전대로 둠): {type(ex).__name__}")
                    continue
                if two:
                    kinds[k_] = [q for q in kinds[k_] if q is not f]
                    kinds["tagplan" if k_ == "other" else k_].append(two[0])
                    frames[next(n for n, q in enumerate(frames) if q is f)] = two[0]
                    kinds["schedule"].append(two[1])
                    log(f"  도곽 {f.index} '{f.title}': 한 장에 평면도와 창호일람표가 같이 있어 나눠 읽음(일람표 부호 {', '.join(two[2])})")
    if grids_:
        kinds["schedule"].extend(grids_)
    # v46 (7): 제목이 '지하층 (창호) 평면도'뿐인 장 → 장 안의 B1FL 레벨 글 등으로 B1 (조건은 _basement_b1_frames)
    b1_by_content, b1_refused = _basement_b1_frames(frames, kinds)

    # v67 (a10): 표제란 제목과 그림 안 큰 제목의 층이 다른 장 (조건은 sheets67.figure_title_floors)
    try:
        from . import sheets67 as _s67a
        fig_floor, fig_notes = _s67a.figure_title_floors(kinds["plan"] + kinds["tagplan"], floors_from_title)
    except Exception as ex:
        fig_floor, fig_notes = {}, []
        log(f"  !! 그림 안 제목 층 확인 실패(앞 버전대로 둠): {ex}")

    name_floor = {}                                         # v68: 제목에 층이 없는 한 장짜리 창호평면도 → 파일 이름의 층
    try:
        if _s67a.on("파일이름층"):
            from .planname68 import filename_floor
            all_ = kinds["plan"] + kinds["tagplan"]
            name_floor = {id(f): fl for f in all_ for fl in [filename_floor(f, all_)] if fl}
            fig_notes = list(fig_notes) + [f"도면 제목 '{f.title}'(도곽 {f.index})에 층이 없어 파일 이름 '{getattr(f, 'src_name', getattr(f, 'file', ''))}' 의 {'/'.join(name_floor[id(f)])} 로 셈 → 확인"
                                           for f in all_ if id(f) in name_floor and id(f) not in fig_floor and id(f) not in b1_by_content]
    except Exception as ex:
        name_floor = {}
        log(f"  !! 파일 이름 층 확인 실패(앞 버전대로 둠): {ex}")

    def _title_floors(f):
        if id(f) in fig_floor:
            return list(fig_floor[id(f)][0])
        return ["B1"] if id(f) in b1_by_content else floors_from_title(f.title) or list(name_floor.get(id(f), ()))
    for w_ in b1_refused:
        log("지하층 평면도를 B1 로 읽지 않음: " + w_)
    if content_sched:
        log("  (제목으로는 일람표인지 알 수 없어 내용(부호+치수)으로 판정: " + ", ".join(f"도곽 {f.index} '{f.title}'" for f in content_sched) + ")")
    # 여러 동: 일람표 제목에 동이 2개 이상이면 부호 앞에 '1동·' 을 붙여 동별로 따로 다룬다
    from .buildings import assign_buildings, tag as btag
    bmap = assign_buildings(frames, classify)
    buildings = sorted({bmap.get(f.index) for f in kinds["schedule"] if bmap.get(f.index)})
    multi = len(buildings) >= 2
    if multi:
        log(f"여러 동 도면: {', '.join(buildings)} → 부호를 동별로 구분")
    def bld(f):
        return bmap.get(f.index) if multi else None
    for f in frames:
        f.door_bld = bld(f)                      # v67 (x_m): 철물의 겹친 문 번호를 동별로 보게

    items = {}
    diag_dups = set()        # 같은 장 안에서 부호가 중복된 것
    conflicts = {}           # code -> {(도곽, 수량)} : 여러 일람표에 같은 부호가 다른 수량으로 적힌 경우
    size_conf = {}           # code -> {(도곽, WxH)} : 같은 부호가 다른 크기로 두 번 그려진 경우(부호 중복 오류)
    partial_sum_notes = []
    variant_notes = []       # v68 P3: 다른 장의 같은 부호·다른 크기를 따로 올린 것
    read_ = lambda f: edge_parse(f, lambda q: parse_schedule_sheet(q) or parse_tag_schedule(q), log)
    seen_, other_sched = {}, ""                             # v70: 면적산출도 파일 등에 남은 다른 건물의 일람표
    if DUP_RULES.get("다른현장일람표빼기"):
        try:
            def once_(f):
                if id(f) not in seen_:
                    seen_[id(f)] = read_(f)
                return seen_[id(f)]
            drop_, other_sched = _pairing.other_project_schedules(kinds["schedule"], once_)
            kinds["schedule"][:] = [f for f in kinds["schedule"] if not any(f is d for d in drop_)]
        except Exception as ex:
            other_sched = ""
            log(f"  !! 다른 건물 일람표 확인 실패(앞 버전대로 둠): {ex}")
    for f in kinds["schedule"]:
        got = seen_[id(f)] if id(f) in seen_ else read_(f)
        if getattr(f, "x_ref_note", None):
            log(f"  일람표 도곽 {f.index}: {f.x_ref_note}")
        f._s67_n_items = len(got)                  # v67 (a2): 부호를 하나도 못 읽은 일람표 장을 알리려고 적어 둔다
        for it in got:
            it.building = bld(f)
            it.code = btag(it.code, it.building)
            cur = items.get(it.code)
            cur = other_floor_door(items, cur, it)
            if cur is not None and join_match(cur, it):      # v70: MATCH LINE 으로 두 장에 나눠 그린 한 창 (스위치가 꺼지면 늘 False)
                continue
            # v67 (x_h): 번호 범위 줄에서 편 문은 번호 하나짜리 줄(다른 장)이 있으면 더하지 않는다
            if cur is not None and bool(getattr(cur, "door_range", "")) != bool(getattr(it, "door_range", "")):
                ranged_, single_ = (cur, it) if getattr(cur, "door_range", "") else (it, cur)
                say_ = f"번호 범위 줄 '{ranged_.door_range}'({ranged_.sheet})에도 든 번호 → 번호 하나짜리 줄만 셈, 확인"
                if say_ not in single_.notes:
                    single_.notes.append(say_)
                items[it.code] = single_
                continue
            # 같은 장 안에 같은 부호가 다른 크기로 여러 번(부호 복사 실수: M현장 PD-1 ×3) → 따로 살린다: PD-1, PD-1(2), PD-1(3)
            if cur is not None and cur.sheet == it.sheet and cur.width and it.width and \
                    (abs(cur.width - it.width) > 60 or abs((cur.height or 0) - (it.height or 0)) > 60):
                n = 2
                while f"{it.code}({n})" in items:
                    n += 1
                dup_note = f"같은 장에 '{it.code}' 부호가 다른 크기로 여러 번 → 임시로 {it.code}({n}) 로 구분 (도면의 부호 오기 가능성, 확인 필요)"
                it.code = f"{it.code}({n})"
                it.notes.append(dup_note)
                cur_first = items.get(it.code.split("(")[0])
                if cur_first is not None and dup_note not in cur_first.notes:
                    cur_first.notes.append(f"같은 장에 같은 부호가 다른 크기로 여러 번 → {it.code} 등으로 구분 (확인 필요)")
                diag_dups.add(it.code.split("(")[0])
                cur = None
            if cur is not None and cur.width and it.width and cur.sheet != it.sheet and \
                    (abs(cur.width - it.width) > 60 or abs((cur.height or 0) - (it.height or 0)) > 60):
                # 한쪽 값이 이어진 치수의 '일부만 더한 합'이면(치수선이 중간에 끊겨 읽힘) 큰 쪽이 맞다: 어느 파일이 새것인지보다 먼저 본다
                picked = None
                for dim, word in (("height", "세로"), ("width", "가로")):
                    other = "width" if dim == "height" else "height"
                    a_, b_ = getattr(cur, dim) or 0, getattr(it, dim) or 0
                    if abs((getattr(cur, other) or 0) - (getattr(it, other) or 0)) > 60 or abs(a_ - b_) <= 60:
                        continue
                    small, big = (cur, it) if a_ < b_ else (it, cur)
                    if any(f"이어진 {word} 치수 합" in n for n in small.notes):
                        picked = (small, big, dim)
                if picked:
                    small, big, dim = picked
                    note = (f"같은 부호가 {small.sheet} 에서는 {small.width}×{small.height} 로 읽힘 — 이어진 치수의 일부만 더한 값으로 보고 "
                            f"큰 쪽({big.sheet} {big.width}×{big.height})을 씀 (확인)")
                    if big is it:
                        it.qty = it.qty or cur.qty
                        items[it.code] = it
                        cur = it
                    if note not in cur.notes:
                        cur.notes.append(note)
                    partial_sum_notes.append(f"{it.code}: {note}")
                    continue
                if _dupsize.on({"부호짝": DUP_RULES}, "중복부호두줄") and _dupsize.add_variant(items, cur, it, variant_notes, hold=DUP_RULES.get("한자리한줄")):
                    continue
                size_conf.setdefault(it.code, set()).update({(cur.sheet, f"{cur.width}×{cur.height}"), (it.sheet, f"{it.width}×{it.height}")})
            if cur is None or (not cur.width and it.width):
                if cur is not None and cur.qty and it.qty and cur.qty != it.qty:
                    conflicts.setdefault(it.code, set()).update({(cur.sheet, cur.qty), (it.sheet, it.qty)})
                items[it.code] = it
            elif it.qty and not cur.qty:
                cur.qty = it.qty
            elif it.qty and cur.qty and it.qty != cur.qty:
                conflicts.setdefault(it.code, set()).update({(cur.sheet, cur.qty), (it.sheet, it.qty)})
    size_on = (tag_rules or {}).get("크기부호", True)
    if size_on:
        from . import sizecode as _sc
        unit_note = _sc.fill_sizes(items.values(), code_wins=bool((tag_rules or {}).get("크기부호_크게다르면부호")),
                                   meter=(tag_rules or {}).get("크기부호_미터표기", True),
                                   dim_check=(tag_rules or {}).get("크기부호_치수확인", True))
    # 문 번호 목록에서 X 선으로 지운 줄(평면도에도 번호 없음)은 뺀다
    try:
        from .sheets67 import crossed_door_rows
        crossed_notes = crossed_door_rows(items, kinds["plan"] + kinds["tagplan"], log)
    except Exception as ex:
        crossed_notes = []
        log(f"  !! 일람표의 X 표 검사 실패 → 그대로 셈: {ex}")
    # 문 번호 목록(한 줄 = 문 하나)은 평면도에서 세지 않는다: 수량이 목록에 이미 있고, 'A'·'B' 같은 한 글자 종류가 평면도의 다른 글자와 섞인다
    types = {it.type for it in items.values() if it.type and getattr(it, "layout", "") != "doorlist"}
    from .buildings import split as split_code
    codes_by_building = defaultdict(set)
    for item in items.values():
        if getattr(item, "layout", "") != "doorlist":
            building, code = split_code(item.code)
            codes_by_building[building].add(code)

    swaps = _pairing.swapped_types(types) if DUP_RULES.get("글자순서") else {}       # v68 P3
    swapped_seen = {}

    def plan_tags(f, probe=False):
        codes = codes_by_building[bld(f) or ""]
        got = find_tags(f, types | set(swaps), codes=codes, probe=probe)
        return _pairing.canon_tags(got, swaps, codes, swapped_seen if not probe else {}) if swaps else got

    def has_plan_tag(f):
        # 기존 가로 부호가 없는 일반도는 일람표에 등록된 종류로만 추가 판정.
        if find_tags(f, horizontal_only=True):
            return True
        enabled = any(f.tag_rules.get(k, True) for k in ("회전", "반전", "한줄혼용"))
        return enabled and bool(plan_tags(f, probe=True))

    # 한 도곽 안에 층별 평면도가 여러 개(소제목 '1 층평면도 / 2-3층평면도 / …')이고 태그가 있으면 → 소제목으로 나눠 층별 창호평면도로 본다.
    # (도곽 제목이 마지막 소제목으로 잡혀 태그 전부가 한 층으로 세지던 것: P현장 창호부호도)
    # 파일 이름이 창호부호도/창호평면도면 일반 평면도보다 우선(창호평면도로 분류).
    from .frames import split_by_subtitles as _sbs
    split_notes = []
    for f in list(kinds["plan"]) + list(kinds["tagplan"]):
        try:
            parts = _sbs(f, lambda t: bool(re.search(r"평면도|안내도|부호도|창호도", t)) and bool(floors_from_title(t)))
        except Exception:
            parts = []
        with_tags = [(st, sub) for st, sub in parts if has_plan_tag(sub)]
        floorsets = {tuple(floors_from_title(st)) for st, _ in parts}
        if len(parts) >= 2 and len(floorsets) >= 2 and len(with_tags) >= 2:
            for k in ("plan", "tagplan"):
                if f in kinds[k]:
                    kinds[k].remove(f)
            for st, sub in parts:
                sub.file = getattr(f, "file", "")
                sub.split_from = f.title
                kinds["tagplan"].append(sub)
            split_notes.append(f"도곽 {f.index} '{f.title}'" + (f" ({f.file})" if getattr(f, "file", "") else "")
                               + f" 안의 층별 평면도 {len(parts)}개를 소제목으로 나눠 집계: " + ", ".join(st.strip() for st, _ in parts))
    for f in list(kinds["plan"]):
        filename = os.path.splitext(getattr(f, "file", "") or "")[0]
        if re.search(r"창호\s*(부호|평면|안내)|부호도", filename) and has_plan_tag(f):
            kinds["plan"].remove(f)
            kinds["tagplan"].append(f)
    other_top, other_warn = [other_sched] if other_sched else [], []      # v68 P3: 다른 현장 도면이 섞인 벌
    if DUP_RULES.get("다른현장도면빼기"):
        try:
            g_, bad_, why_ = _pairing.other_project_frames(kinds["plan"] + kinds["tagplan"], items,
                                                             lambda f: plan_tags(f, probe=True), _title_floors)
            if g_ is not None:
                for k in ("plan", "tagplan"):
                    kinds[k][:] = [x for x in kinds[k] if x not in bad_]
                fig_floor[id(g_)] = (["1F"], why_)
                other_top.append(why_)
            else:
                other_warn.extend(why_)
        except Exception as ex:
            log(f"  !! 다른 현장 도면 확인 실패(앞 버전대로 둠): {ex}")
    log(f"도곽 {len(frames)}장: 일람표 {len(kinds['schedule'])}, 창호평면도 {len(kinds['tagplan'])}, 평면도 {len(kinds['plan'])}")
    log(f"일람표 부호 {len(items)}개, 종류 {sorted(types)}")
    for f_ in kinds["schedule"]:          # v67 (b2): 새 판독이 오류로 건너뛴 장(그 부분은 앞 버전 결과)
        for e_ in getattr(f_, "v67_errors", None) or ():
            log(f"주의: 일람표 '{f_.title}' (도곽 {f_.index}) v67 판독 오류 → 그 부분은 앞 버전 결과로 둠: {e_}")
    diag = []
    if size_on and unit_note:
        diag.append(unit_note)
        log("주의: " + unit_note)
    n_dl = sum(1 for it in items.values() if getattr(it, "layout", "") == "doorlist")
    if n_dl:
        diag.append(f"문 번호 목록형 일람표에서 문 {n_dl}개를 읽음 (한 줄 = 문 하나, 수량은 목록의 층 범위·비고 기준. 평면도에 찍힌 문 번호는 여기서 세지 않음)")
    voids = sorted({c for f in kinds["schedule"] for c in getattr(f, "void_codes", [])} - set(items))
    if voids:
        diag.append(f"일람표에 VOID(삭제) 로 덮인 부호 {len(voids)}개는 뺌: " + ", ".join(voids))
    plan_counts_dups = set(diag_dups)
    for code in sorted(diag_dups):
        diag.append(f"{code}: 한 일람표 안에 같은 부호가 다른 크기로 여러 번 그려짐 → {code}(2), {code}(3)… 으로 구분해 모두 올림 (도면 부호 오기 가능성, 확인 필요)")
    for code, s in sorted(conflicts.items()):
        diag.append(f"{code}: 일람표 여러 장에 수량이 다르게 적힘 → " +
                    ", ".join(f"{i} = {q:g}" for i, q in sorted(s, key=lambda x: str(x[0]))) + " (확인 필요)")
    diag.extend(partial_sum_notes)
    diag.extend(variant_notes)
    diag.extend(crossed_notes)
    for code, s in sorted(size_conf.items()):
        diag.append(f"{code}: 같은 부호가 다른 크기로 두 번 그려짐 → " +
                    ", ".join(f"{i} = {q}" for i, q in sorted(s, key=lambda x: str(x[0]))) +
                    " (부호 중복 오류: 어느 쪽인지 확인 필요, 결과에는 먼저 읽은 것만 반영)")
        by = [it for it in items.values() if it.code == code]
        for it in by:
            it.notes.append("부호 중복(다른 크기로 두 번 그려짐) → 확인 필요")
    if not kinds["schedule"]:
        diag.append("창호일람표 도곽을 찾지 못함")
    diag += revision_notes
    diag += split_notes
    diag += other_top + other_warn
    diag += fig_notes
    if content_sched:
        diag.append("도면 제목으로는 일람표를 찾지 못해 내용(부호+치수)으로 판정한 도곽: " + ", ".join(f"{f.index} '{f.title}'" for f in content_sched) + " → 제목·분류 확인 필요")
    elif not items:
        diag.append(f"창호일람표 도곽 {len(kinds['schedule'])}장은 찾았으나 부호를 읽지 못함 (일람표 형식이 다를 수 있음)")
    if not items:
        any_tags = sum(len(find_tags(f, probe=True)) for f in frames)
        if any_tags == 0:
            diag.append("도면 전체에 창호 부호 태그가 없음 → 이 파일에는 창호 정보가 없는 것으로 판단 (평면·단면만 있는 변경도면 등)")
    if frame_method:
        diag.append("도곽: " + frame_method)
    if multi:
        diag.append("동별 도곽: " + "; ".join(
            f"{b}: " + ", ".join(str(f.index) for f in frames if bmap.get(f.index) == b and classify(f) in ("schedule", "plan", "tagplan"))
            for b in buildings) + " (제목에 동이 없는 평면도는 앞 장의 동을 이어받음)")
    for d in diag:
        log("진단: " + d)

    # 창호평면도가 있으면 우선, 단 도면명에 층이 없으면(여러 층이 한 장에 든 경우 등) 일반 평면도로 대체
    def usable(fs):
        return [f for f in fs if _title_floors(f) and not re.search(r"확대|크린넷|부분|상세", f.title)]
    plans = usable(kinds["tagplan"])
    # 제목이 여러 층('지상3, 4층 창호평면도')인데 안에 층별 소제목 그림이 따로 있으면(3층 그림 + 4층 그림) 소제목으로 나눠 센다
    # (안 나누면 한 장의 태그를 층수만큼 곱해 두 배가 된다)
    from .frames import split_by_subtitles
    split_plans = []
    for f in plans:
        fl = floors_from_title(f.title)
        parts = []
        if len(fl) >= 2:
            parts = split_by_subtitles(f, lambda t: bool(re.search(r"평면도|안내도|창호도", t)) and len(floors_from_title(t)) == 1
                                       and set(floors_from_title(t)) <= set(fl))
            parts = [(st, sub) for st, sub in parts if plan_tags(sub, probe=True)]
        if len(parts) >= 2 and len({x for st, _ in parts for x in floors_from_title(st)}) >= 2:
            diag.append(f"'{f.title}' (도곽 {f.index}) 안의 층별 그림 {len(parts)}개를 소제목으로 나눠 집계")
            for _, sub in parts:
                sub.file = getattr(f, "file", "")
            split_plans += [sub for _, sub in parts]
        else:
            split_plans.append(f)
    plans = split_plans
    if kinds["tagplan"] and not plans:
        # 창호평면도 한 장에 여러 층이 든 경우: 소제목(…층 창호평면도)으로 나눈다
        from .frames import split_by_subtitles
        for f in kinds["tagplan"]:
            parts = split_by_subtitles(f, lambda t: bool(re.search(r"평면도|안내도|창호도", t)) and bool(floors_from_title(t)))
            for _, sub in parts:
                sub.file = getattr(f, "file", "")
            plans += [sub for _, sub in parts]
        if plans:
            diag.append("창호평면도를 소제목으로 " + str(len(plans)) + "개 층 도면으로 나눠 집계")
    if not plans:
        plans = usable(kinds["plan"])
        if kinds["tagplan"]:
            diag.append("창호평면도 " + ", ".join(f.title for f in kinds["tagplan"]) + ": 층을 나눌 수 없어 일반 평면도로 집계")
    by_floor = defaultdict(list)
    # v67 (a5·a6): 장마다 태그를 먼저 읽어 두고, 범례 표 안의 견본 부호를 빼고 부호 옆 X2 를 반영한다(sheets67.adjust_plan_tags)
    _raw_tags = {id(f): plan_tags(f) for f in plans if _title_floors(f)}
    _s67 = None
    try:
        from . import sheets67 as _s67
        # 사본에서 끝낸 뒤 한꺼번에 바꾼다(도중에 오류가 나면 반쯤 고친 목록을 쓰지 않는다)
        _work = {k: list(v) for k, v in _raw_tags.items()}
        _adj = _s67.adjust_plan_tags([f for f in plans if id(f) in _work], _work)
        _raw_tags = _work
    except Exception as ex:
        _adj = {"legend": {}, "x_sure": {}, "x_cand": {}, "notes": {}, "errors": [f"평면도 부호 보정 실패(앞 버전대로 둠): {ex}"]}
        if _s67 is None:  # 끝 점검에서도 같은 모듈을 쓰므로 여기서 직접 알린다.
            log("  !! " + _adj["errors"][0])
    for f in plans:
        fl = tuple(_title_floors(f))
        if not fl:
            continue
        b = bld(f)
        tg = [(btag(t[0], b),) + tuple(t[1:]) for t in _raw_tags[id(f)]]
        if b:
            fl = tuple(f"{b} {x}" for x in fl)          # 층 이름에도 동을 붙여 동별로 따로 묶는다
        by_floor[fl].append((f, Counter(t[0] for t in tg), tg))
    # 같은 층 제목의 도면이 여럿이면: 부호 구성이 사실상 같으면(90% 이상 겹침) 같은 도면의 중복 → 부호가 많은 쪽 채택,
    # 아니면 다른 층의 제목 오기이거나 한 층을 나눠 그린 것 → 둘 다 집계하고 '(2)' 층으로 구분해 확인 요청
    # (지하1층/지하2층처럼 코어가 같은 층끼리도 절반 넘게 겹치므로 느슨한 기준은 쓰지 않는다)
    # 개정본 중복(평면도): 같은 층의 창호평면도가 수정일이 다른 여러 파일에 있으면 최신 파일 것만 쓴다 (예전 것을 '(2)층'으로 또 세지 않게)
    _finfo = {getattr(f, "file", ""): (getattr(f, "mtime", None), getattr(f, "src_name", getattr(f, "file", ""))) for f in frames}
    for lst in by_floor.values():
        for x in lst:
            if getattr(x[0], "mtime", None) is None:          # 소제목으로 나눈 조각은 원래 도곽의 파일 정보를 물려받는다
                x[0].mtime, x[0].src_name = _finfo.get(getattr(x[0], "file", ""), (None, getattr(x[0], "file", "")))
    old_plan_files = {}
    no_mtime = []
    for fl, lst in list(by_floor.items()):
        mts = [getattr(x[0], "mtime", None) for x in lst]
        if len(lst) >= 2 and any(m is None for m in mts) and len({getattr(x[0], "file", "") for x in lst}) >= 2:
            no_mtime.append((fl, sorted({getattr(x[0], "src_name", getattr(x[0], "file", "")) or "?" for x in lst})))
        if len(lst) < 2 or any(m is None for m in mts) or max(mts) - min(mts) < 86400:
            continue
        newest = max(mts)
        keep = [x for x in lst if newest - x[0].mtime < 86400]
        for x in lst:
            if x not in keep and sum(x[1].values()):
                old_plan_files.setdefault((getattr(x[0], "src_name", ""), x[0].mtime), set()).update(fl)
        by_floor[fl] = keep
    if old_plan_files:
        import datetime as _dt
        newest_names = sorted({(getattr(x[0], "src_name", ""), x[0].mtime) for lst in by_floor.values() for x in lst if getattr(x[0], "mtime", None)},
                              key=lambda a: -a[1])[:3]
        diag.append("개정본 중복(창호평면도): " + ", ".join(f"'{n}'({_dt.date.fromtimestamp(m)}) {len(fs)}개 층" for (n, m), fs in sorted(old_plan_files.items()))
                    + " 은 같은 층의 더 새 파일(" + ", ".join(f"'{n}'({_dt.date.fromtimestamp(m)})" for n, m in newest_names) + " 등)이 있어 쓰지 않음 → 어느 쪽이 최종본인지 확인")
    if no_mtime:
        diag.append("수정일을 못 읽어 개정본을 가리지 못함(창호평면도): " + "; ".join(
            f"{'/'.join(fl)} ← " + ", ".join(f"'{n}'" for n in names[:3]) + (" …" if len(names) > 3 else "") for fl, names in no_mtime[:8])
            + (" …" if len(no_mtime) > 8 else "") + " → 부호 수·파일 이름 순으로 골랐음, 어느 쪽이 최종본인지 확인")

    def _plan_order(x):
        # 같은 층 후보 순서: 부호 수(많은 쪽) → 수정일(최신) → 원본 파일 이름 → 도곽 위치. 동점일 때 입력 순서에 좌우되지 않게 (v26)
        # 도곽 위치는 도곽 번호(파일 안에서 줄→왼쪽부터 매긴 읽는 순서)로, 같으면(소제목으로 나눈 조각) 좌표로 본다
        f_ = x[0]
        b_ = getattr(f_, "bounds", None) or (0, 0, 0, 0)
        return (-sum(x[1].values()), -(getattr(f_, "mtime", None) or 0),
                str(getattr(f_, "src_name", None) or getattr(f_, "file", "") or ""),
                getattr(f_, "index", 0) or 0, round(b_[1]), round(b_[0]))
    best = {}
    for fl, lst in by_floor.items():
        lst.sort(key=_plan_order)
        best[fl] = lst[0]
        for k, (f, c, tg) in enumerate(lst[1:], 2):
            c0 = best[fl][1]
            overlap = sum((c & c0).values()) / max(sum(c.values()), 1)
            t0, t1 = re.sub(r"\s", "", best[fl][0].title or ""), re.sub(r"\s", "", f.title or "")
            if c and t0 != t1 and fl == ("RF",) and getattr(f, "file", "") == getattr(best[fl][0], "file", ""):
                # '지붕 평면도'와 '옥탑지붕 평면도'는 같은 파일 안의 서로 다른 층이다. 부호 구성이 비슷해도 둘 다 센다 (Q현장 FSD-5: 지붕 8 + 옥탑지붕 2)
                fl2 = tuple(f"{x}({k})" for x in fl)
                best[fl2] = (f, c, tg)
                msg = f"'{best[fl][0].title}' 와 '{f.title}' 는 서로 다른 층으로 보고 둘 다 셈 ({'/'.join(fl2)})"
                if ROOFTOP_SAME_NOTE and "옥상" in t0 + t1 and overlap >= 0.5:
                    # v46 (1): 옥상 평면도를 RF 로 읽게 되면서 생긴 짝. 부호 구성이 절반 넘게 겹치면 같은 그림을 두 장에 그린 것일 수도 있다 → 두 장 이름을 함께 표시
                    msg += f" — 단 부호 구성이 {overlap:.0%} 겹침: 같은 층을 두 번 그린 것인지 '{best[fl][0].title}'(도곽 {best[fl][0].index})·'{f.title}'(도곽 {f.index}) 확인"
                diag.append(msg)
                continue
            if overlap >= 0.9 or not c:
                continue
            fl2 = tuple(f"{x}({k})" for x in fl)
            best[fl2] = (f, c, tg)
            diag.append(f"'{f.title}' 제목의 평면도가 {len(lst)}장이고 부호 구성이 다름 → "
                        f"{'/'.join(fl2)} 로 따로 집계 (다른 층의 제목 오기이거나 한 층을 나눠 그린 도면: 층 이름 확인 필요)")
    overlays = _split_typical(best, kinds["schedule"], diag)
    plan_counts = PlanCounts()
    plan_counts.unread_files = list(bad)          # 폴더 입력에서 읽지 못한 DXF (run.py 가 확인사항 맨 위에 올린다)
    plan_counts.dup_codes = plan_counts_dups
    plan_counts.floor_rule = {}       # 부호 → 층별 적용 근거 글
    # 검산용 두 번째 집계: 층 이름으로 고르는 과정(같은 층 도면 중 하나만 쓰기)을 거치지 않고,
    # 남아 있는 평면도 도곽을 '제목이 다른 장'마다 모두 더한다. 첫 집계가 도면 한 장을 통째로 빠뜨리면 여기서 드러난다.
    alt = Counter()
    for fl, lst in by_floor.items():
        seen_t = {}
        for f_, c_, _tg in sorted(lst, key=_plan_order):          # 동률이면 정해진 순서의 앞 도곽 (입력 순서 무관)
            tkey = re.sub(r"\s", "", f_.title or "")
            if tkey not in seen_t or sum(c_.values()) > sum(seen_t[tkey].values()):
                seen_t[tkey] = c_
        for c_ in seen_t.values():
            for code, n in c_.items():
                alt[code] += n * len(fl)
    plan_counts.alt = alt
    plan_counts_pos = defaultdict(list)    # code -> [(도곽, 상대x, 상대y)]
    used = []
    for fl, (f, c, tg) in sorted(best.items()):
        bx0, by0, bx1, by1 = f.bounds
        for code in c:
            plan_counts.code_mult.setdefault(code, set()).add(len(fl))
        for t in tg:
            plan_counts_pos[t[0]].append((f.index, (t[3].cx - bx0) / (bx1 - bx0), (t[3].cy - by0) / (by1 - by0)))
        ov = overlays.get(fl)
        used.append(f"{f.title} (도곽 {f.index}) ×{len(fl)}층" + (" (자리마다 해당 층만 곱함)" if ov and ov.get("ok") else ""))
        for code, n in c.items():
            if ov and ov.get("ok") and code in ov["per"]:
                for x in fl:
                    plan_counts[code][x] += ov["per"][code].get(x, 0)
                plan_counts.floor_rule[code] = ov["why"].get(code, "")
            else:
                for x in fl:
                    plan_counts[code][x] += n
                if ov and not ov.get("ok") and code in ov.get("suspect", ()):
                    plan_counts.floor_rule[code] = ov["flag"]
        if id(f) in b1_by_content:
            # v46 (7): 번호 없는 '지하층' 제목을 장 내용으로 B1 으로 읽은 장의 부호 → 수량 근거에 그 까닭을 붙인다
            for code in c:
                prev_ = plan_counts.floor_rule.get(code)
                plan_counts.floor_rule[code] = (prev_ + "; " if prev_ else "") + "B1 층: " + b1_by_content[id(f)]
    for f in kinds["plan"] + kinds["tagplan"]:
        if id(f) in b1_by_content:
            used_ = any(bf is f for bf, _, _ in best.values())
            diag.append(b1_by_content[id(f)] + (" — 층별 수량 집계에 B1 으로 넣음" if used_ else
                                                 " — 이 장은 층별 수량 집계에 쓰지 않음(창호평면도가 따로 있거나 같은 층의 다른 장을 씀)"))
    for code, c_ in sorted(swapped_seen.items()):             # v68 P3
        if code in items and plan_counts.get(code):
            say = f"평면도에 종류 글자 순서가 바뀐 {', '.join(sorted(c_))} 로 적힌 자리를 {code} 로 셈(같은 번호가 일람표에 있음) → 확인"
            items[code].notes.append(say)
            diag.append(say)
    if DUP_RULES.get("가지표기"):
        try:
            # 부호 이름을 바꾸면 자리·장별 태그도 같이 바뀌어야 하므로 먼저 달아 준다(아래에서 같은 값으로 다시 단다)
            plan_counts.positions = plan_counts_pos
            plan_counts.plan_frames = [(f, fl, tg) for fl, (f, c, tg) in sorted(best.items())]
            linked = _pairing.link_branch(plan_counts, items, log=log)
            for _, c, tg in best.values() if linked else ():       # 장별 부호 수도 바뀐 이름으로
                c.clear()
                c.update(t[0] for t in tg)
            diag.extend(linked)
        except Exception as ex:
            log(f"  !! 가지 번호 잇기 실패(앞 버전대로 둠): {ex}")
        plan_counts_pos = plan_counts.positions       # 오류로 되돌렸으면 되돌린 것을 쓴다
    # 평면도의 하위 변형 부호(AW-3-1)가 일람표에 없고 기본 부호(AW-3)만 있으면 기본 부호로 합산
    from .schedule import base_code
    try:
        from .sheets67 import on as _on67
        keep_dash = _on67("변형부호_짝후보_합치지않기")
    except Exception:
        keep_dash = False
    folded = []
    for code in list(plan_counts.keys()):
        b = base_code(code)
        if b != code and code not in items and b in items and keep_dash:
            # v68: '-1' 붙은 부호는 일람표의 문자 변형(502A, 평면도에 없음)과 짝일 수 있으므로 기본 부호에 섞지 않는다
            if re.fullmatch(re.escape(b) + r"-\d+", code) and any(
                    re.fullmatch(re.escape(b) + r"[A-Z]", c) and c not in plan_counts
                    and (it.width, it.height) == (items[b].width, items[b].height) for c, it in items.items()):
                diag.append(f"평면도 부호 {code} 는 {b} 에 합치지 않음 — 일람표에 평면도에 없는 {b}+문자 부호가 있어 그 창일 수 있음(확인 필요)")
                continue
        if b != code and code not in items and b in items:
            for fl, n in plan_counts.pop(code).items():
                plan_counts[b][fl] += n
            folded.append(f"{code}→{b}")
    if folded:
        diag.append("평면도 변형 부호를 기본 부호로 합산: " + ", ".join(folded))
    log("평면도 사용: " + "; ".join(used))
    # 입면도에서 창호도 모양 찾기
    plan_counts.elev = {}
    plan_counts.elev_hits = {}
    if kinds["elevation"]:
        from .elevmatch import match_elevations
        try:
            # 여러 동이면 같은 동의 입면도에서만 찾는다 (다른 동 입면도에서 같은 모양을 세면 배로 늘어남)
            groups = [(None, list(items.values()), kinds["elevation"])] if not multi else \
                [(b, [it for it in items.values() if it.building == b], [f for f in kinds["elevation"] if bmap.get(f.index) == b])
                 for b in buildings]
            all_res, all_tpls = {}, set()
            for b, its, efs in groups:
                if not its or not efs:
                    continue
                res, tpls = match_elevations(its, efs, tol=15, log=log)
                all_res.update(res)
                all_tpls |= set(tpls)
                diag += list(getattr(res, "skipped", []))
            plan_counts.elev = {c: len(v) for c, v in all_res.items()}
            plan_counts.elev_hits = dict(all_res)
            plan_counts.elev_templates = all_tpls
            log(f"입면도 {len(kinds['elevation'])}장에서 모양 비교: 형판 {len(all_tpls)}개, 찾은 부호 {len(all_res)}개")
        except Exception as ex:
            log(f"입면도 비교 실패: {ex}")
    # 세대 타입별 확대 평면도("A" TYPE 확대 창호평면도 / 단위세대 평면도): 층 평면도에 세대 안 부호가 없을 때 세대수 × 타입별 개수로 보탠다
    plan_counts.unit_types = {}
    plan_counts.unit_count = None
    unit_fs = [f for f in kinds["tagplan"] + kinds["plan"] if not floors_from_title(f.title)
               and re.search(r"TYPE|타입|단위\s*세대|세대\s*(확대|창호)?\s*평면", f.title, re.I)]
    # v68: 부호가 크기로 된 양식 → 단위세대 평면도 부호 × 세대수 (takeoff/sizecode.py)
    plan_counts.size_units = None
    if size_on and not multi:
        try:
            from . import sizecode as _sc
            titles_ = {getattr(f, "file", ""): getattr(f, "file_unit_titles", []) for f in frames}
            plan_counts.size_units = _sc.collect(frames, kinds, list(items.values()), lambda f: [t[0] for t in plan_tags(f)],
                                                 floors_from_title, titles_)
        except Exception as ex:
            log(f"  !! v68 크기부호 세대 수량 실패(앞 버전대로 둠): {ex}")
            import traceback; log(traceback.format_exc())
    if size_on and not multi and not plan_counts.size_units and (tag_rules or {}).get("크기부호_단위평면도안내", True):
        try:
            from . import sizecode as _sc
            plan_counts.size_units = _sc.loose_units(frames, kinds["plan"] + kinds["tagplan"], list(items.values()),
                                                     plan_counts, plan_tags, floors_from_title)
        except Exception as ex:
            log(f"  !! v68 단위평면도 형별 개수 실패(앞 버전대로 둠): {ex}")
    if size_on:
        try:
            from . import sizecode as _sc
            if (tag_rules or {}).get("크기부호_종류다름이음", True):
                for a_, b_ in _sc.cross_type_links(plan_counts, list(items.values())).items():
                    if not _sc.cross_type_move(a_):
                        say_ = f"평면도의 {a_} 와 일람표 {b_} 는 숫자가 같고 종류 글만 다름 — 같은 창일 수 있어 후보로만 적고 수량은 옮기지 않음, 확인"
                        items[b_].notes.append(say_)
                        diag.append(say_)
                        if _sc.tall(a_, plan_counts.get(a_, {})):
                            plan_counts.tall_cand = {**getattr(plan_counts, "tall_cand", {}), a_: say_}
                        else:      # 평면도 부호 줄이 그대로 세이므로 일람표 줄에는 다시 내지 않는다
                            plan_counts.cross_cand = {**getattr(plan_counts, "cross_cand", {}), b_: a_}
                        continue
                    plan_counts[b_] = plan_counts.pop(a_)
                    _rename_code(a_, b_, plan_counts, plan_counts_pos, best)
                    say_ = f"평면도에는 {a_} 로 찍힘(일람표 {b_} 와 숫자가 같고 종류 글만 다름) → 같은 부호로 셈, 확인"
                    items[b_].notes.append(say_)
                    diag.append(say_)
            attic_ = [c for c in sorted(plan_counts) if _sc.type_of(c) and plan_counts[c].get("ATTIC")
                      and any(k != "ATTIC" for k in plan_counts[c])]
            if attic_:
                diag.append("다락 평면도에서 센 개수가 들어 있는 크기부호(아래층 창의 윗부분을 다시 그린 것이면 두 번 셈, 확인): "
                            + ", ".join(f"{c} {plan_counts[c]['ATTIC']}개" for c in attic_))
        except Exception as ex:
            log(f"  !! v68 크기부호 평면도 표기 잇기 실패: {ex}")
    if plan_counts.size_units:
        diag.extend(plan_counts.size_units["notes"])
        for line_ in plan_counts.size_units["notes"]:
            log(line_)
    if unit_fs:
        for f in unit_fs:
            b = bld(f)
            tg = [(btag(t[0], b),) + tuple(t[1:]) for t in plan_tags(f)]
            cnt = Counter(t[0] for t in tg)
            if plan_counts.size_units:          # 크기부호는 위에서 따로 셈
                for c_ in plan_counts.size_units["codes"] | set(plan_counts.size_units["links"]):
                    cnt.pop(c_, None)
            if cnt:
                plan_counts.unit_types[f"{f.title} (도곽 {f.index})"] = cnt
        if plan_counts.unit_types:
            # 세대수: 모든 타입에 꼭 1개씩 있는 부호의 일람표 수량이 서로 같으면 그 값 (예: PW-2·PPW-1·PD-1 모두 58EA → 58세대)
            common = [c for c in set.intersection(*[set(v) for v in plan_counts.unit_types.values()])
                      if all(v[c] == 1 for v in plan_counts.unit_types.values())]
            vals = Counter(items[c].qty for c in common if c in items and items[c].qty)
            if vals:
                n, k = vals.most_common(1)[0]
                if k >= 2 and k >= 0.6 * sum(vals.values()):
                    plan_counts.unit_count = int(n)
                    plan_counts.unit_count_basis = ", ".join(f"{c} {items[c].qty:g}EA" for c in sorted(common) if c in items and items[c].qty == n)
            if plan_counts.unit_count:
                diag.append(f"세대 타입 평면도 {len(plan_counts.unit_types)}장 → 세대수 {plan_counts.unit_count} 추정"
                            f"(모든 타입에 1개씩 있는 부호의 일람표 수량: {plan_counts.unit_count_basis}); "
                            "일람표 수량이 없는 세대 안 부호는 세대수 × 타입별 개수로 보탬 (타입별 세대수는 알 수 없어 모든 타입에 있는 부호만)")
            else:
                diag.append(f"세대 타입 평면도 {len(plan_counts.unit_types)}장이 있으나 세대수를 정할 근거(일람표 수량)가 없음 → 세대 안 부호 수량은 확인 필요")
    plan_counts.positions = dict(plan_counts_pos)
    plan_counts.frame_counts = {fl: (f.index, c) for fl, (f, c, tg) in best.items()}
    plan_counts.plan_frames = [(f, fl, tg) for fl, (f, c, tg) in sorted(best.items())]
    # 쓴 평면도가 건물 층을 얼마나 덮나 (지붕층 부호도만 있는 현장처럼 일부만 있으면 평면도 집계를 일람표보다 앞세우지 않는다)
    all_floors = set()
    for f in kinds["plan"] + kinds["tagplan"]:
        for x in _title_floors(f):
            all_floors.add(x)
    used_floors = {x.split(" ")[-1] for fl in best for x in fl}        # '1동 RF' → 'RF' (동 접두 제거)
    plan_counts.plan_coverage = (len(used_floors) / len(all_floors)) if all_floors else (1.0 if used_floors else 0.0)
    plan_counts.all_floors = sorted(all_floors)
    plan_counts.used_floors = sorted(used_floors)
    # v46 (1): 평면도로 분류됐는데 제목에서 층을 못 읽은 장. 수량 집계(층별 평면도)에서 조용히 빠지므로 run.py 가 확인사항 맨 위에 올린다
    plan_counts.floorless_plans = []
    if FLOORLESS_PLAN_WARN:
        unit_ids = {id(f) for f in unit_fs}
        for f in kinds["plan"] + kinds["tagplan"]:
            if _title_floors(f):
                continue
            st_ = dict(_s2.STACKED)            # 부호 수만 세고, 겹친 글자 진단(STACKED)에는 흔적을 남기지 않는다
            try:
                n_tag = len(plan_tags(f, probe=True))
            except Exception:
                n_tag = None
            _s2.STACKED.clear()
            _s2.STACKED.update(st_)
            plan_counts.floorless_plans.append((f.title or "", f.index, getattr(f, "file", "") or "", n_tag,
                                                "세대 타입 평면도로 따로 씀" if id(f) in unit_ids else ""))
    if _s2.STACKED:
        diag.append("평면도에 같은 부호가 정확히 같은 자리에 겹쳐 그려진 것은 하나로 셈: "
                    + ", ".join(f"'{t}' {n}개" for (_, t), n in sorted(_s2.STACKED.items(), key=lambda kv: kv[0][1])[:8]))
    if all_floors and plan_counts.plan_coverage < 0.6:
        diag.append(f"평면도 집계가 전체 층의 {plan_counts.plan_coverage:.0%}만 덮음({len(used_floors)}/{len(all_floors)}층) → 수량은 일람표 우선")
    inspected = plan_counts.plan_frames + [(f, ("일람표",), ()) for f in kinds["schedule"]]
    for f, fl, _ in inspected:
        if getattr(f, "tag_direction", ""):
            msg = f"도곽 {f.index} {'/'.join(fl)} {f.tag_direction}"
            diag.append(msg)
            log(msg)
        for code, x, y, h, why in getattr(f, "tag_candidates", []):
            msg = f"창호 부호 후보 {code} (미합산) — {why}, 도곽 {f.index} {'/'.join(fl)} ({x:.1f}, {y:.1f})"
            diag.append(msg)
            log(msg)
    try:
        # v67 (a): 범례 견본·X2 근거 글, 제목 없는 장의 부호, 부호를 못 읽은 일람표 장, 평면도 부호 0, 묶음선 부호
        if _s67 is not None:
            _s67.finish(frames, kinds, list(items.values()), plan_counts, _adj, plan_tags, _title_floors, diag, log)
    except Exception as ex:
        log(f"  !! v67 도면 장 점검 실패(앞 버전대로 둠): {ex}")
    try:
        # v68: 일람표 칸의 부호 자리에 글이 있는데 부호로 못 읽은 것이 여럿이면 알린다(낯선 부호 양식)
        from . import sizecode as _sc
        pairs_ = [(f, _s2.find_tags(f, probe=True)) for f in kinds["schedule"]]
        miss_ = _sc.unread(pairs_, _s2.IGNORE_TYPES, _s2._pair_distance, _s2._enclosed, _s2._height) \
            if (tag_rules or {}).get("못읽은부호알림", True) else []   # 끄면 알림·감점이 함께 빠짐
        plan_counts.unread_codes = miss_
        if miss_:
            msg_ = (f"일람표의 부호 자리에 글이 있는데 부호로 못 읽은 것 {len(miss_)}개 → 그 창호는 결과에 없을 수 있음: "
                    + ", ".join(miss_[:12]) + (" …" if len(miss_) > 12 else ""))
            log("주의: " + msg_)
            diag.append(msg_)
            plan_counts.a67_reasons = list(getattr(plan_counts, "a67_reasons", None) or []) + [(5, msg_)]
        if plan_counts.size_units and plan_counts.size_units["qty"]:
            plan_counts.a67_reasons = list(getattr(plan_counts, "a67_reasons", None) or []) + [
                (2, f"부호가 크기로 된 양식: 세대 창호 {len(plan_counts.size_units['qty'])}부호의 수량은 "
                    + ("세대 평면도 × 세대수(확인 필요)" if any(v[0] is not None for v in plan_counts.size_units['qty'].values())
                       else "세대수를 정하지 못해 비움"))]
    except Exception as ex:
        log(f"  !! v68 못 읽은 부호 검사 실패: {ex}")
    if DUP_RULES.get("다른층같은자리") is not None:              # false 면 옮기지 않고 오기 의심만 알린다
        try:
            diag.extend(_pairing.move_by_spot(plan_counts, items, log=log, say_only=not DUP_RULES["다른층같은자리"]))
        except Exception as ex:
            log(f"  !! 다른 층 같은 자리 부호 옮기기 실패(앞 버전대로 둠): {ex}")
        try:
            diag.extend(_pairing.spot_suspects(plan_counts, items))
        except Exception as ex:
            log(f"  !! 다른 층 같은 자리 오기 의심 알림 실패(수량은 그대로): {ex}")
    if DUP_RULES.get("같은자리옮기기"):
        try:
            diag.extend(_pairing.move_same_place(plan_counts, items, log=log))
        except Exception as ex:
            log(f"  !! 같은 자리 부호 옮기기 실패(앞 버전대로 둠): {ex}")
    if DUP_RULES.get("방화문칸"):
        try:
            diag.extend(_pairing.link_fire_door(plan_counts, items, log=log))
        except Exception as ex:
            log(f"  !! 방화문 칸 잇기 실패(앞 버전대로 둠): {ex}")
    try:                                     # v68 P3: 같은 부호가 두 크기인 평면도 자리를 나눈다
        top_ = _dupsize.split(list(items.values()), plan_counts, {"부호짝": DUP_RULES}, log=log)
        plan_counts.a67_top = list(getattr(plan_counts, "a67_top", None) or []) + top_
        diag.extend(top_)
    except Exception as ex:
        log(f"  !! 같은 부호 두 크기의 자리 나누기 실패(앞 버전대로 둠): {ex}")
        top_ = _dupsize.hold_variants(list(items.values()), plan_counts, {"부호짝": DUP_RULES})
        plan_counts.a67_top = list(getattr(plan_counts, "a67_top", None) or []) + top_
        diag.extend(top_)
    try:                                     # v68: 크기가 둘인 부호는 평면도 창틀 폭을 재어 수량 줄을 정한다
        top_ = _varsize.apply(list(items.values()), plan_counts, {"부호짝": DUP_RULES}, log=log)
        plan_counts.a67_top = list(getattr(plan_counts, "a67_top", None) or []) + top_
        diag.extend(top_)
    except Exception as ex:
        log(f"  !! 크기 둘 부호의 창틀 폭 재기 실패(앞 버전대로 둠): {ex}")
    # v68: 두 크기로 나눈 자리(위)를 본 뒤에 층·자리를 맞춘다(먼저 하면 나누기가 층별 수와 달라 멈춘다)
    try:
        floors68.apply(items=list(items.values()), plan_counts=plan_counts, stated_re=_STATED_RE, stated_floors=_stated_floors, diag=diag,
                       titles=[f.title for f in kinds["plan"]])
    except Exception as ex:
        log(f"  !! v68 층·자리 개수 단계 실패(앞 버전대로 둠): {ex}")
    if other_top:
        plan_counts.a67_top = other_top + list(getattr(plan_counts, "a67_top", None) or [])
    # v68 b1: 일람표에서 종류를 하나도 못 읽은 평면도 부호를 알린다(takeoff/silent_drop.py). 짝짓기·층 맞춤이 끝난 뒤에 더한다
    from . import silent_drop as _sd
    if _sd.CFG["알림"]:
        try:
            used_ = [f for f, _, _ in plan_counts.plan_frames]
            rest_ = [f for f in kinds["tagplan"] + kinds["plan"] if not any(f is x for x in used_)]
            work_ = {id(f): _sd.read(f) for f in used_}
            unused_ = [(btag(t[0], bld(f)), t[1]) for f in rest_ for t in _sd.read(f)]
            if _s67 is not None:
                try:                                   # 범례 견본 부호는 여기서도 뺀다
                    work2_ = {k: list(v) for k, v in work_.items()}
                    _s67.adjust_plan_tags([f for f, _, _ in plan_counts.plan_frames], work2_)
                    work_ = work2_
                except Exception as ex:
                    log(f"  !! 못 읽은 종류 확인에서 범례 견본 빼기 실패 → 빼지 않고 봄: {ex}")
            per_ = []
            for f, fl, _ in plan_counts.plan_frames:
                is_tp = any(f is x for x in kinds["tagplan"]) or classify(f) == "tagplan"
                per_.append((is_tp, fl, [(btag(t[0], bld(f)), t[1], t[5]) for t in work_[id(f)]], [t.text for t in f.texts]))
            spec_ = {c for c, it in items.items() if getattr(it, "spec_only", False)}      # v70: 규격표에만 있는 부호
            drawn_ = {it.type for c, it in items.items() if c not in spec_}
            have_ = drawn_ | set(swaps) | (set(types) - ({items[c].type for c in spec_} - drawn_))      # 앞에서 읽은 종류는 이미 셌거나 다른 부호로 옮겨 셌다
            noted_ = {}
            door_list_ = any(getattr(it, "layout", "") == "doorlist" for it in items.values())
            rows_, warn_ = _sd.pick(per_, have_, door_list=door_list_, unused=unused_, noted=noted_)
            for c_ in spec_ & set(rows_):
                # v70: 규격표가 크기를 알려 줘도 평면도의 해당 층 글('2~9F : … AG-2')로 좁히는 것은 그대로
                plan_counts[c_].clear()
                plan_counts[c_].update(rows_[c_])
                if c_ in noted_:
                    plan_counts.floor_rule[c_] = f"평면도 글 '{noted_[c_]}' 대로 그 층만 셈(해당 층 확인 필요)"
            warn_ = {t_: {c: n for c, n in v.items() if c not in spec_} for t_, v in warn_.items()}
            warn_ = {t_: v for t_, v in warn_.items() if v}
            rows_ = {c: v for c, v in rows_.items() if c not in plan_counts and c not in items}
            if not _sd.CFG["줄추가"]:
                for c_, v_ in rows_.items():
                    warn_.setdefault(c_.split("·")[-1].split("-")[0], {})[c_] = sum(v_.values())
                rows_ = {}
            for code, fl_ in rows_.items():
                plan_counts[code].update(fl_)
                if code in noted_:
                    plan_counts.floor_rule[code] = f"평면도 글 '{noted_[code]}' 대로 그 층만 셈(해당 층 확인 필요)"
                elif len(fl_) > 1:
                    plan_counts.floor_rule[code] = "층 평면도 부호 × 그 장의 층수(해당 층 확인 필요)"
            plan_counts.silent_rows = set(rows_)
            msgs_ = _sd.messages(rows_, warn_)
            let_ = _sd.letter_message([(fl, getattr(f, "letter_codes", None)) for f, fl, _ in plan_counts.plan_frames], set(items))
            if let_:
                log("주의: " + let_)
                diag.append(let_)
                plan_counts.a67_top = [let_] + list(getattr(plan_counts, "a67_top", None) or [])
            if msgs_:
                for m_ in msgs_:
                    log("주의: " + m_)
                diag.extend(msgs_)
                plan_counts.a67_top = msgs_ + list(getattr(plan_counts, "a67_top", None) or [])
                plan_counts.a67_reasons = list(getattr(plan_counts, "a67_reasons", None) or []) + [(5, m_) for m_ in msgs_]
        except Exception as ex:
            log(f"  !! 일람표에 없는 종류의 평면도 부호 확인 실패(앞 버전대로 둠): {ex}")
    if _sd.CFG["일람표못읽은부호"]:
        try:                                    # v70: 일람표 장에 적혀 있는데 결과에 없는 부호(takeoff/unread70.py). 알리기만 한다
            from . import unread70
            loose_ = {id(f.file_loose_codes): f.file_loose_codes for f in frames if getattr(f, "file_loose_codes", None)}
            miss_, all_ = unread70.look(kinds["schedule"], loose_.values(), kinds["other"], set(items) | set(plan_counts), voids, bool(items))
            say_, big_ = unread70.message(miss_, all_)
            if say_:
                log(("주의: " if big_ else "진단: ") + say_)
                diag.append(say_)
                if big_:
                    plan_counts.a67_top = [say_] + list(getattr(plan_counts, "a67_top", None) or [])
                    plan_counts.a67_reasons = list(getattr(plan_counts, "a67_reasons", None) or []) + [(5, say_)]
        except Exception as ex:
            log(f"  !! 못 읽은 부호 확인 실패: {type(ex).__name__}: {ex}")
    try:                                        # v70: 패널 칸을 유리에서 뺄 창을 확인사항 맨 위에
        from . import panel70
        rules_ = {"일람표칸": sched_rules or {}}
        got_ = []
        for it in items.values():
            try:                                # 한 부호의 오류로 다른 부호의 알림까지 빠지지 않게
                v = panel70.cut(it, rules_)
            except Exception as ex:
                log(f"  !! 패널 칸 확인 실패({it.code}): {ex}")
                continue
            if v:
                got_.append((it.code, v))
        if got_:
            say_ = ("가로 창틀 없이 6m 를 넘는 칸이 있는 창(알루미늄 패널로 보고 유리 면적에서 뺌, 창호 면적·코킹은 그대로, 1개당): "
                    + ", ".join(f"{c} {v[0]:,.2f}㎡" if v[0] else f"{c} 못 가려 빼지 않음" for c, v in got_))
            log("주의: " + say_)
            plan_counts.a67_top = list(getattr(plan_counts, "a67_top", None) or []) + [say_]
    except Exception as ex:
        log(f"  !! 패널 칸 확인 실패(앞 버전대로 둠): {ex}")
    plan_counts.sched_frames = kinds["schedule"]
    plan_counts.diagnosis = diag
    plan_counts.elev_frames = kinds["elevation"]
    return frames, kinds, list(items.values()), plan_counts, used


def is_multistorey(it, per_floor, rules=None):
    """여러 층 평면에 반복 표기된 한 덩어리 창호(커튼월 등)인지. 기준은 rules["다층창호"]."""
    R = (rules or {}).get("다층창호", {"높이기준_mm": 4500, "항상종류": ["ACW", "CW", "SCW"], "항상종류_최소높이_mm": 3000})
    if it is None or len([f for f, n in per_floor.items() if n]) < 2:
        return False
    if getattr(it, "multistorey_evidence", None):
        # v41 (2026-12-01 사용자 결정): 일람표 그림에서 창틀 세로선이 중간 층 바닥선을 끊김 없이 지나가면
        # 높이 값과 상관없이 여러 층에 걸친 창이다 (L현장 CAW-2: 높이 칸은 맨 위 띠 3,700)
        return True
    if it.type in R.get("항상종류", []):
        # 커튼월 종류라도 작은 창(E현장 ACW-5 750×1,600 프로젝트창)은 층마다 따로 세는 보통 창
        h = it.height or 0
        return h == 0 or h >= R.get("항상종류_최소높이_mm", 3000)
    if any("비례로 높이" in n for n in getattr(it, "notes", [])):
        return False                # 그림 비례로 추정한 높이로는 다층 창호라 단정하지 않는다 (N현장 AW-2: 추정 4800 → 15개가 12개로 깎임)
    if getattr(it, "spec_only", False):
        return False                # v70: 규격표의 높이만으로는 층을 지나가는 창이라 하지 않는다(그림의 층 선이 없음)
    return (it.height or 0) >= R.get("높이기준_mm", 4500) and (it.width or 0) > 0


_STATED_RE = re.compile(r"\d+\s*개\s*소\s*\(\s*(지상\s*(\d{1,2})\s*(?:층)?\s*(?:[~\-]\s*(?:지상)?\s*(\d{1,2})\s*)?층)\s*[:)]")

_NOTE_PARITY = {}      # 부호 → ('even'|'odd'|'both', 주기 글): 그 부호 칸에 적힌 '해당층' 주기가 짝수층만/홀수층만인지


def _s2_find_tags(f):
    from . import schedule2 as _s2
    return _s2.find_tags(f, probe=True)


_FLOOR_NOTE_RE = re.compile(r"해당\s*층\s*[:：]")


def _alt_floor_notes(sched_frames):
    """일람표의 '*배연창 해당층 : 2F, 4F, …, 16F', '*완강기 해당층 : A-TYPE(3F, 5F, 7F, 9F)' 같은 주기에서
    짝수층만 적힌 것과 홀수층만 적힌 것을 모은다. 둘 다 있으면 도면이 '짝수층과 홀수층의 배치가 다르다'고 말하는 것이다.
    반환 (짝수층 주기 예, 홀수층 주기 예)"""
    ev, od = [], []
    _NOTE_PARITY.clear()
    for f in sched_frames:
        for t in f.texts:
            if not _FLOOR_NOTE_RE.search(t.text):
                continue
            body = t.text.split(":", 1)[-1] if ":" in t.text else t.text
            if "~" in body:
                continue                      # '3F~10F' 는 전 층
            ns = [int(x) for x in re.findall(r"(\d{1,2})\s*F", body)]
            if len(ns) < 3 or any(b_ - a_ != 2 for a_, b_ in zip(ns, ns[1:])):
                continue
            (ev if ns[0] % 2 == 0 else od).append(t.text.strip()[:60])
            # 그 주기가 어느 부호 칸의 것인지: 같은 줄(부호 글자 높이의 3배 안) 바로 왼쪽의 부호 태그
            try:
                if not hasattr(f, "_tags_cache"):
                    f._tags_cache = _s2_find_tags(f)
                tags = f._tags_cache
            except Exception:
                tags = []
            near = [(t.cx - g[3].cx, g) for g in tags if abs(g[3].cy - t.cy) <= 3 * max(g[3].y1 - g[3].y0, 1) and 0 <= t.cx - g[3].cx <= 40 * max(g[3].y1 - g[3].y0, 1)]
            if near:
                g = min(near, key=lambda z: z[0])[1]
                par = "even" if ns[0] % 2 == 0 else "odd"
                prev = _NOTE_PARITY.get(g[0])
                _NOTE_PARITY[g[0]] = (par, t.text.strip()[:60]) if prev is None or prev[0] == par else ("both", "")
    return ev, od


def _split_typical(best, sched_frames, diag):
    """기준층 평면도 한 장('4~17층')에 짝수층 배치와 홀수층 배치의 부호가 같이 찍힌 경우, 자리마다 '그 창이 있는 층'만 곱한다.
    도면 근거 세 가지가 모두 있을 때만 적용한다(하나라도 없으면 전 층으로 곱하고 '층별 적용 확인 필요'로 표시):
      ① 일람표에 짝수층만 적힌 '해당층' 주기와 홀수층만 적힌 주기가 둘 다 있다 (배치가 한 층 걸러 다르다는 도면의 말)
      ② 기준층 바로 아래 두 층(2층·3층)의 평면도가 따로 있고 서로 부호 구성이 다르다 (두 배치가 실제로 그려져 있다)
      ③ 기준층 도면의 태그가 자리마다 그 두 장 중 하나의 같은 부호 태그와 맞는다 (기준층 도면 = 두 배치를 한 장에 찍은 것)
    층수는 추정하지 않는다: 2층 배치에서 온 자리는 그 도면 범위의 짝수층, 3층 배치에서 온 자리는 홀수층에만 곱한다.
    반환 {층묶음: {ok, per: {부호: {층: 개수}}, why: {부호: 글}} 또는 {ok: False, suspect, flag}}"""
    out = {}
    ev, od = _alt_floor_notes(sched_frames)
    for fl, (f, c, tg) in best.items():
        nums = [re.fullmatch(r"(\d+)F", x) for x in fl]
        if len(fl) < 4 or not all(nums):
            continue
        ns = sorted(int(m.group(1)) for m in nums)
        if ns != list(range(ns[0], ns[-1] + 1)) or ns[0] < 3:
            continue
        A, B = best.get((f"{ns[0] - 2}F",)), best.get((f"{ns[0] - 1}F",))
        if not A or not B or A[1] == B[1]:
            continue
        tot = sum(c.values())
        if not tot or tot < 1.6 * max(sum(A[1].values()), sum(B[1].values())):
            continue
        # ③ 자리 맞추기: 기준층 태그마다 같은 부호의 2층/3층 태그 중 가장 가까운 것(도곽 안 상대 위치, 한 번씩만)
        def rel(fr_, t_):
            x0_, y0_ = fr_.bounds[0], fr_.bounds[1]
            return (t_[3].cx - x0_, t_[3].cy - y0_)
        pool = [(t_[0], rel(A[0], t_), "A") for t_ in A[2]] + [(t_[0], rel(B[0], t_), "B") for t_ in B[2]]
        hh = max((t_[3].y1 - t_[3].y0) for t_ in tg) if tg else 1
        lim = hh * 8                                   # 한 창에 두 부호를 나란히 찍느라 옆으로 밀린 거리까지
        cand = []
        for i, t_ in enumerate(tg):
            px, py = rel(f, t_)
            for j, (code_, (qx, qy), src) in enumerate(pool):
                if code_ == t_[0]:
                    d_ = abs(px - qx) + abs(py - qy)
                    if d_ <= lim:
                        cand.append((d_, i, j))
        cand.sort()
        src_of, used_j = {}, set()
        for d_, i, j in cand:
            if i in src_of or j in used_j:
                continue
            src_of[i] = pool[j][2]
            used_j.add(j)
        matched = len(src_of) / len(tg)
        # 2층·3층 평면도에 같은 부호가 없는 자리: 같은 창(바로 옆)에 찍힌 다른 부호가 한쪽 배치로 정해졌으면 이 부호는 반대쪽 배치다
        # (한 창에 두 부호가 나란히 찍힌 것은 한 층 걸러 번갈아 들어간다는 뜻. 2층만 그 자리 창이 다르거나 부호가 다르게 적힌 경우)
        partner_note = {}
        for i, t_ in enumerate(tg):
            if i in src_of:
                continue
            px, py = rel(f, t_)
            near_ = sorted((abs(px - rel(f, u)[0]) + abs(py - rel(f, u)[1]), j) for j, u in enumerate(tg)
                           if j != i and u[0] != t_[0] and j in src_of)
            if near_ and near_[0][0] <= lim and (len(near_) < 2 or near_[1][0] > near_[0][0] * 1.2):
                j = near_[0][1]
                partner_note[i] = tg[j][0]
        for i, pc in partner_note.items():
            j = next(j for j, u in enumerate(tg) if u[0] == pc and j in src_of and
                     abs(rel(f, tg[i])[0] - rel(f, u)[0]) + abs(rel(f, tg[i])[1] - rel(f, u)[1]) <= lim)
            src_of[i] = "B" if src_of[j] == "A" else "A"
        names = f"{ns[0] - 2}층·{ns[0] - 1}층"
        both_ = floors68.same_on_both(f, tg, A, B, src_of, lim, _NOTE_PARITY, diag) if ev and od else set()
        for i in both_:
            src_of[i] = "AB"                           # v68: 2층·3층 양쪽 같은 자리, 짝 부호 없음 → 전 층
        if matched < 0.9:
            continue                                   # 두 배치를 겹친 도면이 아니다: 평소대로 전 층
        if not (ev and od):
            sus = {t_[0] for t_ in tg}
            out[fl] = {"ok": False, "suspect": sus,
                       "flag": f"층별 적용 확인 필요: '{f.title}' 의 태그 {matched:.0%} 가 {names} 평면도의 태그와 자리가 맞아 두 층 배치를 한 장에 찍은 것으로 보이나, "
                               f"일람표에서 짝수층/홀수층 '해당층' 주기를 찾지 못해 전 층({len(ns)}개 층)으로 곱함"}
            diag.append(out[fl]["flag"])
            continue
        even_src = "A" if (ns[0] - 2) % 2 == 0 else "B"
        per, why = {}, {}
        n_even = [n for n in ns if n % 2 == 0]
        n_odd = [n for n in ns if n % 2 == 1]
        cnt = defaultdict(lambda: Counter())
        by_partner = Counter()
        for i, t_ in enumerate(tg):
            cnt[t_[0]][src_of.get(i, "?")] += 1
            if i in partner_note:
                by_partner[t_[0]] += 1
        for code, k in cnt.items():
            ke, ko, ku, kb = k[even_src], k["B" if even_src == "A" else "A"], k["?"], k["AB"]
            np_ = _NOTE_PARITY.get(code)
            by_note = f" (이 중 {by_partner[code]}곳은 2층·3층 평면도에 같은 부호가 없어, 같은 창에 나란히 찍힌 부호의 반대쪽 배치로 정함 → 확인)" if by_partner.get(code) else ""
            if ku and np_ and np_[0] in ("even", "odd"):
                # 2층·3층 평면도에는 없는 부호지만 일람표의 그 부호 칸에 '해당층' 주기가 있다 → 그 주기의 짝·홀 층에만 곱한다
                if np_[0] == "even":
                    ke += ku
                else:
                    ko += ku
                by_note += f" (이 중 {ku}곳은 일람표 그 부호 칸의 주기 '{np_[1]}' 로 정함)"
                ku = 0
            d = {}
            for n in ns:
                d[f"{n}F"] = (ke if n % 2 == 0 else ko) + ku + kb  # 자리도 주기도 없는 태그는 전 층
            if kb:
                by_note += f" + {kb}곳은 2층·3층 평면도 둘 다 같은 자리에 같은 부호이고 짝 부호가 없어 전 층({len(ns)}개)"

            per[code] = d
            why[code] = (f"'{f.title}' 에 {sum(k.values())}곳: 짝수층 배치({ns[0] - 2 if even_src == 'A' else ns[0] - 1}층 평면도와 같은 자리) {ke}곳 × {len(n_even)}개 층"
                         f" + 홀수층 배치 {ko}곳 × {len(n_odd)}개 층{by_note}" + (f" + 층별 적용 확인 필요: 2층·3층 평면도와 자리가 안 맞고 주기도 없는 {ku}곳은 전 층({len(ns)}개)으로 곱함" if ku else "")
                         + f" — 근거: 일람표 주기 '{ev[0]}' / '{od[0]}', {names} 평면도")
        out[fl] = {"ok": True, "per": per, "why": why}
        diag.append(f"'{f.title}' 는 짝수층 배치와 홀수층 배치의 부호를 한 장에 찍은 도면: 태그 {len(tg)}개 중 {len(src_of)}개가 {names} 평면도의 같은 부호와 자리가 맞음. "
                    f"자리마다 그 창이 있는 층만 곱함(짝수층 {len(n_even)}개, 홀수층 {len(n_odd)}개). 근거: 일람표 주기 '{ev[0]}', '{od[0]}'"
                    + (f"; 자리를 못 맞춘 태그 {len(tg) - len(src_of)}개는 전 층으로 곱함 → 확인" if len(src_of) < len(tg) else ""))
    return out


# L현장식: '지상1층 외부창호(108,116호) = 2EA', '지상3~9층 외부창호(각 층6,7호) = 1EA'
_STATED_RE2 = re.compile(r"(지상\s*(\d{1,2})\s*(?:~\s*(?:지상)?\s*(\d{1,2})\s*)?층)\s*(?:외부|내부)?\s*(?:창호|출입구)[^=]{0,60}=\s*\d+\s*EA")


def _stated_floors(it):
    """일람표 칸의 'N개소 (지상17층 : 기계주차)', '(지상3~17층:복도)', '(지상1~지상17층 : …)' → ('지상17층', {층})
    지상 한 층 또는 한 범위로 분명히 적힌 것만 읽는다(쉼표로 여러 곳, 지하 섞임 등은 읽지 않음)."""
    if it is None:
        return None
    txt = " ".join(x for x in (it.location, getattr(it, "spec_text", ""), it.frame, it.name) if x)
    m = _STATED_RE.search(txt) or _STATED_RE2.search(txt)
    if not m:
        return None
    a = int(m.group(2)); b = int(m.group(3) or a)
    return re.sub(r"\s", "", m.group(1)), {f"{i}F" for i in range(min(a, b), max(a, b) + 1)}


def other_floor_door(items, cur, it):
    """v67 (x_m): 두 장의 문일람표에 같은 번호가 겹치지 않는 층으로 적혔으면 겹침이 아니다 → it 을 '부호(2)' 로 바꿔 따로 센다.
    반환: it 과 겹쳐 볼 앞의 것(따로 세면 None)."""
    fa, fb = getattr(cur, "door_floors", None), getattr(it, "door_floors", None)
    if cur is None or not fa or not fb or cur.sheet == it.sheet:
        return cur
    base, n, used, q = it.code, 1, set(), cur
    while q is not None and getattr(q, "door_floors", None):
        used |= q.door_floors
        n += 1
        q = items.get(f"{base}({n})")
    if used & fb:
        return cur
    it.code = f"{base}({n})"
    it.notes.append(f"번호 {base} 가 다른 층의 문일람표에도 있음 → {it.code} 로 따로 셈, 확인")
    return None


def _rename_code(a, b, plan_counts, pos, best):
    """v68: 평면도 표기 a 를 일람표 부호 b 로 이을 때 장별 수·태그, 좌표, 층 배수, 두 번째 집계도 b 로."""
    for _, c, tg in best.values():
        if a in c:
            c[b] += c.pop(a)
            tg[:] = [(b,) + tuple(t[1:]) if t[0] == a else t for t in tg]
    if a in pos:
        pos[b] = list(pos.get(b, [])) + pos.pop(a)
    if a in plan_counts.code_mult:
        plan_counts.code_mult.setdefault(b, set()).update(plan_counts.code_mult.pop(a))
    alt = getattr(plan_counts, "alt", None)
    if alt is not None and a in alt:
        alt[b] += alt.pop(a)
    if a in plan_counts.floor_rule:
        plan_counts.floor_rule[b] = "; ".join(x for x in (plan_counts.floor_rule.get(b), plan_counts.floor_rule.pop(a)) if x)


def final_quantities(items, plan_counts, rules=None):
    """부호별 (최종수량, 근거, 일람표수량, 평면도수량)."""
    out = {}
    elev = getattr(plan_counts, "elev", {}) or {}
    size_q = (getattr(plan_counts, "size_units", None) or {}).get("qty", {})      # v68 크기부호
    codes = set(i.code for i in items) | set(plan_counts) | set(size_q)
    by = {i.code: i for i in items}
    # 평면도 집계의 건강도: 일람표 수량과 평면도 집계가 둘 다 있는 부호 중 일치 비율
    both = [(i.qty, sum(plan_counts.get(i.code, Counter()).values())) for i in items
            if i.qty is not None and sum(plan_counts.get(i.code, Counter()).values())]
    agree_d = len(both)
    agree_n = sum(1 for a, b in both if a == b)
    agree_rate = (agree_n / agree_d) if agree_d >= 4 else None
    review_notes = {}
    for c in codes:
        it = by.get(c)
        sq = it.qty if it else None
        per = plan_counts.get(c, Counter())
        if getattr(it, "dup_unresolved", None):           # v68 P3
            out[c] = (None, it.dup_unresolved, sq, sum(per.values()) or None)
            continue
        pq = sum(per.values()) or None
        if c in getattr(plan_counts, "tall_cand", {}):
            out[c] = (None, f"수량 확인 필요: 층마다 찍힌 {pq}곳은 층을 꿰는 긴 창 하나일 수 있어 수량으로 내지 않음 — {plan_counts.tall_cand[c]}", sq, pq)
            continue
        a_ = getattr(plan_counts, "cross_cand", {}).get(c)
        if a_ and not pq and c not in size_q:
            out[c] = (None, f"수량 확인 필요: 평면도의 {a_} {sum(plan_counts.get(a_, {}).values())}곳(그 줄에 셈)과 같은 창일 수 있어 두 번 세지 않게 비움"
                      + (f"; 일람표 개수 {sq:g}" if sq is not None else ""), sq, pq)
            continue
        E = elev.get(c)
        if c in size_q:
            n_, basis_ = size_q[c]
            from . import sizecode as _sc1
            # 종류 글만 다른 평면도 부호(a_, 제 줄에 셈)도 층 평면도에 찍힌 것이다
            pq = (pq or 0) + _sc1.floor_hits(getattr(plan_counts, "size_units", None), plan_counts, c) \
                + sum(plan_counts.get(a_, {}).values()) or None
            if pq:      # 층 평면도에도 찍혀 있으면 겹치는지 알 수 없다
                out[c] = (None, f"수량 확인 필요: 층 평면도에도 {pq}곳 — 세대 평면도 몫({basis_})과 겹치는지 확인", sq, pq)
            else:
                out[c] = (n_, basis_, sq, n_)
            continue
        # v67 (x_h): 입면도에는 부호가 없어 수가 같아도 '후보' 일 뿐이다. 모양으로 부호를 구별할 수 없으면(부호별 검산 못 함) 입면도를 적지 않는다
        _pf = getattr(it, "elev_profile", None)
        cannot = isinstance(_pf, dict) and _pf.get("status") == "판정함" and _pf.get("distinct") is False
        try:
            # v67 (a4·a7·묶음선): 지운 칸, 크기를 못 읽은 커튼월, 묶음선 부호 (sheets67.quantity_override, 해당 없으면 None)
            from . import sheets67 as _s67
            _ov = _s67.quantity_override(c, it, sq, pq, per, E, plan_counts, rules, review_notes)
        except Exception:
            _ov = None
        if _ov is not None:
            out[c] = _ov
            continue
        if E and pq:
            if sq is not None and pq == E and sq != pq:
                out[c] = (E, f"평면도 집계 (일람표 {sq:g}개소와 다름)" if cannot else f"평면도·입면도 모두 {E}개 (일람표 {sq:g} 표기 오류 의심)", sq, pq)
                continue
            if sq is None and E == pq:
                out[c] = (pq, "평면도 집계" if cannot else f"평면도 집계 (입면도 후보 {E}곳)", sq, pq)
                continue
            single = plan_counts.code_mult.get(c, set()) == {1}
            floors = [n for n in per.values() if n]
            # v68: 높이가 한 층보다 낮은 문은 층을 꿰지 않는다(지하 문 900×1,800 이 두 층에 하나씩인데 입면 모양 1곳으로 1개가 되던 것).
            # 창은 계단참 창처럼 낮아도 두 층 평면에 걸쳐 보일 수 있어 앞 동작 그대로 둔다
            from .schedule2 import DOOR_TYPES as _DT
            low_ = ((rules or {}).get("부호짝") or {}).get("낮은문_여러층아님") and _DT.search(getattr(it, "type", "") or "") \
                and getattr(it, "height", None) and it.height < ((rules or {}).get("다층창호") or {}).get("항상종류_최소높이_mm", 3000)
            if sq is None and E < pq and single and len(floors) >= 2 and all(n == E for n in floors) and not low_:
                out[c] = (E, f"다층 연속창호: 평면도 {len(floors)}개 층에 같은 개수({E})로 반복 표기, 입면도 {E}개 채택", sq, pq)
                continue
        if E and not pq and sq is None and re.search(r"\(\d+\)$", c) and ((rules or {}).get("일람표칸") or {}).get("둘째크기줄수량비움"):
            # v67 x: 같은 부호의 둘째 크기 줄 — 평면도 부호는 첫 줄에서 이미 셌다. 입면도 모양 일치로 한 번 더 세지 않는다(U현장 PW-1B(2))
            base_ = re.sub(r"\(\d+\)$", "", c)
            n_ = sum((plan_counts.get(base_) or {}).values())
            if n_ and by.get(base_) is not None:      # 첫 줄이 목록에 없으면 앞 동작(부호 수가 어느 줄에도 안 남는 것을 막음)
                out[c] = (None, f"수량 없음: 같은 부호 {base_} 가 크기 두 가지 — 평면도 부호 {n_}곳은 어느 크기인지 몰라 {base_} 줄에 셈(입면도 모양 일치 {E}개는 더하지 않음). 두 줄 모두 확인", sq, pq)
                w_ = f"평면도 부호 {n_}곳에는 {c} 크기가 섞였을 수 있음 → 확인"
                if w_ not in by[base_].notes:
                    by[base_].notes.append(w_)
                continue
        lq = getattr(it, "label_qty", None)                            # v68 P3
        if E and not pq and sq is None and lq and lq != E and ((rules or {}).get("부호짝") or {}).get("입면추정제한"):
            out[c] = (None, f"수량 없음 — 입면도 모양 일치 {E}개는 일람표 개수 {lq:g} 와 달라 수량으로 올리지 않음(후보), 확인", sq, pq)
            continue
        if E and not pq and sq is None and not lq and ((rules or {}).get("부호짝") or {}).get("입면추정제한") \
                and getattr(it, "width", None) and getattr(it, "height", None):
            from .schedule2 import DOOR_TYPES
            twin = [x.code for x in by.values() if x.code != c and getattr(x, "width", None) and getattr(x, "height", None)
                    and abs(x.width - it.width) <= 0.03 * it.width and abs(x.height - it.height) <= 0.03 * it.height
                    and not (((rules or {}).get("부호짝") or {}).get("입면추정제한_실내문제외") and not DOOR_TYPES.search(getattr(it, "type", ""))
                             and getattr(x, "type", "") == "WD")]      # 목문만: 다른 문은 외벽 입면도에 보일 수 있다
            if twin:                         # v68: 크기가 같은 다른 부호가 있으면 입면도 모양으로 부호를 가를 수 없다
                out[c] = (None, f"수량 없음 — 입면도 모양 일치 {E}개는 크기가 같은 {', '.join(sorted(twin)[:4])} 와 가를 수 없어 수량으로 올리지 않음(후보), 확인", sq, pq)
                continue
        if E and not pq and sq is None:
            # 입면도 모양 일치만으로 세는 것은 추정이다. 터무니없이 많으면(격자 창을 모두 센 경우) 수량 없음으로 둔다
            if E > 30:
                out[c] = (None, f"수량 없음 (입면도 모양 일치 {E}개는 믿을 수 없어 버림: 일람표·평면도에 수량 표기 없음)", sq, pq)
            else:
                out[c] = (E, f"입면도 모양 일치 {E}개 (평면도에 부호 없음 → 추정, 확인 필요)", sq, pq)
            continue
        if pq and is_multistorey(it, per, rules):
            try:                                 # v67 b1 (가): 여러 층에 걸친 창인데 읽은 높이가 층 수에 못 미치면 표시(size_v67.storey_short)
                from .size_v67 import storey_short
                storey_short(it, per, rules)
            except Exception:
                pass
            pq_raw = pq
            # 도곽 하나에 찍힌 개수의 최댓값(여러 층 대표 도면도 곱하지 않음)
            fc = getattr(plan_counts, "frame_counts", {})
            per_frame = [cnt.get(c, 0) for _, (idx, cnt) in fc.items()]
            pq = max(per_frame) if per_frame and max(per_frame) else max(per.values())
            sfx = ""
            ev_ = getattr(it, "multistorey_evidence", None)
            if ev_:
                sfx += f" [여러 층 근거: {ev_}]"
            if getattr(it, "fold_marks", 0) and pq >= 2:
                # 꺾인 커튼월의 여러 면에 부호가 따로 찍힌 것일 수 있다. 자동으로 묶지 않고 표시만 한다 (v41)
                # v42(검토자 검토 2026-12-04): 잠정 수량과 그 개수가 찍힌 층을 수량 바로 옆 글에 적는다. 수량·분기는 그대로
                fl_ = sorted((f for f, n in per.items() if n == pq), key=str)
                if not fl_:
                    fl_ = [k for k, (idx, cnt) in fc.items() if cnt.get(c, 0) == pq][:1]
                where_ = (str(fl_[0]) if fl_ else "한 층") + ("" if fl_ and len(fl_) == 1 else (f" 외 {len(fl_) - 1}개 층" if fl_ else ""))
                it.fold_warn = f"꺾인 커튼월: 잠정 {pq}개 · {where_}에 같은 부호가 {pq}곳 찍힘(일람표 그림은 꺾인 한 짝). 한 짝의 여러 면인지 확인"
                sfx += f" [{it.fold_warn}]"
            if sq is None:
                out[c] = (pq, f"평면도 집계(다층 연속창호: 층마다 반복 표기 {pq_raw}개 → 층당 최대 {pq}개)" + sfx, sq, pq_raw)
                continue
            # 회사 기준: 수량의 기준은 평면도. 여러 층에 걸친 한 덩어리는 층마다 다시 찍히므로 한 층에 찍힌 자리 수(층당 최대)가 평면도에서 센 값이다.
            # 일람표 개수로 덮어쓰지 않고, 다르면 표시한다.
            eq_m = re.search(r"(\S[^=]{0,60})=\s*(\d+)\s*EA", getattr(it, "spec_text", "") or "")
            if eq_m and sq is not None and int(eq_m.group(2)) == sq and pq != sq:
                # 일람표 칸에 '지상3~9층 외부창호(각 층1,2,3,4,5호) = 1EA' 처럼 "이 범위 전체가 1개"라고 글로 적혀 있다.
                # 평면도의 태그는 그 범위의 호실·층마다 다시 찍힌 것이므로 태그 수가 개수가 아니다 (L현장 ACW-11: 태그 32개 = 1EA)
                out[c] = (sq, f"일람표 글 '{eq_m.group(0).strip()[:60]}' — 이 범위 전체가 {sq:g}개. 평면도 태그 {pq_raw}개는 호실·층마다 반복 표기 → 입면도에서 확인" + sfx, sq, pq_raw)
            elif sq == pq:
                out[c] = (pq, f"평면도 집계 = 일람표 (여러 층에 걸친 창: {len([1 for n in per.values() if n])}개 층에 반복 표기, 한 층에 {pq}곳)" + sfx, sq, pq_raw)
            else:
                out[c] = (pq, f"평면도 집계 (여러 층에 걸친 창: 한 층에 최대 {pq}곳 찍힘, 반복 표기 합 {pq_raw}; 일람표 {sq:g}개소와 다름 → 입면도에서 확인)" + sfx, sq, pq_raw)
            continue
        # 세대 타입 평면도에 있는 부호: 일람표 수량이 없으면 (코어 평면도 집계) + 세대수 × 타입별 개수
        ut = getattr(plan_counts, "unit_types", {}) or {}
        N = getattr(plan_counts, "unit_count", None)
        if ut and sq is None and any(c in v for v in ut.values()):
            per_type = [v.get(c, 0) for v in ut.values()]
            if N and all(per_type) and len(set(per_type)) == 1:
                add = N * per_type[0]
                tot = (pq or 0) + add
                out[c] = (tot, f"세대 {N}×{per_type[0]}개={add}" + (f" + 층 평면도 {pq}개" if pq else "") + " (세대 타입 평면도 기준, 확인 필요)", sq, pq)
            else:
                out[c] = (pq, f"수량 확인 필요: 세대 타입 평면도 일부에만 있음({'/'.join(str(x) for x in per_type)}개) → 타입별 세대수를 몰라 못 셈"
                          + (f"; 층 평면도 {pq}개만" if pq else ""), sq, pq)
            continue
        base = c.split("(")[0]
        if sq is not None and base in getattr(plan_counts, "dup_codes", set()):
            # 같은 부호가 다른 크기로 여럿이면 평면도 태그를 나눠 줄 수 없다 → 일람표 수량으로
            out[c] = (sq, f"일람표 (부호 중복이라 평면도 태그 {pq or 0}개를 나눌 수 없음 → 확인)", sq, pq)
            continue
        if sq is not None and pq is not None:
            stated = _stated_floors(it) if sq != pq else None
            if False:
                pass
            elif sq == pq:
                out[c] = (sq, "일람표=평면도", sq, pq)
            else:
                # 둘이 다를 때 (rules.json '수량우선'):
                #  '평면도'(기본) — 평면도 집계가 더 많을 때만 평면도를 쓴다(도면에 실제로 그려진 개수). 평면도가 더 적으면 태그 누락일 수 있어 일람표.
                #     단, 평면도 집계 자체가 믿을 만할 때만: 층의 60% 이상을 덮고, 일람표와 비교되는 부호의 절반 이상이 일치할 때.
                #     (P현장: 부호도를 지붕층 한 장으로 잘못 세어 5/16만 일치했는데도 일람표를 덮어쓰던 것을 막는다)
                #  '일람표' — 항상 일람표.
                pref = (rules or {}).get("수량우선", "평면도")
                why = ""
                if getattr(plan_counts, "plan_coverage", 1.0) < 0.6:
                    pref, why = "일람표", "평면도가 일부 층만 있음"
                elif agree_rate is not None and agree_rate < 0.5:
                    pref, why = "일람표", f"평면도 집계가 일람표와 {agree_n}/{agree_d}부호만 일치 → 평면도 집계를 믿기 어려움"
                # 회사 기준(2026-11-14): 수량의 기준은 평면도 집계. 일람표 개수가 더 많아도 덮어쓰지 않고 표시만 한다
                # (설계를 바꾸고 일람표 개수를 안 고치는 일이 많다). 평면도 집계 자체가 성립하지 않는 위 두 경우만 일람표.
                if pref == "일람표":
                    out[c] = (sq, f"일람표 우선(평면도 {pq:g}개와 다름{': ' + why if why else ''} → 확인)", sq, pq)
                elif E and E == pq:
                    out[c] = (pq, f"평면도 집계 (일람표 {sq:g}개소와 다름{'' if cannot else f', 입면도 후보 {E}곳'})", sq, pq)
                else:
                    loc = ""
                    if stated:
                        in_st = sum(n for fl_, n in per.items() if fl_ in stated[1])
                        if in_st != pq:
                          loc = f"; 일람표 위치는 '{stated[0]}' 뿐인데 평면도에는 {len([1 for n in per.values() if n])}개 층에 찍혀 있음(그 층만 세면 {in_st})"
                    out[c] = (pq, f"평면도 집계 (일람표 {sq:g}개소와 다름{loc} → {'입면도 ' + str(E) + '개, ' if E else ''}확인)", sq, pq)
        elif sq is not None:
            out[c] = (sq, "일람표", sq, pq)
        elif pq is not None:
            out[c] = (pq, "평면도 집계", sq, pq)
        else:
            out[c] = (None, "수량 없음", sq, pq)
    # 입면도 검산·여러 층 판정 등 기존 근거가 정해진 뒤에만 확인 글을 덧붙인다.
    for c, note in review_notes.items():
        q, basis, sq, pq = out[c]
        out[c] = (q, f"{basis}; {note}", sq, pq)
    return out
