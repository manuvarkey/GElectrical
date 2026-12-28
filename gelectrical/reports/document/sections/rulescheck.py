#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# rulescheck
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

"""Results of the electrical rules check (ADR 0070 D7)."""

from ....model import ruleinfo
from ..content import Cell, Heading, Table, TableColumn, Text
from ..context import reference
from ..formatting import natural_key
from .base import Option, SectionKind

# (status, heading, word in the counts, what it means), worst first
STATUSES = (
    (ruleinfo.FAILED, 'Failed', 'failed', 'These checks are not met.'),
    (ruleinfo.WARNED, 'Warnings', 'warning', 'These checks are not met. Please review them.'),
    (ruleinfo.NOT_CHECKED, 'Not checked', 'not_checked',
     'These checks could not be made because data is missing. They are neither met nor failed.'),
    (ruleinfo.PROGRAM_ERROR, 'Not checked because of a program error', 'not_checked',
     'An error in the program stopped these checks. They are neither met nor failed. Please report the error.'),
    (ruleinfo.PASSED, 'Passed', 'passed', ''),
)
NOT_RUN = 'The rules check was not run for these results.'
PLACEHOLDER = 'Results of the rules check appear here after the analysis and the rules check are run.'


def groups_off(context):
    """Sentence that names the rule groups switched off in the project
    settings, '' if there are none"""
    off = [title for _letter, code, title in ruleinfo.GROUPS if not context.rules_settings[code]['value']]
    if not off:
        return ''
    return 'Not included, as switched off in the project settings: %s.' % ', '.join(off)


def counts_table(context, key):
    """Number of rules and elements with each result"""
    rows = []
    for status, title, word, _meaning in STATUSES:
        results = [result for result in context.rule_results if result.status == status]
        if results or status not in (ruleinfo.PROGRAM_ERROR,):
            rows.append((Cell(title, status=word if results else ''),
                         Cell(len({result.rule.id for result in results})),
                         Cell(len({result.ekey for result in results}))))
    return Table(key, (TableColumn('Result', width=60), TableColumn('Rules', right=True, width=20),
                       TableColumn('Elements', right=True, width=20)), tuple(rows), style='fixed')


def _status_table(context, status, word, results):
    """One row for each rule, and for each reason of a rule not checked, or of a failed one
    where the rule says what is wrong"""
    rows = {}
    for result in results:
        rows.setdefault((result.rule.id, result.reason), (result.rule, []))[1].append(result.ekey)
    with_reason = status == ruleinfo.NOT_CHECKED or any(result.reason for result in results)
    cells = []
    for (_rule_id, reason), (rule, ekeys) in rows.items():
        names = sorted((reference(context.elements[ekey]) for ekey in ekeys), key=natural_key)
        cells.append((Cell(rule.id, status=word), Cell(ruleinfo.shown_caption(rule, context.rules_settings)), Cell(rule.clause or ''),
                      *((Cell(reason),) if with_reason else ()), Cell(', '.join(names))))
    titles = [('Rule', 7), ('Check', 43), ('Standard', 22), ('Elements', 28)]
    if with_reason:
        titles = [('Rule', 7), ('Check', 33), ('Standard', 18), ('Missing data' if status == ruleinfo.NOT_CHECKED else 'Found', 24), ('Elements', 18)]
    return Table('rules-' + status.replace('_', '-'), tuple(TableColumn(title, width=width) for title, width in titles),
                 tuple(cells), style='fixed')


class RulesCheckSection(SectionKind):
    kind = 'rulescheck'
    label = default_title = 'Rules check'
    options = (Option('passed', 'List the passed checks', True,
                      tooltip='The number of passed checks is printed in any case.'),)

    def build(self, context, section):
        if context.rule_results is None:
            return [Text((NOT_RUN if context.analysis is not None or not context.preview else PLACEHOLDER,), 'placeholder')]
        off = groups_off(context)
        blocks = [Heading('Overview', 'rules-overview'), counts_table(context, 'rules-counts')]
        if off:
            blocks.append(Text((off,), 'note'))
        for status, title, word, meaning in STATUSES:
            results = [result for result in context.rule_results if result.status == status]
            if not results or (status == ruleinfo.PASSED and not section.option('passed')):
                continue
            table = _status_table(context, status, word, results)
            blocks.append(Heading(title, table.key))
            if meaning:
                blocks.append(Text((meaning,)))
            blocks.append(table)
        return blocks
