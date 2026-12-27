# SPDX-License-Identifier: GPL-3.0-or-later
"""The project ``tests/neutral_faults`` (ADR 0086 D3) against IEC 60909-0 by hand:
Ik1 = sqrt(3)*c*Un/|2*Z1 + Z0|, with Z0 = Z1 + 3*(return path) of the lines."""

import math
import os
from types import SimpleNamespace

import numpy as np
import pytest

from gelectrical import persistence, undo
from gelectrical.analysis import pipeline
from gelectrical.model.project import ProjectModel

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECT = os.path.join(ROOT, 'tests', 'neutral_faults', 'neutral_faults.gepro')
U_N, C = 415, {'max': 1.05, 'min': 0.95}


@pytest.fixture(scope='module')
def project():
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, PROJECT)
    pipeline.run_analysis(model)
    model.run_rulescheck()
    network = model.networkmodel
    keys = {element.fields['ref']['value']: ekey for ekey, element in network.base_elements.items() if 'ref' in element.fields}
    return SimpleNamespace(
        element=lambda ref: network.base_elements[keys[ref]],
        node=lambda ref, terminal=0: model.results.node_results[network.gnode_element_mapping_inverted[keys[ref]][terminal]],
        checks=lambda ref: {result.rule.id: result.status for result in model.analysis.rule_results if result.ekey == keys[ref]},
        result=lambda ref, code: network.base_elements[keys[ref]].res_fields[code]['value'])


def current(project, ref, code, case, terminal=0):
    return project.node(ref, terminal)['ikss_ka_%s_%s' % (code, case)]['value']


def ik(case, z1, z0):
    return C[case]*U_N*math.sqrt(3)/abs(2*z1 + z0)/1000


def z_grid(project, ref, case, ratio=433/11000):
    """The grid (4.2) behind transformers of 11/0.433 kV"""
    fields = {code: field['value'] for code, field in project.element(ref).fields.items()}
    x = {'max': 1.1, 'min': 1.0}[case]*(11000*ratio)**2/(fields['s_sc_%s_mva' % case]*1e6)/math.sqrt(1 + fields['rx_%s' % case]**2)
    return complex(fields['rx_%s' % case]*x, x)


def z_transformer(project, ref, case):
    """``(Z1, Z0)`` with the factor K_T (6.3.3), which pandapower uses for the largest currents"""
    fields = {code: field['value'] for code, field in project.element(ref).fields.items()}
    parts = []
    for vk, vkr in (('vk_percent', 'vkr_percent'), ('vk0_percent', 'vkr0_percent')):
        r = fields[vkr]/100
        parts.append(complex(r, math.sqrt((fields[vk]/100)**2 - r**2))*(fields['vn_lv_kv']*1000)**2/(fields['sn_mva']*1e6))
    x_t = parts[0].imag*fields['sn_mva']*1e6/(fields['vn_lv_kv']*1000)**2
    k_t = 0.95*1.05/(1 + 0.6*x_t) if case == 'max' else 1
    return parts[0]*k_t, parts[1]*k_t


def z_line(project, ref, case, *returns, joined=False):
    """``(Z1, Z0)`` of a cable whose current comes back in ``returns`` ('N', 'PE'), and
    with ``joined`` also in a joint of the two ends without impedance. All returns have
    the same voltage drop. The impedances of the conductors have the soil as return"""
    section = project.element(ref).return_path_section(50, 100, case)
    own = {('N', 'N'): section.z_nn, ('PE', 'PE'): section.z_ss, ('N', 'PE'): section.z_ns, ('PE', 'N'): section.z_ns}
    z = np.array([[own[a, b] for b in returns] for a in returns], dtype=complex)
    z_phase = np.array([{'N': section.z_cn, 'PE': section.z_cs}[a] for a in returns])
    if joined:
        z = np.block([[z, np.zeros((len(returns), 1))], [np.zeros((1, len(returns))), np.zeros((1, 1))]])
        z_phase = np.append(z_phase, 0)
    # Shares s of the current: z*s - z_phase is the same for all, and their sum is 1
    size = len(z)
    system = np.block([[z, -np.ones((size, 1))], [np.ones((1, size)), np.zeros((1, 1))]])
    share = np.linalg.solve(system, np.append(z_phase, 1))[:size]
    return section.z_cc - section.z_pp, section.z_cc + 2*section.z_pp + 3*(share @ z @ share - 2*(share @ z_phase))


def parallel(a, b):
    return a*b/(a + b)


@pytest.mark.parametrize('case', ['max', 'min'])
def test_two_transformers_and_a_second_bond(project, case):
    """N and PE both join the two star points, and share the current of the other
    transformer. The enclosures of both transformers are joined at the busbar BH, which
    carries a part of it as well. Behind B1 they share it again up to B3, where they are joined"""
    grid = z_grid(project, 'G1', case)
    t1, t2, w1 = z_transformer(project, 'T1', case), z_transformer(project, 'T2', case), z_line(project, 'W1', case, 'N', 'PE', joined=True)
    b1 = grid + parallel(t1[0], t2[0] + w1[0]), parallel(t1[1], t2[1] + w1[1])
    b2 = grid + parallel(t2[0], t1[0] + w1[0]), parallel(t2[1], t1[1] + w1[1])
    w2, w3, w4, w5 = (z_line(project, ref, case, *returns) for ref, returns in
                      (('W2', ('N', 'PE')), ('W3', ('N',)), ('W4', ('N',)), ('W5', ('N',))))
    b3 = b1[0] + w2[0], b1[1] + w2[1]
    for ref, z in (('B1', b1), ('B2', b2), ('B3', b3)):
        for code in ('1ph', 'ln'):
            assert current(project, ref, code, case) == pytest.approx(ik(case, *z), rel=2e-3), (ref, code)
    for ref, start, line in (('X3', b3, w3), ('X4', b1, w4), ('X5', b2, w5)):
        expected = ik(case, start[0] + line[0], start[1] + line[1])
        assert current(project, ref, 'ln', case) == pytest.approx(expected, rel=2e-3), ref


def test_half_a_neutral_decides(project):
    # The PE of W4 is larger than its neutral
    assert current(project, 'X4', 'ln', 'min') < 0.9*current(project, 'X4', '1ph', 'min')
    assert project.result('Q4', 'ik_min_ka') == current(project, 'X4', 'ln', 'min')


@pytest.mark.parametrize('case', ['max', 'min'])
@pytest.mark.parametrize('grid, transformer, board, line, load', [('G2', 'T3', 'B4', 'W8', 'X8'), ('G3', 'T4', 'B5', 'W10', 'X10')])
def test_tt_and_it(project, grid, transformer, board, line, load, case):
    z_1, z_0 = z_transformer(project, transformer, case)
    z_1 += z_grid(project, grid, case)
    w = z_line(project, line, case, 'N')
    assert current(project, board, 'ln', case) == pytest.approx(ik(case, z_1, z_0), rel=2e-3)
    assert current(project, load, 'ln', case) == pytest.approx(ik(case, z_1 + w[0], z_0 + w[1]), rel=2e-3)
    assert current(project, load, '1ph', case) < 0.05


def test_breaking_capacity_uses_the_fault_to_the_neutral(project):
    """TT and IT: the largest fault at the board is L-N. It is above the three phase one"""
    for ref in ('Q7', 'Q8', 'Q9', 'Q10'):
        largest = current(project, ref, 'ln', 'max')
        assert largest > current(project, ref, '3ph', 'max')
        assert project.result(ref, 'ik_max_ka') == largest
        assert project.checks(ref)['P-03'] == 'failed'


def test_transformer_and_generator(project):
    """Dyn star point and generator star point on one board: L-N above Ik3"""
    board = {code: current(project, 'B6', code, 'max') for code in ('3ph', '1ph', 'ln')}
    assert board['ln'] == pytest.approx(board['1ph'], rel=1e-9)
    assert board['ln'] > 1.05*board['3ph']
