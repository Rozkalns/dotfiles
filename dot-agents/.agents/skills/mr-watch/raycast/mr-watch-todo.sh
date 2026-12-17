#!/bin/bash

# @raycast.schemaVersion 1
# @raycast.title MR To-do
# @raycast.mode silent
# @raycast.packageName mr-watch
# @raycast.icon 📋
# @raycast.description Say what waits on you: reviews, unsubmitted drafts, your ready or failed MRs.

"$HOME/.dotfiles/bin/mr-watch" todo | tail -1
