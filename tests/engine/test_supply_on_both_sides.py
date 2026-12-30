# SPDX-License-Identifier: GPL-3.0-or-later
"""Elements with a supply on both sides (ADR 0098 part 2): the fault current of each side against
hand calculations with the impedances, and the rules that read it."""

import math

import pytest

from gelectrical.model import earthnetworks
from gelectrical.model.coordinationstudy import with_curves

from .test_circuit_phases import key, source, wire
from .test_circuit_phases import network as without_earth
from .test_circuit_phases import breaker as any_breaker
from .test_no_fault_current_without_supply import analyse
from .test_generator_supply import inverter
from .test_unsupplied_parts import building, cable, unit

U = 0.415                               # kV
E_MAX = 1.05*U/math.sqrt(3)             # voltage factor of the largest fault in LV, tolerance 6 %
Z_A, Z_B, Z_W = 0.010 + 0.030j, 0.020 + 0.040j, 0.020 + 0.005j     # Ohm
# The largest fault finds the line at 20 °C. Its resistance is given at 90 °C, aluminium (IEC 60287)
Z_COLD = complex(Z_W.real/(1 + 0.00403*70), Z_W.imag)


def network(*parts):
    """A TN-S network in which all neutrals and enclosures have one earth"""
    net = without_earth(*parts)
    networks = net.project.earth_networks = {}
    earth = earthnetworks.add_network(networks, 'E', 1)
    for element in net.base_elements.values():
        for code in earthnetworks.network_field_codes(element):
            element.fields[code]['value'] = earth
        if 'earthing_system' in element.fields:
            element.fields['earthing_system']['value'] = 'TN-S'
    return net


def grid(ref, z, z_0=None):
    """A grid with the impedances Z1 = Z2 = ``z`` and Z0 = ``z_0`` in Ohm"""
    z_0 = z_0 or z
    values = {'%s_%s' % (name, case): value for case in ('max', 'min') for name, value in (
        ('rx', z.real/z.imag), ('x0x', z_0.imag/z.imag), ('r0x0', z_0.real/z_0.imag))}
    return source(ref=ref, s_sc_max_mva=1.05*U**2/abs(z), s_sc_min_mva=0.95*U**2/abs(z), **values)


def breaker(ref, i_n=100, isc=50, **values):
    return any_breaker(ref, **{'In': i_n, 'Isc': isc, **values})


def line(ref, z=Z_W):
    return wire(ref, r=z.real, x=z.imag, rn=z.real, xn=z.imag, max_i_ka=0.5, df=1)


def parallel(a, b):
    return a*b/(a + b)


def sides(net, context, ref):
    """``[(largest three phase, largest earth fault), ...]`` (kA) at the new end of the two halves"""
    halves = context.supply_sides.of(key(net, ref))
    ends = [side.context.network.element_nodes(side.ekey)[index] for side, index in zip(halves, (1, 0))]
    results = [side.context.fault_zones.node_results[end] for side, end in zip(halves, ends)]
    return [(fields['ikss_ka_3ph_max']['value'], fields['ikss_ka_1ph_max']['value']) for fields in results]


def two_supplies(isc=50, z_0a=None, z_0b=None):
    """Two supplies on one board, node 3, each with its incoming breaker"""
    return network((grid('G1', Z_A, z_0a), 1), (breaker('Q1', isc=isc), 1, 3), (grid('G2', Z_B, z_0b), 2),
                   (breaker('Q2', isc=isc), 2, 3), (breaker('Q3', 32), 3, 4), (building('X1'), 4))


# Two sources on one board

def test_each_incoming_breaker_carries_the_current_of_one_side():
    net = two_supplies()
    context, rules = analyse(net)
    i_a, i_b = E_MAX/abs(Z_A), E_MAX/abs(Z_B)
    whole = E_MAX/abs(parallel(Z_A, Z_B))
    for ref in ('Q1', 'Q2'):
        found = [three for three, _earth in sides(net, context, ref)]
        assert found == pytest.approx([i_a, i_b] if ref == 'Q1' else [i_b, i_a], rel=1e-5)
        assert context.fault_zones.ik_max(key(net, ref)) < whole
    assert context.fault_zones.ik_max(key(net, 'Q3')) == pytest.approx(whole, rel=1e-5)
    assert rules['P-03', 'Q1'] == rules['P-03', 'Q2'] == ('passed', '')


@pytest.mark.parametrize('z_0a, z_0b', [(None, None), (0.2*Z_A, 20*Z_B), (20*Z_A, 0.2*Z_B)])
def test_the_largest_earth_fault_of_a_side_is_not_below_the_real_one(z_0a, z_0b):
    """The real current of side A, from the sequence networks of both together. With a small Z0 of
    one source it is far above what the source gives alone in the first case"""
    net = two_supplies(z_0a=z_0a, z_0b=z_0b)
    context, _rules = analyse(net)
    z_0a, z_0b = z_0a or Z_A, z_0b or Z_B
    i_0 = E_MAX/(2*parallel(Z_A, Z_B) + parallel(z_0a, z_0b))
    x, y = Z_B/(Z_A + Z_B), z_0b/(z_0a + z_0b)
    (_i3a, earth_a), (_i3b, earth_b) = sides(net, context, 'Q1')
    for bound, real in ((earth_a, abs((2*x + y)*i_0)), (earth_b, abs((3 - 2*x - y)*i_0))):
        assert real*(1 - 1e-5) <= bound
    # Not below the current that is left when the other source is off
    assert earth_a >= 3*E_MAX/abs(2*Z_A + z_0a)*(1 - 1e-5)
    # Not above the whole earth fault, unless the source gives more alone
    assert earth_a <= max(3*abs(i_0), 3*E_MAX/abs(2*Z_A + z_0a))*(1 + 1e-5)


def test_breaking_capacity_is_compared_with_the_larger_side():
    i_a, whole = E_MAX/abs(Z_A), E_MAX/abs(parallel(Z_A, Z_B))
    assert analyse(two_supplies(isc=(i_a + whole)/2))[1]['P-03', 'Q1'][0] == 'passed'
    assert analyse(two_supplies(isc=0.98*i_a))[1]['P-03', 'Q1'][0] == 'failed'
    # The outgoing breaker gets both
    assert analyse(two_supplies())[0].fault_zones.ik_max(key(two_supplies(), 'Q3')) == pytest.approx(whole, rel=1e-5)


def test_the_drawing_direction_changes_nothing():
    net = two_supplies()
    turned = network((grid('G1', Z_A), 1), (breaker('Q1'), 3, 1), (grid('G2', Z_B), 2), (breaker('Q2'), 3, 2),
                     (breaker('Q3', 32), 4, 3), (building('X1'), 4))
    assert analyse(net)[1] == analyse(turned)[1]
    assert net.topology.sides(key(net, 'Q3')) == turned.topology.sides(key(turned, 'Q3')) == ({3}, {4})


def test_a_load_behind_two_incoming_breakers_is_not_checked():
    """Each breaker carries a part of the fault only, so it trips later than with all of it. P-01 and P-02
    stay failed: the zone of a breaker that is fed from both sides holds both its terminals, and there is
    no protective conductor at the terminals of the grids here, so the earth fault is only 0.23 kA there"""
    net = network((grid('G1', Z_A), 1), (breaker('Q1', 16), 1, 3), (grid('G2', Z_B), 2), (breaker('Q2', 16), 2, 3),
                  (cable('W1'), 3, 4), (building('X1'), 4))
    context, rules = analyse(net)
    for rule in ('L-04', 'L-05', 'L-06', 'L-09'):
        status, reason = rules[rule, 'W1']
        assert status == 'not_checked' and 'Q1, Q2' in reason, rule
    assert rules['P-01', 'W1'][0] == rules['P-02', 'X1'][0] == 'failed'
    assert context.fault_zones.ik_min(key(net, 'Q1')) == pytest.approx(0.226, abs=0.001)


# Selectivity

def test_incoming_breakers_are_no_pair_and_a_coupler_is():
    net = network((grid('G1', Z_A), 1), (breaker('Q1', 250), 1, 3), (grid('G2', Z_B), 2), (breaker('Q2', 250), 2, 4),
                  (breaker('QC', 100), 3, 4), (building('X1'), 3), (building('X2'), 4))
    context, rules = analyse(net)
    selectivity, refs = context.selectivity, ('Q1', 'Q2', 'QC')
    above = {ref: [net.base_elements[found].fields['ref']['value'] for found in selectivity.devices_above(key(net, ref))]
             for ref in refs}
    assert above == {'Q1': [], 'Q2': [], 'QC': ['Q1', 'Q2']}
    assert ('P-04', 'QC') in rules and ('P-04', 'Q1') not in rules
    # The coupler is compared up to the larger current that flows through it
    assert {round(case.ik_a) for case in selectivity.cases(key(net, 'QC'))} == {
        round(1000*side.context.fault_zones.ik_max(side.ekey)) for side in context.supply_sides.of(key(net, 'QC'))}
    assert context.earth_selectivity.result(key(net, 'QC')) is None


# Transformers in parallel, a line fed from both ends, a ring

def test_two_equal_transformers_in_parallel():
    """Each LV breaker gets the current of one transformer. With both in service the real current is
    half the whole, a little less, as they share the impedance of the grid"""
    net = network((grid('G1', Z_A/10), 1), (breaker('QH1', isc=100), 1, 2), (breaker('QH2', isc=100), 1, 3), (unit('T1'), 2, 4), (unit('T2'), 3, 5),
                  (breaker('Q1'), 4, 6), (breaker('Q2'), 5, 6), (breaker('Q3', 32), 6, 7), (building('X1'), 7))
    context, rules = analyse(net)
    alone = network((grid('G1', Z_A/10), 1), (breaker('QH1'), 1, 2), (unit('T1'), 2, 4), (breaker('Q1'), 4, 6),
                    (breaker('Q3', 32), 6, 7), (building('X1'), 7))
    one = analyse(alone)[0].fault_zones.node_results[6]['ikss_ka_3ph_max']['value']
    whole = context.fault_zones.node_results[6]['ikss_ka_3ph_max']['value']
    (from_grid, _earth), (from_board, _earth) = sides(net, context, 'Q1')
    assert from_grid == pytest.approx(one, rel=1e-6)
    assert from_board == pytest.approx(one, rel=1e-6)
    assert whole/2 < from_grid < whole
    assert rules['P-03', 'Q1'][0] == rules['P-03', 'QH1'][0] == 'passed'


def two_ends(second=None, joint=line, i_n=16):
    """W1 between two breakers: from two sources, or with ``second`` None from one source in a ring.
    ``joint`` makes the line: by default one with a known impedance, but without a protective conductor"""
    parts = [(grid('G1', Z_A), 1), (breaker('Q1', i_n), 1, 2), (joint('W1'), 2, 3), (building('X1'), 5)]
    if second is not None:
        return network(*parts, (breaker('Q2', i_n), 3, 5), (breaker('Q3', i_n), 4, 5), (second, 4))
    return network(*parts, (breaker('Q2', i_n), 3, 5), (breaker('Q3', i_n), 1, 4), (joint('W2'), 4, 5))


def test_a_line_fed_from_both_ends_is_checked_from_each_end():
    net = two_ends(second=grid('G2', Z_B))
    context, _rules = analyse(net)
    found = [three for three, _earth in sides(net, context, 'W1')]
    assert found == pytest.approx([E_MAX/abs(Z_A + Z_COLD), E_MAX/abs(Z_B + Z_COLD)], rel=1e-4)
    above = [[net.base_elements[found].fields['ref']['value'] for found in side.context.network.topology.devices_above(side.ekey)]
             for side in context.supply_sides.of(key(net, 'W1'))]
    assert above == [['Q1'], ['Q2']]
    _context, rules = analyse(two_ends(grid('G2', Z_B), cable))
    # Overload and short circuit protection hold on both sides, at all currents from 1.45 Iz
    assert rules['L-04', 'W1'][0] == 'passed'
    # The smallest current from each end is not known, so nothing passes on it
    assert rules['P-01', 'W1'][0] == 'not_checked' and 'fed from both sides' in rules['P-01', 'W1'][1]
    # A breaker that is too large at the second end alone is found
    bad = two_ends(grid('G2', Z_B), cable)
    bad.base_elements[key(bad, 'Q2')].fields['In']['value'] = 1600
    assert analyse(bad)[1]['L-04', 'W1'][0] == 'failed'


def test_a_ring_on_one_source():
    net = two_ends()
    context, _rules = analyse(net)
    from_start, from_end = [three for three, _earth in sides(net, context, 'W1')]
    assert from_start == pytest.approx(E_MAX/abs(Z_A + Z_COLD), rel=1e-4)
    # The other way: through W2 and then W1
    assert from_end == pytest.approx(E_MAX/abs(Z_A + 2*Z_COLD), rel=1e-4)
    # The real current of W1 for a fault at its end, node 3, is half the whole: not above the value used
    whole = context.fault_zones.node_results[3]['ikss_ka_3ph_max']['value']
    assert whole == pytest.approx(E_MAX/abs(Z_A + Z_COLD/2), rel=1e-4) and whole/2 < from_start
    net = two_ends(joint=cable)
    context, rules = analyse(net)
    assert rules['P-01', 'W1'][0] == 'not_checked' and 'fed from both sides' in rules['P-01', 'W1'][1]
    assert context.disconnection.time(key(net, 'W1'))[0] is None


# One supply

def test_solar_on_a_board_behind_a_grid_makes_no_second_side():
    def board(*solar):
        return network((grid('G1', Z_A), 1), (breaker('Q1'), 1, 2), (line('W1'), 2, 3), (breaker('Q2', 32), 3, 4), (building('X1'), 4),
                       *solar)
    with_solar = board((breaker('Q3', 32), 3, 5), (inverter('PV1', 0.005), 5))
    context, rules = analyse(with_solar)
    assert not any(context.supply_sides.of(ekey) for ekey in with_solar.base_elements)
    _context, without = analyse(board())
    note = 'The fault current of solar inverters is not included here: PV1'
    moved = {name for name, verdict in without.items() if rules[name] != verdict}
    assert moved == {('P-03', 'Q1'), ('P-03', 'Q2')} and all(rules[name] == ('passed', note) for name in moved)


def test_other_trip_curves_need_no_new_fault_calculation(monkeypatch):
    net = two_supplies()
    context, _rules = analyse(net)
    q1 = key(net, 'Q1')
    before = context.fault_zones.ik_max(q1)
    monkeypatch.setattr(type(context.supply_sides), '_run', None)
    other = with_curves(context, {q1: breaker('Q1', 63)})
    assert other.fault_zones.ik_max(q1) == before
    assert other.supply_sides.of(q1)[0].context.network.base_elements[q1].fields['In']['value'] == 63
