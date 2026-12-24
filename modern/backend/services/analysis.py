# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Analysis service (docs/architecture/backend.md section 6).

``analysis.start`` captures the committed snapshot, returns a job id at once
and runs the legacy pipeline (``gelectrical.analysis.run_analysis``) on a
detached copy of the project on the job thread. The live document is never
changed: node display elements exist only in the copy (E09 *Changed*:
results overlay keyed by node identity). Results are stored per session with
the revision they were computed from and reported ``stale`` after edits.
"""

import logging
import os
import time

from gelectrical.analysis import (AnalysisSettings, AnalysisResult, AnalysisError, run_analysis,
                                  run_rules_check)
from gelectrical.analysis.pipeline import POWERFLOW_METHODS
from gelectrical.core import constants, fields
from gelectrical.model import resultoverlay
from gelectrical.symbols import overlay as overlay_places
from gelectrical.reports import export as reports

from .. import document, dto
from ..protocol import ServiceError, FILE_ERROR, json_safe, invalid, validation, not_found
from ..registry import query, session_method
from .common import require_bool, require_choice, require_str, require_uid_list
from .drawing import node_identities

log = logging.getLogger(__name__)

_STAGES = ((0.6, 'results'), (0.5, 'sc_gf'), (0.4, 'sc_sym'), (0.3, 'powerflow'),
           (0.2, 'diagnostics'), (0.1, 'power_model'), (0.0, 'base_model'))


def _stage(fraction):
    for limit, name in _STAGES:
        if fraction >= limit:
            return name
    return 'base_model'


class AnalysisState:
    """Results of one analysis run (owned by the session)"""

    def __init__(self, job_id, revision, settings, three_phase):
        self.job_id = job_id
        self.revision = revision
        self.settings = settings
        self.three_phase = three_phase
        self.project = None         # analysed copy (job thread only)
        self.snapshot = None        # the document as it was analysed
        self.key_to_uid = {}        # element key of the copy -> uid
        self.result = None          # AnalysisResult
        self.error = None
        self.elements = {}          # uid -> result field records
        self.nodes = []             # node overlay
        self.diagnostics = []
        self.rules = None
        self.node_keys = {}         # global node number -> node key
        self.node_members = {}      # global node number -> uids of the elements at the node
        self.network_epr = {}       # earth network uid -> worst earth potential rise (V), C29
        self.network_faults = []    # earth currents of the earth networks for each fault (_network_faults)
        self.export = None          # analysis export folder and files (F06)
        self.duration_s = None

    def node_key(self, gnode):
        return self.node_keys.get(gnode, 'gnode:%s' % gnode)

    def node_elements(self, gnode):
        return self.node_members.get(gnode, [])

    def messages(self, results, key_to_uid):
        return dto.message_list(results, key_to_uid, self.node_key, self.node_elements)

    def summary(self, current_revision):
        result = self.result
        return {'job': self.job_id, 'revision': self.revision, 'stale': self.revision != current_revision,
                'completed': bool(result and result.completed), 'error': self.error,
                'steps': [step.name for step in result.steps] if result else [],
                'diagnostics_ret_code': result.diagnostics_ret_code if result else None,
                'rules_check_ready': bool(result and result.rules_check_ready),
                'rules_checked': self.rules is not None,
                'settings': {'diagnostics': self.settings.diagnostics, 'powerflow': self.settings.powerflow,
                             'pf_method': self.settings.pf_method, 'three_phase': self.three_phase,
                             'sc_sym': self.settings.sc_sym, 'sc_gf': self.settings.sc_gf},
                'export': self.export,
                'duration_s': self.duration_s}


def _key_to_uid(snapshot):
    return {(k1, k2): uid for k1, sheet in enumerate(snapshot.sheets)
            for k2, (uid, _model) in enumerate(sheet.elements)}


def _network_faults(project, identities):
    """Current of every earth network into the soil for a line-to-earth fault at each node, for the earthing design
    (ADR 0080): ``[{node, name, u_kv, i_k1_ka, t_s, basis, currents: {uid: [real, imaginary] in A}}]``. The name of a
    node is that of its busbars, otherwise of the elements on it. ``t_s`` is how long the fault lasts, as in the checks
    of the HV earth faults, and ``basis`` which device gives this time"""
    elements = {element.uid: element for model in project.drawing_models for element in model.elements
                if element.code not in constants.DISPLAY_ELEMENT_CODES}

    def name(identity):
        refs = {}
        for uid, _port in identity['members']:
            element = elements.get(uid)
            ref = element.fields.get('ref', {}).get('value') if element is not None else None
            if ref:
                refs.setdefault('busbar' in element.code, {})[str(ref)] = None
        chosen = sorted(refs.get(True) or refs.get(False) or ['Unnamed node'])
        return ', '.join(chosen[:3]) + (', ...' if len(chosen) > 3 else '')

    earthing, study = project.analysis.earthing, project.analysis.hv_faults
    results = []
    for gnode, currents in earthing.network_currents.items():
        if gnode in identities:
            t_s, basis = study.fault_time(gnode)
            results.append({
                'node': identities[gnode]['key'], 'name': name(identities[gnode]), 'u_kv': earthing.node_voltage(gnode),
                'i_k1_ka': float(earthing.lg_fault_ka[gnode]), 't_s': float(t_s), 'basis': basis,
                'currents': {uid: [round(i.real, 6), round(i.imag, 6)] for uid, i in currents.items()}})
    return results


def _collect(state, project, key_to_uid):
    """Typed results of the analysed copy (job thread)"""
    for k1, drawing_model in enumerate(project.drawing_models):
        for k2, element in enumerate(drawing_model.elements):
            uid = key_to_uid.get((k1, k2))
            if uid and element.res_fields and element.code not in constants.DISPLAY_ELEMENT_CODES:
                state.elements[uid] = dto.result_fields(element.res_fields)
    nodes = []
    powermodel = project.powermodel
    networkmodel = project.networkmodel
    if networkmodel is not None:
        identities = node_identities(project, networkmodel)
        state.node_keys = {gnode: identity['key'] for gnode, identity in identities.items()}
        state.node_members = {gnode: sorted({uid for uid, _port in identity['members']})
                              for gnode, identity in identities.items()}
        if powermodel is not None and state.result.completed:
            for gnode, identity in identities.items():
                if gnode in powermodel.node_results:
                    nodes.append(dict(identity, gnode=gnode,
                                      results=dto.result_fields(powermodel.node_results[gnode])))
            # Worst earth potential rise of each earth network, for the overlay
            if project.analysis is not None:
                state.network_epr = project.analysis.earthing.network_potentials()
                state.network_faults = _network_faults(project, identities)
    state.nodes = nodes
    state.diagnostics = state.messages(state.result.diagnostics, key_to_uid)


def _settings(project, options):
    """(AnalysisSettings, three_phase, export) from the project's Simulation
    settings, overridden by ``options``"""
    sim = project.get_project_fields(page='Simulation')
    base = AnalysisSettings.from_project(project, run_all=False)
    three_phase = bool(sim['power_flow_3ph']['value'])
    export = bool(sim['export_results']['value'])
    if options is None:
        return base, three_phase, export
    if not isinstance(options, dict):
        raise invalid('Expected an object of analysis settings', field='settings')
    allowed = ('diagnostics', 'powerflow', 'pf_method', 'three_phase', 'sc_sym', 'sc_gf', 'export')
    for key in options:
        if key not in allowed:
            raise invalid('Unknown analysis setting %r' % key, field='settings')
    for key in ('diagnostics', 'powerflow', 'sc_sym', 'sc_gf'):
        if key in options:
            setattr(base, key, require_bool(options[key], 'settings.' + key))
    if 'pf_method' in options:
        base.pf_method = require_choice(options['pf_method'], POWERFLOW_METHODS, 'settings.pf_method')
    if 'three_phase' in options:
        three_phase = require_bool(options['three_phase'], 'settings.three_phase')
    if 'export' in options:
        export = require_bool(options['export'], 'settings.export')
    return base, three_phase, export


SAVE_SETTINGS_LABEL = 'Update analysis settings'
# AnalysisSettings attribute -> Simulation field (legacy MainWindow.on_run_analysis)
_SIMULATION_FIELDS = (('diagnostics', 'run_diagnostics'), ('powerflow', 'run_powerflow'),
                      ('pf_method', 'pf_method'), ('sc_sym', 'run_sc_sym'), ('sc_gf', 'run_sc_gf'))


def _save_settings(project, analysis_settings, three_phase, export):
    sim = project.get_project_fields(page='Simulation')
    for attribute, code in _SIMULATION_FIELDS:
        sim[code]['value'] = getattr(analysis_settings, attribute)
    sim['power_flow_3ph']['value'] = three_phase
    sim['export_results']['value'] = export


# Notes of the analysis settings dialog: what each method leaves out, which
# the user must check by hand. Checked against pandapower 3.5.6 and the
# engine on 2026-12-18; the checks that could be automated are backlog
# items C36 to C38. The Simulation page fields carry the same text
# (gelectrical/core/fields.py).
NOTES = {
    'three_phase': fields.NOTE_UNBALANCED,
    'Power flow with diversity': fields.NOTE_DIVERSITY,
    'Time series': fields.NOTE_TIME_SERIES,
}

# Files of the analysis export folder: those of the legacy dialog in its order
# (F06), with the earth network graph (ADR 0067) after the power
# network and without the element graph (ADR 0068)
EXPORT_FILES = ('network.html', 'earth_network.html', 'network.json', 'report.html', 'report.css', 'report.pdf',
                'drawing.pdf')


def report_options(analysis_settings, three_phase, folder):
    """The analysis dialog options the report reads (legacy settings dict)"""
    return {'diagnostics': analysis_settings.diagnostics, '3ph': three_phase,
            'powerflow': analysis_settings.powerflow, 'pf_method': analysis_settings.pf_method,
            'sc_sym': analysis_settings.sc_sym, 'sc_gf': analysis_settings.sc_gf,
            'export': True, 'folder': folder}


def export_folder_files(project, folder, analysis_settings, three_phase, report=None):
    """Write the analysis export folder like ``MainWindow.on_run_analysis``
    (power and earth network graphs, pandapower JSON, report, drawing)"""
    steps = (('network.html', 'Exported power network graph.',
              lambda: reports.export_power_network(project, os.path.join(folder, 'network.html'))),
             ('earth_network.html', 'Exported earth network graph.',
              lambda: reports.export_earth_network(project, os.path.join(folder, 'earth_network.html'))),
             ('network.json', 'Exported pandapower network to JSON.',
              lambda: reports.export_json(project, os.path.join(folder, 'network.json'))),
             ('report', 'Exported HTML, PDF reports.',
              lambda: reports.export_pdf_report(project, folder,
                                                report_options(analysis_settings, three_phase, folder))),
             ('drawing.pdf', 'Exported drawing.',
              lambda: reports.export_drawing(project, os.path.join(folder, 'drawing.pdf'))))
    for index, (_name, message, func) in enumerate(steps):
        func()
        if report:
            report(index + 1, len(steps), message)
    return [name for name in EXPORT_FILES if os.path.exists(os.path.join(folder, name))]


def _export_folder(path):
    if path is None:
        return None
    require_str(path, 'export_folder', allow_empty=False, max_length=4096)
    if '\x00' in path:
        raise ServiceError(FILE_ERROR, 'Invalid path', field='export_folder')
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        raise ServiceError(FILE_ERROR, 'Folder does not exist', field='export_folder')
    return path


@query('analysis.settings')
def settings_query(ctx):
    """Values of the analysis settings dialog (E01): the project's Simulation
    settings, the power flow methods, the dialog notes and the default
    export folder (the project file's folder)"""
    base, three_phase, export = _settings(ctx.project, None)
    path = ctx.session.path
    return {'values': {'diagnostics': base.diagnostics, 'powerflow': base.powerflow, 'pf_method': base.pf_method,
                       'three_phase': three_phase, 'sc_sym': base.sc_sym, 'sc_gf': base.sc_gf, 'export': export},
            'pf_methods': list(POWERFLOW_METHODS), 'notes': NOTES,
            'folder': os.path.dirname(path) if path else None}


@session_method('analysis.start')
def start(ctx, settings=None, rules_check=False, export_folder=None):
    """Start an analysis job; returns the job id at once.

    ``settings`` (optional: diagnostics, powerflow, pf_method, three_phase,
    sc_sym, sc_gf, export) are saved into the project's Simulation settings
    first, as the legacy analysis dialog does (one undo entry when they
    change). With ``export`` set and an ``export_folder``, a completed run
    writes the analysis export folder (F06)."""
    session = ctx.session
    analysis_settings, three_phase, export = _settings(ctx.project, settings)
    require_bool(rules_check, 'rules_check')
    folder = _export_folder(export_folder) if export else None
    if settings is not None:
        session.execute(lambda: _save_settings(ctx.project, analysis_settings, three_phase, export),
                        label=SAVE_SETTINGS_LABEL, source=ctx.source)
    snapshot = session.snapshot
    factory = session.project_factory()
    key_to_uid = _key_to_uid(snapshot)

    def work(job):
        started = time.monotonic()
        state = AnalysisState(job.id, job.revision, analysis_settings, three_phase)
        job.report(0, 'Preparing project copy...', 'prepare')
        project = document.new_project_from(snapshot, factory)
        project.fields['Simulation']['power_flow_3ph']['value'] = three_phase
        state.project = project
        state.snapshot = snapshot
        state.key_to_uid = key_to_uid
        state.result = AnalysisResult(settings=analysis_settings)

        def progress(fraction, message):
            job.report(fraction, message, _stage(fraction))

        try:
            run_analysis(project, analysis_settings, progress=progress, result=state.result)
        except AnalysisError as exc:
            state.error = 'Diagnostics run returned critical errors'
            log.info('analysis.start - %s', exc)
        _collect(state, project, key_to_uid)
        if rules_check and state.result.rules_check_ready:
            job.report(0.7, 'Running Rules Check...', 'rules_check')
            state.rules = state.messages(run_rules_check(project), key_to_uid)
        if folder and state.error is None and state.result.completed:
            job.report(0.75, 'Exporting results...', 'export')
            files = export_folder_files(
                project, folder, analysis_settings, three_phase,
                report=lambda done, total, message: job.report(0.75 + 0.25 * done / total, message, 'export'))
            state.export = {'folder': folder, 'files': files}
        state.duration_s = round(time.monotonic() - started, 3)
        return state

    def finish(session, job, state):
        session.analysis = state
        session.emit({'event': 'changed', 'session': session.id, 'revision': session.revision,
                      'changes': [{'kind': 'analysis'}], 'source': ctx.source, 'dirty': session.dirty})
        return state.summary(session.revision)

    job = ctx.runtime.start_job(session, 'analysis', work, finish)
    return job.summary()


def _state(ctx, require_fresh=False, require_completed=False):
    state = ctx.session.analysis
    if state is None:
        raise not_found('No analysis results; run the analysis first')
    if require_fresh and state.revision != ctx.session.revision:
        raise validation('Analysis results are out of date; run the analysis again')
    if require_completed and not (state.result and state.result.completed):
        raise validation('The last analysis did not complete')
    return state


@query('analysis.status')
def status(ctx):
    """Summary of the stored results (``null`` if none) and running jobs"""
    session = ctx.session
    jobs = [job.summary() for job in ctx.runtime.jobs.values()
            if job.session_id == session.id and job.status in ('queued', 'running') and job.kind != 'report_preview']
    return {'results': session.analysis.summary(session.revision) if session.analysis else None, 'jobs': jobs}


@query('analysis.results')
def results(ctx, uids=None, nodes=True):
    """Result fields per element uid, node overlay, diagnostics and rules messages"""
    state = _state(ctx)
    require_bool(nodes, 'nodes')
    if uids is None:
        elements = state.elements
    else:
        elements = {uid: state.elements[uid] for uid in require_uid_list(uids, allow_empty=True)
                    if uid in state.elements}
    return json_safe({'summary': state.summary(ctx.session.revision), 'elements': elements,
                      'nodes': state.nodes if nodes else None,
                      'diagnostics': state.diagnostics, 'rules': state.rules})


@query('analysis.overlay')
def overlay(ctx):
    """Results that can be shown over the drawing (ADR 0067), each with the
    limit it is judged by.

    Returns ``summary``, ``font_size`` (size of the element text, drawing
    units) and ``quantities``: ``id``, ``group``, ``caption``, ``description``,
    ``over`` (*node* or *element*), ``limit_caption``, ``bands`` (texts of the
    ranges, lowest first; for values without a limit), ``states`` (``{state:
    {label, sign}}``, the sign as a path in a 10 x 10 box), ``missing`` (why
    there are no values, else null) and ``values``. A value has ``key`` (element
    uid or node key), ``ref``, ``text``, ``note``, ``state`` (*ok*, *near*,
    *over*, *unknown*, or null without a limit), ``band``, ``uids`` (the
    elements to colour: the element, or the wires and busbars of the node),
    ``at`` (sheet uid and position of a node on each of its sheets), ``boxes``
    and ``badges`` (``[sheet uid, x, y, width, height]``, where to draw them).
    The values are sorted, those that need attention first. Stale results have
    no values, since nodes and elements may have changed."""
    state = _state(ctx, require_completed=True)
    summary = state.summary(ctx.session.revision)
    project = state.project
    network = None if summary['stale'] else project.networkmodel
    sheets = [sheet.uid for sheet in ctx.session.snapshot.sheets]
    uid_of = _key_to_uid(ctx.session.snapshot)
    node_key = {node['gnode']: node['key'] for node in state.nodes}

    def reference(ekey):
        element = network.base_elements[ekey]
        return str(element.fields.get('ref', {}).get('value') or element.name)

    def on_sheet(place):
        return [sheets[place[0]], *place[1:]]

    def value(item, key, entry):
        boxes, badges = overlay_places.places(item, key, network)
        record = dict(entry, boxes=list(map(on_sheet, boxes)), badges=list(map(on_sheet, badges)))
        if item.over == resultoverlay.ELEMENT:
            return dict(record, key=uid_of[key], ref=reference(key), uids=[uid_of[key]], at=[])
        # Wires and busbars belong to one node: they are coloured with its value
        members = overlay_places.node_members(network, key)
        busbars = [reference(member) for member in members if network.base_elements[member].code == 'element_busbar']
        return dict(record, key=node_key[key], ref='Node %s' % key + (' (%s)' % ', '.join(busbars) if busbars else ''),
                    uids=[uid_of[member] for member in members],
                    at=[on_sheet(place) for place in overlay_places.node_places(network, key)])

    rank = {name: index for index, name in enumerate(resultoverlay.STATE_ORDER)}
    quantities = []
    for item in resultoverlay.overlays(network, project.powermodel.node_results,
                                       project.get_project_fields(page='Rules Check'),
                                       None if state.rules is None else project.analysis.rule_results):
        known = node_key if item.over == resultoverlay.NODE else uid_of
        values = sorted((value(item, key, entry) for key, entry in item.entries.items() if key in known),
                        key=lambda v: (rank.get(v['state'], len(rank)), -(v['value'] or 0), v['ref']))
        quantities.append({'id': item.id, 'group': item.group, 'caption': item.caption, 'description': item.description,
                           'over': item.over, 'limit_caption': item.limit_caption, 'bands': list(item.bands),
                           'states': {name: {'label': item.words[name], 'sign': overlay_places.STATE_SIGNS[name]}
                                      for name in resultoverlay.STATE_ORDER},
                           'values': values, 'missing': item.missing})
    return json_safe({'summary': summary, 'font_size': overlay_places.badge_font_size(), 'quantities': quantities})


@session_method('analysis.clear')
def clear(ctx):
    """Clear stored results (not a document change; nothing to undo)"""
    session = ctx.session
    session.analysis = None
    session.emit({'event': 'changed', 'session': session.id, 'revision': session.revision,
                  'changes': [{'kind': 'analysis'}], 'source': ctx.source, 'dirty': session.dirty})
    return {'cleared': True}


@session_method('analysis.rules_check')
def rules_check(ctx):
    """Run the electrical rules check on the stored results (job)"""
    state = _state(ctx, require_completed=True)
    if not state.result.rules_check_ready:
        raise validation('Rules check needs power flow and both short circuit calculations')
    key_to_uid = {}
    for uid, (k1, k2, _model) in ctx.session.snapshot.element_index().items():
        key_to_uid[(k1, k2)] = uid
    if state.revision != ctx.session.revision:
        raise validation('Analysis results are out of date; run the analysis again')

    def work(job):
        job.report(0, 'Running Rules Check...', 'rules_check')
        return state.messages(run_rules_check(state.project), key_to_uid)

    def finish(session, job, messages):
        state.rules = messages
        session.emit({'event': 'changed', 'session': session.id, 'revision': session.revision,
                      'changes': [{'kind': 'analysis'}], 'source': ctx.source, 'dirty': session.dirty})
        return {'messages': len(messages)}

    return ctx.runtime.start_job(ctx.session, 'rules_check', work, finish).summary()


@session_method('analysis.job')
def job(ctx, job):
    """State of a job (with its result once finished)"""
    entry = ctx.runtime.get_job(job)
    if entry.session_id != ctx.session.id:
        raise not_found('Unknown job', field='job')
    data = entry.summary()
    if entry.status == 'finished':
        data['result'] = json_safe(entry.result)
    return data


@session_method('analysis.cancel')
def cancel(ctx, job):
    """Cancel a job (between stages)"""
    entry = ctx.runtime.get_job(job)
    if entry.session_id != ctx.session.id:
        raise not_found('Unknown job', field='job')
    if entry.status in ('queued', 'running'):
        entry.cancel_event.set()
    return entry.summary()
