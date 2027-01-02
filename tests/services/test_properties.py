"""Properties, databases, load profiles and protection through the services
(milestone M11; feature rows A10-A12, C01-C10, D01-D07, E13, E14).

The registry-wide test checks that the schema-driven inspector reproduces
the legacy field behaviour: for every element type, each value choice of
each selection field is applied through ``drawing.set_fields`` and through
the legacy field view path (``set_text_field_value`` then
``apply_alter_values``) on a fresh element, and the values, enabled and
read-only states and selection lists that ``drawing.element`` returns equal
the legacy element's fields after every step.
"""

import json
import os

import pytest

from gelectrical import persistence
from gelectrical.model.project import ProjectModel   # first: elementmodel imports through model
from gelectrical.core import constants
from gelectrical.core.fields import apply_alter_values
from gelectrical.elementmodel import registry as element_registry
from gelectrical.model import coordination
from modern.backend import dto
from modern.backend.protocol import ServiceError

from conftest import MULTISHEET, RADIAL, SAMPLE, first_sheet, wait_job

STEPS_PER_FIELD = 4


def error_of(func, *args, **kwargs):
    with pytest.raises(ServiceError) as info:
        func(*args, **kwargs)
    return info.value


def elements_of(runtime, codes=None):
    out = []
    for sheet in runtime.call('project.state')['sheets']:
        out += [e for e in runtime.call('drawing.sheet', {'sheet': sheet['uid']})['elements']
                if codes is None or e['code'] in codes]
    return out


def legacy_project(path):
    project = ProjectModel()
    persistence.load_project(project, path)
    return project


# -- C01, C03: field behaviour of every element type ------------------------------

def _placeable_codes():
    return [code for code, *_ in element_registry.palette_entries(advanced_mode=True)]


def _legacy_element(code, x=400, y=400):
    """A new element placed as the legacy drawing view places it (new project)"""
    project = ProjectModel()
    dm = project.drawing_models[0]
    dm.set_floating_model_from_code(code)
    dm.floating_model.set_coordinates(*dm.get_grid_point(x, y))
    dm.make_floating_model_permenant(None)
    dm.reset_floating_model()
    element = dm.elements[-1]
    if code in constants.LOADPROFILE_CODES:
        element.fields['load_profile']['selection_list'] = project.loadprofiles
    element.legacy_project = project
    return element


def _state(fields):
    """Values and derived state as drawing.element reports them"""
    schema = {f['code']: f for f in dto.fields_schema(fields)}
    return {code: (dto.json_safe(field['value']), schema[code]['enabled'], schema[code]['editable'],
                   schema[code]['selection_list'])
            for code, field in fields.items()}


def _service_state(runtime, uid):
    element = runtime.call('drawing.element', {'uid': uid})
    return {f['code']: (element['fields'][f['code']], f['enabled'], f['editable'], f['selection_list'])
            for f in element['field_schema']}


@pytest.mark.parametrize('code', _placeable_codes())
def test_field_behaviour_matches_legacy_for_every_element_type(runtime, code):
    sheet = first_sheet(runtime)
    result = runtime.call('drawing.insert', {'sheet': sheet, 'code': code, 'x': 400, 'y': 400})
    uid = result['value']['uids'][0]
    legacy = _legacy_element(code)
    assert _service_state(runtime, uid) == _state(legacy.fields)

    steps = candidates = 0
    for field_code in list(legacy.fields):
        field = legacy.fields[field_code]
        options = field.get('selection_list')
        if not options or field['type'] in ('graph', 'data') or not field.get('status_enable', True) \
                or field.get('status_inactivate', False):
            continue
        alternatives = [o for o in options if o != field['value']][:STEPS_PER_FIELD]
        candidates += len(alternatives)
        for value in alternatives:
            if not legacy.fields[field_code].get('status_enable', True) or \
                    value not in (legacy.fields[field_code].get('selection_list') or []):
                break
            runtime.call('drawing.set_fields', {'uids': [uid], 'values': {field_code: value}})
            legacy.set_text_field_value(field_code, value)
            if legacy.fields[field_code].get('alter_structure'):
                apply_alter_values(legacy.fields, field_code)
            # A new earthing system applies its preset (ADR 0047 section 4a)
            if field_code.startswith('earthing_system'):
                legacy.legacy_project.apply_earthing_preset(legacy, field_code[len('earthing_system'):])
            assert _service_state(runtime, uid) == _state(legacy.fields), (field_code, value)
            steps += 1
    # Every element with an editable choice was exercised
    assert steps or not candidates


def _source_fields(runtime, code, **params):
    uid = runtime.call('drawing.insert', dict({'sheet': first_sheet(runtime), 'code': code, 'x': 800, 'y': 400},
                                              **params))['value']['uids'][0]
    return uid, runtime.call('drawing.element', {'uid': uid})


SOURCES = ('element_grid', 'element_transformer', 'element_transformer3w', 'element_generator')


@pytest.mark.parametrize('code', SOURCES)
def test_a_new_source_offers_its_own_earth_networks(runtime, code):
    """Every selected value of a new source is in its selection list, and the
    earths made for it are all in use"""
    uid, element = _source_fields(runtime, code)
    chosen = set()
    for field in element['field_schema']:
        if field['code'].startswith(('neutral_network', 'body_network', 'return_network')):
            value = element['fields'][field['code']]
            assert value in [option['value'] for option in field['selection_list']], field['code']
            chosen.add(value)
        elif field['code'].startswith(('earthing_system', 'neutral_earthing')):
            assert element['fields'][field['code']] in field['selection_list']
    networks = {option['value'] for field in element['field_schema'] if field['code'].startswith('neutral_network')
                for option in field['selection_list']} - {''}
    assert networks == chosen - {''}


def test_a_pasted_source_offers_the_earth_networks_and_has_none(runtime):
    uid, _ = _source_fields(runtime, 'element_transformer')
    text = runtime.call('drawing.copy', {'uids': [uid]})['text']
    copy_uid = runtime.call('drawing.paste', {'sheet': first_sheet(runtime), 'text': text, 'x': 1600,
                                              'y': 400})['value']['uids'][0]
    element = runtime.call('drawing.element', {'uid': copy_uid})
    field = next(f for f in element['field_schema'] if f['code'] == 'body_network')
    assert element['fields']['body_network'] == ''
    assert len(field['selection_list']) > 1


@pytest.mark.parametrize('code', SOURCES)
def test_a_new_source_has_the_neutral_of_its_earthing_system(runtime, code):
    """A new source on *Default* starts with the neutral earthing that the
    project default needs, as if the system had been selected on it (ADR 0047
    section 4a). It is one undo entry."""
    def neutrals(**params):
        fields = _source_fields(runtime, code, **params)[1]['fields']
        return {value for name, value in fields.items() if name.startswith('neutral_earthing')}

    for system, neutral in (('TN-S', 'Solid'), ('TT', 'Solid'), ('IT', 'Isolated')):
        runtime.call('project.set_settings', {'values': {'Earthing': {'default_earthing_system': system}}})
        before = runtime.call('history.state')['undo_count']
        assert neutrals() == {neutral}
        state = runtime.call('history.state')
        assert state['undo_count'] == before + 1
    # A neutral earthing given with the insert is kept
    if code == 'element_transformer':
        assert neutrals(fields={'neutral_earthing': 'Impedance'}) == {'Impedance'}
        assert neutrals(fields={'neutral_earthing': 'Solid'}) == {'Solid'}


def test_cable_parameters_follow_field_changes(runtime):
    """E13, E14: IEC and custom-geometry cable parameters are recalculated by
    the element on every field change, as in the legacy pane"""
    sheet = first_sheet(runtime)
    for code, changes in (('element_line_cable', {'cable_size': None, 'length_km': 0.25}),
                          ('element_line_custom', {'length_km': 0.4})):
        uid = runtime.call('drawing.insert', {'sheet': sheet, 'code': code, 'x': 800, 'y': 400})['value']['uids'][0]
        legacy = _legacy_element(code)
        for field_code, value in changes.items():
            if field_code not in legacy.fields:
                continue
            if value is None:
                options = legacy.fields[field_code].get('selection_list') or []
                value = next((o for o in options if o != legacy.fields[field_code]['value']), None)
                if value is None:
                    continue
            runtime.call('drawing.set_fields', {'uids': [uid], 'values': {field_code: value}})
            legacy.set_text_field_value(field_code, value)
        assert _service_state(runtime, uid) == _state(legacy.fields), code


# -- C02: multiple selection ---------------------------------------------------------

def test_selection_reports_common_fields_and_mixed_values(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    cables = elements_of(runtime, ('element_line_cable',))
    breakers = elements_of(runtime, ('element_circuitbreaker',))
    uids = [c['uid'] for c in cables[:2]]
    detail = runtime.call('drawing.selection', {'uids': uids})
    assert detail['common'] and detail['code'] == 'element_line_cable' and detail['database']
    expected = [code for code, value in cables[0]['fields'].items() if cables[1]['fields'][code] != value]
    assert detail['mixed'] == expected and 'ref' in detail['mixed']
    mixed_types = runtime.call('drawing.selection', {'uids': [uids[0], breakers[0]['uid']]})
    assert not mixed_types['common'] and mixed_types['field_schema'] == []


# -- C07, C08: equipment library --------------------------------------------------------

def test_library_apply_to_several_elements(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    cables = elements_of(runtime, ('element_line_cable',))[:2]
    uids = [c['uid'] for c in cables]
    catalogue = runtime.call('library.catalogue', {'uid': uids[0]})
    category = catalogue['categories'][-1]
    result = runtime.call('library.apply', {'uid': uids[0], 'uids': uids, 'category': category['category'],
                                            'item': category['items'][-1]})
    assert result['label'] == 'Update data from database'
    after = [runtime.call('drawing.element', {'uid': uid})['fields'] for uid in uids]
    assert all(after[0][code] == after[1][code] for code in result['value']['fields'])
    breaker = elements_of(runtime, ('element_circuitbreaker',))[0]['uid']
    assert error_of(runtime.call, 'library.apply', {'uid': uids[0], 'uids': [uids[0], breaker],
                                                     'category': category['category'],
                                                     'item': category['items'][-1]}).code == 'VALIDATION_ERROR'


CPE_VALUES = ('cpe', 'cpe_material', 'cpe_insulation', 'cpe_cross_section')
CPE_CORE = 'As an additional core\nin cable/ conduit'


def new_cable(runtime, y=400, **fields):
    return runtime.call('drawing.insert', {'sheet': first_sheet(runtime), 'code': 'element_line_cable', 'x': 400,
                                           'y': y, 'fields': fields or None})['value']['uids'][0]


def cpe_of(runtime, uid):
    fields = runtime.call('drawing.element', {'uid': uid})['fields']
    return tuple(fields[code] for code in CPE_VALUES)


def test_library_cable_without_armour_gets_a_protective_core(runtime):
    """C158: such a cable cannot use its armour. By hand for 4 x 2.5 sq.mm copper with a core of 2.5 sq.mm:
    R0 = R1 + 3 RPE = 4 R1"""
    uid = new_cable(runtime)
    before = runtime.call('drawing.element', {'uid': uid})['fields']
    assert before['cpe'] == 'Cable armour'
    categories = {c['category']: c['items'] for c in runtime.call('library.catalogue', {'uid': uid})['categories']}
    item = next(name for name in categories['Cu PVC - In conduit'] if name.startswith('2.5sq.mm, 4x1C'))
    runtime.call('library.apply', {'uid': uid, 'category': 'Cu PVC - In conduit', 'item': item})
    after = runtime.call('drawing.element', {'uid': uid})['fields']
    assert cpe_of(runtime, uid) == (CPE_CORE, 'Copper', 'PVC', 2.5)
    assert after['r0g_ohm_per_km'] == pytest.approx(4*after['r_ohm_per_km'], rel=1e-3)
    # One undo step takes the whole choice back, one redo gives it again
    runtime.call('history.undo')
    assert runtime.call('drawing.element', {'uid': uid})['fields'] == before
    runtime.call('history.redo')
    assert runtime.call('drawing.element', {'uid': uid})['fields'] == after


def test_every_library_cable_has_a_protective_conductor(runtime):
    """C158: with armour the default stays the armour; without, a core of the phase material"""
    uid = new_cable(runtime)
    fresh = runtime.call('drawing.element', {'uid': uid})['fields']
    for category in runtime.call('library.catalogue', {'uid': uid})['categories']:
        for item in category['items'][::5]:
            runtime.call('library.apply', {'uid': uid, 'category': category['category'], 'item': item})
            fields = runtime.call('drawing.element', {'uid': uid})['fields']
            if fields['armour_cross_section']:
                assert fields['cpe'] == 'Cable armour', item
            else:
                size = fields['conductor_cross_section']
                least = min(size, 16) if size <= 35 else size/2
                assert fields['cpe'] == CPE_CORE and fields['cpe_material'] == fields['conductor_material'], item
                assert least <= fields['cpe_cross_section'] <= size, item
            assert fields['cpe_sc_current_rating'] > 0, item
            runtime.call('history.undo')
            assert runtime.call('drawing.element', {'uid': uid})['fields'] == fresh


def test_a_chosen_protective_conductor_is_kept(runtime):
    """C158: only armour that is not there is replaced, also for several cables at once"""
    item = {'category': 'Cu XLPE - Unarmoured'}
    uids = [new_cable(runtime), new_cable(runtime, y=800, cpe='Neutral')]
    third = new_cable(runtime, y=1200, cpe='External CPE conductor')
    runtime.call('drawing.set_fields', {'uids': [third], 'values': {'cpe_cross_section': 6}})
    uids.append(third)
    before = [runtime.call('drawing.element', {'uid': uid})['fields'] for uid in uids]
    items = {c['category']: c['items'] for c in runtime.call('library.catalogue', {'uid': uids[0]})['categories']}
    item['item'] = next(name for name in items[item['category']] if name.startswith('70sq.mm, 4C'))
    runtime.call('library.apply', {'uid': uids[0], 'uids': uids, **item})
    assert cpe_of(runtime, uids[0]) == (CPE_CORE, 'Copper', 'XLPE/EPR', 35)
    assert cpe_of(runtime, uids[1])[0] == 'Neutral'
    assert cpe_of(runtime, uids[2]) == ('External CPE conductor', 'Copper', 'PVC', 6)
    runtime.call('history.undo')
    assert [runtime.call('drawing.element', {'uid': uid})['fields'] for uid in uids] == before


def apply_cable(runtime, uids, category, start):
    """Apply the library cable of ``category`` whose name starts with ``start``"""
    items = {c['category']: c['items'] for c in runtime.call('library.catalogue', {'uid': uids[0]})['categories']}
    item = next(name for name in items[category] if name.startswith(start))
    runtime.call('library.apply', {'uid': uids[0], 'uids': uids, 'category': category, 'item': item})


def laying_of(runtime, uid):
    """Method, arrangement and table rating (A) of a cable"""
    fields = runtime.call('drawing.element', {'uid': uid})['fields']
    return fields['laying_type'].split()[2], fields['laying_type_sub'], fields['max_i_ka']*1000


# IEC 60364-5-52, 30 degC in air, three loaded conductors: Table B.52.4 (PVC, B1) and, for the single-core
# cables, IS 732:2019 Tables 30 and 32 (XLPE, F in trefoil)
@pytest.mark.parametrize('category, start, method, arrangement, rating', [
    ('Cu PVC - In conduit', '2.5sq.mm, 4x1C', 'B1', 'Bunched', 21),
    ('Cu PVC - In conduit', '2.5sq.mm, 2x1C', 'B1', 'Bunched', 24),
    ('Cu XLPE - Single core', '400sq.mm, 4x1C', 'F', 'Perforated cable tray\n(Trefoil)', 823),
    ('Al XLPE - Single core', '630sq.mm, 3x1C', 'F', 'Perforated cable tray\n(Trefoil)', 899),
    ('Al XLPE - Unarmoured', '4sq.mm, 4C', 'D1', None, 28),
    ('Cu XLPE - Wire armoured', '25sq.mm, 4C', 'D2', 'Cables touching', None)])
def test_library_cable_names_its_laying_method(runtime, category, start, method, arrangement, rating):
    """C161: a new cable is laid in the ground (D2), which does not suit wires in conduit or single-core cables"""
    uid = new_cable(runtime)
    before = runtime.call('drawing.element', {'uid': uid})['fields']
    apply_cable(runtime, [uid], category, start)
    laid = laying_of(runtime, uid)
    assert laid[0] == method
    assert arrangement is None or laid[1] == arrangement
    if rating:
        assert laid[2] == pytest.approx(rating)
    # One undo step takes the whole choice back
    runtime.call('history.undo')
    assert runtime.call('drawing.element', {'uid': uid})['fields'] == before


def test_a_chosen_laying_method_is_kept_when_it_suits_the_cable(runtime):
    """C161: only a method that does not suit the library cable is replaced, also for several cables at once"""
    schema = runtime.call('drawing.element', {'uid': new_cable(runtime)})['field_schema']
    choices = next(f for f in schema if f['code'] == 'laying_type')['selection_list']
    methods = {text.split()[2]: text for text in choices}
    in_wall, on_wall, in_ground = (new_cable(runtime, y=400*(i + 2)) for i in range(3))
    runtime.call('drawing.set_fields', {'uids': [in_wall], 'values': {'laying_type': methods['A1']}})
    runtime.call('drawing.set_fields', {'uids': [on_wall], 'values': {'laying_type': methods['C']}})
    uids = [in_wall, on_wall, in_ground]
    apply_cable(runtime, uids, 'Cu PVC - In conduit', '2.5sq.mm, 4x1C')
    assert [laying_of(runtime, uid)[0] for uid in uids] == ['A1', 'B1', 'B1']
    # Back to a multi-core cable: conduit for single wires does not suit it
    apply_cable(runtime, uids, 'Cu XLPE - Unarmoured', '25sq.mm, 4C')
    assert [laying_of(runtime, uid)[0] for uid in uids] == ['D2', 'D2', 'D2']


def test_every_library_cable_has_a_rating_in_the_methods_it_names():
    """C161, C167: the tables have no value for small aluminium cables laid directly in the ground (D2), so these
    do not name D2. G depends on the spacing and is not looked up here"""
    from gelectrical.core.database import load_library
    from gelectrical.core import standards
    from gelectrical.core.fields import new_project_settings
    from gelectrical.elementmodel.line import LTCableIEC
    path = LTCableIEC(project_settings=new_project_settings()).database_path
    missing = set()
    for category, items in load_library(path).items():
        for name, item in items.items():
            loaded = 2 if item['type_of_cable'] == '1ph' else 3
            for method in item['laying_methods'].replace(' ', '').split(','):
                if method != 'G' and not standards.tabulated_capacity(
                        item['conductor_material'], item['insulation_material'], loaded, method,
                        float(item['conductor_cross_section']), 'trefoil' if method == 'F' else None):
                    missing.add((category, float(item['conductor_cross_section']), method))
    assert missing == set()


def test_armour_taken_away_by_hand(runtime):
    """C158: the same default when the armour area is set to 0, unless the user names the conductor as well"""
    uid = new_cable(runtime)
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'armour_cross_section': 0}})
    assert cpe_of(runtime, uid) == (CPE_CORE, 'Copper', 'XLPE/EPR', 16)
    runtime.call('history.undo')
    assert cpe_of(runtime, uid)[0] == 'Cable armour'
    assert cpe_of(runtime, new_cable(runtime, y=800, armour_cross_section=0))[0] == CPE_CORE
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'cpe': 'Cable armour', 'armour_cross_section': 0}})
    assert cpe_of(runtime, uid)[0] == 'Cable armour'


@pytest.mark.parametrize('several', [False, True])
def test_undo_of_the_line_type_restores_the_temperatures(runtime, several):
    """The line type sets the temperatures of the conductors. Undo brings back those that were there before"""
    sheet = first_sheet(runtime)
    uids = [runtime.call('drawing.insert', {'sheet': sheet, 'code': 'element_line_custom', 'x': x, 'y': 5000,
                                            'fields': fields})['value']['uids'][0]
            for x, fields in ((5000, {'ref': 'L1'}), (5200, {'endtemp_degree': 180}))]

    def temperatures():
        lines = [runtime.call('drawing.element', {'uid': uid})['fields'] for uid in uids]
        return [(line['working_temp_degree'], line['endtemp_degree']) for line in lines]

    assert temperatures() == [(70, 200), (70, 180)]
    runtime.call('drawing.set_fields', {'uids': uids if several else uids[:1],
                                        'values': {'laying_type': 'UG cable - \n1 core with screen\nTrefoil'}})
    assert temperatures() == [(90, 250), (70, 180)]
    runtime.call('history.undo')
    assert temperatures() == [(70, 200), (70, 180)]


def test_user_library_adds_to_the_bundled_one(runtime, tmp_path, monkeypatch):
    """C08: items of the user library add to the bundled ones; the same category and
    name takes the place of the bundled item"""
    from gelectrical.core import paths
    monkeypatch.setattr(paths, 'USER_LIBRARY_DIR', str(tmp_path))
    bundled = runtime.call('loadprofiles.library')
    same = bundled[3]
    row = ';'.join('0.5' for _ in range(24)) + '\n'
    (tmp_path / 'load_profiles.csv').write_text(
        'item_name;item_category;name;name1;' + ';'.join(str(h) for h in range(24)) + '\n'
        'Mine;User;My profile;Default;' + row
        + '%s;%s;Changed;Default;' % (same['item'], same['category']) + row, encoding='utf-8')
    library = runtime.call('loadprofiles.library')
    assert len(library) == len(bundled) + 1 and library[-1]['item'] == 'Mine'
    assert library[-1]['profile'][0] == 'My profile' and library[-1]['profile'][1][0]['yval'] == [0.5] * 24
    assert library[3]['item'] == same['item'] and library[3]['profile'][0] == 'Changed'
    assert library[:3] == bundled[:3] and library[4:-1] == bundled[4:]


def test_user_library_items_use_their_own_and_the_bundled_curves(runtime, tmp_path, monkeypatch):
    """A user breaker may name a curve file next to the user library or a bundled one"""
    import json
    import shutil
    from gelectrical.core import paths
    monkeypatch.setattr(paths, 'USER_LIBRARY_DIR', str(tmp_path))
    source = paths.abs_path('database', 'relay_iec', 'si.json')
    shutil.copy(source, tmp_path / 'mine.json')
    curve = json.loads((tmp_path / 'mine.json').read_text(encoding='utf-8'))
    curve['parameters']['tms'][2] = 0.37
    (tmp_path / 'mine.json').write_text(json.dumps(curve), encoding='utf-8')
    (tmp_path / 'cb.csv').write_text(
        'item_name;item_category;custom;type;subtype;In;Isc;pcurve_l\n'
        "Own;User;True;MV breakers;VCB;630;25;('', '', 'mine.json')\n"
        "Bundled;User;True;MV breakers;VCB;630;25;('relay_iec', '', 'vi.json')\n", encoding='utf-8')
    uid = runtime.call('drawing.insert', {'sheet': first_sheet(runtime), 'code': 'element_circuitbreaker',
                                          'x': 400, 'y': 400})['value']['uids'][0]
    categories = [c['category'] for c in runtime.call('library.catalogue', {'uid': uid})['categories']]
    assert len(categories) > 10 and categories[-1] == 'User'
    for name, expected in (('Own', (0.37, 0.14)), ('Bundled', (1, 13.5))):
        runtime.call('library.apply', {'uid': uid, 'category': 'User', 'item': name})
        curve = runtime.call('drawing.element', {'uid': uid})['fields']['pcurve_l']
        # Time multiplier, and the constant k of the relay characteristic
        assert (curve['parameters']['tms'][2], curve['data']['curve_u'][1][7]) == expected


# -- D01, D02: load profiles ----------------------------------------------------------------

def test_load_profile_library_matches_legacy_editor_entries(runtime):
    library = runtime.call('loadprofiles.library')
    assert len(library) > 50
    title, graphs = library[0]['profile']
    # Every bundled profile says what 1.0 stands for and where it comes from
    assert all(entry['basis'] and entry['basis_help'] and entry['source'] for entry in library)
    assert graphs[0]['mode'] == constants.GRAPH_DATATYPE_PROFILE
    assert graphs[0]['xval'] == list(range(24)) and len(graphs[0]['yval']) == 24
    profiles = runtime.call('loadprofiles.get')
    profiles['imported'] = library[0]['profile']
    result = runtime.call('loadprofiles.set', {'profiles': profiles})
    assert result['label'] == 'Update load profiles'
    assert runtime.call('loadprofiles.get')['imported'] == library[0]['profile']


def test_load_profile_is_chosen_from_the_project_profiles(runtime):
    sheet = first_sheet(runtime)
    uid = runtime.call('drawing.insert', {'sheet': sheet, 'code': 'element_load', 'x': 400, 'y': 400})['value']['uids'][0]
    field = next(f for f in runtime.call('drawing.element', {'uid': uid})['field_schema'] if f['code'] == 'load_profile')
    assert field['editable'] and field['graph_options']['x_label'] == 'Time (h)'
    profiles = runtime.call('loadprofiles.get')
    profiles['night'] = ['Night', [{'mode': 1, 'title': 'Night', 'xval': [0, 23], 'yval': [0.2, 0.2]}]]
    runtime.call('loadprofiles.set', {'profiles': profiles})
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'load_profile': 'night'}})
    assert runtime.call('drawing.element', {'uid': uid})['fields']['load_profile'] == 'night'
    assert error_of(runtime.call, 'drawing.set_fields',
                    {'uids': [uid], 'values': {'load_profile': 'missing'}}).code == 'VALIDATION_ERROR'


def test_deleting_a_load_profile_gives_its_elements_the_first_one(runtime):
    sheet = first_sheet(runtime)
    night, flat = [runtime.call('drawing.insert', {'sheet': sheet, 'code': 'element_load', 'x': x, 'y': 400})['value']['uids'][0]
                   for x in (400, 800)]

    def used():
        return [runtime.call('drawing.element', {'uid': uid})['fields']['load_profile'] for uid in (night, flat)]
    graph = [{'mode': 1, 'title': '', 'xval': [0, 23], 'yval': [0.2, 0.2]}]
    profiles = {'day': ['Day', graph], **runtime.call('loadprofiles.get'), 'night': ['Night', graph]}
    runtime.call('loadprofiles.set', {'profiles': profiles})
    runtime.call('drawing.set_fields', {'uids': [night], 'values': {'load_profile': 'night'}})
    del profiles['night']
    result = runtime.call('loadprofiles.set', {'profiles': profiles})
    assert used() == ['day', 'load_prof_1']
    assert result['changes'] == [{'kind': 'loadprofiles'}, {'kind': 'element', 'uids': [night]}]
    # One undo entry for both
    runtime.call('history.undo')
    assert used() == ['night', 'load_prof_1'] and 'night' in runtime.call('loadprofiles.get')


# -- D03-D07: protection -------------------------------------------------------------------

@pytest.mark.parametrize('path', [SAMPLE, RADIAL])
def test_coordination_equals_engine_dataset(runtime, path):
    """The coordination view data equals the headless legacy data set
    (gelectrical/model/coordination.py, equal to the GTK dialog)"""
    runtime.call('project.open', {'path': path})
    sheet = runtime.call('project.state')['sheets'][0]['uid']
    uids = [e['uid'] for e in runtime.call('drawing.sheet', {'sheet': sheet})['elements']]
    data = runtime.call('protection.coordination', {'uids': uids})
    project = legacy_project(path)
    coordination.refresh_voltages(project)
    expected = coordination.project_dataset(project, list(project.drawing_models[0].elements))
    assert set(data['graphs']) == set(expected)
    for name, graph in expected.items():
        got = data['graphs'][name]
        assert [item['model'] for item in got['items']] == dto.json_safe([item['model'] for item in graph['items']])
        assert [item['role'] for item in got['items']] == [item['role'] for item in graph['items']]
        assert [item['uid'] for item in got['items']] == [uids[item['element']] if item['element'] is not None
                                                           else None for item in graph['items']]
    titles = []
    for element in project.drawing_models[0].elements:
        for attribute in ('line_protection_model', 'ground_protection_model', 'damage_model'):
            model = getattr(element, attribute, None)
            if model and (attribute != 'damage_model' or element.code in constants.DAMAGE_ELEMENT_CODES) and \
                    (attribute == 'damage_model' or element.code in constants.PROTECTION_ELEMENT_CODES):
                titles.append(model.title)
    assert [tab['title'] for tab in data['tabs']] == titles


def _first_x(data, uid, curve):
    return next(item['model']['xval'][0] for item in data['graphs']['line']['items']
                if item['uid'] == uid and item['curve'] == curve and item['role'] in ('device', 'damage'))


def test_a_release_that_is_off_can_be_switched_on(runtime):
    """It has no curve in the graphs, but its settings are still shown (C154)"""
    runtime.call('project.open', {'path': os.path.join(os.path.dirname(RADIAL), 'cov_generator_supply.gepro')})
    uid = next(e['uid'] for e in runtime.call('drawing.sheet', {'sheet': first_sheet(runtime)})['elements'] if e['fields'].get('ref') == 'Q3')
    data = runtime.call('protection.coordination', {'uids': [uid]})
    assert 'ground' not in data['graphs']
    tab = next(tab for tab in data['tabs'] if tab['curve'] == 'pcurve_g')
    assert tab['title'] == 'Q3 - G' and tab['parameters']['values']['trip_on'] is False
    runtime.call('protection.set_parameters', {'uid': uid, 'curve': 'pcurve_g', 'parameters': {'trip_on': True}})
    assert 'ground' in runtime.call('protection.coordination', {'uids': [uid]})['graphs']


def test_coordination_of_result_nodes(runtime):
    """Selected result nodes add their short circuit currents (sym and L-G,
    minimum and maximum) from the current analysis, referred to the voltage
    of the curves; without current results they add nothing"""
    runtime.call('project.open', {'path': SAMPLE})
    elements = [e for sheet in runtime.call('project.state')['sheets']
                for e in runtime.call('drawing.sheet', {'sheet': sheet['uid']})['elements']]
    breaker = next(e['uid'] for e in elements if e['code'] == 'element_circuitbreaker')
    job = runtime.call('analysis.start', {})['job']
    assert wait_job(runtime, job)['status'] == 'finished'
    nodes = runtime.call('analysis.results')['nodes']
    # A node with an L-G current (nodes without an earth return path have 0
    # and no L-G marker, ADR 0043)
    node = next(n for n in nodes if any(r['code'] == 'ikss_ka_1ph_min' and r['value'] for r in n['results']))
    results = {r['code']: r['value'] for r in node['results']}

    data = runtime.call('protection.coordination', {'uids': [node['key']]})
    items = [i for i in data['graphs']['line']['items'] if i['uid'] == node['key']]
    assert [i['role'] for i in items] == ['fault-sym-min', 'fault-sym-max', 'fault-lg-min', 'fault-lg-max']
    assert [i['model']['xval'][0] for i in items] == pytest.approx(
        [results[c]*1000 for c in ('ikss_ka_3ph_min', 'ikss_ka_3ph_max', 'ikss_ka_1ph_min', 'ikss_ka_1ph_max')])
    # Only the largest and smallest current are shown at first
    currents = [i['model']['xval'][0] for i in items]
    shown = [i['model']['xval'][0] for i in items if not i.get('hidden')]
    assert sorted(shown) == [min(currents), max(currents)]
    assert all(i.get('hidden') in (None, True) for i in items)
    assert not data['tabs']
    assert data['labels'] == {node['key']: 'Node %s' % node['gnode']}

    # With a curve the markers are referred to the curve voltage; the curve is unchanged
    alone = runtime.call('protection.coordination', {'uids': [breaker]})
    both = runtime.call('protection.coordination', {'uids': [breaker, node['key']]})
    assert [i for i in both['graphs']['line']['items'] if i['uid'] != node['key']] == alone['graphs']['line']['items']
    assert both['tabs'] == alone['tabs']

    # Stale results: no markers
    runtime.call('drawing.set_fields', {'uids': [breaker], 'values': {'ref': 'CBX'}})
    data = runtime.call('protection.coordination', {'uids': [node['key']]})
    assert not any(i['uid'] == node['key'] for g in data['graphs'].values() for i in g['items'])


def test_coordination_marks_the_selectivity_limit(runtime):
    """After an analysis the view marks Is of each device that has one, at the
    current referred to the graph voltage; stale results give no marker"""
    runtime.call('project.open', {'path': SAMPLE})
    devices = [e['uid'] for e in elements_of(runtime, constants.PROTECTION_ELEMENT_CODES)]

    def marks():
        items = runtime.call('protection.coordination', {'uids': devices})['graphs']['line']['items']
        return {i['uid']: i['model'] for i in items if i['role'] == 'selectivity-limit'}

    assert marks() == {}
    assert wait_job(runtime, runtime.call('analysis.start', {})['job'])['status'] == 'finished'
    results = {uid: {r['code']: r['value'] for r in records}
               for uid, records in runtime.call('analysis.results')['elements'].items()}
    expected = {uid: results[uid]['sel_is_ka'] for uid in devices if 'sel_is_ka' in results.get(uid, {})}
    top = max(results[uid]['vn_kv'] for uid in devices)
    found = marks()
    assert expected and set(found) == set(expected)
    for uid, is_ka in expected.items():
        assert found[uid]['xval'][0] == pytest.approx(is_ka*1000*results[uid]['vn_kv']/top)
        assert '= %.2f kA' % is_ka in found[uid]['title']
    runtime.call('drawing.set_fields', {'uids': [devices[0]], 'values': {'ref': 'CBX'}})
    assert marks() == {}


def test_library_devices_use_the_selectivity_table_of_the_maker(runtime, tmp_path):
    """Two breakers loaded from the library take Is from the table of the maker,
    also after the project is saved and opened again (ADR 0079)"""
    runtime.call('project.open', {'path': SAMPLE})

    def limits():
        assert wait_job(runtime, runtime.call('analysis.start', {})['job'])['status'] == 'finished'
        refs = {e['uid']: runtime.call('drawing.element', {'uid': e['uid']})['fields']['ref']
                for e in elements_of(runtime, ('element_circuitbreaker',))}
        found = {}
        for uid, records in runtime.call('analysis.results')['elements'].items():
            values = {r['code']: r['value'] for r in records}
            if uid in refs and 'sel_is_ka' in values:
                found[refs[uid]] = (values['sel_is_ka'], values['sel_method'])
        return found

    before = limits()
    assert before and not any('table' in method for _is, method in before.values())
    # A2-Q1 is fed through one of A1-Q2 to A1-Q4
    items = {'A2-Q1': ('MCB - Legrand DX3', '32A, C Curve')}
    items.update({'A1-Q%d' % number: ('MCCB - Legrand DPX3', '100A, TM, DPX3 160') for number in (2, 3, 4)})
    for element in elements_of(runtime, ('element_circuitbreaker',)):
        ref = runtime.call('drawing.element', {'uid': element['uid']})['fields']['ref']
        if ref in items:
            category, item = items[ref]
            runtime.call('library.apply', {'uid': element['uid'], 'category': category, 'item': item})
    after = limits()
    assert after['A2-Q1'] == (4, 'Maker selectivity table, Legrand F01591EN/02, 400 V selectivity table used at 415 V')
    path = str(tmp_path / 'saved.gepro')
    runtime.call('project.save_as', {'path': path})
    runtime.call('project.open', {'path': path})
    assert limits() == after


def test_coordination_hv_side_marker(runtime):
    """With protection at a higher voltage, an LV node fed by a Dyn
    transformer adds its L-G currents seen on the HV side (C10): the referred
    current times 1/sqrt(3). The share comes from the analysed copy."""
    runtime.call('project.open', {'path': SAMPLE})
    elements = [e for sheet in runtime.call('project.state')['sheets']
                for e in runtime.call('drawing.sheet', {'sheet': sheet['uid']})['elements']]
    devices = [e['uid'] for e in elements if e['code'] in constants.PROTECTION_ELEMENT_CODES]
    job = runtime.call('analysis.start', {})['job']
    assert wait_job(runtime, job)['status'] == 'finished'
    found = False
    for node in runtime.call('analysis.results')['nodes']:
        data = runtime.call('protection.coordination', {'uids': devices + [node['key']]})
        items = {i['role']: i for i in data['graphs']['line']['items'] if i['uid'] == node['key']}
        if 'fault-lg-hv-max' in items:
            found = True
            ratio = items['fault-lg-hv-max']['model']['xval'][0]/items['fault-lg-max']['model']['xval'][0]
            assert ratio == pytest.approx(3**-0.5)
            break
    assert found


def test_coordination_refers_curves_to_the_highest_voltage(runtime):
    """Curves of a selection with several voltage levels are referred to the
    highest voltage (legacy ProtectionViewDialog). Analysis runs on copies, so the
    service finds the element voltages itself, before or after an analysis."""
    runtime.call('project.open', {'path': SAMPLE})
    all_elements = [e for sheet in runtime.call('project.state')['sheets']
                    for e in runtime.call('drawing.sheet', {'sheet': sheet['uid']})['elements']]
    uids = [e['uid'] for e in all_elements]
    data = runtime.call('protection.coordination', {'uids': uids})

    project = legacy_project(SAMPLE)
    coordination.refresh_voltages(project)
    elements = [e for drawing_model in project.drawing_models for e in drawing_model.elements]
    voltages = [coordination.element_voltage(e) for e in elements]
    codes = constants.PROTECTION_ELEMENT_CODES + constants.DAMAGE_ELEMENT_CODES
    assert {v for e, v in zip(elements, voltages) if e.code in codes} == {0.415, 11.0}
    expected = coordination.project_dataset(project, elements)
    for name, graph in expected.items():
        assert [item['model'] for item in data['graphs'][name]['items']] == \
            dto.json_safe([item['model'] for item in graph['items']])

    # An LV breaker curve alone is unscaled; with the 11 kV elements it is scaled by 0.415/11
    index = next(i for i, (e, v) in enumerate(zip(elements, voltages))
                 if e.code == 'element_circuitbreaker' and v == 0.415 and e.line_protection_model)
    uid = uids[index]
    alone = _first_x(runtime.call('protection.coordination', {'uids': [uid]}), uid, 'pcurve_l')
    assert _first_x(data, uid, 'pcurve_l') == pytest.approx(alone*0.415/11)

    # Curves unchanged after an analysis (results stay in the analysis copy);
    # the single disconnection time line becomes one line per circuit limit (ADR 0037)
    # and the selectivity limits Is are added (ADR 0059)
    job = runtime.call('analysis.start', {})['job']
    assert wait_job(runtime, job)['status'] == 'finished'
    after = runtime.call('protection.coordination', {'uids': uids})['graphs']

    def without_limits(graphs):
        return {name: [item for item in graph['items'] if item['role'] not in ('limit', 'selectivity-limit')]
                for name, graph in graphs.items()}

    assert without_limits(after) == without_limits(data['graphs'])
    limits = sorted({item['model']['yval'][0] for item in after['line']['items'] if item['role'] == 'limit'})
    assert limits == [0.4, 5]
    assert all(item['model']['title'].startswith('Disc. time limit ')
               for item in after['line']['items'] if item['role'] == 'limit')

    # A parameter change keeps the voltage base; a voltage change moves it
    tab = next(t for t in data['tabs'] if t['uid'] == uid and t['curve'] == 'pcurve_l')
    field = next(f for f in tab['parameters']['fields'] if f['type'] == 'float' and f['enabled'] and f['editable'])
    runtime.call('protection.set_parameters', {'uid': uid, 'curve': 'pcurve_l',
                                               'parameters': {field['code']: '%s' % (tab['parameters']['values'][field['code']]*2 + 0.01)}})
    alone = _first_x(runtime.call('protection.coordination', {'uids': [uid]}), uid, 'pcurve_l')
    assert _first_x(runtime.call('protection.coordination', {'uids': uids}), uid, 'pcurve_l') == \
        pytest.approx(alone*0.415/11)
    grid = next(e['uid'] for e in all_elements if e['code'] == 'element_grid')
    runtime.call('drawing.set_fields', {'uids': [grid], 'values': {'vn_kv': 22}})
    trafo = next(e['uid'] for e in all_elements if e['code'] == 'element_transformer')
    runtime.call('drawing.set_fields', {'uids': [trafo], 'values': {'vn_hv_kv': 22}})
    assert _first_x(runtime.call('protection.coordination', {'uids': uids}), uid, 'pcurve_l') == \
        pytest.approx(alone*0.415/22)


def test_coordination_parameter_change_redraws_and_applies_defaults(runtime):
    runtime.call('project.open', {'path': MULTISHEET})
    breaker = elements_of(runtime, ('element_circuitbreaker',))[0]['uid']
    before = runtime.call('protection.coordination', {'uids': [breaker]})
    tab = next(t for t in before['tabs'] if t['curve'] == 'pcurve_l')
    field = next(f for f in tab['parameters']['fields'] if f['type'] == 'float' and f['enabled'] and f['editable'])
    value = tab['parameters']['values'][field['code']] * 2 + 0.01
    runtime.call('protection.set_parameters', {'uid': breaker, 'curve': 'pcurve_l',
                                               'parameters': {field['code']: '%s' % value}})
    after = runtime.call('protection.coordination', {'uids': [breaker]})
    tab_after = next(t for t in after['tabs'] if t['curve'] == 'pcurve_l')
    assert tab_after['parameters']['values'][field['code']] != tab['parameters']['values'][field['code']]
    assert after['graphs']['line']['items'][0]['model'] != before['graphs']['line']['items'][0]['model']


@pytest.mark.parametrize('order', [('curve_l', 'tr_i2t'), ('tr_i2t', 'curve_l')])
def test_curve_parameters_do_not_depend_on_their_order(runtime, order):
    # The choice of the curve type sets Tr i2t to its default (16 s), which must not replace a given value
    runtime.call('project.open', {'path': SAMPLE})
    breaker = elements_of(runtime, ('element_circuitbreaker',))[0]['uid']
    runtime.call('drawing.set_fields', {'uids': [breaker], 'values': {'prot_curve_type': 'Microprocessor'}})

    def change(parameters):
        runtime.call('protection.set_parameters', {'uid': breaker, 'curve': 'pcurve_l', 'parameters': parameters})
        return runtime.call('protection.curve_field', {'uid': breaker, 'curve': 'pcurve_l'})['parameters']['values']

    assert change({'curve_l': 'I2T'})['tr_i2t'] == 16
    values = {'curve_l': 'I2T', 'tr_i2t': 10}
    assert change({code: values[code] for code in order})['tr_i2t'] == 10


def test_choosing_the_stored_curve_type_again_keeps_its_parameters(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    breaker = elements_of(runtime, ('element_circuitbreaker',))[0]['uid']
    runtime.call('drawing.set_fields', {'uids': [breaker], 'values': {'prot_curve_type': 'Microprocessor'}})
    for parameters in ({'curve_l': 'I2T', 'tr_i2t': 10}, {'curve_l': 'I2T'}):
        runtime.call('protection.set_parameters', {'uid': breaker, 'curve': 'pcurve_l', 'parameters': parameters})
    values = runtime.call('protection.curve_field', {'uid': breaker, 'curve': 'pcurve_l'})['parameters']['values']
    assert values['tr_i2t'] == 10


def test_unknown_curve_parameter_is_refused(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    breaker = elements_of(runtime, ('element_circuitbreaker',))[0]['uid']
    with pytest.raises(ServiceError, match="Unknown field 'no_such'") as error:
        runtime.call('protection.set_parameters', {'uid': breaker, 'curve': 'pcurve_l', 'parameters': {'no_such': 1}})
    assert error.value.field == 'parameters.no_such'


def test_curve_field_tells_which_parameters_a_choice_hides(runtime):
    # The curve dialog leaves these out before the choice is applied. A hidden parameter is refused
    runtime.call('project.open', {'path': SAMPLE})
    breaker = elements_of(runtime, ('element_circuitbreaker',))[0]['uid']
    runtime.call('drawing.set_fields', {'uids': [breaker], 'values': {'prot_curve_type': 'Microprocessor'}})
    detail = runtime.call('protection.curve_field', {'uid': breaker, 'curve': 'pcurve_l'})['parameters']
    hidden = {(item['code'], item['value']): item['fields'] for item in detail['hidden']}
    assert 'tr_i2t' not in hidden['curve_l', 'I2T']
    assert 'tr_i2t' in hidden['curve_l', 'IEC_V_INV']
    assert 'i_i' in hidden['i_i_on', False] and not hidden['i_i_on', True]

    for (code, choice), fields in hidden.items():
        runtime.call('protection.set_parameters', {'uid': breaker, 'curve': 'pcurve_l', 'parameters': {code: choice}})
        schema = runtime.call('protection.curve_field', {'uid': breaker, 'curve': 'pcurve_l'})['parameters']['fields']
        enabled = {field['code'] for field in schema if field['enabled']}
        assert enabled.isdisjoint(fields)


def test_export_settings_spreadsheet(runtime, tmp_path):
    import pandas as pd
    runtime.call('project.open', {'path': SAMPLE})
    uids = [e['uid'] for e in elements_of(runtime)]
    result = runtime.call('protection.export_settings', {'uids': uids, 'path': str(tmp_path / 'settings')})
    assert result['written'] and result['path'].endswith('settings.xlsx')
    table = pd.read_excel(result['path'])
    tabs = runtime.call('protection.coordination', {'uids': uids})['tabs']
    assert list(table.columns[:3]) == ['REF', 'DESCRIPTION', 'UNIT']
    assert list(table.columns[3:]) == [tab['title'] for tab in tabs]
    loads = [e['uid'] for e in elements_of(runtime, ('element_load',))]
    nothing = runtime.call('protection.export_settings', {'uids': loads, 'path': str(tmp_path / 'none.xlsx')})
    assert not nothing['written'] and not os.path.exists(nothing['path'])


def test_curve_field_and_curve_file(runtime, tmp_path):
    runtime.call('project.open', {'path': MULTISHEET})
    breakers = elements_of(runtime, ('element_circuitbreaker',))
    uid = breakers[0]['uid']
    detail = runtime.call('protection.curve_field', {'uid': uid, 'curve': 'pcurve_l'})
    assert detail['value']['type'] == 'protection' and detail['parameters']['fields']
    assert not detail['loadable']   # not a custom breaker: the curve follows the trip unit
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'custom': True}})
    assert runtime.call('protection.curve_field', {'uid': uid, 'curve': 'pcurve_l'})['loadable']

    good = tmp_path / 'curve.json'
    good.write_text(json.dumps(breakers[1]['fields']['pcurve_l']), encoding='utf-8')
    runtime.call('protection.load_curve_file', {'uid': uid, 'curve': 'pcurve_l', 'path': str(good)})
    loaded = runtime.call('drawing.element', {'uid': uid})['fields']['pcurve_l']
    source = breakers[1]['fields']['pcurve_l']
    # The element redraws the graph with its own reference
    assert {k: loaded[k] for k in ('type', 'parameters', 'data')} == {k: source[k] for k in ('type', 'parameters', 'data')}

    bad = tmp_path / 'bad.json'
    bad.write_text(json.dumps({'type': 'damage', 'parameters': {}, 'data': {}, 'graph_model': []}), encoding='utf-8')
    error = error_of(runtime.call, 'protection.load_curve_file', {'uid': uid, 'curve': 'pcurve_l', 'path': str(bad)})
    assert error.code == 'VALIDATION_ERROR' and 'Wrong data file' in error.message
    broken = tmp_path / 'broken.json'
    broken.write_text('{not json', encoding='utf-8')
    assert error_of(runtime.call, 'protection.load_curve_file',
                    {'uid': uid, 'curve': 'pcurve_l', 'path': str(broken)}).code == 'FILE_ERROR'


def test_curve_field_shows_the_let_through_data(runtime, tmp_path):
    # ADR 0059: a curve file with a let_through block; the dialog gets its
    # facts and the graphs of the charts for the breaker's rating
    runtime.call('project.open', {'path': MULTISHEET})
    breakers = elements_of(runtime, ('element_circuitbreaker',))
    uid = breakers[0]['uid']
    assert runtime.call('protection.curve_field', {'uid': uid, 'curve': 'pcurve_l'})['let_through'] is None
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'custom': True}})
    rating = runtime.call('drawing.element', {'uid': uid})['fields']['In']
    data = dict(breakers[0]['fields']['pcurve_l'])
    data['let_through'] = {'version': 1, 'source': 'Test catalogue, page 1', 'limiting': True, 'icw': None,
                           'ii_min': None,
                           'charts': [{'in_a': [rating], 'un_kv': [0.38, 0.415],
                                       'i2t': [[1, 1e4], [10, 1e5]], 'ipk': [[1, 1.2], [10, 6.0]]},
                                      {'in_a': [rating + 1], 'un_kv': 0.415, 'i2t': [[1, 2e4]]}]}
    path = tmp_path / 'lt.json'
    path.write_text(json.dumps(data), encoding='utf-8')
    runtime.call('protection.load_curve_file', {'uid': uid, 'curve': 'pcurve_l', 'path': str(path)})
    view = runtime.call('protection.curve_field', {'uid': uid, 'curve': 'pcurve_l'})['let_through']
    rows = {row['label']: row['value'] for row in view['rows']}
    assert rows['Source'] == 'Test catalogue, page 1' and rows['Current limiting'] == 'Yes'
    assert rows['Ii min'] == 'From the trip curve' and rows['Icw'] == '-'
    # Only the chart for the breaker's rating is drawn, in A and A2s, with
    # the prospective reference line (ADR 0059 addendum A1)
    energy = view['graphs']['energy']['items']
    assert [item['role'] for item in energy] == ['let-through', 'prospective']
    assert energy[0]['model']['title'].startswith('I²t 380-415 V')
    assert energy[0]['model']['xval'] == [1000, 10000] and energy[0]['model']['yval'] == [1e4, 1e5]
    assert view['graphs']['peak']['items'][0]['model']['yval'] == [1200, 6000]
    assert view['graphs']['energy']['axes']['y']['unit'] == 'A²s'


def test_curve_field_uses_the_grid_frequency_of_the_project(runtime, monkeypatch):
    # A pre-arcing I2t derived from a cut-off chart depends on it (backlog C74)
    from modern.backend.services import protection
    seen = []
    monkeypatch.setattr(protection, 'let_through_view', lambda element, un_kv, hz: seen.append(hz))
    runtime.call('project.open', {'path': MULTISHEET})
    uid = elements_of(runtime, ('element_circuitbreaker',))[0]['uid']
    for hz in (50, 60):
        runtime.call('project.set_settings', {'values': {'Simulation': {'grid_frequency': hz}}})
        runtime.call('protection.curve_field', {'uid': uid, 'curve': 'pcurve_l'})
    assert seen == [50, 60]


# -- A10-A12: settings ------------------------------------------------------------------------

def test_project_settings_pages_and_one_entry(runtime):
    pages = runtime.call('project.settings')['pages']
    assert list(pages) == ['Information', 'Simulation', 'Earthing', 'Rules Check']
    result = runtime.call('project.set_settings', {'values': {'Information': {'project_name': 'PLANT'},
                                                              'Rules Check': {'max_disc_time': '0.4*10'}}})
    assert result['label'] == 'Update project settings'
    assert runtime.call('history.state')['undo_count'] == 1
    values = runtime.call('project.settings')['pages']
    assert values['Information']['values']['project_name'] == 'PLANT'
    assert values['Rules Check']['values']['max_disc_time'] == 4
    # B19: project-wide title fields appear in every sheet's title block
    runtime.call('project.set_settings', {'values': {'Information': {'drawing_field_dept': 'DEPT-B19'}}})
    scene = runtime.call('drawing.scene', {'sheet': first_sheet(runtime)})
    assert 'DEPT-B19' in json.dumps(scene)


def test_font_settings_fall_back_and_apply(tmp_path, monkeypatch):
    from gelectrical.core import style
    from modern.backend.services import settings as settings_service
    for name in [name for name in vars(style) if name.isupper()]:
        monkeypatch.setattr(style, name, getattr(style, name))
    assert settings_service.font_str_parse('DejaVu Sans Bold 10') == ('dejavu sans', 10)
    assert settings_service.font_str_parse('osifont 7') == ('osifont', 7)
    monkeypatch.setattr(settings_service, 'installed_font_families', lambda: {'dejavu sans'})
    store = settings_service.SettingsStore(str(tmp_path), persist=False, apply_style=True)
    store.update({'Interface': {'drawing_font': 'DejaVu Sans 8', 'report_font': 'Nonexistent Font 11'}})
    assert style.SCHEM_FONT_FACE == 'dejavu sans' and style.SCHEM_FONT_SIZE == 8
    assert style.REPORT_FONT_FACE == 'monospace' and style.REPORT_FONT_SIZE == 11
    warned = {w['code'] for w in store.font_warnings}
    assert 'report_font' in warned and 'drawing_font' not in warned
    assert store.values['Interface']['report_font']['value'] == 'Nonexistent Font 11'   # stored value kept


def test_tooltips_and_messages_are_plain_text():
    fields = {'f': {'type': 'str', 'caption': 'F', 'unit': '', 'value': '', 'tooltip': 'Uses <b>time</b> &amp; load',
                    'click_to_edit_message': '<i>&lt;multiple values&gt;</i>'}}
    schema = dto.fields_schema(fields)[0]
    assert schema['tooltip'] == 'Uses time & load'
    assert schema['click_to_edit_message'] == '<multiple values>'


def test_coordination_bool_parameter_takes_true_and_false(runtime):
    # Boolean protection parameters (i2t_on, i_i_on) have the selection list
    # [True, False]; the inspector shows a selector and sends a boolean
    runtime.call('project.open', {'path': SAMPLE})
    breaker = elements_of(runtime, ('element_circuitbreaker',))[0]['uid']
    runtime.call('drawing.set_fields', {'uids': [breaker], 'values': {'prot_curve_type': 'Microprocessor'}})

    def tab():
        data = runtime.call('protection.coordination', {'uids': [breaker]})
        return next(t for t in data['tabs'] if t['curve'] == 'pcurve_l')

    fields = {f['code']: f for f in tab()['parameters']['fields']}
    assert fields['i2t_on']['type'] == 'bool' and fields['i2t_on']['selection_list'] == [True, False]
    for value in (True, False):
        runtime.call('protection.set_parameters', {'uid': breaker, 'curve': 'pcurve_l',
                                                   'parameters': {'i2t_on': value}})
        assert tab()['parameters']['values']['i2t_on'] is value
