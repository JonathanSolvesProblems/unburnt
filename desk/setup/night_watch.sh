#!/bin/bash
# Files that arrive while nobody is at the desk are checked by the time somebody is.
#
#   bash desk/setup/night_watch.sh          turn it on (safe to run again)
#   bash desk/setup/night_watch.sh off      turn it off
#
# An OpenClaw automation whose trigger is a small program on the host (desk/inbox_watch.py) that
# lists tips/inbox and prints one line when new files have stopped arriving. Each line starts one
# agent turn in its own session and its own sandbox, and the brief is posted in the tips channel.
# The model is not called while the inbox is quiet. Needs the chat connected (connect_chat.sh).
set -euo pipefail
REPO=$(cd "$(dirname "$0")/../.." && pwd)
export PATH="$HOME/.local/node/bin:$PATH"
NAME=unburnt-night-watch
old=$(openclaw automations list --json 2>/dev/null | python3 -c "
import json, sys
d = json.load(sys.stdin)
jobs = d if isinstance(d, list) else d.get('jobs') or d.get('automations') or []
print(' '.join(j['id'] for j in jobs if j.get('name') == '$NAME'))" || true)
for id in $old; do openclaw automations rm "$id" >/dev/null && echo "removed the earlier watch"; done
[ "${1:-on}" = off ] && exit 0

CHANNEL=$(python3 -c "import json, os; print(json.load(open(os.path.expanduser('~/unburnt-bin/mm.json')))['channel_id'])")
cp "$REPO/desk/inbox_watch.py" ~/unburnt-bin/
# What is in the inbox now has been seen: only what arrives from here on starts a run.
python3 ~/unburnt-bin/inbox_watch.py --mark-seen
openclaw automations add --name "$NAME" --agent desk --session isolated \
  --description "Checks new tip files as they arrive and posts the brief in the tips channel" \
  --stream-command "[\"python3\",\"$HOME/unburnt-bin/inbox_watch.py\"]" --stream-mode line \
  --message "New tip files have arrived and nobody is at the desk. Go through the files that have no report yet with the unburnt skill (unburnt scan tips/inbox --new --save tips/reports): a safe copy in tips/clean and a note in tips/notes for each. Then write the brief for whoever comes in first." \
  --timeout-seconds 1800 --announce --channel mattermost --to "channel:$CHANNEL" | tail -3
