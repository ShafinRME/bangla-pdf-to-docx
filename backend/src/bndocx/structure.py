"""Cheap page-structure hints used by the analyzer and the router.

These run on every page, so they must be fast (milliseconds). Exact table cells are found
later, during conversion, and only on pages where `find_ruled_tables` says there is a grid.
"""

from __future__ import annotations

import bisect
from collections import Counter
from dataclasses import dataclass

import pymupdf

Box = tuple[float, float, float, float]  # x0, y0, x1, y1

MIN_SEGMENT = 8.0     # pt: shorter strokes are text decoration, not table rules
THIN = 3.0            # pt: a rectangle this thin is a drawn line
TOUCH = 2.5           # pt: how close two rules must be to count as crossing
GAP = 4.0             # pt: table pieces closer than this are one table
STACK_GAP = 40.0      # pt: max gap between stacked pieces of one table


@dataclass(frozen=True)
class Segment:
    x0: float
    y0: float
    x1: float
    y1: float


def _segments(page: pymupdf.Page) -> tuple[list[Segment], list[Segment]]:
    """Horizontal and vertical rules drawn on the page (lines, thin rectangles, box edges)."""
    horiz: list[Segment] = []
    vert: list[Segment] = []

    def add(x0: float, y0: float, x1: float, y1: float) -> None:
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        w, h = x1 - x0, y1 - y0
        if h <= THIN and w >= MIN_SEGMENT:
            mid = (y0 + y1) / 2
            horiz.append(Segment(x0, mid, x1, mid))
        elif w <= THIN and h >= MIN_SEGMENT:
            mid = (x0 + x1) / 2
            vert.append(Segment(mid, y0, mid, y1))

    for path in page.get_cdrawings():
        for item in path.get("items", ()):
            op = item[0]
            if op == "l":
                (x0, y0), (x1, y1) = item[1], item[2]
                add(x0, y0, x1, y1)
            elif op == "re":
                r = pymupdf.Rect(item[1])
                if r.width <= THIN or r.height <= THIN:
                    add(r.x0, r.y0, r.x1, r.y1)
                else:  # a bordered cell or box: its four edges
                    add(r.x0, r.y0, r.x1, r.y0)
                    add(r.x0, r.y1, r.x1, r.y1)
                    add(r.x0, r.y0, r.x0, r.y1)
                    add(r.x1, r.y0, r.x1, r.y1)
            elif op == "qu":
                q = pymupdf.Quad(item[1]).rect
                add(q.x0, q.y0, q.x1, q.y1)
    return _join(horiz, vertical=False), _join(vert, vertical=True)


def _join(segments: list[Segment], vertical: bool) -> list[Segment]:
    """Join collinear pieces into long rules.

    Word and many PDF tools draw table borders cell by cell, so one column rule arrives as
    many short pieces, each one row high. Joined, they cross the row rules like real gridlines.
    """
    if vertical:
        keyed = sorted(segments, key=lambda s: (round(s.x0), s.y0))
        out: list[Segment] = []
        for s in keyed:
            last = out[-1] if out else None
            if last and abs(last.x0 - s.x0) <= 1.0 and s.y0 <= last.y1 + TOUCH:
                out[-1] = Segment(last.x0, last.y0, last.x1, max(last.y1, s.y1))
            else:
                out.append(s)
        return out
    keyed = sorted(segments, key=lambda s: (round(s.y0), s.x0))
    out = []
    for s in keyed:
        last = out[-1] if out else None
        if last and abs(last.y0 - s.y0) <= 1.0 and s.x0 <= last.x1 + TOUCH:
            out[-1] = Segment(last.x0, last.y0, max(last.x1, s.x1), last.y1)
        else:
            out.append(s)
    return out


def _crosses(v: Segment, h: Segment) -> bool:
    return (h.x0 - TOUCH <= v.x0 <= h.x1 + TOUCH) and (v.y0 - TOUCH <= h.y0 <= v.y1 + TOUCH)


def find_ruled_tables(page: pymupdf.Page) -> list[Box]:
    """Bounding boxes of grids made of drawn lines (3+ column rules crossing 3+ row rules)."""
    horiz, vert = _segments(page)
    if len(horiz) < 3 or len(vert) < 3:
        return []
    horiz.sort(key=lambda h: h.y0)
    ys = [h.y0 for h in horiz]
    # Each vertical rule that crosses 3+ horizontal rules is part of a grid. Its region spans
    # the full width of the rules it crosses, so columns drawn row-by-row are included too.
    pieces: list[list[float]] = []
    for v in vert:
        lo = bisect.bisect_left(ys, v.y0 - TOUCH)
        hi = bisect.bisect_right(ys, v.y1 + TOUCH)
        crossed = [h for h in horiz[lo:hi] if _crosses(v, h)]
        if len(crossed) >= 3:
            pieces.append([min(h.x0 for h in crossed), crossed[0].y0,
                           max(h.x1 for h in crossed), crossed[-1].y0, 1])
    if len(pieces) < 3:
        return []
    # Merge pieces that overlap or touch (rows with merged cells break vertical rules).
    merged = True
    while merged:
        merged = False
        out: list[list[float]] = []
        for p in sorted(pieces, key=lambda r: (r[1], r[0])):
            for r in out:
                touching = (p[0] <= r[2] + GAP and p[2] >= r[0] - GAP
                            and p[1] <= r[3] + GAP and p[3] >= r[1] - GAP)
                if touching or _stacked(r, p, horiz, ys):
                    r[0], r[1] = min(r[0], p[0]), min(r[1], p[1])
                    r[2], r[3] = max(r[2], p[2]), max(r[3], p[3])
                    r[4] += p[4]
                    merged = True
                    break
            else:
                out.append(list(p))
        pieces = out
    return [(r[0], r[1], r[2], r[3]) for r in pieces if r[4] >= 3 and r[2] - r[0] > 30]


def _stacked(a: list[float], b: list[float], horiz: list[Segment], ys: list[float]) -> bool:
    """Two table pieces one above the other, joined by row rules across the gap between them.

    Rows with merged cells interrupt the column rules, which splits one table into pieces.
    """
    top, bottom = (a, b) if a[1] <= b[1] else (b, a)
    gap = bottom[1] - top[3]
    if gap < 0 or gap > STACK_GAP:
        return False
    x0, x1 = max(a[0], b[0]), min(a[2], b[2])
    if x1 - x0 < 0.6 * min(a[2] - a[0], b[2] - b[0]):
        return False
    lo = bisect.bisect_left(ys, top[3] - TOUCH)
    hi = bisect.bisect_right(ys, bottom[1] + TOUCH)
    return any(h.x0 <= x0 + GAP and h.x1 >= x1 - GAP for h in horiz[lo:hi])


def _inside(box: Box, regions: list[Box]) -> bool:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return any(r[0] <= cx <= r[2] and r[1] <= cy <= r[3] for r in regions)


def count_columns(lines: list[Box], exclude: list[Box] | None = None) -> int:
    """Number of text columns, found as empty vertical gutters between text lines."""
    lines = [b for b in lines if b[2] - b[0] > 4 and not _inside(b, exclude or [])]
    if len(lines) < 8:
        return 1
    left = min(b[0] for b in lines)
    right = max(b[2] for b in lines)
    width = right - left
    if width < 100:
        return 1
    step = 2.0
    bins = int(width / step) + 1
    cover = [0] * bins
    for x0, _, x1, _ in lines:
        for i in range(int((x0 - left) / step), min(bins, int((x1 - left) / step) + 1)):
            cover[i] += 1
    # Lines crossing a gutter (titles, full-width headings) are allowed if they are few.
    allowed = max(1, int(len(lines) * 0.06))
    lo, hi = int(bins * 0.2), int(bins * 0.8)
    gutters, run = 0, 0
    for i in range(lo, hi):
        if cover[i] <= allowed:
            run += 1
            continue
        if run * step >= 8 and _both_sides(lines, left + (i - run) * step, left + i * step):
            gutters += 1
        run = 0
    return min(gutters + 1, 4)


def _both_sides(lines: list[Box], gx0: float, gx1: float) -> bool:
    n = len(lines)
    lefts = sum(1 for b in lines if b[2] <= gx1)
    rights = sum(1 for b in lines if b[0] >= gx0)
    return lefts >= 0.2 * n and rights >= 0.2 * n


def body_font_size(size_chars: Counter) -> float:
    """The font size used by most characters (the body text)."""
    if not size_chars:
        return 0.0
    return float(size_chars.most_common(1)[0][0])
