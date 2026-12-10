"""The Simpro UAT client reads only: four tools, one host, fixed company, and failures that leak nothing."""

import json
import logging

import pytest
from helpers_uat import KEY, URL, FakeMcp
from pydantic import SecretStr

from redmen_ops.gateways.mcp_client import ALLOWED_TOOLS, McpError, McpReader, ToolRefused

SCHEDULES = {"schedules": [], "page": {"has_more": False}}


def reader(fake: FakeMcp, company: int = 1) -> McpReader:
    return McpReader(URL, SecretStr(KEY), company, transport=fake)


def test_the_four_reads_are_the_only_tools():
    assert {
        "simprouat_list_schedules",
        "simprouat_get_job",
        "simprouat_get_site",
        "simprouat_get_job_timeline",
    } == ALLOWED_TOOLS


async def test_a_read_returns_the_structured_content():
    fake = FakeMcp(lambda tool, args: SCHEDULES)
    got = await reader(fake).call("simprouat_list_schedules", date_from="2024-11-20", date_to="2024-11-20")
    assert got == SCHEDULES
    sent = fake.requests[0]
    assert sent.method == "POST" and sent.headers["authorization"] == "Bearer " + KEY
    body = json.loads(sent.content)
    assert body["method"] == "tools/call" and body["params"]["name"] == "simprouat_list_schedules"
    assert body["params"]["arguments"] == {
        "date_from": "2024-11-20",
        "date_to": "2024-11-20",
        "company_id": 1,
    }


async def test_the_company_is_the_one_set_when_built():
    fake = FakeMcp(lambda *_: {"id": 1})
    await reader(fake, company=8).call("simprouat_get_job", job_id=1)
    assert json.loads(fake.requests[0].content)["params"]["arguments"]["company_id"] == 8


@pytest.mark.parametrize(
    "tool",
    [
        "simprouat_get_job_costing",
        "simprouat_search_jobs",
        "simprouat_search_technicians",
        "simprouat_list_job_notes",
        "simpro_get_job",
        "xero_list_invoices",
        "gmail_send",
        "",
    ],
)
async def test_a_tool_off_the_list_is_refused_before_any_request(tool):
    fake = FakeMcp(lambda *_: {})
    with pytest.raises(ToolRefused):
        await reader(fake).call(tool)
    assert fake.requests == []


@pytest.mark.parametrize(
    "bad",
    [
        {"confirm": True},
        {"company_id": 8},
        {"site_id": 3},
        {"job_id": True},
        {"job_id": [1]},
        {"job_id": None},
    ],
)
async def test_arguments_off_the_list_are_refused(bad):
    fake = FakeMcp(lambda *_: {})
    with pytest.raises(ToolRefused):
        await reader(fake).call("simprouat_get_job", **({"job_id": 1} | bad))
    assert fake.requests == []


@pytest.mark.parametrize(
    "url",
    [
        "http://mcp.redadair.com.au/simprouat/mcp",
        "https://mcp.redadair.com.au.evil.example/x",
        "https://example.com/simprouat/mcp",
        "https://mcp.redadair.com.au:8443/simprouat/mcp",
        "https://user@mcp.redadair.com.au/simprouat/mcp",
    ],
)
def test_another_host_or_plain_http_is_refused(url):
    with pytest.raises(ToolRefused):
        McpReader(url, SecretStr(KEY), 1)


@pytest.mark.parametrize(
    "answer",
    ["http_500", "http_401", "rpc_error", "tool_error_not_permitted", "not_json", "timeout", "redirect"],
)
async def test_a_failure_says_nothing_secret(answer, caplog):
    caplog.set_level(logging.DEBUG)
    fake = FakeMcp.failing(answer, body_text="Jane Citizen jane@example.com 0412 345 678 " + KEY)
    with pytest.raises(McpError) as err:
        await reader(fake).call("simprouat_get_job", job_id=1)
    for leak in (KEY, "Jane", "jane@example.com", "0412"):
        assert leak not in str(err.value) and leak not in repr(err.value) and leak not in caplog.text
    # no chained exception carries the server's text along
    assert err.value.__cause__ is None
    assert err.value.__context__ is None or err.value.__suppress_context__


async def test_a_redirect_is_not_followed():
    fake = FakeMcp.failing("redirect")
    with pytest.raises(McpError):
        await reader(fake).call("simprouat_get_job", job_id=1)
    assert len(fake.requests) == 1


async def test_an_event_stream_answer_is_read():
    fake = FakeMcp(lambda *_: SCHEDULES, as_event_stream=True)
    assert await reader(fake).call(
        "simprouat_list_schedules", date_from="2024-11-20", date_to="2024-11-20"
    ) == (SCHEDULES)


async def test_the_key_is_not_in_the_readers_repr():
    assert KEY not in repr(McpReader(URL, SecretStr(KEY), 1)) and KEY not in str(
        vars(McpReader(URL, SecretStr(KEY), 1))
    )
