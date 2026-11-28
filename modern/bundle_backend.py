# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Build the backend sidecar (milestone M5, ADR 0010).

Freezes ``modern/sidecar/entry.py`` with PyInstaller in onedir mode from the
current (pixi) environment and installs the result where the Tauri bundle
picks it up::

    pixi run -e bundle bundle-backend                 # build + check
    pixi run -e bundle bundle-backend --weasyprint-dir C:\\path\\weasyprint   # Windows

Output layout (``modern/src-tauri/resources/``, git-ignored):

* ``backend/gelectrical-backend[.exe]`` plus its ``_internal/`` folder;
* ``weasyprint/`` (Windows only): the official ``weasyprint-windows-onedir``
  release, same version as the Python package (ADR 0016);
* ``sidecar-manifest.json``: versions, sizes and file counts of the build.

After the build the frozen executable runs ``--check-imports``; the build
fails when a dependency cannot be imported or an excluded GUI module was
collected. ``tools/sidecar_smoke.py`` then exercises the protocol.
"""

import argparse
import importlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, 'modern', 'sidecar', 'gelectrical-backend.spec')
RESOURCES = os.path.join(ROOT, 'modern', 'src-tauri', 'resources')
WORK = os.path.join(ROOT, 'build', 'sidecar')
EXE_NAME = 'gelectrical-backend' + ('.exe' if os.name == 'nt' else '')


def folder_size(path):
    total = files = 0
    for folder, _dirs, names in os.walk(path):
        for name in names:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size  # links count as links
                files += 1
            except OSError:
                pass
    return total, files


def largest_entries(path, count=15):
    """Largest top-level items of the onedir ``_internal`` folder"""
    internal = os.path.join(path, '_internal')
    if not os.path.isdir(internal):
        return []
    sizes = []
    for name in os.listdir(internal):
        full = os.path.join(internal, name)
        size = folder_size(full)[0] if os.path.isdir(full) else os.lstat(full).st_size
        sizes.append((size, name))
    sizes.sort(reverse=True)
    return [{'name': name, 'mb': round(size / 1e6, 1)} for size, name in sizes[:count]]


def run_pyinstaller(with_weasyprint, clean):
    env = dict(os.environ, GELECTRICAL_SIDECAR_WEASYPRINT='1' if with_weasyprint else '0')
    command = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--log-level', 'WARN',
               '--distpath', os.path.join(WORK, 'dist'), '--workpath', os.path.join(WORK, 'work')]
    if clean:
        command.append('--clean')
    command.append(SPEC)
    print('Running', ' '.join(command), flush=True)
    start = time.perf_counter()
    subprocess.run(command, cwd=ROOT, env=env, check=True)
    return time.perf_counter() - start


def check_imports(executable, weasyprint_exe=None):
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    env.pop('PYTHONHOME', None)
    if weasyprint_exe:
        env['GELECTRICAL_WEASYPRINT'] = weasyprint_exe
    start = time.perf_counter()
    completed = subprocess.run([executable, '--check-imports'], cwd=os.path.dirname(executable), env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
    elapsed = time.perf_counter() - start
    sys.stderr.write(completed.stderr)
    try:
        report = json.loads(completed.stdout)
    except ValueError:
        print(completed.stdout)
        raise SystemExit('--check-imports did not print a report (exit code %s)' % completed.returncode)
    report['elapsed_s'] = round(elapsed, 2)
    if completed.returncode != 0:
        print(json.dumps(report['errors'], indent=2))
        raise SystemExit('Frozen backend failed the import check')
    return report


def install_weasyprint(source):
    """Copy an extracted weasyprint-windows-onedir release into the resources"""
    target = os.path.join(RESOURCES, 'weasyprint')
    found = next((os.path.join(folder, 'weasyprint.exe') for folder, _dirs, names in os.walk(source)
                  if 'weasyprint.exe' in names), None)
    if not found:
        raise SystemExit('weasyprint.exe not found in %s' % source)
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(os.path.dirname(found), target)
    executable = os.path.join(target, 'weasyprint.exe')
    completed = subprocess.run([executable, '--version'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding='utf-8', errors='replace')
    version = completed.stdout.strip()
    try:
        import weasyprint
        expected = weasyprint.__version__
    except ImportError:
        expected = None
    if expected and expected not in version:
        raise SystemExit('WeasyPrint executable (%s) and Python package (%s) differ (ADR 0016)'
                         % (version, expected))
    return executable, version


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--weasyprint-dir', help='extracted weasyprint-windows-onedir release (Windows)')
    parser.add_argument('--with-weasyprint', action='store_true',
                        help='bundle the WeasyPrint Python package even on Windows (comparison builds)')
    parser.add_argument('--clean', action='store_true', help='clear the PyInstaller cache first')
    parser.add_argument('--skip-build', action='store_true', help='only re-check an existing build')
    args = parser.parse_args(argv)

    windows = os.name == 'nt'
    with_weasyprint = args.with_weasyprint or not windows
    if windows and not with_weasyprint and not args.weasyprint_dir:
        parser.error('Windows builds need --weasyprint-dir (official weasyprint-windows-onedir release, '
                     'ADR 0016) or --with-weasyprint')

    target = os.path.join(RESOURCES, 'backend')
    build_s = None
    if not args.skip_build:
        build_s = run_pyinstaller(with_weasyprint, args.clean)
        built = os.path.join(WORK, 'dist', 'gelectrical-backend')
        shutil.rmtree(target, ignore_errors=True)
        os.makedirs(RESOURCES, exist_ok=True)
        shutil.copytree(built, target, symlinks=True)  # keep shared-library aliases as links (527 vs 1054 MB on Linux)
    executable = os.path.join(target, EXE_NAME)
    if not os.path.isfile(executable):
        raise SystemExit('No sidecar at %s' % executable)

    weasyprint_exe = weasyprint_version = None
    if args.weasyprint_dir:
        weasyprint_exe, weasyprint_version = install_weasyprint(args.weasyprint_dir)

    report = check_imports(executable, weasyprint_exe if not with_weasyprint else None)
    size, files = folder_size(target)
    manifest = {
        'built': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'platform': platform.platform(),
        'machine': platform.machine(),
        'python': platform.python_version(),
        'pyinstaller': _version('PyInstaller'),
        'weasyprint_bundled': with_weasyprint,
        'weasyprint_executable': weasyprint_version,
        'build_s': round(build_s, 1) if build_s else None,
        'backend_mb': round(size / 1e6, 1),
        'backend_files': files,
        'weasyprint_mb': round(folder_size(os.path.join(RESOURCES, 'weasyprint'))[0] / 1e6, 1)
                         if weasyprint_exe else None,
        'largest': largest_entries(target),
        'check_imports': report,
    }
    with open(os.path.join(RESOURCES, 'sidecar-manifest.json'), 'w', encoding='utf-8') as fp:
        json.dump(manifest, fp, indent=2)
    print('Sidecar: %s (%.1f MB, %d files); import check %.2f s'
          % (executable, size / 1e6, files, report['elapsed_s']))
    return 0


def _version(module):
    try:
        return importlib.import_module(module).__version__
    except Exception:
        return None


if __name__ == '__main__':
    sys.exit(main())
