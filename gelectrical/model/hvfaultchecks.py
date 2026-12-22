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
with it the enclosures and the neutral of the LV system.
:class:`HvFaultStudy` works out

* UE at the HV nodes against UE permissible (rule E-14),
* Uf on the LV busbars against the permissible touch voltage UTp (E-15),
* U1 and U2, the stress voltages of the LV equipment, against their limit
  (E-22).

The rules and the results read the same study, so the value shown is the
value checked. The module works on an :class:`earthing.EarthingModel` and
knows no rule or result code.
"""

import functools
import math
from collections import namedtuple
from dataclasses import dataclass
from typing import Any

from ..core import constants, standards
from .earthnetworks import BODY, electrode_entries, linked
from .returnpath import highest_epr
from .topology import edge_elements

# HV faults that raise an LV node by no more than this (V) are left out
NO_VOLTAGE = 1e-6
# The U1 of a node without a busbar is listed on the transformer only if it
# is worse than that of the busbars by more than this (V)
SAME_MARGIN = 1e-9


# One check and the worst of several

class Check(namedtuple('Check', 'value limit t_f basis')):
    """One limit check of an HV earth fault (ADR 0064): the voltage, its
    permissible value, the fault duration tF (s) the limit is read for and a
    text naming the fault and the device that gives tF"""
    __slots__ = ()

    @property
    def margin(self):
        """What is left up to the limit (V), negative above it"""
        return self.limit - self.value


def worst(checks):
    """The check with the smallest margin, the first one on a tie. Not the
    highest voltage: a short fault is allowed a higher one."""
    return min(checks, key=lambda check: check.margin)


def _worst_fault(voltages, times, default_time, limit_of, offset=0.0, preferred=None):
    """:class:`Check` of the HV fault with the smallest margin.

    ``voltages`` is ``{fault gnode: V}``, the voltage each fault raises;
    ``times`` is ``{fault gnode: (t_f, basis)}`` and ``default_time`` the
    ``(t_f, basis)`` of a fault not in it; ``offset`` is added to the
    voltage (U0 for the stress voltage). Each fault is checked with the time
    it lasts. Faults that raise nothing are left out. If none raises
    anything, the result is ``offset`` with the time of the ``preferred``
    fault (the source's own HV node), so that the limit shown belongs to
    that fault and not to an unrelated one."""
    def check(voltage, fault):
        t_f, basis = times.get(fault, default_time)
        return Check(voltage + offset, limit_of(t_f), t_f, basis)

    checks = [check(voltage, fault) for fault, voltage in sorted(voltages.items(), key=lambda item: str(item[0]))
              if voltage > NO_VOLTAGE]
    return worst(checks) if checks else check(0.0, preferred)


# The parts of the study

@dataclass(frozen=True, eq=False)
class FedWinding:
    """An LV (up to 1 kV) transformer winding whose HV node has an earth
    potential result"""
    ekey: Any
    node: Any              # LV node of the winding
    hv_node: Any
    system: str            # earthing system of the winding
    element: Any
    suffix: str            # field suffix of the winding ('', '_mv' or '_lv')
    substation: frozenset  # nodes inside the substation, see HvFaultStudy

    @property
    def neutral_on_re(self):
        """True if the LV neutral is on the substation earth RE (*Linked*,
        arrangement "a" of IEC 60364-4-44 442)"""
        return linked(self.element, self.suffix)

    def system_voltages(self, vn_kv, system):
        """``(voltage, U0 of the limit)`` in V at a node with the nominal
        voltage ``vn_kv`` and the earthing ``system``: the voltage between
        live parts and earth without an HV fault, and the U0 that Table
        44.A2 is read with.

        In IT a first fault may be present, so the voltage is the line to
        line one. The limit then also takes it, unless the neutral is
        distributed."""
        u0 = vn_kv*1000/math.sqrt(3)
        if system != 'IT':
            return u0, u0
        neutral = self.element.fields.get('neutral_distributed', {}).get('value', False)
        return math.sqrt(3)*u0, u0 if neutral else math.sqrt(3)*u0


# The checks at one LV node: ``ekey`` is the busbar there (or None),
# ``inside`` True inside a substation, ``uf`` the Check of Uf against UTp and
# ``us`` that of the stress voltage (U1 inside the substation, U2 elsewhere)
Board = namedtuple('Board', 'ekey node inside uf us')


class HvFaultStudy:
    """Voltages of the HV earth faults of one analysis.

    Each value is worked out on first use and kept. The earthing model must
    hold the results of the short circuit run and the node voltages by then:
    a study belongs to one analysis and is not kept beyond it."""

    def __init__(self, earthing):
        self.earthing = earthing
        self.network = earthing.network

    # Step 1: the windings and how long the faults last

    @functools.cached_property
    def windings(self):
        """The :class:`FedWinding` of every transformer, in the order of the
        zones"""
        net = self.network
        potentials = self.earthing.earth_potentials
        results = []
        for zone in self.earthing.zones:
            for anchor in zone['anchors']:
                element = net.base_elements[anchor.ekey]
                if element.code not in constants.TRAFO_ELEMENT_CODES:
                    continue
                vn_lv = self.earthing.node_voltage(anchor.node)
                if vn_lv is None or vn_lv > constants.LV_LIMIT_KV:
                    continue
                hv_node = net.element_nodes(anchor.ekey)[0]
                if hv_node not in potentials or potentials[hv_node]['epr_v'] is None:
                    continue
                suffix = _winding_suffix(net, anchor)
                results.append(FedWinding(anchor.ekey, anchor.node, hv_node, anchor.system, element, suffix,
                                          self._substation_nodes(anchor, element, suffix)))
        return results

    @functools.cached_property
    def _earth_model(self):
        net = self.network
        return net.earth_model(self.earthing.default_system).in_service_view(net.in_service_keys())

    def _substation_nodes(self, anchor, element, suffix):
        """Nodes inside the substation of a source winding (ADR 0047 phase 3):
        the nodes whose exposed parts are on the substation earth RE (the
        winding's body network), and the nodes joined to these or to the
        winding's own node by switching devices only.

        Equipment there stands on RE, so an HV earth fault raises it together
        with the ground around it (E-14 covers it). A board fed by a line is
        inside when its exposed parts are on RE (one network: the user's choice
        that it lies within the substation earth grid, section 6); a board with
        its own electrode, or with none, is outside."""
        substation_earth = element.fields.get('body_network' + suffix, {}).get('value')
        seeds = {anchor.node}
        if substation_earth:
            seeds |= {c.gnode for c in self._earth_model.connections
                      if c.kind == BODY and c.network == substation_earth and not c.local}
        nodes = set()
        for seed in seeds:
            if seed not in nodes:
                nodes |= _switched_nodes(self.network, seed)
        return frozenset(nodes)

    @functools.cached_property
    def fault_times(self):
        """``{HV fault gnode: (t_f, basis)}``: how long (s) each HV earth fault
        that raises LV nodes lasts (the faults of
        ``earthing.transferred_by_fault``), and why (ADR 0064).

        The fault is cleared by the devices upstream of the busbar at the
        fault node, or of a transformer fed from that node
        (:meth:`EarthingModel.fault_duration`)."""
        busbar_at = self.network.topology.busbar_at
        fed_from = {winding.hv_node: winding.ekey for winding in self.windings}
        faults = {fault for values in self.earthing.transferred_by_fault.values() for fault in values}
        return {fault: self.earthing.fault_duration(busbar_at(fault) or fed_from.get(fault), fault,
                                                    self.earthing.lg_fault_ka.get(fault))
                for fault in faults}

    @property
    def _default_time(self):
        """``(t_f, basis)`` of an HV fault with no clearing time worked out"""
        return self.earthing.max_disc_time, 'No HV earth fault found: maximum disconnection time'

    # Step 2: the HV earths (UE)

    @functools.cached_property
    def hv_earths(self):
        """``{gnode: (check, ekey)}`` of the HV nodes with an earth potential
        result (ADR 0062): ``check`` is the :class:`Check` of UE against UE
        permissible.

        UE is the higher of the EPR for a fault at the node and for faults
        elsewhere. UE permissible is UTp for the time the node's own fault
        lasts (IEC 61936-1 10.4, EN 50522 5.4.2; owner 2026-12-21): with no
        touch voltage measures assumed, the touch voltage can reach UE. A
        higher UE asks for measures (for example potential grading) and a
        check of the touch voltages. ``ekey`` is the busbar at the node, else
        the element holding the electrode, else None."""
        busbar_at = self.network.topology.busbar_at
        results = {}
        for node, result in sorted(self.earthing.earth_potentials.items(), key=lambda item: str(item[0])):
            vn_kv = self.earthing.node_voltage(node)
            if vn_kv is None or vn_kv <= constants.LV_LIMIT_KV or result['epr_v'] is None:
                continue
            ekey = busbar_at(node) or (self._electrodes.get(node) or [None])[0]
            # How long the fault at the node lasts (ADR 0064)
            t_f, basis = self.earthing.fault_duration(ekey, node, result.get('i_k1_ka'))
            results[node] = (Check(highest_epr(result), standards.permissible_touch_voltage(t_f), t_f, basis), ekey)
        return results

    @functools.cached_property
    def _electrodes(self):
        return electrode_entries(self.network)

    # Step 3: the LV nodes (Uf, U1 and U2)

    @functools.cached_property
    def table_u1(self):
        """``{LV node of a winding: Check}`` of U1, the stress voltage of the
        LV equipment in the substation by IEC 60364-4-44 Table 44.A1 (442.2),
        for an HV earth fault at the substation.

        The exposed parts are on RE, whose potential R*IE is the earth
        potential rise of the HV node (from the coupled return path model).
        U1 is R*IE + U0 where the LV neutral is not on RE (*Separate*, "b",
        or isolated), else U0. The limit is U0 + 250 V above 5 s and U0 +
        1200 V up to 5 s (Table 44.A2). IT: :meth:`FedWinding.system_voltages`.

        The fault is the one at the transformer's HV node. Without a busbar
        there, it is cleared by the devices above this transformer, while
        :attr:`fault_times` takes one transformer for all that share the
        node. The two may differ and are kept apart on purpose (ADR 0065 P9)."""
        busbar_at = self.network.topology.busbar_at
        results = {}
        for winding in self.windings:
            result = self.earthing.earth_potentials[winding.hv_node]
            t_f, basis = self.earthing.fault_duration(busbar_at(winding.hv_node) or winding.ekey, winding.hv_node,
                                                      result.get('i_k1_ka'))
            u_system, u0_limit = winding.system_voltages(self.earthing.node_voltage(winding.node), winding.system)
            u_1 = u_system if winding.neutral_on_re else highest_epr(result) + u_system
            results[winding.node] = Check(u_1, standards.permissible_stress_voltage(t_f, u0_limit), t_f, basis)
        return results

    @functools.cached_property
    def boards(self):
        """HV earth fault voltages on the LV busbars and on the LV nodes in the
        substation, as ``[Board]`` (ADR 0062, ADR 0064, after ADR 0058).

        There is one entry per in-service LV busbar in a zone fed by a
        :class:`FedWinding`, and one per LV node inside the substation with no
        busbar. The worst case (smallest margin) over the HV faults and the
        zone's sources is kept.

        A node is ``inside`` if it is in the substation of any of its sources.
        Its Uf is not a touch voltage (the ground there rises with the
        enclosures; E-14 covers it), so the entry still carries the Uf check,
        but the rules and the results use it only outside."""
        earthing = self.earthing
        busbar_at = self.network.topology.busbar_at
        in_service = self.network.in_service_keys()
        per_node = {}
        for winding in self.windings:
            if winding.node not in earthing.node_zone:
                continue
            zone_nodes = earthing.zones[earthing.node_zone[winding.node]]['nodes']
            for node in sorted(zone_nodes, key=str):
                # Step 1: the busbars of the zone, and the nodes in the substation
                ekey = busbar_at(node)
                if ekey is not None and ekey not in in_service:
                    ekey = None
                vn_kv = earthing.node_voltage(node)
                if (ekey is None and node not in winding.substation) or not vn_kv or vn_kv > constants.LV_LIMIT_KV:
                    continue
                board = self._board(winding, zone_nodes, node, ekey, vn_kv)
                # Step 2: keep the worst over the sources of the node
                old = per_node.get(node)
                if old is not None:
                    board = Board(ekey, node, old.inside or board.inside, worst((old.uf, board.uf)),
                                  worst((old.us, board.us)))
                per_node[node] = board
        # Busbars first, in key order (the order of the rule messages), then the
        # substation nodes without a busbar
        return sorted(per_node.values(), key=lambda board: (board.ekey is None, board.ekey or (), str(board.node)))

    def _board(self, winding, zone_nodes, node, ekey, vn_kv):
        """:class:`Board` of an LV node for one source winding. For each HV
        fault f:

        * Uf(f) is the voltage of the enclosures at the node (the return layer
          voltage of the coupled return path model, 0 where the fault passes
          no voltage there).
        * The stress voltage is |V_N(f) - Uf(f)| + U0 (sqrt(3)*U0 in IT), with
          V_N from :meth:`_neutral_voltages`. Inside the substation it is U1,
          at least that of :attr:`table_u1`; elsewhere U2 (IEC 60364-4-44
          442.2, Table 44.A1).

        The limits are UTp and Table 44.A2 for the time each fault lasts."""
        # Step 1: enclosure and neutral voltages for each HV fault
        enclosure = self.earthing.transferred_by_fault.get(node, {})
        neutral = self._neutral_voltages(winding, zone_nodes, node)
        stress = {f: abs(neutral.get(f, 0.0) - enclosure.get(f, 0.0)) for f in set(enclosure) | set(neutral)}
        # Step 2: worst fault for each check
        u_system, u0_limit = winding.system_voltages(vn_kv, self.earthing.node_system.get(node))
        uf = _worst_fault(enclosure, self.fault_times, self._default_time, standards.permissible_touch_voltage,
                          preferred=winding.hv_node)
        us = _worst_fault(stress, self.fault_times, self._default_time,
                          lambda t_f: standards.permissible_stress_voltage(t_f, u0_limit),
                          offset=u_system, preferred=winding.hv_node)
        # Step 3: the LV equipment of the substation stands on RE even where
        # its protective conductor is earthed apart (TN-b), which the node's
        # own return layer voltage does not show: U1 is at least that of the table
        inside = node in winding.substation
        if inside:
            us = worst((us, self.table_u1[winding.node]))
        return Board(ekey, node, inside, uf, us)

    def _neutral_voltages(self, winding, zone_nodes, board):
        """``{HV fault gnode: V}``: the voltage of the LV neutral at a board for
        each HV earth fault, from one source winding (ADR 0062, ADR 0058 §3).

        * TN: the neutral is joined to the protective conductor where the PEN
          ends (:func:`_neutral_node`), and has the voltage of that node.
        * TT and IT with the neutral on the substation earth RE (*Linked*): the
          voltage of RE, which is the voltage at the winding's own node.
        * A neutral on an earth of its own (*Separate*) or isolated: 0, the
          neutral taken at remote earth as IEC 60364-4-44 Table 44.A1 does.
          A neutral earth joined to RE by an earth link is not followed."""
        transferred = self.earthing.transferred_by_fault
        if winding.system in constants.EARTHING_TN_SYSTEMS:
            node = _neutral_node(self.network, self.network.graph_with_status, zone_nodes, board, winding.node)
            return transferred.get(node, {}) if node is not None else {}
        return transferred.get(winding.node, {}) if winding.neutral_on_re else {}

    # Step 4: the element each check is reported on

    @functools.cached_property
    def ue_by_element(self):
        """``{ekey: Check}`` of UE: the elements that hold the electrode of an
        HV earth, and the busbar at its node (which shows UE and UE
        permissible). A transformer may hold several: the worst counts."""
        results = {}
        for node, (check, busbar) in self.hv_earths.items():
            ekeys = set(self._electrodes.get(node, []))
            if ekeys and busbar is not None:
                ekeys.add(busbar)
            for ekey in ekeys:
                results[ekey] = worst((results[ekey], check)) if ekey in results else check
        return results

    @functools.cached_property
    def uf_by_element(self):
        """``{busbar ekey: Check}`` of Uf: the LV busbars outside the
        substation, whatever their system (ADR 0062, after ADR 0058). The
        transformer has none (owner 2026-12-21)."""
        return {board.ekey: board.uf for board in self.boards if board.ekey is not None and not board.inside}

    @functools.cached_property
    def stress_by_element(self):
        """``{busbar or transformer ekey: Check}`` of the stress voltage: U1
        inside the substation, U2 elsewhere (ADR 0062).

        A node inside the substation with no busbar (the transformer's LV
        terminals, nodes behind its switching devices) is reported on the
        transformer, with the worst such node, where no busbar of that
        substation already shows a U1 as bad or worse (C70)."""
        results = {board.ekey: board.us for board in self.boards if board.ekey is not None}
        # The worst U1 of each transformer's substation, busbars and nodes
        # without a busbar apart
        at_busbars, at_nodes = {}, {}
        for board in self.boards:
            if not board.inside:
                continue
            target = at_nodes if board.ekey is None else at_busbars
            for ekey in {winding.ekey for winding in self.windings if board.node in winding.substation}:
                target.setdefault(ekey, []).append(board.us)
        for ekey, checks in at_nodes.items():
            u_1 = worst(checks)
            if ekey not in at_busbars or u_1.margin < worst(at_busbars[ekey]).margin - SAME_MARGIN:
                results[ekey] = u_1
        return results


# Helpers of the study

def _winding_suffix(network, anchor):
    """Field suffix of the transformer winding an anchor stands for"""
    element = network.base_elements[anchor.ekey]
    if element.code != 'element_transformer3w':
        return ''
    return '_mv' if network.element_nodes(anchor.ekey)[1] == anchor.node else '_lv'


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
