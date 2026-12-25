#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#
#  Copyright 2020 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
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
#

# Temporary measure to ignore Pandas warnings in pandapower until 3.0  #TODO
import warnings
warnings.simplefilter(action='ignore', category=FutureWarning)

import logging
import copy
import math
import cmath
import numpy as np
import pandas as pd
import pandapower as pp
import pandapower.control as control
import pandapower.timeseries as timeseries
import pandapower.shortcircuit as sc
from pandapower.timeseries import OutputWriter
from pandapower.timeseries.data_sources.frame_data import DFData
import networkx as nx
from networkx.algorithms.components.connected import connected_components

# local files import
from ..core import constants
from ..core.fields import get_field_dict
from ..model.generatorfaults import earth_fault_network, generators_to_replace
from ..model.graph import GraphModel
from ..model.returnpath import ReturnPathModel

# Get logger object
log = logging.getLogger(__name__)


def voltage_factors(vn_kv, lv_tol_percent):
    """Return (c_max, c_min) of IEC 60909-0:2016 Table 1 for a bus.

    Same values and voltage limit as pandapower ``build_bus._add_c_to_ppc``
    (ADR 0033), so the line-to-ground recalculation and the pandapower
    three-phase calculation use the same factors."""
    if vn_kv < 1.:
        if lv_tol_percent == 10:
            return 1.1, 0.9
        elif lv_tol_percent == 6:
            return 1.05, 0.95
        raise ValueError('Voltage tolerance in the low voltage grid has to be either 6% or 10% according to IEC 60909')
    return 1.1, 1.0


class PandaPowerModel:
    """Class for modelling a Panda Power Project"""

    def __init__(self, network_model, loadprofiles, f_hz=50):

        # Data
        self.f_hz = f_hz
        self.network_model = network_model
        self.loadprofiles = loadprofiles

        self.base_elements = self.network_model.base_elements
        # Maps local_node -> global_node i.e. ('(page,element):port') -> global_node
        self.node_mapping = self.network_model.node_mapping
        # Maps global_node -> [element1, ..]
        self.gnode_element_mapping = self.network_model.gnode_element_mapping

        # Power variables
        self.power_model = pp.create_empty_network(name='Project power model', f_hz=f_hz)
        self.power_model_gf = pp.create_empty_network(name='Ground fault power model', f_hz=f_hz)
        self.power_model_lf = pp.create_empty_network(name='Line fault power model', f_hz=f_hz)
        self.power_nodes = dict()  # Maps global_node -> power_node
        self.power_nodes_inverted = dict()  # Maps power_node -> global_node
        self.power_elements = dict()  # Maps element_code -> (table_code, slno)
        self.power_elements_inverted = dict()  # Maps (table_code, slno) -> element_code
        # The rows of the load flow network (power_model), whichever network was
        # built last: global_node -> bus, element_code -> [(table_code, slno), ...]
        self.loadflow_buses = dict()
        self.loadflow_rows = dict()
        self.earth_fault_generators = dict()  # row of power_model_gf.gen -> element_code
        # Maps mode -> {power_node: [origin power_node, ...]}: source buses of each voltage
        # zone, the reference for voltage drop (audit L7, IS 732 Annex Y)
        self.voltage_origins = dict()

        # Results
        self.element_results = dict()
        self.node_results = dict()
        self.diagnostic_results = dict()
        # gnode -> (z1, z0, c_min, vn_kv) of the minimum L-G case, before the
        # return path correction. The IT second fault run starts from these.
        self.lg_min_impedances = dict()
        # The ReturnPathModel of the last line to earth run, None before it. The
        # earthing model and the rules use the same one (AnalysisContext).
        self.return_path = None
        # Return path corrections and maximum L-G currents (kA) of the last
        # line to earth run. The earth potential rise run uses them.
        self.lg_corrections = dict()
        self.lg_fault_ka = dict()
        # line ekey -> (max, min) L-G current (kA) of a fault onto the line's
        # own return conductor where it is connected at the source end only
        # (ADR 0046)
        self.line_fault_ka = dict()

    # Analysis functions

    def build_power_model(self, mode=constants.POWER_MODEL_POWERFLOW):
        """Build power models for use with pandapower"""
        self.power_nodes = dict()
        self.power_nodes_inverted = dict()
        self.power_elements = dict()
        self.power_elements_inverted = dict()

        if mode == constants.POWER_MODEL_POWERFLOW:
            self.power_model = pp.create_empty_network(f_hz=self.f_hz)
            power_model = self.power_model

        elif mode == constants.POWER_MODEL_LINEFAULT:
            self.power_model_lf = pp.create_empty_network(f_hz=self.f_hz)
            power_model = self.power_model_lf

        elif mode == constants.POWER_MODEL_GROUNDFAULT:
            self.power_model_gf = pp.create_empty_network(f_hz=self.f_hz)
            power_model = self.power_model_gf
        else:
            log.warning('PandaPowerModel - build_powermodel - model generation failed, unknown mode selected')
            return

        def get_node(local_node):
            if local_node in self.node_mapping:
                node = self.node_mapping[local_node]
                if node not in self.power_nodes:
                    bus = pp.create_bus(power_model, name=str(
                        node), type='n', vn_kv=0.415)
                    self.power_nodes[node] = bus
                    self.power_nodes_inverted[bus] = node
                    return bus
                else:
                    return self.power_nodes[node]

        # Create all elements
        rows = dict()
        for e_code, element in self.base_elements.items():
            power_model_elements = element.get_power_model(str(e_code), mode)
            for slno, power_model_sub in enumerate(power_model_elements):
                elementcode, local_nodes, model = power_model_sub
                if elementcode == 'bus':
                    node = get_node(local_nodes[0])
                    power_model.bus.at[node, 'name'] = model['name']
                    power_model.bus.at[node, 'vn_kv'] = model['vn_kv']
                    power_model.bus.at[node, 'type'] = model['type']
                elif elementcode == 'switch':
                    node0 = get_node(local_nodes[0])
                    node1 = get_node(local_nodes[1])
                    element = pp.create_switch(
                        power_model, bus=node0, element=node1, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'ext_grid':
                    node = get_node(local_nodes[0])
                    element = pp.create_ext_grid(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'trafo':
                    node0 = get_node(local_nodes[0])
                    node1 = get_node(local_nodes[1])
                    element = pp.create_transformer_from_parameters(
                        power_model, hv_bus=node0, lv_bus=node1, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'trafo3w':
                    node0 = get_node(local_nodes[0])
                    node1 = get_node(local_nodes[1])
                    node2 = get_node(local_nodes[2])
                    element = pp.create_transformer3w_from_parameters(
                        power_model, hv_bus=node0, mv_bus=node1, lv_bus=node2, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'gen':
                    node = get_node(local_nodes[0])
                    element = pp.create_gen(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'sgen':
                    node = get_node(local_nodes[0])
                    element = pp.create_sgen(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'motor':
                    # Asynchronous motor in the short-circuit models (C34)
                    node = get_node(local_nodes[0])
                    element = pp.create_motor(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'asymmetric_sgen':
                    node = get_node(local_nodes[0])
                    element = pp.create_asymmetric_sgen(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'storage':
                    node = get_node(local_nodes[0])
                    element = pp.create_storage(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'impedance':
                    node0 = get_node(local_nodes[0])
                    node1 = get_node(local_nodes[1])
                    element = pp.create_impedance(
                        power_model, from_bus=node0, to_bus=node1, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'line':
                    node0 = get_node(local_nodes[0])
                    node1 = get_node(local_nodes[1])
                    element = pp.create_line_from_parameters(
                        power_model, from_bus=node0, to_bus=node1, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'dcline':
                    node0 = get_node(local_nodes[0])
                    node1 = get_node(local_nodes[1])
                    element = pp.create_dcline(
                        power_model, from_bus=node0, to_bus=node1, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'load':
                    node = get_node(local_nodes[0])
                    element = pp.create_load_from_cosphi(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'asymmetric_load':
                    node = get_node(local_nodes[0])
                    element = pp.create_asymmetric_load(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'shunt':
                    node = get_node(local_nodes[0])
                    element = pp.create_shunt(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'ward':
                    node = get_node(local_nodes[0])
                    element = pp.create_ward(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                elif elementcode == 'xward':
                    node = get_node(local_nodes[0])
                    element = pp.create_xward(
                        power_model, bus=node, **model)
                    self.power_elements[e_code] = (elementcode, element)
                    self.power_elements_inverted[elementcode, element] = e_code
                if elementcode != 'bus':
                    rows.setdefault(e_code, []).append(self.power_elements[e_code])
        if mode == constants.POWER_MODEL_POWERFLOW:
            self.loadflow_buses, self.loadflow_rows = dict(self.power_nodes), rows
        elif mode == constants.POWER_MODEL_GROUNDFAULT:
            self.earth_fault_generators = {index: e_code for (table, index), e_code
                                           in self.power_elements_inverted.items() if table == 'gen'}

        # Update node voltages
        grids = power_model.ext_grid.to_dict(orient='records')
        gens = power_model.gen.to_dict(orient='records')
        trafo = power_model.trafo.to_dict(orient='records')
        trafo3w = power_model.trafo3w.to_dict(orient='records')
        mg_no_trafos = pp.topology.create_nxgraph(
            power_model, include_trafos=False, include_trafo3ws=False)
        voltage_zones = list(pp.topology.connected_components(mg_no_trafos))
        # Maps node to voltage update elements; index: node, value: [e_code, ...]
        voltage_updated_from = dict()

        def set_voltage(bus, vn_kv, e_code):
            for zone in voltage_zones:
                if bus in zone:  # If element bus in zone
                    for power_node in zone:  # Update all nodes in zone
                        node = self.power_nodes_inverted[power_node]
                        if node not in voltage_updated_from:
                            power_model.bus.at[power_node, 'vn_kv'] = vn_kv
                            voltage_updated_from[node] = [e_code]
                        else:
                            voltage_updated_from[node].append(e_code)

        for index, values in enumerate(grids):
            bus = values['bus']
            e_code = self.power_elements_inverted['ext_grid', index]
            vn_kv = self.base_elements[e_code].fields['vn_kv']['value']
            set_voltage(bus, vn_kv, e_code)
        for index, values in enumerate(gens):
            bus = values['bus']
            e_code = self.power_elements_inverted['gen', index]
            vn_kv = self.base_elements[e_code].fields['vn_kv']['value']
            set_voltage(bus, vn_kv, e_code)
        for index, values in enumerate(trafo):
            lv_bus = values['lv_bus']
            hv_bus = values['hv_bus']
            e_code = self.power_elements_inverted['trafo', index]
            # LV buses take the nominal system voltage; pandapower treats a different
            # rated voltage (for example 433 V on a 415 V system) as an off-nominal ratio (audit H7)
            fields = self.base_elements[e_code].fields
            vn_lv_kv = fields['vn_lv_sys_kv']['value'] if 'vn_lv_sys_kv' in fields else values['vn_lv_kv']
            vn_hv_kv = values['vn_hv_kv']
            set_voltage(lv_bus, vn_lv_kv, e_code)
            set_voltage(hv_bus, vn_hv_kv, e_code)
        for index, values in enumerate(trafo3w):
            lv_bus = values['lv_bus']
            mv_bus = values['mv_bus']
            hv_bus = values['hv_bus']
            e_code = self.power_elements_inverted['trafo3w', index]
            # MV and LV buses take the nominal system voltages (audit H7)
            fields = self.base_elements[e_code].fields
            vn_lv_kv = fields['vn_lv_sys_kv']['value'] if 'vn_lv_sys_kv' in fields else values['vn_lv_kv']
            vn_mv_kv = fields['vn_mv_sys_kv']['value'] if 'vn_mv_sys_kv' in fields else values['vn_mv_kv']
            vn_hv_kv = values['vn_hv_kv']
            set_voltage(lv_bus, vn_lv_kv, e_code)
            set_voltage(mv_bus, vn_mv_kv, e_code)
            set_voltage(hv_bus, vn_hv_kv, e_code)
        self._set_dead_zone_voltages(power_model, voltage_zones, set(voltage_updated_from))

        # Origin of each voltage zone: buses of grids, generators and transformer
        # secondaries in the zone; a zone without one (step-up) uses transformer HV buses
        sources = {values['bus'] for values in grids} | {values['bus'] for values in gens}
        sources |= {values['lv_bus'] for values in trafo}
        sources |= {values[side] for values in trafo3w for side in ('mv_bus', 'lv_bus')}
        hv_buses = {values['hv_bus'] for values in trafo} | {values['hv_bus'] for values in trafo3w}
        origins = dict()
        for zone in voltage_zones:
            zone_sources = sorted(bus for bus in zone if bus in sources) or sorted(bus for bus in zone if bus in hv_buses)
            for bus in zone:
                origins[bus] = zone_sources
        self.voltage_origins[mode] = origins

        # Update node voltage in results
        for bus, model in power_model.bus.iterrows():
            node = self.power_nodes_inverted[bus]
            if node in self.node_results:
                node_result = self.node_results[node]
            else:
                node_result = dict()
                self.node_results[node] = node_result
            node_result['vn_kv'] = get_field_dict(
                'float', 'Vn', 'kV', model['vn_kv'], decimal=3)

        if mode == constants.POWER_MODEL_POWERFLOW:
            log.info('PandaPowerModel - build_powermodel - model generated - POWER_MODEL_POWERFLOW')
        elif mode == constants.POWER_MODEL_LINEFAULT:
            log.info('PandaPowerModel - build_powermodel - model generated - POWER_MODEL_LINEFAULT')
        elif mode == constants.POWER_MODEL_GROUNDFAULT:
            log.info('PandaPowerModel - build_powermodel - model generated - POWER_MODEL_GROUNDFAULT')

    def _set_dead_zone_voltages(self, net, voltage_zones, known_nodes):
        """Nominal voltage of the parts of the network that an open switch or
        a line out of service leaves without a source or transformer.

        Nothing in such a part gives a voltage, so its buses would keep the
        default of 415 V, and the diagnostics would report different voltage
        levels at the open switch. The part takes the voltage of the network
        on the other side. A switch between two parts with voltages of their
        own is left to the diagnostics.

        ``net`` is the pandapower network, ``voltage_zones`` the sets of buses
        joined without transformers, ``known_nodes`` the nodes that have a voltage from an element."""
        zone_of = {bus: i for i, zone in enumerate(voltage_zones) for bus in zone}
        voltage = {i: net.bus.at[bus, 'vn_kv'] for bus, i in zone_of.items()
                   if self.power_nodes_inverted[bus] in known_nodes}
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
                    net.bus.loc[list(voltage_zones[b]), 'vn_kv'] = voltage[a]
                    found = True

    def run_diagnostics(self):
        """Run Diagnostics"""
        log.info('PandaPowerModel - run_diagnostics - running diagnostic...')
        pp_diagnostic_result = pp.diagnostic(
            self.power_model, report_style='None', warnings_only=True, return_result_dict=True)
        # Parse result and add to main diagnostic result dict
        result_parsed = []
        ret_codes = []
        element_tables = ['switch', 'line', 'trafo',
                          'trafo3w', 'load', 'gen', 'sgen', 'ext_grid']
        error_code_subs_dict = {'switches': 'switch',
                                'lines': 'line',
                                'trafos': 'trafo',
                                'trafos3w': 'trafo3w',
                                'loads': 'load',
                                'gens': 'gen',
                                'sgens': 'sgen'}
        tranfo_subs_dict = {'trafo': 'element_transformer',
                            'trafo3w': 'element_transformer3w'}

        def error(message):
            return {'message': message, 'type': 'error'}

        def warning(message):
            return {'message': message, 'type': 'warning'}

        def ref_eid(elementids):
            return ', '.join([self.network_model.base_elements[tuple(eid)].fields['ref']['value'] for eid in elementids])

        for code, result in pp_diagnostic_result.items():
            if result:

                if code == 'disconnected_elements':
                    ret_codes.append(constants.OK)
                    for element_result in result:
                        for element_error_code, elementids_power in element_result.items():
                            if element_error_code in ['buses']:
                                gnodeids = [self.power_nodes_inverted[e_id]
                                            for e_id in elementids_power]
                                message = 'Disconnected Nodes \n' + 'Nodes: ' + ', '.join(map(str, gnodeids))
                                model = [['node', gnodeids]]
                                result_parsed.append([message, model])

                            elif element_error_code in error_code_subs_dict:
                                code = error_code_subs_dict[element_error_code]
                                elementids = [
                                    self.power_elements_inverted[code, e_id] for e_id in elementids_power]
                                message = 'Disconnected element \nElements: ' + ref_eid(elementids)
                                model = [['element', elementids]]
                                result_parsed.append([message, model])

                elif code == 'different_voltage_levels_connected':
                    ret_codes.append(constants.ERROR)
                    for element_error_code, elementids_power in result.items():
                        code = error_code_subs_dict[element_error_code]
                        elementids = [self.power_elements_inverted[code, e_id]
                                      for e_id in elementids_power]
                        message = 'Different voltage levels connected \nElements: ' + ref_eid(elementids)
                        model = [['element', elementids]]
                        result_parsed.append([error(message), model])

                elif code == 'implausible_impedance_values':
                    ret_codes.append(constants.WARNING)
                    for element_result in result:
                        for element_error_code, elementids_power in element_result.items():
                            if element_error_code in ['line', 'xward', 'impedance']:
                                code = element_error_code
                                for elementid_power in elementids_power:
                                    elementids = self.power_elements_inverted[code,
                                                                             elementid_power]
                                    message = 'Line impedance values close to zero \nElements: ' + ref_eid([elementids])
                                    model = [['element', [elementids]]]
                                    result_parsed.append(
                                        [warning(message), model])

                elif code == 'nominal_voltages_dont_match':
                    ret_codes.append(constants.ERROR)
                    for element_error_code, bus_dict in result.items():
                        if element_error_code in ['trafo', 'trafo3w']:
                            elementids_added = []
                            for nodeids_power in bus_dict.values():
                                for n_id in nodeids_power:
                                    gnodeid = self.power_nodes_inverted[n_id]
                                    elementids = self.gnode_element_mapping[gnodeid]
                                    for elementid in elementids:
                                        if self.base_elements[elementid].code == tranfo_subs_dict[element_error_code]:
                                            elementids_added.append(elementid)
                            message = 'Nominal voltages of transformer ports dont match \nElements: ' + ref_eid(elementids)
                            model = [['element', elementids_added]]
                            result_parsed.append([error(message), model])

                elif code == 'invalid_values':
                    ret_codes.append(constants.ERROR)
                    for element_error_code, error_lists in result.items():
                        for error_list in error_lists:
                            if element_error_code in ['bus']:
                                elementid_power = error_list[0]
                                gnodeids = [
                                    self.power_nodes_inverted[elementid_power]]
                                message = 'Invalid values found in model \n' + 'Nodes: ' + ', '.join(map(str, gnodeids))
                                model = [['node', gnodeids]]
                                result_parsed.append([message, model])

                            elif element_error_code in element_tables:
                                code = element_error_code
                                elementid_power = error_list[0]
                                elementids = [
                                    self.power_elements_inverted[code, elementid_power]]
                                message = 'Invalid values found in model \nElements: ' + ref_eid(elementids)
                                model = [['element', elementids]]
                                result_parsed.append([error(message), model])

                elif code == 'multiple_voltage_controlling_elements_per_bus':
                    ret_codes.append(constants.WARNING)
                    for element_error_code, error_lists in result.items():
                        if element_error_code in ['buses_with_gens_and_ext_grids', 'buses_with_mult_ext_grids']:
                            elementids_added = []
                            for n_id in error_lists:
                                gnodeid = self.power_nodes_inverted[n_id]
                                elementids = self.gnode_element_mapping[gnodeid]
                                for elementid in elementids:
                                    if self.base_elements[elementid].code not in ['element_reference', 'element_wire', 'element_busbar']:
                                        elementids_added.append(elementid)
                            message = 'Multiple voltage sources connected to bus \nElements: ' + ref_eid(elementids_added)
                            model = [['elements', elementids_added]]
                            result_parsed.append([warning(message), model])

                elif code == 'no_ext_grid':
                    ret_codes.append(constants.ERROR)
                    result_parsed.append(
                        [error('No power source found in the model.'), []])

                elif code == 'parallel_switches':
                    ret_codes.append(constants.WARNING)
                    model = []
                    for elementids_power in result:
                        elementids = [self.power_elements_inverted['switch', e_id]
                                      for e_id in elementids_power]
                        result_parsed.append(
                            ['Parallel connected switches.', [['element', model]]])
                        message = 'Parallel connected switches \nElements: ' + ref_eid(elementids)
                        model = [['element', elementids]]
                        result_parsed.append([warning(message), model])

                elif code == 'overload':
                    ret_codes.append(constants.WARNING)
                    if result.get('load'):
                        message = 'Overload detected: Power flow converges with load scaled down.'
                        model = [['element', []]]  # Placeholder for elements if applicable
                        result_parsed.append([warning(message), model])
                    if result.get('generation'):
                        message = 'Overload detected: Power flow converges with generation scaled down.'
                        model = [['element', []]]  # Placeholder for elements if applicable
                        result_parsed.append([warning(message), model])

                elif code == 'wrong_line_capacitance':
                    ret_codes.append(constants.WARNING)
                    message = 'Line capacitance too high: Power flow converges with capacitance scaled down.'
                    model = [['element', []]]  # Placeholder for elements if applicable
                    result_parsed.append([warning(message), model])

                elif code == 'wrong_switch_configuration':
                    ret_codes.append(constants.WARNING)
                    if result:
                        message = 'Switch configuration issue: Power flow converges with all switches closed.'
                        model = [['element', []]]  # Placeholder for elements if applicable
                        result_parsed.append([warning(message), model])

                elif code == 'test_subnet_from_zone':
                    ret_codes.append(constants.WARNING)
                    problematic_zones = ', '.join(result.keys())
                    message = f'Loadflow problems detected in zones: {problematic_zones}'
                    model = [['node', list(result.keys())]]  # Assuming zones correspond to nodes
                    result_parsed.append([warning(message), model])

                elif code == 'test_continuous_bus_indices':
                    ret_codes.append(constants.WARNING)
                    message = 'Continuous bus index required for power flow convergence.'
                    model = [['node', []]]  # Placeholder for nodes if applicable
                    result_parsed.append([warning(message), model])

                elif code == 'optimistic_powerflow':
                    ret_codes.append(constants.WARNING)
                    if result.get('load_sgen_zero'):
                        message = 'Optimistic power flow: Converges with load and generation set to zero.'
                        model = [['element', []]]  # Placeholder for elements if applicable
                        result_parsed.append([warning(message), model])
                    elif result.get('trafo_pfe_kw_zero'):
                        message = 'Optimistic power flow: Converges with transformer iron losses set to zero.'
                        model = [['element', []]]  # Placeholder for elements if applicable
                        result_parsed.append([warning(message), model])
                    elif result.get('c_nf_per_km_zero'):
                        message = 'Optimistic power flow: Converges with line susceptance set to zero.'
                        model = [['element', []]]  # Placeholder for elements if applicable
                        result_parsed.append([warning(message), model])

                elif code == 'deviation_from_std_type':
                    ret_codes.append(constants.WARNING)
                    for element_type, deviations in result.items():
                        for element_id, details in deviations.items():
                            if details.get('std_type_in_lib'):
                                message = f'{element_type} {element_id}: Parameter {details["param"]} deviates from standard type.'
                                result_parsed.append([warning(message), []])
                            else:
                                message = f'{element_type} {element_id}: Invalid or missing standard type.'
                                result_parsed.append([warning(message), []])

                elif code == 'numba_comparison':
                    ret_codes.append(constants.WARNING)
                    for element_type, deviations in result.items():
                        for res_type, diff in deviations.items():
                            message = f'{element_type}.{res_type}: Absolute deviations detected: {diff}'
                            result_parsed.append([warning(message), []])
                
                else:
                    ret_codes.append(constants.WARNING)
                    result_parsed.append(
                        [warning(code + ': ' + str(result)), []])

        self.diagnostic_results['Electrical Model'] = result_parsed
        ret_code = constants.ERROR if constants.ERROR in ret_codes else constants.WARNING
        log.info('PandaPowerModel - run_diagnostics - diagnostic run')
        return self.diagnostic_results, ret_code

    def run_powerflow(self, pf_type, runpp_3ph):
        """Run symmetric power flow"""

        # Run powerflow
        if runpp_3ph:
            if pf_type == 'Power flow with diversity':
                # Add diversity factor simulation elements
                # Method 1: Use controller and sgen power injection to reduce power at Bus
                # for e_code, element in self.base_elements.items():
                #     if element.code == 'element_busbar':
                #         lnode = element.get_nodes(str(e_code))[0][0]
                #         gnode = self.node_mapping[lnode]
                #         bus_index = self.power_nodes[gnode]
                #         DF = element.fields['DF']['value']
                #         lines = self.network_model.topology.nearest_below(e_code, codes=constants.LINE_ELEMENT_CODES)
                #         if lines:
                #             for line_code in lines:
                #                 (linecode, line_index) = self.power_elements[line_code]
                #                 # Add phantom power injection elements to take up balance power
                #                 sgen_index = pp.create_asymmetric_sgen(self.power_model, bus_index,
                #                     p_a_mw=0, p_b_mw=0, p_c_mw=0,
                #                     q_a_mvar=0, q_b_mvar=0, q_c_mvar=0)
                #                 # Add control elements
                #                 char_index = pp.control.util.characteristic.Characteristic(self.power_model,
                #                     [-1e10, 1e10], [-(1-DF)*1e10, (1-DF)*1e10]).index
                #                 pp.control.controller.characteristic_control.CharacteristicControl(self.power_model,
                #                     'asymmetric_sgen', 'p_a_mw', sgen_index, 'res_line_3ph', 'p_a_from_mw', line_index,
                #                     char_index, tol=0.0001, order=1)
                #                 pp.control.controller.characteristic_control.CharacteristicControl(self.power_model,
                #                     'asymmetric_sgen', 'p_b_mw', sgen_index, 'res_line_3ph', 'p_b_from_mw', line_index,
                #                     char_index, tol=0.0001, order=1)
                #                 pp.control.controller.characteristic_control.CharacteristicControl(self.power_model,
                #                     'asymmetric_sgen', 'p_c_mw', sgen_index, 'res_line_3ph', 'p_c_from_mw', line_index,
                #                     char_index, tol=0.0001, order=1)
                #                 pp.control.controller.characteristic_control.CharacteristicControl(self.power_model,
                #                     'asymmetric_sgen', 'q_a_mvar', sgen_index, 'res_line_3ph', 'q_a_from_mvar', line_index,
                #                     char_index, tol=0.0001, order=1)
                #                 pp.control.controller.characteristic_control.CharacteristicControl(self.power_model,
                #                     'asymmetric_sgen', 'q_b_mvar', sgen_index, 'res_line_3ph', 'q_b_from_mvar', line_index,
                #                     char_index, tol=0.0001, order=1)
                #                 pp.control.controller.characteristic_control.CharacteristicControl(self.power_model,
                #                     'asymmetric_sgen', 'q_c_mvar', sgen_index, 'res_line_3ph', 'q_c_from_mvar', line_index,
                #                     char_index, tol=0.0001, order=1)
                # Method 2: Calculate net diversity factor per load and calculate sgen power
                #   injection at each bus
                for e_code, element in self.base_elements.items():
                    if element.code == 'element_busbar':
                        gnode_bus =  self.network_model.gnode_element_mapping_inverted[e_code][0]
                        bus_index = self.power_nodes[gnode_bus]
                        DF_bus = self.network_model.gnode_df_mapping[gnode_bus]
                        loads = self.network_model.topology.nearest_below(e_code, codes=constants.LOAD_ELEMENT_CODES)
                        if loads:
                            p_a_mw = 0
                            p_b_mw = 0
                            p_c_mw = 0
                            q_a_mvar = 0
                            q_b_mvar = 0
                            q_c_mvar = 0
                            for load_code in loads:
                                gnode_load = self.network_model.gnode_element_mapping_inverted[load_code][0]
                                path_gnodes = self.network_model.topology.nodes_between(gnode_bus, gnode_load) - {gnode_bus}
                                DF_downstream = [self.network_model.gnode_df_mapping[gnode] for gnode in path_gnodes]
                                RF = np.prod(DF_downstream)*(1-DF_bus)
                                (loadcode, load_index) = self.power_elements[load_code]
                                if loadcode == 'load':
                                    p_a_mw += self.power_model['load']['p_mw'][load_index]/3*RF
                                    p_b_mw += self.power_model['load']['p_mw'][load_index]/3*RF
                                    p_c_mw += self.power_model['load']['p_mw'][load_index]/3*RF
                                    q_a_mvar += self.power_model['load']['q_mvar'][load_index]/3*RF
                                    q_b_mvar += self.power_model['load']['q_mvar'][load_index]/3*RF
                                    q_c_mvar += self.power_model['load']['q_mvar'][load_index]/3*RF
                                elif loadcode == 'asymmetric_load':
                                    p_a_mw += self.power_model['asymmetric_load']['p_a_mw'][load_index]*RF
                                    p_b_mw += self.power_model['asymmetric_load']['p_b_mw'][load_index]*RF
                                    p_c_mw += self.power_model['asymmetric_load']['p_c_mw'][load_index]*RF
                                    q_a_mvar += self.power_model['asymmetric_load']['q_a_mvar'][load_index]*RF
                                    q_b_mvar += self.power_model['asymmetric_load']['q_b_mvar'][load_index]*RF
                                    q_c_mvar += self.power_model['asymmetric_load']['q_c_mvar'][load_index]*RF
                            # Add phantom power injection element to take up balance power
                            sgen_index = pp.create_asymmetric_sgen(self.power_model, bus_index,
                                p_a_mw=p_a_mw, p_b_mw=p_b_mw, p_c_mw=p_c_mw,
                                q_a_mvar=q_a_mvar, q_b_mvar=q_b_mvar, q_c_mvar=q_c_mvar)

            pp.runpp_3ph(self.power_model, run_control=True)
        else:
            # Add transformer controller for OLTC simulation
            trafos = self.power_model.trafo.to_dict(orient='records')
            for trafo_index, values in enumerate(trafos):
                if values['oltc']:
                    trafo_controller = control.DiscreteTapControl.from_tap_step_percent(self.power_model,
                        trafo_index, 1, order=1)
            if pf_type == 'Power flow with diversity':
                # Add diversity factor simulation elements
                # Method 1: Use controller and sgen power injection to reduce power at Bus
                # for e_code, element in self.base_elements.items():
                #     if element.code == 'element_busbar':
                #         gnode =  self.network_model.gnode_element_mapping_inverted[e_code][0]
                #         bus_index = self.power_nodes[gnode]
                #         DF = element.fields['DF']['value']
                #         lines = self.network_model.topology.nearest_below(e_code, codes=constants.LINE_ELEMENT_CODES)
                #         if lines:
                #             for line_code in lines:
                #                 (linecode, line_index) = self.power_elements[line_code]
                #                 # Add phantom power injection elements to take up balance power
                #                 sgen_index = pp.create_sgen(self.power_model, bus_index, p_mw=0, q_mvar=0)
                #                 # Add control elements
                #                 char_index = pp.control.util.characteristic.Characteristic(self.power_model,
                #                     [-1e10, 1e10], [-(1-DF)*1e10, (1-DF)*1e10]).index
                #                 pp.control.controller.characteristic_control.CharacteristicControl(self.power_model,
                #                     'sgen', 'p_mw', sgen_index, 'res_line', 'p_from_mw', line_index,
                #                     char_index, tol=0.0001, order=2)
                #                 pp.control.controller.characteristic_control.CharacteristicControl(self.power_model,
                #                     'sgen', 'q_mvar', sgen_index, 'res_line', 'q_from_mvar', line_index,
                #                     char_index, tol=0.0001, order=2)
                # Method 2: Calculate net diversity factor per load and calculate sgen power
                #   injection at each bus
                for e_code, element in self.base_elements.items():
                    if element.code == 'element_busbar':
                        gnode_bus =  self.network_model.gnode_element_mapping_inverted[e_code][0]
                        bus_index = self.power_nodes[gnode_bus]
                        DF_bus = self.network_model.gnode_df_mapping[gnode_bus]
                        loads = self.network_model.topology.nearest_below(e_code, codes=constants.LOAD_ELEMENT_CODES)
                        if loads:
                            p_mw = 0
                            q_mvar = 0
                            for load_code in loads:
                                gnode_load = self.network_model.gnode_element_mapping_inverted[load_code][0]
                                path_gnodes = self.network_model.topology.nodes_between(gnode_bus, gnode_load) - {gnode_bus}
                                DF_downstream = [self.network_model.gnode_df_mapping[gnode] for gnode in path_gnodes]
                                RF = np.prod(DF_downstream)*(1-DF_bus)
                                (loadcode, load_index) = self.power_elements[load_code]
                                if loadcode == 'load':
                                    p_mw += self.power_model['load']['p_mw'][load_index]*RF
                                    q_mvar += self.power_model['load']['q_mvar'][load_index]*RF
                                elif loadcode == 'asymmetric_load':
                                    p_mw += self.power_model['asymmetric_load']['p_a_mw'][load_index]*RF
                                    p_mw += self.power_model['asymmetric_load']['p_b_mw'][load_index]*RF
                                    p_mw += self.power_model['asymmetric_load']['p_c_mw'][load_index]*RF
                                    q_mvar += self.power_model['asymmetric_load']['q_a_mvar'][load_index]*RF
                                    q_mvar += self.power_model['asymmetric_load']['q_b_mvar'][load_index]*RF
                                    q_mvar += self.power_model['asymmetric_load']['q_c_mvar'][load_index]*RF
                            # Add phantom power injection element to take up balance power
                            # type='wye': pandapower < 3.5 default, now None
                            sgen_index = pp.create_sgen(self.power_model, bus_index,
                                p_mw=p_mw, q_mvar=q_mvar, type='wye')
            pp.runpp(self.power_model, run_control=True, calculate_voltage_angles = True)

        # Data modification functions

        R = round

        def sum_func(x1,x2,x3, decimal):
            result = x1 + x2 + x3
            return R(result, decimal)

        def delv_func(v1, v2, angle1, angle2, decimal):
            result = abs(cmath.rect(v1, np.deg2rad(angle1)) - cmath.rect(v2, np.deg2rad(angle2)))*100
            return R(result, decimal)

        def percentage_1_1_func(a,b, decimal):
            result = a/b*100 if abs(b)>1e-4 else 0
            return R(result, decimal)

        def percentage_3_3_func(x1,x2,x3,y1,y2,y3, decimal):
            a = x1 + x2 + x3
            b = y1 + y2 + y3
            return percentage_1_1_func(a,b, decimal)

        def pf_1_1_func(p,q, decimal):
            s = (p**2 + q**2)**0.5
            result = p/s if abs(s)>1e-4 else 0
            return R(result, decimal)

        def pf_3_3_func(pa,pb,pc,qa,qb,qc, decimal):
            p = pa + pb + pc
            q = qa + qb + qc
            return pf_1_1_func(p,q, decimal)

        # Update nodes
        for bus_id, values in self.power_model.bus.iterrows():
            node = self.power_nodes_inverted[bus_id]
            if node in self.node_results:
                node_result = self.node_results[node]
            else:
                node_result = dict()
                self.node_results[node] = node_result

            if runpp_3ph:
                table = getattr(self.power_model, 'res_bus_3ph')
            else:
                table = getattr(self.power_model, 'res_bus')
            result = table.loc[bus_id]
            origins = self.voltage_origins.get(constants.POWER_MODEL_POWERFLOW, dict()).get(bus_id, [])

            def delv(column):
                # Voltage drop from the origin of the voltage zone, % of the nominal voltage
                ref = [table.at[origin, column] for origin in origins]
                ref = [v for v in ref if v == v]
                return (max(ref) if ref else 1) * 100 - result[column] * 100

            if runpp_3ph:
                node_result['vm_a_pu'] = get_field_dict('str', 'Va', 'pu < deg',
                                        str(round(result['vm_a_pu'],4)) + ' < ' + str(round(result['va_a_degree'], 2)))
                node_result['vm_b_pu'] = get_field_dict('str', 'Vb', 'pu < deg',
                                        str(round(result['vm_b_pu'],4)) + ' < ' + str(round(result['va_b_degree'], 2)))
                node_result['vm_c_pu'] = get_field_dict('str', 'Vc', 'pu < deg',
                                        str(round(result['vm_c_pu'],4)) + ' < ' + str(round(result['va_c_degree'], 2)))
                delv_a, delv_b, delv_c = delv('vm_a_pu'), delv('vm_b_pu'), delv('vm_c_pu')
                node_result['delv_perc_max'] = get_field_dict(
                    'float', 'ΔV', '%', max(delv_a, delv_b, delv_c), decimal=2)
                node_result['delv_perc_a'] = get_field_dict(
                    'float', 'ΔVa', '%', delv_a, decimal=2)
                node_result['delv_perc_b'] = get_field_dict(
                    'float', 'ΔVb', '%', delv_b, decimal=2)
                node_result['delv_perc_c'] = get_field_dict(
                    'float', 'ΔVc', '%', delv_c, decimal=2)
                node_result['unbalance_perc'] = get_field_dict(
                    'float', 'Voltage unbalance', '%', result['unbalance_percent'], decimal=2)
            else:
                node_result['vm_pu'] = get_field_dict('str', 'V', 'pu < deg',
                                        str(round(result['vm_pu'],4)) + ' < ' + str(round(result['va_degree'], 2)))
                node_result['delv_perc_max'] = get_field_dict(
                    'float', 'ΔV', '%', delv('vm_pu'), decimal=2)

        # Update elements
        for e_code, element in self.base_elements.items():
            if e_code in self.power_elements:
                # Create/get element dict
                if e_code in self.element_results:
                    element_result = self.element_results[e_code]
                else:
                    element_result = dict()
                    self.element_results[e_code] = element_result
                (elementcode, element_id) = self.power_elements[e_code]

                # Get result table
                if elementcode != 'switch':  # Remove elements without results
                    if runpp_3ph:
                        result = getattr(self.power_model, 'res_' +
                                        elementcode + '_3ph').loc[element_id]
                    else:
                        result = getattr(self.power_model, 'res_' +
                                        elementcode).loc[element_id]

                # Populate element results
                if runpp_3ph:
                    if elementcode in ['load', 'sgen', 'storage']:
                        element_result['p_mw'] = get_field_dict(
                            'float', 'P', 'MW', R(result['p_mw'],4))
                        element_result['q_mvar'] = get_field_dict(
                            'float', 'Q', 'MVAr', R(result['q_mvar'],4))
                        element_result['pf'] = get_field_dict(
                            'float', 'PF', '',
                            pf_1_1_func(result['p_mw'], result['q_mvar'], 2))
                    elif elementcode in ['ext_grid', 'asymmetric_load', 'asymmetric_sgen']:
                        element_result['p_mw'] = get_field_dict('float', 'P', 'MW',
                            sum_func(result['p_a_mw'], result['p_b_mw'], result['p_c_mw'], 4))
                        element_result['pf'] = get_field_dict('float', 'PF', '',
                            pf_3_3_func(result['p_a_mw'], result['p_b_mw'], result['p_c_mw'],
                                        result['q_a_mvar'], result['q_b_mvar'], result['q_c_mvar'], 2))
                        element_result['p_a_mw'] = get_field_dict(
                            'float', 'Pa', 'MW', R(result['p_a_mw'],4))
                        element_result['p_b_mw'] = get_field_dict(
                            'float', 'Pb', 'MW', R(result['p_b_mw'],4))
                        element_result['p_c_mw'] = get_field_dict(
                            'float', 'Pc', 'MW', R(result['p_c_mw'],4))
                    elif elementcode == 'trafo':
                        element_result['p_hv_mw'] = get_field_dict('float', 'P', 'MW',
                            sum_func(result['p_a_hv_mw'], result['p_b_hv_mw'], result['p_c_hv_mw'], 4))
                        element_result['pf'] = get_field_dict('float', 'PF', '',
                            pf_3_3_func(result['p_a_hv_mw'], result['p_b_hv_mw'], result['p_c_hv_mw'],
                                        result['q_a_hv_mvar'], result['q_b_hv_mvar'], result['q_c_hv_mvar'], 2))
                        element_result['loading_percent_max'] = get_field_dict(
                            'float', '% Loading', '%', R(result['loading_percent'], 1))
                        element_result['pl_mw_max'] = get_field_dict(
                            'float', 'P loss', 'MW',
                            sum_func(result['pl_a_mw'], result['pl_b_mw'], result['pl_c_mw'], 5))
                    elif elementcode == 'trafo3w':
                        element_result['p_hv_mw'] = get_field_dict(
                            'float', 'P HV', 'MW', R(result['p_hv_mw'], 4))
                        element_result['q_hv_mvar'] = get_field_dict(
                            'float', 'Q HV', 'MVAr', R(result['q_hv_mvar'], 4))
                        element_result['p_mv_mw'] = get_field_dict(
                            'float', 'P MV', 'MW', R(result['p_mv_mw'], 4))
                        element_result['q_mv_mvar'] = get_field_dict(
                            'float', 'Q MV', 'MVAr', R(result['q_mv_mvar'], 4))
                        element_result['p_lv_mw'] = get_field_dict(
                            'float', 'P LV', 'MW', R(result['p_lv_mw'], 4))
                        element_result['q_lv_mvar'] = get_field_dict(
                            'float', 'Q LV', 'MVAr', R(result['q_lv_mvar'], 4))
                        element_result['loading_percent_max'] = get_field_dict(
                            'float', '% Loading', '%', R(result['loading_percent'], 1))
                        element_result['pl_mw_max'] = get_field_dict(
                            'float', 'P loss', 'MW', R(result['pl_mw'], 5))
                    elif elementcode in ['line']:
                        element_result['p_from_mw'] = get_field_dict('float', 'P', 'MW',
                            sum_func(result['p_a_from_mw'], result['p_b_from_mw'], result['p_c_from_mw'], 4))
                        element_result['q_from_mvar'] = get_field_dict('float', 'Q', 'MVAr',
                            sum_func(result['q_a_from_mvar'], result['q_b_from_mvar'], result['q_c_from_mvar'], 4))
                        element_result['pf'] = get_field_dict('float', 'PF', '',
                            pf_3_3_func(result['p_a_from_mw'], result['p_b_from_mw'], result['p_c_from_mw'],
                                        result['q_a_from_mvar'], result['q_b_from_mvar'], result['q_c_from_mvar'], 2))
                        element_result['p_a_from_mw'] = get_field_dict(
                            'float', 'Pa', 'MW', R(result['p_a_from_mw'],4))
                        element_result['p_b_from_mw'] = get_field_dict(
                            'float', 'Pb', 'MW', R(result['p_b_from_mw'],4))
                        element_result['p_c_from_mw'] = get_field_dict(
                            'float', 'Pc', 'MW', R(result['p_c_from_mw'],4))
                        element_result['loading_percent_max'] = get_field_dict(
                            'float', '% Loading', '%', R(result['loading_percent'], 1))
                        element_result['pl_mw_max'] = get_field_dict(
                            'float', 'P loss', 'MW',
                            sum_func(result['pl_a_mw'], result['pl_b_mw'], result['pl_c_mw'], 5))
                        element_result['pl_perc_max'] = get_field_dict('float', '% P Loss', '%',
                            percentage_3_3_func(result['pl_a_mw'], result['pl_b_mw'], result['pl_c_mw'],
                                                result['p_a_from_mw'], result['p_b_from_mw'], result['p_c_from_mw'], 2))
                        # Phase and neutral currents, all parallel circuits
                        # (ADR 0040; i_n_ka is the larger of the two ends)
                        element_result['i_ka_max'] = get_field_dict('float', 'I (max phase)', 'kA',
                            R(max(result['i_a_ka'], result['i_b_ka'], result['i_c_ka']), 4))
                        element_result['i_n_ka_max'] = get_field_dict('float', 'IN', 'kA',
                            R(result['i_n_ka'], 4))
                else:
                    if elementcode in ['ext_grid', 'load', 'sgen', 'shunt', 'ward', 'xward', 'storage']:
                        element_result['p_mw'] = get_field_dict(
                            'float', 'P', 'MW', R(result['p_mw'],4))
                        element_result['q_mvar'] = get_field_dict(
                            'float', 'Q', 'MVAr', R(result['q_mvar'],4))
                        element_result['pf'] = get_field_dict(
                            'float', 'PF', '',
                            pf_1_1_func(result['p_mw'], result['q_mvar'], 2))
                    elif elementcode == 'trafo':
                        element_result['p_hv_mw'] = get_field_dict(
                            'float', 'P', 'MW', R(result['p_hv_mw'], 4))
                        element_result['q_hv_mvar'] = get_field_dict(
                            'float', 'Q', 'MVAr', R(result['q_hv_mvar'], 4))
                        element_result['loading_percent_max'] = get_field_dict(
                            'float', '% Loading', '%', R(result['loading_percent'], 1))
                        element_result['pl_mw_max'] = get_field_dict(
                            'float', 'P loss', 'MW', R(result['pl_mw'], 5))
                    elif elementcode == 'trafo3w':
                        element_result['p_hv_mw'] = get_field_dict(
                            'float', 'P HV', 'MW', R(result['p_hv_mw'], 4))
                        element_result['q_hv_mvar'] = get_field_dict(
                            'float', 'Q HV', 'MVAr', R(result['q_hv_mvar'], 4))
                        element_result['p_mv_mw'] = get_field_dict(
                            'float', 'P MV', 'MW', R(result['p_mv_mw'], 4))
                        element_result['q_mv_mvar'] = get_field_dict(
                            'float', 'Q MV', 'MVAr', R(result['q_mv_mvar'], 4))
                        element_result['p_lv_mw'] = get_field_dict(
                            'float', 'P LV', 'MW', R(result['p_lv_mw'], 4))
                        element_result['q_lv_mvar'] = get_field_dict(
                            'float', 'Q LV', 'MVAr', R(result['q_lv_mvar'], 4))
                        element_result['loading_percent_max'] = get_field_dict(
                            'float', '% Loading', '%', R(result['loading_percent'], 1))
                        element_result['pl_mw_max'] = get_field_dict(
                            'float', 'P loss', 'MW', R(result['pl_mw'], 5))
                    elif elementcode == 'gen':
                        element_result['p_mw'] = get_field_dict(
                            'float', 'P', 'MW', R(result['p_mw'], 4))
                        element_result['q_mvar'] = get_field_dict(
                            'float', 'Q', 'MVAr', R(result['q_mvar'], 4))
                        element_result['pf'] = get_field_dict(
                            'float', 'PF', '',
                            pf_1_1_func(result['p_mw'], result['q_mvar'], 2))
                        element_result['vm_pu'] = get_field_dict(
                            'float', 'V', 'pu', R(result['vm_pu'], 2))
                        element_result['va_degree'] = get_field_dict(
                            'float', 'V angle', 'degree', R(result['va_degree'], 1))
                    elif elementcode in ['impedance', 'dcline']:
                        element_result['p_from_mw'] = get_field_dict(
                            'float', 'P', 'MW', R(result['p_from_mw'], 4))
                        element_result['q_from_mvar'] = get_field_dict(
                            'float', 'Q', 'MVAr', R(result['q_from_mvar'], 4))
                        element_result['pl_mw'] = get_field_dict(
                            'float', 'P loss', 'MW', R(result['pl_mw'], 4))
                    elif elementcode in ['line']:
                        element_result['p_from_mw'] = get_field_dict(
                            'float', 'P', 'MW', R(result['p_from_mw'], 4))
                        element_result['q_from_mvar'] = get_field_dict(
                            'float', 'Q', 'MVAr', R(result['q_from_mvar'], 4))
                        element_result['pf'] = get_field_dict(
                            'float', 'PF', '',
                            pf_1_1_func(result['p_from_mw'], result['q_from_mvar'], 2))
                        element_result['loading_percent_max'] = get_field_dict(
                            'float', '% Loading', '%', R(result['loading_percent'], 1))
                        element_result['pl_mw_max'] = get_field_dict(
                            'float', 'P loss', 'MW', R(result['pl_mw'], 5))
                        element_result['pl_perc_max'] = get_field_dict(
                            'float', '% P Loss', '%',
                            percentage_1_1_func(result['pl_mw'], result['p_from_mw'], 2))
                        element_result['delv_max'] = get_field_dict(
                            'float', 'ΔV', '%',
                            delv_func(result['vm_from_pu'], result['vm_to_pu'],
                                      result['va_from_degree'], result['va_to_degree'], 2))

        log.info('PandaPowerModel - run_powerflow - calculation run')

    def run_powerflow_timeseries(self, runpp_3ph=False):
        """Run power flow time series simulation"""

        sgens = self.power_model.sgen.to_dict(orient='records')
        asymmetric_sgens = self.power_model.asymmetric_sgen.to_dict(orient='records')
        loads = self.power_model.load.to_dict(orient='records')
        asymmetric_loads = self.power_model.asymmetric_load.to_dict(orient='records')
        dfdata_p = dict()
        dfdata_q = dict()
        dfdata_pa = dict()
        dfdata_pb = dict()
        dfdata_pc = dict()
        dfdata_qa = dict()
        dfdata_qb = dict()
        dfdata_qc = dict()
        n_ts = 24

        # Sgen controller
        for gen_index, values in enumerate(sgens):
            col_p = []
            col_q = []
            dfdata_p[gen_index] = col_p
            dfdata_q[gen_index] = col_q
            p_mw = values['p_mw']
            q_mvar = values['q_mvar']
            e_code = self.power_elements_inverted['sgen', gen_index]
            graph_uid = self.base_elements[e_code].fields['load_profile']['value']
            if graph_uid not in self.loadprofiles:
                graph_uid = list(self.loadprofiles.keys())[0]
            load_profile = self.loadprofiles[graph_uid][1][0]
            load_profile_func = GraphModel(load_profile).get_value_func()
            for time_index in range(n_ts):
                col_p.append(load_profile_func(time_index)*p_mw)
                col_q.append(load_profile_func(time_index)*q_mvar)
        df_p = pd.DataFrame(data=dfdata_p, index=list(
            range(n_ts)), columns=self.power_model.sgen.index)
        df_q = pd.DataFrame(data=dfdata_q, index=list(
            range(n_ts)), columns=self.power_model.sgen.index)
        ds_p = DFData(df_p)
        ds_q = DFData(df_q)
        const_sgen_p = control.ConstControl(self.power_model, element='sgen', element_index=self.power_model.sgen.index,
                                            variable='p_mw', data_source=ds_p, profile_name=self.power_model.sgen.index)
        const_sgen_q = control.ConstControl(self.power_model, element='sgen', element_index=self.power_model.sgen.index,
                                            variable='q_mvar', data_source=ds_q, profile_name=self.power_model.sgen.index)

        # Asymetric Sgen controller
        for gen_index, values in enumerate(asymmetric_sgens):
            col_pa = []
            col_pb = []
            col_pc = []
            col_qa = []
            col_qb = []
            col_qc = []
            dfdata_pa[gen_index] = col_pa
            dfdata_pb[gen_index] = col_pb
            dfdata_pc[gen_index] = col_pc
            dfdata_qa[gen_index] = col_qa
            dfdata_qb[gen_index] = col_qb
            dfdata_qc[gen_index] = col_qc
            pa_mw = values['p_a_mw']
            pb_mw = values['p_b_mw']
            pc_mw = values['p_c_mw']
            qa_mvar = values['q_a_mvar']
            qb_mvar = values['q_b_mvar']
            qc_mvar = values['q_c_mvar']
            e_code = self.power_elements_inverted['asymmetric_sgen', gen_index]
            graph_uid = self.base_elements[e_code].fields['load_profile']['value']
            if graph_uid not in self.loadprofiles:
                graph_uid = list(self.loadprofiles.keys())[0]
            load_profile = self.loadprofiles[graph_uid][1][0]
            load_profile_func = GraphModel(load_profile).get_value_func()
            for time_index in range(n_ts):
                col_pa.append(load_profile_func(time_index)*pa_mw)
                col_pb.append(load_profile_func(time_index)*pb_mw)
                col_pc.append(load_profile_func(time_index)*pc_mw)
                col_qa.append(load_profile_func(time_index)*qa_mvar)
                col_qb.append(load_profile_func(time_index)*qb_mvar)
                col_qc.append(load_profile_func(time_index)*qc_mvar)
        df_pa = pd.DataFrame(data=dfdata_pa, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_sgen.index)
        df_pb = pd.DataFrame(data=dfdata_pb, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_sgen.index)
        df_pc = pd.DataFrame(data=dfdata_pc, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_sgen.index)
        df_qa = pd.DataFrame(data=dfdata_qa, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_sgen.index)
        df_qb = pd.DataFrame(data=dfdata_qb, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_sgen.index)
        df_qc = pd.DataFrame(data=dfdata_qc, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_sgen.index)
        ds_pa = DFData(df_pa)
        ds_pb = DFData(df_pb)
        ds_pc = DFData(df_pc)
        ds_qa = DFData(df_qa)
        ds_qb = DFData(df_qb)
        ds_qc = DFData(df_qc)
        const_asgen_pa = control.ConstControl(self.power_model, element='asymmetric_sgen',
                                            element_index=self.power_model.asymmetric_sgen.index,
                                            variable='p_a_mw', data_source=ds_pa,
                                            profile_name=self.power_model.asymmetric_sgen.index)
        const_asgen_pb = control.ConstControl(self.power_model, element='asymmetric_sgen',
                                            element_index=self.power_model.asymmetric_sgen.index,
                                            variable='p_b_mw', data_source=ds_pb,
                                            profile_name=self.power_model.asymmetric_sgen.index)
        const_asgen_pc = control.ConstControl(self.power_model, element='asymmetric_sgen',
                                            element_index=self.power_model.asymmetric_sgen.index,
                                            variable='p_c_mw', data_source=ds_pc,
                                            profile_name=self.power_model.asymmetric_sgen.index)
        const_asgen_qa = control.ConstControl(self.power_model, element='asymmetric_sgen',
                                            element_index=self.power_model.asymmetric_sgen.index,
                                            variable='q_a_mvar', data_source=ds_qa,
                                            profile_name=self.power_model.asymmetric_sgen.index)
        const_asgen_qb = control.ConstControl(self.power_model, element='asymmetric_sgen',
                                            element_index=self.power_model.asymmetric_sgen.index,
                                            variable='q_b_mvar', data_source=ds_qb,
                                            profile_name=self.power_model.asymmetric_sgen.index)
        const_asgen_qc = control.ConstControl(self.power_model, element='asymmetric_sgen',
                                            element_index=self.power_model.asymmetric_sgen.index,
                                            variable='q_c_mvar', data_source=ds_qc,
                                            profile_name=self.power_model.asymmetric_sgen.index)
        # Load controller
        for load_index, values in enumerate(loads):
            col_p = []
            col_q = []
            dfdata_p[load_index] = col_p
            dfdata_q[load_index] = col_q
            p_mw = values['p_mw']
            q_mvar = values['q_mvar']
            e_code = self.power_elements_inverted['load', load_index]
            graph_uid = self.base_elements[e_code].fields['load_profile']['value']
            if graph_uid not in self.loadprofiles:
                graph_uid = list(self.loadprofiles.keys())[0]
            load_profile = self.loadprofiles[graph_uid][1][0]
            load_profile_func = GraphModel(load_profile).get_value_func()
            for time_index in range(n_ts):
                col_p.append(load_profile_func(time_index)*p_mw)
                col_q.append(load_profile_func(time_index)*q_mvar)
        df_p = pd.DataFrame(data=dfdata_p, index=list(
            range(n_ts)), columns=self.power_model.load.index)
        df_q = pd.DataFrame(data=dfdata_q, index=list(
            range(n_ts)), columns=self.power_model.load.index)
        ds_p = DFData(df_p)
        ds_q = DFData(df_q)
        const_load_p = control.ConstControl(self.power_model, element='load', element_index=self.power_model.load.index,
                                            variable='p_mw', data_source=ds_p, profile_name=self.power_model.load.index)
        const_load_q = control.ConstControl(self.power_model, element='load', element_index=self.power_model.load.index,
                                            variable='q_mvar', data_source=ds_q, profile_name=self.power_model.load.index)

        # Asymmetric Load controller
        for load_index, values in enumerate(asymmetric_loads):
            col_pa = []
            col_pb = []
            col_pc = []
            col_qa = []
            col_qb = []
            col_qc = []
            dfdata_pa[load_index] = col_pa
            dfdata_pb[load_index] = col_pb
            dfdata_pc[load_index] = col_pc
            dfdata_qa[load_index] = col_qa
            dfdata_qb[load_index] = col_qb
            dfdata_qc[load_index] = col_qc
            pa_mw = values['p_a_mw']
            pb_mw = values['p_b_mw']
            pc_mw = values['p_c_mw']
            qa_mvar = values['q_a_mvar']
            qb_mvar = values['q_b_mvar']
            qc_mvar = values['q_c_mvar']
            e_code = self.power_elements_inverted['asymmetric_load', load_index]
            graph_uid = self.base_elements[e_code].fields['load_profile']['value']
            if graph_uid not in self.loadprofiles:
                graph_uid = list(self.loadprofiles.keys())[0]
            load_profile = self.loadprofiles[graph_uid][1][0]
            load_profile_func = GraphModel(load_profile).get_value_func()
            for time_index in range(n_ts):
                col_pa.append(load_profile_func(time_index)*pa_mw)
                col_pb.append(load_profile_func(time_index)*pb_mw)
                col_pc.append(load_profile_func(time_index)*pc_mw)
                col_qa.append(load_profile_func(time_index)*qa_mvar)
                col_qb.append(load_profile_func(time_index)*qb_mvar)
                col_qc.append(load_profile_func(time_index)*qc_mvar)
        df_pa = pd.DataFrame(data=dfdata_pa, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_load.index)
        df_pb = pd.DataFrame(data=dfdata_pb, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_load.index)
        df_pc = pd.DataFrame(data=dfdata_pc, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_load.index)
        df_qa = pd.DataFrame(data=dfdata_qa, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_load.index)
        df_qb = pd.DataFrame(data=dfdata_qb, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_load.index)
        df_qc = pd.DataFrame(data=dfdata_qc, index=list(
            range(n_ts)), columns=self.power_model.asymmetric_load.index)
        ds_pa = DFData(df_pa)
        ds_pb = DFData(df_pb)
        ds_pc = DFData(df_pc)
        ds_qa = DFData(df_qa)
        ds_qb = DFData(df_qb)
        ds_qc = DFData(df_qc)
        const_load_pa = control.ConstControl(self.power_model, element='asymmetric_load',
                                            element_index=self.power_model.asymmetric_load.index,
                                            variable='p_a_mw', data_source=ds_pa,
                                            profile_name=self.power_model.asymmetric_load.index)
        const_load_pb = control.ConstControl(self.power_model, element='asymmetric_load',
                                            element_index=self.power_model.asymmetric_load.index,
                                            variable='p_b_mw', data_source=ds_pb,
                                            profile_name=self.power_model.asymmetric_load.index)
        const_load_pc = control.ConstControl(self.power_model, element='asymmetric_load',
                                            element_index=self.power_model.asymmetric_load.index,
                                            variable='p_c_mw', data_source=ds_pc,
                                            profile_name=self.power_model.asymmetric_load.index)
        const_load_qa = control.ConstControl(self.power_model, element='asymmetric_load',
                                            element_index=self.power_model.asymmetric_load.index,
                                            variable='q_a_mvar', data_source=ds_qa,
                                            profile_name=self.power_model.asymmetric_load.index)
        const_load_qb = control.ConstControl(self.power_model, element='asymmetric_load',
                                            element_index=self.power_model.asymmetric_load.index,
                                            variable='q_b_mvar', data_source=ds_qb,
                                            profile_name=self.power_model.asymmetric_load.index)
        const_load_qc = control.ConstControl(self.power_model, element='asymmetric_load',
                                            element_index=self.power_model.asymmetric_load.index,
                                            variable='q_c_mvar', data_source=ds_qc,
                                            profile_name=self.power_model.asymmetric_load.index)

        # Output writer
        # Elements
        time_steps = range(n_ts)
        log_variables = []
        if runpp_3ph:
            log_variables.append(('res_bus_3ph', 'vm_a_pu'))
            log_variables.append(('res_bus_3ph', 'vm_b_pu'))
            log_variables.append(('res_bus_3ph', 'vm_c_pu'))
        else:
            log_variables.append(('res_bus', 'vm_pu'))
        for e_code, element in self.base_elements.items():
            if e_code in self.power_elements:
                (elementcode, element_id) = self.power_elements[e_code]
                if runpp_3ph:
                    if elementcode in ['load', 'sgen', 'storage']:
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_mvar'))
                    elif elementcode in ['ext_grid', 'asymmetric_load', 'asymmetric_sgen']:
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_a_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_b_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_c_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_a_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_b_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_c_mvar'))
                    elif elementcode == 'trafo':
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_a_hv_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_a_hv_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_b_hv_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_b_hv_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_c_hv_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_c_hv_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_a_lv_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_a_lv_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_b_lv_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_b_lv_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_c_lv_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_c_lv_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'pl_a_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'ql_a_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'pl_b_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'ql_b_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'pl_c_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'ql_c_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'loading_percent'))
                    elif elementcode == 'trafo3w':
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_hv_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_hv_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_mv_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_mv_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_lv_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_lv_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'pl_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'ql_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'loading_percent'))
                    # elif elementcode in ['impedance',]:
                    #     log_variables.append(('res_'+elementcode, 'p_from_mw'))
                    #     log_variables.append(('res_'+elementcode, 'q_from_mvar'))
                    #     log_variables.append(('res_'+elementcode, 'p_to_mw'))
                    #     log_variables.append(('res_'+elementcode, 'q_to_mvar'))
                    #     log_variables.append(('res_'+elementcode, 'pl_mw'))
                    #     log_variables.append(('res_'+elementcode, 'ql_mvar'))
                    elif elementcode in ['line']:
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_a_from_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_a_from_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_a_to_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_a_to_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'pl_a_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'ql_a_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_b_from_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_b_from_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_b_to_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_b_to_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'pl_b_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'ql_b_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_c_from_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_c_from_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'p_c_to_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'q_c_to_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'pl_c_mw'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'ql_c_mvar'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'loading_percent'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'i_a_ka'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'i_b_ka'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'i_c_ka'))
                        log_variables.append(('res_'+elementcode+'_3ph', 'i_n_ka'))
                    # elif elementcode == 'gen':
                    #     log_variables.append(('res_'+elementcode, 'p_mw'))
                    #     log_variables.append(('res_'+elementcode, 'q_mvar'))
                    #     log_variables.append(('res_'+elementcode, 'vm_pu'))
                    #     log_variables.append(('res_'+elementcode, 'va_degree'))
                    # elif elementcode in ['dcline']:
                    #     log_variables.append(('res_'+elementcode, 'p_from_mw'))
                    #     log_variables.append(('res_'+elementcode, 'q_from_mvar'))
                    #     log_variables.append(('res_'+elementcode, 'p_to_mw'))
                    #     log_variables.append(('res_'+elementcode, 'q_to_mvar'))
                    #     log_variables.append(('res_'+elementcode, 'pl_mw'))
                    #     log_variables.append(('res_'+elementcode, 'ql_mvar'))
                else:
                    if elementcode in ['ext_grid', 'load', 'sgen', 'shunt', 'ward', 'xward', 'storage']:
                        log_variables.append(('res_'+elementcode, 'p_mw'))
                        log_variables.append(('res_'+elementcode, 'q_mvar'))
                    elif elementcode == 'trafo':
                        log_variables.append(('res_'+elementcode, 'p_hv_mw'))
                        log_variables.append(('res_'+elementcode, 'q_hv_mvar'))
                        log_variables.append(('res_'+elementcode, 'p_lv_mw'))
                        log_variables.append(('res_'+elementcode, 'q_lv_mvar'))
                        log_variables.append(('res_'+elementcode, 'pl_mw'))
                        log_variables.append(('res_'+elementcode, 'ql_mvar'))
                        log_variables.append(
                            ('res_'+elementcode, 'loading_percent'))
                    elif elementcode == 'trafo3w':
                        log_variables.append(('res_'+elementcode, 'p_hv_mw'))
                        log_variables.append(('res_'+elementcode, 'q_hv_mvar'))
                        log_variables.append(('res_'+elementcode, 'p_mv_mw'))
                        log_variables.append(('res_'+elementcode, 'q_mv_mvar'))
                        log_variables.append(('res_'+elementcode, 'p_lv_mw'))
                        log_variables.append(('res_'+elementcode, 'q_lv_mvar'))
                        log_variables.append(('res_'+elementcode, 'pl_mw'))
                        log_variables.append(('res_'+elementcode, 'ql_mvar'))
                        log_variables.append(
                            ('res_'+elementcode, 'loading_percent'))
                    elif elementcode == 'gen':
                        log_variables.append(('res_'+elementcode, 'p_mw'))
                        log_variables.append(('res_'+elementcode, 'q_mvar'))
                        log_variables.append(('res_'+elementcode, 'vm_pu'))
                        log_variables.append(('res_'+elementcode, 'va_degree'))
                    elif elementcode in ['impedance', 'dcline']:
                        log_variables.append(('res_'+elementcode, 'p_from_mw'))
                        log_variables.append(('res_'+elementcode, 'q_from_mvar'))
                        log_variables.append(('res_'+elementcode, 'p_to_mw'))
                        log_variables.append(('res_'+elementcode, 'q_to_mvar'))
                        log_variables.append(('res_'+elementcode, 'pl_mw'))
                        log_variables.append(('res_'+elementcode, 'ql_mvar'))
                    elif elementcode in ['line']:
                        log_variables.append(('res_'+elementcode, 'p_from_mw'))
                        log_variables.append(('res_'+elementcode, 'q_from_mvar'))
                        log_variables.append(('res_'+elementcode, 'p_to_mw'))
                        log_variables.append(('res_'+elementcode, 'q_to_mvar'))
                        log_variables.append(('res_'+elementcode, 'pl_mw'))
                        log_variables.append(('res_'+elementcode, 'ql_mvar'))
                        log_variables.append(('res_'+elementcode, 'loading_percent'))

        ow = OutputWriter(self.power_model, time_steps,
                          output_path=None, log_variables=log_variables)

        # Starting the timeseries simulation
        if runpp_3ph:
            timeseries.run_timeseries(self.power_model, time_steps=time_steps, run=pp.runpp_3ph)
        else:
            timeseries.run_timeseries(self.power_model, time_steps=time_steps)

        # Compile results

        def combine_graphdata(result, table, data, codes, combfunc, stat_fields=[]):
            codes_dict = dict()
            dst_code, element_id, caption, unit, decimal, modfunc = data
            for code in codes:
                values = []
                if runpp_3ph:
                    table_code = 'res_' + table + '_3ph.' + code
                else:
                    table_code = 'res_' + table + '.' + code
                for time_index in time_steps:
                    if modfunc:
                        value = modfunc(
                            ow.np_results[table_code][time_index][element_id], table_code, time_index)
                    else:
                        value = ow.np_results[table_code][time_index][element_id]
                    values.append(value)
                codes_dict[code] = values
            values_combined = combfunc(codes_dict)
            values_combined = list(np.round(values_combined, decimal))
            val_avg = round(sum(values_combined)/len(values_combined), decimal)
            val_max = round(max(values_combined), decimal)
            val_min = round(min(values_combined), decimal)
            delta = (val_max - val_min)*0.1
            ylimits = (val_min - delta, val_max + delta)
            title = '[{} | μ: {} | {}]'.format(val_min, val_avg, val_max)
            model = [{'mode': constants.GRAPH_DATATYPE_PROFILE,
                              'title': caption, 'xval': time_steps, 'yval': values_combined},]
            # Add combined graph
            graph_model = [title, model]
            result[dst_code] = get_field_dict(
                'graph', caption, unit, graph_model, decimal=decimal)
            result[dst_code]['graph_options'] = (
                constants.GRAPH_LOAD_TIME_LIMITS, ylimits, 'Time (Hr)', caption + ' (' + unit + ')', {})
            # Add stats
            if 'avg' in stat_fields:
                subcode = dst_code + '_max'
                subcaption = caption + ' (avg)'
                result[subcode] = get_field_dict(
                    'float', subcaption, unit, val_avg, decimal=decimal)
            if 'max' in stat_fields:
                subcode = dst_code + '_max'
                subcaption = caption + ' (max)'
                result[subcode] = get_field_dict(
                    'float', subcaption, unit, val_max, decimal=decimal)
            if 'min' in stat_fields:
                subcode = dst_code + '_max'
                subcaption = caption + ' (min)'
                result[subcode] = get_field_dict(
                    'float', subcaption, unit, val_min, decimal=decimal)

        def set_graphdata(result, table, data):
            model = []
            maintitle = ''
            maincaption = ''
            maincode = ''
            mainunit = ''
            ylimits_min = []
            ylimits_max = []
            for code, element_id, caption, unit, decimal, modfunc, modcode in data:
                values = []
                if runpp_3ph:
                    table_code = 'res_' + table + '_3ph.' + code
                else:
                    table_code = 'res_' + table + '.' + code
                for time_index in time_steps:
                    if modfunc:
                        value = modfunc(
                            ow.np_results[table_code][time_index][element_id], table_code, time_index)
                    else:
                        value = ow.np_results[table_code][time_index][element_id]
                    values.append(round(value, decimal))
                val_avg = round(sum(values)/len(values), decimal)
                val_max = round(max(values), decimal)
                val_min = round(min(values), decimal)
                delta = (val_max - val_min)*0.1
                title = caption + \
                    ': [{} | μ: {} | {}]'.format(
                        val_min, val_avg, val_max)
                ylimits_min.append(val_min - delta)
                ylimits_max.append(val_max + delta)

                model.append({'mode': constants.GRAPH_DATATYPE_PROFILE,
                              'title': caption, 'xval': time_steps, 'yval': values})
                maintitle += title + '\n'
                maincaption += caption + ', '
                mainunit += unit + ', '
                maincode += modcode + ','

            maintitle = maintitle.strip('\n') if len(
                data) > 1 else '[{} | μ: {} | {}]'.format(val_min, val_avg, val_max)
            maincaption = maincaption.strip(', ')
            mainunit = mainunit.strip(', ')
            maincode = maincode.strip(',')
            ylimits = (min(ylimits_min), max(ylimits_max), 0.1)
            graph_model = [maintitle, model]
            result[maincode] = get_field_dict(
                'graph', maincaption, mainunit, graph_model, decimal=decimal)
            result[maincode]['graph_options'] = (
                constants.GRAPH_LOAD_TIME_LIMITS, ylimits, 'Time (Hr)', maincaption + ' (' + mainunit + ')', {})

        def set_graph_data_stats(result, table, data, fields=['avg']):
            model = []
            for (code, element_id, caption, unit, decimal, modfunc, modcode) in data:
                values = []
                if runpp_3ph:
                    table_code = 'res_' + table + '_3ph.' + code
                else:
                    table_code = 'res_' + table + '.' + code
                for time_index in time_steps:
                    if modfunc:
                        value = modfunc(
                            ow.np_results[table_code][time_index][element_id], table_code, time_index)
                    else:
                        value = ow.np_results[table_code][time_index][element_id]
                    values.append(value)

                if 'avg' in fields:
                    val_avg = round(sum(values)/len(values), decimal)
                    subcode = modcode + '_max'
                    subcaption = caption + ' (avg)'
                    result[subcode] = get_field_dict(
                        'float', subcaption, unit, val_avg, decimal=decimal)
                if 'max' in fields:
                    val_max = round(max(values), decimal)
                    subcode = modcode + '_max'
                    subcaption = caption + ' (max)'
                    result[subcode] = get_field_dict(
                        'float', subcaption, unit, val_max, decimal=decimal)
                if 'min' in fields:
                    val_min = round(min(values), decimal)
                    subcode = modcode + '_max'
                    subcaption = caption + ' (min)'
                    result[subcode] = get_field_dict(
                        'float', subcaption, unit, val_min, decimal=decimal)

        origins_pf = self.voltage_origins.get(constants.POWER_MODEL_POWERFLOW, dict())

        def delv_func(bus):
            # Voltage drop from the origin of the voltage zone (audit L7)
            origins = origins_pf.get(bus, [])
            def func(x, table_code, time_index):
                ref = [ow.np_results[table_code][time_index][origin] for origin in origins]
                ref = [v for v in ref if v == v]
                return (max(ref) if ref else 1)*100 - x*100
            return func

        def signed_maxfunc(value_dict):
            values_arr = np.array(list(value_dict.values()))
            return list(np.max(values_arr, axis=0))

        def maxfunc(value_dict):
            values_arr = np.array(list(value_dict.values()))
            result = np.max(np.abs(values_arr), axis=0)
            return list(result)

        def sumfunc(value_dict):
            values_arr = np.array(list(value_dict.values()))
            result = np.sum(values_arr, axis=0)
            return list(result)

        def percentage_1_1_func(value_dict):
            values = np.array(list(value_dict.values()))
            values1 = values[0:1,:]
            values2 = values[1:2,:]
            a = np.sum(values1, axis=0)
            b = np.sum(values2, axis=0)
            result = np.divide(a, b, out=np.zeros_like(a), where=(np.abs(b)>1e-8))*100
            return list(result)

        def percentage_3_3_func(value_dict):
            values = np.array(list(value_dict.values()))
            values1 = values[0:3,:]
            values2 = values[3:6,:]
            a = np.sum(values1, axis=0)
            b = np.sum(values2, axis=0)
            result = np.divide(a, b, out=np.zeros_like(a), where=(np.abs(b)>1e-8))*100
            return list(result)

        def pf_1_1_func(value_dict):
            values = np.array(list(value_dict.values()))
            values1 = values[0,:]
            values2 = values[1,:]
            p = np.abs(values1)
            q = np.array(values2)
            s = np.sqrt(p**2 + q**2)
            result = np.divide(p, s, out=np.ones_like(p), where=(np.abs(s)>1e-8))
            return list(result)

        def pf_3_3_func(value_dict):
            values = np.array(list(value_dict.values()))
            values1 = values[0:3,:]
            values2 = values[3:6,:]
            p = np.abs(np.sum(values1, axis=0))
            q = np.sum(values2, axis=0)
            s = np.sqrt(p**2 + q**2)
            result = np.divide(p, s, out=np.ones_like(p), where=(np.abs(s)>1e-8))
            return list(result)

        # Update nodes
        for bus, node in self.power_nodes_inverted.items():
            if node in self.node_results:
                node_result = self.node_results[node]
            else:
                node_result = dict()
                self.node_results[node] = node_result

            if runpp_3ph:
                set_graphdata(node_result, 'bus', [
                        ['vm_a_pu', bus, 'ΔVa', '%', 2, delv_func(bus), 'delv_perc_a'],
                        ['vm_b_pu', bus, 'ΔVb', '%', 2, delv_func(bus), 'delv_perc_b'],
                        ['vm_c_pu', bus, 'ΔVc', '%', 2, delv_func(bus), 'delv_perc_c']])
                combine_graphdata(node_result, 'bus',
                    ['delv_perc', bus, 'ΔV', '%', 2, delv_func(bus)],
                    ['vm_a_pu', 'vm_b_pu', 'vm_c_pu'], signed_maxfunc, stat_fields=['max'])
            else:
                set_graphdata(node_result, 'bus', [
                    ['vm_pu', bus, 'ΔV', '%', 2, delv_func(bus), 'delv_perc']])
                set_graph_data_stats(node_result, 'bus', [
                    ['vm_pu', bus, 'ΔV', '%', 2, delv_func(bus), 'delv_perc']], fields=['max'])

        # Update elements
        for e_code, element in self.base_elements.items():

            if e_code in self.power_elements:
                # Create/get element dict
                if e_code in self.element_results:
                    element_result = self.element_results[e_code]
                else:
                    element_result = dict()
                    self.element_results[e_code] = element_result
                (elementcode, element_id) = self.power_elements[e_code]

                # Populate element results
                if runpp_3ph:
                    if elementcode in ['load', 'sgen', 'storage']:
                        set_graphdata(element_result, elementcode, [['p_mw', element_id, 'P', 'MW', 4, None, 'p_mw'],
                                                                    ['q_mvar', element_id, 'Q', 'MVAr', 4, None, 'q_mvar']])
                        combine_graphdata(element_result, elementcode, ['pf', element_id, 'PF', '', 2, None],
                            ['p_mw', 'q_mvar'], pf_1_1_func)
                    elif elementcode in ['ext_grid', 'asymmetric_load', 'asymmetric_sgen']:
                        combine_graphdata(element_result, elementcode, ['p_mw', element_id, 'P', 'MW', 4, None],
                            ['p_a_mw', 'p_b_mw', 'p_c_mw'], sumfunc, stat_fields=['avg', 'max'])
                        combine_graphdata(element_result, elementcode, ['pf', element_id, 'PF', '', 2, None],
                            ['p_a_mw', 'p_b_mw', 'p_c_mw', 'q_a_mvar', 'q_b_mvar', 'q_c_mvar'], pf_3_3_func, stat_fields=['avg', 'min'])
                        set_graphdata(element_result, elementcode, [['p_a_mw', element_id, 'Pa', 'MW', 4, None, 'p_a_mw'],
                                                                    ['p_b_mw', element_id, 'Pb', 'MW', 4, None, 'p_b_mw'],
                                                                    ['p_c_mw', element_id, 'Pc', 'MW', 4, None, 'p_c_mw']])
                    elif elementcode == 'trafo':
                        combine_graphdata(element_result, elementcode, ['p_hv_mw', element_id, 'P', 'MW', 4, None],
                            ['p_a_hv_mw', 'p_b_hv_mw', 'p_c_hv_mw'], sumfunc, stat_fields=['avg', 'max'])
                        combine_graphdata(element_result, elementcode, ['pf_hv', element_id, 'PF', '', 2, None],
                            ['p_a_hv_mw', 'p_b_hv_mw', 'p_c_hv_mw', 'q_a_hv_mvar', 'q_b_hv_mvar', 'q_c_hv_mvar'], pf_3_3_func, stat_fields=['avg', 'min'])
                        set_graphdata(element_result, elementcode, [['p_a_hv_mw', element_id, 'Pa', 'MW', 4, None, 'p_a_hv_mw'],
                                                                    ['p_b_hv_mw', element_id, 'Pb', 'MW', 4, None, 'p_b_hv_mw'],
                                                                    ['p_c_hv_mw', element_id, 'Pc', 'MW', 4, None, 'p_c_hv_mw']])
                        set_graphdata(element_result, elementcode, [
                                    ['loading_percent', element_id, '% Loading', '%', 1, None, 'loading_percent']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['loading_percent', element_id, '% Loading', '%', 1, None, 'loading_percent']], fields=['avg','max'])
                        combine_graphdata(element_result, elementcode, ['pl_mw', element_id, 'P Loss', 'MW', 5, None],
                            ['pl_a_mw', 'pl_b_mw', 'pl_c_mw'], sumfunc, stat_fields=['max'])
                    elif elementcode == 'trafo3w':
                        set_graphdata(element_result, elementcode, [['p_hv_mw', element_id, 'P HV', 'MW', 4, None, 'p_hv_mw'],
                                                                    ['q_hv_mvar', element_id, 'Q HV', 'MVAr', 4, None, 'q_hv_mvar']])
                        set_graphdata(element_result, elementcode, [['p_mv_mw', element_id, 'P MV', 'MW', 4, None, 'p_mv_mw'],
                                                                    ['q_mv_mvar', element_id, 'Q MV', 'MVAr', 4, None, 'q_mv_mvar']])
                        set_graphdata(element_result, elementcode, [['p_lv_mw', element_id, 'P LV', 'MW', 4, None, 'p_lv_mw'],
                                                                    ['q_lv_mvar', element_id, 'Q LV', 'MVAr', 4, None, 'q_lv_mvar']])
                        set_graphdata(element_result, elementcode, [
                                    ['loading_percent', element_id, '% Loading', '%', 1, None, 'loading_percent']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['loading_percent', element_id, '% Loading', '%', 1, None, 'loading_percent']], fields=['max'])
                        set_graphdata(element_result, elementcode, [['pl_mw', element_id, 'P loss', 'MW', 5, None, 'pl_mw']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['pl_mw', element_id, 'P Loss', 'MW', 5, None, 'pl_mw']], fields=['max'])
                    # elif elementcode == 'gen':
                    #     set_graphdata(element_result, elementcode, [['p_mw', element_id, 'P', 'MW', 4, None, 'p_mw'],
                    #                                                 ['q_mvar', element_id, 'Q', 'MVAr', 4, None, 'q_mvar']])
                    #     combine_graphdata(element_result, elementcode, ['pf', element_id, 'PF', '', 2, None],
                    #         ['p_mw', 'q_mvar'], pf_1_1_func)
                    #     set_graphdata(element_result, elementcode, [
                    #                 ['vm_pu', element_id, 'V', 'pu', 3, None, 'vm_pu']])
                    #     set_graphdata(element_result, elementcode, [
                    #                 ['va_degree', element_id, 'V angle', 'degree', 1, None, 'va_degree']])
                    # elif elementcode in ['impedance', 'dcline']:
                    #     set_graphdata(element_result, elementcode, [['p_from_mw', element_id, 'P', 'MW', 4, None, 'p_from_mw']])
                    #     set_graphdata(element_result, elementcode, [['pl_mw', element_id, 'P loss', 'MW', 4, None, 'pl_mw']])
                    elif elementcode in ['line']:
                        combine_graphdata(element_result, elementcode, ['p_hv_mw', element_id, 'P', 'MW', 4, None],
                            ['p_a_from_mw', 'p_b_from_mw', 'p_c_from_mw'], sumfunc, stat_fields=['avg', 'max'])
                        combine_graphdata(element_result, elementcode, ['pf', element_id, 'PF', '', 2, None],
                            ['p_a_from_mw', 'p_b_from_mw', 'p_c_from_mw', 'q_a_from_mvar', 'q_b_from_mvar', 'q_c_from_mvar'], pf_3_3_func, stat_fields=['avg', 'min'])
                        set_graphdata(element_result, elementcode, [['p_a_from_mw', element_id, 'Pa', 'MW', 4, None, 'p_a_from_mw'],
                                                                    ['p_b_from_mw', element_id, 'Pb', 'MW', 4, None, 'p_b_from_mw'],
                                                                    ['p_c_from_mw', element_id, 'Pc', 'MW', 4, None, 'p_c_from_mw']])
                        set_graphdata(element_result, elementcode, [['loading_percent', element_id, '% Loading', '%', 1, None, 'loading_percent']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['loading_percent', element_id, '% Loading', '%', 1, None, 'loading_percent']], fields=['avg','max'])
                        combine_graphdata(element_result, elementcode, ['pl_mw', element_id, 'P Loss', 'MW', 5, None],
                            ['pl_a_mw', 'pl_b_mw', 'pl_c_mw'],
                            sumfunc, stat_fields=['max'])
                        combine_graphdata(element_result, elementcode, ['pl_perc', element_id, '% P Loss', '%', 2, None],
                            ['pl_a_mw', 'pl_b_mw', 'pl_c_mw', 'p_a_from_mw', 'p_b_from_mw', 'p_c_from_mw'],
                            percentage_3_3_func, stat_fields=['max'])
                        # Phase and neutral currents, maximum over the time steps (ADR 0040)
                        combine_graphdata(element_result, elementcode, ['i_ka', element_id, 'I (max phase)', 'kA', 4, None],
                            ['i_a_ka', 'i_b_ka', 'i_c_ka'], maxfunc, stat_fields=['max'])
                        set_graphdata(element_result, elementcode, [['i_n_ka', element_id, 'IN', 'kA', 4, None, 'i_n_ka']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['i_n_ka', element_id, 'IN', 'kA', 4, None, 'i_n_ka']], fields=['max'])
                else:
                    if elementcode in ['ext_grid', 'load', 'sgen', 'shunt', 'ward', 'xward', 'storage']:
                        set_graphdata(element_result, elementcode, [['p_mw', element_id, 'P', 'MW', 4, None, 'p_mw'],
                                                                    ['q_mvar', element_id, 'Q', 'MVAr', 4, None, 'q_mvar']])
                        combine_graphdata(element_result, elementcode, ['pf', element_id, 'PF', '', 2, None],
                            ['p_mw', 'q_mvar'], pf_1_1_func)
                    elif elementcode == 'trafo':
                        set_graphdata(element_result, elementcode, [['p_hv_mw', element_id, 'P', 'MW', 4, None, 'p_hv_mw'],
                                                                    ['q_hv_mvar', element_id, 'Q', 'MVAr', 4, None, 'q_hv_mvar']])
                        set_graphdata(element_result, elementcode, [
                                    ['loading_percent', element_id, '% Loading', '%', 1, None, 'loading_percent']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['loading_percent', element_id, '% Loading (max)', '%', 1, None, 'loading_percent']], fields=['max'])
                        set_graphdata(element_result, elementcode, [['pl_mw', element_id, 'P loss', 'MW', 5, None, 'pl_mw']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['pl_mw', element_id, 'P Loss', 'MW', 5, None, 'pl_mw']], fields=['max'])
                    elif elementcode == 'trafo3w':
                        set_graphdata(element_result, elementcode, [['p_hv_mw', element_id, 'P HV', 'MW', 4, None, 'p_hv_mw'],
                                                                    ['q_hv_mvar', element_id, 'Q HV', 'MVAr', 4, None, 'q_hv_mvar']])
                        set_graphdata(element_result, elementcode, [['p_mv_mw', element_id, 'P MV', 'MW', 4, None, 'p_mv_mw'],
                                                                    ['q_mv_mvar', element_id, 'Q MV', 'MVAr', 4, None, 'q_mv_mvar']])
                        set_graphdata(element_result, elementcode, [['p_lv_mw', element_id, 'P LV', 'MW', 4, None, 'p_lv_mw'],
                                                                    ['q_lv_mvar', element_id, 'Q LV', 'MVAr', 4, None, 'q_lv_mvar']])
                        set_graphdata(element_result, elementcode, [
                                    ['loading_percent', element_id, '% Loading', '%', 1, None, 'loading_percent']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['loading_percent', element_id, '% Loading (max)', '%', 1, None, 'loading_percent']], fields=['max'])
                        set_graphdata(element_result, elementcode, [['pl_mw', element_id, 'P loss', 'MW', 5, None, 'pl_mw']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['pl_mw', element_id, 'P Loss', 'MW', 5, None, 'pl_mw']], fields=['max'])
                    elif elementcode == 'gen':
                        set_graphdata(element_result, elementcode, [['p_mw', element_id, 'P', 'MW', 4, None, 'p_mw'],
                                                                    ['q_mvar', element_id, 'Q', 'MVAr', 4, None, 'q_mvar']])
                        combine_graphdata(element_result, elementcode, ['pf', element_id, 'PF', '', 2, None],
                            ['p_mw', 'q_mvar'], pf_1_1_func)
                        set_graphdata(element_result, elementcode, [
                                    ['vm_pu', element_id, 'V', 'pu', 3, None, 'vm_pu']])
                        set_graphdata(element_result, elementcode, [
                                    ['va_degree', element_id, 'V angle', 'degree', 1, None, 'va_degree']])
                    elif elementcode in ['impedance', 'dcline']:
                        set_graphdata(element_result, elementcode, [['p_from_mw', element_id, 'P', 'MW', 4, None, 'p_from_mw']])
                        set_graphdata(element_result, elementcode, [['pl_mw', element_id, 'P loss', 'MW', 4, None, 'pl_mw']])
                    elif elementcode in ['line']:
                        set_graphdata(element_result, elementcode, [['p_from_mw', element_id, 'P', 'MW', 4, None, 'p_from_mw']])
                        combine_graphdata(element_result, elementcode, ['pf', element_id, 'PF', '', 2, None],
                            ['p_from_mw', 'q_from_mvar'], pf_1_1_func)
                        set_graphdata(element_result, elementcode, [
                                    ['loading_percent', element_id, '% Loading', '%', 1, None, 'loading_percent']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['loading_percent', element_id, '% Loading (max)', '%', 1, None, 'loading_percent']], fields=['max'])
                        set_graphdata(element_result, elementcode, [
                                    ['pl_mw', element_id, 'P Loss', 'MW', 5, None, 'pl_mw']])
                        set_graph_data_stats(element_result, elementcode, [
                            ['pl_mw', element_id, 'P Loss', 'MW', 5, None, 'pl_mw']], fields=['max'])
                        combine_graphdata(element_result, elementcode, ['pl_perc', element_id, '% P Loss', '%', 2, None],
                            ['pl_mw', 'p_from_mw'], percentage_1_1_func, stat_fields=['max'])

        log.info('PandaPowerModel - run_powerflow - calculation run')

    def run_sym_sccalc(self, lv_tol_percent=6, r_fault_ohm=0.0, x_fault_ohm=0.0, show_impedances=False):
        """Run symmetric short circuit calculation"""

        # Line to line fault, minimum case: the lowest fault where no L-G
        # fault can occur (IT, 3-wire feeders, MV with high-impedance
        # earthing), used for Ik min of the protection devices (ADR 0059
        # addendum A2). Run first, so that res_bus_sc keeps the three phase
        # results of the runs below.
        sc.calc_sc(self.power_model_lf, fault='2ph', case='min', lv_tol_percent=lv_tol_percent,
                   check_connectivity=True, r_fault_ohm=r_fault_ohm, x_fault_ohm=x_fault_ohm)
        res_2ph_min = self.power_model_lf.res_bus_sc.to_dict()

        sc.calc_sc(self.power_model_lf, fault='3ph', case='max', lv_tol_percent=lv_tol_percent,
                   check_connectivity=True, r_fault_ohm=r_fault_ohm, x_fault_ohm=x_fault_ohm,
                   ip=True)
        res_3ph_max = self.power_model_lf.res_bus_sc.to_dict()
        sc.calc_sc(self.power_model_lf, fault='3ph', case='min', lv_tol_percent=lv_tol_percent,
                   check_connectivity=True, r_fault_ohm=r_fault_ohm, x_fault_ohm=x_fault_ohm,
                   ip=True)
        res_3ph_min = self.power_model_lf.res_bus_sc.to_dict()
        # Update nodes
        for bus in res_3ph_max['ikss_ka']:
            node = self.power_nodes_inverted[bus]
            if node in self.node_results:
                node_result = self.node_results[node]
            else:
                node_result = dict()
                self.node_results[node] = node_result

            if show_impedances:
                z_max = str(round(res_3ph_max['rk_ohm'][bus],4)) + ' + j' + str(round(res_3ph_max['xk_ohm'][bus],4))
                z_min = str(round(res_3ph_min['rk_ohm'][bus],4)) + ' + j' + str(round(res_3ph_min['xk_ohm'][bus],4))
                node_result['zk_ohm_max'] = get_field_dict('str', 'Z12 (sym, max)', 'Ohm', z_max)
                node_result['zk_ohm_min'] = get_field_dict('str', 'Z12 (sym, min)', 'Ohm', z_min)

            node_result['ikss_ka_3ph_max'] = get_field_dict(
                'float', 'Isc (sym, max)', 'kA', res_3ph_max['ikss_ka'][bus], decimal=2)
            node_result['ikss_ka_3ph_min'] = get_field_dict(
                'float', 'Isc (sym, min)', 'kA', res_3ph_min['ikss_ka'][bus], decimal=2)
            node_result['ipss_ka_3ph_max'] = get_field_dict(
                'float', 'Isc (pk, max)', 'kA', res_3ph_max['ip_ka'][bus], decimal=2)
            node_result['ikss_ka_2ph_min'] = get_field_dict(
                'float', 'Isc (L-L, min)', 'kA', res_2ph_min['ikss_ka'][bus], decimal=2)
        log.info('PandaPowerModel - run_sym_sccalc - calculation run')

    def run_linetoground_sccalc(self, lv_tol_percent=6, r_fault_ohm=0.0, x_fault_ohm=0.0, show_impedances=False,
                                soil_resistivity=100, default_earthing_system='TN-S'):
        """Run the line to earth short circuit calculation.

        pandapower's zero-sequence impedance at each node is corrected for
        the earth electrodes and return conductors with the return path model
        (ADR 0038, see ``returnpath``)."""
        # Step 1: pandapower's L-G results, maximum and minimum case. Generators
        # are given their own zero-sequence impedance first (ADR 0084)
        generators = generators_to_replace(self.network_model)
        net = earth_fault_network(self.power_model_gf,
                                  {row: self.base_elements[e_code] for row, e_code
                                   in self.earth_fault_generators.items() if e_code in generators},
                                  lambda vn_kv: voltage_factors(vn_kv, lv_tol_percent))
        sc.calc_sc(net, fault='1ph', case='max', lv_tol_percent=lv_tol_percent,
                   check_connectivity=True, r_fault_ohm=r_fault_ohm, x_fault_ohm=x_fault_ohm)
        res_1ph_max = net.res_bus_sc.to_dict()
        sc.calc_sc(net, fault='1ph', case='min', lv_tol_percent=lv_tol_percent,
                   check_connectivity=True, r_fault_ohm=r_fault_ohm, x_fault_ohm=x_fault_ohm)
        res_1ph_min = net.res_bus_sc.to_dict()
        # The results stay with power_model_gf, also when a copy of it was run
        if net is not self.power_model_gf:
            for table in [name for name in net.keys() if name.startswith('res_') and name.endswith('_sc')]:
                self.power_model_gf[table] = net[table]

        # Step 2: return path corrections of every node, kept for the earth
        # potential rise and IT second fault runs
        node_vn_kv = {}
        for bus in res_1ph_max['ikss_ka']:
            node = self.power_nodes_inverted[bus]
            field = self.node_results.get(node, {}).get('vn_kv')
            node_vn_kv[node] = field['value'] if field else None
        self.return_path = ReturnPathModel(self.network_model, self.f_hz, soil_resistivity, default_earthing_system)
        corrections = self.return_path.corrections(node_vn_kv)
        self.lg_min_impedances = dict()
        self.lg_corrections = corrections
        self.lg_fault_ka = dict()

        # Step 3: fault currents with the corrected Z0, added to the node results
        for bus in res_1ph_max['ikss_ka']:
            node = self.power_nodes_inverted[bus]
            if node in self.node_results:
                node_result = self.node_results[node]
            else:
                node_result = dict()
                self.node_results[node] = node_result
            vn_kv = node_result['vn_kv']['value']
            correction = corrections[node]

            # A node whose return path could not be solved gets no L-G fault
            # current, only the reason (ADR 0066 section 3). No value means no
            # check can pass on it.
            if correction.get('unsolved'):
                node_result['lg_return_path'] = get_field_dict('str', 'L-G return path', '', correction['basis'])
                node_result.pop('ikss_ka_1ph_max', None)
                node_result.pop('ikss_ka_1ph_min', None)
                continue

            def find_ikss(case='max'):
                c_max, c_min = voltage_factors(vn_kv, lv_tol_percent)
                if case == 'max':
                    res = res_1ph_max
                    c = c_max
                else:
                    res = res_1ph_min
                    c = c_min
                r1 = res['rk_ohm'][bus]
                x1 = res['xk_ohm'][bus]
                r0 = res['rk0_ohm'][bus] + correction[case].real
                x0 = res['xk0_ohm'][bus] + correction[case].imag
                z_eff = ((r1*2 + r0)**2 + (x1*2 + x0)**2)**0.5
                return c*vn_kv/((3**0.5)*z_eff)*3

            ikss_max = find_ikss('max')
            ikss_min = find_ikss('min')
            # A node with no earth return path, or in a zone fed only by
            # isolated neutrals, drives no earth-fault current (ADR 0043).
            # A node without supply (NaN) keeps pandapower's result.
            basis = correction['basis']
            if correction.get('no_return'):
                if math.isnan(ikss_max):
                    basis = None
                else:
                    ikss_max = ikss_min = 0.0
            self.lg_fault_ka[node] = ikss_max
            if vn_kv:
                self.lg_min_impedances[node] = (complex(res_1ph_min['rk_ohm'][bus], res_1ph_min['xk_ohm'][bus]),
                                                complex(res_1ph_min['rk0_ohm'][bus], res_1ph_min['xk0_ohm'][bus]),
                                                voltage_factors(vn_kv, lv_tol_percent)[1], vn_kv)

            if show_impedances:
                z_max = str(round(res_1ph_max['rk_ohm'][bus],4)) + ' + j' + str(round(res_1ph_max['xk_ohm'][bus],4))
                z_min = str(round(res_1ph_min['rk_ohm'][bus],4)) + ' + j' + str(round(res_1ph_min['xk_ohm'][bus],4))
                z0_max = str(round(res_1ph_max['rk0_ohm'][bus],4)) + ' + j' + str(round(res_1ph_max['xk0_ohm'][bus],4))
                z0_min = str(round(res_1ph_min['rk0_ohm'][bus],4)) + ' + j' + str(round(res_1ph_min['xk0_ohm'][bus],4))
                node_result['zk_ohm_1ph_max'] = get_field_dict('str', 'Z12 (L-G, max)', 'Ohm', z_max)
                node_result['zk_ohm_1ph_min'] = get_field_dict('str', 'Z12 (L-G, min)', 'Ohm', z_min)
                node_result['zk0_ohm_1ph_max'] = get_field_dict('str', 'Z0 (L-G, max)', 'Ohm', z0_max)
                node_result['zk0_ohm_1ph_min'] = get_field_dict('str', 'Z0 (L-G, min)', 'Ohm', z0_min)

            if basis:
                node_result['lg_return_path'] = get_field_dict('str', 'L-G return path', '', basis)
            node_result['ikss_ka_1ph_max'] = get_field_dict(
                'float', 'Isc (L-G, max)', 'kA', ikss_max, decimal=2)
            node_result['ikss_ka_1ph_min'] = get_field_dict(
                'float', 'Isc (L-G, min)', 'kA', ikss_min, decimal=2)

        # Step 4: faults onto return conductors connected at the source end only
        self.line_fault_ka = self.return_conductor_faults(res_1ph_max, res_1ph_min, corrections, lv_tol_percent)

        log.info('PandaPowerModel - run_linetoground_sccalc - calculation run')

    def return_conductor_faults(self, res_1ph_max, res_1ph_min, corrections, lv_tol_percent):
        """``{line ekey: (max, min)}``: L-G current (kA) of a fault from a
        phase onto the line's own return conductor at its far end, for the
        lines whose return conductor is connected at the source end only.

        For faults at the nodes such a conductor floats and the line counts
        as an earth return line. For a fault onto the conductor itself the
        current goes out on the phase and comes back on the conductor to
        the source end node A. This is the *open-end fault place* of the
        return path model (ADR 0066, replacing the closed form of ADR 0046):
        the loop is pandapower's loop at A plus the correction of the place.
        For a single radial feed that is the corrected loop at A plus the
        line's metallic loop. A line with no single source end (fed from
        both ends) gets no value."""
        network = self.network_model
        # Step 1: the source end node A (one node upstream, one downstream)
        lines = dict()
        for ekey, element in network.base_elements.items():
            if element.code not in constants.LINE_ELEMENT_CODES or not hasattr(element, 'return_bonding'):
                continue
            if element.return_bonding() != 'source':
                continue
            gnodes = network.element_nodes(ekey)
            if len(gnodes) != 2:
                continue
            try:
                upstream = network.topology.nodes_above(ekey) & set(gnodes)
            except Exception:
                continue
            if len(upstream) != 1:
                continue
            (node_a,) = upstream
            (node_b,) = set(gnodes) - upstream
            bus = self.power_nodes.get(node_a)
            if bus is None or bus not in res_1ph_max['ikss_ka'] or node_a not in corrections:
                continue
            vn_kv = self.node_results.get(node_a, {}).get('vn_kv', {}).get('value')
            if vn_kv:
                lines[ekey] = (node_a, node_b, bus, vn_kv)

        # Step 2: the corrections of the open-end places
        node_vn_kv = {node: (self.node_results.get(node, {}).get('vn_kv') or {}).get('value')
                      for node in corrections}
        places = self.return_path.open_end_corrections(node_vn_kv, {ekey: (a, b) for ekey, (a, b, _bus, _vn)
                                                                     in lines.items()})
        results = dict()
        for ekey, (node_a, _node_b, bus, vn_kv) in lines.items():
            # A source end whose return path could not be solved gets no value
            if corrections[node_a].get('unsolved'):
                continue
            # A source end with no earth return path drives no fault current
            if corrections[node_a].get('no_return'):
                results[ekey] = (0.0, 0.0)
                continue
            if ekey not in places:
                continue
            # Step 3: pandapower's loop at A plus the correction of the place
            values = []
            for case, res in (('max', res_1ph_max), ('min', res_1ph_min)):
                c = voltage_factors(vn_kv, lv_tol_percent)[0 if case == 'max' else 1]
                z_1 = complex(res['rk_ohm'][bus], res['xk_ohm'][bus])
                z_0 = complex(res['rk0_ohm'][bus], res['xk0_ohm'][bus])
                z_loop = (2*z_1 + z_0)/3 + places[ekey][case]
                if math.isnan(abs(z_loop)) or abs(z_loop) == 0:
                    values = None
                    break
                values.append(c*vn_kv/(3**0.5)/abs(z_loop))
            if values:
                results[ekey] = tuple(values)
        return results

    def update_results(self):
        # Copy node data to element power model
        for e_code, element in self.base_elements.items():

            if e_code in self.power_elements:
                # Create/get element dict
                if e_code in self.element_results:
                    element_result = self.element_results[e_code]
                else:
                    element_result = dict()
                    self.element_results[e_code] = element_result
                (elementcode, element_id) = self.power_elements[e_code]

                # Add node related data to elements
                if element.code in constants.PROTECTION_ELEMENT_CODES + constants.DAMAGE_ELEMENT_CODES:
                    if element.code not in constants.TRAFO_ELEMENT_CODES:
                        lnode = element.get_nodes(str(e_code))[0][0]
                        gnode = self.node_mapping[lnode]
                        node_result = self.node_results[gnode]
                        if 'vn_kv' in node_result:
                            field = node_result['vn_kv']
                            element_result['vn_kv'] = copy.deepcopy(field)

            elif element.code == 'element_busbar':
                # Create/get element dict
                if e_code in self.element_results:
                    element_result = self.element_results[e_code]
                else:
                    element_result = dict()
                    self.element_results[e_code] = element_result
                lnode = element.get_nodes(str(e_code))[0][0]
                gnode = self.node_mapping[lnode]
                node_result = self.node_results[gnode]
                for code, field in node_result.items():
                    element_result[code] = copy.deepcopy(field)

        # Update element with power model
        for e_code, element in self.base_elements.items():
            if e_code in self.element_results:
                element_result = self.element_results[e_code]
                element.res_fields = element_result
        log.info('PandaPowerModel - update_results - results updated')

    # Export/Import functions

    def export_json(self, filename):
        pp.to_json(self.power_model, filename)
