#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# loadvoltage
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

"""The voltage at a load against the limits of the project settings, for the rule V-11 (backlog C149).

The voltage comes from the plain values of the load flow, in % of the nominal voltage of the
node. In a time series each hour counts."""

from ..core import constants
from .circuitphases import letters
from .ruleinfo import VoltageOutsideLimits
from .studyresults import TimeSeriesResult

DECIMALS = 2  # in %. The results show the voltage in pu with 4 decimals, so the message shows the same value


def voltages(load_flow, network, ekey):
    """The voltages (%) that the load ``ekey`` is connected to: a tuple for each hour, or one for a
    single load flow"""
    values = load_flow.nodes[network.element_nodes(ekey)[0]]
    # A balanced run has one voltage for all phases, and so has a circuit behind a single-phase transformer
    names = ['vm_pu'] if 'vm_pu' in values else ['vm_%s_pu' % phases for phases in _phases(network, ekey)]
    if isinstance(load_flow, TimeSeriesResult):
        hours = zip(*(values[name] for name in names))
    else:
        hours = [[values[name] for name in names]]
    return [tuple(round(vm_pu*100, DECIMALS) for vm_pu in hour) for hour in hours]


def _phases(network, ekey):
    """The voltages of a load in an unbalanced run: ``'a'`` is from phase A to neutral, ``'ab'`` from A to
    B. A circuit with one or two phases has one voltage, as for the voltage drop. On a three phase circuit
    those of the phases that the load uses count."""
    circuits, element = network.circuit_phases, network.base_elements[ekey]
    phases = circuits.of_circuit(ekey)
    if phases == constants.PHASES_ABC and circuits.is_single_phase(ekey):
        phases = circuits.of_element(ekey) or phases  # None: the phase is open, for a load out of service
    if phases != constants.PHASES_ABC:
        return [letters(phases)]
    delta = any(getattr(data, 'connection', None) == 'delta' for data in element.equipment())
    return ['ab', 'bc', 'ca'] if delta else ['a', 'b', 'c']


def within_limits(hours, lowest, highest):
    """True if no voltage of ``hours`` (:func:`voltages`) is below ``lowest`` or above ``highest`` (%)"""
    low, high = [min(hour) for hour in hours], [max(hour) for hour in hours]
    found = []
    if min(low) < lowest:
        found.append(_message(low, min(low), 'below', lowest))
    if max(high) > highest:
        found.append(_message(high, max(high), 'above', highest))
    if found:
        raise VoltageOutsideLimits('; '.join(found))
    return True


def _message(hours, value, side, limit):
    """``hours``: the values of each hour, where ``value`` is the worst of them"""
    when = 'at %d h ' % hours.index(value) if len(hours) > 1 else ''
    return '%s%g %% of the nominal voltage, %s the limit of %g %%' % (when, value, side, limit)
