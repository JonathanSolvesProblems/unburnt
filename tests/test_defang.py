"""Checks for defang(): every address form the code reviews found must come out unusable, and file
names, paths and ordinary text must stay as they are.
Usage: python tests/test_defang.py   (one line per case; exits 1 if any fails)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sandbox"))
from unburnt.inspect_file import defang  # noqa: E402

LIVE = ["\\\\evil.com@SSL@443\\share\\x.docx", "\\\\evil.com@SSL\\share", "www.x_y.evil.com/p.gif", "tracker_1.evil.com",
        "_www.evil.com_", "café.evil.com", "www.evil.pl/pixel.gif", "evil.zip/payload", "\\\\evil.zip\\share",
        "http://evil.sh/x", "evil.com:8080", "https://track.example.it/x", "go to beacon.evil.it.", "evil.community",
        "nslookup a1b2.canarytokens.com", "user@evil.zip/x", "10.1.2.3", "evil.com.au", "EVIL.COM", "sub.evil.museum",
        "ref_https://x.example", "file://srv/a", "sftp://a.example"]
KEEP = ["a.potx", "b.ppsx", "c.epub", "d.url", "e.iqy", "f.vsdx", "payroll-q3.xlsx", "word/_rels/settings.xml.rels",
        "tips/clean/03-contract-draft.unburnt.pdf", "GPS 45.4215, -75.6972", "e.g. this", "i.e. that", "v1.2.3",
        "U.S. office", "notes.md", "build.sh", "R. Example", "rsidRoot 009E0DC7", "2017-05-09 06:20:00"]
fails = 0
for t in LIVE:
    o = defang(t)
    ok = "[.]" in o or "[:]" in o or "hxxp" in o
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} defanged  {t!r} -> {o!r}")
for t in KEEP:
    o = defang(t)
    ok = o == t
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} unchanged {t!r} -> {o!r}")
e = defang("A <throwaway.tips.2026@example.net>")
ok = e == "A <throwaway.tips.2026@example[.]net>"
fails += not ok
print(f"{'ok  ' if ok else 'FAIL'} email: local part kept, domain defanged -> {e!r}")
print("failures:", fails)
sys.exit(1 if fails else 0)
