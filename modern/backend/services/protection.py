# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Protection curves of elements, the coordination view data set (legacy
``ProtectionViewDialog``: curves scaled to the highest voltage, node fault
currents, disconnection time marker), protection parameter changes, curve
files and the settings spreadsheet (D03-D07, milestone M11)."""

import copy
import json
import os

from gelectrical.core import constants
from gelectrical.core.fields import (apply_alter_values, get_fields_from_params, update_params_from_fields,
                                     validate_protection_data_struct)
from gelectrical.core.undoable import get_undoable_set_field, group
from gelectrical.model.coordination import project_dataset

from ..dto import fields_schema, field_values
from ..protocol import FILE_ERROR, ServiceError, json_safe, validation
from ..registry import query, command
from .common import find_element, find_elements, require_choice, require_str, require_values, validate_field_value

CURVES = ('pcurve_l', 'pcurve_g', 'dcurve')
MAX_CURVE_FILE = 5_000_000
# Element fields shown with each curve in the coordination view (legacy order)
_CURVE_FIELDS = {'pcurve_l': ('In', 'Isc', 'prot_curve_type'), 'pcurve_g': ('I0', 'Isc', 'prot_0_curve_type'),
                 'dcurve': ()}
_MODEL_ATTRIBUTES = {'pcurve_l': 'line_protection_model', 'pcurve_g': 'ground_protection_model',
                     'dcurve': 'damage_model'}


def element_curves(element):
    curves = {}
    for code, attribute in _MODEL_ATTRIBUTES.items():
        model = getattr(element, attribute, None)
        if code in element.fields and model is not None:
            evaluated = model.get_evaluated(element.fields)
            curves[code] = evaluated.get_graph_model() if evaluated else None
    return curves


@query('protection.curves')
def curves(ctx, uids):
    """Evaluated protection and damage curves (unscaled) of elements"""
    out = []
    for page, index, drawing_model, element in find_elements(ctx.project, uids):
        out.append({'uid': element.uid, 'code': element.code,
                    'protection': element.code in constants.PROTECTION_ELEMENT_CODES,
                    'damage': element.code in constants.DAMAGE_ELEMENT_CODES,
                    'curves': element_curves(element)})
    return json_safe(out)


def _curve_models(element):
    """``[(curve, model)]`` of an element in the legacy coordination order"""
    out = []
    if element.code in constants.PROTECTION_ELEMENT_CODES:
        for curve, attribute in (('pcurve_l', 'line_protection_model'), ('pcurve_g', 'ground_protection_model')):
            model = getattr(element, attribute, None)
            if model:
                out.append((curve, model))
    if element.code in constants.DAMAGE_ELEMENT_CODES:
        model = getattr(element, 'damage_model', None)
        if model:
            out.append(('dcurve', model))
    return out


def _tab_fields(element, curve, model):
    fields = {code: element.fields[code] for code in _CURVE_FIELDS[curve] if code in element.fields}
    return fields, model.get_data_fields()


@query('protection.coordination')
def coordination(ctx, uids):
    """Coordination view of a selection (legacy order): line and ground graphs
    (items with role, element uid and curve) and one tab per curve model with
    the element's curve fields and the model parameters"""
    found = find_elements(ctx.project, uids)
    elements = [entry[3] for entry in found]
    for element in elements:
        if element.code in constants.LOADPROFILE_CODES:
            element.fields['load_profile']['selection_list'] = ctx.project.loadprofiles
    graphs = project_dataset(ctx.project, elements)
    for graph in graphs.values():
        # Damage, limit and node items are shared by both graphs: copy them
        graph['items'] = [{'role': item['role'], 'curve': item['curve'], 'model': item['model'],
                           'uid': elements[item['element']].uid if item['element'] is not None else None}
                          for item in graph['items']]
    tabs = []
    for element in elements:
        for curve, model in _curve_models(element):
            fields, parameters = _tab_fields(element, curve, model)
            tabs.append({'uid': element.uid, 'curve': curve, 'title': model.title,
                         'element': {'fields': fields_schema(fields), 'values': field_values(fields)},
                         'parameters': {'fields': fields_schema(parameters), 'values': field_values(parameters)}})
    return json_safe({'graphs': graphs, 'tabs': tabs})


@query('protection.curve_field')
def curve_field(ctx, uid, curve):
    """A curve field of the properties pane (legacy data field view): the
    stored curve, its parameter fields and whether a data file may replace it"""
    page, index, drawing_model, element = find_element(ctx.project, uid)
    require_choice(curve, CURVES, 'curve')
    field = element.fields.get(curve)
    if field is None:
        raise validation('Element has no %s field' % curve, field='curve')
    value = field['value']
    parameters = get_fields_from_params(value['parameters']) if isinstance(value, dict) and \
        value.get('parameters') else {}
    return json_safe({'uid': uid, 'curve': curve, 'caption': field['caption'], 'value': value,
                      'parameters': {'fields': fields_schema(parameters), 'values': field_values(parameters)},
                      'loadable': bool(field.get('status_enable', True)) and not field.get('status_inactivate', False)})


@query('protection.export_settings')
def export_settings(ctx, uids, path):
    """Write the coordination fields and parameters of a selection to a
    spreadsheet (legacy *Export settings*); ``written`` is false when there is
    nothing to save"""
    import pandas as pd
    from gelectrical.reports.tables import params_to_table
    from .project import _check_path
    path = _check_path(path)
    if not path.endswith('.xlsx'):
        path += '.xlsx'
    if not os.path.isdir(os.path.dirname(path)):
        raise ServiceError(FILE_ERROR, 'Folder does not exist', field='path')
    titles, element_fields, parameter_fields = [], [], []
    for page, index, drawing_model, element in find_elements(ctx.project, uids):
        for curve, model in _curve_models(element):
            fields, parameters = _tab_fields(element, curve, model)
            titles.append(model.title)
            element_fields.append(copy.deepcopy(fields))
            parameter_fields.append(parameters)
    tables = [params_to_table(fields, titles) for fields in (element_fields, parameter_fields) if fields]
    if not tables:
        return {'path': path, 'written': False}
    table = pd.concat(tables) if len(tables) > 1 else tables[0]
    try:
        table.to_excel(path, index=False)
    except OSError as exc:
        raise ServiceError(FILE_ERROR, 'Settings could not be saved: %s' % exc, field='path') from None
    return {'path': path, 'written': True}


@command('protection.set_parameters')
def set_parameters(ctx, uid, curve, parameters, source='coordination'):
    """Change parameters of an element's protection or damage curve (one undo
    entry). ``source`` ``coordination`` records the coordination view label,
    ``properties`` the field label of the properties pane parameter dialog."""
    page, index, drawing_model, element = find_element(ctx.project, uid)
    require_choice(curve, CURVES, 'curve')
    require_choice(source, ('coordination', 'properties'), 'source')
    require_values(parameters, 'parameters')
    value = element.fields.get(curve, {}).get('value')
    if not isinstance(value, dict) or 'parameters' not in value:
        raise validation('Element has no %s parameters' % curve, field='curve')
    data_new = copy.deepcopy(value)
    fields = get_fields_from_params(data_new['parameters'])
    for code, item in parameters.items():
        fields[code]['value'] = validate_field_value(fields, code, item, 'parameters')
        if fields[code].get('alter_structure'):
            apply_alter_values(fields, code)
    update_params_from_fields(data_new['parameters'], fields)
    setter = get_undoable_set_field(ctx.session.stack, None, element)
    if source == 'properties':
        setter(curve, data_new)
    else:
        with group(ctx.session, 'Update protection parameters - ' + element.name):
            setter(curve, data_new)
    return {'uid': uid, 'curve': curve}


@command('protection.load_curve_file')
def load_curve_file(ctx, uid, curve, path):
    """Load a protection or damage curve from a JSON data file into an editable
    curve field (legacy *Load data from file*; the data is checked, never run)"""
    from .project import _check_path
    page, index, drawing_model, element = find_element(ctx.project, uid)
    require_choice(curve, CURVES, 'curve')
    field = element.fields.get(curve)
    if field is None or not field.get('status_enable', True) or field.get('status_inactivate', False):
        raise validation('Field %r is not editable' % curve, field='curve')
    path = _check_path(require_str(path, 'path', allow_empty=False, max_length=4096), must_exist=True)
    try:
        if os.path.getsize(path) > MAX_CURVE_FILE:
            raise ValueError('file too large')
        with open(path, 'r', encoding='utf-8') as fp:
            data_struct = json.load(fp)
    except (OSError, ValueError) as exc:
        raise ServiceError(FILE_ERROR, 'Data file could not be read: %s' % exc, field='path') from None
    if not validate_protection_data_struct(data_struct, curve):
        raise validation('Wrong data file selected. Data not loaded.', field='path')
    setter = get_undoable_set_field(ctx.session.stack, None, element)
    setter(curve, data_struct)
    return {'uid': uid, 'curve': curve}
