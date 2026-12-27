# SPDX-License-Identifier: GPL-3.0-or-later
"""The project ``tests/projects/cov_neutral_currents.gepro`` (ADR 0086 D4): zones that pandapower and
the zone solver solve in turns. Checked by hand and against OpenDSS, which solves each
whole network at once."""

import cmath
import math
import os
from types import SimpleNamespace

import numpy as np
import pytest
from dss import DSS

from gelectrical import persistence, undo
from gelectrical.analysis import pipeline
from gelectrical.core.equipment import PE, PEN_NEUTRAL, PHASES, N
from gelectrical.model.powerengine.timeseries import HourlyPowers
from gelectrical.model.project import ProjectModel
from gelectrical.model.studies import LoadFlowStudy
from gelectrical.model.studies.unbalanced import UnbalancedLoadFlow
from gelectrical.model.studyresults import NOTE_OPEN_NEUTRAL
from gelectrical.model.zonesolver import ReturnPathModel, ZoneSet

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECT = os.path.join(ROOT, 'tests', 'projects', 'cov_neutral_currents.gepro')
ALL_LV_LINES = {'W%d' % k for k in (2, 3, 4, 6, 10, 12, 13, 21, 22, 24, 25, 26)}


def load(name=PROJECT):
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, name)
    return model


def names(model):
    return {element.fields['ref']['value']: ekey for ekey, element in model.networkmodel.base_elements.items()
            if 'ref' in element.fields}


def analysed(model):
    """The results and rules of ``model``, by reference"""
    result = pipeline.run_analysis(model)
    model.run_rulescheck()
    keys, network = names(model), model.networkmodel
    return SimpleNamespace(
        model=model, diagnostics=result.diagnostics,
        fields=lambda ref: network.base_elements[keys[ref]].res_fields,
        value=lambda ref, code: network.base_elements[keys[ref]].res_fields[code]['value'],
        node=lambda ref, terminal=0: model.results.node_results[network.gnode_element_mapping_inverted[keys[ref]][terminal]],
        checks=lambda ref: {found.rule.id: found.status for found in model.analysis.rule_results if found.ekey == keys[ref]},
        reasons=lambda ref: {found.rule.id: found.reason for found in model.analysis.rule_results if found.ekey == keys[ref]})


@pytest.fixture(scope='module')
def project():
    return analysed(load())


# The study alone, for values at full precision

def power_network(model):
    model.setup_base_model()
    model.build_power_model('load_flow')
    return model.power_networks.load_flow


def study(model, network):
    return UnbalancedLoadFlow(network, ReturnPathModel.of_project(model.networkmodel, model.get_project_fields(full=True)))


# By hand

def test_neutral_and_pe_share_the_return_current(project):
    # N and PE of W2 join at both ends: they carry what the phases of X3 and X4 do not
    # balance. The rest of 5 Ohm and more through the earth is small
    ia, ib = (project.value('W%d' % k, 'i_ka_max') for k in (3, 4))
    together = abs(ia + ib*cmath.exp(-2j*math.pi/3))
    i_n, i_pe = project.value('W2', 'i_n_ka_max'), project.value('W2', 'i_pe_ka_max')
    assert i_n + i_pe == pytest.approx(together, rel=5e-3)
    # The voltage along both is the same. The PE has half the copper of the neutral or
    # more, so it carries less
    line = project.model.networkmodel.base_elements[names(project.model)['W2']]
    area_n, area_pe = line.fields['conductor_cross_section']['value'], line.fields['cpe_cross_section']['value']
    assert i_pe/i_n == pytest.approx(area_pe/area_n, rel=0.03)


def test_a_circuit_behind_one_bond_has_its_current_in_the_neutral(project):
    for ref in ('W3', 'W4', 'W6', 'W12', 'W25'):
        assert project.value(ref, 'i_n_ka_max') == pytest.approx(project.value(ref, 'i_ka_max'), abs=1e-4)
        assert project.value(ref, 'i_pe_ka_max') == 0


def test_voltages_of_n_and_pe(project):
    # N and PE are joined at the boards; the PE is above earth by the voltage along W2
    assert project.node('B2')['u_n_pe_v_max']['value'] == 0
    assert project.node('B2')['u_pe_v_max']['value'] > 0.3
    # At the end of W3 the neutral has its voltage drop, R*I at the working temperature
    line = project.model.networkmodel.base_elements[names(project.model)['W3']]
    section = line.return_path_section(50, 100, 'load')
    drop = project.node('W3', 1)['u_n_pe_v_max']['value']
    assert drop == pytest.approx((section.z_nn.real - section.z_cn.real)*project.value('W3', 'i_n_ka_max')*1000, rel=0.03)


def test_lines_without_a_neutral_have_no_neutral_current(project):
    assert 'i_n_ka_max' not in project.fields('W5') and 'i_n_ka_max' in project.fields('W2')


def test_grid_supplies_loads_and_losses(project):
    supplied = sum(project.value('G2', 'p_%s_mw' % phase) for phase in 'abc')
    assert supplied == pytest.approx(0.010 + 0.002, rel=0.03)  # X12 and X13, and 1 kW of each transformer


# No result

def test_open_neutral_is_not_calculated(project):
    for ref in ('G6', 'T6', 'W31', 'W32', 'W35'):
        assert project.value(ref, 'load_flow_note') == NOTE_OPEN_NEUTRAL
        assert 'i_ka_max' not in project.fields(ref)
    assert 'delv_perc_max' not in project.node('B31')
    text = ' '.join(message[0]['message'] if isinstance(message[0], dict) else str(message[0])
                    for messages in project.diagnostics.values() for message in messages)
    assert 'X32, X33, X34' in text and 'B31' in text


def test_rules_of_unsolved_lines_are_not_checked(project):
    for ref in ('W32', 'W35'):
        assert project.checks(ref)['L-07'] == 'not_checked'
        assert project.reasons(ref)['L-07'].startswith('load flow result, as no neutral')
    for ref in ALL_LV_LINES:
        assert project.checks(ref)['L-07'] == 'passed'


# OpenDSS

class ProjectCircuit:
    """The networks of a load flow in OpenDSS: transformers from the tables of pandapower,
    lines, joins and earths from the zones. The grids and the transformers have no
    magnetising current, as each program has its own model of it. Nodes of a zone have the
    terminals 1 to 5 for L1, L2, L3, N and PE; those above 1 kV only 1 to 3."""

    def __init__(self, network, zones, loads):
        run = self.run
        for command in ('Clear', 'Set DefaultBaseFrequency=50'):
            run(command)
        net = network.net
        self.terminal = {c: k for k, c in enumerate((*PHASES, N, PE), 1)}
        self.count = 0
        for k, row in enumerate(net.ext_grid.itertuples()):
            run('New %s bus1=%s phases=3 basekv=%s pu=1 Z1=[1e-6, 1e-5] Z0=[1e-6, 1e-5] basefreq=50' % (
                'Circuit.c' if not k else 'Vsource.s%d' % k, self.bus(network.nodes[row.bus], *PHASES), net.bus.at[row.bus, 'vn_kv']))
        for k, row in enumerate(net.trafo.itertuples()):
            x = math.sqrt(row.vk_percent**2 - row.vkr_percent**2)
            run('New Transformer.t%d phases=3 windings=2 buses=(%s %s) conns=(delta wye) kvs=(%s %s) kvas=(%s %s) '
                '%%rs=(%s %s) xhl=%s leadlag=euro ppm_antifloat=0' % (
                    k, self.bus(network.nodes[row.hv_bus], *PHASES), self.bus(network.nodes[row.lv_bus], *PHASES, N),
                    row.vn_hv_kv, row.vn_lv_kv, row.sn_mva*1e3, row.sn_mva*1e3, row.vkr_percent/2, row.vkr_percent/2, x))
        covered = set()
        for group in zones.groups:
            self.zone(group.models[0])
            covered |= group.nodes
            # A neutral that no conductor joins to the rest has no voltage. This holds it
            for node in group.nodes - group.neutral_nodes:
                run('New Reactor.n%s bus1=%s bus2=%s.0 phases=1 r=1e5 x=0' % (node, self.bus(node, N), self.bus(node).rstrip('.')))
        # Closed switches above 1 kV
        for row in net.switch.itertuples():
            nodes = [network.nodes[row.bus], network.nodes[row.element]] if row.et == 'b' else []
            if row.closed and nodes and not covered & set(nodes):
                self.join(*nodes, PHASES)
        for k, load in enumerate(loads):
            run('New Load.l%d bus1=%s phases=1 kv=%s kw=%s kvar=%s model=1 vminpu=0.01 vmaxpu=10' % (
                k, self.bus(load.node, load.a, load.b), load.u_v/1e3, load.s_va.real/1e3, load.s_va.imag/1e3))
        # Without rated voltages OpenDSS compares each change with the voltage of the node
        # itself. That never settles on N and PE nodes with only rounding noise (nanovolts).
        # 1e-7 of the rated voltage is far below what the test compares (5 and 20 mV)
        levels = ', '.join(str(v) for v in sorted(set(net.bus.vn_kv)))
        for command in ('Set voltagebases=[%s]' % levels, 'CalcVoltageBases', 'Set tolerance=1e-7',
                        'Set maxiterations=300', 'Solve'):
            run(command)
        assert DSS.ActiveCircuit.Solution.Converged

    @staticmethod
    def run(command):
        DSS.Text.Command = command
        assert not DSS.Error.Description, (command, DSS.Error.Description)

    def bus(self, node, *conductors):
        return 'b%s.%s' % (node, '.'.join(str(self.terminal[c]) for c in conductors))

    def join(self, u, w, conductors, other=None):
        for c in conductors:
            self.count += 1
            self.run('New Reactor.j%d bus1=%s bus2=%s phases=1 r=1e-6 x=0' % (self.count, self.bus(u, c), self.bus(w, other or c)))

    def zone(self, model):
        numbers = lambda rows: '(' + ' | '.join(' '.join(repr(float(v)) for v in row) for row in rows) + ')'  # noqa: E731
        for u, w, section in model.sections:
            conductors = section.conductors
            if section.joined:
                self.join(u, w, section.joined)
            if conductors:
                self.count += 1
                z = section.matrix(conductors)
                self.run('New Line.w%d bus1=%s bus2=%s phases=%d rmatrix=%s xmatrix=%s cmatrix=%s length=1 basefreq=50' % (
                    self.count, self.bus(u, *conductors), self.bus(w, *conductors), len(conductors), numbers(z.real),
                    numbers(z.imag), numbers(0*z.real)))
            if section.neutral == PEN_NEUTRAL:
                self.join(u, u, (N,), PE)
                self.join(w, w, (N,), PE)
        for node in model.bonds:
            self.join(node, node, (N,), PE)
        for uid, r in model.earth.networks.items():
            bus = 'e%s' % uid.replace(':', '').replace('-', '')
            self.run('New Reactor.r%s bus1=%s.1 bus2=%s.0 phases=1 r=%r x=0' % (bus, bus, bus, r))
            for conductor, connected in ((PE, model.earth.body), (N, model.earth.neutral)):
                for node, other in connected:
                    if other == uid:
                        self.count += 1
                        self.run('New Reactor.j%d bus1=%s bus2=%s.1 phases=1 r=1e-6 x=0' % (self.count, self.bus(node, conductor), bus))

    def voltage(self, conductor, node):
        assert DSS.ActiveCircuit.SetActiveBus('b%s' % node) >= 0
        bus = DSS.ActiveCircuit.ActiveBus
        nodes = list(bus.Nodes)
        if self.terminal[conductor] not in nodes:
            return None
        k = nodes.index(self.terminal[conductor])
        return complex(*bus.Voltages[2*k:2*k + 2])


def test_whole_networks_against_opendss():
    model = load()
    network = power_network(model)
    net = network.net
    # Without what the two programs model in their own way: the impedance of the grid,
    # the magnetising current and the capacitance of the cables
    net.ext_grid['s_sc_max_mva'] = 1e9
    net.trafo[['pfe_kw', 'i0_percent']] = 0.0
    net.trafo['mag0_percent'] = 1e9
    net.line[['c_nf_per_km', 'c0_nf_per_km']] = 0.0
    run = study(model, network)
    with run:
        # The loads without a neutral have no solution in either program
        for table, row in (network.elements[names(model)[ref]] for ref in ('X32', 'X33', 'X34')):
            net[table].loc[row, ['p_a_mw', 'p_b_mw', 'p_c_mw']] = 0.0
        nodes, _elements = run.run()
        assert not run.failed and len(run.zones.solved) >= 3
        circuit = ProjectCircuit(network, run.zones, [item for item in run._loads() if item.s_va])
        moved = 0
        for group in run.zones.groups:
            for node in group.nodes:
                neutral, pe = (circuit.voltage(c, node) for c in (N, PE))
                base = network.node_voltages[node]*1e3/math.sqrt(3)
                if node in group.neutral_nodes:
                    for c, phase in zip(PHASES, 'abc'):
                        assert nodes[node]['vm_%s_pu' % phase]*base == pytest.approx(
                            abs(circuit.voltage(c, node) - neutral), abs=0.02), (node, c)
                    if 'u_n_pe_v' in nodes[node]:
                        assert nodes[node]['u_n_pe_v'] == pytest.approx(abs(neutral - pe), abs=0.005), node
                if 'u_pe_v' in nodes[node]:
                    assert nodes[node]['u_pe_v'] == pytest.approx(abs(pe), abs=0.005), node
                    moved += nodes[node]['u_pe_v'] > 0.1
        assert moved


# The two solvers in turns

def _without_second_bond(model):
    """Take the bond at B2 out. The model of pandapower then holds for the zone of B2, where
    the motor M5 has no neutral and the loads beside it are unbalanced."""
    for sheet in model.drawing_models:
        for element in sheet.elements:
            if element.fields.get('ref', {}).get('value') == 'B2':
                element.fields['n_pe_joined']['value'] = False


def _phases(values):
    return np.array([values['vm_%s_pu' % p]*np.exp(1j*np.radians(values['va_%s_degree' % p])) for p in 'abc'])


@pytest.mark.parametrize('name', ['sample_files/sample', 'tests/projects/cov_radial_lv', 'tests/projects/cov_earthing',
                                  'tests/projects/cov_static_generation', 'tests/circuit_phases/circuit_phases'])
def test_solving_in_turns_gives_the_result_of_pandapower(monkeypatch, name):
    # Where the model of pandapower holds, all LV zones solved in turns must give the same
    results = []
    for in_turns in (False, True):
        if in_turns:
            monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
        model = load(os.path.join(ROOT, *name.split('/')) + '.gepro')
        network = power_network(model)
        with study(model, network) as run:
            results.append(run.run())
            assert not run.failed and bool(run.zones.solved) == in_turns
    _assert_same(*results)


def test_solving_in_turns_gives_the_same_voltage_at_a_node_without_a_neutral(monkeypatch):
    # Beside the unbalanced loads at B2 the motor M5 has no neutral. Its voltage counts from
    # the N of B2, the last one before it, whichever program solves the zone
    results, drops = [], []
    for in_turns in (False, True):
        if in_turns:
            monkeypatch.setattr(ZoneSet, 'neutral_shares_current', lambda *_args: True)
        model = load()
        _without_second_bond(model)
        network = power_network(model)
        keys = names(model)
        with study(model, network) as run:
            results.append(run.run())
            motor, = network.network.element_nodes(keys['M5'])
            assert (motor in {node for group in run.zones.solved for node in group.solved_nodes}) == in_turns
        # Rule V-01 takes the voltage drop of the node of the motor
        found = analysed(model)
        assert found.checks('M5')['V-01'] == 'passed'
        drops.append(found.node('M5')['delv_perc_max']['value'])
    _assert_same(*results)
    assert drops[0] == pytest.approx(drops[1], abs=1e-4)


def _assert_same(result, other):
    (nodes, elements), (other_nodes, other_elements) = result, other
    for gnode, values in nodes.items():
        if math.isnan(values['vm_a_pu']):
            continue
        assert np.abs(_phases(values) - _phases(other_nodes[gnode])).max() < 1e-6
        for code in ('u_n_pe_v', 'u_pe_v'):
            assert (code in values) == (code in other_nodes[gnode])
            assert values.get(code, 0) == pytest.approx(other_nodes[gnode].get(code, 0), abs=2e-3)
    for ekey, (kind, values) in elements.items():
        if kind != 'line' or math.isnan(values['i_a_ka']):
            continue
        for code in ('i_a_ka', 'i_b_ka', 'i_c_ka', 'i_n_ka', 'i_pe_ka'):
            assert (code in values) == (code in other_elements[ekey][1])
            assert values.get(code, 0) == pytest.approx(other_elements[ekey][1].get(code, 0), abs=5e-6)


def test_each_hour_of_a_series_is_that_of_a_single_run():
    # The series starts from the hour before, and some loads have no power in the first hour
    model = load()
    network = power_network(model)
    ekeys = [ekey for ekey, (kind, _row) in network.elements.items() if kind == 'asymmetric_load']
    factors = {ekey: [0 if k == 0 else 0.3 + 0.1*(k % 7), 1.5, 0.2] for k, ekey in enumerate(ekeys)}
    factors.update({ekey: [1, 1, 1] for ekey, (kind, _row) in network.elements.items() if kind == 'load'})
    powers = HourlyPowers(network, factors)
    series = []
    with study(model, network) as run:
        for hour in range(3):
            powers.set(hour)
            series.append((*run.run(), set(run.failed)))
    for hour, (nodes, elements, failed) in enumerate(series):
        powers.set(hour)
        with study(model, network) as run:
            other_nodes, other_elements = run.run()
        assert failed == run.failed and set(nodes) == set(other_nodes)
        for gnode, values in nodes.items():
            for code, value in values.items():
                if code.startswith(('vm_', 'u_')):
                    assert value == pytest.approx(other_nodes[gnode][code], abs=2e-3), (hour, gnode, code)
        for ekey, (_kind, values) in elements.items():
            for code in ('i_n_ka', 'i_pe_ka'):
                if code in values:
                    assert values[code] == pytest.approx(other_elements[ekey][1][code], abs=5e-6)


def test_the_network_is_left_as_it_was():
    model = load()
    network = power_network(model)
    before = network.net.asymmetric_load.copy()
    with study(model, network) as run:
        run.run()
    after = network.net.asymmetric_load
    assert list(after.index) == list(before.index)
    assert list(after.in_service) == list(before.in_service)
    assert list(after.p_a_mw) == list(before.p_a_mw)


def test_diversity_at_a_board_without_a_neutral():
    # The busbar gives power back at a node that no neutral reaches. Only its own network has no result
    model = load()
    for sheet in model.drawing_models:
        for element in sheet.elements:
            if element.fields.get('ref', {}).get('value') in ('B2', 'B31'):
                element.fields['DF']['value'] = 0.7
    network = power_network(model)
    path = ReturnPathModel.of_project(model.networkmodel, model.get_project_fields(full=True))
    result = LoadFlowStudy(network, path, three_phase=True, diversity=True).run()
    keys = names(model)
    assert [item.reason for item in result.unsolved] == [NOTE_OPEN_NEUTRAL]
    assert keys['W31'] not in result.elements and keys['W2'] in result.elements
    assert {keys[ref] for ref in ('X32', 'X33', 'X34')} == set(result.unsolved[0].causes)
    # 70 % of the loads behind W2, at nearly the same voltage
    assert result.elements[keys['W2']].values['i_a_ka']*1000 == pytest.approx(0.7*33.06, rel=0.01)
