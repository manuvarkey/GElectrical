#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey
"""Schematic symbol pipeline (milestone M7).

Usage::

    pixi run python tools/schematic/export.py symbols [--check]
        Write gelectrical/symbols/svg/<code>.svg for every registered element
        (default instance, port markers). --check compares instead of writing,
        ignoring lines that depend on font metrics (labels, the view box and
        shapes sized to text, such as the display-text background).

Headless: GTK is blocked.
"""

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
sys.modules.setdefault('gi', None)  # headless: GTK must not be imported

from gelectrical.model.project import ProjectModel  # noqa: E402  (first: import order)
from gelectrical import undo  # noqa: E402
from gelectrical.elementmodel import registry  # noqa: E402
from gelectrical.symbols import scene, text as symbol_text  # noqa: E402

SYMBOL_DIR = os.path.join(ROOT, 'gelectrical', 'symbols', 'svg')


def new_project():
    return ProjectModel(stack=undo.Stack())


def default_element(project, code):
    """Default instance of an element type, created like the palette does"""
    return registry.get_element_class(code)(project_settings=project.fields)


def symbol_files(project=None):
    """{filename: svg text} of every registered element type"""
    project = project or new_project()
    return {code + '.svg': scene.symbol_svg(default_element(project, code)) for code in registry.ELEMENT_MODELS}


class _FixedTextBackend(symbol_text.TextBackend):
    """Font-independent metrics (width per character, line height) for --check"""

    name = 'fixed'

    def __init__(self, char_width, line_height):
        self.char_width = char_width
        self.line_height = line_height

    def measure_text(self, text, fontname, fontsize, fontweight, context=None):
        lines = text.split('\n')
        size = fontsize*symbol_text.POINTS_TO_UNITS
        return max(len(line) for line in lines)*self.char_width*size, len(lines)*self.line_height*size


def font_dependent_lines(project):
    """{filename: set of line numbers} that change with the text metrics"""
    previous = symbol_text.get_text_backend()
    try:
        renders = []
        for char_width, line_height in ((0.5, 1.1), (0.8, 1.4)):
            symbol_text.set_text_backend(_FixedTextBackend(char_width, line_height))
            renders.append(symbol_files(project))
    finally:
        symbol_text.set_text_backend(previous)
    varying = {}
    for name, first in renders[0].items():
        a, b = first.splitlines(), renders[1][name].splitlines()
        varying[name] = {i for i in range(max(len(a), len(b)))
                         if i >= len(a) or i >= len(b) or a[i] != b[i]}
    return varying


def geometry_only(svg_text, skip):
    """SVG text without the lines that depend on font metrics; the root element
    (view box = extents including text) is always skipped"""
    return [line for i, line in enumerate(svg_text.splitlines())
            if i not in skip and not line.startswith('<svg')]


def cmd_symbols(args):
    project = new_project()
    files = symbol_files(project)
    if args.check:
        varying = font_dependent_lines(project)
        problems = []
        existing = {name for name in os.listdir(SYMBOL_DIR) if name.endswith('.svg')} if os.path.isdir(SYMBOL_DIR) else set()
        for name, text in files.items():
            path = os.path.join(SYMBOL_DIR, name)
            if name not in existing:
                problems.append('missing ' + name)
                continue
            with open(path, encoding='utf-8') as handle:
                if geometry_only(handle.read(), varying[name]) != geometry_only(text, varying[name]):
                    problems.append('outdated ' + name)
        problems += ['unexpected ' + name for name in sorted(existing - set(files))]
        for problem in problems:
            print(problem)
        print('%d symbols checked, %d problems' % (len(files), len(problems)))
        return 1 if problems else 0
    os.makedirs(SYMBOL_DIR, exist_ok=True)
    for name, text in files.items():
        with open(os.path.join(SYMBOL_DIR, name), 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
    print('Wrote %d symbols to %s' % (len(files), os.path.relpath(SYMBOL_DIR, ROOT)))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('symbols', help='write or check the symbol SVG files')
    p.add_argument('--check', action='store_true')
    p.set_defaults(func=cmd_symbols)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
