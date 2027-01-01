# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Equipment library: catalogue of an element's database, item values and
applying an item to the element (legacy *Load values from database*)"""

import copy
import os
import re

from gelectrical.core.database import load_library, validate_database_item
from gelectrical.core.undoable import get_undoable_set_field, get_undoable_set_field_multiple, group

from ..protocol import ServiceError, FILE_ERROR, invalid, not_found, validation
from ..registry import query, command
from .common import find_element, find_elements, require_str, set_values_after_change


def _database(ctx, uid=None, code=None):
    """``(element, path, library)`` of the element ``uid``, or of a new element of the type ``code``"""
    if (uid is None) == (code is None):
        raise invalid('Give either uid or code', field='uid')
    if uid is not None:
        element = find_element(ctx.project, uid)[3]
    elif require_str(code, 'code', max_length=100) in ctx.project.element_models:
        element = ctx.project.element_models[code](project_settings=ctx.project.fields)
    else:
        raise not_found('Unknown element type %r' % code, field='code')
    path = getattr(element, 'database_path', None)
    if not path:
        raise not_found('Element has no equipment database', field='uid' if code is None else 'code')
    try:
        return element, path, load_library(path)
    except (OSError, KeyError, ValueError) as exc:
        raise ServiceError(FILE_ERROR, 'Equipment database could not be read: %s' % exc) from None


def _item(data, category, item):
    require_str(category, 'category', allow_empty=False, max_length=1000)
    require_str(item, 'item', allow_empty=False, max_length=1000)
    try:
        return data[category][item]
    except KeyError:
        raise not_found('Unknown database item', field='item') from None


def _word_pattern(word):
    """Finds ``word`` in a text. A word that begins with a digit is not found behind a digit or a decimal
    point: 6a is not 16A, and not 1.6A"""
    start = r'(?<![\d.])' if word[0].isdigit() else ''
    return re.compile(start + re.escape(word), re.IGNORECASE)


@query('library.catalogue')
def catalogue(ctx, uid=None, code=None, search=''):
    """Categories and item names of the database of an element (``uid``) or element type (``code``).
    ``search``: every word must be in the category or the item, in any order, without regard to capitals.
    6a does not find 16A"""
    element, path, data = _database(ctx, uid, code)
    words = [_word_pattern(word) for word in require_str(search, 'search', max_length=1000).split()]
    categories = []
    for category, items in data.items():
        names = [name for name in items if all(word.search(category + ' ' + name) for word in words)]
        if names:
            categories.append({'category': category, 'items': names})
    return {'database': os.path.basename(path), 'categories': categories}


@query('library.item')
def item(ctx, category, item, uid=None, code=None):
    """Text values of one item in the database of an element (``uid``) or element type (``code``)"""
    element, path, data = _database(ctx, uid, code)
    return {'category': category, 'item': item, 'values': dict(_item(data, category, item))}


@command('library.apply', label='Update data from database')
def apply(ctx, uid, category, item, uids=None):
    """Load the values of a database item into the element (one undo entry).
    ``uids`` applies it to several elements of the element's type at once
    (legacy multiple selection)."""
    element, path, data = _database(ctx, uid)
    values = _item(data, category, item)
    try:
        validated = validate_database_item(element.fields, values, path)
    except KeyError as exc:
        raise validation('Database column %s is not a field of the element' % exc, field='item') from None
    if uids is not None and uids != [uid]:
        elements = [entry[3] for entry in find_elements(ctx.project, uids)]
        if uid not in uids or len({e.code for e in elements}) > 1:
            raise validation('Elements must be of one type and include uid', field='uids')
        setter = get_undoable_set_field_multiple(ctx.session.stack, None, elements, copy.deepcopy(element.fields))
    else:
        elements = [element]
        setter = get_undoable_set_field(ctx.session.stack, None, element)
    with group(ctx.session, 'Update data from database'):
        for code, value in validated.items():
            setter(code, value)
        set_values_after_change(ctx, elements, validated, values)
    return {'uid': uid, 'fields': sorted(validated)}
