# Service report crew: send the technician's signed test sheet (design, 17 Dec 2026)

Approved by Fernando in chat on 17 Dec 2026 ("run with it, keep the written report"). It brings the Service report crew
in line with `osa-service-report-agentic-flowchart.pdf` (version 2), after the team lead's review of today's process.

## Why
Some sites ask for their test sheets and staff prepare each email by hand. The test sheet is the technician's own paper,
signed by the technician. There is no template: it goes to the client in an ordinary email.

## Goals
1. **The list decides.** A completed visit is worked only when the list of who asks for reports covers it. An entry covers
   a whole client, one site or one visit, names one document (test sheet or service report), and says how often.
2. **Staff change the list from the chat.** They ask Redmen Ops for a visit's list card; the list changes only when they
   press a button on that card. It is kept in Redmen Ops' own records, never in Simpro.
3. **A test sheet goes out as a draft email** with the photo of the signed sheet attached to the Hub card.
4. **The written service report stays**, only for entries that ask for a service report, or when staff ask for one in chat.
5. **Something missing:** one card; staff answer "The visit is finished" or "Needs a return visit". With no test sheet on
   the job no email is drafted, whatever staff press; the card comes back and says so.

## Rules
- A test is a monthly, 6-month or annual test: a job kind that needs a test form, or a job that is not urgent and has the
  word "test" in its name. A visit that is not a test never gets a test sheet email.
- How often: "Every monthly test", "Every 6-month test", "Every annual test", "Every test", "Every visit", "This visit
  only". When the job name does not say how often the test is, the entry still counts and the card tells staff to check.
- The test sheet is the photo on the job whose file name holds "test sheet" or "test book" (spaces, dashes and
  underscores do not matter).
- The crew never reads, fills in or changes the sheet. It cannot tell whether the sheet is signed: the card always asks
  staff to check the signature.
- Failed tests are shown on the card when we hold the test results as data; they are never written in the email.
- A photo the Hub cannot show (other type, over 5 MB, unreadable) does not stop the draft: the card tells staff to attach
  it from Simpro themselves.
- The email is fixed text written by code. The model is asked only when staff press "Needs changes".

## Non-goals
Reading what is on the photo; reading GoFormz or Redadair Forms; recording on the job board that a sheet was sent; real
photos from Simpro UAT (its server offers none, so on dev every test sheet visit says the sheet is missing).

## Anti-goals
Sending anything; writing to Simpro; stating in an email that a test passed or that a sheet is signed.

## Approaches
1. **Extend the crew with a second kind of draft (chosen).** The check, the cards, the claims and "asked again" are reused;
   the written report is untouched.
2. A seventh crew for test sheets: two crews would check the same completed visit and post two "missing" cards.
3. Replace the written report: simpler, but Fernando chose to keep it.

The list: kept in the ledger, filled once from the made-up list on the first use. On Simpro UAT it starts empty, because the
made-up client numbers mean nothing there.

## Safety
Read only as before. One new field is read from a job: the customer's number, never the name. Photos pass through to the
card unchanged, so a detail on the paper reaches staff; photos are never logged, saved or given to the model.
