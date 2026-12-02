#!/usr/bin/env -S uv run python3
"""
Fetch GitLab MR diff and metadata for Claude Code review.

Usage: ./fetch-mr.py <MR_NUMBER> [TICKET_ID]

Examples:
  ./fetch-mr.py 1234              # Saves to CR-MANUAL folder
  ./fetch-mr.py 1234 PROJ-1234     # Saves to PROJ-1234/CR folder
"""

import sys
import json
import re
import subprocess
import os
from datetime import datetime
from pathlib import Path


def _origin_path() -> str:
    """Project path from the origin remote, scheme/host and .git stripped.
    e.g. git@gitlab.example.com:group/sub/my-app.git → group/sub/my-app"""
    url = run_command(["git", "remote", "get-url", "origin"]).stdout.strip()
    if not url:
        return ""
    path = re.sub(r'^(git@[^:]+:|https?://[^/]+/)', '', url)
    return re.sub(r'\.git$', '', path)


def project_slug() -> str:
    """Repo leaf name, e.g. my-app. Namespaces per-project MR artifacts —
    GitLab MR IIDs are per-project and collide across repos otherwise."""
    path = _origin_path()
    return path.rsplit('/', 1)[-1] if path else "unknown-project"


def project_path_encoded() -> str | None:
    """URL-encoded full project path for glab api calls
    (e.g. group%2Fsub%2Fmy-app). None if undeterminable."""
    path = _origin_path()
    return path.replace('/', '%2F') if path else None


def print_header(text: str) -> None:
    """Print a formatted header."""
    print("━" * 50)
    print(f"  {text}")
    print("━" * 50)
    print()


def run_command(cmd: list[str], capture_output: bool = True) -> subprocess.CompletedProcess:
    """Run a shell command and return the result."""
    return subprocess.run(
        cmd,
        capture_output=capture_output,
        text=True,
        check=False
    )


def fetch_mr_metadata(mr_num: str) -> dict | None:
    """Fetch MR metadata using glab CLI."""
    print("📄 Fetching MR metadata...")

    result = run_command(["glab", "mr", "view", mr_num, "--output", "json"])

    if result.returncode != 0:
        print(f"❌ Failed to fetch MR metadata: {result.stderr}")
        return None

    try:
        data = json.loads(result.stdout)
        print("✅ Metadata fetched")
        return data
    except json.JSONDecodeError as e:
        print(f"❌ Failed to parse MR metadata: {e}")
        return None


def fetch_mr_diff(mr_num: str, target_branch: str = "master") -> str | None:
    """Fetch MR diff using git.

    Fetches origin's target branch first to ensure an accurate merge-base,
    then fetches the MR ref. This prevents stale local branches from
    polluting the diff with already-merged master changes.
    """
    print("🔍 Fetching MR diff from GitLab...")

    # Check if we're in a git repository
    result = run_command(["git", "rev-parse", "--git-dir"])
    if result.returncode != 0:
        print("❌ Error: Not in a git repository")
        print("   Please run this from the repository directory")
        return None

    # Fetch target branch first so origin/{target_branch} is up to date
    print(f"   Fetching origin/{target_branch}...")
    result = run_command(["git", "fetch", "origin", target_branch])
    if result.returncode != 0:
        # Try 'main' as fallback
        if target_branch != "main":
            target_branch = "main"
            print(f"   Retrying with origin/{target_branch}...")
            result = run_command(["git", "fetch", "origin", target_branch])
        if result.returncode != 0:
            print(f"❌ Could not fetch target branch: {result.stderr}")
            return None

    # Fetch the MR ref (must be AFTER target branch so FETCH_HEAD points to MR)
    print(f"   Fetching refs/merge-requests/{mr_num}/head...")
    result = run_command([
        "git", "fetch", "origin", f"refs/merge-requests/{mr_num}/head"
    ])

    if result.returncode != 0:
        print(f"❌ Failed to fetch MR branch: {result.stderr}")
        return None

    print("✅ Successfully fetched MR branch")

    # Diff against origin/{target_branch} — NOT the local branch which may be stale
    diff_base = f"origin/{target_branch}"
    print(f"   Generating diff against {diff_base}...")
    print("   Excluding: pro/public/js/* (minified bundles)")
    result = run_command([
        "git", "diff", f"{diff_base}...FETCH_HEAD",
        "--", ".",
        ":(exclude)pro/public/js/*.js",
        ":(exclude)pro/public/js/*.js.map"
    ])

    if result.returncode != 0:
        print(f"❌ Failed to generate diff: {result.stderr}")
        return None

    if not result.stdout:
        print("⚠️  Warning: Diff is empty")
        print("   This might mean the MR has no changes or has been merged")
        return None

    return result.stdout


def fetch_mr_discussions(mr_num: str) -> list | None:
    """Fetch MR discussions (comments and inline comments) using glab CLI."""
    print("💬 Fetching MR discussions...")

    proj = project_path_encoded()
    if not proj:
        print("⚠️  Could not determine GitLab project from the origin remote")
        return None
    result = run_command([
        "glab", "api", f"/projects/{proj}/merge_requests/{mr_num}/discussions",
        "--paginate"
    ])

    if result.returncode != 0:
        print(f"⚠️  Could not fetch discussions: {result.stderr}")
        return None

    try:
        discussions = json.loads(result.stdout)
        print(f"✅ Fetched {len(discussions)} discussion threads")
        return discussions
    except json.JSONDecodeError as e:
        print(f"⚠️  Failed to parse discussions: {e}")
        return None


def cached_description_body(path: Path) -> str | None:
    """Extract the `## Description` body from a previously saved description file."""
    if not path.exists():
        return None

    text = path.read_text(encoding='utf-8')
    marker = '\n## Description\n\n'
    start = text.find(marker)
    if start == -1:
        return None

    body = text[start + len(marker):]
    end = body.find('\n\n---\n\n## Comments & Discussions\n')
    return (body[:end] if end != -1 else body).strip()


def archive_description_if_changed(desc_file: Path, new_description: str) -> Path | None:
    """Version the cached description, but only when the MR body actually changed.

    Authors rewrite descriptions between review passes often enough that the old text is
    part of the review record, and rarely enough that versioning every fetch would bury
    the folder. Only the body is compared — the `Updated` timestamp in the file moves on
    any MR activity, so a whole-file diff would always report a change.
    """
    cached = cached_description_body(desc_file)
    if cached is None or cached == (new_description or '').strip():
        return None

    n = 1
    while (archived := desc_file.with_name(f"{desc_file.stem}.v{n}.md")).exists():
        n += 1

    desc_file.rename(archived)
    return archived


def save_mr_description(metadata: dict, discussions: list | None, output_file: Path) -> None:
    """Save MR metadata and discussions as markdown file."""
    with open(output_file, 'w', encoding='utf-8') as f:
        # Title
        f.write(f"# {metadata['title']}\n\n")

        # Metadata
        f.write(f"**Author:** {metadata['author']['name']}\n")
        f.write(f"**Created:** {metadata['created_at']}\n")
        f.write(f"**Updated:** {metadata['updated_at']}\n")
        f.write(f"**Branch:** {metadata['source_branch']} → {metadata['target_branch']}\n")
        f.write(f"**State:** {metadata['state']}\n")

        if metadata.get('has_conflicts'):
            f.write("**⚠️ Has Conflicts:** Yes\n")

        if pipeline := metadata.get('pipeline'):
            status = pipeline.get('status', 'unknown')
            f.write(f"**Pipeline:** {status}\n")

        f.write(f"**URL:** {metadata['web_url']}\n\n")

        # Description
        f.write("## Description\n\n")
        description = (metadata.get('description') or '').strip()
        f.write(description if description else 'No description provided.')
        f.write('\n\n')

        # Comments and Discussions
        if discussions:
            f.write("---\n\n")
            f.write("## Comments & Discussions\n\n")

            non_system_discussions = [
                d for d in discussions
                if d.get('notes') and not all(n.get('system', False) for n in d['notes'])
            ]

            if non_system_discussions:
                f.write(f"**Total:** {len(non_system_discussions)} discussion threads\n\n")

                for disc in non_system_discussions:
                    notes = disc.get('notes', [])
                    if not notes:
                        continue

                    first_note = notes[0]

                    # Check if it's an inline comment (has position info)
                    position = first_note.get('position')
                    if position:
                        file_path = position.get('new_path') or position.get('old_path', 'unknown')
                        line = position.get('new_line') or position.get('old_line', '?')
                        f.write(f"### 📍 {file_path}:{line}\n\n")
                    else:
                        f.write(f"### 💬 General Discussion\n\n")

                    # Write all notes in the thread
                    for note in notes:
                        if note.get('system'):
                            continue

                        author = note.get('author', {}).get('name', 'Unknown')
                        created = note.get('created_at', '')
                        body = note.get('body', '').strip()
                        resolved = note.get('resolved', False)

                        f.write(f"**{author}** • {created}")
                        if resolved:
                            f.write(" • ✅ Resolved")
                        f.write("\n\n")
                        f.write(f"{body}\n\n")

                    f.write("---\n\n")
            else:
                f.write("*No comments yet*\n\n")


def main() -> int:
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Usage: fetch-mr.py <MR_NUMBER> [TICKET_ID]")
        print()
        print("Examples:")
        print("  fetch-mr.py 1234              # Saves to CR-MANUAL folder")
        print("  fetch-mr.py 1234 PROJ-1234     # Saves to PROJ-1234/CR folder")
        return 1

    mr_num = sys.argv[1]
    ticket = sys.argv[2] if len(sys.argv) > 2 else None

    # Determine output directory
    month = datetime.now().strftime("%Y-%m")
    work_plans_dir = Path(os.environ.get("WORK_PLANS_DIR", Path.home() / ".local" / "share" / "work-plans")).expanduser()
    if ticket:
        output_dir = work_plans_dir / month / ticket / "CR"
    else:
        output_dir = work_plans_dir / month / "CR-MANUAL"
    output_dir.mkdir(parents=True, exist_ok=True)

    # Project-prefixed so MR IIDs don't collide across repos (see conventions.md "Project scoping")
    slug = project_slug()
    diff_file = output_dir / f"mr-{slug}-{mr_num}.diff"
    desc_file = output_dir / f"mr-{slug}-{mr_num}.description.md"

    print_header("GitLab MR Diff Fetcher for Claude Code Review")
    print(f"📋 MR Number: {mr_num}")
    print(f"📁 Save Location: {diff_file}")
    print(f"📄 Description: {desc_file}")
    print()

    # Fetch MR metadata
    metadata = fetch_mr_metadata(mr_num)
    if not metadata:
        return 1

    # Fetch discussions (comments)
    discussions = fetch_mr_discussions(mr_num)

    # Fetch diff (use target branch from MR metadata)
    target_branch = metadata.get('target_branch', 'master')
    diff_content = fetch_mr_diff(mr_num, target_branch)
    if not diff_content:
        return 1

    # Save diff
    with open(diff_file, 'w', encoding='utf-8') as f:
        f.write(diff_content)

    lines = len(diff_content.splitlines())
    size_mb = len(diff_content.encode('utf-8')) / (1024 * 1024)
    print(f"✅ Diff saved: {lines} lines, {size_mb:.1f}MB")

    # Save description with discussions, versioning the previous one if the body changed
    if archived := archive_description_if_changed(desc_file, metadata.get('description') or ''):
        print(f"📦 MR description changed since last fetch — archived to {archived.name}")

    save_mr_description(metadata, discussions, desc_file)
    print("✅ Description & discussions saved")

    print()
    print_header("✨ Ready for review! Run:")
    print()
    print(f"   /task-code-review {mr_num}")
    print()
    print("━" * 50)

    return 0


if __name__ == "__main__":
    sys.exit(main())
