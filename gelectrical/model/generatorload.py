#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# generatorload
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

"""The load of a generator against its rating, for the rules V-09 and V-10 (ADR 0094).

Both functions take the powers that the generator gives in each hour, or the one power of
a single load flow. They raise :class:`GeneratorNotAsRated`, which says what is wrong with the
largest value."""

from .ruleinfo import GeneratorNotAsRated

DECIMALS = 4  # of the results, in MW. A limit is rounded in the same way, so that 0.8 is not above 0.8


def within_rating(powers, sn_mva, cos_phi):
    """True if S is not above Sn, and P not above Sn x PF"""
    p_limit = round(sn_mva*cos_phi, DECIMALS)
    s_hour, s = _largest([round(abs(power), DECIMALS) for power in powers])
    p_hour, p = _largest([power.real for power in powers])
    found = []
    if s > sn_mva:
        found.append(_at(s_hour, powers) + 'it gives %g MVA, but its rated power Sn is %g MVA' % (s, sn_mva))
    if p > p_limit:
        found.append(_at(p_hour, powers) + 'it gives %g MW, but Sn x PF is %g MW' % (p, p_limit))
    if found:
        raise GeneratorNotAsRated('; '.join(found))
    return True


def gives_power(powers):
    """True if both P and Q flow from the generator into the network"""
    p_hour, p = _largest([-power.real for power in powers])
    q_hour, q = _largest([-power.imag for power in powers])
    found = []
    if p > 0:
        found.append(_at(p_hour, powers) + '%g MW flow back into it' % p)
    if q > 0:
        found.append(_at(q_hour, powers) + 'it takes %g MVAr of reactive power (leading power factor)' % q)
    if found:
        raise GeneratorNotAsRated('; '.join(found))
    return True


def _largest(values):
    """``(hour, value)`` of the largest value"""
    return max(enumerate(values), key=lambda entry: entry[1])


def _at(hour, powers):
    """The hour in words, for a time series"""
    return 'at %d h ' % hour if len(powers) > 1 else ''
