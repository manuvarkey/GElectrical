# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Earth networks of the project (ADR 0047): the list of earth electrodes
that element fields connect to. One command replaces the list, as for load
profiles, and is one undo entry.

Network format: ``{"uid", "name", "r_earth", "basis", "notes"}``.
A network in a layout of the earthing design (ADR 0080) is locked: its
resistance is worked out there, and it cannot be removed. ``get`` tells the
layout in ``layout``.
``r_earth`` is the resistance to remote earth in Ohm; 0 is an ideal earth.
A new network has no ``uid``; the project gives it one.

Earth links (phase 3c) join two networks through an impedance: ``{"uid",
"name", "a", "b", "r_ohm", "x_ohm", "notes"}``, with ``a`` and ``b``
network uids. They are sent with the networks, so one command changes
both."""

import math
import numbers

from gelectrical.design.earthing import layout as earthing_layouts
from gelectrical.design.registry import coupled_pairs
from gelectrical.model import earthnetworks, earthnetworkview
from gelectrical.model.earthing import EarthingModel
from gelectrical.model.networkmodel import NetworkModel
from gelectrical.symbols.earthing import network_badges
from gelectrical.symbols.overlay import badge_font_size

from ..protocol import json_safe, invalid, validation
from ..registry import query, command

MAX_NETWORKS = 1000
MAX_LINKS = 1000
MAX_NAME = 100
MAX_NOTES = 2000


def _members(project):
    """``{uid: [element uid, ...]}``: elements connected to each network"""
    members = {}
    for drawing_model in project.drawing_models:
        for element in drawing_model.elements:
            for code in earthnetworks.network_field_codes(element):
                uid = element.fields[code]['value']
                if uid and getattr(element, 'uid', None) not in members.setdefault(uid, []):
                    members[uid].append(getattr(element, 'uid', None))
    return members


def _listing(project):
    members = _members(project)
    locked = {uid: {'uid': layout['uid'], 'name': layout['values']['name'],
                    'current': earthing_layouts.is_current(project, layout)}
              for uid, layout in earthing_layouts.locked_networks(project).items()}
    return json_safe([dict(item, members=members.get(item['uid'], []), layout=locked.get(item['uid']))
                      for item in earthnetworks.stored_networks(project.earth_networks)])


@query('earthnetworks.get')
def get(ctx):
    """Earth networks of the project, each with the elements connected to it"""
    return _listing(ctx.project)


def validate_networks(items, current):
    """``{uid: record}`` from the list sent by the client. Entries keep their
    uid if it is listed in ``current``; new entries (no uid) get one."""
    if not isinstance(items, list) or len(items) > MAX_NETWORKS:
        raise invalid('Expected a list of at most %d earth networks' % MAX_NETWORKS, field='networks')
    networks = {}
    for index, item in enumerate(items):
        path = 'networks[%d]' % index
        if not isinstance(item, dict):
            raise invalid('Expected an object', field=path)
        name = item.get('name')
        if not isinstance(name, str) or not name.strip() or len(name) > MAX_NAME:
            raise invalid('Name must be text of 1 to %d characters' % MAX_NAME, field=path + '.name')
        r_earth = item.get('r_earth', 0)
        if (isinstance(r_earth, bool) or not isinstance(r_earth, numbers.Real) or not math.isfinite(r_earth)
                or r_earth < 0):
            raise invalid('Resistance must be a number of 0 or more (0: ideal earth)', field=path + '.r_earth')
        notes = item.get('notes', '')
        if not isinstance(notes, str) or len(notes) > MAX_NOTES:
            raise invalid('Notes must be text of at most %d characters' % MAX_NOTES, field=path + '.notes')
        uid = item.get('uid')
        if uid is not None:
            if uid not in current or uid in networks:
                raise invalid('Unknown or repeated earth network %r' % uid, field=path + '.uid')
        else:
            # Numbered after the current and the new networks, never reused
            uid = earthnetworks.next_uid({**current, **networks})
        # The basis says where the resistance comes from; it holds as long as the value does
        known = current.get(uid)
        basis = known['basis'] if known and known['r_earth'] == r_earth else earthnetworks.BASIS_ENTERED
        networks[uid] = earthnetworks.network_record(name.strip(), r_earth, basis, notes)
    return networks


def _number(item, key, path, message):
    value = item.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value) or value < 0:
        raise invalid(message, field=path + '.' + key)
    return float(value)


def validate_links(items, networks, current):
    """``{uid: record}`` of the earth links sent by the client. ``networks``
    is the new network list: each link must join two different networks of
    it. Links keep their uid if it is listed in ``current``; new ones get
    one."""
    if not isinstance(items, list) or len(items) > MAX_LINKS:
        raise invalid('Expected a list of at most %d earth links' % MAX_LINKS, field='links')
    links = {}
    for index, item in enumerate(items):
        path = 'links[%d]' % index
        if not isinstance(item, dict):
            raise invalid('Expected an object', field=path)
        for key in ('a', 'b'):
            if item.get(key) not in networks:
                raise invalid('Choose an earth network of the list', field=path + '.' + key)
        if item['a'] == item['b']:
            raise invalid('A link joins two different earth networks', field=path + '.b')
        r_ohm = _number(item, 'r_ohm', path, 'Resistance must be a number of 0 or more')
        x_ohm = _number(item, 'x_ohm', path, 'Reactance must be a number of 0 or more')
        if not r_ohm and not x_ohm:
            raise invalid('A link needs an impedance. To join two networks without one, use one network',
                          field=path + '.r_ohm')
        name, notes = item.get('name', ''), item.get('notes', '')
        if not isinstance(name, str) or len(name) > MAX_NAME:
            raise invalid('Name must be text of at most %d characters' % MAX_NAME, field=path + '.name')
        if not isinstance(notes, str) or len(notes) > MAX_NOTES:
            raise invalid('Notes must be text of at most %d characters' % MAX_NOTES, field=path + '.notes')
        uid = item.get('uid')
        if uid is not None:
            if uid not in current or uid in links:
                raise invalid('Unknown or repeated earth link %r' % uid, field=path + '.uid')
        else:
            uid = earthnetworks.next_link_uid({**current, **links})
        links[uid] = earthnetworks.link_record(item['a'], item['b'], r_ohm, x_ohm, name.strip(), notes)
    return links


@query('earthnetworks.links')
def get_links(ctx):
    """Earth links between the networks of the project (conductors that
    belong to no line)"""
    return json_safe(earthnetworks.stored_links(ctx.project.earth_links))


@query('earthnetworks.couplings')
def get_couplings(ctx):
    """Pairs of earth networks that act on each other through the soil, from the earthing layouts (read only):
    ``[{a, b, r_ohm, layout}]`` with the transfer resistance and the name of the layout. The network analysis uses
    them (ADR 0081)"""
    layout_of = earthing_layouts.locked_networks(ctx.project)
    return json_safe([{'a': a, 'b': b, 'r_ohm': r_ohm, 'layout': layout_of[a]['values']['name']}
                      for a, b, r_ohm in coupled_pairs(ctx.project)])


@command('earthnetworks.set', label='Update earth networks')
def set_networks(ctx, networks, links=None):
    """Replace the earth network list and, if given, the earth link list.
    Element connections to a network that is left out are cleared (set to
    none), and so are links to it."""
    project = ctx.project
    listed = validate_networks(networks, project.earth_networks)
    # Networks of an earthing layout are locked
    for uid, layout in earthing_layouts.locked_networks(project).items():
        current = project.earth_networks[uid]
        where = 'the earthing layout %s' % layout['values']['name']
        if uid not in listed:
            raise validation('%s is used in %s. Take it out of the layout before you delete it'
                             % (current['name'], where), field='networks')
        if listed[uid]['r_earth'] != current['r_earth']:
            raise validation('The resistance of %s is worked out in %s' % (current['name'], where), field='networks')
    earth_links = None if links is None else validate_links(links, listed, project.earth_links)
    project.modify_earth_networks(listed, earth_links)
    return _listing(project)


@query('earthnetworks.overlay')
def overlay(ctx):
    """Earth networks for the earthing overlay (ADR 0047 §7), from the
    inputs, with the worst earth potential rise of the last analysis.

    Returns ``networks`` (the list with their members),
    ``marks`` (per element uid, the connection points, their standard
    designation RB, RE, RA or PE, None if not known, the network each is
    on, and its badge: ``label``, ``box`` on the sheet and ``tag_width``), ``open_ends`` (per line uid, the positions on the line's sheet of
    return conductor ends that are not connected), ``font_size``, the
    size of the element text (Drawing Font setting, drawing units), for the
    badges, and ``epr`` (C29): the worst earth potential rise (V) of each
    network from the last completed analysis, ``{"values": {uid: V},
    "stale": bool}``, or None without one. Stale values were worked out
    before the last change to the project."""
    project = ctx.project
    networks = _listing(project)
    listed = {item['uid'] for item in networks}
    # Step 1: the topology and earthing zones (for the busbar voltages)
    networkmodel = NetworkModel(project)
    networkmodel.setup_base_elements()
    networkmodel.setup_global_nodes()
    networkmodel.build_graph_model()
    earthing = EarthingModel(networkmodel, project.get_project_fields(full=True))
    # Step 2: connection marks of each element and open return conductor ends
    # (worked out in the engine, as the report shows them too)
    def uid_of(ekey):
        return getattr(networkmodel.base_elements[ekey], 'uid', None)

    marks = {}
    names = {item['uid']: item['name'] for item in networks}
    for badge in network_badges(networkmodel, earthnetworkview.connections(networkmodel, earthing, listed), names):
        item, place = badge.connection, badge.place
        marks.setdefault(uid_of(item.ekey), []).append(
            {'point': item.point, 'designation': item.designation, 'winding': item.winding, 'network': item.network,
             'label': badge.label, 'box': [place.x, place.y, place.width, place.height], 'tag_width': badge.tag_width})
    open_ends = {uid_of(ekey): [position for _end, position in ends]
                 for ekey, ends in earthnetworkview.open_ends(networkmodel).items()}
    # Badge text is the size of the element text (Drawing Font setting); points to
    # drawing units as the element labels do, so it zooms with the drawing
    font_size = badge_font_size()
    # Step 3: worst earth potential rise of each network, from the last
    # completed analysis (it needs the short circuit results)
    state = ctx.session.analysis
    epr = None
    if state is not None and state.result is not None and state.result.completed:
        epr = {'values': {uid: value for uid, value in state.network_epr.items() if uid in listed},
               'stale': state.revision != ctx.session.revision}
    return json_safe({'networks': networks, 'marks': marks, 'open_ends': open_ends, 'font_size': font_size,
                      'epr': epr})
