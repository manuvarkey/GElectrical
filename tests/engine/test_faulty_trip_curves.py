# SPDX-License-Identifier: GPL-3.0-or-later
"""A trip curve that cannot be worked out is not used at all, and checks that need it are Not checked"""

import functools
import json
import os

import pytest

from gelectrical import persistence, undo
from gelectrical.analysis import pipeline
from gelectrical.core.database import load_library, validate_database_item
from gelectrical.core.fields import new_project_settings
from gelectrical.elementmodel import registry
from gelectrical.model import ruleinfo
from gelectrical.model.librarycheck import faulty_curve_message, old_curve_message
from gelectrical.model.project import ProjectModel
from gelectrical.model.protection import ProtectionModel

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, 'sample_files', 'sample.gepro')
EARTH_CASES = os.path.join(ROOT, 'tests', 'projects', 'cov_earth_cases.gepro')
FAULTY = ['point', '1/0', 1]
DATABASES = {code: registry.ELEMENT_MODELS[code](project_settings=new_project_settings()).database_path
             for code in ('element_circuitbreaker', 'element_fuse')}


def load(path=SAMPLE):
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, str(path))
    return project


def spoil(project, ref, field='pcurve_l'):
    """Put a point that cannot be worked out in the upper curve of a device, and return the device"""
    device = next(element for element in project.all_elements()
                  if element.fields.get('ref', {}).get('value') == ref and field in element.fields)
    device.fields['custom']['value'] = True
    curves = device.fields[field]['value']['data']
    for code in [code for code in curves if code.startswith('curve_u')]:
        curves[code] = [FAULTY, *curves[code]]
    device.calculate_parameters()
    return device


@functools.cache
def outcomes(ref=None):
    """``{(rule, element): (status, reason)}`` of the sample project, and its overlay values and
    results, with a faulty curve in ``ref``"""
    project = load()
    if ref:
        spoil(project, ref)
    pipeline.run_analysis(project)
    project.run_rulescheck()
    elements = project.networkmodel.base_elements
    rules = {(result.rule.id, elements[result.ekey].fields['ref']['value']): (result.status, result.reason)
             for result in project.analysis.rule_results}
    results = {element.fields['ref']['value']: element.res_fields for element in elements.values() if 'ref' in element.fields}
    return rules, results


# The curve itself

@pytest.mark.parametrize('faulty', [
    ['point', 'f.missing*2', 1],            # a field that is not there
    FAULTY,
    ['point', float('nan'), 1],
    ['no such function', 1, 1],
    ['point', 1],                           # a value too few
])
def test_no_part_of_a_faulty_curve_is_used(faulty):
    good = [['point', 20, 1], ['point', 30, 0.1]]
    model = ProtectionModel('Curve', {}, {'curve_u': [*good, faulty], 'curve_l': good})
    model.evaluate_curves({})
    assert not model.has_curve
    assert model.linestring_upper.is_empty and model.linestring_lower.is_empty and model.polygon.is_empty
    assert model.fault
    # A correction brings the curve back
    model.data_struct['data']['curve_u'] = good
    model.evaluate_curves({})
    assert model.has_curve and not model.fault


@pytest.mark.parametrize('field', ['pcurve_l', 'pcurve_g'])
def test_device_with_one_faulty_curve_has_no_curves(field):
    """The first release to trip clears a fault. Without one of the curves it is not known which one that is"""
    project = load(EARTH_CASES)
    device = next(element for element in project.all_elements() if element.fields.get('ref', {}).get('value') == 'Q2')
    assert device.line_protection_model and device.ground_protection_model
    stored = json.dumps(device.fields[field]['value']['data'])
    spoil(project, 'Q2', field)
    assert device.line_protection_model is None and device.ground_protection_model is None
    # The stored data stays as it is, so the user can correct it
    assert json.dumps(device.fields[field]['value']['data']).replace('["point", "1/0", 1], ', '') == stored


# The checks

def test_checks_of_a_line_below_the_device_are_not_checked():
    rules, _results = outcomes('A1-Q2')
    for rule in ('L-04', 'L-05', 'L-06', 'L-09'):
        status, reason = rules[rule, 'W2']
        assert (status, reason) == (ruleinfo.NOT_CHECKED, 'trip curve of A1-Q2, as the stored curve has an error')


@pytest.mark.parametrize('ref, devices', [('A1-Q1', ('A1-Q1', 'A1-Q2', 'A1-Q3', 'A1-Q4')), ('A1-Q2', ('A1-Q2', 'A2-Q1'))])
def test_selectivity_with_the_device_is_not_checked(ref, devices):
    """The device is not passed over: the selectivity with the next device above says nothing"""
    rules, results = outcomes(ref)
    for device in devices:
        for rule in ('P-04', 'P-05'):
            assert rules[rule, device] == (ruleinfo.NOT_CHECKED, 'trip curve of %s, as the stored curve has an error' % ref)
        assert results[device]['sel_result']['value'] is None and 'sel_is_ka' not in results[device]
        assert ref in results[device]['sel_missing']['value']


@pytest.mark.parametrize('ref', ['A1-Q1', 'A1-Q2', 'A1-Q3'])
def test_a_faulty_curve_passes_and_fails_nothing(ref):
    before, _results = outcomes()
    after, _results = outcomes(ref)
    changed = {key: after.get(key, ('gone',))[0] for key in before if after.get(key, ('gone',))[0] != before[key][0]}
    assert changed and set(changed.values()) == {ruleinfo.NOT_CHECKED}
    # P-05 had nothing to say where P-04 failed. Now both are not known
    assert set(before) <= set(after)
    assert {after[key][0] for key in set(after) - set(before)} <= {ruleinfo.NOT_CHECKED}


def test_voltage_above_the_limit_of_an_unknown_fault_duration_is_not_checked():
    """Q1 clears the earth faults of T1. UE is above the limit of a fault that is never cleared, and
    whether it is above that of the real duration is not known. U1 is below all limits"""
    rules, _results = outcomes('Q1')
    status, reason = rules['E-14', 'T1']
    assert status == ruleinfo.NOT_CHECKED and 'trip curve of Q1' in reason
    assert rules['E-22', 'T1'][0] == ruleinfo.PASSED


def test_zone_of_the_device_above_still_ends_at_the_device():
    assert outcomes('A1-Q2')[1]['A1-Q1']['ik_min_ka']['value'] == outcomes()[1]['A1-Q1']['ik_min_ka']['value']


# The message

def test_message_names_the_device():
    project = load()
    assert faulty_curve_message(project) is None
    spoil(project, 'A1-Q1')
    assert 'A1-Q1' in faulty_curve_message(project) and 'A1-Q2' not in faulty_curve_message(project)
    # One message for a device is enough
    assert 'A1-Q1' not in (old_curve_message(project) or '')


# The supplied library

@pytest.mark.parametrize('code', DATABASES)
def test_every_curve_of_the_library_can_be_worked_out(code):
    """With the settings as supplied, and with each setting at each of its other values"""
    faults, checked = {}, 0
    for category, items in load_library(DATABASES[code]).items():
        for name, item in items.items():
            element = registry.ELEMENT_MODELS[code](project_settings=new_project_settings())
            for field, value in validate_database_item(element.fields, item, DATABASES[code]).items():
                element.set_text_field_value(field, value)
            for field in ('pcurve_l', 'pcurve_g'):
                if not item.get(field):
                    continue
                checked += 1
                for setting, fault in _faults(element, field):
                    faults[category, name, field, setting] = fault
    assert checked > 50
    assert not faults


def _faults(element, field):
    """``[(setting, fault)]`` of a curve: one setting after the other is changed"""
    model = ProtectionModel.new_from_data(element.fields[field]['value'])
    parameters = model.data_struct['parameters']
    found = []
    for code, parameter in [(None, None), *parameters.items()]:
        supplied = parameter[2] if parameter else None
        if isinstance(supplied, bool):
            choices = [not supplied]
        else:
            choices = (parameter[3] or []) if parameter else [None]
        for choice in choices:
            if parameter:
                parameter[2] = choice
            model.evaluate_curves(element.fields)
            if model.fault:
                found.append(((code, choice), model.fault))
        if parameter:
            parameter[2] = supplied
    return found
