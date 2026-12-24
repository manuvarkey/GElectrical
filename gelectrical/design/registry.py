#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2026 Manu Varkey <manuvarkey@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Design modules and their data in the project (ADR 0080).

``ProjectModel.designs`` holds the data of every module in one dict::

    {module id: {'schema': number, 'data': {...}}}

In the project file each module has a member of its own,
``proj_design_<module id>.json``, with the module id added. It is written
only when the module has data, so files without designs do not change.

Data of a module that this version does not know, or of a newer schema, is
kept as it was read and is written back, so an older program does not lose
it. :func:`readable` tells whether the module may use its data.

A new module is one entry in :data:`MODULES`. Undo, saving and change events
then work without further code.
"""

import copy
import logging
import re

from ..model.earthnetworks import NETWORK_FIELD_CODES
from .earthing import layout as earthing_layout

log = logging.getLogger(__name__)

PREFIX = 'proj_design_'
_NAME = re.compile(r'^proj_design_([a-z][a-z0-9_]*)\.json$')

# {module id: module with TITLE, SCHEMA, load(data, project), is_empty(data),
# analysis_warnings(project) and soil_couplings(project)}
MODULES = {earthing_layout.MODULE: earthing_layout}


def readable(designs, module_id):
    """True if the data of a module is absent or can be used by this version"""
    entry = designs.get(module_id)
    return entry is None or entry['schema'] <= MODULES[module_id].SCHEMA


def soil_couplings(project):
    """Earth networks that the design modules find coupled through the soil: ``[(uids, rows of the resistance matrix in
    Ohm)]`` (ADR 0081). The network analysis reads this, so a change of it makes its results out of date.
    ``project`` needs ``designs`` and ``earth_networks`` only."""
    return [item for module_id, module in MODULES.items() if readable(project.designs, module_id)
            for item in module.soil_couplings(project)]


def coupled_pairs(project):
    """``[(uid, uid, transfer resistance in Ohm)]`` of the earth networks coupled through the soil"""
    return [(uids[i], uids[j], r[i][j]) for uids, r in soil_couplings(project)
            for i in range(len(uids)) for j in range(i + 1, len(uids))]


def analysis_messages(project):
    """Warnings of the design modules about data that the network analysis takes from them, in the form of the
    diagnostic messages: ``{module title: [[{'message', 'type'}, [['element', element keys]]]]}``. The elements are
    those on the earth networks concerned. Empty if there is nothing to say."""
    found = {}
    for module_id, module in MODULES.items():
        if not readable(project.designs, module_id):
            continue
        for text, networks in module.analysis_warnings(project):
            keys = [(k1, k2) for k1, drawing_model in enumerate(project.drawing_models)
                    for k2, element in enumerate(drawing_model.elements)
                    if any(element.fields.get(code, {}).get('value') in networks for code in NETWORK_FIELD_CODES)]
            found.setdefault(module.TITLE, []).append([{'message': text, 'type': 'warning'}, [['element', keys]]])
    return found


def to_storage(designs):
    """``[(member name, data)]`` of the project file"""
    members = []
    for module_id, entry in designs.items():
        module = MODULES.get(module_id)
        if module is not None and readable(designs, module_id) and module.is_empty(entry['data']):
            continue
        members.append(('%s%s.json' % (PREFIX, module_id),
                        {'module': module_id, 'schema': entry['schema'], 'data': copy.deepcopy(entry['data'])}))
    return members


def from_storage(pages, project):
    """``designs`` from the members of a project file. The module checks the
    data it can read; anything it cannot use is left out with a log message."""
    designs = {}
    for name, page in pages.items():
        match = _NAME.match(name)
        if match is None:
            continue
        module_id = match.group(1)
        if not isinstance(page, dict) or not isinstance(page.get('schema'), int) or 'data' not in page:
            log.warning('design registry - %s not read', name)
            continue
        schema, data = page['schema'], copy.deepcopy(page['data'])
        module = MODULES.get(module_id)
        if module is not None and schema <= module.SCHEMA:
            schema, data = module.SCHEMA, module.load(schema, data, project)
        else:
            log.warning('design registry - %s kept as stored (module or schema %s not known)', name, schema)
        designs[module_id] = {'schema': schema, 'data': data}
    return designs
