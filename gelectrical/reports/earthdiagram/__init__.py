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

"""Drawing of the earth network (ADR 0068).

Each node is drawn as two bars: the phases on top, the return conductor (PE)
below, thinner. Each line between two nodes is drawn as two conductors side by
side: the phases from bar to bar on the left, the return conductor from PE bar
to PE bar on the right. So a return conductor that is not connected at one end
shows as a gap, and an open switch as a gap in the phases only. An impedance is
marked on the conductor that has it in the return path model.

Each earth network is drawn once, with its resistance and an earth symbol,
beside the source whose neutral is on it, else below a node. Points next to it
are joined to it by lines. Points further away, and earth links without a clear
way, end in an arrow with the name of the other end, at both ends.

What the parts stand for comes from :func:`.networkgraphs.earth_graph`; this
package only places and draws them. A dot marks a connection; conductors that
cross without a dot are not connected.

* :mod:`.parts`: the parts of a diagram, without any place,
* :mod:`.layout`: :func:`plan` gives each part its place,
* :mod:`.canvas`: conductors and how they cross,
* :mod:`.signs`: the small signs, shared by drawing and legend,
* :mod:`.drawing` and :mod:`.legend`: SVG from a plan."""

from .drawing import svg
from .layout import plan
from .legend import legend
from .parts import (CONNECTED, FLOATING, NONE, OPEN_A, OPEN_B, OPEN_ONE, Branch, Earth, EarthDiagram, Link, Node, Part,
                    Source)
