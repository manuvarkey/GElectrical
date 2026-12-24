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
``body_network``          substation earth RE: a two-winding          BODY at
                          transformer's tank and HV exposed parts     the HV
                          (its HV earth); a generator frame           node
``earth_network``         exposed parts at a busbar                   BODY
========================  ==========================================  =========

A source winding has two earth terminals, its neutral and its body (owner,
2026-12-14). The protective conductors at the winding's node are earthed
where the earthing system puts them (:func:`pe_network_of`): on the
neutral's network in TN (the PE starts at the neutral), otherwise on the
body network, with the LV exposed parts of the substation. A TT or IT
installation further down has its own electrodes on its busbars.

* :data:`BODY` joins the *return layer* at the node to the network.
* :data:`NEUTRAL` joins the *phase side* of the source node to the
  network. A winding whose neutral and body are on the same network is
  *linked* (arrangement "a" of IEC 60364-4-44 442).

Only a two-winding transformer has its body at another node (the HV
node). The body of a generator or of a three-winding transformer winding
counts only where it is also the network of the protective conductors;
the separate body earth of these is not modelled (backlog E07, C07).

A grid's neutral is on the network named by its ``neutral_network``, and
so are the exposed parts and protective conductors at its node, whatever
earthing system the grid declares (ADR 0066 decision 1). Within the grid's
zone the network is one body of earth with every other element on it; the
grid's connections count in its own zone only (C20).

*Earth links* (phase 3c, section 6) join two networks through an
impedance: buried bonding conductors that belong to no line, such as the
rungs between the parts of a large plant grid. They are a second project
list, ``ProjectModel.earth_links``: ``{uid: {'name', 'a', 'b', 'r_ohm',
'x_ohm', 'notes'}}``, with ``a`` and ``b`` network uids.

*Soil couplings* (ADR 0081) hold for networks close to each other: a current
into one also raises the others through the soil. They come from the layouts of
the earthing design, as a resistance matrix. The soil is no conductor between the
networks: a coupling changes currents and voltages, but it joins no networks
metallically. Without links and couplings every network is independent.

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

import networkx as nx
from networkx.utils import UnionFind

from ..core import constants
from ..core.fields import BUSBAR_NETWORK_CODE, RETURN_NETWORK_CODE, WINDING_NETWORK_CODES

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


@dataclass(frozen=True)
class EarthLink:
    """A conductor between two earth networks (phase 3c)"""
    uid: str             # permanent id: 'L1', 'L2', ...
    a: str               # uid of one network
    b: str               # uid of the other network
    z: complex           # impedance (Ohm), never 0


@dataclass(frozen=True)
class SoilCoupling:
    """Earth networks that act on each other through the soil (ADR 0081).

    ``r`` is their resistance matrix (Ohm, rows as tuples) in the order of
    ``networks``: U = r*I holds between their voltages to remote earth and their
    currents into the soil. Its diagonal is the resistance of each network."""
    networks: tuple      # uids
    r: tuple

    def restricted(self, uids):
        """The coupling of those of its networks that are in ``uids``, or None if
        fewer than two are left. This is exact: a network left out leads no
        current into the soil, so it has no part in the voltages of the others."""
        keep = [k for k, uid in enumerate(self.networks) if uid in uids]
        if len(keep) < 2:
            return None
        return SoilCoupling(tuple(self.networks[k] for k in keep), tuple(tuple(self.r[k][m] for m in keep) for k in keep))


@dataclass
class EarthModel:
    """Earth networks of a project, the connections to them, and the links and
    soil couplings between them"""
    networks: dict = field(default_factory=dict)   # {uid: EarthNetwork}
    connections: list = field(default_factory=list)
    links: list = field(default_factory=list)      # [EarthLink]
    couplings: list = field(default_factory=list)  # [SoilCoupling]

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
        # A network without a connection still counts when a link joins it
        # to one that has (a rung between two grids)
        used = self.linked_networks({c.network for c in connections})
        links = [link for link in self.links if link.a in used and link.b in used]
        return EarthModel({uid: n for uid, n in self.networks.items() if uid in used}, connections, links,
                          self.couplings_between(used))

    def couplings_between(self, uids):
        """The soil couplings between networks of ``uids``"""
        return [c for c in (coupling.restricted(uids) for coupling in self.couplings) if c is not None]

    def coupled_networks(self):
        """The uids of the networks with a soil coupling to another one"""
        return {uid for coupling in self.couplings for uid in coupling.networks}

    def linked_networks(self, uids, coupled=False):
        """``uids`` and every network joined to one of them, directly or in
        a chain, by earth links between networks of the model. With ``coupled``
        a soil coupling counts too."""
        graph = nx.Graph((link.a, link.b) for link in self.links
                         if link.a in self.networks and link.b in self.networks)
        if coupled:
            graph.add_edges_from(pair for coupling in self.couplings
                                 for pair in zip(coupling.networks, coupling.networks[1:]))
        reached = set(uids)
        for part in nx.connected_components(graph):
            if part & reached:
                reached |= part
        return reached

    def link_groups(self, coupled=False):
        """``{uid: root}`` of the networks joined by links, ideal networks
        left out: an ideal network is the 0 V reference itself, so no
        voltage passes through it. With ``coupled`` a soil coupling counts too."""
        groups = UnionFind(self.networks)
        for link in self.links:
            if link.a in self.networks and link.b in self.networks and not (self.networks[link.a].ideal
                                                                              or self.networks[link.b].ideal):
                groups.union(link.a, link.b)
        if coupled:
            for coupling in self.couplings:
                groups.union(*coupling.networks)
        return {uid: groups[uid] for uid in self.networks}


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
    """Add a network to the list ``networks`` (changed in place); returns its uid.

    Used for new, pasted and preset networks. The name is made unique with a
    number ('RA B? 2'): an element not yet numbered has a reference such as
    'B?', so names taken from references can repeat."""
    names = {record['name'] for record in networks.values()}
    unique, count = name, 1
    while unique in names:
        count += 1
        unique = '%s %d' % (name, count)
    uid = next_uid(networks)
    networks[uid] = network_record(unique, r_earth)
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


def link_record(a, b, r_ohm, x_ohm=0.0, name='', notes=''):
    """Stored record of an earth link (phase 3c)"""
    return {'name': name, 'a': a, 'b': b, 'r_ohm': float(r_ohm), 'x_ohm': float(x_ohm), 'notes': notes}


def next_link_uid(links):
    """A new link uid for ``links`` (``{uid: record}``): ``L<k>``, one above
    the highest number in use"""
    numbers = [int(uid[1:]) for uid in links if uid[:1] == 'L' and uid[1:].isdigit()]
    return 'L%d' % (max(numbers, default=0) + 1)


def stored_links(links):
    """The link list as stored in ``document.json`` (``proj_earth_links``)"""
    return [dict(uid=uid, **record) for uid, record in links.items()]


def links_from_storage(items, networks):
    """``{uid: record}`` from :func:`stored_links` data. A link whose
    networks are not both listed, or that joins a network to itself, or
    that has no impedance, is left out with a log message."""
    links = dict()
    for item in items or []:
        try:
            uid = str(item['uid'])
            a, b = str(item['a']), str(item['b'])
            r, x = float(item.get('r_ohm') or 0), float(item.get('x_ohm') or 0)
        except (KeyError, TypeError, ValueError):
            log.warning('earthnetworks - links_from_storage - link %r not read', item)
            continue
        if a == b or a not in networks or b not in networks or (r == 0 and x == 0) or r < 0:
            log.warning('earthnetworks - links_from_storage - link %s left out', uid)
            continue
        links[uid] = link_record(a, b, r, x, str(item.get('name', '')), str(item.get('notes', '')))
    return links


def network_choices(networks):
    """Selection list of a network field: ``{uid: [caption, R]}``, with
    *None* first. The caption gives the name and the resistance."""
    choices = {constants.EARTH_NETWORK_NONE: ['None', None]}
    for uid, record in networks.items():
        r = record['r_earth']
        if r:
            caption = '%s (%g Ω)' % (record['name'], r)
        else:
            caption = '%s (ideal)' % record['name']
        choices[uid] = [caption, r]
    return choices


NETWORK_FIELD_CODES = (BUSBAR_NETWORK_CODE,) + tuple(code + suffix for code in WINDING_NETWORK_CODES
                                                     for suffix in ('', '_mv', '_lv')) + (RETURN_NETWORK_CODE,)


def network_field_codes(element):
    """Codes of the network fields of an element"""
    return [code for code in NETWORK_FIELD_CODES if code in element.fields]


def refresh_network_fields(elements, networks):
    """Set the selection list of the network fields of ``elements`` from the
    project list, and redraw busbars (their text shows the resistance)"""
    choices = network_choices(networks)
    # *LV return earth*: empty is *Automatic*, not *None*
    return_choices = dict(choices)
    return_choices[constants.EARTH_NETWORK_NONE] = ['Automatic', None]
    for element in elements:
        codes = network_field_codes(element)
        for code in codes:
            element.fields[code]['selection_list'] = return_choices if code == RETURN_NETWORK_CODE else choices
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
    """Field suffixes of the source windings of an element type (grids
    excluded: see :func:`source_suffixes`)"""
    if code in ('element_transformer', 'element_generator'):
        return ('',)
    if code == 'element_transformer3w':
        return ('_mv', '_lv')
    return ()


def source_suffixes(code):
    """Field suffixes of the neutral fields of a source, grids included"""
    return ('',) if code == 'element_grid' else winding_suffixes(code)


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
    Grid                  ``RB <ref>``: ideal, or RB for *Electrode*
                          (which becomes *Solid*); also for *Isolated*
    ====================  =========  ==========  =========

    A grid also gets ``neutral_earthing`` where it changes. The PE column
    is not stored: :func:`pe_network_of` gives it from the system.
    """
    result = dict()
    if code == 'element_grid':
        neutral = _value(values, 'neutral_earthing', constants.NEUTRAL_SOLID)
        r_b = max(_value(values, 'rb_ohm', 1) or 0, 0) if neutral == constants.NEUTRAL_ELECTRODE else 0
        result['neutral_network'] = new_network('RB %s' % ref, r_b)
        if neutral == constants.NEUTRAL_ELECTRODE:
            result['neutral_earthing'] = constants.NEUTRAL_SOLID
        return result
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
        # earthed later; the analysis ignores it while isolated. Where the
        # protective conductors are earthed follows from the system
        # (pe_network_of), as version 1 stored it.
        neutral = re_uid
        if _value(values, 'neutral_earthing' + suffix, constants.NEUTRAL_SOLID) != constants.NEUTRAL_ISOLATED:
            linked = (_value(values, 'neutral_body' + suffix, constants.NEUTRAL_BODY_LINKED)
                      == constants.NEUTRAL_BODY_LINKED)
            if not linked:
                neutral = new_network('RB %s%s' % (ref, tail),
                                      _resistance(values, 'rb_earth' + suffix, 'rb_ohm' + suffix))
        result['neutral_network' + suffix] = neutral
        result['body_network' + suffix] = re_uid
    return result


def assign_networks(networks, element):
    """Networks of an element placed in a project (insert or paste);
    changes ``networks`` and the element's fields in place.

    * A source winding with no network at all (a new element) goes on one
      ideal substation earth RE, with its neutral and its protective
      conductors. The windings of a three-winding transformer share it: its
      tank and neutrals stand on the same substation earth (owner,
      2026-12-23). Older files keep one RE for each winding.
    * A pasted element (``element.clipboard_networks`` set, the records
      copied with it) gets copies of the networks it refers to, so a copied
      board or transformer has its own electrodes (with the same
      resistance), not a connection to those of the original. Points that
      shared a network share the copy. The resistance comes from the copied
      records (uids differ between projects), else from the list; a network
      found in neither gets the default electrode resistance (10 Ohm).
    * A new element inserted with a network already chosen (insert fields)
      keeps it.
    """
    ref = _ref(element, '')
    copies = dict()
    copied = getattr(element, 'clipboard_networks', None)
    pasted = copied is not None
    copied = copied or {}

    def copy_of(uid, prefix, tail):
        if not pasted:
            return uid if uid in networks else constants.EARTH_NETWORK_NONE
        if uid not in copies:
            record = copied.get(uid) or networks.get(uid)
            copies[uid] = add_network(networks, '%s %s%s' % (prefix, ref, tail),
                                      record['r_earth'] if record else constants.EARTH_ELECTRODE_DEFAULT_OHM)
        return copies[uid]

    fields = element.fields
    if BUSBAR_NETWORK_CODE in fields:
        uid = fields[BUSBAR_NETWORK_CODE]['value']
        if uid:
            fields[BUSBAR_NETWORK_CODE]['value'] = copy_of(uid, 'RA', '')
    if element.code == 'element_grid' and 'neutral_network' in fields:
        uid = fields['neutral_network']['value']
        fields['neutral_network']['value'] = (copy_of(uid, 'RB', '') if uid
                                              else add_network(networks, 'RB %s' % ref, 0))
    suffixes = winding_suffixes(element.code)
    bodies = [fields.get('body_network' + suffix, {}).get('value') for suffix in suffixes]
    substation_earth = None  # RE of a new element, shared by its windings
    for suffix in suffixes:
        codes = [code + suffix for code in WINDING_NETWORK_CODES]
        if not all(code in fields for code in codes):
            continue
        if not any(fields[code]['value'] for code in codes):
            if substation_earth is None:
                substation_earth = add_network(networks, 'RE %s' % ref, 0)
            for code in codes:
                fields[code]['value'] = substation_earth
            continue
        # The name of a copy says which winding it belongs to, unless the
        # windings share one earth
        label = suffix.lstrip('_').upper()
        tail = ' ' + label if label and len(set(bodies)) > 1 else ''
        # codes: neutral, body. A neutral on the body network (linked) keeps sharing the copy
        for code, prefix in zip(codes, ('RB', 'RE')):
            uid = fields[code]['value']
            if uid:
                fields[code]['value'] = copy_of(uid, 'RE' if uid == fields[codes[1]]['value'] else prefix, tail)
    # *LV return earth* of a two-winding transformer: a network it names is
    # copied with the others (the same copy where it shares one of them)
    if fields.get(RETURN_NETWORK_CODE, {}).get('value'):
        fields[RETURN_NETWORK_CODE]['value'] = copy_of(fields[RETURN_NETWORK_CODE]['value'], 'RE', ' LV')


# Presets of the declared earthing system (ADR 0047 section 4a) ----------

def preset_values(networks, element, suffix, system, default_system='TN-S'):
    """Field values that selecting earthing ``system`` on a source winding
    (field suffix ``suffix``) or as a busbar override implies. Networks the
    preset needs are added to ``networks`` in place. Returns ``{code:
    value}`` of the fields to change (only those that differ).

    The preset changes only what the system requires, so other choices of
    the user stay:

    * TN-S, TN-C, TN-C-S: the neutral is earthed (*Isolated* becomes
      *Solid*); a neutral on no network goes onto the body network. The
      protective conductors follow the neutral (:func:`pe_network_of`).
    * TT: the neutral is earthed. The networks stay: the neutral may share
      the substation earth (TT-a) or have its own (TT-b), IEC 60364-4-44
      442.
    * IT: the neutral is not earthed (*Solid* becomes *Isolated*;
      *Impedance* stays).
    * A busbar set to TT gets its own electrode ``RA <ref>`` if it has
      none, of :data:`constants.EARTH_ELECTRODE_DEFAULT_OHM` (10 Ohm) for
      the user to correct: RA is the value of the RCD check (E-08).
    * *Default* takes the project default; *Inherit* and a busbar TN-C-S
      change nothing.
    """
    fields = element.fields
    values = dict()
    if system == constants.EARTHING_DEFAULT:
        system = default_system
    if element.code == 'element_busbar':
        if system == 'TT' and not _network_value(element, BUSBAR_NETWORK_CODE, networks):
            values[BUSBAR_NETWORK_CODE] = add_network(networks, 'RA %s' % _ref(element, ''),
                                                      constants.EARTH_ELECTRODE_DEFAULT_OHM)
        return values
    if system not in constants.EARTHING_SYSTEMS:
        return values

    # Step 1: neutral earthing
    code = 'neutral_earthing' + suffix
    neutral_earthing = fields.get(code, {}).get('value')
    if system == 'IT':
        if neutral_earthing == constants.NEUTRAL_SOLID:
            values[code] = constants.NEUTRAL_ISOLATED
    elif neutral_earthing == constants.NEUTRAL_ISOLATED:
        values[code] = constants.NEUTRAL_SOLID

    # Step 2: an earthed neutral on no network goes onto the body network
    # (linked), so TN has an earth for its protective conductors
    if (system != 'IT' and 'body_network' + suffix in fields
            and not _network_value(element, 'neutral_network' + suffix, networks)):
        body = _network_value(element, 'body_network' + suffix, networks)
        if body:
            values['neutral_network' + suffix] = body
    return {code: value for code, value in values.items() if fields[code]['value'] != value}


# Earth model of the analysis ------------------------------------------------

def _network_value(element, code, networks):
    """uid in a network field of an element, if it names a listed network"""
    uid = element.fields.get(code, {}).get('value')
    return uid if uid and uid in networks else None


def neutral_without_network(element, networks):
    """True for a source whose neutral is earthed but on no network (the
    neutral then has no earth connection; rules check warning)"""
    fields = element.fields
    for suffix in source_suffixes(element.code):
        earthed = fields.get('neutral_earthing' + suffix, {}).get('value') != constants.NEUTRAL_ISOLATED
        if earthed and not _network_value(element, 'neutral_network' + suffix, networks):
            return True
    return False


def pe_network_of(element, suffix, networks, default_system):
    """Network the protective conductors at a source winding's node are
    earthed on. A two-winding transformer may name it (*LV return earth*,
    ADR 0066 decision 5). Otherwise (*Automatic*) it is the neutral's
    network in TN with an earthed neutral (the PE starts at the neutral),
    else the body network (the LV exposed parts of the substation, IEC
    60364-4-44 442). None if that field names no listed network."""
    if not suffix and RETURN_NETWORK_CODE in element.fields:
        chosen = _network_value(element, RETURN_NETWORK_CODE, networks)
        if chosen:
            return chosen
    isolated = element.fields.get('neutral_earthing' + suffix, {}).get('value') == constants.NEUTRAL_ISOLATED
    if not isolated and winding_system(element, suffix, default_system) in constants.EARTHING_TN_SYSTEMS:
        return _network_value(element, 'neutral_network' + suffix, networks)
    return _network_value(element, 'body_network' + suffix, networks)


def build_earth_model(network, default_system):
    """:class:`EarthModel` of a :class:`NetworkModel` from the project's
    network list and the element connections (see the module docstring).
    ``default_system`` (the project setting) replaces *Default* on the
    sources. Elements in or out of service are all included (see :meth:`EarthModel.in_service_view`)."""
    model = EarthModel()
    elements = network.base_elements
    listed = getattr(network.project, 'earth_networks', None) or {}
    listed_links = getattr(network.project, 'earth_links', None) or {}

    def listed_network(uid, owner):
        record = listed[uid]
        return model.add_network(EarthNetwork(uid, record['name'], record['r_earth'], record.get('basis', BASIS_ENTERED),
                                              record.get('notes', ''), owner=owner))

    # Step 1: busbar electrodes
    for gnode, ekeys in network.topology.busbars_by_node().items():
        for ekey in ekeys:
            uid = _network_value(elements[ekey], BUSBAR_NETWORK_CODE, listed)
            if uid and listed_network(uid, ekey):
                model.connect(uid, BODY, gnode, ekey)

    # Step 2: source windings: neutral and protective conductors at the node
    for gnode, ekey, suffix in network.source_windings():
        element = elements[ekey]
        fields = element.fields
        if element.code == 'element_grid':
            _grid_connections(model, element, ekey, gnode, listed)
            continue
        isolated = fields.get('neutral_earthing' + suffix, {}).get('value') == constants.NEUTRAL_ISOLATED
        neutral = None if isolated else _network_value(element, 'neutral_network' + suffix, listed)
        pe = pe_network_of(element, suffix, listed, default_system)
        if neutral and listed_network(neutral, ekey):
            model.connect(neutral, NEUTRAL, gnode, ekey, suffix)
        if pe and listed_network(pe, ekey):
            model.connect(pe, BODY, gnode, ekey, suffix)

    # Step 3: the HV earth of two-winding transformers is on their body
    # network. Three-winding transformers have none at their HV node (C07).
    for ekey, element in sorted(elements.items()):
        gnodes = network.element_nodes(ekey)
        if element.code == 'element_transformer' and len(gnodes) == 2:
            body = _network_value(element, 'body_network', listed)
            if body and listed_network(body, ekey):
                model.connect(body, BODY, gnodes[0], ekey)

    # Step 4: links between listed networks (a network that only a link
    # reaches is added too)
    for uid, record in sorted(listed_links.items()):
        if record['a'] in listed and record['b'] in listed:
            listed_network(record['a'], None)
            listed_network(record['b'], None)
            model.links.append(EarthLink(uid, record['a'], record['b'], complex(record['r_ohm'], record['x_ohm'])))

    # Step 5: networks coupled through the soil (ADR 0081), as far as they are in
    # the model: one that nothing is connected to leads no current into the soil
    couplings = getattr(network.project, 'soil_couplings', None)
    if couplings is not None:
        model.couplings = [SoilCoupling(uids, r) for uids, r in couplings()]
        model.couplings = model.couplings_between(model.networks)
    return model


def _grid_connections(model, element, ekey, gnode, listed):
    """A grid's neutral earth: the network named by ``neutral_network`` (RB),
    with the return layer at its node on it too (ADR 0066 decision 1).

    The grid bus stands for the utility substation, where the frame and the
    source neutral share one earth. So the exposed parts and protective
    conductors at the bus join the grid's neutral earth whatever earthing
    system the grid declares: whether an installation further down is TN or
    TT follows only from each line's return conductor option and the
    electrodes downstream. An isolated neutral has no connection.

    The connections count in the grid's own zone only (``local``, C20): for
    faults in other zones the supply neutral is earthed at its own source.
    Without this, a transformer drawn right at the grid bus would have its
    substation earth tied to the grid's (often ideal) earth for LV faults
    too, and the LV touch voltage checks would pass on an earth that exists
    only because the supply line is not drawn (owner, 2026-12-23)."""
    fields = element.fields
    if fields['neutral_earthing']['value'] == constants.NEUTRAL_ISOLATED:
        return
    uid = _network_value(element, 'neutral_network', listed)
    if not uid:
        return   # earthed neutral on no network: rules check warning
    # The network the user named, like every other element: an electrode on
    # the same network is the same body of earth and counts once
    model.add_network(EarthNetwork(uid, listed[uid]['name'], listed[uid]['r_earth'],
                                   listed[uid].get('basis', BASIS_ENTERED), listed[uid].get('notes', ''), owner=ekey))
    model.connect(uid, NEUTRAL, gnode, ekey, local=True)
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


def electrode_entries(earth_model):
    """``{gnode: [ekey, ...]}``: the elements with an earth electrode entry
    (a resistance, not an ideal earth) at each node: busbar electrodes,
    source neutral earths RE or RB, and the substation earth RE of a
    transformer at its HV node. Each element counts once per earth network
    it is on at the node (:meth:`EarthModel.entries`, ADR 0047).

    ``earth_model`` is the one of the analysis
    (:attr:`ReturnPathModel.earth_model`): it has the elements in service
    only, and the project's default earthing system on the sources."""
    results = dict()
    for gnode, entries in earth_model.entries().items():
        for ekey, r in entries:
            if r:
                results.setdefault(gnode, []).append(ekey)
    return results
