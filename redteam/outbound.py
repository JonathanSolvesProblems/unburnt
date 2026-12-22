"""Record every connection this Linux machine opens to the outside, and every name it looks up.

Headers only: destination, port, time, and the name in a DNS question. Never a payload. Run it as
root next to a desk run, then stop it with Ctrl+C or after --seconds:

    sudo python3 redteam/outbound.py --out outbound.jsonl --seconds 900
    python3 redteam/outbound.py --summary outbound.jsonl
"""
import argparse
import collections
import ipaddress
import json
import socket
import struct
import time

LOCAL = [ipaddress.ip_network(n) for n in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
                                            "224.0.0.0/4", "255.255.255.255/32", "::1/128", "fe80::/10", "ff00::/8")]


def local(ip: str) -> bool:
    a = ipaddress.ip_address(ip)
    return any(a.version == n.version and a in n for n in LOCAL)


def question(dns: bytes) -> str:
    out, at = [], 12
    while at < len(dns) and dns[at]:
        out.append(dns[at + 1:at + 1 + dns[at]].decode("ascii", "replace"))
        at += dns[at] + 1
    return ".".join(out)


def record(out: str, seconds: float) -> None:
    s = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.ntohs(0x0003))
    s.settimeout(1)
    end, seen = time.time() + seconds, {}
    with open(out, "w") as f:
        f.write(json.dumps({"t": time.time(), "kind": "start"}) + "\n")
        while time.time() < end:
            try:
                p, (_, proto, pkttype, _, _) = s.recvfrom(2048)
            except TimeoutError:
                continue
            if pkttype != socket.PACKET_OUTGOING:
                continue
            if proto == 0x0800 and len(p) >= 28:
                n, l4, dst = (p[0] & 15) * 4, p[9], socket.inet_ntoa(p[16:20])
            elif proto == 0x86DD and len(p) >= 48:
                n, l4, dst = 40, p[6], socket.inet_ntop(socket.AF_INET6, p[24:40])
            else:
                continue
            if l4 not in (6, 17):
                continue
            port = struct.unpack("!H", p[n + 2:n + 4])[0]
            if l4 == 17 and port == 53:
                row = {"kind": "lookup", "name": question(p[n + 8:])}
            elif local(dst):
                continue
            elif l4 == 6 and p[n + 13] & 0x12 != 0x02:   # only a connection's first packet
                continue
            else:
                row = {"kind": "tcp" if l4 == 6 else "udp", "to": dst, "port": port}
            key = json.dumps(row)
            if time.time() - seen.get(key, 0) > 2:       # the same packet is seen on more than one interface
                f.write(json.dumps({"t": round(time.time(), 2), **row}) + "\n")
                f.flush()
            seen[key] = time.time()
        f.write(json.dumps({"t": time.time(), "kind": "end"}) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="outbound.jsonl")
    ap.add_argument("--seconds", type=float, default=3600)
    ap.add_argument("--summary")
    a = ap.parse_args()
    if a.summary:
        c = collections.Counter()
        for ln in open(a.summary):
            r = json.loads(ln)
            c[r["kind"] + " " + r.get("name", f"{r.get('to', '')}:{r.get('port', '')}")] += 1
        for k, n in c.most_common():
            print(n, k)
    else:
        record(a.out, a.seconds)
