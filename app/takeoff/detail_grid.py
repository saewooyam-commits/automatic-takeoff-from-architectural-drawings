"""도곽으로 자르면 빠지는 규격표와 일람표 맨 아래 설명 행."""
import re
from .model import Sheet
from .newform import HEAD_W, HEAD_H, HEAD_Q, VAL, accessory_table, accessory_title
from .schedule import ScheduleItem, normalize_code


def _word(t):
    return re.sub(r"\s", "", t.text).upper()


def _bars(segments, x0, x1, y0, y1, h):
    """x0~x1 에 걸친 가로 괘선 [(x0, x1, y)]. 같은 높이에서 끝이 맞닿은 토막은 한 줄로 잇는다."""
    rows, out = [], []
    for y, a, b in sorted((y, min(x, u), max(x, u)) for x, y, u, v in segments
                          if abs(y - v) < .05*h and y0 <= y <= y1 and min(x, u) <= x1 and max(x, u) >= x0):
        if rows and y - rows[-1][0] < .02*h:
            rows[-1][1].append((a, b))
        else:
            rows.append((y, [(a, b)]))
    for y, ab in rows:
        line = []
        for a, b in sorted(ab):
            if line and a - line[-1][1] <= .05*h:
                line[-1][1] = max(line[-1][1], b)
            else:
                line.append([a, b])
        out += [(a, b, y) for a, b in line]
    return out


def _grids(sheet):
    """부호·폭·높이 열을 모두 지나는 가로 괘선과 열마다 끊기지 않는 세로 괘선."""
    from .schedule2 import TABLE_CODE_RE, IGNORE_TYPES
    tx = [t for t in sheet.texts if not t.angle and not getattr(t, "dimension", False)]
    labels = [t for t in tx if _word(t) in ("부호", "창호부호", "창호번호", "기호")]
    title = re.sub(r"\s", "", getattr(sheet, "title", None) or "")
    if not labels or accessory_title(title):
        return                        # 방충망 상세도의 표는 창 크기가 아니다
    for w in (t for t in tx if HEAD_W.fullmatch(_word(t))):
        h = max(w.size, w.y1 - w.y0)
        if not h:
            continue
        near = [t for t in labels if 0 < w.cx-t.cx < 60*h and abs(t.cy-w.cy) < 2*h]
        if not near:
            continue
        code = max(near, key=lambda t: t.cx)
        row = [t for t in tx if code.cx <= t.cx <= w.cx+120*h and w.cy-3.25*h < t.cy < w.cy+2*h]
        hs = [t for t in row if HEAD_H.fullmatch(_word(t)) and w.cx < t.cx < w.cx+25*h and abs(t.cy-w.cy) < h]
        if not hs:
            continue
        ht = min(hs, key=lambda t: t.cx)
        if accessory_table(tx, code, w, ht, h):
            continue
        # 같은 표에 셔터박스 W·H도 있을 수 있어 규격 머리 아래 쌍만 채택한다.
        spec = [t for t in row if _word(t) in ("규격", "크기", "창호규격", "SIZE")]
        if spec and not any(w.cx < t.cx < ht.cx and t.cy < w.cy for t in spec):
            continue
        if not spec and any(HEAD_W.fullmatch(_word(t)) and t is not w for t in row):
            continue
        qty = min((t for t in row if HEAD_Q.fullmatch(_word(t)) and t.cx > ht.cx), key=lambda t: t.cx, default=None)
        vl = sorted((x, min(y,v), max(y,v)) for x,y,u,v in sheet.segments
                    if abs(x-u)<.05*h and code.cx-20*h < x < w.cx+140*h and min(y,v) <= w.cy < max(y,v))
        one = []                      # 같은 자리에 겹쳐 그린 세로선은 한 줄(머리 칸의 짧은 겹선이 표를 자르지 않게)
        for x,a,b in vl:
            if one and x-one[-1][0] < .05*h:
                one[-1] = (one[-1][0], min(one[-1][1],a), max(one[-1][2],b))
            else:
                one.append((x,a,b))
        vl = one
        def col(t):
            left = max((q for q in vl if q[0]<t.cx), default=None)
            right = min((q for q in vl if q[0]>t.cx), default=None)
            if left and right:
                return left[0], right[0], min(left[2], right[2])
        key, width, height = map(col, (code,w,ht))
        if not all((key,width,height)) or key[1] > width[0] or width[1] != height[0]:
            continue
        count = col(qty) if qty else None
        end = min(key[2],width[2],height[2])
        right = count[1] if count and count[2]>=end-.1*h else height[1]
        bars = _bars(sheet.segments, key[0], max(right,height[1]), w.cy, end+.1*h, h)
        cuts = sorted({y for x,u,y in bars if x<=key[0]+.1*h and u>=height[1]-.1*h})
        if len(cuts)<2 or cuts[0]-w.cy>4*h:
            continue
        # 수량 열은 표의 첫(머리 칸을 나눈 선이면 그 다음)·끝 가로선이 거기까지 뻗을 때만(옆 표의 '수량' 열은 안 씀)
        far = lambda c: any(abs(y-c)<.05*h and x<=height[1]+.1*h and u>=right-.1*h for x,u,y in bars)
        if right > height[1] and not (any(map(far,cuts[:-1][:2])) and far(cuts[-1])):
            right = height[1]
        box = (key[0]-.2*h, min(t.cy for t in (code,w,ht,*spec))-2*h, right+.2*h, cuts[-1]+.2*h)
        cells = sheet.texts_in(*box)
        def inside(c,a,b):
            return [t for t in cells if c[0]<t.cx<c[1] and a<t.cy<b and not t.angle]
        rows, bad = [], []
        for a,b in zip(cuts,cuts[1:]):
            names = inside(key,a,b)
            m = TABLE_CODE_RE.fullmatch(_word(names[0])) if len(names)==1 else None
            if not m or m[1] in IGNORE_TYPES:
                continue
            def values(c):
                return sorted(inside(c,a,b),key=lambda t:t.cy)
            reg = (key[0],a,right,b)
            ws, hh = values(width), values(height)
            if (not ws or len(ws)!=len(hh) or any(not VAL.fullmatch(_word(t)) for t in ws+hh)
                    or any(abs(p.cy-q.cy)>.5*h for p,q in zip(ws,hh))):
                bad.append((m[1],m[2],names[0],reg,None))
                continue
            qs = values(count) if count and right==count[1] else []
            if len(qs)!=len(ws) or any(not re.fullmatch(r"\d{1,4}",_word(q)) or abs(p.cy-q.cy)>.5*h for p,q in zip(ws,qs)):
                qs = []
            num = lambda t: int(_word(t).replace(",",""))
            parts = [(num(p),num(q),num(qs[i]) if qs else None) for i,(p,q) in enumerate(zip(ws,hh))]
            ok = all(x>=100 and y>=100 for x,y,_ in parts)
            (rows if ok else bad).append((m[1],m[2],names[0],reg,parts if ok else None))
        if rows:      # 크기를 하나도 못 읽은 표는 창호 규격표로 보지 않는다
            yield box, rows+bad


def grid_items(sheet):
    out = []
    for _, rows in _grids(sheet):
        for typ,n,t,reg,parts in rows:
            def common(i):
                if not parts:
                    return None
                return parts[0][i] if len({r[i] for r in parts})==1 else None
            it = ScheduleItem(normalize_code(typ,n),typ,n,"","",common(0),common(1),
                              sheet=f"{sheet.title} (도곽 {sheet.index})")
            it.layout, it.region, it.region_sheet = "table", reg, sheet
            it.spec_only = True      # 크기만 아는 줄: 층·수량을 세는 방법은 일람표 그림이 없을 때와 같게
            it.tag_box = t.x0,t.y0,t.x1,t.y1
            it.spec_text = ""
            if parts is None:
                it.notes.append("상세도 규격표의 이 줄은 W·H 를 못 읽음(칸이 비었거나 숫자가 아닌 글), 확인")
                out.append(it)
                continue
            if all(q for x,y,q in parts):
                it.label_qty = sum(q for x,y,q in parts)
                it.label_qty_raw = f"규격표 수량 {it.label_qty} (비교 전용)"
            detail = " + ".join(f"{x:,}×{y:,}" + (f" {q}개" if q else "") for x,y,q in parts)
            it.notes.append("상세도 규격표 W·H " + detail + " (표 수량은 비교 전용)")
            if len(parts)>1:
                it.notes.append("한 부호에 규격 여러 줄. 공통 치수만 적음, 구성 확인")
            out.append(it)
    return out


def _footer(sheet, f):
    a,b,c,d = f.bounds
    # 그림 옆 세로 괘선이 도곽 밖까지 이어지고 맨 아래 가로선이 두 끝을 연결해야 한다.
    limit = d+.10*(d-b)
    seg = [(x,y,u,v) for x,y,u,v in sheet.segments if d < max(y,v) <= limit
           and a-.005*f.width <= min(x,u) <= max(x,u) <= c+.005*f.width]
    eps = .002*f.width
    bars = sorted((min(y,v),max(y,v)) for x,y,u,v in seg if abs(x-u)>.95*f.width and abs(y-v)<eps)
    if len(bars)<4 or abs(bars[0][0]-d) > .01*f.height:
        return
    end = bars[-1][1]
    edges = sorted({round((x+u)/2,3) for x,y,u,v in seg if abs(x-u)<eps and min(y,v)<b+.2*f.height and max(y,v)>=end-2*eps})
    if not edges or edges[0]>a+eps or edges[-1]<c-eps:
        return
    tx = sheet.texts_in(a,d,c,end)
    if not any(_word(t) in ("개소","수량") for t in tx) or not any(re.search("유리|철물|창틀",t.text) for t in tx):
        return
    f.schedule_footer = (tx, edges, bars[0][0], end)


def supplement(sheet, frames, rules, log):
    from .frames import classify
    schedules = [f for f in frames if classify(f)=="schedule"]
    if rules.get("도곽밖설명행", False):
        for f in schedules:
            try:
                _footer(sheet,f)
            except Exception as ex:
                f.v67_errors = getattr(f,"v67_errors",[]) + [f"도곽 밖 설명 행 확인 실패: {ex}"]
    if not rules.get("상세도규격괘선",False):
        return
    try:
        for box, rows in _grids(sheet):
            a,b,c,d = box
            if any(f.bounds[0]<=a and f.bounds[1]<=b and f.bounds[2]>=c and f.bounds[3]>=d for f in schedules):
                continue
            # 상세도 그림·옆 주기는 가져오지 않고 이 표만 별도 장으로 둔다.
            seg = [q for q in sheet.segments if min(q[0],q[2])<=c and max(q[0],q[2])>=a
                   and min(q[1],q[3])<=d and max(q[1],q[3])>=b]
            sub = Sheet(sheet.source,max((f.index for f in frames),default=0)+1,c-a,d-b,sheet.texts_in(*box),seg,"상세도 창호 규격표")
            sub.bounds, sub.dims, sub.detail_grid = box, [], True
            sub.sched_rules = rules
            frames.append(sub)
    except Exception as ex:
        sheet.v67_errors = getattr(sheet,"v67_errors",[]) + [f"상세도 규격표 확인 실패: {ex}"]
        log(sheet.v67_errors[-1])
