# Parser: treat all headings as finding boundaries (h3 footgun)
Priority: High | Status: Done

## Background

`scripts/post-inline-comment.py` → `parse_review_md()` turns a `.review.md` file into inline GitLab threads. For each `📍 **Start thread on:** …` marker it collects the comment body as the lines *after* the marker, stopping at the first boundary:

```python
if marker_re.search(lines[j]):                                 # next 📍 marker
    break
if lines[j].startswith("## ") or lines[j].strip() == "---":    # h2 heading OR horizontal rule
    break
```

`startswith("## ")` matches an **h2** heading but **not** an **h3** — `"### Foo".startswith("## ")` is `False` (3rd char is `#`, not a space). Review files routinely separate findings with `### N. Title` h3 headings. So when a finding's body isn't explicitly terminated by `---` or an h2, the parser keeps consuming *past* the next `### ` heading until it reaches the **next 📍 marker** — and each marker ends up posting the *following* finding's text.

Discovered live during the MR !5617 review hand-off (2026-06-08): a dry-run showed **5 of 6** inline comments posting the wrong body on the wrong line (e.g. the marker for the `assignToCompany` note posted the "TachoController constructor" finding instead). Only a careful read of the dry-run caught it before posting. Separately, any scaffolding line between the marker and the terminator (e.g. a `**Inline thread text:**` label, or a `> ⌄ Do not paste` guard) is posted verbatim — the parser has no notion of "this prose is not for GitLab."

## Scope

### In scope
- `parse_review_md()` treats **any** Markdown heading (`^#{1,6}\s`) as a body boundary, not just h2.
- Dry-run output for MR !5617's review file maps every marker to its own finding (regression check).
- SKILL.md documents the body-extent contract: marker first, body immediately after, terminated by `---` or any heading.

### Out of scope (for now)
- Stripping/auto-cleaning scaffolding lines from bodies (see Open Questions) — can be a follow-up.
- Any change to how standalone notes (`create`) are sourced.

## Implementation

### Phase 1 — boundary fix
- [x] Replace `lines[j].startswith("## ")` with a heading test, e.g. `re.match(r"^#{1,6}\s", lines[j])`.
- [x] Keep the existing `---` and next-`📍` boundaries.
- [x] Add a parser unit/dry-run check against a fixture review file that uses `### ` headings with no `---` between findings.

### Phase 2 — author-facing robustness (optional)
- [x] Strip a single leading bold-only label line (`**…:**`) and leading `> ⌄`/`> 📝` guard lines from the collected body before posting.
- [x] Document the contract in SKILL.md and point producers at it.

## Files Affected

- `scripts/post-inline-comment.py` — `parse_review_md()` boundary check
- `SKILL.md` — document marker/body/terminator contract + recommend `--dry-run` before posting

## Technical Considerations

- The fix is backward-compatible: files that already terminate findings with `---` or h2 are unaffected (a heading boundary is stricter, not looser).
- A blockquote body that *contains* a `#` line is unlikely (would need `# ` at column 0 inside a `>` block), but confirm the regex anchors to line start so `> ## x` isn't mistaken for a boundary.

## Open Questions

1. ~~Should the parser silently strip scaffolding/guard lines, or just document the contract and trust producers?~~ **Resolved (2026-06-08): Option A — strip.** Implemented in Phase 2: at most one leading bold-only label line and any leading `> ⌄`/`> 📝` guard lines are dropped before posting; the contract is also documented in SKILL.md (belt-and-suspenders).

## Related

- `task-code-review` backlog: `mr-threads-safe-finding-format.md` — the producer side. Fixing both ends is belt-and-suspenders; either alone prevents the !5617 failure.

## Completion Notes

Completed 2026-06-08. Both phases shipped.

- **Phase 1** — `parse_review_md()` now treats any heading (`^#{1,6}\s`, line-anchored) as a body boundary, alongside the existing `---` and next-`📍` boundaries. The regex anchors to line start so a `> ## x` inside a blockquote body is not mistaken for a boundary.
- **Phase 2** — new `_strip_scaffolding()` helper drops leading blank lines, at most one leading bold-only label line (`**…:**`), and any leading `> ⌄`/`> 📝` guard lines before the body is posted.
- **Tests** — `tests/test_parse_review_md.py` with fixture `tests/fixtures/h3-boundaries.review.md` (mirrors the !5617 h3 scenario). Four cases cover h3 boundaries, blockquote-hash non-boundary, scaffolding stripping, and single-label-only stripping. All pass via `uv run python3 tests/test_parse_review_md.py`.
- **Docs** — SKILL.md Step 1 documents the marker/body/terminator contract and the auto-stripping behavior, and reiterates running `--dry-run` first.
