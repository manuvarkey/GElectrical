#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# graph
#
#  Copyright 2014 Manu Varkey <manuvarkey@gmail.com>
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

"""Report graphs written directly as SVG (ADR 0028).

``GraphImage`` lays out one plot area with linear or logarithmic axes, a
major grid, minor ticks, an optional legend and the four graph data types
(profile, free points, polygon, marker line) and writes plain SVG. Text
stays text (font family :data:`style.REPORT_GRAPH_FONT_FACE`, resolved by
WeasyPrint through the report's ``@font-face`` rules). Only the standard
library is used, so reports do not import a plotting library.

Sizes follow the former Matplotlib output: ``figsize`` in pixels at 80 px
per inch, drawn in points (one SVG user unit = 1 pt).
"""

import logging, math, base64
from html import escape

# local files import
from ..core import constants, style
from ..model.graph import GraphModel

# Get logger object
log = logging.getLogger(__name__)

PX_PER_INCH = 80        # figsize pixels per inch (former Matplotlib figure size)
PT_PER_INCH = 72
CHAR_WIDTH = 0.6        # estimated text advance per character (em)
LINE_WIDTH = 1.5
AXIS_WIDTH = 0.8
GRID_WIDTH = 0.8
COLOR_GRID = '#c8cdd2'  # light grey, opaque: thin semi-transparent strokes rasterise unevenly (ADR 0032)
MAJOR_TICK = 3.5
MINOR_TICK = 2.0
TICK_PAD = 3.5
LABEL_PAD = 4.0
MARKER_RADIUS = 2.0
MARGIN = 4.0
COLOR_AXIS = '#000000'
COLOR_PLACE = '#6b7280'  # marks and spans along x without a colour of their own
LOG_FLOOR = 1e-300      # non-positive values on a log axis are clipped (drawn off the axis)


def format_tick(value):
    if value == 0:
        value = 0.0  # no '-0'
    return format(value, ',.6g')


def _text_width(text, size):
    return len(text)*size*CHAR_WIDTH


def _wrap_lines(text, size, width):
    """Lines of ``text`` for a line ``width`` long: explicit line breaks
    (newlines, or a literal backslash-n as typed in single-line fields) are
    kept and longer lines wrap at spaces (a single long word overflows)"""
    lines = []
    for paragraph in str(text).replace('\\n', '\n').splitlines():
        words = paragraph.split()
        if not words:
            continue
        line = words[0]
        for word in words[1:]:
            if _text_width(line + ' ' + word, size) <= width:
                line += ' ' + word
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def _num(value):
    return format(value, '.2f').rstrip('0').rstrip('.') if math.isfinite(value) else '0'


def _finite(value):
    try:
        return math.isfinite(value)
    except TypeError:
        return False


class Axis:
    """One axis: data limits, scale and ticks"""

    def __init__(self, limits, values):
        self.log = len(limits) == 4 and limits[3] == 'log'
        low, high = (limits[0], limits[1]) if len(limits) >= 2 else (math.nan, math.nan)
        if not (_finite(low) and _finite(high)) or low == high:
            low, high = self._auto_limits(values)
        if self.log and (low <= 0 or high <= 0):
            auto = self._auto_limits(values)
            low = low if low > 0 else auto[0]
            high = high if high > 0 else auto[1]
        self.low, self.high = low, high

    def _auto_limits(self, values):
        """Data range with 5 % margins (Matplotlib's autoscale)"""
        data = [v for v in values if _finite(v) and (v > 0 or not self.log)]
        if not data:
            return (1.0, 10.0) if self.log else (0.0, 1.0)
        low, high = min(data), max(data)
        if self.log:
            low, high = math.log10(low), math.log10(high)
        if low == high:
            low, high = low - 0.5, high + 0.5
        margin = 0.05*(high - low)
        low, high = low - margin, high + margin
        if self.log:
            return 10**low, 10**high
        return low, high

    def transform(self, value):
        if self.log:
            return math.log10(max(value, LOG_FLOOR))
        return value

    def fraction(self, value):
        """Position of ``value`` along the axis (0 at ``low``, 1 at ``high``)"""
        low, high = self.transform(self.low), self.transform(self.high)
        return (self.transform(value) - low)/(high - low)

    def inside(self, value):
        lo, hi = min(self.low, self.high), max(self.low, self.high)
        span = abs(self.transform(self.high) - self.transform(self.low))*1e-9
        return self.transform(lo) - span <= self.transform(value) <= self.transform(hi) + span

    def ticks(self, length, spacing):
        """``(major ticks, minor ticks)`` for an axis of ``length`` points
        with labels at least about ``spacing`` points apart"""
        if self.log:
            return self._log_ticks(length, spacing)
        return self._linear_ticks(length, spacing)

    def _linear_ticks(self, length, spacing):
        lo, hi = min(self.low, self.high), max(self.low, self.high)
        target = max(2, min(9, int(length/spacing)))
        raw = (hi - lo)/target
        exponent = math.floor(math.log10(raw))
        step = 10**exponent
        for mantissa in (1, 2, 2.5, 5, 10):
            if mantissa*10**exponent >= raw:
                step = mantissa*10**exponent
                break
        mantissa = step/10**math.floor(math.log10(step))
        divisions = 5 if any(math.isclose(mantissa, m) for m in (1, 2.5, 5, 10)) else 4
        start = math.ceil(lo/step - 1e-9)
        major = []
        index = start
        while index*step <= hi + step*1e-9:
            major.append(round(index*step, 12))
            index += 1
        minor_step = step/divisions
        minor = []
        index = math.ceil(lo/minor_step - 1e-9)
        while index*minor_step <= hi + minor_step*1e-9:
            value = round(index*minor_step, 12)
            if index % divisions:
                minor.append(value)
            index += 1
        return major, minor

    def _log_ticks(self, length, spacing):
        lo, hi = sorted((math.log10(self.low), math.log10(self.high)))
        first, last = math.ceil(lo - 1e-9), math.floor(hi + 1e-9)
        decades = list(range(first, last + 1))
        minor = []
        for decade in range(first - 1, last + 1):
            for factor in range(2, 10):
                value = factor*10.0**decade
                if lo - 1e-9 <= math.log10(value) <= hi + 1e-9:
                    minor.append(value)
        if len(decades) < 2:
            # Less than a decade: label the minor ticks too (Matplotlib labels them)
            major = sorted([10.0**d for d in decades] + minor)
            return major, []
        # Thin decade labels to the available length (every n-th decade)
        stride = max(1, math.ceil(len(decades)*spacing/length))
        major = [10.0**d for d in decades if (d - first) % stride == 0]
        minor += [10.0**d for d in decades if (d - first) % stride]
        return major, sorted(minor)


def _halo_text(attrs, color, text):
    """SVG of a label drawn over the data: a white outline of the text under
    it keeps it readable where a curve crosses (two elements, as not every SVG
    renderer knows ``paint-order``)"""
    text = escape(text)
    return ['<text %s fill="none" stroke="#ffffff" stroke-width="2.5" stroke-linejoin="round">%s</text>' % (attrs, text),
            '<text %s fill="%s">%s</text>' % (attrs, color, text)]


def _marker_style(color, hollow):
    return 'fill="#ffffff" stroke="%s" stroke-width="1"' % color if hollow else 'fill="%s"' % color


class GraphImage():
    """Class for handling graph image"""

    def __init__(self, xlim, ylim, title='', xlabel='', ylabel='', graph_params={}, font=None):
        self.xlim = xlim
        # ``(family, size)`` of the report definition (ADR 0032); default:
        # the program report graph font
        self.font = font
        self.ylim = ylim
        self.title = title
        self.xlabel = xlabel
        self.ylabel = ylabel
        self.graph_params = graph_params
        self.models = []
        self.colors = constants.GRAPH_COLORS
        # Places along x drawn over the whole height of the plot (add_places)
        self.marks = []
        self.spans = []

    def add_plot(self, graph_model):
        self.models.append(GraphModel(graph_model))

    def add_plots(self, graph_models):
        for model in graph_models:
            self.add_plot(model)

    def add_places(self, marks=(), spans=()):
        """Places along x: ``marks`` ``[(x, label, colour or None)]`` are
        vertical lines with their label along the top; ``spans`` ``[(from, to,
        label)]`` are shaded with dashed lines at their ends and the label at
        the top. Labels that do not fit are left out."""
        self.marks += list(marks)
        self.spans += list(spans)

    # SVG

    def _font_family(self):
        face = self.font[0] if self.font else style.REPORT_GRAPH_FONT_FACE
        face = str(face).replace('"', '').replace("'", '').strip()
        if face in ('monospace', 'sans-serif', 'serif', ''):
            return face or 'sans-serif'
        return "'%s', sans-serif" % face

    def font_size(self):
        """Text size (pt): the given font size, or the report graph font
        size at most one point below the report text size"""
        if self.font:
            return float(self.font[1])
        size = float(style.REPORT_GRAPH_FONT_SIZE)
        return max(min(size, float(style.REPORT_FONT_SIZE) - 1), 4.0)

    def render_svg(self, figsize=(512, 384)):
        """SVG document of the graph for an image of ``figsize`` pixels"""
        width = figsize[0]*PT_PER_INCH/PX_PER_INCH
        height = figsize[1]*PT_PER_INCH/PX_PER_INCH
        size = self.font_size()
        xvals = [v for model in self.models for v in model.xval]
        yvals = [v for model in self.models for v in model.yval]
        xaxis = Axis(self.xlim, xvals)
        yaxis = Axis(self.ylim, yvals)

        # Layout: margins from the text around the plot area; the title wraps
        # to the figure width
        title_lines = _wrap_lines(self.title, size, width - 2*MARGIN) if self.title else []
        top = MARGIN + (size*1.2*len(title_lines) + LABEL_PAD if title_lines else size*0.6)
        bottom = MARGIN + MAJOR_TICK + TICK_PAD + size + (LABEL_PAD + size*1.2 if self.xlabel else 0)
        # A legend below the plot (graph_params 'legend': 'below') takes rows under the x label
        below = self.graph_params.get('legend') == 'below' and len(self.models) > 1
        legend_rows = self._legend_rows([m.title for m in self.models if m.title], size, width - 2*MARGIN) if below else []
        legend_h = (LABEL_PAD + size*1.3*len(legend_rows)) if legend_rows else 0
        bottom += legend_h
        # Two passes: tick labels depend on the plot height, the margin on the labels
        ymajor, yminor = yaxis.ticks(max(height - top - bottom, 10), size*(1.5 if yaxis.log else 2))
        ylabels = [format_tick(v) for v in ymajor]
        tick_width = max([_text_width(label, size) for label in ylabels] or [0])
        left = MARGIN + MAJOR_TICK + TICK_PAD + tick_width + (LABEL_PAD + size*1.2 if self.ylabel else 0)
        xmajor, xminor = xaxis.ticks(max(width - left, 10), size*(3 if xaxis.log else 4))
        xlabels = [format_tick(v) for v in xmajor]
        # Room for the half width of the last x tick label
        right = MARGIN + (_text_width(xlabels[-1], size)/2 if xlabels else 0)
        plot_w = max(width - left - right, 10)
        plot_h = max(height - top - bottom, 10)

        def px(value):
            return left + xaxis.fraction(value)*plot_w

        def py(value):
            return top + (1 - yaxis.fraction(value))*plot_h

        out = []
        add = out.append
        add('<svg xmlns="http://www.w3.org/2000/svg" width="%spt" height="%spt" viewBox="0 0 %s %s" '
            'font-family="%s" font-size="%s">' % (_num(width), _num(height), _num(width), _num(height),
                                                  escape(self._font_family()), _num(size)))
        add('<defs><clipPath id="plot"><rect x="%s" y="%s" width="%s" height="%s"/></clipPath></defs>'
            % (_num(left), _num(top), _num(plot_w), _num(plot_h)))

        # Grid (major) and ticks
        grid, ticks = [], []
        for value in xmajor:
            if xaxis.inside(value):
                x = _num(px(value))
                grid.append('M%s %sV%s' % (x, _num(top), _num(top + plot_h)))
                ticks.append('M%s %sv%s' % (x, _num(top + plot_h), _num(MAJOR_TICK)))
        for value in ymajor:
            if yaxis.inside(value):
                y = _num(py(value))
                grid.append('M%s %sH%s' % (_num(left), y, _num(left + plot_w)))
                ticks.append('M%s %sh%s' % (_num(left), y, _num(-MAJOR_TICK)))
        minor = []
        for value in xminor:
            if xaxis.inside(value):
                minor.append('M%s %sv%s' % (_num(px(value)), _num(top + plot_h), _num(MINOR_TICK)))
        for value in yminor:
            if yaxis.inside(value):
                minor.append('M%s %sh%s' % (_num(left), _num(py(value)), _num(-MINOR_TICK)))
        if grid:
            add('<path d="%s" fill="none" stroke="%s" stroke-width="%s"/>'
                % (''.join(grid), COLOR_GRID, _num(GRID_WIDTH)))

        # Places along x under the data; their labels go on top of it (below)
        place_labels = self._places(add, xaxis, px, top, plot_h, size)

        # Data
        add('<g clip-path="url(#plot)" stroke-linejoin="round" stroke-linecap="round">')
        marker = not ('marker' in self.graph_params and not self.graph_params['marker'])
        legend = []
        for slno, model in enumerate(self.models):
            color = self.colors[slno % len(self.colors)]
            points = [(px(x), py(y)) if _finite(x) and _finite(y) else None
                      for x, y in zip(model.xval, model.yval)]
            if model.mode == constants.GRAPH_DATATYPE_PROFILE:
                self._polylines(add, points, 'stroke="%s" stroke-width="%s"' % (color, _num(LINE_WIDTH)))
                if marker:
                    self._markers(add, points, color)
                legend.append((model.title, color, 'line', marker))
            elif model.mode == constants.GRAPH_DATATYPE_FREE:
                # Hollow points: values that are shown but do not count
                hollow = bool(model.model.get('hollow'))
                self._markers(add, points, color, hollow)
                legend.append((model.title, color, 'hollow' if hollow else 'point', True))
            elif model.mode == constants.GRAPH_DATATYPE_POLYGON:
                valid = [p for p in points if p is not None]
                if valid:
                    add('<path d="%sZ" fill="%s" fill-opacity="0.2" stroke="%s" stroke-width="2"/>'
                        % (self._path(valid), color, color))
                legend.append((model.title, color, 'area', False))
            elif model.mode == constants.GRAPH_DATATYPE_MARKER:
                self._polylines(add, points, 'stroke="%s" stroke-width="1" stroke-dasharray="3.7 1.6"' % color)
                legend.append((model.title, color, 'dash', False))
        add('</g>')
        out.extend(place_labels)

        # Axes frame, ticks and labels
        add('<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="%s" stroke-width="%s"/>'
            % (_num(left), _num(top), _num(plot_w), _num(plot_h), COLOR_AXIS, _num(AXIS_WIDTH)))
        add('<path d="%s" fill="none" stroke="%s" stroke-width="%s"/>' % (''.join(ticks), COLOR_AXIS, _num(AXIS_WIDTH)))
        if minor:
            add('<path d="%s" fill="none" stroke="%s" stroke-width="0.6"/>' % (''.join(minor), COLOR_AXIS))
        label_y = top + plot_h + MAJOR_TICK + TICK_PAD + size*0.8
        for value, label in zip(xmajor, xlabels):
            if xaxis.inside(value):
                add('<text x="%s" y="%s" text-anchor="middle">%s</text>' % (_num(px(value)), _num(label_y), escape(label)))
        label_x = left - MAJOR_TICK - TICK_PAD
        for value, label in zip(ymajor, ylabels):
            if yaxis.inside(value):
                add('<text x="%s" y="%s" text-anchor="end">%s</text>' % (_num(label_x), _num(py(value) + size*0.35), escape(label)))
        if title_lines:
            # Centred on the plot unless a line would leave the figure
            widest = max(_text_width(line, size) for line in title_lines)
            centre = min(max(left + plot_w/2, MARGIN + widest/2), width - MARGIN - widest/2)
            first = top - LABEL_PAD - size*0.25 - size*1.2*(len(title_lines) - 1)
            add('<text text-anchor="middle">%s</text>' % ''.join(
                '<tspan x="%s" y="%s">%s</tspan>' % (_num(centre), _num(first + size*1.2*index), escape(line))
                for index, line in enumerate(title_lines)))
        if self.xlabel:
            add('<text x="%s" y="%s" text-anchor="middle">%s</text>'
                % (_num(left + plot_w/2), _num(height - MARGIN - legend_h - size*0.25), escape(str(self.xlabel))))
        if self.ylabel:
            x = MARGIN + size*0.85
            y = top + plot_h/2
            add('<text x="%s" y="%s" text-anchor="middle" transform="rotate(-90 %s %s)">%s</text>'
                % (_num(x), _num(y), _num(x), _num(y), escape(str(self.ylabel))))

        # Legend (more than one data set; entries with a title)
        entries = [entry for entry in legend if entry[0]]
        if legend_rows:
            self._legend_below(add, entries, legend_rows, height - MARGIN - size*1.3*len(legend_rows), width, size)
        elif len(self.models) > 1 and entries:
            data_points = []
            for model in self.models:
                points = [(px(x), py(y)) if _finite(x) and _finite(y) else None
                          for x, y in zip(model.xval, model.yval)]
                data_points += self._sample(points)
            self._legend(add, entries, (left, top, plot_w, plot_h), size, data_points)
        add('</svg>')
        return ''.join(out)

    def _places(self, add, xaxis, px, top, plot_h, size):
        """Draws the spans and marks (:meth:`add_places`) and returns the SVG
        of their labels, drawn later over the data"""
        labels = []
        inside = [(min(a, b), max(a, b), label) for a, b, label in self.spans if xaxis.inside((a + b)/2)]
        for a, b, label in inside:
            x0, x1 = px(max(a, self.xlim[0])), px(min(b, self.xlim[1]))
            add('<rect x="%s" y="%s" width="%s" height="%s" fill="%s" fill-opacity="0.12"/>'
                % (_num(x0), _num(top), _num(x1 - x0), _num(plot_h), COLOR_PLACE))
            # The name at the top, where it fits between the ends
            if label and _text_width(label, size) + 4 <= x1 - x0:
                labels += _halo_text('x="%s" y="%s" text-anchor="middle"' % (_num((x0 + x1)/2), _num(top + size*1.1)),
                                     COLOR_PLACE, label)
        # Dashed ends, so that spans side by side stay apart
        edges = sorted({value for a, b, _label in inside for value in (a, b) if xaxis.inside(value)})
        if edges:
            add('<path d="%s" fill="none" stroke="%s" stroke-width="0.6" stroke-dasharray="2.5 1.5"/>'
                % (''.join('M%s %sV%s' % (_num(px(v)), _num(top), _num(top + plot_h)) for v in edges), COLOR_PLACE))
        # Marks with their labels along the top of the line; a label that would
        # lie on the one before it is left out
        last = None
        for value, label, color in sorted(self.marks, key=lambda mark: mark[0]):
            if not xaxis.inside(value):
                continue
            x, color = px(value), color or COLOR_PLACE
            add('<path d="M%s %sV%s" stroke="%s" stroke-width="0.8"/>' % (_num(x), _num(top), _num(top + plot_h), color))
            if label and (last is None or x - last >= size*1.2):
                last = x
                # Left of the line, but right of it near the start of the axis, where the frame would cut it
                tx, ty = (x + size*1.0 if x - px(self.xlim[0]) < size*1.2 else x - size*0.3), top + 2
                labels += _halo_text('x="%s" y="%s" text-anchor="end" transform="rotate(-90 %s %s)"'
                                     % (_num(tx), _num(ty), _num(tx), _num(ty)), color, label)
        return labels

    @staticmethod
    def _path(points):
        return 'M' + 'L'.join('%s %s' % (_num(x), _num(y)) for x, y in points)

    def _polylines(self, add, points, attrs):
        """Lines through ``points``, broken at missing (non-finite) values"""
        segment, paths = [], []
        for point in points + [None]:
            if point is None:
                if len(segment) > 1:
                    paths.append(self._path(segment))
                segment = []
            else:
                segment.append(point)
        if paths:
            add('<path d="%s" fill="none" %s/>' % (''.join(paths), attrs))

    @staticmethod
    def _markers(add, points, color, hollow=False):
        circles = ['<circle cx="%s" cy="%s" r="%s"/>' % (_num(x), _num(y), _num(MARKER_RADIUS))
                   for x, y in (p for p in points if p is not None)]
        if circles:
            add('<g %s>%s</g>' % (_marker_style(color, hollow), ''.join(circles)))

    @staticmethod
    def _sample(points, steps=8):
        """Data points plus points along each line segment (legend placement)"""
        result = []
        previous = None
        for point in points:
            if point is not None:
                result.append(point)
                if previous is not None:
                    for i in range(1, steps):
                        t = i/steps
                        result.append((previous[0] + (point[0] - previous[0])*t,
                                       previous[1] + (point[1] - previous[1])*t))
            previous = point
        return result

    @staticmethod
    def _legend_item_width(title, size):
        """Width of one legend entry in a row: sample, gap, text and space after it"""
        return size*1.6 + size*0.5 + _text_width(str(title), size) + size*1.5

    @classmethod
    def _legend_rows(cls, titles, size, width):
        """Indexes of the legend entries in each row below the plot, as many in a row as fit in ``width``"""
        rows, row, used = [], [], 0.0
        for index, title in enumerate(titles):
            item = cls._legend_item_width(title, size)
            if row and used + item > width:
                rows.append(row)
                row, used = [], 0.0
            row.append(index)
            used += item
        return rows + [row] if row else rows

    def _legend_below(self, add, entries, rows, y0, width, size):
        """Legend under the x label: rows of entries, each row centred on the figure"""
        line, swatch = size*1.3, size*1.6
        add('<g>')
        for number, row in enumerate(rows):
            items = [entries[index] for index in row if index < len(entries)]
            total = sum(self._legend_item_width(title, size) for title, *_rest in items) - size*1.5
            x = (width - total)/2
            cy = y0 + line*(number + 0.5)
            for title, color, kind, _marker in items:
                if kind == 'area':
                    add('<rect x="%s" y="%s" width="%s" height="%s" fill="%s" fill-opacity="0.2" stroke="%s" stroke-width="1.5"/>'
                        % (_num(x), _num(cy - size*0.35), _num(swatch), _num(size*0.7), color, color))
                elif kind in ('point', 'hollow'):
                    add('<circle cx="%s" cy="%s" r="%s" %s/>' % (_num(x + swatch/2), _num(cy), _num(MARKER_RADIUS),
                                                                _marker_style(color, kind == 'hollow')))
                else:
                    dash = ' stroke-dasharray="3.7 1.6"' if kind == 'dash' else ''
                    add('<path d="M%s %sh%s" stroke="%s" stroke-width="%s"%s/>'
                        % (_num(x), _num(cy), _num(swatch), color, _num(1 if kind == 'dash' else LINE_WIDTH), dash))
                add('<text x="%s" y="%s">%s</text>' % (_num(x + swatch + size*0.5), _num(cy + size*0.35), escape(str(title))))
                x += self._legend_item_width(title, size)
        add('</g>')

    @staticmethod
    def _legend(add, entries, plot, size, data_points):
        """Legend at the position in the plot area that covers the fewest
        data points (Matplotlib's 'best' candidates and tie order)"""
        left, top, plot_w, plot_h = plot
        line = size*1.3
        swatch = size*1.6
        text_w = max(_text_width(str(entry[0]), size) for entry in entries)
        box_w = swatch + size*0.8 + text_w + size*0.8
        box_h = line*len(entries) + size*0.6
        pad = size*0.4
        xl, xc, xr = left + pad, left + (plot_w - box_w)/2, left + plot_w - box_w - pad
        yt, yc, yb = top + pad, top + (plot_h - box_h)/2, top + plot_h - box_h - pad
        # Matplotlib's order: upper right, upper left, lower left, lower right,
        # right, center left, center right, lower center, upper center, center
        corners = [(xr, yt), (xl, yt), (xl, yb), (xr, yb), (xr, yc), (xl, yc), (xr, yc), (xc, yb), (xc, yt), (xc, yc)]

        def covered(corner):
            x, y = corner
            return sum(1 for px_, py_ in data_points if x <= px_ <= x + box_w and y <= py_ <= y + box_h)
        x0, y0 = min(corners, key=covered)
        add('<g><rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="#ffffff" fill-opacity="0.8" '
            'stroke="#cccccc" stroke-width="0.8"/>' % (_num(x0), _num(y0), _num(box_w), _num(box_h)))
        for index, (title, color, kind, marker) in enumerate(entries):
            cy = y0 + size*0.3 + line*(index + 0.5)
            sx = x0 + size*0.4
            if kind == 'area':
                add('<rect x="%s" y="%s" width="%s" height="%s" fill="%s" fill-opacity="0.2" stroke="%s" stroke-width="1.5"/>'
                    % (_num(sx), _num(cy - size*0.35), _num(swatch), _num(size*0.7), color, color))
            elif kind in ('point', 'hollow'):
                add('<circle cx="%s" cy="%s" r="%s" %s/>' % (_num(sx + swatch/2), _num(cy), _num(MARKER_RADIUS),
                                                            _marker_style(color, kind == 'hollow')))
            else:
                dash = ' stroke-dasharray="3.7 1.6"' if kind == 'dash' else ''
                width = 1 if kind == 'dash' else LINE_WIDTH
                add('<path d="M%s %sh%s" stroke="%s" stroke-width="%s"%s/>' % (_num(sx), _num(cy), _num(swatch), color, _num(width), dash))
                if marker:
                    add('<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (_num(sx + swatch/2), _num(cy), _num(MARKER_RADIUS), color))
            add('<text x="%s" y="%s">%s</text>' % (_num(sx + swatch + size*0.5), _num(cy + size*0.35), escape(str(title))))
        add('</g>')

    # Output

    def data_url(self, figsize=(512, 384)):
        """The graph as a ``data:`` URL for an image of ``figsize`` pixels"""
        return 'data:image/svg+xml;base64,' + base64.b64encode(self.render_svg(figsize).encode('utf-8')).decode('ascii')
