# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Protection curves of elements, the coordination view (its graphs, the checks
between the elements and the protection path), protection parameter changes,
curve files and the settings spreadsheet.

The graphs come from ``gelectrical/model/coordination.py`` and the checks from
``gelectrical/model/coordinationstudy.py``. This module finds the elements, the
voltages and the analysis that they stand on, and puts identifiers in place of
the element keys."""

import copy
import json
import logging
import numbers
import os
import weakref

from gelectrical.core import constants
from gelectrical.core.fields import (apply_alter_values, get_fields_from_params, update_params_from_fields,
                                     validate_protection_data_struct)
from gelectrical.core.undoable import get_undoable_set_field
from gelectrical.design.registry import soil_couplings
from gelectrical.model.coordination import (base_curves_voltage, curves_voltage, element_voltage, let_through_view, project_dataset, refresh_voltages,
                                             voltage_bases)
from gelectrical.model.coordinationstudy import (STUDY_ELEMENT_CODES, protection_path, study as coordination_study,
                                                 with_curves)
from gelectrical.core.protection import ProtectionModel

from .. import document
from ..dto import fields_schema, field_values
from ..protocol import FILE_ERROR, ServiceError, invalid, json_safe, validation
from ..registry import query, command
from .common import (field_label, find_element, find_elements, key_to_uid, require_choice, require_path,
                     require_values, validate_field_value)

log = logging.getLogger(__name__)

CURVES = ('pcurve_l', 'pcurve_g', 'dcurve')
MAX_CURVE_FILE = 5_000_000
# Element fields shown with each curve in the coordination view (legacy order)
_CURVE_FIELDS = {'pcurve_l': ('In', 'Isc', 'prot_curve_type'), 'pcurve_g': ('I0', 'Isc', 'prot_0_curve_type'),
                 'dcurve': ()}
_MODEL_ATTRIBUTES = {'pcurve_l': 'line_protection_model', 'pcurve_g': 'ground_protection_model',
                     'dcurve': 'damage_model'}
# Fields that change trip curves and ratings of a device and no fault current:
# after an edit of these the study uses the fault currents of the analysis
# (ADR 0075 D7). `test_study_fields_leave_the_fault_currents` checks this.
STUDY_FIELDS = CURVES[:2] + ('In', 'I0', 'Isc', 'prot_curve_type', 'prot_0_curve_type')
# Session -> (snapshot, {uid: voltage} or None) of the coordination view
_VOLTAGE_CACHE = weakref.WeakKeyDictionary()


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
        for curve in ('pcurve_l', 'pcurve_g'):
            # From the settings in the field, as a release that is switched off has no model
            value = element.fields[curve]['value']
            if value:
                out.append((curve, ProtectionModel.new_from_data(value)))
    if element.code in constants.DAMAGE_ELEMENT_CODES:
        model = getattr(element, 'damage_model', None)
        if model:
            out.append(('dcurve', model))
    return out


def _tab_fields(element, curve, model):
    fields = {code: element.fields[code] for code in _CURVE_FIELDS[curve] if code in element.fields}
    return fields, model.get_data_fields()


def _study_fields(code):
    """The fields of an element type that a study follows without a new analysis"""
    return STUDY_FIELDS if code in constants.PROTECTION_ELEMENT_CODES else ('dcurve',)


def _without_study_fields(model):
    codes = _study_fields(model.get('code'))
    return dict(model, fields={code: value for code, value in model.get('fields', {}).items() if code not in codes})


def _same_network(before, after):
    """Whether two snapshots differ at most in curves and ratings (the element
    voltages are then equal; unchanged elements are shared objects)"""
    if before is after:
        return True
    if len(before.sheets) != len(after.sheets):
        return False
    for sheet_before, sheet_after in zip(before.sheets, after.sheets):
        if len(sheet_before.elements) != len(sheet_after.elements):
            return False
        for (uid_before, model_before), (uid_after, model_after) in zip(sheet_before.elements, sheet_after.elements):
            if uid_before != uid_after:
                return False
            if model_before is not model_after and \
                    _without_study_fields(model_before) != _without_study_fields(model_after):
                return False
    return True


def _snapshot_voltages(session):
    """``{uid: (voltage, voltage for curves)}`` of the committed state, or None when the network
    model cannot be built. Cached per session while only curve parameters
    change, so that redrawing after a parameter change stays fast."""
    snapshot = session.snapshot
    cached = _VOLTAGE_CACHE.get(session)
    if cached is not None and _same_network(cached[0], snapshot):
        _VOLTAGE_CACHE[session] = (snapshot, cached[1])
        return cached[1]
    try:
        project = document.new_project_from(snapshot, session.project_factory())
        refresh_voltages(project)
        voltages = {element.uid: (element_voltage(element), curves_voltage(element)) for drawing_model in project.drawing_models
                    for element in drawing_model.elements if getattr(element, 'uid', None)}
    except Exception:
        # The legacy view failed here; show the curves unscaled instead
        log.warning('protection - coordination - element voltages not found; curves not scaled', exc_info=True)
        voltages = None
    _VOLTAGE_CACHE[session] = (snapshot, voltages)
    return voltages


def _voltages(ctx, elements):
    """Voltages of ``elements`` for scaling the coordination curves to one
    voltage base. Analysis runs on detached copies, so the live elements carry
    no voltages and they are worked out on a copy of the committed state.

    Returns the list of voltages and that of :func:`curves_voltage`, or None for both."""
    codes = constants.CURVE_ELEMENT_CODES
    if not any(element.code in codes for element in elements):
        return None, None
    voltages = _snapshot_voltages(ctx.session)
    if voltages is None:
        return None, None
    found = [voltages.get(element.uid, (0, 0)) for element in elements]
    return [pair[0] for pair in found], [pair[1] for pair in found]


def _completed(state):
    """True if an analysis has results, of this or an earlier revision"""
    return state is not None and state.result is not None and state.result.completed


def _current_analysis(session):
    """The analysis of the present revision, or None without one"""
    state = session.analysis
    return state if _completed(state) and state.revision == session.revision else None


def _disc_limits(session, elements):
    """``[(ref, seconds)]``: disconnection time limits of the selected lines
    and loads from the current analysis (ADR 0037); empty without results"""
    state = _current_analysis(session)
    if state is None:
        return []
    limits = []
    for element in elements:
        records = state.elements.get(getattr(element, 'uid', None)) or []
        value = next((record['value'] for record in records if record['code'] == 'disc_time_limit'), None)
        if value:
            limits.append((element.fields['ref']['value'], value))
    return limits


def _element_results(session, elements):
    """``{code: value}`` results of each element from the current analysis,
    empty where there are none. The analysis runs on a copy, so the elements
    of the project itself carry no results."""
    state = _current_analysis(session)
    if state is None:
        return [{} for _element in elements]
    return [{record['code']: record['value'] for record in state.elements.get(getattr(element, 'uid', None)) or []}
            for element in elements]


def _result_nodes(session, keys):
    """Result nodes (``N[...]`` keys of the node overlay) of the current
    analysis for the coordination view; nodes without current results are
    left out"""
    state = _current_analysis(session)
    if not keys or state is None:
        return [], []
    by_key = {node['key']: node for node in state.nodes}
    # HV share of a node's L-G fault current (C10): a property of the
    # transformer feeding it, kept by the earthing model, not a node result.
    # Read it from the analysed copy: the live project is never analysed.
    context = state.project.analysis if state.project is not None else None
    hv_factors = context.earthing.hv_side_factors if context is not None else {}
    found, out = [], []
    for key in keys:
        node = by_key.get(key)
        if node is None:
            continue
        results = {record['code']: record['value'] for record in node['results']}
        if node['gnode'] in hv_factors:
            results['lg_hv_factor'] = hv_factors[node['gnode']]
        circuit = context.network.two_wire.of_node(node['gnode']) if context is not None else None
        found.append(key)
        out.append({'ref': node['gnode'], 'results': results, 'voltage': results.get('vn_kv') or 0,
                    'curves_voltage': circuit.vn_curves_kv if circuit is not None else None})
    return found, out


def _element_label(element):
    """Name of an element in the coordination view curve list: reference and type"""
    ref = element.fields.get('ref', {}).get('value') if isinstance(element.fields, dict) else None
    return '%s (%s)' % (ref, element.name) if ref else str(element.name)


def _item_uid(item, elements, node_keys):
    if item.get('node') is not None:
        return node_keys[item['node']]
    return elements[item['element']].uid if item['element'] is not None else None


@query('protection.coordination')
def coordination(ctx, uids, base=None):
    """Coordination view of a selection (legacy order): line and ground graphs
    (items with role, element uid and curve) and one tab per curve model with
    the element's curve fields and the model parameters; ``labels`` names each
    element and node by uid (reference and type). Result node keys
    (``N[...]``) in ``uids`` add the node's short circuit currents (symmetrical
    and line to ground, minimum and maximum) from the current analysis; their
    items carry the node key as ``uid``, and ``hidden`` is true for the node
    markers other than its largest and smallest current (shown at first).
    ``base`` is the voltage (kV) the curves are referred to: one of the
    ``voltages`` of the answer, ``common`` for the one most elements have, or
    None for the highest. ``base_kv`` is the one used. ``base_curves_kv`` refers the
    currents of ``protection.study`` to it: current x ``vn_curves_kv`` / ``base_curves_kv``."""
    if base is not None and base != 'common' and (
            isinstance(base, bool) or not isinstance(base, numbers.Real) or not base > 0):
        raise invalid('Expected a voltage in kV', field='base')
    if not isinstance(uids, list) or not uids:
        raise invalid('Expected a list of identifiers', field='uids')
    keys = [uid for uid in uids if isinstance(uid, str) and uid.startswith('N[')]
    if len(set(keys)) != len(keys):
        raise invalid('Duplicate identifiers', field='uids')
    element_uids = [uid for uid in uids if uid not in keys]
    found = find_elements(ctx.project, element_uids) if element_uids else []
    elements = [entry[3] for entry in found]
    ctx.project.offer_load_profiles(elements)
    node_keys, result_nodes = _result_nodes(ctx.session, keys)
    voltages, curves_voltages = _voltages(ctx, elements)
    bases, common = voltage_bases(elements, voltages)
    # A voltage that is no longer there (elements changed) falls back to the default
    base_kv = common if base == 'common' else base if base in bases else None
    graphs = project_dataset(ctx.project, elements, voltages, result_nodes, _disc_limits(ctx.session, elements),
                             _element_results(ctx.session, elements), base_kv, curves_voltages)
    for graph in graphs.values():
        # Damage, limit and node items are shared by both graphs: copy them
        graph['items'] = [dict({'role': item['role'], 'curve': item['curve'], 'model': item['model'],
                                'uid': _item_uid(item, elements, node_keys)},
                               **{key: item[key] for key in ('hidden', 'symbol') if item.get(key)})
                          for item in graph['items']]
    tabs = []
    for element in elements:
        for curve, model in _curve_models(element):
            fields, parameters = _tab_fields(element, curve, model)
            tabs.append({'uid': element.uid, 'curve': curve, 'title': model.title,
                         'element': {'fields': fields_schema(fields), 'values': field_values(fields)},
                         'parameters': {'fields': fields_schema(parameters), 'values': field_values(parameters)}})
    labels = {element.uid: _element_label(element) for element in elements}
    labels.update({key: 'Node %s' % node['ref'] for key, node in zip(node_keys, result_nodes)})
    base_kv = base_kv or max(bases, default=None)
    base_curves_kv = base_curves_voltage(elements, base_kv, voltages, curves_voltages)
    return json_safe({'graphs': graphs, 'tabs': tabs, 'labels': labels, 'voltages': bases,
                      'base_kv': base_kv, 'base_curves_kv': base_curves_kv})


def _curve_edits(before, after):
    """The uids of the elements whose curves were edited between two
    snapshots, or None if anything else differs"""
    if before is after:
        return []
    if (soil_couplings(before) != soil_couplings(after)
            or any(getattr(before, name) != getattr(after, name)
                   for name in ('fields', 'loadprofiles', 'earth_networks', 'earth_links'))):
        return None
    if len(before.sheets) != len(after.sheets):
        return None
    edited = []
    for sheet_before, sheet_after in zip(before.sheets, after.sheets):
        if [uid for uid, _model in sheet_before.elements] != [uid for uid, _model in sheet_after.elements]:
            return None
        for (uid, model_before), (_uid, model_after) in zip(sheet_before.elements, sheet_after.elements):
            if model_before is not model_after and model_before != model_after:
                if _without_study_fields(model_before) != _without_study_fields(model_after):
                    return None
                edited.append(uid)
    return edited


def _with_current_curves(analysed, live):
    """A copy of an analysed element with the curves and ratings of the live
    one; neither is changed"""
    element = copy.copy(analysed)
    codes = _study_fields(analysed.code)
    element.fields = dict(analysed.fields, **{code: copy.deepcopy(live.fields[code])
                                              for code in codes if code in live.fields})
    for attribute in _MODEL_ATTRIBUTES.values():
        model = getattr(live, attribute, None)
        if hasattr(analysed, attribute):
            setattr(element, attribute, model.get_evaluated(live.fields) if model is not None else None)
    return element


@query('protection.study')
def study(ctx, uids):
    """Checks between the selected elements (ADR 0075): selectivity of devices,
    also for earth faults (ADR 0076), protection of lines, transformers and
    motors, and inrush and starting.

    ``state`` says what they stand on: ``current`` (the analysis), ``edited``
    (the fault currents of the analysis with curves edited since), ``stale``
    (something else changed) or ``none`` (no analysis). In the last two cases
    there are no checks. ``ranges`` has the fault currents each device meets.
    Each check has its ``status`` (as in the rules check), the graphs it uses
    (``panels``), its ``verdict`` and ``reasons`` in words, and its ``strips``: how the status changes with the fault
    current, and values to read (``readout``). ``levels`` gives the currents
    over which a limit of the let-through graphs is used. Currents are at the
    voltage ``vn_kv`` of the lower element. ``vn_curves_kv`` refers them to the
    voltage of the curves, see ``protection.coordination``. ``refs`` names the elements."""
    if not isinstance(uids, list) or not uids or not all(isinstance(uid, str) for uid in uids):
        raise invalid('Expected a list of identifiers', field='uids')
    live = {entry[3].uid: entry[3] for entry in find_elements(ctx.project, uids)}
    refs = {uid: element.fields.get('ref', {}).get('value') or element.name for uid, element in live.items()}
    state = ctx.session.analysis
    empty = {'ranges': [], 'checks': [], 'refs': refs}
    if not _completed(state) or state.project is None or state.project.analysis is None:
        return dict(empty, state='none')
    edited = [] if state.revision == ctx.session.revision else _curve_edits(state.snapshot, ctx.session.snapshot)
    if edited is None:
        return dict(empty, state='stale')
    # Step 1: the analysed elements, with the curves edited since in copies
    context = state.project.analysis
    uid_to_key = {uid: ekey for ekey, uid in state.key_to_uid.items() if ekey in context.network.base_elements}
    if edited:
        everywhere = {entry[3].uid: entry[3] for entry in find_elements(ctx.project, edited)}
        context = with_curves(context, {
            uid_to_key[uid]: _with_current_curves(context.network.base_elements[uid_to_key[uid]], element)
            for uid, element in everywhere.items() if uid in uid_to_key})
    # Step 2: the checks, with identifiers in place of the element keys
    settings = state.project.get_project_fields(full=True)
    result = coordination_study(context, [uid_to_key[uid] for uid in live if uid in uid_to_key],
                                settings['Simulation'], settings['Rules Check'])
    for item in result['ranges']:
        item['uid'] = state.key_to_uid[item.pop('ekey')]
    for check in result['checks']:
        for level in check['levels']:
            level['uid'] = state.key_to_uid[level.pop('ekey')]
        check['device'], check['element'] = (state.key_to_uid[check[side]] for side in ('device', 'element'))
    return json_safe(dict(result, state='edited' if edited else 'current', refs=refs))


@query('protection.path')
def path(ctx, uid):
    """The elements to study together with an element (ADR 0075): the devices
    above that clear a fault on it, the next device below, and the lines,
    transformers and motors between them, from the supply down, as ``uids``"""
    _page, _index, _drawing_model, element = find_element(ctx.project, uid)
    if element.code not in STUDY_ELEMENT_CODES:
        raise validation('Select a protection device, line, transformer or motor', field='uid')
    # Step 1: the network, from the analysis if it is current, else built from
    # the committed state on a copy
    state = ctx.session.analysis
    context = state.project.analysis if state is not None and state.project is not None else None
    if context is not None and state.revision == ctx.session.revision:
        network, selectivity, keys = context.network, context.selectivity, state.key_to_uid
    else:
        project = document.new_project_from(ctx.session.snapshot, ctx.session.project_factory())
        try:
            project.setup_base_model(add_node_elements=False)
        except Exception:
            log.warning('protection - path - network model not built', exc_info=True)
            raise validation('The network cannot be followed. Run the diagnostics to see why', field='uid') from None
        network, selectivity, keys = project.networkmodel, None, key_to_uid(project)
    # Step 2: the path
    ekey = next((ekey for ekey, found in keys.items() if found == uid and ekey in network.base_elements), None)
    if ekey is None:
        raise validation('The element is not connected', field='uid')
    return {'uids': [keys[key] for key in protection_path(network, ekey, selectivity)]}


@query('protection.curve_field')
def curve_field(ctx, uid, curve):
    """A curve field of the properties pane (legacy data field view): the
    stored curve, its parameter fields (``hidden``: the fields that a choice
    hides), whether a data file may replace it and, for the line protection curve, its short-circuit data
    (``let_through``: rows of facts and let-through graphs, or null)"""
    page, index, drawing_model, element = find_element(ctx.project, uid)
    require_choice(curve, CURVES, 'curve')
    field = element.fields.get(curve)
    if field is None:
        raise validation('Element has no %s field' % curve, field='curve')
    value = field['value']
    parameters = get_fields_from_params(value['parameters']) if isinstance(value, dict) and \
        value.get('parameters') else {}
    # Short-circuit data of the line protection curve (ADR 0059), at the grid
    # frequency and the system voltage of the last analysis when there is one
    let_through = None
    if curve == 'pcurve_l':
        frequency_hz = ctx.project.get_project_fields(page='Simulation')['grid_frequency']['value']
        let_through = let_through_view(element, element_voltage(element) or None, frequency_hz)
    # The dialog leaves these out as soon as the choice is made, before it is applied
    hidden = [{'code': code, 'value': choice, 'fields': [key for key, default in defaults.items() if default is None]}
              for code, parameter in parameters.items()
              for choice, defaults in parameter['alter_values_dict'].items()]
    return json_safe({'uid': uid, 'curve': curve, 'caption': field['caption'], 'value': value,
                      'parameters': {'fields': fields_schema(parameters), 'values': field_values(parameters),
                                     'hidden': hidden},
                      'loadable': bool(field.get('status_enable', True)) and not field.get('status_inactivate', False),
                      'let_through': let_through})


@query('protection.export_settings')
def export_settings(ctx, uids, path):
    """Write the coordination fields and parameters of a selection to a
    spreadsheet (legacy *Export settings*); ``written`` is false when there is
    nothing to save"""
    import pandas as pd
    from gelectrical.reports.tables import params_to_table
    path = require_path(path)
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
    entry). ``source`` only chooses the label: ``coordination`` that of the coordination
    view, ``properties`` that of a field changed in the properties pane."""
    page, index, drawing_model, element = find_element(ctx.project, uid)
    require_choice(curve, CURVES, 'curve')
    require_choice(source, ('coordination', 'properties'), 'source')
    require_values(parameters, 'parameters')
    value = element.fields.get(curve, {}).get('value')
    if not isinstance(value, dict) or 'parameters' not in value:
        raise validation('Element has no %s parameters' % curve, field='curve')
    data_new = copy.deepcopy(value)
    fields = get_fields_from_params(data_new['parameters'])
    # A parameter that changes the structure of the curve sets its dependent ones to their defaults. So these
    # come first, and the result does not depend on the order of ``parameters``
    structure = [code for code in parameters if fields.get(code, {}).get('alter_structure')]
    for code in structure + [code for code in parameters if code not in structure]:
        new_value = validate_field_value(fields, code, parameters[code], 'parameters')
        changed = new_value != fields[code]['value']
        fields[code]['value'] = new_value
        # The stored choice made again keeps the parameters that belong to it
        if changed and fields[code].get('alter_structure'):
            apply_alter_values(fields, code)
    update_params_from_fields(data_new['parameters'], fields)
    setter = get_undoable_set_field(ctx.session.stack, None, element)
    setter(curve, data_new)
    ctx.label = (field_label(curve, [element]) if source == 'properties'
                 else 'Update protection parameters - ' + element.name)
    return {'uid': uid, 'curve': curve}


@command('protection.load_curve_file')
def load_curve_file(ctx, uid, curve, path):
    """Load a protection or damage curve from a JSON data file into an editable
    curve field (legacy *Load data from file*; the data is checked, never run)"""
    page, index, drawing_model, element = find_element(ctx.project, uid)
    require_choice(curve, CURVES, 'curve')
    field = element.fields.get(curve)
    if field is None or not field.get('status_enable', True) or field.get('status_inactivate', False):
        raise validation('Field %r is not editable' % curve, field='curve')
    path = require_path(path, must_exist=True)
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
    ctx.label = field_label(curve, [element])
    return {'uid': uid, 'curve': curve}
