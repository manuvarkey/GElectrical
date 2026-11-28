# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Entry script of the frozen backend sidecar (milestone M5, ADR 0010).

PyInstaller freezes this script into ``gelectrical-backend``; it runs the
same JSON Lines backend as ``python -m modern.backend``.

Before importing the backend it sets process defaults that the packaged
application needs:

* ``NUMBA_CACHE_DIR``: Numba's on-disk cache in the user cache directory
  (the installation folder may be read-only);
* ``MPLBACKEND=Agg``: Matplotlib never looks for GUI back ends;
* ``MPLCONFIGDIR``: Matplotlib's font cache in the user cache directory
  (``GELECTRICAL_MPLCONFIGDIR`` overrides it). PyInstaller's run-time hook
  points it at a new temporary folder on every start, which rebuilds the
  font cache each time (about 4.7 s on Linux, M5 measurement).

``--check-imports`` imports the heavy dependencies, prints their versions as
JSON and exits (used by ``modern/bundle_backend.py`` after a build).
"""

import json
import multiprocessing
import os
import sys


def user_cache_dir():
    import appdirs
    return appdirs.user_cache_dir('GElectrical', 'kavilgroup')


def cache_subdir(name):
    path = os.path.join(user_cache_dir(), name)
    os.makedirs(path, exist_ok=True)
    return path


def set_process_defaults():
    os.environ.setdefault('MPLBACKEND', 'Agg')
    try:
        if getattr(sys, 'frozen', False) or 'GELECTRICAL_MPLCONFIGDIR' in os.environ:
            path = os.environ.get('GELECTRICAL_MPLCONFIGDIR') or cache_subdir('matplotlib')
            os.makedirs(path, exist_ok=True)
            os.environ['MPLCONFIGDIR'] = path  # replaces PyInstaller's temporary folder
        if 'NUMBA_CACHE_DIR' not in os.environ:
            os.environ['NUMBA_CACHE_DIR'] = cache_subdir('numba')
    except OSError:
        pass  # caches then live in temporary folders or next to the sources


def check_imports():
    """Import what an analysis and the exports need; report versions"""
    import importlib
    import time
    report = {'frozen': bool(getattr(sys, 'frozen', False)), 'python': sys.version.split()[0],
              'executable': sys.executable, 'numba_cache_dir': os.environ.get('NUMBA_CACHE_DIR'), 'mplconfigdir': os.environ.get('MPLCONFIGDIR'),
              'modules': {}, 'errors': {}}
    modules = ['numpy', 'scipy', 'pandas', 'numba', 'networkx', 'shapely', 'matplotlib',
               'matplotlib.backends.backend_agg', 'matplotlib.backends.backend_svg', 'cairo',
               'pandapower', 'openpyxl', 'jinja2', 'modern.backend.runtime', 'gelectrical.analysis.pipeline',
               'gelectrical.reports.export']
    if not os.environ.get('GELECTRICAL_WEASYPRINT'):
        modules.append('weasyprint')  # Windows packaged builds use the executable (ADR 0016)
    for name in modules:
        start = time.perf_counter()
        try:
            module = importlib.import_module(name)
        except Exception as exc:  # report every failure, not only the first
            report['errors'][name] = '%s: %s' % (type(exc).__name__, exc)
            continue
        version = getattr(module, '__version__', None) or getattr(module, 'version', None)
        report['modules'][name] = {'version': version if isinstance(version, str) else None,
                                   'import_s': round(time.perf_counter() - start, 3)}
    for name in ('gi', 'gelectrical.gtk', 'tkinter'):
        if sys.modules.get(name) is not None:  # gi is blocked with None
            report['errors'][name] = 'excluded module was imported'
    print(json.dumps(report, indent=2))
    return 1 if report['errors'] else 0


def main():
    multiprocessing.freeze_support()
    set_process_defaults()
    if '--check-imports' in sys.argv[1:]:
        sys.modules.setdefault('gi', None)
        return check_imports()
    from modern.backend.__main__ import main as backend_main
    return backend_main()


if __name__ == '__main__':
    sys.exit(main())
