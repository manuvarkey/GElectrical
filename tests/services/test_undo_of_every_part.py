# SPDX-License-Identifier: GPL-3.0-or-later
"""Undo, redo, saving and opening reach every part of a project.

The list of the parts comes from what the project stores, so a new part without
a change in ``CHANGES`` makes a test fail. The same change shows a part that was
forgotten in the snapshot of ``modern/backend/document.py``: undo does not bring
it back, or the command does not count as a change of the project."""

import copy
import json
import os
import sys

import pytest

from modern.backend.document import storage_model

from conftest import MULTISHEET, ROOT

sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))
import capture  # noqa: E402

# Attributes of a project that are stored. All others are the state of the
# program: undo leaves them alone, or works them out again
STORED_ATTRIBUTES = {'fields', 'loadprofiles', 'earth_networks', 'earth_links', 'report', 'designs', 'drawing_models'}
OTHER_ATTRIBUTES = {'element_models', 'program_settings', 'drawing_model', 'page_no', 'status', 'networkmodel',
                    'power_networks', 'results', '_analysis'}


# -- the state of a project ---------------------------------------------------

def stored_parts(project):
    """``{name: data}`` of all that a project stores, as plain data. The settings have one part for each page, and
    the sheets one for each kind of data on them"""
    settings, pages = storage_model(project)
    parts = {'settings page ' + page: fields for page, fields in settings.pop('proj_fields').items()}
    parts.update(settings)
    for name, data in pages:
        if name.startswith('proj_drawing_page_'):
            for key, value in data[1].items():
                parts.setdefault('sheets: ' + key, []).append(value)
        else:
            parts[name] = data
    return json.loads(json.dumps(parts))


def shown_fields(project):
    """What the fields offer and whether they can be edited: not stored, but undo has to bring it back too"""
    groups = [*project.fields.values(), *(sheet.fields for sheet in project.drawing_models),
              *(element.fields for element in project.all_elements())]
    return copy.deepcopy([{code: [field.get(key) for key in ('status_enable', 'status_inactivate', 'selection_list')]
                           for code, field in fields.items()} for fields in groups])


def state(runtime):
    def read():
        project = runtime.get_session().project
        return {**stored_parts(project), 'shown fields': shown_fields(project)}
    return runtime.run_on_owner(read).result()


def differences(a, b):
    """The names of the parts that differ"""
    return {name for name in {*a, *b} if a.get(name) != b.get(name)}


# -- one change of each part, by the commands of the app ----------------------

def sheets(runtime):
    return [sheet['uid'] for sheet in runtime.call('project.state')['sheets']]


def element(runtime, code):
    return next(e.uid for e in runtime.get_session().project.all_elements() if e.code == code)


def networks(runtime):
    return [{key: item[key] for key in ('uid', 'name', 'r_earth', 'notes')} for item in runtime.call('earthnetworks.get')]


def set_page(page, code, value):
    return lambda runtime: runtime.call('project.set_settings', {'values': {page: {code: value}}})


def set_load_profiles(runtime):
    profiles = runtime.call('loadprofiles.get')
    profiles['new'] = ['New', [{'mode': 1, 'title': 'New', 'xval': [0, 23], 'yval': [0.5, 1]}]]
    runtime.call('loadprofiles.set', {'profiles': profiles})


def set_networks(runtime):
    runtime.call('earthnetworks.set', {'networks': [*networks(runtime), {'name': 'New', 'r_earth': 7}]})


def set_links(runtime):
    a, b = [item['uid'] for item in networks(runtime)][:2]
    runtime.call('earthnetworks.set', {'networks': networks(runtime), 'links': [{'a': a, 'b': b, 'r_ohm': 3}]})


def set_report(runtime):
    definition = runtime.call('report.definition')['definition']
    runtime.call('report.set_definition', {'definition': {**definition, 'title': definition['title'] + ' changed'}})


def add_earthing_layout(runtime):
    runtime.call('earthing_design.add_layout', {'name': 'New'})


def set_sheet_name(runtime):
    runtime.call('drawing.set_sheet_fields', {'sheet': sheets(runtime)[0], 'values': {'name': 'Renamed'}})


def set_element(runtime):
    uid = element(runtime, 'element_line_cable')
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'length_km': 0.321}})


# {part: its change}
CHANGES = {
    'settings page Information': set_page('Information', 'project_name', 'Changed'),
    'settings page Simulation': set_page('Simulation', 'grid_frequency', 60),
    'settings page Earthing': set_page('Earthing', 'soil_resistivity', 321),
    'settings page Rules Check': set_page('Rules Check', 'line_max_loss', 4),
    'proj_loadprofiles.json': set_load_profiles,
    'proj_earth_networks': set_networks,
    'proj_earth_links': set_links,
    'proj_report': set_report,
    'proj_design_earthing.json': add_earthing_layout,
    'proj_drawing_names': lambda runtime: runtime.call('drawing.add_sheet'),
    'sheets: uid': lambda runtime: runtime.call('drawing.reorder_sheet', {'sheet': sheets(runtime)[0], 'index': 1}),
    'sheets: fields': set_sheet_name,
    'sheets: elements': set_element,
}


def remove_network_in_use(runtime):
    used = next(item['uid'] for item in runtime.call('earthnetworks.get') if item['members'])
    runtime.call('earthnetworks.set', {'networks': [item for item in networks(runtime) if item['uid'] != used]})


def remove_load_profile_in_use(runtime):
    profiles = runtime.call('loadprofiles.get')
    used = next(e.fields['load_profile']['value'] for e in runtime.get_session().project.all_elements()
                if 'load_profile' in e.fields)
    del profiles[used]
    runtime.call('loadprofiles.set', {'profiles': profiles})


# Changes that reach other parts as well
FURTHER_CHANGES = {
    'remove a sheet': lambda runtime: runtime.call('drawing.remove_sheet', {'sheet': sheets(runtime)[1]}),
    'insert an element': lambda runtime: runtime.call('drawing.insert', {
        'sheet': sheets(runtime)[0], 'code': 'element_grid', 'x': 5000, 'y': 5000}),
    'delete an assembly': lambda runtime: runtime.call('drawing.delete', {
        'uids': [element(runtime, 'element_assembly')]}),
    'remove an earth network in use': remove_network_in_use,
    'remove a load profile in use': remove_load_profile_in_use,
    'renumber all': lambda runtime: runtime.call('drawing.renumber', {'mode': 'All'}),
}


@pytest.fixture
def project(runtime):
    """A project that has every part, also those that are only stored when they are set"""
    runtime.call('project.open', {'path': MULTISHEET})
    for change in (set_networks, set_links, set_report, add_earthing_layout):
        change(runtime)
    return runtime


# -- tests --------------------------------------------------------------------

def test_every_stored_part_has_a_change(project):
    assert set(state(project)) - {'shown fields'} == set(CHANGES)


def test_every_attribute_of_a_project_is_known(project):
    """An optional part is stored only when it is set, so the test above does not see a new one. For a new stored
    attribute: set it in the fixture ``project``, and add its change"""
    assert set(vars(project.get_session().project)) == STORED_ATTRIBUTES | OTHER_ATTRIBUTES


@pytest.mark.parametrize('name', [*CHANGES, *FURTHER_CHANGES])
def test_undo_and_redo(project, name):
    before, entries = state(project), project.call('history.state')['undo_count']
    {**CHANGES, **FURTHER_CHANGES}[name](project)
    after = state(project)
    assert differences(before, after) - {'shown fields'}, 'nothing was changed'
    if name in CHANGES:
        assert name in differences(before, after)
    assert project.call('history.state')['undo_count'] == entries + 1
    for _ in range(2):
        project.call('history.undo')
        assert differences(state(project), before) == set()
        project.call('history.redo')
        assert differences(state(project), after) == set()


@pytest.mark.parametrize('path', [pytest.param(path, id=capture.project_name(path))
                                  for path in capture.default_projects()])
def test_undo_all_and_redo_all(runtime, path):
    """The same edits in each project of the baseline. Every step back and forth gives the complete project of
    that step again"""
    runtime.call('project.open', {'path': path})
    sheet = sheets(runtime)[0]

    def elements():
        return runtime.call('drawing.sheet', {'sheet': sheet})['elements']

    # Step 1: the edits, with the project after each of them
    states, labels = [state(runtime)], []
    def edit(method, **params):
        labels.append(runtime.call(method, params)['label'])
        states.append(state(runtime))

    count = len(elements())
    for x in (5000, 5200):
        edit('drawing.insert', sheet=sheet, code='element_load', x=x, y=5000)
    assert [item['code'] for item in elements()[count:]] == ['element_load', 'element_load']
    named = next(item['uid'] for item in elements() if 'ref' in item['fields'])
    edit('drawing.set_fields', uids=[named], values={'ref': 'UNDO-TEST'})
    assert runtime.call('drawing.element', {'uid': named})['fields']['ref'] == 'UNDO-TEST'
    first, *others = [item['uid'] for item in elements()]
    edit('drawing.delete', uids=[first])
    assert [item['uid'] for item in elements()] == others
    edit('drawing.renumber', mode='All')
    assert all(labels)

    # Step 2: undo all, redo all, undo all
    last = len(labels)
    for order, method in ((range(last - 1, -1, -1), 'undo'), (range(1, last + 1), 'redo'),
                          (range(last - 1, -1, -1), 'undo')):
        for number in order:
            runtime.call('history.' + method)
            assert differences(state(runtime), states[number]) == set()
        history = runtime.call('history.state')
        assert not history['can_' + method] and history[('redo' if method == 'undo' else 'undo') + '_count'] == last


def test_save_and_open(project, tmp_path):
    for change in CHANGES.values():
        change(project)
    saved = state(project)
    path = str(tmp_path / 'saved.gepro')
    project.call('project.save_as', {'path': path})
    project.call('project.new')
    assert differences(state(project), saved)
    project.call('project.open', {'path': path})
    assert differences(state(project), saved) == set()
