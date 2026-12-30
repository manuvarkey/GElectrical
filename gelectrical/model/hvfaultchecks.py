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

The rules and the results read the same study, so the value the user sees is
always the value that was checked. The voltages come from an
:class:`earthing.EarthingModel`.
"""

import functools
import math
from collections import namedtuple
from dataclasses import dataclass
from typing import Any

from ..core import constants, standards
from .earthnetworks import BODY, NEUTRAL, electrode_entries, linked
from .earthvoltages import highest_epr
from .topology import edge_elements, switched_nodes

# An HV fault that raises an LV node by this voltage (V) or less is ignored
NO_VOLTAGE = 1e-6
# U1 at a node without a busbar is reported on the transformer only if it is
# worse than U1 at the busbars. A difference up to this voltage (V) comes from
# rounding and is not counted as worse.
SAME_MARGIN = 1e-9


# One check and the worst of several

class Check(namedtuple('Check', 'value limit t_f basis')):
    """One voltage compared with its limit, for an HV earth fault (ADR 0064).

    ``value`` is the voltage and ``limit`` the permissible one, both in V. The
    limit depends on how long the fault lasts, ``t_f`` in s. ``basis`` says in
    words which fault and which device give that time."""
    __slots__ = ()

    @property
    def margin(self):
        """How far the voltage is below its limit (V). Negative if it is above
        the limit."""
        return self.limit - self.value


def worst(checks):
    """The check with the smallest margin, or the first of them if two are
    equal. This is not always the highest voltage, as a higher one is permitted
    for a shorter fault."""
    return min(checks, key=lambda check: check.margin)


def _worst_fault(voltages, times, default_time, limit_of, offset=0.0, preferred=None):
    """Check the voltage of each HV fault against the limit for the time that
    fault lasts, and return the :class:`Check` with the smallest margin.

    ``voltages``: ``{fault gnode: V}``, the voltage each fault causes.
    ``times``: ``{fault gnode: (t_f, basis)}``, how long each fault lasts.
    ``default_time``: the ``(t_f, basis)`` for a fault that is not in ``times``.
    ``limit_of``: function that gives the limit (V) for a time (s).
    ``offset``: voltage that is there without a fault and is added (U0 for the
    stress voltage).
    ``preferred``: the fault at the HV node of the source itself. If no fault
    causes a voltage, the limit is shown for the time of this one."""
    def check(voltage, fault):
        t_f, basis = times.get(fault, default_time)
        return Check(voltage + offset, limit_of(t_f), t_f, basis)

    checks = [check(voltage, fault) for fault, voltage in sorted(voltages.items(), key=lambda item: str(item[0]))
              if voltage > NO_VOLTAGE]
    return worst(checks) if checks else check(0.0, preferred)


# The parts of the study

@dataclass(frozen=True, eq=False)
class FedWinding:
    """A transformer winding that feeds an LV system (up to 1 kV), and the HV
    node the transformer is connected to. Only transformers with an earth
    potential result at the HV node are included."""
    ekey: Any
    node: Any              # LV node of the winding
    hv_node: Any
    system: str            # earthing system of the winding
    element: Any
    suffix: str            # field suffix of the winding ('', '_mv' or '_lv')
    substation: frozenset  # nodes inside the substation, see HvFaultStudy

    @property
    def neutral_on_re(self):
        """True if the LV neutral is connected to the substation earth RE. The
        input is then *Linked*, arrangement "a" of IEC 60364-4-44 442."""
        return linked(self.element, self.suffix)

    def system_voltages(self, vn_kv, system):
        """Two voltages (V) at a node with the nominal voltage ``vn_kv`` and the
        earthing ``system``:

        1. the voltage between live parts and earth without an HV fault,
        2. the U0 used to read the limit from Table 44.A2.

        In TN and TT both are U0. An IT system may already have a first fault,
        and the voltage to earth is then the line to line voltage. The limit
        uses that voltage too, unless the neutral is distributed. Behind a single-phase
        transformer the voltage to earth is that between the two poles."""
        if self.element.code == constants.TRAFO_1PH_CODE:
            return vn_kv*1000, vn_kv*1000
        u0 = vn_kv*1000/math.sqrt(3)
        if system != 'IT':
            return u0, u0
        neutral = self.element.fields.get('neutral_distributed', {}).get('value', False)
        return math.sqrt(3)*u0, u0 if neutral else math.sqrt(3)*u0


# The checks at one LV node:
# ekey: the busbar at the node, or None
# inside: True if the node is inside a substation
# uf: Check of Uf against UTp
# us: Check of the stress voltage, U1 inside the substation and U2 elsewhere
Board = namedtuple('Board', 'ekey node inside uf us')


class HvFaultStudy:
    """Voltages of the HV earth faults of one analysis.

    Each value is calculated when it is first asked for, and then kept. The
    earthing model must have the results of the short circuit run before that.
    Make a new study for each analysis, as the kept values do not change."""

    def __init__(self, earthing):
        self.earthing = earthing
        self.network = earthing.network

    # Step 1: the windings and how long the faults last

    @functools.cached_property
    def windings(self):
        """The :class:`FedWinding` of each transformer that feeds an LV system,
        in the order of the zones"""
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

    def _substation_nodes(self, anchor, element, suffix):
        """The LV nodes inside the substation of a transformer winding (ADR 0047
        phase 3). These are

        * the node of the winding itself,
        * the nodes whose exposed parts are connected to the substation earth RE,
        * the nodes connected to one of these by switching devices only.

        An HV earth fault raises the equipment there together with the ground
        around it, so rule E-14 covers it. A board fed by a line is inside if the
        user connected its exposed parts to RE. A board with its own electrode,
        or with none, is outside."""
        substation_earth = element.fields.get('body_network' + suffix, {}).get('value')
        seeds = {anchor.node}
        if substation_earth:
            seeds |= {c.gnode for c in self.earthing.return_path.earth_model.connections
                      if c.kind == BODY and c.network == substation_earth and not c.local}
        nodes = set()
        for seed in seeds:
            if seed not in nodes:
                nodes |= switched_nodes(self.network, seed)
        return frozenset(nodes)

    @functools.cached_property
    def fault_times(self):
        """``{HV fault gnode: (t_f, basis)}``: how long (s) each HV earth fault
        lasts that causes a voltage at LV nodes, and which device gives this time
        (ADR 0064).

        The fault is cleared by the devices above the busbar at the fault node.
        Without a busbar there, the devices above a transformer fed from that
        node are used (:meth:`EarthingModel.fault_duration`)."""
        busbar_at = self.network.topology.busbar_at
        fed_from = {winding.hv_node: winding.ekey for winding in self.windings}
        faults = {fault for values in self.earthing.transferred_by_fault.values() for fault in values}
        faults |= {fault for winding in self.windings for fault in self._own_neutral_rises(winding)}
        return {fault: self.earthing.fault_duration(busbar_at(fault) or fed_from.get(fault), fault,
                                                    self.earthing.lg_fault_ka.get(fault))
                for fault in faults}

    def fault_time(self, node):
        """``(t_f, basis)`` of an earth fault at any node, LV too, for the earthing
        design (ADR 0080 D6). It is the time that the checks here use for that
        fault. If two of them use different devices, the longer time counts."""
        times = []
        if node in self.hv_earths:
            check, _ekey = self.hv_earths[node]
            times.append((check.t_f, check.basis))
        if node in self.fault_times:
            times.append(self.fault_times[node])
        if times:
            return max(times, key=lambda item: item[0])
        ekey = self.network.topology.busbar_at(node) or (self._electrodes.get(node) or [None])[0]
        return self.earthing.fault_duration(ekey, node, self.earthing.lg_fault_ka.get(node))

    @property
    def _default_time(self):
        """The ``(t_f, basis)`` used for an HV fault that is not in
        :attr:`fault_times`"""
        return self.earthing.max_disc_time, 'No HV earth fault found: maximum disconnection time'

    # Step 2: the HV earths (UE)

    @functools.cached_property
    def hv_earths(self):
        """UE checked at each HV node with an earth potential result, as
        ``{gnode: (check, ekey)}`` (ADR 0062). ``ekey`` is the busbar at the
        node, else the element with the earth electrode, else None.

        UE is the highest earth potential rise at the node, for a fault there or
        at another node.

        Its limit is the permissible touch voltage UTp for the time that a fault
        at this node lasts (IEC 61936-1 10.4, EN 50522 5.4.2). Without measures
        such as potential grading, the touch voltage can be as high as UE. A UE
        above the limit therefore asks for such measures and a check of the touch
        voltages."""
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
        return electrode_entries(self.earthing.return_path.earth_model)

    # Step 3: the LV nodes (Uf, U1 and U2)

    @functools.cached_property
    def table_u1(self):
        """U1 by IEC 60364-4-44 Table 44.A1 (442.2), as ``{LV node of a winding:
        Check}``. U1 is the stress voltage of the LV equipment in the substation
        for an HV earth fault there.

        The enclosures are connected to RE and rise to the voltage R*IE, which is
        the earth potential rise of the HV node.

        * LV neutral also connected to RE: it rises with the enclosures, U1 = U0.
        * LV neutral on its own earth or isolated: U1 = R*IE + U0. The table
          takes the two earths as independent. Where they are coupled through the
          soil the real voltage is lower, so this stays on the safe side.

        The limit is U0 + 1200 V for a fault up to 5 s, and U0 + 250 V for a
        longer one (Table 44.A2). For IT see :meth:`FedWinding.system_voltages`.

        If there is no busbar at the HV node, the fault time is taken from the
        devices above this transformer. :attr:`fault_times` uses one transformer
        for all that share the node, so its time can differ. Using one time for
        both could change results, so it needs a decision first (ADR 0065 P9)."""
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
        """The voltages of HV earth faults at the LV nodes, as a list of
        :class:`Board` (ADR 0062, ADR 0064).

        The list has each LV busbar in service that is fed by a
        :class:`FedWinding`, and each LV node inside a substation that has no
        busbar. Each entry is the worst case (smallest margin) of all HV faults
        and all sources that feed the node.

        A node is ``inside`` if it is in the substation of one of its sources.
        The ground there rises together with the enclosures, so Uf is not a touch
        voltage. The entry still has a Uf check, but the rules and results use it
        only for nodes outside."""
        earthing = self.earthing
        busbar_at = self.network.topology.busbar_at
        in_service = self.network.in_service_keys()
        per_node = {}
        for winding in self.windings:
            if winding.node not in earthing.node_zone:
                continue
            zone_nodes = earthing.zones[earthing.node_zone[winding.node]]['nodes']
            for node in sorted(zone_nodes, key=str):
                # Step 1: take only LV nodes with a busbar in service, or inside
                # the substation
                ekey = busbar_at(node)
                if ekey is not None and ekey not in in_service:
                    ekey = None
                vn_kv = earthing.node_voltage(node)
                if (ekey is None and node not in winding.substation) or not vn_kv or vn_kv > constants.LV_LIMIT_KV:
                    continue
                board = self._board(winding, zone_nodes, node, ekey, vn_kv)
                # Step 2: if another source also feeds the node, keep the worse
                # result of the two
                old = per_node.get(node)
                if old is not None:
                    board = Board(ekey, node, old.inside or board.inside, worst((old.uf, board.uf)),
                                  worst((old.us, board.us)))
                per_node[node] = board
        # Busbars first, in key order (the order of the rule messages), then the
        # substation nodes without a busbar
        return sorted(per_node.values(), key=lambda board: (board.ekey is None, board.ekey or (), str(board.node)))

    def _board(self, winding, zone_nodes, node, ekey, vn_kv):
        """The :class:`Board` of an LV node for one source winding.

        Two voltages are calculated for each HV fault f:

        * Uf(f): the voltage of the enclosures at the node, from the return path
          model. It is 0 if the fault causes no voltage there.
        * The stress voltage |V_N(f) - Uf(f)| + U0, where V_N is the voltage of
          the neutral (:meth:`_neutral_voltages`). In IT, sqrt(3)*U0 replaces U0.
          It is called U1 inside the substation and U2 elsewhere (IEC 60364-4-44
          442.2, Table 44.A1).

        The limits are UTp for Uf and Table 44.A2 for the stress voltage, each for
        the time the fault lasts."""
        # Step 1: enclosure and neutral voltages for each HV fault
        enclosure = self.earthing.transferred_by_fault.get(node, {})
        neutral = self._neutral_voltages(winding, zone_nodes, node)
        stress = {f: abs(neutral.get(f, 0.0) - enclosure.get(f, 0.0)) for f in set(enclosure) | set(neutral)}
        rises = self._own_neutral_rises(winding)
        if rises:
            # A neutral on its own earth that the fault raises through the soil:
            # the two voltages can have opposite signs, so they are phasors here
            phasors = self.earthing.transferred_phasors.get(node, {})
            stress = {f: abs(rises.get(f, 0.0) - phasors.get(f, 0.0)) for f in set(phasors) | set(rises)}
        # Step 2: worst fault for each check
        u_system, u0_limit = winding.system_voltages(vn_kv, self.earthing.node_system.get(node))
        uf = _worst_fault(enclosure, self.fault_times, self._default_time, standards.permissible_touch_voltage,
                          preferred=winding.hv_node)
        us = _worst_fault(stress, self.fault_times, self._default_time,
                          lambda t_f: standards.permissible_stress_voltage(t_f, u0_limit),
                          offset=u_system, preferred=winding.hv_node)
        # Step 3: inside the substation, U1 is at least the value of Table 44.A1.
        # The equipment there stands on RE even if its protective conductor has a
        # separate earth. The voltage of that conductor, used in step 1, does not
        # include the rise of RE then.
        inside = node in winding.substation
        if inside:
            us = worst((us, self.table_u1[winding.node]))
        return Board(ekey, node, inside, uf, us)

    def _neutral_voltages(self, winding, zone_nodes, board):
        """The voltage of the LV neutral at a board for each HV earth fault, as
        ``{HV fault gnode: V}`` (ADR 0062, ADR 0058 §3).

        * TN: the neutral is connected to the protective conductor where the PEN
          ends (:func:`_neutral_node`), so it has the voltage of that node.
        * TT and IT with the neutral connected to the substation earth RE: the
          voltage of RE, which is the voltage at the node of the winding.
        * TT and IT with the neutral on its own earth or isolated: 0, as in IEC
          60364-4-44 Table 44.A1. If an earth link connects that earth to RE, the
          neutral would rise with RE; this is not taken into account. A rise
          through the soil is (:meth:`_own_neutral_rises`)."""
        transferred = self.earthing.transferred_by_fault
        if winding.system in constants.EARTHING_TN_SYSTEMS:
            node = _neutral_node(self.network, self.network.graph_with_status, zone_nodes, board, winding.node)
            return transferred.get(node, {}) if node is not None else {}
        return transferred.get(winding.node, {}) if winding.neutral_on_re else {}

    def _own_neutral_rises(self, winding):
        """``{HV fault gnode: V}`` (complex): the voltage of the LV neutral of a
        TT or IT winding on its own earth, if that earth is coupled through the
        soil to another one that the fault raises (ADR 0081). Empty otherwise."""
        if winding.system in constants.EARTHING_TN_SYSTEMS or winding.neutral_on_re:
            return {}
        earthing = self.earthing
        uids = {c.network for c in earthing.return_path.earth_model.connections
                if c.kind == NEUTRAL and c.ekey == winding.ekey and c.suffix == winding.suffix}
        return {fault: voltage for uid in uids for fault, voltage in earthing.coupled_voltages.get(uid, {}).items()
                if (earthing.node_voltage(fault) or 0) > constants.LV_LIMIT_KV}

    def fault_with_supply(self, ekey):
        """True if an HV earth fault with a supply belongs to the checks of a busbar or transformer.
        It is at the HV side of a transformer that feeds the zone, or it raises the voltage here or at
        the LV neutral. This does not depend on the supply of the LV part itself: the protective
        conductor brings the voltage also behind an open switch."""
        earthing, nodes = self.earthing, set(self.network.element_nodes(ekey))
        zones, faults = {earthing.node_zone.get(node) for node in nodes}, set()
        for winding in self.windings:
            if earthing.node_zone.get(winding.node) in zones:
                nodes.add(winding.node)
                faults |= {winding.hv_node, *self._own_neutral_rises(winding)}
        for node in nodes:
            faults |= set(earthing.transferred_by_fault.get(node, ()))
        # A node without a supply has NaN as its fault current
        return any(not math.isnan(earthing.lg_fault_ka.get(fault, math.nan)) for fault in faults)

    # Step 4: the element each check is reported on

    @functools.cached_property
    def ue_by_element(self):
        """The UE check of each element it is reported on, as ``{ekey: Check}``:
        the elements with an HV earth electrode, and the busbar at the same node.
        If an element has several electrodes, the worst check is used."""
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
        """The Uf check of each LV busbar outside the substation, as ``{busbar
        ekey: Check}``, for all earthing systems (ADR 0062). Uf is not reported
        on transformers."""
        return {board.ekey: board.uf for board in self.boards if board.ekey is not None and not board.inside}

    @functools.cached_property
    def stress_by_element(self):
        """The stress voltage check of each busbar, as ``{ekey: Check}``. It is U1
        inside the substation and U2 elsewhere (ADR 0062).

        A node inside the substation may have no busbar, for example the LV
        terminals of the transformer. The worst of these nodes is reported on the
        transformer, but only if it is worse than all busbars in the
        substation."""
        results = {board.ekey: board.us for board in self.boards if board.ekey is not None}
        # Collect the U1 checks in the substation of each transformer, separately
        # for busbars and for nodes without a busbar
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
    """Ending of the field names for the transformer winding of ``anchor``:
    '_mv' or '_lv' for a three-winding transformer, else empty"""
    element = network.base_elements[anchor.ekey]
    if element.code != 'element_transformer3w':
        return ''
    return '_mv' if network.element_nodes(anchor.ekey)[1] == anchor.node else '_lv'


def _neutral_node(network, graph, zone_nodes, board, source):
    """The node from which a TN board gets its neutral voltage, or None if the
    board is not connected to the source.

    A separate neutral carries no earth fault current. Its voltage is therefore
    the same everywhere, and equal to the voltage at the point where it is
    connected to the protective conductor. In TN-C-S this is the load end of the
    last line with a PEN before the board. In TN-S it is the source."""
    import networkx as nx  # lazy: keeps networkx off the backend start path
    if graph is None or board not in graph or source not in graph:
        return None
    try:
        path = nx.shortest_path(graph.subgraph(zone_nodes), board, source)
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return None
    for here, upstream in zip(path, path[1:]):
        # One line with a PEN is enough if several elements are in parallel
        for data in edge_elements(graph, here, upstream):
            element = network.base_elements.get(data.get('key'))
            if element is not None and element.code in constants.LINE_ELEMENT_CODES and element.has_pen():
                return here
    return source
