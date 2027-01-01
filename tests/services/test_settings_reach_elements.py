# SPDX-License-Identifier: GPL-3.0-or-later
"""The elements use the project settings that undo and redo bring back"""

import pytest

from conftest import SAMPLE


def project_and_lines(runtime):
    project = runtime.get_session().project
    return project, [element for element in project.all_elements() if element.code.startswith('element_line')]


@pytest.mark.parametrize('steps, frequency', [(['history.undo'], 50), (['history.undo', 'history.redo'], 60)])
def test_edit_after_undo_and_redo_of_the_frequency(runtime, steps, frequency):
    """The next edit of a cable is worked out with the frequency of the project"""
    runtime.call('project.open', {'path': SAMPLE})
    uid = next(line.uid for line in project_and_lines(runtime)[1] if line.code == 'element_line_cable')

    def reactance():
        return next(line.fields['x0n_ohm_per_km']['value'] for line in project_and_lines(runtime)[1] if line.uid == uid)

    expected = {50: reactance()}
    runtime.call('project.set_settings', {'values': {'Simulation': {'grid_frequency': 60}}})
    expected[60] = reactance()
    assert expected[60] > expected[50]
    for step in steps:
        runtime.call(step)
    assert reactance() == expected[frequency]
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'length_km': 0.2}})
    assert reactance() == expected[frequency]


def test_first_edit_that_needs_the_frequency_comes_after_the_undo(runtime):
    """No stored value of this line follows from the frequency at first, so undo keeps the element as it is"""
    def reactance(change_settings):
        runtime.call('project.new')
        sheet = runtime.call('project.state')['sheets'][0]['uid']
        runtime.call('drawing.insert', {'sheet': sheet, 'code': 'element_line', 'x': 100, 'y': 80})
        uid = project_and_lines(runtime)[1][0].uid
        runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'return_distance_mm': 100}})
        if change_settings:
            runtime.call('project.set_settings', {'values': {'Simulation': {'grid_frequency': 60}}})
            runtime.call('history.undo')
        runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'return_conductor': 'Not connected'}})
        return project_and_lines(runtime)[1][0].fields['x0e_ohm_per_km']['value']
    expected = reactance(change_settings=False)
    assert expected > 0
    assert reactance(change_settings=True) == expected


def test_every_line_has_the_settings_of_the_project(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    runtime.call('project.set_settings', {'values': {'Simulation': {'grid_frequency': 60}}})
    for method, frequency in (('history.undo', 50), ('history.redo', 60)):
        runtime.call(method)
        project, lines = project_and_lines(runtime)
        assert lines and project.fields['Simulation']['grid_frequency']['value'] == frequency
        assert all(line.kwargs['project_settings'] is project.fields for line in lines)
