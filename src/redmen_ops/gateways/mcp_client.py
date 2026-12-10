"""The read-only caller of Redadair's MCP server for Simpro UAT.

Everything is checked before a request is made:
- the address must be https on the one allowed host;
- the tool must be one of four reads, and each read takes only its own argument names;
- the company is fixed when the reader is built; a caller can pass neither it nor a `confirm` flag.

A failure raises `McpError` with a fixed sentence chosen by the kind of failure. It never carries the server's
text (which may hold client details) nor the key, and nothing here logs either.
"""

from __future__ import annotations

import json
from itertools import count
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import SecretStr

ALLOWED_HOST = "mcp.redadair.com.au"

# tool -> the argument names a caller may pass (company_id is added here, never by the caller)
_ARGUMENTS: dict[str, frozenset[str]] = {
    "simprouat_list_schedules": frozenset({"date_from", "date_to", "page", "page_size"}),
    "simprouat_get_job": frozenset({"job_id"}),
    "simprouat_get_site": frozenset({"site_id"}),
    "simprouat_get_job_timeline": frozenset({"job_id", "page", "page_size"}),
}
ALLOWED_TOOLS: frozenset[str] = frozenset(_ARGUMENTS)

TIMEOUT_SECONDS = 30.0


class ToolRefused(Exception):
    """A call that is not an allowed read. Nothing was sent."""


class McpError(Exception):
    """The server failed, refused, or answered something that could not be read."""


def check_address(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise ToolRefused("only https is allowed")
    if parts.hostname != ALLOWED_HOST or parts.port is not None or parts.username or parts.password:
        raise ToolRefused("that host is not allowed")


def check_call(tool: str, arguments: dict[str, object]) -> None:
    allowed = _ARGUMENTS.get(tool)
    if allowed is None:
        raise ToolRefused("that tool is not on the list of reads")
    if not set(arguments) <= allowed:
        raise ToolRefused("an argument is not on the list for that read")
    for value in arguments.values():
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise ToolRefused("an argument is not a plain number or text")


def _event_stream_payload(text: str) -> Any:
    """The last JSON-RPC message of a text/event-stream answer."""
    found: Any = None
    for line in text.splitlines():
        if line.startswith("data:"):
            found = json.loads(line[5:].strip())
    if found is None:
        raise ValueError("no data line")
    return found


class McpReader:
    def __init__(
        self,
        url: str,
        key: SecretStr,
        company_id: int,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        check_address(url)
        self._url = url
        self._key = key
        self._company_id = company_id
        self._transport = transport
        self._ids = count(1)

    async def call(self, tool: str, **arguments: object) -> dict[str, Any]:
        check_call(tool, arguments)
        message = {
            "jsonrpc": "2.0",
            "id": next(self._ids),
            "method": "tools/call",
            "params": {"name": tool, "arguments": {**arguments, "company_id": self._company_id}},
        }
        headers = {
            "Authorization": f"Bearer {self._key.get_secret_value()}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=TIMEOUT_SECONDS, follow_redirects=False
            ) as client:
                response = await client.post(self._url, headers=headers, content=json.dumps(message))
        except httpx.TimeoutException:
            raise McpError("Simpro UAT did not answer in time") from None
        except httpx.HTTPError:
            raise McpError("Simpro UAT could not be reached") from None
        return _result_of(response)


def _result_of(response: httpx.Response) -> dict[str, Any]:
    if response.status_code in (401, 403):
        raise McpError("Simpro UAT refused the key")
    if response.status_code != 200:
        raise McpError("Simpro UAT answered with an error")
    try:
        if response.headers.get("content-type", "").startswith("text/event-stream"):
            payload = _event_stream_payload(response.text)
        else:
            payload = response.json()
    except ValueError:
        raise McpError("Simpro UAT sent an answer that could not be read") from None
    if not isinstance(payload, dict) or "error" in payload or not isinstance(payload.get("result"), dict):
        raise McpError("Simpro UAT refused the request")
    result = payload["result"]
    if result.get("isError"):
        raise McpError("Simpro UAT refused the request")
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    for part in result.get("content") or []:
        if isinstance(part, dict) and part.get("type") == "text":
            try:
                found = json.loads(part.get("text", ""))
            except ValueError:
                break
            if isinstance(found, dict):
                return found
    raise McpError("Simpro UAT sent an answer that could not be read")
