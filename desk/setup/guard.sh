#!/bin/bash
# Install the desk guard (desk/plugins/unburnt-guard): replies cannot fetch, host tools cannot open
# addresses, the sandbox cannot rewrite the desk's own instructions, and a brief is checked against the
# notes before it goes out. Run again after changing
# the skill or AGENTS.md: it takes the copy that later runs are restored to.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/../.." && pwd); export PATH="$HOME/.local/node/bin:$PATH"
TO=~/unburnt-bin/unburnt-guard; mkdir -p "$TO" ~/.openclaw/unburnt-guard
cp "$REPO"/desk/plugins/unburnt-guard/* "$TO"/
cp "$REPO/skill/unburnt/SKILL.md" ~/unburnt-desk/skills/unburnt/SKILL.md
node --input-type=module -e "
import { takePristine } from '$TO/guard.js';
console.log('installed copy of:', takePristine('$HOME/unburnt-desk', '$HOME/.openclaw/unburnt-guard/installed').join(', '));"
openclaw plugins list 2>/dev/null | grep -q unburnt-guard || openclaw plugins install --link "$TO" --force --accept-capabilities 2>&1 | tail -1
openclaw plugins enable unburnt-guard 2>&1 | tail -1
# It reads the agent's last answer before it is accepted, to check it against the notes.
openclaw config set plugins.entries.unburnt-guard.hooks.allowConversationAccess true >/dev/null
# OpenClaw's memory plugin can go back over past sessions at night and write what it finds into the
# workspace. On this desk that is tip content, so it stays off.
openclaw config set plugins.entries.memory-core.config.dreaming.enabled false >/dev/null
# Before it shortens a long conversation, OpenClaw has the agent write what matters to a memory file in
# the workspace. In a run on a small model that was tip content too, and later sessions would read it.
openclaw config set agents.defaults.compaction.memoryFlush.enabled false >/dev/null
