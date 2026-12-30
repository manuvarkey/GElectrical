#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# protectionresults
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

"""Results of the protection checks (ADR 0059, 0064).

The one place that knows the result codes, captions and tooltips of the
fault currents, selectivity and let-through of the devices and lines, and of
the disconnection times. Nothing is calculated here. The values come from
:class:`faultzones.FaultZones`, :class:`networkselectivity.Selectivity`,
:class:`earthselectivity.EarthSelectivity`,
:class:`disconnection.Disconnection` and :class:`letthrough.LetThrough`.

The inspector lists the results in the order in which they are written, so do
not change the order without a reason.
"""

from ..core import constants
from ..core.fields import get_field_dict

TOOLTIP_IS = 'Largest fault current at which this device opens and the upstream device stays closed.'
TOOLTIP_METHOD = ('How Is was found: from the trip curves, a selectivity table of the maker, the let-through'
                  ' energy (I²t), the cut-off peak, or the short-time withstand (Icw) of the upstream device.')
TOOLTIP_RESULT = ('Selectivity with the upstream device for the largest fault after this device:'
                  ' total when Is is at least that fault current, otherwise partial.')
TOOLTIP_LG_RESULT = ('Selectivity with the upstream device for the earth faults after this device,'
                     ' with the ground and the line protection of both.')
TOOLTIP_LG_OPEN = 'Earth fault currents at which the upstream device may trip together with this device.'
TOOLTIP_I2T_3PH = ('Energy (I²t) the upstream device lets through for the largest three phase fault'
                   ' at the start of the line.')
TOOLTIP_I2T_1PH = ('Energy (I²t) the upstream device lets through for the largest line to ground fault'
                   ' at the start of the line.')
TOOLTIP_I2T_LN = ('Energy (I²t) the upstream device lets through for the largest fault between phase and neutral'
                  ' at the start of the line.')
TOOLTIP_K2S2_PH = 'Energy (k²S²) the phase conductors withstand.'
TOOLTIP_ICW2_PH = 'Energy (Icw² × 1 s) the bus trunking withstands.'
TOOLTIP_K2S2_PE = 'Energy (k²S²) the protective conductor withstands.'
TOOLTIP_LT_NOTE = 'Let-through chart of the upstream device used for a voltage below the system voltage.'
TOOLTIP_IP_CUT = ('Peak current the upstream device lets through for the largest three phase fault'
                  ' at the start of the bus trunking.')
TOOLTIP_IK_MAX = ('Largest fault current at the terminals of this device: three phase, line to earth or phase to'
                  ' neutral, maximum case.')
TOOLTIP_IK_MAX_NEUTRAL = ('Largest fault current at the terminals of this device: phase to neutral or line to earth,'
                          ' maximum case.')
TOOLTIP_IK_MAX_TWO_WIRES = ('Largest fault current at the terminals of this device: between the two poles or from a pole'
                            ' to earth, maximum case.')
TOOLTIP_IK_MAX_TWO = ('Largest fault current at the terminals of this device: line to line or line to earth,'
                      ' maximum case.')
TOOLTIP_IK_MAX_BOTH_SIDES = ('Largest fault current that flows through this device. It is fed from both sides, and the larger of the'
                             ' two currents is shown.')
# Disconnection time of a line or load (ADR 0064): the time that rules P-01
# and P-02 compare with the disconnection time limit
TOOLTIP_DISC_TIME = ('Time the upstream protective device takes to clear the smallest earth fault (L-G) in this '
                     'circuit, compared with the disconnection time limit.')
TOOLTIP_DISC_TIME_FROM = 'Which earth fault current and which protective device give the disconnection time.'
TOOLTIP_IK_MIN = ('Lowest fault current in the circuit this device protects, down to its far ends or the next'
                  ' protection device: line to line, line to earth or phase to neutral, whichever can occur'
                  ' with the earthing and the neutral, minimum case.')
TOOLTIP_IK_MIN_NEUTRAL = ('Lowest fault current in the circuit this device protects, down to its far ends or the next'
                          ' protection device: phase to neutral or line to earth, whichever can occur with the earthing,'
                          ' minimum case.')
TOOLTIP_IK_MIN_TWO_WIRES = ('Lowest fault current in the circuit this device protects, down to its far ends or the next'
                            ' protection device: between the two poles, or from a pole to earth where one pole is'
                            ' earthed, minimum case.')
# {phases of the circuit: (tooltip of Ik max, tooltip of Ik min)}; None: three phases
_NEUTRAL_TOOLTIPS = (TOOLTIP_IK_MAX_NEUTRAL, TOOLTIP_IK_MIN_NEUTRAL)
_TWO_PHASE_TOOLTIPS = (TOOLTIP_IK_MAX_TWO, TOOLTIP_IK_MIN)
IK_TOOLTIPS = {None: (TOOLTIP_IK_MAX, TOOLTIP_IK_MIN),
               constants.PHASES_TWO_WIRE: (TOOLTIP_IK_MAX_TWO_WIRES, TOOLTIP_IK_MIN_TWO_WIRES)}


def _current_range(i_lo, i_hi):
    """A range of currents (A) in words, for example ``0.32 to 3.47 kA``"""
    unit, factor = ('kA', 1000) if i_hi >= 1000 else ('A', 1)
    low, high = ('%.3g' % (value/factor) for value in (i_lo, i_hi))
    return '%s %s' % (low, unit) if low == high else '%s to %s %s' % (low, high, unit)


def write_element_results(network, fault_zones, selectivity, earth_selectivity, disconnection,
                          let_through):
    """Add the fault current, selectivity, disconnection time and let-through
    results to the elements.

    The earthing results must be written first: a disconnection time is shown
    only where the element already has a disconnection time limit."""
    for ekey, element in network.base_elements.items():
        # A circuit with one or two phases (ADR 0086)
        phases = element.res_fields.get('circuit_phases', {}).get('value')
        ik_tooltips = IK_TOOLTIPS.get(phases) or (_TWO_PHASE_TOOLTIPS if '-' in phases else _NEUTRAL_TOOLTIPS)
        # Step 1: fault currents and selectivity of the protection devices
        if element.code in constants.PROTECTION_ELEMENT_CODES:
            if network.topology.is_fed_from_both_sides(ekey):
                ik_tooltips = (TOOLTIP_IK_MAX_BOTH_SIDES, ik_tooltips[1])
            ik_max, ik_min = fault_zones.ik_max(ekey), fault_zones.ik_min(ekey)
            if ik_max is not None:
                element.res_fields['ik_max_ka'] = get_field_dict(
                    'float', 'Ik max', 'kA', ik_max, decimal=2,
                    tooltip=ik_tooltips[0])
            if ik_min is not None:
                element.res_fields['ik_min_ka'] = get_field_dict(
                    'float', 'Ik min', 'kA', ik_min, decimal=2,
                    tooltip=ik_tooltips[1])
            result = selectivity.result(ekey)
            if result is not None:
                method = result.method if not result.note else '%s, %s' % (result.method, result.note)
                element.res_fields['sel_is_ka'] = get_field_dict(
                    'float', 'Is', 'kA', result.is_a/1000, decimal=2, tooltip=TOOLTIP_IS)
                element.res_fields['sel_method'] = get_field_dict(
                    'str', 'Is from', '', method, tooltip=TOOLTIP_METHOD)
                element.res_fields['sel_result'] = get_field_dict(
                    'str', 'Selectivity', '', result.result, tooltip=TOOLTIP_RESULT)
            result = earth_selectivity.result(ekey)
            if result is not None:
                element.res_fields['sel_lg_result'] = get_field_dict(
                    'str', 'Selectivity L-G', '', result.result, tooltip=TOOLTIP_LG_RESULT)
                if result.open_ranges:
                    text = ', '.join(_current_range(*ends) for ends in result.open_ranges)
                    element.res_fields['sel_lg_open'] = get_field_dict(
                        'str', 'Both may trip L-G', '', text, tooltip=TOOLTIP_LG_OPEN)
        # Step 2: disconnection time of the lines and loads
        if element.code in constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES \
                and 'disc_time_limit' in element.res_fields:
            result = disconnection.time(ekey)
            if result is not None:
                t_s, basis = result
                if t_s is not None:
                    element.res_fields['disc_time'] = get_field_dict(
                        'float', 'Disconnection time', 's', t_s, decimal=3, tooltip=TOOLTIP_DISC_TIME)
                element.res_fields['disc_time_from'] = get_field_dict(
                    'str', 'Disconnection time from', '', basis, tooltip=TOOLTIP_DISC_TIME_FROM)
        # Step 3: let-through of the lines
        if element.code in constants.LINE_ELEMENT_CODES:
            values = let_through.values(ekey)
            if values is None:
                continue
            res = element.res_fields
            bus = element.code == 'element_line_bus'
            if values.get('i2t_3ph') is not None and phases is None:
                res['i2t_lt_3ph'] = get_field_dict('float', 'I²t let-through 3ph', 'A²s', values['i2t_3ph'],
                                                   decimal=0, tooltip=TOOLTIP_I2T_3PH)
            if values.get('i2t_1ph') is not None:
                res['i2t_lt_1ph'] = get_field_dict('float', 'I²t let-through L-G', 'A²s', values['i2t_1ph'],
                                                   decimal=0, tooltip=TOOLTIP_I2T_1PH)
            if values.get('i2t_ln') is not None:
                res['i2t_lt_ln'] = get_field_dict('float', 'I²t let-through L-N', 'A²s', values['i2t_ln'],
                                                  decimal=0, tooltip=TOOLTIP_I2T_LN)
            if values.get('k2s2_phase') is not None:
                res['k2s2_ph'] = get_field_dict('float', 'Icw² t' if bus else 'k²S² phase', 'A²s',
                                                values['k2s2_phase'], decimal=0,
                                                tooltip=TOOLTIP_ICW2_PH if bus else TOOLTIP_K2S2_PH)
            if values.get('k2s2_pe') is not None:
                res['k2s2_pe'] = get_field_dict('float', 'k²S² CPE', 'A²s', values['k2s2_pe'],
                                                decimal=0, tooltip=TOOLTIP_K2S2_PE)
            if values.get('ip_cut') is not None:
                res['ip_cut_ka'] = get_field_dict('float', 'Ip cut-off', 'kA', values['ip_cut']/1000,
                                                  decimal=2, tooltip=TOOLTIP_IP_CUT)
            if values.get('note'):
                res['lt_note'] = get_field_dict('str', 'Let-through chart', '', values['note'],
                                                tooltip=TOOLTIP_LT_NOTE)
