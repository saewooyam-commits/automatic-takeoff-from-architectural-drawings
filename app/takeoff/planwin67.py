"""v67 갈래 a (a11): 층 평면도에 부호 글자 없이 창 그림만 있는 세대 창의 수량.

세대 안 창은 층 평면도에 부호가 없고 세대 형(TYPE) 평면도에만 부호가 있다. 층 평면도에는 세대마다 형 이름 글자(A-Type)와
창 레이어로 그린 창 그림이 있다. 아래 네 가지가 다 맞을 때만 층 평면도에서 센 수를 쓴다.
  ① 그 부호가 층 평면도에는 부호 글자로 없다(세대 형 평면도에만 있음)
  ② 형 이름 글자가 있는 층 평면도 장마다 창 레이어 선이 있다
  ③ 창 그림의 폭(창 레이어 선 묶음의 긴 변)이 그런 부호들의 일람표 폭 가운데 하나에만 맞는다(1% 안)
  ④ 장마다, 부호마다: (형 이름 글자 수 × 그 형 평면도의 부호 수)의 합 = 그 폭의 창 그림 수
하나라도 모자라면 수량은 앞 버전대로 두고 `층 평면도에 그려진 창 N곳, 일람표 M개` 표시만 낸다.
스위치: rules.json 도면장.층평면도창그림 (끄면 v66 과 같음). 한 현장에서만 확인한 방법이다.
"""
import re
from collections import Counter, defaultdict

WIN_LAYER_RE = re.compile(r"(^|[$|_\-])WIN$", re.I)                  # 창 레이어 이름: IN-WIN, 004-WIN, xref-unit plan$0$WIN
TYPE_TITLE_RE = re.compile(r"^\s*\"?([A-Z]\d?)\"?\s*-?\s*(?:TYPE|타입)\b", re.I)      # 형 평면도의 소제목: A-TYPE 창호 평면도
TYPE_LABEL_RE = re.compile(r"^\s*([A-Z]\d?)\s*-?\s*(?:TYPE|타입)\s*$", re.I)          # 층 평면도의 세대 형 글자: A-Type
WIDTH_TOL = 0.01          # 창 그림 폭과 일람표 폭의 허용 차(비율)
GAP = 30.0                # 한 창으로 묶을 선 사이 거리(도면 단위 mm)
MIN_W, MAX_W = 300.0, 20000.0

STORE = {}                # DXF 경로 → 창 레이어 선 목록 [(x0, y0, x1, y1) …]  (dxf_source.load_dxf 가 keep 을 부른다)


def keep(sh, rec):
    """dxf_source.load_dxf 끝에서: 이 파일의 선 가운데 창 레이어 것만 따로 남긴다. 다른 목록은 건드리지 않는다."""
    src = getattr(sh, "source", None)
    if not src or not rec:
        return
    if not any(L and WIN_LAYER_RE.search(L) for L in set(rec.values())):
        return
    got = []
    for q in sh.segments:
        L = rec.get(q)
        if L and WIN_LAYER_RE.search(L):
            got.append(tuple(q[:4]))
    if got:
        STORE[src] = got


def clusters(segs, gap=GAP):
    """선들을 가까운 것끼리 묶는다(경계 상자가 gap 안에서 겹치면 한 묶음). 반환 [(x0, y0, x1, y1, 선 수) …]"""
    B = [(min(q[0], q[2]), min(q[1], q[3]), max(q[0], q[2]), max(q[1], q[3])) for q in segs]
    par = list(range(len(B)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    cell = 2000.0
    G = defaultdict(list)
    for i, b in enumerate(B):
        for a in range(int((b[0] - gap) // cell), int((b[2] + gap) // cell) + 1):
            for c in range(int((b[1] - gap) // cell), int((b[3] + gap) // cell) + 1):
                for j in G[a, c]:
                    q = B[j]
                    if b[0] - gap <= q[2] and q[0] - gap <= b[2] and b[1] - gap <= q[3] and q[1] - gap <= b[3]:
                        ri, rj = find(i), find(j)
                        if ri != rj:
                            par[ri] = rj
                G[a, c].append(i)
    O = {}
    for i, b in enumerate(B):
        r = find(i)
        o = O.setdefault(r, [1e18, 1e18, -1e18, -1e18, 0])
        o[0] = min(o[0], b[0]); o[1] = min(o[1], b[1]); o[2] = max(o[2], b[2]); o[3] = max(o[3], b[3]); o[4] += 1
    return [tuple(o) for o in O.values()]


def frame_windows(f):
    """도곽 안 창 레이어 선 묶음의 긴 변 목록. 창 레이어 정보가 없으면 None."""
    segs = STORE.get(getattr(f, "source", None))
    if segs is None:
        return None
    b = f.bounds
    mine = [q for q in segs if b[0] <= min(q[0], q[2]) and max(q[0], q[2]) <= b[2] and b[1] <= min(q[1], q[3]) and max(q[1], q[3]) <= b[3]]
    out = []
    for o in clusters(mine):
        w = max(o[2] - o[0], o[3] - o[1])
        if MIN_W <= w <= MAX_W:
            out.append(w)
    return out


def type_plan_counts(frames, plan_ids, plan_tags):
    """세대 형 평면도에서 {형: Counter(부호)}. 한 장에 형 여럿이 나란히 그려져 있으면 소제목의 가로 자리로 나눈다.
    반환 (사전, 못 쓴 까닭 또는 "")."""
    out = {}
    for f in frames:
        if id(f) in plan_ids:
            continue
        subs = []
        for t in f.texts:
            m = TYPE_TITLE_RE.match(t.text or "")
            if m and re.search(r"평면도", t.text or ""):
                subs.append((t.cx, t.cy, max(getattr(t, "size", 0) or 0, 1.0), m.group(1).upper()))
        if not subs:
            continue
        try:
            tags = list(plan_tags(f))
        except Exception:
            continue
        if not tags:
            continue
        subs.sort()
        names = [s[3] for s in subs]
        if len(set(names)) != len(names):
            return {}, "세대 형 평면도 한 장에 같은 형 제목이 두 번 있음"
        if len(subs) > 1 and max(s[1] for s in subs) - min(s[1] for s in subs) > 3 * max(s[2] for s in subs):
            return {}, "세대 형 평면도의 형 제목이 한 줄에 나란하지 않아 부호를 형별로 나누지 못함"
        cuts = [(subs[i][0] + subs[i + 1][0]) / 2 for i in range(len(subs) - 1)]
        got = {n: Counter() for n in names}
        for g in tags:
            x = (g[3].cx + g[4].cx) / 2
            k = sum(1 for c in cuts if x > c)
            got[names[k]][g[0]] += 1
        for n, c in got.items():
            if n in out and out[n] != c:
                return {}, f"세대 형 평면도 두 장의 {n} 형 부호 수가 서로 다름"
            out[n] = c
    return out, ""


def _labels(f):
    """층 평면도의 세대 형 글자 수 Counter(형). 글자 크기가 가장 흔한 무리만 센다: 다른 크기의 글자는 형마다 한 번씩만 있으면
    범례(형 목록)로 보고 빼고, 그렇지 않으면 가릴 수 없으므로 '?' 열쇠를 넣어 알린다."""
    groups = defaultdict(Counter)
    for t in f.texts:
        m = TYPE_LABEL_RE.match(t.text or "")
        if m:
            groups[round(float(getattr(t, "size", 0) or 0), 1)][m.group(1).upper()] += 1
    if not groups:
        return Counter()
    main = max(groups, key=lambda k: sum(groups[k].values()))
    c = Counter(groups[main])
    for k, g in groups.items():
        if k != main and (max(g.values()) > 1 or abs(k - main) <= 0.05 * max(main, 1e-9)):
            c["?"] += sum(g.values())
    return c


def evaluate(frames, items, plan_counts, plan_tags, title_floors):
    """반환 {부호: {"qty": 수 또는 None, "note": 글, "drawn": 그려진 창 수 또는 None}}. 해당 없으면 {}.
    세대 형 글자는 창호평면도가 아니라 같은 층의 일반 평면도에 있을 수 있으므로, 층을 읽은 모든 장에서 찾는다."""
    entries = list(getattr(plan_counts, "plan_frames", None) or [])
    if not entries:
        return {}
    plan_ids = {id(f) for f, fl, tg in entries}
    tag_frame = {}                                        # 층 → 부호를 센 평면도 장 (층은 한 장에 여럿일 수 있고 '1동 3F' 처럼 동이 붙을 수 있다)
    for f, fl, tg in entries:
        for x in ([fl] if isinstance(fl, str) else list(fl or ())):
            tag_frame.setdefault(str(x), f)
            tag_frame.setdefault(str(x).split(" ")[-1], f)
    by_floor = defaultdict(list)                          # 층 → 세대 형 글자가 있는 장 [(장, 글자 수)]
    lab_ids = set()
    for f in frames:
        try:
            fls = list(title_floors(f) or [])
        except Exception:
            fls = []
        if not fls:
            continue
        c = _labels(f)
        if not c:
            continue
        lab_ids.add(id(f))
        for fl in fls:
            by_floor[fl].append((f, c))
    if not by_floor:
        return {}
    types, why = type_plan_counts(frames, plan_ids | lab_ids, plan_tags)
    if not types:
        return {}
    by_code = {it.code: it for it in items if getattr(it, "layout", "") != "doorlist"}
    tagged = lambda c: sum((plan_counts.get(c) or {}).values()) > 0
    from .schedule2 import DOOR_TYPES
    is_door = lambda c: bool(DOOR_TYPES.search(c.split("·")[-1].split("-")[0]))      # 문은 창 레이어에 그리지 않으므로 보지 않는다
    cand = sorted({c for cnt in types.values() for c in cnt if c in by_code and not tagged(c) and by_code[c].width and not is_door(c)})
    if not cand:
        return {}
    res = {c: {"qty": None, "note": "", "drawn": None} for c in cand}

    def fail(msg, drawn=None):
        for c in cand:
            it = by_code[c]
            d = (drawn or {}).get(c)
            head = f"층 평면도에 그려진 창 {d:g}곳, 일람표 {it.qty:g}개" if d is not None and it.qty is not None else "층 평면도의 창 그림으로 수량을 확인하지 못함"
            res[c] = {"qty": None, "note": f"{head} ({msg}; 수량은 앞 방식대로 둠)", "drawn": d}
        return res
    if why:
        return fail(why)
    # ③ 폭이 하나씩만 맞는가: 후보 부호끼리, 그리고 평면도에 부호가 없는 다른 일람표 부호와도 겹치지 않아야 한다
    others = [it for it in by_code.values() if it.code not in cand and it.width and not tagged(it.code) and not is_door(it.code)]
    for c in cand:
        w = by_code[c].width
        clash = [d for d in cand if d != c and abs(by_code[d].width - w) <= 2 * WIDTH_TOL * w]
        clash += [it.code for it in others if abs(it.width - w) <= 2 * WIDTH_TOL * w]
        if clash:
            return fail(f"{c} 와 폭이 같은 다른 부호({', '.join(sorted(clash)[:4])})가 있어 창 그림을 한 부호로 정하지 못함")

    def drawn_of(f):
        ws = frame_windows(f)
        if ws is None:
            return None
        d = Counter()
        for w in ws:
            hit = [c for c in cand if abs(w - by_code[c].width) <= WIDTH_TOL * by_code[c].width]
            if len(hit) == 1:
                d[hit[0]] += 1
        return {c: d.get(c, 0) for c in cand}
    cache = {}
    per_floor = {}
    problems = []
    for fl, lst in sorted(by_floor.items()):
        seen = []                                         # 그 층에서 형 글자와 창 그림이 서로 맞은 장 [(그림 수, 형 글자)]
        for f, lab in lst:
            if id(f) not in cache:
                cache[id(f)] = drawn_of(f)
            d = cache[id(f)]
            if d is None:
                problems.append(f"{fl}: 세대 형 글자가 있는 평면도에 창 레이어 선이 없음")
                continue
            if "?" in lab:
                problems.append(f"{fl}: 세대 형 글자의 크기가 여러 가지라 세대 글자와 범례를 가르지 못함")
                continue
            if any(t not in types for t in lab):
                problems.append(f"{fl}: 세대 형 글자 가운데 형 평면도가 없는 형이 있음")
                continue
            e = {c: sum(n * types[t].get(c, 0) for t, n in lab.items()) for c in cand}
            if e != d:
                c = next(c for c in cand if e[c] != d[c])
                problems.append(f"{fl}: {c} 창 그림 {d[c]}곳과 세대 형으로 센 {e[c]}곳이 다름")
            seen.append((d, lab))
        if not seen:
            continue
        tf = tag_frame.get(fl)
        ref = None
        if tf is None:
            problems.append(f"{fl}: 부호를 센 창호평면도가 없는 층")
        else:
            if id(tf) not in cache:
                cache[id(tf)] = drawn_of(tf)
            ref = cache[id(tf)]
        if ref is not None:
            # 한 층을 둘로 나눠 그린 확대평면도는 층 전체보다 적게 그려져 있다. 층 전체 수는 부호를 센 창호평면도의 그림 수이고,
            # 형 글자가 있는 장 가운데 그 수와 같은 장이 있어야 한다. 나머지 장은 그보다 많지 않아야 한다
            got = next((x for x in seen if x[0] == ref), None)
            if got is None:
                problems.append(f"{fl}: 창호평면도의 창 그림 수가 평면도와 다름")
                got = seen[0]
            elif any(x[0][c] > ref[c] for x in seen for c in cand):
                problems.append(f"{fl}: 같은 층 평면도 두 장의 창 그림 수가 서로 다름")
        else:
            got = seen[0]
            if any(x[0] != got[0] for x in seen):
                problems.append(f"{fl}: 같은 층 평면도 두 장의 창 그림 수가 서로 다름")
        per_floor[fl] = got
    total = {c: sum(d[c] for d, lab in per_floor.values()) for c in cand} if per_floor else None
    if problems or not per_floor:
        return fail(problems[0] if problems else "세대 형 글자가 있는 층 평면도를 쓰지 못함", total)
    n_floor = len(per_floor)
    lab = "·".join(f"{t} {n}" for t, n in sorted(next(iter(per_floor.values()))[1].items()))
    for c in cand:
        it = by_code[c]
        if not total[c]:
            continue
        per = sorted({d[c] for d, _ in per_floor.values()})
        note = (f"층 평면도 창 그림 (평면도에 부호 글자는 없고 창 레이어에 일람표 폭 {it.width:,.0f} 에 맞는 창 그림이 층마다 {'/'.join(str(p) for p in per)}곳, "
                f"세대 형 글자({lab}) × 형 평면도의 부호 수와 같음; {n_floor}개 층 합 {total[c]}"
                + (f"; 일람표 {it.qty:g}개와 다름" if it.qty is not None and it.qty != total[c] else "")
                + ") — 한 현장에서만 확인한 방법")
        res[c] = {"qty": total[c], "note": note, "drawn": total[c]}
    return res
