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
from .selectivity import RESULT_NONE

TOOLTIP_IS = 'Largest fault current at which this device opens and the upstream device stays closed.'
TOOLTIP_METHOD = ('How Is was found: from the trip curves, a selectivity table of the maker, the let-through'
                  ' energy (I²t), the cut-off peak, or the short-time withstand (Icw) of the upstream device.')
TOOLTIP_RESULT = ('Selectivity with the upstream device for the largest fault after this device:'
                  ' total when Is is at least that fault current, otherwise partial.')
TOOLTIP_MISSING = 'Why the selectivity with the upstream device is not known.'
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
        if element.code in constants.PROTECTION_ELEMENT_CODES:
            both_sides = network.topology.is_fed_from_both_sides(ekey)
            _write_fault_currents(element, fault_zones.ik_max(ekey), fault_zones.ik_min(ekey), both_sides)
            _write_selectivity(element, selectivity.result(ekey), earth_selectivity.result(ekey), selectivity.missing(ekey))
        if element.code in constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES \
                and 'disc_time_limit' in element.res_fields:
            _write_disconnection_time(element, disconnection.time(ekey))
        if element.code in constants.LINE_ELEMENT_CODES:
            _write_let_through(element, let_through.values(ekey))


def _phases(element):
    """The phases of a circuit with one or two phases (ADR 0086), None for three"""
    return element.res_fields.get('circuit_phases', {}).get('value')


def _write_fault_currents(element, ik_max, ik_min, both_sides):
    """The fault currents of a protection device"""
    phases = _phases(element)
    tooltip_max, tooltip_min = (IK_TOOLTIPS.get(phases)
                                or (_TWO_PHASE_TOOLTIPS if '-' in phases else _NEUTRAL_TOOLTIPS))
    if both_sides:
        tooltip_max = TOOLTIP_IK_MAX_BOTH_SIDES
    if ik_max is not None:
        element.res_fields['ik_max_ka'] = get_field_dict('float', 'Ik max', 'kA', ik_max, decimal=2, tooltip=tooltip_max)
    if ik_min is not None:
        element.res_fields['ik_min_ka'] = get_field_dict('float', 'Ik min', 'kA', ik_min, decimal=2, tooltip=tooltip_min)


def _write_selectivity(element, result, earth_result, missing):
    """The selectivity of a protection device with the one above it, for all faults and for earth
    faults. ``missing``: what is missing to know it, or None"""
    res = element.res_fields
    if missing is not None and (result is None or result.result != RESULT_NONE):
        # Not selective with one of several devices above is known, whatever the others are
        res['sel_result'] = get_field_dict('str', 'Selectivity', '', None, tooltip=TOOLTIP_RESULT)
        res['sel_missing'] = get_field_dict('str', 'Missing for the selectivity', '', missing,
                                            tooltip=TOOLTIP_MISSING)
    elif result is not None:
        method = result.method if not result.note else '%s, %s' % (result.method, result.note)
        res['sel_is_ka'] = get_field_dict('float', 'Is', 'kA', result.is_a/1000, decimal=2, tooltip=TOOLTIP_IS)
        res['sel_method'] = get_field_dict('str', 'Is from', '', method, tooltip=TOOLTIP_METHOD)
        res['sel_result'] = get_field_dict('str', 'Selectivity', '', result.result, tooltip=TOOLTIP_RESULT)
    if earth_result is not None:
        res['sel_lg_result'] = get_field_dict('str', 'Selectivity L-G', '', earth_result.result, tooltip=TOOLTIP_LG_RESULT)
        if earth_result.open_ranges:
            text = ', '.join(_current_range(*ends) for ends in earth_result.open_ranges)
            res['sel_lg_open'] = get_field_dict('str', 'Both may trip L-G', '', text, tooltip=TOOLTIP_LG_OPEN)


def _write_disconnection_time(element, result):
    """The disconnection time of a line or load"""
    if result is None:
        return
    t_s, basis = result
    if t_s is not None:
        element.res_fields['disc_time'] = get_field_dict('float', 'Disconnection time', 's', t_s, decimal=3,
                                                         tooltip=TOOLTIP_DISC_TIME)
    element.res_fields['disc_time_from'] = get_field_dict('str', 'Disconnection time from', '', basis,
                                                          tooltip=TOOLTIP_DISC_TIME_FROM)


def _write_let_through(element, values):
    """What the device above a line lets through, and what the line withstands"""
    if values is None:
        return
    if element.code == 'element_line_bus':
        withstand = ('Icw² t', TOOLTIP_ICW2_PH)
    else:
        withstand = ('k²S² phase', TOOLTIP_K2S2_PH)
    for name, code, caption, tooltip in (('i2t_3ph', 'i2t_lt_3ph', 'I²t let-through 3ph', TOOLTIP_I2T_3PH),
                                         ('i2t_1ph', 'i2t_lt_1ph', 'I²t let-through L-G', TOOLTIP_I2T_1PH),
                                         ('i2t_ln', 'i2t_lt_ln', 'I²t let-through L-N', TOOLTIP_I2T_LN),
                                         ('k2s2_phase', 'k2s2_ph', *withstand),
                                         ('k2s2_pe', 'k2s2_pe', 'k²S² CPE', TOOLTIP_K2S2_PE)):
        # A circuit with one or two phases has no three phase fault
        if values.get(name) is not None and (name != 'i2t_3ph' or _phases(element) is None):
            element.res_fields[code] = get_field_dict('float', caption, 'A²s', values[name], decimal=0, tooltip=tooltip)
    if values.get('ip_cut') is not None:
        element.res_fields['ip_cut_ka'] = get_field_dict('float', 'Ip cut-off', 'kA', values['ip_cut']/1000, decimal=2,
                                                         tooltip=TOOLTIP_IP_CUT)
    if values.get('note'):
        element.res_fields['lt_note'] = get_field_dict('str', 'Let-through chart', '', values['note'],
                                                       tooltip=TOOLTIP_LT_NOTE)
