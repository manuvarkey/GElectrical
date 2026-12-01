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
  the process.

WeasyPrint creates its own fontconfig configuration, so reports (and the
SVG report graphs in them) reference the bundled files with ``@font-face``
rules (:func:`css_font_faces`). Registration is idempotent and never fails
the caller. The legacy GTK graph view registers the fonts with Matplotlib
itself (``gelectrical.gtk.view.graph``); the engine does not use Matplotlib
(ADR 0028). :func:`system_font_families` lists the families known to
fontconfig.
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


def register_bundled_fonts():
    """Register the bundled fonts with every renderer of this process;
    returns ``{renderer: registered}`` (each renderer is registered once)"""
    renderers = [('fontconfig', _register_fontconfig), ('gdi', _register_gdi)]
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


class _FcFontSet(ctypes.Structure):
    _fields_ = [('nfont', ctypes.c_int), ('sfont', ctypes.c_int), ('fonts', ctypes.POINTER(ctypes.c_void_p))]


def _fontconfig_families():
    """Family names of every font known to fontconfig (English or untagged
    names; a font with several names contributes each), or ``None``"""
    library = _fontconfig_library()
    if library is None:
        return None
    library.FcPatternCreate.restype = ctypes.c_void_p
    library.FcObjectSetBuild.restype = ctypes.c_void_p
    library.FcFontList.restype = ctypes.POINTER(_FcFontSet)
    library.FcFontList.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    library.FcPatternGetString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
                                           ctypes.POINTER(ctypes.c_char_p)]
    library.FcPatternGetString.restype = ctypes.c_int
    library.FcFontSetDestroy.argtypes = [ctypes.c_void_p]
    library.FcObjectSetDestroy.argtypes = [ctypes.c_void_p]
    library.FcPatternDestroy.argtypes = [ctypes.c_void_p]
    FC_RESULT_MATCH = 0
    pattern = library.FcPatternCreate()
    objects = library.FcObjectSetBuild(b'family', b'familylang', None)
    font_set = library.FcFontList(None, pattern, objects)
    families = set()
    try:
        if not font_set:
            return None
        for i in range(font_set.contents.nfont):
            font = font_set.contents.fonts[i]
            index = 0
            while True:
                family = ctypes.c_char_p()
                if library.FcPatternGetString(font, b'family', index, ctypes.byref(family)) != FC_RESULT_MATCH:
                    break
                lang = ctypes.c_char_p()
                has_lang = library.FcPatternGetString(font, b'familylang', index, ctypes.byref(lang)) == FC_RESULT_MATCH
                if family.value and (not has_lang or lang.value.lower().startswith(b'en')):
                    families.add(family.value.decode('utf-8', 'replace'))
                index += 1
    finally:
        if font_set:
            library.FcFontSetDestroy(font_set)
        library.FcObjectSetDestroy(objects)
        library.FcPatternDestroy(pattern)
    return families


def system_font_families():
    """Font family names known to fontconfig (the library Cairo and Pango
    resolve fonts with), with the bundled families registered first"""
    register_bundled_fonts()
    try:
        families = _fontconfig_families()
    except Exception:
        log.warning('system_font_families - font list unavailable', exc_info=True)
        families = None
    if not families:
        return list(BUNDLED_FONTS)
    return sorted(families | set(BUNDLED_FONTS), key=str.lower)
