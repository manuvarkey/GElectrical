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

"""Page and printed size of the drawings of a report (ADR 0072 D1). All of them
have one scale, so that a symbol has the same size on every sheet."""

from dataclasses import replace

from .content import Sheet

# Paper in portrait, mm
PAPER_SIZES = {'A4': (210, 297), 'A3': (297, 420), 'Letter': (215.9, 279.4)}
MARGIN = 20           # of a page on every side
HEADING_HEIGHT = 34   # the headings above a drawing, with a legend
SMALLEST_SCALE = 0.7  # below it a sheet goes on A3


def page_of(paper, width, height):
    """``(page style, scale)`` of the page of a paper that shows a drawing of
    ``width`` x ``height`` mm largest, at most at its size"""
    short, long = PAPER_SIZES[paper]
    prefix = 'a3-' if paper == 'A3' else ''
    choices = [(prefix + name, min((across - 2*MARGIN)/width, (down - 2*MARGIN - HEADING_HEIGHT)/height, 1))
               for name, across, down in (('portrait', short, long), ('landscape', long, short))]
    return max(choices, key=lambda choice: choice[1])


def common_scale(sheets, paper):
    """The scale at which every drawing fits on its page: the smallest of
    those that each could have on its own"""
    scales = [1]
    for sheet in sheets:
        scale = page_of(paper, sheet.width, sheet.height)[1]
        if scale < SMALLEST_SCALE:
            scale = page_of('A3', sheet.width, sheet.height)[1]
        scales.append(scale)
    return min(scales)


def fit_sheets(blocks, paper, scale):
    """The blocks of a section with the page and the printed size of its
    drawings: on the paper of the report where they fit, otherwise on A3"""
    out = []
    for block in blocks:
        if isinstance(block, Sheet):
            page, largest = page_of(paper, block.width, block.height)
            if largest < scale:
                page = page_of('A3', block.width, block.height)[0]
            if paper == 'A3':
                page = page.removeprefix('a3-')   # the paper of the report itself
            block = replace(block, page=page, width=round(block.width*scale, 2), height=round(block.height*scale, 2))
        out.append(block)
    return out
