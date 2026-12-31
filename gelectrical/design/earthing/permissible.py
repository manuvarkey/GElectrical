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

"""Limits of a layout (ADR 0080 D6 and D7): permissible touch and step voltage,
and permissible current density at the electrodes. They depend on the standard
chosen in the layout, its soil and the fault duration."""

import math

import earthing as library

from ...core import constants, standards
from . import geometry
from .layout import LIMIT_IEEE80_50, LIMIT_IS3043, LIMIT_TS4124, fault_time, is_layered, soil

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


def density(project, layout, t_s=None):
    """``({layer: A/m²} or None, note)``: highest current density at the surface of an electrode in each soil layer
    (``upper`` and ``lower``; only ``upper`` for uniform soil), for the fault duration of the layout, or for ``t_s``.
    Above it the soil dries out during the fault, and the resistance of the electrode rises. ``note`` says why there
    is no limit."""
    t = fault_time(layout)[0] if t_s is None else t_s
    if t >= constants.NEVER_CLEARED_S:
        return None, ('No protection clears this fault, and the formula for the permissible current density is for faults '
                      'of limited duration.')
    method = 'S34' if layout['values']['limit'] == LIMIT_TS4124 else 'IS3043'
    ground = soil(project, layout)
    resistivities = {'upper': ground.rho}
    if is_layered(ground):
        resistivities['lower'] = ground.rho_lower
    return {layer: float(library.max_current_density(rho, t, method)) for layer, rho in resistivities.items()}, ''


def electrode_densities(project, layout, t_s=None):
    """``({electrode uid: A/m²} or None, note)``: the limit of :func:`density` for each electrode. One that lies in both
    soil layers gets the lower of the two limits (decided by the owner, ADR 0102). This is on the safe side."""
    limits, note = density(project, layout, t_s)
    if limits is None:
        return None, note
    ground = soil(project, layout)
    return {item['uid']: min(limits[layer] for layer in geometry.layers(item, ground))
            for item in layout['electrodes']}, note


def density_standard(layout):
    return 'ENA EREC S34' if layout['values']['limit'] == LIMIT_TS4124 else 'IS 3043'
