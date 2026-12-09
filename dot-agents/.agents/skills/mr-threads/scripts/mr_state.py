"""Refuse to start new comments on an MR that is no longer open.

A review can take hours; the MR may merge in the meantime. Drafts staged on a merged MR
sit unsubmitted and unseen (MR !8291, 2026-12-09), and a new thread there is easy to miss.
Replies to existing threads stay allowed: closing them out after a merge is normal.
"""

import json
import shutil
import subprocess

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
