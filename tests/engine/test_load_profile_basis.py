# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Power of a load in a time series = rated power x DF x profile. The basis of
the library profiles (core.database.LOAD_PROFILE_BASIS) tells the user which
DF to enter, so this product must hold (ADR 0090 D5)."""

import copy
import os
from types import SimpleNamespace

import pytest

from gelectrical import analysis, persistence, undo
from gelectrical.core import constants
from gelectrical.elementmodel.generator import StaticGenerator
from gelectrical.elementmodel.registry import ELEMENT_MODELS
from gelectrical.model.project import ProjectModel
from gelectrical.model.studies.timeseries import TimeSeriesStudy
from gelectrical.reports.document.fieldrows import field_table

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load_powers(df, profile_factor):
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(ROOT, 'tests', 'projects', 'cov_radial_lv.gepro'))
    profiles = copy.deepcopy(project.loadprofiles)
    for _title, graphs in profiles.values():
        graphs[0]['yval'] = [value*profile_factor for value in graphs[0]['yval']]
    project.loadprofiles.update(profiles)
    loads = [element for drawing in project.drawing_models for element in drawing.elements
             if element.code in ('element_load', 'element_single_phase_load')]
    assert loads
    for element in loads:
        element.fields['scaling']['value'] = df
    settings = analysis.AnalysisSettings.from_project(project)
    settings.pf_method = 'Time series'
    analysis.run_analysis(project, settings)
    # Load powers of the last hour; a motor is also a load of the solver, but has no DF
    model = project.power_networks.load_flow.net
    names = {element.fields['ref']['value'] for element in loads}
    return list(model.res_load['p_mw'][model.load['name'].isin(names)])


def test_df_and_profile_multiply():
    assert _load_powers(0.5, 1) == pytest.approx(_load_powers(1, 0.5))
    assert sum(_load_powers(1, 1)) > 1.5*sum(_load_powers(0.5, 1)) > 0


# A stored element that names no profile of its project

def _flat(factor):
    return ['Flat %s' % factor, [{'mode': constants.GRAPH_DATATYPE_PROFILE, 'title': '', 'xval': [0, 23], 'yval': [factor, factor]}]]


# The first of the list, also where load_prof_1 is another one: files must keep their results
PROFILES = {'first': _flat(0.5), 'load_prof_1': _flat(0.8)}


@pytest.mark.parametrize('stored, factor', [(0, 0.5), ('deleted', 0.5), (None, 0.8), ('load_prof_1', 0.8), ('first', 0.5)])
def test_loading_gives_an_element_a_profile_of_the_project(stored, factor):
    """``None``: the file has no such field, so the element keeps its default"""
    source = ProjectModel(stack=undo.Stack())
    element = StaticGenerator(project_settings=source.fields)
    source.drawing_model.insert_element_at_index(element)
    element.fields['load_profile']['value'] = stored
    source.loadprofiles = PROFILES
    settings, pages = copy.deepcopy(source.get_model())
    pages = dict(pages)
    if stored is None:
        del pages['proj_drawing_page_0.json'][1]['elements'][0]['fields']['load_profile']
    project = ProjectModel(stack=undo.Stack())
    persistence.load_stored(project, {'_file_version': constants.PROJECT_FILE_VER, **settings}, pages)

    loaded, = project.all_elements()
    network = SimpleNamespace(network=SimpleNamespace(base_elements={(0, 0): loaded}))
    factors = TimeSeriesStudy(network, None, project.loadprofiles).load_factors()
    assert factors[0, 0] == pytest.approx([factor]*24)
    # The report names the same one
    row = next(row for row in field_table(loaded.report_fields()).rows if row.caption == 'Generation Profile')
    assert row.cell.value == 'Flat %s' % factor


def test_new_elements_have_the_default_profile():
    models = [cls() for code, cls in ELEMENT_MODELS.items() if code in constants.LOADPROFILE_CODES]
    assert {model.fields['load_profile']['value'] for model in models} == set(constants.default_load_profile())
