# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Build the Linux AppImage with the backend sidecar (milestone M14, ADR 0027).

Tauri's AppImage bundler runs linuxdeploy over every ELF file of the AppDir.
With the PyInstaller sidecar among the resources it resolves the sidecar's
conda libraries against the build machine, copies host libraries (BLAS,
LAPACK, gfortran) next to them and fails on the ones it cannot find
(``Could not find dependency: libcblas.so.3``). The sidecar is
self-contained, so it is left out of linuxdeploy's pass:

1. ``tauri build --bundles appimage`` with ``tauri.appimage.conf.json``
   (the bundle resources without ``backend/``);
2. the AppImage is extracted, ``resources/backend/`` is copied into
   ``usr/lib/GElectrical/backend`` (the Tauri resource directory; links kept);
3. ``appimagetool`` packs the AppDir again in place of Tauri's AppImage.

Run after ``pixi run -e bundle bundle-backend``, with the system Python::

    python3 modern/bundle_appimage.py [--appimagetool /path/to/appimagetool]

``APPIMAGETOOL`` may name the tool instead; by default the appimagetool
inside the linuxdeploy AppImage plugin that Tauri downloaded for step 1
(``~/.cache/tauri``) is used. Without FUSE set ``APPIMAGE_EXTRACT_AND_RUN=1``.
"""

import argparse
import glob
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAURI = os.path.join(ROOT, 'modern', 'src-tauri')
BACKEND = os.path.join(TAURI, 'resources', 'backend')
BUNDLE = os.path.join(TAURI, 'target', 'release', 'bundle', 'appimage')
WORK = os.path.join(ROOT, 'build', 'appimage')
TAURI_CACHE = os.path.join(os.path.expanduser('~'), '.cache', 'tauri')
PRODUCT = 'GElectrical'


def run(command, **kwargs):
    print('+', ' '.join(command), flush=True)
    subprocess.run(command, check=True, **kwargs)


def newest_appimage():
    found = sorted(glob.glob(os.path.join(BUNDLE, '*.AppImage')), key=os.path.getmtime)
    if not found:
        sys.exit('No AppImage in ' + BUNDLE)
    return found[-1]


def cached_appimagetool():
    """appimagetool of the linuxdeploy plugin Tauri downloaded (extracted once)"""
    plugins = glob.glob(os.path.join(TAURI_CACHE, 'linuxdeploy-plugin-appimage*.AppImage'))
    if not plugins:
        return None
    folder = os.path.join(ROOT, 'build', 'appimagetool')
    tool = os.path.join(folder, 'squashfs-root', 'appimagetool-prefix', 'AppRun')
    if not os.path.exists(tool):
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        run([plugins[0], '--appimage-extract'], cwd=folder, stdout=subprocess.DEVNULL)
    return tool if os.path.exists(tool) else None


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--appimagetool', default=os.environ.get('APPIMAGETOOL'),
                        help='appimagetool executable (default: $APPIMAGETOOL)')
    parser.add_argument('--skip-build', action='store_true',
                        help='repack the AppImage already in the bundle folder')
    args = parser.parse_args()
    executable = os.path.join(BACKEND, 'gelectrical-backend')
    if not os.path.isfile(executable):
        sys.exit('Sidecar missing; run `pixi run -e bundle bundle-backend` first: ' + executable)

    if not args.skip_build:
        # A previous .deb build leaves the sidecar among the staged resources,
        # where the AppImage bundler would pick it up again
        for stale in (os.path.join(TAURI, 'target', 'release', 'backend'), BUNDLE,
                      os.path.join(os.path.dirname(BUNDLE), 'appimage_deb')):
            shutil.rmtree(stale, ignore_errors=True)
        run(['npm', 'run', 'tauri', '--', 'build', '--bundles', 'appimage',
             '--config', 'modern/src-tauri/tauri.appimage.conf.json'], cwd=ROOT)
    appimage = newest_appimage()
    tool = args.appimagetool or cached_appimagetool()
    if not tool:
        sys.exit('appimagetool not found (--appimagetool or APPIMAGETOOL)')

    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    run([appimage, '--appimage-extract'], cwd=WORK, stdout=subprocess.DEVNULL)
    appdir = os.path.join(WORK, 'squashfs-root')
    target = os.path.join(appdir, 'usr', 'lib', PRODUCT, 'backend')
    if os.path.exists(target):
        sys.exit('The AppImage already contains a backend: ' + target)
    print('Copying the sidecar into', target, flush=True)
    shutil.copytree(BACKEND, target, symlinks=True)

    env = dict(os.environ, ARCH='x86_64')
    packed = os.path.join(WORK, os.path.basename(appimage))
    run([tool, '--no-appstream', appdir, packed], env=env)
    os.replace(packed, appimage)
    shutil.rmtree(appdir)
    size = os.path.getsize(appimage) / 2 ** 20
    print('AppImage with sidecar: %s (%.1f MiB)' % (appimage, size))


if __name__ == '__main__':
    main()
