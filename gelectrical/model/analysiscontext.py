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

"""What one analysis worked out (ADR 0065 P6).

:class:`AnalysisContext` holds the parts of one run, each made from the parts
before it:

1. the earthing model: earthing systems, and the earth potentials of the
   line to earth run,
2. the IT faults,
3. the voltages of HV earth faults,
4. the protection data: fault zones, selectivity and let-through.

The results, the rules check and the report read the same context, so they
cannot differ. It is made by ``ProjectModel.update_results`` and lives as long
as the network it was worked out for.
"""

from . import earthingresults
from .earthing import EarthingModel
from .hvfaultchecks import HvFaultStudy
from .itfaults import ItFaults
from .selectivity import ProtectionData


class AnalysisContext:
    """The parts of one analysis of ``network``.

    ``earthing`` is the :class:`EarthingModel` with the values of the short
    circuit run, or None; the parts made from it are then None too.
    ``powermodel`` is the power model after its runs, or None.
    ``node_results`` (``{gnode: result fields}``) are the node results the
    protection data is worked out from; by default those shown on the node
    elements."""

    def __init__(self, network, earthing=None, powermodel=None, node_results=None):
        self.network = network
        self.powermodel = powermodel
        self.earthing = earthing
        self.it_faults = ItFaults(earthing, powermodel) if earthing is not None else None
        self.hv_faults = HvFaultStudy(earthing) if earthing is not None else None
        if node_results is None:
            self.protection = ProtectionData.from_node_elements(network, earthing, self.it_faults)
        else:
            self.protection = ProtectionData(network, node_results, earthing, self.it_faults)

    @classmethod
    def of_run(cls, network, project_fields, powermodel, node_results=None):
        """The context of the last short circuit run of ``powermodel`` (None:
        no analysis, only the earthing systems are known)"""
        run_results = powermodel.node_results if powermodel is not None else {}

        def node_voltage(gnode):
            field = run_results.get(gnode, {}).get('vn_kv')
            return field['value'] if field else None

        earthing = EarthingModel(network, project_fields, node_voltage)
        earthing.apply_short_circuit(powermodel)
        return cls(network, earthing, powermodel, node_results)

    # Results, in the order ``ProjectModel.update_results`` writes them

    @property
    def _run_results(self):
        return self.powermodel.node_results if self.powermodel is not None else {}

    def write_node_results(self):
        """Earth potential rise and IT second fault, on the node results. To
        be done before the power model copies these to the elements."""
        earthingresults.write_node_results(self._run_results, self.earthing, self.it_faults)

    def write_earthing_results(self):
        """Earthing system, disconnection time limit, IT first fault and HV
        earth fault voltages, on the elements. The fault durations need the
        element voltages, which the power model has written by then."""
        earthingresults.write_element_results(self._run_results, self.earthing, self.it_faults, self.hv_faults)

    def write_protection_results(self):
        """Selectivity, let-through and disconnection times (ADR 0059), on the
        elements. They need the disconnection time limits."""
        self.protection.write_results()
