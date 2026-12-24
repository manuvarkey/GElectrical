"""Selectivity tables of the makers (ADR 0079)"""

import os

import pytest

from gelectrical.core.database import load_database, parse_data_reference
from gelectrical.core.fields import validate_protection_data_struct
from gelectrical.core.paths import abs_path
from gelectrical.model import earthselectivity, selectivity, selectivitytables
from gelectrical.model.protection import ProtectionModel
from gelectrical.model.selectivity import Device, selectivity_limit, status_intervals
from gelectrical.model.selectivitytables import NOTE_SETTINGS, TableLimit, read_cells, read_tables, table_limit
from gelectrical.model.shortcircuitdata import device_sc_data

from .test_selectivity import MCB_C16, MCCB_250, _library_pick, block, model

FOLDER = abs_path('database', 'selectivity')
MCB, MCCB = 'MCB - Legrand DX3', 'MCCB - Legrand DPX3'


def pick(category, item, un_kv=0.415, **settings):
    """The :class:`Device` of a library item, with changed settings"""
    element = _library_pick('element_circuitbreaker', category, item)
    trip = element.line_protection_model
    for code, value in settings.items():
        trip.data_struct['parameters'][code][2] = value
    trip.evaluate_curves(element.fields)
    return Device(trip, device_sc_data(element, un_kv, 50), False, element.fields['Isc']['value']*1000, None,
                  element.fields['In']['value'], un_kv)


# The tables

def test_supplied_tables_are_valid_and_name_library_items():
    """Each curve file and rating of a table is one of a library row"""
    rows = {}
    for library in ('cb.csv', 'fuse.csv'):
        for items in load_database(abs_path('database', library)).values():
            for item in items.values():
                if item['pcurve_l']:
                    folder, data, parameters = parse_data_reference(item['pcurve_l'])
                    rows.setdefault('%s/%s' % (folder, data or parameters), set()).add(
                        (float(item['In']), float(item['Isc'])))
    tables = read_tables(FOLDER)
    assert tables and len(tables) == len(selectivitytables.library_tables())
    for table in tables:
        assert table['ref'] and table['source']
        up_ratings = {in_a for curve in table['up_curves'] for in_a, _isc in rows[curve]}
        assert {up_in for up_in, _in in table['cells']} <= up_ratings
        for curve in table['down_curves']:
            assert {(in_a, table['isc_a']/1000) for in_a in table['in_a']} <= rows[curve]
        # No value above the breaking capacity of the lower device
        assert all(value == 'T' or value*1000 < table['isc_a'] for value in table['cells'].values())


def test_every_table_file_is_listed():
    files = {name for name in os.listdir(FOLDER) if name.endswith('.csv')}
    assert files == {table['file'] for table in read_tables(FOLDER)}


@pytest.mark.parametrize('text', [
    '', 'in_a;16;25\n', 'x;16\n6;T\n', 'in_a;16;25\n6;T\n', 'in_a;16\n6;t\n', 'in_a;16\n6;-1\n', 'in_a;16\n6;nan\n',
    'in_a;16;16\n6;T;5\n', 'in_a;16\n6;T\n6;5\n'])
def test_malformed_tables_are_refused(tmp_path, text):
    path = tmp_path / 'table.csv'
    path.write_text(text, encoding='utf-8')
    with pytest.raises(ValueError):
        read_cells(path)


def test_unreadable_tables_are_left_out(monkeypatch, tmp_path):
    selectivitytables.library_tables.cache_clear()
    monkeypatch.setattr(selectivitytables, 'abs_path', lambda *parts: str(tmp_path))
    try:
        assert selectivitytables.library_tables() == ()
    finally:
        selectivitytables.library_tables.cache_clear()


# Values of the printed tables (Legrand F01591EN/02 pages 41 and 43)

@pytest.mark.parametrize('up, down, is_ka', [
    ('16A, TM, DPX3 160', '10A, C Curve', 5),
    ('100A, TM, DPX3 160', '32A, C Curve', 4),
    ('100A, TM-ELM, DPX3 160', '20A, B Curve', 6),
    ('125A, TM, DPX3 160', '25A, D Curve', 8.5),
    ('160A, TM, DPX3 160', '63A, B Curve', 6),
    ('100A, TM, DPX3 250', '20A, C Curve', 8),
    ('160A, TM, DPX3 250', '63A, D Curve', 8),
    # The two examples of the coordination guide EXB15015, page 5
    ('125A, TM, DPX3 160', '40A, C Curve', 6),
    ('160A, TM, DPX3 160', '32A, C Curve', 10),
])
def test_table_values(up, down, is_ka):
    limit = table_limit(pick(MCB, down), pick(MCCB, up))
    assert limit.is_a == is_ka*1000
    assert limit.ref == 'Legrand F01591EN/02' and limit.note == '400 V selectivity table used at 415 V'


def test_no_table_where_the_pair_is_not_the_one_of_the_maker():
    up, down = pick(MCCB, '100A, TM, DPX3 160'), pick(MCB, '32A, C Curve')
    assert table_limit(down, up).is_a == 4000
    # A cell without a value (63 A, D curve below 80 A), and a rating without a row
    assert table_limit(pick(MCB, '63A, D Curve'), pick(MCCB, '80A, TM, DPX3 160')) is None
    assert table_limit(pick(MCB, '80A, C Curve'), up) is None
    # The other way round, another frame, another breaking capacity of the lower device
    assert table_limit(up, down) is None
    assert table_limit(down, pick(MCCB, '320A, TM, DPX3 630')) is None
    down.isc_a = 25000
    assert table_limit(down, up) is None
    down.isc_a = 10000
    # Across a transformer
    assert table_limit(down, up, ratio=0.415/11) is None
    # Above the voltage of the table by more than 5 %, or not known; below it is on the safe side
    down.un_kv = 0.44
    assert table_limit(down, up) is None
    down.un_kv = None
    assert table_limit(down, up) is None
    down.un_kv = 0.23
    assert table_limit(down, up) == TableLimit(4000, 'Legrand F01591EN/02', None)
    # Curves that did not come from the library
    del down.model.data_struct['library']
    assert table_limit(down, up) is None


@pytest.mark.parametrize('item, settings, used', [
    ('250A, TM, DPX3 250', {}, True),
    ('250A, TM, DPX3 250', {'i_r': 0.8}, True),       # the thermal setting is checked by the curves
    ('250A, TM, DPX3 250', {'i_m': 5}, False),
    ('250A, MP-Sg, DPX3 250', {}, False),             # Isd is 6 x Ir as supplied
    ('250A, MP-Sg, DPX3 250', {'i_m': 10}, True),
    ('250A, MP-Sg, DPX3 250', {'i_m': 10, 'i_r': 0.8}, False),   # Isd is a multiple of Ir
])
def test_table_needs_the_largest_pickup_settings(item, settings, used):
    down, up = pick(MCB, '40A, C Curve'), pick(MCCB, item, **settings)
    limit, result = table_limit(down, up), selectivity_limit(down, up, 9000)
    if used:
        assert limit.is_a == 10000 and result.result == 'Total'
    else:
        assert limit == TableLimit(note=NOTE_SETTINGS)
        assert result.method == 'Curves' and result.is_a < 10000 and NOTE_SETTINGS in result.note


# Is from a table

def test_is_is_taken_from_the_table():
    """DX3 C32 below DPX3 160 100 A: the curves alone give 0.8 x Ii = 800 A"""
    down, up = pick(MCB, '32A, C Curve'), pick(MCCB, '100A, TM, DPX3 160')
    result = selectivity_limit(down, up, 6000)
    assert (result.is_a, result.result) == (4000, 'Partial')
    assert result.method == 'Maker selectivity table, Legrand F01591EN/02'
    assert result.note == '400 V selectivity table used at 415 V'
    assert selectivity_limit(down, up, 3900).result == 'Total'
    parts = status_intervals(down, up, 6000)
    assert [part.status for part in parts if part.i_hi > 4001] == ['not_selective']
    assert max(part.i_hi for part in parts if part.status == 'selective') == pytest.approx(4000, rel=1e-3)
    down.model.data_struct.pop('library')
    assert selectivity_limit(down, up, 6000).is_a == pytest.approx(800, rel=1e-3)


def test_curves_that_overlap_at_0_1_s_are_not_selective_with_a_table():
    """DX3 C40 below DPX3 160 63 A: 3 kA in the table, but both may trip on overload"""
    down, up = pick(MCB, '40A, C Curve'), pick(MCCB, '63A, TM, DPX3 160')
    assert table_limit(down, up).is_a == 3000
    result = selectivity_limit(down, up, 2000)
    assert (result.result, result.method) == ('Not selective', 'Curves')


@pytest.fixture
def fixed_table(monkeypatch):
    """Point curve devices with a table value given by the test"""
    def use(limit):
        monkeypatch.setattr(selectivity, 'table_limit', lambda down, up, ratio=1.0: limit)
    return use


def _pair():
    return (Device(model(*MCB_C16), None, isc_a=10000, in_a=16),
            Device(model(*MCCB_250), None, isc_a=50000, in_a=250))


@pytest.mark.parametrize('table_a, result', [(1500, 'Partial'), (5000, 'Partial'), (10000, 'Total')])
def test_table_value_decides_below_and_above_the_overlap_of_the_curves(fixed_table, table_a, result):
    """The curves meet at 2 kA. A lower value of the maker counts as well."""
    fixed_table(TableLimit(table_a, 'Maker 1'))
    down, up = _pair()
    found = selectivity_limit(down, up, 9000)
    assert found.result == result and found.is_a == table_a
    selective = [part for part in status_intervals(down, up, 9000) if part.status == 'selective']
    assert selective[-1].i_hi == pytest.approx(min(table_a, 9000), rel=1e-3)


def test_table_goes_before_the_let_through_data_and_icw_stays_a_limit(fixed_table):
    from gelectrical.model.shortcircuitdata import ShortCircuitData
    down, up = _pair()
    down.sc = ShortCircuitData(block(), 16, 0.415)
    assert selectivity_limit(down, up, 5000).method == 'Peak'
    fixed_table(TableLimit(3000, 'Maker 1'))
    assert selectivity_limit(down, up, 5000).is_a == 3000
    fixed_table(TableLimit(10000, 'Maker 1'))
    up.sc = ShortCircuitData(block(limiting=False, icw={'ka': 4, 't_s': 1}, charts=[]), 250, 0.415)
    found = selectivity_limit(down, up, 5000)
    assert (found.is_a, found.method) == (4000, 'Short-time delay')


def test_earth_fault_check_uses_the_table_for_the_line_releases(fixed_table):
    down, up = _pair()
    pair = earthselectivity.EarthPair(('up',), down, up, 1.0, 1.0, 1.0, None)
    states = lambda: {part.status for part in earthselectivity.earth_intervals(pair, 1000, 6000)}
    assert states() == {'selective', 'not_proven'}
    fixed_table(TableLimit(5000, 'Maker 1'))
    parts = earthselectivity.earth_intervals(pair, 1000, 6000)
    assert [part.status for part in parts][-1] == 'not_selective' and states() == {'selective', 'not_selective'}
    assert parts[-1].i_lo == pytest.approx(5000, rel=1e-3)


def test_computed_is_is_not_above_the_tables(monkeypatch):
    """Without the tables no pair of them gets a higher Is (backlog C54)"""
    names = {'mcb_legrand/params_b.json': (MCB, '%gA, B Curve'), 'mcb_legrand/params_c.json': (MCB, '%gA, C Curve'),
             'mcb_legrand/params_d.json': (MCB, '%gA, D Curve')}
    picked, checked = {}, 0
    tables = read_tables(FOLDER)
    monkeypatch.setattr(selectivity, 'table_limit', lambda *_args: None)
    for table in tables:
        frame = 160 if any('dpx3_160' in name for name in table['up_curves']) else 250
        unit = 'MP-Sg' if any('_sg_' in name for name in table['up_curves']) else 'TM'
        for (up_in, down_in), value in table['cells'].items():
            up_item = (MCCB, '%gA, %s, DPX3 %d' % (up_in, unit, frame))
            if up_item not in picked:
                picked[up_item] = pick(*up_item, **({'i_m': 10} if unit == 'MP-Sg' else {}))
            for curve in table['down_curves']:
                category, item = names[curve]
                down_item = (category, item % down_in)
                if down_item not in picked:
                    picked[down_item] = pick(*down_item)
                found = selectivity_limit(picked[down_item], picked[up_item], 10000)
                assert found.is_a <= (10000 if value == 'T' else value*1000)*(1 + 1e-9)
                checked += 1
    assert checked > 250


# The name of the curve file

def test_library_item_keeps_the_name_of_its_curve_file():
    breaker = _library_pick('element_circuitbreaker', MCB, '32A, C Curve')
    assert breaker.fields['pcurve_l']['value']['library'] == 'mcb_legrand/params_c.json'
    fuse = _library_pick('element_fuse', 'gG fuse - DIN - HN - L&T', '100A, gG-DIN-HN')
    assert fuse.line_protection_model.library == 'fuse_lnt/100_1.csv'
    assert ProtectionModel.new_from_data(breaker.fields['pcurve_l']['value']).library == 'mcb_legrand/params_c.json'
    # Only the line protection has it, and other curves keep their stored form
    ground = _library_pick('element_circuitbreaker', MCCB, '100A, TM-ELM, DPX3 160')
    assert 'library' not in ground.fields['pcurve_g']['value']
    assert 'library' not in model(*MCB_C16).data_struct


def test_only_bundled_curve_files_name_the_device(monkeypatch, tmp_path):
    """A user row with a bundled curve file is that device. A curve file of the
    user library with the same name may be another one."""
    import shutil
    from gelectrical.core import paths
    from gelectrical.core.database import load_library, validate_database_item
    bundled = abs_path('database', 'cb.csv')
    with open(bundled, encoding='utf-8') as source:
        lines = source.read().splitlines()
    row = next(line for line in lines if line.startswith('32A, C Curve;' + MCB + ';'))
    (tmp_path / 'cb.csv').write_text('\n'.join([lines[0], row.replace('32A, C Curve;', 'Own;', 1)]), encoding='utf-8')
    monkeypatch.setattr(paths, 'USER_LIBRARY_DIR', str(tmp_path))
    fields = _library_pick('element_circuitbreaker', MCB, '32A, C Curve').fields

    def curve():
        return validate_database_item(fields, load_library(bundled)[MCB]['Own'], bundled)['pcurve_l']

    assert curve()['library'] == 'mcb_legrand/params_c.json'
    (tmp_path / 'mcb_legrand').mkdir()
    shutil.copy(abs_path('database', 'mcb_legrand', 'params_c.json'), tmp_path / 'mcb_legrand')
    assert 'library' not in curve()


def test_curve_file_with_a_wrong_library_name_is_refused():
    value = dict(model(*MCB_C16).data_struct)
    assert validate_protection_data_struct(value, 'pcurve_l')
    assert not validate_protection_data_struct({**value, 'library': ['x']}, 'pcurve_l')
