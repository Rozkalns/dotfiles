#!/usr/bin/env -S uv run python3
"""Tests for find_autolink_refs(): prose that GitLab would render as reference chips.

Run: ./tests/test_gitlab_refs.py   (or)   uv run python3 tests/test_gitlab_refs.py

Regression: MR !7018 review comment "about ~70 ms" rendered label 70 (solution-design-l3).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from gitlab_refs import find_autolink_refs  # noqa: E402


def refs(body: str) -> list[str]:
    return [h.split()[0] for h in find_autolink_refs(body)]


def test_finds_each_reference_kind_in_prose():
    assert refs("With your timing (~70 ms per listener)") == ["~70"]
    assert refs("see item #3 and !6503, milestone %2, epic &4, snippet $5") == ["#3", "!6503", "%2", "&4", "$5"]


def test_ignores_inline_code_and_fenced_blocks():
    body = "Use `~70` or `!6503` here.\n\n```php\n$a = $b[#1] ?? ~5;\n```\n\nNothing else."
    assert refs(body) == []


def test_ignores_urls_paths_words_and_escapes():
    body = "https://x/-/merge_requests/7018#note_164121 and a/#12 and abc#12 and \\#12 and ~/code"
    assert refs(body) == []


def test_ignores_non_numeric_and_plain_symbols():
    assert refs("Approx ~ 70 ms, 100% done, a & b, #heading, wow!") == []


def test_reports_context():
    (hit,) = find_autolink_refs("the largest company has ~15 thousand users")
    assert hit.startswith("~15") and "largest company" in hit


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"✅ {name}")
            except AssertionError as e:
                failed += 1
                print(f"❌ {name}: {e}")
    sys.exit(1 if failed else 0)
