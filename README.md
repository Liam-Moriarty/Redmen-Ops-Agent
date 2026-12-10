# Redmen Ops

A service of six crews, run by one chat agent (the Captain), that follows each technician visit from the Simpro job to the
service report and prepares drafts for office staff in the company Hub. **It only drafts: it sends no email and writes nothing
to Simpro or Redadair Forms; staff send everything by hand.** Phase 1 (this version, 0.1.0) reads made-up records that have
the same shapes as Simpro's; the real systems come in Phase 2.

The crews: Visit watch (progress cards), Client notice (the client emails, on the notice timing), Field notes, Service
report, Job board (the jobs and the morning cards on working days) and Scheduling (proposes a technician and a day for
each new job, from who is free; staff book it in Simpro).

Each draft is a text file that starts with the `To:` line, so staff can copy the whole file into Gmail. The card's own note
says it is a draft and nothing is sent; a draft that contains the old "DRAFT - NOT SENT" line fails the checklist.

The ten break tests were run against the real model on 10 Dec 2026 (30 of 30, see docs/test-results.md). Not done yet:
the walk-through of the made-up day in the Hub, which needs Fernando.

Python runs in containers only (Python 3.12). Docker Desktop is needed; nothing is installed on the PC.

## Quick start

1. Sign in to Google once (the models use the company sign-in, never an API key):
   `powershell -ExecutionPolicy Bypass -File scripts\gcloud-login.ps1`
2. Copy `.env.example` to `.env` and set `HUB_AGENT_KEY` to the key the Hub shows when the agent is connected. Use
   `REDMEN_OPS_GEMINI=off` to run without a model (no sign-in needed). Never commit `.env`.
3. `docker compose up -d redmen-ops`
4. Check it: <http://127.0.0.1:8030/a2a/card> names Redmen Ops and its six crews.
5. In the Hub connect the agent at `http://host.docker.internal:8030/a2a`. Stop it with `docker compose down`.

To try the Captain and the crews on ADK's own web screen before the Hub, see "Test it on ADK before the Hub" in `docs/runbook.md`.

Run the checks: `docker compose run --rm tests` (the whole suite), plus `ruff check .`, `ruff format --check .` and `mypy src`
the same way.

## How changes ship

Changes go `dev`, then `stage`, then `main` (production), each by a pull request. Every pull request runs the same checks.
The image is built once on `dev` and the same image is promoted to `stage` and released from `main` as `v0.x.y`. Each
environment runs on this PC on its own port (8050, 8040, 8030) with `scripts\deploy.ps1 -Env <dev|stage|main>`, which also
rolls back when a new image does not start. Steps, release and rollback: "Shipping a change" in `docs/runbook.md`.

## Where the documents are

| Document | What is in it |
|---|---|
| `CLAUDE.md` | What the project is, what was decided, status, open questions |
| `docs/architecture.md` | The parts, how a status becomes a card, where a model is used, what changed from the plan |
| `docs/security.md` | Each guard, what it stops, the test that proves it, and what it does not stop |
| `docs/runbook.md` | Start, stop, logs, sign-in, the Hub key, the made-up clock, the checks, what to do when something fails |
| `docs/test-results.md` | The ten break tests, the speed measurements, the made-up day, and what is still not run |
| `docs/implementation-log.md` | The unfiltered record of the build, one entry per task |
| `docs/adr/` | Three decision records: rules first, read-only ports, no sending in Phase 1 |
| `docs/simpro-structures.md` | The Simpro record shapes the made-up records follow |
| `docs/pull-request.md` | The text for the pull request |
| `docs/superpowers/plans/` | The Phase 1 plan |
| `CHANGELOG.md` | What 0.1.0 contains and its known limits |
