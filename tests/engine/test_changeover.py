"""Changeover switch arrangements (ADR 0055).

*Model 1*: one supply above, two outgoing ways below. *Model 2*: two
supplies above, one outgoing circuit below. Port 0 is the common terminal in
both, so the power model and the network links are the same."""

import pytest

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.elementmodel.switch import ChangeOver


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
def test_power_model_joins_the_common_terminal_to_the_selected_way(model, position):
    switches = _changeover(model, position).get_power_model('K1')
    closed = [nodes for _code, nodes, data in switches if data['closed']]
    assert closed == [('K1:0', 'K1:%d' % position)]
    assert len(switches) == 2


def test_arrangement_is_chosen_at_insert_and_explained():
    field = ChangeOver().fields['model']
    assert field['status_floating']
    assert field['selection_list'] == ['Model 1', 'Model 2']   # stored values are permanent
    assert 'Model 2' in field['tooltip'] and 'two supplies' in field['tooltip']
