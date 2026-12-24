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
(ADR 0071 D5, ADR 0072, ADR 0073). Each drawing is printed at full size on a page
of the size of its sheet, without the reference grid and the title block; the
legend goes in a box where the title block was."""

import base64
import math

from ....core import constants
from ....model import resultoverlay
from ....symbols import earthing as symbol_earthing, overlay as symbol_overlay
from ....symbols.scene import sheet_scene, sheet_svg
from ..content import Figure, Sheet
from ..sheetsize import PT, box_holds, box_place, frame_of, paper_scale, report_page
from .base import Option, SectionKind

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


def _extents(boxes):
    """``(left, top, right, bottom)`` around ``(x, y, width, height)`` boxes"""
    return (min(min(x, x + w) for x, _y, w, _h in boxes), min(min(y, y + h) for _x, y, _w, h in boxes),
            max(max(x, x + w) for x, _y, w, _h in boxes), max(max(y, y + h) for _x, y, _w, h in boxes))


def _ident(model):
    """Drawing number and revision of a sheet, as in its title block"""
    number, revision = (model.fields[key]['value'] for key in ('drawing_no', 'rev'))
    return ', '.join(part for part in (number and 'Drawing ' + number, revision and 'Rev. ' + revision) if part)


def sheet_block(context, number, title, anchor, nodes=False, below='', above='', places=(), legend=(), note='',
                fit=False):
    """:class:`..content.Sheet` of a drawing, None if it has no elements.
    ``below`` and ``above``: SVG under and over the elements, on ``places``.
    ``fit``: True for the report paper (D6), otherwise full size on the paper of
    the sheet"""
    model = context.sheets[number]
    scene = sheet_scene(model)
    if not nodes:
        scene['elements'] = [entry for entry in scene['elements'] if entry['code'] not in constants.DISPLAY_ELEMENT_CODES]
    if not scene['elements']:
        return None
    frame = frame_of(model)
    width, height = frame.area
    boxes = [entry['bbox'] for entry in scene['elements']] + [place[1:] for place in places]

    # Step 1: the page, and the printed size of the drawing area of the sheet on
    # it: full size on the paper of the sheet, or on the report paper, reduced
    # only when it is too large for it
    page = report_page(frame, context.paper) if fit else frame
    base = paper_scale(frame, context.paper) if fit else 1
    target = (width*base, height*base)

    # Step 2: what is drawn outside the drawing area. Nothing is cut off: such a
    # drawing is reduced, alone, until all of it fits in the area (D5).
    area = (frame.left/PT, frame.top/PT, (frame.left + width)/PT, (frame.top + height)/PT)
    drawn = _extents(boxes)
    left, top = min(area[0], drawn[0]), min(area[1], drawn[1])
    right, bottom = max(area[2], drawn[2]), max(area[3], drawn[3])
    scale = base*min(1, (area[2] - area[0])/(right - left), (area[3] - area[1])/(bottom - top))
    printed = ((right - left)*PT*scale, (bottom - top)*PT*scale)
    svg = sheet_svg(scene, area=(left, top, right - left, bottom - top), colors=PRINT_COLORS, below=below, above=above)

    # Step 3: the legend box where the title block is, or the free place
    # nearest to it within the drawing area; never over what is drawn (D4). The
    # box and its text keep their size at any scale. Only when the area has no
    # free place, the box may go beside or below it on the page.
    ident = _ident(model)
    words = [entry[1] for entry in legend]
    obstacles = [((min(x, x + w) - left)*PT*scale, (min(y, y + h) - top)*PT*scale, abs(w)*PT*scale, abs(h)*PT*scale)
                 for x, y, w, h in boxes]
    size = frame.box[2:]
    # The title block is in the bottom right corner of the drawing area
    wanted = (target[0] - (width - frame.box[0]), target[1] - (height - frame.box[1]))
    place = None
    if box_holds(size, words, note, ident):
        place = box_place(size, wanted, target, obstacles) or box_place(size, wanted, page.area, obstacles)

    # The title says when parts of the drawing are outside its frame; the
    # template says when the legend is on the next page (in the preview it
    # follows the drawing)
    notice = ''
    if scale < base - 1e-9:
        notice = 'Reduced to %d %%: parts of the drawing are outside the frame of the sheet' % math.floor(scale*100)
    return Sheet(title, anchor, _data_url(svg), round(printed[0], 2), round(printed[1], 2), frame=page,
                 area=(round(target[0], 2), round(target[1], 2)), scale=scale,
                 box=None if place is None else (round(place[0], 2), round(place[1], 2), *size),
                 legend=_legend(legend), note=note, ident=ident, notice=notice)


def result_block(context, number, title, anchor, overlay, fit=False):
    """A sheet with a result over it, None if the sheet has no value"""
    above, places = symbol_overlay.overlay_svg(overlay, context.network, number)
    if not places:
        return None
    return sheet_block(context, number, title, anchor, above=above, places=places,
                       legend=[(symbol_overlay.sign_svg(state, color), words)
                               for state, color, words in symbol_overlay.legend(overlay)],
                       note='Limit: %s' % overlay.limit_caption if overlay.limit_caption else '', fit=fit)


def earthing_block(context, number, title, anchor, fit=False):
    """A sheet with its earthing systems and earth networks, None without any"""
    drawing = symbol_earthing.earthing_drawing(context.network, context.earthing, context.earth_networks, number)
    if not drawing.places:
        return None
    return sheet_block(context, number, title, anchor, below=drawing.below, above=drawing.above, places=drawing.places,
                       legend=drawing.legend, note=EARTHING_NOTE, fit=fit)


def _name(context, number):
    """Name of a sheet with its place among the sheets, as "Board (2/3)": the
    same in every set of drawings, and the sheet number of its title block"""
    name = context.sheets[number].fields['name']['value'] or 'Sheet %d' % (number + 1)
    return '%s (%d/%d)' % (name, number + 1, len(context.sheets))


# Paper of the drawings of a section (ADR 0073 D6)
PAPER = Option('paper', 'Paper of the drawings', 'sheet',
               choices=(('sheet', 'Paper of each sheet'), ('report', 'Report paper')),
               tooltip='Paper of each sheet: drawings at full size.\nReport paper: only drawings too large for it are reduced.')


def _fit(context, section):
    """True when the drawings of a section go on the report paper"""
    return section.option('paper') == 'report'


class DrawingsSection(SectionKind):
    kind = 'drawings'
    label = default_title = 'Drawings'
    default_orientation = 'landscape'
    fixed_pages = True
    options = (Option('nodes', 'Show the node numbers', True, tooltip='Shown after the analysis is run.'),
               Option('earthing', 'Print the earthing on drawings', True,
                      tooltip='Each sheet again, with its earthing systems and the connections to the earth networks.'),
               PAPER)

    def build(self, context, section):
        fit = _fit(context, section)
        sheets = [sheet_block(context, number, _name(context, number), 'sheet-%d' % (number + 1), section.option('nodes'),
                              fit=fit)
                  for number in range(len(context.sheets))]
        if section.option('earthing'):
            sheets += [earthing_block(context, number, 'Earthing - %s' % _name(context, number), 'earthing-sheet-%d' % (number + 1),
                                      fit=fit)
                       for number in range(len(context.sheets))]
        return [sheet for sheet in sheets if sheet is not None] or None


# Results printed by default
DEFAULT_OVERLAYS = ('voltage_drop', 'loading', 'ik3_max')


class OverlaysSection(SectionKind):
    kind = 'overlays'
    label = default_title = 'Results on drawings'
    default_orientation = 'landscape'
    fixed_pages = True
    overlays = tuple(Option(key, caption, key in DEFAULT_OVERLAYS) for key, caption in resultoverlay.overlay_choices())
    options = overlays + (PAPER,)
    needs_results = True

    def build(self, context, section):
        fit = _fit(context, section)
        sheets = []
        for option in self.overlays:
            if not section.option(option.key):
                continue
            overlay = context.overlay(option.key)
            for number in range(len(context.sheets)):
                title = '%s - %s' % (option.caption, _name(context, number))
                block = result_block(context, number, title, 'result-%s-%d' % (option.key, number + 1), overlay, fit)
                if block is not None:
                    sheets.append(block)
        return sheets or None
