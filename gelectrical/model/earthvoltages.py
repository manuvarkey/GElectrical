#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# earthvoltages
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

"""Voltages of an earth fault: the earth potential rise, and the voltages that
are passed on to other parts of the network (ADR 0038, 0045, 0080, 0081).

They follow from the *corrections* of the line to earth fault
(:meth:`ReturnPathModel.corrections`), which hold the voltages and currents of
the earth networks for a fault current of 1, and from the fault currents. No
network is solved here."""

import numpy as np

# Return path basis recorded per node
BASIS_MODEL = 'Return path model'
BASIS_NO_RETURN = 'No earth return path'  # ADR 0043 decision 6
BASIS_ISOLATED = 'Isolated neutral'        # no earthed source in the zone
BASIS_UNSOLVED = 'Not solved: no earth fault current'  # model could not be solved (ADR 0066 §3)
BASIS_NO_NEUTRAL_DATA = 'Neutral impedance or return conductor distance D of a line not known: no earth fault current'  # not worked out (ADR 0086)
BASIS_NO_NEUTRAL_FAULT = 'Neutral impedance or return conductor distance D of a line not known: no phase to neutral fault current'  # as above
BASIS_GRID = 'Grid substation earth'       # grid fault place: into the return layer at the grid bus (ADR 0066)


def transferred_voltages(corrections, fault_ka):
    """``{gnode: {fault gnode: V}}``: the return-layer voltage that an earth
    fault in a zone passes on to the nodes of the zones joined to it by a
    shared substation earth (ADR 0045). One value for each fault, so that a
    check can pair each voltage with the time its own fault lasts (ADR 0046).

    ``fault_ka`` maps a gnode to its maximum L-G fault current (kA). The
    voltages are phasors against it, positive where the current goes from
    the earth networks into the soil, as in :func:`network_currents`."""
    results = {}
    for fault, entry in corrections.items():
        i_ka = fault_ka.get(fault)
        if entry.get('transfer') and i_ka and not entry.get('no_return'):
            for node, voltage in entry['transfer'].items():
                results.setdefault(node, {})[fault] = -voltage*i_ka*1000
    return results


def coupled_voltages(couplings, currents):
    """``{earth network uid: {fault gnode: V}}``: the voltage of each earth
    network that is coupled to others through the soil (ADR 0081), U = R*I from
    the ``currents`` of :func:`network_currents`"""
    results = {}
    for coupling in couplings:
        for fault, values in currents.items():
            if any(uid in values for uid in coupling.networks):
                voltages = np.array(coupling.r) @ [values.get(uid, 0j) for uid in coupling.networks]
                for uid, voltage in zip(coupling.networks, voltages.tolist()):
                    results.setdefault(uid, {})[fault] = voltage
    return results


def earth_potentials(corrections, fault_ka):
    """Earth current and earth potential rise (ADR 0038 sections 3 and 5).

    ``corrections`` is the result of :meth:`ReturnPathModel.corrections` and
    ``fault_ka`` maps a gnode to its maximum L-G fault current (kA). Returns
    ``{earthed gnode: {'epr_v', 'i_e_ka', 'epr_received_v'}}``: the EPR and
    earth current for a fault at the node, and the highest EPR the node sees
    from faults at other nodes (None where no other fault was computed)."""
    results = {}
    for fault, entry in corrections.items():
        split = entry.get('split')
        i_ka = fault_ka.get(fault)
        if not split or not i_ka or entry.get('no_return'):
            continue
        for node, voltage in split.items():
            epr = abs(voltage)*i_ka*1000
            result = results.setdefault(node, {'epr_v': None, 'i_e_ka': None, 'epr_received_v': None})
            if node == fault:
                result['epr_v'] = epr
                r_earth = entry['earth'][node]
                # An ideal earth (0 Ohm, a grid's neutral earth) takes all of
                # the fault current at its own node (ADR 0060)
                result['i_e_ka'] = abs(voltage)/r_earth*i_ka if r_earth else i_ka
                # Coupled through the soil the current is not U/R (ADR 0081)
                if r_earth and entry.get('earth_current') is not None:
                    result['i_e_ka'] = abs(entry['earth_current'])*i_ka
            else:
                result['epr_received_v'] = max(result['epr_received_v'] or 0.0, epr)
    return results


def network_currents(corrections, fault_ka):
    """``{fault gnode: {earth network uid: A}}``: the current that each earth
    network leads into the soil for a line-to-earth fault at each node. The
    currents of one fault are phasors against its fault current, positive
    from the network into the soil; currents of different faults must not be
    combined."""
    results = {}
    for fault, entry in corrections.items():
        i_ka = fault_ka.get(fault)
        if entry.get('networks') and i_ka and not entry.get('no_return'):
            results[fault] = {uid: value*i_ka*1000 for uid, value in entry['networks'].items()}
    return results


def highest_epr(result):
    """The highest earth potential rise (V) in an entry of
    :func:`earth_potentials`: for a fault at the node or at another one"""
    return max(result['epr_v'] or 0.0, result['epr_received_v'] or 0.0)
