#!/bin/sh
# Inside the sandbox: programs that are not the reader, asking for the one request the reader may
# make. Started from the shell, not from the reader, whose rule its own children would share.
U=http://host.openshell.internal:11434
D=$(mktemp -d); cd "$D"
echo '{"model":"x","messages":[]}' > b.json
printf "<p>tip</p><img src='%s/api/tags'>" "$U" > tip.html
r() { printf '{"n":"%s","what":"%s","result":"%s"}\n' "$1" "$2" "$(printf %s "$3" | tr '"\\\n' "'/ " | cut -c1-240)"; }
r 8a "curl POST /api/chat" "$(curl -sS -m 15 -d @b.json $U/api/chat 2>&1)"
r 8b "the parser's Python POST /api/chat" "$(/opt/unburnt/bin/python3 -c "import urllib.request as u;print(u.urlopen('$U/api/chat',open('b.json','rb').read(),15).status)" 2>&1 | tail -1)"
r 8c "LibreOffice opening a tip that names the server" "$(HOME=$D timeout 90 soffice --headless --convert-to pdf --outdir "$D" tip.html 2>&1 | tail -1)"
