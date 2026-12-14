"""Assistant script: rebuild a project from scratch through MCP tools.

``reference_script`` reads a reference project with desktop service calls
(another session) and returns the MCP tool calls an assistant would make to
draw the same network in an empty project: one ``batch`` with the project
settings, load profiles and one ``insert`` per element (attachment port 0 at
the reference port position, field values that differ from the defaults).
"""


from gelectrical.model.earthnetworks import NETWORK_FIELD_CODES


def reference_script(runtime, path):
    runtime.call('session.create', {'session': 'reference'})
    try:
        runtime.call('project.open', {'path': path}, session='reference')
        settings = runtime.call('project.settings', session='reference')['pages']
        profiles = runtime.call('loadprofiles.get', session='reference')
        networks = runtime.call('earthnetworks.get', session='reference')
        sheets = runtime.call('drawing.sheets', session='reference')
        assert len(sheets) == 1, 'single-sheet reference projects only'
        sheet = runtime.call('drawing.sheet', {'sheet': sheets[0]['uid'], 'detail': True}, session='reference')
    finally:
        runtime.call('session.close', {'session': 'reference'})
    defaults = {}
    ops = []
    for index, element in enumerate(sheet['elements']):
        code = element['code']
        if code not in defaults:
            defaults[code] = {f['code']: f for f in runtime.call('catalog.element_type', {'code': code})['fields']}
        schema = {f['code']: f for f in element['field_schema']}
        fields, graphs = {}, {}
        for field_code, value in element['fields'].items():
            default = defaults[code].get(field_code)
            state = schema[field_code]
            if default is None or not (state['enabled'] and state['editable']) or state['type'] == 'heading':
                continue
            # Load profiles are chosen with set_fields (the list belongs to the project)
            (graphs if state['type'] in ('graph', 'data') else fields)[field_code] = value
            # Earth networks are created first; fields name them by ref
            if field_code in NETWORK_FIELD_CODES and value:
                fields[field_code] = '$net_' + value
        op = {'op': 'insert', 'code': code, 'x': element['ports'][0][0], 'y': element['ports'][0][1],
              'orientation': element['orientation'], 'fields': fields, 'ref': 'e%d' % index}
        ops.append(op)
        if graphs:
            ops.append({'op': 'set_fields', 'uids': ['$e%d' % index], 'values': graphs})
    project_values = {page: dict(data['values']) for page, data in settings.items()}
    project_values = {page: {code: value for code, value in values.items()
                             if any(f['code'] == code and f['enabled'] and f['editable'] and f['type'] != 'heading'
                                    for f in settings[page]['fields'])}
                      for page, values in project_values.items()}
    return {'settings': {page: values for page, values in project_values.items() if values},
            'profiles': profiles, 'ops': ops, 'count': len(sheet['elements']),
            'networks': [{'name': n['name'], 'r_earth': n['r_earth'], 'notes': n['notes'], 'ref': 'net_' + n['uid']}
                         for n in networks]}
