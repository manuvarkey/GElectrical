"""Schematic editor replay (M7 selection criteria 1 and 2, M10 acceptance).

``tests/schematic/poc_scenario.json`` holds the commands that both PoC
candidates recorded for the same scripted pointer and keyboard actions on
sheet 1 of ``sample.gepro`` (``tools/schematic_poc_bench.mjs``), plus the
geometry the PoC's stub backend displayed afterwards.
``tests/schematic/m10_scenario.json`` holds the commands the M10 editor sent
for the scripted edit sequence of ``modern/e2e/editing.spec.ts`` (insert with
R and C, wires with a T-connection, drag and keyboard moves, copy and paste,
rotate, delete, group); the Playwright test checks that the shell still sends
exactly these commands.

* The commands are replayed through the real services (one command each).
* The same actions are applied to a legacy ``ProjectModel`` with the engine
  calls the GTK drawing view makes (insert, wire, drag = delete and re-insert,
  delete); rotating a placed element and keyboard moves have no GTK
  equivalent and use the same engine operations as the services.
* Connectivity (sets of element/port members per node) must be equal, and
  the service geometry must equal what the PoC displayed.
"""

import json
import os

import pytest

from gelectrical import persistence, undo
from gelectrical.model.networkmodel import NetworkModel
from gelectrical.model.project import ProjectModel

from conftest import ROOT, SAMPLE

SCENARIO = os.path.join(ROOT, 'tests', 'schematic', 'poc_scenario.json')
M10_SCENARIO = os.path.join(ROOT, 'tests', 'schematic', 'm10_scenario.json')
CREATING = ('drawing.insert', 'drawing.add_wire', 'drawing.paste', 'drawing.assemble')


def _scenario(path=SCENARIO):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


# -- services -----------------------------------------------------------------------

def _replay_services(runtime, commands):
    runtime.call('project.open', {'path': SAMPLE})
    sheets = runtime.call('project.state')['sheets']
    sheet_ids = {'s%d' % i: s['uid'] for i, s in enumerate(sheets)}
    ids = {}
    for i, sheet in enumerate(sheets):
        for k, element in enumerate(runtime.call('drawing.sheet', {'sheet': sheet['uid']})['elements']):
            ids['s%de%d' % (i, k)] = element['uid']
    created = 0
    for command in commands:
        params = dict(command['params'])
        if 'sheet' in params:
            params['sheet'] = sheet_ids[params['sheet']]
        if 'uids' in params:
            params['uids'] = [ids[v] for v in params['uids']]
        if 'uid' in params:
            params['uid'] = ids[params['uid']]
        result = runtime.call(command['method'], params)
        assert result['label'], command   # every scripted command changes the document
        if command['method'] in CREATING:
            value = result['value']
            for uid in value['uids'] if 'uids' in value else [value['uid']]:
                created += 1
                ids['new%d' % created] = uid
    return ids


def _service_connectivity(runtime, ids):
    back = {uid: key for key, uid in ids.items()}
    nodes = runtime.call('drawing.connectivity')['nodes']
    return {frozenset((back[uid], str(port)) for uid, port in node['members']) for node in nodes}


# -- legacy engine --------------------------------------------------------------------

class Legacy:
    """Legacy drawing model driven like gelectrical/gtk/view/drawing.py,
    with fixture identifiers tracked through list positions"""

    def __init__(self):
        self.project = ProjectModel(stack=undo.Stack())
        persistence.load_project(self.project, SAMPLE)
        self.ids = [['s%de%d' % (p, k) for k in range(len(d.elements))]
                    for p, d in enumerate(self.project.drawing_models)]
        self.created = 0

    def locate(self, key):
        for page, ids in enumerate(self.ids):
            if key in ids:
                return page, ids.index(key)
        raise KeyError(key)

    def element(self, key):
        page, index = self.locate(key)
        return self.project.drawing_models[page].elements[index]

    def insert(self, sheet, code, x, y, orientation='vertical', attachment_port=0):
        page = int(sheet[1:])
        dm = self.project.drawing_models[page]
        dm.set_floating_model_from_code(code)
        if orientation == 'horizontal':  # R while inserting
            dm.rotate_floating_model()
        for _ in range(attachment_port):  # C while inserting
            dm.modify_fm_attachment_port()
        # draw_floating_model snaps the pointer to the grid; the click takes a nearby port
        dm.floating_model.set_coordinates(*dm.get_grid_point(x, y))
        dm.make_floating_model_permenant(dm.get_port_around_coordinate(x, y, ignore_display_elements=True))
        dm.reset_floating_model()
        self.created += 1
        self.ids[page].append('new%d' % self.created)

    def add_wire(self, sheet, points):
        page = int(sheet[1:])
        dm = self.project.drawing_models[page]
        for x, y in points[:-1]:
            port = dm.get_port_around_coordinate(x, y, ignore_display_elements=True)
            if port:
                dm.add_wire_point(*port, grid_constraint=False)
            else:
                dm.add_wire_point(x, y)
        port = dm.get_port_around_coordinate(*points[-1], ignore_display_elements=True)
        if port:
            dm.make_wire_permenant(*port, grid_constraint=False)
        else:
            dm.make_wire_permenant(*points[-1])
        self.created += 1
        self.ids[page].append('new%d' % self.created)

    def paste(self, sheet, text, x, y, orientation='vertical', attachment_port=0):
        # DrawingView.paste: the clipboard elements become the floating model
        page = int(sheet[1:])
        dm = self.project.drawing_models[page]
        elements, assembly_dict = dm.elements_from_clipboard(text)
        dm.add_floating_model(elements, assembly_dict)
        if orientation == 'horizontal':
            dm.rotate_floating_model()
        for _ in range(attachment_port):
            dm.modify_fm_attachment_port()
        dm.floating_model.set_coordinates(*dm.get_grid_point(x, y))
        dm.make_floating_model_permenant(dm.get_port_around_coordinate(x, y, ignore_display_elements=True))
        dm.reset_floating_model()
        for _ in elements:
            self.created += 1
            self.ids[page].append('new%d' % self.created)

    def assemble(self, uids):
        # Select, then MainWindow.on_draw_addassembly (a new assembly is appended)
        page = self.locate(uids[0])[0]
        dm = self.project.drawing_models[page]
        dm.deselect_all()
        for key in uids:
            self.element(key).set_selection(True)
        dm.add_assembly_from_selection()
        dm.deselect_all()
        self.created += 1
        self.ids[page].append('new%d' % self.created)

    def move(self, uids, dx, dy):
        # GTK drag: copy into the floating model, delete, re-insert at the end
        for key in uids:
            page, index = self.locate(key)
            dm = self.project.drawing_models[page]
            element = dm.elements[index]
            # The floating model is positioned by its attachment port (first port)
            x0, y0 = element.get_ports_global()[0]
            copy = dm.get_element_copy(element)
            dm.add_floating_model([copy])
            dm.floating_model.set_coordinates(x0 + dx, y0 + dy)
            dm.delete_rows([index])
            del self.ids[page][index]
            dm.make_floating_model_permenant()
            dm.reset_floating_model()
            self.ids[page].append(key)

    def rotate(self, uid):
        # No GTK equivalent for placed elements: same engine operations as drawing.rotate
        element = self.element(uid)
        ports = element.get_ports_global()
        element.orientation = 'vertical' if element.orientation == 'horizontal' else 'horizontal'
        new_ports = element.get_ports_global()
        element.move(ports[0][0] - new_ports[0][0], ports[0][1] - new_ports[0][1])
        element.extents_stale = True

    def delete(self, uids):
        for key in uids:
            page, index = self.locate(key)
            self.project.drawing_models[page].delete_rows([index])
            del self.ids[page][index]

    def apply(self, command):
        method, params = command['method'], command['params']
        if method == 'drawing.insert':
            self.insert(params['sheet'], params['code'], params['x'], params['y'],
                        params.get('orientation', 'vertical'), params.get('attachment_port', 0))
        elif method == 'drawing.add_wire':
            self.add_wire(params['sheet'], params['points'])
        elif method == 'drawing.move':
            self.move(params['uids'], params['dx'], params['dy'])
        elif method == 'drawing.rotate':
            self.rotate(params['uid'])
        elif method == 'drawing.delete':
            self.delete(params['uids'])
        elif method == 'drawing.paste':
            self.paste(params['sheet'], params['text'], params['x'], params['y'],
                       params.get('orientation', 'vertical'), params.get('attachment_port', 0))
        elif method == 'drawing.assemble':
            self.assemble(params['uids'])
        else:
            raise AssertionError('Scenario command not covered: ' + method)

    def connectivity(self):
        model = NetworkModel(self.project)
        model.setup_base_elements()
        model.setup_global_nodes()
        members = {}
        for p0, gnode in model.node_mapping.items():
            code, _sep, port = p0.rpartition(':')
            page, index = (int(v) for v in code.strip('()').split(','))
            members.setdefault(gnode, set()).add((self.ids[page][index], port))
        return {frozenset(m) for m in members.values()}


# -- tests ---------------------------------------------------------------------------

def test_scenario_file_covers_each_edit_kind():
    methods = {c['method'] for c in _scenario()['commands']}
    assert {'drawing.insert', 'drawing.add_wire', 'drawing.move', 'drawing.rotate', 'drawing.delete'} <= methods


def test_replayed_commands_give_legacy_connectivity(runtime):
    scenario = _scenario()
    ids = _replay_services(runtime, scenario['commands'])
    legacy = Legacy()
    for command in scenario['commands']:
        legacy.apply(command)
    service_nodes = _service_connectivity(runtime, ids)
    legacy_nodes = legacy.connectivity()
    assert service_nodes == legacy_nodes
    # The scenario changes connectivity: new elements joined, a load deleted
    members = {m for node in service_nodes for m in node}
    assert any(key.startswith('new') for key, _port in members)
    assert not any(key == 's0e12' for key, _port in members)


def test_poc_displayed_the_backend_geometry(runtime):
    scenario = _scenario()
    ids = _replay_services(runtime, scenario['commands'])
    sheet = runtime.call('project.state')['sheets'][0]['uid']
    elements = {e['uid']: e for e in runtime.call('drawing.sheet', {'sheet': sheet})['elements']}
    assert scenario['expected'], 'scenario without expected geometry'
    for key, want in scenario['expected'].items():
        got = elements[ids[key]]
        assert got['code'] == want['code'], key
        assert [got['x'], got['y'], got['orientation']] == [want['x'], want['y'], want['orientation']], key
        assert [list(p) for p in got['ports']] == want['ports'], key
        if 'points' in want:
            assert [list(p) for p in got['points']] == want['points'], key



def test_m10_scenario_covers_each_edit_kind():
    methods = [c['method'] for c in _scenario(M10_SCENARIO)['commands']]
    assert set(methods) >= set(CREATING) | {'drawing.move', 'drawing.rotate', 'drawing.delete'}


def test_m10_editor_commands_give_legacy_connectivity(runtime):
    """M10 acceptance: connectivity after the editor's scripted edit sequence
    equals the legacy engine driven like the GTK view"""
    scenario = _scenario(M10_SCENARIO)
    ids = _replay_services(runtime, scenario['commands'])
    legacy = Legacy()
    for command in scenario['commands']:
        legacy.apply(command)
    service_nodes = _service_connectivity(runtime, ids)
    assert service_nodes == legacy.connectivity()
    assert len(service_nodes) == scenario['node_count']
    members = {m for node in service_nodes for m in node}
    # New elements are connected; the wire ending on the cable port makes a T-connection
    assert any(key.startswith('new') for key, _port in members)
    tee = [node for node in service_nodes if len({key for key, _port in node}) >= 3
           and all(key.startswith('new') for key, _port in node)]
    assert tee, 'a node joining three new elements (T-connection)'
    assert not any(key == 's0e12' for key, _port in members)
