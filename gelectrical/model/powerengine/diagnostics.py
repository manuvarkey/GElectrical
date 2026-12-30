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
from ...core.equipment import TransformerData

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
    something or an impedance is 0, otherwise ``WARNING``."""
    log.info('run_diagnostics - running diagnostic...')
    results = pp.diagnostic(power_network.net, report_style='None', warnings_only=True, return_result_dict=True)
    # A check that ran and found nothing can have a result too, such as False
    found = {check: result for check, result in results.items() if result}
    _leave_out_unknown_voltages(power_network, found)
    messages = []
    for check, result in found.items():
        if check in MESSAGES:
            messages += MESSAGES[check](power_network, result)
        else:
            messages.append([_warning(check + ': ' + str(result)), []])
    messages += _tap_positions(power_network)
    without_impedance = _without_impedance(power_network)
    messages += without_impedance
    log.info('run_diagnostics - diagnostic run')
    return messages, constants.ERROR if CRITICAL & set(found) or without_impedance else constants.WARNING


def _leave_out_unknown_voltages(power_network, found):
    """Take the nodes without a nominal voltage out of the invalid values. They have no supply
    and so no results, and :func:`_parts_without_source` says so. The other parts are calculated."""
    invalid = found.pop('invalid_values', {})
    buses = [entry for entry in invalid.pop('bus', []) if power_network.nodes[entry[0]] not in power_network.unknown_voltages]
    if buses:
        invalid['bus'] = buses
    if invalid:
        found['invalid_values'] = invalid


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

def _tap_positions(power_network):
    """Transformers with a set tap position that they do not have. pandapower does not check it"""
    messages = []
    for row, data in power_network.equipment.items():
        if not isinstance(data, TransformerData) or data.tap_min <= data.tap_pos <= data.tap_max:
            continue
        if data.tap_min > data.tap_max:
            title = 'The minimum tap position of the transformer (%d) is above the maximum (%d).' % (data.tap_min, data.tap_max)
        else:
            title = ('The current tap position of the transformer (%d) is outside its limits (%d to %d).'
                     % (data.tap_pos, data.tap_min, data.tap_max))
        text, model = _about_elements(power_network, title + ' Check these values.', [power_network.ekeys[row]])
        messages.append([_warning(text), model])
    return messages


def _without_impedance(power_network):
    """XWard equivalents in service whose series impedance is 0. pandapower divides by it"""
    ekeys = [power_network.ekeys[table, row] for (table, row), data in power_network.equipment.items()
             if table == 'xward' and data.in_service and not data.r_ohm and not data.x_ohm]
    if not ekeys:
        return []
    text, model = _about_elements(power_network, 'The impedance of the voltage source is 0. Enter its resistance or reactance.',
                                  ekeys)
    return [[_error(text), model]]


def _parts_without_source(power_network, _result):
    """One message for each part of the network where nothing holds the voltage. The parts
    are those of :mod:`supplies`, as the ``result`` leaves out some kinds of elements.

    The calculation goes on if another part has a source. Otherwise ``no_ext_grid`` stops it."""
    kind = _warning if any(part.sources for part in power_network.parts) else _error
    messages = []
    for part in power_network.parts:
        if part.sources:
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
        text, model = _about_elements(power_network, 'The nominal voltages at the two ends are different. Check the voltages of '
                                      'the grids and transformers on both sides.', _ekeys(power_network, TABLES[name], rows))
        messages.append([_error(text), model])
    return messages


def _implausible_impedances(power_network, result):
    """``result``: dicts ``{table: rows}``, and one that says if the load flow has a solution
    without these elements"""
    line = 'R or X is almost zero or very high, which can make the results inaccurate. Check its length or impedance.'
    trafo = ('The impedance of the transformer is almost zero or very high, which can make the results inaccurate. Check its '
             'short circuit voltage, rated power and rated voltages.')
    texts = {'line': line, 'xward': line, 'impedance': line, 'trafo': trafo, 'trafo3w': trafo}
    messages = []
    for part in result:
        for table, rows in part.items():
            if table in texts:
                for ekey in _ekeys(power_network, table, rows):
                    text, model = _about_elements(power_network, texts[table], [ekey])
                    messages.append([_warning(text), model])
    return messages


def _nominal_voltages(power_network, result):
    """``result``: ``{'trafo' or 'trafo3w': {terminal: rows of the transformers}}``"""
    messages = []
    for table, terminals in result.items():
        # A transformer is in it once for each of its terminals with a wrong voltage
        rows = dict.fromkeys(row for rows_of_terminal in terminals.values() for row in rows_of_terminal)
        text, model = _about_elements(power_network, 'A rated voltage of the transformer does not fit to the network connected '
                                      'to it. Check the voltages of all its windings.', _ekeys(power_network, table, rows))
        messages.append([_error(text), model])
    return messages


def _invalid_values(power_network, result):
    """``result``: ``{table: [(row, column, value, what is allowed)]}``"""
    messages = []
    for table, entries in result.items():
        for row, *_value in entries:
            if table == 'bus':
                messages.append(list(_about_nodes('The nominal voltage here is not known. Check how the elements here are '
                                                  'connected to a grid, generator or transformer.', [power_network.nodes[row]])))
            elif table in TABLES.values() or table == 'ext_grid':
                text, model = _about_elements(power_network, 'A value is missing or not possible, such as 0 for a length or '
                                              'rated voltage. Check the data.', _ekeys(power_network, table, [row]))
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
            text, _model = _about_elements(power_network, 'Several grids, or a grid and a generator, are connected to the same '
                                           'node. Check that their set voltages are the same.', ekeys)
            messages.append([_warning(text), [['elements', ekeys]]])
    return messages


def _no_source(power_network, _result):
    """The parts without a source have their messages already. An empty drawing has no parts"""
    return [] if power_network.parts else [[_error('The drawing has no electrical network to calculate.'), []]]


def _parallel_switches(power_network, result):
    """``result``: the rows of each group of parallel switches"""
    messages = []
    for rows in result:
        text, model = _about_elements(power_network, 'These switches are connected in parallel. Check that this is intended.',
                                      _ekeys(power_network, 'switch', rows))
        messages.append([_warning(text), model])
    return messages


def _negative_powers(power_network, result):
    """``result``: ``{'loads', 'gens' or 'sgens': rows}``"""
    messages = []
    for name, rows in result.items():
        what = 'load has a negative power, so it feeds' if name == 'loads' else 'generator has a negative power, so it draws'
        text, model = _about_elements(power_network, 'A %s power. Check the sign.' % what,
                                      _ekeys(power_network, TABLES[name], rows))
        messages.append([_warning(text), model])
    return messages


def _problem_zones(_power_network, result):
    """``result``: ``{zone: ...}`` of the zones without a solution"""
    zones = list(result)
    return [[_warning('The load flow found no solution in some zones: ' + ', '.join(zones)), [['node', zones]]]]


def _deviations_from_type(_power_network, result):
    """``result``: ``{table: {row: {'std_type_in_lib', 'param', ...}}}``"""
    return [[_warning('%s %s: %s is not the value of the standard type.' % (table, row, details['param'])
                      if details.get('std_type_in_lib') else
                      '%s %s: the standard type is missing or not known.' % (table, row)), []]
            for table, rows in result.items() for row, details in rows.items()]


def _numba_deviations(_power_network, result):
    """``result``: ``{table: {column: difference}}``"""
    return [[_warning('%s.%s: two ways to calculate this value differ by %s.' % (table, column, difference)), []]
            for table, columns in result.items() for column, difference in columns.items()]


# When a load flow has no solution, pandapower repeats it with one thing changed. These checks
# say with which change it has one. They name no element or node

NO_SOLUTION = 'The load flow found no solution, but finds one '


def _solution_with(change, kind='element'):
    """The function of a check with one message: the ``change`` that gives a solution, and what
    to check. ``kind`` of its empty selection"""
    return lambda _power_network, _result: [[_warning(NO_SOLUTION + change), [[kind, []]]]]


def _overload(_power_network, result):
    """``result``: ``{'load', 'generation': True if the smaller power gives a solution}``"""
    changes = {'load': 'with much smaller loads. The loads may be too large for the network.',
               'generation': 'with much less generated power. The generators may be too large for the network.'}
    return [[_warning(NO_SOLUTION + change), [['element', []]]] for name, change in changes.items() if result.get(name)]


def _optimistic_load_flow(_power_network, result):
    """``result``: ``{what is set to zero: True if this gives a solution}``. Each step sets one more
    thing to zero, so the message is that of the last step"""
    for name, what in (('load_sgen_zero', 'loads and inverters. Check their powers'),
                       ('trafo_pfe_kw_zero', 'the iron losses of the transformers. Check these losses'),
                       ('c_nf_per_km_zero', 'the capacitance of the lines. Check this capacitance')):
        if result.get(name):
            return [[_warning(NO_SOLUTION + 'without %s.' % what), [['element', []]]]]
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
    'wrong_line_capacitance': _solution_with('with a smaller capacitance of the lines. Check this capacitance.'),
    'wrong_line_resistance': _solution_with('with a smaller resistance of the lines. Check their length and resistance.'),
    'wrong_line_reactance': _solution_with('with a smaller reactance of the lines. Check their length and reactance.'),
    'wrong_switch_configuration': _solution_with('with all switches closed. Check the open switches.'),
    'test_subnet_from_zone': _problem_zones,
    'test_continuous_bus_indices': _solution_with(
        'with other internal numbers of the nodes. This is a fault of the program: please report it.', kind='node'),
    'wrong_reference_system': _negative_powers,
    'optimistic_powerflow': _optimistic_load_flow,
    'deviation_from_std_type': _deviations_from_type,
    'numba_comparison': _numba_deviations,
}
