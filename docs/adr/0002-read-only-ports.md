# 0002: Data comes through read-only ports

## Context
Redmen Ops needs job data from Simpro and test forms from Redadair Forms. Neither system may be changed by us.
Phase 1 has no access to the real systems, so it uses made-up records in the same shapes.

## Decision
All data is read through two ports with read methods only (`SimproReader`, `FormsReader`). The real transport
accepts GET only, routes and columns are on an allow-list, and made-up records keep Simpro's field names and value
lists. Phase 2 swaps in the real readers without touching the crews.

## Consequences
- Nothing can write, update or delete in Simpro or Redadair Forms, and this is enforced in code, not in prompts.
- The crews do not know whether the records are made up or real.
- A new data need means a new read method and a new allow-list entry, reviewed on purpose.
