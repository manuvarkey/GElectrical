#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# analysiscontext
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

"""Everything that one analysis calculated about earthing and protection
(ADR 0065 P6).

:class:`AnalysisContext` holds the parts of one run. Each part uses only parts
that are made before it, in this order:

1. the return path model: how the current of an earth fault flows back through
   the protective conductors and the earth. The line to earth run makes it, and
   parts 2 to 4 and the earthing rules use the same one,
2. the earthing model: earthing systems, and the earth potentials of the
   line to earth run,
3. the IT faults,
4. the voltages of HV earth faults,
5. the fault zones: Ik max and Ik min of the protection devices,
6. the let-through of the lines and the selectivity of the devices, also for earth
   faults (uses part 5),
7. the disconnection of the lines and loads, which uses parts 2, 3 and 5,
8. the heating of the line conductors by the smallest short circuits, which uses
   parts 5 and 6,
9. the overload and short circuit protection of the lines, which uses parts 3, 5 and 6.

Parts 5 to 7 and the rules check ask :class:`SupplySides` for the two sides of an element that is
fed from both sides. Each side has an analysis context of its own.

The results, the rules check and the report all read the same context, so they
always show the same values. ``ProjectModel.update_results`` makes a new context
after each analysis. It is dropped when the network is built again.
"""

from . import earthingresults, protectionresults
from .conductorheating import ConductorHeating
from .disconnection import Disconnection
from .earthing import EarthingModel
from .earthselectivity import EarthSelectivity
from .faultzones import FaultZones
from .hvfaultchecks import HvFaultStudy
from .itfaults import ItFaults
from .letthrough import LetThrough
from .lineprotection import LineProtection
from .networkselectivity import Selectivity
from .protectionduty import NodeFaults
from .supplysides import SupplySides


def _shown_node_results(network):
    """The results shown on the node elements, as ``{gnode: result fields}``"""
    node_elements = getattr(network, 'node_elements', None) or {}
    return {gnode: element.res_fields for (_k1, gnode), element in node_elements.items() if element.res_fields}


class AnalysisContext:
    """The parts of one analysis of ``network``.

    ``earthing`` is the :class:`EarthingModel` with the values of the short
    circuit run, or None; the return path model, the IT faults and the HV
    fault voltages are then None too.
    ``results`` are the :class:`StudyResults` of the runs, or None.
    ``node_results`` (``{gnode: result fields}``) are the node results the
    protection parts are worked out from; by default those shown on the node
    elements. ``supply_sides`` is the :class:`SupplySides` of the network; without it every
    element is taken as fed from one side."""

    def __init__(self, network, earthing=None, results=None, node_results=None, supply_sides=None):
        self.network = network
        self.results = results
        # Results of the rules check, sorted by rule (``ruleinfo.RuleResult``);
        # None until it is run on this analysis
        self.rule_results = None
        # The one return path model of the run. The earthing model holds it,
        # because the services also make an earthing model without an analysis
        self.return_path = earthing.return_path if earthing is not None else None
        self.earthing = earthing
        self.it_faults = ItFaults(earthing, results) if earthing is not None else None
        self.hv_faults = HvFaultStudy(earthing) if earthing is not None else None
        if node_results is None:
            node_results = _shown_node_results(network)
        self.supply_sides = supply_sides or SupplySides(network)
        self.fault_zones = FaultZones(network, node_results, earthing, self.supply_sides)
        # The earthing model holds the grid frequency of the project. Only tests
        # make a context without one; they use 50 Hz.
        frequency_hz = earthing.frequency_hz if earthing is not None else 50
        self.let_through = LetThrough(network, node_results, frequency_hz)
        self.selectivity = Selectivity(network, node_results, frequency_hz, self.supply_sides)
        self.earth_selectivity = EarthSelectivity(network, self.fault_zones, self.selectivity)
        self.disconnection = Disconnection(network, self.fault_zones, earthing, self.it_faults, self.supply_sides)
        self.conductor_heating = ConductorHeating(network, self.fault_zones, self.let_through)
        self.line_protection = LineProtection(network, self.fault_zones, self.let_through, self.it_faults)

    @classmethod
    def of_run(cls, network, project_fields, return_path, results=None, node_results=None, analyse=None):
        """Make the context from the runs in ``results``. Without them there was
        no analysis, and only the earthing systems are known. ``return_path``
        is the :class:`ReturnPathModel` of the network. ``analyse`` makes the fault calculation of
        another network, see :class:`SupplySides`."""
        run_results = results.node_results if results is not None else {}

        def node_voltage(gnode):
            return NodeFaults(run_results.get(gnode)).vn_kv

        earthing = EarthingModel(network, project_fields, return_path, node_voltage)
        if results is not None and results.earth_faults is not None:
            earthing.apply_earth_faults(results.earth_faults)
        return cls(network, earthing, results, node_results, SupplySides(network, results, analyse if results is not None else None))

    # Results, in the order ``ProjectModel.update_results`` writes them

    @property
    def _run_results(self):
        return self.results.node_results if self.results is not None else {}

    def write_node_results(self):
        """Write the earth potential rise and the IT second fault to the node
        results. Call this before the node results are copied to the elements."""
        earthingresults.write_node_results(self._run_results, self.earthing, self.it_faults)

    def write_earthing_results(self):
        """Write the earthing system, disconnection time limit, IT first fault
        and HV earth fault voltages to the elements. Call this after the results
        of the runs are copied to the elements, as the fault durations need the voltage
        of each device."""
        earthingresults.write_element_results(self._run_results, self.earthing, self.it_faults, self.hv_faults)

    def write_protection_results(self):
        """Write the fault currents, selectivity, let-through and disconnection
        times to the elements. Call this after :meth:`write_earthing_results`,
        which writes the disconnection time limits."""
        protectionresults.write_element_results(self.network, self.fault_zones, self.selectivity,
                                                self.earth_selectivity, self.disconnection, self.let_through)
