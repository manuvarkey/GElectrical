# SPDX-License-Identifier: GPL-3.0-or-later
"""Which current each generator gives to the smallest fault, and where X2 counts (ADR 0094 stage 2).
Hand calculations of generators alone are in ``tests/services/test_generator_smallest_faults.py``."""

import math

import pytest

from gelectrical.core import constants
from gelectrical.model.powerengine.network import PowerNetwork
from gelectrical.model.powerengine.shortcircuit import FaultSettings
from gelectrical.model.studies.faults import EarthFaultStudy, SymmetricalFaultStudy
from gelectrical.model.studies.generatorfaults import generator_faults
from gelectrical.model.zonesolver import ReturnPathModel
from gelectrical.model.rulescheck import RULES

from .test_earthing import Net, new
from .test_generator_library import LIBRARY

U, Z_GRID = 0.415, 0.0012 + 0.0055j
SET = dict(vn_kv=U, sn_mva=1.5, cos_phi=0.8, xdss_pu=0.1355, rdss_ohm=0.002333, x0_pu=0.0194, r0_ohm=0.0015, x2_pu=0.1645)


def parallel(a, b):
    return a*b/(a + b)


def sources(*elements):
    """The power network of ``(kind, values)`` on one busbar, for line to line and earth faults"""
    net = Net()
    keys = [net.add(new('element_' + kind, ref='S%d' % number, **values), 1) for number, (kind, values) in enumerate(elements, 1)]
    net.add(new('element_busbar', ref='B1'), 1)
    net.build()
    model = net.model
    model.node_mapping = {'%s:0' % (ekey,): nodes[0] for ekey, nodes in model.gnode_element_mapping_inverted.items()}
    return keys, *(PowerNetwork(model, mode) for mode in (constants.POWER_MODEL_LINEFAULT, constants.POWER_MODEL_GROUNDFAULT))


def grid():
    """An LV grid with the impedance Z_GRID in all sequences and both cases"""
    ratio = Z_GRID.real/Z_GRID.imag
    values = {'%s_%s' % (name, case): value for case in ('max', 'min') for name, value in (('rx', ratio), ('r0x0', ratio), ('x0x', 1))}
    return 'grid', dict(vn_kv=U, s_sc_max_mva=1.05*U**2/abs(Z_GRID), s_sc_min_mva=0.95*U**2/abs(Z_GRID), **values)


@pytest.mark.parametrize('ik_lowest', [2.45, 0])
def test_a_set_beside_a_grid(ik_lowest):
    """With its lowest current, or as 0 where that is not known. By hand, with the mean of Z1 and Z2"""
    keys, lines, earth = sources(grid(), ('generator', dict(SET, ik_lowest=ik_lowest, ik_sustained=3.35)))
    z_base = U**2/1.5
    z_1 = complex(0.002333, z_base/2.45) if ik_lowest else math.inf
    z_2, z_0 = complex(0.002333, 0.1645*z_base), complex(0.0015, 0.0194*z_base)
    if ik_lowest:
        z_3ph, z_12, z_0 = parallel(z_1, Z_GRID), parallel((z_1 + z_2)/2, Z_GRID), parallel(z_0, Z_GRID)
        exact = 0.95*U/abs(z_3ph + parallel(z_2, Z_GRID))
    else:
        z_3ph = z_12 = z_0 = Z_GRID
        exact = 0.95*U/abs(2*Z_GRID)
    fault = SymmetricalFaultStudy(lines, FaultSettings()).run().nodes[1]
    assert fault.ik3_min == pytest.approx(0.95*U/math.sqrt(3)/abs(z_3ph), rel=1e-5)
    assert fault.ik2_min == pytest.approx(0.95*U/abs(2*z_12), rel=1e-5)
    # Never above the exact value with Z1 and Z2 apart, and not far below it
    assert 0.9*exact < fault.ik2_min <= exact*(1 + 1e-6)
    result = EarthFaultStudy(earth, FaultSettings(), ReturnPathModel(earth.network, 50, 100)).run()
    assert result.nodes[1].z1_min == pytest.approx(z_12, rel=1e-5) and result.nodes[1].z0_min == pytest.approx(z_0, rel=1e-5)
    # The largest one keeps the first current and X''d as X2
    k_g = 1.05/(1 + 0.1355*0.6)
    first = parallel(k_g*complex(0.002333, 0.1355*z_base), Z_GRID)
    assert result.nodes[1].z1_max == pytest.approx(first, rel=1e-5)
    assert not result.smallest_unknown and not result.lasting_ka


def test_which_current_and_x2_each_set_has():
    known, sustained, nothing = (('generator', dict(SET, **values)) for values in (
        dict(ik_lowest=2, ik_sustained=3), dict(ik_sustained=3), {}))

    def faults(*elements):
        keys, _lines, earth = sources(*elements)
        found = generator_faults(earth)
        names = {ekey: number for number, ekey in enumerate(keys, 1)}
        return ({names[ekey]: ik for ekey, ik in found.currents['min'].items()}, {names[ekey] for ekey in found.x2['max']},
                {names[ekey] for ekey in found.x2['min']}, set(found.unknown), set(found.only_generators))
    assert faults(known) == ({1: 2}, {1}, {1}, set(), {1})
    assert faults(nothing) == ({}, {1}, {1}, {1}, set())
    assert faults(sustained) == ({1: 3}, {1}, {1}, {1}, set())
    # One set with data is enough for a lower limit. X2 of several sets counts in the smallest fault only
    assert faults(known, sustained, nothing) == ({1: 2, 2: 0, 3: 0}, set(), {1, 2, 3}, set(), {1})
    assert faults(sustained, nothing) == ({1: 3}, set(), set(), {1}, set())
    assert faults(grid(), sustained) == ({2: 0}, set(), {2}, set(), set())
    assert faults(grid()) == ({}, set(), set(), set(), set())
    # Out of service it feeds nothing
    assert faults(('generator', dict(SET, in_service=False)), known) == ({2: 2}, {2}, {2}, set(), {1})


def test_the_time_of_a_fault_that_only_generators_feed_takes_the_lasting_current():
    _keys, _lines, earth = sources(('generator', dict(SET, ik_lowest=2.45)))
    result = EarthFaultStudy(earth, FaultSettings(), ReturnPathModel(earth.network, 50, 100)).run()
    assert result.lasting_ka == {1: result.nodes[1].ik1_min}
    assert result.lasting_ka[1] < 0.6*result.fault_ka[1]


def test_x2_of_the_library_is_not_below_the_subtransient_reactance():
    """So X''d in place of X2 gives a largest fault that is not too small"""
    assert all(float(item['x2_pu']) >= float(item['xdss_pu']) for item in LIBRARY)


def test_the_rules_that_cannot_pass_without_the_smallest_fault():
    """L-04 reads the smallest fault too, but falls back to all currents from 1.45 Iz. E-18 compares the trip current
    with RA, and no fault current"""
    assert {rule.id for rule in RULES.values() if rule.smallest_fault} == {
        'L-06', 'L-09', 'P-01', 'P-02', 'E-14', 'E-15', 'E-17', 'E-22'}
