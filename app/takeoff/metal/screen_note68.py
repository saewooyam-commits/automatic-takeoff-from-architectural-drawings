"""v68 (p6): 방충망 공통 주기.
(1) 표제란 띠 주기 — 일람표 장의 도곽 상자 바로 오른쪽(표제란 NOTE 자리)에 적힌 방충망 글은 도곽 밖이라 읽히지 않았다. 그 장의 공통 주기로 받는다.
(2) 모든 개폐창 주기 — '모든 … 개폐창(부)' 에 방충망을 달라는 주기도 공통 주기로 본다(앞 버전은 '외부 … 개폐' 꼴만).
둘 다 rules '자료추정'.'방충망' 의 스위치를 끄면 앞 버전과 같다. 수량은 기준표 59번처럼 비우고 참고 면적만 낸다."""
import re

ALL_RE = re.compile(r"(?:모든|전체|모두)[^.\n]{0,15}개폐\s*(?:창|부)")
NEG = re.compile(r"제\s*외|미\s*설치|없\s*음|별\s*도|삭\s*제|하지\s*않|하지\s*말|생\s*략|미\s*적용|안\s*함|부호만|일부|한함")
LIMIT = re.compile(r"외부|외벽|외창|외기|면한|발코니|세대|각\s*실|층|거실|침실|주거|공용|(?<![A-Z])(?:AL|PL|PVC)\s*창|알루미늄\s*창")      # 범위를 좁힌 주기 → 바깥벽 대조를 건너뛰지 않는다
BAND = 0.2      # 도곽 상자 폭의 이 비율 안(오른쪽)


def band_texts(frames, sheet_ids, texts_by_src):
    """도곽 상자 밖이지만 일람표 장 오른쪽 띠에 있는 글 → [(장, 글 객체)]."""
    by_src = {}
    for f in frames:
        by_src.setdefault(getattr(f, "source", None), []).append(f)
    out = []
    for src, fs in by_src.items():
        for t in texts_by_src.get(src) or ():
            if any(b[0] <= t.cx <= b[2] and b[1] <= t.cy <= b[3] for b in (getattr(f, "bounds", None) for f in fs) if b):
                continue
            cand = []
            for f in fs:
                b = getattr(f, "bounds", None)
                if b and id(f) in sheet_ids and b[1] <= t.cy <= b[3] and b[2] < t.cx <= b[2] + BAND * (b[2] - b[0]):
                    cand.append((t.cx - b[2], f))
            if cand:
                out.append((min(cand, key=lambda x: x[0])[1], t))
    return out


def all_line(s):
    """'모든 개폐창' 과 방충망이 같은 문장에 있고 부정 말이 없는가. 쉼표로 나뉜 것은 한 문장의 나열일 수 있어
    ('모든 개폐창에 스토퍼, 방충망 설치'), 방충망이 따로 선 말일 때만 가른다."""
    sents = []
    # 마침표는 뒤가 비었거나 한글·괄호 뒤일 때만 문장 끝('S.S', "ST'L." 은 줄임말)
    for x in re.split(r"\n|\\P|(?<!\d)\.\s|(?<=[가-힣)\]])\.", s or ""):
        if sents and re.match(r"\s*(?:※\s*)?(?:단\s*[,，:]|다만)", x):      # 예외 글은 앞 문장에 붙임
            sents[-1] += " " + x
        else:
            sents.append(x)
    for sent in sents:
        if not (ALL_RE.search(sent) and re.search(r"방\s*충\s*망", sent)) or NEG.search(sent):
            continue
        parts = re.split(r"[;,，]", sent)
        a = [i for i, p in enumerate(parts) if ALL_RE.search(p)]
        m = [i for i, p in enumerate(parts) if re.search(r"방\s*충\s*망", p)]
        if not a or set(a) & set(m):
            return True
        i, j = a[0], m[0]
        # 방충망이 제 주어('방충망은')를 갖거나 앞 절이 이미 끝난 말('…설치,')이면 다른 말
        if not re.search(r"방\s*충\s*망\s*(?:은|는)", parts[j]) and not any(
                re.search(r"(?:설치|시공|할\s*것|함)\s*$", p) for p in parts[min(i, j):max(i, j)]):
            return True
    return False


def all_note(rows, kind):
    """공통 주기 줄 가운데 '모든 개폐창' 꼴의 원문(없으면 None)."""
    return next((x["원문"] for x in rows if str(x.get("종류", "")).startswith(kind) and all_line(x.get("원문"))), None)
