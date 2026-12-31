# SPDX-License-Identifier: GPL-3.0-or-later
"""The zone solver with the conductors L1, L2, L3, N and PE against hand
calculations (ADR 0086 stage 2). ``test_zone_solver_opendss.py`` compares the
same zones with OpenDSS."""

import cmath
import math

import numpy as np
import pytest

from gelectrical.core.equipment import (BOND_SECTION, EARTH, L1, N, OPEN_NEUTRAL_SECTION, OWN_NEUTRAL, PE, ZERO_SECTION,
                                        Section, SourceData, SourceNetwork)
from gelectrical.model.zonesolver import Load, ZoneModel

from .zone_cases import (ALL, E, FEEDER_LOADS, U_N, Z_BETWEEN, Z_SELF, Z_SELF_PE, line, line_without_neutral, pen_line,
                         load_flow, transformer, zone, zone_earth)

KM = 0.15
Z, Z_PE, M = Z_SELF*KM, Z_SELF_PE*KM, Z_BETWEEN*KM
SOURCE = transformer(250e3)
Z_S = (2*SOURCE.z1 + SOURCE.z0)/3        # loop of a phase through the star point
A = complex(-0.5, math.sqrt(3)/2)


def close(value, **kw):
    return pytest.approx(value, rel=1e-9, **kw)


def impedance_load(node, a, b, z):
    u = E if b == 'N' else U_N
    return Load(node=node, a=a, b=b, s_va=u**2/z.conjugate(), u_v=u, constant_power=False)


# Fault loops

def test_phase_to_pe_and_phase_to_neutral_loops():
    # One N-PE bond, at the source: all the current comes back in the one conductor
    model = zone(line(KM), {1: 10}, r_source=0)
    assert model.faults('L1', 'N').loop(1) == close(Z_S + 2*Z - 2*M)
    model = zone(line(KM))
    assert model.faults('L1', 'PE').loop(1) == close(Z_S + Z + Z_PE - 2*M)
    # The three phases are alike
    for phase in ('L2', 'L3'):
        assert model.faults(phase, 'PE').loop(1) == close(model.faults('L1', 'PE').loop(1))
    # At the source itself the loop is that of the source
    assert model.faults('L1', 'PE').loop(0) == model.faults('L1', 'N').loop(0) == close(Z_S)


def test_line_to_line_loop():
    assert zone(line(KM)).faults('L1', 'L2').loop(1) == close(2*(SOURCE.z1 + Z - M))


def test_second_bond_puts_neutral_and_pe_in_parallel():
    faults = zone(line(KM), bonds=[1]).faults('L1', 'PE')
    # Two loops with the phase in common: phase and N, phase and PE. One earth
    # electrode only, so no current in the earth
    z_n, z_pe, z_both = 2*Z - 2*M, Z + Z_PE - 2*M, Z - M
    total = z_n + z_pe - 2*z_both
    assert faults.loop(1) == close(Z_S + (z_n*z_pe - z_both**2)/total)
    currents = faults.state(1).line_currents(0)
    # The currents are those of 1 A put in at L1, so from node 1 to the source
    assert currents['L1'] == close(-1)
    assert currents['N'] == close((z_pe - z_both)/total)
    assert currents['PE'] == close((z_n - z_both)/total)
    assert currents['L2'] == close(0, abs=1e-12) and currents['L3'] == close(0, abs=1e-12)
    # Both faults are the same there
    assert zone(line(KM), bonds=[1]).faults('L1', 'N').loop(1) == close(faults.loop(1))


def test_earth_shares_the_fault_with_the_pe():
    faults = zone(line(KM), {1: 10}).faults('L1', 'PE')
    # The PE (with its earth return) in parallel with 1 and 10 Ohm in the earth
    z_pe, z_earth = Z_PE - M, 11 + M
    # Loop 1: phase and PE. Loop 2: PE and the two electrodes
    loops = np.array([[Z_S + Z + Z_PE - 2*M, -(Z_PE - M)], [-(Z_PE - M), Z_PE + 11]])
    assert z_pe + z_earth == close(loops[1, 1])
    i = np.linalg.solve(loops, [1, 0])
    assert faults.loop(1) == close(1/i[0])
    soil = faults.state(1).soil_currents()
    assert soil['E:1'] == close(-i[1]/i[0]) and soil['S:0'] == close(i[1]/i[0])


def test_pen_is_neutral_and_protective_conductor():
    model = zone(pen_line(KM))
    loop = Z_S + Z + Z_PE - 2*M
    assert model.faults('L1', 'PE').loop(1) == close(loop) == model.faults('L1', 'N').loop(1)
    # A load leads its neutral current through it, so N and PE have one voltage,
    # which is not 0 (source star point earthed through 1 Ohm, without current)
    z = 2+0.5j
    state = load_flow(model, [impedance_load(1, 'L1', 'N', z)])
    i = E/(loop + z)
    assert state.line_currents(0)['PE'] == close(-i) and 'N' not in state.line_currents(0)
    assert state.voltage('N', 1) == state.voltage('PE', 1) == close(i*(Z_PE - M))


def test_line_without_neutral_has_no_neutral_fault():
    faults = zone(line_without_neutral(KM)).faults('L1', 'N')
    assert faults.loop(1) is None and faults.loop(0) == close(Z_S)
    assert zone(line_without_neutral(KM)).faults('L1', 'PE').loop(1) == close(Z_S + Z + Z_PE - 2*M)


def test_isolated_source():
    # IT: a first fault has no loop, except through the earth network of another
    # source. A fault to the neutral has one
    nodes = [0, 1]
    earth = zone_earth(nodes, {1: 10}, {})
    model = ZoneModel(nodes, [(0, 1, line(KM))], earth, conductors=ALL, sources={0: [SOURCE]})
    assert model.faults('L1', 'PE').loop(1) is None
    assert model.faults('L1', 'N').loop(1) == close(Z_S + 2*Z - 2*M)


# Sources in parallel with their own impedances

def test_two_sources_at_one_busbar():
    big = transformer(1000e3)
    model = ZoneModel([0], [], zone_earth([0], {}, {0: 1}), conductors=ALL, sources={0: [SOURCE, big]})
    z1, z0 = (1/(1/a + 1/b) for a, b in ((SOURCE.z1, big.z1), (SOURCE.z0, big.z0)))
    faults = model.faults('L1', 'N')
    assert faults.loop(0) == close((2*z1 + z0)/3)
    # Their shares. The phases without a fault carry current from one to the other
    state = faults.state(0)
    first, second = (state.source_currents(0, k) for k in (0, 1))
    assert first['L1'] + second['L1'] == close(-1)
    share_1, share_0 = z1/SOURCE.z1, z0/SOURCE.z0
    assert first['L1'] == close(-(2*share_1 + share_0)/3)
    assert first['L2'] == close(-(share_0 - share_1)/3) == close(-second['L2'])


def test_two_sources_joined_by_a_line():
    # Sequence networks: the fault is at source 0, source 2 is behind the line.
    # Only source 0 is earthed, so nothing flows in the earth
    big, km = transformer(1000e3), 0.3
    cable = Section(EARTH, z_cc=Z_SELF*km, z_pp=Z_BETWEEN*km, neutral=OWN_NEUTRAL, z_nn=Z_SELF*km, z_cn=Z_BETWEEN*km)
    model = ZoneModel([0, 2], [(0, 2, cable)], zone_earth([0, 2], {}, {0: 1}), conductors=ALL, sources={0: [SOURCE], 2: [big]})
    z1_line = (Z_SELF - Z_BETWEEN)*km
    z0_line = z1_line + 3*(Z_SELF - Z_BETWEEN)*km
    z1 = 1/(1/SOURCE.z1 + 1/(big.z1 + z1_line))
    z0 = 1/(1/SOURCE.z0 + 1/(big.z0 + z0_line))
    assert model.faults('L1', 'N').loop(0) == close((2*z1 + z0)/3)


# Load flow

def test_neutral_voltage_of_a_single_phase_load():
    z = 2+0.5j
    state = load_flow(zone(line(KM)), [impedance_load(1, 'L1', 'N', z)])
    i = E/(Z_S + 2*Z - 2*M + z)
    currents = state.line_currents(0)
    assert currents['L1'] == close(i) and currents['N'] == close(-i) and currents['PE'] == close(0, abs=1e-9)
    # The PE has no current, but the phase and the neutral couple into it alike
    assert state.voltage('PE', 1) == close(0, abs=1e-9)
    assert state.voltage('N', 1) == close(i*(Z - M))
    # Two bonds: the PE takes a part of the neutral current
    bonded = load_flow(zone(line(KM), bonds=[1]), [impedance_load(1, 'L1', 'N', z)])
    currents = bonded.line_currents(0)
    assert currents['PE']/currents['N'] == close((Z - M)/(Z_PE - M))
    assert bonded.voltage('N', 1) == bonded.voltage('PE', 1)


def test_broken_neutral():
    loads = {'L1': 2+0.5j, 'L2': 6+1j, 'L3': 20+3j}
    state = load_flow(zone(line_without_neutral(KM)), [impedance_load(1, c, 'N', z) for c, z in loads.items()])
    # Millman: the phase currents add up to 0, so only the positive sequence
    # impedance of source and line counts
    e = dict(zip(loads, (E, E*A**2, E*A)))
    y = {c: 1/(SOURCE.z1 + Z - M + z) for c, z in loads.items()}
    star = sum(e[c]*y[c] for c in loads)/sum(y.values())
    currents = state.line_currents(0)
    for c, z in loads.items():
        assert currents[c] == close((e[c] - star)*y[c])
        assert state.voltage(c, 1) - state.voltage('N', 1) == close((e[c] - star)*y[c]*z)
    # The lightly loaded phase gets far too much voltage
    assert abs(state.voltage('L3', 1) - state.voltage('N', 1)) > 1.3*E


def test_phase_to_phase_load():
    z = 5+1j
    state = load_flow(zone(line(KM)), [impedance_load(1, 'L1', 'L2', z)])
    i = E*(1 - A**2)/(2*(SOURCE.z1 + Z - M) + z)
    currents = state.line_currents(0)
    assert currents['L1'] == close(i) and currents['L2'] == close(-i)
    assert currents['N'] == close(0, abs=1e-9) and state.voltage('N', 1) == close(0, abs=1e-9)


@pytest.mark.parametrize('section, bonds', [(line(KM), []), (line(KM), [1]), (pen_line(KM), [])])
def test_constant_power_and_what_the_zone_takes_from_its_source(section, bonds):
    loads = [Load(node=1, a=c, b='N', s_va=s, u_v=E) for c, s in zip(('L1', 'L2', 'L3'), FEEDER_LOADS)]
    loads.append(Load(node=1, a='L2', b='L3', s_va=5e3+1e3j, u_v=U_N))
    state = load_flow(zone(section, bonds=bonds), loads)
    # The power at the source is that of the loads and the losses of the line
    taken = sum((state.voltage(c, 0) - state.voltage('N', 0))*i.conjugate() for c, i in state.source_currents(0).items())
    currents = state.line_currents(0)
    losses = sum((state.voltage(c, 0) - state.voltage(c, 1))*i.conjugate() for c, i in currents.items())
    assert taken == pytest.approx(sum(load.s_va for load in loads) + losses, rel=1e-6)
    assert losses.real > 0


def test_values_of_the_prototype():
    """Neutral and PE currents of ADR 0086, *Evidence*"""
    def run(section, **kw):
        loads = [Load(node=1, a=c, b='N', s_va=s, u_v=E, constant_power=kw.pop(c, True))
                 for c, s in zip(('L1', 'L2', 'L3'), FEEDER_LOADS)]
        return load_flow(zone(section, {1: 10}, **kw), loads).line_currents(0)
    assert abs(run(line(KM))['N']) == pytest.approx(69.2, abs=0.05)
    bonded = run(line(KM), bonds=[1])
    assert abs(bonded['N']) == pytest.approx(45.6, abs=0.05) and abs(bonded['PE']) == pytest.approx(23.3, abs=0.05)


def test_load_without_a_solution():
    # More power than the line can carry: no value, not a wrong one
    assert load_flow(zone(line(5)), [Load(node=1, a='L1', b='N', s_va=300e3, u_v=E)]) is None


def test_ideal_sources_have_no_load_flow():
    model = ZoneModel([0, 1], [(0, 1, line(KM))], zone_earth([0, 1], {}, {0: 1}), conductors=ALL)
    with pytest.raises(ValueError):
        load_flow(model, [])


# Corrections: the actual loop less the loop of pandapower's sequence networks

def loop_of_sequences(z1, z0):
    return (2*z1 + z0)/3


def test_source_impedance_drops_out_with_one_source():
    # The same fault current goes through the source in both networks
    ideal = zone(line(KM), {1: 10}, bonds=[1]).changed(sources=None)
    real = zone(line(KM), {1: 10}, bonds=[1])
    for node in (0, 1):
        assert real.solve().dz[node] == pytest.approx(ideal.solve().dz[node], rel=1e-9, abs=1e-12)


def test_correction_with_two_sources_of_their_own_impedance():
    # Two different transformers, joined by a line: the loop that pandapower has, plus
    # the correction, is the loop of the whole network
    model = zone(line(KM), {1: 10}, second=True)
    section, tie = line(KM), line(0.03)
    s0, s2 = model.sources[0][0], model.sources[2][0]

    def seen(which, node):
        a, b = (getattr(s, which) for s in (s0, s2))
        z_tie, z_line = (getattr(sec, 'z_' + which[1]) for sec in (tie, section))
        source = a*(b + z_tie)/(a + b + z_tie)
        return source + (z_line if node else 0)
    solved, faults = model.solve(), model.faults(L1, PE)
    for node in (0, 1):
        present = loop_of_sequences(seen('z1', node), seen('z0', node))
        assert present + solved.dz[node] == close(faults.loop(node))


def test_common_impedance_of_two_sources():
    # A grid behind two transformers. As a matrix it is exact: the same loop as one
    # source with the grid and both transformers in parallel, with the two on one node
    z_grid, z_t = 0.004 + 0.02j, 0.003 + 0.009j
    z1 = np.array([[z_grid + z_t, z_grid], [z_grid, z_grid + z_t]])
    y1, y0 = np.linalg.inv(z1), np.eye(2)/z_t
    feeder = SourceNetwork(nodes=(0, 2), y1=y1, y0=y0, y0_star=y0)
    sections = [(0, 1, line(KM)), (0, 2, ZERO_SECTION)]
    model = ZoneModel([0, 1, 2], sections, zone_earth([0, 1, 2], {}, {0: 0, 2: 0}), feeder=feeder)
    assert model.faults(L1, N).loop(0) == close(loop_of_sequences(z_grid + z_t/2, z_t/2))
    assert model.faults('L1', 'L2').loop(0) == close(2*(z_grid + z_t/2))


def test_impedance_in_the_neutral_point():
    # Zn between star point and earth: in the loop to earth, not in the loop to the neutral
    source, z_n = SOURCE, 0.5 + 0.2j
    y1, y0, star = (np.array([[1/z]]) for z in (source.z1, source.z0 + 3*z_n, source.z0))
    earth = zone_earth([0, 1], {}, {0: 0})
    (key,) = [(node, uid) for node, uid in earth.neutral]
    model = ZoneModel([0, 1], [(0, 1, line(KM))], earth, feeder=SourceNetwork(nodes=(0,), y1=y1, y0=y0, y0_star=star),
                      neutral_impedances={key: z_n})
    assert model.solve().dz[1] == pytest.approx(0, abs=1e-12)
    assert model.faults(L1, PE).loop(0) == close(Z_S + z_n)
    assert model.faults(L1, N).loop(1) == close(Z_S + 2*Z - 2*M)


def test_neutral_and_other_phases_carry_nothing_with_one_bond():
    # One source and one N-PE bond: the neutral and the other phases carry no
    # fault current, so leaving them out changes nothing
    nodes, sections = [0, 1, 2], [(0, 1, line(KM)), (1, 2, line(0.05))]
    earth = zone_earth(nodes, {1: 10, 2: 30}, {0: 1})
    present = ZoneModel(nodes, sections, earth, conductors=(L1, PE))
    full = ZoneModel(nodes, sections, earth, conductors=ALL)
    a, b = present.solve(), full.solve()
    for node in nodes:
        assert b.dz[node] == pytest.approx(a.dz[node], abs=1e-12)
        assert b.voltages[node] == {k: pytest.approx(v, abs=1e-12) for k, v in a.voltages[node].items()}


def test_neutral_of_switching_devices():
    # Source 0 - device - board 1, and the other way of the neutral. Only a device
    # that switches the neutral takes it away when open
    def loop(device, a, b):
        model = ZoneModel([0, 1], [(0, 1, device)], zone_earth([0, 1], {}, {0: 1}), conductors=ALL, sources={0: [SOURCE]})
        return model.faults(a, b).loop(1)
    assert loop(ZERO_SECTION, 'L1', 'N') == close(Z_S)
    for device in (BOND_SECTION, OPEN_NEUTRAL_SECTION):
        assert loop(device, 'L1', 'PE') is None
    # N and PE are bonded at the source: joined at the board only through the device
    assert loop(BOND_SECTION, 'N', 'PE') == 0
    assert loop(OPEN_NEUTRAL_SECTION, 'N', 'PE') is None


def test_source_data_gives_z1_and_z0():
    source = SourceData(z1=0.1+0.2j, z0=0.3+0.1j, e_v=E)
    model = ZoneModel([0], [], zone_earth([0], {}, {0: 0}), conductors=ALL, sources={0: [source]})
    assert model.faults('L1', 'L2').loop(0) == close(2*source.z1)
    assert model.faults('L1', 'N').loop(0) == close((2*source.z1 + source.z0)/3)


# Loads near the voltage limit (ADR 0086 D4)

@pytest.mark.parametrize('bonds', [(), (1,)])
@pytest.mark.parametrize('angle', [0, 0.5])
def test_load_flow_up_to_the_voltage_limit(bonds, angle):
    # One load from L1 to N at the board. Its loop has one impedance Z, so with s = Z*conj(S)
    # |U|^4 + (2*Re(s) - E^2)*|U|^2 + |s|^2 = 0. The largest power has equal roots
    model = zone(line(0.15), electrodes={1: 10}, bonds=bonds)

    def voltage(power):
        loads = [Load(node=1, a='L1', b='N', s_va=power*cmath.exp(1j*angle), u_v=E, constant_power=True)]
        state = load_flow(model, loads)
        return None if state is None else state.voltage('L1', 1) - state.voltage('N', 1)

    u_open, u = voltage(1e-6), voltage(1000)
    z = (u_open - u)/(1000*cmath.exp(1j*angle)/u).conjugate()
    turned = z*cmath.exp(-1j*angle)
    limit = abs(u_open)**2/(2*(abs(z) + turned.real))
    for share in (0.5, 0.9, 0.99, 0.999):
        s = turned*share*limit
        b = abs(u_open)**2 - 2*s.real
        assert abs(voltage(share*limit)) == pytest.approx(math.sqrt((b + math.sqrt(b*b - 4*abs(s)**2))/2), rel=2e-3)
    assert voltage(1.001*limit) is None and voltage(1.5*limit) is None
