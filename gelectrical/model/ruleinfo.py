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

This module holds data only: the :class:`Rule` class, in which each rule
is written (ADR 0065 P5), and the groups. ``rulescheck`` runs the rules,
formats the messages and leaves out the groups switched off in the project
settings.
"""

from collections import namedtuple
from dataclasses import dataclass, field
from typing import Optional

RuleInfo = namedtuple('RuleInfo', 'id group clause')

# Levels: a rule that fails is listed as an error, or as a warning
FAIL = 'fail'
WARNING = 'warning'

# The elements that one input of a rule runs over (ADR 0065 P5)
SELF = 'self'                        # the element being checked
UPSTREAM = 'upstream'                # the nearest elements above with one of ``codes``
DOWNSTREAM = 'downstream'            # the nearest elements below with one of ``codes``
CLEARING_DEVICE = 'clearing_device'  # the devices above that clear a fault here
UPSTREAM_NODE = 'upstream_node'      # the node on the source side
DOWNSTREAM_NODE = 'downstream_node'  # the node on the load side
CONSTANT = 'constant'                # a fixed value (only old style rules)
INPUT_KINDS = (SELF, UPSTREAM, DOWNSTREAM, CLEARING_DEVICE, UPSTREAM_NODE, DOWNSTREAM_NODE, CONSTANT)


@dataclass(frozen=True)
class Each:
    """One input of a rule: the elements it runs over, and the values read
    from each of them.

    ``values`` is one expression, or ``{name: expression}``. With one
    expression the check reads the value under the name of the input. With
    several, it reads ``<input>.<name>``; if any of them cannot be read
    (missing data), the whole input is None, so a check that uses it fails.

    The value expressions read ``e``, the element the input runs over, and
    ``sr``, ``ss``, ``g`` and ``p`` of the element being checked. For the
    clearing devices they also read ``d``, the faults as that device sees them.
    """
    over: str
    values: object
    codes: tuple = ()

    def __post_init__(self):
        if self.over not in INPUT_KINDS:
            raise ValueError('Unknown kind of rule input %r' % (self.over,))
        if self.over in (UPSTREAM, DOWNSTREAM) and not self.codes:
            raise ValueError('An upstream or downstream input needs element codes')

    def expressions(self):
        """The value expressions of the input"""
        if self.over == CONSTANT:
            return []
        if isinstance(self.values, dict):
            return list(self.values.values())
        return [self.values]


@dataclass(frozen=True)
class Rule:
    """One rule of the electrical rules check (ADR 0061, ADR 0065 P5).

    * ``id``: ``<group letter>-<number>``; the letter is the group.
    * ``caption``: the check in words, shown with the ID. Only text.
    * ``clause``: the clause of the standard, or None.
    * ``level``: :data:`FAIL` or :data:`WARNING`, how a failed rule is listed.
    * ``codes``: the element codes the rule applies to.
    * ``when``: condition on the element (an expression); the rule applies
      only where it is true.
    * ``inputs``: ``{name: Each(...)}``, the elements each input runs over.
      The check is made for every combination of their elements.
    * ``check``: expression over the inputs (and ``sr``, ``ss``, ``g``, ``p``)
      that is true when the element passes.
    * ``if_none_found``: what happens when an input finds no element:
      :data:`FAIL` (the rule fails) or ``'pass'`` (it passes).

    Rules stay data: every expression is checked by the allow-list of
    ``gelectrical/core/expressions.py`` (ADR 0011).
    """
    id: str
    caption: str
    clause: Optional[str]
    codes: tuple
    check: str
    when: str = 'True'
    inputs: dict = field(default_factory=dict)
    level: str = FAIL
    if_none_found: str = FAIL

    def __post_init__(self):
        object.__setattr__(self, 'codes', tuple(self.codes))
        if self.level not in (FAIL, WARNING):
            raise ValueError('Unknown rule level %r' % (self.level,))
        if self.if_none_found not in (FAIL, 'pass'):
            raise ValueError('Unknown if_none_found %r' % (self.if_none_found,))

    @property
    def group(self):
        """Group letter of the rule (L, T, P, V or E)"""
        return self.id.split('-')[0]

    def expressions(self):
        """All expressions of the rule (for validation)"""
        expressions = [self.check, self.when]
        for each in self.inputs.values():
            expressions += each.expressions()
        return expressions


def from_tuple(caption, rule, info, level=FAIL):
    """A :class:`Rule` made from a rule in the old tuple form
    ``(check, (codes, when, match type), arg1, arg2, ...)`` and its
    :class:`RuleInfo`. The inputs are named ``arg1``, ``arg2``, ... as the old
    check expressions read them.

    Only for the change to the new form (ADR 0065 P5); removed at its end."""
    check, (codes, when, match_type), *args = rule
    if match_type not in ('all', 'all_ifexist'):
        raise ValueError('Match type %r is not used by any rule' % (match_type,))
    inputs = {}
    for number, arg in enumerate(args, start=1):
        kind = arg[0]
        if kind in (UPSTREAM, DOWNSTREAM):
            inputs['arg%d' % number] = Each(kind, arg[2], tuple(arg[1]))
        elif kind in INPUT_KINDS:
            inputs['arg%d' % number] = Each(kind, arg[1])
        else:
            raise ValueError('Rule argument %r is not used by any rule' % (kind,))
    # The old checks read arg2 and arg3 as 0 when the rule has fewer arguments
    for number in range(len(args) + 1, 4):
        inputs['arg%d' % number] = Each(CONSTANT, 0)
    return Rule(id=info.id, caption=caption, clause=info.clause, codes=tuple(codes), check=check,
                when=when, inputs=inputs, level=level,
                if_none_found='pass' if match_type == 'all_ifexist' else FAIL)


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
