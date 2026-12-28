"""회귀 검사.

  python tests/regress.py --save      현재 결과를 기준값(tests/baseline.json)으로 저장
  python tests/regress.py             기준값과 비교 (종료코드 1 = 나빠짐, 실행 실패, 또는 실행한 현장 없음)
  python tests/regress.py --only 견본  이름에 '견본'이 들어간 현장만

지표: 창호 수량 일치 n/N, 크기 일치 n/N, 파생물량·금속물량 각 항목의 (견적/프로그램) 비율.
      재료분리대 줄의 길이(M) 자체 '재료분리대·<항목>' (v30), 트렌치 줄의 길이(M) 자체 '트렌치·<항목>' (v31),
      집수정 뚜껑 EA '집수정·<항목 규격>'과 집수정 확인 자리 수 '집수정·미확정 자리' (v32),
      v44 자료 추정 기준 사다리·배연창 수량 줄 '사다리·<항목 규격>', '배연창·<항목 부호>'(후보 줄은 '미정'),
      철물 2차 하드웨어 SET 확정 수량 '철물·<품목 규격>'과 수량을 비운 줄 수 '철물·수량 비운 줄',
      방충망 1단계 '방충망·근거 수'와 '방충망·부호 표기 있음/없음/판독 불가'(v34),
      금속 ④⑤ 근거(2026-11-30) '금속근거·<항목> 근거 수'와 '금속근거·표기 미발견 항목'. 모두 바뀌면 '변경'으로만 표시.
      tests/truth/<현장>.json(도면을 사람이 읽은 정답지)이 있으면 '도면정답' 지표를 추가한다:
      부호 인식 n/N(정답 부호 중 프로그램이 찾은 수), 크기 일치, 수량 일치, 가짜 부호(정답에 없는 부호 수).
      정답지에 "_채점": ["일람표수량", "플로어힌지"] 가 있으면 일람표수량(교차검증 시트 '일람표 계')과
      플로어힌지(파생물량_부호별 '철물' 칸, 0조 포함)도 직접 채점한다(null 칸은 뺌).
      "_채점": ["철물"] 이면 부호별 '철물' 칸 {원문 낱말: [개수, 단위]} 을 채점한다(2026-11-30, L현장):
      '도면정답·철물' n/N, '도면정답·철물 가짜 품목', '도면정답·철물 합계'(품목별 개수 × 프로그램 채택 수량 = 파생물량 줄).
      "_창호채점": false 인 정답지(철물만 확인)는 부호·크기·수량 지표를 내지 않는다.
      v45: "_채점"에 "방충망" 이면 정답지 '방충망' 칸으로 '도면정답·방충망 부호' n/N, '도면정답·방충망 잘못 확정한 줄'(작을수록 좋음),
      공통 주기 현장은 '도면정답·방충망 공통주기 확정0·후보있음' 을 낸다. 견적서 없이 돌린 현장도 '_창호채점': false 정답지면 채점한다.
      '방충망·확정㎡', '방충망·후보㎡', '방충망·확정 부호 수'(방충망_부호별 시트) 는 바뀌면 '변경'으로만.
      견적서는 다른 개정본일 수 있으므로 '견적 일치'보다 '도면정답' 지표가 정확도의 기준이다.
"""
import argparse
import re
import json
import os
import sys
import tempfile
from contextlib import closing

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
BASE = os.path.join(HERE, "baseline.json")


CASE_TIMEOUT = 1200   # 현장 하나당 최대 초. 넘기면 '시간초과'로 기록


KEEP_DIR = ""          # --keep: 결과 엑셀을 이 폴더에 남긴다 (v31, 확인용)


def metrics_for(case):
    import subprocess
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        out = os.path.join(temp_dir, "r.xlsx")
        cmd = [sys.executable, os.path.join(os.path.dirname(HERE), "run.py"), case["drawing"]]
        if case.get("estimate"):
            cmd.extend(["-e", case["estimate"]])
        cmd.extend(["-o", out])
        # 창호물량.bat 과 같은 한글 설정. 없으면 로그의 '—' 글자를 cp949 로 못 찍어 실행이 실패한다
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        try:
            run = subprocess.run(cmd, capture_output=True, timeout=CASE_TIMEOUT, cwd=os.path.dirname(HERE), env=env)
        except subprocess.TimeoutExpired:
            return {"시간초과": True}
        except OSError:
            return {"실행실패": True}
        if run.returncode != 0 or not os.path.isfile(out):
            return {"실행실패": True}
        if KEEP_DIR:
            import re as _re
            import shutil
            os.makedirs(KEEP_DIR, exist_ok=True)
            shutil.copy(out, os.path.join(KEEP_DIR, _re.sub(r"[\/:*?\"<>|\[\]]", "_", case["name"]) + ".xlsx"))
            # v43: 실행이 같은 폴더에 만든 견적서 초안도 같이 남긴다(지표에는 쓰지 않는다)
            draft = os.path.join(temp_dir, "r_견적서_초안.xlsx")
            if os.path.isfile(draft):
                shutil.copy(draft, os.path.join(KEEP_DIR, _re.sub(r"[\/:*?\"<>|\[\]]", "_", case["name"]) + "_견적서_초안.xlsx"))
        with open(out, "rb") as stream, closing(openpyxl.load_workbook(stream, data_only=True)) as wb:
            return workbook_metrics(wb, case)


def divider_metrics(wb):
    """v30: 금속물량 시트의 재료분리대 줄 수량(M) (v31: 트렌치 줄도 같은 방식, '트렌치·<항목>'). 견적 비율이 아니라 도면에서 낸 길이 그대로 — 바뀌면 '변경'으로만 알린다(좋고 나쁨 판정 없음)."""
    m = {}
    if "금속물량" in wb.sheetnames:
        for r in wb["금속물량"].iter_rows(min_row=2, values_only=True):
            if r and r[0] in ("재료분리대", "트렌치") and r[1] and r[4] is not None:
                try:
                    m[f"{r[0]}·{r[1]}"] = round(float(r[4]), 3)
                except (TypeError, ValueError):
                    pass
            # v32: 집수정 뚜껑 EA (규격별). 수량을 못 낸 줄은 '미정'으로 남겨 바뀌면 보이게 한다
            if r and r[0] == "집수정" and r[1]:
                m[f"집수정·{r[1]} {r[2] or ''}".strip()] = (round(float(r[4]), 3) if r[4] is not None else "미정")
            # v44 자료 추정 기준: 사다리·배연창 수량 줄(항목·규격별). 수량을 비운 후보 줄은 '미정'
            if r and r[0] in ("사다리", "배연창", "강화도어", "철물 자료추정") and r[1]:
                m[f"{r[0]}·{r[1]} {r[2] or ''}".strip()] = (round(float(r[4]), 3) if r[4] is not None else "미정")
            # 철물 2차: 하드웨어 SET 확정 수량(품목·규격별)과 수량을 비운 줄 수(확인 필요·후보·못 읽음)
            if r and r[0] == "철물" and r[1]:
                if r[4] is not None:
                    m[f"철물·{r[1]} {r[2] or ''}".strip()] = round(float(r[4]), 3)
                else:
                    m["철물·수량 비운 줄"] = m.get("철물·수량 비운 줄", 0) + 1
    # v32: 집수정 확인 자리 수(후보·못 가림·기준 도곽 밖·층 미상 등, 수량에 넣지 않은 자리)
    if "금속_확인자리" in wb.sheetnames:
        n = sum(1 for r in wb["금속_확인자리"].iter_rows(min_row=2, values_only=True)
                if r and isinstance(r[0], int) and str(r[1] or "").startswith("집수정"))
        if n or any(k.startswith("집수정·") for k in m):
            m["집수정·미확정 자리"] = n
    # v34 방충망 1단계: 근거 줄 수(검색 단서·미발견 줄 뺌)와 부호별 칸 상태 수. 바뀌면 '변경'으로만
    if "방충망_근거" in wb.sheetnames:
        m["방충망·근거 수"] = sum(1 for r in wb["방충망_근거"].iter_rows(min_row=2, values_only=True)
                              if r and isinstance(r[0], int) and not str(r[1] or "").startswith(("검색 단서", "미발견")))
    if "방충망_부호별" in wb.sheetnames:
        st = [str(r[3] or "") for r in wb["방충망_부호별"].iter_rows(min_row=2, values_only=True) if r and isinstance(r[0], int)]
        m["방충망·부호 표기 있음"] = sum(1 for s in st if s.startswith("칸에 표기 있음"))
        m["방충망·부호 표기 없음"] = sum(1 for s in st if s == "판독한 칸에 방충망 글 없음")
        m["방충망·부호 판독 불가"] = sum(1 for s in st if s == "칸 판독 불가")
        # v45 방충망 ㎡(자료 추정 기준): 확정 ㎡ 합·후보 ㎡ 합·확정 부호 수. 칸이 없으면(규칙 꺼짐) 지표를 내지 않는다
        sc = _screen_cols(wb["방충망_부호별"])
        if sc:
            conf = [v for v in sc.values() if v["확정"] is not None]
            m["방충망·확정㎡"] = round(sum(v["확정"] for v in conf), 3)
            m["방충망·후보㎡"] = round(sum(v["후보"] for v in sc.values() if v["후보"] is not None), 3)
            m["방충망·확정 부호 수"] = len(conf)
    # 2026-11-30 금속 ④⑤ 근거: 금속_근거 시트의 항목별 근거 줄 수(미발견 줄 뺌)와 미발견 항목. 바뀌면 '변경'으로만
    if "금속_근거" in wb.sheetnames:
        cnt, nf = {}, []
        for r in wb["금속_근거"].iter_rows(min_row=2, values_only=True):
            if not (r and isinstance(r[0], int) and r[1]):
                continue
            item = str(r[1]).split("(")[0]
            if str(r[2] or "").startswith("미발견"):
                nf.append(item)
                continue
            cnt[item] = cnt.get(item, 0) + 1
        for k, v in cnt.items():
            m[f"금속근거·{k} 근거 수"] = v
        if nf:
            m["금속근거·표기 미발견 항목"] = ", ".join(sorted(set(nf)))
    return m


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _screen_cols(ws):
    """v45: 방충망_부호별 시트의 부호별 {판정, 확정, 후보}. '판정'·'확정 ㎡' 칸이 없으면(규칙 꺼짐) 빈 dict.
    같은 부호가 두 줄이면 첫 줄만 쓴다. 빈 칸은 None(0 과 구별)."""
    h = [c.value for c in ws[1]]
    if not all(x in h for x in ("부호", "판정", "확정 ㎡", "후보 ㎡")):
        return {}
    a, j, cf, cd = h.index("부호"), h.index("판정"), h.index("확정 ㎡"), h.index("후보 ㎡")
    out = {}
    for r in ws.iter_rows(min_row=2, values_only=True):
        if not (r and isinstance(r[0], int) and r[a]):
            continue
        c = _norm_code(r[a])
        if c not in out:
            out[c] = {"판정": str(r[j] or ""), "확정": _num(r[cf]), "후보": _num(r[cd])}
    return out


def _screen_truth_metrics(wb, truth, alias):
    """v45: 정답지 '방충망' 칸과 방충망_부호별 시트 비교.
    - '부호': {부호: {"상태": "확정"|"빈칸"|"후보", "㎡": 값}} → '도면정답·방충망 부호' n/N
      (확정 = 프로그램 확정 ㎡ 가 같음 ±0.005, 빈칸 = 확정·후보 ㎡ 모두 빈칸, 후보 = 확정 ㎡ 빈칸).
    - '도면정답·방충망 잘못 확정한 줄': 프로그램이 확정 ㎡ 를 낸 부호 중 정답지가 확정이 아니거나 ㎡ 가 다른 수
      ('공통주기' 정답지면 확정 ㎡ 를 낸 부호 전부). 정답지에 없는 부호는 세지 않는다.
    - '공통주기': {"확정": 0, "후보": "있음"} → '도면정답·방충망 공통주기 확정0·후보있음' 1/1 또는 0/1."""
    S = truth.get("방충망") or {}
    prog = {}
    if "방충망_부호별" in wb.sheetnames:
        for c, v in _screen_cols(wb["방충망_부호별"]).items():
            prog[alias.get(c, c)] = v
    out = {}
    want = {_norm_code(k): v for k, v in (S.get("부호") or {}).items()}
    if want:
        ok = wrong = 0
        for c, t in want.items():
            p = prog.get(c)
            st = t.get("상태")
            if p is None:
                continue
            if st == "확정":
                good = p["확정"] is not None and abs(p["확정"] - float(t["㎡"])) <= 0.005
            elif st == "빈칸":
                good = p["확정"] is None and p["후보"] is None
            else:
                good = p["확정"] is None
            ok += good
            if p["확정"] is not None and not (st == "확정" and good):
                wrong += 1
        out["도면정답·방충망 부호"] = f"{ok}/{len(want)}"
        out["도면정답·방충망 잘못 확정한 줄"] = wrong
    cm = S.get("공통주기")
    if cm:
        conf = [c for c, v in prog.items() if v["확정"] is not None]
        cand = sum(v["후보"] for v in prog.values() if v["후보"] is not None)
        good = (not conf) and cand > 0
        out["도면정답·방충망 공통주기 확정0·후보있음"] = f"{int(good)}/1"
        out["도면정답·방충망 잘못 확정한 줄"] = len(conf)
    return out


def workbook_metrics(wb, case):
    m = divider_metrics(wb)
    if "견적비교" not in wb.sheetnames:
        # v45: 견적서 없이 돌린 현장도 '_창호채점': false 정답지의 추가 채점(방충망 등)은 한다(R현장)
        m.update(truth_metrics(wb, case, extra_only=True))
        # 견적서 없이 돌린 현장: 도면에서 읽은 것만 지표로 남긴다 (부호 수, 크기를 읽은 부호 수, 수량 합)
        w2 = wb["창호물량"]
        hd = [c.value for c in w2[1]]
        qi = hd.index("수량(계)")
        rs = [r for r in w2.iter_rows(min_row=2, values_only=True) if r[0]]
        m["창호수량 일치"] = m["창호크기 일치"] = "0/0"
        m["부호 수"] = len(rs)
        m["크기 읽은 부호"] = sum(1 for r in rs if r[3] and r[4])
        m["수량 합"] = round(sum(float(r[qi] or 0) for r in rs), 1)
        if "금속물량" in wb.sheetnames:
            for r in wb["금속물량"].iter_rows(min_row=2, values_only=True):
                if r[1] and "합계" in str(r[1]) and r[4] is not None:
                    try:
                        m[f"금속·{r[1]}"] = round(float(r[4]), 1)
                    except (TypeError, ValueError):
                        pass
        m.update(truth_metrics(wb, case))      # 공개판: 견적서 없이 돌려도 정답지가 있으면 도면정답 지표를 낸다
        return m
    ws = wb["견적비교"]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    both = [r for r in rows if r[0] and r[3]]
    m["창호수량 일치"] = f"{sum(1 for r in both if r[7] == '일치')}/{len(both)}"
    sized = [r for r in both if r[8] in ("일치", "차이")]
    m["창호크기 일치"] = f"{sum(1 for r in sized if r[8] == '일치')}/{len(sized)}"
    m["견적만 있는 부호"] = sum(1 for r in rows if not r[0])
    m["도면만 있는 부호"] = sum(1 for r in both if r[7] == "견적 없음")
    for name, col in (("파생물량", 5), ("금속물량", 7)):
        if name in wb.sheetnames:
            for r in wb[name].iter_rows(min_row=2, values_only=True):
                if r[col] is not None:
                    import re
                    label = re.sub(r"\s+\(견적 두께 다름.*\)$", "", str(r[0]))     # 비고는 지표 이름에서 뺀다
                    key = f"{name}·{label}" if name == "파생물량" else f"{name}·{r[1]} {r[2] or ''}".strip()
                    m[key] = round(float(r[col]), 3)
    if "확인사항" in wb.sheetnames:
        a1 = str(wb["확인사항"]["A1"].value or "")
        import re as _re
        g = _re.search(r"신뢰도:\s*(\S+)", a1)
        if g:
            m["신뢰도(참고)"] = g.group(1)
    m.update(truth_metrics(wb, case))
    return m


def _norm_code(c):
    """정답지와 프로그램 부호 표기 차이 흡수: 공백 제거, 대문자, 번호 앞의 0 (도면 'SSD-2-01' = 프로그램 'SSD-2-1')."""
    return re.sub(r"(?<=-)0+(?=\d)", "", (c or "").replace(" ", "").upper())


def truth_metrics(wb, case, extra_only=False):
    """도면 정답지와 비교. 정답지 파일: tests/truth/<이름 앞부분>.json
    extra_only(v45): 견적서 없이 돌린 현장. '_창호채점': false 인 정답지만 채점한다(창호 지표는 내지 않음)."""
    import glob
    import re
    tag = re.sub(r"^\[.*?\]", "", case["name"])
    files = [f for f in glob.glob(os.path.join(HERE, "truth", "*.json"))
             if os.path.splitext(os.path.basename(f))[0] in tag or tag in os.path.splitext(os.path.basename(f))[0]]
    if not files or "창호물량" not in wb.sheetnames:
        return {}
    truth = json.load(open(files[0], encoding="utf-8"))
    if extra_only and truth.get("_창호채점") is not False and not truth.get("_견적없이채점"):      # v67: 견적서 없는 새 현장(T현장 등)은 정답지 전체를 채점
        return {}
    alias = {_norm_code(v): _norm_code(k) for k, v in truth.get("별칭", {}).items()}
    ws = wb["창호물량"]
    hdr = [c.value for c in ws[1]]
    ci, wi, hi, qi = hdr.index("부호"), hdr.index("W(mm)"), hdr.index("H(mm)"), hdr.index("수량(계)")
    pi, ai = (hdr.index(k) if k in hdr else None for k in ("조각 규격", "면적(㎡/개)"))
    prog, piece_area = {}, {}
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r[ci] and r[ci] != "합계":
            c = _norm_code(r[ci])
            prog[alias.get(c, c)] = (r[wi], r[hi], r[qi])
            if None not in (pi, ai) and r[pi] and isinstance(r[ai], (int, float)):
                piece_area[alias.get(c, c)] = r[ai]
    T = {_norm_code(k): v for k, v in truth["창호"].items()}
    extra = set(truth.get("_채점") or [])

    def _only_metrics():
        # 2026-12-01: 창호를 다 확인하지 않은 정답지라도 '_창호채점_부호' 에 적은 부호만은 크기·수량을 채점한다(L현장 AW-23).
        # 일반 크기 채점(±60, 폭·높이 교환 허용)과 달리 정확한 값(±0)과 방향(W 는 W, H 는 H)을 본다. 결과에 부호가 없으면 틀림.
        # v46: 전체 채점 정답지에도 쓴다(AD현장: ±60 채점에 가려지는 AW-17 20mm 같은 오류를 따로 본다).
        only = [_norm_code(c) for c in (truth.get("_창호채점_부호") or [])]
        if not only:
            return {}

        def _eq0(a, b):
            try:
                return a is not None and a != "" and float(a) == float(b)
            except (TypeError, ValueError):
                return False
        sz = [c for c in only if c in T and T[c].get("W") and T[c].get("H")]
        qn = [c for c in only if c in T and T[c].get("수량") is not None]
        return {"도면정답·지정부호 크기(정확·방향)": f"{sum(1 for c in sz if c in prog and _eq0(prog[c][0], T[c]['W']) and _eq0(prog[c][1], T[c]['H']))}/{len(sz)}",
                "도면정답·지정부호 수량": f"{sum(1 for c in qn if c in prog and _eq0(prog[c][2], T[c]['수량']))}/{len(qn)}"}
    if truth.get("_창호채점") is False:
        # 2026-11-30: 철물만 손으로 확인한 정답지(L현장). 부호·크기·수량은 확인하지 않았으므로 채점하지 않는다.
        out = {}
        if "철물" in extra:
            out.update(_hw_truth_metrics(wb, T, alias))
        if "방충망" in extra:
            out.update(_screen_truth_metrics(wb, truth, alias))
        out.update(_only_metrics())
        return out
    found = [c for c in T if c in prog]
    def _sz(c):
        w, h = prog[c][0], prog[c][1]
        W, H = T[c]["W"], T[c]["H"]
        if not (w and h and W and H):
            return False
        # v68: 창틀 없는 구간을 뺀 창은 W·H 칸이 전체 폭·높이이고 면적은 조각 합이다. 정답지가 창틀만의 폭×높이면 면적과 한 변이 같을 때 맞음
        if c in piece_area and abs(piece_area[c] - W * H / 1e6) <= 0.01 and (abs(w - W) <= 60 or abs(h - H) <= 60):
            return True
        return (abs(w - W) <= 60 and abs(h - H) <= 60) or (abs(w - H) <= 60 and abs(h - W) <= 60)   # 눕혀 그린 창은 W/H 가 바뀜
    size_ok = sum(1 for c in found if T[c]["W"] and T[c]["H"] and _sz(c))
    sized = sum(1 for c in found if T[c]["W"] and T[c]["H"])
    def tq(c):
        v = T[c]
        return v.get("수량") if "수량" in v else v.get("계")
    qty_ok = sum(1 for c in found if tq(c) and prog[c][2] == tq(c))
    counted = sum(1 for c in found if tq(c))
    fake = [c for c in prog if c not in T]
    out = {"도면정답·부호 인식": f"{len(found)}/{len(T)}",
           "도면정답·크기 일치": f"{size_ok}/{sized}",
           "도면정답·수량 일치": f"{qty_ok}/{counted}"}
    if not truth.get("_부분"):                 # 일람표 일부 장만 눈으로 읽은 정답지는 '정답지에 없는 부호'를 가짜로 세지 않는다
        out["도면정답·가짜 부호"] = len(fake)
    out.update(_only_metrics())
    # v28: 정답지에 '_채점' 으로 적은 칸만 직접 채점한다 (다른 현장 정답지의 같은 이름 칸은 예전처럼 채점하지 않는다).
    # 값이 null 인 칸(모름·보류)은 빼고, 0 은 채점한다. 프로그램 결과에 그 부호가 없으면 틀림으로 센다.
    if "철물" in extra:
        out.update(_hw_truth_metrics(wb, T, alias))
    if "방충망" in extra:
        out.update(_screen_truth_metrics(wb, truth, alias))
    if "일람표수량" in extra:
        sq = {}
        sname = "교차검증(일람표-평면도)"
        if sname in wb.sheetnames:
            ws2 = wb[sname]
            h2 = [c.value for c in ws2[1]]
            if "부호" in h2 and "일람표 계" in h2:
                a2, b2 = h2.index("부호"), h2.index("일람표 계")
                for r in ws2.iter_rows(min_row=2, values_only=True):
                    if r[a2]:
                        c = _norm_code(r[a2])
                        sq[alias.get(c, c)] = r[b2]
        want = [c for c in T if T[c].get("일람표수량") is not None]

        def _eq(a, b):
            try:
                return a is not None and a != "" and abs(float(a) - float(b)) < 1e-6
            except (TypeError, ValueError):
                return False
        ok = sum(1 for c in want if _eq(sq.get(c), T[c]["일람표수량"]))
        out["도면정답·일람표수량"] = f"{ok}/{len(want)}"
    if "층별수량" in extra:
        # v46 (7): 정답지 '층별' 칸({층: 개수}, 도면 한 장에서 사람이 센 값)과 창호물량 시트의 그 층 열을 비교한다.
        # 층 열이 없거나 부호가 결과에 없으면 틀림. (부호, 층) 쌍 단위로 센다.
        fcol = {h: i for i, h in enumerate(hdr) if h}
        pairs, ok = 0, 0
        rows_ = {}
        for r in ws.iter_rows(min_row=2, values_only=True):
            if r[ci] and r[ci] != "합계":
                c = _norm_code(r[ci])
                rows_[alias.get(c, c)] = r
        for c in T:
            for fl, n in (T[c].get("층별") or {}).items():
                pairs += 1
                r = rows_.get(c)
                v = r[fcol[fl]] if (r is not None and fl in fcol) else None
                try:
                    ok += int(v is not None and v != "" and float(v) == float(n))
                except (TypeError, ValueError):
                    pass
        out["도면정답·층별수량"] = f"{ok}/{pairs}"
    if "플로어힌지" in extra:
        fh = {}
        if "파생물량_부호별" in wb.sheetnames:
            ws3 = wb["파생물량_부호별"]
            h3 = [c.value for c in ws3[1]]
            if "부호" in h3 and "철물" in h3:
                a3, b3 = h3.index("부호"), h3.index("철물")
                for r in ws3.iter_rows(min_row=2, values_only=True):
                    if r[a3]:
                        c = _norm_code(r[a3])
                        g = re.search(r"플로어힌지\s*(\d+(?:\.\d+)?)", str(r[b3] or ""))
                        fh[alias.get(c, c)] = float(g.group(1)) if g else 0.0      # 철물 칸에 플로어힌지가 없으면 0조
        want = [c for c in T if T[c].get("플로어힌지") is not None]
        ok = sum(1 for c in want if c in fh and abs(fh[c] - float(T[c]["플로어힌지"])) < 1e-6)
        out["도면정답·플로어힌지"] = f"{ok}/{len(want)}"
    # 금속: 계단 수(도면의 계단실 이름 수)와 프로그램이 읽은 계단 수
    m = truth.get("금속") or {}
    if m.get("계단수") is not None and "금속물량" in wb.sheetnames:
        n = sum(1 for r in wb["금속물량"].iter_rows(min_row=2, values_only=True) if r[1] == "계단 핸드레일" and r[4] not in (None, ""))
        out["도면정답·계단 수"] = f"{min(n, m['계단수'])}/{m['계단수']}" + (f" (읽은 계단 {n}개)" if n != m["계단수"] else "")
    # v46: 도면에서 트렌치가 없다고 확인한 층(AD현장 지하2층). 금속물량 '트렌치' 줄 중 값이 있는 줄의 근거에
    # 그 층 이름으로 시작하는 도곽별 항목('지하2층 <도곽 제목>(도곽 N) …')이 있으면 그 층에 길이를 낸 것으로 보고 틀림.
    if m.get("트렌치 없는 층") and "금속물량" in wb.sheetnames:
        FN = {"RF": "옥상"}
        bad = set()
        for r in wb["금속물량"].iter_rows(min_row=2, values_only=True):
            if not (r and r[0] == "트렌치" and r[4] not in (None, "")):
                continue
            g = str(r[8] or "")
            for fl in m["트렌치 없는 층"]:
                nm = FN.get(fl) or (f"지하{fl[1:]}층" if fl.startswith("B") else f"지상{fl[:-1]}층")
                if re.search(r"(?:^|[:;/]\s*)" + re.escape(nm) + r" [^:;/]*\(도곽 \d+\)", g):
                    bad.add(fl)
        n_ = len(m["트렌치 없는 층"])
        out["도면정답·트렌치 없는 층"] = f"{n_ - len(bad)}/{n_}" + (f" (길이를 낸 층 {', '.join(sorted(bad))})" if bad else "")
    return out


# 파생물량_부호별 '철물' 칸 한 품목(derived._hw_fmt): '<묶음><개수><단위>(원문 <낱말>)[적용 단위 확인]'
_HW_CELL = re.compile(r"^(?P<g>.+?)(?P<n>\d+(?:\.\d+)?)(?P<u>조|개소|개|EA|SET)(?:\(원문 (?P<raw>.*)\))?(?:\[적용 단위 확인\])?$")
# 파생물량 시트 철물 줄 이름(derived._hardware_row): '<원문 낱말> (<단위>)' + ' — 적용 단위 확인'
_HW_LINE = re.compile(r"^(?P<raw>.+) \((?P<u>조|개소|개|EA|SET)\)(?: — 적용 단위 확인)?$")


def _hw_key(raw, unit):
    return (re.sub(r"\s+", "", raw or "").upper(), (unit or "").upper())


def _hw_truth_metrics(wb, T, alias):
    """2026-11-30: 정답지 '철물' 칸(부호별 {원문 낱말: [개수, 단위] 또는 null})과 프로그램 결과를 비교한다.
    - 도면정답·철물: 정답지의 (부호, 품목) 중 프로그램 '철물' 칸에 같은 낱말·개수·단위로 나온 수 / 채점 대상 수(null 뺌).
      정답지에 있는 부호가 프로그램 결과(파생물량_부호별)에 없으면 그 부호의 품목은 모두 틀림.
    - 도면정답·철물 가짜 품목: 정답지에 '철물' 칸이 있는 부호에서, 정답지에 없는 낱말을 프로그램이 개수로 낸 수(null 낱말은 뺌).
    - 도면정답·철물 합계: 정답지 품목별 Σ(개수 × 프로그램 채택 수량)이 파생물량 시트의 같은 이름 줄 값과 같은 줄 수 / 품목 수.
      문 수량은 정답지에 없으므로 프로그램 수량을 그대로 쓴다(합산이 맞는지만 본다)."""
    want = {c: v["철물"] for c, v in T.items() if isinstance(v.get("철물"), dict)}
    if not want:
        return {}
    prog, qty = {}, {}
    if "파생물량_부호별" in wb.sheetnames:
        ws = wb["파생물량_부호별"]
        h = [c.value for c in ws[1]]
        if "부호" in h and "철물" in h:
            a, b = h.index("부호"), h.index("철물")
            qi = h.index("수량") if "수량" in h else None
            for r in ws.iter_rows(min_row=2, values_only=True):
                if not r[a]:
                    continue
                c = _norm_code(r[a])
                c = alias.get(c, c)
                d = prog.setdefault(c, {})
                for part in [p.strip() for p in str(r[b] or "").split(", ") if p.strip()]:
                    g = _HW_CELL.match(part)
                    if not g:
                        d[_hw_key(part, "?")] = None
                        continue
                    k = _hw_key(g.group("raw") or g.group("g"), g.group("u"))
                    d[k] = (d.get(k) or 0) + float(g.group("n"))
                if qi is not None and r[qi] is not None:
                    try:
                        qty[c] = float(r[qi])
                    except (TypeError, ValueError):
                        pass
    ok = n = fake = 0
    expect = {}
    for c, items in want.items():
        skip = {_hw_key(raw, "")[0] for raw, v in items.items() if v is None}
        keys = set()
        for raw, v in items.items():
            if v is None:
                continue
            k = _hw_key(raw, v[1])
            keys.add(k)
            n += 1
            if c in prog and prog[c].get(k) is not None and abs(prog[c][k] - float(v[0])) < 1e-6:
                ok += 1
            if c in qty:
                expect[k] = expect.get(k, 0.0) + float(v[0]) * qty[c]
        for k in (prog.get(c) or {}):
            if k not in keys and k[0] not in skip:
                fake += 1
    lines = {}
    if "파생물량" in wb.sheetnames:
        for r in wb["파생물량"].iter_rows(min_row=2, values_only=True):
            g = _HW_LINE.match(str(r[0] or ""))
            if g and r[1] is not None:
                k = _hw_key(g.group("raw"), g.group("u"))
                lines[k] = lines.get(k, 0.0) + float(r[1])
    tot_ok = sum(1 for k, v in expect.items() if k in lines and abs(lines[k] - v) < 1e-6)
    return {"도면정답·철물": f"{ok}/{n}",
            "도면정답·철물 가짜 품목": fake,
            "도면정답·철물 합계": f"{tot_ok}/{len(expect)}"}


def frac(s):
    a, b = s.split("/")
    return int(re.match(r"\s*(\d+)", a).group(1)), int(re.match(r"\s*(\d+)", b).group(1))


def compare(base, cur):
    worse, better, changed = [], [], []
    for k, v in cur.items():
        b = base.get(k)
        if b is None:
            changed.append(f"  + {k}: {v} (새 지표)")
            continue
        if b == v:
            continue
        if k.startswith(("재료분리대·", "트렌치·", "집수정·", "철물·", "방충망·", "금속근거·", "사다리·", "배연창·", "강화도어·", "철물 자료추정·")):
            changed.append(f"  {k}: {b} → {v}")       # 길이 값: 좋고 나쁨을 정할 기준이 없으므로 변경으로만
            continue
        if isinstance(b, str) and isinstance(v, str) and re.match(r"\s*\d+\s*/\s*\d+", b) and re.match(r"\s*\d+\s*/\s*\d+", v):
            (a1, n1), (a2, n2) = frac(b), frac(v)
            misses1, misses2 = n1 - a1, n2 - a2
            note = f" (분모 변경: {n1} → {n2})" if n1 != n2 else ""
            # 비교 범위가 줄어 오답 수가 줄었을 때는 판정을 보류한다.
            if misses2 > misses1:
                bucket = worse
            elif misses2 < misses1 and n2 >= n1:
                bucket = better
            else:
                bucket = changed
            bucket.append(f"  {k}: {b} → {v}{note}")
        elif isinstance(v, (int, float)) and isinstance(b, (int, float)):
            if k.endswith(("가짜 부호", "가짜 품목", "견적만 있는 부호", "도면만 있는 부호", "잘못 확정한 줄")):
                (worse if v > b else better).append(f"  {k}: {b} → {v}")       # 개수는 작을수록 좋다
            else:
                (worse if abs(v - 1) > abs(b - 1) + 1e-9 else better).append(f"  {k}: {b} → {v}")   # 비율은 1에 가까울수록 좋다
        else:
            changed.append(f"  {k}: {b} → {v}")
    for k in base:
        if k not in cur:
            bucket = worse if k.startswith("도면정답·") else changed
            bucket.append(f"  - {k}: 지표 사라짐 (이전 {base[k]})")
    return worse, better, changed


def print_summary(executed, skipped, failed, worsened):
    print(f"요약: 실행한 현장 {executed}곳, 건너뛴 현장 {skipped}곳, 실패한 현장 {failed}곳, 나빠진 현장 {worsened}곳")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--part", default="", help="'1/2' = 현장 목록을 둘로 나눈 첫째 묶음 (두 창에서 나눠 돌릴 때)")
    ap.add_argument("--keep", default="", help="결과 엑셀을 남길 폴더 (확인용, 기준값과는 상관없음)")
    a = ap.parse_args()
    KEEP_DIR = a.keep
    if a.save and a.part:
        print("기준값 저장 안 함: --save와 --part는 함께 쓸 수 없습니다.")
        print_summary(0, 0, 0, 0)
        sys.exit(1)
    cases = [c for c in json.load(open(os.path.join(HERE, "cases.json"), encoding="utf-8"))["cases"] if a.only in c["name"]]
    if a.part:
        pi, pn = (int(x) for x in a.part.split("/"))
        cases = cases[pi - 1::pn]
    base = json.load(open(BASE, encoding="utf-8")) if os.path.exists(BASE) else {}
    results = {}
    executed = skipped = failed = worsened = 0
    for c in cases:
        print(f"## {c['name']}", flush=True)
        if c.get("못찾음"):
            skipped += 1
            print(f"   건너뜀 (도면 못 찾음: {c['못찾음']})")
            if os.path.exists(os.path.join(os.path.dirname(HERE), c["drawing"])):
                print("   경로가 있음 — 못찾음 표시를 확인하라")
            continue
        executed += 1
        m = metrics_for(c)
        if m.get("실행실패") or m.get("시간초과"):
            failed += 1
            print("   시간 초과" if m.get("시간초과") else "   실행 실패")
            if a.save:
                print("   기준값 저장 안 함 (기존 값 유지)")
            continue
        results[c["name"]] = m
        print(f"   창호 수량 {m['창호수량 일치']}  크기 {m['창호크기 일치']}" +
              (f"  | 도면정답: 부호 {m['도면정답·부호 인식']} 크기 {m['도면정답·크기 일치']} 수량 {m['도면정답·수량 일치']} 가짜 {m.get('도면정답·가짜 부호', '-')}" + (f" 계단 {m['도면정답·계단 수']}" if '도면정답·계단 수' in m else "")
               + (f" 일람표수량 {m['도면정답·일람표수량']}" if '도면정답·일람표수량' in m else "")
               + (f" 플로어힌지 {m['도면정답·플로어힌지']}" if '도면정답·플로어힌지' in m else "")
               + (f" 층별수량 {m['도면정답·층별수량']}" if '도면정답·층별수량' in m else "")
               if "도면정답·부호 인식" in m else "")
              + (f"  | 도면정답 철물: {m['도면정답·철물']} 가짜 품목 {m['도면정답·철물 가짜 품목']} 합계 {m['도면정답·철물 합계']}"
                 if "도면정답·철물" in m else ""))
        if not a.save and c["name"] in base:
            w, b, ch = compare(base[c["name"]], m)
            for line in w:
                print("   ▼ 나빠짐" + line)
            for line in b:
                print("   ▲ 좋아짐" + line)
            for line in ch:
                print("   · 변경" + line)
            if not (w or b or ch):
                print("   = 기준값과 동일")
            worsened += bool(w)
    if not cases:
        print("선택된 현장이 0곳입니다.")
    elif not executed:
        print("선택된 현장을 모두 건너뛰었습니다.")
    if a.save and results:
        base.update(results)
        json.dump(base, open(BASE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("기준값 저장:", BASE)
    print_summary(executed, skipped, failed, worsened)
    sys.exit(1 if failed or worsened or not executed else 0)
