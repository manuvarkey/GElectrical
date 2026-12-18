"""Wording/value split of the regression baseline (regression-baseline.md 6.2).

Wording differences (captions, units, tooltips, rule messages) may be taken
into the baseline without an ADR; these tests make sure a value or structure
difference is never treated as wording, and that accepting wording leaves
every number as stored. No capture: runs in a moment.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

import canonical  # noqa: E402

FIELD = {'caption': 'Run time series power flow', 'unit': 'MW', 'value': 1.5,
         'status_floating': False, 'selection_list': ['a', 'b']}


def _split(actual, expected, artefact='model.json'):
    wording = []
    diffs = canonical.compare(actual, expected, artefact, wording=wording)
    return diffs, wording


def test_caption_unit_and_flag_are_wording():
    actual = dict(FIELD, caption='Run power flow', unit='MVAr', status_floating=True)
    diffs, wording = _split({'f': actual}, {'f': FIELD})
    assert diffs == []
    assert len(wording) == 3


def test_value_is_never_wording():
    diffs, wording = _split({'f': dict(FIELD, value=1.6)}, {'f': FIELD})
    assert len(diffs) == 1 and wording == []


def test_selection_list_and_structure_are_never_wording():
    actual = dict(FIELD, selection_list=['a', 'b', 'c'])
    diffs, wording = _split({'f': actual, 'g': 1}, {'f': FIELD})
    assert len(diffs) == 2 and wording == []


def test_new_tooltip_key_is_wording():
    diffs, wording = _split({'f': dict(FIELD, tooltip='Fault current')}, {'f': FIELD})
    assert diffs == [] and len(wording) == 1


def test_rule_message_is_wording_only_in_rules():
    rule = {'message': 'Breaker rating < fault level', 'type': 'warning'}
    new = dict(rule, message='Breaker breaking capacity is below the fault current')
    diffs, wording = _split([new], [rule], 'rules.json')
    assert diffs == [] and len(wording) == 1
    assert _split([dict(rule, type='error')], [rule], 'rules.json')[1] == []
    # A 'message' key elsewhere is not wording
    assert _split({'message': 'x'}, {'message': 'y'}, 'pf.json')[1] == []


def test_without_wording_list_everything_fails():
    actual = dict(FIELD, caption='Run power flow')
    assert len(canonical.compare({'f': actual}, {'f': FIELD}, 'model.json')) == 1


def test_apply_wording_keeps_every_value():
    actual = {'f': dict(FIELD, caption='Run power flow', value=99.0, tooltip='T'),
              'extra': 1}
    updated = canonical.apply_wording(actual, {'f': FIELD}, 'model.json')
    assert updated == {'f': dict(FIELD, caption='Run power flow', tooltip='T')}


def test_report_numbers():
    before = 'Q (MW)  1.25  -0.0\nRun time series power flow  True'
    after = 'Q (MVAr)  1.25  0.0\nRun power flow  True'
    assert canonical.text_numbers(before) == canonical.text_numbers(after)
    assert canonical.text_numbers(before) != canonical.text_numbers(after.replace('1.25', '1.26'))
