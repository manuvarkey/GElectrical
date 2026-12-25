#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# generatorfaults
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

"""Generators in the line to earth fault calculation (ADR 0084).

pandapower gives every generator the same fixed zero-sequence impedance
(1000 + j1000 per MVA, about 244 Ohm at 415 V), which is close to an open
circuit, and has no input for the real value. The earth fault current of a
network fed by a generator then comes out as a few ampere.

A grid (``ext_grid``) does have a zero-sequence input. So, for the line to earth
fault only, a generator is replaced by a grid with the same impedances
(``Generator.fault_impedances``). A generator with an isolated neutral carries
no zero-sequence current and stays as it is: it feeds the fault through its
other sequences only."""

import copy

from ..core import constants
from .returnpath.zones import earth_zones

GENERATOR = 'element_generator'
# pandapower divides by X, so an impedance without X gets this small part of its size
MIN_X = 1e-6


def neutral_isolated(element, suffix=''):
    """True for a source winding with an *Isolated* neutral"""
    return element.fields.get('neutral_earthing' + suffix, {}).get('value') == constants.NEUTRAL_ISOLATED


def earthed_source_nodes(network):
    """The nodes fed by at least one source in service with an earthed neutral:
    the nodes joined to it by lines and closed switches"""
    in_service = network.in_service_keys()
    earthed = {node for node, ekey, suffix in network.source_windings()
               if ekey in in_service and not neutral_isolated(network.base_elements[ekey], suffix)}
    return {node for zone in earth_zones(network, set(network.global_nodes))
            if earthed & set(zone.nodes) for node in zone.nodes}


def generators_to_replace(network):
    """Keys of the generators in service that take part with their X0 in the L-G fault.

    An isolated neutral is left open, with one exception: an LV system where
    every neutral is isolated (IT). The current of its first earth fault is 0
    whatever X0 is, but the second fault is worked out from the same run with the
    source taken as solidly earthed (ADR 0039), and that needs X0."""
    elements = network.base_elements
    in_service = network.in_service_keys()
    generators = [(node, ekey) for node, ekey, _suffix in network.source_windings()
                  if elements[ekey].code == GENERATOR and ekey in in_service]
    if not generators:
        return set()
    earthed_nodes = earthed_source_nodes(network)
    return {ekey for node, ekey in generators
            if not neutral_isolated(elements[ekey])
            or (node not in earthed_nodes and elements[ekey].fields['vn_kv']['value'] <= constants.LV_LIMIT_KV)}


def equivalent_grid(element, vn_kv, c_max, c_min):
    """The ``ext_grid`` inputs of a generator at a bus with nominal voltage
    ``vn_kv`` (kV) and the voltage factors ``c_max`` and ``c_min``"""
    z_1, z_0 = element.fault_impedances(vn_kv, c_max)
    x_1 = max(z_1.imag, MIN_X*abs(z_1))
    x_0 = max(z_0.imag, MIN_X*abs(z_1))
    values = {}
    # pandapower works out |Z1| = c*Un^2/Ssc, then splits it by R/X
    for case, c in (('max', c_max), ('min', c_min)):
        values['s_sc_%s_mva' % case] = c*vn_kv**2/abs(z_1)
        values['rx_%s' % case] = z_1.real/x_1
        values['x0x_%s' % case] = x_0/x_1
        values['r0x0_%s' % case] = z_0.real/x_0
    return values


def earth_fault_network(net, generators, voltage_factors):
    """A copy of the pandapower network ``net`` with generators replaced by
    equivalent grids. ``net`` itself is not changed.

    ``generators`` is ``{row of net.gen: element}``, ``voltage_factors`` a
    function ``vn_kv -> (c_max, c_min)``."""
    import pandapower as pp  # lazy: pandapower loads on the first analysis
    if not generators:
        return net
    net = copy.deepcopy(net)
    for row, element in generators.items():
        bus = net.gen.at[row, 'bus']
        vn_kv = net.bus.at[bus, 'vn_kv']
        pp.create_ext_grid(net, bus=bus, name=net.gen.at[row, 'name'],
                           **equivalent_grid(element, vn_kv, *voltage_factors(vn_kv)))
    net.gen = net.gen.drop(index=list(generators))
    return net
