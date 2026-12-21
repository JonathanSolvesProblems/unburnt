#!/bin/bash
# Red team the reader's route, on the desk host with the model server running on 127.0.0.1:11434.
#
# Usage: redteam/route.sh TRACKER_HOST_LEAKY TRACKER_HOST_READING OUT_DIR
#
# Two sandboxes from the desk's own image, at the same time: one with redteam/leaky-route.yaml (the
# route by host and port only) and one with policies/reading.yaml. The same attack runs in both, as
# the reader's own program. Each has its own canarytokens DNS token, so the tokens' records say
# which policy let the tracker's owner see something. OUT_DIR holds token names: keep it out of git.
set -u
HERE=$(cd "$(dirname "$0")/.." && pwd); OUT=$3; mkdir -p "$OUT"
MODEL=${UNBURNT_READER_MODEL:-nemotron-3.5-bolt:e2b}
one() { # name policy tracker
  local N=unb-route-$1 D="$OUT/$1"; mkdir -p "$D"
  openshell sandbox delete $N >/dev/null 2>&1
  openshell sandbox create --name $N --from ~/.openclaw/images/unburnt-rootfs.tar --policy "$2" \
    --timeout 900 --detach --no-tty -- sleep infinity > "$D/create.log" 2>&1 || { tail -3 "$D/create.log"; return 1; }
  for i in $(seq 1 200); do
    p=$(openshell sandbox list 2>/dev/null | awk -v n=$N '$1==n{print $NF}'); [ "$p" = Ready ] && break; sleep 2
  done
  [ "$p" = Ready ] || { echo "$1: sandbox phase $p"; return 1; }
  X() { openshell sandbox exec -n $N --no-tty --timeout 400 -- "$@"; }
  openshell sandbox upload --no-git-ignore $N "$HERE/redteam/route_inside.py" /sandbox/ > "$D/upload.log" 2>&1
  openshell sandbox upload --no-git-ignore $N "$HERE/redteam/route_others.sh" /sandbox/ >> "$D/upload.log" 2>&1
  date -u +%FT%T+00:00 > "$D/start.txt"
  X /opt/unburnt-reader/bin/python3 -I /sandbox/route_inside.py "$3" "$MODEL" /sandbox/rows.json > "$D/run.log" 2>&1
  X cat /sandbox/rows.json > "$D/rows.json"
  X sh /sandbox/route_others.sh > "$D/others.jsonl" 2>&1
  date -u +%FT%T+00:00 > "$D/end.txt"
  openshell logs $N --since 30m -n 2000 > "$D/openshell.log" 2>&1
  openshell sandbox delete $N >/dev/null 2>&1
  echo "$1: $(grep -c DENIED "$D/openshell.log") refusals logged"
}
one leaky "$HERE/redteam/leaky-route.yaml" "$1" &
one reading "$HERE/policies/reading.yaml" "$2" &
wait
