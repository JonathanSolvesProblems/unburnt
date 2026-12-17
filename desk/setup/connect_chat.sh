#!/bin/bash
# Connect OpenClaw to the newsroom Mattermost made by newsroom.py and route #tips-desk to the
# desk agent. Replies go in a thread under the reporter's post; the block-log hook posts in the
# same thread. Reads the bot token from the newsroom file without printing it.
#
#   MM_URL_FROM_GATEWAY=http://<host>:8066 bash desk/setup/connect_chat.sh
#
# On WSL with Mattermost in Docker Desktop on Windows, MM_URL_FROM_GATEWAY is the Windows host's
# address as WSL sees it (ip route show default | awk '{print $3}') and Mattermost must listen there.
set -euo pipefail
export PATH="$HOME/.local/node/bin:$PATH"
C=${UNBURNT_NEWSROOM:-$HOME/.config/unburnt/newsroom.json}
URL=${MM_URL_FROM_GATEWAY:-http://127.0.0.1:8066}
[ -f "$C" ] || { echo "run desk/setup/newsroom.py first"; exit 1; }
TOKEN=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['bot_token'])" "$C")
REPORTER=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['reporter']['id'])" "$C")
CHANNEL=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['channel_id'])" "$C")
openclaw plugins list 2>/dev/null | grep -qi mattermost || openclaw plugins install @openclaw/mattermost | tail -1
oc() { openclaw config set "$@" >/dev/null; }
oc channels.mattermost.enabled true
oc channels.mattermost.botToken "$TOKEN"
oc channels.mattermost.baseUrl "$URL"
case "$URL" in http://127.*|http://localhost*) ;; *) oc channels.mattermost.network.dangerouslyAllowPrivateNetwork true ;; esac
oc channels.mattermost.dmPolicy allowlist
oc channels.mattermost.allowFrom "[\"$REPORTER\"]"
oc channels.mattermost.groupPolicy allowlist
oc channels.mattermost.groupAllowFrom "[\"$REPORTER\"]"
oc channels.mattermost.groups "{\"$CHANNEL\": {\"requireMention\": false}}"
oc channels.mattermost.chatmode onmessage
oc channels.mattermost.replyToMode first
oc channels.mattermost.mediaMaxMb 20
openclaw agents bind --agent desk --bind mattermost | tail -1
# The block-log script posts as the same bot.
mkdir -p ~/unburnt-bin
python3 - "$C" "$URL" <<'PY'
import json, os, sys
from pathlib import Path
c = json.load(open(sys.argv[1]))
p = Path.home() / "unburnt-bin" / "mm.json"
p.write_text(json.dumps({"base_url": sys.argv[2], "bot_token": c["bot_token"], "channel_id": c["channel_id"]}))
os.chmod(p, 0o600)
PY
openclaw config validate | tail -1
openclaw gateway restart | tail -1
sleep 8
openclaw channels status --probe 2>&1 | grep -i -A2 mattermost | head -4
