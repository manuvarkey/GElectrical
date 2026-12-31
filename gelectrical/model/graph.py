#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#  
#  Copyright 2020 Manu Varkey <manuvarkey@gmail.com>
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
# 

import logging

# local files import

# Get logger object
log = logging.getLogger(__name__)

class GraphModel():
    """Class for displaying graph"""
    
    def __init__(self, model):
        self.model = model
        self.mode = model['mode']
        self.xval = model['xval']
        self.yval = model['yval']
        self.title = model['title']
            
    # Functions
    
    def get_model(self):
        return self.model
    
    def get_value_func(self):
        from scipy.interpolate import interp1d  # lazy (backend start time)
        return interp1d(self.xval, self.yval)
