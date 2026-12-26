#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# networks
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

"""The pandapower networks of a project"""

from ...core import constants
from ..powerengine.network import PowerNetwork


class PowerNetworks:
    """The three pandapower networks of ``network`` (:class:`NetworkModel`):

    * ``load_flow``: loads and lines in service, at working temperature,
    * ``line_fault``: for the faults between the phases,
    * ``earth_fault``: for the line to earth fault.

    ``which`` is 'all', or 'load_flow' for the first one only; the others are
    then None."""

    def __init__(self, network, f_hz, which='all'):
        faults = which == 'all'
        self.line_fault = PowerNetwork(network, constants.POWER_MODEL_LINEFAULT, f_hz) if faults else None
        self.earth_fault = PowerNetwork(network, constants.POWER_MODEL_GROUNDFAULT, f_hz) if faults else None
        self.load_flow = PowerNetwork(network, constants.POWER_MODEL_POWERFLOW, f_hz)
