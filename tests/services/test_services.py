"""Command contract, sessions and persistence through the services (M4)"""

import json
import os
import zipfile

import pytest

from gelectrical import persistence
from gelectrical.model.drawing import DrawingModel
from gelectrical.model.project import ProjectModel
from modern.backend.protocol import ServiceError
from modern.backend.services import library

from conftest import MULTISHEET, RADIAL, SAMPLE, first_sheet, strip_uids, wait_job


def stored(runtime, session=None):
    """The document as it would be written to the file (JSON values)"""
    def read():
        from modern.backend.document import storage_model
        settings, pages = storage_model(runtime.get_session(session).project)
        return json.loads(json.dumps({'settings': settings, 'pages': dict(pages)}))
    return runtime.run_on_owner(read).result()


def error_of(func, *args, **kwargs):
    with pytest.raises(ServiceError) as info:
        func(*args, **kwargs)
    return info.value


# -- identity ------------------------------------------------------------------

def test_uids_are_unique_and_survive_save_and_reopen(runtime, tmp_path):
    runtime.call('project.open', {'path': MULTISHEET})
    state = runtime.call('project.state')
    uids = [s['uid'] for s in state['sheets']]
    for sheet in state['sheets']:
        uids += [e['uid'] for e in runtime.call('drawing.sheet', {'sheet': sheet['uid']})['elements']]
    assert len(uids) == len(set(uids))
    target = str(tmp_path / 'saved.gepro')
    runtime.call('project.save_as', {'path': target})
    runtime.call('project.open', {'path': target})
    state = runtime.call('project.state')
    again = [s['uid'] for s in state['sheets']]
    for sheet in state['sheets']:
        again += [e['uid'] for e in runtime.call('drawing.sheet', {'sheet': sheet['uid']})['elements']]
    assert again == uids


def test_uids_stay_stable_across_deletes_and_undo(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    sheet = first_sheet(runtime)
    before = [e['uid'] for e in runtime.call('drawing.sheet', {'sheet': sheet})['elements']]
    runtime.call('drawing.delete', {'uids': [before[0]]})
    after = [e['uid'] for e in runtime.call('drawing.sheet', {'sheet': sheet})['elements']]
    assert after == before[1:]
    runtime.call('history.undo')
    assert [e['uid'] for e in runtime.call('drawing.sheet', {'sheet': sheet})['elements']] == before


# -- command contract -------------------------------------------------------------

def test_command_increments_revision_marks_dirty_and_emits_event(runtime, events):
    runtime.call('project.open', {'path': MULTISHEET})
    state = runtime.call('project.state')
    assert not state['dirty']
    events.clear()
    uid = runtime.call('drawing.sheet', {'sheet': first_sheet(runtime)})['elements'][0]['uid']
    result = runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'G-1'}})
    assert result['revision'] == state['revision'] + 1
    assert result['changes'] == [{'kind': 'element', 'uids': [uid]}]
    assert runtime.call('project.state')['dirty']
    changed = [e for e in events if e['event'] == 'changed']
    assert changed[-1]['revision'] == result['revision'] and changed[-1]['changes'] == result['changes']
    runtime.call('history.undo')
    assert not runtime.call('project.state')['dirty']   # back at the saved state


def test_validation_error_changes_nothing(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    initial = stored(runtime)
    revision = runtime.call('project.state')['revision']
    elements = runtime.call('drawing.sheet', {'sheet': first_sheet(runtime)})['elements']
    uid = elements[0]['uid']
    error = error_of(runtime.call, 'drawing.set_fields', {'uids': [uid], 'values': {'ref': 'X', 'no_field': 1}})
    assert error.code == 'VALIDATION_ERROR' and error.field == 'values.no_field'
    error = error_of(runtime.call, 'drawing.set_fields', {'uids': [uid], 'values': {'ref': 12}})
    assert error.code == 'VALIDATION_ERROR'
    error = error_of(runtime.call, 'drawing.delete', {'uids': ['00000000-0000-4000-8000-000000000000']})
    assert error.code == 'NOT_FOUND'
    error = error_of(runtime.call, 'drawing.delete', {'uids': 'not-a-list'})
    assert error.code == 'INVALID_REQUEST'
    error = error_of(runtime.call, 'drawing.delete', {'uids': [uid], 'unexpected': 1})
    assert error.code == 'INVALID_REQUEST'
    assert stored(runtime) == initial
    assert runtime.call('project.state')['revision'] == revision
    assert runtime.call('history.state')['undo_count'] == 0


def test_arithmetic_entry_uses_safe_expressions(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    sheet = runtime.call('drawing.sheet', {'sheet': first_sheet(runtime), 'detail': True})
    cable = next(e for e in sheet['elements'] if e['code'] == 'element_line_cable')
    schema = {f['code']: f for f in cable['field_schema']}
    code = next(c for c, f in schema.items() if f['type'] == 'float' and f['editable'] and f['enabled']
                and not f['selection_list'])
    runtime.call('drawing.set_fields', {'uids': [cable['uid']], 'values': {code: '2*(3+4)'}})
    assert runtime.call('drawing.element', {'uid': cable['uid']})['fields'][code] == 14.0
    error = error_of(runtime.call, 'drawing.set_fields',
                     {'uids': [cable['uid']], 'values': {code: '__import__("os").getcwd()'}})
    assert error.code == 'VALIDATION_ERROR'


def test_injected_failure_rolls_back_completely(runtime, monkeypatch):
    """A failure in the middle of an engine operation leaves no partial
    change: delete on two sheets fails after the first sheet was changed"""
    runtime.call('project.open', {'path': MULTISHEET})
    initial = stored(runtime)
    state = runtime.call('project.state')
    uids = [runtime.call('drawing.sheet', {'sheet': s['uid']})['elements'][0]['uid'] for s in state['sheets'][:2]]
    original = DrawingModel.delete_rows
    calls = []

    def failing(self, rows):
        calls.append(rows)
        if len(calls) == 2:
            raise RuntimeError('injected failure')
        return original(self, rows)

    monkeypatch.setattr(DrawingModel, 'delete_rows', failing)
    with pytest.raises(RuntimeError):
        runtime.call('drawing.delete', {'uids': uids})
    monkeypatch.setattr(DrawingModel, 'delete_rows', original)
    assert len(calls) == 2
    assert stored(runtime) == initial
    assert runtime.call('project.state')['revision'] == state['revision']
    assert runtime.call('history.state')['undo_count'] == 0
    # The session keeps working
    result = runtime.call('drawing.delete', {'uids': uids})
    assert result['label'] == "Delete draw elements at '[0]'"


def test_preview_returns_changes_without_committing(runtime, events):
    runtime.call('project.open', {'path': MULTISHEET})
    initial = stored(runtime)
    revision = runtime.call('project.state')['revision']
    events.clear()
    result = runtime.call('drawing.insert', {'sheet': first_sheet(runtime), 'code': 'element_load',
                                             'x': 4000, 'y': 4000, 'preview': True})
    assert result['preview'] is True
    assert result['label'] == 'Insert element(s) at None'
    assert result['changes'][0]['kind'] == 'element_added'
    assert stored(runtime) == initial
    assert runtime.call('project.state')['revision'] == revision
    assert runtime.call('history.state')['undo_count'] == 0
    assert not [e for e in events if e['event'] == 'changed']


def test_stale_revision_is_rejected(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    revision = runtime.call('project.state')['revision']
    uid = runtime.call('drawing.sheet', {'sheet': first_sheet(runtime)})['elements'][0]['uid']
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'A'}, 'if_revision': revision})
    error = error_of(runtime.call, 'drawing.set_fields',
                     {'uids': [uid], 'values': {'ref': 'B'}, 'if_revision': revision})
    assert error.code == 'STALE_REVISION'
    assert error.details == {'revision': revision + 1}
    assert runtime.call('drawing.element', {'uid': uid})['fields']['ref'] == 'A'


def test_no_change_records_no_history(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    element = runtime.call('drawing.sheet', {'sheet': first_sheet(runtime)})['elements'][0]
    result = runtime.call('drawing.set_fields', {'uids': [element['uid']], 'values': {'ref': element['fields']['ref']}})
    assert result['changes'] == [] and result['label'] is None
    assert runtime.call('history.state')['undo_count'] == 0


def test_undo_redo_sequence_restores_each_state(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    sheet = first_sheet(runtime)
    states = [stored(runtime)]
    uid = runtime.call('drawing.sheet', {'sheet': sheet})['elements'][0]['uid']
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'S1'}})
    states.append(stored(runtime))
    runtime.call('drawing.insert', {'sheet': sheet, 'code': 'element_load', 'x': 4000, 'y': 4000})
    states.append(stored(runtime))
    runtime.call('drawing.add_sheet', {})
    states.append(stored(runtime))
    runtime.call('drawing.renumber', {'mode': 'All'})
    states.append(stored(runtime))
    for expected in reversed(states[:-1]):
        runtime.call('history.undo')
        assert stored(runtime) == expected
    for expected in states[1:]:
        runtime.call('history.redo')
        assert stored(runtime) == expected
    runtime.call('history.undo')
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'NEW'}})
    assert runtime.call('history.state')['can_redo'] is False


def test_history_is_bounded(events):
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    import conftest
    rt = Runtime(emit=events.append, settings=SettingsStore(conftest._DATA_DIR, persist=False), history_limit=3)
    try:
        uid = rt.call('drawing.insert', {'sheet': first_sheet(rt), 'code': 'element_load', 'x': 100, 'y': 100})['value']['uids'][0]
        for n in range(6):
            rt.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'L%d' % n}})
        assert rt.call('history.state')['undo_count'] == 3
    finally:
        rt.close()


# -- sessions -------------------------------------------------------------------------

def test_sessions_are_isolated(runtime):
    runtime.call('session.create', {'session': 'second'})
    runtime.call('project.open', {'path': MULTISHEET})
    runtime.call('project.open', {'path': MULTISHEET}, session='second')
    runtime.call('project.set_settings', {'values': {'Information': {'project_name': 'Only main'}}})
    second = runtime.call('project.settings', session='second')
    assert second['pages']['Information']['values']['project_name'] != 'Only main'
    assert runtime.call('history.state', session='second')['undo_count'] == 0
    # An element drawn in one session is not in the other's document (the
    # file's own elements keep their stored uids in both sessions)
    uid = runtime.call('drawing.insert', {'sheet': first_sheet(runtime), 'code': 'element_load',
                                          'x': 100, 'y': 100})['value']['uids'][0]
    other = runtime.call('drawing.sheet', {'sheet': first_sheet(runtime, 'second')}, session='second')
    assert uid not in [e['uid'] for e in other['elements']]
    sessions = runtime.call('session.list')
    assert [s['session'] for s in sessions['sessions']] == ['main', 'second']
    runtime.call('session.close', {'session': 'second'})
    assert error_of(runtime.call, 'project.state', session='second').code == 'NOT_FOUND'


def test_new_projects_do_not_share_defaults(runtime):
    runtime.call('session.create', {'session': 'b'})
    runtime.call('project.set_settings', {'values': {'Simulation': {'grid_frequency': 60}}})
    assert runtime.call('project.settings', session='b')['pages']['Simulation']['values']['grid_frequency'] == 50


# -- persistence -----------------------------------------------------------------------

def test_saved_file_opens_in_legacy_loader_with_same_model(runtime, tmp_path):
    runtime.call('project.open', {'path': SAMPLE})
    target = str(tmp_path / 'modern.gepro')
    runtime.call('project.save_as', {'path': target})
    with zipfile.ZipFile(target) as archive:
        document = json.loads(archive.read('document.json'))
        page = json.loads(archive.read('proj_drawing_page_0.json'))
    assert document['_file_version'] == 'GELECTRICAL_FILE_REFERENCE_VER_2'  # ADR 0047
    assert document['app']['saved_by'] == 'modern'
    assert 'uid' in page[1] and all('uid' in e for e in page[1]['elements'])
    assemblies = [e for e in page[1]['elements'] if e['code'] == 'element_assembly']
    assert assemblies and all(len(a['children_uids']) == len(a['children_codes']) for a in assemblies)
    # Legacy loader (the GTK app uses the same engine call)
    original, reloaded = ProjectModel(), ProjectModel()
    persistence.load_project(original, SAMPLE)
    persistence.load_project(reloaded, target)
    a_settings, a_pages = original.get_model()
    b_settings, b_pages = reloaded.get_model()
    assert strip_uids(b_settings) == strip_uids(a_settings)
    assert strip_uids(dict(b_pages)) == strip_uids(dict(a_pages))


def test_save_is_atomic_and_keeps_backup(runtime, tmp_path, monkeypatch):
    runtime.call('project.open', {'path': MULTISHEET})
    target = str(tmp_path / 'p.gepro')
    runtime.call('project.save_as', {'path': target})
    assert not runtime.call('project.state')['dirty']
    first = open(target, 'rb').read()
    uid = runtime.call('drawing.sheet', {'sheet': first_sheet(runtime)})['elements'][0]['uid']
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'SAVED-2'}})
    runtime.call('project.save')
    assert open(target + '.bak', 'rb').read() == first
    second = open(target, 'rb').read()
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'SAVED-3'}})

    def broken_replace(src, dst):
        raise OSError('disk full')
    monkeypatch.setattr(os, 'replace', broken_replace)
    error = error_of(runtime.call, 'project.save')
    assert error.code == 'FILE_ERROR'
    monkeypatch.undo()
    assert open(target, 'rb').read() == second
    assert runtime.call('project.state')['dirty']
    assert [f for f in os.listdir(tmp_path) if f.endswith('.tmp')] == []


def test_open_errors_are_reported(runtime, tmp_path):
    bad = tmp_path / 'bad.gepro'
    bad.write_bytes(b'not a zip')
    error = error_of(runtime.call, 'project.open', {'path': str(bad)})
    assert error.code == 'FILE_ERROR' and 'Error opening file' in error.message
    error = error_of(runtime.call, 'project.open', {'path': str(tmp_path / 'missing.gepro')})
    assert error.code == 'FILE_ERROR'
    # The open document is unchanged
    assert runtime.call('project.state')['path'] is None


def test_save_without_path_needs_save_as(runtime):
    assert error_of(runtime.call, 'project.save').code == 'VALIDATION_ERROR'


# -- catalogue, library, load profiles, protection ----------------------------------------

def test_catalog_types_come_from_element_classes(runtime):
    catalog = runtime.call('catalog.element_types')
    codes = [t['code'] for t in catalog['types']]
    assert 'element_load' in codes and 'element_display_node' not in codes
    load = runtime.call('catalog.element_type', {'code': 'element_load'})
    assert {'ref', 'load_profile'} <= {f['code'] for f in load['fields']}
    assert len(runtime.call('catalog.element_types', {'advanced': True})['types']) >= len(codes)
    assert error_of(runtime.call, 'catalog.element_type', {'code': 'nope'}).code == 'NOT_FOUND'


def test_library_catalogue_and_item(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    cable = next(e for e in runtime.call('drawing.sheet', {'sheet': first_sheet(runtime)})['elements']
                 if e['code'] == 'element_line_cable')
    catalogue = runtime.call('library.catalogue', {'uid': cable['uid']})
    assert catalogue['database'] == 'cable_iec.csv' and catalogue['categories']
    category = catalogue['categories'][0]
    item = runtime.call('library.item', {'uid': cable['uid'], 'category': category['category'],
                                          'item': category['items'][0]})
    assert item['values']
    found = runtime.call('library.catalogue', {'uid': cable['uid'], 'search': category['items'][0]})
    assert any(category['items'][0] in c['items'] for c in found['categories'])
    # The element type gives the same as an element of it
    by_type = {'code': 'element_line_cable'}
    assert runtime.call('library.catalogue', by_type) == catalogue
    assert runtime.call('library.item', {**by_type, 'category': category['category'], 'item': category['items'][0]}) == item
    for params, field in (({}, 'uid'), ({'uid': cable['uid'], **by_type}, 'uid'), ({'code': 'nope'}, 'code'),
                          ({'code': 'element_grid'}, 'code')):
        assert error_of(runtime.call, 'library.catalogue', params).field == field


@pytest.mark.parametrize('search, names, found', [
    ('6a', ['6A, B Curve', '16A, B Curve', '1.6A, B Curve'], ['6A, B Curve']),
    ('250kVA', ['250kVA, 11kV/433V', '1250kVA, 11kV/433V'], ['250kVA, 11kV/433V']),
    ('433v 11KV', ['250kVA, 11kV/433V', '250kVA, 33kV/433V'], ['250kVA, 11kV/433V']),   # any order, no regard to capitals
    ('mcb b', ['6A, B Curve', '6A, C Curve'], ['6A, B Curve', '6A, C Curve']),   # both in "MCB - Maker"
    ('mcb maker 6a b+', ['6A, B+', '6A, C'], ['6A, B+']),   # category and item together; signs are only signs
    ('mcb 7a', ['6A, B Curve'], []),
    ('a,', ['6A, B', '6'], ['6A, B']),
    (' \t ', ['6A', '16A'], ['6A', '16A'])])
def test_library_search_finds_words(runtime, monkeypatch, search, names, found):
    monkeypatch.setattr(library, 'load_library', lambda path: {'MCB - Maker': dict.fromkeys(names, {})})
    runtime.call('project.new')
    categories = runtime.call('library.catalogue', {'code': 'element_circuitbreaker', 'search': search})['categories']
    assert categories == ([{'category': 'MCB - Maker', 'items': found}] if found else [])


def test_loadprofiles_validation(runtime):
    profiles = runtime.call('loadprofiles.get')
    bad = {'p': ['Bad', [{'mode': 1, 'title': 'x', 'xval': [0, 1], 'yval': [1]}]]}
    assert error_of(runtime.call, 'loadprofiles.set', {'profiles': bad}).code == 'VALIDATION_ERROR'
    assert runtime.call('loadprofiles.get') == profiles


def test_protection_curves(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    breaker = next(e for e in runtime.call('drawing.sheet', {'sheet': first_sheet(runtime)})['elements']
                   if e['code'] == 'element_circuitbreaker')
    curves = runtime.call('protection.curves', {'uids': [breaker['uid']]})
    assert curves[0]['protection'] and curves[0]['curves']['pcurve_l']


def test_connectivity_nodes_use_uids(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    nodes = runtime.call('drawing.connectivity')['nodes']
    uids = set()
    for sheet in runtime.call('project.state')['sheets']:
        uids |= {e['uid'] for e in runtime.call('drawing.sheet', {'sheet': sheet['uid']})['elements']}
    assert nodes and all(member[0] in uids for node in nodes for member in node['members'])
    assert len({node['key'] for node in nodes}) == len(nodes)


def test_program_settings_roundtrip(tmp_path):
    from modern.backend.services.settings import SettingsStore
    store = SettingsStore(str(tmp_path))
    store.update({'Defaults': {'drawing_field_dept': 'Electrical'}})
    assert SettingsStore(str(tmp_path)).values['Defaults']['drawing_field_dept']['value'] == 'Electrical'
    with pytest.raises(ServiceError):
        store.update({'Paths': {'library_path': '/elsewhere'}})   # read-only field


def test_scene_matches_sheet_elements_and_has_no_overlay_without_results(runtime):
    """drawing.scene (M9): the sheet as display data, element ids are uids"""
    state = runtime.call('project.open', {'path': SAMPLE})
    for summary in state['sheets']:
        sheet = runtime.call('drawing.sheet', {'sheet': summary['uid']})
        scene = runtime.call('drawing.scene', {'sheet': summary['uid'], 'results': True})
        assert scene['id'] == summary['uid'] and scene['name'] == summary['name']
        assert [e['id'] for e in scene['elements']] == [e['uid'] for e in sheet['elements']]
        assert [e['code'] for e in scene['elements']] == [e['code'] for e in sheet['elements']]
        assert scene['frame'] and scene['width'] > 0 and scene['grid'] > 0
        assert set(scene['stroke_widths']) == {'thin', 'normal', 'thick', 'thicker'}
        assert scene['overlay'] is None
    assert runtime.call('project.state')['revision'] == state['revision']  # queries change nothing


def test_scene_overlay_shows_nodes_of_current_results_only(runtime):
    runtime.call('project.open', {'path': RADIAL})
    sheet = first_sheet(runtime)
    job = wait_job(runtime, runtime.call('analysis.start', {})['job'])
    assert job['status'] == 'finished'
    scene = runtime.call('drawing.scene', {'sheet': sheet, 'results': True})
    keys = {node['key'] for node in runtime.call('analysis.results')['nodes']}
    assert scene['overlay'] and {item['id'] for item in scene['overlay']} <= keys
    assert all(item['code'] == 'element_display_node' for item in scene['overlay'])
    # The live document never receives node display elements (E09)
    assert all(e['code'] != 'element_display_node' for e in scene['elements'])
    assert runtime.call('drawing.scene', {'sheet': sheet})['overlay'] is None
    uid = scene['elements'][0]['id']
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'EDITED'}})
    assert runtime.call('drawing.scene', {'sheet': sheet, 'results': True})['overlay'] is None


def test_recent_projects_follow_open_and_save_as(runtime, tmp_path):
    assert runtime.call('recent.list') == []
    runtime.call('project.open', {'path': RADIAL})
    runtime.call('project.open', {'path': SAMPLE})
    saved = runtime.call('project.save_as', {'path': str(tmp_path / 'copy')})['path']
    recent = runtime.call('recent.list')
    assert [r['path'] for r in recent] == [saved, os.path.abspath(SAMPLE), os.path.abspath(RADIAL)]
    assert recent[0]['name'] == 'copy.gepro' and all(r['exists'] for r in recent)
    runtime.call('project.open', {'path': RADIAL})
    assert runtime.call('recent.list')[0]['path'] == os.path.abspath(RADIAL)
    os.remove(saved)
    assert [r['exists'] for r in runtime.call('recent.list') if r['path'] == saved] == [False]
    after = runtime.call('recent.remove', {'path': saved})
    assert saved not in [r['path'] for r in after]


def test_recent_projects_persist(tmp_path):
    from modern.backend.services.settings import SettingsStore
    store = SettingsStore(str(tmp_path))
    store.add_recent(SAMPLE)
    store.add_recent(RADIAL)
    assert SettingsStore(str(tmp_path)).recent_files == [os.path.abspath(RADIAL), os.path.abspath(SAMPLE)]
    (tmp_path / 'recent.json').write_text('{broken', encoding='utf-8')
    assert SettingsStore(str(tmp_path)).recent_files == []


# -- M10 editing helpers ---------------------------------------------------------

def _translated(points, dx, dy):
    return [[x + dx, y + dy] for x, y in points]


@pytest.mark.parametrize('code, orientation, port', [
    ('element_circuitbreaker', 'vertical', 0),
    ('element_circuitbreaker', 'horizontal', 1),
    ('element_transformer', 'horizontal', 0),
    ('element_busbar', 'vertical', 2),
])
def test_floating_scene_equals_the_inserted_element(runtime, code, orientation, port):
    """drawing.floating_scene (M10): the insert preview is the element the
    insert command places, translated to the attachment point"""
    runtime.call('project.open', {'path': SAMPLE})
    sheet = first_sheet(runtime)
    revision = runtime.call('project.state')['revision']
    preview = runtime.call('drawing.floating_scene', {'sheet': sheet, 'code': code,
                                                     'orientation': orientation, 'attachment_port': port})
    assert runtime.call('project.state')['revision'] == revision  # a query changes nothing
    assert preview['rotatable'] and preview['port_count'] >= 2
    (floating,) = preview['elements']
    attachment = [p for p in floating['ports'] if p == [0, 0]]
    assert attachment, 'attachment port at the origin'
    x, y = 4000, 4000   # empty grid point away from every port
    result = runtime.call('drawing.insert', {'sheet': sheet, 'code': code, 'x': x, 'y': y,
                                             'orientation': orientation, 'attachment_port': port})
    uid = result['value']['uids'][0]
    placed = next(e for e in runtime.call('drawing.scene', {'sheet': sheet})['elements'] if e['id'] == uid)
    assert placed['ports'] == _translated(floating['ports'], x, y)
    assert placed['orientation'] == floating['orientation'] == orientation
    assert placed['layers'] == floating['layers']


def test_floating_scene_of_clipboard_text_and_paste_orientation(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    sheet = first_sheet(runtime)
    elements = runtime.call('drawing.sheet', {'sheet': sheet})['elements']
    breaker = next(e for e in elements if e['code'] == 'element_circuitbreaker')
    text = runtime.call('drawing.copy', {'uids': [breaker['uid']]})['text']
    preview = runtime.call('drawing.floating_scene', {'sheet': sheet, 'text': text, 'orientation': 'horizontal'})
    assert preview['rotatable'] and [0, 0] in preview['elements'][0]['ports']
    result = runtime.call('drawing.paste', {'sheet': sheet, 'text': text, 'x': 4000, 'y': 4000,
                                            'orientation': 'horizontal'})
    assert result['label'] == 'Insert element(s) at None'
    uid = result['value']['uids'][0]
    placed = next(e for e in runtime.call('drawing.scene', {'sheet': sheet})['elements'] if e['id'] == uid)
    assert placed['orientation'] == 'horizontal'
    assert placed['ports'] == _translated(preview['elements'][0]['ports'], 4000, 4000)
    # Several elements cannot be rotated while inserting (legacy ElementGroup.rotate_model)
    several = runtime.call('drawing.copy', {'uids': [e['uid'] for e in elements[:3]]})['text']
    assert not runtime.call('drawing.floating_scene', {'sheet': sheet, 'text': several})['rotatable']
    assert error_of(runtime.call, 'drawing.floating_scene',
                    {'sheet': sheet, 'text': several, 'orientation': 'horizontal'}).code == 'VALIDATION_ERROR'


def test_floating_scene_validates_its_input(runtime):
    sheet = first_sheet(runtime)
    call = runtime.call
    assert error_of(call, 'drawing.floating_scene', {'sheet': sheet}).code == 'INVALID_REQUEST'
    assert error_of(call, 'drawing.floating_scene', {'sheet': sheet, 'code': 'element_x'}).code == 'NOT_FOUND'
    assert error_of(call, 'drawing.floating_scene', {'sheet': sheet, 'text': '{"x": 1}'}).code == 'VALIDATION_ERROR'
    assert error_of(call, 'drawing.floating_scene', {'sheet': sheet, 'code': 'element_load',
                                                     'attachment_port': 9}).code == 'VALIDATION_ERROR'
    fields = call('drawing.floating_scene', {'sheet': sheet, 'code': 'element_busbar',
                                             'fields': {'n_top': 4, 'n_btm': 4}})
    default = call('drawing.floating_scene', {'sheet': sheet, 'code': 'element_busbar'})
    assert fields['port_count'] == 8 and default['port_count'] == 4
    assert fields['values']['n_top'] == 4 and default['values']['n_top'] == 1
    assert {f['code'] for f in default['field_schema'] if f['floating']} >= {'n_top', 'n_btm'}
    assert [0, 0] in fields['elements'][0]['ports']
    result = call('drawing.insert', {'sheet': sheet, 'code': 'element_busbar', 'x': 4000, 'y': 4000, 'attachment_port': 5,
                                     'fields': {'n_top': 4, 'n_btm': 4}})
    floating = call('drawing.floating_scene', {'sheet': sheet, 'code': 'element_busbar', 'attachment_port': 5,
                                               'fields': {'n_top': 4, 'n_btm': 4}})['elements'][0]
    placed = next(e for e in call('drawing.scene', {'sheet': sheet})['elements'] if e['id'] == result['value']['uids'][0])
    assert placed['ports'] == _translated(floating['ports'], 4000, 4000)


def test_field_edits_update_ports_without_a_scene(runtime, tmp_path):
    # Ports follow the fields at once: sheet data, undo, redo and save must not
    # wait for a scene render (intermittent e2e failure of the busbar width step)
    sheet = first_sheet(runtime)
    call = runtime.call
    uid = call('drawing.insert', {'sheet': sheet, 'code': 'element_busbar', 'x': 4000, 'y': 4000,
                                  'fields': {'n_top': 4}})['value']['uids'][0]

    def spacing():
        element = next(e for e in call('drawing.sheet', {'sheet': sheet})['elements'] if e['uid'] == uid)
        return element['ports'][1][0] - element['ports'][0][0]

    assert spacing() == 12 * 8
    call('drawing.set_fields', {'uids': [uid], 'values': {'width': 16}})
    assert spacing() == 16 * 8
    call('history.undo')
    assert spacing() == 12 * 8
    call('history.redo')
    assert spacing() == 16 * 8
    path = str(tmp_path / 'ports.gepro')
    call('project.save_as', {'path': path})
    project = ProjectModel()
    persistence.load_project(project, path)
    stored_ports = [e for e in project.drawing_models[0].elements if e.code == 'element_busbar'][-1].ports
    assert stored_ports[1][0] - stored_ports[0][0] == 16


def test_palette_icons_are_svg_files(runtime):
    icons = runtime.call('catalog.icons')
    types = runtime.call('catalog.element_types', {'advanced': True})['types']
    assert {t['icon'] for t in types if t['icon']} <= set(icons)
    assert all(text.lstrip().startswith(('<?xml', '<svg')) for text in icons.values())


def test_open_names_devices_with_a_curve_that_differs_from_the_library(runtime, tmp_path):
    """The message on opening. The stored curve and the project stay as they are"""
    def breaker():
        return next(e for e in runtime.get_session().project.all_elements() if e.code == 'element_circuitbreaker')

    path = str(tmp_path / 'legrand.gepro')
    runtime.call('project.new')
    sheet = runtime.call('project.state')['sheets'][0]['uid']
    result = runtime.call('drawing.insert', {'sheet': sheet, 'code': 'element_circuitbreaker', 'x': 800, 'y': 400})
    uid = result['value']['uids'][0]
    runtime.call('library.apply', {'uid': uid, 'category': 'MCCB - Legrand DPX3', 'item': '630A, MP-Sg, DPX3 1600'})
    runtime.call('project.save_as', {'path': path})
    assert runtime.call('project.open', {'path': path})['warning'] is None

    # A project from before the correction of the instantaneous trip
    curve = breaker().fields['pcurve_l']['value']
    old = '(4000 if f.In<=250 else (5000 if f.In<=630 else 20000))'
    curve['data'] = json.loads(json.dumps(curve['data']).replace('(15000)', old))
    before = json.dumps(curve['data'])
    runtime.call('project.save')
    opened = runtime.call('project.open', {'path': path})
    assert opened['warning'].startswith('The trip curve stored for %s differs' % breaker().fields['ref']['value'])
    assert opened['dirty'] is False
    assert json.dumps(breaker().fields['pcurve_l']['value']['data']) == before
