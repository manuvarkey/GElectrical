# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Figure of a protection coordination study for the report (ADR 0078).

The printed form of the combined coordination view (ADR 0075): the time-current,
let-through I²t and cut-off peak graphs above each other on one current axis,
with a bar for each check below them.

:func:`build_plot` places the curves of ``model/coordination.py`` and the checks
of ``model/coordinationstudy.py`` on the axes. :func:`draw_plot` writes the SVG.
Nothing is decided here: every status and limit comes from the engine.

Sizes are in points."""

import base64
import math
from dataclasses import dataclass, field, replace
from html import escape

from ..core import constants
from ..model.coordination import (LEVEL_ROLES, ROLE_DAMAGE, ROLE_DEVICE, ROLE_LET_THROUGH, ROLE_LIMIT, ROLE_PROSPECTIVE,
                                  ROLE_STARTING)
from ..model.coordinationstudy import (GROUP_EARTH, GROUP_PROTECTION, GROUP_SELECTIVITY, NOT_PROTECTED, PANEL_ENERGY,
                                       PANEL_PEAK, PANEL_TIME, PROTECTED)
from ..model.earthselectivity import NO_TRIP
from ..model.selectivity import FAULT_LG, NOT_PROVEN, NOT_SELECTIVE, SELECTIVE
from .graph import Axis, _num, _text_width

# Colours of the elements, those of the charts in the application (light theme)
COLOURS = ('#2563eb', '#d97706', '#16a34a', '#7c3aed', '#db2777', '#0891b2', '#65a30d', '#9f1239', '#475569', '#c026d3',
           '#78350f', '#0f766e')
COLOUR_AXIS, COLOUR_GRID, COLOUR_MINOR = '#1d2733', '#cfd6dc', '#e9edf0'
COLOUR_LIMIT, COLOUR_REFERENCE = '#b91c1c', '#6b7280'
OK, BAD, UNKNOWN, NONE = 'ok', 'bad', 'unknown', 'none'
TONES = {SELECTIVE: OK, PROTECTED: OK, NOT_SELECTIVE: BAD, NOT_PROTECTED: BAD, NOT_PROVEN: UNKNOWN, NO_TRIP: NONE}
# Tone -> fill and line of a bar
BAR_COLOURS = {OK: ('#cfe8d6', '#166534'), BAD: ('#f6cfcf', '#b91c1c'), UNKNOWN: ('#f3e1c2', '#854d0e'),
               NONE: ('#eef0f2', '')}

WIDTH = 480                    # of the figure: the text width of an A4 page
# Height of the time graph with 1, 2 or 3 graphs, so that a figure and its table
# fit on a page, and that of the lower ones
TIME_HEIGHTS, LOW_HEIGHT = (300, 255, 225), 92
PANEL_GAP = 11
ROW_STEP, BAR_HEIGHT, GROUP_GAP = 13, 9, 5
MARGIN = 3
FADED = 0.3                    # opacity of a curve above the largest fault
MAX_LABEL = 26                 # letters of a row label

_GRAPHS = {PANEL_TIME: 'line', PANEL_ENERGY: 'energy', PANEL_PEAK: 'peak'}
_PANEL_NAMES = {PANEL_TIME: 'Time (s)', PANEL_ENERGY: 'I²t (A²s)', PANEL_PEAK: 'Peak (A)'}


@dataclass(frozen=True)
class Curve:
    """``kind``: role of the curve. ``fade_from``: current above which it is
    pale. ``faint``: pale as a whole"""
    kind: str
    colour: str
    points: tuple
    closed: bool = False
    fade_from: float = math.inf
    faint: bool = False


@dataclass(frozen=True)
class Level:
    """A limit on the y axis with its short name, drawn over the currents
    where it counts"""
    value: float
    badge: str
    colour: str
    i_lo: float = 0
    i_hi: float = math.inf
    dashed: bool = False


@dataclass(frozen=True)
class Panel:
    label: str
    y_limits: tuple
    curves: tuple
    levels: tuple


@dataclass(frozen=True)
class Bar:
    """One check: ``parts`` are ``(from, to, tone, text)``, ``mark`` is the
    selectivity limit Is"""
    label: str
    parts: tuple
    mark: float = None
    first: bool = False        # of its group


@dataclass(frozen=True)
class Plot:
    x_label: str
    x_limits: tuple
    panels: tuple
    bars: tuple
    names: tuple               # (name, colour, is a device) of each element
    notes: tuple = field(default=())   # (line style, meaning) in use


def _decades(values):
    """Whole decades around the positive values, or None without any"""
    values = [value for value in values if value and 0 < value < math.inf]
    if not values:
        return None
    low = math.floor(math.log10(min(values)) + 1e-9)
    return 10.0**low, 10.0**max(math.ceil(math.log10(max(values)) - 1e-9), low + 1)


def build_plot(graphs, checks, ranges, elements, base_kv, ground=False):
    """:class:`Plot` of one study.

    ``graphs``: ``coordination.coordination_dataset`` of ``elements``
    (``{key: element}`` in the same order) at the voltage ``base_kv``.
    ``checks`` and ``ranges``: from ``coordinationstudy.study``, only those to
    show. ``ground``: the earth fault figure, with the ground and the line
    curves on the time graph alone."""
    keys = list(elements)

    def scale(vn_kv):
        return vn_kv/base_kv if vn_kv and base_kv else 1.0

    joined = _same_curves(graphs, keys, ground)
    distinct = list(dict.fromkeys(joined.values()))
    colours = {key: COLOURS[distinct.index(joined[key]) % len(COLOURS)] for key in keys}
    top = {item['ekey']: item['ik_max_a']*scale(item['vn_kv']) for item in ranges if item['ik_max_a']}
    # An upper device sees only a part of an L-G fault behind a transformer: for
    # that fault its line curve lies further to the right
    shifts = {check['device']: 1/strip['share'] for check in checks for strip in check['strips']
              if strip['fault'] == FAULT_LG and strip['share'] < 1}
    used = {PANEL_TIME} | {panel for check in checks for panel in check['panels']}
    limits = [level for check in checks for level in check['levels']]
    panels, shown, notes = [], set(), {}

    # Step 1: the graphs that a check uses
    for panel in (PANEL_TIME, PANEL_ENERGY, PANEL_PEAK):
        graph = graphs.get(_GRAPHS[panel])
        if panel not in used or (ground and panel != PANEL_TIME) or graph is None:
            continue
        items = list(graph['items'])
        if ground and 'ground' in graphs:
            items = [item for item in items if item['role'] == ROLE_DEVICE] + list(graphs['ground']['items'])
        curves, levels = [], []
        for item in items:
            key = keys[item['element']] if item['element'] is not None else None
            model, role = item['model'], item['role']
            if not len(model['xval']):
                continue
            points = tuple(zip(map(float, model['xval']), map(float, model['yval'])))
            if role in (ROLE_DEVICE, ROLE_LET_THROUGH, ROLE_DAMAGE, ROLE_STARTING):
                shown.add(key)
                if joined[key] != key:
                    continue   # drawn with the first element that has these curves
                device = role in (ROLE_DEVICE, ROLE_LET_THROUGH)
                curve = Curve(role, colours[key], points, role == ROLE_DEVICE, top.get(key, math.inf) if device else math.inf)
                curves.append(curve)
                if curve.fade_from < max(x for x, _y in points):
                    notes['faded'] = 'Pale: above the largest fault current'
                if role == ROLE_DEVICE and item['curve'] != 'pcurve_g' and key in shifts:
                    curves.append(replace(curve, points=tuple((x*shifts[key], y) for x, y in points), faint=True))
                    notes['shifted'] = 'Pale, second curve: as seen for an L-G fault below the transformer'
                if role in (ROLE_DAMAGE, ROLE_STARTING):
                    notes[role] = 'Damage curve' if role == ROLE_DAMAGE else 'Inrush or starting current'
            elif role == ROLE_PROSPECTIVE:
                curves.append(Curve(role, COLOUR_REFERENCE, points))
                notes[role] = 'Without current limiting'
            elif role == ROLE_LIMIT:
                levels.append(Level(points[0][1], '%g s' % points[0][1], COLOUR_LIMIT, dashed=True))
            elif item.get('symbol'):
                # A limit of a line or device, over the currents at which a check uses it
                spans = [level for level in limits if level['ekey'] == key and level['panel'] == panel]
                if spans and not item['symbol'].startswith('k²S² PE'):
                    levels.append(Level(points[0][1], item['symbol'], colours[key],
                                        min(level['i_lo']*scale(level['vn_kv']) for level in spans),
                                        max(level['i_hi']*scale(level['vn_kv']) for level in spans)))
        y_limits = tuple(graph['y_limits'][:2])
        if panel != PANEL_TIME:
            values = [y for curve in curves if curve.kind != ROLE_PROSPECTIVE for _x, y in curve.points]
            found = _decades(values + [level.value for level in levels])
            # Two decades or more, so that a limit alone does not fill the graph
            y_limits = (min(found[0], found[1]/100), found[1]) if found else y_limits
        panels.append(Panel(_PANEL_NAMES[panel], y_limits, tuple(curves), tuple(levels)))

    # Step 2: the current axis, from where the first curve starts to the largest fault
    starts = [min(x for x, _y in curve.points) for panel in panels for curve in panel.curves
              if curve.kind != ROLE_PROSPECTIVE]
    faults = list(top.values()) + [strip['i_max_a']*scale(strip['vn_kv']) for check in checks for strip in check['strips']]
    ends = [x for panel in panels for curve in panel.curves if curve.kind == ROLE_DEVICE for x, _y in curve.points]
    x_limits = _decades(starts + (faults or ends)) or tuple(constants.GRAPH_PROT_CURRENT_LIMITS[:2])

    # Step 3: the bars
    bars, group = [], None
    for check in checks:
        for index, strip in enumerate(strip for strip in check['strips'] if strip['intervals']):
            bars.append(_bar(check, strip, index, scale(strip['vn_kv']), x_limits, elements, check['group'] != group))
            group = check['group']
    voltages = {item['vn_kv'] for item in ranges if item['vn_kv']}
    # Step 4: the names; elements with the same curves have one entry
    names = []
    for first in distinct:
        members = [elements[key] for key in keys if joined[key] == first and key in shown]
        if members:
            names.append(('%s (%s)' % (', '.join(str(e.fields['ref']['value']) for e in members), members[0].name),
                          colours[first], members[0].code in constants.PROTECTION_ELEMENT_CODES))
    return Plot('Current at %g kV (A)' % base_kv if base_kv and len(voltages) > 1 else 'Current (A)', x_limits,
                tuple(panels), tuple(bars), tuple(names), tuple(notes.items()))


def _same_curves(graphs, keys, ground):
    """``{key: first key with the same curves}``. The feeders of a board often
    have equal devices, and their curves would cover each other."""
    roles = (ROLE_DEVICE, ROLE_LET_THROUGH, ROLE_DAMAGE, ROLE_STARTING, *LEVEL_ROLES)
    curves = {key: [] for key in keys}
    for name, graph in graphs.items():
        if name == 'ground' and not ground:
            continue
        for item in graph['items']:
            if item['role'] in roles and item['element'] is not None and len(item['model']['xval']):
                curves[keys[item['element']]].append((name, item['role'], tuple(item['model']['xval']),
                                                      tuple(item['model']['yval'])))
    first = {}
    return {key: first.setdefault(tuple(curves[key]), key) if curves[key] else key for key in keys}


def pair_name(check, elements):
    """The two elements of a check, from the supply down"""
    return ' → '.join(str(elements[check[side]].fields['ref']['value']) for side in ('device', 'element'))


def _bar(check, strip, index, scale, x_limits, elements, first):
    below = {GROUP_SELECTIVITY: '< Itrip', GROUP_EARTH: '< Ik min'}.get(check['group'], '')
    parts = [(x_limits[0], strip['intervals'][0]['i_lo']*scale, NONE, below)]
    parts += [(part['i_lo']*scale, part['i_hi']*scale, TONES[part['status']], '') for part in strip['intervals']]
    parts.append((strip['i_max_a']*scale, x_limits[1], NONE, '> Ik max'))
    limit = strip['is_a'] if strip['is_a'] is not None and strip['is_a'] < strip['i_max_a'] else None
    # A second strip of a check is for its line to ground fault
    return Bar('L-G' if index else pair_name(check, elements), tuple(part for part in parts if part[1] > part[0]),
               limit*scale if limit is not None else None, first)


# Drawing

def _tick(value):
    """``10 k`` for 10,000"""
    for factor, letter in ((1e9, ' G'), (1e6, ' M'), (1e3, ' k')):
        if value >= factor*(1 - 1e-9):
            return '%g%s' % (value/factor, letter)
    return '%g' % value


def _short(text):
    return text if len(text) <= MAX_LABEL else text[:MAX_LABEL - 1] + '…'


def _spread(centres, height, low, high):
    """Tops of the badges of one axis: at their lines, moved so that they do not overlap"""
    order = sorted(range(len(centres)), key=lambda index: centres[index])
    tops = [0.0]*len(centres)
    edge = low
    for index in order:
        tops[index] = max(centres[index] - height/2, edge)
        edge = tops[index] + height + 1
    # Too far down: push them up again from the bottom
    edge = high
    for index in reversed(order):
        tops[index] = min(tops[index], edge - height)
        edge = tops[index] - 1
    return tops


class _Canvas:
    def __init__(self, size):
        self.out, self.defs, self.size = [], [], size

    def add(self, markup, *values):
        self.out.append(markup % tuple(_num(v) if isinstance(v, (int, float)) else v for v in values))

    def text(self, x, y, text, anchor='start', colour=COLOUR_AXIS, extra=''):
        self.add('<text x="%s" y="%s" text-anchor="%s" fill="%s"%s>%s</text>', x, y, anchor, colour, extra, escape(text))

    def clip(self, x, y, width, height):
        """Name of a clip area"""
        name = 'c%d' % len(self.defs)
        self.defs.append('<clipPath id="%s"><rect x="%s" y="%s" width="%s" height="%s"/></clipPath>'
                         % (name, *map(_num, (x, y, max(width, 0), height))))
        return name


def _hatch(points, step=5.0):
    """Diagonal lines inside a polygon, as path data. They are worked out here,
    as a pattern fill is drawn as an image in the PDF."""
    out = []
    sums = [x + y for x, y in points]
    offset = math.ceil(min(sums)/step)*step + 1e-6
    while offset < max(sums):
        # Where the line x + y = offset crosses the sides, in pairs
        crossings = []
        for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
            s1, s2 = x1 + y1 - offset, x2 + y2 - offset
            if (s1 < 0) != (s2 < 0):
                part = s1/(s1 - s2)
                crossings.append((x1 + (x2 - x1)*part, y1 + (y2 - y1)*part))
        crossings.sort()
        for start, end in zip(crossings[::2], crossings[1::2]):
            out.append('M%s %sL%s %s' % tuple(map(_num, (*start, *end))))
        offset += step
    return ''.join(out)


def _draw_curve(canvas, curve, px, py, area):
    left, top, width, height = area
    # Values far outside the axes are moved to just outside, so that the
    # hatching has no thousands of lines outside the graph
    points = [(min(max(px(x), left - 50), left + width + 50), min(max(py(y), top - 50), top + height + 50))
              for x, y in curve.points]
    path = 'M' + 'L'.join('%s %s' % (_num(x), _num(y)) for x, y in points) + ('Z' if curve.closed else '')
    if curve.closed:
        body = ('<path d="%s" fill="%s" fill-opacity="0.12" stroke="%s" stroke-width="1"/>'
                '<path d="%s" fill="none" stroke="%s" stroke-width="0.35" stroke-opacity="0.7"/>'
                % (path, curve.colour, curve.colour, _hatch(points), curve.colour))
    else:
        dash = {ROLE_STARTING: ' stroke-dasharray="9 3"'}.get(curve.kind, '')
        body = '<path d="%s" fill="none" stroke="%s" stroke-width="%s"%s/>' % (
            path, curve.colour, '0.8' if curve.kind == ROLE_PROSPECTIVE else '1.3', dash)
        if curve.kind != ROLE_PROSPECTIVE and len(points) <= 30:
            body += ''.join('<circle cx="%s" cy="%s" r="1.6" fill="#ffffff" stroke="%s" stroke-width="0.8"/>'
                            % (_num(x), _num(y), curve.colour) for x, y in points)
    # The part above the largest fault is pale
    split = min(max(px(curve.fade_from), left), left + width) if curve.fade_from < math.inf else left + width
    if curve.faint:
        split = left
    if split > left:
        canvas.add('<g clip-path="url(#%s)">%s</g>', canvas.clip(left, top, split - left, height), body)
    if split < left + width:
        canvas.add('<g clip-path="url(#%s)"><g opacity="%s">%s</g></g>',
                   canvas.clip(split, top, left + width - split, height), FADED, body)


def _draw_panel(canvas, panel, xaxis, area, last):
    left, top, width, height = area
    size = canvas.size
    yaxis = Axis((*panel.y_limits, None, 'log'), ())

    def px(value):
        return left + xaxis.fraction(value)*width

    def py(value):
        return top + (1 - yaxis.fraction(value))*height

    # Step 1: grid and ticks
    xmajor, xminor = xaxis.ticks(width, size*4)
    ymajor, yminor = yaxis.ticks(height, size*1.5)
    for xs, ys, colour in ((xminor, yminor, COLOUR_MINOR), (xmajor, ymajor, COLOUR_GRID)):
        path = ''.join('M%s %sv%s' % tuple(map(_num, (px(x), top, height))) for x in xs if xaxis.inside(x))
        path += ''.join('M%s %sh%s' % tuple(map(_num, (left, py(y), width))) for y in ys if yaxis.inside(y))
        canvas.add('<path d="%s" fill="none" stroke="%s" stroke-width="0.5"/>', path, colour)
    for y in ymajor:
        if yaxis.inside(y):
            canvas.text(left - 4, py(y) + size*0.35, _tick(y), 'end')
    if last:
        for x in xmajor:
            if xaxis.inside(x):
                canvas.text(px(x), top + height + size*1.3, _tick(x), 'middle')
    middle = top + height/2
    canvas.text(size, middle, panel.label, 'middle', extra=' transform="rotate(-90 %s %s)"' % (_num(size), _num(middle)))
    # Step 2: curves, those without a check behind the others
    for curve in sorted(panel.curves, key=lambda curve: (curve.kind != ROLE_PROSPECTIVE, not curve.faint)):
        _draw_curve(canvas, curve, px, py, (left, top, width, height))
    # Step 3: limits, with their names in badges on the axis
    levels = [level for level in panel.levels if yaxis.inside(level.value)]
    box = size + 3
    for level, start in zip(levels, _spread([py(level.value) for level in levels], box, top - box/2, top + height + box/2)):
        y = py(level.value)
        x1, x2 = (min(max(px(value), left), left + width) if 0 < value < math.inf else edge
                  for value, edge in ((level.i_lo, left), (level.i_hi, left + width)))
        canvas.add('<path d="M%s %sH%s" fill="none" stroke="%s" stroke-width="0.5" stroke-opacity="0.45"/>',
                   left, y, x1, level.colour)
        canvas.add('<path d="M%s %sH%s" fill="none" stroke="%s" stroke-width="0.9"%s/>', x1, y, x2, level.colour,
                   ' stroke-dasharray="3 2"' if level.dashed else '')
        wide = _text_width(level.badge, size) + 5
        canvas.add('<path d="M%s %sL%s %s" stroke="%s" stroke-width="0.7"/>', left, y, left - 5, start + box/2, level.colour)
        canvas.add('<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="#ffffff" stroke="%s" stroke-width="0.7"/>',
                   left - 5 - wide, start, wide, box, level.colour)
        canvas.text(left - 5 - wide/2, start + box/2 + size*0.35, level.badge, 'middle')
    canvas.add('<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="%s" stroke-width="0.7"/>',
               left, top, width, height, COLOUR_AXIS)


# Signs of the bars as paths in a box of -3..3, so that they need no font
_SIGNS = {OK: 'M-2.4 0L-0.8 1.8L2.4 -1.8', BAD: 'M-2 -2L2 2M-2 2L2 -2',
          UNKNOWN: 'M-1.5 -1.2A1.5 1.5 0 1 1 0.4 0.2Q0 0.5 0 1.1M0 2.2V2.6'}


def _draw_bar(canvas, bar, px, left, top):
    size, middle = canvas.size, top + BAR_HEIGHT/2
    canvas.text(left - 4, middle + size*0.35, _short(bar.label), 'end')
    for start, end, tone, text in bar.parts:
        fill, line = BAR_COLOURS[tone]
        x, width = px(start), max(px(end) - px(start), 0.8)
        canvas.add('<rect x="%s" y="%s" width="%s" height="%s" fill="%s"%s/>', x, top, width, BAR_HEIGHT, fill,
                   ' stroke="%s" stroke-width="0.7"' % line if line else '')
        if text and width > _text_width(text, size) + 4:
            canvas.text(x + width/2, middle + size*0.35, text, 'middle', COLOUR_REFERENCE)
        elif tone in _SIGNS and width > 8:
            canvas.add('<path transform="translate(%s %s)" d="%s" fill="none" stroke="%s" stroke-width="1.1" '
                       'stroke-linecap="round"/>', x + width/2, middle, _SIGNS[tone], line)
    if bar.mark is not None:
        canvas.add('<path d="M%s %sv%s" stroke="%s" stroke-width="1.8"/>', px(bar.mark), top - 1, BAR_HEIGHT + 2, COLOUR_AXIS)


def _draw_names(canvas, plot, left, top, width):
    """The names of the elements and the line styles, in rows. Returns the
    height used"""
    size = canvas.size
    entries = [(name, 'area' if device else 'line', colour) for name, colour, device in plot.names]
    entries += [(text, kind, COLOUR_REFERENCE) for kind, text in plot.notes]
    x, y = left, top + size
    for text, kind, colour in entries:
        wide = 22 + _text_width(text, size) + 8
        if x > left and x + wide > left + width:
            x, y = left, y + size*1.5
        middle = y - size*0.35
        if kind in ('area', 'faded', 'shifted'):
            canvas.add('<rect x="%s" y="%s" width="18" height="%s" fill="%s" fill-opacity="0.2" stroke="%s" '
                       'stroke-width="0.8"%s/>', x, middle - 2.5, 5, colour, colour, '' if kind == 'area' else ' opacity="0.45"')
        else:
            canvas.add('<path d="M%s %sh18" stroke="%s" stroke-width="%s"%s/>', x, middle, colour,
                       '0.8' if kind == ROLE_PROSPECTIVE else '1.3',
                       ' stroke-dasharray="4.5 2"' if kind == ROLE_STARTING else '')
            if kind in ('line', ROLE_DAMAGE):
                canvas.add('<circle cx="%s" cy="%s" r="1.6" fill="#ffffff" stroke="%s" stroke-width="0.8"/>', x + 9, middle, colour)
        canvas.text(x + 22, y, text)
        x += wide
    return y - top + size*0.5


def draw_plot(plot, font):
    """SVG document of a plot. ``font``: ``(family, size)``"""
    size = min(float(font[1]), 8.0)
    canvas = _Canvas(size)
    # Step 1: left margin for the longest name of a bar, or badge beside the
    # name of the axis
    badges = [_text_width(level.badge, size) + 5 for panel in plot.panels for level in panel.levels]
    labels = [_text_width(_short(bar.label), size) for bar in plot.bars]
    left = MARGIN + 6 + max([size*1.6 + wide for wide in badges] + labels + [size*4.6])
    width = WIDTH - left - MARGIN - size*1.2
    xaxis = Axis((*plot.x_limits, None, 'log'), ())
    # Step 2: the graphs
    top = MARGIN + size*0.8
    for index, panel in enumerate(plot.panels):
        last = index == len(plot.panels) - 1
        height = LOW_HEIGHT if index else TIME_HEIGHTS[min(len(plot.panels), 3) - 1]
        _draw_panel(canvas, panel, xaxis, (left, top, width, height), last)
        top += height + (0 if last else PANEL_GAP)
    top += size*2.6
    canvas.text(left + width/2, top, plot.x_label, 'middle')
    top += size*0.9
    # Step 3: the bars, with room between the groups of checks
    for index, bar in enumerate(plot.bars):
        top += GROUP_GAP if bar.first and index else 0
        _draw_bar(canvas, bar, lambda value: left + min(max(xaxis.fraction(value), 0), 1)*width, left, top)
        top += ROW_STEP
    # Step 4: names
    height = top + 3 + _draw_names(canvas, plot, MARGIN, top + 3, WIDTH - 2*MARGIN) + MARGIN
    family = str(font[0] or '').replace('"', '').replace("'", '').strip() or 'sans-serif'
    family = family if family in ('monospace', 'sans-serif', 'serif') else "'%s', sans-serif" % family
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%spt" height="%spt" viewBox="0 0 %s %s" font-family="%s" '
            'font-size="%s"><defs>%s</defs>%s</svg>'
            % (_num(WIDTH), _num(height), _num(WIDTH), _num(height), escape(family), _num(size), ''.join(canvas.defs),
               ''.join(canvas.out)))


def data_url(svg):
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode('utf-8')).decode('ascii')
