#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2014-2026 Manu Varkey <manuvarkey@gmail.com>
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
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Migration of older ``.gepro`` files (project format section 4.1).

Version 0 is the last release (v1.1), the reference for migrations (owner,
2026-12-14). Version 1 changed the earthing inputs (ADR 0043); version 2
made the earth electrodes a project list of earth networks that elements
connect to (ADR 0047). ``ProjectModel.set_model`` runs the chain:

1. :func:`migrate_v0_to_v1` (version 0 only) rewrites the stored element
   fields. It needs no connectivity.
2. :func:`migrate_v1_to_v2` (versions 0 and 1) turns the version 1 earthing
   inputs into networks and connections, on the stored data.
3. :func:`finish_v0_to_v1` (version 0 only) runs on the loaded project. It
   moves a busbar electrode that sits at a source node to the source,
   which needs the network nodes.

ADR 0043 section 7 and ADR 0047 section 8 list every mapping. Together
they keep the results of old files, except where ADR 0043 changes them on
purpose. No element handles old values by itself.
"""

import copy
import logging

from ..core import constants
from ..core.fields import BUSBAR_NETWORK_CODE, update_earthing_visibility
from ..model import earthnetworks

log = logging.getLogger(__name__)

# Version 0 values that changed meaning
V0_CUSTOM_NEUTRAL = 'Neutral'
V0_CUSTOM_ARMOUR = 'Armour'
V0_BONDING_SINGLE_POINT = 'Single point'


def migrate_v0_to_v1(document, pages):
    """Step 1: version 0 ``pages`` (``{member: data}``) with the element
    fields of version 1. ``document`` gives the project default earthing
    system. Returns new pages; the arguments are not changed."""
    default_system = (document.get('proj_fields', {}).get('Earthing', {})
                      .get('default_earthing_system', {}).get('value', 'TN-S'))
    pages = copy.deepcopy(pages)
    for name, page in pages.items():
        if not name.startswith('proj_drawing_page_') or not isinstance(page, list) or len(page) < 2:
            continue
        for element in page[1].get('elements', []):
            fields = element.get('fields')
            if isinstance(fields, dict):
                _migrate_element(element.get('code'), fields, default_system)
    return pages


def _value(fields, code, default=None):
    return fields.get(code, {}).get('value', default)


def _set(fields, code, value, field_type='str'):
    fields[code] = {'value': value, 'type': field_type}


def _system(fields, code, default_system):
    """Earthing system of a source field, *Default* resolved"""
    value = _value(fields, code, constants.EARTHING_DEFAULT)
    return default_system if value == constants.EARTHING_DEFAULT else value


def _migrate_element(code, fields, default_system):
    """Version 1 fields of one stored element (changed in place)"""
    if code == 'element_busbar':
        # r_grid 0 meant no electrode (or not known)
        r_grid = _value(fields, 'r_grid', 0) or 0
        fields.pop('r_grid', None)
        if r_grid > 0:
            _set(fields, 'earth_electrode', constants.ELECTRODE_LOCAL)
            _set(fields, 'r_electrode', float(r_grid), 'float')
        else:
            _set(fields, 'earth_electrode', constants.ELECTRODE_NONE)

    elif code == 'element_grid':
        # r_b 0 meant solidly earthed
        r_b = _value(fields, 'r_b', 0) or 0
        fields.pop('r_b', None)
        if r_b > 0:
            _set(fields, 'neutral_earthing', constants.NEUTRAL_ELECTRODE)
            _set(fields, 'rb_ohm', float(r_b), 'float')
        elif _system(fields, 'earthing_system', default_system) == 'IT':
            _set(fields, 'neutral_earthing', constants.NEUTRAL_ISOLATED)
        else:
            _set(fields, 'neutral_earthing', constants.NEUTRAL_SOLID)

    elif code == 'element_transformer':
        # The grounding reactor becomes XN of an *Impedance* neutral
        xn = _value(fields, 'xn_ohm', 0) or 0
        if xn > 0:
            neutral = constants.NEUTRAL_IMPEDANCE
        elif _system(fields, 'earthing_system', default_system) == 'IT':
            neutral = constants.NEUTRAL_ISOLATED
        else:
            neutral = constants.NEUTRAL_SOLID
        _set(fields, 'neutral_earthing', neutral)

    elif code == 'element_generator':
        system = _system(fields, 'earthing_system', default_system)
        _set(fields, 'neutral_earthing', constants.NEUTRAL_ISOLATED if system == 'IT' else constants.NEUTRAL_SOLID)

    elif code == 'element_transformer3w':
        for suffix in ('_mv', '_lv'):
            system = _system(fields, 'earthing_system' + suffix, default_system)
            _set(fields, 'neutral_earthing' + suffix,
                 constants.NEUTRAL_ISOLATED if system == 'IT' else constants.NEUTRAL_SOLID)

    elif code == 'element_line_cable':
        # The CPE was always taken as connected at both ends
        _set(fields, 'return_conductor', constants.RETURN_CONNECTED)

    elif code == 'element_line_custom':
        _migrate_custom_line(fields)


def _migrate_custom_line(fields):
    """*Line (Custom Geometry)*: ``cpe`` and ``bonding`` become the CPE of
    overhead lines with a neutral and the return conductor of cables"""
    laying_type = _value(fields, 'laying_type', '') or ''
    cpe = _value(fields, 'cpe')
    bonding = _value(fields, 'bonding')
    fields.pop('bonding', None)
    connected = constants.RETURN_CONNECTED
    if 'with neutral' in laying_type:  # types 3 to 5
        _set(fields, 'cpe', constants.OH_CPE_PEN if cpe == V0_CUSTOM_NEUTRAL else constants.OH_CPE_NONE)
    elif 'multicore with armour' in laying_type:  # type 6
        _set(fields, 'cpe', constants.OH_CPE_PEN)
        if cpe != V0_CUSTOM_ARMOUR:
            connected = constants.RETURN_NOT_CONNECTED
    elif 'with screen' in laying_type:  # types 7, 8; cross-bonded counts as connected
        _set(fields, 'cpe', constants.OH_CPE_PEN)
        if bonding == V0_BONDING_SINGLE_POINT:
            connected = constants.RETURN_NOT_CONNECTED
    else:  # earth return types 0 to 2: the field is not used
        _set(fields, 'cpe', constants.OH_CPE_PEN)
    _set(fields, 'return_conductor', connected)


# Version 1 earthing inputs replaced by network fields in version 2
V1_WINDING_CODES = ('neutral_body', 're_earth', 're_ohm', 'rb_earth', 'rb_ohm')
V1_BUSBAR_CODES = ('earth_electrode', 'r_electrode')
V1_GRID_CODES = ('rb_ohm',)


def _grid_needs_network(fields):
    """True for grid fields still in the version 1 form (``rb_ohm`` or
    *Electrode*, no ``neutral_network``). Files saved as version 2 before
    the grid moved to a network (development builds of 2026-12-14) have
    them too, so the conversion is also run on those."""
    return 'neutral_network' not in fields


def migrate_v1_to_v2(document, pages):
    """Step 2: version 1 ``pages`` with the network fields of version 2.
    Returns ``(networks, pages)``: the project's network list (``{uid:
    record}``) and new pages; the arguments are not changed.

    Each element's version 1 inputs give its networks by
    :func:`earthnetworks.v1_networks` (one RE per source winding, an RB for
    a *Separate* neutral, one network per busbar electrode), so the earth
    model is that of phase 1. Network uids are numbered in page and
    element order, so a file migrates to the same list every time."""
    default_system = (document.get('proj_fields', {}).get('Earthing', {})
                      .get('default_earthing_system', {}).get('value', 'TN-S'))
    pages = copy.deepcopy(pages)
    networks = dict()

    def new_network(name, r):
        return earthnetworks.add_network(networks, name, r)

    for name, page in pages.items():
        if not name.startswith('proj_drawing_page_') or not isinstance(page, list) or len(page) < 2:
            continue
        for element in page[1].get('elements', []):
            fields = element.get('fields')
            code = element.get('code')
            if not isinstance(fields, dict):
                continue
            if code == 'element_busbar':
                old = V1_BUSBAR_CODES
            elif code == 'element_grid':
                if not _grid_needs_network(fields):
                    continue
                old = V1_GRID_CODES
            elif earthnetworks.winding_suffixes(code):
                old = tuple(c + s for c in V1_WINDING_CODES for s in earthnetworks.winding_suffixes(code))
            else:
                continue
            values = {key: field.get('value') for key, field in fields.items() if isinstance(field, dict)}
            ref = str(values.get('ref') or '').strip()
            new = earthnetworks.v1_networks(code, values, ref, default_system, new_network)
            for key in old:
                fields.pop(key, None)
            if code == 'element_busbar':
                new.setdefault(BUSBAR_NETWORK_CODE, constants.EARTH_NETWORK_NONE)
            for key, uid in new.items():
                _set(fields, key, uid)
    return networks, pages


def migrate_v2_grids(document, pages, networks):
    """Grids of a version 2 file saved before the grid neutral moved to a
    network (see :func:`_grid_needs_network`): converted as in
    :func:`migrate_v1_to_v2`, adding to ``networks`` (changed in place).
    Returns the new pages; nothing changes for current files."""
    pages = copy.deepcopy(pages)
    for name, page in pages.items():
        if not name.startswith('proj_drawing_page_') or not isinstance(page, list) or len(page) < 2:
            continue
        for element in page[1].get('elements', []):
            fields = element.get('fields')
            if element.get('code') != 'element_grid' or not isinstance(fields, dict) \
                    or not _grid_needs_network(fields):
                continue
            values = {key: field.get('value') for key, field in fields.items() if isinstance(field, dict)}
            new = earthnetworks.v1_networks('element_grid', values, str(values.get('ref') or '').strip(), 'TN-S',
                                            lambda name, r: earthnetworks.add_network(networks, name, r))
            for key in V1_GRID_CODES:
                fields.pop(key, None)
            for key, value in new.items():
                _set(fields, key, value)
    return pages


def finish_v0_to_v1(project):
    """Step 3: move each busbar electrode at a source node to the source
    windings there (ADR 0043 section 7).

    In version 0 the busbar ``r_grid`` at a source node earthed the source
    neutral. It becomes the substation earth RE of a transformer or
    generator (the neutral linked to it), or RB of a grid in parallel with
    its old ``r_b``. With several windings at one node each gets n times
    the value, so that together they keep the old resistance (rule E-19
    then asks for one combined entry). Only in-service windings take it;
    otherwise the electrode stays on the busbar. The busbar's network
    leaves the list."""
    from ..model.networkmodel import NetworkModel  # avoids an import cycle

    # Step 1: nodes of the loaded project
    network = NetworkModel(project)
    network.setup_base_elements()
    network.setup_global_nodes()
    network.build_graph_model()
    graph = network.graph_with_status
    if graph is None:
        return
    networks = project.earth_networks
    in_service = {data.get('key') for _u, _v, data in graph.edges(data=True)}
    windings = {}
    for gnode, ekey, suffix in network.source_windings():
        if ekey in in_service:
            windings.setdefault(gnode, []).append((ekey, suffix))

    def busbar_network(ekey):
        uid = network.base_elements[ekey].fields[BUSBAR_NETWORK_CODE]['value']
        return uid if uid in networks and networks[uid]['r_earth'] > 0 else None

    # Step 2: for each source node with busbar electrodes, move them
    for gnode, ekeys in network.busbars_by_node().items():
        if gnode not in windings:
            continue
        uids = [busbar_network(ekey) for ekey in ekeys if busbar_network(ekey)]
        if not uids:
            continue
        r = 1/sum(1/networks[uid]['r_earth'] for uid in uids)
        share = r*len(windings[gnode])
        for ekey, suffix in windings[gnode]:
            fields = network.base_elements[ekey].fields
            if network.base_elements[ekey].code == 'element_grid':
                # The grid's RB network: in parallel with an RB it had
                # (version 0 *Electrode*), else the electrode replaces the
                # ideal earth; an isolated neutral becomes earthed
                rb_uid = fields['neutral_network']['value']
                r_old = networks[rb_uid]['r_earth']
                networks[rb_uid]['r_earth'] = 1/(1/share + 1/r_old) if r_old > 0 else share
                fields['neutral_earthing']['value'] = constants.NEUTRAL_SOLID
            else:
                # The winding's own RE becomes the electrode; neutral and
                # protective conductors on it (*Linked*)
                re_uid = fields['body_network' + suffix]['value']
                networks[re_uid]['r_earth'] = share
                fields['neutral_network' + suffix]['value'] = re_uid
                fields['pe_network' + suffix]['value'] = re_uid
            update_earthing_visibility(fields)
        for ekey in ekeys:
            fields = network.base_elements[ekey].fields
            networks.pop(fields[BUSBAR_NETWORK_CODE]['value'], None)
            fields[BUSBAR_NETWORK_CODE]['value'] = constants.EARTH_NETWORK_NONE
            network.base_elements[ekey].extents_stale = True
            network.base_elements[ekey].update_symbol()
        log.info('finish_v0_to_v1 - busbar electrode at node %s moved to its sources', gnode)
