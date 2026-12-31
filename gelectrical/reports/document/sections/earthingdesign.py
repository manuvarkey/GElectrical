#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2026 Manu Varkey <manuvarkey@gmail.com>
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
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Earthing design: each layout with its electrodes, earth resistances and
touch and step voltages (ADR 0080). A project without layouts has no such
section."""

from types import SimpleNamespace

import numpy as np

from ....core import constants, style
from ....design.earthing import backfill as backfills, layout as layouts, measurements as soil_measurements, permissible, \
    results, soilsection, solver, voltagemaps
from ....design.registry import readable
from ..content import Cell, Figure, Heading, KeyValues, Row, Table, TableColumn, Text
from .base import Option, SectionKind

METHOD_NOTE = ('The resistances are calculated for %s, with each earth network at one voltage throughout. The '
               'resistance of an earth network is to remote earth, with the other earth networks of the layout in '
               'place but without a current of their own.')
TRANSFER_NOTE = ('The transfer resistance is the voltage that 1 A in one earth network causes in the other one through '
                 'the soil. The network analysis uses it too.')
IS3043_NOTE = ('The touch voltage is that without a person, which is higher than the voltage across the body, so the '
               'comparison with the limit is on the safe side.')
ISOLATED_NOTE = ('Isolated metal has no connection to an earth network. Its voltage is the average of the surface potential '
                 'along it, for metal that is connected over its whole length and stands on the ground at regular distances. '
                 'This is an estimate: a touch voltage close to the limit needs a check with the posts as electrodes.')
UNEARTHED_NOTE = ('Equipment is listed as isolated metal. Electrical equipment must be earthed, because a fault inside it '
                  'can put a much higher voltage on it.')
DENSITY_NOTE = ('The average is the current of the electrode divided by its surface in the soil. Limit of %s for the soil '
                'resistivity and the fault duration above: %s. Above it the soil dries out during the fault, and '
                'the resistance of the electrode rises.')
DENSITY_PEAK_NOTE = ('The highest value is that of one element, near the ends and edges. It depends on the element size and '
                     'is not compared with the limit.')
LAYERS_NOTE = ('The part of an electrode in each soil layer is compared with the limit of that layer, as the current gathers in '
               'the layer that conducts better. The standards state the limit for a whole electrode, so this is the stricter '
               'reading.')
BACKFILL_NOTE = ('The resistances are those of each electrode as if it were the only one. The effect of the backfill on the whole '
                 'layout is smaller. A trench is calculated as a round one with the same cross-section. The resistance of a plate in a '
                 'pit can be up to 6 % too low if the backfill conducts better than the soil.')
METAL_NOTE = ('With backfill the surface is the edge of the backfill, where the soil starts and the limit applies.')
METAL_VALUE_NOTE = ('The current density at the metal inside the backfill is for information only: the limits of the standards are '
                    'for soil.')
CONCRETE_NOTE = ('A very high current turns the moisture in the concrete into steam and can split it. The highest current is that of '
                 'IEEE 80, Figure 26, for soil of %g to %g Ω·m. It does not depend on the time of the fault.'
                 % backfills.FIGURE_26_RHO)
SECTION_NOTE = 'Depths are to scale, horizontal distances are not.'
PROFILE_NOTE = ('The curve of the touch voltage is for metal at every place along the line. The table and the map count '
                'only the places where connected metal can be reached.')
STALE_NOTE = ('The layout has changed since the last calculation. Its results are left out until the calculation is run '
              'again.')
OLD_FAULT_NOTE = ('Attention: these earth currents and the fault duration are from an earlier network analysis. The '
                  'present one has no earth fault with these values. Choose the fault again on the Design tab to use '
                  'its present values.')
PROFILE_SIZE = (532, 260)   # pixels of 0.9 pt: the width of the text on an A4 page; with the legend below


def _profile_figure(context, layout, x, profile, names, xlabel, offset=0.0):
    """Chart of the surface potential, touch and step voltage along a line
    (:func:`voltagemaps.profile` or the line of :func:`voltagemaps.report_maps`),
    with the limits as dashed lines, the electrodes as lines in the colour of
    their earth network, fences as grey lines, and buildings, equipment and
    areas shaded. ``offset`` is the x value of the start of the line (the
    places are measured from it)."""
    from ...graph import GraphImage
    curves = [('Surface potential', profile['potential']),
              ('Touch voltage of %s' % names[profile['network']], profile['touch']),
              ('Step voltage', profile['step'])]
    models = [{'mode': constants.GRAPH_DATATYPE_PROFILE, 'title': title, 'xval': list(map(float, x)),
               'yval': list(map(float, values))} for title, values in curves]
    ends = [float(x[0]), float(x[-1])]
    levels = [(title, value) for title, value in (('Limit of the touch voltage', profile['limits']['touch']),
                                                  ('Limit of the step voltage', profile['limits']['step']))
              if value is not None]
    models += [{'mode': constants.GRAPH_DATATYPE_MARKER, 'title': title, 'xval': ends, 'yval': [value, value]}
               for title, value in levels]
    top = max([float(np.nanmax(values)) for _title, values in curves] + [value for _title, value in levels])
    graph = GraphImage(ends, [0, 1.1*top], '', xlabel, 'Voltage (V)',
                       graph_params={'marker': False, 'legend': 'below'}, font=context.graph_font)
    graph.add_plots(models)
    graph.add_places(*_places(layout, profile['crossings'], offset))
    return Figure(graph.data_url(figsize=PROFILE_SIZE))


def _place_names(layout):
    """Names of the electrodes and outlines by uid: the typed name, or the kind"""
    names = {item['uid']: item['values']['name'] or layouts.ELECTRODE_TYPES[item['type']].name
             for item in layout['electrodes']}
    names.update({item['uid']: item['name'] or layouts.OUTLINE_KINDS[item['kind']] for item in layout['outlines']})
    return names


def _places(layout, crossings, offset=0.0):
    """``(marks, spans)`` for :meth:`GraphImage.add_places`: the electrodes in
    the colour of their earth network and fences as marks, the other outlines
    as spans; at ``offset`` + their distance from the start of the line"""
    from ...earthingplan import network_color
    names = _place_names(layout)
    networks = {item['uid']: item.get('network') for item in layout['electrodes']}
    marks = [(offset + item['at'], names[item['uid']], network_color(layout, networks[item['uid']]))
             for item in crossings['electrodes']]
    marks += [(offset + item['from'], names[item['uid']], None) for item in crossings['outlines']
              if item['from'] == item['to']]
    spans = [(offset + item['from'], offset + item['to'], names[item['uid']]) for item in crossings['outlines']
             if item['from'] != item['to']]
    return marks, spans


def _places_text(layout, crossings):
    """The electrodes and outlines along a line, as a sentence with their distances from A"""
    names = _place_names(layout)
    parts = ['%s at %.1f m' % (names[item['uid']], item['at']) for item in crossings['electrodes']]
    parts += ['%s at %.1f m' % (names[item['uid']], item['from']) if item['from'] == item['to'] else
              '%s from %.1f to %.1f m' % (names[item['uid']], item['from'], item['to'])
              for item in crossings['outlines']]
    return 'Along the line: %s.' % '; '.join(parts) if parts else ''


def _in_analysis(analysis, layout):
    """False if the analysis has worked out earth faults, but none of them with the currents of the layout (phasors
    ``{uid: [real, imaginary]}`` stored with six decimals) and the fault duration it uses"""
    faults = analysis.earthing.network_currents if analysis is not None else {}

    def same(node, currents):
        return (all(abs(complex(*value) - currents.get(uid, 0)) <= 1e-5 for uid, value in layout['currents'].items())
                and (layout['values']['fault_time_from'] == layouts.TIME_OWN
                     or layout['fault']['t_s'] == analysis.hv_faults.fault_time(node)[0]))
    return not faults or any(same(node, currents) for node, currents in faults.items())


def _cm(value):
    return '%g m' % value


def _conductor(values):
    if values['conductor'] == layouts.CONDUCTOR_ROUND:
        return 'round, diameter %g mm' % values['diameter']
    return 'strip, width %g mm' % values['width']


def electrode_size(item):
    """Size of an electrode in words"""
    values = item['values']
    if item['type'] == 'rod':
        return 'Length %s, diameter %g mm' % (_cm(values['length']), values['diameter'])
    if item['type'] == 'plate':
        return '%s x %s, %s' % (_cm(values['width']), _cm(values['height']), values['position'].lower())
    if item['type'] == 'strip':
        points = np.array(item['points'])
        length = float(np.sum(np.hypot(*np.diff(points, axis=0).T)))
        return 'Length %.2f m, %s' % (length, _conductor(values))
    return '%s x %s, %d x %d conductors, %s' % (_cm(values['length_x']), _cm(values['length_y']), values['n_x'],
                                                values['n_y'], _conductor(values))


def _backfill_text(item):
    """The backfill of an electrode in words"""
    backfill = backfills.backfill_of(item)
    size = ' x '.join('%g' % value for value in backfill.size)
    what = {1: 'hole of %s m diameter', 2: 'trench of %s m', 3: 'pit of %s m'}[len(backfill.size)] % size
    material = 'Material of' if backfill.material == layouts.BACKFILL_OWN else backfill.material + ','
    return '%s %s Ω·m, %s' % (material, layouts.plain(backfill.rho), what)


def _place(item):
    if item['type'] == 'strip':
        (xa, ya), (xb, yb) = item['points'][0], item['points'][-1]
        return '(%g, %g) to (%g, %g)' % (xa, ya, xb, yb)
    text = '(%g, %g)' % (item['values']['x'], item['values']['y'])
    angle = item['values'].get('angle')
    return text + (', turned %g deg' % angle if angle else '')


def _columns(*columns):
    return tuple(TableColumn(title, right=right, width=width) for title, width, right in columns)


class EarthingDesignSection(SectionKind):
    kind = 'earthing_design'
    label = 'Earthing design'
    default_title = 'Earthing Design'
    options = (Option('maps', 'Print the voltage maps', True,
                      tooltip='Surface potential, touch voltage and step voltage on the plan.'),)

    def build(self, context, section):
        if not readable(context.designs, layouts.MODULE):
            return None
        project = SimpleNamespace(fields=context.settings, designs=context.designs)
        items = layouts.layouts(project)
        if not items:
            return None     # reports of projects without a layout do not change
        blocks = []
        for index, layout in enumerate(items, 1):
            blocks += self._layout(context, project, layout, 'earthing-design-%d' % index, section.option('maps'))
        return blocks

    def _layout(self, context, project, layout, anchor, with_maps):
        from ... import earthingplan
        names = {uid: context.earth_networks[uid]['name'] for uid in layout['networks']}
        values = layout['values']
        font = (context.graph_font or (style.REPORT_GRAPH_FONT_FACE,))[0]

        # Step 1: design data
        limits = permissible.voltages(project, layout)
        t_s, basis = layouts.fault_time(layout)
        ground = layouts.soil(project, layout)
        layered = layouts.is_layered(ground)
        if layered:
            rows = [Row('Soil resistivity of the upper layer', Cell(ground.rho, 'Ohm.m')),
                    Row('Soil resistivity of the lower layer', Cell(ground.rho_lower, 'Ohm.m')),
                    Row('Depth of the upper layer', Cell(ground.layer_depth, 'm'))]
        else:
            rows = [Row('Soil resistivity (uniform)', Cell(ground.rho, 'Ohm.m'))]
        rows += [Row('Limits of the touch and step voltage', Cell(values['limit'])),
                 Row('Fault duration', Cell(layouts.time_text(t_s))), Row('Fault duration from', Cell(basis))]
        if limits['touch'] is not None:
            rows.append(Row('Permissible touch voltage', Cell(limits['touch'], 'V', decimals=0)))
        if limits['step'] is not None:
            rows.append(Row('Permissible step voltage', Cell(limits['step'], 'V', decimals=0)))
        for layer, limit in (permissible.density(project, layout)[0] or {}).items():
            where = 'the electrodes' if not layered else 'electrodes in the %s layer' % layer
            rows.append(Row('Permissible current density at %s' % where, Cell(limit, 'A/m²', decimals=0)))
        if values['surface_layer'] and values['limit'] in (layouts.LIMIT_IEEE80_50, layouts.LIMIT_IEEE80_70):
            rows.append(Row('Surface layer', Cell('%g Ohm.m, %g m thick' % (values['surface_rho'],
                                                                           values['surface_thickness']))))
        blocks = [Heading(values['name'], anchor), KeyValues(tuple(rows))]
        if layered:
            blocks += [Heading('Section through the soil', anchor + '-soil', 4),
                       Figure(earthingplan.data_url(earthingplan.soil_svg(soilsection.drawing(layout, ground), font))),
                       Text((soilsection.reach_text(layout, ground), SECTION_NOTE), 'note')]

        blocks += self._measurements(context, layout, anchor)

        # Step 2: plan and electrodes
        if layout['electrodes'] or layout['outlines']:
            blocks += [Heading('Plan', anchor + '-plan', 4),
                       Figure(earthingplan.data_url(earthingplan.plan_svg(layout, names, font=font)))]
        if layout['electrodes']:
            blocks.append(Table('design-electrodes', _columns(
                ('Sl.No.', 7, False), ('Electrode', 18, False), ('Earth network', 17, False), ('Size', 28, False),
                ('Depth (m)', 9, True), ('Place X, Y (m)', 21, False)),
                tuple((Cell(k), Cell(item['values']['name'] or layouts.ELECTRODE_TYPES[item['type']].name),
                       Cell(names[item['network']]), Cell(electrode_size(item)), Cell(item['values']['depth']),
                       Cell(_place(item))) for k, item in enumerate(layout['electrodes'], 1)), style='fixed'))

        blocks += self._backfill_problems(layout, ground)

        # Step 3: resistances
        solution = layout['solution']
        if not solution:
            return blocks + [Text(('The earth resistances of this layout have not been calculated.',), 'placeholder')]
        if not layouts.is_current(project, layout):
            return blocks + [Text((STALE_NOTE,), 'placeholder')]
        blocks += [Heading('Earth resistances', anchor + '-resistances', 4), *self._resistances(context, layout, names, layered),
                   *self._backfill(project, layout, anchor)]
        if any(layouts.phasors(layout['currents']).values()):
            # The solution in memory, or worked out again (only the matrix is stored in the project)
            solved = solver.remembered(solution['hash'])
            if solved is None:
                solved = solver.solve(project, layout)
                solver.remember(solved)
            blocks += self._densities(project, layout, solved, names, anchor)
            blocks += self._voltages(context, project, layout, solved, names, limits, anchor, with_maps, font)
        return blocks

    @staticmethod
    def _backfill_problems(layout, ground):
        """What to know about the backfill, or what is wrong with it"""
        texts = [text for text, _uids in backfills.problems(layout) + backfills.layout_warnings(layout, ground)]
        return [Text(tuple(text[0].upper() + text[1:] for text in texts), 'note')] if texts else []

    @staticmethod
    def _backfill(project, layout, anchor):
        """The backfill of the electrodes, its effect, and the check of concrete"""
        items = [(k, item) for k, item in enumerate(layout['electrodes'], 1) if backfills.backfill_of(item)]
        if not items:
            return []
        alone = layout['solution']['alone']
        # The current density and the check of the concrete need earth currents
        density = results.densities(project, layout, layout['currents'])
        checks = backfills.concrete(project, layout, results.electrode_currents(layout, layout['currents']) or {}) if density else {}
        rows = []
        for k, item in items:
            uid = item['uid']
            cells = [Cell(k), Cell(item['values']['name'] or layouts.ELECTRODE_TYPES[item['type']].name),
                     Cell(_backfill_text(item)), *(Cell(value, decimals=2, fixed=True) for value in alone[uid])]
            if density:
                cells.append(Cell(density['metal'].get(uid, ''), decimals=0, fixed=True))
            if checks:
                # A warning only: IEEE 80 gives the highest current as an estimate
                check = checks.get(uid)
                status = 'warning' if check and check['ok'] is False else ''
                limit = '' if check is None else 'not checked' if check['limit'] is None else check['limit']
                cells += [Cell(check['current'] if check else '', decimals=1, fixed=True, status=status),
                          Cell(limit, decimals=1, fixed=True)]
            rows.append(tuple(cells))
        columns = [('Sl.No.', 7, False), ('Electrode', 16, False),
                   ('Backfill', 77 - 13*2 - (13 if density else 0) - (24 if checks else 0), False),
                   ('With backfill (Ω)', 13, True), ('Without backfill (Ω)', 13, True)]
        columns += [('At the metal (A/m²)', 13, True)] if density else []
        columns += [('Current (A)', 11, True), ('Highest, concrete (A)', 13, True)] if checks else []
        notes = [BACKFILL_NOTE, *([METAL_VALUE_NOTE] if density else []), *([CONCRETE_NOTE] if checks else [])]
        found = backfills.left_out(layout) + backfills.concrete_warnings(layout, checks)
        notes += [text[0].upper() + text[1:] for text, _uids in found]
        return [Heading('Backfill', anchor + '-backfill', 4),
                Table('design-backfill', _columns(*columns), tuple(rows), style='fixed'), Text(tuple(notes), 'note')]

    def _measurements(self, context, layout, anchor):
        """Readings of the soil with four pins, their chart and the two layers found from them"""
        found = soil_measurements.evaluate(layout)
        if not found['readings']:
            return []
        # Step 1: the readings. What was calculated from the reading is named in the note
        rows = tuple((Cell(k), Cell('Yes' if item['use'] else 'No'), Cell(item['spacing']),
                      Cell(layouts.plain(item['resistance'])), Cell(layouts.plain(item['resistivity'])),
                      Cell('' if item['difference'] is None else '%+.1f' % item['difference']))
                     for k, item in enumerate(found['readings'], 1))
        values = layout['measurements']['values']
        measured = values['reading'].lower()
        note = ['Four-pin test (Wenner). The %s was measured; the other value is calculated.' % measured]
        if values['pin_depth']:
            note.append('Depth of the pins: %g m.' % values['pin_depth'])
        if values['conditions']:
            note.append('Date and condition of the soil: %s.' % values['conditions'].rstrip('.'))
        note.append('Difference: + if the reading is above the curve of the soil found.')
        blocks = [Heading('Soil measurements', anchor + '-measurements', 4),
                  Table('design-measurements', _columns(
                      ('Sl.No.', 10, False), ('Used', 10, False), ('Spacing (m)', 18, True), ('Resistance (Ohm)', 21, True),
                      ('Resistivity (Ohm.m)', 21, True), ('Difference from curve (%)', 20, True)), rows, style='fixed'),
                  Text(tuple(note), 'note'), self._measurement_figure(context, found)]
        # Step 2: the soil found, and what to know about it
        soil = found['soil']
        if soil:
            blocks += [KeyValues((Row('Upper layer found', Cell(layouts.plain(soil['rho_upper']), 'Ohm.m')),
                                  Row('Lower layer found', Cell(layouts.plain(soil['rho_lower']), 'Ohm.m')),
                                  Row('Depth of the upper layer found', Cell(layouts.plain(soil['layer_depth']), 'm')),
                                  Row('Largest difference between readings and curve',
                                      Cell('%.1f' % found['largest'], '%')))),
                       Text(tuple(found['notes']), 'note')]
        messages = [message['text'] for message in found['messages']]
        return blocks + [Text((*messages, soil_measurements.origin(layout)['text']), 'note')]

    @staticmethod
    def _measurement_figure(context, found):
        """Chart of the measured resistivity against the spacing, with the curve of the soil found"""
        from ...graph import GraphImage
        models = []
        if found['curve']:
            x, y = zip(*found['curve'])
            models.append({'mode': constants.GRAPH_DATATYPE_PROFILE, 'title': 'Curve of the soil found', 'xval': x, 'yval': y})
        for title, used in (('Readings used', True), ('Readings not used', False)):
            readings = [item for item in found['readings'] if item['use'] == used]
            if readings:
                models.append({'mode': constants.GRAPH_DATATYPE_FREE, 'title': title, 'hollow': not used,
                               'xval': [item['spacing'] for item in readings],
                               'yval': [item['resistivity'] for item in readings]})
        limits = [[*found['ranges'][axis], 0, 'log'] for axis in ('spacing', 'resistivity')]
        graph = GraphImage(*limits, '', 'Spacing (m)', 'Resistivity (Ohm.m)',
                           graph_params={'marker': False, 'legend': 'below'}, font=context.graph_font)
        graph.add_plots(models)
        return Figure(graph.data_url(figsize=PROFILE_SIZE))

    def _resistances(self, context, layout, names, layered):
        solution = layout['solution']
        uids, r = solution['networks'], solution['r']
        currents = layouts.shown_currents(layout['currents'])
        rises = results.network_voltages(layout, layout['currents'])
        has_currents = any(currents.values())
        rows = tuple((Cell(names[uid]), Cell(r[k][k], decimals=3, fixed=True),
                      Cell(currents.get(uid, 0.0) if has_currents else '', decimals=1),
                      Cell(rises[uid] if has_currents else '', decimals=0, fixed=True)) for k, uid in enumerate(uids))
        blocks = [Table('design-resistances', _columns(
            ('Earth network', 37, False), ('Resistance (Ohm)', 21, True), ('Earth current (A)', 21, True),
            ('UE (V)', 21, True)), rows, style='fixed')]
        if layout['fault'] and has_currents:
            blocks.append(Text(('Earth currents: line-to-earth fault at %s, %.3g kA.'
                                % (layout['fault']['name'], layout['fault']['i_k1_ka']),), 'note'))
            if not _in_analysis(context.analysis, layout):
                blocks.append(Text((OLD_FAULT_NOTE,), 'note'))
        if any(value < 0 for value in currents.values()):
            blocks.append(Text(('A negative earth current flows from the soil back into the earth network.',), 'note'))
        pairs = tuple((Cell('%s - %s' % (names[a], names[uids[m]])), Cell(r[k][m], decimals=3, fixed=True))
                      for k, a in enumerate(uids) for m in range(k + 1, len(uids)))
        if pairs:
            blocks += [Table('design-transfer', _columns(('Earth networks', 70, False),
                                                         ('Transfer resistance (Ohm)', 30, True)), pairs, style='fixed'),
                       Text((TRANSFER_NOTE,), 'note')]
        check = solution['check']
        accuracy = '%d elements.' % solution['elements']
        if check is not None:
            accuracy += ' With elements of twice the size the resistances differ by up to %.2g %%.' % (100*check)
        if check is None or check > solver.CHECK_LIMIT:
            accuracy += ' The result still depends on the element size: use a smaller one.'
        return blocks + [Text((METHOD_NOTE % ('soil in two layers' if layered else 'uniform soil'), accuracy), 'note')]

    def _metal_parts(self, layout, names, found, limit):
        """Highest touch voltage of each outline that is checked"""
        rows, isolated = [], False
        for item in layout['outlines']:
            if item['uid'] not in found:
                continue
            result = found[item['uid']]
            loose = item['network'] is None
            isolated = isolated or loose
            status = '' if limit is None else 'passed' if result['value'] <= limit else 'failed'
            rows.append((Cell(item['name'] or layouts.OUTLINE_KINDS[item['kind']]),
                         Cell('Isolated metal' if loose else names[item['network']]),
                         Cell(result['metal'], decimals=0, fixed=True),
                         Cell(result['value'], decimals=0, fixed=True, status=status),
                         Cell('(%.1f, %.1f)' % tuple(result['at']))))
        if not rows:
            return []
        blocks = [Table('design-metal', _columns(
            ('Metal part or area', 24, False), ('Connected to', 22, False), ('Voltage of the metal (V)', 18, True),
            ('Highest touch voltage (V)', 18, True), ('Place X, Y (m)', 18, False)), tuple(rows), style='fixed')]
        notes = [ISOLATED_NOTE] if isolated else []
        if layouts.unearthed_equipment(layout):
            notes.append(UNEARTHED_NOTE)
        return blocks + ([Text(tuple(notes), 'note')] if notes else [])

    def _densities(self, project, layout, solved, names, anchor):
        """Current density of each electrode for the earth currents of the layout"""
        density = results.densities(project, layout, layout['currents'])
        if density is None:
            return []
        peaks = results.highest_element_densities(layout, solved, layout['currents'])
        limits = permissible.density(project, layout)[0]
        layered = layouts.is_layered(layouts.soil(project, layout))
        # One row for each electrode; with two soil layers one for its part in each layer
        rows = []
        for k, item in enumerate(layout['electrodes'], 1):
            for layer, part in density['parts'].get(item['uid'], {}).items():
                status = '' if limits is None else 'failed' if part['value'] > part['limit'] else 'passed'
                rows.append((Cell(k), Cell(item['values']['name'] or layouts.ELECTRODE_TYPES[item['type']].name),
                             Cell(names[item['network']]), *([Cell(layer.capitalize())] if layered else []),
                             Cell(part['surface'], decimals=3, fixed=True),
                             Cell(part['value']*part['surface'], decimals=1, fixed=True),
                             Cell(part['value'], decimals=0, fixed=True, status=status),
                             Cell(peaks[item['uid']][layer], decimals=0, fixed=True)))
        if limits is None:
            notes = [density['note']]
        elif len(limits) == 1:
            notes = [DENSITY_NOTE % (density['standard'], '%.0f A/m²' % limits['upper'])]
        else:
            notes = [DENSITY_NOTE % (density['standard'], '%.0f A/m² in the upper and %.0f A/m² in the lower layer'
                                     % (limits['upper'], limits['lower'])), LAYERS_NOTE]
        if density['metal']:
            notes.append(METAL_NOTE)
        return [Heading('Current density of the electrodes', anchor + '-density', 4),
                Table('design-density', _columns(
                    ('Sl.No.', 7, False), ('Electrode', 18, False), ('Earth network', 17, False),
                    *([('Soil layer', 10, False), ('Surface (m²)', 11, True), ('Current (A)', 11, True),
                       ('Average (A/m²)', 13, True), ('Highest (A/m²)', 13, True)] if layered else
                      [('Surface (m²)', 13, True), ('Current (A)', 13, True), ('Average (A/m²)', 16, True),
                       ('Highest (A/m²)', 16, True)])),
                    tuple(rows), style='fixed'), Text((*notes, DENSITY_PEAK_NOTE), 'note')]

    def _voltages(self, context, project, layout, solved, names, limits, anchor, with_maps, font):
        """Touch and step voltages for the earth currents of the layout"""
        from ... import earthingplan
        # Step 1: the voltages on the ground
        maps, profile = voltagemaps.report_maps(project, layout, solved, layout['currents'])

        # Step 2: the highest values against the limits
        rows = []
        for kind, title in voltagemaps.MAPS.items():
            item, limit = maps[kind], limits.get(kind)
            if item['max'] is None:
                continue
            # The touch voltage everywhere is no check: nothing need be there to touch, and it grows with the map
            checked = limit is not None and not (kind == 'touch' and item['everywhere'])
            status = '' if not checked else 'passed' if item['max'] <= limit else 'failed'
            rows.append((Cell(title), Cell(item['max'], decimals=0, fixed=True, status=status),
                         Cell('' if limit is None else limit, decimals=0, fixed=True),
                         Cell('(%.1f, %.1f)' % tuple(item['at']))))
        blocks = [Heading('Touch and step voltages', anchor + '-voltages', 4),
                  Table('design-voltages', _columns(('Voltage', 37, False), ('Highest (V)', 21, True), ('Limit (V)', 21, True),
                                                    ('Place X, Y (m)', 21, False)), tuple(rows), style='fixed')]
        found = maps['touch']['outlines']
        notes = []
        if maps['touch']['everywhere']:
            notes.append('No outline is connected to an earth network, so the touch voltage is that of %s at every place%s. '
                         'It is not compared with the limit, as nothing need be there to touch.'
                         % (names[profile['network']],
                            ', and that of the isolated metal within %g m of it' % voltagemaps.TOUCH_REACH if found else ''))
        else:
            notes.append('The touch voltage is checked within %g m of the metal parts below, and in the areas to check.'
                         % voltagemaps.TOUCH_REACH)
        if layout['values']['limit'] == layouts.LIMIT_IS3043:
            notes.append(IS3043_NOTE)
        if limits['note']:
            notes.append(limits['note'])
        blocks.append(Text(tuple(notes), 'note'))
        blocks += self._metal_parts(layout, names, found, limits['touch'])

        # Step 3: voltages along a line through the place of the highest touch voltage, and along the lines kept
        # in the layout
        blocks += [Heading('Voltages along the line Y = %.1f m' % profile['y'], anchor + '-line', 4),
                   _profile_figure(context, layout, profile['x'], profile, names, 'X (m)', float(profile['x'][0]))]
        if not maps['touch']['everywhere']:
            blocks.append(Text((PROFILE_NOTE,), 'note'))
        for number, item in enumerate(layout['lines'], 1):
            line = voltagemaps.profile(project, layout, solved, layout['currents'], *item['points'])
            (xa, ya), (xb, yb) = item['points']
            limits_text = ', '.join('%s %.0f V' % (name, value) for name, value in
                                    (('touch voltage', line['limits']['touch']), ('step voltage', line['limits']['step']))
                                    if value is not None)
            notes = ['From A (%.1f, %.1f) to B (%.1f, %.1f), %.1f m. Touch voltage of %s at every point.'
                     % (xa, ya, xb, yb, line['distance'][-1], names[line['network']])]
            if limits_text:
                notes.append('Limits: %s.' % limits_text)
            places = _places_text(layout, line['crossings'])
            if places:
                notes.append(places)
            blocks += [Heading('Voltages along %s' % (item['name'] or 'line %d' % number), '%s-line-%d' % (anchor, number),
                               4),
                       _profile_figure(context, layout, line['distance'], line, names, 'Distance from A (m)'),
                       Text(tuple(notes), 'note')]

        # Step 4: the maps
        for kind, title in voltagemaps.MAPS.items() if with_maps else ():
            if maps[kind]['max'] is None:
                continue
            # The legend is part of the image, so that both are on one page with the heading
            blocks += [Heading(title, '%s-%s' % (anchor, kind), 4),
                       Figure(earthingplan.data_url(earthingplan.plan_svg(layout, names, maps[kind], font)))]
        return blocks
