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
    from gelectrical.model.protectionduty import device_model
    network, refs, messages = multisheet
    load = network.base_elements[refs['X1']]
    devices = network.topology.nearest_above(refs['X1'], constants.PROTECTION_ELEMENT_CODES)
    (device,) = devices.values()
    vn_device = device.res_fields['vn_kv']['value']
    vn_node = network.protection_data._node_value(set(network.element_nodes(refs['X1'])), 'vn_kv')
    assert vn_device > 1 > vn_node
    # Ia at the 0.4 s limit, referred to 0.415 kV, is far above Ik min
    limit = load.res_fields['disc_time_limit']['value']
    i_a = max(device_model(device).get_current(limit))*vn_device/vn_node
    i_min = network.protection_data.disconnection_ik_min(refs['X1'])*1000
    assert i_a > i_min
    assert _status(messages, rulescheck.DISC_LOAD, 'X1') == 'Failed'
    # The disconnection time shown agrees: well above the limit
    assert load.res_fields['disc_time']['value'] > limit
