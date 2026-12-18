"""Every analysis result has a tooltip of its own (AGENTS.md, user-facing text).

The inspector shows the tooltip on each result row; the calculations leave
it out and ``ProjectModel.update_results`` fills it in from
``elementmodel.tooltips.RESULT_TOOLTIPS``."""

import os

import pytest

from gelectrical import analysis, persistence, undo
from gelectrical.model.project import ProjectModel
from gelectrical.elementmodel.tooltips import result_tooltip

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECTS = [os.path.join(ROOT, 'sample_files', 'sample.gepro'),
            os.path.join(ROOT, 'tests', 'projects', 'cov_earthing.gepro'),
            os.path.join(ROOT, 'tests', 'projects', 'cov_generation.gepro')]


def _analysed(path, pf_method=None):
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, path)
    settings = analysis.AnalysisSettings.from_project(project)
    if pf_method:
        settings.pf_method = pf_method
    analysis.run_analysis(project, settings)
    return project


def _result_owners(project):
    """(owner, res_fields) of every element and result node"""
    owners = [(element.code, element.res_fields) for drawing in project.drawing_models
              for element in drawing.elements if element.res_fields]
    owners += [('node %s' % node, res) for node, res in project.powermodel.node_results.items()]
    return owners


@pytest.mark.parametrize('pf_method', ['Power flow', 'Time series'])
@pytest.mark.parametrize('path', PROJECTS, ids=os.path.basename)
def test_every_result_has_its_own_tooltip(path, pf_method):
    project = _analysed(path, pf_method)
    owners = _result_owners(project)
    assert owners
    for owner, res_fields in owners:
        seen = dict()
        for code, field in res_fields.items():
            tooltip = field.get('tooltip')
            assert tooltip, 'no tooltip: %s %s' % (owner, code)
            assert tooltip not in seen, 'shared tooltip: %s %s and %s' % (owner, code, seen.get(tooltip))
            seen[tooltip] = code


def test_time_series_tooltips_name_the_extreme():
    # In a time series *_max is the extreme over the time steps
    assert 'over the time series' in result_tooltip('element_line_cable', 'loading_percent_max', True)
    assert 'over the time series' not in result_tooltip('element_line_cable', 'loading_percent_max', False)
    # Lowest, not highest, power factor (code pf_max, caption "PF (min)")
    assert result_tooltip('element_grid', 'pf_max', True).startswith('Lowest')


def test_unknown_result_has_no_tooltip():
    assert result_tooltip('element_load', 'no_such_result') == ''
