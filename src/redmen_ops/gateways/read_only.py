"""The guard that keeps Redmen Ops read-only: one place that refuses every write to Simpro or Redadair Forms.

Three layers, all checked before a request reaches the network:
- the method must be GET (HEAD included in the refusals);
- the path must match one pattern of READ_ROUTES completely, with no way to hide anything in it;
- `columns` may only name fields of the record that route returns.
"""

from __future__ import annotations

import re

import httpx

from redmen_ops.domain import simpro_models as m


class WriteRefused(Exception):
    """A request that is not an allowed read. Nothing was sent."""


_PREFIX = r"/api/v1\.0/companies/\d+/"
_WORK_ORDER = r"jobs/\d+/sections/\d+/costCenters/\d+/workOrders/\d+"

# (route name, pattern, model whose fields `columns` may name). One pattern per reader method.
_ROUTES: tuple[tuple[str, str, type[m._Record]], ...] = (
    ("schedules", _PREFIX + r"schedules/", m.Schedule),
    ("schedules", _PREFIX + r"schedules/\d+", m.Schedule),
    ("jobs", _PREFIX + r"jobs/\d+", m.Job),
    ("sites", _PREFIX + r"sites/\d+", m.Site),
    ("customers", _PREFIX + r"customers/companies/\d+", m.Customer),
    ("mobile_status", _PREFIX + r"logs/mobileStatus/", m.MobileStatusLog),
    ("work_orders", _PREFIX + _WORK_ORDER, m.WorkOrder),
    ("attachments", _PREFIX + _WORK_ORDER + r"/attachments/files/([A-Za-z0-9]+)?", m.Attachment),
    ("signatures", _PREFIX + _WORK_ORDER + r"/mobileSignatures/", m.MobileSignatures),
    ("activity_schedules", _PREFIX + r"activitySchedules/", m.ActivitySchedule),
    ("job_work_orders", _PREFIX + r"jobWorkOrders/", m.WorkOrder),
)

READ_ROUTES: tuple[re.Pattern[str], ...] = tuple(re.compile(pattern) for _, pattern, _ in _ROUTES)
_ROUTE_NAMES: tuple[str, ...] = tuple(name for name, _, _ in _ROUTES)

ALLOWED_COLUMNS: dict[str, frozenset[str]] = {}
for _name, _, _model in _ROUTES:
    _aliases = frozenset(f.alias or n for n, f in _model.model_fields.items())
    ALLOWED_COLUMNS[_name] = ALLOWED_COLUMNS.get(_name, frozenset()) | _aliases

# Anything outside printable ASCII, and the characters that can change what a path means.
_FORBIDDEN_CHARS = re.compile(r"[^\x21-\x7e]|[?#%\\]")


def _route_of(path: str) -> str:
    for name, pattern in zip(_ROUTE_NAMES, READ_ROUTES, strict=True):
        if pattern.fullmatch(path):
            return name
    raise WriteRefused("that route is not on the list of reads")


def check_request(method: str, path: str, columns: str | None) -> None:
    """Pass silently for an allowed read, raise WriteRefused for anything else.

    `path` is a path only (no query, no host). `columns` is the raw `columns=` value, or None (the default
    columns)."""
    if not isinstance(method, str) or method.upper() != "GET":
        raise WriteRefused("only GET is allowed")
    if _FORBIDDEN_CHARS.search(path) or "//" in path or not path.startswith("/"):
        raise WriteRefused("the path is not a plain path")
    if any(part in {".", ".."} for part in path.split("/")):
        raise WriteRefused("the path climbs or loops")
    route = _route_of(path)
    if columns is not None:
        allowed = ALLOWED_COLUMNS[route]
        names = [name.strip() for name in columns.split(",")]
        if not all(names) or not set(names) <= allowed:
            raise WriteRefused("a requested column is not on the list")


class ReadOnlyTransport(httpx.AsyncBaseTransport):
    """Wraps another transport and lets only allowed reads through to it."""

    def __init__(self, inner: httpx.AsyncBaseTransport, allowed_host: str) -> None:
        self._inner = inner
        self._allowed_host = allowed_host

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        if url.scheme not in {"http", "https"} or url.host != self._allowed_host:
            raise WriteRefused("that host is not allowed")
        if url.raw_path.split(b"?", 1)[0] != url.path.encode("ascii", "replace"):
            raise WriteRefused("the path hides an encoding")
        try:
            has_body = bool(request.content)
        except httpx.RequestNotRead:
            has_body = True  # a streamed body cannot be inspected: refuse
        if has_body or "transfer-encoding" in request.headers:
            raise WriteRefused("a read carries no body")
        values = url.params.get_list("columns")
        if len(values) > 1:
            raise WriteRefused("columns given more than once")
        check_request(request.method, url.path, values[0] if values else None)
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()
