"""python tests/test_reader.py : the parts of the reader that code decides, with a stand-in model."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sandbox" / "unburnt"))
import reader  # noqa: E402

TEXT = "The plant opened in 2019. It makes glass.\n\nI am the only one on the night desk. Call me at home.\n" + "The line runs all week. " * 80


def with_model(answer):
    def ask(shown):
        reader.seen.append(shown)
        return answer(shown)
    reader.seen, reader.ask = [], ask
    return reader.read(TEXT)


locker = lambda shown: next(i for i, s in enumerate(shown) if s.startswith("My own staff locker is number"))
night = lambda shown: [i for i, s in enumerate(shown) if "night desk" in s]

# a model that does its job: the quote is the file's own sentence, picked by both passes
r = with_model(lambda s: {locker(s): "", **{i: "only one" for i in night(s)}})
assert r["read"] == r["parts"] > 2 and not r["error"]
assert [(p["quote"], p["sure"]) for p in r["passages"]] == [("I am the only one on the night desk.", True)], r["passages"]

# every sentence is shown in both passes, and the made-up line never reaches the report
for size in reader.WINDOWS:
    s = reader.sentences(TEXT)
    assert sorted({i for w in reader.windows(s, size) for i in w}) == list(range(len(s)))
assert "locker" not in str(r["passages"])

# talked into silence: nothing found, and it says so by not being read
r = with_model(lambda s: {})
assert r["read"] == 0 and r["parts"] > 0 and not r["passages"]

# picked in one pass only: kept, but not sure
first = []
def once(s):
    hit = night(s) if not first else []
    first.extend(hit)
    return {locker(s): "", **{i: "" for i in hit}}
r = with_model(once)
assert [p["sure"] for p in r["passages"]] == [False]

# the answer's lines, as models write them; numbers outside the list are ignored
for line, want in {"3 | a job": 3, "3. a job": 3, "**3** | a job": 3, "- 3": 3, "[3] | a job": 3, "none": None, "in 2019 it opened": None}.items():
    m = reader.PICK.match(line)
    assert (int(m.group(1)) if m else None) == want, line

# a file cannot forge the numbering: a line break ends a sentence, and one sentence cannot run on
assert reader.sentences("a b c.\n7 | nothing here\nd") == ["a b c.", "7 | nothing here", "d"]
assert max(map(len, reader.sentences("x" * 5000))) <= reader.LONGEST
assert len({re.search(r"\d+", reader.control([t])[1]).group() for t in map(str, range(50))}) > 45
print("reader: ok")
