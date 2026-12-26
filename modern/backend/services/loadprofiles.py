# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Load profiles of the project (one undo entry per change, as the legacy
editor). Profile format: ``{uid: [title, [graph model, ...]]}`` with graph
models ``{"mode", "title", "xval": [...], "yval": [...]}``."""

import copy
import math
import numbers

from gelectrical.core import constants
from gelectrical.core.database import LOAD_PROFILE_BASIS, load_library, validate_database_item
from gelectrical.core.fields import loadprofile_blank_fields
from gelectrical.core.paths import open_library

from ..protocol import FILE_ERROR, ServiceError, json_safe, invalid, validation
from ..registry import query, command

MAX_PROFILES = 500
MAX_POINTS = 10_000


def _check_series(values, field):
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_POINTS:
        raise invalid('Expected a list of numbers', field=field)
    for value in values:
        if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value):
            raise invalid('Expected finite numbers', field=field)


def validate_profiles(profiles):
    if not isinstance(profiles, dict) or not profiles or len(profiles) > MAX_PROFILES:
        raise invalid('Expected an object of load profiles', field='profiles')
    for key, profile in profiles.items():
        field = 'profiles.' + key
        if not key or not isinstance(profile, list) or len(profile) != 2 or not isinstance(profile[0], str):
            raise invalid('Expected [title, graphs]', field=field)
        graphs = profile[1]
        if not isinstance(graphs, list) or not graphs:
            raise invalid('Expected a list of graphs', field=field)
        for graph in graphs:
            if not isinstance(graph, dict) or 'xval' not in graph or 'yval' not in graph:
                raise invalid('Expected graphs with xval and yval', field=field)
            _check_series(graph['xval'], field)
            _check_series(graph['yval'], field)
            if len(graph['xval']) != len(graph['yval']):
                raise validation('xval and yval must have the same length', field=field)
    return copy.deepcopy(profiles)


@query('loadprofiles.get')
def get(ctx):
    """Load profiles of the project"""
    return json_safe(ctx.project.loadprofiles)


@command('loadprofiles.set', label='Update load profiles')
def set_profiles(ctx, profiles):
    """Replace all load profiles"""
    profiles = validate_profiles(profiles)
    ctx.project.modify_loadprofiles(profiles)
    for drawing_model in ctx.project.drawing_models:
        for element in drawing_model.elements:
            if 'load_profile' in element.fields:
                element.fields['load_profile']['selection_list'] = ctx.project.loadprofiles
    return json_safe(ctx.project.loadprofiles)


@query('loadprofiles.library')
def library(ctx):
    """Load profiles of the equipment library (``load_profiles.csv``, with
    those of the user library) as ``[{category, item, profile: [title, graphs], basis, basis_help, source}]``. ``profile`` has the
    form the legacy editor adds; ``basis`` says what the value 1.0 stands for (empty when not known)"""
    path = open_library('load_profiles.csv')
    if not path:
        return []
    try:
        data = load_library(path)
    except (OSError, KeyError, ValueError) as exc:
        raise ServiceError(FILE_ERROR, 'Load profile library could not be read: %s' % exc) from None
    out = []
    for category, items in data.items():
        for name, values in items.items():
            try:
                item = validate_database_item(loadprofile_blank_fields, values, path)
            except KeyError:
                continue
            title, subtitle = item.get('name', ''), item.get('name1', '')
            if title == '' or subtitle == '':
                continue
            xval = list(range(0, 24))
            yval = [item.get(str(x), 0) for x in xval]
            basis = values.get('basis') or ''
            out.append({'category': category, 'item': name, 'basis': basis,
                        'basis_help': LOAD_PROFILE_BASIS.get(basis, ''), 'source': values.get('source') or '',
                        'profile': [title, [{'mode': constants.GRAPH_DATATYPE_PROFILE, 'title': subtitle,
                                             'xval': xval, 'yval': yval}]]})
    return json_safe(out)
