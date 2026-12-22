#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# hvfaultchecks
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 3 of the License, or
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
"""Voltages of HV earth faults and the checks on them (ADR 0062, ADR 0064).

An earth fault above 1 kV raises the earth electrode of the substation, and
with it the enclosures and the neutral of the LV system. This module gives

* UE at the HV nodes against UE permissible (rule E-14),
* Uf on the LV busbars against the permissible touch voltage UTp (E-15),
* U1 and U2, the stress voltages of the LV equipment, against their limit
  (E-22).

The rules and the results read the same checks. The module works on an
:class:`earthing.EarthingModel` and knows no rule or result code.
"""

from collections import namedtuple

from ..core import constants, standards
from .earthnetworks import BODY, electrode_entries, linked
from .topology import edge_elements

# One limit check of an HV earth fault (ADR 0064): the voltage, its
# permissible value, the fault duration tF (s) the limit is read for and a
# text naming the fault and the device that gives tF
Check = namedtuple('Check', 'value limit t_f basis')


def _winding_suffix(network, anchor):
    """Field suffix of the transformer winding an anchor stands for"""
    element = network.base_elements[anchor.ekey]
    if element.code != 'element_transformer3w':
        return ''
    return '_mv' if network.element_nodes(anchor.ekey)[1] == anchor.node else '_lv'


def _linked_tn_sources(earthing):
    """``[anchor]``: the LV transformer windings fed from an HV node with an
    earth potential result, in a TN system, whose neutral is on the
    substation earth RE (*Linked*, TN-a of IEC 60364-4-44 442). An HV earth
    fault raises the LV neutral and protective conductors of these."""
    results = []
    for anchor, element, _hv_node, suffix in _hv_fed_windings(earthing):
        if anchor.system not in constants.EARTHING_TN_SYSTEMS:
            continue
        if linked(element, suffix):
            results.append(anchor)
    return results


def _hv_fault_times(earthing):
    """``{HV fault gnode: (t_f, basis)}``: how long (s) each HV earth fault
    that raises LV nodes lasts (the faults of
    ``earthing.transferred_by_fault``), and why (ADR 0064).

    The fault is cleared by the devices upstream of the busbar at the
    fault node, or of the transformer fed from that node
    (:meth:`EarthingModel.fault_duration`)."""
    net = earthing.network
    busbar_at = net.topology.busbar_at
    fed_from = {hv_node: anchor.ekey for anchor, _element, hv_node, _suffix in _hv_fed_windings(earthing)}
    faults = {fault for values in earthing.transferred_by_fault.values() for fault in values}
    times = {}
    for fault in faults:
        i_ka = earthing.lg_fault_ka.get(fault)
        ekey = busbar_at(fault) or fed_from.get(fault)
        times[fault] = earthing.fault_duration(ekey, fault, i_ka)
    return times


def _worst_fault(voltages, times, default_time, limit_of, offset=0.0, preferred=None):
    """:class:`Check` of the HV fault with the smallest margin.

    ``voltages`` is ``{fault gnode: V}``, the voltage each fault raises;
    ``times`` is ``{fault gnode: (t_f, basis)}`` and ``default_time`` the
    ``(t_f, basis)`` of a fault not in it; ``offset`` is added to the
    voltage (U0 for the stress voltage). Each fault is
    checked with the time it lasts, since a short fault is allowed a higher
    voltage. Faults that raise nothing are left out. If none raises
    anything, the result is ``offset`` with the time of the ``preferred``
    fault (the source's own HV node), so that the limit shown belongs to
    that fault and not to an unrelated one."""
    worst = None
    for fault, voltage in sorted(voltages.items(), key=lambda item: str(item[0])):
        if voltage <= 1e-6:
            continue
        t_f, basis = times.get(fault, default_time)
        limit = limit_of(t_f)
        if worst is None or voltage + offset - limit > worst.value - worst.limit:
            worst = Check(voltage + offset, limit, t_f, basis)
    if worst is None:
        t_f, basis = times.get(preferred, default_time)
        worst = Check(offset, limit_of(t_f), t_f, basis)
    return worst


def tn_board_checks(earthing):
    """Values of rule E-15 as ``[(ekey, source ekey, Uf, limit, t_f)]``
    (ADR 0045, 0046).

    With the LV neutral on RE (see :func:`_linked_tn_sources`), an HV earth
    fault raises the protective conductors of the TN system. The coupled
    return path model gives the voltage Uf at every LV node, for each HV
    fault: the PEN and the LV electrodes in parallel with RE lower it, and
    it falls along the PEN away from the substation.

    Every TN busbar of the zone outside the substation (see
    :func:`_substation_nodes`) is checked against the permissible touch
    voltage UTp for the time its fault lasts. The transformer gets the
    worst of all TN nodes outside the substation, busbar or not. Busbars
    of other systems (a TT board keeps its enclosures on its own
    electrode) are left out. Equipment inside the substation stands on RE
    and is covered by E-14, so a zone with no TN node outside the
    substation has no E-15 entry."""
    net = earthing.network
    busbar_at = net.topology.busbar_at
    times = _hv_fault_times(earthing)
    results = []
    hv_node_of = {anchor.ekey: hv_node for anchor, _e, hv_node, _s in _hv_fed_windings(earthing)}
    model = net.earth_model(earthing.default_system).in_service_view(net.in_service_keys())
    for anchor in _linked_tn_sources(earthing):
        if anchor.node not in earthing.node_zone:
            continue
        zone = earthing.zones[earthing.node_zone[anchor.node]]
        substation = _substation_nodes(net, model, anchor)
        worst = None
        for node in sorted(zone['nodes'], key=str):
            if node in substation or earthing.node_system.get(node) not in constants.EARTHING_TN_SYSTEMS:
                continue
            voltages = earthing.transferred_by_fault.get(node)
            if not voltages:
                continue
            check = _worst_fault(voltages, times, _max_time(earthing), standards.permissible_touch_voltage,
                                 preferred=hv_node_of.get(anchor.ekey))[:3]
            if busbar_at(node):
                results.append((busbar_at(node), anchor.ekey, *check))
            if worst is None or check[0] - check[1] > worst[0] - worst[1]:
                worst = check
        if worst is not None:
            results.append((anchor.ekey, anchor.ekey, *worst))
    return results


def _neutral_node(network, graph, zone_nodes, board, source):
    """Node whose return-layer voltage is the neutral voltage of a board,
    or None if the board is not connected to the source.

    The neutral carries no earth fault current where it runs apart from
    the protective conductor, so it keeps the voltage of the point where it
    was last joined to it: the downstream end of the nearest line with a
    PEN on the way to the source (where TN-C-S splits), else the source
    itself (TN-S, joined at the star point)."""
    import networkx as nx  # lazy: keeps networkx off the backend start path
    if graph is None or board not in graph or source not in graph:
        return None
    try:
        path = nx.shortest_path(graph.subgraph(zone_nodes), board, source)
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return None
    for here, upstream in zip(path, path[1:]):
        # Any of the elements in parallel between the two nodes may carry the PEN
        for data in edge_elements(graph, here, upstream):
            element = network.base_elements.get(data.get('key'))
            if element is not None and element.code in constants.LINE_ELEMENT_CODES and element.has_pen():
                return here
    return source


def _neutral_voltages(earthing, net, graph, zone_nodes, board, anchor, element, suffix):
    """``{HV fault gnode: V}``: the voltage of the LV neutral at a board for
    each HV earth fault, from one source winding (ADR 0062, ADR 0058 §3).

    * TN: the neutral is joined to the protective conductor where the PEN
      ends (:func:`_neutral_node`), and has the voltage of that node.
    * TT and IT with the neutral on the substation earth RE (*Linked*): the
      voltage of RE, which is the voltage at the winding's own node.
    * A neutral on an earth of its own (*Separate*) or isolated: 0, the
      neutral taken at remote earth as IEC 60364-4-44 Table 44.A1 does.
      A neutral earth joined to RE by an earth link is not followed."""
    if anchor.system in constants.EARTHING_TN_SYSTEMS:
        node = _neutral_node(net, graph, zone_nodes, board, anchor.node)
        return earthing.transferred_by_fault.get(node, {}) if node is not None else {}
    if linked(element, suffix):
        return earthing.transferred_by_fault.get(anchor.node, {})
    return {}


def substation_sources(earthing):
    """``{gnode: {transformer ekey}}``: the LV nodes inside the substation
    of each transformer winding fed from an HV node with an earth potential
    result (:func:`_substation_nodes`)"""
    net = earthing.network
    model = net.earth_model(earthing.default_system).in_service_view(net.in_service_keys())
    results = {}
    for anchor, _element, _hv_node, _suffix in _hv_fed_windings(earthing):
        for node in _substation_nodes(net, model, anchor):
            results.setdefault(node, set()).add(anchor.ekey)
    return results


def _max_time(earthing):
    """``(t_f, basis)`` of an HV fault with no clearing time worked out"""
    return earthing.max_disc_time, 'No HV earth fault found: maximum disconnection time'


def board_checks(earthing):
    """HV earth fault voltages on the LV busbars and on the LV nodes in the
    substation (ADR 0062, ADR 0064, after ADR 0058).

    Returns ``[(busbar ekey or None, gnode, inside, uf, us)]``, with ``uf``
    the :class:`Check` of Uf against UTp and ``us`` that of the stress
    voltage against Table 44.A2. There is one entry per in-service LV
    busbar in a zone fed by a transformer winding whose HV node has an
    earth potential result, and one per LV node inside the substation
    with no busbar (the busbar ekey is then None). The worst case
    (smallest margin) over the HV faults and the zone's sources is kept.

    For each HV fault f and source winding s:

    * Uf(f) is the voltage of the enclosures at the node (the return layer
      voltage of the coupled return path model, 0 where the fault passes
      no voltage there).
    * The stress voltage is |V_N(f, s) - Uf(f)| + U0 (sqrt(3)*U0 in IT),
      with V_N from :func:`_neutral_voltages`. Inside the substation it is
      U1 (LV equipment in the substation), at least the winding's U1 of
      Table 44.A1 (:func:`stress_checks`); elsewhere U2
      (IEC 60364-4-44 442.2, Table 44.A1).

    ``inside`` is True for a node inside the substation of any of its
    sources (:func:`_substation_nodes`): the winding's LV node, the nodes
    joined to it by switching devices only and the busbars on RE. Its Uf
    is not a touch voltage (the ground there rises with the enclosures;
    E-14 covers it), so the entry still carries the Uf check, but the
    rules check and the results use it only outside. The limits are UTp
    and Table 44.A2 for the time each fault lasts."""
    import math
    net = earthing.network
    graph = net.graph_with_status
    busbar_at = net.topology.busbar_at
    in_service = net.in_service_keys()
    times = _hv_fault_times(earthing)
    model = net.earth_model(earthing.default_system).in_service_view(in_service)
    # U1 of Table 44.A1 for each winding: the LV equipment of the substation
    # stands on RE even where its protective conductor is earthed apart
    # (TN-b), which the node's own return layer voltage does not show
    table_u1 = {node: check for _ekey, check, _u_2, node in _table_stress(earthing)}
    per_node = {}
    for anchor, element, hv_node, suffix in _hv_fed_windings(earthing):
        if anchor.node not in earthing.node_zone:
            continue
        zone_nodes = earthing.zones[earthing.node_zone[anchor.node]]['nodes']
        substation = _substation_nodes(net, model, anchor)
        for node in sorted(zone_nodes, key=str):
            # Step 1: the busbars of the zone, and the nodes in the substation
            ekey = busbar_at(node)
            inside = node in substation
            vn_kv = earthing.node_voltage(node)
            if ekey is not None and ekey not in in_service:
                ekey = None
            if (ekey is None and not inside) or not vn_kv or vn_kv > constants.LV_LIMIT_KV:
                continue
            # Step 2: system voltage and the stress limit's U0 at the node
            u0 = vn_kv*1000/math.sqrt(3)
            it = earthing.node_system.get(node) == 'IT'
            u_system = math.sqrt(3)*u0 if it else u0
            neutral = element.fields.get('neutral_distributed', {}).get('value', False)
            u0_limit = math.sqrt(3)*u0 if it and not neutral else u0
            # Step 3: enclosure and neutral voltages for each HV fault
            enclosure = earthing.transferred_by_fault.get(node, {})
            neutral_v = _neutral_voltages(earthing, net, graph, zone_nodes, node, anchor, element, suffix)
            faults = set(enclosure) | set(neutral_v)
            stress = {f: abs(neutral_v.get(f, 0.0) - enclosure.get(f, 0.0)) for f in faults}
            # Step 4: worst fault of this source for each check
            uf = _worst_fault(enclosure, times, _max_time(earthing), standards.permissible_touch_voltage,
                              preferred=hv_node)
            us = _worst_fault(stress, times, _max_time(earthing),
                              lambda t_f, u=u0_limit: standards.permissible_stress_voltage(t_f, u),
                              offset=u_system, preferred=hv_node)
            # Step 5: inside the substation U1 is at least that of Table 44.A1
            if inside and anchor.node in table_u1:
                u_1 = table_u1[anchor.node]
                if u_1.value - u_1.limit > us.value - us.limit:
                    us = u_1
            # Step 6: keep the worst over the sources of the node
            old = per_node.get(node)
            if old is None:
                per_node[node] = [ekey, inside, uf, us]
                continue
            old[1] = old[1] or inside
            if uf.value - uf.limit > old[2].value - old[2].limit:
                old[2] = uf
            if us.value - us.limit > old[3].value - old[3].limit:
                old[3] = us
    # Busbars first, in key order (the order of the rule messages), then the
    # substation nodes without a busbar
    entries = sorted(per_node.items(), key=lambda item: (item[1][0] is None, item[1][0] or (), str(item[0])))
    return [(ekey, node, inside, uf, us) for node, (ekey, inside, uf, us) in entries]


def hv_earth_checks(earthing):
    """``{gnode: (check, ekey)}`` of the HV nodes with an earth potential
    result (ADR 0062): ``check`` is the :class:`Check` of UE against UE
    permissible.

    UE is the higher of the EPR for a fault at the node and for faults
    elsewhere. UE permissible is UTp for the time the node's own fault
    lasts (IEC 61936-1 10.4, EN 50522 5.4.2; owner 2026-12-21): with no
    touch voltage measures assumed, the touch voltage can reach UE. A higher UE asks for measures
    (for example potential grading) and a check of the touch voltages.
    ``ekey`` is the busbar at the node, else the element holding the
    electrode, else None."""
    net = earthing.network
    busbar_at = net.topology.busbar_at
    entries = electrode_entries(net)
    results = {}
    for node, result in sorted(earthing.earth_potentials.items(), key=lambda item: str(item[0])):
        vn_kv = earthing.node_voltage(node)
        if vn_kv is None or vn_kv <= constants.LV_LIMIT_KV or result['epr_v'] is None:
            continue
        ekey = busbar_at(node) or (entries.get(node) or [None])[0]
        epr = max(result['epr_v'] or 0, result['epr_received_v'] or 0)
        # How long the fault at the node lasts (ADR 0064)
        t_f, basis = earthing.fault_duration(ekey, node, result.get('i_k1_ka'))
        results[node] = (Check(epr, standards.permissible_touch_voltage(t_f), t_f, basis), ekey)
    return results


def _substation_nodes(network, model, anchor):
    """Nodes inside the substation of a source winding (ADR 0047 phase 3):
    the nodes whose exposed parts are on the substation earth RE (the
    winding's body network), and the nodes joined to these or to the
    winding's own node by switching devices only.

    Equipment there stands on RE, so an HV earth fault raises it together
    with the ground around it (E-14 covers it). A board fed by a line is
    inside when its exposed parts are on RE (one network: the user's choice
    that it lies within the substation earth grid, section 6); a board with
    its own electrode, or with none, is outside."""
    element = network.base_elements[anchor.ekey]
    suffix = _winding_suffix(network, anchor)
    substation_earth = element.fields.get('body_network' + suffix, {}).get('value')
    seeds = {anchor.node}
    if substation_earth:
        seeds |= {c.gnode for c in model.connections
                  if c.kind == BODY and c.network == substation_earth and not c.local}
    nodes = set()
    for seed in seeds:
        if seed not in nodes:
            nodes |= _switched_nodes(network, seed)
    return nodes


def _switched_nodes(network, gnode):
    """Nodes joined to ``gnode`` through switching devices only (no line):
    the LV board of the substation, at the potential of RE"""
    import networkx as nx  # lazy: keeps networkx off the backend start path
    graph = network.graph_with_status
    if graph is None or gnode not in graph:
        return {gnode}
    # The edges of the switching devices (two-node elements other than
    # lines and transformers); one of several elements in parallel is enough
    switched = nx.Graph((u, w) for u, w, data in graph.edges(data=True)
                        if data.get('code') not in constants.LINE_ELEMENT_CODES
                        and data.get('code') not in constants.TRAFO_ELEMENT_CODES
                        and len(network.element_nodes(data.get('key'))) == 2)
    switched.add_node(gnode)
    return set(nx.node_connected_component(switched, gnode))


def _hv_fed_windings(earthing):
    """``[(anchor, element, hv_node, suffix)]``: the LV (up to 1 kV)
    transformer windings whose HV node has an earth potential result"""
    net = earthing.network
    potentials = earthing.earth_potentials
    results = []
    for zone in earthing.zones:
        for anchor in zone['anchors']:
            element = net.base_elements[anchor.ekey]
            if element.code not in constants.TRAFO_ELEMENT_CODES:
                continue
            vn_lv = earthing.node_voltage(anchor.node)
            if vn_lv is None or vn_lv > constants.LV_LIMIT_KV:
                continue
            hv_node = net.element_nodes(anchor.ekey)[0]
            if hv_node not in potentials or potentials[hv_node]['epr_v'] is None:
                continue
            results.append((anchor, element, hv_node, _winding_suffix(net, anchor)))
    return results


def stress_checks(earthing, with_node=False):
    """Values of rule E-22 as ``[(ekey, U1, U2, limit, t_f)]`` (ADR 0045),
    from :func:`_table_stress`. With ``with_node`` each entry also ends
    with the winding's LV node."""
    checks = []
    for anchor, u_1, u_2, node in _table_stress(earthing):
        check = (anchor, u_1.value, u_2, u_1.limit, u_1.t_f)
        checks.append(check + (node,) if with_node else check)
    return checks


def _table_stress(earthing):
    """``[(transformer ekey, U1 check, U2, LV node)]``: the stress voltages
    of IEC 60364-4-44 Table 44.A1 for an HV earth fault at the substation
    (442.2), with R*IE the potential of RE (the earth potential rise of the
    HV node, from the coupled return path model):

    * U1, on the LV equipment in the substation (exposed parts on RE):
      R*IE + U0 where the LV neutral is not on RE (*Separate*, "b", or
      isolated), else U0;
    * U2, on the LV equipment of the installation: R*IE + U0 in TT and IT
      with the neutral on RE (*Linked*, "a"; the exposed parts are on
      their own electrodes), else U0.

    In IT, U0 becomes sqrt(3)*U0 (a first fault may be present). The
    limit is U0 + 250 V above 5 s and U0 + 1200 V up to 5 s (Table 44.A2),
    with the line-to-line voltage as U0 where the neutral is not
    distributed. The fault is the one at the transformer's HV node, cleared
    as :meth:`EarthingModel.fault_duration` gives it. :func:`board_checks`
    uses U1 for the nodes in the substation."""
    import math
    net = earthing.network
    busbar_at = net.topology.busbar_at
    checks = []
    for anchor, element, hv_node, suffix in _hv_fed_windings(earthing):
        # Step 1: potential of RE and how long the fault lasts
        result = earthing.earth_potentials[hv_node]
        epr = max(result['epr_v'] or 0, result['epr_received_v'] or 0)
        t_f, basis = earthing.fault_duration(busbar_at(hv_node) or anchor.ekey, hv_node, result.get('i_k1_ka'))
        # Step 2: U1 and U2 of Table 44.A1 and the Table 44.A2 limit
        fields = element.fields
        on_re = linked(element, suffix)
        u0 = earthing.node_voltage(anchor.node)*1000/math.sqrt(3)
        it = anchor.system == 'IT'
        u_system = math.sqrt(3)*u0 if it else u0
        u_1 = u_system if on_re else epr + u_system
        u_2 = epr + u_system if on_re and anchor.system in ('TT', 'IT') else u_system
        neutral = fields.get('neutral_distributed', {}).get('value', False)
        u0_limit = math.sqrt(3)*u0 if it and not neutral else u0
        limit = standards.permissible_stress_voltage(t_f, u0_limit)
        checks.append((anchor.ekey, Check(u_1, limit, t_f, basis), u_2, anchor.node))
    return checks
