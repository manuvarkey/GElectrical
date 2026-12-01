"""Bundled fonts (owner decision A11): files, licences, registration with
fontconfig and Matplotlib, and the report @font-face rules."""

import os
import subprocess
import sys
import textwrap

import pytest

from gelectrical.core import fonts, style

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_bundled_files_and_licences_exist():
    for path in fonts.bundled_font_files():
        assert os.path.getsize(path) > 50_000, path
    for name in ('LICENSE-Iosevka.md', 'LICENSE-osifont-GPL-3.0.txt', 'README.md'):
        assert os.path.isfile(os.path.join(fonts.FONT_DIR, name))
    assert fonts.bundled_families() == ['osifont', 'Iosevka']


def test_defaults_are_the_bundled_fonts():
    assert style.SCHEM_FONT_FACE == 'osifont'
    assert style.REPORT_FONT_FACE == 'Iosevka' and style.REPORT_GRAPH_FONT_FACE == 'Iosevka'


def test_css_font_faces_reference_the_bundled_files():
    css = fonts.css_font_faces()
    for path in fonts.bundled_font_files():
        assert 'file://' in css and os.path.basename(path) in css
    assert css.count('@font-face') == 3


@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='isolated fontconfig set-up is Linux only')
def test_registration_makes_bundled_fonts_available_without_installing(tmp_path):
    """A fontconfig configuration with one system folder knows neither font;
    after registration Cairo resolves both and the font list has them"""
    dejavu = '/usr/share/fonts/truetype/dejavu'
    if not os.path.isdir(dejavu):
        pytest.skip('DejaVu fonts not installed')
    conf = tmp_path / 'fonts.conf'
    conf.write_text('<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>'
                    '<dir>%s</dir><cachedir>%s</cachedir></fontconfig>' % (dejavu, tmp_path / 'cache'),
                    encoding='utf-8')
    script = textwrap.dedent('''
        import sys, cairo
        sys.modules['gi'] = None
        def width(face):
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 10, 10)
            context = cairo.Context(surface)
            context.select_font_face(face)
            context.set_font_size(20)
            return context.text_extents('Load X1 400V')[4]
        fallback = width('no-such-font')
        from gelectrical.core import fonts
        result = fonts.register_bundled_fonts()
        families = fonts.system_font_families()
        print(result['fontconfig'], width('osifont') != fallback, width('Iosevka') != fallback,
              'osifont' in families, 'Iosevka' in families, 'DejaVu Sans' in families,
              'matplotlib' in sys.modules)
    ''')
    env = dict(os.environ, FONTCONFIG_FILE=str(conf), PYTHONPATH=ROOT)
    out = subprocess.run([sys.executable, '-c', script], env=env, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.split() == ['True'] * 6 + ['False'], out.stdout
