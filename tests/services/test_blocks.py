# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Reusable blocks (ADR 0085) and what a paste keeps"""

import json
import os
import sys

import pytest

from gelectrical.core import constants, paths
from gelectrical.persistence import blocks
from modern.backend.protocol import ServiceError

from conftest import ROOT, SAMPLE, first_sheet, wait_job

sys.path.insert(0, os.path.join(ROOT, 'tools'))
import build_blocks  # noqa: E402

BUNDLED_IDS = [entry[0] for entry in build_blocks.library()]


@pytest.fixture(autouse=True)
def user_library(runtime, tmp_path, monkeypatch):
    # After the start of the backend, which sets the folder
    monkeypatch.setattr(paths, 'USER_LIBRARY_DIR', str(tmp_path))
    return tmp_path / 'blocks'


def _elements(runtime):
    return runtime.call('drawing.sheet', {'sheet': first_sheet(runtime)})['elements']


def _paste(runtime, text, x=400, y=80):
    return runtime.call('drawing.paste', {'sheet': first_sheet(runtime), 'text': text, 'x': x, 'y': y})['value']['uids']


def _insert(runtime, code, x, y, port=0, **fields):
    return runtime.call('drawing.insert', {'sheet': first_sheet(runtime), 'code': code, 'x': x, 'y': y,
                                           'attachment_port': port, 'orientation': 'vertical',
                                           'fields': fields or None})['value']['uids'][0]


def _board(runtime):
    """An assembly of a transformer, a breaker and a busbar, with a wire
    between the last two; one more wire leaves the assembly. Returns the
    frame."""
    runtime.call('project.new')
    sheet = first_sheet(runtime)
    trafo = _insert(runtime, 'element_transformer', 400, 80)
    breaker = _insert(runtime, 'element_circuitbreaker', *runtime.call('drawing.element', {'uid': trafo})['ports'][1])
    x, y = runtime.call('drawing.element', {'uid': breaker})['ports'][1]
    busbar = _insert(runtime, 'element_busbar', x, y + 32)
    runtime.call('drawing.add_wire', {'sheet': sheet, 'points': [[x, y], [x, y + 32]]})
    way = runtime.call('drawing.element', {'uid': busbar})['ports'][-1]
    runtime.call('drawing.add_wire', {'sheet': sheet, 'points': [way, [way[0], way[1] + 160]]})
    runtime.call('drawing.assemble', {'uids': [trafo, breaker, busbar]})
    return next(e['uid'] for e in _elements(runtime) if e['code'] == 'element_assembly')


def _listed(runtime, source):
    return [item for item in runtime.call('blocks.list')['blocks'] if item['source'] == source]


def _frames(runtime):
    """Codes of the elements in each assembly of the sheet, as stored"""
    model = next(iter(runtime.sessions.values())).project.drawing_models[0]
    return [sorted(model.elements[index].code for _page, index in element.get_children())
            for element in model.elements if element.code == 'element_assembly']


# Paste -------------------------------------------------------------------

def test_a_pasted_assembly_keeps_its_elements_when_saved(runtime, tmp_path):
    outer = _board(runtime)
    frames = _frames(runtime)
    uids = [e['uid'] for e in _elements(runtime)]
    assert outer in uids and len(frames) == 1 and all(frames)
    text = runtime.call('drawing.copy', {'uids': uids})['text']
    runtime.call('project.new')
    _paste(runtime, text)
    # Stored at once, before any other change
    assert sorted(_frames(runtime)) == sorted(frames)
    path = str(tmp_path / 'pasted.gepro')
    runtime.call('project.save_as', {'path': path})
    runtime.call('project.open', {'path': path})
    assert sorted(_frames(runtime)) == sorted(frames)
    runtime.call('drawing.move', {'uids': [_elements(runtime)[0]['uid']], 'dx': 0, 'dy': 0})
    assert sorted(_frames(runtime)) == sorted(frames)


def test_a_missing_load_profile_becomes_the_default(runtime):
    runtime.call('project.new')
    load = _insert(runtime, 'element_load', 400, 400)
    payload = json.loads(runtime.call('drawing.copy', {'uids': [load]})['text'])
    profiles = runtime.call('loadprofiles.get')
    default = payload['elements'][0]['fields']['load_profile']['value']
    payload['elements'][0]['fields']['load_profile']['value'] = 'not_in_this_project'
    uid, = _paste(runtime, json.dumps(payload), 800, 400)
    assert runtime.call('drawing.element', {'uid': uid})['fields']['load_profile'] == default
    assert runtime.call('loadprofiles.get') == profiles


def test_a_new_element_has_a_profile_of_the_project(runtime):
    runtime.call('project.new')
    default, = runtime.call('loadprofiles.get').values()
    runtime.call('loadprofiles.set', {'profiles': {'mine': default}})
    uids = [_insert(runtime, code, x, 400) for code, x in (('element_load', 400), ('element_staticgenerator', 800))]
    assert [runtime.call('drawing.element', {'uid': uid})['fields']['load_profile'] for uid in uids] == ['mine', 'mine']


# The user's library ------------------------------------------------------

def test_save_place_and_delete(runtime, user_library):
    outer = _board(runtime)
    frames = _frames(runtime)
    undo = runtime.call('history.state')['undo_count']
    # The frame alone brings its elements and the wire between them
    block_id = runtime.call('blocks.save', {'uids': [outer], 'name': 'Board', 'category': 'Mine',
                                            'description': 'Text'})['id']
    assert runtime.call('history.state')['undo_count'] == undo
    # The blocks of the user come first
    listed = runtime.call('blocks.list')['blocks']
    assert listed[0] == {'source': 'user', 'name': 'Board', 'category': 'Mine', 'error': None, 'variants': [
        {'id': block_id, 'name': 'Board', 'description': 'Text', 'options': {}}]}
    assert {b['source'] for b in listed[1:]} == {'bundled'}
    # The user finds the file by its name
    assert block_id.startswith('board-') and os.listdir(user_library) == [block_id + '.json']
    text = runtime.call('blocks.get', {'source': 'user', 'id': block_id})['text']
    models = json.loads(text)['elements']
    # Held at the free end on top; nothing of the source project is kept
    assert models[0]['code'] == 'element_transformer'
    assert all(m['fields']['ref']['value'].endswith('?') for m in models if 'ref' in m['fields'])
    assert models[0]['fields']['body_network']['value'] == ''
    runtime.call('project.new')
    uids = _paste(runtime, text, 480, 160)
    assert runtime.call('drawing.element', {'uid': uids[0]})['ports'][0] == [480, 160]
    assert sorted(_frames(runtime)) == sorted(frames)
    assert runtime.call('history.state')['undo_count'] == 1
    # Placed elements do not depend on the block
    runtime.call('blocks.delete', {'id': block_id})
    assert not _listed(runtime, 'user')
    assert len(_elements(runtime)) == 5 and os.listdir(user_library) == []
    with pytest.raises(ServiceError):
        runtime.call('blocks.delete', {'id': block_id})


def test_two_copies_get_different_references(runtime):
    outer = _board(runtime)
    block_id = runtime.call('blocks.save', {'uids': [outer], 'name': 'Board', 'category': 'Mine'})['id']
    text = runtime.call('blocks.get', {'source': 'user', 'id': block_id})['text']
    runtime.call('project.new')
    _paste(runtime, text)
    _paste(runtime, text, 800, 80)
    runtime.call('drawing.renumber', {'mode': 'New elements only'})
    model = next(iter(runtime.sessions.values())).project.drawing_models[0]
    refs = [e.fields['ref']['value'] for e in model.elements if 'ref' in e.fields]
    assert len(refs) == len(set(refs)) and not any('?' in ref for ref in refs)


def test_save_refuses_what_cannot_be_a_block(runtime):
    runtime.call('project.new')
    uid = _insert(runtime, 'element_circuitbreaker', 400, 80)
    save = {'uids': [uid], 'name': 'A', 'category': 'B'}
    for wrong in ({'name': ' '}, {'category': ''}, {'name': 'x'*200}, {'uids': []}, {'uids': ['none']}):
        with pytest.raises(ServiceError):
            runtime.call('blocks.save', {**save, **wrong})
    runtime.call('blocks.save', save)
    with pytest.raises(ServiceError, match='already a block'):
        runtime.call('blocks.save', {**save, 'name': 'a '})
    reference = _insert(runtime, 'element_reference', 400, 400)
    with pytest.raises(ServiceError, match='Cross references'):
        runtime.call('blocks.save', {**save, 'uids': [uid, reference], 'name': 'C'})


@pytest.mark.parametrize('block_id', ['../secret', '..', 'a/b', 'a\\b', '', '/etc/passwd', 'spn-4\n'])
def test_an_id_cannot_leave_the_library_folder(runtime, user_library, block_id):
    user_library.mkdir()
    (user_library.parent / 'secret.json').write_text('{}')
    for method, params in (('blocks.get', {'source': 'user'}), ('blocks.delete', {})):
        with pytest.raises(ServiceError):
            runtime.call(method, {**params, 'id': block_id})
    assert (user_library.parent / 'secret.json').exists()


def test_bundled_blocks_cannot_be_deleted(runtime):
    with pytest.raises(ServiceError):
        runtime.call('blocks.delete', {'id': BUNDLED_IDS[0]})
    assert runtime.call('blocks.get', {'source': 'bundled', 'id': BUNDLED_IDS[0]})


def test_a_damaged_file_is_listed_with_its_error(runtime, user_library):
    user_library.mkdir()
    good = json.load(open(os.path.join(blocks.folder('bundled'), 'spn-4.json'), encoding='utf-8'))
    files = {'text': 'not json', 'list': '[]', 'newer': json.dumps({**good, 'version': 2}),
             'program': json.dumps({**good, 'file_version': 'GELECTRICAL_FILE_REFERENCE_VER_99'}),
             'empty': json.dumps({**good, 'content': {}})}
    for name, text in files.items():
        (user_library / (name + '.json')).write_text(text, encoding='utf-8')
    unknown = {**good, 'content': {**good['content'], 'elements': [{**good['content']['elements'][0], 'code': 'x'}]}}
    (user_library / 'unknown.json').write_text(json.dumps(unknown), encoding='utf-8')
    listed = {item['variants'][0]['id']: item['error'] for item in _listed(runtime, 'user')}
    assert set(listed) == set(files) | {'unknown'}
    assert all(listed[name] for name in files)
    for name in listed:
        with pytest.raises(ServiceError):
            runtime.call('blocks.get', {'source': 'user', 'id': name})
        runtime.call('blocks.delete', {'id': name})


def test_the_elements_of_the_sample_make_a_block(runtime):
    """Every element type of a real project goes through save and place"""
    runtime.call('project.open', {'path': SAMPLE})
    sheet = _elements(runtime)
    uids = [e['uid'] for e in sheet if e['code'] not in constants.REFERENCE_CODES
            and e['code'] not in constants.DISPLAY_ELEMENT_CODES]
    block_id = runtime.call('blocks.save', {'uids': uids, 'name': 'All', 'category': 'All'})['id']
    text = runtime.call('blocks.get', {'source': 'user', 'id': block_id})['text']
    runtime.call('project.new')
    _paste(runtime, text)
    assert sorted(e['code'] for e in _elements(runtime)) == sorted(e['code'] for e in sheet if e['uid'] in uids)


def test_variants_of_the_user_follow_the_file_pattern(runtime, user_library):
    """Variants come from entries that the user adds to the files. A file
    with wrong entries is listed on its own with the reason"""
    user_library.mkdir()
    with open(os.path.join(blocks.folder('bundled'), 'spn-4.json'), encoding='utf-8') as fileobj:
        good = json.load(fileobj)

    def write(name, **values):
        data = {**{k: v for k, v in good.items() if k not in ('family', 'options')}, 'name': name, **values}
        # With the byte order mark of some editors
        (user_library / (name + '.json')).write_text(json.dumps(data), encoding='utf-8-sig')

    write('a12', family='DB', options={'Ways': 12, 'Type': 'x'})
    write('a4', family='DB', options={'Type': 'x', 'Ways': '4'})
    write('names', family='DB', options={'Way': '6'})
    write('other', category='Other', family='DB', options={'Ways': '4'})
    write('single')
    write('twin', family='DB', options={'Ways': '12', 'Type': 'x'})
    write('empty', family='DB', options={})
    write('nested', family='DB', options={'Ways': ['4'], 'Type': 'x'})
    write('nofamily', options={'Ways': '4'})
    listed = _listed(runtime, 'user')
    fine = [(item['name'], [variant['id'] for variant in item['variants']]) for item in listed if not item['error']]
    assert sorted(fine) == [('DB', ['a4', 'a12']), ('DB', ['names']), ('DB', ['other']), ('single', ['single'])]
    assert sorted(item['name'] for item in listed if item['error']) == ['empty', 'nested', 'nofamily', 'twin']


# The bundled library -----------------------------------------------------

def _drawn(path):
    """A block file without the size of its assembly frame, which follows the
    width of the labels: it differs by a few points with the fonts of the computer"""
    with open(path, encoding='utf-8') as fileobj:
        data = json.load(fileobj)
    for model in data['content']['elements']:
        if model['code'] == 'element_assembly':
            del model['element_rect_width'], model['element_rect_height']
    return data


def test_bundled_files_are_those_of_the_script(tmp_path):
    """The files are up to date: ``pixi run build-blocks`` changes nothing"""
    assert build_blocks.build(str(tmp_path / 'new')) == len(BUNDLED_IDS)
    folder = blocks.folder('bundled')
    assert sorted(os.listdir(folder)) == sorted(i + '.json' for i in BUNDLED_IDS)
    for name in os.listdir(folder):
        assert _drawn(os.path.join(folder, name)) == _drawn(tmp_path / 'new' / name), name


def test_bundled_list(runtime):
    listed = _listed(runtime, 'bundled')
    assert sorted(variant['id'] for item in listed for variant in item['variants']) == sorted(BUNDLED_IDS)
    assert [item['name'] for item in listed if item['category'] == 'Distribution boards'] == [
        '1 phase DB', '3 phase DB, normal', '3 phase DB, phase segregated']
    assert len(listed) == 10 and not any(item['error'] for item in listed)


@pytest.mark.parametrize('block_id', BUNDLED_IDS)
def test_labels_of_bundled_blocks_are_free(runtime, block_id):
    """No device, with its label, reaches into another one or is crossed by a
    wire. Numbered as the last of a large project, as that is the widest."""
    runtime.call('project.new')
    _paste(runtime, runtime.call('blocks.get', {'source': 'bundled', 'id': block_id})['text'])
    model = next(iter(runtime.sessions.values())).project.drawing_models[0]
    boxes, lines = [], []
    for element in model.elements:
        if element.code == 'element_wire':
            lines += [(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
                      for (x1, y1), (x2, y2) in zip(element.points, element.points[1:])]
        elif element.code not in ('element_assembly', 'element_busbar'):
            if 'ref' in element.fields:
                element.set_text_field_value('ref', 'A10-Q100')
            x, y, width, height = element.get_dimensions()
            # Devices in a row touch at their ports, and a wire ends there
            boxes.append((x, y + 2, x + width, y + height - 2))

    def overlap(a, b):
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

    for index, box in enumerate(boxes):
        assert not [other for other in boxes[index + 1:] + lines if overlap(box, other)], box


def _supply(runtime, block_id, uids):
    """Feeds the block and loads its free ends; returns the loads"""
    elements = {uid: runtime.call('drawing.element', {'uid': uid}) for uid in uids}
    codes = {uid: element['code'] for uid, element in elements.items()}
    if block_id.startswith('coupler'):
        feeds = [elements[uids[0]]['ports'][0]]
    elif block_id.startswith('changeover'):
        feeds = [elements[uid]['ports'][0] for uid in uids if codes[uid] == 'element_circuitbreaker']
    else:
        feeds = [] if block_id.startswith('generator') else [elements[uids[0]]['ports'][0]]
    for x, y in feeds:
        # At LV about 7 kA, which every device of the library can break
        _insert(runtime, 'element_grid', x, y, **({'vn_kv': 11} if block_id.startswith('transformer') else
                                                  {'vn_kv': 0.415, 's_sc_max_mva': 5, 's_sc_min_mva': 2}))
    ports = [tuple(p) for e in elements.values() if e['code'] != 'element_assembly' for p in e['ports']]
    free = [p for p in ports if ports.count(p) == 1 and list(p) not in feeds]
    if block_id.startswith(('spn', 'tpn')):
        free = [p for p in free if p[1] > 80]
    loads = []
    if block_id.startswith('generator'):
        # The engine needs a grid; it takes the last way of the busbar
        x, y = free.pop()
        _insert(runtime, 'element_grid', x, y + 32, port=0, vn_kv=0.415, s_sc_max_mva=5, s_sc_min_mva=2)
        runtime.call('drawing.add_wire', {'sheet': first_sheet(runtime), 'points': [[x, y], [x, y + 32]]})
    for x, y in free:
        owner = next(e for e in elements.values() if [x, y] in e['ports'])
        if owner['code'] == 'element_busbar' and y <= min(p[1] for p in owner['ports']):
            continue  # a second supply side
        single = owner['fields'].get('poles') == 'SP'
        # The single phase loads take the phase of their way (ADR 0086)
        loads.append(_insert(runtime, 'element_single_phase_load' if single else 'element_load', x, y))
    if block_id.startswith('spn'):
        # The board takes the phase of its feeder; here its incomer is the start of the circuit
        runtime.call('drawing.set_fields', {'uids': [uids[0]], 'values': {'circuit_phases': 'B'}})
    return loads


def _representatives():
    """First and last block of each family (all of them: BLOCKS=all)"""
    families = {}
    for block_id in BUNDLED_IDS:
        families.setdefault(block_id.rstrip('0123456789').rstrip('-'), []).append(block_id)
    return BUNDLED_IDS if os.environ.get('BLOCKS') == 'all' else sorted({i for f in families.values() for i in (f[0], f[-1])})


@pytest.mark.parametrize('block_id', _representatives())
def test_bundled_block_is_ready_for_analysis(runtime, block_id):
    """Placed in a new project, supplied and loaded, a block is one
    connected network: the load flow and the fault runs complete, every way
    is supplied and each device breaks the fault current behind it"""
    runtime.call('project.new')
    uids = _paste(runtime, runtime.call('blocks.get', {'source': 'bundled', 'id': block_id})['text'])
    loads = _supply(runtime, block_id, uids)
    if not block_id.startswith(('motor', 'capacitor')):
        assert loads
    if 'spn' in block_id or 'tpn' in block_id:
        assert len(_frames(runtime)) == 1 and len(_frames(runtime)[0]) > 4
    runtime.call('drawing.renumber', {'mode': 'New elements only'})
    settings = {'powerflow': True, 'sc_sym': True, 'sc_gf': True}
    done = wait_job(runtime, runtime.call('analysis.start', {'settings': settings})['job'])
    assert done['status'] == 'finished', done
    results = runtime.call('analysis.results')
    nodes = {tuple(member): {r['code']: r['value'] for r in node['results']}
             for node in results['nodes'] for member in node['members']}
    phases = set()
    for uid in loads:
        node = nodes[uid, '0']
        phase = node.get('circuit_phases', 'ABC')
        phases.add(phase)
        assert node['ikss_ka_1ph_max' if phase != 'ABC' else 'ikss_ka_3ph_max'] > 0.1, uid
        voltage = next(node[code] for code in ('vm_pu', 'vm_a_pu', 'vm_b_pu', 'vm_c_pu') if code in node)
        assert float(voltage.split('<')[0]) > 0.9, uid
    if block_id.startswith(('spn', 'tpn')):
        assert phases == ({'B'} if block_id.startswith('spn') else {'A', 'B', 'C'})
    for uid in uids:
        fields = runtime.call('drawing.element', {'uid': uid})['fields']
        if fields.get('subtype') in ('MCB', 'MCCB', 'ACB', 'RCCB'):
            fault = max(nodes[uid, port].get(code, 0) for port in '01' if (uid, port) in nodes
                        for code in ('ikss_ka_3ph_max', 'ikss_ka_1ph_max'))
            assert fields['Isc'] > fault, uid
