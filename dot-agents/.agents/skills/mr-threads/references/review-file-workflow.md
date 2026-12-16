# Review-File Workflow

The opinionated flow for publishing a code review from a `.review.md` file as **one batched draft review** — stage every finding as a pending draft, approve each comment interactively, then submit as a unit. This is the flow `/task-code-review` hands off to, but any review file using the marker format below works.

## Marker Format (the parser contract)

The parser extracts comments from `📍` placement markers. Both label variants are accepted, the side is optional (defaults to `new`), and a line range is allowed (it anchors to the **first** line):

```
📍 **Start thread on:** `path/to/file`, line N, new side
📍 **Post on:** `path/to/file`, lines N-M       # 'old side' optional; range anchors to N
```

The comment body is the lines *immediately after* a `📍` marker, up to the first boundary. A boundary is: the next `📍` marker, **any** Markdown heading (`# … ######`, anchored to line start), or a horizontal rule (`---`). Everything between the marker and that boundary is posted **verbatim**, so:

- Put the marker first, then the body on the lines directly below it.
- Separate findings with a heading (`### N. Title`) or `---` — both terminate the previous body.
- Leading scaffolding is stripped automatically before posting: leading blank lines, at most one bold-only label line (`**Inline thread text:**`), and any leading `> ⌄` / `> 📝` guard lines — checked repeatedly, so blanks between them are also removed.
- What is **kept**: prefer clean bodies anyway — only the *leading* label is dropped, and a second `**…:**` line is treated as real content.

Marker-less items (e.g. "Great Code" highlights, review-only notes, the summary) are skipped by the parser.

## Step 1: Parse and Dry-Run

Run the script in dry-run mode to extract and preview all comments:

```bash
uv run python3 {baseDir}/scripts/post-inline-comment.py <MR> --from-review <FILE> --dry-run
```

Confirm each marker maps to its **own** finding — no body bleeding into the next finding, no scaffolding or `>` quote markup in the text to be posted. If parsing returns 0 comments, check the review file against the marker format above. If the dry-run shows bleed, fix the review file's terminators (`---` / headings), not the parser.

**The dry-run is a parse check, nothing more.** It builds each position object locally and never contacts GitLab, so "N/N would stage" says nothing about whether an anchor resolves. Anchors are confirmed only after staging — see Step 4's pre-publish audit, and `gitlab-api-quirks.md` § *`POST draft_notes` Accepts an Unresolvable Position Silently* for why a broken anchor stays invisible until submit time.

## Step 2: Verify Line Numbers

Line numbers must match the MR's current head SHA, not the local working tree. If the review was generated against the current MR head (same SHA), skip this step. Otherwise, fetch the head SHA:

```bash
glab api "projects/:id/merge_requests/<MR>/versions" | jq '.[0].head_commit_sha' -r
```

For each comment, spot-check the target line content:

```bash
git show <head_sha>:<file> | sed -n '<line>p'
```

If the content does not match, find the correct line:

```bash
git show <head_sha>:<file> | grep -n '<unique pattern from the finding>'
```

Update the review file before posting. The script retries ±3 lines automatically; larger shifts require manual correction.

## Step 3: Interactive Posting Loop

Present each comment to the user one at a time. For each comment:

1. **Show the preview** — display the target file, line, and the full comment body formatted as a blockquote.

2. **Ask for approval** via AskUserQuestion with these options:
   - **Post as-is** — stage this comment
   - **Skip** — do not post, move to the next comment
   - **Elaborate** — user provides additional notes; refine the comment body incorporating their input, then re-present the updated version with the same options

3. **On "Post as-is"** — stage the single comment as a draft using `--one N` (1-based, the Nth comment in dry-run order):
   ```bash
   uv run python3 {baseDir}/scripts/post-inline-comment.py <MR> --from-review <FILE> --one <N>
   ```
   This **stages a draft** (default), it does not publish. Report success or failure. On line_code failure after retries, inform the user and offer to skip or provide a corrected line number.

4. **On "Elaborate"** — rewrite the comment incorporating the user's input and re-present it for approval. Update the comment body in the original review file so it stays the source of truth (append the original as a `<!-- previous version: ... -->` HTML comment for history). On approval, stage using `--one N` from the updated review file.

## Step 4: Summary and Submit

After all comments, summarize: "Staged X/Y drafts (Z skipped)." Don't stage a review summary next to the threads: the threads are the review. A summary note is only for an approval with nothing to post (rule: *Summary Comment Format* in `task-code-review`'s `references/output-format.md`).

**Audit the staged drafts before handing over to submit.** Any draft pairing a real `new_path` with a null `line_code` will 500 the publish *and* partially commit it, so it must be fixed or removed first:

```bash
glab api "projects/<proj>/merge_requests/<MR>/draft_notes" \
  | jq '[.[] | select(.position.new_path != null and .line_code == null)]'
```

Expect `[]`. Anything listed means re-anchor it (a file the diff touches) or convert it to a general thread. See `gitlab-api-quirks.md` for why the staging step itself reported success.

Then offer the publish step — and do not publish without the user's go-ahead:

- **Preferred:** the user opens the MR, reviews the drafts, and clicks **Submit review** in the GitLab UI — the only place "Request changes" can be set (no reliable REST endpoint; see `gitlab-api-quirks.md`).
- **Headless:** `manage-mr-notes.py <MR> draft-publish` publishes all staged drafts (no request-changes flag).

## Integration with /task-code-review

`/task-code-review` generates `.review.md` files with `📍` markers and hands off via:

```
/mr-threads <MR_NUMBER> <review-file-path>
```

The review skill handles code analysis; this skill handles **all** GitLab thread I/O — new findings (staged drafts), replies to existing reviewer threads, resolves, and the summary note. When that skill classifies prior-review findings, its `Reply / +1` and `Reply-and-resolve` actions map to `reply` / `resolve` on the existing discussion instead of opening a new thread; those housekeeping replies are published directly, while new findings stay staged as drafts.
