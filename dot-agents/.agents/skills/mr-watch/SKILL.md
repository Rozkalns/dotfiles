---
name: mr-watch
description: "Spoken updates on GitLab merge requests and GitHub pull requests: approvals, ready to merge, merged (with the next MR in a hand-set merge order), failed pipelines, new comments, review requests and the user's own unsubmitted draft comments, said aloud with macOS `say` by a LaunchAgent. Use when the user types /mr-watch, asks to turn the MR watcher on or off, mute it ('quiet for an hour'), watch or stop watching an MR or PR, set a merge order or chain ('merge order: !7360 → !7327'), asks what's up with their MRs or what waits on them, or wants to change the voice."
---

# mr-watch

All work goes through one CLI. Run it and show its output. Don't edit the config or state files by hand.

```
mr-watch on | off            # start / stop the LaunchAgent (off survives reboot)
mr-watch quiet [60m|2h|off]  # mute on top of the speaking hours
mr-watch status              # poll now (~10 s), print and speak what's up
mr-watch list                # what is watched, from the last poll; instant, no speech
mr-watch list --json         # every entry as JSON, finished ones from the last 14 days too
mr-watch get <ref> [--fresh] # one MR's entry as JSON; --fresh polls an open MR first, now
mr-watch again               # say the last message again, with its time
mr-watch todo [--fresh]      # print and speak what waits on you; from the last poll, --fresh polls first
mr-watch add <ref>…          # watch an MR
mr-watch pick <ref> comment|approve|changes  # the submit option draft reminders name; also watches the MR
mr-watch remove <ref>…       # stop watching; also hides it from the API search
mr-watch chain <ref> <ref>…  # set a merge order; `chain clear [<ref>]` removes it
mr-watch voice [test]        # how to change the voice; `test` speaks a sample
mr-watch tick [--now]        # one poll (what launchd runs); --now skips the on/off and interval checks
```

The script is `scripts/mr-watch`, also on PATH as `mr-watch` through `~/.dotfiles/bin`.

## For tools

The state file (`~/.local/state/mr-watch/state.json`) is the single source for MR status. Don't state an MR's status from memory, and don't call `glab` or `gh` for it. Ask mr-watch instead:

- `mr-watch get <ref> --fresh` before you say anything about one MR. It prints the entry as JSON (`state`, `ready`, `approvers`, `pipeline`, `drafts`, `polled_at`, `last_poll` and more). `--fresh` polls an open MR first, however recent its entry, so run it again right after your own approval, reply, resolve or push. It says nothing aloud. An MR it doesn't know yet is added as an extra and fetched.
- `train` (GitLab) shows stacked MRs: `after` is the open MR whose branch this one targets, so that MR merges first; `before` lists the open MRs that target this one's branch. Read it before you approve, ask for "missing" work or review the diff: the work may sit in a sibling MR, and an MR stacked on another one is retargeted to master, approvals included, once that one merges. The "ready to merge" message names the MR to merge first. `null` means the lookup failed.
- `mr-watch list --json` for all of them.
- A merged or closed MR stays in the state for 14 days, with its final `state` and `finished_at` (epoch), so "is it merged?" has an answer. It is not polled again.

## References

- GitLab: `group/project!123`. GitHub: `owner/repo#123`.
- `!123` or `#123` takes the repo from the current directory's `origin`.
- A GitLab MR or GitHub PR URL also works.

When the user pastes a merge order (for example "Merge order: !7360 → !7327 → !7380. !7406 can merge on its own."), run `mr-watch chain` with the ordered refs only. An MR that "can merge on its own" doesn't go in the chain.

## What it watches by itself

Every forge in `forges` whose CLI (`glab`, `gh`) is logged in. The forges are detected when the config is first created. It watches:

- the user's own open, non-draft MRs;
- MRs where the user is a reviewer, and the extra MRs added by hand. A new push by the author is said ("Anna pushed to 7412 after your review."). CI commits marked `[ci skip]` or `ci.skip` don't count;
- open, non-draft MRs by the teammates in `watch.authors` (`{"gitlab": ["username", …], "github": [...]}`). Only the new MR is said ("Anna opened a new MR, 7412."), nothing after it. If the author adds the user as a reviewer, it becomes a normal review request. A newly added author's MRs that are already open are not announced;
- open GitLab MRs the user commented on in the last 14 days, so drafts left there get a reminder. Only the draft reminder is said for these (`commented_mrs`, on by default);
- extra MRs and chains added with the CLI.

A merged extra MR leaves the list. A chain leaves the list when all of its MRs are merged.

## Unsubmitted draft comments (GitLab)

Draft review comments stay invisible until the user submits the review. On every watched GitLab MR, mr-watch counts the user's own drafts and says, at most once per MR per poll:

- right away when the MR is approved, becomes ready to merge, or is merged or closed while drafts are pending ("8291 is merged. Your 2 draft comments there were never submitted.");
- otherwise on every poll, from the first one that sees them, until they are submitted or deleted ("Your draft comment on 8513 is not submitted yet. Pick Comment when you submit."). Drafts are meant to be submitted, not left to sit.

Draft reminders outside the speaking hours go only to the log. They are not saved for the "While you were away" summary: the first poll in speaking hours names the drafts that still wait, and the ones submitted in the meantime are not mentioned.

Every draft line ends with the submit option: the one set with `mr-watch pick <ref> comment|approve|changes`, or Comment when none was set. The poll clears the pick once the MR has no drafts left or is merged or closed. `/mr-threads` sets it after staging, from the review's recommendation.

An MR where the user has only drafts and no posted comment is not found: GitLab lists drafts one MR at a time. `/mr-threads` runs `mr-watch add` after it stages drafts to cover that. GitHub pending reviews are not counted.

## What waits on you

`mr-watch todo` lists, and says in one sentence, what waits on the user: review requests not yet approved or reviewed (with the author and how long they have waited), threads waiting on their reply, MRs with their unsubmitted drafts, and their own MRs that are ready to merge or have a failed pipeline. It reads the last poll, so it is instant; `--fresh` polls first. It does not replace the message `again` repeats.

A thread waits on the user when it is unresolved, a person other than the user spoke last, and it is on the user's MR or the user has a comment in it. "Fixed, thanks" counts too: the user still has to resolve it. Bot comments and resolved threads don't count. These threads are only listed in `todo`, with no spoken reminder. `mr-watch get` has them as `threads_waiting` (`note`, `who`, `at`, `text`). GitLab only: GitHub's resolved status needs a separate GraphQL query.

Review requests that still wait are said again at the times in `review_remind_at` (default `["09:00", "13:00"]`): "Still waiting on your review: 8551 from Kristians, 3 hours." A time missed while the Mac slept is said at the next poll; two times within an hour are said once. The wait is counted from the first poll that saw the request, so requests older than this feature start at that poll.

Settings the CLI doesn't change (`speak_hours`, `review_remind_at`, `interval_minutes`, `forges`, `own_open_mrs`, `review_requests`, `commented_mrs`, `authors`) live in `~/.config/mr-watch/config.json`. Edit them with `jq` when the user asks. They take effect on the next tick.

## Voice

`say` uses the macOS System voice, so there is no voice setting in mr-watch. When the user wants another voice, run `mr-watch voice` and show the steps: System Settings → Accessibility → Spoken Content → System voice.

## Raycast hotkeys

Three Raycast script commands live in `raycast/`: `mr-watch-again.sh` ("Repeat Last MR Update", `mr-watch again`), `mr-watch-now.sh` ("Check MRs Now", `mr-watch tick --now`: poll now and say what changed, or "Nothing new") and `mr-watch-todo.sh` ("MR To-do", `mr-watch todo`). Raycast keeps the folder, alias and hotkey in its own settings, not in the dotfiles, so set them up once on each Mac:

1. Raycast Settings → **Script Commands** → **+** next to **Script Folders**.
2. In the folder picker, press ⌘⇧G and paste `~/.dotfiles/dot-agents/.agents/skills/mr-watch/raycast` (`.dotfiles` is hidden).
3. They appear under **Script Commands**. If not, run **Reload Script Commands**.
4. On each row, set an **Alias** (`again`, `mrnow`, `todo`) and, if wanted, a **Hotkey**.

Root search matches the title and the alias, not the file name.

## Tests

`uv run --with pytest pytest tests` in this folder. They run the script against a fake `glab`, with their own config and state, and say nothing aloud.

## When something looks wrong

- Log: `~/.local/state/mr-watch/tick.log`.
- `launchctl print gui/$(id -u)/com.user.mr-watch` shows whether the agent is loaded.
- Nothing is said for an MR the first time it is seen. That is how it avoids replaying old events.
