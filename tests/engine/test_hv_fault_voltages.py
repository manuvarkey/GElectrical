# SPDX-License-Identifier: GPL-3.0-or-later
"""HV earth fault voltages: the value shown is the value checked (ADR 0065 P9).

The results show UE, Uf, U1 and U2 with their permissible values, and the
rules E-14, E-15 and E-22 judge the same voltages. Here the verdict of each
rule is compared with the shown values alone."""

import os

import pytest

from gelectrical import analysis, persistence, undo
from gelectrical.model.project import ProjectModel
from gelectrical.model.hvfaultchecks import Check, worst

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECTS = [os.path.join(ROOT, 'sample_files', 'sample.gepro')] + [
    os.path.join(ROOT, 'tests', 'projects', name + '.gepro')
    for name in ('cov_earth_cases', 'cov_earth_faults', 'cov_earth_topology', 'cov_earthing', 'cov_multisheet')]


def test_the_smallest_margin_counts_and_the_first_on_a_tie():
    slow, fast = Check(150, 100, 5, 'slow'), Check(400, 600, 0.1, 'fast')
    assert (slow.margin, fast.margin) == (-50, 200)
    assert worst([fast, slow]) is slow
    first, second = Check(10, 80, 5, 'first'), Check(20, 90, 5, 'second')
    assert worst([first, second]) is first and worst([second, first]) is second


def _verdicts(messages, rule_id):
    """``{ekey: True (passed) or False (failed)}`` of one rule"""
    found = {}
    for category, items in messages.items():
        for message, elements in items:
            text = message['message'] if isinstance(message, dict) else message
            if text.startswith(rule_id + ' '):
                found.update({tuple(ekey): category.endswith('Passed') for ekey in elements[0][1]})
    return found


@pytest.mark.parametrize('path', PROJECTS, ids=os.path.basename)
def test_the_rules_judge_the_shown_voltages(path):
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, path)
    analysis.run_analysis(project)
    messages = analysis.run_rules_check(project)
    busbars = {ekey: {code: field['value'] for code, field in element.res_fields.items()}
               for ekey, element in project.networkmodel.base_elements.items() if element.code == 'element_busbar'}

    # E-15: Uf of every LV busbar outside a substation
    shown = {ekey: res['uf_v'] <= res['u_tp_v'] for ekey, res in busbars.items() if 'uf_v' in res}
    assert {ekey: ok for ekey, ok in _verdicts(messages, 'E-15').items()} == shown
    # E-22: U1 inside the substation, U2 elsewhere (a transformer is listed
    # only for a substation without a busbar)
    shown = {ekey: res.get('u1_v', res.get('u2_v')) <= res['u12_limit_v']
             for ekey, res in busbars.items() if 'u12_limit_v' in res}
    assert {ekey: ok for ekey, ok in _verdicts(messages, 'E-22').items() if ekey in busbars} == shown
    # E-14: UE at the HV busbars with an earth electrode (a busbar without
    # one shows its limit and has no rule entry)
    checked = {ekey: ok for ekey, ok in _verdicts(messages, 'E-14').items() if ekey in busbars}
    for ekey, ok in checked.items():
        res = busbars[ekey]
        assert ok == (max(res.get('epr_v') or 0, res.get('epr_received_v') or 0) <= res['ue_limit_v'])
