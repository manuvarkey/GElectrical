"""Headless coordination data set equals the legacy coordination view (M8).

``gelectrical.model.coordination`` reproduces the curves that
``gelectrical.gtk.view.protection.ProtectionViewDialog`` plots. This test
builds the legacy dialog (never run) for every sheet of the sample and
coverage projects that analyse, with the whole sheet as the selection, and
compares its graph database with the headless graphs.

Needs GTK and a display (``xvfb-run -a pixi run -e test pytest tests/test_coordination_legacy.py``).
"""

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
PROJECTS = ['sample_files/sample.gepro',
            'sample_files/cable_voltage_drop_test/voltage_test.gepro',
            'tests/projects/cov_advanced.gepro',
            'tests/projects/cov_multisheet.gepro',
            'tests/projects/cov_radial_lv.gepro',
            'tests/projects/cov_static_generation.gepro']

gi = pytest.importorskip('gi')
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk  # noqa: E402

from gelectrical import analysis, persistence, undo  # noqa: E402
from gelectrical.model.project import ProjectModel  # noqa: E402
from gelectrical.model import coordination  # noqa: E402

if not Gtk.init_check([])[0]:
    pytest.skip('no display', allow_module_level=True)

from gelectrical.gtk.view.protection import ProtectionViewDialog  # noqa: E402

KINDS = {'line': 'Line protection', 'ground': 'Ground protection'}


@pytest.mark.parametrize('path', PROJECTS)
def test_matches_legacy_view(path):
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(ROOT, path))
    analysis.run_analysis(project, analysis.AnalysisSettings.from_project(project))
    program_state = {'stack': project.stack, 'project_settings': project.fields, 'filename': None}
    compared = 0
    for drawing in project.drawing_models:
        elements = list(drawing.elements)
        dialog = ProtectionViewDialog(None, program_state, elements)
        try:
            headless = coordination.project_dataset(project, elements)
            assert sorted(dialog.graph_database) == sorted(KINDS[k] for k in headless)
            for kind, graph in headless.items():
                title, legacy_models = dialog.graph_database[KINDS[kind]]
                # JSON text: nodes without fault results give NaN markers (NaN != NaN)
                assert json.dumps(coordination.legacy_graph_models(graph)) == json.dumps(legacy_models)
                compared += len(legacy_models)
        finally:
            dialog.dialog_window.destroy()
    assert compared
