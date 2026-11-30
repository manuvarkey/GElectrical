# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""MCP listener configuration (``mcp.json`` in the user data directory).

Off by default and read only by default (R13). The connection token is
created once and kept, so that assistant configurations keep working across
restarts; the file is written with owner-only permissions where the platform
supports it. MCP tools can never change this configuration.
"""

import json
import logging
import os
import re
import secrets

from ..protocol import ServiceError, FILE_ERROR, invalid, validation

log = logging.getLogger(__name__)

DEFAULT_PORT = 8766     # GEstimator uses 8765
ACCESS_MODES = ('read', 'read-write')
TOKEN_RE = re.compile(r'^[A-Za-z0-9_-]{32,128}$')
LIBRARY_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')


def new_token():
    return secrets.token_urlsafe(32)


class McpConfig:
    def __init__(self, data_dir, persist=True):
        self.filename = os.path.join(data_dir, 'mcp.json')
        self.persist = persist
        self.enabled = False
        self.port = DEFAULT_PORT
        self.access = 'read'
        self.token = new_token()
        self.skill_library = 'generic'
        if persist:
            self._load()

    def values(self):
        return {'enabled': self.enabled, 'port': self.port, 'access': self.access, 'token': self.token,
                'skill_library': self.skill_library}

    def _load(self):
        try:
            with open(self.filename, 'r', encoding='utf-8') as fp:
                stored = json.load(fp)
        except FileNotFoundError:
            self.save()
            return
        except (OSError, ValueError):
            log.warning('McpConfig - _load - %s unreadable, using defaults', self.filename)
            return
        if not isinstance(stored, dict):
            return
        try:
            self.update(stored, save=False)
        except ServiceError as exc:
            log.warning('McpConfig - _load - ignoring invalid stored value: %s', exc.message)
        if stored.get('token') != self.token:
            self.save()

    def update(self, values, save=True):
        """Validate everything first, then apply"""
        if not isinstance(values, dict):
            raise invalid('Expected an object', field='values')
        enabled = values.get('enabled', self.enabled)
        port = values.get('port', self.port)
        access = values.get('access', self.access)
        token = values.get('token', self.token)
        library = values.get('skill_library', self.skill_library)
        if not isinstance(enabled, bool):
            raise invalid('Expected true or false', field='enabled')
        if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
            raise validation('Port must be an integer from 1024 to 65535', field='port')
        if access not in ACCESS_MODES:
            raise validation('Expected one of: ' + ', '.join(ACCESS_MODES), field='access')
        if not isinstance(token, str) or not TOKEN_RE.match(token):
            raise validation('Use a connection token of 32 to 128 letters, digits, hyphens or underscores',
                             field='token')
        if not isinstance(library, str) or len(library) > 64 or not LIBRARY_RE.match(library):
            raise validation('Expected a skill library identifier', field='skill_library')
        self.enabled, self.port, self.access, self.token, self.skill_library = enabled, port, access, token, library
        if save:
            self.save()

    def save(self):
        if not self.persist:
            return
        try:
            os.makedirs(os.path.dirname(self.filename), exist_ok=True)
            temp = self.filename + '.tmp'
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as fp:
                json.dump(self.values(), fp, indent=2)
            os.replace(temp, self.filename)
        except OSError as exc:
            raise ServiceError(FILE_ERROR, 'MCP settings could not be saved: %s' % exc) from None
