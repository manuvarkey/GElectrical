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

"""Detailed results: a table for every element (the schedules compare them)."""

from ....core import constants
from ..content import Heading
from ..context import caption
from ..fieldrows import field_table
from ..formatting import natural_key
from .base import GRAPHS, SectionKind


def _has_results(element):
    return ('ref' in element.fields and element.code not in constants.REFERENCE_CODES
            and element.code != 'element_assembly' and element.res_fields)


class AnalysisSection(SectionKind):
    kind = 'analysis'
    label = default_title = 'Detailed results'
    options = (GRAPHS,)
    needs_results = True

    def build(self, context, section):
        blocks = []
        results = [(caption(element), key, element) for key, element in context.elements.items()
                   if _has_results(element)]
        graph_font = context.graph_font if section.option('graphs') else None
        for title, key, element in sorted(results, key=lambda item: natural_key(item[0])):
            blocks += [Heading(title, '%s_res' % (key,)), field_table(element.res_fields, graph_font)]
        return blocks
