# SPDX-License-Identifier: GPL-3.0-or-later
"""Load flow with transformers against OpenDSS: the diversity factor of a busbar on the primary side (backlog
C139), and capacitors on both sides (C143). In OpenDSS the part that the busbar takes off is a negative load behind
transformers with almost no impedance."""

import math

import numpy as np
import pytest
from dss import DSS

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.elementmodel import busbar, load, shunt, transformer
from gelectrical.model.powerengine import loadflow
from gelectrical.model.powerengine.loadflow import unbalanced_obstacles
from gelectrical.model.studies import LoadFlowStudy, PowerNetworks
from gelectrical.model.studies.diversity import DifferentTransformers, Diversity
from gelectrical.model.studies.followingpowers import FollowingPowers
from gelectrical.model.zonesolver import ReturnPathModel, ZoneSet

from .test_circuit_phases import breaker, key, make, network, source, wire

Z_FEEDER = 0.4 + 0.3j
SHIFTS = {330: 'lead', 30: 'lag'}      # shift in degree -> the lower voltage in the words of OpenDSS
RATED = {'sn_mva': 0.5, 'vk_percent': 4, 'vkr_percent': 1, 'vk0_percent': 4, 'vkr0_percent': 1, 'pfe_kw': 0, 'i0_percent': 0}


def unit(ref, vn_hv_kv=11, vn_lv_kv=0.415, **values):
    return make(transformer.Transformer, **{'ref': ref, 'vn_hv_kv': vn_hv_kv, 'vn_lv_kv': vn_lv_kv, 'vn_lv_sys_kv': vn_lv_kv,
                                            'vector_group': 'Dyn', 'shift_degree': 330, **RATED, **values})


def grid(**values):
    return source(**{'vn_kv': 11, **values})


def feeder_wire(**values):
    return wire('W1', r=Z_FEEDER.real, x=Z_FEEDER.imag, rn=0.5, xn=0.4, **values)


def phase_load(ref, connection, powers, **values):
    """A load with ``powers`` in kVA, of each phase or between A-B, B-C and C-A"""
    given = {'%s_%s_%s' % (name, c, unit_name): getattr(complex(power), part) for c, power in zip('abc', powers)
             for name, unit_name, part in (('p', 'kw', 'real'), ('q', 'kvar', 'imag'))}
    return make(load.AsymmetricLoad, ref=ref, type=connection, **given, **values)


def study(net, diversity=True):
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    assert not any(ekeys for _reason, ekeys in unbalanced_obstacles(power))
    return LoadFlowStudy(power, ReturnPathModel(net, 50, 100), True, diversity)


def currents(net, ref='W1', diversity=True):
    """Phase currents (A) of a line"""
    values = study(net, diversity).run().elements[key(net, ref)].values
    return np.array([values['i_%s_ka' % c] for c in 'abc'])*1e3


# The same in OpenDSS

def dss_loads(name, bus, u_ll_kv, connection, powers, factor=1):
    """A load as three single-phase ones"""
    for k, power in enumerate(powers):
        ends, kv = ('%d.%d' % (k + 1, (k + 1) % 3 + 1), u_ll_kv) if connection == 'delta' else (str(k + 1), u_ll_kv/math.sqrt(3))
        if power and factor:
            yield 'New Load.%s%d bus1=%s.%s phases=1 kv=%r kw=%r kvar=%r model=1 vminpu=0.01 vmaxpu=10' % (
                name, k, bus, ends, kv, factor*complex(power).real, factor*complex(power).imag)


def dss_unit(name, primary, secondary, kvs, shift=330, ideal=False):
    kva, r, x = (1e6, 1e-6, 1e-4) if ideal else (500, 1, math.sqrt(4**2 - 1))
    return ('New Transformer.%s phases=3 windings=2 buses=[%s %s] conns=[delta wye] kvs=[%r %r] kvas=[%r %r] xhl=%r %%rs=[%r %r] '
            '%%noloadloss=0 %%imag=0 ppm_antifloat=0 leadlag=%s' % (name, primary, secondary, *kvs, kva, kva, x, r/2, r/2, SHIFTS[shift]))


def dss_feeder_currents(*parts):
    """Phase currents (A) of the feeder 1-2 with the ``parts`` behind it"""
    own, mutual = Z_FEEDER + 0.5 + 0.4j, 0.5 + 0.4j
    rows = tuple('(%s)' % ' | '.join(' '.join(str(getattr(mutual if a != b else own, part)) for b in range(3))
                                     for a in range(3)) for part in ('real', 'imag'))
    for text in ('Clear', 'Set DefaultBaseFrequency=50',
                 'New Circuit.c bus1=b1 phases=3 basekv=11 pu=1 Z1=[1e-6, 1e-5] Z0=[1e-6, 1e-5] basefreq=50',
                 'New Line.w1 bus1=b1 bus2=b2 phases=3 rmatrix=%s xmatrix=%s cmatrix=(0 | 0 0 | 0 0 0) length=1 basefreq=50' % rows,
                 *parts, 'Set voltagebases=[11, 3.3, 0.415]', 'CalcVoltageBases', 'Set tolerance=1e-10', 'Set maxiterations=1000',
                 'Solve'):
        DSS.Text.Command = text
        assert not DSS.Error.Description, (text, DSS.Error.Description)
    assert DSS.ActiveCircuit.Solution.Converged
    DSS.ActiveCircuit.SetActiveElement('Line.w1')
    values = DSS.ActiveCircuit.ActiveCktElement.Currents
    return np.array([abs(complex(*values[2*k:2*k + 2])) for k in range(3)])


LOADS = {
    'phase A': ('wye', [50 + 30j, 0, 0]),
    'star': ('wye', [60 + 20j, 30, 10 + 15j]),
    'A-B': ('delta', [80 + 40j, 0, 0]),
    'delta': ('delta', [60 + 20j, 0, 30 + 30j]),
}


@pytest.mark.parametrize('shift', SHIFTS)
@pytest.mark.parametrize('factor', [0.6, 0])
@pytest.mark.parametrize('name', LOADS)
def test_busbar_above_a_transformer(name, factor, shift):
    connection, powers = LOADS[name]
    net = network((grid(), 1), (feeder_wire(), 1, 2), (make(busbar.BusBar, ref='B1', DF=factor), 2),
                  (unit('T1', shift_degree=shift), 2, 3), (phase_load('X1', connection, powers), 3))
    kvs = (11, 0.415)
    expected = dss_feeder_currents(
        dss_unit('t1', 'b2', 'b3', kvs, shift), *dss_loads('x', 'b3', 0.415, connection, powers),
        dss_unit('i1', 'b2', 'i3', kvs, shift, ideal=True), *dss_loads('y', 'i3', 0.415, connection, powers, factor - 1))
    assert currents(net) == pytest.approx(expected, abs=2e-3)


@pytest.mark.parametrize('shifts', [(330, 330), (330, 30)])
@pytest.mark.parametrize('name', LOADS)
def test_busbars_above_two_transformers_in_a_row(name, shifts):
    """Busbars at 11 kV and 3.3 kV, and a second load at 3.3 kV. The upper busbar takes off a part of what the lower one leaves"""
    connection, powers = LOADS[name]
    other = [20, 0, 10 + 10j]
    net = network((grid(), 1), (feeder_wire(), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.7), 2),
                  (unit('T1', vn_lv_kv=3.3, shift_degree=shifts[0]), 2, 3), (make(busbar.BusBar, ref='B2', DF=0.5), 3),
                  (unit('T2', vn_hv_kv=3.3, shift_degree=shifts[1]), 3, 4), (phase_load('X1', connection, powers), 4),
                  (phase_load('X2', 'delta', other), 3))
    upper, lower = (11, 3.3), (3.3, 0.415)
    expected = dss_feeder_currents(
        dss_unit('t1', 'b2', 'b3', upper, shifts[0]), dss_unit('t2', 'b3', 'b4', lower, shifts[1]),
        *dss_loads('x', 'b4', 0.415, connection, powers), *dss_loads('z', 'b3', 3.3, 'delta', other),
        # The lower busbar: half of both loads
        dss_unit('i2', 'b3', 'j4', lower, shifts[1], ideal=True), *dss_loads('y', 'j4', 0.415, connection, powers, -0.5),
        *dss_loads('v', 'b3', 3.3, 'delta', other, -0.5),
        # The upper one: 0.3 of the other half
        dss_unit('i1', 'b2', 'k3', upper, shifts[0], ideal=True), *dss_loads('u', 'k3', 3.3, 'delta', other, -0.15),
        dss_unit('i3', 'k3', 'k4', lower, shifts[1], ideal=True), *dss_loads('w', 'k4', 0.415, connection, powers, -0.15))
    assert currents(net) == pytest.approx(expected, abs=2e-3)


@pytest.mark.parametrize('shift', [0, 30, 150, 180, 210, 330])
@pytest.mark.parametrize('group', ['Dyn', 'Yzn', 'YNyn'])
@pytest.mark.parametrize('name', LOADS)
def test_a_factor_of_0_leaves_no_current(name, group, shift):
    # Only the losses and the voltage drop of the transformer are left
    connection, powers = LOADS[name]
    stiff = {'sn_mva': 100, 'vkr_percent': 0.1, 'vkr0_percent': 0.1}
    net = network((grid(), 1), (feeder_wire(), 1, 2), (make(busbar.BusBar, ref='B1', DF=0), 2),
                  (unit('T1', vector_group=group, shift_degree=shift, **stiff), 2, 3), (phase_load('X1', connection, powers), 3))
    assert max(currents(net, diversity=False)) > 1.5
    assert max(currents(net)) < 0.01


def test_a_step_up_transformer():
    """The busbar is on the side of 415 V, and the load at 11 kV"""
    net = network((source(), 1), (wire('W1', r=0.01, x=0.01, rn=0.01, xn=0.01), 1, 2), (make(busbar.BusBar, ref='B1', DF=0), 2),
                  (breaker('Q1'), 2, 4), (unit('T1', sn_mva=100, vkr_percent=0.1, vkr0_percent=0.1), 3, 4),
                  (phase_load('X1', 'delta', [80 + 40j, 0, 0]), 3))
    assert max(currents(net, diversity=False)) > 100
    assert max(currents(net)) < 0.5


def test_a_transformer_from_a_circuit_without_neutral_in_a_zone_solved_in_turns(monkeypatch):
    """Transformer 415/230 V in the network of a board. The part taken off flows between the phases and needs no neutral"""

    def results():
        net = network((source(), 1), (wire('W1', r=0.05, x=0.02, rn=0.05, xn=0.02), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.5), 2),
                      (unit('T1', vn_hv_kv=0.415, vn_lv_kv=0.4), 2, 3), (phase_load('X1', 'wye', [10 + 5j, 0, 0]), 3),
                      (phase_load('X2', 'wye', [0, 4, 0]), 2))
        return currents(net)
    alone = results()
    monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
    assert results() == pytest.approx(alone, abs=5e-3)


def test_parallel_transformers():
    def net(shift, factor=0.5):
        return network((grid(), 1), (feeder_wire(), 1, 2), (make(busbar.BusBar, ref='B1', DF=factor), 2), (unit('T1'), 2, 3),
                       (unit('T2', shift_degree=shift), 2, 4), (breaker('Q1'), 3, 4), (phase_load('X1', 'wye', [50, 0, 0]), 3))
    one = network((grid(), 1), (feeder_wire(), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.5), 2),
                  (unit('T1', sn_mva=1), 2, 3), (phase_load('X1', 'wye', [50, 0, 0]), 3))
    assert currents(net(330)) == pytest.approx(currents(one), abs=2e-3)
    with pytest.raises(DifferentTransformers, match='busbar B1 cannot be used'):
        study(net(30)).run()
    power = PowerNetworks(net(30, factor=1), 50, 'load_flow').load_flow
    Diversity(power, FollowingPowers(power))      # nothing is taken off, so no message


def test_a_single_phase_transformer_behind_a_dyn_transformer():
    """It takes its power between two phases, as a load there would"""
    def net(*parts):
        return network((grid(), 1), (feeder_wire(), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.5), 2), (unit('T1'), 2, 3), *parts)
    small = {'phase': 'B-C', 'sn_kva': 1e4, 'vn_hv_kv': 0.4, 'vn_lv_kv': 0.23, 'vk_percent': 1, 'p_load_w': 1, 'p_iron_w': 0,
             'i0_percent': 0}
    behind = net((make(transformer.SinglePhaseTransformer, ref='T2', **small), 3, 4),
                 (make(load.SinglePhaseLoad, ref='X1', phase='As circuit', sn_kva=50, cos_phi=1), 4))
    direct = net((phase_load('X1', 'delta', [0, 50, 0]), 3))
    assert currents(behind) == pytest.approx(currents(direct), abs=5e-3)


@pytest.mark.parametrize('three_phase', [False, True])
def test_a_load_with_another_supply_behind_a_single_phase_transformer(three_phase):
    """The transformer is not calculated and takes nothing from the busbar, so nothing is taken off there"""
    small = {'phase': 'A', 'sn_kva': 10, 'vn_hv_kv': 0.23, 'vn_lv_kv': 0.23}
    net = network((source(), 1), (wire('W1', r=0.05, x=0.02, rn=0.05, xn=0.02), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.5), 2),
                  (make(transformer.SinglePhaseTransformer, ref='T2', **small), 2, 3), (source(ref='G2', vn_kv=0.23), 3),
                  (make(load.SinglePhaseLoad, ref='X1', phase='A', sn_kva=5, cos_phi=1), 3))
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    values = LoadFlowStudy(power, ReturnPathModel(net, 50, 100), three_phase, True).run().elements[key(net, 'W1')].values
    assert abs(values['p_a_from_mw' if three_phase else 'p_from_mw']) < 1e-9


# Shunts and capacitors are connected between the phases (C143)

@pytest.mark.parametrize('name', LOADS)
@pytest.mark.parametrize('node, u_kv', [(2, 11), (3, 0.415)])
def test_a_shunt_on_each_side_of_a_transformer(name, node, u_kv):
    """With an active part, beside an unbalanced load. Above 1 kV as well"""
    connection, powers = LOADS[name]
    net = network((grid(), 1), (feeder_wire(), 1, 2), (unit('T1'), 2, 3), (phase_load('X1', connection, powers), 3),
                  (phase_load('X2', 'wye', [0, 15 + 10j, 0]), 2),
                  (make(shunt.Shunt, ref='Z1', p_kw=12, q_kvar=-60, vn_kv=u_kv), node))
    expected = dss_feeder_currents(
        dss_unit('t1', 'b2', 'b3', (11, 0.415)), *dss_loads('x', 'b3', 0.415, connection, powers),
        *dss_loads('z', 'b2', 11, 'wye', [0, 15 + 10j, 0]),
        'New Load.s bus1=b%d phases=3 conn=delta kv=%r kw=12 kvar=-60 model=2 vminpu=0.01 vmaxpu=10' % (node, u_kv))
    assert currents(net) == pytest.approx(expected, abs=2e-3)


def test_a_shunt_and_a_busbar_above_a_transformer_in_one_repeat(monkeypatch):
    """Both follow the voltage. The busbar takes off a part of the load, and none of the shunt"""
    runs, original = [], loadflow.run_unbalanced
    monkeypatch.setattr(loadflow, 'run_unbalanced', lambda power: (runs.append(1), original(power))[1])
    connection, powers = LOADS['star']
    net = network((grid(), 1), (feeder_wire(), 1, 2), (make(busbar.BusBar, ref='B1', DF=0.6), 2), (unit('T1'), 2, 3),
                  (phase_load('X1', connection, powers), 3), (make(shunt.Shunt, ref='Z1', p_kw=12, q_kvar=-60, vn_kv=0.415), 3))
    kvs = (11, 0.415)
    expected = dss_feeder_currents(
        dss_unit('t1', 'b2', 'b3', kvs), *dss_loads('x', 'b3', 0.415, connection, powers),
        dss_unit('i1', 'b2', 'i3', kvs, ideal=True), *dss_loads('y', 'i3', 0.415, connection, powers, -0.4),
        'New Load.s bus1=b3 phases=3 conn=delta kv=0.415 kw=12 kvar=-60 model=2 vminpu=0.01 vmaxpu=10')
    assert currents(net) == pytest.approx(expected, abs=2e-3)
    assert len(runs) <= 5
