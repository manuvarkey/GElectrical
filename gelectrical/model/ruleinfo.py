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
* ``E``: earthing (the earthing rules E-01 to E-30 keep their numbers)

The clause of the standard is kept apart from the caption, so the caption
reads as the check itself. Numbers are permanent: a retired rule leaves a
gap (E-07, E-09 and E-16 are retired, see ADR 0061).

This module holds data only: the :class:`Rule` class, in which each rule
is written (ADR 0065 P5), and the groups. ``rulescheck`` runs the rules,
formats the messages and leaves out the groups switched off in the project
settings.
"""

from dataclasses import dataclass, field
from typing import Optional

from ..core.expressions import ExpressionError

# Levels: a rule that fails is listed as an error, or as a warning
FAIL = 'fail'
WARNING = 'warning'


class MissingData(ExpressionError):
    """A value a rule needs is not there (ADR 0065 D3). The rule is listed as
    *Not checked*. ``reason`` names the missing data in plain words, as it is
    shown after "Missing data: ", for example "Un of Q1"."""

    def __init__(self, reason):
        super().__init__('Missing data: %s' % reason)
        self.reason = reason


class FailsRule(ExpressionError):
    """A value a rule needs cannot be had, for a reason that fails the rule
    instead of leaving it Not checked (owner, 2026-12-23). ``shown``: the message of the
    error is shown with the rule (:attr:`RuleResult.reason`)."""

    shown = True


class NoCurve(FailsRule):
    """The breaker or fuse that clears a fault has no trip curve. The owner
    decided (2026-12-23, D1) that this fails the rule: it is not listed as Not
    checked."""

    shown = False


class TooSmallToTrip(FailsRule):
    """A fault current with which the breaker or fuse is not sure to trip."""


class LineNotProtected(FailsRule):
    """The device above a line does not protect it against overload or short circuit. The
    message says which of the two, with the values."""


class TooHotWithDC(FailsRule):
    """A conductor withstands the symmetrical fault current until it is cleared, but not together
    with the DC part. The message says so, with the values."""


class GeneratorNotAsRated(FailsRule):
    """The load of a generator does not fit to its rating. The message says how, with the values."""


class VoltageOutsideLimits(FailsRule):
    """The voltage at a load is below or above the limits of the project. The message says by which
    values."""


# The elements that one input of a rule runs over (ADR 0065 P5)
SELF = 'self'                        # the element being checked
UPSTREAM = 'upstream'                # the nearest elements above with one of ``codes``
DOWNSTREAM = 'downstream'            # the nearest elements below with one of ``codes``
CLEARING_DEVICE = 'clearing_device'  # the devices above that clear a fault here
OVERCURRENT_DEVICE = 'overcurrent_device'  # the same for a fault between live conductors
SECOND_FAULT_DEVICE = 'second_fault_device'  # the same for the second earth fault of an IT system
UPSTREAM_NODE = 'upstream_node'      # the node on the source side
DOWNSTREAM_NODE = 'downstream_node'  # the node on the load side
DEVICE_KINDS = (CLEARING_DEVICE, OVERCURRENT_DEVICE, SECOND_FAULT_DEVICE)
INPUT_KINDS = (SELF, UPSTREAM, DOWNSTREAM, *DEVICE_KINDS, UPSTREAM_NODE, DOWNSTREAM_NODE)


@dataclass(frozen=True)
class Each:
    """One input of a rule: the elements it runs over, and the values read
    from each of them.

    ``values`` is one expression, or ``{name: expression}``. With one
    expression the check reads the value under the name of the input. With
    several, it reads ``<input>.<name>``; if any of them cannot be read, the
    whole input is missing, and a check that uses it is *Not checked* (it
    fails for a :class:`FailsRule` reason, ADR 0065 D3).

    The value expressions read ``e``, the element the input runs over, and
    ``sr``, ``ss``, ``g`` and ``p`` of the element being checked. For the
    clearing and overcurrent devices they also read ``d``, the faults as that device sees them,
    and for the nodes ``n``, the largest fault there.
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
        if isinstance(self.values, dict):
            return list(self.values.values())
        return [self.values]


@dataclass(frozen=True)
class Rule:
    """One rule of the electrical rules check (ADR 0061, ADR 0065 P5).

    * ``id``: ``<group letter>-<number>``; the letter is the group.
    * ``caption``: the check in words, shown with the ID. Only text.
    * ``clause``: the clause of the standard, or None.
    * ``limits``: ``(code, unit)`` of each project setting (*Rules Check* page)
      that is a limit; the value of the first takes the place of "X" in the caption,
      that of the second the place of "Y" (see :func:`shown_caption`).
    * ``level``: :data:`FAIL` or :data:`WARNING`, how a failed rule is listed.
    * ``codes``: the element codes the rule applies to.
    * ``when``: condition on the element (an expression); the rule applies
      only where it is true.
    * ``inputs``: ``{name: Each(...)}``, the elements each input runs over.
      The check is made for every combination of their elements.
    * ``check``: expression over the inputs (and ``sr``, ``ss``, ``g``, ``p``)
      that is true when the element passes.
    * ``if_none_found``: what happens when an input finds no element. Where a device above is not
      found for want of a supply, the rule is *Not checked* (or does not apply, with ``'skip'``). Else:
      :data:`FAIL` (the rule fails), ``'pass'`` (it passes) or ``'skip'`` (the rule
      does not apply, as another rule reports it).
    * ``none_found``: what is wrong then, in words for the user, where the rule fails.
    * ``fault_currents``: True if the check needs the fault current at the element. It is
      then *Not checked* where no grid or generator supplies the element, also where only
      solar inverters do.
    * ``smallest_fault``: True if the check needs the smallest fault current, or how long a device
      takes to clear it. Where that current is not known and the one calculated is too high
      (:meth:`FaultZones.smallest_fault_missing`), the rule cannot pass and is *Not checked*. If it
      fails with the current that is too high, it stays failed.
    * ``largest_fault``: True if the check compares with the largest fault current. Where a solar
      inverter feeds the fault too, a rule that passes says that its current is not included.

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
    none_found: str = ''
    limits: tuple = ()
    fault_currents: bool = False
    smallest_fault: bool = False
    largest_fault: bool = False

    def __post_init__(self):
        object.__setattr__(self, 'codes', tuple(self.codes))
        if self.level not in (FAIL, WARNING):
            raise ValueError('Unknown rule level %r' % (self.level,))
        if self.if_none_found not in (FAIL, 'pass', 'skip'):
            raise ValueError('Unknown if_none_found %r' % (self.if_none_found,))

    @property
    def group(self):
        """Group letter of the rule (L, T, P, V or E)"""
        return self.id.split('-')[0]

    @property
    def reads_devices(self):
        """True if the answer depends on the devices that clear a fault at the element"""
        return any(each.over in DEVICE_KINDS for each in self.inputs.values())

    @property
    def per_side(self):
        """True if an element that is fed from both sides is checked for each side: the fault current
        through it and the devices that clear it are not the same there"""
        return self.fault_currents or self.reads_devices

    def expressions(self):
        """All expressions of the rule (for validation)"""
        expressions = [self.check, self.when]
        for each in self.inputs.values():
            expressions += each.expressions()
        return expressions


# Status of a :class:`RuleResult`
PASSED = 'passed'
FAILED = 'failed'
WARNED = 'warning'
NOT_CHECKED = 'not_checked'
PROGRAM_ERROR = 'program_error'


@dataclass(frozen=True)
class RuleResult:
    """Outcome of one rule for one element (ADR 0070 D6). The messages, the
    results overlay and the report are all made from these."""
    rule: Rule
    ekey: tuple       # element key
    status: str
    reason: str = ''  # the missing data of a rule not checked, else what was found where the rule says it


# Line of a Not checked message that names the missing data
MISSING_DATA = 'Missing data: '
# The missing data in a part of the network without supply. Another switch position can
# supply that part, so the text says that only the present one was looked at
_NO_SUPPLY = ', as there is no supply from a grid or generator in the present switch position'
NO_FAULT_CURRENT = 'fault current' + _NO_SUPPLY
NO_INVERTER_FAULT = ('fault current, as only solar inverters supply this part of the network in the present switch '
                     'position, and the fault current of a solar inverter is not calculated')
# The smallest fault current where only generators feed the fault, %s: their names
NO_LOWEST_CURRENT = ('lowest current of %s during a short circuit. Enter Ik lowest, from the short circuit curve in the data '
                     'sheet. The smallest fault current is not known without it')
# A note to a rule that has passed, %s: the names of the inverters
INVERTERS_LEFT_OUT = 'The fault current of solar inverters is not included here: %s'
NO_DEVICE_ABOVE = 'protective device above' + _NO_SUPPLY
NO_EARTHING_SYSTEM = 'earthing system' + _NO_SUPPLY
NO_HV_FAULT = 'voltage from an earth fault on the high voltage side' + _NO_SUPPLY

# Groups: (letter, project setting code on the *Rules Check* page, title)
GROUPS = (('L', 'check_lines', 'Lines'),
          ('T', 'check_transformers', 'Transformers'),
          ('P', 'check_protection', 'Protection and selectivity'),
          ('V', 'check_voltage_loads', 'Voltage and loads'),
          ('E', 'check_earthing', 'Earthing'))
GROUP_SETTING = {letter: code for letter, code, _title in GROUPS}


def shown_caption(rule, rules_settings):
    """Caption of a rule with the limits of the project settings in place of
    "X" and "Y". The caption itself never changes, as the results are kept by it."""
    caption = rule.caption
    for letter, (code, unit) in zip('XY', rule.limits):
        setting = (rules_settings or {}).get(code)
        if setting is not None:
            caption = caption.replace('%s %s' % (letter, unit), '%g %s' % (setting['value'], unit))
    return caption


def rule_title(caption, rule):
    """First line of a rule message: ``<ID> <caption>`` (the caption alone
    without a :class:`Rule`, as for a program error)"""
    return '%s %s' % (rule.id, caption) if rule else caption


# Line of a message that says what was found: what is wrong, or a note where the rule has passed
FOUND = 'Found: '


def rule_message(caption, rule, refs, missing=None, found=None):
    """Text of one rule entry in the rules check results: the ID and
    caption, the standard clause on its own line (when there is one), the
    missing data of a rule not checked (ADR 0065 D3) or what was ``found`` wrong, then the
    elements"""
    lines = [rule_title(caption, rule)]
    if rule and rule.clause:
        lines.append('Standard: ' + rule.clause)
    if missing:
        lines.append(MISSING_DATA + missing)
    if found:
        lines.append(FOUND + found)
    lines.append('Elements: ' + refs)
    return '\n'.join(lines)


def group_enabled(rule, rules_settings):
    """True if the group of a rule is switched on in the *Rules Check*
    settings (a setting that is missing counts as on)"""
    if rule is None:
        return True
    code = GROUP_SETTING.get(rule.group)
    setting = (rules_settings or {}).get(code)
    if setting is None:
        return True
    value = setting['value'] if isinstance(setting, dict) else setting
    return bool(value)


def split_message(text):
    """``(caption, refs)`` of a rule message made by :func:`rule_message`:
    the caption without its ID, and the element references as text"""
    head, refs = text.split('\nElements: ')
    title = head.split('\nStandard: ')[0].split('\n' + MISSING_DATA)[0].split('\n' + FOUND)[0]
    first, _, rest = title.partition(' ')
    letter, _, number = first.partition('-')
    caption = rest if len(letter) == 1 and number.isdigit() else title
    return caption, refs
