---
name: roadmap
description: "Use when the user starts a new multi-phase project or a feature too big for one spec (I want to build an app that..., plan this project, break this into milestones), or when work will be split across several sessions, threads, or agents. Decides what to build and with what before any spec, plan, or code; produces a milestone roadmap and self-contained hand-offs."
license: Apache-2.0
metadata:
  version: "1.0.0"
  author: PeanutGT
  suite: nuts-engineering
  repository: https://github.com/PeanutGT/NutsSkills
---

# Roadmap a project

**Core rule:** Settle *what* to build and *with what* before anyone decides *how*, and write every decision where the next session can read it. A later session knows only what is written down.

## When to use / when not
- **Use:** a new app or system, a large feature that needs several milestones, or any work that will be handed between sessions, threads, or subagents.
- **Skip:** one feature that fits in one spec → `clarify` then `spec`. A quick question or a small fix → answer or just do it.
- **Stop using it** when the user says to stop planning or moves to an unrelated topic. If unsure, ask once whether this is still part of the project.

## Three stages, one per session
Keep the stages apart. Mixing them lets details (file trees, function names) harden before the requirements are settled.

| Stage | Decides | Must not | Output |
|---|---|---|---|
| **Roadmap** (this skill) | Goal, users, stack, milestones | File layout, signatures, code | `roadmap.md` + decision log |
| **Milestone design** | How one milestone is built | Overturn roadmap decisions, write code | One spec + plan per milestone (`spec`, `plan`) |
| **Build** | Code for one planned task | Anything outside that task | PR + verify output |

A fresh session that writes the milestone spec from the roadmap alone is also a free review: whatever it cannot understand is a gap in the roadmap.

## Two kinds of unknowns
Treat them in opposite ways.
- **Decidable** — the user can answer it (naming, framework, where data lives, which third-party services, budget). Ask, as multiple choice with your recommendation, until it is decided (`clarify` style: one decision at a time, parents before children). Record the answer in the decision log. Do not pick a "reasonable default" silently.
- **Measurable** — nobody in the conversation can know it without trying (real API responses, rate limits, quota, selector stability, latency). **Never invent a placeholder value.** Mark it in place:
  ```
  VERIFY FIRST: <what to measure> — <how to measure it>
  Then: <rule that turns the measured value into a decision>
  ```
  Example rule: "Poll interval = the strictest measured rate limit, plus 50% margin." A short spike (one script, one session) can measure these early, in parallel; its result goes into the decision log.

## User-only actions
Some steps an agent cannot do: create accounts, generate keys, change sandbox network or secrets, install an app, merge a PR. List them in one place and also mark each in the text where it blocks work:
```
USER: <action> — needed before <milestone or task>
```
The session that reaches a `USER:` step stops and asks; it does not work around it.

## Process
1. **Look first.** Read what exists: repo, docs, earlier decisions. Do not ask what is already written down.
2. **Restate the goal** in two sentences: what it does, for whom, what "finished" looks like.
3. **Interview** for decidable unknowns. Batch independent questions into one message with lettered options so the user can answer "1A 2C".
4. **Mark measurable unknowns** with `VERIFY FIRST:` and a decision rule. Suggest a spike if a milestone depends on them.
5. **Write the roadmap** with the template below.
6. **Cold read.** Check it as someone who has only this file (`fresh-eyes`). Fix what they would have to guess.
7. **Get approval,** then hand off one milestone at a time.

## Roadmap template
```markdown
# <Project> roadmap

## Overview
What it does, who uses it, what "done" means for the whole project.

## Stack
Language, framework, storage, hosting: names only, no file layout.
Ruled out (hard limits only): <option> — <the limit, e.g. "free tier runs cron once a day">

## Milestones
### M1: <deliverable>
- Delivers: what a user can do when M1 is done
- Depends on: —
- Risks / VERIFY FIRST: ...
- USER: ...
### M2: ...

## Decision log
- <date> <decision> (decided by user / measured by spike)

## User actions
- [ ] USER: ...
```
Write each milestone so the next session can start its spec without asking what the project is (usually three to five lines). Write "Ruled out" lines only for hard constraints, so nobody proposes them again; skip other reasons.

## Hand-offs between sessions
- **Write, don't remember.** Decisions go in the roadmap's decision log (and the project's memory or notes, if it has them). Build and test commands go where every session reads them first.
- **Self-contained briefs.** A brief never says "as discussed" or "decision 3". Template:
  ```
  Role: milestone design | build. Scope: M2 (or task 2.3).
  Read: docs/roadmap.md, docs/specs/m2.md
  Deliver: <file or PR> at <path>
  Do not touch: <files, modules, decisions>
  Stop and ask on: a decidable question, a USER: step, or a roadmap decision that does not work.
  ```
- **Parallel tasks** must not edit the same files. A task that depends on another starts after that one is merged.
- **Check evidence, not claims.** When a session reports done, look for the output of the verify step it was given (`verify`). No output means not done yet.
- **Cost.** Each session is a whole context. Run roadmap and design one at a time; list parallel build sessions and get the user's OK before starting them.

## Red flags
| Thought | Reality |
|---|---|
| "I'll pick Postgres, they probably want it" | That is a decidable unknown. Ask. |
| "The limit is probably 60 requests a minute" | That is a measurable unknown. Mark `VERIFY FIRST:` with a rule. |
| "I'll sketch the folder structure in the roadmap too" | That belongs to the milestone design. |
| "The next session will remember we chose X" | It will not. Write it in the decision log. |

## Done when
- [ ] Goal, users, and "finished" stated in the overview
- [ ] Every decidable question answered and logged; none silently defaulted
- [ ] Every measurable unknown marked `VERIFY FIRST:` with a decision rule
- [ ] Milestones have deliverable, dependencies, risks; no file layout or code
- [ ] `USER:` actions listed
- [ ] Cold read done and the user approved the roadmap

Next: `spec` and `plan` for M1. Related: `clarify`, `fresh-eyes`, `verify`.
