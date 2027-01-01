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
from .layout import LIMIT_IEEE80_50, LIMIT_IS3043, LIMIT_TS4124, fault_time, soil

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


# Permissible current density for a current that flows for long (A/m²): IS 3043:1987 clause 10.3 a) and the note before
# clause 5.4.6.3 of ENA TS 41-24
LONG_DENSITY = 40.0


@dataclass(frozen=True)
class DensityLimit:
    """Highest permissible current density at a surface that gives current to the material around it. Above it the material
    dries out during the fault, and the resistance of the electrode rises."""
    standard: str
    method: str         # of the library
    t_s: float          # fault duration
    note: str = ''

    def at(self, rho):
        """A/m² in a material of ``rho`` Ω·m: the soil, or the backfill"""
        if self.t_s >= constants.NEVER_CLEARED_S:
            return LONG_DENSITY
        return float(library.max_current_density(rho, self.t_s, self.method))


def density(layout, t_s=None):
    """:class:`DensityLimit` for the fault duration of the layout, or for ``t_s``. The only place that decides on it"""
    t = fault_time(layout)[0] if t_s is None else t_s
    ena = layout['values']['limit'] == LIMIT_TS4124
    if t >= constants.NEVER_CLEARED_S:
        standard = 'ENA TS 41-24' if ena else 'IS 3043'
        return DensityLimit(standard, '', t, 'No protection clears this fault. The limit is that of %s for a current that flows '
                            'for long, %g A/m².' % (standard, LONG_DENSITY))
    return DensityLimit('ENA EREC S34', 'S34', t) if ena else DensityLimit('IS 3043', 'IS3043', t)
