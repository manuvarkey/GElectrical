#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2014-2026 Manu Varkey <manuvarkey@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""The network graphs of the analysis export (ADR 0067):

* :func:`power_graph`: the pandapower network as it was solved: buses,
  sources, transformers, lines, switching devices and loads,
* :func:`earth_graph`: the earth network: the protective conductors, the
  neutral points of the sources, the earth networks they are connected to and
  the impedances between them (:mod:`.earthdiagram` draws it).

Both only read a finished analysis. The values are those of the analysis; the
earth impedances come from the same line sections that the return path model
solves. :mod:`.networkchecks` lists what stands out in each, and
:mod:`.graphpage` makes the pages."""

import numbers

from ..core import constants
from ..model import earthnetworks
from ..model.returnpath import EARTH, PHASE, line_section
from . import earthdiagram, networkchecks
from .graphpage import Graph, Item, page

# pandapower tables shown below the network graph, in this order
TABLES = ('bus', 'trafo', 'trafo3w', 'line', 'impedance', 'switch', 'dcline', 'load', 'asymmetric_load', 'ext_grid', 'gen',
          'sgen', 'asymmetric_sgen', 'shunt', 'ward', 'xward', 'res_bus', 'res_trafo', 'res_trafo3w', 'res_line',
          'res_impedance', 'res_dcline', 'res_load', 'res_ext_grid', 'res_gen', 'res_sgen', 'res_bus_3ph', 'res_trafo_3ph',
          'res_line_3ph', 'res_load_3ph', 'res_asymmetric_load_3ph', 'res_ext_grid_3ph', 'res_sgen_3ph')

# Symbol of each element type. Lines are told apart in _line_kind.
KINDS = {
    'element_grid': 'grid', 'element_generator': 'generator', 'element_staticgenerator': 'inverter',
    'element_single_phase_staticgenerator': 'inverter', 'element_transformer': 'trafo',
    'element_transformer3w': 'trafo3w', 'element_switch': 'switch', 'element_circuitbreaker': 'breaker',
    'element_fuse': 'fuse', 'element_contactor': 'contactor', 'element_co_switch': 'switch',
    'element_load': 'load', 'element_asymmetric_load': 'load', 'element_single_phase_load': 'load',
    'element_async_motor_3ph': 'motor', 'element_async_motor_1ph': 'motor', 'element_async_motor': 'motor',
    'element_shunt': 'shunt', 'element_shunt_cap': 'shunt', 'element_ward': 'ward', 'element_xward': 'ward',
    'element_impedance': 'impedance', 'element_inductance': 'impedance',
}
MAX_ROWS = 18  # rows of one group of a tooltip


# Values as text -------------------------------------------------------------

def number(value, unit=''):
    """A value with 4 significant digits and its unit"""
    if isinstance(value, numbers.Real) and not isinstance(value, bool):
        value = '%.4g' % value
    return ('%s %s' % (value, unit)).strip()


def impedance(z):
    """``R + jX`` in Ohm"""
    return '%.4g %s j%.4g Ω' % (z.real, '-' if z.imag < 0 else '+', abs(z.imag))


def _value(fields, code):
    """Value of a field, None if it is missing, hidden or empty"""
    field = fields.get(code)
    if not field or field.get('status_enable') is False or field['value'] in (None, '', 'None'):
        return None
    return field['value']


def _rows(fields, skip=()):
    """``[(caption, value)]`` of the fields that can be shown as text"""
    rows = []
    for code, field in fields.items():
        value = _value(fields, code)
        if value is None or code in skip or field.get('type') not in ('float', 'int', 'str', 'bool'):
            continue
        if field['type'] == 'bool':
            value = 'Yes' if value else 'No'
        rows.append((' '.join(str(field['caption'] or code).split()), number(value, field.get('unit') or '')))
    return rows[:MAX_ROWS]


def _result(fields, code):
    """A result as text, None if it was not worked out or is a time series"""
    field = (fields or {}).get(code)
    if not field or field.get('type') not in ('float', 'int', 'str') or field.get('value') in (None, ''):
        return None
    return number(field['value'], field.get('unit') or '')


def _joined(*parts):
    """Caption lines: each part is a list of texts, None left out"""
    return [' · '.join(texts) for texts in ([text for text in part if text] for part in parts) if texts]


def _reference(element, fallback=''):
    return str(_value(element.fields, 'ref') or fallback or element.name)


def _busbars(network, gnode):
    """References of the busbars at a node"""
    return ', '.join(_reference(network.base_elements[ekey]) for ekey in network.topology.busbars_by_node().get(gnode, ()))


def _voltage_colours(graph, voltages):
    """One colour per voltage level, highest first"""
    for kv in sorted({kv for kv in voltages if kv}, reverse=True):
        graph.colours['%g' % kv] = '%g kV' % kv


# Power network --------------------------------------------------------------

def _line_kind(element):
    if element.code == 'element_line_bus':
        return 'busway'
    return 'overhead' if element.fields['type']['value'] == 'Over Head' else 'cable'


def _bus_lines(kv, results):
    voltage = _result(results, 'delv_perc_max')
    three_phase, earth = _result(results, 'ikss_ka_3ph_max'), _result(results, 'ikss_ka_1ph_max')
    return _joined([number(kv, 'kV'), voltage and 'ΔV %s' % voltage],
                   [three_phase and 'Ik3 %s' % three_phase, earth and 'Ik1 %s' % earth])


def _element_lines(element):
    """The main ratings and results of an element, for its caption"""
    f, res = element.fields, element.res_fields or {}
    code = element.code

    def value(name, unit=''):
        shown = _value(f, name)
        return None if shown is None else number(shown, unit)

    loading = _result(res, 'loading_percent_max')
    loading = loading and 'loading %s' % loading
    if code in constants.LINE_ELEMENT_CODES:
        circuits = _value(f, 'parallel') or 1
        length = f['length_km']['value']
        return _joined([value('designation')],
                       ['%d circuits' % circuits if circuits > 1 else None,
                        number(length, 'km') if length >= 1 else number(length*1000, 'm'),
                        'Iz %s' % number(f['max_i_ka']['value']*f['df']['value']*circuits*1000, 'A')],
                       [loading])
    if code == 'element_transformer':
        return _joined([value('sn_mva', 'MVA'), '%s/%s' % (value('vn_hv_kv'), value('vn_lv_kv', 'kV'))],
                       [value('vector_group'), 'Usc %s' % value('vk_percent', '%')], [loading])
    if code == 'element_transformer3w':
        return _joined(['%s/%s/%s' % (value('sn_hv_mva'), value('sn_mv_mva'), value('sn_lv_mva', 'MVA'))],
                       ['%s/%s/%s' % (value('vn_hv_kv'), value('vn_mv_kv'), value('vn_lv_kv', 'kV'))], [loading])
    if code == 'element_grid':
        return _joined([value('vn_kv', 'kV')], ['Ssc %s to %s' % (value('s_sc_min_mva'), value('s_sc_max_mva', 'MVA'))])
    if code == 'element_generator':
        return _joined([value('sn_mva', 'MVA'), value('vn_kv', 'kV')], ["X''d %s" % value('xdss_pu', 'pu')])
    if code in (*constants.SWITCH_ELEMENT_CODES, 'element_co_switch'):
        kind = value('subtype') if code in ('element_circuitbreaker', 'element_fuse') else None
        breaking = value('Isc', 'kA')
        return _joined([kind, 'In %s' % value('In', 'A') if 'In' in f else None], [breaking and 'Isc %s' % breaking],
                       ['OPEN' if 'closed' in f and not f['closed']['value'] else None])
    # Loads, motors, static generators, shunts and equivalents
    power = (value('sn_kva', 'kVA') or value('p_kw', 'kW') or value('p_mw', 'MW') or value('q_kvar', 'kVAr')
             or value('q_mvar', 'MVAr'))
    factor = value('cos_phi')
    return _joined([power, factor and 'PF %s' % factor])


def _power_rows(powermodel):
    """``({gnode: bus}, {ekey: [(table, index)]})`` of the load flow network.

    The power model keeps these maps for the network it built last, which is
    a short circuit network. So they are worked out again here, in the order in
    which :meth:`PandaPowerModel.build_power_model` creates the rows."""
    buses, rows, count = {}, {}, {}
    for ekey, element in powermodel.base_elements.items():
        for table, local_nodes, _model in element.get_power_model(str(ekey), constants.POWER_MODEL_POWERFLOW):
            for node in local_nodes:
                if node in powermodel.node_mapping:
                    buses.setdefault(powermodel.node_mapping[node], len(buses))
            if table != 'bus':
                rows.setdefault(ekey, []).append((table, count.get(table, 0)))
                count[table] = count.get(table, 0) + 1
    return buses, rows


def power_graph(project):
    """:class:`Graph` of the pandapower network of a finished analysis"""
    network, powermodel = project.networkmodel, project.powermodel
    net = powermodel.power_model
    buses, rows = _power_rows(powermodel)
    graph = Graph('Power network', 'The pandapower network of the analysis. Bars are the electrical nodes, numbered as '
                  'on the drawing. Point at a symbol for its data and results; drag to move, scroll to zoom.')
    voltage = {gnode: float(net.bus.at[bus, 'vn_kv']) for gnode, bus in buses.items() if bus in net.bus.index}
    _voltage_colours(graph, voltage.values())

    # Step 1: nodes
    for gnode in sorted(voltage):
        kv, results = voltage[gnode], powermodel.node_results.get(gnode, {})
        busbars = _busbars(network, gnode)
        graph.add(Item(('n', gnode), 'bus', 'Node %s%s' % (gnode, ' · %s' % busbars if busbars else ''),
                       _bus_lines(kv, results), [('', [('pandapower', 'bus %d' % buses[gnode])]), ('Results', _rows(results))],
                       '%g' % kv))

    # Step 2: elements, each joined to its nodes. An open way is dotted.
    in_service = network.in_service_keys()
    for ekey in sorted(rows):
        element = network.base_elements[ekey]
        gnodes = [gnode for gnode in network.element_nodes(ekey) if gnode in voltage]
        if not gnodes:
            continue
        kind = _line_kind(element) if element.code in constants.LINE_ELEMENT_CODES else KINDS.get(element.code, 'other')
        links = network.element_links(ekey) if element.code in (*constants.SWITCH_ELEMENT_CODES, 'element_co_switch') else []
        out = (ekey not in in_service or _value(element.fields, 'in_service') is False
               or bool(links) and not any(closed for _u, _w, closed in links))
        levels = {voltage[gnode] for gnode in gnodes}
        skip = ('ref', *earthnetworks.network_field_codes(element))
        details = [('', [('Type', element.name),
                         ('pandapower', ', '.join('%s %d' % row for row in dict.fromkeys(rows[ekey])))]),
                   ('Data', _rows(element.fields, skip)), ('Results', _rows(element.res_fields or {}))]
        name = _value(element.fields, 'name')
        graph.add(Item(ekey, kind, _reference(element) + (' · %s' % name if name else ''), _element_lines(element),
                       details, '%g' % levels.pop() if len(levels) == 1 else '', out))
        open_nodes = set()
        if links and any(closed for _u, _w, closed in links):
            closed_nodes = {node for u, w, closed in links if closed for node in (u, w)}
            open_nodes = set(gnodes) - closed_nodes
        for gnode in dict.fromkeys(gnodes):
            graph.join(('n', gnode), ekey, dotted=gnode in open_nodes)

    # Step 3: the drawing starts at the grids, or at the generators without a grid
    for codes in (('element_grid',), ('element_generator',), constants.SUPPLY_ELEMENT_CODES):
        graph.roots = [ekey for ekey in sorted(rows) if network.base_elements[ekey].code in codes and ekey in graph.items]
        if graph.roots:
            break
    return graph


def power_page(project):
    """HTML document of the power network with the pandapower tables"""
    net = project.powermodel.power_model
    tables = [(name, net[name]) for name in TABLES if name in net and len(net[name])]
    return page(power_graph(project), tables, 'pandapower tables', checks=networkchecks.power_checks(project))


# Earth network --------------------------------------------------------------

POINT_TEXT = {'RB': 'RB: system earth (neutral)', 'RE': 'RE: substation or frame earth', 'RA': 'RA: installation earth',
              'PE': 'Protective conductors of the source'}
WINDING_TEXT = {'': '', '_mv': ' MV', '_lv': ' LV'}


def _designation(connection, element, gnode_kv, body_network):
    """Standard designation of an earthing connection (IEC 60364-4-44 442)"""
    if connection.kind == earthnetworks.NEUTRAL:
        return 'RB'
    if element.code == 'element_busbar':
        if gnode_kv is None:
            return ''
        return 'RA' if gnode_kv <= constants.LV_LIMIT_KV else 'RE'
    return 'RE' if connection.network == body_network else 'PE'


def _return_state(network, ekey, u, w):
    """Where the return conductor of a line is connected: a state of
    :mod:`.earthdiagram`"""
    element = network.base_elements[ekey]
    bonding = element.return_bonding()
    if bonding == 'both':
        return earthdiagram.CONNECTED
    if bonding is None:
        # Armour or screens that are there but not connected, or no conductor at all
        there = _value(element.fields, 'return_conductor') == constants.RETURN_NOT_CONNECTED
        return earthdiagram.FLOATING if there else earthdiagram.NONE
    # Connected at one end only: which node that is follows from the supply
    sides = network.topology.sides(ekey)
    open_nodes = sides.load if bonding == 'source' else sides.source
    if len(open_nodes) != 1:
        return earthdiagram.OPEN_ONE   # fed from both ends or from none
    return earthdiagram.OPEN_A if u in open_nodes else earthdiagram.OPEN_B


def _line_branch(network, ekey, u, w, model):
    """:class:`earthdiagram.Branch` of a line, with its impedances.

    The impedances are those of the return path model at 20 °C (highest
    fault current) and at the end temperature (lowest), on the side where the
    model has them. A line with return conductor data has one for the phase and
    one for the return conductor, each less the coupling between the two, so
    together they are the fault loop. Any other line is its whole fault loop,
    between the phases of its nodes."""
    element = network.base_elements[ekey]
    cold, hot = (line_section(element, model.f_hz, model.rho_ohm_m, case) for case in ('max', 'min'))
    state = _return_state(network, ekey, u, w)
    at_node = {earthdiagram.OPEN_A: u, earthdiagram.OPEN_B: w}.get(state)
    texts = {earthdiagram.NONE: 'no protective conductor', earthdiagram.FLOATING: 'conductor not connected',
             earthdiagram.OPEN_ONE: 'conductor connected at the %s end only' % element.return_bonding()}
    lines = [texts[state]] if state in texts else []
    if at_node is not None:
        lines = ['conductor not connected at node %s' % at_node]
    split = cold.kind not in (EARTH, PHASE)
    if split:
        lines += ['Phase Z %s' % impedance(cold.z_cc - cold.z_cs),
                  '%s Z %s' % ('PEN' if element.has_pen() else 'PE', impedance(cold.z_ss - cold.z_cs))]
    else:
        lines.append('Loop Z %s, phase and %s' % (impedance(cold.z_loop), 'ground' if cold.kind == EARTH else 'PE'))
    rows = [('Line', '%s, %s' % (element.name, number(element.fields['length_km']['value'], 'km')))]
    if 'cpe' in element.fields and _value(element.fields, 'cpe') is not None:
        rows.append(('Protective conductor', ' '.join(str(element.fields['cpe']['value']).split())))
    if _value(element.fields, 'return_conductor') is not None:
        rows.append(('Return conductor', element.fields['return_conductor']['value']))
    groups = [('', rows)]
    for heading, section in (('At 20 °C (highest fault current)', cold), ('At end temperature (lowest fault current)', hot)):
        values = []
        if split:
            values += [('Phase conductor', impedance(section.z_cc - section.z_cs)),
                       ('Protective conductor', impedance(section.z_ss - section.z_cs)),
                       ('Protective conductor with ground return', impedance(section.z_ss)),
                       ('Coupling with the phases', impedance(section.z_cs))]
        values.append(('Fault loop, phase and return', impedance(section.z_loop)))
        groups.append((heading, values))
    if split:
        groups.append(('', [('Note', 'The phase and the protective conductor add up to the fault loop only '
                                     'when no current returns through the earth.')]))
    return earthdiagram.Branch(_reference(element), lines, groups, u, w, state=state, pen=element.has_pen(),
                               phase_z=True, return_z=split)


def _node_voltages(project):
    """``{gnode: kV}`` of the load flow network, else of the drawing"""
    earthing, powermodel = project.analysis.earthing, project.powermodel
    voltage = {gnode: earthing.node_voltage(gnode) for gnode in project.networkmodel.global_nodes}
    if powermodel is not None:
        net = powermodel.power_model
        voltage.update({gnode: float(net.bus.at[bus, 'vn_kv'])
                        for gnode, bus in _power_rows(powermodel)[0].items() if bus in net.bus.index})
    return voltage


def _add_sources(diagram, project, voltage):
    """The grids, generators and transformers with their neutral points"""
    network, model = project.networkmodel, project.analysis.earthing.return_path
    in_service = network.in_service_keys()
    windings = {}
    for _gnode, ekey, suffix in network.source_windings():
        if ekey in in_service:
            windings.setdefault(ekey, []).append(suffix)
    neutral_of = {(c.ekey, c.suffix): c.network for c in model.earth_model.connections if c.kind == earthnetworks.NEUTRAL}
    for ekey, suffixes in windings.items():
        element, fields = network.base_elements[ekey], network.base_elements[ekey].fields
        lines, rows, neutrals = [], [('Source', element.name)], []
        for suffix in suffixes:
            earthed = _value(fields, 'neutral_earthing' + suffix) or ''
            system = earthnetworks.winding_system(element, suffix, model.default_system)
            z_n = [(caption, _value(fields, code + suffix)) for caption, code in (('RN', 'rn_ohm'), ('XN', 'xn_ohm'))]
            z_n = ', '.join('%s %s' % (caption, number(value, 'Ω')) for caption, value in z_n if value)
            name = WINDING_TEXT[suffix].strip()
            lines += _joined([name, system, 'neutral %s' % earthed.lower() if earthed else None])
            for caption, text in (('Earthing system', system), ('Neutral earthing', earthed), ('Neutral impedance', z_n)):
                if text:
                    rows.append((('%s %s' % (name, caption.lower())).strip() if name else caption, text))
            neutrals.append((neutral_of.get((ekey, suffix)), z_n))
        diagram.items[('s', ekey)] = earthdiagram.Source(
            _reference(element), lines, [('', rows)], KINDS[element.code],
            tuple(gnode for gnode in dict.fromkeys(network.element_nodes(ekey)) if gnode in voltage), neutrals)


def earth_graph(project):
    """:class:`earthdiagram.EarthDiagram` of a finished analysis: what the
    return path model solves, before it merges the points joined without
    impedance"""
    network, powermodel, earthing = project.networkmodel, project.powermodel, project.analysis.earthing
    model = earthing.return_path
    earth, elements = model.earth_model, network.base_elements
    potentials = earthing.network_potentials()
    listed = getattr(project, 'earth_networks', None) or {}
    voltage = _node_voltages(project)
    diagram = earthdiagram.EarthDiagram('Earth network', 'How the protective conductors, neutral points and earth networks are '
                                        'connected, with their impedances. Nodes are numbered as on the drawing. RB: system '
                                        'earth of a neutral. RE: substation or frame earth. RA: earth of an LV installation. '
                                        'Point at a symbol for its data; drag to move, scroll to zoom. Lines out of service '
                                        'are left out.')

    # Step 1: the branches of the return layer: lines and switching devices.
    # An open device keeps its return conductor, so it is listed too.
    links = [(ekey, u, w, closed) for ekey in sorted(elements) for u, w, closed in network.element_links(ekey)]
    _add_sources(diagram, project, voltage)
    nodes = {node for _ekey, u, w, _closed in links for node in (u, w)} | {c.gnode for c in earth.connections}
    nodes |= {node for item in diagram.items.values() for node in item.nodes}
    for kv in sorted({voltage[node] for node in nodes if voltage.get(node)}, reverse=True):
        diagram.voltages['%g' % kv] = '%g kV' % kv

    # Step 2: the nodes
    for node in sorted(nodes):
        results = powermodel.node_results.get(node, {}) if powermodel is not None else {}
        busbars, kv = _busbars(network, node), voltage.get(node)
        rise, current = _result(results, 'epr_v'), _result(results, 'i_e_ka')
        shown = {code: results[code] for code in ('ikss_ka_1ph_max', 'ikss_ka_1ph_min', 'lg_return_path', 'epr_v',
                                                  'epr_received_v', 'i_e_ka', 'r_reduction') if code in results}
        diagram.items[('r', node)] = earthdiagram.Node(
            'Node %s%s' % (node, ' · %s' % busbars if busbars else ''),
            _joined([earthing.node_system.get(node), number(kv, 'kV') if kv else None],
                    [rise and 'UE %s' % rise, current and 'IE %s' % current]),
            [('Earth fault at this node', _rows(shown))], '%g' % kv if kv else '')

    # Step 3: lines and switching devices between them
    for index, (ekey, u, w, closed) in enumerate(links):
        element = elements[ekey]
        if element.code in constants.LINE_ELEMENT_CODES:
            branch = _line_branch(network, ekey, u, w, model)
        else:
            branch = earthdiagram.Branch(
                _reference(element), [] if closed else ['open'],
                [('', [('Device', element.name), ('Phases', 'closed' if closed else 'open'),
                       ('Protective conductor', 'connected through, no impedance')])], u, w, device=True, closed=closed)
        diagram.items[('b', ekey, index)] = branch

    # Step 4: earth networks, with the points connected to each
    for uid, item in earth.networks.items():
        points = []
        for connection in earth.members(uid):
            element = elements[connection.ekey]
            body = _value(element.fields, 'body_network' + connection.suffix)
            points.append((_designation(connection, element, voltage.get(connection.gnode), body), _reference(element)))
            if connection.kind != earthnetworks.NEUTRAL and (connection.gnode, uid) not in diagram.taps:
                diagram.taps.append((connection.gnode, uid))
        names = {text for text, _ref in points if text}
        names = sorted(names - {'PE'} or names)   # PE only where nothing else is connected
        rise = potentials.get(uid)
        rows = [('Resistance to remote earth', number(item.r_earth, 'Ω') if item.r_earth else 'ideal earth (0 Ω)')]
        if rise is not None:
            rows.append(('Highest potential rise UE', number(rise, 'V')))
        if (listed.get(uid) or {}).get('notes'):
            rows.append(('Notes', listed[uid]['notes']))
        connected = list(dict.fromkeys((POINT_TEXT.get(text, 'Exposed parts'), ref) for text, ref in points))
        diagram.items[('e', uid)] = earthdiagram.Earth(
            item.name, _joined(['/'.join(names), 'R %s' % number(item.r_earth, 'Ω') if item.r_earth else 'ideal earth, 0 Ω'],
                               ['UE max %s' % number(rise, 'V') if rise is not None else None]),
            [('', rows), ('Connected to it', connected[:MAX_ROWS])], ideal=not item.r_earth)

    # Step 5: conductors between earth networks
    records = getattr(project, 'earth_links', None) or {}
    for link in earth.links:
        diagram.items[('l', link.uid)] = earthdiagram.Link(
            (records.get(link.uid) or {}).get('name') or 'Earth link', ['Z %s' % impedance(link.z)],
            [('', [('Impedance', impedance(link.z))])], link.a, link.b)
    return diagram


def earth_page(project):
    """HTML document of the earth network"""
    diagram = earth_graph(project)
    return page(diagram, drawing=earthdiagram.svg(diagram), legend=earthdiagram.legend(diagram), style=earthdiagram.STYLE,
                checks=networkchecks.earth_checks(project))
