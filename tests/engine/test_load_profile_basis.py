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


# The profile that an element uses, if the project does not have the one it names

def _flat(factor):
    return ['Flat %s' % factor, [{'mode': constants.GRAPH_DATATYPE_PROFILE, 'title': '', 'xval': [0, 23], 'yval': [factor, factor]}]]


@pytest.mark.parametrize('stored, factor', [(0, 0.5), ('deleted', 0.5), ('load_prof_1', 0.8), ('first', 0.5)])
def test_a_missing_profile_is_the_first_one_of_the_project(stored, factor):
    # The first of the list, also where load_prof_1 is another one: files must keep their results
    profiles = {'first': _flat(0.5), 'load_prof_1': _flat(0.8)}
    element = StaticGenerator()
    element.fields['load_profile'].update(value=stored, selection_list=profiles)
    network = SimpleNamespace(network=SimpleNamespace(base_elements={(0, 0): element}))
    factors = TimeSeriesStudy(network, None, profiles).load_factors()
    assert factors[0, 0] == pytest.approx([factor]*24)
    # The report names the same one
    row = next(row for row in field_table(element.report_fields()).rows if row.caption == 'Generation Profile')
    assert row.cell.value == 'Flat %s' % factor


def test_new_elements_have_the_default_profile():
    models = [cls() for code, cls in ELEMENT_MODELS.items() if code in constants.LOADPROFILE_CODES]
    assert {model.fields['load_profile']['value'] for model in models} == set(constants.default_load_profile())
