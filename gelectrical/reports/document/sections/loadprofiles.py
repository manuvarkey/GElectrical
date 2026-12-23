#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# loadprofiles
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

"""Graphs of the load profiles that elements use."""

from ....core import constants
from ..content import Figure, Heading
from .base import SectionKind

GRAPH_SIZE = (500, 175)   # pixels


class LoadProfilesSection(SectionKind):
    kind = 'loadprofiles'
    label = 'Load profiles'
    default_title = 'Load Profiles'
    legacy_field = 'export_loadprofiles'

    def build(self, context, section):
        from ...graph import GraphImage
        used = {element.fields['load_profile']['value'] for element in context.elements_of(constants.LOADPROFILE_CODES)}
        profiles = [(key, *context.load_profiles[key]) for key in used if key in context.load_profiles]
        blocks = []
        for key, title, models in sorted(profiles, key=lambda item: (item[1], item[0])):
            image = GraphImage(constants.GRAPH_LOAD_TIME_LIMITS, constants.GRAPH_LOAD_CURRENT_LIMITS, '',
                               'Time (Hr)', 'Diversity Factor', graph_params={}, font=context.graph_font)
            image.add_plots(models)
            blocks += [Heading(title, key), Figure(image.data_url(figsize=GRAPH_SIZE))]
        return blocks
