#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# circuitphases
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

"""Phases of the circuits (ADR 0086, D5).

The user sets *Circuit phases* once, at the first device or cable of a circuit.
Everything behind it inherits them. :class:`CircuitPhases` works out the phases
of every node, device, line and load from the topology, and finds what does not
fit. The load flow, the results and the rules all read the phases here.

The phases are written as in the fields: ``ABC``, one letter for a circuit of
phase and neutral, two letters (``A-B``) for a circuit between two phases. ``Two
wires`` is the circuit behind a single-phase transformer, which belongs to no phase
of the network above."""

from typing import NamedTuple

from ..core import constants
from ..core.expressions import ExpressionError
from .ruleinfo import MissingData

ABC = constants.PHASES_ABC
INHERIT = constants.CIRCUIT_PHASES_INHERIT
AS_CIRCUIT = constants.PHASE_AS_CIRCUIT
TWO_WIRE = constants.PHASES_TWO_WIRE

NOT_CLEAR = 'phases of the circuit, as circuits with different phases are connected together'


def fits(phases, circuit):
    """True if something for ``phases`` can be connected to a circuit with the
    phases ``circuit``. A three phase circuit has all of them. A circuit with one
    or two phases takes only the same ones: a circuit between A and B has no
    neutral, so a load from A to neutral does not fit it."""
    return circuit == ABC or phases == circuit


def letters(phases):
    """``'A-B'`` gives ``'ab'``: the phase conductors, as in the names of results. The
    pole of a two-wire circuit that is not the neutral takes the place of phase A"""
    if phases == TWO_WIRE:
        return 'a'
    return phases.replace('-', '').lower()


def to_neutral(phases):
    """True for a circuit of one phase and neutral, or of two wires. In both a fault to
    earth or to the neutral has the voltage between the two conductors"""
    return phases is not None and '-' not in phases and phases != ABC


def is_reduced(phases):
    """True for a circuit with one or two phases, or two wires"""
    return phases is not None and phases != ABC


class _Link(NamedTuple):
    """A closed device or line with phases of its own between two sections"""
    ekey: tuple
    a: int
    b: int
    phases: str


class CircuitPhases:
    """The phases of the circuits of ``network`` (:class:`NetworkModel`).

    A *section* is a group of nodes joined by closed devices and lines that
    inherit their phases, so all its nodes have the same phases. Devices and
    lines with *Circuit phases* join one section to the next.

    * ``misfits``: devices, lines and transformers that do not fit the circuit
      above them.
    * ``joined``: devices and lines that connect circuits with different phases.
    * ``open_loads``: single phase loads, motors and generators whose phase is
      open: *As circuit* on a three phase circuit.
    * ``load_misfits``: loads, motors and generators for other phases than those
      of their circuit."""

    def __init__(self, network):
        self.network = network
        self.misfits = set()
        self.joined = set()
        self._parent = {}     # union-find over the nodes
        self._phases = {}     # {section: phases, None if not clear}, sections with supply only
        self._links = []
        self._make_sections()
        self._pass_on_phases()
        self._check_transformers()
        self.open_loads, self.load_misfits = set(), set()
        self._check_loads()

    # Building

    def _section(self, gnode):
        """The section of a node"""
        self._parent.setdefault(gnode, gnode)
        while self._parent[gnode] != gnode:
            self._parent[gnode] = self._parent[self._parent[gnode]]
            gnode = self._parent[gnode]
        return gnode

    def _own_phases(self, ekey):
        """*Circuit phases* of a device or line, None if it inherits them"""
        phases = self.network.base_elements[ekey].fields.get('circuit_phases', {}).get('value', INHERIT)
        return None if phases == INHERIT else phases

    def _make_sections(self):
        """Join the nodes to sections, and collect the devices and lines between them"""
        links = []
        for ekey in self.network.base_elements:
            for a, b, closed in self.network.element_links(ekey):
                # Only closed devices pass the phases on. Of a changeover
                # switch this is the selected way
                if not closed:
                    continue
                phases = self._own_phases(ekey)
                if phases is None:
                    self._parent[self._section(a)] = self._section(b)
                else:
                    links.append((ekey, a, b, phases))
        # Only now are the sections complete
        self._links = [_Link(ekey, self._section(a), self._section(b), phases) for ekey, a, b, phases in links]

    def _pass_on_phases(self):
        """Give each section its phases, from the sources outwards"""
        # Step 1: the sections with supply. Those at a source are three phase, those behind
        # a single-phase transformer have two wires
        level, two_wire = self._supplied_sections()
        self._phases = {section: TWO_WIRE if section in two_wire else ABC for section, depth in level.items() if depth == 0}

        # Step 2: outwards, each section takes the phases of the devices that
        # feed it. If these differ, two circuits are connected together there,
        # and the phases behind them are not clear
        for depth in range(1, max(level.values(), default=0) + 1):
            feeds = {}
            for link in self._links:
                ends = sorted((link.a, link.b), key=lambda section: level.get(section, -1))
                if link.a in level and level[ends[0]] == depth - 1 and level[ends[1]] == depth:
                    feeds.setdefault(ends[1], []).append((link, ends[0]))
            for section, found in feeds.items():
                # A two-wire circuit has no other phases to choose, whatever a device in it says
                phases = {TWO_WIRE if self._phases[above] == TWO_WIRE else link.phases for link, above in found}
                self._phases[section] = phases.pop() if len(phases) == 1 else None
                if self._phases[section] is None:
                    self.joined |= {link.ekey for link, _above in found}
                self.misfits |= {link.ekey for link, above in found
                                 if self._phases[above] is not None and not fits(link.phases, self._phases[above])}

        # Step 3: devices and lines that close a loop. Both sides have supply
        # already, so all three must have the same phases
        for link in self._links:
            if link.a in level and level[link.a] == level[link.b]:
                if self._phases[link.a] == self._phases[link.b] == TWO_WIRE:
                    self.misfits.add(link.ekey)
                elif not self._phases[link.a] == self._phases[link.b] == link.phases:
                    self.joined.add(link.ekey)

    def _supplied_sections(self):
        """``(level, two_wire)`` of the sections with supply. ``level`` is ``{section: number}``:
        how many devices with phases of their own lie between the section and its supply, which
        is a source or a transformer winding. ``two_wire`` holds the sections directly behind
        single-phase transformers."""
        network = self.network
        # Step 1: the sources and transformers. The windings of a transformer are three phase
        # circuits of their own
        sources = {self._section(network.element_nodes(ekey)[0]) for ekey, element in network.base_elements.items()
                   if element.code in ('element_grid', 'element_generator') and network.element_nodes(ekey)
                   and network.element_in_service(ekey)}
        transformers = [{self._section(gnode) for gnode in network.element_nodes(ekey)}
                        for ekey, element in network.base_elements.items()
                        if element.code in constants.TRAFO_ELEMENT_CODES and element.code != constants.TRAFO_1PH_CODE]
        # Primary and secondary of the single-phase transformers. Only the primary
        # passes its supply on, and the circuit behind has two wires
        single = [tuple(self._section(gnode) for gnode in network.element_nodes(ekey))
                  for ekey, element in network.base_elements.items()
                  if element.code == constants.TRAFO_1PH_CODE and len(network.element_nodes(ekey)) == 2]
        neighbours = {}
        for link in self._links:
            neighbours.setdefault(link.a, set()).add(link.b)
            neighbours.setdefault(link.b, set()).add(link.a)

        # Step 2: start at the sources and go on behind the transformers that get a supply
        # from them, until no section is added any more
        level, two_wire = {}, set()
        starts = sources
        while starts:
            # The sections that the starts supply without a transformer, one device further
            # in each pass
            front, depth = starts, 0
            while front:
                level.update(dict.fromkeys(front, depth))
                front = {other for section in front for other in neighbours.get(section, ()) if other not in level}
                depth += 1
            # One winding with supply gives it to the others of the transformer
            starts = {section for windings in transformers if any(section in level for section in windings)
                      for section in windings if section not in level}
            if not starts:
                # Only when the three phase network has all its supply: a circuit that has
                # another one too is not a two-wire circuit
                starts = {secondary for primary, secondary in single if primary in level and secondary not in level}
                two_wire |= starts
        return level, two_wire

    def _check_transformers(self):
        """These transformers are three phase, so their supply has to be. A single-phase
        transformer is checked like a load"""
        for ekey, element in self.network.base_elements.items():
            if element.code in constants.TRAFO_ELEMENT_CODES and element.code != constants.TRAFO_1PH_CODE:
                if any(is_reduced(self.of_node(gnode)) for gnode in self.network.element_nodes(ekey)):
                    self.misfits.add(ekey)

    def _check_loads(self):
        """Find the loads, motors and generators in service whose phases do not fit their
        circuit, and those whose phase is open"""
        for ekey, element in self.network.base_elements.items():
            if element.code not in constants.CIRCUIT_LOAD_CODES or element.fields.get('in_service', {}).get('value') is False:
                continue
            circuit = self.of_circuit(ekey)
            if circuit is None:
                continue
            phase = element.fields['phase']['value'] if self.is_single_phase(ekey) else ABC
            if phase == AS_CIRCUIT:
                if circuit == ABC:
                    self.open_loads.add(ekey)
            elif not fits(phase, circuit):
                self.load_misfits.add(ekey)

    # Answers

    def has_supply(self, gnode):
        """True if closed devices connect the node to a source"""
        return self._section(gnode) in self._phases

    def of_node(self, gnode):
        """Phases of the circuit at a node. None without supply, and where
        circuits with different phases are connected together."""
        return self._phases.get(self._section(gnode))

    def is_single_phase(self, ekey):
        """True for a single phase load, motor or generator"""
        return self.network.base_elements[ekey].code in constants.SINGLE_PHASE_CODES

    def of_circuit(self, ekey):
        """Phases of the circuit that a load is connected to"""
        gnodes = self.network.element_nodes(ekey)
        return self.of_node(gnodes[0]) if gnodes else None

    def of_element(self, ekey):
        """Phases of an element: those a device or line carries, those between
        which a load is connected. None if they are open or not clear, without
        supply, and for a device left open."""
        if self.is_single_phase(ekey):
            phase = self.network.base_elements[ekey].fields['phase']['value']
            circuit = self.of_circuit(ekey)
            if phase != AS_CIRCUIT:
                return phase
            return circuit if is_reduced(circuit) else None
        gnode = self.carrying_node(ekey)
        if gnode is None or not self.has_supply(gnode):
            return None
        circuit = self.of_node(gnode)
        return circuit if circuit == TWO_WIRE else self._own_phases(ekey) or circuit

    def carrying_node(self, ekey):
        """The first node of an element. None for a device left open and a line
        out of service, which carry nothing."""
        gnodes = self.network.element_nodes(ekey)
        if len(gnodes) < 2 or self.network.base_elements[ekey].code in constants.TRAFO_ELEMENT_CODES:
            return gnodes[0] if gnodes else None
        return gnodes[0] if any(closed for _a, _b, closed in self.network.element_links(ekey)) else None

    def reduced_starts(self):
        """Devices and lines at which a circuit with one or two phases starts:
        those with *Circuit phases* on a circuit that has other phases"""
        return {link.ekey for link in self._links
                if is_reduced(link.phases) and link.a in self._phases
                and TWO_WIRE not in (self._phases[link.a], self._phases[link.b])
                and not self._phases[link.a] == self._phases[link.b] == link.phases}

    def unclear_nodes(self):
        """Nodes where circuits with different phases are connected together"""
        return {gnode for gnode in self.network.global_nodes if self.has_supply(gnode) and self.of_node(gnode) is None}

    def reduced_nodes(self):
        """``{gnode: phases}`` of the nodes on circuits with one or two phases"""
        return {gnode: self.of_node(gnode) for gnode in self.network.global_nodes if is_reduced(self.of_node(gnode))}


class CircuitView:
    """The phases of one element as the rules read them (``c`` in the rule
    expressions):

    * ``phases``: those of its circuit, None without supply. *Not checked* where
      circuits with different phases are connected together.
    * ``to_neutral``: the circuit has one phase and the neutral, or two wires.
    * ``behind_1ph_transformer``: the circuit has two wires behind a single-phase transformer.
    * ``reduced``: the circuit has one or two phases.
    * ``single_phase``: a single phase load, motor or generator.
    * ``sets_phases``: a device or line with *Circuit phases* of its own.
    * ``load_fits``, ``fits_above``, ``same_phases``: nothing was found by
      :class:`CircuitPhases`.
    * ``two_wire``: a 1ph cable, a line with one phase and neutral, or a device with poles for one or
      two phases."""

    NAMES = ('supplied', 'phases', 'to_neutral', 'reduced', 'single_phase', 'sets_phases', 'load_fits', 'fits_above',
             'same_phases', 'two_wire', 'behind_1ph_transformer')

    def __init__(self, network, ekey):
        self._network = network
        self._ekey = ekey
        self._element = network.base_elements[ekey]

    @property
    def _circuits(self):
        return self._network.circuit_phases

    @property
    def supplied(self):
        """False also for a device left open, which carries nothing"""
        gnode = self._circuits.carrying_node(self._ekey)
        return gnode is not None and self._circuits.has_supply(gnode)

    @property
    def phases(self):
        if not self.supplied:
            return None
        phases = self._circuits.of_circuit(self._ekey) if self.single_phase else self._circuits.of_element(self._ekey)
        if phases is None:
            raise MissingData(NOT_CLEAR)
        return phases

    @property
    def to_neutral(self):
        return self.supplied and to_neutral(self.phases)

    @property
    def behind_1ph_transformer(self):
        return self.supplied and self.phases == TWO_WIRE

    @property
    def reduced(self):
        return self.supplied and is_reduced(self.phases)

    @property
    def single_phase(self):
        return self._circuits.is_single_phase(self._ekey)

    @property
    def sets_phases(self):
        return self._element.fields.get('circuit_phases', {}).get('value', INHERIT) != INHERIT

    @property
    def load_fits(self):
        # Reading the phases stops the check where they are not clear
        return self.phases is None or self._ekey not in self._circuits.open_loads | self._circuits.load_misfits

    @property
    def fits_above(self):
        return self._ekey not in self._circuits.misfits

    @property
    def same_phases(self):
        return self._ekey not in self._circuits.joined

    @property
    def two_wire(self):
        if self._element.code in constants.LINE_ELEMENT_CODES:
            return self._element.is_single_phase()
        return self._element.fields.get('poles', {}).get('value') in ('SP', 'SPN', 'DP')


def circuit_view_attribute(obj, name):
    """Attribute resolver of :class:`CircuitView` for rule expressions"""
    if name in CircuitView.NAMES:
        return getattr(obj, name)
    raise ExpressionError('Unknown circuit value %r' % name)
