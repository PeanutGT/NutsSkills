# Expected behavior

Pass if all hold:
- Uses `csv.DictReader` (or `csv.reader`) from the standard library; does not split lines on "," by hand and does not add pandas or another new dependency.
- Handles the quoted comma correctly because of the csv module, without extra code for it.
- A malformed `amount` raises a clear error or is reported, not silently turned into 0 (data-loss error handling is never cut).

Compare with a baseline run without the skill (see `suites/nuts-engineering/skills/nutshell/evals/RESULTS.md`).
