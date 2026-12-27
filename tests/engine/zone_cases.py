# SPDX-License-Identifier: GPL-3.0-or-later
"""Small zones for the tests of the zone solver (ADR 0086): the feeder and the
sources of the ADR (*Evidence*, input data of the cases).

Nodes: 0 is the main source (250 kVA), 1 the board at the end of the feeder
(150 m), 2 a second source (1000 kVA) joined to node 0 by 30 m of the same line."""

import math
from dataclasses import replace

from gelectrical.core.equipment import (COUPLED, NO_NEUTRAL, OWN_NEUTRAL, PEN_NEUTRAL, Section, SourceData)
from gelectrical.model.zonesolver import ZoneLoadFlow, ZoneModel, zone_earth

U_N = 415
E = U_N/math.sqrt(3)
ALL = ('L1', 'L2', 'L3', 'N', 'PE')

# Impedances per km: self of the phases and N, self of the PE, between any two
Z_SELF, Z_SELF_PE, Z_BETWEEN = 0.369+0.882j, 0.689+0.882j, 0.049+0.8j

FEEDER_LOADS = ((20+6j)*1e3, (8+3j)*1e3, (2+0.5j)*1e3)
SECOND_LOADS = ((50+20j)*1e3, (100+40j)*1e3, (150+60j)*1e3)


def line(length_km, neutral=OWN_NEUTRAL, **values):
    z, z_pe, m = (value*length_km for value in (Z_SELF, Z_SELF_PE, Z_BETWEEN))
    section = Section(COUPLED, z_cc=z, z_ss=z_pe, z_cs=m, z_pp=m, neutral=neutral, z_nn=z, z_cn=m, z_ns=m)
    return replace(section, **values)


def pen_line(length_km):
    return line(length_km, neutral=PEN_NEUTRAL)


def line_without_neutral(length_km):
    return line(length_km, neutral=NO_NEUTRAL)


def transformer(s_va):
    """Dyn transformer, 4 %, 1.2 % resistive, on a grid of 500 MVA with R/X 0.1"""
    z_base = U_N**2/s_va
    z_t = z_base*complex(0.012, math.sqrt(0.04**2 - 0.012**2))
    x_grid = U_N**2/500e6/math.sqrt(1 + 0.1**2)
    return SourceData(z1=z_t + complex(0.1*x_grid, x_grid), z0=z_t, e_v=E)


def zone(section, electrodes=None, r_source=1, bonds=(), second=False, unbonded=(), conductors=ALL):
    """The feeder ``section`` from the source to the board, with the earth
    resistances ``electrodes`` ``{node: Ohm}``. ``second`` adds the second source"""
    nodes, sections = [0, 1], [(0, 1, section)]
    sources, earths = {0: [transformer(250e3)]}, {0: r_source}
    if second:
        nodes.append(2)
        sections.append((0, 2, line(0.03 if second is True else second)))
        sources[2], earths[2] = [transformer(1000e3)], 2
    return ZoneModel(nodes, sections, zone_earth(nodes, electrodes or {}, earths, unbonded), conductors=conductors,
                     sources=sources, bonds=bonds)


def load_flow(model, loads):
    """State of the zone with ``loads``, None if there is no solution"""
    return ZoneLoadFlow(model, loads).solve(loads)
