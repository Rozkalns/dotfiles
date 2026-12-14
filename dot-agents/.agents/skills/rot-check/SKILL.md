---
name: rot-check
description: List my rotting work – idle or old MRs/PRs, branches with no open MR/PR, idle tickets and issues, stale backlog items and OpenSpec changes – each with one suggested action. With `daily`, it starts with a month-to-date scorecard against fixed targets (cycle time, change failures, WIP, open MRs, stale work) and ends with today's chore list. Works with GitLab, GitHub, Jira, docs/backlog and OpenSpec, using whichever are available on this machine. Use when the user says "rot check", "what is rotting", "stale MRs", "stale PRs", "what needs attention", "clean up my branches", "why is my cycle time high", "how am I doing on the metrics", "daily check", "what did I miss", or before merging an MR/PR that is months old. `/rot-check all` gives an overview of every repo under ~/code. The reflections standup calls it for its `_Rotting:_` footer.
---

# Rot check

Find work that is quietly going stale and say what to do with each item. Read-only: never close, delete, merge or edit anything without asking first.

## Why this exists

This check is for finding real neglect and for following the team's delivery rules, not for gaming the metrics. See "Outcomes over output" and "Small and often" under Values in `~/.agents/AGENTS.md`: never split, merge, close or time work just to move a number. Every action below fixes a real cause; the number follows.

At work, the team leads review per-developer delivery metrics. The rules that matter here:

- **Floors.** A developer is flagged when past the team's floor: median ÷ 2 for higher-is-better, median × 2 for lower-is-better. The scorecard uses fixed targets near the team median, so it stays well inside the floors.
- **Cycle time** = merge − the earlier of *first commit (authored date)* and *MR created*, averaged over the MRs merged that month. One old MR breaks the month: 16 MRs at 4 d plus one at 341 d average 24 d. Opening the MR early does not help.
- **Change failure rate** = my failures ÷ my releases. Failures are: a failed default-branch pipeline on my merge (retries count, CI infra failures count too), a default-branch commit or MR named *hotfix*, *rollback* or *revert* (also removed from my releases), and every move to the **Reopened** status – including a "Changes needed" hop from Code Review used only to reach On Hold.
- **WIP tickets** = assigned to me, unresolved, and in an active sprint, with time logged, or in an active status. **Open MRs** and **open branches** count every project.
- **Stale** = open with no activity for 3 calendar months. It is a separate column, shown next to WIP – it does not hide work, it exposes it.
- **Revisions** = commits authored after the first reviewer comment. A "merge master in" commit counts too.

If a rule changes, update this list and the thresholds.

## Scope

| Mode | Forge MRs/PRs, issues, Jira, branches | Backlog and OpenSpec | Scorecard |
|---|---|---|---|
| `/rot-check` inside a git repo | global | current repo only | no |
| `/rot-check all`, outside a repo, or from the standup | global | current repo + every repo under `~/code/*` + registered OpenSpec stores | no |
| `/rot-check daily` | global | current repo only | yes, first |

## Sources – use what is available

Check each source first and skip it quietly if it is not there. Say which ones ran in the last line of the output.

| Source | Available when |
|---|---|
| GitLab | `glab auth status` succeeds |
| GitHub | `gh auth status` succeeds |
| Jira | `JIRA_SITE` is set and the Atlassian MCP is connected |
| Backlog | a repo in scope has `docs/backlog/` |
| OpenSpec | `openspec` is installed and a repo in scope has `openspec/`, or `openspec store list --json` lists a store |

Hosts and the Jira site come from env vars (`GITLAB_HOST`, `JIRA_SITE`) – never hard-code them.

## Thresholds

| Signal | Threshold | Suggested action |
|---|---|---|
| Open MR/PR, no update | > 7 d: nudge. > 14 d: rotting | Ping reviewers, merge, or close |
| Draft MR/PR | > 14 d | Undraft or close. A Draft pipeline runs no tests and leaving Draft starts none: before merging, run the full pipeline |
| Open MR/PR whose first commit is old | > 14 d | Give its age in days: that is what it adds to the month's cycle-time total when it merges. Each day of waiting adds 1 d to that total; the effect on the average shrinks as more MRs merge. Merge what is ready now, or split off the ready part. Never hold it back to protect the number |
| Parked MR/branch picked up again, or master merged into it | any | It is a new change: run the tests for the changed files, the IDE inspections, and open a page on the feature environment before merging |
| My branch with no open MR/PR | last commit > 30 d | Delete (check for a closed MR/PR first) |
| My branch, last commit 80–90 d ago | any | Turns stale in N days: delete it or open the MR now |
| Jira: mine, In Progress status, no update | > 14 d | Move forward, or On Hold with a reason |
| Jira: assigned to me, unresolved, no update 80–90 d | any | Turns stale in N days: close it, re-plan it, or hand it back |
| Jira: assigned to me but not mine to do this sprint | any | Unassign (back to the epic owner or component default). Assignee means "I am doing it" |
| Jira: OPEN ticket of mine in the active sprint that I will not start before it ends | WIP over target | Not an unassign: the sprint holds more than I can do. Ask the PO to move it out of the sprint, or hand it on |
| Jira: umbrella (Epic, Technical Initiative) of mine in an active status | any | Counts as WIP whatever its sprint. Fair while I own the initiative; otherwise hand it to the owner |
| Open MR/PR whose required jobs never started (pipeline `manual`) | any | No tests have run, though the MR may look ready: start the jobs with `allow_failure: false` only |
| Jira: Closed/Done with no resolution | any | Set the resolution |
| Jira: I am Developer, someone else is assignee, not Done | any | Ask to clear the Developer field |
| Default-branch commit or MR title of mine with *hotfix*, *rollback* or *revert* this month | any | Counted as a change failure. Fair if it was one; for a normal fix, use `fix:` and go through an MR |
| Failed default-branch pipeline on my merge this month | any | Read the failed job: my change → fix it. CI infra (a service container did not start, runner error) → not a change failure: write the cause down (sprint report). Never suggest contacting anyone about it |
| Jira: my ticket moved to Reopened this month | any | Real rework → fair. A hop to reach On Hold → avoid next time: leave it in Code Review, or use a transition that does not pass Reopened |
| GitHub issue assigned to me, no update | > 30 d | Close, or comment with the next step |
| Backlog item `Status: In progress`, no commit to the file | > 14 d | Finish it or set it back to Not started |
| Backlog item `Not started` | file older than 90 d | Still wanted? Drop or reprioritise |
| Backlog item with all boxes ticked, not in `done/` | any | Finalise: Status Done, move to `done/` |
| OpenSpec active change, no commit under its folder | > 14 d | Apply, or drop it |
| OpenSpec change with all `tasks.md` boxes ticked, not archived | any | Archive (`/opsx:archive`) |

## Gather (run the sources in parallel)

### Scorecard (`daily` only)

Month to date (MTD), from the 1st of this month. Compare with these targets:

| Metric | Target |
|---|---|
| Cycle time | ≤ 3 d |
| Change failure rate | ≤ 10% |
| WIP tickets | ≤ 4 |
| Open MRs | ≤ 2 |
| Open branches | ≤ 6 |
| Stale branches + MRs + tickets | 0 |
| Revisions per MR | ≤ 1 |

- **Cycle time MTD.** My MRs merged this month, any project:

  ```bash
  glab api "merge_requests?scope=created_by_me&state=merged&updated_after=$(date +%Y-%m-01)T00:00:00Z&per_page=100" \
    | jq -r --arg m "$(date +%Y-%m)" '.[] | select(.merged_at[:7] == $m) | [.project_id, .iid, .references.full, .created_at, .merged_at, (.merge_commit_sha // ""), (.squash_commit_sha // "")] | @tsv'
  ```

  Per MR: start = the earlier of `created_at` and the oldest commit (`.../merge_requests/<iid>/commits` → min `authored_date`); days = merged − start. Average them. Then the month outlook, in two numbers:
  - **After the old MRs merge:** the average with each open MR older than 14 d added at its planned merge day (today if none is known).
  - **MRs needed:** how many more MRs at my usual cycle time (u = median of last month's merged MRs, old ones left out) bring the month back under the target T: n = ⌈(S − T·k) ÷ (T − u)⌉, where S is the total days and k the number of MRs so far, both including the old MRs. If n is more than I usually merge in the rest of the month, say plainly that the month will miss the target, and that merging is still right.
- **Change failures MTD.** Releases ≈ my merges to the default branch + my direct pushes there. Approximate on purpose: do not spend time matching it to other reports. Failures:
  - failed default-branch pipelines on my merges: take `merge_commit_sha` and `squash_commit_sha` of my merged MRs (same list as cycle time), then match them to the `sha` of `projects/<id>/pipelines?ref=<default>&status=failed&updated_after=<1st>` for each project in that list. Do not match by `git log %ae`: it needs a local clone of every project. Then tell my change from noise:
    - read `FAILED` and `Tests:` lines of the failed job (`grep`), not the trace tail: a log over 10 MB is cut off before the failure, then use `pipelines/<id>/test_report_summary`;
    - the next default-branch pipeline green within ~30 min with my change still in it → likely a flaky test (say "inferred");
    - the MR changed only non-code files (`.claude/`, docs) → it cannot be the cause;
    - a service container did not start, runner error → CI infra;
    - write the cause down this month (sprint report entry or technical gap) – that is the whole action, no "tell someone" step;
  - my default-branch commits this month whose subject matches `hotfix|rollback|revert` (case-insensitive);
  - Jira: `(assignee = currentUser() OR Developer = currentUser()) AND status CHANGED TO "Reopened" DURING (startOfMonth(), now())` – read the changelog: who moved it, and was it a hop to another status in the same minute.
- **WIP tickets.** One query, then split by why each ticket counts – the suggested action depends on it, not on the total:

  ```
  assignee = currentUser() AND resolution = EMPTY AND (sprint in openSprints() OR statusCategory = "In Progress" OR timespent > 0) ORDER BY updated ASC
  ```

  Fields: `summary, status, updated, timespent, issuetype`, plus a second query with `sprint in openSprints()` to know which are in the sprint. Groups: **active status** (real work, or an umbrella – see thresholds), **in sprint, not started** (sprint scope, not an unassign), **time logged only, not in sprint** (unassign or close). Never suggest unassigning a ticket that is in the active sprint.
- **Open MRs:** the open-MR list below. **Open branches:** every live branch of mine, any age – not the > 30 d delete list below. Join all pushes with my MRs as below, but keep branches with an `opened` MR and drop only `merged`; skip `main`/`master` and `deploy/*`. **Stale:** open branches, MRs and tickets with no activity for 3 months.
- **Revisions MTD (optional):** per merged MR, commits authored after the first non-author, non-bot note; count merge commits (`parent_ids | length > 1`) separately.

### GitLab

Open MRs, all projects:

```bash
glab api "merge_requests?scope=created_by_me&state=opened&per_page=100" \
  | jq -r '.[] | [.references.full, (if .draft then "draft" else "-" end), .created_at[:10], .updated_at[:10], .project_id, .iid, .source_branch] | @tsv'
```

Oldest commit of an MR (newest is listed first, so take the last): `glab api "projects/<project_id>/merge_requests/<iid>/commits?per_page=100" | jq -r '.[-1].authored_date[:10]'`

Branches – every project I pushed to in the last 6 months:

```bash
# latest push per project + branch
glab api "users/$(glab api user | jq .id)/events?action=pushed&after=$(date -v-6m +%F)&per_page=100" --paginate \
  | jq -rs 'add | map(select(.push_data.ref_type == "branch")) | group_by([.project_id, .push_data.ref])
            | map(max_by(.created_at)) | .[] | [.project_id, .push_data.ref, .created_at[:10]] | @tsv'
# my MRs of the same period, any state
glab api "merge_requests?scope=created_by_me&state=all&updated_after=$(date -v-7m +%F)&per_page=100" --paginate \
  | jq -rs 'add | .[] | [.project_id, .source_branch, .state] | @tsv'
```

Join the two on project + branch. Keep pushes older than 30 days, skip `main`/`master` and `deploy/*` (shared CI branches: `CI_JOB_TOKEN` pushes as whoever merged, so they show up as mine), and drop branches whose MR is `merged` (usually deleted on merge) or `opened` (already covered above). Only the rest – no MR, or a closed MR – need a call each to check the branch still exists: `glab api "projects/<id>/repository/branches/<url-encoded ref>" 2>/dev/null | jq -e '.name' >/dev/null`. A 404 still prints an error body, so test for `.name`, not for non-empty output (a first run listed 18 deleted branches as alive this way). Measured 2026-11-27: 143 old pushes → 20 calls.

### GitHub

```bash
gh search prs --author=@me --state=open --limit 100 \
  --json repository,number,title,isDraft,createdAt,updatedAt \
  --jq '.[] | [.repository.nameWithOwner, .number, .isDraft, .createdAt[:10], .updatedAt[:10], .title] | @tsv'
gh search issues --assignee=@me --state=open --limit 100 \
  --json repository,number,title,updatedAt \
  --jq '.[] | [.repository.nameWithOwner, .number, .updatedAt[:10], .title] | @tsv'
```

Oldest commit of a PR: `gh pr view <n> -R <owner/repo> --json commits --jq '.commits[0].authoredDate[:10]'`

Branches – repos I pushed to (GitHub keeps only about 90 days of events):

```bash
gh api "users/$(gh api user --jq .login)/events?per_page=100" --paginate \
  --jq '.[] | select(.type == "PushEvent") | [.repo.name, (.payload.ref | sub("refs/heads/"; "")), .created_at[:10]] | @tsv' \
  | sort -u -k1,2
```

For each repo in that list, list branches with their last commit and keep only those where the last commit author is me (this drops bot branches such as `dependabot/*`):

```bash
gh api "repos/<owner/repo>/branches?per_page=100" --paginate --jq '.[].name' \
  | while read -r b; do gh api "repos/<owner/repo>/commits/$b" --jq "[\"$b\", .commit.author.date[:10], .author.login] | @tsv"; done
```

Skip the default branch and branches that are the head of an open PR.

### Current repo (fallback for branches)

If no forge CLI is logged in, read the current repo's remote branches:

```bash
git fetch origin --prune -q
git for-each-ref --format='%(committerdate:short) %(refname:lstrip=3) %(authoremail)' refs/remotes/origin \
  | grep -F "<$(git config user.email)>" | sort
```

### Jira

Atlassian MCP, `cloudId` = `$JIRA_SITE` (read it with `echo "$JIRA_SITE"`). Fields: `summary, status, assignee, updated`.

- Idle: `assignee = currentUser() AND statusCategory = "In Progress" AND updated <= -14d ORDER BY updated ASC`
- Developer leftovers: `Developer = currentUser() AND (assignee != currentUser() OR assignee is EMPTY) AND statusCategory != Done ORDER BY created ASC`
- Turning stale: `assignee = currentUser() AND resolution = EMPTY AND updated <= -80d AND updated > -90d`
- Assigned but not this sprint: `assignee = currentUser() AND resolution = EMPTY AND statusCategory = "To Do" AND (sprint not in openSprints() OR sprint is EMPTY)` – list the count, and name only those with time logged (they already count as WIP)
- Done without resolution: `assignee = currentUser() AND statusCategory = Done AND resolution = EMPTY AND updated >= -90d`
- On Hold, for info only: `assignee = currentUser() AND status = "On Hold"`

### Repos in scope (for backlog and OpenSpec)

```bash
{ git rev-parse --show-toplevel 2>/dev/null
  for d in "$HOME"/code/*/; do [ -d "$d/docs/backlog" ] || [ -d "$d/openspec" ] && echo "${d%/}"; done
} | sort -u
```

(The `~/code/*` loop only in `all` mode.)

### Backlog

For each `docs/backlog/*.md` (not subfolders such as `done/`): line 1 is `# Title`, line 2 is `Priority: X | Status: Y` (missing → Not started). Count `- [ ]` and `- [x]`. Age = last commit to the file: `git -C <repo> log -1 --format=%cs -- <file>` (uncommitted → file mtime).

### OpenSpec

Per repo: `openspec list --json` (run in the repo); per store: `openspec list --json --store <id>`. A `"root": null` answer means no OpenSpec there – skip it. The JSON already has, per change, `completedTasks`, `totalTasks`, `status` (`complete` = archive it) and `lastModified` – use those. Take the age from `lastModified`, not from git: `openspec/` is often local and uncommitted.

## Output

Group items by action, worst first. One line per item: where, what, age. Leave out empty groups. In `all` mode, put the repo name in front of backlog and OpenSpec items. End with one line of counts and the sources that ran.

```
Rotting work – 2026-11-27

Merge or close (idle > 14 d)
- group/repo!101 docs: test schema design – idle 85 d
- owner/app#42 fix: export timeout – idle 21 d
Spikes cycle time if merged
- group/repo!102 – first commit 2026-08-28 (91 d)
Delete branch (no open MR/PR)
- group/repo feature-old-export – last commit 2026-06-09, no MR
Clear Developer field
- PROJ-123 (A. Person, In Progress) – created 2023-03
Idle tickets and issues
- PROJ-456 In Progress – no update 91 d
Backlog and OpenSpec
- app: backlog "CSV import" In progress 3/7 – untouched 40 d
- app: openspec add-dark-mode 9/9 tasks – archive it

6 open MRs/PRs · 3 stale branches · 4 idle tickets · 2 backlog/spec items
Sources: GitLab, GitHub, Jira, backlog (3 repos), OpenSpec (1 repo)
```

### `daily`: scorecard first, chores last

Put this block before the groups. Mark a value past its target with ⚠. Show only the current value; what changed today goes under **Done today**, not into the table. Give each failure its cause so a disputed one can be raised, not hidden.

```
Scorecard – December to date
Cycle time   0.5 d (target ≤ 3 d) · after !7679 + web!420 merge Mon: 12.3 d ⚠ · needs 22 more MRs at 0.8 d – December will miss; merge anyway
Change fail  1/9 (11% ⚠, target ≤ 10%) · pipeline 120001 – CI infra (service container did not start)
WIP tickets  6 ⚠ (≤ 4) · open MRs 3 ⚠ (≤ 2) · branches 7 ⚠ (≤ 6) · stale 0
Revisions    0.8 (2 of 5 are merge-master commits)
```

End with **Today** – at most 5 suggestions, highest payoff first, each one line, one action and its reason (who waits, or what waiting costs). They are suggestions, not a plan for the day. For example: "Merge !7679 (each day of waiting adds 1 d to the month's total)", "Unassign 3 backlog tickets not in the sprint", "Delete 2 dead branches". If nothing is due: "Nothing due – keep MRs small and merge within a few days."

When called from the standup (`daily` mode), return only the scorecard lines marked ⚠ and the **Today** suggestions with their reasons. The standup weighs them against the rest of the day and decides what goes first, what waits and what to drop – rot-check does not rank them against other work.

## After the list

Offer the cleanup the user can approve in one go: delete the listed dead branches, remove the user from the Developer field on the listed tickets, or archive OpenSpec changes whose tasks are all done. Show the exact list first and act only on a yes. Ask before closing an MR, PR or issue, or posting a comment.
