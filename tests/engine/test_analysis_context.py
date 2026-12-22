# SPDX-License-Identifier: GPL-3.0-or-later
"""The values of one analysis and the modules they come from (ADR 0065 P6)"""

import ast
import os

import networkx as nx
import pytest

from gelectrical import analysis, persistence, undo
from gelectrical.model.project import ProjectModel

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODEL = os.path.join(ROOT, 'gelectrical', 'model')
# The modules between the network graph and the rules check. The power model
# and the project are left out: they put the parts together.
MODULES = ('topology', 'protectionduty', 'earthnetworks', 'returnpath', 'earthing', 'itfaults', 'hvfaultchecks',
           'earthingresults', 'shortcircuitdata', 'selectivity', 'analysiscontext', 'earthingrules', 'rulescheck')


def _imports(name):
    """Modules of ``gelectrical.model`` imported by a module, also inside its
    functions"""
    with open(os.path.join(MODEL, name + '.py'), encoding='utf-8') as fp:
        tree = ast.parse(fp.read())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 1:
            found |= {node.module} if node.module else {alias.name for alias in node.names}
    return found


def test_the_calculation_modules_do_not_import_each_other_in_a_circle():
    graph = nx.DiGraph((name, other) for name in MODULES for other in _imports(name) if other in MODULES)
    assert list(nx.simple_cycles(graph)) == []


@pytest.fixture(scope='module')
def analysed():
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(ROOT, 'tests', 'projects', 'cov_multisheet.gepro'))
    analysis.run_analysis(project)
    return project


def test_the_context_belongs_to_the_network_it_was_worked_out_for(analysed):
    context = analysed.analysis
    assert context.network is analysed.networkmodel
    # The rules check reads the context of the results and makes no new one
    boards = context.hv_faults.boards
    analysis.run_rules_check(analysed)
    assert analysed.analysis is context and context.hv_faults.boards is boards
    # A network built again has no analysis yet
    analysed.setup_base_model()
    assert analysed.analysis is None


def test_the_rules_check_runs_without_an_analysis():
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(ROOT, 'tests', 'projects', 'cov_multisheet.gepro'))
    assert project.analysis is None
    project.setup_base_model()
    messages = analysis.run_rules_check(project)
    assert messages['Electrical Rules Check - Failed']
    assert project.analysis.hv_faults.boards == [] and project.analysis.it_faults.second == {}
