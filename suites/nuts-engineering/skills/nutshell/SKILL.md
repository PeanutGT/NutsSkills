---
name: nutshell
description: "Use at the start of every software engineering task (building, fixing, reviewing, planning, refactoring, shipping), together with any more specific skill that applies: choosing debug, code-review or another skill never replaces it. Holds the always-on baseline rules and picks which engineering skill to load next."
license: Apache-2.0
metadata:
  version: "1.4.0"
  author: PeanutGT
  suite: nuts-engineering
  repository: https://github.com/PeanutGT/NutsSkills
---

# Nutshell — the nuts-engineering router

**Core rule:** When a skill in the table below matches the task, read it before you act: it is short, and it changes how you look at the problem.

## Baseline (always on)
1. **Think before coding.** Ask when the answer would change what gets built, or before a step that is hard to undo. Otherwise pick the sensible option, say which, and keep going.
2. **Simplest thing that works.** Build only what was asked. No speculative features, options, or abstractions. Check the ladder below before writing new code.
3. **Surgical changes.** Touch only what the task needs. Match the surrounding style. Mention unrelated problems instead of fixing them silently.
4. **Goal-driven.** Define what "done" looks like before starting, and never claim done without evidence (`verify`).

## Before writing new code
Stop at the first step that covers the need:
1. **Needed now?** If it is speculative, skip it and say so in one line.
2. **Standard library** of the language.
3. **Built-in platform feature**: an HTML input type, CSS, a database constraint, a framework feature.
4. **A dependency the project already has.** Do not add a new one for what a few lines can do.
5. **A line or two** in existing code.
6. Only then write new code: the smallest version that does the job.

**Never cut:** input validation at trust boundaries, error handling where a failure loses or corrupts data, security checks, accessibility.

A deliberate shortcut with a known limit gets a comment naming the limit and the way out: `# SHORTCUT: UTC only; switch to zoneinfo when users span time zones`.

**Strength** (the user switches it with one sentence; default is standard):
- *Relaxed* ("just build what I asked"): build it as asked, and name the simpler option in one line.
- *Standard*: follow the ladder.
- *Strict* ("as little code as possible"): ship the smallest version first, list what you left out, and ask whether the rest is needed.

## Which skill when

| Situation | Skill |
|---|---|
| Need to find where things live in an unfamiliar or large repo, or what a change could break | `repo-map` |
| New multi-phase project, or work split across sessions/threads/agents | `roadmap` |
| Request is vague, new feature idea, "I want to build X" | `clarify` |
| Requirements are clear, need acceptance criteria | `spec` |
| Work has more than ~3 steps or touches several files | `plan` |
| About to write implementation code (feature or bugfix) | `tdd` |
| Bug, failing test, error message, unexpected behavior | `debug` |
| About to say "done", "fixed", "passing", or open a PR | `verify` |
| Reviewing a diff, or received review feedback | `code-review` |
| New module, API, data model, or architectural choice | `design` |
| Code works but feels too complex, after a feature lands, or an over-engineering / shortcut audit | `simplify` |
| Committing, opening a PR, finishing a branch | `ship` |
| Spec, plan, or risky decision about to be handed over or committed | `fresh-eyes` |
| Creating or editing a skill | `writing-skills` |

## The default flow

```
clarify → spec → plan → tdd ⇄ debug → verify → code-review → ship
(multi-phase project: roadmap first, then spec → plan per milestone)
       repo-map / design / simplify / fresh-eyes can be called at any point
```

Small tasks skip early steps: a one-line bug fix goes `debug` → `verify` (`debug` adds the regression test), and a one-line behavior change goes `tdd` → `verify`. A typo needs no skill at all.

## Rules
- The user's explicit instructions override any skill.
- Announce which skill you are using in one short line, then follow it.
- If a skill has a checklist, track each item; do not skip silently.
- If two skills apply, process skills (`roadmap`, `clarify`, `debug`) come before implementation skills (`tdd`, `design`).

## Red flags — you are about to skip a skill
| Thought | Reality |
|---|---|
| "This is simple, I'll just do it" | Simple tasks are where unchecked assumptions hide. Check the table. |
| "I'll read the skill after I look around" | The skill tells you how to look around. |
| "I remember what that skill says" | Skills change. Read the current version. |
