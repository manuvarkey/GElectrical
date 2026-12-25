# SPDX-License-Identifier: GPL-3.0-or-later
"""The motor library against the tables of IS 12615 (tools/library/)"""

import importlib.util
import math
import os

import pytest

import gelectrical.model.project  # noqa: F401  (import order: elementmodel first is circular)
from gelectrical.core.database import load_database, validate_database_item
from gelectrical.core.fields import new_project_settings
from gelectrical.elementmodel.load import Motor3ph, motor_rated_current

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_spec = importlib.util.spec_from_file_location('library_motors', os.path.join(ROOT, 'tools', 'library', 'motors.py'))
motors = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(motors)


def _library_motor(category, name):
    motor = Motor3ph(project_settings=new_project_settings())
    item = load_database(motor.database_path)[category][name]
    for code, value in validate_database_item(motor.fields, item, motor.database_path).items():
        motor.fields[code]['value'] = value
    motor.calculate_parameters()
    return motor


def test_library_file_matches_the_tables():
    with open(motors.TARGET, encoding='utf-8') as fileobj:
        assert fileobj.read() == motors.to_text(motors.motor_rows())


def test_every_motor_draws_the_full_load_current_of_the_standard():
    """The rated current worked out from power, efficiency and power factor is
    the full-load current of IS 12615 at 415 V, within the rounding of the
    power factor to three decimals"""
    tables = {'IE1': motors.read_table('is12615_2011.csv'), '2018': motors.read_table('is12615_2018.csv')}
    checked = 0
    for row in motors.motor_rows():
        kw, poles = float(row['p_kw']), int(row['item_name'].split(', ')[1].rstrip('P'))
        ie = row['item_name'].rsplit(', ', 1)[1]
        if 'ABB' in row['item_name']:
            # Maker rows: the printed rated current at 400 V, which is rounded
            printed = float(motors.read_table('abb_m3bp_ie4.csv')[(poles, kw)]['in_a'])
            current = kw*1000/(math.sqrt(3)*400*float(row['efficiency'])/100*float(row['cos_phi']))
            assert current == pytest.approx(printed, rel=0.015), row['item_name']
            continue
        table = tables['IE1'] if ie == 'IE1' or kw == 125 else tables['2018']
        flc = float(table[(poles, kw)]['flc_a'])
        current = kw*1000/(math.sqrt(3)*415*float(row['efficiency'])/100*float(row['cos_phi']))
        assert current == pytest.approx(flc, rel=0.002), row['item_name']
        checked += 1
    assert checked > 300


@pytest.mark.parametrize('category, name, flc', [
    ('IE2 (High efficiency)', '0.37kW, 4P, IE2', 1.4),   # IS 12615:2018 Table 2
    ('IE3 (Premium efficiency)', '7.5kW, 4P, IE3', 15.4),
    ('IE3 (Premium efficiency)', '30kW, 2P, IE3', 55),   # Table 1
    ('IE4 (Super premium efficiency)', '0.12kW, 6P, IE4', 0.73),  # Table 3
    ('IE4 (Super premium efficiency)', '375kW, 4P, IE4', 653),
])
def test_motor_element_rated_current(category, name, flc):
    motor = _library_motor(category, name)
    assert motor_rated_current(motor.fields) == pytest.approx(flc, rel=0.002)
