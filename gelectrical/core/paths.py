#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# paths
#
#  Copyright 2014 Manu Varkey <manuvarkey@gmail.com>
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

"""File system helpers: package resources, platform paths and equipment
library resolution. No GUI imports."""

import os
import logging

# Setup logger object
log = logging.getLogger(__name__)

# Root of the gelectrical package (resources: database, templates, icons)
PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# User equipment library folder (set by the application at start-up)
USER_LIBRARY_DIR = ''


def set_user_library_dir(path):
    """Set the user library folder. Its files add to the bundled library
    (``core.database.load_library``)."""
    global USER_LIBRARY_DIR
    USER_LIBRARY_DIR = path

def abs_path(*args):
    """Returns absolute path to the relative path provided (package resources)"""
    return os.path.join(PACKAGE_DIR, *args)
    
def open_library(filename):
    """Path of an equipment library file: the bundled file, or the file of the
    user library if there is no bundled one. ``core.database.load_library``
    reads this path together with the user file of the same name."""
    filename_abs_lib = abs_path('database', filename)
    if os.path.isfile(filename_abs_lib):
        return filename_abs_lib
    return user_library_file(filename)

def user_library_file(filename):
    """Path of a file of the user library, or None if there is none"""
    if not USER_LIBRARY_DIR:
        return None
    path = os.path.join(USER_LIBRARY_DIR, filename)
    return path if os.path.isfile(path) else None
