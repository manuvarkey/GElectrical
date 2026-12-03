"""Report graphs written as plain SVG (ADR 0028)."""

import base64
import math
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

from gelectrical.core import constants
from gelectrical.reports.graph import Axis, GraphImage, format_tick

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SVG = '{http://www.w3.org/2000/svg}'


def protection_graph(models, figsize=(512, 384)):
    image = GraphImage(constants.GRAPH_PROT_CURRENT_LIMITS, constants.GRAPH_PROT_TIME_LIMITS,
                       'Q1 <protection>', 'Current (A)', 'Time (s)', graph_params={'marker': False})
    image.add_plots(models)
    return ET.fromstring(image.render_svg(figsize))


CURVE = {'mode': constants.GRAPH_DATATYPE_POLYGON, 'title': 'Breaker',
         'xval': [10, 100, 1000, 1000, 100, 10], 'yval': [100, 1, 0.01, 0.1, 10, 1000]}


def texts(root):
    return [''.join(element.itertext()) for element in root.iter(SVG + 'text')]


def title_lines(root):
    return [tspan.text for tspan in root.iter(SVG + 'tspan')]


def test_svg_is_well_formed_and_sized_like_the_former_figure():
    root = protection_graph([CURVE], figsize=(200, 200))
    assert root.tag == SVG + 'svg'
    assert root.get('width') == '180pt' and root.get('height') == '180pt'  # 200 px at 80 px/in
    assert 'Q1 <protection>' in texts(root)  # escaped in the SVG, intact when parsed


def test_title_keeps_line_breaks_and_wraps_to_the_figure():
    image = GraphImage(constants.GRAPH_PROT_CURRENT_LIMITS, constants.GRAPH_PROT_TIME_LIMITS,
                       'A long protection device heading that is wider than the figure\nSecond line\\nThird',
                       'Current (A)', 'Time (s)')
    image.add_plots([CURVE])
    root = ET.fromstring(image.render_svg((200, 200)))
    lines = title_lines(root)
    assert len(lines) > 3
    assert lines[-2:] == ['Second line', 'Third']
    size = float(root.get('font-size'))
    for line in lines:
        assert len(line)*size*0.6 <= 180 - 8  # estimated width inside the margins


def test_graph_text_is_one_point_below_the_report_text(monkeypatch):
    from gelectrical.core import style
    monkeypatch.setattr(style, 'REPORT_FONT_SIZE', 10)
    monkeypatch.setattr(style, 'REPORT_GRAPH_FONT_SIZE', 10)
    assert protection_graph([CURVE]).get('font-size') == '9'
    monkeypatch.setattr(style, 'REPORT_GRAPH_FONT_SIZE', 7)
    assert protection_graph([CURVE]).get('font-size') == '7'


def test_log_axes_label_decades():
    labels = texts(protection_graph([CURVE]))
    for label in ('1', '10', '100', '1,000', '10,000', '100,000', '0.01', '0.1'):
        assert label in labels


def test_linear_ticks_are_round_numbers():
    axis = Axis(constants.GRAPH_LOAD_CURRENT_LIMITS, [])
    major, minor = axis.ticks(150, 20)
    assert major == [0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5]
    assert minor and all(0 < value < 1.5 for value in minor)


def test_nan_limits_autoscale_to_the_data():
    axis = Axis((math.nan, math.nan), [2, 4, 6])
    assert axis.low < 2 and axis.high > 6


def test_legend_only_with_several_data_sets():
    marker = {'mode': constants.GRAPH_DATATYPE_MARKER, 'title': 'Isc', 'xval': [5000, 5000], 'yval': [0.01, 3600]}
    assert 'Breaker' not in texts(protection_graph([CURVE]))
    labels = texts(protection_graph([CURVE, marker]))
    assert 'Breaker' in labels and 'Isc' in labels


def test_missing_values_break_lines_and_every_mode_renders():
    models = [{'mode': mode, 'title': str(mode), 'xval': [1, 2, math.nan, 4], 'yval': [1, 2, 3, None]}
              for mode in (constants.GRAPH_DATATYPE_FREE, constants.GRAPH_DATATYPE_PROFILE,
                           constants.GRAPH_DATATYPE_POLYGON, constants.GRAPH_DATATYPE_MARKER)]
    image = GraphImage((0, 5, 1), (0, 5, 1), graph_params={})
    image.add_plots(models)
    ET.fromstring(image.render_svg())


def test_embedded_image_is_svg_data_uri():
    image = GraphImage(constants.GRAPH_LOAD_TIME_LIMITS, constants.GRAPH_LOAD_CURRENT_LIMITS)
    image.add_plots(constants.DEFAULT_LOAD_PROFILE['load_prof_1'][1])
    tag = image.get_embedded_html_image(figsize=(500, 175))
    assert tag.startswith("<img src='data:image/svg+xml;base64,")
    ET.fromstring(base64.b64decode(tag.split(',', 1)[1].rstrip("'/>")))
    with pytest.raises(ValueError):
        image.get_embedded_html_image(file_format='png')


def test_tick_format_matches_the_former_formatter():
    assert [format_tick(v) for v in (0.01, 1000, 1e5, 1.25, -0.0)] == ['0.01', '1,000', '100,000', '1.25', '0']


def test_reports_do_not_import_matplotlib():
    code = ("import sys; sys.modules['gi'] = None; "
            "import gelectrical.reports.export, gelectrical.reports.tables, gelectrical.reports.graph, "
            "gelectrical.core.fonts as f; f.system_font_families(); "
            "print('matplotlib' in sys.modules); sys.exit(1 if 'matplotlib' in sys.modules else 0)")
    proc = subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr[-2000:]
