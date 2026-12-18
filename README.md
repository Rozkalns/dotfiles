# Dotfiles

<a href="https://github.com/Rozkalns">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="art/preview.png">
    <img alt="Terminal preview" src="art/preview.png">
  </picture>
</a>

<p>
  <img src="https://img.shields.io/badge/macOS-000000?logo=apple&logoColor=white" alt="macOS">
  <img src="https://img.shields.io/badge/Linux-FCC624?logo=linux&logoColor=black" alt="Linux">
  <img src="https://img.shields.io/badge/shell-zsh-89dceb" alt="Zsh">
  <img src="https://img.shields.io/badge/theme-Catppuccin_Mocha-cba6f7" alt="Catppuccin Mocha">
  <img src="https://img.shields.io/badge/license-MIT-blue" alt="License">
</p>

Personal development environment configuration for **macOS and Linux**.

**Repository:** [github.com/Rozkalns/dotfiles](https://github.com/Rozkalns/dotfiles)

## Table of Contents

- [Quick Start](#quick-start)
- [Agent Skills](#agent-skills)
- [What's Included](#whats-included)
- [Installation](#installation)
- [Features](#features)
- [Customization](#customization)
- [Maintenance](#maintenance)
- [Git](#git)
- [Work Computer Setup](#work-computer-setup)
- [Troubleshooting](#troubleshooting)
- [Credits](#credits)

## Quick Start

```bash
git clone git@github.com:Rozkalns/dotfiles.git ~/.dotfiles
cd ~/.dotfiles
make
```

## Agent Skills

The skills in [`dot-agents/.agents/skills/`](dot-agents/.agents/skills/) work without the rest of the dotfiles. Install them with the [`skills`](https://skills.sh) CLI for Claude Code, Codex, Cursor and other agents:

```bash
npx skills add Rozkalns/dotfiles --list              # see what is there
npx skills add Rozkalns/dotfiles --skill grilling -g # install one skill globally
npx skills update -g                                 # pull later changes
```

[topgrade](https://github.com/topgrade-rs/topgrade) 18 and later runs `skills update` for you. For where the skills come from and credits, see the [skills README](dot-agents/.agents/skills/README.md).

## What's Included

### 🎨 Theme
- **Catppuccin Mocha** — consistent across Starship, Neovim, WezTerm, btop, Zsh

### 🐚 Shell
- **Zsh** with Starship prompt, syntax highlighting, and autosuggestions
- **Modern CLI tools** — bat, eza, fzf, ripgrep, zoxide, fd
- Custom aliases and functions

### ⌨️ Editors
- **Neovim** — minimal config with Catppuccin theme
- **Vim** — portable fallback

### 🖥️ Terminal
- **WezTerm** — GPU-accelerated with Catppuccin and custom keybindings

### 🍺 Package Management
- **Homebrew** — works on macOS and Linux
- Separate `Brewfile` (CLI tools) and `Caskfile` (GUI apps)

### 🍎 macOS Configuration
- Comprehensive system defaults (keyboard, trackpad, Finder, Dock)
- Automated Dock setup
- Default file associations
- Hot corner: bottom-left locks screen
- Touch ID for `sudo` (via `/etc/pam.d/sudo_local`, survives OS updates)

### 🔧 Utilities
- **GNU stow** — symlink management
- **Makefile** — task orchestration
- **bin/** — helper scripts (`is-macos`, `is-linux`, `is-executable`, etc.)
- **topgrade** — update everything with one command

## Installation

```bash
make              # Full install (auto-detects OS)
make macos        # macOS-specific
make linux        # Linux-specific
make link         # Symlinks only
make brew         # Packages only
make defaults     # macOS defaults only
make themes       # Catppuccin themes only
make dock         # Dock setup only
make unlink       # Remove symlinks
make help         # Show all commands
```

## Features

### Automated macOS Setup

**Keyboard & Trackpad:** blazingly fast key repeat, tap to click, three-finger swipe, no smart quotes

**Finder:** hidden files visible, path bar, no `.DS_Store` on network drives, list view by default

**System:** screenshots → `~/Screenshots`, no boot sound, no window animations, battery % in menu bar

**Dock:** auto-hide, 48px, bottom-left corner locks screen, no bouncing icons

## Customization

### Add a new package

```bash
brew install package-name
echo 'brew "package-name"' >> homebrew/Brewfile
```

### Add a new config

```bash
mkdir -p config/myapp
cp ~/.config/myapp/config config/myapp/
make link
```

### Modify macOS defaults

Edit `scripts/osx-defaults.sh`. Find settings at [macos-defaults.com](https://macos-defaults.com/).

## Maintenance

```bash
make update                                        # Update everything via topgrade
brew bundle dump --file=homebrew/Brewfile --force  # Sync Brewfile with installed packages
```

## Git

All git settings and aliases are in one file, `config/git/config`, linked to `~/.config/git/config`. Do not create `~/.gitconfig`: git reads it last, so it overrides this file.

Private settings are not in this repo. The config includes `~/.config/git-private/user`, and skips it if it does not exist:

| File | Contents | How to get it |
|------|----------|---------------|
| `user` | name and email for this machine (work or personal) | `make git-setup` |
| other files | work aliases, included from `user` with `[includeIf "gitdir:<work folder>/"]` | copy them by hand from the old work computer |

**New machine:**
```bash
make link && make git-setup
```

**Existing machine** (set up before the single-file change):
```bash
git pull && make migrate && make link && make hooks    # run `make git-setup` too if the migration asks for it
```

Run `make migrate` before `make link`: until the migration has run, stow stops with "existing target is not owned by stow: git".

The migration moves an old `~/.gitconfig` to `~/.gitconfig.bak-<timestamp>` and copies its name and email to `~/.config/git-private/user`. It also moves an old `~/.config/git` folder to `~/.config/git.bak-<timestamp>` and links `~/.config/git` the way stow does.

`git up` (`bin/git-up`) brings a repo up to date without switching branches: it fast-forwards the default branch (also when another worktree has it checked out), pulls the current branch's upstream, updates submodules, and prints how far behind the default branch you are. Submodules use the pinned commits unless a repo sets `git config up.submodules remote` (or `none`). `git up -h` explains the details.

Check which file a setting comes from:
```bash
git config --show-origin --get user.email
```

## Work Computer Setup

**Safe to use:** editor configs, shell config, aliases, WezTerm

**Git:** run `make git-setup` with the work email, then copy the work alias files in `~/.config/git-private/` from the old work computer and add their `includeIf` lines to `user`.

**Review first:**
- `homebrew/Brewfile` — contains personal apps (Spotify, etc.)
- `scripts/osx-defaults.sh` — changes system preferences
- When prompted for computer name, say `n` to keep the company name

## Troubleshooting

**Symlinks not working:**
```bash
make unlink && make link
```

**Shell not picking up changes:**
```bash
source ~/.zshrc
```

**Brew issues:**
```bash
brew doctor && brew update
```

## Credits

Heavily inspired by [webpro/dotfiles](https://github.com/webpro/dotfiles) — Makefile orchestration, GNU stow usage, and bin utilities approach.

- [webpro/awesome-dotfiles](https://github.com/webpro/awesome-dotfiles)
- [Catppuccin](https://github.com/catppuccin)

## License

Personal configurations. Feel free to use and adapt. No warranty provided.