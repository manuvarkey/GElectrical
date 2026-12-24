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

"""Earth-fault return path and earth electrodes (ADR 0038; IT second
fault, ADR 0039).

The current of a line-to-earth fault flows back to its sources through the
metallic return conductors of the lines (PE, PEN, armour, external CPE) and
through the earth between the earth electrodes. pandapower only knows one
fault loop per line, so this module works out how much the electrodes and
the earth change that loop, and hands the change back as a correction of
the zero-sequence impedance.

How it works, for each zone (nodes joined by lines and switches, ending at
transformers; LV and MV alike):

1. Build a network with two layers, a phase layer and a return layer. All
   voltages are measured against remote earth.
2. Each line or switch becomes a :class:`Section`:

   - COUPLED: a line with a metallic return and conductor data. It joins
     both layers through its 2x2 impedance matrix [[Z_cc, Z_cs],
     [Z_cs, Z_ss]] (Carson earth terms).
   - PHASE: a line with a metallic return but no conductor data. It is its
     fault loop Z_m in the phase layer, with the return ends joined.
   - EARTH: a line without a metallic return. It is its loop with earth
     return Z_cc; the current comes back through the earth.
   - ZERO: a closed switching device. It joins both layers of its two ends.
   - BOND: an open switching device (or the unselected way of a
     changeover). Its phases are open but the protective conductor runs
     through, so it joins the return layers of its ends only (ADR 0048).

3. Earth networks (ADR 0047, :mod:`earthnetworks`) connect the layers to
   earth. Each network is a node with a shunt 1/R to remote earth (0: an
   ideal earth), joined without impedance to the return layer at the nodes
   whose exposed parts are on it (busbar electrodes RA, the substation earth
   RE at both sides of a transformer) and to the phase side of the source
   nodes whose neutral is on it. A source whose neutral and exposed parts
   share a network is bonded: phase and return are joined there. A source
   with an isolated neutral is not joined, so a zone fed only by such
   sources has no earth-fault current (the first fault of an IT system). A
   part of the return layer with no network and no bonded source has *no
   earth return path*: a fault there drives no earth-fault current. The
   solver still ties such a part to earth at one node, only so that the
   equations can be solved; a single tie carries no current for faults
   elsewhere.
   Networks close to each other also act on each other through the soil
   (ADR 0081): for them the inverse of their resistance matrix stands in
   place of the shunts 1/R. A fault current from one to the other meets
   R1 + R2 - 2*R12, and a current into one raises the other.
4. For a fault at node F, inject a unit current between the phase and return
   nodes of F. The voltage between them is the loop impedance seen from F.
5. Do the same on the simple network pandapower uses (every line as its
   fault loop Z_m, no electrodes). The difference of the two is the
   correction of the fault loop; the zero-sequence correction is three
   times that.

One matrix solve per zone handles all its fault nodes, so meshed networks
and parallel sources need nothing special.

Zones that share an earth network, have networks coupled through the soil, or
are joined by an open switching device, are solved together: the zone being solved gets the return layers
of the others attached (:class:`ZoneEarth`). A zone without supply beyond
an open device is attached this way: it carries earth current only.
A transformer's substation earth RE serves both of its sides this way: the
LV PEN and electrodes are in parallel with RE for an HV fault, and the
voltage they receive is the fault voltage of rule E-15 (ADR 0045).

The modules of the package, each using only the ones above it:

* ``sections``: one line or switching device, and the Carson formulas.
* ``solver``: the equations of one zone.
* ``zones``: the zones of a network and the earth networks they share.
* ``model``: the questions answered for a network.
"""

from ..earthnetworks import BODY, NEUTRAL, build_earth_model  # noqa: F401
from .model import (BASIS_GRID, BASIS_ISOLATED, BASIS_MODEL, BASIS_NO_RETURN, BASIS_UNSOLVED,  # noqa: F401
                    WORKED_TN, WORKED_TT, ReturnPathModel, _solidly_earthed, earth_potentials,
                    highest_epr, metallic_groups, network_currents, network_rises, transferred_phasors,
                    transferred_voltages)
from .sections import (BOND, BOND_SECTION, COUPLED, EARTH, PHASE, ZERO, ZERO_SECTION, Section,  # noqa: F401
                       earth_coupling_per_km, earth_resistance_per_km, earth_return_depth, line_section,
                       parallel_mutual_per_km, reactance_per_km, section_from_loop, section_from_split,
                       with_parallel_mutual)
from .solver import ZoneEarth, ZoneModel, ZoneSolution, node_earths, zone_earth  # noqa: F401
from .zones import Zone, ZoneSet, analysis_earth_model, earth_zones, zone_groups  # noqa: F401
