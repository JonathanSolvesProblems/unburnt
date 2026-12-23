"""Marks in the letters themselves. A document can be given to each of twenty people in its own copy: a different
set of characters nobody can see between the words, or a few letters swapped for their twins in another alphabet.
The text reads the same, and a quote pasted from it says whose copy it was.

Only marks between letters of the Latin alphabet count. Persian, Arabic and the languages of India need some of
these characters to be written at all, and emoji are glued together with them.
"""
from __future__ import annotations

import re
from collections import Counter

# Zero width: spaces, joiners, byte order marks, invisible operators, fillers, selectors, and the "tag" letters.
UNSEEN = "\u200b\u200c\u200d\u2060-\u2064\ufeff\u180e\u034f\u115f\u1160\u3164\uffa0\ufe00-\ufe0d\U000e0000-\U000e01ef"
RUN = re.compile(rf"(?<=[\n -~\u00a0-\u024f])[{UNSEEN}]+")
TAGS = re.compile("[\U000e0000-\U000e007f]")
# Spaces of a width nobody types. The thin ones that typesetters and French use are left out.
SPACES = re.compile("(?<=[!-~\u00a1-\u024f])[\u2000\u2001\u2004-\u2006\u2008\u205f](?=[!-~\u00a1-\u024f])")

# Letters that look like a Latin one, and which. Greek mu, delta and the like stand in real words ("\u03bcm") and are not here.
TWINS = {
    **dict(zip("\u0430\u0441\u0435\u043e\u0440\u0445\u0443\u0456\u0458\u0455\u0501\u04cf\u051b\u051d\u04bb\u0261", "aceopxyijsdlqwhg")),
    **dict(zip("\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0425\u0406\u0408\u0405\u0423", "ABEKMHOPCTXIJSY")),
    **dict(zip("\u03bf\u03bd\u0391\u0392\u0395\u0396\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a5\u03a7", "ovABEZHIKMNOPTYX")),
}
WORD = re.compile(rf"(?<![^\W\d_])[^\W\d_{''.join(TWINS)}]*[{''.join(TWINS)}][^\W\d_]*")  # with at least one of them


def swapped(word: str) -> bool:
    """A word in Latin letters with a few from another alphabet that look the same. A Russian word with one Latin
    letter in it is a common slip of the keyboard, and has more of the other kind."""
    twins = sum(c in TWINS for c in word)
    return len(word) > 2 and 2 * twins <= len(word) and all(c in TWINS or c < "\u0250" for c in word)


def found(text: str) -> list[tuple[str, str, str]]:
    """(severity, what it is, how many) for each kind of mark. One or two of them come along when text is pasted
    from a web page. Many, several of a kind in a row, or two kinds taking turns are a code."""
    out = []
    runs = [m[0] for m in RUN.finditer(text)]
    if runs:
        n = Counter("".join(runs))
        many = sum(n.values()) >= 8 or max(map(len, runs)) >= 3 or len(n) > 1 and sum(n.values()) >= 4 or any(TAGS.search(x) for x in runs)
        out.append(("high" if many else "medium", "characters nobody can see between the letters, which can say whose copy this is",
                    ", ".join(f"U+{ord(c):04X} x{k}" for c, k in n.most_common(4))))
    if len(odd := SPACES.findall(text)) >= 5:
        out.append(("high", "spaces of odd widths between the words, which can say whose copy this is", ", ".join(f"U+{ord(c):04X} x{k}" for c, k in Counter(odd).most_common(4))))
    words = [w for w in WORD.findall(text) if swapped(w)]
    if words:
        out.append(("high" if len(words) > 2 else "medium", "letters of another alphabet that look like Latin ones, which can say whose copy this is",
                    f"in {len(words)} word{'s' * (len(words) > 1)}: " + ", ".join(f"{w} (U+{ord(next(c for c in w if c in TWINS)):04X})" for w in list(dict.fromkeys(words))[:4])))
    return out


def without(text: str) -> tuple[str, int]:
    """The text without them, and how many characters were taken out or put back."""
    count = 0

    def back(m: re.Match) -> str:
        nonlocal count
        if not swapped(m[0]):
            return m[0]
        count += sum(c in TWINS for c in m[0])
        return "".join(TWINS.get(c, c) for c in m[0])

    count += sum(len(m[0]) for m in RUN.finditer(text))
    text = RUN.sub("", text)
    if len(SPACES.findall(text)) >= 5:
        text, n = SPACES.subn(" ", text)
        count += n
    return WORD.sub(back, text), count
