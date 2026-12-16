#!/usr/bin/env -S uv run python3
"""
List, create, delete, and update notes on GitLab merge requests.

Usage:
  manage-mr-notes.py <MR_NUMBER> list [--mine] [--inline]
  manage-mr-notes.py <MR_NUMBER> threads [--unresolved]
  manage-mr-notes.py <MR_NUMBER> create [--draft] [--thread] (--file <PATH> | <BODY>...)
  manage-mr-notes.py <MR_NUMBER> reply <DISCUSSION_ID> [--draft] (--file <PATH> | <BODY>...)
  manage-mr-notes.py <MR_NUMBER> resolve <DISCUSSION_ID>
  manage-mr-notes.py <MR_NUMBER> unresolve <DISCUSSION_ID>
  manage-mr-notes.py <MR_NUMBER> delete <NOTE_ID> [<NOTE_ID>...]
  manage-mr-notes.py <MR_NUMBER> update <NOTE_ID> (--file <PATH> | <NEW_BODY>...)
  manage-mr-notes.py <MR_NUMBER> draft-list
  manage-mr-notes.py <MR_NUMBER> draft-publish [<DRAFT_ID>]    # omit ID = publish all
  manage-mr-notes.py <MR_NUMBER> draft-delete <DRAFT_ID> [<DRAFT_ID>...]

Draft review workflow (batched review — the default for posting findings):
  Inline findings post as pending DRAFT notes (see post-inline-comment.py, default).
  Stage a summary too:   create --draft --file summary.md
  Inspect:               draft-list
  Publish all at once:   draft-publish          (or submit from the GitLab UI,
                         which also lets you set "Request changes")
  Discard a draft:       draft-delete <DRAFT_ID>

List mode (notes, with numeric note IDs for delete/update):
  ./manage-mr-notes.py 5629 list              # All non-system notes
  ./manage-mr-notes.py 5629 list --mine       # Only my notes
  ./manage-mr-notes.py 5629 list --inline     # Only inline diff notes

Threads mode (discussions, with discussion IDs for reply/resolve):
  ./manage-mr-notes.py 5629 threads           # All discussions + resolved state
  ./manage-mr-notes.py 5629 threads --unresolved

Create mode (general MR comment, not inline):
  ./manage-mr-notes.py 5629 create --file summary.md
  ./manage-mr-notes.py 5629 create "Quick one-line note"

Reply / resolve (REVISING A POSTED STANCE — prefer this over `update`):
  When walking back or refining a comment you already posted, add a reply to its
  thread and resolve it — this preserves the conversation trail. Editing the note
  body in place (`update`) erases the record of what changed. Get discussion IDs
  from `threads`.
  ./manage-mr-notes.py 5629 reply <DISCUSSION_ID> --file followup.md
  Add --draft to stage the reply for review in the UI instead of publishing it now:
  ./manage-mr-notes.py 5629 reply <DISCUSSION_ID> --draft --file followup.md
  ./manage-mr-notes.py 5629 resolve <DISCUSSION_ID>

Delete mode:
  ./manage-mr-notes.py 5629 delete 110598
  ./manage-mr-notes.py 5629 delete 110598 110599 110600

Update mode (fix a typo / reword your own note or draft — NOT for walking back a stance):
  ./manage-mr-notes.py 5629 update 110598 "Updated comment text"
  Works on both published notes and pending drafts — the id is looked up in the
  draft_notes collection first and routed accordingly. An inline draft keeps its
  anchor (its position is re-sent; a bare body PUT would null it).

The GitLab project is auto-detected from the `origin` git remote — nothing is
hardcoded, so this works in any GitLab repo. Requires: glab CLI authenticated.

create / reply / update refuse a body with ~N, #N, !N, %N, &N or $N outside code,
because GitLab renders those as reference chips ("~70 ms" becomes label 70).
Pass --allow-refs when the reference is intended (e.g. "see !6503").

create and reply --draft refuse a merged or closed MR, because new comments there go
unseen. Pass --allow-closed to post anyway. A plain reply is allowed, so you can close
out threads after a merge.
"""

import re
import sys
import json
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gitlab_refs import ALLOW_FLAG, find_autolink_refs, print_fix_hint, report  # noqa: E402
from mr_state import (  # noqa: E402
    ALLOW_CLOSED_FLAG,
    closed_mr_message,
    fetch_mr_state,
    refresh_watched_mr,
    watch_for_draft_reminders,
)

# Actions that change the MR; after one succeeds, mr-watch (when installed) polls the MR again.
WRITE_ACTIONS = {"create", "reply", "resolve", "unresolve", "delete", "update", "draft-publish", "draft-delete"}


def has_autolink_refs(body: str) -> bool:
    """True (and reported) when the body would render ~N / #N / !N … as chips."""
    if ALLOW_FLAG in sys.argv:
        return False
    hits = find_autolink_refs(body)
    if hits:
        report("Not posted", hits)
        print_fix_hint()
    return bool(hits)


def get_project_path() -> str | None:
    """URL-encoded GitLab project path, derived from the `origin` git remote.

    git@gitlab.example.com:group/sub/project.git  →  group%2Fsub%2Fproject
    https://gitlab.example.com/group/sub/project.git  →  group%2Fsub%2Fproject
    """
    result = subprocess.run(
        ["git", "remote", "get-url", "origin"],
        capture_output=True, text=True, check=False
    )
    url = result.stdout.strip()
    if not url:
        return None
    m = re.search(r"gitlab[^:/]*\.[^:/]+[:/](.+?)(?:\.git)?/?$", url)
    if not m:
        return None
    return m.group(1).replace("/", "%2F")


def get_current_user() -> str | None:
    result = subprocess.run(
        ["glab", "api", "user"], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        return None
    try:
        return json.loads(result.stdout).get("username")
    except (json.JSONDecodeError, AttributeError):
        return None


def api_call(method: str, endpoint: str, data: dict | None = None) -> dict | list | str:
    """Call the GitLab API via `glab api` — host and auth come from glab config."""
    cmd = ["glab", "api", endpoint, "--method", method]
    input_data = None
    if data is not None:
        cmd += ["--header", "Content-Type: application/json", "--input", "-"]
        input_data = json.dumps(data)
    result = subprocess.run(
        cmd, input=input_data, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        err = result.stderr.strip() or result.stdout.strip()
        return f"glab api failed: {err}"
    if not result.stdout.strip():
        return {}
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return f"unexpected response: {result.stdout[:200]}"


def cmd_list(project: str, mr_num: str, mine_only: bool, inline_only: bool) -> int:
    username = get_current_user() if mine_only else None

    resp = api_call("GET", f"projects/{project}/merge_requests/{mr_num}/notes?per_page=100&sort=asc")
    if isinstance(resp, str):
        print(f"❌ {resp}")
        return 1

    notes = [n for n in resp if not n.get("system", False)]
    if mine_only and username:
        notes = [n for n in notes if n.get("author", {}).get("username") == username]
    if inline_only:
        notes = [n for n in notes if n.get("type") == "DiffNote"]

    if not notes:
        print("No matching notes found.")
        return 0

    print(f"📋 MR !{mr_num} — {len(notes)} note(s)\n")
    for n in notes:
        nid = n["id"]
        author = n.get("author", {}).get("username", "?")
        ntype = n.get("type", "Note")
        body_preview = n.get("body", "").replace("\n", " ")[:80]
        pos = n.get("position")

        location = ""
        if pos:
            fp = pos.get("new_path") or pos.get("old_path", "?")
            ln = pos.get("new_line") or pos.get("old_line", "?")
            location = f" @ {fp}:{ln}"

        print(f"  [{nid}] {ntype}{location} by {author}")
        print(f"    {body_preview}{'...' if len(n.get('body', '')) > 80 else ''}")
        print()

    return 0


def cmd_threads(project: str, mr_num: str, unresolved_only: bool) -> int:
    resp = api_call("GET", f"projects/{project}/merge_requests/{mr_num}/discussions?per_page=100")
    if isinstance(resp, str):
        print(f"❌ {resp}")
        return 1

    # A discussion is a thread; resolvable ones carry resolved state on their notes.
    discussions = []
    for d in resp:
        notes = [n for n in d.get("notes", []) if not n.get("system", False)]
        if not notes:
            continue
        first = notes[0]
        resolvable = first.get("resolvable", False)
        resolved = first.get("resolved", False)
        if unresolved_only and (not resolvable or resolved):
            continue
        discussions.append((d["id"], first, len(notes), resolvable, resolved))

    if not discussions:
        print("No matching discussions found.")
        return 0

    print(f"📋 MR !{mr_num} — {len(discussions)} discussion(s)\n")
    for did, first, count, resolvable, resolved in discussions:
        author = first.get("author", {}).get("username", "?")
        pos = first.get("position")
        location = ""
        if pos:
            fp = pos.get("new_path") or pos.get("old_path", "?")
            ln = pos.get("new_line") or pos.get("old_line", "?")
            location = f" @ {fp}:{ln}"
        if resolvable:
            state = "✅ resolved" if resolved else "🟡 unresolved"
        else:
            state = "comment"
        body_preview = first.get("body", "").replace("\n", " ")[:70]
        replies = f" (+{count - 1} repl{'y' if count - 2 == 0 else 'ies'})" if count > 1 else ""

        print(f"  {did}  [{state}]{location} by {author}{replies}")
        print(f"    {body_preview}{'...' if len(first.get('body', '')) > 70 else ''}")
        print()

    return 0


def cmd_reply(project: str, mr_num: str, discussion_id: str, body: str, draft: bool = False) -> int:
    if not body.strip():
        print("❌ Empty reply body — nothing to post")
        return 1
    # --draft stages the reply as a pending review note on the existing thread, so the
    # author can read it in the GitLab UI before anyone is notified. Without it the reply
    # publishes immediately.
    if draft:
        resp = api_call(
            "POST",
            f"projects/{project}/merge_requests/{mr_num}/draft_notes",
            {"note": body, "in_reply_to_discussion_id": discussion_id},
        )
    else:
        resp = api_call(
            "POST",
            f"projects/{project}/merge_requests/{mr_num}/discussions/{discussion_id}/notes",
            {"body": body},
        )
    if isinstance(resp, str):
        print(f"❌ {resp}")
        return 1
    if isinstance(resp, dict) and ("error" in resp or "message" in resp):
        print(f"❌ {resp.get('error') or resp.get('message')}")
        return 1
    if draft:
        print(
            f"✍️  Staged draft reply {resp.get('id')} on discussion {discussion_id} "
            f"(publish via draft-publish or the UI)"
        )
        watch_for_draft_reminders(mr_num)
    else:
        print(f"✅ Replied to discussion {discussion_id} (note {resp.get('id')})")
    return 0


def cmd_resolve(project: str, mr_num: str, discussion_id: str, resolved: bool) -> int:
    resp = api_call(
        "PUT",
        f"projects/{project}/merge_requests/{mr_num}/discussions/{discussion_id}",
        {"resolved": resolved},
    )
    if isinstance(resp, str):
        print(f"❌ {resp}")
        return 1
    if isinstance(resp, dict) and ("error" in resp or "message" in resp):
        print(f"❌ {resp.get('error') or resp.get('message')}")
        return 1
    print(f"✅ {'Resolved' if resolved else 'Unresolved'} discussion {discussion_id}")
    return 0


def cmd_create(project: str, mr_num: str, body: str, thread: bool = False, draft: bool = False) -> int:
    if not body.strip():
        print("❌ Empty note body — nothing to post")
        return 1
    # --draft stages a pending review note (published later via draft-publish or the UI).
    # Otherwise: /discussions = resolvable thread; /notes = plain (non-resolvable) comment.
    if draft:
        resp = api_call("POST", f"projects/{project}/merge_requests/{mr_num}/draft_notes", {"note": body})
    else:
        endpoint = "discussions" if thread else "notes"
        resp = api_call("POST", f"projects/{project}/merge_requests/{mr_num}/{endpoint}", {"body": body})
    if isinstance(resp, str):
        print(f"❌ {resp}")
        return 1
    if isinstance(resp, dict) and ("error" in resp or "message" in resp):
        print(f"❌ {resp.get('error') or resp.get('message')}")
        return 1
    if draft:
        print(f"✍️  Staged draft note {resp.get('id')} on MR !{mr_num} (publish via draft-publish or the UI)")
        watch_for_draft_reminders(mr_num)
    elif thread:
        print(f"✅ Posted resolvable thread {resp.get('id')} on MR !{mr_num}")
    else:
        print(f"✅ Posted note {resp.get('id')} on MR !{mr_num}")
    return 0


def cmd_draft_list(project: str, mr_num: str) -> int:
    resp = api_call("GET", f"projects/{project}/merge_requests/{mr_num}/draft_notes")
    if isinstance(resp, str):
        print(f"❌ {resp}")
        return 1
    if not resp:
        print("No pending draft notes.")
        return 0
    print(f"📋 MR !{mr_num} — {len(resp)} pending draft note(s)\n")
    for d in resp:
        did = d.get("id")
        pos = d.get("position")
        location = ""
        if pos:
            fp = pos.get("new_path") or pos.get("old_path", "?")
            ln = pos.get("new_line") or pos.get("old_line", "?")
            location = f" @ {fp}:{ln}"
        note = d.get("note", "") or ""
        preview = note.replace("\n", " ")[:80]
        print(f"  [{did}]{location}")
        print(f"    {preview}{'...' if len(note) > 80 else ''}")
        print()
    return 0


def _publish_one_draft(project: str, mr_num: str, draft_id) -> bool:
    """Publish a single draft note. Returns True if it ends up published —
    including the case where the draft no longer exists (already published),
    which a retried/non-idempotent call surfaces as a 404 rather than an error."""
    resp = api_call("PUT", f"projects/{project}/merge_requests/{mr_num}/draft_notes/{draft_id}/publish")
    if isinstance(resp, str) and "failed" in resp:
        # The publish may have actually happened (e.g. glab retried a 5xx and the
        # first attempt already published). If the draft is gone, treat as success.
        check = api_call("GET", f"projects/{project}/merge_requests/{mr_num}/draft_notes/{draft_id}")
        return isinstance(check, str) and "failed" in check
    if isinstance(resp, dict) and ("error" in resp or "message" in resp):
        return False
    return True


def cmd_draft_publish(project: str, mr_num: str, draft_id: str | None = None) -> int:
    # Single draft — publish just that one.
    if draft_id:
        ok = _publish_one_draft(project, mr_num, draft_id)
        print(f"{'✅ Published' if ok else '❌ Failed to publish'} draft {draft_id} on MR !{mr_num}")
        return 0 if ok else 1

    # Publish ALL pending drafts ONE-BY-ONE — never via the `bulk_publish` POST.
    # bulk_publish is non-idempotent; `glab api` retries on 5xx, and a retried
    # bulk_publish re-runs server-side, DUPLICATING every thread while surfacing a
    # 500. The per-draft endpoint is safe: a retried publish of an already-published
    # draft 404s instead of duplicating. (Caused a triple-published review once.)
    drafts = api_call("GET", f"projects/{project}/merge_requests/{mr_num}/draft_notes")
    if isinstance(drafts, str):
        print(f"❌ {drafts}")
        return 1
    if not drafts:
        print("No pending draft notes to publish.")
        return 0

    ids = [d.get("id") for d in drafts]
    ok = 0
    for did in ids:
        if _publish_one_draft(project, mr_num, did):
            print(f"  ✅ Published draft {did}")
            ok += 1
        else:
            print(f"  ❌ Failed to publish draft {did}")

    # Post-publish reconciliation: no drafts should remain.
    remaining = api_call("GET", f"projects/{project}/merge_requests/{mr_num}/draft_notes")
    n_remaining = len(remaining) if isinstance(remaining, list) else "?"
    print(f"\nPublished {ok}/{len(ids)} draft(s); {n_remaining} still pending.")
    if isinstance(remaining, list) and remaining:
        print("⚠️  Some drafts remain — re-run `draft-publish` or inspect with `draft-list`.")
    return 0 if ok == len(ids) else 1


def cmd_draft_delete(project: str, mr_num: str, draft_ids: list[str]) -> int:
    ok = 0
    for did in draft_ids:
        resp = api_call("DELETE", f"projects/{project}/merge_requests/{mr_num}/draft_notes/{did}")
        if isinstance(resp, str) and "failed" in resp:
            print(f"  ❌ {did}: {resp}")
        else:
            print(f"  ✅ Deleted draft {did}")
            ok += 1
    print(f"\nDeleted {ok}/{len(draft_ids)}")
    return 0 if ok == len(draft_ids) else 1


def cmd_delete(project: str, mr_num: str, note_ids: list[str]) -> int:
    ok = 0
    for nid in note_ids:
        resp = api_call("DELETE", f"projects/{project}/merge_requests/{mr_num}/notes/{nid}")
        if isinstance(resp, str) and "failed" in resp:
            print(f"  ❌ {nid}: {resp}")
        else:
            print(f"  ✅ Deleted note {nid}")
            ok += 1
    print(f"\nDeleted {ok}/{len(note_ids)}")
    return 0 if ok == len(note_ids) else 1


def _find_draft(project: str, mr_num: str, note_id: str) -> dict | None:
    """Return the draft-note dict if `note_id` is a pending draft, else None.

    Draft notes and published notes live in SEPARATE id namespaces, so the id
    alone is ambiguous — check the draft_notes collection to disambiguate.
    """
    drafts = api_call("GET", f"projects/{project}/merge_requests/{mr_num}/draft_notes")
    if isinstance(drafts, list):
        for d in drafts:
            if str(d.get("id")) == str(note_id):
                return d
    return None


def cmd_update(project: str, mr_num: str, note_id: str, new_body: str) -> int:
    draft = _find_draft(project, mr_num, note_id)

    if draft is not None:
        # A draft note lives under /draft_notes, NOT /notes — a PUT to /notes/{id}
        # 404s for a draft id. And GitLab treats the draft PUT as a full replace:
        # sending a bare {note} NULLS the position object, unanchoring an inline
        # draft so the UI stops rendering it. Re-send the existing position to
        # keep the anchor. (General/non-inline drafts have no position — skip it.)
        payload: dict = {"note": new_body}
        # A general draft still returns a position: all nulls but position_type "text".
        # Re-sending that stub 400s, so only an anchored (path-bearing) position goes back.
        pos = draft.get("position")
        if pos and (pos.get("new_path") or pos.get("old_path")):
            payload["position"] = {k: v for k, v in pos.items() if v is not None}
        resp = api_call("PUT", f"projects/{project}/merge_requests/{mr_num}/draft_notes/{note_id}", payload)
        kind = "draft"
    else:
        resp = api_call("PUT", f"projects/{project}/merge_requests/{mr_num}/notes/{note_id}", {"body": new_body})
        kind = "note"

    if isinstance(resp, str):
        print(f"❌ {resp}")
        return 1
    if isinstance(resp, dict) and ("error" in resp or "message" in resp):
        print(f"❌ {resp.get('error') or resp.get('message')}")
        return 1

    # For an inline draft, confirm the anchor survived — line_code goes null if the
    # position was dropped, which is the exact corruption this path exists to prevent.
    if kind == "draft" and (draft.get("position") or {}).get("new_path") \
            and isinstance(resp, dict) and resp.get("line_code") is None:
        print(f"⚠️  Updated draft {note_id}, but its inline anchor was lost. "
              f"Delete it and recreate via post-inline-comment.py instead.")
        return 1

    print(f"✅ Updated {kind} {note_id}")
    return 0


def main() -> int:
    exit_code = dispatch()
    if exit_code == 0 and len(sys.argv) > 2 and sys.argv[2] in WRITE_ACTIONS:
        project = get_project_path()
        if project:
            refresh_watched_mr(project, sys.argv[1])
    return exit_code


def dispatch() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 1

    mr_num = sys.argv[1]
    action = sys.argv[2]

    project = get_project_path()
    if not project:
        print("❌ Could not determine GitLab project from the `origin` remote. "
              "Run this from inside a GitLab repo checkout.")
        return 1

    starts_new_comment = action == "create" or (action == "reply" and "--draft" in sys.argv)
    if starts_new_comment and ALLOW_CLOSED_FLAG not in sys.argv:
        refusal = closed_mr_message(fetch_mr_state(project, mr_num), mr_num)
        if refusal:
            print(refusal)
            return 1

    if action == "list":
        mine_only = "--mine" in sys.argv
        inline_only = "--inline" in sys.argv
        return cmd_list(project, mr_num, mine_only, inline_only)

    elif action == "threads":
        return cmd_threads(project, mr_num, "--unresolved" in sys.argv)

    elif action in ("reply", "resolve", "unresolve"):
        positional = [a for a in sys.argv[3:] if not a.startswith("--")]
        if not positional:
            print(f"❌ Usage: manage-mr-notes.py <MR> {action} <DISCUSSION_ID> ...")
            return 1
        discussion_id = positional[0]
        if action == "resolve":
            return cmd_resolve(project, mr_num, discussion_id, True)
        if action == "unresolve":
            return cmd_resolve(project, mr_num, discussion_id, False)
        # reply
        if "--file" in sys.argv:
            idx = sys.argv.index("--file")
            if idx + 1 >= len(sys.argv):
                print("❌ --file needs a path")
                return 1
            body = Path(sys.argv[idx + 1]).read_text(encoding="utf-8")
        else:
            body = " ".join(positional[1:])
        if has_autolink_refs(body):
            return 1
        return cmd_reply(project, mr_num, discussion_id, body, draft="--draft" in sys.argv)

    elif action == "create":
        if "--file" in sys.argv:
            idx = sys.argv.index("--file")
            if idx + 1 >= len(sys.argv):
                print("❌ --file needs a path")
                return 1
            body = Path(sys.argv[idx + 1]).read_text(encoding="utf-8")
        else:
            body = " ".join(a for a in sys.argv[3:] if not a.startswith("--"))
        if has_autolink_refs(body):
            return 1
        return cmd_create(project, mr_num, body, thread="--thread" in sys.argv, draft="--draft" in sys.argv)

    elif action == "draft-list":
        return cmd_draft_list(project, mr_num)

    elif action == "draft-publish":
        ids = [a for a in sys.argv[3:] if not a.startswith("--")]
        return cmd_draft_publish(project, mr_num, ids[0] if ids else None)

    elif action == "draft-delete":
        ids = [a for a in sys.argv[3:] if not a.startswith("--")]
        if not ids:
            print("❌ Provide at least one draft note ID to delete")
            return 1
        return cmd_draft_delete(project, mr_num, ids)

    elif action == "delete":
        note_ids = [a for a in sys.argv[3:] if not a.startswith("--")]
        if not note_ids:
            print("❌ Provide at least one note ID to delete")
            return 1
        return cmd_delete(project, mr_num, note_ids)

    elif action == "update":
        if len(sys.argv) < 5:
            print("❌ Usage: manage-mr-notes.py <MR> update <NOTE_ID> (--file <PATH> | <BODY>)")
            return 1
        note_id = sys.argv[3]
        if "--file" in sys.argv:
            idx = sys.argv.index("--file")
            if idx + 1 >= len(sys.argv):
                print("❌ --file needs a path")
                return 1
            new_body = Path(sys.argv[idx + 1]).read_text(encoding="utf-8")
        else:
            new_body = " ".join(a for a in sys.argv[4:] if a != ALLOW_FLAG)
        if has_autolink_refs(new_body):
            return 1
        return cmd_update(project, mr_num, note_id, new_body)

    else:
        print(f"❌ Unknown action: {action}")
        print(__doc__)
        return 1


if __name__ == "__main__":
    sys.exit(main())
