#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# context
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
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

"""Earthing systems, earth networks and what is connected to them."""

from types import SimpleNamespace

from ....core import constants
from ....design.registry import coupled_pairs
from ....model import earthnetworkview
from ..content import Cell, Heading, Table, TableColumn, Text
from ..context import reference
from ..formatting import natural_key
from .base import SectionKind

NETWORKS_NOTE = ('RB: system (neutral) earth. RE: substation earth. RA: earth of the exposed parts of an LV '
                 'installation. PE: LV return earth of a transformer. E: the voltage at the point is not known. '
                 'UE is the highest voltage of the earth network against remote earth, for the earth faults that '
                 'were calculated.')
ENDS_NOTE = ('The protective conductor of these lines is not connected at the end named. It carries no earth fault '
             'current from beyond that end.')
COUPLING_NOTE = ('The transfer resistance is the voltage that 1 A in one earth network causes in the other one through the '
                 'soil. The values are from the earthing design. The network analysis uses them.')
END_WORDS = {'source': 'Supply end', 'load': 'Load end'}


def _table(key, columns, rows):
    """Table with a serial number, or None without rows. ``columns``:
    ``(title, width in percent, right aligned)``; the serial number has 7 %"""
    if not rows:
        return None
    return Table(key, (TableColumn('Sl.No.', width=7),
                       *(TableColumn(title, right=right, width=width) for title, width, right in columns)),
                 tuple((Cell(index), *cells) for index, cells in enumerate(rows, 1)), style='fixed')


def systems_table(context):
    """Earthing systems with their sources (ADR 0037)"""
    rows = []
    for zone in context.earthing.zones:
        if not zone['anchors']:
            continue
        sources = [context.elements[ekey] for ekey in sorted({anchor.ekey for anchor in zone['anchors']})]
        system = zone['system'] + (' (sources differ)' if zone['conflict'] else '')
        monitored, leakage = None, None
        if zone['system'] == 'IT':
            monitored = 'Yes' if any(source.fields['imd_provided']['value'] for source in sources) else 'No'
            leakage = '%g' % sum(source.fields['it_c_leak_uf']['value'] or 0 for source in sources)
        rows.append((Cell(system), Cell(', '.join(reference(source) for source in sources)),
                     Cell(monitored), Cell(leakage)))
    return _table('earthing-systems', (('Earthing system', 23, False), ('Sources', 36, False), ('IMD', 8, False),
                                       ('Additional leakage capacitance (uF)', 26, True)), rows)


def networks_table(context):
    """Earth networks with their connections and the highest UE"""
    connected = {}
    for item in earthnetworkview.connections(context.network, context.earthing, context.earth_networks):
        winding = item.winding.upper() + ' ' if item.winding else ''
        connected.setdefault(item.network, []).append(
            '%s%s %s' % (winding, item.designation or 'E', reference(context.elements[item.ekey])))
    potentials = context.analysis.earthing.network_potentials() if context.analysis is not None else {}
    rows = []
    for uid, network in context.earth_networks.items():
        ideal = not network['r_earth']
        rows.append((Cell(network['name']), Cell('0 (ideal earth)' if ideal else network['r_earth']),
                     Cell(', '.join(sorted(connected.get(uid, []), key=natural_key))),
                     Cell(potentials[uid], decimals=0, fixed=True) if uid in potentials else Cell(''),
                     Cell(network.get('notes', ''))))
    rows.sort(key=lambda row: natural_key(row[0].value))
    return _table('earth-networks', (('Earth network', 18, False), ('Resistance (Ohm)', 14, True),
                                     ('Connections', 33, False), ('Highest UE (V)', 11, True), ('Notes', 17, False)), rows)


def links_table(context):
    """Conductors that join two earth networks"""
    def name(uid):
        return context.earth_networks[uid]['name'] if uid in context.earth_networks else ''

    rows = [(Cell(link.get('name', '')), Cell(name(link['a'])), Cell(name(link['b'])), Cell(link['r_ohm']),
             Cell(link['x_ohm']), Cell(link.get('notes', ''))) for link in context.earth_links.values()]
    return _table('earth-links', (('Link', 17, False), ('From', 18, False), ('To', 18, False), ('R (Ohm)', 11, True),
                                  ('X (Ohm)', 11, True), ('Notes', 18, False)), rows)


def couplings_table(context):
    """Earth networks that act on each other through the soil (ADR 0081)"""
    names = {uid: record['name'] for uid, record in context.earth_networks.items()}
    project = SimpleNamespace(designs=context.designs, earth_networks=context.earth_networks)
    rows = [(Cell(names[a]), Cell(names[b]), Cell(r_ohm, decimals=3, fixed=True))
            for a, b, r_ohm in coupled_pairs(project)]
    return _table('soil-couplings', (('Earth network', 33, False), ('Earth network', 33, False),
                                     ('Transfer resistance (Ohm)', 27, True)), rows)


def ends_table(context):
    """Lines whose protective conductor is open at an end"""
    rows = [(Cell(reference(context.elements[ekey])), Cell(', '.join(END_WORDS[end] for end, _position in ends)),
             Cell(context.elements[ekey].fields['return_conductor']['value']))
            for ekey, ends in earthnetworkview.open_ends(context.network).items()]
    rows.sort(key=lambda row: natural_key(row[0].value))
    return _table('open-ends', (('Line', 20, False), ('Not connected at', 33, False), ('Protective conductor', 40, False)),
                  rows)


class EarthingSection(SectionKind):
    kind = 'earthing'
    label = 'Earthing networks'
    default_title = 'Earthing'

    def build(self, context, section):
        blocks = []
        for title, table, note in (('Earthing systems', systems_table(context), ''),
                                   ('Earth networks', networks_table(context), NETWORKS_NOTE),
                                   ('Links between earth networks', links_table(context), ''),
                                   ('Soil coupling between earth networks', couplings_table(context), COUPLING_NOTE),
                                   ('Open ends of protective conductors', ends_table(context), ENDS_NOTE)):
            if table is not None:
                blocks += [Heading(title, table.key), table]
                if note:
                    blocks.append(Text((note,), 'note'))
        return blocks
