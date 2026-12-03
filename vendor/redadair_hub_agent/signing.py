"""The Hub's signatures (the Hub Agent Contract v1, docs/hub-agent-contract.md §4.3 / §4.4).

Every message the Hub sends carries `metadata.hub` signed with the agent's own key (HMAC-SHA256; the key lives in Secret Manager — the
Hub's copy and the agent's copy). An approval for a send / write is a SEPARATE signed token with its own purpose, so a message signature
can never be replayed as an approval. The Hub has an identical copy of these rules (backend/app/core/remote_agents.py) — a test proves
both produce the same signatures."""
from __future__ import annotations

import hashlib
import hmac
import json
import time

MESSAGE, APPROVAL = "hub-message", "hub-approval"
EVENT = "agent-event"   # the AGENT's message to the Hub (work ready · start a crew · wake), direct or by Pub/Sub push (13 Nov 2026)
TOOL = "agent-tool"     # the AGENT runs a Hub bot's lent read tool through the Hub (23 Nov 2026) — carries the Hub's own grant
WAKE = "agent-wake"     # the AGENT asks the Hub to run one of its looks now (13 Nov 2026) — its own purpose, never a message


def _norm(o):
    """Numbers by their meaning: A2A metadata (a protobuf Struct) hands every number back as a float — 2 → 2.0 — so a whole float is
    signed as the integer it is (found 11 Nov 2026; the same as the Hub's Agent Runtime bridge, 15 Oct)."""
    if isinstance(o, dict):
        return {k: _norm(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_norm(v) for v in o]
    if isinstance(o, float) and o.is_integer():
        return int(o)
    return o


def canonical(d: dict) -> str:
    return json.dumps(_norm(d), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sign(key: str, purpose: str, payload: dict) -> str:
    body = {k: v for k, v in payload.items() if k != "sig"}
    return hmac.new(key.encode(), f"{purpose}:{canonical(body)}".encode(), hashlib.sha256).hexdigest()


def check(key: str, purpose: str, payload: dict, agent: str, now: float | None = None) -> str | None:
    """None when the payload is the Hub's, for THIS agent, not expired; else why it is refused."""
    if not key:
        return "this agent has no Hub key (HUB_AGENT_KEY) — it refuses everything"
    if not isinstance(payload, dict) or not payload.get("sig"):
        return "not signed by the Hub"
    if not hmac.compare_digest(str(payload["sig"]), sign(key, purpose, payload)):
        return "the Hub's signature doesn't match"
    if payload.get("agent") != agent:
        return "signed for another agent"
    if float(payload.get("expires") or 0) < (now if now is not None else time.time()):
        return "expired"
    return None
