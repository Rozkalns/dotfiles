---
name: fleet-deps
description: "This skill should be used when reviewing dependency updates across the personal server fleet, or in any one repo listed in ~/code/server/projects.yaml — triggered by 'dependabot', 'we have dependabot updates', 'deps sweep', 'go around the projects and see what's new', 'anything to update', 'is anything held back', 'dependency audit', 'merge the dependabot PRs', 'update the packages in <repo>', 'composer outdated', 'npm outdated', or a weekly check of what changed in the repos."
tools: Read, Glob, Grep, Bash, Edit, Write
---

# Fleet dependency sweep

Reviews the weekly dependency situation across our own packages and all four apps, then acts:
merge what's green, repair what's red, open PRs for what dependabot missed.

**Core principle: dependabot's open PRs are the least interesting part of this
review.** They are visible, already CI-checked, and usually fine. The findings
that matter are the ones dependabot cannot show you — transitive CVEs, advisory
ranges that widened after publication, minors it silently skipped, and repos
whose runs quietly stopped firing. A sweep that only lists open PRs has not
done the job.

## Private overlay: read it first

This skill lives in public dotfiles, so it names no project. The facts about each
repo live in `~/code/server/guides/fleet-deps.md`: deploy rules, which repos need
extra care, dependabot run times, deliberate test tripwires, past incidents.
**Read that file before step 1.** It adds to the rules here and wins where they
disagree. `$FLEET_OVERLAY` overrides the path.

If it is missing, collect and report only. Do not merge, push or sync: some sites
break under rules that only the overlay states. This overrides the sync steps below:
for a STALE clone, read versions from `git show origin/main:<lockfile>` and mark its
audit and outdated results void. If `projects.yaml` is missing too, the collector
cannot run: say so and stop.

Never copy the overlay's contents into this skill, a public repo or a public PR.
Write new repo-specific findings in the overlay.

## Procedure

**1. Collect.** Run the read-only collector — one pass, all repos:

```bash
bash ~/.claude/skills/fleet-deps/scripts/sweep.sh          # full
bash ~/.claude/skills/fleet-deps/scripts/sweep.sh --quick  # skips composer outdated (~30-60s/repo)
```

Run it with `bash` explicitly; the interactive shell here is zsh and the script
uses bash arrays. It never writes — no merges, no lockfile edits, no
`npm audit fix`. Acting is your job, in step 4.

**Own packages come first.** The sweep also covers our shared Composer packages
(`packages:` in `projects.yaml`) and prints them before the apps. They commit no
lockfile, so it resolves them fresh, as their CI does. Finish the packages before
touching an app: update, merge, and tag a release when anything outside dev tools
changed, so each app picks up the new version in its own catch-up PR. A 0.x minor
needs the constraint raised by hand in every app. Tagging publishes, so ask first.

**2. Reconcile — this is where the real findings come from.** For each repo,
diff what the tooling says is outdated against what dependabot actually
proposed. Anything in `npm outdated` or `composer outdated` that is *not* in an
open PR is a candidate finding. Before calling it skipped, check the publish
date against the PR's `createdAt` (`npm view <pkg> time --json`) — a release
newer than the run is not a miss. Then read
`references/known-traps.md`, which explains the specific ways this fleet's
dependabot goes quiet.

**3. Read the release notes** for minors that could change behaviour —
framework, livewire, pest, and anything whose major/minor digit moved. Patch
bumps and lockfile-only changes don't need this. You are looking for two
things: what the user would want to know, and what might break CI.

**4. Act**, in this order, respecting the rules below:
   - merge dependabot PRs that are green
   - repair dependabot PRs that are red, by pushing a fix to the PR's branch
   - open new PRs for gaps dependabot missed (audit fixes, skipped minors)

**5. Resync the local clones.** Merging happens on GitHub, so every local clone
is now behind and its `vendor/` and `node_modules/` describe the pre-merge tree:

```bash
bash ~/.claude/skills/fleet-deps/scripts/sync.sh
```

This is the one script here that writes. It fast-forwards only — never
`reset --hard`, never `clean`, never `stash` — leaves uncommitted work exactly
where it is, and fast-forwards with `git up` (dotfiles). A clone sitting on a
finished branch (merged, in-base or PR merged, no tracked edits) is switched to
`main` first, because that is the usual state after a merge. A branch with
unmerged work or tracked edits, or a diverged `main`, is skipped. It runs
`composer install` / `npm ci` only where the installed tree differs from the lockfiles.
It also deletes local branches whose work is already on `origin/main`
(`git prune-merged -y`, from dotfiles; SHAs backed up to
`~/.local/share/git-branch-backups/`) — pass `--no-prune` to skip. It never
passes `--closed`. A branch listed as `in-base` whose PR is still **open** means
that PR is redundant: report it rather than leave it open.

**Do not treat this step as optional tidying.** The collector in step 1 reads
local lockfiles, `node_modules` and `vendor` to produce its audit and outdated
findings. Skip the sync and next week's sweep reports *this* week's tree while
looking authoritative — the exact failure this skill exists to prevent. sweep.sh
prints `!! STALE` for a clone that is behind or not on `main`, and lists those
repos again under SWEEP COMPLETE. **Run sync.sh, then re-run the sweep, before
the report.** A STALE repo's findings are void, not "probably fine": on
2026-10-31 the sweep printed STALE for three clones, sync skipped them because
they sat on merged branches, and the report claimed two repos were stuck on an
old 0.x package. origin/main had the newer one in both.
If a repo is still STALE after sync, read its versions from
`git show origin/main:composer.lock` / `package-lock.json`, never the work tree.

## Report contract

Report before acting, and state what you will do. The report has these parts,
in this order — every one of them, every time, including when the answer is
"nothing":

1. **This week's batch** — a table, packages first: repo, open dependabot PRs, CI status.
2. **Repos with no PRs** — and *which* of the three reasons applies (up to
   date / run hasn't fired yet / solve failed). Never leave this ambiguous.
3. **Worth knowing** — what actually changed in the notable releases, in the
   user's terms. Skip the changelog dump.
4. **Not updated by dependabot** — audit findings, skipped minors, 0.x stalls.
   State how you verified each one.
5. **For FLEET-STANDARDS** — anything the sweep learned that
   `~/code/server/FLEET-STANDARDS.md` doesn't already say. Check before
   claiming it's new; that document is long and covers most of it.

## Merge and repair rules

| Situation | Do |
|---|---|
| Any dependabot PR behind the newest allowed release | Push the rest onto its branch first (`composer update <names>` naming transitive floors, no `-W`; `npm update`), so it lands at latest in one CI run. The user wants latest, not dependabot's pick (FLEET-STANDARDS §1). |
| Red PR, flaky test unrelated to the bump | Backlog item + root-cause fix in its own PR, proven by a 300× loop, then `@dependabot rebase`. Never just re-run (FLEET-STANDARDS §5). |
| Rector / larastan bump | Lands in all four repos the same sweep, autofix + real fixes, no ignores (FLEET-STANDARDS §1). |
| Green dependabot PR | Merge it, then **wait for its main-branch CI run to start allocating jobs** before merging the next one. `ci.yml`'s main exemption covers only *running* runs: GitHub keeps one *pending* run per group and a newer merge replaces it, so the middle of three quick merges never gets its own `tests` run (seen 2026-08-14; FLEET-STANDARDS §5). A run still `pending` behind an in-progress one is fine, as long as you don't merge again. |
| **Any PR in a repo whose site has `zero_downtime: false`** in `projects.yaml` | Merge **one at a time**, wait for the deploy to finish before the next. In-place deploys overlap and corrupt `vendor/`. |
| Red PR, rector bump | Expected. Run rector + pint autofix locally, push to the PR branch, merge. |
| Red PR, anything else | Diagnose before touching. Do not force-merge, do not disable a check. |
| Transitive CVE | Fix in a **separate** PR of your own, not by pushing onto a dependabot branch. |
| 0.x dep stalled | `composer why-not <pkg> <target>` to confirm the blocker, then a deliberate PR. |

Always report the findings before acting on them, and never act on a repo whose
working tree is dirty without saying so first — the collector prints
`git status` for exactly this reason.

## Red flags — stop

- About to say "everything is up to date" having run only `gh pr list`.
- About to explain a repo's zero open PRs without checking its run timestamps.
- About to skip `npm audit` / `composer audit` because last week was clean.
  Advisory ranges get widened retroactively; last week proves nothing.
- About to act without having read the private overlay.
- About to queue several merges at once in a `zero_downtime: false` repo.
- About to `git reset --hard` or `git clean` in any fleet repo, local or on the
  server. This can destroy data that git does not track. No exceptions.
- About to finish the sweep without resyncing the clones you just merged into.
- About to `git stash` someone's uncommitted work to make a pull succeed. Report
  the collision and stop instead.
- About to write the report while sweep.sh's SWEEP COMPLETE block still lists a
  STALE clone. Sync and re-sweep first.
- About to `git branch -D` by hand. Use `git prune-merged` (`-n` to preview): it
  proves the work landed and backs up the SHA. On 2026-10-31 a redundant
  branch was deleted with a bare `-D` and no backup.

## Common mistakes

**Trusting the alerts API.** `gh api /repos/X/dependabot/alerts` returned empty
while `npm audit` reported a high-severity vuln in the same repo, with alerts
verifiably enabled. The audits are the source of truth.

**Assuming the local directory matches the repo name.** It does not always. The
collector resolves clones by git remote for this reason.

**Reporting a cause you didn't establish.** If a package was skipped and you
checked the registry, engines, peers and dist-tags without finding why, say
that. A wrong diagnosis is worse than an open question.
