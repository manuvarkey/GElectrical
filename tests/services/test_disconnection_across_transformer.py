# SPDX-License-Identifier: GPL-3.0-or-later
"""Disconnection check of a circuit whose nearest protective device is on
the other side of a transformer (backlog C69).

A device at vn_device sees the circuit's fault current times
vn_node/vn_device, so its trip current Ia is referred to the circuit with
vn_device/vn_node. cov_multisheet X1 is a 0.415 kV load with only the
11 kV breaker Q0 upstream."""

import os

import pytest

from gelectrical.model.ruleinfo import split_message

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _status(messages, caption, ref):
    for category, items in messages.items():
        for message, _elements in items:
            text = message['message'] if isinstance(message, dict) else message
            head, refs = split_message(text)
            if head == caption and ref in refs.split(', '):
                return category.rsplit(' - ', 1)[1]
    return None


@pytest.fixture(scope='module')
def multisheet():
    from gelectrical import undo
    from gelectrical.analysis import pipeline
    from gelectrical.model.project import ProjectModel
    from gelectrical.persistence import load_project
    model = ProjectModel(stack=undo.Stack())
    load_project(model, os.path.join(ROOT, 'tests', 'projects', 'cov_multisheet.gepro'))
    pipeline.run_analysis(model)
    messages = pipeline.run_rules_check(model)
    network = model.networkmodel
    refs = {e.fields['ref']['value']: k for k, e in network.base_elements.items() if 'ref' in e.fields}
    return network, refs, messages


def test_hv_device_referred_to_the_lv_circuit(multisheet):
    from gelectrical.core import constants
    from gelectrical.model import rulescheck
    from gelectrical.core.protection import releases
    from gelectrical.model.protectionduty import Releases, node_faults
    network, refs, messages = multisheet
    load = network.base_elements[refs['X1']]
    devices = network.topology.nearest_above(refs['X1'], constants.PROTECTION_ELEMENT_CODES)
    (device,) = devices.values()
    vn_device = device.res_fields['vn_kv']['value']
    vn_node = max(model_node.vn_kv for model_node in
                  node_faults(network.project.analysis.fault_zones.node_results, network.element_nodes(refs['X1'])))
    assert vn_device > 1 > vn_node
    # Ia at the 0.4 s limit, referred to 0.415 kV, is far above Ik min
    limit = load.res_fields['disc_time_limit']['value']
    i_a = max(Releases(releases(device)).get_current(limit))*vn_device/vn_node
    fault = network.project.analysis.disconnection.faults(refs['X1'])[refs['Q0']]
    assert i_a > fault.i_ka*1000
    assert _status(messages, rulescheck.DISC_LOAD, 'X1') == 'Failed'
    # The disconnection time shown agrees: well above the limit
    assert load.res_fields['disc_time']['value'] > limit


def test_the_l_g_fault_through_dyn_decides(multisheet):
    """ADR 0065 D2: Q0 sees 1/sqrt(3) of the L-G fault behind T1 (Dyn), and
    2/sqrt(3) of the L-L fault. L-G is the larger fault on the LV side, but
    the smaller one at Q0, so it is cleared last."""
    network, refs, _messages = multisheet
    device, res = network.base_elements[refs['Q0']], network.base_elements[refs['X1']].res_fields
    (node,) = network.element_nodes(refs['X1'])
    values = network.project.analysis.fault_zones.node_results[node]
    ratio = values['vn_kv']['value']/device.res_fields['vn_kv']['value']
    l_g = values['ikss_ka_1ph_min']['value']*1000*ratio/3**0.5
    l_l = values['ikss_ka_2ph_min']['value']*1000*ratio*2/3**0.5
    assert l_g < l_l and values['ikss_ka_1ph_min']['value'] > values['ikss_ka_2ph_min']['value']
    assert res['disc_time']['value'] == pytest.approx(max(device.line_protection_model.get_time(l_g)))
    assert res['disc_time_from']['value'] == 'L-G fault 7.082 kA (0.154 kA at Q0), cleared by Q0'
