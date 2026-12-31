"""Standards data against the published tables (backlog Q01, Q02).

Published values are from IS 732:2019 (which adopts IEC 60364-5-52 and
IEC 60364-5-54), IS 3043:2018 and IEC 60269-1:1998 (gG fuse-links); the
IEC TR 60909-4 example is in tests/services/test_iec60909_4.py. The
current-carrying capacity tables are
transcribed to ``data/is732_current_capacity.json`` by
``tools/standards/transcribe_is732.py``; the smaller tables are written out
below with their table numbers.

Known deviations are strict expected failures: they pass the day the data
is corrected (and then must be turned into normal tests).
"""

import os

import pytest

from gelectrical.core import fields, standards
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.elementmodel import registry

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLISHED = standards.capacity_cells()

METHODS = ['A1', 'A2', 'B1', 'B2', 'C', 'D1', 'D2', 'E']
INSULATIONS = ['PVC', 'XLPE/EPR']
# (material, loaded conductors) -> tables for PVC, XLPE (methods A1-D2), PVC, XLPE (method E)
TABLES = {('Copper', 2): ('21', '22', '29', '31'), ('Copper', 3): ('23', '24', '29', '31'),
          ('Aluminium', 2): ('21', '22', '30', '32'), ('Aluminium', 3): ('23', '24', '30', '32')}


def formulae(material, loaded, insulation, method):
    """Segments ``[S above, S up to, a, m]`` of I = a*S^m in the reference data (``current_capacity.json``).
    D2 is worked out from its base method"""
    data = standards.load('current_capacity')
    by_method = data['conductors'][material]['%d loaded conductors' % loaded][insulation]
    derived = data.get('derived', {}).get(method)
    if derived is None:
        return by_method[method]['segments']
    return [[s0, s1, derived['factor']*a, m] for s0, s1, a, m in by_method[derived['from']]['segments']]


def capacity(segments, size):
    """I = a*S^m (IS 732:2019 Annex U); 47.5 mm2 for the 50 mm2 size of
    cables with extruded insulation (footnote to Annex U)"""
    s = 47.5 if size == 50 else size
    current = sum(a*s**m for s0, s1, a, m in segments if s0 < size <= s1)
    # Rounded to 0.5 A up to 20 A, to 1 A above (Annex U)
    return round(current) if current >= 20 else round(current*2)/2


def published_cells(material, loaded, insulation, method):
    """[(size, amperes)] of the published table column, up to 300 mm2"""
    k = INSULATIONS.index(insulation)
    if method == 'E':
        table, column = TABLES[(material, loaded)][2 + k], 0 if loaded == 2 else 1
    else:
        table, column = TABLES[(material, loaded)][k], METHODS.index(method)
    cells = []
    for size, values in PUBLISHED[table][material].items():
        size = float(size)
        if size <= 300 and column < len(values) and values[column] is not None:
            cells.append((size, values[column]))
    return cells


def mismatches(material, loaded, insulation, method):
    segments = formulae(material, loaded, insulation, method)
    return [(size, capacity(segments, size), value) for size, value in published_cells(material, loaded, insulation, method)
            if capacity(segments, size) != value]


CASES = [(material, loaded, insulation) for (material, loaded) in TABLES for insulation in INSULATIONS]


# Current-carrying capacity (IS 732:2019 Tables 21 to 24, 29 to 32, Annex U Table 44)

@pytest.mark.parametrize('method', ['A1', 'A2', 'C', 'D1', 'E'])
@pytest.mark.parametrize('material, loaded, insulation', CASES)
def test_capacity_formulae_reproduce_published_tables(material, loaded, insulation, method):
    bad = mismatches(material, loaded, insulation, method)
    # One A1 cell of Table 21 (copper 240 mm2) is 1 A above the formula
    allowed = [(240.0, 320, 321.0)] if (material, loaded, insulation, method) == ('Copper', 2, 'PVC', 'A1') else []
    assert bad == allowed


@pytest.mark.xfail(strict=True, reason='Finding Q01-1: Table 44 formulae for B1 and B2 exceed the published cells '
                                       'above about 120 mm2 (up to 11 %); the tables were revised, the coefficients not. '
                                       'The cable element uses the table cells (ADR 0041)')
@pytest.mark.parametrize('method', ['B1', 'B2'])
@pytest.mark.parametrize('material, loaded, insulation', CASES)
def test_capacity_formulae_b1_b2(material, loaded, insulation, method):
    assert mismatches(material, loaded, insulation, method) == []


@pytest.mark.xfail(strict=True, reason='Table 44 has no D2 coefficients (the formula data approximates D2 as 1.1 x D1); '
                                       'the cable element uses the table cells (ADR 0041)')
@pytest.mark.parametrize('material, loaded, insulation', CASES)
def test_capacity_d2(material, loaded, insulation):
    assert mismatches(material, loaded, insulation, 'D2') == []


def test_cable_rating_at_50_sq_mm():
    cable = registry.ELEMENT_MODELS['element_line_cable'](project_settings=fields.new_project_settings())
    cable.set_text_field_value('laying_type', cable.laying_types[METHODS.index('C')])
    cable.set_text_field_value('conductor_cross_section', 50)
    loaded = 2 if cable.fields['type_of_cable']['value'] == '1ph' else 3
    material = cable.fields['conductor_material']['value']
    insulation = cable.fields['insulation_material']['value']
    expected = dict(published_cells(material, loaded, insulation, 'C'))[50.0]
    assert cable.fields['max_i_ka']['value']*1000 == expected


# The LV cable rating is the published cell (ADR 0041)

def _cell(material, insulation, loaded, method, size, formation=None):
    """The published cell, read straight from the transcribed tables"""
    if method in METHODS[:7]:
        table = {('PVC', 2): '21', ('XLPE/EPR', 2): '22', ('PVC', 3): '23', ('XLPE/EPR', 3): '24'}[(insulation, loaded)]
        column = METHODS.index(method)
    else:
        table = TABLES[(material, loaded)][2 + INSULATIONS.index(insulation)]
        column = {('E', 2): 0, ('E', 3): 1, ('F', 2): 2, ('F', 'trefoil'): 3, ('F', 'flat'): 4,
                  ('G', 'horizontal'): 5, ('G', 'vertical'): 6}.get(
            (method, loaded) if method == 'E' or (method == 'F' and loaded == 2) else (method, formation))
        if column is None or (method == 'G' and loaded != 3):
            return None  # method G: three loaded conductors only
    cells = PUBLISHED[table][material].get('%g' % size)
    return cells[column] if cells and column < len(cells) else None


@pytest.mark.parametrize('material', ['Copper', 'Aluminium'])
@pytest.mark.parametrize('insulation', INSULATIONS)
@pytest.mark.parametrize('cable_type, loaded', [('1ph', 2), ('3ph', 3)])
def test_cable_rating_is_the_published_cell(material, insulation, cable_type, loaded):
    cable = registry.ELEMENT_MODELS['element_line_cable'](project_settings=fields.new_project_settings())
    cable.set_text_field_value('conductor_material', material)
    cable.set_text_field_value('insulation_material', insulation)
    cable.set_text_field_value('type_of_cable', cable_type)
    cable.set_text_field_value('neutral_xsec', 1)
    cable.set_text_field_value('perc_3rd_harm', 0)
    checked = 0
    for index, method in enumerate(standards.METHODS):
        cable.set_text_field_value('laying_type', cable.laying_types[index])
        arrangements = cable.fields['laying_type_sub']['selection_list']
        for arrangement in (arrangements if method in ('F', 'G') else arrangements[:1]):
            cable.set_text_field_value('laying_type_sub', arrangement)
            position = arrangements.index(arrangement)
            formation = (('flat' if position < 3 else 'trefoil') if method == 'F'
                         else ('horizontal' if position == 0 else 'vertical') if method == 'G' else None)
            for size in cable.fields['conductor_cross_section']['selection_list']:
                cable.set_text_field_value('conductor_cross_section', size)
                expected = _cell(material, insulation, loaded, method, size, formation)
                assert cable.rating_covered == (expected is not None), (method, arrangement, size)
                assert cable.fields['max_i_ka']['value']*1000 == pytest.approx(expected or 0), (method, arrangement, size)
                checked += expected is not None
    assert checked > 150


def test_d2_aluminium_small_sizes_have_no_rating():
    # Tables 21 to 24 give no D2 value for aluminium 2.5 to 10 mm2 (ADR 0041)
    assert standards.tabulated_capacity('Aluminium', 'PVC', 3, 'D2', 10) is None
    assert standards.tabulated_capacity('Aluminium', 'PVC', 3, 'D2', 16) is not None


def test_capacity_data_records_its_source():
    data = standards.load('current_capacity')
    assert 'IS 732:2019' in data['source']
    for by_loaded in data['conductors'].values():
        for by_insulation in by_loaded.values():
            for by_method in by_insulation.values():
                for entry in by_method.values():
                    assert entry['table'] and entry['column']


# Correction and reduction factors (IS 732:2019 Tables 33 to 39)

def test_ambient_and_ground_temperature_factors():
    data = standards.derating()
    # Table 33, columns 2 and 3 (10 to 80 degC)
    assert data['ambient_air_temperature']['PVC'] == [1.22, 1.17, 1.12, 1.06, 1.00, 0.94, 0.87, 0.79, 0.71, 0.61, 0.50]
    assert data['ambient_air_temperature']['XLPE/EPR'] == [1.15, 1.12, 1.08, 1.04, 1.00, 0.96, 0.91, 0.87, 0.82, 0.76,
                                                           0.71, 0.65, 0.58, 0.50, 0.41]
    # Table 34
    assert data['ground_temperature']['PVC'] == [1.10, 1.05, 1.00, 0.95, 0.89, 0.84, 0.77, 0.71, 0.63, 0.55, 0.45]
    assert data['ground_temperature']['XLPE/EPR'] == [1.07, 1.04, 1.00, 0.96, 0.93, 0.89, 0.85, 0.80, 0.76, 0.71,
                                                      0.65, 0.60, 0.53, 0.46, 0.38]
    # Table 35
    soil = data['soil_thermal_resistivity']
    assert soil['resistivities_K_m_per_W'] == [0.5, 0.7, 1, 1.5, 2, 2.5, 3]
    assert soil['buried_ducts'] == [1.28, 1.20, 1.18, 1.1, 1.05, 1, 0.96]
    assert soil['direct_buried'] == [1.88, 1.62, 1.5, 1.28, 1.12, 1, 0.90]


GROUPING = {
    # Table 36 items 1 to 3
    ('A1', 0): [[1.00, 0.80, 0.70, 0.65, 0.60, 0.57, 0.54, 0.52, 0.50, 0.45, 0.41, 0.38]],
    ('C', 1): [[1.00, 0.85, 0.79, 0.75, 0.73, 0.72, 0.72, 0.71, 0.70]],
    ('C', 2): [[0.95, 0.81, 0.72, 0.68, 0.66, 0.64, 0.63, 0.62, 0.61]],
    # Table 38 A (ducts, 1 to 6 cables; 1 cable = 1.00)
    ('D1', 0): [[1, 0.85, 0.75, 0.70, 0.65, 0.60]],
    ('D1', 1): [[1, 0.90, 0.85, 0.80, 0.80, 0.80]],
    ('D1', 2): [[1, 0.95, 0.90, 0.85, 0.85, 0.80]],
    ('D1', 3): [[1, 0.95, 0.95, 0.90, 0.90, 0.90]],
    # Table 37 (direct in ground, 1 to 6 circuits)
    ('D2', 0): [[1, 0.75, 0.65, 0.60, 0.55, 0.50]],
    ('D2', 1): [[1, 0.80, 0.70, 0.60, 0.55, 0.55]],
    ('D2', 2): [[1, 0.85, 0.75, 0.70, 0.65, 0.60]],
    ('D2', 3): [[1, 0.90, 0.80, 0.75, 0.70, 0.70]],
    ('D2', 4): [[1, 0.90, 0.85, 0.80, 0.80, 0.80]],
    # Table 39 (method E)
    ('E', 0): [[1.00, 0.88, 0.82, 0.79, 0.76, 0.73], [1.00, 0.87, 0.80, 0.77, 0.73, 0.68],
               [1.00, 0.86, 0.79, 0.76, 0.71, 0.66], [1.00, 0.84, 0.77, 0.73, 0.68, 0.64]],
    ('E', 1): [[1.00, 1.00, 0.98, 0.95, 0.91], [1.00, 0.99, 0.96, 0.92, 0.87], [1.00, 0.98, 0.95, 0.91, 0.85]],
    ('E', 2): [[1.00, 0.88, 0.82, 0.78, 0.73, 0.72], [1.00, 0.88, 0.81, 0.76, 0.71, 0.70]],
    ('E', 3): [[1.00, 0.91, 0.89, 0.88, 0.87], [1.00, 0.91, 0.88, 0.87, 0.85]],
    ('E', 4): [[0.97, 0.84, 0.78, 0.75, 0.71, 0.68], [0.97, 0.83, 0.76, 0.72, 0.68, 0.63],
               [0.97, 0.82, 0.75, 0.71, 0.66, 0.61], [0.97, 0.81, 0.73, 0.69, 0.63, 0.58]],
    ('E', 5): [[1.00, 0.87, 0.82, 0.80, 0.79, 0.78], [1.00, 0.86, 0.80, 0.78, 0.76, 0.73],
               [1.00, 0.85, 0.79, 0.76, 0.73, 0.70], [1.00, 0.84, 0.77, 0.73, 0.68, 0.64]],
    ('E', 6): [[1.00, 1.00, 1.00, 1.00, 1.00], [1.00, 0.99, 0.98, 0.97, 0.96], [1.00, 0.98, 0.97, 0.96, 0.93]],
}


@pytest.mark.parametrize('method, arrangement', sorted(GROUPING))
def test_grouping_factors(method, arrangement):
    factors = standards.grouping_factors()[(METHODS.index(method), arrangement)]
    assert factors == GROUPING[(method, arrangement)]


def test_grouping_methods_a_to_c_use_table_36_item_1():
    factors = standards.grouping_factors()
    for method in ('A1', 'A2', 'B1', 'B2', 'C'):
        assert factors[(METHODS.index(method), 0)] == GROUPING[('A1', 0)]


# Conductor and insulation data

def test_conductor_parameters():
    materials = standards.conductors()['materials']
    # IS 732:2019 Table 57 (beta, Qc, rho20)
    assert [materials[m]['beta_degC'] for m in ('Copper', 'Aluminium', 'Steel')] == [234.5, 228, 202]
    assert [materials[m]['Qc_J_per_degC_mm3'] for m in ('Copper', 'Aluminium', 'Steel')] == [3.45e-3, 2.5e-3, 3.8e-3]
    assert [materials[m]['rho20_ohm_mm'] for m in ('Copper', 'Aluminium', 'Steel')] == [17.241e-6, 28.264e-6, 138e-6]
    # IS 3043:2018 Table 11A boundary conditions: final temperatures of bare conductors
    assert [materials[m]['final_temperature_bare_degC'] for m in ('Copper', 'Aluminium', 'Steel')] == [395, 325, 500]


def test_insulation_temperatures():
    insulations = standards.conductors()['insulations']
    # IS 732:2019 Table 3 (initial and final temperatures, up to 300 mm2)
    assert insulations['PVC']['max_operating_degC'] == 70 and insulations['PVC']['max_short_circuit_degC'] == 160
    assert insulations['XLPE/EPR']['max_operating_degC'] == 90 and insulations['XLPE/EPR']['max_short_circuit_degC'] == 250
    # IS 732:2019 Table 61 (metallic layer: armour)
    assert insulations['PVC']['metallic_covering_initial_final_degC'] == [60, 200]
    assert insulations['XLPE/EPR']['metallic_covering_initial_final_degC'] == [80, 200]


# Factor k (IS 732:2019 Annex EE formula against Tables 3 and 58 to 62)

K_CASES = [
    # (table, initial, final, copper, aluminium, steel)
    ('3/60 PVC 70 C', 70, 160, 115, 76, 42), ('3/60 PVC 70 C > 300 mm2', 70, 140, 103, 68, 37),
    ('3/60 PVC 90 C', 90, 160, 100, 66, 36), ('3/60 PVC 90 C > 300 mm2', 90, 140, 86, 57, 31),
    ('3/60 XLPE/EPR', 90, 250, 143, 94, 52), ('60 rubber 60 C', 60, 200, 141, 93, 51),
    ('60 rubber 85 C', 85, 220, 134, 89, 48), ('60 silicone', 180, 350, 132, 87, 47),
    ('58 PVC', 30, 160, 143, 95, 52), ('58 PVC > 300 mm2', 30, 140, 133, 88, 49), ('58 XLPE/EPR', 30, 250, 176, 116, 64),
    ('58 rubber 60 C', 30, 200, 159, 105, 58), ('58 rubber 85 C', 30, 220, 166, 110, 60), ('58 silicone', 30, 350, 201, 133, 73),
    ('59 PVC covering', 30, 200, 159, 105, 58), ('59 polyethylene', 30, 150, 138, 91, 50), ('59 CSP', 30, 220, 166, 110, 60),
    ('61 PVC 70 C', 60, 200, 141, 93, 51), ('61 PVC 90 C', 80, 200, 128, 85, 46),
    ('61 rubber 60 C', 55, 200, 144, 95, 52), ('61 rubber 85 C', 75, 220, 140, 93, 51),
    ('62 visible, restricted', 30, 500, 228, None, 82), ('62 visible, restricted (Al)', 30, 300, None, 125, None),
    ('62 normal', 30, 200, 159, 105, 58), ('62 fire risk', 30, 150, 138, 91, 50),
]


@pytest.mark.parametrize('name, t_initial, t_final, k_cu, k_al, k_fe', K_CASES)
def test_k_factor(name, t_initial, t_final, k_cu, k_al, k_fe):
    line = registry.ELEMENT_MODELS['element_line'](project_settings=fields.new_project_settings())
    for material, published in (('Copper', k_cu), ('Aluminium', k_al), ('Steel', k_fe)):
        if published is not None:
            # Published values are rounded (not always to the nearest integer)
            assert abs(line.conductor_k_value(material, t_initial, t_final) - published) < 1


@pytest.mark.parametrize('s_phase, expected', [
    (1.5, 1.5), (16, 16), (25, 16), (35, 16), (50, 25), (70, 35), (95, 50), (120, 70), (185, 95), (240, 120),
    (300, 150), (630, 400)])
def test_protective_conductor_size_of_table_54_2(s_phase, expected):
    """IEC 60364-5-54 Table 54.2: S up to 16, 16 up to 35, S/2 above, to the next size of the list"""
    sizes = [1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240, 300, 400, 500, 630]
    assert standards.protective_conductor_size(s_phase, sizes) == expected


def test_bare_earthing_conductor_k_is3043():
    # IS 3043:2018 Table 11A: 1 s rating of bare conductors, initial 40 degC
    line = registry.ELEMENT_MODELS['element_line'](project_settings=fields.new_project_settings())
    materials = standards.conductors()['materials']
    for material, published in (('Copper', 205), ('Aluminium', 126), ('Steel', 80)):
        k = line.conductor_k_value(material, 40, materials[material]['final_temperature_bare_degC'])
        assert abs(k - published) < 1


# gG fuse-links (IEC 60269-1:1998 Tables 2, 3 and 6)

# Table 3: In -> Imin(10 s), Imax(5 s), Imin(0.1 s), Imax(0.1 s), A
GG_GATES = {16: (33, 65, 85, 150), 20: (42, 85, 110, 200), 25: (52, 110, 150, 260), 32: (75, 150, 200, 350),
            40: (95, 190, 260, 450), 50: (125, 250, 350, 610), 63: (160, 320, 450, 820), 80: (215, 425, 610, 1100),
            100: (290, 580, 820, 1450), 125: (355, 715, 1100, 1910), 160: (460, 950, 1450, 2590),
            200: (610, 1250, 1910, 3420), 250: (750, 1650, 2590, 4500), 315: (1050, 2200, 3420, 6000),
            400: (1420, 2840, 4500, 8060), 500: (1780, 3800, 6000, 10600), 630: (2200, 5100, 8060, 14140),
            800: (3060, 7000, 10600, 19000), 1000: (4000, 9500, 14140, 24000), 1250: (5000, 13000, 19000, 35000)}
# Table 6: pre-arcing I2t at 0.01 s, min and max, 10^3 A2s
GG_I2T = {16: (0.3, 1.0), 20: (0.5, 1.8), 25: (1.0, 3.0), 32: (1.8, 5.0), 40: (3.0, 9.0), 50: (5.0, 16.0),
          63: (9.0, 27.0), 80: (16.0, 46.0), 100: (27.0, 86.0), 125: (46.0, 140.0), 160: (86.0, 250.0),
          200: (140.0, 400.0), 250: (250.0, 760.0), 315: (400.0, 1300.0), 400: (760.0, 2250.0),
          500: (1300.0, 3800.0), 630: (2250.0, 7500.0), 800: (3800.0, 13600.0), 1000: (7840.0, 25000.0),
          1250: (13700.0, 47000.0)}


def gg_conventional(i_n):
    """Table 2 (In >= 16 A): conventional time (h), non-fusing and fusing current"""
    hours = 1 if i_n <= 63 else 2 if i_n <= 160 else 3 if i_n <= 400 else 4
    return hours, 1.25*i_n, 1.6*i_n


@pytest.mark.parametrize('i_n', sorted(GG_GATES))
def test_generic_gg_fuse_follows_gates(i_n):
    import math
    fuse = registry.ELEMENT_MODELS['element_fuse'](project_settings=fields.new_project_settings())
    for code, value in (('custom', False), ('type', 'LV fuses'), ('subtype', 'gG'), ('prot_curve_type', 'gG IEC'),
                        ('In', i_n)):
        fuse.fields[code]['value'] = value
    _, curves = fuse.get_line_protection_model()
    i_min_10, i_max_5, i_min_01, i_max_01 = GG_GATES[i_n]
    i2t_min, i2t_max = GG_I2T[i_n]
    hours, i_nf, i_f = gg_conventional(i_n)
    # The curve starts and ends at a gate and goes through the others (the
    # points between them are those of ADR 0074)
    upper = {t: i for _kind, i, t in curves['curve_u']}
    lower = {t: i for _kind, i, t in curves['curve_l']}
    gates_u = {hours*3600: i_f, 5: i_max_5, 0.1: i_max_01, 0.01: math.sqrt(i2t_max*1000/0.01)}
    gates_l = {hours*3600: i_nf, 10: i_min_10, 0.1: i_min_01, 0.01: math.sqrt(i2t_min*1000/0.01)}
    assert {t: upper[t] for t in gates_u} == pytest.approx(gates_u)
    assert {t: lower[t] for t in gates_l} == pytest.approx(gates_l)
    assert (max(upper), min(upper)) == (max(lower), min(lower)) == (hours*3600, 0.01)


# Library gG curves beyond 3 % of a gate (digitising tolerance): current at the
# gate time in % beyond the gate. Findings of 2026-12-09 for the owner (library
# data); a new deviation fails the test.
GG_LIBRARY_DEVIATIONS = {
    ('16A, gG, HF', 'gG fuse - L&T HF'): {'Imax(0.1 s)'},
    ('63A, gG, HF', 'gG fuse - L&T HF'): {'Imin(10 s)'},
    ('16A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)'},
    ('20A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)'},
    ('25A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)'},
    ('32A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)'},
    ('40A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)'},
    ('50A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)', 'Imax(0.1 s)'},
    ('63A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)'},
    ('80A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)'},
    ('125A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)', 'Imax(0.1 s)'},
    ('160A, gG, NH', 'gG fuse - Schneider NH'): {'Imin(0.1 s)'},
    ('200A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)'},
    ('250A, gG, NH', 'gG fuse - Schneider NH'): {'Imin(0.1 s)'},
    ('400A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(5 s)'},
    ('500A, gG, NH', 'gG fuse - Schneider NH'): {'Imax(0.1 s)'},
}


def test_library_gg_fuse_curves_against_gates():
    import ast
    import csv
    import math

    import numpy as np

    from gelectrical.core.paths import abs_path

    def current_at(currents, times, t):
        order = np.argsort(np.log(times))
        return float(np.exp(np.interp(math.log(t), np.log(times)[order], np.log(currents)[order])))

    found = {}
    with open(abs_path('database', 'fuse.csv'), encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle, delimiter=';'))
    checked = 0
    for row in rows:
        i_n = float(row['In'])
        if not row['type'].startswith('gG') or not row['pcurve_l'] or int(i_n) not in GG_GATES:
            continue
        folder, name, _ = ast.literal_eval(row['pcurve_l'])
        data = np.loadtxt(abs_path('database', folder, name), delimiter=',')
        # Columns: upper (operating) curve I/In, t; lower (pre-arcing) curve I/In, t
        upper_i, upper_t, lower_i, lower_t = data[:, 0]*i_n, data[:, 1], data[:, 2]*i_n, data[:, 3]
        i_min_10, i_max_5, i_min_01, i_max_01 = GG_GATES[int(i_n)]
        margins = {'Imin(10 s)': current_at(lower_i, lower_t, 10)/i_min_10 - 1,
                   'Imax(5 s)': 1 - current_at(upper_i, upper_t, 5)/i_max_5,
                   'Imin(0.1 s)': current_at(lower_i, lower_t, 0.1)/i_min_01 - 1,
                   'Imax(0.1 s)': 1 - current_at(upper_i, upper_t, 0.1)/i_max_01}
        bad = {gate for gate, margin in margins.items() if margin < -0.03}
        if bad:
            found[(row['item_name'], row['item_category'])] = bad
        checked += 1
    assert checked > 30
    assert found == GG_LIBRARY_DEVIATIONS


# Permissible touch voltage (IS 3043:2026 Table 2, IS/IEC 61936-1; ADR 0038 E-14, E-15)

def _body_impedance(u_v):
    """IS/IEC 60479-1 Table 1 (50 %), linear between rows"""
    data = standards.load('touch_voltage')['body_impedance']
    us, zs = data['touch_voltage_v'], data['z_t_ohm']
    if u_v <= us[0]:
        return zs[0]
    for (u0, z0), (u1, z1) in zip(zip(us, zs), zip(us[1:], zs[1:])):
        if u0 <= u_v <= u1:
            return z0 + (z1 - z0)*(u_v - u0)/(u1 - u0)
    return zs[-1]


def _u_tp(i_b_a, body_factor=0.75, heart_factor=1.0):
    """IS 3043:2026 5.2.4: U_Tp = I_B/HF * Z_T(U_Tp) * BF, solved by iteration"""
    u = 100.0
    for _ in range(200):
        u = i_b_a/heart_factor*_body_impedance(u)*body_factor
    return u


def test_touch_voltage_table():
    assert standards.touch_voltage_points() == ((0.1, 478), (0.2, 428), (0.5, 199), (1, 104), (3, 77), (10, 75))
    assert standards.permissible_touch_voltage(1) == pytest.approx(104)
    assert standards.permissible_touch_voltage(0.01) == pytest.approx(478)
    assert standards.permissible_touch_voltage(None) == pytest.approx(75)
    assert standards.permissible_touch_voltage(100) == pytest.approx(75)
    # Monotonic between the points
    values = [standards.permissible_touch_voltage(t/100) for t in range(10, 1000)]
    assert all(a >= b for a, b in zip(values, values[1:]))


def test_touch_voltage_long_duration_from_iec_60479_1():
    # Curve c2 of Figure 20 above some 5 s: 50 mA
    assert _u_tp(0.050) == pytest.approx(75, abs=0.5)


def test_touch_voltage_table_implies_curve_c2():
    # The body currents behind IS 3043 Table 2 fall with the duration and
    # stay between the c2 limits of Figure 20 (50 mA long, 1000 mA short)
    currents = []
    for t, u in standards.touch_voltage_points():
        i_b = u/(_body_impedance(u)*0.75)
        assert _u_tp(i_b) == pytest.approx(u, rel=1e-3)
        currents.append(i_b)
    assert all(a > b for a, b in zip(currents, currents[1:]))
    assert 0.049 < currents[-1] and currents[0] < 1.0


# Permissible stress voltage (IEC 60364-4-44 Table 44.A2; ADR 0045 E-22)

def test_stress_voltage_table():
    u0 = 230
    assert standards.permissible_stress_voltage(0.2, u0) == pytest.approx(u0 + 1200)
    assert standards.permissible_stress_voltage(5, u0) == pytest.approx(u0 + 1200)
    assert standards.permissible_stress_voltage(5.01, u0) == pytest.approx(u0 + 250)
    assert standards.permissible_stress_voltage(None, u0) == pytest.approx(u0 + 250)
    assert standards.permissible_stress_voltage(0, u0) == pytest.approx(u0 + 1200)
