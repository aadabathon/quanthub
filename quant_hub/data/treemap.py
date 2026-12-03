r"""Squarified treemaps (HMAP, D143): values as areas, tiles near square.

Bruls, Huizing and van Wijk (2000), "Squarified Treemaps". Given values
:math:`v_1 \ge v_2 \ge \dots \ge v_n > 0` and a rectangle of area
:math:`A`, each value gets an area :math:`a_i = A\, v_i / \sum_j v_j`.

**Rows.** The tiles are laid in rows along the shorter side :math:`w` of
the space still empty. A row :math:`R` of areas summing to
:math:`s = \sum_{a \in R} a` is a strip :math:`s / w` thick, and its
worst aspect ratio (long side over short) is

.. math::

   \operatorname{worst}(R, w) = \max\!\left(
       \frac{w^2\, a_{\max}}{s^2},\; \frac{s^2}{w^2\, a_{\min}}\right).

**The rule.** Take the values largest first. Add the next to the current
row while that doesn't raise the row's worst ratio. When it would, lay
the row down as a strip against the empty space's longer side, shrink
the space by it, and start a new row with that value. The last row takes
what's left.

**What holds by construction:**
- each tile's area is exactly :math:`a_i`;
- the tiles cover the rectangle with no gap and no overlap;
- a tile is never longer than it has to be, given the order. Squarified
  layouts aren't optimal, but they're close (the paper's Figure 4).

**The paper's example** (its Figure 3): 6, 6, 4, 3, 2, 2, 1 in a 6 × 4
rectangle.
- 6 and 6 make a 3-wide column on the left, two 3 × 2 tiles.
- 4 and 3 make a 7/3-high row across the top of the rest.
- Then 2, 2 and 1 each fill a column of the last 3 × 5/3, of widths 1.2,
  1.2 and 0.6.

``tests/test_heatmap.py`` reproduces it.

**Two levels (the heatmap).** Groups (sectors) are laid out first, by
their totals. Each group's rectangle is then filled with its items, below
a header strip for its name when the rectangle is tall enough. Values of
zero or less have no area and are left out.

Coordinates are a rectangle's left :math:`x`, top :math:`y`, width and
height, with :math:`y` down, as on screen.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def area(self) -> float:
        return self.w * self.h

    def inset(self, by: float) -> Rect:
        """The rectangle shrunk by ``by`` on every side (never below zero)."""
        w, h = max(self.w - 2 * by, 0.0), max(self.h - 2 * by, 0.0)
        return Rect(self.x + (self.w - w) / 2, self.y + (self.h - h) / 2, w, h)


def worst(row: Sequence[float], w: float) -> float:
    """The row's worst aspect ratio along a side of length ``w``."""
    s = sum(row)
    if s <= 0 or w <= 0:
        return float("inf")
    return max(w * w * max(row) / (s * s), (s * s) / (w * w * min(row)))


def squarify(values: Sequence[float], rect: Rect) -> list[Rect]:
    """A rectangle per value, in the values' order (module docstring). A
    value of zero or less gets an empty rectangle at the space's corner."""
    order = sorted((i for i, v in enumerate(values) if v > 0), key=lambda i: -values[i])
    out: list[Rect] = [Rect(rect.x, rect.y, 0.0, 0.0)] * len(values)
    total = sum(values[i] for i in order)
    if not order or total <= 0 or rect.area <= 0:
        return out
    scale = rect.area / total
    areas = [values[i] * scale for i in order]
    x, y, width, height = rect.x, rect.y, rect.w, rect.h
    row: list[int] = []                     # positions in ``order``
    k = 0
    while k < len(order):
        side = min(width, height)
        current = [areas[j] for j in row]
        if not row or worst(current + [areas[k]], side) <= worst(current, side):
            row.append(k)
            k += 1
            continue
        x, y, width, height = _lay(row, areas, order, out, x, y, width, height)
        row = []
    if row:
        _lay(row, areas, order, out, x, y, width, height)
    return out


def _lay(row: list[int], areas: list[float], order: list[int], out: list[Rect],
         x: float, y: float, width: float, height: float) -> tuple[float, float, float, float]:
    """Lay ``row`` as a strip along the shorter side; returns the space left."""
    s = sum(areas[j] for j in row)
    if width >= height:                     # a column on the left, ``height`` tall
        thick = s / height if height > 0 else 0.0
        top = y
        for j in row:
            h = areas[j] / thick if thick > 0 else 0.0
            out[order[j]] = Rect(x, top, thick, h)
            top += h
        return x + thick, y, width - thick, height
    thick = s / width if width > 0 else 0.0  # a row across the top, ``width`` wide
    left = x
    for j in row:
        w = areas[j] / thick if thick > 0 else 0.0
        out[order[j]] = Rect(left, y, w, thick)
        left += w
    return x, y + thick, width, height - thick


@dataclass(frozen=True)
class GroupLayout:
    """A group's rectangle, its header strip (None when too short for one),
    and its items' rectangles by key."""

    rect: Rect
    header: Rect | None
    items: Mapping[Hashable, Rect]


def two_level(groups: Mapping[Hashable, Mapping[Hashable, float]], rect: Rect,
              header: float = 0.0) -> dict[Hashable, GroupLayout]:
    """Groups by their totals, then each group's items inside it, below a
    ``header``-high strip when the group is at least three headers tall."""
    names = [g for g, items in groups.items() if sum(v for v in items.values() if v > 0) > 0]
    totals = [sum(v for v in groups[g].values() if v > 0) for g in names]
    out = {}
    for name, outer in zip(names, squarify(totals, rect), strict=True):
        strip = None
        inner = outer
        if header > 0 and outer.h >= 3 * header:
            strip = Rect(outer.x, outer.y, outer.w, header)
            inner = Rect(outer.x, outer.y + header, outer.w, outer.h - header)
        keys = [k for k, v in groups[name].items() if v > 0]
        tiles = squarify([groups[name][k] for k in keys], inner)
        out[name] = GroupLayout(outer, strip, dict(zip(keys, tiles, strict=True)))
    return out
