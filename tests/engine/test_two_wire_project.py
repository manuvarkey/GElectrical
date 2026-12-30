# SPDX-License-Identifier: GPL-3.0-or-later
"""The project ``tests/two_wire`` (ADR 0086 stage 5), a medical IT system and a control circuit behind
single-phase transformers of 10 kVA, end to end against hand calculations."""

import math
import os
from types import SimpleNamespace

import numpy as np
import pytest

from gelectrical import persistence, undo
from gelectrical.analysis import pipeline
from gelectrical.model.coordination import base_curves_voltage, coordination_dataset, project_dataset
from gelectrical.model.coordinationstudy import _drawn_share, _protection_strips, _Voltage, study
from gelectrical.model.project import ProjectModel
from gelectrical.reports.coordinationgraph import build_plot

from .test_neutral_faults_project import z_grid, z_line, z_transformer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECT = os.path.join(ROOT, 'tests', 'projects', 'cov_two_wire.gepro')
C = {'max': 1.05, 'min': 0.95}
# 10 kVA, 230 V, Usc 3 %, load loss 210 W
R_UNIT = 210*(0.23/10)**2
Z_UNIT = complex(R_UNIT, math.sqrt((0.03*230**2/10e3)**2 - R_UNIT**2))


def analyse(change=None, **simulation):
    """The project after an analysis and a rules check. ``change``: ``(ref, field, value)``"""
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, PROJECT)
    if change:
        ref, code, value = change
        (element,) = [element for element in model.drawing_models[0].elements if element.fields.get('ref', {}).get('value') == ref]
        element.fields[code]['value'] = value
    for code, value in simulation.items():
        model.fields['Simulation'][code]['value'] = value
    pipeline.run_analysis(model)
    model.run_rulescheck()
    network = model.networkmodel
    keys = {element.fields['ref']['value']: ekey for ekey, element in network.base_elements.items() if 'ref' in element.fields}
    return SimpleNamespace(
        model=model, keys=keys, element=lambda ref: network.base_elements[keys[ref]],
        node=lambda ref, terminal=0: model.results.node_results[network.gnode_element_mapping_inverted[keys[ref]][terminal]],
        checks=lambda ref: {result.rule.id: (result.status, result.reason) for result in model.analysis.rule_results
                            if result.ekey == keys[ref]},
        result=lambda ref, code: network.base_elements[keys[ref]].res_fields[code]['value'])


@pytest.fixture(scope='module')
def project():
    return analyse()


def loop(project, case, *lines, between=False):
    """Loop (Ohm) of a phase and its neutral, or of two phases, from the grid through ``lines``"""
    z1, z0 = z_grid(project, 'G1', case), 0
    for part in [z_transformer(project, 'T1', case), *(z_line(project, ref, case, 'N') for ref in lines)]:
        z1, z0 = z1 + part[0], z0 + part[1]
    return 2*z1 if between else (2*z1 + z0)/3


def z_poles(project, ref, case, conductor):
    """Loop (Ohm) of a line behind a transformer: a pole and the N or the PE"""
    z1, z0 = z_line(project, ref, case, conductor)
    return (2*z1 + z0)/3


@pytest.mark.parametrize('case', C)
def test_fault_between_the_poles(project, case):
    medical = loop(project, case, 'W2') + Z_UNIT
    control = loop(project, case, 'W6', between=True)*(230/400)**2 + Z_UNIT
    for ref, terminal, z in (('B2', 0, medical), ('W4', 1, medical + z_poles(project, 'W4', case, 'N')),
                             ('Q7', 0, control), ('W7', 1, control + z_poles(project, 'W7', case, 'N'))):
        assert project.node(ref, terminal)['ikss_ka_ln_' + case]['value']*1e3 == pytest.approx(C[case]*230/abs(z), rel=1e-3), ref


def test_earth_faults(project):
    # TC: one pole earthed, a fault to the PE. TM: none is earthed, no current at the first fault
    for case in C:
        z = loop(project, case, 'W6', between=True)*(230/400)**2 + Z_UNIT + z_poles(project, 'W7', case, 'PE')
        assert project.node('W7', 1)['ikss_ka_1ph_' + case]['value']*1e3 == pytest.approx(C[case]*230/abs(z), rel=1e-3)
        assert project.node('B2')['ikss_ka_1ph_' + case]['value'] == 0
    assert 'ikss_ka_3ph_max' not in project.node('B2') and 'ipss_ka_3ph_max' not in project.node('B2')


def test_second_fault_of_the_it_system(project):
    """IEC 60364-4-41 411.6.4 with the other pole in place of the neutral: c*U/(2*Zs)"""
    z_s = loop(project, 'min', 'W2') + Z_UNIT
    assert project.node('B2')['ikss_ka_2nd_min']['value']*1e3 == pytest.approx(0.95*230/(2*abs(z_s)), rel=1e-3)
    z_s += z_poles(project, 'W4', 'min', 'PE')
    assert project.node('W4', 1)['ikss_ka_2nd_min']['value']*1e3 == pytest.approx(0.95*230/(2*abs(z_s)), rel=1e-3)
    # The breakers need 10 x In for the magnetic trip, so the check fails for a good reason
    assert project.checks('W4')['E-17'][0] == 'failed'


def test_first_fault_of_the_it_system(project):
    """The current of the pole that has no fault, through its capacitance of 0.01 uF"""
    i_d = 230*2*math.pi*50*0.01e-6
    assert project.result('B2', 'it_id_a') == pytest.approx(i_d, abs=1e-6)
    assert project.checks('B2')['E-11'][0] == 'passed'


def test_what_the_devices_see(project):
    # TM: 230/230 V on a phase. The device above sees the current itself, TC: x 230/400
    duties = project.model.analysis.fault_zones
    assert duties.ik_min(project.keys['Q3']) == pytest.approx(project.node('B2')['ikss_ka_ln_min']['value'], rel=1e-9)
    assert project.result('Q3', 'ik_max_ka') == project.node('Q3')['ikss_ka_ln_max']['value']
    # The curve of a device behind is moved by the same ratio in the coordination view
    vn_curves, vn = project.result('Q7', 'vn_curves_kv'), project.result('Q6', 'vn_kv')
    assert vn_curves/vn == pytest.approx(230/400)
    assert project.result('Q3', 'vn_curves_kv')/project.result('Q2', 'vn_kv') == pytest.approx(1)


def curve_scale(graphs, elements, ref):
    """How far the trip curve of a device is moved: drawn current / current at the device"""
    index = next(i for i, element in enumerate(elements) if element.fields['ref']['value'] == ref)
    item = next(item for item in graphs['line']['items'] if item['role'] == 'device' and item['element'] == index)
    # Alone and at its own voltage, a curve is not moved
    alone = coordination_dataset([elements[index]], 5, 50)['line']['items'][0]
    ratios = [drawn/own for drawn, own in zip(item['model']['xval'], alone['model']['xval'])]
    assert max(ratios) == pytest.approx(min(ratios))
    return ratios[0]


@pytest.mark.parametrize('base_kv', (0.415, 0.23))
@pytest.mark.parametrize('refs, ratio', ((('Q2', 'Q3', 'Q4', 'W4', 'TM'), 230/230), (('Q6', 'Q7', 'W7', 'TC'), 230/400)))
def test_checks_lie_where_the_curves_are(project, refs, ratio, base_kv):
    """In the coordination view a current behind the transformer is at one place of the axis: on the
    strips, on the curve of the device behind, and, x U2/U1, on that of the device above"""
    keys = [project.keys[ref] for ref in refs]
    elements = [project.element(ref) for ref in refs]
    graphs = project_dataset(project.model, elements, base_kv=base_kv)
    base = base_curves_voltage(elements, base_kv)
    settings = project.model.get_project_fields(full=True)
    found = study(project.model.analysis, keys, settings['Simulation'], settings['Rules Check'])
    behind, above = curve_scale(graphs, elements, refs[1]), curve_scale(graphs, elements, refs[0])
    strips = [strip for check in found['checks'] for strip in check['strips']]
    assert {(check['device'], check['element']) for check in found['checks'] if check['strips']} == set(zip(keys, keys[1:-1]))
    levels = [level for check in found['checks'] for level in check['levels']]
    ranges = {item['ekey']: item for item in found['ranges']}
    for item in [*strips, *levels, ranges[keys[1]]]:
        assert item['vn_kv'] == 0.23      # for the texts
        assert item['vn_curves_kv']/base == pytest.approx(behind)
    assert ranges[keys[0]]['vn_curves_kv']/base == pytest.approx(above)
    # The device above sees the current x U2/U1, and no part of it is counted twice
    assert ratio*above == pytest.approx(behind)
    assert {strip['share'] for strip in strips} == {1.0}
    # The figure of the report
    plot = build_plot(graphs, found['checks'], found['ranges'], dict(zip(keys, elements)), base_kv, base_curves_kv=base)
    first = next(strip for strip in strips if strip['intervals'])
    drawn = [part for part in plot.bars[0].parts if part[0] == pytest.approx(first['intervals'][0]['i_lo']*behind)]
    assert drawn and plot.bars[0].parts[-1][0] == pytest.approx(first['i_max_a']*behind)
    assert not any(curve.faint for panel in plot.panels for curve in panel.curves)


def drawn_time(item, current):
    """The time of a drawn curve at a current of the axis. Of the area of a trip curve it is the upper side"""
    x, y = np.log10(item['model']['xval']), np.log10(item['model']['yval'])
    at, times = math.log10(current), []
    for x_1, y_1, x_2, y_2 in zip(x, y, x[1:], y[1:]):
        if min(x_1, x_2) <= at <= max(x_1, x_2):
            times += [y_1, y_2] if x_1 == x_2 else [y_1 + (y_2 - y_1)*(at - x_1)/(x_2 - x_1)]
    return 10**max(times) if times else None


@pytest.mark.parametrize('base_kv', (0.415, 0.23))
@pytest.mark.parametrize('ref, device, verdict', (
    ('W2', 'Q2', 'failed'), ('W4', 'Q4', 'passed'), ('W6', 'Q6', 'not_checked'), ('W7', 'Q7', 'passed'),
    # The same with a device further up, also through the transformers
    ('W4', 'Q3', None), ('W4', 'Q2', None), ('W7', 'Q6', None)))
def test_line_strips_agree_with_the_rule_and_the_drawn_curves(project, ref, device, verdict, base_kv):
    context, ekey, device_key = project.model.analysis, project.keys[ref], project.keys[device]
    (strip,), _panels = _protection_strips(context, ekey, device_key)
    assert strip['fault'] == 'max' and strip['share'] == 1
    # Step 1: the times of the strip are those of the drawn curves at the drawn place
    elements = [project.element('Q2'), project.element('Q7'), project.element(device), project.element(ref)]
    items = project_dataset(project.model, elements, base_kv=base_kv)['line']['items']
    trip, damage = (next(item for item in items if item['role'] == role and item['element'] == index)
                    for role, index in (('device', 2), ('damage', 3)))
    at, compared = strip['vn_curves_kv']/base_curves_voltage(elements, base_kv), 0
    readout = strip['readout']
    for i, clear, withstand in zip(readout['current_a'], readout['clear_s'], readout['withstand_s']):
        drawn = [drawn_time(item, i*at*(1 + shift)) for item in (trip, damage) for shift in (-1e-6, 1e-6)]
        if None not in drawn:
            assert drawn[0]*(1 + 1e-4) >= clear >= drawn[1]*(1 - 1e-4)
            assert withstand == pytest.approx(drawn[2], rel=1e-4)
            compared += 1
    assert compared > 3
    # Step 2: the faults and the result of the rule, short circuit part
    ranges, missing = context.line_protection.ranges(ekey, device_key)
    assert missing == [] and strip['ik_min_a'] == min(faults.i_min for faults in ranges)
    assert strip['intervals'][-1]['i_hi'] == max(faults.i_hi for faults in ranges)
    worst = [found for found in (context.line_protection.slowest(ekey, faults) for faults in ranges) if found]
    too_slow = any(found.clearing_s > found.withstand_s*(1 + 1e-9) for found in worst)
    status = {part['status'] for part in strip['intervals']}
    assert ('not_protected' in status) == too_slow
    if verdict:
        found, reason = project.checks(ref)['L-04']
        assert found == verdict and not too_slow
        assert ('not_proven' in status) == ('let-through' in reason or reason.startswith('Overload') and ref == 'W2')


def test_part_of_the_current_beside_the_ratio_of_the_curves():
    mains, hv = _Voltage(0.4, 0.4), _Voltage(11, 11)
    # 415/230 V between two phases of 0.4 kV: I x 230/415 above, all of it in the curves
    behind = _Voltage(0.23, 0.4*230/415)
    part = behind.vn_curves_kv/0.23
    assert part < 1 and _drawn_share(part, behind, mains) == 1
    # Above a Dyn transformer as well: only what that one does is left (2/sqrt(3) between phases)
    assert _drawn_share(part*2/3**0.5, behind, hv) == pytest.approx(2/3**0.5)
    # Both devices behind the transformer, or none: nothing changes
    assert _drawn_share(1.0, behind, behind) == 1 and _drawn_share(1/3**0.5, mains, hv) == 1/3**0.5
    assert _drawn_share(0.5, _Voltage(None, None), hv) == 0.5


def test_base_voltage_of_the_curves():
    # The network itself comes first, whatever the order of the selection
    device, transformer = (SimpleNamespace(code=code) for code in ('element_circuitbreaker', 'element_transformer_1ph'))
    assert base_curves_voltage([device]*2, 0.23, [0.23, 0.23], [0.4, 0.23]) == 0.23
    assert base_curves_voltage([device]*3, 0.23, [0.415, 0.23, 0.23], [0.415, 0.41, 0.24]) == 0.41
    # A single-phase transformer has no curve, so it says nothing
    assert base_curves_voltage([transformer, device], 0.23, [0.23, 0.23], [0.23, 0.41]) == 0.41
    assert base_curves_voltage([], 0.415) == 0.415 and base_curves_voltage([device], None, [0], [0]) is None


def test_rules(project):
    passed = {'TM': ['T-01', 'E-02', 'E-12'], 'Q3': ['P-03'], 'W4': ['L-01', 'L-04'], 'W7': ['L-04']}
    for ref, codes in passed.items():
        assert {project.checks(ref)[code][0] for code in codes} == {'passed'}, ref
    # The voltage drop behind the transformer counts from its terminals: 2.8 % with 3.9 % of line loss
    assert project.checks('W7')['L-03'][0] == 'failed'
    # No damage and no inrush curve: said, and never passed
    for ref in ('TM', 'TC'):
        assert project.checks(ref)['T-02'] == ('not_checked', 'damage curve')
        assert project.checks(ref)['T-03'] == ('not_checked', 'inrush curve')


def test_unbalanced_and_time_series_runs():
    for simulation in (dict(power_flow_3ph=True), dict(pf_method='Time series'),
                       dict(pf_method='Power flow with diversity', power_flow_3ph=True)):
        project = analyse(**simulation)
        assert project.result('TM', 'loading_percent_max') == pytest.approx(58.7, abs=0.2) or simulation.get('pf_method') == 'Time series'
        assert 0 < project.result('TC', 'loading_percent_max') < 60
        assert project.node('W7', 1)['delv_perc_max']['value'] > 0


def test_no_rule_passes_on_a_value_that_is_not_calculated():
    # More load loss than Usc allows: the circuit behind has no load flow and no fault current
    project = analyse(change=('TM', 'p_load_w', 400))
    reason = 'load flow result, as the data of the single-phase transformer is not possible'
    for ref, codes in {'TM': ['T-01'], 'W4': ['L-02', 'L-03', 'L-07'], 'X4': ['V-01']}.items():
        for code in codes:
            status, text = project.checks(ref)[code]
            assert status == 'not_checked' and text.startswith(reason), (ref, code)
    for ref, codes in {'Q3': ['P-03'], 'W4': ['L-04', 'L-05', 'L-06', 'L-09']}.items():
        assert {project.checks(ref)[code][0] for code in codes} == {'not_checked'}, ref
    # The rest of the network has its results
    assert project.result('TC', 'loading_percent_max') == pytest.approx(51.1, abs=0.2)


def test_open_device_above_the_transformer():
    project = analyse(change=('Q2', 'closed', False))
    for ref, codes in {'TM': ['T-01'], 'W4': ['L-02', 'L-03'], 'X4': ['V-01']}.items():
        for code in codes:
            status, reason = project.checks(ref)[code]
            assert status == 'not_checked' and reason.startswith('load flow result, as there is no supply'), (ref, code)
    assert 'ikss_ka_ln_max' not in project.node('B2') or math.isnan(project.node('B2')['ikss_ka_ln_max']['value'])
    assert project.checks('Q3')['P-03'][0] == 'not_checked'


def test_network_graphs_have_the_circuits(project):
    from gelectrical.reports import networkgraphs
    text = networkgraphs.power_page(project.model)
    assert 'not in it, solved as a two-wire circuit' in text and '1 phase' in text and 'pole to pole' in text
    assert 'X4' in text and 'X7' in text
    assert 'TM' in networkgraphs.earth_page(project.model)


def test_report_schedules(project):
    from gelectrical.reports.document.loads import load_values
    values = load_values(project.element('X4'))
    assert values['sn_kva'] == pytest.approx(2) and not {'sa', 'sb', 'sc'} & set(values)


def test_line_protection_behind_the_transformers(project):
    """L-04 compares the curves at the faults that two wires can have, as calculated above"""
    from gelectrical.model.lineprotection import LINE_EARTH, LINE_NEUTRAL, SECOND_EARTH_FAULT
    protection = project.model.analysis.line_protection
    # IT: between the poles, and the second fault to earth. TC: between the poles and to earth
    for line, device, kinds in (('W4', 'Q4', {LINE_NEUTRAL: 'ln', SECOND_EARTH_FAULT: '2nd'}),
                                ('W7', 'Q7', {LINE_NEUTRAL: 'ln', LINE_EARTH: '1ph'})):
        ranges, missing = protection.ranges(project.keys[line], project.keys[device])
        assert missing == [] and {faults.kind for faults in ranges} == set(kinds)
        for faults in ranges:
            assert faults.i_lo == pytest.approx(project.node(line, 1)['ikss_ka_%s_min' % kinds[faults.kind]]['value']*1e3)
            assert faults.i_hi == pytest.approx(project.node(line)['ikss_ka_ln_max']['value']*1e3)
        assert project.checks(line)['L-04'] == ('passed', '')
