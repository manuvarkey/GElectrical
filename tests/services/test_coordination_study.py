# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""``protection.study`` on analysed projects (ADR 0075)"""

import glob
import os

import pytest

from gelectrical.core import constants
from modern.backend.protocol import ServiceError
from modern.backend.services.protection import STUDY_FIELDS

from conftest import ROOT, SAMPLE, wait_job

EARTH_CASES = os.path.join(ROOT, 'tests', 'projects', 'cov_earth_cases.gepro')
# Their short circuit runs stop with an error (three-winding transformer,
# impedance and ward elements), so there are no faults to study
NO_SHORT_CIRCUIT = ('cov_impedance.gepro', 'cov_trafo3w.gepro', 'cov_xward.gepro')
PROJECTS = [path for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'projects', '*.gepro')))
            if os.path.basename(path) not in NO_SHORT_CIRCUIT] + [SAMPLE]
# The runs that the rules check needs, whatever the project has stored
ALL_RUNS = {'powerflow': True, 'sc_sym': True, 'sc_gf': True}
FAULTS = ('ikss_ka_3ph_max', 'ikss_ka_3ph_min', 'ikss_ka_1ph_max', 'ikss_ka_1ph_min', 'ikss_ka_2ph_min',
          'ipss_ka_3ph_max')


def elements_of(runtime):
    return [e for sheet in runtime.call('project.state')['sheets']
            for e in runtime.call('drawing.sheet', {'sheet': sheet['uid']})['elements']]


def analyse(runtime, **options):
    assert wait_job(runtime, runtime.call('analysis.start', options)['job'])['status'] == 'finished'


def opened(runtime, path, **options):
    runtime.call('project.open', {'path': path})
    analyse(runtime, **options)
    return [e['uid'] for e in elements_of(runtime)]


def by_pair(study):
    return {(c['group'], c['device'], c['element']): c for c in study['checks']}


@pytest.mark.parametrize('path', PROJECTS, ids=os.path.basename)
def test_study_agrees_with_results_and_rules(runtime, path):
    """The verdicts equal the results and the rules check, and the strips do
    not contradict them"""
    uids = opened(runtime, path, rules_check=True, settings=ALL_RUNS)
    study = runtime.call('protection.study', {'uids': uids})
    assert study['state'] == 'current'
    results = {uid: {r['code']: r['value'] for r in records}
               for uid, records in runtime.call('analysis.results')['elements'].items()}
    context = runtime_state(runtime).project.analysis
    rules = {(runtime_state(runtime).key_to_uid.get(r.ekey), r.rule.id): r.status for r in context.rule_results}
    worst = {}
    for check in study['checks']:
        bad = [part['status'] for strip in check['strips'] for part in strip['intervals']]
        for rule in check['rules']:
            assert rule['status'] == rules[check['element'], rule['id']]
        if check['group'] == 'selectivity' and check['strips']:
            order = ('Total', 'Partial', 'Not selective')
            worst[check['element']] = max(worst.get(check['element'], 'Total'), check['result'], key=order.index)
            assert (check['result'] == 'Total') == (set(bad) == {'selective'})
        if check['group'] == 'protection' and check['status'] == 'passed':
            assert 'not_protected' not in bad
    for uid, result in worst.items():
        assert result == results[uid]['sel_result']


def runtime_state(runtime):
    return runtime.get_session().analysis


def test_study_without_current_fault_currents(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    elements = elements_of(runtime)
    uids = [e['uid'] for e in elements]
    empty = runtime.call('protection.study', {'uids': uids})
    assert (empty['state'], empty['checks'], empty['ranges']) == ('none', [], [])
    assert set(empty['labels']) == set(uids)
    analyse(runtime)
    assert runtime.call('protection.study', {'uids': uids})['checks']
    # A change of the network: the fault currents no longer hold
    grid = next(e['uid'] for e in elements if e['code'] == 'element_grid')
    runtime.call('drawing.set_fields', {'uids': [grid], 'values': {'vn_kv': 22}})
    stale = runtime.call('protection.study', {'uids': uids})
    assert (stale['state'], stale['checks']) == ('stale', [])
    # Undone, they do again
    runtime.call('history.undo')
    assert runtime.call('protection.study', {'uids': uids})['state'] in ('current', 'edited')
    with pytest.raises(ServiceError):
        runtime.call('protection.study', {'uids': []})


def test_study_follows_an_edit_like_a_new_analysis(runtime):
    """A curve or rating edited after the analysis gives the same checks as
    analysing again"""
    uids = opened(runtime, EARTH_CASES)
    before = runtime.call('protection.study', {'uids': uids})
    pair = next(c for c in before['checks'] if c['group'] == 'selectivity')
    runtime.call('drawing.set_fields', {'uids': [pair['element']], 'values': {'In': 10}})
    edited = runtime.call('protection.study', {'uids': uids})
    assert edited['state'] == 'edited' and edited['checks'] != before['checks']
    analyse(runtime)
    again = runtime.call('protection.study', {'uids': uids})
    assert again['state'] == 'current'
    assert edited['checks'] == again['checks'] and edited['ranges'] == again['ranges']


def test_study_fields_leave_the_fault_currents(runtime):
    """The fields that keep the study valid change no fault current"""
    uids = opened(runtime, EARTH_CASES)
    devices = [e['uid'] for e in elements_of(runtime) if e['code'] in constants.PROTECTION_ELEMENT_CODES]

    def faults():
        return [[r['value'] for r in node['results'] if r['code'] in FAULTS]
                for node in runtime.call('analysis.results')['nodes']]

    before = faults()
    assert before and set(STUDY_FIELDS) == {'pcurve_l', 'pcurve_g', 'In', 'I0', 'Isc', 'prot_curve_type',
                                            'prot_0_curve_type'}
    for uid in devices:
        # In and the trip unit give other curves too
        for values in ({'prot_curve_type': 'D Curve'}, {'In': 20}, {'Isc': 15}, {'I0': 0.1}):
            try:
                runtime.call('drawing.set_fields', {'uids': [uid], 'values': values})
            except ServiceError:
                pass   # not a value of this device
    assert runtime.call('protection.study', {'uids': uids})['state'] == 'edited'
    analyse(runtime)
    assert faults() == before
