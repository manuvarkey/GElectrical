# SPDX-License-Identifier: GPL-3.0-or-later
"""A faulty trip curve is refused where it comes in. A project that holds one opens with a message"""

import json

import pytest

from conftest import SAMPLE
from modern.backend.protocol import ServiceError

GOOD = [['point', 100, 10], ['point', 1000, 0.01]]


def curve_file(path, upper):
    path.write_text(json.dumps({'type': 'protection', 'parameters': {}, 'data': {'curve_u': upper, 'curve_l': GOOD},
                                'graph_model': []}), encoding='utf-8')
    return str(path)


def device(runtime, ref='A1-Q1'):
    return next(element for element in runtime.get_session().project.all_elements()
                if element.fields.get('ref', {}).get('value') == ref)


def spoil(value):
    for code in [code for code in value['data'] if code.startswith('curve_u')]:
        value['data'][code] = [['point', '1/0', 1], *value['data'][code]]


@pytest.fixture
def custom(runtime, tmp_path):
    """The sample project with A1-Q1 as a custom device with a correct curve"""
    assert runtime.call('project.open', {'path': SAMPLE})['warning'] is None
    uid = device(runtime).uid
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'custom': True}})
    runtime.call('protection.load_curve_file', {'uid': uid, 'curve': 'pcurve_l',
                                                'path': curve_file(tmp_path/'good.json', GOOD)})
    return device(runtime)


@pytest.mark.parametrize('point', [['point', '1/0', 1], ['point', '(1).__class__', 1]])
def test_faulty_file_is_refused(runtime, custom, tmp_path, point):
    before = runtime.call('project.state')
    stored = json.dumps(custom.fields['pcurve_l']['value'])
    with pytest.raises(ServiceError) as error:
        runtime.call('protection.load_curve_file', {'uid': custom.uid, 'curve': 'pcurve_l',
                                                    'path': curve_file(tmp_path/'curve.json', [point, *GOOD])})
    assert error.value.code == 'VALIDATION_ERROR' and 'nothing was changed' in error.value.message
    assert json.dumps(device(runtime).fields['pcurve_l']['value']) == stored
    assert device(runtime).line_protection_model is not None
    after = runtime.call('project.state')
    assert (after['revision'], after['history']) == (before['revision'], before['history'])


def test_correct_file_is_loaded(runtime, custom):
    assert list(device(runtime).line_protection_model.linestring_upper.coords) == [(100, 10), (1000, 0.01)]


def test_library_item_with_a_faulty_curve_is_refused(runtime, monkeypatch):
    """A library of the user can hold one"""
    from modern.backend.services import library
    runtime.call('project.open', {'path': SAMPLE})
    uid = device(runtime).uid
    category = runtime.call('library.catalogue', {'uid': uid})['categories'][0]
    original = library.validate_database_item

    def with_fault(*args):
        values = original(*args)
        spoil(values['pcurve_l'])
        return values
    monkeypatch.setattr(library, 'validate_database_item', with_fault)
    with pytest.raises(ServiceError) as error:
        runtime.call('library.apply', {'uid': uid, 'category': category['category'],
                                       'item': category['items'][0]})
    assert 'nothing was changed' in error.value.message
    assert device(runtime).line_protection_model is not None


def test_project_with_a_faulty_curve_opens_with_a_message(runtime, custom, tmp_path):
    # As an older version could save it
    spoil(custom.fields['pcurve_l']['value'])
    path = str(tmp_path/'faulty.gepro')
    runtime.call('project.save_as', {'path': path})
    warning = runtime.call('project.open', {'path': path})['warning']
    assert 'A1-Q1' in warning and 'Not checked' in warning
    assert device(runtime).line_protection_model is None
    # Nothing is lost when it is saved again
    runtime.call('project.save_as', {'path': path})
    assert '1/0' in json.dumps(device(runtime).fields['pcurve_l']['value'])
    assert runtime.call('project.open', {'path': path})['warning'] == warning
