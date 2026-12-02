---
name: domain-modeling
description: Build and sharpen a project's domain language in its GLOSSARY.md. Use when the user questions what something is called ("what does X mean again?", "I don't like this name", "we call it Y in the app"), when two words seem to mean the same thing or one word means two things, when a spec or OpenSpec proposal names a new concept, or when writing or editing GLOSSARY.md.
---

# Domain modeling

Build the project's shared language while you design: challenge terms, test them with edge cases, and write each settled term into `GLOSSARY.md` at once. This is the active work of changing the language. Only reading the glossary for vocabulary is not this skill: any agent does that through the pointer in `CLAUDE.md`.

## The file

One `GLOSSARY.md` at the repo root. Use the format in [GLOSSARY-FORMAT.md](GLOSSARY-FORMAT.md).

Create it lazily, when the first term is settled. When you create it:

1. Add one pointer line to the repo's `CLAUDE.md` (or `AGENTS.md`), for example: "Domain terms (Latvian ↔ English ↔ code): see `GLOSSARY.md`. Use its terms in code, copy and specs."
2. If `CLAUDE.md` or a doc already holds a terminology table, say so and offer to move it into the glossary. Do not move it without a yes.

The glossary is a glossary and nothing else. It is not a spec, not a scratch pad, and not a place for implementation decisions. The one exception is the `_Code_` line, which names the class or enum that holds the concept.

## During the session

### Challenge against the glossary

When the user uses a term that conflicts with `GLOSSARY.md`, say so at once: "The glossary defines **aptauja** as X, but you seem to mean Y. Which is it?"

### Sharpen fuzzy language

When a term is vague or overloaded, propose one precise term. "You say 'forma': do you mean the questions an author builds, or one person's filled-in copy? Those are different things."

### Test with concrete scenarios

Invent specific scenarios that probe the edges between concepts and make the user state where one ends and the next begins.

### Check what the code and the app say

Facts are your job, not the user's. Before you ask, look up:

- **The code name**: models, enums and tables that hold the concept.
- **The user-facing words**: grep the translation files (`lang/` in Laravel apps) for every word the app shows for it. Count them: "the app says *aptauja* 120 times, *anketa* 40, *forma* 30" is a fact the user needs.
- **Other meanings**: the same word used for an unrelated thing elsewhere in the code or copy.

When the user's statement and the code disagree, show it: "The code keeps one response per user, but you just said people can answer twice. Which is right?"

### Write each term at once

When a term is settled, update `GLOSSARY.md` right there. Do not batch.

A settled term often disagrees with today's code or copy. The glossary records the decision; the rename is separate work. List the mismatches at the end of the session and offer a backlog item or an OpenSpec change for them. Do not rename code or copy in the same session unless the user asks.

### Record real decisions, rarely

Record the reason behind a naming or modeling decision only when all three are true:

1. **Hard to reverse**: changing your mind later costs real work.
2. **Surprising without context**: a future reader will ask "why this way?"
3. **A real trade-off**: there were real alternatives, and one was picked for a reason.

Put it where the repo keeps decisions: the open OpenSpec change's `design.md` if there is one, otherwise ask the user where. Do not start a second decision log.
