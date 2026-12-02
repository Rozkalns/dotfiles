# Reconcile findings against existing threads — gate BEFORE posting, not before analysis
Priority: High | Status: Done (2026-06-08)

## Background

A code review's value comes from a **fresh, independent perspective** — catching what others missed and not just echoing prior comments. So the review *analysis* must happen **without** reading existing MR threads first; anchoring on others' findings biases the reviewer toward rubber-stamping and away from independent discovery.

But before *posting*, the reviewer must reconcile against what's already on the MR — otherwise findings duplicate prior reviewers and re-litigate points the author already closed. On MR !5617 (2026-06-08) the analysis was correctly independent (it even caught a real bug nobody else found), but reconciliation happened *after* posting: a prior reviewer's 🔴 Major on duplication, and two author-dispositioned points, were re-posted as fresh threads before anyone checked.

The fix is a **reconciliation gate** between independent analysis and posting — not moving thread-fetching earlier.

## Correct sequence

1. **Review independently** — analyze the diff and write findings *without* reading existing threads. Preserve the unbiased perspective.
2. **Fetch existing threads** — only now pull prior reviewers' findings + author responses (`manage-mr-notes.py <MR> threads` + note bodies).
3. **Build the final picture** — for each of *my* findings, decide an action:
   - **Post** — genuinely new; not raised before.
   - **Don't post** — already covered and nothing to add.
   - **Reply / +1 on the existing thread** — corroborate or extend a prior finding (add voice in one place rather than a parallel copy).
   - **Reply-and-resolve** — the author already dispositioned it ("discussed with X, won't fix", "deferred to next step"); acknowledge and close.
4. **Execute** per the decisions (via `/mr-threads`, per-comment approval).

## Scope

### In scope
- Add the reconciliation gate (step 2–3) to the flow, explicitly *after* analysis and *before* any posting.
- A per-finding classification table (new / corroborate / already-handled) presented to the user before posting.

### Out of scope
- Moving thread-fetch before analysis (explicitly rejected — it biases the review).
- Auto-posting — still per-comment user approval.

## Implementation

### Phase 1 — gate in SKILL.md
- [x] After Step 5 (analysis) and before Step 7/posting, add: fetch existing threads, classify each finding (post / skip / reply / resolve), present the table.
- [x] State the rule explicitly: do NOT read existing threads during Steps 1–5 (independent review).

### Phase 2 — duplicate handling
- [x] When a finding matches an existing one: default to replying on the existing thread, not a new one.
- [x] When the author already dispositioned it: reply-and-resolve rather than re-open.

_Done 2026-06-08: added Step 8 "Reconcile Against Existing Threads (Before Posting)" to SKILL.md; reworded Step 3 to forbid reading reviewer threads during analysis; added a "run Step 8 first" gate to the Posting Comments section. Skill bumped to v2.3.0._

## Files Affected

- `SKILL.md` — insert the reconciliation gate; add the "review independently first" instruction to Steps 1/5

## Related

- `mr-threads` — `threads` (fetch), `reply` / `resolve` (corroborate + reconcile actions)

## Source

MR !5617 review (2026-06-08): independent analysis was correct, but reconciliation happened after posting, duplicating a prior reviewer's Major and re-opening author-closed points. User's steer: "first review (don't influence from other comments), then pull the other comments and build the final picture — post / no-post / resolve / comment."
