# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Power of a load in a time series = rated power x DF x profile. The basis of
the library profiles (core.database.LOAD_PROFILE_BASIS) tells the user which
DF to enter, so this product must hold (ADR 0090 D5)."""

import copy
import os

import pytest

from gelectrical import analysis, persistence, undo
from gelectrical.model.project import ProjectModel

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
