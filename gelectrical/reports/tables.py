#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# tables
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

"""Parameter comparison tables (spreadsheet of the protection settings). No GUI
imports. The tables of the project report are in
:mod:`gelectrical.reports.document`."""

# pandas is imported in the functions (about 0.9 s) to keep it off the backend
# start path (packaging section 6).

def params_to_table(fields_list, titles):
    """Return pandas table with comparison of field values"""
    import pandas as pd

    def get_frame(fields, caption):
        table = {'REF':[], 'DESCRIPTION': [], 'UNIT': [], caption: []}
        for ref, field in fields.items():
            if field['status_enable'] == True:
                table['REF'].append(ref)
                table['DESCRIPTION'].append(field['caption'])
                table['UNIT'].append(field['unit'])
                if field['type'] == 'float':
                    value = str(round(field['value'], field['decimal']))
                elif (field['type'] == 'str' and isinstance(field['selection_list'], dict)
                      and field['value'] in field['selection_list']):
                    value = field['selection_list'][field['value']][0]
                else:
                    value = field['value']
                table[caption].append(value)
        return pd.DataFrame(table)
    
    table_combined = None
    for fields, title in zip(fields_list, titles):
        table = get_frame(fields, title)
        if table_combined is not None:
            table_combined = pd.merge(table_combined, table, how='outer')
        else:
            table_combined = table
    columns = ['REF', 'DESCRIPTION', 'UNIT', *titles]
    return table_combined[columns]
    
