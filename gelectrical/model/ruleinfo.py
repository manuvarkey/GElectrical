#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# ruleinfo
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 3 of the License, or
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

"""Rule IDs, groups and standard clauses of the electrical rules check
(ADR 0061).

Every rule has one ID of the form ``<group letter>-<number>``. The group
letter says what the rule checks:

* ``L``: lines (ratings, losses, protective and neutral conductors)
* ``T``: transformers
* ``P``: protection and selectivity (devices, disconnection times)
* ``V``: voltage and loads
* ``E``: earthing (the earthing rules E-01 to E-29 keep their numbers)

The clause of the standard is kept apart from the caption, so the caption
reads as the check itself. Numbers are permanent: a retired rule leaves a
gap (E-07, E-09 and E-16 are retired, see ADR 0061).

This module holds data only. ``rulescheck`` reads it to format the
messages and to leave out the groups switched off in the project
settings.
"""

from collections import namedtuple

RuleInfo = namedtuple('RuleInfo', 'id group clause')

# Groups: (letter, project setting code on the *Rules Check* page, title)
GROUPS = (('L', 'check_lines', 'Lines'),
          ('T', 'check_transformers', 'Transformers'),
          ('P', 'check_protection', 'Protection and selectivity'),
          ('V', 'check_voltage_loads', 'Voltage and loads'),
          ('E', 'check_earthing', 'Earthing'))
GROUP_SETTING = {letter: code for letter, code, _title in GROUPS}


def rule_title(caption, info):
    """First line of a rule message: ``<ID> <caption>``"""
    return '%s %s' % (info.id, caption) if info else caption


def rule_message(caption, info, refs):
    """Text of one rule entry in the rules check results: the ID and
    caption, the standard clause on its own line (when there is one), then
    the elements"""
    lines = [rule_title(caption, info)]
    if info and info.clause:
        lines.append('Standard: ' + info.clause)
    lines.append('Elements: ' + refs)
    return '\n'.join(lines)


def group_enabled(info, rules_settings):
    """True if the group of a rule is switched on in the *Rules Check*
    settings (a setting that is missing counts as on)"""
    if info is None:
        return True
    code = GROUP_SETTING.get(info.group)
    field = (rules_settings or {}).get(code)
    if field is None:
        return True
    value = field['value'] if isinstance(field, dict) else field
    return bool(value)


def split_message(text):
    """``(caption, refs)`` of a rule message made by :func:`rule_message`:
    the caption without its ID, and the element references as text"""
    head, refs = text.split('\nElements: ')
    title = head.split('\nStandard: ')[0]
    first, _, rest = title.partition(' ')
    letter, _, number = first.partition('-')
    caption = rest if len(letter) == 1 and number.isdigit() else title
    return caption, refs
