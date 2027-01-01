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

"""Earthing rules E-01 to E-30 of the electrical rules check (ADR 0037 to 0039,
0043, 0045, 0047, 0052, 0053, 0084).

The rules are :class:`ruleinfo.Rule` objects run by ``rulescheck`` (see
:data:`RULES`). The expressions only compare values; the values come from
the functions in this module through :class:`EarthingView`, which the rule
expressions read as ``g`` (for example ``g.system``, ``g.r_a``).

E-07 and E-09 (disconnection times in TN and TT) are the expression rules
*Automatic disconnection time of line/load* in ``rulescheck`` (rules P-01 and P-02, ADR 0061), with the
per-circuit time limit. E-16 (system label against the cable data) is
E-23, worked out from the earth connections (ADR 0047).
"""

import functools
import logging

from ..core import constants
from ..core.equipment import NEUTRAL_SWITCHING_POLES
from ..core.expressions import ExpressionError
from .earthnetworks import electrode_entries, neutral_isolated, neutral_without_network
from .itfaults import NO_EARTH
from .protectionduty import is_rcd
from .ruleinfo import SECOND_FAULT_DEVICE, NO_DEVICE_ABOVE, NO_EARTHING_SYSTEM, NO_HV_FAULT, SELF, WARNING, Each, MissingData, Rule
from .studyresults import without_supply
from .topology import switched_nodes

log = logging.getLogger(__name__)

PEN_MIN_MM2 = {'Copper': 10, 'Aluminium': 16}  # IEC 60364-5-54 543.4.1
ADDITIONAL_PROTECTION_LIMIT_A = 32  # IEC 60364-4-41 411.3.3
ADDITIONAL_PROTECTION_IDN_A = 0.03
SOURCE_CODES = (*constants.SOURCE_ELEMENT_CODES, *constants.TRAFO_ELEMENT_CODES)

# Rule captions, shown in the rules check results
E01 = 'Earthing system override allowed below the upstream system'
E02 = 'Sources of a zone have the same earthing system'
E03 = 'TN-S zone fed by a single source at a time'
E04 = 'TN-C: PEN conductor at least 10 mm² Cu / 16 mm² Al'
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
E19 = 'One earth electrode per node, or per group of nodes joined by switching devices'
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
E30 = ('PEN has no resistance: R0n must be higher than R (about 4 x R for a neutral the same size as the phases).'
       ' The earth fault current shown is too high')

_IEC_41 = 'IEC 60364-4-41 '
_IEC_1 = 'IEC 60364-1 312.2'

# The earthing rules (ADR 0061, ADR 0065 P5). The IDs are those of ADR 0037 to
# 0053; E-07 and E-09 (disconnection times) are rules P-01 and P-02, E-16 is
# E-23. A rule with two captions (a check and its "not verifiable" listing)
# shares one ID. A rule that never fails is written with the check 'False': it
# only lists the elements its condition finds (for example "RA not given").
RULES = (
    # Zone and source rules
    Rule('E-01', E01, _IEC_1, ['element_busbar'], when='g.override_allowed is not None',
         inputs={'allowed': Each(SELF, 'g.override_allowed')},
         check='allowed'),
    Rule('E-02', E02, _IEC_1, SOURCE_CODES, when='g.zone_conflict is not None',
         inputs={'conflict': Each(SELF, 'g.zone_conflict')},
         check='not conflict'),
    Rule('E-03', E03, 'IEC 60364-4-44 444.4.7', SOURCE_CODES, when='g.parallel_sources is not None',
         inputs={'sources': Each(SELF, 'g.parallel_sources')},
         check='sources == 1', level=WARNING),
    Rule('E-12', E12, _IEC_41 + '411.6.3.1', SOURCE_CODES, when='g.it_imd is not None',
         inputs={'imd': Each(SELF, 'g.it_imd')},
         check='imd', level=WARNING),
    Rule('E-27', E27, 'IEC 60364-4-44 444.4.7', (*constants.SWITCH_ELEMENT_CODES, 'element_co_switch'),
         when='g.joins_bonded_sources',
         inputs={'poles': Each(SELF, 'e.f.poles')},
         check='poles in %r' % (NEUTRAL_SWITCHING_POLES,), level=WARNING),
    # TN-C
    Rule('E-04', E04, 'IEC 60364-5-54 543.4.1', constants.LINE_ELEMENT_CODES,
         when="g.system == 'TN-C' and e.f.cpe == 'Neutral' and e.f.conductor_material in %r"
              " and e.f.conductor_cross_section is not None and e.f.neutral_xsec is not None" % (PEN_MIN_MM2,),
         inputs={'line': Each(SELF, {'phase_mm2': 'e.f.conductor_cross_section', 'neutral_part': 'e.f.neutral_xsec',
                                     'pen_min_mm2': '%r[e.f.conductor_material]' % (PEN_MIN_MM2,)})},
         check='line.phase_mm2*line.neutral_part >= line.pen_min_mm2'),
    Rule('E-05', E05, 'IEC 60364-4-46 461.2', constants.SWITCH_ELEMENT_CODES,
         when="g.system == 'TN-C' and e.f.poles is not None",
         inputs={'poles': Each(SELF, 'e.f.poles')},
         check='poles not in %r' % (NEUTRAL_SWITCHING_POLES,)),
    Rule('E-06', E06, _IEC_41 + '411.4.5', ['element_circuitbreaker'], when="g.system == 'TN-C' and g.is_rcd",
         check='False'),
    # TT
    Rule('E-08', E08, _IEC_41 + '411.5.3', ['element_circuitbreaker'],
         when="g.system == 'TT' and g.is_rcd and g.r_a is not None",
         inputs={'rcd': Each(SELF, {'r_a_ohm': 'g.r_a', 'idn_a': 'e.f.I0', 'u_l_v': 'g.u_l'})},
         check='rcd.r_a_ohm*rcd.idn_a <= rcd.u_l_v'),
    Rule('E-08', E08_NV, _IEC_41 + '411.5.3', ['element_circuitbreaker'],
         when="g.system == 'TT' and g.is_rcd and g.r_a is None",
         check='False', level=WARNING),
    Rule('E-10', E10, _IEC_41 + '411.5.2', constants.LOAD_ELEMENT_CODES, when="g.system == 'TT'",
         inputs={'has_rcd': Each(SELF, 'g.has_rcd')},
         check='has_rcd', level=WARNING),
    # Additional protection of socket outlet circuits
    Rule('E-13', E13, _IEC_41 + '411.3.3', constants.LOAD_ELEMENT_CODES,
         when='e.f.supply_type == %r and g.circuit_type == %r and g.i_n is not None and g.i_n <= %r'
              % (constants.SUPPLY_TYPE_SOCKETS, constants.CIRCUIT_TYPE_FINAL_SOCKETS, ADDITIONAL_PROTECTION_LIMIT_A),
         inputs={'has_30ma_rcd': Each(SELF, 'g.has_30ma_rcd')},
         check='has_30ma_rcd', level=WARNING),
    # IT first fault
    Rule('E-11', E11, _IEC_41 + '411.6.2', ('element_busbar', *SOURCE_CODES), when='g.it_u_touch_v is not None',
         inputs={'first_fault': Each(SELF, {'u_touch_v': 'g.it_u_touch_v', 'u_l_v': 'g.u_l'})},
         check='first_fault.u_touch_v <= first_fault.u_l_v'),
    Rule('E-11', E11_NV, _IEC_41 + '411.6.2', ('element_busbar', *SOURCE_CODES),
         when='g.it_checked and g.it_u_touch_v is None',
         check='False', level=WARNING),
    # Earth potential rise: the voltage against its permissible limit. Where a trip curve cannot be
    # worked out, the limit is that of a fault that is never cleared. So a pass counts, but a
    # voltage above it is Not checked (*_time_known). E-15 and E-22 do the same
    Rule('E-14', E14, 'IEC 61936-1 10.4; EN 50522 5.4.2', ('element_busbar', *SOURCE_CODES),
         when='g.ue_check is not None',
         inputs={'ue': Each(SELF, {'value_v': 'g.ue_check[0]', 'limit_v': 'g.ue_check[1]'})},
         check='ue.value_v <= ue.limit_v or not g.ue_time_known', smallest_fault=True),
    Rule('E-15', E15, 'IEC 60364-4-44 442.2', ('element_busbar', *constants.TRAFO_ELEMENT_CODES),
         when='g.uf_check is not None',
         inputs={'uf': Each(SELF, {'value_v': 'g.uf_check[0]', 'limit_v': 'g.uf_check[1]'})},
         check='g.hv_fault_known and (uf.value_v <= uf.limit_v or not g.uf_time_known)', smallest_fault=True),
    # Stress voltages on the LV busbars (ADR 0062): U1 inside the substation,
    # U2 elsewhere, against the permissible limit
    Rule('E-22', E22, 'IEC 60364-4-44 442.2, Table 44.A2', ('element_busbar', *constants.TRAFO_ELEMENT_CODES),
         when='g.stress_check is not None',
         inputs={'stress': Each(SELF, {'value_v': 'g.stress_check[0]', 'limit_v': 'g.stress_check[1]'})},
         check='g.hv_fault_known and (stress.value_v <= stress.limit_v or not g.stress_time_known)', smallest_fault=True),
    # IT second fault. E-17: every upstream device trips at the fault current
    # within the time limit (as the disconnection rules). E-18: RA x Ia within UL.
    # The trip current Ia is read at the device. It is converted to the current at
    # the fault: by the voltage ratio (to_second_fault), and by the part of the
    # fault current that the device sees through a transformer.
    # An earth fault release or RCD counts only where the device cannot have both faults
    # below it (C169).
    Rule('E-17', E17, _IEC_41 + '411.6.4', constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES,
         when="g.second_fault == 'interconnected'",
         inputs={'device': Each(SECOND_FAULT_DEVICE, {'curve': 'd.second_fault_model', 'to_fault': 'd.to_second_fault',
                                                      'share': 'd.second_fault_share'}),
                 'circuit': Each(SELF, {'fault_a': 'g.second_fault_i_a', 'limit_s': 'e.r.disc_time_limit'})},
         check='max(device.curve.get_current(circuit.limit_s))*device.to_fault/device.share < circuit.fault_a',
         fault_currents=True, smallest_fault=True),
    # E-18 is checked for each device above: RA x Ia within UL for the largest
    # Ia is the same as for every Ia.
    Rule('E-18', E18, _IEC_41 + '411.6.4', constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES,
         when="g.second_fault == 'no earth' or g.second_fault == 'groups' and g.second_fault_r_a is not None",
         inputs={'second_fault': Each(SELF, {'r_a_ohm': 'g.second_fault_r_a', 'u_l_v': 'g.u_l'}),
                 'device': Each(SECOND_FAULT_DEVICE, {'ia_a': 'd.second_fault_operating_a'})},
         check='second_fault.r_a_ohm*device.ia_a <= second_fault.u_l_v'),
    Rule('E-18', E18_NV, _IEC_41 + '411.6.4', constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES,
         when="g.second_fault == 'no earth' or g.second_fault == 'groups' and g.second_fault_r_a is None",
         check='False', level=WARNING),
    # Earthing inputs (ADR 0043). E-19 (a warning, ADR 0066): an element with an
    # electrode entry shares its node, and the nodes joined to it by switching
    # devices, with no electrode on another earth network. E-20: the neutral
    # earthing of each source winding suits its system. E-21: a PEN line ends in
    # TN-C or TN-C-S.
    Rule('E-19', E19, None, ('element_busbar', *SOURCE_CODES), when='g.electrode_entries is not None',
         inputs={'networks': Each(SELF, 'g.electrode_entries')},
         check='networks <= 1', level=WARNING),
    Rule('E-20', E20, _IEC_1, SOURCE_CODES, when='g.neutral_matches_system is not None',
         inputs={'matches': Each(SELF, 'g.neutral_matches_system')},
         check='matches'),
    Rule('E-21', E21, 'IEC 60364-5-54 543.4', constants.LINE_ELEMENT_CODES, when='g.has_pen',
         inputs={'feeds_tn_c': Each(SELF, 'g.pen_feeds_tn_c')},
         check='feeds_tn_c', level=WARNING),
    # E-23: the declared system against the system the earth connections give
    # (ADR 0047 section 4). The declared system still sets the disconnection
    # times; these warnings only list the busbars where the two differ.
    Rule('E-23', E23_TN, _IEC_1, ['element_busbar'], when="g.worked_out_mismatch == 'TN'",
         check='False', level=WARNING),
    Rule('E-23', E23_TT, _IEC_1, ['element_busbar'], when="g.worked_out_mismatch == 'TT'",
         check='False', level=WARNING),
    # E-24: a supply grid drawn at a transformer's HV terminal, or joined to it
    # without earth coupling, puts the utility neutral earth inside the
    # substation (C20). The transformers are listed; the analysis is unchanged.
    Rule('E-24', E24, None, ['element_transformer', 'element_transformer3w'], when='g.grid_inside_substation',
         check='False', level=WARNING),
    # E-25: a line with circuits in parallel and an earth path, without the
    # spacing between the circuits (backlog C30). The lines are listed; their
    # coupling through the earth is left out.
    Rule('E-25', E25, None, constants.LINE_ELEMENT_CODES, when='g.circuit_spacing_missing',
         check='False', level=WARNING),
    # E-26: a TT board fed from a TN board through a line (backlog C22). A
    # fault in the board before its own RCD returns through RA and the earth,
    # too little current for an overcurrent device, so the line needs an RCD at
    # its source end unless that part is class II (IEC 60364-4-41 411.5; not in
    # the data, so a warning). A board whose line joins it to the TN protective
    # conductor is not TT at all: E-23 lists it instead.
    Rule('E-26', E26, _IEC_41 + '411.5', ['element_busbar'], when='g.tn_fed_tt_board is not None',
         inputs={'rcd_at_source': Each(SELF, 'g.tn_fed_tt_board')},
         check='rcd_at_source', level=WARNING),
    # E-28: a node whose return conductors reach no electrode and no source has
    # no earth return path: its L-G current is 0 (ADR 0043 decision 6). Only the
    # busbar at such a node is listed (owner, 2026-12-21): the lines and loads
    # touching it would repeat the same node many times.
    Rule('E-28', NO_RETURN, _IEC_41 + '411.3.1.1', ['element_busbar'], when='g.no_earth_return',
         check='False', level=WARNING),
    # E-29: earth network inputs (ADR 0047): an earthed source neutral on no network
    Rule('E-29', NO_NETWORK, None, SOURCE_CODES, when='g.neutral_without_network',
         check='False', level=WARNING),
    # E-30: a generic line with a PEN whose R0n is not above R. The PEN then
    # counts as a conductor without resistance, which gives too high a fault
    # current. The lines are listed; the analysis is unchanged (ADR 0067 D6).
    Rule('E-30', E30, None, ['element_line'], when='g.pen_without_resistance',
         check='False', level=WARNING),
)
earthing_rules = {rule.caption: rule for rule in RULES}


# Values read by the rule expressions

class RuleData:
    """Values of the earthing rules for one rules check run.

    Network wide values (zones, earth potential checks) are worked out once
    on first use and shared by all elements."""

    def __init__(self, context):
        self.network = context.network
        self.earthing = context.earthing
        self.it_faults = context.it_faults
        self.hv_faults = context.hv_faults  # the study that the results show
        self.disconnection = context.disconnection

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
        the same time}`` (the largest group if it is in several).

        A source with an isolated neutral has no N-PE bond of its own, so it
        does not add to the number (ADR 0084)."""
        bonded = {ekey for _node, ekey, suffix in self.source_windings
                  if not neutral_isolated(self.network.base_elements[ekey], suffix)}
        results = dict()
        for ekeys in parallel_source_groups(self.network, self.earthing):
            count = max(len(bonded & set(ekeys)), 1)
            for ekey in ekeys:
                results[ekey] = max(results.get(ekey, 0), count)
        return results

    @functools.cached_property
    def bonded_source_ties(self):
        """Keys of the devices that rule E-27 checks (:func:`bonded_source_ties`)"""
        return bonded_source_ties(self.network, self.earthing)

    @functools.cached_property
    def source_nodes(self):
        return {node for node, _ekey, _suffix in self.source_windings}

    @functools.cached_property
    def worked_out(self):
        """``{gnode: 'TN' | 'TT'}`` from the earth connections (E-23)"""
        return self.earthing.return_path.worked_out_systems()

    @functools.cached_property
    def grids_inside(self):
        """``{transformer ekey: [grid ekey]}`` (E-24)"""
        return self.earthing.return_path.grids_inside_substations()

    @functools.cached_property
    def source_windings(self):
        return self.network.source_windings()

    @functools.cached_property
    def earthed_in_parallel(self):
        """The nodes fed by at least one source with an earthed neutral (E-20)"""
        return self.earthing.return_path.earthed_source_nodes()

    @functools.cached_property
    def electrode_entries(self):
        """``{gnode: [ekey, ...]}``: the elements with an electrode entry at
        each node, one item per entry (E-19)"""
        return electrode_entries(self.earthing.return_path.earth_model)

    @functools.cached_property
    def electrode_networks(self):
        """``{gnode: {network uid}}``: the earth networks with a resistance
        (not ideal) that elements in service connect at each node (E-19)"""
        model = self.earthing.return_path.earth_model
        results = dict()
        for c in model.connections:
            if model.resistance(c.network):
                results.setdefault(c.gnode, set()).add(c.network)
        return results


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


def _rcd_above(data, ekey, max_idn_a=None):
    """True if there is an RCD above the element (E-10), with a rated residual current up to
    ``max_idn_a`` (E-13)"""
    rcds = data.earthing.upstream_rcds(ekey).values()
    if any(max_idn_a is None or (rcd.fields['I0']['value'] or 1e9) <= max_idn_a for rcd in rcds):
        return True
    if without_supply(_element(data, ekey)):
        # Which devices are above follows from the supply, and there is none
        raise MissingData(NO_DEVICE_ABOVE)
    return False


def _override_allowed(data, ekey, view):
    override = data.earthing.overrides.get(ekey)
    return override_allowed(override['system'], override['parent']) if override else None


def _r_a(data, ekey, view):
    """Earth resistance RA of the exposed parts at the element (None if
    they reach no earth)"""
    return data.earthing.node_ra.get(data.earthing.element_node(ekey))


def _it_u_touch_v(data, ekey, view):
    result = data.it_faults.first.get(ekey)
    return result['u_touch_v'] if result and result['id_a'] is not None else None


def _second_fault(data, ekey, view):
    """Second fault values of an IT line or load, over all its check nodes:
    'interconnected' only if every node is, 'groups', or 'no earth' if a node has
    neither a protective conductor to the source nor an electrode; the
    smallest fault current and the largest RA (None for 'no earth')"""
    nodes = data.it_faults.second_elements.get(ekey)
    if not nodes:
        return None
    faults = [data.it_faults.second[node] for node in nodes]
    view.cache['second_fault_vn_kv'] = data.it_faults.second_vn_kv(ekey)
    if any(f['i_ka'] is None for f in faults):
        return 'no earth'
    currents = [min(f['i_ka'], f['i_sym_min_ka'] or f['i_ka'])*1000 for f in faults]
    r_as = [f['r_a'] for f in faults]
    view.cache['second_fault_i_a'] = min(currents)
    view.cache['second_fault_r_a'] = None if None in r_as else max(r_as)
    return 'interconnected' if all(f['interconnected'] for f in faults) else 'groups'


def _second_fault_r_a(data, ekey, view):
    """RA for the second fault (E-18)"""
    if view.get('second_fault') == 'no earth':
        raise MissingData(NO_EARTH)
    return view.cache.get('second_fault_r_a')


def _second_fault_value(name):
    def value(data, ekey, view):
        view.get('second_fault')
        return view.cache.get(name)
    return value


def _hv_fault_known(data, ekey, view):
    """True if the voltages of E-15 and E-22 are known. A part without a supply has them only if
    an HV earth fault with a supply can bring one. Without such a fault, 0 V is not a result."""
    if without_supply(_element(data, ekey)) and not data.hv_faults.fault_with_supply(ekey):
        raise MissingData(NO_HV_FAULT)
    return True


def _voltage_limit(check):
    return None if check is None else (check.value, check.limit)


def _time_known(check):
    """True if it is known how long the fault of a check lasts, else MissingData"""
    if check.t_f >= constants.UNKNOWN_DURATION_S:
        raise MissingData('fault duration (%s)' % check.basis)
    return True


def _neutral_without_network(data, ekey):
    """:func:`earthnetworks.neutral_without_network` of an element"""
    networks = getattr(data.network.project, 'earth_networks', None) or {}
    return neutral_without_network(_element(data, ekey), networks)


def _electrode_entries(data, ekey, view):
    """E-19: number of earth networks with electrodes at the node of a
    busbar or source winding that has an electrode entry itself, and at the
    nodes joined to it by switching devices (no impedance between them). The
    largest over a transformer's windings; None without an entry.

    Entries on one network count once: they are one body of earth. Two
    networks at points joined without impedance are a warning, not a fault:
    the model puts them in parallel at once, which may not be what was
    meant (ADR 0066 decision 7). Electrodes joined through an impedance are
    modelled by earth links."""
    own = [node for node, ekeys in data.electrode_entries.items() if ekey in ekeys]
    if not own:
        return None
    networks = data.electrode_networks
    counts = []
    for node in own:
        joined = set()
        for gnode in switched_nodes(data.network, node):
            joined |= networks.get(gnode, set())
        counts.append(len(joined))
    return max(counts)


def _neutral_matches_system(data, ekey, view):
    """E-20: True if the neutral earthing of every winding of a source suits
    the earthing system of its zone; None for a source without a system.
    IT needs *Isolated* or *Impedance*; TN and TT an earthed neutral
    (*Solid* or *Impedance*).

    Sources that run in parallel need only one earthed neutral between them, as
    generators with a neutral contactor each (ADR 0084). An isolated neutral is
    then right as long as another source in service is earthed."""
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
            results.append(neutral != constants.NEUTRAL_ISOLATED or node in data.earthed_in_parallel)
    return all(results) if results else None


def _grid_inside_substation(data, ekey, view):
    """E-24: True for a transformer whose HV terminal (above LV) reaches a
    supply grid's earthed neutral without earth coupling"""
    if ekey not in data.grids_inside:
        return False
    nodes = data.network.element_nodes(ekey)
    voltage = data.earthing.node_voltage(nodes[0])
    return voltage is not None and voltage > constants.LV_LIMIT_KV


def _circuit_spacing_missing(data, ekey, view):
    """E-25: True for an in-service line with circuits in parallel and an
    earth path, whose spacing between circuits is not given"""
    element = _element(data, ekey)
    return bool(data.network.element_in_service(ekey) and element.circuit_spacing_missing())


def _worked_out_mismatch(data, ekey, view):
    """E-23: for a busbar at an LV node, the system the earth connections
    give ('TN' or 'TT') where it differs from the declared TN or TT system;
    else None. IT is left out (E-20 checks its neutral earthing)."""
    node = data.earthing.element_node(ekey)
    declared = data.earthing.node_system.get(node)
    voltage = data.earthing.node_voltage(node)
    if declared is None or declared == 'IT' or voltage is None or voltage > constants.LV_LIMIT_KV:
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
    lines = data.network.topology.nearest_above(ekey, constants.LINE_ELEMENT_CODES)
    if not lines:
        return None
    # Step 3: an RCD between each line and the source covers the line and
    # the board up to its own RCD
    return all(data.earthing.upstream_rcds(line) for line in lines)


def _pen_feeds_tn_c(data, ekey, view):
    """E-21: for a line with a PEN conductor (IEC LT cable with CPE
    *Neutral*, OH line with CPE *Neutral (PEN)*), True if the system at
    both of its ends is TN-C or TN-C-S"""
    nodes = data.network.element_nodes(ekey)
    systems = [data.earthing.node_system.get(node) for node in nodes]
    if None in systems and without_supply(_element(data, ekey)):
        # The system follows from the source, and there is none
        raise MissingData(NO_EARTHING_SYSTEM)
    return all(system in ('TN-C', 'TN-C-S') for system in systems)


def _pen_without_resistance(data, ekey, view):
    """E-30: True for an in-service generic line with a PEN whose R0n leaves
    no resistance for the PEN (R0n = R + 3*R_PEN). The other lines work out
    R0n from the conductors, so only the generic line can have it wrong."""
    element = _element(data, ekey)
    if not (data.network.element_in_service(ekey) and element.has_pen()):
        return False
    return element.fields['r0n_ohm_per_km']['value'] <= element.fields['r_ohm_per_km']['value']


VIEW_VALUES = {
    'system': lambda d, k, v: d.earthing.element_system(k),
    'is_rcd': lambda d, k, v: is_rcd(_element(d, k)),
    'r_a': _r_a,
    'u_l': lambda d, k, v: d.earthing.settings['touch_voltage_limit'],
    'has_rcd': lambda d, k, v: _rcd_above(d, k),
    'has_30ma_rcd': lambda d, k, v: _rcd_above(d, k, ADDITIONAL_PROTECTION_IDN_A),
    'circuit_type': lambda d, k, v: d.earthing.circuit_class(k)[0],
    'i_n': lambda d, k, v: d.earthing.circuit_class(k)[1],
    'override_allowed': _override_allowed,
    'zone_conflict': lambda d, k, v: d.zone_conflict.get(k),
    'it_imd': lambda d, k, v: d.it_imd.get(k),
    'parallel_sources': lambda d, k, v: d.parallel_sources.get(k),
    'joins_bonded_sources': lambda d, k, v: k in d.bonded_source_ties,
    'it_checked': lambda d, k, v: k in d.it_faults.first,
    'it_u_touch_v': _it_u_touch_v,
    # HV earth faults: (voltage, permissible limit), None if the element has no check
    'ue_check': lambda d, k, v: _voltage_limit(d.hv_faults.ue_by_element.get(k)),
    'ue_time_known': lambda d, k, v: _time_known(d.hv_faults.ue_by_element[k]),
    'uf_time_known': lambda d, k, v: _time_known(d.hv_faults.uf_by_element[k]),
    'stress_time_known': lambda d, k, v: _time_known(d.hv_faults.stress_by_element[k]),
    'hv_fault_known': _hv_fault_known,
    'uf_check': lambda d, k, v: _voltage_limit(d.hv_faults.uf_by_element.get(k)),
    'stress_check': lambda d, k, v: _voltage_limit(d.hv_faults.stress_by_element.get(k)),
    'second_fault': _second_fault,
    # True where the devices are not meant to disconnect an earth fault, so that the
    # rules P-01 and P-02 do not apply
    'no_fault_to_disconnect': lambda d, k, v: not d.disconnection.applies(k),
    'second_fault_i_a': _second_fault_value('second_fault_i_a'),
    'second_fault_vn_kv': _second_fault_value('second_fault_vn_kv'),
    'second_fault_r_a': _second_fault_r_a,
    'electrode_entries': _electrode_entries,
    'neutral_matches_system': _neutral_matches_system,
    'has_pen': lambda d, k, v: _element(d, k).has_pen(),
    'pen_feeds_tn_c': _pen_feeds_tn_c,
    'pen_without_resistance': _pen_without_resistance,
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
    graph = network.topology.zone_graph(in_service=True,
                                        cut_codes=constants.TRAFO_ELEMENT_CODES + ('element_co_switch',))
    if graph is None:
        return []
    groups = dict()
    for zone in earthing.zones:
        if zone['system'] != 'TN-S' or zone['conflict']:
            continue
        for anchor in zone['anchors']:
            if not network.element_in_service(anchor.ekey) or anchor.node not in graph:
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
