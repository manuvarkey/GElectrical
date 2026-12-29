# SPDX-License-Identifier: GPL-3.0-or-later
"""The unbalanced load flow has the power of every element (backlog C124). pandapower leaves out
what it does not know without a message, so each type of element is checked here by hand, and
against the balanced run, in networks solved by pandapower alone and in zones solved in turns."""

import cmath
import math
import os

import numpy as np
import pytest
from dss import DSS
from pandapower.pf import runpp_3ph as pandapower_3ph

from gelectrical import persistence, undo
from gelectrical.model.project import ProjectModel
from gelectrical.core import constants
from gelectrical.elementmodel import busbar, generator, load, shunt, ward
from gelectrical.elementmodel.registry import ELEMENT_MODELS
from gelectrical.model.powerengine import loadflow, powerbalance, zoneexchange
from gelectrical.model.powerengine.powerbalance import C_GRID, PowerLeftOut, check_power
from gelectrical.model.studies import LoadFlowStudy, PowerNetworks, TimeSeriesStudy
from gelectrical.model.zonesolver import ReturnPathModel, ZoneSet

from .test_circuit_phases import breaker, key, make, network, source, wire

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E_V = 415/math.sqrt(3)
Z_PHASE, Z_NEUTRAL = 0.1 + 0.02j, 0.15 + 0.03j

# Element, its values and the power (kVA) that it takes from phase A, B and C, or from
# A-B, B-C and C-A ('delta')
MOTOR = 15*(1 + 0.75j)       # 15 kW at cos phi 0.8
ELEMENTS = {
    'load': (load.Load, {'sn_kva': 20, 'cos_phi': 0.8}, 'wye', [20*(0.8 + 0.6j)/3]*3),
    'load with a demand factor': (load.Load, {'sn_kva': 20, 'cos_phi': 0.8, 'scaling': 0.5}, 'wye', [10*(0.8 + 0.6j)/3]*3),
    'asymmetric load, star': (load.AsymmetricLoad, {'p_a_kw': 6, 'p_b_kw': 3, 'q_a_kvar': 2}, 'wye', [6 + 2j, 3, 0]),
    'asymmetric load, delta': (load.AsymmetricLoad, {'p_a_kw': 6, 'p_b_kw': 3, 'q_a_kvar': 2, 'type': 'delta'}, 'delta',
                               [6 + 2j, 3, 0]),
    'single phase load': (load.SinglePhaseLoad, {'sn_kva': 5, 'cos_phi': 0.8, 'phase': 'B'}, 'wye', [0, 4 + 3j, 0]),
    'single phase load between two phases': (load.SinglePhaseLoad, {'sn_kva': 5, 'cos_phi': 0.8, 'phase': 'B-C'}, 'delta',
                                             [0, 4 + 3j, 0]),
    'motor': (load.Motor3ph, {'p_kw': 17, 'efficiency': 85, 'cos_phi': 0.8}, 'delta', [20*(1 + 0.75j)/3]*3),
    'single phase motor': (load.Motor1ph, {'p_kw': 3.4, 'efficiency': 85, 'cos_phi': 0.8, 'phase': 'C'}, 'wye', [0, 0, 4 + 3j]),
    'asynchronous motor': (generator.Motor, {'p_kw': 15, 'cos_phi': 0.8}, 'delta', [MOTOR/3]*3),
    'static generator': (generator.StaticGenerator, {'p_mw': 0.012, 'q_mvar': 0.003}, 'wye', [-4 - 1j]*3),
    'single phase static generator': (generator.SinglePhaseStaticGenerator, {'p_kw': 4, 'q_kvar': 1, 'phase': 'A'}, 'wye',
                                      [-4 - 1j, 0, 0]),
    'shunt': (shunt.Shunt, {'p_kw': 9, 'q_kvar': 3}, 'impedance', [3 + 1j]*3),
    'capacitor': (shunt.ShuntCapacitor, {'p_kw': 0, 'q_kvar': -12}, 'impedance', [-4j]*3),
}
BALANCED = [name for name, (_class, _values, _kind, s) in ELEMENTS.items() if len(set(s)) == 1]


def by_hand(kind, powers, z_phase=Z_PHASE, z_neutral=Z_NEUTRAL):
    """``(currents of the phases, voltages of the phases to the neutral at the load)`` behind a line of
    three phases and a neutral at a stiff source"""
    turn = cmath.exp(-2j*math.pi/3)
    e = E_V*np.array([1, turn, turn**2])
    s = np.array(powers, dtype=complex)*1e3
    u = e
    for _ in range(300):
        if kind == 'delta':
            branch = np.conj(s/(u - np.roll(u, -1)))
            i = branch - np.roll(branch, 1)
        else:
            i = np.conj(s/u) if kind == 'wye' else np.conj(s)/E_V**2*u
        u = e - z_phase*i - z_neutral*i.sum()
    return i, u


def line(**values):
    return wire('W1', r=Z_PHASE.real, x=Z_PHASE.imag, rn=Z_NEUTRAL.real, xn=Z_NEUTRAL.imag, **values)


def element(name, **values):
    cls, given, _kind, _powers = ELEMENTS[name]
    made = make(cls, ref='X1', **given, **values)
    if hasattr(made, 'calculate_parameters'):
        made.calculate_parameters()     # the rated power of a motor follows from its other values
    return made


def run(net, three_phase=True, diversity=False):
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    return LoadFlowStudy(power, ReturnPathModel(net, 50, 100), three_phase, diversity).run()


def line_flow(result, net, ref='W1'):
    """Power (kVA) into the line, in total"""
    values = result.elements[key(net, ref)].values
    names = [('p_%s_from_mw' % c, 'q_%s_from_mvar' % c) for c in 'abc'] if result.three_phase else [('p_from_mw', 'q_from_mvar')]
    return sum(complex(values[p], values[q]) for p, q in names)*1e3


def test_every_element_that_takes_power_is_checked_here():
    checked = {cls.code for cls, *_rest in ELEMENTS.values()}
    # A ward and an extended ward are not possible in an unbalanced run (below, and backlog C36).
    # test_two_wire_circuits.py checks the single-phase transformer
    assert set(constants.CIRCUIT_LOAD_CODES) - checked == {'element_ward', 'element_xward', constants.TRAFO_1PH_CODE}


@pytest.mark.parametrize('in_turns', [False, True])
@pytest.mark.parametrize('name', ELEMENTS)
def test_the_line_has_the_current_of_the_element(monkeypatch, name, in_turns):
    if in_turns:
        monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
    net = network((source(), 1), (line(), 1, 2), (element(name), 2))
    result = run(net)
    _cls, _values, kind, powers = ELEMENTS[name]
    i, u = by_hand(kind, powers)
    values = result.elements[key(net, 'W1')].values
    assert [values['i_%s_ka' % c]*1e3 for c in 'abc'] == pytest.approx(abs(i), rel=1e-5, abs=2e-3)
    assert [result.nodes[2]['vm_%s_pu' % c] for c in 'abc'] == pytest.approx(abs(u)/E_V, abs=1e-6)
    # Into the line: the power of the element and the losses
    losses = (abs(i)**2).sum()*Z_PHASE + abs(i.sum())**2*Z_NEUTRAL
    taken = sum(powers) if kind != 'impedance' else powers[0]*(abs(u)**2).sum()/E_V**2
    assert abs(line_flow(result, net) - (taken + losses/1e3)) < 1e-3


@pytest.mark.parametrize('name', BALANCED)
def test_a_balanced_element_gives_the_same_in_both_runs(name):
    net = network((source(), 1), (line(), 1, 2), (element(name), 2))
    balanced, unbalanced = run(net, False), run(net, True)
    assert abs(line_flow(unbalanced, net) - line_flow(balanced, net)) < 1e-5
    assert abs(line_flow(balanced, net)) > 1
    for gnode, values in balanced.nodes.items():
        assert [unbalanced.nodes[gnode]['vm_%s_pu' % c] for c in 'abc'] == pytest.approx([values['vm_pu']]*3, abs=1e-8)


# The older motor element (C124)

def test_asynchronous_motor_with_diversity_and_out_of_service():
    # The diversity factor of a busbar holds for the loads below it. This motor is not one of them, balanced or not
    board = make(busbar.BusBar, ref='B1', DF=0.5)
    net = network((source(), 1), (line(), 1, 2), (board, 2), (element('asynchronous motor'), 2),
                  (make(load.Load, ref='X2', sn_kva=10, cos_phi=0.8), 2))
    balanced, unbalanced = run(net, False, True), run(net, True, True)
    i, _u = by_hand('delta', [(MOTOR + 4 + 3j)/3]*3)
    for result in (balanced, unbalanced):
        assert abs(line_flow(result, net) - (MOTOR + 4 + 3j + 3*abs(i[0])**2*Z_PHASE/1e3)) < 1e-3
    off = network((source(), 1), (line(), 1, 2), (element('asynchronous motor', in_service=False), 2))
    assert abs(line_flow(run(off), off)) < 1e-6


def test_asynchronous_motor_in_a_time_series():
    net = network((source(), 1), (line(), 1, 2), (element('asynchronous motor'), 2))
    profile = constants.default_load_profile()
    hourly = {}
    for three_phase in (False, True):
        power = PowerNetworks(net, 50, 'load_flow').load_flow
        study = TimeSeriesStudy(power, ReturnPathModel(net, 50, 100), profile, three_phase)
        factors, values = study.load_factors()[key(net, 'X1')], study.run().elements[key(net, 'W1')].values
        hourly[three_phase] = values['loading_percent']
        assert len(factors) == 24 and max(factors) > 0
        for factor, loading in zip(factors, hourly[three_phase]):
            i, _u = by_hand('delta', [MOTOR*factor/3]*3)
            assert loading/100*(50*0.8) == pytest.approx(abs(i[0]), rel=1e-5)     # the line carries 50 A x 0.8
    assert hourly[True] == pytest.approx(hourly[False], rel=1e-6)


def test_asynchronous_motor_beside_a_single_phase_load_against_opendss():
    # The voltages at the motor are not balanced. It takes no current from the neutral
    net = network((source(), 1), (line(), 1, 2), (element('asynchronous motor'), 2),
                  (make(load.SinglePhaseLoad, ref='X2', phase='A', sn_kva=8, cos_phi=0.8), 2))
    result = run(net)

    def command(text):
        DSS.Text.Command = text
        assert not DSS.Error.Description, (text, DSS.Error.Description)

    z = (Z_PHASE + Z_NEUTRAL, Z_NEUTRAL)     # the neutral is the return path: own and mutual part
    rows = ['(%s)' % ' | '.join(' '.join(str(getattr(z[a != b], part)) for b in range(3)) for a in range(3)) for part in ('real', 'imag')]
    for text in ('Clear', 'Set DefaultBaseFrequency=50',
                 'New Circuit.c bus1=s phases=3 basekv=0.415 pu=1 Z1=[1e-7, 1e-6] Z0=[1e-7, 1e-6] basefreq=50',
                 'New Line.w bus1=s bus2=b phases=3 rmatrix=%s xmatrix=%s cmatrix=(0 | 0 0 | 0 0 0) length=1 basefreq=50' % tuple(rows),
                 'New Load.m bus1=b phases=3 conn=delta kv=0.415 kw=15 kvar=11.25 model=1 vminpu=0.01 vmaxpu=10',
                 'New Load.x bus1=b.1 phases=1 kv=%r kw=6.4 kvar=4.8 model=1 vminpu=0.01 vmaxpu=10' % (E_V/1e3),
                 'Set voltagebases=[0.415]', 'CalcVoltageBases', 'Set tolerance=1e-8', 'Set maxiterations=300', 'Solve'):
        command(text)
    assert DSS.ActiveCircuit.Solution.Converged
    DSS.ActiveCircuit.SetActiveBus('b')
    voltages = DSS.ActiveCircuit.ActiveBus.Voltages
    expected = [abs(complex(*voltages[2*k:2*k + 2])) for k in range(3)]
    assert [result.nodes[2]['vm_%s_pu' % c]*E_V for c in 'abc'] == pytest.approx(expected, abs=1e-3)
    DSS.ActiveCircuit.SetActiveElement('Line.w')
    currents = DSS.ActiveCircuit.ActiveCktElement.Currents
    expected = [abs(complex(*currents[2*k:2*k + 2])) for k in range(3)]
    values = result.elements[key(net, 'W1')].values
    assert [values['i_%s_ka' % c]*1e3 for c in 'abc'] == pytest.approx(expected, abs=2e-3)


# Diversity factors of busbars (C112)

COUNTED = [name for name, (cls, *_rest) in ELEMENTS.items() if cls.code in constants.LOAD_ELEMENT_CODES]


@pytest.mark.parametrize('in_turns', [False, True])
@pytest.mark.parametrize('factor', [0.4, 0])
@pytest.mark.parametrize('name', COUNTED)
def test_a_diversity_factor_takes_the_power_off_the_same_phases(monkeypatch, name, factor, in_turns):
    """The load is at the busbar, so the line above has the current of a load with the ``factor`` of its power,
    in every phase. With a factor of 0 it has none."""
    if in_turns:
        monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
    net = network((source(), 1), (line(), 1, 2), (make(busbar.BusBar, ref='B1', DF=factor), 2), (breaker('Q1'), 2, 3),
                  (element(name), 3))
    result = run(net, diversity=True)
    _cls, _values, kind, powers = ELEMENTS[name]
    i, u = by_hand(kind, [factor*power for power in powers])
    values = result.elements[key(net, 'W1')].values
    assert [values['i_%s_ka' % c]*1e3 for c in 'abc'] == pytest.approx(abs(i), rel=1e-5, abs=2e-3)
    assert values['i_n_ka']*1e3 == pytest.approx(abs(i.sum()), rel=1e-5, abs=2e-3)
    assert [result.nodes[2]['vm_%s_pu' % c] for c in 'abc'] == pytest.approx(abs(u)/E_V, abs=1e-6)


# Diversity factors with the demand factor of the load, and out of service (C138)

def feeder_kva(net, three_phase):
    """Power (kVA) of a load flow with diversity into the line W1, without the losses of the line"""
    result = run(net, three_phase, diversity=True)
    values = result.elements[key(net, 'W1')].values
    names = ['pl_%s_mw' % c for c in 'abc'] if three_phase else ['pl_mw']
    return line_flow(result, net).real - sum(values[name] for name in names)*1e3


@pytest.mark.parametrize('three_phase', [False, True])
@pytest.mark.parametrize('load_df, busbar_df, expected', [(0.5, 0.8, 8), (0.5, 0.5, 5), (0.5, 0, 0), (1, 0.8, 16), (0, 0.5, 0)])
def test_diversity_counts_the_demand_factor_of_the_load(three_phase, load_df, busbar_df, expected):
    # 20 kVA at cos phi 1. The factor of the load holds first, then that of the busbar
    net = network((source(), 1), (line(), 1, 2), (make(busbar.BusBar, ref='B1', DF=busbar_df), 2),
                  (make(load.Load, ref='X1', sn_kva=20, cos_phi=1, scaling=load_df), 2))
    assert feeder_kva(net, three_phase) == pytest.approx(expected, abs=1e-3)


@pytest.mark.parametrize('three_phase', [False, True])
def test_diversity_takes_nothing_off_for_a_load_out_of_service(three_phase):
    net = network((source(), 1), (line(), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.5), 2),
                  (make(load.Load, ref='X1', sn_kva=20, cos_phi=1), 2),
                  (make(load.Load, ref='X2', sn_kva=60, cos_phi=1, in_service=False), 2),
                  (make(load.AsymmetricLoad, ref='X3', p_a_kw=6, in_service=False), 2))
    assert feeder_kva(net, three_phase) == pytest.approx(10, abs=1e-3)


@pytest.mark.parametrize('three_phase', [False, True])
def test_diversity_of_nested_busbars_with_demand_factors(three_phase):
    # Lower busbar: 0.5 x (0.5 x 20 + 9) = 9.5. Upper one: 0.8 x (9.5 + 0.25 x 12) = 10 kW
    net = network((source(), 1), (line(), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.8), 2),
                  (breaker('Q1'), 2, 3), (make(busbar.BusBar, ref='B2', DF=0.5), 3),
                  (make(load.Load, ref='X1', sn_kva=20, cos_phi=1, scaling=0.5), 3),
                  (make(load.AsymmetricLoad, ref='X2', p_a_kw=5, p_b_kw=4), 3),
                  (make(load.Load, ref='X3', sn_kva=12, cos_phi=1, scaling=0.25), 2))
    assert feeder_kva(net, three_phase) == pytest.approx(10, abs=1e-3)


@pytest.mark.parametrize('three_phase', [False, True])
def test_diversity_with_demand_factors_in_a_project(three_phase):
    """cov_radial_lv with a demand factor of 0.5 for each load and 0.8 for the board: 0.4 of the full load"""
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, os.path.join(ROOT, 'tests', 'projects', 'cov_radial_lv.gepro'))
    for element in model.drawing_models[0].elements:
        if element.code in constants.LOAD_ELEMENT_CODES:
            element.fields['scaling']['value'] = 0.5
        elif element.code == 'element_busbar':
            element.fields['DF']['value'] = 0.8
    model.setup_base_model()
    result = run(model.networkmodel, three_phase, diversity=True)
    names = [('p_%s_hv_mw' % c, 'pl_%s_mw' % c) for c in 'abc'] if three_phase else [('p_hv_mw', 'pl_mw')]
    losses = sum(flow.values[loss] for flow in result.elements.values() if flow.kind in ('line', 'trafo') for _p, loss in names)
    (values,) = [flow.values for flow in result.elements.values() if flow.kind == 'trafo']
    full = 15*0.9 + 20*0.85 + 30*0.8 + 5.5/0.85 + 3*0.8 + 1.1/0.85     # kW
    assert (sum(values[p] for p, _loss in names) - losses)*1e3 == pytest.approx(0.4*full, abs=1e-3)


def phase_load(ref, connection, powers):
    """An asymmetric load with ``powers`` in kVA, of each phase or between A-B, B-C and C-A"""
    values = {'%s_%s_%s' % (name, c, unit): getattr(complex(power), part) for c, power in zip('abc', powers)
              for name, unit, part in (('p', 'kw', 'real'), ('q', 'kvar', 'imag'))}
    return make(load.AsymmetricLoad, ref=ref, type=connection, **values)


@pytest.mark.parametrize('in_turns', [False, True])
def test_diversity_of_two_busbars_in_series_against_opendss(monkeypatch, in_turns):
    """Three lines, a busbar with the factor 0.6 behind the first and one with 0.5 behind the second. The lower one
    takes off half of the loads, the upper one 0.4 of the other half."""
    if in_turns:
        monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
    delta, star, between = [9 + 3j, 4 + 1j, 0], [2 + 1j, 0, 3], 4 + 3j     # kVA
    net = network((source(), 1), (line(), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.6), 2),
                  (wire('W2', r=0.1, x=0.02, rn=0.15, xn=0.03), 2, 3), (make(busbar.BusBar, ref='B2', DF=0.5), 3),
                  (wire('W3', r=0.1, x=0.02, rn=0.15, xn=0.03), 3, 4), (phase_load('X1', 'delta', delta), 4),
                  (phase_load('X2', 'wye', star), 4),
                  (make(load.SinglePhaseLoad, ref='X3', phase='C-A', sn_kva=5, cos_phi=0.8), 4))
    result = run(net, diversity=True)

    # Step 1: the same in OpenDSS, each part of a load as a load of its own. What a busbar takes off is a negative load
    z = (Z_PHASE + Z_NEUTRAL, Z_NEUTRAL)
    rows = tuple('(%s)' % ' | '.join(' '.join(str(getattr(z[a != b], part)) for b in range(3)) for a in range(3))
                 for part in ('real', 'imag'))
    parts = [('%d.%d' % (k + 1, (k + 1) % 3 + 1), 0.415, power) for k, power in enumerate(delta)]
    parts += [('3.1', 0.415, between)] + [(str(k + 1), E_V/1e3, power) for k, power in enumerate(star)]
    loads = ['New Load.x%d_%d bus1=b%d.%s phases=1 kv=%r kw=%r kvar=%r model=1 vminpu=0.01 vmaxpu=10' % (
                 bus, k, bus, ends, kv, factor*complex(power).real, factor*complex(power).imag)
             for bus, factor in ((4, 1), (3, -0.5), (2, -0.4*0.5)) for k, (ends, kv, power) in enumerate(parts) if power]
    for text in ('Clear', 'Set DefaultBaseFrequency=50',
                 'New Circuit.c bus1=b1 phases=3 basekv=0.415 pu=1 Z1=[1e-7, 1e-6] Z0=[1e-7, 1e-6] basefreq=50',
                 *('New Line.w%d bus1=b%d bus2=b%d phases=3 rmatrix=%s xmatrix=%s cmatrix=(0 | 0 0 | 0 0 0) length=1 '
                   'basefreq=50' % (k, k, k + 1, *rows) for k in (1, 2, 3)), *loads,
                 'Set voltagebases=[0.415]', 'CalcVoltageBases', 'Set tolerance=1e-9', 'Set maxiterations=300', 'Solve'):
        DSS.Text.Command = text
        assert not DSS.Error.Description, (text, DSS.Error.Description)
    assert DSS.ActiveCircuit.Solution.Converged

    # Step 2: compare
    def phases(values):
        return [abs(complex(*values[2*k:2*k + 2])) for k in range(3)]

    for node in (2, 3, 4):
        DSS.ActiveCircuit.SetActiveBus('b%d' % node)
        assert [result.nodes[node]['vm_%s_pu' % c]*E_V for c in 'abc'] == pytest.approx(
            phases(DSS.ActiveCircuit.ActiveBus.Voltages), abs=1e-3), node
    for k in (1, 2, 3):
        DSS.ActiveCircuit.SetActiveElement('Line.w%d' % k)
        values = result.elements[key(net, 'W%d' % k)].values
        assert [values['i_%s_ka' % c]*1e3 for c in 'abc'] == pytest.approx(
            phases(DSS.ActiveCircuit.ActiveCktElement.Currents), abs=2e-3), k


@pytest.mark.parametrize('in_turns', [False, True])
@pytest.mark.parametrize('name', ['asymmetric load, delta', 'single phase load between two phases'])
def test_a_load_between_the_phases_in_a_time_series(monkeypatch, name, in_turns):
    # A time series has the load profiles and no diversity factors of busbars
    if in_turns:
        monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
    net = network((source(), 1), (line(), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.5), 2), (element(name), 2))
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    study = TimeSeriesStudy(power, ReturnPathModel(net, 50, 100), constants.default_load_profile(), True)
    factors, values = study.load_factors()[key(net, 'X1')], study.run().elements[key(net, 'W1')].values
    _cls, _values, kind, powers = ELEMENTS[name]
    assert len(factors) == len(values['i_a_ka']) == 24 and max(factors) > 0
    for hour, factor in enumerate(factors):
        i, _u = by_hand(kind, [factor*power for power in powers])
        assert [values['i_%s_ka' % c][hour]*1e3 for c in 'abc'] == pytest.approx(abs(i), rel=1e-5, abs=2e-3), hour


# What is left out is said

@pytest.mark.parametrize('values', [{'ps_mw': 0.01}, {'pz_mw': 0.01, 'qz_mvar': 0.005}])
@pytest.mark.parametrize('gnode', [1, 2])
def test_a_ward_stops_the_unbalanced_run_with_its_name(gnode, values):
    net = network((source(), 1), (line(), 1, 2), (make(ward.Ward, ref='X7', **values), gnode))
    with pytest.raises(PowerLeftOut, match='cannot calculate these elements: X7'):
        run(net)


def test_an_element_that_pandapower_leaves_out_stops_the_run(monkeypatch):
    # The state before the correction of C124: the motor keeps its own type
    monkeypatch.setattr(zoneexchange, 'set_connections', lambda *_args: None)
    net = network((source(), 1), (line(), 1, 2), (element('asynchronous motor'), 2))
    with pytest.raises(PowerLeftOut, match='cannot calculate these elements: X1'):
        run(net)


def test_a_power_that_does_not_arrive_in_the_result_stops_the_run():
    # Whatever the reason: the check compares the result with the elements
    net = network((source(), 1), (line(), 1, 2), (element('load'), 2))
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    loadflow.run_unbalanced(power)
    check_power(power)
    power.net.load['p_mw'] *= 1.001     # 16 W
    with pytest.raises(PowerLeftOut, match='0.016 kVA'):
        check_power(power)


def test_the_motor_cannot_be_placed_in_a_project():
    # It is kept in the engine only (ADR 0051), so no project had the error
    assert generator.Motor.code not in ELEMENT_MODELS


# Power of the grid (backlog C123)

def grid_power(result, net, ref='G1'):
    """Power (kVA) of a grid by phase"""
    values = result.elements[key(net, ref)].values
    return np.array([complex(values['p_%s_mw' % c], values['q_%s_mvar' % c]) for c in 'abc'])*1e3


@pytest.mark.parametrize('in_turns', [False, True])
@pytest.mark.parametrize('name', ELEMENTS)
def test_the_grid_has_the_power_of_an_element_at_its_own_node(monkeypatch, name, in_turns):
    if in_turns:
        monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
    behind = make(load.Load, ref='X2', sn_kva=9, cos_phi=1)
    net = network((source(), 1), (line(), 1, 2), (behind, 2), (element(name), 1))
    result = run(net)
    _cls, _values, kind, powers = ELEMENTS[name]
    i, _u = by_hand('wye', [3]*3)
    line_phase = 3 + abs(i[0])**2*Z_PHASE/1e3
    # The source is stiff. Between two phases each of them gives its voltage times the current
    turn = cmath.exp(-2j*math.pi/3)
    e = E_V*np.array([1, turn, turn**2])
    s = np.array(powers, dtype=complex)*1e3
    if kind == 'delta':
        branch = np.conj(s/(e - np.roll(e, -1)))
        own = e*np.conj(branch - np.roll(branch, 1))/1e3
    else:
        own = s/1e3
    assert abs(grid_power(result, net) - own - line_phase).max() < 2e-3
    assert abs(grid_power(result, net).sum() - sum(powers) - 3*line_phase) < 2e-3


@pytest.mark.parametrize('in_turns', [False, True])
def test_grids_at_one_node_share_the_power_as_in_the_balanced_run(monkeypatch, in_turns):
    if in_turns:
        monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
    net = network((source(), 1), (source(ref='G2'), 3), (breaker('Q1'), 1, 3), (line(), 1, 2), (element('load'), 2),
                  (make(load.Load, ref='X2', sn_kva=10, cos_phi=0.8), 3))
    result = run(net)
    values = run(net, False).elements[key(net, 'G1')].values
    balanced = complex(values['p_mw'], values['q_mvar'])*1e3
    for ref in ('G1', 'G2'):
        assert abs(grid_power(result, net, ref) - balanced/3).max() < 1e-3
    assert abs(2*balanced - 30*(0.8 + 0.6j)) < 1     # the loads, and the losses in the line


def test_diversity_at_the_node_of_the_grid():
    board = make(busbar.BusBar, ref='B1', DF=0.5)
    net = network((source(), 1), (line(), 1, 2), (board, 1), (element('load'), 1))
    assert abs(grid_power(run(net, True, True), net).sum() - 10*(0.8 + 0.6j)) < 1e-3


# Grids with a zero sequence impedance that is not Z1 (C141)

GRIDS = [{}, {'x0x_max': 3}, {'x0x_max': 0.3}, {'x0x_max': 10, 'r0x0_max': 0}, {'r0x0_max': 1}, {'rx_max': 0.5}]


def real_grid(ref='G1', **values):
    return source(ref=ref, **{'s_sc_max_mva': 10, 'rx_max': 0.1, 'r0x0_max': 0.1, 'x0x_max': 1, **values})


def grid_impedances(values):
    """Z1 and Z0 (Ohm) of a grid"""
    z = C_GRID*0.415**2/values.get('s_sc_max_mva', 10)
    x = z/math.hypot(1, values.get('rx_max', 0.1))
    return complex(values.get('rx_max', 0.1), 1)*x, complex(values.get('r0x0_max', 0.1), 1)*values.get('x0x_max', 1)*x


def opendss_at_the_grid(grids):
    """``(voltages, kVA of the phases)`` at the node of ``grids`` with the loads of
    :func:`network_with_loads_at_the_grid`"""
    # The load flow holds the positive sequence voltage at the node, so only Z2 and Z0 are left
    z2, z0 = (1/sum(1/z for z in values) for values in zip(*map(grid_impedances, grids)))
    z = (Z_PHASE + Z_NEUTRAL, Z_NEUTRAL)
    rows = tuple('(%s)' % ' | '.join(' '.join(str(getattr(z[a != b], part)) for b in range(3)) for a in range(3))
                 for part in ('real', 'imag'))
    for text in ('Clear', 'Set DefaultBaseFrequency=50',
                 'New Circuit.c bus1=s phases=3 basekv=0.415 pu=1 Z1=[1e-8, 1e-7] Z2=[%r, %r] Z0=[%r, %r] basefreq=50' % (
                     z2.real, z2.imag, z0.real, z0.imag),
                 'New Line.w bus1=s bus2=b phases=3 rmatrix=%s xmatrix=%s cmatrix=(0 | 0 0 | 0 0 0) length=1 basefreq=50' % rows,
                 'New Load.x1 bus1=b.2 phases=1 kv=%r kw=4 kvar=3 model=1 vminpu=0.01 vmaxpu=10' % (E_V/1e3),
                 'New Load.x2 bus1=s.1.2 phases=1 kv=0.415 kw=8 kvar=6 model=1 vminpu=0.01 vmaxpu=10',
                 'New Load.x3 bus1=s.3 phases=1 kv=%r kw=9 kvar=0 model=1 vminpu=0.01 vmaxpu=10' % (E_V/1e3),
                 'Set voltagebases=[0.415]', 'CalcVoltageBases', 'Set tolerance=1e-10', 'Set maxiterations=500', 'Solve'):
        DSS.Text.Command = text
        assert not DSS.Error.Description, (text, DSS.Error.Description)
    assert DSS.ActiveCircuit.Solution.Converged

    def phases(values):
        return np.array([complex(*values[2*k:2*k + 2]) for k in range(3)])

    DSS.ActiveCircuit.SetActiveBus('s')
    voltages = phases(DSS.ActiveCircuit.ActiveBus.Voltages)
    DSS.ActiveCircuit.SetActiveElement('Vsource.source')
    return voltages, -phases(DSS.ActiveCircuit.ActiveCktElement.Powers)


def network_with_loads_at_the_grid(*grids):
    """The grids at one node with two loads, and a third load behind a line"""
    parts = [(real_grid('G%d' % (k + 1), **values), 1 if k == 0 else 2 + k) for k, values in enumerate(grids)]
    parts += [(breaker('Q%d' % k), 1, 2 + k) for k in range(1, len(grids))]
    return network(*parts, (line(), 1, 2), (element('single phase load'), 2),
                   (make(load.SinglePhaseLoad, ref='X2', phase='A-B', sn_kva=10, cos_phi=0.8), 1),
                   (make(load.SinglePhaseLoad, ref='X3', phase='C', sn_kva=9, cos_phi=1), 1))


@pytest.mark.parametrize('in_turns', [False, True])
@pytest.mark.parametrize('grids', [*([values] for values in GRIDS), [{'x0x_max': 3}, {'s_sc_max_mva': 25, 'r0x0_max': 1}]])
def test_power_and_voltage_of_a_grid_against_opendss(monkeypatch, grids, in_turns):
    if in_turns:
        monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
    net = network_with_loads_at_the_grid(*grids)
    result = run(net)
    voltages, power = opendss_at_the_grid(grids)
    assert [result.nodes[1]['vm_%s_pu' % c]*E_V for c in 'abc'] == pytest.approx(abs(voltages), abs=1e-3)
    for k in range(len(grids)):
        assert abs(grid_power(result, net, 'G%d' % (k + 1)) - power/len(grids)).max() < 1e-3


@pytest.mark.parametrize('in_turns', [False, True])
def test_power_of_a_grid_in_a_time_series(monkeypatch, in_turns):
    if in_turns:
        monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
    net = network((real_grid(x0x_max=3), 1), (line(), 1, 2), (element('single phase load'), 2))
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    study = TimeSeriesStudy(power, ReturnPathModel(net, 50, 100), constants.default_load_profile(), True)
    factors, elements = study.load_factors()[key(net, 'X1')], study.run().elements
    grid, wire_values = elements[key(net, 'G1')].values, elements[key(net, 'W1')].values
    assert len(factors) == len(grid['p_b_mw']) == 24
    for hour, factor in enumerate(factors):
        given = np.array([complex(grid['p_%s_mw' % c][hour], grid['q_%s_mvar' % c][hour]) for c in 'abc'])*1e3
        # Only phase B has a current: the load and the losses in the phase and the neutral
        current = wire_values['i_b_ka'][hour]*1e3
        expected = factor*(4 + 3j) + current**2*(Z_PHASE + Z_NEUTRAL)/1e3
        assert abs(given - [0, expected, 0]).max() < 1e-3, hour


@pytest.mark.parametrize('gnode', [1, 2])
@pytest.mark.parametrize('name', ['asynchronous motor', 'static generator'])
def test_an_element_without_a_connection_stops_the_run(monkeypatch, name, gnode):
    def without_connection(power_network, _neutral_nodes):
        power_network.net.sgen['type'] = None

    monkeypatch.setattr(zoneexchange, 'set_connections', without_connection)
    net = network((real_grid(x0x_max=3), 1), (line(), 1, 2), (element(name), gnode), (make(load.Load, ref='X2', sn_kva=9, cos_phi=1), 2))
    with pytest.raises(PowerLeftOut, match='cannot calculate these elements: X1'):
        run(net)
    # The comparison of the powers alone finds it as well
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    without_connection(power, None)
    loadflow.run_unbalanced(power)
    given = sum(values.sum() for values in powerbalance.source_powers(power).values())*1e3
    line_values = power.net.res_line_3ph.iloc[0]
    losses = sum(complex(line_values['pl_%s_mw' % c], line_values['ql_%s_mvar' % c]) for c in 'abc')*1e3
    _cls, _values, _kind, powers = ELEMENTS[name]
    missing = 9 + sum(powers) + losses - given
    assert abs(missing - sum(powers)) < 1e-2


@pytest.mark.parametrize('gnode, message', [(1, 'voltages at the grid G1'), (2, 'power from the grids differs')])
@pytest.mark.parametrize('name', ['single phase load', 'single phase static generator', 'asymmetric load, delta'])
def test_an_element_that_pandapower_drops_for_any_reason_stops_the_run(monkeypatch, name, gnode, message):
    # The element is in the tables with a valid connection, but not in the calculation. At the node of
    # the grid its power is in the sum of the grid too, so the voltage of the grid has to show it
    mapping = pandapower_3ph._load_mapping

    def dropped(net, ppci):
        return tuple(0*powers for powers in mapping(net, ppci))

    net = network((real_grid(), 1), (line(), 1, 2), (element(name), gnode))
    run(net)
    monkeypatch.setattr(pandapower_3ph, '_load_mapping', dropped)
    with pytest.raises(PowerLeftOut, match=message):
        run(net)


@pytest.mark.parametrize('name', ELEMENTS)
@pytest.mark.parametrize('values', GRIDS)
def test_an_element_at_the_grid_alone_gives_no_false_alarm(values, name):
    # Nothing else has a load, so pandapower ends after its first pass
    net = network((real_grid(**values), 1), (line(), 1, 2), (element(name), 1))
    _cls, _values, _kind, powers = ELEMENTS[name]
    assert abs(grid_power(run(net), net).sum() - sum(powers)) < 0.02


def test_a_capacitor_at_the_grid_beside_a_load_between_the_phases():
    # Without a zero sequence current it is right
    net = network((real_grid(x0x_max=3), 1), (line(), 1, 2), (element('single phase load between two phases'), 2),
                  (element('capacitor'), 1))
    result = run(net)
    values = result.elements[key(net, 'W1')].values
    into_line = np.array([complex(values['p_%s_from_mw' % c], values['q_%s_from_mvar' % c]) for c in 'abc'])*1e3
    assert abs(grid_power(result, net) - into_line - [-4j]*3).max() < 0.05
    assert abs((grid_power(result, net) - into_line).sum() + 12j) < 1e-3


# Shunts and capacitors are connected between the phases (C143)

def opendss_with_a_capacitor(node, kvar, grid_values, power=4 + 3j):
    """``(voltages at nodes 1 and 2, phase currents of the line)`` with the ``power`` (kVA) on phase B behind the line and
    a capacitor between the phases"""
    z_1, z_0 = grid_impedances(grid_values)
    z = (Z_PHASE + Z_NEUTRAL, Z_NEUTRAL)
    rows = tuple('(%s)' % ' | '.join(' '.join(str(getattr(z[a != b], part)) for b in range(3)) for a in range(3))
                 for part in ('real', 'imag'))
    for text in ('Clear', 'Set DefaultBaseFrequency=50',
                 'New Circuit.c bus1=b1 phases=3 basekv=0.415 pu=1 Z1=[1e-8, 1e-7] Z2=[%r, %r] Z0=[%r, %r] basefreq=50' % (
                     z_1.real, z_1.imag, z_0.real, z_0.imag),
                 'New Line.w bus1=b1 bus2=b2 phases=3 rmatrix=%s xmatrix=%s cmatrix=(0 | 0 0 | 0 0 0) length=1 basefreq=50' % rows,
                 'New Load.x bus1=b2.2 phases=1 kv=%r kw=%r kvar=%r model=1 vminpu=0.01 vmaxpu=10' % (E_V/1e3, power.real, power.imag),
                 'New Capacitor.k bus1=b%d phases=3 conn=delta kv=0.415 kvar=%r basefreq=50' % (node, kvar),
                 'Set voltagebases=[0.415]', 'CalcVoltageBases', 'Set tolerance=1e-10', 'Set maxiterations=500', 'Solve'):
        DSS.Text.Command = text
        assert not DSS.Error.Description, (text, DSS.Error.Description)
    assert DSS.ActiveCircuit.Solution.Converged

    def phases(values):
        return [abs(complex(*values[2*k:2*k + 2])) for k in range(3)]

    voltages = []
    for bus in ('b1', 'b2'):
        DSS.ActiveCircuit.SetActiveBus(bus)
        voltages.append(phases(DSS.ActiveCircuit.ActiveBus.Voltages))
    DSS.ActiveCircuit.SetActiveElement('Line.w')
    return voltages, phases(DSS.ActiveCircuit.ActiveCktElement.Currents)


@pytest.mark.parametrize('in_turns', [False, True])
@pytest.mark.parametrize('kvar', [20, 50])
@pytest.mark.parametrize('node', [1, 2])
@pytest.mark.parametrize('grid_values', [{}, {'x0x_max': 3}, {'s_sc_max_mva': 1e6}, {'s_sc_max_mva': 2}])
def test_a_capacitor_beside_an_unbalanced_load_against_opendss(monkeypatch, grid_values, node, kvar, in_turns):
    """At the end of the line, and at the node of the grid, where the run stopped before (C142)"""
    if in_turns:
        monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
    net = network((real_grid(**grid_values), 1), (line(), 1, 2), (element('single phase load'), 2),
                  (make(shunt.ShuntCapacitor, ref='X2', p_kw=0, q_kvar=-kvar), node))
    result = run(net)
    voltages, currents = opendss_with_a_capacitor(node, kvar, grid_values)
    for gnode, expected in zip((1, 2), voltages):
        assert [result.nodes[gnode]['vm_%s_pu' % c]*E_V for c in 'abc'] == pytest.approx(expected, abs=1e-3), gnode
    values = result.elements[key(net, 'W1')].values
    assert [values['i_%s_ka' % c]*1e3 for c in 'abc'] == pytest.approx(currents, abs=1e-3)


def capacitor(kvar, **values):
    return make(shunt.ShuntCapacitor, **{'ref': 'X2', 'p_kw': 0, 'q_kvar': -kvar, **values})


def reactive_load(kvar):
    """A load on phase B with a reactive power only"""
    return make(load.AsymmetricLoad, ref='X1', type='wye', q_b_kvar=kvar, **{'p_%s_kw' % c: 0 for c in 'abc'})


def test_a_capacitor_that_cancels_an_unbalanced_load():
    """The powers of the node add up to 0 at the rated voltage, but not in each phase. pandapower ends its passes
    too early with such powers (C140)"""
    net = network((real_grid(), 1), (line(), 1, 2), (reactive_load(5), 2), (capacitor(5), 2))
    result = run(net)
    voltages, _currents = opendss_with_a_capacitor(2, 5, {}, 1e-9 + 5j)
    for gnode, expected in zip((1, 2), voltages):
        assert [result.nodes[gnode]['vm_%s_pu' % c]*E_V for c in 'abc'] == pytest.approx(expected, abs=1e-3), gnode


@pytest.mark.parametrize('node', [1, 2])
def test_a_capacitor_out_of_service_changes_nothing(node):
    """pandapower puts it in the place of the grid at the same node (C142)"""
    def voltages(*parts):
        nodes = run(network((real_grid(), 1), (line(), 1, 2), (element('single phase load'), 2), *parts)).nodes
        return [nodes[gnode]['vm_%s_pu' % c] for gnode in (1, 2) for c in 'abc']
    assert voltages((capacitor(20, in_service=False), node)) == pytest.approx(voltages(), abs=1e-12)


@pytest.mark.parametrize('three_phase', [False, True])
def test_a_capacitor_is_a_shunt_again_after_the_run(three_phase):
    net = network((real_grid(), 1), (line(), 1, 2), (element('single phase load'), 2), (capacitor(20), 2),
                  (capacitor(10, ref='X3', in_service=False), 1))
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    before = {table: power.net[table].copy() for table in ('shunt', 'asymmetric_load')}
    LoadFlowStudy(power, ReturnPathModel(net, 50, 100), three_phase, False).run()
    for table, frame in before.items():
        assert power.net[table].equals(frame), table


def counted_runs(monkeypatch):
    """A list that gets one entry for each run of pandapower"""
    runs, original = [], loadflow.run_unbalanced
    monkeypatch.setattr(loadflow, 'run_unbalanced', lambda power: (runs.append(1), original(power))[1])
    return runs


def test_the_run_is_repeated_only_for_powers_that_follow_the_voltage(monkeypatch):
    runs = counted_runs(monkeypatch)
    run(network((real_grid(), 1), (line(), 1, 2), (element('single phase load'), 2)))
    assert len(runs) == 1
    runs.clear()
    run(network((real_grid(), 1), (line(), 1, 2), (element('single phase load'), 2), (capacitor(20), 2)))
    assert 1 < len(runs) <= 5


def daily_profile():
    """A load profile with another factor in each hour, from 0.1 to 1.25"""
    profile = constants.default_load_profile()
    for _name, (graph, *_more) in profile.values():
        graph['xval'], graph['yval'] = list(range(25)), [(1 + 7*hour % 24)/20 + 0.05 for hour in range(24)] + [0.1]
    return profile


@pytest.mark.parametrize('in_turns', [False, True])
def test_a_capacitor_in_a_time_series(monkeypatch, in_turns):
    """Each hour is the same as a load flow with the load of this hour. An hour starts with the power of the
    capacitor from the hour before"""
    if in_turns:
        monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)

    def make_network(factor=1):
        single = make(load.AsymmetricLoad, ref='X1', type='wye', p_a_kw=0, p_b_kw=4*factor, p_c_kw=0, q_b_kvar=3*factor)
        return network((real_grid(), 1), (line(), 1, 2), (single, 2), (capacitor(20), 2), (capacitor(10, ref='X3'), 1))

    net = make_network()
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    study = TimeSeriesStudy(power, ReturnPathModel(net, 50, 100), daily_profile(), True)
    factors, values = study.load_factors()[key(net, 'X1')], study.run().elements[key(net, 'W1')].values
    assert len(set(map(float, factors))) == 24
    for hour, factor in enumerate(factors):
        single = make_network(factor)
        expected = run(single).elements[key(single, 'W1')].values
        for c in 'abc':
            assert values['i_%s_ka' % c][hour]*1e3 == pytest.approx(expected['i_%s_ka' % c]*1e3, abs=1e-3), hour


def test_a_capacitor_too_large_for_the_grid():
    net = network((real_grid(s_sc_max_mva=2), 1), (line(), 1, 2), (element('single phase load'), 2), (capacitor(3000), 2))
    with pytest.raises(loadflow.NotConverged, match='The loads, shunts or capacitors may be too large'):
        run(net)
