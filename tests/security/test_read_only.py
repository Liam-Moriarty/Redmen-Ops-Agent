import ast
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest

import redmen_ops
from redmen_ops.domain import simpro_models
from redmen_ops.gateways.ports import SimproReader
from redmen_ops.gateways.read_only import (
    ALLOWED_COLUMNS,
    READ_ROUTES,
    ReadOnlyTransport,
    WriteRefused,
    _check_plain_path,
    _route_of,
    check_request,
)

BASE = "/api/v1.0/companies/1/"
WO = BASE + "jobs/20417/sections/18834/costCenters/31562/workOrders/66120"


@pytest.mark.parametrize(
    "method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "HEAD", "post", "Patch"]
)
def test_every_method_but_get_is_refused(method: str) -> None:
    with pytest.raises(WriteRefused):
        check_request(method, BASE + "schedules/", None)


def test_get_in_any_case_passes() -> None:
    check_request("get", BASE + "schedules/", "ID")


def test_a_route_off_the_list_is_refused() -> None:
    with pytest.raises(WriteRefused):
        check_request("GET", BASE + "customers/companies/", None)  # the whole customer list


@pytest.mark.parametrize(
    "path",
    [
        BASE + "jobs/20417",
        BASE + "schedules/",
        BASE + "schedules/48213",
        BASE + "sites/3391",
        BASE + "logs/mobileStatus/",
        WO,
        WO + "/attachments/files/",
        WO + "/attachments/files/a3f9c1",
        WO + "/mobileSignatures/",
        BASE + "activitySchedules/",
        BASE + "jobWorkOrders/",
        BASE + "employees/",
    ],
)
def test_a_listed_route_passes(path: str) -> None:
    check_request("GET", path, sorted(ALLOWED_COLUMNS[_route_of(path)])[0])


def test_a_listed_route_with_listed_columns_passes() -> None:
    check_request("GET", BASE + "jobs/20417", "ID,Name,Site")


@pytest.mark.parametrize("columns", [None, ""])
def test_columns_are_required(columns: str | None) -> None:
    with pytest.raises(WriteRefused):
        check_request("GET", BASE + "jobs/20417", columns)


def test_a_column_off_the_list_is_refused() -> None:
    with pytest.raises(WriteRefused):
        check_request("GET", BASE + "jobs/20417", "ID,Total,Banking")


def test_an_empty_column_name_is_refused() -> None:
    with pytest.raises(WriteRefused):
        check_request("GET", BASE + "jobs/20417", "ID,,Name")


@pytest.mark.parametrize(
    "path",
    [
        BASE + "jobs/20417/../customers/companies/",
        BASE + "jobs/../jobs/20417",
        BASE + "jobs/./20417",
        "/api/v1.0//companies/1/jobs/20417",
        BASE + "jobs/%2e%2e/20417",
        BASE + "jobs/20417?columns=ID",
        BASE + "jobs/20417#top",
        BASE + "jobs/20417\\x",
        BASE + "jobs/20417 ",
        BASE + "jobs/20417\n",
        "https://evil.example" + BASE + "jobs/20417",
        "//evil.example" + BASE + "jobs/20417",
        "http://evil.example/api/v1.0/companies/1/jobs/20417",
        "api/v1.0/companies/1/jobs/20417",
        BASE + "jobs/abc",
        BASE + "jobs/20417/",
        "/api/v1.0/companies/x/jobs/20417",
        BASE + "schedules/48213/blocks",
    ],
)
def test_path_tricks_are_refused(path: str) -> None:
    with pytest.raises(WriteRefused):
        check_request("GET", path, None)


@pytest.mark.parametrize(
    "path",
    [
        BASE + "jobs/20417/../x",
        BASE + "jobs/./20417",
        BASE + "jobs/%2e%2e/20417",
        BASE + "jobs/20417\\x",
        BASE + "jobs/20417?a=b",
        BASE + "jobs/20417#a",
        BASE + "jobs/20417\t",
        BASE + "jobs/\u0662\u0660\u0664\u0661\u0667",
        BASE + "jobs//20417",
        "api/v1.0/companies/1/jobs/20417",
    ],
)
def test_the_character_and_segment_checks_catch_tricks_on_their_own(path: str) -> None:
    with pytest.raises(WriteRefused):
        _check_plain_path(path)


def test_unicode_digits_do_not_match_a_route() -> None:
    with pytest.raises(WriteRefused):
        check_request("GET", BASE + "jobs/\u0662\u0660\u0664\u0661\u0667", "ID")
    with pytest.raises(WriteRefused):
        check_request("GET", "/api/v1.0/companies/\u0661/jobs/20417", "ID")


ROUTE_MODELS: dict[str, type[simpro_models._Record]] = {
    "schedules": simpro_models.Schedule,
    "jobs": simpro_models.Job,
    "sites": simpro_models.Site,
    "mobile_status": simpro_models.MobileStatusLog,
    "work_orders": simpro_models.WorkOrder,
    "attachments": simpro_models.Attachment,
    "signatures": simpro_models.MobileSignatures,
    "activity_schedules": simpro_models.ActivitySchedule,
    "job_work_orders": simpro_models.WorkOrder,
    "employees": simpro_models.Employee,
}


def _aliases(model: type[simpro_models._Record]) -> set[str]:
    return {f.alias or name for name, f in model.model_fields.items()}


def test_every_allowed_column_is_a_field_of_its_record() -> None:
    assert set(ALLOWED_COLUMNS) == set(ROUTE_MODELS)
    for route, columns in ALLOWED_COLUMNS.items():
        assert isinstance(columns, frozenset) and columns, route
        assert columns <= _aliases(ROUTE_MODELS[route]), (route, columns - _aliases(ROUTE_MODELS[route]))


def test_the_records_hold_only_the_fields_that_may_be_fetched() -> None:
    # nothing is modelled that the code does not read, so the model and the allow-list are the same list
    for route, model in ROUTE_MODELS.items():
        assert _aliases(model) == ALLOWED_COLUMNS[route], route


def test_the_private_notes_of_a_site_are_refused() -> None:
    with pytest.raises(WriteRefused):
        check_request("GET", BASE + "sites/3391", "ID,PrivateNotes")
    assert "PrivateNotes" not in ALLOWED_COLUMNS["sites"]


@pytest.mark.parametrize("column", ["Total", "Banking", "Notes", "CustomFields", "Customer", "Status"])
def test_fields_of_a_job_the_code_does_not_read_are_refused(column: str) -> None:
    with pytest.raises(WriteRefused):
        check_request("GET", BASE + "jobs/20417", f"ID,{column}")


def test_a_job_may_be_read_with_its_description_and_stage_but_never_its_notes() -> None:
    check_request("GET", BASE + "jobs/20417", "ID,Description,Stage")
    check_request("GET", BASE + "jobs/", "ID,Description,Stage")
    with pytest.raises(WriteRefused):
        check_request("GET", BASE + "jobs/20417", "ID,Description,Notes")


def test_the_employees_may_be_listed_with_four_columns_only() -> None:
    check_request("GET", BASE + "employees/", "ID,Name,Position,Archived")
    for column in ("PrimaryContact", "Zones", "Banking"):
        with pytest.raises(WriteRefused):
            check_request("GET", BASE + "employees/", f"ID,Name,Position,Archived,{column}")
    with pytest.raises(WriteRefused):
        check_request("GET", BASE + "employees/27", "ID")  # one employee is not a route: the list is enough


@pytest.mark.parametrize("path", [BASE + "customers/companies/518", BASE + "customers/companies/"])
def test_the_customer_route_is_refused(path: str) -> None:
    with pytest.raises(WriteRefused):
        check_request("GET", path, "ID")


def test_every_route_has_one_pattern() -> None:
    assert len(READ_ROUTES) == 12
    assert len({p.pattern for p in READ_ROUTES}) == 12


def test_the_list_of_jobs_may_be_read_with_its_listed_columns_only() -> None:
    check_request("GET", BASE + "jobs/", "ID,Name,Site,DateIssued,DueDate")
    for column in ("Notes", "Total", "Customer", "Status"):
        with pytest.raises(WriteRefused):
            check_request("GET", BASE + "jobs/", f"ID,{column}")
    with pytest.raises(WriteRefused):
        check_request("POST", BASE + "jobs/", "ID")


class Recorder(httpx.AsyncBaseTransport):
    def __init__(self) -> None:
        self.calls = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        return httpx.Response(200, json={"ID": 1}, request=request)


def client(inner: Recorder) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=ReadOnlyTransport(inner, "simpro.example"), base_url="https://simpro.example"
    )


async def test_transport_never_calls_the_inner_transport_on_a_refusal() -> None:
    inner = Recorder()
    async with client(inner) as http:
        with pytest.raises(WriteRefused):
            await http.post(BASE + "jobs/20417", json={"Name": "x"})
        with pytest.raises(WriteRefused):
            await http.delete(BASE + "jobs/20417")
        with pytest.raises(WriteRefused):
            await http.get(BASE + "customers/companies/")
        with pytest.raises(WriteRefused):
            await http.get(BASE + "jobs/20417", params={"columns": "ID,Banking"})
    assert inner.calls == 0


async def test_transport_passes_a_good_read() -> None:
    inner = Recorder()
    async with client(inner) as http:
        response = await http.get(BASE + "jobs/20417", params={"columns": "ID,Name", "pageSize": "10"})
    assert response.status_code == 200 and inner.calls == 1


async def test_transport_refuses_another_host() -> None:
    inner = Recorder()
    async with httpx.AsyncClient(transport=ReadOnlyTransport(inner, "simpro.example")) as http:
        with pytest.raises(WriteRefused):
            await http.get("https://evil.example" + BASE + "jobs/20417")
    assert inner.calls == 0


async def test_transport_refuses_encoding_that_hides_the_path() -> None:
    inner = Recorder()
    async with client(inner) as http:
        with pytest.raises(WriteRefused):
            await http.get(BASE + "jobs/%32%30417")
        with pytest.raises(WriteRefused):
            await http.get(BASE + "jobs/20417/%2e%2e/20418")
    assert inner.calls == 0


async def test_transport_refuses_a_body_even_on_get() -> None:
    inner = Recorder()

    async def body() -> AsyncIterator[bytes]:
        yield b"x"

    async with client(inner) as http:
        with pytest.raises(WriteRefused):
            await http.request("GET", BASE + "jobs/20417", content=b"x")
        with pytest.raises(WriteRefused):
            await http.request("GET", BASE + "jobs/20417", content=body())
    assert inner.calls == 0


@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-http-method", "X-Method-Override"])
async def test_transport_refuses_method_override_headers(header: str) -> None:
    inner = Recorder()
    async with client(inner) as http:
        with pytest.raises(WriteRefused):
            await http.get(BASE + "jobs/20417", params={"columns": "ID"}, headers={header: "DELETE"})
    assert inner.calls == 0


@pytest.mark.parametrize(
    "params",
    [
        {"columns": "ID", "_method": "DELETE"},
        {"columns": "ID", "display": "all"},
        {"columns": "ID", "Banking": "x"},  # a filter on a field the job does not offer
        {"pageSize": "5"},  # no columns
    ],
)
async def test_transport_refuses_bad_query_parameters(params: dict[str, str]) -> None:
    inner = Recorder()
    async with client(inner) as http:
        with pytest.raises(WriteRefused):
            await http.get(BASE + "jobs/20417", params=params)
    assert inner.calls == 0


async def test_transport_passes_a_filter_on_an_allowed_field() -> None:
    inner = Recorder()
    async with client(inner) as http:
        params = {"columns": "ID,Date", "Date": "2026-12-28", "orderby": "-Date"}
        await http.get(BASE + "schedules/", params=params)
    assert inner.calls == 1


async def test_transport_refuses_two_column_parameters() -> None:
    inner = Recorder()
    async with client(inner) as http:
        with pytest.raises(WriteRefused):
            await http.get(BASE + "jobs/20417?columns=ID&columns=Name")
    assert inner.calls == 0


def test_the_port_has_only_read_methods() -> None:
    names = [n for n in vars(SimproReader) if not n.startswith("_")]
    assert names and all(n.startswith(("list_", "get_")) for n in names)


WRITING_CALLS = {"post", "put", "patch", "delete", "request", "stream", "send"}


# The MCP protocol carries every call, reads included, in a POST. The Simpro UAT client may post, and only
# there: what it posts is limited to four read tools (tests/security/test_mcp_client.py).
POSTING_ALLOWED = {"gateways/read_only.py", "gateways/mcp_client.py"}


def test_the_mcp_client_posts_once_and_only_a_tools_call() -> None:
    path = Path(redmen_ops.__file__).parent / "gateways" / "mcp_client.py"
    text = path.read_text(encoding="utf-8")
    calls = [
        node.func.attr
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in WRITING_CALLS
    ]
    assert calls == ["post"]
    only_call = '"method": "tools/call"'
    assert text.count(only_call) == 1 and '"method":' not in text.replace(only_call, "")


def test_no_module_in_src_uses_a_writing_http_call() -> None:
    src = Path(redmen_ops.__file__).parent
    offenders = []
    for path in sorted(src.rglob("*.py")):
        if path.relative_to(src).as_posix() in POSTING_ALLOWED:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in WRITING_CALLS
            ):
                offenders.append(f"{path.name}:{node.lineno} .{node.func.attr}()")
    assert offenders == []


def test_whiteboard_reader_has_no_write_method() -> None:
    from redmen_ops.gateways.fixture_whiteboard import FixtureWhiteboard, NoWhiteboard
    from redmen_ops.gateways.ports import QualificationsReader

    for cls in (QualificationsReader, FixtureWhiteboard, NoWhiteboard):
        public = [n for n in vars(cls) if not n.startswith("_")]
        assert public == ["list_qualifications"], cls
