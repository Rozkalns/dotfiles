#!/usr/bin/env bash
# Resync local clones after merging — the ONLY writing script in this skill.
#
# Why this exists: sweep.sh reads local lockfiles, local node_modules and local
# vendor to produce its findings. A clone that is behind origin/main therefore
# makes the whole sweep report the PREVIOUS week's state while looking
# authoritative. Syncing is not housekeeping; it is what makes the next sweep
# true.
#
# Safety contract — this script will NEVER:
#   * git reset --hard, git clean, or git stash
#   * discard or move uncommitted work
#   * force anything
# It fast-forwards only. If a fast-forward is not possible, it reports and skips
# that repo. A repo directory can hold data that git does not track, so a
# stray `git clean` there destroys real
# data — hence the absolute prohibition rather than a conditional one.
#
# The one deletion it makes is local branches whose work is already on
# origin/main, via `git prune-merged -y` (~/projects/dotfiles/bin). That tool
# spares the current branch and worktree branches, keeps any branch with commits
# after its PR head, and writes every deleted SHA to
# ~/.local/share/git-branch-backups/. `--closed` is never passed: a branch whose
# PR was closed unmerged holds work nobody merged, so deleting it stays a human call.
#
# Usage:  sync.sh [--force-install] [--no-prune] [repo ...]
#   --force-install   run composer install / npm ci even when the lockfiles
#                     did not change (use after switching branches by hand)
#   --no-prune        leave merged local branches alone
#   repo              limit to named repos (local dir names), default: all

set -uo pipefail

INVENTORY="${FLEET_INVENTORY:-$HOME/code/server/projects.yaml}"
CODE_ROOT="${FLEET_CODE_ROOT:-$HOME/code}"
FORCE_INSTALL=0
PRUNE=1
declare -a ONLY=()

for arg in "$@"; do
    case "$arg" in
        --force-install) FORCE_INSTALL=1 ;;
        --no-prune) PRUNE=0 ;;
        -*) echo "unknown flag: $arg" >&2; exit 2 ;;
        *) ONLY+=("$arg") ;;
    esac
done

[ -r "$INVENTORY" ] || { echo "cannot read inventory: $INVENTORY" >&2; exit 2; }

declare -a SLUGS=()
while IFS= read -r slug; do
    [ -n "$slug" ] && SLUGS+=("$slug")
done < <(grep -E '^[[:space:]]*repo:[[:space:]]*' "$INVENTORY" | sed -E 's/.*repo:[[:space:]]*//' | tr -d '"' | sort -u)

declare -a NAMES=() PATHS=()
for dir in "$CODE_ROOT"/*/; do
    [ -d "$dir/.git" ] || continue
    remote=$(git -C "$dir" remote get-url origin 2>/dev/null) || continue
    slug=$(printf '%s' "$remote" | sed -E 's#.*github\.com[:/]##; s/\.git$//')
    for want in "${SLUGS[@]}"; do
        if [ "$slug" = "$want" ]; then
            name=$(basename "${dir%/}")
            if [ ${#ONLY[@]} -gt 0 ]; then
                match=0
                for o in "${ONLY[@]}"; do [ "$o" = "$name" ] && match=1; done
                [ $match -eq 1 ] || continue
            fi
            NAMES+=("$name"); PATHS+=("${dir%/}")
        fi
    done
done

printf '=== FLEET SYNC — %s ===\n' "$(date -u '+%Y-%m-%d %H:%M UTC')"
declare -a SUMMARY=()

for i in "${!NAMES[@]}"; do
    name="${NAMES[$i]}"; dir="${PATHS[$i]}"
    printf '\n--- %s ---\n' "$name"

    branch=$(git -C "$dir" rev-parse --abbrev-ref HEAD)
    git -C "$dir" fetch origin --quiet

    # Uncommitted work is reported, never touched. It is not a reason to skip:
    # a fast-forward that does not collide is perfectly safe alongside it.
    dirty=$(git -C "$dir" status --porcelain | wc -l | tr -d ' ')
    [ "$dirty" -gt 0 ] && {
        echo "uncommitted changes present ($dirty) — left exactly as they are:"
        git -C "$dir" status --porcelain | sed 's/^/    /'
    }

    # A clone left on a finished feature branch is the usual case after a merge,
    # and skipping it is what made 2026-10-31's sweep report two repos
    # as stuck on an old 0.x package when origin/main had the newer one.
    # So: when the branch's work is already on origin/main and no TRACKED file is
    # modified, switch to main. Untracked files ride along; `git switch` refuses,
    # changing nothing, if one would be overwritten. A branch with unmerged work
    # or tracked edits is still skipped — that one stays a human call.
    if [ "$branch" != "main" ]; then
        tip=$(git -C "$dir" rev-parse HEAD)
        landed=""
        if git -C "$dir" merge-base --is-ancestor "$tip" origin/main; then
            landed="merged"
        elif [ "$(git -C "$dir" merge-tree --write-tree origin/main "$tip" 2>/dev/null | head -1)" = "$(git -C "$dir" rev-parse 'origin/main^{tree}')" ]; then
            landed="in-base"
        elif slug=$(git -C "$dir" remote get-url origin | sed -E 's#.*github\.com[:/]##; s/\.git$//') \
             && [ "$(gh pr list --repo "$slug" --head "$branch" --state merged --limit 5 --json headRefOid \
                     -q "map(select(.headRefOid == \"$tip\")) | length" 2>/dev/null)" = 1 ]; then
            landed="pr-merged"
        fi
        if [ -n "$landed" ] && [ -z "$(git -C "$dir" status --porcelain --untracked-files=no)" ]; then
            if git -C "$dir" switch -q main 2>&1 | sed 's/^/    /'; then
                echo "was on '$branch' ($landed into origin/main) — switched to main"
                branch=main
            else
                echo "  !! could not switch '$branch' → main (an untracked file would be overwritten?)"
            fi
        fi
    fi

    # Before the branch check on purpose: a repo left on a feature branch still
    # accumulates merged branches, and prune-merged never touches the current one.
    # Never delete a branch by hand with `git branch -D` instead: prune-merged
    # proves the work landed first and writes the SHA to the backup file.
    pruned=""
    if [ $PRUNE -eq 1 ]; then
        if command -v git-prune-merged >/dev/null; then
            echo "pruning merged local branches..."
            out=$(cd "$dir" && git prune-merged -y 2>&1 | grep -v '^Fetching origin')
            printf '%s\n' "$out" | sed '/^$/d; s/^/    /'
            n=$(printf '%s' "$out" | sed -n 's/^Deleted \([0-9]*\) branch.*/\1/p')
            pruned=" pruned:${n:-0}"
        else
            echo "git-prune-merged not on PATH — branch pruning skipped"
        fi
    fi

    if [ "$branch" != "main" ]; then
        echo "  !! on branch '$branch' with work not on origin/main, or tracked edits — skipping."
        echo "     sweep.sh findings for this repo stay VOID until it is on an up-to-date main."
        SUMMARY+=("$name: SKIPPED (on $branch — sweep findings void)$pruned")
        continue
    fi

    before=$(git -C "$dir" rev-parse HEAD)
    behind=$(git -C "$dir" rev-list --count HEAD..origin/main)
    ahead=$(git -C "$dir" rev-list --count origin/main..HEAD)

    if [ "$ahead" -gt 0 ]; then
        echo "local main is $ahead commit(s) AHEAD of origin — not fast-forwardable, skipping"
        SUMMARY+=("$name: SKIPPED (ahead $ahead, diverged)$pruned")
        continue
    fi

    if [ "$behind" -eq 0 ]; then
        echo "already level with origin/main ($(git -C "$dir" rev-parse --short HEAD))"
    else
        echo "fast-forwarding $behind commit(s)..."
        # `git up` (dotfiles) is the same fetch + fast-forward-only the user runs by hand.
        if command -v git-up >/dev/null; then ff=(up); else ff=(merge --ff-only origin/main); fi
        if ! git -C "$dir" "${ff[@]}" 2>&1 | sed 's/^/    /'; then
            echo "  !! fast-forward REFUSED — most likely a local edit to a file the"
            echo "     incoming commits also touch. Resolve by hand; nothing was changed."
            SUMMARY+=("$name: FAILED (ff refused)$pruned")
            continue
        fi
    fi
    after=$(git -C "$dir" rev-parse HEAD)

    # Reinstall when the lockfile moved in this pull OR the installed tree already
    # disagrees with it. The second case is drift left by an earlier pull that
    # skipped its install; checking only this pull's diff let it persist (one
    # vendor/ sat on framework 13.30.1 against a 13.31.0 lockfile, 2026-09-30).
    # `npm ci` deletes and rebuilds node_modules, so an in-sync tree is left alone.
    changed=""
    if [ "$before" != "$after" ]; then
        changed=$(git -C "$dir" diff --name-only "$before" "$after" -- composer.lock package-lock.json)
    fi

    # A package of ours ignores its composer.lock, so `composer install` would keep old
    # versions. Re-resolve it instead, and only when its composer.json moved.
    composer_cmd=install
    if [ -f "$dir/composer.json" ] && ! git -C "$dir" ls-files --error-unmatch composer.lock >/dev/null 2>&1; then
        composer_cmd=update
        [ "$before" != "$after" ] && changed="$changed $(git -C "$dir" diff --name-only "$before" "$after" -- composer.json | sed 's/json/lock/')"
    fi

    composer_drift=0
    if [ "$composer_cmd" = install ] && [ -f "$dir/composer.lock" ]; then
        composer_drift=$(cd "$dir" && COMPOSER_NO_INTERACTION=1 composer install --dry-run --no-scripts 2>&1 \
            | grep -cE '^[[:space:]]+- (Upgrading|Downgrading|Installing|Removing)')
    fi
    # Compares the lockfile to npm's own record of what is installed. Optional
    # packages absent here are other platforms' binaries (linux-x64), not drift.
    npm_drift=0
    if [ -f "$dir/package-lock.json" ]; then
        if [ -f "$dir/node_modules/.package-lock.json" ]; then
            npm_drift=$(jq -n --slurpfile a "$dir/package-lock.json" --slurpfile b "$dir/node_modules/.package-lock.json" '
                [$a[0].packages | to_entries[] | select(.key != "")
                 | select(($b[0].packages[.key].version) != .value.version)
                 | select((.value.optional == true and $b[0].packages[.key] == null) | not)] | length')
        else
            npm_drift=1
        fi
    fi

    did=""
    if [ -f "$dir/composer.json" ] && { [ $FORCE_INSTALL -eq 1 ] || [ "$composer_drift" -gt 0 ] || printf '%s' "$changed" | grep -q 'composer.lock'; }; then
        [ "$composer_drift" -gt 0 ] && echo "vendor/ differs from composer.lock ($composer_drift package(s))"
        echo "composer $composer_cmd..."
        (cd "$dir" && composer "$composer_cmd" --no-interaction 2>&1 | tail -4 | sed 's/^/    /')
        did="$did composer"
    fi
    if [ -f "$dir/package-lock.json" ] && { [ $FORCE_INSTALL -eq 1 ] || [ "$npm_drift" -gt 0 ] || printf '%s' "$changed" | grep -q 'package-lock.json'; }; then
        [ "$npm_drift" -gt 0 ] && echo "node_modules/ differs from package-lock.json ($npm_drift package(s))"
        echo "npm ci..."
        (cd "$dir" && npm ci 2>&1 | tail -4 | sed 's/^/    /')
        did="$did npm"
    fi
    [ -z "$did" ] && { echo "installed tree matches the lockfiles — install skipped"; did=" (none needed)"; }

    SUMMARY+=("$name: $(git -C "$dir" rev-parse --short "$before")..$(git -C "$dir" rev-parse --short "$after") installed:$did$pruned")
done

printf '\n=== SUMMARY ===\n'
for line in "${SUMMARY[@]}"; do echo "  $line"; done
cat <<'EOF'

Re-run sweep.sh after this: its findings are only as current as these clones.
EOF
