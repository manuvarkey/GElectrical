# SPDX-License-Identifier: GPL-3.0-or-later
"""A device without a usable trip curve is passed over, and the next device above that has one is used (ADR 0107)"""

import functools
import os

import pytest

from gelectrical import persistence, undo
from gelectrical.analysis import pipeline
from gelectrical.core import constants
from gelectrical.core.database import load_library, validate_database_item
from gelectrical.core.fields import new_project_settings
from gelectrical.elementmodel import registry
from gelectrical.model import ruleinfo
from gelectrical.model.project import ProjectModel
from gelectrical.model.protection import ProtectionModel
from gelectrical.model.topology import CLEARING, OVERCURRENT

from .test_network_lookup import network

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


def clear(project, ref):
    """A custom device whose curves were never entered"""
    device = next(element for element in project.all_elements() if element.fields.get('ref', {}).get('value') == ref)
    device.set_text_field_value('custom', True)
    return device


@functools.cache
def outcomes(*refs, change=spoil):
    """``{(rule, element): (status, reason)}`` of the sample project, and its results, with the
    curves of ``refs`` changed"""
    project = load()
    for ref in refs:
        change(project, ref)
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
    # A correction brings the curve back
    model.data_struct['data']['curve_u'] = good
    model.evaluate_curves({})
    assert model.has_curve


def test_a_good_curve_of_the_device_is_still_used():
    project = load(EARTH_CASES)
    device = spoil(project, 'Q2', 'pcurve_g')
    assert device.line_protection_model is not None and device.ground_protection_model is None
    assert device.curve_missing


# The device that the checks use

FAILED, PASSED, WARNED = ruleinfo.FAILED, ruleinfo.PASSED, ruleinfo.WARNED


@pytest.mark.parametrize('change', [spoil, clear])
def test_the_checks_use_the_next_device_above(change):
    """W2 and A2-Q1 are below A1-Q2, and A1-Q1 is above it"""
    before, results_before = outcomes()
    rules, results = outcomes('A1-Q2', change=change)
    # Overload: A1-Q1 has a higher rating than A1-Q2, and the message names it
    status, reason = rules['L-04', 'W2']
    assert status == FAILED and 'A1-Q1' in reason
    # It does not trip at the smallest fault of W2, so the line is not protected
    assert 'below the curve of A1-Q1' in results['W2']['disc_time_from']['value']
    assert rules['L-09', 'W2'][0] == FAILED
    # The zone of A1-Q1 is now longer, up to the next device below
    assert results['A1-Q1']['ik_min_ka']['value'] == results_before['A1-Q2']['ik_min_ka']['value']
    # Nothing is said about the selectivity of a device without a curve
    assert 'sel_result' not in results['A1-Q2']
    assert rules['P-06', 'A1-Q2'] == (WARNED, '')
    assert not any(rule == 'P-06' for rule, _ref in before)


def test_without_a_curve_further_up_the_checks_fail():
    """Q1 is the first device of the network"""
    rules, results = outcomes('Q1', 'A1-Q1', 'A1-Q2')
    for rule in ('L-05', 'L-06', 'L-09'):
        assert rules[rule, 'W2'][0] == FAILED
    # The nearest one is named
    assert rules['L-04', 'W2'] == (FAILED, 'A1-Q2 has no trip curve')
    assert 'no tripping curve for A1-Q2' in results['W2']['disc_time_from']['value']


def test_earth_fault_is_not_cleared_by_the_utility_where_a_device_is_drawn():
    """UE of T1 is checked with the time in which Q1 clears the fault"""
    project = load()
    clear(project, 'Q1')
    pipeline.run_analysis(project)
    check = next(check for check in project.analysis.hv_faults.ue_by_element.values() if 'Q1' in check.basis)
    assert check.t_f == constants.NEVER_CLEARED_S and 'no tripping curve for Q1' in check.basis


def network_of(*devices):
    """Busbar, devices in series and load: ``(topology, {ref: key})``. ``devices``: ``(ref, kind, line, ground)``"""
    parts = [('G1', 'grid', [1])]
    parts += [(ref, kind, [node, node + 1]) for node, (ref, kind, *_curves) in enumerate(devices, 1)]
    net, keys = network(*parts, ('X1', 'load', [len(devices) + 1]))
    for ref, _kind, line, ground in devices:
        element = net.model.base_elements[keys[ref]]
        element.line_protection_model, element.ground_protection_model = line, ground
    return net.model.topology, keys


CURVE = object()


@pytest.mark.parametrize('devices, clearing, overcurrent', [
    # The device above takes over, over several devices too
    ([('Q1', 'circuitbreaker', CURVE, None), ('Q2', 'circuitbreaker', None, None), ('Q3', 'fuse', None, None)], 'Q1', 'Q1'),
    # None has a curve: the nearest
    ([('Q1', 'circuitbreaker', None, None), ('Q2', 'circuitbreaker', None, None)], 'Q2', 'Q2'),
    ([('Q1', 'circuitbreaker', None, None), ('K1', 'contactor', None, None)], 'Q1', 'Q1'),
    # A ground release alone clears earth faults only
    ([('Q1', 'circuitbreaker', CURVE, None), ('Q2', 'circuitbreaker', None, CURVE)], 'Q2', 'Q1'),
    ([('Q1', 'circuitbreaker', None, CURVE)], 'Q1', 'Q1'),
    # Only contactors: no device at all
    ([('K1', 'contactor', None, None)], None, None),
])
def test_device_above_by_its_curves(devices, clearing, overcurrent):
    topology, keys = network_of(*devices)
    for role, expected in ((CLEARING, clearing), (OVERCURRENT, overcurrent)):
        assert set(topology.devices_above(keys['X1'], role)) == ({keys[expected]} if expected else set())


def test_an_rccb_without_a_curve_is_no_missing_overcurrent_protection():
    topology, keys = network_of(('Q1', 'circuitbreaker', None, None))
    topology.network.base_elements[keys['Q1']].fields['subtype']['value'] = 'RCCB'
    assert set(topology.devices_above(keys['X1'], CLEARING)) == {keys['Q1']}
    assert not topology.devices_above(keys['X1'], OVERCURRENT)


def test_each_supply_needs_a_device_with_a_curve():
    """Q2 has one above it, Q3 none. Then Q3 is returned, so that the checks fail"""
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('Q2', 'circuitbreaker', [2, 4]),
                     ('G2', 'grid', [3]), ('Q3', 'circuitbreaker', [3, 4]), ('X1', 'load', [4]))
    for ref, curve in (('Q1', CURVE), ('Q2', None), ('Q3', None)):
        net.model.base_elements[k[ref]].line_protection_model = curve
        net.model.base_elements[k[ref]].ground_protection_model = None
    for role in (CLEARING, OVERCURRENT):
        assert set(net.model.topology.devices_above(k['X1'], role)) == {k['Q1'], k['Q3']}


def test_a_supply_without_any_device_is_not_left_out():
    """Q3 has no curve. Q1 is above it on the way to G1, but G2 feeds a fault through Q3 alone"""
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 3]), ('G2', 'grid', [3]),
                     ('Q3', 'circuitbreaker', [3, 4]), ('X1', 'load', [4]))
    net.model.base_elements[k['Q3']].line_protection_model = None
    net.model.base_elements[k['Q3']].ground_protection_model = None
    assert set(net.model.topology.devices_above(k['X1'], CLEARING)) == {k['Q1'], k['Q3']}


# Which devices the rule P-06 lists

def device(code, **values):
    element = registry.ELEMENT_MODELS[code](project_settings=new_project_settings())
    for field, value in values.items():
        element.set_text_field_value(field, value)
    return element


CURVES = {'type': 'protection', 'parameters': {}, 'graph_model': [],
          'data': {'curve_u': [['point', 100, 10], ['point', 1000, 0.01]], 'curve_l': [['point', 90, 10], ['point', 900, 0.01]]}}
OFF = {**CURVES, 'data': {'select_expr_list': ['False'], 'curve_u1': CURVES['data']['curve_u'], 'curve_l1': CURVES['data']['curve_l']}}
BROKEN = {**CURVES, 'data': {**CURVES['data'], 'curve_u': [FAULTY]}}


@pytest.mark.parametrize('code, values, missing', [
    ('element_circuitbreaker', {}, False),
    ('element_fuse', {}, False),
    ('element_circuitbreaker', {'subtype': 'RCCB'}, False),
    ('element_contactor', {}, False),
    ('element_contactor', {'trip_unit': True, 'custom': True}, True),
    ('element_circuitbreaker', {'custom': True}, True),
    ('element_fuse', {'custom': True}, True),
    # A breaker needs no earth fault release
    ('element_circuitbreaker', {'custom': True, 'pcurve_l': CURVES}, False),
    ('element_circuitbreaker', {'custom': True, 'pcurve_g': CURVES}, True),
    ('element_circuitbreaker', {'custom': True, 'subtype': 'RCCB', 'pcurve_g': CURVES}, False),
    ('element_circuitbreaker', {'custom': True, 'pcurve_l': CURVES, 'pcurve_g': BROKEN}, True),
    ('element_circuitbreaker', {'custom': True, 'pcurve_l': BROKEN, 'pcurve_g': CURVES}, True),
    # Switched off on purpose
    ('element_circuitbreaker', {'custom': True, 'pcurve_l': CURVES, 'pcurve_g': OFF}, False),
    ('element_circuitbreaker', {'custom': True, 'pcurve_l': OFF, 'pcurve_g': CURVES}, False),
    ('element_circuitbreaker', {'custom': True, 'pcurve_l': OFF, 'pcurve_g': OFF}, True),
])
def test_devices_listed_for_a_missing_curve(code, values, missing):
    assert device(code, **values).curve_missing is missing


# The supplied library

@pytest.mark.parametrize('code', DATABASES)
def test_every_curve_of_the_library_can_be_worked_out(code):
    """With the settings as supplied, and with each setting at each of its other values"""
    faults, checked = [], 0
    for category, items in load_library(DATABASES[code]).items():
        for name, item in items.items():
            element = registry.ELEMENT_MODELS[code](project_settings=new_project_settings())
            for field, value in validate_database_item(element.fields, item, DATABASES[code]).items():
                element.set_text_field_value(field, value)
            for field in ('pcurve_l', 'pcurve_g'):
                if not item.get(field):
                    continue
                checked += 1
                faults += [(category, name, field, *setting) for setting in _faults(element, field)]
    assert checked > 50
    assert not faults


def _faults(element, field):
    """The settings with which a curve has an error: one after the other is changed"""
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
            if model.has_error:
                found.append((code, choice))
        if parameter:
            parameter[2] = supplied
    return found
