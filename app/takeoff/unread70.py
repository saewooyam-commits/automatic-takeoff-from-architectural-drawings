"""v70: 일람표 장에 창호 부호처럼 보이는 글이 있는데 결과에 없으면 알린다(수량·크기는 바꾸지 않는다).

처음 보는 양식에서는 일람표 장을 찾고도 부호를 몇 개만 읽거나(76개 중 1개), 장 자체를 일람표로 못 알아보는 일이 있다.
그때 나온 몇 줄만 보면 다 읽은 것처럼 보인다. 여기서는 읽는 방법과 따로, 글의 모양만 보고 부호를 모아 결과와 견준다.

  · 부호 글: 'FSD-1' 처럼 한 덩어리이거나, 종류 글자('FSD') 바로 위·아래·옆에 번호('1', '3a', 크기 '23.9X24')가 있는 것
  · 보는 곳: 일람표로 읽은 장, 도곽 밖. 일람표를 한 부호도 못 읽었으면 나머지 장도
스위치: rules.json '빠진종류.일람표못읽은부호' (끄면 알리지 않음)
"""
import re
from collections import Counter

from .schedule import normalize_code
from .silent_drop import KNOWN

NUM = r"\d{1,3}(?:-\d{1,2})?[A-Za-z]?"
SIZE = r"(?:\d{1,2}-)?\d{1,3}(?:\.\d{1,2})?\s*[Xx×]\s*\d{1,3}(?:\.\d{1,2})?"
ONE = re.compile(r"([A-Z]{2,5})\s*-\s*(%s)" % NUM)
ONLY_NUM, ONLY_SIZE = re.compile(NUM), re.compile(SIZE)
TYPE = re.compile(r"[A-Z]{2,5}")
MORE = frozenset("FSSW FSAD FSPD SPD FASD CAD CAW ASSD AAD ADW SSAD SGPD SGD AWD FPD FSDW HD RSD SST RS PPW".split())


def key(code):
    """견줄 때 쓰는 부호: 동 이름·(2)·앞자리 0·대소문자·빈칸을 뗀 것"""
    c = re.sub(r"\(\d+\)$", "", code.split("·")[-1]).upper()
    return re.sub(r"(?<![\d.])0+(?=\d)", "", re.sub(r"\s|×", lambda m: "X" if m.group() == "×" else "", c))


def codes(texts, types=()):
    """글 목록 → {부호: 자리 수}. types: 결과에 이미 있는 종류"""
    ok, out = KNOWN | MORE | set(types), Counter()
    words = [(t, (t.text or "").strip()) for t in texts]
    nums = [(t, w) for t, w in words if ONLY_NUM.fullmatch(w) or ONLY_SIZE.fullmatch(w)]
    nums.sort(key=lambda q: q[0].cy)
    from bisect import bisect_left, bisect_right
    ys, near = [t.cy for t, _ in nums], []
    for k, (t, w) in enumerate(words):
        m = ONE.fullmatch(w)
        if m:
            if m.group(1) in ok:
                out[key(normalize_code(*m.groups()))] += 1
            continue
        if not TYPE.fullmatch(w) or w not in ok:
            continue
        h = min(t.y1 - t.y0, t.x1 - t.x0) or 1
        for i in range(bisect_left(ys, t.cy - 3 * h), bisect_right(ys, t.cy + 3 * h)):
            u, n = nums[i]
            hu = min(u.y1 - u.y0, u.x1 - u.x0) or 1
            if re.fullmatch(r"[4-9]\d0", n):      # 부호 곁의 폭 치수(700, 750)
                continue
            if not .4 * h <= max(u.y1 - u.y0, hu) <= 2.5 * h:
                continue
            dx, dy = abs(u.cx - t.cx), abs(u.cy - t.cy)
            if dy >= .6 * h and dx <= 1.2 * h:      # 위·아래로 나란한 것(원 안 두 줄)
                near.append((dx + dy, k, i, w, n))
    used = set()
    for _, k, i, w, n in sorted(near):              # 가까운 짝부터(글 저장 순서와 상관없게)
        if ("종류", k) not in used and i not in used:
            used |= {("종류", k), i}
            out[key(w + "-" + re.sub(r"\s", "", n) if ONLY_SIZE.fullmatch(n) else normalize_code(w, n))] += 1
    return out


def look(sched, loose, others, have, gone=(), read=True):
    """sched·others: 장 목록, loose: 도곽 밖 글의 [부호 Counter], have: 결과에 있는 부호, gone: 까닭을 이미 적고 뺀 부호, read: 일람표에서 부호를 하나라도 읽었나(아니면 others 도 본다).
    → (못 읽은 부호 Counter, 보인 부호 수)"""
    types = {c.split("·")[-1].split("-")[0] for c in have}
    seen = Counter()
    for f in list(sched) + ([] if read else list(others)):
        seen += codes(f.texts, types)
    for c in loose:
        seen += c
    known = {key(c) for c in list(have) + list(gone)}
    base = {re.sub(r"(?<=\d)[A-Z]$", "", k) for k in known}
    miss = Counter({c: n for c, n in seen.items() if c not in known and c not in base})
    return miss, len(seen)


def message(miss, total):
    """확인사항 글과 크게 알릴지(셋 이상이고 보인 부호의 1할 넘게 못 읽었을 때)"""
    if not miss:
        return None, False
    c = sorted(miss)
    say = f"도면에 창호 부호처럼 적힌 글 {total}가지 가운데 {len(c)}가지가 결과에 없음(읽지 못했거나 다른 곳을 가리키는 글): " + ", ".join(c[:30]) + (f" … 외 {len(c) - 30}가지" if len(c) > 30 else "") + " → 도면 확인"
    return say, len(c) >= 3 and len(c) > .1 * total
