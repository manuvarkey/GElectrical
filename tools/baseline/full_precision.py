#!/usr/bin/env python3
"""Every result of the test and sample projects at full precision, and what
differs between two such captures.

The regression baseline compares results within its tolerances. A change that
is meant to move results needs a closer look: what moved, by how much, and that
nothing else did (docs/migration/regression-baseline.md section 6)::

    pixi run -e test python tools/baseline/full_precision.py save before.json
    pixi run -e test python tools/baseline/full_precision.py save after.json
    pixi run -e test python tools/baseline/full_precision.py compare before.json after.json

A value counts as moved if it differs by more than 1e-9 of itself. Verdicts of
rules are listed on their own."""

import concurrent.futures
import contextlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, ROOT]

from capture import default_projects, project_name  # noqa: E402
from headless import LegacySession, isolate_environment  # noqa: E402

REL_TOL = 1e-9
# A load flow with and without phases, as rules and results can differ
MODES = (('balanced', False), ('unbalanced', True))


def plain(value):
    """``value`` as JSON can hold it, without rounding"""
    if isinstance(value, complex):
        return [value.real, value.imag]
    if hasattr(value, 'item'):
        return plain(value.item())
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset, range)):
        return [plain(item) for item in value]
    return value if isinstance(value, (int, float, str, bool, type(None))) else str(value)


def results_of(session, three_phase):
    """``{place: {result: value}}`` of one analysis, with the rule verdicts"""
    project = session.project
    session.sim['power_flow_3ph']['value'] = three_phase
    project.setup_base_model()
    project.build_power_model()
    results = {}
    try:
        if not project.run_diagnostics():
            return {'error': {'step': 'diagnostics'}}
        try:
            project.run_powerflow('Power flow')
        except Exception as error:  # the faults do not need the load flow
            results['error'] = {'load flow': type(error).__name__}
        project.run_sym_sccalc()
        project.run_linetoground_sccalc()
        project.update_results()
    except Exception as error:
        results['error'] = {'step': type(error).__name__}
        return results
    network = project.networkmodel
    busbars = network.topology.busbars_by_node()

    def ref(ekey):
        field = network.base_elements[ekey].fields.get('ref')
        return '%s [%d,%d]' % (field['value'] if field else '', *ekey)

    for gnode, fields in project.results.node_results.items():
        name = ', '.join(sorted(ref(ekey) for ekey in busbars.get(gnode, ())))
        results['node %s %s' % (gnode, name)] = {code: plain(field['value']) for code, field in fields.items()}
    for ekey, element in network.base_elements.items():
        if element.res_fields:
            results[ref(ekey)] = {code: plain(field['value']) for code, field in element.res_fields.items()
                                  if field.get('type') != 'graph'}
    # Voltages and currents of the earth networks for a fault of 1 A
    for gnode, entry in project.results.earth_faults.corrections.items():
        results['return path %s' % gnode] = {code: plain(value) for code, value in entry.items()}
    project.run_rulescheck()
    # Two rules can have one ID (E-18), so the caption is a part of the name
    results['rules'] = {'%s %s: %s' % (result.rule.id, ref(result.ekey), result.rule.caption): result.status
                        for result in project.analysis.rule_results}
    return results


def capture_project(path):
    """The results of one project in both modes"""
    isolate_environment()
    captured = {}
    for mode, three_phase in MODES:
        session = LegacySession()
        session.open(path)
        captured['%s, %s' % (project_name(path), mode)] = results_of(session, three_phase)
    return captured


def save(filename, projects):
    projects = projects or [*default_projects(), os.path.join(ROOT, 'tests', 'circuit_phases', 'circuit_phases.gepro'),
                            os.path.join(ROOT, 'tests', 'neutral_currents', 'neutral_currents.gepro'),
                            os.path.join(ROOT, 'tests', 'neutral_faults', 'neutral_faults.gepro')]
    captured = {}
    # A process for each project, so that they do not share any state
    with concurrent.futures.ProcessPoolExecutor(max_tasks_per_child=1) as pool, contextlib.redirect_stdout(sys.stderr):
        for results in pool.map(capture_project, projects):
            captured.update(results)
    with open(filename, 'w', encoding='utf-8') as file:
        json.dump(captured, file)


def differences(before, after, path=''):
    """``[(path, before, after)]`` of the values that differ"""
    if isinstance(before, dict) and isinstance(after, dict):
        return [found for key in dict.fromkeys([*before, *after])
                for found in differences(before.get(key), after.get(key), '%s/%s' % (path, key))]
    if isinstance(before, list) and isinstance(after, list) and len(before) == len(after):
        return [found for i, pair in enumerate(zip(before, after)) for found in differences(*pair, '%s/%d' % (path, i))]
    numbers = [isinstance(value, (int, float)) and not isinstance(value, bool) for value in (before, after)]
    if all(numbers):
        # Rounding noise of a value that is 0 is no change either
        same = (before != before and after != after) or math.isclose(before, after, rel_tol=REL_TOL, abs_tol=1e-12)
        return [] if same else [(path, before, after)]
    return [] if before == after else [(path, before, after)]


def compare(first, second):
    captures = []
    for filename in (first, second):
        with open(filename, encoding='utf-8') as file:
            captures.append(json.load(file))
    for path, before, after in differences(*captures):
        change = ''
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (before, after)) and before:
            change = '%+.4g %%' % ((after/before - 1)*100)
        print('\t'.join([path, str(before), str(after), change]))


if __name__ == '__main__':
    command, *arguments = sys.argv[1:] or ['']
    if command == 'save':
        save(arguments[0], arguments[1:])
    elif command == 'compare':
        compare(*arguments)
    else:
        sys.exit(__doc__)
