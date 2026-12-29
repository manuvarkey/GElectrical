#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Circuits behind single-phase transformers (ADR 0086, stage 5).

Such a circuit has two wires that belong to no phase of the network above. No three
phase solver has a model for it, so it is taken out of the networks of pandapower and
solved with the zone solver, on the conductors L1 and N. N is the pole that can be
earthed.

:class:`TwoWireCircuits` finds these circuits in the network. It also says which of
them cannot be calculated, and why. The load flow is in ``studies/twowireflow.py``, the
faults in ``studies/twowirefaults.py``."""

from dataclasses import dataclass, field, replace

from ..core import constants
from ..core.equipment import (L1, CurrentSourceMotorData, LoadData, MotorData, N, PhaseLoadData, ShuntData,
                              SinglePhaseLoadData, SinglePhaseStaticGeneratorData, SinglePhaseTransformerData,
                              StaticGeneratorData)
from ..core.equipment import Load as CircuitLoad

# Elements that have no model in a two-wire circuit
UNSUPPORTED_CODES = ('element_impedance', 'element_inductance', 'element_ward', 'element_xward')
THREE_PHASE_TRAFO_CODES = tuple(code for code in constants.TRAFO_ELEMENT_CODES if code != constants.TRAFO_1PH_CODE)

# Why a circuit is not calculated. The texts complete "Not calculated: ..."
OTHER_SUPPLY = 'another supply or a three phase transformer is connected to the circuit behind this single-phase transformer'
PARALLEL = 'several single-phase transformers feed the same circuit'
CASCADE = 'the single-phase transformer is itself behind another single-phase transformer'
OPEN_PHASE = 'the phases of the primary of the single-phase transformer are open'
NO_MODEL = 'the circuit behind the single-phase transformer has an element that can only be calculated with three phases'
BAD_DATA = 'the data of the single-phase transformer is not possible (rated values above 0, load loss not above Usc)'


@dataclass(eq=False)
class TwoWireCircuit:
    """The circuit behind the single-phase transformer ``ekey``.

    ``primary`` and ``secondary`` are the nodes of the transformer. ``nodes`` are the
    nodes with supply from it, ``dead_nodes`` those behind open devices and lines out of
    service, which nothing else feeds. ``ekeys`` are the elements at these nodes,
    without the transformer. ``data`` is the :class:`SinglePhaseTransformerData`, with
    the phase that the primary takes from its circuit (None: open). ``problem`` says why
    the circuit is not calculated, None if it is."""
    ekey: tuple
    primary: int
    secondary: int
    data: SinglePhaseTransformerData
    nodes: frozenset = frozenset()
    dead_nodes: frozenset = frozenset()
    ekeys: tuple = ()
    problem: str = None
    shares: int = 1  # number of single-phase transformers that feed the circuit
    vn_primary_kv: float = None  # nominal voltage of the network above, once it is known

    @property
    def vn_kv(self):
        """Nominal voltage between the two poles"""
        return self.data.vn_lv_kv

    @property
    def ratio(self):
        """Rated secondary voltage / rated primary voltage"""
        return self.data.vn_lv_kv/self.data.vn_hv_kv

    @property
    def vn_curves_kv(self):
        """The voltage (kV) that refers a current of the circuit to the network above: the
        current times this voltage over the nominal voltage there is the real current at the
        primary"""
        between_phases = '-' in (self.data.phase or '')
        vn_primary_kv = self.vn_primary_kv or self.data.vn_hv_kv*(1 if between_phases else 3**0.5)
        return self.ratio*vn_primary_kv

    @property
    def primary_currents(self):
        """The currents in the phases A, B and C at the primary, as parts of the current
        behind the transformer *referred by the nominal voltages*, as
        :func:`protectionduty.refer` does. The real ratio is that of the rated voltages. For
        a primary between phase and neutral the two differ by about sqrt(3), as the
        nominal voltage is that between two phases."""
        first, *second = (self.data.phase if self.data.phase in constants.PHASES_REDUCED else 'A').split('-')
        part = self.vn_curves_kv/self.vn_kv
        currents = {first: part, **{letter: -part for letter in second}}
        return tuple(currents.get(letter, 0) for letter in 'ABC')


def element_loads(element, node, vn_kv, factor=1):
    """``[Load]``: what a load, motor, generator or capacitor takes from a two-wire
    circuit with the nominal voltage ``vn_kv``, at its node. All its power is between
    the two poles, whatever its phases are. ``factor``: the part of its power that its
    load profile gives. Elements out of service take nothing."""
    loads = []
    for data in element.equipment():
        if isinstance(data, MotorData):
            data = data.load
        if not data.in_service:
            continue
        constant_power, u_v = True, vn_kv*1e3
        if isinstance(data, LoadData):
            q = data.sn_mva*max(1 - data.cos_phi**2, 0)**0.5
            s = complex(data.sn_mva*data.cos_phi, q if data.inductive else -q)*data.scaling
        elif isinstance(data, PhaseLoadData):
            s = complex(sum(data.p_mw), sum(data.q_mvar))*data.scaling
        elif isinstance(data, SinglePhaseLoadData):
            s = complex(data.p_mw, data.q_mvar)*data.scaling
        elif isinstance(data, CurrentSourceMotorData):
            s = complex(data.p_mw, data.q_mvar)
        elif isinstance(data, (StaticGeneratorData, SinglePhaseStaticGeneratorData)):
            s = -complex(data.p_mw, data.q_mvar)
        elif isinstance(data, ShuntData):
            # Constant impedance, with its power at its own rated voltage
            s, constant_power, u_v = complex(data.p_mw, data.q_mvar), False, data.vn_kv*1e3
        else:
            continue
        loads.append(CircuitLoad(node=node, a=L1, b=N, s_va=s*(factor if constant_power else 1)*1e6, u_v=u_v,
                                 constant_power=constant_power))
    return loads


@dataclass
class TwoWireCircuits:
    """The two-wire circuits of ``network`` (:class:`NetworkModel`).

    * ``circuits``: ``{ekey of the transformer: TwoWireCircuit}``.
    * ``nodes``: ``{gnode: TwoWireCircuit}`` of all nodes that are not in the networks
      of pandapower.
    * ``ekeys``: the elements at these nodes, without the transformers that feed them."""
    network: object
    circuits: dict = field(default_factory=dict)
    nodes: dict = field(default_factory=dict)
    ekeys: frozenset = frozenset()

    def __post_init__(self):
        """Find the circuits, their nodes and elements, and what stands against calculating them"""
        network = self.network
        transformers = [ekey for ekey, element in sorted(network.base_elements.items())
                        if element.code == constants.TRAFO_1PH_CODE and len(network.element_nodes(ekey)) == 2]
        if not transformers:
            return
        # Step 1: which nodes are joined, by closed devices and lines in service, and by
        # any element that is not a transformer
        closed, any_link = {}, {}
        for ekey, element in network.base_elements.items():
            if element.code in (*constants.TRAFO_ELEMENT_CODES, *constants.NON_ELEMENT_CODES):
                continue
            for a, b, is_closed in network.element_links(ekey):
                if is_closed:
                    closed.setdefault(a, set()).add(b)
                    closed.setdefault(b, set()).add(a)
            gnodes = network.element_nodes(ekey)
            for a in gnodes:
                any_link.setdefault(a, set()).update(gnode for gnode in gnodes if gnode != a)

        # Step 2: what feeds or takes power at each node, apart from the loads
        supplies = {}
        for ekey, element in network.base_elements.items():
            if element.code in ('element_grid', 'element_generator', *THREE_PHASE_TRAFO_CODES):
                for gnode in network.element_nodes(ekey):
                    supplies.setdefault(gnode, set()).add(ekey)
        primaries = {network.element_nodes(ekey)[0] for ekey in transformers}

        # Step 3: the circuit of each transformer
        for ekey in transformers:
            primary, secondary = network.element_nodes(ekey)
            (data,) = network.base_elements[ekey].equipment()
            if data.phase is None:
                data = replace(data, phase=network.circuit_phases.of_element(ekey))
            circuit = TwoWireCircuit(ekey, primary, secondary, data, frozenset(_reached(closed, secondary)))
            self.circuits[ekey] = circuit
            if primary in circuit.nodes or any(node in supplies for node in circuit.nodes):
                circuit.problem = OTHER_SUPPLY

        # Step 4: the nodes that leave the network of pandapower. Those of a circuit with
        # another supply stay in it
        separate = [circuit for circuit in self.circuits.values() if circuit.problem is None]
        for circuit in separate:
            for node in circuit.nodes:
                self.nodes.setdefault(node, circuit)
        for circuit in separate:
            circuit.dead_nodes = frozenset(self._dead_nodes(circuit, closed, any_link, supplies, primaries))
            for node in circuit.dead_nodes:
                self.nodes.setdefault(node, circuit)
        members = {}
        for ekey, element in network.base_elements.items():
            if ekey not in self.circuits and element.code not in constants.NON_ELEMENT_CODES:
                owner = next((self.nodes[node] for node in network.element_nodes(ekey) if node in self.nodes), None)
                if owner is not None:
                    members.setdefault(owner.ekey, []).append(ekey)
        self.ekeys = frozenset(ekey for ekeys in members.values() for ekey in ekeys)

        # Step 5: what stands against the calculation of the others
        feeding = {}
        for circuit in separate:
            feeding.setdefault(self.nodes[circuit.secondary].ekey, []).append(circuit)
        for circuit in separate:
            first = self.nodes[circuit.secondary]
            circuit.ekeys = tuple(members.get(first.ekey, ()))
            circuit.shares = len(feeding[first.ekey])
            circuit.problem = self._problem(circuit)

    def _dead_nodes(self, circuit, closed, any_link, supplies, primaries):
        """The nodes without supply that only this circuit reaches, over open devices and
        lines out of service"""
        dead, front = set(), set(circuit.nodes)
        while front:
            found = {other for node in front for other in any_link.get(node, ())} - circuit.nodes - dead
            front = set()
            for node in found:
                part = _reached(closed, node)
                outside = {other for member in part for other in any_link.get(member, ())} - part
                if any(member in supplies or member in primaries or member in self.nodes for member in part):
                    continue
                if outside <= circuit.nodes | dead | found:
                    front |= part
            front -= dead
            dead |= front
        return dead

    def _problem(self, circuit):
        """Why a circuit without another supply is not calculated, or None"""
        data = circuit.data
        if circuit.primary in self.nodes:
            return CASCADE
        if circuit.shares > 1:
            return PARALLEL
        if not (data.sn_kva > 0 and data.vn_hv_kv > 0 and data.vn_lv_kv > 0 and data.vk_percent > 0) or data.z_ohm is None:
            return BAD_DATA
        codes = {self.network.base_elements[ekey].code for ekey in circuit.ekeys
                 if circuit.nodes & set(self.network.element_nodes(ekey))}
        if codes & set(UNSUPPORTED_CODES):
            return NO_MODEL
        if data.phase is None and self.network.circuit_phases.has_supply(circuit.primary):
            return OPEN_PHASE
        return None

    def __bool__(self):
        return bool(self.circuits)

    @property
    def calculated(self):
        """The circuits that are calculated"""
        return [circuit for circuit in self.circuits.values() if circuit.problem is None]

    def of_node(self, gnode):
        """The :class:`TwoWireCircuit` of a node, None in the three phase network"""
        return self.nodes.get(gnode)

    def star_vn_kv(self, gnode, vn_kv):
        """The voltage (kV) for a formula that has Un/sqrt(3) as the voltage from a
        conductor to earth or neutral. For a node with three phases it is the nominal
        voltage ``vn_kv`` itself. In a two-wire circuit the whole voltage between the
        poles drives such a fault, so it is sqrt(3) times as much."""
        return vn_kv*3**0.5 if gnode in self.nodes else vn_kv

    def set_node_voltages(self, node_voltages):
        """Take the nominal voltages at the primaries from ``node_voltages`` ``{gnode: kV}``"""
        for circuit in self.circuits.values():
            circuit.vn_primary_kv = node_voltages.get(circuit.primary)

    def loads(self, circuit, factors=None):
        """``{ekey: [Load]}`` of the elements with supply in a circuit. ``factors``:
        ``{ekey: part of its power}`` from the load profiles."""
        network, result = self.network, {}
        for ekey in circuit.ekeys:
            gnodes = network.element_nodes(ekey)
            if len(gnodes) == 1 and gnodes[0] in circuit.nodes:
                loads = element_loads(network.base_elements[ekey], gnodes[0], circuit.vn_kv, (factors or {}).get(ekey, 1))
                if loads:
                    result[ekey] = loads
        return result

    def power_behind(self, circuit, factors=None, _seen=()):
        """Power (VA) of all loads behind a transformer without any losses, for a circuit
        that is not calculated. Several transformers on one circuit share it equally."""
        if circuit.problem == OTHER_SUPPLY or circuit.ekey in _seen:
            return 0j
        seen = (*_seen, circuit.ekey)
        power = sum((load.s_va for loads in self.loads(circuit, factors).values() for load in loads), 0j)
        for other in self.circuits.values():
            if other.primary in circuit.nodes:
                power += self.power_behind(other, factors, seen)
        return power/circuit.shares


def _reached(links, start):
    """``start`` and all nodes that the ``links`` ``{node: {node, ...}}`` lead to"""
    found, front = {start}, {start}
    while front:
        front = {other for node in front for other in links.get(node, ())} - found
        found |= front
    return found
