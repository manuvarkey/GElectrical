# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""MCP server control for the desktop (M13): status, settings, start, stop.

These methods are desktop-only: the MCP tool set has no way to call them, so
an assistant can never change its own listener configuration. The listener
object is created on first use; the SDK is imported only on start.
"""

from ..registry import runtime_method


def server(ctx):
    runtime = ctx.runtime
    if runtime.mcp is None:
        from ..mcp.server import McpServer
        runtime.mcp = McpServer(runtime)
    return runtime.mcp


@runtime_method('mcp.status')
def status(ctx):
    """MCP server state and settings: running, enabled, port, URL, access mode, connection token,
    request count, last tool, skill libraries and the tools of the access mode"""
    return server(ctx).status()


@runtime_method('mcp.configure')
def configure(ctx, values):
    """Change MCP settings (``enabled``, ``port``, ``access`` read/read-write, ``token``,
    ``regenerate_token``, ``skill_library``); port, access and token only while stopped"""
    return server(ctx).configure(values)


@runtime_method('mcp.start')
def start(ctx):
    """Start the local MCP listener (needs ``enabled``)"""
    return server(ctx).start()


@runtime_method('mcp.stop')
def stop(ctx):
    """Stop the MCP listener; queued assistant requests are refused"""
    return server(ctx).stop()


@runtime_method('mcp.refresh_skills')
def refresh_skills(ctx):
    """Reload the bundled and user skill libraries"""
    return server(ctx).refresh_skills()


@runtime_method('mcp.open_skills_folder')
def open_skills_folder(ctx):
    """Create the user skill library folder and return its path (the shell opens it)"""
    return {'path': server(ctx).skills.open_directory()}
