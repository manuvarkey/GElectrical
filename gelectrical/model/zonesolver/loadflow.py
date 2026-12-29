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

"""Load flow of a zone with all its conductors (ADR 0086 D4).

* :class:`ZoneLoadFlow` solves one :class:`ZoneModel` for given source voltages and
  loads. Its equations are prepared once, as they are the same for each hour of a
  time series and for each pass between pandapower and the zone solver.
* :class:`LoadFlowZones` says for which zones pandapower's own result holds, and
  makes a :class:`GroupLoadFlow` for each group of zones whose N and PE are
  connected. In the zones that pandapower solves, only N and PE are worked out, from
  the phase currents that pandapower gives."""

import warnings

import networkx as nx
import numpy as np
from scipy.linalg import lu_factor, lu_solve

from ...core.equipment import CONDUCTORS, COUPLED, NO_NEUTRAL, OWN_NEUTRAL, PE, PEN_NEUTRAL, PHASE, PHASES, N
from .solver import ZoneState, active_phases, phase_matrix, source_matrix, source_voltages

TOLERANCE_V = 1e-7
MAX_PASSES = 500


class ZoneLoadFlow:
    """The load flow equations of ``model`` (:class:`ZoneModel`) with loads at the
    places of ``loads`` (:class:`Load`). Every source needs its :class:`SourceData`.

    A load of constant power is a current that follows the voltage from pass to
    pass: I = conj(S/U). This settles as long as the voltage drop of a load is less
    than about half of the voltage, which is as far as such a load has a solution.

    Two kinds of load are an impedance in the equations: those of constant
    impedance, and those that join a part without earth to the rest, such as a load
    behind an interrupted neutral. Nothing else sets the voltage of that part. A
    current makes up the difference to the power of the load."""

    def __init__(self, model, loads=()):
        if any(source is None for sources in model.sources.values() for source in sources):
            raise ValueError('A load flow needs the voltage and impedances of each source')
        self.model = model
        points = model.points
        self.ends = [(points[(load.a, load.node)], points[(load.b, load.node)]) for load in loads]

        # Step 1: the loads that are an impedance in the equations
        islands = model._islands()
        earthed = model._earthed_islands(islands)
        self.y_loads = np.zeros(len(loads), dtype=complex)
        self.joining = []  # for each load: True if it joins a part without earth
        for k, (load, (a, b)) in enumerate(zip(loads, self.ends)):
            joins = islands[a] != islands[b] and not earthed.issuperset((islands[a], islands[b]))
            self.joining.append(joins)
            if joins or not load.constant_power:
                self.y_loads[k] = np.conj(load.s_va)/load.u_v**2
        in_equations = [load for load, y in zip(loads, self.y_loads) if y]

        # Step 2: the equations, with the impedance loads and the capacitance of the
        # lines. ``factors`` is None where they cannot be solved
        self.islands = model._islands(in_equations)
        ground = model.ground | model._floating_ties(self.islands)
        self.equations = model._equations([rep for rep in model._all_points(model.conductors) if rep not in ground],
                                          model.conductors)
        self.factors = None
        if self.equations is None:
            return
        for (a, b), y in zip(self.ends, self.y_loads):
            if y:
                self.equations.add_branch(a, b, 1/y)
        self._add_line_capacitances()
        # A point without any branch is tied to 0 V. It is the neutral of a node that
        # no neutral conductor reaches
        y = self.equations.y
        empty = ~np.abs(y).any(axis=1)
        y[empty, empty] = 1
        self.factors = _factors(y) if len(y) else ()

        # Step 3: the rows of the two ends of each load. The last row is earth
        index = self.equations.index
        self._rows = np.array([[index.get(rep, len(index)) for rep in ends] for ends in self.ends],
                              dtype=int).reshape(-1, 2)

    def _add_line_capacitances(self):
        """Half of the capacitance of a line at each end, as pandapower has it. The
        zero sequence part is between the phases and the neutral, or the protective
        conductor of a line without a neutral. A line with neither has the part
        between the phases only."""
        points = self.model.points
        phases = active_phases(self.model.conductors)
        for u, w, sec, active in self.model.links:
            if not (sec.y_1 or sec.y_0) or not phases or phases[0] not in active:
                continue
            other = N if sec.neutral == OWN_NEUTRAL else PE if sec.kind in (COUPLED, PHASE) else None
            y = phase_matrix(np.array([[sec.y_1/2]]), np.array([[sec.y_0/2 if other else 0]]), phases)
            for node in (u, w):
                self.equations.add_admittances([points[(other or N, node)]]*len(phases),
                                               [points[(c, node)] for c in phases], y)

    def solve(self, loads, emfs=None, currents=(), drives=None, start=None):
        """:class:`ZoneState`, or None if it does not converge.

        ``loads`` are at the places given before, with powers that can differ.
        ``emfs``: ``{(node, index of the source): voltages of L1, L2 and L3 (V)}``
        behind the impedance of the source, by default from its :class:`SourceData`.
        ``currents``: ``[(conductor, node, A)]`` that come in from outside.
        ``drives``: ``{index of a section: sum of the phase currents (A)}`` of the
        lines at nodes whose phases are not solved. ``start``: a state of these
        equations to begin with."""
        if self.factors is None:
            return None
        model, equations = self.model, self.equations
        drives = drives or {}
        if emfs is None:
            emfs = {(node, k): source_voltages(source) for node, sources in model.sources.items()
                    for k, source in enumerate(sources)}

        # Step 1: the currents that do not depend on the voltages: Y*E of the
        # sources and of the voltages induced in N and PE, and those from outside
        fixed = np.zeros(len(equations.index) + 1, dtype=complex)

        def add(key, current):
            fixed[equations.index.get(model.points[key], -1)] += current

        phases = active_phases(model.conductors)
        for (node, k), emf in emfs.items():
            into = np.linalg.solve(source_matrix(model.sources[node][k], phases), emf[[PHASES.index(c) for c in phases]])
            for c, current in zip(phases, into):
                add((c, node), current)
                add((N, node), -current)
        for conductor, node, current in currents:
            add((conductor, node), current)
        for index, phase_current in drives.items():
            u, w, sec, active = model.links[index]
            if active:
                for c, current in zip(active, np.linalg.solve(sec.matrix(active), model.induced(index, phase_current))):
                    add((c, u), current)
                    add((c, w), -current)

        # Step 2: repeat until no voltage changes any more
        if not self.factors:
            return ZoneState(model, equations, np.zeros((0, 1), dtype=complex), 0, emfs, drives)
        size = len(equations.index)
        s = np.array([load.s_va for load in loads], dtype=complex)
        x = start.x[:, 0] if start is not None else lu_solve(self.factors, fixed[:size])
        for _ in range(MAX_PASSES):
            u = np.append(x, 0)[self._rows]
            u = u[:, 0] - u[:, 1]
            if np.any((u == 0) & (s != 0)):
                return None
            i = self._load_currents(loads, s, u) - self.y_loads*u
            total = fixed.copy()
            np.add.at(total, self._rows[:, 0], -i)
            np.add.at(total, self._rows[:, 1], i)
            before, x = x, lu_solve(self.factors, total[:size])
            if not np.all(np.isfinite(x)):
                return None
            if np.abs(x - before).max() <= TOLERANCE_V:
                return ZoneState(model, equations, x[:, None], 0, emfs, drives)
        return None

    def _load_currents(self, loads, s, u):
        """Current (A) of each load at its voltage ``u`` (V), ``s`` its power (VA) at the rated
        voltage: conj(S/U) for constant power, U*conj(S)/Un^2 for constant impedance"""
        constant = np.array([load.constant_power for load in loads], dtype=bool)
        rated = np.array([load.u_v for load in loads], dtype=float)
        with np.errstate(divide='ignore', invalid='ignore'):
            return np.where(constant, np.where(s != 0, np.conj(s/u), 0), np.conj(s)/rated**2*u)


def _factors(y):
    """The factors of the matrix ``y``, None if its equations have no solution"""
    if not np.all(np.isfinite(y)):
        return None
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')  # a singular matrix is dealt with below
        factors = lu_factor(y)
    pivots = np.abs(np.diag(factors[0]))
    return factors if pivots.min() > 1e-14*pivots.max() else None


class LoadFlowZones:
    """What the zone solver adds to an unbalanced load flow of pandapower.

    ``zone_set`` are the zones of the network, ``loads`` all its loads (:class:`Load`)
    and ``supplied`` the nodes with a voltage. ``source_data`` is ``{node: {ekey:
    SourceData}}`` with the impedance of each source winding.

    pandapower has one return path for the current that the phases do not balance. So
    its model does not hold in a zone, and the zone is solved here, if

    * a neutral is joined to the PE or to earth at two or more places, or
    * a load needs a neutral that does not reach it from the source.

    A zone above 1 kV stays with pandapower."""

    def __init__(self, zone_set, loads, supplied, source_data):
        zones = zone_set.zones
        # Step 1: the LV zones with a supply, and those that pandapower cannot solve
        low = [i for i, zone in enumerate(zones) if zone_set.has_neutral[i] and zone.sources and set(zone.nodes) <= supplied]
        self.neutral_nodes = {node for i in low for node in zone_set.neutral_nodes(i)}
        # A load counts here with a power of 0 too, as it can have one in another hour
        without = {load.node for load in loads if load.b == N} - self.neutral_nodes
        solved = {i for i in low if without & set(zones[i].nodes) or zone_set.neutral_shares_current(i)}

        # Step 2: one load flow for each group of zones with connected N and PE
        members = {}
        for i in low:
            members.setdefault(tuple(sorted(zone_set.groups[i])), []).append(i)
        self.groups = [GroupLoadFlow(zone_set.merged(indices), [zones[i] for i in indices if i in solved],
                                     loads, source_data, self.neutral_nodes) for indices in members.values()]

    @property
    def solved(self):
        """The groups with zones that pandapower's model does not cover"""
        return [group for group in self.groups if group.solved_nodes]


class GroupLoadFlow:
    """The load flow of the zones of one group, the first zone of ``zone_set``.
    ``solved`` are those of its zones that are solved with their phases. ``conductors``
    are those of the zones, by default all: the circuit behind a single-phase
    transformer has L1, N and PE only."""

    def __init__(self, zone_set, solved, loads, source_data, neutral_nodes, conductors=CONDUCTORS):
        self.phases = active_phases(conductors)
        self.zone = zone_set.zones[0]
        self.nodes = set(self.zone.nodes)
        self.solved_nodes = {node for zone in solved for node in zone.nodes}
        self.neutral_nodes = neutral_nodes & self.nodes

        # Step 1: the lines. ``branches`` and ``sections`` list the same lines and devices in
        # the same order. A device has no conductor with an impedance
        self.sections = zone_set.sections(0, 'load')
        self.lines = {ekey: index for index, (_u, _w, ekey) in enumerate(self.zone.branches)
                      if self.sections[index][2].conductors}
        self.lines_with_neutral = [ekey for ekey, index in self.lines.items() if self.sections[index][2].neutral != NO_NEUTRAL]
        self.lines_without_data = zone_set.lines_without_data(0)

        # Step 2: the sources: {node: [ekey]}, and their data in the same order for the models
        self.sources = {node: list(source_data[node]) for zone in solved for node in zone.sources}
        sources = {node: [source_data[node][ekey] for ekey in ekeys] for node, ekeys in self.sources.items()}
        self.models = zone_set.load_flow_models(0, sources, self.nodes - self.solved_nodes)
        if len(self.phases) < len(PHASES):
            self.models = [model.changed(conductors=conductors) for model in self.models]

        # Step 3: the equations of each model. There are two where a line lacks data
        loads = self.own(loads)
        self.solvers = [ZoneLoadFlow(model, loads) for model in self.models]
        self._states = [None]*len(self.models)
        self.nearest_neutral = self._nearest_neutrals()

    def _nearest_neutrals(self):
        """``{node: node}``: the nearest node that the neutral reaches, along the phases. It is
        the node itself where the neutral reaches it."""
        phases = nx.Graph()
        phases.add_nodes_from(self.nodes)
        for u, w, section in self.sections:
            if PHASES[0] in section.conductors + section.joined:
                length = abs(section.z_1)
                if not phases.has_edge(u, w) or length < phases[u][w]['weight']:
                    phases.add_edge(u, w, weight=length)
        if not self.neutral_nodes:
            return {}
        return {node: path[0] for node, path in nx.multi_source_dijkstra_path(phases, self.neutral_nodes).items()}

    def own(self, loads):
        """Those of ``loads`` in the zones that are solved here"""
        return [load for load in loads if load.node in self.solved_nodes]

    def solve(self, loads, emfs, currents, line_currents):
        """True if the group is solved for these values:

        * ``loads``: the loads of the network
        * ``emfs``: ``{(node, ekey): voltages (V) of L1, L2 and L3}`` behind the
          impedance of each source
        * ``currents``: ``{node: currents (A) of L1, L2 and L3}`` that transformers
          take from a zone that is solved here
        * ``line_currents``: ``{ekey: (A)}``, the sum of the phase currents of the lines
          in the other zones, from the first to the second terminal."""
        emfs = {(node, self.sources[node].index(ekey)): emf for (node, ekey), emf in emfs.items() if node in self.sources}
        inputs = []
        for node, taken in currents.items():
            if node in self.solved_nodes:
                inputs += [(c, node, -current) for c, current in zip(PHASES, taken)]
                inputs.append((N, node, sum(taken)))
        # The loads at the far end of a line draw its current, and give it to the
        # neutral there. At the near end the star point or the next line takes it
        drives = {}
        for ekey, current in line_currents.items():
            if ekey in self.lines:
                u, w, _ekey = self.zone.branches[self.lines[ekey]]
                if u not in self.solved_nodes:
                    drives[self.lines[ekey]] = current
                    inputs += [(N, w, current), (N, u, -current)]
        loads = self.own(loads)
        self._states = [solver.solve(loads, emfs, inputs, drives, start) for solver, start in zip(self.solvers, self._states)]
        return None not in self._states

    def nodes_with_open_neutral(self, loads):
        """The nodes with a load from phase to neutral that has no way back to the source.
        Such loads share a star point without earth. With constant power their
        voltages are not defined: of three equal loads any small difference moves the star
        point far, and of two the larger load would get the higher voltage."""
        nodes = set()
        for solver in self.solvers:
            nodes |= {load.node for load, joins in zip(self.own(loads), solver.joining)
                      if joins and load.b == N and load.s_va}
        return nodes

    def source(self, node, ekey):
        """:class:`SourceData` of a source"""
        return self.models[0].sources[node][self.sources[node].index(ekey)]

    @property
    def state(self):
        """:class:`ZoneState` of the last solution"""
        return self._states[0]

    def _agreed(self, value, tolerance=1e-3):
        """``value(state)`` if the data that a line lacks makes no difference to it,
        otherwise None"""
        first, *others = [value(state) for state in self._states]
        if any(abs(first - other) > tolerance + 1e-4*abs(first) for other in others):
            return None
        return first

    def reference(self, node):
        """The point that the voltage of the phases at a node counts from: the N of the
        node, or of the nearest node with a neutral where none reaches it. pandapower
        does the same: no zero sequence current flows on from there, so the zero
        sequence voltage stays as it is. Without any neutral it is the N of a source."""
        return (N, self.nearest_neutral.get(node, next(iter(self.sources))))

    def phase_voltages(self, node):
        """Voltages (V) of the phases at a node to its N"""
        neutral = self.state.voltage(*self.reference(node))
        return np.array([self.state.voltage(c, node) - neutral for c in self.phases])

    def source_currents(self, node, ekey):
        """Currents (A) of the phases from a source into the zone"""
        currents = self.state.source_currents(node, self.sources[node].index(ekey))
        return np.array([currents[c] for c in self.phases])

    def line_flow(self, index):
        """``(currents into the first end, currents out of the second, losses in W)``
        of the phases of a line. The losses are those of all its conductors."""
        u, w, section = self.sections[index]
        state = self.state
        currents = state.line_currents(index)
        losses = sum(((state.voltage(c, u) - state.voltage(c, w))*current.conjugate()).real for c, current in currents.items())
        inner = np.array([currents[c] for c in self.phases])
        ends = []
        for node in (u, w):
            y = phase_matrix(np.array([[section.y_1/2]]), np.array([[section.y_0/2]]), self.phases)
            ends.append(y @ self.phase_voltages(node))
        losses += sum((self.phase_voltages(node) @ np.conj(charge)).real for node, charge in zip((u, w), ends))
        return inner + ends[0], inner - ends[1], losses

    def phases_agree(self):
        """False if the voltages of the phases depend on data that a line lacks"""
        return all(self._agreed(lambda state: state.voltage(c, node) - state.voltage(*self.reference(node))) is not None
                   for node in self.solved_nodes for c in self.phases)

    def protective_voltages(self):
        """``{node: (U N-PE, U PE)}`` in V, each None where there is no such voltage: no
        neutral reaches the node, or nothing joins the conductor to earth. None also
        where it depends on data that is missing."""
        model = self.models[0]
        points, parts, earthed = model.points, model.parts, model.earthed
        result = {}
        for node in self.zone.nodes:
            pe, n = parts[points[(PE, node)]], None
            if node in self.neutral_nodes:
                n = parts[points[(N, node)]]
            u_n_pe = u_pe = None
            if pe in earthed:
                u_pe = self._agreed(lambda state: abs(state.voltage(PE, node)))
            if n is not None and (n == pe or {n, pe} <= earthed):
                u_n_pe = self._agreed(lambda state: abs(state.voltage(N, node) - state.voltage(PE, node)))
            result[node] = (u_n_pe, u_pe)
        return result

    def return_currents(self):
        """``{ekey: {N or PE: A}}`` of the conductors that each line has. The value is None
        where it depends on data that is missing. A PEN has its current as N."""
        result = {}
        for ekey, index in self.lines.items():
            section = self.sections[index][2]
            pen = section.neutral == PEN_NEUTRAL
            found = {}
            for c in self.models[0].links[index][3]:
                if c not in PHASES:
                    found[N if pen else c] = self._agreed(lambda state: abs(state.line_currents(index)[c]))
            result[ekey] = found
        return result
