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

- **Two features, one process, one Captain:** the visit notice (Row 75, before the visit) and the service report
  (Row 77, the results after the visit). The visit notice is built first.
- **Working assumption, to confirm with Redmen:** the test sheet goes out after the visit and does not wait for a
  repair; a failed test is flagged to the defect process.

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
Ask Brett (scope), Darlene Duran (wrote the Operations workflow) or an OSA who sends notices today.

### For the meeting with Chris (1 Dec 2026)
1. When the operations team advises clients, is it only for technician site visits, or also for repairs, product
   deliveries and other work? Which kinds of job get a notice?
2. Do the monthly required tests also get a 2-4 week notice?
3. Must every client get the notices, or can they be turned off for a client who finds them a nuisance?
4. Are there other cases where no notice must go out?
5. How are notices sent: email, phone, WhatsApp or similar?
6. How does the client confirm?
7. No reply: after how many days is a reminder sent, how many reminders, and if there is still no confirmation is
   the visit moved or does it go ahead?
8. After a monthly test today, does the client receive anything from Redmen? If yes, who sends it and can we see one?

Ask for: a blank AS 1851 test sheet, a filled-in one (how pass / fail results are written), and the GoFormz form
the technician fills on site.

### Visit notice (Row 75)
Which visits get a notice
- Which kinds of Simpro job get a notice: all, or only some (testing, Lev 1 / Lev 2 service, annual detector test,
  flow test, repairs, passive, AFSS audit)?
- Does every monthly AS 1851 test visit get a 2-4 week notice, or only the bigger ones (six-monthly, annual)?
- A job booked less than 14 days ahead: a notice straight away, or none?
- When must no notice go out? Known: "CLIENT ON STOP / DO NOT SCHEDULE". Others to check: client opted out, standing
  arrangement, site always staffed, nobody on site, return visit, contract ended.

What the notice says and who gets it (not walked through with Fernando yet)
- The exact wording and layout used today. Does it change by job type (alarms sounding, water isolated)?
- Is the arrival window always booked time -15 / +45 min (the figure comes from AFSS audits)?
- Is the technician named? What if a subcontractor attends?
- Which Simpro contact receives it (customer, site contact, building manager)? What if there is no email?
- How it is sent: email, GoFormz PDF attached, or a GoFormz link.

Confirmation, reminders and changes (not walked through yet)
- How the client confirms (email reply, GoFormz, phone), where the reply lands (TeamInbox / Zoho) and where
  "confirmed" is recorded (Simpro attendance template?).
- Reminder after how many days, and how many reminders?
- Still not confirmed 2 working days before: go ahead, phone, or move the visit?
- Client asks for a new date: who rebooks in Simpro?
- Redmen changes the date or technician after the notice went out: is a new notice sent?

Approval
- Who approves in the Hub: the OSA? One OSA or several? How many notices per day or week?

### Service report (Row 77)
- How are AS 1851 test sheets made and sent today, and by whom? Who approves them in the Hub?
- Is the test sheet a separate document, or the GoFormz form exported as a PDF?
- How does Redmen handle a failed test today (same-day report, DARN, fixed on the spot)?

### To collect
- A real client notice letter (blank + filled, one per job type if they differ) and 3-5 real client replies.
- A real Simpro job (schedule, site, contacts) and a filled attendance template.
- The full "SEE NOTE 1-42" text of the Redmen Operations workflow.
- A blank and a filled AS 1851 monthly test sheet (fire detection, sprinklers) and the GoFormz test form (field names).

## Progress
| Date | Done |
|---|---|
| 30 Nov | Project folder created; background notes copied; decisions above recorded. No code. |
| 30 Nov | Study of the visit notice: questions for Redmen listed under Open questions. Service report study started. |
