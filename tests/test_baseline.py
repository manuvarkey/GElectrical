"""Regression baseline (milestones M1, M2; headless only since M15).

Every sample and coverage project is captured with the headless engine
(``tools/baseline/capture.py``: no GTK, no display; PyGObject blocked) and
compared with the committed baseline in ``tests/baseline/`` using the
tolerances of ``docs/migration/regression-baseline.md`` (implemented in
``tools/baseline/canonical.py``). The baseline itself was captured with the
legacy GTK application, so:

* GTK-only warnings (``PyGTKDeprecationWarning``) are not expected.
* Drawings: the engine draws text with the Cairo toy API, the baseline was
  drawn with PangoCairo, so glyph pixels differ. Drawings are checked
  against ``HEADLESS_CAIRO_TEXT_PIXEL_FRACTION`` (1 %, owner decision,
  validation log M2 entry).

Before the GTK application was retired (ADR 0030) both captures were
compared with the baseline on the same commit and both passed (validation
log M15 entry).

Set ``GELECTRICAL_BASELINE_CAPTURE=/path`` to compare an existing capture
instead of capturing again (the folder is created and filled if missing).
"""

import json
import os
import sys
import tempfile
import warnings

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = os.path.join(ROOT, 'tests', 'baseline')
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

import canonical  # noqa: E402
import capture  # noqa: E402
import compare  # noqa: E402

BASELINE_PROJECTS = sorted(d for d in os.listdir(BASELINE)
                           if os.path.isdir(os.path.join(BASELINE, d)))


@pytest.fixture(scope='session')
def capture_root():
    root = os.environ.get('GELECTRICAL_BASELINE_CAPTURE')
    if root and os.path.isdir(root) and os.listdir(root):
        return root
    root = root or tempfile.mkdtemp(prefix='gelectrical_baseline_capture_')
    _, failures = capture.capture_all(capture.default_projects(), root)
    if failures:
        pytest.fail('capture failed:\n' + '\n'.join('%s\n%s' % f for f in failures))
    return root


def test_project_set_matches_baseline():
    expected = sorted(capture.project_name(p) for p in capture.default_projects())
    assert BASELINE_PROJECTS == expected, 'tests/baseline out of sync with project files'


def test_environment(capture_root):
    diffs = compare.environment_differences(capture_root, BASELINE)
    if diffs:
        # Informational: tolerances apply to the same environment.
        warnings.warn('Environment differs from baseline:\n' + '\n'.join(diffs))


def test_capture_did_not_load_gtk(capture_root):
    env = canonical.read_json(os.path.join(capture_root, 'environment.json'))
    assert 'gtk' not in env
    assert env.get('text_backend') == 'cairo'


_COMPARED = {}


def _compare(capture_root, project):
    """(failures, notes, wording) for one project, compared once per session."""
    if project not in _COMPARED:
        actual = os.path.join(capture_root, project)
        assert os.path.isdir(actual), 'project not captured'
        wording = []
        failures, notes = compare.compare_project(
            actual, os.path.join(BASELINE, project),
            compare_drawings=compare.fonts_match(capture_root, BASELINE),
            headless=True,
            pixel_fraction=canonical.HEADLESS_CAIRO_TEXT_PIXEL_FRACTION,
            wording=wording)
        _COMPARED[project] = failures, notes, wording
    return _COMPARED[project]


@pytest.mark.parametrize('project', BASELINE_PROJECTS)
def test_project_matches_baseline(capture_root, project):
    """Values and structure: a change needs regression-baseline.md section 6."""
    failures, notes, _ = _compare(capture_root, project)
    for note in notes:
        warnings.warn('%s: %s' % (project, note))
    assert not failures, '\n'.join(failures[:60])


@pytest.mark.parametrize('project', BASELINE_PROJECTS)
def test_project_wording_matches_baseline(capture_root, project):
    """Captions, units, tooltips, messages: accept with one command (section 6.2)."""
    _, _, wording = _compare(capture_root, project)
    assert not wording, (
        'Wording differs from the baseline (no value moved). If intended, run\n'
        '  pixi run -e test baseline-accept-wording --reason "<what changed>"\n'
        + '\n'.join(wording[:60]))


@pytest.mark.parametrize('project', BASELINE_PROJECTS)
def test_roundtrip_equals_model(capture_root, project):
    """Saved then reloaded model equals the loaded model (canonical form)."""
    data = canonical.read_json(os.path.join(capture_root, project, 'roundtrip.json'))
    if data != {'equal_to_model': True}:
        model = canonical.read_json(os.path.join(capture_root, project, 'model.json'))
        diffs = canonical.compare(data, model, 'roundtrip.json')
        assert not diffs, '\n'.join(diffs[:40])


def _codes_in_baseline():
    codes = set()
    for project in BASELINE_PROJECTS:
        model = canonical.read_json(os.path.join(BASELINE, project, 'model.json'))
        for sheet in model['sheets']:
            codes.update(e['code'] for e in sheet['elements'])
        undo = canonical.read_json(os.path.join(BASELINE, project, 'undo.json'))
        for entry in undo['actions']:
            for sheet in entry['model']['sheets']:
                codes.update(code for code, _ in sheet)
    return codes


def test_every_registered_element_code_is_covered():
    env = canonical.read_json(os.path.join(BASELINE, 'environment.json'))
    registered = set(env['registered_element_codes'])
    missing = sorted(registered - _codes_in_baseline())
    assert not missing, 'registered codes without a baseline project: %s' % missing


def test_every_analysis_mode_completes_somewhere():
    completed = {name: [] for name, _, _ in capture.MODES}
    for project in BASELINE_PROJECTS:
        for name in completed:
            path = os.path.join(BASELINE, project, name, 'status.json')
            if os.path.exists(path) and json.load(open(path, encoding='utf-8')).get('completed'):
                completed[name].append(project)
    assert all(completed.values()), completed
