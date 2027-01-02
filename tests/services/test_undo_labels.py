"""Each user action is one service command with one undo entry and its label
(backend.md section 5, undo table).

Every case runs the command on a runtime session and checks:

* one history entry with the label that is written in the case;
* the stored document is the one that plain engine calls give on a project
  loaded from the same file (identity keys stripped), so the command changes
  nothing else;
* undo restores the initial document, redo the edited one.
"""

import copy

import pytest

from gelectrical import persistence
from gelectrical.core import constants
from gelectrical.core.database import load_database, validate_database_item
from gelectrical.core.fields import get_fields_from_params, update_params_from_fields
from gelectrical.model.project import ProjectModel
from modern.backend.registry import load_services

from conftest import MULTISHEET, strip_uids


class Engine:
    """A project that is changed with plain engine calls"""

    def __init__(self, filename):
        self.project = ProjectModel()
        persistence.load_project(self.project, filename)

    def stored(self):
        settings, pages = self.project.get_model()
        return strip_uids({'settings': settings, 'pages': dict(pages)})

    def dm(self, page=0):
        return self.project.drawing_models[page]


def service_stored(runtime):
    def read():
        from modern.backend.document import storage_model
        settings, pages = storage_model(runtime.get_session().project)
        return strip_uids({'settings': settings, 'pages': dict(pages)})
    return runtime.run_on_owner(read).result()


def uid_at(runtime, page, index):
    def read():
        return runtime.get_session().project.drawing_models[page].elements[index].uid
    return runtime.run_on_owner(read).result()


def sheet_uid(runtime, page):
    return runtime.call('project.state')['sheets'][page]['uid']


def index_of(project, codes, page=0, nth=0):
    found = [i for i, e in enumerate(project.drawing_models[page].elements) if e.code in codes]
    return found[nth]


# -- the same action by engine calls and by a service command --

def engine_set_field(engine):
    element = engine.dm()[index_of(engine.project, ('element_circuitbreaker',))]
    element.set_text_field_value('ref', 'UNDO-TEST')


def service_set_field(rt, engine):
    uid = uid_at(rt, 0, index_of(engine.project, ('element_circuitbreaker',)))
    return rt.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'UNDO-TEST'}})


def engine_set_field_multiple(engine):
    for n in (0, 1):
        engine.dm()[index_of(engine.project, ('element_circuitbreaker',), nth=n)].set_text_field_value('ref', 'Q-TEST')


def service_set_field_multiple(rt, engine):
    uids = [uid_at(rt, 0, index_of(engine.project, ('element_circuitbreaker',), nth=n)) for n in (0, 1)]
    return rt.call('drawing.set_fields', {'uids': uids, 'values': {'ref': 'Q-TEST'}})


def _engine_insert(engine, code, x, y):
    dm = engine.dm()
    dm.set_floating_model_from_code(code)
    port = dm.get_port_around_coordinate(x, y, ignore_display_elements=True)
    if port is None:
        dm.floating_model.set_coordinates(*dm.get_grid_point(x, y))
    dm.make_floating_model_permenant(port)
    dm.reset_floating_model()


def engine_insert(engine):
    _engine_insert(engine, 'element_load', 5003, 5011)


def service_insert(rt, engine):
    return rt.call('drawing.insert', {'sheet': sheet_uid(rt, 0), 'code': 'element_load', 'x': 5003, 'y': 5011})


def _busbar_port(engine):
    return engine.dm()[index_of(engine.project, ('element_busbar',))].get_ports_global()[0]


def engine_insert_at_port(engine):
    x, y = _busbar_port(engine)
    _engine_insert(engine, 'element_circuitbreaker', x + 1, y + 1)


def service_insert_at_port(rt, engine):
    x, y = _busbar_port(engine)
    return rt.call('drawing.insert', {'sheet': sheet_uid(rt, 0), 'code': 'element_circuitbreaker',
                                      'x': x + 1, 'y': y + 1})


def engine_delete(engine):
    engine.dm().delete_rows([0, 2])


def service_delete(rt, engine):
    return rt.call('drawing.delete', {'uids': [uid_at(rt, 0, 0), uid_at(rt, 0, 2)]})


WIRE = [[5005, 5010], [5005, 5100], [5200, 5100]]


def engine_wire(engine):
    dm = engine.dm()
    for x, y in WIRE[:-1]:
        dm.add_wire_point(x, y)
    dm.make_wire_permenant(*WIRE[-1])


def service_wire(rt, engine):
    return rt.call('drawing.add_wire', {'sheet': sheet_uid(rt, 0), 'points': WIRE})


def _plain_indices(engine):
    return [i for i, e in enumerate(engine.dm().elements) if e.code == 'element_load'][:2]


def engine_assemble(engine):
    dm = engine.dm()
    engine.project.de_select_all()
    for index in _plain_indices(engine):
        dm.elements[index].set_selection(True)
    dm.add_assembly_from_selection()
    engine.project.de_select_all()


def service_assemble(rt, engine):
    return rt.call('drawing.assemble', {'uids': [uid_at(rt, 0, i) for i in _plain_indices(engine)]})


def engine_ungroup(engine):
    engine.dm().delete_rows([index_of(engine.project, ('element_assembly',))])


def service_ungroup(rt, engine):
    return rt.call('drawing.ungroup', {'uid': uid_at(rt, 0, index_of(engine.project, ('element_assembly',)))})


def _renumber(mode):
    def by_engine(engine):
        if mode == 'Selected elements only':
            for index in (1, 3):
                engine.dm().elements[index].set_selection(True)
        engine.project.renumber_elements(mode)
        engine.project.de_select_all()

    def by_service(rt, engine):
        params = {'mode': mode}
        if mode == 'Selected elements only':
            params['uids'] = [uid_at(rt, 0, 1), uid_at(rt, 0, 3)]
        return rt.call('drawing.renumber', params)
    return by_engine, by_service


def engine_add_sheet(engine):
    engine.project.set_page(1)
    engine.project.append_page(copy_selected_sheet=True)


def service_add_sheet(rt, engine):
    return rt.call('drawing.add_sheet', {'copy_from': sheet_uid(rt, 1)})


def engine_remove_sheet(engine):
    engine.project.remove_page(1)


def service_remove_sheet(rt, engine):
    return rt.call('drawing.remove_sheet', {'sheet': sheet_uid(rt, 1)})


def engine_reorder(engine):
    engine.project.reorder_tab(2, 1)


def service_reorder(rt, engine):
    return rt.call('drawing.reorder_sheet', {'sheet': sheet_uid(rt, 2), 'index': 1})


def engine_sheet_field(engine):
    engine.dm().update_page_field('title', 'NEW TITLE')


def service_sheet_field(rt, engine):
    return rt.call('drawing.set_sheet_fields', {'sheet': sheet_uid(rt, 0), 'values': {'title': 'NEW TITLE'}})


def engine_project_settings(engine):
    fields = copy.deepcopy(engine.project.get_project_fields(full=True))
    fields['Information']['project_name']['value'] = 'Renamed project'
    engine.project.update_project_fields(fields)


def service_project_settings(rt, engine):
    return rt.call('project.set_settings', {'values': {'Information': {'project_name': 'Renamed project'}}})


NEW_PROFILES = {'load_prof_1': ['Flat', [{'mode': constants.GRAPH_DATATYPE_PROFILE, 'title': 'Default',
                                          'xval': [0, 23], 'yval': [1, 1]}]],
                'load_prof_2': ['Day', [{'mode': constants.GRAPH_DATATYPE_PROFILE, 'title': 'Day',
                                         'xval': [0, 8, 18, 23], 'yval': [0.2, 1, 1, 0.2]}]]}


def engine_loadprofiles(engine):
    engine.project.modify_loadprofiles(copy.deepcopy(NEW_PROFILES))


def service_loadprofiles(rt, engine):
    return rt.call('loadprofiles.set', {'profiles': NEW_PROFILES})


def _cable(engine):
    index = index_of(engine.project, ('element_line_cable',))
    element = engine.dm()[index]
    data = load_database(element.database_path)
    # The cables of the project are laid in conduit (A1), and these items suit it. For others the
    # service sets the laying method too
    category = 'Cu PVC - In conduit'
    item = list(data[category])[-1]
    return index, element, data, category, item


def engine_library(engine):
    index, element, data, category, item = _cable(engine)
    validated = validate_database_item(element.fields, data[category][item], element.database_path)
    for code, value in validated.items():
        element.set_text_field_value(code, value)


def service_library(rt, engine):
    index, element, data, category, item = _cable(engine)
    return rt.call('library.apply', {'uid': uid_at(rt, 0, index), 'category': category, 'item': item})


def _references(engine):
    """Base reference on sheet 1 and every reference on other sheets (one of
    them carries a different reference code, so linking changes it)"""
    first = (0, index_of(engine.project, ('element_reference',), page=0))
    others = []
    for page in range(1, len(engine.project.drawing_models)):
        others += [(page, i) for i, e in enumerate(engine.project.drawing_models[page].elements)
                   if e.code in constants.REFERENCE_CODES]
    return first, others


def engine_link(engine):
    first, others = _references(engine)
    selected = {p: [] for p in range(len(engine.project.drawing_models))}
    for page, index in others:
        selected[page].append(index)
    engine.project.link_references(first, selected)


def service_link(rt, engine):
    first, others = _references(engine)
    return rt.call('drawing.link_references', {'uid': uid_at(rt, *first),
                                               'targets': [uid_at(rt, *other) for other in others]})


def _protection_change(engine):
    index = index_of(engine.project, ('element_circuitbreaker',))
    element = engine.dm()[index]
    fields = get_fields_from_params(element.fields['pcurve_l']['value']['parameters'])
    for code, field in fields.items():
        if not field.get('status_enable', True):
            continue
        options = field.get('selection_list')
        if options:
            if len(options) > 1:
                return index, element, code, next(o for o in options if o != field['value'])
        elif field['type'] == 'float':
            return index, element, code, round(field['value'] * 2 + 0.01, 6)
    raise AssertionError('no editable protection parameter')


def engine_protection(engine):
    index, element, code, value = _protection_change(engine)
    data_new = copy.deepcopy(element.fields['pcurve_l']['value'])
    fields = get_fields_from_params(data_new['parameters'])
    fields[code]['value'] = value
    update_params_from_fields(data_new['parameters'], fields)
    element.set_text_field_value('pcurve_l', data_new)


def service_protection(rt, engine):
    index, element, code, value = _protection_change(engine)
    return rt.call('protection.set_parameters', {'uid': uid_at(rt, 0, index), 'curve': 'pcurve_l',
                                                 'parameters': {code: value}})


def _cables(engine):
    """Two cables (multiple selection) and the last item of their database"""
    first = index_of(engine.project, ('element_line_cable',))
    second = index_of(engine.project, ('element_line_cable',), nth=1)
    index, element, data, category, item = _cable(engine)
    return first, second, data, category, item


def engine_library_multiple(engine):
    first, second, data, category, item = _cables(engine)
    elements = [engine.dm()[first], engine.dm()[second]]
    validated = validate_database_item(elements[0].fields, data[category][item], elements[0].database_path)
    for element in elements:
        for code, value in validated.items():
            element.set_text_field_value(code, value)


def service_library_multiple(rt, engine):
    first, second, data, category, item = _cables(engine)
    uids = [uid_at(rt, 0, first), uid_at(rt, 0, second)]
    return rt.call('library.apply', {'uid': uids[0], 'uids': uids, 'category': category, 'item': item})


def service_curve_parameters(rt, engine):
    index, element, code, value = _protection_change(engine)
    return rt.call('protection.set_parameters', {'uid': uid_at(rt, 0, index), 'curve': 'pcurve_l',
                                                 'parameters': {code: value}, 'source': 'properties'})


def _curve_file(engine, tmp=[]):
    """A curve file holding another breaker's line protection (custom breaker)"""
    import json
    import tempfile
    index = index_of(engine.project, ('element_circuitbreaker',))
    other = index_of(engine.project, ('element_circuitbreaker',), nth=1)
    data = copy.deepcopy(engine.dm()[other].fields['pcurve_l']['value'])
    if not tmp:
        handle = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8')
        json.dump(data, handle)
        handle.close()
        tmp.append(handle.name)
    return index, data, tmp[0]


def engine_curve_file(engine):
    index, data, path = _curve_file(engine)
    element = engine.dm()[index]
    element.set_text_field_value('custom', True)   # the set-up
    element.set_text_field_value('pcurve_l', data)


def service_curve_file(rt, engine):
    index, data, path = _curve_file(engine)
    return rt.call('protection.load_curve_file', {'uid': uid_at(rt, 0, index), 'curve': 'pcurve_l', 'path': path})


def setup_curve_file(rt, engine):
    uid = uid_at(rt, 0, index_of(engine.project, ('element_circuitbreaker',)))
    rt.call('drawing.set_fields', {'uids': [uid], 'values': {'custom': True}})


def _profile_load(engine):
    index = index_of(engine.project, constants.LOADPROFILE_CODES)
    return index, 'load_prof_2'


def engine_load_profile_choice(engine):
    engine.project.modify_loadprofiles(copy.deepcopy(NEW_PROFILES))
    index, key = _profile_load(engine)
    engine.dm()[index].set_text_field_value('load_profile', key)


def service_load_profile_choice(rt, engine):
    index, key = _profile_load(engine)
    return rt.call('drawing.set_fields', {'uids': [uid_at(rt, 0, index)], 'values': {'load_profile': key}})


def engine_paste(engine):
    dm = engine.dm()
    engine.project.de_select_all()
    for index in (1, 2):
        dm.elements[index].set_selection(True)
    text = dm.get_clipboard_text()
    engine.project.de_select_all()
    elements, assembly_dict = dm.elements_from_clipboard(text)
    dm.add_floating_model(elements, assembly_dict)
    dm.floating_model.set_coordinates(*dm.get_grid_point(6007, 6013))
    dm.make_floating_model_permenant(None)
    dm.reset_floating_model()


def service_paste(rt, engine):
    text = rt.call('drawing.copy', {'uids': [uid_at(rt, 0, 1), uid_at(rt, 0, 2)]})['text']
    return rt.call('drawing.paste', {'sheet': sheet_uid(rt, 0), 'text': text, 'x': 6007, 'y': 6013})


# -- variants of the labels --------------------------------------------------------

def engine_set_two_fields(engine):
    element = engine.dm()[index_of(engine.project, ('element_circuitbreaker',))]
    element.set_text_field_value('ref', 'UNDO-TEST')
    element.set_text_field_value('custom', True)


def service_set_two_fields(rt, engine):
    uid = uid_at(rt, 0, index_of(engine.project, ('element_circuitbreaker',)))
    return rt.call('drawing.set_fields', {'uids': [uid], 'values': {'ref': 'UNDO-TEST', 'custom': True}})


def engine_earthing_system(engine):
    element = engine.dm()[index_of(engine.project, ('element_grid',))]
    element.set_text_field_value('earthing_system', 'IT')
    engine.project.apply_earthing_preset(element)


def service_earthing_system(rt, engine):
    uid = uid_at(rt, 0, index_of(engine.project, ('element_grid',)))
    return rt.call('drawing.set_fields', {'uids': [uid], 'values': {'earthing_system': 'IT'}})


def engine_delete_two_sheets(engine):
    engine.dm(1).delete_rows([1, 4])
    engine.dm(0).delete_rows([2])


def service_delete_two_sheets(rt, engine):
    return rt.call('drawing.delete', {'uids': [uid_at(rt, 1, 1), uid_at(rt, 0, 2), uid_at(rt, 1, 4)]})


def engine_edit_wire(engine):
    engine_wire(engine)   # the set-up
    engine.dm().delete_rows([-1])
    engine.dm().add_wire_point(5005, 5010)
    engine.dm().make_wire_permenant(5300, 5010)


def service_edit_wire(rt, engine):
    last = len(rt.call('drawing.sheet', {'sheet': sheet_uid(rt, 0)})['elements']) - 1
    return rt.call('drawing.edit_wire', {'uid': uid_at(rt, 0, last), 'points': [[5005, 5010], [5300, 5010]]})


def engine_extend_assembly(engine):
    engine.project.de_select_all()
    for index in (1, 3, index_of(engine.project, ('element_assembly',))):
        engine.dm().elements[index].set_selection(True)
    engine.dm().add_assembly_from_selection()
    engine.project.de_select_all()


def service_extend_assembly(rt, engine):
    indexes = (1, 3, index_of(engine.project, ('element_assembly',)))
    return rt.call('drawing.assemble', {'uids': [uid_at(rt, 0, index) for index in indexes]})


def engine_sheet_fields(engine):
    engine.dm().update_page_field('title', 'NEW TITLE')
    engine.dm().update_page_field('page_size', 'A1')


def service_sheet_fields(rt, engine):
    return rt.call('drawing.set_sheet_fields', {'sheet': sheet_uid(rt, 0),
                                                'values': {'title': 'NEW TITLE', 'page_size': 'A1'}})


# (name, label, engine calls, command, command that prepares the project)
CASES = [
    ('set_field', "Modify 'ref' field  of 'Circuit Breaker' element", engine_set_field, service_set_field, None),
    ('set_field_multiple', "Modify 'ref' field  of 'Circuit Breaker' (multiple) elements",
     engine_set_field_multiple, service_set_field_multiple, None),
    ('set_two_fields', 'Modify 2 fields', engine_set_two_fields, service_set_two_fields, None),
    ('earthing_system_with_preset', "Modify 'earthing_system' field  of 'External Grid' element",
     engine_earthing_system, service_earthing_system, None),
    ('load_profile_choice', "Modify 'load_profile' field  of 'Load 3ph' element",
     engine_load_profile_choice, service_load_profile_choice, service_loadprofiles),
    ('insert', 'Insert element(s) at None', engine_insert, service_insert, None),
    ('insert_at_port', 'Insert element(s) at (400, 224)', engine_insert_at_port, service_insert_at_port, None),
    ('paste', 'Insert element(s) at None', engine_paste, service_paste, None),
    ('delete', "Delete draw elements at '[2, 0]'", engine_delete, service_delete, None),
    ('delete_on_two_sheets', "Delete draw elements at '[4, 1]'", engine_delete_two_sheets, service_delete_two_sheets,
     None),
    ('add_wire', "Add draw element at '14'", engine_wire, service_wire, None),
    ('edit_wire', "Update draw element at '14'", engine_edit_wire, service_edit_wire, service_wire),
    ('assemble', "Add draw element at '14'", engine_assemble, service_assemble, None),
    ('extend_assembly', "Update draw element at '12'", engine_extend_assembly, service_extend_assembly, None),
    ('ungroup_by_delete', "Delete draw elements at '[12]'", engine_ungroup, service_ungroup, None),
    ('link_references', 'Link reference CR1', engine_link, service_link, None),
    ('renumber_all', 'Renumber Elements - All', *_renumber('All'), None),
    ('renumber_new', 'Renumber Elements - New elements only', *_renumber('New elements only'), None),
    ('renumber_selected', 'Renumber Elements - Selected elements only', *_renumber('Selected elements only'), None),
    ('add_sheet', 'Add page at 3', engine_add_sheet, service_add_sheet, None),
    ('remove_sheet', 'Remove page at 1', engine_remove_sheet, service_remove_sheet, None),
    ('reorder_sheet', 'Reorder tab - from 2 to 1', engine_reorder, service_reorder, None),
    ('sheet_field', 'Update page field', engine_sheet_field, service_sheet_field, None),
    ('sheet_fields', 'Update page fields', engine_sheet_fields, service_sheet_fields, None),
    ('project_settings', 'Update project settings', engine_project_settings, service_project_settings, None),
    ('loadprofiles', 'Update load profiles', engine_loadprofiles, service_loadprofiles, None),
    ('library_apply', 'Update data from database', engine_library, service_library, None),
    ('library_apply_multiple', 'Update data from database', engine_library_multiple, service_library_multiple, None),
    ('protection_parameters', 'Update protection parameters - Circuit Breaker', engine_protection, service_protection,
     None),
    ('curve_parameters_properties', "Modify 'pcurve_l' field  of 'Circuit Breaker' element",
     engine_protection, service_curve_parameters, None),
    ('curve_file', "Modify 'pcurve_l' field  of 'Circuit Breaker' element",
     engine_curve_file, service_curve_file, setup_curve_file),
]


@pytest.mark.parametrize('name, label, engine_action, command, prepare', CASES, ids=[c[0] for c in CASES])
def test_one_entry_with_its_label(runtime, events, name, label, engine_action, command, prepare):
    runtime.call('project.open', {'path': MULTISHEET})
    if prepare:
        prepare(runtime, Engine(MULTISHEET))
    initial, entries = service_stored(runtime), runtime.call('history.state')['undo_count']
    engine = Engine(MULTISHEET)
    engine_action(engine)
    edited = engine.stored()
    assert edited != initial

    del events[:]
    result = command(runtime, Engine(MULTISHEET))   # a fresh project for the lookups
    assert result['label'] == label
    assert [(event['event'], event['label']) for event in events] == [('changed', label)]
    history = runtime.call('history.state')
    assert history['undo_count'] == entries + 1
    assert history['undo_text'] == 'Undo ' + label
    assert service_stored(runtime) == edited

    assert runtime.call('history.undo')['label'] == 'Undo ' + label
    assert service_stored(runtime) == initial
    assert runtime.call('history.redo')['label'] == 'Redo ' + label
    assert service_stored(runtime) == edited


def test_every_command_has_a_label():
    """Commands without a fixed label give it while they run. Each of them is in ``CASES``: add a case for a new one"""
    without = {name for name, method in load_services().items() if method.kind == 'command' and not method.label}
    assert without == {
        'drawing.set_fields', 'drawing.insert', 'drawing.paste', 'drawing.delete', 'drawing.add_wire',
        'drawing.edit_wire', 'drawing.assemble', 'drawing.ungroup', 'drawing.link_references', 'drawing.renumber',
        'drawing.add_sheet', 'drawing.remove_sheet', 'drawing.reorder_sheet', 'drawing.set_sheet_fields',
        'protection.set_parameters', 'protection.load_curve_file'}


def test_move_is_one_entry_and_keeps_order(runtime):
    """``drawing.move`` moves in place, so the element keeps its position in the list"""
    runtime.call('project.open', {'path': MULTISHEET})
    sheet = runtime.call('drawing.sheet', {'sheet': sheet_uid(runtime, 0)})
    target = sheet['elements'][1]
    result = runtime.call('drawing.move', {'uids': [target['uid']], 'dx': 32, 'dy': 16})
    assert result['label'] == 'Move element(s)'
    after = runtime.call('drawing.sheet', {'sheet': sheet_uid(runtime, 0)})
    assert [e['uid'] for e in after['elements']] == [e['uid'] for e in sheet['elements']]
    moved = after['elements'][1]
    assert (moved['x'], moved['y']) == (target['x'] + 32, target['y'] + 16)
    assert runtime.call('history.state')['undo_count'] == 1
    runtime.call('history.undo')
    again = runtime.call('drawing.sheet', {'sheet': sheet_uid(runtime, 0)})
    assert (again['elements'][1]['x'], again['elements'][1]['y']) == (target['x'], target['y'])
