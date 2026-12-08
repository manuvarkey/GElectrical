"""Earth-fault return path solve (ADR 0038, LV step)"""

import math

import numpy as np
import pytest

from gelectrical.core import fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import returnpath
from gelectrical.model.returnpath import EARTH_SECTION, Section, solve_chain
from gelectrical.elementmodel import registry

F = 50
RHO = 100
Z_SS = complex(0.04, 0.03)   # PE loop with earth return, 30 m of 16 sq.mm
Z_CS = complex(0.0015, 0.025)


def single_section(r):
    """ADR 0038 §2: change of the loop impedance against the metallic loop"""
    z_ret = -(Z_CS + r)**2/(Z_SS + r) + r
    return z_ret - (Z_SS - 2*Z_CS)


@pytest.mark.parametrize('r_e, r_b', [(10, 0), (1, 1), (0.5, 0.2), (1e-6, 0), (100, 50)])
def test_single_section_matches_closed_form(r_e, r_b):
    solved = solve_chain([Section(True, Z_SS, Z_CS)], [r_e], r_b)
    assert solved['dz_loop'] == pytest.approx(single_section(r_e + r_b), rel=1e-9, abs=1e-12)
    # Metallic return share (Z_cs + R)/(Z_ss + R)
    r = r_e + r_b
    assert solved['i_s'][0] == pytest.approx((Z_CS + r)/(Z_SS + r))


def test_limits_of_the_single_section():
    # R >> Z_ss (TN with an electrode): metallic loop alone, change below 1 %
    loop = abs(complex(0.035, 0.0) + Z_SS - 2*Z_CS)
    assert abs(solve_chain([Section(True, Z_SS, Z_CS)], [10], 0)['dz_loop']) < 0.01*loop
    # No electrode: no change
    assert solve_chain([Section(True, Z_SS, Z_CS)], [0], 0)['dz_loop'] == 0
    # R -> 0: metallic return and earth fully in parallel, Z_cc - Z_cs^2/Z_ss
    dz = solve_chain([Section(True, Z_SS, Z_CS)], [1e-9], 0)['dz_loop']
    assert dz == pytest.approx(-Z_CS**2/Z_SS - (Z_SS - 2*Z_CS), abs=1e-8)


def test_tt_electrodes_in_series():
    # No metallic return: RA + RB in series; without RB: RA alone (as before)
    assert solve_chain([EARTH_SECTION], [10], 5)['dz_loop'] == pytest.approx(15)
    assert solve_chain([EARTH_SECTION], [10], 0)['dz_loop'] == pytest.approx(10)
    # No electrode at the installation: earth without resistance, RB only
    assert solve_chain([EARTH_SECTION], [0], 5)['dz_loop'] == pytest.approx(5)
    # TT board behind a TN cable (metallic first section): the PE of the
    # first section carries no current, so its loop is Z_cc instead of the
    # metallic loop Z_cc - 2 Z_cs + Z_ss
    dz = solve_chain([Section(True, Z_SS, Z_CS), EARTH_SECTION], [0, 20], 2)['dz_loop']
    assert dz == pytest.approx(22 - (Z_SS - 2*Z_CS))
    # Earth current returns through the source electrode
    solved = solve_chain([EARTH_SECTION], [10], 5)
    assert solved['i_e'][1] == pytest.approx(1)
    assert solved['i_e'][0] == pytest.approx(-1)


def test_two_section_pme_chain_against_hand_solution():
    z_ss = [complex(0.05, 0.03), complex(0.2, 0.04)]
    z_cs = [complex(0.002, 0.02), complex(0.005, 0.03)]
    re1, re2, rb = 20.0, 10.0, 1.0
    solved = solve_chain([Section(True, z_ss[0], z_cs[0]), Section(True, z_ss[1], z_cs[1])], [re1, re2], rb)
    # Hand: unknowns I1, I2 (metallic return currents), I = 1
    # V0 = -(1 - I1)*rb, V1 = (I2 - I1)*re1, V2 = (1 - I2)*re2
    # V1 - V0 = z_ss1*I1 - z_cs1, V2 - V1 = z_ss2*I2 - z_cs2
    a = np.array([[-re1 - rb - z_ss[0], re1],
                  [re1, -re2 - re1 - z_ss[1]]], dtype=complex)
    b = np.array([-z_cs[0] - rb, -z_cs[1] - re2], dtype=complex)
    i1, i2 = np.linalg.solve(a, b)
    v0, v2 = -(1 - i1)*rb, (1 - i2)*re2
    u = -z_cs[0]*i1 - z_cs[1]*i2 + v2 - v0
    ref = (z_ss[0] - 2*z_cs[0]) + (z_ss[1] - 2*z_cs[1])
    assert solved['dz_loop'] == pytest.approx(u - ref)
    assert solved['i_s'] == pytest.approx([i1, i2])
    # Earth currents balance
    assert sum(solved['i_e']) == pytest.approx(0, abs=1e-12)


def test_zero_sections_join_nodes():
    # A breaker between two busbars: both electrodes act at one node
    solved = solve_chain([Section(True, Z_SS, Z_CS), returnpath.ZERO_SECTION], [20, 20], 0)
    assert solved['dz_loop'] == pytest.approx(single_section(10))


def new(code, **values):
    element = registry.ELEMENT_MODELS[code](project_settings=fields.new_project_settings())
    for key, value in values.items():
        element.set_text_field_value(key, value)
    return element


def test_iec_cable_section_reproduces_short_circuit_loop():
    cable = new('element_line_cable', conductor_cross_section=16, length_km=0.05, parallel=2,
                cpe='As an additional core\nin cable/ conduit', cpe_cross_section=16)
    section = cable.return_path_section(F, RHO, 'max')
    assert section.metallic
    r = cable.sc_resistances()
    x1 = cable.fields['x_ohm_per_km']['value']
    x0 = cable.fields['x0g_ohm_per_km']['value']
    z_m = complex((2*r['r'] + r['r0g'])/3, (2*x1 + x0)/3)*0.05/2
    # Without electrodes the solve keeps the metallic loop: Z_cc - 2 Z_cs + Z_ss = Z_m
    r_e = returnpath.earth_resistance_per_km(F)
    depth = returnpath.earth_return_depth(RHO, F)
    z_cc = complex(r['r'] + r_e, returnpath.reactance_per_km(F, depth, 0.7788*math.sqrt(16/math.pi)/1000))*0.05/2
    assert z_cc - 2*section.z_cs + section.z_ss == pytest.approx(z_m)
    # Earth coupling: real part of Z_cs is the earth resistance
    assert section.z_cs.real == pytest.approx(r_e*0.05/2)
    # Minimum case at the end temperature
    k = 1 + 0.004*(cable.fields['endtemp_degree']['value'] - 20)
    section_min = cable.return_path_section(F, RHO, 'min')
    # Z_ss = Z_m - Z_cc + 2 Z_cs: the return conductor resistance (r0g - r1)/3 scales
    assert (section_min.z_ss - section.z_ss).real == pytest.approx((k - 1)*(r['r0g'] - r['r'])/3*0.05/2, rel=1e-6)


def test_cable_without_cpe_and_custom_earth_return_break_the_chain():
    assert not new('element_line_cable', cpe='None').return_path_section(F, RHO).metallic
    custom = new('element_line_custom')
    assert not custom.return_path_section(F, RHO).metallic  # OH line with earth return
    assert new('element_line').return_path_section(F, RHO) is returnpath.ZERO_SECTION
    assert new('element_line_bus').return_path_section(F, RHO) is returnpath.ZERO_SECTION


class _Simple:
    def __init__(self, code, **values):
        self.code = code
        self.fields = {k: {'value': v} for k, v in values.items()}


def _network(cables, r_grid_board=10):
    """Grid -> B1 (gnode 1) -> cables -> B2 (gnode 2); cables: list of
    (from, to, element)"""
    import networkx as nx

    class Network:
        pass

    net = Network()
    graph = nx.Graph()
    net.base_elements = {('0', 'g'): _Simple('element_grid', r_b=0), ('0', 'b2'): _Simple('element_busbar', r_grid=r_grid_board)}
    net.gnode_element_mapping_inverted = {('0', 'b2'): [2]}
    graph.add_edge(100, 1, key=('0', 'g'), code='element_grid')
    for i, (u, w, element) in enumerate(cables):
        key = ('0', 'w%d' % i)
        net.base_elements[key] = element
        graph.add_edge(u, w, key=key, code=element.code)
    net.graph_with_status = graph
    net.graph_source_nodes_with_status = {100}
    net.gnode_res_mapping = {1: 0, 2: r_grid_board, 3: r_grid_board}
    return net


def test_radial_path_uses_the_ladder():
    net = _network([(1, 2, new('element_line_cable', cpe='None'))])
    result = returnpath.lg_corrections(net, {2: 0.415}, F, RHO)[2]
    assert result['basis'] == returnpath.BASIS_LADDER
    assert result['max'] == pytest.approx(3*10)


def test_meshed_paths_fall_back():
    pe = 'As an additional core\nin cable/ conduit'
    # Two parallel routes, all with a metallic return: electrodes neglected
    net = _network([(1, 2, new('element_line_cable', cpe=pe, cpe_cross_section=16)),
                    (1, 3, new('element_line_cable', cpe=pe, cpe_cross_section=16)),
                    (3, 2, new('element_line_cable', cpe=pe, cpe_cross_section=16))])
    result = returnpath.lg_corrections(net, {2: 0.415}, F, RHO)[2]
    assert result['basis'] == returnpath.BASIS_MESHED_METALLIC and result['meshed']
    assert result['max'] == 0
    # A route through earth: nearest electrode in series, as before ADR 0038
    net = _network([(1, 2, new('element_line_cable', cpe='None')),
                    (1, 3, new('element_line_cable', cpe=pe, cpe_cross_section=16)),
                    (3, 2, new('element_line_cable', cpe=pe, cpe_cross_section=16))])
    result = returnpath.lg_corrections(net, {2: 0.415}, F, RHO)[2]
    assert result['basis'] == returnpath.BASIS_MESHED_SERIES and result['meshed']
    assert result['min'] == pytest.approx(30)


def test_mv_nodes_keep_the_series_electrode():
    net = _network([(1, 2, new('element_line_cable'))])
    result = returnpath.lg_corrections(net, {2: 11}, F, RHO)[2]
    assert result['basis'] is None and result['max'] == pytest.approx(30)


# Earth resistivity of lines: own value for underground lines, else project value

UNDERGROUND_IEC = 'Reference method D2 - \nMulti-core cable\nin the ground'


def test_line_earth_resistivity_shown_only_underground():
    cable = new('element_line_cable')
    assert cable.fields['soil_resistivity']['value'] == 0
    assert not cable.fields['soil_resistivity']['status_enable']
    cable.set_text_field_value('laying_type', UNDERGROUND_IEC)
    assert cable.fields['soil_resistivity']['status_enable']
    line = new('element_line', type='Over Head')
    assert not line.fields['soil_resistivity']['status_enable']
    line.set_text_field_value('type', 'Under Ground')
    assert line.fields['soil_resistivity']['status_enable']
    assert not new('element_line_bus').fields['soil_resistivity']['status_enable']
    custom = new('element_line_custom')
    assert not custom.fields['soil_resistivity']['status_enable']  # overhead geometry
    custom.set_text_field_value('laying_type', custom.laying_types[6])
    assert custom.fields['soil_resistivity']['status_enable']


def test_line_earth_resistivity_overrides_project_value():
    cable = new('element_line_cable', laying_type=UNDERGROUND_IEC)
    assert cable.soil_resistivity(100) == 100           # 0: project value
    cable.set_text_field_value('soil_resistivity', 500)
    assert cable.soil_resistivity(100) == 500
    # Earth return term follows the resistivity used
    x_own = cable.return_path_section(F, 100).z_cs.imag
    cable.set_text_field_value('soil_resistivity', 0)
    assert cable.return_path_section(F, 500).z_cs.imag == pytest.approx(x_own)
    # Not underground: own value ignored
    cable.set_text_field_value('soil_resistivity', 500)
    cable.set_text_field_value('laying_type', cable.laying_types[4])
    assert cable.soil_resistivity(100) == 100


def test_custom_line_uses_project_resistivity_and_follows_changes():
    settings = fields.new_project_settings()
    custom = registry.ELEMENT_MODELS['element_line_custom'](project_settings=settings)
    x0_100 = custom.fields['x0g_ohm_per_km']['value']
    changed = fields.new_project_settings()
    changed['Earthing']['soil_resistivity']['value'] = 1000
    custom.project_settings_changed(changed)
    assert custom.fields['x0g_ohm_per_km']['value'] > x0_100
    # Underground with its own value: the project value no longer applies
    custom.set_text_field_value('laying_type', custom.laying_types[6])
    custom.set_text_field_value('soil_resistivity', 100)
    x0_own = custom.fields['x0g_ohm_per_km']['value']
    custom.project_settings_changed(settings)
    assert custom.fields['x0g_ohm_per_km']['value'] == x0_own
