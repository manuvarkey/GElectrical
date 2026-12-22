#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2014-2026 Manu Varkey <manuvarkey@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Lines and switching devices as sections of the return path (ADR 0038).

A section is one line or switching device between two nodes. This module holds
the kinds of section and the formulas that work out the impedances of a line
with the earth as a conductor (Carson, IEC 60909-3). It knows nothing about the
network around a section."""

import math
from dataclasses import dataclass

from ...core import constants

# Section kinds (the package docstring explains them)
COUPLED = 'coupled'   # metallic return with conductor data
PHASE = 'phase'       # metallic return without data: loop Z_m, return ends joined
EARTH = 'earth'       # no metallic return: loop with earth return
ZERO = 'zero'         # closed switching device: both layers joined
BOND = 'bond'         # open switching device: return layers joined, phases open


# Carson earth terms (IEC 60909-3), per km

def earth_resistance_per_km(f_hz):
    """Earth return resistance R_e = omega*mu_0/8, Ohm/km"""
    return math.pi**2*f_hz*1e-4


def earth_return_depth(rho_ohm_m, f_hz):
    """Equivalent earth return depth delta = 658.5*sqrt(rho/f), m"""
    return 658.5*math.sqrt(rho_ohm_m/f_hz)


def reactance_per_km(f_hz, depth_m, distance_m):
    """omega*mu_0/(2*pi)*ln(delta/d), Ohm/km"""
    return 4*math.pi*f_hz*1e-4*math.log(depth_m/distance_m)


@dataclass
class Section:
    """One line or switching device on the return path. Impedances are in
    Ohm for the whole section, parallel circuits included."""
    kind: str = ZERO
    z_cc: complex = 0j
    z_ss: complex = 0j
    z_cs: complex = 0j

    @property
    def metallic(self):
        """True if the section has a metallic return"""
        return self.kind != EARTH

    @property
    def z_loop(self):
        """Fault loop impedance that pandapower uses for the section"""
        if self.kind == COUPLED:
            return self.z_cc - 2*self.z_cs + self.z_ss
        return self.z_cc


ZERO_SECTION = Section(ZERO)
BOND_SECTION = Section(BOND)


def section_from_loop(z_m_per_km, r_ph_per_km, s_ph_mm2, d_cs_mm, length_km, parallel, f_hz, rho_ohm_m):
    """COUPLED section of a line from its metallic fault loop.

    ``z_m_per_km`` is the loop pandapower uses (phase + return). Z_cc and Z_cs
    follow from the phase resistance and the phase to return distance, and
    Z_ss is chosen so that Z_cc - 2*Z_cs + Z_ss = Z_m. That way the model
    gives pandapower's loop back when there are no electrodes. Parallel
    circuits divide the impedances; the line adds the coupling between
    them through the earth (:func:`with_parallel_mutual`)."""
    r_e = earth_resistance_per_km(f_hz)
    depth = earth_return_depth(rho_ohm_m, f_hz)
    r_c = max(math.sqrt(max(s_ph_mm2, 0)/math.pi), 0.5)/1000
    d_cs = max(d_cs_mm, 0.5)/1000
    z_cc = complex(r_ph_per_km + r_e, reactance_per_km(f_hz, depth, 0.7788*r_c))
    z_cs = complex(r_e, reactance_per_km(f_hz, depth, d_cs))
    z_ss = z_m_per_km - z_cc + 2*z_cs
    scale = length_km/max(parallel, 1)
    return Section(COUPLED, z_cc*scale, z_ss*scale, z_cs*scale)


def earth_coupling_per_km(f_hz, rho_ohm_m, d_mm):
    """Mutual impedance per km between a conductor and a return conductor at
    distance ``d_mm``, both with earth return: Re + j*omega*mu_0/(2*pi)*ln(De/d)"""
    depth = earth_return_depth(rho_ohm_m, f_hz)
    return complex(earth_resistance_per_km(f_hz), reactance_per_km(f_hz, depth, max(d_mm, 0.5)/1000))


def parallel_mutual_per_km(f_hz, rho_ohm_m, parallel, spacing_m):
    """Earth coupling Z_m (Ohm/km) between the circuits of a line with
    ``parallel`` circuits side by side in a row, ``spacing_m`` apart
    (backlog C30). 0 for one circuit or when the spacing is not given.

    The circuits share one earth path, so each is coupled to the others
    through the earth: Z_m = Re + j*omega*mu_0/(2*pi)*ln(De/d) (Carson,
    IEC 60909-3), with d the geometric mean distance between the circuits
    (s for two, 1.26*s for three in a row). Within the distance between
    circuits the phase and the return conductor of a circuit are at about
    the same place, so one Z_m serves all four mutual terms."""
    if parallel <= 1 or spacing_m <= 0:
        return 0j
    gaps = [j - i for i in range(parallel) for j in range(i + 1, parallel)]
    gmd = spacing_m*math.exp(sum(math.log(g) for g in gaps)/len(gaps))
    return earth_coupling_per_km(f_hz, rho_ohm_m, gmd*1000)


def with_parallel_mutual(section, z_mutual, parallel):
    """``section`` (n circuits together) with the coupling between the
    circuits added: (n-1)/n * Z_m to Z_cc, Z_cs and Z_ss, ``z_mutual`` the
    Z_m of the whole length (Ohm). The metallic loop
    Z_cc - 2*Z_cs + Z_ss does not change; only the shared earth path does."""
    if not z_mutual or parallel <= 1 or section.kind != COUPLED:
        return section
    z = z_mutual*(parallel - 1)/parallel
    return Section(COUPLED, section.z_cc + z, section.z_ss + z, section.z_cs + z)


def section_from_split(z_ph_per_km, z_pe_per_km, d_mm, length_km, f_hz, rho_ohm_m):
    """COUPLED section of a line whose data give the phase and the return
    conductor impedances separately (bus trunking, ADR 0047 section 2d).

    ``z_ph_per_km`` and ``z_pe_per_km`` are the published phase and PE
    impedances: each is a conductor's own impedance less its coupling with
    the other. Adding the earth coupling Z_cs to both keeps the metallic loop
    Z_cc - 2*Z_cs + Z_ss = z_ph + z_pe, the published loop."""
    z_cs = earth_coupling_per_km(f_hz, rho_ohm_m, d_mm)
    return Section(COUPLED, (z_cs + z_ph_per_km)*length_km, (z_cs + z_pe_per_km)*length_km, z_cs*length_km)


def line_section(element, f_hz, rho_ohm_m, case):
    """Return path section of a two-node element in its closed position:
    lines describe their own, everything else (switching devices) joins
    both layers"""
    if element.code in constants.LINE_ELEMENT_CODES and hasattr(element, 'return_path_section'):
        return element.return_path_section(f_hz, rho_ohm_m, case)
    return ZERO_SECTION
