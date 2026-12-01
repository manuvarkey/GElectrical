#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.

"""Fonts bundled with GElectrical and the font list of the font settings.

``gelectrical/fonts/`` holds osifont (drawing default, GPL-3.0 with font
exception) and Iosevka Regular/Bold (report default, SIL OFL 1.1, subset to
Latin, Greek and technical symbols). :func:`register_bundled_fonts` makes
them available to every renderer of the process without installing them:

* fontconfig (Cairo drawing text on Linux and macOS, Pango of the legacy UI):
  ``FcConfigAppFontAddDir`` on the current configuration;
* Windows GDI (Cairo's win32 font backend): ``AddFontResourceExW`` private to
  the process;
* Matplotlib (report graphs): ``fontManager.addfont``.

WeasyPrint creates its own fontconfig configuration, so reports reference
the bundled files with ``@font-face`` rules (:func:`css_font_faces`).
Registration is idempotent and never fails the caller. The backend
registers with Matplotlib only when Matplotlib is first used
(``register_bundled_fonts(matplotlib=False)`` at start-up, then
:class:`gelectrical.reports.graph.GraphImage` and the font lists), so that
start-up does not import Matplotlib (packaging section 6).
"""

import ctypes
import ctypes.util
import logging
import os
import sys
import threading
from pathlib import Path

from .paths import abs_path

log = logging.getLogger(__name__)

FONT_DIR = abs_path('fonts')
# family -> [(file, weight, style)]
BUNDLED_FONTS = {
    'osifont': [('osifont.ttf', 400, 'normal')],
    'Iosevka': [('Iosevka-Regular.ttf', 400, 'normal'), ('Iosevka-Bold.ttf', 700, 'normal')],
}
GENERIC_FAMILIES = ('monospace', 'sans-serif', 'serif')

_registered = {}   # renderer -> registered (each renderer once)
_lock = threading.Lock()   # the backend warm-up thread may register concurrently


def bundled_font_files():
    return [os.path.join(FONT_DIR, name) for faces in BUNDLED_FONTS.values() for name, _w, _s in faces]


def bundled_families():
    return list(BUNDLED_FONTS)


def _fontconfig_library():
    """The fontconfig library already used by Cairo (loaded with Cairo first)"""
    import cairo  # noqa: F401  (loads Cairo and its fontconfig)
    candidates = []
    if sys.platform.startswith('linux'):
        candidates.append('libfontconfig.so.1')
    elif sys.platform == 'darwin':
        candidates += [os.path.join(sys.prefix, 'lib', 'libfontconfig.1.dylib'), 'libfontconfig.1.dylib']
    else:
        candidates += [os.path.join(sys.prefix, 'Library', 'bin', 'fontconfig-1.dll'),
                       os.path.join(sys.prefix, 'Library', 'bin', 'libfontconfig-1.dll')]
    if getattr(sys, 'frozen', False):
        base = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
        candidates += [os.path.join(base, name) for name in ('libfontconfig.so.1', 'libfontconfig.1.dylib',
                                                              'fontconfig-1.dll', 'libfontconfig-1.dll')]
    found = ctypes.util.find_library('fontconfig')
    if found:
        candidates.append(found)
    for candidate in candidates:
        try:
            return ctypes.CDLL(candidate)
        except OSError:
            continue
    return None


def _register_fontconfig():
    library = _fontconfig_library()
    if library is None:
        return False
    add_dir = library.FcConfigAppFontAddDir
    add_dir.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    add_dir.restype = ctypes.c_int
    return bool(add_dir(None, os.fsencode(FONT_DIR)))


def _register_gdi():
    if os.name != 'nt':
        return False
    FR_PRIVATE = 0x10
    gdi32 = ctypes.WinDLL('gdi32')
    return all(gdi32.AddFontResourceExW(path, FR_PRIVATE, 0) > 0 for path in bundled_font_files())


def _register_matplotlib():
    from matplotlib import font_manager
    known = {os.path.realpath(entry.fname) for entry in font_manager.fontManager.ttflist}
    for path in bundled_font_files():
        if os.path.realpath(path) not in known:
            font_manager.fontManager.addfont(path)
    return True


def register_bundled_fonts(matplotlib=True):
    """Register the bundled fonts with every renderer of this process (without
    Matplotlib when ``matplotlib`` is false; a later call adds it); returns
    ``{renderer: registered}`` of the renderers done so far (each renderer is
    registered once)"""
    renderers = [('fontconfig', _register_fontconfig), ('gdi', _register_gdi)]
    if matplotlib:
        renderers.append(('matplotlib', _register_matplotlib))
    done = {}
    with _lock:
        for name, func in renderers:
            if name in _registered:
                continue
            try:
                done[name] = func()
            except Exception:
                log.warning('register_bundled_fonts - %s registration failed', name, exc_info=True)
                done[name] = False
            _registered[name] = done[name]
        result = dict(_registered)
    if done:
        log.info('register_bundled_fonts - %s', done)
    return result


def css_font_faces():
    """``@font-face`` rules of the bundled fonts (file URIs) for reports"""
    rules = []
    for family, faces in BUNDLED_FONTS.items():
        for name, weight, style in faces:
            uri = Path(FONT_DIR, name).resolve().as_uri()
            rules.append('@font-face {\n  font-family: "%s";\n  src: url("%s") format("truetype");\n'
                         '  font-weight: %d;\n  font-style: %s;\n}' % (family, uri, weight, style))
    return '\n'.join(rules) + '\n'


def system_font_families():
    """Font family names known to Matplotlib's font manager (headless), with
    the bundled families registered first"""
    register_bundled_fonts()
    try:
        from matplotlib import font_manager
        return sorted({entry.name for entry in font_manager.fontManager.ttflist}, key=str.lower)
    except Exception:
        log.warning('system_font_families - font list unavailable', exc_info=True)
        return list(BUNDLED_FONTS)
