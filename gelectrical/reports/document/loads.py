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

from .formatting import format_number


def _complex(p, q):
    return '%s%sj%s' % (format_number(p, 2), '+' if q >= 0 else '-', format_number(abs(q), 2))


def load_values(element):
    """Rated power (kVA), power factor and per-phase powers of a load"""
    scaling = element.fields['scaling']['value']
    if element.code in ('element_load', 'element_async_motor_3ph'):
        pf = element.fields['cos_phi']['value']
        return {'sn_kva': element.fields['sn_kva']['value']*scaling,
                'cos_phi': format_number(pf, 2) + (' lag' if element.fields['mode']['value'] else ' lead')}
    fields = element.get_power_model('')[0][2]
    p = [fields[code]*1000*scaling for code in ('p_a_mw', 'p_b_mw', 'p_c_mw')]
    q = [fields[code]*1000*scaling for code in ('q_a_mvar', 'q_b_mvar', 'q_c_mvar')]
    p_kw, q_kvar = sum(p), sum(q)
    s_kva = math.sqrt(p_kw**2 + q_kvar**2)
    pf = format_number(p_kw/s_kva, 2) + (' lag' if q_kvar > 0 else ' lead') if s_kva else ''
    return {'sn_kva': s_kva, 'cos_phi': pf,
            'sa': _complex(p[0], q[0]), 'sb': _complex(p[1], q[1]), 'sc': _complex(p[2], q[2])}
