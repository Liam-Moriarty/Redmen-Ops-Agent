"""The client and site names of the made-up records, read from the fixtures (never retyped)."""

from __future__ import annotations

import re
from functools import lru_cache

from helpers import BASE_DAY, FIXTURES

from redmen_ops.fixtures import load_fixture_set

_SUFFIX = re.compile(r"\s+(?:pty\.?\s+ltd|ltd|limited)\.?$", re.IGNORECASE)


@lru_cache(maxsize=1)
def client_names() -> frozenset[str]:
    """Lower-case short names of every customer and site in the fixtures ("harbour street dental")."""
    data = load_fixture_set(FIXTURES, BASE_DAY)
    names = {_SUFFIX.sub("", str(c["CompanyName"])) for c in data["customers"] if c.get("CompanyName")}
    names |= {str(s["Name"]).split(" - ")[0] for s in data["sites"] if s.get("Name")}
    return frozenset(n.strip().lower() for n in names if n.strip())


def clients_named(text: str) -> set[str]:
    """The distinct fixture client or site names that the text mentions."""
    lowered = text.lower()
    return {n for n in client_names() if re.search(rf"\b{re.escape(n)}\b", lowered)}
