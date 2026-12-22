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

import itertools, logging, math

# local files import
from ..core import constants
from ..core.expressions import ExpressionError, ExpressionNotAllowed, compile_expression, evaluate
from ..core.fields import Element, FieldDict, FIELD_POLICY, element_attribute
from .protection import ProtectionModel
from . import earthingrules
from . import disconnection
from . import letthrough
from .protectionduty import refer
from .topology import CLEARING
from .ruleinfo import (CLEARING_DEVICE, CONSTANT, DOWNSTREAM, DOWNSTREAM_NODE, FAIL, SELF, UPSTREAM, UPSTREAM_NODE,
                       WARNING, Each, Rule, RuleInfo, from_tuple, group_enabled, rule_message)
# Get logger object
log = logging.getLogger(__name__)


# Helper functions and classes

def get_message_data_struct(network, results_dict_pass, results_dict_fail, results_dict_warning=None):
    """
    INPUT:
    results_dict  : Rules check result

    OUTPUT:
    Format: {'Electrical Rules Check': [
                    [{'message': 'Title goes here', 'type': 'warning'}, [['element', [(k1,k2), ...]]],
                    [{'message': 'Title goes here', 'type': 'error'}, [['element', [(k1,k2), ...]]],
                    ['Title goes here', [['element', [(k1,k2), ...]]],
                        ...
                    ]
            }
    """
    def get_message(results_dict, warning=False):
        message_list = []
        # Sorted by rule ID, so the results read group by group (ADR 0061)
        for caption, result_eids in sorted(results_dict.items(), key=lambda item: _sort_key(item[0])):
            ref_eid = ', '.join([network.base_elements[tuple(eid)].fields['ref']['value'] for eid in result_eids])
            message = rule_message(caption, RULE_INFO.get(caption), ref_eid)
            element_list = [['element', tuple(result_eids)]]
            if warning:
                message_list.append(({'message': message, 'type': 'warning'}, element_list))
            else:
                message_list.append((message, element_list))
        return message_list
    message_list_pass = get_message(results_dict_pass)
    message_list_fail = get_message(results_dict_fail, warning=True)
    message_data = {'Electrical Rules Check - Failed': message_list_fail}
    if results_dict_warning:
        message_data['Electrical Rules Check - Warnings'] = get_message(results_dict_warning, warning=True)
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

# Safe expression policy of rule expressions (ADR 0011): element fields and
# results (``e.f``, ``e.r``), element variables such as ``e.damage_model``,
# settings (``sr``, ``ss``), the earthing values of the element (``g``), its
# let-through values (``p``, ADR 0059), the faults of the element as a device
# above it sees them (``d``, only in clearing_device arguments), the protection
# model queries, ``refer(current, from_kv, to_kv)``, which converts a current
# to another voltage, and the named values of the rule inputs (``line.rating_a``)
RULES_POLICY = FIELD_POLICY.extend(
    functions={'refer': refer},
    attributes={Element: element_attribute,
                ProtectionModel: protection_attribute,
                InputValues: input_values_attribute,
                disconnection.DeviceView: disconnection.device_view_attribute,
                earthingrules.EarthingView: earthingrules.earthing_view_attribute,
                letthrough.LetThroughView: letthrough.let_through_view_attribute},
    methods={ProtectionModel: ('contains', 'get_current', 'get_time')})

# Rule captions used in more than one place. The rule ID and the standard
# clause are not part of the caption: see RULE_INFO (ADR 0061).
SELECTIVITY = 'Selectivity with upstream device'
PARTIAL_SELECTIVITY = 'Partial selectivity with upstream device'
# The two protective conductor checks: the largest earth fault (at the line
# origin, where a current-limiting device lets through its I²t) and the
# smallest (at the far end, where the device takes longest to clear)
CPE_MAX = 'Protective conductor withstands the maximum earth fault at the line origin (let-through I²t)'
CPE_MIN = 'Protective conductor withstands the minimum earth fault at the far end (longest clearing time)'
DISC_LINE = 'Automatic disconnection time of line < X s'
DISC_LOAD = 'Automatic disconnection time of load < X s'
# Heading for elements that could not be checked because of an error in the code
PROGRAM_ERROR = 'Not checked because of a program error: %s'
# Electrical rules in the old form shown as warnings, not failures
WARNING_RULES = frozenset()

def rule_expressions(rules):
    """All expressions of ``rules`` (``{caption: Rule}``, for validation)"""
    expressions = []
    for rule in rules.values():
        expressions += rule.expressions()
    return expressions

_electrical_rule_tuples = {
}

# ID, group and standard clause of each electrical rule (ADR 0061). The
# earthing rules have theirs in earthingrules.RULE_INFO.
_IEC_43 = 'IEC 60364-4-43 '
ELECTRICAL_RULE_INFO = {
}
_DISCONNECTION_CLAUSE = 'IEC 60364-4-41 411.3.2, Table 41.1'
_SELECTIVITY_CLAUSE = 'IEC 60364-5-53 536.4.1; IEC 60947-2 Annex A'

# Rules in the Rule form (ADR 0065 P5)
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
         check='loss_perc <= sr.line_max_loss'),
    # L-04: the device that clears a fault protects the line. Its trip curve lies
    # left of the line damage curve up to the largest fault at the line origin
    # (IEC 60364-4-43 434), and its rated current is not above the line rating.
    # A current-limiting device with let-through data that clears the largest
    # fault in under 0.1 s (ADR 0059): the curve check up to the current where
    # its curve reaches 0.1 s, and below that its let-through I²t at the largest
    # fault against k²S² (Icw² x 1 s for bus trunking).
    # If a transformer lies between the device and the line, the device sees
    # only a part of an L-G fault current (lg_share). It then takes longer to
    # trip, so its curve is also checked with the currents divided by that part.
    # The rated current of the device is converted to the voltage of the line
    # before it is compared.
    Rule('L-04', 'Line protection by upstream breaker', _IEC_43 + '433.1, 434.5.2', constants.LINE_ELEMENT_CODES,
         inputs={'line': Each(SELF, {'curve': 'e.damage_model.linestring_upper_log',
                                     'rating_a': 'e.f.max_i_ka * e.f.df * e.f.parallel * 1000'}),
                 'device': Each(CLEARING_DEVICE, {'curve': 'e.line_protection_model', 'rated_a': 'e.f.In',
                                                  'vn_kv': 'e.r.vn_kv', 'lg_share': 'd.lg_share'}),
                 # Fault at the origin of the line: largest current
                 'fault': Each(UPSTREAM_NODE, {'ik_max_a': 'max(e.r.ikss_ka_3ph_max, e.r.ikss_ka_1ph_max)*1000',
                                               'vn_kv': 'e.r.vn_kv', 'ik1_max_a': 'e.r.ikss_ka_1ph_max*1000'})},
         check="device.curve.contains(line.curve, curve='upper', direction='right', "
               "i_max=fault.ik_max_a if p.lt_i2t is None else min(fault.ik_max_a, refer(p.lt_curve_i_max, device.vn_kv, fault.vn_kv)), "
               "scale=refer(1, device.vn_kv, fault.vn_kv)) "
               "and (device.lg_share >= 1 or not fault.ik1_max_a > 0 or device.curve.contains(line.curve, curve='upper', direction='right', "
               "i_max=fault.ik1_max_a, scale=refer(1, device.vn_kv, fault.vn_kv)/device.lg_share)) "
               "and (p.lt_i2t is None or p.lt_i2t <= p.lt_k2s2) and line.rating_a >= refer(device.rated_a, device.vn_kv, fault.vn_kv)"),
    # L-05, L-06: the protective conductor withstands the earth fault for the
    # time the device takes to clear it: k·S / sqrt(t) > I. L-05 at the largest
    # earth fault, at the line origin; with let-through data and clearing in
    # under 0.1 s (ADR 0059) the let-through I²t is tested against k²S² of the
    # protective conductor instead of the clearing time. L-06 at the smallest
    # earth fault, at the far end, where the device takes longest to clear
    # (IEC 60364-5-54 543.1.2). The device reads the current at its own voltage,
    # and the part of it (lg_share) that it sees through a transformer.
    Rule('L-05', CPE_MAX, 'IEC 60364-5-54 543.1.2; ' + _IEC_43 + '434.5.2', constants.LINE_ELEMENT_CODES,
         inputs={'device': Each(CLEARING_DEVICE, {'curve': 'd.lg_model', 'vn_kv': 'e.r.vn_kv', 'lg_share': 'd.lg_share'}),
                 'fault': Each(UPSTREAM_NODE, {'ik1_max_a': 'e.r.ikss_ka_1ph_max*1000', 'vn_kv': 'e.r.vn_kv'}),
                 'cpe_rating_a': Each(SELF, 'e.f.cpe_sc_current_rating * e.f.parallel * 1000')},
         check="cpe_rating_a / max(device.curve.get_time(refer(fault.ik1_max_a, fault.vn_kv, device.vn_kv)*device.lg_share))**0.5 > fault.ik1_max_a "
               "if p.lt_i2t_pe is None else p.lt_i2t_pe <= cpe_rating_a**2"),
    Rule('L-06', CPE_MIN, 'IEC 60364-5-54 543.1.2', constants.LINE_ELEMENT_CODES,
         inputs={'device': Each(CLEARING_DEVICE, {'curve': 'd.lg_model', 'vn_kv': 'e.r.vn_kv', 'lg_share': 'd.lg_share'}),
                 'fault': Each(DOWNSTREAM_NODE, {'ik1_min_a': 'e.r.ikss_ka_1ph_min*1000', 'vn_kv': 'e.r.vn_kv'}),
                 'cpe_rating_a': Each(SELF, 'e.f.cpe_sc_current_rating * e.f.parallel * 1000')},
         check="cpe_rating_a / max(device.curve.get_time(refer(fault.ik1_min_a, fault.vn_kv, device.vn_kv)*device.lg_share))**0.5 > fault.ik1_min_a"),
    # L-07: neutral current IN = power-flow neutral current and 3rd-harmonic
    # current 3*h*I (rms sum, different frequencies) against the neutral rating
    # (IEC 60364-4-43 431.2.3, ADR 0040). Asymmetric power flow only: the
    # condition is false without the i_n_ka_max result.
    Rule('L-07', 'Neutral current < Neutral conductor rating', _IEC_43 + '431.2.3', ['element_line_cable'],
         when="e.r.i_n_ka_max >= 0 and (e.f.neutral_xsec > 0 or e.f.cpe == 'Neutral')",
         inputs={'line': Each(SELF, {'in_ka': 'e.r.i_n_ka_max', 'harmonic_perc': 'e.f.perc_3rd_harm',
                                     'i_ka': 'e.r.i_ka_max', 'neutral_rating_ka': 'e.neutral_rating_ka * e.f.parallel'})},
         check='(line.in_ka**2 + (3*line.harmonic_perc/100*line.i_ka)**2)**0.5 <= line.neutral_rating_ka'),
    # L-08: the cut-off peak of a current-limiting upstream device (ADR 0059)
    Rule('L-08', 'Bus trunking peak withstand current > Peak fault current', 'IEC 61439-6', ['element_line_bus'],
         inputs={'withstand_a': Each(SELF, 'e.f.i_pk * e.f.parallel * 1000'),
                 'peak_a': Each(UPSTREAM_NODE, 'e.r.ipss_ka_3ph_max*1000')},
         check='withstand_a >= (peak_a if p.ip_cut is None else min(peak_a, p.ip_cut))'),
    # TRANSFORMERS
    Rule('T-01', 'Transformer loading % < 100%', 'IEC 60076-7', ['element_transformer'],
         inputs={'loading_perc': Each(SELF, 'e.r.loading_percent_max')},
         check='loading_perc <= 100'),
    # T-02: the HV device must clear before the damage curve for both fault
    # types, up to the largest faults on the LV side. The damage curve is in
    # amperes at the rated LV voltage, so the device currents are referred to
    # it. For an LV line to earth fault the HV device sees only a share
    # (lg_share, 1/sqrt(3) for Dyn), so its curve shifts right by 1/share
    # (backlog C10).
    Rule('T-02', 'Transformer protection by upstream breaker', 'IEC 60076-5; IEEE C57.109', ['element_transformer'],
         inputs={'transformer': Each(SELF, {'curve': 'e.damage_model.linestring_upper_log', 'vn_lv_kv': 'e.f.vn_lv_kv'}),
                 'device': Each(CLEARING_DEVICE, {'curve': 'e.line_protection_model', 'vn_kv': 'e.r.vn_kv',
                                                  'lg_share': 'd.lg_share'}),
                 'fault': Each(DOWNSTREAM_NODE, {'ik3_max_a': 'e.r.ikss_ka_3ph_max*1000',
                                                 'ik1_max_a': 'e.r.ikss_ka_1ph_max*1000'})},
         check="device.curve.contains(transformer.curve, curve='upper', direction='right', i_max=fault.ik3_max_a, "
               "scale=refer(1, device.vn_kv, transformer.vn_lv_kv)) and "
               "(not fault.ik1_max_a > 0 or device.curve.contains(transformer.curve, curve='upper', direction='right', "
               "i_max=fault.ik1_max_a, scale=refer(1, device.vn_kv, transformer.vn_lv_kv)/device.lg_share))"),
    # T-03: the inrush current of the transformer does not trip the HV device
    Rule('T-03', 'Transformer inrush current coordination with upstream breaker', None, ['element_transformer'],
         inputs={'transformer': Each(SELF, {'curve': 'e.damage_model.linestring_lower_log', 'vn_lv_kv': 'e.f.vn_lv_kv'}),
                 'device': Each(CLEARING_DEVICE, {'curve': 'e.line_protection_model', 'vn_kv': 'e.r.vn_kv'})},
         check="device.curve.contains(transformer.curve, curve='lower', direction='left', "
               "scale=refer(1, device.vn_kv, transformer.vn_lv_kv))"),

    # PROTECTION AND SELECTIVITY
    # P-01, P-02: the clearing device trips within the time limit of the circuit
    # (IEC 60364-4-41 Table 41.1, ADR 0037). In IT zones rules E-17 and E-18
    # check the disconnection instead (g.second_fault).
    # The fault is Ik min of the device (ADR 0059 addendum A2): the lowest fault
    # in the circuit it protects, L-L or L-G as the earthing allows, or the fault
    # onto a return conductor connected at the source end only, where it is
    # lower (ADR 0046). If a transformer lies between the device and the
    # circuit, the fault current is converted to what flows at the device. Both
    # currents come from Disconnection.trip_check: trip_a trips the device
    # within the limit, fault_a is the fault current at the device.
    Rule('P-01', DISC_LINE, _DISCONNECTION_CLAUSE, constants.LINE_ELEMENT_CODES,
         when='not g.second_fault',
         inputs={'device': Each(CLEARING_DEVICE, {'trip_a': 'd.trip_a', 'fault_a': 'd.fault_a'})},
         check='device.trip_a < device.fault_a'),
    Rule('P-02', DISC_LOAD, _DISCONNECTION_CLAUSE, constants.LOAD_ELEMENT_CODES,
         when='not g.second_fault',
         inputs={'device': Each(CLEARING_DEVICE, {'trip_a': 'd.trip_a', 'fault_a': 'd.fault_a'})},
         check='device.trip_a < device.fault_a'),
    # P-03: breaking capacity against the largest fault on the load side
    Rule('P-03', 'Breaker short circuit current < Fault level', _IEC_43 + '434.5.1',
         constants.PROTECTION_ELEMENT_CODES,
         inputs={'breaking_a': Each(SELF, 'e.f.Isc*1000'),
                 'fault_a': Each(DOWNSTREAM_NODE, 'max(e.r.ikss_ka_3ph_max, e.r.ikss_ka_1ph_max)*1000')},
         check='breaking_a > fault_a'),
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
    Rule('V-01', 'Voltage drop  < X %', 'IEC 60364-5-52 525', constants.LOAD_ELEMENT_CODES,
         inputs={'drop_perc': Each(UPSTREAM_NODE, 'e.r.delv_perc_max')},
         check='drop_perc <= sr.max_voltage_drop'),
    # V-02: the device that clears a fault protects the motor, up to the largest
    # fault at its terminals; checked again with the share of an L-G fault that
    # the device sees through a transformer, as in L-04
    Rule('V-02', 'Motor protection by upstream breaker', 'IEC 60947-4-1', constants.MOTOR_ELEMENT_CODES,
         inputs={'motor_curve': Each(SELF, 'e.damage_model.linestring_upper_log'),
                 'device': Each(CLEARING_DEVICE, {'curve': 'e.line_protection_model', 'vn_kv': 'e.r.vn_kv',
                                                  'lg_share': 'd.lg_share'}),
                 'fault': Each(UPSTREAM_NODE, {'ik_max_a': 'max(e.r.ikss_ka_3ph_max, e.r.ikss_ka_1ph_max)*1000',
                                               'vn_kv': 'e.r.vn_kv', 'ik1_max_a': 'e.r.ikss_ka_1ph_max*1000'})},
         check="device.curve.contains(motor_curve, curve='upper', direction='right', i_max=fault.ik_max_a, "
               "scale=refer(1, device.vn_kv, fault.vn_kv)) "
               "and (device.lg_share >= 1 or not fault.ik1_max_a > 0 or device.curve.contains(motor_curve, curve='upper', "
               "direction='right', i_max=fault.ik1_max_a, scale=refer(1, device.vn_kv, fault.vn_kv)/device.lg_share))"),
    # V-03: the starting current of the motor does not trip the device
    Rule('V-03', 'Motor inrush current coordination with upstream breaker', 'IEC 60947-4-1',
         constants.MOTOR_ELEMENT_CODES,
         inputs={'motor_curve': Each(SELF, 'e.damage_model.linestring_lower_log'),
                 'device': Each(CLEARING_DEVICE, {'curve': 'e.line_protection_model', 'vn_kv': 'e.r.vn_kv'}),
                 'node_kv': Each(UPSTREAM_NODE, 'e.r.vn_kv')},
         check="device.curve.contains(motor_curve, curve='lower', direction='left', scale=refer(1, device.vn_kv, node_kv))"),
    # V-04: a three phase load is fed through a three phase device. Without a
    # device above, there is nothing to check and the rule passes.
    Rule('V-04', 'Three phase load connected to three phase line', None, ('element_load', 'element_async_motor_3ph'),
         inputs={'poles': Each(UPSTREAM, 'e.f.poles', constants.PROTECTION_ELEMENT_CODES)},
         check="poles not in ('SP', 'SPN', 'DP')", if_none_found='pass'),
)

# The rules still in the old tuple form, made into Rule objects (adapter,
# ADR 0065 P5)
electrical_rules = {caption: from_tuple(caption, rule, ELECTRICAL_RULE_INFO[caption],
                                        WARNING if caption in WARNING_RULES else FAIL)
                    for caption, rule in _electrical_rule_tuples.items()}
electrical_rules.update((rule.caption, rule) for rule in ELECTRICAL_RULES)
# Every rule by caption: its ID, group, clause and level
RULE_INFO = dict(electrical_rules, **earthingrules.earthing_rules)


def _sort_key(caption):
    """Order of the rules in the results: by group (L, T, P, V, E), then
    number, then caption"""
    info = RULE_INFO.get(caption)
    if info is None:
        return (9, 999, caption)
    group, number = info.id.split('-')
    return ('LTPVE'.index(group) if group in 'LTPVE' else 9, int(number), caption)


def enabled_rules(rules, rules_settings):
    """``rules`` without those of the groups switched off in the *Rules
    Check* settings (ADR 0061)"""
    return {caption: rule for caption, rule in rules.items()
            if group_enabled(RULE_INFO.get(caption), rules_settings)}


def rules_check(context, sim_settings, rules_settings, rules):
    """Run the ``rules`` (``{caption: Rule}``, see :class:`ruleinfo.Rule`) on
    every element of the network.

    INPUT:
    context        : AnalysisContext (network and what the analysis worked out)
    sim_settings   : Simulation settings
    rules_settings : Rules check settings

    OUTPUT:
    (passed, failed): ``{caption: set(eid, ...)}`` each. An element that could
    not be checked because of an error in the code is listed in ``failed``
    under :data:`PROGRAM_ERROR`.

    Every expression can read ``sr`` and ``ss`` (rules and simulation
    settings), ``g``, the earthing values of the element being checked (see
    ``earthingrules.EarthingView``), and ``p``, its let-through values (see
    ``letthrough.LetThroughView``).
    """

    # Rule expressions are code defined: an expression the policy rejects is
    # a programming error and is reported, not skipped silently
    for expression in rule_expressions(rules):
        compile_expression(expression, RULES_POLICY)

    def eval_(expression_, dict_file):
        """Evaluate an expression. Returns None if data for it is missing, for
        example a result that is not available (``ExpressionError``). Any other
        exception is an error in the code. It is not caught here, but reported
        by the loop at the end."""
        try:
            return evaluate(expression_, dict_file, RULES_POLICY)
        except ExpressionError:
            return None

    def read_values(values, variables):
        """Values of one input for one element: one value, or
        :class:`InputValues`. Missing data gives None; with several values the
        whole input is None, as one value missing makes the input unusable."""
        if not isinstance(values, dict):
            return eval_(values, variables)
        result = dict()
        for name, expression in values.items():
            try:
                result[name] = evaluate(expression, variables, RULES_POLICY)
            except ExpressionError:
                return None
        return InputValues(result)

    network = context.network
    results_dict_pass = dict()
    results_dict_fail = dict()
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
        if each.over == UPSTREAM_NODE:
            return network.get_upstream_node_of_element(eid)
        if each.over == DOWNSTREAM_NODE:
            return network.get_downstream_node_of_element(eid)
        raise ValueError('Unknown kind of rule input %r' % (each.over,))

    def check_rule(rule, eid, element, g, p):
        """Result of one rule for one element: True (passed), False (failed)
        or None where the rule does not apply"""
        base = {'sr': sr, 'ss': ss, 'g': g, 'p': p}

        # Step 1: does the rule apply to the element?
        if element.code not in rule.codes or not eval_(rule.when, dict(base, e=Element(element))):
            return None

        # Step 2: the values of each input, for each element it runs over. An
        # input that finds no element decides the rule at once (fails, or
        # passes for a rule with if_none_found 'pass'); later inputs are not read.
        names, value_lists = [], []
        for name, each in rule.inputs.items():
            if each.over == CONSTANT:
                values = [each.values]
            else:
                found = input_elements(each, eid)
                if not found:
                    return rule.if_none_found != FAIL
                values = []
                for key, found_element in found.items():
                    variables = dict(base, e=Element(found_element))
                    if each.over == CLEARING_DEVICE:
                        variables['d'] = disconnection.DeviceView(context.disconnection, eid, key)
                    values.append(read_values(each.values, variables))
            names.append(name)
            value_lists.append(values)

        # Step 3: the check must hold for every combination of the values
        for combination in itertools.product(*value_lists):
            if not eval_(rule.check, dict(base, **dict(zip(names, combination)))):
                return False
        return True

    for eid, element in network.base_elements.items():
        g = earthing_data.view(eid)
        p = context.let_through.view(eid)
        for rule_caption, rule in rules.items():
            try:
                passed = check_rule(rule, eid, element, g, p)
            except Exception:
                # An error in the code, not missing data. List the element under
                # a separate heading, so that the user sees that this check was
                # not made and does not take it for a real result.
                log.exception('Rule %r could not be checked for element %s', rule_caption, eid)
                results_dict_fail.setdefault(PROGRAM_ERROR % rule_caption, set()).add(eid)
                continue
            if passed is not None:
                results = results_dict_pass if passed else results_dict_fail
                results.setdefault(rule_caption, set()).add(eid)

    return results_dict_pass, results_dict_fail


def earthing_rules_check(context):
    """Run only the earthing rules on an :class:`AnalysisContext` (for tests
    and checks of one model).

    Returns ``{caption: {'level': 'fail'|'warning', 'pass': set(ekey),
    'fail': set(ekey)}}``. A caption appears only if the rule applied to at
    least one element."""
    passed, failed = rules_check(context, {}, {}, earthingrules.earthing_rules)
    results = dict()
    for caption in earthingrules.earthing_rules:
        if caption in passed or caption in failed:
            results[caption] = {'level': earthingrules.earthing_rules[caption].level, 'pass': passed.get(caption, set()),
                                'fail': failed.get(caption, set())}
    return results


def electrical_rules_check(context, sim_settings, rules_settings):
    """Run the electrical and earthing rules on an analysis; return the messages for the
    diagnostics view"""
    rules = enabled_rules(dict(electrical_rules, **earthingrules.earthing_rules), rules_settings)
    passed, failed = rules_check(context, sim_settings, rules_settings, rules)
    # A failed rule of the warning level is shown as a warning, not an error
    warnings = {caption: failed.pop(caption) for caption in list(failed)
                if caption in RULE_INFO and RULE_INFO[caption].level == WARNING}
    return get_message_data_struct(context.network, passed, failed, warnings)
