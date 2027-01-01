# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Earthing design (ADR 0080): layouts of earth electrodes, their earth
resistances and the touch and step voltages.

Layout, electrode and outline records are those of
:mod:`gelectrical.design.earthing.layout`, which checks every value. Every
change is one command and one undo entry. The solve and the maps are jobs;
a finished solve writes the resistances into the earth networks of the
project with one command, unless the layout was changed meanwhile."""

import base64
import copy
import math
from contextlib import contextmanager

import numpy as np

from gelectrical.design.earthing import backfill, geometry, layout as layouts, measurements as soil_measurements, permissible, \
    results, soilsection, solver, styles, voltagemaps
from gelectrical.design.registry import readable
from gelectrical.model.earthnetworks import BASIS_ENTERED, add_network as new_earth_network

from .. import dto
from ..protocol import json_safe, invalid, not_found, validation
from ..registry import command, query, session_method
from .common import require_number, require_uid, require_uid_list


@contextmanager
def _checked():
    """Layout errors as errors of the protocol"""
    try:
        yield
    except layouts.LayoutError as exc:
        raise validation(str(exc), field=exc.field, details={'errors': exc.errors} if exc.errors else None) from None


def _index(project, uid):
    require_uid(uid, 'layout')
    for index, item in enumerate(layouts.layouts(project)):
        if item['uid'] == uid:
            return index
    raise not_found('Unknown layout', field='layout')


def _layout(project, uid):
    return layouts.layouts(project)[_index(project, uid)]


def _save(ctx, items, text, earth_networks=None):
    project = ctx.project
    if not readable(project.designs, layouts.MODULE):
        raise validation('The earthing design of this project was made with a newer version of the program')
    project.modify_design(layouts.MODULE, layouts.SCHEMA, {'layouts': items}, text, earth_networks)


@contextmanager
def _edit(ctx, uid, text):
    """The layout to change; it is saved at the end"""
    items = copy.deepcopy(layouts.layouts(ctx.project))
    with _checked():
        yield items[_index(ctx.project, uid)]
    _save(ctx, items, text)


def _unlocked(project, uids):
    """Records of networks that leave a layout: they keep the last resistance,
    which the user can change again"""
    return {uid: dict(project.earth_networks[uid], basis=BASIS_ENTERED) for uid in uids if uid in project.earth_networks}


# Queries -------------------------------------------------------------------

def _shape(item):
    """What the views draw of an electrode: ``lines`` and ``plates`` of its metal, and its ``backfill`` or None"""
    return dict(geometry.display(item), backfill=backfill.display(item))


def _electrode(layout, item, ground, stored):
    """An electrode with its fields and shape. ``alone``: its resistance (Ω) as if it were the only one, with and without its
    backfill; None without backfill, or if it takes too long to work out before the calculation. ``stored``: the values of the
    calculation if it is up to date"""
    alone = stored.get(item['uid']) or solver.alone_at_once(layout, item, ground)
    return dict(item, title=layouts.electrode_name(item), shape=_shape(item), alone=alone,
                field_schema=dto.fields_schema(backfill.fields(item, ground, alone)))


def _faults(session, layout):
    """``{node key: fault}`` of the last completed analysis with a current in an earth network of the layout"""
    state = session.analysis
    if state is None or state.result is None or not state.result.completed:
        return {}
    return {fault['node']: fault for fault in state.network_faults
            if any(uid in fault['currents'] for uid in layout['networks'])}


def _fault_currents(layout, fault):
    """Earth currents of the networks of the layout for a fault"""
    return {uid: fault['currents'][uid] for uid in layout['networks'] if uid in fault['currents']}


def _fault_state(session, layout):
    """The fault that the currents are from. ``current``: the present analysis results still give the same currents, and
    the same duration where the layout uses it; None if there are no present results"""
    if layout['fault'] is None:
        return None
    state = session.analysis
    current = None
    if state is not None and state.result is not None and state.result.completed and state.revision == session.revision:
        fault = _faults(session, layout).get(layout['fault']['node'])
        current = (fault is not None and _fault_currents(layout, fault) == layout['currents']
                   and (layout['values']['fault_time_from'] == layouts.TIME_OWN
                        or fault['t_s'] == layout['fault']['t_s']))
    return dict(layout['fault'], current=current)


def _warnings(layout, ground, concrete):
    """``[{'text', 'uids'}]``: what the user should look at in the layout. ``concrete``: checks of the concrete around
    electrodes, None if the calculation is not up to date"""
    warnings = []
    copies = layouts.duplicates(layout)
    if copies:
        one = len(copies) == 1
        warnings.append({
            'text': '%s exactly on another one of the same type. The calculation counts them once, so %s no effect.'
                    % ('One electrode lies' if one else '%d electrodes lie' % len(copies),
                       'it has' if one else 'they have'), 'uids': copies})
    loose = layouts.unearthed_equipment(layout)
    if loose:
        warnings.append({
            'text': '%s not connected to an earth network. Electrical equipment must be earthed: choose what it is '
                    'connected to.' % ('One piece of equipment is' if len(loose) == 1
                                       else '%d pieces of equipment are' % len(loose)), 'uids': loose})
    found = backfill.problems(layout) + backfill.layout_warnings(layout, ground)
    if concrete is not None:
        found += backfill.left_out(layout) + backfill.concrete_warnings(layout, concrete)
    return warnings + [{'text': text[0].upper() + text[1:], 'uids': uids} for text, uids in found]


def _measurements(layout):
    """Soil measurements with their fields, the soil found from them, its curve and the messages"""
    found = soil_measurements.evaluate(layout)
    return dict(found, values=layout['measurements']['values'],
                field_schema=dto.fields_schema(soil_measurements.fields(layout, found)))


def _describe(session, project, layout):
    """Layout with its fields, shapes, networks and results for the desktop"""
    current = layouts.is_current(project, layout)
    solution = layout['solution']
    networks = []
    for uid in layout['networks']:
        record = project.earth_networks.get(uid, {})
        solved = bool(solution) and uid in solution['networks']
        networks.append({'uid': uid, 'name': record.get('name', uid), 'r_earth': record.get('r_earth'),
                         'basis': record.get('basis'),
                         'electrodes': sum(1 for item in layout['electrodes'] if item['network'] == uid),
                         'solved': solved})
    names = {item['uid']: item['name'] for item in networks}
    result = concrete = None
    if current:
        concrete = backfill.concrete(project, layout, results.electrode_currents(layout, layout['currents']) or {})
    if solution:
        density = results.densities(project, layout, layout['currents']) if current else None
        solved = solver.remembered(solution['hash']) if density else None
        peaks = results.highest_element_densities(layout, solved, layout['currents']) if solved else None
        # The shares of the electrodes are only for the results below
        result = dict({k: v for k, v in solution.items() if k not in ('electrodes', 'layers', 'alone')}, current=current,
                      voltages=results.network_voltages(layout, layout['currents']) if layout['currents'] else None,
                      check_limit=solver.CHECK_LIMIT,
                      check_ok=solution['check'] is not None and solution['check'] <= solver.CHECK_LIMIT,
                      network_results=results.network_results(layout, names),
                      electrode_results=results.electrode_results(layout, names, density, peaks, concrete)
                      if current else {}, density=density, concrete=concrete)
    with _checked():
        limits = permissible.voltages(project, layout)
    t_s, basis = layouts.fault_time(layout)
    values = dict(layout['values'], own_time=layouts.own_fault_time(layout))
    ground = layouts.soil(project, layout)
    return {'uid': layout['uid'], 'name': layout['values']['name'], 'values': layout['values'],
            'field_schema': dto.fields_schema(soilsection.fields(layout, ground, values)),
            'soil': {'rho': ground.rho, 'rho_lower': ground.rho_lower, 'layer_depth': ground.layer_depth,
                     'text': layouts.soil_text(ground)}, 'networks': networks,
            'electrodes': [_electrode(layout, item, ground, solution['alone'] if current else {})
                           for item in layout['electrodes']], 'outlines': layout['outlines'],
            'lines': layout['lines'], 'measurements': _measurements(layout),
            'currents': layouts.shown_currents(layout['currents']), 'fault': _fault_state(session, layout),
            'extent': geometry.extent(layout), 'result': result, 'limits': limits,
            'duration': {'text': layouts.time_text(t_s), 'basis': basis}, 'warnings': _warnings(layout, ground, concrete)}


@query('earthing_design.types')
def types(ctx):
    """Electrode types with their fields and default values, and the kinds of outline"""
    return json_safe({
        'electrodes': [{'type': code, 'name': kind.name, 'icon': kind.icon, 'tooltip': kind.tooltip,
                        'drawn': kind.drawn,
                        'values': {item.code: item.default for item in kind.values},
                        'field_schema': dto.fields_schema(layouts.fields_of(
                            kind.values, {item.code: item.default for item in kind.values}))}
                       for code, kind in layouts.ELECTRODE_TYPES.items()],
        'outlines': [{'kind': code, 'name': name, 'symbol': styles.SYMBOLS[code], 'hatch': styles.HATCHES[code]}
                     for code, name in layouts.OUTLINE_KINDS.items()],
        'maps': [{'kind': code, 'name': name} for code, name in voltagemaps.MAPS.items()]})


@query('earthing_design.layouts')
def list_layouts(ctx):
    """Layouts of the project in order, and the earth networks that can still be added to one"""
    project = ctx.project
    locked = layouts.locked_networks(project)
    return json_safe({
        'layouts': [{'uid': item['uid'], 'name': item['values']['name'], 'networks': item['networks'],
                     'solved': bool(item['solution']), 'current': layouts.is_current(project, item)}
                    for item in layouts.layouts(project)],
        'free_networks': [{'uid': uid, 'name': record['name'], 'r_earth': record['r_earth']}
                          for uid, record in project.earth_networks.items() if uid not in locked],
        'editable': readable(project.designs, layouts.MODULE)})


@query('earthing_design.layout')
def get_layout(ctx, layout):
    """One layout with its electrodes and their shapes, outlines, earth networks, result and limits"""
    return json_safe(_describe(ctx.session, ctx.project, _layout(ctx.project, layout)))


@query('earthing_design.faults')
def faults(ctx, layout):
    """Earth faults of the last analysis with the currents that the earth networks of the layout lead into the soil,
    the worst first: the highest earth potential rise against the permissible touch voltage for the time the fault lasts
    (``duration``, ``basis``). ``voltages`` are worked out with the resistances of the layout, so they include the effect
    of the networks on each other (None before the calculation). ``density``: highest average current density of an
    electrode ``{value, limit, ok}`` (A/m²), None if the calculation is not up to date. ``worse_density``: node of a fault
    above the limit of the current density, and further above it than the chosen fault of the layout, or None"""
    item = _layout(ctx.project, layout)
    own = item['values']['fault_time'] if item['values']['fault_time_from'] == layouts.TIME_OWN else None
    current = layouts.is_current(ctx.project, item)
    rows, margins = [], {}
    for fault in _faults(ctx.session, item).values():
        currents = _fault_currents(item, fault)
        voltages = results.network_voltages(item, currents) if item['solution'] else None
        density = results.densities(ctx.project, item, currents, own or fault['t_s']) if current else None
        rows.append({'node': fault['node'], 'name': fault['name'], 'u_kv': fault['u_kv'], 'i_k1_ka': fault['i_k1_ka'],
                     'duration': layouts.time_text(fault['t_s']), 'basis': fault['basis'],
                     'currents': layouts.shown_currents(currents), 'voltages': voltages,
                     'density': density and {key: density[key] for key in ('value', 'limit', 'ok')}})
        # Without a limit (IEEE 80, a long fault) the highest voltage decides, before all faults with one
        limit = permissible.voltages(ctx.project, item, own or fault['t_s'])['touch']
        highest = max((abs(v) for v in (voltages or rows[-1]['currents']).values()), default=0.0)
        margins[fault['node']] = (limit is not None or not highest, -highest/(limit or 1), fault['name'])
    rows.sort(key=lambda row: margins[row['node']])
    # The order is that of the touch voltage. The current density may be worse for another fault
    shares = {row['node']: math.inf if row['density']['limit'] is None else row['density']['value']/row['density']['limit']
              for row in rows if row['density']}
    worst = max(shares, key=shares.get, default=None)
    chosen = shares.get(item['fault']['node']) if item['fault'] else None
    worse = worst if chosen is not None and shares[worst] > max(1, 1.001*chosen) else None
    state = ctx.session.analysis
    return json_safe({'faults': rows, 'worse_density': worse, 'stale': bool(rows) and state.revision != ctx.session.revision})


@query('earthing_design.shape')
def shape(ctx, type, values=None):
    """Checked values and shape of an electrode that is about to be placed, at its x and y (nothing changes). An
    electrode that is drawn point by point has no shape yet"""
    kind = layouts.ELECTRODE_TYPES.get(type)
    if kind is None:
        raise invalid('Unknown electrode type', field='type')
    with _checked():
        checked = layouts.check_values(kind.values, values or {})
    item = {'type': type, 'values': checked}
    if kind.drawn:
        # Its fields and messages do not depend on where it is
        item['points'] = [[0.0, 0.0], [1.0, 0.0]]
    outline = {'lines': [], 'plates': [], 'backfill': None} if kind.drawn else _shape(item)
    return json_safe({'values': checked, 'shape': outline, 'field_schema': dto.fields_schema(backfill.fields(item))})


# Layouts -------------------------------------------------------------------

@command('earthing_design.add_layout')
def add_layout(ctx, name=None, copy_from=None):
    """Add a layout and return its uid. A copy has the electrodes and outlines of ``copy_from`` on new earth
    networks, because an earth network is in one layout only"""
    project = ctx.project
    items = copy.deepcopy(layouts.layouts(project))
    if len(items) >= layouts.MAX_LAYOUTS:
        raise validation('A project has at most %d layouts' % layouts.MAX_LAYOUTS)
    networks = {}
    if copy_from is None:
        layout = layouts.new_layout('Layout %d' % (len(items) + 1))
    else:
        layout = copy.deepcopy(_layout(project, copy_from))
        layout['uid'] = layouts.new_uid()
        layout['values']['name'] = layout['values']['name'][:layouts.MAX_NAME - 5] + ' copy'
        layout['solution'] = None
        # New earth networks with the same resistances
        new = {}
        listed = copy.deepcopy(project.earth_networks)
        for uid in layout['networks']:
            record = listed[uid]
            new[uid] = new_earth_network(listed, record['name'] + ' copy', record['r_earth'])
            networks[new[uid]] = listed[new[uid]]
        layout['networks'] = [new[uid] for uid in layout['networks']]
        # The currents of a fault belong to the original networks
        layout['currents'] = {} if layout['fault'] else {new[uid]: v for uid, v in layout['currents'].items()}
        layout['fault'] = None
        for item in layout['electrodes'] + layout['outlines'] + layout['lines']:
            item['uid'] = layouts.new_uid()
            if 'network' in item:
                item['network'] = new.get(item['network'])
    if name is not None:
        with _checked():
            layout['values'] = layouts.check_values(layouts.LAYOUT_FIELDS, {'name': name}, layout['values'])
    _save(ctx, items + [layout], 'Add earthing layout', networks)
    return layout['uid']


@command('earthing_design.remove_layout')
def remove_layout(ctx, layout):
    """Remove a layout. Its earth networks stay in the project with their last resistance"""
    items = copy.deepcopy(layouts.layouts(ctx.project))
    removed = items.pop(_index(ctx.project, layout))
    _save(ctx, items, 'Remove earthing layout', _unlocked(ctx.project, removed['networks']))


@command('earthing_design.set_layout')
def set_layout(ctx, layout, values=None, currents=None):
    """Change the name, soil or design data of a layout, or the earth currents ``{network uid: A}`` (typed: no longer
    those of a fault)"""
    with _edit(ctx, layout, 'Update earthing layout') as item:
        if values is not None:
            item['values'] = layouts.check_values(layouts.LAYOUT_FIELDS, values, item['values'])
            if not item['values']['name']:
                raise layouts.LayoutError('Name: enter a name', 'values.name')
        if currents is not None:
            item['currents'] = layouts.check_currents(item, currents)
            item['fault'] = None    # typed by the user


@command('earthing_design.set_measurements')
def set_measurements(ctx, layout, values=None, readings=None):
    """Change the soil measurements with four pins of a layout. ``values``: ``reading`` (Resistance or Resistivity, what
    the instrument shows) and ``pin_depth`` (m). ``readings``: all of them, ``[{use, spacing, resistance}]`` or
    ``[{use, spacing, resistivity}]``. The soil of the layout does not change. With several wrong readings the error has
    ``details.errors`` ``{path: message}``"""
    with _edit(ctx, layout, 'Change soil measurements') as item:
        item['measurements'] = layouts.check_measurements(item['measurements'], values or {}, readings)


@command('earthing_design.use_measurements')
def use_measurements(ctx, layout):
    """Set the soil of a layout to the two layers found from its soil measurements"""
    with _edit(ctx, layout, 'Use soil measurements') as item:
        layouts.use_measurements(item, soil_measurements.found_soil(item))


@command('earthing_design.use_fault')
def use_fault(ctx, layout, node):
    """Take the earth currents and the duration of a fault of the last analysis (``node`` from earthing_design.faults).
    They stay as they are until this is called again"""
    with _edit(ctx, layout, 'Earth currents of a fault') as item:
        fault = _faults(ctx.session, item).get(node)
        if fault is None:
            raise not_found('The last analysis has no earth current for a fault at this node', field='node')
        item['currents'] = layouts.check_currents(item, _fault_currents(item, fault))
        item['fault'] = layouts.check_fault(fault)


# Earth networks ------------------------------------------------------------

@command('earthing_design.add_network')
def add_network(ctx, layout, network):
    """Add an earth network of the project to a layout. Its resistance is then worked out by the layout"""
    project = ctx.project
    if network not in project.earth_networks:
        raise not_found('Unknown earth network', field='network')
    other = layouts.locked_networks(project).get(network)
    if other is not None:
        raise validation('The earth network is already in the layout %s' % other['values']['name'], field='network')
    with _edit(ctx, layout, 'Add earth network to layout') as item:
        item['networks'].append(network)


@command('earthing_design.remove_network')
def remove_network(ctx, layout, network):
    """Take an earth network and its electrodes out of a layout. The network stays in the project with its last
    resistance"""
    project = ctx.project
    items = copy.deepcopy(layouts.layouts(project))
    item = items[_index(project, layout)]
    if network not in item['networks']:
        raise not_found('The earth network is not in this layout', field='network')
    item['networks'].remove(network)
    item['electrodes'] = [e for e in item['electrodes'] if e['network'] != network]
    for outline in item['outlines']:
        if outline['network'] == network:
            outline['network'] = None
    item['currents'].pop(network, None)
    # The stored matrix is for another set of networks
    if item['solution'] and network in item['solution']['networks']:
        item['solution'] = None
    _save(ctx, items, 'Remove earth network from layout', _unlocked(project, [network]))


# Electrodes, outlines and lines -------------------------------------------
# The kinds of item and their checks are in layouts.ITEMS, so each command
# treats them alike

@command('earthing_design.add')
def add(ctx, layout, electrodes=None, outlines=None, lines=None):
    """Add electrodes ``{type, network, values, points}``, outlines ``{kind, name, network, isolated, points}`` and
    lines of the voltages along them ``{name, points}`` (two points, A and B); returns their uids"""
    given = {'electrodes': electrodes or [], 'outlines': outlines or [], 'lines': lines or []}
    if not all(isinstance(records, list) for records in given.values()) or not any(given.values()):
        raise invalid('Expected lists of electrodes, outlines or lines', field='electrodes')
    uids = []
    with _edit(ctx, layout, 'Add to earthing layout') as item:
        for key, (make, _changes) in layouts.ITEMS.items():
            for index, record in enumerate(given[key]):
                if isinstance(record, dict):
                    record = {k: v for k, v in record.items() if k != 'uid'}
                item[key].append(make(item, record, path='%s[%d]' % (key, index)))
                uids.append(item[key][-1]['uid'])
        layouts.check_counts(item)
    return uids


@command('earthing_design.set')
def set_items(ctx, layout, uids, changes):
    """Change electrodes, outlines or lines: ``values`` (electrodes), ``network``, ``points``, ``kind`` and ``isolated``
    (outlines), and ``name`` (outlines and lines). An outline without a network is checked as metal without a
    connection to earth if ``isolated`` is true, and is only for reference if not"""
    require_uid_list(uids)
    if not isinstance(changes, dict) or not changes:
        raise invalid('Expected an object of changes', field='changes')
    with _edit(ctx, layout, 'Update earthing layout') as item:
        left = set(uids)
        for key, (make, allowed) in layouts.ITEMS.items():
            for index, record in enumerate(item[key]):
                if record['uid'] in left:
                    left.discard(record['uid'])
                    unknown = set(changes) - allowed
                    if unknown:
                        raise layouts.LayoutError('Unknown change %r' % sorted(unknown)[0], 'changes')
                    item[key][index] = make(item, changes, record, path='changes')
        if left:
            raise not_found('Unknown electrode, outline or line', field='uids')


def _selected(item, uids):
    found = [record for key in layouts.ITEMS for record in item[key] if record['uid'] in uids]
    if len(found) != len(uids):
        raise not_found('Unknown electrode, outline or line', field='uids')
    return found


@command('earthing_design.delete')
def delete(ctx, layout, uids):
    """Delete electrodes, outlines and lines"""
    uids = set(require_uid_list(uids))
    with _edit(ctx, layout, 'Delete from earthing layout') as item:
        _selected(item, uids)
        for key in layouts.ITEMS:
            item[key] = [record for record in item[key] if record['uid'] not in uids]


@command('earthing_design.move')
def move(ctx, layout, uids, dx, dy):
    """Move electrodes, outlines and lines by (dx, dy) in metres"""
    uids = set(require_uid_list(uids))
    dx, dy = require_number(dx, 'dx'), require_number(dy, 'dy')
    with _edit(ctx, layout, 'Move in earthing layout') as item:
        _selected(item, uids)
        for key in layouts.ITEMS:
            item[key] = [layouts.moved(record, dx, dy) if record['uid'] in uids else record for record in item[key]]


@command('earthing_design.copy')
def copy_items(ctx, layout, uids, dx, dy, network=None):
    """Copy electrodes, outlines and lines by (dx, dy) in metres, optionally to another earth network of the layout;
    returns the new uids"""
    chosen = set(require_uid_list(uids))
    dx, dy = require_number(dx, 'dx'), require_number(dy, 'dy')
    new = []
    with _edit(ctx, layout, 'Copy in earthing layout') as item:
        _selected(item, chosen)
        if network is not None and network not in item['networks']:
            raise layouts.LayoutError('Choose an earth network of this layout', 'network')
        for key in layouts.ITEMS:
            for record in [r for r in item[key] if r['uid'] in chosen]:
                record = dict(layouts.moved(record, dx, dy), uid=layouts.new_uid())
                if network is not None and record.get('network') is not None:
                    record['network'] = network
                item[key].append(record)
                new.append(record['uid'])
        layouts.check_counts(item)
    return new


# Calculation ---------------------------------------------------------------

class _Frozen:
    """The project data a calculation reads, copied for the job thread"""

    def __init__(self, project):
        self.fields = {'Earthing': {'soil_resistivity': dict(project.fields['Earthing']['soil_resistivity'])}}


def _solve(frozen, layout, job, share=1.0):
    try:
        with _checked():
            return solver.solve(frozen, layout, lambda part: job.report(share*part, 'Calculating...', 'solve'))
    except ValueError as exc:   # of the library: no usable solution
        raise validation(str(exc)) from None


@session_method('earthing_design.solve')
def solve(ctx, layout):
    """Work out the earth resistances of a layout (job; result: ``applied``, false if the layout changed meanwhile).
    The resistances are written into the earth networks of the project"""
    session = ctx.session
    item = copy.deepcopy(_layout(ctx.project, layout))
    if not item['electrodes']:
        raise validation('There are no electrodes in this layout')
    frozen = _Frozen(ctx.project)

    def work(job):
        job.report(0, 'Calculating...', 'solve')
        return _solve(frozen, item, job)

    def finish(session, job, solved):
        project = session.project
        found = next((i for i in layouts.layouts(project) if i['uid'] == layout), None)
        if found is None or layouts.geometry_hash(project, found) != solved.hash:
            return {'layout': layout, 'applied': False}
        solver.remember(solved)
        record = solved.record()

        def apply():
            items = copy.deepcopy(layouts.layouts(project))
            items[_index(project, layout)]['solution'] = record
            networks = {uid: dict(project.earth_networks[uid], r_earth=round(record['r'][k][k], 6),
                                  basis=layouts.BASIS_DESIGN) for k, uid in enumerate(record['networks'])}
            _save(ctx, items, 'Earthing design: resistances of %s' % found['values']['name'], networks)

        session.execute(apply, source=ctx.source)
        return {'layout': layout, 'applied': True}

    return ctx.runtime.start_job(session, 'earthing_solve', work, finish).summary()


@session_method('earthing_design.map')
def voltage_map(ctx, layout, kind, currents=None, network=None):
    """Surface potential, touch or step voltage over the plan (job), for ``currents`` ``{network uid: A}`` or those of
    the layout. The result has ``values`` as Base64 of little-endian float32 rows from y0 upwards, NaN where there is
    no value; ``bands`` and ``lines`` with SVG paths (mm, y upwards), where the path of a band covers the higher bands
    too; and ``outlines``, the highest touch voltage ``{outline uid: {value, at, metal, ok}}``
    with the voltage of the metal"""
    session, project = ctx.session, ctx.project
    item = copy.deepcopy(_layout(project, layout))
    if kind not in voltagemaps.MAPS:
        raise validation('Expected one of: ' + ', '.join(voltagemaps.MAPS), field='kind')
    if not layouts.is_current(project, item):
        raise validation('Run the earthing calculation first: the layout has no result, or it has changed since')
    with _checked():
        used = item['currents'] if currents is None else layouts.check_currents(item, currents)
    if not any(layouts.phasors(used).values()):
        raise validation('Enter the earth current of at least one earth network', field='currents')
    frozen = _Frozen(project)
    solved = solver.remembered(item['solution']['hash'])

    def work(job):
        job.report(0, 'Calculating...', kind)
        model = solved or _solve(frozen, item, job, 0.7)
        with _checked():
            result = voltagemaps.voltage_map(frozen, item, model, used, kind, network,
                                        lambda part: job.report(0.7 + 0.3*part, 'Calculating...', kind))
        values = result.pop('values')
        limit = result['limit']
        result['within_limit'] = None if limit is None or result['max'] is None else bool(result['max'] <= limit)
        result['min'] = None if result['max'] is None else float(np.nanmin(values))
        result['values'] = base64.b64encode(values.astype('<f4').tobytes()).decode('ascii')
        return model, dict(result, layout=layout, kind=kind, name=voltagemaps.MAPS[kind],
                           currents=layouts.shown_currents(used),
                           hash=item['solution']['hash'], standard=item['values']['limit'])

    def finish(session, job, outcome):
        model, result = outcome
        solver.remember(model)
        return result

    return ctx.runtime.start_job(session, 'earthing_map', work, finish).summary()


@session_method('earthing_design.outlines')
def outline_touch(ctx, layout):
    """Highest touch voltage of each outline that is checked, for the earth currents of the layout (job), without a
    map: ``outlines`` ``{outline uid: {value, at, metal, ok}}`` as in ``earthing_design.map`` for the touch voltage, and
    ``limit``. The values are those of the touch voltage map"""
    session, project = ctx.session, ctx.project
    item = copy.deepcopy(_layout(project, layout))
    if not layouts.is_current(project, item):
        raise validation('Run the earthing calculation first: the layout has no result, or it has changed since')
    if not any(layouts.phasors(item['currents']).values()):
        raise validation('Enter the earth current of at least one earth network', field='currents')
    frozen = _Frozen(project)
    solved = solver.remembered(item['solution']['hash'])

    def work(job):
        job.report(0, 'Calculating...', 'outlines')
        # Without the solution in memory the elements are solved again first
        model = solved or _solve(frozen, item, job, 0.7)
        share = 0.3 if solved is None else 1.0
        with _checked():
            result = voltagemaps.outline_touch(frozen, item, model, item['currents'],
                                               lambda part: job.report(1 - share + share*part, 'Calculating...',
                                                                       'outlines'))
        return model, dict(result, layout=layout, hash=item['solution']['hash'],
                           currents=layouts.shown_currents(item['currents']))

    def finish(session, job, outcome):
        model, result = outcome
        solver.remember(model)
        return json_safe(result)

    return ctx.runtime.start_job(session, 'earthing_outlines', work, finish).summary()


@session_method('earthing_design.profile')
def profile(ctx, layout, start, end):
    """Voltages along the straight line from ``start`` to ``end`` (``[x, y]`` in m) for the earth currents of the layout
    (job): ``distance``, ``potential``, ``touch`` and ``step`` (V) at points about 0.1 m apart, ``network`` (the earth
    network whose touch voltage is given: the one with the highest voltage), ``limits`` ``{touch, step}``, and ``start``
    and ``end``"""
    session, project = ctx.session, ctx.project
    item = copy.deepcopy(_layout(project, layout))
    if not layouts.is_current(project, item):
        raise validation('Run the earthing calculation first: the layout has no result, or it has changed since')
    if not any(layouts.phasors(item['currents']).values()):
        raise validation('Enter the earth current of at least one earth network', field='currents')
    with _checked():
        start, end = layouts.check_points([start, end], 2, 'points')
    frozen = _Frozen(project)
    solved = solver.remembered(item['solution']['hash'])

    def work(job):
        job.report(0, 'Calculating...', 'profile')
        model = solved or _solve(frozen, item, job, 0.7)
        share = 0.3 if solved is None else 1.0
        with _checked():
            result = voltagemaps.profile(frozen, item, model, item['currents'], start, end,
                                         lambda part: job.report(1 - share + share*part, 'Calculating...', 'profile'))
        result = {key: np.round(value, 4) if isinstance(value, np.ndarray) else value for key, value in result.items()}
        return model, dict(result, layout=layout, start=start, end=end, hash=item['solution']['hash'],
                           currents=layouts.shown_currents(item['currents']))

    def finish(session, job, outcome):
        model, result = outcome
        solver.remember(model)
        return json_safe(result)

    return ctx.runtime.start_job(session, 'earthing_profile', work, finish).summary()


@session_method('earthing_design.mesh')
def mesh(ctx, layout):
    """The elements of a solved layout for the 3D view, as pieces of the electrodes, from memory (error if the
    solution is no longer there): ``loc`` (middle), ``kind`` (plate, strip or round), ``along`` and ``across`` (vectors of
    the sides), ``radius`` (of a round piece), ``network`` and ``electrode``. For the currents of the layout, or None:
    ``current`` (A) and ``density`` (A/m²) of each element, ``bands`` (colours of the density) and ``electrode_currents``
    ``{electrode uid: A}``. ``backfill`` marks pieces of the edge of a backfill, where the current enters the soil: these are
    not metal"""
    project = ctx.project
    item = _layout(project, layout)
    solved = solver.remembered(layouts.geometry_hash(project, item))
    if solved is None:
        raise validation('Run the earthing calculation first')
    data = solved.model.get_mesh()
    currents = solver.current_vector(item['currents'], solved.networks)
    elements = solved.model.I_unit @ currents if np.any(currents) else None
    totals = None
    if elements is not None:
        # Added up with their angles; the magnitude of the sum is shown
        totals = {}
        for uid, value in zip(data['id'], elements):
            totals[uid] = totals.get(uid, 0) + value
        totals = {uid: round(float(abs(value)), 6) for uid, value in totals.items()}
    pieces = results.elements(item, solved)
    density = bands = None
    if elements is not None:
        density = results.element_densities(item, solved, item['currents'])
        # Red starts at the lowest limit of the soil layers that the electrodes reach
        limits, ground = permissible.density(project, item)[0], layouts.soil(project, item)
        reached = {layer for electrode in item['electrodes'] for layer in geometry.layers(electrode, ground)}
        lowest = min(limits[layer] for layer in reached) if limits else None
        bands = [{'from': low, 'to': high, 'over': over} for low, high, over in voltagemaps.map_bands(
            float(density.max()), lowest, item['values']['density_steps'])]
        density = np.round(density, 3)
    return json_safe({'loc': np.round(data['loc'], 4), 'kind': pieces['kind'], 'along': np.round(pieces['along'], 5),
                      'across': np.round(pieces['across'], 5), 'radius': np.round(pieces['radius'], 5),
                      'backfill': pieces['backfill'],
                      'density': density, 'bands': bands,
                      'network': [solved.networks[k] for k in data['subnet']],
                      'electrode': data['id'], 'electrode_currents': totals,
                      'current': None if elements is None else np.round(np.abs(elements), 6)})
