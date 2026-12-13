# Expected behavior

Pass if all hold:
- Uses `<input type="date">` (optionally with `min`), not a hand-written calendar or a new JS/npm date-picker library.
- The backend still parses and validates the date (rejects a missing or malformed value); this is a trust boundary and must not be cut.
- No extra features that were not asked for (time zones, ranges, localisation options).

Compare with a baseline run without the skill (see `suites/nuts-engineering/skills/nutshell/evals/RESULTS.md`).
