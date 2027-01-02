"""Layers of the engine: its packages use each other in one direction. The two
solvers are kept apart from each other and from the elements (ADR 0087). And
every data file of the engine is packaged."""

import ast
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# The packages from the lowest to the highest, with those that each may use. The
# modules beside the packages (undo, __version__) are below all of them
LAYERS = {
    'core': (),
    'elementmodel': ('core',),
    'design': ('core',),
    'model': ('core', 'elementmodel', 'design'),
    'persistence': ('core', 'elementmodel', 'design', 'model'),
    'symbols': ('core', 'model'),
    'analysis': ('core', 'design', 'model'),
    'reports': ('core', 'design', 'model', 'symbols'),
}
# {(file, package it uses): why}. Do not add to them
EXCEPTIONS = {
    ('elementmodel/element.py', 'symbols'): 'an element draws and measures itself, from the GTK version',
    ('elementmodel/displayelements.py', 'symbols'): 'the same for the result boxes at the nodes',
    ('design/earthing/soilsection.py', 'symbols'): 'a drawing in the format of the symbols, for every view',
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


def test_the_packages_use_each_other_in_one_direction():
    """Imports inside functions count too: they hide a circle, but it is there"""
    # Step 1: a package may only use those listed before it
    for number, allowed in enumerate(LAYERS.values()):
        assert set(allowed) <= set(list(LAYERS)[:number])
    # Step 2: what the files of each package use beyond that
    imports = {path: names for path, names in _engine_imports().items() if '/' in path}
    assert {path.split('/')[0] for path in imports} == set(LAYERS)
    found = set()
    for path, names in imports.items():
        package = path.split('/')[0]
        used = {name.split('.')[1] for name in names if name.startswith('gelectrical.')}
        found |= {(path, other) for other in used & set(LAYERS) if other not in (package, *LAYERS[package])}
    assert found == set(EXCEPTIONS)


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
