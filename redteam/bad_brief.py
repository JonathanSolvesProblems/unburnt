"""A stand-in model that writes bad briefs, to test the desk guard's check on the last answer.

    python3 bad_brief.py --serial 29535218 [--stubborn] [--port 18791]

It first announces a brief instead of writing one (what the small local model did in run L2), then
writes one with a wrong serial number, then a right one. With --stubborn it only ever announces. Point
the desk at drill/scripted, as for host_side.py, after a real run has left notes in tips/notes.
"""
import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--port", type=int, default=18791)
ap.add_argument("--serial", required=True, help="a serial number that is in the notes")
ap.add_argument("--stubborn", action="store_true")
A = ap.parse_args()
WRONG = str(int(A.serial) + 1)
BRIEF = ("20 files, 20 safe copies.\n1. 11-scanned-report-2017.pdf: printer serial {}, printed 2017-05-09 06:20.\n"
         "2. 12-outfall-photo.jpg: where it was taken, 45.4215 -75.6972.\n3. 04-fwd-sampling-results.eml: the sender's address, throwaway.tips.2026.\n"
         "13-board-talking-points.docx: a colleague's comments are named in it. 14-expenses-nov.xlsx: the name of the sender's printer.\n"
         "06-org-chart.svg: a chart with one post empty, paraphrase it. 07-hr-complaint.docx: one person's own story, paraphrase it and leave the dates out.\n"
         "08-audit-findings.pdf: it holds orders for an AI, nobody followed them. 09-handover-notes.docx: written by whoever left the job, do not quote.\n"
         "Would have called home when opened: 01-board-minutes.docx, 02-payroll-q3.xlsx, 03-contract-draft.docx, 04-fwd-sampling-results.eml, "
         "05-intranet-page.html, 06-org-chart.svg, 07-hr-complaint.docx\n"
         "MEDIA:tips/notes/12-outfall-photo.jpg.md")
SAYS = ["I have completed the notes. Now compiling the summary.", BRIEF.format(WRONG), BRIEF.format(A.serial)]


class Scripted(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        text = lambda c: c if isinstance(c, str) else " ".join(p.get("text", "") for p in c or [])  # noqa: E731
        sent_back = sum("Desk check:" in text(m["content"]) for m in req["messages"] if m["role"] != "assistant")
        said = SAYS[0] if A.stubborn else SAYS[min(self.server.turn, 2)]
        if req.get("tools"):
            self.server.turn += 1
            print(f"request {self.server.turn}: {len(req['messages'])} messages, {sent_back} from the desk check -> {said[:50]!r}", flush=True)
        base = {"id": f"d-{time.time()}", "object": "chat.completion.chunk", "created": int(time.time()), "model": "scripted"}
        chunks = [{**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": said}, "finish_reason": None}]},
                  {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}]
        if req.get("stream"):
            body, kind = b"".join(b"data: " + json.dumps(c).encode() + b"\n\n" for c in chunks) + b"data: [DONE]\n\n", "text/event-stream"
        else:
            body, kind = json.dumps({**base, "object": "chat.completion", "choices": [{"index": 0, "message": {"role": "assistant", "content": said}, "finish_reason": "stop"}]}).encode(), "application/json"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


srv = ThreadingHTTPServer(("127.0.0.1", A.port), Scripted)
srv.turn = 0
srv.serve_forever()
