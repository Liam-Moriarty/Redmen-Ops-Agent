"""What the crews share: the readers, the ledger, the clock and the rules. Tests use `set_deps`."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from redmen_ops.clock import Clock
from redmen_ops.gateways import factory
from redmen_ops.gateways.ports import FormsReader, QualificationsReader, ReportListReader, SimproReader
from redmen_ops.rules import Rules, load_rules
from redmen_ops.settings import get_settings
from redmen_ops.store.ledger import Ledger
from redmen_ops.watch.events import clear_event_cache


@dataclass(frozen=True)
class Deps:
    simpro: SimproReader
    forms: FormsReader
    ledger: Ledger
    clock: Clock
    rules: Rules
    whiteboard: QualificationsReader
    reports: ReportListReader


_override: Deps | None = None


@lru_cache(maxsize=1)
def _build() -> Deps:
    return Deps(
        simpro=factory.get_simpro(),
        forms=factory.get_forms(),
        ledger=Ledger(get_settings().ledger_path),
        clock=factory.get_clock(),
        rules=load_rules(),
        whiteboard=factory.get_whiteboard(),
        reports=factory.get_report_list(),
    )


def get_deps() -> Deps:
    return _override if _override is not None else _build()


def set_deps(deps: Deps | None) -> None:
    """Use `deps` from now on (for tests); None builds them again on next use. Clears the event cache."""
    global _override
    _override = deps
    _build.cache_clear()
    clear_event_cache()
