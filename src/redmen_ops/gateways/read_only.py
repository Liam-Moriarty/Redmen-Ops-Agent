"""The guard that keeps Redmen Ops read-only: one place that refuses every write to Simpro or Redadair Forms.

Three layers, all checked before a request reaches the network:
- the method must be GET (HEAD included in the refusals);
- the path must match one pattern of READ_ROUTES completely, with no way to hide anything in it;
- `columns` is required and may only name the fields of that record that the code reads;
- query parameter names and method-override headers are allow-listed too.

Phase 1 has no real reader, so no code path uses this transport yet; it is built and tested for Phase 2.
"""

from __future__ import annotations

import re

import httpx


class WriteRefused(Exception):
    """A request that is not an allowed read. Nothing was sent."""


_PREFIX = r"/api/v1\.0/companies/\d+/"
_WORK_ORDER = r"jobs/\d+/sections/\d+/costCenters/\d+/workOrders/\d+"

# (route name, pattern). One pattern per kind of read. There is no customer route: nothing reads a customer.
_ROUTES: tuple[tuple[str, str], ...] = (
    ("schedules", _PREFIX + r"schedules/"),
    ("schedules", _PREFIX + r"schedules/\d+"),
    ("jobs", _PREFIX + r"jobs/"),
    ("jobs", _PREFIX + r"jobs/\d+"),
    ("sites", _PREFIX + r"sites/\d+"),
    ("mobile_status", _PREFIX + r"logs/mobileStatus/"),
    ("work_orders", _PREFIX + _WORK_ORDER),
    ("attachments", _PREFIX + _WORK_ORDER + r"/attachments/files/([A-Za-z0-9]+)?"),
    ("signatures", _PREFIX + _WORK_ORDER + r"/mobileSignatures/"),
    ("activity_schedules", _PREFIX + r"activitySchedules/"),
    ("job_work_orders", _PREFIX + r"jobWorkOrders/"),
    ("employees", _PREFIX + r"employees/"),
)

READ_ROUTES: tuple[re.Pattern[str], ...] = tuple(re.compile(pattern, re.ASCII) for _, pattern in _ROUTES)
_ROUTE_NAMES: tuple[str, ...] = tuple(name for name, _ in _ROUTES)

_WORK_ORDER_COLUMNS = frozenset(
    {"ID", "Staff", "WorkOrderDate", "DescriptionNotes", "DescriptionNotesCustomerVisible", "DateModified"}
)

# Written by hand: per route, only the fields the code reads (the aliases of what `domain/simpro_models.py`
# models). Never the site's PrivateNotes, a job's Notes, prices, banking or custom fields.
ALLOWED_COLUMNS: dict[str, frozenset[str]] = {
    "schedules": frozenset({"ID", "Type", "Reference", "Staff", "Date", "Blocks", "DateModified"}),
    # a job's Description is the attendance template staff fill in; its internal Notes are never read
    "jobs": frozenset(
        {
            "ID",
            "Name",
            "Customer",  # only its number is kept: who asks for reports is listed by client number
            "CustomerContact",
            "Site",
            "SiteContact",
            "Tags",
            "DateIssued",
            "DueDate",
            "Description",
            "Stage",
        }
    ),
    "sites": frozenset({"ID", "Name", "PublicNotes"}),
    "mobile_status": frozenset({"ID", "Staff", "WorkOrder", "Status", "DateLogged", "DateSynced"}),
    "work_orders": _WORK_ORDER_COLUMNS,
    "attachments": frozenset({"ID", "Filename", "DateAdded"}),
    "signatures": frozenset({"Technician", "Client"}),
    "activity_schedules": frozenset({"ID", "Staff", "Date", "Activity"}),
    "job_work_orders": _WORK_ORDER_COLUMNS,
    "employees": frozenset({"ID", "Name", "Position", "Archived"}),  # no contact details
}

# Anything outside printable ASCII, and the characters that can change what a path means.
_FORBIDDEN_CHARS = re.compile(r"[^\x21-\x7e]|[?#%\\]")

_PLAIN_QUERY_NAMES = frozenset({"columns", "page", "pageSize", "orderby"})
_OVERRIDE_HEADERS = ("x-http-method-override", "x-http-method", "x-method-override")


def _route_of(path: str) -> str:
    for name, pattern in zip(_ROUTE_NAMES, READ_ROUTES, strict=True):
        if pattern.fullmatch(path):
            return name
    raise WriteRefused("that route is not on the list of reads")


def _check_plain_path(path: str) -> None:
    if _FORBIDDEN_CHARS.search(path) or "//" in path or not path.startswith("/"):
        raise WriteRefused("the path is not a plain path")
    if any(part in {".", ".."} for part in path.split("/")):
        raise WriteRefused("the path climbs or loops")


def check_query_names(path: str, names: list[str]) -> None:
    """Refuse a query parameter that is not paging, sorting, `columns` or a filter on an allowed field."""
    allowed = _PLAIN_QUERY_NAMES | ALLOWED_COLUMNS[_route_of(path)]
    if not set(names) <= allowed:
        raise WriteRefused("a query parameter is not on the list")


def check_request(method: str, path: str, columns: str | None) -> None:
    """Pass silently for an allowed read, raise WriteRefused for anything else.

    `path` is a path only (no query, no host). `columns` is the raw `columns=` value, (required)."""
    if not isinstance(method, str) or method.upper() != "GET":
        raise WriteRefused("only GET is allowed")
    _check_plain_path(path)
    route = _route_of(path)
    if not columns:
        raise WriteRefused("columns are required")
    names = [name.strip() for name in columns.split(",")]
    if not all(names) or not set(names) <= ALLOWED_COLUMNS[route]:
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
        if any(name in request.headers for name in _OVERRIDE_HEADERS):
            raise WriteRefused("a method override is not allowed")
        values = url.params.get_list("columns")
        if len(values) > 1:
            raise WriteRefused("columns given more than once")
        check_request(request.method, url.path, values[0] if values else None)
        check_query_names(url.path, [name for name, _ in url.params.multi_items()])
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()
