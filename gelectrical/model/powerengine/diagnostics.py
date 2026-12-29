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


# Names of the elements in the results of pandapower -> its tables
TABLES = {'switches': 'switch', 'lines': 'line', 'trafos': 'trafo', 'trafos3w': 'trafo3w', 'loads': 'load',
          'gens': 'gen', 'sgens': 'sgen'}
# Checks of pandapower after which the calculation does not go on
CRITICAL = {'different_voltage_levels_connected', 'nominal_voltages_dont_match', 'invalid_values', 'no_ext_grid'}


def run_diagnostics(power_network):
    """Check a :class:`PowerNetwork` with pandapower.

    Returns ``(messages, code)``. A message is ``[text or {'message', 'type'},
    model]``, where the model lists the nodes and elements to select in the
    drawing. ``code`` is ``constants.ERROR`` if one of the ``CRITICAL`` checks found
    something, otherwise ``WARNING``."""
    log.info('run_diagnostics - running diagnostic...')
    results = pp.diagnostic(power_network.net, report_style='None', warnings_only=True, return_result_dict=True)
    # A check that ran and found nothing can have a result too, such as False
    found = {check: result for check, result in results.items() if result}
    messages = []
    for check, result in found.items():
        if check in MESSAGES:
            messages += MESSAGES[check](power_network, result)
        else:
            messages.append([_warning(check + ': ' + str(result)), []])
    log.info('run_diagnostics - diagnostic run')
    return messages, constants.ERROR if CRITICAL & set(found) else constants.WARNING


# Parts of a message

def _error(text):
    return {'message': text, 'type': 'error'}


def _warning(text):
    return {'message': text, 'type': 'warning'}


def _about_elements(power_network, title, ekeys):
    """``(text, model)`` of a message about elements"""
    elements = power_network.network.base_elements
    refs = ', '.join(elements[ekey].fields['ref']['value'] for ekey in ekeys)
    return title + ' \nElements: ' + refs, [['element', ekeys]]


def _about_nodes(title, gnodes):
    """``(text, model)`` of a message about nodes"""
    return title + ' \nNodes: ' + ', '.join(map(str, gnodes)), [['node', gnodes]]


def _ekeys(power_network, table, rows):
    """The keys of the elements in the ``rows`` of a table of pandapower"""
    return [power_network.ekeys[table, row] for row in rows]


# The messages of each check, from the ``result`` that pandapower gives for it

def _parts_without_source(power_network, _result):
    """One message for each part of the network where nothing holds the voltage. The parts
    are those of :mod:`supplies`, as the ``result`` leaves out some kinds of elements.

    The calculation goes on if another part has a source. Otherwise ``no_ext_grid`` stops it."""
    kind = _warning if any(part.has_reference for part in power_network.parts) else _error
    messages = []
    for part in power_network.parts:
        if part.has_reference:
            continue
        text = 'No grid or generator in service supplies this part of the network, so it has no load flow results.'
        if part.inverters:
            text += ' An inverter (static generator) cannot hold the voltage alone.'
        nodes, ekeys = sorted(part.nodes), power_network.elements_within(part.nodes)
        # The elements say best where it is. Without any, only nodes are left to name
        title, model = _about_elements(power_network, text, ekeys) if ekeys else _about_nodes(text, nodes)
        messages.append([kind(title), [['node', nodes], *model] if ekeys else model])
    return messages


def _different_voltage_levels(power_network, result):
    """``result``: ``{'lines' or 'switches': rows}``"""
    messages = []
    for name, rows in result.items():
        text, model = _about_elements(power_network, 'Different voltage levels connected',
                                      _ekeys(power_network, TABLES[name], rows))
        messages.append([_error(text), model])
    return messages


def _implausible_impedances(power_network, result):
    """``result``: dicts ``{table: rows}``, and one that says if the load flow has a solution
    without these elements"""
    messages = []
    for part in result:
        for table, rows in part.items():
            if table in ('line', 'xward', 'impedance'):
                for ekey in _ekeys(power_network, table, rows):
                    text, model = _about_elements(power_network, 'Line impedance values close to zero', [ekey])
                    messages.append([_warning(text), model])
    return messages


def _nominal_voltages(power_network, result):
    """``result``: ``{'trafo' or 'trafo3w': {terminal: rows of the transformers}}``"""
    messages = []
    for table, terminals in result.items():
        # A transformer is in it once for each of its terminals with a wrong voltage
        rows = dict.fromkeys(row for rows_of_terminal in terminals.values() for row in rows_of_terminal)
        text, model = _about_elements(power_network, 'Nominal voltages of transformer ports dont match',
                                      _ekeys(power_network, table, rows))
        messages.append([_error(text), model])
    return messages


def _invalid_values(power_network, result):
    """``result``: ``{table: [(row, column, value, what is allowed)]}``"""
    title = 'Invalid values found in model'
    messages = []
    for table, entries in result.items():
        for row, *_value in entries:
            if table == 'bus':
                messages.append(list(_about_nodes(title, [power_network.nodes[row]])))
            elif table in TABLES.values() or table == 'ext_grid':
                text, model = _about_elements(power_network, title, _ekeys(power_network, table, [row]))
                messages.append([_error(text), model])
    return messages


def _several_voltage_sources(power_network, result):
    """``result``: ``{which kinds of sources are together: buses}``"""
    network = power_network.network
    messages = []
    for name, buses in result.items():
        if name in ('buses_with_gens_and_ext_grids', 'buses_with_mult_ext_grids'):
            ekeys = [ekey for bus in buses for ekey in network.gnode_element_mapping[power_network.nodes[bus]]
                     if network.base_elements[ekey].code not in ('element_reference', 'element_wire', 'element_busbar')]
            text, _model = _about_elements(power_network, 'Multiple voltage sources connected to bus', ekeys)
            messages.append([_warning(text), [['elements', ekeys]]])
    return messages


def _no_source(power_network, _result):
    """The parts without a source have their messages already. An empty drawing has no parts"""
    return [] if power_network.parts else [[_error('No power source found in the model.'), []]]


def _parallel_switches(power_network, result):
    """``result``: the rows of each group of parallel switches"""
    messages = []
    for rows in result:
        messages.append(['Parallel connected switches.', [['element', []]]])
        text, model = _about_elements(power_network, 'Parallel connected switches',
                                      _ekeys(power_network, 'switch', rows))
        messages.append([_warning(text), model])
    return messages


def _problem_zones(_power_network, result):
    """``result``: ``{zone: ...}`` of the zones without a solution"""
    zones = list(result)
    return [[_warning('Loadflow problems detected in zones: ' + ', '.join(zones)), [['node', zones]]]]


def _deviations_from_type(_power_network, result):
    """``result``: ``{table: {row: {'std_type_in_lib', 'param', ...}}}``"""
    return [[_warning('%s %s: Parameter %s deviates from standard type.' % (table, row, details['param'])
                      if details.get('std_type_in_lib') else
                      '%s %s: Invalid or missing standard type.' % (table, row)), []]
            for table, rows in result.items() for row, details in rows.items()]


def _numba_deviations(_power_network, result):
    """``result``: ``{table: {column: difference}}``"""
    return [[_warning('%s.%s: Absolute deviations detected: %s' % (table, column, difference)), []]
            for table, columns in result.items() for column, difference in columns.items()]


# When a load flow has no solution, pandapower repeats it with one thing changed. These checks
# say with which change it has one. They name no element or node

def _solution_with(text, kind='element'):
    """The function of a check with one message ``text``. ``kind`` of its empty selection"""
    return lambda _power_network, _result: [[_warning(text), [[kind, []]]]]


def _overload(_power_network, result):
    """``result``: ``{'load', 'generation': True if the smaller power gives a solution}``"""
    return [[_warning('Overload detected: Power flow converges with %s scaled down.' % name), [['element', []]]]
            for name in ('load', 'generation') if result.get(name)]


def _optimistic_load_flow(_power_network, result):
    """``result``: ``{what is set to zero: True if this gives a solution}``. Each step sets one more
    thing to zero, so the message is that of the last step"""
    for name, what in (('load_sgen_zero', 'load and generation'), ('trafo_pfe_kw_zero', 'transformer iron losses'),
                       ('c_nf_per_km_zero', 'line susceptance')):
        if result.get(name):
            return [[_warning('Optimistic power flow: Converges with %s set to zero.' % what), [['element', []]]]]
    return []


# Check of pandapower -> the function that makes its messages. The others are shown as they are
MESSAGES = {
    'disconnected_elements': _parts_without_source,
    'different_voltage_levels_connected': _different_voltage_levels,
    'implausible_impedance_values': _implausible_impedances,
    'nominal_voltages_dont_match': _nominal_voltages,
    'invalid_values': _invalid_values,
    'multiple_voltage_controlling_elements_per_bus': _several_voltage_sources,
    'no_ext_grid': _no_source,
    'parallel_switches': _parallel_switches,
    'overload': _overload,
    'wrong_line_capacitance': _solution_with(
        'Line capacitance too high: Power flow converges with capacitance scaled down.'),
    'wrong_switch_configuration': _solution_with(
        'Switch configuration issue: Power flow converges with all switches closed.'),
    'test_subnet_from_zone': _problem_zones,
    'test_continuous_bus_indices': _solution_with(
        'Continuous bus index required for power flow convergence.', kind='node'),
    'optimistic_powerflow': _optimistic_load_flow,
    'deviation_from_std_type': _deviations_from_type,
    'numba_comparison': _numba_deviations,
}
