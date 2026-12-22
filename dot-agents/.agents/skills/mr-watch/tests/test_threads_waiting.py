"""threads_waiting: which threads wait on my reply. Runs mr-watch against a fake glab; nothing is spoken."""
import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "mr-watch"

# Answers each API path from a file; discussions come back as one JSON array per page, like glab --paginate.
FAKE_GLAB = r"""#!/usr/bin/env bash
path="${!#}"
case "$path" in
  user) echo '{"username": "me"}' ;;
  */discussions*) [[ " $* " == *" --paginate "* ]] && cat "$FIX/pages" || head -1 "$FIX/pages" ;;
  */approvals) echo '{"approved_by": [], "approvals_left": 1}' ;;
  */commits*) echo '[{"id": "abc", "title": "x", "message": "x"}]' ;;
  *merge_requests/1) cat "$FIX/mr" ;;
  *) echo '[]' ;;
esac
"""


def note(id, who, body="text", resolved=False, resolvable=True, **extra):
    n = {"id": id, "author": {"username": who, "name": f"{who.title()} Surname"}, "body": body, "system": False,
         "resolvable": resolvable, "created_at": f"2026-12-01T10:{id // 60:02d}:{id % 60:02d}.000Z", **extra}
    if resolvable:
        n["resolved"] = resolved
    return n


@pytest.fixture
def run(tmp_path):
    def _run(pages, mr_author="anna"):
        (tmp_path / "bin").mkdir()
        glab = tmp_path / "bin" / "glab"
        glab.write_text(FAKE_GLAB)
        glab.chmod(0o755)
        (tmp_path / "conf").mkdir()
        (tmp_path / "conf" / "config.json").write_text(json.dumps({
            "enabled": False, "forges": ["gitlab"], "interval_minutes": 3,
            "speak_hours": {"days": "1-5", "from": "08:00", "to": "19:00"},
            "watch": {"own_open_mrs": False, "review_requests": False, "commented_mrs": False, "authors": {},
                      "mrs": ["g/p!1"], "chains": [], "ignore": []}}))
        (tmp_path / "pages").write_text("\n".join(json.dumps([{"id": "d", "notes": t} for t in p]) for p in pages))
        (tmp_path / "mr").write_text(json.dumps({
            "iid": 1, "state": "opened", "title": "T", "author": {"username": mr_author, "name": "Author X"},
            "sha": "abc", "draft": False, "has_conflicts": False, "detailed_merge_status": "not_approved",
            "blocking_discussions_resolved": False, "reviewers": [], "target_branch": "master",
            "source_branch": "ftr", "references": {"full": "g/p!1"}}))
        env = dict(os.environ, PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}", FIX=str(tmp_path),
                   MR_WATCH_CONFIG_DIR=str(tmp_path / "conf"), MR_WATCH_STATE_DIR=str(tmp_path / "state"),
                   MR_WATCH_NO_SAY="1")

        def cli(*args):
            r = subprocess.run([str(SCRIPT), *args], env=env, capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
            return r.stdout
        cli("tick", "--now")
        return json.loads(cli("get", "g/p!1", "--fresh")), cli("todo")
    return _run


@pytest.mark.parametrize("thread, mr_author, waits", [
    pytest.param([note(1, "me"), note(2, "anna")], "anna", True, id="reply in a thread of mine"),
    pytest.param([note(1, "anna")], "me", True, id="new thread on my MR"),
    pytest.param([note(1, "anna")], "anna", False, id="a thread I am not in"),
    pytest.param([note(1, "anna"), note(2, "me")], "me", False, id="I spoke last"),
    pytest.param([note(1, "me", resolved=True), note(2, "anna", resolved=True)], "anna", False, id="resolved"),
    pytest.param([note(1, "anna", resolvable=False)], "me", False, id="plain comment, not a thread"),
    pytest.param([note(1, "review_bot")], "me", False, id="bot thread"),
    pytest.param([note(1, "anna"), note(2, "me"), note(3, "review_bot")], "me", False, id="bot after my reply"),
    pytest.param([note(1, "anna"), note(2, "me"), note(3, "anna", system=True, resolvable=False)], "me", False,
                 id="system note after my reply"),
])
def test_which_threads_wait(run, thread, mr_author, waits):
    entry, todo = run([[thread]], mr_author)
    assert len(entry["threads_waiting"]) == int(waits)
    assert ("Threads waiting on your reply:" in todo) == waits
    assert ("Nothing waits on you." in todo) == (not waits)


def test_entry_and_todo_name_the_last_reply(run):
    entry, todo = run([[[note(1, "me", "question"), note(2, "anna", "fixed,\n  thanks")]]])
    assert entry["threads_waiting"] == [{"note": 2, "who": "Anna", "at": 1796119202, "text": "fixed, thanks"}]
    assert "g/p!1  Anna" in todo and "Your reply: 1 to Anna" in todo


def test_threads_on_later_pages_count_and_pages_may_contain_bracket_pairs(run):
    entry, todo = run([[[note(1, "me"), note(2, "anna", "see [a][b]")]], [[note(3, "me"), note(4, "zane")]]])
    assert [t["who"] for t in entry["threads_waiting"]] == ["Anna", "Zane"]
    assert "2 threads wait on your reply, on 1." in todo


def test_notes_stay_the_newest_100(run):
    # the newest note sits in the oldest thread, as after a late reply
    threads = [[note(1, "anna"), note(500, "anna")]] + [[note(i, "anna")] for i in range(2, 121)]
    entry, _ = run([threads])
    ids = [int(n["id"]) for n in entry["notes"]]
    assert ids == [500] + list(range(120, 21, -1))
