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

"""HTML tables for reports: element fields, results and parameter
comparison tables. No GUI imports (graphs are plain SVG from
:mod:`gelectrical.reports.graph`)."""

import base64

# pandas is imported in the functions (about 0.9 s) to keep it off the backend
# start path (packaging section 6).

from ..core import paths
from ..core.fields import get_fields_from_params


def clean_markup(text):
    """Clear markup text of special characters"""
    for splchar, replspelchar in zip(['&', '<', '>', ], ['&amp;', '&lt;', '&gt;']):
        text = text.replace(splchar, replspelchar)
    return text

def with_unit(value, unit):
    """Value markup followed by its unit (ADR 0032: no unit column);
    nothing is added to an empty value or for an empty unit"""
    if not unit or value == '':
        return value
    return value + '&nbsp;<span class="unit">' + clean_markup(str(unit)) + '</span>'

def fields_to_table(fields, insert_image=True, insert_graph=True, graph_font=None):
    """Table of fields: Sl.No., description and value with its unit"""
    import pandas as pd
    table = {'Sl.No.':[], 'Description': [], 'Value': []}
    clean = lambda x: clean_markup(str(x)).replace('\n','</br>')
    index = 1
    for field in fields.values():
        if field['status_enable'] == True:
            if field['type'] not in ('graph', 'data', 'heading'):
                table['Sl.No.'].append(index)
                table['Description'].append(clean(field['caption']))
                if field['type'] == 'float':
                    value = str(round(field['value'], field['decimal']))
                elif (field['type'] == 'str' and isinstance(field['selection_list'], dict)
                      and field['value'] in field['selection_list']):
                    # A choice from a project list (earth network): its caption
                    value = clean(field['selection_list'][field['value']][0])
                else:
                    value = clean(field['value'])
                value = with_unit(value, field['unit'])
                if field['selection_list'] and field['selection_image_list'] and insert_image:
                    sel_index = field['selection_list'].index(field['value'])
                    image_path = field['selection_image_list'][sel_index]
                    if image_path:
                        image_file = paths.abs_path('icons', image_path)
                        data_uri = base64.b64encode(open(image_file, 'rb').read()).decode('utf-8')
                        img_tag = "<div class='parent flex-parent'><div class='child flex-left'><img class='img_table' src='data:image/svg+xml;base64,{0}'></div><div class='child flex-right'>{1}</div></div>".format(data_uri, value)
                        table['Value'].append(img_tag)
                    else:
                        table['Value'].append(value)
                else:
                    table['Value'].append(value)
                index += 1
            elif field['type'] == 'heading':
                table['Sl.No.'].append('')
                table['Description'].append('<b>' + clean(field['caption']) + '</b>')
                table['Value'].append(with_unit(clean(field['value']), field['unit']))
            elif field['type'] == 'data':
                table['Sl.No.'].append(index)
                table['Description'].append(clean(field['caption']))
                img_tag = ''
                lines = []
                # Add graphimage
                if insert_graph:
                    from .graph import GraphImage
                    xlim, ylim, xlabel, ylabel, graph_params = field['graph_options']
                    title = field['value']['graph_model'][0]
                    graph_models = field['value']['graph_model'][1]
                    graph_image = GraphImage(xlim, ylim, title, xlabel, ylabel, graph_params, font=graph_font)
                    graph_image.add_plots(graph_models)
                    img_tag = graph_image.get_embedded_html_image(figsize=(200, 200))
                # Add graph options
                param_fields = get_fields_from_params(field['value']['parameters'])
                for param_key, param_field in param_fields.items():
                    caption = param_field['caption']
                    unit = param_field['unit']
                    value = param_field['value']
                    status_enable = param_field['status_enable']
                    param_type = param_field['type']
                    if status_enable:
                        if param_type == 'heading':
                            lines.append('<b>' + clean(caption) + '</b>')
                        else:
                            lines.append(clean(caption + ' : ' + str(value) + ' ' + unit))
                # Parameters as a block under the graph, one per line
                params = '<div class="graph-params">' + '<br>'.join(lines) + '</div>' if lines else ''
                table['Value'].append(img_tag + params)
                index += 1
            else:
                table['Sl.No.'].append(index)
                table['Description'].append(clean(field['caption']))
                if field['selection_list']:
                    table['Value'].append(with_unit(field['selection_list'][field['value']][0], field['unit']))
                else:
                    title = field['value'][0]
                    if insert_graph:
                        from .graph import GraphImage
                        xlim, ylim, xlabel, ylabel, graph_params = field['graph_options']
                        graph_models = field['value'][1]
                        graph_image = GraphImage(xlim, ylim, title, xlabel, ylabel, graph_params, font=graph_font)
                        graph_image.add_plots(graph_models)
                        img_tag = graph_image.get_embedded_html_image(figsize=(200, 200))
                        table['Value'].append(img_tag)
                    else:
                        table['Value'].append(clean(title))
                index += 1
    return pd.DataFrame(table).to_html(index=False, escape=False, classes='element_fields')
    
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
    
