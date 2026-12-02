#!/bin/bash
# Migration: OpenSpec from Homebrew, its skills installed by the CLI
#
# Before: the OpenSpec CLI came from Herd's npm, which topgrade never updated
# (its node step is disabled), and copies of OpenSpec's generated skills and
# /opsx:* commands were kept in the dotfiles. They sat at 1.14.1 while 2.2.0
# was out. OpenSpec 2.0 removed the /opsx:* commands (now /openspec-propose
# and so on) and 2.2 added the /openspec router.
#
# After: Homebrew installs the CLI (topgrade updates it), and
# bin/openspec-skills installs its skills into ~/.agents/skills, outside the
# dotfiles. topgrade re-runs that script after each update.
#
# This removes the old npm CLI, the stow links left dangling by deleting the
# vendored copies, the /opsx command folder, and the source-command-opsx-*
# folders an earlier Codex conversion left in ~/.agents/skills.

up() {
    if ! command -v brew >/dev/null 2>&1; then
        warning "brew not found; OpenSpec moves to Homebrew on the next run."
        return "$SKIP_EXIT"
    fi

    brew list openspec >/dev/null 2>&1 || brew install openspec

    # Remove every other openspec on PATH. An npm copy can sit under any Node
    # (Herd's, ~/.nvm), so use the npm next to each binary. npm starts with
    # `#!/usr/bin/env node`, so that folder must also come first on PATH, or it
    # runs under another Node and looks in that Node's global folder.
    local brew_prefix bin dir
    brew_prefix="$(brew --prefix)"
    while IFS= read -r bin; do
        case "$bin" in "$brew_prefix"/*) continue ;; esac
        dir="$(dirname "$bin")"
        if [ -x "$dir/npm" ]; then
            PATH="$dir:$PATH" "$dir/npm" uninstall -g @fission-ai/openspec
        fi
        if [ -e "$bin" ]; then
            error "Old openspec still at $bin; remove it by hand, then run make migrate."
            return 1
        fi
    done < <(type -aP openspec | awk '!seen[$0]++')
    hash -r

    local link
    for link in "$HOME"/.agents/skills/openspec* "$HOME"/.claude/skills/openspec*; do
        if [ -L "$link" ] && [ ! -e "$link" ]; then
            rm "$link"
        fi
    done
    if [ -L "$HOME/.claude/commands/opsx" ] || [ -d "$HOME/.claude/commands/opsx" ]; then
        rm -rf "$HOME/.claude/commands/opsx"
    fi
    rm -rf "$HOME"/.agents/skills/source-command-opsx-*

    "$DOTFILES_DIR/bin/openspec-skills"
}
