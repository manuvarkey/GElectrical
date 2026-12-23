#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2014-2026 Manu Varkey <manuvarkey@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Conductors of the earth diagram, and how they cross."""

from bisect import bisect_left, bisect_right
from typing import NamedTuple

BAR_GAP = 3       # between a bar and a conductor that passes behind it


class Stroke(NamedTuple):
    """How a conductor is drawn: its CSS class and colour. The bar of a node
    has its thickness in ``bar``."""
    css: str
    colour: str
    bar: float = 0


class Canvas:
    """Collects the conductors, so that crossings are known before anything is
    written. A conductor is a horizontal or a vertical piece; ``ends`` are the
    numbers of the items that it lights up with."""

    def __init__(self):
        self.level, self.upright, self.dots = [], [], []

    def across(self, y, x0, x1, stroke, ends=()):
        if abs(x1 - x0) > 0.1:
            self.level.append((y, min(x0, x1), max(x0, x1), stroke, ends))

    def down(self, x, y0, y1, stroke, ends=()):
        if abs(y1 - y0) > 0.1:
            self.upright.append((x, min(y0, y1), max(y0, y1), stroke, ends))

    def dot(self, x, y, colour):
        self.dots.append((x, y, colour))

    def svg(self):
        """Lines of SVG: what runs across, the gaps in it, what runs down, dots"""
        gaps, downs = self._crossings()
        return ([_path('M%.1f %.1fH%.1f' % (x0, y, x1), stroke, ends) for y, x0, x1, stroke, ends in self.level]
                + gaps + downs
                + ['<circle cx="%.1f" cy="%.1f" r="3.5" fill="%s"/>' % dot for dot in self.dots])

    def _crossings(self):
        """Where a conductor that runs down crosses one that it is not
        connected to, a gap shows it: in the other line, or at a bar in the
        conductor itself, which passes behind, so that the bars stay whole"""
        # Sorted, so that each conductor looks only at the lines between its two ends
        level = sorted(self.level)
        heights = [piece[0] for piece in level]
        dots = sorted((x, y) for x, y, _colour in self.dots)
        dots_x = [x for x, _y in dots]
        gaps, downs = [], []
        for x, y0, y1, stroke, ends in self.upright:
            joined = [y for _x, y in dots[bisect_right(dots_x, x - 0.6):bisect_left(dots_x, x + 0.6)]]
            d = 'M%.1f %.1f' % (x, y0)
            for y, x0, x1, other, _ends in level[bisect_right(heights, y0 + 3):bisect_left(heights, y1 - 3)]:
                if not x0 + 1 < x < x1 - 1 or any(abs(dot - y) < 0.6 for dot in joined):
                    continue
                if other.bar:
                    clear = BAR_GAP + other.bar/2
                    d += 'V%.1fM%.1f %.1f' % (y - clear, x, y + clear)
                else:
                    gaps.append('<path class="over" d="M%.1f %.1fv10"/>' % (x, y - 5))
            downs.append(_path(d + 'V%.1f' % y1, stroke, ends))
        return gaps, downs


def _path(d, stroke, ends):
    return '<path class="join %s" data-ends="%s" d="%s" stroke="%s"/>' % (
        stroke.css, ' '.join(str(end) for end in ends), d, stroke.colour)
