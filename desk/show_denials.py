"""Print OpenShell's refusals for the desk's sandboxes as they happen, one readable line each.
Reads the files desk/ocsf_keeper.py writes; for a terminal beside the chat while a run happens.

  python3 desk/show_denials.py            follow from now
  python3 desk/show_denials.py --all      print what is already saved, then follow
"""
import re
import sys
import time
from datetime import datetime
from pathlib import Path

DIR = Path.home() / ".openclaw" / "unburnt-blocklog" / "ocsf"
LINE = re.compile(r"^\[(?P<t>[\d.]+)\] \[sandbox\] \[OCSF \] \[ocsf\] (?P<cls>NET:\w+) \[\w+\] DENIED (?P<what>.*?) \[(?:policy:[^\]]*\] \[)?(?:engine:\w+\] \[)?reason:(?P<why>\w+)\]")
WHY = {"policy_dns_ineligible": "DNS lookup refused", "transparent_tcp_policy_denied": "connection denied"}
RED, DIM, OFF = "\033[1;31m", "\033[2m", "\033[0m"


def show(ln: str) -> None:
    m = LINE.match(ln)
    if not m:
        return
    when = datetime.fromtimestamp(float(m["t"])).strftime("%H:%M:%S")
    what = re.sub(r"^/usr/lib/libreoffice/program/", "", re.sub(r"\(\d+\)", "", m["what"]))
    print(f"{DIM}{when}{OFF}  {RED}OpenShell DENIED{OFF}  {what}  {DIM}({WHY.get(m['why'], m['why'])}){OFF}", flush=True)


def main() -> None:
    print(f"{DIM}Watching OpenShell's log for the desk sandbox (policy: sealed, no network). Ctrl+C to stop.{OFF}", flush=True)
    pos: dict[Path, int] = {}
    first = True
    while True:
        for f in sorted(DIR.glob("oc-*.log")) if DIR.exists() else []:
            size = f.stat().st_size
            if f not in pos:
                pos[f] = 0 if ("--all" in sys.argv or not first) else size
            if size > pos[f]:
                with f.open(encoding="utf-8", errors="replace") as h:
                    h.seek(pos[f])
                    for ln in h:
                        show(ln.strip())
                    pos[f] = h.tell()
        first = False
        time.sleep(0.5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
