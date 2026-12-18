"""Keep OpenShell's OCSF log for every desk sandbox, from the moment the sandbox exists.

OpenShell's gateway holds the last 2,000 log lines per sandbox. A twenty-file run launches a few
hundred processes, each logged twice, so by the time the agent replies the first denials can be
gone (run C3, 18 December: the denials for 02 and 05 rotated out before the block log read them).
This streams each sandbox's log (`openshell logs NAME --tail`) into
~/.openclaw/unburnt-blocklog/ocsf/NAME.log as it happens; blocklog.py reads those files.

Runs as the user service unburnt-ocsf-keeper (desk/setup/install.sh installs it). Prints nothing
secret: OCSF lines carry programs, addresses and reasons, no message content.
"""
from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path

DIR = Path.home() / ".openclaw" / "unburnt-blocklog" / "ocsf"


def sandboxes() -> set[str]:
    try:
        out = subprocess.run(["openshell", "sandbox", "list"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return {ln.split()[0] for ln in out.splitlines() if ln.split() and ln.split()[0].startswith("oc-")}


class Follower(threading.Thread):
    def __init__(self, name: str):
        super().__init__(daemon=True)
        self.name_ = name
        self.stop = threading.Event()
        self.proc: subprocess.Popen | None = None

    def run(self) -> None:
        out = DIR / f"{self.name_}.log"
        seen = set(out.read_text(encoding="utf-8", errors="replace").splitlines()) if out.exists() else set()
        while not self.stop.is_set():
            # -n 2000 first replays what the gateway still holds, then the stream continues live
            self.proc = subprocess.Popen(["openshell", "logs", self.name_, "--tail", "-n", "2000", "--source", "sandbox"],
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace")
            with out.open("a", encoding="utf-8") as f:
                # Each (re)attach starts a new segment. blocklog.py compares segments: if the replay
                # of a new one begins after the last line of the one before, lines were lost between.
                f.write(f"# attach {time.time():.3f}\n")
                f.flush()
                for ln in self.proc.stdout:
                    ln = ln.rstrip("\n")
                    if "[OCSF" in ln and ln not in seen:
                        seen.add(ln)
                        f.write(ln + "\n")
                        f.flush()
            self.proc.wait()
            self.stop.wait(3)

    def close(self) -> None:
        self.stop.set()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


def main() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    live: dict[str, Follower] = {}
    while True:
        now = sandboxes()
        for sb in now - live.keys():
            live[sb] = Follower(sb)
            live[sb].start()
            print(f"following {sb}", flush=True)
        for sb in [s for s in live if s not in now]:
            live.pop(sb).close()
            print(f"stopped {sb} (sandbox gone)", flush=True)
        time.sleep(2)


if __name__ == "__main__":
    main()
