# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Vector scenes of drawings for SVG front ends (milestone M7).

A *scene* is the drawing as data that a web view can display without any
engineering knowledge: per element its placement, ports, extents and symbol
layers. Schematic layers are lists of SVG path items (``d`` strings in
element-local drawing units); text layers are laid-out label lines (baseline
positions, font size in drawing units), computed here with the active text
backend so that labels are formatted and measured in Python only
(docs/architecture/schematic-editor.md, principle 6).

The conversion follows the Cairo renderer (:mod:`gelectrical.symbols.render`)
primitive by primitive; ``tests/engine/test_symbol_scene.py`` rasterises the
generated SVG and compares it with the Cairo output.

Headless: no GTK, no Cairo context needed (text metrics use the text backend).
"""

import math
from xml.sax.saxutils import escape, quoteattr

from ..core import constants, style
from .geometry import layout_element, text_items
from .text import get_text_backend, POINTS_TO_UNITS, BOLD_WEIGHT

SCENE_VERSION = 1

# Stroke widths by width code (drawing units), as render._set_line_width
STROKE_WIDTHS = {
    'thin': constants.STROKE_WIDTH_THIN,
    'normal': constants.STROKE_WIDTH_NORMAL,
    'thick': constants.STROKE_WIDTH_THICK,
    'thicker': constants.STROKE_WIDTH_EXTRATHICK,
}

_FULL_TURN = 2*math.pi


def _num(value):
    """Compact decimal text of a coordinate (3 decimals, no trailing zeros)"""
    text = ('%.3f' % value).rstrip('0').rstrip('.')
    return '0' if text in ('-0', '') else text


def _pt(x, y):
    return _num(x) + ' ' + _num(y)


def _width_code(code):
    return code if code in STROKE_WIDTHS else 'normal'


def _arc(cx, cy, r, t0, t1, move):
    """SVG path text of a Cairo ``arc`` (positive angles, degrees in t0/t1
    already converted to radians). ``move``: start with M (no current point)
    instead of the line Cairo draws from the current point."""
    while t1 < t0:
        t1 += _FULL_TURN
    sweep = t1 - t0
    x0, y0 = cx + r*math.cos(t0), cy + r*math.sin(t0)
    start = ('M ' if move else 'L ') + _pt(x0, y0)
    if r <= 0:
        return start
    if sweep >= _FULL_TURN - 1e-4:
        # Full circle: two half arcs (an SVG arc cannot end at its start)
        xm, ym = cx + r*math.cos(t0 + math.pi), cy + r*math.sin(t0 + math.pi)
        rr = _num(r) + ' ' + _num(r)
        return '%s A %s 0 0 1 %s A %s 0 0 1 %s' % (start, rr, _pt(xm, ym), rr, _pt(x0, y0))
    x1, y1 = cx + r*math.cos(t1), cy + r*math.sin(t1)
    large = 1 if sweep > math.pi else 0
    return '%s A %s %s 0 %d 1 %s' % (start, _num(r), _num(r), large, _pt(x1, y1))


def path_items(schem_model):
    """SVG path items of a schematic model: ``{'d', 'fill', 'dash', 'width'}``
    with coordinates in element-local drawing units (multiples of ``M``
    applied). ``fill`` items are filled and not stroked, like the Cairo
    renderer; ``dash`` is the Cairo dash array (drawing units)."""
    M = constants.M
    PI = constants.PI
    rad = lambda degrees: degrees*PI/180
    items = []
    for item in schem_model or []:
        kind = item[0]
        fill = False
        if kind == 'LINE':
            (x0, y0), (x1, y1) = item[1], item[2]
            d = 'M %s L %s' % (_pt(M*x0, M*y0), _pt(M*x1, M*y1))
            dash, width = item[3], 'normal' if len(item) == 4 else item[4]
        elif kind == 'CURVE':
            pts = [(M*p[0], M*p[1]) for p in item[1:5]]
            d = 'M %s C %s %s %s' % tuple(_pt(*p) for p in pts)
            dash, width = item[5], 'normal' if len(item) == 6 else item[6]
        elif kind == 'ARC':
            (cx, cy), r = item[1], item[2]
            d = _arc(M*cx, M*cy, M*r, rad(item[3]), rad(item[4]), move=True)
            dash, width = item[5], 'normal' if len(item) == 6 else item[6]
        elif kind == 'CIRCLE':
            (cx, cy), r = item[1], item[2]
            d = _arc(M*cx, M*cy, M*r, 0, 2*PI, move=True) + ' Z'
            fill = bool(item[3])
            dash, width = item[4], 'normal' if len(item) == 5 else item[5]
        elif kind == 'RECT':
            (x, y), w, h = item[1], M*item[2], M*item[3]
            x, y = M*x, M*y
            d = 'M %s L %s L %s L %s Z' % (_pt(x, y), _pt(x + w, y), _pt(x + w, y + h), _pt(x, y + h))
            fill = bool(item[4])
            dash, width = item[5], 'normal' if len(item) == 6 else item[6]
        elif kind == 'PATH':
            cx, cy = M*item[1][0], M*item[1][1]
            parts = ['M ' + _pt(cx, cy)]
            for sub in item[5]:
                if sub[0] == 'LINE':
                    cx, cy = cx + M*sub[1][0], cy + M*sub[1][1]
                    parts.append('L ' + _pt(cx, cy))
                elif sub[0] == 'CURVE':
                    p1 = (cx + M*sub[1][0], cy + M*sub[1][1])
                    p2 = (cx + M*sub[2][0], cy + M*sub[2][1])
                    p3 = (cx + M*sub[3][0], cy + M*sub[3][1])
                    parts.append('C %s %s %s' % (_pt(*p1), _pt(*p2), _pt(*p3)))
                    cx, cy = p3
                elif sub[0] == 'ARC':
                    (ax, ay), r = sub[1], M*sub[2]
                    t0, t1 = rad(sub[3]), rad(sub[4])
                    parts.append(_arc(M*ax, M*ay, r, t0, t1, move=False))
                    while t1 < t0:
                        t1 += _FULL_TURN
                    cx, cy = M*ax + r*math.cos(t1), M*ay + r*math.sin(t1)
            fill = bool(item[2])
            if fill:
                parts.append('Z')
            d = ' '.join(parts)
            dash, width = item[3], item[4]
        else:
            continue
        items.append({'d': d, 'fill': fill, 'dash': [float(v) for v in (dash or [])],
                      'width': _width_code(width)})
    return items


def tone_of(color, default='normal'):
    """Theme tone of a legacy colour (``None``: the element's tone)"""
    if color is None:
        return default
    tones = ((style.COLOR_NORMAL, 'normal'), (style.COLOR_INACTIVE, 'inactive'),
             (style.COLOR_SELECTED_WARNING, 'warning'), (style.COLOR_OVERLAY_BG, 'overlay-bg'),
             (style.COLOR_OVERLAY_TEXT, 'overlay-text'), (style.COLOR_SELECTED, 'selected'))
    for value, tone in tones:
        if color.lower() == value.lower():
            return tone
    return default


def text_lines(element, text_model):
    """Label lines of a text model: ``{'text', 'x', 'y', 'size', 'bold',
    'width'}`` with (x, y) the left end of the baseline and ``width`` the
    measured line width, in element-local units.

    Views draw each line stretched to ``width`` (SVG ``textLength``): browser
    engines round glyph advances differently at small sizes, and the element
    boxes are sized from these widths."""
    backend = get_text_backend()
    lines = []
    for item in text_items(element, text_model or []):
        ascent, line_height, layout = backend.layout_lines(item['text'], style.SCHEM_FONT_FACE,
                                                           item['size'], item['weight'])
        x0, y0, w, _h = item['extents']
        for line_no, (line, width) in enumerate(layout):
            if not line:
                continue
            if item['alignment'] == 'center':
                dx = (w - width)/2
            elif item['alignment'] == 'right':
                dx = w - width
            else:
                dx = 0
            lines.append({'text': line, 'x': round(x0 + dx, 3), 'y': round(y0 + ascent + line_no*line_height, 3),
                          'size': round(item['size']*POINTS_TO_UNITS, 3),
                          'bold': item['weight'] >= BOLD_WEIGHT, 'width': round(width, 3)})
    return lines


def transform(element):
    """SVG transform of an element (``render._element_transform``)"""
    if element.orientation == 'horizontal':
        return 'matrix(0 -1 1 0 %s %s)' % (_num(element.x), _num(element.y))
    return 'translate(%s %s)' % (_num(element.x), _num(element.y))


def model_layers(models, element=None):
    """Scene layers of ``(kind, model, tone)`` with kind ``'schem'`` or
    ``'text'``. ``element``: the network element whose values the labels show;
    None for a drawing that belongs to no element, such as a section through
    the soil"""
    layers = []
    for kind, model, tone in models:
        if kind == 'schem':
            layers.append({'kind': 'schem', 'tone': tone, 'items': path_items(model)})
        elif kind == 'text':
            layers.append({'kind': 'text', 'tone': tone, 'lines': text_lines(element, model)})
    return layers


def element_layers(element, tone='normal'):
    """Symbol layers of an element as scene layers (also updates extents)"""
    return model_layers([(kind, model, tone_of(color, tone)) for kind, model, color in layout_element(element)],
                        element)


def element_tone(element):
    """Tone used by ``DrawingModel.draw_model`` (unlinked references warn)"""
    if element.code in constants.REFERENCE_CODES and element.fields['ref']['value'] in ('', '?', 'CR?'):
        return 'warning'
    return 'normal'


def element_scene(element, element_id=None, ids=None):
    """Scene entry of a placed element; ``ids`` maps element indices of its
    sheet to identifiers (assembly children)"""
    layers = element_layers(element, element_tone(element))
    entry = {
        'id': element_id,
        'code': element.code,
        'x': element.x,
        'y': element.y,
        'orientation': element.orientation,
        'transform': transform(element),
        'ports': [list(p) for p in element.get_ports_global()],
        'bbox': list(element.get_dimensions()),
        'layers': layers,
    }
    if element.code == 'element_wire':
        entry['points'] = [list(p) for p in element.points]
    if element.code == 'element_assembly' and ids is not None:
        entry['children'] = [ids[index] for _page, index in element.get_children() if 0 <= index < len(ids)]
    return entry


def junctions(elements):
    """Points where three or more ports coincide (drawn as junction dots).
    Display aid only: connectivity itself is computed by the network model."""
    counts = {}
    for element in elements:
        if element.code in constants.DISPLAY_ELEMENT_CODES:
            continue
        for x, y in element.get_ports_global():
            counts[(x, y)] = counts.get((x, y), 0) + 1
    return [list(point) for point, count in sorted(counts.items()) if count >= 3]


def sheet_scene(drawing_model, ids=None, sheet_id=None):
    """Scene of one sheet. ``ids``: identifiers of the sheet's elements by
    index (default ``'e<index>'``)."""
    elements = drawing_model.elements
    if ids is None:
        ids = ['e%d' % i for i in range(len(elements))]
    frame = []
    for item in (drawing_model.title_block, drawing_model.template):
        frame.append({'code': item.code, 'x': item.x, 'y': item.y, 'transform': transform(item),
                      'layers': element_layers(item, 'normal')})
    return {
        'version': SCENE_VERSION,
        'id': sheet_id,
        'name': drawing_model.fields['name']['value'],
        'width': drawing_model.fields['page_width']['value'],
        'height': drawing_model.fields['page_height']['value'],
        'grid': drawing_model.grid_width,
        'frame': frame,
        'elements': [element_scene(e, ids[i], ids) for i, e in enumerate(elements)],
        'junctions': junctions(elements),
    }


def symbol_scene(element):
    """Scene of an unplaced element at the origin (catalogue and palette)"""
    layers = element_layers(element)
    return {'code': element.code, 'ports': [list(p) for p in element.get_ports()],
            'bbox': list(element.get_dimensions()), 'layers': layers}


# -- standalone SVG -------------------------------------------------------------

DEFAULT_COLORS = {
    'normal': lambda: style.COLOR_NORMAL,
    'inactive': lambda: style.COLOR_INACTIVE,
    'warning': lambda: style.COLOR_SELECTED_WARNING,
    'overlay-bg': lambda: style.COLOR_OVERLAY_BG,
    'overlay-text': lambda: style.COLOR_OVERLAY_TEXT,
    'selected': lambda: style.COLOR_SELECTED,
    # Filled areas behind other things, such as the layers of the soil
    'area-1': lambda: style.COLOR_AREA_1,
    'area-2': lambda: style.COLOR_AREA_2,
    'area-3': lambda: style.COLOR_AREA_3,
}
# Things that are told apart by colour, such as earth networks: 'series-1' to 'series-8'
SERIES_COLORS = ('#2563eb', '#d97706', '#16a34a', '#7c3aed', '#db2777', '#0891b2', '#65a30d', '#9f1239')
DEFAULT_COLORS.update({'series-%d' % k: lambda color=color: color for k, color in enumerate(SERIES_COLORS, 1)})


def series_tone(index):
    """Tone of the thing with this index (from 0); those after the eighth share one"""
    return 'series-%d' % (index + 1) if index < len(SERIES_COLORS) else 'inactive'


def _svg_color(tone, colors=None):
    """(colour, opacity) of a tone for presentation attributes. ``colors``:
    ``{tone: colour}`` in place of the defaults"""
    value = (colors or {}).get(tone) or DEFAULT_COLORS.get(tone, DEFAULT_COLORS['normal'])()
    if len(value) == 9:
        return value[:7], int(value[7:9], 16)/255
    return value, 1.0


def layers_svg(layers, text=True, colors=None):
    """SVG markup of scene layers with presentation attributes (for files and
    rasterisers; the web views style the same data with theme tokens)"""
    out = []
    for layer in layers:
        color, opacity = _svg_color(layer['tone'], colors)
        alpha = '' if opacity >= 1 else ' opacity="%s"' % _num(opacity)
        if layer['kind'] == 'schem':
            for item in layer['items']:
                if item['fill']:
                    paint = 'fill="%s" stroke="none"' % color
                else:
                    paint = 'fill="none" stroke="%s" stroke-width="%s" stroke-linecap="round"' % (
                        color, _num(STROKE_WIDTHS[item['width']]))
                    if item['dash']:
                        paint += ' stroke-dasharray="%s"' % ' '.join(_num(v) for v in item['dash'])
                out.append('<path d="%s" %s%s/>' % (item['d'], paint, alpha))
        elif text:
            for line in layer['lines']:
                weight = ' font-weight="bold"' if line['bold'] else ''
                out.append('<text x="%s" y="%s" font-size="%s"%s textLength="%s" lengthAdjust="spacing"'
                           ' fill="%s"%s>%s</text>' % (
                               _num(line['x']), _num(line['y']), _num(line['size']), weight,
                               _num(line['width']), color, alpha, escape(line['text'])))
    return out


def symbol_svg(element):
    """Standalone SVG of an element type's default symbol with port markers
    (``gelectrical/symbols/svg/<code>.svg``, written by tools/schematic/export.py)"""
    scene = symbol_scene(element)
    x, y, w, h = scene['bbox']
    pad = constants.M
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<!-- Generated by tools/schematic/export.py from %s.schem_model -->' % type(element).__name__,
             '<!-- do not edit by hand. SPDX-License-Identifier: GPL-3.0-or-later -->',
             '<svg xmlns="http://www.w3.org/2000/svg" viewBox="%s %s %s %s" width="%s" height="%s" '
             'font-family=%s data-code=%s>' % (
                 _num(x - pad), _num(y - pad), _num(w + 2*pad), _num(h + 2*pad), _num(w + 2*pad),
                 _num(h + 2*pad), quoteattr(style.SCHEM_FONT_FACE + ', sans-serif'), quoteattr(element.code))]
    lines += ['  ' + item for item in layers_svg(scene['layers'])]
    for index, (px, py) in enumerate(scene['ports']):
        lines.append('  <circle class="eui-port" data-port="%d" cx="%s" cy="%s" r="0"/>' % (index, _num(px), _num(py)))
    lines.append('</svg>')
    return '\n'.join(lines) + '\n'


def sheet_svg(scene, text=True, background='#ffffff', junction_dots=True, area=None, colors=None, below='', above=''):
    """Standalone SVG of a sheet scene (frame, elements and, unless
    ``junction_dots`` is false, junction dots; the legacy renderer has none).
    ``area``: ``(x, y, width, height)`` of the part to show, without the frame.
    ``colors``: ``{tone: colour}``. ``below`` and ``above``:
    markup drawn under and over the elements."""
    x, y, w, h = area or (0, 0, scene['width'], scene['height'])
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="%s %s %s %s" width="%s" height="%s" font-family=%s>' % (
        _num(x), _num(y), _num(w), _num(h), _num(w), _num(h), quoteattr(style.SCHEM_FONT_FACE + ', sans-serif'))]
    if background:
        out.append('<rect%s width="%s" height="%s" fill="%s"/>'
                   % (' x="%s" y="%s"' % (_num(x), _num(y)) if area else '', *((_num(w), _num(h)) if area else ('100%', '100%')),
                      background))
    if below:
        out.append(below)
    for entry in ([] if area else list(scene['frame'])) + list(scene['elements']):
        out.append('<g transform="%s">' % entry['transform'])
        out += layers_svg(entry['layers'], text, colors)
        out.append('</g>')
    color, _opacity = _svg_color('normal')
    for cx, cy in scene['junctions'] if junction_dots else []:
        out.append('<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (_num(cx), _num(cy), _num(constants.M/4), color))
    if above:
        out.append(above)
    out.append('</svg>')
    return '\n'.join(out) + '\n'
