# 0001: Rules first, models only where wording needs them

## Context
The Hub asks for fast, predictable agents. Visit watch and Field notes only read records and compare them. A visit
notice follows a fixed template by job type. Only turning a technician's raw work note into client wording needs
language skill.

## Decision
Visit watch and Field notes are plain code with no model. A visit notice is a template by job type and reaches
staff with no model call. The model is used when staff press "Needs changes" and to word the work note for the
report. A fixed checklist always overrides the model.

## Consequences
- Most cards appear quickly and the same input always gives the same output.
- Tests do not need a model; the few that do are marked `live` and skipped by default.
- Working rules live in one versioned file, so Redmen can change them without code changes.
