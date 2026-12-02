# Plan-First Code Review — Structured Review Plan Before Diving In

## Context

Recurring session-review feedback (most recently the GitLab MR #5617 review, scored 4/5) keeps flagging the same thing: code-review sessions start by **organically spelunking the diff** instead of plotting an explicit plan first. Verbatim recommendations that show up across reviews:

- "Consider using plan mode at the start of code review sessions to outline review objectives before diving into code exploration."
- "The iterative discovery of the OCP violation would benefit from a structured checklist approach (SOLID checks, security, performance) rather than organic discovery."
- "Establish upfront whether the goal is to post comments immediately or prepare a review document first — this session had some confusion around that boundary."
- "Backlog items were created reactively during the review; consider a post-review backlog pass as a dedicated step."

The irony: when the same operator runs an **implementation** session through superpowers' `subagent-driven-development` / `executing-plans` flow, a plan *is* front-loaded — a written plan plus a TodoWrite checklist that ticks off as work completes. That discipline is baked into the implementation path but **absent from the review path**. The review skill jumps straight to "analyze code" with no upfront objectives and no checklist to track coverage against.

Note on terminology: "plan mode" in the reviewer's wording is loose. Claude Code's literal plan mode is a read-only gate designed for *implementation* (hold edits until the plan is approved). A code review is already mostly read-only, so the real ask is not "toggle plan mode" — it's "front-load a structured review plan + checklist the way the implementation flow does."

## Problem

`task-code-review` (and its sibling `review-mr`) go from context-gathering (Steps 1–4) directly to **Step 5: Analyze Code Against Guidelines** with no explicit planning step. Consequences:

- **No coverage guarantee.** Without a checklist of review dimensions (SOLID, security, performance, conventions, test coverage), findings are whatever the agent happened to notice while reading top-to-bottom. The OCP violation in MR #5617 was found by luck of traversal order, not by systematic coverage.
- **Post-vs-document ambiguity.** The skill supports both "prepare a review doc" and "post inline threads," but the *decision* about which mode this session is in is never made explicitly up front — leading to mid-session confusion.
- **Reactive backlog creation.** Backlog items get spawned ad hoc mid-review, interrupting flow, instead of a clean pass at the end.

## Proposed

Add a **Step 4.5: Plan the Review** to `task-code-review`, executed after context is gathered (Step 4) and before analysis (Step 5). Mirror the front-loading that the superpowers implementation flow already does.

### Phase 1 — Plan-first spine (the core change) ✅
- [x] Add **Step 4.5: Plan the Review** to `task-code-review/SKILL.md`. The agent must, before any analysis:
  - [x] Emit a **TodoWrite checklist of review dimensions** scoped to the diff — default set: Correctness/logic, SOLID/architecture, **Reusability (DRY)**, Security, Performance, Conventions (PER 3.0 / project standards), Test coverage. Drop dimensions that don't apply to the changed files (e.g. no security item for a pure refactor of pure functions) and say so. (Added `TodoWrite` to the skill's `allowed-tools`; added a matching **Reusability (DRY)** section to `coding-standards-checklist.md`.)
  - [x] State the **review intent decision** explicitly: post inline threads immediately, *or* prepare a review document first for the operator to approve. Default to document-first unless the operator already said "post as you go."
  - [x] Tick each dimension to in-progress / completed through Steps 5–6 so coverage is visible, not implicit. (Added ticking instruction to Step 5 and a coverage gate to Step 6.)
- [x] Wording must be imperative ("Plan the review now. Do NOT begin analysis until the dimension checklist exists.") — same enforcement tone as `enforce-template-adherence.md`.

### Phase 2 — Post-review backlog pass ✅
- [x] Add an explicit **backlog pass** as the penultimate step (before/with Step 7 Summary): "Review complete — is anything worth a `docs/backlog/` item? Collect them now in one pass rather than reactively mid-review." Invoke the `backlog` skill for any that qualify. (Added as **Step 6.5: Backlog Pass**, before Step 7.)

### Phase 3 — Pre-flight preview before posting (cross-refs mr-threads) ✅
- [x] Before posting inline threads, show a **dry-run preview** of each rendered comment (especially quote-block / code-block formatting, which has bitten before) and get confirmation. This reinforces the existing review-before-post convention but adds a *rendered* preview, not just the raw text. See **Scope / related** — overlaps with mr-threads pre-flight validation. (The skill already had a "Verify before posting (dry-run)" step; enhanced it to emphasize *rendered* quote/code-block formatting and to defer to a `/mr-threads` rendered preview if one exists, rather than reimplementing.)

## Acceptance criteria

- `task-code-review` opens every review with a visible TodoWrite checklist of applicable review dimensions, and an explicit "post-now vs document-first" decision, before any code analysis.
- Coverage is traceable: each dimension is ticked off, so a skipped dimension is visible rather than silently absent.
- A dedicated end-of-review backlog pass exists; items aren't created reactively mid-stream.
- Inline thread posting shows a rendered pre-flight preview and requires confirmation (no surprise formatting in posted threads).
- The same plan-first pattern is documented well enough to lift into `review-mr` without re-deriving it.

## Scope / related

- **Lands in this skill.** The change is in `task-code-review/SKILL.md` (Step 4.5 + backlog pass). The sibling `review-mr` skill shares the same gap — once the plan-first pattern is proven here, lift it across rather than re-deriving it.
- **Phase 3 overlaps with mr-threads.** The "rendered pre-flight preview before posting" is really an mr-threads concern (its quote-block handling is the root of past formatting confusion). The mr-threads skill has its own `docs/backlog/` — if a dry-run item gets specced there, Phase 3 should defer to it and just *call* it, not reimplement.
- **Reuse, don't reinvent the checklist mechanism.** Superpowers' `writing-plans` / `subagent-driven-development` already model "front-load a plan + TodoWrite checklist." Step 4.5 should follow that shape so review and implementation sessions feel consistent.

## Notes

- Low risk: Steps 1–8 of `task-code-review` are unchanged in substance — this inserts a planning step and a backlog step, and upgrades the post-time preview. No change to how findings are categorized or to the coding standards themselves.
- Why this keeps recurring: the implementation path has plan discipline and the review path doesn't, so reviewers (human and automated) feel the asymmetry every time. Closing it should stop the repeated "use plan mode" recommendation at the source.
