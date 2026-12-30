"""Changeover switch arrangements (ADR 0055).

*Model 1*: one supply above, two outgoing ways below. *Model 2*: two
supplies above, one outgoing circuit below. Port 0 is the common terminal in
both, so the power model and the network links are the same."""

import pytest

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.core import constants
from gelectrical.elementmodel import busbar
from gelectrical.elementmodel.switch import ChangeOver

from .test_circuit_phases import breaker, key, make, network, source
from .test_generator_supply import building, run


def _changeover(model, position):
    element = ChangeOver()
    element.set_text_field_value('model', model)
    element.set_text_field_value('position', position)
    return element


def test_model_2_has_two_ways_above_the_common_terminal():
    common, way_1, way_2 = _changeover('Model 2', 1).ports
    assert way_1[1] == way_2[1] < common[1]       # both ways on top
    assert way_1[0] < common[0] < way_2[0]        # way 1 on the left
    common, way_1, way_2 = _changeover('Model 1', 1).ports
    assert way_1[1] == way_2[1] > common[1]       # both ways below


@pytest.mark.parametrize('model', ['Model 1', 'Model 2'])
@pytest.mark.parametrize('position', [1, 2])
def test_the_switch_joins_the_common_terminal_to_the_selected_way(model, position):
    switches = _changeover(model, position).equipment()
    assert [switch.terminals for switch in switches if switch.closed] == [(0, position)]
    assert len(switches) == 2


def test_arrangement_is_chosen_at_insert_and_explained():
    field = ChangeOver().fields['model']
    assert field['status_floating']
    assert field['selection_list'] == ['Model 1', 'Model 2']   # stored values are permanent
    assert 'Model 2' in field['tooltip'] and 'two supplies' in field['tooltip']


# In the network (C156)

def _fed_by_two(position):
    """Two breakers that feed a load through a changeover switch, and a load on each breaker"""
    return network((source(), 1), (make(busbar.BusBar, ref='B1', DF=0.5), 1),
                   (breaker('Q1'), 1, 2), (building('X1', 10), 2), (breaker('Q2'), 1, 3), (building('X2', 20), 3),
                   (make(ChangeOver, ref='K1', position=position), 4, 2, 3), (building('X3', 40), 4))


@pytest.mark.parametrize('position', [1, 2])
def test_only_the_selected_way_is_closed_in_the_network(position):
    net = _fed_by_two(position)
    k1 = key(net, 'K1')
    assert {tuple(sorted(edge[:2])) for edge in net.graph.edges(keys=True) if edge[2] == k1} == {(2, 4), (3, 4)}
    assert [tuple(sorted(edge[:2])) for edge in net.graph_with_status.edges(keys=True) if edge[2] == k1] == [(position + 1, 4)]
    above = net.topology.all_above(key(net, 'X3'), constants.PROTECTION_ELEMENT_CODES)
    assert set(above) == {key(net, 'Q%d' % position)}
    assert set(net.topology.all_above(key(net, 'X3'), constants.PROTECTION_ELEMENT_CODES, in_service=False)) == {
        key(net, 'Q1'), key(net, 'Q2')}


def test_diversity_leaves_out_a_load_on_the_way_that_is_not_selected():
    """X3 is not supplied, so the busbar takes off half of X1 only: 5 of 10 kVA"""
    net = network((source(), 1), (make(busbar.BusBar, ref='B1', DF=0.5), 1), (building('X1', 10), 1),
                  (make(ChangeOver, ref='K1', position=1), 1, 2, 3), (building('X3', 40), 3))
    values = run(net, diversity=True).elements[key(net, 'G1')].values
    assert complex(values['p_mw'], values['q_mvar']) == pytest.approx(0.005*complex(0.8, 0.6), abs=1e-7)
