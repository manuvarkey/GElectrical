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

"""The questions that the return path model answers for a network (ADR 0038).

:class:`ReturnPathModel` answers them:

* the correction of the line to earth fault, for the electrodes and the earth,
* the earth resistance RA of the exposed parts at each node,
* the return path of the second fault in an IT system,
* the earthing system (TN or TT) that the earth connections give,
* the supply grids that are drawn inside a substation.

The functions of this module work out the voltages of an earth fault from the
corrections and the fault currents."""

import functools
import logging
from dataclasses import replace

from networkx.utils import UnionFind

from ...core import constants
from ..earthnetworks import BODY, NEUTRAL
from .sections import BOND, PHASE, ZERO
from .solver import ZoneModel, earth_current, node_earths, soil_currents
from .zones import ZoneSet, analysis_earth_model

log = logging.getLogger(__name__)

# Return path basis recorded per node
BASIS_MODEL = 'Return path model'
BASIS_NO_RETURN = 'No earth return path'  # ADR 0043 decision 6
BASIS_ISOLATED = 'Isolated neutral'        # no earthed source in the zone
BASIS_UNSOLVED = 'Not solved: no earth fault current'  # model could not be solved (ADR 0066 §3)
BASIS_GRID = 'Grid substation earth'       # grid fault place: into the return layer at the grid bus (ADR 0066)

# Answers of ReturnPathModel.worked_out_systems
WORKED_TN = 'TN'
WORKED_TT = 'TT'


class ReturnPathModel:
    """The return path model of one network, for one analysis.

    ``f_hz`` is the grid frequency, ``rho_ohm_m`` the soil resistivity of the
    project (Ohm.m) and ``default_system`` the earthing system that replaces
    *Default* on the sources.

    The earth networks and the zones are built once and shared by all
    questions. The elements are read at that time, so make a new model when an
    element or a setting changes. Nodes are given as gnodes, elements as ekeys."""

    def __init__(self, network, f_hz, rho_ohm_m, default_system='TN-S'):
        self.network = network
        self.f_hz = f_hz
        self.rho_ohm_m = rho_ohm_m
        self.default_system = default_system
        self._zone_sets = {}  # frozenset of nodes -> ZoneSet

    def has_same_inputs(self, other):
        """True if ``other`` is a model of the same network with the same
        settings, so that both give the same answers"""
        return (self.network is other.network and self.f_hz == other.f_hz and self.rho_ohm_m == other.rho_ohm_m
                and self.default_system == other.default_system)

    @functools.cached_property
    def earth_model(self):
        """The :class:`EarthModel` of the elements in service: the earth
        networks and what is connected to them"""
        return analysis_earth_model(self.network, self.default_system)

    def zone_set(self, nodes=None):
        """The :class:`ZoneSet` of ``nodes``, by default of all nodes.

        There is one for each set of nodes. The zones of the nodes with a
        voltage can differ from the zones of all nodes, so the two must not
        share one."""
        key = frozenset(self.network.global_nodes if nodes is None else nodes)
        if key not in self._zone_sets:
            self._zone_sets[key] = ZoneSet(self.network, self.earth_model, key, self.f_hz, self.rho_ohm_m)
        return self._zone_sets[key]

    # Line to earth fault (ADR 0038, 0043)

    def corrections(self, node_vn_kv):
        """Zero-sequence corrections of the line-to-earth fault (ADR 0038, 0043).

        Returns ``{gnode: {'max', 'min', 'basis', 'split', 'earth', 'no_return', ...}}``
        for every node in ``node_vn_kv`` (``{gnode: nominal voltage in kV}``, None
        where the voltage is not known):

        * ``max``, ``min``: dz0 (complex, Ohm) to add to pandapower's
          zero-sequence impedance at the node.
        * ``basis``: :data:`BASIS_MODEL` if the return path model was used,
          :data:`BASIS_NO_RETURN` for a node with no earth return path,
          :data:`BASIS_ISOLATED` for a zone fed only by sources with an
          isolated neutral, :data:`BASIS_UNSOLVED` where the model could not
          be solved (``unsolved``).
        * ``split``: return-layer voltages of the maximum case for a unit fault
          current at the node (see :class:`ZoneSolution`).
        * ``earth``: the electrode (or source RE/RB) of each earthed node.
        * ``no_return``: True if the node has no earth return path or an
          isolated neutral; its earth-fault current is 0.
        * ``unsolved``: True where the return path could not be solved. The
          node gets no earth-fault current, and the basis says why. No
          estimate is put in its place (ADR 0066 section 3).
        * ``transfer``: return-layer voltages of the maximum case at the nodes
          of the zones that share an earth network with this one, for a unit
          fault current at the node (ADR 0045).
        * ``networks``: ``{earth network uid: A}``, the current that each earth
          network leads into the soil in the maximum case, for a unit fault
          current at the node (complex; all for the same fault, ADR 0080).
          Empty where the model was not used. A network of 0 Ohm is left out.
        * ``rise``: ``{earth network uid: V}``, voltage of each earth network that
          is coupled to another one through the soil, with the sign of
          ``transfer`` (complex, for a unit fault current; ADR 0081).
        * ``earth_current``: current into the soil at the node itself where its
          earth network is coupled (complex, A), else None: it is then the
          voltage of ``split`` over the resistance of ``earth``.

        Zones that share an earth network are solved with each other's return
        layer attached (:meth:`ZoneSet.model`, ADR 0047).

        A node without a voltage, or in a zone without a source, gets the
        simple 3*RA correction (RA of :meth:`electrode_resistances`, no
        basis). pandapower gives no fault current at such nodes (no supply),
        so it is not used for a result. A zone that cannot be solved gets
        ``unsolved`` entries.

        The zones hold only the nodes with a voltage, which are the nodes that
        pandapower calculated. The other questions use the zones of all nodes,
        also of those outside the calculation."""
        known_nodes = {g for g, vn in node_vn_kv.items() if vn is not None}
        r_a = self.electrode_resistances()
        results = {g: _simple_correction(r_a.get(g)) for g in node_vn_kv if g not in known_nodes}
        zone_set = self.zone_set(known_nodes)
        for index in range(len(zone_set.zones)):
            results.update(_zone_corrections(zone_set, index, r_a))
        # A fault at a supply grid's own node is the grid fault place: its
        # current enters the return layer at the bus (ADR 0066)
        results.update(self._grid_fault_places(known_nodes))
        return results

    def _grid_fault_places(self, nodes):
        """Corrections of the faults at the nodes of supply grids: the *grid
        fault place* (ADR 0066 section 2a, replacing ADR 0060 decisions 1-3).

        The grid bus stands for the utility substation. The grid's data (Z1,
        Z0) already holds the utility network behind it with its neutral, so
        a fault to the substation frame sends its current into the return
        layer at the bus, through the earth and back to that network. Only the
        return layer is solved (:meth:`ZoneModel.return_layer_fault`): the
        grid's neutral earth RB, the busbar electrodes at the bus, and the
        return conductors that leave the bus with the electrodes they reach.
        The correction is dz0 = 3*Z_RE. Without conductors leaving the bus,
        Z_RE is RB in parallel with the busbar electrodes, as in ADR 0060.

        A node also fed by a transformer or generator stays a normal node
        (owner, option A; backlog C76), and so does a node whose grids all
        have an isolated neutral: there is no earth for the fault to enter.

        ``nodes`` are the nodes with a known voltage. Returns ``{gnode:
        correction}``."""
        network, model = self.network, self.earth_model
        in_service = network.in_service_keys()
        # Step 1: the source windings at each node, and the nodes with a grid
        # whose neutral is earthed (an isolated neutral has no connection)
        feeders, grid_nodes = {}, set()
        for gnode, ekey, _suffix in network.source_windings():
            if ekey not in in_service or gnode not in nodes:
                continue
            element = network.base_elements[ekey]
            feeders.setdefault(gnode, []).append(element.code)
            if element.code == 'element_grid' and any(c.ekey == ekey for c in model.at_node(gnode, NEUTRAL)):
                grid_nodes.add(gnode)

        # Step 2: solve the return layer of the zone from each such node, for
        # the largest and the smallest fault (cold and hot conductors)
        zone_set = self.zone_set(nodes)
        zone_of = {node: index for index, zone in enumerate(zone_set.zones) for node in zone.nodes}
        results = {}
        for gnode in sorted(grid_nodes, key=str):
            if any(code != 'element_grid' for code in feeders[gnode]):
                continue
            zone_max = zone_set.model(zone_of[gnode], 'max')
            solved_max = zone_max.return_layer_fault(gnode)
            solved_min = zone_set.model(zone_of[gnode], 'min').return_layer_fault(gnode)
            if solved_max is None or solved_min is None:
                log.warning('returnpath - grid fault place at node %s not solved', gnode)
                results[gnode] = _unsolved_correction()
                continue
            # Step 3: dz0 = 3*Z_RE, with the earthed nodes for the earth current
            # (the bus itself: RB in parallel with its busbar electrodes)
            electrodes, sources, unbonded = node_earths(zone_max.earth)
            earth = {g: r for g, r in electrodes.items() if r and (g not in sources or g in unbonded)}
            earth.update({g: r for g, r in sources.items() if r and g not in earth})
            earth.setdefault(gnode, sources.get(gnode, 0))
            results[gnode] = _correction(3*solved_max.dz[gnode], 3*solved_min.dz[gnode], BASIS_GRID,
                                         solved_max.voltages[gnode], earth, transfer=solved_max.transfer.get(gnode),
                                         **_network_results(gnode, solved_max.networks[gnode], zone_max.earth,
                                                            grid=True))
        return results

    # Fault onto a return conductor open at the far end (ADR 0066 section 2b)

    def open_end_corrections(self, node_vn_kv, lines):
        """Corrections of the *open-end fault place*: a phase touches, at the
        far end, a return conductor (armour, screen, CPE) that is connected
        at the source end only.

        ``lines`` is ``{ekey: (source end node, far node)}``, ``node_vn_kv`` as
        in :meth:`corrections`. For each line a zone model of its own is made:
        the zone of the line with one more node, the open end of the
        conductor. The line becomes a coupled section from the source end to
        the open end, as if its conductor were connected; the open end has the
        phase of the far node and no other connection. The other faults use
        their own models, so they do not change.

        Returns ``{ekey: {'max', 'min'}}``: the correction to add to
        pandapower's loop (2*Z1 + Z0)/3 at the source end (Ohm). A line whose
        zone cannot be solved is left out: it gets no value."""
        known_nodes = {g for g, vn in node_vn_kv.items() if vn is not None}
        zone_set = self.zone_set(known_nodes)
        zone_of = {node: index for index, zone in enumerate(zone_set.zones) for node in zone.nodes}
        results = {}
        for ekey, (source_end, far) in sorted(lines.items(), key=lambda item: str(item[0])):
            index = zone_of.get(source_end)
            if index is None or zone_of.get(far) != index:
                continue
            zone = zone_set.zones[index]
            element = self.network.base_elements[ekey]
            end = ('open end', ekey)
            entry = {}
            for case in ('max', 'min'):
                # Step 1: the zone's sections with the line from the source end
                # to the open end, as if its conductor were connected there
                sections = list(zone_set.sections(index, case))
                branch = next((i for i, (_u, _w, key) in enumerate(zone.branches) if key == ekey), None)
                if branch is None:
                    break
                section = element.return_path_section(self.f_hz, self.rho_ohm_m, case, connected=True)
                sections[branch] = (source_end, end, section)
                # Step 2: the open end is a node of its own with the phase of the
                # far node; its return layer touches nothing but the conductor
                earth = zone_set.model(index, case).earth
                earth = replace(earth, nodes=earth.nodes | {end})
                model = ZoneModel(list(zone.nodes) + [end], sections, earth, phase_joins=((end, far),))
                entry[case] = model.open_end_correction(end, source_end)
                if entry[case] is None:
                    log.warning('returnpath - open end of line %s not solved', ekey)
                    break
            else:
                results[ekey] = entry
        return results

    # Earth resistance of the exposed parts (ADR 0042)

    def electrode_resistances(self):
        """``{gnode: RA}``: resistance from the exposed parts at each node to
        remote earth (Ohm), or None where they reach no earth.

        RA is the Thevenin impedance (its magnitude) of the return layer seen
        from the node: the return conductors (PE, PEN, armour, screens) with
        their impedance and the earth networks they are connected to (0: ideal
        earth). This is the earth the exposed parts at the node are earthed
        through (IEC 60364-4-41 411.5). A far electrode counts less than a near
        one, because the return conductor to it is in series. One definition
        for the TT touch voltage, the IT faults and the simple 3*RA correction
        (ADR 0042, 0043).

        A source neutral earthed apart from the exposed parts (TT, IT) is not
        part of RA. The conductors are taken at their fault temperature (the
        minimum short-circuit case), which gives the higher RA.

        Every caller gets the same dictionary, so do not change it."""
        return self._electrode_resistances

    @functools.cached_property
    def _electrode_resistances(self):
        zone_set = self.zone_set()
        results = {}
        for index in range(len(zone_set.zones)):
            results.update(zone_set.model(index, 'min').return_impedances())
        return results

    # IT second fault (ADR 0039)

    def it_second_fault(self, node_vn_kv, it_nodes):
        """Return path of the IT second fault (ADR 0039 sections 1 and 3).

        Returns ``{gnode: {'dz0', 'interconnected', 'r_a'}}`` for the LV nodes of
        ``it_nodes`` in zones with a source (``node_vn_kv`` as in
        :meth:`corrections`):

        * ``dz0``: zero-sequence correction of the minimum case, taken with the
          IT sources of the zone solidly earthed (RB 0).
        * ``interconnected``: True if the node's return conductors reach a
          source without passing through earth (exposed parts interconnected).
        * ``r_a``: otherwise the exposed parts are earthed in a group, and this
          is its RA (:meth:`electrode_resistances`; None: no earth).

        The earths are those of the line-to-earth fault (:meth:`ZoneSet.model`):
        an electrode shared by several boards counts once, and the return
        layers attached through shared networks or open switching devices
        count too (ADR 0048)."""
        lv_nodes = {g for g, vn in node_vn_kv.items() if vn is not None and vn <= constants.LV_LIMIT_KV}
        r_a_by_node = self.electrode_resistances()
        zone_set = self.zone_set()
        results = {}
        for index, zone in enumerate(zone_set.zones):
            targets = [g for g in zone.nodes if g in it_nodes and g in lv_nodes]
            if not targets or not zone.sources:
                continue

            # Step 1: solve the zone with its sources solidly earthed
            zone_min = zone_set.model(index, 'min')
            earth = _solidly_earthed(zone_min.earth, zone.sources)
            solved = ZoneModel(zone.nodes, zone_min.sections, earth).solve()
            if solved is None:
                # No result rather than one without the electrodes
                log.warning('returnpath - it_second_fault - zone of nodes %s not solved', sorted(zone.nodes)[:5])
                continue

            # Step 2: group the nodes by metallic return; a group with a source
            # has its exposed parts interconnected, otherwise they are earthed
            # through the group's electrodes
            metallic = metallic_groups(zone.nodes, zone_min.sections)
            source_roots = {metallic[node] for node in zone.sources}
            for g in targets:
                interconnected = metallic[g] in source_roots
                r_a = None if interconnected else r_a_by_node.get(g)
                results[g] = {'dz0': 3*solved.dz[g], 'interconnected': interconnected, 'r_a': r_a}
        return results

    # Earthing system worked out from the connections (ADR 0047 section 4)

    def worked_out_systems(self):
        """``{gnode: 'TN' | 'TT'}``: the earthing system that the earth
        connections give at each node fed by an earthed source neutral.

        * TN: the exposed parts at the node are joined to a source neutral by
          protective conductors (lines and switching devices with a metallic
          return, open devices included, ADR 0048), or are on the same earth
          network as it. Where there is both such a path and a separate
          electrode, the metallic path decides.
        * TT: the exposed parts reach earth only through earth networks that no
          source neutral of the zone is on: through the ground.

        Nodes whose zone has no earthed source neutral (IT, or no source) and
        nodes whose exposed parts reach no earth at all are left out: rules
        E-20 and "No earth fault current here" cover them."""
        model = self.earth_model
        zone_set = self.zone_set()
        results = {}
        for index, zone in enumerate(zone_set.zones):
            # Step 1: the earthed source neutrals of the zone, by network
            neutrals = {('net', c.network) for c in model.connections
                        if c.kind == NEUTRAL and c.ekey in zone.sources.get(c.gnode, ())}
            if not neutrals:
                continue
            # Step 2: the return layer of the zone joined by metallic returns,
            # with each node's exposed parts joined to the networks they are on
            groups = metallic_groups(zone.nodes, zone_set.sections(index, 'max'))
            nodes = set(zone.nodes)
            for c in model.connections:
                if c.kind == BODY and c.gnode in nodes:
                    groups.union(c.gnode, ('net', c.network))
            # An earth link is a conductor too: it joins its networks metallically
            for link in model.links:
                groups.union(('net', link.a), ('net', link.b))
            tn = {groups[key] for key in neutrals if key in groups.parents}
            # Step 3: TN where the node's part holds a source neutral's network,
            # TT where it holds only other networks
            earthed = {}
            for key in list(groups.parents):
                if isinstance(key, tuple):
                    earthed[groups[key]] = True
            for node in zone.nodes:
                root = groups[node]
                if root in tn:
                    results[node] = WORKED_TN
                elif earthed.get(root):
                    results[node] = WORKED_TT
        return results

    # Supply grid drawn inside a substation (ADR 0047 section 10, C20)

    def grids_inside_substations(self):
        """``{transformer ekey: [grid ekey]}``: the transformers whose HV
        terminal reaches the earthed neutral of a supply grid without any
        earth coupling.

        That happens when the grid is drawn at the HV terminal, or joined to it
        only by switching devices and lines without earth return data (PHASE).
        The grid's neutral then counts as earthed inside the substation: an HV
        earth fault there returns to it without crossing the ground, so the
        substation's earth potential rise comes out as 0. A real supply line
        (an overhead line or a cable with screen data) puts the grid's neutral
        earth at its far end, and the fault current shares the ground with it."""
        network, model = self.network, self.earth_model
        in_service = network.in_service_keys()
        zone_set = self.zone_set()
        zone_of = {node: index for index, zone in enumerate(zone_set.zones) for node in zone.nodes}

        # Step 1: the grids with an earthed neutral, by node
        grids = {}
        for c in model.connections:
            element = network.base_elements.get(c.ekey)
            if c.kind == NEUTRAL and element is not None and element.code == 'element_grid':
                grids.setdefault(c.gnode, set()).add(c.ekey)
        if not grids:
            return {}

        # Step 2: per zone, the nodes joined without earth coupling: closed and
        # open switching devices, and lines whose return has no earth coupling
        uncoupled = {}
        for index, zone in enumerate(zone_set.zones):
            if not any(node in grids for node in zone.nodes):
                continue
            groups = UnionFind(zone.nodes)
            for u, w, sec in zone_set.sections(index, 'max'):
                if sec.kind in (PHASE, ZERO, BOND):
                    groups.union(u, w)
            uncoupled[index] = groups

        # Step 3: transformer HV terminals in the same uncoupled part as a grid
        results = {}
        for ekey in sorted(network.base_elements):
            element = network.base_elements[ekey]
            nodes = network.element_nodes(ekey)
            if element.code not in constants.TRAFO_ELEMENT_CODES or ekey not in in_service or not nodes:
                continue
            hv = nodes[0]
            groups = uncoupled.get(zone_of.get(hv))
            if groups is None:
                continue
            found = sorted({grid for node, keys in grids.items() if node in groups.parents
                            and groups[node] == groups[hv] for grid in keys})
            if found:
                results[ekey] = found
        return results


# Corrections of one zone

def _correction(dz_max=0j, dz_min=0j, basis=None, split=None, earth=None, no_return=False, transfer=None,
                unsolved=False, networks=None, rise=None, earth_current=None):
    """One node entry of :meth:`ReturnPathModel.corrections`"""
    return {'max': dz_max, 'min': dz_min, 'basis': basis, 'split': split, 'earth': earth or {},
            'no_return': no_return, 'transfer': transfer or {}, 'unsolved': unsolved,
            'networks': networks or {}, 'rise': rise or {}, 'earth_current': earth_current}


def _network_results(gnode, voltages, earth, grid=False):
    """The entries ``networks``, ``rise`` and ``earth_current`` of a fault at
    ``gnode`` from the ``voltages`` of the earth networks.

    The unit fault current of the solve is drawn from the return layer, so the
    voltage at the fault is negative there; the sign of the currents is turned
    here. At the grid fault place (``grid``) the voltages of the networks have
    the turned sign and those of the attached nodes (``transfer``) do not."""
    currents = {uid: -current for uid, current in soil_currents(voltages, earth).items()}
    coupled = {uid for coupling in earth.couplings for uid in coupling.networks}
    return {'networks': currents, 'earth_current': earth_current(gnode, currents, earth),
            'rise': {uid: -voltages[uid] if grid else voltages[uid] for uid in sorted(coupled)}}


def _simple_correction(r_a):
    """3*RA (RA of :meth:`ReturnPathModel.electrode_resistances`, None: no
    earth): used for nodes the return path model does not cover (no voltage,
    no source in the zone). pandapower gives no fault current there."""
    r_a = r_a or 0
    return _correction(complex(3*r_a, 0), complex(3*r_a, 0))


def _unsolved_correction():
    """Entry of a node whose return path could not be solved: no
    earth-fault current, and the basis says why. A made-up estimate in its
    place could pass a check that the network fails (ADR 0066 section 3)."""
    return _correction(basis=BASIS_UNSOLVED, unsolved=True)


def _no_return_correction(basis=BASIS_NO_RETURN):
    """Entry of a node with no earth return path, or in a zone fed only by
    sources with an isolated neutral: no earth-fault current"""
    return _correction(basis=basis, no_return=True)


def _zone_corrections(zone_set, index, r_a):
    """:meth:`ReturnPathModel.corrections` entries of the nodes of one zone:
    zone ``index`` of the :class:`ZoneSet`. ``r_a`` is ``{gnode: RA}`` (Ohm)
    for the nodes where the zone cannot be solved."""
    zone = zone_set.zones[index]
    # Step 1: without a source there is nothing to solve against (an island
    # keeps pandapower's result)
    if not zone.sources:
        return {g: _simple_correction(r_a.get(g)) for g in zone.nodes}

    # Step 2: the earthed source nodes with their earth resistance, and the
    # electrodes elsewhere. Without an earthed source (isolated neutrals
    # only) a fault has no return path: the first fault of an IT system,
    # whose small capacitive current is not modelled here.
    zone_max = zone_set.model(index, 'max')
    earth_max = zone_max.earth
    electrodes, sources, unbonded = node_earths(earth_max)
    if not sources:
        return {g: _no_return_correction(BASIS_ISOLATED) for g in zone.nodes}
    zone_electrodes = {g: r for g, r in electrodes.items() if g not in sources or g in unbonded}

    # Step 3: nodes whose return part reaches no earth network, in the
    # zone or through the attached return layers (an unbonded neutral earth
    # is reached only through the earth)
    no_return = zone_max.no_return_nodes()
    results = {g: _no_return_correction() for g in no_return}

    # Step 4: no electrode in the zone and ideal sources: the metallic return
    # alone, no correction. Electrodes of zones attached through a shared
    # network meet this zone at its own (ideal) earth and change nothing;
    # those beyond an open switching device do (ADR 0048).
    # This shortcut is kept on purpose (ADR 0066 section 4). pandapower's
    # loop is then the metallic loop, which is what such a zone has. A full
    # solve would add the small earth coupling of parallel return routes
    # (backlog C77), and so move results of these zones.
    beyond_open_device = zone.bonds and any(node in earth_max.attached for node, _uid in earth_max.body)
    if not zone_electrodes and not any(sources.values()) and not beyond_open_device:
        results.update({g: _correction() for g in zone.nodes if g not in no_return})
        return results

    # Step 5: solve the maximum case (with the earth current split) and the
    # minimum case, with the return layers of the zones that share an earth
    # network or an open switching device attached
    solved_max = zone_max.solve()
    solved_min = zone_set.model(index, 'min').solve()
    if solved_max is None or solved_min is None:
        log.warning('returnpath - corrections - zone of nodes %s not solved', sorted(zone.nodes)[:5])
        results.update({g: _unsolved_correction() for g in zone.nodes if g not in no_return})
        return results

    # Step 6: the nodes earthed through a resistance, for the earth current
    earth = {g: r for g, r in zone_electrodes.items() if r}
    earth.update({node: r for node, r in sources.items() if r and node not in earth})
    results.update({g: _correction(3*solved_max.dz[g], 3*solved_min.dz[g], BASIS_MODEL, solved_max.voltages[g],
                                   earth, transfer=solved_max.transfer.get(g),
                                   **_network_results(g, solved_max.networks[g], earth_max))
                    for g in zone.nodes if g not in no_return})
    return results


# IT second fault and earthing system

def metallic_groups(nodes, branches):
    """Union-find of the nodes joined by a metallic return (every section
    except EARTH)"""
    groups = UnionFind(nodes)
    for u, w, sec in branches:
        if sec.metallic:
            groups.union(u, w)
    return groups


def _solidly_earthed(earth, source_nodes):
    """``earth`` with each source node solidly earthed and bonded: an ideal
    network on its neutral and its exposed parts, in place of its own
    neutral earth. The second fault of an IT system closes through the
    protective conductors, as a first fault would in TN (ADR 0039)."""
    networks = dict(earth.networks)
    neutral = [(node, uid) for node, uid in earth.neutral if node not in source_nodes]
    body = list(earth.body)
    for node in sorted(source_nodes, key=str):
        uid = f'IT:{node}'
        networks[uid] = 0
        neutral.append((node, uid))
        body.append((node, uid))
    return replace(earth, networks=networks, neutral=tuple(neutral), body=tuple(body))


# Voltages of an earth fault, from the corrections and the fault currents

def network_rises(corrections, fault_ka):
    """``{earth network uid: {fault gnode: V}}``: the voltage of each earth
    network that is coupled to another one through the soil, for a line-to-earth
    fault at each node (complex, with the sign of
    :func:`transferred_phasors`; ADR 0081)"""
    return _by_place(corrections, fault_ka, 'rise')


def transferred_phasors(corrections, fault_ka):
    """The voltages of :func:`transferred_voltages` for each fault as phasors:
    ``{gnode: {fault gnode: V}}``"""
    return _by_place(corrections, fault_ka, 'transfer')


def _by_place(corrections, fault_ka, key):
    results = {}
    for fault, entry in corrections.items():
        i_ka = fault_ka.get(fault)
        if entry.get(key) and i_ka and not entry.get('no_return'):
            for place, voltage in entry[key].items():
                results.setdefault(place, {})[fault] = voltage*i_ka*1000
    return results


def transferred_voltages(corrections, fault_ka, per_fault=False):
    """``{gnode: V}``: the highest return-layer voltage (V) that an earth
    fault in a zone passes on to the nodes of the zones joined to it by a
    shared substation earth (ADR 0045). ``fault_ka`` maps a gnode to its
    maximum L-G fault current (kA).

    With ``per_fault`` the result is ``{gnode: {fault gnode: V}}``, one
    value for each fault, so that a check can pair each voltage with the
    time its own fault lasts (ADR 0046)."""
    results = {}
    for fault, entry in corrections.items():
        i_ka = fault_ka.get(fault)
        if not entry.get('transfer') or not i_ka or entry.get('no_return'):
            continue
        for node, voltage in entry['transfer'].items():
            value = abs(voltage)*i_ka*1000
            if per_fault:
                results.setdefault(node, {})[fault] = value
            else:
                results[node] = max(results.get(node, 0.0), value)
    return results


def earth_potentials(corrections, fault_ka):
    """Earth current and earth potential rise (ADR 0038 sections 3 and 5).

    ``corrections`` is the result of :meth:`ReturnPathModel.corrections` and
    ``fault_ka`` maps a gnode to its maximum L-G fault current (kA). Returns
    ``{earthed gnode: {'epr_v', 'i_e_ka', 'epr_received_v'}}``: the EPR and
    earth current for a fault at the node, and the highest EPR the node sees
    from faults at other nodes (None where no other fault was computed)."""
    results = {}
    for fault, entry in corrections.items():
        split = entry.get('split')
        i_ka = fault_ka.get(fault)
        if not split or not i_ka or entry.get('no_return'):
            continue
        for node, voltage in split.items():
            epr = abs(voltage)*i_ka*1000
            result = results.setdefault(node, {'epr_v': None, 'i_e_ka': None, 'epr_received_v': None})
            if node == fault:
                result['epr_v'] = epr
                r_earth = entry['earth'][node]
                # An ideal earth (0 Ohm, a grid's neutral earth) takes all of
                # the fault current at its own node (ADR 0060)
                result['i_e_ka'] = abs(voltage)/r_earth*i_ka if r_earth else i_ka
                # The current of networks coupled through the soil is not U/R (ADR 0081)
                if r_earth and entry.get('earth_current') is not None:
                    result['i_e_ka'] = abs(entry['earth_current'])*i_ka
            else:
                result['epr_received_v'] = max(result['epr_received_v'] or 0.0, epr)
    return results


def network_currents(corrections, fault_ka):
    """``{fault gnode: {earth network uid: A}}``: the current that each earth
    network leads into the soil for a line-to-earth fault at each node. The
    currents of one fault are phasors against its fault current, positive
    from the network into the soil; currents of different faults must not be
    combined."""
    results = {}
    for fault, entry in corrections.items():
        i_ka = fault_ka.get(fault)
        if entry.get('networks') and i_ka and not entry.get('no_return'):
            results[fault] = {uid: value*i_ka*1000 for uid, value in entry['networks'].items()}
    return results


def highest_epr(result):
    """The highest earth potential rise (V) in an entry of
    :func:`earth_potentials`: for a fault at the node or at another one"""
    return max(result['epr_v'] or 0.0, result['epr_received_v'] or 0.0)
