#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# publish
#
#  Copyright 2020 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
#  MA 02110-1301, USA.
#

"""Pages of the drawings of a report (ADR 0073). Each drawing is printed at full
size on a page of its sheet's own size. The page margins are the frame of the
sheet, so the drawing area of the sheet is the content of the page. The legend
goes in a box where the title block of the sheet is, or in another free place.
As an option, the drawings go on the paper of the report instead, reduced only
when too large for it (D6)."""

import math
from dataclasses import dataclass, replace

from ...core import constants

PT = constants.POINT_TO_MM   # mm in a point (drawing unit)
STEP = 10                    # mm, steps of the search for a free place of the box
GAP = 1                      # mm, kept free around the box
# Text of the box; the stylesheet uses the same sizes
BOX_FONT_SIZE = 7.5          # pt
BOX_LINE_HEIGHT = 1.3
BOX_PADDING = 2              # mm
ENTRY_SPACE = 8              # mm, the sign of a legend entry and the space after it
CHAR_WIDTH = 0.62*BOX_FONT_SIZE*PT   # mm, an upper bound for the report font
# Paper of the report in portrait, mm
PAPER_SIZES = {'A4': (210, 297), 'A3': (297, 420), 'Letter': (215.9, 279.4)}


@dataclass(frozen=True)
class Frame:
    """Frame of a sheet, mm. ``width`` x ``height``: the paper. ``top``,
    ``right``, ``bottom``, ``left``: from the edge of the paper to the drawing
    area, which are the margins of the page. ``box``: ``(x, y, width, height)``
    of the title block, from the top left corner of the drawing area."""
    width: float
    height: float
    top: float
    right: float
    bottom: float
    left: float
    box: tuple

    @property
    def area(self):
        """``(width, height)`` of the drawing area, mm"""
        return self.width - self.left - self.right, self.height - self.top - self.bottom

    @property
    def page(self):
        """Name of the page style of this size of paper and frame"""
        return 'sheet-' + '-'.join(('%g' % round(value, 1)).replace('.', '_') for value in
                                   (self.width, self.height, self.top, self.right, self.bottom, self.left))


def frame_of(drawing_model):
    """:class:`Frame` of a sheet, read from its template and title block"""
    template, block, M = drawing_model.template, drawing_model.title_block, constants.M
    # Template sizes are in model units: M of them make a point
    top = (template.border_top + template.border_width)*M*PT
    right = (template.border_right + template.border_width)*M*PT
    bottom = (template.border_bottom + template.border_width)*M*PT
    left = (template.border_left + template.border_width)*M*PT
    box = (block.x*PT - left, block.y*PT - top, block.model_width*M*PT, block.model_height*M*PT)
    return Frame(drawing_model.fields['page_width']['value']*PT, drawing_model.fields['page_height']['value']*PT,
                 top, right, bottom, left, tuple(round(value, 2) for value in box))


def report_page(frame, paper):
    """:class:`Frame` of a page of the report paper in the orientation of the
    sheet. The margins stay those of the sheet's frame, so that the heading and
    the footer are as far from the edge as on a full size page."""
    short, long = PAPER_SIZES[paper]
    width, height = (long, short) if frame.width > frame.height else (short, long)
    return replace(frame, width=width, height=height)


def paper_scale(frame, paper):
    """Scale of a drawing on the report paper: 1 when the drawing area of its
    sheet fits on the page, otherwise the largest at which it fits. Only the
    drawings too large for the paper are reduced."""
    (width, height), (area_width, area_height) = report_page(frame, paper).area, frame.area
    return min(1, width/area_width, height/area_height)


def _overlaps(box, boxes):
    x, y, w, h = box
    return any(bx < x + w + GAP and x - GAP < bx + bw and by < y + h + GAP and y - GAP < by + bh
               for bx, by, bw, bh in boxes)


def box_place(size, wanted, drawn, obstacles):
    """``(x, y)`` of the legend box, mm from the top left corner of the drawing,
    None when there is no free place. ``size``: ``(width, height)`` of the box;
    ``wanted``: its place when free; ``drawn``: ``(width, height)`` of the
    space it may take; ``obstacles``: ``(x, y, width, height)`` of what is
    drawn, mm"""
    (w, h), (width, height) = size, drawn
    if w > width + 0.01 or h > height + 0.01:
        return None
    # Step 1: the place of the title block
    x0, y0 = min(max(wanted[0], 0), width - w), min(max(wanted[1], 0), height - h)
    if not _overlaps((x0, y0, w, h), obstacles):
        return x0, y0
    # Step 2: the free place nearest to it, on a grid that also holds the edges
    xs = sorted({min(STEP*i, width - w) for i in range(int((width - w)//STEP) + 2)})
    ys = sorted({min(STEP*i, height - h) for i in range(int((height - h)//STEP) + 2)})
    for x, y in sorted(((x, y) for x in xs for y in ys), key=lambda p: (p[0] - x0)**2 + (p[1] - y0)**2):
        if not _overlaps((x, y, w, h), obstacles):
            return x, y
    return None


def box_holds(size, legend, note, ident):
    """True if the box holds the legend, the note and the line of the drawing
    number. Estimated from the number of characters, on the safe side: text
    that would not fit goes to a page of its own rather than being cut."""
    width = size[0] - 2*BOX_PADDING
    line = BOX_FONT_SIZE*BOX_LINE_HEIGHT*PT
    lines, used = 0, width
    for words in legend:
        entry = ENTRY_SPACE + len(words)*CHAR_WIDTH
        if used + entry > width:
            lines, used = lines + 1, 0
        used += entry
    for text in (note, ident):
        if text:
            lines += math.ceil(len(text)*CHAR_WIDTH/width*1.1)   # 10 % for the breaks between words
    return lines*line <= size[1] - 2*BOX_PADDING
