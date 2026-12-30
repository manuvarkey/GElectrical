# SPDX-License-Identifier: GPL-3.0-or-later
"""Taps and on-load tap changers of transformers in the load flow (ADR 0095, backlog C146), against hand
calculations and OpenDSS"""

import inspect
import math

import numpy as np
import pytest
from dss import DSS

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.core import constants
from gelectrical.core.fields import new_project_settings
from gelectrical.elementmodel import load, transformer
from gelectrical.elementmodel.registry import ELEMENT_MODELS
from gelectrical.model.powerengine import loadflow
from gelectrical.model.powerengine.network import CREATE
from gelectrical.model.powerengine.translation import translate
from gelectrical.model.studies import LoadFlowStudy, PowerNetworks, TimeSeriesStudy
from gelectrical.model.zonesolver import ReturnPathModel

from .test_circuit_phases import breaker, load_1ph, make, network, source, wire
from .test_transformers_opendss import grid, phase_load, unit

U_LV = 0.415                            # kV
Z_PU = complex(1, math.sqrt(4**2 - 1))/100     # of ``unit``: 0.5 MVA, 4 %, 1 % resistive
BOTH = pytest.mark.parametrize('three_phase', [False, True])


def run(net, three_phase=False, diversity=False):
    """``(result, tap positions after the run)``"""
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    result = LoadFlowStudy(power, ReturnPathModel(net, 50, 100), three_phase, diversity).run()
    return result, power.net.trafo.tap_pos.tolist()


def voltage(result, node, three_phase=False):
    return result.nodes[node]['vm_a_pu' if three_phase else 'vm_pu']


def building(sn_kva, cos_phi=0.8):
    return make(load.Load, ref='X1', sn_kva=sn_kva, cos_phi=cos_phi)


def by_hand(side, position, s_mva, step=2.5):
    """Voltage (pu) behind the transformer: the load draws a constant power through its impedance"""
    tap = 1 + position*step/100
    # A tap on HV changes the ratio only. One on LV also changes the impedance seen from LV
    e, u_rated = (U_LV/tap, U_LV) if side == 'hv' else (U_LV*tap, U_LV*tap)
    z = Z_PU*u_rated**2/0.5
    u = e
    for _ in range(100):
        u = e - z*(s_mva/u).conjugate()
    return abs(u)/U_LV


# A fixed tap

@BOTH
@pytest.mark.parametrize('s_mva', [0, 0.32 + 0.24j])
@pytest.mark.parametrize('side, position', [('hv', 4), ('hv', -2), ('lv', 4), ('lv', -2)])
def test_voltage_with_a_fixed_tap(side, position, s_mva, three_phase):
    net = network((grid(), 1), (unit('T1', tap_side=side, tap_pos=position), 1, 2), (building(abs(s_mva)*1e3), 2))
    result, taps = run(net, three_phase)
    assert taps == [position]
    assert voltage(result, 2, three_phase) == pytest.approx(by_hand(side, position, s_mva), abs=1e-6)
    if not s_mva:
        assert voltage(result, 2, three_phase) == pytest.approx(1/(1 + 0.025*position) if side == 'hv' else 1 + 0.025*position, abs=1e-6)


@BOTH
def test_a_tap_with_diversity_and_in_a_time_series(three_phase):
    """The voltage drop counts from the secondary of the transformer, so the drop in a cable tells the voltage there"""
    net = network((grid(), 1), (unit('T1', tap_pos=4), 1, 2), (wire('W1', r=0.01, x=0.001, rn=0.01, xn=0.001), 2, 3), (building(100, 1), 3))
    alone, _taps = run(net, three_phase)
    with_diversity, _taps = run(net, three_phase, diversity=True)
    assert voltage(alone, 2, three_phase) < 0.91
    assert voltage(with_diversity, 2, three_phase) == pytest.approx(voltage(alone, 2, three_phase), abs=1e-9)
    drop = 'drop_a' if three_phase else 'drop'
    assert day(net, three_phase).nodes[3][drop] == pytest.approx([alone.nodes[3][drop]]*24, abs=1e-6)


def day(net, three_phase=False):
    """A time series with the set loads in all hours"""
    profiles = constants.default_load_profile()
    for profile in profiles.values():
        profile[1][0].update(xval=list(range(25)), yval=[1]*25)
    return TimeSeriesStudy(PowerNetworks(net, 50, 'load_flow').load_flow, ReturnPathModel(net, 50, 100), profiles, three_phase).run()


# The same in OpenDSS

def dss_voltages(taps, connection, powers):
    """Voltages (pu) of the three phases behind the transformer of ``unit``"""
    x = math.sqrt(4**2 - 1)
    lines = ['Clear', 'Set DefaultBaseFrequency=50',
             'New Circuit.c bus1=b1 phases=3 basekv=11 pu=1 Z1=[1e-6, 1e-5] Z0=[1e-6, 1e-5] basefreq=50',
             'New Transformer.t1 phases=3 windings=2 buses=[b1 b2] conns=[delta wye] kvs=[11 0.415] kvas=[500 500] xhl=%r %%rs=[0.5 0.5] '
             '%%noloadloss=0 %%imag=0 ppm_antifloat=0 leadlag=lead maxtap=1.5 mintap=0.5 taps=[%r %r]' % (x, *taps)]
    for k, power in enumerate(powers):
        ends, kv = ('%d.%d' % (k + 1, (k + 1) % 3 + 1), U_LV) if connection == 'delta' else (str(k + 1), U_LV/math.sqrt(3))
        if power:
            lines.append('New Load.x%d bus1=b2.%s phases=1 kv=%r kw=%r kvar=%r model=1 vminpu=0.01 vmaxpu=10'
                         % (k, ends, kv, complex(power).real, complex(power).imag))
    for text in (*lines, 'Set voltagebases=[11, 0.415]', 'CalcVoltageBases', 'Set tolerance=1e-10', 'Set maxiterations=1000',
                 'Set controlmode=off', 'Solve'):
        DSS.Text.Command = text
        assert not DSS.Error.Description, (text, DSS.Error.Description)
    assert DSS.ActiveCircuit.Solution.Converged
    DSS.ActiveCircuit.SetActiveBus('b2')
    return np.array(DSS.ActiveCircuit.ActiveBus.puVmagAngle[0:6:2])


@pytest.mark.parametrize('connection, powers', [('wye', [100 + 60j]*3), ('wye', [120 + 60j, 30, 10 + 40j]), ('delta', [150 + 80j, 0, 40])])
@pytest.mark.parametrize('side, position', [('hv', 4), ('hv', -2), ('lv', 4), ('lv', -2)])
def test_a_tap_against_opendss(side, position, connection, powers):
    tap = 1 + 0.025*position
    net = network((grid(), 1), (unit('T1', tap_side=side, tap_pos=position), 1, 2), (phase_load('X1', connection, powers), 2))
    expected = dss_voltages((tap, 1) if side == 'hv' else (1, tap), connection, powers)
    values = run(net, True)[0].nodes[2]
    assert [values['vm_%s_pu' % c] for c in 'abc'] == pytest.approx(expected, abs=2e-5)
    if len(set(powers)) == 1:
        assert run(net)[0].nodes[2]['vm_pu'] == pytest.approx(expected.mean(), abs=2e-5)


# On-load tap changer

OLTC = {'oltc': True, 'tap_min': -8, 'tap_max': 8, 'tap_step_percent': 1.25, 'vk_percent': 8}
BAND = 0.0125*loadflow.TAP_BAND


@pytest.mark.parametrize('side, sign', [('hv', 1), ('lv', -1)])
@pytest.mark.parametrize('grid_pu, lv_sys_kv', [(1.05, U_LV), (0.95, U_LV), (1, 0.4)])
def test_a_tap_changer_holds_the_nominal_voltage(side, sign, grid_pu, lv_sys_kv):
    net = network((grid(vm_pu=grid_pu), 1), (unit('T1', tap_side=side, vn_lv_sys_kv=lv_sys_kv, **OLTC), 1, 2), (building(200), 2))
    result, (tap,) = run(net)
    assert abs(voltage(result, 2) - 1) < BAND
    assert -8 < tap*sign < 8 and (tap*sign > 0) == (grid_pu*U_LV/lv_sys_kv > 1)


@pytest.mark.parametrize('side, sign', [('hv', 1), ('lv', -1)])
@pytest.mark.parametrize('grid_pu, limit', [(0.8, -8), (1.2, 8)])
def test_a_tap_changer_stops_at_its_limits(side, sign, grid_pu, limit):
    net = network((grid(vm_pu=grid_pu), 1), (unit('T1', tap_side=side, **OLTC), 1, 2), (building(200), 2))
    result, taps = run(net)
    assert taps == [limit*sign] and abs(voltage(result, 2) - 1) > BAND


@pytest.mark.parametrize('second', [{}, {'tap_step_percent': 2.5}, {'tap_side': 'lv'}, {'sn_mva': 1, 'vk_percent': 4}, {'tap_pos': 2}])
def test_two_transformers_in_parallel(second):
    net = network((grid(vm_pu=0.95), 1), (unit('T1', **OLTC), 1, 2), (unit('T2', **{**OLTC, **second}), 1, 2), (building(600), 2))
    result, taps = run(net)
    assert abs(voltage(result, 2) - 1) < BAND
    if not second:
        assert taps[0] == taps[1] < 0


@pytest.mark.parametrize('count', [1, 2])
@pytest.mark.parametrize('to_grid', [(breaker('Q1'), 1, 2), (wire('W1', r=0.005, x=0.005), 1, 2)])
@pytest.mark.parametrize('grid_pu', [0.98, 1.04])
def test_with_the_grid_on_the_secondary_the_other_side_is_controlled(count, to_grid, grid_pu):
    units = [(unit('T%d' % k, **OLTC), 3, 2) for k in range(count)]
    result, taps = run(network((source(vm_pu=grid_pu), 1), to_grid, *units, (building(200), 3)))
    assert abs(voltage(result, 3) - 1) < BAND and all(abs(tap) < 8 for tap in taps)


@pytest.mark.parametrize('grid_pu', np.linspace(0.85, 1.15, 13))
@pytest.mark.parametrize('sn_kva', [1, 1000])
def test_a_tap_changer_does_not_go_to_and_fro(grid_pu, sn_kva):
    """A step at a low position changes the voltage by more than its percentage"""
    values = {'sn_mva': 1, 'vn_lv_kv': 0.433, 'vn_lv_sys_kv': 0.415, 'tap_step_percent': 2.5, 'tap_min': -6, 'tap_max': 2, 'oltc': True}
    result, (tap,) = run(network((grid(vm_pu=grid_pu), 1), (unit('T1', **values), 1, 2), (building(sn_kva), 2)))
    assert abs(voltage(result, 2) - 1) < 0.025*loadflow.TAP_BAND or tap in (-6, 2)


def test_a_tap_changer_without_steps_stays():
    assert run(network((grid(vm_pu=0.95), 1), (unit('T1', **{**OLTC, 'tap_step_percent': 0}), 1, 2), (building(200), 2)))[1] == [0]


@pytest.mark.parametrize('one_phase_unit', [False, True])
def test_unbalanced_and_over_a_day_a_tap_changer_stays_at_the_set_position(one_phase_unit):
    """Backlog C37, as the notes on the methods say. A single-phase transformer in the network makes no difference"""
    parts = [(make(transformer.SinglePhaseTransformer, ref='T2', phase='A', sn_kva=10, vn_hv_kv=0.24, vn_lv_kv=0.24), 3, 4),
             (load_1ph('X2'), 4)] if one_phase_unit else []

    def net(**values):
        return network((grid(vm_pu=0.95), 1), (unit('T1', **{**OLTC, **values}), 1, 2),
                       (wire('W1', r=0.01, x=0.001, rn=0.01, xn=0.001), 2, 3), (building(100, 1), 3), *parts)
    assert day(net()).nodes[3]['drop'] == pytest.approx(day(net(oltc=False)).nodes[3]['drop'], abs=1e-9)
    result, taps = run(net(tap_pos=2), three_phase=True)
    assert taps == [2]
    assert voltage(result, 2, True) == pytest.approx(voltage(run(net(tap_pos=2, oltc=False), True)[0], 2, True), abs=1e-9)


# Values that pandapower does not use

CHANGED = {'vn_hv_kv': 11.5, 'vn_lv_kv': 0.4, 'vk_percent': 5, 'vkr_percent': 1.5, 'pfe_kw': 2, 'i0_percent': 2, 'tap_pos': 1,
           'tap_step_percent': 5, 'tap_side': 'lv', 'vk0_percent': 5, 'vkr0_percent': 1.5}


@pytest.mark.parametrize('code', CHANGED)
def test_every_value_of_a_transformer_has_an_effect(code):
    """A pandapower that needs one more column, or has another name for one, ignores a value without a word, as it did with the taps"""
    def voltages(**values):
        rated = {'vn_lv_sys_kv': 0.415, 'tap_pos': 2, 'tap_step_percent': 2.5, 'pfe_kw': 1, 'i0_percent': 1, **values}
        net = network((grid(), 1), (wire('W1', r=1, x=1), 1, 3), (unit('T1', **rated), 3, 2), (phase_load('X1', 'wye', [100 + 60j, 0, 0]), 2))
        values = run(net, True)[0].nodes[2]
        return np.array([values['vm_%s_pu' % c] for c in 'abc'])
    assert np.abs(voltages() - voltages(**{code: CHANGED[code]})).max() > 1e-6


# Names that the functions of pandapower pass on, or that it reads from the table without naming them there
ALSO_KNOWN = {'load': {'name', 'in_service', 'scaling'}, 'ext_grid': {'r0x0_min', 'x0x_min'}}


def test_pandapower_knows_the_name_of_every_value():
    """Its functions also take a wrong or old name, and make a column of it that nothing reads"""
    unknown = set()
    for code in ELEMENT_MODELS:
        element = ELEMENT_MODELS[code](project_settings=new_project_settings())
        for mode in (constants.POWER_MODEL_POWERFLOW, constants.POWER_MODEL_LINEFAULT, constants.POWER_MODEL_GROUNDFAULT):
            for table, values in filter(None, (translate(data, mode) for data in element.equipment())):
                if table in CREATE:
                    known = {*inspect.signature(CREATE[table][0]).parameters, *ALSO_KNOWN.get(table, ())}
                    unknown |= {(table, name) for name in values if name not in known}
    assert not unknown
