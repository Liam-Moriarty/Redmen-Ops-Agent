"""Made-up records in the shapes of the Simpro UAT MCP server, and a fake server for tests.

Nothing here comes from Simpro UAT: the names, sites and notes are invented. Import with
`from helpers_uat import FakeMcp`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx

URL = "https://mcp.redadair.com.au/simprouat/mcp"
KEY = "k" * 40

Answer = Callable[[str, dict[str, Any]], dict[str, Any]]


class FakeMcp(httpx.AsyncBaseTransport):
    """Answers `tools/call` with `answer(tool, arguments)` (company_id removed from the arguments).

    Every request is kept in `.requests`. `failing(kind)` builds one that fails every call;
    `fail_next(tool)` makes only the next call of that tool fail."""

    def __init__(self, answer: Answer, as_event_stream: bool = False) -> None:
        self._answer = answer
        self._as_event_stream = as_event_stream
        self._failure: str | None = None
        self._body_text = ""
        self._fail_next: set[str] = set()
        self.requests: list[httpx.Request] = []
        self.calls: list[tuple[str, dict[str, Any]]] = []

    @classmethod
    def failing(cls, kind: str, body_text: str = "") -> FakeMcp:
        fake = cls(lambda *_: {})
        fake._failure = kind
        fake._body_text = body_text
        return fake

    def fail_next(self, tool: str) -> None:
        self._fail_next.add(tool)

    def count(self, tool: str) -> int:
        return sum(1 for name, _ in self.calls if name == tool)

    def tools_called(self) -> set[str]:
        return {name for name, _ in self.calls}

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        message = json.loads(request.content)
        tool = message["params"]["name"]
        arguments = {k: v for k, v in message["params"]["arguments"].items() if k != "company_id"}
        self.calls.append((tool, arguments))
        if tool in self._fail_next:
            self._fail_next.discard(tool)
            return httpx.Response(500, text="Internal error")
        if self._failure is not None:
            return self._failed(message["id"])
        result = {"structuredContent": self._answer(tool, arguments), "content": [], "isError": False}
        body = {"jsonrpc": "2.0", "id": message["id"], "result": result}
        if self._as_event_stream:
            text = f"event: message\ndata: {json.dumps(body)}\n\n"
            return httpx.Response(200, text=text, headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json=body)

    def _failed(self, message_id: int) -> httpx.Response:
        text = self._body_text
        if self._failure == "http_500":
            return httpx.Response(500, text=text)
        if self._failure == "http_401":
            return httpx.Response(401, text=text)
        if self._failure == "rpc_error":
            return httpx.Response(
                200, json={"jsonrpc": "2.0", "id": message_id, "error": {"code": -1, "message": text}}
            )
        if self._failure == "tool_error_not_permitted":
            result = {"isError": True, "content": [{"type": "text", "text": "Not permitted " + text}]}
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": message_id, "result": result})
        if self._failure == "not_json":
            return httpx.Response(200, text="<html>" + text, headers={"content-type": "application/json"})
        if self._failure == "timeout":
            raise httpx.ReadTimeout(text)
        if self._failure == "redirect":
            return httpx.Response(302, headers={"location": "https://example.com/" + text})
        raise AssertionError(f"unknown failure {self._failure}")
