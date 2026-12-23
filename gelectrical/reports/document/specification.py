#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# specification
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

"""Report definition (ADR 0031): a versioned, validated description of the
project report: cover fields, paper size and an ordered list of sections. The
kinds of section are those of :mod:`.sections`.

The definition is plain data stored in the optional ``proj_report`` key of
``.gepro`` files. It alone says what the report has (ADR 0071 D1). Nothing
here is evaluated as code or as a template.

ADR 0032 adds the report text and graph fonts (``font``, ``graph_font``:
family and size, empty parts take the program settings) and the tables with
chosen columns (``tables`` of a section; see :mod:`.columns`)."""

import re
from dataclasses import dataclass, field

from .sections import REGISTRY


SCHEMA_VERSION = 1

# Sections with one entry in every report, and the kinds the user adds
FIXED_KINDS = tuple(kind for kind, info in REGISTRY.items() if not info.repeatable)
REPEATABLE_KINDS = tuple(kind for kind, info in REGISTRY.items() if info.repeatable)

ORIENTATIONS = ('portrait', 'landscape')
PAPERS = ('A4', 'A3', 'Letter')

MAX_ADDED = 16   # sections added by the user
MAX_SECTIONS = MAX_ADDED + len(FIXED_KINDS)
MAX_SIGNATURES = 4
MAX_TEXT = 200
MAX_BODY = 20000
MAX_FONT = 100
FONT_SIZES = (4, 72)
FONT_FAMILY = re.compile(r"[\w .,'-]*")
SECTION_ID = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}')

TOP_KEYS = {'schema_version', 'title', 'reference', 'revision', 'issue_date', 'paper', 'font', 'graph_font', 'sections'}
SECTION_KEYS = {'id', 'kind', 'title', 'enabled', 'orientation', 'body', 'signatures', 'tables', 'options'}
SIGNATURE_KEYS = {'caption', 'name'}


class ReportSpecError(ValueError):
    """Invalid report definition"""


def _text(value, name, limit=MAX_TEXT, multiline=False):
    if value is None:
        return ''
    if not isinstance(value, str):
        raise ReportSpecError('%s must be text' % name)
    if len(value) > limit:
        raise ReportSpecError('%s is longer than %d characters' % (name, limit))
    if not multiline and ('\n' in value or '\r' in value):
        raise ReportSpecError('%s must be a single line' % name)
    return value.replace('\r\n', '\n').replace('\r', '\n')


def _keys(value, allowed, name):
    if not isinstance(value, dict):
        raise ReportSpecError('%s must be an object' % name)
    unknown = set(value) - allowed
    if unknown:
        raise ReportSpecError('Unknown %s fields: %s' % (name, ', '.join(sorted(unknown))))


@dataclass(frozen=True)
class Signature:
    caption: str = ''
    name: str = ''

    @classmethod
    def parse(cls, value):
        _keys(value, SIGNATURE_KEYS, 'signature')
        return cls(caption=_text(value.get('caption'), 'Signature caption'),
                   name=_text(value.get('name'), 'Signature name'))


def parse_font(text):
    """``(family, size)`` of a report font such as ``"Iosevka 10"``,
    ``"DejaVu Sans"`` or ``"9"`` (empty family or ``None`` size: the
    program setting)"""
    words = text.split()
    size = None
    if words:
        try:
            size = float(words[-1])
            words = words[:-1]
        except ValueError:
            size = None
    if size is not None and size == int(size):
        size = int(size)
    return ' '.join(words), size


def _font(value, name='Report font'):
    text = ' '.join(_text(value, name, MAX_FONT).split())
    family, size = parse_font(text)
    if not FONT_FAMILY.fullmatch(family):
        raise ReportSpecError('Invalid font family: %r' % (family,))
    if size is not None and not FONT_SIZES[0] <= size <= FONT_SIZES[1]:
        raise ReportSpecError('Font size must be between %d and %d points' % FONT_SIZES)
    return text


TABLE_KEYS = {'enabled', 'columns'}


@dataclass(frozen=True)
class TableChoice:
    """A table with chosen columns: shown or not, and its columns (``None``:
    every column; otherwise a nonempty ordered subset)"""
    key: str
    enabled: bool = True
    columns: tuple = None

    @classmethod
    def parse(cls, table, value):
        """``table``: its :class:`.columns.ColumnTable`"""
        _keys(value, TABLE_KEYS, 'table')
        enabled = value.get('enabled', True)
        if not isinstance(enabled, bool):
            raise ReportSpecError('Table enabled must be true or false')
        try:
            columns = table.parse_columns(value.get('columns'))
        except ValueError as exc:
            raise ReportSpecError(str(exc)) from None
        return cls(table.key, enabled, columns)

    def to_dict(self):
        return {'enabled': self.enabled, 'columns': None if self.columns is None else list(self.columns)}


def _tables(kind, value):
    """Tables of a section (``{key: {enabled, columns}}``) in report order;
    missing ones are shown with every column"""
    value = {} if value is None else value
    if not isinstance(value, dict):
        raise ReportSpecError('Tables must be an object')
    known = {table.key: table for table in REGISTRY[kind].tables}
    unknown = set(value) - set(known)
    if unknown:
        raise ReportSpecError('Unknown tables of the %s section: %s'
                              % (REGISTRY[kind].label, ', '.join(sorted(map(str, unknown)))))
    return tuple(TableChoice.parse(table, value.get(key, {})) for key, table in known.items())


@dataclass(frozen=True)
class Section:
    id: str
    kind: str
    title: str = ''
    enabled: bool = True
    orientation: str = ''
    body: str = ''
    signatures: tuple = ()
    tables: tuple = ()
    options: tuple = ()   # (key, value) of every option of the kind

    def __post_init__(self):
        if not self.options:
            object.__setattr__(self, 'options', _options(self.kind, None))
        if not self.tables:
            object.__setattr__(self, 'tables', _tables(self.kind, None))

    @classmethod
    def parse(cls, value):
        _keys(value, SECTION_KEYS, 'section')
        kind = value.get('kind')
        if not isinstance(kind, str) or kind not in REGISTRY:
            raise ReportSpecError('Unknown report section: %r' % (kind,))
        section_id = value.get('id', kind)
        if not isinstance(section_id, str) or not SECTION_ID.fullmatch(section_id):
            raise ReportSpecError('Invalid report section id: %r' % (section_id,))
        info = REGISTRY[kind]
        if not info.repeatable and section_id != kind:
            raise ReportSpecError('The %s section must have the id %r' % (kind, kind))
        if info.repeatable and section_id in FIXED_KINDS:
            raise ReportSpecError('The id %r belongs to another section' % (section_id,))
        enabled = value.get('enabled', True)
        if not isinstance(enabled, bool):
            raise ReportSpecError('Section enabled must be true or false')
        orientation = value.get('orientation') or ''
        if orientation and orientation not in ORIENTATIONS:
            raise ReportSpecError('Invalid page orientation: %r' % (orientation,))
        body = _text(value.get('body'), 'Section text', MAX_BODY, multiline=True)
        signatures = value.get('signatures') or []
        if not isinstance(signatures, list) or len(signatures) > MAX_SIGNATURES:
            raise ReportSpecError('A sign-off has at most %d signatures' % MAX_SIGNATURES)
        if body and not info.has_text:
            raise ReportSpecError('Only notes and sign-off sections have text')
        if kind != 'signoff' and signatures:
            raise ReportSpecError('Only sign-off sections have signatures')
        return cls(id=section_id, kind=kind, title=_text(value.get('title'), 'Section title'),
                   enabled=enabled, orientation=orientation, body=body,
                   signatures=tuple(Signature.parse(item) for item in signatures),
                   tables=_tables(kind, value.get('tables')),
                   options=_options(kind, value.get('options')))

    @property
    def heading(self):
        """Printed heading of the section"""
        return self.title or REGISTRY[self.kind].default_title

    @property
    def contents_label(self):
        """Entry of the section in the table of contents"""
        return self.title or REGISTRY[self.kind].contents_title or self.heading

    @property
    def page_orientation(self):
        return self.orientation or REGISTRY[self.kind].default_orientation

    def option(self, key):
        """Value of an option of the section"""
        return dict(self.options)[key]

    def table(self, key):
        """:class:`TableChoice` of a table of the section"""
        return next(table for table in self.tables if table.key == key)

    def to_dict(self):
        value = {'id': self.id, 'kind': self.kind, 'title': self.title, 'enabled': self.enabled,
                 'orientation': self.orientation}
        if REGISTRY[self.kind].has_text:
            value['body'] = self.body
        if self.kind == 'signoff':
            value['signatures'] = [{'caption': s.caption, 'name': s.name} for s in self.signatures]
        if self.tables:
            value['tables'] = {table.key: table.to_dict() for table in self.tables}
        if self.options:
            value['options'] = dict(self.options)
        return value


def _options(kind, value):
    """``((key, value), ...)`` of the options of a section kind; the ones that
    are missing in ``value`` have their default"""
    value = {} if value is None else value
    known = {option.key: option for option in REGISTRY[kind].options}
    _keys(value, set(known), 'option')
    for key, item in value.items():
        if not known[key].accepts(item):
            raise ReportSpecError('Invalid value of the option "%s"' % known[key].caption)
    return tuple((key, value.get(key, option.default)) for key, option in known.items())


def default_section(kind):
    return Section(id=kind, kind=kind)


@dataclass(frozen=True)
class ReportSpec:
    title: str = ''
    reference: str = ''
    revision: str = ''
    issue_date: str = ''
    paper: str = 'A4'
    font: str = ''
    graph_font: str = ''
    sections: tuple = field(default_factory=lambda: tuple(map(default_section, FIXED_KINDS)))

    @classmethod
    def parse(cls, value):
        """Validate a stored or requested definition (``None``: defaults)"""
        if value is None:
            return cls()
        _keys(value, TOP_KEYS, 'report definition')
        version = value.get('schema_version', SCHEMA_VERSION)
        if version != SCHEMA_VERSION:
            raise ReportSpecError('Unsupported report definition version: %r' % (version,))
        paper = value.get('paper') or 'A4'
        if paper not in PAPERS:
            raise ReportSpecError('Invalid paper size: %r' % (paper,))
        sections = value.get('sections')
        if sections is None:
            parsed = ()
        else:
            if not isinstance(sections, list):
                raise ReportSpecError('Report sections must be a list')
            parsed = tuple(Section.parse(item) for item in sections)
            if sum(REGISTRY[section.kind].repeatable for section in parsed) > MAX_ADDED:
                raise ReportSpecError('A report has at most %d added sections' % MAX_ADDED)
            ids = [s.id for s in parsed]
            if len(set(ids)) != len(ids):
                raise ReportSpecError('Report section ids must be unique')
        return cls(title=_text(value.get('title'), 'Report title'),
                   reference=_text(value.get('reference'), 'Reference'),
                   revision=_text(value.get('revision'), 'Revision'),
                   issue_date=_text(value.get('issue_date'), 'Issue date'),
                   paper=paper, font=_font(value.get('font')),
                   graph_font=_font(value.get('graph_font'), 'Report graph font'), sections=_complete(parsed))

    def to_dict(self):
        return {'schema_version': SCHEMA_VERSION, 'title': self.title, 'reference': self.reference,
                'revision': self.revision, 'issue_date': self.issue_date,
                'paper': self.paper, 'font': self.font, 'graph_font': self.graph_font,
                'sections': [section.to_dict() for section in self.sections]}

    def font_parts(self):
        """``(family, size)`` of the report font (empty family or ``None``
        size: the program setting)"""
        return parse_font(self.font)

    def graph_font_parts(self):
        """``(family, size)`` of the report graph font"""
        return parse_font(self.graph_font)

    def stored(self):
        """Value of the ``proj_report`` key, ``None`` for the default report"""
        return None if self == ReportSpec() else self.to_dict()


def _complete(sections):
    """Add the missing sections that every report has, each after the nearest
    one before it in the default order"""
    result = list(sections)
    for index, kind in enumerate(FIXED_KINDS):
        if any(section.kind == kind for section in result):
            continue
        before = FIXED_KINDS[:index]
        # The sections before it are all there: those missing were added first
        place = max((n for n, section in enumerate(result) if section.kind in before[-1:]), default=-1)
        result.insert(place + 1, default_section(kind))
    return tuple(result)


def read_stored(value):
    """Definition of a stored ``proj_report`` value. Returns ``(spec,
    warning)``. One that cannot be used gives the default report; the stored
    value stays in the project until the user changes the report settings."""
    try:
        return ReportSpec.parse(value), ''
    except ReportSpecError as exc:
        return ReportSpec(), ('The saved report settings cannot be read (%s). The default report is used; '
                              'the saved settings are kept until you change them.' % exc)
