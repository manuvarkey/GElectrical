# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Selectivity tables of the makers (ADR 0079).

A maker tests pairs of its own devices and prints, for each pair, the fault
current up to which only the lower device opens. ``model/selectivity.py`` looks
a pair up here first, and works Is out only where there is no value.

The tables are in ``database/selectivity``. ``tables.json`` lists them::

    {"version": 1, "tables": [{
        "file": "upper_lower.csv",
        "ref": "Maker and document number",      # shown with the result
        "source": "Document, date, page",
        "un_kv": 0.4,                            # voltage of the table
        "upstream": {"curves": ["mccb_x/a.json"],  # library curve files
                     "min_settings": {"i_m": 10}},
        "downstream": {"curves": ["mcb_x/c.json"],
                       "isc_ka": 10}}]}          # breaking capacity of the series

A CSV file has the layout of the printed table: one column for each rating of
the upper device, one row for each rating of the lower one (``in_a``). A cell is
Is in kA, or ``T``: selective up to the breaking capacity of the lower device. An
empty cell means that the maker gives no value.

A device is known by the library curve file it came from
(``ProtectionModel.library``) and its rating. A device without it, such as one
of a project saved before ADR 0079, has no table until its library item is
applied again.
"""

import csv
import functools
import json
import logging
import math
import os
from dataclasses import dataclass

from ..core.paths import abs_path
from .shortcircuitdata import MATCH_TOLERANCE, select_chart

TABLES_VERSION = 1
TOTAL = 'T'
NOTE_SETTINGS = ('maker selectivity table not used: it holds only with the pickup currents of the upstream'
                 ' device at their largest setting')

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class TableLimit:
    """What the tables say of a pair. ``is_a`` is None if there is a table that
    cannot be used; ``note`` then says why."""
    is_a: float = None
    ref: str = ''
    note: str = None


def _number(text, where):
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise ValueError('%s must be a positive number' % where)
    return value


def read_cells(path):
    """``{(upper rating, lower rating): kA or 'T'}`` of a CSV file. Raises
    ``ValueError`` if it is not well formed."""
    with open(path, encoding='utf-8', newline='') as csv_file:
        rows = [row for row in csv.reader(csv_file, delimiter=';') if row]
    if not rows or rows[0][0] != 'in_a' or len(rows[0]) < 2:
        raise ValueError('The first row must be in_a and the ratings of the upstream device')
    ratings = [_number(text, 'Rating') for text in rows[0][1:]]
    cells = {}
    seen = set()
    for row in rows[1:]:
        if len(row) != len(rows[0]):
            raise ValueError('Row %s has %d cells, not %d' % (row[0], len(row), len(rows[0])))
        rating = _number(row[0], 'Rating')
        if rating in seen:
            raise ValueError('Rating %g is there twice' % rating)
        seen.add(rating)
        for up_rating, text in zip(ratings, row[1:]):
            if text:
                cells[up_rating, rating] = TOTAL if text == TOTAL else _number(text, 'Cell')
    if len(set(ratings)) != len(ratings) or not cells:
        raise ValueError('A rating is there twice, or the table is empty')
    return cells


def read_tables(folder):
    """The tables of ``folder``, checked, each with its ``cells`` and the lower
    ratings ``in_a`` it covers. Raises ``ValueError``, ``KeyError`` or
    ``OSError``."""
    with open(os.path.join(folder, 'tables.json'), encoding='utf-8') as index_file:
        index = json.load(index_file)
    if index['version'] != TABLES_VERSION:
        raise ValueError('Version of the selectivity tables must be %d' % TABLES_VERSION)
    tables = []
    for entry in index['tables']:
        up, down = entry['upstream'], entry['downstream']
        cells = read_cells(os.path.join(folder, entry['file']))
        tables.append({'file': entry['file'], 'ref': entry['ref'], 'source': entry['source'],
                       'un_kv': _number(entry['un_kv'], 'un_kv'), 'cells': cells,
                       'in_a': sorted({in_a for _up, in_a in cells}),
                       'up_curves': frozenset(up['curves']), 'min_settings': dict(up.get('min_settings') or {}),
                       'down_curves': frozenset(down['curves']), 'isc_a': _number(down['isc_ka'], 'isc_ka')*1000})
    return tables


@functools.lru_cache(maxsize=1)
def library_tables():
    """The tables supplied with the application, read once. None are used if
    they cannot be read: Is is then worked out as without tables."""
    try:
        return tuple(read_tables(abs_path('database', 'selectivity')))
    except (OSError, ValueError, KeyError, TypeError):
        log.exception('library_tables - selectivity tables could not be read')
        return ()


def _same(a, b):
    return abs(a - b) <= MATCH_TOLERANCE*max(1, abs(b))


def _settings_reached(model, min_settings):
    """True if the pickup settings of a device are at least those for which the
    maker gives the table"""
    parameters = model.data_struct['parameters']
    for code, minimum in min_settings.items():
        value = parameters[code][2] if code in parameters else None
        if not isinstance(value, (int, float)) or value < minimum*(1 - MATCH_TOLERANCE):
            return False
    return True


def table_limit(down, up, ratio=1.0, tables=None):
    """The :class:`TableLimit` of the device ``down`` below ``up`` (both
    ``selectivity.Device``), or None if no table has the pair.

    ``ratio``: current at ``up`` divided by the current at ``down``.

    Step 1: Find the tables of the two curve files and of the breaking capacity
            of the lower device, which tells its series. A table holds for two
            devices in one circuit, so there is none across a transformer.
    Step 2: Take the one for the voltage, as for a let-through chart: the same
            or a higher voltage, or up to 5 % lower, with a note.
    Step 3: Read the cell of the two ratings.
    Step 4: The makers give the limits for the largest pickup settings of the
            upper device. With a lower setting it may trip sooner, so the table
            is not used."""
    if not up.library or not down.library or abs(ratio - 1) > 1e-9:
        return None
    tables = library_tables() if tables is None else tables
    # Step 1: the pair
    found = [table for table in tables if up.library in table['up_curves'] and down.library in table['down_curves']
             and _same(down.isc_a, table['isc_a'])]
    # Step 2: the voltage
    table, note = select_chart(found, down.in_a, down.un_kv, 'selectivity table')
    if table is None:
        return None
    # Step 3: the cell
    cell = next((value for (up_in, down_in), value in table['cells'].items()
                 if _same(up.in_a, up_in) and _same(down.in_a, down_in)), None)
    if cell is None:
        return None
    # Step 4: the settings
    if not _settings_reached(up.model, table['min_settings']):
        return TableLimit(note=NOTE_SETTINGS)
    return TableLimit(down.isc_a if cell == TOTAL else cell*1000, table['ref'], note)
