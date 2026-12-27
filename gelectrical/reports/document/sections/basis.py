#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# context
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

"""Basis of calculation: options, methods, limits and standards."""

import re

from ....core import constants, fields
from ....model import ruleinfo
from ....model.rulescheck import RULES
from ..content import Cell, Heading, KeyValues, Row, Table, TableColumn, Text
from ..fieldrows import field_table
from ..formatting import natural_key
from .base import SectionKind

TIMES_NOTE = (
    'Disconnection time limits per IEC 60364-4-41 Table 41.1 (230 V row applied up to U0 = 253 V); '
    'circuits above 1 kV use the maximum disconnection time. IT first-fault current: capacitance to earth '
    'of the lines (C0g, or the operating capacitance C where C0g is not given, which overestimates the '
    'fault current) plus the additional leakage capacitance of the sources; equipment leakage is included '
    'only through that value.')

_STANDARD = re.compile(r'(?:IEC TR|IEC|EN|IS|IEEE) [A-Z]?\d[\w.-]*(?::\d{4})?')


def _methods(context):
    """How each calculation is made"""
    simulation = context.settings['Simulation']
    # The run that was made, which can differ from the setting (ADR 0086)
    choice = context.analysis.results.load_flow_choice if context.analysis is not None else None
    unbalanced = (choice.three_phase if choice is not None else
                  bool(context.run.options.get('3ph', simulation['power_flow_3ph']['value'])))
    method = context.run.options.get('pf_method') or simulation['pf_method']['value']
    rows = [Row('Power flow', Cell('%s, %s' % (method, 'unbalanced (three phase)' if unbalanced else 'balanced'))),
            Row('Three phase and line to line short circuit', Cell('IEC 60909, highest and lowest currents')),
            Row('Line to earth short circuit',
                Cell('IEC 60909, with the protective conductors and the earth as return path')),
            Row('Calculation package', Cell('pandapower ' + context.run.solver_version))]
    if context.elements_of(('element_line_cable',)):
        rows.append(Row('Current ratings of LV cables', Cell('IS 732:2019 Tables 21 to 32')))
    notes = [fields.NOTE_UNBALANCED] if unbalanced else []
    notes += {'Time series': [fields.NOTE_TIME_SERIES],
              'Power flow with diversity': [fields.NOTE_DIVERSITY]}.get(method, [])
    # How the load flow was chosen, where it is not simply as set
    reasons = [message.text for message in choice.messages] if choice is not None else []
    return ([KeyValues(tuple(rows))] + ([Text(tuple(reasons), 'note')] if reasons else [])
            + ([Text(tuple(notes), 'note')] if notes else []))


def _standards_table(context):
    """The standards that the rules in use name, with those rules"""
    used = {}
    for rule in RULES.values():
        if ruleinfo.group_enabled(rule, context.rules_settings):
            for name in _STANDARD.findall(rule.clause or ''):
                used.setdefault(name, set()).add(rule.id)
    rows = tuple((Cell(name), Cell(', '.join(sorted(used[name], key=natural_key)))) for name in sorted(used, key=natural_key))
    return Table('standards', (TableColumn('Standard', width=30), TableColumn('Rules of the rules check', width=70)), rows,
                 style='fixed')


class BasisSection(SectionKind):
    kind = 'basis'
    label = default_title = 'Basis of calculation'

    def build(self, context, section):
        return [Heading('Methods', 'basis-methods'), *_methods(context),
                Heading('Analysis options', 'analysis-options'), field_table(context.settings['Simulation']),
                Heading('Limits and rule groups', 'basis-limits'), field_table(context.rules_settings),
                Heading('Earthing and disconnection times', 'basis-earthing'), field_table(context.settings['Earthing']),
                Text((TIMES_NOTE,), 'note'),
                Heading('Standards', 'basis-standards'), _standards_table(context)]
