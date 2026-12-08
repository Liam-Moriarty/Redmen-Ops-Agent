"""Check an agent against the Hub Agent Contract BEFORE you deploy it (13 Nov 2026) — the same rules IT's Preview uses, on your PC.

    python -m redadair_hub_agent.check my_package.hub_app:app            # the HubAgent object (or a function returning it)
    python -m redadair_hub_agent.check my_package.hub_app:app --finders  # also run each look's find() once (reads your data!)

What it checks (nothing is sent anywhere — the agent is served in this process):
  1. the card and its Hub extension follow the contract (keys, crews, looks, settings, asks, writes — `contract_problems`, the same
     rules as the Hub's `check_extension`; a Hub test keeps the two identical);
  2. the agent has its Hub key (HUB_AGENT_KEY) — without it it refuses everything;
  3. it REFUSES a message that isn't signed, and one signed with another key;
  4. with --finders: each finder look's find() returns job references the Hub accepts.
A signed chat is not tried (it would call your model). Exit code 0 = ready to deploy; 1 = fix what it lists."""
from __future__ import annotations

import argparse
import asyncio
import importlib
import inspect
import os
import re
import sys
import time
import uuid

from . import app as kit
from . import signing

KEY_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
SETTING_KEY = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
FORMS_NAME = re.compile(r"^[a-z0-9-]{3,40}$")
ASK_KEY = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
TOOL_NAME = re.compile(r"^[a-z][a-z0-9_]{1,60}$")


def contract_problems(ext: dict) -> list[str]:
    """What the Hub would refuse in this extension (empty = fine) — the SAME rules as the Hub's remote_agents.check_extension."""
    bad = []
    if str(ext.get("contract_version")) != kit.CONTRACT:
        bad.append(f"contract version {ext.get('contract_version')!r} (the Hub speaks {kit.CONTRACT})")
    cap = ext.get("captain") or {}
    if not KEY_RE.match(str(cap.get("key") or "")):
        bad.append("the Captain's key must be lowercase letters, digits and '-' (2–31 characters)")
    if not str(cap.get("name") or "").strip() or not str(cap.get("department") or "").strip():
        bad.append("the Captain needs a name and a department")
    crews = ext.get("crews") or []
    keys = [str(c.get("key") or "") for c in crews]
    if any(not KEY_RE.match(k) for k in keys) or len(set(keys)) != len(keys):
        bad.append("every crew needs its own key (lowercase letters, digits, '-')")
    for lk in ext.get("looks") or []:
        if lk.get("crew") not in keys or int(float(lk.get("every_minutes") or 0)) < 10:
            bad.append(f"a look must name one of its crews and run at most every 10 minutes ({lk})")
        if (lk.get("ask_first") or lk.get("forms")) and not lk.get("finds"):
            bad.append(f"ask_first / forms only on a look that finds work ({lk.get('crew')})")
        if lk.get("forms") and not FORMS_NAME.match(str(lk.get("forms"))):
            bad.append(f"a look's Redadair Forms webhook name: lowercase letters, digits, '-' ({lk.get('forms')})")
    finders = [lk.get("crew") for lk in ext.get("looks") or [] if lk.get("finds")]
    if len(finders) != len(set(finders)):
        bad.append("one look that finds work per crew")
    for w in ext.get("writes") or []:
        if str(w.get("needs") or "").upper() != "CONFIRM":
            bad.append(f"every write must need a person's CONFIRM ({w.get('action')})")
    skeys = []
    for s in ext.get("settings") or []:
        k = str(s.get("key") or "")
        skeys.append(k)
        opts, roles = s.get("options") or [], s.get("roles") or []
        if not SETTING_KEY.match(k) or not str(s.get("question") or "").strip():
            bad.append(f"a setting needs a key (lowercase, digits, '_') and a question ({k or '?'})")
        elif bool(opts) == bool(roles):
            bad.append(f"setting {k}: options (a choice) or roles (names) — one of the two")
        elif opts and (len(opts) < 2 or len({str(o.get('value')) for o in opts}) != len(opts)
                       or str(s.get("default") or "") not in {str(o.get("value")) for o in opts}):
            bad.append(f"setting {k}: 2 or more different options, the default one of them")
        elif roles and (len({str(r.get('key')) for r in roles}) != len(roles)
                        or any(not SETTING_KEY.match(str(r.get("key") or "")) for r in roles)):
            bad.append(f"setting {k}: every role its own key (lowercase, digits, '_')")
    if len(skeys) != len(set(skeys)):
        bad.append("every setting needs its own key")
    if any(not ASK_KEY.match(str(a)) for a in ext.get("asks") or []):
        bad.append("asks: the keys of request types (e.g. epd_hours)")
    _KINDS = {"text", "long", "digits", "count", "choice", "date"}
    _FIELD_KEY = re.compile(r"^[a-z][a-z0-9_]{0,39}$")

    def _ok_fields(raw):   # at least one field the Hub can show (its own kinds)
        return [f for f in (raw if isinstance(raw, list) else []) if isinstance(f, dict)
                and _FIELD_KEY.match(str(f.get("key") or "")) and str(f.get("kind") or "text") in _KINDS
                and (str(f.get("kind") or "text") != "choice" or len([c for c in (f.get("choices") or []) if str(c).strip()]) >= 2)]
    rkeys = []
    for t in ext.get("request_types") or []:
        k = str((t or {}).get("key") or "") if isinstance(t, dict) else ""
        rkeys.append(k)
        if not ASK_KEY.match(k):
            bad.append(f"request type needs a key (lowercase letters, digits, '_'): {k or '?'}")
            continue
        if not str(t.get("label") or "").strip():
            bad.append(f"request type {k}: a label")
        if not [s for s in (t.get("from") or []) if isinstance(s, str) and s.strip()]:
            bad.append(f"request type {k}: 'from' — which bots may ask it")
        if not _ok_fields(t.get("fields")):
            bad.append(f"request type {k}: at least one valid field")
        if not _ok_fields(t.get("answer")):
            bad.append(f"request type {k}: at least one valid answer field")
        if t.get("answer_check"):
            bad.append(f"request type {k}: no answer_check — a person on your side answers it in the Hub")
        if t.get("item_field") and not any(f.get("key") == str(t.get("item_field")) for f in _ok_fields(t.get("fields"))):
            bad.append(f"request type {k}: item_field must be one of its fields")
    if len(rkeys) != len(set(rkeys)):
        bad.append("every request type needs its own key")
    ht = ext.get("hub_tools")                  # a Hub bot's lent read tools (23 Nov 2026) — the same words as the Hub's hub_tools
    if ht not in (None, {}):
        if not isinstance(ht, dict):
            bad.append("hub_tools: {\"of\": a Hub bot, \"tools\": [names]}")
        else:
            of, tools, lent = str(ht.get("of") or ""), ht.get("tools") or [], kit.LENT.get(str(ht.get("of") or ""), [])
            if not lent:
                bad.append(f"hub_tools: '{of}' lends no tools to connected agents")
            elif not isinstance(tools, list) or not tools or any(not TOOL_NAME.match(str(t)) for t in tools):
                bad.append("hub_tools: the tools by name (at least one)")
            elif sorted({str(t) for t in tools} - set(lent)):
                other = sorted({str(t) for t in tools} - set(lent))
                bad.append(f"hub_tools: {', '.join(other)} isn't lent by '{of}' (it lends: {', '.join(lent)})")
    return bad


def _load(target: str) -> kit.HubAgent:
    mod, _, attr = target.partition(":")
    obj = getattr(importlib.import_module(mod), attr or "app")
    if callable(obj) and not isinstance(obj, kit.HubAgent):      # a function that builds the agent (module:build)
        obj = obj()
    if not isinstance(obj, kit.HubAgent):
        raise SystemExit(f"{target} is not a HubAgent (got {type(obj).__name__})")
    return obj


def _send(app: kit.HubAgent, hub: dict) -> dict:
    """One A2A message to the agent served IN THIS PROCESS (the same routes as on Agent Runtime) → its Hub data part."""
    from a2a.types import Message, Part, Role, SendMessageRequest, SendMessageResponse
    from google.protobuf import struct_pb2
    from google.protobuf.json_format import MessageToDict, ParseDict
    from starlette.testclient import TestClient
    meta = struct_pb2.Struct()
    meta.update({"hub": hub})
    msg = Message(message_id=uuid.uuid4().hex, role=Role.ROLE_USER, parts=[Part(text="check")], metadata=meta)
    with TestClient(app.local_app("http://testserver/a2a")) as c:
        r = c.post("/a2a/message:send", json=MessageToDict(SendMessageRequest(message=msg)),
                   headers={"Content-Type": "application/json", "A2A-Version": "1.0"})
    r.raise_for_status()
    resp = ParseDict(r.json(), SendMessageResponse(), ignore_unknown_fields=True)
    m = resp.message if resp.HasField("message") else resp.task.status.message
    for p in m.parts:
        if p.HasField("data"):
            d = MessageToDict(p)["data"]
            if isinstance(d, dict) and isinstance(d.get("hub"), dict):
                return d["hub"]
    return {}


def _refused(app: kit.HubAgent, key: str | None) -> bool:
    hub = {"v": kit.CONTRACT, "agent": app.captain.key, "kind": "chat", "who": {"id": 0, "name": "check"}, "nonce": uuid.uuid4().hex,
           "expires": time.time() + 300}
    if key:
        hub["sig"] = signing.sign(key, signing.MESSAGE, hub)
    return ((_send(app, hub).get("crew_result") or {}).get("outcome")) == "refused"


def run(target: str, finders: bool = False) -> int:
    app = _load(target)
    problems: list[str] = []

    def line(ok: bool, what: str) -> None:
        print(("OK    " if ok else "FIX   ") + what)
        if not ok:
            problems.append(what)
    ext = app.extension()
    bad = contract_problems(ext)
    line(not bad, "the card follows the Hub Agent Contract" + (": " + "; ".join(bad) if bad else ""))
    try:
        app.card("http://testserver/a2a")
        line(True, f"the A2A card builds (kit {kit.KIT_VERSION}, contract {kit.CONTRACT})")
    except Exception as err:   # noqa: BLE001
        line(False, f"the A2A card doesn't build: {type(err).__name__}: {err}")
    line(bool(app._key()), f"the Hub key is set ({app.key_env}) — the key IT gets when connecting the agent")
    line(_refused(app, None), "a message that isn't signed is refused")
    line(_refused(app, "not-the-hub-key-" + uuid.uuid4().hex), "a message signed with another key is refused")
    for lk in app.looks:
        if lk.find is None:
            continue
        if not finders:
            print(f"SKIP  look '{lk.crew}' find() — run with --finders to try it (it reads your data)")
            continue
        try:
            job = kit.CrewJob(lk.crew, "check", {}, {"id": 0, "name": "check"}, "look")
            got = lk.find(*([job] if inspect.signature(lk.find).parameters else []))
            if inspect.isawaitable(got):
                got = asyncio.run(got)
            items = kit._found(got)
            line(True, f"look '{lk.crew}' find() returned {len(items)} item(s): {[i['job'] for i in items[:5]]}")
        except Exception as err:   # noqa: BLE001
            line(False, f"look '{lk.crew}' find(): {type(err).__name__}: {err}")
    # usage (kit 2026.11.25.5, Mario): a crew of your OWN code may call a model outside ADK — its AI use counts only if it calls
    # count_usage(); the check can't see inside your code, so it WARNS (never fails)
    from google.adk.agents import BaseAgent
    for c in app.crews:
        if not isinstance(c.runner, BaseAgent):
            print(f"WARN  crew '{c.key}' runs your own code — if it calls a model directly (not through ADK), call "
                  "count_usage(response, model) after each call, or the Hub's AI limits and cost cards won't see it")
    ms = ext.get("model_settings") or {}
    print("\nYour agent's own settings (declared on its card; the Hub shows them to IT and never changes them):")
    print(f"  compaction        {'ON' if ms.get('compaction') else 'off'}   (HubAgent(compaction=...); off unless you declare it)")
    print(f"  context cache     {'ON' if ms.get('context_cache') else 'off'}   (HubAgent(context_cache=...); EXPERIMENTAL)")
    thinking = "the Hub's (the person picks Fast / Thinking)" if ms.get("thinking") == "hub" else "your own"
    print(f"  Thinking          {thinking}   (thinking_callback = the Hub's; turn_context_callback = your own)")
    print(f"  attached files    {'refused' if ext.get('accept_files') is False else 'taken'}   (HubAgent(accept_files=...))")
    print(f"\nCaptain {ext['captain']['name']} ({ext['captain']['key']}) · crews {[c['key'] for c in ext['crews']]} · looks "
          f"{[lk['crew'] for lk in ext['looks']]} · settings {[s['key'] for s in ext.get('settings') or []]} · asks "
          f"{ext.get('asks') or []} · writes {[w.get('action') for w in ext['writes']]}")
    print("READY TO DEPLOY" if not problems else f"{len(problems)} THING(S) TO FIX")
    return 0 if not problems else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m redadair_hub_agent.check", description=__doc__.splitlines()[0])
    ap.add_argument("target", help="the HubAgent object as module:attribute, e.g. my_agent.hub_app:app")
    ap.add_argument("--finders", action="store_true", help="also run each look's find() once (reads your data)")
    a = ap.parse_args(argv)
    sys.path.insert(0, os.getcwd())
    return run(a.target, a.finders)


if __name__ == "__main__":
    raise SystemExit(main())
