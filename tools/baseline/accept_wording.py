#!/usr/bin/env python3
"""Take wording-only changes from a capture into the regression baseline.

Wording is what the user reads, not what the engine calculates: captions,
units of display, tooltips, rule messages, undo labels and report text whose
numbers are unchanged (``docs/migration/regression-baseline.md`` section
6.2). Changing it needs no ADR; this tool updates ``tests/baseline/`` and
records the reason::

    pixi run -e test baseline-accept-wording --reason "Simulation captions"
    pixi run -e test baseline-accept-wording --capture DIR --reason "..."

Without ``--capture`` the projects are captured first (into a scratch folder).
Every number and every structure keeps its stored baseline value: a capture
whose values also changed still fails ``test_project_matches_baseline``
afterwards, and those changes need the section 6 route (ADR, before/after
values, owner approval). ``--dry-run`` lists what would change.
"""

import argparse
import datetime
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BASELINE = os.path.join(ROOT, 'tests', 'baseline')
LOG = os.path.join(BASELINE, 'wording-log.md')
sys.path.insert(0, HERE)

import canonical  # noqa: E402
import compare  # noqa: E402


def _read_text(path):
    with open(path, encoding='utf-8') as fp:
        return fp.read()


def accept_project(actual_dir, expected_dir, dry_run=False):
    """Update one project's baseline wording; return the changed files.

    JSON artefacts: only wording leaves change (``canonical.apply_wording``).
    Report text: replaced only when its numbers are the same, in the same
    order, as in the baseline. Drawings and every other file are left as
    they are.
    """
    changed = []
    for rel in sorted(compare.list_files(actual_dir) & compare.list_files(expected_dir)):
        a, b = os.path.join(actual_dir, rel), os.path.join(expected_dir, rel)
        name = os.path.basename(rel)
        if name.endswith('.json'):
            # Step 1: carry the capture's wording into the stored tree
            stored = canonical.read_json(b)
            updated = canonical.apply_wording(canonical.read_json(a), stored, name)
            if canonical.dumps(updated) == canonical.dumps(stored):
                continue
            changed.append(rel)
            if not dry_run:
                canonical.write_json(b, updated)
        elif name.endswith('.txt'):
            # Step 2: report text, only when no number moved
            ta = canonical.normalize_signed_zero(_read_text(a))
            tb = canonical.normalize_signed_zero(_read_text(b))
            if ta.splitlines() == tb.splitlines():
                continue
            if canonical.text_numbers(ta) != canonical.text_numbers(tb):
                continue  # numbers changed: not wording, stays a failure
            changed.append(rel)
            if not dry_run:
                shutil.copyfile(a, b)
    return changed


def write_log(reason, changed):
    """Append one entry to tests/baseline/wording-log.md."""
    new = not os.path.exists(LOG)
    with open(LOG, 'a', encoding='utf-8', newline='\n') as fp:
        if new:
            fp.write('# Baseline wording updates\n\n'
                     'Wording-only baseline updates made with '
                     '`tools/baseline/accept_wording.py` '
                     '(regression-baseline.md section 6.2). No engineering value '
                     'changes in these updates.\n')
        projects = sorted({path.split('/')[0] for path in changed})
        fp.write('\n## %s: %s\n\n' % (datetime.date.today().isoformat(), reason))
        fp.write('%d files in %d projects: %s\n' % (len(changed), len(projects), ', '.join(projects)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--reason', required=True,
                        help='what changed and why, recorded in tests/baseline/wording-log.md')
    parser.add_argument('--capture', help='existing capture folder (default: capture now)')
    parser.add_argument('--dry-run', action='store_true', help='list the files, change nothing')
    args = parser.parse_args(argv)

    # Step 1: a fresh capture unless one was given
    capture_root = args.capture
    if not capture_root:
        import capture
        capture_root = tempfile.mkdtemp(prefix='gelectrical_wording_capture_')
        _, failures = capture.capture_all(capture.default_projects(), capture_root)
        if failures:
            print('capture failed: %s' % ', '.join(name for name, _ in failures), file=sys.stderr)
            return 1

    # Step 2: wording of each project that is in both
    changed = []
    for project in sorted(os.listdir(BASELINE)):
        expected_dir = os.path.join(BASELINE, project)
        actual_dir = os.path.join(capture_root, project)
        if os.path.isdir(expected_dir) and os.path.isdir(actual_dir):
            changed += ['%s/%s' % (project, rel)
                        for rel in accept_project(actual_dir, expected_dir, args.dry_run)]
    for path in changed:
        print(('would update ' if args.dry_run else 'updated ') + path)

    # Step 3: record the reason, then say what still differs
    if changed and not args.dry_run:
        write_log(args.reason, changed)
    print('%d files %s' % (len(changed), 'would change' if args.dry_run else 'updated'))
    print('Then run: pixi run -e test test-baseline; any failure left is a value '
          'or structure change and needs regression-baseline.md section 6.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
