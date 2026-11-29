"""Symbol pipeline and vector scenes (M7): schem_model -> SVG, ports, parity.

The rasterised parity test renders every sheet of every sample and coverage
project twice: the schematic layers through the legacy Cairo renderer, and
the generated scene SVG through rsvg-convert (librsvg, from the pixi
environment). Labels are excluded (font dependent); label positions come from
the same ``text_items`` code as the Cairo renderer.
"""

import glob
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import cairo
import numpy as np
import pytest

from gelectrical.model.project import ProjectModel
from gelectrical import persistence, undo
from gelectrical.core import constants
from gelectrical.elementmodel import registry
from gelectrical.symbols import render, scene
from gelectrical.symbols.geometry import layout_element

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECTS = sorted(glob.glob(os.path.join(ROOT, 'sample_files', '**', '*.gepro'), recursive=True)) + \
    sorted(glob.glob(os.path.join(ROOT, 'tests', 'projects', 'cov_*.gepro')))
SYMBOL_DIR = os.path.join(ROOT, 'gelectrical', 'symbols', 'svg')
SCALE = 2
# Share of ink pixels of either image without ink within one pixel in the other
PARITY_TOLERANCE = 0.001


def _load(path):
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, path)
    return project


# -- primitive conversion ------------------------------------------------------

@pytest.mark.parametrize('item, d, fill', [
    (['LINE', (0, 0), (0, 2), []], 'M 0 0 L 0 16', False),
    (['CURVE', (0, 0), (1, 0), (1, 1), (0, 1), [], 'thin'], 'M 0 0 C 8 0 8 8 0 8', False),
    (['RECT', (1, 1), 2, 3, True, []], 'M 8 8 L 24 8 L 24 32 L 8 32 Z', True),
    (['CIRCLE', (0, 0), 1, False, []], 'M 8 0 A 8 8 0 0 1 -8 0 A 8 8 0 0 1 8 0 Z', False),
    (['ARC', (0, 0), 1, 0, 90, []], 'M 8 0 A 8 8 0 0 1 0 8', False),
    (['ARC', (0, 0), 1, 270, 90, []], 'M 0 -8 A 8 8 0 0 1 0 8', False),
    (['ARC', (0, 0), 1, 0, 270, []], 'M 8 0 A 8 8 0 1 1 0 -8', False),
    (['PATH', (0, 0), True, [], 'normal', [['LINE', (1, 0)], ['LINE', (0, 1)]]], 'M 0 0 L 8 0 L 8 8 Z', True),
    (['PATH', (0, 0), False, [], 'thick', [['CURVE', (1, 0), (1, 1), (0, 1)], ['ARC', (0, 2), 1, 270, 90]]],
     'M 0 0 C 8 0 8 8 0 8 L 0 8 A 8 8 0 0 1 0 24', False),
])
def test_primitive_to_path(item, d, fill):
    (converted,) = scene.path_items([item])
    assert converted['d'] == d
    assert converted['fill'] is fill


def test_dash_and_width_codes():
    (item,) = scene.path_items([['LINE', (0, 0), (1, 0), (5, 3), 'thicker']])
    assert item['dash'] == [5.0, 3.0] and item['width'] == 'thicker'
    (item,) = scene.path_items([['LINE', (0, 0), (1, 0), [], 'unknown']])
    assert item['width'] == 'normal'


def test_horizontal_transform_matches_port_rotation():
    project = ProjectModel(stack=undo.Stack())
    element = registry.get_element_class('element_load')(project_settings=project.fields)
    element.x, element.y, element.orientation = 160, 320, 'horizontal'
    a, b, c, d, e, f = (float(v) for v in re.findall(r'-?[\d.]+', scene.transform(element)))
    for (lx, ly), (gx, gy) in zip(element.ports, element.get_ports_global()):
        lx, ly = lx*constants.M, ly*constants.M
        assert (a*lx + c*ly + e, b*lx + d*ly + f) == (gx, gy)


# -- symbol files ----------------------------------------------------------------

@pytest.mark.parametrize('code', list(registry.ELEMENT_MODELS))
def test_symbol_file_ports_match_element_class(code):
    path = os.path.join(SYMBOL_DIR, code + '.svg')
    assert os.path.exists(path), 'run tools/schematic/export.py symbols'
    root = ET.parse(path).getroot()
    ports = [(float(c.get('cx')), float(c.get('cy')))
             for c in root.iter('{http://www.w3.org/2000/svg}circle') if c.get('class') == 'eui-port']
    element = registry.get_element_class(code)(project_settings=ProjectModel(stack=undo.Stack()).fields)
    layout_element(element)  # update_symbol() may set the ports (fuse)
    assert ports == [tuple(float(v) for v in p) for p in element.get_ports()]
    assert root.get('data-code') == code


def test_symbol_files_are_up_to_date():
    from tools.schematic import export
    assert export.cmd_symbols(type('Args', (), {'check': True})()) == 0


# -- scenes ------------------------------------------------------------------------

def test_sheet_scene_identities_and_wires():
    project = _load(os.path.join(ROOT, 'sample_files', 'sample.gepro'))
    drawing_model = project.drawing_models[0]
    data = scene.sheet_scene(drawing_model, sheet_id='s0')
    assert data['id'] == 's0' and data['grid'] == constants.GRID_WIDTH
    assert [e['id'] for e in data['elements']] == ['e%d' % i for i in range(len(drawing_model.elements))]
    for entry, element in zip(data['elements'], drawing_model.elements):
        assert (entry['x'], entry['y'], entry['orientation']) == (element.x, element.y, element.orientation)
        assert entry['ports'] == [list(p) for p in element.get_ports_global()]
        if element.code == 'element_wire':
            assert entry['points'] == [list(p) for p in element.points]
    assert len(data['frame']) == 2  # title block, page border


def test_junctions_are_points_with_three_ports():
    project = _load(os.path.join(ROOT, 'tests', 'projects', 'cov_multisheet.gepro'))
    for drawing_model in project.drawing_models:
        for x, y in scene.sheet_scene(drawing_model)['junctions']:
            count = sum(1 for e in drawing_model.elements for p in e.get_ports_global() if tuple(p) == (x, y))
            assert count >= 3


def _gray(path):
    surface = cairo.ImageSurface.create_from_png(path)
    data = np.frombuffer(surface.get_data(), np.uint8).reshape(surface.get_height(), surface.get_stride())
    return data[:, 1:4*surface.get_width():4].astype(int)


def _near(mask):
    out = mask.copy()
    out[1:] |= mask[:-1]
    out[:-1] |= mask[1:]
    grown = out.copy()
    grown[:, 1:] |= out[:, :-1]
    grown[:, :-1] |= out[:, 1:]
    return grown


def _legacy_png(drawing_model, path):
    width = int(drawing_model.fields['page_width']['value']*SCALE)
    height = int(drawing_model.fields['page_height']['value']*SCALE)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    context = cairo.Context(surface)
    context.set_source_rgb(1, 1, 1)
    context.paint()
    context.scale(SCALE, SCALE)
    frame = (drawing_model.title_block, drawing_model.template)
    for element in frame + tuple(drawing_model.elements):
        tone = 'normal' if element in frame else scene.element_tone(element)
        for kind, model, color in layout_element(element):
            if kind == 'schem':
                render.render_schem(context, element, model, color or scene.DEFAULT_COLORS[tone]())
    surface.write_to_png(path)


@pytest.mark.skipif(shutil.which('rsvg-convert') is None, reason='rsvg-convert (librsvg) not installed')
@pytest.mark.parametrize('filename', PROJECTS, ids=os.path.basename)
def test_scene_svg_rasterises_like_cairo(filename, tmp_path):
    project = _load(filename)
    for page, drawing_model in enumerate(project.drawing_models):
        svg = tmp_path / ('%d.svg' % page)
        svg.write_text(scene.sheet_svg(scene.sheet_scene(drawing_model), text=False, junction_dots=False),
                       encoding='utf-8')
        legacy, converted = tmp_path / ('%d_cairo.png' % page), tmp_path / ('%d_svg.png' % page)
        _legacy_png(drawing_model, str(legacy))
        subprocess.run(['rsvg-convert', '-z', str(SCALE), '-o', str(converted), str(svg)], check=True)
        a, b = _gray(str(legacy)), _gray(str(converted))
        h, w = min(a.shape[0], b.shape[0]) - 1, min(a.shape[1], b.shape[1]) - 1  # page edge rounding
        ink_a, ink_b = a[:h, :w] < 128, b[:h, :w] < 128
        missing = (ink_a & ~_near(ink_b)).sum() + (ink_b & ~_near(ink_a)).sum()
        ink = ink_a.sum() + ink_b.sum()
        assert ink > 0
        assert missing/ink <= PARITY_TOLERANCE, '%s sheet %d: %d of %d ink pixels differ' % (
            os.path.basename(filename), page, missing, ink)
