#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# context
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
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

"""Rated power of the loads, for the schedules and the summary."""

import math

from ...core import constants
from .formatting import format_number


def _complex(p, q):
    return '%s%sj%s' % (format_number(p, 2), '+' if q >= 0 else '-', format_number(abs(q), 2))


def _rating(p_kw, q_kvar):
    s_kva = math.sqrt(p_kw**2 + q_kvar**2)
    pf = format_number(p_kw/s_kva, 2) + (' lag' if q_kvar > 0 else ' lead') if s_kva else ''
    return {'sn_kva': s_kva, 'cos_phi': pf}


def load_phase(element):
    """The phase of a single phase load: its own, or that of its circuit once the
    analysis has run. None if neither is known, and for other loads"""
    if element.code not in constants.SINGLE_PHASE_CODES:
        return None
    circuit = element.res_fields.get('circuit_phases')
    if circuit and circuit['value'] == constants.PHASES_TWO_WIRE:
        return None  # behind a single-phase transformer a load has no phase
    return element.own_phase() or (circuit['value'] if circuit else None)


def load_values(element):
    """Rated power (kVA), power factor and per-phase powers of a load"""
    scaling = element.fields['scaling']['value']
    if element.code in ('element_load', 'element_async_motor_3ph'):
        pf = element.fields['cos_phi']['value']
        return {'sn_kva': element.fields['sn_kva']['value']*scaling,
                'cos_phi': format_number(pf, 2) + (' lag' if element.fields['mode']['value'] else ' lead')}
    (load,) = element.equipment()
    if element.code in constants.SINGLE_PHASE_CODES:
        # The whole power is on one phase. The columns of the phases stay empty for a
        # load between two phases, or if no phase is set (ADR 0086)
        p_kw, q_kvar = load.p_mw*1000*scaling, load.q_mvar*1000*scaling
        phase = load_phase(element)
        powers = {'s' + name.lower(): _complex(*((p_kw, q_kvar) if name == phase else (0, 0)))
                  for name in 'ABC'} if phase in ('A', 'B', 'C') else {}
        return {**_rating(p_kw, q_kvar), **powers}
    p = [p_mw*1000*scaling for p_mw in load.p_mw]
    q = [q_mvar*1000*scaling for q_mvar in load.q_mvar]
    return {**_rating(sum(p), sum(q)),
            'sa': _complex(p[0], q[0]), 'sb': _complex(p[1], q[1]), 'sc': _complex(p[2], q[2])}
