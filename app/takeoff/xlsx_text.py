"""엑셀이 못 받는 글자 거르기 (v66 끝).
도면 글(명칭 등)에 제어 글자가 있으면 openpyxl 이 셀에 넣다가 오류를 내 결과가 저장되지 않는다.
셀에 글을 넣는 자리(Cell.check_string) 한 곳에서 그 글자만 지운다. 읽어 둔 도면 글(판정에 쓰는 쪽)은 그대로다.
import 하면 걸린다(report · estimate_out)."""
import re

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell

_UNOPENABLE = re.compile("[\ud800-\udfff\ufffe\uffff]")      # 저장은 되지만 그 파일을 열 수 없는 글자(openpyxl 이 거르지 않는다)

_check = Cell.check_string
if not getattr(_check, "drops_illegal", False):
    def check_string(self, value):
        if isinstance(value, str):
            value = _UNOPENABLE.sub("", ILLEGAL_CHARACTERS_RE.sub("", value))
        return _check(self, value)
    check_string.drops_illegal = True
    Cell.check_string = check_string
