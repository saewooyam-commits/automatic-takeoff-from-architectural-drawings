"""파생 물량: 창호 1개에서 따라 나오는 유리·코킹·충전·철물 물량.

규칙은 RULES(아래 기본값)로 정의하고, 회사별로 rules.json으로 덮어쓸 수 있다.
  - 창호주위 코킹/충전(m) = Σ 둘레 × 면수 × 수량   (대상 종류 필터)
  - 유리(m²)             = Σ W×H × 수량  을 유리 사양(두께·종류)별로 묶음
  - 유리주위 코킹(m)      = Σ 유리 칸 둘레 × 면수 × 수량  (형판에서 유리 칸 분할)
  - 철물                = 일람표 '부속 철물' 칸 글에서 품목·개수·단위(원문) 읽기 × 수량. 개수 없는 품목·기본값은 합계에 넣지 않음(v32)
"""
import json
import os
import re
from collections import defaultdict

# 규칙표. "_출처" 는 값의 근거: "일반" = 업계 통상 기준, "현장맞춤" = 한 현장의 견적서 숫자에 맞춰 정한 값(다른 현장 검증 전).
RULES = {
    "창호주위코킹": {"면수": 1, "제외종류": ["WD", "PD", "ABS", "SH", "ST"], "단위": "m",
                 "_출처": "일반. 회사마다 기준이 다를 수 있으니 확인해서 고쳐 쓴다"},
    "창호주위충전": {"면수": 1, "제외종류": ["WD", "PD", "ABS", "SH", "ST"], "단위": "m", "_출처": "일반"},
    "유리주위코킹": {"면수": 2, "최소유리폭": 150, "단위": "m", "_출처": "일반(유리 양면)"},
    "유리": {"제외종류": ["WD", "PD", "ABS", "SH", "ST", "SD", "FSD"], "단위": "m2", "_출처": "일반"},
    "다층창호": {"높이기준_mm": 4500, "항상종류": ["ACW", "CW", "SCW"], "항상종류_최소높이_mm": 3000,
              "_출처": "현장맞춤. 이 높이 이상 창이 여러 층 평면에 나오면 한 덩어리로 봄. 커튼월 종류라도 3m 미만 작은 창은 보통 창(E현장 ACW-5)"},
    "트렌치": {"손잡이_개당": 2, "마구리앵글_면수": 2,
             "_출처": "현장맞춤. 한 현장 값에 맞춘 것이라 확인 필요"},
    "계단난간": {"꺾임길이_m": 1.3, "측수": 1, "_출처": "계단참 깊이를 도면 치수에서 못 읽을 때 1개소당 길이. 측수 1=한 줄 2=양쪽"},
    "철물": {"문짝당기본": {"도어클로저": 1, "피봇힌지": 1, "도어스톱": 1},
             "기본적용종류": ["FSD", "SD"], "양개문폭": 1500,
             "_출처": "v32(2026-11-28): 철물 수량은 일람표에 적힌 품목·개수만(개수 없으면 수량 비움). 문짝당기본은 현장맞춤 값이라 수량·합계에 넣지 않고 '철물 확인' 칸에 참고로만 적는다(산출기준 0절, 5-2). 양개문폭은 문짝 수 판정(양개문에 1EA 로 적힌 품목 표시)에만 쓴다"},
}

# 견적서 항목 찾기용 (파생 항목 → 견적서 품목명 정규식)
EST_MATCH = {
    "창호주위코킹 (m)": r"창호\s*주위.*코킹|창호.*방수\s*코킹|외벽\s*창호.*코킹",
    "창호주위충전 (m)": r"우레탄|충전",
    "유리주위코킹 (m)": r"유리\s*주위.*코킹|유리\s*코킹",
    "도어클로저 (조)": r"도어\s*클로[저져]|도어\s*체크|도아\s*체크",
    "피봇힌지 (조)": r"피[봇벗]\s*힌지",
    "플로어힌지 (조)": r"플로어\s*힌지|후로아\s*힌지",
    "도어록 (조)": r"(?<!디지털)(?<!디지탈)도어\s*[록락]|도아\s*록|도어\s*핸들",
    "디지털도어록 (조)": r"디지[털탈]\s*도어\s*록",
    "도어스톱 (조)": r"도어\s*스[톱탑]",
}

# ---------------------------------------------------------------------------------------------------------
# 철물 (v32 1차, 2026-11-28): 일람표 '부속 철물' 행(또는 사양 글)의 철물 글을 원문 낱말·개수·단위 그대로 읽는다.
#  - 개수를 못 읽으면 1로 치지 않는다(수량 없음 + 확인 표시). 단위(조/EA/개/개소)는 원문 그대로.
#  - 기본값(A현장 '문짝당기본')은 도면 표기가 아니므로 확정 수량·합계에 넣지 않는다(산출기준 0절, 5-2).
#  - 줄 이름은 도면 낱말(예: '후로아힌지', '방화용도어체크', '도어록(볼형)'). 같은 것끼리 묶은 이름(HW 의 표준 이름)은 참고로만.
HW = [  # (묶음 이름(참고), 정규식) — 앞에 있는 것이 먼저 잡는다(겹치는 글자는 한 번만)
    ("플로어힌지", r"플로어\s*힌지|후로아\s*힌지|FLOOR\s*HINGE|FLOOR\s*CLOSERS?"),
    ("피봇힌지", r"피[봇벗]\s*힌지|PIVOT\s*HINGE"),
    ("오토힌지", r"오토\s*힌지|AUTO\s*HINGE"),
    ("일반힌지", r"정첩|경첩|BUTT\s*HINGE|PIN\s*HINGE|(?<![봇벗어아토])힌지"),
    ("디지털도어록", r"디지[털탈]\s*도어\s*[록락]|DIGITAL\s*DOOR\s*LOCK|번호키"),
    ("도어클로저", r"도[어아오]\s*체크|도어첵|도[어아]\s*클로[저져]|DOOR\s*CLOSER|자동\s*폐쇄\s*장치"),
    ("도어록", r"도[어아]\s*[록락]|레버\s*록|실린더\s*록|잠금\s*장치|DOOR\s*LOCK"),
    ("도어스톱", r"도[어아]\s*스[톱탑]|도[어아]\s*스토[퍼파]|DOOR\s*STOP(?:PER)?|말굽"),
    ("손잡이", r"손잡이|핸들|풀\s*바|PULL|HANDLE"),
    ("패닉바", r"패닉\s*바|PANIC"),
]
_HW_ALL = [(g, re.compile(p, re.I)) for g, p in HW]
# 품목 뒤 개수: '(볼형)'·'(90º)' 같은 괄호 주기 뒤 숫자도 허용. '일식 2개소' 는 개소 2(표기 그대로 표시)
_CNT = re.compile(r"^\s*(?:\([^)]{0,16}\))?\s*[:x×*]?\s*(?:(일식)\s*)?(\d+)\s*(조|개소|개|EA|ea|SET|set|SETS)(?![A-Za-z])")
_PAREN_AFTER = re.compile(r"^\s*\([^)]{0,16}\)")
# 품목 이름이 아닌 설치 높이·지름 주기('(손잡이 높이 :800~900mm)')는 지운다
_NOTE_PAREN = re.compile(r"\([^()]*(?:높이|지름|중심|mm|MM|㎜|간격)[^()]*\)")
_LUMP = re.compile(r"철물|일식|일체|부속|제작|SUPPLY|BY\s*OTHERS", re.I)
_REF = re.compile(r"(하드웨어|HARDWARE|H/W)\s*(리스트|LIST|일람표|SET|SCHEDULE)?\s*(참조|REF)", re.I)


def _split_hw(text):
    """쉼표·빗금·가운뎃점으로 나눈다(괄호 안은 나누지 않음)."""
    out, cur, depth = [], "", 0
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if depth == 0 and ch in ",/、;·\n":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [s.strip() for s in out if s.strip()]


def hw_group(name):
    """원문 낱말(또는 'X (조)' 같은 줄 이름) → 묶음 이름(참고). 못 정하면 None."""
    n = re.sub(r"\s*\([^)]*\)\s*$", "", name or "")
    for g, rx in _HW_ALL:
        if rx.search(n):
            return g
    return None


def parse_hardware(text, prefix=False):
    """철물 글 → {'items': [{group, raw, n, unit, note}], 'lumps': [원문], 'unknown': [원문], 'ref': bool}.
    n 이 None 이면 개수 표기가 없는 것(1로 치지 않는다).
    prefix: 칸 글이 꾸밈말 한 낱말로 시작하면('스텐레스 손잡이 2조') 그 낱말까지 원문 이름으로 — 부속 철물 칸 글에만 쓴다(사양 글에서는 '철부페인트 도어록' 처럼 엉뚱한 낱말이 붙는다)."""
    t = _NOTE_PAREN.sub(" ", text or "")
    items, lumps, unknown = [], [], []
    for seg in _split_hw(t):
        taken, found = [], []
        for g, rx in _HW_ALL:
            for m in rx.finditer(seg):
                if any(a <= m.start() < b or a < m.end() <= b for a, b in taken):
                    continue
                s, e = m.start(), m.end()
                # 원문 낱말: 앞에 붙은 글자(방화용·황동·스텐레스 X)와 뒤 괄호 주기((볼형), (방화용))까지
                pre = re.search(r"[가-힣A-Za-z]+$", seg[:s])
                if pre and not any(a <= pre.start() < b for a, b in taken):
                    s = pre.start()
                else:
                    # 칸 글이 '스텐레스 손잡이 2조' 처럼 꾸밈말 한 낱말로 시작하면 그 낱말까지 원문 이름으로
                    w = re.fullmatch(r"\s*([가-힣A-Za-z]+)\s+", seg[:s])
                    if prefix and w and not taken:
                        s = w.start(1)
                pa = _PAREN_AFTER.match(seg[e:])
                raw_end = e + (pa.end() if pa else 0)
                cm = _CNT.match(seg[e:])
                n = unit = note = None
                if cm:
                    n, unit = float(cm.group(2)), cm.group(3).upper() if cm.group(3).lower() in ("ea", "set", "sets") else cm.group(3)
                    if cm.group(1):
                        note = "'일식 N개소' 표기"
                    end = e + cm.end()
                else:
                    end = raw_end
                taken.append((s, end))
                found.append({"group": g, "raw": re.sub(r"\s+", " ", seg[s:raw_end]).strip(), "n": n, "unit": unit, "note": note, "at": s})
        found.sort(key=lambda d: d["at"])
        for d in found:
            d.pop("at")
        items += found
        rest = seg
        for a, b in sorted(taken, reverse=True):
            rest = rest[:a] + " " + rest[b:]
        rest = rest.strip(" ,.-")
        if rest:
            (lumps if _LUMP.search(rest) else unknown).append(rest)
    return {"items": items, "lumps": lumps, "unknown": unknown, "ref": bool(_REF.search(text or ""))}


def load_rules(path=None):
    r = json.loads(json.dumps(RULES))
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for k, v in json.load(f).items():
                if isinstance(v, dict):
                    r.setdefault(k, {}).update(v)
                else:
                    r[k] = v
    return r


def glass_label(text):
    """유리 사양 글자 → '24T 로이복층' 같은 묶음 이름."""
    t = text or ""
    th = None
    # 두께 후보를 모두 모아, 3mm 이상인 첫 값을 유리 두께로 본다
    # (같은 글에 '50X150X1.2t'(틀 두께)와 '24(일반6,Ar12,로이6)'(유리)가 함께 있는 일이 흔하다)
    cands = []
    for pat in (r"(\d{1,2}(?:\.\d+)?)\s*(?:T|t|mm|MM|㎜)(?![a-zA-Z])",
                r"THK\s*(\d{1,2}(?:\.\d+)?)",
                r"(?<![A-Za-z])T\s*=?\s*(\d{1,2}(?:\.\d+)?)(?!\d)",
                r"(?<![\d.])(\d{2})\s*\((?=[^)]*(?:Ar|AR|Air|일반|로이|LE|CL))"):      # '24(일반6, Ar12, 로이6)' : 괄호 앞 총두께
        for m in re.finditer(pat, t, re.I):
            if float(m.group(1)) >= 3:          # 3mm 미만은 유리가 아니라 틀 두께(T.1.2, 1.6T 등)
                cands.append((m.start(), m.group(1)))
    if cands:
        th = min(cands)[1]                      # 글에서 먼저 나오는 것(고정창 24 / 여닫이 28 이면 24)
    else:
        m = re.search(r"\(?\s*(\d{1,2})\s*(?:LE|CL|C)?\s*\+\s*(\d{1,2})\s*(?:A|AR|AIR)?\s*\+\s*(\d{1,2})", t, re.I)
        if m:
            th = str(sum(int(x) for x in m.groups()))
    kind = []
    for k, pat in (("삼중", r"삼중|트리플"), ("복층", r"복층|페어|\d+\s*A\b|\+\s*\d+\s*A"), ("로이", r"로이|LOW-?E|LE\b"),
                   ("강화", r"강화|TEMP"), ("접합", r"접합|PVB"), ("반강화", r"반강화|배강도|H/S")):
        if re.search(pat, t, re.I):
            kind.append(k)
    if "삼중" in kind and "복층" in kind:
        kind.remove("복층")
    if not th and not kind:
        return None
    return f"{th + 'T ' if th else ''}{''.join(kind) or '유리'}".strip()


def glass_layers(item):
    """이중창(외부/내부 유리 따로, '이중창', '사중 미서기')이면 2, 아니면 1."""
    txt = " ".join(x for x in (item.name, item.glass, getattr(item, "spec_text", "")) if x)
    if (re.search(r"외부\s*[:：]", txt) and re.search(r"내부\s*[:：]", txt)) or re.search(r"이중\s*창|사중|4중", txt):
        return 2
    return 1


def leaves(item, double_w=1500):
    """문짝 수: 폭이 양개문폭 이상이거나 '쌍/양개/플러쉬볼트' 표기가 있으면 2."""
    txt = " ".join(x for x in (item.name, item.hardware, getattr(item, "spec_text", "")) if x)
    if re.search(r"쌍여닫|양개|쌍문|플러쉬\s*볼트|FLUSH", txt, re.I):
        return 2
    return 2 if (item.width or 0) >= double_w else 1


def pane_perimeter(item, tol=15, min_w=150):
    """형판(일람표 입면 그림)에서 유리 칸을 찾아 칸 둘레 합(m, 1개당).

    모든 가로·세로 선 위치로 격자를 만들고, 창틀처럼 얇은 칸(min_w 미만)은 벽으로 본다.
    이웃 칸 사이에 선이 없으면 같은 유리로 합친다(합집합). 합쳐진 덩어리 하나 = 유리 한 장.
    """
    try:
        from .elevmatch import make_template
        tp = make_template(item, tol)
    except Exception:
        tp = None
    if not tp:
        return None, 0
    W, H, parts = tp

    def uniq(vals):
        out = []
        for v in sorted(vals):
            if not out or v - out[-1] > tol:
                out.append(v)
        return out
    xs = uniq([0.0, float(W)] + [p[1] for p in parts if p[0] == "v" and (p[3] - p[2]) >= 50])
    ys = uniq([0.0, float(H)] + [p[1] for p in parts if p[0] == "h" and (p[3] - p[2]) >= 50])
    if len(xs) * len(ys) > 40000:
        return None, 0

    def cover(kind, c, a, b):
        tot = []
        for p in parts:
            if p[0] == kind and abs(p[1] - c) <= tol * 1.5 and p[3] > a and p[2] < b:
                tot.append((max(p[2], a), min(p[3], b)))
        tot.sort()
        s_, e_, acc = None, None, 0.0
        for x, y in tot:
            if e_ is None or x > e_:
                if e_ is not None:
                    acc += e_ - s_
                s_, e_ = x, y
            else:
                e_ = max(e_, y)
        if e_ is not None:
            acc += e_ - s_
        return acc / max(b - a, 1e-9)

    nx, ny = len(xs) - 1, len(ys) - 1
    # 얇은 칸(창틀)은 합친 다음 덩어리 크기로 판단한다 (격자 간격만 보고 버리면 큰 유리가 잘림)
    ok = [[True for j in range(ny)] for i in range(nx)]
    parent = {}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    for i in range(nx):
        for j in range(ny):
            if ok[i][j]:
                parent[(i, j)] = (i, j)
    for i in range(nx):
        for j in range(ny):
            if not ok[i][j]:
                continue
            if i + 1 < nx and ok[i + 1][j] and cover("v", xs[i + 1], ys[j], ys[j + 1]) < 0.9:
                union((i, j), (i + 1, j))
            if j + 1 < ny and ok[i][j + 1] and cover("h", ys[j + 1], xs[i], xs[i + 1]) < 0.9:
                union((i, j), (i, j + 1))
    regions = defaultdict(list)
    for c in parent:
        regions[find(c)].append(c)
    total, n = 0.0, 0
    for cells in regions.values():
        i0 = min(c[0] for c in cells); i1 = max(c[0] for c in cells)
        j0 = min(c[1] for c in cells); j1 = max(c[1] for c in cells)
        # 덩어리가 바깥 테두리를 뚫고 나가면(선이 없는 빈 공간) 유리로 보지 않음
        if (i1 - i0 + 1) * (j1 - j0 + 1) != len(cells):
            continue
        w, h = xs[i1 + 1] - xs[i0], ys[j1 + 1] - ys[j0]
        if w < min_w or h < min_w:
            continue
        if min(cover("v", xs[i0], ys[j0], ys[j1 + 1]), cover("v", xs[i1 + 1], ys[j0], ys[j1 + 1]),
               cover("h", ys[j0], xs[i0], xs[i1 + 1]), cover("h", ys[j1 + 1], xs[i0], xs[i1 + 1])) < 0.6:
            continue
        total += 2 * (w + h) / 1000
        n += 1
    return (total if n else None), n


def _ckey(c):
    """부호 비교용(floor_metal._code_key 와 같은 규칙): 띄어쓰기·하이픈 없애고 숫자 앞 0 을 뗀다."""
    k = re.sub(r"[\s\-]", "", c or "").upper()
    return re.sub(r"(?<=[A-Z])0+(?=\d)", "", k)


def compute(items, final_qty, rules=None, hw_set=None):
    """반환: (요약 rows, 부호별 상세 rows)
    hw_set: 하드웨어 SET 양식에서 철물을 읽은 결과(floor_metal.hardware_set_read). 그 표에 나온 문 부호의 철물은
    금속물량 '철물' 줄에서 세므로, 여기(창호일람표 글)서는 합계에 넣지 않는다(같은 문의 철물을 두 번 세지 않게, 철물 2차)."""
    R = rules or load_rules()
    covered = {_ckey(c) for c in ((hw_set or {}).get("covered") or ())}
    summ = defaultdict(float)
    detail = []
    for it in items:
        q = final_qty.get(it.code, (it.qty,))[0] if final_qty else it.qty
        if not q or not it.width or not it.height:
            continue
        W, H = it.width, it.height
        per = 2 * (W + H) / 1000
        # v32 1단계: run.py 가 빈 frame 에 spec_text 를 복사해 두므로(엑셀 '프레임' 칸 표시용) 두 칸이 같은 글이면 한 번만 쓴다.
        # 칸 안에서 원래 반복된 낱말은 지우지 않는다(같은 글 '전체'가 같을 때만 뺀다).
        _parts = []
        for x in (getattr(it, "spec_text", ""), it.frame, it.glass, it.hardware):
            if x and x not in _parts:
                _parts.append(x)
        spec = " ".join(_parts)
        row = {"부호": it.code, "W": W, "H": H, "수량": q, "둘레(m/개)": round(per, 3)}
        for key in ("창호주위코킹", "창호주위충전"):
            r = R[key]
            if it.type not in r.get("제외종류", []):
                v = per * r.get("면수", 1) * q
                summ[f"{key} (m)"] += v
                row[key] = round(v, 2)
        g = glass_label(it.glass or spec)
        layers = glass_layers(it)
        if layers > 1:
            row["유리겹"] = layers
        if it.type not in R["유리"].get("제외종류", []) and g:
            a = W * H / 1e6 * q * layers
            summ[f"유리 {g} (m2)"] += a
            row["유리"] = f"{g} {a:.2f}m2"
        pp, n = pane_perimeter(it, min_w=R["유리주위코킹"].get("최소유리폭", 150))
        if pp and it.type not in R["유리"].get("제외종류", []):
            v = pp * R["유리주위코킹"].get("면수", 2) * q * layers
            summ["유리주위코킹 (m)"] += v
            row["유리칸"] = n
            row["유리주위코킹"] = round(v, 2)
        if re.search(r"D|ST", it.type or ""):
            if hw_set and (_ckey(it.code) in covered or getattr(it, "layout", "") == "doorlist"):
                # 하드웨어 SET 표가 이 문의 철물을 적었다 → 창호일람표 글의 철물은 세지 않고 출처만 남긴다
                tmp = defaultdict(float)
                _hardware_row(it, spec, q, R["철물"], row, tmp)
                row["철물 출처"] = "하드웨어 SET 표(금속물량 '철물' 줄에서 셈)"
                row["철물 확인"] = ("이 문 철물은 하드웨어 일람표 SET 로 셈 — 창호일람표 글 철물은 합계 제외(두 번 세지 않음)"
                                  + (f". 창호일람표 글에서 읽힌 것: {row['철물']}" if row.get("철물") else ""))
                row.pop("철물", None)
            else:
                _hardware_row(it, spec, q, R["철물"], row, summ)
        detail.append(row)
    return dict(summ), detail


def _hw_fmt(d):
    """부호별 '철물' 칸 한 품목: 묶음 이름 + 개수 + 원문 단위 (+ 원문 낱말). 회귀검사가 '플로어힌지N' 을 읽는다."""
    s = f"{d['group']}{d['n']:g}{d['unit']}"
    if d["raw"].replace(" ", "") != d["group"]:
        s += f"(원문 {d['raw']})"
    return s


def _hardware_row(it, spec, q, RH, row, summ):
    """v32 1차(2026-11-28): 문 한 부호의 철물. 확정(개수가 적힌 품목)만 합계에 넣고, 나머지는 '철물 확인' 칸에 이유를 남긴다.
    - 부속 철물 행(it.hw_row)을 찾았으면 그 칸 글만 쓴다(윗칸 글이 섞인 사양 글은 쓰지 않는다). 빈 문자열 = 행은 있고 칸이 빔.
    - 행이 없으면 표형 일람표의 부속철물 칸(it.hardware), 그것도 없으면 사양 글.
    - 개수를 못 읽은 품목은 1로 치지 않는다. 단위(조/EA/개/개소)는 원문 그대로 줄을 나눈다.
    - 기본값(rules '문짝당기본', 현장맞춤)은 도면 표기가 아니므로 수량에 넣지 않고 참고 글로만 남긴다(산출기준 0절, 5-2).
    - 양개문(문짝 2)에 개수 1 로 적힌 품목은 원문 1 그대로 두되 '적용 단위 확인' 줄로 따로 모은다(문 전체당인지 짝당인지 도면에 없음)."""
    lv = leaves(it, RH.get("양개문폭", 1500))
    row["문짝"] = lv
    hwr = getattr(it, "hw_row", None)
    st = getattr(it, "hw_row_status", None)
    chk = []
    if hwr is not None:
        src, kind = hwr, "부속 철물 행"
        if getattr(it, "hw_split_note", None):
            chk.append(it.hw_split_note)          # v35 HW_SPLIT: 세로 괘선 없는 칸을 열 정렬로 정했거나, 공용·경계 미확정
        if not hwr.strip():
            chk.append("부속 철물 칸 비어 있음")
    elif it.hardware:
        src, kind = it.hardware, "부속철물 칸"
    else:
        src, kind = spec, "사양 글"
        if st == "못찾음":
            chk.append("부속 철물 행에서 이 부호 칸을 못 찾아 사양 글 전체에서 읽음(윗칸 글이 섞일 수 있음)")
        else:
            chk.append("부속 철물 행 없음 — 사양 글 전체에서 읽음(이웃 칸 글이 섞일 수 있음)")
    P = parse_hardware(src, prefix=(kind != "사양 글"))
    ok, unit_chk = [], []
    for d in P["items"]:
        if d["n"] is None:
            chk.append(f"'{d['raw']}' 개수 표기 없음")
            continue
        if d.get("note"):
            chk.append(f"'{d['raw']} {d['note']}'")
        if lv >= 2 and d["n"] == 1:
            unit_chk.append(d)
        else:
            ok.append(d)
    def _merge(lst):
        m = {}
        for d in lst:
            k = (d["group"], d["raw"], d["unit"])
            if k in m:
                m[k] = dict(m[k], n=m[k]["n"] + d["n"])
            else:
                m[k] = dict(d)
        return list(m.values())
    ok, unit_chk = _merge(ok), _merge(unit_chk)
    for d in ok:
        summ[f"{d['raw']} ({d['unit']})"] += d["n"] * q
    for d in unit_chk:
        summ[f"{d['raw']} ({d['unit']}) — 적용 단위 확인"] += d["n"] * q
        chk.append(f"양개문에 '{d['raw']} {d['n']:g}{d['unit']}' — 문 전체당인지 짝당인지 확인(원문 값 그대로)")
    if kind != "사양 글":
        for x in P["lumps"]:
            chk.append(f"묶음 표기 '{x}'(품목·개수 없음)")
        for x in P["unknown"]:
            chk.append(f"읽지 않은 글 '{x}'")
    if P["ref"]:
        chk.append("'하드웨어 리스트 참조' — 참조한 리스트를 도면에서 확인 필요")
    if kind == "부속 철물 행":
        # 그림 지시선 같은 다른 글에만 있는 품목(개수 없는 낱말)은 세지 않고 알린다(N현장 SD '도어록', E현장 '볼록손잡이')
        have = {d["group"] for d in P["items"]}
        extra = [d["raw"] for d in parse_hardware(spec)["items"] if d["n"] is None and d["group"] not in have]
        if extra:
            chk.append("사양·그림 글에만 있음(부속 철물 행에는 없음, 세지 않음): " + ", ".join(dict.fromkeys(extra)))
    if not P["items"] and not P["lumps"] and not P["ref"] and not (hwr is not None and not hwr.strip()):
        chk.append("도면 철물 표기 없음")
    if it.type in RH.get("기본적용종류", []):
        miss = {k: n * lv for k, n in RH.get("문짝당기본", {}).items() if k not in {d["group"] for d in ok + unit_chk}}
        if miss:
            chk.append("기본값 미적용(" + ", ".join(f"{k}{v:g}" for k, v in miss.items()) + ": A현장 문짝당기본, 도면 표기 아님 — 합계 제외)")
    if ok or unit_chk:
        row["철물"] = ", ".join([_hw_fmt(d) for d in ok] + [_hw_fmt(d) + "[적용 단위 확인]" for d in unit_chk])
    row["철물 출처"] = kind
    if chk:
        row["철물 확인"] = "; ".join(chk)


def match_estimate(summ, est):
    """파생 항목별로 견적서의 해당 품목들을 찾아 [(항목, 프로그램값, [(품목,규격,단위,수량)], 견적합)]
    유리는 1차 두께로, 못 찾으면 2차로 종류(삼중/복층/강화/접합) 글자로 짝짓는다."""
    glass_est = [e for e in est if e.unit.upper() in ("M2", "㎡") and "유리" in (e.section + e.name)
                 and not re.search(r"설치|끼우기|닦기|필름|장비|난간|유리문$", e.name)]
    gkeys = [k for k in summ if k.startswith("유리 ") and k.endswith("(m2)")]
    # 두께별로 묶어 한 줄로 비교 (같은 두께의 견적 품목이 여러 줄에 중복으로 붙지 않게)
    groups = {}
    for k in gkeys:
        th = re.match(r"유리\s+(\d+(?:\.\d+)?)T", k)
        groups.setdefault(th.group(1) if th else k, []).append(k)
    found, used = {}, set()
    for g, ks in groups.items():
        if re.match(r"^\d", g):
            lst = [e for e in glass_est if re.search(r"(?<!\d)%s(?:\.\d+)?\s*(?:T|t|mm|MM)|THK\s*%s|T\s*=\s*%s" % (g, g, g), e.name + " " + e.spec)]
            if lst:
                found[g] = lst
                used.update(id(e) for e in lst)
    def _th(e):
        m = re.search(r"(?<!\d)(\d{1,2})(?:\.\d+)?\s*(?:T|t|mm|MM)(?![A-Za-z])|THK\s*(\d{1,2})|T\s*=\s*(\d{1,2})", e.name + " " + e.spec)
        return float(next(x for x in m.groups() if x)) if m else None
    note = {}
    # 2차: 두께가 정확히 같은 견적이 없으면, 종류(복층/강화…)가 같고 두께가 ±4mm 안인 견적을 가까운 순서로 붙인다.
    #      (도면 26T 복층 ↔ 견적 THK24 복층 같은 개정 차이) 붙인 줄에는 '견적 두께 다름'을 적어 둔다.
    for g, ks in sorted(groups.items(), key=lambda kv: not re.match(r"^\d", kv[0])):
        if g in found:
            continue
        kinds = {x for k in ks for x in ("삼중", "복층", "강화", "접합", "로이") if x in k}
        lst = [e for e in glass_est if id(e) not in used and any(x in e.name + e.spec for x in kinds)]
        if re.match(r"^\d", g):
            gt = float(g)
            lst = sorted([e for e in lst if _th(e) is None or abs(_th(e) - gt) <= 4], key=lambda e: abs((_th(e) or gt) - gt))
            ths = sorted({_th(e) for e in lst if _th(e) is not None and _th(e) != gt})
            if ths:
                note[g] = "견적 두께 다름: " + ", ".join(f"THK{t:g}" for t in ths)
        if lst:
            found[g] = lst
            used.update(id(e) for e in lst)
    rows = []
    for k in summ:
        if k in gkeys:
            continue
        pat = EST_MATCH.get(k)
        if pat is None and hw_group(k) and "적용 단위 확인" not in k:
            pat = EST_MATCH.get(f"{hw_group(k)} (조)")      # v32: 철물 줄 이름은 도면 원문 낱말이라 묶음 이름으로 견적 품목을 찾는다(참고 비교)
        lst = [e for e in est if pat and re.search(pat, e.name) and e.qty is not None and "설치" not in e.name]
        rows.append((k, summ[k], [(e.name, e.spec, e.unit, e.qty) for e in lst],
                     sum(e.qty for e in lst if e.qty) if lst else None))
    for g, ks in groups.items():
        lst = found.get(g, [])
        name = (f"유리 {g}T 계 (m2)" if re.match(r"^\d", g) else ks[0]) + (f"  [{', '.join(k[3:-5] for k in ks)}]" if len(ks) > 1 else "")
        if g in note:
            name += f"  ({note[g]})"
        rows.append((name, sum(summ[k] for k in ks), [(e.name, e.spec, e.unit, e.qty) for e in lst],
                     sum(e.qty for e in lst if e.qty) if lst else None))
    # 어느 줄에도 붙지 못한 견적 유리는 따로 보여 준다 (조용히 사라지면 비교가 왜곡된다)
    left = [e for e in glass_est if id(e) not in used and e.qty]
    if left:
        rows.append(("유리 (견적에만 있음) (m2)", None, [(e.name, e.spec, e.unit, e.qty) for e in left], sum(e.qty for e in left)))
    return rows
