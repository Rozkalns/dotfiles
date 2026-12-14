#!/usr/bin/env bash
# Fleet dependency sweep — READ-ONLY collector.
#
# Gathers everything the weekly dependabot review needs, in one pass, so the
# agent spends its tokens on judgement instead of on twenty tool calls.
#
# This script NEVER writes: no merges, no commits, no lockfile edits, no
# `npm audit fix`. Acting on the findings is the agent's job, under the rules
# in ../SKILL.md. Keep it that way — a collector that can mutate is a collector
# nobody dares run.
#
# Usage:  sweep.sh [--quick] [repo ...]
#   --quick   skip `composer outdated` (the slow part, ~30-60s/repo)
#   repo      limit to named repos (local dir names), default: all in the fleet
#
# Exit code is always 0 unless the inventory itself can't be read — findings are
# reported, not signalled, because "nothing outdated" and "audit failed" must
# not look the same to the caller.

set -uo pipefail

INVENTORY="${FLEET_INVENTORY:-$HOME/code/server/projects.yaml}"
CODE_ROOT="${FLEET_CODE_ROOT:-$HOME/code}"
OVERLAY="${FLEET_OVERLAY:-$HOME/code/server/guides/fleet-deps.md}"
QUICK=0
declare -a ONLY=()
declare -a STALE=()

for arg in "$@"; do
    case "$arg" in
        --quick) QUICK=1 ;;
        -*) echo "unknown flag: $arg" >&2; exit 2 ;;
        *) ONLY+=("$arg") ;;
    esac
done

[ -r "$INVENTORY" ] || { echo "cannot read inventory: $INVENTORY" >&2; exit 2; }

# Every repo's composer.json declares a `vcs` repository at
# git@github.com:Rozkalns/laravel-telegram-alerts.git, so `composer outdated`
# opens an SSH connection to github.com per repo to enumerate its tags. If ssh
# reaches for a passphrase-protected key, that is an interactive prompt — the
# sweep then sits there asking for a passphrase once per repo, three attempts
# each. BatchMode makes an unusable key fail instantly instead of prompting.
export GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh -o BatchMode=yes}"
export GIT_TERMINAL_PROMPT=0
export COMPOSER_NO_INTERACTION=1

hr() { printf '\n========================================================\n%s\n========================================================\n' "$1"; }
sub() { printf '\n--- %s ---\n' "$1"; }

# ---------------------------------------------------------------------------
# Resolve fleet: GitHub slug -> local clone.
#
# Do NOT assume the local directory equals the repo basename. The two
# do differ in this fleet. Match on the git remote instead; that is the only
# link that cannot drift.
# ---------------------------------------------------------------------------
declare -a SLUGS=()
while IFS= read -r slug; do
    [ -n "$slug" ] && SLUGS+=("$slug")
done < <(grep -E '^[[:space:]]*repo:[[:space:]]*' "$INVENTORY" | sed -E 's/.*repo:[[:space:]]*//' | tr -d '"' | sort -u)

[ ${#SLUGS[@]} -gt 0 ] || { echo "no 'repo:' entries found in $INVENTORY" >&2; exit 2; }

declare -a NAMES=() PATHS=() REPOS=()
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
            # A composer.json without a committed lockfile is a package of ours, not an
            # app. Packages go first: an app can only pick up a fix once it is released.
            if git -C "$dir" cat-file -e origin/main:composer.json 2>/dev/null \
                && ! git -C "$dir" cat-file -e origin/main:composer.lock 2>/dev/null; then
                NAMES=("$name" ${NAMES[@]+"${NAMES[@]}"}); PATHS=("${dir%/}" ${PATHS[@]+"${PATHS[@]}"})
                REPOS=("$slug" ${REPOS[@]+"${REPOS[@]}"})
            else
                NAMES+=("$name"); PATHS+=("${dir%/}"); REPOS+=("$slug")
            fi
        fi
    done
done

hr "FLEET DEPENDENCY SWEEP — $(date -u '+%Y-%m-%d %H:%M UTC')"
echo "inventory: $INVENTORY"
if [ -r "$OVERLAY" ]; then
    echo "overlay:   $OVERLAY  (per-repo rules: read before acting)"
else
    echo "!! NO OVERLAY at $OVERLAY: per-repo deploy rules unknown. Report only; do not merge, push or sync."
fi
printf 'resolved %d repo(s):\n' "${#NAMES[@]}"
for i in "${!NAMES[@]}"; do printf '  %-14s %-24s %s\n' "${NAMES[$i]}" "${REPOS[$i]}" "${PATHS[$i]}"; done

# Report any inventory repo with no local clone — an unswept repo must be loud,
# never silently absent from the report.
for want in "${SLUGS[@]}"; do
    found=0
    for r in "${REPOS[@]:-}"; do [ "$r" = "$want" ] && found=1; done
    [ $found -eq 0 ] && echo "  !! NO LOCAL CLONE for $want — not swept, findings below are incomplete"
done

for i in "${!NAMES[@]}"; do
    name="${NAMES[$i]}"; dir="${PATHS[$i]}"; repo="${REPOS[$i]}"
    hr "$name  ($repo)"

    sub "working tree"
    git -C "$dir" fetch origin --quiet 2>/dev/null
    git -C "$dir" status -sb 2>&1 | head -8
    # Every finding below is read from THIS clone's lockfiles, node_modules and
    # vendor. If the clone is behind, the audits and outdated lists describe an
    # older tree while looking authoritative. Say so loudly rather than leaving
    # it to a "[behind N]" that is easy to skim past.
    behind=$(git -C "$dir" rev-list --count HEAD..origin/main 2>/dev/null || echo 0)
    on=$(git -C "$dir" branch --show-current)
    if [ "${behind:-0}" -gt 0 ] || [ "$on" != main ]; then
        echo "  !! STALE: on '${on:-detached}', $behind commit(s) behind origin/main. Audit and"
        echo "     outdated results below describe the OLD tree. Run scripts/sync.sh, then re-run."
        STALE+=("$name (on ${on:-detached}, behind $behind)")
    fi

    # --- open PRs -----------------------------------------------------------
    sub "open PRs (+ CI)"
    prs=$(gh pr list --repo "$repo" --state open --limit 50 \
            --json number,title,author,createdAt,mergeStateStatus,statusCheckRollup 2>/dev/null)
    if [ -z "$prs" ] || [ "$prs" = "[]" ]; then
        echo "(none open)"
    else
        printf '%s' "$prs" | jq -r '.[] |
            "#\(.number) [\(.author.login)] \(.createdAt[0:10]) \(.mergeStateStatus)\n  \(.title)\n  checks: " +
            (if (.statusCheckRollup // []) | length == 0 then "(none)"
             else ([.statusCheckRollup[] | "\(.name // .context)=\(.conclusion // .state)"] | join(" ")) end)'
    fi

    # --- has dependabot run this cycle? ------------------------------------
    # A repo with zero open dependabot PRs is ambiguous: either up to date, or
    # the run has not fired yet, or the composer solve failed outright (see
    # references/known-traps.md, "PHP floor"). Print the timing evidence so the
    # agent can tell which, instead of guessing.
    sub "dependabot cadence"
    last_open=$(printf '%s' "$prs" | jq -r '[.[] | select(.author.login=="app/dependabot") | .createdAt] | sort | last // "none"' 2>/dev/null)
    last_any=$(gh pr list --repo "$repo" --state all --author app/dependabot --limit 3 \
                 --json number,state,createdAt --jq '.[] | "\(.createdAt[0:16]) \(.state) #\(.number)"' 2>/dev/null)
    echo "newest OPEN dependabot PR:  $last_open"
    echo "most recent dependabot PRs (any state):"
    printf '%s\n' "${last_any:-  (none ever)}" | sed 's/^/  /'

    # --- security alerts ----------------------------------------------------
    sub "dependabot alerts / settings"
    alerts_on=$(gh api "/repos/$repo/vulnerability-alerts" --silent -i 2>/dev/null | head -1 | grep -c '204' || true)
    autofix=$(gh api "/repos/$repo/automated-security-fixes" --jq '.enabled' 2>/dev/null || echo "?")
    echo "vulnerability-alerts enabled: $( [ "${alerts_on:-0}" -ge 1 ] && echo yes || echo NO )   automated-security-fixes: $autofix"
    open_alerts=$(gh api "/repos/$repo/dependabot/alerts?state=open&per_page=50" \
        --jq '.[] | "\(.security_advisory.severity)\t\(.dependency.package.name)\t\(.security_advisory.summary)"' 2>/dev/null)
    printf '%s\n' "${open_alerts:-(no open alerts reported by GitHub)}"

    # --- composer -----------------------------------------------------------
    # A package commits no lockfile, so resolve origin/main's composer.json from scratch
    # in a temp dir, as its CI does, and read the findings from that. The clone stays untouched.
    comp="$dir"; ref=origin/main; pkg_tmp=""; locked=""
    if [ -f "$dir/composer.json" ] && ! git -C "$dir" cat-file -e origin/main:composer.lock 2>/dev/null; then
        sub "package: unreleased commits"
        tag=$(git -C "$dir" describe --tags --abbrev=0 origin/main 2>/dev/null)
        echo "latest tag: ${tag:-none}"
        git -C "$dir" log --oneline ${tag:+"$tag.."}origin/main | sed 's/^/  /'
        echo "  ^ apps get these only after a new tag. Changes to dev tools alone need no release."

        pkg_tmp=$(mktemp -d); comp="$pkg_tmp"; ref=HEAD; locked="--locked"
        git -C "$dir" show origin/main:composer.json > "$comp/composer.json"
        if (cd "$comp" && composer update --no-install --no-scripts --no-interaction >resolve.log 2>&1); then
            git -C "$comp" init -q && git -C "$comp" add -f composer.json composer.lock
            git -C "$comp" -c core.hooksPath=/dev/null -c user.name=sweep -c user.email=sweep@localhost \
                -c commit.gpgsign=false commit -qm resolve
        else
            echo "!! composer could not resolve this package. The composer findings below are VOID:"
            tail -15 "$comp/resolve.log" | sed 's/^/    /'
        fi
    fi

    if [ -f "$dir/composer.json" ]; then
        sub "composer audit"
        # One line per advisory. The plain format spends ~9 lines on each, and the
        # `| tail -20` this replaced hid most of one repo's advisories (2026-11-28).
        # composer exits non-zero when it finds any, so judge by the JSON, not $?.
        ca_json=$(cd "$comp" && composer audit --locked --format=json --no-interaction 2>/dev/null)
        if ! printf '%s' "$ca_json" | jq -e . >/dev/null 2>&1; then
            echo "!! composer audit failed — rerun it in $dir by hand"
        else
            printf '%s' "$ca_json" | jq -r '
                ([.advisories | to_entries[] | .key as $p | .value[]
                    | "\($p)\t\(.advisoryId)\t\(.cve // "no CVE")\t\(.title)"]
                 | if length == 0 then "(no advisories)" else "\(length) advisories:", .[] end),
                (.abandoned // {} | to_entries[] | "abandoned: \(.key)")'
        fi

        if [ $QUICK -eq 0 ]; then
            sub "composer outdated (direct)"
            # Keep composer's stderr: discarding it once turned an ssh passphrase
            # prompt into a bare padlock with no explanation. Show it on failure.
            co_err=$(mktemp)
            if co_out=$(cd "$comp" && composer outdated --direct $locked --format=json 2>"$co_err"); then
                printf '%s' "$co_out" \
                    | jq -r '(.installed // .locked)[]? | "\(.name)\t\(.version) -> \(.latest)\t\(.["latest-status"])"'
            else
                echo "(composer outdated failed)"
                sed 's/^/    /' "$co_err" | head -20
            fi
            rm -f "$co_err"
            echo "  ^ 'update-possible' means the constraint in composer.json is BLOCKING the"
            echo "    newer version — dependabot will not open a PR for it. 'semver-safe-update'"
            echo "    means it should appear in a grouped PR; if it doesn't, that's a finding."
        else
            sub "composer outdated (direct)"; echo "(skipped: --quick)"
        fi

        # Repo-published advisories reach the audits only once GitHub reviews them, which can
        # take days. Covers every locked composer and npm package at origin/main, plus newer
        # releases whose notes mention security. Runs with --quick too.
        sub "repo security advisories that the locked versions lack"
        php "$(dirname "${BASH_SOURCE[0]}")/advisories.php" "$comp" "$ref" || echo "!! advisories.php failed"
        echo "  ^ the audits may not know these yet. A security fix is a PR now, not next week."

        sub "0.x direct deps (cannot cross 0.x -> 1.0 in the minor-patch group)"
        # Anchor the match. An unanchored /0\./ matches "^3.0.2" and "^5.0.4"
        # and buries the three real 0.x deps in a list of fifteen false hits.
        jq -r '((.require // {}) + (."require-dev" // {}))
               | to_entries[] | select(.value | test("^[~^]?0\\."))
               | "\(.key)\t\(.value)"' "$comp/composer.json" 2>/dev/null || true
    fi
    [ -n "$pkg_tmp" ] && rm -rf "$pkg_tmp"

    # --- npm ----------------------------------------------------------------
    if [ -f "$dir/package.json" ]; then
        sub "npm audit"
        (cd "$dir" && npm audit --json 2>/dev/null \
            | jq -r 'if (.vulnerabilities // {} | length) == 0 then "(clean)" else
                     (.vulnerabilities | to_entries[]
                      | "\(.value.severity)\t\(.key)\trange=\(.value.range)\tfix=\(.value.fixAvailable|tostring)\n    via: " +
                        (.value.via | map(if type=="string" then . else "\(.title) [\(.url)]" end) | join("; "))) end')

        sub "npm outdated"
        # npm exits 1 when anything is outdated; that is information, not failure.
        (cd "$dir" && npm outdated 2>&1 | head -30) || true
        echo "  ^ cross-check every line here against the open npm dependabot PR above."
        echo "    Anything npm calls outdated that dependabot did NOT propose is the"
        echo "    highest-value finding in this whole sweep. Check its publish date"
        echo "    (npm view <pkg> time --json) — older than the run means genuinely skipped."
    fi

    # --- actions ------------------------------------------------------------
    if [ -d "$dir/.github/workflows" ]; then
        sub "github actions in use"
        grep -rhoE 'uses: [^ ]+' "$dir"/.github/workflows/*.yml 2>/dev/null | sort -u | sed 's/^/  /'
    fi
done

hr "SWEEP COMPLETE"
if [ ${#STALE[@]} -gt 0 ]; then
    echo "!! STALE CLONES — every audit, outdated and version finding for these is VOID:"
    for s in "${STALE[@]}"; do echo "     $s"; done
    echo "   Run scripts/sync.sh, then re-run this sweep before reporting anything about them."
    echo
fi
cat <<'EOF'
Nothing above was modified. Next steps are in the skill body:
  1. classify each open dependabot PR (green / red / stale)
  2. reconcile npm+composer outdated against what dependabot actually proposed
  3. read release notes for the minors that matter
  4. only then merge, fix, or open PRs — respecting the per-repo deploy rules
EOF
