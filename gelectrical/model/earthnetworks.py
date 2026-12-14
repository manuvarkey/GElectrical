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

"""Earth networks and earthing connections (ADR 0047).

An *earth network* is one body of earth electrodes taken as one voltage: a
substation grid, a rod at a board, a source's neutral electrode. It has
one resistance to remote earth (0: an ideal earth).

Since file version 2 (phase 2) the networks are a project list,
``ProjectModel.earth_networks``: ``{uid: {'name', 'r_earth', 'basis',
'notes'}}``. Elements connect their earthing points to them through fields
that hold a network uid (``core.fields``):

========================  ==========================================  =========
Field                     Point                                       Kind
========================  ==========================================  =========
``neutral_network``       star point of a source winding              NEUTRAL
``pe_network``            exposed parts and protective conductors     BODY
                          at the winding's node
``body_network``          substation earth RE: a two-winding          BODY at
                          transformer's tank and HV exposed parts     the HV
                          (its HV earth); a generator frame           node
``earth_network``         exposed parts at a busbar                   BODY
========================  ==========================================  =========

* :data:`BODY` joins the *return layer* at the node to the network.
* :data:`NEUTRAL` joins the *phase side* of the source node to the
  network. A winding whose neutral and body are on the same network is
  *linked* (arrangement "a" of IEC 60364-4-44 442).

Only a two-winding transformer has its body at another node (the HV
node). The body of a generator or of a three-winding transformer winding
counts only where it is also the network of the protective conductors;
the separate body earth of these is not modelled (backlog E07, C07).

Grids keep their neutral inputs (*Isolated*, *Solid*, *Electrode* with RB)
until C20 (phase 3): their neutral network is built here, not listed.

Protective conductors (PE, PEN, armour, screens) are not part of an earth
network: they stay conductors with impedance in the return layer. A
network is only where the return layer meets the soil.

:func:`v1_networks` gives the networks and connections of the version 1
inputs (RE, RB, *Linked* / *Separate*, busbar electrodes, the declared
system). The file migration uses it, and so do new elements, so that both
keep the results of phase 1.
"""

import logging
from dataclasses import dataclass, field

from ..core import constants
from ..core.fields import BUSBAR_NETWORK_CODE, WINDING_NETWORK_CODES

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
        of the elements in service (:meth:`NetworkModel.in_service_keys`).

        An element out of service is out of the study: all of its earthing
        connections are dropped, as its line sections are (owner decision,
        2026-12-11). Networks left without a connection carry no current."""
        connections = [c for c in self.connections if c.ekey in in_service]
        used = {c.network for c in connections}
        return EarthModel({uid: n for uid, n in self.networks.items() if uid in used}, connections)


def _ref(element, ekey):
    """Reference of an element for network names (its key if it has none)"""
    return element.fields.get('ref', {}).get('value') or str(ekey)


def winding_system(element, suffix, default_system):
    """Earthing system set on a source winding, *Default* resolved"""
    value = element.fields.get('earthing_system' + suffix, {}).get('value')
    return default_system if value in (None, constants.EARTHING_DEFAULT) else value


# Project list ---------------------------------------------------------------

def network_record(name, r_earth=0.0, basis=BASIS_ENTERED, notes=''):
    """Stored data of one network of the project list"""
    return {'name': str(name), 'r_earth': float(r_earth), 'basis': basis, 'notes': notes}


def next_uid(networks):
    """A new network uid for the list ``networks``: ``N<k>``, one above the
    highest number in use, so uids are never reused while listed and stay
    the same from one load of a file to the next"""
    numbers = [int(uid[1:]) for uid in networks if uid[:1] == 'N' and uid[1:].isdigit()]
    return 'N%d' % (max(numbers, default=0) + 1)


def add_network(networks, name, r_earth=0.0):
    """Add a network to the list ``networks`` (changed in place); returns its uid"""
    uid = next_uid(networks)
    networks[uid] = network_record(name, r_earth)
    return uid


def stored_networks(networks):
    """The list as stored in ``document.json`` (``proj_earth_networks``)"""
    return [dict(uid=uid, **record) for uid, record in networks.items()]


def networks_from_storage(items):
    """``{uid: record}`` from :func:`stored_networks` data"""
    networks = dict()
    for item in items or []:
        item = dict(item)
        uid = str(item.pop('uid'))
        networks[uid] = network_record(item.get('name', uid), item.get('r_earth') or 0.0,
                                       item.get('basis', BASIS_ENTERED), item.get('notes', ''))
    return networks


def network_choices(networks):
    """Selection list of a network field: ``{uid: [caption, R]}``, with
    *None* first. The caption gives the name and the resistance."""
    choices = {constants.EARTH_NETWORK_NONE: ['None', None]}
    for uid, record in networks.items():
        r = record['r_earth']
        caption = '%s (%g Ω)' % (record['name'], r) if r else '%s (ideal)' % record['name']
        choices[uid] = [caption, r]
    return choices


NETWORK_FIELD_CODES = (BUSBAR_NETWORK_CODE,) + tuple(code + suffix for code in WINDING_NETWORK_CODES
                                                     for suffix in ('', '_mv', '_lv'))


def network_field_codes(element):
    """Codes of the network fields of an element"""
    return [code for code in NETWORK_FIELD_CODES if code in element.fields]


def refresh_network_fields(elements, networks):
    """Set the selection list of the network fields of ``elements`` from the
    project list, and redraw busbars (their text shows the resistance)"""
    choices = network_choices(networks)
    for element in elements:
        codes = network_field_codes(element)
        for code in codes:
            element.fields[code]['selection_list'] = choices
        if codes and element.code == 'element_busbar':
            element.update_symbol()


# Version 1 inputs -----------------------------------------------------------

def _value(values, code, default):
    value = values.get(code)
    return default if value is None else value


def _resistance(values, earth_code, ohm_code):
    """R (Ohm) of a version 1 RE or RB input: 0 for *Ideal*"""
    if _value(values, earth_code, constants.EARTH_IDEAL) == constants.EARTH_ELECTRODE:
        return max(_value(values, ohm_code, 1) or 0, 0)
    return 0


def winding_suffixes(code):
    """Field suffixes of the source windings of an element type"""
    if code in ('element_transformer', 'element_generator'):
        return ('',)
    if code == 'element_transformer3w':
        return ('_mv', '_lv')
    return ()


def v1_networks(code, values, ref, default_system, new_network):
    """Network field values of an element from its version 1 inputs.

    ``values`` maps the version 1 field codes to values (missing codes take
    the version 1 defaults: *Solid*, *Linked*, RE and RB *Ideal*).
    ``new_network(name, r)`` adds a network and returns its uid. Returns
    ``{field code: uid}``. The mapping is that of phase 1 (ADR 0047
    section 8, owner correction of 2026-12-11):

    ====================  =========  ==========  =========
    Inputs                Neutral    PE          Body (RE)
    ====================  =========  ==========  =========
    *Isolated*            (RE)       RE          RE
    *Linked*              RE         RE          RE
    *Separate*, TT or IT  RB         RE          RE
    *Separate*, TN        RB         RB          RE
    Busbar electrode R>0  (busbar network ``RA <ref>``)
    ====================  =========  ==========  =========
    """
    result = dict()
    if code == 'element_busbar':
        r = _value(values, 'r_electrode', 0) or 0
        if _value(values, 'earth_electrode', constants.ELECTRODE_NONE) == constants.ELECTRODE_LOCAL and r > 0:
            result[BUSBAR_NETWORK_CODE] = new_network('RA %s' % ref, r)
        return result
    for suffix in winding_suffixes(code):
        label = suffix.lstrip('_').upper()
        tail = ' ' + label if label else ''
        re_uid = new_network('RE %s%s' % (ref, tail), _resistance(values, 're_earth' + suffix, 're_ohm' + suffix))
        # An isolated neutral keeps RE in its (hidden) field, for when it is
        # earthed later; the analysis ignores it while isolated
        neutral, pe = re_uid, re_uid
        if _value(values, 'neutral_earthing' + suffix, constants.NEUTRAL_SOLID) != constants.NEUTRAL_ISOLATED:
            linked = (_value(values, 'neutral_body' + suffix, constants.NEUTRAL_BODY_LINKED)
                      == constants.NEUTRAL_BODY_LINKED)
            if linked:
                neutral = re_uid
            else:
                neutral = new_network('RB %s%s' % (ref, tail),
                                      _resistance(values, 'rb_earth' + suffix, 'rb_ohm' + suffix))
                system = _value(values, 'earthing_system' + suffix, constants.EARTHING_DEFAULT)
                if system == constants.EARTHING_DEFAULT:
                    system = default_system
                if system in constants.EARTHING_TN_SYSTEMS:
                    pe = neutral   # TN: the PE starts at the neutral
        result['neutral_network' + suffix] = neutral
        result['pe_network' + suffix] = pe
        result['body_network' + suffix] = re_uid
    return result


def assign_networks(networks, element, default_system='TN-S'):
    """Networks of an element placed in a project (insert or paste);
    changes ``networks`` and the element's fields in place.

    * A source winding with no network at all (a new element) gets those
      of the version 1 defaults (:func:`v1_networks`): one ideal substation
      earth RE that the neutral and the protective conductors are on.
    * Networks the element refers to are copied, so a copied board or
      transformer has its own electrodes (with the same resistance), not a
      connection to those of the original. Points that shared a network
      share the copy. A uid not in the list (pasted from another project)
      becomes an ideal network.
    """
    ref = _ref(element, '')
    copies = dict()

    def copy_of(uid, prefix, tail):
        if uid not in copies:
            record = networks.get(uid)
            copies[uid] = add_network(networks, '%s %s%s' % (prefix, ref, tail),
                                      record['r_earth'] if record else 0)
        return copies[uid]

    fields = element.fields
    if BUSBAR_NETWORK_CODE in fields:
        uid = fields[BUSBAR_NETWORK_CODE]['value']
        if uid:
            fields[BUSBAR_NETWORK_CODE]['value'] = copy_of(uid, 'RA', '')
    for suffix in winding_suffixes(element.code):
        codes = [code + suffix for code in WINDING_NETWORK_CODES]
        if not all(code in fields for code in codes):
            continue
        label = suffix.lstrip('_').upper()
        tail = ' ' + label if label else ''
        if not any(fields[code]['value'] for code in codes):
            values = {'neutral_earthing' + suffix: fields['neutral_earthing' + suffix]['value']}
            new = v1_networks(element.code, values, ref, default_system,
                              lambda name, r: add_network(networks, name, r))
            for code in codes:
                fields[code]['value'] = new[code]
            continue
        for code, prefix in zip(codes, ('RB', 'RA', 'RE')):
            uid = fields[code]['value']
            if uid:
                fields[code]['value'] = copy_of(uid, 'RE' if uid == fields[codes[2]]['value'] else prefix, tail)


# Earth model of the analysis ------------------------------------------------

def _network_value(element, code, networks):
    """uid in a network field of an element, if it names a listed network"""
    uid = element.fields.get(code, {}).get('value')
    return uid if uid and uid in networks else None


def build_earth_model(network, default_system='TN-S'):
    """:class:`EarthModel` of a :class:`NetworkModel` from the project's
    network list and the element connections (see the module docstring).
    ``default_system`` replaces *Default* on grids. Elements in or out of
    service are all included (see :meth:`EarthModel.in_service_view`)."""
    model = EarthModel()
    elements = network.base_elements
    listed = getattr(network.project, 'earth_networks', None) or {}

    def listed_network(uid, owner):
        record = listed[uid]
        return model.add_network(EarthNetwork(uid, record['name'], record['r_earth'], record.get('basis', BASIS_ENTERED),
                                              record.get('notes', ''), owner=owner))

    # Step 1: busbar electrodes
    for gnode, ekeys in network.busbars_by_node().items():
        for ekey in ekeys:
            uid = _network_value(elements[ekey], BUSBAR_NETWORK_CODE, listed)
            if uid:
                model.connect(listed_network(uid, ekey), BODY, gnode, ekey)

    # Step 2: source windings: neutral and protective conductors at the node
    for gnode, ekey, suffix in network.source_windings():
        element = elements[ekey]
        fields = element.fields
        if element.code == 'element_grid':
            _grid_connections(model, element, ekey, gnode, default_system)
            continue
        isolated = fields.get('neutral_earthing' + suffix, {}).get('value') == constants.NEUTRAL_ISOLATED
        neutral = None if isolated else _network_value(element, 'neutral_network' + suffix, listed)
        pe = _network_value(element, 'pe_network' + suffix, listed)
        if neutral:
            model.connect(listed_network(neutral, ekey), NEUTRAL, gnode, ekey, suffix)
        if pe:
            model.connect(listed_network(pe, ekey), BODY, gnode, ekey, suffix)

    # Step 3: the HV earth of two-winding transformers is on their body
    # network. Three-winding transformers have none at their HV node (C07).
    for ekey, element in sorted(elements.items()):
        gnodes = network.element_nodes(ekey)
        if element.code == 'element_transformer' and len(gnodes) == 2:
            body = _network_value(element, 'body_network', listed)
            if body:
                model.connect(listed_network(body, ekey), BODY, gnodes[0], ekey)
    return model


def _grid_connections(model, element, ekey, gnode, default_system):
    """A grid's neutral earth (*Solid*: ideal, *Electrode*: RB), with its
    exposed parts on it in TN. Counted in the grid's own zone only (C20)."""
    fields = element.fields
    neutral = fields['neutral_earthing']['value']
    if neutral == constants.NEUTRAL_ISOLATED:
        return
    r_b = max(fields['rb_ohm']['value'] or 0, 0) if neutral == constants.NEUTRAL_ELECTRODE else 0
    uid = model.add_network(EarthNetwork(f'RB:{ekey}', f'RB {_ref(element, ekey)}', r_b, owner=ekey))
    model.connect(uid, NEUTRAL, gnode, ekey, local=True)
    if winding_system(element, '', default_system) in constants.EARTHING_TN_SYSTEMS:
        model.connect(uid, BODY, gnode, ekey, local=True)


def linked(element, suffix=''):
    """True if a source winding's neutral is earthed on its substation earth
    RE (neutral and body on one network: arrangement "a" of IEC 60364-4-44
    442). False for an isolated neutral or a separate neutral earth RB."""
    fields = element.fields
    if fields.get('neutral_earthing' + suffix, {}).get('value') == constants.NEUTRAL_ISOLATED:
        return False
    neutral = fields.get('neutral_network' + suffix, {}).get('value')
    return bool(neutral) and neutral == fields.get('body_network' + suffix, {}).get('value')
