"""v67 (갈래 d): 유리·코킹 합계의 스스로 검산, 유리주위코킹이 빈 부호 알림, 창호주위코킹의 갈래별 길이. 글만 만든다(수량은 바꾸지 않는다).

run.py 가 엑셀을 쓰기 바로 앞에서 tell() 을 한 번(엑셀을 다시 쓸 때는 한 번 더) 부른다.
  - meta['_d_notes']  파생물량 시트 아래에 적는 ※ 줄(report.py 가 그대로 적는다)
  - checks           안 맞는 검산, 유리주위코킹이 빠진 부호 수와 유리 면적(확인사항)
  - meta['_d_check'] {'ok': bool, 'bad': [...], 'blank': {'n': 부호 수, 'area': ㎡, 'codes': [...]}, 'kinds': {갈래: m}}
rules.json '검산'.'사용' 을 false 로 하면 아무것도 적지 않는다(수량과는 상관없다).
"""
import math
import re

MARK = "[검산]"
BLANK = "[유리주위코킹 빠짐]"
NOSIZE = "[크기 빈칸]"
_CELL = re.compile(r"(.+?) ([\d,]*\d(?:\.\d+)?)m2(?= \[|$)")
UNREAD = "읽지 못한 칸"
LINES = ("창호주위코킹", "창호주위충전", "유리주위코킹")
KIND_SAY = ("창호주위코킹은 지금 식(네 변, 한 면, 철문 포함) 그대로다. 과거 내역은 현장마다 식이 달라 하나로 정하지 못했다"
            "(풀린 곳 가운데는 창과 유리문 둘레의 두 면이 가장 많고, 철문 둘레를 몰탈사춤으로 따로 낸 곳도 있음) — 현장 기준에 맞춰 고를 수 있게 갈래별 길이를 적는다")


def on(rules):
    c = (rules or {}).get("검산")
    return not isinstance(c, dict) or bool(c.get("사용", True))


def glass_cell(d):
    """부호별 줄의 유리 칸 → (유리 이름, 면적) 또는 None(빈칸이거나 '이름 면적m2 [꼬리]' 꼴로 끝까지 읽히지 않음)."""
    s = str(d.get("유리") or "")
    m = _CELL.match(s)
    if not m or (s[m.end():] and not (s[m.end():].startswith(" [") and s.endswith("]"))):
        return None
    return m.group(1), float(m.group(2).replace(",", ""))


def _num(v):
    """숫자 칸 → 유한한 float 또는 None(숫자로 못 읽음). 쉼표가 든 글도 읽는다."""
    if isinstance(v, bool):
        return None
    try:
        x = float(v.replace(",", "").strip() if isinstance(v, str) else v)
    except (TypeError, ValueError, AttributeError):
        return None
    return x if math.isfinite(x) else None


def sums(derived, items=None):
    """합계 줄과 부호별 줄의 합을 견준다 → [(줄 이름, 합계, 부호별 합, 부호 수)] 가운데 안 맞는 것, 견준 줄 수.
    부호별 칸에 반올림 전 값이 같이 있고 칸의 값이 그 반올림이면 반올림 전 값끼리 견준다(허용 차이 없음).
    뒤에서 칸만 바뀐 부호(문짝 유리를 뺀 부호 등)는 둘째 자리 칸을 쓰고 그런 부호마다 0.005 까지만 허용한다.
    수량이 0 인 줄도 값이 적혀 있으면 더한다. 숫자로 못 읽는 값·유한하지 않은 값·못 읽는 유리 칸은 안 맞는 것으로 낸다."""
    summ, detail = derived if isinstance(derived, (tuple, list)) and len(derived) == 2 else (None, None)
    summ = summ if isinstance(summ, dict) else {}
    detail = [d for d in detail if isinstance(d, dict)] if isinstance(detail, (list, tuple)) else []
    part, n, loose, odd = {}, {}, {}, {}
    raws, codes = {}, [d.get("부호") for d in detail]
    for it in items or ():                         # 반올림 전 값은 derived.compute 가 부호에 적어 둔 것(check_raw). 같은 부호가 두 번이면 쓰지 않는다
        c, r = getattr(it, "code", None), getattr(it, "check_raw", None)
        raws[c] = r if isinstance(r, dict) and c not in raws and codes.count(c) == 1 else None

    def raw_of(d, k):
        if k == "유리주위코킹":
            return d.get("_유리주위코킹raw")
        return d.get(f"_{k}_검산", (raws.get(d.get("부호")) or {}).get(k))

    def add(k, cell, raw):
        r = _num(raw)
        exact = r is not None and abs(round(r, 2) - cell) < 1e-9
        part[k] = part.get(k, 0.0) + (r if exact else cell)
        n[k] = n.get(k, 0) + 1
        loose[k] = loose.get(k, 0) + (not exact)
    for d in detail:
        if d.get("유리") not in (None, ""):
            g = glass_cell(d)
            if g:
                add(f"유리 {g[0]} (m2)", g[1], raw_of(d, "유리"))
            else:
                odd["유리 (m2)"] = odd.get("유리 (m2)", 0) + 1
        for k in LINES:
            if d.get(k) not in (None, ""):
                v = _num(d[k])
                if v is None:
                    odd[f"{k} (m)"] = odd.get(f"{k} (m)", 0) + 1
                else:
                    add(f"{k} (m)", v, raw_of(d, k))
    bad, seen = [], 0
    keys = set(part) | set(odd) | {k for k in summ if isinstance(k, str) and (k.startswith("유리 ") and k.endswith("(m2)") or k in tuple(f"{x} (m)" for x in LINES))}
    for k in sorted(keys):
        raw = summ.get(k, 0.0)
        a, b = _num(0.0 if raw in (None, "") else raw), part.get(k, 0.0)
        seen += 1
        if k in odd:
            bad.append((k, a if a is not None else float("nan"), b, f"{UNREAD} {odd[k]}개"))
        elif a is None or not math.isfinite(b) or abs(a - b) > 0.00501 * loose.get(k, 0) + 1e-6:
            bad.append((k, a if a is not None else float("nan"), b, n.get(k, 0)))
    return bad, seen


def blank_caulk(derived, skip=()):
    """유리 면적은 냈는데 유리주위코킹이 빈 부호 → [(부호, 유리 면적)] 큰 것부터."""
    out = []
    for d in derived[1]:
        g = glass_cell(d) if isinstance(d, dict) else None
        if g and g[1] > 0 and d.get("수량") and d.get("유리주위코킹") is None and d.get("부호") not in skip:
            out.append((d.get("부호"), g[1]))
    return sorted(out, key=lambda x: -x[1])


def nosize(items, derived):
    """수량은 있는데 크기(폭·높이)를 못 읽어 부호별 줄이 없는 부호 → [(부호, 수량)]. 이 부호들의 유리·코킹은 합계 어디에도 없다."""
    have = {d.get("부호") for d in derived[1] if isinstance(d, dict)}
    out = {}
    for it in items or ():
        q, c = getattr(it, "qty", None), getattr(it, "code", None)
        if c and c not in have and isinstance(q, (int, float)) and q > 0 and not (getattr(it, "width", None) and getattr(it, "height", None)):
            out[c] = q
    return list(out.items())


def kinds(derived):
    """창호주위코킹의 갈래별 길이(부호별 칸의 합) → {갈래: m}. 갈래를 모르는 줄은 '그 밖'."""
    out = {}
    for d in derived[1]:
        v = _num(d.get("창호주위코킹")) if isinstance(d, dict) else None
        if v is not None and d.get("수량"):
            k = d.get("_코킹갈래") or "그 밖"
            out[k] = out.get(k, 0.0) + v
    return out


def tell(items, derived, meta, checks, rules=None, log=None):
    """글을 만들어 meta 와 checks 에 적는다. 두 번 불러도 앞의 글을 지우고 다시 적는다."""
    old = set(meta.pop("_d_said", None) or ())
    checks[:] = [c for c in checks if not (isinstance(c, str) and c in old)]
    meta["_d_notes"], meta["_d_check"] = [], None
    if not derived or not on(rules):
        return None
    if not (isinstance(derived, (tuple, list)) and len(derived) == 2 and isinstance(derived[0], dict) and isinstance(derived[1], (list, tuple))):
        said = [f"{MARK} 파생물량 합계나 부호별 줄이 없어 검산하지 못함"]
        checks.extend(said)
        meta["_d_said"], meta["_d_notes"] = said, ["※ " + said[0]]
        meta["_d_check"] = {"ok": False, "bad": [], "blank": {"n": 0, "area": 0.0, "codes": []}, "kinds": {}, "seen": 0}
        return meta["_d_check"]
    said, notes = [], []
    try:
        from .derived import caulk_words
        caulk_words(items, derived[1])
    except Exception as ex:
        if log:
            log(f"조각 둘레 글 정리 실패(글만): {type(ex).__name__} {ex}")
    try:
        from .derived import FRAMELESS_CAULK
        fl = [it for it in items if (getattr(it, "pieces", None) or {}).get("frameless") and it.pieces.get("area_on")]
        if fl and all(getattr(it, "caulk_per", None) for it in fl):      # 확인사항의 '총폭 기준이라 과다 가능' 을 실제 결과대로
            new = "벽·기둥 구간을 창호 면적에서 제외함. 창호주위코킹·충전은 끊긴 조각마다의 둘레로 냄(자료 추정 기준, 파생물량_부호별 '조각 규격 확인' 칸), 실제 접합부 확인"
            checks[:] = [c.replace(FRAMELESS_CAULK, new) if isinstance(c, str) else c for c in checks]
    except Exception:
        pass
    bad, seen = sums(derived, items)
    for k, a, b, n in bad:
        said.append(f"{MARK} '{k}' 합계 {a:,.2f} 와 부호별 합 {b:,.2f}({n if isinstance(n, str) else f'부호 {n}개'})이 다름 — 파생물량과 파생물량_부호별을 견줘 볼 것")
    if not seen:
        notes.append(f"※ {MARK} 유리·코킹 줄이 하나도 없어 견줄 것이 없음(검산하지 않음)")
    else:
        notes.append(f"※ {MARK} 유리 줄·창호주위코킹·창호주위충전·유리주위코킹 {seen}줄의 합계를 부호별 칸의 합과 견줌: "
                     + ("모두 맞음(부호별 칸은 둘째 자리 반올림)" if not bad else f"{len(bad)}줄이 다름 — " + ", ".join(f"{k} {a:,.2f}/{b:,.2f}" for k, a, b, _ in bad)))
    bl = blank_caulk(derived)
    area = sum(a for _, a in bl)
    if bl:
        head = (f"{BLANK} 유리 면적은 냈으나 유리주위코킹을 못 낸 부호 {len(bl)}개, 그 유리 {area:,.1f}㎡ 몫의 코킹이 유리주위코킹 합계에 없음(그림에서 유리 칸을 못 찾음): "
                + ", ".join(f"{c} {a:,.1f}㎡" for c, a in bl[:12]) + (" …" if len(bl) > 12 else ""))
        said.append(head + " — 파생물량_부호별의 유리주위코킹 칸이 빈 줄")
        notes.append("※ " + head)
    try:
        ns = nosize(items, derived)
    except Exception:
        ns = []
    if ns:
        tot_q = sum(q for _, q in ns)
        head = (f"{NOSIZE} 크기(폭·높이)를 못 읽어 창호주위코킹·충전, 유리, 유리주위코킹을 하나도 못 낸 부호 {len(ns)}개(수량 합 {tot_q:g}개) — 위 합계에 들어 있지 않음: "
                + ", ".join(f"{c} {q:g}개" for c, q in ns[:15]) + (" …" if len(ns) > 15 else ""))
        said.append(head + " → 일람표에서 크기를 확인해 넣을 것")
        notes.append("※ " + head)
    ks = kinds(derived)
    if ks:
        tot = sum(ks.values())
        notes.append(f"※ [창호주위코킹 갈래] 합계 {tot:,.2f}m = " + " + ".join(f"{k} {v:,.2f}m" for k, v in sorted(ks.items(), key=lambda x: -x[1])) + f". {KIND_SAY}")
    checks.extend(said)
    meta["_d_said"], meta["_d_notes"] = said, notes
    meta["_d_check"] = {"ok": bool(seen) and not bad, "bad": bad, "blank": {"n": len(bl), "area": area, "codes": [c for c, _ in bl]}, "kinds": ks, "seen": seen,
                        "nosize": {"n": len(ns), "qty": sum(q for _, q in ns), "codes": [c for c, _ in ns]}}
    if log:
        log("검산: 유리·코킹 합계 " + ("견줄 줄 없음" if not seen else "모두 부호별 합과 맞음" if not bad else f"{len(bad)}줄이 부호별 합과 다름(" + ", ".join(k for k, *_ in bad) + ")")
            + (f" / 유리주위코킹을 못 낸 부호 {len(bl)}개(유리 {area:,.1f}㎡)" if bl else ""))
    return meta["_d_check"]
