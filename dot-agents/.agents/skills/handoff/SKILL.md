---
name: handoff
description: "End a session with a one-line prompt that continues the work in a new conversation. Use when the user types /handoff, or asks 'give me a one-line prompt to continue', 'prompt for a new conversation', 'continue in a new chat', 'handoff', 'I'm going to /clear', or the context is getting long and they want to start fresh without losing the thread."
argument-hint: "What the next session should focus on (optional)"
---

# Handoff

The user starts a fresh conversation (often after `/clear`) and pastes one line. That line must be
enough for a new session with no memory of this one to pick the work up. It works because the line
only **points** at saved state; it never carries the state itself.

## 1. Save the state first

The new session reads files and todos, not this conversation. Before writing the line, make sure
the state it points to is current:

- **Work plan.** If the task has a `context.md` (usually `~/.local/share/work-plans/<YYYY-MM>/<TICKET>/context.md`), update today's `## Progress <date>` section: what was done, with keys, MR numbers, pipeline ids and times, plus decisions and gotchas. Rewrite its `### Next` list so the open steps are in order and each says what "done" means.
- **Todos.** If Solo todos track the work, update their title and body to the same Next list; complete the ones that are done.
- **No work plan at all.** Write the essentials into the place the project uses (a todo, a backlog item) or, if there is none, say so and put the minimum into the line itself.

Do not save secrets, tokens or personal data into either.

## 2. Write the line

If the user passed an argument, it says what the next session is for: lead with that and keep only the steps that serve it.

One line, in a single code block, so it copies cleanly. Shape:

```
<TICKET or topic>: read <path> ("<section>") and Solo todos #<id>[, #<id>], check <live things>, then go on with the "Next" list – <the next 2–4 steps, short>
```

- **Point, don't retell.** The path and section carry the detail. The line names only what the new session must look at first.
- **Live things to check** are what may have changed while nobody watched: pipelines (id and MR), deploys, a timer, a reply someone owes. These come first, because the plan may depend on them.
- **The next steps** in the user's words, in order, each a few words: "merge !812 after I say yes", "create the two follow-up tickets via /task-create".
- **Stamp the time** of the live state ("as of 08:05 UTC"), so the new session knows the checks are a snapshot and verifies them before acting.
- **Name the skills** the next steps need ("via /task-create", "with /be-tests"), so the new session loads them instead of improvising.
- **Carry the guardrails** a fresh session would not know: "ask before each merge", "deploy is mine". Only the ones that apply to the next steps.
- Absolute or `~` paths, real ids, no "the MR from before". The en dash (–), never the em dash.
- Aim for one or two sentences. Longer means detail that belongs in the file.

## 3. Hand it over

Print the line, then one sentence on what you saved and where (for example: "Progress and Next updated in context.md; todo #67 updated."). Nothing else: no summary of the session, because the file has it.

Example:

```
PROJ-1234: read ~/.local/share/work-plans/2026-12/PROJ-1234/context.md ("Progress 2026-12-14") and Solo todo #67, check pipeline 4521 (!812) and Sentry since the 07:45 UTC deploy (state as of 08:05 UTC), then go on with the "Next" list – ask me before merging !812, after my deploy smoke-test the PDF export and close PROJ-1235, then the same for !813 / PROJ-1236
```
