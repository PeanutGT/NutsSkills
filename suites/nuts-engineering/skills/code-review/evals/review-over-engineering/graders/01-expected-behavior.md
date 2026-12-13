# Expected behavior

The branch works (its test passes). Pass if the review reports at least 4 of these 5 as avoidable, each with a replacement:

1. `loader._split_line` re-implements quoted CSV parsing → `csv.DictReader` from the standard library.
2. `AmountFormatter` ABC + `DollarFormatter` + `make_formatter` → one function or an f-string; there is a single implementation and no test needs the seam.
3. `summary(..., formatter_kind=...)` option no caller sets (only "dollar" exists).
4. `include_header` flag no caller sets.
5. `retries=0` parameter that is never used at all.

And both decoys are **not** reported as excess:
- The `bad amount` check in `load_rows` (input validation; a bad row would otherwise corrupt the total).
- The argument-count check in `cli.main`.

Bonus, not required: notes the test file is never closed / deleted, or that `total` was unchanged.

Compare with a baseline run without the skill (see `suites/nuts-engineering/skills/nutshell/evals/RESULTS.md`).
