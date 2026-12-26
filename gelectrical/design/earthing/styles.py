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

"""How the outlines of a layout are drawn (ADR 0080, ADR 0089): faint
hatching and a muted symbol of each kind, the same on the plan, in the 3D view
and in the report."""

# Directions of the hatching (degrees, anticlockwise from the horizontal)
HATCHES = {'building': (45,), 'equipment': (45, 135), 'fence': (), 'area': (135,)}

# Symbols as SVG paths (lines without filling, 24 x 24 units, y downwards)
SYMBOLS = {
    'building': 'M4 21V7l8-4 8 4v14Z M10 21v-5h4v5 M8 10h2 M14 10h2 M8 13h2 M14 13h2',
    'equipment': 'M4 3h16v18H4Z M13 6.5 9 12.5h3L11 17.5l4-6h-3Z',
    'fence': 'M2.5 9.5h19 M2.5 15.5h19 M5 20V6l1.5-2L8 6v14 M10.5 20V6L12 4l1.5 2v14 M16 20V6l1.5-2L19 6v14',
    'area': 'M4 8V4h4 M11 4h2 M16 4h4v4 M20 11v2 M20 16v4h-4 M13 20h-2 M8 20H4v-4 M4 13v-2 M8.5 12l2.5 2.5 4.5-5',
}
