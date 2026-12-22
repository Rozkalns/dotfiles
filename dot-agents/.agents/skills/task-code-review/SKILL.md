---
name: task-code-review
description: This skill should be used when the user asks to "code review", "review MR", "review merge request", "review MR 1234", "re-review MR", "check this MR", "review this diff", "review my changes", "review before push", "review before MR", "pre-push review", "CR", "do a CR on MR 5105", "task-code-review PROJ-12345", or "task-code-review 5105 PROJ-12345". Performs systematic code review against the project's coding standards (generic PHP checklist plus an optional private project overlay). Supports both GitLab merge requests and local branch diffs (pre-push). When no MR number is provided and no MR exists for the current branch, automatically falls back to reviewing local git diff against master. Uses a work-items plugin, when installed, for Jira context and folder structure. Prints the MR link first and a sequence diagram of the change, so the human can review alongside. Automatically detects re-reviews and focuses on changes since the last review.
allowed-tools: "Read,Glob,Grep,Bash,TodoWrite"
version: 2.5.0
---

# Code Review for GitLab Merge Requests and Local Diffs

Systematic code review against the project's coding standards (PER 3.0, SOLID, security, architecture). Supports two modes:

- **MR mode** — reviews a GitLab merge request diff (fetched via `glab`)
- **Local mode** — reviews uncommitted/committed changes on the current branch against master (pre-push)

Mode is auto-detected based on arguments and branch state. Produces structured, actionable feedback organized by severity. Focus on critical issues and architecture over style (ECS handles code style).

## Prerequisites

This skill uses a **work-items plugin** for conventions and configuration when one is installed. Read both files before proceeding — they are the single source of truth for folder structure, file naming, Jira resolution, and config:

1. **`conventions.md`** — folder structure, file naming (`00_` prefix, `CR/` subfolder), argument parsing, CR folder location, **Review-Before-Post Pattern** (requires explicit user confirmation before posting to any external system)
2. **`config-resolution.md`** — work plans directory resolution, Jira data source cascade (`mcp` → `acli` → `manual`), git source auto-detection

Locate these files via Glob: `**/skills/work-items/references/conventions.md` and `config-resolution.md` (Claude Code: under `~/.claude/plugins/cache/`). If none is installed or they are unreadable, fall back to: work plans dir = `$WORK_PLANS_DIR` or `~/.local/share/work-plans`, folder `{work_plans_dir}/YYYY-MM/<TICKET>/CR/`, Jira source = try MCP → acli → ask user.

`{baseDir}` refers to the directory containing this SKILL.md file.

### Dependencies

Each optional one has a fallback, so the skill works on its own.

| Dependency | Needed for | Without it |
|---|---|---|
| `git`, an authenticated `glab`, `uv` | everything | required |
| `/mr-threads` skill | posting, replying, resolving | required to post; the review file is still written |
| work-items plugin | folders, Jira context | the fallback under *Prerequisites* above |
| `mr-watch` | the MR state check | the `glab` commands below |
| `mmdc` | an SVG of the sequence diagram, only when the operator asks for one | the `.mmd` file only (the default) |

**MR state check** – run it before posting and after any approval, and quote what it says. Report state, merge conflicts, open threads, pipeline and approvals, not only the state.

- With `mr-watch`: `mr-watch get <ref> --fresh` (fields `state`, `blockers`, `pipeline`, `approvers`, `approvals_left`, `i_approved`).
- Without it:

  ```bash
  glab mr view <N> --output json | jq '{state, has_conflicts, merge_status: .detailed_merge_status, pipeline: .head_pipeline.status}'
  glab api "projects/:id/merge_requests/<N>/approvals" | jq '{approved_by: [.approved_by[].user.username], approvals_left}'
  ```

  `detailed_merge_status` names only one blocker, so read `has_conflicts` on its own.

### Project overlay

Project-specific rules stay out of this skill (it lives in public dotfiles). Derive the repo name from the `origin` remote (`git remote get-url origin | sed -E 's#.*[:/]##; s/\.git$//'`) and read `~/.config/task-code-review/<repo>.md` if it exists. The overlay adds to `references/coding-standards-checklist.md` and wins where they disagree: project checklist and key docs, ticket key format and branch naming, deprecated folders, AI-disclosure policy link, the AI review bot and how to handle its threads, framework exceptions (for example a cache that makes per-row reads cheap). No overlay → the generic checklist plus the repo's own `AGENTS.md` / `CLAUDE.md` / `CONTRIBUTING.md`.

## Argument Parsing

Arguments may include a ticket ID, an MR number, or both (in any order):

- Argument matches `[A-Z][A-Z0-9]+-\d+` (a Jira key) → **ticket ID**
- Argument is a plain number (e.g., `5105`) → **MR number**
- No ticket ID → extract from current git branch (`feature-proj-1234-...` → `PROJ-1234`; the overlay can name the project's branch pattern)
- No MR number → **auto-detect mode** (see below)

### Mode Auto-Detection

When no MR number is provided:

1. Check if an MR already exists for the current branch: `glab mr list --source-branch=$(git branch --show-current) --state=opened 2>/dev/null`
2. **If MR found** → extract MR number, proceed in **MR mode**
3. **If no MR found** → check if branch has commits ahead of master: `git log master..HEAD --oneline`
4. **If commits exist** → proceed in **local mode** (review `git diff master...HEAD`)
5. **If no commits and no MR** → inform user there's nothing to review

Examples:
- `/task-code-review 5105 PROJ-1234` → MR mode, explicit MR + ticket
- `/task-code-review 5105` → MR mode, explicit MR
- `/task-code-review PROJ-1234` → auto-detect mode for ticket
- `/task-code-review` → auto-detect mode from branch

## Instructions

### Step 1: Resolve Context and Locate Files

1. Parse arguments per rules above. Run mode auto-detection if no MR number provided. Resolve work plans directory and JIRA source per `config-resolution.md`.

#### MR Mode

1b. **Print the MR link first** — before any other tool call or text, so the operator can open the MR and review it themselves while the AI pass runs. Resolve it in one call and print it as the first line of the first message, with title and author:
   ```bash
   glab mr view <MR_NUMBER> --output json | jq -r '"🔗 [!\(.iid) \(.title)](\(.web_url)) – \(.author.name) – \(.state)"'
   ```
   On a re-review, print it too — the link is for the human, not a one-time step.

   **State not `opened`** (merged or closed) → say so on the next line and ask whether to review at all. A review of merged code can still be useful, but its findings go to the author directly or to a follow-up ticket, never to new threads on the MR.

2. **Fetch MR branch to a named ref** — always do this first, regardless of cached files:
   ```bash
   git fetch origin refs/merge-requests/<MR_NUMBER>/head:refs/mr/<MR_NUMBER>
   ```
   Use `refs/mr/<MR_NUMBER>` for all subsequent git operations. **Never use `FETCH_HEAD`** — it is overwritten by any subsequent `git fetch` and silently points to the wrong commit.

2b. **Map the merge train** (stacked MRs) before judging anything. With `mr-watch`: `mr-watch get <ref> --fresh | jq .train`. Without it:
   ```bash
   glab mr view <N> --output json | jq -r '.target_branch, .source_branch'
   glab mr list --source-branch=<target_branch>    # the MR this one sits on (none when target is master)
   glab mr list --target-branch=<source_branch>    # MRs stacked on top of this one
   ```
   Print the train under the MR link (`!<parent> → !<this MR> → master`) and fetch every member to `refs/mr/<N>`. It changes three things:
   - **Scope:** a stacked MR's own diff is against its parent, `git diff refs/mr/<PARENT>...refs/mr/<N>`, not `origin/master...`, which also shows the parent's changes.
   - **Missing work:** before you call a test, doc or fix "missing", check the other MRs in the train. It may be there.
   - **Approvals:** an MR stacked on another one is retargeted to master, approvals included, when its parent merges. When the operator linked one MR of the train, ask which one they mean before approving or posting, and name the MR number in every such question.

3. **Generate the canonical diff from git** — this is the source of truth for what's in scope (for a stacked MR, replace `origin/master` with `refs/mr/<PARENT>`, see 2b):
   ```bash
   git diff origin/master...refs/mr/<MR_NUMBER> --stat          # file list + line counts
   git diff origin/master...refs/mr/<MR_NUMBER> --name-only     # files in scope
   git diff origin/master...refs/mr/<MR_NUMBER>                  # full diff
   ```
   The three-dot `...` syntax diffs against the merge base, showing only the MR's own changes — excluding anything already merged into master from parent branches.

4. Locate the CR folder per `conventions.md`: `{work_plans_dir}/YYYY-MM/MD-<ticket>/CR/` (with ticket) or `{work_plans_dir}/YYYY-MM/CR-MANUAL/` (without ticket). Check current month first, then previous months.

   **MR artifacts are project-prefixed** — `mr-<project>-<N>.review.latest.md` / `.diff` / `.description.md`, because GitLab MR IIDs are per-project and would otherwise collide across repos (see *Project scoping* in `conventions.md`). Derive `<project>` from the `origin` remote: `git remote get-url origin | sed -E 's#(git@[^:]+:|https?://[^/]+/)##; s/\.git$//; s#.*/##'`. The `mr-<number>` shorthand below means this prefixed name.

   **Reviews are versioned `.latest` / `.vN`** — see *Review versioning* in `conventions.md`. The current pass is always `…review.latest.md`; earlier passes are archived as `…review.v1.md`, `.v2.md`. Never overwrite a `.vN`.

5. **Read MR description** — check for cached `mr-<project>-<number>.description.md` in the CR folder. If not found, fetch via `uv run python3 {baseDir}/scripts/fetch-mr.py <MR_NUMBER> [TICKET_ID]`. The description provides MR context (goals, design decisions, comments). **Do NOT use cached `mr-<project>-<number>.diff` files as the review source** — they may be stale or include parent branch content. Always use the git diff from step 3.

6. **Check for previous review** — look for `mr-<project>-<number>.review.latest.md` in the same CR folder, then for the legacy unversioned `mr-<project>-<number>.review.md`. If either is found, enter **re-review mode** (see [Re-Review Workflow](#re-review-workflow)). Do not ask the user — the file's existence is sufficient signal.

7. **Record the head SHA** — `git rev-parse refs/mr/<MR_NUMBER>`. It goes in the review header so a `.vN` file stays anchored to the diff it judged, and so a re-review can recover what the author changed since the last pass (see Re-Review Workflow step 4).

#### Local Mode

2. Announce local mode: `📋 No MR found — reviewing local diff against master`
3. Generate the diff: `git diff master...HEAD` (committed changes) + `git diff` (unstaged) + `git diff --cached` (staged). Combine into a unified view.
4. If only uncommitted changes exist (no commits ahead of master), review those.
5. Locate the ticket folder per `conventions.md`: `{work_plans_dir}/YYYY-MM/MD-<ticket>/` — read `context.md` if it exists (provides implementation context similar to MR description).
6. **Check for previous local review** — look for `local-review.latest.md` in the ticket folder, then the legacy `local-review.md`. If either is found, enter **re-review mode** adapted for local diffs. Local reviews version the same way (`local-review.v1.md`, …), anchored to `git rev-parse HEAD` instead of an MR ref.
7. Skip MR description reading — use `context.md` and JIRA data for intent context instead.

### Step 2: Fetch JIRA Context

When a ticket ID is available, load the ticket's context to prevent misinterpreting intentional design choices as bugs.

**Acquire ticket context through the work-items plugin when it is installed — do NOT hand-roll Jira access.** The plugin already answers every acquisition question coherently: which source (Atlassian MCP → acli → manual, per `config-resolution.md`), attachment download via the API token, folder structure, and cache freshness / `.latest`→`.vN` versioning. Its ticket-loading skill — **today `task-continue`** (the unified, universal entry point; named here with "today" only so a future rename doesn't strand this instruction — resolve it as *the work-items skill that loads a ticket's context*) — is the canonical path. Use it; don't improvise `acli` / `glab` / MCP calls or attachment handling inline. Ad-hoc fetching is exactly what produces the "wait, is it acli or MCP? how do we even download attachments?" fumbling the plugin exists to eliminate. Only fall back to the raw source cascade in `config-resolution.md` if the plugin is genuinely unavailable.

**Reuse-or-refresh, never review against a stale snapshot.** If the plugin's `00_JIRA-TICKET.latest.json` is already present and recent (within ~2 days *and* newer than the MR's last activity), reuse it. Otherwise let the plugin re-fetch and version the old copy — a stale snapshot can omit refactoring rules or API methods added since it was cached, which is precisely the reference the review depends on.

From the loaded context, extract: summary, description, acceptance criteria, story type, status, labels, linked issues, comments. Check linked issues — note each linked ticket's summary and status to avoid suggesting work already planned in a sibling ticket.

**Capture the description's reference material as a *review input*, not just intent.** Campaign / migration / technical-initiative tickets often carry the canonical API surface and rules in the description itself — e.g. an "Available Route Lib API" table, a numbered "Refactoring rules" list, allowed/forbidden patterns. These are not background: they are the checklist the implementation must satisfy **and** the catalog of methods the author should reuse instead of hand-rolling. Pull them out explicitly and carry them into Step 5 — the same context the author gets from `task-continue`; a review needs it just as much.

### Step 3: Understand Full Context

**JIRA = source of truth for intent. MR description = source of truth for implementation decisions.**

Cross-reference: does implementation match JIRA request? Unimplemented acceptance criteria? Scope creep?

**Review independently — do NOT read existing MR threads/comments during analysis.** Anchoring on prior reviewers' findings biases toward rubber-stamping and away from independent discovery. Reconciliation against existing threads happens later, at [Step 8](#step-8-reconcile-against-existing-threads-before-posting), once your own findings are written. The MR *description* (author intent) is fair game; reviewer *threads* are not, until the gate.

### Step 3.5: Show the Sequence Diagram

**Always, in MR and local mode.** The operator reviews the MR by hand along this diagram while the AI pass runs. The terminal cannot render Mermaid, so the diagram lives in a `.mmd` file and in the review file – never print the Mermaid source in the chat.

1. Draw a Mermaid `sequenceDiagram` of the runtime flow the diff adds or changes: entry point (route, RPC method, cron, queue consumer, UI action) → services → repositories / DB tables → external calls → response. Read the code to draw it – never draw from the MR description alone.
2. Each arrow carries a `file:line` anchor (MR-branch line numbers). Mark new steps with `(new)` and changed ones with `(changed)`. Show error and early-return paths with `alt` / `opt` blocks – that is where flow bugs hide. Several flows (read path, write path) → one diagram each.
3. Quote-free labels: no `;` (it ends the statement), no `#`; keep them short.
4. Save it as `## Sequence Diagram` near the top of the review file (Step 7), followed by one line per arrow you are **not sure about** ("guessed: … – check `file:line`"). A diagram that looks certain but is wrong misleads the human review.
5. Write it early – before the analysis – to `<CR folder>/mr-<project>-<N>.sequence.mmd`. In the chat print only that absolute path and the "guessed" lines. The operator opens the `.mmd` file in the IDE (PhpStorm and VS Code draw Mermaid), so do not render an SVG; do it only when the operator asks for one (`mmdc -i <file>.mmd -o <file>.svg`; it lives under nvm and may need `-p` with a Puppeteer config that points at the system Chrome).

Trivial diffs (one file, no runtime flow – docs, config, a rename): say "no runtime flow to draw" instead.

### Step 4: Check Commit Messages

**MR mode:** Use the named ref from Step 1: `git log origin/master..refs/mr/<MR_NUMBER> --format='%H %s'`.

**Local mode:** Use local branch commits: `git log master..HEAD --format='%H %s'`.

**Format:** `<type>[optional scope]: [JIRA-TICKET] <description>`

Validate each commit for:
1. **Type prefix** — valid types: `feat`, `fix`, `hotfix`, `chore`, `refactor`, `docs`, `build`, `infra`, `test`, `perf`, `style`, `ci`
2. **JIRA ticket** — required except for exempt types: `hotfix`, `chore`, `refactor`, `docs`, `build`, `infra`, `test`
3. **Description quality** — flag vague descriptions: "fix", "update", "changes", "wip", "temp"

Exclude merge commits (`Merge branch...`). Report as a `## Commit Messages` section with pass/fail per commit.

### Step 4.5: Plan the Review

**Plan the review now. Do NOT begin analysis (Step 5) until the dimension checklist exists.** The implementation flow (superpowers' `writing-plans` / `subagent-driven-development`) front-loads a written plan plus a TodoWrite checklist that ticks off as work completes; the review path must do the same, so coverage is systematic rather than whatever turned up while reading top-to-bottom.

1. **Emit a TodoWrite checklist of review dimensions**, scoped to this diff. Default set:
   - Correctness / logic
   - SOLID / architecture
   - Reusability (DRY — duplication, reinventing existing helpers/abstractions)
   - Security
   - Performance
   - Conventions (PER 3.0 / project standards)
   - Comment value (does every added comment carry load — see below)
   - Immutability & extension (`final` / `readonly` opportunities on new classes)
   - Test coverage (includes the mutation check for new tests – see *Tests* in `references/coding-standards-checklist.md`)

   **Comment value is a per-comment check, not a vibe.** For *every* comment the diff adds, strike it and ask whether a competent reader gets the code wrong without it. If no, it is noise — flag it. The two recurring failures: **restating the code** (`// increment the counter`), and **justification prose** — why the decision was right, what alternative was rejected, what the evidence was. That belongs in the MR description and the commit message, where it stays accurate; in the source it goes stale at the first refactor and pads every future diff. This is now the dominant comment failure mode because generated code sprays plausible-sounding commentary by default and nothing downstream consumes it. **The remedy differs by comment kind.** An inline comment that fails the test gets cut. A class or public-method docblock — anything feeding a generated docs site — gets **reworded, never removed**: question what it says and tighten it, but deleting the block deletes a section of the generated docs. So the finding is "reword this paragraph down to the invariant", not "drop this docblock", and the rationale moves to the MR/commit *with a shorter description left behind*. See *Comments* in `references/coding-standards-checklist.md` for the full split.

   **`final` / `readonly` is a lookup, not an assertion.** Usually nothing in the toolchain enforces either (verify per repo: `grep -icE "final|readonly" rector.php ecs.php phpstan*.neon`), so raise it as an opportunity on **new** classes, never as a rule violation, and never on a class something already extends (grep first). Say what closing it buys — an override that would silently change behaviour, or state that cannot drift after construction. `readonly` on a stateless class buys nothing; don't suggest it there.

   Drop dimensions that don't apply to the changed files and **say which were dropped and why** (e.g. no Security item for a pure refactor of pure functions; no Performance item for a docs-only change). Add diff-specific dimensions when warranted — e.g. "DB migration safety", "API backward-compat", "i18n".

2. **State the review-intent decision explicitly** — what is the deliverable this session: a saved review **document** for the operator to read (default), *or* driving through to **posting** inline threads (Step 8 onward). **Default to document-first** unless the operator already said "post as you go." Either way posting still requires per-comment approval (see [Posting Comments](#posting-comments)) — this decision only sets whether to stop at the document or proceed toward posting, removing mid-session ambiguity about the goal.

Carry the checklist through Steps 5–6 — tick each dimension to in-progress when analysis starts on it and completed once covered, so a skipped dimension is visible, not silently absent. Local mode still plans; it just omits the post-now option (no MR to post to).

### Step 5: Analyze Code Against Guidelines

- Check the repo's learnings / past-mistakes file first if it has one (the overlay or `AGENTS.md` names it) — verify new code follows learned patterns.
- Parse diff to identify changed files and line numbers.
- **Resolve line numbers from the MR branch, not master.** The Read tool reads the local working tree (master), but the MR branch has different line numbers due to added/removed lines (e.g. new imports shift everything below). Always use `git show refs/mr/<MR_NUMBER>:<file> | grep -n '<pattern>'` to get exact line numbers from the MR branch before citing them in findings. Never cite line numbers from the Read tool output for MR-branch code. Never use `FETCH_HEAD` — use the named ref `refs/mr/<MR_NUMBER>` established in Step 1.
- **Only review files in the MR scope.** Use `git diff origin/master...refs/mr/<MR_NUMBER> --name-only` as the canonical file list. Do not review files that appear in cached diff files but are not in the git diff — they may be from a parent branch already merged into master.
- Analyze against guidelines while considering MR context. For the full checklist, consult `{baseDir}/references/coding-standards-checklist.md` and the project overlay.
- **Reusability is a concrete lookup, not a vibe — and the answer is often already in hand.** For every new helper, closure, or query the diff introduces, before judging it: (1) check it against the API surface / refactoring rules captured in Step 2, and (2) grep the owning lib by shape and name (e.g. `rg "function get(Next|Previous|Closest|Range|By|Summary)" src/Route/` — adapt verbs/path to the domain). If an existing method matches — or *almost* matches (different window, filter, or one missing param) — the finding is "reuse it / generalize it with optional backward-compatible params", never silence and never a "missing primitive" infra escalation. Do not mark the Reusability/DRY dimension complete until this lookup is actually run: having the API table in context is not the same as having checked it against the diff.
- Distinguish intentional design decisions from actual issues.
- If `--thorough` flag provided, use Grep/Read to examine surrounding code context.
- **Work the Step 4.5 checklist:** mark each dimension in-progress as you examine it and completed once covered. Do not leave a planned dimension untouched.

### Step 6: Categorize and Report

**Severity levels:**
- **🔴 Critical Issues** (Must fix): Security vulnerabilities, data loss risks, breaking changes, logic bugs
- **🟡 Architectural Concerns** (Consider refactoring): SOLID violations, wrong-layer logic, missing abstractions
- **🟢 Code Quality** (Nice to have): Missing types, poor naming, magic numbers
- **🌟 Great Code** (Highlight): Excellent patterns, clean architecture

For each finding: file location (with MR-branch line numbers), issue description, impact, code excerpt, recommendation. Format per `{baseDir}/references/output-format.md`. Use precise `+N −M` diff stats from `git diff origin/master...refs/mr/<MR_NUMBER> --stat`.

**Sequence diagram:** the Step 3.5 diagram goes into the review file as `## Sequence Diagram`. Add a 🔴/🟡 marker to every arrow that carries a finding.

**Multi-layer MRs:** in addition, when the change spans several layers or runtime flows (controller → service → clients → queue → FE), optionally emit a `## Navigation Map` (Mermaid `flowchart` with `file:line` anchors and severity-coded nodes) near the top of the review file — see the Navigation Map section in `output-format.md`. Skip it for trivial / single-file diffs.

**Markdown line breaks:** separate every standalone item (metadata fields, commit entries, finding fields) with a blank line — see the line-break rule in `output-format.md`.

**Coverage gate:** before moving on, confirm every dimension on the Step 4.5 checklist is ticked completed. A dimension still in-progress or untouched means coverage is incomplete — return to Step 5 rather than reporting a partial review.

### Step 6.5: Backlog Pass

Analysis is done — before writing the summary, make **one dedicated pass** asking: is anything here worth a `docs/backlog/` item? Candidates: a recurring anti-pattern that warrants a lint rule, a refactor too large for this MR, a follow-up the findings imply, tech debt the change exposes. **Collect them now in a single pass rather than spawning them reactively mid-review** — reactive creation interrupts analysis flow and scatters items.

Invoke the `backlog` skill for any that qualify. If nothing qualifies, state that and move on.

### Step 7: Summary and Save

1. Validate against MR description or context.md (goals match implementation?)
2. Count findings per category, highlight critical issues with file:line references
3. Merge recommendation: ⚠️ "Do not merge" / ✅ "Approved" / 💭 "Consider changes". It decides the GitLab submit option the operator is told to pick (see *Recommend the submit option* below).

   **✅ on someone else's MR with nothing to post as a thread → draft the summary note now**, per *Summary Comment Format* in `references/output-format.md`, and show its text in the same message as the approval question. Never offer a bare approval.
4. **Archive the previous pass, then save.** Never write over an existing review — the earlier pass is the record of what the author was asked to change.

   **Archive first** — always via the script, which finds the next free `.vN`, never reuses one, and handles the lazy migration off the legacy unversioned name. It is a no-op on a first review, so it is safe to run unconditionally:

   ```bash
   uv run python3 {baseDir}/scripts/archive-review.py <CR-folder>/mr-<project>-<number>.review.latest.md
   ```

   Add `--dry-run` to see the target without moving anything. Local mode: same command with `<ticket-folder>/local-review.latest.md`.

   Then write the new pass:
   - **MR mode:** `mr-<project>-<number>.review.latest.md` in the CR folder (project-prefixed — see Step 1.4 / `conventions.md`)
   - **Local mode:** `local-review.latest.md` in the ticket folder (not CR subfolder — no MR exists yet)

   **Version the MR description only if it changed.** Authors edit descriptions between passes and a rewritten rationale is part of the record; an unchanged one is noise. Compare the fetched description against the cached `…description.md` and archive to `…description.v<n>.md` only on a difference.

   Saving enables automatic re-review detection on subsequent runs.

### Step 8: Reconcile Against Existing Threads (Before Posting)

A review's value is a fresh, independent perspective. Steps 1–7 are done **without reading existing MR threads** — so the analysis catches what others missed instead of echoing prior comments. Only now, with findings written, reconcile against what's already on the MR; skipping this duplicates prior reviewers and re-opens points the author already closed.

**This gate runs after analysis (Steps 1–7) and before any posting. Do NOT fetch or read existing threads during Steps 1–7.** Local mode: no MR threads exist — skip this step.

0. **Check the MR is still open** — run the *MR state check* (see *Dependencies*). A review takes time, and the MR can merge meanwhile, leaving staged drafts that nobody sees. Not `opened` → stop posting; tell the operator and offer the author-directly or follow-up-ticket path. `/mr-threads` refuses new comments on a closed MR too, but say it here first.
1. **Fetch existing threads** — only now pull prior reviewers' findings and author responses via `/mr-threads <MR_NUMBER>` (its `threads` view, including note bodies).
2. **Classify each of my findings** against what's already there:
   - **Post** — genuinely new; not raised before.
   - **Skip** — already covered by an existing thread, nothing to add.
   - **Reply / +1** — corroborates or extends a prior finding; add voice on the existing thread rather than posting a parallel copy.
   - **Reply-and-resolve** — the author already dispositioned it ("discussed with X, won't fix", "deferred to next step"); acknowledge and close rather than re-opening.
3. **Present the classification table** to the user before any posting:

   | # | Finding | Existing thread? | Action |
   |---|---------|------------------|--------|
   | 1 | SQL injection — `Service.php:45` | none | Post |
   | 2 | Duplication — `Client.php:88` | reviewer X 🔴 Major | Reply / +1 |
   | 3 | Strict float comparison — `Calc.php:30` | author: "won't fix, discussed" | Reply-and-resolve |

4. **Execute** per the decisions through `/mr-threads` (per-comment approval): `Post` → new inline thread, `Reply / +1` → `reply <DISCUSSION_ID>`, `Reply-and-resolve` → `reply` then `resolve`, `Skip` → nothing.

Defaults when a finding matches an existing one: prefer replying on the existing thread over a new one; when the author already dispositioned it, reply-and-resolve rather than re-open.

## Re-Review Workflow

When `mr-<project>-<number>.review.latest.md` exists — or the legacy unversioned `mr-<project>-<number>.review.md` (project-prefixed — see Step 1.4) — automatically enter re-review mode.

1. Read the previous review to understand prior findings.
2. Re-fetch the MR — always fetch fresh diff and description.
3. Classify previous findings against the new diff: **Addressed**, **Still open**, **Partially addressed**, **No longer applicable**.
4. Focus review effort on new/changed code. When the previous review recorded a head SHA, that scope is exactly:

   ```bash
   git diff origin/master...refs/mr/<N> --name-only > /tmp/mr-scope
   [ -s /tmp/mr-scope ] && git diff <prev-head> refs/mr/<N> -- $(cat /tmp/mr-scope)
   ```

   Copy it as written — both lines guard a *silent* failure, and *Review versioning* in `conventions.md` explains why (branches merge `master` between passes; an empty pathspec falls back to the full diff; zsh does not split an unquoted `$files`). Do not simplify it to a shell variable or drop the `-s` test.

5. Validate all commits including new ones.
6. Output as a re-review with a status table for previous findings + new findings only. Preserve finding numbers for continuity. **Archive the previous pass to the next free `.vN`, then write `…review.latest.md`** (Step 7.4) — a re-review never overwrites the pass it is responding to.
7. **Close the loop on the MR for findings now `Addressed`.** For each prior finding the author fixed (often their thread's last note is *their* confirmation, with a commit SHA — verify the fix in the diff), reply on that existing thread acknowledging the fix and **resolve** it via `/mr-threads` (`reply <DISCUSSION_ID>` then `resolve <DISCUSSION_ID>`). These reply-and-resolves are **direct/published housekeeping** — distinct from the new findings, which stay staged as drafts (see *Posting mode* above). Don't open a new thread to say "this is fixed"; resolve the original.

**Key principle:** Don't re-describe resolved findings — acknowledge in the status table *and* close their threads on the MR. New value comes from analyzing what changed.

## Self-review: findings have a different disposal

**Detect it:** the MR author is the user (`glab mr view <IID> --output json | jq -r '.author.username'` matches the git user). This changes where findings *go*, not how they are found — run the same analysis, then dispose of it differently.

A thread is **a request for change addressed to someone, tracked until it is resolved**. A finding you found and already fixed has neither a recipient nor anything to track — posting it opens a thread only you can resolve, on a diff other reviewers are still reading.

| Finding | Disposal |
|---|---|
| Fixed, nobody asked for it | **Commit only.** No marker — the commit communicates it |
| Unfixed by choice, and someone should get to disagree | **Thread**, anchored to the code, ending on the decision |
| Fixed, but it contradicts something the MR itself claims (description, diagram, doc page) | **Description edit** — fix the claim where the claim lives |
| Unfixed, pre-existing, out of scope | **Follow-up list in the description**, or a thread if the code position is what explains it |

Give every finding an explicit disposal line in the review file, and **omit the `📍` marker** from anything not being posted — that is what makes `/mr-threads` skip it. Findings that stay unposted keep their full analysis in the file; the file is the record either way.

**No summary note on your own MR.** With no approval to give, a summary has nothing to carry (see *Summary Comment Format* in `references/output-format.md`).

## Reviewing another developer's MR: posting AI comments as your own is a banned practice

When the MR author is **not** the user (author != git user), you are reviewing someone else's code. Treat posting AI-written review comments as your own as a **banned practice** – many teams' AI-usage policies say so explicitly (the project overlay links the team's policy when there is one):

> Doing CR on other developer code with AI tools and posting the comments as your own. Self-reviews are fine and recommended. But if you feel like the MR could benefit from an AI review pass, let the author know.

So the analysis is still valuable — run it in full — but **do not default to posting AI-authored review threads on another dev's MR under the user's name.** After presenting the saved review, steer disposal toward the sanctioned paths:

1. **Tell the author** the MR could benefit from an AI review pass (a plain human heads-up the user writes themselves), or hand a substantive operational finding to them directly rather than as an AI CR thread.
2. **Suggest the author run the review themselves** — a self-review is explicitly encouraged.
3. **Only if the user explicitly decides to post anyway**, every posted comment MUST carry the AI-disclosure prefix (see *Posting Comments* → AI usage disclosure). Posting without disclosure is not an option here.

This is a genuine choice the user makes, not a default — surface it, recommend option 1 or 2, and let them decide. The self-review case above (author == user) is unaffected: a disclosed self-review pass on your own MR is fine and recommended.

## Posting Comments

**NEVER post comments to GitLab, JIRA, Slack, or any external system without explicit user approval.** The review output is a draft until the user confirms. Always present the review, then ask before taking any external action.

**AI usage disclosure (required on every posted comment).** Any review comment posted to GitLab that this skill authored is AI-generated content and must be disclosed (per the team's AI-usage policy – the overlay or `CONTRIBUTING.md` names it and may override the wording below). Prepend, as the first line of the comment body (inline thread, reply, or summary note):

> 🤖 _AI-assisted: this comment was created with Claude Code_

`/mr-threads` posts bodies verbatim, so the prefix belongs in the body you hand it. It applies only to AI-authored text — a note the user hand-writes themselves does not get it. Before adding the prefix on **another developer's** MR, first clear the banned-practice gate above (§ *Reviewing another developer's MR*): disclosure permits a posted AI comment, it does not by itself make posting on someone else's code the right call.

**Rewrite every finding for the reader before posting — never post the review file's prose verbatim.** The file and the comment are two artifacts for two readers (see *Two artifacts, two shapes* in `references/output-format.md`). A posted comment is: the claim in one sentence, the consequence in two or three, the evidence in a collapsed `<details>`, and the open question when a real choice exists — **~80 words above the fold**. Mark anything unverified inline; an author who cannot separate a verified claim from an inference has no basis to push back and will just agree, which defeats the point of reviewing. Skipping this rewrite is what produces threads that are technically correct and practically unreadable.

**`/mr-threads` is the single, canonical channel for all GitLab thread I/O.** This skill performs the analysis and produces the review file; `/mr-threads` handles *every* interaction with GitLab — posting findings, replying to existing reviewer threads, resolving, and standalone summary notes. It already knows GitLab's discussion/note model, distinguishes inline vs reply vs resolve, retries on line shifts, and enforces per-comment approval. **Do not hand-roll `glab api .../discussions` or `glab mr note` calls for any comment/thread/note interaction** — route through `/mr-threads` instead, with no guessing about the API.

Boundary: `task-code-review` = code analysis; `/mr-threads` = all GitLab thread I/O.

### Posting mode: stage drafts, let the human submit the verdict

When the operator approves posting, **default to staging the findings as a pending DRAFT review — do not publish them.** The point is that the human reviewer submits the verdict (Comment / Approve / Request changes) from the GitLab UI after seeing the batched review. Concretely:

- **New findings** → staged draft inline threads (`/mr-threads`' default — no `--publish`). **Do not** run `draft-publish`; leave them staged for the operator to submit.
- **No summary when there are threads.** The threads are the review. An approval without threads gets one (Step 7.3).
- **No duplication.** If a finding maps to a known `docs/backlog/` item, link it, and prefer enriching the relevant existing thread over opening a parallel one.
- **The one published exception is housekeeping:** replying to and resolving *already-addressed prior threads* during a re-review (see the Re-Review Workflow). Those are direct actions, not part of the staged-draft batch — the author has already fixed them and they just need closing. **Do them first, then stage the new findings** – published replies and resolves can submit pending drafts (see `/mr-threads` → *Draft Review Lifecycle*).

Only publish new findings immediately when the operator explicitly asks for live comments.

**Staged drafts are invisible until submitted, so remind the operator – once.** Right after staging, write a line of its own: "⏳ N drafts on !<MR> are NOT submitted – open the MR, click Submit review and pick **<option>**: <one-line reason>." Never repeat it in a later message: from then on mr-watch, when installed, owns the reminder. Any later statement about drafts, approvals or MR state needs a fresh check first (the *MR state check*; for drafts without `mr-watch`, `manage-mr-notes.py <MR> draft-list`), quoted in the answer.

**Recommend the submit option** – never list Comment / Approve / Request changes without saying which one. Pick from the Step 7 recommendation and the posted text:

| Pick | When |
|---|---|
| **Request changes** (⚠️) | A finding must be fixed before merge: a 🔴, or anything the comment itself calls blocking |
| **Comment** (💭) | Asks the author should handle *in this MR* but that don't block, or open questions. Approve after the reply. Default when in doubt |
| **Approve** (✅) | Nothing left to act on in this MR: only 🟢 nits the author may skip, praise, or asks already tracked elsewhere |

- **The verdict must match the words.** If the comment says "not blocking", don't recommend Request changes. If it asks for changes in this MR, don't recommend Approve. When they disagree, propose fixing the text first.
- **An approval is a promise to the other approvers**, not just feedback to the author: with open in-MR asks, it reads as "fine as it is", and the MR can merge before the author reads the thread.
- **Check what actually blocks the merge before you count on it.** Read the project's settings (`glab api "projects/:id/approvals" | jq .reset_approvals_on_push`) and the overlay. Do not assume GitLab defaults. When the author can resolve threads, an open thread is only a request: the approval is the gate. When approvals stay after a push, your approval also covers every later commit. So while a step outside the diff is still open before merge (a prod secret, a config value, a manual check), do not approve until it is confirmed done. Approving afterwards is one click, because the diff does not change.
- **Send held-back findings before you approve.** If findings were kept back on purpose (so the author would work independently), check the tracking todo or the earlier CR notes for that MR, and deliver them first. An approval given before that point drops them without anyone noticing.
- **After approving** (`glab mr approve`, or the operator in the UI), run the *MR state check* again and quote it: approvals, conflicts, open threads, pipeline. `manage-mr-notes.py` refreshes `mr-watch` after its own writes; an approval does not go through it.
- Name the one condition that would flip the pick (for example "if X must land before merge, Request changes instead"). If a tracking todo or work list drives the review (e.g. a CR campaign todo), write the same pending line there, with the draft ids. A later run on the same MR (a re-review or the next campaign step) starts by checking `manage-mr-notes.py <MR> draft-list`: drafts still pending → say so before anything else.

**Local mode:** Skip posting entirely — there's no MR. Present findings inline and suggest fixes directly. The review serves as a pre-push checklist.

### Finding markers (review-file format)

Each finding in the review file carries a `📍` marker that `/mr-threads` parses to place the inline thread. Use this exact format (matching `output-format.md`):

```
📍 **Start thread on:** `path/to/File.php`, line 42, new side
```

Indicate `new side` for MR-branch lines or `old side` for master. These markers are the contract between this skill and `/mr-threads`. `/mr-threads` also accepts `**Post on:**` as an equivalent label, but **prefer `Start thread on` consistently** — and do not invent other wording (e.g. "Comment on"), which the parser does not recognize.

**Marker-first, `---`-terminated.** The `📍` line is the first line of a finding; the postable body follows directly beneath it; the finding ends with a `---`. `/mr-threads` posts everything between the marker and the `---` *verbatim* — so keep only the comment body there (no scaffolding labels, no "don't paste" guards, no `>` blockquotes), and put human-only analysis above the marker. Marker-less items (🌟 Great Code, review-only notes, the summary) are skipped by the parser. Full rules: the "Finding format contract" in `output-format.md`.

### Posting new findings

**Run [Step 8](#step-8-reconcile-against-existing-threads-before-posting) first.** Only findings classified `Post` go through the new-thread loop below; `Reply / +1` and `Reply-and-resolve` items use `/mr-threads`' `reply` / `resolve` actions on the existing thread instead of opening a parallel copy.

After the review is saved and reconciled, hand off to `/mr-threads`:

```
/mr-threads <MR_NUMBER> <review-file-path>
```

It runs the interactive per-comment approval loop (post / skip / elaborate) and posts each finding as an inline thread.

**Verify before posting (dry-run).** Always preview the marker→body→anchor mapping before any post:

```
uv run python3 <mr-threads-skill>/scripts/post-inline-comment.py <MR_NUMBER> --from-review <review-file-path> --dry-run
```

`<mr-threads-skill>` resolves to the `/mr-threads` skill's base dir (same skill that handles all posting — locate it via Glob like the other plugin references, e.g. `**/mr-threads/scripts/post-inline-comment.py`). Read the preview and confirm each finding's body maps to its *own* anchor — no body bleeding into the next finding, no scaffolding/guard lines or `>` quote markup in the posted text. Pay particular attention to **rendered formatting** — quote-blocks and fenced code-blocks are what has produced surprise output in posted threads before; confirm they render as intended, not just that the raw text is right. Only proceed once the mapping is clean. If `/mr-threads` offers a rendered pre-flight preview, prefer it over this text-mapping check rather than duplicating the logic here. The review file's marker-first, `---`-terminated finding format (see the "Finding format contract" in `output-format.md`) is what keeps this mapping unambiguous; if the dry-run shows bleed, fix the review file's terminators rather than the parser.

### Addressing inbound review feedback (when the user is the MR author)

When the user is the *author* responding to reviewer comments — not reviewing someone else's MR — route the whole exchange through `/mr-threads`, never raw `glab`:

1. List unresolved reviewer threads with their discussion IDs: invoke `/mr-threads <MR_NUMBER>` and use its `threads --unresolved` view.
2. For each thread, help draft a reply grounded in the code and JIRA context.
3. Post the reply and resolve through `/mr-threads` — it enforces per-comment approval and preserves the conversation trail (`reply <DISCUSSION_ID>`, then `resolve <DISCUSSION_ID>`).
4. **Threads from an AI review bot follow the bot's rules, not a person's.** No reviewer will come back to resolve them, and the bot may read your reply, your resolve or a 👍/👎 as a rating of its finding. If the overlay names the project's review bot, follow its rules for that bot's threads, and read its docs instead of guessing or reading its code. No overlay entry → ask the user before you resolve a bot thread.

When walking back a stance already posted, reply-and-resolve rather than editing the note in place — see mr-threads' "Revising a posted stance".

### Summary comments

When to write one: Step 7.3. Post it as a standalone note **through `/mr-threads`** (its `create` action, from a file), only after user approval — never via a bare `glab mr note create`.

### When raw `glab` is acceptable

Only for things `/mr-threads` genuinely does not cover — MR metadata, approvals, merge actions, fetching diffs/descriptions. For any comment, thread, reply, resolve, or note, `/mr-threads` is the path. If tempted to reach for `glab api .../discussions`, stop and use `/mr-threads`.

## Error Handling

- **Diff not found:** Glob across months → auto-fetch via `fetch-mr.py` → inform user if script fails
- **JIRA fetch fails:** Follow config-resolution cascade. If all fail, ask user for context manually. Never block the review.
- **Cannot parse diff:** Verify format (starts with `diff --git`). If corrupt, ask user to re-fetch.

## Resources

**Scripts:**
- `{baseDir}/scripts/fetch-mr.py <MR_NUMBER> [TICKET_ID]` — fetches MR diff + description via local git; archives the cached description to `.vN` when its body changed
- `{baseDir}/scripts/archive-review.py <review.latest.md> [--dry-run]` — archives the previous review pass to the next free `.vN`; no-op on a first review

**References (load only when needed):**
- `{baseDir}/references/coding-standards-checklist.md` — generic coding standards checklist
- `~/.config/task-code-review/<repo>.md` — private project overlay (see *Project overlay*)
- `{baseDir}/references/output-format.md` — review comment, re-review, and summary format templates

**Coding Guidelines:** Primary sources are the repo's `AGENTS.md` / `CLAUDE.md`, the docs they point to, and the project overlay.

**Related Skills:** `/mr-threads` (all GitLab thread I/O), and the work-items plugin's `task-continue` / `task-finish` when installed.
