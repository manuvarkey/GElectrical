#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey
"""Chart fixtures from the engine (milestone M8, charts proof of concept).

Usage::

    pixi run python tools/charts/export.py fixtures [--check]
        Write the coordination and load profile fixtures used by the
        EngineeringUI chart stories to packages/engineering-ui/stories/fixtures/charts/.
        --check regenerates in memory and compares (relative tolerance 1e-6).

    pixi run python tools/charts/export.py report-svg [CASE] [-g line|ground] [-o out.svg]
        Report graph (reports.graph.GraphImage, as the report uses it)
        of a coordination case, for comparison with the ECharts SVG export.

Fixtures are presentation data only (labels, points, style roles) in the
EngineeringUI chart types; engineering values come from the engine:
``gelectrical.model.coordination`` (selection = every element of one sheet,
after the full analysis) and the project / library load profiles. Element
identifiers are ``s<sheet>e<index>`` as in the M7 fixtures; M11 replaces
fixtures with the ``protection.coordination`` query.
"""

import argparse
import csv
import json
import logging
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
sys.modules.setdefault('gi', None)  # headless: GTK must not be imported

from gelectrical.model.project import ProjectModel  # noqa: E402  (first: import order)
from gelectrical import analysis, persistence, undo  # noqa: E402
from gelectrical.core import constants  # noqa: E402
from gelectrical.model import coordination  # noqa: E402

FIXTURE_DIR = os.path.join(ROOT, 'packages', 'engineering-ui', 'stories', 'fixtures', 'charts')
LIBRARY = os.path.join(ROOT, 'gelectrical', 'database', 'load_profiles.csv')
TOLERANCE = 1e-6

# (case id, project, sheet index): sheets with protection devices and damage curves
COORDINATION_CASES = (
    ('sample-s1', 'sample_files/sample.gepro', 0),
    ('sample-s2', 'sample_files/sample.gepro', 1),
    ('radial-lv', 'tests/projects/cov_radial_lv.gepro', 0),
    ('advanced', 'tests/projects/cov_advanced.gepro', 0),
)
PROFILE_PROJECTS = ('sample_files/sample.gepro', 'tests/projects/cov_radial_lv.gepro')
LIBRARY_PROFILES = 12  # first rows of the library


def sig(value, digits=6):
    """Round to significant digits (keeps fixtures stable across platforms)"""
    if value == 0 or not math.isfinite(value):
        return value
    return round(value, digits - 1 - int(math.floor(math.log10(abs(value)))))


def points(model):
    return [[sig(float(x)), sig(float(y))] for x, y in zip(model['xval'], model['yval'])]


def analysed_project(path):
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(ROOT, path))
    analysis.run_analysis(project, analysis.AnalysisSettings.from_project(project))
    return project


def presentation(graph, ids, source):
    """EngineeringUI ``EuiLogLogPlot`` data of one coordination graph"""
    bands, series, markers = [], [], []
    for order, item in enumerate(graph['items']):
        model, role = item['model'], item['role']
        element = ids[item['element']] if item['element'] is not None else None
        key = '%s.%s.%d' % (element or role, item['curve'] or role, order)
        if role == coordination.ROLE_DEVICE:
            bands.append({'id': key, 'label': model['title'], 'points': points(model)})
        elif role in (coordination.ROLE_DAMAGE, coordination.ROLE_STARTING):
            if model['xval']:  # the legacy view adds empty curves with no title
                series.append({'id': key, 'label': model['title'], 'role': role, 'points': points(model)})
        elif role == coordination.ROLE_LET_THROUGH:
            series.append({'id': key, 'label': model['title'], 'role': 'curve', 'points': points(model)})
        elif role == coordination.ROLE_PROSPECTIVE:
            # A reference line, drawn dotted like a starting curve (modern/src/charts.ts)
            series.append({'id': key, 'label': model['title'], 'role': coordination.ROLE_STARTING,
                           'points': points(model)})
        else:
            levels = (coordination.ROLE_LIMIT,) + coordination.LEVEL_ROLES
            axis = 'y' if role in levels else 'x'
            value = model['yval'][0] if axis == 'y' else model['xval'][0]
            if not math.isfinite(value):  # node without fault results (legacy draws nothing)
                continue
            # The selectivity limit Is is drawn as a limit (modern/src/charts.ts)
            if role == coordination.ROLE_SELECTIVITY or role in levels:
                role = coordination.ROLE_LIMIT
            markers.append({'id': key, 'label': model['title'], 'role': role, 'axis': axis,
                            'value': sig(float(value))})
    axes = graph.get('axes', coordination.AXES_TIME)
    return {'title': graph['title'], 'source': source,
            'x': dict(axes['x'], range=list(graph['x_limits'][:2])),
            'y': dict(axes['y'], range=list(graph['y_limits'][:2])),
            'bands': bands, 'series': series, 'markers': markers}


def coordination_case(project, sheet):
    elements = list(project.drawing_models[sheet].elements)
    ids = ['s%de%d' % (sheet + 1, index) for index in range(len(elements))]
    return coordination.project_dataset(project, elements), ids


def profile_entry(key, title, graphs, source):
    graph = graphs[0]
    return {'id': key, 'label': title, 'source': source,
            'x': {'label': 'Time', 'unit': 'h', 'range': list(constants.GRAPH_LOAD_TIME_LIMITS[:2])},
            'y': {'label': 'Diversity factor', 'unit': '', 'range': list(constants.GRAPH_LOAD_CURRENT_LIMITS[:2])},
            'xStep': constants.GRAPH_LOAD_TIME_LIMITS[2], 'yStep': constants.GRAPH_LOAD_CURRENT_LIMITS[2],
            'points': points(graph)}


def library_profiles():
    out = []
    with open(LIBRARY, encoding='utf-8', newline='') as handle:
        for row in list(csv.DictReader(handle, delimiter=';'))[:LIBRARY_PROFILES]:
            hours = list(range(24))
            graph = {'xval': hours, 'yval': [float(row[str(h)]) for h in hours]}
            out.append(profile_entry('lib.%d' % len(out), row['name'], [graph], 'gelectrical/database/load_profiles.csv'))
    return out


def result_series(projects):
    """Time-series result graphs (24 h) found in element results, if any"""
    out = []
    for path, project in projects.items():
        for sheet, drawing in enumerate(project.drawing_models):
            for index, element in enumerate(drawing.elements):
                for code, field in (element.res_fields or {}).items():
                    if field.get('type') == 'graph' and len(out) < 6:
                        title, models = field['value']
                        out.append({'id': 's%de%d.%s' % (sheet + 1, index, code), 'source': path,
                                    'label': '%s - %s' % (element.fields['ref']['value'], field['caption']),
                                    'unit': field['unit'],
                                    'series': [{'id': str(i), 'label': m['title'], 'points': points(m)}
                                               for i, m in enumerate(models)]})
    return out


def build_fixtures():
    projects = {}
    files = {}
    for case, path, sheet in COORDINATION_CASES:
        project = projects.get(path) or projects.setdefault(path, analysed_project(path))
        dataset, ids = coordination_case(project, sheet)
        files['coordination-%s.json' % case] = {
            'generator': 'tools/charts/export.py',
            'graphs': {kind: presentation(graph, ids, '%s sheet %d' % (path, sheet + 1))
                       for kind, graph in dataset.items()}}
    profiles = []
    seen = set()
    for path in PROFILE_PROJECTS:
        project = projects.get(path) or projects.setdefault(path, analysed_project(path))
        for key, (title, graphs) in project.loadprofiles.items():
            data = json.dumps(graphs, sort_keys=True)
            if data not in seen:
                seen.add(data)
                profiles.append(profile_entry('prj.%d' % len(profiles), title, graphs, path))
    files['load-profiles.json'] = {'generator': 'tools/charts/export.py',
                                   'profiles': profiles + library_profiles()}
    files['result-series.json'] = {'generator': 'tools/charts/export.py', 'graphs': result_series(projects)}
    return files


def close(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return math.isclose(a, b, rel_tol=TOLERANCE, abs_tol=1e-12)
    return a == b


def write_json(data, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(data, handle, separators=(',', ':'), ensure_ascii=False)
        handle.write('\n')
    print('Wrote', os.path.relpath(path, ROOT))


def check_fixtures(files):
    problems = []
    existing = {n for n in os.listdir(FIXTURE_DIR) if n.endswith('.json')} if os.path.isdir(FIXTURE_DIR) else set()
    for name, data in files.items():
        if name not in existing:
            problems.append('missing ' + name)
            continue
        with open(os.path.join(FIXTURE_DIR, name), encoding='utf-8') as handle:
            if not close(json.load(handle), data):
                problems.append('outdated ' + name)
    problems += ['unexpected ' + name for name in sorted(existing - set(files))]
    return problems


def cmd_fixtures(args):
    files = build_fixtures()
    if args.check:
        problems = check_fixtures(files)
        for problem in problems:
            print(problem)
        print('%d fixtures checked, %d problems' % (len(files), len(problems)))
        return 1 if problems else 0
    for name, data in files.items():
        write_json(data, os.path.join(FIXTURE_DIR, name))
    return 0


def cmd_report_svg(args):
    from gelectrical.reports.graph import GraphImage
    case = dict((c[0], c[1:]) for c in COORDINATION_CASES)[args.case]
    project = analysed_project(case[0])
    dataset, _ids = coordination_case(project, case[1])
    graph = dataset[args.graph]
    image = GraphImage(graph['x_limits'], graph['y_limits'], graph['title'], graph['x_label'], graph['y_label'],
                       graph_params={'marker': False})
    image.add_plots(coordination.legacy_graph_models(graph))
    out = args.output or os.path.join(os.getcwd(), 'coordination-%s-%s.svg' % (args.case, args.graph))
    image.save_image(out, figsize=tuple(args.size))
    print('Wrote', out)
    return 0


def main(argv=None):
    logging.basicConfig(level=logging.ERROR)
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('fixtures', help='coordination and load profile fixtures')
    p.add_argument('--check', action='store_true')
    p.set_defaults(func=cmd_fixtures)
    p = sub.add_parser('report-svg', help="report graph (SVG) of a coordination case")
    p.add_argument('case', nargs='?', default='sample-s1', choices=[c[0] for c in COORDINATION_CASES])
    p.add_argument('-g', '--graph', default='line', choices=('line', 'ground'))
    p.add_argument('-o', '--output')
    p.add_argument('--size', nargs=2, type=int, default=(800, 600), metavar=('W', 'H'))
    p.set_defaults(func=cmd_report_svg)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
