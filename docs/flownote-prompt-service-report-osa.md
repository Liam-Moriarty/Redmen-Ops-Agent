# FlowNote prompt: Service Report, current workflow (version 2, 17 Dec 2026)

How a visit ends today and how the test sheet reaches the sites that ask for it (Master List row 77). It is done
by staff and technicians only and mentions no automation, so it can be shown to Redmen staff. It starts where the OSA site
visit notice chart ends (the technician arrives on site).

Sources: the OSA's description (2 Dec), the team lead's reply (2 Dec), the Project Lead's message on the test books
(3 Dec), the request from aged care sites (4 Dec), and the interview with the team lead (11 Dec: there is no blank
AS 1851 test sheet; Redmen sends the client a checklist of what was done), and the team lead's review of version 1 (17 Dec: the
chart is right, with two corrections: tests are monthly, 6 months and annual, and the test sheet is filled in and signed by
the technician and goes to the client in an ordinary email, with no template).

To confirm with Redmen before this chart is final:
- Who emails the test sheet (steps 14 and 15 say "Staff" because the role is not known).
- How a site asks for the test sheet (once, or each time).
- Whether the photo of the test sheet is attached on every test, and how the technician's form in Redadair Forms
  fits beside the test book.
- How a failed test is handled on the day.

Paste everything below the line into FlowNote.

---

Draw a new flowchart titled "SITE VISIT SERVICE REPORT" (subtitle: "Current Workflow Chart as of December 2026", Designed By: Fernando Ordiales). Use this style and legend: green rounded box for START / END, pink parallelogram for an action, blue diamond for a decision, green "Yes" arrows, red "No" arrows, and a "SEE NOTE nn" under every step. Keep it top to bottom.

Naming rules:
- Every action step starts with who does it: **Technician:**, **Technician and Customer:** or **Staff:**.
- This chart shows the work done by Redmen staff only. Do not add any automated step, system step or software helper.
- Simpro is where the visit's statuses, work note, photos and signatures are recorded.

Steps (number them exactly like this):

1. START: Technician Arrives On Site
   - NOTE 01: This is where the OSA site visit notice chart ends.
2. Technician: Sets "Onsite" in Simpro
   - NOTE 02: The time is logged in Simpro.
3. Technician: Carries Out the Work on Site
   - NOTE 03: The test, the service or the repair the job was booked for.
4. Decision: Is This a Test Job? (Monthly, 6 Months or Annual)
   - NOTE 04: A monthly, 6-month or annual test, for example the AS 1851 test of the fire detection or sprinkler system.
   - Yes: go to 5. No: go to 7.
5. Technician: Fills In the Test Book on Site
   - NOTE 05: The test book stays on site.
6. Technician: Photographs the Test Sheet and Attaches It to the Job in Simpro
   - NOTE 06: The photo on the job is the office's copy of the test sheet. Then go to 7.
7. Technician: Writes the Work Note with Photos
   - NOTE 07: What was done, what was fixed and anything left to do, with photos.
8. Decision: Were Any Defects Found?
   - NOTE 08: A defect found on the visit, for example a failed test or a faulty part.
   - Yes: go to 9. No: go to 10.
9. Technician: Creates a DARN
   - NOTE 09: The DARN passes to COPS, and the client may receive a repair quote from the sales team. Then go to 10.
10. Technician and Customer: Sign on the Technician's Device
    - NOTE 10: Both signatures are recorded in Simpro.
11. Technician: Sets "Completed" in Simpro
    - NOTE 11: The time is logged in Simpro. A technician who leaves early also presses Completed and tells the OSA.
12. Decision: Does the Site Ask for the Test Sheet?
    - NOTE 12: Some sites, for example aged care facilities, ask for the test sheet. About 20 sites a month for the monthly tests (a partial figure, a benchmark only).
    - Yes: go to 14. No: go to 13.
13. END: No Report Sent to the Client
    - NOTE 13: The client receives the invoice from another department.
14. Staff: Prepares an Email with the Test Sheet Signed by the Technician
    - NOTE 14: The technician fills in and signs the test sheet. There is no template for what goes to the client: it is an ordinary email with the test sheet.
15. Staff: Sends the Test Sheet to the Client
    - NOTE 15: The invoice still comes from another department.
16. END: Client Receives the Test Sheet
    - NOTE 16: The visit is closed for the service report.

Layout hints:
- Keep 1 to 8, 10 to 12 and 14 to 16 on one main line.
- Run the red "No" arrow from 4 down the right side into step 7.
- Put 9 to the right of 8; its arrow runs down and back into step 10.
- Put END 13 to the right of 12.
