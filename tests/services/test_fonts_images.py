"""Owner decisions of 2026-11-30: font chooser with installed and bundled
fonts (A11), report font embedded from the bundled files, selection list
images (C01)."""

import os
import re
import sys
import zlib
import pytest

from conftest import RADIAL, wait_job


def pdf_fonts(data):
    """/BaseFont names of a PDF, also inside compressed object streams"""
    pattern = rb'/BaseFont\s*/([A-Za-z0-9+_-]+)'
    names = set(re.findall(pattern, data))
    for match in re.finditer(rb'stream\r?\n(.*?)endstream', data, re.S):
        try:
            names |= set(re.findall(pattern, zlib.decompress(match.group(1))))
        except zlib.error:
            pass
    return names


def test_settings_list_installed_and_bundled_fonts(runtime):
    data = runtime.call('settings.get')
    assert data['bundled_fonts'] == ['osifont', 'Iosevka']
    families = data['font_families']
    assert 'osifont' in families and 'Iosevka' in families
    assert families == sorted(families, key=str.lower)
    # The defaults are bundled, so no fallback warning on a clean machine
    defaults = {w['code'] for w in data['font_warnings']}
    assert 'drawing_font' not in defaults and 'report_font' not in defaults


def test_interface_font_defaults_to_the_system_font(runtime):
    data = runtime.call('settings.get')
    assert data['pages']['Interface']['values']['interface_font'] == ''
    assert data['interface_font'] == {'family': '', 'size': None}
    # Windows metrics only; the shell or the CSS menu font gives it elsewhere
    if sys.platform != 'win32':
        assert data['desktop_font'] == {}
    data = runtime.call('settings.set', {'values': {'Interface': {'interface_font': 'Iosevka 11'}}})
    assert data['interface_font'] == {'family': 'iosevka', 'size': 11}
    data = runtime.call('settings.set', {'values': {'Interface': {'interface_font': '12'}}})
    assert data['interface_font'] == {'family': '', 'size': 12}   # system font, own size


def test_unavailable_interface_font_falls_back_to_the_system_font(tmp_path, monkeypatch):
    from modern.backend.services import settings as settings_service
    monkeypatch.setattr(settings_service, 'installed_font_families', lambda: {'dejavu sans'})
    store = settings_service.SettingsStore(str(tmp_path), persist=False)
    store.update({'Interface': {'interface_font': 'Nonexistent Font 10'}})
    assert store.effective_fonts['interface_font'] == ('', 10)
    warning = [w for w in store.font_warnings if w['code'] == 'interface_font']
    assert warning and warning[0]['fallback'] == 'system font'
    store.update({'Interface': {'interface_font': 'DejaVu Sans 10'}})
    assert store.effective_fonts['interface_font'] == ('dejavu sans', 10)
    assert not [w for w in store.font_warnings if w['code'] == 'interface_font']


def test_selection_images_are_served_for_every_field_that_names_them(runtime):
    names = set()
    for element in runtime.call('catalog.element_types', {'advanced': True})['types']:
        for field in element['fields']:
            names.update(n for n in field.get('selection_images') or [] if n)
    assert 'cable_iec_a1.svg' in names
    images = runtime.call('catalog.images', {'names': sorted(names)})
    assert set(images) == names
    assert all(text.lstrip().startswith(('<?xml', '<svg')) for text in images.values())
    # Only file names of the icon folder
    assert runtime.call('catalog.images', {'names': ['../database/cb.csv', 'nope.svg', 'line.py']}) == {}


def test_report_embeds_the_bundled_report_font(runtime, tmp_path):
    runtime.call('project.open', {'path': RADIAL})
    job = wait_job(runtime, runtime.call('analysis.start', {'settings': {
        'diagnostics': True, 'powerflow': True, 'sc_sym': True, 'sc_gf': True}})['job'])
    assert job['status'] == 'finished', job
    job = wait_job(runtime, runtime.call('export.report', {'folder': str(tmp_path)})['job'])
    assert job['status'] == 'finished', job
    css = (tmp_path / 'report.css').read_text(encoding='utf-8')
    assert '@font-face' in css and 'Iosevka-Regular.ttf' in css and 'font-family: "Iosevka"' in css
    pdf = (tmp_path / 'report.pdf').read_bytes()
    assert any(name.endswith(b'+Iosevka') for name in pdf_fonts(pdf)), pdf_fonts(pdf)
    assert os.path.getsize(tmp_path / 'report.pdf') > 1000


def test_view_state_is_validated_merged_and_persisted(runtime, tmp_path):
    from modern.backend.protocol import ServiceError
    from modern.backend.services.settings import SettingsStore
    assert runtime.call('settings.get')['view'] == {}
    view = runtime.call('settings.set_view', {'values': {'left_width': 260, 'library_dialog': [900, 600]}})
    assert view == {'view': {'left_width': 260, 'library_dialog': [900, 600]}}
    view = runtime.call('settings.set_view', {'values': {'left_width': None, 'right_width': 360}})
    assert view['view'] == {'library_dialog': [900, 600], 'right_width': 360}
    assert runtime.call('settings.get')['view'] == view['view']
    for bad in ({'Bad-Key': 1}, {'left_width': -1}, {'left_width': 'wide'}, {'size': [1, 2, 3]},
                {'left_width': True}):
        with pytest.raises(ServiceError):
            runtime.call('settings.set_view', {'values': bad})
    store = SettingsStore(str(tmp_path), apply_style=False)
    store.update_view({'coordination_dialog': [1000, 700]})
    assert SettingsStore(str(tmp_path), apply_style=False).view == {'coordination_dialog': [1000, 700]}
