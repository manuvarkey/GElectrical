#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# reading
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

"""Reading and keeping a stored report definition (ADR 0070 D5).

:class:`.specification.ReportSpec` checks strictly what the user enters. A
file may come from a newer version with sections or keys this one does not
know, so reading a file is tolerant:

* a part this version does not know is left out of the report and stays in
  the file, also after the user changes the report settings;
* an invalid value of a known key gives its default.

Both are named in a warning."""

import copy
from dataclasses import dataclass, field

from .columns import TABLE_KEYS, table
from .sections import REGISTRY
from .specification import (MAX_ADDED, SCHEMA_VERSION, SECTION_KEYS, SIGNATURE_KEYS, TABLE_KEYS_FIELDS, TOP_KEYS,
                            BoqTable, ReportSpec, ReportSpecError, Section)

# Plain names of the stored keys in warnings
KEY_NAMES = {'title': 'title', 'reference': 'reference', 'revision': 'revision', 'issue_date': 'issue date',
             'paper': 'paper size', 'font': 'text font', 'graph_font': 'graph font', 'sections': 'list of sections',
             'enabled': 'on or off setting', 'orientation': 'page orientation', 'body': 'text',
             'signatures': 'signatures', 'tables': 'tables', 'columns': 'columns', 'options': 'options', 'id': 'identifier'}


@dataclass
class Unknown:
    """Parts of a stored definition that this version does not know"""
    keys: dict = field(default_factory=dict)       # top level key -> value
    sections: list = field(default_factory=list)   # (id of the known section before it or None, stored section)
    section_keys: dict = field(default_factory=dict)  # section id -> {key: value}
    options: dict = field(default_factory=dict)    # section id -> {option key: value}
    tables: dict = field(default_factory=dict)     # section id -> {table key: stored table}
    table_keys: dict = field(default_factory=dict)    # (section id, table key) -> {key: value}
    # Lists that were only partly used, kept while the user does not change
    # the part that was: section id or (section id, table key) -> stored list
    signatures: dict = field(default_factory=dict)
    columns: dict = field(default_factory=dict)


@dataclass
class Reading:
    """A stored definition as this version can use it"""
    spec: ReportSpec
    unknown: Unknown = field(default_factory=Unknown)
    not_known: list = field(default_factory=list)  # names of the unknown parts
    invalid: list = field(default_factory=list)    # names of the invalid values

    @property
    def warning(self):
        parts = []
        if self.not_known:
            parts.append('Some saved report settings are not known to this version: %s. They are left out of the '
                         'report and stay in the project file.' % ', '.join(dict.fromkeys(self.not_known)))
        if self.invalid:
            parts.append('Some saved report settings are not valid and are replaced or left out: %s.'
                         % ', '.join(dict.fromkeys(self.invalid)))
        return ' '.join(parts)


def _is_valid(parse, value):
    """Whether the strict check ``parse`` accepts ``value``"""
    try:
        parse(value)
    except (ReportSpecError, TypeError, AttributeError, ValueError):
        return False
    return True


def _split(value, known):
    """``value`` as its known and its unknown keys"""
    return ({key: item for key, item in value.items() if key in known},
            {key: item for key, item in value.items() if key not in known})


def read_definition(value):
    """:class:`Reading` of a stored ``proj_report`` value (``None``: the
    defaults). Raises :class:`ReportSpecError` where nothing can be used:
    not a definition at all, or one of another format version."""
    if value is None:
        return Reading(ReportSpec())
    if not isinstance(value, dict):
        raise ReportSpecError('report definition must be an object')
    version = value.get('schema_version', SCHEMA_VERSION)
    if version != SCHEMA_VERSION:
        raise ReportSpecError('Unsupported report definition version: %r' % (version,))
    reading = Reading(ReportSpec())

    # Step 1: the cover fields, paper and fonts, one by one
    known, reading.unknown.keys = _split(value, TOP_KEYS)
    reading.not_known += ['"%s"' % key for key in reading.unknown.keys]
    sections = known.pop('sections', None)
    clean = {}
    for key, item in known.items():
        if _is_valid(ReportSpec.parse, {key: item}):
            clean[key] = item
        else:
            reading.invalid.append(KEY_NAMES.get(key, key))

    # Step 2: the sections, one by one
    if isinstance(sections, list):
        clean['sections'] = _read_sections(sections, reading)
    elif sections is not None:
        reading.invalid.append(KEY_NAMES['sections'])

    # Step 3: what is left passes the strict check
    reading.spec = ReportSpec.parse(clean)
    return reading


def _read_sections(sections, reading):
    clean = []
    used = set()
    added = 0
    for item in sections:
        previous = clean[-1]['id'] if clean else None
        if not isinstance(item, dict) or not isinstance(item.get('kind'), str):
            reading.invalid.append('a section')
            continue
        kind = item['kind']
        if kind not in REGISTRY:
            reading.unknown.sections.append((previous, item))
            reading.not_known.append('section "%s"' % (item.get('title') or kind))
            continue
        repeatable, label = REGISTRY[kind].repeatable, REGISTRY[kind].label
        if repeatable and added == MAX_ADDED:
            reading.unknown.sections.append((previous, item))
            reading.not_known.append('added sections after the first %d' % MAX_ADDED)
            continue
        if not repeatable and kind in used:
            reading.invalid.append('second %s section' % label)
            continue
        section_id = item.get('id', kind)
        # The ids of the fixed sections stay free for them
        if (not _is_valid(Section.parse, {'kind': kind, 'id': section_id}) or section_id in used
                or (repeatable and section_id in REGISTRY)):
            reading.invalid.append('%s of the %s section' % (KEY_NAMES['id'], label))
            section_id = _free_id(kind, sections, used) if repeatable else kind
        used.add(section_id)
        added += repeatable
        clean.append(_read_section(item, kind, section_id, reading))
    return clean


def _free_id(kind, sections, used):
    """An id for a section of ``kind`` that no stored section has"""
    taken = set(used)
    for item in sections:
        if isinstance(item, dict) and isinstance(item.get('id'), str):
            taken.add(item['id'])
    number = 1
    while '%s-%d' % (kind, number) in taken:
        number += 1
    return '%s-%d' % (kind, number)


def _read_section(item, kind, section_id, reading):
    where = ' of the %s section' % REGISTRY[kind].label
    known, unknown = _split(item, SECTION_KEYS)
    if unknown:
        reading.unknown.section_keys[section_id] = unknown
        reading.not_known += ['"%s"%s' % (key, where) for key in unknown]
    clean = {'kind': kind, 'id': section_id}

    # Step 1: tables of the bill of quantities
    tables = known.get('tables')
    if kind == 'boq' and isinstance(tables, dict):
        clean['tables'] = _read_tables(tables, section_id, where, reading)
        known.pop('tables')

    # Step 2: signatures without their unknown keys
    signatures = known.get('signatures')
    if isinstance(signatures, list) and all(isinstance(entry, dict) for entry in signatures):
        if any(set(entry) - SIGNATURE_KEYS for entry in signatures):
            known['signatures'] = [_split(entry, SIGNATURE_KEYS)[0] for entry in signatures]
            if _is_valid(Section.parse, dict(clean, signatures=known['signatures'])):
                reading.unknown.signatures[section_id] = signatures
                reading.not_known.append('part of the signatures' + where)

    # Step 3: options
    options = known.get('options')
    if isinstance(options, dict):
        known.pop('options')
        usable, unknown = _split(options, {option.key for option in REGISTRY[kind].options})
        if unknown:
            reading.unknown.options[section_id] = unknown
            reading.not_known += ['option "%s"%s' % (key, where) for key in unknown]
        clean['options'] = {}
        for option in REGISTRY[kind].options:
            if option.key in usable and option.accepts(usable[option.key]):
                clean['options'][option.key] = usable[option.key]
            elif option.key in usable:
                reading.invalid.append('option "%s"%s' % (option.caption, where))

    # Step 4: the other values, one by one
    for key, entry in known.items():
        if key in ('kind', 'id'):
            continue
        if _is_valid(Section.parse, {'kind': kind, 'id': section_id, key: entry}):
            clean[key] = entry
        else:
            reading.invalid.append(KEY_NAMES[key] + where)
    return clean


def _read_tables(tables, section_id, where, reading):
    clean = {}
    for key, entry in tables.items():
        if key not in TABLE_KEYS:
            reading.unknown.tables.setdefault(section_id, {})[key] = entry
            reading.not_known.append('table "%s"%s' % (key, where))
            continue
        name = 'the %s table' % table(key).title
        if not isinstance(entry, dict):
            reading.invalid.append(name)
            continue
        known, unknown = _split(entry, TABLE_KEYS_FIELDS)
        if unknown:
            reading.unknown.table_keys[section_id, key] = unknown
            reading.not_known += ['"%s" of %s' % (item, name) for item in unknown]
        # Columns of a newer version are left out, the others are used
        columns = known.get('columns')
        if isinstance(columns, list):
            usable = [column for column in columns if column in table(key).keys]
            if usable != columns and _is_valid(lambda value: BoqTable.parse(key, value), {'columns': usable or None}):
                reading.unknown.columns[section_id, key] = columns
                reading.not_known.append('columns of ' + name)
                known['columns'] = usable or None
        clean[key] = {}
        for code, item in known.items():
            if _is_valid(lambda value: BoqTable.parse(key, value), {code: item}):
                clean[key][code] = item
            else:
                reading.invalid.append('%s of %s' % (KEY_NAMES[code], name))
    return clean


def read_stored(value):
    """Definition of a stored ``proj_report`` value. Returns ``(spec,
    warning)``. A definition that cannot be used at all gives the defaults;
    the stored value is kept by the caller until replaced."""
    try:
        reading = read_definition(value)
    except ReportSpecError as exc:
        return ReportSpec(), ('The saved report settings cannot be read by this version (%s); '
                              'they are kept until you change the report settings.' % exc)
    return reading.spec, reading.warning


def stored_value(spec, previous=None):
    """Value of the ``proj_report`` key for ``spec``, with the parts of the
    ``previous`` stored value that this version does not know (they would be
    lost otherwise when the user changes a report setting)"""
    value = spec.stored()
    try:
        reading = read_definition(previous)
    except ReportSpecError:
        return value  # of another version: replaced as a whole
    unknown = reading.unknown
    if unknown == Unknown():
        return value

    # Step 1: unknown keys, at the top and in the sections that still exist
    value = value or spec.stored_dict()
    value.update(copy.deepcopy(unknown.keys))
    before = {section.id: section for section in reading.spec.sections}
    after = {section.id: section for section in spec.sections}
    for section in value['sections']:
        uid = section['id']
        if uid not in before or before[uid].kind != section['kind']:
            continue
        section.update(copy.deepcopy(unknown.section_keys.get(uid, {})))
        if uid in unknown.options:
            section['options'] = dict(section.get('options', {}), **copy.deepcopy(unknown.options[uid]))
        if uid in unknown.signatures and before[uid].signatures == after[uid].signatures:
            section['signatures'] = copy.deepcopy(unknown.signatures[uid])
        if section['kind'] == 'boq':
            _keep_tables(section, before[uid], after[uid], unknown)

    # Step 2: unknown sections, after the section they followed (at the start
    # if that one is gone)
    for previous_id, item in reversed(unknown.sections):
        ids = [section.get('id') for section in value['sections']]
        item = copy.deepcopy(item)
        # A section added since then may have taken the id
        if 'id' in item and item['id'] in ids:
            item['id'] = _free_id(item['kind'], value['sections'], set())
        value['sections'].insert(ids.index(previous_id) + 1 if previous_id in ids else 0, item)
    return value


def _keep_tables(section, before, after, unknown):
    """Unknown tables, table keys and columns of a bill of quantities section"""
    uid = section['id']
    tables = section.get('tables', {})
    tables.update(copy.deepcopy(unknown.tables.get(uid, {})))
    old = {entry.key: entry for entry in before.tables}
    for entry in after.tables:
        extra = copy.deepcopy(unknown.table_keys.get((uid, entry.key), {}))
        if (uid, entry.key) in unknown.columns and entry.columns == old[entry.key].columns:
            extra['columns'] = copy.deepcopy(unknown.columns[uid, entry.key])
        if extra:
            tables[entry.key] = dict(tables.get(entry.key) or entry.to_dict(), **extra)
    if tables:
        section['tables'] = tables
