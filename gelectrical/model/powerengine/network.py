#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# network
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

"""The pandapower network of a project (ADR 0087)"""

import logging
from dataclasses import replace
from functools import cached_property

import pandapower as pp

from ...core import constants
from ...core.equipment import CurrentSourceMotorData, MotorData
from .supplies import network_parts, set_references
from .translation import translate

log = logging.getLogger(__name__)

# Table of pandapower -> (function that adds a row, its arguments for the terminals)
CREATE = {
    'switch': (pp.create_switch, ('bus', 'element')),
    'ext_grid': (pp.create_ext_grid, ('bus',)),
    'trafo': (pp.create_transformer_from_parameters, ('hv_bus', 'lv_bus')),
    'trafo3w': (pp.create_transformer3w_from_parameters, ('hv_bus', 'mv_bus', 'lv_bus')),
    'gen': (pp.create_gen, ('bus',)),
    'sgen': (pp.create_sgen, ('bus',)),
    'motor': (pp.create_motor, ('bus',)),  # asynchronous motor in the short circuit networks (C34)
    'asymmetric_sgen': (pp.create_asymmetric_sgen, ('bus',)),
    'impedance': (pp.create_impedance, ('from_bus', 'to_bus')),
    'line': (pp.create_line_from_parameters, ('from_bus', 'to_bus')),
    'load': (pp.create_load_from_cosphi, ('bus',)),
    'asymmetric_load': (pp.create_asymmetric_load, ('bus',)),
    'shunt': (pp.create_shunt, ('bus',)),
    'ward': (pp.create_ward, ('bus',)),
    'xward': (pp.create_xward, ('bus',)),
}


class PowerNetwork:
    """The pandapower network ``net`` of ``network`` (:class:`NetworkModel`)
    for one ``mode`` of analysis: load flow, line fault or earth fault. The circuits
    behind single-phase transformers are not in it (:class:`TwoWireCircuits`).

    * ``buses``: ``{gnode: bus}``, and ``nodes`` the other way round.
    * ``rows``: ``{ekey: [(table, row), ...]}`` of the elements.
    * ``elements``: ``{ekey: (table, row)}``, the row with the results, and
      ``ekeys`` the other way round, for all rows.
    * ``equipment``: ``{(table, row): data}``, what each row was made from
      (:mod:`gelectrical.core.equipment`).
    * ``voltage_origins``: ``{gnode: [gnode, ...]}``, the source nodes of the
      voltage zone of a node, from which its voltage drop counts (audit L7,
      IS 732 Annex Y).
    * ``unknown_voltages``: the nodes without a nominal voltage. Nothing with a voltage
      is connected to them, so they have no supply either."""

    def __init__(self, network, mode, f_hz=50):
        self.network = network
        self.mode = mode
        self.net = pp.create_empty_network(f_hz=f_hz)
        self.buses = {}
        self.nodes = {}
        self.rows = {}
        self.elements = {}
        self.ekeys = {}
        self.equipment = {}
        self._add_elements()
        self._set_voltages()
        if mode == constants.POWER_MODEL_POWERFLOW:
            set_references(self)
        log.info('PowerNetwork - network built - %s', mode)

    @property
    def node_voltages(self):
        """``{gnode: kV}``: nominal voltages, 0 for the ``unknown_voltages``"""
        return {self.nodes[bus]: vn_kv for bus, vn_kv in self.net.bus['vn_kv'].items()}

    @cached_property
    def parts(self):
        """``[Part]``: what lines, transformers and closed switches join, with its sources"""
        return network_parts(self)

    def elements_within(self, nodes):
        """Sorted keys of the elements that have all their terminals in this network at ``nodes``.
        A single-phase transformer has only its primary here."""
        network, found = self.network, []
        for ekey, element in sorted(network.base_elements.items()):
            terminals = {gnode for gnode in network.element_nodes(ekey) if gnode in self.buses}
            if terminals and terminals <= nodes and element.code not in constants.NON_ELEMENT_CODES:
                found.append(ekey)
        return found

    def is_motor(self, row):
        """True if the row ``(table, index)`` is a three phase motor"""
        return isinstance(self.equipment.get(row), (MotorData, CurrentSourceMotorData))

    def line_limit_ka(self, ekey):
        """Current (kA) of a line at 100 % loading, all parallel circuits"""
        line = self.net.line.loc[self.elements[ekey][1]]
        return line.max_i_ka*line.df*line.parallel

    # View for the reports

    def tables(self, names):
        """``[(name, table)]`` of the pandapower tables that have rows"""
        return [(name, self.net[name]) for name in names if name in self.net and len(self.net[name])]

    def write_json(self, filename):
        """Write the network as a pandapower JSON file"""
        pp.to_json(self.net, filename)

    # Building

    def _bus(self, local_node):
        """The bus of an element terminal, made when it is first needed"""
        gnode = self.network.node_mapping.get(local_node)
        if gnode is None:
            return None
        if gnode not in self.buses:
            # The voltage follows in _set_voltages. 0 means that it is not known
            bus = pp.create_bus(self.net, name=str(gnode), type='n', vn_kv=0)
            self.buses[gnode], self.nodes[bus] = bus, gnode
        return self.buses[gnode]

    def _add_elements(self):
        """Put every element into the tables of pandapower, and note which row belongs to which.
        An element can have several rows, one for each of its ``equipment()``."""
        # What is behind a single-phase transformer has no model here (twowire.py)
        left_out = self.network.two_wire.ekeys
        for ekey, element in self.network.base_elements.items():
            if ekey in left_out:
                continue
            for data in element.equipment():
                # A single phase element without a phase of its own takes that
                # of its circuit. It stays None where the phase is open
                if getattr(data, 'phase', '') is None:
                    data = replace(data, phase=self.network.circuit_phases.of_element(ekey))
                terminals = ['%s:%d' % (ekey, terminal) for terminal in data.terminals]
                translated = translate(data, self.mode)
                if translated is None:
                    self._bus(terminals[0])  # its node is there also without the element
                    continue
                table, values = translated
                if table == 'bus':
                    # The node has a row already or gets one here. The busbar only describes it
                    bus = self._bus(terminals[0])
                    for column in ('name', 'type'):
                        self.net.bus.at[bus, column] = values[column]
                    continue
                create, arguments = CREATE[table]
                buses = {argument: self._bus(terminal) for argument, terminal in zip(arguments, terminals)}
                row = (table, create(self.net, **buses, **values))
                self.elements[ekey] = row
                self.ekeys[row] = ekey
                self.equipment[row] = data
                self.rows.setdefault(ekey, []).append(row)

    def _set_voltages(self):
        """Nominal voltages of the buses, and the origins of the voltage drop.

        A *voltage zone* is a group of buses joined without transformers. It
        takes the voltage of the first of its grids, generators and
        transformers, in this order."""
        net = self.net
        graph = pp.topology.create_nxgraph(net, include_trafos=False, include_trafo3ws=False)
        zones = list(pp.topology.connected_components(graph))
        zone_of = {bus: index for index, zone in enumerate(zones) for bus in zone}

        # Step 1: the voltage of each zone that has a source or a transformer
        voltages = {}
        for bus, vn_kv in self._source_voltages():
            if bus in zone_of:
                voltages.setdefault(zone_of[bus], vn_kv)
        for index, vn_kv in voltages.items():
            for bus in zones[index]:
                net.bus.at[bus, 'vn_kv'] = vn_kv
        self._set_dead_zone_voltages(zones, zone_of, voltages)
        self.unknown_voltages = {self.nodes[bus] for bus, index in zone_of.items() if index not in voltages}

        # Step 2: the origins: buses of grids, generators and transformer
        # secondaries in the zone. A zone without one (step-up) uses the HV
        # buses of transformers
        sources = {*net.ext_grid.bus, *net.gen.bus, *net.trafo.lv_bus, *net.trafo3w.mv_bus, *net.trafo3w.lv_bus}
        hv_buses = {*net.trafo.hv_bus, *net.trafo3w.hv_bus}
        self.voltage_origins = {}
        for zone in zones:
            origins = [self.nodes[bus] for bus in sorted(sources & zone) or sorted(hv_buses & zone)]
            self.voltage_origins.update({self.nodes[bus]: origins for bus in zone})

    def _source_voltages(self):
        """``(bus, kV)`` of the grids, generators and transformer windings.

        LV and MV windings give the nominal system voltage. pandapower treats a
        different rated voltage (for example 433 V on a 415 V system) as an
        off-nominal ratio (audit H7)."""
        net = self.net
        for table in ('ext_grid', 'gen'):
            for row, bus in net[table].bus.items():
                yield bus, self.equipment[table, row].vn_kv
        for table, sides in (('trafo', ('lv',)), ('trafo3w', ('lv', 'mv'))):
            for row in net[table].index:
                for side in sides:
                    yield net[table].at[row, side + '_bus'], getattr(self.equipment[table, row], 'vn_%s_sys_kv' % side)
                yield net[table].at[row, 'hv_bus'], net[table].at[row, 'vn_hv_kv']

    def _set_dead_zone_voltages(self, zones, zone_of, voltage):
        """Nominal voltage of the parts of the network that an open switch or
        a line out of service leaves without a source or transformer.

        Nothing in such a part gives a voltage, so the diagnostics would report
        different voltage levels at the open switch. The part takes the voltage of
        the network on the other side. A switch between two parts with voltages of
        their own is left to the diagnostics. A part that is connected to nothing
        with a voltage keeps 0.

        ``zones`` are the sets of buses joined without transformers, ``zone_of``
        gives the zone of a bus, ``voltage`` those that have a voltage (kV). The zones
        that get one are added to it."""
        net = self.net
        # Step 1: the zones on both sides of each switch and line
        ends = [(row.bus, row.element) for row in net.switch.itertuples() if row.et == 'b']
        ends += [(row.from_bus, row.to_bus) for table in (net.line, net.impedance) for row in table.itertuples()]
        pairs = [(zone_of[a], zone_of[b]) for a, b in ends if zone_of[a] != zone_of[b]]
        # Step 2: pass the voltages on until nothing changes, as one dead
        # part can lie behind another
        found = True
        while found:
            found = False
            for a, b in pairs + [(b, a) for a, b in pairs]:
                if a in voltage and b not in voltage:
                    voltage[b] = voltage[a]
                    net.bus.loc[list(zones[b]), 'vn_kv'] = voltage[a]
                    found = True
