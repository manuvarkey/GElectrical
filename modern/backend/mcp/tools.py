# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey
#
# Tool envelope, error style, revision guards, preview, batch and ``$ref``
# labels follow GEstimator modern/backend/mcp_operations.py and
# mcp_server.py at c56c3a6e.

"""The public MCP tool contract (docs/architecture/mcp.md section 3).

Tools are intent-level adapters over the service methods of
``modern/backend/services``; no engineering rule is restated here. Each tool
is either

* **sync**: one function run on the runtime owner thread with an
  :class:`Owner` handle (service calls with ``source="mcp"``), or
* **async**: a coroutine on the listener's event loop that submits owner
  thread steps and waits for jobs between them (analysis, rules check,
  exports), so the owner thread is never blocked by a wait.

Write tools exist only in read-write access. Document writes run inside one
:meth:`Session.execute` transaction per tool call (one undo entry, one
revision, one ``changed`` event tagged ``source="mcp"``), accept
``preview`` (rolled back) and ``if_revision`` (stale writes rejected).

Every result is ``{"data", "revision", "warnings"}``; errors are
``{"code", "message", "field"?, "allowed"?, "hint"?}``.
"""

import asyncio
import os
import time

from gelectrical.core import constants
from gelectrical.core.database import load_library
from gelectrical.model.earthnetworks import NETWORK_FIELD_CODES

from .. import dto
from ..document import stored_elements
from ..protocol import ServiceError, json_safe
from ..services.common import find_element

# -- errors ---------------------------------------------------------------------

ERROR_CODES = {
    'INVALID_REQUEST': 'invalid_arguments',
    'VALIDATION_ERROR': 'validation_error',
    'NOT_FOUND': 'not_found',
    'STALE_REVISION': 'stale_revision',
    'CONFLICT': 'conflict',
    'FILE_ERROR': 'file_error',
    'JOB_ERROR': 'job_failed',
    'CANCELLED': 'cancelled',
    'BACKEND_ERROR': 'operation_failed',
}

HINTS = {
    'stale_revision': 'Call get_state for the current revision, re-read what you changed and retry.',
    'not_found': 'Check identifiers with get_drawing or get_state.',
}


class ToolError(Exception):
    def __init__(self, code, message, field=None, allowed=None, hint=None):
        super().__init__(message)
        self.detail = {'code': code, 'message': message}
        for key, value in (('field', field), ('allowed', allowed), ('hint', hint)):
            if value is not None:
                self.detail[key] = value


def error_detail(error):
    """Structured error of any exception raised by a tool"""
    if isinstance(error, ToolError):
        return dict(error.detail)
    if isinstance(error, ServiceError):
        code = ERROR_CODES.get(error.code, 'operation_failed')
        detail = {'code': code, 'message': error.message}
        if error.field:
            detail['field'] = error.field
        if code in HINTS:
            detail['hint'] = HINTS[code]
        if error.details is not None:
            detail['details'] = json_safe(error.details)
        return detail
    if isinstance(error, (TimeoutError, asyncio.TimeoutError)):
        return {'code': 'timeout', 'message': 'The application did not answer in time',
                'hint': 'The desktop may be busy; retry shortly.'}
    return {'code': 'operation_failed', 'message': 'Operation failed; see the backend log'}


def error_text(detail):
    """One line with field, allowed values and hint (many clients show only text)"""
    parts = [detail['message'].replace('\n', ' ')[:300].rstrip('.') + '.']
    if detail.get('field'):
        parts.append('Field: %s.' % detail['field'])
    allowed = detail.get('allowed')
    if allowed:
        values = [str(v) for v in allowed] if isinstance(allowed, (list, tuple)) else [str(allowed)]
        parts.append('Allowed: ' + ', '.join(values[:12]) + (', ...' if len(values) > 12 else '') + '.')
    if detail.get('hint'):
        parts.append('Hint: ' + str(detail['hint']).replace('\n', ' ')[:200])
    return ' '.join(parts)[:700]


def require(condition, message, field=None, allowed=None, hint=None):
    if not condition:
        raise ToolError('invalid_arguments', message, field=field, allowed=allowed, hint=hint)


# -- schema helpers -----------------------------------------------------------

def obj(properties=None, required=(), extra=False):
    schema = {'type': 'object', 'additionalProperties': extra}
    if properties:
        schema['properties'] = properties
    if required:
        schema['required'] = list(required)
    return schema


def arr(items, maximum=None):
    schema = {'type': 'array', 'items': items}
    if maximum:
        schema['maxItems'] = maximum
    return schema


def enum(*values):
    return {'enum': list(values)}


S = {'type': 'string'}
B = {'type': 'boolean'}
I = {'type': 'integer'}
NUM = {'type': ['number', 'string']}
ANY_OBJ = {'type': 'object'}
UIDS = arr(S, 500)
PORT = obj({'uid': S, 'port': I}, ('uid', 'port'))

READ_TIMEOUT = 30
WRITE_TIMEOUT = 110
MAX_WAIT = 100
DEFAULT_WAIT = 25

OPERATIONS = {}


def tool(name, description, properties=None, required=(), write=False, kind='sync', transaction=False,
         destructive=False, timeout=None):
    """Register a tool handler. ``transaction`` tools get ``preview`` and
    ``if_revision`` and run in one document transaction."""
    props = dict(properties or {})
    if transaction:
        props['preview'] = B
        props['if_revision'] = I
    definition = {'name': name, 'description': description, 'inputSchema': obj(props, required)}
    annotations = {'readOnlyHint': not write}
    if write:
        annotations['destructiveHint'] = destructive
    definition['annotations'] = annotations

    def decorator(func):
        OPERATIONS[name] = {'definition': definition, 'write': write, 'kind': kind, 'func': func,
                            'transaction': transaction,
                            'timeout': timeout or (WRITE_TIMEOUT if write else READ_TIMEOUT)}
        return func
    return decorator


def definitions(access):
    return [op['definition'] for op in OPERATIONS.values() if access == 'read-write' or not op['write']]


# -- owner-thread handle ------------------------------------------------------

class Owner:
    """What a sync tool sees (owner thread only)"""

    def __init__(self, runtime, server):
        self.runtime = runtime
        self.server = server
        self.warnings = []

    def call(self, method, params=None):
        return self.runtime.dispatch(method, dict(params or {}), None, 'mcp')

    @property
    def session(self):
        return self.runtime.get_session()

    @property
    def project(self):
        return self.session.project

    def revision(self):
        session = self.runtime.sessions.get(self.runtime.active) if self.runtime.active else None
        return session.revision if session is not None else None


GUIDE = (
    'GElectrical: LV/MV single-line network analysis (pandapower). Read the skill gelectrical-modelling '
    '(resources or get_state.skills) before editing.',
    'Read: get_state, describe_elements, get_drawing, get_elements, get_topology, search_library, '
    'get_results, get_messages, get_protection.',
    'Edit: edit_drawing ops (insert/set_fields/add_wire/...) in one transaction and one undo step; '
    'name new elements with ref and use "$ref" in later ops. batch groups several write tools.',
    'Elements connect where ports coincide or through wires; check get_topology after edits.',
    'Analyse: run_analysis (waits up to wait seconds, then poll get_results with job); run_rules_check; '
    'export. Save explicitly with project action=save.',
    'Earthing: get_earthing_design, edit_earthing_design, run_earthing_design; read the skill earthing-design first.',
    'Pass if_revision from the last response to protect against concurrent desktop edits; preview=true '
    'shows the change set without applying it.',
)


# -- compact views ------------------------------------------------------------

def compact_field(schema):
    out = {'code': schema['code'], 'caption': schema['caption'], 'type': schema['type']}
    if schema.get('unit'):
        out['unit'] = schema['unit']
    if schema.get('selection_list'):
        out['choices'] = schema['selection_list']
    if not (schema.get('enabled') and schema.get('editable')):
        out['readonly'] = True
    if schema.get('alter_structure'):
        out['changes_ports'] = True
    if schema.get('message'):
        out['message'] = schema['message']['text']
    return out


def compact_fields(schemas):
    return [compact_field(s) for s in schemas if s.get('type') not in ('heading', 'drawing', 'table')]


def element_ref(element):
    field = element.fields.get('ref') if hasattr(element, 'fields') else None
    return field.get('value') if isinstance(field, dict) else None


def compact_element(data, geometry):
    fields = data.get('fields', {})
    out = {'uid': data['uid'], 'code': data['code']}
    for key in ('ref', 'name'):
        if fields.get(key) not in (None, ''):
            out[key] = fields[key]
    if geometry:
        out.update({'x': data['x'], 'y': data['y'], 'orientation': data['orientation'], 'ports': data['ports']})
        if 'points' in data:
            out['points'] = data['points']
    elif data['code'] == 'element_wire':
        out['points'] = data.get('points')
    if 'children' in data:
        out['children'] = data['children']
    return out


def compact_records(records, graphs=False):
    values, units = {}, {}
    for record in records:
        if record.get('type') == 'graph' and not graphs:
            continue
        values[record['code']] = record['value']
        if record.get('unit'):
            units[record['code']] = record['unit']
    return values, units


def _session_or_none(owner):
    runtime = owner.runtime
    return runtime.sessions.get(runtime.active) if runtime.active else None


def require_session(owner):
    session = _session_or_none(owner)
    if session is None:
        raise ToolError('not_found', 'No project is open in the desktop',
                        hint='Ask the user to open or create a project.')
    return session


# -- read tools ---------------------------------------------------------------

@tool('get_state', 'Start here: guide, open project, sheets, revision, analysis, skills, access mode.')
def get_state(owner, args):
    server = owner.server
    data = {'guide': list(GUIDE), 'access': server.config.access, 'skills': server.skills.active.skills(),
            'project': None}
    session = _session_or_none(owner)
    if session is not None:
        state = session.state()
        sheets = []
        for index, drawing_model in enumerate(session.project.drawing_models):
            summary = dto.sheet_summary(drawing_model, index)
            summary['elements'] = len(stored_elements(drawing_model))
            sheets.append(summary)
        status = owner.call('analysis.status')
        data['project'] = {
            'session': session.id, 'path': state['path'],
            'name': os.path.basename(state['path']) if state['path'] else 'Untitled',
            'dirty': state['dirty'], 'revision': state['revision'], 'sheets': sheets,
            'history': {k: state['history'][k] for k in ('undo_text', 'redo_text', 'undo_count', 'redo_count')},
            'analysis': status['results'], 'jobs': status['jobs'],
            'open_projects': len(owner.runtime.sessions)}
    data['project_epoch'] = server.project_epoch(session)
    return data


@tool('describe_elements',
      'Element types. Without codes: palette list. With codes: ports and field schemas (readonly, choices, units).',
      {'codes': arr(S, 10), 'advanced': B})
def describe_elements(owner, args):
    codes = args.get('codes')
    if codes is None:
        advanced = args.get('advanced', True)
        require(isinstance(advanced, bool), 'Expected true or false', field='advanced')
        types = owner.call('catalog.element_types', {'advanced': advanced})
        return {'groups': types['groups'],
                'elements': [{'code': t['code'], 'name': t['name'], 'group': t['group'], 'ports': len(t['ports']),
                              'tooltip': _tooltip(t['tooltip'])} for t in types['types']]}
    require(isinstance(codes, list) and all(isinstance(c, str) for c in codes), 'Expected element codes',
            field='codes')
    out = []
    for code in codes:
        entry = owner.call('catalog.element_type', {'code': code})
        out.append({'code': entry['code'], 'name': entry['name'], 'tooltip': dto.plain_text(entry['tooltip']).strip(),
                    'ports': entry['ports'], 'fields': compact_fields(entry['fields'])})
    return {'elements': out}


def _tooltip(text):
    """First paragraph of a palette tooltip as plain text"""
    lines = [line.strip() for line in dto.plain_text(text or '').strip().split('\n\n')]
    return ' '.join(lines[1:2] or lines[:1]).replace('\n', ' ').strip()


def _sheet_uid(owner, sheet, field='sheet'):
    project = require_session(owner).project
    if sheet is None:
        return project.drawing_models[0].uid
    return sheet


@tool('get_drawing', 'Elements and wires of a sheet (default: first). geometry adds positions, ports and points.',
      {'sheet': S, 'geometry': B})
def get_drawing(owner, args):
    sheet = _sheet_uid(owner, args.get('sheet'))
    geometry = args.get('geometry', False)
    require(isinstance(geometry, bool), 'Expected true or false', field='geometry')
    data = owner.call('drawing.sheet', {'sheet': sheet})
    out = {'sheet': {k: data[k] for k in ('uid', 'index', 'name', 'sheet_no')},
           'elements': [compact_element(e, geometry) for e in data['elements']]}
    if geometry:
        out['sheet']['page'] = data['page']
    return out


@tool('get_elements', 'Field values (and schemas, results) of elements by uid.',
      {'uids': UIDS, 'schema': B, 'results': B}, ('uids',))
def get_elements(owner, args):
    uids = args.get('uids')
    require(isinstance(uids, list) and 0 < len(uids) <= 100, 'Give 1 to 100 element uids', field='uids')
    schema, results = bool(args.get('schema', False)), bool(args.get('results', True))
    session = require_session(owner)
    analysis = session.analysis
    out = []
    for uid in uids:
        data = owner.call('drawing.element', {'uid': uid})
        entry = compact_element(data, True)
        entry['type'] = data['name']
        entry['values'] = data['fields']
        entry['readonly'] = [code for code, state in data['field_state'].items()
                             if not (state['enabled'] and state['editable'])]
        if schema:
            entry['fields'] = compact_fields(data['field_schema'])
        entry['database'] = data.get('database', False)
        if results and analysis is not None and uid in analysis.elements:
            entry['results'], entry['result_units'] = compact_records(analysis.elements[uid])
            entry['results_stale'] = analysis.revision != session.revision
        out.append(entry)
    return {'elements': out}


@tool('get_topology', 'Electrical nodes (connected element ports), unconnected ports and earth networks.')
def get_topology(owner, args):
    project = require_session(owner).project
    nodes = owner.call('drawing.connectivity')['nodes']
    refs = {}
    for drawing_model in project.drawing_models:
        for element in stored_elements(drawing_model):
            if element.code not in constants.DISPLAY_ELEMENT_CODES:
                refs[element.uid] = element_ref(element) or element.code
    connected, unconnected = [], []
    for node in nodes:
        members = [[uid, port] for uid, port in node['members'] if uid in refs]
        if not members:
            continue
        if len(members) == 1:
            unconnected.append(members[0])
        else:
            connected.append({'key': node['key'], 'members': members})
    return {'nodes': connected, 'unconnected_ports': unconnected, 'refs': refs,
            'earth_networks': owner.call('earthnetworks.get'), 'earth_links': owner.call('earthnetworks.links'),
            'soil_couplings': owner.call('earthnetworks.couplings')}


@tool('search_library',
      'Equipment database of an element (uid) or element type (code): categories and items; '
      'category+item returns values.',
      {'uid': S, 'code': S, 'search': S, 'category': S, 'item': S, 'limit': I})
def search_library(owner, args):
    uid, code = args.get('uid'), args.get('code')
    require((uid is None) != (code is None), 'Give either uid or code', field='uid')
    category, item = args.get('category'), args.get('item')
    if uid is not None:
        if category is not None and item is not None:
            return owner.call('library.item', {'uid': uid, 'category': category, 'item': item})
        data = owner.call('library.catalogue', {'uid': uid, 'search': args.get('search', '')})
    else:
        data = _code_catalogue(owner, code, args.get('search', ''), category, item)
        if 'values' in data:
            return data
    limit = args.get('limit', 200)
    require(isinstance(limit, int) and 1 <= limit <= 1000, 'Expected 1 to 1000', field='limit')
    categories, count = [], 0
    for entry in data['categories']:
        if category is not None and entry['category'] != category:
            continue
        items = entry['items'][:max(limit - count, 0)]
        count += len(items)
        categories.append({'category': entry['category'], 'items': items,
                           'more': len(entry['items']) - len(items)})
        if count >= limit:
            break
    return {'database': data['database'], 'categories': categories}


def _code_catalogue(owner, code, search, category, item):
    """Catalogue of the database of an element type (no element needed)"""
    project = require_session(owner).project
    drawing_model = project.drawing_models[0]
    require(isinstance(code, str) and code in drawing_model.element_models, 'Unknown element type', field='code')
    element = drawing_model.element_models[code](project_settings=project.fields)
    path = getattr(element, 'database_path', None)
    if not path:
        raise ToolError('not_found', 'Element type has no equipment database', field='code')
    data = load_library(path)
    if category is not None and item is not None:
        try:
            return {'category': category, 'item': item, 'values': dict(data[category][item])}
        except KeyError:
            raise ToolError('not_found', 'Unknown database item', field='item') from None
    key = (search or '').lower()
    categories = []
    for name, items in data.items():
        names = [n for n in items if not key or key in n.lower() or key in name.lower()]
        if names:
            categories.append({'category': name, 'items': names})
    return {'database': os.path.basename(path), 'categories': categories}


def _results(owner):
    session = require_session(owner)
    if session.analysis is None:
        raise ToolError('not_found', 'No analysis results', hint='Run run_analysis first.')
    return session


@tool('get_results',
      'Analysis results: summary, element results (by uid) and node results; job returns a job state.',
      {'uids': UIDS, 'nodes': B, 'graphs': B, 'job': S})
def get_results(owner, args):
    if args.get('job') is not None:
        return {'job': owner.call('analysis.job', {'job': args['job']})}
    _results(owner)
    nodes, graphs = bool(args.get('nodes', True)), bool(args.get('graphs', False))
    data = owner.call('analysis.results', {'uids': args.get('uids'), 'nodes': nodes})
    project = owner.project
    refs = {}
    for drawing_model in project.drawing_models:
        for element in stored_elements(drawing_model):
            refs[element.uid] = element_ref(element)
    elements, units = {}, {}
    for uid, records in data['elements'].items():
        values, record_units = compact_records(records, graphs)
        elements[uid] = dict(values, ref=refs.get(uid))
        units.update(record_units)
    out = {'summary': data['summary'], 'elements': elements, 'units': units}
    if nodes:
        node_list = []
        for node in data['nodes'] or []:
            values, record_units = compact_records(node['results'], graphs)
            units.update(record_units)
            node_list.append({'key': node['key'], 'members': node['members'], 'results': values})
        out['nodes'] = node_list
    out['messages'] = {'diagnostics': len(data['diagnostics'] or []), 'rules': len(data['rules'] or [])
                       if data['rules'] is not None else None}
    return out


@tool('get_messages', 'Diagnostics and rules check messages of the last analysis (severity filter).',
      {'severity': enum('error', 'warning', 'info', 'success')})
def get_messages(owner, args):
    _results(owner)
    severity = args.get('severity')
    require(severity in (None, 'error', 'warning', 'info', 'success'), 'Unknown severity', field='severity',
            allowed=['error', 'warning', 'info'])
    data = owner.call('analysis.results', {'nodes': False})

    def pick(messages):
        return [{'category': m['category'], 'severity': m['severity'], 'text': m['text'], 'uids': m['uids'],
                 'nodes': m['nodes']} for m in messages or [] if severity is None or m['severity'] == severity]
    return {'summary': data['summary'], 'diagnostics': pick(data['diagnostics']),
            'rules': pick(data['rules']) if data['rules'] is not None else None}


@tool('get_protection', 'Evaluated protection and damage curves of elements (unscaled current-time points).',
      {'uids': UIDS}, ('uids',))
def get_protection(owner, args):
    uids = args.get('uids')
    require(isinstance(uids, list) and 0 < len(uids) <= 20, 'Give 1 to 20 element uids', field='uids')
    return {'elements': owner.call('protection.curves', {'uids': uids})}


@tool('get_earthing_design', 'Earthing layouts: without layout, the list and the electrode types; with layout uid, its '
                             'content, resistances and earth faults of the last analysis.', {'layout': S})
def get_earthing_design(owner, args):
    require_session(owner)
    if args.get('layout') is None:
        types = owner.call('earthing_design.types')
        fields = {item['type']: {'values': item['values'], 'points': item['drawn'],
                                 'fields': compact_fields(item['field_schema'])} for item in types['electrodes']}
        return dict(owner.call('earthing_design.layouts'), electrode_types=fields,
                    outline_kinds={item['kind']: item['name'] for item in types['outlines']})
    layout = owner.call('earthing_design.layout', {'layout': args['layout']})
    layout['fields'] = compact_fields(layout.pop('field_schema'))
    # The curve is for the chart, and the readings are given without their table
    measured = layout['measurements']
    layout['measurements'] = dict({k: v for k, v in measured.items() if k not in ('curve', 'ranges', 'field_schema')},
                                  fields=compact_fields(measured['field_schema']))
    # The shape is for drawing; the fields are listed with the types
    layout['electrodes'] = [{k: v for k, v in item.items() if k not in ('shape', 'field_schema')}
                            for item in layout['electrodes']]
    return dict(layout, faults=owner.call('earthing_design.faults', {'layout': args['layout']}))


# -- write tools: document transactions -----------------------------------------

DRAWING_OPS = {
    'insert': 'drawing.insert', 'set_fields': 'drawing.set_fields', 'move': 'drawing.move',
    'rotate': 'drawing.rotate', 'delete': 'drawing.delete', 'add_wire': 'drawing.add_wire',
    'edit_wire': 'drawing.edit_wire', 'assemble': 'drawing.assemble', 'ungroup': 'drawing.ungroup',
    'link_references': 'drawing.link_references', 'renumber': 'drawing.renumber',
    'add_sheet': 'drawing.add_sheet', 'remove_sheet': 'drawing.remove_sheet',
    'reorder_sheet': 'drawing.reorder_sheet', 'set_sheet_fields': 'drawing.set_sheet_fields',
}
DEFAULT_SHEET_OPS = ('insert', 'add_wire')
REF_KEYS = ('uid', 'uids', 'targets', 'sheet', 'copy_from')
MAX_OPS = 500


class Refs:
    """``ref`` labels of objects created earlier in the same tool call"""

    def __init__(self):
        self.labels = {}

    def resolve(self, value, field):
        if isinstance(value, str) and value.startswith('$'):
            if value[1:] not in self.labels:
                raise ToolError('invalid_arguments', 'Unknown ref %s' % value, field=field,
                                hint='Declare ref on an earlier op of this call.')
            return self.labels[value[1:]]
        return value

    def resolve_args(self, args, prefix):
        for key in REF_KEYS:
            if key in args:
                value = args[key]
                if isinstance(value, list):
                    args[key] = [self.resolve(v, '%s.%s' % (prefix, key)) for v in value]
                else:
                    args[key] = self.resolve(value, '%s.%s' % (prefix, key))
        for key in ('at', 'from', 'to'):
            if isinstance(args.get(key), dict) and 'uid' in args[key]:
                args[key] = dict(args[key], uid=self.resolve(args[key]['uid'], '%s.%s.uid' % (prefix, key)))

    def add(self, label, uid, field):
        if label is None:
            return
        require(isinstance(label, str) and 0 < len(label) <= 64 and not label.startswith('$'),
                'Expected a short label without $', field=field)
        require(label not in self.labels, 'Duplicate ref %s' % label, field=field)
        self.labels[label] = uid


def _port_position(owner, spec, field):
    require(isinstance(spec, dict) and 'uid' in spec and 'port' in spec, 'Expected {uid, port}', field=field)
    page, index, drawing_model, element = find_element(owner.project, spec['uid'], field + '.uid')
    ports = element.get_ports_global()
    port = spec['port']
    require(isinstance(port, int) and not isinstance(port, bool) and 0 <= port < len(ports),
            'Port out of range (element has %d ports)' % len(ports), field=field + '.port')
    return drawing_model.uid, [float(ports[port][0]), float(ports[port][1])]


def _route(a, b):
    """Orthogonal route between two points (stored as a plain wire)"""
    if a[0] == b[0] or a[1] == b[1]:
        return [a, b]
    return [a, [a[0], b[1]], b]


def _prefixed(error, prefix):
    """Error field relative to the whole tool call (applied once)"""
    if isinstance(error, ServiceError):
        if not (error.field or '').startswith(prefix):
            error.field = prefix + ('.' + error.field if error.field else '')
    elif isinstance(error, ToolError):
        field = error.detail.get('field') or ''
        if not field.startswith(prefix):
            error.detail['field'] = prefix + ('.' + field if field else '')
    return error


def apply_drawing_ops(owner, ops, refs, prefix='ops'):
    require(isinstance(ops, list) and 0 < len(ops) <= MAX_OPS, 'Give 1 to %d ops' % MAX_OPS, field=prefix)
    results = []
    for number, op in enumerate(ops):
        field = '%s[%d]' % (prefix, number)
        try:
            results.append(_drawing_op(owner, op, refs, field))
        except (ServiceError, ToolError) as error:
            raise _prefixed(error, field)
    return results


def _drawing_op(owner, op, refs, field):
    require(isinstance(op, dict), 'Expected an op object', field=field)
    args = dict(op)
    name = args.pop('op', None)
    label = args.pop('ref', None)
    require(name in DRAWING_OPS, 'Unknown op', field='op', allowed=sorted(DRAWING_OPS))
    refs.resolve_args(args, field)
    # A network field may name an earth network created earlier ("$ref")
    for key in ('values', 'fields'):
        if isinstance(args.get(key), dict):
            args[key] = {code: refs.resolve(value, '%s.%s.%s' % (field, key, code))
                         if code in NETWORK_FIELD_CODES else value for code, value in args[key].items()}
    if name in DEFAULT_SHEET_OPS and 'sheet' not in args:
        args['sheet'] = owner.project.drawing_models[0].uid
    if name == 'insert' and 'at' in args:
        args['sheet'], (args['x'], args['y']) = _port_position(owner, args.pop('at'), 'at')
    if name == 'add_wire' and ('from' in args or 'to' in args):
        require('points' not in args, 'Give points or from/to, not both', field='points')
        sheet_a, a = _port_position(owner, args.pop('from', None), 'from')
        sheet_b, b = _port_position(owner, args.pop('to', None), 'to')
        require(sheet_a == sheet_b, 'Both ports must be on one sheet', field='to')
        args['sheet'], args['points'] = sheet_a, _route(a, b)
    value = owner.call(DRAWING_OPS[name], args)['value']
    created = None
    if name == 'insert':
        created = value['uids'][0] if value.get('uids') else None
    elif name in ('assemble', 'add_sheet'):
        created = value.get('uid')
    elif name == 'add_wire':
        created = value.get('uid') or (value.get('uids') or [None])[0]
    if label is not None:
        require(created is not None, 'This op creates nothing to label', field='ref')
        refs.add(label, created, 'ref')
    entry = {'op': name}
    if created is not None:
        entry['uid'] = created
        if label is not None:
            entry['ref'] = label
    return entry


def apply_library(owner, args, refs, prefix=''):
    args = {k: v for k, v in args.items() if k not in ('preview', 'if_revision')}
    refs.resolve_args(args, prefix or 'arguments')
    require(isinstance(args.get('uid'), str), 'Expected an element uid', field='uid')
    params = {k: args[k] for k in ('uid', 'category', 'item', 'uids') if k in args}
    return owner.call('library.apply', params)['value']


def apply_load_profiles(owner, args, refs=None, prefix=''):
    current = owner.call('loadprofiles.get')
    updates, deletes = args.get('set') or {}, args.get('delete') or []
    require(isinstance(updates, dict), 'Expected {key: [title, graphs]}', field='set')
    require(isinstance(deletes, list) and all(isinstance(k, str) for k in deletes), 'Expected keys', field='delete')
    require(updates or deletes, 'Give set or delete', field='set')
    profiles = dict(current)
    for key in deletes:
        if key not in profiles:
            raise ToolError('not_found', 'Unknown load profile %s' % key, field='delete',
                            allowed=sorted(profiles))
        del profiles[key]
    profiles.update(updates)
    value = owner.call('loadprofiles.set', {'profiles': profiles})['value']
    return {'profiles': sorted(value)}


def apply_earth_networks(owner, args, refs=None, prefix=''):
    """Change the earth network list: ``set`` updates listed networks (by
    uid) or adds new ones (no uid; ``ref`` labels them for "$ref" in network
    fields), ``delete`` removes networks and clears their connections.
    ``links`` {set, delete} changes the earth links between networks
    (``a`` and ``b`` may be "$ref" of a network added here)."""
    refs = refs or Refs()
    links = args.get('links')
    require(links is None or isinstance(links, dict), 'Expected {set, delete}', field='links')
    if not args.get('set') and not args.get('delete') and links:
        return {'links': _apply_earth_links(owner, links, refs)}
    updates, deletes = args.get('set') or [], args.get('delete') or []
    require(isinstance(updates, list) and all(isinstance(entry, dict) for entry in updates),
            'Expected [{uid|ref, name, r_earth, notes}]', field='set')
    require(isinstance(deletes, list) and all(isinstance(uid, str) for uid in deletes), 'Expected uids',
            field='delete')
    require(updates or deletes, 'Give set or delete', field='set')
    networks = {item['uid']: {k: item[k] for k in ('uid', 'name', 'r_earth', 'basis', 'notes')}
                for item in owner.call('earthnetworks.get')}
    for uid in deletes:
        if uid not in networks:
            raise ToolError('not_found', 'Unknown earth network %s' % uid, field='delete', allowed=sorted(networks))
        del networks[uid]
    added = []
    for number, entry in enumerate(updates):
        field = 'set[%d]' % number
        values = {k: entry[k] for k in ('name', 'r_earth', 'notes') if k in entry}
        if 'uid' in entry:
            if entry['uid'] not in networks:
                raise ToolError('not_found', 'Unknown earth network %s' % entry['uid'], field=field + '.uid',
                                allowed=sorted(networks), hint='Leave uid out to add a network.')
            networks[entry['uid']].update(values)
        else:
            require('name' in values, 'A new earth network needs a name', field=field + '.name')
            added.append((entry.get('ref'), field,
                          dict({'r_earth': constants.EARTH_ELECTRODE_DEFAULT_OHM, 'notes': ''}, **values)))
    items = list(networks.values()) + [values for _ref, _field, values in added]
    result = owner.call('earthnetworks.set', {'networks': items})['value']
    new_uids = [item['uid'] for item in result if item['uid'] not in networks]
    created = {}
    for (label, field, _values), uid in zip(added, new_uids):
        refs.add(label, uid, field + '.ref')
        if label is not None:
            created[label] = uid
    if links:
        return {'networks': result, 'created': created, 'links': _apply_earth_links(owner, links, refs)}
    return {'networks': result, 'created': created}


def _apply_earth_links(owner, args, refs):
    """Change the earth links: ``set`` updates listed links (by uid) or adds
    new ones, ``delete`` removes links (by uid)"""
    updates, deletes = args.get('set') or [], args.get('delete') or []
    require(isinstance(updates, list) and all(isinstance(entry, dict) for entry in updates),
            'Expected [{uid?, a, b, r_ohm, x_ohm, name, notes}]', field='links.set')
    require(isinstance(deletes, list) and all(isinstance(uid, str) for uid in deletes), 'Expected uids',
            field='links.delete')
    require(updates or deletes, 'Give set or delete', field='links.set')
    links = {item['uid']: dict(item) for item in owner.call('earthnetworks.links')}
    for uid in deletes:
        if uid not in links:
            raise ToolError('not_found', 'Unknown earth link %s' % uid, field='links.delete', allowed=sorted(links))
        del links[uid]
    added = []
    for number, entry in enumerate(updates):
        field = 'links.set[%d]' % number
        values = {k: entry[k] for k in ('name', 'a', 'b', 'r_ohm', 'x_ohm', 'notes') if k in entry}
        for key in ('a', 'b'):
            if key in values:
                values[key] = refs.resolve(values[key], '%s.%s' % (field, key))
        if 'uid' in entry:
            if entry['uid'] not in links:
                raise ToolError('not_found', 'Unknown earth link %s' % entry['uid'], field=field + '.uid',
                                allowed=sorted(links), hint='Leave uid out to add a link.')
            links[entry['uid']].update(values)
        else:
            require('a' in values and 'b' in values, 'A new earth link needs networks a and b', field=field)
            added.append(values)
    networks = owner.call('earthnetworks.get')
    items = [{k: item[k] for k in ('uid', 'name', 'r_earth', 'basis', 'notes')} for item in networks]
    owner.call('earthnetworks.set', {'networks': items, 'links': list(links.values()) + added})
    return owner.call('earthnetworks.links')


def apply_project_settings(owner, args, refs=None, prefix=''):
    values = args.get('values')
    require(isinstance(values, dict) and values, 'Expected {page: {code: value}}', field='values')
    owner.call('project.set_settings', {'values': values})
    return {'updated': {page: sorted(fields) for page, fields in values.items()}}


def transaction(owner, args, tool_label, func):
    """Run ``func()`` as one command of the active document"""
    preview = args.get('preview', False)
    if_revision = args.get('if_revision')
    require(isinstance(preview, bool), 'Expected true or false', field='preview')
    require(if_revision is None or (isinstance(if_revision, int) and not isinstance(if_revision, bool)),
            'Expected the revision number', field='if_revision')
    session = require_session(owner)

    def label(texts):
        return 'AI: ' + (texts[0] if len(texts) == 1 else tool_label)

    result = session.execute(func, label=label, preview=preview, if_revision=if_revision, source='mcp')
    data = {'result': result.value, 'changes': result.changes, 'preview': preview}
    if result.label:
        data['undo_label'] = result.label
    if not result.changes and not preview:
        owner.warnings.append('Nothing changed')
    return data


DRAWING_OP_SCHEMA = obj({
    'op': enum(*sorted(DRAWING_OPS)), 'ref': S, 'sheet': S, 'code': S, 'x': {'type': 'number'},
    'y': {'type': 'number'}, 'at': PORT, 'orientation': enum('vertical', 'horizontal'), 'attachment_port': I,
    'fields': ANY_OBJ, 'uid': S, 'uids': UIDS, 'values': ANY_OBJ, 'dx': {'type': 'number'},
    'dy': {'type': 'number'}, 'points': arr(arr({'type': 'number'}, 2), 1000), 'from': PORT, 'to': PORT,
    'targets': UIDS, 'copy_titles': B, 'mode': enum('All', 'New elements only', 'Selected elements only'),
    'copy_from': S, 'index': I}, ('op',))


@tool('edit_drawing',
      'Drawing ops in one undo step. insert{code,x,y|at{uid,port},fields,orientation,attachment_port}, '
      'set_fields{uids,values}, add_wire{points|from,to}, move{uids,dx,dy}, rotate, delete, edit_wire, '
      'assemble, ungroup, link_references, renumber, add_sheet, remove_sheet, reorder_sheet, set_sheet_fields. '
      'ref names a created object; "$ref" uses it.',
      {'ops': arr(DRAWING_OP_SCHEMA, MAX_OPS)}, ('ops',), write=True, transaction=True, destructive=True)
def edit_drawing(owner, args):
    refs = Refs()
    ops = args.get('ops')
    return transaction(owner, args, 'Edit drawing (%d operations)' % (len(ops) if isinstance(ops, list) else 0),
                       lambda: {'ops': apply_drawing_ops(owner, ops, refs)})


@tool('apply_library_item', 'Copy equipment database values (search_library) into an element or same-type uids.',
      {'uid': S, 'category': S, 'item': S, 'uids': UIDS}, ('uid', 'category', 'item'), write=True,
      transaction=True)
def apply_library_item(owner, args):
    return transaction(owner, args, 'Update data from database', lambda: apply_library(owner, args, Refs()))


@tool('edit_load_profiles', 'Create, replace (set {key: [title, [{mode,title,xval,yval}]]}) or delete load profiles.',
      {'set': ANY_OBJ, 'delete': arr(S, 100)}, write=True, transaction=True)
def edit_load_profiles(owner, args):
    return transaction(owner, args, 'Update load profiles', lambda: apply_load_profiles(owner, args))


EARTHING_OPS = ('add_layout', 'remove_layout', 'set_layout', 'set_measurements', 'use_measurements', 'use_fault', 'add_network',
                'remove_network', 'add', 'set', 'delete', 'move', 'copy')


def apply_earthing_design(owner, args, refs, prefix=''):
    """Ops on earthing layouts: each is the command ``earthing_design.<op>`` with its arguments"""
    ops = args.get('ops')
    require(isinstance(ops, list) and 0 < len(ops) <= MAX_OPS, 'Give 1 to %d ops' % MAX_OPS, field='ops')
    results = []
    for number, op in enumerate(ops):
        field = 'ops[%d]' % number
        try:
            results.append(_earthing_op(owner, op, refs, field))
        except (ServiceError, ToolError) as error:
            raise _prefixed(error, field)
    return results


def _earthing_op(owner, op, refs, field):
    require(isinstance(op, dict) and op.get('op') in EARTHING_OPS, 'Unknown op', field=field + '.op',
            allowed=list(EARTHING_OPS))
    params = {k: v for k, v in op.items() if k not in ('op', 'ref')}
    # Step 1: "$ref" of layouts, earth networks, electrodes and outlines made earlier
    for key in ('layout', 'copy_from', 'network'):
        if key in params:
            params[key] = refs.resolve(params[key], '%s.%s' % (field, key))
    if isinstance(params.get('uids'), list):
        params['uids'] = [refs.resolve(uid, field + '.uids') for uid in params['uids']]
    if isinstance(params.get('currents'), dict):
        params['currents'] = {refs.resolve(uid, field + '.currents'): v for uid, v in params['currents'].items()}
    if isinstance(params.get('changes'), dict) and 'network' in params['changes']:
        params['changes'] = dict(params['changes'], network=refs.resolve(params['changes']['network'],
                                                                         field + '.changes.network'))
    labels = []
    for key in ('electrodes', 'outlines'):
        records = params.get(key)
        if isinstance(records, list) and all(isinstance(record, dict) for record in records):
            labels += [(record.get('ref'), '%s.%s[%d].ref' % (field, key, k)) for k, record in enumerate(records)]
            params[key] = [{k: refs.resolve(v, '%s.%s.network' % (field, key)) if k == 'network' else v
                            for k, v in record.items() if k != 'ref'} for record in records]
    # Step 2: the command, and the labels of what it made
    value = owner.call('earthing_design.' + op['op'], params)['value']
    if op['op'] == 'add_layout':
        refs.add(op.get('ref'), value, field + '.ref')
    elif op['op'] == 'add':
        for (label, place), uid in zip(labels, value):
            refs.add(label, uid, place)
    return value


@tool('edit_earthing_design',
      'Earthing layout ops in one undo step: add_layout{name,ref}, remove_layout, '
      'set_layout{values,currents:{network:A}}, set_measurements{values,readings:[{use,spacing,resistance}]}, '
      'use_measurements, use_fault{node}, add_network{network}, remove_network, add{electrodes:[{type,network,values,points,ref}],'
      'outlines:[{kind,name,network,isolated,points}]}, set{uids,changes}, delete{uids}, move, copy{uids,dx,dy,network}. '
      'Metres; all but add_layout take layout.',
      {'ops': arr({'type': 'object', 'properties': {'op': enum(*EARTHING_OPS)}, 'required': ['op']}, MAX_OPS)},
      ('ops',), write=True, transaction=True, destructive=True)
def edit_earthing_design(owner, args):
    ops = args.get('ops')
    count = len(ops) if isinstance(ops, list) else 0
    return transaction(owner, args, 'Edit earthing layout (%d operations)' % count,
                       lambda: {'ops': apply_earthing_design(owner, args, Refs())})


BATCH_TOOLS = {
    'edit_drawing': lambda owner, args, refs, prefix: {'ops': apply_drawing_ops(owner, args.get('ops'), refs,
                                                                                prefix + '.ops')},
    'apply_library_item': apply_library,
    'edit_load_profiles': apply_load_profiles,
    'edit_earth_networks': apply_earth_networks,
    'edit_earthing_design': apply_earthing_design,
    'set_project_settings': apply_project_settings,
}


@tool('batch', 'Several writes in one transaction and one undo step; refs are shared. '
               'tools: edit_drawing, apply_library_item, edit_load_profiles, edit_earthing_design, set_project_settings{values}, '
               'edit_earth_networks{set,delete,links{set,delete}}.',
      {'ops': arr(obj({'tool': enum(*BATCH_TOOLS), 'arguments': ANY_OBJ}, ('tool', 'arguments')), 50)},
      ('ops',), write=True, transaction=True, destructive=True)
def batch(owner, args):
    ops = args.get('ops')
    require(isinstance(ops, list) and 0 < len(ops) <= 50, 'Give 1 to 50 ops', field='ops')
    refs = Refs()

    def run():
        results = []
        for number, op in enumerate(ops):
            prefix = 'ops[%d]' % number
            require(isinstance(op, dict) and op.get('tool') in BATCH_TOOLS, 'Unknown tool', field=prefix + '.tool',
                    allowed=sorted(BATCH_TOOLS))
            arguments = op.get('arguments')
            require(isinstance(arguments, dict), 'Expected arguments', field=prefix + '.arguments')
            try:
                results.append(BATCH_TOOLS[op['tool']](owner, arguments, refs, prefix + '.arguments'))
            except (ServiceError, ToolError) as error:
                raise _prefixed(error, prefix + '.arguments')
        return results
    return transaction(owner, args, 'Batch (%d tools)' % len(ops), run)


# -- write tools: project, history ----------------------------------------------

def _absolute_path(path, field='path'):
    require(isinstance(path, str) and path and '\x00' not in path and len(path) <= 4096, 'Expected a path',
            field=field)
    require(os.path.isabs(path), 'Use an absolute path', field=field)
    return os.path.normpath(path)


def _check_overwrite(path, overwrite, field='path'):
    if os.path.exists(path) and overwrite is not True:
        raise ToolError('conflict', 'File exists: %s' % path, field=field,
                        hint='Ask the user, then pass overwrite=true to replace it.')


@tool('project', 'new | open | save | save_as | set_settings{values:{page:{code:value}}} of the open project.',
      {'action': enum('new', 'open', 'save', 'save_as', 'set_settings'), 'path': S, 'values': ANY_OBJ,
       'overwrite': B, 'discard_changes': B}, ('action',), write=True, transaction=True, destructive=True)
def project_tool(owner, args):
    action = args.get('action')
    actions = ('new', 'open', 'save', 'save_as', 'set_settings')
    require(action in actions, 'Unknown action', field='action', allowed=list(actions))
    if action == 'set_settings':
        return transaction(owner, args, 'Update project settings', lambda: apply_project_settings(owner, args))
    require(not args.get('preview'), 'preview applies to set_settings only', field='preview')
    session = require_session(owner)
    session.check_revision(args.get('if_revision'))
    opened = {}
    if action in ('new', 'open') and session.dirty and args.get('discard_changes') is not True:
        raise ToolError('conflict', 'The project has unsaved changes', field='discard_changes',
                        hint='Save first, or ask the user and pass discard_changes=true.')
    if action == 'new':
        owner.call('project.new')
    elif action == 'open':
        path = _absolute_path(args.get('path'))
        require(path.endswith('.gepro'), 'Expected a .gepro file', field='path')
        opened = {'warning': owner.call('project.open', {'path': path})['warning']}
    elif action == 'save':
        owner.call('project.save')
    else:
        path = _absolute_path(args.get('path'))
        if not path.endswith('.gepro'):
            path += '.gepro'
        _check_overwrite(path, args.get('overwrite'))
        owner.call('project.save_as', {'path': path})
    state = session.state()
    return {'path': state['path'], 'dirty': state['dirty'], 'revision': state['revision'],
            'sheets': state['sheets'], **opened}


@tool('history', 'Undo or redo the last change (desktop and AI changes share one history).',
      {'action': enum('undo', 'redo')}, ('action',), write=True)
def history_tool(owner, args):
    action = args.get('action')
    require(action in ('undo', 'redo'), 'Unknown action', field='action', allowed=['undo', 'redo'])
    require_session(owner)
    result = owner.call('history.' + action)
    if not result['label']:
        owner.warnings.append('Nothing to ' + action)
    return {'label': result['label'], 'changes': result['changes']}


# -- async tools: analysis, rules check, exports -------------------------------------

def _wait(args):
    wait = args.get('wait', DEFAULT_WAIT)
    require(isinstance(wait, (int, float)) and not isinstance(wait, bool) and 0 <= wait <= MAX_WAIT,
            'Expected 0 to %d seconds' % MAX_WAIT, field='wait')
    return float(wait)


def _finished_analysis(owner, job):
    job = {k: v for k, v in job.items() if k != 'result'}
    data = {'job': job}
    if job['status'] == 'finished':
        status = owner.call('analysis.status')['results']
        data['summary'] = status
        if status is not None:
            results = owner.call('analysis.results', {'nodes': False})
            data['messages'] = {
                'diagnostics': _count(results['diagnostics']),
                'rules': _count(results['rules']) if results['rules'] is not None else None}
    else:
        data['hint'] = 'Still running: call get_results with job=%s.' % job['job']
    return data


def _count(messages):
    counts = {}
    for message in messages or []:
        counts[message['severity']] = counts.get(message['severity'], 0) + 1
    return counts


@tool('run_analysis',
      'Run diagnostics, power flow and short circuit (settings: diagnostics, powerflow, pf_method, three_phase, '
      'sc_sym, sc_gf); waits up to wait s.',
      {'settings': obj({'diagnostics': B, 'powerflow': B, 'pf_method': S, 'three_phase': B, 'sc_sym': B,
                        'sc_gf': B}), 'rules_check': B, 'wait': {'type': 'number'}},
      write=True, kind='async')
async def run_analysis(server, args):
    wait = _wait(args)
    params = {'rules_check': args.get('rules_check', False)}
    if args.get('settings') is not None:
        params['settings'] = args['settings']
    started = await server.owner_call(lambda owner: owner.call('analysis.start', params))
    job = await server.wait_job(started['job'], wait)
    return await server.owner_call(lambda owner: _finished_analysis(owner, job))


@tool('run_rules_check', 'Electrical rules check on current results; waits up to wait s.',
      {'wait': {'type': 'number'}}, write=True, kind='async')
async def run_rules_check(server, args):
    wait = _wait(args)
    started = await server.owner_call(lambda owner: owner.call('analysis.rules_check'))
    job = await server.wait_job(started['job'], wait)
    return await server.owner_call(lambda owner: _finished_analysis(owner, job))


@tool('run_earthing_design',
      'Earth resistances of a layout (written to its earth networks), then the highest surface potential, touch and '
      'step voltage for its earth currents; waits up to wait s.',
      {'layout': S, 'wait': {'type': 'number'}}, ('layout',), write=True, kind='async')
async def run_earthing_design(server, args):
    deadline = time.monotonic() + _wait(args)
    layout = {'layout': args.get('layout')}

    async def finished(method, params):
        """Result of a job, or None if it needs more time"""
        started = await server.owner_call(lambda owner: owner.call(method, params))
        job = await server.wait_job(started['job'], max(0.0, deadline - time.monotonic()))
        if job['status'] in ('queued', 'running'):
            return None
        if job['status'] != 'finished':
            error = job.get('error') or {}
            raise ToolError(ERROR_CODES.get(error.get('code'), 'job_failed'),
                            error.get('message', 'The calculation was stopped'))
        return job['result']

    # Step 1: the resistances, if they are not up to date
    state = await server.owner_call(lambda owner: owner.call('earthing_design.layout', layout))
    if not (state['result'] and state['result']['current']):
        solved = await finished('earthing_design.solve', layout)
        if solved is None:
            return {'finished': False, 'hint': 'Still running: call run_earthing_design again for the results.'}
        if not solved['applied']:
            raise ToolError('conflict', 'The layout changed during the calculation', hint='Run it again.')
        state = await server.owner_call(lambda owner: owner.call('earthing_design.layout', layout))
    data = {'finished': True, 'result': state['result'], 'networks': state['networks'], 'limits': state['limits'],
            'warnings': state['warnings']}
    # Step 2: the voltages. Only their highest values, as a map has thousands of points
    if not any(state['currents'].values()):
        data['hint'] = 'Set earth currents (set_layout or use_fault) to get touch and step voltages.'
        return data
    data['voltages'] = {}
    for kind in ('potential', 'touch', 'step'):
        result = await finished('earthing_design.map', dict(layout, kind=kind))
        if result is None:
            return dict(data, finished=False, hint='Still running: call run_earthing_design again for the rest.')
        data['voltages'][kind] = {k: result[k] for k in ('max', 'at', 'limit', 'within_limit', 'everywhere')}
    return data


EXPORTS = {
    'report': ('export.report', None),
    'drawing_pdf': ('export.drawing_pdf', '.pdf'),
    'network_json': ('export.network_json', '.json'),
    'network_html': ('export.network_html', '.html'),
    'earth_html': ('export.earth_html', '.html'),
    'protection_settings': ('protection.export_settings', '.xlsx'),
}
REPORT_FILES = ('report.html', 'report.css', 'report.pdf')


def _start_export(owner, args):
    kind = args.get('kind')
    require(kind in EXPORTS, 'Unknown export', field='kind', allowed=sorted(EXPORTS))
    method, extension = EXPORTS[kind]
    require_session(owner)
    path = _absolute_path(args.get('path'))
    overwrite = args.get('overwrite')
    if kind == 'report':
        require(os.path.isdir(path), 'Folder does not exist', field='path')
        for name in REPORT_FILES:
            _check_overwrite(os.path.join(path, name), overwrite)
        return owner.call(method, {'folder': path})
    if not path.endswith(extension):
        path += extension
    _check_overwrite(path, overwrite)
    if kind == 'drawing_pdf':
        return owner.call(method, {'path': path, 'with_results': args.get('with_results', True)})
    if kind == 'protection_settings':
        uids = args.get('uids')
        require(isinstance(uids, list) and uids, 'Give the protection device uids', field='uids')
        return {'done': owner.call(method, {'uids': uids, 'path': path})}
    return owner.call(method, {'path': path})


@tool('export', 'Write report (folder), drawing_pdf, network_json, network_html, earth_html, protection_settings '
                '(uids) to absolute path; existing files need overwrite.',
      {'kind': enum(*EXPORTS), 'path': S, 'overwrite': B, 'with_results': B, 'uids': UIDS, 'wait': {'type': 'number'}},
      ('kind', 'path'), write=True, kind='async')
async def export(server, args):
    wait = _wait(args)
    started = await server.owner_call(lambda owner: _start_export(owner, args))
    if 'done' in started:
        return started['done']
    job = await server.wait_job(started['job'], wait)
    if job['status'] == 'failed':
        raise ToolError(ERROR_CODES.get((job.get('error') or {}).get('code'), 'job_failed'),
                        (job.get('error') or {}).get('message', 'Export failed'))
    return {'job': job}
