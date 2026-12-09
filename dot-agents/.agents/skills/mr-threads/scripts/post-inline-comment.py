#!/usr/bin/env -S uv run python3
"""
Post inline diff comments (threads) on GitLab merge requests.

Usage:
  post-inline-comment.py <MR_NUMBER> --from-review <REVIEW_MD>
  post-inline-comment.py <MR_NUMBER> --from-json <JSON_FILE>
  post-inline-comment.py <MR_NUMBER> <FILE_PATH> <LINE> <BODY>

Review mode:
  Parses a .review.md for findings marked with:
    📍 **Start thread on:** `path/to/File.php`, line 42, new side

  ./post-inline-comment.py 5629 --from-review mr-5629.review.md

JSON mode:
  [{"file": "path/to/file", "line": 8, "body": "Comment text"}]

Single comment:
  ./post-inline-comment.py 5629 path/to/file 8 "Comment text"

Options:
  --dry-run     Preview without posting
  --old-line    Comment on old (left) side of the diff
  --one         Post only the Nth comment (1-based): --one 2
  --allow-refs  Post bodies with ~N / #N / !N / %N / &N / $N outside code. Without it
                the run stops before posting, because GitLab turns them into chips
                ("~70 ms" renders as label 70).
  --allow-closed  Post on a merged or closed MR. Without it the run stops before
                posting (also on --dry-run), because comments there go unseen.
  --publish     Post immediately-published discussion threads (old behavior).
                DEFAULT (no flag) stages PENDING DRAFT notes — one batched review
                the author sees as a single review, submittable from the UI
                (with "Request changes"). Publish staged drafts headless with:
                  manage-mr-notes.py <MR> draft-publish

Requires: glab CLI authenticated with GitLab.
"""

import re
import sys
import json
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gitlab_refs import ALLOW_FLAG, find_autolink_refs, print_fix_hint, report  # noqa: E402
from mr_state import ALLOW_CLOSED_FLAG, closed_mr_message, fetch_mr_state, watch_for_draft_reminders  # noqa: E402

MAX_LINE_SHIFT = 3


def get_gitlab_token() -> str | None:
    result = subprocess.run(
        ["glab", "auth", "status", "-t"],
        capture_output=True, text=True, check=False
    )
    output = result.stdout + result.stderr
    for line in output.splitlines():
        if "Token found" in line or "Token:" in line:
            return line.split(":", 1)[1].strip()
    return None


def get_project_path() -> str | None:
    """URL-encoded GitLab project path, derived from the `origin` git remote.

    Works for any GitLab repo and nesting depth — nothing is hardcoded.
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


def get_mr_diff_shas(mr_num: str) -> dict | None:
    project = get_project_path()
    if not project:
        print("❌ Could not determine GitLab project from the `origin` remote. "
              "Run this from inside a GitLab repo checkout.")
        return None
    result = subprocess.run(
        ["glab", "api", f"projects/{project}/merge_requests/{mr_num}/versions"],
        capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        print(f"❌ Failed to fetch MR versions: {result.stderr}")
        return None
    try:
        versions = json.loads(result.stdout)
        if not versions:
            print("❌ No diff versions found for this MR")
            return None
        latest = versions[0]
        return {
            "base_sha": latest["base_commit_sha"],
            "head_sha": latest["head_commit_sha"],
            "start_sha": latest["start_commit_sha"],
        }
    except (json.JSONDecodeError, KeyError) as e:
        print(f"❌ Failed to parse MR versions: {e}")
        return None


_LABEL_RE = re.compile(r"^\s*\*\*[^*]+:\*\*\s*$")       # bold-only label, e.g. **Inline thread text:**
_GUARD_RE = re.compile(r"^\s*>\s*[⌄📝]")                 # author-facing blockquote guard lines


def _strip_scaffolding(body_lines: list[str]) -> list[str]:
    """Drop author-facing scaffolding from the top of a collected comment body.

    Removes leading blank lines, at most one leading bold-only label line
    (`**…:**`), and any leading `> ⌄` / `> 📝` guard lines — none of which
    are meant to appear in the posted GitLab comment.
    """
    out = list(body_lines)
    label_stripped = False
    while out:
        first = out[0]
        if first.strip() == "":
            out.pop(0)
            continue
        if not label_stripped and _LABEL_RE.match(first):
            out.pop(0)
            label_stripped = True
            continue
        if _GUARD_RE.match(first):
            out.pop(0)
            continue
        break
    return out


def parse_review_md(path: Path) -> list[dict]:
    """Parse a .review.md file for findings with placement markers."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    marker_re = re.compile(
        r"📍\s+\*\*(?:Start thread on|Post on):\*\*\s+`([^`]+)`"
        r",\s+lines?\s+(\d+)(?:\s*[-–]\s*\d+)?"
        r"(?:,?\s+(new|old)\s+side)?"
    )

    comments: list[dict] = []
    i = 0
    while i < len(lines):
        m = marker_re.search(lines[i])
        if not m:
            i += 1
            continue

        file_path = m.group(1)
        # A range like "lines 42-45" anchors to its first line; the end is discarded
        # (GitLab inline threads attach to a single line).
        line_num = int(m.group(2))
        side = m.group(3) or "new"

        body_lines: list[str] = []
        j = i + 1
        while j < len(lines):
            if marker_re.search(lines[j]):
                break
            # Any Markdown heading (h1–h6) or a horizontal rule ends the body.
            # Anchored to line start so a `> ## x` inside a blockquote is not a boundary.
            if re.match(r"^#{1,6}\s", lines[j]) or lines[j].strip() == "---":
                break
            body_lines.append(lines[j])
            j += 1

        body = "\n".join(_strip_scaffolding(body_lines)).strip()
        if body:
            comments.append({
                "file": file_path,
                "line": line_num,
                "body": body,
                "old_line": side == "old",
            })
        i = j

    return comments


def _do_post(token: str, mr_num: str, payload: dict, draft: bool = True) -> dict | str:
    """POST one comment. Default posts a pending draft note (batched review);
    `draft=False` posts an immediately-published discussion thread."""
    project = get_project_path()
    if not project:
        return "Could not determine GitLab project from the `origin` remote."
    endpoint = "draft_notes" if draft else "discussions"
    result = subprocess.run(
        [
            "glab", "api",
            "--method", "POST",
            "--header", "Content-Type: application/json",
            f"projects/{project}/merge_requests/{mr_num}/{endpoint}",
            "--input", "-",
        ],
        input=json.dumps(payload),
        capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        # glab returns non-zero on HTTP 4xx but still prints the JSON error body;
        # prefer that so position/line errors can drive the retry logic.
        body = result.stdout.strip()
        if body:
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                pass
        return f"glab api failed: {result.stderr.strip() or body}"
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return f"unexpected response: {result.stdout[:200]}"


def _is_line_code_error(resp: dict) -> bool:
    if not isinstance(resp, dict):
        return False
    # Draft-note and discussion position failures surface differently; catch both.
    error = str(resp.get("error") or resp.get("message", ""))
    return "line_code" in error or "position" in error or "line" in error.lower()


def _delete_draft(mr_num: str, draft_id: int) -> None:
    """Discard a draft GitLab could not anchor, so no unpublishable orphan stays staged."""
    project = get_project_path()
    subprocess.run(
        [
            "glab", "api", "--method", "DELETE",
            f"projects/{project}/merge_requests/{mr_num}/draft_notes/{draft_id}",
        ],
        capture_output=True, text=True, check=False,
    )


def _post_attempt(token: str, mr_num: str, payload: dict, draft: bool) -> dict | str:
    """One post attempt, with the draft endpoint's silent failure converted into a real one.

    `POST draft_notes` accepts an unresolvable position and returns 201 with
    `line_code: null` rather than 400 — so a caller checking only for an error field
    believes it succeeded and never tries the remaining position shapes. The draft then
    500s at publish, and because publish is a partial commit it takes the rest of the
    review down with it, having already published the drafts it could resolve.

    A null `line_code` on a positioned draft therefore counts as a failed attempt: the
    orphan is discarded and a synthetic error returned so the fallback ladder continues.
    """
    resp = _do_post(token, mr_num, payload, draft)
    if not (draft and isinstance(resp, dict) and resp.get("id") and payload.get("position")):
        return resp
    if resp.get("line_code") is not None:
        return resp
    _delete_draft(mr_num, resp["id"])
    return {"error": "line_code unresolved for this position"}


def post_inline_comment(
    token: str,
    mr_num: str,
    shas: dict,
    file_path: str,
    line: int,
    body: str,
    old_line: bool = False,
    dry_run: bool = False,
    draft: bool = True,
) -> bool:
    base_position = {
        "base_sha": shas["base_sha"],
        "head_sha": shas["head_sha"],
        "start_sha": shas["start_sha"],
        "position_type": "text",
        "new_path": file_path,
        "old_path": file_path,
    }

    # Draft notes take the comment text under `note`; discussions under `body`.
    body_key = "note" if draft else "body"

    def payload(position: dict) -> dict:
        return {body_key: body, "position": position}

    if dry_run:
        side = "old" if old_line else "new"
        mode = "draft" if draft else "publish"
        preview = body.replace("\n", " ")[:120]
        print(f"  [dry-run · {mode}] {file_path}:{line} ({side} side)")
        print(f"  {preview}{'...' if len(body) > 120 else ''}")
        print()
        return True

    side_key = "old_line" if old_line else "new_line"

    # Attempt 1: exact line
    position = {**base_position, side_key: line}
    resp = _post_attempt(token, mr_num, payload(position), draft)

    # Attempt 2: context line (both sides) if new-side failed. An unchanged line exists on
    # both sides of the diff, so GitLab needs both numbers to derive its line_code — this is
    # what makes a comment on a context line work, including one outside every hunk.
    if _is_line_code_error(resp) and not old_line:
        position_both = {**base_position, "old_line": line, "new_line": line}
        resp = _post_attempt(token, mr_num, payload(position_both), draft)

    # Attempt 3: shift ±1..±MAX_LINE_SHIFT
    if _is_line_code_error(resp):
        for offset in range(1, MAX_LINE_SHIFT + 1):
            for candidate in [line - offset, line + offset]:
                if candidate < 1:
                    continue
                pos = {**base_position, side_key: candidate}
                resp = _post_attempt(token, mr_num, payload(pos), draft)
                if not _is_line_code_error(resp):
                    if isinstance(resp, dict) and "error" not in resp and "message" not in resp:
                        print(f"  ↳ line shifted {line}→{candidate}")
                    break
                # Also try as context line
                pos_both = {**base_position, "old_line": candidate, "new_line": candidate}
                resp = _post_attempt(token, mr_num, payload(pos_both), draft)
                if not _is_line_code_error(resp):
                    if isinstance(resp, dict) and "error" not in resp and "message" not in resp:
                        print(f"  ↳ line shifted {line}→{candidate} (context)")
                    break
            else:
                continue
            break

    if isinstance(resp, str):
        print(f"  ❌ {file_path}:{line}: {resp}")
        return False

    if "error" in resp or "message" in resp:
        error = resp.get("error") or resp.get("message")
        print(f"  ❌ API error on {file_path}:{line}: {error}")
        return False

    if draft:
        # Draft-note response is the draft object itself (has `id`, no `notes[]`).
        if not resp.get("id"):
            print(f"  ⚠️  {file_path}:{line}: unexpected draft response")
            return False
        print(f"  ✍️  {file_path}:{line} (draft {resp['id']})")
        return True

    note_type = resp.get("notes", [{}])[0].get("type", "unknown")
    if note_type != "DiffNote":
        print(f"  ⚠️  {file_path}:{line} posted as {note_type} — line may not be in the diff")
        return True

    print(f"  ✅ {file_path}:{line}")
    return True


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 1

    mr_num = sys.argv[1]
    dry_run = "--dry-run" in sys.argv
    use_old_line = "--old-line" in sys.argv
    # Default: stage as pending DRAFT notes (one batched review). --publish posts
    # immediately-published discussion threads instead (the old behavior).
    draft = "--publish" not in sys.argv
    args = [a for a in sys.argv[2:] if not a.startswith("--")]

    one_idx = None
    if "--one" in sys.argv:
        idx = sys.argv.index("--one")
        if idx + 1 < len(sys.argv):
            one_idx = int(sys.argv[idx + 1]) - 1

    comments: list[dict] = []

    if "--from-review" in sys.argv:
        idx = sys.argv.index("--from-review")
        if idx + 1 >= len(sys.argv):
            print("❌ --from-review requires a file path")
            return 1
        review_path = Path(sys.argv[idx + 1])
        if not review_path.exists():
            print(f"❌ File not found: {review_path}")
            return 1
        comments = parse_review_md(review_path)
        if not comments:
            print("No 📍 markers found in the review file.")
            return 1

    elif "--from-json" in sys.argv:
        idx = sys.argv.index("--from-json")
        if idx + 1 >= len(sys.argv):
            print("❌ --from-json requires a file path")
            return 1
        json_file = Path(sys.argv[idx + 1])
        if not json_file.exists():
            print(f"❌ File not found: {json_file}")
            return 1
        try:
            comments = json.loads(json_file.read_text())
        except json.JSONDecodeError as e:
            print(f"❌ Invalid JSON: {e}")
            return 1

    elif len(args) >= 3:
        file_path = args[0]
        try:
            line_num = int(args[1])
        except ValueError:
            print(f"❌ Line must be a number, got: {args[1]}")
            return 1
        body = " ".join(args[2:])
        comments = [{"file": file_path, "line": line_num, "body": body}]

    else:
        print(__doc__)
        return 1

    if one_idx is not None:
        if 0 <= one_idx < len(comments):
            comments = [comments[one_idx]]
        else:
            print(f"❌ --one {one_idx + 1} out of range (have {len(comments)} comments)")
            return 1

    if not comments:
        print("No comments to post.")
        return 0

    # Checked for the whole batch before anything is sent, so a hit never leaves it half posted.
    if ALLOW_FLAG not in sys.argv:
        blocked = [(c, find_autolink_refs(c.get("body", ""))) for c in comments]
        blocked = [(c, hits) for c, hits in blocked if hits]
        if blocked:
            for c, hits in blocked:
                report(f"{c.get('file', '')}:{c.get('line', '')}", hits)
            print_fix_hint()
            return 1

    mode_label = "draft (pending review)" if draft else "publish (live threads)"
    print(f"📋 MR !{mr_num} — {len(comments)} comment(s) · mode: {mode_label}")
    print()
    if dry_run:
        print("  [DRY RUN — nothing will be posted]\n")

    token = get_gitlab_token()
    if not token:
        print("❌ Could not find GitLab token. Run: glab auth login")
        return 1

    if ALLOW_CLOSED_FLAG not in sys.argv:
        refusal = closed_mr_message(fetch_mr_state(get_project_path() or "", mr_num), mr_num)
        if refusal:
            print(refusal)
            return 1

    shas = get_mr_diff_shas(mr_num)
    if not shas:
        return 1

    print(f"   base: {shas['base_sha'][:12]}")
    print(f"   head: {shas['head_sha'][:12]}")
    print()

    ok = 0
    fail = 0
    for c in comments:
        fp = c.get("file", "")
        ln = c.get("line", 0)
        bd = c.get("body", "")
        is_old = c.get("old_line", use_old_line)

        if not fp or not ln or not bd:
            print(f"  ⚠️  Skipping invalid entry: file={fp} line={ln}")
            fail += 1
            continue

        if post_inline_comment(token, mr_num, shas, fp, ln, bd, old_line=is_old, dry_run=dry_run, draft=draft):
            ok += 1
        else:
            fail += 1

    print()
    if dry_run:
        verb = "Would stage as draft" if draft else "Would publish"
        print(f"{verb} {ok}/{ok + fail} comments" + (f" ({fail} failed)" if fail else ""))
    elif draft:
        print(f"✍️  Staged {ok}/{ok + fail} draft(s)" + (f" ({fail} failed)" if fail else ""))
        if ok:
            print("   → Review in the GitLab UI, then Submit review (+ Request changes),")
            print(f"     or publish all headless: manage-mr-notes.py {mr_num} draft-publish")
            watch_for_draft_reminders(mr_num)
    else:
        print(f"Posted {ok}/{ok + fail} comments" + (f" ({fail} failed)" if fail else ""))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
