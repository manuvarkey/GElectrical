# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""MCP adapter (milestone M13, docs/architecture/mcp.md, ADR 0025).

The MCP server lets AI assistants read, edit and analyse the project shown in
the desktop through the same service methods as the desktop. It owns tool
schemas, permissions, resources (skills) and the HTTP listener, never project
state: every tool runs on the runtime owner thread.

The official SDK (``mcp``), ``uvicorn`` and ``starlette`` are imported only
when the listener starts, so the backend starts without them.
"""
