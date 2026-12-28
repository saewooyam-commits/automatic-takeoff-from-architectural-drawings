"""검토용 표시 도면(PDF) - 찾은 결과를 도면 위에 색으로 표시.

페이지 구성
  1) 일람표: 인식한 부호(초록 상자)와 치수를 읽은 입면 칸(파란 상자), 인식 결과 라벨
     (v63) 그림 칸의 빈 자리에 '유리 못 읽음'(빨강), 문짝 유리를 뺀 부호의 '문짝 N짝 …㎡ 제외 · 남은 유리 …㎡'와 문짝 자리(청록),
     유리를 못 정한 까닭(주황)을 적는다. (v64) 유리 행을 새로 읽은 창에는 '유리 24T 복층로이'(파랑), 보류한 창에는 읽은 종류와 짧은 까닭(빨강)
  2) 평면도: 센 부호마다 색 동그라미 + 부호 라벨 (층·배수 표시)
  3) 입면도: 창호도 모양이 일치한 위치(주황 상자) + 부호/점수
  4) (v27) 금속 확인 자리: 재료분리대·트렌치에서 사람이 볼 자리마다 빨간 동그라미 + 번호(엑셀 '금속_확인자리' 시트의 번호)
벡터 PDF라 확대해도 선명하다.
"""
import colorsys
import hashlib

import numpy as np
import pymupdf

from .dup_doors import is_void
from .pdffast import Buf, Direct, PutError

import time

PAGE_W = 1600.0
MIN_LINE_PT = 0.35        # 이보다 짧은 선(해치·무늬 조각)은 페이지에서 보이지 않으므로 그리지 않는다


PAGE_LIMIT_SEC = 40       # 한 장에 이보다 오래 걸리면 그 장만 건너뛴다
METAL_LIMIT_SEC = 120     # 금속 확인 자리 장: 기존 장을 다 그린 뒤 따로 이 시간 안에서 그린다 (기존 장 구성은 그대로)
LAST_METAL = {"total": 0, "drawn": 0, "missing": []}      # 금속 자리 표시 결과 (run.py 가 확인사항에 남긴다)
MAX_SEGS_PAGE = 120000    # 한 장에 그리는 선 수 상한 (넘으면 짧은 선부터 뺀다)
NOTE_FS = 7.0             # v63: 일람표 칸에 적는 글 크기
NOTE_CELL = 3.0           # v63: 빈 자리를 찾는 격자 한 칸(pt)
C_UNREAD, C_DOOR, C_WHY = (0.80, 0.0, 0.20), (0.0, 0.42, 0.50), (0.82, 0.18, 0.02)
C_ROW = (0.05, 0.22, 0.62)        # v64: 유리 행을 새로 읽어 넣은 창의 유리 종류
LAST_NOTES = {"missing": []}      # v63: 일람표에 글을 못 적은 부호


class ReviewTimeout(Exception):
    pass


class PageTimeout(Exception):
    pass


_OPEN = [None]  # (v69) write_review 안에서만 목록: 내용을 아직 안 넣은 쪽. 쪽 하나를 다 그리면 _flush
_DEADLINE = [None]
_PAGE_DEADLINE = [None]


def _check():
    now = time.time()
    if _DEADLINE[0] is not None and now > _DEADLINE[0]:
        raise ReviewTimeout()
    if _PAGE_DEADLINE[0] is not None and now > _PAGE_DEADLINE[0]:
        raise PageTimeout()


def _flush():
    while _OPEN[0]:
        _OPEN[0].pop(0).flush()


def _drop():
    """지우는 쪽의 내용은 버린다"""
    if _OPEN[0]:
        _OPEN[0].clear()


def _qty(q):
    """수량 글: 1.0 → 1, 모르면 ?"""
    return "?" if q is None else (f"{q:g}" if isinstance(q, (int, float)) else str(q))


def _wrap(text, n):
    """한 줄 n 자로 나눈다. 되도록 띄어쓰기에서 끊고, 이어지는 줄은 두 칸 들여 쓴다."""
    out, t, lead = [], text, ""
    while len(lead) + len(t) > n:
        k = n - len(lead)
        cut = t.rfind(" ", k // 2, k + 1)
        cut = cut if cut > 0 else k
        out.append(lead + t[:cut].rstrip())
        t, lead = t[cut:].lstrip(), "  "
    return out + [lead + t]


def _color(code):
    h = int(hashlib.md5(code.encode()).hexdigest()[:6], 16) / 0xFFFFFF
    return colorsys.hsv_to_rgb(h, 0.85, 0.85)


class _Page:
    def __init__(self, doc, bounds, title):
        x0, y0, x1, y1 = bounds
        self.x0, self.y0 = x0, y0
        self.s = PAGE_W / max(x1 - x0, 1e-9)
        h = (y1 - y0) * self.s
        self.page = doc.new_page(width=PAGE_W, height=h + 40)
        self.off = 40
        self.marks, self.keep = [], []          # v63: 이 장에 적은 라벨 자리(pt) / 글로 가리지 않을 자리(도면 좌표)
        self.grid = None
        if _OPEN[0] is None:
            self.buf = Direct(self.page)
        else:
            self.buf = Buf(self.page)
            _OPEN[0].append(self.buf)
        self.buf.insert_text((12, 26), title, fontname="korea", fontsize=16, color=(0, 0, 0))

    def P(self, x, y):
        return pymupdf.Point((x - self.x0) * self.s, (y - self.y0) * self.s + self.off)

    def R(self, x0, y0, x1, y1):
        return pymupdf.Rect(self.P(x0, y0), self.P(x1, y1))

    def drawing(self, sheet, text=True):
        sh = self.page.new_shape()
        lim = (MIN_LINE_PT / self.s) if len(sheet.segments) > 20000 else 0
        if len(sheet.segments) > MAX_SEGS_PAGE:
            ls = sorted((max(abs(c - a), abs(d - b)) for a, b, c, d in sheet.segments), reverse=True)
            lim = max(lim, ls[MAX_SEGS_PAGE])
        n = 0
        for a, b, c, d in sheet.segments:
            if lim and abs(c - a) < lim and abs(d - b) < lim:
                continue
            sh.draw_line(self.P(a, b), self.P(c, d))
            n += 1
            if n % 5000 == 0:
                _check()
                sh.finish(color=(0.6, 0.6, 0.6), width=0.25)      # 큰 도면은 나눠서 넘긴다(한 덩어리가 너무 커지면 매우 느려짐)
                self.buf.commit(sh)
                sh = self.page.new_shape()
        sh.finish(color=(0.6, 0.6, 0.6), width=0.25)
        self.buf.commit(sh)
        _check()
        if not text:
            return
        hs = sorted(min(t.y1 - t.y0, t.x1 - t.x0) for t in sheet.texts)
        med = hs[len(hs) // 2] if hs else 1
        for i_, t in enumerate(sheet.texts):
            if i_ % 2000 == 1999:
                _check()
            h = min(t.y1 - t.y0, t.x1 - t.x0)
            if h > med * 4:            # 크기 계산이 이상한 글자(블록 배율 등)는 생략
                continue
            fs = max(h * self.s * 0.85, 1.5)
            if fs < 2.2:
                continue
            try:
                if t.angle == 0:
                    self.buf.insert_text(self.P(t.x0, t.y1), t.text, fontname="korea", fontsize=fs, color=(0.2, 0.2, 0.55))
                else:
                    self.buf.insert_text(self.P(t.x1 if t.angle == 270 else t.x0, t.y1 if t.angle == 270 else t.y0),
                                          t.text, fontname="korea", fontsize=fs, color=(0.2, 0.2, 0.55),
                                          rotate=90 if t.angle == 270 else 270)
            except PutError:
                raise
            except Exception:
                pass

    def box(self, rect, color, label=None, width=1.6, fill_opacity=0.08, fs=9):
        r = self.R(*rect)
        sh = self.page.new_shape()
        sh.draw_rect(r)
        sh.finish(color=color, fill=color, fill_opacity=fill_opacity, width=width)
        self.buf.commit(sh)
        if label:
            self._label(r.tl + (0, -2), label, color, fs)

    def circle(self, x, y, rad_pt, color, label=None, fs=9):
        c = self.P(x, y)
        sh = self.page.new_shape()
        sh.draw_circle(c, rad_pt)
        sh.finish(color=color, width=1.8, fill=color, fill_opacity=0.15)
        self.buf.commit(sh)
        if label:
            self._label(c + (rad_pt + 1, -rad_pt), label, color, fs)

    def _label(self, pt, text, color, fs):
        w = pymupdf.get_text_length(text, fontname="helv", fontsize=fs) * 1.25 + 4
        r = pymupdf.Rect(pt.x, pt.y - fs - 2, pt.x + w, pt.y + 1)
        sh = self.page.new_shape()
        sh.draw_rect(r)
        sh.finish(color=None, fill=(1, 1, 1), fill_opacity=0.85)
        self.buf.commit(sh)
        self.buf.insert_text((pt.x + 2, pt.y - 1), text, fontname="korea", fontsize=fs, color=color)
        self.marks.append(pymupdf.Rect(r.x0, r.y0, max(r.x1, pt.x + 2 + len(text) * fs), r.y1))

    # ---- v63: 그림 칸의 빈 자리에 여러 줄 글
    def _fill(self, r, w):
        c = NOTE_CELL
        a, b = max(int(r.y0 / c), 0), max(int(r.x0 / c), 0)
        g = self.grid[a:int(r.y1 / c) + 1, b:int(r.x1 / c) + 1]
        np.maximum(g, w, out=g)

    def _ink(self, sheet):
        """선(1)·글자(12)·라벨(6)이 지나는 칸을 표시한 격자. 한 장에 한 번만 만든다."""
        c = NOTE_CELL
        self.grid = np.zeros((int(self.page.rect.height / c) + 2, int(PAGE_W / c) + 2), np.float32)
        if len(sheet.segments):
            g = np.asarray([tuple(t)[:4] for t in sheet.segments], float)
            g = (g - (self.x0, self.y0, self.x0, self.y0)) * self.s / c + (0, self.off / c, 0, self.off / c)
            n = np.clip(np.ceil(np.maximum(abs(g[:, 2] - g[:, 0]), abs(g[:, 3] - g[:, 1]))), 1, 2000).astype(int) + 1
            k = np.repeat(np.arange(len(g)), n)
            t = (np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n)) / (n[k] - 1)
            X, Y = (g[k, 0] + (g[k, 2] - g[k, 0]) * t).astype(int), (g[k, 1] + (g[k, 3] - g[k, 1]) * t).astype(int)
            ok = (X >= 0) & (Y >= 0) & (X < self.grid.shape[1]) & (Y < self.grid.shape[0])
            self.grid[Y[ok], X[ok]] = 1
        for t in sheet.texts:
            r = self.R(t.x0, t.y0, t.x1, t.y1)
            if t.angle == 0:          # 글꼴이 글자마다 전각이라 실제로는 더 넓게 그려진다
                r.x1, r.y1 = max(r.x1, r.x0 + len(t.text) * r.height * 0.85), r.y1 + r.height * 0.2
            elif t.angle == 270:      # 세로 글: drawing 이 아래에서 위로 적는다. 글자 받침이 옆으로 조금 나온다
                r.y0, r.x1 = min(r.y0, r.y1 - len(t.text) * r.width * 0.85), r.x1 + r.width * 0.3
            else:
                r.y1, r.x0 = max(r.y1, r.y0 + len(t.text) * r.width * 0.85), r.x0 - r.width * 0.3
            self._fill(r, 12)         # 치수·표의 글은 선보다 훨씬 피한다(Q현장 SSD-8 의 세로 치수 1500 을 반쯤 덮던 것)
        for b in self.keep:
            self._fill(self.R(*b), 3)
        for r in self.marks:
            self._fill(r, 6)

    def note_block(self, sheet, region, lines, near):
        """region(도면 좌표) 안에서 선·글자를 가장 덜 가리는 자리에 글 [(글, 색)] 을 적는다. near = 부호 자리(도면 좌표)."""
        if self.grid is None:
            self._ink(sheet)
        c, page = NOTE_CELL, self.page.rect
        A, at = self.R(*region) & page, self.P(*near)
        best = None
        for fs in (NOTE_FS, NOTE_FS - 1.5, NOTE_FS - 2.5):
            full = max(len(t) for t, _ in lines)
            for part in (1.0, 0.6, 0.35):
                n = max(int(min(full * part + 1, (max(A.width, 100) - 6) / fs)), 12)
                rows = [(x, col) for t, col in lines for x in _wrap(t, n)]
                w, h = max(len(x) for x, _ in rows) * fs + 6, len(rows) * fs * 1.25 + 4
                # 칸이 글보다 작으면(표의 한 줄 등) 그만큼 둘레로 넓혀 찾는다
                dx, dy = max(w - A.width, 0), max(h - A.height, 0) * 1.5
                a = pymupdf.Rect(A.x0 - (dx and dx + 4), A.y0 - dy, A.x1 + (dx and dx + 4), A.y1 + dy) & page
                x0, y0 = int(a.x0 / c) + 1, int(a.y0 / c) + 1
                g = self.grid[y0:int(a.y1 / c), x0:int(a.x1 / c)]
                gw, gh = int(np.ceil(w / c)) + 1, int(np.ceil(h / c)) + 1
                if g.shape[0] < gh or g.shape[1] < gw:
                    continue
                S = np.zeros((g.shape[0] + 1, g.shape[1] + 1))
                S[1:, 1:] = g.cumsum(0).cumsum(1)
                cost = S[gh:, gw:] - S[:-gh, gw:] - S[gh:, :-gw] + S[:-gh, :-gw]
                yy, xx = np.ogrid[:cost.shape[0], :cost.shape[1]]
                cost = cost + 0.05 * (abs(yy + y0 - at.y / c) + abs(xx + x0 - at.x / c)) + 6 * (NOTE_FS - fs) + len(rows)
                k = np.unravel_index(int(cost.argmin()), cost.shape)
                if best is None or cost[k] < best[0]:
                    best = (cost[k], (k[1] + x0) * c, (k[0] + y0) * c, w, h, rows, fs)
        if best is None:              # 넣을 자리가 없을 만큼 좁은 장: 부호 바로 아래에
            fs = NOTE_FS - 1.5
            rows = [(x, col) for t, col in lines for x in _wrap(t, 30)]
            best = (0, min(at.x, page.x1 - 60), at.y, max(len(x) for x, _ in rows) * fs + 6, len(rows) * fs * 1.25 + 4, rows, fs)
        _, x, y, w, h, rows, fs = best
        r = pymupdf.Rect(x, y, x + w, y + h)
        sh = self.page.new_shape()
        sh.draw_rect(r)
        sh.finish(color=rows[0][1], width=0.5, fill=(1, 1, 1), fill_opacity=0.9)
        self.buf.commit(sh)
        for i, (t, col) in enumerate(rows):
            self.buf.insert_text((x + 3, y + 1 + fs * (1 + 1.25 * i)), t, fontname="korea", fontsize=fs, color=col)
        self._fill(r, 20)
        return r


def write_review(path, items, plan_counts, final=None, title="", time_limit=300):
    """검토도면 PDF. (v69) 모아 쓰기가 실패하면(라이브러리가 바뀐 경우 등) 앞 버전처럼 하나씩 넣어 처음부터 다시 만든다.
    다시 만드는 것은 PutError 일 때만: 저장 실패 같은 다른 오류는 앞 버전처럼 바로 올린다."""
    items = list(items)                   # 두 번 읽을 수 있게
    metal = dict(LAST_METAL)
    try:
        return _write_review(True, path, items, plan_counts, final, title, time_limit)
    except PutError:
        pass                              # except 를 나간 뒤에 다시 만든다(안에서 하면 첫 시도의 문서가 메모리에 남는다)
    LAST_METAL.clear()
    LAST_METAL.update(metal)              # 첫 시도의 기록(오류 글 등)은 버린다
    return _write_review(False, path, items, plan_counts, final, title, time_limit)


def _write_review(fast, path, items, plan_counts, final, title, time_limit):
    """검토도면 PDF. 순서: 일람표 → 계단 단면 → 평면도(부호 많은 장부터) → 입면도.
    한 장이 PAGE_LIMIT_SEC 를 넘으면 그 장만, 전체가 time_limit(초)을 넘으면 남은 장을 건너뛴다.
    반환: (path 또는 None, 메모) — 메모가 비어 있으면 전부 그린 것."""
    doc = pymupdf.open()
    LAST_NOTES["missing"] = []
    t_end = (time.time() + time_limit) if time_limit else None
    tasks = _page_tasks(doc, items, plan_counts, final or {}, title)
    done, slow, left = 0, [], []
    _OPEN[0] = [] if fast else None
    try:
        for k, (label, fn) in enumerate(tasks):
            if t_end is not None and time.time() > t_end:
                left = [lb for lb, _ in tasks[k:]]
                break
            n0 = doc.page_count
            _DEADLINE[0] = t_end
            _PAGE_DEADLINE[0] = time.time() + PAGE_LIMIT_SEC
            try:
                fn()
                _flush()
                done += 1
            except PageTimeout:
                _drop()
                while doc.page_count > n0:
                    doc.delete_page(doc.page_count - 1)
                slow.append(label)
            except ReviewTimeout:
                _drop()
                while doc.page_count > n0:
                    doc.delete_page(doc.page_count - 1)
                left = [lb for lb, _ in tasks[k:]]
                break
    finally:
        _DEADLINE[0] = None
        _PAGE_DEADLINE[0] = None
        _OPEN[0] = None
    notes = []
    if slow:
        notes.append(f"선이 너무 많아 건너뛴 장 {len(slow)}개({', '.join(slow[:6])}{' …' if len(slow) > 6 else ''})")
    if left:
        notes.append(f"{time_limit // 60}분 제한으로 못 넣은 장 {len(left)}개({', '.join(left[:6])}{' …' if len(left) > 6 else ''})")
    if LAST_NOTES["missing"]:
        notes.append(f"유리·문짝 글을 못 적은 부호 {len(LAST_NOTES['missing'])}개({', '.join(LAST_NOTES['missing'])})")
    note = (f"검토도면 PDF: {len(tasks)}장 중 {done}장 넣음 — " + "; ".join(notes)) if notes else ""
    # 4) 금속 확인 자리 (v27): 기존 장과 따로, METAL_LIMIT_SEC 안에서
    _OPEN[0] = [] if fast else None
    try:
        _metal_pages(doc, getattr(plan_counts, "metal_spots", None) or [], title)
    except PutError:
        raise
    except Exception as ex:
        LAST_METAL["error"] = str(ex)
    finally:
        _OPEN[0] = None
    if doc.page_count == 0:
        return None, note or "검토도면에 넣을 도면이 없음"
    if left:
        doc.save(path)                                    # 시간 초과 때는 압축·정리 없이 바로 저장
    else:
        doc.save(path, garbage=3, deflate=True)
    return path, note


def _metal_pages(doc, spots, title=""):
    """금속 확인 자리를 도곽별 한 장씩: 도곽을 그리고 자리마다 동그라미 + 번호 + 짧은 글."""
    LAST_METAL.update(total=len(spots), drawn=0, missing=[])
    if not spots:
        return
    by = {}
    for n, sp in enumerate(spots, 1):
        f = sp.get("_frame")
        if f is None or getattr(f, "bounds", None) is None:
            LAST_METAL["missing"].append(n)
            continue
        by.setdefault(id(f), (f, []))[1].append((n, sp))
    t_end = time.time() + METAL_LIMIT_SEC
    pages = sorted(by.values(), key=lambda v: v[1][0][0])
    for k, (f, lst) in enumerate(pages):
        if time.time() > t_end:
            for _, l2 in pages[k:]:
                LAST_METAL["missing"] += [n for n, _ in l2]
            break
        n0 = doc.page_count
        _DEADLINE[0] = t_end
        _PAGE_DEADLINE[0] = time.time() + PAGE_LIMIT_SEC
        ok = False
        try:
            ns_ = [n for n, _ in lst]
            nums = (f"{ns_[0]}~{ns_[-1]}" if ns_ == list(range(ns_[0], ns_[-1] + 1)) and len(ns_) > 1 else ", ".join(str(n) for n in ns_[:12]) + (" …" if len(ns_) > 12 else ""))
            pg = _Page(doc, f.bounds, f"[금속 확인 자리 {nums}] {title} - {f.title or '(제목 없음)'} (도곽 {f.index}{' ' + f.file if getattr(f, 'file', '') else ''}) - {len(lst)}곳")
            pg.drawing(f)
            W = max(f.bounds[2] - f.bounds[0], 1e-9)
            for n, sp in lst:
                x, y = sp["_x"], sp["_y"]
                path = sp.get("_path")
                if path and len(path) >= 2:
                    sh = pg.page.new_shape()
                    sh.draw_polyline([pg.P(a[0], a[1]) for a in path])
                    sh.finish(color=(0.95, 0.1, 0.1), width=1.0)
                    pg.buf.commit(sh)
                col = (0.85, 0.0, 0.0) if "못" in sp.get("판정", "") or "확신" in sp.get("판정", "") else (0.85, 0.2, 0.0)
                pg.circle(x, y, max(8.0, 600.0 / W * 1600.0 * 0.5), col, f"{n} {sp.get('_label', '')}", fs=9)
            ok = True
        except (PageTimeout, ReviewTimeout):
            _drop()
            while doc.page_count > n0:
                doc.delete_page(doc.page_count - 1)
            LAST_METAL["missing"] += [n for n, _ in lst]
        finally:
            _DEADLINE[0] = None
            _PAGE_DEADLINE[0] = None
            _flush()      # 중간에 오류가 나도 그때까지 그린 것은 남는다(앞 버전과 같게)
        if ok:
            LAST_METAL["drawn"] += len(lst)      # 쪽에 실제로 넣은 뒤에 센다


def _range_labels(items, final):
    """v67 (x_m): 번호 범위 줄에서 편 문들은 같은 자리를 물려받아 글이 겹친다 → 줄마다 글 하나.
    → {id(문): (글, 색) 또는 None(그 줄의 글은 다른 문이 찍음)}. 색은 그 줄의 문 가운데 가장 확인이 필요한 것."""
    groups = {}
    for it in items:
        if getattr(it, "door_range", "") and getattr(it, "tag_box", None):
            groups.setdefault((it.door_range, tuple(it.tag_box)), []).append(it)
    out = {}
    for got in groups.values():
        level, runs = 0, []                 # runs: [[수량 글, 첫 부호, 끝 부호, 끝 번호]]
        for it in sorted(got, key=lambda i: (str(i.number), i.code)):
            q = final.get(it.code, (it.qty,))[0]
            say = _qty(q)
            if q is None and is_void(it) and it.code in final:
                say = final[it.code][1]
            level = max(level, 2 if q is None else 1 if any("확인" in n for n in it.notes) else 0)
            num = int(it.number) if str(it.number).isdigit() else None
            last = runs[-1] if runs else None
            if last and last[0] == say and num is not None and last[3] is not None and num == last[3] + 1 and "(" not in it.code:
                last[2], last[3] = it.code, num
            else:
                runs.append([say, it.code, it.code, None if "(" in it.code else num])
        by_qty = {}
        for say, a, b, _n in runs:
            by_qty.setdefault(say, []).append(a if a == b else f"{a}~{b}")
        head = got[0]
        each = "각 " if len(got) > 1 else ""
        text = f" {head.width or '?'}x{head.height or '?'}  " + " / ".join(
            f"{', '.join(v)}  {each}수량 {k}" for k, v in by_qty.items())
        first = ", ".join(next(iter(by_qty.values()))) if len(by_qty) == 1 else ""
        text = f"{first} {head.width or '?'}x{head.height or '?'}  {each}수량 {next(iter(by_qty))}" if first else text.strip()
        out.update({id(it): None for it in got})
        out[id(head)] = (text, [(0.0, 0.6, 0.2), (0.95, 0.45, 0.0), (0.85, 0.0, 0.0)][level])
    return out


def _page_tasks(doc, items, plan_counts, final, title=""):
    """그릴 장 목록 [(이름, 그리는 함수)] — 중요한 순서대로"""
    by_frame = {}
    for it in items:
        sh = getattr(it, "region_sheet", None)
        if sh is not None:
            by_frame.setdefault(id(sh), (sh, []))[1].append(it)
    tasks = []

    def show_candidates(pg, f):
        for code, x, y, h, why in getattr(f, "tag_candidates", []):
            pg.circle(x, y, max(h * pg.s * 2, 7), (0.95, 0.35, 0), f"? {code} 후보 · 미합산 ({why})", fs=8)

    # 1) 일람표
    def sched(sh):
        pg = _Page(doc, sh.bounds, f"[일람표 인식] {title} - {sh.title} (도곽 {sh.index}{' ' + sh.file if getattr(sh, 'file', '') else ''})")
        pg.drawing(sh)
        specs = {}
        grouped = _range_labels(by_frame.get(id(sh), (None, []))[1], final)
        blocks = {}           # v63: 그림 칸 → 그 칸에 적을 글(같은 글은 부호를 묶어 한 번)
        boxes = set()
        glass_items = [it for it in by_frame.get(id(sh), (None, []))[1] if getattr(it, "glass_review", None)]
        for it in by_frame.get(id(sh), (None, []))[1]:
            ev = getattr(it, "glass_review", None)
            region = ev.region if ev else getattr(it, "region", None)
            # v58 (계획 7 G): 같은 그림 범위 상자의 중복 제거는 glass_review 가 붙은 부호(공통 그림)에만
            if region and (not ev or tuple(region) not in boxes):
                pg.box(region, (0.1, 0.35, 0.9), None, width=1.0, fill_opacity=0.04)
                if ev:
                    boxes.add(tuple(region))
            say = []
            if getattr(it, "review_glass", ""):
                say.append((it.review_glass, C_UNREAD))
            if getattr(it, "review_hold", ""):
                say.append((it.review_hold, C_UNREAD))
            if getattr(it, "review_row", ""):
                say.append((it.review_row, C_ROW))
            if getattr(it, "review_door", None):
                say.append((it.review_door[0], C_DOOR))
            if ev and getattr(ev, "status", "") and ev.status not in ("문짝 제외", "고정창"):
                specs.setdefault(ev.box, []).append((it.code, ev))
                say.append((f"{ev.status} · {ev.note}", C_WHY))
            spot = region or getattr(it, "tag_box", None)
            if say and spot:
                b = blocks.setdefault(tuple(spot), ((getattr(it, "tag_box", None) or spot)[:2], {}))[1]
                for k in say:
                    b.setdefault(k, []).append(it.code)
            if id(it) in grouped:
                if grouped[id(it)]:
                    lab, col = grouped[id(it)]
                    pg.box(it.tag_box, col, lab, width=1.6, fill_opacity=0.15, fs=10)
            elif getattr(it, "tag_box", None):
                q = final.get(it.code, (it.qty,))[0]
                lab = f"{it.code}  {it.width or '?'}x{it.height or '?'}  수량 {_qty(q)}"
                if q is None and is_void(it) and it.code in final:        # v65 나: 비운 문 번호 줄(글은 dup_doors 가 넘긴 표시용 수량)
                    lab = f"{it.code}  {it.width or '?'}x{it.height or '?'}  {final[it.code][1]}"
                if ev:
                    # 범위 머리의 이웃 부호와 옆 표의 다른 행을 덮지 않도록 글자 폭을 제한.
                    x, y = it.tag_box[:2]
                    ends = [u.tag_box[0] for u in glass_items if u.tag_box[0] > x and abs(u.tag_box[1]-y)<10]
                    limit = min(ends+[ev.region[2]]) - x
                    if limit * pg.s < 100:
                        lab = f"{it.code} ×{_qty(q)}"
                    pg.box(it.tag_box, (0, 0.45, 0.16), lab, width=0.8, fill_opacity=0.05,
                           fs=min(6, max(3,(limit*pg.s-5)/len(lab))))
                else:
                    pg.box(it.tag_box, (0.0, 0.6, 0.2), lab, width=1.6, fill_opacity=0.15, fs=10)
        # v59 (나): 창틀 없는 구간(X표)으로 뺀 구간(보라)과 빼지 않은 충돌 구간(주황)
        for it in by_frame.get(id(sh), (None, []))[1]:
            fl = getattr(it, "frameless", None)
            if not fl:
                continue
            excl = fl["excluded"] if (getattr(it, "pieces", None) or {}).get("frameless") else []
            for k, e in enumerate(sorted(excl)):
                lab = (f"{it.code} " if k == 0 else "") + f"창틀 없음 {int(round(e[4])):,} 뺌"
                pg.box((e[0], e[1], e[2], e[3]), (0.55, 0.1, 0.75), lab,
                       width=1.4, fill_opacity=0.10, fs=min(6, max(3, (e[2] - e[0]) * pg.s / max(len(lab), 1))))
            for box, v, why in fl.get("conflict", []):
                # v60 (나)12: 실제 보류 사유(재료 글·부호·지시선·같은 줄 판독 문제)를 적는다
                lab = f"{it.code} X표 {int(round(v)):,} 포함 · {why.split(': ', 1)[-1][:80]}, 확인"
                pg.box(box, (0.95, 0.45, 0.0), lab, width=1.4, fill_opacity=0.10,
                       fs=min(6, max(3, (box[2] - box[0]) * pg.s * 2 / max(len(lab), 1))))
        for box in specs:
            pg.box(box, C_WHY, None, width=1.1, fill_opacity=0.04)
        # v63 ③4: 문짝 유리를 뺀 문짝 자리(그림에서 자리를 읽은 부호만, 여러 부호가 같은 그림이면 한 번만)
        seen = set()
        for it in by_frame.get(id(sh), (None, []))[1]:
            for b in (getattr(it, "review_door", None) or ("", []))[1]:
                k = tuple(round(v) for v in b)
                if k not in seen:
                    seen.add(k)
                    pg.keep.append(b)
                    pg.box(b, C_DOOR, None, width=1.2, fill_opacity=0.08)
        # v63 ③1·4: 그림 칸의 빈 자리에 글. 까닭은 자르지 않고 줄을 나눈다
        for spot, (near, b) in blocks.items():
            for col in (C_UNREAD, C_ROW, C_DOOR, C_WHY):          # 종류마다 따로 적어 좁은 칸에서도 그림을 덜 가린다
                part = [(t, cs) for (t, c_), cs in b.items() if c_ == col]
                if not part:
                    continue
                _check()
                try:
                    pg.note_block(sh, spot, [(f"{', '.join(cs)} · {t}", col) for t, cs in part], near)
                except (PageTimeout, ReviewTimeout, PutError):
                    raise
                except Exception:         # 글 하나 때문에 검토도면이 멈추지 않게. 빠진 부호는 메모로 알린다
                    LAST_NOTES["missing"] += [c for _, cs in part for c in cs]
        show_candidates(pg, sh)
    for sh in getattr(plan_counts, "sched_frames", []):
        tasks.append((f"일람표 도곽 {sh.index}", lambda sh=sh: sched(sh)))

    # 2) 금속: 계단 단면 (핸드레일 길이 근거)
    def stair(r):
        g, f = r.get("기하"), r.get("frame")
        pg = _Page(doc, f.bounds, f"[계단 핸드레일] {r['규격']} (도곽 {f.index}) - 높이 {g['H']:.2f}m, 판 {g['flights']}개 → {r['수량']}m")
        pg.drawing(f)
        for b in g.get("bands", []):
            pg.box((b[0], b[1], b[2], b[3]), (0.9, 0.1, 0.1), f"{(b[3] - b[1]):.0f}", width=1.0, fill_opacity=0.10, fs=7)
        for q in (g.get("parts") or [g]):
            if getattr(q.get("_frame", f), "index", f.index) != f.index:
                continue
            pg.box((q["x"][0] - 300, min(q["ymin"], q["ymax"]), q["x"][1] + 300, max(q["ymin"], q["ymax"])), (0.0, 0.5, 0.0),
                   f"높이 {q['H']:.2f}m (읽힌 판 {q['read_flights']}/{q['flights']})", width=1.2, fill_opacity=0.0, fs=9)
    for r in getattr(plan_counts, "stair_rows", []) or []:
        if r.get("기하") and r.get("frame") is not None:
            tasks.append((f"계단 도곽 {r['frame'].index}", lambda r=r: stair(r)))

    # 3) 평면도: 부호가 많이 읽힌 장부터
    def plan(f, fl, tg):
        mult = f" ×{len(fl)}개 층" if len(fl) > 1 else ""
        pg = _Page(doc, f.bounds, f"[평면도 부호 집계] {f.title} (도곽 {f.index}{' ' + f.file if getattr(f, 'file', '') else ''}) {'/'.join(fl)}{mult}  - 부호 {len(tg)}개")
        pg.drawing(f)
        for code, typ, num, tt, nt in tg:
            cx, cy = (tt.cx + nt.cx) / 2, (tt.cy + nt.cy) / 2
            rad = max((max(tt.y1, nt.y1) - min(tt.y0, nt.y0)) * pg.s * 0.9, 5)
            pg.circle(cx, cy, rad, _color(code), code, fs=8)
        show_candidates(pg, f)
    for f, fl, tg in sorted(getattr(plan_counts, "plan_frames", []), key=lambda x: -len(x[2])):
        tasks.append((f"평면도 도곽 {f.index}", lambda f=f, fl=fl, tg=tg: plan(f, fl, tg)))

    # 4) 입면도
    hits = getattr(plan_counts, "elev_hits", {}) or {}
    per_frame = {}
    for code, hs in hits.items():
        for h in hs:
            per_frame.setdefault(h[0], []).append((code,) + tuple(h[1:]))

    def elev(sh):
        hs = per_frame.get(sh.index, [])
        pg = _Page(doc, sh.bounds, f"[입면도 모양 일치] {title} - {sh.title or '입면도'} (도곽 {sh.index}) - {len(hs)}개")
        pg.drawing(sh)
        for code, sc, x, y, W, H in hs:
            pg.box((x, y, x + W, y + H), _color(code), f"{code} ({sc:.2f})", width=2.0, fill_opacity=0.12, fs=10)
    for sh in getattr(plan_counts, "elev_frames", []):
        tasks.append((f"입면도 도곽 {sh.index}", lambda sh=sh: elev(sh)))
    return tasks
