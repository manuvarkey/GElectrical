# SPDX-License-Identifier: GPL-3.0-or-later
"""Balanced load flow of networks that only generators supply (ADR 0094 stage 1), against
hand calculations: which source holds the voltage, the shares of the generators, the messages
about parts without a source, and the rules for the load of a generator."""

import cmath
import math
import os

import pytest

from gelectrical.analysis import pipeline
from gelectrical.core import constants
from gelectrical.elementmodel import busbar, generator, load, switch, transformer
from gelectrical.model import generatorload
from gelectrical.model.powerengine import loadflow
from gelectrical.model.powerengine.diagnostics import run_diagnostics
from gelectrical.model.project import ProjectModel
from gelectrical.model.ruleinfo import GeneratorNotAsRated
from gelectrical.model.studies import LoadFlowStudy, PowerNetworks, TimeSeriesStudy, choose_load_flow
from gelectrical.model.studies.choice import unsolved_messages
from gelectrical.model.studyresults import NOTE_GENERATOR, NOTE_NO_REFERENCE
from gelectrical.model.zonesolver import ReturnPathModel
from gelectrical.persistence import gepro

from .test_circuit_phases import ROOT, breaker, key, make, network, source, wire

U_KV = 0.415
Z_50M = 0.05*(0.0754 + 0.0719j)     # Ohm, 50 m of a cable of 400 mm² aluminium
SHARE_TOLERANCE = 1e-8              # MVA


def gen_set(ref, sn_mva=1, **values):
    # P is not used without a grid. A wrong value here shows that
    return make(generator.Generator, **{'ref': ref, 'sn_mva': sn_mva, 'p_mw': 0.123, 'vn_kv': U_KV, **values})


def inverter(ref, p_mw, **values):
    return make(generator.StaticGenerator, ref=ref, p_mw=p_mw, **values)


def building(ref, sn_kva=600, cos_phi=0.8, **values):
    return make(load.Load, ref=ref, sn_kva=sn_kva, cos_phi=cos_phi, **values)


def cable(ref, z=Z_50M):
    return wire(ref, r=z.real, x=z.imag, max_i_ka=2)


def run(net, three_phase=False, diversity=False):
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    return LoadFlowStudy(power, ReturnPathModel(net, 50, 100), three_phase, diversity).run()


def run_day(net, factors, three_phase=False):
    """A time series in which all loads and inverters have the demand ``factors`` of 24 hours"""
    profiles = constants.default_load_profile()
    for profile in profiles.values():
        profile[1][0].update(xval=list(range(25)), yval=[*factors, factors[0]])
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    return TimeSeriesStudy(power, ReturnPathModel(net, 50, 100), profiles, three_phase).run()


def power_of(net, result, ref):
    values = result.elements[key(net, ref)].values
    return complex(values['p_mw'], values['q_mvar'])


def near(power):
    # The load flow itself is solved to 1e-8 MVA too
    return pytest.approx(power, abs=2*SHARE_TOLERANCE)


def two_sets_apart(s_load, part, z=Z_50M, u_1=U_KV):
    """By hand: set 1 holds ``u_1`` (kV) at node 1, a cable ``z`` goes to node 2 with the load (MVA) and
    with set 2, which gives ``part`` of the whole power. ``(whole power, voltage at node 2)``"""
    u_2, total = u_1, s_load
    for _ in range(200):
        through = s_load - part*total                 # what the cable delivers at node 2
        current = (through/u_2).conjugate()           # times sqrt(3), in kA
        u_2 = u_1 - z*current
        total = s_load + z*abs(current)**2
    return total, u_2


# The reference and the shares

def test_one_set_supplies_the_load_and_the_losses():
    net = network((gen_set('G1', vm_pu=1.02), 1), (cable('W1'), 1, 2), (building('X1'), 2))
    result = run(net)
    u_2 = 1.02*U_KV
    for _ in range(100):
        u_2 = 1.02*U_KV - Z_50M*((0.48 + 0.36j)/u_2).conjugate()
    assert result.nodes[1]['vm_pu'] == pytest.approx(1.02)
    assert result.nodes[2]['vm_pu'] == pytest.approx(abs(u_2)/U_KV, abs=1e-8)
    assert result.nodes[2]['va_degree'] == pytest.approx(math.degrees(cmath.phase(u_2)), abs=1e-6)
    assert power_of(net, result, 'G1') == near(0.48 + 0.36j + Z_50M*(0.6/abs(u_2))**2)


def test_sets_on_one_busbar_share_by_rating():
    net = network((gen_set('G1', 0.5, vm_pu=0.98), 1), (gen_set('G2', 1, vm_pu=1.01), 1), (building('X1', 900), 1))
    result = run(net)
    assert power_of(net, result, 'G1') == near((0.72 + 0.54j)/3)
    assert power_of(net, result, 'G2') == near((0.72 + 0.54j)*2/3)
    # The voltage is that of the largest one, not of the first one
    assert result.nodes[1]['vm_pu'] == pytest.approx(1.01)


@pytest.mark.parametrize('ratings, z', [((1, 0.5), Z_50M), ((0.5, 0.5), Z_50M), ((1, 0.5), 10*Z_50M)])
def test_sets_at_a_distance_share_the_losses_too(ratings, z):
    """With 500 m of cable, one set could not supply the load alone, and both together can"""
    net = network((gen_set('G1', ratings[0]), 1), (cable('W1', z), 1, 2), (gen_set('G2', ratings[1]), 2), (building('X1', 900), 2))
    result = run(net)
    total, u_2 = two_sets_apart(0.72 + 0.54j, ratings[1]/sum(ratings), z)
    assert result.nodes[2]['vm_pu'] == pytest.approx(abs(u_2)/U_KV, abs=1e-8)
    powers = [power_of(net, result, 'G1'), power_of(net, result, 'G2')]
    assert sum(powers) == near(total)
    for power, sn_mva in zip(powers, ratings):
        share = sum(powers)*sn_mva/sum(ratings)
        assert abs(power.real - share.real) <= SHARE_TOLERANCE and abs(power.imag - share.imag) <= SHARE_TOLERANCE
    assert result.nodes[1]['va_degree'] == pytest.approx(0)     # the first one of two equal sets


def test_the_shares_need_few_runs(monkeypatch):
    runs, run_balanced = [], loadflow.run_balanced
    monkeypatch.setattr(loadflow, 'run_balanced', lambda power: (runs.append(1), run_balanced(power)))
    run(network((gen_set('G1'), 1), (cable('W1'), 1, 2), (gen_set('G2', 0.5), 2), (building('X1', 900), 2)))
    assert len(runs) <= 4
    # One set has nothing to share
    runs.clear()
    run(network((gen_set('G1'), 1), (building('X1'), 1)))
    assert len(runs) == 1


def test_islands_and_a_part_with_a_grid_in_one_run():
    alone = network((source(), 1), (cable('W1'), 1, 2), (gen_set('G4', p_mw=0.1), 2), (building('X1'), 2))
    net = network((source(), 1), (cable('W1'), 1, 2), (gen_set('G4', p_mw=0.1), 2), (building('X1'), 2),
                  (gen_set('G2'), 3), (building('X2', 100), 3),
                  (gen_set('G5'), 4), (gen_set('G6', 0.5), 4), (building('X3', 300), 4))
    result, expected = run(net), run(alone)
    # With a grid the set gives its own P, as before
    assert result.nodes[2] == pytest.approx(expected.nodes[2])
    assert power_of(net, result, 'G4') == near(power_of(alone, expected, 'G4'))
    assert power_of(net, result, 'G4').real == pytest.approx(0.1)
    assert power_of(net, result, 'G2') == near(0.08 + 0.06j)
    assert power_of(net, result, 'G5') == near(0.16 + 0.12j)
    assert power_of(net, result, 'G6') == near(0.08 + 0.06j)
    assert result.unsolved == ()


def test_a_set_out_of_service_takes_no_share():
    net = network((gen_set('G1', 2, in_service=False), 1), (gen_set('G2', 0.5), 1), (gen_set('G3', 0.5), 1), (building('X1'), 1))
    result = run(net)
    assert power_of(net, result, 'G2') == near(0.24 + 0.18j)
    assert power_of(net, result, 'G3') == near(0.24 + 0.18j)
    assert result.nodes[1]['vm_pu'] == pytest.approx(1)


@pytest.mark.parametrize('position', [1, 2])
def test_changeover_switch_between_grid_and_set(position):
    net = network((source(), 1), (gen_set('G2', vm_pu=1.02), 2), (make(switch.ChangeOver, ref='K1', position=position), 3, 1, 2),
                  (building('X1'), 3))
    result = run(net)
    assert result.nodes[3]['vm_pu'] == pytest.approx({1: 1, 2: 1.02}[position], abs=1e-6)
    # Not connected to the load, the set is a part of its own, without load
    assert power_of(net, result, 'G2') == near({1: 0, 2: 0.48 + 0.36j}[position])


# Inverters

def test_an_inverter_beside_a_set_gives_its_own_power():
    net = network((gen_set('G1'), 1), (gen_set('G2', 0.5), 1), (inverter('S1', 0.18), 1), (building('X1'), 1))
    result = run(net)
    assert power_of(net, result, 'S1') == near(0.18)
    assert power_of(net, result, 'G1') == near((0.30 + 0.36j)*2/3)


def test_more_solar_power_than_load_flows_back_into_the_sets():
    net = network((gen_set('G1'), 1), (gen_set('G2', 0.5), 1), (inverter('S1', 0.78), 1), (building('X1'), 1))
    result = run(net)
    assert power_of(net, result, 'G1') == near((-0.30 + 0.36j)*2/3)
    with pytest.raises(GeneratorNotAsRated, match='^0.2 MW flow back into it$'):
        generatorload.gives_power([complex(round(power.real, 4), round(power.imag, 4))
                                   for power in [power_of(net, result, 'G1')]])


@pytest.mark.parametrize('three_phase', [False, True])
def test_only_inverters_have_no_result(three_phase):
    net = network((source(), 1), (building('X1'), 1), (make(busbar.BusBar, ref='B2'), 2), (inverter('S2', 0.1), 2),
                  (building('X2'), 2))
    result = run(net, three_phase)
    (part,) = result.unsolved
    assert part.reason == NOTE_NO_REFERENCE and part.nodes == (2,)
    assert set(part.ekeys) == {key(net, 'S2'), key(net, 'X2')}
    assert set(result.nodes) == {1} and key(net, 'X2') not in result.elements
    (message,) = unsolved_messages(net, result.unsolved)
    assert message.text.startswith('No grid or generator holds the voltage where these inverters')
    assert 'S2' in message.text and message.kind == 'warning'


# Without a solution

def test_no_solution_is_said_in_plain_words():
    net = network((gen_set('G1'), 1), (cable('W1', z=20*Z_50M), 1, 2), (gen_set('G2', 0.5), 2), (building('X1', 9000), 2))
    with pytest.raises(loadflow.NotConverged, match='no solution. These generators share the load .*: G1, G2. The load may'):
        run(net)


# Unbalanced load flow, not possible before stage 5 of ADR 0094

def test_an_unbalanced_run_has_no_result_for_a_part_with_a_set():
    net = network((source(), 1), (building('X1'), 1), (gen_set('G2'), 2), (building('X2'), 2))
    result = run(net, three_phase=True)
    (part,) = result.unsolved
    assert part.reason == NOTE_GENERATOR and part.causes == (key(net, 'G2'),)
    assert set(result.nodes) == {1} and key(net, 'X1') in result.elements and key(net, 'X2') not in result.elements
    (message,) = unsolved_messages(net, result.unsolved)
    assert message.text.startswith('An unbalanced load flow is not possible with a generator in service: ')
    # A set out of service does not matter
    net = network((source(), 1), (building('X1'), 1), (gen_set('G2', in_service=False), 1))
    assert run(net, three_phase=True).unsolved == ()


# Diversity, time series and tap changers

def test_diversity_reduces_what_the_sets_share():
    net = network((gen_set('G1'), 1), (gen_set('G2', 0.5), 1), (make(busbar.BusBar, ref='B1', DF=0.5), 1),
                  (breaker('Q1'), 1, 2), (building('X1'), 2))
    result = run(net, diversity=True)
    # The sets are on the busbar itself: what goes out of it is reduced
    assert power_of(net, result, 'G1') + power_of(net, result, 'G2') == near((0.48 + 0.36j)*0.5)
    assert power_of(net, result, 'G2') == near((0.48 + 0.36j)*0.5/3)


FACTORS = [1, 0.5, 0] + [0.25]*21


@pytest.mark.parametrize('ratings', [(1,), (1, 0.5)])
def test_the_shares_of_each_hour(ratings):
    sets = [(gen_set('G%d' % (index + 1), sn_mva), index + 1) for index, sn_mva in enumerate(ratings)]
    net = network(*sets, (cable('W1'), 1, 2), (building('X1'), 2))
    result = run_day(net, FACTORS)
    for hour, factor in enumerate(FACTORS[:4]):
        total, u_2 = two_sets_apart((0.48 + 0.36j)*factor, sum(ratings[1:])/sum(ratings))
        assert result.nodes[2]['drop'][hour] == pytest.approx((1 - abs(u_2)/U_KV)*100, abs=1e-6)
        for index, sn_mva in enumerate(ratings):
            values = result.elements[key(net, 'G%d' % (index + 1))].values
            assert complex(values['p_mw'][hour], values['q_mvar'][hour]) == near(total*sn_mva/sum(ratings))


def test_a_day_with_an_inverter_alone():
    net = network((source(), 1), (building('X1'), 1), (inverter('S2', 0.1), 2), (building('X2'), 2))
    result = run_day(net, FACTORS)
    assert [part.reason for part in result.unsolved] == [NOTE_NO_REFERENCE]
    assert set(result.nodes) == {1} and key(net, 'S2') not in result.elements


@pytest.mark.parametrize('ratings', [(3,), (2, 1)])
@pytest.mark.parametrize('diversity', [False, True])
def test_an_on_load_tap_changer_behind_a_set(ratings, diversity):
    """Without the tap changer the 415 V busbar is at 0.94 pu. It brings it back to 1 pu within a step"""
    def unit(oltc):
        return make(transformer.Transformer, ref='T1', vn_hv_kv=11, vn_lv_kv=0.415, vn_lv_sys_kv=0.415, sn_mva=1, vk_percent=8,
                    vkr_percent=1, tap_step_percent=1.25, tap_min=-8, tap_max=8, oltc=oltc)
    voltages = []
    for oltc in (False, True):
        sets = [(gen_set('G%d' % index, sn_mva, vn_kv=11), 1) for index, sn_mva in enumerate(ratings)]
        net = network(*sets, (unit(oltc), 1, 2), (building('X1', 1000), 2))
        power = PowerNetworks(net, 50, 'load_flow').load_flow
        # The translation does not set this yet, so that no tap has an effect in pandapower, behind a grid or a set (backlog C146)
        power.net.trafo['tap_changer_type'] = 'Ratio'
        result = LoadFlowStudy(power, ReturnPathModel(net, 50, 100), False, diversity).run()
        voltages.append(result.nodes[2]['vm_pu'])
        powers = [power_of(net, result, 'G%d' % index) for index in range(len(ratings))]
        assert powers == [near(sum(powers)*sn_mva/sum(ratings)) for sn_mva in ratings]
    assert voltages[0] < 0.96 and abs(voltages[1] - 1) < 0.0125


# Messages of the diagnostics

def diagnostics(net):
    messages, code = run_diagnostics(PowerNetworks(net, 50, 'load_flow').load_flow)
    return [(text['type'], text['message'], model) for text, model in messages if 'No grid or generator' in text['message']], code


def test_a_message_for_each_part_without_a_source():
    parts = [(building('X1', 1), 2), (building('X2', 1), 3), (inverter('S3', 0.001), 3)]
    net = network(*parts)
    found, code = diagnostics(net)
    assert code == constants.ERROR and [kind for kind, _text, _model in found] == ['error', 'error']
    assert found[0][1].endswith('Elements: X1') and found[1][1].endswith('Elements: X2, S3')
    assert 'inverter' not in found[0][1] and 'An inverter (static generator) cannot hold the voltage alone' in found[1][1]
    assert found[1][2] == [['node', [3]], ['element', [key(net, 'X2'), key(net, 'S3')]]]
    # Beside a grid the calculation goes on, and the message is there all the same
    found, code = diagnostics(network((source(), 1), *parts))
    assert code == constants.WARNING and [kind for kind, _text, _model in found] == ['warning', 'warning']


def test_no_message_where_a_set_supplies():
    net = network((gen_set('G1'), 1), (building('X1', 1), 1))
    assert diagnostics(net) == ([], constants.WARNING)


# Rules for the load of a set

def test_a_set_at_its_rating_is_not_overloaded():
    assert generatorload.within_rating([0.8 + 0.6j], 1, 0.8)
    assert generatorload.within_rating([complex(round(0.075*0.85, 4), 0)], 0.075, 0.85)     # 63.75 kW, in results 63.7 or 63.8 kW


@pytest.mark.parametrize('powers, text', [
    ([0.8 + 0.61j], 'it gives 1.006 MVA, but its rated power Sn is 1 MVA'),
    ([0.9 + 0.1j], 'it gives 0.9 MW, but Sn x PF is 0.8 MW'),
    ([0.1, 0.9, 1.1], 'at 2 h it gives 1.1 MVA, but its rated power Sn is 1 MVA; at 2 h it gives 1.1 MW, but Sn x PF is 0.8 MW')])
def test_an_overloaded_set(powers, text):
    with pytest.raises(GeneratorNotAsRated) as error:
        generatorload.within_rating([complex(power) for power in powers], 1, 0.8)
    assert str(error.value) == text


@pytest.mark.parametrize('powers, text', [
    ([-0.1 + 0.1j], '0.1 MW flow back into it'),
    ([0.1 - 0.1j], 'it takes 0.1 MVAr of reactive power (leading power factor)'),
    ([0.1 + 0.1j, -0.1 + 0.1j], 'at 1 h 0.1 MW flow back into it')])
def test_power_into_a_set(powers, text):
    with pytest.raises(GeneratorNotAsRated) as error:
        generatorload.gives_power(powers)
    assert str(error.value) == text
    assert generatorload.gives_power([0j])


def generator_rules(name, method='Power flow', three_phase=False, **values):
    """``{(rule, ref): (status, reason)}`` of the rules for generators in a project, with other field ``values``"""
    model = ProjectModel()
    gepro.load_project(model, os.path.join(ROOT, 'tests', 'projects', name + '.gepro'))
    model.fields['Simulation']['power_flow_3ph']['value'] = three_phase
    for drawing in model.drawing_models:
        for element in drawing.elements:
            if element.code == 'element_generator':
                for code, value in values.items():
                    element.fields[code]['value'] = value
    pipeline.run_analysis(model, pipeline.AnalysisSettings(pf_method=method))
    pipeline.run_rules_check(model)
    elements = model.networkmodel.base_elements
    return {(result.rule.id, elements[result.ekey].fields['ref']['value']): (result.status, result.reason)
            for result in model.analysis.rule_results if result.rule.id in ('V-09', 'V-10')}


@pytest.mark.parametrize('method', ['Power flow', 'Power flow with diversity', 'Time series'])
def test_rules_of_sets_in_projects(method):
    # In parallel, 2.5 kVA each
    results = generator_rules('cov_earth_faults', method, sn_mva=0.002)
    for ref in ('G21', 'G22'):
        assert results['V-09', ref][0] == 'failed' and '0.0025 MVA, but its rated power Sn is 0.002 MVA' in results['V-09', ref][1]
        assert results['V-10', ref] == ('passed', '')


def test_rules_of_a_set_beside_a_grid():
    assert generator_rules('cov_generation')['V-09', 'G2'] == ('passed', '')
    status, reason = generator_rules('cov_generation', sn_mva=0.05)['V-09', 'G2']
    assert status == 'failed' and reason.startswith('it gives 0.058 MVA, but its rated power Sn is 0.05 MVA')
    assert generator_rules('cov_generation', in_service=False) == {}


def test_the_rules_are_not_checked_in_an_unbalanced_run():
    results = generator_rules('cov_generation', three_phase=True)
    assert set(results) == {('V-09', 'G2'), ('V-10', 'G2')}
    for status, reason in results.values():
        assert status == 'not_checked' and 'an unbalanced load flow is not possible with a generator in service' in reason
