# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Earth networks of the project (ADR 0047): the list of earth electrodes
that element fields connect to. One command replaces the list, as for load
profiles, and is one undo entry.

Network format: ``{"uid", "name", "r_earth", "basis", "notes"}``.
``r_earth`` is the resistance to remote earth in Ohm; 0 is an ideal earth.
A new network has no ``uid``; the project gives it one."""

import math
import numbers

from gelectrical.core import constants
from gelectrical.model import earthnetworks

from ..protocol import json_safe, invalid
from ..registry import query, command

MAX_NETWORKS = 1000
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
        networks[uid] = earthnetworks.network_record(name.strip(), float(r_earth), notes=notes)
    return networks


@command('earthnetworks.set', label='Update earth networks')
def set_networks(ctx, networks):
    """Replace the earth network list. Element connections to a network
    that is left out are cleared (set to none)."""
    networks = validate_networks(networks, ctx.project.earth_networks)
    for drawing_model in ctx.project.drawing_models:
        for element in drawing_model.elements:
            for code in earthnetworks.network_field_codes(element):
                if element.fields[code]['value'] and element.fields[code]['value'] not in networks:
                    element.set_text_field_value(code, constants.EARTH_NETWORK_NONE)
    ctx.project.modify_earth_networks(networks)
    return _listing(ctx.project)
