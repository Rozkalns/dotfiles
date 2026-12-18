---
name: techdocs-simplify
description: >
  This skill should be used when the user asks to "simplify this document", "simplify techdoc",
  "make this shorter", "trim this proposal", "this doc is too long", "simplify my RFC",
  "compress this ADR", "make this readable in 5 minutes", "strip the bloat",
  "Steve Jobs simplify", "check for TMI", "is this too verbose", "review this README",
  "tighten this JIRA comment", "make this plainer", "simplify the wording", or wants to review
  any written artifact for unnecessary content or hard-to-read wording.
  Covers MR descriptions, JIRA tickets/comments, READMEs, Confluence pages, proposals, RFCs, ADRs.
  NOT for code simplification — that is the "simplify" skill.
user-invocable: true
argument-hint: "<file-path>"
version: 0.4.0
---

# Techdocs Simplify

Review technical documents for genuine TMI — content that restates what's already said, exists for document structure rather than reader understanding, or adds noise without insight. Cut only what's actually bullshit. Leave everything else alone.

**Philosophy:** A readable document with context beats a dry skeleton nobody understands. The goal is not fewer lines — it's fewer *wasted* lines. If every line carries load, the document is already the right length.

## When to use

- Any written artifact: MR descriptions, JIRA tickets/comments, READMEs, Confluence pages, proposals, RFCs, ADRs
- When a document feels verbose but it's unclear what specifically is bloat
- When the author went deep and wants a second pair of eyes on signal vs noise
- NOT for shortening documents that are already tight — if nothing is TMI, say so
- NOT for recipe/how-to/setup guides unless explicitly asked — those follow different rules (see patterns reference)

## Stakeholder awareness

Before cutting anything, consider **who reads this document**. What's obvious to the author may be essential context for another stakeholder:

- **JIRA comment** → QA testers (non-technical), product owners — keep test scenarios, keep plain-language explanations
- **MR description** → code reviewers — keep design rationale, keep testing results, cut restated problem context
- **README** → future developers, onboarding — keep setup steps, keep "why" context, cut implementation history
- **JIRA ticket description** → developers picking up work — keep acceptance criteria, keep technical hints, cut resolved discussions
- **Confluence page** → mixed audience — keep navigation aids, keep context for newcomers

When uncertain whether a stakeholder needs a piece of information, keep it.

**Special case — prompt-embedded documents** (CLAUDE.md, system prompts, skill files): these have a mechanical reason for brevity beyond readability — every word costs tokens. Apply stricter compression here: one line per concept, no prose when a bullet suffices.

## Process

### Step 0: Identify the document and its type

If a file path is provided as argument, read it. Otherwise, ask which document to simplify.

Read the full document before proceeding.

After reading, classify the document type:

| Type | Examples | Compression approach |
|---|---|---|
| **Analytical** | Proposals, RFCs, ADRs, design docs | Standard TMI analysis — compress prose, merge redundant sections |
| **Transactional** | MR descriptions, JIRA tickets/comments | Standard TMI analysis — focus on signal for the reviewer/tester |
| **Recipe / How-To** | Setup guides, onboarding wikis, troubleshooting docs, step-by-step tutorials | **Protect by default.** Verbosity is the feature. Only cut true duplicates or outdated steps. See `references/simplification-patterns.md` → "Recipe / How-To / Setup Guide" |

If the document is a recipe/how-to, state this upfront and apply the recipe-specific rules from the patterns reference. Do NOT apply standard compression techniques to step-by-step guides.

### Step 1: Analyze — find genuine TMI

Go section by section. For each, ask: **"Does this tell the reader something they don't already know from other sections?"**

Classify each section:

| Verdict | Meaning | Action |
|---|---|---|
| **Carries load** | Unique information the reader needs | Leave it alone |
| **TMI** | Restates another section, or exists for structure not understanding | Cut or merge |
| **Compressible** | Good content, too many words | Tighten the prose, keep the substance |
| **Unclear wording** | Good content, hard to read | Rewrite in plain language (see below) |

**What counts as TMI:**
- A section that restates Problem + Solution in different words (e.g., What/How/Why rehashing the same content)
- Scaffolding sections that exist for document template compliance, not reader value
- Resolved uncertainties, obvious scope statements, glossaries for self-evident terms
- Multiple examples when one strong example would suffice

**What is NOT TMI (don't cut these):**
- Context that explains *why* a non-obvious decision was made
- Tables with concrete data (test results, behavior specs, findings)
- Notes sections with follow-up items or broader findings
- Diagrams that show flow/order not captured in prose
- Anything where cutting would leave the reader confused or needing to ask questions

### Step 2: Present the analysis

Show findings section by section. For each TMI item, show the proposed cut as a diff so the user sees exactly what changes:

```
| Section | Verdict | Reason |
|---------|---------|--------|
| Problem | Carries load | — |
| Core Principles | TMI | Restates Problem + Solution |
| Testing Results | Carries load | — |
```

**For TMI sections, show the diff:**
```diff
- ## Core Principles
- ### What
- [content that restates Problem]
- ### How
- [content that restates Solution]
```

Only flag sections where there's a real problem. If a document has no TMI and no unclear wording, say: **"This document is already tight — nothing to cut."**

Present the analysis and wait for agreement before making changes.

### Step 3: Apply changes

Two modes depending on context:

- **In-place review** (default for MR descriptions, JIRA comments, working docs): edit the existing file, remove/merge TMI sections
- **Simplified copy** (for large proposals, RFCs): create a `*-simplified.md` alongside the original

No fixed output structure — preserve the document's own structure. Only restructure if the structure itself is the problem.

No line count targets. The right length is whatever remains after removing genuine TMI.

### Step 4: Present the result

Brief comparison:
- What was cut and why
- What was kept (if anything was borderline, explain why it stayed)

## The Balance Principle

Simplification is surgery, not amputation. The goal is removing tumors, not limbs.

**Before cutting anything, verify:**
1. The remaining document still reads naturally — no jarring gaps
2. A reader unfamiliar with the work can still follow the reasoning
3. No section lost its "why" — if a decision is stated without its rationale, the cut went too deep
4. Concrete data (tables, test results, findings) survived — those are never TMI

**When in doubt: compress, don't cut.** A 2-line mention beats a 0-line gap. A slightly verbose document that people understand beats a minimal one that raises questions.

## Plain language

Readers are often not native English speakers. Rewrite the text that stays in clear, simple international English. Use the principles of [ASD-STE100 Simplified Technical English](https://www.asd-ste100.org/), not its strict rules:

- Short, direct sentences, with one idea in each sentence
- Active voice: "the job deletes old rows", not "old rows are deleted"
- Common words: "use" not "utilise", "so" not "thereby", "enough" not "sufficient"
- One term for one thing: do not switch between "user", "customer" and "account" for the same thing
- No filler: "in order to", "it should be noted that", "basically"

Do not apply STE strictly. Its fixed word list and grammar rules are for maintenance manuals, not for proposals or MR descriptions. Keep the author's tone for the audience. Do not rewrite code, commands, quotes, UI labels or error messages.

## Common TMI Patterns

For common document structures and compression techniques, consult **`references/simplification-patterns.md`**.
