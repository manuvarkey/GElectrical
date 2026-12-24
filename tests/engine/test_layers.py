"""Layers of the engine: ``reports`` and ``symbols`` (documents and drawings)
read the calculation layers, never the other way round. And every data file
of the engine is packaged."""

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
