# 0003: Phase 1 sends nothing

## Context
The first rule (1 Dec) sent every email to one test mailbox. Drafts already reach staff as cards in the Hub, and
staff approve and send every email by hand. A sending path, even a restricted one, is a risk with no benefit yet.

## Decision
Phase 1 contains no sending code: no SMTP, Gmail, SMS or webhook-out. The Captain is created with no write
actions and no card button carries an approve action. Drafts are files attached to Hub cards. No client email
address or phone number appears on a card, in a draft or in a log line.

## Consequences
- A wrong email cannot reach a client from this service.
- Source checks fail the build if a sending library is imported.
- Phase 2 adds the Hub's real emailing, after a person confirms, in its own plan.
