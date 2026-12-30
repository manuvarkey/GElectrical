"""HV earth fault at a substation whose LV board is fed through a changeover switch (backlog C164). The board stands
on the ground of the substation, so E-22 checks U1 there, and E-15 (touch voltage outside of the substation) does
not apply."""

import math

import pytest

from gelectrical.analysis import pipeline  # noqa: F401  (loaded first: importing an element alone is circular)
from gelectrical.elementmodel import busbar, grid, impedance, switch, transformer
from gelectrical.model import earthnetworks
from gelectrical.model.topology import switched_nodes

from .test_circuit_phases import key, make, network
from .test_no_fault_current_without_supply import analyse, breaker, cable

R_GRID, R_E, R_B = 1.0, 2.0, 5.0   # Earth resistances (Ohm) of the grid neutral, the substation and the LV neutral


def substation(joint, neutral_on_re=True):
    """Grid 11 kV, 1, T1, 2, ``joint``, 3 (board B1), W1, 4 (board B2)"""
    uids = {}
    networks = {}
    for name, ohm in (('RG', R_GRID), ('RE', R_E), ('RB', R_B)):
        uids[name] = earthnetworks.add_network(networks, name, ohm)
    unit = make(transformer.Transformer, ref='T1', body_network=uids['RE'],
                neutral_network=uids['RE' if neutral_on_re else 'RB'])
    parts = [(make(grid.Grid, ref='G1', neutral_network=uids['RG']), 1), (make(busbar.BusBar, ref='B0'), 1), (unit, 1, 2),
             *joint, (make(busbar.BusBar, ref='B1'), 3), (cable('W1'), 3, 4), (make(busbar.BusBar, ref='B2'), 4)]
    net = network(*parts)
    net.project.earth_networks = networks
    return net


def changeover(position=1):
    """A changeover switch that feeds node 3 from the transformer (way 1) or from node 9 (way 2)"""
    return [(make(switch.ChangeOver, ref='K1', position=position), 3, 2, 9)]


def rise_of_the_substation_earth():
    """UE by hand. The neutral of the grid is earthed beside the substation, so the fault current goes to earth through
    RE and RG in parallel, 2 x 1 / 3 = 0.667 Ohm. IEC 60909-0: Ik1 = sqrt(3) c Un / |3 Z1 + 3 x 0.667|, with
    Z1 = Z2 = Z0 = c Un^2 / Sk = 1.1 x 11^2 / 500 = 0.266 Ohm and R/X = 0.1. So Ik1 = 9.41 kA and UE = 6276 V"""
    x = 1.1*11**2/500/math.sqrt(1 + 0.1**2)
    r_earth = R_E*R_GRID/(R_E + R_GRID)
    return r_earth*math.sqrt(3)*1.1*11000/abs(3*complex(0.1*x, x) + 3*r_earth)


@pytest.mark.parametrize('joint', [changeover(), [(breaker('Q1'), 2, 3)]], ids=['changeover switch', 'breaker'])
@pytest.mark.parametrize('neutral_on_re, u1_rise, verdict', [(True, 0, 'passed'), (False, 1, 'failed')])
def test_board_in_the_substation(joint, neutral_on_re, u1_rise, verdict):
    """IEC 60364-4-44 Table 44.A1. With the neutral on RE too, it rises with the enclosures: U1 = U0 = 240 V. With an
    earth of its own, U1 = UE + U0 = 6516 V, above the limit of U0 + 1200 V = 1440 V"""
    net = substation(joint, neutral_on_re)
    context, rules = analyse(net)
    ue, u0 = rise_of_the_substation_earth(), 415/math.sqrt(3)
    assert ue == pytest.approx(6276, abs=1)
    board, line_end = (next(b for b in context.hv_faults.boards if b.ekey == key(net, ref)) for ref in ('B1', 'B2'))
    assert board.inside and not line_end.inside
    assert board.us.value == pytest.approx(u1_rise*ue + u0, rel=1e-3) and board.us.limit == pytest.approx(u0 + 1200)
    assert rules['E-22', 'B1'][0] == verdict
    # The touch voltage outside of the substation is checked at the end of the line only
    assert ('E-15', 'B1') not in rules
    assert rules['E-15', 'B2'][0] == ('failed' if neutral_on_re else 'passed')


@pytest.mark.parametrize('joint, inside', [
    (changeover(1), {2, 3}), (changeover(2), {2}), ([(breaker('Q1'), 2, 3)], {2, 3}),
    ([(breaker('Q1', closed=False), 2, 3)], {2}), ([(make(impedance.Impedance, ref='Z1', sn_kva=100), 2, 3)], {2}),
    ([(cable('W2'), 2, 3)], {2})])
def test_nodes_joined_by_switching_devices(joint, inside):
    """Only closed switches and the selected way join two nodes without an impedance between them"""
    net = substation(joint)
    assert switched_nodes(net, 2) == inside
