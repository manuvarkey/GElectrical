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

"""Results overlay of the drawing (ADR 0067): the analysis results that can
be shown over the drawing, each with the limit it is judged by.

:data:`QUANTITIES` lists them. :func:`overlay_values` reads one of them from a
finished analysis. Nothing is calculated again: values and limits are the
results shown in the inspector, the project settings and the ratings that the
rules check uses, so the overlay and the rules agree.

A quantity belongs to the electrical nodes (``NODE``) or to elements
(``ELEMENT``). Each value gets a *state* where there is a limit, otherwise a
*band* from 0 (lowest) to 4 (highest) of the shown values."""

import math
import numbers
from dataclasses import dataclass

from ..core import constants
from ..core.fields import shown_value
from .ruleinfo import FAILED, GROUPS, NOT_CHECKED, PASSED, WARNED, rule_title, shown_caption

NODE, ELEMENT = 'node', 'element'

# States of a value. NEAR only draws attention: it is within the limit.
OK, NEAR, OVER, UNKNOWN = 'ok', 'near', 'over', 'unknown'
NEAR_SHARE = 0.8   # share of the limit from which a value is shown as NEAR
BANDS = 5

# Words for the states
STATE_ORDER = (OVER, NEAR, UNKNOWN, OK)   # those that need attention first
_LIMIT_WORDS = {OVER: 'Over the limit', NEAR: 'Above 80 % of the limit', UNKNOWN: 'No value', OK: 'Within the limit'}
_SELECTIVITY_WORDS = {OVER: 'Not selective', NEAR: 'Partly selective', UNKNOWN: 'Not determined', OK: 'Selective'}
_RULE_WORDS = {OVER: 'Failed', NEAR: 'Warning', UNKNOWN: 'Not checked', OK: 'Passed'}


@dataclass(frozen=True)
class Quantity:
    """One result of the overlay.

    ``codes`` are the result codes to read; with several the highest counts.
    ``limit`` is ``('result', code)``, ``('field', code)``, ``('setting',
    code)`` (page *Rules Check*), ``('value', number)`` or None.
    ``elements`` are the element codes it applies to (elements only).
    ``why`` is the result code of a text that explains a missing value.
    ``missing`` is shown when the analysis gave no value at all."""
    id: str
    group: str
    caption: str
    description: str
    over: str
    codes: tuple
    unit: str
    decimals: int = 2
    limit: tuple = None
    limit_caption: str = ''
    elements: tuple = ()
    why: str = None
    missing: str = 'The last analysis gave no values for this result.'


FLOW, FAULTS, PROTECTION, EARTH, RULES = ('Load flow', 'Short circuit level', 'Protection', 'Earth faults and overvoltages',
                                          'Rules check')
_UNBALANCED = 'Only the unbalanced (three phase) power flow calculates this result.'
_BRANCHES = constants.LINE_ELEMENT_CODES + constants.TRAFO_ELEMENT_CODES

QUANTITIES = (
    Quantity('voltage_drop', FLOW, 'Voltage drop ΔV', 'Voltage drop from the source of the voltage level.', NODE,
             ('delv_perc_max',), '%', 2, ('setting', 'max_voltage_drop'), 'Maximum voltage drop at loads (project setting)'),
    Quantity('unbalance', FLOW, 'Voltage unbalance', 'Negative sequence voltage in % of the positive sequence voltage.',
             NODE, ('unbalance_perc',), '%', missing=_UNBALANCED),
    Quantity('loading', FLOW, 'Loading', 'Current of lines and transformers in % of their rating.', ELEMENT,
             ('loading_percent_max',), '%', 1, ('value', 100), 'Rated current', _BRANCHES),
    Quantity('line_loss', FLOW, 'Line losses', 'Active power lost in lines, in % of the power entering them.', ELEMENT,
             ('pl_perc_max',), '%', 2, ('setting', 'line_max_loss'), 'Maximum line loss (project setting)',
             constants.LINE_ELEMENT_CODES),
    Quantity('current', FLOW, 'Current', 'Current of the most loaded phase of lines and transformers.', ELEMENT,
             ('i_ka_max',), 'kA', 3, elements=_BRANCHES, missing=_UNBALANCED),
    Quantity('ik3_max', FAULTS, 'Three phase, maximum', 'Largest three phase short circuit current (IEC 60909).', NODE,
             ('ikss_ka_3ph_max',), 'kA'),
    Quantity('ip_max', FAULTS, 'Peak, maximum', 'Peak short circuit current of a three phase fault (IEC 60909).', NODE,
             ('ipss_ka_3ph_max',), 'kA'),
    Quantity('ik3_min', FAULTS, 'Three phase, minimum', 'Smallest three phase short circuit current (IEC 60909).', NODE,
             ('ikss_ka_3ph_min',), 'kA'),
    Quantity('ik1_max', FAULTS, 'Line to earth, maximum', 'Largest line to earth short circuit current.', NODE,
             ('ikss_ka_1ph_max',), 'kA'),
    Quantity('ik1_min', FAULTS, 'Line to earth, minimum', 'Smallest line to earth short circuit current.', NODE,
             ('ikss_ka_1ph_min',), 'kA'),
    Quantity('ikn_max', FAULTS, 'Phase to neutral, maximum', 'Largest short circuit current between phase and neutral.',
             NODE, ('ikss_ka_ln_max',), 'kA'),
    Quantity('ikn_min', FAULTS, 'Phase to neutral, minimum', 'Smallest short circuit current between phase and neutral.',
             NODE, ('ikss_ka_ln_min',), 'kA'),
    Quantity('breaking', PROTECTION, 'Breaking capacity', 'Largest fault current at a device against its breaking capacity.',
             ELEMENT, ('ik_max_ka',), 'kA', 2, ('field', 'Isc'), 'Breaking capacity Isc of the device',
             constants.PROTECTION_ELEMENT_CODES),
    Quantity('selectivity', PROTECTION, 'Selectivity', 'Selectivity of a device with the nearest device upstream.', ELEMENT,
             ('sel_result',), '', elements=constants.PROTECTION_ELEMENT_CODES, why='sel_missing'),
    Quantity('disconnection', PROTECTION, 'Disconnection time', 'Time to clear the lowest fault current of a line or load.',
             ELEMENT, ('disc_time',), 's', 3, ('result', 'disc_time_limit'), 'Longest permitted disconnection time',
             constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES, why='disc_time_from'),
    Quantity('earth_potential', EARTH, 'Earth potential rise UE', 'Voltage of the earth electrode for an earth fault here.',
             NODE, ('epr_v',), 'V', 0, ('result', 'ue_limit_v'), 'UE that needs no touch voltage measures'),
    Quantity('fault_voltage', EARTH, 'Fault voltage Uf', 'Voltage on LV enclosures for the worst HV earth fault.', NODE,
             ('uf_v',), 'V', 0, ('result', 'u_tp_v'), 'Permissible touch voltage UTp'),
    Quantity('stress_voltage', EARTH, 'Overvoltage U1, U2',
             'Power frequency overvoltage on LV equipment for the worst HV earth fault.', NODE, ('u1_v', 'u2_v'), 'V', 0,
             ('result', 'u12_limit_v'), 'Permissible stress voltage'),
)

# Selectivity in words -> state
SELECTIVITY_STATES = {'Total': OK, 'Partial': NEAR, 'Not selective': OVER}


def _numbers(fields, codes):
    """The finite numbers among the results ``codes``"""
    values = [shown_value(fields, code) for code in codes]
    return [float(value) for value in values
            if isinstance(value, numbers.Real) and not isinstance(value, bool) and math.isfinite(value)]


def _limit(quantity, results, fields, settings):
    """The limit of one value as a number, None without one"""
    if quantity.limit is None:
        return None
    kind, key = quantity.limit
    if kind == 'value':
        return float(key)
    source = {'result': results, 'field': fields, 'setting': settings}[kind]
    found = _numbers(source, (key,))
    return found[0] if found else None


def fixed_limit(quantity_id, settings):
    """The limit of a quantity that is the same for every node or element: a
    number, or a project setting (page *Rules Check*) as it was entered"""
    quantity = next(item for item in QUANTITIES if item.id == quantity_id)
    kind, key = quantity.limit or ('', '')
    if kind not in ('value', 'setting'):
        raise ValueError('%s has no fixed limit' % quantity_id)
    return key if kind == 'value' else settings[key]['value']


def limit_state(value, limit):
    """State of a value against its limit. A value equal to the limit is
    within it, as in the rules check."""
    if value > limit:
        return OVER
    return NEAR if value > NEAR_SHARE*limit else OK


def _text(value, decimals, unit):
    return ('%.*f %s' % (decimals, value, unit)).strip()


def _entry(quantity, results, fields, settings):
    """``{'value', 'limit', 'state', 'text', 'note'}`` of one node or element;
    None where the quantity does not apply"""
    if quantity.id == 'selectivity':
        result = (results.get('sel_result') or {}).get('value')
        if result:
            i_s = _numbers(results, ('sel_is_ka',))
            note = 'Selective up to Is = %s' % _text(i_s[0], 2, 'kA') if i_s and result == 'Partial' else ''
            return {'value': None, 'limit': None, 'state': SELECTIVITY_STATES.get(result, UNKNOWN), 'text': result,
                    'note': note}
    values = _numbers(results, quantity.codes)
    if not values:
        note = (results.get(quantity.why) or {}).get('value') if quantity.why else None
        if not note:
            return None
        return {'value': None, 'limit': None, 'state': UNKNOWN, 'text': 'No value', 'note': str(note)}
    value, limit = max(values), _limit(quantity, results, fields, settings)
    return {'value': value, 'limit': limit, 'state': None if limit is None else limit_state(value, limit),
            'text': _text(value, quantity.decimals, quantity.unit),
            'note': '' if limit is None else 'Limit: %s' % _text(limit, quantity.decimals, quantity.unit)}


def overlay_values(quantity, network, node_results, settings):
    """``{gnode or ekey: entry}`` of a quantity. ``settings`` are the fields
    of the *Rules Check* page. Without a limit each entry has a ``band``."""
    entries = {}
    if quantity.over == NODE:
        for gnode, results in node_results.items():
            entries[gnode] = _entry(quantity, results, {}, settings)
    else:
        for ekey, element in network.base_elements.items():
            if element.code in quantity.elements and element.res_fields:
                entries[ekey] = _entry(quantity, element.res_fields, element.fields, settings)
    entries = {key: entry for key, entry in entries.items() if entry is not None}
    # Bands: equal steps between the lowest and the highest value without a limit
    plain = [entry for entry in entries.values() if entry['state'] is None]
    if plain:
        low, high = min(entry['value'] for entry in plain), max(entry['value'] for entry in plain)
        for entry in plain:
            share = (entry['value'] - low)/(high - low) if high > low else 0
            entry['band'] = min(int(share*BANDS), BANDS - 1)
    return entries


def bands(quantity, entries):
    """``[text]`` of the ranges of the bands, lowest first"""
    values = [entry['value'] for entry in entries.values() if entry.get('band') is not None]
    if not values:
        return []
    low, high = min(values), max(values)
    if high == low:
        return [_text(low, quantity.decimals, quantity.unit)]
    step = (high - low)/BANDS
    return ['%.*f to %s' % (quantity.decimals, low + i*step, _text(low + (i + 1)*step, quantity.decimals, quantity.unit))
            for i in range(BANDS)]


# Rules check ----------------------------------------------------------------

# Status of a rule result -> state. A program error says nothing about the
# element, so it is not shown.
RULE_STATES = {FAILED: OVER, WARNED: NEAR, NOT_CHECKED: UNKNOWN, PASSED: OK}


def rule_groups():
    """``[(id, letter or '', caption)]`` of the rules check overlays"""
    return [('rules', '', 'All rules')] + [('rules_' + letter.lower(), letter, title) for letter, _code, title in GROUPS]


def rule_values(results, letter='', settings=None):
    """``{element key: entry}``: the worst result of each element in the rules
    check. ``results``: :class:`ruleinfo.RuleResult` sorted by rule;
    ``letter`` limits them to one rule group. The text of an entry names the
    rules with that result, the note their titles. ``settings``: fields of the
    *Rules Check* page, for the limits in the titles."""
    found = {}
    for result in results:
        state = RULE_STATES.get(result.status)
        if state is not None and (not letter or result.rule.group == letter):
            found.setdefault(result.ekey, {}).setdefault(state, []).append(result.rule)
    entries = {}
    for ekey, states in found.items():
        state = next(item for item in STATE_ORDER if item in states)
        ids = [rule.id for rule in states[state]]
        text = 'Passed' if state == OK else ', '.join(ids[:3]) + (' +%d' % (len(ids) - 3) if len(ids) > 3 else '')
        note = ('%d rules passed' % len(ids) if state == OK
                else '\n'.join(rule_title(shown_caption(rule, settings), rule) for rule in states[state]))
        entries[ekey] = {'value': len(ids) if state != OK else 0, 'limit': None, 'state': state, 'text': text, 'note': note}
    return entries


# All of them --------------------------------------------------------------------

@dataclass(frozen=True)
class Overlay:
    """One result to show over the drawing, with its values"""
    id: str
    group: str
    caption: str
    description: str
    over: str              # NODE or ELEMENT
    limit_caption: str
    entries: dict          # {gnode or element key: entry}
    bands: tuple           # texts of the ranges of values without a limit
    words: dict            # words for the states
    missing: str = None    # why there are no values


def overlay_choices():
    """``[(id, full caption)]`` of every overlay"""
    return ([(item.id, full_caption(item.group, item.caption)) for item in QUANTITIES]
            + [(key, full_caption(RULES, caption)) for key, _letter, caption in rule_groups()])


def full_caption(group, caption):
    """Caption that is clear without the group next to it"""
    return '%s: %s' % (group, caption) if group in (FAULTS, RULES) else caption


def overlays(network, node_results, settings, rule_results=None, only=None):
    """:class:`Overlay` of each result of a finished analysis. ``network`` None:
    results that are out of date, no values. ``rule_results`` None: the rules
    check was not run. ``only``: ids of the overlays to make."""
    found = []
    # Step 1: results of nodes and elements
    for item in QUANTITIES:
        if only is None or item.id in only:
            entries = overlay_values(item, network, node_results, settings) if network is not None else {}
            words = _SELECTIVITY_WORDS if item.id == 'selectivity' else _LIMIT_WORDS
            found.append(Overlay(item.id, item.group, item.caption, item.description, item.over, item.limit_caption,
                                 entries, tuple(bands(item, entries)), words, None if entries else item.missing))
    # Step 2: rules check, one overlay for all rules and one for each group
    for key, letter, caption in rule_groups():
        if only is None or key in only:
            entries = rule_values(rule_results or (), letter, settings) if network is not None else {}
            why = 'Run the rules check first.' if rule_results is None else 'No rule of this group applies.'
            found.append(Overlay(key, RULES, caption, 'Worst result of each element in the rules check.', ELEMENT, '',
                                 entries, (), _RULE_WORDS, None if entries else why))
    return found
