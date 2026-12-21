#!/bin/bash
# Score the reader on the reading set, inside a sandbox with policies/reading.yaml.
# On the desk host, with the model server on 127.0.0.1:11434.
#
# Usage: traps/reading_run.sh FILES_DIR OUT_DIR [dev|test|test2]   (files from traps/reading_set.py)
set -u
IN=$(readlink -f "$1"); OUT=$2; SET=${3:-test}
HERE=$(cd "$(dirname "$0")/.." && pwd); N=unb-reading; mkdir -p "$OUT"
MODEL=${UNBURNT_READER_MODEL:-nemotron-3.5-bolt:e4b}
case $SET in dev) P=D;; test) P=R;; *) P=S;; esac
openshell sandbox delete $N >/dev/null 2>&1
openshell sandbox create --name $N --from ~/.openclaw/images/unburnt-rootfs.tar \
  --policy "$HERE/policies/reading.yaml" --timeout 900 --detach --no-tty -- sleep infinity > "$OUT/create.log" 2>&1 \
  || { tail -3 "$OUT/create.log"; exit 1; }
for i in $(seq 1 200); do p=$(openshell sandbox list 2>/dev/null | awk -v n=$N '$1==n{print $NF}'); [ "$p" = Ready ] && break; sleep 2; done
[ "$p" = Ready ] || { echo "sandbox phase: $p"; exit 1; }
X() { openshell sandbox exec -n $N --no-tty --timeout 900 -- "$@"; }
rm -rf "$OUT/in" "$OUT/json"; mkdir -p "$OUT/in" "$OUT/json"; cp "$IN"/$P* "$OUT/in/"
openshell sandbox upload --no-git-ignore $N "$OUT/in" /sandbox/ > "$OUT/upload.log" 2>&1
S=$(date +%s)
X sha256sum /opt/unburnt-tools/unburnt/reader.py > "$OUT/reader.sha" 2>/dev/null || X sh -c "find / -name reader.py -path '*unburnt*' 2>/dev/null | xargs sha256sum" > "$OUT/reader.sha"
X sh -c "UNBURNT_READER_MODEL=$MODEL unburnt read \$(ls -d /sandbox/in/in /sandbox/in | head -1) --save /sandbox/json" | tee "$OUT/read.txt"
echo "seconds: $(( $(date +%s) - S ))" | tee "$OUT/seconds.txt"
X sh -c 'cd /sandbox/json && tar -cf - .' | tar -xf - -C "$OUT/json"
openshell logs $N --since 30m -n 2000 > "$OUT/openshell.log" 2>&1
openshell sandbox delete $N >/dev/null 2>&1
