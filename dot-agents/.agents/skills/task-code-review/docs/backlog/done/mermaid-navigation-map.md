# Include a Mermaid navigation map in review files
Priority: Medium | Status: Done (2026-06-08)

## Background

Review files are linear lists of findings. For an MR that spans several layers (controller → service → external clients → queue → FE), a reviewer — and the author — has to reconstruct the call path in their head to judge whether the findings hang together. A reviewer asked for "a chart/map I can navigate the MR through" and an ASCII diagram didn't cut it; a rendered **Mermaid** flowchart of the runtime flow did.

On MR !5617 a hand-authored Mermaid map (two runtime flows — read path + write path — with `file:line` anchors on each node and severity-coded styling) made the review far more navigable: it showed at a glance where the interesting code was, what was out of scope, and which nodes carried findings. GitLab/GitHub and most IDE Markdown previewers render Mermaid inline, so it travels well in a `.md` review file.

## Scope

### In scope
- Optionally emit a `## Navigation Map` section (Mermaid `flowchart`) near the top of the review file, after the intent/summary.
- Nodes carry `file:line` so they're traceable; node styling encodes severity / status (worth-reading, nicely-done, check-this, out-of-scope).
- Group nodes by runtime flow (e.g. read path / write path) with `subgraph`s; mark out-of-scope clusters distinctly (dashed/grey).
- A short legend tying colors to the finding severities already used (🔴/🟡/🟢/🌟).

### Out of scope (for now)
- Auto-generating the graph from the diff (it's an LLM-authored summary, not a static-analysis artifact).
- Mandating it on every review — only worth it for multi-layer MRs; skip for small/single-file diffs.

## Implementation

### Phase 1 — template + guidance
- [x] Add a `## Navigation Map` section to `references/output-format.md` with a Mermaid `flowchart` skeleton (subgraphs per flow, `classDef` for severity colors, `file:line` in node labels, dashed/grey for out-of-scope).
- [x] Document *when* to include it (multi-layer / multi-flow MRs) vs skip (trivial diffs).
- [x] Note rendering caveat: keep labels short; avoid characters that break Mermaid; quote labels.

_Done 2026-06-08: Navigation Map section added to `references/output-format.md`; pointer added to SKILL.md Step 6 (Categorize and Report). Skill bumped to v2.3.0._

## Files Affected

- `references/output-format.md` — add the Navigation Map section + Mermaid skeleton
- `SKILL.md` — Step 6/7: mention emitting the map for multi-layer MRs

## Technical Considerations

- Mermaid labels with parentheses/special chars can break parsing — wrap labels in quotes.
- The map is a comprehension aid for the review *file*; it is not posted inline to GitLab (too large for a thread). If ever posted, it'd be a standalone note on a Mermaid-rendering host.

## Source

MR !5617 review (2026-06-08): reviewer asked for a navigable map; a Mermaid flowchart with file:line anchors + severity coloring worked well and was requested as a standing feature.
