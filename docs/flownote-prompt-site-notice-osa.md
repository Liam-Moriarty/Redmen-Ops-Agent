# FlowNote prompt: Site Notice, OSA workflow (version 1, 10 Dec 2026)

The ordinary OSA workflow for site notices, to be checked by Brett. It is done by staff only and mentions no automation.
Paste everything below the line into FlowNote.

---

Draw a new flowchart titled "SITE NOTICE" (subtitle: "OSA Workflow Chart as of December 2026", Designed By: Fernando Ordiales). Use this style and legend: green rounded box for START / END, pink parallelogram for an action, blue diamond for a decision, green "Yes" arrows, red "No" arrows, and a "SEE NOTE nn" under every step. Keep it top to bottom.

Naming rules:
- Every action step starts with who does it: **OSA:**, **Technician:** or **Technician or OSA:**.
- This chart shows the work done by Redmen staff only. Do not add any automated step, system step or software helper.
- Simpro is where jobs are booked, locked and updated. Notices go to the client by email.

Steps (number them exactly like this):

1. START
2. OSA: Receives the New Job and Its Job Number
   - NOTE 02: The client accepted the quote, and COPS converted the quote to a job in Simpro. The OSA now has the job number.
3. OSA: Picks a Technician and a Day for the Job
   - NOTE 03: The OSA checks the available schedule and picks one technician and one day. The OSA then checks that pick in four steps (4 to 7).
4. Decision: Is the Technician Available on That Day?
   - NOTE 04: Not on leave, not off sick, and not already fully booked that day.
   - Yes: go to 5. No: go back to 3.
5. Decision: Does the Technician Have the Skills for This Kind of Job?
   - NOTE 05: The kind of job (for example sprinkler testing, detection testing, repairs) matches the technician's skills.
   - Yes: go to 6. No: go back to 3.
6. Decision: Are the Tools and Gear for the Job Available on That Day?
   - NOTE 06: The equipment the job needs is free and can be secured for that day.
   - Yes: go to 7. No: go back to 3.
7. Decision: Does the Technician Hold the Certificate and Licence the Job Needs?
   - NOTE 07: Any certificate, licence or site induction the job requires is current.
   - Yes: go to 8. No: go back to 3.
8. OSA: Books the Technician and the Day in Simpro
   - NOTE 08: All four checks are met. The booking becomes final once the job is locked (step 17).
9. Decision: Does the Client Want Notices?
   - NOTE 09: Some clients asked not to receive notices.
   - Yes: go to 10. No: go to 18 (no notice email).
10. Decision: Is the Visit More Than 4 Weeks Away?
    - NOTE 10: Counted in calendar days from today to the visit day.
    - Yes: go to 11. No: go to 12.
11. OSA: Waits Until the Visit Is 4 Weeks Away
    - NOTE 11: No notice is sent yet. When the visit is 4 weeks away, go to 13.
12. Decision: Is the Visit 2 to 4 Weeks Away?
    - NOTE 12: The normal notice window: between 14 and 28 days before the visit.
    - Yes: go to 13. No (less than 2 weeks away): go to 14.
13. OSA: Sends the Notice to the Client by Email (2 to 4 Weeks Before the Visit)
    - NOTE 13: The notice names the visit date and the technician. Then go to 16.
14. Decision: Is There Time to Send the Notice 2 Days After the Job Came In?
    - NOTE 14: The job came in too late for the 2 to 4 week window. The notice can still go out 2 days after the OSA got the job, if that day is before the visit day.
    - Yes: go to 15. No: go to 19 (no notice email; the client is called before the visit).
15. OSA: Sends the Notice to the Client by Email (2 Days After the Job Came In)
    - NOTE 15: Same notice as step 13. Then go to 16.
16. Decision: Did the Client Approve the Visit?
    - NOTE 16: The client replies to the notice to approve the visit.
    - Yes: go to 17. No reply: go to 17 as well (the visit still goes ahead, because the work was already approved at the sales stage).
17. OSA: Locks the Job in Simpro and Adds the Site Details
    - NOTE 17: The booking is now final. The OSA adds the parking, access instructions and material location to the job. Then go to 18.
18. Decision: Has the Client Asked for a Call Before the Visit?
    - NOTE 18: The request is noted in the job scope (for example "call me 30 minutes before you set off").
    - Yes: go to 19. No: go to 20.
19. Technician or OSA: Calls the Client Before Going
    - NOTE 19: The technician calls the client before setting off, or asks the OSA to call for them. Then go to 20.
20. Technician: Sets "Travelling" in Simpro
    - NOTE 20: The time is logged in Simpro.
21. END: Technician Arrives On Site
    - NOTE 21: The technician sets "Onsite" in Simpro and the visit carries on.

Layout hints:
- Put the four checks (4 to 7) in one vertical column with green "Yes" arrows going down; run every red "No" arrow from 4, 5, 6 and 7 back up into step 3 along the left side.
- Lay out the two notice paths side by side: 2 to 4 weeks (left: 10, 11, 12, 13) and 2 days after the job came in (right: 14, 15). Both join at decision 16.
- The "No notices" red arrow from 9 runs down the far left into decision 18.
- The red "No" arrow from 14 runs down the far right into step 19.
