"""Messages about what pandapower finds wrong with a network"""

import os
from types import SimpleNamespace

import pandapower as pp
import pytest

from gelectrical import persistence, undo
from gelectrical.model.powerengine.diagnostics import run_diagnostics
from gelectrical.model.project import ProjectModel

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.mark.parametrize('name, ref', [('cov_earth_topology', 'T6'), ('cov_trafo3w', 'T1')])
def test_nominal_voltage_message_names_the_transformer(name, ref):
    """Only one transformer has a rated voltage that does not fit to its network. The message
    names this one, and it is the one selected in the drawing"""
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(ROOT, 'tests', 'projects', name + '.gepro'))
    (key,) = [(sheet, index) for sheet, drawing in enumerate(project.drawing_models)
              for index, element in enumerate(drawing.elements)
              if element.code.startswith('element_transformer') and element.fields['ref']['value'] == ref]
    project.drawing_models[key[0]].elements[key[1]].fields['vn_hv_kv']['value'] *= 3
    results = []
    project.subscribe(lambda event, **data: results.append(data['results']) if event == 'diagnostics' else None)
    project.setup_base_model()
    project.build_power_model()
    project.run_diagnostics()
    (found,) = [(text['message'], model) for text, model in results[-1]['Electrical Model']
                if isinstance(text, dict) and text['message'].startswith('A rated voltage')]
    assert found == ('A rated voltage of the transformer does not fit to the network connected to it. '
                     'Check the voltages of all its windings. \nElements: ' + ref, [['element', [key]]])


def test_each_group_of_parallel_switches_selects_its_own(monkeypatch):
    """With two groups, the first message of the second one had a list in a list to select,
    which the backend cannot read"""
    switches = [(0, index) for index in range(4)]
    network = SimpleNamespace(
        net=None, nodes={}, equipment={}, ekeys={('switch', row): ekey for row, ekey in enumerate(switches)},
        network=SimpleNamespace(base_elements={
            ekey: SimpleNamespace(fields={'ref': {'value': 'Q%d' % row}}) for row, ekey in enumerate(switches)}))
    monkeypatch.setattr(pp, 'diagnostic', lambda *_args, **_options: {'parallel_switches': [[0, 1], [2, 3]]})
    messages, _code = run_diagnostics(network)
    assert [model for _text, model in messages] == [[['element', switches[:2]]], [['element', switches[2:]]]]
    assert messages[0][0]['message'].endswith('Elements: Q0, Q1')


@pytest.mark.parametrize('check, result, text', [
    ('wrong_line_resistance', True, 'finds one with a smaller resistance of the lines'),
    ('wrong_line_reactance', True, 'finds one with a smaller reactance of the lines'),
    ('wrong_reference_system', {'loads': [0]}, 'A load has a negative power, so it feeds power. Check the sign. \nElements: X1'),
    ('implausible_impedance_values', [{'trafo3w': [0]}], 'The impedance of the transformer is almost zero')])
def test_checks_that_had_no_message_in_words(monkeypatch, check, result, text):
    ekeys = {('load', 0): (0, 0), ('trafo3w', 0): (0, 1)}
    network = SimpleNamespace(net=None, nodes={}, equipment={}, ekeys=ekeys, network=SimpleNamespace(base_elements={
        (0, 0): SimpleNamespace(fields={'ref': {'value': 'X1'}}), (0, 1): SimpleNamespace(fields={'ref': {'value': 'T1'}})}))
    monkeypatch.setattr(pp, 'diagnostic', lambda *_args, **_options: {check: result})
    ((message, _model),), _code = run_diagnostics(network)
    assert text in message['message'] and message['type'] == 'warning'
