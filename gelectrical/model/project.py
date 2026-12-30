#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# project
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

import logging, copy, datetime

# local files import
from .. import undo
from ..core import constants, style
from ..core.fields import ReferenceCounter, new_project_settings, get_fields_dict_trunc, update_fields_dict
from ..core.undoable import group, undoable
from ..elementmodel import registry
from ..elementmodel.tooltips import assign_result_tooltips
from .drawing import DrawingModel
from .networkmodel import NetworkModel
from .zonesolver import ReturnPathModel
from .rulescheck import electrical_rules_check
from .studyresults import StudyResults
from .analysiscontext import AnalysisContext
from . import earthnetworks
from ..design import registry as registry_of_designs
from ..persistence import migrations

# Get logger object
log = logging.getLogger(__name__)


PROGRAM_DEFAULT_CODES = ('drawing_field_dept', 'drawing_field_techref', 'drawing_field_created',
                         'drawing_field_approved', 'drawing_field_lang', 'drawing_field_address',
                         'drawing_field_logo')


def default_project_fields(program_settings=None):
    """Settings of a new project: the defaults, with the Information values
    of the program settings 'Defaults' page (when given)"""
    fields = new_project_settings()
    if program_settings:
        for code in PROGRAM_DEFAULT_CODES:
            if code in program_settings:
                fields['Information'][code]['value'] = copy.deepcopy(program_settings[code]['value'])
    return fields


def fault_analysis(network, project_fields):
    """The :class:`AnalysisContext` of the short circuits in a network that is not the one of the
    project: one in which an element is cut open (:mod:`supplysides`)"""
    from .studies import EarthFaultStudy, PowerNetworks, SymmetricalFaultStudy, fault_settings
    settings = project_fields['Simulation']
    power = PowerNetworks(network, settings['grid_frequency']['value'], 'faults')
    network.two_wire.set_node_voltages(power.line_fault.node_voltages)
    results, return_path = StudyResults(), ReturnPathModel.of_project(network, project_fields)
    results.add_network(power.line_fault.node_voltages, power.line_fault.elements, network.circuit_phases, network.two_wire)
    results.add_symmetrical_faults(SymmetricalFaultStudy(power.line_fault, fault_settings(settings)).run())
    results.add_earth_faults(EarthFaultStudy(power.earth_fault, fault_settings(settings), return_path).run())
    context = AnalysisContext.of_run(network, project_fields, return_path, results, results.node_results)
    context.write_node_results()
    return context


class ProjectModel:
    """Project document: drawing sheets, project fields, load profiles and
    analysis state. Headless (M2 step 6): no views and no dialogs.

    User interfaces observe the model with :meth:`subscribe`. Events
    (``callback(event, **data)``):

    * ``page_added`` (slno, model), ``page_removed`` (slno), ``page_moved``
      (from_slno, to_slno), ``page_selected`` (slno, switch_tab),
      ``page_marked`` (slno), ``pages_cleared``
    * ``tabs_changed`` (slno: one sheet or None for all)
    * ``fields_changed`` (fields): project fields replaced
    * ``diagnostics`` (results, select_callback): diagnostic or rules-check
      messages
    * ``refresh`` (redraw): element data changed, redraw the current sheet

    Arguments:
        stack: undo stack (a new ``undo.Stack`` when not given)
        program_settings: 'Defaults' page of the program settings, copied into
            the Information fields of a new project
        element_models: ``code -> class`` map (the element registry by default)
        listeners: callbacks subscribed before the first sheet is added
    """
    
    def __init__(self, stack=None, program_settings=None, element_models=None, listeners=None):
        # Data
        self.drawing_models = []
        self.fields = default_project_fields(program_settings)  # Own copy of the defaults (D4)
        self.loadprofiles = constants.default_load_profile()  # Own copy (D4)
        # Earth networks (ADR 0047): {uid: record}, see model/earthnetworks.py
        self.earth_networks = dict()
        # Earth links between networks (ADR 0047 phase 3c): {uid: record}
        self.earth_links = dict()
        # Stored report definition (optional ``proj_report`` key, ADR 0031):
        # kept as stored, validated by gelectrical.reports.document
        self.report = None
        # Data of the design modules (ADR 0080): {module id: {'schema', 'data'}}
        self.designs = dict()
        self.element_models = element_models if element_models is not None else registry.get_element_models()
        
        # State variables
        self.listeners = list(listeners) if listeners else []
        self.program_settings = program_settings
        self.drawing_model = None
        self.stack = stack if stack is not None else undo.Stack()
        self.page_no = 0
        # Analysis varables
        self.status = {}
        self.clear_status()
        self.networkmodel = None
        self.power_networks = None  # PowerNetworks, the networks of the pandapower engine
        self.results = None  # StudyResults of the runs, made with the networks
        self._analysis = None  # see the analysis property
        # Initialise tab
        self.add_page_vanilla()

    ## Notifications

    def subscribe(self, callback):
        """Call ``callback(event, **data)`` on model events"""
        self.listeners.append(callback)

    def unsubscribe(self, callback):
        if callback in self.listeners:
            self.listeners.remove(callback)

    def notify(self, event, **data):
        for callback in list(self.listeners):
            callback(event, **data)

    ## Functions
    
    def clear_status(self):
        """Clear module status"""
        self.status = {'net_model': False, 'node_elements': False, 'power_model': False, 'power_analysis': False, 'power_results': False}
    
    def get_project_fields(self, page='Information', full=False):
        if full:
            return self.fields
        else:
            return self.fields[page]
        
    def get_drawing_model_index(self, model):
        return self.drawing_models.index(model)
    
    def refresh_element_settings(self):
        """Point the elements at the current project fields after they are
        replaced, and let elements that depend on them recalculate (for
        example the project earth resistivity of Line (Custom Geometry))"""
        for drawing_model in self.drawing_models:
            for element in drawing_model.elements:
                element.project_settings_changed(self.fields)

    @undoable
    def update_project_fields(self, new_fields):
        old_fields = self.fields
        self.fields = new_fields
        self.refresh_element_settings()
        self.notify('fields_changed', fields=self.fields)
        
        self.update_tabs()
        self.update_title_blocks()
        
        yield "Update project settings"
        # Undo action
        self.update_project_fields(old_fields)

    @undoable
    def update_project_settings(self, new_fields, report):
        """Project fields and the stored report definition together (the
        project settings dialog, which also shows the report settings), one undo entry"""
        old_report, old_fields = self.report, self.fields
        self.report = copy.deepcopy(report)
        self.fields = new_fields
        self.refresh_element_settings()
        self.notify('fields_changed', fields=self.fields)

        self.update_tabs()
        self.update_title_blocks()

        yield "Update project settings"
        # Undo action
        self.update_project_settings(old_fields, old_report)

    @undoable
    def update_report_definition(self, report):
        """Set the stored report definition (``proj_report``, ADR 0031), one
        undo entry"""
        old_report = self.report
        self.report = copy.deepcopy(report)

        yield "Update report settings"
        # Undo action
        self.update_report_definition(old_report)
        
    def prepare_protection_coordination(self):
        """Selected protection/damage elements with up-to-date voltages for
        the protection coordination view; empty list if none selected"""
        selected_elements = self.get_selected(codes=constants.PROTECTION_ELEMENT_CODES + constants.DAMAGE_ELEMENT_CODES + ('element_display_node',))
        if selected_elements:
            # Populate voltage levels for breakers
            if self.status['power_results'] == False or self.stack.haschanged():
                self.setup_base_model(add_node_elements=False)  # Do not generate node elements
                self.build_power_model(which='load_flow')  # Build element voltages
                self.update_results(update_node_elements=False)  # Update element voltages. Do not overwrite node results.
        return selected_elements
        
    def default_earthing_system(self):
        """Project default earthing system (*Earthing* settings page)"""
        return self.fields.get('Earthing', {}).get('default_earthing_system', {}).get('value', 'TN-S')

    def all_elements(self):
        """Elements of every sheet"""
        return [element for drawing_model in self.drawing_models for element in drawing_model.elements]

    def refresh_earth_networks(self):
        """Selection lists of the network fields from the network list"""
        earthnetworks.refresh_network_fields(self.all_elements(), self.earth_networks)

    @undoable
    def modify_earth_networks(self, earth_networks, earth_links=None):
        """Replace the earth network list (ADR 0047) and, if given, the
        earth link list (phase 3c). Element connections to a network that is
        left out are cleared (set to none) and links to it are removed; undo
        restores them with the list."""
        old = copy.deepcopy(self.earth_networks)
        old_links = copy.deepcopy(self.earth_links)
        links = copy.deepcopy(self.earth_links if earth_links is None else earth_links)
        cleared = []
        for element in self.all_elements():
            for code in earthnetworks.network_field_codes(element):
                uid = element.fields[code]['value']
                if uid and uid not in earth_networks:
                    cleared.append((element, code, uid))
                    element.set_text_field_value(code, constants.EARTH_NETWORK_NONE)
        self.earth_networks = copy.deepcopy(earth_networks)
        self.earth_links = {uid: record for uid, record in links.items()
                            if record['a'] in earth_networks and record['b'] in earth_networks}
        self.refresh_earth_networks()

        yield "Update earth networks"
        # Undo action
        self.earth_networks = old
        self.earth_links = old_links
        for element, code, uid in cleared:
            element.set_text_field_value(code, uid)
        self.refresh_earth_networks()

    def soil_couplings(self):
        """Earth networks coupled through the soil (:func:`registry.soil_couplings`)"""
        return registry_of_designs.soil_couplings(self)

    @undoable
    def modify_design(self, module_id, schema, data, text, earth_networks=None):
        """Replace the data of a design module (ADR 0080). ``text`` is the undo
        label. ``earth_networks`` are the changed records of the earth network
        list (``{uid: record}``), for resistances that the module works out."""
        old_designs, old_networks = self.designs, copy.deepcopy(self.earth_networks)
        self.designs = {**self.designs, module_id: {'schema': schema, 'data': copy.deepcopy(data)}}
        if earth_networks:
            self.earth_networks.update(copy.deepcopy(earth_networks))
            self.refresh_earth_networks()

        yield text
        # Undo action
        self.designs = old_designs
        self.earth_networks = old_networks
        self.refresh_earth_networks()

    @undoable
    def assign_element_networks(self, element):
        """Give an element placed in the project its own earth networks
        (:func:`earthnetworks.assign_networks`): defaults for a new element,
        none for a pasted one"""
        old_networks = copy.deepcopy(self.earth_networks)
        codes = earthnetworks.network_field_codes(element)
        old_values = {code: element.fields[code]['value'] for code in codes}
        earthnetworks.assign_networks(self.earth_networks, element)
        self.refresh_earth_networks()
        # The element is not on a sheet yet, so the call above does not reach it
        earthnetworks.refresh_network_fields([element], self.earth_networks)

        yield "Earth networks of a placed element"
        # Undo action
        self.earth_networks = old_networks
        for code, value in old_values.items():
            element.fields[code]['value'] = value
        self.refresh_earth_networks()

    @undoable
    def apply_earthing_preset(self, element, suffix='', keep=()):
        """Apply the preset of the earthing system now set on a source
        winding (field suffix ``suffix``) or busbar (ADR 0047 section 4a,
        :func:`earthnetworks.preset_values`). Field codes in ``keep`` (set
        by the user in the same command) are not changed."""
        old_networks = copy.deepcopy(self.earth_networks)
        system = element.fields['earthing_system' + suffix]['value']
        values = earthnetworks.preset_values(self.earth_networks, element, suffix, system,
                                             self.default_earthing_system())
        values = {code: value for code, value in values.items() if code not in keep}
        old_values = {code: element.fields[code]['value'] for code in values}
        for code, value in values.items():
            element.set_text_field_value(code, value)
        self.refresh_earth_networks()

        yield "Earthing system preset"
        # Undo action
        self.earth_networks = old_networks
        for code, value in old_values.items():
            element.set_text_field_value(code, value)
        self.refresh_earth_networks()

    @undoable
    def modify_loadprofiles(self, loadprofiles):
        loadprofiles_old = copy.deepcopy(self.loadprofiles)
        self.loadprofiles = loadprofiles

        yield "Update load profiles"
        # Undo action
        self.loadprofiles = loadprofiles_old
    
    def append_page(self, copy_selected_sheet=False):
        model = DrawingModel(self)
        slno = self.get_page_nos()
        cur_slno = self.page_no
        # Except first page copy fields from selected page
        if slno > 0:
            # Copy model from first page or selected page
            if copy_selected_sheet:
                base_model = self.drawing_models[cur_slno].get_model()
            else:
                base_model = self.drawing_models[0].get_model()
            model.set_model(base_model, copy_elements=False)
            model.fields['sheet_no']['value'] = str(slno + 1)
            model.fields['date_of_issue']['value'] = datetime.datetime.today().strftime('%Y-%m-%d')
        sheet_name = "Sheet " + str(self.get_page_nos() + 1)
        model.set_sheet_name(sheet_name)
        add_slno = self.add_page(slno, model)
    
    @undoable
    def add_page(self, slno, model):
        self.add_page_vanilla(slno, model)
        
        yield "Add page at " + str(slno)
        # Undo action
        self.remove_page(slno)
        
    def add_page_vanilla(self, slno=None, model=None):
        if model:
            self.drawing_model = model
        else:
            self.drawing_model = DrawingModel(self)
            sheet_name = "Sheet " + str(self.get_page_nos() + 1)
            self.drawing_model.set_sheet_name(sheet_name)
            self.drawing_model.fields['date_of_issue']['value'] = datetime.datetime.today().strftime('%Y-%m-%d')
            
        if slno:
            # Setup model
            self.drawing_models.insert(slno, self.drawing_model)
            add_slno = slno
        else:
            # Setup model
            self.drawing_models.append(self.drawing_model)
            add_slno = self.get_page_nos() -1
        self.notify('page_added', slno=add_slno, model=self.drawing_model)
        self.set_page(add_slno)  # Switch to added page
        return add_slno
        
    @undoable
    def remove_page(self, slno):
        delete_slno = None
        if self.get_page_nos() > 1 and slno < self.get_page_nos():
            del_model = self.drawing_models.pop(slno)
            self.notify('page_removed', slno=slno)
            delete_slno = slno
            if slno != 0:
                self.set_page(slno-1)
            else:
                self.set_page(0)
                
        yield "Remove page at " + str(delete_slno)
        # Undo action
        if delete_slno:
            self.add_page(delete_slno, del_model)

    @undoable
    def reorder_tab(self, prev_pagenum, pagenum):
        if prev_pagenum != pagenum:
            model = self.drawing_models.pop(prev_pagenum)
            self.drawing_models.insert(pagenum, model)
            self.notify('page_moved', from_slno=prev_pagenum, to_slno=pagenum)
            self.set_page(pagenum)
            self.update_tabs()
            self.reg_refs_sheets()

        yield 'Reorder tab - from {} to {}'.format(prev_pagenum, pagenum)
        if prev_pagenum != pagenum:
            self.reorder_tab(pagenum, prev_pagenum)
            self.update_tabs()
            self.reg_refs_sheets()
            
    def clear_all(self):
        # Delete all pages except first
        for slno in range(0,self.get_page_nos()):
            if self.get_page_nos() > 1:
                self.drawing_models.pop(0)
                self.notify('page_removed', slno=0)
        # Clear first page model
        blank_model = DrawingModel(self).get_model()
        self.drawing_models[0].set_model(blank_model)
        self.report = None
        self.earth_networks = dict()
        self.earth_links = dict()
        self.designs = dict()
        self.clear_status()
        self.clear_results()
        log.info('ProjectModel - clear_all - cleared all models')
        
    def get_page_nos(self):
        return len(self.drawing_models)
        
    def set_page(self, slno, switch_tab=True):
        """Select the current sheet"""
        if slno < self.get_page_nos():
            self.drawing_model = self.drawing_models[slno]
            self.notify('page_selected', slno=slno, switch_tab=switch_tab)
            self.update_tabs(slno)
            self.page_no = slno
                
    def mark_page(self, slno):
        """Highlight a sheet (selection of diagnostic messages)"""
        self.notify('page_marked', slno=slno)
    
    def update_tabs(self, slno=None):
        """Update sheet numbers from the sheet order"""
        if slno is not None:
            self.drawing_models[slno].fields['sheet_no']['value'] = str(slno + 1)
        else:
            for slno_ in range(0, self.get_page_nos()):
                self.drawing_models[slno_].fields['sheet_no']['value'] = str(slno_ + 1)
        self.notify('tabs_changed', slno=slno)
                
    def update_title_blocks(self):
        for drawing_model in self.drawing_models:
            drawing_model.update_title_block()            
                
    def select_networkmodel(self, model, clear=True):
        if clear:
            self.de_select_all()
            self.update_tabs()
        if model:
            for code, elementids in model:
                if code == 'node':
                    for k1, drawing_model in enumerate(self.drawing_models):
                        for k2, element in enumerate(drawing_model.elements):
                            if (k1,k2) in self.networkmodel.gnode_element_mapping_inverted:
                                gnodes = self.networkmodel.gnode_element_mapping_inverted[(k1,k2)]
                                for gnode in gnodes:
                                    if gnode in elementids:
                                        element = self.drawing_models[k1][k2]
                                        element.set_selection(select=True, color=style.COLOR_SELECTED_WARNING)
                                        self.mark_page(k1)
                else:
                    for k1,k2 in elementids:
                        element = self.drawing_models[k1][k2]
                        element.set_selection(select=True, color=style.COLOR_SELECTED_WARNING)
                        self.mark_page(k1)
            self.notify('refresh', redraw=True)
        log.info('ProjectModel - select_powermodel - select')

    def de_select_all(self):
        for k1, drawing_model in enumerate(self.drawing_models):
            for k2, element in enumerate(drawing_model.elements):
                element.set_selection(select=False)
        log.info('ProjectModel - de_select_all - deselected')
        
    def get_selected(self, codes=None):
        # Get selected elements from each sheet and consolidate
        selected_elements_comb = {}
        for drawing_model in self.drawing_models:
            selected_elements = drawing_model.get_selected(codes=codes, with_time_stamp=True)
            selected_elements_comb.update(selected_elements)
        # Sort elements by selection timestamp
        if selected_elements_comb:
            sorted_keys = sorted(list(selected_elements_comb.keys()))
            selected_elements_list = [selected_elements_comb[i] for i in sorted_keys]
        else:
            selected_elements_list = []
        return selected_elements_list

    def get_selected_codes(self, codes=None):
        # Get selected elements from each sheet and consolidate
        selected_elements_comb = {}
        for page, drawing_model in enumerate(self.drawing_models):
            selected_elements = drawing_model.get_selected_codes(codes=codes, with_time_stamp=True, page=page)
            selected_elements_comb.update(selected_elements)
        # Sort elements by selection timestamp
        if selected_elements_comb:
            sorted_keys = sorted(list(selected_elements_comb.keys()))
            selected_slnos = [selected_elements_comb[i] for i in sorted_keys]
        else:
            selected_slnos = []
        return selected_slnos
    
    ## Analysis functions
    
    def setup_base_model(self, build_ana_model=True, add_node_elements=True):
        self.clear_status()
        self.networkmodel = NetworkModel(self)
        # Setup base elements
        self.networkmodel.setup_base_elements()
        if build_ana_model:
            # Setup node variables
            self.networkmodel.setup_global_nodes()
            # Build graph model
            self.networkmodel.build_graph_model()
            self.status['net_model'] = True
            log.info('ProjectModel - setup_base_model - model generated')
            # Build and add node elements
            if add_node_elements:
                node_elements = self.networkmodel.setup_node_elements()
                self.clear_results(clear_elements=False)
                with group(self, "Add node elements"):
                    for (k1, gnode), node_element in node_elements.items():
                        drawing_model = self.drawing_models[k1]
                        drawing_model.insert_element_at_index(node_element)
                    self.status['node_elements'] = True
                    log.info('ProjectModel - setup_base_model - node elements added')
        
    def build_power_model(self, which='all'):
        """Build the pandapower networks: ``which`` is 'all', or 'load_flow'
        if the faults are not needed (see :class:`PowerNetworks`)"""
        if self.status['net_model']:
            sim_settings = self.get_project_fields(page='Simulation')
            f_hz = sim_settings['grid_frequency']['value']
            from .studies import PowerNetworks  # lazy: pandapower loads on the first analysis
            self.power_networks = PowerNetworks(self.networkmodel, f_hz, which)
            self.networkmodel.two_wire.set_node_voltages(self.power_networks.load_flow.node_voltages)
            self.results = StudyResults()
            self.results.add_network(self.power_networks.load_flow.node_voltages, self.power_networks.load_flow.elements,
                                     self.networkmodel.circuit_phases, self.networkmodel.two_wire)
            self.status['power_model'] = True
            log.info('ProjectModel - build_power_model - model generated')
        else:
            raise RuntimeError('ProjectModel - build_power_model - Network model not built')
        
    def run_diagnostics(self):
        """Run Diagnostics"""
        if self.status['power_model']:
            log.info('ProjectModel - run_diagnostics - running diagnostic...')
            from .studies import run_diagnostics
            messages, ret_code = run_diagnostics(self.power_networks.load_flow)
            self.notify('diagnostics', results={'Electrical Model': messages}, select_callback=self.select_networkmodel)
            self.status['power_analysis'] = True
            log.info('ProjectModel - run_diagnostics - diagnostic run')
            return ret_code
        else:
            raise RuntimeError('ProjectModel - run_diagnostics - Power model not built')
        
    def _choose_load_flow(self, **run):
        """True to run the load flow unbalanced. The reason, if it is not the
        project setting that decides, is kept in ``results.load_flow_choice``
        (``studies.choice``)."""
        from .studies import choose_load_flow
        setting = self.get_project_fields(page='Simulation')['power_flow_3ph']['value']
        self.results.load_flow_choice = choose_load_flow(self.power_networks.load_flow, setting, **run)
        return self.results.load_flow_choice.three_phase

    def _add_load_flow_messages(self, result):
        """Say which parts of the network the load flow could not solve"""
        choice = self.results.load_flow_choice
        self.results.load_flow_choice = choice.with_result(self.networkmodel, result)

    def _return_path(self):
        """The :class:`ReturnPathModel` of the network with the present settings. The load
        flow and the earth faults use the same one."""
        self.results.return_path = ReturnPathModel.of_project(self.networkmodel, self.get_project_fields(full=True),
                                                              self.results.return_path)
        return self.results.return_path

    def run_powerflow(self, pf_type):
        """Run power flow"""
        if self.status['power_model']:
            from .studies import LoadFlowStudy
            diversity = pf_type == 'Power flow with diversity'
            three_phase = self._choose_load_flow(diversity=diversity)
            study = LoadFlowStudy(self.power_networks.load_flow, self._return_path(), three_phase, diversity)
            result = study.run()
            self.results.add_load_flow(result)
            self._add_load_flow_messages(result)
            log.info('ProjectModel - run_powerflow%s - calculation run', ' (3ph)' if three_phase else '')
            self.status['power_analysis'] = True
        else:
            raise RuntimeError('ProjectModel - run_powerflow - Power model not built')
    
    def run_powerflow_timeseries(self):
        """Run power flow"""
        if self.status['power_model']:
            from .studies import TimeSeriesStudy
            three_phase = self._choose_load_flow(time_series=True)
            study = TimeSeriesStudy(self.power_networks.load_flow, self._return_path(), self.loadprofiles, three_phase)
            result = study.run()
            self.results.add_time_series(result)
            self._add_load_flow_messages(result)
            log.info('ProjectModel - run_powerflow_timeseries%s - calculation run', ' (3ph)' if three_phase else '')
            self.status['power_analysis'] = True
        else:
            raise RuntimeError('ProjectModel - run_powerflow_timeseries - Power model not built')
    
    def run_sym_sccalc(self):
        """Run symmetric short circuit calculation"""
        if self.status['power_model']:
            from .studies import SymmetricalFaultStudy, fault_settings
            sim_settings = self.get_project_fields(page='Simulation')
            study = SymmetricalFaultStudy(self.power_networks.line_fault, fault_settings(sim_settings))
            self.results.add_symmetrical_faults(study.run(), sim_settings['show_impedances']['value'])
            self.status['power_analysis'] = True
            log.info('ProjectModel - run_sym_sccalc - calculation run')
        else:
            raise RuntimeError('ProjectModel - run_sym_sccalc - Power model not built')
    
    def run_linetoground_sccalc(self):
        """Run line to ground short circuit calculation"""
        if self.status['power_model']:
            from .studies import EarthFaultStudy, fault_settings
            settings = self.get_project_fields(full=True)
            study = EarthFaultStudy(self.power_networks.earth_fault, fault_settings(settings['Simulation']),
                                    self._return_path())
            self.results.add_earth_faults(study.run(), settings['Simulation']['show_impedances']['value'])
            self.status['power_analysis'] = True
            log.info('ProjectModel - run_linetoground_sccalc - calculation run')
        else:
            raise RuntimeError('ProjectModel - run_linetoground_sccalc - Power model not built')

    @property
    def analysis(self):
        """The :class:`AnalysisContext` of the last results update. None if there
        was no update yet, or if the network was built again since then, as the
        values do not belong to the new network."""
        if self._analysis is not None and self._analysis.network is not self.networkmodel:
            self._analysis = None
        return self._analysis

    def _analysis_context(self, results, node_results=None):
        """The :class:`AnalysisContext` of the present network and ``results``.
        It uses the return path model of the line to earth run, if that was made
        for this network and the present settings."""
        settings = self.get_project_fields(full=True)
        faults = results.earth_faults if results is not None else None
        return_path = ReturnPathModel.of_project(self.networkmodel, settings, faults and faults.return_path)
        return AnalysisContext.of_run(self.networkmodel, settings, return_path, results, node_results,
                                      lambda network: fault_analysis(network, settings))

    def run_rulescheck(self):
        """Run electrical rules check and report errors in diagnostic view"""
        log.info('ProjectModel - run_rulescheck - running rulescheck...')
        settings = self.get_project_fields(full=True)
        sim_settings = settings['Simulation']
        rules_settings = settings['Rules Check']
        if self.analysis is None:
            # There are no results for this network yet. The earthing rules still
            # need the earthing systems and time limits, so work these out now.
            context = self._analysis_context(self.results)
            context.write_node_results()
            context.write_earthing_results()
            self._analysis = context
        diagnostic_results = electrical_rules_check(self.analysis, sim_settings, rules_settings)
        self.notify('diagnostics', results=diagnostic_results, select_callback=self.select_networkmodel)
        log.info('ProjectModel - run_rulescheck - rulescheck run')
        
    def update_results(self, update_node_elements=True):
        """ Update analysis results"""

        if self.status['power_model']:
            # Step 1: the earthing values first, as they add node results
            # (earth potential rise, IT second fault) that must be copied below
            context = self._analysis_context(self.results, self.results.node_results)
            context.write_node_results()
            # Step 2: copy the results of the runs to the elements
            self.results.copy_to_elements(self.networkmodel)
            # Step 3: earthing results of the elements (system, time limits,
            # IT first fault)
            context.write_earthing_results()
            # Step 3b: selectivity with the upstream device and let-through
            # values of lines (ADR 0059), from the node fault currents
            context.write_protection_results()
            self._analysis = context
            # Step 4: tooltips of the results, which the calculations leave
            # out (the inspector shows them on each result row)
            for node_result in self.results.node_results.values():
                assign_result_tooltips(node_result)
            for element in self.networkmodel.base_elements.values():
                assign_result_tooltips(element.res_fields, element.code)
            # Step 5: copy the node results to the node elements
            if update_node_elements and self.status['node_elements']:
                for (k1, gnode), node_element in self.networkmodel.node_elements.items():
                    if gnode in self.results.node_results:
                        node_element.res_fields = copy.deepcopy(self.results.node_results[gnode])
            self.status['power_results'] = True
            log.info('ProjectModel - update_results - results updated')
            self.notify('refresh', redraw=False)
        else:
            log.info('ProjectModel - update_results - no results to update')

    def clear_results(self, clear_elements=True):
        """ Clear analysis results"""
        with group(self, "Clear analysis results"):
            for drawing_model in self.drawing_models:
                drawing_model.clear_results(clear_elements)
        
    ## Model functions
    
    @undoable
    def renumber_elements(self, mode):
        """Renumber drawing elements"""
        
        # Setup network model
        self.setup_base_model(build_ana_model=False)
        base_elements = self.networkmodel.get_elements_sorted_loc()  # Get sorted element dict
        
        # Setup local variables
        refs = ReferenceCounter(1)  # Counter for base references
        prefix_codes = dict()  # Prefix codes for elements for assembly references
        changed = []  # Undo tracking of changed elements
        base_ref = dict()  # Base references dictionary
        for code, model in self.element_models.items():
            if code not in constants.NON_ELEMENT_CODES:
                base_ref[code] = model(project_settings=self.get_project_fields(full=True)).fields['ref']['value'].strip('?')
        base_ref['element_assembly'] = 'A'
        
        # Get selected elements
        if mode == "Selected elements only":
            selected_elements = self.get_selected()
            selected_keys = self.get_selected_codes()
        
        # Update largest refs for assembly elements
        if mode in ("New elements only", "Selected elements only"):
            for key, model in base_elements.items():
                code = model.code
                if code == 'element_assembly':
                    code_ref = base_ref[code]
                    ref = model.fields['ref']['value']
                    try:
                        count = int(ref.lstrip(code_ref))
                        refs[code_ref] = max(refs[code_ref], count+1)
                    except:
                        pass
                    
        # Number assembly elements
        if mode == "All":
            for key, model in base_elements.items():
                code = model.code
                if code == 'element_assembly':
                    code_ref = base_ref[code]
                    ref = model.fields['ref']['value']
                    new_ref = code_ref + str(refs[code_ref])
                    refs[code_ref] += 1
                    base_elements[key].set_text_field_value('ref', new_ref)
                    changed.append([key, ref])
        elif mode == "New elements only":
            for key, model in base_elements.items():
                code = model.code
                if code == 'element_assembly':
                    code_ref = base_ref[code]
                    ref = model.fields['ref']['value']
                    if ref.strip('?') == code_ref:
                        new_ref = code_ref + str(refs[code_ref])
                        refs[code_ref] += 1
                        base_elements[key].set_text_field_value('ref', new_ref)
                        changed.append([key, ref])
        elif mode == "Selected elements only":
            for key, model in zip(selected_keys, selected_elements):
                code = model.code
                if code == 'element_assembly':
                    code_ref = base_ref[code]
                    ref = model.fields['ref']['value']
                    new_ref = code_ref + str(refs[code_ref])
                    refs[code_ref] += 1
                    base_elements[key].set_text_field_value('ref', new_ref)
                    changed.append([key, ref])
        
        # Update prefix for elements inside assembly
        for key, model in base_elements.items():
            code = model.code
            if code == 'element_assembly':
                code_ref = base_ref[code]
                children = model.get_children()
                for drg_no, element_index in children:
                    prefix_codes[(drg_no, element_index)] = model.fields['ref']['value'] + '-'
        
        # Update largest refs for elements
        if mode in ("New elements only", "Selected elements only"):
            for key, model in base_elements.items():
                code = model.code
                if code not in constants.NON_ELEMENT_CODES:
                    code_ref = base_ref[code]
                    if key in prefix_codes:
                        prefix = prefix_codes[key]
                    else:
                        prefix = ''
                    ref = model.fields['ref']['value']
                    try:
                        # Add prefixed base to base_ref
                        if prefix + code not in base_ref:
                            base_ref[prefix + code] = prefix + code_ref
                        prefix_code_ref = base_ref[prefix + code]
                        count = int(ref.lstrip(prefix_code_ref))
                        refs[prefix_code_ref] = max(refs[prefix_code_ref], count+1)
                    except:
                        pass
        
        # Number remaining elements
        if mode == "All":
            for key, model in base_elements.items():
                code = model.code
                if code not in constants.NON_ELEMENT_CODES:
                    code_ref = base_ref[code]
                    if key in prefix_codes:
                        prefix = prefix_codes[key]
                        base_ref[prefix + code] = prefix + code_ref
                    else:
                        prefix = ''
                    prefix_code_ref = base_ref[prefix + code]
                    ref = model.fields['ref']['value']
                    new_ref = prefix + code_ref + str(refs[prefix_code_ref])
                    refs[prefix_code_ref] += 1
                    base_elements[key].set_text_field_value('ref', new_ref)
                    changed.append([key, ref])
        elif mode == "New elements only":
            # Modify references
            for key, model in base_elements.items():
                code = model.code
                if code not in constants.NON_ELEMENT_CODES:
                    code_ref = base_ref[code]
                    if key in prefix_codes:
                        prefix = prefix_codes[key]
                    else:
                        prefix = ''
                    ref = model.fields['ref']['value']
                    if ref.strip('?') == code_ref:
                        prefix_code_ref = base_ref[prefix + code]
                        new_ref = prefix + code_ref + str(refs[prefix_code_ref])
                        refs[prefix_code_ref] += 1
                        base_elements[key].set_text_field_value('ref', new_ref)
                        changed.append([key, ref])
        elif mode == "Selected elements only":
            for key, model in zip(selected_keys, selected_elements):
                code = model.code
                if code not in constants.NON_ELEMENT_CODES:
                    code_ref = base_ref[code]
                    if key in prefix_codes:
                        prefix = prefix_codes[key]
                    else:
                        prefix = ''
                    ref = model.fields['ref']['value']
                    prefix_code_ref = base_ref[prefix + code]
                    new_ref = prefix + code_ref + str(refs[prefix_code_ref])
                    refs[prefix_code_ref] += 1
                    base_elements[key].set_text_field_value('ref', new_ref)
                    changed.append([key, ref])
        self.notify('refresh', redraw=False)
        yield "Renumber Elements - " + mode
        # Undo action
        for key, ref in changed:
            base_elements[key].set_text_field_value('ref', ref)

    def reg_refs_sheets(self):
        mapping = {}  # Maps 'CRX' -> [(sheetno, element), ... ]
        mapping_sheetnos = {}  # Maps 'CRX' -> [sheetno1, ... ]
        # Populate mapping
        for drawing_model in self.drawing_models:
            sheetno = drawing_model.fields['sheet_no']['value']
            slnos = drawing_model.get_element_codes(codes=constants.REFERENCE_CODES)
            for slno in slnos:
                element = drawing_model.elements[slno]
                ref = element.fields['ref']['value']
                if ref not in ('', '?', 'CR?'):
                    # Update mapping
                    if ref in mapping:
                        mapping[ref].append((sheetno, element))
                    else:
                        mapping[ref] = [(sheetno, element)]
                    # Update mapping_sheetnos
                    if ref in mapping_sheetnos:
                        mapping_sheetnos[ref].append(sheetno)
                    else:
                        mapping_sheetnos[ref] = [sheetno]
        # Update sheet refs
        for ref, item_list in mapping.items():
            for (sheetno, element) in item_list:
                sheetnos = mapping_sheetnos[ref][:]
                sheetnos.remove(sheetno)
                sheetnos = set(sheetnos)
                if sheetnos:
                    refstr = ','.join(sheetnos)
                    element.fields['sheet']['value'] = refstr
            
    def get_reference_code(self):
        """Get unique reference code"""
        # Setup network model
        self.setup_base_model(build_ana_model=False)
        base_elements = self.networkmodel.base_elements
        # Setup local variables
        counter = 1
        # Update largest counter for reference elements
        for key, model in base_elements.items():
            code = model.code
            if code in constants.REFERENCE_CODES:
                ref = model.fields['ref']['value']
                try:
                    count = int(ref.lstrip('CR'))
                    counter = max(counter, count+1)
                except:
                    pass
        return 'CR' + str(counter)
    
    def link_references(self, base_ref, selected_dict, copy_titles=False):
        """Link reference items"""
        (selected_page, selected_slno) = base_ref
        selected_element = copy.deepcopy(self.drawing_models[selected_page][selected_slno])
        
        reference = selected_element.fields['ref']['value']
        if reference in ('', '?', 'CR?'):
            reference = self.get_reference_code()
        sheet = str(selected_page + 1)
        title = selected_element.fields['title']['value']
        subtitle = selected_element.fields['sub_title']['value']
        selected_sheets = [str(page+1) for page in selected_dict if selected_dict[page]]
        if sheet not in selected_sheets:
            selected_sheets.append(sheet)
            
        with group(self, "Link reference " + reference):
            for page, el_nos in selected_dict.items():
                if el_nos:
                    for el_no in el_nos:
                        element = copy.deepcopy(self.drawing_models[page][el_no])
                        selected_sheets_element = [x for x in selected_sheets if x != str(page+1)] 
                        element.fields['ref']['value'] = reference
                        element.fields['sheet']['value'] =  ','.join(selected_sheets_element)
                        if copy_titles:
                            element.fields['title']['value'] = title
                            element.fields['sub_title']['value'] = subtitle
                        self.drawing_models[page].update_element_at_index(element ,el_no)
            selected_element.fields['ref']['value'] = reference
            selected_sheets.remove(sheet)
            selected_element.fields['sheet']['value'] =  ','.join(selected_sheets)
            self.drawing_models[selected_page].update_element_at_index(selected_element ,selected_slno)
    
    ## Storage

    def get_model(self):
        """Get storage model"""
        proj_pages = []
        drawing_names = []
        for slno, drawing_model in enumerate(self.drawing_models):
            page_name = 'proj_drawing_page_' + str(slno)+'.json'
            proj_pages.append((page_name, drawing_model.get_model()))
            drawing_names.append(page_name)
        proj_pages.append(('proj_loadprofiles.json', self.loadprofiles))
        proj_pages += registry_of_designs.to_storage(self.designs)
        proj_settings = {'proj_drawing_names'  : drawing_names,
                         'proj_fields'         : get_fields_dict_trunc(self.fields),
                         'proj_earth_networks' : earthnetworks.stored_networks(self.earth_networks)}
        # Additive optional keys (ADR 0031): only written when set
        if self.earth_links:
            proj_settings['proj_earth_links'] = earthnetworks.stored_links(self.earth_links)
        if self.report is not None:
            proj_settings['proj_report'] = copy.deepcopy(self.report)
        return [proj_settings, proj_pages]
            
    def set_model(self, document, pages):
        """Set storage model"""
        self.clear_all()
        if ('proj_drawing_names' in document and 
            'proj_fields' in document and 
            'proj_loadprofiles.json' in pages):
            self.fields = update_fields_dict(self.fields, document['proj_fields'])
            # Kept as stored, also when this version cannot read it (ADR 0031)
            self.report = copy.deepcopy(document.get('proj_report'))
            self.notify('fields_changed', fields=self.fields)
            self.loadprofiles = pages['proj_loadprofiles.json']
            # Older files: element fields and networks of the current
            # version (ADR 0043, 0047). Step 1 works on the stored data.
            version = document.get('_file_version')
            version_0 = version == constants.PROJECT_FILE_VER_0
            if version_0:
                pages = migrations.migrate_v0_to_v1(document, pages)
            if version in (constants.PROJECT_FILE_VER_0, constants.PROJECT_FILE_VER_1):
                networks, pages = migrations.migrate_v1_to_v2(document, pages)
            else:
                networks = earthnetworks.networks_from_storage(document.get('proj_earth_networks'))
                pages = migrations.migrate_v2_grids(document, pages, networks)
            # Line data of ADR 0056, from the stored values (every version)
            pages = migrations.migrate_line_data(pages)
            # Earlier defaults of fields added later (ADR 0063, every version)
            pages = migrations.migrate_element_defaults(pages)
            self.earth_networks = networks
            self.earth_links = earthnetworks.links_from_storage(document.get('proj_earth_links'), networks)
            self.designs = registry_of_designs.from_storage(pages, self)
            slno = 0
            for page_name, page in pages.items():
                if page_name.startswith('proj_drawing_page_'):
                    if slno > 0:
                        self.append_page()
                    self.drawing_models[slno].set_model(page)
                    slno += 1
            # Step 2 needs the network nodes
            if version_0:
                migrations.finish_v0_to_v1(self)
            self.refresh_earth_networks()
        else:
            return False
        # Switch to first page
        self.update_tabs()
        self.set_page(0)
