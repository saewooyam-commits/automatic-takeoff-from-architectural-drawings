"""v68: 도면 제목이 '창호평면도' 뿐이고 그 파일에 평면도가 한 장이면 파일 이름의 층('033-1층창호평면도')을 쓴다 (rules.json '도면장' 파일이름층)."""
import re

from .tags import floors_from_title

_SHEETNO = re.compile(r"^\s*[A-Za-z]{0,3}[-_ ]?\d{2,4}(?:[~\-]\d{2,4})*[-_. ]+")
# '2-5층' 처럼 작은 수-큰 수 바로 뒤가 '층'이면 도면 번호가 아니라 층 범위다 (0 으로 시작하면 번호, '10-12층' 은 어느 쪽인지 모름: _UNSURE)
# 붙여 쓴 '2-5층평면도' 도 범위다. 띄어 쓴 '2-5 층평면도' 는 번호 + 도면 이름일 수 있어 번호로 벗긴다
_RANGE = re.compile(r"^\s*([1-9]\d?)[~\-](\d{1,2})(?:(?:층(?![별고])|F(?![A-Za-z]))|\s+(?:층(?![별고평])|F(?![A-Za-z])))", re.I)
# 앞머리를 벗겨도 층 범위인지 알 수 없는 것: '02-5층'·'A1-02-5층'(번호-층), '지하1층~3층'·'B1~3층'·'옥탑2~3층'(지상 층을 다 못 읽음)
_UNSURE = re.compile(r"(?<!\d)0\d-\d|^[1-9]\d-\d{1,2}(?:층|F)|\d-\d{1,2}-\d{1,2}(?:층|F)|(?:지하\d(?:층|F)|(?<![A-Za-z])B\d(?:층|F)?|(?:옥탑|PH)\d?(?:층|F)?)[~\-]", re.I)
_PART = re.compile(r"확대|부분|상세|타입|TYPE|단위|세대|램프|RAMP|GL|EL|계획|장애인", re.I)


def filename_floor(f, plan_frames):
    """제목에 층이 없는 평면도 한 장짜리 파일이면 파일 이름에서 읽은 층 목록, 아니면 []."""
    title = re.sub(r"\s", "", f.title or "")
    name = re.sub(r"\.(dwg|dxf)$", "", str(getattr(f, "src_name", None) or getattr(f, "file", "") or ""), flags=re.I)
    m = _SHEETNO.match(name)
    # '10~12 층' 의 '10~12' 는 도면 번호가 아니다. 'A-101 층별 …'·'101 층평면도' 의 번호는 벗긴다
    r = _RANGE.match(name)
    if m and not (r and int(r[1]) < int(r[2])):
        name = name[m.end():]
    if "평면도" not in title or floors_from_title(title) or _PART.search(title) or _PART.search(name):
        return []
    if "평면" not in name or "층" not in name or _UNSURE.search(re.sub(r"\s", "", name)):
        return []
    mine = [g for g in plan_frames if getattr(g, "file", "") == getattr(f, "file", "")]
    return floors_from_title(name) if len(mine) == 1 else []
