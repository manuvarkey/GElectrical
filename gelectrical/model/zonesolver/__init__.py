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

"""Zone solver: earth-fault return path and earth electrodes (ADR 0038; IT second
fault, ADR 0039), with all conductors of a zone (ADR 0086).

The current of a line-to-earth fault flows back to its sources through the
metallic return conductors of the lines (PE, PEN, armour, external CPE) and
through the earth between the earth electrodes. pandapower only knows one
fault loop per line, so this module works out how much the electrodes and
the earth change that loop, and hands the change back as a correction of
the zero-sequence impedance.

A zone is the nodes joined by lines and switches, ending at transformers; LV and
MV alike. Its conductors are L1, L2, L3, N and PE, and all voltages are measured
against remote earth. How it works, for each zone:

1. Each line or switch becomes a :class:`Section`, the impedance matrix of its
   conductors with the Carson earth terms:

   - COUPLED: a line with a metallic return and conductor data. Its phases, N
     and PE are coupled with each other.
   - PHASE: a line with a metallic return but no conductor data. It is its
     fault loop Z_m in the phases, with the PE ends joined.
   - EARTH: a line without a metallic return. It is its loop with earth
     return Z_cc; the current comes back through the earth.
   - ZERO: a closed switching device. It joins all conductors of its two ends.
   - BOND: an open switching device (or the unselected way of a
     changeover). Its phases are open but the protective conductor runs
     through (ADR 0048), and the neutral too unless its poles switch it
     (ADR 0053).

   The neutral of a line is a conductor of its own, or the PE where it is a PEN
   (N and PE are then joined at both ends), or there is none.

2. A source is a voltage behind its Z1 and Z0, with its star point on the N of its
   node. An ideal source has no impedance: its phases are joined to the star point.

3. Earth networks (ADR 0047, :mod:`earthnetworks`) connect the conductors to
   earth. Each network is a point with a shunt 1/R to remote earth (0: an
   ideal earth), joined without impedance to the PE at the nodes
   whose exposed parts are on it (busbar electrodes RA, the substation earth
   RE at both sides of a transformer) and to the star point of the sources
   whose neutral is on it. A source whose neutral and exposed parts
   share a network is bonded: N and PE are joined there. A source
   with an isolated neutral is not joined, so a zone fed only by such
   sources has no earth-fault current (the first fault of an IT system). A
   part of the PE with no network and no bonded source has *no
   earth return path*: a fault there drives no earth-fault current. The
   solver still ties such a part to earth at one node, only so that the
   equations can be solved; a single tie carries no current for faults
   elsewhere.
   Networks close to each other also act on each other through the soil
   (ADR 0081): for them the inverse of their resistance matrix stands in
   place of the shunts 1/R. A fault current from one to the other meets
   R1 + R2 - 2*R12, and a current into one raises the other.
4. For a fault at node F, inject a unit current between the two faulted conductors
   of F. The voltage between them is the loop impedance seen from F.
5. For the line to earth fault, do the same on the simple network pandapower uses:
   one network for each of Z1 and Z0, with every line as its own Z1 and Z0 and no
   electrodes; the loop is (2*Z1 + Z0)/3. The difference of the two is the
   correction of the fault loop; the zero-sequence correction is three times that.

One matrix solve per zone handles all its fault nodes, so meshed networks
and parallel sources need nothing special.

**What the results of a project use** (ADR 0086 stage 3). All conductors take part
in a fault, so the neutral is a second way back where it joins two N-PE bonds.

* Sources: with one source node the source impedance is the same in both
  networks of step 5 and drops out, so an ideal source is exact. A zone with
  two or more source nodes, or with an impedance in a neutral point, gets the
  matrix of all that feeds it (:class:`SourceNetwork`).
* A neutral whose impedance is not known gives no value where the result
  depends on it (:meth:`ZoneSet.uncertain_nodes`).
* A zone above 1 kV has no neutral conductor (:class:`ZoneSet`).

**Load flow** (ADR 0086 stage 4, unbalanced only). :class:`LoadFlowZones` adds N and PE to
the result of pandapower in the zones up to 1 kV. Zones that the one return path of
pandapower does not cover are solved with all conductors, in turns with pandapower
(``studies/unbalanced.py``).

Zones that share an earth network, have networks coupled through the soil, or
are joined by an open switching device, are solved together: the zone being
solved gets the PE and N of the others attached (:class:`ZoneEarth`). A zone without supply beyond
an open device is attached this way: it carries earth current only.
A transformer's substation earth RE serves both of its sides this way: the
LV PEN and electrodes are in parallel with RE for an HV fault, and the
voltage they receive is the fault voltage of rule E-15 (ADR 0045).

The modules of the package, each using only the ones above it:

* ``solver``: the equations of one zone.
* ``loadflow``: the load flow of a zone, and which zones need it.
* ``zones``: the zones of a network and the earth networks they share.
* ``model``: the questions answered for a network.
"""

from ..earthnetworks import BODY, NEUTRAL, build_earth_model  # noqa: F401
from .model import (WORKED_TN, WORKED_TT, ReturnPathModel, _solidly_earthed, metallic_groups)  # noqa: F401
from ...core.equipment import Load  # noqa: F401
from .loadflow import LoadFlowZones, ZoneLoadFlow  # noqa: F401
from .solver import (ZoneEarth, ZoneFaults, ZoneModel, ZoneSolution, ZoneState,  # noqa: F401
                     node_earths, zone_earth)
from .zones import Zone, ZoneSet, analysis_earth_model, earth_zones, line_section, zone_groups  # noqa: F401
