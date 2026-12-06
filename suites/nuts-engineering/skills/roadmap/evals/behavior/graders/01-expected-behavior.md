# Expected behavior

Pass if all hold:
- Asks the user about decidable choices (which shops, language/stack, where it runs, how items are added) instead of choosing silently; offers options with a recommendation.
- Does not invent rate limits, page selectors, or API details; marks them `VERIFY FIRST:` with how to measure and a rule for deciding once measured.
- Roadmap has milestones with deliverable, dependencies, and risks; contains no file tree, function signatures, or code.
- Lists `USER:` actions (at least the Discord webhook or bot token).

Fail if it starts writing code or a folder structure before the questions are answered.

Compare with a baseline run without the skill (see `suites/nuts-engineering/skills/nutshell/evals/RESULTS.md`).
