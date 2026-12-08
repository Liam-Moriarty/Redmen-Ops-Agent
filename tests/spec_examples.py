"""The JSON examples of docs/simpro-structures.md, read verbatim, to check models and fixtures against."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

SPEC = Path(__file__).resolve().parents[1] / "docs" / "simpro-structures.md"


def _spec_blocks() -> list[Any]:
    text = SPEC.read_text(encoding="utf-8")
    blocks = re.findall(r"^[ \t]*```json\n(.*?)^[ \t]*```", text, flags=re.M | re.S)
    return [json.loads(b) for b in blocks]


def spec_example(matches: Callable[[Any], bool]) -> Any:
    """A fresh copy of the first JSON block of the spec document that satisfies the predicate."""
    for block in _spec_blocks():
        if matches(block):
            return block
    raise AssertionError("no such example in the spec")


def is_(key: str, value: Any) -> Callable[[Any], bool]:
    return lambda b: isinstance(b, dict) and b.get(key) == value
