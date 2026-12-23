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

"""Graph pages of the analysis export (ADR 0067): a network drawn as a tree
of symbols with captions and tooltips, as one HTML file.

The page needs no other file and no internet connection: the drawing is an
SVG laid out here, with a small script for zoom, pan and tooltips. What the
symbols stand for comes from the caller (:mod:`.networkgraphs`); this module
only places and draws them."""

import html
import json
import math
from dataclasses import dataclass, field

# Size of a symbol, distance between the rows and between columns (px)
SYMBOL = 32
ROW = 84
GAP = 26
PORT, TRACK = 24, 14   # column and row of a line that closes a loop
TITLE_CHAR, LINE_CHAR = 7.4, 6.3   # estimated character widths of the captions

# Line colours, by position. Text never uses them, so they carry only the
# voltage level, which the legend and the tooltips name too.
COLOURS = ('#2563eb', '#d97706', '#16a34a', '#7c3aed', '#db2777')
OTHER_COLOUR = '#5f5f65'

# Symbols in a box of -16..16, drawn with the line colour of the item.
# {'name': (caption of the legend, SVG)}
_WIRE = '<path d="M0 -16V-9M0 9V16"/>'
SYMBOLS = {
    'grid': ('Supply grid', '<rect x="-13" y="-13" width="26" height="26"/><path d="M-13 0 0 -13M-13 13 13 -13M0 13 13 0'
                            'M-13 0 0 13M-13 -13 13 13M0 -13 13 0" stroke-width="1"/><path d="M0 13V16"/>'),
    'generator': ('Generator', '<circle r="13"/><text class="glyph" y="5">G</text><path d="M0 13V16"/>'),
    'inverter': ('Static generator', '<rect x="-13" y="-13" width="26" height="26"/><path d="M-13 13 13 -13M-9 -6h7"/>'
                                     '<path d="M2 7q2.5 -5 5 0t5 0"/><path d="M0 13V16"/>'),
    'trafo': ('Transformer', '<circle cy="-5" r="8.5"/><circle cy="5" r="8.5"/><path d="M0 -16V-13.5M0 13.5V16"/>'),
    'trafo3w': ('Three winding transformer', '<circle cy="-6" r="7.5"/><circle cx="-5" cy="4" r="7.5"/>'
                                             '<circle cx="5" cy="4" r="7.5"/><path d="M0 -16V-13.5"/>'),
    'cable': ('Cable', '<path d="M0 -16V16"/><path d="M-5 -10h10l-5 6zM-5 10h10l-5 -6z" class="solid"/>'),
    'overhead': ('Overhead line', '<path d="M0 -16V16M-8 -7H8M-8 0H8"/><path d="M-6 -7v3M6 -7v3M-6 0v3M6 0v3"/>'),
    'busway': ('Bus trunking', '<path d="M0 -16V16M-6 -12V12M6 -12V12M-6 -12l-4 -3M6 -12l4 -3M-6 12l-4 3M6 12l4 3"/>'),
    'breaker': ('Circuit breaker', '<path d="M0 -16V-8M0 16V8L-8 -7M-4 -12 4 -4M4 -12 -4 -4"/>'),
    'switch': ('Switch', '<path d="M0 -16V-8M-5 -8H5M0 16V8L-8 -7"/>'),
    'fuse': ('Fuse', '<rect x="-5" y="-10" width="10" height="20"/><path d="M0 -16V16"/>'),
    'contactor': ('Contactor', '<path d="M0 -16V-8M0 16V8L-8 -7M-5 -8a5 5 0 0 0 10 0"/>'),
    'load': ('Load', '<path d="M0 -16V-6M-9 -6H9L0 11z"/>'),
    'motor': ('Motor', '<circle r="13"/><text class="glyph" y="5">M</text><path d="M0 -16V-13"/>'),
    'shunt': ('Shunt or capacitor', '<path d="M0 -16V-3M-9 -3H9M-9 3H9M0 3V12M-6 12H6"/>'),
    'ward': ('Ward equivalent', '<rect x="-12" y="-10" width="24" height="20"/><text class="glyph" y="5">W</text>'
                                '<path d="M0 -16V-10"/>'),
    'impedance': ('Impedance', '<rect x="-6" y="-10" width="12" height="20" class="solid"/>' + _WIRE),
    'other': ('Other element', '<rect x="-10" y="-10" width="20" height="20"/>' + _WIRE),
}


@dataclass
class Item:
    """One symbol of the graph. ``kind`` is ``'bus'`` (drawn as a bar) or a
    key of :data:`SYMBOLS`; ``lines`` are the caption lines below the
    ``title``; ``details`` are the ``(heading, [(name, value)])`` groups of
    the tooltip."""
    key: object
    kind: str
    title: str
    lines: list = field(default_factory=list)
    details: list = field(default_factory=list)
    colour: str = ''    # key of a colour (voltage level), '' for none
    muted: bool = False  # out of service or open: grey and dashed


@dataclass
class Graph:
    """Items joined by plain lines. ``roots`` are the keys the drawing
    starts from, at the top. ``colours`` gives the caption of each colour key
    in the order of the legend."""
    title: str
    note: str
    items: dict = field(default_factory=dict)      # {key: Item}
    joins: list = field(default_factory=list)      # [(key, key, dotted)]
    roots: list = field(default_factory=list)
    colours: dict = field(default_factory=dict)    # {colour key: caption}

    def add(self, item):
        self.items[item.key] = item
        return item.key

    def join(self, a, b, dotted=False):
        self.joins.append((a, b, dotted))


# Layout ----------------------------------------------------------------------

def _caption_width(item):
    return max([len(item.title)*TITLE_CHAR] + [len(line)*LINE_CHAR for line in item.lines] or [0])


def layout(graph):
    """``(positions, tree, others, ports)``: ``{key: (x, y)}`` of every item,
    the joins that make the tree, the joins that close a loop, and for these
    ``{(number of the join, item): x}``, a free column where the line runs down
    from the item, with ``{(number of the join, None): y}``, its track across.

    The items are reached row by row from the roots. Each one stands above
    the middle of what it feeds, and gets a column wide enough for its caption
    and everything below it, so a radial network has no crossing lines."""
    # Step 1: tree by a breadth-first walk from all roots together; items
    # that no root reaches start a tree of their own
    neighbours = {key: [] for key in graph.items}
    for index, (a, b, _dotted) in enumerate(graph.joins):
        neighbours[a].append((b, index))
        neighbours[b].append((a, index))
    row, children, order, tree = {}, {key: [] for key in graph.items}, [], set()
    starts = [key for key in graph.roots if key in graph.items]
    tops = []

    def walk(queue):
        for key in queue:   # grows while it is read
            for other, index in neighbours[key]:
                if other not in row:
                    row[other] = row[key] + 1
                    children[key].append(other)
                    tree.add(index)
                    order.append(other)
                    queue.append(other)

    for start in [starts] + [[key] for key in graph.items]:
        queue = [key for key in start if key not in row]
        tops += queue
        row.update({key: 0 for key in queue})
        order += queue
        walk(queue)

    # Free columns, left of what hangs below an item, for the joins that close
    # a loop. A symbol with nothing below it needs none: the line runs straight down.
    others = [i for i in range(len(graph.joins)) if i not in tree]
    free = {key: [] for key in graph.items}
    for i in others:
        for key in graph.joins[i][:2]:
            if children[key] or graph.items[key].kind == 'bus':
                free[key].append(i)

    # Step 2: width of each item with everything below it, from the bottom up,
    # and its own place within that width
    half = SYMBOL/2 + 4
    width, own = {}, {}
    for key in reversed(order):
        below, left, centres = children[key], PORT*len(free[key]), []
        for child in below:
            centres.append(left + own[child])
            left += width[child]
        own[key] = (centres[0] + centres[-1])/2 if below else left + half + 6
        # The caption stands right of the symbol, or of the end of the bar
        right = own[key] + half
        if below and graph.items[key].kind == 'bus':
            right = max(right, centres[-1] + 12)
        width[key] = max(left, right + 8 + _caption_width(graph.items[key]) + GAP)

    # Step 3: positions, from the top down
    offset, left = {}, 20
    for key in tops:
        offset[key] = left
        left += width[key]
    # The rows move apart where a loop runs across between them. Each one has a
    # track of its own there, below the lower of its two ends.
    tracks, gap = {}, {}
    for i in others:
        line = max(row[key] for key in graph.joins[i][:2])
        tracks[i] = line, gap.get(line, 0)
        gap[line] = gap.get(line, 0) + 1
    top, height = {}, 50
    for line in range(max(row.values(), default=0) + 1):
        top[line] = height
        height += ROW + (TRACK*gap[line] + 10 if line in gap else 0)
    ports = {(i, None): top[line] + 50 + TRACK*lane for i, (line, lane) in tracks.items()}
    positions = {}
    for key in order:
        positions[key] = (offset[key] + own[key], top[row[key]])
        left = offset[key]
        for i in free[key]:
            ports[(i, key)] = left + PORT/2
            left += PORT
        for child in children[key]:
            offset[child] = left
            left += width[child]
    return (positions, [graph.joins[i] for i in sorted(tree)],
            [graph.joins[i] for i in others], ports)


# Drawing ---------------------------------------------------------------------

def _escape(text):
    return html.escape(str(text), quote=True)


def _script_json(value):
    """JSON that can stand inside a ``<script>`` element"""
    return json.dumps(value, ensure_ascii=False).replace('<', '\\u003c').replace('\u2028', '\\u2028') \
        .replace('\u2029', '\\u2029')


def _colour_table(graph):
    keys = list(graph.colours)
    return {key: COLOURS[i] if i < len(COLOURS) else OTHER_COLOUR for i, key in enumerate(keys)}


def _bars(graph, positions, tree, ports):
    """``{key: (x0, x1)}`` of the bus bars: over all the items below them"""
    bars = {key: [positions[key][0] - 20, positions[key][0] + 20]
            for key, item in graph.items.items() if item.kind == 'bus'}
    for a, b, _dotted in tree:
        for bus, other in ((a, b), (b, a)):
            if bus in bars and positions[other][1] > positions[bus][1]:
                x = positions[other][0]
                bars[bus] = [min(bars[bus][0], x - 12), max(bars[bus][1], x + 12)]
    for (_i, key), x in ports.items():
        if key in bars:
            bars[key] = [min(bars[key][0], x - 10), max(bars[key][1], x + 10)]
    return bars


def svg(graph):
    """``(SVG text, width, height, x of the first root)`` of the graph"""
    positions, tree, others, ports = layout(graph)
    colours = _colour_table(graph)
    bars = _bars(graph, positions, tree, ports)
    number = {key: i for i, key in enumerate(graph.items)}

    def stroke(key):
        item = graph.items[key]
        return '#9ca3af' if item.muted else colours.get(item.colour, OTHER_COLOUR)

    def end(key, other):
        """Point of an item where a line to ``other`` starts"""
        x, y = positions[key]
        if key in bars:
            return min(max(positions[other][0], bars[key][0]), bars[key][1]), y
        above = positions[other][1] < y
        return x, y + (-SYMBOL/2 if above else SYMBOL/2)

    out = []

    def line(a, b, dotted, path):
        muted = graph.items[a].muted or graph.items[b].muted
        symbol = b if a in bars else a
        out.append('<path class="join%s%s" data-ends="%d %d" d="%s" stroke="%s"/>' % (
            ' muted' if muted else '', ' dotted' if dotted else '', number[a], number[b], path,
            '#9ca3af' if muted else stroke(symbol)))

    # Step 1: lines of the tree
    for a, b, dotted in tree:
        (x0, y0), (x1, y1) = end(a, b), end(b, a)
        if abs(x0 - x1) < 0.1:
            path = 'M%.1f %.1fV%.1f' % (x0, y0, y1)
        else:
            # Turns just above the captions of the lower row
            turn = max(y0, y1) + SYMBOL/2*(0 if (a if y0 > y1 else b) in bars else 1) - ROW/2
            path = 'M%.1f %.1fV%.1fH%.1fV%.1f' % (x0, y0, turn, x1, y1)
        line(a, b, dotted, path)

    # Step 2: lines that close a loop. Each leaves its two ends downwards, away
    # from the lines of the tree, and runs across on its own track. A white
    # edge sets it off from the lines that it crosses.
    numbers = [i for i in range(len(graph.joins)) if (i, None) in ports]
    for i, (a, b, dotted) in zip(numbers, others):
        track, parts = ports[(i, None)], []
        for key in (a, b):
            x, y = positions[key]
            port = ports.get((i, key), x)
            if key in bars:
                parts.append([(port, y)])
            elif port == x:
                parts.append([(x, y + SYMBOL/2)])
            else:   # aside, past the line to what hangs below the symbol
                parts.append([(x, y + SYMBOL/2), (x, y + SYMBOL/2 + 4), (port, y + SYMBOL/2 + 4)])
        points = parts[0] + [(parts[0][-1][0], track), (parts[1][-1][0], track)] + parts[1][::-1]
        path = 'M' + 'L'.join('%.1f %.1f' % point for point in points)
        out.append('<path class="over" d="%s"/>' % path)
        line(a, b, dotted, path)

    # Step 3: items with their captions
    width = height = 0
    for key, item in graph.items.items():
        x, y = positions[key]
        if key in bars:
            x0, x1 = bars[key]
            shape = '<rect class="bar" x="%.1f" y="-3" width="%.1f" height="6" rx="1" fill="%s"/>' % (
                x0 - x, x1 - x0, stroke(key))
            left, top = x1 - x + 8, 4
        else:
            shape = SYMBOLS[item.kind][1]
            left, top = SYMBOL/2 + 6, -2 - 6*len(item.lines)
        text = ['<text class="title" x="%.1f" y="%.1f">%s</text>' % (left, top, _escape(item.title))]
        text += ['<text class="line" x="%.1f" y="%.1f">%s</text>' % (left, top + 13*(i + 1), _escape(line))
                 for i, line in enumerate(item.lines)]
        hit = ('<rect class="hit" x="%.1f" y="-18" width="%.1f" height="36"/>'
               % ((bars[key][0] - x, bars[key][1] - bars[key][0]) if key in bars else (-18, 36)))
        out.append('<g class="item%s" data-item="%d" tabindex="0" role="img" aria-label="%s" '
                   'transform="translate(%.1f %.1f)"><g class="symbol" stroke="%s" color="%s">%s</g>%s%s</g>' % (
                       ' muted' if item.muted else '', number[key],
                       _escape('. '.join([item.title] + list(item.lines))), x, y, stroke(key), stroke(key),
                       shape, hit, ''.join(text)))
        width = max(width, x + left + _caption_width(item) + 20)
        height = max(height, y + 60)
    height = max([height] + [track + 20 for (_i, key), track in ports.items() if key is None])
    first = next((key for key in graph.roots if key in positions), None)
    root = positions[first][0] if first is not None else width/2
    return '\n'.join(out), math.ceil(width), math.ceil(height), round(root)


def _legend(graph):
    """``[(heading, [(SVG of 34 x 26 px, caption)])]``: the symbols and line
    colours that the graph uses"""
    used = {item.kind for item in graph.items.values()}
    elements = [('<g class="symbol" transform="translate(17 13) scale(.76)" stroke="#5f5f65" color="#5f5f65">%s</g>' % shape, caption)
                for kind, (caption, shape) in SYMBOLS.items() if kind in used]
    line = '<path d="M2 13H32" stroke="%s" stroke-width="%s"/>'
    colours = _colour_table(graph)
    voltages = [(line % (colours[key], 3), caption) for key, caption in graph.colours.items()]
    states = []
    if any(item.muted for item in graph.items.values()):
        states.append(('<path d="M2 13H32" stroke="#9ca3af" stroke-width="2" stroke-dasharray="5 4"/>', 'Open or out of service'))
    return [('Elements', elements), ('Voltage levels', voltages), ('State', states)]


def _legend_html(groups):
    """Legend in groups, each with its heading"""
    return '<div class="legend" role="group" aria-label="Legend">%s</div>' % ''.join(
        '<section><h3>%s</h3><ul>%s</ul></section>' % (_escape(heading), ''.join(
            '<li><svg width="34" height="26" viewBox="0 0 34 26" fill="none" aria-hidden="true">%s</svg>%s</li>'
            % (sign, _escape(caption)) for sign, caption in entries))
        for heading, entries in groups if entries)


STYLE = """
:root{color-scheme:light}
body{margin:16px;font:13px system-ui,sans-serif;color:#2a2a31;background:#fff}
h1{font-size:18px;margin:0 0 4px}h2{font-size:14px;margin:18px 0 6px}p{margin:0 0 8px;color:#5f5f65;max-width:90ch}
.legend{margin:0 0 8px}.legend section{display:flex;gap:4px 12px;padding:2px 0;border-top:1px solid #e4e4e7}
.legend h3{flex:0 0 130px;font-size:12px;line-height:26px;margin:0}
.legend ul{display:flex;flex-wrap:wrap;gap:0 16px;list-style:none;margin:0;padding:0}
.legend li{display:flex;align-items:center;gap:6px}
.view{position:relative;border:1px solid #c9c9cf;border-radius:4px;height:78vh;overflow:hidden}
.view>svg{display:block;width:100%;height:100%;cursor:grab;touch-action:none}
.view>svg.panning{cursor:grabbing}
.tools{display:flex;gap:4px;margin-bottom:6px}
.tools button{min-width:30px;height:28px;border:1px solid #c9c9cf;border-radius:4px;background:#fff;font:inherit;cursor:pointer}
.symbol{fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.symbol .solid{fill:currentColor}.symbol .bar{stroke:none}
.glyph{fill:currentColor;stroke:none;font:600 14px system-ui,sans-serif;text-anchor:middle}
.title{font-weight:600;fill:#2a2a31}.line{font-size:11px;fill:#4b4b52}
.join{fill:none;stroke-width:1.6}.over{fill:none;stroke:#fff;stroke-width:7}.dotted{stroke-dasharray:2 4}
.muted .symbol,.join.muted{stroke-dasharray:4 3}.item.muted text{fill:#66666c}
.hit{fill:transparent;stroke:none}.item{outline:none;cursor:default}
.item:focus-visible .hit{stroke:#b45309;stroke-width:2}
.item.on .hit{fill:#d9770622}.join.on{stroke-width:3.4}
.tip{position:fixed;z-index:2;max-width:420px;padding:8px 10px;background:#fff;border:1px solid #c9c9cf;border-radius:4px;
box-shadow:0 6px 24px #0003;pointer-events:none}
.tip b{display:block;margin-bottom:2px}.tip h3{font-size:11px;margin:6px 0 2px;color:#5f5f65}
.tip table{border-collapse:collapse}.tip td{padding:0 10px 0 0;vertical-align:top;font-variant-numeric:tabular-nums}
.checks{margin:0 0 10px;padding-left:18px;max-width:110ch}.checks .warning b{color:#b45309}
.tables{overflow-x:auto}.tables table{border-collapse:collapse;margin-bottom:8px}
.tables th,.tables td{border:1px solid #e4e4e7;padding:2px 6px;text-align:right;white-space:nowrap}
.tables th{background:#f4f4f5}
summary{cursor:pointer;font-weight:600;margin:14px 0 6px}
@media print{.tools,.tip{display:none}.view{height:auto;border:0}details{display:none}}
"""

# Zoom about the pointer, pan by dragging, tooltip on hover and on keyboard
# focus. Texts are set with textContent, never as HTML.
SCRIPT = """
(function(){
var data=JSON.parse(document.getElementById('details').textContent);
var svg=document.querySelector('.view>svg'),tip=document.querySelector('.tip'),size=svg.dataset.size.split(' ').map(Number);
var box=[0,0,size[0],size[1]];
function show(){svg.setAttribute('viewBox',box.join(' '))}
function fit(){var r=svg.getBoundingClientRect(),w=Math.max(size[0],r.width),k=Math.max(w/r.width,size[1]/r.height);
box=[Math.min(0,(size[0]-r.width*k)/2),0,r.width*k,r.height*k];show()}
// Opens at a readable size, on the first root; Show all fits the whole graph
function start(){fit();var r=svg.getBoundingClientRect(),k=box[2]/r.width;if(k<=1.15)return;k=1.15;
var x=Number(svg.dataset.root)-r.width*k/2;box=[Math.max(0,Math.min(x,size[0]-r.width*k)),0,r.width*k,r.height*k];
if(size[0]<r.width*k)box[0]=(size[0]-r.width*k)/2;show()}
function zoom(f,x,y){var r=svg.getBoundingClientRect(),px=x===undefined?.5:(x-r.left)/r.width,py=y===undefined?.5:(y-r.top)/r.height;
var w=Math.min(Math.max(box[2]*f,120),size[0]*8+2000);f=w/box[2];
box=[box[0]+box[2]*px*(1-f),box[1]+box[3]*py*(1-f),w,box[3]*f];show()}
document.querySelectorAll('[data-zoom]').forEach(function(b){b.onclick=function(){
b.dataset.zoom==='fit'?fit():zoom(b.dataset.zoom==='in'?.8:1.25)}});
svg.addEventListener('wheel',function(e){e.preventDefault();zoom(e.deltaY<0?.87:1.15,e.clientX,e.clientY)},{passive:false});
var from=null;
svg.addEventListener('pointerdown',function(e){from=[e.clientX,e.clientY,box[0],box[1]];svg.setPointerCapture(e.pointerId);svg.classList.add('panning');hide()});
svg.addEventListener('pointermove',function(e){if(!from)return;var k=box[2]/svg.getBoundingClientRect().width;
box[0]=from[2]-(e.clientX-from[0])*k;box[1]=from[3]-(e.clientY-from[1])*k;show()});
['pointerup','pointercancel'].forEach(function(n){svg.addEventListener(n,function(){from=null;svg.classList.remove('panning')})});
function mark(i,on){svg.querySelectorAll('.join').forEach(function(j){
if(j.dataset.ends.split(' ').indexOf(String(i))>=0)j.classList.toggle('on',on)});
var g=svg.querySelector('[data-item="'+i+'"]');if(g)g.classList.toggle('on',on)}
var current=null;
function hide(){tip.hidden=true;if(current!==null)mark(current,false);current=null}
function open(g,x,y){hide();current=g.dataset.item;mark(current,true);var d=data[current];tip.replaceChildren();
var b=document.createElement('b');b.textContent=d[0];tip.append(b);
d[1].forEach(function(s){if(s[0]){var h=document.createElement('h3');h.textContent=s[0];tip.append(h)}
var t=document.createElement('table');s[1].forEach(function(r){var tr=t.insertRow();r.forEach(function(c){tr.insertCell().textContent=c})});tip.append(t)});
tip.hidden=false;var r=tip.getBoundingClientRect();
tip.style.left=Math.max(4,Math.min(x+16,innerWidth-r.width-8))+'px';tip.style.top=Math.max(4,Math.min(y+16,innerHeight-r.height-8))+'px'}
svg.querySelectorAll('.item').forEach(function(g){
g.addEventListener('pointerenter',function(e){if(!from)open(g,e.clientX,e.clientY)});g.addEventListener('pointerleave',hide);
g.addEventListener('focus',function(){if(g.matches(':focus-visible')){
var r=g.getBoundingClientRect(),v=svg.getBoundingClientRect(),k=box[2]/v.width;
if(r.left<v.left||r.right>v.right||r.top<v.top||r.bottom>v.bottom){
box[0]+=(r.left-v.left-v.width/3)*k;box[1]+=(r.top-v.top-v.height/3)*k;show();r=g.getBoundingClientRect()}open(g,r.left+30,r.top+20)}});
g.addEventListener('blur',hide)});
document.addEventListener('keydown',function(e){if(e.key==='Escape')hide()});
start()})();
"""


def data_table(name, frame):
    """HTML table of a pandas data frame, with its index"""
    head = ''.join('<th>%s</th>' % _escape(column) for column in ['index', *frame.columns])
    rows = ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % _escape(value) for value in row)
                   for row in frame.itertuples(name=None))
    return '<h2>%s</h2><div class="tables"><table><tr>%s</tr>%s</table></div>' % (_escape(name), head, rows)


def _checks(checks):
    """List of what stands out: ``[(level, text)]``, level ``'warning'`` or
    ``'info'``; empty when there is nothing"""
    rows = ''.join('<li class="%s"><b>%s</b> %s</li>' % (level, {'warning': 'Check:', 'info': 'Note:'}[level], _escape(text))
                   for level, text in checks)
    return '<h2>Connection check</h2><ul class="checks">%s</ul>' % (rows or '<li>Nothing stands out.</li>')


def page(graph, tables=(), tables_title='', drawing=None, legend=None, style='', checks=None):
    """The HTML document of ``graph``, with the data frames ``tables``
    (``[(name, frame)]``) below it and the list ``checks`` above it.

    A graph that is drawn elsewhere gives its ``drawing`` (as :func:`svg`),
    its ``legend`` (as :func:`_legend`) and its ``style``. It
    needs ``title``, ``note`` and ``items`` like :class:`Graph`."""
    body, width, height, root = drawing or svg(graph)
    legend_list = _legend_html(_legend(graph) if legend is None else legend)
    details = [[item.title, [[heading, [[str(name), str(value)] for name, value in rows]]
                             for heading, rows in item.details if rows]] for item in graph.items.values()]
    extra = ''
    if tables:
        extra = '<details><summary>%s</summary>%s</details>' % (
            _escape(tables_title), ''.join(data_table(name, frame) for name, frame in tables))
    view = ('<div class="tools"><button type="button" data-zoom="in" '
               'aria-label="Zoom in">+</button><button type="button" data-zoom="out" aria-label="Zoom out">−</button>'
               '<button type="button" data-zoom="fit">Show all</button></div><div class="view"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" data-size="%d %d" data-root="%d" '
               'role="group" aria-label="%s">%s</svg></div>'
               % (width, height, width, height, root, _escape(graph.title), body))
    if not graph.items:
        view = '<p>There is nothing to show in this graph.</p>'
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width"><title>%s</title><style>%s</style></head><body><h1>%s</h1><p>%s</p>%s%s'
            '<div class="tip" role="status" hidden></div>%s<script type="application/json" id="details">%s</script>%s'
            '</body></html>\n' % (_escape(graph.title), STYLE + style, _escape(graph.title), _escape(graph.note),
                                  ('' if checks is None else _checks(checks)) + legend_list,
                                  view, extra, _script_json(details),
                                  '<script>%s</script>' % SCRIPT if graph.items else ''))
