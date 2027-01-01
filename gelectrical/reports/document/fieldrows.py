#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# fieldrows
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

"""Rows of element fields, results and settings for the report."""

import base64

from ...core import paths
from ...core.constants import profile_key
from ...core.fields import get_fields_from_params
from .content import Cell, Figure, KeyValues, Row
from .formatting import format_cell, format_statistics

CURVE_SIZE = (200, 200)   # pixels


def _graph(options, title, models, font, size=CURVE_SIZE):
    from ..graph import GraphImage
    # The report draws field graphs without the graph parameters of the field (ADR 0032)
    xlim, ylim, xlabel, ylabel, _graph_params = options
    image = GraphImage(xlim, ylim, title, xlabel, ylabel, font=font)
    image.add_plots(models)
    return Figure(image.data_url(figsize=size))


def _title(field):
    """Text above the graph of a field"""
    return format_statistics(field['statistics']) if 'statistics' in field else field['value'][0]


def field_graph(field, font, size, titled=True):
    """:class:`Figure` of a graph field"""
    return _graph(field['graph_options'], _title(field) if titled else '', field['value'][1], font, size)


def _icon(field):
    """Picture of the chosen item of a selection field"""
    images, choices = field['selection_image_list'], field['selection_list']
    if not choices or not images:
        return ''
    name = images[choices.index(field['value'])]
    if not name:
        return ''
    with open(paths.abs_path('icons', name), 'rb') as fp:
        return 'data:image/svg+xml;base64,' + base64.b64encode(fp.read()).decode('ascii')


def _value_cell(field):
    value, choices = field['value'], field['selection_list']
    if field['type'] == 'float':
        return Cell(value, field['unit'], decimals=field['decimal'], icon=_icon(field))
    if field['type'] == 'str' and isinstance(choices, dict) and value in choices:
        # A choice from a project list (earth network): its caption
        value = choices[value][0]
    return Cell(value, field['unit'], icon=_icon(field))


def _curve_cell(field, graph_font):
    """A protection curve: its graph and its parameters"""
    figure = None
    if graph_font:
        title, models = field['value']['graph_model'][:2]
        figure = _graph(field['graph_options'], title, models, graph_font)
    details = []
    for param in get_fields_from_params(field['value']['parameters']).values():
        if not param['status_enable']:
            continue
        if param['type'] == 'heading':
            details.append((param['caption'], True))
        else:
            text, unit = format_cell(Cell(param['value'], param['unit']))
            details.append((('%s : %s %s' % (param['caption'], text, unit)).rstrip(), False))
    return Cell(figure=figure, details=tuple(details))


def _graph_cell(field, graph_font):
    """A graph field: the name of the chosen load profile, or its own graph"""
    if field['selection_list']:
        return Cell(field['selection_list'][profile_key(field['value'], field['selection_list'])][0], field['unit'])
    if graph_font:
        return Cell(figure=field_graph(field, graph_font, CURVE_SIZE))
    return Cell(field.get('statistics', field['value'][0]))


def field_row(field, graph_font=None):
    """:class:`Row` of one field. ``graph_font``: ``(family, size)`` of
    graphs, None leaves the graphs out"""
    kind = field['type']
    if kind == 'heading':
        return Row(field['caption'], Cell(field['value'], field['unit']), heading=True)
    if kind == 'data':
        return Row(field['caption'], _curve_cell(field, graph_font))
    if kind == 'graph':
        return Row(field['caption'], _graph_cell(field, graph_font))
    return Row(field['caption'], _value_cell(field))


def field_table(fields, graph_font=None):
    """:class:`KeyValues` of the fields that are in use"""
    return KeyValues(tuple(field_row(field, graph_font) for field in fields.values()
                           if field['status_enable'] == True))  # noqa: E712 (stored values may be None or 0)
