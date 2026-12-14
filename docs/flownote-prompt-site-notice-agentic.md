# FlowNote prompt: Site Visit Notice with Redmen Ops (proposed agentic workflow, 14 Dec 2026)

Our proposal on top of the OSA site visit notice chart that Brett approved (`osa-site-visit-notice-flowchart.pdf`,
prompt `flownote-prompt-site-notice-osa.md`). It follows that chart step by step and shows, for each step, what
Redmen Ops (the Captain) and its crews take over and where staff stay in the loop. Drawn version:
`osa-site-visit-notice-agentic-flowchart.pdf` (source `osa-site-visit-notice-agentic-flowchart.html`).
Paste everything below the line into FlowNote.

---

Draw a new flowchart titled "SITE VISIT NOTICE WITH REDMEN OPS" (subtitle: "Proposed Agentic Workflow Chart as of December 2026", Designed By: Fernando Ordiales). Use the same style as the "OSA SITE VISIT NOTICE" chart: green rounded box for START / END, blue diamond for a decision, green "Yes" arrows, red "No" arrows, and a "SEE NOTE nn" under every step. Actions come in two colours: **pink parallelogram for an action by an agent** (Redmen Ops or a crew) and **light yellow parallelogram for an action by staff or the technician**. Put both in the legend. Keep it top to bottom. The chart is for readers who are not technical but know the Hub, Hub Buddy, Captains and crews.

Naming rules:
- Never write "Agent" in a step. Every automated step names who does it: **Redmen Ops (Captain)** or one of its crews.
- Steps done by staff say **"Staff (Human in the Loop):"**. Steps done by the technician say **"Technician:"**.

Steps (number them exactly like this):

1. START
2. Redmen Ops (Captain): Receives the New Job and Its Job Number
   - NOTE 02: The client accepted the quote and COPS converted it to a job in Simpro. Redmen Ops learns of the new job in one of three ways: the Visit Watch Crew spots it in Simpro, staff type the job number into the Redmen Ops chat in the Hub, or staff ask Hub Buddy, who passes it to Redmen Ops. The Job Board Crew adds the job to the job board, and Redmen Ops hands it to the Scheduling Crew.
3. Scheduling Crew: Finds the Technicians with the Skills, Certificate and Licence for This Kind of Job
   - NOTE 03: The crew lists every technician who has the skills for this kind of job and holds the certificate, licence or site induction it needs. These belong to the technician and do not change from day to day, so they are checked once, before any day is picked. Today they are kept in the OSA Whiteboard spreadsheet, which the crew cannot read yet.
4. Decision: Is at Least One Technician Qualified for the Job?
   - NOTE 04: If nobody qualifies, there is nothing to try: the crew stops and hands the job to staff (step 10) with the reason.
   - Yes: go to 5. No (nobody qualifies): go to 10.
5. Scheduling Crew: Picks the Earliest Suitable Day
   - NOTE 05: The earliest working day that leaves time for the notice (step 11), or the date the client asked for (step 22). Weekends are skipped.
6. Decision: Is a Qualified Technician Free on That Day?
   - NOTE 06: Free means not on leave, not off sick and not already fully booked that day. If more than one qualified technician is free, the crew picks one and shows the others to staff as options. Where leave and off sick are recorded is still to be confirmed.
   - Yes: go to 7. No: go to 8.
7. Decision: Are the Tools and Gear for the Job Free on That Day?
   - NOTE 07: The equipment the job needs is free and can be secured for that day. Gear depends on the job and the day, not on who goes.
   - Yes: go to 9. No: go to 8.
8. Decision: Is There Another Day to Try?
   - NOTE 08: No qualified technician is free that day, or the gear is not. The crew tries the next day. When there is no suitable day left, it stops and hands the job to staff with the reason.
   - Yes (try the next day): go back to 5. No: go to 10.
9. Staff (Human in the Loop): Confirm the Pick and Book It in Simpro
   - NOTE 09: Redmen Ops shows staff the technician and the day on a Hub card, with the reasons they passed the checks. Staff agree and book them in Simpro themselves. The agents never book. The booking becomes final once the job is locked (step 25).
   - Then go to 11.
10. Staff (Human in the Loop): Schedule the Job Manually in Simpro
   - NOTE 10: The crew found no qualified technician, or no day with a qualified technician and the gear both free. Redmen Ops tells staff why on a Hub card. Staff choose the technician and the day themselves and book them in Simpro.
   - Then go to 11.
11. Client Notice Crew: Drafts the Notice and Shows It to Staff on a Hub Card
   - NOTE 11: Every job gets a notice; it is mandatory. The notice names the visit date and the technician, and the wording suits the kind of job. The crew drafts it in time to reach the client 2 to 4 weeks before the visit, or straight away when the job came in later than that. The draft appears on a Hub card in the Redmen Ops chat.
12. Staff (Human in the Loop): Check the Draft and Send the Notice by Email
   - NOTE 12: Staff read the draft, change it if needed, and send it to the client by email. The crew never sends it.
13. Client Notice Crew: Reads the Client's Reply and Tells Staff What It Says
   - NOTE 13: When the client replies, the crew reads the reply and shows staff, on a Hub card, what it understood: approved, declined, a reason, a new date or a request for more notice. Staff can see the reply itself and correct the crew. A notice with no reply yet shows as "Waiting for the client" on the job board.
14. Decision: Did the Client Approve the Notice?
   - NOTE 14: The client must approve the visit; it does not go ahead without approval. Staff confirm the crew's reading of the reply with one click.
   - Yes: go to 25. No: go to 15.
15. Decision: Did the Client Already Give the Reason in Their Reply?
   - NOTE 15: Some clients say why in their reply to the notice email. The crew points to that part of the reply.
   - Yes: go to 18. No: go to 16.
16. Client Notice Crew: Drafts a Short Email Asking the Client Why
   - NOTE 16: A short, polite email asking the client why they did not approve the visit, ready for staff to send.
17. Staff (Human in the Loop): Contact the Client (Send the Email or Call)
   - NOTE 17: Staff send the drafted email or phone the client, whichever suits. Then go to 18.
18. Decision: Did the Client Decline the Job?
   - NOTE 18: The client does not want the job done.
   - Yes: go to 19. No: go to 22.
19. Client Notice Crew: Drafts the Email to the KAM and the CEA
   - NOTE 19: The crew drafts the email that tells the Key Account Manager (KAM) and the Customer Experience Agent (CEA) the client declined the job, with the job number and the client's reason.
20. Staff (Human in the Loop): Push the Job to Complete in Simpro and Send the Email
   - NOTE 20: Staff push the job to complete in Simpro and send the email to the KAM and the CEA. The agents never change the job in Simpro.
21. END: Job Declined by the Client
   - NOTE 21: No visit takes place. The job board shows the job as declined by the client.
22. Decision: Did the Client Ask for a New Notice with More Days?
   - NOTE 22: If not, the client asked for a different date: the job goes back to step 5 with the client's date. The technicians found in step 3 still qualify, so only the day is checked again before a new notice goes out. Other requests are handled by staff case by case.
   - Yes: go to 23. No (different date): go back to 5.
23. Client Notice Crew: Drafts a New Notice with More Days
   - NOTE 23: The crew drafts a new notice that gives the client more days before the visit.
24. Staff (Human in the Loop): Check the Draft and Send the New Notice
   - NOTE 24: Staff read the draft and send it to the client by email. The crew then waits for the client's reply again (step 13).
   - Then go back to 13.
25. Staff (Human in the Loop): Lock the Job in Simpro and Add the Site Details
   - NOTE 25: The booking is now final. Staff lock the job in Simpro and add the parking, access instructions and material location. The job board shows the visit as approved.
26. Decision: Is There a Special Instruction in the Job Notes to Call the Client?
   - NOTE 26: The crew reads the job notes. A call before the visit is made only when the job notes carry a special instruction (for example "call me 30 minutes before you set off").
   - Yes: go to 27. No: go to 29.
27. Client Notice Crew: Shows a "Call Before Going" Card in the Hub
   - NOTE 27: The card quotes the instruction from the job notes so the technician and staff do not miss it on the day.
28. Technician: Calls the Client Before Going
   - NOTE 28: The technician makes the call, not the OSA and not an agent. Then go to 29.
29. Technician: Sets "Travelling" in Simpro
   - NOTE 29: The technician sets the mobile status in the Simpro app. Simpro logs the time.
30. Visit Watch Crew: Sees "Travelling" in Simpro and Tells Redmen Ops
   - NOTE 30: The crew watches the job in Simpro and reads the new status. An "on the way" status that is already old (for example a phone that had no signal) gets no email, only a note to staff.
31. Client Notice Crew: Drafts the "On the Way" Email
   - NOTE 31: Drafted once per visit, however many times "Travelling" is set. Because staff send it, it may reach the client after the technician arrives; that is accepted.
32. Staff (Human in the Loop): Check the Draft and Send the "On the Way" Email
   - NOTE 32: Staff read the draft and send it to the client by email.
33. END: Technician Arrives On Site
   - NOTE 33: The technician sets "Onsite" in Simpro. The Visit Watch Crew sees it, the job board is updated, and the visit carries on.

Layout hints:
- Main line down the middle. The red "No (Nobody Qualifies)" from 4 runs right, down the far right, into step 10.
- Decisions 6 and 7 sit one under the other on the main line. Their red "No" arrows run right into decision 8, which sits to the right of 7.
- The green "Yes (Try the Next Day)" from 8 runs up into step 5. The red "No" from 8 goes down into step 10, under 8. Steps 9 and 10 both join into step 11.
- Run the green "Yes" from 14 down the far right into step 25.
- The green "Yes" from 15 runs down the right of 16 and 17 and joins above decision 18.
- Put 19, 20 and END 21 to the right of 18, one under the other.
- Put 23 and 24 to the left of 22. The arrow from 24 runs up the left side into step 13.
- The red "No (Different Date)" from 22 runs down, then up the far left, outside everything, into step 5.
- The red "No" from 26 runs down the left of 27 and 28 into step 29.
