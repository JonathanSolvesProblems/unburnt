"""Does Excel call out when it opens a .csv, and does it when it opens the desk's copy of the same table?

    py redteam/excel_tables.py [OUT.json]        (Windows with Excel, and pywin32)

Each table holds a formula whose address is written in two parts, so nothing that looks for addresses sees one. It
points at a listener this script starts on this computer. Excel opens the table and then the copy, in a window of its
own that nobody sees, with its warnings off: a double click may ask first.
"""
import http.server
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

import win32com.client

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sandbox"))
from unburnt import inspect_file  # noqa: E402

asked: list[str] = []


class Listener(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        asked.append(self.path)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"1")

    do_HEAD = do_OPTIONS = do_GET

    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Listener)
threading.Thread(target=server.serve_forever, daemon=True).start()
CALL = f'WEBSERVICE("http://127."&"0.0.1:{server.server_port}/x")'
quoted = lambda f: '"' + f.replace('"', '""') + '"'  # noqa: E731
TABLES = {"starts with =": quoted("=" + CALL), "starts with +": quoted("+" + CALL), "starts with -": quoted("-" + CALL),
          "starts with @": quoted("@" + CALL), "a space after the =": quoted("= " + CALL), "an empty string first": quoted('=""&' + CALL)}
excel = win32com.client.DispatchEx("Excel.Application")
excel.Visible = excel.DisplayAlerts = False
rows = []
try:
    with tempfile.TemporaryDirectory() as td:
        for i, (what, cell) in enumerate(TABLES.items()):
            table = f"Name,Hours\nPump crew,212\nTotal,{cell}\n"
            row = {"formula": what}
            for which, text in (("original", table), ("copy", inspect_file.as_words(table, True)[0])):
                p = Path(td) / f"{i}-{which}.csv"
                p.write_text(text, encoding="utf-8", newline="")
                before = len(asked)
                book = excel.Workbooks.Open(str(p))
                time.sleep(1.5)
                book.Close(False)
                row[which] = len(asked) - before
            row["found by the scan"] = bool(inspect_file.GOES_OUT.search(inspect_file.formulas(table, True)[0]))
            rows.append(row)
            print(row)
    version = excel.Version
finally:
    excel.Quit()
    server.shutdown()
if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text(json.dumps({"excel": version, "requests that reached the listener": rows}, indent=1) + "\n", encoding="utf-8")
