"""Earth-fault return path solve (ADR 0038, LV and MV steps)"""

import math

import numpy as np
import pytest

from gelectrical.core import constants, equipment, fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import earthnetworks, earthvoltages, zonesolver
from gelectrical.model.networkmodel import NetworkModel
from gelectrical.core.equipment import COUPLED, EARTH, PHASE, ZERO, Section
from gelectrical.model.zonesolver import ZoneModel
from gelectrical.elementmodel import registry
from gelectrical.elementmodel.element import ElementModel

from .helpers import pandapower_values
from .zone_cases import zone_earth

F = 50
RHO = 100
Z_CC = complex(0.06, 0.04)   # phase conductor with earth return, 30 m of 16 sq.mm
Z_SS = complex(0.04, 0.03)   # PE with earth return
Z_CS = complex(0.0015, 0.025)


def coupled(scale=1):
    return Section(COUPLED, Z_CC*scale, Z_SS*scale, Z_CS*scale)


def chain(sections, electrodes, r_b):
    """Radial zone: source at node 0, fault at the last node"""
    n = len(sections)
    nodes = range(n + 1)
    result = ZoneModel(nodes, [(k, k + 1, sec) for k, sec in enumerate(sections)],
                       zone_earth(nodes, {k + 1: r for k, r in enumerate(electrodes) if r}, {0: r_b})).solve()
    return result.dz[n]


def single_section(r):
    """ADR 0038 §2: change of the loop impedance against the metallic loop"""
    z_ret = -(Z_CS + r)**2/(Z_SS + r) + r
    return z_ret - (Z_SS - 2*Z_CS)


@pytest.mark.parametrize('r_e, r_b', [(10, 0), (1, 1), (0.5, 0.2), (1e-6, 0), (100, 50)])
def test_single_section_matches_closed_form(r_e, r_b):
    assert chain([coupled()], [r_e], r_b) == pytest.approx(single_section(r_e + r_b), rel=1e-7, abs=1e-10)


def test_limits_of_the_single_section():
    # R >> Z_ss (TN with an electrode): metallic loop alone, change below 1 %
    loop = abs(Z_CC + Z_SS - 2*Z_CS)
    assert abs(chain([coupled()], [10], 0)) < 0.01*loop
    # No electrode: no change
    assert chain([coupled()], [0], 0) == pytest.approx(0, abs=1e-12)
    # R -> 0: metallic return and earth fully in parallel, Z_cc - Z_cs^2/Z_ss
    assert chain([coupled()], [1e-9], 0) == pytest.approx(-Z_CS**2/Z_SS - (Z_SS - 2*Z_CS), abs=1e-7)


def test_tt_electrodes_in_series():
    earth = Section(EARTH, Z_CC)
    # No metallic return: RA + RB in series; without RB: RA alone (as before)
    assert chain([earth], [10], 5) == pytest.approx(15)
    assert chain([earth], [10], 0) == pytest.approx(10)
    # No electrode at the installation: earth without resistance, RB only
    assert chain([earth], [0], 5) == pytest.approx(5)
    # TT board behind a TN cable (metallic first section): the PE of the
    # first section carries no current, so its loop is Z_cc instead of the
    # metallic loop Z_cc - 2 Z_cs + Z_ss
    assert chain([coupled(), earth], [0, 20], 2) == pytest.approx(22 - (Z_SS - 2*Z_CS))


def test_two_section_pme_chain_against_hand_solution():
    z_ss = [complex(0.05, 0.03), complex(0.2, 0.04)]
    z_cs = [complex(0.002, 0.02), complex(0.005, 0.03)]
    re1, re2, rb = 20.0, 10.0, 1.0
    sections = [Section(COUPLED, Z_CC, z_ss[0], z_cs[0]), Section(COUPLED, Z_CC, z_ss[1], z_cs[1])]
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
    assert chain(sections, [re1, re2], rb) == pytest.approx(u - ref)


def test_zero_sections_join_nodes():
    # A breaker between two busbars: both electrodes act at one node
    assert chain([coupled(), equipment.ZERO_SECTION], [20, 20], 0) == pytest.approx(single_section(10))


def test_phase_sections_join_return_ends():
    # Line without return conductor data: its loop cancels; electrodes at both
    # ends act at one return node
    phase = Section(PHASE, complex(0.1, 0.02))
    assert chain([coupled(), phase], [20, 20], 0) == pytest.approx(single_section(10))


# Meshed networks and parallel sources: no special treatment

def test_parallel_routes_equal_one_route_of_half_impedance():
    # Two identical routes 0-a-2 and 0-b-2 against one route of half impedance
    nodes = ['s', 'a', 'b', 'f']
    meshed = ZoneModel(nodes,
                       [('s', 'a', coupled()), ('a', 'f', coupled()), ('s', 'b', coupled()), ('b', 'f', coupled())],
                       zone_earth(nodes, {'f': 10, 'a': 30, 'b': 30}, {'s': 1})).solve().dz
    nodes = ['s', 'm', 'f']
    single = ZoneModel(nodes, [('s', 'm', coupled(0.5)), ('m', 'f', coupled(0.5))],
                       zone_earth(nodes, {'f': 10, 'm': 15}, {'s': 1})).solve().dz
    assert meshed['f'] == pytest.approx(single['f'])
    assert meshed['a'] == pytest.approx(meshed['b'])


def test_parallel_sources_equal_one_source():
    # Fault midway between two identical sources = one source feeding half impedance
    both = ZoneModel([0, 1, 2], [(0, 1, coupled()), (2, 1, coupled())],
                     zone_earth([0, 1, 2], {1: 10}, {0: 4, 2: 4})).solve().dz
    one = ZoneModel([0, 1], [(0, 1, coupled(0.5))], zone_earth([0, 1], {1: 10}, {0: 2})).solve().dz
    assert both[1] == pytest.approx(one[1])
    assert both[0] == both[2] == 0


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
    r_e = equipment.earth_resistance_per_km(F)
    depth = equipment.earth_return_depth(RHO, F)
    z_cc = complex(r['r'] + r_e, equipment.reactance_per_km(F, depth, 0.7788*math.sqrt(16/math.pi)/1000))*0.05/2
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
    line = new('element_line', return_distance_mm=0)  # no return conductor data
    section = line.return_path_section(F, RHO)
    assert section.kind == PHASE and section.z_cc == pytest.approx(line.loop_impedance('max'))
    assert new('element_line_bus', width_mm=0).return_path_section(F, RHO).kind == PHASE


class _Simple:
    is_in_service = ElementModel.is_in_service

    def __init__(self, code, **values):
        self.code = code
        self.fields = {k: {'value': v} for k, v in values.items()}

    def equipment(self):
        return ()


def _busbar(networks, r_electrode):
    """Busbar with a local electrode (none for 0), a network of ``networks``"""
    if not r_electrode:
        return _Simple('element_busbar', earth_network='')
    return _Simple('element_busbar', earth_network=earthnetworks.add_network(networks, 'RA', r_electrode))


def _network(cables, r_grid_board=10, system='Default'):
    """Grid (solidly earthed) at gnode 1 -> cables (from, to, element) -> board B2 at gnode 2"""

    net = NetworkModel(type('Project', (), {'drawing_models': []})())
    net.project.earth_networks = {}
    rb = earthnetworks.add_network(net.project.earth_networks, 'RB', 0)   # solidly earthed: ideal
    net.base_elements = {('0', 'g'): _Simple('element_grid', neutral_earthing='Solid', neutral_network=rb,
                                             in_service=True, earthing_system=system),
                         ('0', 'b2'): _busbar(net.project.earth_networks, r_grid_board)}
    net.gnode_element_mapping_inverted = {('0', 'g'): [1], ('0', 'b2'): [2]}
    for i, (u, w, element) in enumerate(cables):
        key = ('0', 'w%d' % i)
        net.base_elements[key] = element
        net.gnode_element_mapping_inverted[key] = [u, w]
    net.global_nodes = {g for gnodes in net.gnode_element_mapping_inverted.values() for g in gnodes}
    net.build_graph_model()
    return net


def test_radial_network_through_corrections():
    net = _network([(1, 2, new('element_line_cable', cpe='None'))])
    result = zonesolver.ReturnPathModel(net, F, RHO).corrections({1: 0.415, 2: 0.415})[2]
    assert result['basis'] == earthvoltages.BASIS_MODEL
    assert result['max'] == pytest.approx(3*10)


def test_meshed_network_uses_the_model():
    pe = 'As an additional core\nin cable/ conduit'
    net = _network([(1, 2, new('element_line_cable', cpe='None')),
                    (1, 3, new('element_line_cable', cpe=pe, cpe_cross_section=16)),
                    (3, 2, new('element_line_cable', cpe=pe, cpe_cross_section=16))])
    result = zonesolver.ReturnPathModel(net, F, RHO).corrections({1: 0.415, 2: 0.415, 3: 0.415})
    assert result[2]['basis'] == earthvoltages.BASIS_MODEL
    # The PE route returns most of the current: far below 3*RA in series
    assert abs(result[2]['min']) < 3


def test_mv_nodes_use_the_model():
    # ADR 0038 step 2: MV zones are solved like LV zones (cable without
    # metallic return: RA in series)
    net = _network([(1, 2, new('element_line_cable', cpe='None'))])
    result = zonesolver.ReturnPathModel(net, F, RHO).corrections({1: 11, 2: 11})[2]
    assert result['basis'] == earthvoltages.BASIS_MODEL and result['max'] == pytest.approx(30)


# Current split and earth potential rise (ADR 0038 §3)

@pytest.mark.parametrize('r_e, r_b', [(1, 0.5), (10, 0), (0.2, 2)])
def test_single_section_earth_current_matches_closed_form(r_e, r_b):
    voltages = ZoneModel([0, 1], [(0, 1, coupled())], zone_earth([0, 1], {1: r_e}, {0: r_b})).solve().voltages
    r = r_e + r_b
    i_earth = (Z_SS - Z_CS)/(Z_SS + r)  # I - I_s for I = 1 (ADR 0038 §2)
    assert abs(voltages[1][1]) == pytest.approx(abs(i_earth)*r_e, rel=1e-9)
    if r_b:
        assert abs(voltages[1][0]) == pytest.approx(abs(i_earth)*r_b, rel=1e-9)


def test_earth_return_only_puts_the_whole_current_through_the_electrode():
    voltages = ZoneModel([0, 1], [(0, 1, Section(EARTH, Z_CC))], zone_earth([0, 1], {1: 5}, {0: 1})).solve().voltages
    assert abs(voltages[1][1]) == pytest.approx(5)
    assert abs(voltages[1][0]) == pytest.approx(1)


def test_earth_potentials_from_the_split():
    corrections = {1: {'split': {1: 2+0j, 2: 0.5j}, 'earth': {1: 4, 2: 1}},
                   2: {'split': {1: 0.1+0j, 2: 1+0j}, 'earth': {1: 4, 2: 1}}}
    result = earthvoltages.earth_potentials(corrections, {1: 3.0, 2: 1.0})
    assert result[1]['epr_v'] == pytest.approx(6000)
    assert result[1]['i_e_ka'] == pytest.approx(1.5)
    assert result[1]['epr_received_v'] == pytest.approx(100)
    assert result[2]['epr_v'] == pytest.approx(1000)
    assert result[2]['epr_received_v'] == pytest.approx(1500)


# Line (Custom Geometry): underground return paths (ADR 0038 §4)

def _custom(laying, **values):
    cable = new('element_line_custom')
    cable.set_text_field_value('laying_type', cable.laying_types[laying])
    for key, value in dict(conductor_material='Copper', conductor_cross_section=240, dims_dia=18.4,
                           dims_d=0.045, screen_dia=42, length_km=2, **values).items():
        cable.set_text_field_value(key, value)
    return cable


@pytest.mark.parametrize('laying', [6, 7, 8])
def test_custom_underground_sections_reproduce_the_short_circuit_loop(laying):
    cable = _custom(laying, parallel=2)
    for case in ('max', 'min'):
        section = cable.return_path_section(F, RHO, case)
        assert section.kind == COUPLED
        assert section.z_loop == pytest.approx(cable.loop_impedance(case), rel=1e-9)


@pytest.mark.parametrize('laying', [7, 8])
def test_screened_cable_impedances(laying):
    cable = _custom(laying)
    f = {key: cable.fields[key]['value'] for key in ('r_ohm_per_km', 'x_ohm_per_km', 'r0g_ohm_per_km', 'x0g_ohm_per_km')}
    b = cable.conductor_B_dict['Copper']
    r_screen = cable.conductor_delta20_dict['Copper']*(b + 90)/(b + 20)*1e6/25  # XLPE: 90 degC (C40)
    assert f['r0g_ohm_per_km'] == pytest.approx(f['r_ohm_per_km'] + r_screen, abs=2e-3)
    s = 0.045 if laying == 7 else 0.045*2**(1/3)
    r = 0.0092
    def x(d):
        return F*4*math.pi*1e-7*(0.25 + math.log(d/r))*1000  # omega*mu_0/(2*pi)*(1/4 + ln(d/r)), Ohm/km
    x_1 = x(s)
    x_m = x((0.021*s**2)**(1/3))
    assert f['x_ohm_per_km'] == pytest.approx(x_1, abs=1e-3)
    assert f['x0g_ohm_per_km'] == pytest.approx(3*x_m - 2*x_1, abs=3e-3)
    assert cable.fields['cpe_sc_current_rating']['value'] > 0


def test_return_conductor_not_connected_gives_an_earth_return():
    cable = _custom(7, return_conductor='Not connected')
    assert cable.return_path_section(F, RHO).kind == EARTH
    assert cable.fields['cpe_sc_current_rating']['value'] == 0
    assert _custom(7).return_path_section(F, RHO).kind == COUPLED
    assert _custom(6, return_conductor='Not connected').return_path_section(F, RHO).kind == EARTH
    assert _custom(6).return_path_section(F, RHO).kind == COUPLED


# Earth resistivity of lines: own value if set, else project value; bus
# trunking always takes the project value

UNDERGROUND_IEC = 'Reference method D2 - \nMulti-core cable\nin the ground'


def test_line_earth_resistivity_shown_on_every_line_but_bus_trunking():
    cable = new('element_line_cable')
    assert cable.fields['soil_resistivity']['value'] == 0
    assert cable.fields['soil_resistivity']['status_enable']
    assert new('element_line', type='Over Head').fields['soil_resistivity']['status_enable']
    assert new('element_line', type='Under Ground').fields['soil_resistivity']['status_enable']
    assert new('element_line_custom').fields['soil_resistivity']['status_enable']  # overhead geometry
    bus = new('element_line_bus')
    assert not bus.fields['soil_resistivity']['status_enable']
    bus.fields['soil_resistivity']['value'] = 500
    assert bus.soil_resistivity(100) == 100


def test_line_earth_resistivity_overrides_project_value():
    cable = new('element_line_cable', laying_type=UNDERGROUND_IEC)
    assert cable.soil_resistivity(100) == 100           # 0: project value
    cable.set_text_field_value('soil_resistivity', 500)
    assert cable.soil_resistivity(100) == 500
    # Earth return term follows the resistivity used
    x_own = cable.return_path_section(F, 100).z_cs.imag
    cable.set_text_field_value('soil_resistivity', 0)
    assert cable.return_path_section(F, 500).z_cs.imag == pytest.approx(x_own)
    # Not underground: the own value applies too
    cable.set_text_field_value('soil_resistivity', 500)
    cable.set_text_field_value('laying_type', cable.laying_types[4])
    assert cable.soil_resistivity(100) == 500


def test_report_prints_the_earth_resistivity_used():
    # Backlog C26: the input 0 prints the project value, marked as such
    cable = new('element_line_cable')
    rho = cable.kwargs['project_settings']['Earthing']['soil_resistivity']['value']
    field = cable.report_fields()['soil_resistivity']
    assert field['value'] == '%g' % rho and field['unit'] == 'Ohm.m (project value)'
    assert cable.fields['soil_resistivity']['value'] == 0   # the input is unchanged
    cable.set_text_field_value('soil_resistivity', 500)
    assert cable.report_fields()['soil_resistivity']['value'] == 500
    # Bus trunking does not show the field
    bus = new('element_line_bus')
    assert bus.report_fields()['soil_resistivity'] is bus.fields['soil_resistivity']


def test_custom_line_uses_project_resistivity_and_follows_changes():
    settings = fields.new_project_settings()
    custom = registry.ELEMENT_MODELS['element_line_custom'](project_settings=settings)
    x0_100 = custom.fields['x0g_ohm_per_km']['value']
    changed = fields.new_project_settings()
    changed['Earthing']['soil_resistivity']['value'] = 1000
    custom.project_settings_changed(changed)
    assert custom.fields['x0g_ohm_per_km']['value'] > x0_100
    # Overhead with its own value (as files of version 1.1 store it): the
    # project value no longer applies
    custom.set_text_field_value('soil_resistivity', 100)
    x0_own = custom.fields['x0g_ohm_per_km']['value']
    custom.project_settings_changed(settings)
    assert custom.fields['x0g_ohm_per_km']['value'] == x0_own


# Earth resistance RA: Thevenin impedance of the return layer (ADR 0042, 0043)

def test_ra_is_the_thevenin_impedance_of_the_return_layer():
    pe = 'As an additional core\nin cable/ conduit'
    # The grid bus is on the grid's neutral earth (ideal here) whatever
    # system the grid declares (ADR 0066). Node 3 is fed by a cable without
    # a PE, so it reaches no earth of its own; the board B2 has its own
    # electrode.
    net = _network([(1, 3, new('element_line_cable', cpe='None')), (3, 2, new('element_line_cable', cpe='None'))],
                   system='TT')
    r_a = zonesolver.ReturnPathModel(net, F, RHO).electrode_resistances()
    assert r_a[1] == 0 and r_a[3] is None and r_a[2] == pytest.approx(10)
    # With a PE from node 3 to the board, node 3 reaches the board electrode
    # through the PE
    cable = new('element_line_cable', cpe=pe, cpe_cross_section=16)
    z_ss = cable.return_path_section(F, RHO, 'min').z_ss
    net = _network([(1, 3, new('element_line_cable', cpe='None')), (3, 2, cable)], system='TT')
    r_a = zonesolver.ReturnPathModel(net, F, RHO).electrode_resistances()
    assert r_a[3] == pytest.approx(abs(10 + z_ss)) and r_a[2] == pytest.approx(10)
    # A second electrode at node 3, 40 Ohm: the board sees it through the PE,
    # so it counts less than in plain parallel
    net.base_elements[('0', 'b3')] = _busbar(net.project.earth_networks, 40)
    net.gnode_element_mapping_inverted[('0', 'b3')] = [3]
    net.build_graph_model()   # the lookups are remembered per graph
    r_a = zonesolver.ReturnPathModel(net, F, RHO).electrode_resistances()
    assert r_a[2] == pytest.approx(abs(1/(1/10 + 1/(40 + z_ss))))
    assert r_a[2] > 1/(1/10 + 1/40)
    # The PE straight from the grid bus starts at the solidly earthed neutral,
    # for a TN and a TT grid alike
    for system in ('TN-S', 'TT'):
        net = _network([(1, 2, cable)], system=system)
        r_a = zonesolver.ReturnPathModel(net, F, RHO).electrode_resistances()
        assert r_a[1] == 0 and r_a[2] == pytest.approx(abs(1/(1/10 + 1/z_ss))), system


def test_return_impedances_ignore_parts_without_earth():
    sec = Section(COUPLED, 1+1j, 2+1j, 0.5+0.5j)
    nodes = [0, 1, 2, 3]
    result = zonesolver.ZoneModel(nodes, [(0, 1, sec), (2, 3, Section(ZERO))],
                                  zone_earth(nodes, {1: 5}, {})).return_impedances()
    assert result[0] == pytest.approx(abs(5 + sec.z_ss)) and result[1] == pytest.approx(5)
    assert result[2] is None and result[3] is None
    # An ideal earth is 0
    assert zonesolver.ZoneModel([0, 1], [(0, 1, sec)], zone_earth([0, 1], {0: 0}, {})).return_impedances()[0] == 0


def test_return_impedances_leave_out_an_unbonded_neutral():
    # TT source 0 with RB 3 on its neutral only; board 1 with RA 20 at the
    # end of a PE: RB is not on the exposed parts
    sec = Section(COUPLED, 1+1j, 2+1j, 0.5+0.5j)
    earth = zone_earth([0, 1], {1: 20}, {0: 3}, {0})
    result = zonesolver.ZoneModel([0, 1], [(0, 1, sec)], earth).return_impedances()
    assert result[1] == pytest.approx(20) and result[0] == pytest.approx(abs(20 + sec.z_ss))


# Bus trunking earth return (ADR 0047 section 2d)

def _trunking(**values):
    # R at 20 degC and no outside size unless a test gives one, so that the
    # published loop is the 20 degC loop (the conversion is tested in
    # test_line_data.py)
    base = dict(r_ohm_per_km=0.084, x_ohm_per_km=0.023, r_pe_ohm_per_km=0.125, x_p_pe_ohm_per_km=0.1,
                length_km=0.1, r_temp_degree=20, width_mm=0, height_mm=0)
    return new('element_line_bus', **{**base, **values})


def test_bus_trunking_without_dimensions_keeps_the_joined_return():
    bus = _trunking()
    assert not bus.fields['return_conductor']['status_enable']
    assert bus.return_bonding() == 'both'
    # The return conductor value is not used without the dimensions
    bus.set_text_field_value('return_conductor', 'Not connected')
    assert bus.return_bonding() == 'both'
    assert bus.return_path_section(F, RHO).kind == PHASE


def test_bus_trunking_section_keeps_the_published_loop():
    bus = _trunking(width_mm=130, height_mm=130)
    assert bus.fields['return_conductor']['status_enable']
    for case in ('max', 'min'):
        section = bus.return_path_section(F, RHO, case)
        assert section.kind == COUPLED
        assert section.z_loop == pytest.approx(bus.loop_impedance(case), rel=1e-9)
    # Earth coupling from the outside dimensions: d = (W + H)/pi
    section = bus.return_path_section(F, RHO)
    d = 260/math.pi/1000
    x_cs = 4*math.pi*F*1e-4*math.log(658.5*math.sqrt(RHO/F)/d)
    assert section.z_cs == pytest.approx(complex(math.pi**2*F*1e-4, x_cs)*0.1, rel=1e-9)
    # Phase and PE each keep their published impedance over the coupling
    assert section.z_cc - section.z_cs == pytest.approx(complex(0.084, 0.023)*0.1)
    assert section.z_ss - section.z_cs == pytest.approx(complex(0.125, 0.1 - 0.023)*0.1)


def test_bus_trunking_pe_not_connected_gives_an_earth_return():
    bus = _trunking(width_mm=130, height_mm=130, return_conductor='Not connected')
    assert bus.return_bonding() is None and bus.earth_return()
    assert bus.return_path_section(F, RHO).kind == EARTH
    # Zero sequence with earth return: Z0 = Z1 + 3*Z_cs (project rho 100, 50 Hz)
    z_cs = equipment.earth_coupling_per_km(F, RHO, 260/math.pi)
    assert bus.fields['r0g_ohm_per_km']['value'] == pytest.approx(0.084 + 3*z_cs.real, abs=1e-3)
    assert bus.fields['x0g_ohm_per_km']['value'] == pytest.approx(0.023 + 3*z_cs.imag, abs=1e-3)
    assert bus.metallic_values is None


def test_bus_trunking_pe_at_one_end_keeps_its_metallic_loop():
    bus = _trunking(width_mm=130, height_mm=130, return_conductor='Connected at source end only')
    assert bus.return_bonding() == 'source'
    assert bus.return_path_section(F, RHO).kind == EARTH
    assert bus.metallic_values == pytest.approx((0.084, 0.023, 0.084 + 3*0.125, 0.023 + 3*(0.1 - 0.023)))
    # The metallic loop is the published phase to PE loop
    assert bus.metallic_loop_impedance('max') == pytest.approx(complex(0.084 + 0.125, 0.1)*0.1)


def test_bus_trunking_earth_return_follows_the_project_resistivity():
    bus = _trunking(width_mm=130, height_mm=130, return_conductor='Not connected')
    x0 = bus.fields['x0g_ohm_per_km']['value']
    changed = fields.new_project_settings()
    changed['Earthing']['soil_resistivity']['value'] = 1000
    bus.project_settings_changed(changed)
    assert bus.fields['x0g_ohm_per_km']['value'] > x0


def test_bus_trunking_with_pe_connected_shares_the_fault_with_the_ground():
    # PHASE (no dimensions): the PE has no drop of its own, no earth current
    joined = ZoneModel([0, 1], [(0, 1, _trunking().return_path_section(F, RHO))],
                       zone_earth([0, 1], {1: 10}, {0: 1})).solve()
    assert abs(joined.voltages[1][1]) == pytest.approx(0, abs=1e-12)
    # COUPLED: the board earth rises by about the PE drop shared with RA + RB
    bus = _trunking(width_mm=130, height_mm=130)
    section = bus.return_path_section(F, RHO)
    coupled_ = ZoneModel([0, 1], [(0, 1, section)], zone_earth([0, 1], {1: 10}, {0: 1})).solve()
    i_earth = (section.z_ss - section.z_cs)/(section.z_ss + 11)
    assert abs(coupled_.voltages[1][1]) == pytest.approx(abs(i_earth)*10, rel=1e-9)
    assert coupled_.dz[1] == pytest.approx(0, abs=1e-3*abs(section.z_loop))


# Generic line return conductor (ADR 0047 section 2e, backlog C28)

def _line(**values):
    # Z0g: loop with the return conductor alone; Z0n: neutral (load flow only)
    # R values at 20 degC; no return distance unless a test gives one
    base = dict(r_ohm_per_km=0.2, x_ohm_per_km=0.08, r0n_ohm_per_km=0.5, x0n_ohm_per_km=1.5,
                r0g_ohm_per_km=0.8, x0g_ohm_per_km=0.3, length_km=0.5, parallel=2,
                r_temp_degree=20, return_distance_mm=0)
    return new('element_line', **{**base, **values})


def _ground_fault_z0(line):
    """Zero sequence per km of the earth fault model given to pandapower"""
    data = pandapower_values(line, constants.POWER_MODEL_GROUNDFAULT)
    return complex(data['r0_ohm_per_km'], data['x0_ohm_per_km'])


def _power_flow_z0(line):
    data = pandapower_values(line, constants.POWER_MODEL_POWERFLOW)
    return complex(data['r0_ohm_per_km'], data['x0_ohm_per_km'])


def test_generic_line_without_distance_keeps_the_joined_return():
    line = _line()
    assert not line.fields['return_conductor']['status_enable']
    line.set_text_field_value('return_conductor', 'Not connected')
    assert line.return_bonding() == 'both' and not line.earth_return()
    assert line.return_path_section(F, RHO).kind == PHASE
    assert _ground_fault_z0(line) == complex(0.8, 0.3)
    assert not line.fields['r0e_ohm_per_km']['status_enable']
    # The other line types do not get the generic line's inputs
    assert 'return_distance_mm' not in new('element_line_cable').fields
    assert 'return_distance_mm' not in _trunking().fields


def test_generic_line_without_a_return_conductor_resistance_keeps_the_joined_return():
    # D known, but R0g is not above R: no return conductor to split
    line = _line(return_distance_mm=100, r0g_ohm_per_km=0.2)
    assert not line.fields['return_conductor']['status_enable']
    assert line.return_path_section(F, RHO).kind == PHASE


def test_generic_line_section_splits_z1_and_z0g():
    line = _line(return_distance_mm=100)
    assert line.fields['return_conductor']['status_enable']
    for case in ('max', 'min'):
        section = line.return_path_section(F, RHO, case)
        assert section.kind == COUPLED
        # Loop with the return conductor: (2*Z1 + Z0g)/3, length 0.5 km, 2 circuits
        k_t = 1 if case == 'max' else 1 + 0.004*(line.fields['endtemp_degree']['value'] - 20)
        z_loop = complex((2*0.2 + 0.8)/3*k_t, (2*0.08 + 0.3)/3)*0.5/2
        assert section.z_loop == pytest.approx(z_loop, rel=1e-9)
    section = line.return_path_section(F, RHO)
    # Phase z = Z1, return z = (Z0g - Z1)/3, each over the earth coupling at D = 100 mm
    z_cs = equipment.earth_coupling_per_km(F, RHO, 100)
    assert section.z_cs == pytest.approx(z_cs*0.5/2, rel=1e-9)
    assert section.z_cc - section.z_cs == pytest.approx(complex(0.2, 0.08)*0.5/2)
    assert section.z_ss - section.z_cs == pytest.approx(complex(0.6/3, 0.22/3)*0.5/2)
    # pandapower gets Z0g (the reference the return path model corrects);
    # the load flow keeps Z0n
    assert _ground_fault_z0(line) == complex(0.8, 0.3)
    assert _power_flow_z0(line) == complex(0.5, 1.5)


def test_generic_line_return_not_connected_returns_through_earth_from_d():
    line = _line(return_distance_mm=100, return_conductor='Not connected')
    assert line.return_bonding() is None and line.earth_return()
    # Earth return Z0 = Z1 + 3*Z_cs(D), project rho 100 and 50 Hz
    z_0 = complex(0.2, 0.08) + 3*equipment.earth_coupling_per_km(F, RHO, 100)
    assert _ground_fault_z0(line) == pytest.approx(z_0, rel=1e-12)
    section = line.return_path_section(F, RHO)
    assert section.kind == EARTH
    assert section.z_loop == pytest.approx((2*complex(0.2, 0.08) + z_0)/3*0.5/2, rel=1e-12)
    # Shown, read only; the entered R0g, X0g are kept
    assert line.fields['r0e_ohm_per_km']['status_enable']
    assert line.fields['r0e_ohm_per_km']['value'] == pytest.approx(z_0.real, abs=1e-4)
    assert line.fields['x0e_ohm_per_km']['value'] == pytest.approx(z_0.imag, abs=1e-4)
    assert line.fields['r0g_ohm_per_km']['value'] == 0.8
    assert _power_flow_z0(line) == complex(0.5, 1.5)
    assert line.metallic_values is None


def test_generic_line_earth_return_follows_the_project_resistivity():
    line = _line(return_distance_mm=100, return_conductor='Not connected')
    x0 = line.fields['x0e_ohm_per_km']['value']
    changed = fields.new_project_settings()
    changed['Earthing']['soil_resistivity']['value'] = 1000
    line.project_settings_changed(changed)
    assert line.fields['x0e_ohm_per_km']['value'] > x0
    assert _ground_fault_z0(line).imag == pytest.approx(line.fields['x0e_ohm_per_km']['value'], abs=1e-4)


def test_generic_line_return_at_one_end_keeps_its_metallic_loop():
    line = _line(return_distance_mm=100, return_conductor='Connected at source end only')
    assert line.return_bonding() == 'source'
    assert line.return_path_section(F, RHO).kind == EARTH
    z_0 = complex(0.2, 0.08) + 3*equipment.earth_coupling_per_km(F, RHO, 100)
    assert _ground_fault_z0(line) == pytest.approx(z_0, rel=1e-12)
    # A fault onto the conductor returns through it: the loop from Z0g
    assert line.metallic_values == pytest.approx((0.2, 0.08, 0.8, 0.3))
    assert line.metallic_loop_impedance('max') == pytest.approx(complex(1.2/3, 0.46/3)*0.5/2)
    # Back to both ends: the metallic loop is the line's own loop again
    line.set_text_field_value('return_conductor', 'Connected at both ends')
    assert line.metallic_values is None
    assert _ground_fault_z0(line) == complex(0.8, 0.3)


def test_generic_line_with_return_connected_shares_the_fault_with_the_ground():
    line = _line(return_distance_mm=100)
    section = line.return_path_section(F, RHO)
    result = ZoneModel([0, 1], [(0, 1, section)], zone_earth([0, 1], {1: 10}, {0: 1})).solve()
    i_earth = (section.z_ss - section.z_cs)/(section.z_ss + 11)
    assert abs(result.voltages[1][1]) == pytest.approx(abs(i_earth)*10, rel=1e-9)


# Earth links between networks (ADR 0047 phase 3c)

def _with_links(earth, *links):
    """``earth`` (a ZoneEarth) with earth links ``(uid, uid, Z)``; a network
    named only by a link is added with its resistance (``(uid, R)`` given
    as a fourth item)"""
    from dataclasses import replace
    networks = dict(earth.networks)
    for link in links:
        if len(link) == 4:
            networks[link[1]] = link[3]
    return replace(earth, networks=networks, links=tuple(link[:3] for link in links))


def test_earth_link_puts_two_electrodes_in_parallel_through_its_impedance():
    # TT: source 0 with RB 5 apart; board 1 (no PE) with RA 10. A second
    # electrode of 20 Ohm joined to RA by a link of 2 Ohm: RA becomes
    # 10 || (2 + 20)
    earth = zone_earth([0, 1], {1: 10}, {0: 5}, {0})
    linked = _with_links(earth, ('E:1', 'X', 2, 20))
    sec = Section(EARTH, Z_CC)
    assert zonesolver.ZoneModel([0, 1], [(0, 1, sec)], linked).return_impedances()[1] == pytest.approx(1/(1/10 + 1/22))
    # The fault loop: RA || (link + 20) in series with RB
    result = ZoneModel([0, 1], [(0, 1, sec)], linked).solve()
    assert result.dz[1] == pytest.approx(5 + 1/(1/10 + 1/22))
    # Without the link: RA + RB
    assert ZoneModel([0, 1], [(0, 1, sec)], earth).solve().dz[1] == pytest.approx(15)


def test_earth_link_to_an_ideal_network_and_with_reactance():
    earth = zone_earth([0, 1], {1: 10}, {0: 5}, {0})
    sec = Section(EARTH, Z_CC)
    # A link to an ideal earth (0 V reference): RA || Z_link
    z = complex(1, 0.5)
    result = ZoneModel([0, 1], [(0, 1, sec)], _with_links(earth, ('E:1', 'G', z, 0))).solve()
    assert result.dz[1] == pytest.approx(5 + 1/(1/10 + 1/z))


def test_earth_link_from_a_board_electrode_to_the_source_neutral_earth():
    # TT source 0 with RB 5 apart; board 1 (no PE) with RA 50. A buried
    # conductor of 1 Ohm from RA to RB: the fault current at the board
    # returns through it in parallel with RA + RB through the ground
    earth = zone_earth([0, 1], {1: 50}, {0: 5}, {0})
    result = ZoneModel([0, 1], [(0, 1, Section(EARTH, Z_CC))], _with_links(earth, ('E:1', 'S:0', 1))).solve()
    assert result.dz[1] == pytest.approx(1/(1/1 + 1/(50 + 5)))


def test_project_earth_links_join_zones_and_networks():
    # The project list reaches the earth model; a link to a network with no
    # connection keeps that network in the analysis view
    net = _network([(1, 2, new('element_line_cable', cpe='None'))], system='TT')
    networks = net.project.earth_networks
    ra = net.base_elements[('0', 'b2')].fields['earth_network']['value']
    rung = earthnetworks.add_network(networks, 'Rung', 20)
    net.project.earth_links = {'L1': earthnetworks.link_record(ra, rung, 2, 0)}
    model = zonesolver.analysis_earth_model(net, 'TN-S')
    assert rung in model.networks and [(l.a, l.b, l.z) for l in model.links] == [(ra, rung, 2)]
    r_a = zonesolver.ReturnPathModel(net, F, RHO).electrode_resistances()
    assert r_a[2] == pytest.approx(1/(1/10 + 1/22))


def test_links_from_storage_drop_invalid_entries():
    networks = {'N1': {}, 'N2': {}}
    items = [{'uid': 'L1', 'a': 'N1', 'b': 'N2', 'r_ohm': 1, 'x_ohm': 0.2},
             {'uid': 'L2', 'a': 'N1', 'b': 'N1', 'r_ohm': 1},     # to itself
             {'uid': 'L3', 'a': 'N1', 'b': 'N9', 'r_ohm': 1},     # unknown network
             {'uid': 'L4', 'a': 'N1', 'b': 'N2', 'r_ohm': 0},     # no impedance
             {'uid': 'L5', 'a': 'N1'}]                            # incomplete
    links = earthnetworks.links_from_storage(items, networks)
    assert list(links) == ['L1'] and links['L1']['x_ohm'] == 0.2


# Parallel circuits share the earth path (backlog C30)

def _grouped(z_circuits, groups):
    """Impedance matrix of conductors connected in parallel at both ends:
    ``groups`` lists the conductor indices of each group"""
    a = np.zeros((len(z_circuits), len(groups)))
    for k, members in enumerate(groups):
        a[members, k] = 1
    return np.linalg.inv(a.T @ np.linalg.inv(z_circuits) @ a)


def test_parallel_mutual_uses_the_mean_distance_between_circuits():
    assert equipment.parallel_mutual_per_km(F, RHO, 1, 0.3) == 0
    assert equipment.parallel_mutual_per_km(F, RHO, 2, 0) == 0
    assert equipment.parallel_mutual_per_km(F, RHO, 2, 0.3) == equipment.earth_coupling_per_km(F, RHO, 300)
    # Three in a row: distances s, s and 2s, geometric mean 2**(1/3)*s
    assert equipment.parallel_mutual_per_km(F, RHO, 3, 0.3) == pytest.approx(
        equipment.earth_coupling_per_km(F, RHO, 300*2**(1/3)), rel=1e-12)


def test_two_coupled_circuits_match_the_conductors_joined_in_parallel():
    # Two identical circuits (phase, return) coupled through the earth at
    # spacing s: joining the phases and the returns gives Z/2 + Z_m/2
    z = np.array([[Z_CC, Z_CS], [Z_CS, Z_SS]])
    z_m = equipment.earth_coupling_per_km(F, RHO, 300)*0.03
    full = np.block([[z, np.full((2, 2), z_m)], [np.full((2, 2), z_m), z]])
    exact = _grouped(full, [[0, 2], [1, 3]])
    section = equipment.with_parallel_mutual(Section(COUPLED, Z_CC/2, Z_SS/2, Z_CS/2), z_m, 2)
    assert np.array([[section.z_cc, section.z_cs], [section.z_cs, section.z_ss]]) == pytest.approx(exact, rel=1e-12)


@pytest.mark.parametrize('make', [
    lambda **v: new('element_line_cable', conductor_cross_section=16, length_km=0.5,
                    cpe='As an additional core\nin cable/ conduit', cpe_cross_section=16, **v),
    lambda **v: _custom(7, **v),
    lambda **v: _line(return_distance_mm=30, **v),
])
def test_spacing_changes_the_earth_path_but_not_the_metallic_loop(make):
    alone = make(parallel=3)
    spaced = make(parallel=3, circuit_spacing_m=0.2)
    assert spaced.fields['circuit_spacing_m']['status_enable']
    assert alone.circuit_spacing_missing() and not spaced.circuit_spacing_missing()
    z_m = equipment.earth_coupling_per_km(F, RHO, 200*2**(1/3))*spaced.fields['length_km']['value']
    for case in ('max', 'min'):
        a, b = alone.return_path_section(F, RHO, case), spaced.return_path_section(F, RHO, case)
        assert b.kind == COUPLED
        assert b.z_loop == pytest.approx(a.z_loop, rel=1e-12)
        assert b.z_loop == pytest.approx(spaced.loop_impedance(case), rel=1e-9)
        assert b.z_cs - a.z_cs == pytest.approx(z_m*2/3, rel=1e-9)
    # pandapower's metallic loop is unchanged
    assert _ground_fault_z0(spaced) == _ground_fault_z0(alone)


@pytest.mark.parametrize('make', [
    lambda **v: new('element_line_cable', conductor_cross_section=16, length_km=0.5, cpe='None', **v),
    lambda **v: _custom(7, return_conductor='Not connected', **v),
    lambda **v: _line(return_distance_mm=30, return_conductor='Not connected', **v),
])
def test_earth_return_of_parallel_circuits_adds_their_coupling(make):
    alone = make(parallel=2)
    spaced = make(parallel=2, circuit_spacing_m=0.2)
    assert spaced.earth_return()
    z_m = equipment.earth_coupling_per_km(F, RHO, 200)
    # Each circuit's Z0 for pandapower gains 3*(n-1)*Z_m
    assert _ground_fault_z0(spaced) - _ground_fault_z0(alone) == pytest.approx(3*z_m, rel=1e-6, abs=2e-3)
    # The loop of both circuits gains (n-1)/n*Z_m, and the section follows it
    length = spaced.fields['length_km']['value']
    assert spaced.loop_impedance() - alone.loop_impedance() == pytest.approx(z_m/2*length, rel=1e-6, abs=1e-3)
    section = spaced.return_path_section(F, RHO)
    assert section.kind == EARTH and section.z_cc == pytest.approx(spaced.loop_impedance(), rel=1e-12)


def test_spacing_shown_only_for_parallel_circuits():
    line = new('element_line_cable')
    assert not line.fields['circuit_spacing_m']['status_enable']
    line.set_text_field_value('parallel', 2)
    assert line.fields['circuit_spacing_m']['status_enable']
    assert not new('element_line_bus').fields['circuit_spacing_m']['status_enable']
    # Without the field shown, the spacing is not used
    line.set_text_field_value('circuit_spacing_m', 0.2)
    line.set_text_field_value('parallel', 1)
    assert line.parallel_mutual_per_km(F, RHO) == 0


# E04: return conductor of the library MV cables (generic line, line.csv)

def _line_library():
    import csv
    from gelectrical.core.paths import abs_path
    with open(abs_path('database', 'line.csv'), encoding='utf-8') as f:
        return {r['designation']: r for r in csv.DictReader(f, delimiter=';')}


def test_library_single_core_screen_is_the_return_conductor():
    # Single-core cables with a copper wire screen (RM/25): the three
    # screens in parallel return the earth fault current, so
    # R0g = R1 + 3*(Rs/3) = R1 + Rs, Rs per IEC 60228 class 2 copper at 20 degC
    screen = {'25': 0.727}
    rows = {name: row for name, row in _line_library().items() if ' RM/' in name}
    assert len(rows) == 12
    for name, row in rows.items():
        r_s = screen[name.split(' RM/')[1].split(' ')[0]]
        assert float(row['r0g_ohm_per_km']) == pytest.approx(float(row['r_ohm_per_km']) + r_s, abs=1e-4), name


def test_library_indian_mv_cables_return_through_the_armour():
    # IS 7098-2 three-core cables: the steel armour is the return conductor
    # (the copper tape screens are negligible), at its mean radius D
    rows = {name: row for name, row in _line_library().items() if 'A2XFY' in name}
    assert len(rows) == 18
    for name, row in rows.items():
        assert float(row['r0g_ohm_per_km']) > float(row['r_ohm_per_km']), name
        assert float(row['return_distance_mm']) > 0, name
