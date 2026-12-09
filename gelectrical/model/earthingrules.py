#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# earthingrules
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

"""Earthing rules E-01 to E-18 of the electrical rules check (ADR 0037 to 0039).

Each rule reads the resolved earthing systems and results from an
:class:`~.earthing.EarthingModel` and marks elements as passed or failed.
:func:`earthing_rules_check` runs all of them; ``rulescheck`` merges the
result with the expression rules.

E-07 and E-09 (disconnection times in TN and TT) are not here: they are the
expression rules *Automatic disconnection time of line/load* in
``rulescheck``, using the per-circuit time limit. E-16 is not a rule check.
"""

import logging

from ..core import constants, standards
from .earthing import LV_LIMIT_KV, device_model, device_scale, is_rcd

log = logging.getLogger(__name__)

PEN_SWITCHING_POLES = ('SPN', 'DP', 'TPN', 'FP')
PEN_MIN_MM2 = {'Copper': 10, 'Aluminium': 16}  # IEC 60364-5-54 543.4.1
ADDITIONAL_PROTECTION_LIMIT_A = 32  # IEC 60364-4-41 411.3.3
ADDITIONAL_PROTECTION_IDN_A = 0.03

# Rule captions, shown in the rules check results
E01 = 'Earthing system override allowed below the upstream system (E-01)'
E02 = 'Sources of a zone have the same earthing system (E-02)'
E03 = 'TN-S zone fed by a single source at a time (E-03)'
E04 = 'TN-C: PEN conductor at least 10 sq.mm Cu / 16 sq.mm Al (E-04)'
E05 = 'TN-C: no switching device opens the PEN conductor (E-05)'
E06 = 'TN-C: no RCD in a TN-C system (E-06)'
E08 = 'TT: RA x IΔn ≤ UL for the RCD (E-08)'
E08_NV = 'TT: earth electrode resistance RA given for the RCD check (E-08)'
E10 = 'TT: load protected by an RCD (E-10)'
E11 = 'IT: RA x Id ≤ UL for the first fault (E-11)'
E11_NV = 'IT: first fault verifiable (capacitance, IMD or neutral impedance and RA given) (E-11)'
E12 = 'IT: insulation monitoring device provided (E-12)'
E13 = 'Socket outlet circuit up to 32 A protected by a 30 mA RCD (E-13)'
E14 = 'Earth potential rise of the earth grid within the permissible touch voltage (E-14)'
E15 = 'TN: fault voltage from the high voltage earth grid within the permissible limit (E-15)'
E17 = 'IT: second fault disconnected within the TN time, exposed parts interconnected (E-17)'
E18 = 'IT: RA x Ia ≤ UL, exposed parts earthed in groups (E-18)'
E18_NV = 'IT: earth electrode resistance RA given for exposed parts earthed in groups (E-18)'

# Rule levels: a failed FAIL rule is an error, a failed WARNING rule a warning
FAIL = 'fail'
WARNING = 'warning'


class _Results:
    """Collects rule results as ``{caption: {'level', 'pass', 'fail'}}``"""

    def __init__(self):
        self.entries = dict()

    def record(self, caption, level, ekey, ok):
        entry = self.entries.setdefault(caption, {'level': level, 'pass': set(), 'fail': set()})
        entry['pass' if ok else 'fail'].add(ekey)


def earthing_rules_check(network, earthing):
    """Run all earthing rules on ``network`` with its ``earthing`` model.

    Returns ``{caption: {'level': 'fail'|'warning', 'pass': set(ekey),
    'fail': set(ekey)}}``. A caption appears only if the rule applied to at
    least one element."""
    results = _Results()
    # The order of the steps sets the order of the captions in the results
    check_overrides(earthing, results)  # E-01
    check_sources(network, earthing, results)  # E-02, E-03, E-12
    for ekey, element in sorted(network.base_elements.items()):
        if element.code not in constants.NON_ELEMENT_CODES:
            check_element(network, earthing, ekey, element, results)  # E-04 to E-10, E-13
    check_it_first_fault(earthing, results)  # E-11
    for caption, ekey, voltage, limit, _t_f in epr_checks(earthing):  # E-14, E-15
        results.record(caption, FAIL, ekey, voltage <= limit)
    check_it_second_fault(network, earthing, results)  # E-17, E-18
    return results.entries


# Zone level rules

def override_allowed(system, parent):
    """E-01 test: may a busbar set ``system`` below the ``parent`` system?
    TN-C-S needs a PEN to split (TN-C or TN-C-S above); TT works below
    anything except IT."""
    if system == 'TN-C-S':
        return parent in ('TN-C', 'TN-C-S')
    return parent != 'IT'  # TT


def check_overrides(earthing, results):
    """E-01: each busbar override is allowed below its parent system"""
    for ekey, override in sorted(earthing.overrides.items()):
        results.record(E01, FAIL, ekey, override_allowed(override['system'], override['parent']))


def check_sources(network, earthing, results):
    """E-02: the sources of a zone agree on the system.
    E-12: an IT zone has an insulation monitoring device.
    E-03: a TN-S zone is fed by one source at a time."""
    for zone in earthing.zones:
        ekeys = sorted(set(anchor.ekey for anchor in zone['anchors']))
        for ekey in ekeys:
            results.record(E02, FAIL, ekey, not zone['conflict'])
        if zone['system'] == 'IT' and not zone['conflict']:
            imd = any(network.base_elements[ekey].fields['imd_provided']['value'] for ekey in ekeys)
            for ekey in ekeys:
                results.record(E12, WARNING, ekey, imd)
    for ekeys in parallel_source_groups(network, earthing):
        for ekey in ekeys:
            results.record(E03, WARNING, ekey, len(ekeys) == 1)


def parallel_source_groups(network, earthing):
    """Groups of TN-S sources that can feed the same nodes at the same time.

    Sources are grouped by the part of the in-service network they feed.
    Transformers and change-over switches separate the parts, since a
    change-over switch connects only one source at a time."""
    import networkx as nx  # lazy: keeps networkx off the backend start path
    graph = network.zone_graph(ignore_disabled=True,
                               cut_codes=constants.TRAFO_ELEMENT_CODES + ('element_co_switch',))
    if graph is None:
        return []
    groups = dict()
    for zone in earthing.zones:
        if zone['system'] != 'TN-S' or zone['conflict']:
            continue
        for anchor in zone['anchors']:
            element = network.base_elements[anchor.ekey]
            # Transformers have no in_service field: _value() gives None
            if _value(element, 'in_service') is False or anchor.node not in graph:
                continue
            part = frozenset(nx.node_connected_component(graph, anchor.node))
            groups.setdefault(part, set()).add(anchor.ekey)
    return [sorted(ekeys) for _, ekeys in sorted(groups.items(), key=lambda item: min(item[0]))]


# Element level rules

def check_element(network, earthing, ekey, element, results):
    """Rules of a single element, by the system at the element"""
    system = earthing.element_system(ekey)
    code = element.code

    # E-04: a PEN conductor is at least 10 sq.mm Cu / 16 sq.mm Al
    if system == 'TN-C' and code in constants.LINE_ELEMENT_CODES and _value(element, 'cpe') == 'Neutral':
        material = _value(element, 'conductor_material')
        area = _value(element, 'conductor_cross_section')
        neutral = _value(element, 'neutral_xsec')  # neutral size as a fraction of the phase
        if material in PEN_MIN_MM2 and area is not None and neutral is not None:
            results.record(E04, FAIL, ekey, area*neutral >= PEN_MIN_MM2[material])

    # E-05: no switching device opens the PEN conductor
    if system == 'TN-C' and code in constants.SWITCH_ELEMENT_CODES and 'poles' in element.fields:
        results.record(E05, FAIL, ekey, element.fields['poles']['value'] not in PEN_SWITCHING_POLES)

    # E-06: an RCD cannot work in TN-C (the PEN carries the return current)
    if system == 'TN-C' and is_rcd(element):
        results.record(E06, FAIL, ekey, False)

    # E-08: in TT the RCD keeps the touch voltage RA x IΔn within UL
    if system == 'TT' and is_rcd(element):
        r_a = network.gnode_res_mapping.get(earthing.element_node(ekey), 0) or 0
        if r_a > 0:
            results.record(E08, FAIL, ekey, r_a*element.fields['I0']['value'] <= _touch_limit(earthing))
        else:
            results.record(E08_NV, WARNING, ekey, False)

    if code in constants.LOAD_ELEMENT_CODES:
        check_load_rcds(earthing, ekey, element, system, results)


def check_load_rcds(earthing, ekey, element, system, results):
    """E-10: a TT load has an RCD upstream.
    E-13: a socket outlet final circuit up to 32 A has a 30 mA RCD."""
    rcds = None  # found on first use only: the search walks the graph
    if system == 'TT':
        rcds = earthing.upstream_rcds(ekey)
        results.record(E10, WARNING, ekey, bool(rcds))
    if element.fields['supply_type']['value'] == constants.SUPPLY_TYPE_SOCKETS:
        circuit_type, i_n, _ = earthing.circuit_class(ekey)
        if (circuit_type == constants.CIRCUIT_TYPE_FINAL_SOCKETS and i_n is not None
                and i_n <= ADDITIONAL_PROTECTION_LIMIT_A):
            if rcds is None:
                rcds = earthing.upstream_rcds(ekey)
            ok = any((rcd.fields['I0']['value'] or 1e9) <= ADDITIONAL_PROTECTION_IDN_A for rcd in rcds.values())
            results.record(E13, WARNING, ekey, ok)


# IT rules

def check_it_first_fault(earthing, results):
    """E-11: the IT first fault touch voltage RA x Id is within UL"""
    for ekey, result in sorted(earthing.it_results.items()):
        if result['id_a'] is None:
            results.record(E11_NV, WARNING, ekey, False)
        else:
            results.record(E11, FAIL, ekey, result['u_touch_v'] <= _touch_limit(earthing))


def check_it_second_fault(network, earthing, results):
    """E-17 and E-18: protection against a second fault in IT.

    With interconnected exposed parts the second fault is a short circuit
    and must be cleared within the TN time (E-17). With exposed parts earthed
    in groups the touch voltage RA x Ia must stay within UL (E-18)."""
    u_l = _touch_limit(earthing)
    for ekey, nodes in earthing.second_fault_elements().items():
        devices = network.get_upstream_element(ekey, constants.PROTECTION_ELEMENT_CODES)
        limit = network.base_elements[ekey].res_fields.get('disc_time_limit', {}).get('value')
        for node in nodes:
            fault = earthing.second_fault[node]
            if fault['interconnected']:
                # Use the smaller of the second fault current and the minimum
                # symmetric current, as the disconnection rules do elsewhere
                i_a = fault['i_ka']*1000
                if fault.get('i_sym_min_ka'):
                    i_a = min(i_a, fault['i_sym_min_ka']*1000)
                ok = bool(devices) and limit is not None and all(
                    _disconnects(device, i_a, fault['vn_kv'], limit) for device in devices.values())
                results.record(E17, FAIL, ekey, ok)
            elif fault['r_a'] is None:
                results.record(E18_NV, WARNING, ekey, False)
            else:
                currents = [_operating_current(device, fault['vn_kv'], limit) for device in devices.values()]
                ok = bool(currents) and all(i is not None and fault['r_a']*i <= u_l for i in currents)
                results.record(E18, FAIL, ekey, ok)


# Earth potential rise rules

def epr_checks(earthing):
    """Values of rules E-14 and E-15 as ``[(caption, ekey, voltage, limit, t_f)]``.

    The limit is the permissible touch voltage for the fault duration
    ``t_f`` (s)."""
    net = earthing.network
    potentials = earthing.earth_potentials
    busbar_at = {gnode: ekeys[0] for gnode, ekeys in net.busbars_by_node().items()}
    checks = []

    def epr_and_time(ekey, node):
        # Highest EPR at the node (from its own fault or one elsewhere) and
        # how long the node's own fault lasts
        result = potentials[node]
        epr = max(result['epr_v'] or 0, result['epr_received_v'] or 0)
        if result.get('i_k1_ka'):
            t_f = earthing.clearing_time(ekey, node, result['i_k1_ka'])
        else:
            t_f = earthing.max_disc_time
        return epr, t_f

    # E-14: earth grids above 1 kV
    for node, ekey in sorted(busbar_at.items()):
        if node not in potentials or net.base_elements[ekey].fields['r_grid']['value'] <= 0:
            continue
        vn_kv = earthing.node_voltage(node)
        if vn_kv is None or vn_kv <= LV_LIMIT_KV:
            continue
        epr, t_f = epr_and_time(ekey, node)
        checks.append((E14, ekey, epr, standards.permissible_touch_voltage(t_f), t_f))

    # E-15: a TN installation fed by a transformer whose high voltage earth
    # grid is joined to the LV neutral earth sees the EPR of that grid
    # (IS 732 4.5.2.2)
    for zone in earthing.zones:
        for anchor in zone['anchors']:
            element = net.base_elements[anchor.ekey]
            if element.code not in constants.TRAFO_ELEMENT_CODES or anchor.system not in constants.EARTHING_TN_SYSTEMS:
                continue
            vn_lv = earthing.node_voltage(anchor.node)
            if vn_lv is None or vn_lv > LV_LIMIT_KV:
                continue
            hv_node = net.element_nodes(anchor.ekey)[0]
            if hv_node not in potentials or potentials[hv_node]['epr_v'] is None:
                continue
            epr, t_f = epr_and_time(busbar_at.get(hv_node, anchor.ekey), hv_node)
            # A PEN earthed at more than one point halves the fault voltage
            # (Uf = 0.5*RE*IE)
            others = [n for n in zone['nodes'] if n != anchor.node and n in busbar_at
                      and net.base_elements[busbar_at[n]].fields['r_grid']['value'] > 0]
            u_f = 0.5*epr if others else epr
            checks.append((E15, anchor.ekey, u_f, standards.permissible_touch_voltage(t_f), t_f))
    return checks


# Helpers

def _value(element, code):
    """Value of field ``code``, or None if the element has no such field
    (for example a line without a CPE size)"""
    field = element.fields.get(code)
    return None if field is None else field['value']


def _touch_limit(earthing):
    """Conventional touch voltage limit UL (V)"""
    return earthing.settings['touch_voltage_limit']


def _disconnects(device, i_a, vn_kv, limit):
    """True if the device trips within ``limit`` (s) at the fault current
    ``i_a`` (A): its upper-curve current at ``limit`` is below ``i_a``"""
    model = device_model(device)
    if model is None or limit is None:
        return False
    try:
        return max(model.get_current(limit))*device_scale(device, vn_kv) < i_a
    except (TypeError, ValueError):
        return False


def _operating_current(device, vn_kv, limit):
    """Ia (A): the current that makes the device trip in time. For an RCD
    this is IΔn, else the upper-curve current at the time limit."""
    if is_rcd(device):
        return device.fields['I0']['value'] or None
    model = device_model(device)
    if model is None or limit is None:
        return None
    try:
        return max(model.get_current(limit))*device_scale(device, vn_kv)
    except (TypeError, ValueError):
        return None
