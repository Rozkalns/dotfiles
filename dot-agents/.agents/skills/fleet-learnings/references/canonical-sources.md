# Where a learning belongs

Several Laravel apps share one toolchain. Everything shared is authored in a
canonical directory outside the repos — by default `~/code/server` — which is
**deliberately not a git repo**: it is the local source of truth and holds
infrastructure detail that must never enter a code repo.

Confirm the actual layout before relying on the paths below:

```bash
bash ~/.claude/skills/fleet-learnings/scripts/across.sh --list --apps
ls ~/code/server ~/code/server/fleet-rules
```

## Routing table

Pick exactly one home. If a learning seems to want two, it is usually two
learnings — split it.

| The learning is… | Home | Reaches repos by |
|---|---|---|
| How code is written (naming, layering, validation, test style) | `fleet-rules/_fleet/<area>.md` | sync script → each repo's `.ai/rules/` |
| Same, but one app genuinely differs | `fleet-rules/<app>/<area>.md` (overrides the `_fleet` file of the same name) | sync script |
| Tooling, CI, composer scripts, PHP version, deploy, config files | `FLEET-STANDARDS.md` (numbered sections) | Humans/agents reading it; you apply it per repo |
| A fact about a server, site, domain or container | `projects.yaml` | Read directly; never copied into repos |
| A runbook for an incident class | `<topic>.md` beside the standards | Linked from the standards or memory |
| Genuinely specific to one app's domain or client | that repo's own instructions file (`CLAUDE.md`) | Committed with the repo |
| How *you* like to work; a preference, not a rule | `~/.claude/memory/` or the project memory dir | Personal, never shared |

## The traps

**`.ai/rules/` inside a repo is generated output.** The sync script copies
`_fleet/*.md` plus `<app>/*.md` into it and rebuilds `index.md` from each file's
`paths:` frontmatter, deleting the files it manages first. Edit a rule in the repo
and the next sync silently reverts it. Laravel Boost's `record-rule` tool writes
there too, so its "always use record-rule" guidance is wrong here — the note
belongs in the canonical `fleet-rules/`.

**The sync script may not cover every app.** It carries its own default list, and
an app absent from it gets no rules tree from this mechanism — so a code-convention
learning does not reach it automatically. Diff that list against
`across.sh --list --apps` and say so when recording rollout state.

**Directory name may differ from repo name**, so never infer one from the other.
`across.sh --list` prints both.

**Infrastructure identifiers must never land in a code repo.** Hostnames, IPs and
control-panel URLs are blocked by a pre-push hook reading
`~/.config/leak-guard/secret-denylist.txt`. When a standard needs to reference the server,
name the inventory file (`projects.yaml`) rather than inlining the detail. If the
hook fires, rewrite the text — `ALLOW_DENYLIST_PUSH=1` exists for genuine
exceptions, and a learning write-up is not one.

**The canonical directory has no git.** Nothing to commit, no PR, no review. That
cuts both ways: writing there is frictionless, and there is no history to recover a
bad edit from. Read the surrounding section before editing so you match its
structure and do not duplicate an existing rule.

## House style for each destination

**`fleet-rules/*.md`** — the rule, not the evidence. No counts, ratios or file
lists; that is proof for the review, not part of the rule. Fleet-wide first: a
per-app file is earned only when apps genuinely differ. Where the standard is
agreed but the code has not caught up, add a `> **Migration:**` note so agents
write new code correctly without churning old code. Skip anything Pint or Rector
already enforces — record only what a tool would *fight* or cannot decide.

**`FLEET-STANDARDS.md`** — the opposite: evidence carries the argument here,
because these are decisions someone will want to re-litigate. Measured numbers,
dates, the repo it was learned on, and the exact error text. Sections are
numbered and cross-referenced (`(§5)`), so add to the right one rather than
appending at the end. It already records rollout state per app; keep that honest.

**`projects.yaml`** — facts only, with the same key layout as its siblings. Its
comments carry security warnings; do not strip them.

## Recording rollout state

A standard that says "all apps do X" when two do not is worse than no standard,
because the next person trusts it instead of looking. Survey with
`scripts/across.sh`, then write what is actually true — which apps have it, which
is the biggest remaining win, and which is deliberately exempt and why.
