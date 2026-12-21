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

"""Earthing rules E-01 to E-27 of the electrical rules check (ADR 0037 to 0039,
0043, 0045, 0047, 0052, 0053).

The rules are ordinary expression rules of ``rulescheck`` (see
:data:`earthing_rules`). The expressions only compare values; the values
come from the functions in this module through :class:`EarthingView`, which
the rule expressions read as ``g`` (for example ``g.system``, ``g.r_a``).

E-07 and E-09 (disconnection times in TN and TT) are the expression rules
*Automatic disconnection time of line/load* in ``rulescheck`` (rules P-01 and P-02, ADR 0061), with the
per-circuit time limit. E-16 (system label against the cable data) is
E-23, worked out from the earth connections (ADR 0047).
"""

import functools
import logging
from collections import namedtuple

import networkx as nx

from ..core import constants, standards
from ..core.expressions import ExpressionError
from .earthing import LV_LIMIT_KV, device_model, device_scale, is_rcd
from .earthnetworks import BODY, linked, neutral_without_network
from .networkmodel import edge_elements
from .ruleinfo import RuleInfo

# One limit check of an HV earth fault (ADR 0064): the voltage, its
# permissible value, the fault duration tF (s) the limit is read for and a
# text naming the fault and the device that gives tF
Check = namedtuple('Check', 'value limit t_f basis')

log = logging.getLogger(__name__)

PEN_SWITCHING_POLES = ('SPN', 'DP', 'TPN', 'FP')
PEN_MIN_MM2 = {'Copper': 10, 'Aluminium': 16}  # IEC 60364-5-54 543.4.1
ADDITIONAL_PROTECTION_LIMIT_A = 32  # IEC 60364-4-41 411.3.3
ADDITIONAL_PROTECTION_IDN_A = 0.03
SOURCE_CODES = ('element_grid', 'element_generator', *constants.TRAFO_ELEMENT_CODES)

# Rule captions, shown in the rules check results
E01 = 'Earthing system override allowed below the upstream system'
E02 = 'Sources of a zone have the same earthing system'
E03 = 'TN-S zone fed by a single source at a time'
E04 = 'TN-C: PEN conductor at least 10 sq.mm Cu / 16 sq.mm Al'
E05 = 'TN-C: no switching device opens the PEN conductor'
E06 = 'TN-C: no RCD in a TN-C system'
E08 = 'TT: RA x IΔn ≤ UL for the RCD'
E08_NV = 'TT: earth electrode resistance RA given for the RCD check'
E10 = 'TT: load protected by an RCD'
E11 = 'IT: RA x Id ≤ UL for the first fault'
E11_NV = 'IT: first fault verifiable (capacitance, IMD or neutral impedance and RA given)'
E12 = 'IT: insulation monitoring device provided'
E13 = 'Socket outlet circuit up to 32 A protected by a 30 mA RCD'
E14 = ('Earth potential rise UE of the HV earth within UE permissible (UTp), with no touch voltage measures;'
       ' if not, provide measures and verify the touch voltages')
E15 = 'Voltage on LV equipment enclosures (Uf) from a high voltage earth fault within the permissible touch voltage'
E17 = 'IT: second fault disconnected within the TN time, exposed parts interconnected'
E18 = 'IT: RA x Ia ≤ UL, exposed parts earthed in groups'
E18_NV = 'IT: earth electrode resistance RA given for exposed parts earthed in groups'
E19 = 'One earth electrode entry per node'
E20 = 'Neutral earthing matches the earthing system'
E21 = 'Line with a PEN conductor feeds a TN-C or TN-C-S system'
E22 = 'Voltage across LV equipment insulation (U1, U2) from a high voltage earth fault within the permissible limit'
E23_TN = ('Declared TT, but the protective conductors join the exposed parts here to the source neutral,'
          ' which makes it TN')
E23_TT = ('Declared TN, but the exposed parts here reach the source neutral only through the ground,'
          ' which makes it TT')
E24 = ('Supply grid at the transformer HV terminal with no cable or overhead line data between them:'
       ' the grid neutral counts as earthed inside the substation, so the earth potential rise here is'
       ' too low. Draw the supply cable or line')
E25 = ('Spacing between parallel circuits not given: their coupling through the earth they share is left out,'
       ' so the earth fault current may be too high and the earth potential rise wrong')
E26 = ('TT board fed from a TN system: RCD at the source end of its incoming cable, unless the board is'
       ' class II up to its own RCD, which the data does not show')
E27 = ('Changeover or open switch between two TN sources that each bond their neutral to PE: neutral'
       ' switched (four-pole). Otherwise the neutral joins both bonds, neutral current flows in the protective'
       ' conductors and the earth fault current near the sources may be higher than calculated')
NO_RETURN = 'No earth fault current here: the earthing conductors reach no earth electrode or earthed source'
NO_NETWORK = 'Earthed neutral not connected to an earth electrode: choose its neutral earth'

# Rule levels: a failed rule is an error, unless its caption is listed here
FAIL = 'fail'
WARNING = 'warning'
WARNING_RULES = frozenset({E03, E08_NV, E10, E11_NV, E12, E13, E18_NV, E21, E23_TN, E23_TT, E24, E25, E26, E27,
                           NO_RETURN, NO_NETWORK})

# The rules, in the format of ``rulescheck.rules_check``. A rule that never
# fails is written with the check ``False``: it only lists the elements its
# match finds (for example "RA not given").
earthing_rules = {
# Zone and source rules
E01: ('arg1',
      (['element_busbar'], 'g.override_allowed is not None', 'all'),
      ('self', 'g.override_allowed')),
E02: ('not arg1',
      (SOURCE_CODES, 'g.zone_conflict is not None', 'all'),
      ('self', 'g.zone_conflict')),
E03: ('arg1 == 1',
      (SOURCE_CODES, 'g.parallel_sources is not None', 'all'),
      ('self', 'g.parallel_sources')),
E12: ('arg1',
      (SOURCE_CODES, 'g.it_imd is not None', 'all'),
      ('self', 'g.it_imd')),
E27: ('arg1 in %r' % (PEN_SWITCHING_POLES,),
      ((*constants.SWITCH_ELEMENT_CODES, 'element_co_switch'), 'g.joins_bonded_sources', 'all'),
      ('self', 'e.f.poles')),
# TN-C
E04: ('arg1[0]*arg1[1] >= arg1[2]',
      (constants.LINE_ELEMENT_CODES,
       "g.system == 'TN-C' and e.f.cpe == 'Neutral' and e.f.conductor_material in %r"
       " and e.f.conductor_cross_section is not None and e.f.neutral_xsec is not None" % (PEN_MIN_MM2,), 'all'),
      ('self', 'e.f.conductor_cross_section, e.f.neutral_xsec, %r[e.f.conductor_material]' % (PEN_MIN_MM2,))),
E05: ('arg1 not in %r' % (PEN_SWITCHING_POLES,),
      (constants.SWITCH_ELEMENT_CODES, "g.system == 'TN-C' and e.f.poles is not None", 'all'),
      ('self', 'e.f.poles')),
E06: ('False',
      (['element_circuitbreaker'], "g.system == 'TN-C' and g.is_rcd", 'all'),
      ('constant', 0)),
# TT
E08: ('arg1[0]*arg1[1] <= arg1[2]',
      (['element_circuitbreaker'], "g.system == 'TT' and g.is_rcd and g.r_a is not None", 'all'),
      ('self', 'g.r_a, e.f.I0, g.u_l')),
E08_NV: ('False',
         (['element_circuitbreaker'], "g.system == 'TT' and g.is_rcd and g.r_a is None", 'all'),
         ('constant', 0)),
E10: ('arg1',
      (constants.LOAD_ELEMENT_CODES, "g.system == 'TT'", 'all'),
      ('self', 'g.has_rcd')),
# Additional protection of socket outlet circuits
E13: ('arg1',
      (constants.LOAD_ELEMENT_CODES,
       'e.f.supply_type == %r and g.circuit_type == %r and g.i_n is not None and g.i_n <= %r'
       % (constants.SUPPLY_TYPE_SOCKETS, constants.CIRCUIT_TYPE_FINAL_SOCKETS, ADDITIONAL_PROTECTION_LIMIT_A),
       'all'),
      ('self', 'g.has_30ma_rcd')),
# IT first fault
E11: ('arg1[0] <= arg1[1]',
      (('element_busbar', *SOURCE_CODES), 'g.it_u_touch_v is not None', 'all'),
      ('self', 'g.it_u_touch_v, g.u_l')),
E11_NV: ('False',
         (('element_busbar', *SOURCE_CODES), 'g.it_checked and g.it_u_touch_v is None', 'all'),
         ('constant', 0)),
# Earth potential rise: (voltage, permissible limit)
E14: ('arg1[0] <= arg1[1]',
      (('element_busbar', *SOURCE_CODES), 'g.epr_e14 is not None', 'all'),
      ('self', 'g.epr_e14')),
E15: ('arg1[0] <= arg1[1]',
      (('element_busbar', *constants.TRAFO_ELEMENT_CODES), 'g.epr_e15 is not None', 'all'),
      ('self', 'g.epr_e15')),
# Stress voltages on the LV busbars (ADR 0062): U1 inside the substation,
# U2 elsewhere, as (U, U, permissible limit)
E22: ('max(arg1[0], arg1[1]) <= arg1[2]',
      (('element_busbar', *constants.TRAFO_ELEMENT_CODES), 'g.stress_e22 is not None', 'all'),
      ('self', 'g.stress_e22')),
# IT second fault. E-17: every upstream device trips at the fault current
# within the time limit (as the disconnection rules). E-18: RA x Ia within UL.
# Ia is referred to the fault's voltage with vn_device/vn_fault (C69)
E17: ('max(arg1[0].get_current(arg2[1]))*(arg1[1]/arg2[2]) < arg2[0]',
      (constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES, "g.second_fault == 'interconnected'", 'all'),
      ('upstream', constants.PROTECTION_ELEMENT_CODES, 'e.fault_protection_model, e.r.vn_kv'),
      ('self', 'g.second_fault_i_a, e.r.disc_time_limit, g.second_fault_vn_kv')),
E18: ('arg1[0]*arg1[1] <= arg1[2]',
      (constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES,
       "g.second_fault == 'groups' and g.second_fault_r_a is not None", 'all'),
      ('self', 'g.second_fault_r_a, g.second_fault_operating_a, g.u_l')),
E18_NV: ('False',
         (constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES,
          "g.second_fault == 'groups' and g.second_fault_r_a is None", 'all'),
         ('constant', 0)),
# Earthing inputs (ADR 0043). E-19: an element with an electrode entry
# shares its node with no other entry. E-20: the neutral earthing of each
# source winding suits its system. E-21: a PEN line ends in TN-C or TN-C-S.
E19: ('arg1 <= 1',
      (('element_busbar', *SOURCE_CODES), 'g.electrode_entries is not None', 'all'),
      ('self', 'g.electrode_entries')),
E20: ('arg1',
      (SOURCE_CODES, 'g.neutral_matches_system is not None', 'all'),
      ('self', 'g.neutral_matches_system')),
E21: ('arg1',
      (constants.LINE_ELEMENT_CODES, 'g.pen_feeds_tn_c is not None', 'all'),
      ('self', 'g.pen_feeds_tn_c')),
# E-23: the declared system against the system the earth connections give
# (ADR 0047 section 4). The declared system still sets the disconnection
# times; these warnings only list the busbars where the two differ.
E23_TN: ('False',
         (['element_busbar'], "g.worked_out_mismatch == 'TN'", 'all'),
         ('constant', 0)),
E23_TT: ('False',
         (['element_busbar'], "g.worked_out_mismatch == 'TT'", 'all'),
         ('constant', 0)),
# E-24: a supply grid drawn at a transformer's HV terminal, or joined to it
# without earth coupling, puts the utility neutral earth inside the
# substation (C20). The transformers are listed; the analysis is unchanged.
E24: ('False',
      (['element_transformer', 'element_transformer3w'], 'g.grid_inside_substation', 'all'),
      ('constant', 0)),
# E-25: a line with circuits in parallel and an earth path, without the
# spacing between the circuits (backlog C30). The lines are listed; their
# coupling through the earth is left out.
E25: ('False',
      (constants.LINE_ELEMENT_CODES, 'g.circuit_spacing_missing', 'all'),
      ('constant', 0)),
# E-26: a TT board fed from a TN board through a line (backlog C22). A
# fault in the board before its own RCD returns through RA and the earth,
# too little current for an overcurrent device, so the line needs an RCD at
# its source end unless that part is class II (IEC 60364-4-41 411.5; not in
# the data, so a warning). A board whose line joins it to the TN protective
# conductor is not TT at all: E-23 lists it instead.
E26: ('arg1',
      (['element_busbar'], 'g.tn_fed_tt_board is not None', 'all'),
      ('self', 'g.tn_fed_tt_board')),
# A node whose return conductors reach no electrode and no source has no
# earth return path: its L-G current is 0 (ADR 0043 decision 6). Only the
# busbar at such a node is listed (owner, 2026-12-21): the lines and loads
# touching it would repeat the same node many times.
NO_RETURN: ('False',
            (['element_busbar'], 'g.no_earth_return', 'all'),
            ('constant', 0)),
# Earth network inputs (ADR 0047): an earthed source neutral on no network
NO_NETWORK: ('False',
             (SOURCE_CODES, 'g.neutral_without_network', 'all'),
             ('constant', 0)),
}


# ID and standard clause of each earthing rule (ADR 0061). The numbers are
# those of ADR 0037 to 0053; E-07 and E-09 (disconnection times) are rules
# P-01 and P-02, E-16 is E-23. A rule with two captions (a check and its
# "not verifiable" listing) shares one ID.
_IEC_41 = 'IEC 60364-4-41 '
RULE_INFO = {
    E01: RuleInfo('E-01', 'E', 'IEC 60364-1 312.2'),
    E02: RuleInfo('E-02', 'E', 'IEC 60364-1 312.2'),
    E03: RuleInfo('E-03', 'E', 'IEC 60364-4-44 444.4.7'),
    E04: RuleInfo('E-04', 'E', 'IEC 60364-5-54 543.4.1'),
    E05: RuleInfo('E-05', 'E', 'IEC 60364-4-46 461.2'),
    E06: RuleInfo('E-06', 'E', _IEC_41 + '411.4.5'),
    E08: RuleInfo('E-08', 'E', _IEC_41 + '411.5.3'),
    E08_NV: RuleInfo('E-08', 'E', _IEC_41 + '411.5.3'),
    E10: RuleInfo('E-10', 'E', _IEC_41 + '411.5.2'),
    E11: RuleInfo('E-11', 'E', _IEC_41 + '411.6.2'),
    E11_NV: RuleInfo('E-11', 'E', _IEC_41 + '411.6.2'),
    E12: RuleInfo('E-12', 'E', _IEC_41 + '411.6.3.1'),
    E13: RuleInfo('E-13', 'E', _IEC_41 + '411.3.3'),
    E14: RuleInfo('E-14', 'E', 'IEC 61936-1 10.4; EN 50522 5.4.2'),
    E15: RuleInfo('E-15', 'E', 'IEC 60364-4-44 442.2'),
    E17: RuleInfo('E-17', 'E', _IEC_41 + '411.6.4'),
    E18: RuleInfo('E-18', 'E', _IEC_41 + '411.6.4'),
    E18_NV: RuleInfo('E-18', 'E', _IEC_41 + '411.6.4'),
    E19: RuleInfo('E-19', 'E', None),
    E20: RuleInfo('E-20', 'E', 'IEC 60364-1 312.2'),
    E21: RuleInfo('E-21', 'E', 'IEC 60364-5-54 543.4'),
    E22: RuleInfo('E-22', 'E', 'IEC 60364-4-44 442.2, Table 44.A2'),
    E23_TN: RuleInfo('E-23', 'E', 'IEC 60364-1 312.2'),
    E23_TT: RuleInfo('E-23', 'E', 'IEC 60364-1 312.2'),
    E24: RuleInfo('E-24', 'E', None),
    E25: RuleInfo('E-25', 'E', None),
    E26: RuleInfo('E-26', 'E', _IEC_41 + '411.5'),
    E27: RuleInfo('E-27', 'E', 'IEC 60364-4-44 444.4.7'),
    NO_RETURN: RuleInfo('E-28', 'E', _IEC_41 + '411.3.1.1'),
    NO_NETWORK: RuleInfo('E-29', 'E', None),
}


def earthing_rules_check(network, earthing):
    """Run only the earthing rules (for tests and checks of one model).

    Returns ``{caption: {'level': 'fail'|'warning', 'pass': set(ekey),
    'fail': set(ekey)}}``. A caption appears only if the rule applied to at
    least one element."""
    from .rulescheck import rules_check  # rulescheck imports this module
    passed, failed = rules_check(network, {}, {}, earthing_rules, earthing=earthing)
    results = dict()
    for caption in earthing_rules:
        if caption in passed or caption in failed:
            results[caption] = {'level': WARNING if caption in WARNING_RULES else FAIL,
                                'pass': passed.get(caption, set()), 'fail': failed.get(caption, set())}
    return results


# Values read by the rule expressions

class RuleData:
    """Values of the earthing rules for one rules check run.

    Network wide values (zones, earth potential checks) are worked out once
    on first use and shared by all elements."""

    def __init__(self, network, earthing):
        self.network = network
        self.earthing = earthing

    def view(self, ekey):
        """The ``g`` object of the rule expressions of element ``ekey``"""
        return EarthingView(self, ekey)

    @functools.cached_property
    def zone_conflict(self):
        """``{source ekey: True if the sources of any of its zones disagree}``"""
        results = dict()
        for zone in self.earthing.zones:
            for anchor in zone['anchors']:
                results[anchor.ekey] = results.get(anchor.ekey, False) or zone['conflict']
        return results

    @functools.cached_property
    def it_imd(self):
        """``{source ekey: True if each of its IT zones has an IMD}``, for IT
        zones whose sources agree"""
        results = dict()
        for zone in self.earthing.zones:
            if zone['system'] != 'IT' or zone['conflict']:
                continue
            ekeys = set(anchor.ekey for anchor in zone['anchors'])
            imd = any(self.network.base_elements[ekey].fields['imd_provided']['value'] for ekey in ekeys)
            for ekey in ekeys:
                results[ekey] = results.get(ekey, True) and imd
        return results

    @functools.cached_property
    def parallel_sources(self):
        """``{TN-S source ekey: number of sources that can feed its nodes at
        the same time}`` (the largest group if it is in several)"""
        results = dict()
        for ekeys in parallel_source_groups(self.network, self.earthing):
            for ekey in ekeys:
                results[ekey] = max(results.get(ekey, 0), len(ekeys))
        return results

    @functools.cached_property
    def bonded_source_ties(self):
        """Keys of the devices that rule E-27 checks (:func:`bonded_source_ties`)"""
        return bonded_source_ties(self.network, self.earthing)

    @functools.cached_property
    def epr(self):
        """``{caption: {ekey: (voltage, limit)}}`` of E-14 and E-15; the worst
        case if an element is checked more than once"""
        results = {E14: {}, E15: {}}
        for caption, ekey, voltage, limit, _t_f in epr_checks(self.earthing):
            old = results[caption].get(ekey)
            if old is None or voltage - limit > old[0] - old[1]:
                results[caption][ekey] = (voltage, limit)
        return results

    @functools.cached_property
    def stress(self):
        """``{busbar or transformer ekey: (U1 or U2, U1 or U2, limit)}`` of
        E-22, from the LV board checks (ADR 0062): U1 inside the
        substation, U2 elsewhere.

        A node inside the substation with no busbar (the transformer's LV
        terminals, nodes behind its switching devices) is reported on the
        transformer, with the worst such node, where no busbar of that
        substation already shows a U1 as bad or worse (C70)."""
        results = {}
        entries = board_checks(self.earthing)
        sources = substation_sources(self.earthing)
        worst_busbar, worst_node = {}, {}
        for ekey, node, inside, _uf, us in entries:
            if ekey is not None:
                results[ekey] = (us.value, us.value, us.limit)
            if not inside:
                continue
            # The worst U1 of each transformer's substation, busbars and
            # nodes without a busbar apart
            target = worst_busbar if ekey is not None else worst_node
            for source in sources.get(node, ()):
                old = target.get(source)
                if old is None or us.value - us.limit > old.value - old.limit:
                    target[source] = us
        for source, us in worst_node.items():
            busbar = worst_busbar.get(source)
            if busbar is None or us.value - us.limit > busbar.value - busbar.limit + 1e-9:
                results[source] = (us.value, us.value, us.limit)
        return results

    @functools.cached_property
    def source_nodes(self):
        return {node for node, _ekey, _suffix in self.source_windings}

    @functools.cached_property
    def worked_out(self):
        """``{gnode: 'TN' | 'TT'}`` from the earth connections (E-23)"""
        from .returnpath import worked_out_systems
        earthing = self.earthing
        return worked_out_systems(self.network, earthing.frequency_hz, earthing.settings['soil_resistivity'],
                                  earthing.default_system)

    @functools.cached_property
    def grids_inside(self):
        """``{transformer ekey: [grid ekey]}`` (E-24)"""
        from .returnpath import grids_inside_substations
        earthing = self.earthing
        return grids_inside_substations(self.network, earthing.frequency_hz, earthing.settings['soil_resistivity'],
                                        earthing.default_system)

    @functools.cached_property
    def second_fault_elements(self):
        return self.earthing.second_fault_elements()

    @functools.cached_property
    def source_windings(self):
        return self.network.source_windings()

    @functools.cached_property
    def electrode_entries(self):
        """``{gnode: [ekey, ...]}``: the elements with an electrode entry at
        each node, one item per entry (E-19)"""
        return electrode_entries(self.network)


class EarthingView:
    """Earthing values of one element, read in rule expressions as ``g``.

    Each value is worked out on first use. Without an earthing model every
    value is None."""

    def __init__(self, data, ekey):
        self.data = data
        self.ekey = ekey
        self.cache = dict()

    def get(self, name):
        if name not in self.cache:
            data = self.data
            if data.earthing is None:
                self.cache[name] = None
            else:
                self.cache[name] = VIEW_VALUES[name](data, self.ekey, self)
        return self.cache[name]


def earthing_view_attribute(obj, name):
    """Attribute resolver of :class:`EarthingView` for rule expressions"""
    if name in VIEW_VALUES:
        return obj.get(name)
    raise ExpressionError('Unknown earthing value %r' % name)


def _element(data, ekey):
    return data.network.base_elements[ekey]


def _upstream_rcds(data, ekey, view):
    if 'rcds' not in view.cache:
        view.cache['rcds'] = data.earthing.upstream_rcds(ekey)
    return view.cache['rcds']


def _override_allowed(data, ekey, view):
    override = data.earthing.overrides.get(ekey)
    return override_allowed(override['system'], override['parent']) if override else None


def _r_a(data, ekey, view):
    """Earth resistance RA of the exposed parts at the element (None if
    they reach no earth)"""
    return data.earthing.node_ra.get(data.earthing.element_node(ekey))


def _it_u_touch_v(data, ekey, view):
    result = data.earthing.it_results.get(ekey)
    return result['u_touch_v'] if result and result['id_a'] is not None else None


def _second_fault(data, ekey, view):
    """Second fault values of an IT line or load, over all its check nodes:
    'interconnected' only if every node is, the smallest fault current and
    the largest RA (None if any node has no electrode)"""
    nodes = data.second_fault_elements.get(ekey)
    if not nodes:
        return None
    faults = [data.earthing.second_fault[node] for node in nodes]
    currents = [min(f['i_ka'], f['i_sym_min_ka'] or f['i_ka'])*1000 for f in faults]
    r_as = [f['r_a'] for f in faults]
    view.cache['second_fault_i_a'] = min(currents)
    view.cache['second_fault_vn_kv'] = faults[0]['vn_kv']
    view.cache['second_fault_r_a'] = None if None in r_as else max(r_as)
    return 'interconnected' if all(f['interconnected'] for f in faults) else 'groups'


def _second_fault_value(name):
    def value(data, ekey, view):
        view.get('second_fault')
        return view.cache.get(name)
    return value


def _second_fault_operating_a(data, ekey, view):
    """Largest operating current Ia of the upstream devices (None if a device
    has none, or there is no device)"""
    devices = data.network.get_upstream_element(ekey, constants.PROTECTION_ELEMENT_CODES)
    limit = _element(data, ekey).res_fields.get('disc_time_limit', {}).get('value')
    currents = [_operating_current(device, view.get('second_fault_vn_kv'), limit) for device in devices.values()]
    if not currents or None in currents:
        return None
    return max(currents)


def _neutral_without_network(data, ekey):
    """:func:`earthnetworks.neutral_without_network` of an element"""
    networks = getattr(data.network.project, 'earth_networks', None) or {}
    return neutral_without_network(_element(data, ekey), networks)


def _electrode_entries(data, ekey, view):
    """Number of electrode entries at the node of a busbar or source winding
    that has one itself (the largest over a transformer's windings), else
    None (E-19)"""
    entries = data.electrode_entries
    own = [node for node, ekeys in entries.items() if ekey in ekeys]
    if not own:
        return None
    return max(len(entries[node]) for node in own)


def _neutral_matches_system(data, ekey, view):
    """E-20: True if the neutral earthing of every winding of a source suits
    the earthing system of its zone; None for a source without a system.
    IT needs *Isolated* or *Impedance*; TN and TT an earthed neutral
    (*Solid* or *Impedance*)."""
    element = _element(data, ekey)
    results = []
    for node, key, suffix in data.source_windings:
        if key != ekey or 'neutral_earthing' + suffix not in element.fields:
            continue
        system = data.earthing.node_system.get(node)
        if system is None:
            continue
        neutral = element.fields['neutral_earthing' + suffix]['value']
        if system == 'IT':
            results.append(neutral in (constants.NEUTRAL_ISOLATED, constants.NEUTRAL_IMPEDANCE))
        else:
            results.append(neutral != constants.NEUTRAL_ISOLATED)
    return all(results) if results else None


def _grid_inside_substation(data, ekey, view):
    """E-24: True for a transformer whose HV terminal (above LV) reaches a
    supply grid's earthed neutral without earth coupling"""
    if ekey not in data.grids_inside:
        return False
    nodes = data.network.element_nodes(ekey)
    voltage = data.earthing.node_voltage(nodes[0])
    return voltage is not None and voltage > LV_LIMIT_KV


def _circuit_spacing_missing(data, ekey, view):
    """E-25: True for an in-service line with circuits in parallel and an
    earth path, whose spacing between circuits is not given"""
    element = _element(data, ekey)
    return bool(element.fields['in_service']['value'] and element.circuit_spacing_missing())


def _worked_out_mismatch(data, ekey, view):
    """E-23: for a busbar at an LV node, the system the earth connections
    give ('TN' or 'TT') where it differs from the declared TN or TT system;
    else None. IT is left out (E-20 checks its neutral earthing)."""
    node = data.earthing.element_node(ekey)
    declared = data.earthing.node_system.get(node)
    voltage = data.earthing.node_voltage(node)
    if declared is None or declared == 'IT' or voltage is None or voltage > LV_LIMIT_KV:
        return None
    # A source terminal node is the substation itself: its LV exposed parts
    # may share the neutral's earth in every system (IEC 60364-4-44 442)
    if node in data.source_nodes:
        return None
    worked = data.worked_out.get(node)
    family = 'TT' if declared == 'TT' else 'TN'
    return worked if worked is not None and worked != family else None


def _tn_fed_tt_board(data, ekey, view):
    """E-26: for a busbar set to TT below a TN system and fed through a
    line, True if every incoming line has an RCD on its source side; None
    where the rule does not apply"""
    # Step 1: a TT override below a TN system, whose earth connections
    # really make it TT (else E-23 lists it)
    override = data.earthing.overrides.get(ekey)
    if not override or override['system'] != 'TT' or not str(override['parent']).startswith('TN'):
        return None
    if _worked_out_mismatch(data, ekey, view) == 'TN':
        return None
    # Step 2: the nearest line on each path to the source. Without one the
    # TN and TT parts meet at the board itself: nothing to check here.
    lines = data.network.get_upstream_element(ekey, constants.LINE_ELEMENT_CODES)
    if not lines:
        return None
    # Step 3: an RCD between each line and the source covers the line and
    # the board up to its own RCD
    return all(data.earthing.upstream_rcds(line) for line in lines)


def _pen_feeds_tn_c(data, ekey, view):
    """E-21: for a line with a PEN conductor (IEC LT cable with CPE
    *Neutral*, OH line with CPE *Neutral (PEN)*), True if the system at
    both of its ends is TN-C or TN-C-S; None for other lines"""
    element = _element(data, ekey)
    if not getattr(element, 'has_pen', lambda: False)():
        return None
    nodes = data.network.element_nodes(ekey)
    systems = [data.earthing.node_system.get(node) for node in nodes]
    return all(system in ('TN-C', 'TN-C-S') for system in systems)


VIEW_VALUES = {
    'system': lambda d, k, v: d.earthing.element_system(k),
    'is_rcd': lambda d, k, v: is_rcd(_element(d, k)),
    'r_a': _r_a,
    'u_l': lambda d, k, v: d.earthing.settings['touch_voltage_limit'],
    'has_rcd': lambda d, k, v: bool(_upstream_rcds(d, k, v)),
    'has_30ma_rcd': lambda d, k, v: any((rcd.fields['I0']['value'] or 1e9) <= ADDITIONAL_PROTECTION_IDN_A
                                        for rcd in _upstream_rcds(d, k, v).values()),
    'circuit_type': lambda d, k, v: d.earthing.circuit_class(k)[0],
    'i_n': lambda d, k, v: d.earthing.circuit_class(k)[1],
    'override_allowed': _override_allowed,
    'zone_conflict': lambda d, k, v: d.zone_conflict.get(k),
    'it_imd': lambda d, k, v: d.it_imd.get(k),
    'parallel_sources': lambda d, k, v: d.parallel_sources.get(k),
    'joins_bonded_sources': lambda d, k, v: k in d.bonded_source_ties,
    'it_checked': lambda d, k, v: k in d.earthing.it_results,
    'it_u_touch_v': _it_u_touch_v,
    'epr_e14': lambda d, k, v: d.epr[E14].get(k),
    'epr_e15': lambda d, k, v: d.epr[E15].get(k),
    'stress_e22': lambda d, k, v: d.stress.get(k),
    'second_fault': _second_fault,
    'second_fault_i_a': _second_fault_value('second_fault_i_a'),
    'second_fault_vn_kv': _second_fault_value('second_fault_vn_kv'),
    'second_fault_r_a': _second_fault_value('second_fault_r_a'),
    'second_fault_operating_a': _second_fault_operating_a,
    'electrode_entries': _electrode_entries,
    'neutral_matches_system': _neutral_matches_system,
    'pen_feeds_tn_c': _pen_feeds_tn_c,
    'worked_out_mismatch': _worked_out_mismatch,
    'tn_fed_tt_board': _tn_fed_tt_board,
    'grid_inside_substation': _grid_inside_substation,
    'circuit_spacing_missing': _circuit_spacing_missing,
    'no_earth_return': lambda d, k, v: bool(set(d.network.element_nodes(k)) & d.earthing.no_return_nodes),
    'neutral_without_network': lambda d, k, v: _neutral_without_network(d, k),
    # Minimum L-G current (kA) of a fault onto the line's return conductor
    # where it is connected at the source end only, else None (ADR 0046)
    'line_fault_ka': lambda d, k, v: d.earthing.line_faults[k][1] if k in d.earthing.line_faults else None,
}


# Helper functions of the values

def override_allowed(system, parent):
    """E-01 test: may a busbar set ``system`` below the ``parent`` system?
    TN-C-S needs a PEN to split (TN-C or TN-C-S above); TT works below
    anything except IT."""
    if system == 'TN-C-S':
        return parent in ('TN-C', 'TN-C-S')
    return parent != 'IT'  # TT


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
            fields = network.base_elements[anchor.ekey].fields
            # Transformers have no in_service field
            if ('in_service' in fields and fields['in_service']['value'] is False) or anchor.node not in graph:
                continue
            part = frozenset(nx.node_connected_component(graph, anchor.node))
            groups.setdefault(part, set()).add(anchor.ekey)
    return [sorted(ekeys) for _, ekeys in sorted(groups.items(), key=lambda item: min(item[0]))]


def bonded_source_ties(network, earthing):
    """Devices whose open way lies between two parts of a TN-S or TN-C-S
    zone that are each fed by their own TN source with an earthed neutral
    (E-27, ADR 0053): a changeover switch, or a switching device left open
    (a bus coupler).

    Each such source bonds its neutral to PE. If the device does not switch
    the neutral, the neutral runs through it and joins the two bonds, so
    neutral current also flows in the protective conductors. The return path
    model does not carry a separate neutral (backlog C25), so it cannot show
    the effect; the rule asks for a four-pole device instead. TN-C is left
    out: there the neutral is the PEN, which must not be switched (E-05)."""
    import networkx as nx  # lazy: keeps networkx off the backend start path
    # Step 1: the parts that are fed together, joined by closed links only
    # (transformers end a zone and have no links)
    links = {ekey: network.element_links(ekey) for ekey in network.base_elements}
    graph = nx.Graph()
    graph.add_nodes_from(network.global_nodes)
    graph.add_edges_from((u, w) for ekey_links in links.values() for u, w, closed in ekey_links if closed)
    part_of = {node: index for index, part in enumerate(nx.connected_components(graph)) for node in part}

    # Step 2: the parts with an in-service TN source whose neutral is earthed
    # (the system the source itself declares: the zone may hold both sources)
    declared = {(anchor.node, anchor.ekey): anchor.system for zone in earthing.zones for anchor in zone['anchors']}
    bonded_parts = set()
    for node, ekey, suffix in network.source_windings():
        element = network.base_elements[ekey]
        if not network.element_in_service(ekey) or node not in part_of:
            continue
        neutral = element.fields.get('neutral_earthing' + suffix, {}).get('value')
        if declared.get((node, ekey)) in constants.EARTHING_TN_SYSTEMS and neutral != constants.NEUTRAL_ISOLATED:
            bonded_parts.add(part_of[node])

    # Step 3: devices with an open way between two such parts, in a zone
    # where the neutral and PE are separate conductors
    results = set()
    for ekey, ekey_links in links.items():
        for u, w, closed in ekey_links:
            if closed or part_of.get(u) == part_of.get(w):
                continue
            systems = {earthing.node_system.get(u), earthing.node_system.get(w)}
            if part_of.get(u) in bonded_parts and part_of.get(w) in bonded_parts \
                    and systems <= {'TN-S', 'TN-C-S'}:
                results.add(ekey)
    return results


def electrode_entries(network):
    """``{gnode: [ekey, ...]}``: the elements with an earth electrode entry
    (a resistance, not an ideal earth) at each node: busbar electrodes,
    source neutral earths RE or RB, and the substation earth RE of a
    transformer at its HV node. Each element counts once per earth network
    it is on at the node (:meth:`EarthModel.entries`, ADR 0047); elements
    out of service are left out."""
    results = dict()
    for gnode, entries in network.earth_model().in_service_view(network.in_service_keys()).entries().items():
        for ekey, r in entries:
            if r:
                results.setdefault(gnode, []).append(ekey)
    return results


def _winding_suffix(network, anchor):
    """Field suffix of the transformer winding an anchor stands for"""
    element = network.base_elements[anchor.ekey]
    if element.code != 'element_transformer3w':
        return ''
    return '_mv' if network.element_nodes(anchor.ekey)[1] == anchor.node else '_lv'


def epr_checks(earthing):
    """Values of rules E-14 and E-15 as ``[(caption, ekey, voltage, limit, t_f)]``.

    E-14 compares UE of an HV earth with UE permissible, UTp
    (:func:`hv_earth_checks`); E-15 compares Uf of each LV busbar outside
    the substation with UTp, for the time the fault lasts (``t_f``, s).
    Each board carries its own E-15 entry; the transformer has none
    (owner 2026-12-21)."""
    entries = electrode_entries(earthing.network)
    checks = []

    # E-14: earth grids above 1 kV, on the elements that hold the electrode
    # and on the busbar at the node (which shows UE and UE permissible)
    for node, (check, busbar) in hv_earth_checks(earthing).items():
        ekeys = set(entries.get(node, []))
        if not ekeys:
            continue
        if busbar is not None:
            ekeys.add(busbar)
        for ekey in sorted(ekeys):
            checks.append((E14, ekey, check.value, check.limit, check.t_f))

    # E-15: the LV busbars outside the substation, whatever their system
    # (ADR 0062, after ADR 0058)
    for ekey, _node, inside, uf, _stress in board_checks(earthing):
        if ekey is not None and not inside:
            checks.append((E15, ekey, uf.value, uf.limit, uf.t_f))
    return checks


def _linked_tn_sources(earthing):
    """``[anchor]``: the LV transformer windings fed from an HV node with an
    earth potential result, in a TN system, whose neutral is on the
    substation earth RE (*Linked*, TN-a of IEC 60364-4-44 442). An HV earth
    fault raises the LV neutral and protective conductors of these."""
    results = []
    for anchor, element, _hv_node, suffix in _hv_fed_windings(earthing):
        if anchor.system not in constants.EARTHING_TN_SYSTEMS:
            continue
        if linked(element, suffix):
            results.append(anchor)
    return results


def _hv_fault_times(earthing):
    """``{HV fault gnode: (t_f, basis)}``: how long (s) each HV earth fault
    that raises LV nodes lasts (the faults of
    ``earthing.transferred_by_fault``), and why (ADR 0064).

    The fault is cleared by the devices upstream of the busbar at the
    fault node, or of the transformer fed from that node
    (:meth:`EarthingModel.fault_duration`)."""
    net = earthing.network
    busbar_at = {gnode: ekeys[0] for gnode, ekeys in net.busbars_by_node().items()}
    fed_from = {hv_node: anchor.ekey for anchor, _element, hv_node, _suffix in _hv_fed_windings(earthing)}
    faults = {fault for values in earthing.transferred_by_fault.values() for fault in values}
    times = {}
    for fault in faults:
        i_ka = earthing.lg_fault_ka.get(fault)
        ekey = busbar_at.get(fault, fed_from.get(fault))
        times[fault] = earthing.fault_duration(ekey, fault, i_ka)
    return times


def _worst_fault(voltages, times, default_time, limit_of, offset=0.0, preferred=None):
    """:class:`Check` of the HV fault with the smallest margin.

    ``voltages`` is ``{fault gnode: V}``, the voltage each fault raises;
    ``times`` is ``{fault gnode: (t_f, basis)}`` and ``default_time`` the
    ``(t_f, basis)`` of a fault not in it; ``offset`` is added to the
    voltage (U0 for the stress voltage). Each fault is
    checked with the time it lasts, since a short fault is allowed a higher
    voltage. Faults that raise nothing are left out. If none raises
    anything, the result is ``offset`` with the time of the ``preferred``
    fault (the source's own HV node), so that the limit shown belongs to
    that fault and not to an unrelated one."""
    worst = None
    for fault, voltage in sorted(voltages.items(), key=lambda item: str(item[0])):
        if voltage <= 1e-6:
            continue
        t_f, basis = times.get(fault, default_time)
        limit = limit_of(t_f)
        if worst is None or voltage + offset - limit > worst.value - worst.limit:
            worst = Check(voltage + offset, limit, t_f, basis)
    if worst is None:
        t_f, basis = times.get(preferred, default_time)
        worst = Check(offset, limit_of(t_f), t_f, basis)
    return worst


def tn_board_checks(earthing):
    """Values of rule E-15 as ``[(ekey, source ekey, Uf, limit, t_f)]``
    (ADR 0045, 0046).

    With the LV neutral on RE (see :func:`_linked_tn_sources`), an HV earth
    fault raises the protective conductors of the TN system. The coupled
    return path model gives the voltage Uf at every LV node, for each HV
    fault: the PEN and the LV electrodes in parallel with RE lower it, and
    it falls along the PEN away from the substation.

    Every TN busbar of the zone outside the substation (see
    :func:`_substation_nodes`) is checked against the permissible touch
    voltage UTp for the time its fault lasts. The transformer gets the
    worst of all TN nodes outside the substation, busbar or not. Busbars
    of other systems (a TT board keeps its enclosures on its own
    electrode) are left out. Equipment inside the substation stands on RE
    and is covered by E-14, so a zone with no TN node outside the
    substation has no E-15 entry."""
    net = earthing.network
    busbar_at = {gnode: ekeys[0] for gnode, ekeys in net.busbars_by_node().items()}
    times = _hv_fault_times(earthing)
    results = []
    hv_node_of = {anchor.ekey: hv_node for anchor, _e, hv_node, _s in _hv_fed_windings(earthing)}
    model = net.earth_model(earthing.default_system).in_service_view(net.in_service_keys())
    for anchor in _linked_tn_sources(earthing):
        if anchor.node not in earthing.node_zone:
            continue
        zone = earthing.zones[earthing.node_zone[anchor.node]]
        substation = _substation_nodes(net, model, anchor)
        worst = None
        for node in sorted(zone['nodes'], key=str):
            if node in substation or earthing.node_system.get(node) not in constants.EARTHING_TN_SYSTEMS:
                continue
            voltages = earthing.transferred_by_fault.get(node)
            if not voltages:
                continue
            check = _worst_fault(voltages, times, _max_time(earthing), standards.permissible_touch_voltage,
                                 preferred=hv_node_of.get(anchor.ekey))[:3]
            if node in busbar_at:
                results.append((busbar_at[node], anchor.ekey, *check))
            if worst is None or check[0] - check[1] > worst[0] - worst[1]:
                worst = check
        if worst is not None:
            results.append((anchor.ekey, anchor.ekey, *worst))
    return results


def _neutral_node(network, graph, zone_nodes, board, source):
    """Node whose return-layer voltage is the neutral voltage of a board,
    or None if the board is not connected to the source.

    The neutral carries no earth fault current where it runs apart from
    the protective conductor, so it keeps the voltage of the point where it
    was last joined to it: the downstream end of the nearest line with a
    PEN on the way to the source (where TN-C-S splits), else the source
    itself (TN-S, joined at the star point)."""
    import networkx as nx  # lazy: keeps networkx off the backend start path
    if graph is None or board not in graph or source not in graph:
        return None
    try:
        path = nx.shortest_path(graph.subgraph(zone_nodes), board, source)
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return None
    for here, upstream in zip(path, path[1:]):
        # Any of the elements in parallel between the two nodes may carry the PEN
        for data in edge_elements(graph, here, upstream):
            element = network.base_elements.get(data.get('key'))
            if element is not None and element.code in constants.LINE_ELEMENT_CODES and element.has_pen():
                return here
    return source


def _neutral_voltages(earthing, net, graph, zone_nodes, board, anchor, element, suffix):
    """``{HV fault gnode: V}``: the voltage of the LV neutral at a board for
    each HV earth fault, from one source winding (ADR 0062, ADR 0058 §3).

    * TN: the neutral is joined to the protective conductor where the PEN
      ends (:func:`_neutral_node`), and has the voltage of that node.
    * TT and IT with the neutral on the substation earth RE (*Linked*): the
      voltage of RE, which is the voltage at the winding's own node.
    * A neutral on an earth of its own (*Separate*) or isolated: 0, the
      neutral taken at remote earth as IEC 60364-4-44 Table 44.A1 does.
      A neutral earth joined to RE by an earth link is not followed."""
    if anchor.system in constants.EARTHING_TN_SYSTEMS:
        node = _neutral_node(net, graph, zone_nodes, board, anchor.node)
        return earthing.transferred_by_fault.get(node, {}) if node is not None else {}
    if linked(element, suffix):
        return earthing.transferred_by_fault.get(anchor.node, {})
    return {}


def substation_sources(earthing):
    """``{gnode: {transformer ekey}}``: the LV nodes inside the substation
    of each transformer winding fed from an HV node with an earth potential
    result (:func:`_substation_nodes`)"""
    net = earthing.network
    model = net.earth_model(earthing.default_system).in_service_view(net.in_service_keys())
    results = {}
    for anchor, _element, _hv_node, _suffix in _hv_fed_windings(earthing):
        for node in _substation_nodes(net, model, anchor):
            results.setdefault(node, set()).add(anchor.ekey)
    return results


def _max_time(earthing):
    """``(t_f, basis)`` of an HV fault with no clearing time worked out"""
    return earthing.max_disc_time, 'No HV earth fault found: maximum disconnection time'


def board_checks(earthing):
    """HV earth fault voltages on the LV busbars and on the LV nodes in the
    substation (ADR 0062, ADR 0064, after ADR 0058).

    Returns ``[(busbar ekey or None, gnode, inside, uf, us)]``, with ``uf``
    the :class:`Check` of Uf against UTp and ``us`` that of the stress
    voltage against Table 44.A2. There is one entry per in-service LV
    busbar in a zone fed by a transformer winding whose HV node has an
    earth potential result, and one per LV node inside the substation
    with no busbar (the busbar ekey is then None). The worst case
    (smallest margin) over the HV faults and the zone's sources is kept.

    For each HV fault f and source winding s:

    * Uf(f) is the voltage of the enclosures at the node (the return layer
      voltage of the coupled return path model, 0 where the fault passes
      no voltage there).
    * The stress voltage is |V_N(f, s) - Uf(f)| + U0 (sqrt(3)*U0 in IT),
      with V_N from :func:`_neutral_voltages`. Inside the substation it is
      U1 (LV equipment in the substation), at least the winding's U1 of
      Table 44.A1 (:func:`stress_checks`); elsewhere U2
      (IEC 60364-4-44 442.2, Table 44.A1).

    ``inside`` is True for a node inside the substation of any of its
    sources (:func:`_substation_nodes`): the winding's LV node, the nodes
    joined to it by switching devices only and the busbars on RE. Its Uf
    is not a touch voltage (the ground there rises with the enclosures;
    E-14 covers it), so the entry still carries the Uf check, but the
    rules check and the results use it only outside. The limits are UTp
    and Table 44.A2 for the time each fault lasts."""
    import math
    net = earthing.network
    graph = net.graph_with_status
    busbar_at = {gnode: ekeys[0] for gnode, ekeys in net.busbars_by_node().items()}
    in_service = net.in_service_keys()
    times = _hv_fault_times(earthing)
    model = net.earth_model(earthing.default_system).in_service_view(in_service)
    # U1 of Table 44.A1 for each winding: the LV equipment of the substation
    # stands on RE even where its protective conductor is earthed apart
    # (TN-b), which the node's own return layer voltage does not show
    table_u1 = {node: check for _ekey, check, _u_2, node in _table_stress(earthing)}
    per_node = {}
    for anchor, element, hv_node, suffix in _hv_fed_windings(earthing):
        if anchor.node not in earthing.node_zone:
            continue
        zone_nodes = earthing.zones[earthing.node_zone[anchor.node]]['nodes']
        substation = _substation_nodes(net, model, anchor)
        for node in sorted(zone_nodes, key=str):
            # Step 1: the busbars of the zone, and the nodes in the substation
            ekey = busbar_at.get(node)
            inside = node in substation
            vn_kv = earthing.node_voltage(node)
            if ekey is not None and ekey not in in_service:
                ekey = None
            if (ekey is None and not inside) or not vn_kv or vn_kv > LV_LIMIT_KV:
                continue
            # Step 2: system voltage and the stress limit's U0 at the node
            u0 = vn_kv*1000/math.sqrt(3)
            it = earthing.node_system.get(node) == 'IT'
            u_system = math.sqrt(3)*u0 if it else u0
            neutral = element.fields.get('neutral_distributed', {}).get('value', False)
            u0_limit = math.sqrt(3)*u0 if it and not neutral else u0
            # Step 3: enclosure and neutral voltages for each HV fault
            enclosure = earthing.transferred_by_fault.get(node, {})
            neutral_v = _neutral_voltages(earthing, net, graph, zone_nodes, node, anchor, element, suffix)
            faults = set(enclosure) | set(neutral_v)
            stress = {f: abs(neutral_v.get(f, 0.0) - enclosure.get(f, 0.0)) for f in faults}
            # Step 4: worst fault of this source for each check
            uf = _worst_fault(enclosure, times, _max_time(earthing), standards.permissible_touch_voltage,
                              preferred=hv_node)
            us = _worst_fault(stress, times, _max_time(earthing),
                              lambda t_f, u=u0_limit: standards.permissible_stress_voltage(t_f, u),
                              offset=u_system, preferred=hv_node)
            # Step 5: inside the substation U1 is at least that of Table 44.A1
            if inside and anchor.node in table_u1:
                u_1 = table_u1[anchor.node]
                if u_1.value - u_1.limit > us.value - us.limit:
                    us = u_1
            # Step 6: keep the worst over the sources of the node
            old = per_node.get(node)
            if old is None:
                per_node[node] = [ekey, inside, uf, us]
                continue
            old[1] = old[1] or inside
            if uf.value - uf.limit > old[2].value - old[2].limit:
                old[2] = uf
            if us.value - us.limit > old[3].value - old[3].limit:
                old[3] = us
    # Busbars first, in key order (the order of the rule messages), then the
    # substation nodes without a busbar
    entries = sorted(per_node.items(), key=lambda item: (item[1][0] is None, item[1][0] or (), str(item[0])))
    return [(ekey, node, inside, uf, us) for node, (ekey, inside, uf, us) in entries]


def hv_earth_checks(earthing):
    """``{gnode: (check, ekey)}`` of the HV nodes with an earth potential
    result (ADR 0062): ``check`` is the :class:`Check` of UE against UE
    permissible.

    UE is the higher of the EPR for a fault at the node and for faults
    elsewhere. UE permissible is UTp for the time the node's own fault
    lasts (IEC 61936-1 10.4, EN 50522 5.4.2; owner 2026-12-21): with no
    touch voltage measures assumed, the touch voltage can reach UE. A higher UE asks for measures
    (for example potential grading) and a check of the touch voltages.
    ``ekey`` is the busbar at the node, else the element holding the
    electrode, else None."""
    net = earthing.network
    busbar_at = {gnode: ekeys[0] for gnode, ekeys in net.busbars_by_node().items()}
    entries = electrode_entries(net)
    results = {}
    for node, result in sorted(earthing.earth_potentials.items(), key=lambda item: str(item[0])):
        vn_kv = earthing.node_voltage(node)
        if vn_kv is None or vn_kv <= LV_LIMIT_KV or result['epr_v'] is None:
            continue
        ekey = busbar_at.get(node) or (entries.get(node) or [None])[0]
        epr = max(result['epr_v'] or 0, result['epr_received_v'] or 0)
        # How long the fault at the node lasts (ADR 0064)
        t_f, basis = earthing.fault_duration(ekey, node, result.get('i_k1_ka'))
        results[node] = (Check(epr, standards.permissible_touch_voltage(t_f), t_f, basis), ekey)
    return results


def _substation_nodes(network, model, anchor):
    """Nodes inside the substation of a source winding (ADR 0047 phase 3):
    the nodes whose exposed parts are on the substation earth RE (the
    winding's body network), and the nodes joined to these or to the
    winding's own node by switching devices only.

    Equipment there stands on RE, so an HV earth fault raises it together
    with the ground around it (E-14 covers it). A board fed by a line is
    inside when its exposed parts are on RE (one network: the user's choice
    that it lies within the substation earth grid, section 6); a board with
    its own electrode, or with none, is outside."""
    element = network.base_elements[anchor.ekey]
    suffix = _winding_suffix(network, anchor)
    substation_earth = element.fields.get('body_network' + suffix, {}).get('value')
    seeds = {anchor.node}
    if substation_earth:
        seeds |= {c.gnode for c in model.connections
                  if c.kind == BODY and c.network == substation_earth and not c.local}
    nodes = set()
    for seed in seeds:
        if seed not in nodes:
            nodes |= _switched_nodes(network, seed)
    return nodes


def _switched_nodes(network, gnode):
    """Nodes joined to ``gnode`` through switching devices only (no line):
    the LV board of the substation, at the potential of RE"""
    graph = network.graph_with_status
    if graph is None or gnode not in graph:
        return {gnode}
    # The edges of the switching devices (two-node elements other than
    # lines and transformers); one of several elements in parallel is enough
    switched = nx.Graph((u, w) for u, w, data in graph.edges(data=True)
                        if data.get('code') not in constants.LINE_ELEMENT_CODES
                        and data.get('code') not in constants.TRAFO_ELEMENT_CODES
                        and len(network.element_nodes(data.get('key'))) == 2)
    switched.add_node(gnode)
    return set(nx.node_connected_component(switched, gnode))


def _hv_fed_windings(earthing):
    """``[(anchor, element, hv_node, suffix)]``: the LV (up to 1 kV)
    transformer windings whose HV node has an earth potential result"""
    net = earthing.network
    potentials = earthing.earth_potentials
    results = []
    for zone in earthing.zones:
        for anchor in zone['anchors']:
            element = net.base_elements[anchor.ekey]
            if element.code not in constants.TRAFO_ELEMENT_CODES:
                continue
            vn_lv = earthing.node_voltage(anchor.node)
            if vn_lv is None or vn_lv > LV_LIMIT_KV:
                continue
            hv_node = net.element_nodes(anchor.ekey)[0]
            if hv_node not in potentials or potentials[hv_node]['epr_v'] is None:
                continue
            results.append((anchor, element, hv_node, _winding_suffix(net, anchor)))
    return results


def stress_checks(earthing, with_node=False):
    """Values of rule E-22 as ``[(ekey, U1, U2, limit, t_f)]`` (ADR 0045),
    from :func:`_table_stress`. With ``with_node`` each entry also ends
    with the winding's LV node."""
    checks = []
    for anchor, u_1, u_2, node in _table_stress(earthing):
        check = (anchor, u_1.value, u_2, u_1.limit, u_1.t_f)
        checks.append(check + (node,) if with_node else check)
    return checks


def _table_stress(earthing):
    """``[(transformer ekey, U1 check, U2, LV node)]``: the stress voltages
    of IEC 60364-4-44 Table 44.A1 for an HV earth fault at the substation
    (442.2), with R*IE the potential of RE (the earth potential rise of the
    HV node, from the coupled return path model):

    * U1, on the LV equipment in the substation (exposed parts on RE):
      R*IE + U0 where the LV neutral is not on RE (*Separate*, "b", or
      isolated), else U0;
    * U2, on the LV equipment of the installation: R*IE + U0 in TT and IT
      with the neutral on RE (*Linked*, "a"; the exposed parts are on
      their own electrodes), else U0.

    In IT, U0 becomes sqrt(3)*U0 (a first fault may be present). The
    limit is U0 + 250 V above 5 s and U0 + 1200 V up to 5 s (Table 44.A2),
    with the line-to-line voltage as U0 where the neutral is not
    distributed. The fault is the one at the transformer's HV node, cleared
    as :meth:`EarthingModel.fault_duration` gives it. :func:`board_checks`
    uses U1 for the nodes in the substation."""
    import math
    net = earthing.network
    busbar_at = {gnode: ekeys[0] for gnode, ekeys in net.busbars_by_node().items()}
    checks = []
    for anchor, element, hv_node, suffix in _hv_fed_windings(earthing):
        # Step 1: potential of RE and how long the fault lasts
        result = earthing.earth_potentials[hv_node]
        epr = max(result['epr_v'] or 0, result['epr_received_v'] or 0)
        t_f, basis = earthing.fault_duration(busbar_at.get(hv_node, anchor.ekey), hv_node, result.get('i_k1_ka'))
        # Step 2: U1 and U2 of Table 44.A1 and the Table 44.A2 limit
        fields = element.fields
        on_re = linked(element, suffix)
        u0 = earthing.node_voltage(anchor.node)*1000/math.sqrt(3)
        it = anchor.system == 'IT'
        u_system = math.sqrt(3)*u0 if it else u0
        u_1 = u_system if on_re else epr + u_system
        u_2 = epr + u_system if on_re and anchor.system in ('TT', 'IT') else u_system
        neutral = fields.get('neutral_distributed', {}).get('value', False)
        u0_limit = math.sqrt(3)*u0 if it and not neutral else u0
        limit = standards.permissible_stress_voltage(t_f, u0_limit)
        checks.append((anchor.ekey, Check(u_1, limit, t_f, basis), u_2, anchor.node))
    return checks


def _operating_current(device, vn_kv, limit):
    """Ia (A): the current that makes the device trip in time. For an RCD
    this is IΔn, else the upper-curve current at the time limit."""
    if is_rcd(device):
        return device.fields['I0']['value'] or None
    model = device_model(device)
    if model is None or limit is None:
        return None
    try:
        # Ia on the device side, referred to the fault's voltage: a device
        # at a higher voltage sees a smaller current (C69)
        return max(model.get_current(limit))/device_scale(device, vn_kv)
    except (TypeError, ValueError):
        return None
