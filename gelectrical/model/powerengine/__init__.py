#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# powerengine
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

"""The pandapower engine (ADR 0087): the only package that imports pandapower.

* ``network``: :class:`PowerNetwork`, the pandapower network of one kind of
  analysis, with the rows that belong to each node and element.
* ``diagnostics``: what pandapower finds wrong with a network.
* ``loadflow``, ``timeseries``, ``shortcircuit``: the calculations. They take a
  :class:`PowerNetwork` and return plain values by node and element.

It knows neither the return path of earth faults nor what is shown of the results.
Both are put together in :mod:`gelectrical.model.studies`. Import the modules
only when a calculation is run: pandapower takes long to load."""

import warnings

# pandapower itself uses pandas calls that will change; the user can do nothing about it
warnings.simplefilter(action='ignore', category=FutureWarning)
