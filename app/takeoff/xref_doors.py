"""v68: 창 그림의 X 표 가운데 부호(그 자리는 따로 세는 문)를 창마다 세어, 그 문 자리가 창 면적·유리·코킹에 겹쳐 들어 있음을 알린다.

숫자는 바꾸지 않는다. 겹친 넓이는 문 부호의 일람표 크기(폭×높이) × 창 하나에 적힌 자리 수 × 창 수량으로 어림한다.
부호 가려내기는 form_grid.x_refs, 붙이는 곳은 schedule2._parse_with_xrefs."""
import re

ITEM = "문짝 유리가 유리 면적에도 들어 있는 창 {}종 (창 그림 속 따로 세는 문, 확인)"      # 앞 글은 견적서 초안(estimate_out)이 알림 줄로 알아보는 말
_M2 = re.compile(r"\d(?:\.\d+)?\s*(?:m2|㎡)")


def attach(items, refs):
    """refs = [(부호, x, y)]. 그림 칸 하나에만 드는 자리를 그 창에 붙인다. 반환: 어느 창인지 못 정한 자리 수."""
    left = 0
    for it in items:
        if getattr(it, "xref_doors", None):
            it.xref_doors = {}
    for code, x, y in refs:
        own = [it for it in items if getattr(it, "region", None) and it.region[0] <= x <= it.region[2] and it.region[1] <= y <= it.region[3]]
        if len({it.code for it in own}) != 1:
            left += 1
            continue
        d = dict(getattr(own[0], "xref_doors", None) or {})
        d[code] = d.get(code, 0) + 1
        own[0].xref_doors = d
    return left


def _qty(d):
    q = d.get("수량")
    return float(q) if isinstance(q, (int, float)) and not isinstance(q, bool) else 0.0


def tell(items, derived, checks, metal=None, log=print, left=0):
    """확인사항 한 줄과 금속물량 알림 한 줄(수량 칸 비움). 반환: 어림한 겹침(㎡, 유리 면적이 나온 창만)."""
    detail = {d.get("부호"): d for d in ((derived or (None, []))[1] or [])}
    size = {}
    for it in items:
        if it.width and it.height:
            size.setdefault(it.code, (it.width, it.height))
    parts, total, unknown = [], 0.0, []
    for it in items:
        refs = getattr(it, "xref_doors", None)
        d = detail.get(it.code) or {}
        q = _qty(d)
        if not refs or not q:
            continue
        if (getattr(it, "pieces", None) or {}).get("frameless"):       # X 표 구간을 이미 뺀 창
            continue
        area, miss = 0.0, False
        dong = it.code.rsplit("·", 1)[0] + "·" if "·" in it.code else ""      # 동이 여럿이면 같은 동의 문 크기를 먼저
        for c, n in refs.items():
            wh = size.get(dong + c) or size.get(c)
            if wh:
                area += wh[0] * wh[1] / 1e6 * n
            else:
                miss = True
        names = ", ".join(f"{c} {n}곳" for c, n in sorted(refs.items()))
        glass = bool(_M2.search(str(d.get("유리") or "")))
        amount = f"약 {area * q:.1f}㎡" if area and not miss else "문 크기 미상"
        if glass and area and not miss:
            total += area * q
        elif glass:
            unknown.append(it.code)
        parts.append(f"{it.code} ×{q:g} ({names}: {amount}" + ("" if glass else ", 유리 면적은 원래 비어 있음") + ")")
        it.notes.append(f"그림 안에 따로 세는 문 자리(X 표 가운데 {names}) → 이 창의 면적·유리·코킹에 그 문 자리가 들어 있음, 확인")
    if not parts:
        return 0.0
    say = (f"그림 안에 따로 세는 문이 그려진 창 {len(parts)}종: 문은 문 부호로 따로 세었는데, 이 창들의 면적·유리·유리주위코킹에도 그 문 자리가 들어 있음"
           + (f" → 유리 면적에서 약 {total:.1f}㎡ 를 빼야 함(문 부호의 일람표 크기로 어림)" if total else " → 그만큼 빼야 함(넓이는 어림하지 못함)"))
    if unknown:
        say += f". 문 크기를 몰라 어림하지 못한 창: {', '.join(unknown)}"
    if left:
        say += f". 어느 창의 것인지 못 정한 문 자리 {left}곳"
    checks.insert(0, say + ": " + " / ".join(parts))
    if metal is not None:
        metal.append(("강화도어", ITEM.format(len(parts)), "", "㎡", None, "", None, say + ": " + " / ".join(parts)))
    log("주의: " + say)
    return total
