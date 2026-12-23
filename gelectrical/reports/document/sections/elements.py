#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# elements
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

"""Input data of every element."""

from ....core import constants
from ....core.fields import get_field_dict
from ..content import Heading
from ..context import caption, reference
from ..fieldrows import field_table
from ..formatting import natural_key
from .base import GRAPHS, SectionKind


def _is_listed(element):
    return 'ref' in element.fields and element.code not in constants.NON_ELEMENT_CODES


def _assembly_fields(element, references):
    """Fields of an assembly with the elements in it"""
    fields = dict(element.fields)
    # Children codes are lists in documents loaded from files
    children = [tuple(code) for code in element.children_codes]
    fields['children'] = get_field_dict('str', 'Sub-elements', '',
                                        ', '.join(references[key] for key in children if key in references),
                                        status_inactivate=False)
    return fields


class ElementsSection(SectionKind):
    kind = 'elements'
    label = default_title = 'Elements'
    options = (GRAPHS,)

    def build(self, context, section):
        references, entries = {}, {}
        for key, element in context.elements.items():
            if _is_listed(element):
                references[key] = reference(element)
                entries[key] = (caption(element), element.report_fields())
        # Assemblies name their elements, so they come after those
        for key, element in context.elements.items():
            if element.code == 'element_assembly':
                entries[key] = (caption(element), _assembly_fields(element, references))
                references[key] = reference(element)
        blocks = []
        for key, (title, fields) in sorted(entries.items(), key=lambda item: natural_key(item[1][0])):
            blocks += [Heading(title, str(key)), field_table(fields, context.graph_font if section.option('graphs') else None)]
        return blocks
