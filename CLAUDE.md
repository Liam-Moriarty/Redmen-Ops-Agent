# CLAUDE.md - Site Visits Captain

Project memory: what this is, what has been decided, and where we are. Keep **Progress** and **Open questions**
up to date at the end of every session.

## What this is
One Hub Captain with crews that runs the whole technician-visit chain for Redmen with no hand work.
It covers two rows of the DS Projects Master List (Project Lead brettg@):
- **Row 75 - Client site visit notices:** clients are told of a technician visit 2 to 4 weeks ahead.
- **Row 77 - Service reports sent to clients:** AS 1851 test sheets (fire detection and sprinkler monthly testing),
  built from the GoFormz records and sent to clients.

This is a **new project**, separate from `..\starter-project` (the Signals agent). Background, the current hand
process and the systems are in `docs/redadair-notes.md` (copied from the starter project on 30 Nov 2026).

## Status: study first, no code yet
We are still studying the process. Nothing is built. Next step is to finish the study, agree a design, then plan.

## Decided so far (Fernando, 30 Nov 2026)
- **"Fully agentic" = the agent does all the work; a person approves anything that goes to a client with one click.**
  This follows the Hub's rule (nothing is sent to a client and nothing is written to Simpro without a person's approval).
- **One new Captain** for the visit chain, with crews as needed. It is not part of the Signals Captain.
- **Stack:** Python, Google ADK, Docker.
- **Phase 1: no real data.** Made-up records are used where needed, but their **structure must match the real
  applications** (Simpro, GoFormz, the shared inbox), so the real connections can replace them later.
- **Made-up records carry no labels** such as "demo", "test", "sample" or anything alike. They look like normal records.

## Proposed chain (not approved yet)
| # | Step | Who does it | Crew |
|---|---|---|---|
| 1 | Find booked visits 14-28 days ahead | Agent, daily | Visit watch |
| 2 | Write the notice (date, arrival window, technician, access) and check it | Agent | Notice crew |
| 3 | Approve and send the notice | Person, one click | Hub approve card |
| 4 | Watch for the client's confirmation | Agent | Confirmation crew |
| 5 | No reply after some days: write a reminder | Agent drafts, person approves | Confirmation crew |
| 6 | Two working days before: check the visit is confirmed and the details still match | Agent, flags problems | Readiness check |
| 7 | Technician tests on site and fills in the form | Human, stays human | none |
| 8 | Read the test results and build the AS 1851 test sheet | Agent | Report crew |
| 9 | Check the sheet (complete, matches the form, nothing invented) | Agent | Report crew |
| 10 | Approve and send the sheet | Person, one click | Hub approve card |
| 11 | Any failed test: flag it for the defect process | Agent flags only | Report crew |

## Rules carried over
- No secrets in code or git. No Gemini API keys (company policy): Vertex AI with ADC, project `gemini-api-keys-1`.
- Never change the Hub's UI; use its own cards (draft as a file on an `approve` card, facts, links, buttons).
  Lent Hub tools such as `gmail_make_draft` are not allowed for new agents.
- Users never see developer wording.
- Host Python is 3.15, which ADK does not support: always run Python in containers (3.12).

## Useful references
- `..\starter-project`: working visit-notice drafter, review loop (`agents/signals_agent/review_loop.py`),
  checklist (`signals/visit_check.py`), MCP server pattern, Docker stack.
- `..\cp-cr-sandbox` (branch `agent-sandbox`): the Hub copy; our Signals Captain in `agents/signals_captain/` shows how a
  Captain connects (own container, a2a). The Hub's rules for turning a workflow into agents:
  `.claude/skills/workflow-to-agentic/references/mapping-rules.md`.

## Open questions
- Does every monthly test visit get a 2-4 week notice, or only the bigger ones (six-monthly, annual)?
- How are AS 1851 test sheets made and sent today, and by whom? What does the sheet look like (blank + filled)?
- A real GoFormz client notice letter and the GoFormz test form the technicians fill (field names).
- How a client's confirmation arrives and is recorded (TeamInbox / Zoho).
- Who approves in the Hub: the OSA for notices? Who for test sheets?

## Progress
| Date | Done |
|---|---|
| 30 Nov | Project folder created; background notes copied; decisions above recorded. No code. |
