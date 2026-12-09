# FlowNote prompt: Site Notice Operation (version 2, 10 Dec 2026)

Paste everything below the line into FlowNote.

---

Redraw the "SITE NOTICE OPERATION" flowchart (Current Workflow Chart as of December 2026, Designed By: Fernando Ordiales). Keep the same style, legend and colours: green rounded box for START / END, pink parallelogram for an action, blue diamond for a decision, green "Yes" arrows, red "No" arrows, a "SEE NOTE nn" under every step, and the "CHOOSE FLOW" link on the END step pointing to the service report chart. The chart will be long and have many lines; that is expected. Keep it top to bottom.

Naming rules:
- Never write "Agent". Every automated step names who does it: **Redmen Ops (Captain)** or one of its crews: **Scheduling Crew**, **Client Notice Crew**, **Visit Watch Crew**. Write the step as "<Crew name>: <what it does>".
- Steps done by staff say **"Staff (Human in the Loop):"** so it is clear a person decides there.
- Steps done by the technician or the OSA keep "Technician or OSA:".
- The crews only draft, pick or check. They never send an email and never write in Simpro. Staff book in Simpro and send every email.

Steps (number them exactly like this):

1. START
2. Redmen Ops (Captain): Receives the New Job and Hands It to the Scheduling Crew
   - NOTE 02: A new job reaches Redmen Ops when it is created in Simpro (or when staff give Redmen Ops the job number). Redmen Ops passes it to the Scheduling Crew.
3. Scheduling Crew: Picks a Technician and a Day for the Job
   - NOTE 03: The crew picks one technician and one day, then runs four checks on that pick, one after the other (steps 4 to 7).
4. Decision: Check 1 of 4: Is the Technician Available on That Day?
   - NOTE 04: Not on leave, not off sick, and not already fully booked that day.
   - Yes: go to 5. No: go to 9.
5. Decision: Check 2 of 4: Does the Technician Have the Skills for This Kind of Job?
   - NOTE 05: The kind of job (for example sprinkler testing, detection testing, repairs) matches the technician's skills.
   - Yes: go to 6. No: go to 9.
6. Decision: Check 3 of 4: Are the Tools and Gear for the Job Available on That Day?
   - NOTE 06: The equipment the job needs is free and can be secured for that day.
   - Yes: go to 7. No: go to 9.
7. Decision: Check 4 of 4: Does the Technician Hold the Certificate and Licence the Job Needs?
   - NOTE 07: Any certificate, licence or site induction the job requires is current.
   - Yes: go to 8. No: go to 9.
8. Staff (Human in the Loop): Confirm the Pick and Book the Job in Simpro
   - NOTE 08: All four checks were met. Staff review the Scheduling Crew's pick and, if they agree, book the technician and day in Simpro. Then go to 10.
9. Staff (Human in the Loop): Schedule the Job Manually
   - NOTE 09: At least one check was not met, so the crew does not pick. A staff member chooses the technician and the day themselves and books it in Simpro. Then go to 10.
10. Decision: Does the Client Want Notices?
    - NOTE 10: Some clients asked not to receive notices.
    - Yes: go to 11. No: go to 21 (no notice email).
11. Decision: Is the Visit More Than 4 Weeks Away?
    - NOTE 11: Counted in calendar days from today to the visit day.
    - Yes: go to 12. No: go to 13.
12. Client Notice Crew: Waits Until the Visit Is 4 Weeks Away
    - NOTE 12: Nothing is drafted yet. On the day the visit is 4 weeks away, go to 14.
13. Decision: Is the Visit 2 to 4 Weeks Away?
    - NOTE 13: The normal notice window: between 14 and 28 days before the visit.
    - Yes: go to 14. No (less than 2 weeks away): go to 16.
14. Client Notice Crew: Drafts the Notice (2 to 4 Weeks Before the Visit)
    - NOTE 14: The notice names the date and the technician; no time is given.
15. Staff (Human in the Loop): Approve and Send the Notice
    - NOTE 15: Staff read the draft and send it to the client by email. Then go to 21.
16. Decision: Is There Time to Send the Notice 2 Days After the Job Came In?
    - NOTE 16: The job came in too late for the 2 to 4 week window. The notice can still go out 2 days after the job came in, if that day is before the visit day.
    - Yes: go to 17. No: go to 19.
17. Client Notice Crew: Waits 2 Days After the Job Came In, Then Drafts the Notice
    - NOTE 17: The draft appears on the second day after the job came in.
18. Staff (Human in the Loop): Approve and Send the Notice
    - NOTE 18: Staff read the draft and send it to the client by email. Then go to 21.
19. Client Notice Crew: Checks the Job Notes for a Call Request
    - NOTE 19: Too late for any notice email. The crew looks in the job notes for how the client wants to be contacted (for example "call 30 minutes before") and tells staff.
20. Technician or OSA: Call the Client Before Going
    - NOTE 20: The technician calls the client before setting off, or asks the OSA to call. Then go to 21.
21. Carry On Until the Technician Sets Off
    - NOTE 21: All paths join here.
22. Visit Watch Crew: Sees the Technician Set "Travelling" in Simpro
    - NOTE 22: The crew watches the job's mobile status.
23. Client Notice Crew: Drafts the "On the Way" Email
    - NOTE 23: Drafted once per visit, however many times "Travelling" is set.
24. Staff (Human in the Loop): Approve and Send the "On the Way" Email
25. END: Visit Carries On
    - NOTE 25: CHOOSE FLOW link to the service report chart.

Layout hints:
- Put the four checks (4 to 7) in one vertical column on the right with green "Yes" arrows going down; run every red "No" arrow from 4, 5, 6 and 7 to the left into step 9.
- Steps 8 and 9 both join into decision 10.
- Lay out the three notice paths side by side: 2 to 4 weeks (right: 11, 12, 13, 14, 15), 2 days after the job came in (middle: 16, 17, 18), call before going (left: 19, 20). The "No notices" red arrow from 10 runs down the far left. All four paths join at 21.
