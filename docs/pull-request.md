# Redmen Ops, Phase 1: follow each technician visit and draft the client emails and service reports

## Before anything is pushed

The two screenshots `image.png` and `image (1).png` are in commit 927e0a1 on `main`, and they hold a real client's name and
phone number. Deleting them now is not enough: they must be removed from the git **history** before any remote is added, or
the first push publishes them. That rewrites `main` (every commit hash from 927e0a1 on changes), so it is Fernando's decision
and has not been done. The command to consider, on a fresh clone or after a backup:

```
git filter-repo --invert-paths --path image.png --path "image (1).png"
```

then rebase this branch onto the new `main` (`git rebase --onto <new main> 927e0a1~1 feat/redmen-ops-phase-1`, or simply run
the same filter-repo command on the branch, which rewrites both together) and check with
`git log --all -- image.png "image (1).png"` that nothing is left. Keep the two files outside the repository afterwards.

There is no remote on this repository yet, so the pull request could not be opened. This is its text. When the remote exists:
push the branch `feat/redmen-ops-phase-1` (only that branch) and open the pull request with this title and body.

## Summary

Redmen Ops watches technician visits and puts a card in front of office staff in the company Hub each time something happens:
a technician is booked, sets off, arrives, writes a note, signs, or marks the job completed. For four kinds of client email
and for the service report it attaches a draft for staff to read. **It only drafts. It sends no email and changes nothing in
Simpro or Redadair Forms; staff check and send everything by hand.** In this first phase it reads made-up records that look
exactly like Simpro's, so it can be tried safely. Connecting the real systems is the next phase.

## What's added

- One chat assistant, "Redmen Ops", that staff can ask about today's visits, a technician's day, one visit, or the drafts waiting
  for them, and that can ask a crew to prepare a draft.
- Four crews working in the background:
  - **Visit watch** keeps one progress card per visit up to date.
  - **Client notice** drafts the visit notice, the "on the way" email, the "no longer on the way" email and the "visit moved" email.
  - **Field notes** gathers the technician's note, photos, signatures and test form.
  - **Service report** first checks that a completed visit really was finished, then drafts the report. If something is missing
    (no note, no customer signature, no test form, technician off sick) it drafts nothing and asks staff to decide.
- Made-up Simpro and Redadair Forms records, and a hand-driven clock so a whole working day can be replayed in minutes.
- Safety built in: nothing can write to Simpro or Redadair Forms; no email address or phone number appears on a card, in a
  draft, in a log or in an answer; text from records is treated as data and never as an instruction; fixed checks override
  the language model; the assistant has a screen, a tool list and an answer check.
- Tests for all of it, including a test that replays the whole made-up day, and ten "break tests" that try to turn the assistant.
- Documents: `README.md`, `docs/architecture.md`, `docs/security.md`, `docs/runbook.md`, `docs/test-results.md`,
  `docs/implementation-log.md`, `CHANGELOG.md`.

## What's fixed

Nothing was broken before: this is the first version. During the build, review rounds found and fixed gaps in the safety checks
(for example text that could imitate the marker around untrusted text, phone numbers that slipped past the redaction, and a
screen that refused ordinary work questions); each is recorded in `docs/implementation-log.md`.

## How to test

1. Run all the checks: `docker compose run --rm tests` (1159 tests), then `ruff check .`, `ruff format --check .` and
   `mypy src` the same way.
2. Replay the made-up day without a model: `docker compose run --rm tests pytest tests/e2e -q`.
3. Start it: copy `.env.example` to `.env`, set `HUB_AGENT_KEY` (or use `REDMEN_OPS_GEMINI=off` to run without a model), then
   `docker compose up -d redmen-ops`. The agent card is at <http://127.0.0.1:8030/a2a/card>.
4. Connect it in the Hub sandbox and replay the day with the clock commands in `docs/test-results.md` ("The made-up day in the
   Hub"). Fill in the "Seen" column.
5. With the Google sign-in, run the ten live break tests (command in `docs/runbook.md`) and have a person read the recorded answers.

## What to know

- **Not done yet, and needs a person:** the live break tests against the real model (they need the Google sign-in); connecting it
  in the Hub and walking through the day there; opening this pull request.
- **Settings:** `.env` holds `HUB_AGENT_KEY` (never committed). Models use the company Google sign-in, never an API key; the
  service refuses to start with an API key set or without the Hub key.
- **Rules:** working rules (for example that an "on the way" status older than 20 minutes gets no draft) are in one file,
  `src/redmen_ops/rules/rules.v1.toml`, and the version is shown on every card.
- **Risks:** an attack that mentions the work can reach the model, so its instruction is the second layer, and that layer has
  not been measured yet. A contradiction of a test result in plain prose in a report is not caught by code, so staff must read
  each report. See "What these guards do NOT stop" in `docs/security.md`.
- **Dependencies:** a security scan reports two known issues in `opentelemetry-api 1.42.1`, which comes with the Google agent
  library and is not pinned by this project. Someone should decide whether to update it.
- **Differences from the plan:** on the made-up day the technician whose "on the way" status is already old (48214) gets an
  information card instead of a draft, and its progress card shows "No longer on the way". A second move of the same visit is
  not drafted again, and technician threads are replaced by one progress card per visit.
- **Follow-ups (Phase 2):** real Simpro and Redadair Forms readers behind the read-only transport, the real Redadair form shape,
  faster triggers, real emailing through the Hub after a person's confirmation, our own records in a database, and deployment.
