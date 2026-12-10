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

# --- made-up records for the replay day, 20 November 2024 (Sydney summer time, +11:00) ---

DAY = "2024-11-20"
LIAM = {"id": 1725, "name": "Liam Kerr"}
PRIYA = {"id": 1731, "name": "Priya Shah"}
OWEN = {"id": 1740, "name": "Owen Brady"}


def _at(hhmm: str, day: str = DAY, seconds: str = "00") -> str:
    return f"{day}T{hhmm}:{seconds}+11:00"


def _schedule(
    sid: int, job: int, cost_center: int, staff: dict[str, Any], start: str, end: str, day: str = DAY
):
    hours = (int(end[:2]) * 60 + int(end[3:]) - int(start[:2]) * 60 - int(start[3:])) / 60
    return {
        "id": sid,
        "type": "job",
        "reference": f"{job}-{cost_center}",
        "job_id": job,
        "staff": staff,
        "date": day,
        "total_hours": hours,
        "blocks": [{"start": _at(start, day), "end": _at(end, day), "hours": hours}],
    }


SCHEDULES: list[dict[str, Any]] = [
    _schedule(408846, 417525, 251932, LIAM, "16:00", "16:15"),
    _schedule(408850, 417526, 251940, PRIYA, "08:00", "09:00"),
    _schedule(408860, 417527, 251950, LIAM, "10:00", "11:00"),
    _schedule(408861, 417527, 251950, PRIYA, "10:00", "11:00"),
    _schedule(408880, 417529, 251970, OWEN, "14:00", "15:00"),
    {
        "id": 408870,
        "type": "activity",
        "reference": "",
        "job_id": None,
        "staff": OWEN,
        "date": DAY,
        "total_hours": 1.0,
        "blocks": [{"start": _at("07:00"), "end": _at("08:00"), "hours": 1.0}],
    },
    _schedule(408890, 417530, 251980, OWEN, "09:00", "10:00", day="2024-11-21"),
]


def _job(
    jid: int, name: str, site: int, issued: str, description: str, stage: str = "Progress"
) -> dict[str, Any]:
    return {
        "id": jid,
        "name": name,
        "type": "Service",
        "stage": stage,
        "status": "Job In Progress",
        "customer": {"id": 9000 + jid % 100, "name": "Harbourside Strata Pty Ltd"},
        "site": {"id": site, "name": f"Site {site}"},
        "date_issued": issued,
        "due_date": None,
        "completed_date": None,
        "total": {"ex_tax": 1234.5, "tax": 123.45, "inc_tax": 1357.95},
        "salesperson": {"id": 77, "name": "Dana Lowe"},
        "description": description,
        "order_no": "PO-1",
        "project_manager": None,
        "technicians": [],
        "notes": "Internal: client is slow to pay. Call 0499 111 222.",
        "date_modified": _at("06:00"),
    }


JOBS: dict[int, dict[str, Any]] = {
    417525: _job(
        417525,
        "Monthly fire panel test",
        9101,
        "2024-11-01",
        "<p>Monthly test. Call Jo on 0412 345 678 or jo@example.com before arrival.</p>",
    ),
    417526: _job(
        417526, "Sprinkler monthly test", 9102, "2024-11-02", "<p>Sprinkler valve set, monthly.</p>"
    ),
    417527: _job(
        417527, "Alarm panel fault", 9103, "2024-11-18", "<p>Two technicians. Panel in plant room.</p>"
    ),
    417529: _job(417529, "Hydrant six-monthly service", 9104, "2024-11-05", "<p>Hydrant flow test.</p>"),
    417530: _job(417530, "Extinguisher check", 9105, "2024-11-21", "<p>Annual check.</p>", stage="Pending"),
}


def _site(sid: int, notes: str | None) -> dict[str, Any]:
    return {
        "id": sid,
        "name": f"Site {sid}",
        "address": "1 Made Up Street, Nowhere NSW 2000",
        "address_parts": {
            "street": "1 Made Up Street",
            "suburb": "Nowhere",
            "state": "NSW",
            "postcode": "2000",
        },
        "zone": "Sydney",
        "public_notes": notes,
        "archived": False,
        "customers": [{"id": 9025, "name": "Harbourside Strata Pty Ltd"}],
    }


SITES: dict[int, dict[str, Any]] = {
    9101: _site(9101, "Key at reception. Manager 0400 000 001."),
    9102: _site(9102, None),
    9103: _site(9103, "Plant room on level 2."),
    9104: _site(9104, ""),
    9105: _site(9105, None),
}


def _event(kind: str, message: str, staff: dict[str, Any], when: str) -> dict[str, Any]:
    return {"type": kind, "message": message, "staff": staff, "date": when}


TIMELINES: dict[int, list[dict[str, Any]]] = {
    # newest first, as the server sends them
    417525: [
        _event("Mobile Status", "Mobile status set to End Of Day (17:02)", LIAM, _at("17:02", seconds="10")),
        _event("Mobile Status", "Mobile status set to Completed (16:14)", LIAM, _at("16:14", seconds="40")),
        _event("Mobile Signature", "Technician signature captured (16:12)", LIAM, _at("16:12", seconds="30")),
        _event("Work Order Technician Notes", "<b>Panel</b> ok, one detector to replace", LIAM, _at("16:10")),
        _event("Work Order Description", "Monthly test of the fire panel", LIAM, _at("16:05")),
        _event("Mobile Status", "Mobile status set to Onsite (15:51)", LIAM, _at("15:51", seconds="30")),
        _event("Schedule", "Attend site from 16:00 to 16:15.", OWEN, _at("09:00", day="2024-11-18")),
    ],
    417526: [
        _event("Mobile Signature", "Customer signature captured (08:57)", PRIYA, _at("08:57", seconds="20")),
        _event(
            "Mobile Signature", "Technician signature captured (08:56)", PRIYA, _at("08:56", seconds="20")
        ),
        _event("Mobile Status", "Mobile status set to Completed (08:55)", PRIYA, _at("08:55", seconds="50")),
        _event("Work Order Description", "Sprinkler test done, all valves fine.", PRIYA, _at("08:50")),
        _event("Mobile Status", "Mobile status set to Onsite (08:02)", PRIYA, _at("08:02", seconds="10")),
        _event("Mobile Status", "Mobile status set to Travelling (07:40)", PRIYA, _at("07:40", seconds="05")),
    ],
    417527: [
        _event("Mobile Signature", "Technician signature captured (10:58)", LIAM, _at("10:58", seconds="15")),
        _event(
            "Mobile Status",
            "Mobile status set to Completed (10:57) Mobile status set to Onsite (10:05)",
            LIAM,
            _at("10:57", seconds="30"),
        ),
        _event("Work Order Technician Notes", "Panel reset, fault cleared.", LIAM, _at("10:50")),
        _event("Work Order Technician Notes", "Checked the detectors on level 2.", PRIYA, _at("10:45")),
        _event("Mobile Status", "Mobile status set to Onsite (10:03)", PRIYA, _at("10:03", seconds="20")),
        _event("General Message", "Mobile status set to Onsite (09:00)", PRIYA, _at("09:00")),
    ],
    417529: [],
    417530: [],
}


def uat_answers(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """What the made-up server answers, in the server's shapes (one page each)."""
    if tool == "simprouat_list_schedules":
        found = [s for s in SCHEDULES if arguments["date_from"] <= s["date"] <= arguments["date_to"]]
        return {
            "schedules": found,
            "page": {"page": 1, "page_size": 100, "total": len(found), "has_more": False},
        }
    if tool == "simprouat_get_job":
        return JOBS[int(arguments["job_id"])]
    if tool == "simprouat_get_site":
        return SITES[int(arguments["site_id"])]
    if tool == "simprouat_get_job_timeline":
        events = TIMELINES[int(arguments["job_id"])]
        return {
            "job_id": arguments["job_id"],
            "events": events,
            "page": {"page": 1, "page_size": 100, "total": None, "has_more": False},
        }
    raise AssertionError(f"the made-up server has no {tool}")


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
