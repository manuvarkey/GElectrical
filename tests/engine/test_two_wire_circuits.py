# SPDX-License-Identifier: GPL-3.0-or-later
"""Circuits behind single-phase transformers (ADR 0086 stage 5): small networks against hand
calculations and against OpenDSS, an independent program that is a part of the test
environment only. OpenDSS needs ``ppm_antifloat=0`` for a transformer without an earthed pole
and ``x=0`` on every resistor (ADR 0086)."""

import cmath
import math

import numpy as np
import pytest
from dss import DSS

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.core import constants
from gelectrical.elementmodel import busbar, load, shunt, transformer
from gelectrical.model import twowire
from gelectrical.model.powerengine import loadflow
from gelectrical.model.powerengine.shortcircuit import FaultSettings
from gelectrical.model.studies import EarthFaultStudy, LoadFlowStudy, PowerNetworks, TimeSeriesStudy
from gelectrical.model.studyresults import NOTE_NO_SUPPLY, NOTE_NOT_POSSIBLE
from gelectrical.model.zonesolver import ReturnPathModel

from .test_circuit_phases import breaker, key, load_1ph, make, network, source, wire

U_N = 415
E = U_N/math.sqrt(3)
TURN = cmath.exp(-2j*math.pi/3)
SOURCE = {'A': E, 'B': E*TURN, 'C': E*TURN**2}
# Rated primary voltage of each connection
PRIMARIES = {'A': 230, 'C': 230, 'B-C': 400, 'C-A': 400}
Z_1, Z_1N = 0.05 + 0.01j, 0.07 + 0.02j     # the line above: a phase, and the neutral
Z_2, Z_2N = 0.1 + 0.02j, 0.12 + 0.03j      # the line behind
S_LOAD = 6e3*(0.8 + 0.6j)


def unit(phase, **values):
    return make(transformer.SinglePhaseTransformer, **{
        'ref': 'T1', 'phase': phase, 'sn_kva': 10, 'vn_hv_kv': PRIMARIES.get(phase, 230)/1e3, 'vn_lv_kv': 0.23,
        'vk_percent': 3, 'p_load_w': 210, 'p_iron_w': 130, 'i0_percent': 3, **values})


def line(ref, z, z_n, **values):
    return wire(ref, r=z.real, x=z.imag, rn=z_n.real, xn=z_n.imag, **{'c0g_nf_per_km': 0, **values})


def feeder(phase, load=None, unit_values=None, grid=None, **line_values):
    """Grid, 1, W1, 2, T1, 3, W2, 4, load"""
    return network((source(**(grid or {})), 1), (line('W1', Z_1, Z_1N), 1, 2), (unit(phase, **(unit_values or {})), 2, 3),
                   (line('W2', Z_2, Z_2N, **line_values), 3, 4),
                   (load or load_1ph('X1', sn_kva=6, cos_phi=0.8), 4))


def run(net, three_phase=True, diversity=False):
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    return LoadFlowStudy(power, ReturnPathModel(net, 50, 100), three_phase, diversity).run()


def z_unit(percent=3, p_load_w=210, sn_va=10e3, u=230):
    """Impedance (Ohm) at the secondary, by hand"""
    r = p_load_w*(u/sn_va)**2
    z = percent/100*u**2/sn_va
    return complex(r, math.sqrt(z**2 - r**2))


S_NO_LOAD = complex(130, math.sqrt(300**2 - 130**2))


def by_hand(phase, s=S_LOAD, i0=S_NO_LOAD):
    """``(voltage at the primary, current into the transformer, voltage at the load, current of the
    load)`` of :func:`feeder`"""
    first, *second = phase.split('-')
    e = SOURCE[first] - (SOURCE[second[0]] if second else 0)
    ratio = 230/PRIMARIES[phase]
    z_1 = 2*Z_1 if second else Z_1 + Z_1N
    u_p, u_l = e, e*ratio
    for _ in range(200):
        i_l = np.conj(s/u_l)
        i_p = i_l*ratio + np.conj(i0/PRIMARIES[phase]**2)*u_p
        u_p = e - z_1*i_p
        u_l = u_p*ratio - (z_unit() + Z_2 + Z_2N)*i_l
    return u_p, i_p, u_l, i_l


class OpenDss:
    """:func:`feeder` in OpenDSS. Terminals 1 to 4 of a bus are the phases and the neutral above
    the transformer, 1 and 2 the poles behind it. ``z_source``: (Z1, Z0) of the supply"""

    def __init__(self, phase, commands=(), z_source=(1e-9j, 1e-9j), e=E):
        z1, z0 = z_source
        ends = ['ABC'.index(letter) + 1 for letter in phase.split('-')]
        primary = 'b2.%d.%d' % (ends[0], ends[1] if len(ends) > 1 else 4)
        for command in (
                'Clear', 'Set DefaultBaseFrequency=50',
                'New Circuit.c bus1=b1.1.2.3 bus2=b1.4.4.4 phases=3 basekv=%r pu=1 Z1=[%r, %r] Z0=[%r, %r] basefreq=50' % (
                    e*math.sqrt(3)/1e3, z1.real, z1.imag, z0.real, z0.imag),
                'New Reactor.earth bus1=b1.4 bus2=b1.0 phases=1 r=1e-6 x=0',
                *('New Reactor.w1%d bus1=b1.%d bus2=b2.%d phases=1 r=%r x=%r' % (k, k, k, z.real, z.imag)
                  for k, z in ((1, Z_1), (2, Z_1), (3, Z_1), (4, Z_1N))),
                'New Transformer.t phases=1 windings=2 buses=(%s b3.1.2) conns=(wye wye) kvs=(%r 0.23) kvas=(10 10) '
                '%%rs=(1.05 1.05) xhl=%r ppm_antifloat=0' % (primary, PRIMARIES[phase]/1e3, math.sqrt(3**2 - 2.1**2)),
                *('New Reactor.w2%d bus1=b3.%d bus2=b4.%d phases=1 r=%r x=%r' % (k, k, k, z.real, z.imag)
                  for k, z in ((1, Z_2), (2, Z_2N))),
                # One pole is earthed over a large resistance: the circuit is isolated
                'New Reactor.isolated bus1=b3.2 bus2=b3.0 phases=1 r=1e6 x=0',
                *(command.replace('PRIMARY', primary) for command in commands),
                'Set voltagebases=[0.415, 0.23]', 'CalcVoltageBases', 'Set tolerance=1e-10', 'Set maxiterations=200', 'Solve'):
            DSS.Text.Command = command
            assert not DSS.Error.Description, (command, DSS.Error.Description)
        assert DSS.ActiveCircuit.Solution.Converged

    @staticmethod
    def voltage(bus, a, b):
        DSS.ActiveCircuit.SetActiveBus(bus)
        active = DSS.ActiveCircuit.ActiveBus
        nodes, values = list(active.Nodes), active.Voltages
        u = [complex(*values[2*nodes.index(k):2*nodes.index(k) + 2]) for k in (a, b)]
        return u[0] - u[1]

    @staticmethod
    def current(element):
        DSS.ActiveCircuit.SetActiveElement(element)
        return complex(*DSS.ActiveCircuit.ActiveCktElement.Currents[:2])


# Load flow

@pytest.mark.parametrize('phase', PRIMARIES)
def test_load_flow_by_hand_and_in_opendss(phase):
    net = feeder(phase)
    result = run(net)
    u_p, i_p, u_l, i_l = by_hand(phase)

    # Step 1: the circuit behind the transformer
    values = result.elements[key(net, 'W2')].values
    assert result.nodes[4]['vm_pu'] == pytest.approx(abs(u_l)/230, abs=1e-6)
    assert values['i_a_ka']*1e3 == pytest.approx(abs(i_l), rel=1e-5)
    assert result.elements[key(net, 'X1')].values['p_mw'] == pytest.approx(4.8e-3)
    # The voltage drop counts from the terminals of the transformer
    u_3 = u_l + (Z_2 + Z_2N)*i_l
    assert result.nodes[4]['drop'] == pytest.approx((abs(u_3) - abs(u_l))/230*100, abs=1e-4)
    assert result.nodes[3]['drop'] == 0

    # Step 2: the transformer, and the line above it
    values = result.elements[key(net, 'T1')].values
    s = u_p*np.conj(i_p)
    assert complex(values['p_hv_mw'], values['q_hv_mvar'])*1e6 == pytest.approx(s, abs=0.05)
    assert values['pl_mw']*1e6 == pytest.approx(130*(abs(u_p)/PRIMARIES[phase])**2 + z_unit().real*abs(i_l)**2, rel=1e-5)
    assert values['loading_percent'] == pytest.approx(max(abs(i_l)*230, abs(i_p)*PRIMARIES[phase])/10e3*100, rel=1e-5)
    values = result.elements[key(net, 'W1')].values
    assert [values['i_%s_ka' % c.lower()]*1e3 for c in 'ABC'] == pytest.approx(
        [abs(i_p) if c in phase else 0 for c in 'ABC'], rel=1e-5, abs=1e-3)

    # Step 3: the same in OpenDSS
    other = OpenDss(phase, [
        'New Load.x bus1=b4.1.2 phases=1 kv=0.23 kw=4.8 kvar=3.6 model=1 vminpu=0.01 vmaxpu=10',
        'New Load.i0 bus1=PRIMARY phases=1 kv=%r kw=%r kvar=%r model=2 vminpu=0.01 vmaxpu=10' % (
            PRIMARIES[phase]/1e3, S_NO_LOAD.real/1e3, S_NO_LOAD.imag/1e3)])
    assert result.nodes[4]['vm_pu']*230 == pytest.approx(abs(other.voltage('b4', 1, 2)), abs=2e-3)
    assert abs(i_l) == pytest.approx(abs(other.current('Reactor.w21')), rel=1e-5)
    assert abs(i_p) == pytest.approx(abs(other.current('Reactor.w1%d' % ('ABC'.index(phase[0]) + 1))), rel=1e-5)


@pytest.mark.parametrize('phase', PRIMARIES)
def test_balanced_run_has_the_same_power_in_three_equal_parts(phase):
    """As any single phase load. The voltage at the primary is that of the balanced network"""
    net = feeder(phase)
    result = run(net, three_phase=False)
    e = SOURCE[phase[0]] - (SOURCE[phase[2]] if '-' in phase else 0)
    ratio = 230/PRIMARIES[phase]
    u, i_l = 1, 0      # u: voltage of node 2 against that of the source
    for _ in range(100):
        u_p = e*u
        u_l = u_p*ratio - (z_unit() + Z_2 + Z_2N)*i_l
        i_l = np.conj(S_LOAD/u_l)
        s = u_p*ratio*np.conj(i_l) + S_NO_LOAD*(abs(u_p)/PRIMARIES[phase])**2
        u = 1 - Z_1*np.conj(s/3/(E*u))/E
    values = result.elements[key(net, 'T1')].values
    assert complex(values['p_hv_mw'], values['q_hv_mvar'])*1e6 == pytest.approx(s, abs=0.05)
    assert result.nodes[2]['vm_pu'] == pytest.approx(abs(u), abs=1e-7)
    assert result.nodes[4]['vm_pu'] == pytest.approx(abs(u_l)/230, abs=1e-6)


def motor():
    made = make(load.Motor1ph, ref='X1', p_kw=1.7, efficiency=85, cos_phi=0.8)
    made.calculate_parameters()
    return made


@pytest.mark.parametrize('other, s, constant_power', [
    (make(load.Load, ref='X1', sn_kva=5, cos_phi=0.8), 4e3 + 3e3j, True),
    (make(load.AsymmetricLoad, ref='X1', p_a_kw=1, p_b_kw=2, q_c_kvar=1), 3e3 + 1e3j, True),
    (motor(), 2e3 + 1.5e3j, True),
    (make(shunt.ShuntCapacitor, ref='X1', p_kw=0, q_kvar=-1, vn_kv=0.23), -1e3j, False)])
def test_all_power_of_a_load_is_between_the_poles(other, s, constant_power):
    net = feeder('A', other)
    result = run(net)
    values = result.elements[key(net, 'X1')].values
    taken = s if constant_power else s*result.nodes[4]['vm_pu']**2
    assert complex(values['p_mw'], values['q_mvar'])*1e6 == pytest.approx(taken, rel=1e-6)
    into = result.elements[key(net, 'W2')].values
    i = into['i_a_ka']*1e3
    assert complex(into['p_a_from_mw'], into['q_a_from_mvar'])*1e6 == pytest.approx(taken + (Z_2 + Z_2N)*i**2, abs=0.01)


def test_diversity_of_a_busbar_behind_the_transformer():
    def board(df):
        return network((source(), 1), (line('W1', Z_1, Z_1N), 1, 2), (unit('A'), 2, 3), (make(busbar.BusBar, ref='B1', DF=df), 3),
                       (line('W2', Z_2, Z_2N), 3, 4), (load_1ph('X1', sn_kva=6, cos_phi=0.8), 4))
    full, half = (run(board(df), diversity=True).elements for df in (1, 0.5))
    # The line and the load have their full power. Half of the load is given back at the busbar
    assert half[0, 5].values['p_mw'] == full[0, 5].values['p_mw'] == pytest.approx(4.8e-3)
    assert full[0, 2].values['p_hv_mw'] - half[0, 2].values['p_hv_mw'] == pytest.approx(2.4e-3, rel=0.05)


@pytest.mark.parametrize('phase', PRIMARIES)
def test_diversity_of_a_busbar_above_the_transformer(phase):
    """The busbar gives back half of the load, between the conductors that the primary is connected to"""
    net = network((source(), 1), (line('W1', Z_1, Z_1N), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.5), 2), (breaker('Q1'), 2, 5),
                  (unit(phase), 5, 3), (line('W2', Z_2, Z_2N), 3, 4), (load_1ph('X1', sn_kva=6, cos_phi=0.8), 4))
    values = run(net, diversity=True).elements[key(net, 'W1')].values
    first, *second = phase.split('-')
    e, ratio = SOURCE[first] - (SOURCE[second[0]] if second else 0), 230/PRIMARIES[phase]
    z_1 = 2*Z_1 if second else Z_1 + Z_1N
    u_p, u_l = e, e*ratio
    for _ in range(200):
        i_l = np.conj(S_LOAD/u_l)
        i = i_l*ratio + np.conj(S_NO_LOAD/PRIMARIES[phase]**2)*u_p - np.conj(S_LOAD/2/u_p)
        u_p = e - z_1*i
        u_l = u_p*ratio - (z_unit() + Z_2 + Z_2N)*i_l
    for letter in 'ABC':
        expected = abs(i) if letter in phase else 0
        assert values['i_%s_ka' % letter.lower()]*1e3 == pytest.approx(expected, rel=1e-5, abs=2e-3), letter


@pytest.mark.parametrize('three_phase', [False, True])
@pytest.mark.parametrize('upper, lower', [(0.8, 1), (1, 0.8), (0.8, 0.5), (0, 1)])
def test_diversity_counts_demand_factors_behind_the_transformer(three_phase, upper, lower):
    """A load with a demand factor of 0.5 and one out of service, behind a transformer between two busbars (C138)"""
    net = network((source(), 1), (line('W1', Z_1, Z_1N), 1, 2), (make(busbar.BusBar, ref='B1', DF=upper), 2), (breaker('Q1'), 2, 5),
                  (unit('A'), 5, 3), (make(busbar.BusBar, ref='B2', DF=lower), 3), (load_1ph('X1', sn_kva=6, cos_phi=1, scaling=0.5), 3),
                  (load_1ph('X2', sn_kva=9, cos_phi=1, in_service=False), 3))
    elements = run(net, three_phase, diversity=True).elements
    values, unit_values = elements[key(net, 'W1')].values, elements[key(net, 'T1')].values
    phases = 'abc' if three_phase else ('',)
    names = [(('p_%s_from_mw' % c, 'pl_%s_mw' % c) if c else ('p_from_mw', 'pl_mw')) for c in phases]
    drawn = sum(values[power] - values[loss] for power, loss in names) - unit_values['pl_mw']
    assert drawn*1e3 == pytest.approx(6*0.5*lower*upper, abs=1e-3)


@pytest.mark.parametrize('three_phase', [False, True])
def test_time_series(three_phase):
    net = feeder('A')
    factors = [1, 0.5] + [0.25]*22
    name = net.base_elements[key(net, 'X1')].fields['load_profile']['value']
    profiles = constants.default_load_profile()
    profiles[name][1][0].update(xval=list(range(25)), yval=factors + factors[:1])
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    result = TimeSeriesStudy(power, ReturnPathModel(net, 50, 100), profiles, three_phase).run()
    one = run(net, three_phase)
    for name in ('p_hv_mw', 'loading_percent'):
        series = result.elements[key(net, 'T1')].values[name]
        assert len(series) == 24 and series[0] == pytest.approx(one.elements[key(net, 'T1')].values[name], rel=1e-6)
        assert series[0] > series[1] > series[2] == pytest.approx(series[23])
    assert result.elements[key(net, 'X1')].values['p_mw'] == pytest.approx([4.8e-3*part for part in factors])


# Faults

def faults(net, **settings):
    """The line to earth study: ``{node: NeutralFault}`` between the poles, and the whole result"""
    power = PowerNetworks(net, 50).earth_fault
    result = EarthFaultStudy(power, FaultSettings(**settings), ReturnPathModel(net, 50, 100)).run()
    return result.neutral, result


def at_20(z, temperature=20):
    """Impedance of an aluminium conductor at a temperature, from that at 90 degC: with 228 K to
    20 degC (IEC 60949), from there with 0.004 per K (IEC 60909-0)"""
    return complex(z.real*(228 + 20)/(228 + 90)*(1 + 0.004*(temperature - 20)), z.imag)


@pytest.mark.parametrize('r_fault', [0, 0.5])
@pytest.mark.parametrize('phase', PRIMARIES)
def test_fault_between_the_poles(phase, r_fault):
    net = feeder(phase, grid=dict(s_sc_max_mva=5, s_sc_min_mva=4))
    found, result = faults(net, r_fault_ohm=r_fault)
    between, u_1 = '-' in phase, PRIMARIES[phase]
    # Step 1: by hand, c*U/|Z|. The minimum has the conductors at 250 degC, as this cable has it
    for index, (case, s_sc, c, temperature) in enumerate((('max', 5e6, 1.05, 20), ('min', 4e6, 0.95, 250))):
        x = {'max': 1.05, 'min': 0.95}[case]*U_N**2/s_sc/math.sqrt(1.01)
        z_grid = complex(0.1*x, x)
        z_1, z_1n, z_2, z_2n = (at_20(z, temperature) for z in (Z_1, Z_1N, Z_2, Z_2N))
        above = 2*(z_grid + z_1) if between else z_grid + z_1 + z_1n
        at_terminals = above*(230/u_1)**2 + z_unit()
        for node, z in ((3, at_terminals), (4, at_terminals + z_2 + z_2n)):
            assert found[node][index]*1e3 == pytest.approx(c*230/abs(z + r_fault), rel=1e-4), (case, node)
    # Step 2: not earthed, so there is no current to earth
    assert result.nodes[3].ik1_max == result.nodes[4].ik1_max == 0


@pytest.mark.parametrize('phase', PRIMARIES)
def test_fault_between_the_poles_in_opendss(phase):
    """Conductors at 20 degC. The source has the voltage that gives 1.05 x 230 V behind the transformer"""
    cold = {name: at_20(value) for name, value in (('Z_1', Z_1), ('Z_1N', Z_1N), ('Z_2', Z_2), ('Z_2N', Z_2N))}
    found, _result = faults(feeder(phase, grid=dict(s_sc_max_mva=5)))
    x = 1.05*U_N**2/5e6/math.sqrt(1.01)
    e = 1.05*PRIMARIES[phase]/(math.sqrt(3) if '-' in phase else 1)
    with pytest.MonkeyPatch.context() as patch:
        for name, value in cold.items():
            patch.setitem(globals(), name, value)
        for node in (3, 4):
            other = OpenDss(phase, ['New Fault.f bus1=b%d.1 bus2=b%d.2 phases=1 r=1e-6' % (node, node)],
                            z_source=(complex(0.1*x, x),)*2, e=e)
            assert found[node].ik_max*1e3 == pytest.approx(abs(other.current('Fault.f')), rel=2e-4)
            # What the devices above see: the current by the ratio of the rated voltages
            k = 'ABC'.index(phase[0]) + 1
            assert abs(other.current('Reactor.w1%d' % k)) == pytest.approx(
                abs(other.current('Fault.f'))*230/PRIMARIES[phase], rel=1e-5)


@pytest.mark.parametrize('phase, parts', [('A', (1, 0, 0)), ('C', (0, 0, 1)), ('B-C', (0, 1, -1)), ('C-A', (-1, 0, 1))])
def test_currents_in_the_phases_above(phase, parts):
    """refer() and the shares give the real current: that behind times the rated ratio"""
    net = feeder(phase)
    circuit = net.two_wire.circuits[key(net, 'T1')]
    net.two_wire.set_node_voltages({2: 0.415})
    referred = 100*0.23/0.415      # what protectionduty.refer makes of 100 A
    assert [referred*part for part in circuit.primary_currents] == pytest.approx(
        [100*230/PRIMARIES[phase]*part for part in parts])


# Circuits that are not calculated, and parts without supply

def problem(net, ref='T1'):
    return net.two_wire.circuits[key(net, ref)].problem


def two_units(second_primary, second_secondary, *more, **values):
    second = {**dict(ref='T2'), **values}
    return network((source(), 1), (line('W1', Z_1, Z_1N), 1, 2), (unit('A'), 2, 3), (unit('A', **second), second_primary, second_secondary),
                   (line('W2', Z_2, Z_2N), 3, 4), (load_1ph('X1', sn_kva=3, cos_phi=1), 4), *more)


CASES = {
    'parallel': (lambda: two_units(2, 3), 'T1', twowire.PARALLEL),
    'cascade': (lambda: two_units(4, 5, (load_1ph('X2', sn_kva=1, cos_phi=1), 5)), 'T2', twowire.CASCADE),
    'other supply': (lambda: network((source(), 1), (unit('A'), 1, 2), (source(ref='G2', vn_kv=0.23), 2),
                                     (load_1ph('X1', 'A', sn_kva=3), 2)), 'T1', twowire.OTHER_SUPPLY),
    'open phase': (lambda: feeder('As circuit'), 'T1', twowire.OPEN_PHASE),
    'load loss above Usc': (lambda: feeder('A', unit_values=dict(p_load_w=400)), 'T1', twowire.BAD_DATA),
}


@pytest.mark.parametrize('three_phase', [False, True])
@pytest.mark.parametrize('case', CASES)
def test_not_calculated_with_the_reason(case, three_phase):
    """No value, never a value that could pass a check. The network above keeps the power of the loads"""
    make_network, ref, reason = CASES[case]
    net = make_network()
    assert problem(net, ref) == reason
    result = run(net, three_phase)
    assert NOTE_NOT_POSSIBLE + reason in [item.reason for item in result.unsolved]
    assert 'loading_percent' not in getattr(result.elements.get(key(net, ref)), 'values', {})
    found, study = faults(net)
    if case != 'other supply':
        node = net.element_nodes(key(net, ref))[1]
        assert node not in result.nodes or math.isnan(result.nodes[node]['vm_pu'])
        assert found[node].ik_max is None and found[node].basis == NOTE_NOT_POSSIBLE + reason
        assert study.nodes[node].ik1_max is None


def test_power_of_a_circuit_that_is_not_calculated_stays_in_the_network():
    """Two units on one circuit: each takes half of the load, without losses"""
    net = two_units(2, 3)
    result = run(net)
    values = result.elements[key(net, 'W1')].values
    u = result.nodes[2]['vm_a_pu']*E
    assert values['i_a_ka']*1e3 == pytest.approx(3000/u, rel=1e-5)


def test_open_devices_leave_a_circuit_without_supply():
    def net(above, behind):
        return network((source(), 1), (breaker('Q1', 'A', closed=above), 1, 2), (unit('As circuit'), 2, 3),
                       (breaker('Q2', closed=behind), 3, 4), (load_1ph('X1', sn_kva=3), 4))
    # Open above: no result anywhere behind
    result = run(net(False, True))
    assert set(result.nodes) == {1} and set(result.elements) == {(0, 0)}
    (part,) = result.unsolved
    assert part.reason == NOTE_NO_SUPPLY and part.nodes == (2, 3, 4)
    # Open behind: the transformer has its no-load power only
    result = run(net(True, False))
    assert result.nodes[3]['vm_pu'] == pytest.approx(E/230) and 4 not in result.nodes
    assert complex(result.elements[0, 2].values['p_hv_mw'], result.elements[0, 2].values['q_hv_mvar'])*1e6 == pytest.approx(
        S_NO_LOAD*(E/230)**2, rel=1e-6)
    (part,) = result.unsolved
    assert part.reason == NOTE_NO_SUPPLY and part.nodes == (4,) and part.ekeys == ((0, 4),)


def test_a_load_that_is_too_large_is_an_error():
    with pytest.raises(loadflow.NotConverged, match='single-phase transformer T1'):
        run(feeder('A', load_1ph('X1', sn_kva=500, cos_phi=1)))
