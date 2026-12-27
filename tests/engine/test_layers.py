"""Layers of the engine: ``reports`` and ``symbols`` (documents and drawings)
read the calculation layers, never the other way round. The two solvers are kept
apart from each other and from the elements (ADR 0087). And every data file of
the engine is packaged."""

import ast
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CALCULATION = ('analysis', 'core', 'elementmodel', 'model', 'persistence')
VIEW = ('gelectrical.reports', 'gelectrical.symbols')
# Drawing methods of the drawing and the elements, from the GTK version. Do not add to them.
KNOWN = {
    ('model/drawing.py', 'gelectrical.symbols.render'),
    ('elementmodel/element.py', 'gelectrical.symbols.render'),
    ('elementmodel/element.py', 'gelectrical.symbols.geometry'),
    ('elementmodel/displayelements.py', 'gelectrical.symbols.geometry'),
}


def _imports(path, package):
    """Full names of the modules that a file imports, also inside functions"""
    with open(path, encoding='utf-8') as fp:
        tree = ast.parse(fp.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package.split('.')[:len(package.split('.')) - node.level + 1] if node.level else []
            module = '.'.join(base + ([node.module] if node.module else []))
            yield module
            yield from ('%s.%s' % (module, alias.name) for alias in node.names)


def test_calculation_layers_do_not_import_the_view_layers():
    found = set()
    engine = os.path.join(ROOT, 'gelectrical')
    for layer in CALCULATION:
        for folder, _dirs, files in os.walk(os.path.join(engine, layer)):
            for name in files:
                if not name.endswith('.py'):
                    continue
                path = os.path.join(folder, name)
                package = os.path.relpath(folder, ROOT).replace(os.sep, '.')
                for module in _imports(path, package):
                    parts = module.split('.')
                    if '.'.join(parts[:2]) in VIEW:
                        found.add((os.path.relpath(path, engine).replace(os.sep, '/'), '.'.join(parts[:3])))
    assert found == KNOWN


# Layers of the analysis (ADR 0087)

POWER_ENGINE, ZONE_SOLVER, STUDIES = ('gelectrical.model.' + name for name in ('powerengine', 'zonesolver', 'studies'))


def _engine_imports():
    """``{file: set of modules}`` of the whole engine"""
    engine, found = os.path.join(ROOT, 'gelectrical'), {}
    for folder, _dirs, files in os.walk(engine):
        package = os.path.relpath(folder, ROOT).replace(os.sep, '.')
        for name in files:
            if name.endswith('.py'):
                path = os.path.join(folder, name)
                found[os.path.relpath(path, engine).replace(os.sep, '/')] = set(_imports(path, package))
    return found


def _users(imports, module):
    """Files that import ``module`` or a part of it, other than its own"""
    own = module.removeprefix('gelectrical.').replace('.', '/') + '/'
    return {path for path, names in imports.items() if not path.startswith(own)
            and any(name == module or name.startswith(module + '.') for name in names)}


def test_only_the_power_engine_uses_pandapower():
    # The report names the version of pandapower, and calculates nothing with it
    users = _users(_engine_imports(), 'pandapower')
    assert {path for path in users if not path.startswith('model/powerengine/')} == {'reports/document/context.py'}


def test_the_engine_does_not_use_opendss():
    # It is in the test environment only (ADR 0086), so the packaged app has none
    assert not _users(_engine_imports(), 'dss')


def test_only_the_studies_use_the_power_engine():
    users = _users(_engine_imports(), POWER_ENGINE)
    assert users and all(path.startswith('model/studies/') for path in users)


def test_only_the_project_starts_studies_and_makes_the_return_path_model():
    # So elements, rules, earthing, protection and reports use neither solver:
    # they read the results, or ask the model they are given
    imports = _engine_imports()
    assert _users(imports, STUDIES) == _users(imports, ZONE_SOLVER) == {'model/project.py'}


def test_the_two_solvers_do_not_know_each_other_or_the_results():
    imports = _engine_imports()
    for own, forbidden in (('model/powerengine/', (ZONE_SOLVER, STUDIES)), ('model/zonesolver/', (POWER_ENGINE, STUDIES))):
        for module in (*forbidden, 'gelectrical.model.studyresults', 'gelectrical.elementmodel'):
            assert not {path for path in _users(imports, module) if path.startswith(own)}, (own, module)


def test_the_equations_of_a_zone_and_the_equipment_data_know_no_network():
    imports = _engine_imports()
    own = {path: {name for name in imports[path] if name.startswith('gelectrical')}
           for path in ('core/equipment.py', 'model/zonesolver/solver.py')}
    assert own['core/equipment.py'] == set()
    assert {'.'.join(name.split('.')[:3]) for name in own['model/zonesolver/solver.py']} == {'gelectrical.core.equipment'}


def test_every_data_file_is_packaged():
    """The spec lists folders and file types; a new type is easily missed"""
    with open(os.path.join(ROOT, 'modern', 'sidecar', 'gelectrical-backend.spec'), encoding='utf-8') as fp:
        spec = fp.read()
    folders, suffixes = (ast.literal_eval(re.search(r'^%s = ([\[(].*?[\])])$' % name, spec, re.M | re.S).group(1))
                         for name in ('DATA_DIRS', 'DATA_SUFFIXES'))
    left_out = [os.path.join(folder, name) for data_dir in folders
                for folder, _dirs, files in os.walk(os.path.join(ROOT, data_dir)) if '__pycache__' not in folder
                for name in files if not name.endswith(suffixes)]
    assert not left_out
