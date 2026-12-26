#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# diagnostics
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

"""What pandapower finds wrong with a network, as messages for the user"""

import logging

import pandapower as pp

from ...core import constants

log = logging.getLogger(__name__)


def run_diagnostics(power_network):
    """Check a :class:`PowerNetwork` with pandapower.

    Returns ``(messages, code)``. A message is ``[text or {'message', 'type'},
    model]``, where the model lists the nodes and elements to select in the
    drawing. ``code`` is the worst result, ``constants.ERROR`` or ``WARNING``."""
    network = power_network.network
    elements = network.base_elements
    log.info('run_diagnostics - running diagnostic...')
    pp_diagnostic_result = pp.diagnostic(
        power_network.net, report_style='None', warnings_only=True, return_result_dict=True)

    # Turn the result of pandapower into messages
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
        return ', '.join([elements[tuple(eid)].fields['ref']['value'] for eid in elementids])

    for code, result in pp_diagnostic_result.items():
        if result:

            if code == 'disconnected_elements':
                ret_codes.append(constants.OK)
                for element_result in result:
                    for element_error_code, elementids_power in element_result.items():
                        if element_error_code in ['buses']:
                            gnodeids = [power_network.nodes[e_id]
                                        for e_id in elementids_power]
                            message = 'Disconnected Nodes \n' + 'Nodes: ' + ', '.join(map(str, gnodeids))
                            model = [['node', gnodeids]]
                            result_parsed.append([message, model])

                        elif element_error_code in error_code_subs_dict:
                            code = error_code_subs_dict[element_error_code]
                            elementids = [
                                power_network.ekeys[code, e_id] for e_id in elementids_power]
                            message = 'Disconnected element \nElements: ' + ref_eid(elementids)
                            model = [['element', elementids]]
                            result_parsed.append([message, model])

            elif code == 'different_voltage_levels_connected':
                ret_codes.append(constants.ERROR)
                for element_error_code, elementids_power in result.items():
                    code = error_code_subs_dict[element_error_code]
                    elementids = [power_network.ekeys[code, e_id]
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
                                elementids = power_network.ekeys[code,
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
                                gnodeid = power_network.nodes[n_id]
                                elementids = network.gnode_element_mapping[gnodeid]
                                for elementid in elementids:
                                    if elements[elementid].code == tranfo_subs_dict[element_error_code]:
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
                                power_network.nodes[elementid_power]]
                            message = 'Invalid values found in model \n' + 'Nodes: ' + ', '.join(map(str, gnodeids))
                            model = [['node', gnodeids]]
                            result_parsed.append([message, model])

                        elif element_error_code in element_tables:
                            code = element_error_code
                            elementid_power = error_list[0]
                            elementids = [
                                power_network.ekeys[code, elementid_power]]
                            message = 'Invalid values found in model \nElements: ' + ref_eid(elementids)
                            model = [['element', elementids]]
                            result_parsed.append([error(message), model])

            elif code == 'multiple_voltage_controlling_elements_per_bus':
                ret_codes.append(constants.WARNING)
                for element_error_code, error_lists in result.items():
                    if element_error_code in ['buses_with_gens_and_ext_grids', 'buses_with_mult_ext_grids']:
                        elementids_added = []
                        for n_id in error_lists:
                            gnodeid = power_network.nodes[n_id]
                            elementids = network.gnode_element_mapping[gnodeid]
                            for elementid in elementids:
                                if elements[elementid].code not in ['element_reference', 'element_wire', 'element_busbar']:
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
                    elementids = [power_network.ekeys['switch', e_id]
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

    log.info('run_diagnostics - diagnostic run')
    return result_parsed, constants.ERROR if constants.ERROR in ret_codes else constants.WARNING
