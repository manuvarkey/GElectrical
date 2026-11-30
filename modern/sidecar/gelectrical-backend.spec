# -*- mode: python -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey
#
# PyInstaller spec of the backend sidecar (milestone M5, ADR 0010): onedir
# build of modern/sidecar/entry.py from the pixi environment. Run it through
# `pixi run -e bundle bundle-backend` (modern/bundle_backend.py), which sets
# the options below and checks the result.
#
# Environment options (set by modern/bundle_backend.py):
#   GELECTRICAL_SIDECAR_WEASYPRINT=0   do not bundle WeasyPrint (Windows:
#                                      the official executable is used, ADR 0016)
#
# Every data directory the engine reads at run time is listed in DATA_DIRS;
# a new one must be added here as well as to pyinstaller_spec.spec and
# MANIFEST.in (AGENTS.md).

import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = os.path.abspath(os.path.join(SPECPATH, '..', '..'))
WITH_WEASYPRINT = os.environ.get('GELECTRICAL_SIDECAR_WEASYPRINT', '1') != '0'

# Engine data read through gelectrical.core.paths.abs_path(); MCP skill
# libraries read by modern/backend/mcp/skills.py (M13)
DATA_DIRS = ['gelectrical/database', 'gelectrical/templates', 'gelectrical/icons', 'gelectrical/fonts',
             'modern/backend/data/skills']
DATA_SUFFIXES = ('.csv', '.json', '.html', '.css', '.svg', '.md', '.ttf', '.txt')


def engine_data():
    datas = []
    for data_dir in DATA_DIRS:
        for folder, _dirs, files in os.walk(os.path.join(ROOT, data_dir)):
            for name in files:
                if name.endswith(DATA_SUFFIXES):
                    relative = os.path.relpath(folder, ROOT)
                    datas.append((os.path.join(folder, name), relative))
    return datas


datas = engine_data()
datas += collect_data_files('pandapower')
# MCP server (M13, ADR 0025): the SDK reads package metadata at run time
for package in ('mcp', 'mcp-types', 'uvicorn', 'starlette', 'pydantic'):
    try:
        datas += copy_metadata(package)
    except Exception:
        pass


def engine_module(name):
    return not (name.startswith('gelectrical.gtk') or name == 'gelectrical.misc')


hiddenimports = collect_submodules('modern.backend') + collect_submodules('gelectrical', filter=engine_module)
# pandapower imports parts of itself lazily (estimation, protection, plotting)
hiddenimports += collect_submodules('pandapower', filter=lambda name: '.test' not in name)
hiddenimports += ['llvmlite']
# MCP server (imported lazily when the listener starts)
hiddenimports += collect_submodules('mcp', filter=lambda name: not name.startswith('mcp.cli'))
hiddenimports += collect_submodules('mcp_types') + collect_submodules('uvicorn')

excludes = [
    # GUI toolkits: the backend never loads GTK (ADR 0014, ADR 0018)
    'gi', 'gelectrical.gtk', 'gelectrical.misc', 'tkinter', '_tkinter', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6',
    'wx', 'IPython', 'jupyter', 'notebook',
    # Test and development packages
    'pytest', '_pytest', 'pandapower.test', 'numba.tests', 'numpy.tests', 'scipy.tests',
    'pandas.tests', 'networkx.tests', 'matplotlib.tests',
    # Optional pandapower extras not used by GElectrical
    'plotly', 'geopandas', 'psycopg2', 'sqlalchemy', 'lightsim2grid', 'ortools', 'julia',
]
if not WITH_WEASYPRINT:
    # fontTools stays: Matplotlib's Agg, SVG and PDF back ends need it
    excludes += ['weasyprint', 'pydyf', 'tinycss2', 'cssselect2', 'pyphen', 'tinyhtml5']

a = Analysis(
    [os.path.join(SPECPATH, 'entry.py')],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    # Agg (PNG), svg (report graphs, graph.py) and pdf; no GUI back ends
    hooksconfig={'matplotlib': {'backends': ['Agg', 'svg', 'pdf']}},
    runtime_hooks=[],
    excludes=excludes,
    # Numba caches compiled functions next to their source; it needs the .py
    # files of the jitted pandapower modules (the PYZ alone has no source).
    module_collection_mode={'pandapower': 'pyz+py'},
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='gelectrical-backend',
    debug=False,
    strip=False,
    upx=False,
    console=True,  # stdin/stdout are the protocol; Tauri hides the window
    icon=os.path.join(ROOT, 'GElectrical.ico') if os.name == 'nt' else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='gelectrical-backend',
)
