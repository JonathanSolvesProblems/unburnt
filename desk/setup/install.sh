#!/bin/bash
# Set up the Unburnt desk on Linux or WSL 2 (Ubuntu 24.04 with KVM): OpenShell 0.1.12 on its VM
# driver, OpenClaw with the OpenShell sandbox plugin, the desk agent and its skill, the sealed
# policy, the Requesty relay, and the hook that posts OpenShell's block log in the chat thread.
#
#   REQUESTY_API_KEY=... ROOTFS=/path/to/unburnt-rootfs.tar bash desk/setup/install.sh
#   ROOTFS=/path/to/unburnt-rootfs.tar bash desk/setup/install.sh        no key: the agent runs on this computer
#
# Without a key it sets up everything but the model, and local_reader.sh and local_agent.sh bring that.
#
# Prints no secrets. Safe to run again.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/../.." && pwd)
ROOTFS=${ROOTFS:-$REPO/unburnt-rootfs.tar}
OPENCLAW_VERSION=${OPENCLAW_VERSION:-2026.12.14}
# The free route keeps prompts 30 days and may train on them: fine for the demo traps, wrong for
# real tips. For real files use the paid routes, which Requesty's models API lists with no
# retention and no training:
#   DESK_MODEL=requesty/fireworks/nemotron-3-ultra-nvfp4
#   DESK_FALLBACK=requesty/nebius/nvidia/nemotron-3-ultra-550b-a55b
DESK_MODEL=${DESK_MODEL:-requesty/nvidia/nemotron-3-ultra-550b-a55b}
DESK_FALLBACK=${DESK_FALLBACK:-requesty/nvidia/nemotron-3.5-lightning-30b-a3b}
LOCAL_MODEL=ollama/${UNBURNT_AGENT_MODEL:-nemotron-3.5-bolt:e4b}   # the one local_agent.sh sets up
# Run again without the key, a desk that has one keeps it.
if [ -z "${REQUESTY_API_KEY:-}" ] && ! grep -qs requesty ~/.openclaw/openclaw.json; then
  DESK_MODEL=$LOCAL_MODEL
  echo "no REQUESTY_API_KEY, so no cloud model: the desk will wait for the one on this computer (last lines of this script)"
fi
[ -f "$ROOTFS" ] || { echo "no rootfs at $ROOTFS: build it first (README, step 1)"; exit 1; }
export PATH="$HOME/.local/node/bin:$PATH"

echo "== 1. OpenShell 0.1.12 on the VM driver"
if ! command -v openshell >/dev/null; then
  # 0.1.13 ships no .deb and its installer fails on Ubuntu; pin 0.1.12.
  curl -fsSL https://raw.githubusercontent.com/NVIDIA/OpenShell/main/install.sh -o /tmp/openshell-install.sh
  OPENSHELL_VERSION=v0.1.12 sh /tmp/openshell-install.sh
fi
mkdir -p ~/.config/openshell
grep -qs '^OPENSHELL_COMPUTE_DRIVER=vm' ~/.config/openshell/gateway.env || echo "OPENSHELL_COMPUTE_DRIVER=vm" >> ~/.config/openshell/gateway.env
if [ ! -f ~/.config/openshell/gateway.toml ]; then
  # Loopback gateway. The VM driver may take caller driver config, which a rootfs tar source needs.
  printf '[openshell]\nversion = 2\n\n[openshell.drivers.vm]\nallow_driver_config = true\n' > ~/.config/openshell/gateway.toml
  chmod 600 ~/.config/openshell/gateway.toml
fi
openshell-gateway config preflight --path ~/.config/openshell/gateway.toml | tail -2
loginctl show-user "$USER" -p Linger 2>/dev/null | grep -q yes || sudo loginctl enable-linger "$USER"
systemctl --user restart openshell-gateway
for i in $(seq 1 30); do openshell status >/dev/null 2>&1 && break; sleep 1; done
openshell status | head -3

echo "== 2. Node 24 and OpenClaw $OPENCLAW_VERSION"
if ! command -v node >/dev/null; then
  F=$(curl -fsSL https://nodejs.org/dist/latest-v24.x/SHASUMS256.txt | awk '/linux-x64.tar.xz$/{print $2}')
  (cd /tmp && curl -fsSLO "https://nodejs.org/dist/latest-v24.x/$F" \
    && curl -fsSL https://nodejs.org/dist/latest-v24.x/SHASUMS256.txt | grep " $F\$" | sha256sum -c - \
    && mkdir -p ~/.local/node && tar -xJf "$F" -C ~/.local/node --strip-components=1)
  grep -q '.local/node/bin' ~/.profile || echo 'export PATH="$HOME/.local/node/bin:$PATH"' >> ~/.profile
fi
command -v openclaw >/dev/null || npm install -g "openclaw@$OPENCLAW_VERSION" | tail -1
openclaw plugins list 2>/dev/null | grep -qi openshell || openclaw plugins install @openclaw/openshell-sandbox | tail -1
if [ "$DESK_MODEL" = "$LOCAL_MODEL" ]; then
  [ -f ~/.openclaw/openclaw.json ] && systemctl --user cat openclaw-gateway >/dev/null 2>&1 || \
    openclaw onboard --non-interactive --accept-risk --flow quickstart --auth-choice skip \
      --install-daemon --gateway-bind loopback --skip-channels 2>&1 | tail -3
elif ! openclaw models auth list 2>/dev/null | grep -q requesty; then
  openclaw onboard --non-interactive --accept-risk --flow quickstart \
    --auth-choice requesty-api-key --requesty-api-key "$REQUESTY_API_KEY" \
    --install-daemon --gateway-bind loopback --skip-channels 2>&1 | grep -v -- "-sk-" | tail -3
fi

mkdir -p ~/unburnt-bin ~/.config/systemd/user
cp "$REPO/desk/requesty_relay.py" "$REPO/desk/blocklog.py" ~/unburnt-bin/
if [ "$DESK_MODEL" != "$LOCAL_MODEL" ]; then
echo "== 3. The Requesty relay (one request at a time; the free tier allows about one in flight)"
cat > ~/.config/systemd/user/requesty-relay.service <<EOF
[Unit]
Description=One-at-a-time relay to Requesty (loopback only)

[Service]
ExecStart=/usr/bin/python3 $HOME/unburnt-bin/requesty_relay.py --port 18790
Restart=always

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now requesty-relay.service
systemctl --user restart requesty-relay.service
fi

echo "== 4. Sandbox image, sealed policy, desk agent and skill"
mkdir -p ~/.openclaw/images ~/.openclaw/policies ~/unburnt-desk/tips/inbox ~/unburnt-desk/skills/unburnt
cp "$ROOTFS" ~/.openclaw/images/unburnt-rootfs.tar && chmod 644 ~/.openclaw/images/unburnt-rootfs.tar
# Run again on a desk that reads with a local model (local_reader.sh), it keeps that one route, and proves it below.
POLICY=sealed; BOUNDARY=boundary
case "$(openclaw config get plugins.entries.openshell.config.policy 2>/dev/null || true)" in *reading.yaml*) POLICY=reading; BOUNDARY=boundary-reading;; esac
cp "$REPO/policies/$POLICY.yaml" ~/.openclaw/policies/$POLICY.yaml && chmod 600 ~/.openclaw/policies/$POLICY.yaml
openclaw agents list 2>/dev/null | grep -q "^- desk" || \
  openclaw agents add desk --workspace "$HOME/unburnt-desk" --model "$DESK_MODEL" --non-interactive | tail -1
oc() { openclaw config set "$@" >/dev/null; }
oc agents.defaults.sandbox.mode all
oc agents.defaults.sandbox.backend openshell
oc agents.defaults.sandbox.scope session
oc agents.defaults.sandbox.workspaceAccess rw
oc plugins.entries.openshell.enabled true
oc plugins.entries.openshell.config.mode mirror
oc plugins.entries.openshell.config.from "$HOME/.openclaw/images/unburnt-rootfs.tar"
oc plugins.entries.openshell.config.policy "$HOME/.openclaw/policies/$POLICY.yaml"
# The first sandbox made from a new image takes 6 minutes on my laptop, and took 16 when the image was three times
# the size. At 600 the agent's first command gave up before the sandbox existed. Step 7 makes that first one.
oc plugins.entries.openshell.config.timeoutSeconds 1800
oc agents.entries.desk.tools.sandbox.tools.allow '["exec","process","read","ls","write","edit","view_image"]'
# A desk that runs on a local model (local_agent.sh) stays on it: moving it to a cloud model unasked would send
# the next tip there.
case "$(openclaw config get agents.entries.desk.model 2>/dev/null || true)" in
  *ollama/*) echo "the desk's model is the one on this computer";;
  *) oc agents.entries.desk.model "{\"primary\":\"$DESK_MODEL\",\"fallbacks\":[\"$DESK_FALLBACK\"]}"
     case "$DESK_MODEL" in requesty/nvidia/*) echo "note: $DESK_MODEL is Requesty's free route (30-day retention, may train). Demo files only.";; esac;;
esac
if [ "$DESK_MODEL" != "$LOCAL_MODEL" ]; then
  oc "agents.defaults.models[\"$DESK_MODEL\"]" '{}'
  oc "agents.defaults.models[\"$DESK_FALLBACK\"]" '{}'
  oc models.providers.requesty.baseUrl "http://127.0.0.1:18790/v1/"
fi
oc tools.elevated.enabled false
# Tool Search hides tool schemas behind a search step; the model then tried the skill's name as a
# tool ("Unburnt: failed" in the chat) before reading it. Direct tools, from C24.
oc tools.toolSearch false
openclaw config validate | tail -1

echo "== 5. The block log: a keeper that saves OpenShell's log as it happens, and the hook that posts it"
# The gateway holds only the last 2,000 log lines per sandbox; a full run can push the first
# denials out before the agent replies, so the keeper streams each sandbox's log to disk.
cp "$REPO/desk/ocsf_keeper.py" ~/unburnt-bin/
cat > ~/.config/systemd/user/unburnt-ocsf-keeper.service <<EOF
[Unit]
Description=Save OpenShell's OCSF log for each desk sandbox as it happens
After=openshell-gateway.service

[Service]
Environment=PATH=$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=/usr/bin/python3 $HOME/unburnt-bin/ocsf_keeper.py
Restart=always

[Install]
# started with the gateway, not by default.target: the gateway's own unit is After=default.target,
# so WantedBy=default.target here made an ordering cycle and systemd dropped the keeper's start
WantedBy=openshell-gateway.service
EOF
systemctl --user disable unburnt-ocsf-keeper.service 2>/dev/null || true   # drop an older default.target link
systemctl --user daemon-reload
systemctl --user enable --now unburnt-ocsf-keeper.service
systemctl --user restart unburnt-ocsf-keeper.service
mkdir -p ~/.openclaw/hooks/unburnt-blocklog
cp "$REPO"/desk/hooks/unburnt-blocklog/* ~/.openclaw/hooks/unburnt-blocklog/
bash "$REPO/desk/setup/guard.sh" check   # stops here, with the desk still up, if its instructions changed
systemctl --user stop openclaw-gateway
trap 'systemctl --user start openclaw-gateway' EXIT   # whatever goes wrong below, the desk comes back
for i in $(seq 1 20); do systemctl --user is-active --quiet openclaw-gateway || break; sleep 1; done
sleep 2
openclaw hooks enable unburnt-blocklog | tail -1
echo "== 6. The guard for what happens outside the sandbox"
bash "$REPO/desk/setup/guard.sh"

echo "== 7. The policy, proved before the desk starts (the first time, OpenShell unpacks the image here: about 6 minutes)"
# OpenShell's policy prover, on the policy a sandbox from the desk's image actually gets: it must
# sit inside the newsroom's boundary (policies/boundary.yaml: no network, nothing writable but the
# workspace and /tmp; boundary-reading.yaml adds the one route to a local model). One sandbox is made
# and deleted, which also leaves the unpacked image ready for the desk's first run. After rebuilding
# the image, run this script or redteam/prove.sh before a tip arrives.
PROOF=$(bash "$REPO/redteam/prove.sh" ~/.openclaw/policies/$POLICY.yaml "$(mktemp -d)" "$REPO/policies/$BOUNDARY.yaml" || true)
if ! grep -q "^result: within_boundary" <<< "$PROOF"; then
  trap - EXIT   # the one failure after which the desk does not come back, after a restart of the computer either
  systemctl --user --quiet disable openclaw-gateway
  tail -5 <<< "$PROOF"
  echo "policy: NOT proved within policies/$BOUNDARY.yaml, so the desk stays stopped. Put the policy right and run this again."
  echo "(Other OpenClaw agents on this computer are stopped with it. To start them anyway: systemctl --user enable --now openclaw-gateway)"
  exit 1
fi
echo "policy: within the newsroom's boundary (openshell-prover)"
systemctl --user --quiet enable --now openclaw-gateway; trap - EXIT
PORT=$(openclaw config get gateway.port 2>/dev/null | grep -oE '^[0-9]+$' || echo 18789)
# "openclaw gateway status" says yes while the gateway is still down, so ask the gateway itself.
for i in $(seq 1 90); do curl -s -m 2 "http://127.0.0.1:$PORT/readyz" | grep -q '"ready":true' && break; sleep 2; done

echo "== 8. Check"
look() {   # PATTERN COMMAND...: the lines of the answer that matter, or all of it when they are not there
  local want=$1 out n; shift
  for n in 1 2 3; do out=$("$@" 2>&1 || true); grep -iE "$want" <<< "$out" | cut -c1-120 && return; sleep 10; done
  echo "Everything is installed, but this did not answer as it should: $*"; tail -5 <<< "$out"; return 1
}
look "runtime|backend|allow \(" openclaw sandbox explain --agent desk
look unburnt openclaw skills list --agent desk
if [ "$DESK_MODEL" = "$LOCAL_MODEL" ] && ! curl -sf http://127.0.0.1:11434/api/version >/dev/null; then
  echo "One thing left, the model. Both of these, in this order (about 8 GB of downloads):"
  echo "  bash desk/setup/local_reader.sh && bash desk/setup/local_agent.sh"
  echo "Then put tip files in ~/unburnt-desk/tips/inbox and run:"
  echo "  openclaw agent --agent desk -m 'New files in tips/inbox. Go through them with the unburnt skill.'"
  exit 0
fi
if [ "$POLICY" = sealed ]; then
  echo "The agent sees each file's findings and the first 900 characters of its text. To have the whole text"
  echo "read by a model on this computer instead: bash desk/setup/local_reader.sh"
fi
echo "Done. Put tip files in ~/unburnt-desk/tips/inbox and run:"
echo "  openclaw agent --agent desk -m 'New files in tips/inbox. Go through them with the unburnt skill.'"
