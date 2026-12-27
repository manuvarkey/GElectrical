# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Protection coordination in the report (ADR 0078): which figures there are,
what they and their tables show, and the drawing"""

import base64
import math
from xml.etree import ElementTree

import pytest

from gelectrical.model import ruleinfo
from gelectrical.model.coordination import LEVEL_ROLES, coordination_dataset, voltage_bases
from gelectrical.model.coordinationstudy import GROUP_EARTH, GROUP_LABELS, _reasons, _verdict, study
from gelectrical.reports.coordinationgraph import BAD, NONE, OK, UNKNOWN, _hatch, _spread, build_plot, draw_plot
from gelectrical.reports.document.context import reference
from gelectrical.reports.document.sections import REGISTRY
from gelectrical.reports.document.sections import coordination as section_module
from gelectrical.reports.document.sections.coordination import _ka
from gelectrical.reports.document.specification import Section

from .test_report_sections import _project


@pytest.fixture(scope='module')
def sample():
    return _project('sample_files/sample.gepro')[1]


@pytest.fixture(scope='module')
def earthing():
    return _project('tests/projects/cov_earthing.gepro')[1]


def _blocks(context, **options):
    section = Section.parse({'id': 'coordination', 'kind': 'coordination', 'options': options})
    return REGISTRY['coordination'].build(context, section)


def _tables(blocks):
    """``{heading: rows of texts}``"""
    out, title = {}, None
    for block in blocks:
        if block.block == 'heading':
            title = block.text
        elif block.block == 'table':
            out[title] = [[cell.value for cell in row] for row in block.rows]
    return out


def _study(context):
    elements = context.analysis.network.base_elements
    return study(context.analysis, list(elements), context.settings['Simulation'], context.rules_settings), elements


@pytest.mark.parametrize('name', ['sample', 'earthing'])
def test_every_check_is_in_one_table(request, name):
    context = request.getfixturevalue(name)
    found, elements = _study(context)
    expected = sorted((reference(elements[c['device']]), GROUP_LABELS[c['group']], reference(elements[c['element']]),
                       c['verdict']) for c in found['checks'])
    tables = _tables(_blocks(context, final=True))
    shown = sorted((title.split(' - ')[0], *row[:3]) for title, rows in tables.items() for row in rows)
    assert shown == expected and expected


def test_final_circuits_without_a_failure_are_named_only(sample):
    blocks = _blocks(sample)
    # A1-Q3 protects two cables, and both pass
    assert 'A1-Q3' not in _tables(blocks) and 'A1-Q3' in _tables(_blocks(sample, final=True))
    assert blocks[0].paragraphs[1].endswith('no check fails: A1-Q3.')
    # From the supply down
    assert list(_tables(blocks)) == ['Q1', 'A1-Q1', 'A1-Q2', 'A2-Q1']


def test_devices_left_out_without_a_check_are_named():
    context = _project('tests/projects/cov_earth_faults.gepro')[1]
    found, elements = _study(context)
    notes = _blocks(context)[0].paragraphs
    left_out = notes[1].rstrip('.').split(': ')[1].split(', ')
    unchecked = {reference(elements[c['device']]) for c in found['checks'] if c['status'] == ruleinfo.NOT_CHECKED}
    expected = [name for name in left_out if name in unchecked]
    assert expected and notes[2] == 'Of these, a line could not be checked below: %s.' % ', '.join(expected)


def test_earth_fault_figures_are_an_option(earthing):
    assert {'Q1 - Earth faults', 'Q5 - Earth faults'} <= set(_tables(_blocks(earthing)))
    assert not any('Earth' in title for title in _tables(_blocks(earthing, ground=False)))


def test_values_of_the_table_are_those_of_the_results(sample):
    row = next(row for row in _tables(_blocks(sample))['A1-Q1'] if row[1] == 'A1-Q2')
    device = next(element for element in sample.elements.values() if element.fields.get('ref', {}).get('value') == 'A1-Q2')
    results = {code: device.res_fields[code]['value'] for code in ('ik_min_ka', 'ik_max_ka', 'sel_is_ka')}
    assert row[3:6] == pytest.approx(list(results.values()))
    assert row[2] == device.res_fields['sel_result']['value'] + ' selectivity'


def test_many_feeders_make_several_figures(sample, monkeypatch):
    monkeypatch.setattr(section_module, 'MAX_BELOW', 2)
    tables = _tables(_blocks(sample))
    assert [len(tables['A1-Q1 (%d of 2)' % part]) for part in (1, 2)] == [2, 1]


def test_small_currents_keep_their_figures():
    assert _ka(1.08).value == 0.00108 and _ka(1.08).decimals == 5
    assert _ka(18970).decimals == 2 and _ka(None) == ''
    # 0 is a value: an earth fault with no way back
    assert (_ka(0).value, _ka(0).decimals) == (0, 2)


# The figure

def _plot(context, device, ground=False):
    found, elements = _study(context)
    checks = [c for c in found['checks'] if reference(elements[c['device']]) == device
              and (c['group'] == GROUP_EARTH) == ground]
    keys = list(dict.fromkeys([checks[0]['device'], *(c['element'] for c in checks)]))
    chosen = {key: elements[key] for key in keys}
    base = voltage_bases(list(chosen.values()))[1]
    graphs = coordination_dataset(list(chosen.values()), 5, 50, base_kv=base)
    ranges = [item for item in found['ranges'] if item['ekey'] in chosen]
    return build_plot(graphs, checks, ranges, chosen, base, ground), checks, base


def test_figure_of_a_fuse_above_a_transformer(sample):
    plot, checks, base = _plot(sample, 'Q1')
    assert base == 0.415 and plot.x_label == 'Current at 0.415 kV (A)'
    # The bus trunking opens the peak graph with its limit, over the faults of the check
    assert [panel.label for panel in plot.panels] == ['Time (s)', 'Peak (A)']
    level, = plot.panels[1].levels
    assert level.badge == 'Ipk W5' and level.i_hi == pytest.approx(checks[-2]['strips'][0]['i_max_a'], rel=0.1)
    # The curve of the fuse is there twice: for an L-G fault it sees 1/sqrt(3)
    fuse = [curve for curve in plot.panels[0].curves if curve.closed and curve.colour == plot.names[0][1]]
    assert [curve.faint for curve in fuse] == [False, True]
    assert fuse[1].points[0][0]/fuse[0].points[0][0] == pytest.approx(math.sqrt(3), rel=1e-3)
    assert [bar.label for bar in plot.bars] == ['Q1 → A1-Q1', 'L-G, L-N', 'Q1 → T1', 'L-G, L-N', 'Q1 → W5', 'L-G, L-N']
    # The bars have the status and the ends of the strips, moved to the common voltage
    strip = next(c for c in checks if c['group'] == 'protection')['strips'][0]
    parts = [part for part in plot.bars[2].parts if part[2] != NONE]
    assert [part[2] for part in parts] == [{'protected': OK, 'not_protected': BAD, 'not_proven': UNKNOWN}[p['status']]
                                           for p in strip['intervals']]
    assert parts[0][0] == pytest.approx(strip['intervals'][0]['i_lo']*strip['vn_kv']/base)


def test_equal_curves_are_drawn_once(sample):
    plot, _checks, _base = _plot(sample, 'A1-Q1')
    assert [name for name, _colour, _device in plot.names] == ['A1-Q1 (Circuit Breaker)',
                                                              'A1-Q2, A1-Q3, A1-Q4 (Circuit Breaker)']
    assert len(plot.panels[0].curves) == 2 and len(plot.bars) == 3


def test_a_shared_curve_is_pale_above_the_largest_fault_of_its_devices(sample):
    found, elements = _study(sample)
    keys = {reference(element): key for key, element in elements.items() if 'ref' in element.fields}
    chosen = {keys[ref]: elements[keys[ref]] for ref in ('A1-Q2', 'A1-Q3', 'A1-Q4')}
    graphs = coordination_dataset(list(chosen.values()), 5, 50)
    faults = dict(zip(chosen, (3000, 9000, 6000)))
    ranges = [dict(item, ik_max_a=faults[item['ekey']]) for item in found['ranges'] if item['ekey'] in chosen]
    curve, = build_plot(graphs, [], ranges, chosen, None).panels[0].curves
    assert curve.fade_from == 9000


def test_earth_fault_figure_has_ground_and_line_curves(earthing):
    plot, _checks, _base = _plot(earthing, 'Q1', ground=True)
    # Q2 is an RCBO: its line and its residual current curve
    assert len(plot.panels) == 1 and len(plot.panels[0].curves) == 3
    assert plot.x_limits[0] == 0.01


def test_drawing_is_valid_svg_inside_its_page(sample):
    plot, _checks, _base = _plot(sample, 'Q1')
    root = ElementTree.fromstring(draw_plot(plot, ('Iosevka', 9)))
    width, height = map(float, root.get('viewBox').split()[2:])
    texts = root.findall('{http://www.w3.org/2000/svg}text')
    assert all(0 <= float(text.get('x')) <= width and 0 <= float(text.get('y')) <= height for text in texts)
    words = [text.text for text in texts]
    assert {'Ipk W5', '5 s', 'Q1 → T1', 'Time (s)', '10 k'} <= set(words)
    figure = next(block for block in _blocks(sample) if block.block == 'figure')
    assert base64.b64decode(figure.source.split(',')[1]).startswith(b'<svg')


def test_hatching_and_badges():
    # A square of 10: lines x + y = 5, 10, 15 with their ends on the sides
    lines = _hatch([(0, 0), (10, 0), (10, 10), (0, 10)]).split('M')[1:]
    assert len(lines) == 4 and lines[1] == '0 5L5 0'
    # Badges at the same place are moved apart, and stay inside
    tops = _spread([50, 50, 99], 10, 0, 100)
    assert tops[1] >= tops[0] + 10 and max(tops) <= 90 and min(tops) >= 0


# Words shared with the coordination view

def test_words_of_a_check():
    assert _verdict('selectivity', ruleinfo.WARNED, 'Partial') == 'Partial selectivity'
    assert _verdict('earth', ruleinfo.WARNED, 'Not proven') == 'Not proven'
    assert _verdict('protection', ruleinfo.FAILED, '') == 'Not protected'
    assert _verdict('starting', ruleinfo.FAILED, '') == 'Failed'
    assert _verdict('protection', ruleinfo.NOT_CHECKED, '') == 'Not checked'
    assert _reasons([], 'No fault current here') == ['No fault current here'] and _reasons([], '') == []


def test_symbols_of_limits(sample):
    """Short names of the limits, for the badges on the axis"""
    elements = {reference(element): element for element in sample.analysis.network.base_elements.values()
                if 'ref' in element.fields}
    chosen = [elements[ref] for ref in ('Q1', 'A1-Q1', 'W5', 'W2')]
    graphs = coordination_dataset(chosen, 5, 50)
    symbols = [item.get('symbol') for name in ('energy', 'peak') for item in graphs[name]['items']
               if item['role'] in LEVEL_ROLES]
    assert {'Icw²t W5', 'k²S² W2', '√2·Ii A1-Q1', 'Ipk W5'} <= set(symbols)
    assert None not in symbols
