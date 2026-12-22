#!/bin/bash
# Run the desk's agent on a model on this computer, so no cloud model is used at all.
#
#   bash desk/setup/local_agent.sh        after local_reader.sh, which starts the model server
#   bash desk/setup/local_agent.sh off    back to the model it had before
#
# It also turns off two calls OpenClaw's gateway makes when it starts, before any message arrives: a
# look for models at api.anthropic.com and a look for a newer OpenClaw. And it turns off OpenShell's
# usage reports to NVIDIA. None of these carries a tip: redteam/outbound.py is how I found them, and I
# would rather have a desk that is silent than explain which calls are harmless. Two are left, and I
# found no setting for them: when OpenShell makes a sandbox it looks up its base image at nvcr.io, and
# after each start OpenClaw's gateway asks clawhub.ai whether its own plugins have an update.
set -euo pipefail
export PATH="$HOME/.local/node/bin:$PATH"
M=${UNBURNT_AGENT_MODEL:-nemotron-3.5-bolt:e4b}; CTX=40960; KEEP=~/.openclaw/unburnt-guard/cloud-model.json
DROP=~/.config/systemd/user/openclaw-gateway.service.d/unburnt-quiet.conf
SHELLENV=~/.config/openshell/gateway.env; mkdir -p "$(dirname "$SHELLENV")"; touch "$SHELLENV"
if [ "${1:-on}" = off ]; then
  [ -s "$KEEP" ] || { echo "no earlier model was saved in $KEEP"; exit 1; }
  openclaw config set agents.entries.desk.model "$(cat "$KEEP")" >/dev/null   # the quiet settings below stay
else
  curl -sf http://127.0.0.1:11434/api/version >/dev/null || { echo "no model server on 127.0.0.1:11434; run desk/setup/local_reader.sh first"; exit 1; }
  now=$(openclaw config get agents.entries.desk.model)
  case $now in *ollama/*) ;; *) mkdir -p "$(dirname "$KEEP")"; echo "$now" > "$KEEP";; esac
  openclaw config set models.providers.ollama "{\"baseUrl\":\"http://127.0.0.1:11434\",\"apiKey\":\"ollama-local\",\"api\":\"ollama\",\"timeoutSeconds\":900,\"models\":[{\"id\":\"$M\",\"name\":\"$M\",\"input\":[\"text\"],\"reasoning\":true,\"contextTokens\":$CTX,\"params\":{\"num_ctx\":$CTX,\"keep_alive\":\"60m\"}}]}" >/dev/null
  openclaw config set agents.entries.desk.model "{\"primary\":\"ollama/$M\",\"fallbacks\":[]}" >/dev/null
  # A little thinking before each answer: without it this model left files out of the brief, or named one and not
  # what was in it. It costs about 15 seconds an answer here. The reader stays without: it was measured that way.
  openclaw config set "agents.defaults.models[\"ollama/$M\"]" '{"params":{"thinking":"low"}}' >/dev/null
  openclaw config set update.checkOnStart false >/dev/null
  openclaw config set plugins.entries.anthropic.enabled false >/dev/null
  mkdir -p "$(dirname "$DROP")"
  printf '[Service]\nEnvironment=OPENCLAW_NO_AUTO_UPDATE=1\n' > "$DROP"
  systemctl --user daemon-reload
  grep -qs '^OPENSHELL_TELEMETRY_ENABLED=false' "$SHELLENV" || {
    echo OPENSHELL_TELEMETRY_ENABLED=false >> "$SHELLENV"; systemctl --user restart openshell-gateway; }
fi
systemctl --user restart openclaw-gateway
echo "the desk's model: $(openclaw config get agents.entries.desk.model | tr -d '\n ')"
