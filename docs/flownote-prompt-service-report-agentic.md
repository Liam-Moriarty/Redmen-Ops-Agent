# FlowNote prompt: Site Visit Service Report with Redmen Ops (proposed agentic workflow, version 2, 17 Dec 2026)

Our proposal on top of the site visit service report chart of today's process (`osa-service-report-flowchart.pdf`, prompt
`flownote-prompt-service-report-osa.md`). It follows that chart step by step and shows, for each step, what Redmen Ops
(the Captain) and its crews take over and where staff stay in the loop. It replaces the older side-by-side chart
`service-report-process-and-agents.pdf` (8 to 10 Dec). Drawn version: `osa-service-report-agentic-flowchart.pdf`
(source `osa-service-report-agentic-flowchart.html`, page 2 has the step notes).

Based on: design decision 3 (a visit marked Completed is checked before a report is drafted, approved 2 Dec), decision 4
(a DARN passes to COPS), the list of sites that ask for the test sheet kept by Redmen Ops (decided 7 Dec), the Phase 1
email rule (agents draft, staff send) and the Simpro read-only rule.
Version 2 follows the team lead's review of today's chart (17 Dec): tests are monthly, 6 months and annual, and the test sheet
signed by the technician goes to the client in an ordinary email, so the crew drafts the email and not the test sheet.

To confirm before this chart is final:
- Who approves and sends the test sheet (step 24 says "Staff" because the role is not known on today's chart either).
- Where the crew gets the signed test sheet when it is not a photo on the job (the team lead also named GoFormz).
- How a failed test is handled on the day, and whether the test sheet waits for anything from the DARN.
- How long the crew waits for a late work note, photo or signature before it tells staff what is missing (edge case 4).
- Whether a return visit (step 22) gets a notice of its own.
- Not built yet: the test sheet list (step 15), attaching the signed test sheet to an email (step 23; the crew built in
  Phase 1 drafts the test sheet itself), and reading photos (Simpro UAT's server offers no attachments) and Redadair Forms.
- Our choice: the "visit really finished" check (step 17) runs only for sites on the list, not for every visit.

Paste everything below the line into FlowNote.

---

Draw a new flowchart titled "SITE VISIT SERVICE REPORT WITH REDMEN OPS" (subtitle: "Proposed Agentic Workflow Chart as of December 2026", Designed By: Fernando Ordiales). Use the same style as the "SITE VISIT NOTICE WITH REDMEN OPS" chart: green rounded box for START / END, blue diamond for a decision, green "Yes" arrows, red "No" arrows, and a "SEE NOTE nn" under every step. Actions come in two colours: **pink parallelogram for an action by an agent** (Redmen Ops or a crew) and **light yellow parallelogram for an action by staff or the technician**. Put both in the legend. Keep it top to bottom. The chart is for readers who are not technical but know the Hub, Hub Buddy, Captains and crews.

Naming rules:
- Never write "Agent" in a step. Every automated step names who does it: **Redmen Ops (Captain)** or one of its crews.
- Steps done by staff say **"Staff (Human in the Loop):"**. Steps done by the technician say **"Technician:"** (or **"Technician and Customer:"**).

Steps (number them exactly like this):

1. START: Technician Arrives On Site
   - NOTE 01: This is where the Site Visit Notice with Redmen Ops chart ends.
2. Technician: Sets "Onsite" in Simpro
   - NOTE 02: The technician sets the mobile status in the Simpro app. Simpro logs the time.
3. Visit Watch Crew: Sees "Onsite" in Simpro and Updates the Job Board
   - NOTE 03: The crew watches the job in Simpro and reads the new status. The job board shows the visit as on site, and staff see it on the visit's progress card in the Redmen Ops chat.
4. Technician: Carries Out the Work on Site
   - NOTE 04: The test, the service or the repair the job was booked for. The work on site stays with the technician.
5. Decision: Is This a Test Job? (Monthly, 6 Months or Annual)
   - NOTE 05: A monthly, 6-month or annual test, for example the AS 1851 test of the fire detection or sprinkler system.
   - Yes: go to 6. No: go to 8.
6. Technician: Fills In the Test Book on Site
   - NOTE 06: The test book stays on site.
7. Technician: Photographs the Test Sheet and Attaches It to the Job in Simpro
   - NOTE 07: The technician fills in and signs the test sheet. The photo on the job is the office's copy of it. Then go to 8.
8. Technician: Writes the Work Note with Photos
   - NOTE 08: What was done, what was fixed and anything left to do, with photos.
9. Decision: Were Any Defects Found?
   - NOTE 09: A defect found on the visit, for example a failed test or a faulty part.
   - Yes: go to 10. No: go to 11.
10. Technician: Creates a DARN
    - NOTE 10: The DARN passes to COPS, and the client may receive a repair quote from the sales team. This stays outside Redmen Ops. Then go to 11.
11. Technician and Customer: Sign on the Technician's Device
    - NOTE 11: Both signatures are recorded in Simpro.
12. Technician: Sets "Completed" in Simpro
    - NOTE 12: Simpro logs the time. A technician who leaves early also presses Completed and tells the OSA, so Completed on its own does not prove the work was finished (see step 17).
13. Visit Watch Crew: Sees "Completed" in Simpro and Tells Redmen Ops
    - NOTE 13: The crew reads the new status. The job board shows the visit as completed.
14. Field Notes Crew: Collects the Work Note, Photos, Test Sheet Photo and Signatures
    - NOTE 14: The crew gathers the work note, the photos, the photo of the test sheet and both signatures as they appear in Simpro, and shows them to staff on the visit's progress card. It uses the work note only, never the private notes. Once Redadair Forms can be read, it also reads the technician's form there. It only reads; it never changes anything in Simpro.
15. Decision: Is the Site on the Redmen Ops Test Sheet List?
    - NOTE 15: Only some sites ask for the test sheet, for example aged care facilities (about 20 sites a month for the monthly tests, a partial figure, a benchmark only). Redmen Ops keeps the list of these sites, and staff add or remove a site by asking Redmen Ops. Nothing is added to Simpro. A visit that was not a test has no test sheet to send, so it goes to 16.
    - Yes: go to 17. No: go to 16.
16. END: No Report Sent to the Client
    - NOTE 16: The client receives the invoice from another department, as today.
17. Service Report Crew: Checks the Visit Was Really Finished
    - NOTE 17: Before anything is drafted, the crew checks that the visit was really finished.
18. Decision: Is Everything There to Send the Test Sheet?
    - NOTE 18: Everything there means: an "Onsite" status, a work note with content, both signatures, and the photo of the test sheet signed by the technician. The technician must not be plotted "off sick" in Simpro that day.
    - Yes: go to 23. No: go to 19.
19. Service Report Crew: Tells Staff What Is Missing on a Hub Card
    - NOTE 19: The card says exactly what is missing and shows what is there. The crew never fills a gap itself.
20. Staff (Human in the Loop): Check with the Technician
    - NOTE 20: Staff ask the technician to add what is missing in Simpro, or find out that the visit was not finished.
21. Decision: Was the Visit Finished?
    - NOTE 21: Yes: the technician added what was missing, and the crew checks the visit again (step 17).
    - Yes (missing item added): go back to 17. No: go to 22.
22. END: Return Visit Needed
    - NOTE 22: Staff book a return visit in Simpro. No email is drafted for this visit.
23. Service Report Crew: Drafts an Email with the Signed Test Sheet Attached, on a Hub Card
    - NOTE 23: The crew writes only the email. The test sheet is the technician's own, signed by the technician; the crew attaches it as it is and never fills in or changes it. There is no template: it is an ordinary email. The card points out any failed test or DARN, so staff know before they send.
24. Staff (Human in the Loop): Check the Email and Send It to the Client
    - NOTE 24: Staff read the email and the attached test sheet, change the email if needed, and send it to the client. The crew never sends it. The invoice still comes from another department.
25. END: Client Receives the Test Sheet
    - NOTE 25: The visit is closed for the service report. The job board shows the test sheet as sent once staff mark it sent.

Layout hints:
- Main line down the middle: 1 to 9, 11 to 15, 17, 18 and 23 to 25.
- The red "No" from 5 runs right, down the right side, into step 8.
- Put 10 to the right of 9; its arrow runs down and back into step 11.
- Put END 16 to the right of 15.
- Put 19, 20, decision 21 and END 22 to the right of 18, one under the other.
- The green "Yes (Missing Item Added)" from 21 runs right, up the far right, into step 17.
