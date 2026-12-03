# Redmen Ops

A service of crews, run by one Captain, that follows each technician visit from the Simpro job to the service
report and prepares drafts for staff. Phase 1 reads made-up records and sends nothing. See `CLAUDE.md` for the
decisions and `docs/superpowers/plans/2026-12-03-redmen-ops-phase-1.md` for the plan.

Python runs in containers only (Python 3.12). Docker Desktop is needed; nothing is installed on the PC.

## Run the tests
```
docker compose run --rm tests
docker compose run --rm tests pytest tests/security -q
docker compose run --rm tests ruff check .
docker compose run --rm tests ruff format --check .
docker compose run --rm tests mypy src
```

## Sign in to Google
Models use Vertex AI with your company sign-in, never an API key. Once, from the project folder:
```
powershell -ExecutionPolicy Bypass -File scripts\gcloud-login.ps1
```
The login is saved in `.gcloud\`, which git and Docker ignore.

## Start the service
1. Sign in to Google (above).
2. Copy `.env.example` to `.env` and set `HUB_AGENT_KEY` to the key the Hub shows when the agent is connected.
   Without it the service refuses to start. Use `REDMEN_OPS_GEMINI=off` to start without a model (no Google sign-in).
3. Start it:
```
docker compose up -d redmen-ops
```
4. Check it: the agent card is at <http://127.0.0.1:8030/a2a/card> and names Redmen Ops and its four crews.
5. In the Hub, connect the agent with this address: `http://host.docker.internal:8030/a2a`

Stop it with `docker compose down` (the ledger volume stays). Secrets stay in `.env` and `.gcloud\`; never commit them.

The Hub kit's own check, run inside the tests container:
```
docker compose run --rm -e HUB_AGENT_KEY=any-key -e REDMEN_OPS_LEDGER_PATH=/tmp/l.sqlite3 -e REDMEN_OPS_CLOCK_FILE=/tmp/c.txt tests python -m redadair_hub_agent.check redmen_ops.app:build --finders
```
