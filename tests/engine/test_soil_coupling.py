# SPDX-License-Identifier: GPL-3.0-or-later
"""Earth networks coupled through the soil in the return path model (ADR 0081):
against closed formulas, and the zones and voltages that depend on them."""

import os
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from gelectrical import analysis, persistence, undo
from gelectrical.core import constants
from gelectrical.design.earthing import layout as layouts
from gelectrical.model import earthnetworks, zonesolver
from gelectrical.model.earthnetworks import BODY, SoilCoupling
from gelectrical.model.hvfaultchecks import HvFaultStudy
from gelectrical.model.project import ProjectModel
from gelectrical.core.equipment import COUPLED, EARTH, Section
from gelectrical.model.zonesolver import ZoneModel
from gelectrical.model.zonesolver.solver import earth_current, soil_currents

from .test_returnpath_model import FEEDER_KV, F, RHO, feeder
from .zone_cases import zone_earth

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
R1, R2, RM = 10.0, 5.0, 2.0
LINE = Section(EARTH, complex(0.06, 0.04))


def _coupled(earth, uids, r):
    return replace(earth, couplings=(SoilCoupling(tuple(uids), tuple(map(tuple, r))),))


def _tt(rm=RM):
    """Source 0 with its neutral earth R2 alone, board 1 with its electrode R1, no protective conductor"""
    return _coupled(zone_earth([0, 1], {1: R1}, {0: R2}, {0}), ('E:1', 'S:0'), [[R1, rm], [rm, R2]])


# Closed formulas (table of ADR 0081 D1)

def test_fault_out_of_one_network_and_back_into_the_other():
    earth = _tt()
    solved = ZoneModel([0, 1], [(0, 1, LINE)], earth).solve()
    assert solved.dz[1] == pytest.approx(R1 + R2 - 2*RM)
    # The whole fault current goes through the soil, from one to the other
    voltages = solved.networks[1]
    assert abs(voltages['E:1']) == pytest.approx(R1 - RM) and abs(voltages['S:0']) == pytest.approx(R2 - RM)
    currents = soil_currents(voltages, earth)
    assert currents['E:1'] == pytest.approx(-1) and currents['S:0'] == pytest.approx(1)
    assert earth_current(1, currents, earth) == pytest.approx(-1)
    # RA of the board is its own resistance: the other network has no current of its own then
    assert ZoneModel([0, 1], [(0, 1, LINE)], earth).return_impedances()[1] == pytest.approx(R1)


def test_two_networks_bonded_together():
    earth = zone_earth([0, 1], {1: R1}, {0: R2})
    bond = Section(COUPLED, 0.3+0.5j, 1e-9, 0)
    model = ZoneModel([0, 1], [(0, 1, bond)], _coupled(earth, ('E:1', 'S:0'), [[R1, RM], [RM, R2]]))
    together = (R1*R2 - RM**2)/(R1 + R2 - 2*RM)
    assert model.return_impedances()[1] == pytest.approx(together, rel=1e-6)
    assert together > 1/(1/R1 + 1/R2)
    # The same without the conductor between them: one node of the equations
    joined = replace(zone_earth([0], {}, {0: R2}), networks={'S:0': R2, 'E:1': R1}, body=((0, 'S:0'), (0, 'E:1')))
    model = ZoneModel([0], [], _coupled(joined, ('E:1', 'S:0'), [[R1, RM], [RM, R2]]))
    assert model.return_impedances()[0] == pytest.approx(together)


def test_current_into_one_network_raises_the_others():
    # The grid fault place: the current enters at node 0, nothing is connected to the two others
    r = [[R2, RM, 0.5], [RM, R1, 1.5], [0.5, 1.5, 20.0]]
    earth = zone_earth([0], {}, {0: R2})
    earth = _coupled(replace(earth, networks={'S:0': R2, 'A': R1, 'B': 20.0}), ('S:0', 'A', 'B'), r)
    solved = ZoneModel([0], [], earth).return_layer_fault(0)
    assert solved.dz[0] == pytest.approx(R2)
    assert {uid: -v for uid, v in solved.networks[0].items()} == pytest.approx({'S:0': R2, 'A': RM, 'B': 0.5})
    currents = soil_currents(solved.networks[0], earth)
    assert currents['S:0'] == pytest.approx(-1) and currents['A'] == currents['B'] == 0
    # Without the networks that have no current the result is the same
    alone = _coupled(zone_earth([0], {}, {0: R2}), ('S:0',), [[R2]])
    assert ZoneModel([0], [], alone).return_layer_fault(0).dz[0] == pytest.approx(R2)


def test_three_networks_with_conductors_against_the_loop_equations():
    # Boards 1 and 2 have electrodes; a conductor joins 1 to the bonded source 0. Fault at board 2 (no conductor).
    # Unknown currents into the soil i with sum 0; the voltages of 0 and 1 differ by the drop in the conductor.
    r = np.array([[1.0, 0.3, 0.2], [0.3, 8.0, 0.9], [0.2, 0.9, 12.0]])
    z = 0.4+0.6j
    line = Section(COUPLED, 0.3+0.5j, z, 0)
    earth = _coupled(zone_earth([0, 1, 2], {1: 8.0, 2: 12.0}, {0: 1.0}), ('S:0', 'E:1', 'E:2'), r)
    solved = ZoneModel([0, 1, 2], [(0, 1, line), (0, 2, LINE)], earth).solve()
    # i2 = 1; i0 + i1 = -1; u1 - u0 = -z*i1 (the current i1 reaches electrode 1 through the conductor)
    a = np.array([[1, 1], [r[1, 0] - r[0, 0], r[1, 1] - r[0, 1] + z]])
    i0, i1 = np.linalg.solve(a, [-1, r[0, 2] - r[1, 2]])
    u = r @ np.array([i0, i1, 1])
    assert solved.dz[2] == pytest.approx(u[2] - u[0])
    currents = soil_currents(solved.networks[2], earth)
    assert [-currents[uid] for uid in ('S:0', 'E:1', 'E:2')] == pytest.approx([i0, i1, 1])


def test_networks_far_apart_are_independent():
    plain = zone_earth([0, 1], {1: R1}, {0: R2}, {0})
    for coupled in (_tt(rm=0.0), _tt(rm=1e-9)):
        one, two = (ZoneModel([0, 1], [(0, 1, LINE)], earth).solve() for earth in (plain, coupled))
        assert two.dz[1] == pytest.approx(one.dz[1], rel=1e-8)


def test_restricted_to_the_networks_in_use():
    coupling = SoilCoupling(('A', 'B', 'C'), ((3, 1, 2), (1, 4, 0.5), (2, 0.5, 5)))
    assert coupling.restricted({'C', 'A', 'X'}) == SoilCoupling(('A', 'C'), ((3, 2), (2, 5)))
    assert coupling.restricted({'B'}) is None


# Networks and zones

def _models(net, system, couplings):
    net.model.project.soil_couplings = lambda: couplings
    return zonesolver.ReturnPathModel(net.model, F, RHO, system)


def test_coupling_joins_zones_but_no_metal():
    """TT board B2 beside the substation earth RE: an HV fault raises its electrode through the soil"""
    net, k = feeder(trafo_system='TT', cpe='None')
    earthed = {n['name']: uid for uid, n in net.networks.items()}
    re_t1, ra_b2 = earthed['RE T1'], earthed['RA B2']
    before = _models(net, 'TT', [])
    systems, impedances = before.worked_out_systems(), before.electrode_resistances()
    assert 6 not in before.corrections(FEEDER_KV)[1]['transfer']
    after = _models(net, 'TT', [((re_t1, ra_b2), ((2.0, 0.5), (0.5, 10.0)))])
    assert after.worked_out_systems() == systems
    assert after.electrode_resistances() == pytest.approx(impedances)
    entry = after.corrections(FEEDER_KV)[1]
    # The board has the voltage R12*I of the current that RE leads into the soil
    assert abs(entry['transfer'][6]) == pytest.approx(0.5*abs(entry['networks'][re_t1]))
    assert entry['networks'][ra_b2] == 0
    # A fault at the board returns through RA and RE with the lower resistance
    dz = [model.corrections(FEEDER_KV)[6]['max'] for model in (before, after)]
    assert dz[0] - dz[1] == pytest.approx(3*2*0.5, rel=1e-6)


def _project(name):
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(ROOT, 'tests', 'projects', name + '.gepro'))
    return project


def test_neutral_earth_beside_the_substation_earth_and_the_stress_voltage():
    """TT with the LV neutral on its own earth RB near RE: an HV fault raises the neutral through the soil. So the
    stress voltage falls where the enclosures are on RE, and rises where they have an earth of their own."""
    def study(coupled):
        project = _project('cov_earth_cases')
        trafo = next(e for e in project.all_elements() if e.code == 'element_transformer'
                     and e.fields['body_network']['value'] == 'N4')
        rb = earthnetworks.add_network(project.earth_networks, 'RB', 5.0)
        project.refresh_earth_networks()
        trafo.set_text_field_value('earthing_system', 'TT')
        trafo.set_text_field_value('neutral_network', rb)
        if coupled:
            project.soil_couplings = lambda: [(('N4', rb), ((1.0, 0.5), (0.5, 5.0)))]
        analysis.run_analysis(project)
        earthing = project.analysis.earthing
        found = HvFaultStudy(earthing)
        winding = next(w for w in found.windings if w.element.fields['body_network']['value'] == 'N4')
        assert winding.system == 'TT' and not winding.neutral_on_re
        nodes = earthing.zones[earthing.node_zone[winding.node]]['nodes']
        return earthing, rb, {board.node: board for board in found.boards if board.node in nodes and not board.inside}

    _earthing, _rb, before = study(False)
    earthing, rb, after = study(True)
    rises = {f: v for f, v in earthing.coupled_voltages[rb].items() if earthing.node_voltage(f) > constants.LV_LIMIT_KV}
    for fault, rise in rises.items():
        assert abs(rise) == pytest.approx(0.5*abs(earthing.network_currents[fault]['N4']), rel=1e-6)
    assert max(map(abs, rises.values())) > 500
    changes = set()
    for node, board in after.items():
        u0 = earthing.node_voltage(node)*1000/3**.5
        phasors = earthing.transferred_phasors.get(node, {})
        stress = [abs(rise - phasors.get(fault, 0)) for fault, rise in rises.items()]
        assert any(board.us.value - u0 == pytest.approx(value) for value in stress)
        changes.add('up' if board.us.value > before[node].us.value else 'down')
    assert changes == {'up', 'down'}
    # The overlay shows this voltage for the neutral's network
    assert earthing.network_potentials()[rb] == pytest.approx(max(abs(v) for v in earthing.coupled_voltages[rb].values()))


def test_voltages_of_the_analysis_are_those_of_the_layout():
    """The earth potential rise in the results, against R*I with the currents that the layout takes from the fault"""
    project = _project('cov_earth_cases')
    uids = [uid for uid, record in project.earth_networks.items() if record['r_earth']]
    own = np.array([project.earth_networks[uid]['r_earth'] for uid in uids])
    r = 0.3*np.minimum.outer(own, own)
    r[np.diag_indices(len(uids))] = own
    project.soil_couplings = lambda: [(tuple(uids), tuple(map(tuple, r)))]
    analysis.run_analysis(project)
    earthing = project.analysis.earthing
    model = earthing.return_path.earth_model
    compared = 0
    for fault, currents in earthing.network_currents.items():
        i = np.array([currents.get(uid, 0) for uid in uids])
        voltages = dict(zip(uids, np.abs(r @ i)))
        result = earthing.earth_potentials.get(fault)
        if not result or not result['epr_v'] or max(voltages.values()) < 1:
            continue
        at_node = [voltages[c.network] for c in model.at_node(fault) if c.network in voltages]
        assert any(result['epr_v'] == pytest.approx(v, rel=1e-6) for v in at_node)
        # The current of the electrode at the fault is one of those into the soil
        assert any(result['i_e_ka']*1000 == pytest.approx(abs(currents[c.network]), rel=1e-6)
                   for c in model.at_node(fault) if c.network in currents)
        compared += 1
    assert compared >= 3
    # The voltages passed on to other zones are those of the networks there, also in their sign
    compared = 0
    for node, voltages in earthing.transferred_phasors.items():
        for uid in {c.network for c in model.at_node(node) if c.kind == BODY and c.network in uids}:
            for fault, voltage in voltages.items():
                compared += 1
                assert voltage == pytest.approx(earthing.coupled_voltages[uid][fault], rel=1e-6, abs=1e-6)
    assert compared > 10


# The matrix of the layouts

def _with_solution(r, r_earth, networks=('N1', 'N2'), listed=None):
    layout = dict(layouts.new_layout('Site'), networks=list(listed or networks),
                  solution={'hash': '', 'library': '', 'networks': list(networks), 'r': r, 'elements': 1, 'check': None,
                            'electrodes': None})
    return SimpleNamespace(
        designs={'earthing': {'schema': layouts.SCHEMA, 'data': {'layouts': [layout]}}},
        fields={'Earthing': {'soil_resistivity': {'value': 100}}},
        earth_networks={uid: {'name': uid, 'r_earth': value} for uid, value in r_earth.items()})


def test_couplings_of_a_layout():
    r = [[4.0000004, 1.0], [1.0, 5.0]]
    (uids, matrix), = layouts.soil_couplings(_with_solution(r, {'N1': 4.0, 'N2': 5.0}))
    # The diagonal has the resistances that the project uses
    assert uids == ('N1', 'N2') and matrix == ((4.0, 1.0), (1.0, 5.0))
    # A network that has left the layout, or has another resistance now, is not coupled
    assert layouts.soil_couplings(_with_solution(r, {'N1': 4.0, 'N2': 5.0}, listed=['N1'])) == []
    assert layouts.soil_couplings(_with_solution(r, {'N1': 4.0, 'N2': 7.0})) == []
    assert layouts.soil_couplings(_with_solution(r, {'N1': 0.0, 'N2': 5.0})) == []


@pytest.mark.parametrize('r12, r21, used', [
    (1.0, 1.0, True), (-1.0, -1.0, False), (4.5, 4.5, False), (40.0, 40.0, False), (1.0, 1.2, False)])
def test_a_matrix_that_no_electrodes_can_have_is_not_read(r12, r21, used):
    """From a damaged file: the layout then counts as not calculated"""
    project = _with_solution([[4.0, r12], [r21, 5.0]], {'N1': 4.0, 'N2': 5.0})
    entry = project.designs['earthing']
    entry['data'] = layouts.load(layouts.SCHEMA, entry['data'], project)
    assert bool(layouts.layouts(project)[0]['solution']) == used
    assert bool(layouts.soil_couplings(project)) == used
