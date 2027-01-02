"""Line data of ADR 0056: the temperature of the R values of the generic
line, its defaults, the armour return of the IS 7098-2 library cables and
the multicore cable of custom geometry."""

import math

import pytest

from gelectrical.core import constants, fields, standards
from gelectrical.core.database import load_database, validate_database_item
from gelectrical.elementmodel import registry
from gelectrical.elementmodel import line as lines
from gelectrical.elementmodel.line import BUS_TRUNKING_DEFAULTS, GENERIC_LINE_DEFAULTS
from gelectrical.persistence import migrations

from .helpers import pandapower_values

UG_MULTICORE = 'UG cable - \n3 phase multicore with armour'
K_AL_90 = (228 + 90)/(228 + 20)  # R(90 degC)/R(20 degC), aluminium


def new(code, **values):
    element = registry.ELEMENT_MODELS[code](project_settings=fields.new_project_settings())
    for key, value in values.items():
        element.set_text_field_value(key, value)
    return element


def library_line(name, category='MV cable - IS 7098-2, in ground'):
    line = new('element_line')
    item = load_database(line.database_path)[category][name]
    for key, value in validate_database_item(line.fields, item, line.database_path).items():
        line.set_text_field_value(key, value)
    return line


# Temperature of the R values

def test_short_circuit_resistances_are_brought_to_20_degc():
    line = new('element_line', conductor_material='Aluminium', r_temp_degree=90,
               r_ohm_per_km=0.211, r0n_ohm_per_km=1.0, r0g_ohm_per_km=3.0)
    r = line.sc_resistances()
    assert r['r'] == pytest.approx(0.211/K_AL_90)
    assert r['r0n'] == pytest.approx(1.0/K_AL_90)
    assert r['r0g'] == pytest.approx(3.0/K_AL_90)
    # Load flow keeps the entered values (operating temperature)
    model = pandapower_values(line, constants.POWER_MODEL_POWERFLOW)
    assert model['r_ohm_per_km'] == 0.211
    model = pandapower_values(line, constants.POWER_MODEL_LINEFAULT)
    assert model['r_ohm_per_km'] == pytest.approx(0.211/K_AL_90)


def test_resistances_given_at_20_degc_are_used_as_entered():
    line = new('element_line', r_temp_degree=20, r_ohm_per_km=0.1, r0g_ohm_per_km=0.4)
    assert line.sc_resistances() == {'r': 0.1, 'r0n': line.fields['r0n_ohm_per_km']['value'], 'r0g': 0.4}


def test_copper_uses_its_own_temperature_coefficient():
    line = new('element_line', conductor_material='Copper', r_temp_degree=90, r_ohm_per_km=0.1)
    assert line.sc_resistances()['r'] == pytest.approx(0.1*(234.5 + 20)/(234.5 + 90))


def test_generic_line_and_bus_trunking_have_the_field():
    # Bus trunking has it too (catalogue R at 40 degC, ADR 0063); the
    # computed cables give 20 degC values
    for code in ('element_line', 'element_line_bus'):
        assert 'r_temp_degree' in new(code).fields
    for code in ('element_line_cable', 'element_line_custom'):
        assert 'r_temp_degree' not in new(code).fields


# Bus trunking: temperature of the R values and defaults (ADR 0063)

K_AL_40 = (228 + 40)/(228 + 20)  # R(40 degC)/R(20 degC), aluminium


def test_bus_trunking_resistances_are_brought_to_20_degc():
    bus = new('element_line_bus', conductor_material='Aluminium', r_temp_degree=40, width_mm=0, height_mm=0,
              r_ohm_per_km=0.084, r_n_ohm_per_km=0.077, r_pe_ohm_per_km=0.125)
    r = bus.sc_resistances()
    assert r['r'] == pytest.approx(0.084/K_AL_40)
    assert r['r0n'] == pytest.approx(round(0.084 + 3*0.077, 3)/K_AL_40)
    assert r['r0g'] == pytest.approx(round(0.084 + 3*0.125, 3)/K_AL_40)
    # The loop of the maximum case is the 20 degC loop
    z = bus.loop_impedance('max')
    assert z.real == pytest.approx((2*0.084 + 0.084 + 3*0.125)/3/K_AL_40*bus.fields['length_km']['value'], rel=1e-3)
    # Load flow keeps the catalogue values
    model = pandapower_values(bus, constants.POWER_MODEL_POWERFLOW)
    assert model['r_ohm_per_km'] == 0.084


def test_bus_trunking_earth_return_converts_only_the_conductor():
    bus = new('element_line_bus', r_temp_degree=40, width_mm=130, height_mm=130, return_conductor='Not connected')
    r_1 = bus.fields['r_ohm_per_km']['value']
    earth = bus.fields['r0g_ohm_per_km']['value'] - r_1
    assert bus.sc_resistances()['r0g'] == pytest.approx(r_1/K_AL_40 + earth)


def test_bus_trunking_at_20_degc_is_used_as_entered():
    bus = new('element_line_bus', r_temp_degree=20, r_ohm_per_km=0.1, r_pe_ohm_per_km=0.2, width_mm=130,
              height_mm=130, return_conductor='Connected at source end only')
    r = bus.sc_resistances()
    assert r == {'r': 0.1, 'r0n': bus.fields['r0n_ohm_per_km']['value'], 'r0g': bus.fields['r0g_ohm_per_km']['value']}
    assert bus.metallic_values[0] == 0.1


def test_new_bus_trunking_is_the_library_item():
    bus = new('element_line_bus')
    item = load_database(bus.database_path)['Al - Legrand SCP (PE1)']['630A, Al, SCP']
    values = validate_database_item(bus.fields, item, bus.database_path)
    for code, value in BUS_TRUNKING_DEFAULTS.items():
        assert bus.fields[code]['value'] == value, code
        if code not in ('width_mm', 'height_mm'):
            assert values[code] == value, code
    # 50 x 100 mm: the protective conductor choice shows
    assert bus.has_dimensions() and bus.fields['return_conductor']['status_enable']


def test_bus_trunking_library_items_give_material_and_temperature():
    bus = new('element_line_bus')
    for category, items in load_database(bus.database_path).items():
        for name, item in items.items():
            values = validate_database_item(bus.fields, item, bus.database_path)
            assert values['r_temp_degree'] == 40, name
            assert values['conductor_material'] == ('Aluminium' if ', Al, ' in name else 'Copper'), name


@pytest.mark.parametrize('code', sorted(migrations.ELEMENT_V0_VALUES))
def test_old_elements_load_with_their_earlier_defaults(code):
    # An element stored before a field existed gets the value it meant then
    element = new(code)
    model = element.get_model()
    for field in migrations.ELEMENT_V0_VALUES[code]:
        model['fields'].pop(field)
    loaded = new(code)
    loaded.set_model(_migrated_element(model))
    for field, (value, _type) in migrations.ELEMENT_V0_VALUES[code].items():
        assert loaded.fields[field]['value'] == value, field


def _old_library_bus_trunking(**changes):
    """A bus trunking as an earlier version stored the library item
    400A, Cu, MR: no temperature field, the hidden material Copper"""
    bus = new('element_line_bus')
    item = load_database(bus.database_path)['Cu - Legrand MR']['400A, Cu, MR']
    for key, value in validate_database_item(bus.fields, item, bus.database_path).items():
        bus.set_text_field_value(key, value)
    for key, value in changes.items():
        bus.set_text_field_value(key, value)
    model = bus.get_model()
    model['fields'].pop('r_temp_degree')
    model['fields']['conductor_material']['value'] = 'Aluminium'
    return model


def test_stored_library_bus_trunking_takes_the_catalogue_temperature():
    # Owner 2026-12-21: library values are 40 degC values, converted when
    # calculated (as the A2XFY cables, ADR 0056)
    fields = _migrated_element(_old_library_bus_trunking())['fields']
    assert fields['r_temp_degree']['value'] == 40
    assert fields['conductor_material']['value'] == 'Copper'
    assert fields['r_ohm_per_km']['value'] == 0.129


def test_edited_bus_trunking_keeps_20_degc():
    fields = _migrated_element(_old_library_bus_trunking(r_ohm_per_km=0.2))['fields']
    assert fields['r_temp_degree']['value'] == 20
    assert fields['conductor_material']['value'] == 'Aluminium'


def test_stored_elements_keep_their_values():
    for code in migrations.ELEMENT_V0_VALUES:
        model = new(code).get_model()
        assert _migrated_element(model)['fields'] == model['fields'], code


def _migrated_element(model):
    pages = {'proj_drawing_page_0': [{}, {'elements': [model]}]}
    return migrations.migrate_element_defaults(pages)['proj_drawing_page_0'][1]['elements'][0]


# Defaults of a new generic line

def test_new_generic_line_is_the_library_cable():
    line = new('element_line')
    library = library_line('185sq.mm, 3C, A2XFY, 11kV')
    for code, value in GENERIC_LINE_DEFAULTS.items():
        assert line.fields[code]['value'] == value, code
        assert library.fields[code]['value'] == value, code


def test_new_generic_line_is_physical():
    line = new('element_line')
    r = line.sc_resistances()
    # A real return conductor: R0g above R, X0 not below X
    assert r['r0g'] > r['r']
    assert line.fields['x0g_ohm_per_km']['value'] >= line.fields['x_ohm_per_km']['value']
    # Ratings of an 185 sq.mm aluminium XLPE conductor and its armour
    assert line.fields['phase_sc_current_rating']['value'] == pytest.approx(94*185/1000, rel=0.01)
    assert line.fields['endtemp_degree']['value'] == 250
    assert line.has_return_data()
    assert line.return_path_section(50, 100).kind == 'coupled'


def _migrated(model):
    """``model`` of one element through migrate_line_data, as a project page"""
    pages = {'proj_drawing_page_0.json': ['DrawingModel', {'elements': [model]}]}
    return migrations.migrate_line_data(pages)['proj_drawing_page_0.json'][1]['elements'][0]


def test_old_generic_line_loads_with_its_earlier_values():
    # A line stored before ADR 0056 lacks the new fields: the migration gives
    # them the values they meant then, so that its results do not change
    line = new('element_line', r_ohm_per_km=0.3, r0g_ohm_per_km=0.9)
    model = line.get_model()
    for code in migrations.LINE_V0_VALUES:
        if code not in ('r_ohm_per_km', 'r0g_ohm_per_km'):
            model['fields'].pop(code, None)
    loaded = new('element_line')
    loaded.set_model(_migrated(model))
    for code, (value, _type) in migrations.LINE_V0_VALUES.items():
        if code not in ('r_ohm_per_km', 'r0g_ohm_per_km'):
            assert loaded.fields[code]['value'] == value, code
    assert loaded.sc_resistances()['r'] == 0.3
    assert not loaded.has_return_data()


def test_migration_corrects_the_old_library_armour_return():
    # A line holding 3x185 A2XFY, 11 kV as the library gave it before
    old = {'designation': '3x185 A2XFY, 11kV', 'r_ohm_per_km': 0.211, 'r0n_ohm_per_km': 1.1415,
           'r0g_ohm_per_km': 1.1415, 'cpe_sc_current_rating': 10.72, 'c_nf_per_km': 260.0,
           'return_distance_mm': 34.42}
    line = new('element_line', **old)
    model = line.get_model()
    for code in ('r_temp_degree', 'conductor_material', 'insulation_material', 'working_temp_degree',
                 'endtemp_degree', 'c0n_nf_per_km', 'c0g_nf_per_km'):
        model['fields'].pop(code)
    loaded = new('element_line')
    loaded.set_model(_migrated(model))
    library = library_line('185sq.mm, 3C, A2XFY, 11kV')
    for code in ('r0n_ohm_per_km', 'r0g_ohm_per_km', 'cpe_sc_current_rating', 'r_temp_degree',
                 'working_temp_degree', 'endtemp_degree', 'c0n_nf_per_km', 'c0g_nf_per_km',
                 'conductor_material', 'insulation_material'):
        assert loaded.fields[code]['value'] == library.fields[code]['value'], code


def test_migration_keeps_edited_and_current_lines():
    # Values edited by the user are not library values: only missing fields
    # are added. A current line is unchanged.
    edited = new('element_line', designation='3x185 A2XFY, 11kV', r_ohm_per_km=0.211,
                 r0n_ohm_per_km=1.2, r0g_ohm_per_km=1.2, cpe_sc_current_rating=10.72)
    model = edited.get_model()
    model['fields'].pop('r_temp_degree')
    migrated = _migrated(model)
    assert migrated['fields']['r0g_ohm_per_km']['value'] == 1.2
    assert migrated['fields']['r_temp_degree']['value'] == 20
    current = library_line('185sq.mm, 3C, A2XFY, 11kV').get_model()
    assert _migrated(current) == current


def test_stored_generic_line_keeps_its_values():
    line = new('element_line', r_temp_degree=20, return_distance_mm=0, r_ohm_per_km=0.3)
    loaded = new('element_line')
    loaded.set_model(line.get_model())
    assert loaded.fields['r_temp_degree']['value'] == 20
    assert loaded.fields['return_distance_mm']['value'] == 0
    assert loaded.fields['r_ohm_per_km']['value'] == 0.3


# IS 7098-2 library cables (A2XFY): steel armour return

def _a2xfy_items():
    line = new('element_line')
    data = load_database(line.database_path)
    return [(category, name) for category, items in data.items() for name in items if 'A2XFY' in name]


def test_library_armour_return_counts_three_times():
    # Z0 = Z1 + 3*Z_armour: the armour (1.1 x DC resistance of the steel
    # strip, 20 degC) found from R0g at 20 degC equals the one found from the
    # armour rating (k 46.55, steel 80 to 200 degC)
    items = _a2xfy_items()
    assert len(items) == 54
    for category, name in items:
        line = library_line(name, category)
        r = line.sc_resistances()
        r_armour = (r['r0g'] - r['r'])/3
        area = line.fields['cpe_sc_current_rating']['value']*1000/46.55
        assert r_armour == pytest.approx(1.1*138/area, rel=0.01), name
        assert line.fields['r_temp_degree']['value'] == 90
        assert line.fields['c0g_nf_per_km']['value'] == line.fields['c_nf_per_km']['value']


def test_library_cable_matches_the_custom_geometry_cable():
    # 3x185 A2XFY, 11 kV: strip armour 0.8 mm at a mean diameter of 68.84 mm
    library = library_line('185sq.mm, 3C, A2XFY, 11kV')
    custom = new('element_line_custom', laying_type=UG_MULTICORE, conductor_material='Aluminium',
                 conductor_cross_section=185, dims_dia=15.8, dims_d1=0.029, dims_d2=0.06884,
                 armour_material='Steel', armour_cross_section=math.pi*68.84*0.8,
                 working_temp_degree=90, endtemp_degree=250, insulation_material='XLPE/EPR')
    lib_r, cus_r = library.sc_resistances(), custom.sc_resistances()
    assert lib_r['r'] == pytest.approx(cus_r['r'], rel=0.05)
    assert lib_r['r0g'] - lib_r['r'] == pytest.approx(cus_r['r0g'] - cus_r['r'], rel=0.01)
    assert library.fields['cpe_sc_current_rating']['value'] == pytest.approx(
        custom.fields['cpe_sc_current_rating']['value'], rel=0.01)


def test_library_items_set_temperatures_and_materials():
    line = new('element_line')
    data = load_database(line.database_path)
    for category, items in data.items():
        for name, item in items.items():
            values = validate_database_item(line.fields, item, line.database_path)
            assert values['r_temp_degree'] in (20, 90), name
            assert values['endtemp_degree'] in (160, 200, 250), name
            assert values['conductor_material'] in ('Aluminium', 'Copper'), name
            assert values['insulation_material'] in ('PVC', 'XLPE/EPR', 'Air'), name


# Multicore cable of custom geometry (type 6)

def test_multicore_cable_capacitance_is_between_conductor_and_core_screen():
    line = new('element_line_custom', laying_type=UG_MULTICORE, dims_dia=15.8, dims_d1=0.029,
               screen_dia=28.9, insulation_material='XLPE/EPR')
    eps_0 = 8.8541878128e-12
    expected = 2.5*2*math.pi*eps_0/math.log(28.9/15.8)*1e12
    assert line.fields['c_nf_per_km']['value'] == pytest.approx(expected, abs=0.001)
    assert 200 < line.fields['c_nf_per_km']['value'] < 300
    assert line.fields['screen_dia']['status_enable']
    assert line.fields['insulation_material']['status_enable']
    # PVC has a higher permittivity
    line.set_text_field_value('insulation_material', 'PVC')
    assert line.fields['c_nf_per_km']['value'] == pytest.approx(expected*8.0/2.5, abs=0.001)


def test_multicore_cable_armour_rating_follows_the_insulation():
    line = new('element_line_custom', laying_type=UG_MULTICORE, armour_material='Steel',
               armour_cross_section=100, insulation_material='XLPE/EPR')
    k_xlpe = line.conductor_k_value('Steel', 80, 200)
    assert line.fields['cpe_sc_current_rating']['value'] == pytest.approx(k_xlpe*100/1000, abs=0.001)
    line.set_text_field_value('insulation_material', 'PVC')
    k_pvc = line.conductor_k_value('Steel', 60, 200)
    assert line.fields['cpe_sc_current_rating']['value'] == pytest.approx(k_pvc*100/1000, abs=0.001)


def test_insulation_is_shown_only_for_the_multicore_cable():
    line = new('element_line_custom')
    assert not line.fields['insulation_material']['status_enable']
    line.set_text_field_value('laying_type', UG_MULTICORE)
    assert line.fields['insulation_material']['status_enable']
    line.set_text_field_value('laying_type', 'UG cable - \n1 core with screen\nTrefoil')
    assert not line.fields['insulation_material']['status_enable']
    assert line.fields['screen_dia']['status_enable']


# Neutral as protective conductor (PEN) on bus trunking and the generic line (backlog C79)

F, RHO = 50, 100


def _pen_trunking(**values):
    base = dict(r_ohm_per_km=0.084, x_ohm_per_km=0.023, r_n_ohm_per_km=0.077, x_n_ohm_per_km=0.02,
                r_pe_ohm_per_km=0.125, x_p_pe_ohm_per_km=0.1, length_km=0.1, r_temp_degree=20,
                width_mm=0, height_mm=0, cpe=constants.LINE_CPE_PEN)
    return new('element_line_bus', **{**base, **values})


def test_bus_trunking_pen_returns_through_the_neutral():
    bus = _pen_trunking()
    assert bus.has_pen() and bus.return_bonding() == 'both'
    # The earth fault loop is the phase and the neutral: Z1 + Zn
    assert bus.loop_impedance() == pytest.approx(complex(0.084 + 0.077, 0.023 + 0.02)*0.1, rel=1e-9)
    assert bus.fields['r0g_ohm_per_km']['value'] == bus.fields['r0n_ohm_per_km']['value']
    assert bus.fields['x0g_ohm_per_km']['value'] == bus.fields['x0n_ohm_per_km']['value']
    # The PE data and the connection choice do not apply
    for code in ('r_pe_ohm_per_km', 'x_p_pe_ohm_per_km', 'i_cw_pe', 'return_conductor'):
        assert not bus.fields[code]['status_enable'], code


@pytest.mark.parametrize('case', ['max', 'min'])
def test_bus_trunking_pen_with_dimensions_keeps_the_loop(case):
    bus = _pen_trunking(width_mm=130, height_mm=130, r_temp_degree=40)
    section = bus.return_path_section(F, RHO, case)
    assert section.kind == 'coupled'
    # abs: R0g is stored with 3 decimals
    assert section.z_loop == pytest.approx(bus.loop_impedance(case), abs=1e-4)
    k_t = 1 if case == 'max' else 1 + 0.004*(bus.fields['endtemp_degree']['value'] - 20)
    k_r = bus.resistance_temperature_factor()
    assert section.z_ss - section.z_cs == pytest.approx(complex(0.077/k_r*k_t, 0.02)*0.1)


def test_bus_trunking_pen_ignores_a_stored_open_end():
    # The choice is hidden with a PEN, so an earlier value must not count
    bus = _pen_trunking(width_mm=130, height_mm=130, return_conductor='Not connected')
    assert bus.return_bonding() == 'both' and not bus.earth_return()


def test_bus_trunking_pen_rating_follows_the_neutral_size():
    # Half-size neutral (Rn = 2*R): half the 1 s rating; a larger one is not rated above Icw
    assert _pen_trunking(i_cw=20, r_n_ohm_per_km=0.168).fields['cpe_sc_current_rating']['value'] == pytest.approx(10)
    assert _pen_trunking(i_cw=20).fields['cpe_sc_current_rating']['value'] == 20


def test_bus_trunking_back_to_pe_restores_the_values():
    bus, reference = _pen_trunking(i_cw_pe=12), _pen_trunking(i_cw_pe=12, cpe=constants.LINE_CPE_SEPARATE)
    bus.set_text_field_value('cpe', constants.LINE_CPE_SEPARATE)
    for code in ('r0g_ohm_per_km', 'x0g_ohm_per_km', 'cpe_sc_current_rating'):
        assert bus.fields[code]['value'] == reference.fields[code]['value']
    assert bus.fields['r_pe_ohm_per_km']['status_enable']


def _pen_line(**values):
    base = dict(r_ohm_per_km=0.2, x_ohm_per_km=0.08, r0n_ohm_per_km=0.8, x0n_ohm_per_km=0.32, r0g_ohm_per_km=2.0,
                x0g_ohm_per_km=0.5, c0n_nf_per_km=11, c0g_nf_per_km=22, r_temp_degree=20, length_km=0.5,
                return_distance_mm=0, cpe=constants.LINE_CPE_PEN)
    return new('element_line', **{**base, **values})


def test_generic_line_pen_uses_the_neutral_zero_sequence():
    line = _pen_line()
    assert line.has_pen() and line.fields['symbol']['value'] == 'PEN'
    assert line.earth_fault_z0() == pytest.approx((0.8, 0.32))
    model = pandapower_values(line, constants.POWER_MODEL_GROUNDFAULT)
    assert (model['r0_ohm_per_km'], model['x0_ohm_per_km'], model['c0_nf_per_km']) == pytest.approx((0.8, 0.32, 11))
    # Known distance: the PEN shares the fault with the ground, same loop
    line.set_text_field_value('return_distance_mm', 20)
    section = line.return_path_section(F, RHO)
    assert section.kind == 'coupled'
    assert section.z_loop == pytest.approx(line.loop_impedance(), rel=1e-9)
    assert not line.fields['return_conductor']['status_enable']


def test_line_without_the_cpe_field_keeps_its_return_conductor():
    """Files saved before the choice existed mean a separate conductor, also
    where the drawing mark says PEN"""
    line = _pen_line(cpe=constants.LINE_CPE_SEPARATE, symbol='PEN')
    model = line.get_model()
    del model['fields']['cpe']
    loaded = new('element_line', cpe=constants.LINE_CPE_SEPARATE)
    loaded.set_model(model)
    assert not loaded.has_pen() and loaded.fields['symbol']['value'] == 'PEN'
    assert loaded.earth_fault_z0() == pytest.approx((2.0, 0.5))


# Temperatures of custom geometry cables (C40)

UG_TREFOIL = 'UG cable - \n1 core with screen\nTrefoil'
UG_FLAT = 'UG cable - \n1 core with screen\nFlat'
OH_TRIANGLE = 'OH Line - \n3 phase with earth return\nTriangular arrangement'
TEMPERATURES = ('working_temp_degree', 'endtemp_degree')


def temperatures(line):
    return tuple(line.fields[code]['value'] for code in TEMPERATURES)


def test_a_cable_takes_its_temperatures_from_the_insulation():
    line = new('element_line_custom')
    assert temperatures(line) == (70, 200)
    r_bare = line.fields['r_ohm_per_km']['value']
    for laying_type in (UG_MULTICORE, UG_TREFOIL, UG_FLAT):
        line.set_text_field_value('laying_type', laying_type)
        assert temperatures(line) == (90, 250)
    # By hand: aluminium, 50 sq.mm, 34 m/(Ohm mm2) at 20 degC (IEC 60909): R20 = 1000/34/50 = 0.5882 Ohm/km, and R at Ti = R20*(228 + Ti)/248
    assert r_bare == pytest.approx(0.5882*298/248, abs=6e-4)
    assert line.fields['r_ohm_per_km']['value'] == pytest.approx(0.5882*318/248, abs=6e-4)
    # The minimum short circuit has R20*(1 + 0.004*(Tf - 20)) (IEC 60909-0 eq. 32): 1.92 times, was 1.72
    (data, *_rest) = line.equipment()
    assert 1 + 0.004*(data.endtemp_degree - 20) == pytest.approx(1.92)
    line.set_text_field_value('laying_type', UG_MULTICORE)
    line.set_text_field_value('insulation_material', 'PVC')
    assert temperatures(line) == (70, 160)
    line.set_text_field_value('laying_type', OH_TRIANGLE)
    assert temperatures(line) == (70, 200)


def test_entered_temperatures_stay():
    line = new('element_line_custom', working_temp_degree=80)
    line.set_text_field_value('laying_type', UG_TREFOIL)
    assert temperatures(line) == (80, 200)
    line.set_text_field_value('laying_type', UG_MULTICORE)
    line.set_text_field_value('insulation_material', 'PVC')
    assert temperatures(line) == (80, 200)


@pytest.mark.parametrize('several', [False, True])
def test_undo_of_the_line_type_restores_the_temperatures(several):
    from gelectrical import undo
    from gelectrical.core.undoable import get_undoable_set_field, get_undoable_set_field_multiple
    lines = [new('element_line_custom'), new('element_line_custom', endtemp_degree=180)]
    stack = undo.Stack()
    if several:
        get_undoable_set_field_multiple(stack, None, lines, lines[0].fields)('laying_type', UG_TREFOIL)
    else:
        get_undoable_set_field(stack, None, lines[0])('laying_type', UG_TREFOIL)
    assert temperatures(lines[0]) == (90, 250) and temperatures(lines[1]) == (70, 180)
    stack.undo()
    assert [temperatures(line) for line in lines] == [(70, 200), (70, 180)]


@pytest.mark.parametrize('laying_type, insulation, stored, loaded', [
    (UG_MULTICORE, 'XLPE/EPR', (70, 200), (90, 250)),
    (UG_MULTICORE, 'PVC', (70, 200), (70, 160)),
    # The insulation is no field of the single core cables: a value in the file has no meaning
    (UG_TREFOIL, 'PVC', (70, 200), (90, 250)),
    (UG_FLAT, 'XLPE/EPR', (70, 200), (90, 250)),
    # Bare conductors, and values that a user entered
    (OH_TRIANGLE, 'XLPE/EPR', (70, 200), (70, 200)),
    (UG_TREFOIL, 'XLPE/EPR', (70, 250), (70, 250)),
    (UG_TREFOIL, 'XLPE/EPR', (80, 200), (80, 200)),
    (UG_MULTICORE, 'PVC', (70, 160), (70, 160))])
def test_stored_cables_with_the_temperatures_of_a_bare_conductor(laying_type, insulation, stored, loaded):
    model = new('element_line_custom', laying_type=laying_type).get_model()
    for code, value in dict(zip(TEMPERATURES, stored), insulation_material=insulation).items():
        model['fields'][code]['value'] = value
    line = new('element_line_custom')
    line.set_model(_migrated(model))
    assert temperatures(line) == loaded
    # A second load changes nothing
    assert _migrated(line.get_model()) == line.get_model()


def test_names_of_the_choices_stand_for_their_texts():
    """The names are positions in the lists of choices, so a new entry in a list needs a new name"""
    def texts(choices, positions):
        return [choices[position] for position in positions]
    custom, cable = new('element_line_custom'), new('element_line_cable')
    named = (*lines.OH_WITH_EARTH_RETURN, *lines.OH_WITH_NEUTRAL, lines.UG_ARMOURED, *lines.UG_SCREENED)
    assert sorted(named) == list(range(len(custom.laying_types)))
    assert all(text.startswith('OH Line') for text in texts(custom.laying_types, lines.OVERHEAD))
    assert all('with earth return' in text for text in texts(custom.laying_types, lines.OH_WITH_EARTH_RETURN))
    assert all('with neutral' in text for text in texts(custom.laying_types, lines.OH_WITH_NEUTRAL))
    assert all('with screen' in text for text in texts(custom.laying_types, lines.UG_SCREENED))
    for position, word in ((lines.OH_EARTH_GENERAL, 'General'), (lines.OH_EARTH_TRIANGULAR, 'Triangular'),
                           (lines.OH_EARTH_FLAT, 'Flat'), (lines.OH_NEUTRAL_HORIZONTAL, 'Horizontal'),
                           (lines.OH_NEUTRAL_VERTICAL, 'Vertical'), (lines.OH_SINGLE_PHASE, '1 phase'),
                           (lines.UG_ARMOURED, 'armour'), (lines.UG_SCREENED_TREFOIL, 'Trefoil'),
                           (lines.UG_SCREENED_FLAT, 'Flat')):
        assert word in custom.laying_types[position]
    assert all('Reference method %s ' % method in text
               for method, text in zip(standards.METHODS, cable.laying_types, strict=True))
    assert ['Trefoil' in text for text in cable.f_arrangements] == [
        position >= lines.FIRST_TREFOIL for position in range(len(cable.f_arrangements))]
