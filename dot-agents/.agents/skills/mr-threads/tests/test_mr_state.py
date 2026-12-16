#!/usr/bin/env -S uv run python3
"""Tests for closed_mr_message(): no new comments on an MR that is no longer open,
and for refresh_watched_mr(): mr-watch polls a watched MR again after a write.

Run: ./tests/test_mr_state.py   (or)   uv run python3 tests/test_mr_state.py

Regression: MR !8291 merged while two review drafts sat staged on it (2026-12-09).
"""
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mr_state  # noqa: E402
from mr_state import closed_mr_message, refresh_watched_mr  # noqa: E402


def test_open_mr_is_allowed():
    assert closed_mr_message("opened", "8291") is None


def test_unknown_state_is_allowed():
    # GitLab not reachable: the post itself will fail and say why.
    assert closed_mr_message(None, "8291") is None


def test_merged_closed_and_locked_mrs_are_refused():
    for state in ("merged", "closed", "locked"):
        message = closed_mr_message(state, "8291")
        assert message is not None and f"!8291 is {state}" in message and "--allow-closed" in message


def _run_with_watch_list(refs):
    """A subprocess.run stand-in: `mr-watch list --json` lists `refs`; every other call succeeds."""
    def run(args, **_kwargs):
        stdout = json.dumps({"mrs": [{"ref": r} for r in refs]}) if args[1:] == ["list", "--json"] else ""
        return subprocess.CompletedProcess(args, 0, stdout, "")
    return mock.Mock(side_effect=run)


def test_refresh_polls_a_watched_mr_by_its_full_ref():
    run = _run_with_watch_list(["group/project!8072"])
    with mock.patch.object(mr_state.shutil, "which", return_value="/bin/mr-watch"), \
            mock.patch.object(mr_state.subprocess, "run", run):
        refresh_watched_mr("group%2Fproject", "8072")
    assert [c.args[0] for c in run.call_args_list] == [
        ["mr-watch", "list", "--json"],
        ["mr-watch", "get", "group/project!8072", "--fresh"],
    ]


def test_refresh_does_not_start_watching_an_unwatched_mr():
    # `mr-watch get` adds an unknown MR to the watch list, so it must not be called here.
    run = _run_with_watch_list(["group/project!8551", "other/project!8072"])
    with mock.patch.object(mr_state.shutil, "which", return_value="/bin/mr-watch"), \
            mock.patch.object(mr_state.subprocess, "run", run):
        refresh_watched_mr("group%2Fproject", "8072")
    assert [c.args[0] for c in run.call_args_list] == [["mr-watch", "list", "--json"]]


def test_refresh_does_nothing_without_mr_watch():
    run = mock.Mock()
    with mock.patch.object(mr_state.shutil, "which", return_value=None), \
            mock.patch.object(mr_state.subprocess, "run", run):
        refresh_watched_mr("group%2Fproject", "8072")
    run.assert_not_called()


def test_refresh_survives_unreadable_watch_list():
    run = mock.Mock(return_value=subprocess.CompletedProcess([], 1, "not json", "boom"))
    with mock.patch.object(mr_state.shutil, "which", return_value="/bin/mr-watch"), \
            mock.patch.object(mr_state.subprocess, "run", run):
        refresh_watched_mr("group%2Fproject", "8072")
    assert run.call_count == 1


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} passed")
