"""Tell OpenClaw when new tip files are waiting, without opening one.

OpenClaw runs this as the stream source of the desk's automation (desk/setup/night_watch.sh). It
lists tips/inbox every few seconds and, once new files have stopped arriving, prints one line. That
line starts the desk agent, so the watch costs no model calls while the inbox is quiet.

It runs on the host, so it reads directory entries only (name, size, time) and never a file's
content. The line it prints holds counts and nothing else: a sender chooses a file's name, and
whatever is printed here ends up in the agent's instructions.

  python3 inbox_watch.py [--desk ~/unburnt-desk] [--every 5] [--settle 30]
  python3 inbox_watch.py --mark-seen      take what is there now as seen, and stop
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path


def listing(inbox: Path) -> dict[str, str]:
    """A digest per file: a file that is still growing, or is replaced under its old name, gets a
    new one. Links are not followed. A folder counts too: the desk does not open what is in it, and says so."""
    out = {}
    try:
        with os.scandir(inbox) as it:
            for e in it:
                folder = e.is_dir(follow_symlinks=False)
                if e.name.startswith(".") or not (folder or e.is_file(follow_symlinks=False)):
                    continue
                s = e.stat(follow_symlinks=False)
                key = hashlib.sha256(os.fsencode(e.name)).hexdigest()
                out[key] = f"{'folder' if folder else s.st_size}:{s.st_mtime_ns}"
    except FileNotFoundError:
        pass
    return out


class Watch:
    """Decides when to speak. `seen` is what has been announced; `step` takes one look."""

    def __init__(self, seen: dict[str, str], settle: float):
        self.seen, self.settle = dict(seen), settle
        self.last: dict[str, str] | None = None
        self.since = 0.0
        self.folders = 0  # of the last announcement

    def step(self, now: float, files: dict[str, str]) -> int:
        """How many new files and folders to announce now, or 0."""
        if files != self.last:                      # still arriving: wait for it to hold still
            self.last, self.since = dict(files), now
            return 0
        fresh = [k for k, v in files.items() if self.seen.get(k) != v]
        if not fresh or now - self.since < self.settle:
            return 0
        self.folders = sum(files[k].startswith("folder:") for k in fresh)
        self.seen = dict(files)                     # forgets files that left the inbox
        return len(fresh)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--desk", type=Path, default=Path.home() / "unburnt-desk")
    ap.add_argument("--state", type=Path, default=Path.home() / ".openclaw" / "unburnt-watch.json")
    ap.add_argument("--every", type=float, default=5)
    ap.add_argument("--settle", type=float, default=30, help="seconds without a change before speaking")
    ap.add_argument("--mark-seen", action="store_true")
    a = ap.parse_args()

    def remember(files: dict[str, str]) -> None:
        a.state.parent.mkdir(parents=True, exist_ok=True)
        tmp = a.state.with_suffix(".tmp")
        tmp.write_text(json.dumps(files), encoding="utf-8")
        os.replace(tmp, a.state)

    if a.mark_seen:
        files = listing(a.desk / "tips" / "inbox")
        remember(files)
        print(f"{sum(not v.startswith('folder:') for v in files.values())} files already in the inbox")
        return
    try:
        seen = json.loads(a.state.read_text(encoding="utf-8"))
        assert isinstance(seen, dict)
    except (OSError, ValueError, AssertionError):
        seen = {}
    w = Watch(seen, a.settle)
    while True:
        n = w.step(time.monotonic(), listing(a.desk / "tips" / "inbox"))
        if n:
            new = [f"{k} new {what}{'s' if k != 1 else ''}" for k, what in ((n - w.folders, "file"), (w.folders, "folder")) if k]
            print(f"{' and '.join(new)} waiting in tips/inbox", flush=True)
            remember(w.seen)
        time.sleep(a.every)


if __name__ == "__main__":
    main()
