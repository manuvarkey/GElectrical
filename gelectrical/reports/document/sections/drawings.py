#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# context
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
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

"""Drawings of the sheets, plain or with results over them (ADR 0071 D5). Each
sheet fills a page: without its frame and title block, cut to what is drawn."""

import base64

from ....core import constants
from ....model import resultoverlay
from ....symbols import overlay as symbol_overlay
from ....symbols.scene import sheet_scene, sheet_svg
from ..content import Figure, Sheet
from .base import Option, SectionKind

# Paper in portrait, mm
PAPER_SIZES = {'A4': (210, 297), 'A3': (297, 420), 'Letter': (215.9, 279.4)}
MARGIN = 20           # of a page on every side
HEADING_HEIGHT = 34   # the headings above a drawing, with a legend
SMALLEST_SCALE = 0.7  # below it a sheet goes on A3
GAP = 6               # around what is drawn, drawing units
# Node numbers darker than on the screen, to be read in print. The background
# stays transparent, as it lies over the text of a note.
PRINT_COLORS = {'overlay-bg': '#7a3d9440', 'overlay-text': '#4a1259'}


def _page(paper, width, height):
    """``(page style, scale)`` of the page that shows a drawing of ``width`` x
    ``height`` mm largest, at most at its size"""
    def best(size, prefix):
        short, long = PAPER_SIZES[size]
        choices = [(prefix + name, min((across - 2*MARGIN)/width, (down - 2*MARGIN - HEADING_HEIGHT)/height, 1))
                   for name, across, down in (('portrait', short, long), ('landscape', long, short))]
        return max(choices, key=lambda choice: choice[1])
    page = best(paper, '')
    if page[1] < SMALLEST_SCALE and paper != 'A3':
        page = best('A3', 'a3-')
    return page


def _data_url(svg):
    return Figure('data:image/svg+xml;base64,' + base64.b64encode(svg.encode('utf-8')).decode('ascii'))


def sheet_block(context, number, title, anchor, nodes=False, overlay=None):
    """:class:`..content.Sheet` of a drawing, None if there is nothing to show"""
    scene = sheet_scene(context.sheets[number])
    if not nodes:
        scene['elements'] = [entry for entry in scene['elements'] if entry['code'] not in constants.DISPLAY_ELEMENT_CODES]
    above, places = symbol_overlay.overlay_svg(overlay, context.network, number) if overlay else ('', [])
    if not scene['elements'] or (overlay and not places):
        return None
    # Step 1: the part of the sheet that is drawn
    boxes = [entry['bbox'] for entry in scene['elements']] + [place[1:] for place in places]
    left = min(min(x, x + w) for x, _y, w, _h in boxes) - GAP
    top = min(min(y, y + h) for _x, y, _w, h in boxes) - GAP
    width = max(max(x, x + w) for x, _y, w, _h in boxes) + GAP - left
    height = max(max(y, y + h) for _x, y, _w, h in boxes) + GAP - top
    # Step 2: the page and the printed size
    page, scale = _page(context.paper, width*constants.POINT_TO_MM, height*constants.POINT_TO_MM)
    svg = sheet_svg(scene, area=(left, top, width, height), colors=PRINT_COLORS, above=above)
    legend = tuple((_data_url('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">%s</svg>'
                              % symbol_overlay.sign_svg(state, color)), words)
                   for state, color, words in symbol_overlay.legend(overlay)) if overlay else ()
    note = 'Limit: %s' % overlay.limit_caption if overlay and overlay.limit_caption else ''
    return Sheet(title, anchor, _data_url(svg), page, round(width*constants.POINT_TO_MM*scale, 2),
                 round(height*constants.POINT_TO_MM*scale, 2), legend, note)


def _name(context, number):
    return context.sheets[number].fields['name']['value'] or 'Sheet %d' % (number + 1)


class DrawingsSection(SectionKind):
    kind = 'drawings'
    label = default_title = 'Drawings'
    default_orientation = 'landscape'
    fixed_pages = True
    options = (Option('nodes', 'Show the node numbers', True, tooltip='Shown after the analysis is run.'),)

    def build(self, context, section):
        sheets = [sheet_block(context, number, _name(context, number), 'sheet-%d' % (number + 1), section.option('nodes'))
                  for number in range(len(context.sheets))]
        return [sheet for sheet in sheets if sheet is not None] or None


# Results printed by default
DEFAULT_OVERLAYS = ('voltage_drop', 'loading', 'ik3_max')


class OverlaysSection(SectionKind):
    kind = 'overlays'
    label = default_title = 'Results on drawings'
    default_orientation = 'landscape'
    fixed_pages = True
    options = tuple(Option(key, caption, key in DEFAULT_OVERLAYS) for key, caption in resultoverlay.overlay_choices())
    needs_results = True

    def build(self, context, section):
        sheets = []
        for option in self.options:
            if not section.option(option.key):
                continue
            overlay = context.overlay(option.key)
            for number in range(len(context.sheets)):
                title = '%s - %s' % (option.caption, _name(context, number))
                block = sheet_block(context, number, title, 'result-%s-%d' % (option.key, number + 1), overlay=overlay)
                if block is not None:
                    sheets.append(block)
        return sheets or None
