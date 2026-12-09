#!/usr/bin/env -S uv run python3
"""Tests for closed_mr_message(): no new comments on an MR that is no longer open.

Run: ./tests/test_mr_state.py   (or)   uv run python3 tests/test_mr_state.py

Regression: MR !8291 merged while two review drafts sat staged on it (2026-12-09).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from mr_state import closed_mr_message  # noqa: E402


def test_open_mr_is_allowed():
    assert closed_mr_message("opened", "8291") is None


def test_unknown_state_is_allowed():
    # GitLab not reachable: the post itself will fail and say why.
    assert closed_mr_message(None, "8291") is None


def test_merged_closed_and_locked_mrs_are_refused():
    for state in ("merged", "closed", "locked"):
        message = closed_mr_message(state, "8291")
        assert message is not None and f"!8291 is {state}" in message and "--allow-closed" in message


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} passed")
