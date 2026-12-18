"""model.coordination (M8): coordination data set, headless, and chart fixtures.

Equality with the legacy GTK coordination view was checked by
``tests/test_coordination_legacy.py`` until the GTK application was retired
(M15, ADR 0030; the test is on the ``archive/gtk`` branch).
"""

import importlib.util
import os

import pytest

from gelectrical import analysis, persistence, undo
from gelectrical.core import constants
from gelectrical.model import coordination
from gelectrical.model.project import ProjectModel

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, 'sample_files', 'sample.gepro')


@pytest.fixture(scope='module')
def project():
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, SAMPLE)
    analysis.run_analysis(project)
    return project


def test_sheet_dataset(project):
    elements = list(project.drawing_models[0].elements)
    dataset = coordination.project_dataset(project, elements)
    # The time-current graphs, and the let-through graphs (ADR 0059) of the
    # cables and breakers of the sheet
    assert set(dataset) == {'line', 'ground', 'energy', 'peak'}
    line = dataset['line']
    assert line['x_limits'] == constants.GRAPH_PROT_CURRENT_LIMITS
    assert dataset['ground']['x_limits'] == constants.GRAPH_PROT_CURRENT_LIMITS_G
    roles = [item['role'] for item in line['items']]
    # Legacy order: devices, damage/starting pairs, the disconnection time line, node markers
    assert roles[0] == coordination.ROLE_DEVICE
    assert roles.count(coordination.ROLE_LIMIT) == 1
    assert roles.count(coordination.ROLE_DAMAGE) == roles.count(coordination.ROLE_STARTING)
    assert roles.count(coordination.ROLE_FAULT_MIN) == roles.count(coordination.ROLE_FAULT_MAX) > 0
    limit = line['items'][roles.index(coordination.ROLE_LIMIT)]['model']
    max_disc_time = project.get_project_fields(page='Rules Check')['max_disc_time']['value']
    assert limit['yval'] == [max_disc_time, max_disc_time]
    for item in line['items']:
        if item['role'] == coordination.ROLE_DEVICE:
            model = item['model']
            assert model['mode'] == constants.GRAPH_DATATYPE_POLYGON
            assert elements[item['element']].code in constants.PROTECTION_ELEMENT_CODES
            assert (model['xval'][0], model['yval'][0]) == (model['xval'][-1], model['yval'][-1])


def test_without_elements_shows_nothing():
    assert coordination.coordination_dataset([], 5) == {}


def test_chart_fixtures_up_to_date():
    spec = importlib.util.spec_from_file_location('chart_export', os.path.join(ROOT, 'tools', 'charts', 'export.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.check_fixtures(module.build_fixtures()) == []
