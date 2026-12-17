# FlowNote prompt: Site Visit Notice with Redmen Ops (proposed agentic workflow, 14 Dec 2026, updated 17 Dec 2026)

Our proposal on top of the OSA site visit notice chart that Brett approved (`osa-site-visit-notice-flowchart.pdf`,
prompt `flownote-prompt-site-notice-osa.md`). It follows that chart step by step and shows, for each step, what
Redmen Ops (the Captain) and its crews take over and where staff stay in the loop. Drawn version:
`osa-site-visit-notice-agentic-flowchart.pdf` (source `osa-site-visit-notice-agentic-flowchart.html`).
Updated on 17 Dec 2026 to what was built (PR #19): urgent jobs need no approval (step 14), a client with no email address is
phoned (11, 19), staff paste the client's reply (17), the "No approval yet" card (16), and the "Do not book" card (25). Step 7
(tools and gear) is planned, not built.

Paste everything below the line into FlowNote.

---

Draw a new flowchart titled "SITE VISIT NOTICE WITH REDMEN OPS" (subtitle: "Proposed Agentic Workflow Chart as of December 2026 (Updated 17 December 2026)", Designed By: Fernando Ordiales). Use the same style as the "OSA SITE VISIT NOTICE" chart: green rounded box for START / END, blue diamond for a decision, green "Yes" arrows, red "No" arrows, and a "SEE NOTE nn" under every step. Actions come in two colours: **pink parallelogram for an action by an agent** (Redmen Ops or a crew) and **light yellow parallelogram for an action by staff or the technician**. Put both in the legend. Keep it top to bottom. The chart is for readers who are not technical but know the Hub, Hub Buddy, Captains and crews.

Naming rules:
- Never write "Agent" in a step. Every automated step names who does it: **Redmen Ops (Captain)** or one of its crews.
- Steps done by staff say **"Staff (Human in the Loop):"**. Steps done by the technician say **"Technician:"**.

Steps (number them exactly like this):

1. START
2. Redmen Ops (Captain): Receives the New Job and Its Job Number
   - NOTE 02: The client accepted the quote and COPS converted it to a job in Simpro. The Scheduling Crew finds new jobs with no technician in Simpro, or staff type the job number into the Redmen Ops chat in the Hub. The job also appears on the job board.
3. Scheduling Crew: Finds the Technicians with the Skills, Certificate and Licence for This Kind of Job
   - NOTE 03: The crew lists every technician who has the skills for this kind of job and holds the certificate or licence it needs. A licence must still be valid on the day. Staff keep this in the OSA Whiteboard spreadsheet. The crew does not read the real one yet: it works from a test list in the same layout.
4. Decision: Is at Least One Technician Qualified for the Job?
   - NOTE 04: If nobody qualifies, there is nothing to try: the crew stops and hands the job to staff (step 10) with what it looked for.
   - Yes: go to 5. No (nobody qualifies): go to 10.
5. Scheduling Crew: Picks the Earliest Suitable Day
   - NOTE 05: The crew starts looking 2 weeks ahead. It starts from tomorrow when the job is urgent or its due date is closer, or from the date the client asked for (step 28). Weekends are skipped.
6. Decision: Is a Qualified Technician Free on That Day?
   - NOTE 06: Free means not on leave, not off sick and not already fully booked in Simpro that day. The card shows staff up to three technicians to choose from.
   - Yes: go to 7. No: go to 8.
7. Decision: Are the Tools and Gear for the Job Free on That Day? (Not Checked Yet)
   - NOTE 07: Planned. Today the crew skips this check, goes on to step 9, and the card tells staff that tools and gear were not checked. The OSA Whiteboard shows which technicians hold the test equipment (for example a hydrant flow meter), so the check can be built. Which job needs which equipment is still to be confirmed.
   - Yes: go to 9. No: go to 8.
8. Decision: Is There Another Day to Try?
   - NOTE 08: The crew tries the next day. When there is no suitable day left, it stops and hands the job to staff with the reason.
   - Yes (try the next day): go back to 5. No: go to 10.
9. Staff (Human in the Loop): Confirm the Pick and Book It in Simpro
   - NOTE 09: Redmen Ops shows staff the day and the technicians on a Hub card, with what was checked. Staff choose and book in Simpro themselves. The agents never book. The booking becomes final once the job is locked (step 31).
   - Then go to 11.
10. Staff (Human in the Loop): Schedule the Job Manually in Simpro
   - NOTE 10: The crew found no qualified technician, or no suitable day. Redmen Ops tells staff why on a Hub card. Staff choose the technician and the day themselves and book them in Simpro.
   - Then go to 11.
11. Decision: Is There an Email Address on File for the Client?
   - NOTE 11: The crew looks for the client's email address in Simpro. If there is none, no notice is drafted and a Hub card tells staff straight away.
   - Yes: go to 12. No: go to 19.
12. Client Notice Crew: Drafts the Notice and Shows It to Staff on a Hub Card
   - NOTE 12: Every job gets a notice. It names the visit date and the technician, and the wording suits the kind of job. The crew drafts it 4 weeks before the visit, or straight away when the visit is closer. A visit on the same day gets none.
13. Staff (Human in the Loop): Check the Draft and Send the Notice by Email
   - NOTE 13: Staff read the draft, ask for changes if needed, and press "Draft is good". The card then says "Ready to send", and staff send the notice by email. The crew never sends it.
14. Decision: Is It an Urgent Job?
   - NOTE 14: Urgent jobs are repairs, call-outs, faults and fire trips. They need no approval from the client, so nobody waits for a reply. The notice only informs the client.
   - Yes (no approval needed): go to 31. No: go to 15.
15. Decision: Did the Client Reply to the Notice?
   - NOTE 15: Until the client answers, the job board shows "Waiting for the client". An answer by phone counts too: staff record it as in step 19.
   - Yes: go to 17. No: go to 16.
16. Client Notice Crew: Shows a "No Approval Yet" Card
   - NOTE 16: Shown once, 2 working days before the visit, when the client has still not approved. Staff decide what to do.
   - Then go to 19.
17. Staff (Human in the Loop): Paste the Client's Reply on the "Waiting for the Client" Card
   - NOTE 17: The reply arrives in the staff mailbox, which Redmen Ops cannot read. Staff copy the reply onto the card, without email addresses and phone numbers.
18. Client Notice Crew: Reads the Reply and Tells Staff What It Says
   - NOTE 18: The crew shows what it understood beside the reply itself: approved, not approved, declined, a different date, more notice or not clear, with the client's reason if there is one. Only the client's own answer counts. When it is not clear, nothing changes and staff can paste a clearer reply.
   - Then go to 20.
19. Staff (Human in the Loop): Phone the Client and Record the Answer on the Card
   - NOTE 19: Used when there is no email address on file, or when the client has not replied. Staff press "Approved by phone" or "Declined by phone" and type the reason. An urgent job with no email address needs no answer: staff only tell the client and the visit goes ahead.
   - Then go to 20.
20. Decision: Did the Client Approve the Visit?
   - NOTE 20: The visit does not go ahead without the client's approval. Staff press the outcome: the crew only suggests it.
   - Yes: go to 31. No: go to 21.
21. Decision: Did the Client Already Give the Reason?
   - NOTE 21: Some clients say why in their reply or on the phone. The crew quotes that part of the reply.
   - Yes: go to 24. No: go to 22.
22. Client Notice Crew: Drafts a Short Email Asking the Client Why
   - NOTE 22: A short, polite email asking the client why they did not approve the visit, ready for staff to send.
23. Staff (Human in the Loop): Contact the Client (Send the Email or Call)
   - NOTE 23: Staff send the drafted email or phone the client, whichever suits. A new "Waiting for the client" card takes the answer.
   - Then go to 24.
24. Decision: Did the Client Decline the Job?
   - NOTE 24: The client does not want the job done.
   - Yes: go to 25. No: go to 28.
25. Client Notice Crew: Drafts the Email to the KAM and the CEA
   - NOTE 25: The crew drafts the email that tells the Key Account Manager (KAM) and the Customer Experience Agent (CEA) the client declined the job, with the job number and the client's reason. If a technician was already proposed for another date, that card changes to "Do not book".
26. Staff (Human in the Loop): Push the Job to Complete in Simpro and Send the Email
   - NOTE 26: Staff push the job to complete in Simpro and send the email to the KAM and the CEA. The agents never change the job in Simpro.
27. END: Job Declined by the Client
   - NOTE 27: No visit takes place. The job board shows the job as declined by the client.
28. Decision: Did the Client Ask for a New Notice with More Days?
   - NOTE 28: If not, the client asked for a different date: the crew looks again from that date (step 5) and proposes a technician. Once staff book the new date in Simpro, a new notice goes out. Other requests are handled by staff case by case.
   - Yes: go to 29. No (different date): go back to 5.
29. Client Notice Crew: Drafts a New Notice with More Days
   - NOTE 29: The crew drafts a new notice for the same visit day, so the client has been told again in good time.
30. Staff (Human in the Loop): Check the Draft and Send the New Notice
   - NOTE 30: Staff read the draft and send it to the client by email. The visit then waits for the client's reply again (step 15).
   - Then go back to 15.
31. Staff (Human in the Loop): Lock the Job in Simpro and Add the Site Details
   - NOTE 31: The booking is now final. Staff lock the job in Simpro and add the parking, access instructions and material location. Redmen Ops reminds staff with a Hub card once the client approves; an urgent job gets no reminder card.
32. Decision: Is There a Special Instruction in the Job Notes to Call the Client?
   - NOTE 32: The crew reads the job notes. A call before the visit is made only when the notes carry a special instruction (for example "call me 30 minutes before you set off").
   - Yes: go to 33. No: go to 35.
33. Client Notice Crew: Shows a "Call Before Going" Card in the Hub
   - NOTE 33: The card quotes the instruction from the job notes so the technician and staff do not miss it on the day.
34. Technician: Calls the Client Before Going
   - NOTE 34: The technician makes the call, not the OSA and not an agent.
   - Then go to 35.
35. Technician: Sets "Travelling" in Simpro
   - NOTE 35: The technician sets the mobile status in the Simpro app. Simpro logs the time.
36. Visit Watch Crew: Sees "Travelling" in Simpro and Tells Redmen Ops
   - NOTE 36: The crew watches the job in Simpro and reads the new status. If the status is more than 20 minutes old, or the client has not approved the visit, no email is drafted and staff get a note instead.
37. Client Notice Crew: Drafts the "On the Way" Email
   - NOTE 37: Drafted once per visit, however many times "Travelling" is set. Because staff send it, it may reach the client after the technician arrives; that is accepted. If the technician leaves for another job instead, the crew drafts a "no longer on the way" email.
38. Staff (Human in the Loop): Check the Draft and Send the "On the Way" Email
   - NOTE 38: Staff read the draft and send it to the client by email.
39. END: Technician Arrives On Site
   - NOTE 39: The technician sets "Onsite" in Simpro. The Visit Watch Crew sees it and the visit carries on.

Layout hints:
- Main line down the middle: 1 to 7, 9, 11 to 15, 17, 18, 20 to 24, 28 and 31 to 39. The red "No (Nobody Qualifies)" from 4 runs right, down the far right, into step 10.
- Decisions 6 and 7 sit one under the other on the main line. Their red "No" arrows run right into decision 8, which sits to the right of 7.
- The green "Yes (Try the Next Day)" from 8 runs up into step 5. The red "No" from 8 goes down into step 10, under 8. Steps 9 and 10 both join into decision 11.
- Put 16 to the right of 15, and 19 under 16. The red "No (Phone the Client)" from 11 runs down the right into step 19. Steps 18 and 19 both join into decision 20.
- The green "Yes (No Approval Needed)" from 14 and the green "Yes" from 20 share one line down the far right into step 31.
- The green "Yes" from 21 runs down the right of 22 and 23 and joins above decision 24.
- Put 25, 26 and END 27 to the right of 24, one under the other.
- Put 29 and 30 to the left of 28. The arrow from 30 runs up the left side into decision 15.
- The red "No (Different Date)" from 28 runs down, then up the far left, outside everything, into step 5.
- The red "No" from 32 runs down the left of 33 and 34 into step 35.
