#!/usr/bin/env -S uv run python3
"""Regression tests for parse_review_md() body-boundary handling.

Run: ./tests/test_parse_review_md.py   (or)   uv run python3 tests/test_parse_review_md.py

Guards against the h3 footgun (backlog: parse-review-heading-boundaries):
each 📍 marker must post only its own finding's body, even when findings are
separated by `### N.` headings with no `---` between them.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "post_inline_comment", ROOT / "scripts" / "post-inline-comment.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "h3-boundaries.review.md"


def test_h3_headings_are_boundaries():
    comments = mod.parse_review_md(FIXTURE)

    assert len(comments) == 3, f"expected 3 comments, got {len(comments)}"

    # Marker 1: body must be ONLY the assignToCompany note, not finding 2's text.
    c1 = comments[0]
    assert c1["file"] == "src/Controller/CompanyController.php"
    assert c1["line"] == 42
    assert c1["old_line"] is False
    assert "assignToCompany" in c1["body"]
    assert "TachoController" not in c1["body"], "body bled into the next finding (h3 footgun)"
    assert "### 2." not in c1["body"]

    # Marker 2: only the constructor note.
    c2 = comments[1]
    assert c2["file"] == "src/Controller/TachoController.php"
    assert c2["line"] == 18
    assert "factory" in c2["body"]
    assert "Old-side" not in c2["body"]

    # Marker 3: old-side flag parsed.
    c3 = comments[2]
    assert c3["file"] == "src/Legacy/Old.php"
    assert c3["line"] == 7
    assert c3["old_line"] is True
    assert "dead branch" in c3["body"]


def test_blockquote_hash_is_not_a_boundary():
    """A `> ## x` line inside a blockquote body must not end the body."""
    import tempfile

    md = (
        "📍 **Start thread on:** `a/b.php`, line 3, new side\n"
        "Consider quoting the spec:\n"
        "> ## Heading inside a quote\n"
        "> still part of the same comment\n"
        "---\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".review.md", delete=False) as f:
        f.write(md)
        p = Path(f.name)
    try:
        comments = mod.parse_review_md(p)
        assert len(comments) == 1
        assert "still part of the same comment" in comments[0]["body"]
        assert "Heading inside a quote" in comments[0]["body"]
    finally:
        p.unlink()


def test_scaffolding_is_stripped():
    """Leading label + guard lines must not appear in the posted body."""
    import tempfile

    md = (
        "📍 **Start thread on:** `a/b.php`, line 3, new side\n"
        "**Inline thread text:**\n"
        "> ⌄ Do not paste this guard line\n"
        "> 📝 nor this one\n"
        "The actual finding the reviewer wrote.\n"
        "---\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".review.md", delete=False) as f:
        f.write(md)
        p = Path(f.name)
    try:
        comments = mod.parse_review_md(p)
        assert len(comments) == 1
        body = comments[0]["body"]
        assert body == "The actual finding the reviewer wrote.", repr(body)
        assert "Inline thread text" not in body
        assert "Do not paste" not in body
        assert "📝" not in body
    finally:
        p.unlink()


def test_only_one_label_line_stripped():
    """A second `**…:**` line is real content and must be kept."""
    import tempfile

    md = (
        "📍 **Start thread on:** `a/b.php`, line 3, new side\n"
        "**Inline thread text:**\n"
        "**Note:** keep this one.\n"
        "---\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".review.md", delete=False) as f:
        f.write(md)
        p = Path(f.name)
    try:
        comments = mod.parse_review_md(p)
        assert len(comments) == 1
        assert comments[0]["body"] == "**Note:** keep this one."
    finally:
        p.unlink()


def test_blank_lines_between_scaffolding_are_stripped():
    """Blanks interleaved between a label and guard lines must not block stripping."""
    import tempfile

    md = (
        "📍 **Start thread on:** `a/b.php`, line 3, new side\n"
        "**Inline thread text:**\n"
        "\n"
        "> ⌄ guard after a blank\n"
        "\n"
        "The actual finding.\n"
        "---\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".review.md", delete=False) as f:
        f.write(md)
        p = Path(f.name)
    try:
        comments = mod.parse_review_md(p)
        assert len(comments) == 1
        assert comments[0]["body"] == "The actual finding.", repr(comments[0]["body"])
    finally:
        p.unlink()


def test_hash_without_space_is_not_a_boundary():
    """`#tag` (no space after #) is body text, not a heading boundary."""
    import tempfile

    md = (
        "📍 **Start thread on:** `a/b.php`, line 3, new side\n"
        "See ticket #1234 and the #nospace marker below:\n"
        "#nospace stays in the body\n"
        "---\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".review.md", delete=False) as f:
        f.write(md)
        p = Path(f.name)
    try:
        comments = mod.parse_review_md(p)
        assert len(comments) == 1
        assert "#nospace stays in the body" in comments[0]["body"]
    finally:
        p.unlink()


def test_line_range_anchors_to_first_line():
    """A `lines N-M` range collapses to N."""
    import tempfile

    md = (
        "📍 **Post on:** `a/b.php`, lines 42-45\n"
        "Finding on a range.\n"
        "---\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".review.md", delete=False) as f:
        f.write(md)
        p = Path(f.name)
    try:
        comments = mod.parse_review_md(p)
        assert len(comments) == 1
        assert comments[0]["line"] == 42
    finally:
        p.unlink()


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except AssertionError as e:
                failures += 1
                print(f"FAIL {name}: {e}")
    print()
    print("OK" if not failures else f"{failures} test(s) failed")
    sys.exit(1 if failures else 0)
