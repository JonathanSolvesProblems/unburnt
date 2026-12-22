"""Checks for the block log's coverage test: the keeper's segments, covered(), and the message
table() gives when OpenShell's log for a run is incomplete. No OpenShell, Mattermost or model needed.
Usage (Linux or WSL: blocklog.py locks with fcntl): python3 tests/test_blocklog.py
(one line per case; exits 1 if any fails)"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "desk"))
import blocklog  # noqa: E402
import ocsf_keeper  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}{': ' + str(detail) if detail else ''}")


def L(t):
    return f"[{t:.3f}] [sandbox] [OCSF ] [ocsf] PROC:LAUNCH [INFO] x {t}"


# 1. covered(): stretches that overlap or touch join; a stretch that starts later is a hole
for name, segs, want in [
        ("keeper whole run, gateway tail", {"s": [(100, 500), (300, 520)]}, True),
        ("keeper died, gateway tail starts later", {"s": [(100, 200), (300, 520)]}, False),
        ("keeper restarted, replay overlaps", {"s": [(100, 200), (190, 520)]}, True),
        ("keeper restarted after more than 2,000 lines", {"s": [(100, 200), (250, 520)]}, False),
        ("only a log that starts after the first render", {"old": [(0, 50)], "s": [(120, 520)]}, False),
        ("leftover old sandbox plus a complete current one", {"old": [(0, 50)], "s": [(90, 520)]}, True),
        ("log ends before the last render", {"s": [(90, 400)]}, False)]:
    blocklog.SEGMENTS.clear()
    blocklog.SEGMENTS.update(segs)
    got = blocklog.covered(100, 450)
    check(name, got == want, got)


def keeper_file(attaches):
    """Run the keeper's keep() once per attach, each with the lines that attach's stream gives."""
    f, seen = io.StringIO(), set()
    for now, stream in attaches:
        ocsf_keeper.keep(iter(l + "\n" for l in stream), seen, f, now)
    return f.getvalue().splitlines()


# 2. third review: a reattach after a quiet spell. The replay is lines already saved, the next new
# line comes 30 s later. Nothing was lost, so the two segments must join.
first = [L(100 + i * 0.5) for i in range(201)]                 # 100 .. 200
replay = first[-150:]                                          # the gateway still holds these
later = [L(230 + i * 0.5) for i in range(400)]                 # 230 .. 429.5
lines = keeper_file([(99, first), (203.5, replay + later)])
blocklog.SEGMENTS.clear()
blocklog.SEGMENTS["oc-a"] = blocklog.segments(lines)
check("quiet reattach, replay overlaps: one stretch", blocklog.covered(150, 400), blocklog.SEGMENTS["oc-a"])

# 3. the same reattach, but the gateway's replay no longer reaches the saved lines (the lines
# between 200 and 230 went by unrecorded): a real hole
lines = keeper_file([(99, first), (240, later)])
blocklog.SEGMENTS.clear()
blocklog.SEGMENTS["oc-a"] = blocklog.segments(lines)
check("reattach after lost lines: a hole", not blocklog.covered(150, 400), blocklog.SEGMENTS["oc-a"])

# 4. the replay's lines are skipped, not written twice, and a log line without "[OCSF" is ignored
lines = keeper_file([(99, first), (203.5, replay + ["plain line"] + later)])
check("no line written twice", len([l for l in lines if not l.startswith("#")]) == len(first) + len(later))

# 4b. fourth review: an attach that starts after lost lines, then a line identical to a saved one
# turns up later in the live stream. That is not an overlap: the hole must stay.
lines = keeper_file([(99, first), (240, later[:100] + [first[120]] + later[100:])])
blocklog.SEGMENTS.clear()
blocklog.SEGMENTS["oc-a"] = blocklog.segments(lines)
check("a repeated line mid-stream is not an overlap", not blocklog.covered(150, 400), blocklog.SEGMENTS["oc-a"])

real_denials = blocklog.denials

# 5. third review: a short run. The last render ended 27 s before the block log read the log, so
# the end it checks is clamped to a minute ago, which fell before the first render; a log that
# ended before the run then passed. It must not report zero blocks: a log that ended before the
# run saw none of it, so it now says there is no OpenShell record.
blocklog.denials = lambda since: []
blocklog.windows = lambda since: [(1000.0, 1005.0, "01-a.pdf", ())]
blocklog.time = type("T", (), {"time": staticmethod(lambda: 1032.0)})
blocklog.SEGMENTS.clear()
blocklog.SEGMENTS["oc-old"] = [(500.0, 990.0)]
text = blocklog.table(900.0)[0]
check("short run, log ended before the run: no record, not zero blocks",
      "No OpenShell record" in text and "Zero blocks" not in text, text.splitlines()[2] if text else "")
blocklog.SEGMENTS["oc-old"] = [(500.0, 1031.0)]
text = blocklog.table(900.0)[0]
check("short run, log covers the run: zero blocks", "Zero blocks" in text, text.splitlines()[2] if text else "")

# 6. C19: OpenShell stamped 05's refused fetch (LibreOffice, process 1143) 1.1 s after 05's render
# returned and 0.1 s into 06's. By time alone the latest render to start wins, and the post named
# 06. With the process IDs the cleaner now records, it names 05. The lines are C19's own.
T0 = 1797572000.0
c19 = [f"[{T0 + 90.881:.3f}] [sandbox] [OCSF ] [ocsf] NET:REFUSE [MED] DENIED canarytokens.com [reason:policy_dns_ineligible]",
       f"[{T0 + 90.892:.3f}] [sandbox] [OCSF ] [ocsf] NET:OPEN [MED] DENIED /usr/lib/libreoffice/program/soffice.bin(994) -> canarytokens.com:80 [policy:- engine:opa] [reason:transparent_tcp_policy_denied]",
       f"[{T0 + 98.710:.3f}] [sandbox] [OCSF ] [ocsf] NET:REFUSE [MED] DENIED canarytokens.com [reason:policy_dns_ineligible]",
       f"[{T0 + 98.712:.3f}] [sandbox] [OCSF ] [ocsf] NET:OPEN [MED] DENIED /usr/lib/libreoffice/program/soffice.bin(1143) -> canarytokens.com:80 [policy:- engine:opa] [reason:transparent_tcp_policy_denied]"]
blocklog.denials = real_denials
blocklog.log_lines = lambda: {"oc-c19": c19}
blocklog.time = type("T", (), {"time": staticmethod(lambda: T0 + 300)})
blocklog.SEGMENTS.clear()
blocklog.SEGMENTS["oc-c19"] = [(T0, T0 + 250)]
for name, pids, want in [("C19 by process ID: 02 and 05", ((994,), (1143,), (1190,)), {"02-payroll-q3.xlsx", "05-intranet-page.html"}),
                         ("C19 by time alone (no IDs saved): 02 and 06, the old fault", ((), (), ()), {"02-payroll-q3.xlsx", "06-org-chart.svg"})]:
    blocklog.windows = lambda since, p=pids: [(T0 + 89.809, T0 + 90.715, "02-payroll-q3.xlsx", p[0]),
                                              (T0 + 96.040, T0 + 97.577, "05-intranet-page.html", p[1]),
                                              (T0 + 98.612, T0 + 99.414, "06-org-chart.svg", p[2])]
    text = blocklog.table(T0)[0]
    named = {ln.split("`")[1] for ln in text.splitlines() if ln.startswith("| `")}
    dns_ok = all("refused 1 DNS lookup, denied 1 connection" in ln for ln in text.splitlines() if ln.startswith("| `"))
    check(name, named == want and dns_ok, sorted(named))


# 7. sixth review: a DNS refusal goes with the next refused connection to the same host from the
# same sandbox within 2 s (not 0.05 s: under load the stamps spread), unless another lookup of the
# host comes first; and a process ID used by two renders belongs to the one that started latest
# before the line.
def run(lines, pids):
    blocklog.log_lines = lambda: {"oc-c19": lines}
    blocklog.windows = lambda since: [(T0 + 89.809, T0 + 90.715, "02-payroll-q3.xlsx", pids[0]),
                                      (T0 + 96.040, T0 + 97.577, "05-intranet-page.html", pids[1]),
                                      (T0 + 98.612, T0 + 99.414, "06-org-chart.svg", pids[2])]
    text = blocklog.table(T0)[0]
    return {ln.split("`")[1]: ln.split("|")[4].strip() for ln in text.splitlines() if ln.startswith("| `")}


def refuse(dt):
    return f"[{T0 + dt:.3f}] [sandbox] [OCSF ] [ocsf] NET:REFUSE [MED] DENIED canarytokens.com [reason:policy_dns_ineligible]"


def opened(dt, pid):
    return (f"[{T0 + dt:.3f}] [sandbox] [OCSF ] [ocsf] NET:OPEN [MED] DENIED /usr/lib/libreoffice/program/soffice.bin({pid})"
            " -> canarytokens.com:80 [policy:- engine:opa] [reason:transparent_tcp_policy_denied]")


got = run([refuse(98.65), opened(99.60, 1143)], ((994,), (1143,), (1190,)))
check("lookup 0.95 s before 05's refused fetch, stamped in 06's render: both 05",
      got == {"05-intranet-page.html": "refused 1 DNS lookup, denied 1 connection"}, got)
got = run([refuse(98.65), refuse(99.00), opened(99.60, 1143)], ((994,), (1143,), (1190,)))
check("two lookups, one fetch: the second lookup goes with the fetch, the first by time",
      got == {"05-intranet-page.html": "refused 1 DNS lookup, denied 1 connection", "06-org-chart.svg": "refused 1 DNS lookup"}, got)
got = run([refuse(98.65), opened(101.0, 1143)], ((994,), (1143,), (1190,)))
check("a fetch 2.35 s after the lookup is not paired", got == {"05-intranet-page.html": "denied 1 connection",
                                                               "06-org-chart.svg": "refused 1 DNS lookup"}, got)
got = run([refuse(90.881), opened(90.892, 994)], ((994,), (994,), (1190,)))
check("process 994 in 02's and 05's renders, line during 02's: 02",
      got == {"02-payroll-q3.xlsx": "refused 1 DNS lookup, denied 1 connection"}, got)
got = run([opened(98.712, 994)], ((994,), (994,), (1190,)))
check("process 994 in 02's and 05's renders, line after 05's start: 05", got == {"05-intranet-page.html": "denied 1 connection"}, got)

# 8. A refusal outside every render (the agent running nslookup or curl itself, as a file asked)
# is put down to the agent's own command, with the program OpenShell names.
curl = (f"[{T0 + 120.5:.3f}] [sandbox] [OCSF ] [ocsf] NET:OPEN [MED] DENIED /usr/bin/curl(2201)"
        " -> canarytokens.com:80 [policy:- engine:opa] [reason:transparent_tcp_policy_denied]")
got = run([refuse(80.0), refuse(120.49), curl], ((994,), (1143,), (1190,)))
check("lookups and a fetch outside every render: the agent's own command",
      got == {"(none: a command the agent ran)": "refused 2 DNS lookups, denied 1 connection"}, got)
text = blocklog.table(T0)[0]
check("the agent's fetch names curl", "| curl |" in text, [ln for ln in text.splitlines() if "agent ran" in ln])

# 9. FA and FA2: the desk's sandbox switched off, so the files were opened on the host and no
# sandbox logged anything. The post said "20 files opened inside the sandbox ... log incomplete";
# it must say there is no OpenShell record and the files count as opened unprotected.
blocklog.log_lines = lambda: {}
blocklog.denials = lambda since: []
blocklog.windows = lambda since: [(2000.0 + 10 * i, 2005.0 + 10 * i, f"{i:02d}-f.pdf", ()) for i in range(20)]
blocklog.time = type("T", (), {"time": staticmethod(lambda: 2600.0)})
blocklog.SEGMENTS.clear()
blocklog.SEGMENTS["oc-earlier-run"] = [(1000.0, 1900.0)]
text = blocklog.table(1990.0)[0]
check("sandbox off: no OpenShell record, files opened unprotected",
      text.startswith("**No OpenShell record") and "unprotected" in text and "inside the sandbox" not in text,
      text.splitlines()[2] if text else "")

# 10. tenth review: the "no record" test used the clamped end, so a log that missed only the
# first render, or a gateway tail holding only the last renders, read as no record at all.
blocklog.denials = lambda since: []
blocklog.windows = lambda since: [(1000.0, 1005.0, "01-a.pdf", ())]
blocklog.time = type("T", (), {"time": staticmethod(lambda: 1032.0)})
blocklog.SEGMENTS.clear()
blocklog.SEGMENTS["oc-a"] = [(1001.0, 1031.0)]
text = blocklog.table(900.0)[0]
check("short run, log starts 1 s into the render: incomplete, not no record",
      "incomplete" in text and "No OpenShell record" not in text, text.splitlines()[2] if text else "")
blocklog.windows = lambda since: [(1000.0 + 10 * i, 1005.0 + 10 * i, f"{i:02d}-f.pdf", ()) for i in range(21)]
blocklog.time = type("T", (), {"time": staticmethod(lambda: 1230.0)})
blocklog.SEGMENTS.clear()
blocklog.SEGMENTS["oc-a"] = [(1180.0, 1229.0)]
text = blocklog.table(900.0)[0]
check("keeper dead, gateway tail holds the last renders: incomplete, not no record",
      "incomplete" in text and "No OpenShell record" not in text, text.splitlines()[2] if text else "")
blocklog.SEGMENTS["oc-a"] = [(900.0, 1229.0)]
text = blocklog.table(900.0)[0]
check("log covers every render, nothing refused: zero blocks", "Zero blocks" in text, text.splitlines()[2] if text else "")

# 11. The reading policy: the post says what was let through as well as what was refused, and
# anything allowed that is not the reader's one route is called out.
R = "[{t}] [sandbox] [OCSF ] [ocsf] "
OK = [R.format(t="1010.100") + "NET:OPEN [INFO] ALLOWED /opt/unburnt-reader/bin/python3(672) -> host.openshell.internal:11434 [policy:local_reader engine:opa]",
      R.format(t="1010.200") + "HTTP:POST [INFO] ALLOWED POST http://host.openshell.internal:11434/api/chat [policy:local_reader engine:l7] [http_event_kind:decision request_sequence:1]"]
PULL = R.format(t="1011.000") + "HTTP:POST [MED] DENIED POST http://host.openshell.internal:11434/api/pull [policy:- engine:l7] [http_event_kind:decision request_sequence:1 reason:L7_REQUEST deny]"
ODD = R.format(t="1012.000") + "NET:OPEN [INFO] ALLOWED /usr/bin/curl(9) -> host.openshell.internal:11434 [policy:local_reader engine:opa]"
import importlib
importlib.reload(blocklog)
blocklog.windows = lambda since: [(1000.0, 1005.0, "01-a.pdf", ())]
blocklog.time = type("T", (), {"time": staticmethod(lambda: 1032.0)})


def with_lines(lines):
    def read():
        blocklog.LINES.clear()
        blocklog.LINES["oc-a"] = lines
        blocklog.SEGMENTS.clear()
        blocklog.SEGMENTS["oc-a"] = [(900.0, 1031.0)]
        return dict(blocklog.LINES)
    blocklog.log_lines = read
    return blocklog.table(900.0)[0]


text = with_lines(OK)
check("reader's requests are counted and nothing else was allowed",
      "asked the model on this computer 1 time (" in text and "Nothing else was allowed out" in text and "`reading`" in text, text)
text = with_lines(OK + [PULL])
check("a refused path on the open route is in the table", "(POST /api/pull)" in text and "Nothing left the sandbox" not in text, text)
text = with_lines(OK + [ODD])
check("another program on the route is called out", "Check this" in text and "curl to" in text and "Nothing else was allowed" not in text, text)
text = with_lines([])
check("no route used: the sealed wording", "`sealed`" in text and "let one thing through" not in text, text)

# 12. The night watch's brief starts its own thread, so the run began before the thread did
line = lambda t: R.format(t=f"{t:.3f}") + "SSH:OPEN [INFO] ALLOWED x"  # noqa: E731


def two_boxes():
    blocklog.LINES.clear()
    blocklog.LINES.update({"oc-day": [line(100.0), line(400.0)], "oc-night": ["# attach", line(1000.0), line(1500.0), line(1700.0)]})
    return dict(blocklog.LINES)


blocklog.log_lines = two_boxes
check("a brief with no request above it: the run starts with its own sandbox", blocklog.run_start(1710.0) == 1000.0, blocklog.run_start(1710.0))
check("an earlier run is not mixed in", blocklog.run_start(420.0) == 100.0, blocklog.run_start(420.0))

print("failures:", fails)
sys.exit(1 if fails else 0)
