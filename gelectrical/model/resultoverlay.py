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
import re
from dataclasses import dataclass

from ..core import constants
from .ruleinfo import GROUPS

NODE, ELEMENT = 'node', 'element'

# States of a value. NEAR only draws attention: it is within the limit.
OK, NEAR, OVER, UNKNOWN = 'ok', 'near', 'over', 'unknown'
NEAR_SHARE = 0.8   # share of the limit from which a value is shown as NEAR
BANDS = 5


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
    Quantity('breaking', PROTECTION, 'Breaking capacity', 'Largest fault current at a device against its breaking capacity.',
             ELEMENT, ('ik_max_ka',), 'kA', 2, ('field', 'Isc'), 'Breaking capacity Isc of the device',
             constants.PROTECTION_ELEMENT_CODES),
    Quantity('selectivity', PROTECTION, 'Selectivity', 'Selectivity of a device with the nearest device upstream.', ELEMENT,
             ('sel_result',), '', elements=constants.PROTECTION_ELEMENT_CODES),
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
    values = [(fields.get(code) or {}).get('value') for code in codes]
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
        if not result:
            return None
        i_s = _numbers(results, ('sel_is_ka',))
        note = 'Selective up to Is = %s' % _text(i_s[0], 2, 'kA') if i_s and result == 'Partial' else ''
        return {'value': None, 'limit': None, 'state': SELECTIVITY_STATES.get(result, UNKNOWN), 'text': result, 'note': note}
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

RULE_ID = re.compile(r'^([A-Z])-\d+\b')
# Severity of a rules check message -> state, worst first
RULE_STATES = {'error': OVER, 'warning': NEAR, 'info': UNKNOWN, 'success': OK}
_WORST = (OVER, NEAR, UNKNOWN, OK)


def rule_groups():
    """``[(id, letter or '', caption)]`` of the rules check overlays"""
    return [('rules', '', 'All rules')] + [('rules_' + letter.lower(), letter, title) for letter, _code, title in GROUPS]


def rule_values(messages, letter=''):
    """``{uid: entry}``: the worst result of each element in the rules check.

    ``messages`` are the messages of the service (``severity``, ``text``,
    ``uids``); ``letter`` limits them to one rule group. The text of an entry
    names the rules with that result, the note their titles."""
    found = {}
    for message in messages:
        match = RULE_ID.match(message['text'])
        state = RULE_STATES.get(message['severity'])
        if not match or state is None or (letter and match.group(1) != letter):
            continue
        title = message['text'].split('\n', 1)[0]
        for uid in message['uids']:
            found.setdefault(uid, {}).setdefault(state, []).append((match.group(0), title))
    entries = {}
    for uid, states in found.items():
        state = next(item for item in _WORST if item in states)
        rules = states[state]
        ids = list(dict.fromkeys(rule for rule, _title in rules))
        text = 'Passed' if state == OK else ', '.join(ids[:3]) + (' +%d' % (len(ids) - 3) if len(ids) > 3 else '')
        note = '%d rules passed' % len(ids) if state == OK else '\n'.join(dict.fromkeys(title for _rule, title in rules))
        entries[uid] = {'value': len(ids) if state != OK else 0, 'limit': None, 'state': state, 'text': text, 'note': note}
    return entries
