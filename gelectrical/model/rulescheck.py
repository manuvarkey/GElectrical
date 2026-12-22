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

import logging, math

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
from .ruleinfo import RuleInfo, group_enabled, rule_message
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

# Safe expression policy of rule expressions (ADR 0011): element fields and
# results (``e.f``, ``e.r``), element variables such as ``e.damage_model``,
# settings (``sr``, ``ss``), the earthing values of the element (``g``), its
# let-through values (``p``, ADR 0059), the faults of the element as a device
# above it sees them (``d``, only in clearing_device arguments), the protection
# model queries, and ``refer(current, from_kv, to_kv)``, which converts a current
# to another voltage
RULES_POLICY = FIELD_POLICY.extend(
    functions={'refer': refer},
    attributes={Element: element_attribute,
                ProtectionModel: protection_attribute,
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
# Electrical rules shown as warnings, not failures
WARNING_RULES = frozenset({PARTIAL_SELECTIVITY})

def rule_expressions(rules):
    """All expressions of ``rules`` (for validation)"""
    expressions = []
    for rule in rules.values():
        check_expression, (match_codes, match_expression, match_type), *args = rule
        expressions += [check_expression, match_expression]
        for arg in args:
            if arg[0] in ('self', 'clearing_device', 'upstream_node', 'downstream_node'):
                expressions.append(arg[1])
            elif arg[0] in ('upstream', 'downstream'):
                expressions.append(arg[2])
            elif arg[0] == 'match':
                expressions += [arg[2], arg[3]]
    return expressions

electrical_rules = {
# LINES
# The cable size and installation method have a published rating (IS 732:2019
# Tables 21 to 32, ADR 0041); without one the line has no current rating
'Current rating given by IS 732 for the size and method': ('arg1',
                    (['element_line_cable'], 'True', 'all'),
                    ('self', 'e.rating_covered')),
'Line loading % < 100%': ('arg1 <= arg2', 
                    (constants.LINE_ELEMENT_CODES, 'True', 'all'), 
                    ('self', 'e.r.loading_percent_max'),
                    ('constant', 100)),
'Line loss % < X %': ('arg1 <= sr.line_max_loss', 
                    (constants.LINE_ELEMENT_CODES, 'True', 'all'), 
                    ('self', 'e.r.pl_perc_max')),
# A current-limiting upstream device with let-through data that clears the
# largest fault in under 0.1 s (ADR 0059): the curve check up to the current
# where its curve reaches 0.1 s, and below that its let-through I²t at the
# largest fault against k²S² (Icw² x 1 s for bus trunking)
# If a transformer lies between the device and the line, the device sees only a
# part of an L-G fault current (d.lg_share). It then takes longer to trip, so its
# curve is also checked with the currents divided by that part. The rated current
# of the device is converted to the voltage of the line before it is compared.
'Line protection by upstream breaker': ("arg2[0].contains(arg1[0], curve='upper', direction='right', "
                    "i_max=arg3[0] if p.lt_i2t is None else min(arg3[0], refer(p.lt_curve_i_max, arg2[2], arg3[1])), "
                    "scale=refer(1, arg2[2], arg3[1])) "
                    "and (arg2[3] >= 1 or not arg3[2] > 0 or arg2[0].contains(arg1[0], curve='upper', direction='right', "
                    "i_max=arg3[2], scale=refer(1, arg2[2], arg3[1])/arg2[3])) "
                    "and (p.lt_i2t is None or p.lt_i2t <= p.lt_k2s2) and arg1[1] >= refer(arg2[1], arg2[2], arg3[1])",
                    (constants.LINE_ELEMENT_CODES, 'True', 'all'), 
                    ('self', 'e.damage_model.linestring_upper_log, e.f.max_i_ka * e.f.df * e.f.parallel * 1000'),
                    ('clearing_device', 'e.line_protection_model, e.f.In, e.r.vn_kv, d.lg_share'),
                    # Fault at the origin of the line: largest current (IEC 60364-4-43 434)
                    ('upstream_node', 'max(e.r.ikss_ka_3ph_max, e.r.ikss_ka_1ph_max)*1000, e.r.vn_kv, e.r.ikss_ka_1ph_max*1000')),
# In IT zones rules E-17 and E-18 check the disconnection instead (g.second_fault)
# The fault is Ik min of the upstream device (ADR 0059 addendum A2): the
# lowest fault in the circuit it protects, L-L or L-G as the earthing allows,
# or the fault onto a return conductor connected at the source end only,
# where it is lower (ADR 0046). If a transformer lies between the device and
# the circuit, the fault current is converted to what flows at the device. Both
# currents come from Disconnection.trip_check.
DISC_LINE: ("arg1[0] < arg1[1]",
                    (constants.LINE_ELEMENT_CODES, 'not g.second_fault', 'all'),
                    # Per-circuit limit (IEC 60364-4-41 Table 41.1, ADR 0037)
                    ('clearing_device', 'd.trip_a, d.fault_a')),
# With let-through data and clearing in under 0.1 s (ADR 0059) the
# let-through I²t is tested against k²S² of the CPE instead of the
# clearing time
CPE_MAX: ("arg3 / max(arg1[0].get_time(refer(arg2[0], arg2[1], arg1[1])*arg1[2]))**0.5 > arg2[0] "
                    "if p.lt_i2t_pe is None else p.lt_i2t_pe <= arg3**2",
                    (constants.LINE_ELEMENT_CODES, 'True', 'all'),
                    ('clearing_device', 'd.lg_model, e.r.vn_kv, d.lg_share'),
                    # Maximum earth fault current: fault at the origin of the line
                    ('upstream_node', 'e.r.ikss_ka_1ph_max*1000, e.r.vn_kv'),
                    ('self', 'e.f.cpe_sc_current_rating * e.f.parallel * 1000')),
CPE_MIN: ("arg3 / max(arg1[0].get_time(refer(arg2[0], arg2[1], arg1[1])*arg1[2]))**0.5 > arg2[0]",
                    (constants.LINE_ELEMENT_CODES, 'True', 'all'),
                    ('clearing_device', 'd.lg_model, e.r.vn_kv, d.lg_share'),
                    # Minimum earth fault current at the far end: longest clearing time
                    # (IEC 60364-5-54 543.1.2)
                    ('downstream_node', 'e.r.ikss_ka_1ph_min*1000, e.r.vn_kv'),
                    ('self', 'e.f.cpe_sc_current_rating * e.f.parallel * 1000')),
# Neutral current IN = power-flow neutral current and 3rd-harmonic current
# 3*h*I (rms sum, different frequencies) against the neutral rating
# (IEC 60364-4-43 431.2.3, ADR 0040). Asymmetric power flow only: the
# match fails without the i_n_ka_max result.
'Neutral current < Neutral conductor rating': ("(arg1[0]**2 + (3*arg1[1]/100*arg1[2])**2)**0.5 <= arg1[3]",
                    (['element_line_cable'], "e.r.i_n_ka_max >= 0 and (e.f.neutral_xsec > 0 or e.f.cpe == 'Neutral')", 'all'),
                    ('self', 'e.r.i_n_ka_max, e.f.perc_3rd_harm, e.r.i_ka_max, e.neutral_rating_ka * e.f.parallel')),
# The cut-off peak of a current-limiting upstream device (ADR 0059)
'Bus trunking peak withstand current > Peak fault current': ("arg1 >= (arg2 if p.ip_cut is None else min(arg2, p.ip_cut))",
                    (['element_line_bus'], 'True', 'all'),
                    ('self', 'e.f.i_pk * e.f.parallel * 1000'),
                    ('upstream_node', 'e.r.ipss_ka_3ph_max*1000')),
# TRANSFORMER
'Transformer loading % < 100%': ('arg1 <= 100', 
                    (['element_transformer'], 'True', 'all'), 
                    ('self', 'e.r.loading_percent_max')),
# Transformer protection: the HV device must clear before the damage curve
# for both fault types. A three phase fault is referred by the voltage ratio;
# for an LV line to earth fault the HV device sees only a share (d.lg_share,
# 1/sqrt(3) for Dyn), so its curve shifts right by 1/share (backlog C10).
'Transformer protection by upstream breaker': ("arg2[0].contains(arg1[0], curve='upper', direction='right', i_max=arg3[0], scale=refer(1, arg2[1], arg1[1])) and "
                    "(not arg3[1] > 0 or arg2[0].contains(arg1[0], curve='upper', direction='right', i_max=arg3[1], scale=refer(1, arg2[1], arg1[1])/arg2[2]))",
                    (['element_transformer'], 'True', 'all'), 
                    ('self', 'e.damage_model.linestring_upper_log, e.f.vn_lv_kv'),
                    ('clearing_device', 'e.line_protection_model, e.r.vn_kv, d.lg_share'),
                    ('downstream_node', 'e.r.ikss_ka_3ph_max*1000, e.r.ikss_ka_1ph_max*1000')),
'Transformer inrush current coordination with upstream breaker': ("arg2[0].contains(arg1[0], curve='lower', direction='left', scale=refer(1, arg2[1], arg1[1]))", 
                    (['element_transformer'], 'True', 'all'), 
                    ('self', 'e.damage_model.linestring_lower_log, e.f.vn_lv_kv'),
                    ('clearing_device', 'e.line_protection_model, e.r.vn_kv')),
# MOTORS
'Motor protection by upstream breaker': ("arg2[0].contains(arg1, curve='upper', direction='right', i_max=arg3[0], scale=refer(1, arg2[1], arg3[1])) "
                    "and (arg2[2] >= 1 or not arg3[2] > 0 or arg2[0].contains(arg1, curve='upper', direction='right', "
                    "i_max=arg3[2], scale=refer(1, arg2[1], arg3[1])/arg2[2]))",
                    (constants.MOTOR_ELEMENT_CODES, 'True', 'all'), 
                    ('self', 'e.damage_model.linestring_upper_log'),
                    ('clearing_device', 'e.line_protection_model, e.r.vn_kv, d.lg_share'),
                    ('upstream_node', 'max(e.r.ikss_ka_3ph_max, e.r.ikss_ka_1ph_max)*1000, e.r.vn_kv, e.r.ikss_ka_1ph_max*1000')),
'Motor inrush current coordination with upstream breaker': ("arg2[0].contains(arg1, curve='lower', direction='left', scale=refer(1, arg2[1], arg3))", 
                    (constants.MOTOR_ELEMENT_CODES, 'True', 'all'), 
                    ('self', 'e.damage_model.linestring_lower_log'),
                    ('clearing_device', 'e.line_protection_model, e.r.vn_kv'),
                    ('upstream_node', 'e.r.vn_kv')),
# BREAKERS
'Breaker short circuit current < Fault level': ("arg1 > arg2", 
                    (constants.PROTECTION_ELEMENT_CODES, 'True', 'all'), 
                    ('self', 'e.f.Isc*1000'),
                    ('downstream_node', 'max(e.r.ikss_ka_3ph_max, e.r.ikss_ka_1ph_max)*1000')),
# Selectivity with the nearest upstream device (ADR 0059), worked out by
# model/selectivity.py with the analysis results: fails when the curves
# overlap at 0.1 s or more; a selectivity limit Is below the largest fault
# is partial selectivity, a warning
SELECTIVITY: ("arg1 != 'Not selective'",
                    (constants.PROTECTION_ELEMENT_CODES, "e.r.sel_result != ''", 'all'),
                    ('self', 'e.r.sel_result')),
PARTIAL_SELECTIVITY: ("arg1 != 'Partial'",
                    (constants.PROTECTION_ELEMENT_CODES, "e.r.sel_result in ('Total', 'Partial')", 'all'),
                    ('self', 'e.r.sel_result')),
# LOADS
# Ik min of the upstream device, as for lines (ADR 0059 addendum A2)
DISC_LOAD: ("arg1[0] < arg1[1]",
                    (constants.LOAD_ELEMENT_CODES, 'not g.second_fault', 'all'),
                    # Per-circuit limit (IEC 60364-4-41 Table 41.1, ADR 0037)
                    ('clearing_device', 'd.trip_a, d.fault_a')),
'Voltage drop  < X %': ("arg1 <= sr.max_voltage_drop", 
                    (constants.LOAD_ELEMENT_CODES, 'True', 'all'),
                    ('upstream_node', 'e.r.delv_perc_max')),
# CONNECTIVITY
'Three phase load connected to three phase line': ("arg1 not in ('SP', 'SPN', 'DP')", 
                    (('element_load', 'element_async_motor_3ph'), 'True', 'all_ifexist'),
                    ('upstream', constants.PROTECTION_ELEMENT_CODES, 'e.f.poles')),

}

# ID, group and standard clause of each electrical rule (ADR 0061). The
# earthing rules have theirs in earthingrules.RULE_INFO.
_IEC_43 = 'IEC 60364-4-43 '
ELECTRICAL_RULE_INFO = {
    # Lines
    'Current rating given by IS 732 for the size and method': RuleInfo('L-01', 'L', 'IS 732:2019 Tables 21 to 32'),
    'Line loading % < 100%': RuleInfo('L-02', 'L', _IEC_43 + '433.1'),
    'Line loss % < X %': RuleInfo('L-03', 'L', None),
    'Line protection by upstream breaker': RuleInfo('L-04', 'L', _IEC_43 + '433.1, 434.5.2'),
    CPE_MAX: RuleInfo('L-05', 'L', 'IEC 60364-5-54 543.1.2; ' + _IEC_43 + '434.5.2'),
    CPE_MIN: RuleInfo('L-06', 'L', 'IEC 60364-5-54 543.1.2'),
    'Neutral current < Neutral conductor rating': RuleInfo('L-07', 'L', _IEC_43 + '431.2.3'),
    'Bus trunking peak withstand current > Peak fault current': RuleInfo('L-08', 'L', 'IEC 61439-6'),
    # Transformers
    'Transformer loading % < 100%': RuleInfo('T-01', 'T', 'IEC 60076-7'),
    'Transformer protection by upstream breaker': RuleInfo('T-02', 'T', 'IEC 60076-5; IEEE C57.109'),
    'Transformer inrush current coordination with upstream breaker': RuleInfo('T-03', 'T', None),
    # Protection and selectivity
    DISC_LINE: RuleInfo('P-01', 'P', 'IEC 60364-4-41 411.3.2, Table 41.1'),
    DISC_LOAD: RuleInfo('P-02', 'P', 'IEC 60364-4-41 411.3.2, Table 41.1'),
    'Breaker short circuit current < Fault level': RuleInfo('P-03', 'P', _IEC_43 + '434.5.1'),
    SELECTIVITY: RuleInfo('P-04', 'P', 'IEC 60364-5-53 536.4.1; IEC 60947-2 Annex A'),
    PARTIAL_SELECTIVITY: RuleInfo('P-05', 'P', 'IEC 60364-5-53 536.4.1; IEC 60947-2 Annex A'),
    # Voltage and loads
    'Voltage drop  < X %': RuleInfo('V-01', 'V', 'IEC 60364-5-52 525'),
    'Motor protection by upstream breaker': RuleInfo('V-02', 'V', 'IEC 60947-4-1'),
    'Motor inrush current coordination with upstream breaker': RuleInfo('V-03', 'V', 'IEC 60947-4-1'),
    'Three phase load connected to three phase line': RuleInfo('V-04', 'V', None),
}
RULE_INFO = dict(ELECTRICAL_RULE_INFO, **earthingrules.RULE_INFO)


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
    """
    Conduct rules check as per defined rules.

    INPUT:
    context        : AnalysisContext (network and what the analysis worked out)
    sim_settings   : Simulation settings
    rules_settings : Rules check settings

    OUTPUT:
    results_dict  : Rules check result
        Format: {caption1: set(eid1, eid2 ...), caption2:}

    Rules are added to the rules dict with <rule caption> as key
    Rules are defined in the following format
        (<check_expression>, <match_criterion>, <arg1>, <arg2>)
    Where:
        <check_expression> : Same as <bool_expression> below with arg1, arg2, ... corresponding to arguments
        <match_criterion>  : ([code1, code2 ...], <bool_expression>, <'all'|'all_ifexist'|'any'|'any_ifexist'>)
        <argn>             : ('self', <expression>)
                                ('upstream', [code1, code2 ...], <expression>)
                                ('clearing_device', <expression>)   the devices above that clear a fault
                                ('downstream', [code1, code2 ...], <expression>)
                                ('upstream_node', <expression>)
                                ('downstream_node', <expression>)
                                ('constant', <constant>)
                                ('match', [code1, code2 ...], <bool_expression>, <expression>)
        <bool_expression>  : Conditional expression using class notation to access elements
            ex: "e.f.i_ka < e.r.i_ka_max"
        <expression>       : Expression using class notation to access elements
            ex: "e.f.i_ka + e.f.i_ka_max"

    Every expression can also read ``g``, the earthing values of the element
    being checked (see ``earthingrules.EarthingView``), and ``p``, its
    let-through values (see ``letthrough.LetThroughView``).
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

    network = context.network
    results_dict_pass = dict()
    results_dict_fail = dict()
    ss = FieldDict(sim_settings)
    sr = FieldDict(rules_settings)

    # Earthing values of each element (``g`` in the expressions)
    earthing_data = earthingrules.RuleData(context)

    def check_rule(rule, eid, element, g, p):
        """Result of one rule for one element: True (passed), False (failed)
        or None where the rule does not apply"""
        cur_element_var = Element(element)
        failure_flag = False  # Tracks rule failure
        run_evaluation = True  # Tracks if <check_expression> evalation can be run
        check_expression, (match_codes, match_expression, match_type), *args = rule

        # Check if match_criterion satisfied
        if element.code in match_codes and eval_(match_expression, {'e':cur_element_var,'sr':sr,'ss':ss,'g':g,'p':p}):
            args_eval = []

            # Fill arguments from rule
            for arg in args:
                if arg[0] == 'self':
                    expr = arg[1]
                    args_eval.append([eval_(expr, {'e':cur_element_var,'sr':sr,'ss':ss,'g':g,'p':p})])

                elif arg[0] in ('upstream', 'downstream', 'clearing_device', 'upstream_node', 'downstream_node'):
                    if arg[0] == 'upstream':
                        codes = arg[1]
                        expr = arg[2]
                        arg_element_dict = network.topology.nearest_above(eid, tuple(codes))
                    elif arg[0] == 'downstream':
                        codes = arg[1]
                        expr = arg[2]
                        arg_element_dict = network.topology.nearest_below(eid, tuple(codes))
                    elif arg[0] == 'clearing_device':
                        # The devices above that clear a fault here
                        expr = arg[1]
                        arg_element_dict = network.topology.devices_above(eid, CLEARING)
                    elif arg[0] == 'upstream_node':
                        expr = arg[1]
                        arg_element_dict = network.get_upstream_node_of_element(eid)
                    elif arg[0] == 'downstream_node':
                        expr = arg[1]
                        arg_element_dict = network.get_downstream_node_of_element(eid)
                    if arg_element_dict:
                        args_eval_sub = []
                        for arg_key, arg_element in arg_element_dict.items():
                            e = Element(arg_element)
                            variables = {'e':e,'sr':sr,'ss':ss,'g':g,'p':p}
                            if arg[0] == 'clearing_device':
                                variables['d'] = disconnection.DeviceView(context.disconnection, eid, arg_key)
                            args_eval_sub.append(eval_(expr, variables))
                        args_eval.append(args_eval_sub)
                    else:
                        if match_type in ('all', 'any'):
                            failure_flag = True
                        run_evaluation = False
                        break

                elif arg[0] == 'constant':
                    const = arg[1]
                    args_eval.append([const])

                elif arg[0] in ('match'):
                    codes = arg[1]
                    cond_expr = arg[2]
                    expr = arg[3]
                    arg_element_dict = dict()
                    for eid_sub, element_sub in network.base_elements.items():
                        sub_element_var = Element(element_sub)
                        if element_sub.code in codes and eval_(cond_expr, {'e':sub_element_var,'sr':sr,'ss':ss,'g':g,'p':p}):
                            arg_element_dict[eid_sub] = sub_element_var
                    if arg_element_dict:
                        args_eval_sub = []
                        for arg_element in arg_element_dict.values():
                            args_eval_sub.append(eval_(expr, {'e':arg_element,'sr':sr,'ss':ss,'g':g,'p':p}))
                        args_eval.append(args_eval_sub)
                    else:
                        if match_type in ('all', 'any'):
                            failure_flag = True
                        run_evaluation = False
                        break

            # Run evaluation of check expression
            if run_evaluation:
                # Setup argument pairs for evaluation
                args_eval_pair = []
                for arg1 in  args_eval[0]:
                    if len(args) == 3:
                        for arg2 in  args_eval[1]:
                            for arg3 in  args_eval[2]:
                                args_eval_pair.append((arg1, arg2, arg3))
                    elif len(args) == 2:
                        for arg2 in  args_eval[1]:
                            args_eval_pair.append((arg1, arg2, 0))
                    else:
                        args_eval_pair.append((arg1, 0, 0))
                # Evaluate argument pairs
                for (arg1, arg2, arg3) in args_eval_pair:
                    if eval_(check_expression, {'arg1':arg1, 'arg2':arg2, 'arg3':arg3, 'sr':sr, 'ss':ss, 'g':g, 'p':p}):
                        if match_type in ('any', 'any_ifexist'):
                            break
                    else:
                        if match_type in ('all', 'all_ifexist'):
                            failure_flag = True
                            break
            return not failure_flag
        return None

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
            level = earthingrules.WARNING if caption in earthingrules.WARNING_RULES else earthingrules.FAIL
            results[caption] = {'level': level, 'pass': passed.get(caption, set()),
                                'fail': failed.get(caption, set())}
    return results


def electrical_rules_check(context, sim_settings, rules_settings):
    """Run the electrical and earthing rules on an analysis; return the messages for the
    diagnostics view"""
    rules = enabled_rules(dict(electrical_rules, **earthingrules.earthing_rules), rules_settings)
    passed, failed = rules_check(context, sim_settings, rules_settings, rules)
    # A failed rule of the warning level is shown as a warning, not an error
    warnings = {caption: failed.pop(caption) for caption in list(failed)
                if caption in earthingrules.WARNING_RULES or caption in WARNING_RULES}
    return get_message_data_struct(context.network, passed, failed, warnings)
