# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""The checks between the elements of a coordination study (ADR 0075).

:func:`study` takes a selection of elements, for example an HT fuse, a
transformer, an LV breaker and its feeders, and finds the checks between them:

- **selectivity**: a device with the nearest device above it,
- **earth**: the same two for earth faults, where a ground release or an RCD takes
  part (``model/earthselectivity.py``),
- **protection**: the device that clears a fault with the line, transformer or
  motor below it,
- **starting**: the same device with the inrush or starting current.

The pairs come from the network, never from the order of the selection. A check
is given only if both of its elements are selected.

Nothing is decided here. The verdict of a selectivity check is that of
``model/selectivity.py`` or ``model/earthselectivity.py``, and the verdict of the
others is that of the rules check. This module adds where along the fault current
each status holds (the strips of the view), the values to read there, and the
verdict in words. The view and the report both show what it gives.

All currents are in A. The currents of a strip are fault currents at the voltage
``vn_kv`` of the lower element. ``vn_curves_kv`` is the voltage that refers them to
other voltages (:func:`coordination.curves_voltage`): use it to draw them with the curves.
"""

import math
from typing import NamedTuple

from ..core import constants
from . import ruleinfo, rulescheck
from .analysiscontext import AnalysisContext
from .earthselectivity import RESULT_NOT_PROVEN
from .lineprotection import is_two_wire
from .protectionduty import (LINE_EARTH, LINE_NEUTRAL, NO_TRIP_TIME, curve_clearing_time, curve_unknown, earth_fault_at,
                             largest, missing_curve, node_faults, only_switches, refer, result_value)
from .networkselectivity import FAULT_3PH, FAULT_ANY, FAULT_LG
from .selectivity import (METHOD_CURVES, METHOD_ENERGY, METHOD_PEAK, NOT_PROVEN, RESULT_NONE, RESULT_PARTIAL,
                          RESULT_TOTAL, SEVERITY, combine, curve_currents, instantaneous_pickup, split_range)
from .topology import CLEARING, OVERCURRENT

GROUP_SELECTIVITY = 'selectivity'
GROUP_EARTH = 'earth'
GROUP_PROTECTION = 'protection'
GROUP_STARTING = 'starting'
GROUPS = (GROUP_SELECTIVITY, GROUP_EARTH, GROUP_PROTECTION, GROUP_STARTING)

# Names of the groups for the user
GROUP_LABELS = {GROUP_SELECTIVITY: 'Selectivity', GROUP_EARTH: 'Earth fault selectivity',
                GROUP_PROTECTION: 'Protection', GROUP_STARTING: 'Inrush and starting'}

# Elements that can take part in a study
STUDY_ELEMENT_CODES = constants.PROTECTION_ELEMENT_CODES + tuple(
    dict.fromkeys(constants.DAMAGE_ELEMENT_CODES + constants.TRAFO_ELEMENT_CODES))

# Status of a protection check at one current
PROTECTED = 'protected'
NOT_PROTECTED = 'not_protected'

# Why a protection check is not proven at a current
METHOD_BEYOND = 'Beyond the damage curve'

PANEL_TIME = 'time'
PANEL_ENERGY = 'energy'
PANEL_PEAK = 'peak'
PANELS = (PANEL_TIME, PANEL_ENERGY, PANEL_PEAK)

# Rules whose verdict each check shows, by the group of the check
PROTECTION_RULES = ('L-04', 'L-08', 'L-09', 'T-02', 'V-02')
STARTING_RULES = ('T-03', 'V-03')
# By caption: a number can have variants, as T-02 for single-phase transformers
_RULES = {rule.caption: rule for rule in rulescheck.ELECTRICAL_RULES if rule.id in PROTECTION_RULES + STARTING_RULES}
# Verdicts from best to worst, to show the worst one of several
_ORDER = (ruleinfo.PASSED, ruleinfo.NOT_CHECKED, ruleinfo.WARNED, ruleinfo.FAILED, ruleinfo.PROGRAM_ERROR)

_VERDICTS = {ruleinfo.PASSED: 'Passed', ruleinfo.FAILED: 'Failed', ruleinfo.WARNED: 'Warning',
             ruleinfo.NOT_CHECKED: 'Not checked', ruleinfo.PROGRAM_ERROR: 'Program error'}
_PROTECTION_VERDICTS = {ruleinfo.PASSED: 'Protected', ruleinfo.FAILED: 'Not protected'}

REASON_NO_FAULT = 'No fault current here'
REASON_NO_TRAFO3W_CURVE = 'There is no damage curve for a three-winding transformer'
# Points of the read-out for each decade of current
READOUT_PER_DECADE = 40


def study(context, ekeys, sim_settings, rules_settings):
    """Checks and fault ranges of the elements ``ekeys`` of an analysed network
    (:class:`AnalysisContext`).

    Returns ``{'ranges': [...], 'checks': [...]}`` with element keys in place
    of names. A range has the fault currents of one device:

    * ``ekey``, ``vn_kv``, ``vn_curves_kv``, ``isc_a`` (breaking capacity),
    * ``ik_max_a``, ``ik_min_a``: None if not known.

    A check has:

    * ``group`` and ``group_label``, its name for the user,
    * ``device`` (the upper element) and ``element`` (the lower one),
    * ``status``: a ``ruleinfo`` status, and ``result``: the selectivity result
      in the words of the results, else empty,
    * ``verdict`` and ``reasons``: both in words for the user,
    * ``reason`` and ``rules``: what the reasons are made of,
    * ``panels``: the graphs it uses,
    * ``strips``: see :func:`_strip`,
    * ``levels``: the currents over which a limit of the let-through graphs is
      used, see :func:`_level_ranges`.

    The checks are in the order of ``GROUPS``."""
    network = context.network
    chosen = [ekey for ekey in dict.fromkeys(ekeys) if ekey in network.base_elements]
    checks = []
    # Step 1: the verdicts of the rules for the chosen lines, transformers and
    # motors, from the same code as the rules check
    verdicts = {}
    for result in rulescheck.check_rules(context, sim_settings, rules_settings, _RULES, set(chosen)):
        verdicts.setdefault(result.ekey, []).append(result)
    # Step 2: the checks of each element with the chosen devices above it
    for ekey in chosen:
        code = network.base_elements[ekey].code
        if code in constants.PROTECTION_ELEMENT_CODES:
            if only_switches(network.base_elements[ekey]):
                continue   # a contactor without a relay clears no fault
            checks += _selectivity_checks(context, ekey, chosen)
            checks += _earth_checks(context, ekey, chosen)
        elif code in STUDY_ELEMENT_CODES:
            checks += _protection_checks(context, ekey, chosen, verdicts.get(ekey, []))
    checks.sort(key=lambda check: GROUPS.index(check['group']))
    for check in checks:
        check['levels'] = _level_ranges(network, check)
    return {'ranges': [_fault_range(context, ekey) for ekey in chosen
                       if network.base_elements[ekey].code in constants.PROTECTION_ELEMENT_CODES],
            'checks': checks}


def protection_path(network, ekey, selectivity=None):
    """Keys of the elements to study together with ``ekey``, from the supply to
    the loads (ADR 0075 D8): the nearest devices above that clear a fault on it (for
    an RCCB also the device with overcurrent protection above it),
    the element, the next device below, and the lines, transformers and motors
    between them.

    If there are several devices below, the one with the worst selectivity is
    taken, or the one with the largest rating if ``selectivity``
    (:class:`selectivity.Selectivity`) is not given or does not tell."""
    topology = network.topology

    def rank(key):
        result = selectivity.result(key) if selectivity is not None else None
        rating = network.base_elements[key].fields.get('In', {}).get('value') or 0
        return SEVERITY.get(result.result, 0) if result is not None else 0, rating

    # Step 1: up to the devices that clear a fault here
    path = []
    for device in [*sorted(topology.devices_above(ekey, OVERCURRENT)), *sorted(topology.devices_above(ekey, CLEARING))]:
        path += [device, *topology.elements_between(device, ekey)]
    path.append(ekey)
    # Step 2: down to the next device. Switches without a trip curve are passed
    # over, as they protect nothing.
    below = {key: element for key, element in topology.nearest_below(ekey, constants.PROTECTION_ELEMENT_CODES).items()
             if not only_switches(element)}
    if below:
        device = max(sorted(below), key=rank)
        path += [*topology.elements_between(ekey, device), device]
    return [key for key in dict.fromkeys(path) if key == ekey or network.base_elements[key].code in STUDY_ELEMENT_CODES]


def with_curves(context, elements):
    """An :class:`AnalysisContext` with the same fault currents in which some
    elements are replaced, ``{ekey: element}``: the same elements with other
    trip curves. ``context`` and its elements are not changed.

    A trip curve does not change a fault current, so the checks can follow an
    edit of a curve without a new analysis (ADR 0075 D7)."""
    if not elements:
        return context
    network = context.network.with_elements(elements)
    return AnalysisContext(network, context.earthing, context.results, context.fault_zones.node_results,
                           context.supply_sides.with_elements(network))


class _Voltage(NamedTuple):
    """The voltages (kV) of the currents of a strip, see the top of this module"""
    vn_kv: float
    vn_curves_kv: float


def _voltage(element, vn_kv=None):
    """:class:`_Voltage` at an element; ``vn_kv`` if it is not that of its results"""
    vn_kv = vn_kv or result_value(element.res_fields, 'vn_kv')
    return _Voltage(vn_kv, result_value(element.res_fields, 'vn_curves_kv') or vn_kv)


def _drawn_share(share, down, up):
    """The part of the fault current that the upper device sees, beside the ratio
    with which the curves are drawn. ``share`` is the part beside the ratio of the nominal
    voltages, ``down`` and ``up`` are the :class:`_Voltage` of both elements.

    They differ only across a single-phase transformer: its real ratio is in ``share``,
    and also in the voltages of the curves. It must not count twice."""
    if not all((*down, *up)) or down.vn_curves_kv == down.vn_kv and up.vn_curves_kv == up.vn_kv:
        return share
    share *= down.vn_kv/down.vn_curves_kv*up.vn_curves_kv/up.vn_kv
    return 1.0 if math.isclose(share, 1, rel_tol=1e-9) else share


def _fault_range(context, ekey):
    """Range of fault currents that a device meets (Ik min to Ik max)"""
    zones, element = context.fault_zones, context.network.base_elements[ekey]
    ik_max, ik_min = zones.ik_max(ekey), zones.ik_min(ekey)
    isc = element.fields.get('Isc', {}).get('value') or 0
    return {'ekey': ekey, **_voltage(element)._asdict(),
            'ik_max_a': ik_max*1000 if ik_max else None,
            # 0 (an earth fault with no way back) is kept: no device clears it
            'ik_min_a': ik_min*1000 if ik_min is not None else None,
            'isc_a': isc*1000 or None}


def _verdict(group, status, result):
    """The verdict of a check in words. *Total* and *Partial* need the word
    selectivity, *Not selective* and *Not proven* do not."""
    if result:
        return '%s selectivity' % result if result in (RESULT_TOTAL, RESULT_PARTIAL) else result
    return (_PROTECTION_VERDICTS.get(status) if group == GROUP_PROTECTION else None) or _VERDICTS[status]


def _reasons(rules, reason):
    """Why a check has its verdict: the rules that do not pass, else its reason"""
    def why(rule):
        if not rule.reason:
            return ''
        return '. %s%s' % (ruleinfo.MISSING_DATA if rule.status == ruleinfo.NOT_CHECKED else '', rule.reason)

    named = ['%s %s%s' % (rule.rule.id, rule.rule.caption, why(rule))
             for rule in rules if rule.status != ruleinfo.PASSED]
    return named or ([reason] if reason else [])


def _check(group, device, element, status, rules=(), result='', reason='', panels=(PANEL_TIME,), strips=()):
    return {'group': group, 'group_label': GROUP_LABELS[group], 'device': device, 'element': element, 'status': status, 'result': result,
            'verdict': _verdict(group, status, result), 'reasons': _reasons(rules, reason),
            'reason': reason, 'rules': [_shown_rule(rule_result) for rule_result in rules],
            'panels': [panel for panel in PANELS if panel in panels], 'strips': list(strips)}


def _shown_rule(result):
    return {'id': result.rule.id, 'caption': result.rule.caption, 'status': result.status, 'reason': result.reason}


def _level_ranges(network, check):
    """Where the limits of the let-through graphs matter in a check, as a list
    of ``{'ekey', 'panel', 'vn_kv', 'vn_curves_kv', 'i_lo', 'i_hi'}``. The limit belongs to the
    upper device in a selectivity check (pre-arcing I²t, release peak), and is
    drawn only where it decides.

    In a protection check it belongs to the line, and holds for the whole range.
    The damage curve of a line ends at 0.01 s; for faster clearing k²S² takes its
    place (IEC 60364-4-43 434.5.2), with or without let-through data. The peak
    withstand Ipk of bus trunking is checked at the largest fault."""
    if check['group'] == GROUP_EARTH:
        return []   # shown on the time graph only
    limited = check['device'] if check['group'] == GROUP_SELECTIVITY else check['element']
    out = []
    if check['group'] != GROUP_SELECTIVITY:
        code = network.base_elements[limited].code
        panels = ([PANEL_ENERGY] if code in constants.LINE_ELEMENT_CODES else []) + \
            ([PANEL_PEAK] if code == 'element_line_bus' else [])
        return [{'ekey': limited, 'panel': panel, 'vn_kv': strip['vn_kv'], 'vn_curves_kv': strip['vn_curves_kv'],
                 'i_lo': strip['intervals'][0]['i_lo'], 'i_hi': strip['i_max_a']} for panel in panels for strip in check['strips'] if strip['intervals']]
    for panel in (PANEL_ENERGY, PANEL_PEAK):
        for strip in check['strips']:
            used = [part for part in strip['intervals'] if part['panel'] == panel]
            if used:
                out.append({'ekey': limited, 'panel': panel, 'vn_kv': strip['vn_kv'],
                            'vn_curves_kv': strip['vn_curves_kv'], 'i_lo': used[0]['i_lo'], 'i_hi': used[-1]['i_hi']})
    return out


def _worst(results):
    return max((result.status for result in results), key=_ORDER.index)


# Read-out values

def _readout_currents(i_lo, i_hi):
    """Currents from ``i_lo`` to ``i_hi`` in equal steps on a logarithmic scale"""
    if not 0 < i_lo < i_hi:
        return []
    steps = max(1, math.ceil(math.log10(i_hi/i_lo)*READOUT_PER_DECADE))
    return [i_lo*(i_hi/i_lo)**(step/steps) for step in range(steps + 1)]


def _time(value):
    """A trip time, or None if the device does not trip"""
    return None if value is None or value >= NO_TRIP_TIME else value


def _panel_of(method):
    """The graph that shows why a status holds"""
    if method.startswith(METHOD_ENERGY):
        return PANEL_ENERGY
    return PANEL_PEAK if method.startswith(METHOD_PEAK) else PANEL_TIME


def _strip(fault, share, voltage, i_max, intervals, readout, is_a=None, ik_min=None, panel=None):
    """A check over the currents of one type of fault: its largest fault, Ik min
    and Is, the part of the current that the upper device sees (``share``, see
    :func:`_drawn_share`), its :class:`_Voltage`, the
    intervals with the graph that decides each (``panel`` if it is always the
    same one), and values to read"""
    return {'fault': fault, 'share': share, **voltage._asdict(), 'i_max_a': i_max, 'is_a': is_a, 'ik_min_a': ik_min,
            'intervals': [{'i_lo': part.i_lo, 'i_hi': part.i_hi, 'status': part.status, 'method': part.method,
                           'panel': panel or _panel_of(part.method)}
                          for part in intervals],
            'readout': readout}


# Selectivity

def _selectivity_checks(context, ekey, chosen):
    """The checks of a device with each chosen device above it"""
    network, selectivity = context.network, context.selectivity
    cases = {}
    for case in selectivity.cases(ekey):
        cases.setdefault(case.upstream, []).append(case)
    voltage = _voltage(network.base_elements[ekey])
    ik_min = context.fault_zones.ik_min(ekey)
    ik_min = ik_min*1000 if ik_min is not None else None
    checks = []
    for up_key in selectivity.devices_above(ekey):
        if up_key not in chosen or up_key == ekey:
            continue
        pair_checks = [(case, case.check()) for case in cases.get(up_key, [])]
        results = [(case, pair_check, pair_check.result()) for case, pair_check in pair_checks if pair_check]
        if not results:
            lower, upper = network.base_elements[ekey], network.base_elements[up_key]
            unknown = [missing_curve(device) for device in (lower, upper) if curve_unknown(device)]
            if unknown:
                reason = 'Missing data: %s' % unknown[0]
            elif lower.line_protection_model is None:
                reason = '%s has no trip curve' % lower.fields['ref']['value']
            else:
                reason = REASON_NO_FAULT
            checks.append(_check(GROUP_SELECTIVITY, up_key, ekey, ruleinfo.NOT_CHECKED, reason=reason))
            continue
        # The verdict is that of the worst type of fault, as in the results
        worst = combine([result for _case, _pair_check, result in results])
        status = {RESULT_NONE: ruleinfo.FAILED, RESULT_PARTIAL: ruleinfo.WARNED}.get(worst.result, ruleinfo.PASSED)
        strips = []
        for case, pair_check, result in results:
            intervals = pair_check.intervals()
            share = _drawn_share(case.share, voltage, _voltage(network.base_elements[up_key]))
            strips.append(_strip(case.fault, share, voltage, result.ik_max_a, intervals,
                                 _pair_readout(case.pair, intervals), result.is_a, ik_min))
        decided_on = {part['panel'] for strip in strips for part in strip['intervals']}
        checks.append(_check(GROUP_SELECTIVITY, up_key, ekey, status, result=worst.result, reason=worst.note or '',
                             panels={PANEL_TIME} | decided_on, strips=strips))
    return checks


def _earth_checks(context, ekey, chosen):
    """The checks for earth faults of a device with each chosen device above it.
    A ground release has no let-through data, so only the time graph is used."""
    elements = context.network.base_elements
    voltage = _voltage(elements[ekey])
    checks = []
    for result in context.earth_selectivity.results(ekey):
        if result.upstream not in chosen or result.upstream == ekey:
            continue
        status = {RESULT_NONE: ruleinfo.FAILED, RESULT_PARTIAL: ruleinfo.WARNED, RESULT_NOT_PROVEN: ruleinfo.WARNED,
                  '': ruleinfo.NOT_CHECKED}.get(result.result, ruleinfo.PASSED)
        strips = []
        if result.intervals:
            i_lo, i_hi = result.intervals[0].i_lo, result.intervals[-1].i_hi
            share = _drawn_share(result.pair.share, voltage, _voltage(elements[result.upstream]))
            strips.append(_strip(FAULT_LG, share, voltage, i_hi, result.intervals,
                                 _earth_readout(result.pair, i_lo, i_hi), ik_min=i_lo, panel=PANEL_TIME))
        checks.append(_check(GROUP_EARTH, result.upstream, ekey, status, result=result.result, reason=result.reason,
                             strips=strips))
    return checks


def _times_readout(currents, clear, limit, name='trip_s'):
    """The times in which a fault is cleared, the times ``limit`` before which that
    must happen (the upper device trips, or a line is damaged), and the margin"""
    return {'current_a': currents, 'clear_s': clear, name: limit,
            'time_margin_s': [b - a if a is not None and b is not None else None for a, b in zip(clear, limit)]}


def _earth_readout(pair, i_lo, i_hi):
    """Clearing and trip times of a pair for earth faults from ``i_lo`` to ``i_hi``"""
    currents = _readout_currents(i_lo, i_hi)
    return _times_readout(currents, [pair.clears(i) for i in currents], [pair.trips(i) for i in currents])


def _pair_readout(pair, intervals):
    """Values of a pair over the range of its strip, as lists of one length:
    the clearing time of the lower device, the shortest trip time of the upper
    one, and what the lower one lets through against what the upper one
    withstands. The limits are at the lower device, like the currents."""
    if not intervals:
        return None
    currents = _readout_currents(intervals[0].i_lo, intervals[-1].i_hi)
    down, up = pair.down, pair.up
    out = _times_readout(currents, [pair.clears(i) for i in currents], [pair.trips(i) for i in currents])
    if up.fuse:
        limit = up.sc.i2t_prearc/pair.ratio**2 if up.sc is not None and up.sc.i2t_prearc else None
        if limit and down.sc is not None and down.sc.has_i2t:
            out.update(_margins('i2t', [pair.down_i2t(i) for i in currents], limit))
    else:
        pickup = instantaneous_pickup(up)
        if pickup and down.sc is not None and down.sc.has_ipk:
            out.update(_margins('peak', [pair.down_peak(i) for i in currents], math.sqrt(2)*pickup/pair.ratio))
    return out


def _margins(name, values, limit):
    """Values against one limit, and the margin in percent of the limit"""
    return {name: values, name + '_limit': limit,
            name + '_margin_perc': [None if v is None else (1 - v/limit)*100 for v in values]}


# Protection, inrush and starting

def _protection_checks(context, ekey, chosen, verdicts):
    """The checks of a line, transformer or motor with each chosen device that
    clears a fault on it. These are the devices the rules take: an RCCB only where no
    device with overcurrent protection lies above it."""
    network = context.network
    element = network.base_elements[ekey]
    checks = []
    topology = network.topology
    for device_key in sorted(topology.devices_above(ekey, OVERCURRENT) or topology.devices_above(ekey, CLEARING)):
        if device_key not in chosen:
            continue
        if element.code == 'element_transformer3w':
            checks.append(_check(GROUP_PROTECTION, device_key, ekey, ruleinfo.NOT_CHECKED,
                                 reason=REASON_NO_TRAFO3W_CURVE))
            continue
        # Step 1: the verdicts of the rules
        protection = [result for result in verdicts if result.rule.id in PROTECTION_RULES]
        starting = [result for result in verdicts if result.rule.id in STARTING_RULES]
        if protection:
            strips, panels = _protection_strips(context, ekey, device_key)
            checks.append(_check(GROUP_PROTECTION, device_key, ekey, _worst(protection), protection,
                                 reason='; '.join(r.reason for r in protection if r.reason), panels=panels,
                                 strips=strips))
        if starting:
            checks.append(_check(GROUP_STARTING, device_key, ekey, _worst(starting), starting,
                                 reason='; '.join(r.reason for r in starting if r.reason)))
    return checks


def _protection_strips(context, ekey, device_key):
    """``(strips, panels)`` of a device and the damage curve of the element
    below it"""
    for side in context.supply_sides.of(ekey):
        # Fed from both sides: the faults of the side on which the device lies
        if device_key in side.context.network.topology.devices_above(side.ekey, OVERCURRENT):
            context, ekey = side.context, side.ekey
    network = context.network
    element, device = network.base_elements[ekey], network.base_elements[device_key]
    if element.code in constants.LINE_ELEMENT_CODES:
        return _line_strips(context, ekey, device_key)
    model, damage = getattr(device, 'line_protection_model', None), getattr(element, 'damage_model', None)
    panels = [PANEL_TIME]
    if model is None or damage is None or damage.linestring_upper is None or damage.linestring_upper.is_empty:
        return [], panels
    # Step 1: the largest faults, at the origin of a motor circuit and
    # on the LV side of a transformer, and the voltage its curve is given at
    is_trafo = element.code in constants.TRAFO_ELEMENT_CODES
    sides = network.topology.sides(ekey)
    nodes = node_faults(context.fault_zones.node_results, sides.load if is_trafo else sides.source, element)
    # As in the rules: the faults that can occur on the circuit, between phases and of
    # one phase (to earth or to the neutral)
    ik3 = largest(node.between_max for node in nodes) or 0
    ik1 = largest(node.single_max for node in nodes) or 0
    if any(node.neutral_unknown for node in nodes):
        return [], panels
    vn_kv = element.fields['vn_lv_kv']['value'] if is_trafo else largest(node.vn_kv for node in nodes)
    vn_device = result_value(device.res_fields, 'vn_kv')
    if not vn_kv or not vn_device or max(ik3, ik1) <= 0:
        return [], panels
    ratio = refer(1, vn_kv, vn_device)     # current at the device over that at the element
    share = earth_fault_at(network.topology, ekey, device_key).share
    voltage, above = _voltage(element, vn_kv), _voltage(device)
    # Step 2: one strip, or one for each type of fault behind a transformer
    if share == 1:
        faults = [(FAULT_ANY, max(ik3, ik1), 1.0)]
    else:
        faults = [(FAULT_3PH, ik3, 1.0), (FAULT_LG, ik1, share)]

    def clears(current):
        return curve_clearing_time(model, current)

    return [_damage_strip(clears, damage, fault, ik*1000, ratio*part, _drawn_share(part, voltage, above), voltage,
                          curve_currents(model.linestring_upper))
            for fault, ik, part in faults if ik > 0], panels


def _line_strips(context, ekey, device_key):
    """The same for a line. The strips have the faults that can occur, from the smallest to the
    largest, as rule L-04 checks them (``model/lineprotection.py``). Where a generator can feed
    the line alone they start at the damage curve."""
    network, protection = context.network, context.line_protection
    line, device = network.base_elements[ekey], network.base_elements[device_key]
    model, damage, panels = getattr(device, 'line_protection_model', None), line.damage_model, [PANEL_TIME]
    if (model is None
            # A line without a short-time current rating has no damage curve to compare with
            or not line.fields['phase_sc_current_rating']['value'] or damage.linestring_upper.is_empty):
        return [], panels
    # Step 1: the faults of the rule
    nodes = node_faults(context.fault_zones.node_results, network.topology.sides(ekey).source, line)
    vn_kv = largest(node.vn_kv for node in nodes)
    vn_device = result_value(device.res_fields, 'vn_kv')
    if not vn_kv or not vn_device:
        return [], panels
    try:
        ranges, missing = protection.ranges(ekey, device_key)
    except ruleinfo.MissingData:
        return [], panels
    if missing:
        return [], panels
    # Step 2: the let-through data, used only as the rule uses it (ADR 0059 §4):
    # from the current that the device clears within half a cycle
    values = context.let_through.values(ekey) or {}
    energy = None
    if values.get('i2t_phase') is not None:
        energy = (values['curve_i_max'], lambda i_a: context.let_through.energy(ekey, device_key, i_a/1000),
                  values['k2s2_phase'])
        panels.append(PANEL_ENERGY)
    # The peak withstand of bus trunking is checked with the cut-off peak of the
    # device, or with the peak of the fault if there is no data (rule L-08)
    if line.code == 'element_line_bus':
        panels.append(PANEL_PEAK)
    # Step 3: one strip, or behind a transformer one for the faults between phases and one for
    # those of one phase. At each current the fault with the longest time counts.
    voltage, above = _voltage(line, vn_kv), _voltage(device)
    share = _drawn_share(earth_fault_at(network.topology, ekey, device_key).share, voltage, above)
    single = [faults for faults in ranges if faults.kind in (LINE_EARTH, LINE_NEUTRAL)]
    if is_two_wire(nodes):
        # Behind a single-phase transformer all faults are between the ends of its one winding,
        # so the device sees the same part of each of them
        groups = [(FAULT_ANY if share == 1 else FAULT_LG, share, ranges)]
    elif share == 1:
        groups = [(FAULT_ANY, 1.0, ranges)]
    else:
        groups = [(FAULT_3PH, 1.0, [faults for faults in ranges if faults not in single]), (FAULT_LG, share, single)]
    strips = []
    for fault, part, faults in groups:
        if faults:
            strips.append(_line_strip(faults, damage, fault, part, voltage, energy))
    return strips, panels


def _spans(ranges):
    """``[(from, to)]``: the currents that ``ranges`` (:class:`lineprotection.FaultRange`) cover,
    where ranges that overlap are one span"""
    spans = []
    for faults in sorted(ranges, key=lambda faults: faults.i_lo):
        if spans and faults.i_lo <= spans[-1][1]:
            i_lo, i_hi = spans.pop()
            spans.append((i_lo, max(i_hi, faults.i_hi)))
        else:
            spans.append((faults.i_lo, faults.i_hi))
    return spans


def _joined_readouts(readouts):
    """The values to read of several parts of a strip as one: the lists one after the other.
    A limit is one number, the same in all parts."""
    joined = dict(readouts[0])
    for name, first in joined.items():
        if isinstance(first, list):
            joined[name] = [value for readout in readouts for value in readout[name]]
    return joined


def _line_strip(ranges, damage, fault, share, voltage, energy):
    """The strip of several types of fault (:class:`lineprotection.FaultRange`). ``energy`` as
    for :func:`_damage_strip`."""
    def clears(current):
        """The longest clearing time of the faults that can have this current, None if the
        device does not trip for one of them"""
        times = [faults.trip.clearing_time(current) for faults in ranges
                 if faults.i_lo*(1 - 1e-9) <= current <= faults.i_hi*(1 + 1e-9)]
        return max(times) if times and None not in times else None

    def heats(current):
        """The same with the DC part of the current, as the rule compares it"""
        times = [faults.trip.heating_time(current) for faults in ranges
                 if faults.i_lo*(1 - 1e-9) <= current <= faults.i_hi*(1 + 1e-9)]
        return max(times) if times and None not in times else None

    # Step 1: one part for each span of currents. Where no fault has a current, for example
    # between a small earth fault in a TT system and the other faults, the strip has a gap
    breaks = [i for faults in ranges for curve in faults.trip.curves for i in curve.currents]
    breaks += [i for faults in ranges for i in (faults.i_lo, faults.i_hi)]
    parts = [_damage_strip(clears, damage, fault, i_hi, 1, share, voltage, breaks, energy, i_lo, heats)
             for i_lo, i_hi in _spans(ranges)]

    # Step 2: put the parts together. A part below the damage curve has no intervals and no
    # read-out. If all are, the last one gives the largest fault
    shown = [part for part in parts if part['intervals']] or parts[-1:]
    strip = dict(shown[-1])
    strip['ik_min_a'] = min(faults.i_min for faults in ranges)
    strip['intervals'] = [interval for part in shown for interval in part['intervals']]
    if len(shown) > 1:
        strip['readout'] = _joined_readouts([part['readout'] for part in shown])
    return strip


def _damage_strip(clears, damage, fault, ik_a, ratio, share, voltage, breaks, energy=None, i_min=0, heats=None):
    """The strip of a trip curve against a damage curve, for the faults from ``i_min`` to
    ``ik_a``. ``clears(current)`` is the time of the device, or None if it does not trip, and
    ``breaks`` the currents of the points of its curve. ``heats`` is the time that is compared,
    where it is longer (for a line with the DC part of the current). ``ratio`` converts a current to the device.

    The device protects the element at a current if it clears it before the
    damage curve. Where it clears within half a cycle its let-through energy is compared with
    what the line withstands, if ``energy`` is given: ``(current from which it is used,
    function of the current (A) that gives the let-through energy, withstand A²s)``. Beyond the end of the damage curve there
    is nothing to compare the curves with, so the status is *not proven*."""
    line = damage.linestring_upper
    i_lo, i_end = max(line.bounds[0], i_min), line.bounds[2]

    def withstand(current):
        """Time (s) of the damage curve, None beyond its end"""
        times = damage.get_time(current, mode='damage')
        return min(times) if times else None

    def status_at(current):
        """``(status, method)`` at a current, the method is what decides it"""
        if energy is not None and current > energy[0]:
            value = energy[1](current)
            if value is not None:
                return (PROTECTED if value <= energy[2] else NOT_PROTECTED), METHOD_ENERGY
        limit = withstand(current)
        if limit is None:
            return NOT_PROVEN, METHOD_BEYOND
        clear = (heats or clears)(current*ratio)
        return (PROTECTED if clear is not None and clear <= limit*(1 + 1e-9) else NOT_PROTECTED), METHOD_CURVES

    breaks = curve_currents(line) + [i/ratio for i in breaks] + [i_end]
    if energy is not None:
        breaks.append(energy[0])
    intervals = split_range(status_at, i_lo, ik_a, breaks)
    readout = None
    if intervals:
        currents = _readout_currents(i_lo, ik_a)
        readout = _times_readout(currents, [_time(clears(i*ratio)) for i in currents],
                                 [withstand(i) for i in currents], 'withstand_s')
        if energy is not None:
            readout.update(_margins('i2t', [energy[1](i) if i > energy[0] else None for i in currents], energy[2]))
    return _strip(fault, share, voltage, ik_a, intervals, readout)
