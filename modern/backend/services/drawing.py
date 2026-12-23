# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Drawing service: sheets, elements, wires, assemblies, references.

Commands call the same engine methods as the legacy drawing view, so derived
fields update exactly as today and the undo label is the legacy action's
label (recorded from the engine's ``@undoable`` call). Differences from the
legacy interaction are listed in docs/architecture/backend.md section 5
(undo label table).
"""

import copy

from gelectrical.core import constants
from gelectrical.core.fields import apply_alter_values
from gelectrical.core.undoable import get_undoable_set_field, get_undoable_set_field_multiple
from gelectrical.model import earthnetworks
from gelectrical.model.clipboard import ClipboardError
from gelectrical.model.networkmodel import NetworkModel
from gelectrical.elementmodel.element import ElementGroup
from gelectrical.elementmodel.wire import Wire
from gelectrical.symbols import scene as symbol_scene

from .. import document, dto
from ..document import stored_elements
from ..protocol import json_safe, validation, invalid, not_found
from ..registry import query, command
from .common import (sheet_index, find_element, find_elements, require_number, require_int, require_str,
                     require_bool, require_choice, require_point, require_uid, require_uid_list,
                     require_values, validate_field_value)

ORIENTATIONS = ('vertical', 'horizontal')
RENUMBER_MODES = ('All', 'New elements only', 'Selected elements only')
MAX_WIRE_POINTS = 1000


def _drawing(ctx, sheet):
    page = sheet_index(ctx.project, sheet)
    return page, ctx.project.drawing_models[page]


def _select(project, elements):
    """Engine selection (selection order = list order) for engine methods
    that act on the selection; selection is not document state"""
    project.de_select_all()
    for drawing_model in project.drawing_models:
        drawing_model.selected_ports = []
    for element in elements:
        element.set_selection(True)


def _new_uids(project, drawing_model, count_before):
    document.ensure_uids(project)
    return [e.uid for e in stored_elements(drawing_model)[count_before:]]


def node_identities(project, networkmodel=None):
    """Connectivity of a document: one entry per electrical node (keyed by
    global node number) with its members ``[uid, port]`` and the drawing
    positions of its ports. Node keys ``N[uid:port|...]`` are stable across
    edits that do not change the node. Uses ``networkmodel`` when given
    (analysis copies), otherwise builds one without touching the project."""
    if networkmodel is None:
        networkmodel = NetworkModel(project)
        networkmodel.setup_base_elements()
        networkmodel.setup_global_nodes()
    members = {}
    for p0, gnode in networkmodel.node_mapping.items():
        code, _sep, port = p0.rpartition(':')
        try:
            page, index = (int(v) for v in code.strip('()').split(','))
            uid = project.drawing_models[page].elements[index].uid
        except (ValueError, IndexError, AttributeError):
            continue
        members.setdefault(gnode, []).append([uid, port])
    nodes = {}
    for gnode in sorted(networkmodel.global_nodes):
        entry = sorted(members.get(gnode, []))
        positions = []
        for port in sorted(networkmodel.port_mapping_inverted.get(gnode, ()), key=str):
            if len(port) == 3 and 0 <= port[0] < len(project.drawing_models):
                positions.append([project.drawing_models[port[0]].uid, port[1], port[2]])
        key = 'N[' + '|'.join('%s:%s' % (uid, port) for uid, port in entry) + ']'
        nodes[gnode] = {'key': key, 'members': entry, 'positions': positions}
    return nodes


# -- queries ------------------------------------------------------------------

@query('drawing.sheets')
def sheets(ctx):
    """Sheets in order"""
    return [dto.sheet_summary(d, i) for i, d in enumerate(ctx.project.drawing_models)]


@query('drawing.sheet')
def sheet(ctx, sheet, detail=False):
    """Sheet fields, page size and elements (``detail`` adds field schemas)"""
    require_bool(detail, 'detail')
    page, drawing_model = _drawing(ctx, sheet)
    return dto.sheet(drawing_model, page, detail)


@query('drawing.scene')
def scene(ctx, sheet, results=False):
    """Vector scene of a sheet for display: symbol paths, laid-out labels, frame and junctions
    (``results`` adds the node markers of current analysis results)"""
    require_bool(results, 'results')
    page, drawing_model = _drawing(ctx, sheet)
    ids = [element.uid for element in drawing_model.elements]
    data = symbol_scene.sheet_scene(drawing_model, ids, drawing_model.uid)
    data['stroke_widths'] = dict(symbol_scene.STROKE_WIDTHS)
    data['overlay'] = _node_overlay(ctx.session, page) if results else None
    return data


def _node_overlay(session, page):
    """Scene entries of the node display elements of the analysed copy (E09:
    they never enter the live document); ``None`` without current results"""
    state = session.analysis
    if (state is None or state.project is None or state.result is None or not state.result.completed
            or state.revision != session.revision or page >= len(state.project.drawing_models)):
        return None
    overlay = []
    for element in state.project.drawing_models[page].elements:
        if element.code not in constants.DISPLAY_ELEMENT_CODES:
            continue
        try:
            key = state.node_key(int(element.fields['ref']['value']))
        except (KeyError, TypeError, ValueError):
            continue
        overlay.append(symbol_scene.element_scene(element, key))
    return overlay


@query('drawing.element')
def element(ctx, uid):
    """One element with values, field schemas and derived field state"""
    page, index, drawing_model, element = find_element(ctx.project, uid)
    if element.code in constants.LOADPROFILE_CODES:
        element.fields['load_profile']['selection_list'] = ctx.project.loadprofiles
    uids = [e.uid for e in stored_elements(drawing_model)]
    data = dto.element(element, drawing_model.uid, uids, detail=True)
    data['field_state'] = dto.field_state(element.fields)
    return data


@query('drawing.selection')
def selection(ctx, uids):
    """Common properties of several elements of one type (legacy multiple
    selection): the first element's field schemas and values; ``mixed`` lists
    the fields whose values differ (shown as multiple values). ``common`` is
    false when the elements differ in type or include a wire."""
    found = find_elements(ctx.project, uids)
    elements = [entry[3] for entry in found]
    first = elements[0]
    if len({e.code for e in elements}) > 1 or first.code == 'element_wire':
        return {'common': False, 'code': None, 'name': None, 'uids': list(uids),
                'field_schema': [], 'fields': {}, 'mixed': []}
    for element in elements:
        if element.code in constants.LOADPROFILE_CODES:
            element.fields['load_profile']['selection_list'] = ctx.project.loadprofiles
    mixed = [code for code, field in first.fields.items()
             if any(element.fields[code]['value'] != field['value'] for element in elements[1:])]
    return json_safe({'common': True, 'code': first.code, 'name': first.name, 'uids': list(uids),
                      'field_schema': dto.fields_schema(first.fields), 'fields': dto.field_values(first.fields),
                      'mixed': mixed, 'database': bool(getattr(first, 'database_path', None))})


@query('drawing.hit_test')
def hit_test(ctx, sheet, x, y, size=None):
    """Element and port around a drawing coordinate (selection helper)"""
    page, drawing_model = _drawing(ctx, sheet)
    x, y = require_number(x, 'x'), require_number(y, 'y')
    size = constants.SELECT_PORT_RECT if size is None else require_number(size, 'size')
    port = drawing_model.get_port_around_coordinate(x, y, w=size, h=size, ignore_display_elements=True)
    _index, found = drawing_model.get_element_around_coordinate(x, y, w=size, h=size, ignore_display_elements=True)
    return {'uid': found.uid if found is not None else None, 'port': list(port) if port else None}


@query('drawing.connectivity')
def connectivity(ctx):
    """Electrical nodes as sets of (element uid, port) with port positions"""
    return {'nodes': list(node_identities(ctx.project).values())}


@query('drawing.earthing')
def earthing(ctx):
    """Earthing systems of the document from the topology only, without an
    analysis (ADR 0037).

    Returns, per element, its system, the element that sets it and its
    region; the regions (``zones``) with their sources; and the busbar
    overrides. A region is an earthing zone split at its busbar overrides."""
    from gelectrical.model.earthing import EarthingModel
    from gelectrical.model.earthingrules import override_allowed
    project = ctx.project
    networkmodel = NetworkModel(project)
    networkmodel.setup_base_elements()
    networkmodel.setup_global_nodes()
    networkmodel.build_graph_model()
    model = EarthingModel(networkmodel, project.get_project_fields(full=True))
    uid = {ekey: getattr(element, 'uid', None) for ekey, element in networkmodel.base_elements.items()}
    # Step 1: group the elements into regions. All elements of a region share
    # the same system and the same element that sets it.
    region_index = {}
    regions = []
    elements = {}
    for ekey, element in sorted(networkmodel.base_elements.items()):
        node = model.element_node(ekey)
        if (uid[ekey] is None or node is None
                or (element.code in constants.NON_ELEMENT_CODES and element.code != 'element_wire')):
            continue
        origin = model.element_origin(ekey)
        zone_index = model.node_zone.get(node)
        region = None
        if origin is not None and zone_index is not None:
            key = (zone_index, origin)
            if key not in region_index:
                region_index[key] = len(regions)
                regions.append({'zone': zone_index, 'origin': origin, 'members': []})
            region = region_index[key]
            if element.code not in (*constants.TRAFO_ELEMENT_CODES, 'element_wire') or ekey == origin:
                regions[region]['members'].append(uid[ekey])
        elements[uid[ekey]] = {'system': model.element_system(ekey),
                               'origin': uid.get(origin) if origin is not None else None,
                               'label': model.system_label(ekey), 'region': region}
    # Step 2: describe each region and its sources
    zones = []
    for index, region in enumerate(regions):
        zone = model.zones[region['zone']]
        source_keys = sorted(set(anchor.ekey for anchor in zone['anchors']))
        sources = [networkmodel.base_elements[key] for key in source_keys]
        origin = region['origin']
        override = model.overrides.get(origin)
        zones.append({'index': index, 'zone': region['zone'],
                      'system': override['system'] if override else zone['system'],
                      'conflict': zone['conflict'] and override is None,
                      'origin': uid[origin], 'origin_ref': networkmodel.base_elements[origin].fields['ref']['value'],
                      'override': override is not None, 'parent': override['parent'] if override else None,
                      'sources': [uid[key] for key in source_keys],
                      'source_refs': [source.fields['ref']['value'] for source in sources],
                      'imd_provided': any(source.fields['imd_provided']['value'] for source in sources),
                      'c_leak_uf': sum(source.fields['it_c_leak_uf']['value'] or 0 for source in sources),
                      'elements': sorted(region['members'])})
    # Step 3: busbar overrides and whether rule E-01 allows them
    overrides = []
    for ekey, override in sorted(model.overrides.items()):
        parent = override['parent']
        valid = override_allowed(override['system'], parent)
        overrides.append({'uid': uid[ekey], 'ref': networkmodel.base_elements[ekey].fields['ref']['value'],
                          'system': override['system'], 'parent': parent, 'valid': valid})
    return json_safe({'default': model.default_system, 'elements': elements, 'zones': zones,
                      'overrides': overrides})


@query('drawing.floating_scene')
def floating_scene(ctx, sheet, code=None, text=None, orientation='vertical', attachment_port=0, fields=None):
    """Scene of the element (``code``) or clipboard elements (``text``) about to be inserted, with the
    attachment port at (0, 0), as the legacy floating model (preview only; nothing changes). For ``code``,
    ``values`` and ``field_schema`` are the new element's fields (insert-time properties)"""
    page, drawing_model = _drawing(ctx, sheet)
    if (code is None) == (text is None):
        raise invalid('Give either code or text', field='code')
    require_choice(orientation, ORIENTATIONS, 'orientation')
    attachment_port = require_int(attachment_port, 'attachment_port', minimum=0)
    gid = drawing_model.gid
    try:
        if code is not None:
            elements, assembly_dict = [_new_element(drawing_model, code, fields)], None
        else:
            elements, assembly_dict = _clipboard_elements(drawing_model, text)
    finally:
        drawing_model.gid = gid   # a preview never advances the drawing's element counter
    floating = ElementGroup()
    floating.add_elements(elements, assembly_dict)
    rotatable = len(elements) == 1
    if orientation == 'horizontal' and not floating.rotate_model():
        raise validation('Only single elements can be rotated while inserting', field='orientation')
    port_count = sum(len(e.get_ports()) for e in elements)
    if attachment_port and attachment_port >= max(port_count, 1):
        raise validation('Attachment port out of range', field='attachment_port')
    for _ in range(attachment_port):
        floating.modify_attachment_port()
    ids = ['f%d' % i for i in range(len(elements))]
    return {'elements': [symbol_scene.element_scene(e, ids[i], ids) for i, e in enumerate(elements)],
            'port_count': port_count, 'rotatable': rotatable,
            'values': dto.field_values(elements[0].fields) if code is not None else None,
            'field_schema': dto.fields_schema(elements[0].fields) if code is not None else None,
            'stroke_widths': dict(symbol_scene.STROKE_WIDTHS)}


def _new_element(drawing_model, code, fields):
    """A new element of type ``code`` with optional insert-time field values"""
    require_str(code, 'code', allow_empty=False, max_length=100)
    if code not in drawing_model.element_models or code in constants.DISPLAY_ELEMENT_CODES:
        raise not_found('Unknown element type %r' % code, field='code')
    element = drawing_model.element_models[code](project_settings=drawing_model.parent.fields)
    # Network fields may name the project's earth networks at insert
    earthnetworks.refresh_network_fields([element], drawing_model.parent.earth_networks)
    if fields is not None:
        _apply_insert_fields(element, fields)
    return element


def _apply_insert_fields(element, fields):
    """Insert-time field values (B03); the symbol (ports) is updated at once so
    that the attachment port is the port the user sees, as in the legacy
    insert view where the floating model is redrawn after each edit"""
    for field_code, value in require_values(fields, 'fields').items():
        element.set_text_field_value(field_code, validate_field_value(element.fields, field_code, value, 'fields'))
        if element.fields[field_code].get('alter_structure'):
            apply_alter_values(element.fields, field_code)
    element.update_symbol()


def _clipboard_elements(drawing_model, text):
    require_str(text, 'text', allow_empty=False, max_length=1_900_000)
    try:
        elements, assembly_dict = drawing_model.elements_from_clipboard(text)
    except ClipboardError as exc:
        raise validation('No valid data in clipboard: %s' % exc, field='text') from None
    if not elements:
        raise validation('No elements in clipboard', field='text')
    return elements, assembly_dict


@query('drawing.copy')
def copy_elements(ctx, uids):
    """Clipboard text (versioned JSON) of elements of one sheet"""
    found = find_elements(ctx.project, uids, same_sheet=True)
    drawing_model = found[0][2]
    _select(ctx.project, [entry[3] for entry in found])
    try:
        text = drawing_model.get_clipboard_text()
    finally:
        ctx.project.de_select_all()
    return {'text': text}


# -- element commands ---------------------------------------------------------

def _place_floating(drawing_model, x, y, orientation, attachment_port):
    floating = drawing_model.floating_model
    if orientation == 'horizontal':
        if not floating.rotate_model():
            raise validation('Only single elements can be rotated while inserting', field='orientation')
    port_count = sum(len(e.get_ports()) for e in floating.elements)
    if attachment_port and attachment_port >= max(port_count, 1):
        raise validation('Attachment port out of range', field='attachment_port')
    for _ in range(attachment_port):
        floating.modify_attachment_port()
    port = drawing_model.get_port_around_coordinate(x, y, ignore_display_elements=True)
    if port is None:
        gx, gy = drawing_model.get_grid_point(x, y)
        floating.set_coordinates(gx, gy)
    drawing_model.make_floating_model_permenant(port)
    drawing_model.reset_floating_model()


@command('drawing.insert')
def insert(ctx, sheet, code, x, y, orientation='vertical', attachment_port=0, fields=None):
    """Insert an element; its attachment port goes to (x, y), snapped to a nearby port or the grid.
    A source starts with the neutral earthing its earthing system needs, unless ``fields`` gives one"""
    page, drawing_model = _drawing(ctx, sheet)
    require_str(code, 'code', allow_empty=False, max_length=100)
    if code not in drawing_model.element_models or code in constants.DISPLAY_ELEMENT_CODES:
        raise not_found('Unknown element type %r' % code, field='code')
    x, y = require_number(x, 'x'), require_number(y, 'y')
    require_choice(orientation, ORIENTATIONS, 'orientation')
    attachment_port = require_int(attachment_port, 'attachment_port', minimum=0)
    count = len(stored_elements(drawing_model))
    element = drawing_model.set_floating_model_from_code(code)
    # Network fields may name the project's earth networks at insert
    earthnetworks.refresh_network_fields([element], ctx.project.earth_networks)
    try:
        if fields is not None:
            _apply_insert_fields(element, fields)
            drawing_model.add_floating_model([element])   # attachment port from the updated ports
        _place_floating(drawing_model, x, y, orientation, attachment_port)
    finally:
        drawing_model.reset_floating_model()
    # The preset of the earthing system the element starts with (*Default*: the
    # project default), as when it is selected later (ADR 0047 section 4a)
    placed = drawing_model.elements[-1]
    for suffix in _earthing_systems(placed):
        ctx.project.apply_earthing_preset(placed, suffix, keep=set(fields or {}))
    return {'uids': _new_uids(ctx.project, drawing_model, count)}


@command('drawing.paste')
def paste(ctx, sheet, text, x, y, orientation='vertical', attachment_port=0):
    """Insert elements from clipboard text (validated JSON, never executed)"""
    page, drawing_model = _drawing(ctx, sheet)
    x, y = require_number(x, 'x'), require_number(y, 'y')
    require_choice(orientation, ORIENTATIONS, 'orientation')
    attachment_port = require_int(attachment_port, 'attachment_port', minimum=0)
    elements, assembly_dict = _clipboard_elements(drawing_model, text)
    count = len(stored_elements(drawing_model))
    drawing_model.add_floating_model(elements, assembly_dict)
    try:
        _place_floating(drawing_model, x, y, orientation, attachment_port)
    finally:
        drawing_model.reset_floating_model()
    return {'uids': _new_uids(ctx.project, drawing_model, count)}


@command('drawing.delete')
def delete(ctx, uids):
    """Delete elements"""
    found = find_elements(ctx.project, uids)
    by_page = {}
    for page, index, drawing_model, element in found:
        by_page.setdefault(page, []).append(index)
    for page, indices in by_page.items():
        ctx.project.drawing_models[page].delete_rows(indices)
    return {'deleted': list(uids)}


@command('drawing.move', label='Move element(s)')
def move(ctx, uids, dx, dy):
    """Move elements by (dx, dy) in place; moving an assembly moves its children"""
    found = find_elements(ctx.project, uids)
    dx, dy = require_number(dx, 'dx'), require_number(dy, 'dy')
    moved = []
    for page, index, drawing_model, element in found:
        group = [element]
        if element.code == 'element_assembly':
            group += [drawing_model.elements[i] for _p, i in element.get_children()
                      if 0 <= i < len(drawing_model.elements)]
        for item in group:
            if all(item is not other for other in moved):
                item.move(dx, dy)
                item.extents_stale = True
                moved.append(item)
    # Assembly boxes follow moved children (as the GTK view after redraw)
    for drawing_model in {id(entry[2]): entry[2] for entry in found}.values():
        for element in drawing_model.elements:
            if element.code == 'element_assembly' and element not in moved:
                children = [drawing_model.elements[i] for _p, i in element.get_children()
                            if 0 <= i < len(drawing_model.elements)]
                if any(child in moved for child in children):
                    element.set_children(element.get_children(), children)
    return {'moved': list(uids)}


@command('drawing.rotate', label='Rotate element')
def rotate(ctx, uid):
    """Toggle orientation of a placed element about its first port"""
    page, index, drawing_model, element = find_element(ctx.project, uid)
    if element.code in ('element_wire', 'element_assembly'):
        raise validation('Wires and assemblies cannot be rotated', field='uid')
    ports = element.get_ports_global()
    element.orientation = 'vertical' if element.orientation == 'horizontal' else 'horizontal'
    if ports:
        new_ports = element.get_ports_global()
        element.move(ports[0][0] - new_ports[0][0], ports[0][1] - new_ports[0][1])
    element.extents_stale = True
    return {'orientation': element.orientation}


def _set_fields_label(texts):
    # One field: the legacy label; several: one entry for all of them. An
    # earthing system preset is part of its field change, not a field.
    fields = [text for text in texts if text != PRESET_LABEL] or texts
    return fields[0] if len(fields) == 1 else 'Modify {} fields'.format(len(fields))


PRESET_LABEL = 'Earthing system preset'  # undo text of ProjectModel.apply_earthing_preset


@command('drawing.set_fields', label=_set_fields_label)
def set_fields(ctx, uids, values):
    """Set field values of one element or of several elements of one type"""
    found = find_elements(ctx.project, uids)
    require_values(values)
    elements = [entry[3] for entry in found]
    if len({e.code for e in elements}) > 1 or (len(elements) > 1 and elements[0].code == 'element_wire'):
        raise validation('Multiple elements must be of the same type', field='uids')
    for element in elements:
        if element.code in constants.LOADPROFILE_CODES:
            element.fields['load_profile']['selection_list'] = ctx.project.loadprofiles
    stack = ctx.session.stack
    # Earthing systems before the change: a newly selected system applies
    # its preset below (ADR 0047 section 4a)
    systems_before = [_earthing_systems(element) for element in elements]
    if len(elements) == 1:
        element = elements[0]
        setter = get_undoable_set_field(stack, None, element)
        for code, value in values.items():
            setter(code, validate_field_value(element.fields, code, value))
            if element.fields[code].get('alter_structure'):
                apply_alter_values(element.fields, code)
    else:
        for element in elements:
            for code, value in values.items():
                validate_field_value(element.fields, code, value)
        multiselect_fields = copy.deepcopy(elements[0].fields)
        setter = get_undoable_set_field_multiple(stack, None, elements, multiselect_fields)
        for code, value in values.items():
            setter(code, validate_field_value(elements[0].fields, code, value))
    for element, before in zip(elements, systems_before):
        for suffix, system in _earthing_systems(element).items():
            if system != before[suffix]:
                ctx.project.apply_earthing_preset(element, suffix, keep=set(values))
    return {'uids': list(uids)}


def _earthing_systems(element):
    """``{suffix: value}`` of the earthing system fields of an element"""
    return {suffix: element.fields['earthing_system' + suffix]['value'] for suffix in ('', '_mv', '_lv')
            if 'earthing_system' + suffix in element.fields}


# -- wires --------------------------------------------------------------------

def _wire_points(drawing_model, points, field='points'):
    if not isinstance(points, list) or not 2 <= len(points) <= MAX_WIRE_POINTS:
        raise invalid('Expected 2 to %d points' % MAX_WIRE_POINTS, field=field)
    snapped = []
    for point in points:
        x, y = require_point(point, field)
        port = drawing_model.get_port_around_coordinate(x, y, ignore_display_elements=True)
        snapped.append(tuple(port) if port else drawing_model.get_grid_point(x, y))
    return snapped


@command('drawing.add_wire')
def add_wire(ctx, sheet, points):
    """Add a wire; points snap to nearby ports, otherwise to the grid"""
    page, drawing_model = _drawing(ctx, sheet)
    snapped = _wire_points(drawing_model, points)
    count = len(stored_elements(drawing_model))
    drawing_model.wire_points = list(snapped[:-1])
    drawing_model.make_wire_permenant(*snapped[-1], grid_constraint=False)
    return {'uids': _new_uids(ctx.project, drawing_model, count)}


@command('drawing.edit_wire')
def edit_wire(ctx, uid, points):
    """Replace the points of a wire"""
    page, index, drawing_model, element = find_element(ctx.project, uid)
    if element.code != 'element_wire':
        raise validation('Element is not a wire', field='uid')
    wire = Wire(_wire_points(drawing_model, points))
    for code, field in element.fields.items():
        if code in wire.fields:
            wire.fields[code]['value'] = field['value']
    wire.set_gid(element.get_gid())
    wire.set_gid_assembly(element.get_gid_assembly())
    wire.uid = element.uid
    drawing_model.update_element_at_index(wire, index)
    return {'uid': uid}


# -- assemblies and references ------------------------------------------------

@command('drawing.assemble')
def assemble(ctx, uids):
    """Group elements of one sheet into an assembly (an assembly in the selection is extended)"""
    found = find_elements(ctx.project, uids, same_sheet=True)
    drawing_model = found[0][2]
    previous = {i: getattr(e, 'uid', None) for i, e in enumerate(drawing_model.elements)
                if e.code == 'element_assembly'}
    count = len(stored_elements(drawing_model))
    _select(ctx.project, [entry[3] for entry in found])
    try:
        drawing_model.add_assembly_from_selection()
    finally:
        ctx.project.de_select_all()
    # An extended assembly keeps its identifier
    for index, uid in previous.items():
        element = drawing_model.elements[index]
        if element.code == 'element_assembly' and getattr(element, 'uid', None) is None:
            element.uid = uid
            return {'uid': uid}
    return {'uid': _new_uids(ctx.project, drawing_model, count)[0]}


@command('drawing.ungroup')
def ungroup(ctx, uid):
    """Remove an assembly; its children stay"""
    page, index, drawing_model, element = find_element(ctx.project, uid)
    if element.code != 'element_assembly':
        raise validation('Element is not an assembly', field='uid')
    for _p, child in element.get_children():
        if 0 <= child < len(drawing_model.elements):
            drawing_model.elements[child].set_gid_assembly(None)
    drawing_model.delete_rows([index])
    return {'uid': uid}


@command('drawing.link_references')
def link_references(ctx, uid, targets, copy_titles=False):
    """Link a cross-reference element with reference elements on other sheets"""
    page, index, drawing_model, element = find_element(ctx.project, uid)
    if element.code not in constants.REFERENCE_CODES:
        raise validation('Select a cross reference element to link', field='uid')
    require_bool(copy_titles, 'copy_titles')
    selected = {p: [] for p in range(len(ctx.project.drawing_models))}
    for t_page, t_index, _d, target in find_elements(ctx.project, require_uid_list(targets, 'targets')):
        if target.code not in constants.REFERENCE_CODES or target is element:
            raise validation('Targets must be other cross reference elements', field='targets')
        selected[t_page].append(t_index)
    ctx.project.link_references((page, index), selected, copy_titles=copy_titles)
    return {'reference': ctx.project.drawing_models[page].elements[index].fields['ref']['value']}


@command('drawing.renumber')
def renumber(ctx, mode, uids=None):
    """Renumber element references: All, New elements only, Selected elements only"""
    require_choice(mode, RENUMBER_MODES, 'mode')
    if mode == 'Selected elements only':
        _select(ctx.project, [entry[3] for entry in find_elements(ctx.project, uids)])
    elif uids is not None:
        raise invalid('uids only apply to "Selected elements only"', field='uids')
    try:
        ctx.project.renumber_elements(mode)
    finally:
        ctx.project.de_select_all()
    return {'mode': mode}


# -- sheets -------------------------------------------------------------------

@command('drawing.add_sheet')
def add_sheet(ctx, copy_from=None):
    """Append a sheet; fields copied from ``copy_from`` (default: first sheet)"""
    project = ctx.project
    if copy_from is not None:
        project.page_no = sheet_index(project, copy_from, 'copy_from')
        project.append_page(copy_selected_sheet=True)
    else:
        project.append_page(copy_selected_sheet=False)
    document.ensure_uids(project)
    return {'uid': project.drawing_models[-1].uid}


@command('drawing.remove_sheet')
def remove_sheet(ctx, sheet):
    """Remove a sheet (not the first one, as in the legacy app)"""
    page = sheet_index(ctx.project, sheet)
    if page == 0:
        raise validation('Deleting sheet number 1 not permitted.', field='sheet')
    ctx.project.remove_page(page)
    return {'uid': sheet}


@command('drawing.reorder_sheet')
def reorder_sheet(ctx, sheet, index):
    """Move a sheet to a new position"""
    page = sheet_index(ctx.project, sheet)
    index = require_int(index, 'index', minimum=0, maximum=len(ctx.project.drawing_models) - 1)
    ctx.project.reorder_tab(page, index)
    return {'uid': sheet, 'index': index}


@command('drawing.set_sheet_fields', label='Update page fields')
def set_sheet_fields(ctx, sheet, values):
    """Set sheet fields (name, page size, title block)"""
    page, drawing_model = _drawing(ctx, sheet)
    require_values(values)
    validated = {code: validate_field_value(drawing_model.fields, code, value) for code, value in values.items()}
    for code, value in validated.items():
        drawing_model.update_page_field(code, value)
    return dto.sheet_summary(drawing_model, page)
