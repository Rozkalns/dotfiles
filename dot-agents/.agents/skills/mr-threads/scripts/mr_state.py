"""Refuse to start new comments on an MR that is no longer open.

A review can take hours; the MR may merge in the meantime. Drafts staged on a merged MR
sit unsubmitted and unseen (MR !8291, 2026-12-09), and a new thread there is easy to miss.
Replies to existing threads stay allowed: closing them out after a merge is normal.
"""

import json
import shutil
import subprocess
import urllib.parse

ALLOW_CLOSED_FLAG = "--allow-closed"


def closed_mr_message(state: str | None, mr_num: str) -> str | None:
    """The refusal to print, or None when the MR is open (or its state is unknown)."""
    if state in (None, "opened"):
        return None
    return (
        f"❌ MR !{mr_num} is {state} – new comments there would go unseen. Nothing was posted.\n"
        f"   Tell the author directly instead, or pass {ALLOW_CLOSED_FLAG} to post anyway."
    )


def fetch_mr_state(project: str, mr_num: str) -> str | None:
    """`opened`, `merged`, `closed` or `locked`; None when GitLab can't be asked."""
    result = subprocess.run(
        ["glab", "api", f"projects/{project}/merge_requests/{mr_num}"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        return None
    try:
        return json.loads(result.stdout).get("state")
    except json.JSONDecodeError:
        return None


def watch_for_draft_reminders(mr_num: str) -> None:
    """Ask mr-watch, when installed, to watch the MR: it says when staged drafts stay unsubmitted.

    Without it, an MR where you are not the reviewer is not watched at all. Runs in the
    repo's checkout, so `!N` resolves against its `origin`.
    """
    if not shutil.which("mr-watch"):
        return
    result = subprocess.run(["mr-watch", "add", f"!{mr_num}"], capture_output=True, text=True, check=False)
    if result.returncode == 0:
        print(f"   🔔 mr-watch will remind you while the drafts on !{mr_num} are not submitted.")


def refresh_watched_mr(project: str, mr_num: str) -> None:
    """After a write, ask mr-watch, when installed, to poll the MR again, so its state shows the change.

    Optional: nothing happens without mr-watch, or when it does not watch this MR – a reply must
    not start watching an MR. It never fails the write it follows. `project` is URL-encoded.
    """
    if not shutil.which("mr-watch"):
        return
    ref = f"{urllib.parse.unquote(project)}!{mr_num}"
    listed = subprocess.run(["mr-watch", "list", "--json"], capture_output=True, text=True, check=False)
    try:
        watched = any(entry.get("ref") == ref for entry in json.loads(listed.stdout).get("mrs", []))
    except (json.JSONDecodeError, AttributeError):
        return
    if watched:
        subprocess.run(["mr-watch", "get", ref, "--fresh"], capture_output=True, text=True, check=False)
