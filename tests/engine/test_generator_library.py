"""The DG set library against the data sheet values it was made from (ADR 0084)"""

import csv
import math
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _rows(*path):
    with open(os.path.join(ROOT, *path), encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter=';'))


LIBRARY = _rows('gelectrical', 'database', 'generator.csv')


def _set_name(sheet, alternator):
    """Library name of a data sheet: rating and duty, model, alternator where one model has several"""
    name = '%gkVA %s, %s' % (float(sheet['kva']), sheet['duty'].lower(), sheet['model'])
    return ('DG set %s - %s' % ('415V' if float(sheet['kv']) < 1 else '11kV', sheet['maker']),
            name + (', ' + sheet['alternator'] if alternator else ''))


SHEETS = {_set_name(sheet, alternator): sheet for sheet in _rows('source', 'generator.csv') for alternator in (False, True)}
SETS = [(SHEETS[item['item_category'], item['item_name']], item)
        for item in LIBRARY if item['item_category'].startswith('DG set')]
# Bare alternators, for sets of other makers: every 415 V row of the maker's sheets
ALTERNATORS = [item for item in LIBRARY if not item['item_category'].startswith('DG set')]
RAW = {(row['alternator'], float(row['voltage_v'])): row
       for row in _rows('source', 'generator_alternators.csv')}


def _x0(row):
    """X0 for the library: ``X0_used`` where the printed value is taken as wrong
    (the reason is in ``note``), else the printed one"""
    assert not row['X0_used'] or row['note']
    return float(row['X0_used'] or row['X0_sat'] or row['X0_unsat'])


def _ik_sustained(row, value):
    """The sustained current of the sheet (A, the same at every voltage) as a multiple of the rated current. 0 without a
    value, or where only another winding (711) than that of the library sustains a current"""
    if row['Ik_sustained_with'] not in ('PMG', 'EBS'):
        assert row['Ik_sustained_with'] in ('', 'winding 711')
        return 0
    return float(row['Ik_sustained_A'])*math.sqrt(3)*value['vn_kv']/1000/value['sn_mva']


def test_the_lowest_current_is_not_in_the_library():
    """The sheets have it only as a curve. The user has to read it from the sheet of the own set"""
    assert 'ik_lowest' not in LIBRARY[0]


@pytest.mark.parametrize('sheet, item', SETS, ids=[item['item_name'] for _sheet, item in SETS])
def test_library_set_matches_its_data_sheets(sheet, item):
    kva, base, kv = (float(sheet[key]) for key in ('kva', 'alternator_base_kva', 'kv'))
    value = {key: float(text) for key, text in item.items() if key not in ('item_name', 'item_category')}
    assert (value['sn_mva'], value['p_mw'], value['vn_kv']) == (kva/1000, float(sheet['kw'])/1000, kv)
    assert value['p_mw'] == pytest.approx(value['sn_mva']*value['cos_phi'], rel=0.01)
    # The sheet gives the reactances on the rating and voltage of the
    # alternator, the library on those of the set
    base_kv = float(sheet['alternator_base_kv'])
    factor = (base_kv/kv)**2*kva/base
    assert value['xdss_pu'] == pytest.approx(float(sheet['xdss_pu_base'])*factor, abs=6e-5)
    assert value['x0_pu'] == pytest.approx(float(sheet['x0_pu_base'])*factor, abs=6e-5)
    # X2 is not in the sheet of the set. 0: not known
    row = RAW[sheet['alternator'], base_kv*1000]
    assert value['x2_pu'] == pytest.approx(float(row['X2_sat'])*factor, rel=1e-3)
    assert value['ik_sustained'] == pytest.approx(_ik_sustained(row, value), rel=5e-3)
    # 0 where the sheet gives no resistance
    assert value['r0_ohm'] == float(sheet['r0_ohm'] or 0)
    # IEC 60909-0 6.6.1: R_Gf = 0.15 X''d up to 1 kV, 0.07 X''d above it (below 100 MVA)
    x_ohm = float(sheet['xdss_pu_base'])*base_kv**2/(base/1000)
    assert value['rdss_ohm'] == pytest.approx((0.15 if kv <= 1 else 0.07)*x_ohm, rel=1e-3)


@pytest.mark.parametrize('item', ALTERNATORS, ids=[item['item_name'] for item in ALTERNATORS])
def test_alternator_matches_its_data_sheet(item):
    value = {key: float(text) for key, text in item.items() if key not in ('item_name', 'item_category')}
    model = item['item_name'].split(', ')[1]
    row = RAW[model, 415]
    kva = float(row['base_kva'])
    assert item['item_name'] == '%gkVA, %s' % (kva, model)
    assert item['item_category'] == 'Alternator 415V - Stamford'
    assert (value['vn_kv'], value['cos_phi']) == (0.415, 0.8)
    # Kept on the rating of the alternator, so the per unit values are those of the sheet
    assert value['sn_mva'] == pytest.approx(kva/1000)
    assert value['p_mw'] == pytest.approx(0.8*kva/1000)
    assert value['xdss_pu'] == float(row["X''d_sat"])
    assert value['x0_pu'] == _x0(row)
    assert value['x2_pu'] == float(row['X2_sat'])
    assert value['ik_sustained'] == pytest.approx(_ik_sustained(row, value), rel=5e-3)
    assert value['r0_ohm'] == float(row['R0_ohm'] or row['Ra_ohm'])
    assert value['rdss_ohm'] == pytest.approx(0.15*value['xdss_pu']*0.415**2/value['sn_mva'], rel=1e-3)


def test_every_415_v_sheet_is_in_the_library():
    assert {item['item_name'].split(', ')[1] for item in ALTERNATORS} == {
        alternator for alternator, voltage in RAW if voltage == 415}


def test_reactances_scale_between_the_voltages_of_a_sheet():
    """A winding has one reactance in ohm, so X pu * V^2 / kVA is the same in
    each voltage column. A value read from the wrong column fails here."""
    for item in ALTERNATORS:
        model = item['item_name'].split(', ')[1]
        rows = [RAW[model, voltage] for voltage in (400, 415)]
        for code in ("X'd_sat", "X''d_sat", 'X0_sat'):
            if not all(row[code] for row in rows):
                continue
            # The sheets round to 2 or 3 decimals
            step = 0.5*10**-min(len(row[code].partition('.')[2]) for row in rows)
            low, high = zip(*[[(float(row[code]) + sign*step)*float(row['voltage_v'])**2/float(row['base_kva'])
                               for sign in (-1.1, 1.1)] for row in rows])
            assert max(low) <= min(high)*1.01, (model, code)


def test_every_set_sheet_is_in_the_library_once():
    sheets = _rows('source', 'generator.csv')
    assert len(SETS) == len(sheets) and {id(sheet) for sheet, _item in SETS} <= {id(sheet) for sheet in SHEETS.values()}
    assert len({id(sheet) for sheet, _item in SETS}) == len(sheets)


def test_library_names_are_unique():
    names = [(item['item_category'], item['item_name']) for item in LIBRARY]
    assert len(set(names)) == len(names)


def test_sets_use_the_values_of_the_alternator_sheets():
    """``source/generator_alternators.csv`` holds all values of the maker's sheets"""
    for sheet, _item in SETS:
        row = RAW[sheet['alternator'], round(float(sheet['alternator_base_kv'])*1000)]
        assert float(row['base_kva']) == float(sheet['alternator_base_kva'])
        assert float(row["X''d_sat"]) == float(sheet['xdss_pu_base'])
        assert _x0(row) == float(sheet['x0_pu_base'])
        assert (row['R0_ohm'] or row['Ra_ohm']) == sheet['r0_ohm']
