# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Reusable blocks (ADR 0085): the bundled and the user's library of element
groups. These methods read and write library files and never change the
project; a block is placed with ``drawing.paste`` and the text of
``blocks.get``."""

from gelectrical.persistence import blocks

from ..protocol import validation
from ..registry import query
from .common import find_elements, require_choice, require_str


@query('blocks.list')
def list_blocks(ctx):
    """Blocks of both libraries (``source``: bundled or user) by category and name; ``error`` says why a block
    cannot be used. Blocks with the same source, category and ``family`` are variants: their ``options``
    select one. ``note`` says why a file is not shown as a variant"""
    return {'blocks': blocks.list_blocks()}


@query('blocks.get')
def get(ctx, source, id):
    """Clipboard text of a block, to be placed with ``drawing.paste``"""
    require_choice(source, blocks.SOURCES, 'source')
    require_str(id, 'id', allow_empty=False, max_length=100)
    try:
        return {'text': blocks.read_block(source, id)}
    except blocks.BlockError as error:
        raise validation(str(error), field='id') from None


@query('blocks.save')
def save(ctx, uids, name, category, description=''):
    """Save elements of one sheet as a block of the user library; an assembly brings its elements. The project
    is not changed"""
    for value, field in ((name, 'name'), (category, 'category'), (description, 'description')):
        require_str(value, field, max_length=10_000)
    found = find_elements(ctx.project, uids, same_sheet=True)
    try:
        content = blocks.block_content(found[0][2], [entry[3] for entry in found])
        return {'id': blocks.write_block(name, category, description, content)}
    except blocks.BlockError as error:
        raise validation(str(error), field='name') from None


@query('blocks.delete')
def delete(ctx, id):
    """Delete a block of the user library. Elements placed from it stay"""
    require_str(id, 'id', allow_empty=False, max_length=100)
    try:
        blocks.delete_block(id)
    except blocks.BlockError as error:
        raise validation(str(error), field='id') from None
    return {'deleted': id}
