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

"""Drawings of the sheets: plain, with the earthing, or with results over them
(ADR 0071 D5, ADR 0072). Each sheet has a page of its own: without its frame and
title block, cut to what is drawn."""

import base64

from ....core import constants
from ....model import resultoverlay
from ....symbols import earthing as symbol_earthing, overlay as symbol_overlay
from ....symbols.scene import sheet_scene, sheet_svg
from ..content import Figure, Sheet
from .base import Option, SectionKind

GAP = 6               # around what is drawn, drawing units
# Node numbers darker than on the screen, to be read in print. The background
# stays transparent, as it lies over the text of a note.
PRINT_COLORS = {'overlay-bg': '#7a3d9440', 'overlay-text': '#4a1259'}
EARTHING_NOTE = ('RB: system (neutral) earth. RE: substation earth. RA: earth of an LV installation. '
                 'PE: LV return earth. The name is that of the earth network.')


def _data_url(svg):
    return Figure('data:image/svg+xml;base64,' + base64.b64encode(svg.encode('utf-8')).decode('ascii'))


def _legend(entries):
    """``entries``: ``(SVG of 16 x 16, words)``"""
    return tuple((_data_url('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">%s</svg>' % svg),
                  words) for svg, words in entries)


def sheet_block(context, number, title, anchor, nodes=False, below='', above='', places=(), legend=(), note=''):
    """:class:`..content.Sheet` of a drawing, None if it has no elements.
    ``below`` and ``above``: SVG under and over the elements, on ``places``"""
    scene = sheet_scene(context.sheets[number])
    if not nodes:
        scene['elements'] = [entry for entry in scene['elements'] if entry['code'] not in constants.DISPLAY_ELEMENT_CODES]
    if not scene['elements']:
        return None
    # The part of the sheet that is drawn
    boxes = [entry['bbox'] for entry in scene['elements']] + [place[1:] for place in places]
    left = min(min(x, x + w) for x, _y, w, _h in boxes) - GAP
    top = min(min(y, y + h) for _x, y, _w, h in boxes) - GAP
    width = max(max(x, x + w) for x, _y, w, _h in boxes) + GAP - left
    height = max(max(y, y + h) for _x, y, _w, h in boxes) + GAP - top
    svg = sheet_svg(scene, area=(left, top, width, height), colors=PRINT_COLORS, below=below, above=above)
    return Sheet(title, anchor, _data_url(svg), width*constants.POINT_TO_MM, height*constants.POINT_TO_MM,
                 legend=_legend(legend), note=note)


def result_block(context, number, title, anchor, overlay):
    """A sheet with a result over it, None if the sheet has no value"""
    above, places = symbol_overlay.overlay_svg(overlay, context.network, number)
    if not places:
        return None
    return sheet_block(context, number, title, anchor, above=above, places=places,
                       legend=[(symbol_overlay.sign_svg(state, color), words)
                               for state, color, words in symbol_overlay.legend(overlay)],
                       note='Limit: %s' % overlay.limit_caption if overlay.limit_caption else '')


def earthing_block(context, number, title, anchor):
    """A sheet with its earthing systems and earth networks, None without any"""
    drawing = symbol_earthing.earthing_drawing(context.network, context.earthing, context.earth_networks, number)
    if not drawing.places:
        return None
    return sheet_block(context, number, title, anchor, below=drawing.below, above=drawing.above, places=drawing.places,
                       legend=drawing.legend, note=EARTHING_NOTE)


def _name(context, number):
    return context.sheets[number].fields['name']['value'] or 'Sheet %d' % (number + 1)


class DrawingsSection(SectionKind):
    kind = 'drawings'
    label = default_title = 'Drawings'
    default_orientation = 'landscape'
    fixed_pages = True
    options = (Option('nodes', 'Show the node numbers', True, tooltip='Shown after the analysis is run.'),
               Option('earthing', 'Print the earthing on drawings', True,
                      tooltip='Each sheet again, with its earthing systems and the connections to the earth networks.'))

    def build(self, context, section):
        sheets = [sheet_block(context, number, _name(context, number), 'sheet-%d' % (number + 1), section.option('nodes'))
                  for number in range(len(context.sheets))]
        if section.option('earthing'):
            sheets += [earthing_block(context, number, 'Earthing - %s' % _name(context, number), 'earthing-sheet-%d' % (number + 1))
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
                block = result_block(context, number, title, 'result-%s-%d' % (option.key, number + 1), overlay)
                if block is not None:
                    sheets.append(block)
        return sheets or None
