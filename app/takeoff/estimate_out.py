"""견적서 초안 만들기 (v43 1차).

이미 만들어진 결과 엑셀(`<이름>_창호물량.xlsx`)을 읽어 `<이름>_견적서_초안.xlsx` 를 쓴다.
수량은 다시 계산하지 않는다. 결과 엑셀에 적힌 값과 표시 글만 옮긴다.

  ① plan_rows(src)          : 어떤 줄을 견적서 본문(공종별)에, 어떤 것을 확인 필요 목록에 실을지 정한다.
  ② write_estimate(plan, …) : 회사 `견적서양식`(한 시트: 갑지 + 내역)의 칸 배치로 엑셀을 쓴다.
  build_estimate(src_xlsx, out_xlsx=None, rules=None) : ①+② 와 파일 이름 정하기(덮어쓰지 않음), 임시 파일 바꿔치기.

명령줄: python app/takeoff/estimate_out.py <결과 엑셀> [출력 경로]

원칙 (docs/조사_견적서양식_2026-12-04.md 8절, docs/검토_2026-12-04_견적서출력.md):
- 단가는 비운다. 사람이 넣는 곳은 내역의 I열(합계 단가) 한 곳이다. 재료비·노무비 단가는 I열 × 비율 수식.
- 재료비율 초기값은 65%. 공과잡비율·안전관리비율·단수조정 단위의 기본값은 빈칸이다.
- 수량 또는 단가가 빈 줄은 금액이 빈칸이고, 공종에 빈 줄이 하나라도 있으면 소계·갑지 합계도 빈칸이다(0 을 보이지 않는다).
- 수량을 프로그램이 확신하지 못한 줄은 D열(수량)을 비우고 비고에 이유와 프로그램 값을 남긴다.
- 후보·근거만 있는 것은 본문에 넣지 않고 '확인 필요 목록' 시트에만 둔다.
- 회사·발주처 이름, 금액, 단가는 이 코드에 넣지 않는다.
"""
import datetime
import json
import math
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field

import openpyxl

try:
    from .notices import (ROW_STATE, SIZE, ask_list, blank_caulk, blank_sheet, caulk_blank, code_list, cut_head, cut_list, fill_head, fill_kinds, fill_notes, mixed_head, no_sheet,
                          nosize_list, ply_caulk, row_groups, sheet_facts, total, unread_glass, win_list)
    from . import xlsx_text  # noqa: F401  (제어 글자 거르기)
    from . import pieces as P
except ImportError:          # python app/takeoff/estimate_out.py 로 혼자 실행할 때
    from notices import (ROW_STATE, SIZE, ask_list, blank_caulk, blank_sheet, caulk_blank, code_list, cut_head, cut_list, fill_head, fill_kinds, fill_notes, mixed_head, no_sheet,
                         nosize_list, ply_caulk, row_groups, sheet_facts, total, unread_glass, win_list)
    import xlsx_text  # noqa: F401
    import pieces as P


HERE = os.path.dirname(os.path.abspath(__file__))
RULES_PATH = os.path.join(os.path.dirname(HERE), "rules.json")

DEFAULTS = {
    "재료비율": 65,            # 재료비 비율(%). None = 아직 안 정함(재료비·노무비 칸과 안전관리비가 빈칸)
    "공과잡비율": None,        # % (재료비+노무비 기준). None = 안 정함, 0 = 미적용
    "안전관리비율": None,      # % (노무비 기준)
    "단수조정단위": None,      # 원. 예 10000 이면 만원 아래를 버림. None = 안 정함, 0 = 미적용
    "유리코킹_계상": None,     # '별도' / '포함' / None(미정). 미정이면 갑지 최종 합계를 보류(질문모음 67)
    "참고값_글": "비율은 회사마다 다르니 직접 넣는다",
}

SEP = "·"           # 여러 동 현장의 부호 구분('1동·PW-1'), takeoff/buildings.py 와 같다
SECTIONS = ["창호공사", "금속공사", "유리공사"]
GLASS_NOTE = "창호 단가 포함 여부 미정(질문모음 67)"
ESTIMATE_BASIS = re.compile(r"자료 추정 기준\((?:[^()]|\([^()]*\))*\)")
# v47: 사용자에게 확인받은 기준(날짜). 자료 추정 기준 줄로 세지 않고(수량 상태를 '확인'으로 올리지 않음) 비고에 날짜만 남긴다
USER_CONFIRMED = re.compile(r"사용자 확정\((\d{4}-\d{2}-\d{2})\)")
# v47: 결과 엑셀 파생물량 시트의 '※ [줄 이름] 글' 줄 — 그 유리·코킹 줄에 붙는 표시(강화도어 유리 뺌, 문 유리 포함 등)
LINE_NOTE = re.compile(r"^※\s*\[([^\]]+)\]\s*(.+)$")
# v58: 유리_확인자리 판정 근거의 유리주위코킹 표시(tempered_glass._caulk58). v63: '유리주위코킹 미산출' 글은 문짝을 뺀 부호에만 붙어
# 실제보다 훨씬 적게 세므로 여기서 세지 않는다. 파생물량_부호별에서 유리 면적은 있는데 코킹 칸이 빈 부호를 센다(notices.caulk_blank)
GLASS_CAULK_MARKS = ("문짝분 코킹 차감 보류", "차감량이 산출량보다 커서 계산 보류")
DOOR_UNPLACED = "평면도 문 자리는 대조하지 않음"      # v63 ②: 큰 틀 문짝으로 확정한 철물 줄의 근거에 적힌 글

# ---------------------------------------------------------------- 결과 엑셀 읽기


def _s(v):
    return "" if v is None else str(v).strip()


def _basis(record):
    return list(dict.fromkeys(note for value in record.values() if isinstance(value, str)
                             for note in ESTIMATE_BASIS.findall(value)))


def _hardware_key(name):
    return re.sub(r"\s+", "", name).casefold()


def _num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None


def read_result(path):
    """결과 엑셀의 필요한 시트를 {시트: [dict, …]} 로 읽는다(첫 줄 = 머리글). 없는 시트는 빈 목록."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = {"_path": path}
    try:
        for sn in wb.sheetnames:
            rows = [tuple(r) for r in wb[sn].iter_rows(values_only=True)]
            if sn in ("확인사항",):
                out[sn] = [_s(r[0]) for r in rows if r and r[0] is not None]
                continue
            if sn == "정보":
                out[sn] = {_s(r[0]): _s(r[1]) if len(r) > 1 else "" for r in rows if r and r[0] is not None}
                continue
            if not rows:
                out[sn] = []
                continue
            head = [_s(h) for h in rows[0]]
            recs = []
            for i, r in enumerate(rows[1:], start=2):
                if not r or all(v is None for v in r):
                    continue
                d = {head[k]: r[k] for k in range(min(len(head), len(r))) if head[k]}
                d["_row"] = i
                recs.append(d)
            out[sn] = recs
    finally:
        wb.close()
    return out


# ---------------------------------------------------------------- 표시 글 분류
# 분류: 보류 = 수량 자체가 미정(D열 비움) / 확인 = 수량은 확정, 다른 정보가 미정(수량 싣고 비고) / 정보 = 근거 설명(비고에 안 씀)
# 표시 글 목록과 분류 이유: docs/조사_견적서양식_2026-12-04/표시글_분류.md. 애매한 것은 보류 쪽으로.
WIN_RULES = [
    # (정규식, 분류, 비고에 쓸 짧은 글)
    (r"잠정\s*\d+\s*개", "보류", "잠정 수량(꺾인 커튼월, 한 짝의 여러 면인지 미확인)"),
    (r"세대 타입 평면도 기준, 확인 필요", "보류", "세대 타입 평면도로 세대수를 곱한 수량"),
    (r"부호를 잘못 적은 것으로 의심됨", "확인", "부호를 잘못 적은 것으로 의심되는 자리 있음(수량은 찍힌 부호대로)"),
    (r"일람표 부호 오기로 보임", "확인", "일람표에 없는 부호에 방화문 칸의 크기를 씀(부호 오기인지 확인)"),
    (r"크기별 배분 보류", "확인", "같은 부호가 크기 여러 가지 — 평면도 자리를 한 줄에 모두 셈(크기 확인)"),
    (r"면적·유리 면적 빈칸, 도면에서 확인", "확인", "크기를 창 선 길이로 바로잡아 면적·유리 비움(수량만 실음)"),
    # v68 크기부호: 세대수를 각층 평면도의 세대형 표기로 센 수량은 싣고 비고에, 못 정한 것은 비운다
    (r"세대 평면도 부호 × 세대수 = \d+개(?: \([^()]*\))? \(확인 필요\)", "확인", "단위세대 평면도 부호 × 세대수(세대수는 각층 평면도 표기로 셈)"),
    (r"평면도 표기 \S+ 를 같은 부호로 보임", "확인", "평면도 표기가 일람표와 조금 다른 부호를 같은 것으로 봄"),
    (r"기본형·확장형이 다름", "보류", "기본형·확장형의 수가 다름"),
    (r"평면도에 부호 없음(?! — 창이 더)|평면도 미표기", "보류", "평면도에 부호 없음(일람표·문 번호 목록 수량, 질문모음 59)"),
    (r"문 일람표의 줄 수로 낸 수량", "보류", "평면도에서 다시 세지 않은 문 번호 목록 수량"),
    (r"층별 적용 확인", "보류", "층별 적용 확인 필요"),
    (r"일람표 위치는 .{0,20}뿐인데 평면도에는", "보류", "일람표 위치와 평면도 층이 다름(어느 층에 있는지 미정)"),
    (r"부호 중복이라 평면도 태그", "보류", "부호 중복이라 평면도 태그를 나눌 수 없음"),
    (r"입면도 후보 수로 채택", "보류", "입면도 후보 수로 정한 수량"),
    (r"두 번째 집계 \d+ ≠ 채택", "보류", "다시 센 수와 채택 수가 다름"),
    (r"공동 개수일 수 있음", "보류", "한 칸의 개소가 여러 부호 공동일 수 있음"),
    (r"다른 크기로 (여러 번|두 번)", "보류", "같은 부호가 다른 크기로 여러 번(어느 크기의 수량인지 미정)"),
    (r"일람표에 없는 부호", "보류", "일람표에 없는 부호(일람표 누락인지 미확인)"),
    (r"수량 근거: 수량 없음|어디에도 수량 없음", "보류", "수량 없음"),
    # 수량은 확정, 다른 정보 미정
    (r"사람이 볼 것: 묶음선 갈래", "확인", "묶음선 갈래 끝과 그림·일람표가 다름(창호물량 근거 칸)"),
    (r"일람표 \d+개소와 다름|불일치", "확인", "일람표 개수와 다름(수량은 평면도 기준)"),
    (r"층별 수량 확인 필요", "확인", "층별 개수가 일람표와 다름"),
    # x_h: 일람표 해당층 일부에 평면도 부호가 없다는 표시(수량은 평면도 집계 그대로)
    (r"평면도에 부호 없음 — 창이 더 있을 수 있음", "확인", "일람표 해당층 일부에 평면도 부호 없음(창이 더 있을 수 있음)"),
    (r"창 그림으로 셈\(이미 더함", "확인", "평면도에 부호가 없는 자리를 창 그림으로 셈"),
    (r"사람이 볼 것: 입면도 후보", "확인", "입면도 후보 수가 채택 수와 다름"),
    (r"일람표 \S+ 표기 오류 의심", "확인", "일람표 개수 표기 오류 의심(평면도·입면도 같음)"),
    (r"층 표기 다름", "확인", "일람표와 평면도의 층 표기가 다름"),
    (r"확인 위치:", "확인", "다른 부호 자리일 수 있는 곳 있음"),
    (r"일람표 층별 수량표 판독 확인|어느 부호의 것인지 정하지 못함", "확인", "일람표 층별 수량표 판독 확인"),
    (r"계단 모양 커튼월", "확인", "계단 모양 커튼월: 띠별 크기(질문모음 57)"),
    (r"일부만 반영", "확인", "규격 일부만 반영(떨어진 창틀 조각, 질문모음 58)"),
    (r"그림 비례로 높이 \S+ 추정", "확인", "높이를 그림 비례로 추정"),
    (r"글과 그림이 \S+ 넘게 다름", "확인", "글로 적힌 규격과 그림 치수가 다름"),
    (r"끝자리가 \S+ 단위가 아님", "확인", "치수 끝자리 확인"),
    (r"치수 자동인식 실패", "확인", "치수 자동인식 실패"),
    (r"같은 크기로 봄 \(확인 필요\)", "확인", "옆 태그와 같은 크기로 봄"),
    (r"맞는 치수가 없음", "확인", "창틀에 맞는 치수 없음(가장 가까운 치수)"),
    (r"합을 폭으로 확정하지 않음", "확인", "가로 치수 합을 폭으로 확정하지 않음"),
    (r"치수 없는 틈은 더하지 않음 → 확인", "확인", "치수 없는 틈 제외"),
    # v59 (나): 창틀 없는 구간(X표)을 뺀 조각 / 빼지 않은 X표 충돌
    (r"창틀 없는 구간\(X표\) [\d,·]+ 제외", "확인",
     "창틀 없는 구간(X표) 제외(평면도에서 벽·기둥 확인), 창호주위코킹·충전은 제외 전 총폭 기준이라 과다 가능"),
    (r"X표 구간에 유리 기호/고정 표시/재료 글이 있음", "확인", "X표 구간에 유리 기호/고정 표시/재료 글이 있음(창 크기에 포함), 확인"),
    (r"창틀 없는 구간 후보, 치수 합 불일치", "확인", "창틀 없는 구간 후보, 치수 합 불일치 — 확인(조각 규격 안 냄)"),   # v59 보완 3
    # v60 (나)12·13·14
    (r"X표 구간을 빼지 않음\(부호·지시선·같은 줄 판독 문제\)", "확인", "X표 구간을 빼지 않음(부호·지시선·같은 줄 판독 문제, 창 크기에 포함), 확인"),
    (r"창틀 없는 구간 후보 — 확인", "확인", "창틀 없는 구간 후보 — 확인(치수 묶음 문제·합 불일치, 조각 규격 안 냄)"),
    (r"이어 그린 조각 후보 — 확인", "확인", "이어 그린 조각 후보 — 확인(조각 규격 안 냄)"),
    (r"이어 그린 조각 [\d,]+ 을 한 번만 셈\(확인\)", "확인", "이어 그린 조각을 한 번만 셈(확인)"),
    # v60 보완 1: 조각 규격 메모(pieces.MARK_FL)의 'X표 구간 제외는 일람표 그림 판독(평면도 확인 필요, …)' 은 X표 구간 면적 판독의 확인이다.
    # 창호 개수(평면도에서 센 값)는 그대로 싣고 확인 표시만(미분류 '확인 필요' 보류 규칙에 걸리지 않게 이 글만 명시)
    (r"X표 구간 제외는 일람표 그림 판독\(평면도 확인 필요", "확인", "X표 구간 제외는 일람표 그림 판독(평면도 확인 필요)"),
    # 정보(근거 설명): 비고에 쓰지 않음
    (r"여러 층에 걸친 창|다층 연속|한 덩어리 커튼월", "정보", "여러 층에 걸친 창(층마다 세지 않음)"),
]
# v68 p7(size_b68): 크기를 다시 보라는 글은 수량을 싣고 비고에 '확인'
WIN_RULES += [
    (r"폭을 확정하지 말고 평면도에서 확인", "확인", "폭 확인(치수는 한 짝, 창틀은 더 넓게 그려짐)"),
    (r"실제 폭은 평면도에서 확인", "확인", "양여닫이 주석과 그림 폭이 다름"),
    (r"층마다 높이가 다르다고 적힘", "확인", "층별 높이 확인"),
    (r"벽 속 자리일 수 있음", "확인", "자동문 빈자리 포함 여부 확인"),
    (r"셔터 가이드 [\d,]+×2 는 폭에서 뺌", "확인", "셔터 가이드 제외 폭, 높이(셔터 상자) 확인"),
    (r"띄어 그림, 일람표 2개소와 맞음", "확인", "띄어 그린 같은 틀: 한 틀 크기"),
    (r"나눠 씀: 부호가 적힌 토막", "확인", "한 그림을 나눠 쓰는 부호: 토막 크기"),
    (r"그대로, 면적 과다 가능", "확인", "창틀 없는 자리를 빼지 않음, 면적 과다 가능"),
    (r"조각 경계 \d+곳은 치수 글이 없어", "확인", "창틀 선으로 잰 조각 확인"),
    (r"안에 따로 세는 부호 \d+곳", "확인", "별도 부호와 면적 겹침, 확인"),
    (r"아래틀 끝과 폭 치수 경계 차이", "확인", "아래틀 끝과 폭 치수 차이 확인"),
]
# v68 n7: 크기부호의 세대 창(takeoff/sizecode.py) — 수량을 비운 까닭을 그대로 적는다
WIN_RULES += [
    (r"세대수를 (?:도면 글로 못 정함|정할 수 없음)", "보류", "단위평면도의 세대 창: 세대수를 정하지 못함"),
    (r"세대 평면도 몫\(.*과 겹치는지 확인", "보류", "층 평면도와 세대 평면도에 모두 찍힘(겹침 확인)"),
]
# v68 n14: 조각 규격 보류·중단 글은 수량을 싣고 비고에
WIN_RULES += [
    (r"조각 규격·면적·유리를 보류", "확인", "조각 폭이 크기와 안 맞아 면적·유리 비움(수량만 실음)"),
    (r"조각 규격 계산이 멈춤", "확인", "조각 규격 계산이 멈춤: 면적은 폭×높이"),
]
WIN_RULES = [(re.compile(a), b, c) for a, b, c in WIN_RULES]
# v68 n14: 확정처럼 보이던 줄의 확인 표시. rules.json "견적서"."확인표시보강" 을 false 로 하면 붙이지 않는다
LINK_RULES = [(re.compile(a), b) for a, b in (
    (r"숫자가 같고 종류 글만 다름\) → 같은 부호로 셈", "평면도의 다른 부호 표기를 이어 셈"),
    (r"가지 번호 표기가 다름; .{0,40}?→ 확인", "가지 번호 표기가 다른 부호를 이어 셈"),
)]
SPLIT_FAIL_RX = re.compile(r"같은 부호 (\S{1,40}) 의 다른 크기[^;¦]{0,80}?크기별로 나누지 못")
SPLIT_FAIL_SAY = "같은 부호의 다른 크기를 나누지 못해 이 줄에 모두 셈(크기별 개수 확인)"
SHUTTER_NOCHECK = "평면도 위치는 대조하지 않음"


def classify_window(texts, qty, cv=None):
    """창호 한 부호의 표시 글들 → (상태, 보류 이유들, 확인 글들).
    상태: '보류'(수량 비움) / '확인'(수량 싣고 비고) / '확정'."""
    hold, check = [], []
    blob = " ¦ ".join(t for t in texts if t)
    # 초안에서만 교차검증 행을 넘긴다(해당 행이 없으면 빈 사전). 방충망의 기존 분류는 그대로 둔다.
    review = _quantity_review(blob, cv) if cv is not None else ""
    if review:
        hold.append(review)    # 확인 글이 같은 구간에 있어도 이 수량은 보류
    for rx, cls, label in WIN_RULES:
        if rx.search(blob):
            if review and label == "일람표 개수와 다름(수량은 평면도 기준)":
                continue       # 위에서 두 수를 적었다. 스위치에 따라 채택 수도 달라진다.
            if cls == "보류" and label not in hold:
                hold.append(label)
            elif cls == "확인" and label not in check:
                check.append(label)
    # 규칙에 안 걸렸지만 '확인 필요' 낱말이 남아 있는 글: 애매하면 보류 쪽
    for t in texts:
        for seg in re.split(r"\s*;\s*|\s*\|\s*", t or ""):
            if review and ("묶음선으로 창 여러 개를 가리킴" in seg or seg.startswith("확인 필요)")):
                continue       # 묶음선의 긴 글과 옛 근거 끝의 '확인 필요)'를 잘라서 중복 표시하지 않는다.
            if "확인 필요" in seg and not any(rx.search(seg) for rx, _, _ in WIN_RULES):
                lab = "확인 필요 표시(분류표에 없는 글): " + seg[:60]
                if lab not in hold:
                    hold.append(lab)
    # 다층 연속창에서 '평면도 층마다 같은 개수 N, 입면도 N개' 처럼 두 근거가 같은 수를 가리키면 입면도 보류를 풀어 준다(L현장 AW-23)
    m = re.search(r"같은 개수\((\d+)\)로 반복 표기, 입면도 (\d+)개 채택", blob)
    if m and m.group(1) == m.group(2) and "입면도 후보 수로 정한 수량" in hold:
        hold.remove("입면도 후보 수로 정한 수량")
        check.append("다층 연속창: 평면도 층마다 같은 개수와 입면도 수가 같음(별도 검산 없음)")
    if qty is None and not hold:
        hold.append("수량 없음")
    st = "보류" if hold else ("확인" if check else "확정")
    return st, hold, check


# ---------------------------------------------------------------- v67 (d): 수량 칸 채우기·계상 초기값
# 수량이 정말 미정인 줄(후보·추정·어느 것인지 모름)은 그대로 비우고, 프로그램이 낸 수량은 하나인데 '다른 근거와 맞춰 보지 못했다'
# 는 표시만 붙은 줄은 수량을 싣고 표시를 남긴다. rules.json "견적서"."수량채움" 을 false 로 하면 v66 과 같다.
FILL_DOOR = "평면도에서 다시 세지 않은 문 번호 목록 수량"
FILL_NOPLAN = "평면도에 부호 없음(일람표·문 번호 목록 수량, 질문모음 59)"
FILL_NOSCHED = "일람표에 없는 부호(일람표 누락인지 미확인)"
FILL_UNIT = "세대 타입 평면도로 세대수를 곱한 수량"
FILL_RECOUNT = "다시 센 수와 채택 수가 다름"
FILL_FIG = "층 평면도 창 그림으로 센 수량"
FILL_UNITPLAN = "단위세대 평면도에 부호가 있는 문의 일람표 개수"
UNIT_PLAN_NOTE = "층 평면도에는 부호가 없고 단위세대 평면도에 부호가 있음"      # takeoff/sheets67.UNIT_NOTE 와 같은 글
FILL_SAY = {
    FILL_DOOR: "문일람표 개소로 낸 수량(평면도에서 다시 세지 않음)",
    FILL_NOPLAN: "평면도에서 못 찾아 일람표 개수로 냄 — 평면도 확인 필요",
    FILL_NOSCHED: "일람표에 없는 부호 — 수량은 평면도에서 센 값(일람표 누락인지 확인)",
    FILL_UNIT: "세대 타입 평면도 수 × 세대수로 낸 수량(세대수 확인)",
    FILL_RECOUNT: "다시 센 수는 층 평면도 몫만(세대 몫을 더하면 채택 수와 같음)",
    FILL_FIG: "층 평면도의 창 그림으로 셈(한 현장에서만 확인한 방법)",
    FILL_UNITPLAN: "단위세대 평면도에 그려진 문(층 평면도에는 부호 없음) — 수량은 일람표 개수, 세대 수와 곱해 맞춰 보지 않음",
}
# 평면도에 부호 글자는 없지만 층 평면도의 창 그림으로 센 줄(갈래 a): 수량 근거 글의 층 합이 줄의 수량과 같을 때 채운다
# 창 그림의 안쪽 괄호는 세대 형 이름에만 쓴다. 닫힌 괄호 밖의 참고 글은 층 합이 아니다.
_FILL_FIG_RX = re.compile(
    r"층 평면도 창 그림 \((?:평면도에 부호 글자는 없고 창 레이어에 일람표 폭 \d+(?:,\d{3})* 에 맞는 창 그림이 층마다 \d+(?:/\d+)*곳, "
    r"세대 형 글자\([^()\r\n]+\) × 형 평면도의 부호 수와 같음; )?"
    r"[1-9]\d*개 층 합 ([1-9]\d*(?:,\d{3})*)(?:; 일람표 (\d+(?:,\d{3})*)개와 다름)?\)"
    r"(?: — 한 현장에서만 확인한 방법)?")
# 창 그림 근거 뒤에 붙을 수 있는 아는 메모: 범례 견본을 뺀 글([...], 어디에 붙든 떼고 본다)과 일람표 그림의 크기 메모뿐이다.
# v67 검토자 r5: 크기 메모는 takeoff/pieces.py·colgap.py 가 실제로 만드는 꼴을 끝까지 맞춘다(뒤에 모르는 글이 붙으면 보류).
# 크기를 못 정한 메모(X표 충돌·치수 합 불일치·기둥 글 보류, 유리를 못 낸 까닭을 옮겨 적은 글)는 자유로운 까닭 글이 들어 있어 넣지 않는다 → 보류(v66 과 같게 빈칸)
_FIG_LEGEND_RX = re.compile(r";? \[범례 표 안의 견본 부호 [1-9]\d*개는 세지 않음\]")


def _fig_memo_atoms():
    e, U = re.escape, P.USER_DATE
    n, a = r"\d[\d,]*", r"\d+\.\d{4}"
    code = r"[A-Za-z0-9가-힣\-·()]{1,20}"
    ns = rf"{n}(?:·{n})*"
    spec = r"\d+\*\d+(?:\+\d+\*\d+)*"
    off = e(". (rules '조각규격'.'면적' 꺼짐: 면적은 W×H)")
    ck = e("코킹 길이는 W×H 기준이라 실제와 다름, 확인")                     # derived.caulk_words 가 조각 둘레로 낸 부호의 이 글을 바꾼다
    ck_pc = (e("창호주위코킹·충전은 ") + "(?:조각마다의 둘레|계단 모양 겉 둘레) " + r"\d[\d,]*\.\d\dm/개" + e(" 로 냄(파생물량_부호별), ")
             + "(?:" + e("유리주위코킹은 그림의 유리 칸 기준") + "|" + e("유리주위코킹은 유리 칸을 못 읽어 빈칸(확인)") + ")")
    cks = f"(?:{ck}|{ck_pc})"
    pc = e(f"조각 규격 창: 유리 면적은 조각 합 사용(사용자 확정 {U}), ")
    warn = (rf"(?:{e('조각 규격 창: 유리 면적·코킹 길이는 W×H 기준이라 실제와 다름, 확인')}|{e('조각 규격 창: 유리 면적은 W×H 기준이라 실제와 다름, 확인. ')}{ck_pc}|{pc}{cks})")
    src = (e("일람표 그림의 단이 진 띠(띠마다 창틀 위·아래 끝에 맞춰 적힌 세로 치수가 다름)")
           + "|" + e("일람표 그림의 계단 모양 띠(띠마다 창틀 높이가 다름, 모든 띠의 창틀 높이를 읽음)")
           + "|" + e("일람표 그림의 세로 치수 사슬에서 창틀이 그려진 조각(창틀·글이 없는 띠 ") + rf"\d+곳 합 {n}" + e(" 은 뺌. 그림 판독, 자료 추정 기준)")
           + "|" + e("일람표 그림에서 빈 구간(") + rf"{n}mm(?:, {n}mm)*" + e(", 창틀 없음)을 두고 떨어진 같은 폭의 창틀 조각"))
    plain = (rf"조각 규격 칸: {spec} — (?:{src}){e('. ' + P.MARK)}"
             rf"(?:{e('. 조각 합 면적(산출기준 3절) ')}{a}㎡/개\((?:W×H {a}㎡ 아님|W×H 는 폭 또는 높이가 비어 계산 못 함)\){e('. ')}{warn}|{off})")
    same = rf"\d+째 줄 끝과 \d+째 줄 처음의 구간 {n}: " + e("같은 그림을 두 번 놓은 것(블록 안 같은 자리), 폭에 한 번만 셈")
    once = e("일람표 그림의 ") + same                                          # X표로 뺀 구간이 없는 창에 혼자 붙는 꼴
    dup = ("(?:" + e("그림 줄 끝 너머에 이어 그린 조각 ") + ns + e(" 은 다른 그림 줄의 첫(끝) 조각과 같은 값이라 한 번만 셈(총폭에도 없음)")
           + rf"|{same}"
           + rf"|이어 그린 조각 {n} 을 한 번만 셈\(확인\): 그림 줄 끝 전체 치수 {n} 바로 바깥의 {n} 과 (?:다음|앞) 그림 줄 (?:첫|끝) 부분 치수 {n}"
             rf"\(전체 치수 {n} 안\)이 창틀 높이 {n}·유리 표시가 같고 두 칸 (?:왼쪽|오른쪽) 변에 모서리 각도 글이 있음 — 두 칸이 서로 다른 창이면 폭 \+{n}, 면적 \+\d+\.\d\d㎡/개)")
    whole = (rf"일람표 전개 총폭 {n}\. (?:다른 부호 {code}\({n}×{n}, 따로 셈\)의 문 자리|창틀 없는 구간\((?:기둥 글|X표|표시 없음)\)) "
             rf"{ns} 제외, 창호 유효 폭 합 {n} \(일람표 그림 기준\. (?:그 문이 이 창 가운데 문인지 평면도에서 볼 것|평면도에서 벽·기둥인지 확인)\)"
             rf"(?:{e(' — ' + chr(39) + 'rules 조각규격.면적' + chr(39) + ' 꺼짐: 창호 면적은 제외 전 총폭(W×H) 기준, 제외는 조각 규격 칸 표시만')})?(?:; {dup})?")
    door_src = e(P.FL_SRC_DOOR).replace(e("{}"), code)
    final = (rf"(?:{warn}|조각 규격 창: 유리 면적은 조각 합(?:에서 확인된 문짝 유리 \d+\.\d\d㎡ 를 뺀 값\(조각 합산은 사용자 확정 {e(U)}, 문짝은 유리문_유리 시트\)"
             rf"|\(조각 합산은 사용자 확정 {e(U)}\)), {cks}"
             rf"|{e('조각 규격 창: 창호 면적은 조각 합, 유리 면적 미산출(')}(?:X표 충돌 구간의 재료 미확인|유리 범위 미확인){e('), ')}{cks})")
    frameless = (rf"조각 규격 칸: {spec} — (?:{e(P.FL_SRC)}{e('. ' + P.MARK_FL)}|{e(P.FL_SRC_COL)}{e('. ' + P.MARK_FL_COL)}|{e(P.FL_SRC_BLANK)}{e('. ' + P.MARK_FL_BLANK)}|{door_src}{e('. ' + P.MARK_FL_DOOR)})"
                 rf"(?:{e('. 조각 합 면적(산출기준 3절) ')}{a}㎡/개\(W×H {a}㎡ 아님\){e('. ')}{final}|{off})")
    blank = (rf"일람표 그림의 가로 치수 구간 {n}(?:×\d+)?(?:·{n}(?:×\d+)?)* " + e("에는 창틀 선·유리(고정) 표시·하위 치수가 없음(합 ")
             + rf"{n}, 높이 {n} 이면 \d+\.\d\d㎡/개\): " + e("기둥·벽 자리일 수 있으나 일람표에 글·X표가 없어 빼지 않음 → 폭은 총폭 그대로, 평면도에서 볼 것"))
    return (plain, whole, frameless, blank, once)


_FIG_MEMO_RX = re.compile("(?:; (?:" + "|".join(_fig_memo_atoms()) + "))+")
_FIG_QTY_SAY_RX = re.compile(r"수량|창 수|개수|층별|층 누락|몇 개|개인지|보류|아닐 수")


def _fig_tail_ok(tail):
    tail = _FIG_LEGEND_RX.sub("", tail)
    return not tail or bool(_FIG_MEMO_RX.fullmatch(tail)) and not _FIG_QTY_SAY_RX.search(tail)


_FILL_UNIT_RX = re.compile(r"수량 근거: 세대 (\d+)×(\d+)개=(\d+)(?: \+ 층 평면도 (\d+)개)? \(세대 타입 평면도 기준, 확인 필요\)")
_FILL_RECOUNT_RX = re.compile(r"두 번째 집계 (\d+) ≠ 채택 (\d+)")
NOPLAN_NOTE = "평면도에서 못 찾아 일람표 개수로 냄"      # 평면도에 부호가 없어 일람표 개수로 낸 창의 메모(창호물량 시트)
_NOPLAN_RX = re.compile(r"평면도에 부호 없음(?! — 창이 더)|평면도 미표기|" + NOPLAN_NOTE)
_DOORLIST_RX = re.compile(r"문 일람표의 줄 수로 낸 수량")
# 일람표에 적힌 개수나 평면도에서 센 수가 아니라 짐작으로 얻은 수량이라는 글: 하나라도 있으면 어느 줄도 채우지 않는다
_FILL_GUESS_RX = re.compile(r"옆 표|옆 태그|입면도 모양 일치|부호 중복|공동 개수")
GLASS_NOTE_SET = "유리·코킹 계상 '{0}'(초기값: 자료 추정 기준, 갑지 C20 에서 바꿈)"


def fill_on(rules):
    return bool((rules or {}).get("수량채움"))


def glass_note(rules):
    """유리·코킹 줄의 비고 글. 계상이 정해져 있으면(초기값 '별도') '미정' 이라고 적지 않는다."""
    v = _s((rules or {}).get("유리코킹_계상"))
    return GLASS_NOTE_SET.format(v) if v in ("별도", "포함") else GLASS_NOTE


def _figure_sum(memo, qty, blob):
    """초안과 현장 비율에서 같은 창 그림 근거를 쓴다. 수량과 맞는 마지막 근거만 인정한다."""
    if memo.count("수량 근거: 층 평면도 창 그림 (") != 1:
        return None
    seg = memo.rpartition("수량 근거:")[2].strip()
    m = _FILL_FIG_RX.match(seg)
    if not m or not _fig_tail_ok(seg[m.end():]) or not _pos(qty) or qty != int(qty) or _UNIT_ANY_RX.search(blob):
        return None
    # 글을 정수로 바꾸지 않아 비정상적으로 긴 숫자도 예외 없이 보류한다.
    return m if str(int(qty)) == m.group(1).replace(",", "") else None


def noplan_share_ok(win, cv, rules):
    """평면도에 부호가 없는 창호가 현장의 절반(한도) 이상이면 설계에서 빠진 것이 아니라 평면도를 못 읽은 것으로 보고 일람표 개수로 채우지 않는다."""
    lim = (rules or {}).get("수량채움_평면도없음_한도")
    lim = 0.5 if not isinstance(lim, (int, float)) or isinstance(lim, bool) else lim
    n = tot = plan = 0
    for r in win:      # 줄마다 수량 칸을 정할 때 보는 다섯 글 모두에서 찾는다. 문 번호 목록의 문은 평면도에서 세지 않는 것이 보통이라 비율에서 뺀다
        texts = _win_texts(r, cv)
        blob = " ¦ ".join(texts)
        if _DOORLIST_RX.search(blob):
            continue
        tot += 1
        qty = _num(r.get("수량(계)"))
        valid = _pos(qty) and not _FILL_GUESS_RX.search(blob)
        fig = valid and bool(_figure_sum(texts[0], qty, blob))
        no = bool(_NOPLAN_RX.search(blob)) and not fig
        n += no
        if fig or (valid and not no and _PLAN_RX.search(blob)):
            plan += 1
    return bool(tot) and n < lim * tot and (not n or plan > 0)      # 평면도에서 센 줄이 하나도 없는 현장은 평면도를 못 읽은 것이다


_PLAN_RX = re.compile(
    r"수량 근거: (?:평면도|일람표=평면도)|층 평면도 [1-9]\d*개|(?:^|¦ )일치(?: ¦|$)"
    r"|수량 근거: 다층 연속창호: 평면도 [1-9]\d*개 층에 같은 개수\(([1-9]\d*)\)로 반복 표기, 입면도 \1개 채택")
_UNIT_ANY_RX = re.compile(r"세대\s?(?:\([^)]{0,12}\))?\s?당?\s?\d+\s?[×xX*]\s?\d+")      # 세대 타입 수 × 세대수(적는 꼴이 달라도)


def _pos(q):
    """0 보다 큰 수인가(참·거짓, 글자, 빈 값은 아니다)."""
    return isinstance(q, (int, float)) and not isinstance(q, bool) and q > 0 and math.isfinite(q)


def _win_texts(r, cv):
    """창호 한 줄의 표시 글 다섯(창호물량 메모, 교차검증의 판정·채택 근거·메모·검산)."""
    c2 = (cv or {}).get(_s(r.get("부호"))) or {}
    return [_s(r.get("메모")), _s(c2.get("판정")), _s(c2.get("채택 근거")), _s(c2.get("메모")), _s(c2.get("검산"))]


def fill_release(texts, qty, st, hold, check, noplan_ok=True):
    """보류 줄 가운데 수량을 실어도 되는 줄을 가린다 → (상태, 보류 이유들, 확인 글들).
    보류 이유가 모두 아래 넷 가운데 하나이고 그 근거 글이 끝까지 읽힐 때만 푼다. 하나라도 남으면 그대로 보류."""
    if st != "보류" or not _pos(qty) or not hold:      # 수량이 0·빈 값·글자인 줄은 채우지 않는다
        return st, hold, check
    texts = [t if isinstance(t, str) else "" for t in texts or ()]
    check = check or []
    memo = texts[0] if texts else ""
    blob = " ¦ ".join(t for t in texts if t)
    tail = memo.rpartition("수량 근거:")[2].strip() if "수량 근거:" in memo else None
    if _FILL_GUESS_RX.search(blob):      # 옆 표·옆 태그에서 얻은 변형 부호, 입면도 모양으로 추정한 수, 부호 중복으로 나눈 수, 여러 부호 공동 개수
        return st, hold, check
    said = []
    for lab in hold:
        if lab == FILL_DOOR:
            ok = bool(_DOORLIST_RX.search(blob))      # 문일람표의 줄 수로 냈다는 글이 실제로 있을 때만
        elif lab == FILL_NOPLAN and (m := _figure_sum(memo, qty, blob)):
            # 예전 교차검증의 일람표 채택 글만 있을 때는 일람표 한도를 지킨다.
            ok = ("평면도에 부호 없음 → 층 평면도 창 그림 수 채택" in blob
                  or noplan_ok and "평면도에 부호 없음 → 일람표 수량 채택" in blob)
            if ok:
                said.append(FILL_SAY[FILL_FIG] + (f" — 일람표 개수 {m.group(2)} 와 다름" if m.group(2) else ""))
                continue
        elif lab == FILL_NOPLAN:
            # 일람표에 개수가 적혀 있고 평면도에 같은 부호가 하나도 없는 줄만. 세대 타입 수는 일람표에 적힌 개수가 아니다
            ok = (noplan_ok and tail in ("일람표", "일람표; " + NOPLAN_NOTE) and ("평면도에 부호 없음 → 일람표 수량 채택" in blob or NOPLAN_NOTE in memo)
                  and not _UNIT_ANY_RX.search(blob))
        elif lab == FILL_NOSCHED:
            ok = tail == "평면도 집계" and not _UNIT_ANY_RX.search(blob)
        elif lab == FILL_UNIT:
            m = _FILL_UNIT_RX.search(memo)
            # 층 평면도에서 센 몫이 같이 있는 줄만 채운다(세대 타입 수뿐인 줄·몫이 0 인 줄은 세대수 확인 전이라 그대로 보류)
            ok = bool(m and m.group(4)) and min(int(m.group(1)), int(m.group(2)), int(m.group(4))) > 0 and int(m.group(1)) * int(m.group(2)) == int(m.group(3)) \
                and int(m.group(3)) + int(m.group(4)) == qty
        elif lab == FILL_RECOUNT:
            m, k = _FILL_UNIT_RX.search(memo), _FILL_RECOUNT_RX.search(blob)
            ok = bool(m and k and m.group(4)) and int(m.group(4)) > 0 and int(k.group(1)) == int(m.group(4)) and int(k.group(2)) == qty \
                and int(m.group(3)) + int(m.group(4)) == qty and FILL_UNIT in hold
        else:
            ok = False
        if not ok:
            return st, hold, check
        said.append(FILL_SAY[FILL_UNITPLAN if lab == FILL_NOPLAN and UNIT_PLAN_NOTE in memo else lab])
    return "확인", [], said + [c for c in check if c not in said]


def caulk_label(label, memo):
    """창 줄 비고의 '창호주위코킹·충전은 제외 전 총폭 기준이라 과다 가능' 을, 조각마다 둘레로 낸 부호에서는 그렇게 적는다(글만)."""
    if "과다 가능" in label and "창호주위코킹·충전은 조각마다의 둘레" in (memo or ""):
        return label.replace("창호주위코킹·충전은 제외 전 총폭 기준이라 과다 가능", "창호주위코킹·충전은 조각마다 둘레로 냄")
    return label


def caulk_fl_note(win):
    """창호주위코킹 줄 비고: 벽·기둥 구간을 뺀 부호를 조각마다 둘레로 낸 것과 총폭 그대로인 것으로 갈라 적는다."""
    done, rest = [], []
    for r in win:
        memo = _s(r.get("메모"))
        if re.search(r"창틀 없는 구간\(X표\) [\d,·]+ 제외", memo):
            (done if "창호주위코킹·충전은 조각마다의 둘레" in memo else rest).append(_s(r.get("부호")))
    out = []
    if done:
        out.append(f"벽·기둥 구간을 뺀 부호 {len(done)}개(" + ", ".join(done[:8]) + (" …" if len(done) > 8 else "")
                   + ")는 조각마다 둘레로 셈(자료 추정 기준, 실제 접합부 확인)")
    if rest:
        out.append(f"과다 가능: 창틀 없는 구간(X표)을 창호 면적에서 뺀 부호 {len(rest)}개(" + ", ".join(rest[:8])
                   + (" …" if len(rest) > 8 else "") + ")는 제외 전 총폭 둘레로 셈, 실제 접합부 확인")
    return " / ".join(out) or None


def pane_missing_note(src):
    """유리주위코킹 줄 비고: 유리 면적은 냈으나 유리주위코킹을 못 낸 부호 수와 그 유리 면적(파생물량 ※ 줄에서)."""
    for d in src.get("파생물량", []):
        m = re.match(r"※ \[유리주위코킹 빠짐\] (유리 면적은 냈으나 유리주위코킹을 못 낸 부호 \d+개, 그 유리 [\d,.]+㎡ 몫의 코킹이 유리주위코킹 합계에 없음)", _s(d.get("항목")))
        if m:
            return m.group(1)
    return None


def nosize_note(src):
    """코킹·유리 줄 비고: 크기를 못 읽어 유리·코킹을 못 낸 부호 수와 수량(파생물량 ※ 줄에서)."""
    for d in src.get("파생물량", []):
        m = re.match(r"※ \[크기 빈칸\] 크기\(폭·높이\)를 못 읽어 [^—]*?못 낸 (부호 \d+개\(수량 합 [\d.]+개\))", _s(d.get("항목")))
        if m:
            return f"크기를 못 읽은 {m.group(1)}의 몫은 들어 있지 않음"
    return None


def fill_summary(rows):
    """수량을 채운 줄 수(확인 필요 목록 맨 위에 적을 글). 없으면 None."""
    n = {k: sum(1 for r in rows if r.qty is not None and any(isinstance(x, str) and x.startswith(v) for x in r.notes)) for k, v in FILL_SAY.items() if k != FILL_RECOUNT}
    if not any(n.values()):
        return None
    return ("v67: 앞 버전에서 비워 두던 수량 칸을 채운 줄 — "
            + ", ".join(f"{FILL_SAY[k].split('(')[0].split(' — ')[0]} {v}줄" for k, v in n.items() if v)
            + ". 이 줄들은 합계에 들어간다(연노랑, 비고에 표시). 맞지 않으면 그 줄 수량을 고친다")


def _fmt_num(v):
    if v is None:
        return ""
    return f"{int(v):,}" if float(v).is_integer() else f"{v:,.2f}".rstrip("0").rstrip(".")


def _size_text(w, h):
    w, h = _num(w), _num(h)
    if w is None and h is None:
        return "규격 미상"
    a = f"{int(w)}" if w is not None else "폭 미상"
    b = f"{int(h)}" if h is not None else "높이 미상"
    return f"{a}*{b}"


# ---------------------------------------------------------------- ① 줄 정하기


@dataclass
class Row:
    section: str            # 창호공사 / 금속공사 / 유리공사
    kind: str               # 창호 / 철물 / 코킹 / 금속 / 유리
    name: str
    spec: str
    unit: str
    qty: float | None       # 본문 D열에 실을 수량(보류면 None)
    orig: float | None      # 프로그램 값(원래 수량)
    status: str             # 확정 / 확인 / 보류
    notes: list = field(default_factory=list)   # 비고 글
    src: str = ""           # 원래 시트·부호
    key: str = ""           # 대조용 키(동·부호·규격 등)
    basis: list[str] = field(default_factory=list)

    @property
    def remark(self):
        out = []
        if self.status == "보류":
            out.append("확인 필요: " + " / ".join(self.notes) + (f" / 프로그램 값 {_fmt_num(self.orig)}" if self.orig is not None else " / 프로그램 값 없음"))
        elif self.notes:
            out.append(("확인: " if self.status == "확인" else "") + " / ".join(self.notes))
        if self.basis:
            return " / ".join(self.basis + out)
        return " ".join(out)


@dataclass
class CheckItem:
    group: str              # 본문 수량 미정 / 본문 확인 필요 / 본문 밖 후보
    item: str
    value: str
    reason: str
    origin: str             # 원래 시트·부호·확인자리 번호
    row: Row | None = None  # 본문 줄(있으면)


CANDIDATE_WORDS = re.compile(r"후보|추정|참고|못 찾음|확정 없음|확신 못 함|세지 않음|따로 분류|글자|못 읽은|문 수가 다른|기준층 배수")


def _quantity_review(basis, cv):
    """묶음선·크기 미상 커튼월 확인용. 채택 수량은 원래 두 수 중 어느 쪽도 아닐 수 있다."""
    bracket = "묶음선으로 창 여러 개를 가리킴" in basis
    if not bracket and "일람표에서 크기를 못 읽은 커튼월이 평면도" not in basis:
        return ""

    def count_after(label, end):
        value = basis.partition(label)[2].partition(end)[0]
        return value if value.isdigit() else ""

    plan = _fmt_num(_num(cv.get("평면도 태그 수")))
    sched = _fmt_num(_num(cv.get("일람표 계")))
    if bracket:
        reason = "묶음선이 가리키는 실제 창 수 확인 필요"
        plan = plan or count_after("평면도 부호 수는 ", ";") or count_after("평면도 부호 ", "개")
        sched = sched or count_after("일람표 개수 ", " 로 냄") or count_after("더 많을 수 있음(일람표 ", "개")
    else:
        reason = "일람표에서 크기를 못 읽은 커튼월"
        plan = plan or count_after("반복 표기 합 ", ";") or count_after("평면도 태그 ", "개")
        one = count_after("여러 층에 걸친 창이면 ", "개") or count_after("한 장에 찍힌 ", "곳")
        if one:
            reason += f" — 여러 층에 걸친 창이면 {one}개"
    return f"{reason} (평면도 {plan or '수량 미상'} / 일람표 {sched or '개수 없음'})"


# 파일 이름에도 ')'·', '·';' 가 있을 수 있어, 닫는 괄호는 다음 항목(, ')·말줄임( …)·다음 근거( /)·글 끝 앞에서만 항목 끝으로 본다
_UNREAD_ITEM_RX = re.compile(r"'(.{0,300}?)'\(.{0,300}?\)(?:, (?=')|(?= …| /|$))")


def _same_stair_unread(spec, values):
    """'계단 일부만 읽음' 의 못 읽은 단면도 가운데 이 줄과 같은 계단실 번호가 있는가(제목이 6개를 넘어 잘렸으면 가릴 수 없어 있다고 본다).
    계단실 번호가 없는 줄·제목은 같은 계단인지 알 수 없어 앞과 같이 둔다."""
    try:
        from .metal.dxf_metal import _stair_key
    except ImportError:          # python app/takeoff/estimate_out.py 로 혼자 실행할 때
        from metal.dxf_metal import _stair_key
    mine = _stair_key(spec or "")
    if not mine:
        return False
    for v in values:
        s = _s(v)
        for head in re.finditer(r"못 읽은 계단 단면도 \d+개: ", s):
            # 항목 "'제목'(파일)" 을 차례로 읽는다. 제목·파일 안의 '/'(S=1/50)에서 끊지 않는다
            pos = head.end()
            while m := _UNREAD_ITEM_RX.match(s, pos):
                if "…" in m.group(1) or _stair_key(m.group(1)) == mine:
                    return True
                pos = m.end()
            if pos < len(s) and not s.startswith(" /", pos):      # 말줄임이거나 항목을 끝까지 못 읽은 글: 가릴 수 없음
                return True
    return False


def plan_rows(src, rules=None):
    """결과 엑셀 내용(read_result 의 dict) → {'rows': [Row], 'checks': [CheckItem], 'info': {...}, 'audit': {...}}"""
    rows, checks = [], []
    if rules is None:
        rules = load_rules()
    hardware_names = {_hardware_key(name): label for name, label in (rules.get("철물품명") or {}).items()}
    audit = {"창호": [], "유리": [], "금속": [], "그릴합침": None}
    win = [r for r in src.get("창호물량", []) if _s(r.get("부호")) and _s(r.get("부호")) != "합계"]
    cv = {_s(r.get("부호")): r for r in src.get("교차검증(일람표-평면도)", []) if _s(r.get("부호"))}
    window_sizes = {}
    dup = {_s(r.get("부호")): r for r in src.get("문번호_대조", []) if _s(r.get("처리")) == "비움"}      # v65 나: 창호 부호와 같은 문이라 비운 문 번호 줄

    noplan_ok = noplan_share_ok(win, cv, rules) if fill_on(rules) else True      # v67 (d): 줄마다 다시 세지 않게 한 번만
    mark_on = bool(rules.get("확인표시보강", True))
    split_fail = {m.group(1) for r in win + list(cv.values()) for v in r.values() if isinstance(v, str)
                  for m in SPLIT_FAIL_RX.finditer(v)} if mark_on else set()

    # --- 창호 부호 줄
    for r in win:
        code = _s(r.get("부호"))
        b, c = code.split(SEP, 1) if SEP in code else ("", code)
        qty = _num(r.get("수량(계)"))
        c2 = cv.get(code, {})
        texts = [_s(r.get("메모")), _s(c2.get("판정")), _s(c2.get("채택 근거")), _s(c2.get("메모")), _s(c2.get("검산"))]
        st, hold, check = classify_window([ESTIMATE_BASIS.sub("", t) for t in texts], qty, c2)
        if fill_on(rules):      # v67 (d)
            st, hold, check = fill_release([ESTIMATE_BASIS.sub("", t) for t in texts], qty, st, hold, check, noplan_ok)
            check = [caulk_label(x, texts[0]) for x in check]
        if mark_on:
            said = [lab for rx, lab in LINK_RULES if any(rx.search(t) for t in texts)] + ([SPLIT_FAIL_SAY] if code in split_fail else [])
            check += [x for x in said if x not in check]
            st = "확인" if said and st == "확정" else st
        name = (f"{b} " if b else "") + c + (f" {_s(r.get('명칭'))}" if _s(r.get("명칭")) else "")
        pieces = _s(r.get("조각 규격"))
        size = _size_text(r.get("W(mm)"), r.get("H(mm)"))
        spec = pieces or size
        notes = (hold + check) if st == "보류" else list(check)
        if pieces:
            uc = USER_CONFIRMED.search(_s(r.get("메모")))
            if "창틀 없는 구간(X표)" in _s(r.get("메모")):
                # v60 (다)19: 사용자 확정은 조각 규격 표기·면적 합산 방식까지. X표 구간 제외는 일람표 그림 판독
                # X표 구간 제외가 일람표 그림 판독이라는 글은 WIN_RULES(확인)가 이미 비고에 적는다
                notes.append("조각 규격(창틀 없는 구간 제외)" + (f" — 조각 규격·면적 합산은 사용자 확정({uc.group(1)})" if uc else ""))
            else:
                notes.append("조각 규격(빈 구간 제외)" + (f" — 사용자 확정({uc.group(1)})" if uc else ""))
        if "미상" in spec and st != "보류":
            notes.append("규격: 읽은 치수만 적음")
            st = "확인"
        row = Row("창호공사", "창호", name, spec, "EA", None if st == "보류" else qty, qty, st, notes,
                  src=f"창호물량 {code}", key=f"{b}|{c}|{spec}", basis=_basis(r))
        window_sizes[id(row)] = size
        if qty is None and code in dup:      # 참조 부호 줄에 들어 있는 문: 본문에 싣지 않고 목록에만
            checks.append(CheckItem("본문 밖 후보", f"중복 제외: 창호 {name} [{spec}]", _fmt_num(_num(dup[code].get("뺀 수량"))),
                                    _s(dup[code].get("메모")), f"문번호_대조 {_s(dup[code].get('문 번호'))}"))
            continue
        if qty == 0:      # 도면에 0개로 적힌 부호(옆 표 '0개소' 등): 본문에 싣지 않고 목록에만
            checks.append(CheckItem("본문 밖 후보", f"창호 {name} [{spec}]", "0",
                                    "도면 수량 0개(본문에 싣지 않음)" + (": " + " / ".join(notes) if notes else ""), f"창호물량 {code}"))
            audit["창호"].append((code, qty, row))
            continue
        rows.append(row)
        audit["창호"].append((code, qty, row))

    # --- 외부그릴창(금속물량 '창호 연계 금속')과 AG 부호: 같은 물건인지 크기·수량으로 확인
    metal = src.get("금속물량", [])
    grill = [m for m in metal if "외부그릴창" in _s(m.get("항목"))]
    grill_merged = False
    if grill:
        ag = {}
        for code, q, row in audit["창호"]:
            c = code.split(SEP, 1)[-1]
            if re.match(r"AG\b|AG-?\d", c) and q is not None:
                size = window_sizes[id(row)]
                ag[size] = ag.get(size, 0) + q
        gm = {}
        for m in grill:
            gm[_s(m.get("규격"))] = gm.get(_s(m.get("규격")), 0) + (_num(m.get("프로그램 값")) or 0)
        based = all("AG" in _s(m.get("근거")) for m in grill)
        grill_merged = based and bool(gm) and all(abs(ag.get(k, -1) - v) < 1e-9 for k, v in gm.items())
        audit["그릴합침"] = {"AG": ag, "그릴": gm, "근거_AG": based, "합침": grill_merged}
        if grill_merged:
            for code, _, row in audit["창호"]:
                size = window_sizes[id(row)]
                if size in gm and re.match(r"AG", code.split(SEP, 1)[-1]) and row.status != "보류":
                    row.notes.append("금속물량 '외부그릴창 아연도강판'과 같은 물건(창호 한 줄로만 실음)")
                    row.basis = list(dict.fromkeys(row.basis + [
                        note for m in grill if _s(m.get("규격")) == size for note in _basis(m)
                    ]))

    # --- 철물: 금속물량의 '철물' 줄 중 수량이 확정된 것만(파생물량 철물 글·철물_문줄은 대조용)
    # v44 3단계: 이름만 있는 철물을 한 짝 문 1개로 낸 줄(구분 "철물 자료추정")도 같은 철물로. 파생물량 철물 글 대체는 SET 줄(구분 "철물")만 보고 정한다
    hw_rows = [m for m in metal if _s(m.get("구분")) in ("철물", "철물 자료추정")]
    unplaced = []
    for m in hw_rows:
        item, q = ESTIMATE_BASIS.sub("", _s(m.get("항목"))).strip(), _num(m.get("프로그램 값"))
        if q is not None and not CANDIDATE_WORDS.search(item) and "확인 필요" not in item:
            name = hardware_names.get(_hardware_key(item), item)
            notes = [f"원문: {item}"] if name != item else []
            rows.append(Row("창호공사", "철물", name, _s(m.get("규격")), _s(m.get("단위")), q, q, "확정", notes,
                            src=f"금속물량 행 {m['_row']}", key=f"철물|{item}|{_s(m.get('규격'))}|{_s(m.get('단위'))}",
                            basis=_basis(m)))
            if any(DOOR_UNPLACED in v for v in m.values() if isinstance(v, str)):
                unplaced.append((name, m["_row"]))
        else:
            checks.append(CheckItem("본문 밖 후보", f"철물: {item}", _fmt_num(q) if q is not None else "",
                                    "철물 수량이 확정되지 않은 줄(본문에 싣지 않음)" + (f" / 규격 {_s(m.get('규격'))}" if _s(m.get("규격")) else ""),
                                    f"금속물량 행 {m['_row']}"))
    if unplaced:          # 수량은 그대로 싣고, 목록에 한 줄만
        checks.append(CheckItem("본문 확인 필요", "철물: " + ", ".join(dict.fromkeys(n for n, _ in unplaced)), "",
                                f"큰 틀 안 문짝 수로 낸 철물이 들어 있음 — {DOOR_UNPLACED}", "금속물량 행 " + _ranges([str(k) for _, k in unplaced])))
    if not [m for m in hw_rows if _s(m.get("구분")) == "철물"]:
        for d in src.get("파생물량", []):
            it = _s(d.get("항목"))
            if re.search(r"\((개|EA|조|개소|SET)\)", it) and not it.startswith("유리"):
                checks.append(CheckItem("본문 밖 후보", f"철물 글(대조용): {it}", _fmt_num(_num(d.get("프로그램 값"))),
                                        "일람표 부속 철물 원문 집계. 금속물량에 확정 철물 줄이 없어 본문에 싣지 않음(대조용)",
                                        f"파생물량 행 {d['_row']}"))

    # --- 코킹·충전·유리 (파생물량)
    # v47: '※ [줄 이름] 짧은 글 — 자세한 글' 줄(강화도어 문짝 유리 뺌·못 가름·후보 문·강화도어 아닌 문 유리)을 그 줄의 비고로
    line_notes = []
    door_sheet = "유리문_유리" in src          # v50 스위치가 켜져 있을 때만 결과 엑셀에 있는 시트
    for d in src.get("파생물량", []):
        m = LINE_NOTE.match(_s(d.get("항목")))
        if m:
            short = m.group(2).split(" — ")[0].strip()
            # v51: 문 유리를 뺀 줄의 비고에 부호별 근거 시트를 적는다(뺀 것이 있는 줄에만. 못 가른 것은 '섞여 있을 수 있음 N㎡' 글 그대로)
            if door_sheet and re.search(r"문짝 유리 [\d.]+㎡ 뺌\)$", short):
                short += " → 문 유리는 유리 줄에서 제외, 부호별 면적은 유리문_유리 시트"
            elif door_sheet and re.search(r"유리주위코킹 [\d.]+m 뺌\)$", short):
                short += " → 문 유리에 딸린 코킹은 제외, 부호별 길이는 유리문_유리 시트"
            line_notes.append((m.group(1).strip(), short))

    def _same_line(kind, sub, name):
        """유리 줄(이름 kind, 규격 sub)이 '유리 종류 name'('24T 복층로이')이 들어가는 줄인가."""
        # 두께로 묶은 줄('유리 12T 계 (m2)')은 묶음 안 종류가 하나면 [..] 이 없다 → 같은 두께로 시작하는 이름이면 같은 줄
        return (name in {kind} | {x.strip() for x in (sub or "").split(",") if x.strip()}
                or bool(re.fullmatch(r"\d+(?:\.\d+)?T", kind)) and name.startswith(kind + " "))

    used_notes = set()

    def _glass_notes(kind, sub):
        out = []
        for key, short in line_notes:
            mk = re.match(r"유리\s+(.*?)\s*\(m2\)$", key)
            if mk and _same_line(kind, sub, mk.group(1)):
                used_notes.add((key, short))
                if short not in out:
                    out.append(short)
        return out

    def _split_basis(notes):
        """v64: 줄에 붙은 '자료 추정 기준(…)' 표시를 떼어 줄 근거(비고 맨 앞)로 보낸다 → (비고 글, 근거)."""
        basis = list(dict.fromkeys(b for t in notes for b in ESTIMATE_BASIS.findall(t)))
        return [t for t in (ESTIMATE_BASIS.sub("", t).strip() for t in notes) if t], basis
    caulk_notes, caulk_basis = _split_basis([short for key, short in line_notes if key.startswith("유리주위코킹")])
    # v59 (나): 창틀 없는 구간(X표)을 뺀 부호 — 창호주위코킹·충전은 제외 전 총폭 둘레라 과다 가능
    fl_codes = [_s(r.get("부호")) for r in win if re.search(r"창틀 없는 구간\(X표\) [\d,·]+ 제외", _s(r.get("메모")))]
    fl_note = (f"과다 가능: 창틀 없는 구간(X표)을 창호 면적에서 뺀 부호 {len(fl_codes)}개(" + ", ".join(fl_codes[:8])
               + (" …" if len(fl_codes) > 8 else "") + ")는 제외 전 총폭 둘레로 셈, 실제 접합부 확인") if fl_codes else None

    glass_say = glass_note(rules)      # v67 (d): 계상 초기값이 있으면 '미정' 글 대신
    if fill_on(rules):
        fl_note = caulk_fl_note(win)
        _pm = pane_missing_note(src)
        if _pm:
            caulk_notes = caulk_notes + [_pm]
        _ns = nosize_note(src)      # 크기를 못 읽은 부호의 몫이 빠져 있다는 글(코킹 줄마다)
        if _ns:
            caulk_notes = caulk_notes + [_ns]
            fl_note = " / ".join(x for x in (fl_note, _ns) if x)
    for d in src.get("파생물량", []):
        it = ESTIMATE_BASIS.sub("", _s(d.get("항목"))).strip()
        q = _num(d.get("프로그램 값"))
        if not it or it.startswith("※"):
            continue
        if it.startswith("창호주위코킹") or it.startswith("창호주위충전"):
            nm = it.split(" (")[0]
            rows.append(Row("창호공사", "코킹", nm, "", "m", q, q, "확인" if q is not None else "보류",
                            ([glass_say] + ([fl_note] if fl_note else [])) if q is not None else ["수량 없음"],
                            src=f"파생물량 {it}", key=f"코킹|{nm}", basis=_basis(d)))
        elif it.startswith("유리주위코킹"):
            rows.append(Row("유리공사", "코킹", "유리주위코킹", "", "m", q, q, "확인" if q is not None else "보류",
                            ([glass_say] + caulk_notes) if q is not None else ["수량 없음"], src=f"파생물량 {it}", key="코킹|유리주위코킹", basis=_basis(d) + caulk_basis))
        elif it.startswith("유리"):
            if "견적에만" in it:      # 견적 비교용 줄(도면 값 없음)
                continue
            m = re.match(r"유리\s+(.*?)\s*\(m2\)\s*(?:\[(.*)\])?", it)
            kind = m.group(1).replace(" 계", "") if m else it
            sub = m.group(2) if m and m.group(2) else ""
            notes = [glass_say]
            if "두께미상" in kind:
                notes.append("두께 미상")
            if sub and len(sub.split(",")) > 1:
                notes.append(f"같은 두께에 여러 종류: {sub}")
            gn, gb = _split_basis(_glass_notes(kind, sub))
            notes += gn
            st = "확인" if q is not None else "보류"
            rows.append(Row("유리공사", "유리", f"유리 {kind}", sub, "㎡", q, q, st, notes if q is not None else ["수량 없음"],
                            src=f"파생물량 {it}", key=f"유리|{kind}", basis=_basis(d) + gb))
            audit["유리"].append((it, q))

    # v63: 문짝 유리를 빼면서 그 종류의 유리 줄이 없어지면 안내가 붙을 줄이 없다 → 확인 필요 목록에 남긴다.
    # 줄이 없다고 유리가 없는 것은 아니다: Q현장 '두께혼합(문 28T / 고정창 24T…)' 은 문짝을 빼고 남은 고정창이 '유리 24T' 줄로 옮겨 갔다
    def _left_glass(key):
        """그 종류였던 부호(유리문_유리 시트)에 남은 유리 {본문 줄 이름: ㎡} 와 뺀 문짝 유리 ㎡. 하나라도 확인하지 못하면 None."""
        led = [e for e in src.get("유리문_유리", []) if _s(e.get("부호")) and _s(e.get("유리 종류(파생물량 줄)")) == key]
        by = {_s(d.get("부호")): _s(d.get("유리")) for d in src.get("파생물량_부호별", [])}
        left = {}
        for code in {_s(e.get("부호")) for e in led}:
            m = re.match(r"(.+?) ([\d.]+)m2(?: \[|$)", by.get(code, ""))
            if not m:
                return None
            if float(m.group(2)) > 0.005:
                r = next((r for r in rows if r.kind == "유리" and _same_line(r.name[3:], r.spec, m.group(1))), None)
                if r is None:
                    return None
                left[r.name] = left.get(r.name, 0) + float(m.group(2))
        if not led or any((r.qty or 0) + 0.1 < left[r.name] for r in rows if r.kind == "유리" and r.name in left):
            return None
        return left, sum(_num(e.get("뺀 면적 ㎡")) or 0 for e in led)

    for key, short in line_notes:
        if key.startswith("유리 ") and (key, short) not in used_notes:
            got = _left_glass(key)
            if got is None:
                why = "이 이름의 줄은 본문에 없음. 남은 유리가 다른 줄에 들어 있는지 파생물량_부호별 확인. " + short
            elif got[0]:
                why = ("이 이름의 줄은 본문에 없음. " + (f"문짝 유리 {got[1]:,.2f}㎡ 를 뺐고 남은 고정창 유리 " if got[1] else "그 부호들의 유리 ")
                       + ", ".join(f"{q:,.2f}㎡ 는 '{nm}' 줄" for nm, q in got[0].items())
                       + "에 이미 들어 있음(다시 넣지 말 것). 부호별 면적은 유리문_유리·파생물량_부호별 시트")
            else:
                why = "이 종류는 남은 유리가 없어 본문에 줄이 없음. " + short
            checks.append(CheckItem("본문 밖 후보", f"유리 줄 없음: {re.sub(r' *[(]m2[)]$', '', key)}", "", why, "파생물량"))

    # --- v58 (계획 7 G): 유리_확인자리의 면적 빈칸 부호(사유별)·문짝 유리 판정·코킹 표시.
    # 유리 품목 줄이 하나도 없어도 확인 필요 목록에는 낸다(유리 줄 비고에는 있을 때만)
    gr = [e for e in src.get("유리_확인자리", []) if _s(e.get("부호"))]
    by_state = {}
    caulk_marks = {}
    for e in gr:
        stt = _s(e.get("판정"))
        if stt and stt not in ("문짝 제외", "고정창") and stt not in ROW_STATE:       # v64 유리 행 판정은 아래에서 따로
            by_state.setdefault(stt, []).append(_s(e.get("부호")))
        for mk in GLASS_CAULK_MARKS:
            if mk in _s(e.get("판정 근거·확인할 점")):
                caulk_marks.setdefault(mk, []).append(_s(e.get("부호")))
    for stt, codes in by_state.items():
        checks.append(CheckItem("본문 밖 후보", f"유리: {stt}", f"{len(codes)}개 부호",
                                ("유리 면적을 비움(합계에 없음): " if stt.startswith("면적 빈칸") else "유리 판정 확인: ")
                                + ", ".join(codes), "유리_확인자리"))
    for mk, codes in caulk_marks.items():
        checks.append(CheckItem("본문 밖 후보", f"유리주위코킹: {mk}", f"{len(codes)}개 부호",
                                ", ".join(codes[:15]) + (" …" if len(codes) > 15 else ""), "유리_확인자리"))
    blank = {s: c for s, c in by_state.items() if s.startswith("면적 빈칸")}
    if blank:
        gnote = "유리 면적을 비운 부호 " + " / ".join(f"{s} {len(c)}개" for s, c in blank.items()) + " — 유리_확인자리"
        for r in rows:
            if r.kind == "유리" and gnote not in r.notes:
                r.notes.append(gnote)
    if caulk_marks:
        cnote = "유리주위코킹 " + " / ".join(f"{mk} {len(c)}개 부호" for mk, c in caulk_marks.items()) + " — 유리_확인자리"
        for r in rows:
            if r.key == "코킹|유리주위코킹" and cnote not in r.notes:
                r.notes.append(cnote)
    # v68 크기부호: 파생물량의 '※ 크기부호 유리 …' 줄을 확인 필요 목록에
    for d in src.get("파생물량", []):
        m = re.match(r"※ (크기부호 유리 (?:섞임|빠짐)): (.+)", _s(d.get("항목")))
        if m:
            checks.append(CheckItem("본문 밖 후보", m.group(1), "", m.group(2), "파생물량"))

    # v63 ③3: 유리 면적은 있는데 유리주위코킹 칸이 빈 부호(칸 둘레를 못 읽음) 전체
    no_caulk = caulk_blank(src)
    if no_caulk:
        cnote = f"유리주위코킹 칸이 빈 부호 {len(no_caulk)}개 — 파생물량_부호별"
        for r in rows:
            if r.key == "코킹|유리주위코킹":
                r.notes.append(cnote)
        ag = " (그릴창 AG 는 원래 유리가 없을 수 있음)" if any(re.match(r"AG(?![A-Z])", c.split(SEP)[-1]) for c in no_caulk) else ""
        checks.append(CheckItem("본문 밖 후보", "유리주위코킹 칸이 빈 부호", f"{len(no_caulk)}개 부호",
                                f"유리 면적은 있는데 코킹 길이를 못 내 합계에 없음{ag}: " + ", ".join(no_caulk), "파생물량_부호별"))

    # v63 ③1: 유리 면적을 못 낸 창·고정 유리가 섞인 문 부호·'면적 빈칸' 부호. 유리 줄들 바로 뒤에 수량 빈 줄을 두어
    # 합계가 다 나온 것처럼 보이지 않게 한다. 부호는 확인 필요 목록 맨 위에 종류별로 적는다
    facts = sheet_facts(src)
    u, top = unread_glass(facts), []
    empty = blank_sheet(src)
    parts = []                                       # (항목 이름, 비고 글, 확인 필요 목록의 이유)
    nos = f"크기 없는 창 {len(u['nosize'])}개: {nosize_list(u)}" if u["nosize"] else ""
    if u["win"]:
        size = f"{SIZE} {total(u['win'])}, 유리 면적 아님"
        parts.append((f"면적을 못 낸 창 {len(u['win'])}개", f"창 {len(u['win'])}개({size})" + (f", 이 밖에 크기 없는 창 {len(u['nosize'])}개" if nos and u.get("say") else ""), f"({size}): {win_list(u)}" + (f". 이 밖에 {nos}" if nos else "")))
    elif nos:
        parts.append((f"크기 없는 창 {len(u['nosize'])}개", f"크기 없는 창 {len(u['nosize'])}개", ". " + nos))
    for lst, head in ((u["mixed"], mixed_head(u)), (empty, f"면적 빈칸으로 둔 부호 {len(empty)}개")):
        if lst:
            size = f"{SIZE} {total(lst)}, 유리 면적 아님"
            parts.append((head, f"{head}({size})", f"({size}): {code_list(lst)}" + (" — 까닭은 유리_확인자리 시트" if lst is empty else ". 문짝 유리는 넣지 않음")))
    if parts:
        n = len(u["mixed"]) + len(empty)
        first = parts[0][0] if u["win"] or nos else f"면적을 못 낸 부호 {n}개"
        nm = f"유리 ({first}" + (f"·다른 부호 {n}개" if n and (u["win"] or nos) else "") + ")"
        row = Row("유리공사", "유리", nm, "", "㎡", None, None, "보류",
                  ["유리 합계에 들어 있지 않음", *(t for _, t, _ in parts)]
                  + ([(f"이 창 {len(u['win']) + len(u['nosize'])}개 가운데" if u["win"] and nos else "이 중") + f" 유리 종류는 읽었으나 보류한 창 {len(u['say'])}개(까닭은 목록에)"] if u.get("say") else [])
                  + ["부호는 확인 필요 목록 맨 위"], src="파생물량_부호별", key="유리|면적을 못 낸 창")
        at = max((i + 1 for i, r in enumerate(rows) if r.kind == "유리"), default=None)
        if at is None:
            at = next((i for i, r in enumerate(rows) if r.section == "유리공사"), len(rows))
        rows.insert(at, row)
        for head, _, why in parts:
            top.append(CheckItem("본문 수량 미정", f"유리 ({head})", "", "유리 합계에 들어 있지 않음" + why, "파생물량_부호별·일람표", row))
    elif no_sheet(src):
        top.append(CheckItem("본문 밖 후보", "유리 면적을 못 낸 창", "확인할 수 없음",
                             "이 결과 파일에는 파생물량_부호별 시트가 없어 유리 칸이 빈 창이 있는지 볼 수 없음 → 도면을 다시 돌리거나 일람표에서 확인", "창호물량"))

    # v64: 유리 행을 새로 읽어 넣은 창(본문 유리 줄에 들어 있음)·유리가 아닌 것으로 보고 뺀 부호·유리 여부를 확인할 부호. 글만 만든다
    def _row_says():
        g64, out = row_groups(facts, {_s(d.get("항목")): _num(d.get("프로그램 값")) for d in src.get("파생물량", [])}), []
        if g64["채움"]:
            dn = "; ".join(fill_notes(g64["채움"]))
            out.append(CheckItem("본문 확인 필요", fill_head(g64["채움"], g64["줄"]), f"{len(g64['채움'])}개 부호", "본문 유리 줄에 들어 있음, 일람표 원문과 대조: " + fill_kinds(g64["채움"], g64["줄"]) + (f". {dn}" if dn else ""), "유리_확인자리"))
        if g64["뺌"]:
            out.append(CheckItem("본문 밖 후보", cut_head(g64["뺌"]), f"{len(g64['뺌'])}개 부호", "명칭·재료가 그릴·루버·셔터뿐이고 유리 글·유리 표시가 없어 유리와 유리주위코킹에 넣지 않음: " + cut_list(g64["뺌"]), "유리_확인자리"))
        if g64["확인"]:
            out.append(CheckItem("본문 확인 필요", f"유리가 있는지, 어디까지 유리인지 확인할 부호 {len(g64['확인'])}개", f"{len(g64['확인'])}개 부호", "값은 바꾸지 않음: " + " / ".join(
                f"{', '.join(cs)} {v} — {w}" for cs, v, w in ask_list(g64["확인"])), "유리_확인자리"))
        return out, [t for t in ply_caulk(facts) + [blank_caulk(src, u)] if t]      # 유리주위코킹 줄: 한 겹으로 낸 이중창 의심 창과 유리 면적이 빈 창의 코킹(값은 그대로)
    try:
        says, notes_ = _row_says()
    except Exception as ex:                     # 글 때문에 초안을 못 만들지 않게
        says, notes_ = [CheckItem("본문 확인 필요", "유리 행의 알림 글", "", f"글을 만들다 오류가 나 빠짐({type(ex).__name__}, 수량은 그대로) → 결과 엑셀의 유리_확인자리 시트에서 새로 채운 창을 직접 확인", "유리_확인자리")], []
    checks += says
    for r in rows:
        if r.key == "코킹|유리주위코킹":
            r.notes += [t for t in notes_ if t not in r.notes]

    # --- 금속물량(철물·그릴 밖)
    for m in metal:
        g, item = _s(m.get("구분")), ESTIMATE_BASIS.sub("", _s(m.get("항목"))).strip()
        q, unit, spec = _num(m.get("프로그램 값")), _s(m.get("단위")), _s(m.get("규격"))
        if g in ("철물", "철물 자료추정") or "외부그릴창" in item and grill_merged:
            continue
        if "합계" in item:                 # 계단 핸드레일 합계: 계단별 줄과 같은 길이 → 대조에만
            audit["금속"].append(("합계", item, q))
            continue
        org = f"금속물량 행 {m['_row']}"
        if g in ("금속 근거", "방충망") or g.startswith("도면 글자 집계"):
            checks.append(CheckItem("본문 밖 후보", f"{g}: {item}", (_fmt_num(q) + " (글자 수, 수량 아님)") if q is not None else "",
                                    "근거·표기만 있음(수량 아님). 근거 시트 참조", org))
            continue
        if item.startswith("여러 층 평면이 든 도곽"):   # v46: 도곽 처리 메모(품목 아님) → 본문에 싣지 않는다
            checks.append(CheckItem("본문 밖 후보", f"{g}: {item}", "", "도곽 처리 메모(수량 아님). 금속물량 근거 참조", org))
            continue
        if item.startswith("문짝 유리가 유리 면적에도"):   # 유리 줄에 대한 알림(품목 아님)
            checks.append(CheckItem("본문 밖 후보", f"{g}: {item}", "", "유리 면적에서 문짝 넓이만큼 빼야 함", org))
            continue
        if "외부그릴창" in item:           # AG 와 같은지 근거가 분명하지 않음 → 둘 다 두고 표시
            rows.append(Row("금속공사", "금속", item, spec, unit, q, q, "확인", ["창호 AG 부호와 중복 가능, 확인"], src=org,
                            key=f"금속|{item}|{spec}", basis=_basis(m)))
            audit["금속"].append(("줄", item, q))
            continue
        if q is None:
            if CANDIDATE_WORDS.search(item):
                checks.append(CheckItem("본문 밖 후보", f"{g}: {item}", "", "후보·표시만 있음(길이·개수 없음)", org))
            else:
                r_ = Row("금속공사", "금속", re.sub(r"\s*\(.*\)$", "", item) or item, spec, unit, None, None, "보류",
                         [re.sub(r"^.*?\(", "", item).rstrip(")") if "(" in item else "수량 없음"], src=org, key=f"금속|{item}|{spec}", basis=_basis(m))
                rows.append(r_)
                audit["금속"].append(("줄", item, q))
            continue
        if CANDIDATE_WORDS.search(item):
            checks.append(CheckItem("본문 밖 후보", f"{g}: {item}", _fmt_num(q) + " (후보 값, 수량 아님)", "후보·추정", org))
            continue
        paren = re.findall(r"\(([^)]*)\)", item)
        base = re.sub(r"\s*\([^)]*\)", "", item).strip() or item
        if g == "계단":
            base = "계단 핸드레일"
            if any("계단 일부만 읽음" in _s(v) for v in m.values()):
                paren = paren + ["계단 일부만 읽음 — 확인"]
                if _same_stair_unread(spec, m.values()):      # v67 검토자 r5: 같은 계단의 다른 단면을 못 읽었으면 이 길이는 그 계단의 일부일 수 있다
                    paren.append("같은 계단의 다른 단면도를 못 읽어 부분합일 수 있음 — 확인")
        hold = bool(re.search(r"부분합|덮개 블록 장수", " ".join(paren)))
        notes = [(f"금속물량의 '확인 필요' 표시({spec})" if p.strip() == "확인 필요" and spec else p) for p in paren if p]
        if "확인" in spec and not any(spec in x for x in notes):
            notes.append(spec)
        if rules.get("확인표시보강", True) and any(SHUTTER_NOCHECK in v for v in m.values() if isinstance(v, str)):
            notes.append("셔터 수량표 값: 평면도 위치 대조 안 함 → 확인")
        st = "보류" if hold else ("확인" if any("확인" in x for x in notes) else "확정")
        rows.append(Row("금속공사", "금속", base, spec if g != "계단" else spec, unit, None if st == "보류" else q, q, st,
                        notes, src=org, key=f"금속|{item}|{spec}", basis=_basis(m)))
        audit["금속"].append(("줄", item, q))

    # --- 근거 시트 요약 → 확인 필요 목록(본문 밖 후보)
    eg = {}
    for e in src.get("금속_근거", []):
        it = _s(e.get("항목"))
        if not it or it.startswith("※"):
            continue
        eg.setdefault(it, []).append(e)
    for it, lst in eg.items():
        st = sorted({_s(e.get("상태"))[:30] for e in lst if _s(e.get("상태"))})
        checks.append(CheckItem("본문 밖 후보", f"근거: {it}", f"{len(lst)}곳 (표시 횟수, 수량 아님)",
                                "도면 글·블록 근거만 있음. 상태: " + "; ".join(st[:3]), "금속_근거 번호 " + _ranges([_s(e.get("번호")) for e in lst])))
    mg = [e for e in src.get("방충망_근거", []) if _s(e.get("번호")).isdigit()]
    if mg:
        checks.append(CheckItem("본문 밖 후보", "근거: 방충망", f"{len(mg)}곳 (표시 횟수, 수량 아님)",
                                "방충망 표기 근거만 있음(단위·세는 방법은 질문모음 33~40 답 뒤)", "방충망_근거 번호 " + _ranges([_s(e.get("번호")) for e in mg])))
    mb = [e for e in src.get("방충망_부호별", []) if _s(e.get("번호")).isdigit() and "글 없음" not in _s(e.get("상태"))]
    if mb:
        checks.append(CheckItem("본문 밖 후보", "근거: 방충망(부호별)", f"{len(mb)}개 부호",
                                "일람표 칸에 방충망 글이 있는 부호(수량 아님): " + ", ".join(_s(e.get("부호")) for e in mb[:12]) + (" …" if len(mb) > 12 else ""),
                                "방충망_부호별"))
    for e in src.get("금속_확인자리", []):
        n = _s(e.get("번호"))
        if not n.isdigit():
            continue
        checks.append(CheckItem("본문 밖 후보", f"확인자리: {_s(e.get('구분'))}", "",
                                f"{_s(e.get('내용(부호·일람표 폭·못 읽은 것)'))[:120]} / 판정 {_s(e.get('판정'))}",
                                f"금속_확인자리 {n} ({_s(e.get('도곽 번호·제목'))})"))

    # --- 본문의 보류·확인 줄도 확인 필요 목록에
    body_checks = []
    for r in rows:
        if any(c.row is r for c in top):          # 목록 맨 위에 따로 적는 줄
            continue
        if r.basis:
            if r.qty is not None:
                r.status = "확인"
            body_checks.append(CheckItem("자료 추정 기준", r.name + (f" [{r.spec}]" if r.spec else ""),
                                         _fmt_num(r.orig), r.remark, r.src, r))
        if r.status == "보류":
            body_checks.append(CheckItem("본문 수량 미정", r.name + (f" [{r.spec}]" if r.spec else ""), _fmt_num(r.orig),
                                         " / ".join(r.notes), r.src, r))
        elif r.status == "확인" and not r.basis:
            body_checks.append(CheckItem("본문 확인 필요", r.name + (f" [{r.spec}]" if r.spec else ""), _fmt_num(r.orig),
                                         " / ".join(r.notes), r.src, r))
    info = src.get("정보", {}) if isinstance(src.get("정보"), dict) else {}
    _fs = fill_summary(rows) if fill_on(rules) else None      # v67 (d)
    if _fs:
        top = [CheckItem("본문 확인 필요", "수량 칸을 채운 줄", "", _fs, "창호물량")] + top
    return {"rows": rows, "checks": top + body_checks + checks, "info": info, "audit": audit, "src": src.get("_path", "")}


def _ranges(nums):
    ns = sorted({int(x) for x in nums if str(x).isdigit()})
    out, i = [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        out.append(f"{ns[i]}" if i == j else f"{ns[i]}~{ns[j]}")
        i = j + 1
    return ", ".join(out)


def plan_stats(plan):
    rows = plan["rows"]
    st = {"본문 줄": len(rows)}
    for s in SECTIONS:
        st[f"본문 {s}"] = sum(1 for r in rows if r.section == s)
    st["본문 확인 필요"] = sum(1 for r in rows if r.status == "확인")
    st["수량 미정"] = sum(1 for r in rows if r.status == "보류")
    st["본문 밖 후보"] = sum(1 for c in plan["checks"] if c.group == "본문 밖 후보")
    st["자료 추정 기준으로 낸 줄"] = sum(1 for r in rows if r.basis)
    return st


# ---------------------------------------------------------------- ② 엑셀 쓰기

DETAIL_HEAD = 26         # 내역 머리글 줄(두 줄: 26·27), A1 양식과 같은 자리
FILL_HOLD = "FCE4D6"     # 수량 미정(연주황)
FILL_CHECK = "FFF2CC"    # 확인 필요(연노랑)


def write_estimate(plan, path, rules):
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.pagebreak import Break
    from openpyxl.worksheet.properties import PageSetupProperties

    rows, info = plan["rows"], plan["info"]
    st = plan_stats(plan)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "견적서"
    thin = Side(style="thin", color="999999")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    bold = Font(bold=True)
    red = Font(bold=True, color="C00000", size=12)
    widths = {"A": 26, "B": 22, "C": 7, "D": 9, "E": 11, "F": 13, "G": 11, "H": 13, "I": 12, "J": 14, "K": 46}
    for k, v in widths.items():
        ws.column_dimensions[k].width = v
    wrap = Alignment(wrap_text=True, vertical="top")

    # ---------- 내역 (먼저 배치를 정해 갑지가 참조할 수 있게)
    r0 = DETAIL_HEAD
    for c, t in zip("ABCDEGIK", ["명 칭", "규 격", "단위", "수량", "재 료 비", "노 무 비", "합 계", "비 고"]):
        ws[f"{c}{r0}"] = t
    for c, t in zip("EFGHIJ", ["단 가", "금 액", "단 가", "금 액", "단가(입력)", "금 액"]):
        ws[f"{c}{r0 + 1}"] = t
    for a, b in (("E", "F"), ("G", "H"), ("I", "J")):
        ws.merge_cells(f"{a}{r0}:{b}{r0}")
    for c in "ABCDK":
        ws.merge_cells(f"{c}{r0}:{c}{r0 + 1}")
    for rr in (r0, r0 + 1):
        for c in "ABCDEFGHIJK":
            ws[f"{c}{rr}"].font = bold
            ws[f"{c}{rr}"].alignment = Alignment(horizontal="center", vertical="center")
            ws[f"{c}{rr}"].border = box
    RATIO = "$C$19"
    GLASS = "$C$20"
    cur = r0 + 2
    sec_info = {}          # 공종 → (제목행, 첫 줄, 끝 줄, 소계행)
    glass_cells = []       # 유리·코킹 줄의 J 셀
    row_of = {}
    secs = [s for s in SECTIONS if any(r.section == s for r in rows)]
    for si, s in enumerate(secs, 1):
        if cur > r0 + 2:
            ws.row_breaks.append(Break(id=cur - 1))
        ws[f"A{cur}"] = f"{si}.{s}"
        ws[f"A{cur}"].font = bold
        title = cur
        cur += 1
        first = cur
        for r in [x for x in rows if x.section == s]:
            row_of[id(r)] = cur
            ws[f"A{cur}"], ws[f"B{cur}"], ws[f"C{cur}"] = r.name, r.spec, r.unit
            if r.qty is not None:
                ws[f"D{cur}"] = r.qty
            n = cur
            ws[f"E{n}"] = f'=IF(OR($I{n}="",{RATIO}=""),"",ROUND($I{n}*{RATIO}/100,0))'
            ws[f"G{n}"] = f'=IF(OR($I{n}="",{RATIO}=""),"",$I{n}-E{n})'
            isg = r.kind in ("유리", "코킹")
            pre = f'IF({GLASS}="포함","창호 단가 포함",' if isg else ""
            post = ")" if isg else ""
            ws[f"F{n}"] = f'=IF(OR($D{n}="",E{n}=""),"",{pre}$D{n}*E{n}{post})'
            ws[f"H{n}"] = f'=IF(OR($D{n}="",G{n}=""),"",{pre}$D{n}*G{n}{post})'
            ws[f"J{n}"] = f'=IF(OR($D{n}="",$I{n}=""),"",{pre}$D{n}*$I{n}{post})'
            if isg:
                glass_cells.append(n)
            ws[f"K{n}"] = r.remark
            ws[f"K{n}"].alignment = wrap
            fill = FILL_HOLD if r.status == "보류" else (FILL_CHECK if r.status == "확인" else None)
            for c in "ABCDEFGHIJK":
                ws[f"{c}{n}"].border = box
                if fill:
                    ws[f"{c}{n}"].fill = PatternFill("solid", fgColor=fill)
            for c in "EFGHIJ":
                ws[f"{c}{n}"].number_format = "#,##0"
            ws[f"D{n}"].number_format = "General"
            cur += 1
        last = cur - 1
        ws[f"A{cur}"] = "소   계"
        ws[f"A{cur}"].font = bold
        for c in "FHJ":
            rng = f"{c}{first}:{c}{last}"
            ws[f"{c}{cur}"] = f'=IF(COUNTBLANK({rng})>0,"",SUM({rng}))'
            ws[f"{c}{cur}"].number_format = "#,##0"
            ws[f"{c}{cur}"].font = bold
        for c in "ABCDEFGHIJK":
            ws[f"{c}{cur}"].border = box
        sec_info[s] = (title, first, last, cur)
        cur += 2
    end_row = cur - 2

    # ---------- 갑지 (1~25행)
    today = datetime.date.today()
    ws.merge_cells("C1:G1")
    ws["C1"] = "견    적    서   (초안 · 제출 전 확인)"
    ws["C1"].font = Font(bold=True, size=16)
    ws["C1"].alignment = Alignment(horizontal="center")
    ws["I2"] = f"{today.year} 년 {today.month:02d} 월 {today.day:02d} 일 (만든 날)"
    ws["A3"] = "업체명 :                         貴 下"
    ws["I3"] = ""                       # 회사 정보·도장 자리는 비운다
    ws["A4"] = "초안 · 제출 전 확인 — 이 파일을 그대로 보내지 마세요"
    ws["A4"].font = red
    title = _s(info.get("공사명"))
    ws["A5"] = "공사명 : " + (f"{title}  (도면 표제란에서 읽음, 확인)" if title else "")
    last_total = "$I$17"
    ws["A6"] = "금  액 :"
    ws["C6"] = f'=IF({last_total}="","(미완성 — 합계 보류)","일금 "&TEXT({last_total},"#,##0")&" 원 (부가세 별도)")'
    # 다섯 가지 숫자
    price_blank = "+".join(f"COUNTBLANK(I{a[1]}:I{a[2]})" for a in sec_info.values() if a[2] >= a[1]) or "0"
    ws["A7"] = f"본문 확인 필요(수량은 있음) {st['본문 확인 필요']}줄"
    ws["C7"] = f"수량 미정 {st['수량 미정']}줄"
    ws["F7"] = f'="단가 미입력 "&({price_blank})&"줄"'
    ws["H7"] = f"본문 밖 후보 {st['본문 밖 후보']}건 (확인 필요 목록 시트)"
    ws["K7"] = f"자료 추정 기준으로 낸 줄 {st['자료 추정 기준으로 낸 줄']}줄"
    for c in ("A7", "C7", "F7", "H7", "K7"):
        ws[c].font = Font(bold=True, color="C00000")
    ws["A8"] = f"프로그램 {_s(info.get('프로그램 버전')) or '버전 미상'} · 원본 {os.path.basename(plan.get('src', ''))} · 물량 생성 {_s(info.get('생성일시'))}"
    ws["A8"].font = Font(size=8, color="666666")
    for c, t in zip("ACDEGIK", ["명     칭", "수량", "단위", "재  료  비", "노 무 비", "합   계", "비고"]):
        ws[f"{c}9"] = t
        ws[f"{c}9"].font = bold
        ws[f"{c}9"].border = box
    gr = 10
    for si, s in enumerate(SECTIONS, 1):
        if s in sec_info:
            _, first, last, sub = sec_info[s]
            ws[f"A{gr}"] = f"{si}.{s}"
            ws[f"C{gr}"], ws[f"D{gr}"] = 1, "식"
            ws[f"E{gr}"], ws[f"G{gr}"], ws[f"I{gr}"] = f"=F{sub}", f"=H{sub}", f"=J{sub}"
        else:
            ws[f"A{gr}"] = f"{si}.{s}"
            ws[f"K{gr}"] = "해당 줄 없음"
        for c in "EGI":
            ws[f"{c}{gr}"].number_format = "#,##0"
        gr += 1
    used = [f"{c}{10 + i}" for i, s in enumerate(SECTIONS) if s in sec_info for c in ("E",)]
    used_i = [f"I{10 + i}" for i, s in enumerate(SECTIONS) if s in sec_info]
    used_g = [f"G{10 + i}" for i, s in enumerate(SECTIONS) if s in sec_info]

    def _blank_any(cells):
        return "OR(" + ",".join(f'{c}=""' for c in cells) + ")" if cells else "FALSE"
    ws["A13"] = "소    계"
    ws["E13"] = f'=IF({_blank_any(used)},"",{"+".join(used) or 0})'
    ws["G13"] = f'=IF({_blank_any(used_g)},"",{"+".join(used_g) or 0})'
    ws["I13"] = f'=IF({_blank_any(used_i)},"",{"+".join(used_i) or 0})'
    ws["A14"] = "공과잡비 ((재료비+노무비)×율)"
    ws["D14"] = "%"
    ws["I14"] = '=IF(OR(C14="",I13=""),"",I13*C14/100)'
    ws["K14"] = '=IF(C14="","율 미정(입력 전)",IF(C14=0,"미적용",C14&"% 적용"))'
    ws["A15"] = "안전관리비 (노무비×율)"
    ws["D15"] = "%"
    ws["I15"] = '=IF(OR(C15="",G13=""),"",G13*C15/100)'
    ws["K15"] = '=IF(C15="","율 미정(입력 전)",IF(C15=0,"미적용",C15&"% 적용"))'
    ws["A16"] = "단수조정 (끝자리 버림)"
    ws["D16"] = "원 단위"
    ws["I16"] = '=IF(OR(C16="",I13="",I14="",I15=""),"",IF(C16=0,0,-MOD(I13+I14+I15,C16)))'
    ws["K16"] = '=IF(C16="","단위 미정(입력 전)",IF(C16=0,"미적용",TEXT(C16,"#,##0")&"원 아래 버림"))'
    ws["A17"] = "합     계"
    glass_block = f'AND({len(glass_cells)}>0,{GLASS}="")'
    ws["I17"] = f'=IF(OR(I13="",I14="",I15="",I16="",{glass_block}),"",I13+I14+I15+I16)'
    ws["K17"] = f'=IF({glass_block},"유리·코킹 계상 미정이라 합계 보류(C20)",IF(I17="","미완성 줄이 있어 합계 보류",""))'
    ws["A18"] = "* 영업안내 : 부가세 별도"
    for c in ("A13", "A17"):
        ws[c].font = bold
    for rr in range(13, 18):
        ws[f"I{rr}"].number_format = "#,##0"
        for c in "EG":
            ws[f"{c}{rr}"].number_format = "#,##0"
    # 계산 설정 칸
    ws["A19"] = "재료비 비율(%)"
    ws["D19"] = "예시값, 회사에 맞게 고치세요"
    ws.merge_cells("D19:F19")
    ws["D19"].alignment = wrap
    ws.row_dimensions[19].height = 30
    ws["G19"] = "노무비 = 합계 단가 − 재료비 단가. 빈칸이면 재료비·노무비 칸과 안전관리비가 빈칸"
    ws.merge_cells("G19:K19")
    ws["G19"].alignment = wrap
    ws["A20"] = "유리·코킹 계상"
    ws["E20"] = "'별도' 또는 '포함'을 적는다. 빈칸 = 미정(최종 합계 보류). '포함'이면 유리·코킹 줄 금액은 빼고 '창호 단가 포함'으로 보인다"
    ws["A21"] = _s(rules.get("참고값_글"))
    ws["A21"].font = Font(italic=True, color="666666")
    ws["A22"] = "입력: 단가는 내역 I열(합계 단가)에만. 율·비율·단수조정 단위는 C14·C15·C16·C19. 빈칸 = 아직 안 정함, 0 = 미적용."
    ws["A23"] = "색: 연주황 = 수량 미정(수량 빈칸, 비고에 이유와 프로그램 값) / 연노랑 = 수량은 있으나 확인 필요. 자세한 것은 '확인 필요 목록' 시트."
    for key, cell in (("공과잡비율", "C14"), ("안전관리비율", "C15"), ("단수조정단위", "C16"), ("재료비율", "C19"), ("유리코킹_계상", "C20")):
        v = rules.get(key)
        if v is not None and v != "":
            ws[cell] = v
        ws[cell].fill = PatternFill("solid", fgColor="DDEBF7")
        ws[cell].border = box

    # ---------- 인쇄
    ws.print_area = f"A1:K{max(end_row, DETAIL_HEAD + 2)}"
    ws.print_title_rows = f"{DETAIL_HEAD}:{DETAIL_HEAD + 1}"
    ws.row_breaks.append(Break(id=DETAIL_HEAD - 1))
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.oddHeader.center.text = "초안 · 제출 전 확인"
    ws.oddFooter.center.text = "초안 · 제출 전 확인 — &P / &N 쪽"
    ws.freeze_panes = None

    # ---------- 확인 필요 목록
    wc = wb.create_sheet("확인 필요 목록")
    head = ["구분", "본문 행", "항목", "프로그램 값", "이유", "원래 시트·부호·확인자리"]
    wc.append(head)
    for c in wc[1]:
        c.font = bold
    width = {"A": 16, "B": 8, "C": 44, "D": 22, "E": 80, "F": 40}
    for ci in plan["checks"]:
        rr = row_of.get(id(ci.row)) if ci.row is not None else None
        wc.append([ci.group, rr, ci.item, ci.value, ci.reason, ci.origin])
        lines = 1                                    # 긴 글이 앞부분만 보이지 않게 줄바꿈하고, 글 길이(한글은 두 칸)로 행 높이를 정한다
        for cell in wc[wc.max_row]:
            cell.alignment = wrap
            n = sum(2 if ord(ch) > 0x2000 else 1 for ch in _s(cell.value))
            lines = max(lines, -(-n * 11 // (width[cell.column_letter] * 10)))      # 글꼴에 따라 넘치지 않게 1할 여유
        wc.row_dimensions[wc.max_row].height = min(409, 15 * lines + 2)              # 409 = 엑셀이 허용하는 최대
        if rr:
            cell = wc.cell(row=wc.max_row, column=2)
            cell.hyperlink = f"#'견적서'!A{rr}"
    wc.append([])
    wc.append(["※ 본문 밖 후보의 표시 횟수·후보 길이는 수량이 아니다. 근거를 보고 사람이 정한다."])
    for k, v in width.items():
        wc.column_dimensions[k].width = v
    wc.freeze_panes = "A2"

    # ---------- 정보
    wi = wb.create_sheet("정보")
    for k, v in [("원본 결과 엑셀", plan.get("src", "")), ("만든 날", today.isoformat()),
                 ("프로그램 버전", _s(info.get("프로그램 버전"))), ("물량 생성일시", _s(info.get("생성일시"))),
                 ("공사명", title or "(결과 엑셀에 공사명이 없어 빈칸)")] + \
            [(f"설정·{k}", "미정(빈칸)" if rules.get(k) is None else str(rules.get(k))) for k in DEFAULTS if k != "참고값_글"] + \
            [(k, v) for k, v in st.items()]:
        wi.append([k, v])
    wi.column_dimensions["A"].width = 22
    wi.column_dimensions["B"].width = 90
    from . import wallword
    wallword.apply(wb)
    wb.save(path)
    return row_of


# ---------------------------------------------------------------- 파일 이름·저장


def load_rules(path=RULES_PATH):
    r = dict(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as f:
            r.update(json.load(f).get("견적서") or {})
    except (OSError, ValueError):
        pass
    return r


def default_out(src_xlsx):
    d, b = os.path.split(os.path.abspath(src_xlsx))
    stem = b[:-len(".xlsx")] if b.lower().endswith(".xlsx") else b
    stem = re.sub(r"_창호물량$", "", stem)
    return os.path.join(d, f"{stem}_견적서_초안.xlsx")


def free_name(path):
    """이미 있으면 '(2)', '(3)' … 을 붙인 새 이름. 있던 파일은 건드리지 않는다(사람이 단가를 넣었을 수 있다)."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    k = 2
    while os.path.exists(f"{stem}({k}){ext}"):
        k += 1
    return f"{stem}({k}){ext}"


def build_estimate(src_xlsx, out_xlsx=None, rules=None):
    """결과 엑셀 → 견적서 초안. 반환: {'path', 'renamed', 'wanted', 'stats'}.
    저장은 같은 폴더의 임시 파일에 쓰고 끝난 뒤 바꿔치기한다(도중 실패하면 깨진 파일을 남기지 않음)."""
    rules = dict(load_rules(), **(rules or {}))
    wanted = out_xlsx or default_out(src_xlsx)
    plan = plan_rows(read_result(src_xlsx), rules)
    final = free_name(wanted)
    d = os.path.dirname(os.path.abspath(final)) or "."
    fd, tmp = tempfile.mkstemp(prefix="~견적서_", suffix=".xlsx", dir=d)
    os.close(fd)
    try:
        write_estimate(plan, tmp, rules)
        final = free_name(wanted)          # 쓰는 사이에 같은 이름이 생겼으면 다시 고른다
        os.replace(tmp, final)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    return {"path": final, "renamed": final != wanted, "wanted": wanted, "stats": plan_stats(plan), "plan": plan}


def main(argv):
    if len(argv) < 2:
        print(__doc__.split("\n\n")[0])
        print("사용법: python app/takeoff/estimate_out.py <결과 엑셀> [출력 경로]")
        return 2
    res = build_estimate(argv[1], argv[2] if len(argv) > 2 else None)
    print("견적서 초안:", res["path"])
    if res["renamed"]:
        print(f"  같은 이름의 파일이 이미 있어 새 이름으로 저장했습니다(있던 파일 그대로): {os.path.basename(res['wanted'])}")
    for k, v in res["stats"].items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
