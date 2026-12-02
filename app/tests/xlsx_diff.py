"""결과 엑셀 두 폴더를 줄 단위로 비교한다 (전/후 확인용).

사용법:
    python\\python.exe app\\tests\\xlsx_diff.py <전 폴더> <후 폴더> [--file 글자] [--sheet 글자] [--max N] [--ignore-sheet 시트이름 ...]

    --file 글자     : 파일 이름에 그 글자가 든 것만 비교 (예: --file Q현장)
    --sheet 글자    : 시트 이름에 그 글자가 든 것만 비교 (예: --sheet 철물)
    --max N         : 시트마다 보여 줄 차이 줄 수 (기본 8, 0 이면 전부)
    --ignore-sheet  : 비교하지 않을 시트 (여러 개 가능. 기본은 아무것도 빼지 않는다)

무엇을 보나:
  1. 두 폴더의 파일 목록: 한쪽에만 있는 .xlsx 파일을 따로 적는다(앞 판은 후 폴더만 돌아서 이것을 못 봤다).
  2. 시트 목록과 시트별 줄 수(전 → 후).
  3. 같은 내용의 줄이 몇 번 나오는지(집합이 아니라 개수). 같은 줄이 1번에서 2번이 되어도 잡는다.
     '-' 는 전에만(또는 전에 더 많이) 있는 줄, '+' 는 후에만(또는 후에 더 많이) 있는 줄. ×N 은 그 개수 차이.
  4. '철물_문줄' 시트는 (도곽, 층, 문 번호, 부호, SET) 로 짝지어 문 수·판정·이유·평면도 대조가 바뀐 줄을 따로 보인다
     (줄 순서나 이유 글만 바뀐 것을 구별하려고).
  어느 현장도 생략하지 않는다(앞 판은 N현장 상세를 숨겼다).
종료코드: 차이가 없으면 0, 있으면 1, 폴더가 없으면 2.
"""
import argparse
import os
import sys
from collections import Counter

import openpyxl


def _rows(ws):
    out = []
    for r in ws.iter_rows(values_only=True):
        r = tuple(r)
        while r and r[-1] is None:          # 끝의 빈 칸은 비교에서 뺀다(열 수만 다른 같은 줄)
            r = r[:-1]
        out.append(r)
    return out


def _fmt(r, w=40, tot=260):
    return (" | ".join(str(x)[:w] for x in r if x is not None))[:tot]


DOOR_KEY = ("도곽", "층", "문 번호", "부호(참조)", "SET")
DOOR_VAL = ("문 수", "판정", "이유", "평면도 대조")


def _door_diff(ra, rb, mx):
    """철물_문줄: 머리글 줄로 칸 위치를 찾아 문 줄을 짝짓는다. 반환 출력 줄 목록."""
    if not ra or not rb:
        return []
    ha, hb = list(ra[0]), list(rb[0])
    if not all(k in ha and k in hb for k in DOOR_KEY + DOOR_VAL):
        return ["    (철물_문줄 머리글이 달라 짝지어 비교하지 못함)"]

    def index(rows, h):
        d = {}
        for r in rows[1:]:
            if not r or not isinstance(r[0], (int, float)):
                continue
            r = list(r) + [None] * (len(h) - len(r))
            k = tuple(r[h.index(c)] for c in DOOR_KEY)
            d.setdefault(k, []).append({c: r[h.index(c)] for c in DOOR_VAL})
        return d
    da, db = index(ra, ha), index(rb, hb)
    out, n = [], 0
    for k in sorted(set(da) | set(db), key=lambda k: tuple(str(x) for x in k)):
        a, b = da.get(k, []), db.get(k, [])
        if a == b:
            continue
        n += 1
        if mx and n > mx:
            continue
        key = " / ".join(str(x) for x in k)
        if len(a) != len(b):
            out.append(f"    문 줄 {key}: 전 {len(a)}줄 → 후 {len(b)}줄")
        for x, y in zip(a, b):
            for c in DOOR_VAL:
                if x[c] != y[c]:
                    out.append(f"    문 줄 {key}: {c} '{str(x[c])[:120]}' → '{str(y[c])[:120]}'")
    if n:
        out.insert(0, f"    [철물_문줄 짝 비교] 바뀐 문 줄 {n}개" + (f" (앞 {mx}개만)" if mx and n > mx else ""))
    return out


def compare(a, b, file_pat="", sheet_pat="", mx=8, ignore=()):
    fa = {f for f in os.listdir(a) if f.endswith(".xlsx") and not f.startswith("~$")}
    fb = {f for f in os.listdir(b) if f.endswith(".xlsx") and not f.startswith("~$")}
    if file_pat:
        fa = {f for f in fa if file_pat in f}
        fb = {f for f in fb if file_pat in f}
    total = 0
    only_a, only_b = sorted(fa - fb), sorted(fb - fa)
    if only_a or only_b:
        print("## 한쪽에만 있는 파일")
        for f in only_a:
            print(f"  전에만: {f}")
        for f in only_b:
            print(f"  후에만: {f}")
        total += len(only_a) + len(only_b)
    for fn in sorted(fa & fb):
        wa = openpyxl.load_workbook(os.path.join(a, fn), read_only=True, data_only=True)
        wb = openpyxl.load_workbook(os.path.join(b, fn), read_only=True, data_only=True)
        n_file, out = 0, []
        sa, sb = list(wa.sheetnames), list(wb.sheetnames)
        if sa != sb:
            out.append(f"  시트 목록: 전 {sa}")
            out.append(f"             후 {sb}")
        for sn in sorted(set(sa) | set(sb), key=lambda s: (sb + sa).index(s)):
            if sn in ignore or (sheet_pat and sheet_pat not in sn):
                continue
            if sn not in sa or sn not in sb:
                out.append(f"  시트 {sn}: {'후에만' if sn in sb else '전에만'} 있음")
                n_file += 1
                continue
            ra, rb = _rows(wa[sn]), _rows(wb[sn])
            ca, cb = Counter(ra), Counter(rb)
            minus, plus = ca - cb, cb - ca
            if not minus and not plus:
                continue
            nd = sum(minus.values()) + sum(plus.values())
            n_file += nd
            out.append(f"  시트 {sn}: 줄 수 {len(ra)} → {len(rb)}, 전에만(더 많이) {sum(minus.values())}줄, 후에만(더 많이) {sum(plus.values())}줄")
            shown = 0
            for sign, cnt in (("-", minus), ("+", plus)):
                for r, k in sorted(cnt.items(), key=lambda kv: ra.index(kv[0]) if kv[0] in ca else rb.index(kv[0])):
                    shown += 1
                    if mx and shown > mx * 2:
                        break
                    out.append(f"    {sign}{'' if k == 1 else f' ×{k}'} {_fmt(r)}")
            if sn == "철물_문줄":
                out += _door_diff(ra, rb, mx)
        print(f"## {fn}: 다른 줄 {n_file}")
        if out:
            print("\n".join(out))
        total += n_file
    print(f"== 합계: 다른 줄 {total}")
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("before")
    ap.add_argument("after")
    ap.add_argument("--file", default="")
    ap.add_argument("--sheet", default="")
    ap.add_argument("--max", type=int, default=8)
    ap.add_argument("--ignore-sheet", nargs="*", default=[])
    x = ap.parse_args()
    if not (os.path.isdir(x.before) and os.path.isdir(x.after)):
        print("폴더가 없음")
        sys.exit(2)
    sys.exit(1 if compare(x.before, x.after, x.file, x.sheet, x.max, set(x.ignore_sheet)) else 0)
