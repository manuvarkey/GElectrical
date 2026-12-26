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
import math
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
from ..model.generatorfaults import earth_fault_network, generators_to_replace
from ..model.graph import GraphModel
from ..model.returnpath import ReturnPathModel
from ..model.studyresults import (SERIES_QUANTITIES, EarthFault, EarthFaultResult, ElementFlow, LoadFlowResult,
                                  StudyResults, SymmetricalFault, SymmetricalFaultResult, TimeSeriesResult)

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


def voltage_drop(vm_pu, origin_vm_pu):
    """Voltage drop of a node in % of the nominal voltage, from the source with
    the highest voltage of its voltage zone (``origin_vm_pu``, NaN where a
    source has no voltage). Without any source voltage, 1 pu is taken."""
    known = [v for v in origin_vm_pu if v == v]
    return (max(known) if known else 1)*100 - vm_pu*100


def corrected_earth_fault(res, bus, correction, c, vn_kv):
    """Line to earth fault current (kA) from pandapower's impedances ``res``
    with ``correction`` (complex, Ohm) added to Z0. ``c`` is the voltage factor."""
    r1 = res['rk_ohm'][bus]
    x1 = res['xk_ohm'][bus]
    r0 = res['rk0_ohm'][bus] + correction.real
    x0 = res['xk0_ohm'][bus] + correction.imag
    z_eff = ((r1*2 + r0)**2 + (x1*2 + x0)**2)**0.5
    return c*vn_kv/((3**0.5)*z_eff)*3


def _impedance(res, bus, sequence=''):
    """Z1, or Z0 with ``sequence`` '0', in Ohm of a bus in short circuit results"""
    return complex(res['rk%s_ohm' % sequence][bus], res['xk%s_ohm' % sequence][bus])


def _row_values(table, row):
    """``{column: value}`` of a result row, as numpy floats: their ``round``
    differs from that of Python floats, and the results are rounded with it"""
    values = table.loc[row]
    return dict(zip(values.index, values.to_numpy()))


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
        self.results = StudyResults()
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

        self.results.add_network({self.power_nodes_inverted[bus]: vn_kv for bus, vn_kv in power_model.bus['vn_kv'].items()},
                                 self.power_elements)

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

        log.info('PandaPowerModel - run_powerflow - calculation run')
        return LoadFlowResult(runpp_3ph, self._node_flows(runpp_3ph), self._element_flows(runpp_3ph))

    def _node_flows(self, three_phase):
        """Voltages of all nodes after a load flow, see :class:`LoadFlowResult`"""
        table = self.power_model.res_bus_3ph if three_phase else self.power_model.res_bus
        phases = {'drop_a': 'vm_a_pu', 'drop_b': 'vm_b_pu', 'drop_c': 'vm_c_pu'} if three_phase else {'drop': 'vm_pu'}
        nodes = {}
        for bus in self.power_model.bus.index:
            values = _row_values(table, bus)
            for drop, voltage in phases.items():
                values[drop] = voltage_drop(values[voltage], [table.at[origin, voltage]
                                                              for origin in self._voltage_origins(bus)])
            nodes[self.power_nodes_inverted[bus]] = values
        return nodes

    def _element_flows(self, three_phase):
        """Values of all elements after a load flow. Switches have none."""
        flows = {}
        for e_code in self.base_elements:
            kind, row = self.power_elements.get(e_code, (None, None))
            if kind not in (None, 'switch'):
                table = getattr(self.power_model, 'res_' + kind + ('_3ph' if three_phase else ''))
                flows[e_code] = ElementFlow(kind, _row_values(table, row))
        return flows

    def _voltage_origins(self, bus):
        """The source buses of the voltage zone of ``bus`` in the load flow network"""
        return self.voltage_origins.get(constants.POWER_MODEL_POWERFLOW, {}).get(bus, [])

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

        # Output writer: the values that the results need, for each hour
        time_steps = range(n_ts)
        suffix = '_3ph' if runpp_3ph else ''
        quantities = SERIES_QUANTITIES[runpp_3ph]
        kinds = {e_code: self.power_elements[e_code] for e_code in self.base_elements
                 if e_code in self.power_elements and self.power_elements[e_code][0] in quantities}
        phases = {'drop_a': 'vm_a_pu', 'drop_b': 'vm_b_pu', 'drop_c': 'vm_c_pu'} if runpp_3ph else {'drop': 'vm_pu'}
        log_variables = [('res_bus' + suffix, voltage) for voltage in phases.values()]
        log_variables += [('res_' + kind + suffix, quantity) for kind in dict.fromkeys(kind for kind, _row in kinds.values())
                          for quantity in quantities[kind]]

        ow = OutputWriter(self.power_model, time_steps,
                          output_path=None, log_variables=log_variables)

        # Starting the timeseries simulation
        if runpp_3ph:
            timeseries.run_timeseries(self.power_model, time_steps=time_steps, run=pp.runpp_3ph)
        else:
            timeseries.run_timeseries(self.power_model, time_steps=time_steps)

        # Compile results
        def hourly(kind, quantity, row):
            table = ow.np_results['res_' + kind + suffix + '.' + quantity]
            return [table[hour][row] for hour in time_steps]

        nodes = {}
        for bus, node in self.power_nodes_inverted.items():
            nodes[node] = values = {}
            for drop, voltage in phases.items():
                origins = [hourly('bus', voltage, origin) for origin in self._voltage_origins(bus)]
                values[drop] = [voltage_drop(vm_pu, [origin[hour] for origin in origins])
                                for hour, vm_pu in enumerate(hourly('bus', voltage, bus))]
        elements = {e_code: ElementFlow(kind, {quantity: hourly(kind, quantity, row) for quantity in quantities[kind]})
                    for e_code, (kind, row) in kinds.items()}
        log.info('PandaPowerModel - run_powerflow - calculation run')
        return TimeSeriesResult(runpp_3ph, nodes, elements, time_steps)

    def run_sym_sccalc(self, lv_tol_percent=6, r_fault_ohm=0.0, x_fault_ohm=0.0):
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
        nodes = {self.power_nodes_inverted[bus]: SymmetricalFault(
                    ik3_max=res_3ph_max['ikss_ka'][bus], ik3_min=res_3ph_min['ikss_ka'][bus],
                    ip3_max=res_3ph_max['ip_ka'][bus], ik2_min=res_2ph_min['ikss_ka'][bus],
                    z1_max=_impedance(res_3ph_max, bus), z1_min=_impedance(res_3ph_min, bus))
                 for bus in res_3ph_max['ikss_ka']}
        log.info('PandaPowerModel - run_sym_sccalc - calculation run')
        return SymmetricalFaultResult(nodes)

    def run_linetoground_sccalc(self, lv_tol_percent=6, r_fault_ohm=0.0, x_fault_ohm=0.0,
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
            node_vn_kv[node] = self.results.node_results[node]['vn_kv']['value']
        self.return_path = ReturnPathModel(self.network_model, self.f_hz, soil_resistivity, default_earthing_system)
        corrections = self.return_path.corrections(node_vn_kv)
        self.lg_min_impedances = dict()
        self.lg_corrections = corrections
        self.lg_fault_ka = dict()

        # Step 3: fault currents with the corrected Z0
        nodes = {}
        for bus in res_1ph_max['ikss_ka']:
            node = self.power_nodes_inverted[bus]
            vn_kv = node_vn_kv[node]
            correction = corrections[node]

            # A node whose return path could not be solved gets no L-G fault
            # current, only the reason (ADR 0066 section 3). No value means no
            # check can pass on it.
            if correction.get('unsolved'):
                nodes[node] = EarthFault(None, None, correction['basis'])
                continue

            c_max, c_min = voltage_factors(vn_kv, lv_tol_percent)
            ikss_max = corrected_earth_fault(res_1ph_max, bus, correction['max'], c_max, vn_kv)
            ikss_min = corrected_earth_fault(res_1ph_min, bus, correction['min'], c_min, vn_kv)
            # A node with no earth return path, or in a zone fed only by
            # isolated neutrals, drives no earth-fault current (ADR 0043).
            # A node without supply (NaN) keeps pandapower's result.
            basis = correction['basis']
            if correction.get('no_return'):
                if math.isnan(ikss_max):
                    basis = None
                else:
                    ikss_max = ikss_min = 0.0
            nodes[node] = EarthFault(
                ikss_max, ikss_min, basis, z1_max=_impedance(res_1ph_max, bus), z1_min=_impedance(res_1ph_min, bus),
                z0_max=_impedance(res_1ph_max, bus, '0'), z0_min=_impedance(res_1ph_min, bus, '0'),
                c_min=c_min, vn_kv=vn_kv)
            self.lg_fault_ka[node] = ikss_max
            if vn_kv:
                self.lg_min_impedances[node] = (nodes[node].z1_min, nodes[node].z0_min, c_min, vn_kv)

        # Step 4: faults onto return conductors connected at the source end only
        self.line_fault_ka = self.return_conductor_faults(res_1ph_max, res_1ph_min, corrections, node_vn_kv, lv_tol_percent)

        log.info('PandaPowerModel - run_linetoground_sccalc - calculation run')
        return EarthFaultResult(nodes, corrections, self.return_path, self.line_fault_ka)

    def return_conductor_faults(self, res_1ph_max, res_1ph_min, corrections, node_vn_kv, lv_tol_percent):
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
            vn_kv = node_vn_kv[node_a]
            if vn_kv:
                lines[ekey] = (node_a, node_b, bus, vn_kv)

        # Step 2: the corrections of the open-end places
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
                z_loop = (2*_impedance(res, bus) + _impedance(res, bus, '0'))/3 + places[ekey][case]
                if math.isnan(abs(z_loop)) or abs(z_loop) == 0:
                    values = None
                    break
                values.append(c*vn_kv/(3**0.5)/abs(z_loop))
            if values:
                results[ekey] = tuple(values)
        return results

    # Export/Import functions

    def export_json(self, filename):
        pp.to_json(self.power_model, filename)
