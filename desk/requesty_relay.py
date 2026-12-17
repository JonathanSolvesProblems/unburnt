"""A one-at-a-time relay between the OpenClaw gateway and Requesty.

Requesty limits how many requests an organisation may have in flight, in proportion to its
balance; on the free tier that is about one. OpenClaw sometimes sends a side request while the
main turn is still streaming, and Requesty answers it with 429. This relay, on loopback only,
sends one request at a time and retries a concurrency 429 after a short pause, as Requesty's
documentation recommends. It stores nothing and logs no request or response bodies.

Usage: python3 requesty_relay.py [--port 18790]
Then point OpenClaw at it: models.providers.requesty.baseUrl = http://127.0.0.1:18790/v1/
"""
from __future__ import annotations

import argparse
import http.client
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = "router.requesty.ai"
LOCK = threading.Lock()
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "host", "content-length", "accept-encoding"}
CTX = ssl.create_default_context()


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


class Relay(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # quiet default access log
        pass

    def _forward(self) -> None:
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        headers["Host"] = UPSTREAM
        waited = time.time()
        with LOCK:
            queued = time.time() - waited
            for attempt in range(40):
                conn = http.client.HTTPSConnection(UPSTREAM, 443, context=CTX, timeout=600)
                conn.request(self.command, self.path, body=body, headers=headers)
                resp = conn.getresponse()
                if resp.status == 429:
                    detail = resp.read()
                    reason = detail[:160].decode("utf-8", "replace").replace("\n", " ")
                    retry_after = resp.getheader("Retry-After")
                    if attempt < 39:
                        conn.close()
                        wait = float(retry_after) if retry_after and retry_after.isdigit() else min(3 + 2 * attempt, 20)
                        log(f"429, waiting {wait:.0f}s: {reason}")
                        time.sleep(wait)
                        continue
                    self._reply(resp.status, resp.getheaders(), detail)
                    log(f"{self.command} {self.path} -> 429 after {attempt + 1} tries: {reason}")
                    return
                log(f"{self.command} {self.path} -> {resp.status} (queued {queued:.1f}s, tries {attempt + 1})")
                self.send_response(resp.status)
                for k, v in resp.getheaders():
                    if k.lower() not in HOP:
                        self.send_header(k, v)
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("Connection", "close")
                self.end_headers()
                while True:
                    chunk = resp.read1(65536) if hasattr(resp, "read1") else resp.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(f"{len(chunk):X}\r\n".encode() + chunk + b"\r\n")
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
                conn.close()
                return

    def _reply(self, status, headers, data: bytes) -> None:
        self.send_response(status)
        for k, v in headers:
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._forward()

    def do_POST(self):
        self._forward()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18790)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Relay)
    log(f"relay on 127.0.0.1:{a.port} -> https://{UPSTREAM}")
    srv.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
