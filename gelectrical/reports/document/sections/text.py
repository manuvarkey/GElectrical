#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# text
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

"""Sections with a text of the user: notes and sign-off."""

import re

from ..content import Signatures, Text
from .base import SectionKind


def paragraphs(text):
    """Paragraphs of plain text separated by blank lines"""
    return tuple(part.strip('\n') for part in re.split(r'\n\s*\n', text) if part.strip())


class NotesSection(SectionKind):
    kind = 'notes'
    label = default_title = 'Notes'
    repeatable = True
    has_text = True

    def build(self, context, section):
        return [Text(paragraphs(section.body))]


class SignoffSection(SectionKind):
    kind = 'signoff'
    label = default_title = 'Sign-off'
    repeatable = True
    has_text = True

    def build(self, context, section):
        return [Text(paragraphs(section.body)),
                Signatures(tuple((entry.caption, entry.name) for entry in section.signatures))]
