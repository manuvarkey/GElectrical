# SPDX-License-Identifier: GPL-3.0-or-later
"""The values of one analysis and the modules they come from (ADR 0065 P6)"""

import ast
import os

import networkx as nx
import pytest

from gelectrical import analysis, persistence, undo
from gelectrical.model.earthing import EarthingModel
from gelectrical.model.project import ProjectModel
from gelectrical.model.protectionduty import NodeFaults, largest
from gelectrical.model.returnpath import ReturnPathModel, model, zones

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODEL = os.path.join(ROOT, 'gelectrical', 'model')
# The modules between the network graph and the rules check. The power model
# and the project are left out: they put the parts together.
MODULES = ('topology', 'protectionduty', 'earthnetworks', 'returnpath', 'earthing', 'itfaults', 'hvfaultchecks',
           'earthingresults', 'shortcircuitdata', 'faultzones', 'letthrough', 'disconnection', 'selectivity',
           'protectionresults', 'analysiscontext', 'earthingrules', 'rulescheck',
           'returnpath.sections', 'returnpath.solver', 'returnpath.zones', 'returnpath.model')


def _imports(name):
    """Modules of ``gelectrical.model`` imported by a module, also inside its
    functions. A module in a package is written as ``package.module``."""
    path = os.path.join(MODEL, *name.split('.'))
    is_package = os.path.isdir(path)
    with open(os.path.join(path, '__init__.py') if is_package else path + '.py', encoding='utf-8') as fp:
        tree = ast.parse(fp.read())
    # The package that ``from . import`` means: [] is gelectrical.model
    package = name.split('.') if is_package else name.split('.')[:-1]
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and 1 <= node.level <= len(package) + 1:
            base = package[:len(package) + 1 - node.level]
            names = [node.module] if node.module else [alias.name for alias in node.names]
            found |= {'.'.join(base + [module]) for module in names}
    return found


def _import_graph():
    return nx.DiGraph((name, other) for name in MODULES for other in _imports(name) if other in MODULES)


def test_the_calculation_modules_do_not_import_each_other_in_a_circle():
    graph = _import_graph()
    assert set(graph) == set(MODULES)
    assert list(nx.simple_cycles(graph)) == []


def test_the_modules_of_the_return_path_build_on_each_other():
    # A section knows no zone, and the solver knows no network (ADR 0065 P3)
    graph = _import_graph()
    assert set(graph['returnpath']) >= {'returnpath.sections', 'returnpath.solver', 'returnpath.zones',
                                        'returnpath.model'}
    assert nx.descendants(graph, 'returnpath.sections') == set()
    assert nx.descendants(graph, 'returnpath.solver') == {'returnpath.sections'}
    assert nx.descendants(graph, 'returnpath.zones') == {'returnpath.sections', 'returnpath.solver', 'earthnetworks'}
    assert 'returnpath' not in nx.descendants(graph, 'returnpath.model')


def test_the_disconnection_rules_do_not_depend_on_selectivity_code():
    # Not through another module either (ADR 0065 P10)
    graph = _import_graph()
    for name in ('disconnection', 'faultzones', 'letthrough'):
        assert 'selectivity' not in nx.descendants(graph, name)
    assert 'selectivity' not in graph['rulescheck']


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


@pytest.mark.parametrize('name, node_sets', [('tests/projects/cov_multisheet', None), ('sample_files/sample', 2)])
def test_one_return_path_model_serves_the_whole_run(monkeypatch, name, node_sets):
    zones_built, earth_models = [], []
    earth_zones, earth_model = zones.earth_zones, zones.analysis_earth_model
    monkeypatch.setattr(zones, 'earth_zones', lambda network, nodes: (
        zones_built.append(frozenset(nodes)) or earth_zones(network, nodes)))
    monkeypatch.setattr(model, 'analysis_earth_model', lambda *args: (
        earth_models.append(args) or earth_model(*args)))
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(ROOT, *name.split('/')) + '.gepro')
    analysis.run_analysis(project)
    analysis.run_rules_check(project)
    project.analysis.earthing.network_potentials()
    context = project.analysis
    assert context.return_path is project.powermodel.return_path is context.earthing.return_path
    # The zones are built once for each set of nodes, and the earth networks once
    assert len(zones_built) == len(set(zones_built)) and len(earth_models) == 1
    # In "sample" the nodes with a voltage are not all nodes
    assert node_sets is None or len(zones_built) == node_sets


def test_a_return_path_model_of_other_settings_is_not_shared(analysed):
    settings = analysed.get_project_fields(full=True)
    analysed.setup_base_model()
    network = analysed.networkmodel
    same = EarthingModel(network, settings).return_path
    assert EarthingModel(network, settings, return_path=same).return_path is same
    other = ReturnPathModel(network, same.f_hz, same.rho_ohm_m + 1, same.default_system)
    assert EarthingModel(network, settings, return_path=other).return_path is not other
    # The power model of the last run belongs to the network before this one
    assert EarthingModel(network, settings, return_path=analysed.powermodel.return_path).return_path.network is network


def test_the_rules_check_runs_without_an_analysis():
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(ROOT, 'tests', 'projects', 'cov_multisheet.gepro'))
    assert project.analysis is None
    project.setup_base_model()
    messages = analysis.run_rules_check(project)
    assert messages['Electrical Rules Check - Failed']
    assert project.analysis.hv_faults.boards == [] and project.analysis.it_faults.second == {}


def test_node_faults_read_the_results_as_they_are():
    results = {'vn_kv': {'value': 0.415}, 'ikss_ka_3ph_max': {'value': 10.0}, 'ipss_ka_3ph_max': {'value': 20.0},
               'ikss_ka_1ph_max': {'value': 0.0}, 'ikss_ka_1ph_min': {'value': float('nan')}}
    node = NodeFaults(results)
    assert (node.vn_kv, node.ik3_max, node.ip3_max) == (0.415, 10.0, 20.0)
    assert node.kappa == pytest.approx(2/2**0.5)
    # 0 is a result (no return path); NaN and a missing result are not
    assert node.ik1_max == 0
    assert node.ik1_min is None and node.ik2_min is None and node.ik3_min is None
    # A node without results
    assert NodeFaults(None).vn_kv is None and NodeFaults({}).kappa is None
    assert largest([None, 2, 0]) == 2 and largest([None]) is None and largest([]) is None
    # A value added to the results later is seen
    results['ikss_ka_1ph_min'] = {'value': 0.5}
    assert node.ik1_min == 0.5
