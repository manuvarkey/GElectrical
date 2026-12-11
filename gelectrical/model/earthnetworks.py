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

"""Earth networks and earthing connections (ADR 0047, phase 1).

An *earth network* is one body of earth electrodes taken as one voltage: a
substation grid, a rod at a board, a source's neutral electrode. It has
one resistance to remote earth (0: an ideal earth).

Elements connect their earthing points to earth networks:

* :data:`BODY`: the exposed parts at a node (a busbar's exposed parts, a
  transformer tank and the substation's exposed parts, the HV earth of a
  transformer). In the return path model this joins the *return layer* at
  the node to the network.
* :data:`NEUTRAL`: the star point of a source winding (transformer winding,
  generator, grid). This joins the *phase side* of the source node to the
  network. A winding whose neutral and body are on the same network has
  its neutral joined to the protective conductors (it is *bonded*).

Protective conductors (PE, PEN, armour, screens) are not part of an earth
network: they stay conductors with impedance in the return layer. A
network is only where the return layer meets the soil.

Phase 1 of ADR 0047 builds the networks from the existing inputs (RE, RB,
*Linked* / *Separate*, busbar electrodes, the declared earthing system),
so that the results stay what they were:

========================================  ===================================
Input                                     Earth networks
========================================  ===================================
Busbar *Local electrode* (R > 0)          ``RA <ref>``: exposed parts on it
Transformer / generator RE                ``RE <ref>``; a two-winding
                                          transformer also has its HV earth
                                          on it
*Linked*                                  Neutral and body on ``RE <ref>``
*Separate*, TT or IT                      Neutral on ``RB <ref>``, body on
                                          ``RE <ref>``
*Separate*, TN                            Neutral and body on ``RB <ref>``:
                                          the PE starts at the neutral and RE
                                          is on the HV side only (as before;
                                          ADR 0047 phase 2 will put the body
                                          on RE)
*Isolated* neutral                        No neutral connection; body on
                                          ``RE <ref>``
Grid *Electrode* / *Solid*                Neutral on ``RB <ref>`` (0 for
                                          *Solid*), body on it too in TN
========================================  ===================================

The neutral impedance RN, XN of a winding is part of the pandapower source
model, not of the earth network.
"""

import logging
from dataclasses import dataclass, field, replace

from ..core import constants
from ..core.fields import source_earth_resistance, substation_earth_resistance

log = logging.getLogger(__name__)

# Kinds of earthing connection
NEUTRAL = 'neutral'   # star point of a source winding (phase side of its node)
BODY = 'body'         # exposed parts at a node (return layer)

# Basis of a network's resistance (ADR 0047 section 1)
BASIS_ENTERED = 'Entered'


@dataclass(frozen=True)
class EarthNetwork:
    """One body of earth electrodes taken as one voltage"""
    uid: str             # permanent id, referenced by the connections
    name: str            # for example 'RE T1', 'RA B4'
    r_earth: float       # resistance to remote earth (Ohm); 0: ideal earth
    basis: str = BASIS_ENTERED
    notes: str = ''
    owner: str = None    # element whose inputs created the network (phase 1)

    @property
    def ideal(self):
        """True for an ideal earth (0 Ohm): the 0 V reference itself"""
        return not self.r_earth


@dataclass(frozen=True)
class EarthConnection:
    """An earthing point of an element connected to an earth network"""
    network: str         # uid of the earth network
    kind: str            # NEUTRAL or BODY
    gnode: object        # global node of the point
    ekey: str            # element that has the point
    suffix: str = ''     # winding field suffix ('', '_mv', '_lv')
    local: bool = False  # counts in the zone of its node only (grid, C20)


@dataclass
class EarthModel:
    """Earth networks of a project and the connections to them"""
    networks: dict = field(default_factory=dict)   # {uid: EarthNetwork}
    connections: list = field(default_factory=list)

    def add_network(self, network):
        """Add ``network`` (once per uid) and return its uid"""
        self.networks.setdefault(network.uid, network)
        return network.uid

    def connect(self, uid, kind, gnode, ekey, suffix='', local=False):
        self.connections.append(EarthConnection(uid, kind, gnode, ekey, suffix, local))

    def resistance(self, uid):
        """Resistance to remote earth of a network (Ohm, 0: ideal)"""
        return self.networks[uid].r_earth

    def at_node(self, gnode, kind=None):
        """Connections at a node, optionally of one kind"""
        return [c for c in self.connections if c.gnode == gnode and (kind is None or c.kind == kind)]

    def members(self, uid):
        """Connections to a network"""
        return [c for c in self.connections if c.network == uid]

    def entries(self):
        """``{gnode: [(ekey, R)]}``: each element's connection to a network
        at a node, counted once per network (R in Ohm, 0: ideal). A neutral
        and body on the same network count as one entry."""
        results = dict()
        seen = set()
        for c in self.connections:
            key = (c.gnode, c.ekey, c.network)
            if key not in seen:
                seen.add(key)
                results.setdefault(c.gnode, []).append((c.ekey, self.resistance(c.network)))
        return results

    def in_service_view(self, in_service):
        """The model as the analysis sees it. ``in_service`` holds the keys
        of the elements on the in-service network graph, plus the busbars.

        An element not in it (switched out, or a second transformer between
        the same two nodes, which the graph does not keep) feeds nothing:
        its neutral connections are dropped, and so is its body connection
        to the network of its own neutral (the bond). Its other electrodes
        stay in the ground, but each of its nodes gets a copy of the
        network of its own: the element does not join its nodes to one
        network. That is how the program has always treated such an
        element; ADR 0047 phase 1 keeps it, to review with the worked-out
        system (phase 3)."""
        view = EarthModel(dict(self.networks), [])
        neutral_nets = {(c.ekey, c.suffix, c.gnode): c.network for c in self.connections if c.kind == NEUTRAL}
        for c in self.connections:
            owner = self.networks[c.network].owner
            if c.ekey in in_service and (owner is None or owner in in_service):
                view.connections.append(c)
                continue
            if c.ekey not in in_service:
                if c.kind == NEUTRAL or neutral_nets.get((c.ekey, c.suffix, c.gnode)) == c.network:
                    continue
            # Split the network: one copy per node
            network = self.networks[c.network]
            uid = f'{network.uid}@{c.gnode}'
            view.add_network(replace(network, uid=uid))
            view.connections.append(replace(c, network=uid))
        return view


def _ref(element, ekey):
    """Reference of an element for network names (its key if it has none)"""
    return element.fields.get('ref', {}).get('value') or str(ekey)


def winding_system(element, suffix, default_system):
    """Earthing system set on a source winding, *Default* resolved"""
    value = element.fields.get('earthing_system' + suffix, {}).get('value')
    return default_system if value in (None, constants.EARTHING_DEFAULT) else value


def build_earth_model(network, default_system='TN-S'):
    """:class:`EarthModel` of a :class:`NetworkModel` from the element inputs
    (ADR 0047 phase 1; see the module docstring). ``default_system``
    replaces *Default* on the sources. Elements in or out of service are
    all included (see :meth:`EarthModel.in_service_view`)."""
    model = EarthModel()
    elements = network.base_elements

    # Step 1: busbar electrodes: one network per busbar
    for gnode, ekeys in network.busbars_by_node().items():
        for ekey in ekeys:
            for value in network.busbar_electrode_entries(ekey):
                uid = model.add_network(EarthNetwork(f'RA:{ekey}', f'RA {_ref(elements[ekey], ekey)}', value,
                                                     owner=ekey))
                model.connect(uid, BODY, gnode, ekey)

    # Step 2: source windings: the neutral earth and the substation earth RE
    # that the exposed parts are on
    for gnode, ekey, suffix in network.source_windings():
        element = elements[ekey]
        fields = element.fields
        ref = _ref(element, ekey)
        label = suffix.lstrip('_').upper()
        name_tail = f' {label}' if label else ''
        neutral = source_earth_resistance(fields, suffix)
        r_e = substation_earth_resistance(fields, suffix)
        local = element.code == 'element_grid'
        re_uid = None
        if r_e is not None:
            re_uid = model.add_network(EarthNetwork(f'RE:{ekey}{suffix}', f'RE {ref}{name_tail}', r_e,
                                                    owner=ekey))
        # Isolated neutral: RE earths the exposed parts only
        if neutral is None:
            if re_uid:
                model.connect(re_uid, BODY, gnode, ekey, suffix)
            continue
        linked = fields.get('neutral_body' + suffix, {}).get('value') == constants.NEUTRAL_BODY_LINKED
        system = winding_system(element, suffix, default_system)
        if linked and re_uid:
            # Neutral and exposed parts share RE
            model.connect(re_uid, NEUTRAL, gnode, ekey, suffix)
            model.connect(re_uid, BODY, gnode, ekey, suffix)
            continue
        rb_uid = model.add_network(EarthNetwork(f'RB:{ekey}{suffix}', f'RB {ref}{name_tail}', neutral,
                                                owner=ekey))
        model.connect(rb_uid, NEUTRAL, gnode, ekey, suffix, local)
        if linked or system in constants.EARTHING_TN_SYSTEMS:
            # TN: the PE starts at the neutral, so the protective conductors
            # are on the neutral's network
            model.connect(rb_uid, BODY, gnode, ekey, suffix, local)
        elif re_uid:
            # TT, IT: the exposed parts are earthed apart, on RE
            model.connect(re_uid, BODY, gnode, ekey, suffix)

    # Step 3: the HV earth of two-winding transformers is on their RE.
    # Three-winding transformers have no RE at their HV node (backlog C07).
    for ekey, element in sorted(elements.items()):
        gnodes = network.element_nodes(ekey)
        if element.code == 'element_transformer' and len(gnodes) == 2:
            if substation_earth_resistance(element.fields) is not None:
                model.connect(f'RE:{ekey}', BODY, gnodes[0], ekey)
    return model
