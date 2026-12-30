# SPDX-License-Identifier: GPL-3.0-or-later
"""Where a calculation is not possible or not reliable, a message names the elements (C36, C37, C38, C99, C125).
No wrong value and no program error reaches the user."""

import os

import pytest

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.analysis import pipeline
from gelectrical.core import constants
from gelectrical.core.fields import new_project_settings
from gelectrical.elementmodel import busbar, generator, impedance, line, load, shunt, transformer, ward
from gelectrical.model.noresult import NoResult
from gelectrical.model.powerengine import loadflow
from gelectrical.model.powerengine.diagnostics import run_diagnostics
from gelectrical.model.studies import EarthFaultStudy, LoadFlowStudy, PowerNetworks, TimeSeriesStudy, choose_load_flow, fault_settings
from gelectrical.model.studies.diversity import busbars_passed_by
from gelectrical.model.zonesolver import ReturnPathModel
from gelectrical.persistence import gepro

from .test_circuit_phases import ROOT, key, load_1ph, make, network, source, wire

BALANCED = 'The load flow was run balanced instead of unbalanced, because an unbalanced load flow is not possible with '


def building(ref='X1', kva=10):
    return make(load.Load, ref=ref, sn_kva=kva, cos_phi=1)


def bar(ref, factor=1):
    return make(busbar.BusBar, ref=ref, DF=factor)


def small(*parts):
    """G1, 1, W1, 2, X1 with more ``parts``"""
    return network((source(), 1), (wire('W1', r=0.1), 1, 2), (building(), 2), *parts)


def load_flow(net, setting=False, diversity=False):
    """``(LoadFlowChoice, LoadFlowResult)``, as the program runs it"""
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    choice = choose_load_flow(power, setting, diversity=diversity)
    return choice, LoadFlowStudy(power, ReturnPathModel(net, 50, 100), choice.three_phase, diversity).run()


# Elements that pandapower has no unbalanced load flow for

ELEMENTS = {
    'impedance': (lambda **values: make(impedance.Impedance, ref='Z1', **values), 2, 3),
    'inductance': (lambda **values: make(impedance.Inductance, ref='Z1', **values), 2, 3),
    'ward': (lambda **values: make(ward.Ward, ref='Z1', ps_mw=0.01, **values), 2),
    'xward': (lambda **values: make(ward.XWard, ref='Z1', ps_mw=0.01, r_ohm=1, x_ohm=1, **values), 2),
}


@pytest.mark.parametrize('name', ELEMENTS)
@pytest.mark.parametrize('in_service', [True, False])
def test_the_balanced_load_flow_is_run_with_a_message(name, in_service):
    element, *nodes = ELEMENTS[name]
    fields = element().fields
    parts = (element(**({'in_service': in_service} if 'in_service' in fields else {})), *nodes)
    choice, result = load_flow(small(parts), setting=True)
    assert not choice.three_phase and choice.solves_circuits
    (message,) = choice.messages
    assert (message.text, message.kind) == (BALANCED + 'these elements: Z1.', 'warning')
    # The values are those of the balanced run
    assert result.nodes == load_flow(small(parts))[1].nodes


def test_a_transformer_that_has_no_unbalanced_load_flow_is_named():
    unit = make(transformer.Transformer, ref='T1', vector_group='Yyn', sn_mva=1, vn_hv_kv=0.415, vn_lv_kv=0.415, vn_lv_sys_kv=0.415)
    choice, _result = load_flow(small((unit, 2, 3), (building('X2'), 3)), setting=True)
    assert [message.text for message in choice.messages] == [BALANCED + 'the vector group of these transformers: T1.']


def test_only_the_part_with_a_generator_has_no_unbalanced_result():
    parts = ((make(generator.Generator, ref='G2', vn_kv=0.415, sn_mva=0.1, p_mw=0.01), 5), (building('X2'), 5))
    choice, result = load_flow(small(*parts), setting=True)
    (message,) = choice.with_result(small(*parts), result).messages
    assert message.text.startswith('An unbalanced load flow is not possible with a generator in service: G2. The part of the network')
    assert 2 in result.nodes and 5 not in result.nodes


# Line to earth fault

@pytest.mark.parametrize('name', ['impedance', 'inductance', 'xward', 'no vector group'])
def test_the_earth_fault_stops_with_the_names(name):
    if name == 'no vector group':
        part = (make(transformer.Transformer, ref='Z1', vector_group=None, vn_hv_kv=0.415, vn_lv_kv=0.415), 2, 3)
    else:
        part = (ELEMENTS[name][0](), *ELEMENTS[name][1:])
    net = small(part)
    study = EarthFaultStudy(PowerNetworks(net, 50).earth_fault, fault_settings(new_project_settings()['Simulation']), ReturnPathModel(net, 50, 100))
    with pytest.raises(NoResult) as caught:
        study.run()
    assert str(caught.value).startswith('The line to ground short circuit cannot be calculated with these elements in the drawing: Z1.')
    assert caught.value.ekeys == (key(net, 'Z1'),)
    assert str(caught.value).endswith('need a vector group.') == (name == 'no vector group')


def test_a_voltage_source_without_an_impedance_is_an_error_of_the_diagnostics():
    net = small((make(ward.XWard, ref='Z1', r_ohm=0, x_ohm=0), 2))
    messages, code = run_diagnostics(PowerNetworks(net, 50, 'load_flow').load_flow)
    assert code == constants.ERROR
    assert [message['message'] for message, _model in messages if message['type'] == 'error'] == [
        'The impedance of the voltage source is 0. Enter its resistance or reactance. \nElements: Z1']


# On-load tap changers

@pytest.mark.parametrize('setting, time_series, run', [(False, False, None), (True, False, 'an unbalanced load flow'),
                                                       (False, True, 'a time series'), (True, True, 'a time series')])
def test_tap_changers_that_are_not_simulated_are_named(setting, time_series, run):
    units = [make(transformer.Transformer, ref='T%d' % i, sn_mva=1, vn_hv_kv=0.415, vn_lv_kv=0.415, vn_lv_sys_kv=0.415, oltc=oltc,
                  vector_group='Dyn') for i, oltc in ((1, True), (2, False), (3, True))]
    net = small(*((unit, 2, 3 + i) for i, unit in enumerate(units)))
    choice = choose_load_flow(PowerNetworks(net, 50, 'load_flow').load_flow, setting, time_series=time_series)
    assert [message.text for message in choice.messages] == ([] if run is None else [
        'The on-load tap changers of these transformers are not simulated in %s: T1, T3. Their taps stay at the set position, '
        'so the voltages below them can be different in practice.' % run])


# Diversity in a ring

def ring(factor_1, factor_2, closed=True):
    """G1, W1, busbar B1; W2 to B2 and W3 to B3 with the load X3; W4 joins B2 and B3"""
    parts = [(source(), 1), (wire('W1', r=0.1), 1, 2), (bar('B1', factor_1), 2), (wire('W2', r=0.1), 2, 3), (bar('B2', factor_2), 3),
             (wire('W3', r=0.1), 2, 4), (bar('B3'), 4), (building('X2', 10), 3), (building('X3', 20), 4)]
    return network(*parts, *([(wire('W4', r=0.1), 3, 4)] if closed else []))


@pytest.mark.parametrize('three_phase', [False, True])
def test_the_factor_of_a_busbar_in_a_ring_is_not_used(three_phase):
    """The power from the grid, with the losses left out. By hand: B1 has all loads, whatever the ring, so 0.8 of 30 kVA. The
    factor of B2 would count the load X3, of which only a part flows there"""
    def from_grid(net):
        choice, result = load_flow(net, three_phase, diversity=True)
        values = result.elements[key(net, 'G1')].values
        power = sum(values['p_%s_mw' % phase] for phase in 'abc') if three_phase else values['p_mw']
        losses = sum(value for ekey, flow in result.elements.items() if flow.kind == 'line'
                     for name, value in flow.values.items() if name in ('pl_mw', 'pl_a_mw', 'pl_b_mw', 'pl_c_mw'))
        return choice, (power - losses)*1e3

    choice, power = from_grid(ring(0.8, 0.5))
    assert power == pytest.approx(0.8*30, abs=1e-3)
    (message,) = choice.messages
    assert message.text == ('The diversity factors of these busbars are not used: B2. Loads below them are also supplied on a way around '
                            'them, so the part of the load that each busbar carries is not known: X3. The currents are therefore those '
                            'without the reduction.')
    # With the ring open B2 has only its own load, and both factors count
    choice, power = from_grid(ring(0.8, 0.5, closed=False))
    assert choice.messages == ()
    assert power == pytest.approx(0.8*(0.5*10 + 20), abs=1e-3)


@pytest.mark.parametrize('position, passed_by', [(2, {'B1': {'X1'}}), (4, {})])
def test_a_busbar_of_one_of_two_sources(position, passed_by):
    """Two sources that feed the node 4 together: only a busbar at the common node has all of its load"""
    net = network((source(), 1), (wire('W1'), 1, 2), (wire('W2'), 2, 4), (source(ref='G2'), 3), (wire('W3'), 3, 4), (building(), 4),
                  (bar('B1', 0.5), position))
    refs = {ekey: element.fields['ref']['value'] for ekey, element in net.base_elements.items() if 'ref' in element.fields}
    assert {refs[ekey]: {refs[item] for item in loads} for ekey, loads in busbars_passed_by(net).items()} == passed_by


# No solution

NO_SOLUTION = 'The load flow found no solution. The loads may be too large for the lines and transformers, or a length or impedance may be wrong.'


@pytest.mark.parametrize('three_phase', [False, True])
@pytest.mark.parametrize('series', [False, True])
def test_a_load_that_is_too_large(three_phase, series):
    net = network((source(), 1), (wire('W1', r=2), 1, 2), (building(kva=5000), 2))
    power, return_path = PowerNetworks(net, 50, 'load_flow').load_flow, ReturnPathModel(net, 50, 100)
    study = (TimeSeriesStudy(power, return_path, constants.default_load_profile(), three_phase) if series
             else LoadFlowStudy(power, return_path, three_phase))
    with pytest.raises(loadflow.NotConverged) as caught:
        study.run()
    assert str(caught.value) == NO_SOLUTION


def test_a_shunt_at_a_grid_is_named():
    """pandapower finds no solution with a small capacitor at the node of a grid beside an unbalanced load"""
    net = network((source(s_sc_max_mva=15, s_sc_min_mva=8), 1), (make(shunt.ShuntCapacitor, ref='C1', q_kvar=-5), 1), (wire('W1'), 1, 2),
                  (load_1ph('X1', phase='A', sn_kva=1), 2))
    with pytest.raises(NoResult, match='directly at a grid: C1. Put a line'):
        load_flow(net, setting=True)


# Whole projects

EARTH_FAULT = 'The line to ground short circuit cannot be calculated with these elements in the drawing: '


@pytest.mark.parametrize('three_phase', [False, True])
@pytest.mark.parametrize('name', ['cov_impedance', 'cov_trafo3w', 'cov_xward'])
def test_a_project_stops_with_a_message(name, three_phase):
    project = ProjectModel()
    gepro.load_project(project, os.path.join(ROOT, 'tests', 'projects', name + '.gepro'))
    project.get_project_fields(page='Simulation')['power_flow_3ph']['value'] = three_phase
    with pytest.raises(pipeline.AnalysisError) as caught:
        pipeline.run_analysis(project, pipeline.AnalysisSettings())
    assert str(caught.value).startswith(EARTH_FAULT)
    diagnostics = caught.value.result.diagnostics
    ((message, selection),) = diagnostics['Analysis stopped']
    assert message == {'message': str(caught.value), 'type': 'error'} and selection[0][1]
    assert ('Load Flow' in diagnostics) == three_phase

    # Without the line to ground fault there are results
    result = pipeline.run_analysis(project, pipeline.AnalysisSettings(sc_gf=False))
    assert result.completed and not result.rules_check_ready
