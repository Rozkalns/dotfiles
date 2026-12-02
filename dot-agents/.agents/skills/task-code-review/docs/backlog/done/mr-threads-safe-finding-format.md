# Emit mr-threads-safe findings (marker-first, `---`-terminated)
Priority: High | Status: Done (2026-06-08)

## Background

`task-code-review` writes `.review.md` files whose `📍 **Start thread on:** …` markers are later parsed by `/mr-threads` to post inline GitLab threads. The mr-threads parser collects a finding's body as the lines *after* the marker, stopping at the next `📍`, the next `## ` (h2) heading, or a `---`. It does **not** stop at `### ` (h3) headings, and it does **not** understand prose guards like "Do not paste into GitLab."

Today's output format permits two patterns that break that contract: placing the `📍` marker at the *end* of a finding, and separating findings with `### N.` h3 headings only (no `---`). In combination, each marker swallows the *next* finding's text up to the following marker. Observed live on MR !5617 (2026-06-08): 5 of 6 inline comments would have posted the wrong body on the wrong line — caught only because the hand-off ran a dry-run and read it carefully. Scaffolding lines between a marker and its terminator (e.g. a `**Inline thread text:**` label) also leak into the posted comment.

This is the producer side of the same footgun tracked in mr-threads' backlog. Hardening the emitted format makes a correct post the default regardless of the parser fix.

## Scope

### In scope
- `references/output-format.md` mandates a per-finding structure that the mr-threads parser handles unambiguously.
- SKILL.md adds a dry-run pre-post verification step.

### Out of scope (for now)
- Changing the mr-threads parser itself (tracked there).
- Auto-generating the standalone summary-note file (separate idea).

## Implementation

### Phase 1 — format rules in output-format.md
- [x] **Marker first.** The `📍` marker is the first line of a finding's postable content; the body follows directly beneath it.
- [x] **Terminate every finding with `---`.** Never rely on a `### ` heading as the separator.
- [x] **Human-only analysis goes above the marker** (or in a clearly fenced, marker-less section). Anything between the marker and the `---` is posted verbatim — no scaffolding labels, no "do not paste" guards.
- [x] **Body is plain text — never wrap it in `>` blockquote markup.** The parser posts lines verbatim, so a `> `-prefixed body renders as a quote block on GitLab (reads as if the reviewer is quoting someone). Observed on MR !5617 — the first two posted comments came out as quote blocks and had to be re-edited via `update`.
- [x] **Long-form / design notes → standalone summary note** (no `📍`), posted via mr-threads `create`; keep a clean copy in a sibling `mr-<n>.summary-note.md`.

### Phase 2 — verification step in SKILL.md
- [x] Document running `post-inline-comment.py <mr> --from-review <file> --dry-run` and confirming each body→anchor mapping before hand-off.

_Done 2026-06-08: added "Finding format contract (mr-threads-safe)" section to `references/output-format.md` (marker-first, `---` terminator on every finding template, no scaffolding/guards/`>`-quotes between marker and terminator, marker-less = skipped, summary→`mr-<n>.summary-note.md`); reinforced the contract in SKILL.md "Finding markers" section; added a `--dry-run` pre-post verification step to the Posting section. Note: the mr-threads **consumer** parser is already hardened (stops at any h1–h6 heading + `---`, strips one leading label + guard lines) — this change hardens the **producer** so a correct post is the default regardless. Skill bumped to v2.3.0._

## Files Affected

- `references/output-format.md` — finding/marker/terminator template
- `SKILL.md` — Step 7 (Save) or Posting section: add dry-run pre-post check

## Technical Considerations

- The review file serves two audiences (human reviewer + mr-threads parser). The rules must keep the human-facing analysis rich while ensuring only the intended body sits between marker and terminator.
- `🌟`/review-only findings legitimately have no marker — make explicit that marker-less sections are skipped by the parser (so "review-only, no thread" notes are safe).

## Related

- `mr-threads` backlog: `parse-review-heading-boundaries.md` — the consumer side (treat any heading as a boundary; strip scaffolding). Fix both ends.
