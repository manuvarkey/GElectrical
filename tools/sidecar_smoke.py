#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Packaged backend smoke test and measurements (milestone M5).

Drives a backend process through the JSON Lines protocol exactly as the
Tauri shell does: open a project, run the full analysis (diagnostics, power
flow, short circuit, rules check), export the report and the drawing PDF,
shut down. It measures the times of packaging section 6 and checks that the
backend does not outlive a killed parent.

Standard library only, so it runs with any Python 3 against the frozen
sidecar (no pixi environment needed on a clean machine)::

    python tools/sidecar_smoke.py --backend modern/src-tauri/resources/backend/gelectrical-backend
    pixi run python tools/sidecar_smoke.py            # development backend
    python tools/sidecar_smoke.py --backend ... --runs 3 --json timings.json

``--runs`` starts the backend several times: run 1 is the cold start (empty
Numba cache when ``--fresh-cache`` is given), later runs are warm starts.
``ready`` is the first response (``session.list``); ``scene`` is the
``drawing.scene`` of the first sheet after the open, then ``settings.get``
(its font list queries fontconfig). The backend imports
pandapower in the background after its first response (warm-up, disabled by
``GELECTRICAL_WARM_UP=0``); ``--idle SECONDS`` waits after the open before
the first analysis, as a user would, so that the warm-up can finish.
Exit code 0 when every step passed.
"""

import argparse
import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PROJECT = os.path.join(ROOT, 'sample_files', 'sample.gepro')


class BackendError(RuntimeError):
    pass


class Backend:
    """JSON Lines client of one backend process"""

    def __init__(self, command, env=None, cwd=None):
        self.command = command
        self.started = time.perf_counter()
        kwargs = {}
        if os.name == 'nt':
            kwargs['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        self.process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, encoding='utf-8', bufsize=1, **kwargs)
        self.messages = queue.Queue()
        self.stderr = []
        self.events = []
        self.finished_jobs = {}
        self.next_id = 0
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()

    def _read(self):
        for line in self.process.stdout:
            line = line.strip()
            if line:
                try:
                    self.messages.put(json.loads(line))
                except ValueError:
                    self.messages.put({'invalid_line': line[:500]})
        self.messages.put(None)

    def _read_err(self):
        for line in self.process.stderr:
            self.stderr.append(line.rstrip('\n'))

    def _next(self, deadline):
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            raise BackendError('timed out')
        try:
            message = self.messages.get(timeout=remaining)
        except queue.Empty:
            raise BackendError('timed out')
        if message is None:
            raise BackendError('backend exited (code %s)' % self.process.poll())
        if 'invalid_line' in message:
            raise BackendError('invalid protocol line: %s' % message['invalid_line'])
        if 'event' in message:
            self.events.append(message)
            if message['event'] == 'job_finished':
                self.finished_jobs[message['job']] = message
        return message

    def request(self, method, params=None, timeout=120):
        self.next_id += 1
        identity = 'smoke-%d' % self.next_id
        message = {'id': identity, 'method': method}
        if params is not None:
            message['params'] = params
        self.process.stdin.write(json.dumps(message) + '\n')
        self.process.stdin.flush()
        deadline = time.perf_counter() + timeout
        while True:
            reply = self._next(deadline)
            if reply.get('id') == identity:
                if 'error' in reply:
                    raise BackendError('%s: %s' % (method, reply['error']))
                return reply['result']

    def wait_job(self, job_id, timeout=600):
        deadline = time.perf_counter() + timeout
        while job_id not in self.finished_jobs:
            self._next(deadline)
        event = self.finished_jobs[job_id]
        if event.get('status') != 'finished':
            raise BackendError('job %s %s: %s' % (job_id, event.get('status'), event.get('error')))
        return event

    def run_job(self, method, params=None, timeout=600):
        result = self.request(method, params)
        return self.wait_job(result['job'], timeout)

    def shutdown(self, timeout=30):
        try:
            self.request('shutdown', timeout=timeout)
        finally:
            try:
                self.process.stdin.close()
            except OSError:
                pass
        try:
            return self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.process.kill()
            raise BackendError('backend did not exit after shutdown')

    def kill(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait(timeout=10)


def backend_command(args):
    if args.backend:
        return [os.path.abspath(args.backend), '--no-log-file']
    return [sys.executable, '-m', 'modern.backend', '--no-log-file']


def backend_env(args, cache_dir):
    env = dict(os.environ)
    if args.backend:  # a frozen sidecar must not see the development environment
        env.pop('PYTHONPATH', None)
        env.pop('PYTHONHOME', None)
    env['GELECTRICAL_USER_DATA_DIR'] = os.path.join(cache_dir, 'user-data')
    env['NUMBA_CACHE_DIR'] = os.path.join(cache_dir, 'numba')
    if args.weasyprint:
        env['GELECTRICAL_WEASYPRINT'] = os.path.abspath(args.weasyprint)
    return env


def timed(timings, name, function, *args, **kwargs):
    start = time.perf_counter()
    value = function(*args, **kwargs)
    timings[name] = round(time.perf_counter() - start, 3)
    return value


def warm_up_seconds(lines):
    """Warm-up time from the backend log (``None`` when it did not finish)"""
    for line in lines:
        if 'warm_up - analysis modules loaded in' in line:
            try:
                return float(line.rsplit(' in ', 1)[1].split()[0])
            except (IndexError, ValueError):
                return None
    return None


def check_file(path, magic=None):
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise BackendError('missing or empty output: %s' % path)
    if magic:
        with open(path, 'rb') as fp:
            if not fp.read(len(magic)) == magic:
                raise BackendError('unexpected content: %s' % path)
    return os.path.getsize(path)


def run_once(args, run, cache_dir, out_dir):
    """One backend process: start, open, analyse twice, export, shut down"""
    timings = {'run': run}
    os.makedirs(out_dir, exist_ok=True)
    backend = Backend(backend_command(args), env=backend_env(args, cache_dir), cwd=None if args.backend else ROOT)
    try:
        backend.request('session.list', timeout=120)
        timings['ready_s'] = round(time.perf_counter() - backend.started, 3)
        backend.request('runtime.info')
        backend.request('project.state')
        timings['first_requests_s'] = round(time.perf_counter() - backend.started, 3)
        state = timed(timings, 'open_s', backend.request, 'project.open', {'path': os.path.abspath(args.project)})
        sheets = state.get('sheets') or [] if isinstance(state, dict) else []
        if sheets:
            timed(timings, 'scene_s', backend.request, 'drawing.scene', {'sheet': sheets[0]['uid']})
        timings['interactive_s'] = round(time.perf_counter() - backend.started, 3)
        timed(timings, 'settings_s', backend.request, 'settings.get')
        if args.idle:
            time.sleep(args.idle)
        timed(timings, 'analysis_first_s', backend.run_job, 'analysis.start', {'rules_check': True})
        timed(timings, 'analysis_second_s', backend.run_job, 'analysis.start', {'rules_check': True})
        results = backend.request('analysis.results')
        timings['result_elements'] = len(results.get('elements') or {}) if isinstance(results, dict) else None
        report_dir = os.path.join(out_dir, 'report')
        os.makedirs(report_dir, exist_ok=True)
        timed(timings, 'export_report_s', backend.run_job, 'export.report', {'folder': report_dir})
        timings['report_pdf_bytes'] = check_file(os.path.join(report_dir, 'report.pdf'), b'%PDF')
        drawing = os.path.join(out_dir, 'drawing.pdf')
        timed(timings, 'export_drawing_s', backend.run_job, 'export.drawing_pdf',
              {'path': drawing, 'with_results': True})
        timings['drawing_pdf_bytes'] = check_file(drawing, b'%PDF')
        # The graph pages need their script and styles from the packaged data
        for kind in ('network_html', 'earth_html'):
            graph = os.path.join(out_dir, kind + '.html')
            timed(timings, 'export_%s_s' % kind, backend.run_job, 'export.' + kind, {'path': graph})
            timings[kind + '_bytes'] = check_file(graph, b'<!DOCTYPE html>')
        timed(timings, 'shutdown_s', backend.shutdown)
        timings['total_s'] = round(time.perf_counter() - backend.started, 3)
        timings['warm_up_s'] = warm_up_seconds(backend.stderr)
        timings['stages'] = sorted({event.get('stage') for event in backend.events
                                    if event.get('event') == 'progress' and event.get('stage')})
    except BackendError:
        sys.stderr.write('\n'.join(backend.stderr[-40:]) + '\n')
        backend.kill()
        raise
    return timings


# -- orphan check ---------------------------------------------------------

PARENT_SCRIPT = r'''
import subprocess, sys, time, json
command = json.loads(sys.argv[1])
child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
child.stdin.write(b'{"id": "1", "method": "session.list"}\n')
child.stdin.flush()
child.stdout.readline()
print(child.pid, flush=True)
time.sleep(600)
'''


def process_alive(pid):
    if os.name == 'nt':
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:  # a zombie is gone for our purposes
        with open('/proc/%d/stat' % pid, encoding='utf-8') as fp:
            return fp.read().split(')')[-1].split()[0] != 'Z'
    except OSError:
        return True


def orphan_check(args, cache_dir, timeout=20):
    """Kill the parent of a running backend; the backend must exit (end of
    input) within ``timeout`` seconds"""
    env = backend_env(args, cache_dir)
    parent = subprocess.Popen([sys.executable, '-c', PARENT_SCRIPT, json.dumps(backend_command(args))],
                              env=env, cwd=None if args.backend else ROOT, stdout=subprocess.PIPE, text=True)
    line = parent.stdout.readline().strip()
    if not line.isdigit():
        parent.kill()
        raise BackendError('orphan check: backend did not start')
    child_pid = int(line)
    if os.name == 'nt':
        parent.kill()
    else:
        os.kill(parent.pid, signal.SIGKILL)
    parent.wait(timeout=10)
    start = time.perf_counter()
    while time.perf_counter() - start < timeout:
        if not process_alive(child_pid):
            return {'orphan_exit_s': round(time.perf_counter() - start, 3)}
        time.sleep(0.1)
    try:
        os.kill(child_pid, signal.SIGTERM)
    except OSError:
        pass
    raise BackendError('orphan check: backend %d still running %d s after its parent was killed'
                       % (child_pid, timeout))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--backend', help='frozen sidecar executable (default: python -m modern.backend)')
    parser.add_argument('--project', default=DEFAULT_PROJECT, help='project to open (default: sample.gepro)')
    parser.add_argument('--runs', type=int, default=2, help='backend starts (first cold, then warm)')
    parser.add_argument('--weasyprint', help='WeasyPrint executable for the report (Windows, ADR 0016)')
    parser.add_argument('--out', help='output folder (default: temporary, removed)')
    parser.add_argument('--fresh-cache', action='store_true',
                        help='start with an empty Numba cache and user data folder')
    parser.add_argument('--idle', type=float, default=0,
                        help='seconds to wait after the open before the first analysis')
    parser.add_argument('--no-orphan-check', action='store_true')
    parser.add_argument('--json', help='write the measurements to this file')
    args = parser.parse_args(argv)

    out_dir = args.out or tempfile.mkdtemp(prefix='gelectrical-sidecar-')
    cache_dir = os.path.join(out_dir, 'cache')
    if args.fresh_cache:
        shutil.rmtree(cache_dir, ignore_errors=True)
    os.makedirs(cache_dir, exist_ok=True)
    measurements = {'command': backend_command(args), 'project': os.path.abspath(args.project),
                    'platform': sys.platform, 'runs': []}
    failed = False
    try:
        for run in range(1, args.runs + 1):
            try:
                timings = run_once(args, run, cache_dir, os.path.join(out_dir, 'run-%d' % run))
            except BackendError as exc:
                print('Run %d FAILED: %s' % (run, exc))
                measurements['runs'].append({'run': run, 'error': str(exc)})
                failed = True
                break
            measurements['runs'].append(timings)
            print('Run %d: ready %.2f s, open %.2f s, scene %.2f s, analysis %.2f s then %.2f s, report %.2f s, '
                  'drawing %.2f s, total %.2f s, warm-up %s s'
                  % (run, timings['ready_s'], timings['open_s'], timings.get('scene_s', 0), timings['analysis_first_s'],
                     timings['analysis_second_s'], timings['export_report_s'], timings['export_drawing_s'],
                     timings['total_s'], timings['warm_up_s']))
        if not args.no_orphan_check and not failed:
            try:
                measurements['orphan'] = orphan_check(args, cache_dir)
                print('Orphan check: backend exited %.2f s after its parent was killed'
                      % measurements['orphan']['orphan_exit_s'])
            except BackendError as exc:
                print('Orphan check FAILED: %s' % exc)
                measurements['orphan'] = {'error': str(exc)}
                failed = True
    finally:
        if args.json:
            with open(args.json, 'w', encoding='utf-8') as fp:
                json.dump(measurements, fp, indent=2)
        if not args.out:
            shutil.rmtree(out_dir, ignore_errors=True)
    print('FAILED' if failed else 'OK')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
