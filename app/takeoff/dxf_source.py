"""DXF(DWG 변환본)를 Sheet로 변환.

- 모델공간의 TEXT/MTEXT/DIMENSION 글자와 블록(INSERT) 안의 글자·속성을 모두 펼친다.
- CAD 좌표(y 위쪽 증가)를 화면 좌표(y 아래쪽 증가)로 뒤집는다.
- 한 파일에 여러 도면이 타일처럼 그려진 경우가 대부분이라, 도곽(테두리) 단위로 나누는
  split_frames()를 제공한다.
"""
import gc
import math
import re

from .model import Sheet, Text

CJK = re.compile(r"[ᄀ-ᇿ㄰-㆏가-힣一-鿿]")
MTEXT_CODES = re.compile(r"\\[A-Za-z][^;\\]*;|\\[PpNn~]|[{}]|\\[LlOoKk]")


def _text_width(s, h):
    w = 0.0
    for ch in s:
        w += h * (1.0 if CJK.match(ch) else 0.62)
    return w


def _angle_from_rotation(rot):
    """CAD 회전각(반시계, 도) → 화면 기준 각도 규칙(0=가로, 270=아래→위)."""
    r = round((rot or 0) % 360 / 90) % 4
    return {0: 0, 1: 270, 2: 0, 3: 90}[r]


def _bbox(x, y, w, h, rot, halign="left", valign="baseline"):
    """삽입점·정렬·회전으로 글자 외곽(화면좌표) 근사."""
    dx = {"left": 0, "center": -w / 2, "right": -w}.get(halign, 0)
    dy = {"baseline": 0, "bottom": 0, "middle": -h / 2, "top": -h}.get(valign, 0)
    pts = [(dx, dy), (dx + w, dy), (dx + w, dy + h), (dx, dy + h)]
    c, s = math.cos(math.radians(rot or 0)), math.sin(math.radians(rot or 0))
    xs, ys = [], []
    for px, py in pts:
        xs.append(x + px * c - py * s)
        ys.append(-(y + px * s + py * c))      # y 뒤집기
    return min(xs), min(ys), max(xs), max(ys)


H_ALIGN = {0: "left", 1: "center", 2: "right", 3: "left", 4: "center", 5: "left"}
V_ALIGN = {0: "baseline", 1: "bottom", 2: "middle", 3: "top"}
MT_ATTACH = {  # MTEXT attachment_point → (h, v)
    1: ("left", "top"), 2: ("center", "top"), 3: ("right", "top"),
    4: ("left", "middle"), 5: ("center", "middle"), 6: ("right", "middle"),
    7: ("left", "bottom"), 8: ("center", "bottom"), 9: ("right", "bottom"),
}


def _clean(s):
    s = MTEXT_CODES.sub("", s or "")
    s = s.replace("%%c", "Ø").replace("%%C", "Ø").replace("%%d", "°").replace("%%p", "±")
    return s.strip()


SKIPPED = {"text": 0, "dim": 0, "insert": 0, "circle": 0, "arc": 0}   # 읽다 실패해 건너뛴 객체 수 (load_dxf가 Sheet.warnings에 기록)

# v26: 좌우 반전 삽입(xscale<0) 안의 2D 개체는 ezdxf virtual_entities() 가 돌려줄 때 돌출 방향(extrusion)이 (0,0,-1)이 되고
# 좌표(LWPOLYLINE 꼭짓점, TEXT/ATTRIB 삽입점·정렬점, 치수 글자 위치)는 그 개체 자체 좌표계(OCS)로 적혀 있다.
# OCS 를 도면 좌표(WCS)로 바꾸지 않으면 x 부호가 뒤집힌 자리로 간다. True 면 extrusion 이 (0,0,1)이 아닌 개체만 바꾼다.
# False 면 기존 경로(_walk 의 선·사각형·글자·치수)는 v25 와 같다. 금속 옆길(_lay_*)은 이 값과 상관없이 늘 바꾼다.
OCS_FIX = True


def _ocs_of(e):
    """extrusion 이 (0,0,1) 이 아닌 개체의 OCS. 보통 개체는 None (바꿀 것 없음)."""
    try:
        ex = e.dxf.get("extrusion", None)
        if ex is None or (abs(ex[0]) < 1e-12 and abs(ex[1]) < 1e-12 and ex[2] > 0):
            return None
        return e.ocs()
    except Exception:
        return None


def _bbox_ocs(o, x, y, w, h, rot, halign="left", valign="baseline"):
    """_bbox 와 같은 글자 외곽을 OCS 에서 만든 뒤 네 모서리를 WCS 로 옮겨 화면좌표 외곽으로 (반전된 글자도 실제 자리에)."""
    dx = {"left": 0, "center": -w / 2, "right": -w}.get(halign, 0)
    dy = {"baseline": 0, "bottom": 0, "middle": -h / 2, "top": -h}.get(valign, 0)
    c, s = math.cos(math.radians(rot or 0)), math.sin(math.radians(rot or 0))
    xs, ys = [], []
    for px, py in ((dx, dy), (dx + w, dy), (dx + w, dy + h), (dx, dy + h)):
        q = o.to_wcs((x + px * c - py * s, y + px * s + py * c, 0))
        xs.append(q[0])
        ys.append(-q[1])
    return min(xs), min(ys), max(xs), max(ys)


def _wcs_rotation(o, rot):
    """OCS 회전각 → WCS 에서 글자 기준선이 가는 방향의 각도."""
    d = o.to_wcs((math.cos(math.radians(rot or 0)), math.sin(math.radians(rot or 0)), 0))
    return math.degrees(math.atan2(d[1], d[0]))


def _drawing_text(box, value, rotation, h, mirrored=False):
    # 치수 등 기존 판정의 직각 분류와 기호용 원각을 구별한다.
    t = Text(*box, value, _angle_from_rotation(rotation), h)
    t.exact_angle = (-rotation) % 360
    # 좌우 대칭은 가로축만 뒤집힌다. 실제 180도 회전과 구별해 글자의 위쪽을 보존한다.
    t.mirrored = mirrored
    return t


def _emit_text(e, out):
    t = e.dxftype()
    try:
        if t in ("TEXT", "ATTRIB"):
            s = _clean(e.dxf.text)
            if not s:
                return
            h = e.dxf.height or 1
            ha, va = H_ALIGN.get(e.dxf.get("halign", 0), "left"), V_ALIGN.get(e.dxf.get("valign", 0), "baseline")
            p = e.dxf.align_point if (ha != "left" or va != "baseline") and e.dxf.hasattr("align_point") else e.dxf.insert
            rot = e.dxf.get("rotation", 0)
            w = _text_width(s, h) * (e.dxf.get("width", 1) or 1)
            o = _ocs_of(e) if OCS_FIX else None
            if o is not None:
                out.append(_drawing_text(_bbox_ocs(o, p[0], p[1], w, h, rot, ha, va), s, _wcs_rotation(o, rot), h,
                                         mirrored=e.dxf.extrusion[2] < 0))
                return
            out.append(_drawing_text(_bbox(p[0], p[1], w, h, rot, ha, va), s, rot, h))
        elif t == "MTEXT":
            raw = e.plain_text() if hasattr(e, "plain_text") else e.text
            lines = [ln.strip() for ln in re.split(r"\n|\\P", raw) if ln.strip()]
            if not lines:
                return
            h = e.dxf.get("char_height", 1) or 1
            rot = e.dxf.get("rotation", 0)
            if e.dxf.hasattr("text_direction"):
                d = e.dxf.text_direction
                rot = math.degrees(math.atan2(d[1], d[0]))
            ha, va = MT_ATTACH.get(e.dxf.get("attachment_point", 1), ("left", "top"))
            x, y = e.dxf.insert[0], e.dxf.insert[1]
            n = len(lines)
            sign = -1 if e.dxf.get("extrusion", (0, 0, 1))[2] < 0 else 1
            step = h * 1.67
            # 여러 줄 MTEXT는 줄마다 따로 만든다
            top_off = {"top": 0, "middle": (n - 1) * step / 2 + h / 2, "bottom": (n - 1) * step + h}[va]
            c, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            for i, ln in enumerate(lines):
                off = sign * (top_off - i * step - h)   # 줄 기준선까지의 수직 오프셋 (CAD 좌표)
                lx = x - s_ * off
                ly = y + c * off
                w = _text_width(ln, h)
                out.append(_drawing_text(_bbox(lx, ly, w, sign * h, rot, ha, "baseline"),
                                         _clean(ln), rot, h, mirrored=sign < 0))
    except Exception:
        SKIPPED["text"] += 1


# v70: 도면 바닥(모형공간)에 그대로 놓인 속성 정의(ATTDEF). 블록을 풀면 남고, CAD 는 그 자리에 꼬리표(tag)를 글자로 보여 준다
# (창호 부호 원 안의 '9' / 'AD' 를 이렇게만 적은 사무소가 있다). 블록 안의 속성 정의와 외부참조 도면 바닥의 속성 정의는 화면에 보이지 않으므로 읽지 않는다.
# rules.json '도면장'.'속성정의글자' 로 끈다(sheets67.configure).
ATTDEF_TEXT = True


def _emit_attdef(e, out):
    try:
        if e.dxf.get("flags", 0) & 1 or not e.dxf.get("tag", ""):       # 1 = 숨김
            return
        from ezdxf.entities import Text as _T
        kept = {k: e.dxf.get(k) for k in ("insert", "align_point", "halign", "height", "rotation", "width", "extrusion") if e.dxf.hasattr(k)}
        kept["valign"] = e.dxf.get("valign", 0)
        n = len(out)
        _emit_text(_T.new(dxfattribs=dict(kept, text=e.dxf.tag)), out)
        for t in out[n:]:
            t.attdef = True
    except Exception:
        SKIPPED["text"] += 1


DIM_SHOWN_RE = re.compile(r"^\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s*$")


def _dim_shown(e, val):
    """v33: 덮어쓰지 않은 치수가 도면에 실제로 보여 주는 숫자. 치수 블록(*D…) 안에 CAD 가 그려 둔 글자가 숫자 하나뿐이고,
    그 숫자가 측정값을 그 글자의 소수 자리로 반올림한 값과 정확히 같을 때만 (예: 측정 999.66 → 블록 글자 '1000').
    치수 스타일의 DIMDEC 는 스타일 표에 값이 없는 도면이 있어(N현장) 읽지 않고, CAD 가 그린 글자로 확인한다. 못 읽으면 None."""
    try:
        name = e.dxf.get("geometry", None)
        doc = getattr(e, "doc", None)
        if not name or doc is None or name not in doc.blocks:
            return None
        got = []
        for be in doc.blocks[name]:
            k = be.dxftype()
            if k == "MTEXT":
                got.append(be.plain_text())
            elif k == "TEXT":
                got.append(be.dxf.text)
        got = [g for g in (_clean(x) for x in got) if g]
        if len(got) != 1:
            return None
        m = DIM_SHOWN_RE.match(got[0])
        if not m:
            return None
        dec = len(m.group(2) or "")
        shown = float(m.group(1).replace(",", "") + ("." + m.group(2) if m.group(2) else ""))
        if abs(val - shown) > 0.5 * 10 ** (-dec) + 1e-9:
            return None                 # 측정값의 반올림이 아니다(축척 배율·반올림 단위 등): 쓰지 않는다
        return shown
    except Exception:
        return None


def _dim_record(e, dims):
    """선형 치수의 실제 측정 구간(화면좌표)과 값.
    v33: 덮어쓰지 않은 치수는 도면에 보이는 숫자(_dim_shown)를 'disp' 에 따로 둔다. 'val'(측정값·덮어쓴 글자의 숫자)은 그대로."""
    try:
        dt = e.dimtype & 0x0F if hasattr(e, "dimtype") else e.dxf.dimtype & 0x0F
        if dt not in (0, 1):
            return
        p2, p3 = e.dxf.defpoint2, e.dxf.defpoint3
        ang = e.dxf.get("angle", 0) if dt == 0 else math.degrees(math.atan2(p3[1] - p2[1], p3[0] - p2[0]))
        a = round((ang % 180) / 90) % 2           # 0=가로, 1=세로
        val = e.get_measurement()
        val = float(val) if not hasattr(val, "magnitude") else float(val.magnitude)
        txt = (e.dxf.get("text", "") or "").strip()
        disp = _dim_shown(e, val) if txt in ("", "<>") else None
        if txt not in ("", "<>"):
            m = re.search(r"(?<![\d,])(?:\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.\d+)?", _clean(txt).replace("<>", f"{val:.0f}"))
            if not m:
                return                      # 'W', 'H', 'A' 같은 글자로 덮어쓴 치수: 실제 크기가 아니다
            if m:
                try:
                    val = float(m.group(0).replace(",", ""))
                except ValueError:
                    pass
        tm = e.dxf.get("text_midpoint", None)
        if tm is not None and OCS_FIX:
            o = _ocs_of(e)              # 치수 글자 위치(text_midpoint)는 OCS, 측정점(defpoint2·3)은 WCS
            if o is not None:
                tm = o.to_wcs(tm)
        tx, ty = (tm[0], -tm[1]) if tm is not None else ((p2[0] + p3[0]) / 2, -(p2[1] + p3[1]) / 2)
        if a == 0:
            span = (min(p2[0], p3[0]), max(p2[0], p3[0]))
        else:
            span = (min(-p2[1], -p3[1]), max(-p2[1], -p3[1]))
        # 측정점 위치: 세로치수는 측정점 x, 가로치수는 측정점 y (어느 창의 치수인지 판단용)
        px = (p2[0] + p3[0]) / 2
        py = -(p2[1] + p3[1]) / 2
        dims.append({"o": "h" if a == 0 else "v", "val": val, "span": span, "tx": tx, "ty": ty, "px": px, "py": py, "disp": disp})
    except Exception:
        SKIPPED["dim"] += 1


CLIPPED = {"n": 0}
CUR_CLIPS = []
CLIP_INFO = {}          # DXF 경로 → [{name, screen(x0,y0,x1,y1), block(x0,y0,x1,y1), turn, shape}]
# DXF 경로 → 재료분리대 범례를 찾는 데 쓸 글자('재' 기호, '…재료분리대…'). 도곽 사각형 바깥 표제란 띠에 놓인 범례(L현장)는
# 도곽을 나누면 어느 도곽에도 들지 않으므로 파일 단위로 따로 둔다 (v26, 금속 floor_metal 만 씀)
SIDE_TEXTS = {}
SIDE_TXT = re.compile(r"^\s*재\s*$|재료\s*분리대")


def _clip_kind(e, M, poly):
    """v62: 잘라 넣은 블록의 놓인 방향과 잘림 모양(CUR_CLIPS 에 덧붙이는 값. 있던 값은 그대로).
    turn = 회전·반전·가로세로 다른 배율이 있는가(None 이면 모름), shape = 'rect'(축에 나란한 네모)·'poly'(그 밖)·'inverted'(뒤집힌 잘림)·None(모름)."""
    turn = shape = None
    try:
        u, v = M.transform_direction((1, 0, 0)), M.transform_direction((0, 1, 0))
        m = max(abs(u[0]), abs(v[1]), 1e-12)
        turn = not (u[0] > 0 and v[1] > 0 and abs(u[1]) <= 1e-6 * m and abs(v[0]) <= 1e-6 * m and abs(u[0] - v[1]) <= 1e-6 * m)
    except Exception:
        pass
    try:
        from ezdxf.xclip import XClip
        if XClip(e).get_block_clipping_path().is_inverted_clip:
            shape = "inverted"
        else:
            xs, ys = [p[0] for p in poly], [p[1] for p in poly]
            tx, ty = 1e-6 * max(1, max(xs) - min(xs)), 1e-6 * max(1, max(ys) - min(ys))
            box = len(poly) == 4 and all(min(p[0] - min(xs), max(xs) - p[0]) < tx and min(p[1] - min(ys), max(ys) - p[1]) < ty for p in poly)
            shape = "rect" if box else "poly"
    except Exception:
        pass
    return {"turn": turn, "shape": shape}


def _clip_polygon(e):
    """XCLIP 으로 일부만 보이게 한 블록(INSERT)의 보이는 범위(화면좌표 다각형). 없으면 None.
    큰 단면·평면을 블록 하나로 두고 장마다 다른 부분만 잘라 보여 주는 도면에서, 자르지 않으면 같은 그림이 여러 번 겹쳐 읽힌다."""
    try:
        if not e.has_extension_dict:
            return None
        d = e.get_extension_dict().dictionary
        if "ACAD_FILTER" not in d:
            return None
        sp = d["ACAD_FILTER"].get("SPATIAL")
        if sp is None or sp.dxftype() != "SPATIAL_FILTER" or not sp.dxf.get("is_clipping_enabled", 1):
            return None
        b = [(v[0], v[1]) for v in sp.boundary_vertices]
        if len(b) < 2:
            return None
        if len(b) == 2:
            b = [b[0], (b[1][0], b[0][1]), b[1], (b[0][0], b[1][1])]
        tmi = sp.transform_matrix
        tmi.inverse()
        im = sp.inverse_insert_matrix
        M = e.matrix44()
        out, blk = [], []
        for x, y in b:
            q = im.transform(tmi.transform((x, y, 0)))        # 블록 안 좌표
            w = M.transform(q)
            blk.append((q[0], q[1]))
            out.append((w[0], -w[1]))
        # 외부참조 파일(블록 정의의 xref_path, 변환기가 xref 를 블록으로 풀어 둔 경우 포함)과 삽입 축척 (v26: 여러 상세를 모은 도곽 판정)
        xp = ""
        try:
            b_ = e.doc.blocks.get(e.dxf.name) if getattr(e, "doc", None) is not None else None
            if b_ is not None and b_.block is not None:
                xp = b_.block.dxf.get("xref_path", "") or (e.dxf.name if b_.block.is_xref else "")
        except Exception:
            xp = ""
        # 어느 블록의 어느 부분을 어디에 보여 주는지 기록 (같은 그림을 구간별로 잘라 늘어놓은 장을 알아보는 데 쓴다)
        CUR_CLIPS.append({"name": e.dxf.name, "xref": xp, "sx": e.dxf.get("xscale", 1) or 1, "sy": e.dxf.get("yscale", 1) or 1,
                          "screen": (min(p[0] for p in out), min(p[1] for p in out), max(p[0] for p in out), max(p[1] for p in out)),
                          "block": (min(p[0] for p in blk), min(p[1] for p in blk), max(p[0] for p in blk), max(p[1] for p in blk)),
                          **_clip_kind(e, M, out)})
        return out
    except Exception:
        return None


def _inside(poly, x, y):
    n, c = len(poly), False
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            c = not c
    return c


def _clip_seg_rect(sg, r):
    """선분을 축에 나란한 사각형으로 자른다 (Liang–Barsky). 밖이면 None"""
    x0, y0, x1, y1 = sg
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p_, q_ in ((-dx, x0 - r[0]), (dx, r[2] - x0), (-dy, y0 - r[1]), (dy, r[3] - y0)):
        if p_ == 0:
            if q_ < 0:
                return None
            continue
        t = q_ / p_
        if p_ < 0:
            if t > t1:
                return None
            t0 = max(t0, t)
        else:
            if t < t0:
                return None
            t1 = min(t1, t)
    if t0 == 0.0 and t1 == 1.0:
        return sg
    return (x0 + t0 * dx, y0 + t0 * dy, x0 + t1 * dx, y0 + t1 * dy)


def _apply_clip(poly, texts, segs, rects, dims):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    r = (min(xs), min(ys), max(xs), max(ys))
    is_rect = len(poly) == 4 and all(abs(p[0] - r[0]) < 1e-6 * max(1, abs(r[2] - r[0])) or abs(p[0] - r[2]) < 1e-6 * max(1, abs(r[2] - r[0])) for p in poly) \
        and all(abs(p[1] - r[1]) < 1e-6 * max(1, abs(r[3] - r[1])) or abs(p[1] - r[3]) < 1e-6 * max(1, abs(r[3] - r[1])) for p in poly)
    ins = (lambda x, y: r[0] <= x <= r[2] and r[1] <= y <= r[3]) if is_rect else (lambda x, y: _inside(poly, x, y))
    texts[:] = [t for t in texts if ins(t.cx, t.cy)]
    if is_rect and _SEG_REC is not None:
        # v31 선 레이어 기록 중: 잘린 선도 원래 선의 레이어를 물려받는다 (결과 선 목록은 아래 기존 경로와 같다)
        out = []
        x0_, y0_, x1_, y1_ = r
        for sg in segs:
            a, b, d, e = sg
            if x0_ <= a <= x1_ and x0_ <= d <= x1_ and y0_ <= b <= y1_ and y0_ <= e <= y1_:
                out.append(sg)                   # v69: 두 끝이 다 안이면 _clip_seg_rect 가 그대로 돌려주는 선
                continue
            c = _clip_seg_rect(sg, r)
            if c is None:
                continue
            if c is not sg:
                if _SEG_REC.__class__ is _SegLog:
                    _SEG_REC.inherit(c, sg)          # v69: 날것 읽기 중. 되살릴 때 그때의 사전에서 물려받는다
                else:
                    L = _SEG_REC.get(sg)
                    if L is not None:
                        _SEG_REC.setdefault(c, L)
            out.append(c)
        segs[:] = out
    elif is_rect:
        segs[:] = [c for c in (_clip_seg_rect(sg, r) for sg in segs) if c is not None]
    else:
        segs[:] = [sg for sg in segs if ins((sg[0] + sg[2]) / 2, (sg[1] + sg[3]) / 2)]
    if rects is not None:
        rects[:] = [q for q in rects if ins(q[0], q[1]) and ins(q[2], q[3])]
    if dims is not None:
        dims[:] = [d for d in dims if ins(d["tx"], d["ty"])]


# ---- 금속(트렌치·재료분리대) 옆길: 레이어·블록 이름이 필요한 도형만 따로 모은다 (v25) -----------------------
# 기존 texts/segments/rects/dims 의 내용·순서는 바꾸지 않는다. 모은 것은 Sheet.layered 에 둔다.
#   {"k": "poly", "layer", "pts": [(x, y)…] 화면좌표, "closed", "chain": (블록 이름…), "cut": 클립 경계에 잘림}
#   {"k": "ins", "name", "layer", "chain", "cx", "cy" 화면좌표 중심, "w", "h" 실제 크기(축척 반영, 블록 축 기준), "sx", "sy"}
METAL_LAYER = re.compile(r"트렌치|트랜치|TRENCH|재료\s*분리대", re.I)
METAL_BLOCK = re.compile(r"무소음\s*트[렌랜]치", re.I)
LAY_SKIPPED = {"n": 0}          # 금속 옆길에서 읽다 실패해 건너뛴 객체 수 (기존 순회에는 영향 없음)
_LAYER_HIT = {}
_BLOCK_EXT = {}


# v31: 일반 선(segments)의 레이어. 기존 segments(4개 값 튜플)·순서는 그대로 두고, 읽는 동안 옆에서
# 선 값(x0, y0, x1, y1) → 레이어 사전(_SEG_REC)을 만든다. 다 읽은 뒤 트렌치 글자가 있는 파일만
# SEG_LAYERS[경로] = (그 파일의 segments 목록, 같은 순서의 레이어 목록) 으로 남기고 사전은 버린다(메모리).
# 금속 글자 트렌치(floor_metal)만 쓴다. 선 값이 같은 다른 레이어 선이 있으면 먼저 읽은 쪽 레이어가 남는다.
_SEG_REC = None
SEG_LAYERS = {}
WIN_KEEP = None           # v67 (a11): 창 레이어 선을 남기는 함수(rules.json 도면장.층평면도창그림 이 켜져 있을 때 sheets67.configure 가 넣는다)
SEG_LAYER_TXT = re.compile(r"트[렌랜]치|TRENCH|집\s*수\s*정|SUMP\s*PIT", re.I)     # v32: 집수정 글자가 있는 파일도
SEG_LAYER_NAME = re.compile(r"SUMP|집\s*수\s*정", re.I)                             # v32: 집수정 이름 레이어가 있는 파일도 (글자 없이 레이어만 있는 평면도)


# ---- 방충망 탐색 전용 옆길 (v34, 2026-11-30): MULTILEADER 글자와 레이어·블록 이름 ---------------------------------
# MULTILEADER 글자는 일반 texts 에 넣지 않는다(일람표 칸·평면 태그·문 번호·트렌치 글자 판정의 입력이 바뀌지 않게).
# 같은 DXF 를 읽는 동안 별도 목록에 모아 MLEADERS[경로] 에 둔다. 블록 안 것은 virtual_entities() 가 옮겨 준 좌표,
# 잘라 넣은(XCLIP) 블록은 글자 자리가 보이는 범위 안인 것만, xref 는 삽입 변환으로 옮긴다(_merge_ml).
#   {"text", "x", "y" 화면좌표(글자 삽입점), "ends": [(x, y) 리더 화살 끝…], "layer", "chain": (블록 이름…), "handle"}
# 같은 글이 같은 자리(0.5 단위)에 두 번 모이면 하나만 남긴다(같은 개체의 중복 수집 방지). 다른 자리의 반복 삽입은 따로 남는다.
_ML_REC = None            # 읽는 중인 파일의 {"items": [...], "fail": n}
MLEADERS = {}             # DXF 경로 → 위 목록
SCREEN_TEXTS = {}         # v68: DXF 경로 → 방충망 글 전체(도곽 안팎)
SCREEN_INFO = {}          # DXF 경로 → {"ml_fail": n, "ml_n": n, "xref_missing": [xref 이름], "layers": [...], "blocks": [...]}
SCREEN_NAME_RE = re.compile(r"방\s*충\s*망|SCREEN", re.I)


# ---- 금속 근거 전용 옆길 (2026-11-30, 금속 ④⑤ 근거 줄): 난간 이름 블록의 실제 삽입 자리와 MULTILEADER 원목록 ----------
# 일반 texts·segments·MLEADERS 는 바꾸지 않는다. 읽는 동안 따로 모아
#   RAIL_INSERTS[경로] = [{"name", "x", "y" 화면좌표(삽입점), "layer", "chain": (바깥 블록 이름…), "handle"}]
#     - 이름이 난간·핸드레일·RAILING 등인 블록이 실제로 삽입된 자리만(블록 정의만 있는 것은 안 들어간다).
#       바깥 블록 이름에 이미 난간 이름이 있으면(난간 블록 안의 부품 블록) 따로 세지 않는다.
#     - 잘라 넣은(XCLIP) 블록 안은 삽입점이 보이는 범위 안인 것만, xref 는 삽입 변환으로 옮긴다.
#   EVID_INFO[경로] = {"rail_block_defs": [난간 이름 블록 정의 이름…]}  (정의만 있고 삽입이 없는 것을 근거에서 구별하려고)
#   MLEADERS_ALL[경로] = MULTILEADER 원목록(같은 글·같은 자리 묶기 전, 화살 끝 포함). MLEADERS 는 그대로다.
RAIL_BLOCK_RE = re.compile(r"난\s*간|핸\s*드\s*레\s*일|HAND\s*-?\s*RAIL|RAILING|손\s*스\s*침|BALUST", re.I)
_INS_REC = None
RAIL_INSERTS = {}
EVID_INFO = {}
MLEADERS_ALL = {}


# ---- 빗금(HATCH) 옆길 (v64, 2026-12-24): 일람표 그림에서 유리가 아닌 자리를 알아보는 데만 쓴다 ----------------------------
# texts·segments·rects·dims 는 바꾸지 않는다. 읽는 동안 경계마다 (x0, y0, x1, y1, 레이어, 무늬) 를 따로 모아
# HATCHES[경로] 에 두고, 일람표 장에만 sheet_hatches(sheet) 로 sheet.hatches 를 붙인다(glass_row.attach 가 부른다).
# 좌표는 화면좌표 경계 상자. 블록 안 것은 virtual_entities() 가 옮겨 준 좌표, 잘라 넣은(XCLIP) 블록은 가운데가 보이는 범위 안인 것만,
# xref 는 삽입 변환으로 옮긴다. 무늬 이름은 도면 그대로(한 색 채움은 'SOLID').
_HATCH_REC = None         # 읽는 중인 파일의 {"items": [...], "fail": n}
HATCHES = {}              # DXF 경로 → 위와 같은 꼴


def _hatch_rec(e, play):
    try:
        L = e.dxf.get("layer", "0") or "0"
        L = play if L == "0" else L
        pat = "SOLID" if e.dxf.get("solid_fill", 0) else str(e.dxf.get("pattern_name", "") or "")
        o, zz = _ocs_of(e), (e.dxf.get("elevation", None) or (0, 0, 0))[2]
        for q in e.paths.paths:
            if hasattr(q, "vertices"):
                pts = [(v[0], v[1]) for v in q.vertices]
            else:
                pts = []
                for g in q.edges:
                    if hasattr(g, "radius"):
                        pts += [(g.center[0] - g.radius, g.center[1] - g.radius), (g.center[0] + g.radius, g.center[1] + g.radius)]
                    elif hasattr(g, "major_axis"):
                        r = math.hypot(g.major_axis[0], g.major_axis[1])
                        pts += [(g.center[0] - r, g.center[1] - r), (g.center[0] + r, g.center[1] + r)]
                    elif hasattr(g, "control_points"):
                        pts += [(v[0], v[1]) for v in (g.control_points or g.fit_points)]
                    else:
                        pts += [(g.start[0], g.start[1]), (g.end[0], g.end[1])]
            if o is not None:
                pts = [(w[0], w[1]) for w in (o.to_wcs((x, y, zz)) for x, y in pts)]
            if pts:
                xs, ys = [v[0] for v in pts], [-v[1] for v in pts]
                _HATCH_REC["items"].append((min(xs), min(ys), max(xs), max(ys), L, pat))
    except Exception:
        _HATCH_REC["fail"] += 1


def _merge_hatches(src, ins, base, sx, sy, rot):
    """xref Sheet 의 빗금 상자(참조 원본 화면좌표)를 삽입 변환으로 옮긴 새 목록(_merge_xref 의 사각형과 같은 방법)."""
    c, s_ = math.cos(math.radians(rot or 0)), math.sin(math.radians(rot or 0))

    def tf(x, ys):
        dx, dy = (x - base[0]) * sx, (-ys - base[1]) * sy
        return ins[0] + dx * c - dy * s_, -(ins[1] + dx * s_ + dy * c)
    out = []
    for q in src:
        pts = [tf(q[0], q[1]), tf(q[2], q[1]), tf(q[2], q[3]), tf(q[0], q[3])]
        xs, ys = [v[0] for v in pts], [v[1] for v in pts]
        out.append((min(xs), min(ys), max(xs), max(ys)) + tuple(q[4:]))
    return out


def sheet_hatches(sheet):
    """일람표 장(도곽) 하나에 sheet.hatches(그 장 범위에 걸친 빗금 상자)와 sheet.hatch_fail(읽다 실패한 수)을 붙인다.
    그 파일의 빗금을 읽은 적이 없으면(저장해 둔 장, PDF) 아무것도 붙이지 않는다. 이미 붙어 있으면 그대로 둔다."""
    rec = HATCHES.get(sheet.source)
    if rec is None or getattr(sheet, "hatches", None) is not None:
        return getattr(sheet, "hatches", None)
    x0, y0, x1, y1 = getattr(sheet, "bounds", None) or (0, 0, sheet.width, sheet.height)
    sheet.hatches = [{"bbox": tuple(q[:4]), "layer": q[4], "pattern": q[5]} for q in rec["items"]
                     if q[2] >= x0 and q[0] <= x1 and q[3] >= y0 and q[1] <= y1]
    sheet.hatch_fail = rec["fail"]
    return sheet.hatches


def _ins_rec(e, chain):
    try:
        nm = e.dxf.name or ""
        if not RAIL_BLOCK_RE.search(nm) or any(RAIL_BLOCK_RE.search(c or "") for c in chain):
            return
        p = e.dxf.insert
        o = _ocs_of(e)
        if o is not None:
            q = o.to_wcs((p[0], p[1], p[2] if len(p) > 2 else 0))
            p = (q[0], q[1])
        _INS_REC["items"].append({"name": nm, "x": p[0], "y": -p[1], "layer": e.dxf.get("layer", "0"),
                                  "chain": tuple(chain), "handle": e.dxf.get("handle", None)})
    except Exception:
        _INS_REC["fail"] += 1


def _ml_rec(e, chain):
    try:
        from ezdxf.tools.text import plain_mtext
        c = e.context
        mt = getattr(c, "mtext", None)
        if mt is None:
            return                                   # 블록 내용 리더(글자 없음)
        s = plain_mtext(mt.default_content or "", split=False).strip()
        if not s:
            return
        p = mt.insert
        ends = []
        for ld in (c.leaders or []):
            for ln in (ld.lines or []):
                vs = list(ln.vertices or [])
                if vs:
                    ends.append((vs[0][0], -vs[0][1]))
            if not ld.lines and getattr(ld, "last_leader_point", None) is not None:
                q = ld.last_leader_point
                ends.append((q[0], -q[1]))
        _ML_REC["items"].append({"text": s, "x": p[0], "y": -p[1], "ends": ends, "layer": e.dxf.get("layer", "0"),
                                 "chain": tuple(chain), "handle": e.dxf.get("handle", None)})
    except Exception:
        _ML_REC["fail"] += 1


def _clip_ml(poly, m0):
    """잘라 넣은 블록 안에서 모은 MULTILEADER(목록의 m0 번째부터) 중 글자 자리가 보이는 범위 밖인 것을 버린다."""
    if _ML_REC is None:
        return
    try:
        lst = _ML_REC["items"]
        lst[m0:] = [m for m in lst[m0:] if _inside(poly, m["x"], m["y"])]
    except Exception:
        _ML_REC["fail"] += 1


def _merge_ml(src, ins, base, sx, sy, rot, xname):
    """xref Sheet 의 MULTILEADER 목록(참조 원본 화면좌표)을 삽입 변환으로 옮긴 새 목록."""
    c, s_ = math.cos(math.radians(rot or 0)), math.sin(math.radians(rot or 0))

    def tf(x, ys):
        y = -ys
        dx, dy = (x - base[0]) * sx, (y - base[1]) * sy
        return ins[0] + dx * c - dy * s_, -(ins[1] + dx * s_ + dy * c)
    out = []
    for m in src:
        X, Y = tf(m["x"], m["y"])
        out.append(dict(m, x=X, y=Y, ends=[tf(a, b) for a, b in m["ends"]], chain=(xname,) + tuple(m["chain"])))
    return out


def _screen_names(doc, odd=None):
    """레이어·블록 이름 중 방충망·SCREEN 이 든 것 (검색 단서용). 못 읽은 것은 odd 에 적는다(v69: 보관하지 않게)."""
    lay, blk = [], []
    try:
        lay = sorted({L.dxf.name for L in doc.layers if SCREEN_NAME_RE.search(L.dxf.name or "")})
    except Exception:
        if odd is not None:
            odd.append("screen")
    try:
        blk = sorted({b.name for b in doc.blocks if b.name and not b.name.startswith("*") and SCREEN_NAME_RE.search(b.name)})
    except Exception:
        if odd is not None:
            odd.append("screen")
    return lay, blk


def _seg_rec(e, play, qs):
    try:
        L = e.dxf.get("layer", "0") or "0"
        if L == "0":
            L = play
        for q in qs:
            _SEG_REC.setdefault(q, L)
    except Exception:
        if _SEG_REC.__class__ is _SegLog:
            _SEG_REC.failed = True                  # v69: 빠진 기록이 있으면 보관하지 않는다


class _SegLog:
    """v69: 파일 하나를 읽는 동안의 선 레이어 기록. 바깥 파일과 xref 가 사전 하나를 setdefault 로 나눠 쓰므로,
    보관할 때는 사전이 아니라 '처음 붙은 순서'(log)를 남긴다. log 는 선, 값, 선, 값… 한 줄이고 짝은 extend 한 번으로
    넣는다(중간에 끊겨 짝이 어긋나지 않게). 값이 튜플이면 그 선에서 물려받는다는 뜻. failed = 기록하다 오류."""
    def __init__(self):
        self.d, self.log, self.failed = {}, [], False

    def get(self, q):
        return self.d.get(q)

    def setdefault(self, q, L):
        try:
            if q not in self.d:
                self.log.extend((q, L))
                self.d[q] = L
        except BaseException:
            self.failed = True
            raise

    def inherit(self, c, sg):
        try:
            if c not in self.d:
                self.log.extend((c, sg))
                L = self.d.get(sg)
                if L is not None:
                    self.d[c] = L
        except BaseException:
            self.failed = True
            raise


def _replay_segs(rec, log):
    """_SegLog 의 기록을 사전 rec 에 처음부터 다시 붙인 것과 같게 한다."""
    if rec is None:
        return
    it = iter(log)
    for q, v in zip(it, it):
        if v.__class__ is tuple:
            v = rec.get(v)
            if v is None:
                continue
        rec.setdefault(q, v)


def _metal_layer(name):
    v = _LAYER_HIT.get(name)
    if v is None:
        v = _LAYER_HIT[name] = bool(METAL_LAYER.search(name or ""))
    return v


def _lay_poly(e, t, L, chain, lay, sc=1.0):
    """대상 레이어의 LINE/LWPOLYLINE/POLYLINE 한 개 → lay 에 기록 (실패는 여기서 삼킨다)."""
    try:
        o = _ocs_of(e) if t != "LINE" else None          # v26: 반전 삽입 안의 2D 개체는 OCS → WCS (OCS_FIX 와 상관없이)
        if t == "LINE":
            s, en = e.dxf.start, e.dxf.end
            pts, closed = [(s[0], -s[1]), (en[0], -en[1])], False
        elif t == "LWPOLYLINE":
            if o is not None:
                pts = [(v[0], -v[1]) for v in e.vertices_in_wcs()]
            else:
                pts = [(p[0], -p[1]) for p in e.get_points("xy")]
            closed = bool(e.closed)
        else:
            if o is not None and e.is_2d_polyline:
                pts = [(v[0], -v[1]) for v in e.points_in_wcs()]
            else:
                pts = [(v.dxf.location[0], -v.dxf.location[1]) for v in e.vertices]
            closed = bool(e.is_closed)
        if len(pts) >= 2 and closed and pts[0] == pts[-1]:
            pts = pts[:-1]
        elif len(pts) >= 4 and pts[0] == pts[-1]:
            pts, closed = pts[:-1], True
        if len(pts) >= 2:
            lay.append({"k": "poly", "layer": L, "pts": pts, "closed": closed, "chain": tuple(chain), "cut": False, "sc": sc})
    except Exception:
        LAY_SKIPPED["n"] += 1


def _block_extent(e):
    """블록 정의 안 선들의 범위 (블록 좌표). 이름별로 한 번만 잰다."""
    key = (id(getattr(e, "doc", None)), e.dxf.name)
    if key in _BLOCK_EXT:
        return _BLOCK_EXT[key]
    xs, ys = [], []
    try:
        for b in e.block():
            bt = b.dxftype()
            try:
                if bt == "LINE":
                    for p in (b.dxf.start, b.dxf.end):
                        xs.append(p[0]); ys.append(p[1])
                elif bt == "LWPOLYLINE":
                    o = _ocs_of(b)
                    for p in (b.vertices_in_wcs() if o is not None else b.get_points("xy")):
                        xs.append(p[0]); ys.append(p[1])
                elif bt == "POLYLINE":
                    o = _ocs_of(b)
                    if o is not None and b.is_2d_polyline:
                        for p in b.points_in_wcs():
                            xs.append(p[0]); ys.append(p[1])
                    else:
                        for v in b.vertices:
                            xs.append(v.dxf.location[0]); ys.append(v.dxf.location[1])
            except Exception:
                continue
    except Exception:
        pass
    ext = (min(xs), min(ys), max(xs), max(ys)) if xs else None
    _BLOCK_EXT[key] = ext
    return ext


def _lay_insert(e, L, chain, lay):
    """무소음트렌치 같은 이름의 블록 삽입 → lay 에 기록 (실패는 여기서 삼킨다)."""
    try:
        ext = _block_extent(e)
        sx, sy = e.dxf.get("xscale", 1) or 1, e.dxf.get("yscale", 1) or 1
        if ext:
            M = e.matrix44()
            c = M.transform(((ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2, 0))
            w, h = (ext[2] - ext[0]) * abs(sx), (ext[3] - ext[1]) * abs(sy)
        else:
            p = e.dxf.insert
            c, w, h = (p[0], p[1]), 0.0, 0.0
        lay.append({"k": "ins", "name": e.dxf.name, "layer": L, "chain": tuple(chain), "cx": c[0], "cy": -c[1],
                    "w": w, "h": h, "sx": sx, "sy": sy})
    except Exception:
        LAY_SKIPPED["n"] += 1


def _lay_center(r):
    if r["k"] == "ins":
        return r["cx"], r["cy"]
    xs, ys = [p[0] for p in r["pts"]], [p[1] for p in r["pts"]]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def _clip_layered(poly, lay):
    """금속 옆길의 클립: 축과 나란한 사각형이면 선을 실제로 자르고, 그 밖 다각형이면 선분 중점으로 남기거나 버린다.
    일부만 남은 선은 열린 조각(cut=True)으로 바꾼다 → 잘린 폐합선을 사각형으로 세지 않는다. 블록은 중심이 안에 있으면 남긴다."""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    r = (min(xs), min(ys), max(xs), max(ys))
    is_rect = len(poly) == 4 and all(abs(p[0] - r[0]) < 1e-6 * max(1, abs(r[2] - r[0])) or abs(p[0] - r[2]) < 1e-6 * max(1, abs(r[2] - r[0])) for p in poly) \
        and all(abs(p[1] - r[1]) < 1e-6 * max(1, abs(r[3] - r[1])) or abs(p[1] - r[3]) < 1e-6 * max(1, abs(r[3] - r[1])) for p in poly)
    ins = (lambda x, y: r[0] <= x <= r[2] and r[1] <= y <= r[3]) if is_rect else (lambda x, y: _inside(poly, x, y))
    out = []
    for it in lay:
        try:
            if it["k"] == "ins":
                if ins(it["cx"], it["cy"]):
                    out.append(it)
                continue
            pts = it["pts"]
            ring = pts + [pts[0]] if it["closed"] else pts
            pieces, cur, whole = [], [], True
            for a, b in zip(ring, ring[1:]):
                sg = (a[0], a[1], b[0], b[1])
                if is_rect:
                    c = _clip_seg_rect(sg, r)
                else:
                    c = sg if ins((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) else None
                if c is None:
                    whole = False
                    if cur:
                        pieces.append(cur); cur = []
                    continue
                if c != sg:
                    whole = False
                p0, p1 = (c[0], c[1]), (c[2], c[3])
                if cur and abs(cur[-1][0] - p0[0]) < 1e-9 and abs(cur[-1][1] - p0[1]) < 1e-9:
                    cur.append(p1)
                else:
                    if cur:
                        pieces.append(cur)
                    cur = [p0, p1]
                if abs(p1[0] - b[0]) > 1e-9 or abs(p1[1] - b[1]) > 1e-9:      # 끝이 잘렸으면 조각을 닫는다
                    pieces.append(cur); cur = []
            if cur:
                pieces.append(cur)
            if whole:
                out.append(it)
                continue
            for pc in pieces:
                if len(pc) >= 2:
                    out.append(dict(it, pts=pc, closed=False, cut=True, was_closed=bool(it["closed"] or it.get("was_closed"))))
        except Exception:
            LAY_SKIPPED["n"] += 1
    lay[:] = out


def _walk(entities, texts, segs, depth=0, rects=None, dims=None, lay=None, play="0", chain=(), sc=1.0, circles=None, arcs=None):
    for e in entities:
        t = e.dxftype()
        if lay is not None and t in ("LINE", "LWPOLYLINE", "POLYLINE", "INSERT"):
            try:
                L = e.dxf.get("layer", "0") or "0"
                if L == "0":
                    L = play                       # 블록 안 레이어 0 은 삽입 레이어를 물려받는다
                if t == "INSERT":
                    if METAL_BLOCK.search(e.dxf.name or ""):
                        _lay_insert(e, L, chain, lay)
                elif _metal_layer(L):
                    _lay_poly(e, t, L, chain, lay, sc)
            except Exception:
                LAY_SKIPPED["n"] += 1
        if t == "INSERT" and _INS_REC is not None:
            _ins_rec(e, chain)                     # 금속 근거 옆길: 난간 이름 블록 삽입 자리 (texts·segs 와 무관)
        if t == "HATCH":
            if _HATCH_REC is not None:
                _hatch_rec(e, play)                # v64 빗금 옆길: texts·segs 에는 넣지 않는다(지금까지도 읽지 않던 개체)
            continue
        if t == "DIMENSION" and dims is not None:
            _dim_record(e, dims)
        if t in ("MULTILEADER", "MLEADER"):
            if _ML_REC is not None:
                _ml_rec(e, chain)                  # v34 방충망 옆길: texts 에는 넣지 않는다
            continue
        if t == "CIRCLE" and circles is not None:
            try:
                center = e.ocs().to_wcs(e.dxf.center)
                circle = (center.x, -center.y, e.dxf.radius)
                if circle[2] <= 0 or not all(map(math.isfinite, circle)):
                    raise ValueError("원 중심 또는 반지름 오류")
                circles.append(circle)
            except Exception:
                SKIPPED["circle"] += 1
            continue
        if t == "ARC" and arcs is not None:
            # v67 (x_h): 원호는 선(segs)에 넣지 않고 arcs 에만 모은다: (가운데 x, y, 반지름, 시작각, 끝각, 가운데각) 화면 좌표·도
            try:
                arc = _arc_record(e)
                if arc:
                    arcs.append(arc)
            except Exception:
                SKIPPED["arc"] += 1
            continue
        if t in ("TEXT", "MTEXT", "ATTRIB"):
            _emit_text(e, texts)
        elif t == "ATTDEF" and depth == 0:
            _emit_attdef(e, texts)
        elif t == "LINE":
            s, en = e.dxf.start, e.dxf.end
            segs.append((s[0], -s[1], en[0], -en[1]))
            if _SEG_REC is not None:
                _seg_rec(e, play, segs[-1:])
        elif t == "LWPOLYLINE":
            o = _ocs_of(e) if OCS_FIX else None
            if o is not None:
                pts = [(v[0], v[1]) for v in e.vertices_in_wcs()]      # 반전 삽입 안: OCS → WCS (v26)
            else:
                pts = [(p[0], p[1]) for p in e.get_points("xy")]
            if rects is not None and len(pts) in (4, 5) and (e.closed or pts[0] == pts[-1]):
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                if len({round(x, 3) for x in xs}) == 2 and len({round(y, 3) for y in ys}) == 2:
                    rects.append((min(xs), -max(ys), max(xs), -min(ys)))
            if e.closed and pts:
                pts.append(pts[0])
            n0 = len(segs)
            segs += [(a[0], -a[1], b[0], -b[1]) for a, b in zip(pts, pts[1:])]
            if _SEG_REC is not None:
                _seg_rec(e, play, segs[n0:])
        elif t in ("INSERT", "DIMENSION") and depth < 6:
            # 금속 옆길: 블록 안으로 물려줄 레이어·블록 이름 (실패해도 기존 순회는 그대로)
            c_lay, c_play, c_chain, c_sc = None, play, chain, sc
            if lay is not None and t == "INSERT":
                try:
                    c_play = e.dxf.get("layer", "0") or "0"
                    if c_play == "0":
                        c_play = play
                    c_chain = chain + (e.dxf.name,)
                    # 블록 안 도형의 누적 축척 (가상 삽입의 축척은 이미 바깥 축척이 곱해진 값). 축소 삽입한 키플랜 등을 가려내는 데 쓴다
                    c_sc = math.sqrt(abs((e.dxf.get("xscale", 1) or 1) * (e.dxf.get("yscale", 1) or 1)))
                    c_lay = lay
                except Exception:
                    LAY_SKIPPED["n"] += 1
                    c_lay = None
            try:
                if t == "INSERT":
                    for a in e.attribs:
                        _emit_text(a, texts)
                poly = _clip_polygon(e) if t == "INSERT" else None
                if poly:
                    t_, s_, r_, d_ = [], [], ([] if rects is not None else None), ([] if dims is not None else None)
                    l_ = [] if c_lay is not None else None
                    m0 = len(_ML_REC["items"]) if _ML_REC is not None else 0
                    i0 = len(_INS_REC["items"]) if _INS_REC is not None else 0
                    h0 = len(_HATCH_REC["items"]) if _HATCH_REC is not None else 0
                    local_circles, local_arcs = [], []
                    _walk(e.virtual_entities(), t_, s_, depth + 1, r_, d_, l_, c_play, c_chain, c_sc, local_circles, local_arcs)
                    if arcs is not None:
                        arcs.extend(q for q in local_arcs if _inside(poly, *q[:2]))
                    if circles is not None:
                        circles.extend(q for q in local_circles if _inside(poly, *q[:2]))
                    _apply_clip(poly, t_, s_, r_, d_)
                    _clip_ml(poly, m0)
                    if _INS_REC is not None:
                        try:
                            _INS_REC["items"][i0:] = [m for m in _INS_REC["items"][i0:] if _inside(poly, m["x"], m["y"])]
                        except Exception:
                            _INS_REC["fail"] += 1
                    if _HATCH_REC is not None:
                        _HATCH_REC["items"][h0:] = [q for q in _HATCH_REC["items"][h0:] if _inside(poly, (q[0] + q[2]) / 2, (q[1] + q[3]) / 2)]
                    CLIPPED["n"] += 1
                    texts += t_
                    segs += s_
                    if rects is not None:
                        rects += r_
                    if dims is not None:
                        dims += d_
                    if l_:
                        try:
                            _clip_layered(poly, l_)
                            c_lay += l_
                        except Exception:
                            LAY_SKIPPED["n"] += 1
                    continue
                first = len(texts)
                _walk(e.virtual_entities(), texts, segs if t == 'INSERT' else [], depth + 1, rects, dims if t == 'INSERT' else None,  # 치수선은 도형에서 제외
                      c_lay, c_play, c_chain, c_sc, circles if t == "INSERT" else None, arcs if t == "INSERT" else None)
                if t == "DIMENSION":
                    for label in texts[first:]:
                        label.dimension = True
            except Exception:
                SKIPPED["insert"] += 1


def _tolerant_ezdxf():
    """변환기가 만든 DXF 가 손상돼 있어도(중복 핸들, 깨진 DIMSTYLE 참조) 읽을 수 있게 ezdxf 의 2차 적재를 관대하게 바꾼다.
    실패하는 개체 하나 때문에 도면 전체를 버리지 않고 그 개체만 건너뛴다."""
    import ezdxf.document as d
    if getattr(d.Drawing, "_takeoff_patched", False):
        return
    def _2nd(self):
        db = self.entitydb
        for entity in list(db.values()):
            try:
                cmd = entity.post_load_hook(self)
            except Exception:
                continue
            if cmd is not None:
                self._post_init_commands.append(cmd)
    d.Drawing._2nd_loading_stage = _2nd
    # v70: 도면층 이름에 못 쓰는 글자가 든 도면('지_체?', 글자 깨짐)은 폴리선·블록 끝 표시(SEQEND)를 새로 만들다가 도면 전체가 멈췄다.
    # 끝 표시에는 그려지는 것이 없으므로 그 도면층만 '0' 으로 만든다(다른 도면은 앞과 같은 길)
    from ezdxf.entities import subentity as _se, factory as _fa
    from ezdxf.lldxf.const import DXFValueError
    first = _se.LinkedEntities.new_seqend
    def new_seqend(self):
        try:
            return first(self)
        except DXFValueError:
            end = _fa.create_db_entry("SEQEND", {"layer": "0"}, self.doc) if self.doc else _fa.new("SEQEND", {"layer": "0"})
            self.link_seqend(end)
    _se.LinkedEntities.new_seqend = new_seqend
    d.Drawing._takeoff_patched = True
    try:                                # v69: ezdxf 의 느린 곳 바꿔 끼우기(takeoff/ezfast.py 가 있을 때만)
        from . import ezfast
        ezfast.install()
    except Exception:
        pass


def _ensure_eof(path):
    """끝에 EOF 태그가 없는 DXF(변환기가 중간에 끊긴 것)는 EOF 를 붙인 사본을 만들어 읽는다."""
    import os
    with open(path, "rb") as f:
        f.seek(0, 2)
        n = f.tell()
        f.seek(max(0, n - 4096))
        tail = f.read()
    if b"EOF" in tail:
        return path
    fixed = os.path.splitext(path)[0] + "._eof.dxf"
    with open(path, "rb") as src, open(fixed, "wb") as dst:
        body = src.read()
        dst.write(body)
        if not body.endswith((b"\n", b"\r")):
            dst.write(b"\r\n")
        dst.write(b"  0\r\nEOF\r\n")
    return fixed


# 외부참조(xref) 해결: run.py 가 현장 폴더들과 DWG→DXF 변환 함수를 넣어 준다.
XREF_DIRS = []          # xref 파일을 찾을 폴더(현장 폴더, 입력 파일의 폴더)
XREF_CONVERT = None     # convert_dwg(src, out_dir) -> dxf 경로
XREF_LOG = None
_XREF_CACHE = {}


def _norm_name(s):
    import os
    return re.sub(r"[^0-9A-Za-z가-힣]", "", os.path.splitext(os.path.basename(s))[0]).lower()


def _find_xref_file(xref_path, depth=3):
    """xref 경로('.\\X-REF\\X-PLAN-2F.dwg')의 파일을 현장 폴더 안에서 이름으로 찾는다(대소문자·기호 무시)."""
    import os
    want = _norm_name(xref_path.replace("\\", "/"))
    if not want:
        return None
    for ri, root in enumerate(XREF_DIRS):
        if not root or not os.path.isdir(root):
            continue
        # 첫 폴더(입력 폴더)는 3단계까지, 그 위 폴더는 2단계까지만(옆 폴더 X-REF 정도): 다른 현장의 같은 이름 파일을 집어오지 않게
        lim = depth if ri == 0 else 2
        root_n = os.path.normpath(root)
        base_depth = root_n.count(os.sep)
        for dp, dns, fns in os.walk(root_n):
            if os.path.normpath(dp).count(os.sep) - base_depth >= lim - 1:
                dns[:] = []
            for fn in fns:
                if fn.lower().endswith((".dwg", ".dxf")) and _norm_name(fn) == want:
                    return os.path.join(dp, fn)
    return None


def _xref_sheet(xref_path, out_dir):
    """xref 파일을 (한 번만) 변환해 Sheet 로 읽는다. 못 찾으면 None."""
    import os
    key = _norm_name(xref_path)
    if key in _XREF_CACHE:
        return _XREF_CACHE[key]
    src = _find_xref_file(xref_path)
    sh = None
    if src:
        try:
            import os as _os
            _os.makedirs(out_dir, exist_ok=True)
            dxf = src if src.lower().endswith(".dxf") else (XREF_CONVERT(src, out_dir) if XREF_CONVERT else None)
            if dxf:
                sh = load_dxf(dxf, _xref_depth=1)
                sh.xref_file = src
        except Exception as ex:
            if XREF_LOG:
                XREF_LOG(f"xref {os.path.basename(src)} 읽기 실패: {ex}")
            sh = None
    _XREF_CACHE[key] = sh
    return sh


def _arc_of(cx, cy, r, pts):
    """화면 좌표의 (시작점, 가운데점, 끝점) → arcs 한 줄."""
    return (cx, cy, r) + tuple(math.degrees(math.atan2(y - cy, x - cx)) % 360 for x, y in (pts[0], pts[2], pts[1]))


def _arc_record(e):
    ocs, c, r = e.ocs(), e.dxf.center, float(e.dxf.radius)
    a0, a1 = float(e.dxf.start_angle), float(e.dxf.end_angle)
    am = a0 + ((a1 - a0) % 360 or 360) / 2
    at = lambda a: ocs.to_wcs((c[0] + r * math.cos(math.radians(a)), c[1] + r * math.sin(math.radians(a)), c[2]))
    w, pts = ocs.to_wcs(c), [(q[0], -q[1]) for q in (at(a0), at(am), at(a1))]
    out = _arc_of(w[0], -w[1], r, pts)
    return out if r > 0 and all(map(math.isfinite, out)) else None


def _merge_xref(dst_texts, dst_segs, dst_rects, dst_dims, sh, ins, base, sx, sy, rot, circles=None, clip=None, arcs=None):
    """xref Sheet(화면좌표)를 INSERT 변환(삽입점·축척·회전)으로 옮겨 합친다."""
    c, s_ = math.cos(math.radians(rot or 0)), math.sin(math.radians(rot or 0))
    def tf(x, ys):
        # 화면좌표 → CAD(y 뒤집기) → 블록 기준점 빼고 축척·회전 → 삽입점 더하기 → 화면좌표
        y = -ys
        dx, dy = (x - base[0]) * sx, (y - base[1]) * sy
        X = ins[0] + dx * c - dy * s_
        Y = ins[1] + dx * s_ + dy * c
        return X, -Y
    if circles is not None and math.isclose(abs(sx), abs(sy)):
        for x, y, radius in getattr(sh, "circles", ()):
            cx, cy = tf(x, y)
            if not clip or _inside(clip, cx, cy):
                circles.append((cx, cy, radius * abs(sx)))
    if arcs is not None and math.isclose(abs(sx), abs(sy)):
        for x, y, radius, a0, a1, am in getattr(sh, "arcs", ()):
            cx, cy = tf(x, y)
            if clip and not _inside(clip, cx, cy):
                continue
            pts = [tf(x + radius * math.cos(math.radians(a)), y + radius * math.sin(math.radians(a))) for a in (a0, am, a1)]
            arcs.append(_arc_of(cx, cy, radius * abs(sx), pts))
    for t in sh.texts:
        pts = [tf(t.x0, t.y0), tf(t.x1, t.y0), tf(t.x1, t.y1), tf(t.x0, t.y1)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        nt = Text(min(xs), min(ys), max(xs), max(ys), t.text, t.angle, t.size * abs(sx))
        a = math.radians(getattr(t, "exact_angle", t.angle))
        nt.exact_angle = (math.degrees(math.atan2(sy * math.sin(a), sx * math.cos(a))) - rot) % 360
        nt.mirrored = getattr(t, "mirrored", False) != (sx * sy < 0)
        nt.exact_size = getattr(t, "exact_size", t.size) * math.hypot(sx * math.sin(a), sy * math.cos(a))
        nt.dimension = getattr(t, "dimension", False)
        nt.xref = True
        dst_texts.append(nt)
    # v69: 선은 수백만 개라 tf 를 부르지 않고 같은 식(계산 순서 그대로)을 펼쳐 쓴다
    ix, iy, bx, by = ins[0], ins[1], base[0], base[1]
    layer_of = None if _SEG_REC is None else (getattr(sh, "seg_layer_of", None) or {}).get
    add = dst_segs.append
    for sg in sh.segments:
        a0, b0, a1, b1 = sg
        dx, dy = (a0 - bx) * sx, (-b0 - by) * sy
        ex, ey = (a1 - bx) * sx, (-b1 - by) * sy
        q = (ix + dx * c - dy * s_, -(iy + dx * s_ + dy * c), ix + ex * c - ey * s_, -(iy + ex * s_ + ey * c))
        add(q)
        if layer_of is not None:
            L = layer_of(sg)
            if L is not None:
                _SEG_REC.setdefault(q, L)
    for r in getattr(sh, "rects", []):
        pts = [tf(r[0], r[1]), tf(r[2], r[1]), tf(r[2], r[3]), tf(r[0], r[3])]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        dst_rects.append((min(xs), min(ys), max(xs), max(ys)))
    for d in getattr(sh, "dims", []):
        if (rot or 0) % 180 != 0:
            continue                       # 회전된 xref 의 치수 방향은 바뀌므로 단순화: 건너뜀
        tx, ty = tf(d["tx"], d["ty"]); px, py = tf(d["px"], d["py"])
        if d["o"] == "h":
            sp = (tf(d["span"][0], 0)[0], tf(d["span"][1], 0)[0])
        else:
            sp = (tf(0, d["span"][0])[1], tf(0, d["span"][1])[1])
        dst_dims.append({"o": d["o"], "val": d["val"] * abs(sx), "span": (min(sp), max(sp)), "tx": tx, "ty": ty, "px": px, "py": py,
                         "disp": d.get("disp") if abs(abs(sx) - 1) < 1e-9 else None})      # v33: 축척을 바꿔 넣은 xref 의 보이는 숫자는 쓰지 않는다


def _merge_layered(src, ins, base, sx, sy, rot, xname):
    """xref Sheet 의 금속 옆길(layered, 참조 원본 화면좌표)을 삽입 변환으로 옮긴 **새 목록**. 원본(캐시)은 건드리지 않는다."""
    c, s_ = math.cos(math.radians(rot or 0)), math.sin(math.radians(rot or 0))

    def tf(x, ys):
        y = -ys
        dx, dy = (x - base[0]) * sx, (y - base[1]) * sy
        return ins[0] + dx * c - dy * s_, -(ins[1] + dx * s_ + dy * c)
    out = []
    for r in src:
        if r["k"] == "ins":
            X, Y = tf(r["cx"], r["cy"])
            out.append(dict(r, cx=X, cy=Y, w=r["w"] * abs(sx), h=r["h"] * abs(sy), sx=r["sx"] * sx, sy=r["sy"] * sy,
                            chain=(xname,) + tuple(r["chain"])))
        else:
            out.append(dict(r, pts=[tf(x, y) for x, y in r["pts"]], chain=(xname,) + tuple(r["chain"]),
                            sc=r.get("sc", 1.0) * math.sqrt(abs(sx * sy))))
    return out


def load_dxf(path, _xref_depth=0):
    """v31: 읽는 동안 선 레이어를 옆에서 기록(_SEG_REC)하고, 다 읽은 뒤 트렌치 글자가 있는 파일만 SEG_LAYERS 에 남긴다.
    xref 파일(안쪽 load_dxf)은 바깥 기록을 같이 쓰고, 그 Sheet 에 자기 선의 레이어(seg_layer_of)를 붙여 둔다(캐시 재사용 때 씀)."""
    global _SEG_REC
    own = _SEG_REC is None
    if own:
        _SEG_REC = {}
    try:
        sh = _load_dxf(path, _xref_depth)
        rec = _SEG_REC
        try:
            if _xref_depth > 0:
                sh.seg_layer_of = {q: rec.get(q) for q in sh.segments}
            elif any(SEG_LAYER_TXT.search(t.text or "") for t in sh.texts) or \
                    any(SEG_LAYER_NAME.search(L or "") for L in set(rec.values())):
                SEG_LAYERS[sh.source] = (sh.segments, [rec.get(q) for q in sh.segments])
        except Exception:
            pass
        try:
            # v67 (a11): 창 레이어 선만 따로 남긴다(takeoff/planwin67.keep). 스위치가 꺼져 있으면 WIN_KEEP 이 None
            if _xref_depth == 0 and WIN_KEEP is not None:
                WIN_KEEP(sh, rec)
        except Exception:
            pass
        try:                              # v68 P3: 창 레이어 선(takeoff/dupsize.keep)
            if _xref_depth == 0:
                from . import dupsize as _dup
                _dup.keep(sh, rec)
        except Exception:
            pass
        return sh
    finally:
        if own:
            _SEG_REC = None


def _xref_inserts(doc):
    """v69: 모형공간의 xref 삽입을 도면에서 미리 읽어 둔다(파일 하나만 보고 정해지는 값). 오류는 그 자리의 글로 남겨
    _load_dxf 가 예전과 같은 자리에서 다시 낸다."""
    out = []
    for e in doc.modelspace():
        if e.dxftype() != "INSERT":
            continue
        try:
            blk = doc.blocks.get(e.dxf.name)
            if blk is None or not blk.block.is_xref:
                continue
            x = {"name": e.dxf.name, "xp": blk.block.dxf.get("xref_path", "") or e.dxf.name}
        except Exception as ex:
            out.append({"name": getattr(e.dxf, "name", "?"), "err0": str(ex)})
            continue
        try:
            x["ins"] = (e.dxf.insert[0], e.dxf.insert[1])
            x["base"] = (blk.block.dxf.base_point[0], blk.block.dxf.base_point[1])
            m = len(CUR_CLIPS)
            x["poly"] = _clip_polygon(e)
            x["clips"] = CUR_CLIPS[m:]
            del CUR_CLIPS[m:]
            x["sx"], x["sy"], x["rot"] = e.dxf.xscale, e.dxf.yscale, e.dxf.rotation
        except Exception as ex:
            x["err1"] = str(ex)
        out.append(x)
    return out


def _read_raw(path):
    """v69 (가) 날것 읽기: 파일 하나의 내용만으로 정해지는 것. 전역에는 아무것도 남기지 않고 모두 돌려준다
    (readstore 가 보관했다가 다시 쓴다). xref 를 찾아 합치고 Sheet 를 만드는 것은 _load_dxf."""
    global _ML_REC, _INS_REC, _HATCH_REC, _SEG_REC
    import ezdxf
    from ezdxf import recover
    odd = []                             # 이상하게 읽힌 까닭. 하나라도 있으면 readstore 가 보관하지 않는다
    try:
        doc, _ = recover.readfile(path)
    except Exception:
        doc = ezdxf.readfile(path)
        odd.append("recover")
    texts, segs, rects, dims = [], [], [], []
    layered = []
    for k_ in SKIPPED:
        SKIPPED[k_] = 0
    LAY_SKIPPED["n"] = 0
    _BLOCK_EXT.clear()                  # 열쇠가 id(doc) 라 앞 파일 것이 남으면 안 된다
    c0, n0 = len(CUR_CLIPS), CLIPPED["n"]
    _ml_prev, _ML_REC = _ML_REC, {"items": [], "fail": 0}
    _hatch_prev, _HATCH_REC = _HATCH_REC, {"items": [], "fail": 0}
    _ins_prev, _INS_REC = _INS_REC, {"items": [], "fail": 0}
    real, _SEG_REC = _SEG_REC, _SegLog()
    log = _SEG_REC
    ok = False
    try:
        circles, arcs = [], []
        _walk(doc.modelspace(), texts, segs, 0, rects, dims, layered, circles=circles, arcs=arcs)
        ml, insr, hatch = _ML_REC, _INS_REC, _HATCH_REC
        ok = True
    finally:
        _HATCH_REC = _hatch_prev
        _ML_REC = _ml_prev
        _INS_REC = _ins_prev
        _SEG_REC = real
        if not ok:                       # 읽다 실패하면 예전처럼 그때까지의 선 레이어가 남는다
            _replay_segs(real, log.log)
    clips = CUR_CLIPS[c0:]
    del CUR_CLIPS[c0:]
    clipped, CLIPPED["n"] = CLIPPED["n"] - n0, n0
    raw = {"texts": texts, "segs": segs, "rects": rects, "dims": dims, "layered": layered, "circles": circles, "arcs": arcs,
           "ml": ml, "insr": insr, "hatch": hatch, "seg_log": log.log, "odd": odd,
           "skipped": SKIPPED.copy(), "lay_skip": LAY_SKIPPED["n"], "clips": clips, "clipped": clipped}
    raw["xrefs"] = _xref_inserts(doc)
    if any("err0" in x or "err1" in x for x in raw["xrefs"]):
        odd.append("xref")
    if log.failed:
        odd.append("seg")
    raw["screen"] = _screen_names(doc, odd)
    try:
        raw["rail_defs"] = sorted({b.name for b in doc.blocks if b.name and not b.name.startswith("*")
                                   and RAIL_BLOCK_RE.search(b.name) and not b.block.is_xref})
    except Exception:
        raw["rail_defs"] = []
        odd.append("rail_defs")
    return raw


def _load_dxf(path, _xref_depth=0):
    import os
    _tolerant_ezdxf()
    path = _ensure_eof(path)
    if _xref_depth == 0:
        del CUR_CLIPS[:]
    try:
        from . import readstore
        read = readstore.read
    except Exception:
        read = None
    raw = read(path, _read_raw) if read else _read_raw(path)
    texts, segs, rects, dims = raw["texts"], raw["segs"], raw["rects"], raw["dims"]
    if _xref_depth or not ATTDEF_TEXT:
        texts = [t for t in texts if not getattr(t, "attdef", False)]
    layered, circles, arcs = raw["layered"], raw["circles"], raw["arcs"]
    SKIPPED.update(raw["skipped"])
    LAY_SKIPPED["n"] = raw["lay_skip"]
    CLIPPED["n"] += raw["clipped"]
    CUR_CLIPS.extend(raw["clips"])
    _replay_segs(_SEG_REC, raw["seg_log"])
    ml, insr, hatch = raw["ml"], raw["insr"], raw["hatch"]
    ml_own = list(ml["items"])               # 금속 근거 옆길: 묶기 전 원목록(이 파일 자신의 것)
    lay_skip = LAY_SKIPPED["n"]
    skipped = SKIPPED.copy()  # 외부참조 파일을 열면 전역 집계가 다시 시작된다.
    xref_missing = []
    # 외부참조(xref): 블록 정의가 비어 있고 xref 경로가 있으면 현장 폴더에서 그 파일을 찾아 삽입 위치에 합친다
    xref_notes = []
    native_n_segs, native_rects = len(segs), list(rects)
    # v37 옆길: 외부참조로 합친 사각형·글자의 출처(외부참조 이름, 모형공간 삽입 순번). rects/texts 의 목록·순서는 그대로 두고 따로 적는다.
    rect_src = [None] * len(rects)
    seg_src = []          # v38 옆길: [(시작, 끝, 출처)] — 외부참조 삽입마다 segs 에 붙은 구간
    xref_ins_no = 0
    if _xref_depth == 0 and XREF_DIRS:
        for x in raw["xrefs"]:
            try:
                name = x["name"]
                if "err0" in x:
                    raise ValueError(x["err0"])
                xp = x["xp"]
                sh = _xref_sheet(xp, os.path.join(os.path.dirname(path), "_xref"))
                if sh is None:
                    xref_notes.append(f"xref '{name}' 파일을 찾지 못함 → 그 부분은 비어 있음")
                    xref_missing.append(name)
                    continue
                if "err1" in x:
                    raise ValueError(x["err1"])
                ins, base, poly = x["ins"], x["base"], x["poly"]
                CUR_CLIPS.extend(x["clips"])
                xsx, xsy, xrot = x["sx"] or 1.0, x["sy"] or 1.0, x["rot"] or 0.0
                xref_ins_no += 1
                n_t0_, n_r0_, n_s0_ = len(texts), len(rects), len(segs)
                gc_on = gc.isenabled()           # v69: 새 튜플 수백만 개를 만드는 동안 순환 참조 검사를 쉰다(결과와 무관)
                gc.disable()
                if poly:
                    # 잘라서(XCLIP) 넣은 xref: 보이는 범위만 합친다
                    t_, s_, r_, d_ = [], [], [], []
                    _merge_xref(t_, s_, r_, d_, sh, ins, base, xsx, xsy, xrot, circles, poly, arcs=arcs)
                    _apply_clip(poly, t_, s_, r_, d_)
                    texts += t_; segs += s_; rects += r_; dims += d_
                    CLIPPED["n"] += 1
                else:
                    _merge_xref(texts, segs, rects, dims, sh, ins, base, xsx, xsy, xrot, circles, arcs=arcs)
                if gc_on:
                    gc.enable()
                # v37 옆길: 이번 삽입으로 붙은 사각형·글자에 출처 표시 (도곽 보충에서 같은 양식인지 볼 때 씀)
                src_ = (name, xref_ins_no)
                if len(rect_src) == n_r0_:
                    rect_src += [src_] * (len(rects) - n_r0_)
                if len(segs) > n_s0_:
                    seg_src.append((n_s0_, len(segs), src_))
                for t_x in texts[n_t0_:]:
                    t_x.xref_src = src_
                # 금속 옆길: 캐시된 xref Sheet 의 layered 는 참조 원본 좌표 그대로 두고, 삽입마다 복사해서 옮긴다
                try:
                    if getattr(sh, "layered", None):
                        l_ = _merge_layered(sh.layered, ins, base, xsx, xsy, xrot, name)
                        if poly:
                            _clip_layered(poly, l_)
                        layered += l_
                except Exception:
                    lay_skip += 1
                # v34 방충망 옆길: xref 의 MULTILEADER 도 삽입마다 옮긴다 (잘라 넣었으면 보이는 범위만)
                try:
                    if getattr(sh, "mleaders", None):
                        m_ = _merge_ml(sh.mleaders, ins, base, xsx, xsy, xrot, name)
                        if poly:
                            m_ = [m for m in m_ if _inside(poly, m["x"], m["y"])]
                        ml["items"] += m_
                    ml["fail"] += getattr(sh, "mleader_fail", 0)
                    for nm_ in getattr(sh, "screen_layers", []):
                        ml.setdefault("x_layers", set()).add(f"{name}: {nm_}")
                    for nm_ in getattr(sh, "screen_blocks", []):
                        ml.setdefault("x_blocks", set()).add(f"{name}: {nm_}")
                except Exception:
                    ml["fail"] += 1
                # 금속 근거 옆길: xref 의 MULTILEADER 원목록과 난간 블록 삽입 자리도 삽입마다 옮긴다
                try:
                    if getattr(sh, "mleaders_all", None):
                        m_ = _merge_ml(sh.mleaders_all, ins, base, xsx, xsy, xrot, name)
                        if poly:
                            m_ = [m for m in m_ if _inside(poly, m["x"], m["y"])]
                        ml.setdefault("all_x", []).extend(m_)
                    if getattr(sh, "rail_inserts", None):
                        r_ = _merge_ml([dict(r, text=r["name"], ends=[]) for r in sh.rail_inserts], ins, base,
                                       xsx, xsy, xrot, name)
                        if poly:
                            r_ = [m for m in r_ if _inside(poly, m["x"], m["y"])]
                        insr["items"] += [{k: v for k, v in m.items() if k not in ("text", "ends")} for m in r_]
                    for nm_ in getattr(sh, "rail_block_defs", []):
                        insr.setdefault("x_defs", set()).add(f"{name}: {nm_}")
                except Exception:
                    insr["fail"] += 1
                # v64 빗금 옆길: xref 의 빗금 상자도 삽입마다 옮긴다
                try:
                    q_ = _merge_hatches(getattr(sh, "hatches_all", None) or [], ins, base, xsx, xsy, xrot)
                    hatch["items"] += [q for q in q_ if not poly or _inside(poly, (q[0] + q[2]) / 2, (q[1] + q[3]) / 2)]
                    hatch["fail"] += getattr(sh, "hatch_fail", 0)
                except Exception:
                    hatch["fail"] += 1
                xref_notes.append(f"xref '{name}' ← {os.path.basename(getattr(sh, 'xref_file', ''))} 합침")
            except Exception as ex:
                gc.enable()
                xref_notes.append(f"xref '{x.get('name', '?')}' 처리 실패: {ex}")
    if texts:
        x0 = min(t.x0 for t in texts); y0 = min(t.y0 for t in texts)
        x1 = max(t.x1 for t in texts); y1 = max(t.y1 for t in texts)
    else:
        x0 = y0 = 0; x1 = y1 = 1
    sh = Sheet(source=path, index=1, width=x1 - x0, height=y1 - y0, texts=texts, segments=segs)
    sh.bounds = (x0, y0, x1, y1)
    sh.circles = circles
    sh.arcs = arcs
    sh.rects = rects
    sh.dims = dims
    sh.native_n_segs = native_n_segs
    if _xref_depth == 0:
        HATCHES[path] = hatch                     # v64: 장(도곽)에는 sheet_hatches 로 일람표 장에만 붙인다
    else:
        sh.hatches_all, sh.hatch_fail = hatch["items"], hatch["fail"]
    if _xref_depth == 0:
        CLIP_INFO[path] = list(CUR_CLIPS)
        sh.clips = list(CUR_CLIPS)
        try:
            SIDE_TEXTS[path] = [t for t in texts if SIDE_TXT.search(t.text or "")]
        except Exception:
            SIDE_TEXTS[path] = []
    # v34 방충망 옆길: MULTILEADER 글(같은 글·같은 자리는 하나만)과 방충망·SCREEN 이름의 레이어·블록
    try:
        seen_, uniq_ = set(), []
        for m in ml["items"]:
            k_ = (m["text"], round(m["x"] * 2), round(m["y"] * 2))
            if k_ not in seen_:
                seen_.add(k_)
                uniq_.append(m)
        s_lay, s_blk = raw["screen"]
        sh.mleaders, sh.mleader_fail = uniq_, ml["fail"]
        sh.screen_layers, sh.screen_blocks = s_lay, s_blk
        if _xref_depth == 0:
            MLEADERS[path] = uniq_
            SCREEN_TEXTS[path] = [t for t in sh.texts if SCREEN_NAME_RE.search(t.text or "")]   # v68: 도곽 밖 주기(screen_note68)
            SCREEN_INFO[path] = {"ml_n": len(uniq_), "ml_fail": ml["fail"], "xref_missing": sorted(set(xref_missing)),
                                 "layers": s_lay + sorted(ml.get("x_layers", ())), "blocks": s_blk + sorted(ml.get("x_blocks", ()))}
    except Exception:
        if _xref_depth == 0:
            SCREEN_INFO[path] = {"ml_n": 0, "ml_fail": -1, "xref_missing": sorted(set(xref_missing)), "layers": [], "blocks": []}
    # 금속 근거 옆길(2026-11-30): MULTILEADER 원목록, 난간 이름 블록 삽입 자리, 난간 이름 블록 정의
    try:
        sh.mleaders_all = ml_own + list(ml.get("all_x", []))
        sh.rail_inserts = list(insr["items"])
        sh.rail_block_defs = raw["rail_defs"]
        if _xref_depth == 0:
            MLEADERS_ALL[path] = sh.mleaders_all
            RAIL_INSERTS[path] = sh.rail_inserts
            EVID_INFO[path] = {"rail_block_defs": sh.rail_block_defs + sorted(insr.get("x_defs", ())),
                               "ins_fail": insr["fail"], "ml_all_n": len(sh.mleaders_all)}
    except Exception:
        if _xref_depth == 0:
            EVID_INFO[path] = {"rail_block_defs": [], "ins_fail": -1, "ml_all_n": -1}
    sh.native_rects = native_rects
    sh.rect_src = rect_src if len(rect_src) == len(rects) else None      # 길이가 안 맞으면(합치다 실패) 출처 미확인
    sh.seg_src = seg_src
    sh.layered = layered
    sh.layered_skipped = lay_skip
    sh.warnings = []
    if any(skipped[k] for k in ("text", "dim", "insert")):
        sh.warnings.append(f"읽기 실패로 건너뜀: 글자 {skipped['text']}, 치수 {skipped['dim']}, 블록 {skipped['insert']}")
    if skipped["circle"]:
        sh.warnings.append(f"손상된 원 {skipped['circle']}개를 건너뜀 — 기호 테두리 확인 필요")
    sh.warnings += sorted(set(xref_notes))
    return sh
