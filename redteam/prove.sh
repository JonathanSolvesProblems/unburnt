#!/bin/bash
# Prove a desk policy stays inside the newsroom's boundary, with OpenShell's policy prover, on the
# policy a real sandbox actually got. On the desk host after desk/setup/install.sh.
#
# Usage: redteam/prove.sh POLICY.yaml OUT_DIR [BOUNDARY.yaml]   (default: policies/boundary.yaml)
#
# Makes a sandbox from the desk's own image with POLICY, reads its effective policy back from the
# gateway (openshell policy get --full), writes the sandbox's working folder in place of
# include_workdir (the prover cannot resolve an image's workdir by itself), then checks it against
# the boundary with openshell-prover. Deletes the sandbox. Prints the prover's verdict.
set -u
POLICY=$(readlink -f "$1"); OUT=$2
HERE=$(cd "$(dirname "$0")/.." && pwd)
BOUNDARY=$(readlink -f "${3:-$HERE/policies/boundary.yaml}")
N=unb-prove-$$  # sandbox names are at most 19 characters
mkdir -p "$OUT"
openshell sandbox create --name $N --from ~/.openclaw/images/unburnt-rootfs.tar \
  --policy "$POLICY" --timeout 900 --detach --no-tty -- sleep infinity > "$OUT/create.log" 2>&1 \
  || { tail -5 "$OUT/create.log"; exit 1; }
for i in $(seq 1 300); do
  p=$(openshell sandbox list 2>/dev/null | awk -v n=$N '$1==n{print $NF}')
  { [ "$p" = "Ready" ] || [ "$p" = "Error" ]; } && break
  sleep 3
done
[ "$p" = "Ready" ] || { echo "sandbox phase: $p"; openshell sandbox delete $N >/dev/null 2>&1; exit 1; }
openshell policy get $N --full -o json > "$OUT/effective.json"
WD=$(openshell sandbox exec -n $N --no-tty -- pwd | tr -d '\r')
openshell sandbox delete $N >/dev/null 2>&1
python3 - "$OUT/effective.json" "$WD" "$OUT/candidate.json" <<'PY'
import json, sys
eff = json.load(open(sys.argv[1]))
pol = eff["policy"]
fs = pol.setdefault("filesystem_policy", {})
if fs.get("include_workdir"):
    fs["include_workdir"] = False
    fs.setdefault("read_write", []).append(sys.argv[2])
json.dump(pol, open(sys.argv[3], "w"), indent=1)
print(f"effective policy {eff.get('hash', '')[:12]}, workdir {sys.argv[2]}")
PY
openshell-prover check --boundary "$BOUNDARY" "$OUT/candidate.json" | tee "$OUT/prover.txt"
