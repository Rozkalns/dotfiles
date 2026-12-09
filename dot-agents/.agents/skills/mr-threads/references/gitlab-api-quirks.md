# GitLab Discussions API — Quirks and Gotchas

Lessons learned from posting inline DiffNote threads via the GitLab REST API.

## Endpoint

`POST /projects/:id/merge_requests/:iid/discussions`

## Position Object

Every inline comment requires a `position` object with SHA refs from the MR diff version:

```json
{
  "base_sha": "...",
  "head_sha": "...",
  "start_sha": "...",
  "position_type": "text",
  "new_path": "path/to/file",
  "old_path": "path/to/file",
  "new_line": 42
}
```

Fetch SHAs from: `GET /projects/:id/merge_requests/:iid/versions` → `[0]` (latest).

## Context Lines Require Both Sides

For **unchanged lines** (context lines in the diff), GitLab requires BOTH `old_line` AND `new_line`:

```json
{"old_line": 3, "new_line": 3}
```

Setting only `new_line` on an unchanged line returns:
```
400 Bad request - Note {:line_code=>["can't be blank", "must be a valid line code"]}
```

## The Anchor Line Must Be Part of the MR's Diff

An inline thread can anchor to **any line of any file the diff covers** — added, removed, context, and lines outside every hunk all work, provided the shape above is used for the unchanged ones. Hunk boundaries are *not* a limit: a context line hundreds of lines away from the nearest change still resolves, which is what lets the GitLab UI comment on an expanded diff.

The real limit is the **file**. If the file isn't in the MR's changed-files at all, no `line_code` exists for any line in it and no position shape helps:

```
400 Bad request - Note {:line_code=>["can't be blank", "must be a valid line code"]}
```

This bites when a finding is *about* a file the MR doesn't touch (e.g. "this version is stale" pointing at a `plugin.json` the MR never edited). The fix is not a retry — re-anchor to a line in a file the MR **does** change, or post the point as a **general thread** (`manage-mr-notes.py <MR> create --thread`) instead of an inline one.

Confirm the file is in scope before posting — the file is the thing to check, not the line:
```bash
git diff origin/master...<MR_REF> --name-only | grep -qx '<file>'   # file in the diff?
```
`--dry-run` does **not** answer this: it never contacts GitLab (see the next section).

## `POST draft_notes` Accepts an Unresolvable Position Silently

The single nastiest quirk here, because it fails late and loudly somewhere else.

| Endpoint | Bad position | Result |
|---|---|---|
| `POST discussions` | unresolvable | **400** with the `line_code` error above — fails fast, fallbacks can react |
| `POST draft_notes` | unresolvable | **201 Created**, with `line_code: null` stored on the draft |

So in draft mode — the default — a broken anchor looks like a success. Nothing surfaces until the review is submitted, and then:

- `POST .../draft_notes/bulk_publish` returns **500**, and
- **publish is a partial commit, not a transaction.** It publishes every draft it *can* resolve, dies on the first it cannot, and leaves **all** of them — the published ones included — still listed in `draft_notes`.

That combination is a duplicate factory: `draft-list` still showing everything pending reads as "nothing published", so the natural response is to retry, and each retry re-publishes the drafts that already went out. One session produced 4 copies of 4 findings this way.

Rules:

1. **Never treat a 201 from `draft_notes` as a resolved anchor.** Check `line_code`. `post-inline-comment.py` does this in `_post_attempt()`: a positioned draft returning `line_code: null` is deleted and counted as a failed attempt so the fallback ladder continues.
2. **Audit before publishing.** Non-empty output here means the next publish will 500 *and* partially commit:
   ```bash
   glab api "projects/<proj>/merge_requests/<MR>/draft_notes" \
     | jq '[.[] | select(.position.new_path != null and .line_code == null)]'
   ```
3. **After any failed publish, list the published notes before retrying.** Never assume the 500 rolled back.
   ```bash
   glab api "projects/<proj>/merge_requests/<MR>/discussions?per_page=100" \
     | jq -r '.[] | select(.notes[0].system==false) | .notes[0] | "\(.id) \(.created_at)"'
   ```

A general (non-inline) draft legitimately has an all-null `position` and no `line_code` — that is a different shape from the broken one, which pairs a real `new_path` with a null `line_code`. Only the mismatched pair is a fault.

## Line Numbers Must Match the Head SHA

Line numbers in the position must correspond to the file version at `head_sha`, not the local working tree. If new commits are pushed after the review was generated, line numbers shift.

Verify with: `git show <head_sha>:<file> | sed -n '<line>p'`

The posting script retries ±3 lines on `line_code` errors to handle small shifts.

## glab api Does Not Nest JSON

`glab api -f 'position[base_sha]=...'` does NOT create nested JSON. It sends flat form fields. Use `curl` with `--data` and `Content-Type: application/json` instead.

## Note Types

- `DiffNote` — inline comment anchored to a diff line (what we want)
- `DiscussionNote` — general MR discussion (fallback if position is invalid)
- `Note` — simple comment

If a DiffNote request gets a non-DiffNote response, the line wasn't in the diff.

## Deleting Notes

`DELETE /projects/:id/merge_requests/:iid/notes/:note_id`

Returns empty body on success. Works for any note type.

## Updating Notes

`PUT /projects/:id/merge_requests/:iid/notes/:note_id` with `{"body": "new text"}`

Returns the updated note object.
