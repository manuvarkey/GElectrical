# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Protection coordination data set of a selection of elements (headless).

:func:`coordination_dataset` gives the graphs of the coordination view: trip
curves referred to one voltage, damage and starting curves, disconnection time
limits, fault currents, and the let-through I²t and cut-off peak graphs.
:func:`let_through_view` gives the graphs of one curve field.

Each item carries a presentation ``role``, so that what draws it (the charts of
the application, ``reports/coordinationgraph.py``) need not guess from titles.
Graph models keep the format ``{"mode", "title", "xval", "yval"}`` and the order
of the first version of the view, as the order sets the colours.

The checks between the elements are in ``model/coordinationstudy.py``.
"""

import logging

from ..core import constants
from ..core.fields import shown_value
from .protectionduty import NodeFaults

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
# Let-through and cut-off peak graphs (ADR 0059): a device curve from its
# let_through chart, and level lines (withstand of a conductor or bus
# trunking, fuse pre-arcing I²t, peak trip threshold of a breaker)
ROLE_LET_THROUGH = 'let-through'
ROLE_WITHSTAND = 'withstand'
ROLE_WITHSTAND_PE = 'withstand-pe'     # of the protective conductor of a line
ROLE_PREARC = 'pre-arcing'
ROLE_PEAK_THRESHOLD = 'peak-threshold'
# Prospective (non-limiting) reference line of the let-through graphs: what a
# fault lets through with no limiting device (ADR 0059 addendum A1)
ROLE_PROSPECTIVE = 'prospective'
LEVEL_ROLES = (ROLE_WITHSTAND, ROLE_WITHSTAND_PE, ROLE_PREARC, ROLE_PEAK_THRESHOLD)
# Axes of the graphs: prospective current against time, I²t or peak
# (wide at the low end: values referred to a higher voltage get small)
LT_CURRENT_LIMITS = (10, 200e3)
LT_ENERGY_LIMITS = (1, 1e10)
LT_PEAK_LIMITS = (10, 500e3)
AXES_TIME = {'x': {'label': 'Current', 'unit': 'A'}, 'y': {'label': 'Time', 'unit': 's'}}
AXES_ENERGY = {'x': {'label': 'Prospective current', 'unit': 'A'}, 'y': {'label': 'Let-through I²t', 'unit': 'A²s'}}
AXES_PEAK = {'x': {'label': 'Prospective current', 'unit': 'A'}, 'y': {'label': 'Cut-off peak', 'unit': 'A'}}
LG_HV_MARKERS = (('ikss_ka_1ph_min', ROLE_FAULT_LG_HV_MIN, 'Isc L-G min on HV side'),
                 ('ikss_ka_1ph_max', ROLE_FAULT_LG_HV_MAX, 'Isc L-G max on HV side'))
NODE_RESULT_MARKERS = (('ikss_ka_3ph_min', ROLE_FAULT_SYM_MIN, 'Isc sym min'),
                       ('ikss_ka_3ph_max', ROLE_FAULT_SYM_MAX, 'Isc sym max'),
                       ('ikss_ka_1ph_min', ROLE_FAULT_LG_MIN, 'Isc L-G min'),
                       ('ikss_ka_1ph_max', ROLE_FAULT_LG_MAX, 'Isc L-G max'))
# Behind a single-phase transformer the fault between the poles is shown in their place
TWO_WIRE_MARKERS = (('ikss_ka_ln_min', ROLE_FAULT_LG_MIN, 'Isc pole to pole min'),
                    ('ikss_ka_ln_max', ROLE_FAULT_LG_MAX, 'Isc pole to pole max'))

MARKER_SPAN = (1e-8, 1e8)  # extent of the legacy marker lines


def element_voltage(element):
    """Voltage (kV) that the curve of an element is given at (0 when unknown)"""
    try:
        if element.code in constants.TRAFO_ELEMENT_CODES:
            return element.fields['vn_lv_kv']['value']
        return element.res_fields['vn_kv']['value']
    except (KeyError, TypeError):
        # Needs the voltages of refresh_voltages(); without them the curve is not scaled
        return 0


def curves_voltage(element):
    """Voltage (kV) that refers the curve of an element to other voltages. It is
    :func:`element_voltage`, but not behind a single-phase transformer: its currents
    follow the rated voltages of that transformer, see :attr:`TwoWireCircuit.vn_curves_kv`."""
    return (element.res_fields.get('vn_curves_kv') or {}).get('value') or element_voltage(element)


def base_curves_voltage(elements, base_kv, voltages=None, curves_voltages=None):
    """The voltage of :func:`curves_voltage` that belongs to the graph voltage ``base_kv``. A
    current of an element is drawn at current x its curves voltage / this voltage.

    ``voltages`` and ``curves_voltages`` are those of ``elements``, read from them if not
    given. Only elements with a curve count, as in :func:`voltage_bases`. The network has this
    voltage itself. If only circuits behind single-phase transformers have it, the first one
    counts."""
    if voltages is None:
        voltages = [element_voltage(element) for element in elements]
        curves_voltages = [curves_voltage(element) for element in elements]
    found = [curves for element, voltage, curves in zip(elements, voltages, curves_voltages)
             if element.code in constants.CURVE_ELEMENT_CODES and voltage and voltage == base_kv]
    return base_kv if base_kv in found or not found else found[0]


def refresh_voltages(project):
    """Element voltages for the coordination view: builds the network
    and power flow models and copies the nominal node voltages into the
    elements' ``res_fields``. Changes the project's analysis state, so the
    modern backend calls it on a detached copy."""
    project.setup_base_model(add_node_elements=False)
    project.build_power_model(which='load_flow')
    project.update_results(update_node_elements=False)


def _graphs(model, fields, scale):
    evaluated = model.get_evaluated(fields, scale=scale) if model is not None else None
    return evaluated.get_graph_model()[1] if evaluated else None


def node_markers(element):
    """Minimum and maximum fault current markers of a display node (legacy titles)"""
    res = element.res_fields
    codes = ('ikss_ka_3ph_min', 'ikss_ka_1ph_min', 'ikss_ka_3ph_max', 'ikss_ka_1ph_max')
    faults = NodeFaults(res)
    if element.code != 'element_display_node' or not all(code in res for code in codes):
        return []
    ref = element.fields['ref']['value']
    # An L-G current of 0 (no earth return path, ADR 0043) has no marker on
    # the log axis: the minimum is then the symmetrical one
    if shown_value(res, 'ikss_ka_3ph_max') is None:
        # A circuit with one or two phases has no three phase fault
        currents = [value for value in (faults.ik1_min, faults.ik2_min, faults.ikn_min if faults.to_neutral else None)
                    if value and value > 0]
        if not currents or not faults.ik_max:
            return []
        i_min, i_max = min(currents)*1000, faults.ik_max*1000
    else:
        sym_min, lg_min = res['ikss_ka_3ph_min']['value'], res['ikss_ka_1ph_min']['value']
        i_min = (min(sym_min, lg_min) if lg_min > 0 else sym_min)*1000
        i_max = max(res['ikss_ka_3ph_max']['value'], res['ikss_ka_1ph_max']['value'], faults.ikn_max or 0)*1000
    return [(ROLE_FAULT_MIN, {'mode': constants.GRAPH_DATATYPE_MARKER,
                              'title': 'If min ({}) = {:0.1f} kA'.format(ref, i_min/1000),
                              'xval': [i_min, i_min], 'yval': list(MARKER_SPAN)}),
            (ROLE_FAULT_MAX, {'mode': constants.GRAPH_DATATYPE_MARKER,
                              'title': 'If max ({}) = {:0.1f} kA'.format(ref, i_max/1000),
                              'xval': [i_max, i_max], 'yval': list(MARKER_SPAN)})]


def selectivity_marker(element, scale=1, results=None):
    """Marker of the selectivity limit Is of a protection device from its
    analysis results (ADR 0059), at the current referred to the graph
    voltage; None without the result. ``results`` (``{code: value}``)
    replaces the results stored on the element."""
    if results is None:
        res = getattr(element, 'res_fields', None) or {}
        results = {code: field.get('value') for code, field in res.items() if isinstance(field, dict)}
    value = results.get('sel_is_ka')
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value != value or value <= 0:
        return None
    result = results.get('sel_result') or ''
    method = results.get('sel_method') or ''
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
    two_wire = results.get('circuit_phases') == constants.PHASES_TWO_WIRE
    for code, role, caption in TWO_WIRE_MARKERS if two_wire else NODE_RESULT_MARKERS:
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


def _level(title, value):
    """Horizontal line at ``value`` (a level on the y axis)"""
    return {'mode': constants.GRAPH_DATATYPE_MARKER, 'title': title,
            'xval': list(MARKER_SPAN), 'yval': [value, value]}


_SUPERSCRIPT = str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹')


def _format_si(value, unit):
    """``value`` to three significant figures: '82,700 A²s' below a million,
    else '5.15 × 10⁸ A²s' (shorter in a legend)"""
    if value < 1e6:
        return '{:,.0f} {}'.format(float('{:.3g}'.format(value)), unit)
    mantissa, exponent = '{:.2e}'.format(value).split('e')
    return '{} × 10{} {}'.format(mantissa, str(int(exponent)).translate(_SUPERSCRIPT), unit)


def let_through_items(element, voltage, scale, frequency_hz):
    """Items of one element on the let-through (``'energy'``) and cut-off
    peak (``'peak'``) graphs: ``{'energy': [(role, model, symbol)], 'peak':
    [...]}``. ``symbol`` is the short name of a limit (``k²S² W1``), None for a
    curve.

    Values are referred to the graph voltage as the time-current graph does:
    current and peak by ``scale``, I²t by its square; titles give the values
    at the element. Nothing is drawn beyond the chart points of the data (no
    extrapolation). ``frequency_hz`` is the grid frequency: a pre-arcing I²t
    derived from the cut-off chart depends on it."""
    from .selectivity import Device, instantaneous_pickup
    from .shortcircuitdata import device_sc_data
    out = {'energy': [], 'peak': []}
    ref = element.fields['ref']['value']
    if element.code in constants.PROTECTION_ELEMENT_CODES:
        sc = device_sc_data(element, voltage or None, frequency_hz)
        note = ', ' + sc.note if sc is not None and sc.note else ''
        # Step 1: let-through I²t and cut-off peak of the chart for the rating
        # (a flat energy class or fuse system limit is drawn from where it
        # meets the prospective I²t up to the breaking capacity)
        points = sc.i2t_points() if sc is not None else []
        if points:
            out['energy'].append((ROLE_LET_THROUGH, {
                'mode': constants.GRAPH_DATATYPE_FREE, 'title': 'I²t {}{}'.format(ref, note),
                'xval': [i*1000*scale for i, _v in points], 'yval': [v*scale**2 for _i, v in points]}, None))
        if sc is not None and sc.has_ipk:
            points = [(i, v) for i, v in sc.chart['ipk'] if v is not None]
            out['peak'].append((ROLE_LET_THROUGH, {
                'mode': constants.GRAPH_DATATYPE_FREE, 'title': 'Cut-off peak {}{}'.format(ref, note),
                'xval': [i*1000*scale for i, _v in points], 'yval': [v*1000*scale for _i, v in points]}, None))
        # Step 2: what an upstream device can stand: pre-arcing I²t of a
        # fuse, the peak at which a breaker's instantaneous release acts
        prearc = sc.i2t_prearc if sc is not None else None
        if prearc:
            derived = ' (derived from the cut-off chart)' if sc.prearc_source == 'derived' else ''
            out['energy'].append((ROLE_PREARC, _level(
                'Pre-arcing I²t {} = {}{}'.format(ref, _format_si(prearc, 'A²s'), derived), prearc*scale**2),
                                  'Arc I²t {}'.format(ref)))
        model = getattr(element, 'line_protection_model', None)
        if element.code != 'element_fuse' and model is not None and model.polygon is not None:
            pickup = instantaneous_pickup(Device(model, sc, False, 0))
            if pickup:
                value = 2**0.5*pickup
                out['peak'].append((ROLE_PEAK_THRESHOLD, _level(
                    '√2 × Ii min {} = {:0.2f} kA'.format(ref, value/1000), value*scale), '√2·Ii {}'.format(ref)))
    # Step 3: withstand of lines: k²S² of the conductors, Icw² t and the
    # peak withstand Ipk of bus trunking
    if element.code in constants.LINE_ELEMENT_CODES:
        fields = element.fields
        parallel = fields.get('parallel', {}).get('value') or 1
        bus = element.code == 'element_line_bus'
        for role, code, caption, symbol in (
                (ROLE_WITHSTAND, 'phase_sc_current_rating', 'Icw² t' if bus else 'k²S² phase', 'Icw²t' if bus else 'k²S²'),
                (ROLE_WITHSTAND_PE, 'cpe_sc_current_rating', 'k²S² PE', 'k²S² PE')):
            rating = fields.get(code, {}).get('value')
            if isinstance(rating, (int, float)) and not isinstance(rating, bool) and rating > 0:
                value = (rating*1000*parallel)**2
                out['energy'].append((role, _level(
                    '{} {} = {}'.format(caption, ref, _format_si(value, 'A²s')), value*scale**2),
                                      '{} {}'.format(symbol, ref)))
            if bus:
                break
        peak = fields.get('i_pk', {}).get('value') if bus else None
        if isinstance(peak, (int, float)) and not isinstance(peak, bool) and peak > 0:
            value = peak*1000*parallel
            out['peak'].append((ROLE_WITHSTAND, _level('Ipk {} = {:0.2f} kA'.format(ref, value/1000),
                                                       value*scale), 'Ipk {}'.format(ref)))
    return out


def prospective_items():
    """Prospective reference lines of the let-through graphs, drawn across
    the current range: ``{'energy': model, 'peak': model}``. I²t = Ik² x
    0.01 s; peak = n x sqrt 2 x Ik with the IEC 60947-2 n factor."""
    from .shortcircuitdata import PROSPECTIVE_I2T_TIME, prospective_peak_points
    low, high = LT_CURRENT_LIMITS
    xval, yval = prospective_peak_points(low, high)
    return {'energy': {'mode': constants.GRAPH_DATATYPE_FREE, 'title': 'Prospective I²t (Ik² × 0.01 s)',
                       'xval': [low, high], 'yval': [low**2*PROSPECTIVE_I2T_TIME, high**2*PROSPECTIVE_I2T_TIME]},
            'peak': {'mode': constants.GRAPH_DATATYPE_FREE, 'title': 'Prospective peak (n × √2 × Ik)',
                     'xval': xval, 'yval': yval}}


def _prospective_peak_lines(bases):
    """Prospective peak line of each scale in ``bases`` (``{scale: {kV}}``),
    referred to the graph voltage, as graph models.

    The factor n depends on the current that really flows at the device. So
    the line is worked out with the currents at the device and then moved to
    the graph voltage. Elements at different voltages need a line each, unless
    the current is the same on both sides of a single-phase transformer. (The
    I²t line is the same at every voltage: both of its axes move together.)"""
    from .shortcircuitdata import prospective_peak_points
    low, high = LT_CURRENT_LIMITS
    out = []
    for scale, voltages in sorted(bases.items(), reverse=True):
        xval, yval = prospective_peak_points(low/scale, high/scale)
        title = 'Prospective peak (n × √2 × Ik)'
        if len(bases) > 1:
            title += ' at {} kV'.format(' and '.join('{:g}'.format(round(v, 3)) for v in sorted(voltages, reverse=True)))
        out.append({'mode': constants.GRAPH_DATATYPE_FREE, 'title': title,
                    'xval': [x*scale for x in xval], 'yval': [y*scale for y in yval]})
    return out


def voltage_bases(elements, voltages=None):
    """``(voltages, common)`` for the choice of the voltage that the curves are
    referred to: the voltages (kV) of the elements that have a curve, highest
    first, and the one that most of them have (the lower one if equal)."""
    codes = constants.CURVE_ELEMENT_CODES
    if voltages is None:
        voltages = [element_voltage(element) for element in elements]
    found = [v for e, v in zip(elements, voltages) if e.code in codes and v]
    bases = sorted(set(found), reverse=True)
    return bases, max(bases, key=lambda v: (found.count(v), -v), default=None)


def coordination_dataset(elements, max_disc_time, frequency_hz, voltages=None, result_nodes=(), disc_limits=(),
                         element_results=None, base_kv=None, curves_voltages=None):
    """Coordination graphs of ``elements`` (an ordered selection).
    ``max_disc_time`` (s) and ``frequency_hz`` are project settings.

    Curves are referred to ``base_kv``, or to the highest voltage of the
    selection if it is None. ``voltages`` (one per element, 0 when unknown)
    replaces the voltages read from the elements (``element_voltage``), for
    elements whose voltages were found on a copy of the project, and
    ``curves_voltages`` those of :func:`curves_voltage`.

    Returns ``{'line': graph, 'ground': graph}``, each only if there is
    something to draw on it. A graph is ``{'title', 'x_limits', 'y_limits',
    'x_label', 'y_label', 'items'}``; items are ``{'role', 'element',
    'curve', 'model'}`` where ``element`` indexes ``elements`` (None for the
    disconnection time line) and ``curve`` is the element field code.

    ``result_nodes`` adds the fault current markers of analysis result nodes
    (``node_result_markers``) after the legacy items: dicts ``{'ref',
    'results', 'voltage'}``, behind a single-phase transformer also ``'curves_voltage'``.
    Their items carry ``'node'`` (index into
    ``result_nodes``), no element, and ``'hidden'``: True for the markers
    other than the largest and smallest current of the node (shown at first).

    A protection device with a selectivity result (ADR 0059) adds the marker
    of its selectivity limit Is (``ROLE_SELECTIVITY``) after the legacy items.
    ``element_results`` (one ``{code: value}`` per element) gives the analysis
    results where they are not stored on the elements themselves.

    ``'energy'`` and ``'peak'`` graphs (ADR 0059) hold the let-through I²t and
    cut-off peak of devices with let-through data, against the level lines
    of ``let_through_items``, with the fault markers and Is. Each graph has
    ``'axes'`` (label and unit of x and y) for renderers. The level lines have
    a short name (``'symbol'``).

    ``disc_limits`` (``[(ref, seconds)]``, ADR 0037) are the disconnection
    time limits of the selected lines and loads from the analysis results;
    one limit line is drawn per distinct value in place of the single
    ``max_disc_time`` line.
    """
    codes = constants.CURVE_ELEMENT_CODES
    if voltages is None:
        voltages = [element_voltage(element) for element in elements]
        curves_voltages = [curves_voltage(element) for element in elements]
    curves_voltages = curves_voltages or voltages
    voltages = [voltage if element.code in codes else 0 for element, voltage in zip(elements, voltages)]
    base_voltage = base_kv or max((v for e, v in zip(elements, voltages) if e.code in codes), default=0.415)

    base_curves = base_curves_voltage(elements, base_voltage, voltages, curves_voltages)

    line, ground, damage, nodes, limits = [], [], [], [], []
    energy, peak = [], []
    peak_bases = {}   # scale -> voltages of the elements on the peak graph
    for index, element in enumerate(elements):
        if element.code in codes and base_voltage != 0 and voltages[index] != 0:
            scale = curves_voltages[index]/base_curves
        else:
            scale = 1

        def item(role, curve, model, symbol=None):
            out = {'role': role, 'element': index, 'curve': curve, 'model': model}
            return dict(out, symbol=symbol) if symbol else out

        if element.code in constants.PROTECTION_ELEMENT_CODES:
            for curve, attribute, target in (('pcurve_l', 'line_protection_model', line),
                                             ('pcurve_g', 'ground_protection_model', ground)):
                model = getattr(element, attribute, None)
                if model:
                    graphs = _graphs(model, element.fields, scale)
                    if graphs:
                        target.append(item(ROLE_DEVICE, curve, graphs[0]))
            marker = selectivity_marker(element, scale, element_results[index] if element_results else None)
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
        if element.code in codes:
            extra = let_through_items(element, voltages[index], scale, frequency_hz)
            for found, target in ((extra['energy'], energy), (extra['peak'], peak)):
                target.extend(item(role, 'pcurve_l' if role == ROLE_LET_THROUGH else None, model, symbol)
                              for role, model, symbol in found)
            if extra['peak']:
                peak_bases.setdefault(scale, set()).add(voltages[index])

    has_curves = any(e.code in codes and v for e, v in zip(elements, voltages))
    for index, node in enumerate(result_nodes):
        voltage = node.get('voltage') or 0
        scale = (node.get('curves_voltage') or voltage)/base_curves if has_curves and voltage and base_voltage else 1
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
                'x_label': 'CURRENT IN AMPERES', 'y_label': 'TIME IN SECONDS', 'axes': AXES_TIME,
                'items': devices + damage + limit + nodes + list(extra)}

    prospective = {'energy': [prospective_items()['energy']], 'peak': _prospective_peak_lines(peak_bases)}

    def level_graph(title, kind, items, y_limits, y_label, axes):
        # Fault current markers and Is show where on the chart the faults
        # are; the prospective line shows what no limiting would let through
        reference = [{'role': ROLE_PROSPECTIVE, 'element': None, 'curve': None, 'model': model}
                     for model in prospective[kind]]
        return {'title': title, 'x_limits': LT_CURRENT_LIMITS, 'y_limits': y_limits,
                'x_label': 'PROSPECTIVE CURRENT IN AMPERES', 'y_label': y_label, 'axes': axes,
                'items': items + reference + nodes + limits}

    out = {}
    if line or damage or nodes:
        # Is is a limit of the line protection, so only on its graph
        out['line'] = graph('Line protection', line, constants.GRAPH_PROT_CURRENT_LIMITS, limits)
    if ground or damage or nodes:
        out['ground'] = graph('Ground protection', ground, constants.GRAPH_PROT_CURRENT_LIMITS_G)
    # The let-through graphs only where a device or line has something to show
    if energy:
        out['energy'] = level_graph('Let-through energy', 'energy', energy, LT_ENERGY_LIMITS,
                                    'I2t IN A2S', AXES_ENERGY)
    if peak:
        out['peak'] = level_graph('Cut-off peak', 'peak', peak, LT_PEAK_LIMITS, 'PEAK CURRENT IN AMPERES',
                                  AXES_PEAK)
    return out


def project_dataset(project, elements, voltages=None, result_nodes=(), disc_limits=(), element_results=None,
                    base_kv=None, curves_voltages=None):
    """``coordination_dataset`` with the project's maximum disconnection time
    and grid frequency"""
    max_disc_time = project.get_project_fields(page='Rules Check')['max_disc_time']['value']
    frequency_hz = project.get_project_fields(page='Simulation')['grid_frequency']['value']
    return coordination_dataset(elements, max_disc_time, frequency_hz, voltages, result_nodes, disc_limits,
                                element_results, base_kv, curves_voltages)


def legacy_graph_models(graph):
    """Graph models of a graph, in the order in which they are drawn"""
    return [item['model'] for item in graph['items']]


# Let-through data of one curve field (properties pane, ADR 0059)

def _voltage_text(un_kv):
    """Chart voltage in words: '415 V', '380-415 V' or 'any voltage'"""
    from .shortcircuitdata import chart_voltage_range
    span = chart_voltage_range(un_kv)
    if span is None:
        return 'any voltage'
    low, high = (round(v*1000, 3) for v in span)
    return '{:g} V'.format(low) if low == high else '{:g}-{:g} V'.format(low, high)


def let_through_view(element, un_kv, frequency_hz):
    """Short-circuit data of an element's line protection curve for the
    curve field dialog, or None without a ``let_through`` block.

    Returns ``{'rows': [{'label', 'value', 'tooltip'}], 'graphs': {'energy',
    'peak'}}``: the facts of the block, the chart GElectrical uses for the
    element's rating at ``un_kv`` (the analysis voltage, None before an
    analysis) and the grid frequency, and graphs in the coordination graph format of every chart
    for the rating. A chart for another voltage is drawn but marked."""
    from .shortcircuitdata import (PROSPECTIVE_I2T_TIME, covers_rating, device_sc_data, let_through_block,
                                   select_chart)
    block = let_through_block(element)
    if block is None:
        return None
    try:
        in_a = float(element.fields['In']['value'])
    except (KeyError, TypeError, ValueError):
        in_a = None
    charts = [c for c in block.get('charts') or [] if isinstance(c, dict)]
    chart, note = select_chart(charts, in_a, un_kv) if in_a else (None, None)

    # Step 1: facts of the block, in plain words
    icw = block.get('icw') or {}
    rows = [
        {'label': 'Source', 'value': block.get('source') or '-', 'tooltip': 'Where the short-circuit data comes from.'},
        {'label': 'Current limiting', 'value': 'Yes' if block.get('limiting') else 'No',
         'tooltip': 'Whether the device cuts the fault current off before its first peak. '
                    'Only a current-limiting device uses let-through I²t and cut-off peak.'},
        {'label': 'Icw', 'value': '{:g} kA for {:g} s'.format(icw['ka'], icw.get('t_s') or 1) if icw.get('ka') else '-',
         'tooltip': 'Short-time withstand current of a breaker with a short-time delay.'},
        {'label': 'Ii min', 'value': '{:g} kA'.format(block['ii_min']) if block.get('ii_min') else 'From the trip curve',
         'tooltip': 'Lowest current at which the instantaneous release can act (rms).'},
    ]
    if chart is not None:
        used = '{:g} A at {}'.format(in_a, _voltage_text(chart.get('un_kv')))
        if note:
            used += ' ({})'.format(note)
    elif not in_a:
        used = 'None: the device has no rated current'
    elif not un_kv:
        used = 'Chosen at the system voltage after an analysis'
    else:
        used = 'None for {:g} A at {:g} V: the curves alone are used'.format(in_a, round(un_kv*1000, 3))
    rows.append({'label': 'Chart used', 'value': used,
                 'tooltip': 'Chart for the rated current at the system voltage: one covering the voltage, '
                            'else the next higher voltage, else a lower voltage within 5 %.'})
    # Where the I²t values used in the checks come from (after an analysis)
    sc = device_sc_data(element, un_kv, frequency_hz) if in_a and un_kv else None
    if sc is not None:
        sources = {'chart': 'Maker chart', 'class': 'Energy class limit for Icn {:g} kA'.format(sc.icn_ka or 0),
                   'operating': 'Maximum operating I²t, constant over the current-limiting range',
                   None: 'None: the curves are used'}
        rows.append({'label': 'Let-through I²t', 'value': sources[sc.i2t_source],
                     'tooltip': 'Where the let-through I²t used in the checks comes from. '
                                'It is never taken above the prospective I²t (Ik² × 0.01 s).'})
        if sc.i2t_prearc:
            prearc = {'chart': 'from the data file',
                      'derived': 'derived from the cut-off chart (IEC 60269-1 Annex C)'}[sc.prearc_source]
            rows.append({'label': 'Pre-arcing I²t', 'value': '{} ({})'.format(_format_si(sc.i2t_prearc, 'A²s'), prearc),
                         'tooltip': 'Lowest I²t at which the fuse starts to melt, used when it is the upstream device.'})

    # Step 2: graphs of every chart for the rating (all charts without a rating)
    shown = [c for c in charts if in_a and covers_rating(c, in_a)] or ([] if in_a else charts)
    energy, peak = [], []
    for c in shown:
        mark = ' (used)' if c is chart else ''
        label = _voltage_text(c.get('un_kv')) + mark
        # Energy class rows: one flat line per Icn, up to that Icn
        for icn, value in c.get('i2t_max_by_icn') or []:
            if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
                start = (value/PROSPECTIVE_I2T_TIME)**0.5
                if start < icn*1000:
                    energy.append({'role': ROLE_LET_THROUGH, 'element': None, 'curve': None,
                                   'model': {'mode': constants.GRAPH_DATATYPE_FREE,
                                             'title': 'I²t max at Icn {:g} kA {}'.format(icn, label),
                                             'xval': [start, icn*1000], 'yval': [value, value]}})
        for key, target, factor, name in (('i2t', energy, 1, 'I²t'), ('ipk', peak, 1000, 'Cut-off peak')):
            points = [(i, v) for i, v in c.get(key) or [] if v is not None]
            if points:
                target.append({'role': ROLE_LET_THROUGH, 'element': None, 'curve': None,
                               'model': {'mode': constants.GRAPH_DATATYPE_FREE,
                                         'title': '{} {}'.format(name, label),
                                         'xval': [i*1000 for i, _v in points],
                                         'yval': [v*factor for _i, v in points]}})
        prearc = c.get('i2t_prearc')
        if isinstance(prearc, (int, float)) and not isinstance(prearc, bool) and prearc > 0:
            energy.append({'role': ROLE_PREARC, 'element': None, 'curve': None,
                           'model': _level('Pre-arcing I²t {} = {}'.format(label, _format_si(prearc, 'A²s')),
                                           prearc)})
    # The maximum operating I²t over the current-limiting range (needs the
    # breaking capacity), and a pre-arcing I²t derived from the cut-off
    # chart (never stored)
    if sc is not None and sc.i2t_source == 'operating':
        points = sc.i2t_points()
        if points:
            energy.append({'role': ROLE_LET_THROUGH, 'element': None, 'curve': None,
                           'model': {'mode': constants.GRAPH_DATATYPE_FREE,
                                     'title': 'Maximum operating I²t = {}'.format(_format_si(points[0][1], 'A²s')),
                                     'xval': [i*1000 for i, _v in points], 'yval': [v for _i, v in points]}})
    if sc is not None and sc.prearc_source == 'derived':
        energy.append({'role': ROLE_PREARC, 'element': None, 'curve': None,
                       'model': _level('Pre-arcing I²t derived from the cut-off chart = {}'.format(
                           _format_si(sc.i2t_prearc, 'A²s')), sc.i2t_prearc)})
    reference = prospective_items()
    if energy:
        energy.append({'role': ROLE_PROSPECTIVE, 'element': None, 'curve': None, 'model': reference['energy']})
    if peak:
        peak.append({'role': ROLE_PROSPECTIVE, 'element': None, 'curve': None, 'model': reference['peak']})
    graphs = {}
    if energy:
        graphs['energy'] = {'title': 'Let-through energy', 'x_limits': LT_CURRENT_LIMITS,
                            'y_limits': LT_ENERGY_LIMITS, 'x_label': 'PROSPECTIVE CURRENT IN AMPERES',
                            'y_label': 'I2t IN A2S', 'axes': AXES_ENERGY, 'items': energy}
    if peak:
        graphs['peak'] = {'title': 'Cut-off peak', 'x_limits': LT_CURRENT_LIMITS, 'y_limits': LT_PEAK_LIMITS,
                          'x_label': 'PROSPECTIVE CURRENT IN AMPERES', 'y_label': 'PEAK CURRENT IN AMPERES',
                          'axes': AXES_PEAK, 'items': peak}
    return {'rows': rows, 'graphs': graphs}
