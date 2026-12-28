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
    assert set(empty['refs']) == set(uids)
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


def refs_of(runtime):
    return {e['fields']['ref']: e['uid'] for e in elements_of(runtime) if 'ref' in e['fields']}


def test_path_goes_from_the_clearing_device_to_the_next_one(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    uid = refs_of(runtime)
    names = {value: key for key, value in uid.items()}

    def path(ref):
        return [names[u] for u in runtime.call('protection.path', {'uid': uid[ref]})['uids']]

    # HV breaker, transformer, trunking, main LV breaker, without an analysis
    expected = ['Q1', 'T1', 'W5', 'A1-Q1']
    assert path('T1') == expected and path('W5') == expected
    analyse(runtime)
    assert path('T1') == expected
    # A final circuit: nothing below, or the motor of the next board
    assert path('W3')[0] == 'A1-Q3' and 'W3' in path('W3')
    # A device: from the device above it to the next one below
    main = path('A1-Q1')
    assert main[:4] == expected and len(main) == 5 and main[4].startswith('A1-Q')
    # Every path is a selection with checks
    study = runtime.call('protection.study', {'uids': [uid[ref] for ref in expected]})
    assert {c['group'] for c in study['checks']} == {'selectivity', 'protection', 'starting'}
    with pytest.raises(ServiceError):
        grid = next(e['uid'] for e in elements_of(runtime) if e['code'] == 'element_grid')
        runtime.call('protection.path', {'uid': grid})


def test_curves_can_be_referred_to_each_voltage(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    uid = refs_of(runtime)
    uids = [uid[ref] for ref in ('Q1', 'T1', 'A1-Q1')]

    def view(base=None):
        return runtime.call('protection.coordination', {'uids': uids, 'base': base})

    def first_x(data, ref):
        return next(item['model']['xval'][0] for item in data['graphs']['line']['items'] if item['uid'] == uid[ref])

    high = view()
    assert high['voltages'] == sorted(high['voltages'], reverse=True) and len(high['voltages']) == 2
    assert high['base_kv'] == high['voltages'][0]
    low = view(high['voltages'][1])
    ratio = high['voltages'][0]/high['voltages'][1]
    for ref in ('Q1', 'T1', 'A1-Q1'):
        assert first_x(low, ref)/first_x(high, ref) == pytest.approx(ratio, rel=1e-6)
    # Two of the three elements are at the low voltage
    assert view('common')['base_kv'] == high['voltages'][1]
    # A voltage that is not there gives the highest
    assert view(33)['graphs'] == high['graphs']
    with pytest.raises(ServiceError):
        view('high')


@pytest.mark.parametrize('base', (0.415, 0.23))
@pytest.mark.parametrize('names', (('Q2', 'Q3', 'TM'), ('Q6', 'Q7', 'TC')))
def test_strips_lie_on_the_curves_behind_a_single_phase_transformer(runtime, names, base):
    """The two answers fit together: the current from which the lower device trips is at one place
    in both, also with the transformer in the selection"""
    opened(runtime, os.path.join(ROOT, 'tests', 'projects', 'cov_two_wire.gepro'))
    by_ref = {runtime.call('drawing.element', {'uid': e['uid']})['fields'].get('ref'): e['uid'] for e in elements_of(runtime)}
    uids = [by_ref[name] for name in names]
    view = runtime.call('protection.coordination', {'uids': uids, 'base': base})
    study = runtime.call('protection.study', {'uids': uids})
    assert view['base_kv'] == base
    curves = {item['uid']: item['model']['xval'] for item in view['graphs']['line']['items'] if item['role'] == 'device'}
    (check,) = [check for check in study['checks'] if check['group'] == 'selectivity']
    (strip,) = check['strips']
    assert strip['vn_kv'] == 0.23 and strip['share'] == 1
    start = strip['intervals'][0]['i_lo']*strip['vn_curves_kv']/view['base_curves_kv']
    assert start == pytest.approx(min(curves[by_ref[names[1]]]), rel=0.02)
