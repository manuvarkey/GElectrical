"""One rule for all elements: out of service is what has *In service* or *Closed* set to off (backlog C160)."""

import types

import pytest

from gelectrical.analysis import pipeline  # noqa: F401  (loaded first: importing an element alone is circular)
from gelectrical.core.fields import new_project_settings
from gelectrical.elementmodel import impedance
from gelectrical.elementmodel.registry import get_element_models
from gelectrical.reports.networkchecks import power_checks

from .test_circuit_phases import key, make, network
from .test_no_fault_current_without_supply import analyse, breaker, cable, supplied
from .test_unsupplied_parts import REASON as NO_LOAD_FLOW, METHODS, analyse as load_flow, building

SERIES = pytest.mark.parametrize('kind', [impedance.Impedance, impedance.Inductance])


def behind(kind, in_service):
    """Behind the load of a supplied part: an impedance Z1, a breaker, a line and a load"""
    return network(*supplied(), (make(kind, ref='Z1', sn_kva=100, in_service=in_service), 3, 4), (breaker('Q2'), 4, 5),
                   (cable('W2'), 5, 6), (building('X2'), 6))


def test_each_element_with_the_input_can_be_out_of_service():
    """Also a new kind of element that has one of the two inputs"""
    for element_class in get_element_models().values():
        element = element_class(project_settings=new_project_settings())
        for code in {'in_service', 'closed'} & set(element.fields):
            net = network((element, *range(1, len(element.get_nodes('x')) + 1)))
            (ekey,) = net.base_elements
            assert net.element_in_service(ekey), element.code
            element.fields[code]['value'] = False
            assert not net.element_in_service(ekey) and ekey not in net.in_service_keys(), element.code


@SERIES
def test_nothing_is_joined_by_an_impedance_out_of_service(kind):
    net = behind(kind, True)
    assert net.element_links(key(net, 'Z1')) == [(3, 4, True)]
    assert net.circuit_phases.has_supply(6)
    assert [device.fields['ref']['value'] for device in net.topology.devices_above(key(net, 'Q2')).values()] == ['Q1']
    net = behind(kind, False)
    assert net.element_links(key(net, 'Z1')) == []
    assert not net.circuit_phases.has_supply(4) and net.circuit_phases.has_supply(3)
    assert not net.topology.devices_above(key(net, 'Q2')) and not net.topology.devices_above(key(net, 'X2'))


@pytest.mark.parametrize('method', METHODS)
@SERIES
def test_what_is_behind_an_impedance_out_of_service_has_no_supply(kind, method):
    """The load flow, its messages and the rules agree. The unbalanced load flow and the earth fault run
    are left out: pandapower stops with an error if the network has an impedance (backlog C36, audit D17)"""
    net = behind(kind, False)
    results, rules = load_flow(net, method)
    dead = {key(net, ref) for ref in ('Z1', 'Q2', 'W2', 'X2')}
    assert {ekey for ekey, fields in results.element_results.items() if 'load_flow_note' in fields} == dead
    for (_rule, ref), (status, reason) in rules.items():
        assert ref not in ('W2', 'X2') or (status == 'not_checked' and reason.startswith(NO_LOAD_FLOW))
    assert rules['V-01', 'X2'][0] == rules['L-02', 'W2'][0] == 'not_checked' and rules['V-01', 'X1'][0] == 'passed'


def test_the_network_checks_list_all_that_is_out_of_service():
    net = behind(impedance.Impedance, False)
    net.base_elements[key(net, 'X1')].fields['in_service']['value'] = False
    checks = power_checks(types.SimpleNamespace(networkmodel=net))
    assert ('info', 'Out of service: X1, Z1.') in checks
    assert ('warning', 'No supply at nodes 4, 5, 6.') in checks


def test_a_load_out_of_service_is_still_checked():
    """The rules look at the place of the load, so its circuit has to be right before it is switched on"""
    net = network(*supplied())
    net.base_elements[key(net, 'X1')].fields['in_service']['value'] = False
    _context, rules = analyse(net)
    _context, in_use = analyse(network(*supplied()))
    assert [device.fields['ref']['value'] for device in net.topology.devices_above(key(net, 'X1')).values()] == ['Q1']
    assert {rule for rule, ref in rules if ref == 'X1'} >= {'P-02', 'V-01', 'V-11'}
    assert rules['P-02', 'X1'] == in_use['P-02', 'X1']
