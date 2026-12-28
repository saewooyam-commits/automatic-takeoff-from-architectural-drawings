"""여러 부호가 이어 쓰는 전개 그림. 장 안의 선·치수·부호로만 구간을 결정한다."""
from copy import copy
from collections import Counter
import re

from . import panel70
from .schedule import ScheduleItem, normalize_code
from .schedule2 import _shown, _tbox, find_tags, IGNORE_TYPES


def _size(d):
    return round(_shown(d))


def _same(a,b,tol=2):
    return abs(a-b)<=tol


def _matches(q,a,b,tol=2):
    return _same(q[0],a,tol) and _same(q[1],b,tol)


def _lines(sheet):
    hs, vs = [], []
    for x,y,u,v in sheet.segments:
        if abs(y-v)<1:
            hs.append((y,min(x,u),max(x,u)))
        if abs(x-u)<1:
            vs.append((x,min(y,v),max(y,v)))
    return hs,vs


def _bar(lines,p,a,b):
    return any(_same(k,p) and _matches((x,y),a,b) for k,x,y in lines)


def _outer(sheet,hs,vs):
    """장 전체 높이 치수에 닿는 윗틀·아랫틀. 시공 단차로 아래 끝만 조금 이동할 수 있다."""
    for dim in sheet.dims:
        top,bot = dim["span"]
        if dim["o"]!="v" or bot-top < sheet.height*.45 or not _same(_size(dim),bot-top):
            continue
        tol = min(30,(bot-top)*.001)
        for y,l,r in hs:
            if not _same(y,top) or r-l < (bot-top)*.025:
                continue
            if not any(_same(p,bot) and _matches((a,b),l,r,tol) for p,a,b in hs):
                continue
            if not all(any(_same(x,edge,eps) and _same(end,y0) and v-u>tol for x,u,v in vs
                           for end in [v if y0==bot else u])
                       for edge in (l,r) for y0,eps in [(top,2),(bot,tol)]):
                continue
            yield l,top,r,bot,_size(dim)


def _widest(boxes):
    """같은 높이에서 다른 틀 속에 든 틀(겹쳐 그린 같은 틀 포함)은 뺀다. 속 틀만 나누면 부호 구간이 잘린다."""
    out = []
    for b in sorted(set(boxes),key=lambda b:(b[0]-b[2],b[1]-b[3],b)):
        if not any(_same(b[1],k[1]) and _same(b[3],k[3],30) and k[0]-2<=b[0] and b[2]<=k[2]+2 for k in out):
            out.append(b)
    return sorted(out)


def _bracket(sheet,tag):
    """두 사선의 아래 꼭짓점 사이. 사선 위 양끝이 한 가로선으로 연결돼야 한다."""
    t = tag[3]
    h = t.y1-t.y0
    arms = []
    for x,y,u,v in sheet.segments:
        if y>v:
            x,y,u,v = u,v,x,y
        if 0<y-t.cy<5*h and .5*h<v-y<4*h and .8*(v-y)<abs(x-u)<1.2*(v-y):
            arms.append((x,y,u,v))
    spans = set()
    for x,y,l,v in arms:
        if not l<x or l>=t.cx:
            continue
        for a,b,r,c in arms:
            if not r>a or r<=t.cx or a<x or max(abs(b-y),abs(v-c))>.2*h:
                continue
            if a-x<.15*h or any(_same(p,y,.2*h) and _same(q,b,.2*h) and
                                 _matches((min(i,j),max(i,j)),x,a,.1*h) for i,p,j,q in sheet.segments):
                spans.add((l,r))
    return next(iter(spans)) if len(spans)==1 else None


def _span_dims(dims,l,r,top,above):
    """위쪽 축열 치수는 빼고, 같은 높이 줄에서 양끝과 이음이 모두 맞는 치수만."""
    rows = {}
    for d in sorted(dims,key=lambda d:d["ty"]):
        a,b = d["span"]
        if d["o"]!="h" or not above<d["ty"]<top or a<l-2 or b>r+2 or not _same(_size(d),b-a):
            continue
        k = next((k for k in rows if _same(k,d["ty"],40)),d["ty"])
        rows.setdefault(k,[]).append(d)
    chains = []
    for row in rows.values():
        row.sort(key=lambda d:d["span"][0])
        if (_matches((row[0]["span"][0],row[-1]["span"][1]),l,r)
                and all(_same(p["span"][1],q["span"][0]) for p,q in zip(row,row[1:]))):
            chains.append([_size(d) for d in row])
    if chains and len({sum(c) for c in chains})==1:
        return min(chains,key=len)


def _divide(sheet,box,tags,vs):
    left,top,right,bot,hgt = box
    tags = sorted((tg for tg in tags if left<tg[3].cx<right and 0<top-tg[3].cy<hgt*.2),key=lambda t:t[3].cx)
    if len(tags)<2 or len({tg[0] for tg in tags})!=len(tags):
        return
    marks = [_bracket(sheet,tg) for tg in tags]
    # 꺾임 표시가 없는 경우, 높이 전체를 잇는 세로선과 큰 치수가 함께 가르는 곳만.
    edges = [left]
    for i,(a,b) in enumerate(zip(tags,tags[1:])):
        cuts = [m[j] for m,j in ((marks[i],1),(marks[i+1],0)) if m]
        candidates = {d["span"][1] for d in sheet.dims if d["o"]=="h" and a[3].cy<d["ty"]<top
                      and a[3].cx<d["span"][1]<b[3].cx and
                      (all(_same(k,d["span"][1],25) for k in cuts) if cuts else _bar(vs,d["span"][1],top,bot))}
        if not candidates or max(candidates)-min(candidates)>2:
            return
        edges.append(min(candidates))
    edges.append(right)
    result = []
    for tg,m,l,r in zip(tags,marks,edges,edges[1:]):
        if m and not _matches(m,l,r,25):
            return
        chain = _span_dims(sheet.dims,l,r,top,tg[3].cy)
        if not chain:
            return
        result.append((tg,l,r,chain))
    return result


def _footer(sheet,left,right,boxes):
    data = getattr(sheet,"schedule_footer",None)
    if not data or not sheet.sched_rules.get("도곽밖설명행",False):
        return
    texts,edges,top,end = data
    for a,b in zip(edges,edges[1:]):
        if not a<=left<right<=b or sum(a<=x and u<=b for x,_,u,_,_ in boxes)!=1:
            continue
        col = [t for t in texts if a<t.cx<b and top<t.cy<end and not t.angle]
        pairs = [(p,q) for p in col if re.fullmatch(r"[A-Z]{2,5}",p.text) and p.text not in IGNORE_TYPES
                 for q in col if re.fullmatch(r"\d+(?:\s*[~∼]\s*\d+)?",q.text)
                 and abs(q.cx-p.cx)<p.size and 0<p.cy-q.cy<3*p.size]
        if len(pairs)!=1:
            return
        p,q = pairs[0]
        nums = re.split(r"\s*[~∼]\s*",q.text)
        raw = " ".join(t.text for t in sorted(col,key=lambda t:t.cy) if t not in (p,q))
        qs = [int(t.text) for t in col if t is not q and t.text.isdecimal() and
              any(u.text.strip()=="개소" and 0<u.cx-t.cx<5*u.size and abs(u.cy-t.cy)<u.size for u in col)]
        return (normalize_code(p.text,nums[0]),p.text,nums[0],p,q),nums,raw,(qs[0] if len(qs)==1 else None)


def _bands(sheet,box,hs,vs):
    """양 끝이 함께 끊긴 빈 띠. 각각의 창틀은 양끝이 닫혀 있고 세로 치수도 있어야 한다."""
    l,t,r,b,h = box
    ys = sorted(set(round(y,3) for y,x,u in hs if t-2<=y<=b+2 and _matches((x,u),l,r)))
    def closed(y,top):
        return all(any(_same(x,k) and _same(a if top else c,y) and c-a>2 for x,a,c in vs) for k in (l,r))
    spans = sorted(set((round(a,3),round(c,3),_size(d)) for d in sheet.dims if d["o"]=="v"
                       for a,c in [d["span"]] if t-2<=a<c<=b+2 and c-a<h-2 and _same(c-a,_size(d))
                       and any(_same(y,a) for y in ys) and any(_same(y,c) for y in ys)
                       and closed(a,True) and closed(c,False)))
    if len(spans)<3 or not _matches((spans[0][0],spans[-1][1]),t,b):
        return
    gaps = []
    for (_,a,_),(c,_,_) in zip(spans,spans[1:]):
        if c-a<=2 or any(l<x.cx<r and a<x.cy<c for x in sheet.texts):
            return
        # 전체 그림을 지나는 축선, 양끝 밖으로 뻗은 층선은 제외.
        for x,y,u,v in sheet.segments:
            if max(x,u)<l-2 or min(x,u)>r+2 or max(y,v)<=a+2 or min(y,v)>=c-2:
                continue
            if min(y,v)<t-2 and max(y,v)>b+2 and abs(x-u)<1:
                continue
            if abs(y-v)<1 and (min(x,u)<l-2 or max(x,u)>r+2):
                continue
            return
        gaps.append(round(c-a))
    if len(set(gaps))==1 and sum(gaps)+sum(v for _,_,v in spans)==h:
        return [v for _,_,v in spans],gaps


def _short(sheet,it,rect):
    """창틀이 전체 높이까지 가지 않는 칸. 모두 같으면 높이를 줄이고, 일부면 조각 규격으로."""
    try:
        height,width = it.height,it.width
        if not height or not width:
            return
        full = rect[3]-rect[1]
        if abs(rect[2]-rect[0]-width)>max(60,.01*width) or abs(full-height)>max(60,.01*height):
            return                      # 그려진 네모와 치수 크기가 다르면 좌표 차를 빼지 않는다
        cols = panel70.columns(sheet,rect)
        hgt = [int(round(height-(full-(bot-top)),-1)) if bot-top<full-1 else height for _,_,top,bot,*_ in cols]
        if not cols or min(hgt)==height or min(hgt)<=0:
            return
        cut = [(a,z,h) for (a,z,*_),h in zip(cols,hgt) if h<height]
        if len(cut)==len(cols):
            if max(hgt)!=min(hgt):
                it.notes.append("칸마다 창틀 높이가 다르고 전체 높이까지 그려진 칸이 없음, 높이는 전체 치수 그대로 — 그림 확인")
                return
            it.height = hgt[0]
            it.height_candidates = [hgt[0]]
            it.notes.append(f"창틀이 전체 높이 치수 {height:,} 가운데 {hgt[0]:,} 까지만 그려짐(나머지는 층선뿐), 확인")
            return
        parts = {}
        for a,z,h in cut:
            parts[h] = parts.get(h,0)+round(z-a,-1)
        rest = width-sum(parts.values())
        if rest<=0:
            return
        pieces = [(int(rest),height)]+[(int(w),int(h)) for h,w in sorted(parts.items(),reverse=True)]
        why = "칸마다 창틀 끝을 확인: " + " + ".join(f"{w:,}×{h:,}" for w,h in pieces) + " (짧은 칸은 창틀 없이 층선뿐)"
        # 칸 차례대로 (위에서 빠진, 아래에서 빠진) 높이: 겉 둘레를 잴 때 쓴다(오목한 모양)
        edges = [(int(round(top-rect[1],-1)),int(round(rect[3]-bot,-1))) if bot-top<full-1 else (0,0) for _,_,top,bot,*_ in cols]
        it.b68_pieces = dict(w=width,h=height,pieces=pieces,src=why,joined=True,edges=edges)
        it.notes.append(why)
    except Exception as ex:
        it.notes.append(f"칸별 창틀 끝 확인 실패({type(ex).__name__}), 높이는 전체 치수 그대로")


def _walls(sheet,items,hs,vs,boxes):
    rules = sheet.sched_rules
    tags = find_tags(sheet,probe=True)
    by_code = Counter(it.code for it in items)
    out = {}
    for box in boxes:
        left,top,right,bot,height = box
        foot = _footer(sheet,left,right,boxes)
        row = _divide(sheet,box,tags,vs) if rules.get("이어그린부호구간",False) else None
        if row:
            if foot and (len(foot[1])!=2 or any(tg[1]!=foot[0][1] for tg,*_ in row)
                         or [row[0][0][2],row[-1][0][2]]!=foot[1]):
                continue
        elif foot and len(foot[1])==1:
            chain = _span_dims(sheet.dims,left,right,top,top-height*.12)
            if not chain or any(left<tg[3].cx<right and top-height*.2<tg[3].cy<top for tg in tags):
                continue
            row = [(foot[0],left,right,chain)]
        else:
            continue
        for tg,l,r,chain in row:
            code,typ,num = tg[:3]
            if by_code[code]>1 or code in out:
                continue
            old = next((it for it in items if it.code==code),None)
            if old and (getattr(old,"void",False) or getattr(old,"layout","")=="table" or
                        any("글로" in n or "열에 적힌" in n or "부호 원 안" in n for n in old.notes)):
                continue
            width = sum(chain)
            before = (old.width,old.height) if old else (None,None)
            it = copy(old) if old else ScheduleItem(code,typ,num,"","",None,None,sheet=f"{sheet.title} (도곽 {sheet.index})")
            # 앞 읽기의 다른 범위에서 나온 조각·보류 정보는 새 구간에 쓰지 않는다
            for name in ("stepped","p2_gap","b68_pieces","vbands","unfolded_blank","frameless","piece_hold","twice","pieces"):
                if hasattr(it,name):
                    setattr(it,name,None)
            it.width,it.height = width,height
            it.width_candidates,it.height_candidates = [width],[height]
            it.layout = "below" if len(row)>1 else "above"
            it.region_sheet,it.region,it.tag_box = sheet,(l,top,r,bot),_tbox(tg)
            it.notes = [n for n in it.notes if n!="치수 자동인식 실패" and not n.startswith(("이어진 가로 치수","계단 모양 커튼월일 수 있음"))]
            if any(x and x!=y for x,y in zip(before,(width,height))):
                it.notes.append("앞 읽기 " + "×".join(f"{v:,}" if v else "-" for v in before) + " 를 부호 구간 판독으로 바꿈, 확인")
            it.notes.append("전개 그림 부호 구간 " + "+".join(f"{v:,}" for v in chain) + f", 창틀 위아래 전체 치수 {height:,}")
            if foot:
                it.spec_text = foot[2]
                if foot[3] and len(row)==1:
                    it.label_qty,it.label_qty_raw = foot[3],f"설명 행 {foot[3]}개소"
                elif foot[3]:
                    it.notes.append(f"설명 행 {foot[0][4].text} 묶음 {foot[3]}개소, 부호별 수량은 평면도 확인")
            it.panel_rect = (l,top,r,bot)
            _short(sheet,it,(l,top,r,bot))
            if len(row)==1 and rules.get("층사이빈띠조각",False) and it.height==height and not getattr(it,"b68_pieces",None):
                bands = _bands(sheet,box,hs,vs)
                if bands:
                    it.vbands = dict(w=width,total=height,frames=bands[0],gaps=bands[1])
            out[code] = it
    return [out.pop(it.code,it) for it in items]+list(out.values())


def _empty(sheet,l,t,r,b):
    if any(l<p.cx<r and t<p.cy<b for p in sheet.texts):
        return False
    return not any(min(x,u)<r-2 and max(x,u)>l+2 and min(y,v)<b-2 and max(y,v)>t+2
                   for x,y,u,v in sheet.segments)


def _piece(it,w,parts,reason):
    result = copy(it)
    result.width = w
    result.b68_pieces = dict(w=w,h=it.height,pieces=parts,src=reason)
    result.notes = [n for n in it.notes if not n.startswith(("이어진 가로 치수", "계단 모양 커튼월일 수 있음"))]
    result.notes.append(reason)
    return result


def _pairs(sheet,it,hs,vs,dims,span,top,bot):
    """가로 치수 중 한 군데만 비고 양쪽 모두 실제로 닫힌 경우."""
    l,r = span
    gap = it.p2_gap
    if gap["cov"].count(0)!=1 or any(c not in (0,1) for c in gap["cov"]):
        return
    i = gap["cov"].index(0)
    parts = gap["pieces"]
    a,c = l+sum(parts[:i]), r-sum(parts[i+1:])
    if sum(parts[:i])==sum(parts[i+1:]):
        # 빈 구간 양옆이 같은 크기면 한 짝의 두 면인지 따로 세는 창 두 개인지 그림으로 못 가린다(합치면 두 번 셀 수 있음)
        it.notes.append("빈 구간 양옆에 같은 크기의 틀 두 개: 한 짝인지 창 두 개인지 평면도 확인(폭은 비워 둠)")
        return
    if not _same(c-a,parts[i]) or not _empty(sheet,a,top,c,bot):
        return
    if not all(_bar(hs,y,x,u) for y in (top,bot) for x,u in [(l,a),(c,r)]):
        return
    if not all(_bar(vs,x,top,bot) for x in (l,a,c,r)):
        return
    pcs = [(sum(parts[:i]),it.height),(sum(parts[i+1:]),it.height)]
    result = _piece(it,sum(parts),pcs,f"전개 총폭 {sum(parts):,}, 양옆 창틀 사이 빈 구간 {parts[i]:,} 제외")
    result.p2_gap = None
    return result


def _wing(sheet,it,hs,vs,dims,span,top,bot):
    """본체와 아래 날개의 가로 치수, 반대쪽 전체 높이와 날개 쪽 두 단 높이가 모두 맞아야 한다."""
    l,r = span
    main,wing = [q[0] for q in it.stepped["bands"]]
    if not (0<wing<main and main+wing==it.width):
        return
    mid = l+main
    if not (_bar(hs,top,l,mid) and _bar(hs,bot,l,r) and _bar(vs,l,top,bot)):
        return
    vertical = [d for d in dims if d["o"]=="v" and d["tx"]>r and _same(_size(d),d["span"][1]-d["span"][0])]
    for d in vertical:
        y,end = d["span"]
        if not top+2<y<bot-2 or not _same(end,bot):
            continue
        if not any(_matches(q["span"],top,y) and _same(q["tx"],d["tx"],40)
                   and _size(q)+_size(d)==it.height for q in vertical):
            continue
        if (_bar(hs,y,mid,r) and _bar(vs,mid,top,y) and _bar(vs,mid,y,bot)
                and _bar(vs,r,y,bot) and _empty(sheet,mid,top,r,y)):
            result = _piece(it,main,[(main,it.height),(wing,_size(d))],
                            f"본체 폭 {main:,}, 오른쪽 아래에 붙은 날개 {wing:,}×{_size(d):,} 별도 합산, 아래 총폭 {it.width:,}")
            result.b68_pieces["joined"] = True
            result.stepped = None
            return result


def _parts(sheet,it,lines):
    if not it.height or not getattr(it,"region",None) or getattr(it,"b68_pieces",None):
        return it
    rules = sheet.sched_rules
    step = getattr(it,"stepped",None) or {}
    if rules.get("빈구간양옆틀조각",False) and not it.width and getattr(it,"p2_gap",None):
        parts,fn = it.p2_gap["pieces"],_pairs
    elif rules.get("하단날개조각",False) and step.get("cut") and len(step.get("bands",[]))==2:
        parts,fn = [q[0] for q in step["bands"]],_wing
    else:
        return it
    if not all(parts) or any("돌려 그린" in n or "눕혀 그린" in n for n in it.notes):
        return it
    x,y,u,v = it.region
    dims = [d for d in sheet.dims if x<=d["tx"]<=u and y<=d["ty"]<=v]
    spans = set()
    for d in dims:
        if d["o"]!="h" or _size(d)!=parts[0]:
            continue
        l = d["span"][0]
        a = l
        for w in parts:
            if not any(q["o"]=="h" and _same(q["ty"],d["ty"],40) and _size(q)==w
                       and _matches(q["span"],a,a+w) for q in dims):
                break
            a += w
        else:
            if x<=l<a<=u:
                spans.add((l,a))
    heights = {tuple(d["span"]) for d in dims if d["o"]=="v" and _size(d)==it.height
               and _same(d["span"][1]-d["span"][0],it.height)}
    if len(spans)==len(heights)==1:
        if not lines:
            lines.extend(_lines(sheet))
        return fn(sheet,it,*lines,dims,spans.pop(),*heights.pop()) or it
    return it


def revise(sheet,items):
    rules = sheet.sched_rules
    dims = getattr(sheet,"dims",None) or []
    if not dims:
        return items
    if (rules.get("이어그린부호구간",False) or rules.get("도곽밖설명행",False)) and any(
            d["o"]=="v" and d["span"][1]-d["span"][0]>=sheet.height*.45 for d in dims):
        hs,vs = _lines(sheet)
        boxes = _widest(_outer(sheet,hs,vs))
        if boxes:
            items = _walls(sheet,items,hs,vs,boxes)
    lines = []
    return [_parts(sheet,it,lines) for it in items]
