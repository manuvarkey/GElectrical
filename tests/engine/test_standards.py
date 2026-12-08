"""Standards data against the published tables (backlog Q01, Q02).

Published values are from IS 732:2019 (which adopts IEC 60364-5-52 and
IEC 60364-5-54) and IS 3043:2018. The current-carrying capacity tables are
transcribed to ``data/is732_current_capacity.json`` by
``tools/standards/transcribe_is732.py``; the smaller tables are written out
below with their table numbers.

Known deviations are strict expected failures: they pass the day the data
is corrected (and then must be turned into normal tests).
"""

import json
import os

import pytest

from gelectrical.core import fields, standards
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.elementmodel import registry

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLISHED = json.load(open(os.path.join(HERE, 'data', 'is732_current_capacity.json'), encoding='utf-8'))['tables']

METHODS = ['A1', 'A2', 'B1', 'B2', 'C', 'D1', 'D2', 'E']
INSULATIONS = ['PVC', 'XLPE/EPR']
# (material, loaded conductors) -> tables for PVC, XLPE (methods A1-D2), PVC, XLPE (method E)
TABLES = {('Copper', 2): ('21', '22', '29', '31'), ('Copper', 3): ('23', '24', '29', '31'),
          ('Aluminium', 2): ('21', '22', '30', '32'), ('Aluminium', 3): ('23', '24', '30', '32')}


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
    segments = standards.current_capacity_tables()[(material, loaded)][METHODS.index(method)][INSULATIONS.index(insulation)]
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
                                       'above about 120 mm2 (up to 11 %); the tables were revised, the coefficients not')
@pytest.mark.parametrize('method', ['B1', 'B2'])
@pytest.mark.parametrize('material, loaded, insulation', CASES)
def test_capacity_formulae_b1_b2(material, loaded, insulation, method):
    assert mismatches(material, loaded, insulation, method) == []


@pytest.mark.xfail(strict=True, reason='Backlog C01: D2 is approximated as 1.1 x D1; Table 44 has no D2 coefficients')
@pytest.mark.parametrize('material, loaded, insulation', CASES)
def test_capacity_d2(material, loaded, insulation):
    assert mismatches(material, loaded, insulation, 'D2') == []


@pytest.mark.xfail(strict=True, reason='Finding Q01-2: the cable element uses 50 mm2 in the formula, not 47.5 mm2 '
                                       '(IS 732:2019 Annex U footnote)')
def test_cable_rating_at_50_sq_mm():
    cable = registry.ELEMENT_MODELS['element_line_cable'](project_settings=fields.new_project_settings())
    cable.set_text_field_value('conductor_cross_section', 50)
    method = METHODS.index('C')
    assert cable.fields['laying_type']['value'] == cable.laying_types[method]
    loaded = 2 if cable.fields['type_of_cable']['value'] == '1ph' else 3
    material = cable.fields['conductor_material']['value']
    insulation = cable.fields['insulation_material']['value']
    expected = dict(published_cells(material, loaded, insulation, 'C'))[50.0]
    assert cable.fields['max_i_ka']['value']*1000 == expected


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


def test_bare_earthing_conductor_k_is3043():
    # IS 3043:2018 Table 11A: 1 s rating of bare conductors, initial 40 degC
    line = registry.ELEMENT_MODELS['element_line'](project_settings=fields.new_project_settings())
    materials = standards.conductors()['materials']
    for material, published in (('Copper', 205), ('Aluminium', 126), ('Steel', 80)):
        k = line.conductor_k_value(material, 40, materials[material]['final_temperature_bare_degC'])
        assert abs(k - published) < 1
