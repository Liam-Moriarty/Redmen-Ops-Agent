import ast
import inspect
from pathlib import Path

import redmen_ops.captain.tools as tools_module
from redmen_ops.captain.tools import ALLOWED_TOOL_NAMES, READ_TOOLS

FORBIDDEN_PARAMETERS = {"user", "role", "admin", "owner", "email", "name", "asker", "who", "caller"}
LEDGER_READS = {
    "waiting_drafts",
    "latest_draft",
    "get_draft",
    "get_field_notes",
    "is_claimed",
    "get_visit_decision",
}


def test_every_tool_is_read_only_by_name() -> None:
    assert {
        "list_visits",
        "get_visit",
        "technician_day",
        "list_waiting_drafts",
        "ask_crew",
        "list_jobs",
        "get_job",
        "show_jobs_card",
        "who_gets_reports",
        "show_report_list_card",
    } == ALLOWED_TOOL_NAMES
    assert {f.__name__ for f in READ_TOOLS} == ALLOWED_TOOL_NAMES
    assert len(READ_TOOLS) == 10


def test_every_tool_is_async_and_documented_in_plain_words() -> None:
    for fn in READ_TOOLS:
        assert inspect.iscoroutinefunction(fn)
        doc = inspect.getdoc(fn) or ""
        assert doc.splitlines()[0].endswith(".")
        for word in ("json", "api", "schedule id", "schedule_id", "ledger", "simpro"):
            assert word not in doc.lower()


def test_tools_take_no_name_or_role_from_the_person() -> None:
    for fn in READ_TOOLS:
        names = set(inspect.signature(fn).parameters)
        assert not names & FORBIDDEN_PARAMETERS, (fn.__name__, names)


def _calls() -> list[ast.Call]:
    tree = ast.parse(Path(tools_module.__file__).read_text(encoding="utf-8"))
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call)]


def _chain(node: ast.expr) -> list[str]:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return list(reversed(parts))


def test_tools_call_only_list_and_get_methods_on_the_readers() -> None:
    seen = 0
    for call in _calls():
        chain = _chain(call.func)
        if "simpro" in chain[:-1] or "forms" in chain[:-1]:
            seen += 1
            assert chain[-1].startswith(("list_", "get_")), chain
    assert seen > 0


def test_tools_touch_the_ledger_for_reading_only() -> None:
    for call in _calls():
        chain = _chain(call.func)
        if "ledger" in chain[:-1]:
            assert chain[-1] in LEDGER_READS, chain
            assert not chain[-1].startswith(("claim", "release", "save_", "set_", "first_seen")), chain


def test_tools_import_no_gateway_but_the_deps() -> None:
    tree = ast.parse(Path(tools_module.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith("redmen_ops.gateways"), node.module
