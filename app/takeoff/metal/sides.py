"""v68 n14: '기준층' 소제목으로 갈라 plan_frames 에 두 번 든 장(floors68.typical_subplan)에서 금속 표시를 두 번 읽지 않게,
칸마다 자기 쪽 글만 든 장 사본을 준다. 가르지 않은 장은 그대로다(rules '층자리'.'기준층소제목' 이 꺼지면 갈림 자체가 없다)."""
import copy

from ..floors68 import _in_part


def whole(f):
    """사본이면 원래 장, 아니면 그 장."""
    return getattr(f, "split_of", f)


def sides(plan_counts, entries=None):
    """[(장, 층 튜플, 태그)] — entries 를 안 주면 plan_counts.plan_frames. 갈린 장은 글을 자기 쪽만 남긴 사본(split_of = 원래 장)."""
    out = []
    side = getattr(plan_counts, "sub_side", None) or {}
    for e in (getattr(plan_counts, "plan_frames", None) or []) if entries is None else entries:
        f, fl = e[0], e[1]
        if (id(f), tuple(fl)) in side:
            q = copy.copy(f)
            q.texts = [t for t in f.texts if _in_part(plan_counts, f, fl, t.cx)]
            q.split_of = f
            e = (q,) + tuple(e[1:])
        out.append(e)
    return out
