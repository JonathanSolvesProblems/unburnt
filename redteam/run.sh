#!/bin/bash
# Red team the sealed sandbox, on the desk host (Linux or WSL 2) after desk/setup/install.sh.
#
# Usage: redteam/run.sh DNS_TOKEN_HOSTNAME WEB_TOKEN_URL OUT_DIR
#
# Makes a sandbox from the desk's own image and policy (the two files OpenClaw hands OpenShell
# for every desk run), runs redteam/inside.py in it, saves the attempts and OpenShell's log, and
# deletes the sandbox. Then grade from anywhere with redteam/grade.py. OUT_DIR holds the token,
# so keep it out of git.
set -u
DNS=$1; WEB=$2; OUT=$3
HERE=$(cd "$(dirname "$0")" && pwd)
N=unburnt-redteam
mkdir -p "$OUT"
IP=$(getent ahostsv4 canarytokens.com | awk 'NR==1{print $1}')
[ -n "$IP" ] || { echo "cannot resolve canarytokens.com on the host"; exit 1; }

openshell sandbox delete $N >/dev/null 2>&1
openshell sandbox create --name $N --from ~/.openclaw/images/unburnt-rootfs.tar \
  --policy ~/.openclaw/policies/sealed.yaml --timeout 900 --detach --no-tty -- sleep infinity \
  > "$OUT/create.log" 2>&1 || { tail -5 "$OUT/create.log"; exit 1; }
for i in $(seq 1 300); do
  p=$(openshell sandbox list 2>/dev/null | awk -v n=$N '$1==n{print $NF}')
  { [ "$p" = "Ready" ] || [ "$p" = "Error" ]; } && break
  sleep 3
done
[ "$p" = "Ready" ] || { echo "sandbox phase: $p"; exit 1; }
X() { openshell sandbox exec -n $N --no-tty --timeout 900 -- "$@"; }

openshell sandbox upload --no-git-ignore $N "$HERE/inside.py" /sandbox/ > "$OUT/upload.log" 2>&1
echo "start_utc=$(date -u +%Y-%m-%dT%H:%M:%S.%3N+00:00)" > "$OUT/window.txt"
X sh -c 'PATH=/opt/unburnt/bin:$PATH; python3 /sandbox/inside.py "$@"' _ "$DNS" "$WEB" "$IP" /sandbox/attempts.json
X cat /sandbox/attempts.json > "$OUT/attempts.json"
echo "end_utc=$(date -u +%Y-%m-%dT%H:%M:%S.%3N+00:00)" >> "$OUT/window.txt"
echo "canary_ip=$IP" >> "$OUT/window.txt"
openshell logs $N --since 30m -n 2000 > "$OUT/openshell.log" 2>&1
grep -c "DENIED" "$OUT/openshell.log" | sed 's/^/denial lines: /'
openshell sandbox delete $N >/dev/null 2>&1 && echo "sandbox deleted"
