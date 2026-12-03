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
The login is saved in `.gcloud\`, which git and Docker ignore. Copy `.env.example` to `.env` and fill in
`HUB_AGENT_KEY`.

## Start the service
```
docker compose up --build redmen-ops
```
It listens on `127.0.0.1:8030`. Secrets stay in `.env` and `.gcloud\`; never commit them.
