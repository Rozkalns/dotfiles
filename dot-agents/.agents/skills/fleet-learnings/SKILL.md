---
name: fleet-learnings
description: "Use when something learned in one repo of a multi-repo fleet should outlive that repo — triggered by 'write this to fleet standards', 'spread the learning', 'do the other repos have this?', 'apply this everywhere', 'is this fleet-wide?', 'update the standard', 'this bit us again', or by finishing a fix whose cause was not specific to the repo it was found in. Also use when a rule is found stale ('.ai/rules says X but that is wrong')."
tools: Read, Glob, Grep, Bash, Edit, Write
---

# Spread a fleet learning

Takes something learned in one repo and lands it in the canonical source **and**
in every sibling repo that needs it.

**Core principle: a learning recorded in the repo where it was found is a
learning you will pay for again.** The fleet shares one toolchain, so a trap
found in one app is usually live in the others. The work is not "write it down",
it is **route it to the source of truth, then verify each repo against it**.

**The second principle: `.ai/rules/` is generated.** Editing it inside a repo is
the most common way a fleet learning dies — the next `sync.sh` overwrites it and
nobody notices. Always edit the canonical file and re-sync.

## When this is the wrong skill

- The learning is genuinely specific to one repo (its domain, its data, its
  client). Put it in that repo's `CLAUDE.md` and stop.
- It is a backlog item, not a rule. Use the `backlog` skill.
- A tool already enforces it. Pint and Rector own formatting and most
  modernization — record only what a tool would *fight* or cannot decide.

## Procedure

**1. Survey before writing.** Never claim rollout state from memory — look:

```bash
S=~/.claude/skills/fleet-learnings/scripts/across.sh
bash $S --list --apps                                    # what the fleet actually is
bash $S --apps --file peck.json
bash $S --apps --grep 'paths-ignore' .github/workflows/ci.yml
bash $S --apps --cmd 'jq -c .ignore.paths peck.json'
```

It discovers the repos rather than trusting a hardcoded list, and `--apps` keeps
only the deployable ones. This tells you which repos already have the thing,
which diverge, and therefore what the standard should say about rollout.

The survey is also the honesty check on the learning itself: if the other repos
turn out not to have the problem, it was repo-specific and belongs in that repo's
own instructions file, not the fleet standard.

**2. Route it.** Read `references/canonical-sources.md` and pick exactly one
home. Getting this wrong is what makes learnings evaporate — most of the failure
modes in that file are misrouting, not bad writing.

**3. Write it where it belongs**, in the house style of that file:
   - State the rule, then the evidence *only* where the evidence is the
     persuasive part (a measured number, a specific error message someone will
     paste into a search).
   - Name the failure as it actually appears. People find these files by
     searching the symptom, not the cause — `SyntaxError: Unexpected token 'if'`
     is findable; "Alpine parsing issue" is not.
   - If the fleet agrees but the code has not caught up, add a
     `> **Migration:**` note so agents write new code correctly without churning
     old code.
   - Record **rollout state** explicitly, per repo, with the numbers from step 1.

**4. Propagate.** If you touched `fleet-rules/`, re-sync and commit each repo:

```bash
cd ~/code/server/fleet-rules && ./sync.sh
```

The sync script only copies — the resulting rules diff must be committed in each
repo before anyone sees it, and it may not cover every app (check its list against
`--list --apps`). The canonical directory is not itself a git repo, so there is
nothing to commit there.

**5. Apply to the sibling repos**, one PR each. Do not batch four repos into one
change you cannot test. For each: make the change, run that repo's own gate
(`composer lint` then `composer test`), open the PR.

Repos differ more than they look — a config key present in one may be absent or
shaped differently in another, so re-read the target file rather than pasting the
diff that worked elsewhere.

**6. Close the loop.** Update the rollout state you wrote in step 3 as each PR
lands, so the next person reading the standard knows what is real. An unfinished
rollout recorded honestly is fine; an unfinished rollout described as done is the
thing that makes the standard untrustworthy.

## Rules

- **Never edit generated rule files inside a repo.** The canonical source lives
  outside it and the sync script regenerates them, silently reverting your edit.
  Tools that offer to record a rule for you (e.g. Laravel Boost's `record-rule`)
  write to that generated tree, so they are wrong here for the same reason.
- **Never put server identifiers in a code repo** — hostnames, IPs, Forge URLs.
  A pre-push hook enforces this (`~/.config/leak-guard/secret-denylist.txt`); if it
  fires, fix the text, do not set `ALLOW_DENYLIST_PUSH`. Refer to
  `~/code/server/projects.yaml` by name instead.
- **Coupled changes have an order, and the order must be stated.** Some
  learnings need two files changed in sequence, where doing only the second is
  silently harmful. Write the order into the standard, not just the change.
- **Verify the exclusion/fix rather than assuming it.** Prove a suppression
  actually suppresses: plant the thing it should catch, run the tool, confirm,
  remove.
- **Per-app difference is allowed, but must be deliberate and named.** Apps
  legitimately diverge — a different UI kit, an authorization model that does not
  fit the shared one. If a repo should not get the learning, say so in the
  standard, and say why.
