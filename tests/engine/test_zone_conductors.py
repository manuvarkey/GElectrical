# SPDX-License-Identifier: GPL-3.0-or-later
"""What the zone solver gets from a network (ADR 0086 D2): the conductors of
each type of line, the neutral of the switching devices, and the zones with all
conductors."""

import math

import numpy as np
import pytest

from gelectrical.core import constants, equipment
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.core.equipment import (COUPLED, EARTH, L1, N, NO_NEUTRAL, OWN_NEUTRAL, PE, PEN_NEUTRAL,
                                        PHASE, UNKNOWN_NEUTRAL, SourceData)
from gelectrical.model.earthvoltages import BASIS_NO_NEUTRAL_DATA
from gelectrical.model.zonesolver import ReturnPathModel, ZoneSet
from gelectrical.model.zonesolver.zones import open_section
from gelectrical.persistence import migrations

from .test_earthing import Net, mcb, new, set_v1

F, RHO = 50, 100
PE_CORE = 'As an additional core\nin cable/ conduit'


def cable(**values):
    base = dict(conductor_cross_section=50, neutral_xsec=1, length_km=0.1, cpe=PE_CORE, cpe_cross_section=25)
    return new('element_line_cable', **{**base, **values})


def overhead(laying, **values):
    line = new('element_line_custom')
    line.set_text_field_value('laying_type', line.laying_types[laying])
    for key, value in dict(conductor_cross_section=50, dims_dia=9, dims_d=0.4, dims_d1=0.4, dims_d2=0.4, length_km=0.5,
                           **values).items():
        line.set_text_field_value(key, value)
    return line


def generic(**values):
    base = dict(r_ohm_per_km=0.2, x_ohm_per_km=0.08, r0n_ohm_per_km=0.5, x0n_ohm_per_km=0.3, r0g_ohm_per_km=0.8,
                x0g_ohm_per_km=0.3, length_km=0.5, r_temp_degree=20, return_distance_mm=100)
    return new('element_line', **{**base, **values})


def trunking(**values):
    return new('element_line_bus', **{**dict(length_km=0.1, r_temp_degree=20, width_mm=130, height_mm=130), **values})


LINES = {'cable': cable, 'half size neutral': lambda **v: cable(neutral_xsec=0.5, **v), 'overhead': lambda **v: overhead(4, **v),
         'overhead, 1ph': lambda **v: overhead(5, **v), 'cable without CPE': lambda **v: cable(cpe='None', **v),
         'generic': generic, 'generic without D': lambda **v: generic(return_distance_mm=0, **v), 'trunking': trunking,
         'trunking without size': lambda **v: trunking(width_mm=0, **v),
         'two circuits': lambda **v: cable(parallel=2, circuit_spacing_m=0.2, **v)}


@pytest.mark.parametrize('case', ['max', 'min'])
@pytest.mark.parametrize('name', LINES)
def test_the_conductors_give_z1_and_both_z0_back(name, case):
    """The sequence impedances of the matrix are those that pandapower gets"""
    line = LINES[name]()
    if 'overhead' in name:
        line.set_text_field_value('cpe', constants.OH_CPE_NONE)
    section = line.return_path_section(F, RHO, case)
    k_t = 1 if case == 'max' else 1 + 0.004*(line.fields['endtemp_degree']['value'] - 20)
    scale = line.fields['length_km']['value']/line.parallel_circuits()
    r = line.sc_resistances()
    z_1 = complex(r['r']*k_t, line.fields['x_ohm_per_km']['value'])*scale
    z_0n = complex(r['r0n']*k_t, line.fields['x0n_ohm_per_km']['value'])*scale
    assert section.neutral == OWN_NEUTRAL and N in section.conductors
    z = section.matrix(section.conductors)
    phases, n = slice(0, 3), section.conductors.index(N)
    assert z == pytest.approx(z.T)
    # Z1: currents that add up to 0
    a = np.exp(-2j*math.pi/3)
    assert (z[phases, phases]@[1, a, a**2])[0] == pytest.approx(z_1)
    # Z0n: 1 A in each phase, 3 A back in the neutral
    currents = np.zeros(len(z), dtype=complex)
    currents[phases], currents[n] = 1, -3
    drop = z@currents
    assert drop[0] - drop[n] == pytest.approx(z_0n)
    # Z0g the same with the PE, or with the earth
    currents = np.zeros(len(z), dtype=complex)
    currents[phases] = 1
    back = 0
    if section.kind == COUPLED:
        currents[-1] = -3
        back = (z@currents)[-1]
    assert (z@currents)[0] - back == pytest.approx(3*line.loop_impedance(case) - 2*z_1)


def test_a_neutral_like_the_phases_has_their_impedance():
    # Four equal cores: X0n = 4*X1 (ADR 0034). The neutral is one of four
    for line in (cable(), overhead(5, cpe=constants.OH_CPE_NONE)):
        section = line.return_path_section(F, RHO)
        assert section.z_nn == pytest.approx(section.z_cc, rel=3e-3)
    # Half the size: twice the resistance (R without the earth return part). The
    # line data has three decimals per km
    half = cable(neutral_xsec=0.5).return_path_section(F, RHO)
    r_e = equipment.earth_resistance_per_km(F)*0.1
    assert (half.z_nn.real - r_e) == pytest.approx(2*(half.z_cc.real - r_e), abs=0.002*0.1)
    # Overhead line: the neutral is coupled over its own distance to the phases
    vertical = overhead(4, cpe=constants.OH_CPE_NONE)
    section = vertical.return_path_section(F, RHO)
    assert section.z_cn == pytest.approx(equipment.earth_coupling_per_km(F, RHO, 400*6**(1/3))*0.5)
    assert section.z_cn != pytest.approx(section.z_pp, rel=1e-3)


def test_neutral_of_the_generic_line_and_trunking():
    # Z_n = (Z0n - Z1)/3 plus the coupling
    section = generic().return_path_section(F, RHO)
    assert section.z_nn - section.z_cn == pytest.approx(complex(0.3/3, 0.22/3)*0.5)
    assert section.z_cn == pytest.approx(section.z_cs) and section.z_ns == section.z_cs
    bus = trunking(r_n_ohm_per_km=0.07, x_n_ohm_per_km=0.03).return_path_section(F, RHO)
    assert bus.z_nn - bus.z_cn == pytest.approx(complex(0.07, 0.03)*0.1)


@pytest.mark.parametrize('line', [cable(cpe='Neutral'), overhead(4, cpe=constants.OH_CPE_PEN),
                                  generic(cpe=constants.LINE_CPE_PEN), trunking(cpe=constants.LINE_CPE_PEN)])
def test_pen_is_one_conductor(line):
    section = line.return_path_section(F, RHO)
    assert section.kind == COUPLED and section.neutral == PEN_NEUTRAL
    assert N not in section.conductors and PE in section.conductors


def test_lines_without_a_neutral_and_without_data():
    # The stand-in 10000 Ohm/km is never an impedance
    for line in (cable(neutral_xsec=0), overhead(1), overhead(6), generic(r0n_ohm_per_km=10000, x0n_ohm_per_km=10000)):
        section = line.return_path_section(F, RHO)
        assert section.neutral == NO_NEUTRAL and N not in (*section.conductors, *section.joined)
    # Z0n not above Z1: there is a neutral, but its impedance is not known
    section = generic(r0n_ohm_per_km=0.2).return_path_section(F, RHO)
    assert section.neutral == UNKNOWN_NEUTRAL and N not in (*section.conductors, *section.joined)


def test_section_kinds():
    assert cable(cpe='None').return_path_section(F, RHO).kind == EARTH
    section = generic(return_distance_mm=0).return_path_section(F, RHO)
    assert section.kind == PHASE and section.joined == (PE,) and section.conductors == ('L1', 'L2', 'L3', 'N')


@pytest.mark.parametrize('poles, switched', [('SP', False), ('SPN', True), ('DP', True), ('TP', False), ('TPN', True), ('FP', True)])
def test_poles_of_an_open_device(poles, switched):
    device = mcb('Q1', 63, closed=False, poles=poles)
    (data,) = device.equipment()
    assert data.poles == poles and data.switches_neutral == switched
    assert open_section(device).joined == ((PE,) if switched else (N, PE))
    changeover = new('element_co_switch', ref='K1')
    changeover.set_text_field_value('poles', poles)
    assert [data.switches_neutral for data in changeover.equipment()] == [switched]*2


# Two TN-S sources, each with its own N-PE bond, on a changeover switch (ADR 0053)

def two_bonds(poles, w1=None):
    """T1 (node 2) - W1 - 4, generator G2 (3) - W2 - 5, changeover K1 (6: 4 or 5),
    W3 - board (7). ``w1``: another line for W1"""
    net, k = Net(), {}
    k['G1'] = net.add(new('element_grid', ref='G1'), 1)
    k['T1'] = net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), 1, 2)
    k['G2'] = net.add(new('element_generator', ref='G2', earthing_system='TN-S', neutral_earthing='Solid'), 3)
    for ref, ends, size, km in (('W1', (2, 4), 240, 0.05), ('W2', (3, 5), 240, 0.03), ('W3', (6, 7), 16, 0.04)):
        line = cable(ref=ref, conductor_cross_section=size, cpe_cross_section=size/2, length_km=km)
        k[ref] = net.add(w1 if w1 and ref == 'W1' else line, *ends)
    changeover = new('element_co_switch', ref='K1')
    changeover.set_text_field_value('poles', poles)
    k['K1'] = net.add(changeover, 6, 4, 5)
    k['B1'] = net.add(new('element_busbar', ref='B1'), 7)
    set_v1(net, net.model.base_elements[k['T1']], re_earth=migrations.EARTH_ELECTRODE, re_ohm=2)
    set_v1(net, net.model.base_elements[k['G2']], re_earth=migrations.EARTH_ELECTRODE, re_ohm=5)
    net.build(r_grid={7: 30})
    model = ReturnPathModel(net.model, F, RHO)
    return net, k, model


def full_zones(net, model, sources=None):
    return ZoneSet(net.model, model.earth_model, net.model.global_nodes, F, RHO, sources=sources)


def without_neutral(net, model):
    """The zones as the results before ADR 0086 stage 3 had them"""
    return ZoneSet(net.model, model.earth_model, net.model.global_nodes, F, RHO, conductors=(L1, PE))


@pytest.mark.parametrize('poles, second_path', [('TPN', False), ('TP', True)])
def test_neutral_of_a_changeover_joins_the_second_bond(poles, second_path):
    net, _k, model = two_bonds(poles)
    present, full = without_neutral(net, model), full_zones(net, model)
    index = next(i for i, zone in enumerate(full.zones) if 7 in zone.nodes)
    zone = full.model(index, 'max')
    # The other source, and the HV side through the substation earth of T1
    assert zone.earth.attached == {1, 3, 5}
    faults = zone.faults(L1, PE)
    dz, dz_present = zone.solve().dz, present.model(index, 'max').solve().dz
    if not second_path:
        # One bond in use: exactly the result without the neutral
        assert all(dz[node] == pytest.approx(dz_present[node], abs=1e-12) for node in dz)
        return
    # The neutral takes a good part of the fault current, so the loop is smaller
    currents = faults.state(6).line_currents(0)
    assert 0.1 < abs(currents[N]/currents[L1]) < 0.6
    loop, loop_present = (abs(z.faults(L1, PE).loop(6)) for z in (zone, present.model(index, 'max')))
    assert 0.7*loop_present < loop < 0.98*loop_present
    # The results of a project have it
    result = model.corrections({node: 11 if node == 1 else 0.4 for node in net.model.global_nodes})
    assert result[6]['max'] == pytest.approx(3*dz[6], abs=1e-12)


def test_sources_of_a_network_with_their_impedances():
    net, k, model = two_bonds('TPN')
    source = SourceData(z1=0.002+0.008j, z0=0.002+0.007j, e_v=230)
    zones = full_zones(net, model, {(2, k['T1']): source})
    index = next(i for i, zone in enumerate(zones.zones) if 7 in zone.nodes)
    zone = zones.model(index, 'max')
    assert zone.sources == {2: [source]}
    assert zone.faults(L1, N).loop(2) == pytest.approx((2*source.z1 + source.z0)/3)
    w1 = net.model.base_elements[k['W1']].return_path_section(F, RHO)
    assert zone.faults(L1, N).loop(4) == pytest.approx((2*source.z1 + source.z0)/3 + w1.z_cc - 2*w1.z_cn + w1.z_nn)


# Neutrals without data (ADR 0086 stage 3): no value rather than an assumed one

VOLTAGES = {1: 11, **dict.fromkeys((2, 3, 4, 5, 6, 7), 0.4)}


@pytest.mark.parametrize('line', [dict(r0n_ohm_per_km=0.2), dict(return_distance_mm=0)])
def test_neutral_without_data_between_two_bonds(line):
    """W1 without the impedance of its neutral, or without the distance that tells how
    the loop is shared between phase and PE"""
    net, _k, model = two_bonds('TP', w1=generic(ref='W1', **line))
    result = model.corrections(VOLTAGES)
    for node in (4, 6, 7):
        assert result[node]['unsolved'] and result[node]['basis'] == BASIS_NO_NEUTRAL_DATA, node
    # At T1 itself N and PE are joined: the way over W1 does not matter there
    assert not result[2]['unsolved']
    # The neutral switched: one bond in use, and nothing depends on it
    net, _k, model = two_bonds('TPN', w1=generic(ref='W1', **line))
    result = model.corrections(VOLTAGES)
    assert not any(result[node]['unsolved'] for node in result)
    # The loop to the neutral needs its impedance also then, beyond W1 only
    zones = model.zone_set()
    index = next(i for i, zone in enumerate(zones.zones) if 7 in zone.nodes)
    unknown = {4, 6, 7} if 'r0n_ohm_per_km' in line else set()
    assert zones.uncertain_nodes(index, 'max', N) == unknown


def test_no_neutral_above_1_kv():
    # The library gives the armour of an MV cable as Z0n. It is no neutral
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    net.add(generic(ref='W1'), 1, 2)
    net.add(new('element_transformer', ref='T1'), 2, 3)
    net.build()
    zones = ReturnPathModel(net.model, F, RHO).zone_set()
    index = next(i for i, zone in enumerate(zones.zones) if 1 in zone.nodes)
    ((_u, _w, section),) = zones.sections(index, 'max')
    assert zones.has_neutral[index] is False and section.neutral == NO_NEUTRAL
    assert zones.model(index, 'max').faults(L1, N).loop(2) is None
    assert zones.has_neutral[1 - index]


def test_zones_that_need_the_impedances_of_their_sources():
    # One source node: no. The changeover closed on both ways would join two
    net, _k, model = two_bonds('TP')
    assert model.source_networks_needed(VOLTAGES) == []
    net = Net()
    keys = [net.add(new('element_grid', ref='G1'), 1), net.add(new('element_transformer', ref='T1'), 1, 2),
            net.add(new('element_transformer', ref='T2'), 1, 3), net.add(cable(ref='W1'), 2, 3)]
    net.build()
    model = ReturnPathModel(net.model, F, RHO)
    assert model.source_networks_needed(VOLTAGES) == [([2, 3], [keys[3]])]


# Busbar field "N and PE joined here"

def board_with_bond(joined, system='TN-S', cpe=PE_CORE):
    """T1 (2) - W1 - busbar B1 (4) with an electrode of 30 Ohm"""
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    t1 = net.add(new('element_transformer', ref='T1', earthing_system=system), 1, 2)
    w1 = net.add(cable(ref='W1', cpe=cpe), 2, 4)
    net.add(new('element_busbar', ref='B1', n_pe_joined=joined), 4)
    set_v1(net, net.model.base_elements[t1], re_earth=migrations.EARTH_ELECTRODE, re_ohm=2)
    net.build(r_grid={4: 30})
    model = ReturnPathModel(net.model, F, RHO, system)
    index = next(i for i, zone in enumerate(model.zone_set().zones) if 4 in zone.nodes)
    return model, model.zone_set().model(index, 'max'), net.model.base_elements[w1].return_path_section(F, RHO)


def test_busbar_with_n_and_pe_joined():
    (_m, plain, _w), (model, joined, line) = board_with_bond(False), board_with_bond(True)
    assert plain.bonds == () and joined.bonds == (4,)
    # Two ways back, N and PE, and very little in the earth
    z_n, z_pe = line.z_cc - 2*line.z_cn + line.z_nn, line.z_cc - 2*line.z_cs + line.z_ss
    z_both = line.z_cc - line.z_cn - line.z_cs + line.z_ns
    assert plain.faults(L1, PE).loop(4) == pytest.approx(z_pe, rel=2e-3)
    assert joined.faults(L1, PE).loop(4) == pytest.approx((z_n*z_pe - z_both**2)/(z_n + z_pe - 2*z_both), rel=2e-3)
    assert joined.faults(L1, N).loop(4) == joined.faults(L1, PE).loop(4)
    assert model.corrections(VOLTAGES)[4]['max'] != 0


def test_board_without_pe_reaches_the_source_over_the_neutral():
    # The neutral is the only metal to the source: TT without the joint, TN with it
    assert [board_with_bond(joined, 'TT', cpe='None')[0].worked_out_systems()[4] for joined in (False, True)] == ['TT', 'TN']
