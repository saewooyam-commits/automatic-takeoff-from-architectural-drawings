"""v69: ezdxf 1.4.5 의 느린 곳을 결과는 그대로 두고 바꿔 끼운다. 라이브러리 파일은 고치지 않는다.

install() 을 한 번 부르면 끼운다. ezdxf 판이 다르거나 원래 함수의 모양이 다르면 그 항목은 끼우지 않는다.
빠른 길은 '깨끗한 입력'만 처리하고, 조금이라도 다르면(수리·알림·오류가 나올 자리) 원래 함수를 처음부터 다시 돌린다.

1. 태그 읽기(recover.safe_tag_loader): 여덟 겹 생성기를 한 번의 반복으로 합침.
2. 가상 사본의 xdata·appdata: deepcopy 대신 목록만 새로 만든다(태그는 바꿀 수 없는 값).
3. LWPOLYLINE 점: 사본은 배열 복사, 점 넣기는 한 점씩 이어 붙이지 않고 한 번에, (x, y) 꺼내기는 한 번에.
4. XDATA 옮기기: 좌표·길이 코드가 하나도 없으면 값이 그대로라 건너뜀.
5. 파일을 읽는 동안만 쓰레기 수집 문턱을 올림(시간만 달라짐).
"""
import copy as _copy
import gc
import hashlib
import inspect
import io
from itertools import zip_longest

import numpy as np

VERSION = "1.4.5"
# 원래 함수 원문의 sha1 앞 12자리. 하나라도 다르면 그 묶음은 끼우지 않는다.
SHAPES = {
    "tags:safe_tag_loader": "07589014be07",
    "tags:bytes_loader": "5c05d66fff46",
    "tags:byte_tag_compiler": "0b788efb1bfe",
    "tags:_join_mtext_chunks": "646b4623ebbe",
    "tags:detect_encoding": "8c2d772e1223",
    "tags:_s": "135e798830e7",
    "tags:tag_reorder_layer": "66533257688d",
    "tags:fix_coordinate_order": "e1371a8010b0",
    "tags:filter_invalid_point_codes": "76ffa453f2be",
    "tags:filter_invalid_handles": "43aebbe38dd5",
    "tags:has_dxf_unicode": "642c27975906",
    "tags:has_mif_encoding": "bf76b82a479b",
    "tags:DXFTag.__init__": "29f764b4621a",
    "tags:DXFVertex.__init__": "d1f8c09afbfc",
    "copy:CopyStrategy.copy": "d238e638a87b",
    "copy:XData.__init__": "5ab61d632333",
    "copy:AppData.__init__": "84bd0372edc8",
    "lwpoints:LWPolyline.copy_data": "5184ab942b81",
    "lwpoints:LWPolyline.set_points": "b0a3128161cb",
    "lwpoints:LWPolyline.append_points": "c40adf9cfcc8",
    "lwpoints:compile_array": "4dd69044935c",
    "lwpoints:VertexArray.clear": "7e686cc743b6",
    "lwpoints:VertexArray.extend": "b3b1f7967fc5",
    "lwpoints:VertexArray.append": "7849027a6637",
    "lwpoints:LWPolyline.get_points": "153888821969",
    "lwpoints:format_point": "16c69e61f08c",
    "xtransform:XData.transform": "cc0ed51a07ae",
    "xtransform:transform_xdata_tags": "c2d6d9bdaeb4",
}
INSTALLED = []          # 끼운 묶음 이름
STATS = {"fast": 0, "fallback": 0}
_done = False

GC_THRESHOLD = 50000    # 0 이면 건드리지 않는다
GEO_CODES = frozenset((1011, 1012, 1013, 1041, 1042))


def _sha(f):
    return hashlib.sha1(inspect.getsource(f).replace("\r\n", "\n").encode("utf8")).hexdigest()[:12]


def _same(group, funcs):
    return all(_sha(f) == SHAPES.get(f"{group}:{f.__qualname__}") for f in funcs)


def _targets():
    from ezdxf import recover as rc
    from ezdxf.lldxf import repair, encoding, types
    from ezdxf.entities import copy as ec, xdata, appdata, lwpolyline
    from ezdxf.lldxf import packedtags
    return {
        "tags": [rc.safe_tag_loader, rc.bytes_loader, rc.byte_tag_compiler, rc._join_mtext_chunks, rc.detect_encoding,
                 rc._s if hasattr(rc, "_s") else repair._s, repair.tag_reorder_layer, repair.fix_coordinate_order,
                 repair.filter_invalid_point_codes, repair.filter_invalid_handles, encoding.has_dxf_unicode,
                 encoding.has_mif_encoding, types.DXFTag.__init__, types.DXFVertex.__init__],
        "copy": [ec.CopyStrategy.copy, xdata.XData.__init__, appdata.AppData.__init__],
        "lwpoints": [lwpolyline.LWPolyline.copy_data, lwpolyline.LWPolyline.set_points, lwpolyline.LWPolyline.append_points,
                     lwpolyline.compile_array, packedtags.VertexArray.clear, packedtags.VertexArray.extend,
                     packedtags.VertexArray.append, lwpolyline.LWPolyline.get_points, lwpolyline.format_point],
        "xtransform": [xdata.XData.transform, xdata.transform_xdata_tags],
    }


# ---- 1. 태그 읽기 ---------------------------------------------------------------------------------------------
class _Odd(Exception):
    """빠른 길이 다루지 않는 모양: 원래 함수로 다시 읽는다."""


def _make_loader(rc, repair):
    from ezdxf.lldxf.types import DXFTag, DXFVertex, DXFBinaryTag, POINT_CODES, BINARY_DATA, TYPE_TABLE
    from ezdxf.lldxf.encoding import has_dxf_unicode, decode_dxf_unicode, has_mif_encoding, decode_mif_to_unicode

    original = rc.safe_tag_loader
    original_bytes_loader = rc.bytes_loader
    POINTS = frozenset(POINT_CODES)
    STRAY = frozenset(repair.INVALID_CODES)
    BINARY = frozenset(BINARY_DATA)
    TYPES = dict(TYPE_TABLE)

    def fast(stream, encoding):
        out = []
        add = out.append
        types_get = TYPES.get
        # 점: 0 없음, 1 x 만 읽음, 2 x·y 읽음
        state = 0
        pcode = 0
        px = py = None
        handle_code = 5
        in_mtext = in_content = False
        chunks = []
        line_at = -1            # LINE 안: 다음에 올 수 있는 좌표 자리. -1 이면 LINE 밖
        eof = False

        def emit(code, value):
            """점이 아닌 태그 하나를 값 형으로 바꿔 넣는다(byte_tag_compiler 의 한 개짜리 길)."""
            if code in BINARY:
                add(DXFBinaryTag.from_string(code, value))      # ValueError → 원래 길
                return
            type_ = types_get(code, str)
            if type_ is str:
                if code == 0:
                    value = value.strip().upper()
                text = value.decode(encoding, errors="strict")  # 풀기 오류는 알림이 남으므로 원래 길
                if code and "\\" in text:
                    if has_dxf_unicode(text):
                        text = decode_dxf_unicode(text)
                    if has_mif_encoding(text):
                        text = decode_mif_to_unicode(text)
                add(DXFTag(code, text))
            else:
                add(DXFTag(code, type_(value)))                 # ValueError → 원래 길

        for raw_code, raw in zip_longest(stream, stream):
            code = int(raw_code)                                # ValueError → 원래 길
            if raw is None:
                break
            value = raw.rstrip(b"\r\n")
            if code == 0:
                if value == b"EOF":
                    eof = True
            elif code == 999:
                continue
            elif code < 0:
                raise _Odd

            # LINE 좌표 순서 (tag_reorder_layer 가 아무것도 옮기지 않는 경우만)
            if code == 0:
                line_at = 0 if value.decode("ascii", "ignore") == "LINE" else -1
            elif line_at >= 0 and code in (10, 20, 30, 11, 21, 31):
                if line_at == 0 and code == 10:
                    line_at = 1
                elif line_at == 1 and code == 20:
                    line_at = 2
                elif line_at == 2 and code == 30:
                    line_at = 3
                elif line_at in (2, 3) and code == 11:
                    line_at = 4
                elif line_at == 4 and code == 21:
                    line_at = 5
                elif line_at == 5 and code == 31:
                    line_at = 6
                else:
                    raise _Odd
            elif line_at in (1, 2, 3, 4, 5):
                # 좌표 사이에 다른 태그가 끼면 원래 함수는 좌표를 모아 옮긴다. 다 모였는지(2차원 끝)만 지나간다
                if line_at != 5:
                    raise _Odd
                line_at = 7

            # 점 묶기 (filter_invalid_point_codes + 컴파일러의 x, y, z)
            if state:
                if state == 1:
                    if code != pcode + 10:
                        raise _Odd
                    py = value
                    state = 2
                    continue
                state = 0
                if code == pcode + 20:
                    add(DXFVertex(pcode, (float(px), float(py), float(value))))
                    continue
                add(DXFVertex(pcode, (float(px), float(py))))
            if code in POINTS:
                pcode, px, state = code, value, 1
                continue
            if code in STRAY:
                raise _Odd

            # 손잡이 값 (filter_invalid_handles)
            if code == 0:
                handle_code = 105 if value.decode("ascii", "ignore") == "DIMSTYLE" else 5
            elif code == handle_code:
                int(value, 16)                                  # ValueError → 원래 길

            # MTEXT 조각 잇기 (_join_mtext_chunks)
            if code == 0 or code == 100 or code == 101 or code == 1001:
                if chunks:
                    emit(3, b"".join(chunks))
                    chunks.clear()
                if code == 0:
                    in_mtext = value.strip().upper() == b"MTEXT"
                in_content = in_mtext and code == 100 and value == b"AcDbMText"
                emit(code, value)
                if eof:
                    break
            elif in_content and code == 3:
                chunks.append(value)
                emit(3, b"")
            elif in_content and code == 1:
                chunks.append(value)
                emit(1, b"".join(chunks))
                chunks.clear()
            else:
                emit(code, value)
        # 끝이 덜 닫힌 파일은 원래 길
        if not eof or state or chunks:
            raise _Odd
        return out

    def safe_tag_loader(stream, loader=None, messages=None, errors="surrogateescape"):
        if loader is not None and loader is not original_bytes_loader:
            return original(stream, loader, messages=messages, errors=errors)
        try:
            start = stream.tell()
            if not stream.seekable():
                return original(stream, loader, messages=messages, errors=errors)
        except Exception:
            return original(stream, loader, messages=messages, errors=errors)
        was = gc.isenabled()
        if was:
            gc.disable()        # 여기서 만드는 것은 서로 물고 있지 않은 태그뿐이다
        try:
            encoding = rc.detect_encoding(original_bytes_loader(stream))
            stream.seek(start)
            tags = fast(stream, encoding)
        except Exception:
            STATS["fallback"] += 1
            stream.seek(start)
            return original(stream, loader, messages=messages, errors=errors)
        finally:
            if was:
                gc.enable()
        STATS["fast"] += 1
        return _drain(tags)

    def _drain(tags):
        yield from tags

    return safe_tag_loader


# ---- 2. 사본의 xdata·appdata ---------------------------------------------------------------------------------
def _make_deepcopy(XData, AppData, Tags):
    real = _copy.deepcopy

    def deepcopy(x, memo=None):
        if x is None:
            return None
        cls = x.__class__
        if (cls is XData or cls is AppData) and memo is None:
            try:
                if len(x.__dict__) == 1:
                    data = {}
                    for k, v in x.data.items():
                        if v.__class__ is not Tags:
                            return real(x)
                        data[k] = Tags(v)
                    new = cls.__new__(cls)
                    new.data = data
                    return new
            except Exception:
                pass
        return real(x, memo)

    return deepcopy


# ---- 3. LWPOLYLINE 점 ----------------------------------------------------------------------------------------
def _make_lw(lw):
    LWPolyline, Points = lw.LWPolyline, lw.LWPolylinePoints
    orig_copy, orig_set, orig_get = LWPolyline.copy_data, LWPolyline.set_points, LWPolyline.get_points
    default = lw.DEFAULT_FORMAT
    float64 = np.dtype(np.float64)

    def copy_data(self, entity, copy_strategy=lw.default_copy):
        try:
            src = self.lwpoints
            if src.__class__ is Points and src.values.__class__ is np.ndarray and isinstance(entity, LWPolyline):
                new = Points.__new__(Points)
                new.values = src.values.copy()
                entity.lwpoints = new
                return
        except Exception:
            pass
        orig_copy(self, entity, copy_strategy)

    def set_points(self, points, format=default):
        if format != "xyseb":
            return orig_set(self, points, format)
        points = list(points)
        try:
            if points and all(len(p) == 5 for p in points):
                values = np.array(points)
                if values.dtype == float64 and values.shape == (len(points), 5):
                    self.lwpoints.values = values
                    return
        except Exception:
            pass
        return orig_set(self, points, format)

    def get_points(self, format=default):
        # "xy" 만: 원래는 점마다 locals() 를 만들어 고른다. 값의 형(np.float64)은 같다
        if format == "xy":
            values = self.lwpoints.values
            if values.__class__ is np.ndarray and values.ndim == 2 and values.shape[1] == 5:
                return list(zip(values[:, 0], values[:, 1]))
        return orig_get(self, format)

    LWPolyline.copy_data, LWPolyline.set_points, LWPolyline.get_points = copy_data, set_points, get_points


# ---- 4. XDATA 옮기기 -----------------------------------------------------------------------------------------
def _make_xtransform(XData):
    orig = XData.transform

    def transform(self, m):
        try:
            for tags in self.data.values():
                for t in tags:
                    if t._code in GEO_CODES:
                        return orig(self, m)
        except Exception:
            return orig(self, m)

    XData.transform = transform


# ---- 5. 읽는 동안만 쓰레기 수집 문턱 올리기 -----------------------------------------------------------------
def _make_readfile(rc):
    orig = rc.readfile

    def readfile(*args, **kwargs):
        old = gc.get_threshold()
        if not 0 < old[0] < GC_THRESHOLD:
            return orig(*args, **kwargs)
        gc.set_threshold(GC_THRESHOLD, *old[1:])
        try:
            return orig(*args, **kwargs)
        finally:
            gc.set_threshold(*old)

    rc.readfile = readfile


def install():
    """한 번만 끼운다. 실패해도 조용히 원래 방식으로 둔다."""
    global _done
    if _done:
        return INSTALLED
    _done = True
    try:
        import ezdxf
        if ezdxf.__version__ != VERSION:
            return INSTALLED
        targets = _targets()
    except Exception:
        return INSTALLED
    for group, funcs in targets.items():
        try:
            if not _same(group, funcs):
                continue
            if group == "tags":
                from ezdxf import recover as rc
                from ezdxf.lldxf import repair
                rc.safe_tag_loader = _make_loader(rc, repair)
            elif group == "copy":
                from ezdxf.entities import copy as ec, xdata, appdata
                from ezdxf.lldxf.tags import Tags
                if ec.deepcopy is not _copy.deepcopy:
                    continue
                ec.deepcopy = _make_deepcopy(xdata.XData, appdata.AppData, Tags)
            elif group == "lwpoints":
                from ezdxf.entities import lwpolyline
                _make_lw(lwpolyline)
            elif group == "xtransform":
                from ezdxf.entities import xdata
                _make_xtransform(xdata.XData)
            INSTALLED.append(group)
        except Exception:
            pass
    try:
        if GC_THRESHOLD and INSTALLED:
            from ezdxf import recover as rc
            _make_readfile(rc)
            INSTALLED.append("gc")
    except Exception:
        pass
    return INSTALLED
