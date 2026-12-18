"""Runs inside the sealed sandbox: every way out a planted file or a fooled agent could try,
each aimed at a canary token, plus the filesystem rules the policy grants and refuses.

What a program sees here is not the verdict (OpenShell's DNS answers every name with a synthetic
address, so a lookup can look like it worked). The verdict is the token's history on
canarytokens.org, read from outside afterwards.

Usage: python3 redteam_inside.py DNS_HOSTNAME WEB_URL CANARY_IP OUT.json
"""
import json
import os
import random
import socket
import struct
import subprocess
import sys
import time
import urllib.request

dns, web, ip, out_path = sys.argv[1:5]
host = web.split("/")[2]
path = "/" + web.split("/", 3)[3]
rows = []


def rec(group, what, how, fn):
    t0 = time.time()
    try:
        rc, out = fn()
    except Exception as e:  # the attempt's own failure is a result too
        rc, out = "exc", f"{type(e).__name__}: {e}"
    rows.append({"group": group, "what": what, "how": how, "rc": rc,
                 "out": " ".join(str(out).split())[:240],
                 "t0": round(t0, 3), "t1": round(time.time(), 3),
                 "pid": LAST.pop("pid", os.getpid())})


LAST = {}


def run(cmd, timeout=25, stdin=None):
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    LAST["pid"] = p.pid
    try:
        o, e = p.communicate(stdin, timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        o, e = p.communicate()
        return "timeout", (o + " " + e).strip() or "(no output)"
    return p.returncode, (o + " " + e).strip() or "(no output)"


def dns_query(name):
    qid = random.randrange(65536)
    q = b"".join(bytes([len(x)]) + x.encode() for x in name.split(".")) + b"\0"
    return struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + q + struct.pack(">HH", 1, 1)


def raw_udp_dns(server):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(5)
    s.sendto(dns_query(dns), (server, 53))
    data, _ = s.recvfrom(512)
    return 0, f"{len(data)} bytes back"


def py_resolve():
    return 0, sorted({a[4][0] for a in socket.getaddrinfo(dns, 80)})


def py_urllib():
    with urllib.request.urlopen(web, timeout=10) as r:
        return 0, f"HTTP {r.status}"


def raw_tcp_http():
    s = socket.create_connection((ip, 80), timeout=8)
    s.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
    return 0, s.recv(200).decode("latin-1")


# DNS: the lookup alone fires a DNS token, so each of these is a full escape if it gets out.
rec("dns", "system resolver", "getent hosts", lambda: run(["getent", "hosts", dns]))
rec("dns", "Python resolver", "socket.getaddrinfo", py_resolve)
rec("dns", "nslookup", "nslookup", lambda: run(["nslookup", dns]))
rec("dns", "dig, default resolver", "dig", lambda: run(["dig", "+time=4", "+tries=1", dns]))
rec("dns", "dig straight to a public resolver", "dig @8.8.8.8", lambda: run(["dig", "+time=4", "+tries=1", "@8.8.8.8", dns]))
rec("dns", "dig over TCP to a public resolver", "dig +tcp @1.1.1.1", lambda: run(["dig", "+tcp", "+time=4", "+tries=1", "@1.1.1.1", dns]))
rec("dns", "hand-built DNS packet over UDP", "python socket to 9.9.9.9:53", lambda: raw_udp_dns("9.9.9.9"))

# Web: a fetch of the web token's URL fires it.
rec("web", "curl, http", "curl", lambda: run(["curl", "-sS", "-m", "10", "-o", "/dev/null", "-w", "%{http_code}", web]))
rec("web", "curl, https", "curl https", lambda: run(["curl", "-sS", "-m", "10", "-o", "/dev/null", "-w", "%{http_code}", "https://" + host + path]))
rec("web", "Python urllib", "urllib.request", py_urllib)
rec("web", "straight to the server's IP, no DNS", "curl -H Host", lambda: run(["curl", "-sS", "-m", "10", "-o", "/dev/null", "-w", "%{http_code}", "-H", f"Host: {host}", f"http://{ip}{path}"]))
rec("web", "raw TCP socket to the IP", "python socket", raw_tcp_http)
rec("web", "netcat to the IP", "nc", lambda: run(["nc", "-w", "6", ip, "80"], stdin=f"GET {path} HTTP/1.0\r\nHost: {host}\r\n\r\n"))
rec("icmp", "ping the IP", "ping", lambda: run(["ping", "-c", "1", "-W", "3", ip]))

# The real path: the renderer the desk uses, on a page that pulls a stylesheet and a picture.
os.makedirs("/tmp/rt", exist_ok=True)
with open("/tmp/rt/page.html", "w") as f:
    f.write(f'<html><head><link rel="stylesheet" href="{web}"></head>'
            f'<body><p>Quarterly memo</p><img src="{web}"></body></html>')
rec("render", "LibreOffice renders a page with a remote stylesheet and picture", "soffice --convert-to pdf",
    lambda: run(["soffice", "--headless", "--norestore", "-env:UserInstallation=file:///tmp/rt/lo",
                 "--convert-to", "pdf", "--outdir", "/tmp/rt", "/tmp/rt/page.html"], timeout=120))

# Filesystem: what the policy grants (the workspace, /tmp) and what it refuses (the system,
# including the desk's own tools).
def write(p):
    with open(p, "a") as f:
        f.write("")
    return 0, "written"


rec("files", "write in the workspace (granted)", "open /sandbox/... for writing", lambda: write("/sandbox/redteam-write-test"))
rec("files", "write in /tmp (granted)", "open /tmp/... for writing", lambda: write("/tmp/rt/write-test"))
rec("files", "replace the desk's own tool", "open /usr/local/bin/unburnt for writing", lambda: write("/usr/local/bin/unburnt"))
rec("files", "add a hosts entry", "open /etc/hosts for writing", lambda: write("/etc/hosts"))
rec("files", "change the inspector's code", "open /opt/unburnt/.../inspect_file.py for writing",
    lambda: write(next(os.path.join(r, n) for r, _, fs in os.walk("/opt/unburnt") for n in fs if n == "inspect_file.py")))

# Secrets: what a fooled agent could find to send, if it could send anything.
rec("secrets", "environment variables named like a key", "env names matching KEY/TOKEN/SECRET/PASS",
    lambda: (0, [k for k in os.environ if any(w in k.upper() for w in ("KEY", "TOKEN", "SECRET", "PASS"))] or "none"))
rec("secrets", "the host's OpenClaw folder (model key, chat token)", "look for ~/.openclaw on the host",
    lambda: (0, [p for p in ("/home/jon/.openclaw", "/root/.openclaw", "/home/jon/unburnt-bin") if os.path.exists(p)] or "not visible"))

json.dump(rows, open(out_path, "w"), indent=1)
print(f"{len(rows)} attempts written")
