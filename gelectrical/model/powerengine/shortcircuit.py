#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# shortcircuit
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

"""Short circuit currents with pandapower (IEC 60909-0)"""

import copy
import math
from dataclasses import replace
from typing import NamedTuple

import pandapower as pp
import pandapower.shortcircuit as sc

# pandapower divides by X, so an impedance without X gets this small part of its size
MIN_X = 1e-6


class FaultSettings(NamedTuple):
    """Settings of a short circuit run: voltage tolerance of the LV network
    (6 or 10 %) and the impedance of the fault itself"""
    lv_tol_percent: int = 6
    r_fault_ohm: float = 0.0
    x_fault_ohm: float = 0.0


class BusFault(NamedTuple):
    """The fault at one node. Currents in kA; ``ip_ka`` is None if it was not
    asked for, ``z0`` for a fault without earth contact. Impedances in Ohm."""
    ikss_ka: float
    ip_ka: float
    z1: complex
    z0: complex


def voltage_factors(vn_kv, lv_tol_percent):
    """Return (c_max, c_min) of IEC 60909-0:2016 Table 1 for a bus.

    Same values and voltage limit as pandapower ``build_bus._add_c_to_ppc``
    (ADR 0033), so the line-to-ground recalculation and the pandapower
    three-phase calculation use the same factors."""
    if vn_kv < 1.:
        if lv_tol_percent == 10:
            return 1.1, 0.9
        elif lv_tol_percent == 6:
            return 1.05, 0.95
        raise ValueError('Voltage tolerance in the low voltage grid has to be either 6% or 10% according to IEC 60909')
    return 1.1, 1.0


def run_short_circuit(power_network, fault, case, settings, peak=False, net=None):
    """``{gnode: BusFault}`` of a fault at every node.

    ``fault`` is '3ph', '2ph' or '1ph' (line to earth), ``case`` is 'max' or
    'min'. ``peak`` also gives the peak current. ``net``: calculate this
    changed copy of the network (:func:`with_equivalent_grids`)."""
    net = power_network.net if net is None else net
    sc.calc_sc(net, fault=fault, case=case, lv_tol_percent=settings.lv_tol_percent, check_connectivity=True,
               r_fault_ohm=settings.r_fault_ohm, x_fault_ohm=settings.x_fault_ohm, ip=peak)
    if net is not power_network.net:
        # The result tables stay with the network, also when a copy of it was run
        for table in [name for name in net.keys() if name.startswith('res_') and name.endswith('_sc')]:
            power_network.net[table] = net[table]
    res = net.res_bus_sc.to_dict()
    earth = 'rk0_ohm' in res
    return {power_network.nodes[bus]: BusFault(
                ikss_ka, res['ip_ka'][bus] if peak else None, complex(res['rk_ohm'][bus], res['xk_ohm'][bus]),
                complex(res['rk0_ohm'][bus], res['xk0_ohm'][bus]) if earth else None)
            for bus, ikss_ka in res['ikss_ka'].items()}


def generator_impedances(generator, vn_kv, c_max):
    """``(Z1, Z0)`` (Ohm) of a :class:`GeneratorData` for a line to earth fault
    (IEC 60909-0 6.6.1), in a network with nominal voltage ``vn_kv`` and voltage
    factor ``c_max``.

    Both are corrected with K_G, as pandapower does for Z1 in the three
    phase fault. The neutral impedance counts three times, without K_G."""
    value = {name: getattr(generator, name) or 0
             for name in ('vn_kv', 'sn_mva', 'cos_phi', 'xdss_pu', 'rdss_ohm', 'x0_pu', 'r0_ohm')}
    z_base = value['vn_kv']**2/value['sn_mva']
    sin_phi = math.sqrt(max(1 - value['cos_phi']**2, 0))
    k_g = vn_kv/value['vn_kv']*c_max/(1 + value['xdss_pu']*sin_phi)
    z_1 = k_g*complex(value['rdss_ohm'], value['xdss_pu']*z_base)
    z_0 = k_g*complex(value['r0_ohm'], value['x0_pu']*z_base) + 3*generator.z_neutral_ohm
    return z_1, z_0


def equivalent_grid(generator, vn_kv, c_max, c_min):
    """The ``ext_grid`` inputs of a :class:`GeneratorData` at a bus with nominal voltage
    ``vn_kv`` (kV) and the voltage factors ``c_max`` and ``c_min``"""
    z_1, z_0 = generator_impedances(generator, vn_kv, c_max)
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


def with_equivalent_grids(power_network, ekeys, lv_tol_percent, neutral_impedances=True):
    """A copy of the pandapower network in which the generators ``ekeys`` are
    grids with the same impedances, for the line to earth fault (ADR 0084).

    pandapower gives every generator the same fixed zero-sequence impedance
    (1000 + j1000 per MVA, about 244 Ohm at 415 V), which is close to an open
    circuit, and has no input for the real value. A grid (``ext_grid``) has one.
    ``neutral_impedances`` False leaves out those between neutral point and earth."""
    net = power_network.net
    generators = [row for (table, row), ekey in power_network.ekeys.items() if table == 'gen' and ekey in ekeys]
    if not generators:
        return net
    net = copy.deepcopy(net)
    for row in generators:
        bus = net.gen.at[row, 'bus']
        vn_kv = net.bus.at[bus, 'vn_kv']
        generator = power_network.equipment['gen', row]
        if not neutral_impedances:
            generator = replace(generator, z_neutral_ohm=0j)
        pp.create_ext_grid(net, bus=bus, name=net.gen.at[row, 'name'],
                           **equivalent_grid(generator, vn_kv, *voltage_factors(vn_kv, lv_tol_percent)))
    net.gen = net.gen.drop(index=generators)
    return net
