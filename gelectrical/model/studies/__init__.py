#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# studies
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

"""The studies of an analysis (ADR 0087): one class for each run.

A study takes the network and its settings, and ``run()`` returns plain results
(:mod:`gelectrical.model.studyresults`). This is the only package that uses both
the pandapower engine and the return path model.

It loads pandapower, so import it only when a calculation is run."""

from ..powerengine.diagnostics import run_diagnostics  # noqa: F401
from ..powerengine.shortcircuit import FaultSettings, fault_settings  # noqa: F401
from .choice import choose_load_flow  # noqa: F401
from .faults import EarthFaultStudy, SymmetricalFaultStudy  # noqa: F401
from .loadflow import LoadFlowStudy  # noqa: F401
from .networks import PowerNetworks  # noqa: F401
from .timeseries import TimeSeriesStudy  # noqa: F401
