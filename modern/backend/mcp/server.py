# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey
#
# Listener policies (off by default, local only, bearer token, Host/Origin
# checks, access modes, listener generation, status counters) adapted from
# GEstimator modern/backend/mcp_server.py at c56c3a6e. Protocol handling uses
# the official MCP Python SDK instead of a hand-written transport (ADR 0007).

"""MCP listener inside the backend process (docs/architecture/mcp.md section 2).

The SDK's Streamable HTTP app (stateless, JSON responses) is served by
``uvicorn`` on ``127.0.0.1`` from its own thread and event loop. The loop
never touches project objects: sync tools run on the runtime owner thread
(:meth:`McpServer.owner_call`), async tools submit owner-thread steps and
wait for jobs between them.

Requests carry ``Authorization: Bearer <token>``; the SDK's DNS rebinding
protection checks Host and Origin. Each start increments the listener
generation; queued tool calls of a stopped listener fail when they reach the
owner thread, so they can never write after a restart.
"""

import asyncio
import hmac
import json
import logging
import threading
import time

from gelectrical import __version__

from ..protocol import ServiceError, CONFLICT, BACKEND_ERROR, json_safe
from . import tools
from .config import McpConfig
from .skills import SkillLibraries, ResourceNotFound, user_directory

log = logging.getLogger(__name__)

HOST = '127.0.0.1'
PATH = '/mcp'
START_TIMEOUT = 10

INSTRUCTIONS = """GElectrical electrical network workspace (the project open in the desktop).
1. Call get_state first: it lists the guide, sheets, revision and skills. Read the skill
gelectrical-modelling (resource gelectrical://skills/generic/gelectrical-modelling) before editing.
2. Inspect with describe_elements, get_drawing (geometry=true for positions), get_elements, get_topology.
3. Edit with edit_drawing (one undo step per call; ref/"$ref" for new elements) or batch; pass
if_revision. Elements connect where ports coincide or through wires.
4. run_analysis, then get_results/get_messages; read rules-check-interpretation for rules messages.
5. The user sees every change and can undo it. State engineering assumptions. Save only when asked.
"""


def success_result(types, envelope):
    """Same result for structured and text-only clients"""
    text = json.dumps(envelope, ensure_ascii=False, separators=(',', ':'))
    return types.CallToolResult(content=[types.TextContent(type='text', text=text)],
                                structured_content=envelope, is_error=False)


def error_result(types, detail):
    return types.CallToolResult(content=[types.TextContent(type='text', text=tools.error_text(detail))],
                                structured_content={'error': detail}, is_error=True)


class McpServer:
    """One per runtime; all public methods except the coroutines run on the owner thread"""

    def __init__(self, runtime):
        self.runtime = runtime
        settings = runtime.settings
        self.config = McpConfig(settings.data_dir, persist=settings.persist)
        self.skills = SkillLibraries(user=user_directory(settings.data_dir), requested=self.config.skill_library)
        self.lock = threading.Lock()
        self.generation = 0
        self.uvicorn = None
        self.thread = None
        self.loop = None
        self.error = None
        self.requests = 0
        self.last_tool = ''
        self.last_activity = None
        self._epoch = 0
        self._epoch_key = None

    # -- status and configuration (owner thread) --------------------------------

    @property
    def running(self):
        return self.uvicorn is not None

    def url(self):
        return 'http://%s:%d%s' % (HOST, self.config.port, PATH)

    def status(self, include_token=True):
        with self.lock:
            data = {'running': self.running, 'enabled': self.config.enabled, 'port': self.config.port,
                    'url': self.url(), 'access': self.config.access, 'requests': self.requests,
                    'last_tool': self.last_tool, 'last_activity': self.last_activity, 'error': self.error,
                    'skill_library': self.config.skill_library, 'skills': self.skills.status(),
                    'tools': [d['name'] for d in tools.definitions(self.config.access)]}
        if include_token:
            data['token'] = self.config.token
        return data

    def emit_status(self):
        self.runtime.emit(dict(self.status(include_token=False), event='mcp_status'))

    def configure(self, values):
        if not isinstance(values, dict):
            raise ServiceError('INVALID_REQUEST', 'Expected an object', field='values')
        values = dict(values)
        if values.pop('regenerate_token', False) is True:
            from .config import new_token
            values['token'] = new_token()
        listener = {k for k in ('port', 'access', 'token') if k in values and values[k] != getattr(self.config, k)}
        if listener and self.running:
            raise ServiceError(CONFLICT, 'Stop the MCP server before changing its port, access or token',
                               field=sorted(listener)[0])
        self.config.update(values)
        self.skills.select(self.config.skill_library)
        if not self.config.enabled and self.running:
            self.stop()
        self.emit_status()
        return self.status()

    def refresh_skills(self):
        self.skills.refresh()
        self.emit_status()
        return self.status()

    def project_epoch(self, session):
        """Increments when MCP's target document changes (active session or a new/opened project)"""
        key = (session.id, session.document_epoch) if session is not None else None
        if key != self._epoch_key:
            self._epoch_key = key
            self._epoch += 1
        return self._epoch

    # -- listener (owner thread) --------------------------------------------------

    def start(self):
        if self.running:
            return self.status()
        if not self.config.enabled:
            raise ServiceError(CONFLICT, 'The MCP server is turned off; enable it in the MCP settings first',
                               field='enabled')
        try:
            import uvicorn
            app = self._build_app()
        except ImportError as exc:
            raise ServiceError(BACKEND_ERROR, 'MCP support is not installed: %s' % exc) from None
        generation = self.generation + 1
        config = uvicorn.Config(app, host=HOST, port=self.config.port, log_level='warning', access_log=False,
                                lifespan='on', timeout_graceful_shutdown=2)
        server = uvicorn.Server(config)
        failure = []

        def serve():
            try:
                server.run()
            except BaseException as exc:   # bind errors end in SystemExit
                failure.append(exc)

        thread = threading.Thread(target=serve, name='gelectrical-mcp', daemon=True)
        thread.start()
        deadline = time.monotonic() + START_TIMEOUT
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.02)
        if not server.started:
            server.should_exit = True
            thread.join(2)
            self.error = 'Port %d is not available' % self.config.port
            self.emit_status()
            raise ServiceError(CONFLICT, 'The MCP server could not start: port %d is not available'
                               % self.config.port, field='port')
        self.generation = generation
        self.uvicorn, self.thread, self.error = server, thread, None
        log.info('McpServer - start - listening on %s (%s)', self.url(), self.config.access)
        self.emit_status()
        return self.status()

    def stop(self):
        if self.uvicorn is not None:
            self.generation += 1
            server, thread = self.uvicorn, self.thread
            self.uvicorn = self.thread = None
            server.should_exit = True
            thread.join(5)
            log.info('McpServer - stop - stopped')
            self.emit_status()
        return self.status()

    # -- SDK app --------------------------------------------------------------------

    def _build_app(self):
        import mcp_types as types
        from mcp.server.lowlevel import Server

        access = self.config.access
        token = ('Bearer ' + self.config.token).encode('ascii')
        generation = self.generation + 1
        definitions = [types.Tool.model_validate(d) for d in tools.definitions(access)]

        async def list_tools(ctx, params):
            return types.ListToolsResult(tools=definitions)

        async def call_tool(ctx, params):
            name, args = params.name, params.arguments or {}
            try:
                envelope = await self.call(name, args, generation, access)
                return success_result(types, json_safe(envelope))
            except Exception as exc:
                if not isinstance(exc, (tools.ToolError, ServiceError, TimeoutError, asyncio.TimeoutError)):
                    log.exception('McpServer - call_tool - %s failed', name)
                return error_result(types, tools.error_detail(exc))

        async def list_resources(ctx, params):
            return types.ListResourcesResult(
                resources=[types.Resource.model_validate(r) for r in self.skills.active.list_resources()])

        async def read_resource(ctx, params):
            uri = str(params.uri)
            try:
                text = self.skills.active.read(uri)
            except ResourceNotFound as exc:
                from mcp.shared.exceptions import MCPError
                raise MCPError(code=-32002, message=str(exc), data={'uri': uri[:300]}) from None
            self._count('resource', uri.rsplit('/', 1)[-1])
            return types.ReadResourceResult(
                contents=[types.TextResourceContents(uri=uri, mime_type='text/markdown', text=text)])

        server = Server('GElectrical', version=__version__, title='GElectrical',
                        instructions=INSTRUCTIONS + 'Access mode: %s.' % access,
                        on_list_tools=list_tools, on_call_tool=call_tool,
                        on_list_resources=list_resources, on_read_resource=read_resource)
        app = server.streamable_http_app(streamable_http_path=PATH, stateless_http=True, json_response=True,
                                         host=HOST)

        async def guarded(scope, receive, send):
            if scope['type'] == 'http':
                header = dict(scope.get('headers') or []).get(b'authorization', b'')
                if not hmac.compare_digest(header, token):
                    log.debug('McpServer - access denied (token)')
                    await send({'type': 'http.response.start', 'status': 401,
                                'headers': [(b'www-authenticate', b'Bearer'), (b'content-length', b'0')]})
                    await send({'type': 'http.response.body', 'body': b''})
                    return
            await app(scope, receive, send)
        return guarded

    # -- tool execution (listener loop) ---------------------------------------------------

    def _count(self, kind, name):
        with self.lock:
            self.requests += 1
            self.last_tool = ('' if kind == 'tool' else kind + ': ') + str(name)[:100]
            self.last_activity = time.strftime('%Y-%m-%dT%H:%M:%S')

    async def owner_call(self, func, timeout=tools.READ_TIMEOUT, generation=None):
        """Run ``func(owner)`` on the owner thread; checks the listener generation there"""
        generation = self.generation if generation is None else generation

        def run():
            if generation != self.generation or not self.running:
                raise tools.ToolError('listener_stopped', 'The MCP server was stopped or restarted')
            return func(tools.Owner(self.runtime, self))
        future = self.runtime.run_on_owner(run)
        return await asyncio.wait_for(asyncio.wrap_future(future), timeout)

    async def wait_job(self, job_id, wait):
        deadline = time.monotonic() + wait
        while True:
            job = await self.owner_call(lambda owner: owner.call('analysis.job', {'job': job_id}))
            if job['status'] not in ('queued', 'running') or time.monotonic() >= deadline:
                return job
            await asyncio.sleep(0.1)

    async def call(self, name, args, generation, access):
        operation = tools.OPERATIONS.get(name)
        if operation is None or (operation['write'] and access != 'read-write'):
            hint = 'Write tools need read-write access (MCP settings).' if operation else None
            raise tools.ToolError('unknown_tool', 'Unknown tool %s' % str(name)[:100], hint=hint)
        if not isinstance(args, dict):
            raise tools.ToolError('invalid_arguments', 'Expected an arguments object')
        self._count('tool', name)
        log.debug('McpServer - tool %s', name)
        if operation['kind'] == 'sync':
            def run(owner):
                try:
                    data = operation['func'](owner, args)
                    return {'data': data, 'revision': owner.revision(), 'warnings': owner.warnings}
                finally:
                    self.emit_status()
            return await self.owner_call(run, operation['timeout'], generation)
        data = await asyncio.wait_for(operation['func'](self, args), operation['timeout'])

        def finish(owner):
            self.emit_status()
            return {'data': data, 'revision': owner.revision(), 'warnings': owner.warnings}
        return await self.owner_call(finish, tools.READ_TIMEOUT, generation)
