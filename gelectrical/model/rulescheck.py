#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# project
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

import itertools, logging, math, re

# local files import
from ..core import constants
from ..core.expressions import ExpressionError, ExpressionNotAllowed, UndefinedName, compile_expression, evaluate
from ..core.fields import Element, FieldDict, FIELD_POLICY, element_attribute
from .circuitphases import CircuitView, circuit_view_attribute
from .protection import ProtectionModel
from .protectionduty import NodeFaults, Releases
from .studyresults import (NOTE_GENERATOR, NOTE_NO_DATA, NOTE_NO_NEUTRAL, NOTE_NO_REFERENCE, NOTE_NO_SUPPLY, NOTE_NOT_CONVERGED,
                           NOTE_NOT_POSSIBLE, NOTE_OPEN_NEUTRAL, missing_fault_current, without_supply)
from . import earthingrules
from . import conductorheating
from . import disconnection
from . import generatorload
from . import letthrough
from . import loadvoltage
from .topology import CLEARING, OVERCURRENT, SECOND_EARTH_FAULT
from . import ruleinfo
from .ruleinfo import (CLEARING_DEVICE, DOWNSTREAM, DOWNSTREAM_NODE, FAIL, OVERCURRENT_DEVICE, SECOND_FAULT_DEVICE, SELF, UPSTREAM, UPSTREAM_NODE,
                       WARNING, Each, FailsRule, GeneratorNotAsRated, LineNotProtected, MissingData, Rule, RuleResult, TooSmallToTrip,
                       VoltageOutsideLimits, group_enabled, rule_message)
# Get logger object
log = logging.getLogger(__name__)


# Helper functions and classes

def get_message_data_struct(network, results_dict_pass, results_dict_fail, results_dict_warning=None,
                            results_dict_not_checked=None, rules_settings=None, found=None):
    """
    INPUT:
    results_dict_*  : Rules check result, ``{caption: set(eid)}``; for the
                      rules not checked ``{caption: {eid: reason}}``
    rules_settings  : Rules check settings, for the limits in the captions
    found           : what was found at the elements, where the rule says it: what is
                      wrong, or a note where it has passed, ``{caption: {eid: text}}``

    OUTPUT:
    Format: {'Electrical Rules Check - Failed': [
                    [{'message': 'Title goes here', 'type': 'warning'}, [['element', [(k1,k2), ...]]],
                    ...],
             'Electrical Rules Check - Warnings': [...],      (only if there are any)
             'Electrical Rules Check - Not checked': [...],   (only if there are any)
             'Electrical Rules Check - Passed': [['Title goes here', [['element', [(k1,k2), ...]]], ...]}

    A rule not checked for want of data (ADR 0065 D3) has one message for
    each reason, with the missing data on its own line. A failed rule that says what is
    wrong has one message for each text.
    """
    def refs(eids):
        return ', '.join([network.base_elements[tuple(eid)].fields['ref']['value'] for eid in eids])

    def text(caption, eids, missing=None, wrong=None):
        rule = RULES.get(caption)
        shown = ruleinfo.shown_caption(rule, rules_settings) if rule else caption
        return rule_message(shown, rule, refs(eids), missing, wrong)

    def by_text(texts):
        """``[(text, [eid, ...])]`` of ``{eid: text}``"""
        groups = dict()
        for eid, value in texts.items():
            groups.setdefault(value, []).append(eid)
        return [(value, sorted(eids)) for value, eids in sorted(groups.items())]

    def get_message(results_dict, warning=False):
        message_list = []
        # Sorted by rule ID, so the results read group by group (ADR 0061)
        for caption, result_eids in sorted(results_dict.items(), key=lambda item: _sort_key(item[0])):
            wrong = {eid: value for eid, value in (found or {}).get(caption, {}).items() if eid in result_eids}
            others = [eid for eid in result_eids if eid not in wrong]
            for value, eids in ([(None, others)] if others else []) + by_text(wrong):
                message = text(caption, eids, wrong=value)
                element_list = [['element', tuple(eids)]]
                if warning:
                    message_list.append(({'message': message, 'type': 'warning'}, element_list))
                else:
                    message_list.append((message, element_list))
        return message_list

    def not_checked_messages(results_dict):
        message_list = []
        for caption, reasons in sorted(results_dict.items(), key=lambda item: _sort_key(item[0])):
            for reason, eids in by_text(reasons):
                message = text(caption, eids, missing=reason)
                message_list.append(({'message': message, 'type': 'info'}, [['element', tuple(eids)]]))
        return message_list

    message_list_pass = get_message(results_dict_pass)
    message_list_fail = get_message(results_dict_fail, warning=True)
    message_data = {'Electrical Rules Check - Failed': message_list_fail}
    if results_dict_warning:
        message_data['Electrical Rules Check - Warnings'] = get_message(results_dict_warning, warning=True)
    if results_dict_not_checked:
        message_data['Electrical Rules Check - Not checked'] = not_checked_messages(results_dict_not_checked)
    message_data['Electrical Rules Check - Passed'] = message_list_pass
    return message_data

# Rules check rules and functions

PROTECTION_ATTRIBUTES = frozenset({'linestring_upper', 'linestring_lower',
                                   'linestring_upper_log', 'linestring_lower_log',
                                   'polygon', 'polygon_log'})

def protection_attribute(obj, name):
    """Attribute resolver of :class:`ProtectionModel` for rule expressions"""
    if name in PROTECTION_ATTRIBUTES:
        return getattr(obj, name)
    raise ExpressionNotAllowed('Protection model attribute %r is not allowed' % name)


class InputValues:
    """The named values of one rule input for one element, read in the check
    as ``<input>.<name>`` (see :class:`ruleinfo.Each`)"""

    def __init__(self, values):
        self.values = values


def input_values_attribute(obj, name):
    """Attribute resolver of :class:`InputValues` for rule expressions"""
    if name in obj.values:
        return obj.values[name]
    raise ExpressionError('Unknown rule input value %r' % name)



class NodeFaultView:
    """The faults at a node as the rules read them (``n``), in kA. *Not checked*
    where a value is not known.

    * ``ik_max``: the largest fault that can occur on its circuit
      (:attr:`NodeFaults.ik_max`),
    * ``ik_single_max``: the largest fault of one phase, to earth or to the neutral,
      as far as these are known,
    * ``neutral_known``: True, or *Not checked* where a fault between phase and
      neutral can occur but has no value."""

    def __init__(self, node, over):
        self.faults = NodeFaults(node.res_fields)
        self.where = ' at the %s end' % ('source' if over == UPSTREAM_NODE else 'load')

    def ik_max(self):
        if self.faults.phases == constants.PHASES_TWO_WIRE:
            # No fault between phases there
            if self.faults.ikn_max is None:
                raise MissingData('fault current between the two poles' + self.where)
            return self.faults.ik_max
        if self.faults.ik3_max is None:
            raise MissingData(RESULT_NAMES['ikss_ka_3ph_max'] + self.where)
        return self.neutral_known() and self.faults.ik_max

    def ik_single_max(self):
        return self.faults.single_max

    def neutral_known(self):
        if self.faults.neutral_unknown:
            raise MissingData('fault current between phase and neutral' + self.where)
        return True


class LoadFlowView:
    """The load flow of a line, generator or load as the rules read it (``l``).

    * ``unbalanced``: True if it had an unbalanced load flow, or would have a result of one
      if its part of the network could be calculated,
    * ``neutral_ka``: current of the neutral with the third harmonic of the phases,
      as the rms sum of IN and 3*h*I. In a time series both are those of the same hour,
      and the largest value of the day counts.
    * ``generator_within_rating`` and ``generator_gives_power``: the two checks of
      :mod:`generatorload`,
    * ``load_voltage_within_limits``: the check of :mod:`loadvoltage`."""

    def __init__(self, context, ekey, rules_settings):
        element = context.network.base_elements[ekey]
        self.results, self.fields = element.res_fields, element.fields
        self.network, self.ekey, self.rules_settings = context.network, ekey, rules_settings
        self.load_flow = context.results.load_flow if context.results is not None else None
        # The kind of the last run
        self.three_phase = self.load_flow is not None and self.load_flow.three_phase

    def unbalanced(self):
        return 'i_n_ka_max' in self.results or (self.three_phase and 'load_flow_note' in self.results)

    def neutral_ka(self):
        if 'i_n_ka_max' not in self.results or 'i_ka_max' not in self.results:
            raise MissingData(RESULT_NAMES['i_n_ka_max'])
        harmonic = 3*self.fields['perc_3rd_harm']['value']/100
        neutral, phase = (self._values(code) for code in ('i_n_ka', 'i_ka'))
        return max((i_n**2 + (harmonic*i)**2)**0.5 for i_n, i in zip(neutral, phase))

    def generator_within_rating(self):
        return generatorload.within_rating(self._generator_powers(), self.fields['sn_mva']['value'], self.fields['cos_phi']['value'])

    def generator_gives_power(self):
        return generatorload.gives_power(self._generator_powers())

    def load_voltage_within_limits(self):
        return loadvoltage.within_limits(loadvoltage.voltages(self.load_flow, self.network, self.ekey),
                                         self.rules_settings['min_load_voltage'], self.rules_settings['max_load_voltage'])

    def _generator_powers(self):
        """The power (MW + j MVAr) of each hour, or the one of a single load flow"""
        if 'p_mw,q_mvar' in self.results:
            p, q = (curve['yval'] for curve in self.results['p_mw,q_mvar']['value'][1])
        elif 'p_mw' in self.results:
            p, q = [self.results['p_mw']['value']], [self.results['q_mvar']['value']]
        else:
            note = self.results.get('load_flow_note', {}).get('value')
            raise MissingData(NOT_CALCULATED.get(note, 'load flow result'))
        return [complex(*power) for power in zip(p, q)]

    def _values(self, code):
        """The value of each hour, or the one value of a single load flow"""
        if code in self.results:
            return self.results[code]['value'][1][0]['yval']
        return [self.results[code + '_max']['value']]


LOAD_FLOW_VALUES = {'unbalanced': LoadFlowView.unbalanced, 'neutral_ka': LoadFlowView.neutral_ka,
                    'generator_within_rating': LoadFlowView.generator_within_rating,
                    'generator_gives_power': LoadFlowView.generator_gives_power,
                    'load_voltage_within_limits': LoadFlowView.load_voltage_within_limits}


def load_flow_view_attribute(obj, name):
    """Attribute resolver of :class:`LoadFlowView` for rule expressions"""
    if name in LOAD_FLOW_VALUES:
        return LOAD_FLOW_VALUES[name](obj)
    raise ExpressionError('Unknown load flow value %r' % name)


NODE_VALUES = {'ik_max': NodeFaultView.ik_max, 'ik_single_max': NodeFaultView.ik_single_max,
               'neutral_known': NodeFaultView.neutral_known}


def node_fault_view_attribute(obj, name):
    """Attribute resolver of :class:`NodeFaultView` for rule expressions"""
    if name in NODE_VALUES:
        return NODE_VALUES[name](obj)
    raise ExpressionError('Unknown node value %r' % name)


# Safe expression policy of rule expressions (ADR 0011): element fields and
# results (``e.f``, ``e.r``), element variables such as ``e.damage_model``,
# settings (``sr``, ``ss``), the earthing values of the element (``g``), its
# let-through values (``p``, ADR 0059), the phases of its circuit (``c``, ADR
# 0086), its load flow (``l``), the largest fault at a node (``n``, only in node inputs), the faults of
# the element as a device above it sees them and the voltage ratios (``d``, only in clearing device
# and overcurrent device inputs), the protection model queries, and the named values of the rule
# inputs (``line.rating_a``). No rule works out a voltage ratio itself
# (ADR 0065 P5): it reads one from ``d``.
RULES_POLICY = FIELD_POLICY.extend(
    attributes={Element: element_attribute,
                ProtectionModel: protection_attribute,
                InputValues: input_values_attribute,
                CircuitView: circuit_view_attribute,
                NodeFaultView: node_fault_view_attribute,
                LoadFlowView: load_flow_view_attribute,
                disconnection.DeviceView: disconnection.device_view_attribute,
                conductorheating.OvercurrentView: conductorheating.overcurrent_view_attribute,
                earthingrules.EarthingView: earthingrules.earthing_view_attribute,
                letthrough.LetThroughView: letthrough.let_through_view_attribute},
    methods={ProtectionModel: ('contains', 'get_current', 'get_time'), Releases: ('get_current', 'get_time')})

# Rule captions used in more than one place. The rule ID and the standard
# clause are not part of the caption: see the Rule objects (ADR 0061).
SELECTIVITY = 'Selectivity with upstream device'
PARTIAL_SELECTIVITY = 'Partial selectivity with upstream device'
# The two protective conductor checks: the largest earth fault (at the line
# origin, where a current-limiting device lets through its I²t) and the
# smallest (at the far end, where the device takes longest to clear)
CPE_MAX = 'Protective conductor withstands the maximum earth fault at the line origin (let-through I²t)'
CPE_MIN = 'Protective conductor withstands the minimum earth fault at the far end (longest clearing time)'
HEATING = 'Short circuits (L-L, L-N) are cleared before the line conductors overheat'
DISC_LINE = 'Automatic disconnection of line within the permitted time'
DISC_LOAD = 'Automatic disconnection of load within the permitted time'
# Heading for elements that could not be checked because of an error in the code
PROGRAM_ERROR = 'Not checked because of a program error: %s'

# Outcome of one rule for one element. NOT_CHECKED: a value the check needs
# is missing (ADR 0065 D3); it comes with a reason that names the data.
PASSED = 'passed'
FAILED = 'failed'
NOT_CHECKED = 'not checked'


class Missing:
    """An input of a rule that could not be read. ``reason`` names the
    missing data in plain words. ``fails`` is set where the rule fails instead
    (owner, 2026-12-23): a device without a trip curve (D1), or a line without
    a load end. ``shown``: the reason is shown with the failed rule."""

    def __init__(self, reason, fails=False, as_none=False, shown=False):
        self.reason = reason
        self.fails = fails
        self.shown = shown
        # A field the element type does not have: the input is None and the
        # check runs on it, as before D3 (see absent_field)
        self.as_none = as_none


# Names of the missing data in the Not checked messages. Results use the
# caption the user sees in the results, which a missing result does not carry.
RESULT_NAMES = {'loading_percent_max': '% Loading', 'pl_perc_max': '% P Loss', 'vn_kv': 'Vn',
                'ikss_ka_3ph_max': 'Isc (sym, max)', 'ikss_ka_1ph_max': 'Isc (L-G, max)',
                'ikss_ka_1ph_min': 'Isc (L-G, min)', 'ipss_ka_3ph_max': 'Isc (pk, max)', 'delv_perc_max': 'ΔV',
                'i_n_ka_max': 'IN', 'i_ka_max': 'I (max phase)', 'sel_result': 'Selectivity',
                'disc_time_limit': 'Disconnection time limit'}
EARTHING_NAMES = {'u_l': 'touch voltage limit UL', 'r_a': 'earth electrode resistance RA',
                  'it_u_touch_v': 'touch voltage of the first fault', 'second_fault_i_a': 'second fault current',
                  'second_fault_r_a': 'earth electrode resistance RA', 'ue_check[0]': 'UE',
                  'ue_check[1]': 'permissible UE', 'uf_check[0]': 'Uf', 'uf_check[1]': 'permissible Uf',
                  'stress_check[0]': 'U1 or U2', 'stress_check[1]': 'permissible U1 or U2'}
NO_DATA = 'data for this check'
# Results that a balanced load flow does not give for a circuit with one or two phases
LOAD_FLOW_RESULTS = ('loading_percent_max', 'pl_perc_max', 'delv_perc_max', 'i_n_ka_max', 'i_ka_max')
NO_UNBALANCED_RUN = 'unbalanced load flow, which a circuit with one or two phases needs'
# Why a load flow result is not there (the notes of the load flow)
NOT_CALCULATED = {NOTE_NOT_CONVERGED: 'load flow result, as no solution was found for this part of the network',
                  NOTE_NO_DATA: 'load flow result, as data of a neutral or protective conductor is not known',
                  NOTE_OPEN_NEUTRAL: 'load flow result, as no neutral conductor reaches some of the loads',
                  NOTE_NO_REFERENCE: 'load flow result, as no grid or generator holds the voltage here',
                  NOTE_NO_SUPPLY: 'load flow result, as there is no supply from a grid or generator',
                  NOTE_GENERATOR: 'load flow result, as an unbalanced load flow is not possible with a generator in service',
                  NOTE_NO_NEUTRAL: 'IN, as the impedance of a neutral is not known'}


def missing_reason(expression, element, over):
    """The missing data of a value ``expression`` read from ``element`` (of an
    input that runs ``over`` it), in plain words: the first field or result in
    it that is not there or empty"""
    # Step 1: whose data it is
    if over == SELF:
        whose = ''
    elif over == UPSTREAM_NODE:
        whose = ' at the source end'
    elif over == DOWNSTREAM_NODE:
        whose = ' at the load end'
    else:
        whose = ' of %s' % element.fields['ref']['value']
    # Step 2: the inputs and results it reads
    for code in re.findall(r'\be\.f\.(\w+)', expression):
        field = element.fields.get(code)
        if field is None or field.get('value') in (None, ''):
            return (field['caption'] if field else code) + whose
    for code in re.findall(r'\be\.r\.(\w+)', expression):
        field = element.res_fields.get(code)
        if field is None:
            if not element.res_fields:
                return 'analysis results' + whose
            if code in LOAD_FLOW_RESULTS and 'load_flow_note' in element.res_fields:
                note = element.res_fields['load_flow_note']['value']
                if note in NOT_CALCULATED:
                    return NOT_CALCULATED[note] + whose
                # The problem of a circuit behind a single-phase transformer
                return 'load flow result, as ' + note.removeprefix(NOTE_NOT_POSSIBLE)
            if code in LOAD_FLOW_RESULTS and 'circuit_phases' in element.res_fields:
                return NO_UNBALANCED_RUN
            return RESULT_NAMES.get(code, code) + whose
        if field.get('value') is None:
            return (field.get('caption') or RESULT_NAMES.get(code, code)) + whose
    # Step 3: curves and the earthing values
    if 'e.damage_model' in expression:
        if 'lower' not in expression:
            return 'damage curve' + whose
        return ('inrush curve' if element.code in constants.TRAFO_ELEMENT_CODES else 'starting curve') + whose
    if 'e.neutral_rating_ka' in expression:
        return 'neutral conductor rating' + whose
    if 'e.rating_covered' in expression:
        return 'current rating for the size and installation method' + whose
    for name, index in re.findall(r'\bg\.(\w+)(\[\d\])?', expression):
        if name + index in EARTHING_NAMES:
            return EARTHING_NAMES[name + index]
    return NO_DATA


def absent_field(expression, element):
    """The first input field that ``expression`` reads but the element type
    does not have, or None. Such a value can never be entered, so it is not
    missing data: the value is None, and the rule gives its old verdict."""
    for code in re.findall(r'\be\.f\.(\w+)', expression):
        if code not in element.fields:
            return code
    return None


def rule_expressions(rules):
    """All expressions of ``rules`` (``{caption: Rule}``, for validation)"""
    expressions = []
    for rule in rules.values():
        expressions += rule.expressions()
    return expressions

_IEC_43 = 'IEC 60364-4-43 '
_DISCONNECTION_CLAUSE = 'IEC 60364-4-41 411.3.2, Table 41.1'
_SELECTIVITY_CLAUSE = 'IEC 60364-5-53 536.4.1; IEC 60947-2 Annex A'

# What a circuit is made of (V-06 to V-08)
CIRCUIT_CODES = (*constants.LINE_ELEMENT_CODES, *constants.SWITCH_ELEMENT_CODES, 'element_co_switch',
                 *constants.TRAFO_ELEMENT_CODES)

# The electrical rules (ADR 0061, ADR 0065 P5); the earthing rules are in
# earthingrules.RULES.
# The rules that read the line curve of a device (L-04, L-09, T-02, T-03, V-02, V-03) use
# the nearest device with overcurrent protection. They pass over an RCCB, which has
# no line curve (backlog C120). Rules for faults to earth use the clearing device.
ELECTRICAL_RULES = (
    # LINES
    # L-01: the cable size and installation method have a published rating (IS
    # 732:2019 Tables 21 to 32, ADR 0041); without one the line has no current
    # rating
    Rule('L-01', 'Current rating given by IS 732 for the size and method', 'IS 732:2019 Tables 21 to 32',
         ['element_line_cable'],
         inputs={'rating_covered': Each(SELF, 'e.rating_covered')},
         check='rating_covered'),
    Rule('L-02', 'Line loading % < 100%', _IEC_43 + '433.1', constants.LINE_ELEMENT_CODES,
         inputs={'loading_perc': Each(SELF, 'e.r.loading_percent_max')},
         check='loading_perc <= 100'),
    Rule('L-03', 'Line loss % < X %', None, constants.LINE_ELEMENT_CODES,
         inputs={'loss_perc': Each(SELF, 'e.r.pl_perc_max')},
         check='loss_perc <= sr.line_max_loss', limits=(('line_max_loss', '%'),)),
    # L-04: the device above protects the phase conductors of the line. Two checks in one rule
    # (model/lineprotection.py, ADR 0093); the message says which part failed:
    # - Overload (433.1): rated current up to Iz, sure to trip at 1.45 Iz. Two numbers.
    # - Short circuit (434.5.2): the trip curve against the damage curve, from the smallest to
    #   the largest fault, faults to earth included. Each fault is taken as the device sees it,
    #   also through a transformer. A current-limiting device with let-through data that
    #   clears the largest fault in under 0.1 s (ADR 0059) is checked by its curve down to
    #   0.1 s, and by its let-through I²t against k²S² (Icw² x 1 s for bus trunking).
    # Not checked if nothing is wrong, but a smallest fault, the short-time current rating (ADR
    # 0092) or the let-through energy of a fault beyond the damage curve (ADR 0077) is not known.
    # Faults below 1.45 Iz have no damage curve. L-09 checks that they trip the device.
    Rule('L-04', 'Line protection by upstream breaker', _IEC_43 + '433.1, 434.5.2', constants.LINE_ELEMENT_CODES,
         inputs={'device': Each(OVERCURRENT_DEVICE, {'line_protected': 'd.line_protected'})},
         check='device.line_protected',
         none_found='There is no breaker or fuse with overcurrent protection above the line'),
    # L-05, L-06: the protective conductor withstands the earth fault for the
    # time the device takes to clear it: k·S / sqrt(t) > I. L-05 at the largest
    # earth fault, at the line origin; with let-through data and clearing in
    # under 0.1 s (ADR 0059) the let-through I²t is tested against k²S² of the
    # protective conductor instead of the clearing time. L-06 at the smallest
    # earth fault, at the far end, where the device takes longest to clear
    # (IEC 60364-5-54 543.1.2). The device reads the current at its own voltage
    # (factors from_origin and from_far_end), and the part of it (lg_share) that
    # it sees through a transformer. Without a trip curve they fail. Without a short-time
    # current rating of the protective conductor they are not checked (p.pe_rating_known).
    Rule('L-05', CPE_MAX, 'IEC 60364-5-54 543.1.2; ' + _IEC_43 + '434.5.2', constants.LINE_ELEMENT_CODES,
         inputs={'device': Each(CLEARING_DEVICE, {'curve': 'd.lg_model', 'from_origin': 'd.from_origin',
                                                  'lg_share': 'd.lg_share'}),
                 'fault': Each(UPSTREAM_NODE, {'ik1_max_a': 'e.r.ikss_ka_1ph_max*1000'}),
                 'cpe_rating_a': Each(SELF, 'e.f.cpe_sc_current_rating * e.f.parallel * 1000')},
         check="device.curve is not None and p.pe_rating_known and "
               "cpe_rating_a / max(device.curve.get_time(fault.ik1_max_a*device.from_origin*device.lg_share))**0.5 > fault.ik1_max_a "
               "if p.lt_i2t_pe is None else p.pe_rating_known and p.lt_i2t_pe <= cpe_rating_a**2",
         fault_currents=True),
    Rule('L-06', CPE_MIN, 'IEC 60364-5-54 543.1.2', constants.LINE_ELEMENT_CODES,
         inputs={'device': Each(CLEARING_DEVICE, {'curve': 'd.lg_model', 'from_far_end': 'd.from_far_end',
                                                  'lg_share': 'd.lg_share'}),
                 'fault': Each(DOWNSTREAM_NODE, {'ik1_min_a': 'e.r.ikss_ka_1ph_min*1000'}),
                 'cpe_rating_a': Each(SELF, 'e.f.cpe_sc_current_rating * e.f.parallel * 1000')},
         check="device.curve is not None and p.pe_rating_known and "
               "cpe_rating_a / max(device.curve.get_time(fault.ik1_min_a*device.from_far_end*device.lg_share))**0.5 > fault.ik1_min_a",
         fault_currents=True, smallest_fault=True),
    # L-07: neutral current IN = power-flow neutral current and 3rd-harmonic
    # current 3*h*I (rms sum, different frequencies) against the neutral rating
    # (IEC 60364-4-43 431.2.3, ADR 0040), in a time series hour by hour
    # (ADR 0086). Only for an unbalanced load flow. A circuit of one phase
    # and neutral always needs it: Not checked without the result.
    Rule('L-07', 'Neutral current < Neutral conductor rating', _IEC_43 + '431.2.3', ['element_line_cable'],
         when="(c.to_neutral or l.unbalanced) and (e.f.neutral_xsec > 0 or e.f.cpe == 'Neutral')",
         inputs={'line': Each(SELF, {'in_ka': 'e.r.i_n_ka_max', 'harmonic_perc': 'e.f.perc_3rd_harm',
                                     'i_ka': 'e.r.i_ka_max', 'neutral_ka': 'l.neutral_ka',
                                     'neutral_rating_ka': 'e.neutral_rating_ka * e.f.parallel'})},
         check='line.neutral_ka <= line.neutral_rating_ka'),
    # L-08: the cut-off peak of a current-limiting upstream device (ADR 0059)
    Rule('L-08', 'Bus trunking peak withstand current > Peak fault current', 'IEC 61439-6', ['element_line_bus'],
         inputs={'withstand_a': Each(SELF, 'e.f.i_pk * e.f.parallel * 1000'),
                 'peak_a': Each(UPSTREAM_NODE, 'e.r.ipss_ka_3ph_max*1000')},
         check='withstand_a >= (peak_a if p.ip_cut is None else min(peak_a, p.ip_cut))',
         fault_currents=True),
    # L-09: the smallest fault between live conductors (L-L, and L-N with a neutral),
    # at the far end of the line, is cleared before the conductors reach the highest
    # temperature they withstand (ADR 0091, model/conductorheating.py). It fails too if this fault
    # is not sure to trip the device, whatever the line can carry. For L-N the
    # size of the neutral counts. With a reduced neutral all L-N faults up to the largest at
    # the origin are checked (ADR 0092). L-04 looks at the phase conductors only, and not at
    # faults below 1.45 Iz. Without overcurrent protection above, L-04 fails
    # already, so this rule does not apply.
    Rule('L-09', HEATING, _IEC_43 + '434.5.2, 431.2', constants.LINE_ELEMENT_CODES,
         inputs={'device': Each(OVERCURRENT_DEVICE, {'clearing_s': 'd.clearing_s', 'withstand_s': 'd.withstand_s'})},
         check='device.clearing_s <= device.withstand_s', if_none_found='skip',
         fault_currents=True, smallest_fault=True),
    # TRANSFORMERS
    Rule('T-01', 'Transformer loading % < 100%', 'IEC 60076-7', ['element_transformer', constants.TRAFO_1PH_CODE],
         inputs={'loading_perc': Each(SELF, 'e.r.loading_percent_max')},
         check='loading_perc <= 100'),
    # T-02: the HV device must clear before the damage curve for both fault
    # types, up to the largest faults on the LV side. The damage curve is in
    # amperes at the rated LV voltage, so the device currents are referred to
    # it. For an LV fault of one phase, to earth or to the neutral, the HV device
    # sees only a share (lg_share, 1/sqrt(3) for Dyn), so its curve shifts right by
    # 1/share (backlog C10). In TT and IT the fault to earth is small, and the one to
    # the neutral decides (ADR 0091), so the larger of the two is checked. Last,
    # neutral_known: without a value for the fault to the neutral the rule is not
    # checked, unless another fault fails it. A fault not above the rated current does
    # no damage (below_start, backlog C119). Between the rated current and the start
    # of the damage curve (2 times) nothing shows this, so the rule fails.
    Rule('T-02', 'Transformer protection by upstream breaker', 'IEC 60076-5; IEEE C57.109', ['element_transformer'],
         inputs={'transformer': Each(SELF, {'damage_curve': 'e.damage_model.linestring_upper_log',
                                            'rated_a': 'e.f.sn_mva*1000/(3**0.5*e.f.vn_lv_kv)'}),
                 'device': Each(OVERCURRENT_DEVICE, {'curve': 'd.line_curve', 'to_lv': 'd.to_lv',
                                                     'lg_share': 'd.lg_share'}),
                 'fault': Each(DOWNSTREAM_NODE, {'ik3_max_a': 'e.r.ikss_ka_3ph_max*1000',
                                                 'single_max_a': 'max(e.r.ikss_ka_1ph_max, n.ik_single_max)*1000'}),
                 'neutral_known': Each(DOWNSTREAM_NODE, 'n.neutral_known')},
         check="device.curve.contains(transformer.damage_curve, curve='upper', direction='right', i_max=fault.ik3_max_a, "
               "scale=device.to_lv, below_start=fault.ik3_max_a <= transformer.rated_a) and "
               "(not fault.single_max_a > 0 or device.curve.contains(transformer.damage_curve, curve='upper', direction='right', "
               "i_max=fault.single_max_a, scale=device.to_lv/device.lg_share, "
               "below_start=fault.single_max_a <= transformer.rated_a)) and neutral_known",
         fault_currents=True),
    # T-03: the inrush current of the transformer does not trip the HV device
    Rule('T-03', 'Transformer inrush current coordination with upstream breaker', None, ['element_transformer'],
         inputs={'transformer': Each(SELF, {'inrush_curve': 'e.damage_model.linestring_lower_log'}),
                 'device': Each(OVERCURRENT_DEVICE, {'curve': 'd.line_curve', 'to_lv': 'd.to_lv'})},
         check="device.curve.contains(transformer.inrush_curve, curve='lower', direction='left', scale=device.to_lv)"),
    # Single-phase transformers have no damage or inrush curve yet (ADR 0086), so the
    # checks of T-02 and T-03 are always *Not checked* for them, never left out in silence
    Rule('T-02', 'Single-phase transformer protection by upstream breaker', 'IEC 60076-5', [constants.TRAFO_1PH_CODE],
         inputs={'damage_curve': Each(SELF, 'e.damage_model.linestring_upper_log')},
         check='damage_curve is not None'),
    Rule('T-03', 'Single-phase transformer inrush current coordination with upstream breaker', None, [constants.TRAFO_1PH_CODE],
         inputs={'inrush_curve': Each(SELF, 'e.damage_model.linestring_lower_log')},
         check='inrush_curve is not None'),

    # PROTECTION AND SELECTIVITY
    # P-01, P-02: the clearing device trips within the time limit of the circuit
    # (IEC 60364-4-41 Table 41.1, ADR 0037). In IT zones rules E-17 and E-18
    # check the disconnection instead (g.second_fault).
    # The device must clear the lowest L-G fault in the circuit it protects (ADR 0059
    # addendum A2). The time limit is for faults to earth: L-L and L-N are checked by
    # L-09 (ADR 0091). The rules do not apply where the devices are not meant to clear
    # an earth fault (g.no_fault_to_disconnect). The fault onto a
    # return conductor connected at the source end only counts as L-G where it is
    # lower (ADR 0046). If a transformer lies between the device and the
    # circuit, the fault current is converted to what flows at the device. Both
    # currents come from Disconnection.trip_values: trip_a trips the device
    # within the limit, fault_a is the fault current at the device.
    Rule('P-01', DISC_LINE, _DISCONNECTION_CLAUSE, constants.LINE_ELEMENT_CODES,
         when='not g.second_fault and not g.no_fault_to_disconnect',
         inputs={'device': Each(CLEARING_DEVICE, {'trip_a': 'd.trip_a', 'fault_a': 'd.fault_a'})},
         check='device.trip_a < device.fault_a',
         fault_currents=True, smallest_fault=True),
    Rule('P-02', DISC_LOAD, _DISCONNECTION_CLAUSE, constants.LOAD_ELEMENT_CODES,
         when='not g.second_fault and not g.no_fault_to_disconnect',
         inputs={'device': Each(CLEARING_DEVICE, {'trip_a': 'd.trip_a', 'fault_a': 'd.fault_a'})},
         check='device.trip_a < device.fault_a',
         fault_currents=True, smallest_fault=True),
    # P-03: breaking capacity against the largest fault on the load side that can
    # occur on the circuit: between phases, to earth or to the neutral
    # (NodeFaults.ik_max). The earth fault is read too, so that the rule is not
    # checked where it could not be worked out.
    Rule('P-03', 'Device breaking capacity > Maximum fault current', _IEC_43 + '434.5.1',
         constants.PROTECTION_ELEMENT_CODES,
         inputs={'breaking_a': Each(SELF, 'e.f.Isc*1000'),
                 'fault_a': Each(DOWNSTREAM_NODE, 'max(e.r.ikss_ka_1ph_max, n.ik_max)*1000')},
         check='breaking_a > fault_a',
         fault_currents=True, largest_fault=True),
    # P-04, P-05: selectivity with the nearest upstream device (ADR 0059), worked
    # out by model/selectivity.py with the analysis results: fails when the
    # curves overlap at 0.1 s or more; a selectivity limit Is below the largest
    # fault is partial selectivity, a warning
    Rule('P-04', SELECTIVITY, _SELECTIVITY_CLAUSE, constants.PROTECTION_ELEMENT_CODES,
         when="e.r.sel_result != ''",
         inputs={'selectivity': Each(SELF, 'e.r.sel_result')},
         check="selectivity != 'Not selective'"),
    Rule('P-05', PARTIAL_SELECTIVITY, _SELECTIVITY_CLAUSE, constants.PROTECTION_ELEMENT_CODES,
         when="e.r.sel_result in ('Total', 'Partial')",
         inputs={'selectivity': Each(SELF, 'e.r.sel_result')},
         check="selectivity != 'Partial'", level=WARNING),
    # VOLTAGE AND LOADS
    Rule('V-01', 'Voltage drop % < X %', 'IEC 60364-5-52 525', constants.LOAD_ELEMENT_CODES,
         inputs={'drop_perc': Each(UPSTREAM_NODE, 'e.r.delv_perc_max')},
         check='drop_perc <= sr.max_voltage_drop', limits=(('max_voltage_drop', '%'),)),
    # V-02: the device that clears a fault protects the motor, up to the largest
    # fault at its terminals; checked again with the share of a fault of one
    # phase that the device sees through a transformer, as in L-04
    Rule('V-02', 'Motor protection by upstream breaker', 'IEC 60947-4-1', constants.MOTOR_ELEMENT_CODES,
         inputs={'motor_curve': Each(SELF, 'e.damage_model.linestring_upper_log'),
                 'device': Each(OVERCURRENT_DEVICE, {'curve': 'd.line_curve', 'to_line': 'd.to_line',
                                                     'lg_share': 'd.lg_share'}),
                 'fault': Each(UPSTREAM_NODE, {'ik_max_a': 'max(e.r.ikss_ka_1ph_max, n.ik_max)*1000',
                                               'single_max_a': 'max(e.r.ikss_ka_1ph_max, n.ik_single_max)*1000'})},
         check="device.curve.contains(motor_curve, curve='upper', direction='right', i_max=fault.ik_max_a, "
               "scale=device.to_line) "
               "and (device.lg_share >= 1 or not fault.single_max_a > 0 or device.curve.contains(motor_curve, curve='upper', "
               "direction='right', i_max=fault.single_max_a, scale=device.to_line/device.lg_share, below_start=True))",
         fault_currents=True),
    # V-03: the starting current of the motor does not trip the device
    Rule('V-03', 'Motor inrush current coordination with upstream breaker', 'IEC 60947-4-1',
         constants.MOTOR_ELEMENT_CODES,
         inputs={'motor_curve': Each(SELF, 'e.damage_model.linestring_lower_log'),
                 'device': Each(OVERCURRENT_DEVICE, {'curve': 'd.line_curve', 'to_line': 'd.to_line'})},
         check="device.curve.contains(motor_curve, curve='lower', direction='left', scale=device.to_line)"),
    # V-04: a three phase load is fed through a three phase device. Without a
    # device above, there is nothing to check and the rule passes (but not without a supply,
    # where the device above is not known).
    Rule('V-04', 'Three phase load connected to three phase line', None, ('element_load', 'element_async_motor_3ph'),
         inputs={'poles': Each(UPSTREAM, 'e.f.poles', constants.PROTECTION_ELEMENT_CODES)},
         check="poles not in ('SP', 'SPN', 'DP')", if_none_found='pass'),
    # V-05 to V-08: phases of the circuits (ADR 0086 D5), worked out by
    # model/circuitphases.py. They do not apply without supply. V-05: a load with
    # an open phase fails too, as no phase is assumed.
    Rule('V-05', 'Phase of the load is set and is part of its circuit', None, constants.CIRCUIT_LOAD_CODES,
         when="c.supplied and e.f.in_service and (c.single_phase or c.reduced)",
         check='c.load_fits'),
    # V-06: going downstream a circuit can only lose phases
    Rule('V-06', 'Phases of the device or line are part of the circuit above', None, CIRCUIT_CODES,
         when='c.supplied and (c.sets_phases or not c.fits_above)', check='c.fits_above'),
    # V-07: otherwise there is a short circuit between the phases
    Rule('V-07', 'Circuits connected together have the same phases', None, CIRCUIT_CODES,
         when='c.supplied and (c.sets_phases or not c.same_phases)', check='c.same_phases'),
    Rule('V-08', 'A single-phase cable or overhead line, or a device with one or two poles, needs its circuit phases set', None, CIRCUIT_CODES,
         when='c.supplied and c.two_wire', check="c.phases != 'ABC'", level=WARNING),
    # V-09, V-10: the load of a generator (ADR 0094). pandapower does not hold it to its rating. That
    # goes for one that supplies its network alone, and for one in parallel with a grid, which gives
    # the reactive power that keeps its voltage. The message says what is wrong, with the values.
    Rule('V-09', 'Generator is not overloaded (S up to Sn, P up to Sn x PF)', None, ['element_generator'],
         when='e.f.in_service', inputs={'within_rating': Each(SELF, 'l.generator_within_rating')}, check='within_rating'),
    Rule('V-10', 'Generator feeds both active and reactive power into the network', None, ['element_generator'],
         when='e.f.in_service', inputs={'gives_power': Each(SELF, 'l.generator_gives_power')}, check='gives_power',
         level=WARNING),
    # V-11: the voltage itself, which V-01 does not see: behind a transformer with a wrong tap it can be too low with a
    # small drop. The drop is read first only because it is missing wherever the voltage is, and says why. No clause:
    # IEC 60038 gives a range for the supply terminals and not for the loads.
    Rule('V-11', 'Voltage at the load is from X % to Y % of the nominal voltage', None, constants.LOAD_ELEMENT_CODES,
         inputs={'voltage': Each(UPSTREAM_NODE, {'drop_perc': 'e.r.delv_perc_max',
                                                 'within_limits': 'l.load_voltage_within_limits'})},
         check='voltage.within_limits', level=WARNING, limits=(('min_load_voltage', '%'), ('max_load_voltage', '%'))),
)

electrical_rules = {rule.caption: rule for rule in ELECTRICAL_RULES}
# Every rule by caption: its ID, group, clause and level
RULES = dict(electrical_rules, **earthingrules.earthing_rules)


def _sort_key(caption):
    """Order of the rules in the results: by group (L, T, P, V, E), then
    number, then caption"""
    info = RULES.get(caption)
    if info is None:
        return (9, 999, caption)
    group, number = info.id.split('-')
    return ('LTPVE'.index(group) if group in 'LTPVE' else 9, int(number), caption)


def enabled_rules(rules, rules_settings):
    """``rules`` without those of the groups switched off in the *Rules
    Check* settings (ADR 0061)"""
    return {caption: rule for caption, rule in rules.items()
            if group_enabled(RULES.get(caption), rules_settings)}


def by_caption(results):
    """:class:`ruleinfo.RuleResult` list as ``(passed, failed,
    not_checked)``: ``{caption: set(eid, ...)}`` for the first two,
    ``{caption: {eid: reason}}`` for the rules that could not be checked for
    want of data (ADR 0065 D3). ``failed`` holds the warnings too, and, under
    :data:`PROGRAM_ERROR`, the elements not checked because of an error in the
    code."""
    passed, failed, not_checked = {}, {}, {}
    for result in results:
        caption = result.rule.caption
        if result.status == ruleinfo.NOT_CHECKED:
            not_checked.setdefault(caption, {})[result.ekey] = result.reason
        elif result.status == ruleinfo.PASSED:
            passed.setdefault(caption, set()).add(result.ekey)
        elif result.status == ruleinfo.PROGRAM_ERROR:
            failed.setdefault(PROGRAM_ERROR % caption, set()).add(result.ekey)
        else:
            failed.setdefault(caption, set()).add(result.ekey)
    return passed, failed, not_checked


def rules_check(context, sim_settings, rules_settings, rules):
    """The results of :func:`check_rules` :func:`by_caption`"""
    return by_caption(check_rules(context, sim_settings, rules_settings, rules))


def check_rules(context, sim_settings, rules_settings, rules, ekeys=None):
    """Run the ``rules`` (``{caption: Rule}``, see :class:`ruleinfo.Rule`) on
    every element of the network.

    INPUT:
    context        : AnalysisContext (network and what the analysis worked out)
    sim_settings   : Simulation settings
    rules_settings : Rules check settings
    ekeys          : keys of the elements to check, or None for all

    OUTPUT:
    List of :class:`ruleinfo.RuleResult`, one for each rule and element it
    applies to, in the order of the elements. A failed rule of the warning
    level has the status *warning*. An error in the code while a rule is
    checked is a status of its own.

    Every expression can read ``sr`` and ``ss`` (rules and simulation
    settings), ``g``, the earthing values of the element being checked (see
    ``earthingrules.EarthingView``), ``p``, its let-through values (see
    ``letthrough.LetThroughView``), ``c``, the phases of its circuit (see
    ``circuitphases.CircuitView``), and ``l``, its load flow
    (:class:`LoadFlowView`).
    """

    # Rule expressions are code defined: an expression the policy rejects is
    # a programming error and is reported, not skipped silently
    for expression in rule_expressions(rules):
        compile_expression(expression, RULES_POLICY)

    def eval_(expression_, dict_file):
        """Evaluate a condition. Returns None if data for it is missing, for
        example a result that is not available (``ExpressionError``): the rule
        then does not apply. Any other exception is an error in the code. It is
        not caught here, but reported by the loop at the end."""
        try:
            return evaluate(expression_, dict_file, RULES_POLICY)
        except ExpressionError:
            return None

    def read_value(expression, variables, each, element):
        """One value of an input, or :class:`Missing` if it cannot be read or
        is None"""
        try:
            value = evaluate(expression, variables, RULES_POLICY)
        except FailsRule as error:
            return Missing(str(error), fails=True, shown=isinstance(
                error, (GeneratorNotAsRated, LineNotProtected, TooSmallToTrip, VoltageOutsideLimits)))
        except MissingData as error:
            return Missing(error.reason)
        except ExpressionError:
            value = None
        if value is None:
            # A field the element type does not have cannot be entered: the
            # value is None and the check runs on it, as before D3. Otherwise
            # the value is missing data.
            absent = absent_field(expression, element)
            if absent is not None:
                return Missing('%s has no %s' % (element.fields['ref']['value'], absent), as_none=True)
            return Missing(missing_reason(expression, element, each.over))
        return value

    def read_values(values, variables, each, element):
        """Values of one input for one element: one value, or
        :class:`InputValues`. With several values the whole input is missing
        if one of them is, as the input cannot be used without it."""
        if not isinstance(values, dict):
            return read_value(values, variables, each, element)
        result = dict()
        for name, expression in values.items():
            value = read_value(expression, variables, each, element)
            if isinstance(value, Missing):
                return value
            result[name] = value
        return InputValues(result)

    network = context.network
    results = []
    ss = FieldDict(sim_settings)
    sr = FieldDict(rules_settings)

    # Earthing values of each element (``g`` in the expressions)
    earthing_data = earthingrules.RuleData(context)

    def input_elements(each, eid):
        """``{ekey: element}`` that one input runs over"""
        if each.over == SELF:
            return {eid: network.base_elements[eid]}
        if each.over == UPSTREAM:
            return network.topology.nearest_above(eid, tuple(each.codes))
        if each.over == DOWNSTREAM:
            return network.topology.nearest_below(eid, tuple(each.codes))
        if each.over == CLEARING_DEVICE:
            return network.topology.devices_above(eid, CLEARING)
        if each.over == OVERCURRENT_DEVICE:
            return network.topology.devices_above(eid, OVERCURRENT)
        if each.over == SECOND_FAULT_DEVICE:
            return network.topology.devices_above(eid, SECOND_EARTH_FAULT)
        if each.over == UPSTREAM_NODE:
            return network.get_upstream_node_of_element(eid)
        if each.over == DOWNSTREAM_NODE:
            return network.get_downstream_node_of_element(eid)
        raise ValueError('Unknown kind of rule input %r' % (each.over,))

    def check_rule(rule, eid, element, g, p, c):
        """Result of one rule for one element: ``(PASSED, note or None)``, ``(FAILED, what is wrong
        or None)``, ``(NOT_CHECKED, reason)`` or None where the rule does not apply"""
        base = {'sr': sr, 'ss': ss, 'g': g, 'p': p, 'c': c, 'l': LoadFlowView(context, eid, sr)}

        # Step 1: does the rule apply to the element? Missing data here means
        # that it does not (for example L-07 without an unbalanced power flow).
        if element.code not in rule.codes or not eval_(rule.when, dict(base, e=Element(element))):
            return None
        # Without a supply from a grid or generator no fault current is known, so nothing to pass or fail
        if rule.fault_currents and without_supply(element):
            return NOT_CHECKED, missing_fault_current(element)

        # Step 2: the values of each input, for each element it runs over. An
        # input that finds no element decides the rule at once (fails, or
        # passes or does not apply, by if_none_found); later inputs are not
        # read. No element is not missing data (owner, 2026-12-23): a line
        # with no protective device above fails.
        names, value_lists = [], []
        for name, each in rule.inputs.items():
            found = input_elements(each, eid)
            if not found:
                if rule.if_none_found == 'skip':
                    return None
                if each.over in (UPSTREAM, *ruleinfo.DEVICE_KINDS) and without_supply(element):
                    # Which device is above follows from the supply, and there is none
                    return NOT_CHECKED, ruleinfo.NO_DEVICE_ABOVE
                if rule.if_none_found == 'pass':
                    return PASSED, None
                return FAILED, rule.none_found or None
            values = []
            for key, found_element in found.items():
                variables = dict(base, e=Element(found_element))
                if each.over in (CLEARING_DEVICE, SECOND_FAULT_DEVICE):
                    variables['d'] = disconnection.DeviceView(context.disconnection, eid, key)
                elif each.over == OVERCURRENT_DEVICE:
                    variables['d'] = conductorheating.OvercurrentView(context.conductor_heating, context.disconnection,
                                                                      eid, key, context.line_protection)
                elif each.over in (UPSTREAM_NODE, DOWNSTREAM_NODE):
                    variables['n'] = NodeFaultView(found_element, each.over)
                value = read_values(each.values, variables, each, found_element)
                if (isinstance(value, Missing) and not value.fails and rule.fault_currents
                        and without_supply(found_element)):
                    # The load side of an open device whose other side has a supply
                    value = Missing(missing_fault_current(found_element))
                values.append(value)
            names.append(name)
            value_lists.append(values)

        # Step 3: the check must hold for every combination of the values. A
        # missing input is left out of the names, so a check that reads it
        # stops there. That gives Not checked, unless the input is a device
        # without a trip curve, which fails the rule (D1). A check that does not
        # read the missing input is decided as usual. Failed wins over Not
        # checked.
        reasons = []
        for combination in itertools.product(*value_lists):
            namespace = dict(base)
            missing = dict()
            as_none = False
            for name, value in zip(names, combination):
                if isinstance(value, Missing) and value.as_none:
                    # Old behaviour: None in the check, and a check that
                    # cannot use it fails
                    namespace[name] = None
                    as_none = True
                elif isinstance(value, Missing):
                    missing[name] = value
                else:
                    namespace[name] = value
            try:
                passed = evaluate(rule.check, namespace, RULES_POLICY)
            except UndefinedName as error:
                if error.name not in missing:
                    raise  # a name no input gives: an error in the rule
                if missing[error.name].fails:
                    return FAILED, missing[error.name].reason if missing[error.name].shown else None
                reasons.append(missing[error.name].reason)
                continue
            except MissingData as error:
                # The check itself says what it lacks
                reasons.append(error.reason)
                continue
            except ExpressionError:
                if as_none:
                    return FAILED, None
                # A value in the check itself cannot be used (for example a
                # let-through value that is not there)
                reasons.append(next(iter(missing.values())).reason if missing else NO_DATA)
                continue
            if not passed:
                return FAILED, None
        if reasons:
            return NOT_CHECKED, '; '.join(dict.fromkeys(reasons))
        # A pass with a smallest fault that is calculated too high says nothing
        missing = context.fault_zones.smallest_fault_missing(eid) if rule.smallest_fault else None
        # Neither does one with the whole current, if each device above carries only a part of it
        missing = missing or (context.fault_zones.parts_missing(eid) if rule.reads_devices else None)
        if missing is not None:
            return NOT_CHECKED, missing
        return passed_with_note(rule, eid)

    def check_each_side(rule_caption, rule, eid, sides):
        """The worst outcome of a rule for the two sides of an element that is fed from both: each
        side with its own fault current and the devices that lie there (:mod:`supplysides`)"""
        found = [result for side in sides
                 for result in check_rules(side.context, sim_settings, rules_settings, {rule_caption: rule}, {side.ekey})]
        if not found:
            return None
        order = (ruleinfo.PASSED, ruleinfo.NOT_CHECKED, ruleinfo.PROGRAM_ERROR, ruleinfo.WARNED, ruleinfo.FAILED)
        worst = max(found, key=lambda result: order.index(result.status))
        if worst.status == ruleinfo.PROGRAM_ERROR:
            raise RuntimeError('Rule %s could not be checked for one side of %s' % (rule.id, eid))
        if worst.status == ruleinfo.PASSED:
            return passed_with_note(rule, eid)
        return (NOT_CHECKED if worst.status == ruleinfo.NOT_CHECKED else FAILED), worst.reason

    def passed_with_note(rule, eid):
        """The outcome of a rule that has passed"""
        return PASSED, inverters_left_out(network, eid) if rule.largest_fault else None

    for eid, element in network.base_elements.items():
        if ekeys is not None and eid not in ekeys:
            continue
        g = earthing_data.view(eid)
        p = context.let_through.view(eid)
        c = CircuitView(network, eid)
        for rule_caption, rule in rules.items():
            try:
                sides = context.supply_sides.of(eid) if rule.per_side and element.code in rule.codes else ()
                outcome = (check_each_side(rule_caption, rule, eid, sides) if sides
                           else check_rule(rule, eid, element, g, p, c))
            except Exception:
                # An error in the code, not missing data. List the element under
                # a separate heading, so that the user sees that this check was
                # not made and does not take it for a real result.
                log.exception('Rule %r could not be checked for element %s', rule_caption, eid)
                results.append(RuleResult(rule, eid, ruleinfo.PROGRAM_ERROR))
                continue
            if outcome is None:
                continue
            verdict, reason = outcome
            status = {PASSED: ruleinfo.PASSED, NOT_CHECKED: ruleinfo.NOT_CHECKED,
                      FAILED: ruleinfo.WARNED if rule.level == WARNING else ruleinfo.FAILED}[verdict]
            results.append(RuleResult(rule, eid, status, reason or ''))

    return results


def inverters_left_out(network, ekey):
    """Names the solar inverters that feed a fault at an element, as their current is not
    calculated (ADR 0098 part 1). None without any"""
    inverters = {key for gnode in network.element_nodes(ekey) for key in network.topology.supplies_of(gnode).inverters}
    refs = ', '.join(sorted(network.base_elements[key].fields['ref']['value'] for key in inverters))
    return ruleinfo.INVERTERS_LEFT_OUT % refs if refs else None


def earthing_rules_check(context):
    """Run only the earthing rules on an :class:`AnalysisContext` (for tests
    and checks of one model).

    Returns ``{caption: {'level': 'fail'|'warning', 'pass': set(ekey),
    'fail': set(ekey), 'not_checked': {ekey: reason}}}``. A caption appears
    only if the rule applied to at least one element."""
    passed, failed, not_checked = rules_check(context, {}, {}, earthingrules.earthing_rules)
    results = dict()
    for caption in earthingrules.earthing_rules:
        if caption in passed or caption in failed or caption in not_checked:
            results[caption] = {'level': earthingrules.earthing_rules[caption].level, 'pass': passed.get(caption, set()),
                                'fail': failed.get(caption, set()), 'not_checked': not_checked.get(caption, {})}
    return results


def electrical_rules_check(context, sim_settings, rules_settings):
    """Run the electrical and earthing rules on an analysis. The results are
    kept in ``context.rule_results``; return the messages for the diagnostics
    view, made from them"""
    rules = enabled_rules(dict(electrical_rules, **earthingrules.earthing_rules), rules_settings)
    results = check_rules(context, sim_settings, rules_settings, rules)
    context.rule_results = tuple(sorted(results, key=lambda result: _sort_key(result.rule.caption)))
    passed, failed, not_checked = by_caption(results)
    # A failed rule of the warning level is shown as a warning, not an error
    warnings = {caption: failed.pop(caption) for caption in list(failed)
                if caption in RULES and RULES[caption].level == WARNING}
    found = {}
    for result in results:
        if result.status != ruleinfo.NOT_CHECKED and result.reason:
            found.setdefault(result.rule.caption, {})[result.ekey] = result.reason
    return get_message_data_struct(context.network, passed, failed, warnings, not_checked, rules_settings, found)
