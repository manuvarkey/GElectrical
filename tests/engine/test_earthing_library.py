# SPDX-License-Identifier: GPL-3.0-or-later
"""How GElectrical uses the ``earthing`` library (ADR 0100): layouts against published values, and what the design
module needs from it. The library has its own tests and validation cases, which are not repeated here."""

import importlib.metadata
import math
import subprocess
import sys
from types import SimpleNamespace

import earthing as library
import numpy as np
import pytest

from gelectrical.design.earthing import geometry, layout as layouts, results, solver


def _solve(electrodes, rho=100.0, networks=('A',)):
    """``(layout, solution)`` of electrodes ``(type, values)``, ``(type, values, network)`` or with points as a fourth
    item"""
    project = SimpleNamespace(fields={'Earthing': {'soil_resistivity': {'value': rho}}},
                              earth_networks={uid: {'name': uid, 'r_earth': 1.0} for uid in networks})
    layout = layouts.new_layout('Site')
    layout['networks'] = list(networks)
    for code, values, *more in electrodes:
        record = {'type': code, 'values': values, 'network': more[0] if more else 'A'}
        if len(more) > 1:
            record['points'] = more[1]
        layout['electrodes'].append(layouts.make_electrode(layout, record))
    return layout, solver.solve(project, layout)


def _resistance(*electrodes):
    return _solve(electrodes)[1].model.resistance_matrix()[0, 0]


def test_version_stored_with_a_solution():
    assert solver.LIBRARY_VERSION == importlib.metadata.version('earthing')


def test_matplotlib_is_not_loaded():
    code = ('import sys; import gelectrical.design.earthing.solver, gelectrical.design.earthing.voltagemaps; '
            'assert "matplotlib" not in sys.modules')
    subprocess.run([sys.executable, '-c', code], check=True)


# Layouts against published values ---------------------------------------------

@pytest.mark.parametrize('diameter', [16.0, 50.0, 100.0])
def test_rod_formula(diameter):
    r = _resistance(('rod', {'depth': 0.0, 'length': 3.0, 'diameter': diameter}))
    assert r == pytest.approx(library.resistance_pipe(100, 3, diameter/1000), rel=.02)


def test_strip_formula():
    r = _resistance(('strip', {'width': 50.0}, 'A', [[0, 0], [20, 0]]))
    assert r == pytest.approx(library.resistance_strip(100, 20, .5, .05), rel=.03)


@pytest.mark.parametrize('rods, resistance, touch', [(False, 2.67, 984.3), (True, 2.52, 756.2)])
def test_ieee_80_annex_b(rods, resistance, touch):
    """Examples 1 and 2: 70 m x 70 m grid of 10 mm conductors, with 20 rods of 7.5 m in the second. The touch voltage
    is at the centre of the corner mesh, 6 to 8 % below the published one (ADR 0100)"""
    electrodes = [('mesh', {'length_x': 70.0, 'length_y': 70.0, 'n_x': 11, 'n_y': 11, 'conductor': 'Round',
                            'diameter': 10.0, 'element_size': 1.0})]
    if rods:
        electrodes += [('rod', {'x': float(x), 'y': float(y), 'length': 7.5, 'diameter': 16.0})
                       for x in range(0, 71, 14) for y in range(0, 71, 14) if x in (0, 70) or y in (0, 70)]
    model = _solve(electrodes, rho=400.0)[1].model
    model.set_currents([1908])
    assert model.resistance_matrix()[0, 0] == pytest.approx(resistance, rel=.02)
    assert model.V[0] - model.surface_potential_points([3.5], [3.5])[0] == pytest.approx(touch, rel=.09)


# Settled values of an independent calculation: charge on rings around the pipe, without end faces, and its image
# above the surface (100 Ohm.m, top 0.5 m deep)
@pytest.mark.parametrize('length, diameter, settled', [
    (3.0, 300.0, 16.285), (2.0, 500.0, 17.464), (1.0, 200.0, 36.301), (0.5, 100.0, 69.641), (0.5, 200.0, 51.917),
    (0.3, 100.0, 91.033), (1.0, 1000.0, 17.715)])
@pytest.mark.parametrize('element_size', [0.0, 0.01])
def test_thick_pipes(length, diameter, settled, element_size):
    """With pieces shorter than the radius the library leaves some out. The resistance was up to 11 % too low then, and
    the highest current density up to 6 times too high"""
    layout, solved = _solve([('rod', {'length': length, 'diameter': diameter, 'element_size': element_size})])
    assert solved.model.resistance_matrix()[0, 0] == pytest.approx(settled, rel=.015)
    assert results.elements(layout, solved)['surface'].sum() == pytest.approx(geometry.surface(layout['electrodes'][0]))


# What the design module needs ---------------------------------------------------

def test_turned_plate_has_the_same_resistance():
    r = [_resistance(('plate', {'width': 1.2, 'height': 1.2, 'angle': angle})) for angle in (0.0, 30.0, 45.0, 90.0)]
    assert r == pytest.approx([r[0]]*4, rel=1e-6)


@pytest.mark.parametrize('angle', [90, 45, 10])
def test_crossing_strips(angle):
    """Two pieces on each other must not make the equations singular"""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    r = [_resistance(('strip', {'element_size': size}, 'A', [[-1, 0], [1, 0]]),
                     ('strip', {'element_size': size}, 'A', [[-c, -s], [c, s]])) for size in (.4, .25, .22, .1)]
    assert max(r)/min(r) < 1.2


def test_matrix_shares_and_other_currents():
    """The element currents for 1 A into each network give the results for any currents, without solving again"""
    layout, solved = _solve([('mesh', {}), ('rod', {'x': 15.0, 'y': 5.0}, 'B'), ('rod', {'x': 15.0, 'y': 9.0}, 'B')],
                            networks=('A', 'B'))
    r = solved.model.resistance_matrix()
    assert r == pytest.approx(r.T) and 0 < r[0, 1] < min(r[0, 0], r[1, 1])
    shares = solved.electrode_shares()
    assert np.sum(list(shares.values()), axis=0) == pytest.approx([1, 1])
    assert shares[layout['electrodes'][0]['uid']] == pytest.approx([1, 0], abs=1e-8)
    solved.model.set_currents([100j, -30j])
    assert solved.model.V == pytest.approx(r @ [100j, -30j])


@pytest.mark.parametrize('electrode', [
    ('rod', {'diameter': 20.0}), ('plate', {'width': 0.8, 'height': 0.5}), ('strip', {'width': 50.0}, 'A', [[0, 0], [6, 0]]),
    ('strip', {'conductor': 'Round', 'diameter': 12.0}, 'A', [[0, 0], [6, 0]])])
def test_surface_of_the_elements(electrode):
    layout, solved = _solve([electrode])
    assert results.elements(layout, solved)['surface'].sum() == pytest.approx(geometry.surface(layout['electrodes'][0]))


def test_networks_that_touch_are_an_error():
    with pytest.raises(layouts.LayoutError, match=r'touch at x = 10\.00 m, y = 5\.00 m, 0\.50 m deep: Main and rod or'):
        _solve([('mesh', {'name': 'Main'}), ('rod', {'x': 10.0, 'y': 5.0, 'depth': 0.0}, 'B')], networks=('A', 'B'))
