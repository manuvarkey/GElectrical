#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# base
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

"""What every report section has (ADR 0070 D2)."""

from dataclasses import dataclass

# What a section needs before it has something to print
NOTHING = 'nothing'
RESULTS = 'results'
RULES = 'rules'


@dataclass(frozen=True)
class Option:
    """A choice of the user for a section. ``choices``: ``((value, label),
    ...)``, empty for an on or off option"""
    key: str
    caption: str
    default: object
    choices: tuple = ()
    tooltip: str = ''

    def accepts(self, value):
        if self.choices:
            return isinstance(value, str) and value in [choice for choice, _label in self.choices]
        return isinstance(value, bool)


class SectionKind:
    """One kind of section. A subclass sets the names and returns the content
    blocks in :meth:`build`; it is listed in ``sections/__init__.py``.

    ``kind`` and the option keys are stored in project files and never
    change."""

    kind = ''
    label = ''               # name in the report settings
    default_title = ''       # printed heading
    contents_title = ''      # entry in the table of contents (default: the heading)
    default_orientation = 'portrait'
    default_enabled = True   # in a project that never set the section
    comes_first = False      # place in a report that does not list it: start or end
    repeatable = False       # the user adds and removes sections of this kind
    has_text = False         # the section has a text of the user
    legacy_field = ''        # *Reports* page field that holds the on or off setting
    options = ()
    needs = NOTHING

    def build(self, context, section):
        """Content blocks of ``section`` (its settings) from ``context``, or
        None to leave the section out of the report"""
        raise NotImplementedError
