# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Protection coordination data set of a selection of elements (headless).

Reproduces the curves the legacy coordination view
(``gelectrical/gtk/view/protection.py``, ``ProtectionViewDialog``) plots for
the same selection: protection bands scaled to the highest voltage of the
selection, damage and starting curves, the maximum disconnection time line
and the minimum and maximum fault current markers of display nodes.

Each item carries a presentation ``role`` so that renderers (Matplotlib
report graphs, ECharts in the modern UI) need not guess from titles. Graph
models keep the legacy format ``{"mode", "title", "xval", "yval"}`` and the
legacy order (which sets the legacy colours).

Milestone M8 uses this for chart fixtures; M11 (D03-D06) moves the legacy
dialog and the ``protection.coordination`` service onto it.
"""

import logging

from ..core import constants

log = logging.getLogger(__name__)

ROLE_DEVICE = 'device'
ROLE_DAMAGE = 'damage'
ROLE_STARTING = 'starting'
ROLE_LIMIT = 'limit'
ROLE_FAULT_MIN = 'fault-min'
ROLE_FAULT_MAX = 'fault-max'
# Fault currents of a result node (analysis node results)
ROLE_FAULT_SYM_MIN = 'fault-sym-min'
ROLE_FAULT_SYM_MAX = 'fault-sym-max'
ROLE_FAULT_LG_MIN = 'fault-lg-min'
ROLE_FAULT_LG_MAX = 'fault-lg-max'
# L-G fault current of a node seen by the protection on the HV side of its
# transformer (``lg_hv_factor`` of the earthing model, backlog C10)
ROLE_FAULT_LG_HV_MIN = 'fault-lg-hv-min'
ROLE_FAULT_LG_HV_MAX = 'fault-lg-hv-max'
# Selectivity limit Is of a device with its upstream device (ADR 0059)
ROLE_SELECTIVITY = 'selectivity-limit'
LG_HV_MARKERS = (('ikss_ka_1ph_min', ROLE_FAULT_LG_HV_MIN, 'Isc L-G min on HV side'),
                 ('ikss_ka_1ph_max', ROLE_FAULT_LG_HV_MAX, 'Isc L-G max on HV side'))
NODE_RESULT_MARKERS = (('ikss_ka_3ph_min', ROLE_FAULT_SYM_MIN, 'Isc sym min'),
                       ('ikss_ka_3ph_max', ROLE_FAULT_SYM_MAX, 'Isc sym max'),
                       ('ikss_ka_1ph_min', ROLE_FAULT_LG_MIN, 'Isc L-G min'),
                       ('ikss_ka_1ph_max', ROLE_FAULT_LG_MAX, 'Isc L-G max'))

MARKER_SPAN = (1e-8, 1e8)  # extent of the legacy marker lines


def element_voltage(element):
    """Voltage the legacy view uses for scaling (0 when unknown)"""
    try:
        if element.code in constants.TRAFO_ELEMENT_CODES:
            return element.fields['vn_lv_kv']['value']
        return element.res_fields['vn_kv']['value']
    except (KeyError, TypeError):
        # Needs the voltages of refresh_voltages(); without them the curve is not scaled
        return 0


def refresh_voltages(project):
    """Element voltages for the coordination view (legacy
    ``ProjectModel.prepare_protection_coordination``): builds the network
    and power flow models and copies the nominal node voltages into the
    elements' ``res_fields``. Changes the project's analysis state, so the
    modern backend calls it on a detached copy."""
    project.setup_base_model(add_node_elements=False)
    project.build_power_model(which='powerflow')
    project.update_results(update_node_elements=False)


def _graphs(model, fields, scale):
    evaluated = model.get_evaluated(fields, scale=scale) if model is not None else None
    return evaluated.get_graph_model()[1] if evaluated else None


def node_markers(element):
    """Minimum and maximum fault current markers of a display node (legacy titles)"""
    res = element.res_fields
    codes = ('ikss_ka_3ph_min', 'ikss_ka_1ph_min', 'ikss_ka_3ph_max', 'ikss_ka_1ph_max')
    if element.code != 'element_display_node' or not all(code in res for code in codes):
        return []
    ref = element.fields['ref']['value']
    # An L-G current of 0 (no earth return path, ADR 0043) has no marker on
    # the log axis: the minimum is then the symmetrical one
    sym_min, lg_min = res['ikss_ka_3ph_min']['value'], res['ikss_ka_1ph_min']['value']
    i_min = (min(sym_min, lg_min) if lg_min > 0 else sym_min)*1000
    i_max = max(res['ikss_ka_3ph_max']['value'], res['ikss_ka_1ph_max']['value'])*1000
    return [(ROLE_FAULT_MIN, {'mode': constants.GRAPH_DATATYPE_MARKER,
                              'title': 'If min ({}) = {:0.1f} kA'.format(ref, i_min/1000),
                              'xval': [i_min, i_min], 'yval': list(MARKER_SPAN)}),
            (ROLE_FAULT_MAX, {'mode': constants.GRAPH_DATATYPE_MARKER,
                              'title': 'If max ({}) = {:0.1f} kA'.format(ref, i_max/1000),
                              'xval': [i_max, i_max], 'yval': list(MARKER_SPAN)})]


def selectivity_marker(element, scale=1):
    """Marker of the selectivity limit Is of a protection device from its
    analysis results (ADR 0059), at the current referred to the graph
    voltage; None without the result"""
    res = getattr(element, 'res_fields', None) or {}
    field = res.get('sel_is_ka')
    value = field.get('value') if isinstance(field, dict) else None
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value != value or value <= 0:
        return None
    result = res.get('sel_result', {}).get('value', '')
    method = res.get('sel_method', {}).get('value', '')
    current = value*1000*scale
    title = 'Is ({}) = {:0.2f} kA, {}'.format(element.fields['ref']['value'], value, str(result).lower())
    if method:
        title += ' ({})'.format(method)
    return {'mode': constants.GRAPH_DATATYPE_MARKER, 'title': title,
            'xval': [current, current], 'yval': list(MARKER_SPAN)}


def node_result_markers(ref, results, scale=1):
    """Fault current markers of a result node: symmetrical and line to ground
    short circuit currents, minimum and maximum, for those present in
    ``results`` (``{code: value}`` of the node results, kA). The marker sits
    at the current referred to the graph voltage (``scale``, the node voltage
    over the graph voltage); the title gives the current at the node."""
    out = []
    for code, role, caption in NODE_RESULT_MARKERS:
        value = results.get(code)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value != value or value <= 0:
            continue
        current = value*1000*scale
        out.append((role, {'mode': constants.GRAPH_DATATYPE_MARKER,
                           'title': 'N{} {} = {:0.2f} kA'.format(ref, caption, value),
                           'xval': [current, current], 'yval': list(MARKER_SPAN)}))
    # Referred to a higher voltage (protection on the HV side of the node's
    # transformer): the HV line current of an L-G fault is only the
    # lg_hv_factor share (1/sqrt(3) for Dyn), shown as its own marker
    factor = results.get('lg_hv_factor')
    if scale < 1 and isinstance(factor, (int, float)) and 0 < factor < 1:
        for code, role, caption in LG_HV_MARKERS:
            value = results.get(code)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value != value or value <= 0:
                continue
            current = value*1000*scale*factor
            out.append((role, {'mode': constants.GRAPH_DATATYPE_MARKER,
                               'title': 'N{} {} = {:0.2f} kA x {:0.3f}'.format(ref, caption, value, factor),
                               'xval': [current, current], 'yval': list(MARKER_SPAN)}))
    return out


def coordination_dataset(elements, max_disc_time, voltages=None, result_nodes=(), disc_limits=()):
    """Coordination graphs of ``elements`` (an ordered selection).

    Curves are referred to the highest voltage of the selection. ``voltages``
    (one per element, 0 when unknown) replaces the voltages read from the
    elements (``element_voltage``), for elements whose voltages were found on
    a copy of the project.

    Returns ``{'line': graph, 'ground': graph}`` with graphs present only when
    the legacy view shows them. A graph is ``{'title', 'x_limits', 'y_limits',
    'x_label', 'y_label', 'items'}``; items are ``{'role', 'element',
    'curve', 'model'}`` where ``element`` indexes ``elements`` (None for the
    disconnection time line) and ``curve`` is the element field code.

    ``result_nodes`` adds the fault current markers of analysis result nodes
    (``node_result_markers``) after the legacy items: dicts ``{'ref',
    'results', 'voltage'}``. Their items carry ``'node'`` (index into
    ``result_nodes``), no element, and ``'hidden'``: True for the markers
    other than the largest and smallest current of the node (shown at first).

    A protection device with a selectivity result (ADR 0059) adds the marker
    of its selectivity limit Is (``ROLE_SELECTIVITY``) after the legacy items.

    ``disc_limits`` (``[(ref, seconds)]``, ADR 0037) are the disconnection
    time limits of the selected lines and loads from the analysis results;
    one limit line is drawn per distinct value in place of the single
    ``max_disc_time`` line.
    """
    codes = constants.PROTECTION_ELEMENT_CODES + constants.DAMAGE_ELEMENT_CODES
    if voltages is None:
        voltages = [element_voltage(element) for element in elements]
    voltages = [voltage if element.code in codes else 0 for element, voltage in zip(elements, voltages)]
    max_voltage = max((v for e, v in zip(elements, voltages) if e.code in codes), default=0.415)

    line, ground, damage, nodes, limits = [], [], [], [], []
    for index, element in enumerate(elements):
        if element.code in codes and max_voltage != 0 and voltages[index] != 0:
            scale = voltages[index]/max_voltage
        else:
            scale = 1

        def item(role, curve, model):
            return {'role': role, 'element': index, 'curve': curve, 'model': model}

        if element.code in constants.PROTECTION_ELEMENT_CODES:
            for curve, attribute, target in (('pcurve_l', 'line_protection_model', line),
                                             ('pcurve_g', 'ground_protection_model', ground)):
                model = getattr(element, attribute, None)
                if model:
                    graphs = _graphs(model, element.fields, scale)
                    if graphs:
                        target.append(item(ROLE_DEVICE, curve, graphs[0]))
            marker = selectivity_marker(element, scale)
            if marker is not None:
                limits.append(item(ROLE_SELECTIVITY, None, marker))
        if element.code in constants.DAMAGE_ELEMENT_CODES:
            model = getattr(element, 'damage_model', None)
            if model:
                graphs = _graphs(model, element.fields, scale)
                if graphs:
                    damage.append(item(ROLE_DAMAGE, 'dcurve', graphs[0]))
                    damage.append(item(ROLE_STARTING, 'dcurve', graphs[1]))
        for role, model in node_markers(element):
            nodes.append(item(role, None, model))

    has_curves = any(e.code in codes and v for e, v in zip(elements, voltages))
    for index, node in enumerate(result_nodes):
        voltage = node.get('voltage') or 0
        scale = voltage/max_voltage if has_curves and voltage and max_voltage else 1
        markers = node_result_markers(node.get('ref', ''), node.get('results', {}), scale)
        # The largest current sets the maximum short circuit duty and the
        # smallest the disconnection check; the other markers start hidden
        # The HV side markers are shown too: they are what the HV protection sees
        hv_roles = (ROLE_FAULT_LG_HV_MIN, ROLE_FAULT_LG_HV_MAX)
        currents = [model['xval'][0] for role, model in markers if role not in hv_roles]
        shown = {currents.index(max(currents)), currents.index(min(currents))} if currents else set()
        shown |= {position for position, (role, _model) in enumerate(markers) if role in hv_roles}
        for position, (role, model) in enumerate(markers):
            nodes.append({'role': role, 'element': None, 'node': index, 'curve': None, 'model': model,
                          'hidden': position not in shown})

    by_value = {}
    for ref, seconds in disc_limits:
        if seconds:
            by_value.setdefault(seconds, []).append(ref)
    if by_value:
        limit = [{'role': ROLE_LIMIT, 'element': None, 'curve': None,
                  'model': {'mode': constants.GRAPH_DATATYPE_MARKER,
                            'title': 'Disc. time limit {} = {:g} s'.format(', '.join(refs), seconds),
                            'xval': list(MARKER_SPAN), 'yval': [seconds, seconds]}}
                 for seconds, refs in sorted(by_value.items())]
    else:
        limit = [{'role': ROLE_LIMIT, 'element': None, 'curve': None,
                  'model': {'mode': constants.GRAPH_DATATYPE_MARKER,
                            'title': 'Max disc. time = {} s'.format(max_disc_time),
                            'xval': list(MARKER_SPAN), 'yval': [max_disc_time, max_disc_time]}}]

    def graph(title, devices, x_limits, extra=()):
        return {'title': title, 'x_limits': x_limits, 'y_limits': constants.GRAPH_PROT_TIME_LIMITS,
                'x_label': 'CURRENT IN AMPERES', 'y_label': 'TIME IN SECONDS',
                'items': devices + damage + limit + nodes + list(extra)}

    out = {}
    if line or damage or nodes:
        # Is is a limit of the line protection, so only on its graph
        out['line'] = graph('Line protection', line, constants.GRAPH_PROT_CURRENT_LIMITS, limits)
    if ground or damage or nodes:
        out['ground'] = graph('Ground protection', ground, constants.GRAPH_PROT_CURRENT_LIMITS_G)
    return out


def project_dataset(project, elements, voltages=None, result_nodes=(), disc_limits=()):
    """``coordination_dataset`` with the project's maximum disconnection time"""
    max_disc_time = project.get_project_fields(page='Rules Check')['max_disc_time']['value']
    return coordination_dataset(elements, max_disc_time, voltages, result_nodes, disc_limits)


def legacy_graph_models(graph):
    """Graph models in legacy order, as ``GraphView.add_plots`` receives them"""
    return [item['model'] for item in graph['items']]
