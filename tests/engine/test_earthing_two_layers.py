# SPDX-License-Identifier: GPL-3.0-or-later
"""Soil in two layers in the earthing design (ADR 0102): resistances against a calculation without the ``earthing``
library, the limits of equal, very deep and very thin layers, and which soil value the other results use"""

import json
import math
from types import SimpleNamespace

import earthing as library
import numpy as np
import pytest
import scipy.special

from gelectrical.design.earthing import geometry, layout as layouts, permissible, results, soilsection, solver, voltagemaps

GRID = [('mesh', {'length_x': 20.0, 'length_y': 20.0, 'n_x': 5, 'n_y': 5, 'depth': 0.5})] + [
    ('rod', {'x': x, 'y': y, 'length': 6.0, 'depth': 0.5}) for x in (0.0, 20.0) for y in (0.0, 20.0)]


def _site(electrodes=(), upper=None, lower=None, depth=None, **values):
    """``(project, layout)``. ``lower`` None: own uniform value ``upper``; both None: the project value of 100 Ohm.m"""
    project = SimpleNamespace(fields={'Earthing': {'soil_resistivity': {'value': 100.0}}},
                              earth_networks={'A': {'name': 'A', 'r_earth': 1.0}})
    layout = layouts.new_layout('Site')
    layout['networks'] = ['A']
    if lower is not None:
        values = dict(values, soil=layouts.SOIL_TWO_LAYERS, rho_upper=upper, rho_lower=lower, layer_depth=depth)
    elif upper is not None:
        values = dict(values, soil=layouts.SOIL_OWN, rho=upper)
    layout['values'] = layouts.check_values(layouts.LAYOUT_FIELDS, values, layout['values'])
    for code, item in electrodes:
        layout['electrodes'].append(layouts.make_electrode(layout, {'type': code, 'values': item, 'network': 'A'}))
    return project, layout


def _resistance(*args, **values):
    return solver.solve(*_site(*args, **values)).model.resistance_matrix()[0, 0]


# A calculation without the library -------------------------------------------

def _reaction(lam, z, s, upper, lower, h):
    """What the ground surface and the lower layer add to the potential at depth z of a point source at depth s (x 4 pi),
    for each wave number ``lam``. In layer 1 it is A exp(-lam z) + B exp(lam (z - h)), in layer 2 C exp(-lam (z - h)).
    A, B and C follow from: no current through the surface; the same potential and the same current on both sides of
    the boundary."""
    in_upper = s <= h
    e, near = np.exp(-lam*h), np.exp(-lam*abs(h - s))
    m = np.zeros(lam.shape + (3, 3))
    m[:, 0, 0], m[:, 0, 1] = -1, e
    m[:, 1, 0], m[:, 1, 1], m[:, 1, 2] = e, 1, -1
    m[:, 2, 0], m[:, 2, 1], m[:, 2, 2] = -e/upper, 1/upper, 1/lower
    b = np.zeros(lam.shape + (3,))
    if in_upper:
        b[:, 0], b[:, 1], b[:, 2] = -upper*np.exp(-lam*s), -upper*near, near
    else:
        b[:, 1], b[:, 2] = lower*near, near
    a, b, c = np.linalg.solve(m, b[..., None])[..., 0].T
    if z <= h:
        return a*np.exp(-lam*z) + b*np.exp(lam*(z - h))
    return c*np.exp(-lam*(z - h))


def _rod(*args):
    """Resistance of a rod, see _rod_currents"""
    return 1/_rod_currents(*args)[1].sum()


def _rod_currents(length, radius, upper, lower, h, top, count=60):
    """``(depths, A)``: currents of the pieces of a rod at 1 V, with constant current density in each piece. The reaction of the layers is integrated
    numerically over the wave number, so no images are used."""
    # Step 1: pieces, divided at the boundary
    if top < h < top + length:
        first = max(4, round(count*(h - top)/length))
        edges = np.r_[np.linspace(top, h, first + 1), np.linspace(h, top + length, max(4, count - first) + 1)[1:]]
    else:
        edges = np.linspace(top, top + length, count + 1)
    middle, sizes = (edges[1:] + edges[:-1])/2, np.diff(edges)
    rho = np.where(middle < h, upper, lower)

    # Step 2: wave numbers and weights of the integration
    x, w = np.polynomial.legendre.leggauss(12)
    cuts = np.r_[0, np.geomspace(1e-3, 60/sizes.min(), 60)]
    lam = np.concatenate([(b - a)/2*x + (a + b)/2 for a, b in zip(cuts, cuts[1:])])
    weights = np.concatenate([(b - a)/2*w for a, b in zip(cuts, cuts[1:])])
    # Average of exp(+-lam z) over a piece, against its value at the middle
    average = [np.sinh(lam*size/2)/(lam*size/2) for size in sizes]

    # Step 3: potential of each piece for 1 A from each other one
    def primitive(u):
        return u*np.arcsinh(u/radius) - np.sqrt(u*u + radius*radius)

    p = np.empty((len(middle), len(middle)))
    for i, z in enumerate(middle):
        for j, s in enumerate(middle):
            p[i, j] = np.sum(weights*_reaction(lam, z, s, upper, lower, h)*average[i]*average[j])
            if (z < h) == (s < h):      # the direct effect; that on the other layer is all in the reaction
                a0, a1, b0, b1 = edges[i], edges[i + 1], edges[j], edges[j + 1]
                p[i, j] += rho[j]*(primitive(a1 - b0) - primitive(a1 - b1) - primitive(a0 - b0) + primitive(a0 - b1)
                                   )/(sizes[i]*sizes[j])
    return middle, 4*math.pi*np.linalg.solve(p, np.ones(len(middle)))


@pytest.mark.parametrize('length, diameter, upper, lower, depth, top', [
    (3.0, 20.0, 100.0, 20.0, 1.5, 0.0), (3.0, 20.0, 100.0, 1000.0, 1.5, 0.0), (6.0, 20.0, 103.0, 462.0, 3.14, 0.0),
    (3.0, 20.0, 100.0, 20.0, 5.0, 0.0),     # only in the upper layer
    (3.0, 16.0, 50.0, 500.0, 2.0, 3.0)])    # only in the lower layer
def test_rod_against_a_calculation_without_images(length, diameter, upper, lower, depth, top):
    r = _resistance([('rod', {'depth': top, 'length': length, 'diameter': diameter, 'element_size': length/60})],
                    upper, lower, depth)
    assert r == pytest.approx(_rod(length, diameter/2000, upper, lower, depth, top), rel=.003)


@pytest.mark.parametrize('source', [1.0, 3.0])     # in the upper and in the lower layer
@pytest.mark.parametrize('distance', [1.0, 5.0, 30.0])
def test_surface_potential_against_a_calculation_without_images(source, distance):
    """The maps, the voltages along a line and isolated metal all use the potential at the ground surface. At a distance a
    short rod is like a point."""
    solved = solver.solve(*_site([('rod', {'depth': source - .05, 'length': .1})], 100.0, 400.0, 2.0))
    solved.model.set_currents([10.0])
    lam = np.linspace(1e-6, 40/source, 400001)
    values = _reaction(lam, 0.0, source, 100.0, 400.0, 2.0)*scipy.special.j0(lam*distance)
    direct = 100.0/math.hypot(source, distance) if source < 2 else 0.0
    expected = 10/(4*math.pi)*(direct + np.trapezoid(values, lam))
    assert solved.model.surface_potential_points([distance], [0.0])[0] == pytest.approx(expected, rel=.003)


@pytest.mark.parametrize('lower', [20.0, 200.0, 500.0])
def test_rod_against_the_formula_of_chow(lower):
    """Chow, Elsherbiny and Salama, IEEE Trans. Power Delivery 11 (3), 1996: an estimate, up to about 10 % off here"""
    r = _resistance([('rod', {'depth': 0.0, 'length': 3.0, 'diameter': 20.0})], 100.0, lower, 1.5)
    assert r == pytest.approx(library.resistance_pipe_two_layer(100, lower, 1.5, 3, .02), rel=.1)


# Limits ----------------------------------------------------------------------

def test_equal_layers_are_uniform_soil():
    layered, uniform = _site(GRID, 103.0, 103.0, 3.14), _site(GRID, 103.0)
    solved = [solver.solve(*site) for site in (layered, uniform)]
    # The rods are divided at 3.14 m in the first one, so their elements are not quite the same
    r = [item.model.resistance_matrix()[0, 0] for item in solved]
    assert r[0] == pytest.approx(r[1], rel=1e-3)
    assert r[1] == pytest.approx(2.12, abs=.005)
    maps = [voltagemaps.voltage_map(*site, item, {'A': 100.0}, 'step')['max'] for site, item in
            zip((layered, uniform), solved)]
    assert maps[0] == pytest.approx(maps[1], rel=.01)


@pytest.mark.parametrize('soil', [(103.0,), (450.0, 100.0, 3.14)])
def test_maps_of_the_report_are_those_of_the_screen(soil):
    """The report works out the surface potential once for all maps, the screen for each map"""
    site = _site(GRID, *soil)
    solved = solver.solve(*site)
    maps, _profile = voltagemaps.report_maps(*site, solved, {'A': 100.0})
    assert set(maps) == set(voltagemaps.MAPS)
    for kind, found in maps.items():
        alone = voltagemaps.voltage_map(*site, solved, {'A': 100.0}, kind)
        assert found['at'] == alone['at']
        assert not np.isnan(found['values']).any()
        np.testing.assert_allclose(found['values'], alone['values'], rtol=1e-9, atol=1e-9)


def test_very_deep_and_very_thin_upper_layer():
    uniform = _resistance(GRID, 103.0)
    # Far below, the lower layer adds rho ln(1/(1 - K))/(2 pi depth), which is small
    k = (462 - 103)/(462 + 103)
    added = 103*math.log(1/(1 - k))/(2*math.pi*900)
    assert _resistance(GRID, 103.0, 462.0, 900.0) - uniform == pytest.approx(added, rel=.05)
    # All electrodes in the lower layer, under a thin upper one
    rod = [('rod', {'depth': 1.0, 'length': 3.0})]
    assert _resistance(rod, 103.0, 462.0, 0.1) == pytest.approx(_resistance(rod, 462.0), rel=.02)


def test_grid_with_rods_in_two_layers():
    """The layout of the design study"""
    assert _resistance(GRID, 103.0, 462.0, 3.14) == pytest.approx(5.30, abs=.005)


# The layout ------------------------------------------------------------------

def test_soil_of_a_layout():
    assert layouts.soil(*_site()) == library.Soil(100.0)
    assert layouts.soil(*_site(upper=50.0)) == library.Soil(50.0)
    assert layouts.soil(*_site((), 50.0, 20.0, 2.0)) == library.Soil(50.0, 20.0, 2.0)


def test_geometry_hash():
    """Stored solutions of uniform soil stay valid: this hash is from before there were two layers. Each value of the
    layers changes it."""
    electrode = {'uid': 'e', 'type': 'rod', 'network': 'A', 'values': {'x': 0.0, 'y': 0.0, 'depth': 0.5, 'length': 3.0, 'diameter': 20.0,
                                                                         'element_size': 0.0, 'backfill': 'None'}}
    hashes = set()
    for values in ((), (100.0, 100.0, 3.0), (100.0, 200.0, 3.0), (200.0, 100.0, 3.0), (100.0, 200.0, 4.0)):
        project, layout = _site((), *values)
        layout['electrodes'] = [electrode]
        hashes.add(layouts.geometry_hash(project, layout))
    assert len(hashes) == 5
    project, layout = _site()
    layout['electrodes'] = [electrode]
    assert layouts.geometry_hash(project, layout) == STORED_HASH


STORED_HASH = '495268d632d573521cf6805eb30ab26df28e1403fbe399da6b99c119f760823b'


@pytest.mark.parametrize('values, expected', [
    ({'depth': 0.5, 'length': 1.0}, ('upper',)), ({'depth': 0.5, 'length': 3.0}, ('upper', 'lower')),
    ({'depth': 2.2, 'length': 3.0}, ('lower',)), ({'depth': 0.2, 'length': 2.0}, ('upper',)),   # ends at the boundary
    ({'depth': 2.5, 'length': 1.0}, ('lower',))])
def test_layers_of_a_rod(values, expected):
    project, layout = _site([('rod', values)], 100.0, 50.0, 2.2)
    assert geometry.layers(layout['electrodes'][0], layouts.soil(project, layout)) == expected
    project, layout = _site([('rod', values)])
    assert geometry.layers(layout['electrodes'][0], layouts.soil(project, layout)) == ('upper',)


# Permissible values ----------------------------------------------------------

@pytest.mark.parametrize('limit', [layouts.LIMIT_IEEE80_50, layouts.LIMIT_IEEE80_70, layouts.LIMIT_IS3043,
                                   layouts.LIMIT_TS4124])
def test_touch_and_step_voltages_use_the_upper_layer(limit):
    layered, upper, lower = (permissible.voltages(*_site((), *soil, limit=limit))
                             for soil in ((100.0, 900.0, 2.0), (100.0,), (900.0,)))
    assert layered == upper
    if limit in (layouts.LIMIT_IEEE80_50, layouts.LIMIT_IEEE80_70):
        assert layered['touch'] != lower['touch']


# Current density: the part of an electrode in each layer against the limit of that layer (ADR 0105)

def _density(electrodes, upper, lower, depth, current):
    """``(density, layout, solution)`` for an earth current, with IS 3043 and a fault of 1 s"""
    project, layout = _site(electrodes, upper, lower, depth, fault_time_from=layouts.TIME_OWN, fault_time=1.0)
    solved = solver.solve(project, layout)
    layout['solution'] = solved.record()
    layout['currents'] = {'A': current}
    return results.densities(project, layout, layout['currents']), layout, solved


@pytest.mark.parametrize('size', [0.3, 0.05])
@pytest.mark.parametrize('upper, lower, depth, length, current, expected', [
    # 0.36 m and 0.5 m of the rod are in the layer that conducts better: judged with the 0.64 m and 0.5 m above
    (1000.0, 100.0, 3.14, 3.0, 50.0, {'in the upper layer': (111, 239), 'over 1 m with the part in the lower layer': (573, 426)}),
    (450.0, 100.0, 3.0, 3.0, 100.0, {'in the upper layer': (310, 357), 'over 1 m with the part in the lower layer': (973, 557)}),
    # Long parts are judged by themselves
    (103.0, 462.0, 3.14, 6.0, 100.0, {'in the upper layer': (464, 746), 'in the lower layer': (109, 352)}),
    # A rod shorter than 1 m is judged as a whole: 0.3 m and 0.5 m
    (100.0, 400.0, 0.8, 0.8, 20.0, {'over the whole electrode': (20/(math.pi*.02*.8), (.3*757 + .5*378.5)/.8)})])
def test_current_density_in_each_layer(upper, lower, depth, length, current, expected, size):
    rod = ('rod', {'depth': 0.5, 'length': length, 'diameter': 20.0, 'element_size': size})
    density, layout, _solved = _density([rod], upper, lower, depth, current)
    uid = layout['electrodes'][0]['uid']
    checks = density['checks'][uid]
    assert {check['where'] for check in checks} == set(expected)
    for check in checks:
        value, limit = expected[check['where']]
        # Shorter elements move it by up to 3 %, towards the calculation without images
        assert check['value'] == pytest.approx(value, rel=.03)
        assert check['limit'] == pytest.approx(limit, abs=.6) and check['ok'] == (check['value'] <= check['limit'])
    # The worst place counts, against its own limit
    worst = max(checks, key=lambda check: check['value']/check['limit'])
    assert checks[0] == worst and density['electrode'] == uid
    assert {key: density[key] for key in ('where', 'value', 'limit', 'ok')} == {key: worst[key] for key in ('where', 'value', 'limit', 'ok')}


def test_very_short_part_in_a_layer():
    """The density of the part alone rises without end as it gets shorter; over 1 m it hardly changes"""
    shares = []
    for part in (0.1, 0.05, 0.02):
        density, *_ = _density([('rod', {'depth': 0.5, 'length': 3.0})], 1000.0, 100.0, 3.5 - part, 50.0)
        shares.append(density['value']/density['limit'])
    assert shares[0] == pytest.approx(shares[1], rel=.05) and shares[1] == pytest.approx(shares[2], rel=.05)


def test_density_has_no_jump_where_a_part_becomes_shorter_than_the_judged_length():
    shares = [_density([('rod', {'depth': 0.5, 'length': 3.0})], 1000.0, 100.0, 3.5 - part, 50.0)[0] for part in (1.001, .999)]
    assert shares[0]['where'] == 'in the lower layer' and shares[1]['where'] == 'over 1 m with the part in the lower layer'
    assert shares[0]['value']/shares[0]['limit'] == pytest.approx(shares[1]['value']/shares[1]['limit'], rel=.01)


def test_current_density_against_a_calculation_without_images():
    """Share of the lower layer in the current of a rod"""
    upper, lower, h, top, length = 1000.0, 100.0, 3.14, 0.5, 3.0
    _found, layout, _solved = _density([('rod', {'depth': top, 'length': length, 'diameter': 20.0})], upper, lower, h, 50.0)
    middle, currents = _rod_currents(length, .01, upper, lower, h, top)
    expected = 50*currents[middle > h].sum()/currents.sum()/(2*math.pi*.01*(top + length - h))
    current, surface = results._electrode_parts(layout, layout['currents'])[layout['electrodes'][0]['uid']]['lower']
    assert abs(current)/surface == pytest.approx(expected, rel=.03)


def test_current_density_of_a_mesh_with_rods():
    density, layout, solved = _density(GRID, 1000.0, 100.0, 3.14, 500.0)
    mesh, *rods = (item['uid'] for item in layout['electrodes'])
    # The conductors of the mesh are added up before dividing: one value, in the layer it lies in
    data = solved.model.get_mesh()
    mine = [uid == mesh for uid in data['id']]
    check, = density['checks'][mesh]
    assert check['where'] == 'in the upper layer' and check['value'] == pytest.approx(
        500*solved.model.I_unit[mine, 0].sum()/data['surface'][mine].sum())
    assert all({check['where'] for check in density['checks'][uid]} == {'in the upper layer', 'in the lower layer'} for uid in rods)
    assert density['electrode'] in rods and density['ok']


def test_the_worst_electrode_is_measured_against_its_own_limit(monkeypatch):
    rods = [('rod', {'depth': 0.5, 'length': 1.0}), ('rod', {'x': 5.0, 'depth': 3.0, 'length': 1.0})]
    project, layout = _site(rods, 100.0, 1000.0, 2.0)
    a, b = (item['uid'] for item in layout['electrodes'])
    limit = permissible.density(layout).at(1000.0)
    # The first rod has the higher density, but the second one is nearer to its limit
    value = .9*limit
    monkeypatch.setattr(results, '_electrode_parts', lambda *_: {a: {'upper': (1.5*value, 1.0)}, b: {'lower': (value, 1.0)}})
    density = results.densities(project, layout, {'A': 1.0})
    assert density['electrode'] == b and density['limit'] == pytest.approx(limit) and density['ok']


def test_equal_layers_have_the_density_of_uniform_soil():
    rod = [('rod', {'depth': 0.5, 'length': 3.0})]
    found, layout, _solved = _density(rod, 100.0, 100.0, 2.0, 50.0)
    project, uniform = _site(rod, 100.0)
    uniform['solution'] = solver.solve(project, uniform).record()
    assert uniform['solution']['layers'] is None
    whole = results.densities(project, uniform, {'A': 50.0})
    assert whole['where'] == ''
    checks = found['checks'][layout['electrodes'][0]['uid']]
    assert sum(item['value']*item['surface'] for item in checks)/sum(item['surface'] for item in checks) == pytest.approx(whole['value'])
    assert all(item['limit'] == pytest.approx(whole['limit']*.5**.5) for item in checks)      # 1 s in place of 0.5 s


@pytest.mark.parametrize('change', [lambda s: s.pop('layers'), lambda s: s.update(layers={'x': {'middle': {}}}),
                                    lambda s: next(iter(s['layers'].values()))['upper'].update(surface=0.0)])
def test_solution_without_the_parts_is_out_of_date(change):
    """Solutions of development versions had only the current of the whole electrode"""
    project, layout = _site([('rod', {})], 100.0, 400.0, 2.0)
    layout['solution'] = solver.solve(project, layout).record()
    data = json.loads(json.dumps({'layouts': [layout]}))
    loaded, = layouts.load(1, data, project)['layouts']
    assert layouts.is_current(project, loaded) and loaded['solution'] == layout['solution']
    change(data['layouts'][0]['solution'])
    loaded, = layouts.load(1, data, project)['layouts']
    assert loaded['solution']['r'] == layout['solution']['r'] and not layouts.is_current(project, loaded)


# What cannot be calculated ---------------------------------------------------

def test_plate_in_both_layers():
    """The library divides a plate where the layers meet. Deeper in the soil that conducts better the resistance falls all the
    way, without a jump where the plate reaches or leaves the boundary"""
    r = [_resistance([('plate', {'depth': depth})], 100.0, 50.0, 2.0) for depth in (1.6, 1.7, 1.8, 2.0, 2.2, 2.3, 2.4)]
    assert all(b < a for a, b in zip(r, r[1:])) and max(a - b for a, b in zip(r, r[1:])) < .15*r[0]


def test_size_limit_depends_on_the_layers():
    large = [('mesh', {'length_x': 100.0, 'length_y': 100.0, 'n_x': 5, 'n_y': 5})]

    def error(*soil, size):
        with pytest.raises(layouts.LayoutError) as caught:
            solver.solve(*_site(large, *soil, element_size=size))
        return str(caught.value)

    assert 'at most 12000 can be calculated. Use' in error(100.0, size=.05)
    assert 'at most 10000 can be calculated with these two soil layers' in error(100.0, 1000.0, 3.0, size=.05)
    assert 'at most 1000 times' in error(1.0, 5000.0, 3.0, size=1.0)


# Section ---------------------------------------------------------------------

def _texts(drawing):
    return [line['text'] for layer in drawing['layers'] if layer['kind'] == 'text' for line in layer['lines']]


def test_section_through_the_soil():
    project, layout = _site(GRID, 103.0, 462.0, 3.14)
    drawing = soilsection.drawing(layout, layouts.soil(project, layout))
    assert _texts(drawing) == ['103 Ω·m', '462 Ω·m', '3.14 m', 'not to scale']
    assert [layer['tone'] for layer in drawing['layers']] == ['area-1', 'area-2', 'normal', 'series-1', 'normal', 'inactive']
    assert drawing['description'] == ('Section through the soil. Soil in two layers: 103 Ω·m down to 3.14 m, 462 Ω·m '
                                      'below. 4 of 5 electrodes reach the lower layer.')
    # Two rods behind the other two are drawn once; the mesh is a line with a dot for each conductor across
    assert len(drawing['layers'][3]['items']) == 1 + 5 + 2


def test_section_of_uniform_soil_and_without_electrodes():
    project, layout = _site()
    drawing = soilsection.drawing(layout, layouts.soil(project, layout))
    assert _texts(drawing) == ['100 Ω·m', 'not to scale']
    assert drawing['description'] == 'Section through the soil. Uniform soil of 100 Ω·m.'


@pytest.mark.parametrize('depth', [0.1, 0.5, 3.0, 1000.0])
def test_texts_of_the_section_are_inside_it(depth):
    project, layout = _site(GRID, 100000.0, 0.1, depth)
    drawing = soilsection.drawing(layout, layouts.soil(project, layout))
    boxes = [(line['x'], line['y'], line['width'], line['size']) for layer in drawing['layers'] if layer['kind'] == 'text'
             for line in layer['lines']]
    assert len(boxes) == 4
    for x, y, width, size in boxes:
        assert x >= 0 and x + width <= drawing['width'] and size <= y + 1 and y <= drawing['height']


def test_messages_of_the_soil_fields():
    def message(*soil):
        project, layout = _site((), *soil)
        ground = layouts.soil(project, layout)
        return soilsection.fields(layout, ground, layout['values'])['soil']['message']

    assert message()['text'] == '100 Ω·m, from the Earthing page of the project settings.'
    assert message(50.0) is None
    assert 'uniform' in message(50.0, 50.0, 3.0)['text']
    assert 'project value' in message(50.0, 20.0, 3.0)['text']
