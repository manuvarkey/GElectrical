#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# sections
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

"""Sections of the report (ADR 0070 D2). To add one, write a
:class:`.base.SectionKind` in a module here and list it in ``_KINDS``."""

from .analysis import AnalysisSection
from .basis import BasisSection
from .boq import BoqSection
from .coordination import CoordinationSection
from .drawings import DrawingsSection, OverlaysSection
from .earthing import EarthingSection
from .earthingdesign import EarthingDesignSection
from .elements import ElementsSection
from .graphs import GraphsSection
from .loadprofiles import LoadProfilesSection
from .rulescheck import RulesCheckSection
from .schedules import SchedulesSection
from .summary import SummarySection
from .text import NotesSection, SignoffSection

# In the order of a new report; kinds the user adds come last
_KINDS = (SummarySection, RulesCheckSection, BasisSection, DrawingsSection, OverlaysSection, ElementsSection,
          BoqSection, LoadProfilesSection, EarthingSection, EarthingDesignSection, SchedulesSection,
          CoordinationSection, GraphsSection, AnalysisSection, NotesSection, SignoffSection)
REGISTRY = {cls.kind: cls() for cls in _KINDS}
