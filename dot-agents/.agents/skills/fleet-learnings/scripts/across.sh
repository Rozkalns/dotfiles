#!/usr/bin/env bash
# Show the same thing across every repo in the fleet, so "do the others have
# this?" is answered by looking rather than by remembering.
#
#   across.sh --file peck.json
#   across.sh --grep 'paths-ignore' .github/workflows/ci.yml
#   across.sh --cmd 'jq -c .ignore.paths peck.json'
#   across.sh --cmd 'git log --oneline -1' --repos foo,bar
#   across.sh --list                 # every git checkout found
#   across.sh --list --apps          # only those that are deployable apps
#
# Repos are discovered, not hardcoded: every git checkout directly under
# $FLEET_ROOT (default ~/code). Narrow with --repos, or with --apps, which keeps
# only checkouts containing $FLEET_MARKER (default `artisan`) — that separates
# the deployed apps a standard applies to from libraries and scratch repos.
# Read-only by construction: --cmd runs whatever you give it, so give it reads.
set -uo pipefail

FLEET_ROOT="${FLEET_ROOT:-$HOME/code}"
FLEET_MARKER="${FLEET_MARKER:-artisan}"
APPS_ONLY=0

discover_repos() {
    local d
    for d in "$FLEET_ROOT"/*/; do
        [ -d "$d/.git" ] || continue
        [ "$APPS_ONLY" -eq 1 ] && [ ! -e "$d/$FLEET_MARKER" ] && continue
        basename "$d"
    done
}

MODE=""
ARG=""
PATH_ARG="."
REPOS=()

while [ $# -gt 0 ]; do
    case "$1" in
        --file)  MODE="file"; ARG="${2:-}"; shift 2 ;;
        --cmd)   MODE="cmd";  ARG="${2:-}"; shift 2 ;;
        --list)  MODE="list"; ARG="list"; shift ;;
        --apps)  APPS_ONLY=1; shift ;;
        --grep)
            MODE="grep"; ARG="${2:-}"; shift 2
            case "${1:-}" in ""|--*) ;; *) PATH_ARG="$1"; shift ;; esac
            ;;
        --repos) IFS=',' read -r -a REPOS <<< "${2:-}"; shift 2 ;;
        -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done

if [ ${#REPOS[@]} -eq 0 ]; then
    while IFS= read -r r; do REPOS+=("$r"); done < <(discover_repos)
fi

if [ ${#REPOS[@]} -eq 0 ]; then
    echo "No git checkouts found under $FLEET_ROOT. Set FLEET_ROOT." >&2
    exit 1
fi

if [ "$MODE" = "list" ]; then
    for repo in "${REPOS[@]}"; do
        printf '%-24s %s\n' "$repo" "$(git -C "$FLEET_ROOT/$repo" remote get-url origin 2>/dev/null || echo '(no origin)')"
    done
    exit 0
fi

if [ -z "$MODE" ] || [ -z "$ARG" ]; then
    sed -n '2,17p' "$0"
    exit 2
fi

for repo in "${REPOS[@]}"; do
    dir="$FLEET_ROOT/$repo"

    if [ ! -d "$dir" ]; then
        printf '\n=== %-20s MISSING at %s\n' "$repo" "$dir"
        continue
    fi

    branch="$(git -C "$dir" branch --show-current 2>/dev/null || echo '?')"
    printf '\n=== %-20s (%s)\n' "$repo" "$branch"

    case "$MODE" in
        file)
            if [ -f "$dir/$ARG" ]; then
                sed 's/^/    /' "$dir/$ARG"
            else
                echo "    (no $ARG)"
            fi
            ;;
        grep)
            if out="$(grep -rn "$ARG" "$dir/$PATH_ARG" 2>/dev/null)"; then
                echo "$out" | sed "s|$dir/||" | sed 's/^/    /'
            else
                echo "    (no match)"
            fi
            ;;
        cmd)
            ( cd "$dir" && eval "$ARG" ) 2>&1 | sed 's/^/    /'
            ;;
    esac
done

echo
