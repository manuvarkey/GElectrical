#  
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
#  MA 02110-1301, USA.
#

"""Reusable blocks: named groups of elements kept in a library (ADR 0085).

A block is a stored copy of elements, for example a distribution board with
its breakers. Placing it pastes ordinary elements, which keep no link to the
block. There are two libraries:

* ``bundled``: ``gelectrical/database/blocks``, delivered with the program
  and made by ``tools/build_blocks.py``. Read only.
* ``user``: the ``blocks`` folder in the user's library folder. The user adds
  and deletes these.

Each block is one JSON file named by its id::

    {"format": "gelectrical-block", "version": 1,
     "name", "category", "description",
     "file_version": <version of the element data, as in project files>,
     "content": <clipboard payload, see model/clipboard.py>}
"""

import copy
import json
import logging
import os
import re
import tempfile
import uuid
from collections import Counter

from ..core import constants, paths
from ..model.clipboard import CLIPBOARD_FORMAT, CLIPBOARD_VERSION, ClipboardError, decode_elements
from ..model.earthnetworks import NETWORK_FIELD_CODES
from ..elementmodel.registry import ELEMENT_MODELS, STRUCTURAL_MODELS, get_element_class
from . import migrations

log = logging.getLogger(__name__)

BLOCK_FORMAT = 'gelectrical-block'
BLOCK_VERSION = 1
BUNDLED = 'bundled'
USER = 'user'
SOURCES = (BUNDLED, USER)
MAX_NAME = 100
MAX_DESCRIPTION = 1000
# Largest block text; the clipboard text that a paste takes has about the same limit
MAX_CONTENT = 1_800_000
# File versions whose elements need no more than the migrations of read_block
READABLE_VERSIONS = (constants.PROJECT_FILE_VER,)
_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,99}')


class BlockError(ValueError):
    """The block cannot be saved, read or deleted; the text is for the user"""


# Files -------------------------------------------------------------------

def folder(source):
    """Folder of a library"""
    if source == BUNDLED:
        return paths.abs_path('database', 'blocks')
    if source == USER and paths.USER_LIBRARY_DIR:
        return os.path.join(paths.USER_LIBRARY_DIR, 'blocks')
    raise BlockError('Unknown block library')


def _path(source, block_id):
    # The id is a plain file name, so it cannot lead out of the folder
    if not isinstance(block_id, str) or not _ID.fullmatch(block_id):
        raise BlockError('Unknown block')
    return os.path.join(folder(source), block_id + '.json')


def _load(path):
    """Parsed and checked block file, without a check of the elements"""
    try:
        if os.path.getsize(path) > 2*MAX_CONTENT:
            raise BlockError('The block file is too large')
        with open(path, encoding='utf-8') as fileobj:
            data = json.load(fileobj)
    except FileNotFoundError:
        raise BlockError('The block is not in the library any more') from None
    except (OSError, ValueError, RecursionError):
        raise BlockError('The block file cannot be read') from None
    if not isinstance(data, dict) or data.get('format') != BLOCK_FORMAT:
        raise BlockError('The file is not a block')
    if data.get('version') != BLOCK_VERSION or data.get('file_version') not in READABLE_VERSIONS:
        raise BlockError('The block was saved by another version of the program')
    if not all(isinstance(data.get(key), str) for key in ('name', 'category', 'description')):
        raise BlockError('The block file is not complete')
    content = data.get('content')
    if not isinstance(content, dict) or not isinstance(content.get('elements'), list):
        raise BlockError('The block file is not complete')
    return data


def list_blocks():
    """``[{id, source, name, category, description, count, error}]`` of both
    libraries, by category and name. A file that cannot be read is listed
    with its ``error`` and does not hide the others."""
    blocks = []
    for source in SOURCES:
        try:
            names = sorted(os.listdir(folder(source)))
        except (OSError, BlockError):
            continue  # no such folder yet
        for name in names:
            block_id, extension = os.path.splitext(name)
            if extension != '.json' or not _ID.fullmatch(block_id):
                continue
            entry = {'id': block_id, 'source': source, 'name': block_id, 'category': '', 'description': '',
                     'count': 0, 'error': None}
            try:
                data = _load(os.path.join(folder(source), name))
                entry.update({key: data[key] for key in ('name', 'category', 'description')})
                entry['count'] = len(data['content']['elements'])
            except BlockError as error:
                entry['error'] = str(error)
            blocks.append(entry)
    return sorted(blocks, key=lambda b: (b['category'].lower(), _natural(b['name']), b['source']))


def _natural(text):
    """Sort key with numbers by value: '4 way' before '12 way'"""
    return [(0, int(part), '') if part.isdigit() else (1, 0, part) for part in re.split(r'(\d+)', text.lower()) if part]


def read_block(source, block_id):
    """Clipboard text of a block, ready to be pasted into a project"""
    data = _load(_path(source, block_id))
    content = copy.deepcopy(data['content'])
    # Step 1: the text is checked as any clipboard text
    codes = set(ELEMENT_MODELS) | set(STRUCTURAL_MODELS)
    try:
        decode_elements(json.dumps(content), codes)
    except ClipboardError as error:
        raise BlockError('The block cannot be used: %s' % error) from None
    # Step 2: elements saved by an earlier program get the values that their
    # missing fields had then, as when a project file is opened
    pages = {'proj_drawing_page_1': ['DrawingModel', {'elements': content['elements']}]}
    pages = migrations.migrate_element_defaults(migrations.migrate_line_data(pages))
    content['elements'] = pages['proj_drawing_page_1'][1]['elements']
    return json.dumps(content)


def write_block(name, category, description, content, block_id=None, target=None):
    """Save a block (``content`` from :func:`block_content`) and return its
    id. It goes to the user library, or to the folder ``target`` (the
    script that makes the bundled library)."""
    name, category, description = name.strip(), category.strip(), description.strip()
    if not 0 < len(name) <= MAX_NAME or not 0 < len(category) <= MAX_NAME:
        raise BlockError('Give a name and a category of up to %d characters' % MAX_NAME)
    if len(description) > MAX_DESCRIPTION:
        raise BlockError('The description is longer than %d characters' % MAX_DESCRIPTION)
    text = json.dumps({'format': BLOCK_FORMAT, 'version': BLOCK_VERSION, 'name': name, 'category': category,
                       'description': description, 'file_version': constants.PROJECT_FILE_VER,
                       'content': content}, ensure_ascii=False, separators=(',', ':'))
    if len(text) > MAX_CONTENT:
        raise BlockError('The selection is too large for a block')
    if target is None:
        target = folder(USER)
        same = (name.lower(), category.lower())
        if any(b['source'] == USER and (b['name'].lower(), b['category'].lower()) == same for b in list_blocks()):
            raise BlockError('There is already a block "%s" in the category "%s"' % (name, category))
    block_id = block_id or uuid.uuid4().hex
    # Written to a temporary file first, so a failure leaves no broken block
    temporary = None
    try:
        os.makedirs(target, exist_ok=True)
        handle, temporary = tempfile.mkstemp(prefix='.', suffix='.tmp', dir=target)
        with os.fdopen(handle, 'w', encoding='utf-8', newline='\n') as fileobj:
            fileobj.write(text + '\n')
        os.chmod(temporary, 0o644)
        os.replace(temporary, os.path.join(target, block_id + '.json'))
    except OSError as error:
        if temporary and os.path.exists(temporary):
            os.remove(temporary)
        raise BlockError('The block could not be saved: %s' % (error.strerror or error)) from None
    return block_id


def delete_block(block_id):
    """Delete a block of the user library"""
    try:
        os.remove(_path(USER, block_id))
    except FileNotFoundError:
        raise BlockError('The block is not in the library any more') from None
    except OSError as error:
        raise BlockError('The block could not be deleted: %s' % (error.strerror or error)) from None


# Content -----------------------------------------------------------------

def with_children(drawing_model, elements):
    """``elements`` of a sheet with all elements of the assemblies among
    them, in the order of the sheet"""
    # Step 1: the elements in the assemblies
    chosen = {id(element) for element in elements}
    pending = [element for element in elements if element.code == 'element_assembly']
    expanded = bool(pending)
    while pending:
        for _page, index in pending.pop().get_children():
            if not 0 <= index < len(drawing_model.elements):
                continue
            child = drawing_model.elements[index]
            if id(child) not in chosen:
                chosen.add(id(child))
                if child.code == 'element_assembly':
                    pending.append(child)
    # Step 2: an assembly does not list its wires. Take those that run
    # between the chosen elements, also over other such wires: drop a wire
    # with a loose end until none is left to drop.
    if expanded:
        ports = _ports([e for e in drawing_model.elements if id(e) in chosen])
        wires = [e for e in drawing_model.elements if e.code == 'element_wire' and id(e) not in chosen]
        while True:
            all_ports = ports + _ports(wires)
            kept = [wire for wire in wires
                    if all(all_ports[port] > count for port, count in _ports([wire]).items())]
            if len(kept) == len(wires):
                break
            wires = kept
        chosen.update(id(wire) for wire in wires)
    return [element for element in drawing_model.elements if id(element) in chosen]


def _ports(elements):
    """Number of ports of ``elements`` at each point of the sheet"""
    return Counter(tuple(port) for element in elements for port in element.get_ports_global())


def block_content(drawing_model, elements):
    """Block content (clipboard payload) of ``elements`` of a sheet.

    What belongs to the source project only is left out: references go back
    to the start value of the element type (``Q?``), so that the usual
    renumbering takes the copies as new elements, and connections to earth
    networks are removed. Results are never part of the stored model."""
    # Step 1: assemblies bring their elements. Cross references are refused:
    # two copies with the same reference would be joined electrically.
    elements = [element for element in with_children(drawing_model, elements)
                if element.code not in constants.DISPLAY_ELEMENT_CODES]
    if any(element.code in constants.REFERENCE_CODES for element in elements):
        raise BlockError('Cross references to other sheets cannot be part of a block')
    # Step 2: the element that the pointer holds while placing comes first:
    # the one that starts highest, then furthest left
    placeable = [e for e in elements if e.code not in STRUCTURAL_MODELS and e.get_ports()]
    if not placeable:
        raise BlockError('Select at least one element with a connection point')
    first = min(placeable, key=lambda e: tuple(reversed(e.get_ports_global()[0])))
    elements = [first] + [element for element in elements if element is not first]
    # Step 3: the stored models
    index_of = {id(element): index for index, element in enumerate(elements)}
    models, assemblies, start_refs = [], {}, {}
    for index, element in enumerate(elements):
        model = copy.deepcopy(element.get_model())
        fields = model['fields']
        if 'ref' in fields:
            if element.code not in start_refs:
                new = get_element_class(element.code)(project_settings=drawing_model.parent.fields)
                start_refs[element.code] = new.fields['ref']['value']
            fields['ref']['value'] = start_refs[element.code]
        for code in NETWORK_FIELD_CODES:
            if code in fields:
                fields[code]['value'] = constants.EARTH_NETWORK_NONE
        if element.code == 'element_assembly':
            children = [drawing_model.elements[i] for _page, i in element.get_children()
                        if 0 <= i < len(drawing_model.elements)]
            assemblies[str(index)] = [index_of[id(child)] for child in children if id(child) in index_of]
            model['children_codes'] = []  # positions on the source sheet
        models.append(model)
    return {'format': CLIPBOARD_FORMAT, 'version': CLIPBOARD_VERSION, 'elements': models, 'assemblies': assemblies}
