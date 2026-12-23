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

"""Legend of the earth diagram."""

from ..svgparts import ABSENT, OTHER_COLOUR, level_colours
from . import signs
from .parts import FLOATING, NONE, OPEN_A, OPEN_B, OPEN_ONE, Branch, Earth, Link, Source
from .signs import LINK, NEUTRAL, PE_WIDTH, RETURN, SOIL, VOLTAGE_COLOURS

# Conductors of the legend, in a box of 34 x 26 px
_DOWN = '<path class="%s" d="M17 0V26" stroke="%s" fill="none"/>'
_ACROSS = '<path d="M2 13H32" stroke="%s" stroke-width="%s" fill="none"/>'


def legend(plan):
    """``[(heading, [(SVG of 34 x 26 px, caption)])]`` of the signs that the
    drawing uses"""
    diagram = plan.diagram
    branches = list(diagram.of(Branch).values())
    return [(heading, entries) for heading, entries in (
        ('Nodes and phases', _nodes(diagram, branches)), ('Return conductors', _return_conductors(branches)),
        ('Neutrals and earths', _earthing(diagram)), ('Switching devices', _devices(branches)),
        ('Connections', _connections(plan))) if entries]


def _nodes(diagram, branches):
    entries = [('<path d="M2 8H32" stroke="%s" stroke-width="5"/><path d="M2 19H32" stroke="%s" stroke-width="2.6"/>'
                % (VOLTAGE_COLOURS[0], RETURN), 'Node: phases above, return conductor (PE) below')]
    colours = level_colours(diagram.voltages, VOLTAGE_COLOURS)
    entries += [(_ACROSS % (colours[level], 1.2), 'Phases, %s' % text) for level, text in diagram.voltages.items()]
    if any(item.phase_z and not item.device for item in branches):
        entries.append((_DOWN % ('phase', OTHER_COLOUR) + signs.box(17, 13, OTHER_COLOUR),
                        'Impedance of the phase conductor, or of the whole fault loop if the return side has none'))
    return entries


def _return_conductors(branches):
    lines, states = [item for item in branches if not item.device], {item.state for item in branches}
    entries = []
    if any(item.return_z and not item.pen for item in lines):
        entries.append((_DOWN % ('ret', RETURN) + signs.box(17, 13, RETURN), 'PE, armour or screens with impedance'))
    if any(item.pen for item in lines):
        entries.append((_DOWN % ('ret pen', RETURN) + signs.box(17, 13, RETURN), 'PEN conductor with impedance'))
    if states & {OPEN_A, OPEN_B, OPEN_ONE, FLOATING}:
        entries.append(('<path class="ret" d="M17 0V13" stroke="%s"/>' % RETURN + signs.gap(17, 18), 'Not connected at this end'))
    if NONE in states:
        entries.append((_DOWN % ('absent', ABSENT) + '<circle cx="17" cy="13" r="6" fill="#fff" stroke="%s" stroke-width="1.6"/>'
                        '<path d="M13 17 21 9" stroke="%s" stroke-width="1.6"/>' % (ABSENT, ABSENT), 'No protective conductor'))
    return entries


def _earthing(diagram):
    networks = [uid for item in diagram.of(Source).values() for uid, _z in item.neutrals]
    earths = list(diagram.of(Earth).values())
    entries = []
    if any(uid is not None for uid in networks):
        entries.append(('<path class="neutral" d="M2 13H32" stroke="%s"/><text class="small" x="13" y="9">N</text>' % NEUTRAL,
                        'Neutral of a source'))
    if None in networks:
        entries.append(('<path d="M16 13H32" stroke="%s" stroke-width="2"/>' % NEUTRAL + signs.gap(11, 13), 'Isolated neutral'))
    if any(not item.ideal for item in earths):
        entries.append(('<path class="electrode" d="M17 25%s" stroke="%s"/>' % (signs.RESISTOR, SOIL),
                        'Resistance of an earth network'))
    if earths:
        entries.append((signs.earth_sign(17, 10), 'Remote earth, 0 V: the same at every symbol'))
    if diagram.of(Link):
        entries.append((_ACROSS % (LINK, 1.4) + signs.hexagon(17, 13), 'Earth link with impedance'))
    return entries


def _devices(branches):
    entries = []
    if any(item.device and item.closed for item in branches):
        entries.append(('<path class="contact" d="M17 0V26" stroke="%s"/><rect x="13" y="9" width="8" height="8" fill="%s"/>'
                        % (OTHER_COLOUR, OTHER_COLOUR), 'Closed'))
    if any(not item.closed for item in branches):
        entries.append(('<path class="contact" d="M17 0V5M17 26V20L8 7" stroke="%s"/>' % OTHER_COLOUR,
                        'Open: the return conductor stays connected'))
    return entries


def _connections(plan):
    """How conductors meet"""
    across, down = _ACROSS % (RETURN, 1.2), '<path class="ret" d="M17 0V26" stroke="%s"/>' % RETURN
    entries = [(across + down + '<circle cx="17" cy="13" r="4" fill="%s"/>' % RETURN, 'Connected'),
               (across + '<path class="over" d="M17 0V26"/>' + down, 'Crossing, not connected'),
               ('<path d="M2 13H32" stroke="%s" stroke-width="%s"/><path class="phase" d="M17 0V7M17 19V26" stroke="%s"/>'
                % (RETURN, PE_WIDTH, OTHER_COLOUR), 'Passes behind a bar, not connected')]
    if len(plan.points.groups) > len(plan.points.home) or len(plan.ways) < len(plan.diagram.of(Link)):
        entries.append((signs.arrow(12, 13, '', RETURN), 'Continues at the named place'))
    return entries
