"""v68 q2: 창틀이 그려지지 않은 구간을 '벽·기둥' 이라고 단정하는 글을 고쳐 적는다(글만, 수량은 그대로).

T현장: 창틀 없는 700 구간 19곳 가운데 평면도에서 기둥으로 확인된 것은 17곳. 나머지는 기둥이 아닐 수 있다.
저장 직전의 결과 엑셀·견적서 초안 칸에만 적용한다(프로그램 안에서 글로 판단하는 곳은 건드리지 않는다).
"""
ON = False
SWAPS = (
    ("벽·기둥 구간을 창호 면적에서 제외함", "창틀이 그려지지 않은 구간을 창호 면적에서 제외함"),
    ("벽·기둥(창틀 없는 구간)으로 끊긴", "창틀이 그려지지 않은 구간으로 끊긴"),
    ("벽·기둥 구간을 뺀 부호", "창틀이 그려지지 않은 구간을 뺀 부호"),
    ("일람표 그림에 벽·기둥 구간이 표시된", "일람표 그림에 창틀이 그려지지 않은 구간이 표시된"),
    ("평면도에서 벽·기둥 자리 확인", "평면도에서 그 구간이 무엇인지 확인"),
)


def configure(rules):
    global ON
    ON = bool(((rules or {}).get("일람표칸") or {}).get("빈구간_기둥단정안함"))


def fix(text):
    if not ON or not isinstance(text, str):
        return text
    for a, b in SWAPS:
        text = text.replace(a, b)
    return text


def apply(wb):
    if not ON:
        return
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str):
                    new = fix(c.value)
                    if new != c.value:
                        c.value = new
