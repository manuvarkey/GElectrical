# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Earth networks of the project (ADR 0047): the list of earth electrodes
that element fields connect to. One command replaces the list, as for load
profiles, and is one undo entry.

Network format: ``{"uid", "name", "r_earth", "basis", "notes"}``.
``r_earth`` is the resistance to remote earth in Ohm; 0 is an ideal earth.
A new network has no ``uid``; the project gives it one.

Earth links (phase 3c) join two networks through an impedance: ``{"uid",
"name", "a", "b", "r_ohm", "x_ohm", "notes"}``, with ``a`` and ``b``
network uids. They are sent with the networks, so one command changes
both."""

import math
import numbers

from gelectrical.core import constants
from gelectrical.model import earthnetworks
from gelectrical.core import style
from gelectrical.model.earthing import EarthingModel
from gelectrical.model.networkmodel import NetworkModel
from gelectrical.symbols.text import POINTS_TO_UNITS

from ..protocol import json_safe, invalid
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
    return json_safe([dict(item, members=members.get(item['uid'], []))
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
        networks[uid] = earthnetworks.network_record(name.strip(), r_earth, notes=notes)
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


@command('earthnetworks.set', label='Update earth networks')
def set_networks(ctx, networks, links=None):
    """Replace the earth network list and, if given, the earth link list.
    Element connections to a network that is left out are cleared (set to
    none), and so are links to it."""
    project = ctx.project
    listed = validate_networks(networks, project.earth_networks)
    earth_links = None if links is None else validate_links(links, listed, project.earth_links)
    project.modify_earth_networks(listed, earth_links)
    return _listing(project)


# Connection point of each network field, as shown on the overlay marks:
# neutral earth, body earth (substation earth RE, generator frame), busbar
POINT_OF_FIELD = {'neutral_network': 'neutral', 'body_network': 'body', 'earth_network': 'busbar',
                  'return_network': 'return'}
# Standard designation of each point (IEC 60364-4-44 442): RB the system
# (neutral) earth, RE the substation earth, RA the earth of the exposed
# parts of an LV installation. A busbar above 1 kV is on a substation earth (RE).
# The LV return earth of a transformer (ADR 0066) is where the LV protective
# conductors (PE) are earthed.
DESIGNATION = {'neutral': 'RB', 'body': 'RE', 'return': 'PE'}
# Rated voltage field of each winding of a source, in node order
WINDING_VOLTAGE_CODES = {'element_transformer': ('vn_hv_kv', 'vn_lv_kv'),
                         'element_transformer3w': ('vn_hv_kv', 'vn_mv_kv', 'vn_lv_kv')}
OPEN_ENDS = {constants.RETURN_SOURCE_END: ('load',), constants.RETURN_LOAD_END: ('source',),
             constants.RETURN_NOT_CONNECTED: ('source', 'load')}


def _zone_voltage(networkmodel, earthing, gnode):
    """Rated voltage (kV) of the earthing zone of ``gnode``, from the rated
    voltage of a source winding of the zone; None if the zone has no source
    or the windings differ. No analysis is needed."""
    index = earthing.node_zone.get(gnode)
    if index is None:
        return None
    voltages = set()
    for anchor in earthing.zones[index]['anchors']:
        element = networkmodel.base_elements[anchor.ekey]
        codes = WINDING_VOLTAGE_CODES.get(element.code, ('vn_kv',))
        nodes = networkmodel.element_nodes(anchor.ekey)
        code = codes[nodes.index(anchor.node)] if len(codes) > 1 and anchor.node in nodes else codes[-1]
        value = element.fields.get(code, {}).get('value')
        if isinstance(value, (int, float)):
            voltages.add(float(value))
    return voltages.pop() if len(voltages) == 1 else None


def _busbar_designation(networkmodel, earthing, ekey):
    """RA for a busbar up to 1 kV, RE above; None if its voltage is not known"""
    gnodes = networkmodel.element_nodes(ekey)
    kv = _zone_voltage(networkmodel, earthing, gnodes[0]) if gnodes else None
    if kv is None:
        return None
    return 'RA' if kv <= constants.LV_LIMIT_KV else 'RE'


def _open_ends(networkmodel, ekey, element):
    """Positions ``[[x, y], ...]`` of the return conductor ends of a line that
    are not connected (ADR 0046), on the line's own sheet. The source end is
    the end towards the supply; a line that is not supplied gets no marks,
    since its source end is not known."""
    field = element.fields.get('return_conductor')
    if not field or field.get('status_enable') is False or field['value'] not in OPEN_ENDS:
        return []
    gnodes = networkmodel.element_nodes(ekey)
    if len(gnodes) != 2:
        return []
    try:
        upstream = networkmodel.topology.nodes_above(ekey) & set(gnodes)
    except Exception:   # no path to a source: the source end is not known
        return []
    if len(upstream) != 1:
        return []
    source_index = gnodes.index(min(upstream))
    # Step 1: global position of each end, in the same order as the nodes
    positions = []
    for _p0, ports in element.get_nodes(str(ekey)):
        port = ports[0]
        positions.append(list(port) if len(port) == 2 else None)
    # Step 2: the ends that are not connected
    ends = {'source': source_index, 'load': 1 - source_index}
    return [positions[ends[end]] for end in OPEN_ENDS[field['value']] if positions[ends[end]] is not None]


@query('earthnetworks.overlay')
def overlay(ctx):
    """Earth networks for the earthing overlay (ADR 0047 §7), from the
    inputs, with the worst earth potential rise of the last analysis.

    Returns ``networks`` (the list with their members),
    ``marks`` (per element uid, the connection points, their standard
    designation RB, RE or RA, None if not known, and the network each is
    on), ``open_ends`` (per line uid, the positions on the line's sheet of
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
    # Step 2: connection marks of each element (fields that are in use only)
    marks = {}
    for ekey, element in sorted(networkmodel.base_elements.items()):
        uid = getattr(element, 'uid', None)
        for code in earthnetworks.network_field_codes(element):
            field = element.fields[code]
            network = field['value']
            if not network or network not in listed or field.get('status_enable') is False:
                continue
            # Three-winding transformers: '_mv'/'_lv' name the winding
            base, winding = (code[:-3], code[-2:]) if code.endswith(('_mv', '_lv')) else (code, '')
            point = POINT_OF_FIELD[base]
            designation = (_busbar_designation(networkmodel, earthing, ekey) if point == 'busbar'
                           else DESIGNATION[point])
            marks.setdefault(uid, []).append({'point': point, 'designation': designation, 'winding': winding,
                                              'network': network})
    # Step 3: open return conductor ends of the lines
    open_ends = {}
    for ekey, element in sorted(networkmodel.base_elements.items()):
        if element.code not in constants.LINE_ELEMENT_CODES:
            continue
        positions = _open_ends(networkmodel, ekey, element)
        if positions:
            open_ends[getattr(element, 'uid', None)] = positions
    # Badge text is the size of the element text (Drawing Font setting); points to
    # drawing units as the element labels do, so it zooms with the drawing
    font_size = style.SCHEM_FONT_SIZE*POINTS_TO_UNITS
    # Step 4: worst earth potential rise of each network, from the last
    # completed analysis (it needs the short circuit results)
    state = ctx.session.analysis
    epr = None
    if state is not None and state.result is not None and state.result.completed:
        epr = {'values': {uid: value for uid, value in state.network_epr.items() if uid in listed},
               'stale': state.revision != ctx.session.revision}
    return json_safe({'networks': networks, 'marks': marks, 'open_ends': open_ends, 'font_size': font_size,
                      'epr': epr})
