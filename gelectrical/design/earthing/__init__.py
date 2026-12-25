#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2026 Manu Varkey <manuvarkey@gmail.com>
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
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Earthing design (ADR 0080): layouts of earth electrodes, their earth
resistances and the touch and step voltages.

* :mod:`.layout`: the stored data and its checks
* :mod:`.geometry`: lines and areas of electrodes and outlines, for drawing
* :mod:`.solver`: the calculation, with the ``earthing`` library
* :mod:`.permissible`: permissible voltages and current density
* :mod:`.voltagemaps`: potential, touch and step voltage on the ground
* :mod:`.results`: results of the earth networks and electrodes
* :mod:`.contours`: colour bands and contour lines of the voltages
* :mod:`.styles`: hatching and symbols of the outlines
"""
