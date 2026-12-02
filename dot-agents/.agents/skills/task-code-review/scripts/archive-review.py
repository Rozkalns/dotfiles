#!/usr/bin/env python3
"""Archive the current review pass before a re-review overwrites it.

Reviews are versioned `.latest` / `.vN` (see "Review versioning" in the work-items
`conventions.md`). This renames the existing pass to the next free version so the new one
can be written to `.latest.md`.

Also performs the lazy migration off the pre-versioning name: a legacy `<base>.md` with no
`.latest.md` beside it is archived just the same, and the caller writes `.latest.md` after.

Usage:
  archive-review.py <path-to-review.latest.md>
  archive-review.py <path-to-review.latest.md> --dry-run

Exits 0 whether or not anything was archived — a first review has nothing to move. Prints
the archived path on stdout when it moved a file, nothing when it didn't.
"""

import sys
from pathlib import Path


def legacy_name(latest: Path) -> Path:
    """`…review.latest.md` -> `…review.md`, the name used before versioning existed."""
    return latest.with_name(latest.name.replace(".latest.md", ".md"))


def next_free_version(latest: Path) -> Path:
    """First `<base>.vN.md` that does not exist yet. Never reuses a version."""
    base = latest.name.removesuffix(".latest.md")
    n = 1
    while (candidate := latest.with_name(f"{base}.v{n}.md")).exists():
        n += 1
    return candidate


def archive(latest: Path, dry_run: bool = False) -> Path | None:
    if latest.exists():
        current = latest
    elif (legacy := legacy_name(latest)).exists():
        current = legacy
    else:
        return None

    target = next_free_version(latest)
    if not dry_run:
        current.rename(target)
    return target


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    dry_run = "--dry-run" in sys.argv

    if len(args) != 1:
        print(__doc__)
        return 1

    latest = Path(args[0]).expanduser()
    if not latest.name.endswith(".latest.md"):
        print(f"❌ Expected a path ending in '.latest.md', got: {latest.name}", file=sys.stderr)
        return 1

    archived = archive(latest, dry_run)
    if archived is None:
        print("ℹ️  No previous review to archive — this is the first pass.", file=sys.stderr)
        return 0

    verb = "Would archive" if dry_run else "📦 Archived"
    print(f"{verb} previous pass → {archived.name}", file=sys.stderr)
    print(archived)
    return 0


if __name__ == "__main__":
    sys.exit(main())
