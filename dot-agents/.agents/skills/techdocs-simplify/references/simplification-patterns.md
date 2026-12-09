# Simplification Patterns

Common technical document structures and how to compress them.

**Audience gate:** Before applying any pattern, identify the document's primary audience. Compression that makes sense for an expert audience can destroy a document aimed at newcomers, mixed teams, or non-technical stakeholders. When uncertain, err on the side of keeping content.

## Pattern: Solution Proposal

**Audience:** Technical decision-makers, implementers, future maintainers reading for context.

**Typical verbose structure (15-20 sections):**
```
Context → Scope → In scope → Out of scope → Constraints → Goals → Non-goals →
Uncertainties → NFRs → Solution strategy → Detailed design (Layer 1, 2, 3) →
Edge cases → Decomposition plan → Alternatives considered → Glossary
```

**Tightened structure (7-10 sections):**
```
Problem → Scope & constraints → Solution (with one example) → What it enforces (table) →
Alternatives considered (table) → Trade-offs → Next steps
```

**What can often be compressed (not automatically cut):**
- Scope/Non-goals/Constraints: merge into a single "Scope & constraints" section. Do NOT cut — explicit boundaries prevent misunderstandings, especially for readers who join the discussion late
- Uncertainties: resolved ones can go. Unresolved ones stay — either inline or in "Next steps"
- NFRs: cut only the truly obvious ones ("must not crash"). Keep any NFR that shaped a design decision
- Glossary: keep if the audience is mixed (dev + QA + PM). Cut only if every reader shares the same technical vocabulary
- Alternatives considered: **keep as a table** (option / trade-off / why rejected). These explain *why* the chosen solution is the chosen solution. A decision without its reasoning is tribal knowledge

**What gets deferred (not cut — explicitly pointed to):**
- Detailed design of future layers → one-paragraph "Future direction" with link to full design
- Full code implementations → link to implementation or PoC branch
- Edge case tables → note they exist, defer to implementation phase
- Decomposition timelines → "PoC scope" bullet list

---

## Pattern: RFC / Design Doc

**Audience:** Engineers evaluating the proposal, future maintainers understanding why things are the way they are.

**Typical verbose structure:**
```
Abstract → Motivation → Prior art → Detailed design → Drawbacks →
Rationale and alternatives → Unresolved questions → Future possibilities
```

**Tightened structure:**
```
What and why → Prior art (if relevant) → How it works → Trade-offs & alternatives (table) → Open questions (if any)
```

**Compression techniques:**
- Merge "Abstract" + "Motivation" into a single "What and why" — these almost always restate each other
- "Prior art" — compress but don't auto-cut. If the reader needs it to evaluate the proposal, keep it. If it's just a literature review, compress to a sentence with links
- "Drawbacks" fold into "Trade-offs" as a column in a comparison table
- "Rationale and alternatives" — keep the alternatives that were seriously considered. The reader needs to understand what was rejected and why, otherwise the decision looks arbitrary. Present as a table: option / trade-off / why chosen or rejected
- "Future possibilities" → one sentence or cut. But if future possibilities constrain the current design, keep the explanation

---

## Pattern: ADR (Architecture Decision Record)

**Audience:** Current and future engineers understanding why a decision was made.

**Typical verbose structure:**
```
Status → Context → Decision → Consequences → Alternatives → Related decisions
```

ADRs are already reasonably structured. Simplification focuses on prose density, not section removal:
- **Context:** compress to 3-5 sentences. The reader needs "why now" not full history. But keep any context that explains constraints — a constraint that shaped the decision is not bloat
- **Alternatives:** table format (option / pro / con) is more scannable than paragraphs. But keep all seriously considered alternatives — a decision with one alternative looks like "we didn't think about this"
- **Consequences:** split into "we gain" and "we accept" — two bullet lists, not prose
- **Related decisions:** keep if they form a chain. ADRs read in isolation lose meaning when they're part of a sequence

---

## Pattern: Recipe / How-To / Setup Guide

**Audience:** Developers following along step-by-step, often with zero prior context. New hires, first-time setup, onboarding.

**The cardinal rule: verbosity is the feature.** These documents are recipe books. Every step was tested by the author. The reader follows along sequentially and expects to arrive at the promised result. Do NOT compress these the same way as proposals or RFCs.

**What is load-bearing in a recipe (do NOT cut):**
- Step-by-step numbered instructions — even if some seem "obvious" to an expert
- Expected output after each step (so the reader can verify they're on track)
- Troubleshooting branches ("if you see X, try Y") — these exist because real people hit these issues
- Explicit prerequisites and environment setup — the reader doesn't know what they don't know
- Screenshots or terminal output examples — visual confirmation reduces anxiety
- "Why" explanations between steps — these build mental models, not just muscle memory
- Deliberate repetition across sections (e.g., same technique applied to unit vs integration tests) — the reader may enter at any section

**What CAN be simplified in a recipe:**
- Duplicate paragraphs that say the exact same thing in the same section (true copy-paste errors)
- Outdated steps that no longer apply (verify before cutting — ask the author)
- Navigation boilerplate that doesn't help the reader find anything

**When someone asks to "simplify" a how-to guide:** First ask: "Has the current version been tested end-to-end recently?" If yes, treat every step as load-bearing until proven otherwise. If no, the simplification is really a rewrite — and that requires re-testing every step.

**The test:** After simplification, can a new hire with no context follow the document from start to finish and achieve the stated outcome without asking anyone for help? If not, the simplification went too far.

---

## Compression Techniques Reference

These techniques apply to **proposals, RFCs, ADRs, and analytical documents** — NOT to recipe-style guides. Recipe guides have their own rules (see above).

### Prose → Table

Before (45 words):
> The trait provides dry-run mode which is enabled by default. To actually execute changes,
> the developer must explicitly pass the --execute flag. This ensures that no accidental
> data modifications occur during testing or development.

After (table row):
| Dry-run by default | Must pass `--execute` to apply changes |

### Multiple examples → Best example

Pick the example that:
1. Shows the most common use case (not the edge case)
2. Is self-contained (doesn't require reading other sections)
3. Shows the least code while demonstrating the most features

**Exception:** In recipe/how-to guides, multiple examples often serve different scenarios (e.g., unit vs integration tests). Each is a separate recipe — keep them all.

### Explanatory sections → Inline context

Before (separate section):
> ## Why composition over inheritance
> Scripts already extend SingleCommandApplication. PHP has no multiple inheritance...

After (inline, where the solution is described):
> A trait + interface (not a base class) — works with any existing inheritance chain.

**Exception:** If the "why" is itself a teaching moment for the audience (e.g., onboarding docs explaining architectural principles), keep it as a section.

### Scope sections → Merge, don't delete

Before (three separate sections):
> ### Scope
> - In scope: X, Y, Z
> ### Non-goals
> - Not doing: A, B, C
> ### Constraints
> - Must work with: D, E, F

After: Merge into a single "Scope & constraints" section. Keep non-goals that prevent scope creep ("this does NOT replace X"). Keep constraints that shaped design decisions. Cut only the truly self-evident ("must not break production").
