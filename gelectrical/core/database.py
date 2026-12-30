#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# database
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

"""Equipment database helpers (no GUI imports).

``data`` columns of the CSV libraries (``pcurve_l``, ``pcurve_g``) hold a
reference to protection curve files written as a Python tuple literal:
``('mcb_lnt', '', 'lnt_mcb_b.json')`` = (sub directory, curve data CSV or
empty, parameters JSON). The reference is parsed with ``ast.literal_eval``
and validated instead of ``eval`` (ADR 0011).
"""

import ast
import math
import posixpath


class DatabaseReferenceError(ValueError):
    """A database file reference is malformed or unsafe"""


def _check_part(part, value, allow_empty):
    if not isinstance(part, str):
        raise DatabaseReferenceError('Database reference parts must be text: %r' % (value,))
    if not part:
        if allow_empty:
            return
        raise DatabaseReferenceError('Empty file name in database reference: %r' % (value,))
    normalized = part.replace('\\', '/')
    if (normalized.startswith('/') or ':' in normalized
            or '..' in normalized.split('/')):
        raise DatabaseReferenceError('Database reference must stay inside the library: %r' % (value,))
    if posixpath.normpath(normalized) != normalized.rstrip('/'):
        raise DatabaseReferenceError('Database reference is not a plain path: %r' % (value,))


def parse_data_reference(value):
    """Parse ``"('subdir', 'data.csv', 'params.json')"`` into a 3-tuple of
    relative paths. Raises :class:`DatabaseReferenceError`."""
    try:
        parsed = ast.literal_eval(value.strip()) if isinstance(value, str) else value
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        raise DatabaseReferenceError('Invalid database reference: %r' % (value,)) from None
    if not isinstance(parsed, (tuple, list)) or len(parsed) != 3:
        raise DatabaseReferenceError('Database reference must have three parts: %r' % (value,))
    subdir, data_filename, params_filename = parsed
    _check_part(subdir, value, allow_empty=True)
    _check_part(data_filename, value, allow_empty=True)
    _check_part(params_filename, value, allow_empty=False)
    return subdir, data_filename, params_filename


def load_database(data_path):
    """Read a ``;``-separated equipment library CSV into
    ``{category: {item_name: {field_code: text}}}`` (insertion order kept).
    Moved from the GTK database dialog (M4)."""
    import csv
    data = dict()
    with open(data_path, encoding='utf-8') as csv_file:
        csv_reader = csv.DictReader(csv_file, delimiter=';')
        for row in csv_reader:
            item_name = row['item_name']
            item_category = row['item_category']
            if item_category in data:
                category_dict = data[item_category]
            else:
                category_dict = dict()
                data[item_category] = category_dict
            row.pop('item_category')
            row.pop('item_name')
            category_dict[item_name] = row
    return data


class LibraryItem(dict):
    """Values of a library item, with the folders to search for the curve and
    graph files it names"""
    folders = ()


def load_library(data_path):
    """Equipment library at ``data_path`` (from ``core.paths.open_library``)
    together with the file of the same name in the user library, in the form
    of :func:`load_database`.

    User items are added to the bundled ones. A user item with the category
    and name of a bundled item takes its place, with all its values. The files
    that a user item names are searched next to the user file and then in the
    bundled library, so a row copied from the bundled file keeps its curve."""
    import os
    from .paths import user_library_file
    paths = [data_path]
    user_path = user_library_file(os.path.basename(data_path))
    if user_path and os.path.abspath(user_path) != os.path.abspath(data_path):
        paths.append(user_path)
    merged = {}
    folders = ()
    for path in paths:
        folders = (os.path.dirname(path),) + folders
        for category, items in load_database(path).items():
            for name, values in items.items():
                item = LibraryItem(values)
                item.folders = folders
                merged.setdefault(category, {})[name] = item
    return merged


# Columns that inform the reader and are not fields of an element: where the
# values of the row come from (standard and table, or maker, catalogue and
# edition), and data of transformers that no calculation uses: the K-factor
# rating (UL 1561, 1 = none), what 1.0 of a load profile stands for, and of isolating transformers the largest inrush
# current (times the rated current) and the leakage current (mA), and the
# laying methods that suit a cable, the usual one first.
# Shown with the item, never applied to the element. Only the laying methods
# have an effect: a cable laid in another way gets the first of them
# (LTCableIEC.values_after_change).
METADATA_COLUMNS = ('source', 'basis', 'k_factor_rated', 'inrush_ratio', 'leakage_ma', 'laying_methods')

# Column 'basis' of a load profile: what its value 1.0 stands for, and how to
# enter the load. The power of a load in each hour of a time series is
# rated power x DF x profile, so DF must not repeat what the profile includes.
LOAD_PROFILE_BASIS = {
    'Connected load': '1.0 is the connected load. Enter the connected load as rated power and keep DF at 1: '
                      'the profile already includes the demand factor.',
    'Design equipment load': '1.0 is the design load of the equipment, usually less than the sum of the nameplate '
                             'ratings. Enter the design load as rated power and keep DF at 1.',
    'Running hours': '1.0 means that the fans run. Use it for fans. It does not show how the load of a chiller or '
                     'air conditioner changes over the day.',
    'Peak demand': '1.0 is the peak demand of many buildings or homes together, or of one whole building. Enter the '
                   'maximum demand as rated power and keep DF at 1, or enter the connected load and set DF to '
                   'maximum demand ÷ connected load.',
    'Panel rating': '1.0 is the installed panel capacity (kWp), not the rating of the inverter. Enter the panel '
                    'capacity as rated power.',
}

TRUE_TEXTS = ('true', 'yes', '1')
FALSE_TEXTS = ('false', 'no', '0', '')


def parse_bool(value):
    """Truth value of a library cell. ``bool('False')`` is True, so the text
    itself is read: true/yes/1 or false/no/0/empty, in any case. Raises
    ``ValueError`` for other texts."""
    if isinstance(value, bool):
        return value
    text = str(value if value is not None else '').strip().lower()
    if text in TRUE_TEXTS:
        return True
    if text in FALSE_TEXTS:
        return False
    raise ValueError('Not a yes/no value: %r' % (value,))


def parse_number(value, data_type='float'):
    """Number of a library cell. An empty cell means that the library has no
    value: it gives 0, so that a value of the item chosen before does not
    stay in the element. Raises ``ValueError`` for text that is not a finite
    number, and for a fraction where ``data_type`` is ``int``."""
    text = str(value if value is not None else '').strip()
    if not text:
        return 0
    number = float(text)
    if not math.isfinite(number):
        raise ValueError('Not a finite number: %r' % (value,))
    if data_type == 'int':
        if number != int(number):
            raise ValueError('Not a whole number: %r' % (value,))
        return int(number)
    return number


def is_bundled(path):
    """True if a file belongs to the library supplied with the application"""
    import os
    from .paths import abs_path
    folder = os.path.realpath(abs_path('database'))
    return os.path.realpath(path).startswith(folder + os.sep)


def validate_database_item(fields, item, data_path):
    """Convert the text values of a library ``item`` to field values using
    the field types of ``fields``; returns ``{field_code: value}``.

    ``int``, ``float`` and ``bool`` cells that cannot be read are logged as
    errors and give 0 or False; an empty cell gives 0 or False without a log
    entry (see :func:`parse_number`, :func:`parse_bool`). ``graph`` values
    name a JSON file next to the library, ``data`` values are protection curve
    references (:func:`parse_data_reference`). Unreadable references give
    ``None`` and are logged. Columns of :data:`METADATA_COLUMNS` are left out.
    Other codes missing from ``fields`` raise ``KeyError``. The files of an item
    from :func:`load_library` are searched in the folders of the item, others
    next to ``data_path``."""
    import json, logging, os
    import numpy as np
    log = logging.getLogger(__name__)
    folders = getattr(item, 'folders', ()) or (os.path.dirname(data_path),)

    def find(*parts):
        # The first folder that has the file; the last one names it in the error
        paths = [os.path.normpath(os.path.join(folder, *parts)) for folder in folders]
        return next((path for path in paths if os.path.isfile(path)), paths[-1])

    validated_dict = dict()
    for code, value in item.items():
        if code in METADATA_COLUMNS:
            continue
        data_type = fields[code]['type']
        if data_type in ('int', 'float'):
            try:
                validated = parse_number(value, data_type)
            except ValueError as exc:
                validated = 0
                log.error('validate_database_item - %s of %s set to 0: %s',
                          code, os.path.basename(data_path), exc)
        elif data_type == 'bool':
            try:
                validated = parse_bool(value)
            except ValueError as exc:
                validated = False
                log.error('validate_database_item - %s of %s set to False: %s',
                          code, os.path.basename(data_path), exc)
        elif data_type == 'graph':
            try:
                valuepath = find(value)
                with open(valuepath, 'r', encoding='utf-8') as fileobj:
                    validated = json.load(fileobj)
            except:
                validated = None
                log.exception('validate_database_item - validation failure while reading graph field')
        elif data_type == 'data':
            try:
                if value:
                    (subdir, data_filename, params_filename) = parse_data_reference(value)
                    valuepath_params = find(subdir, params_filename)
                    with open(valuepath_params, 'r', encoding='utf-8') as fp:
                        data_struct = json.load(fp)
                    # A malformed let-through block (ADR 0059) is left out
                    # and logged: the checks then use the curves alone
                    if isinstance(data_struct, dict) and 'let_through' in data_struct:
                        from ..model.shortcircuitdata import validate_let_through
                        errors = validate_let_through(data_struct['let_through'])
                        if errors:
                            log.error('validate_database_item - let-through data of %s left out: %s',
                                      params_filename, '; '.join(errors))
                            del data_struct['let_through']
                    # The file name says which device this is. The selectivity
                    # tables of the makers look it up (ADR 0079). A file of the
                    # user library may have the same name for another device,
                    # so only bundled files give it.
                    data_struct.pop('library', None)
                    files = [params_filename] + ([data_filename] if data_filename else [])
                    if code == 'pcurve_l' and all(is_bundled(find(subdir, name)) for name in files):
                        data_struct['library'] = posixpath.join(subdir, files[-1])
                    validated = data_struct
                    if data_filename:
                        valuepath = find(subdir, data_filename)
                        data = np.loadtxt(valuepath, delimiter=',')
                        curve_u = []
                        curve_l = []
                        for row in data:
                            curve_u.append(('point', str(row[0])+'*f.In', str(row[1])))
                            curve_l.append(('point', str(row[2])+'*f.In', str(row[3])))
                        validated['data']['curve_u'] = curve_u
                        validated['data']['curve_l'] = curve_l
                else:
                    validated = None
            except:
                validated = None
                log.exception('validate_database_item - validation failure while reading data field')
        else:
            validated = value
        validated_dict[code] = validated
    return validated_dict
