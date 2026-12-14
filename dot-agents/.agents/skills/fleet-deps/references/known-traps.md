# Known traps

Every entry here cost a real debugging session. Read the ones relevant to what
the sweep surfaced before acting. Which repo each one hit, and the rules for each
repo, are in the private overlay (`~/code/server/guides/fleet-deps.md`).

## The sweep asks for a passphrase and shows only a padlock

Every repo declares a `vcs` repository for `rozkalns/laravel-telegram-alerts` at
`git@github.com`, so `composer outdated` opens an **ssh connection per repo** to
enumerate its tags. Without a `Host github.com` block in `~/.ssh/config`, ssh walks
its default identity order and can reach a passphrase-encrypted key before the one
that works. Interactively that is a prompt per repo, three attempts each.

Observed 2026-08-22: `composer outdated` failed in all four repos, and the
terminal showed a bare padlock — the secure-input indicator — because the call
was `2>/dev/null`. Fixed both ends: the script now exports
`GIT_SSH_COMMAND='ssh -o BatchMode=yes'`, `GIT_TERMINAL_PROMPT=0`,
`COMPOSER_NO_INTERACTION=1` and prints composer's stderr on failure; the
permanent fix is pinning the key in `~/.ssh/config` (FLEET-STANDARDS §1).

**Non-interactive shells do not reproduce it** — the macOS keychain answers
there, so an agent's own runs succeed while the user's terminal hangs.

Related: the token in `~/.config/composer/auth.json` no longer authenticates
dist downloads. A fresh `composer install` in a worktree dies with
`Could not authenticate against github.com` at ~93%. Workaround:

```bash
COMPOSER_AUTH="$(gh auth token | jq -R -c '{"github-oauth":{"github.com":.}}')" \
    composer install --no-interaction
```

## A PR's body table is not its lockfile diff

The table in a grouped Dependabot PR lists only the packages it *targeted*; the
lockfile it writes can move more. On 2026-08-22 three repos looked like they had
skipped `laravel/framework` 13.26.1 because no table mentioned it — all three
lockfiles moved 13.25.0 → 13.26.1 on merge. Verify with
`git show origin/main:composer.lock | jq`, before and after, or read the diff.

Same class: `npm outdated` and `composer outdated` read **`node_modules` and
`vendor`**, which are pre-merge until `sync.sh` runs. `laravel-vite-plugin`
3.2.0 looked unproposed for 11 days; `origin/main` had it in all four repos.
**Every "dependabot missed it" claim needs `origin/main`'s lockfile as its
witness.**

Syncing did not always cure it. Until 2026-09-30, `sync.sh` reinstalled only when
*that* pull moved a lockfile, so drift left by an earlier skipped install
survived every later sync. Observed that day: one `vendor/` had framework
13.30.1 against a 13.31.0 lockfile, and `axios` 1.20.0 / `postcss` 8.5.28 looked
unproposed in two repos when `origin/main` already had both.
`sync.sh` now also checks the installed tree against the lockfile
(`composer install --dry-run`; `node_modules/.package-lock.json` for npm) and
reinstalls on any mismatch. Both checks were proven by planting drift.

## Catch-up PRs: never use `-W`

`composer update <names> --with-all-dependencies` will happily bump anything
reachable. On 2026-08-22 it pulled `guzzlehttp/guzzle` 7.15.3 → **8.0.2** — a
major, and not a direct dependency — into a minors-only catch-up. Drop `-W`;
composer resolves the named packages alone and reports it if it cannot.

## Why dependabot's output is never the whole picture

### Version-updates only see direct dependencies
`.github/dependabot.yml` opens PRs for what is literally in `composer.json` /
`package.json`. A CVE in a transitive package produces **no PR and no warning**
while the weekly PRs keep arriving green. This is why `composer audit` and
`npm audit` are mandatory steps, not optional ones.

### Advisory ranges get widened after publication
A repo can turn vulnerable with **nothing in it changing**. GHSA-2v37-7h3g-55p8
(`nanoid`) was published 2026-07-29 covering only the 4.x/5.x line; on
2026-08-13 its range was widened to `< 3.3.18`, which silently made two repos
vulnerable overnight. GitHub's re-scan lags the range edit, so
`gh api /repos/X/dependabot/alerts` returned **empty** on both repos even with
`vulnerability-alerts` and `automated-security-fixes` confirmed enabled.

**Consequence: "we audited last week and it was clean" is not a reason to skip
this week's audit.** Trust `npm audit` / `composer audit` over the alerts API.

### Repo-published advisories lag the audits by days
`composer audit` and `npm audit` read GitHub's **reviewed** advisory database.
A maintainer can publish an advisory in their own repo days before review.
Observed 2026-11-23: livewire 4.4.9 fixed GHSA-vw9g-2c4c-g767 and its release
note said "security fixes", while `composer audit` stayed clean in all three
Livewire apps. The global `/advisories` API did not list it either; only
`gh api repos/livewire/livewire/security-advisories` did. sweep.sh now prints
a "repo security advisories that the installed version lacks" block for every
outdated composer package hosted on GitHub. It compares the installed version
with each advisory's `patched_versions` on the same major, not with publish
dates: GHSA-mhf7 was published the day after 4.4.8, its fix, and a date check
flagged it falsely. Anything listed there is a same-day catch-up PR.

### Packagist's `time` is the commit date, not the release date
`symfony/dom-crawler` v8.2.0 showed `time: 2026-10-28` on Packagist and looked like
a month-old minor that dependabot had skipped. The symfony release was actually
published on **2026-11-28 12:15 UTC**, after every run. Symfony tags commits that
were made weeks earlier. For a "skipped" composer package, check the GitHub
release date
(`gh api repos/<owner>/<repo>/releases/tags/<tag> --jq .published_at`), not
Packagist's `time`.

### `security_update_not_possible` can be wrong — read the job log
Dependabot's security-update jobs surface as workflow runs named
`npm_and_yarn in /. for <pkg> - Update #…`. Find them with
`gh run list --repo <slug> --branch main` and read them with
`gh run view <id> --log`. They contain an errors table naming
`latest-resolvable-version`, `lowest-non-vulnerable-version`,
`blocking_dependencies` and `top_level_ancestors` — far more than the alerts UI
shows.

Observed 2026-08-14: the job failed for `nanoid` on two repos claiming
`latest-resolvable-version: 3.3.17` and `fix_available: false`. It was wrong.
`postcss@8.5.26` requires `nanoid ^3.3.17`, which 3.3.18 satisfies, and
`npm audit fix --package-lock-only` fixed it in one line.

**Cause: dist-tags.** `nanoid`'s `latest` points at 6.0.1 and the 3.x fix lives
behind the `legacy` tag, so tag-driven resolution never reaches it. Local
`npm outdated` compares against `latest` too, which is why the vuln was
invisible from both directions. Always check `npm view <pkg> dist-tags` when a
patched version "doesn't exist".

### Dependabot skips npm minors it should propose
Observed 2026-08-14: `laravel-vite-plugin` 3.2.0 shipped 2026-08-11 and was
absent from every repo's npm PR three days later, though `npm outdated` listed
it as wanted. It carried a security-relevant bump (laravel/vite-plugin#347,
raising the vite floor for three advisories). Cause not established — registry
packument, dist-tags, `engines`, `peerDependenciesMeta` and deprecation status
were all clean, and a forced install resolved fine.

**So: reconciling `npm outdated` against what dependabot actually proposed is
the single highest-value step in the sweep.** Before calling something skipped,
check its publish date (`npm view <pkg> time --json`) against the PR's
`createdAt` — a package published *after* the run is not a miss.

### The composer PHP-floor trap (silent, total)
Dependabot resolves composer against the **floor** of `require.php`. With
`^8.4` it resolves as PHP 8.4, where `rozkalns/laravel-telegram-alerts`
(`php ^8.5.0`) is uninstallable → the whole solve fails → **every** dependency
reports `update_not_possible`, no PRs open, and existing grouped PRs auto-close
as "no longer updatable". It reads like "you're up to date"; it means the
opposite.

Diagnose: `composer why-not php 8.5.0` (should be clean) and
`composer why-not php 8.4.21` (lists the 8.5-only culprits). Fix: keep
`require.php` pinned to `^8.5` in all four repos.

### 0.x dependencies stall without a signal
Every repo groups `update-types: [minor, patch]` only, and dependabot classifies
`0.x → 1.0` as **major**. Anything blocked behind a 0.x constraint stalls
silently. sweep.sh prints each repo's current 0.x direct deps; `peckphp/peck` and
`rozkalns/laravel-telegram-alerts` (ours) are the usual ones.

Diagnose with `composer why-not <pkg> <target>`, then bump deliberately:
`composer update <pkg> --with-all-dependencies`.

### Zero open dependabot PRs is ambiguous
It means one of: up to date / run hasn't fired yet / composer solve failed.
The runs are **weekly and staggered per repo**; the overlay lists the approximate
run times (UTC).

The sweep prints each repo's recent dependabot PR timestamps — read them before
concluding anything. A repo whose last run was **over a week ago** is a real
problem; one that simply hasn't hit its slot today is not.

---

## Acting on findings safely

### Main's concurrency exemption did not hold under rapid merges
`ci.yml` sets `cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}`,
whose stated intent is that main runs are never cancelled so back-to-back merges
can't drop validation of the commit that shipped. On 2026-08-14 that failed
once: three merges within ~90 seconds left the middle one's main run cancelled
while still queued, with **zero jobs ever allocated**. Its composer bump never got
its own main-branch `tests` validation. The run of the third merge included it and
passed.

**Mechanism, established 2026-09-30 from GitHub's docs:** a concurrency group
holds at most one *pending* run, and a newer run always replaces it,
*"any existing `pending` job or workflow in the same concurrency group will be
canceled"*. `cancel-in-progress` governs only runs that have started. Two other
repos merged at a similar ~60s spacing escaped, because their runs had started
before the next merge.

A run can also sit `pending` for more than 4 minutes behind an earlier main run
and **survive**, because nothing replaced it. A wait-for-jobs check with a
4-minute limit times out on it. That is expected while an earlier main run is
still in progress; it is not a failure. Written into FLEET-STANDARDS §5.
`queue: max` was probed and cannot share a block with PR cancellation (validation
error when `cancel-in-progress` is true), so the wait-between-merges rule is the
fix for now.

**Practical rule:** after each merge, wait for the main run to start allocating
jobs before merging the next. Costs seconds, and removes the question.

### In-place deploys: merge one PR at a time, and wait
A site with `zero_downtime: false` in `projects.yaml` deploys **in place**.
Overlapping deploys corrupt `vendor/` and 500 the site. Merge one PR, wait for
the deploy to finish, then merge the next. Never queue them.

### In-place deploys fail fast-forward on lockfile drift
An in-place deploy can't fast-forward when the server's lockfiles have drifted.
Fix is a **surgical `git checkout` of the affected files** — never
`git reset --hard`, never `git clean`. Both can destroy data
that git does not track. The overlay has the details.

### Rector bumps break lint
Dependabot minor bumps of `rector/rector` add new rules that fail CI lint. This
is expected, not a broken PR. Fix on the PR branch: run the rector + pint
autofix locally, push to the branch, then merge.

### Rector breaks a Sentry `before_send` callable
`before_send` must stay an **array callable**. `composer lint`
(Rector) rewrites it into a form that breaks under `config:cache`. Check this
whenever a rector bump touches Sentry config.

### peck spellchecks filenames, not just contents
A docs-only PR can fail lint because of a *file name*. Add the term to
`ignore.words`. Never re-sort `peck.json` with jq — the ordering is meaningful
to the diff review.

### Bumping a monorepo family: raise the constraints, not just the lockfile
`npm update @tiptap/...` left the top-level packages at 3.30.0 while
`starter-kit@3.30.1` satisfied its own `^3.30.1` children by nesting a **second
copy of `@tiptap/core`** under `starter-kit/node_modules/` — two live copies of
core in one editor, which is worse than not bumping at all. Check for it with:

```bash
jq -r '.packages | keys[] | select(test("node_modules/.+/node_modules/@tiptap"))' package-lock.json
```

Fix: `npm install @tiptap/core@X @tiptap/pm@X …` naming **every** package in the
family, which raises the `package.json` constraints and keeps the tree flat.

### `npm update` moves transitive packages too: bisect against the lockfile diff
A catch-up `npm update` moves more than the direct dependencies. On 2026-11-28
one PR went red in `browser` after the catch-up, although dependabot's
own version of the PR had been green. The direct bumps (vite 8.4.0,
@tiptap 3.35.1) were each ruled out by swapping them back. The cause was
`prosemirror-view` 1.42.9 → 1.44.0, a transitive dependency through `@tiptap/pm`.
Find a cause like this by listing every version change:

```bash
join -a1 -a2 -e - -o 0,1.2,2.2 \
  <(git show origin/main:package-lock.json | jq -r '.packages|to_entries[]|"\(.key) \(.value.version)"' | sort) \
  <(jq -r '.packages|to_entries[]|"\(.key) \(.value.version)"' package-lock.json | sort) | awk '$2!=$3'
```

Then roll back one suspect at a time with `npm install --no-save <pkg>@<old>`.
Hold the bad one back with `overrides` in `package.json` and open a backlog item
that says when to lift it. Do not leave the whole catch-up out.

A worktree's `vendor/` cannot be a symlink for PHP tests. Composer's autoloader
resolves to the real path, so the tests load the other worktree's app. Copy the
lockfiles into a worktree that already has its own `vendor/`.

### Verifying a lockfile change in a worktree needs `vendor/` linked
A frontend build in a fresh worktree fails at
`Can't resolve '../../vendor/livewire/flux/dist/flux.css'` — composer deps live
outside git. That is a worktree artifact, **not** a regression from the bump.
Symlink the main clone's vendor for the check, then remove it before committing:

```bash
ln -sfn ~/code/<repo>/vendor "$wt/vendor"
npm run build && rm -f "$wt/vendor"
```

Read the *head* of a failed vite build, not the tail — the tail is all
`enhanced-resolve` stack frames and tells you nothing. The line that matters
("✓ N modules transformed") appears before the error.

### Running `composer test` in a worktree: key, assets, and a second update
A fresh worktree has no `.env`, no `APP_KEY` and no `public/build`. On 2026-11-28
that turned into 349, 124 and 115 unit failures in three repos. Every one of them was `MissingAppKeyException` or
`ViteManifestNotFoundException`, and none came from the bump. Before you read
any failure, set the worktree up:

```bash
cp ~/code/<repo>/.env.example .env && php artisan key:generate
npm ci --ignore-scripts && npm run build
```

Also, in a worktree with an empty `vendor/`, the first
`composer update <names>` installed the tree and **did not move the lock**
(three repos, 2026-11-28). Check `git diff --stat composer.lock`
and run it again if nothing changed.

A repo can hold a deliberate tripwire: a test that fails on **every** bump of one
package until somebody re-checks a workaround. Look in the overlay before treating
such a failure as a regression.

### Use worktrees when the working tree is dirty
Some clones frequently carry uncommitted work. `git checkout -b` would drag it onto the new branch. Use
`git worktree add -b <branch> <tmpdir> origin/main` instead — it never touches
the user's tree and never requires a stash.

### Run artisan/composer commands locally, not on the server
The server lacks `gh` and full git tooling. Do dependency work in the local
clone and deploy through the normal path. On the server itself, use POSIX tools
only (`grep`, `find`, `awk`, `sed`) — `rg` is not installed there.
