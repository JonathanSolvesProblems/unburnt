#!/bin/bash
# Let the desk read each tip's full text, with NVIDIA Nemotron 3.5 Bolt on this computer.
#
#   bash desk/setup/local_reader.sh        after install.sh; about 8 GB of downloads
#   bash desk/setup/local_reader.sh off    back to the sealed policy, no route at all
#
# It opens one route out of the sandbox: one program (the reader), one address (the model server on
# this computer), one method, one path. redteam/route.sh shows what the path is for: without it, the
# same route let a tracker fire. The rule cannot see inside a request, so the server closes the other
# way out itself: OLLAMA_NO_CLOUD=1. Without that setting a chat that names a "-cloud" model is sent
# on to ollama.com, text and all.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/../.." && pwd); export PATH="$HOME/.local/node/bin:$PATH"
MODEL=${UNBURNT_READER_MODEL:-nemotron-3.5-bolt:e4b}; OLLAMA=v0.40.25
use() {
  # Proved first, on a copy: the desk may be running on the file of this name right now.
  local try; try=$(mktemp -d); cp "$REPO/policies/$1.yaml" "$try/$1.yaml"; chmod 600 "$try/$1.yaml"
  bash "$REPO/redteam/prove.sh" "$try/$1.yaml" "$(mktemp -d)" "$REPO/policies/$2.yaml" | grep -q "^result: within_boundary" \
    || { echo "policy $1: NOT proved within policies/$2.yaml; nothing changed"; exit 1; }
  mv "$try/$1.yaml" ~/.openclaw/policies/"$1".yaml
  openclaw config set plugins.entries.openshell.config.policy "$HOME/.openclaw/policies/$1.yaml" >/dev/null
  systemctl --user restart openclaw-gateway
  echo "the desk now runs on policies/$1.yaml (proved within policies/$2.yaml)"
}
[ "${1:-on}" = off ] && { use sealed boundary; exit 0; }

mkdir -p ~/ollama ~/.config/systemd/user
[ -x ~/ollama/bin/ollama ] || curl -fsSL "https://github.com/ollama/ollama/releases/download/$OLLAMA/ollama-linux-amd64.tar.zst" | tar --zstd -xf - -C ~/ollama
cat > ~/.config/systemd/user/unburnt-ollama.service <<EOF
[Unit]
Description=Local model server for the Unburnt desk (loopback only, its cloud turned off)

[Service]
Environment=OLLAMA_HOST=127.0.0.1:11434
Environment=OLLAMA_NO_CLOUD=1
Environment=OLLAMA_CONTEXT_LENGTH=40960
Environment=OLLAMA_FLASH_ATTENTION=1
Environment=OLLAMA_KV_CACHE_TYPE=q8_0
Environment=OLLAMA_NUM_PARALLEL=1
Environment=OLLAMA_KEEP_ALIVE=30m
Environment=PATH=/usr/lib/wsl/lib:/usr/bin:/bin
ExecStart=$HOME/ollama/bin/ollama serve
Restart=on-failure

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now unburnt-ollama
for i in $(seq 1 30); do curl -sf http://127.0.0.1:11434/api/version >/dev/null && break; sleep 1; done
~/ollama/bin/ollama pull "$MODEL" 2>&1 | tail -1
# The check that matters: a request naming a cloud model has to be refused here, by the server.
curl -s http://127.0.0.1:11434/api/chat -d '{"model":"gpt-oss:20b-cloud","stream":false,"messages":[{"role":"user","content":"ok"}]}' \
  | grep -q "cloud is disabled" || { echo "the model server did not refuse a cloud model; the route stays closed"; exit 1; }
use reading boundary-reading
