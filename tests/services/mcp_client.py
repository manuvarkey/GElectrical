"""Synchronous wrapper around the official MCP SDK client (tests only).

A background event loop keeps one Streamable HTTP client connection open;
``call`` and ``read`` run SDK requests on it.
"""

import asyncio
import json
import socket
import threading


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class McpTestClient:
    def __init__(self, url, token, mode='auto', headers=None):
        self.url, self.token, self.mode = url, token, mode
        self.headers = {'Authorization': 'Bearer ' + token} if token else {}
        self.headers.update(headers or {})
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self.requests = None
        ready = asyncio.run_coroutine_threadsafe(self._ready(), self.loop).result(10)
        self.task = asyncio.run_coroutine_threadsafe(self._serve(ready), self.loop)
        ready_result = asyncio.run_coroutine_threadsafe(self._wait(ready), self.loop).result(60)
        if isinstance(ready_result, BaseException):
            raise ready_result

    async def _ready(self):
        self.requests = asyncio.Queue()
        return asyncio.get_running_loop().create_future()

    @staticmethod
    async def _wait(ready):
        return await ready

    async def _serve(self, ready):
        """One task opens, uses and closes the client (anyio cancel scopes)"""
        import httpx2
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client
        try:
            async with httpx2.AsyncClient(headers=self.headers, timeout=300) as http:
                async with Client(streamable_http_client(self.url, http_client=http), mode=self.mode,
                                  cache=None) as client:
                    ready.set_result(True)
                    while True:
                        item = await self.requests.get()
                        if item is None:
                            break
                        func, future = item
                        try:
                            future.set_result(await func(client))
                        except BaseException as exc:
                            future.set_exception(exc)
        except BaseException as exc:
            if not ready.done():
                ready.set_result(exc)
            else:
                raise

    def _run(self, func, timeout=300):
        async def submit():
            future = asyncio.get_running_loop().create_future()
            await self.requests.put((func, future))
            return await future
        return asyncio.run_coroutine_threadsafe(submit(), self.loop).result(timeout)

    def close(self):
        try:
            asyncio.run_coroutine_threadsafe(self.requests.put(None), self.loop).result(5)
            self.task.result(30)
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.thread.join(5)
            self.loop.close()

    def list_tools(self):
        return self._run(lambda c: c.list_tools()).tools

    def raw(self, name, arguments=None):
        return self._run(lambda c: c.call_tool(name, arguments or {}))

    def call(self, name, arguments=None):
        """Structured content of a successful call (AssertionError otherwise)"""
        result = self.raw(name, arguments)
        assert not result.is_error, result.content[0].text
        assert json.loads(result.content[0].text) == result.structured_content
        return result.structured_content

    def error(self, name, arguments=None):
        result = self.raw(name, arguments)
        assert result.is_error, result.structured_content
        return result.structured_content['error']

    def list_resources(self):
        return self._run(lambda c: c.list_resources()).resources

    def read(self, uri):
        return self._run(lambda c: c.read_resource(uri)).contents[0].text
