#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# resultcategories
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

"""Categories of the analysis results (ADR 0062).

The inspector shows the results of an element under headings, as it shows
the input fields. The category of a result follows from its code alone, so
one table here serves every element type, the node results and the
backend. A permissible value is put in the category of the value it
limits (UTp with Uf, *U1/U2 permissible* with U1 and U2, the
disconnection time limit with the disconnection time), and a fault
duration tF with its limit. Fault currents are under *Short circuit*,
voltages and earth currents of earth faults under *Earth fault and
potentials* (ADR 0064).
"""

LOAD_FLOW = 'Load flow'
SHORT_CIRCUIT = 'Short circuit'
EARTH_FAULT = 'Earth fault and potentials'
PROTECTION = 'Protection and selectivity'
RATINGS = 'Ratings'

# Order of the headings
CATEGORIES = (LOAD_FLOW, SHORT_CIRCUIT, EARTH_FAULT, PROTECTION, RATINGS)

# Codes matched exactly, before the prefixes below
_EXACT = {
    'lg_return_path': SHORT_CIRCUIT,
    'smallest_fault_missing': SHORT_CIRCUIT,
    'ln_fault_path': SHORT_CIRCUIT,
    'lg_hv_factor': EARTH_FAULT,
    'earthing_system': EARTH_FAULT,
    'it_exposed_parts': EARTH_FAULT,
    'ik_max_ka': PROTECTION,
    'ik_min_ka': PROTECTION,
    # Let-through values of the upstream device, shown on the line
    'i2t_lt_3ph': PROTECTION,
    'i2t_lt_1ph': PROTECTION,
    'i2t_lt_ln': PROTECTION,
    'ip_cut_ka': PROTECTION,
    'unbalance_perc': LOAD_FLOW,
    'circuit_phases': LOAD_FLOW,
    'load_flow_note': LOAD_FLOW,
    # Withstand ratings of the conductors, against the let-through values
    'k2s2_ph': RATINGS,
    'k2s2_pe': RATINGS,
}

# Code prefixes, the first match wins
_PREFIXES = (
    # Earth fault and potentials: earth current and potential rise of HV
    # earths, voltages passed on to LV equipment, IT first fault
    ('epr_', EARTH_FAULT), ('i_e_', EARTH_FAULT), ('r_reduction', EARTH_FAULT), ('ue_', EARTH_FAULT),
    ('uf_', EARTH_FAULT), ('u_tp', EARTH_FAULT), ('u1_', EARTH_FAULT), ('u2_', EARTH_FAULT),
    ('u12_', EARTH_FAULT), ('it_', EARTH_FAULT),
    # Short circuit currents and impedances
    ('ikss_', SHORT_CIRCUIT), ('ipss_', SHORT_CIRCUIT), ('ith_', SHORT_CIRCUIT), ('skss_', SHORT_CIRCUIT),
    ('zk', SHORT_CIRCUIT),
    # Protective devices: selectivity and let-through values
    ('sel_', PROTECTION), ('lt_', PROTECTION),
    # Disconnection time of lines and loads, its limit and where each
    # comes from
    ('disc_time', PROTECTION),
    # Power flow
    ('vm_', LOAD_FLOW), ('va_', LOAD_FLOW), ('vn_', LOAD_FLOW), ('delv', LOAD_FLOW), ('i_ka', LOAD_FLOW),
    ('i_n_', LOAD_FLOW), ('i_pe_', LOAD_FLOW), ('u_n_pe_', LOAD_FLOW), ('u_pe_', LOAD_FLOW), ('p_', LOAD_FLOW), ('q_', LOAD_FLOW), ('pf', LOAD_FLOW), ('pl_', LOAD_FLOW),
    ('ql_', LOAD_FLOW), ('loading', LOAD_FLOW), ('tap_', LOAD_FLOW),
)


def result_category(code):
    """Category (heading) of the result ``code``; *Ratings* for a code that
    is in no other category"""
    if code in _EXACT:
        return _EXACT[code]
    for prefix, category in _PREFIXES:
        if code.startswith(prefix):
            return category
    return RATINGS


def ordered_codes(codes):
    """``codes`` sorted by category, keeping their order within each"""
    codes = list(codes)
    position = {code: index for index, code in enumerate(codes)}
    return sorted(codes, key=lambda code: (CATEGORIES.index(result_category(code)), position[code]))
