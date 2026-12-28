"""v70: 종류 앞에 소문자 한 글자가 붙은 부호('iAWD' 원 안 '1-05', 'iFSD' '3')와 층을 앞에 붙인 번호('B1-01')를 부호로 읽는다.
rules.json '창호부호'.'앞글자층번호'. 부호는 도면에 적힌 대로 두고(소문자 앞글자, 'B1-01'), 그 밖의 번호는 앞 버전의 normalize_code 그대로."""
import re

from .schedule import normalize_code

LOWER_TYPE = re.compile(r"^[a-z][A-Z]{2,5}$")
FLOOR_NUM = re.compile(r"^B\d-\d{1,3}[A-Za-z]?$")


def on(sheet):
    return bool((getattr(sheet, "tag_rules", None) or {}).get("앞글자층번호", False))


def code(typ, num):
    if FLOOR_NUM.match(num.strip()):
        return f"{typ}-{num.strip()}"
    if LOWER_TYPE.match(typ):
        return typ[0] + normalize_code(typ[1:], num)
    return normalize_code(typ, num)
