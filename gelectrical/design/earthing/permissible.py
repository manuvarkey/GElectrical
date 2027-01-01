#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2026 Manu Varkey <manuvarkey@gmail.com>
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
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Limits of a layout (ADR 0080 D6 and ADR 0105): permissible touch and step voltage,
and permissible current density at the electrodes. They depend on the standard
chosen in the layout, its soil and the fault duration."""

import math
from dataclasses import dataclass

import earthing as library

from ...core import constants, standards
from .layout import DENSITY_IEEE142, DENSITY_IS3043, DENSITY_S34, LIMIT_IEEE80_50, LIMIT_IS3043, LIMIT_TS4124, fault_time, soil

# Fault durations (s) that the body current formula of IEEE 80 is for
IEEE80_SHORTEST_S, IEEE80_LONGEST_S = 0.03, 3.0


def voltages(project, layout, t_s=None):
    """``{'touch': V or None, 'step': V or None, 'note': text}``: permissible voltages for the fault duration of the
    layout, or for ``t_s``. ``note`` says why a limit is missing.

    * IS 3043 / IEC 61936-1: UTp is the voltage across the body. The maps give
      the voltage without a person, which is higher, so the comparison is on
      the safe side. The standard gives no limit for the step voltage. It does not depend on the soil.
    * IEEE 80 includes the resistance of the feet on the surface layer, and of the soil under it. With two soil layers
      this is the upper one, on which people stand. Its body current formula is from tests of 0.03 s to 3 s:
      a shorter fault gets the limit for 0.03 s, a longer one none.
    * ENA TS 41-24 includes the resistance of the shoes. Its tables do not depend on the soil of the layout.
    """
    values = layout['values']
    limit, t = values['limit'], fault_time(layout)[0] if t_s is None else t_s
    if limit == LIMIT_IS3043:
        return {'touch': standards.permissible_touch_voltage(t), 'step': None,
                'note': '%s has no limit for the step voltage.' % limit}
    if limit == LIMIT_TS4124:
        t = max(t, 0.1)     # the shortest time of the tables
        step = library.step_limit_ts4124(t, 'shoes_soil')
        given = math.isfinite(step)
        return {'touch': float(library.touch_limit_ts4124(t, 'shoes_soil')), 'step': float(step) if given else None,
                'note': '' if given else '%s has no limit for the step voltage at this fault duration.' % limit}
    if t > IEEE80_LONGEST_S:
        return {'touch': None, 'step': None,
                'note': 'IEEE 80 has limits for faults of up to %g s only. Choose another standard, or a protection that '
                        'clears this fault faster.' % IEEE80_LONGEST_S}
    t = max(t, IEEE80_SHORTEST_S)
    rho = soil(project, layout).rho
    # Without a surface layer the feet stand on the soil itself
    surface = (values['surface_rho'], values['surface_thickness']) if values['surface_layer'] else (rho, 0.1)
    touch, step = ((library.e_touch_50, library.e_step_50) if limit == LIMIT_IEEE80_50
                   else (library.e_touch_70, library.e_step_70))
    return {'touch': float(touch(rho, *surface, t)), 'step': float(step(rho, *surface, t)), 'note': ''}


# Permissible current density k/sqrt(rho t) (A/m²) of each standard: ``(k in soil and backfill, k in concrete, lowest
# resistivity of concrete in Ω·m that counts)``.
# IS 3043:2018 clause 15.3 b) and formula C2 of ENA EREC S34 are for soil, and are used for backfill and concrete too.
# IEEE 142-2007: equation (4.2) for soil. For concrete its Table 4-7, which is 2330/sqrt(t) and names no resistivity. That is
# taken as 30 Ω·m, so 12760 = 2330 sqrt(30), and the limit is never above the table (ADR 0105 D7)
DENSITY_K = {DENSITY_IS3043: (7570.0, 7570.0, 0.0),
             DENSITY_S34: (1000*math.sqrt(57.7), 1000*math.sqrt(57.7), 0.0),
             DENSITY_IEEE142: (36300.0, 12760.0, 30.0)}
# For a current that flows for long (A/m²): ENA TS 41-24 Issue 2 (2018), and IS 3043:1987 clause 10.3 a) for normal service
LONG_DENSITY = 40.0
LONG_NOTE = ('No protection clears this fault. The limit is %g A/m², which ENA TS 41-24 gives for a current that flows for long. '
             'IS 3043:1987 gives the same value for normal service. Soil that conducts badly can dry out below it.' % LONG_DENSITY)
IEEE142_NOTE = ('IEEE 142 allows about five times the current density of IS 3043 in soil and only prevents steam at the rods. Within '
                'this limit the soil can still dry out, and the resistance of the electrode can rise.')


@dataclass(frozen=True)
class DensityLimit:
    """Highest permissible current density at a surface that gives current to the material around it"""
    standard: str
    k: tuple            # a row of DENSITY_K
    t_s: float          # fault duration
    note: str = ''

    def at(self, rho, concrete=False):
        """A/m² in a material of ``rho`` Ω·m: the soil, or the backfill"""
        if self.t_s >= constants.NEVER_CLEARED_S:
            return LONG_DENSITY
        k, k_concrete, lowest = self.k
        return k_concrete/math.sqrt(max(rho, lowest)*self.t_s) if concrete else k/math.sqrt(rho*self.t_s)


def density(layout, t_s=None):
    """:class:`DensityLimit` for the fault duration of the layout, or for ``t_s``. The only place that decides on it"""
    t, criterion = fault_time(layout)[0] if t_s is None else t_s, layout['values']['density_limit']
    if t >= constants.NEVER_CLEARED_S:
        return DensityLimit('ENA TS 41-24', DENSITY_K[criterion], t, LONG_NOTE)
    return DensityLimit(criterion, DENSITY_K[criterion], t, IEEE142_NOTE if criterion == DENSITY_IEEE142 else '')
