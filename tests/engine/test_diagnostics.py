"""Messages about what pandapower finds wrong with a network"""

import os

import pytest

from gelectrical import persistence, undo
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
                if isinstance(text, dict) and text['message'].startswith('Nominal voltages')]
    assert found == ('Nominal voltages of transformer ports dont match \nElements: ' + ref, [['element', [key]]])
