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

"""Main graphs of a time series: the element with the highest value of each
result (ADR 0071 D4). Every graph can be printed in the detailed results."""

import math
from dataclasses import dataclass

from ....core import constants
from ..content import Cell, Graphs, Text
from ..context import reference
from ..fieldrows import field_graph
from ..formatting import format_cell
from .base import SectionKind

GRAPH_SIZE = (330, 170)   # pixels
INTRO = ('The element with the highest value of each result over the day. The graphs of every element can be printed '
         'in the detailed results.')
NO_GRAPHS = 'Graphs need a time series power flow.'


@dataclass(frozen=True)
class _Graph:
    """``codes``: element codes, empty for the nodes. ``highest``: the result
    that decides which element is shown. ``shown``: results to draw, the first
    that is there: that of the three phases, where they were calculated"""
    title: str
    codes: tuple
    highest: str
    shown: tuple
    limit: object = None   # number, or code of the *Rules Check* setting


GRAPHS = (
    _Graph('Highest voltage drop', (), 'delv_perc', ('delv_perc_a,delv_perc_b,delv_perc_c', 'delv_perc'),
           'max_voltage_drop'),
    _Graph('Highest loading of a transformer', constants.TRAFO_ELEMENT_CODES, 'loading_percent', ('loading_percent',), 100),
    _Graph('Highest loading of a line', constants.LINE_ELEMENT_CODES, 'loading_percent', ('loading_percent',), 100),
    _Graph('Highest loss of a line', constants.LINE_ELEMENT_CODES, 'pl_perc', ('pl_perc',), 'line_max_loss'),
    _Graph('Power of the most loaded transformer', constants.TRAFO_ELEMENT_CODES, 'loading_percent',
           ('p_a_hv_mw,p_b_hv_mw,p_c_hv_mw', 'p_hv_mw', 'p_hv_mw,q_hv_mvar')),
    _Graph('Power of the most loaded line', constants.LINE_ELEMENT_CODES, 'loading_percent',
           ('p_a_from_mw,p_b_from_mw,p_c_from_mw', 'p_hv_mw', 'p_from_mw')),
    # A balanced power flow has the active and reactive power in one graph
    _Graph('Highest supply from a grid', ('element_grid',), 'p_mw', ('p_a_mw,p_b_mw,p_c_mw', 'p_mw')),
    _Graph('Highest supply from a grid', ('element_grid',), 'p_mw,q_mvar', ('p_mw,q_mvar',)),
)


def _highest(field):
    """Highest value of the first curve of a graph (the active power, where
    it also has the reactive power), None without one"""
    if field is None or field['type'] != 'graph' or field['selection_list'] or not field['value'][1]:
        return None
    values = [float(value) for value in field['value'][1][0]['yval']]
    values = [value for value in values if math.isfinite(value)]
    return max(values) if values else None


def _entry(context, graph):
    # Step 1: the element (or node) with the highest value
    if graph.codes:
        items = [(reference(element), element.res_fields) for element in context.elements_of(graph.codes)]
    else:
        items = [('Node %s' % gnode, fields) for gnode, fields in sorted(context.node_results.items())]
    found = [(_highest(fields.get(graph.highest)), name, fields) for name, fields in items]
    found = [item for item in found if item[0] is not None]
    if not found:
        return None
    value, name, fields = max(found, key=lambda item: item[0])
    # Step 2: its graph
    field = next((fields[code] for code in graph.shown if code in fields and fields[code]['type'] == 'graph'), None)
    if field is None:
        return None
    # Step 3: the value and the limit in words
    text = ''
    if graph.limit is not None:
        unit = fields[graph.highest]['unit']
        limit = context.rules_settings[graph.limit]['value'] if isinstance(graph.limit, str) else graph.limit
        text = '%s (limit %s)' % tuple(' '.join(format_cell(Cell(number, unit))) for number in (value, limit))
    return '%s: %s' % (graph.title, name), text, field_graph(field, context.graph_font, GRAPH_SIZE, titled=False)


class GraphsSection(SectionKind):
    kind = 'graphs'
    label = default_title = 'Main graphs'
    needs_results = True

    def build(self, context, section):
        entries = tuple(entry for entry in (_entry(context, graph) for graph in GRAPHS) if entry is not None)
        if entries:
            return [Text((INTRO,)), Graphs(entries)]
        return [Text((NO_GRAPHS,), 'placeholder')] if context.preview else None
