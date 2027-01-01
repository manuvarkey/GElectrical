# SPDX-License-Identifier: GPL-3.0-or-later
"""Every line is worked out again when the project settings change"""

import pytest

from gelectrical.core import fields

from .test_earthing import new

LINES = {'element_line': {'return_distance_mm': 100, 'return_conductor': 'Not connected', 'x_ohm_per_km': 0.123},
         'element_line_cable': {'conductor_cross_section': 50, 'neutral_xsec': 0.5, 'x_ohm_per_km': 0.0814},
         'element_line_custom': {'dims_d1': 1.7},
         'element_line_bus': {'width_mm': 130, 'height_mm': 130, 'return_conductor': 'Not connected', 'x_ohm_per_km': 0.0456}}

# A result of each that depends on the frequency
REACTANCE = {'element_line': 'x0e_ohm_per_km', 'element_line_cable': 'x0n_ohm_per_km',
             'element_line_custom': 'x0g_ohm_per_km', 'element_line_bus': 'x0g_ohm_per_km'}


def settings(frequency):
    values = fields.new_project_settings()
    values['Simulation']['grid_frequency']['value'] = frequency
    return values


def stored_values(line):
    return {code: field['value'] for code, field in line.fields.items()}


@pytest.mark.parametrize('code', LINES)
def test_line_after_a_change_of_the_frequency_equals_a_line_made_with_it(code):
    line, expected = new(code, ref='W1'), new(code, ref='W1')
    expected.kwargs['project_settings'] = settings(60)
    for element in (line, expected):
        for field, value in LINES[code].items():
            element.set_text_field_value(field, value)
    before = stored_values(line)
    line.project_settings_changed(settings(60))
    after = stored_values(line)
    assert after == stored_values(expected)
    assert after[REACTANCE[code]] > before[REACTANCE[code]]
    # What the user typed stays
    assert {field: after[field] for field in LINES[code]} == LINES[code]
    # And back again
    line.project_settings_changed(settings(50))
    assert stored_values(line) == before


@pytest.mark.parametrize('code', LINES)
def test_line_is_worked_out_once(code, monkeypatch):
    line, calls = new(code, ref='W1'), []
    work_out = type(line).calculate_parameters
    monkeypatch.setattr(type(line), 'calculate_parameters', lambda self: (calls.append(1), work_out(self)))
    line.project_settings_changed(settings(60))
    assert len(calls) == 1
