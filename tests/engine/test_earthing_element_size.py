# SPDX-License-Identifier: GPL-3.0-or-later
"""Size of the pieces that the electrodes of an earthing layout are divided into (ADR 0080 D5)"""

from types import SimpleNamespace

import pytest

from gelectrical.design.earthing import layout as layouts, solver

ELECTRODES = {
    'short rod': ('rod', {'length': 1.2, 'diameter': 16.0}, None),
    'rod': ('rod', {'length': 3.0, 'diameter': 16.0}, None),
    'small plate': ('plate', {'width': 0.3, 'height': 0.3}, None),
    'plate': ('plate', {'width': 1.2, 'height': 0.6}, None),
    'short strip': ('strip', {'width': 50.0}, [[0, 0], [1, 0], [1, 1]]),
    'mesh': ('mesh', {'length_x': 10.0, 'length_y': 10.0}, None),
}


def _solve(kind, element_size=0.0):
    code, values, points = ELECTRODES[kind]
    project = SimpleNamespace(fields={'Earthing': {'soil_resistivity': {'value': 100.0}}},
                              earth_networks={'N1': {'name': 'N1', 'r_earth': 1.0}})
    layout = layouts.new_layout('Site')
    layout['networks'] = ['N1']
    record = {'type': code, 'network': 'N1', 'values': dict(values, element_size=element_size)}
    if points:
        record['points'] = points
    layout['electrodes'] = [layouts.make_electrode(layout, record)]
    solved = solver.solve(project, layout)
    return float(solved.model.resistance_matrix()[0][0]), solved


@pytest.mark.parametrize('kind, fine', [('short rod', 0.03), ('rod', 0.05), ('small plate', 0.01), ('plate', 0.02),
                                        ('short strip', 0.05), ('mesh', 0.1)])
def test_default_size_is_fine_enough(kind, fine):
    """The resistance with the default values is within 1.5 % of one with much smaller pieces"""
    default, solved = _solve(kind)
    assert default == pytest.approx(_solve(kind, fine)[0], rel=0.015)
    assert solved.check < solver.CHECK_LIMIT


def test_size_of_each_electrode():
    def size(**values):
        return layouts.element_size({'values': {'element_size': 0.5}},
                                    {'type': 'rod', 'values': dict({'length': 3.0, 'diameter': 16.0, 'element_size': 0.0, 'backfill': 'None'}, **values)})
    assert size(length=1.2) == pytest.approx(0.12)
    assert size(length=20.0) == 0.5
    # The value of the electrode is used as it is
    assert size(length=1.2, element_size=0.6) == 0.6
    # No piece is shorter than 1.5 times the radius
    assert size(length=0.5, diameter=200.0) == size(length=0.5, diameter=200.0, element_size=0.01) == pytest.approx(0.15)
