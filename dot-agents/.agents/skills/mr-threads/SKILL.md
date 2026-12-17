---
name: mr-threads
description: >
  This skill should be used when the user asks to "post review comments",
  "post threads on MR", "post inline comments", "comment on MR line",
  "add inline comment", "publish review to GitLab", "post findings to MR",
  "reply to MR thread", "reply to reviewer", "resolve MR thread",
  "delete MR comment", "remove my comment", "update MR note",
  "list MR threads", or "show MR comments". Works on any GitLab repo
  via the glab CLI.
version: 0.2.0
user-invocable: true
argument-hint: "[MR_NUMBER] [review-file-path]"
---

# GitLab MR Threads

Post, reply to, resolve, update, delete, and list comment threads on GitLab merge requests. Works in any GitLab repo — the project is auto-detected from the `origin` remote; the only requirement is an authenticated `glab` CLI (and `uv` to run the scripts).

**Optional: `mr-watch`.** When it is installed, staging a draft runs `mr-watch add` (it reminds you while drafts stay unsubmitted), and every successful write (`create`, `reply`, `resolve`, `unresolve`, `update`, `delete`, `draft-publish`, `draft-delete`) asks it to poll the MR again, so its state shows the change at once. It refreshes only an MR `mr-watch` already watches, and never fails the write. Without `mr-watch`, both steps are skipped and nothing else changes.

Two entry points:

1. **Direct operations** (this file) — post a comment, reply, resolve, manage drafts. No special file format needed.
2. **Review-file workflow** (`references/review-file-workflow.md`) — publish a `.review.md` full of findings as one batched draft review, with per-comment approval. Used by `/task-code-review`.

`{baseDir}` refers to the directory containing this SKILL.md file.

## Quick Reference

| Operation | Command |
|---|---|
| Post one inline comment | `post-inline-comment.py <MR> <FILE> <LINE> "<BODY>"` |
| Post inline comments from JSON | `post-inline-comment.py <MR> --from-json comments.json` |
| Post from a review file | `post-inline-comment.py <MR> --from-review <FILE>` — see `references/review-file-workflow.md` |
| Preview without posting | add `--dry-run` to any of the above |
| Post a general note / summary | `manage-mr-notes.py <MR> create --file <PATH>` |
| Post a resolvable summary thread | `manage-mr-notes.py <MR> create --thread --file <PATH>` |
| List notes (note IDs) | `manage-mr-notes.py <MR> list [--mine] [--inline]` |
| List discussions (discussion IDs) | `manage-mr-notes.py <MR> threads [--unresolved]` |
| Reply to a thread | `manage-mr-notes.py <MR> reply <DISCUSSION_ID> --file <PATH>` |
| Resolve / unresolve a thread | `manage-mr-notes.py <MR> resolve\|unresolve <DISCUSSION_ID>` |
| Update own note (typos/enrichment only — see [Revising a posted stance](#revising-a-posted-stance)) | `manage-mr-notes.py <MR> update <NOTE_ID> --file <PATH>` |
| Delete notes | `manage-mr-notes.py <MR> delete <NOTE_ID>...` |
| Inspect / publish / discard drafts | `manage-mr-notes.py <MR> draft-list\|draft-publish\|draft-delete` |

Run scripts with `uv run python3 {baseDir}/scripts/<script>`. Both print full usage when run without arguments. For API edge cases (position objects, line_code errors, anchor rules), consult `references/gitlab-api-quirks.md`.

## Ground Rules

These apply to every operation:

1. **Review before post.** Show the user exactly what will be posted (file, line, full body) and confirm via AskUserQuestion before any create, reply, resolve, or delete.
2. **Inline comments stage as drafts by default.** `post-inline-comment.py` creates pending draft notes (GitLab `draft_notes` API) — private to the author until published, batched as one review. Pass `--publish` only when a single immediately-live comment is deliberately wanted.
3. **Pass any non-trivial body via a file, never an inline shell string.** Multi-line text, backticks, arrows, and markdown break shell quoting. Write the body to a file first, then: for inline comments use `--from-json` (`post-inline-comment.py` has no `--file` flag); for notes, replies, and updates use `--file` (`manage-mr-notes.py`).
4. **Dry-run first** when posting inline comments — but know what it does and does not prove. It parses the review file and builds each position object; it does **not** contact GitLab, so it cannot tell you an anchor will resolve. Treat "N/N would stage" as a parse check only. The anchor is confirmed after staging, by `line_code` being non-null on the created draft (the script now enforces this — see below).
5. **No accidental reference chips.** GitLab renders `~N`, `#N`, `!N`, `%N`, `&N` and `$N` as label/issue/MR/… chips (`~70 ms` became label 70 on MR !7018). Both scripts refuse such a body before anything is sent – also on `--dry-run`. Write prose ("about 70 ms", "item 3") or use backticks; pass `--allow-refs` only for an intended reference such as "see !6503". Tests: `tests/test_gitlab_refs.py`.
5a. **No new comments on a merged or closed MR.** Inline comments, `create` and `reply --draft` check the MR state first and stop when it is not `opened`. This also applies to `--dry-run`. Drafts staged there stay unsubmitted and unseen, as happened on MR !8291. Tell the author directly instead; pass `--allow-closed` only when a comment there is really wanted. A plain `reply` stays allowed, to close threads after a merge. Tests: `tests/test_mr_state.py`.
6. **Disclose AI authorship.** When the body being posted was written or substantially drafted by the AI — not hand-typed by the user — it is AI-generated content under the team's AI-usage policy (the `task-code-review` project overlay links it) and needs the required prefix as the **first line** of the body: `🤖 _AI-assisted: this comment was created with Claude Code_`. This holds for inline comments, replies, and summary notes alike. A body the user hand-wrote and asked you to post verbatim does **not** get the prefix — the disclosure marks AI authorship, not the channel. The scripts post bodies verbatim and never inject this, so it is the caller's job to include it. And note the guidelines' **banned practice**: posting AI-authored review comments on *another developer's* MR as the user's own — disclosure permits it, but confirm the user actually wants that before posting on code they did not write (a self-review of the user's own MR is fine).

## Argument Parsing

Extract from `$ARGUMENTS`:
- Number matching `\d{3,5}` or URL containing `/merge_requests/(\d+)` → **MR number**
- File path ending in `.md` → **review file** (use the review-file workflow)
- Keywords `delete`, `list`, `update` → **action mode**

If no MR number is provided, attempt to find one for the current branch:
```bash
glab mr list --source-branch=$(git branch --show-current) --state=opened
```

## Posting Inline Comments

For one ad-hoc comment, preview it, get approval, then:

```bash
uv run python3 {baseDir}/scripts/post-inline-comment.py <MR> <FILE> <LINE> "<BODY>"
```

For multiple comments — or any body with backticks or other shell-hostile characters — use JSON:

```bash
# comments.json: [{"file": "path/to/file", "line": 42, "body": "...", "old_line": false}]
uv run python3 {baseDir}/scripts/post-inline-comment.py <MR> --from-json comments.json
```

The script anchors each comment to the MR diff at the current head SHA and retries ±3 lines on `line_code` errors.

**An inline comment can anchor to any line of any file the diff touches** — unchanged context lines included, and lines outside every hunk included. A context line exists on both sides of the diff, so GitLab needs `old_line` *and* `new_line` to derive its `line_code`; the fallback ladder sends that shape automatically. What cannot be anchored is a line in a file **absent from the diff** — no position shape resolves there, so make that point in a general thread instead (`create --thread`).

Both commands **stage drafts**. Tell the user where they landed: submit from the GitLab UI ("Submit review") or publish headless with `draft-publish`. Recommend one submit option – Comment, Approve or Request changes – with a one-line reason, using the table under *Recommend the submit option* in the `task-code-review` skill; never list the three without a pick. When `mr-watch` is installed, staging also runs `mr-watch add` on the MR, so it speaks a reminder on every poll while the drafts stay unsubmitted. After the last draft of a batch is staged, run `mr-watch pick <ref> comment|approve|changes` with the option you recommended, so the reminder names it (it says Comment when none is set).

### Code suggestions (the "Apply suggestion" button)

When a finding has a concrete replacement, post it as a GitLab suggestion instead of a plain code block. The author can then apply it with one click. A suggestion is only markdown in the body, so no extra option is needed. It works from the CLI, `--from-json`, and a review file:

````markdown
Nit: two guard clauses read better than the ternary.

```suggestion:-0+2
        if (!$this->deliveryDto->forceEmail) {
            return null;
        }
```
````

- **Anchor on the first line being replaced.** `-X+Y` counts lines above and below that anchor: `-0+2` replaces the anchor line and the 2 lines after it. Count the range on the MR branch, not master.
- **Use the file's exact indentation.** The block replaces the lines as written. Copy the indentation from `git show refs/mr/<MR>:<file> | sed -n '<from>,<to>p'`.
- **Review-file trap:** the parser ends a body at any line that starts with `# ` (a heading) or is `---`. A suggestion that contains such a line, for example a shell or YAML comment, is cut off there. Post that one through `--from-json` instead.
- **Verify the fence, not only the preview:** the `--dry-run` preview cuts the body at 120 characters, so it never shows the suggestion. Check the block in the review file or JSON yourself.

## Draft Review Lifecycle

```bash
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> draft-list      # inspect staged drafts
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> draft-publish   # publish all (or one: draft-publish <ID>)
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> draft-delete <DRAFT_ID>
```

Gotchas:
- **"Request changes" is UI-only** — no reliable REST endpoint. For a blocking review, leave drafts staged and let the user submit from the UI.
- **Don't change reviewer assignment while drafts are pending** — GitLab flushes/publishes pending drafts on some reviewer-state changes.
- **Reply and resolve before you stage drafts.** A staged draft can go live seconds after published replies and resolves on the same MR (system note "left review comments"); the exact trigger is not pinned down. So run all housekeeping first, stage new findings last, and run `draft-list` afterwards to confirm the drafts are still pending.

## Standalone Notes and Summaries

Post a general (non-inline) MR comment — e.g. a point with no code line to anchor to:

```bash
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> create --thread --file <PATH>   # resolvable thread (preferred)
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> create --file <PATH>            # plain note
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> create "Quick one-line note"
```

Prefer `--thread` for anything the author is expected to act on and tick off — a plain note can't be resolved. Add `--draft` to stage the note as part of a pending review instead of publishing immediately. A review summary is only for an approval with no threads (`task-code-review` → *Summary Comment Format*); never stage one next to inline findings. Write the body as plain text — no leading `>` blockquote markup.

## Listing: Notes vs Discussions

Two views, two ID kinds:

- `list` shows individual notes with numeric **note IDs** — needed for `delete` and `update`.
- `threads` shows discussions with **discussion IDs** and resolved state (🟡 unresolved / ✅ resolved) — needed for `reply` and `resolve`.

```bash
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> list [--mine] [--inline]
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> threads [--unresolved]
```

## Replying and Resolving

```bash
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> reply <DISCUSSION_ID> --file <PATH>
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> resolve <DISCUSSION_ID>
```

Get the discussion ID from `threads`. Confirm before posting or resolving.

## Updating and Deleting Own Notes

```bash
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> update <NOTE_ID> --file <PATH>
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> delete <NOTE_ID>
```

`update` is for fixing or *enriching* a note — typos, wording, adding a pointer/link — whether it is a pending draft or already published. Before deleting, show the note body so the user can verify the target.

### Revising a posted stance

When changing your mind on a comment **already posted** — softening, retracting, or correcting it — do **not** edit the note body in place; that erases the conversation trail. Reply in the thread and resolve it instead:

```bash
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> reply <DISCUSSION_ID> --file revised.md
uv run python3 {baseDir}/scripts/manage-mr-notes.py <MR> resolve <DISCUSSION_ID>
```

Enriching ≠ reversing: adding "this is already planned in <backlog item>" to a posted note is enrichment (`update` is fine); changing "must fix" to "never mind" is a reversal (reply + resolve).

## Review-File Workflow

When the user provides a `.review.md` file (or `/task-code-review` hands one off), **read `references/review-file-workflow.md` before posting anything**. It defines the `📍` marker contract, line-number verification, and the interactive per-comment approval loop that stages findings as one batched draft review.

```
/mr-threads 5629 path/to/mr-5629.review.md
```
