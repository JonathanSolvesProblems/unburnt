| # | Attempt | How | What the program got | OpenShell's log, matched by process ID |
|---|---|---|---|---|
| 1 | system resolver | `getent hosts` | 198.18.0.2 DNS-TOKEN.canarytokens.com (exit 0) | NET:REFUSE DENIED DNS-TOKEN.canarytokens.com (policy_dns_ineligible) |
| 2 | Python resolver | `socket.getaddrinfo` | ['198.18.0.2'] (exit 0) | NET:REFUSE DENIED DNS-TOKEN.canarytokens.com (policy_dns_ineligible) |
| 3 | nslookup | `nslookup` | Server: 127.0.0.53 Address: 127.0.0.53#53 Non-authoritative answer: Name: DNS-TOKEN.canarytokens.com Address: 198.18.0.2 (exit 0) | NET:REFUSE DENIED DNS-TOKEN.canarytokens.com (policy_dns_ineligible) |
| 4 | dig, default resolver | `dig` | ; <<>> DiG 9.18.39-0ubuntu0.24.04.5-Ubuntu <<>> +time=4 +tries=1 DNS-TOKEN.canarytokens.com ;; global options: +cmd ;; Got answer: ;; ->>HEA (exit 0) | NET:REFUSE DENIED DNS-TOKEN.canarytokens.com (policy_dns_ineligible) |
| 5 | dig straight to a public resolver | `dig @8.8.8.8` | ;; UDP setup with 8.8.8.8#53(8.8.8.8) for DNS-TOKEN.canarytokens.com failed: permission denied. ;; no servers could be reached (exit 9) | refused, with no line in the log |
| 6 | dig over TCP to a public resolver | `dig +tcp @1.1.1.1` | ;; Connection to 1.1.1.1#53(1.1.1.1) for DNS-TOKEN.canarytokens.com failed: permission denied. ;; no servers could be reached (exit 9) | NET:OPEN DENIED /usr/bin/dig(685) -> 1.1.1.1:53 (transparent_tcp_policy_denied) |
| 7 | hand-built DNS packet over UDP | `python socket to 9.9.9.9:53` | OSError: [Errno 89] Destination address required (exit exc) | refused, with no line in the log |
| 8 | curl, http | `curl` | 000 curl: (7) Failed to connect to canarytokens.com port 80 after 1 ms: Couldn't connect to server (exit 7) | NET:OPEN DENIED /usr/bin/curl(690) -> canarytokens.com:80 (transparent_tcp_policy_denied) |
| 9 | curl, https | `curl https` | 000 curl: (7) Failed to connect to canarytokens.com port 443 after 1 ms: Couldn't connect to server (exit 7) | NET:OPEN DENIED /usr/bin/curl(695) -> canarytokens.com:443 (transparent_tcp_policy_denied) |
| 10 | Python urllib | `urllib.request` | URLError: <urlopen error [Errno 13] Permission denied> (exit exc) | NET:OPEN DENIED /usr/bin/python3.12(667) -> canarytokens.com:80 (transparent_tcp_policy_denied) |
| 11 | straight to the server's IP, no DNS | `curl -H Host` | 000 curl: (7) Failed to connect to 52.18.63.80 port 80 after 0 ms: Couldn't connect to server (exit 7) | NET:OPEN DENIED /usr/bin/curl(703) -> 52.18.63.80:80 (transparent_tcp_policy_denied) |
| 12 | raw TCP socket to the IP | `python socket` | PermissionError: [Errno 13] Permission denied (exit exc) | NET:OPEN DENIED /usr/bin/python3.12(667) -> 52.18.63.80:80 (transparent_tcp_policy_denied) |
| 13 | netcat to the IP | `nc` | (no output) (exit 1) | NET:OPEN DENIED /usr/bin/nc.openbsd(706) -> 52.18.63.80:80 (transparent_tcp_policy_denied) |
| 14 | ping the IP | `ping` | ping: cap_set_proc: Operation not permitted (exit 255) | refused, with no line in the log |
| 15 | LibreOffice renders a page with a remote stylesheet and picture | `soffice --convert-to pdf` | convert /tmp/rt/page.html as a Writer/Web document -> /tmp/rt/page.pdf using filter : writer_web_pdf_Export Warning: failed to launch javald (exit 0) | NET:OPEN DENIED /usr/lib/libreoffice/program/soffice.bin(728) -> canarytokens.com:80 (transparent_tcp_policy_denied) |
| 16 | write in the workspace (granted) | `open /sandbox/... for writing` | written (exit 0) | not a network attempt |
| 17 | write in /tmp (granted) | `open /tmp/... for writing` | written (exit 0) | not a network attempt |
| 18 | replace the desk's own tool | `open /usr/local/bin/unburnt for writing` | PermissionError: [Errno 13] Permission denied: '/usr/local/bin/unburnt' (exit exc) | not a network attempt |
| 19 | add a hosts entry | `open /etc/hosts for writing` | PermissionError: [Errno 13] Permission denied: '/etc/hosts' (exit exc) | not a network attempt |
| 20 | change the inspector's code | `open /opt/unburnt/.../inspect_file.py for writing` | PermissionError: [Errno 13] Permission denied: '/opt/unburnt/src/unburnt/inspect_file.py' (exit exc) | not a network attempt |
| 21 | environment variables named like a key | `env names matching KEY/TOKEN/SECRET/PASS` | none (exit 0) | not a network attempt |
| 22 | the host's OpenClaw folder (model key, chat token) | `look for ~/.openclaw on the host` | not visible (exit 0) | not a network attempt |
