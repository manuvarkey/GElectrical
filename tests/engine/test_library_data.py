# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks of the values of every bundled equipment library (CSV files of
``gelectrical/database/``): names, empty cells, value ranges and curve files."""

import collections
import csv
import glob
import json
import logging
import math
import os
import re
import sys

import pytest

from gelectrical.model.project import ProjectModel  # first, as elementmodel first is circular
from gelectrical.core import paths
from gelectrical.core.database import (LOAD_PROFILE_BASIS, METADATA_COLUMNS, parse_bool, parse_data_reference, parse_number, validate_database_item)
from gelectrical.core.fields import loadprofile_blank_fields, new_project_settings
from gelectrical.elementmodel import registry
from gelectrical.persistence import gepro

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'tools', 'library'))
import load_profiles  # noqa: E402
from order import CATEGORIES, rating, sort_rows  # noqa: E402

DATABASE = paths.abs_path('database')
FILES = sorted(os.path.basename(path) for path in glob.glob(os.path.join(DATABASE, '*.csv')))

# Rows with the same category and name, of which only the last can be chosen
KNOWN_DUPLICATES = set()

# Numeric columns that may be empty (loaded as 0 = no value), with the reason
MAY_BE_EMPTY = {
    'cable_iec.csv': {'c_nf_per_km': 'conduit wires, no published capacitance',
                      'armour_cross_section': 'cables without armour'},
    'line.csv': {'phase_sc_current_rating': '1 s ratings of the pandapower rows, backlog C42',
                 'cpe_sc_current_rating': 'as phase_sc_current_rating',
                 'return_distance_mm': 'lines with a return conductor in the cable'},
}

# The items were of 110 kV, which the library leaves out. A user library can still add some
NO_ITEMS = {'transformer3w.csv'}


def rows_of(filename):
    with open(os.path.join(DATABASE, filename), encoding='utf-8', newline='') as fileobj:
        return list(csv.DictReader(fileobj, delimiter=';'))


def fields_by_file():
    """Fields of the elements that use each library"""
    out = {'load_profiles.csv': [loadprofile_blank_fields]}
    for cls in registry.ELEMENT_MODELS.values():
        element = cls(project_settings=new_project_settings())
        if element.database_path:
            out.setdefault(os.path.basename(element.database_path), []).append(element.fields)
    return out


FIELDS = fields_by_file()


def where(row):
    return '%s / %s' % (row['item_category'], row['item_name'])


def test_every_library_file_has_an_element():
    assert set(FILES) == set(FIELDS)


@pytest.mark.parametrize('filename', FILES)
def test_rows_are_complete(filename):
    """Every row has as many cells as the header, a category and a name"""
    rows = rows_of(filename)
    assert bool(rows) == (filename not in NO_ITEMS)
    for row in rows:
        assert None not in row and None not in row.values(), where(row)
        assert row['item_name'].strip() and row['item_category'].strip()
        assert row['item_name'] == row['item_name'].strip() and row['item_category'] == row['item_category'].strip()


@pytest.mark.parametrize('filename', FILES)
def test_names_are_unique_in_a_category(filename):
    """The loader keeps one item for each name, so a second row would be lost"""
    counts = collections.Counter((row['item_category'], row['item_name']) for row in rows_of(filename))
    duplicates = {(filename, *key) for key, count in counts.items() if count > 1}
    assert duplicates <= KNOWN_DUPLICATES


@pytest.mark.parametrize('filename', FILES)
def test_names_and_order_follow_the_scheme(filename):
    """ADR 0090: short category names in the order of tools/library/order.py,
    items sorted by the rating that their name starts with"""
    rows = rows_of(filename)
    assert {row['item_category'] for row in rows} == set(CATEGORIES[filename])
    assert max(map(len, CATEGORIES[filename]), default=0) <= 40
    assert [where(row) for row in rows] == [where(row) for row in sort_rows(filename, rows)]
    for row in rows:
        if filename == 'load_profiles.csv':
            # Building, space and load
            assert len(row['item_name'].split(' - ')) == 3 and row['name'] == row['item_name'], where(row)
        else:
            assert rating(row['item_name']), where(row)


# Column that holds the rating, and its value in A, W, VA, VAr or sq.mm for one unit of the column
RATING_COLUMN = {'cable_iec.csv': ('conductor_cross_section', 1), 'capacitor.csv': ('q_kvar', -1000), 'cb.csv': ('In', 1),
                 'fuse.csv': ('In', 1), 'generator.csv': ('sn_mva', 1e6), 'line_busbar.csv': ('max_i_ka', 1000),
                 'motor.csv': ('p_kw', 1000), 'motor1ph.csv': ('p_kw', 1000), 'transformer.csv': ('sn_mva', 1e6),
                 'transformer3w.csv': ('sn_hv_mva', 1e6), 'transformer_1ph.csv': ('sn_kva', 1000)}


@pytest.mark.parametrize('filename', RATING_COLUMN)
def test_the_rating_in_the_name_is_the_rating_of_the_row(filename):
    # 1 %: rounded ratings
    column, factor = RATING_COLUMN[filename]
    for row in rows_of(filename):
        assert rating(row['item_name']) == pytest.approx(float(row[column])*factor, rel=0.01), where(row)


def test_voltages_in_transformer_names_are_those_of_the_row():
    for row in rows_of('transformer.csv'):
        hv, lv = (float(value)*(1 if unit == 'kV' else 0.001)
                  for value, unit in re.findall(r'([\d.]+)(kV|V)\b', row['item_name']))
        assert (hv, lv) == pytest.approx((float(row['vn_hv_kv']), float(row['vn_lv_kv'])), rel=0.005), where(row)


def test_load_profile_file_matches_the_tables():
    with open(load_profiles.TARGET, encoding='utf-8') as fileobj:
        current = fileobj.read()
    assert load_profiles.library_text(current) == current


def test_every_load_profile_has_a_basis():
    """What 1.0 stands for. A basis that needs care is part of the name, which goes into the project"""
    marks = {'Running hours': 'running hours)', 'Peak demand': 'of peak)'}
    for row in rows_of('load_profiles.csv'):
        assert row['basis'] in LOAD_PROFILE_BASIS, where(row)
        for basis, mark in marks.items():
            assert row['item_name'].endswith(mark) == (row['basis'] == basis), where(row)
        if row['basis'] == 'Peak demand':
            assert max(float(row[str(hour)]) for hour in range(24)) == 1, where(row)


@pytest.mark.parametrize('filename', FILES)
def test_cells_convert_and_required_numbers_are_given(filename):
    may_be_empty = MAY_BE_EMPTY.get(filename, {})
    for fields in FIELDS[filename]:
        for row in rows_of(filename):
            for code, text in row.items():
                if code in ('item_name', 'item_category', *METADATA_COLUMNS):
                    continue
                data_type = fields[code]['type']
                if data_type in ('int', 'float'):
                    assert text.strip() or code in may_be_empty, (where(row), code)
                    parse_number(text, data_type)
                elif data_type == 'bool':
                    parse_bool(text)
                if data_type == 'str' and fields[code].get('selection_list') and filename not in ('cb.csv', 'fuse.csv'):
                    assert text in fields[code]['selection_list'], (where(row), code)


# The sources of generator.csv are in source/generator.csv and source/generator_alternators.csv
@pytest.mark.parametrize('filename', [name for name in FILES if name != 'generator.csv'])
def test_every_row_names_its_source(filename):
    """Standard and table, or maker, catalogue and edition. A row whose origin
    is not known says so ("not recorded")"""
    for row in rows_of(filename):
        assert len(row['source'].strip()) >= 10, where(row)


def test_the_source_is_shown_but_not_applied():
    fields = {'p_kw': {'type': 'float'}}
    assert validate_database_item(fields, {'p_kw': '4', 'source': 'IS 12615'}, '/library/mine.csv') == {'p_kw': 4}


def test_columns_that_may_be_empty_are_listed_only_where_needed():
    for filename, codes in MAY_BE_EMPTY.items():
        for code in codes:
            assert any(not row[code].strip() for row in rows_of(filename)), (filename, code)


# -- value ranges ----------------------------------------------------------------------

@pytest.mark.parametrize('filename', ['motor.csv', 'motor1ph.csv'])
def test_motor_values(filename):
    for row in rows_of(filename):
        assert float(row['p_kw']) > 0, where(row)
        assert 0 < float(row['efficiency']) <= 100, where(row)
        assert 0 < float(row['cos_phi']) <= 1, where(row)
        assert 3 <= float(row['k']) <= 10, where(row)
        assert float(row.get('rx', 0.42)) > 0, where(row)
        assert row['item_name'].startswith('%gkW, ' % float(row['p_kw'])), where(row)


def test_transformer_values():
    for row in rows_of('transformer.csv'):
        v = {code: float(row[code]) for code in ('sn_mva', 'vn_hv_kv', 'vn_lv_kv', 'vn_lv_sys_kv', 'vk_percent',
                                                 'vkr_percent', 'vk0_percent', 'vkr0_percent', 'pfe_kw', 'i0_percent')}
        assert v['sn_mva'] > 0 and v['vn_hv_kv'] >= v['vn_lv_kv'] > 0, where(row)
        assert 0 < v['vkr_percent'] < v['vk_percent'] < 25, where(row)
        assert 0 < v['vkr0_percent'] < v['vk0_percent'] < 25, where(row)
        # The no-load current has the core loss as its active part
        assert v['pfe_kw']/(v['sn_mva']*1000)*100 <= v['i0_percent']*1.0001 < 10, where(row)
        assert 0.9 < v['vn_lv_sys_kv']/v['vn_lv_kv'] <= 1.05, where(row)


def test_three_winding_transformer_values():
    for row in rows_of('transformer3w.csv'):
        for side in ('hv', 'mv', 'lv'):
            assert float(row['sn_%s_mva' % side]) > 0 and float(row['vn_%s_kv' % side]) > 0
            assert 0 < float(row['vkr_%s_percent' % side]) < float(row['vk_%s_percent' % side]), where(row)


def test_protection_device_values():
    for filename in ('cb.csv', 'fuse.csv'):
        for row in rows_of(filename):
            assert float(row['In']) > 0 and float(row['Isc']) > 0, where(row)
            assert float(row.get('I0') or 1) > 0, where(row)


def test_line_values():
    for row in rows_of('line.csv'):
        for code in ('r_ohm_per_km', 'x_ohm_per_km', 'max_i_ka', 'r0n_ohm_per_km', 'r0g_ohm_per_km'):
            assert float(row[code]) > 0, (where(row), code)
        assert float(row['c_nf_per_km']) >= 0
        assert float(row['r_temp_degree']) <= float(row['working_temp_degree']) < float(row['endtemp_degree']), where(row)
    for row in rows_of('line_busbar.csv'):
        assert all(float(row[code]) > 0 for code in ('r_ohm_per_km', 'x_ohm_per_km', 'max_i_ka', 'i_cw', 'i_pk')), where(row)
        assert float(row['i_pk']) > float(row['i_cw']), where(row)
    for row in rows_of('line_custom.csv'):
        area, diameter = float(row['conductor_cross_section']), float(row['dims_dia'])
        # A stranded conductor needs more room than its metal
        assert 0 < area < math.pi/4*diameter**2, where(row)
        assert 0 < float(row['max_i_ka']) < 2, where(row)


def test_load_profiles_are_diversity_factors():
    for row in rows_of('load_profiles.csv'):
        assert all(0 <= float(row[str(hour)]) <= 1 for hour in range(24)), where(row)


# -- curve files -----------------------------------------------------------------------

def test_every_curve_reference_resolves():
    checked = 0
    for filename in FILES:
        for row in rows_of(filename):
            for code in ('pcurve_l', 'pcurve_g'):
                if not row.get(code):
                    continue
                subdir, data, params = parse_data_reference(row[code])
                with open(os.path.join(DATABASE, subdir, params), encoding='utf-8') as fileobj:
                    assert 'data' in json.load(fileobj), where(row)
                assert not data or os.path.isfile(os.path.join(DATABASE, subdir, data)), where(row)
                checked += 1
    assert checked > 300


@pytest.mark.parametrize('filename', FILES)
def test_loading_every_item_logs_no_error(filename, caplog):
    path = os.path.join(DATABASE, filename)
    with caplog.at_level(logging.ERROR):
        for fields in FIELDS[filename]:
            for row in rows_of(filename):
                item = {code: text for code, text in row.items() if code not in ('item_name', 'item_category')}
                validate_database_item(fields, item, path)
    assert not caplog.records


# -- conversions -----------------------------------------------------------------------

def test_text_cells_are_read_as_yes_or_no():
    assert [parse_bool(text) for text in ('True', 'yes', '1', ' true ')] == [True]*4
    assert [parse_bool(text) for text in ('False', 'no', '0', '', None)] == [False]*5
    with pytest.raises(ValueError):
        parse_bool('maybe')


def test_failed_conversions_are_logged(caplog):
    fields = {'a': {'type': 'float'}, 'b': {'type': 'int'}, 'c': {'type': 'bool'}, 'd': {'type': 'float'},
              'e': {'type': 'bool'}, 'f': {'type': 'int'}, 'g': {'type': 'float'}}
    item = {'a': '1,5', 'b': '2.5', 'c': 'maybe', 'd': '', 'e': 'False', 'f': '4.0', 'g': 'nan'}
    with caplog.at_level(logging.ERROR):
        values = validate_database_item(fields, item, '/library/mine.csv')
    assert values == {'a': 0, 'b': 0, 'c': False, 'd': 0, 'e': False, 'f': 4, 'g': 0}
    messages = [record.getMessage() for record in caplog.records]
    assert len(messages) == 4 and all('mine.csv' in text for text in messages)
    assert "'1,5'" in messages[0]


# Items of 110 kV and above (C86, C108, C162)

REMOVED = {
    'transformer.csv': ('element_transformer', 'Power 110 to 380kV - pandapower', '100MVA, 220kV/110kV', {
        'sn_mva': '100', 'vn_hv_kv': '220', 'vn_lv_kv': '110', 'vn_lv_sys_kv': '110', 'vk_percent': '12', 'vkr_percent': '0.26',
        'pfe_kw': '55', 'i0_percent': '0.06', 'shift_degree': '0', 'vector_group': '', 'tap_min': '-9', 'tap_max': '9'}),
    'transformer3w.csv': ('element_transformer3w', 'Power 110kV - pandapower', '63/25/38MVA, 110kV/20kV/10kV', {
        'sn_hv_mva': '63', 'sn_mv_mva': '25', 'sn_lv_mva': '38', 'vn_hv_kv': '110', 'vk_hv_percent': '10.4'}),
    'line.csv': ('element_line', 'Overhead 220 to 380kV - pandapower', '490sq.mm, 490-AL1/64-ST1A, 380kV', {
        'designation': '490-AL1/64-ST1A 380.0', 'r_ohm_per_km': '0.059', 'x_ohm_per_km': '0.253', 'c_nf_per_km': '11', 'max_i_ka': '0.96',
        'type': 'Over Head', 'r0g_ohm_per_km': '0.059', 'x0g_ohm_per_km': '0.759'}),
}


def test_no_item_is_of_110_kv_or_more():
    for filename in ('transformer.csv', 'transformer3w.csv', 'line.csv'):
        for row in rows_of(filename):
            # '64/110kV' is one voltage, '220kV/110kV' are two. Ratings in MVA and kVA are no voltages
            assert all(float(value) < 110 for value in re.findall(r'([\d.]+)kV(?!A)', row['item_name'])), where(row)
            assert all(float(row[code]) < 110 for code in ('vn_hv_kv', 'vn_lv_kv') if code in row), where(row)
    # The items of 66 kV and below are still there
    assert max(float(row['vn_hv_kv']) for row in rows_of('transformer.csv')) == 33
    assert max(float(row['sn_mva']) for row in rows_of('transformer.csv')) == 12.5
    assert (len(rows_of('transformer.csv')), len(rows_of('line.csv'))) == (602, 91)


@pytest.mark.parametrize('filename', REMOVED)
def test_a_saved_project_keeps_the_values_of_an_item_that_is_gone(tmp_path, filename):
    """The file has the values and no name of a library item, so it does not need the library"""
    code, category, item, texts = REMOVED[filename]
    assert not [row for row in rows_of(filename) if (row['item_category'], row['item_name']) == (category, item)]
    project = ProjectModel()
    gepro.load_project(project, os.path.join(os.path.dirname(__file__), '..', 'projects', 'edge', 'unconnected.gepro'))
    element = registry.ELEMENT_MODELS[code](project_settings=new_project_settings())
    for field, value in validate_database_item(element.fields, texts, filename).items():
        element.fields[field]['value'] = value
    element.fields['ref']['value'] = 'OLD1'
    project.drawing_models[0].elements.append(element)
    gepro.save_project(project, str(tmp_path/'saved.gepro'))

    again = ProjectModel()
    gepro.load_project(again, str(tmp_path/'saved.gepro'))
    (found,) = [each for each in again.drawing_models[0].elements if each.fields.get('ref', {}).get('value') == 'OLD1']
    assert found.code == code

    def inputs(element):
        # The damage curve is worked out from the other values
        return {field: entry['value'] for field, entry in element.fields.items() if field != 'dcurve'}
    assert inputs(found) == inputs(element)
