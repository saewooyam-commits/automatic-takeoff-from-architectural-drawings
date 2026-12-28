"""(v69) 검토도면 PDF 를 빨리 쓰기: 한 쪽의 글·도형 내용을 모았다가 내용 스트림 하나로 넣는다.

pymupdf 는 글 하나·도형 하나를 넣을 때마다 그 쪽의 내용을 처음부터 다시 훑어(wrap_contents) 쪽이 찰수록 제곱으로 느려지고,
저장할 때의 객체 정리(garbage=3)도 객체 수의 제곱이다. 모으는 조각은 저마다 q … Q 로 닫혀 있어 이어 붙여도 그려지는 것은 같다.
라이브러리와 다른 문서의 동작은 바꾸지 않는다."""
import pymupdf


class PutError(Exception):
    """모아 쓰기에서만 나는 실패. 넓은 except 가 삼키지 않고 올려, write_review 가 앞 방식으로 처음부터 다시 만든다."""


def _put(page, data):
    """Shape.commit 이 하는 일과 같다(쪽 위에 내용 스트림 하나 더하기). 짝 검사만 하지 않는다."""
    xref = pymupdf.TOOLS._insert_contents(page, b" ", True)
    page.parent.update_stream(xref, data)


class Direct:
    """모으지 않고 앞 버전처럼 바로 넣는다(write_review 밖에서 _Page 만 쓰는 시험·도구)."""
    def __init__(self, page):
        self.page = page

    def commit(self, sh):
        sh.commit()

    def insert_text(self, point, text, **kw):
        self.page.insert_text(point, text, **kw)

    def flush(self):
        pass


class Buf:
    def __init__(self, page):
        self.page, self.chunks = page, []

    def commit(self, sh):
        """sh.commit() 대신"""
        try:
            data = (sh.totalcont + sh.text_cont).encode()      # Shape.commit 과 같은 인코딩
            if data:
                self.chunks.append(data)
        except UnicodeError:              # Shape.commit 도 똑같이 내는 오류: 앞 방식처럼 다룬다
            raise
        except Exception as ex:
            raise PutError(str(ex)) from ex

    def insert_text(self, point, text, **kw):
        """page.insert_text() 대신"""
        sh = self.page.new_shape()
        if sh.insert_text(point, text, **kw) >= 0:
            self.commit(sh)

    def flush(self):
        chunks, self.chunks = self.chunks, []
        if not chunks:
            return
        try:
            _put(self.page, b"".join(chunks))
        except Exception as ex:
            raise PutError(str(ex)) from ex
