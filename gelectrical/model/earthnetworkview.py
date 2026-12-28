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

"""Earthing regions (ADR 0037) and what is connected to the earth networks of a
project (ADR 0047 section 7), for the earthing overlay of the drawing and the report (ADR 0071 D7, ADR 0072).

Everything here comes from the inputs; no analysis is needed. ``network`` is a
:class:`.networkmodel.NetworkModel` with its nodes and graph, ``earthing`` the
:class:`.earthing.EarthingModel` on it."""

from dataclasses import dataclass

from ..core import constants
from . import earthnetworks

# Connection point of each network field: neutral earth, body earth
# (substation earth RE, generator frame), busbar, LV return earth
POINT_OF_FIELD = {'neutral_network': 'neutral', 'body_network': 'body', 'earth_network': 'busbar',
                  'return_network': 'return'}
# Standard designation of each point (IEC 60364-4-44 442): RB the system
# (neutral) earth, RE the substation earth, RA the earth of the exposed
# parts of an LV installation. A busbar above 1 kV is on a substation earth (RE).
# The LV return earth of a transformer (ADR 0066) is where the LV protective
# conductors (PE) are earthed.
DESIGNATION = {'neutral': 'RB', 'body': 'RE', 'return': 'PE'}
# Rated voltage field of each winding of a source, in node order
WINDING_VOLTAGE_CODES = {'element_transformer': ('vn_hv_kv', 'vn_lv_kv'),
                         constants.TRAFO_1PH_CODE: ('vn_hv_kv', 'vn_lv_kv'),
                         'element_transformer3w': ('vn_hv_kv', 'vn_mv_kv', 'vn_lv_kv')}
# Ends of a line whose return conductor is not connected
OPEN_ENDS = {constants.RETURN_SOURCE_END: ('load',), constants.RETURN_LOAD_END: ('source',),
             constants.RETURN_NOT_CONNECTED: ('source', 'load')}


@dataclass(frozen=True)
class Connection:
    """An earthing point of an element that is connected to an earth network"""
    ekey: tuple
    network: str           # uid of the earth network
    point: str             # neutral, body, busbar or return
    designation: str       # RB, RE, RA or PE; None if the voltage is not known
    winding: str = ''      # 'mv' or 'lv' of a three-winding transformer


def _zone_voltage(network, earthing, gnode):
    """Rated voltage (kV) of the earthing zone of ``gnode``, from the rated
    voltage of a source winding of the zone; None if the zone has no source
    or the windings differ. No analysis is needed."""
    index = earthing.node_zone.get(gnode)
    if index is None:
        return None
    voltages = set()
    for anchor in earthing.zones[index]['anchors']:
        element = network.base_elements[anchor.ekey]
        codes = WINDING_VOLTAGE_CODES.get(element.code, ('vn_kv',))
        nodes = network.element_nodes(anchor.ekey)
        code = codes[nodes.index(anchor.node)] if len(codes) > 1 and anchor.node in nodes else codes[-1]
        value = element.fields.get(code, {}).get('value')
        if isinstance(value, (int, float)):
            voltages.add(float(value))
    return voltages.pop() if len(voltages) == 1 else None


def _busbar_designation(network, earthing, ekey):
    """RA for a busbar up to 1 kV, RE above; None if its voltage is not known"""
    gnodes = network.element_nodes(ekey)
    kv = _zone_voltage(network, earthing, gnodes[0]) if gnodes else None
    if kv is None:
        return None
    return 'RA' if kv <= constants.LV_LIMIT_KV else 'RE'


def connections(network, earthing, listed):
    """:class:`Connection` of every earthing point in use, in the order of the
    elements. ``listed``: uids of the earth networks of the project"""
    found = []
    for ekey, element in sorted(network.base_elements.items()):
        for code in earthnetworks.network_field_codes(element):
            field = element.fields[code]
            uid = field['value']
            if not uid or uid not in listed or field.get('status_enable') is False:
                continue
            # Three-winding transformers: '_mv'/'_lv' name the winding
            base, winding = (code[:-3], code[-2:]) if code.endswith(('_mv', '_lv')) else (code, '')
            point = POINT_OF_FIELD[base]
            designation = (_busbar_designation(network, earthing, ekey) if point == 'busbar'
                           else DESIGNATION[point])
            found.append(Connection(ekey, uid, point, designation, winding))
    return found


def element_regions(network, earthing):
    """``(regions, {element key: index of its region or None})``. A region is an
    earthing zone split at its busbar overrides: ``(zone index, key of the
    element that sets the system)``. All its elements have the same system. An
    element without a supply has no region."""
    regions, found = [], {}
    for ekey, element in sorted(network.base_elements.items()):
        node = earthing.element_node(ekey)
        if node is None or (element.code in constants.NON_ELEMENT_CODES and element.code != 'element_wire'):
            continue
        region = (earthing.node_zone.get(node), earthing.element_origin(ekey))
        if None in region:
            found[ekey] = None
            continue
        if region not in regions:
            regions.append(region)
        found[ekey] = regions.index(region)
    return regions, found


def _line_open_ends(network, ekey, element):
    """``[(end, [x, y]), ...]`` of the return conductor ends of a line that
    are not connected (ADR 0046), on the line's own sheet. The source end is
    the end towards the supply; a line that is not supplied gets no marks,
    since its source end is not known."""
    field = element.fields.get('return_conductor')
    if not field or field.get('status_enable') is False or field['value'] not in OPEN_ENDS:
        return []
    gnodes = network.element_nodes(ekey)
    if len(gnodes) != 2:
        return []
    # Without a path to a source there is no node above, and with a path from
    # both ends there are two: the source end is not known
    upstream = network.topology.nodes_above(ekey) & set(gnodes)
    if len(upstream) != 1:
        return []
    source_index = gnodes.index(min(upstream))
    # Step 1: global position of each end, in the same order as the nodes
    positions = []
    for _p0, ports in element.get_nodes(str(ekey)):
        port = ports[0]
        positions.append(list(port) if len(port) == 2 else None)
    # Step 2: the ends that are not connected
    ends = {'source': source_index, 'load': 1 - source_index}
    return [(end, positions[ends[end]]) for end in OPEN_ENDS[field['value']] if positions[ends[end]] is not None]


def open_ends(network):
    """``{element key: [(end, [x, y]), ...]}`` of the lines with a return
    conductor that is not connected at an end"""
    found = {}
    for ekey, element in sorted(network.base_elements.items()):
        if element.code in constants.LINE_ELEMENT_CODES:
            ends = _line_open_ends(network, ekey, element)
            if ends:
                found[ekey] = ends
    return found
