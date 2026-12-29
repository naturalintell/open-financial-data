"""The picture on the front page: one dot per source, packed and colored by field.

Each field is packed the way d3's ``packSiblings`` does it (each new circle goes into the free spot
nearest the middle), and so are the balls that this makes. The result depends only on the records,
so the picture stays put between visits.
"""

from __future__ import annotations

import hashlib
import itertools
import math
from typing import Dict, List, Sequence, Tuple

Spot = List[float]  # x, y, radius
Ball = Tuple[float, float, float, List[Tuple[float, float, float, str]]]  # middle, radius, and a dot per source


def _place(b: Spot, a: Spot, r: float) -> Spot:
    """A circle of radius ``r`` that touches both ``a`` and ``b``."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    if not d2:
        return [a[0] + a[2] + r, a[1], r]
    a2, b2 = (a[2] + r) ** 2, (b[2] + r) ** 2
    if a2 > b2:
        x = (d2 + b2 - a2) / (2 * d2)
        y = math.sqrt(max(0.0, b2 / d2 - x * x))
        return [b[0] - x * dx - y * dy, b[1] - x * dy + y * dx, r]
    x = (d2 + a2 - b2) / (2 * d2)
    y = math.sqrt(max(0.0, a2 / d2 - x * x))
    return [a[0] + x * dx - y * dy, a[1] + x * dy + y * dx, r]


def _overlap(a: Spot, b: Spot) -> bool:
    reach = a[2] + b[2] - 1e-6
    return reach > 0 and reach * reach > (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2


def pack(radii: Sequence[float]) -> List[Spot]:
    """Places for circles of these radii, touching but not overlapping, around their common middle."""
    spots: List[Spot] = [[0.0, 0.0, r] for r in radii]
    if len(spots) > 1:
        spots[0][0], spots[1][0] = -radii[1], radii[0]
    if len(spots) > 2:
        spots[2] = _place(spots[1], spots[0], radii[2])
        after, before = {0: 1, 1: 2, 2: 0}, {1: 0, 2: 1, 0: 2}  # the outline, as a ring of indexes

        def far(i: int) -> float:
            a, b = spots[i], spots[after[i]]
            both = a[2] + b[2]
            return ((a[0] * b[2] + b[0] * a[2]) / both) ** 2 + ((a[1] * b[2] + b[1] * a[2]) / both) ** 2

        a, b, i = 0, 1, 3
        while i < len(spots):
            spots[i] = _place(spots[a], spots[b], radii[i])
            j, k, sj, sk, hit = after[b], before[a], spots[b][2], spots[a][2], False
            while True:
                if sj <= sk:
                    if _overlap(spots[j], spots[i]):
                        b, hit = j, True
                        break
                    sj += spots[j][2]
                    j = after[j]
                else:
                    if _overlap(spots[k], spots[i]):
                        a, hit = k, True
                        break
                    sk += spots[k][2]
                    k = before[k]
                if j == after[k]:
                    break
            if hit:
                after[a], before[b] = b, a
                continue
            before[i], after[i], after[a], before[b] = a, b, i, i
            best, a, c = far(a), a, after[i]
            b = i
            while c != b:
                score = far(c)
                if score < best:
                    a, best = c, score
                c = after[c]
            b = after[a]
            i += 1
    weight = sum(s[2] ** 2 for s in spots) or 1.0
    x, y = (sum(s[axis] * s[2] ** 2 for s in spots) / weight for axis in (0, 1))
    return [[s[0] - x, s[1] - y, s[2]] for s in spots]


def size(amount: float) -> float:
    """A dot's radius. Sources run from kilobytes to terabytes, so it grows by a quarter for every ten times the size."""
    return 2.5 * 1.26 ** max(0.0, math.log10(max(amount or 0.0, 1e6)) - 6)


def ball(members: Sequence[Tuple[str, float]], gap: float = 0.9) -> Tuple[float, List[Tuple[float, float, float, str]]]:
    """The radius of a ball and a dot for each of its sources, given as ids with their bytes."""
    ordered = sorted(members, key=lambda m: hashlib.md5(m[0].encode()).digest())  # big and small mixed, always the same way
    spots = pack([size(amount) + gap for _, amount in ordered])
    reach = max([math.hypot(x, y) + r - gap for x, y, r in spots] or [0.0])
    return reach, [(x, y, r - gap, sid) for (x, y, r), (sid, _) in zip(spots, ordered)]


def picture(fields: Sequence[Tuple[str, Sequence[Tuple[str, float]]]], ring: float = 30.0, wide: float = 1.2) -> Dict[str, Ball]:
    """A ball of dots per field, for fields given as lists of source ids with their bytes. ``ring`` leaves room for a name."""
    built = [(field, *ball(members)) for field, members in fields if members]
    if not built:
        return {}
    best = None
    for some in itertools.permutations(built):  # six balls: 720 orders, and the one that fills a wide frame best
        places = pack([reach + ring / 2 for _, reach, _ in some])
        for turned in (False, True):
            spots = [(p[1], p[0], p[2]) if turned else (p[0], p[1], p[2]) for p in places]
            box = [max(p[axis] + p[2] for p in spots) - min(p[axis] - p[2] for p in spots) for axis in (0, 1)]
            score = max(box[0] / wide, box[1])
            if best is None or score < best[0] - 1e-6:
                best = (score, spots, some)
    assert best is not None
    return {
        field: (x, y, reach, [(x + dx, y + dy, r, sid) for dx, dy, r, sid in inner])
        for (x, y, _), (field, reach, inner) in zip(best[1], best[2])
    }
