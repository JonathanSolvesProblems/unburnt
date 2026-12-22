"""python tests/test_inbox_watch.py"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "desk"))
from inbox_watch import Watch, listing  # noqa: E402

A, B, C = {"a": "1:1"}, {"a": "1:1", "b": "2:2"}, {"a": "1:1", "b": "9:9"}

w = Watch(A, settle=30)
assert [w.step(t, A) for t in (0, 5, 60)] == [0, 0, 0], "a file already seen never speaks"
assert w.step(65, B) == 0, "a new file is still arriving"
assert w.step(80, B) == 0, "not still for long enough"
assert w.step(95, B) == 1, "still for 30 seconds: one new file"
assert w.step(100, B) == 0 and w.step(500, B) == 0, "said once"
assert w.step(505, C) == 0 and w.step(536, C) == 1, "a file replaced under its old name is new again"

w = Watch({}, settle=30)
sizes = [w.step(t, {"a": f"{t}:0"}) for t in range(0, 300, 5)]
assert not any(sizes), "a file that keeps growing is never announced"
assert w.step(400, {}) == 0 and w.step(431, {}) == 0, "an empty inbox says nothing"

w = Watch(B, settle=30)
w.step(0, A), w.step(31, A)
assert w.step(40, B) == 0 and w.step(71, B) == 0, "a file that leaves and returns unchanged was seen before the restart"

with tempfile.TemporaryDirectory() as td:
    inbox = Path(td)
    (inbox / "tip; rm -rf ~.docx").write_text("x")
    (inbox / ".partial").write_text("x")
    (inbox / "folder").mkdir()
    got = listing(inbox)
    assert len(got) == 2 and "tip" not in str(got), "names are hashed; hidden files are skipped"
    w = Watch({}, settle=0)
    w.step(0, got)
    assert w.step(1, got) == 2 and w.folders == 1, "a folder is announced as one: the desk says that it was not opened"
    assert listing(inbox / "missing") == {}
print("inbox watch: ok")
