"""v68 (p6): '방화셔터 종류 및 수량표'(셔터 부호 / 설치 개소 / 폭(W) / 높이(H)) 읽기. rules '자료추정'.'방화셔터표' (끄면 v67).
창호 일람표에서 이미 읽은 부호는 다시 내지 않는다(두 번 세지 않음). 금속물량 줄로만 낸다(창호 수량·코킹·유리는 그대로)."""
import re

HEAD = re.compile(r"^\s*(?:방화)?\s*셔터\s*부호\s*$")
CNT_HEAD = re.compile(r"^\s*(?:설치\s*)?(?:개\s*소|수\s*량)(?:\s*수)?\s*(?:\([^)]*\))?\s*$")
W_HEAD = re.compile(r"^\s*폭\s*(?:\(\s*W\s*\))?\s*$")
H_HEAD = re.compile(r"^\s*높\s*이\s*(?:\(\s*H\s*\))?\s*$")
KIND_HEAD = re.compile(r"^\s*셔터\s*종류\s*$")
CODE = re.compile(r"^\s*([A-Z]{0,3}SH?-?\s?\d{1,3}[A-Z]?)\s*$")
NUM = re.compile(r"^\s*(\d{1,2},?\d{3}|\d{3})\s*(?:mm)?\s*$")
TABLE_TITLE = re.compile(r"셔터.*(?:수량표|일람표)")
CNT = re.compile(r"^\s*(\d{1,3})\s*(?:개소|EA|ea)?\s*$")
DONG = re.compile(r"(\d+|(?<![A-Z])[A-Z])\s*동")                           # 표 제목의 동
FLOOR = re.compile(r"(지하|지상|(?<![A-Z])B)?\s*(\d+)\s*층")                  # 표 제목의 층
# 동·층 번호의 범위·나열은 어디까지인지 몰라 읽지 않음('종류·수량표' 의 점은 나열이 아니다)
_TO = r"\s*(?:지하|지상|B)?\s*(?:\d|[A-Za-z]\s*동|옥탑|지붕|옥상)"
# '-' 는 한쪽에 동·층이 적힌 때만 범위다('표1-1', 도면 번호 'B1-1' 은 아님)
MANY = re.compile(r"(?:\d\s*(?:동|층)?|(?<![A-Za-z])[A-Za-z](?=\s*동?\s*(?:[~∼〜,·&]|부터)\s*[A-Za-z]\s*동)(?:\s*동)?)\s*(?:[~∼〜,·&]|부터)" + _TO
                  + r"|(?:동|층)\s*(?:[~∼〜]|부터)"                 # 뒤가 무엇이든('PH층', '필로티') 범위
                  + r"|\d\s*(?:동|층)\s*-" + _TO
                  + r"|\d\s*-\s*(?:(?:지하|지상|B)?\s*\d+\s*(?:동|층)|옥탑|지붕|옥상)"
                  + r"|(?<![A-Za-z])[A-Za-z]\s*동?\s*-\s*[A-Za-z]\s*동")


def _place(title):
    """표 제목 → {("동", 이름), ("층", 지하?, 번호)}. '1층' = '지상1층', 'B1층' = '지하1층'."""
    # '101동 - 1층', '101동, 옥탑' 은 범위가 아니라 한 곳이다
    t = re.sub(r"동\s*[,·\-]\s*(?=(?:지하|지상|B)?\s*\d+\s*층|옥탑|지붕|옥상)", "동 ", title or "")
    if MANY.search(t):
        return None                                   # 적혀 있으나 어디까지인지 모름
    roof = re.findall(r"(?:옥탑|지붕|옥상)\s*(\d+\s*층|층)?", t)             # '옥탑1층' 은 지상1층이 아니다. 번호가 없으면 0
    t = re.sub(r"(?:옥탑|지붕|옥상)\s*(?:\d+\s*층|층)?", " ", t)
    return ({("동", d) for d in DONG.findall(t)}
            | {("층", "옥상", int(re.sub(r"\D", "", r) or 0)) for r in roof if re.search(r"\d", r) or not FLOOR.search(t)}
            | {("층", a in ("지하", "B"), int(n)) for a, n in FLOOR.findall(t)})


def _apart(p, q):
    """두 표가 서로 다른 곳의 것인가: 둘 다 동을 적었고 다르거나, 둘 다 층을 적었고 다를 때만(동 표와 층 표는 겹칠 수 있음)."""
    if p is None or q is None:
        return False
    for axis in ("동", "층"):
        a, b = {x for x in p if x[0] == axis}, {x for x in q if x[0] == axis}
        if a and b and not a & b:
            up, vp = {x[2] for x in a if x[1:2] == ("옥상",)}, {x[2] for x in b if x[1:2] == ("옥상",)}
            if up and vp and (0 in up or 0 in vp):
                continue                              # '옥탑' 과 '옥탑1층' 은 같은 곳일 수 있다
            return True
    return False


def _key(c):
    return re.sub(r"(?<![0-9])0+(?=[0-9])", "", re.sub(r"[^A-Z0-9]", "", (c or "").upper()))


def _table(f, hd):
    """머리글 hd 의 표 → 행 목록."""
    sz = max(hd.size or 1, 1e-9)
    near = [t for t in f.texts if abs(t.cy - hd.cy) <= 4 * sz and hd.cx < t.cx <= hd.cx + 80 * sz]
    # 오른쪽 옆 표의 칸은 쓰지 않는다
    right = min((t.cx for t in near if HEAD.match(t.text or "")), default=float("inf"))
    near = [t for t in near if t.cx < right]
    col = {}
    for name, rx in (("n", CNT_HEAD), ("w", W_HEAD), ("h", H_HEAD), ("kind", KIND_HEAD)):
        c = [t for t in near if rx.search(t.text or "")]
        if c:        # 같은 줄의 머리글 먼저
            col[name] = min(c, key=lambda t: (abs(t.cy - hd.cy) > 1.5 * sz, t.cx - hd.cx)).cx
    if not {"n", "w", "h"} <= set(col):
        return []
    xs = sorted([hd.cx] + list(col.values()))
    gap = min((b - a for a, b in zip(xs, xs[1:]) if b - a > sz), default=8 * sz)
    code_gap = max(gap, min(x for x in col.values() if x > hd.cx) - hd.cx) if any(x > hd.cx for x in col.values()) else gap
    # 같은 열 아래의 다음 표 머리글에서 끊는다
    below = min((t.cy for t in f.texts if HEAD.match(t.text or "") and t.cy > hd.cy + sz and abs(t.cx - hd.cx) <= 0.45 * code_gap), default=float("inf"))
    codes = sorted((t for t in f.texts if CODE.match(t.text or "") and hd.cy < t.cy < below and abs(t.cx - hd.cx) <= 0.45 * code_gap), key=lambda t: t.cy)
    out, last, at = [], hd.cy, []
    for t in codes:
        # 60글자 높이 아래는 줄이 이어질 때만(그 아래 다른 표를 잇지 않음)
        if t.cy - hd.cy > 60 * sz and t.cy - last > 10 * sz:
            break
        if any(abs(t.cx - u.cx) <= 0.5 * sz and abs(t.cy - u.cy) <= 0.5 * sz for u in at):
            continue
        at.append(t)
        # 한 줄은 셔터 하나다: 같은 줄에 머리글에 더 가까운 부호가 있으면 이것은 옆 열의 글(계단·구획 기호)
        if any(u is not t and abs(u.cy - t.cy) <= 0.6 * sz and abs(u.cx - hd.cx) < abs(t.cx - hd.cx) - 0.5 * sz for u in codes):
            continue

        def cell(name, rx):
            if name not in col:
                return None
            c = [u for u in f.texts if abs(u.cy - t.cy) <= 1.2 * sz and abs(u.cx - col[name]) <= 0.45 * gap and (rx is None or rx.match(u.text or ""))]
            return min(c, key=lambda u: (abs(u.cy - t.cy), abs(u.cx - col[name]))).text.strip() if c else None
        n, w, h = cell("n", CNT), cell("w", NUM), cell("h", NUM)
        if w is None and h is None and n is None:
            continue
        last = t.cy
        out.append({"code": CODE.match(t.text).group(1).replace(" ", ""), "n": int(CNT.match(n).group(1)) if n else None,
                    "w": int(NUM.match(w).group(1).replace(",", "")) if w else None,
                    "h": int(NUM.match(h).group(1).replace(",", "")) if h else None, "kind": cell("kind", None)})
    return out


def read(frames):
    """표 → [{code, n, w, h, kind, frame, where, parts, dup}]. 완전히 같은 표의 반복은 한 번, 한 표 안의 같은 부호·크기 행은 더한다.
    같은 부호가 다른 수량표에도 있으면 표 제목의 동·층이 서로 다를 때만 더하고, 아니면 개소를 비운다(dup = 표 수).
    한 칸이라도 못 읽으면 그 값은 None."""
    seen, merged, tables, count = {}, {}, {}, 0
    for f in frames:
        for hd in [t for t in f.texts if HEAD.match(t.text or "")]:
            rs = _table(f, hd)
            sig = tuple(sorted((_key(x["code"]), str(x["n"]), str(x["w"]), str(x["h"]), "".join((x["kind"] or "").split())) for x in rs))
            if not rs:
                continue
            sz = max(hd.size or 1, 1e-9)
            title = next((t.text.strip() for t in sorted(f.texts, key=lambda t: (round(abs(t.cy - hd.cy) / sz), abs(t.cx - hd.cx)))
                          if TABLE_TITLE.search(t.text or "") and abs(t.cy - hd.cy) <= 10 * sz and abs(t.cx - hd.cx) <= 60 * sz), None)
            place = _place(title)
            # 완전히 같은 표는 사본으로 보고 한 번. 제목의 동·층이 서로 다르면 다른 표. 범위·나열 제목(None)은 같은 제목만 사본
            said = "".join((title or "").split())
            if any(s == said or (p is not None and place is not None and (p == place or not p or not place))
                   for p, s in seen.get(sig, ())):
                continue
            seen.setdefault(sig, []).append((place, said))
            count += 1
            for x in rs:
                k = (_key(x["code"]), x["w"], x["h"], "".join((x["kind"] or "").split()))
                tables.setdefault(k[0], {})[count] = place
                m = merged.get(k)
                if m is None:
                    merged[k] = dict(x, frame=f, where=title or f"도면 파일 {getattr(f, 'source', '') or ''}의 수량표".strip(), parts=[x["n"]])
                else:
                    m["parts"].append(x["n"])
                    m["n"] = None if m["n"] is None or x["n"] is None else m["n"] + x["n"]
    for k, m in merged.items():
        places = list(tables[k[0]].values())
        apart = all(_apart(p, q) for i, p in enumerate(places) for q in places[:i])
        m["dup"] = len(places) if len(places) > 1 and not apart else 0
        if m["dup"]:
            m["n"] = None
    return list(merged.values())


def rows(frames, items, jaryo):
    """금속물량 줄 튜플 목록."""
    if not isinstance(jaryo, dict) or not jaryo.get("사용"):
        return []
    r = jaryo.get("방화셔터표")
    if not isinstance(r, dict) or not r.get("사용", True):
        return []
    plan = {_key(it.code): it.code for it in items or () if getattr(it, "sheet", "") == "(평면도에만)" and not getattr(it, "width", None)}
    have = {_key(it.code) for it in items or ()} - set(plan)
    out = []
    for x in read(frames):
        if _key(x["code"]) in have:
            continue
        ok = all(x[k] is not None for k in ("n", "w", "h")) and x["n"] > 0
        spec = f"{x['w']:,}×{x['h']:,}" if x["w"] is not None and x["h"] is not None else "크기 못 읽음"
        cnt = "개소 못 읽음" if x["n"] is None else f"설치 {x['n']}개소"
        if x["dup"]:
            cnt = (f"수량표 {x['dup']}곳에 같은 부호가 있음(개소 {', '.join('?' if v is None else str(v) for v in x['parts'])}). "
                   "나눠 적은 것인지 겹쳐 적은 것인지 몰라 수량을 비움")
        elif len(x["parts"]) > 1:
            cnt += f"(표의 행 {len(x['parts'])}개를 더함: {' + '.join('?' if v is None else str(v) for v in x['parts'])}, 같은 셔터를 두 번 적은 것이 아닌지 확인)"
        if _key(x["code"]) in plan:       # 수량은 창호물량의 평면도 수 한 번, 표의 규격·개수는 비교용
            out.append(("방화셔터", "방화셔터 (수량표, 비교용)", f"{x['code']} {spec}", "개소", None, "", None,
                        f"셔터 종류 및 수량표의 값({x['where']}): 부호 {x['code']}, {cnt}, {x['kind'] or '종류 글 없음'}. "
                        f"평면도에 찍힌 {plan[_key(x['code'])]} 는 창호물량에 이미 셈(다시 더하지 않음). 개수·규격을 표와 대조 → 확인"))
            continue
        why = (f"셔터 종류 및 수량표의 값({x['where']}): 부호 {x['code']}, {cnt}, {x['kind'] or '종류 글 없음'}"
               + ". 창호 일람표에는 없는 부호라 창호물량·코킹에는 넣지 않음. 평면도 위치는 대조하지 않음")
        if ok:
            out.append(("방화셔터", f"방화셔터 ({x['kind'] or '종류 미상'})", f"{x['code']} {spec}", "개소", x["n"], "", None, why + " → 확인"))
        else:
            tail = "여러 수량표에 같은 부호" if x["dup"] else "표에 0개소" if x["n"] == 0 else "못 읽은 칸 있음"
            out.append(("방화셔터", "방화셔터 (수량표, 확인 필요)", f"{x['code']} {spec}", "개소", x["n"] or None, "", None, why + f" / {tail} → 확인"))
    return out
