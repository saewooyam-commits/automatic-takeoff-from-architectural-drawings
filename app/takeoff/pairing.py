"""v68 P3: 일람표와 평면도의 부호 표기가 어긋난 것을 하나로 짝지어질 때만 잇는다(rules.json 부호짝).

  글자순서   종류 글자 두 개가 뒤바뀐 평면도 부호(FASD ↔ 일람표 AFSD): 같은 번호가 일람표에 있을 때만 일람표 부호로 센다
  가지표기   평면도 'AW-502-1' ↔ 일람표 'AW-502A': AW-502A 가 평면도에 없고 일람표 개수가 평면도 '-1' 수와 같을 때만
  방화문칸   일람표의 창 부호 칸에 '방화문' 이라 적혀 있고 평면도에 없음 ↔ 평면도에만 있는 문 부호 하나:
             칸의 위치 글(대피공간 등)이 그 부호 자리 절반 이상의 둘레에 있고, 따로 된 근거(칸의 일람표 개수 = 평면 자리 수, 또는 자리 절반
             이상에 그려진 창 폭 = 칸 폭)가 하나 더 있을 때만 크기를 가져옴. 위치 글뿐이면 후보로만 알림
"""
import copy
import re
from collections import Counter, defaultdict

from .buildings import split as split_code
from .dupsize import _floor_name, _rooms, _text_of, atomic, drawn_lengths, moved_mark, recount, on, width_hit


def swapped_types(types):
    """일람표 종류(4글자 이상)의 이웃 두 글자를 바꾼 것 → 원래 종류. 다른 종류와 겹치면 뺀다.
    3글자는 뒤바꾼 것이 실제 종류일 수 있어(ACW↔CAW, ASD↔SAD, PPW↔PWP) 잇지 않는다."""
    out, clash = {}, set()
    for t in types:
        if len(t) < 4:
            continue
        for i in range(len(t) - 1):
            s = t[:i] + t[i + 1] + t[i] + t[i + 2:]
            if s == t or s in types:
                continue
            if s in out and out[s] != t:
                clash.add(s)
            out[s] = t
    for s in clash:
        out.pop(s, None)
    return out


def canon_tags(tags, swaps, codes, seen):
    """뒤바뀐 종류로 읽힌 태그: 같은 번호가 일람표에 있으면 그 부호로, 없으면 버린다(앞 버전은 읽지 않던 것)."""
    out = []
    for t in tags:
        real = swaps.get(t[1])
        if not real:
            out.append(t)
            continue
        code = real + t[0][len(t[1]):]
        if code in codes:
            seen.setdefault(code, Counter())[t[1] + t[0][len(t[1]):]] += 1
            out.append((code, real) + tuple(t[2:]))
    return out


@atomic
def link_branch(plan_counts, items, log=print):
    """평면도 '부호-k' 를 일람표 '부호<k번째 글자>' 에 잇는다. 반환: 진단 글."""
    notes = []
    for code in sorted(plan_counts.keys()):
        m = re.fullmatch(r"(.+-\d+)-([1-9])", code)
        if not m or code in items:
            continue
        base, k = m.group(1), int(m.group(2))
        dst = base + "ABCDEFGHI"[k - 1]
        it = items.get(dst)
        if it is None or sum((plan_counts.get(dst) or {}).values()) or base not in items:
            continue
        n = sum(plan_counts[code].values())
        if not sum((plan_counts.get(base) or {}).values()):   # 평면도에 '부호' 가 따로 없으면 '-1' 이 원형 표기일 수 있어 순서로 짝짓지 않는다
            it.notes.append(f"평면도의 '{code}' {n}곳: 평면도에 '{base}' 글이 따로 없어 어느 부호인지 순서로는 가릴 수 없음(잇지 않음), 확인")
            continue
        w0, w1 = items[base].width, it.width
        if w0 and w1 and abs(w0 - w1) > max(30.0, 0.015 * w1):   # 두 폭이 다르면 그 자리에 그려진 창 폭도 맞아야 한다
            spots = [(f, t) for f, fl, tg in plan_counts.plan_frames for t in tg if t[0] == code]
            def own_is_dst(f, t):       # 가장 가까운 창이 이을 쪽 폭이어야 한다(이웃 창의 폭으로는 잇지 않는다)
                got = [v for v in drawn_lengths(f, t[3].cx, t[3].cy) if v >= 0.5 * min(w0, w1)]
                return bool(got) and abs(got[0] - w1) <= max(15.0, 0.015 * w1)
            if not spots or not all(own_is_dst(f, t) for f, t in spots):
                it.notes.append(f"평면도의 '{code}' {n}곳: 그려진 창 폭으로 {dst}({w1}) 인지 확인되지 않아 잇지 않음({base} 에 합침), 확인")
                continue
        if not it.qty or it.qty != n:
            it.notes.append(f"평면도의 '{code}' {n}곳이 이 부호일 수 있음(일람표 개수와 달라 잇지 않고 {base} 에 합침), 확인")
            continue
        for fl, v in plan_counts.pop(code).items():
            plan_counts[dst][fl] += v
        _rename(plan_counts, code, dst)
        it.notes.append(f"평면도 부호 '{code}' {n}곳을 일람표의 {dst} 로 셈(가지 번호 표기가 다름; 일람표 개수 {it.qty:g} 와 같음) → 확인")
        notes.append(f"평면도 '{code}' = 일람표 '{dst}' 로 이어 {n}곳을 셈")
    return notes


def _rename(plan_counts, old, new):
    for d in (plan_counts.positions, plan_counts.code_mult, plan_counts.alt):
        if old in d:
            v = d.pop(old)
            if new not in d:
                d[new] = v
            elif isinstance(v, set):
                d[new] |= v
            else:
                d[new] = d[new] + v
    for f, fl, tg in plan_counts.plan_frames:
        tg[:] = [((new,) + tuple(t[1:])) if t[0] == old else t for t in tg]
    recount(plan_counts, {old, new})


_WINDOW = re.compile(r"^[A-Z]*W$")
_DOOR = re.compile(r"D[A-Z]?$")


@atomic
def link_fire_door(plan_counts, items, log=print):
    """창 부호 칸에 '방화문' 이라 적힌 것(평면도에 없음) ↔ 평면도에만 있는 문 부호. 둘 다 하나뿐일 때만."""
    slots = [it for c, it in items.items()
             if it.width and it.height and _WINDOW.match(it.type or "") and not sum((plan_counts.get(c) or {}).values())
             and "방화문" in _text_of(it)]
    loose = [c for c in plan_counts if c not in items and sum(plan_counts[c].values())
             and _DOOR.search(c.split("-")[0].split("·")[-1]) and not _WINDOW.match(c.split("-")[0].split("·")[-1])]
    if len(slots) != 1 or not loose:
        return []
    s = slots[0]
    words = _rooms(_text_of(s))
    fits = []
    for p in loose:
        if split_code(s.code)[0] and split_code(p)[0] and split_code(p)[0] != split_code(s.code)[0]:     # 동이 다르면 잇지 않는다(공용 일람표에는 동이 없다)
            continue
        tags = [(f, len(fl), t) for f, fl, tg in plan_counts.plan_frames for t in tg if t[0] == p]
        all_ = sum(m for _, m, _ in tags)            # 기준층 도면의 자리는 층 수만큼
        hit = sum(m for f, m, t in tags if words & _rooms(" ".join(
            u.text for u in f.texts if abs(u.cx - t[3].cx) < 4000 and abs(u.cy - t[3].cy) < 4000)))
        if tags and words and hit * 2 >= all_:
            fits.append((p, hit, all_))
    if len(fits) != 1:
        return []
    p, hit, n = fits[0]
    tags = [(f, len(fl), t) for f, fl, tg in plan_counts.plan_frames for t in tg if t[0] == p]
    wide = sum(m for f, m, t in tags if width_hit(drawn_lengths(f, t[3].cx, t[3].cy), s.width, [s.width]))
    proof = [say for ok, say in ((s.qty and s.qty == sum(plan_counts[p].values()), "칸의 일람표 개수가 평면 자리 수와 같음"),
                                 (wide * 2 >= n, f"자리 {n}곳 중 {wide}곳에 그려진 창 폭이 칸 폭과 같음")) if ok]
    if split_code(s.code)[0] and not split_code(p)[0] and len({split_code(c)[0] for c in [*items, *plan_counts]} - {""}) > 1:
        proof = []                                   # 동이 여럿인데 이 부호가 어느 동인지 모름 → 알리기만
    if not proof:
        say = (f"일람표 '{s.code}' 방화문 칸({s.width}×{s.height}, 평면도에 {s.code} 없음)이 평면도에만 있는 {p} 의 것일 수 있음(위치 글만 맞고 "
               f"폭·개수 근거는 없음) → 크기를 옮기지 않음. 도면에서 확인")
        s.notes.append(say)
        plan_counts.a67_top = list(getattr(plan_counts, "a67_top", None) or []) + [say]
        return [say]
    new = copy.copy(s)
    bare = split_code(p)[1]
    new.code, new.type = p, bare.split("-")[0]
    new.number = bare.split("-", 1)[1] if "-" in bare else s.number
    new.qty, new.label_qty = None, None
    new.notes = list(s.notes) + [
        f"일람표에 {p} 는 없고, '{s.code}' 칸이 방화문(평면도에 {s.code} 없음)이며 칸의 위치 글 {'·'.join(sorted(words))} 이 "
        f"{p} 자리 {n}곳 중 {hit}곳 둘레에 있고 {proof[0]} → 이 칸의 크기 {s.width}×{s.height} 를 씀(일람표 부호 오기로 보임), 확인"]
    items[p] = new
    s.dup_unresolved = f"수량 없음: 이 칸은 평면도의 {p} 로 보고 {p} 줄에서 셈, 확인" + (f" (일람표 개수 {s.qty:g})" if s.qty else "")
    s.notes.append(f"이 칸(방화문, 평면도에 {s.code} 없음)은 평면도의 {p} 로 보고 크기를 {p} 줄에 씀 → 이 줄은 수량 없음, 확인")
    return [f"일람표 '{s.code}' 방화문 칸과 평면도에만 있는 '{p}' 를 같은 문으로 봄({p} 크기 {s.width}×{s.height}) → 부호 오기 확인"]


# 지하층('지하1층', 'B1층')·'2,1층' 처럼 나열한 것의 뒤 숫자는 지상층 문AA현장 보지 않는다
_PHRASE = re.compile(r"(?<![\d~\-B])(?<!지하)(?<!지하 )(?<!\d[,·/])(?<!\d[,·/] )(\d{1,2})\s*층\s*([가-힣]{2,8}\s*출입문)")


def _phrases(text):
    return {re.sub(r"\s", "", m.group(0)) for m in _PHRASE.finditer(text)}


@atomic
def move_same_place(plan_counts, items, log=print):
    """일람표의 'N층 … 출입문' 자리 부호(평면도에 없음)가 평면도에는 다른 부호(같은 위치 글·크기)로 찍힌 것을 옮긴다.
    조건(모두): 같은 크기의 문, 옮길 쪽 평면 수 = 그 일람표 개수 + 이 부호 개수, 그 층(한 층 도면)의 태그가 이 부호 개수와 같음."""
    notes = []
    for code, s in sorted(items.items()):
        if not (s.qty and s.width and s.height and _DOOR.search(s.type or "")) or sum((plan_counts.get(code) or {}).values()):
            continue
        m = _PHRASE.search(_text_of(s))
        if not m:
            continue
        fl, q, key = f"{m.group(1)}F", int(s.qty), re.sub(r"\s", "", m.group(0))
        cands = []
        for tc, t in items.items():
            if tc == code or not (t.qty and t.width and t.height and _DOOR.search(t.type or "")):
                continue
            if abs(t.width - s.width) > 20 or abs(t.height - s.height) > 20 or key not in _phrases(_text_of(t)):
                continue
            here = [(f, x) for f, f_fl, tg in plan_counts.plan_frames if tuple(f_fl) == (fl,) for x in tg if x[0] == tc]
            if (sum((plan_counts.get(tc) or {}).values()) == int(t.qty) + q and len(here) == q
                    and (plan_counts.get(tc) or {}).get(fl) == q):
                cands.append((tc, t, here))
        if len(cands) != 1:
            continue
        tc, t, here = cands[0]
        moved = {id(x) for _, x in here}
        plan_counts[tc][fl] -= q
        if not plan_counts[tc][fl]:
            del plan_counts[tc][fl]
        plan_counts[code][fl] = q
        for k_ in (code, tc):
            moved_mark(plan_counts, k_, "같은 자리의 부호를 옮겨 센 수량")
        plan_counts.code_mult.setdefault(code, set()).add(1)
        pos = []
        for f, x in here:
            bx0, by0, bx1, by1 = f.bounds
            pos.append((f.index, (x[3].cx - bx0) / (bx1 - bx0), (x[3].cy - by0) / (by1 - by0)))
        old = plan_counts.positions.get(tc, [])
        plan_counts.positions[tc] = [p for p in old if all(p[0] != n[0] or abs(p[1] - n[1]) + abs(p[2] - n[2]) > 1e-6 for n in pos)]
        plan_counts.positions[code] = pos
        for f, f_fl, tg in plan_counts.plan_frames:
            tg[:] = [_retag(x, code, s) if id(x) in moved else x for x in tg]
        recount(plan_counts, {tc, code})
        say = (f"'{m.group(0)}' 자리의 {tc} 태그 {q}곳을 {code} 로 옮겨 셈: 일람표가 그 자리를 {code} {q}개, {tc} {t.qty:g}개로 적었고 "
               f"평면도 {tc} 는 {int(t.qty) + q}곳 → 두 번 세지 않음, 확인")
        s.notes.append(say)
        t.notes.append(say)
        notes.append(say)
    return notes


OTHER_PURPOSE = re.compile(r"면적|산출|개요|배치|대지")      # 평면도가 아닌 도면의 파일 이름


def other_project_frames(plans, items, tags_of, floors_of):
    """층 없는 창호 안내도가 일람표와 잘 겹치고, 층 있는 평면 장들은 일람표와 안 겹칠 때(다른 현장 도면이 섞인 벌; 단층).
    plans = 평면도·창호평면도 장. 반환: (층 없는 안내도, [뺄 장], 근거 글) 또는 (None, [], 경고 글 목록)."""
    sched = {c for c, it in items.items() if getattr(it, "layout", "") != "doorlist"}
    stats = []
    for f in plans:
        c = Counter(t[0] for t in tags_of(f))
        n = sum(c.values())
        stats.append((f, c, n, sum(v for k, v in c.items() if k in sched) / n if n else 0.0, floors_of(f)))
    warn = [f"'{f.title}' (도곽 {f.index}) 의 창호 부호 {n}개 중 일람표에 있는 것이 {r:.0%}뿐 → 다른 현장 도면이 섞였는지 확인"
            for f, c, n, r, fl in stats if n >= 5 and r <= 0.6 and fl]
    guides = [(f, c, n, r) for f, c, n, r, fl in stats
              if not fl and n >= 10 and r >= 0.9 and "창호" in (f.title or "") and re.search(r"안내|평면|부호", f.title or "")
              and not re.search(r"TYPE|타입|단위|세대|확대|부분|상세", f.title or "", re.I) and len(set(c) & sched) >= 0.7 * len(sched)]
    bad = [f for f, c, n, r, fl in stats if fl and n >= 3 and r <= 0.6]
    good = [f for f, c, n, r, fl in stats if fl and n >= 3 and r > 0.6]
    lost = {getattr(f, "file", "") for f in bad}             # 부호가 없는 같은 파일의 평면 장은 이 현장의 위층이라는 근거가 아니다(v70)
    upper = {x for f, c, n, r, fl in stats if f not in bad and (n or getattr(f, "file", "") not in lost) for x in fl} - {"1F", "RF", "ATTIC", "PIT", "B1"}
    if len(guides) != 1 or not bad or good or upper:
        return None, [], warn
    # 평면도 파일의 장은 부호가 안 겹쳐도 버리지 않는다(문 일람표를 못 읽은 이 현장 도면일 수 있다)
    if not all(OTHER_PURPOSE.search(getattr(f, "file", "") or "") for f in bad) \
            or getattr(guides[0][0], "file", "") in {getattr(f, "file", "") for f in bad}:
        return None, [], warn
    g = guides[0]
    skip = {getattr(f, "file", "") for f in bad}
    bad += [f for f, c, n, r, fl in stats                       # 같은 파일의 부호 0~2개짜리 층 장도 같이 뺀다
            if fl and n < 3 and r <= 0.6 and getattr(f, "file", "") in skip]
    if any(f not in bad and n and "1F" in fl for f, c, n, r, fl in stats):     # 이 현장의 1층 평면이 남으면 안내도를 더하면 두 번 센다
        return None, [], warn
    why = (f"층 이름 없는 '{g[0].title}' (도곽 {g[0].index}) 를 1층으로 보고 셈: 그 장의 부호 {g[2]}개 중 {g[3]:.0%} 가 일람표에 있음. "
           "일람표와 잘 안 겹치는 다음 장은 다른 현장 도면으로 보고 뺌: "
           + ", ".join(f"'{f.title}'(도곽 {f.index}, {getattr(f, 'file', '')})" for f in bad) + " → 확인")
    return g[0], bad, why


def other_project_schedules(sheets, read):
    """평면도가 아닌 도면의 파일(면적산출도 등)에 남은 다른 건물의 창호일람표. sheets = 일람표 장, read(f) = 그 장의 줄.
    창호도 파일의 일람표와 같은 부호 가운데 크기가 다른 것이 둘 이상이고 절반을 넘을 때만 그 파일의 일람표 장을 뺀다. 반환: ([뺄 장], 근거 글)"""
    side = [f for f in sheets if OTHER_PURPOSE.search(getattr(f, "file", "") or "")]
    main = [f for f in sheets if f not in side and getattr(f, "file", "")]
    if not side or not main:
        return [], ""
    def size(fs):                                   # 부호 → 크기 목록(같은 부호가 두 크기로 나오기도 한다)
        got = {}
        for f in fs:
            for it in read(f):
                if it.width and it.height:
                    got.setdefault(it.code, []).append((it.width, it.height))
        return got
    b, out, say = size(main), [], []
    for name in dict.fromkeys(f.file for f in side):
        fs = [f for f in side if f.file == name]
        a = size(fs)
        both = [c for c in a if c in b]
        diff = [c for c in both if all(max(abs(p[0] - q[0]), abs(p[1] - q[1])) > 60 for p in a[c] for q in b[c])]
        if len(diff) >= 2 and 2 * len(diff) > len(both) and len(a) < len(b):
            out += fs
            say.append(f"'{name}' 의 창호일람표 {len(fs)}장(도곽 {', '.join(str(f.index) for f in fs)}, 부호 {len(a)}개)은 창호도 일람표와 같은 부호의 크기가 달라("
                       + ", ".join(f"{c} {a[c][-1][0]:,}×{a[c][-1][1]:,} / {b[c][-1][0]:,}×{b[c][-1][1]:,}" for c in diff[:4]) + ") 다른 건물 도면으로 보고 뺌 → 확인")
    return out, " ".join(say)


def _retag(x, code, it):
    """평면도 태그 (부호, 종류, 번호, 글, 글)를 옮긴 부호의 것으로."""
    bare = split_code(code)[1]
    return (code, it.type, bare.split("-", 1)[1] if "-" in bare else x[2]) + tuple(x[3:])


def _dist_to(d, mark):
    return d.gap(mark.outline.center if mark.outline else mark.pos)


def _near_tags(p, d, reach):
    """문 d 가 가장 가까운 문인 집계된 창호 부호 글 [(거리, 부호)]."""
    return [(_dist_to(d, o), o.name) for o in getattr(p, "codes", ())
            if getattr(o, "counted", None) and p.nearest(o) is d and _dist_to(d, o) <= reach]


ATTACH = 600.0       # 부호 글 테두리가 문에서 이 안이면 그 문에 붙여 적은 것으로 본다(R현장2021 A64 의 옆 벽 미닫이 ASD-1 904, 창 AW-3 1,046 은 다른 것)


def _other_code(p, d, code, reach):
    """이 문이 다른 창호 부호 글로 이미 센 문이면 그 부호: 그 글이 문에 닿거나(지시선 포함) 바로 붙어 있고, 같은 부호 글은 그만큼 붙어 있지 않을 때."""
    try:
        touching = {id(o) for o in p.pointing(d)}
    except AttributeError:
        touching = set()
    got = [(_dist_to(d, o), o.name) for o in getattr(p, "codes", ())
           if getattr(o, "counted", None) and (id(o) in touching or p.nearest(o) is d and _dist_to(d, o) <= ATTACH)]
    mine = min((g for g, n in got if n == code), default=None)
    rest = sorted((g, n) for g, n in got if n != code)
    return rest[0][1] if rest and (mine is None or rest[0][0] < mine) else None


def _tagged(p, d, code, reach):
    return any(n == code for _, n in _near_tags(p, d, reach))


def _attached(p, code):
    """이 부호 글이 붙어 있는 문 [(문, 글)]. 붙음 = 가장 가까운 문에 ATTACH 안이거나 지시선이 감. 어느 문에도 안 붙은 글(줄 대표 표기)은 뺀다."""
    out = []
    for o in getattr(p, "codes", ()):
        if not (getattr(o, "counted", None) and o.name == code):
            continue
        d = p.nearest(o)
        if d is None:
            continue
        try:
            touching = any(x is o for x in p.pointing(d))
        except AttributeError:
            touching = False
        if touching or _dist_to(d, o) <= ATTACH:
            out.append(((id(p), id(d)), id(o)))
    return out


def _spot(f, c):
    bx0, by0, bx1, by1 = f.bounds
    return (f.index, (c[0] - bx0) / (bx1 - bx0), (c[1] - by0) / (by1 - by0))


def ref_doors(rd, reach=2000.0):
    """문일람표의 크기 없는 '창호입면도참조 (부호)' 줄마다, 그 층 창호평면도에 문 번호와 문 그림이 있는지.
    rd = door_numbers 판독 결과. 반환 [{부호, 층(평면도 집계의 층 이름), 번호, 문수, 됨}]"""
    out = []
    for r in rd.rows:
        if r.get("수량줄") or r.get("빗금") or r.get("범위") or r.get("w") or len(r.get("참조") or ()) != 1 or not r.get("층"):
            continue
        code, n = r["참조"][0], int(r["개소"] * r["문수"])
        for fl in r["층"]:
            ps = rd.plan_of(fl, r.get("동") or "")
            row = dict(부호=code, 층=fl, 번호=r["번호"], 문수=n, 됨=False)
            if len(ps) == 1:
                p = ps[0]
                same = [x for x in p.floors if rd.split_floor(x)[1] == fl]
                mine = [x for x in same if re.sub(r"\s*동$", "", rd.split_floor(x)[0]).upper() == (r.get("동") or "")]
                floor = (mine or same or [fl])[0] if mine or len(same) < 2 else None      # 동을 못 가리면 올리지 않는다
                row["층"] = floor or fl
                marks = [m for m in p.numbers if m.name == r["키"]]
                if floor and len(marks) == n:
                    near = [p.nearest(m) for m in marks]
                    row["됨"] = all(d is not None and d.gap(m.outline.center if m.outline else m.pos) <= reach
                                    for d, m in zip(near, marks)) and len({id(d) for d in near}) == len(marks)
                    if row["됨"]:
                        row["문"] = [(id(p), id(d)) for d in near]
                        row["남의문"] = [x for x in (_other_code(p, d, code, reach) for d in near) if x]
                        row["됨"] = not row["남의문"]
                        bare = [d for d in near if not _tagged(p, d, code, reach)]     # 이 부호 글이 없는 참조 문
                        row["붙은문"] = _attached(p, code)
                        row["자리"] = [_spot(p.frame, d.center) for d in bare] if getattr(p, "frame", None) is not None else []
            out.append(row)
    return out


@atomic
def add_ref_doors(st, items, plan_counts, rules, log=print):
    """참조 줄의 문 번호가 모두 평면도의 문과 맞으면, 창호 부호 글보다 많은 만큼 그 수로 센다. 아니면 차이를 알린다.
    문 하나가 창호 하나인 부호(문 종류 글자 …D, 폭 2,400 이하)만 수량을 올린다. 폭이 넓은 창은 한 틀에 문이 여러 개 들어가므로
    (문 수 ≠ 창 수) 건드리지 않고, 문 하나 폭인 창 부호는 차이만 알린다."""
    rows = getattr(st, "ref_doors", None)
    if not rows or not on(rules, "문일람표참조"):
        return []
    by = {it.code: it for it in items}
    groups = {}
    for r in rows:
        groups.setdefault((r["부호"], r["층"]), []).append(r)
    top, diff = [], {}
    refused = defaultdict(set)     # 다른 부호 글이 있어 물린 줄의 문: 이 부호 글이 붙은 문이면 다툼으로 보지 않는다
    for r in rows:
        if not r.get("됨"):
            refused[r["층"]].update(r.get("문", ()))
    used_by = Counter((r["층"], d) for r in rows if r.get("됨") for d in set(r.get("문", ())))   # 한 층에서 한 문 그림을 여러 참조 줄이 가리키는지(기준층 한 장은 층마다 같은 문)
    for (code, fl), rs in sorted(groups.items()):
        it = by.get(code)
        width = getattr(it, "width", None)
        if it is None or not width or width > 2400:
            continue
        kind = re.match(r"[A-Z]*", code).group(0)
        n, ok = sum(r["문수"] for r in rs), sum(r["문수"] for r in rs if r["됨"])
        have = (plan_counts.get(code) or {}).get(fl, 0)
        names = ", ".join(r["번호"] for r in rs[:3]) + (f" 외 {len(rs) - 3}개" if len(rs) > 3 else "")
        doors = [d for r in rs for d in r.get("문", ())]
        mine = {d for r in rs for d, o in r.get("붙은문", ())}
        if len(set(doors)) != len(doors) or any(used_by[fl, d] > 1 or (d in refused[fl] and d not in mine) for d in doors):
            ok = 0                                   # 다른 번호(다른 부호 포함)가 같은 문 그림을 가리킴
        other = min(have, len(mine - set(doors)))    # 참조 문이 아닌 문에 붙은 부호 글
        counted = ok == n and kind.endswith("D") and n + other > have    # 글이 참조 문이 아닌 문에 붙어 있으면 글 수 이상이어도 더한다
        if not counted and n <= have:
            continue
        if counted:
            total = n + other
            plan_counts[code][fl] = total
            moved_mark(plan_counts, code, "문일람표의 '창호입면도참조' 문 수로 센 수량(평면도 부호 글보다 많음)")
            spots = [s for r in rs for s in r.get("자리", ())]
            if spots:
                plan_counts.positions.setdefault(code, []).extend(spots)
            it.notes.append(f"{code} {fl} 에 더해 센 문 번호: " + ", ".join(r["번호"] for r in rs))
            say = (f"{code} {fl}: 문일람표의 '창호입면도참조' 문 {n}개({names})가 평면도에 문 번호와 문 그림으로 모두 있어 {n}개로 셈 "
                   f"(평면도의 {code} 글은 {have}곳" + (f", 그중 참조 번호가 없는 다른 문에 붙은 {other}곳을 더해 {total}개" if other else "; 글이 있는 문이 이 번호들과 다른 문이면 더 있을 수 있음") + ", 확인)")
            it.notes.append(say)
            top.append(say)
        else:
            used = sorted({x for r in rs for x in r.get("남의문", ())})
            diff.setdefault(code, []).append((fl, n, have, ok))
            if used:
                by[code].notes.append(f"{code} {fl}: 참조 문 번호 가운데 {', '.join(used)} 부호 글로 이미 센 문이 있어 더하지 않음, 확인")
    for code, ds in diff.items():
        where = ", ".join(f"{fl} {n}/{have}" for fl, n, have, _ in ds)
        say = (f"{code}: 문일람표의 '창호입면도참조' 문 수가 평면도의 {code} 글 수보다 많음(층 문일람표/평면도: {where}) "
               "→ 수량은 평면도 그대로, 빠진 창이 있는지 확인")
        by[code].notes.append(say)
        top.append(say)
    plan_counts.a67_top = list(getattr(plan_counts, "a67_top", None) or []) + top
    return top


def spot_suspects(plan_counts, items):
    """한 층에는 문 부호, 다른 층 도면의 바로 그 자리에는 창 부호(또는 반대)가 찍혀 있고 두 부호의 폭이 같은 곳을 알린다(수량은 찍힌 부호대로).
    K현장 3~11층 침실 창의 'SSD-5' ↔ 12~13층 같은 자리 'PPW-1'."""
    from .schedule2 import DOOR_TYPES
    door = lambda typ: bool(DOOR_TYPES.search(typ or ""))
    spots = [(f, fl, t[0], t[1], t[3].cx - f.bounds[0], t[3].cy - f.bounds[1]) for f, fl, tg in plan_counts.plan_frames for t in tg]
    dong = lambda fl: {x.rpartition(" ")[0] for x in fl}
    hit = Counter()
    for f, fl, code, typ, x, y in spots:
        c = items.get(code)
        if not (c and c.width and plan_counts.get(code)):
            continue
        near = 0.5 * c.width                          # 창 폭의 절반 안이면 같은 창을 가리키는 글이다
        other = {(u, ut) for g, gl, u, ut, ux, uy in spots if g is not f and abs(ux - x) + abs(uy - y) <= near
                 and dong(gl) == dong(fl) and not set(gl) & set(fl)}
        if len(other) != 1:
            continue                                  # 다른 층에 아무 부호도 없거나 여러 부호가 있으면 말하지 않는다
        d, dt = next(iter(other))
        o = items.get(d)
        if d != code and o and o.width and plan_counts.get(d) and door(typ) != door(dt) and abs(o.width - c.width) <= 0.05 * c.width:
            hit[code, d] += len(fl)
    notes = []
    for a, b in sorted({tuple(sorted(k)) for k in hit}):
        if not (hit[a, b] and hit[b, a]):
            continue
        # 자기 자리 가운데 이런 곳의 몫이 큰 쪽을 앞에 적는다. 어느 쪽이 잘못 적힌 것인지는 정하지 않는다
        a, b = sorted((a, b), key=lambda k: -hit[k, b if k == a else a] / max(1, sum(plan_counts[k].values())))
        say = (f"{a} {sum(plan_counts[a].values())}곳 가운데 {hit[a, b]}곳은 다른 층 같은 자리에 {b} 가 찍혀 있고 폭({items[a].width:,.0f})도 같은데 문·창 종류만 다름 "
               f"→ 부호를 잘못 적은 것으로 의심됨. 수량은 찍힌 부호대로 셈, 도면 확인 필요")
        for k in (a, b):
            items[k].notes.append(say)
        notes.append(say)
    if notes:
        plan_counts.a67_top = list(getattr(plan_counts, "a67_top", None) or []) + notes
    return notes


@atomic
def move_by_spot(plan_counts, items, log=print, near=1500.0, say_only=False):
    """일람표 개수보다 많이 찍힌 부호 C 의 자리 가운데, (1) 그려진 창 폭이 C 가 아니라 다른 부호 D 의 폭과 같고
    (2) 다른 층 도면의 같은 자리가 D 인 곳은 D 로 옮겨 센다(K현장 3~11층의 SSD-5 ↔ 12~13층 같은 자리 PPW-1).
    say_only: 옮기지 않고 찍힌 부호대로 센 채 오기 의심만 알린다(회사 기준: 부호가 다르면 다른 창)."""
    frames_ = list(plan_counts.plan_frames)
    if not frames_:
        return []
    rel = lambda f, t: (t[3].cx - f.bounds[0], t[3].cy - f.bounds[1])
    spots = [(f, fl, t, rel(f, t)) for f, fl, tg in frames_ for t in tg]
    notes = []
    for code in sorted(plan_counts.keys()):
        c = items.get(code)
        q = c and (c.qty or getattr(c, "label_qty", None))
        total = sum(plan_counts[code].values())
        if not (c and c.width and q and total > q):
            continue
        moves = []
        dong = lambda fl: {x.rpartition(" ")[0] for x in fl}
        for f, fl, t, (x, y) in spots:
            if t[0] != code:
                continue
            others = {u[0] for g, gl, u, (ux, uy) in spots if g is not f and u[0] != code and abs(ux - x) + abs(uy - y) <= near
                      and dong(gl) == dong(fl) and not set(gl) & set(fl)}       # 같은 동의 다른 층
            others = [d for d in others if d in items and items[d].width and abs(items[d].width - c.width) > 0.05 * c.width]
            if len(others) != 1:
                continue
            d = others[0]
            lengths = drawn_lengths(f, t[3].cx, t[3].cy)
            w = [items[d].width, c.width]
            if width_hit(lengths, items[d].width, w) and not width_hit(lengths, c.width, w) \
                    and all(plan_counts[code].get(x_, 0) > 0 for x_ in fl):       # 층 보정으로 빠진 층이 있는 자리는 옮기지 않는다
                moves.append((f, fl, t, d))
        need = Counter(x_ for _, fl, _, _ in moves for x_ in fl)
        if not moves or total - sum(need.values()) < q or any(n_ > plan_counts[code][x_] for x_, n_ in need.items()):
            continue                             # 일람표 개수를 넘는 만큼보다 많이 옮겨야 하면 근거를 믿지 않는다
        if say_only:
            for d, n in sorted(Counter(d_ for _, fl, _, d_ in moves for _ in fl).items()):
                say = (f"{code} 글이 찍힌 {n}곳은 그려진 창 폭이 {d}({items[d].width:g}) 와 같고 다른 층 같은 자리가 {d} 임 → 부호를 잘못 적은 것으로 의심됨. "
                       f"수량은 찍힌 부호대로 셈({code} 일람표 {q:g}개, 평면 {total}곳), 도면 확인 필요")
                items[d].notes.append(say)
                c.notes.append(say)
                notes.append(say)
            continue
        per = Counter()
        for f, fl, t, d in moves:
            plan_counts.code_mult.setdefault(d, set()).add(len(fl))
            for x_ in fl:
                plan_counts[code][x_] -= 1
                plan_counts[d][x_] += 1
                per[d] += 1
        for x_ in [k for k, v in plan_counts[code].items() if not v]:
            del plan_counts[code][x_]
        moved = {id(t): _retag(t, d, items[d]) for _, _, t, d in moves}
        for f, _, t, d in moves:
            if getattr(f, "bounds", None):
                at = _spot(f, (t[3].cx, t[3].cy))
                plan_counts.positions[code] = [p_ for p_ in plan_counts.positions.get(code, []) if p_ != at]
                plan_counts.positions.setdefault(d, []).append(at)
        for f, fl, tg in frames_:
            tg[:] = [moved.get(id(t), t) for t in tg]
        spots = [(f, fl, moved.get(id(t), t), xy) for f, fl, t, xy in spots]     # 다음 부호는 옮긴 뒤의 상태를 본다
        recount(plan_counts, {code, *per})
        for d, n in sorted(per.items()):
            for k_ in (code, d):
                moved_mark(plan_counts, k_, "그려진 창 폭과 다른 층으로 부호를 옮겨 센 수량")
            say = (f"{code} 글이 찍힌 {n}곳은 그려진 창 폭이 {d}({items[d].width:g}) 와 같고 다른 층 같은 자리가 {d} 여서 {d} 로 옮겨 셈"
                   f"({code} 일람표 {q:g}개, 평면 {total}곳) → 부호 오기 확인")
            items[d].notes.append(say)
            c.notes.append(say)
            notes.append(say)
    if notes:
        plan_counts.a67_top = list(getattr(plan_counts, "a67_top", None) or []) + notes
    return notes
