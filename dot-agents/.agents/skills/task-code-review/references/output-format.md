# Review Output Format

## Markdown Line Break Rule

**Critical:** In CommonMark, consecutive lines without a blank line between them render as a single paragraph. Every item that should appear on its own line in rendered output MUST be separated by a blank line. This applies to:
- Metadata fields (Reviewer, Date, Files reviewed)
- Commit message entries (each on its own line)
- Finding fields (File, Issue, Impact, Recommendation)
- Any list where each item is a standalone line, not a bullet

## Two artifacts, two shapes

A review produces two things, and conflating them is the single biggest cause of review comments nobody can read:

| | Review file (`mr-<project>-<n>.review.latest.md`) | Posted comment |
|---|---|---|
| Reader | you, later — the audit trail | the author, once, in a browser |
| Optimised for | completeness, traceability | comprehension in ~20 seconds |
| Density | high — keep evidence, traces, rejected alternatives | low — claim first, evidence collapsed |

**The posted comment is a rewrite of the finding, not an excerpt of it.** Prose that is fine in the file becomes a wall in a GitLab thread. When both are the same text the file's density leaks into the comment — that is the default failure mode, and avoiding it takes deliberate effort every time.

Address the author in second person ("your tests bypass"), never third ("the developer").

Each finding carries a `📍` line with the exact file path and line number (or range) for the GitLab thread. Indicate `new side` for MR-branch lines or `old side` for master. Use MR-branch line numbers. When a finding spans files, list all locations and mark the primary target.

## Posted comment format

Four parts. The first two are always present; the last two are conditional.

1. **The claim** — one sentence. What is wrong, or what to do. No preamble, no restating the code the reader is looking at.
2. **Why it matters** — 2–3 sentences. A concrete failing input, or the user-visible consequence. Not a category ("violates SRP") but a result.
3. **Evidence, collapsed** — a `<details>` block: `file:line`, the trace, how it was verified. GitLab renders it, so the reader expands only to check you.
4. **The open question** — one line, when a genuine choice exists. Omit otherwise; a manufactured question is worse than none.

**Budget: ~80 words above the `<details>`.** If claim and consequence do not fit, it is either two findings or not yet understood well enough to post.

### Confidence belongs in the claim

"I verified this fails" and "this looks wrong but I could not check" must not read identically. An author who cannot tell them apart has no way to judge where pushing back is cheap, so they agree by default — which defeats the review. Mark the uncertain ones inline: *(not verified — I could not check X)*. Verified findings need no marker.

### Make disagreement cheap

A comment that lands as a verdict leaves the author one move. Where a real choice exists, end on the choice rather than the conclusion. When extending someone else's thread, say what you are **adding** — do not restate what they already wrote.

### Make references clickable

Derive the project URL once from the remote: `git remote get-url origin | sed -E 's#git@([^:]+):#https://\1/#; s/\.git$//'`.

**Commits — link them, and never put a SHA in backticks.** GitLab auto-links a bare SHA but *never* inside a code span, so `` `2c3b74218a` `` renders as dead text. Write `[2c3b74218a](https://<host>/<group>/<project>/-/commit/2c3b74218a)`. A reviewer reading "fixed in X" should reach the diff in one click.

**File references — link across files, not the file the thread is on.** Format: `[UserProfileForm.php:511](https://<host>/<group>/<project>/-/blob/<sha>/pro/app/Forms/Generic/UserProfileForm.php#L511)`.

| Where the reference points | Link it? |
|---|---|
| The file the thread is anchored to | **No** — the reader is already looking at it |
| Another file, in the claim or consequence | Only if they must go look to follow the point |
| Anything inside `<details>` | Yes — links are free there, already out of the reading path |

**Pin to a commit SHA, not a branch name.** `/-/blob/<branch>/…#L42` silently drifts to the wrong line on the next push; a SHA keeps showing the code that was actually reviewed.

### Never in a posted comment

- **The verification narrative** — "I traced X to be sure, and `Item\Base::get()` casts to int before…". That is part 3, collapsed.
- **Labelled fields** (`**Issue:** / **Impact:** / **Recommendation:**`). Write prose.
- **Stacked code blocks.** One short block maximum; a second means it belongs in the file.
- **Tables**, unless the finding *is* tabular data.

## Navigation Map (optional — multi-layer MRs)

For an MR that spans several layers (controller → service → external clients → queue → FE), emit a `## Navigation Map` near the top of the review file (after the intent/summary, before the findings). It's a Mermaid `flowchart` of the runtime flow with `file:line` anchors and severity-coded nodes, so author and reviewer can see at a glance where the interesting code is, what's out of scope, and which nodes carry findings. GitLab/GitHub and most IDE Markdown previewers render Mermaid inline, so it travels with the `.md` file.

**When to include:** multi-layer or multi-flow MRs (e.g. a read path + a write path, or several collaborating classes). **Skip** for trivial / single-file diffs — the map only adds noise there.

**The map is a comprehension aid for the review *file*. Do NOT post it inline to GitLab** (too large for a thread). If ever posted, it goes as a standalone note on a Mermaid-rendering host.

**Authoring rules:**
- **Quote every node label.** Parentheses, `:`, and other special chars break Mermaid parsing — wrapping labels in `"…"` avoids it. Keep labels short.
- Put `file:line` in each label so nodes are traceable.
- Group nodes by runtime flow with one `subgraph` per flow.
- Use `classDef` to color nodes by the finding severities already in use (🔴/🟡/🟢/🌟); mark out-of-scope clusters dashed/grey.
- Add a one-line legend tying colors to severities.

````markdown
## Navigation Map

```mermaid
flowchart TD
    classDef crit fill:#f8d7da,stroke:#dc3545,color:#000;
    classDef arch fill:#fff3cd,stroke:#ffc107,color:#000;
    classDef ok   fill:#d4edda,stroke:#28a745,color:#000;
    classDef star fill:#d1ecf1,stroke:#17a2b8,color:#000;
    classDef oos  fill:#e9ecef,stroke:#adb5bd,color:#6c757d,stroke-dasharray: 4 4;

    subgraph read["Read path"]
        C1["Controller::show — Web/VehicleController.php:42"]:::ok
        S1["VehicleService::get — Service/VehicleService.php:88"]:::arch
        R1["VehicleRepo::find — Repository/VehicleRepo.php:30"]:::crit
    end

    subgraph write["Write path"]
        Q1["VinQueue::push — Queue/VinQueue.php:55"]:::star
        EXT["VincarioClient — Client/Vincario.php (out of scope)"]:::oos
    end

    C1 --> S1 --> R1
    S1 --> Q1 --> EXT
```

**Legend:** 🔴 red = critical · 🟡 amber = architectural · 🟢 green = reviewed-OK · 🌟 cyan = great code · dashed grey = out of scope
````

## Finding format contract (mr-threads-safe)

`/mr-threads` parses each finding's postable body as the lines **after** the `📍` marker, stopping at the next `📍` or a `---`. (A stray Markdown heading also happens to stop it, but that's incidental — never rely on it.) Everything in that span is posted **verbatim** to GitLab. Emit findings so the right body lands on the right line by default — don't rely on the reader to clean it up:

- **Marker first.** The `📍 **Start thread on:** …` line is the first line of a finding's postable content; the body (`**Issue:** …`, `**Impact:** …`, etc.) follows directly beneath it. Never place the marker at the *end* of a finding — it would swallow the next finding's text up to the following marker.
- **Terminate every finding with `---`.** This is the explicit, unambiguous boundary — always emit it. Never rely on a `### N.` heading as the separator.
- **Only the postable body sits between marker and `---`.** No scaffolding labels (`**Inline thread text:**`), no "do not paste into GitLab" guards — they post verbatim. Human-only analysis goes *above* the marker, or in a clearly fenced marker-less section.
- **Body is plain text — never `>` blockquote.** A `> `-prefixed body renders as a GitLab quote block (reads as if quoting someone) and posts verbatim. Write the body as plain paragraphs and fenced code, not quotes.
- **Marker-less findings are skipped by the parser** — safe for review-only notes. 🌟 Great Code and any "review-only, no thread" item carry no `📍` and never post (see the Great Code template, which uses a plain `File:` line).
- **Long-form / design notes → standalone summary note**, not an inline finding. Write it without a `📍`, post via `/mr-threads`' `create` action, and keep a clean copy in a sibling `mr-<n>.summary-note.md`.

Each finding template below ends with `---` for this reason.

## Critical Issues 🔴

Evidence collapsed, one code block, ends on the fix.

````
📍 **Start thread on:** `src/Example/Service.php`, line 45, new side (or lines 45-52 for a range)

User input is concatenated straight into the query, so anything in `email` reaches the database as SQL.

An address of `x' OR '1'='1` returns every row. The endpoint is unauthenticated, so the value is attacker-controlled.

<details><summary>How I checked</summary>

`Service.php:45` builds the string; the value arrives from `$_POST['email']` at `Controller.php:28` with nothing validating it in between. Every other query in this class uses bound parameters.

</details>

Bind it instead:

```php
$db->execute("SELECT * FROM `users` WHERE `email` = :email", ['email' => $email]);
```

---
````

## Architectural Concerns 🟡

Usually no code block at all — the point is placement, not syntax. Ends on the choice.

```
📍 **Start thread on:** `src/Example/Repository.php`, line 78, new side

This repository decides the discount rather than just fetching rows.

The rule now lives where no service can reuse it, so the next caller either duplicates it or reaches through the repository for business logic. It also puts the calculation out of reach of any test that does not touch the database.

Move it to the domain service and leave the repository returning rows?

---
```

## Code Quality 🟢

Two sentences. If a 🟢 needs evidence, it is probably not a 🟢.

```
📍 **Start thread on:** `src/Api/Example.php`, line 123, new side

`process()` has no return type, so callers cannot tell it returns nothing.

Minor, but the rest of the class declares types — it reads as an oversight rather than a decision.

---
```

## Great Code 🌟

_Review-only — carries no `📍` marker, so `/mr-threads` skips it (the parser ignores marker-less text). Highlight it in the review file; it is not posted as an inline thread._


```
File: src/Example/DTO/Result.php (lines 15-25)

Excellent use of named constructors with type-safe parameters! This pattern
makes the code self-documenting and prevents invalid states. Great example
to follow for other DTOs.

Code:
```php
public static function success(string $message, array $data): self
{
    return new self([
        'status' => self::STATUS_SUCCESS,
        'message' => $message,
        'data' => $data,
    ]);
}
```
```

## Commit Messages Format

```markdown
## Commit Messages

✅ `feat(vin): PROJ-1234 add queue with rate limiting` — correct format

✅ `test: add VincarioLookup unit tests` — exempt type, no ticket needed

⚠️ `fix stuff` — missing type separator `:`, no JIRA ticket, vague description

⚠️ `PROJ-1234 update vincario` — missing type prefix, vague description "update"
```

## Review header — required fields

Every review file opens with these. `Head` and `Review history` are what make a `.vN` archive usable later; without them an old pass is a finding list floating free of the code it judged.

```markdown
**Reviewer:** …            **Date:** …            **Author:** …

**Branch:** `ftr-…` → `master`

**Diff:** N files, +A −B (`git diff origin/master...refs/mr/<N>`)

**Head:** `<short-sha>` (`git rev-parse refs/mr/<N>`)

**Review history:** v1 2026-08-11 `264b02d357` · **latest** 2026-08-17 `fd5255007d`

**Review intent:** document-first / posting
```

The `Review history` line lists every pass with its date and head SHA, which is what makes the change between passes recoverable:

```bash
git diff origin/master...<new-head> --name-only > /tmp/mr-scope
[ -s /tmp/mr-scope ] && git diff <prev-head> <new-head> -- $(cat /tmp/mr-scope)
```

Copy both lines verbatim — each guards a silent failure, spelled out under *Review versioning* in `conventions.md`. On a first review the line reads `**Review history:** v1 (this pass)`.

## Re-Review Format

```markdown
# Re-Review: MR !XXXX — TICKET (round 2)

**Previous review:** 2026-04-15 (`mr-<project>-<N>.review.v1.md`, head `264b02d357`)

## Previous Findings Status

| # | Finding | Status |
|---|---------|--------|
| 1 | Pool choice — `php` may not be ideal | ✅ Addressed — dedicated `vincario` pool added |
| 2 | `queue()` mixes construction and delivery | ✅ Addressed — split into `create()` + `queue()` |
| 3 | Redundant config/model lookups | ✅ Addressed — `FieldProcessResult` DTO |
| 4 | Strict float comparison | ⚠️ Changed to loose `==` — see new finding #X |
| 5 | Missing return type | ✅ Addressed — `VehicleUpdateActionInterface` added |

## New Findings

[... only NEW issues, using standard finding format ...]
```

## Comments to Post Format

The `📍 **Start thread on:**` line in each finding already indicates where to place GitLab diff comments — and is the exact marker `/mr-threads` parses to post them. No separate "Comments to Post" section is needed; each finding is self-contained and posted as an inline GitLab thread on the indicated line via `/mr-threads`.

## Summary Comment Format

The summary and any long-form design notes are **not** inline findings — they carry no `📍` marker. Save the clean copy to a sibling `mr-<n>.summary-note.md` and post it as a standalone note via `/mr-threads`' `create` action (after user approval). Keeping it marker-less guarantees the inline parser never picks it up.

**The summary recaps and points — it never repeats an inline thread's content.** If a paragraph here says the same thing as a thread, cut it and name the thread instead. Budget: **~150 words**, and it should be readable without opening the diff.

```markdown
## Review summary

12 files, +320/-130. Two things block merge, both security:

- `Example/Service.php:45` — user input reaches the database as SQL (thread open)
- `Example/Controller.php:89` — no permission check on a write endpoint (thread open)

Three architectural notes and eight small ones are on their own threads; none blocks.

The DTO named constructors in `Result.php` are worth copying elsewhere — they make invalid states unrepresentable.

⚠️ **Do not merge** until the two above are resolved.
```

Drop the severity-count table unless the reviewer explicitly wants one — counts tell the author how much work is coming, not what it is, and they push the actual findings below the fold.
