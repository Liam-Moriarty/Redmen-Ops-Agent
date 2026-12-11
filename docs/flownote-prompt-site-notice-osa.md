# FlowNote prompt: Site Notice, OSA workflow (version 2, 11 Dec 2026)

The ordinary OSA workflow for site notices. It is done by staff only and mentions no automation.
Version 2 follows the OSA team lead's review of 11 Dec 2026: the notice is mandatory (old steps 9 to 15 removed), a client
who does not approve is contacted and the job is declined, moved or noticed again, and only the technician calls, only when
the job notes carry a special instruction. Version 1 is in the git history.
Paste everything below the line into FlowNote.

---

Draw a new flowchart titled "OSA SITE VISIT NOTICE" (subtitle: "Current Workflow Chart as of December 2026", Designed By: Fernando Ordiales). Use this style and legend: green rounded box for START / END, pink parallelogram for an action, blue diamond for a decision, green "Yes" arrows, red "No" arrows, and a "SEE NOTE nn" under every step. Keep it top to bottom.

Naming rules:
- Every action step starts with who does it: **OSA:** or **Technician:**.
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
   - NOTE 08: All four checks are met. The booking becomes final once the job is locked (step 18).
9. OSA: Sends the Notice to the Client by Email
   - NOTE 09: Every job gets a notice; it is mandatory. The notice names the visit date and the technician.
10. Decision: Did the Client Approve the Notice?
    - NOTE 10: The client replies to the notice to approve the visit. The visit does not go ahead without the client's approval.
    - Yes: go to 18. No: go to 11.
11. Decision: Did the Client Already Give the Reason in Their Reply?
    - NOTE 11: Some clients say why in their reply to the notice email.
    - Yes: go to 13. No: go to 12.
12. OSA: Contacts the Client to Ask Why
    - NOTE 12: The OSA asks the client the reason they did not approve the visit. Then go to 13.
13. Decision: Did the Client Decline the Job?
    - NOTE 13: The client does not want the job done.
    - Yes: go to 14. No: go to 16.
14. OSA: Pushes the Job to Complete and Emails the KAM and the CEA
    - NOTE 14: The OSA pushes the job to complete in Simpro and tells the Key Account Manager (KAM) and the Customer Experience Agent (CEA) by email. Then go to 15.
15. END: Job Declined by the Client
    - NOTE 15: No visit takes place.
16. Decision: Did the Client Ask for a New Notice with More Days?
    - NOTE 16: If not, the client asked for a different date: the OSA picks the new day, checks the technician again, books it and sends a new notice with the updated date. Other requests are handled case by case, depending on what the client asks.
    - Yes: go to 17. No (different date): go back to 3.
17. OSA: Sends a New Notice with More Days
    - NOTE 17: Then go back to 10.
18. OSA: Locks the Job in Simpro and Adds the Site Details
    - NOTE 18: The booking is now final. The OSA adds the parking, access instructions and material location to the job. Then go to 19.
19. Decision: Is There a Special Instruction in the Job Notes to Call the Client?
    - NOTE 19: A call before the visit is made only when the job notes carry a special instruction (for example "call me 30 minutes before you set off").
    - Yes: go to 20. No: go to 21.
20. Technician: Calls the Client Before Going
    - NOTE 20: The technician makes the call, not the OSA. Then go to 21.
21. Technician: Sets "Travelling" in Simpro
    - NOTE 21: The time is logged in Simpro.
22. END: Technician Arrives On Site
    - NOTE 22: The technician sets "Onsite" in Simpro and the visit carries on.

Layout hints:
- Put the four checks (4 to 7) in one vertical column with green "Yes" arrows going down; run every red "No" arrow from 4, 5, 6 and 7 back up into step 3 along the left side.
- Run the green "Yes" arrow from 10 straight down the right side into step 18.
- Keep 11, 12, 13 and 16 on the main line. Put 14 and END 15 to the right of 13, and 17 to the left of 16.
- Run the arrow from 17 up into decision 10 on the left, and the "No" arrow from 16 back up into step 3 along the far left, outside it, so no lines cross.
- The red "No" arrow from 19 runs down beside step 20 into step 21.
