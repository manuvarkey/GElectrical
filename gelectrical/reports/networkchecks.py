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

"""Connection check of the network graphs (ADR 0068): what stands out in the
way the network and its earthing are connected, as a short list above each
graph. It takes the place of the element graph that the export folder had.

It lists how things are connected, so that a drawing mistake is found. It does
not judge them: limits and standards belong to the rules check."""

from networkx.utils import UnionFind

from ..core import constants
from ..model.earthnetworks import BODY, NEUTRAL

WARNING, INFO = 'warning', 'info'
MAX_NAMES = 12


def _names(names):
    """Comma separated names, shortened when there are many"""
    names = [str(name) for name in names]
    more = len(names) - MAX_NAMES
    return ', '.join(names[:MAX_NAMES]) + (' and %d more' % more if more > 0 else '')


def _references(network, ekeys):
    return _names(network.base_elements[ekey].fields['ref']['value'] for ekey in sorted(ekeys))


def _nodes(network, nodes):
    """``node`` or ``nodes`` and the numbers, with their busbars"""
    busbars = network.topology.busbars_by_node()

    def text(node):
        names = ', '.join(str(network.base_elements[ekey].fields['ref']['value']) for ekey in busbars.get(node, ()))
        return '%s (%s)' % (node, names) if names else str(node)
    return ('node ' if len(nodes) == 1 else 'nodes ') + _names(text(node) for node in sorted(nodes))


def _open_devices(network):
    """Switching devices with an open way, changeover switches left out: they
    always have one"""
    return {ekey for ekey, element in network.base_elements.items() if element.code in constants.SWITCH_ELEMENT_CODES
            and any(not closed for _u, _w, closed in network.element_links(ekey))}


def power_checks(project):
    """``[(level, text)]`` of the power network"""
    network = project.networkmodel
    in_service, elements = network.in_service_keys(), network.base_elements
    # Step 1: the nodes joined by what is in service and closed
    parts, nodes, supplies = UnionFind(), set(), []
    for ekey, element in elements.items():
        gnodes = network.element_nodes(ekey)
        if element.code in constants.NON_ELEMENT_CODES or not gnodes:
            continue
        nodes.update(gnodes)
        if element.code in constants.TRAFO_ELEMENT_CODES:
            parts.union(*gnodes)
        for u, w, closed in network.element_links(ekey):
            if closed:
                parts.union(u, w)
        if element.code in ('element_grid', 'element_generator') and ekey in in_service:
            supplies.append((gnodes[0], ekey))
    supplied = {}
    for node, ekey in supplies:
        supplied.setdefault(parts[node], []).append(ekey)

    # Step 2: what stands out
    found = []
    dead = {node for node in nodes if parts[node] not in supplied}
    if dead:
        found.append((WARNING, 'No supply at %s.' % _nodes(network, dead)))
    opened = _open_devices(network)
    if opened:
        found.append((INFO, 'Open switching devices: %s.' % _references(network, opened)))
    out = {ekey for ekey in elements if ekey not in in_service} - opened
    if out:
        found.append((INFO, 'Out of service: %s.' % _references(network, out)))
    if len(supplied) > 1:
        found.append((INFO, 'The network has %d separate parts, supplied by %s.' % (
            len(supplied), '; '.join(_references(network, ekeys) for ekeys in supplied.values()))))
    for ekeys in supplied.values():
        if len(ekeys) > 1:
            found.append((INFO, 'Supplies in parallel: %s.' % _references(network, ekeys)))
    return found


def earth_checks(project):
    """``[(level, text)]`` of the earth network"""
    network, earthing = project.networkmodel, project.analysis.earthing
    earth, elements = earthing.return_path.earth_model, network.base_elements
    found = []

    # Step 1: the return conductors
    lines = {ekey: element.return_bonding() for ekey, element in elements.items()
             if element.code in constants.LINE_ELEMENT_CODES and network.element_links(ekey)}
    one_end = [ekey for ekey, bonding in lines.items() if bonding in ('source', 'load')]
    none = [ekey for ekey, bonding in lines.items() if bonding is None]
    if one_end:
        found.append((INFO, 'Return conductor connected at one end only: %s.' % _references(network, one_end)))
    if none:
        found.append((INFO, 'No return conductor, or not connected at either end (earth faults return through the ground): %s.'
                      % _references(network, none)))
    opened = _open_devices(network)
    if opened:
        found.append((INFO, 'Return conductors stay connected across the open devices %s.' % _references(network, opened)))

    # Step 2: nodes without an earth
    if earthing.no_return_nodes:
        found.append((WARNING, 'No return path for an earth fault at %s: the return conductors reach no earth '
                      'electrode or earthed source, or the neutral of the source is isolated.'
                      % _nodes(network, earthing.no_return_nodes)))

    # Step 3: earth networks
    joined = {uid for link in earth.links for uid in (link.a, link.b)}
    alone = [item.name for uid, item in earth.networks.items()
             if uid in joined and not any(c.network == uid for c in earth.connections)]
    if alone:
        found.append((WARNING, 'Earth networks reached only through an earth link: %s.' % _names(alone)))
    used = {c.network for c in earth.connections} | joined
    unused = [record['name'] for uid, record in (getattr(project, 'earth_networks', None) or {}).items() if uid not in used]
    if unused:
        found.append((INFO, 'Earth networks in the list with nothing connected to them: %s.' % _names(unused)))
    for uid, item in earth.networks.items():
        nodes = {c.gnode for c in earth.connections if c.network == uid and c.kind in (BODY, NEUTRAL)}
        busbars = {c.ekey for c in earth.connections if c.network == uid and elements[c.ekey].code == 'element_busbar'}
        if len(busbars) > 1:
            found.append((INFO, '%s is shared by the busbars %s (nodes %s).' % (
                item.name, _references(network, busbars), _names(sorted(nodes)))))
    return found
