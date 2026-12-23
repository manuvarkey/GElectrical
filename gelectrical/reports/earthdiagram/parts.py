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

"""The parts of an earth diagram: what is drawn, without any place."""

from dataclasses import dataclass, field

# States of the return conductor of a branch
CONNECTED, OPEN_A, OPEN_B, OPEN_ONE, FLOATING, NONE = 'connected', 'open_a', 'open_b', 'open_one', 'floating', 'none'


@dataclass
class Part:
    """What the drawing shows of one thing: its caption and its tooltip
    (``details``: ``[(heading, [(name, value)])]``)"""
    title: str
    lines: list = field(default_factory=list)
    details: list = field(default_factory=list)


@dataclass
class Node(Part):
    colour: str = ''   # key of the voltage level


@dataclass
class Branch(Part):
    """A line or switching device between the nodes ``a`` and ``b``"""
    a: object = None
    b: object = None
    device: bool = False      # switching device: the return conductor has no impedance
    closed: bool = True       # phases connected
    state: str = CONNECTED    # return conductor, see the constants
    pen: bool = False
    phase_z: bool = False     # impedance on the phase side, and on the return
    return_z: bool = False    # conductor: where the model has it


@dataclass
class Source(Part):
    """A grid, generator or transformer. ``nodes`` are the nodes of its
    terminals, ``neutrals`` its earthed or isolated neutral points:
    ``[(earth network uid or None, caption of the neutral impedance or '')]``"""
    symbol: str = 'grid'
    nodes: tuple = ()
    neutrals: list = field(default_factory=list)


@dataclass
class Earth(Part):
    ideal: bool = False       # 0 Ohm: no resistance to draw


@dataclass
class Link(Part):
    """Earth link between two earth networks"""
    a: object = None
    b: object = None

    def other(self, uid):
        """The network at the other end"""
        return self.b if uid == self.a else self.a


@dataclass
class EarthDiagram:
    """The parts by key: ``('r', node)``, ``('b', ekey, index)``,
    ``('s', ekey)``, ``('e', uid)`` and ``('l', uid)``. ``taps`` are the
    connections ``(node, uid)`` of the PE at a node to an earth network;
    ``voltages`` the caption of each voltage level, highest first."""
    title: str
    note: str
    items: dict = field(default_factory=dict)
    taps: list = field(default_factory=list)
    voltages: dict = field(default_factory=dict)

    def of(self, kind):
        """``{key: item}`` of the parts of one class"""
        return {key: item for key, item in self.items.items() if isinstance(item, kind)}
