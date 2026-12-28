"""v70: 일람표의 '부 호' 줄에 붙임표 없이 한 덩어리로 적힌 부호('SSD1', 'AW1A').
rules.json '창호부호'.'붙임표없는부호'. 줄머리 글이 '부호'이고 그 오른쪽 같은 줄에 적힌 것만 읽는다(다른 자리의 'THK24', 'D10' 은 부호가 아니다).
그 줄에서 이미 다른 방법으로 부호를 읽었으면 아무것도 하지 않는다."""
import re

HEAD = re.compile(r"^(?:창호)?(?:부호|기호)(?:번호|명)?$|^(?:MARK|SYMBOL)$", re.I)
CODE = re.compile(r"^\s*([A-Z]{2,5})(\d{1,3}[A-Za-z]?)\s*$")
NOT_TYPE = {"HD", "SHD", "UHD", "PHC", "FRP", "PF"}      # 철근·말뚝·단열재 규격


def tags_on_head_rows(sheet, texts, tags, normalize, ignore):
    rows = [(t.cy, t.x0, t.x1, abs(t.y1 - t.y0) or 1) for t in texts if HEAD.match(re.sub(r"[\s.·]", "", t.text or ""))]
    out, seen = [], set()      # 줄머리가 겹쳐 있어도 부호 글 하나는 한 번
    for y, _, x, h in rows:
        right = min((x0 for y0, x0, _, _ in rows if abs(y0 - y) <= h and x0 > x + h), default=None)     # 옆 줄머리가 시작하는 곳까지
        if any(abs((a.cy + b.cy) / 2 - y) <= 2.5 * h and x < a.cx and (right is None or a.cx < right) for _, _, _, a, b in tags):
            continue
        for t in texts:
            m = CODE.match(t.text or "")
            if id(t) in seen or not m or getattr(t, "dimension", False) or m[1] in ignore or m[1] in NOT_TYPE:
                continue
            if abs(t.cy - y) <= 0.8 * max(h, abs(t.y1 - t.y0)) and t.x0 > x and (right is None or t.x1 < right):
                seen.add(id(t))
                out.append((normalize(m[1], m[2]), m[1], m[2], t, t))
    return out
