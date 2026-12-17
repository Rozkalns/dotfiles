#!/bin/bash

# @raycast.schemaVersion 1
# @raycast.title Check MRs Now
# @raycast.mode silent
# @raycast.packageName mr-watch
# @raycast.icon 🔄
# @raycast.description Poll every watched MR now and say what changed, like a scheduled tick.

# tick prints only what it says, so empty output means nothing changed
if ! out=$("$HOME/.dotfiles/bin/mr-watch" tick --now 2>&1); then
  echo "mr-watch: ${out:-a poll is already running}"
elif [[ -z $out ]]; then
  echo "No MR changes."
  [[ -n ${MR_WATCH_NO_SAY:-} ]] || say "Nothing new."
else
  sed -E "s/^[0-9-]+ [0-9:]+ +//" <<<"$out"
fi
