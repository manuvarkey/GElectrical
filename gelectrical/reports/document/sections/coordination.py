# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Protection coordination: a figure and a table of its checks for each device
that has something to protect or to be selective with (ADR 0078).

A figure shows one device with every device, line, transformer and motor below it
that it is checked with. So each check of the network is on one figure."""

import math

from ....core import constants
from ....model import ruleinfo
from ....model.coordination import base_curves_voltage, coordination_dataset, voltage_bases
from ....model.coordinationstudy import GROUP_EARTH, GROUP_PROTECTION, study
from ..columns import W_NAME, W_NUM, Column, ColumnTable, build_table
from ..content import Cell, Figure, Heading, Text
from ..context import reference
from ..formatting import natural_key
from .base import Option, SectionKind

INTRO = ('Each figure shows one protection device with the devices, lines, transformers and motors below it. A bar shows '
         'the result of a check over the fault current: a tick where it is met, a cross where it is not, a question mark '
         'where it is not proven. The black mark on a bar is the selectivity limit Is.')
MAX_BELOW = 8   # elements below the device in one figure, to keep the curves apart
# Style of a verdict, as in the section of the rules check
STATUS = {ruleinfo.PASSED: 'passed', ruleinfo.WARNED: 'warning', ruleinfo.FAILED: 'failed',
          ruleinfo.NOT_CHECKED: 'not_checked', ruleinfo.PROGRAM_ERROR: 'not_checked'}

TABLE = ColumnTable('coordination_checks', 'Checks', (
    Column('group', 'Check', weight=16),
    Column('element', 'With', weight=W_NAME),
    Column('result', 'Result', weight=20),
    Column('ik_min', 'Ik min', 'kA', decimals=2, weight=W_NUM + 1),
    Column('ik_max', 'Ik max', 'kA', decimals=2, weight=W_NUM + 1),
    Column('is', 'Is', 'kA', decimals=2, weight=W_NUM + 1),
    Column('reason', 'Reason', weight=20, fill=True)))


def _ka(current):
    """A current (A) in kA with two decimals, or with three figures where it is
    small: an earth fault of 1.08 A is 0.00108 kA, not 0.00. Empty if it is not
    known; 0 (an earth fault with no way back) is shown."""
    if current is None:
        return ''
    decimals = 2 - math.floor(math.log10(current/1000)) if 0 < current < 100 else 2
    return Cell(current/1000, decimals=decimals, fixed=True)


def _rows(checks, elements):
    rows = []
    for check in checks:
        strips = check['strips']
        # Behind a transformer a check has a strip for each type of fault. The
        # table has the largest fault and the smallest limit of them.
        limits = [strip['is_a'] for strip in strips if strip['is_a'] is not None]
        lowest = [strip['ik_min_a'] for strip in strips if strip['ik_min_a'] is not None]
        highest = max((strip['i_max_a'] for strip in strips), default=None)
        rows.append({'group': check['group_label'], 'element': reference(elements[check['element']]),
                     'result': Cell(check['verdict'], status=STATUS[check['status']]),
                     'ik_min': _ka(min(lowest, default=None)),
                     'ik_max': _ka(highest),
                     'is': _ka(min(limits, default=None)),
                     'reason': '; '.join(check['reasons'])})
    return rows


def _parts(checks):
    """The checks in parts with at most ``MAX_BELOW`` lower elements each"""
    below = list(dict.fromkeys(check['element'] for check in checks))
    for start in range(0, len(below), MAX_BELOW):
        chosen = set(below[start:start + MAX_BELOW])
        yield [check for check in checks if check['element'] in chosen]


def _from_supply(by_device, elements):
    """The upper devices from the supply down: each device before those below it,
    and devices at the same level by reference"""
    order = []

    def add(keys):
        for key in sorted(set(keys), key=lambda key: natural_key(reference(elements[key]))):
            if key in by_device and key not in order:
                order.append(key)
                add(check['element'] for check in by_device[key])

    below = {check['element'] for checks in by_device.values() for check in checks}
    add(key for key in by_device if key not in below)
    add(by_device)   # devices in a ring have no first one
    return order


class CoordinationSection(SectionKind):
    kind = 'coordination'
    label = default_title = 'Protection coordination'
    needs_results = True
    options = (
        Option('ground', 'Earth fault figures', True,
               tooltip='Figures with the ground curves, where a ground release or an RCD takes part.'),
        Option('final', 'All final circuits', False,
               tooltip='Also devices that protect only lines, without a failed check.'))

    def build(self, context, section):
        network = context.analysis.network
        found = study(context.analysis, list(network.base_elements), context.settings['Simulation'], context.rules_settings)
        ranges = {item['ekey']: item for item in found['ranges']}
        # Step 1: the checks of each upper device
        by_device = {}
        for check in found['checks']:
            by_device.setdefault(check['device'], []).append(check)
        blocks, left_out, unchecked = [], [], []
        for number, device in enumerate(_from_supply(by_device, network.base_elements)):
            checks = by_device[device]
            name = reference(network.base_elements[device])
            # Step 2: a device that only protects lines, without a failure, adds little
            if not section.option('final') and all(check['group'] == GROUP_PROTECTION and
                                                   check['status'] in (ruleinfo.PASSED, ruleinfo.NOT_CHECKED) and
                                                   network.base_elements[check['element']].code in constants.LINE_ELEMENT_CODES
                                                   for check in checks):
                left_out.append(name)
                if any(check['status'] == ruleinfo.NOT_CHECKED for check in checks):
                    unchecked.append(name)
                continue
            # Step 3: the figures of all faults, then those of earth faults
            earth = [check for check in checks if check['group'] == GROUP_EARTH]
            line = [check for check in checks if check['group'] != GROUP_EARTH]
            for ground, chosen in ((False, line), (True, earth if section.option('ground') else [])):
                parts = list(_parts(chosen))
                for index, part in enumerate(parts):
                    title = name + (' - Earth faults' if ground else '')
                    title += ' (%d of %d)' % (index + 1, len(parts)) if len(parts) > 1 else ''
                    anchor = 'coordination-%d-%d%s' % (number + 1, index + 1, '-earth' if ground else '')
                    blocks += [Heading(title, anchor), *self._figure(context, device, part, ranges, ground),
                               build_table(TABLE, _rows(part, network.base_elements), TABLE.keys)]
        if not blocks:
            return None
        notes = [INTRO]
        if left_out:
            notes.append('Not shown, as they protect only lines and no check fails: %s.' % ', '.join(left_out))
        if unchecked:
            notes.append('Of these, a line could not be checked below: %s.' % ', '.join(unchecked))
        return [Text(tuple(notes)), *blocks]

    @staticmethod
    def _figure(context, device, checks, ranges, ground):
        """The figure of a device, none if nothing can be compared"""
        from ...coordinationgraph import build_plot, data_url, draw_plot
        if not any(strip['intervals'] for check in checks for strip in check['strips']):
            return []
        network = context.analysis.network
        keys = list(dict.fromkeys([device, *(check['element'] for check in checks)]))
        elements = {key: network.base_elements[key] for key in keys}
        base_kv = voltage_bases(list(elements.values()))[1]
        limits = [(reference(element), element.res_fields['disc_time_limit']['value']) for element in elements.values()
                  if (element.res_fields.get('disc_time_limit') or {}).get('value')]
        graphs = coordination_dataset(list(elements.values()), context.rules_settings['max_disc_time']['value'],
                                      context.settings['Simulation']['grid_frequency']['value'], disc_limits=limits,
                                      base_kv=base_kv)
        plot = build_plot(graphs, checks, [ranges[key] for key in keys if key in ranges], elements, base_kv, ground,
                          base_curves_voltage(list(elements.values()), base_kv))
        return [Figure(data_url(draw_plot(plot, context.graph_font or ('', 7))))]
