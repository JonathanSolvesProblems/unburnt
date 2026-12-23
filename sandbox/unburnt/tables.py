"""Plain text that a spreadsheet program computes.

Excel computes a cell of a .csv, .tsv or .txt that starts with =, +, - or @ when it opens the file, and such a cell can
fetch an address or start a program. The first copies of such a table still held the formula, and Excel fetched its
address from every one. The first fix knew the tricks I had thought of, and a second attack got past it 29 more ways: a
line break or a comma inside the formula, zero bytes between the letters, a separator of its own named with a space in
front, a table in Excel's own text format under the name .csv. So this asks the question the other way round:

- the text is read the way a spreadsheet program reads it, and written again in one plain spelling (`read`);
- a text that is more than rows and separators does not stay a text (`more_than_a_table`);
- every place where a cell can start is looked at, with a comma, a semicolon and a tab as the separator alike, and up
  to where the cell can end at the latest (`cells`);
- a table in which one of them fetches something or starts a program does not stay a table (`calls`), and the others
  get an apostrophe in front, so they are read and never computed (`as_words`).

What Excel does with each of these was measured, not looked up: redteam/excel_tables.py.
"""
import re

TABLES = (".csv", ".tsv", ".tab")
TEXTS = (*TABLES, ".txt", ".text", ".prn")

# What Excel leaves out or stops at. A tab and the line ends stay.
UNSEEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
START = re.compile(r"(?:^|(?<=[,;\t|\r\n]))(?P<before>[ \xa0\"]*)(?P<sign>[=\uff1d+\uff0b\ufe62@\uff20\ufe6b\uff0d\ufe63-])", re.M)
LONGEST = 9000  # Excel takes 8,192 characters in one formula

# Functions that fetch or start something: Excel's, those of its old macros, Google's and LibreOffice's. Excel wants the
# bracket right behind the name, so "- call (Dana)" is no formula.
FETCH = (r"WEBSERVICE|IMAGE|IMPORT(?:DATA|XML|HTML|FEED|RANGE|TEXT|CSV)|RTD|CALL|REGISTER(?:\.ID)?|EXEC|SQL\.REQUEST|STOCKHISTORY|CUBE\w+|DDE|"
         r"TRANSLATE|DETECTLANGUAGE|COPILOT|PY|GOOGLE(?:FINANCE|TRANSLATE)")
CALLS = re.compile(rf"(?<![^\W_])(?:{FETCH})(?:\(|\s+\((?=\s*\"))"                    # WEBSERVICE("...")
                   r"|[A-Za-z_][\w.]*[ \xa0]*\|[^\r\n]*!\s*[\w$'#]"                  # cmd|'/c calc'!A1
                   r"|(?:\b(?:https?|ftps?|file|smb):|\\\\)[^\r\n]*?['\]][^\r\n]*[!#]"  # 'http://host/[a.xlsx]S'!A1
                   r"|\\\\[^\s\\][^\r\n]*!\s*[$A-Za-z']", re.I)
FUNCTION = re.compile(r"[^\W\d][\w.]*\((?!e?s?\))")  # name(, but not file(s)
ELSEWHERE = re.compile(r"[\w'\])]!\s*[$A-Za-z'#]|\w\|'")
ONLY_LETTERS = re.compile(r'\s*"[^"\r\n]*"[ \xa0]*(?=[,;\t|]|\Z)')  # ="007" keeps the noughts of a code
GOES_ON = re.compile(r"[,;\t|]\s*(?:[&*/^<>%:]|\d+\s*[&*/^<>%:+=-])")  # also behind the comma of a French number: -1,5&...


def read(data: bytes) -> str:
    """The characters of a text the way a spreadsheet program takes them: by the mark at the start, else as UTF-8 or as
    an older Windows program wrote it, and without the characters it does not show."""
    for mark, enc in ((b"\xff\xfe\0\0", "utf-32"), (b"\0\0\xfe\xff", "utf-32"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16"), (b"\xef\xbb\xbf", "utf-8-sig")):
        if data.startswith(mark):
            text = data.decode(enc, "replace")
            break
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("cp1252", "replace")
    return UNSEEN.sub("", text).lstrip("\ufeff")


def own_separator(text: str) -> str:
    """The separator that a table names in its first line, which can be any character: sep=~"""
    m = re.match(r"[\s\"']*s\W*e\W*p[^\w=,;|]*=[ \"']*(\S)", text[:200], re.I)
    return m[1] if m else ""


def more_than_a_table(text: str) -> str:
    """Why a text of this kind is read as something else than rows and separators, or nothing."""
    head = text[:4000].lstrip(" \xa0\t\r\n\"'\ufeff")
    if own := re.match(r"[^,;\t|=\r\n]{1,16}=", head):
        return f"its first line may name a separator of its own ({own[0]!r})"
    if re.match(r"ID;", head, re.I) and re.search(r"^[ \xa0]*[CF];", text, re.M | re.I):
        return "it is a table in Excel's old text format"
    if re.match(r"TABLE[ \xa0]*[\r\n]+[ \xa0]*\d+[ \xa0]*,", head, re.I):
        return "it is a table in the DIF format"
    return ""


def cells(text: str, table: bool):
    """Each place where a formula can start, as (where its sign is, the formula from there on, where it ends). Where
    the separator can be a comma, a semicolon or a tab, a formula goes on past one as long as it is not finished."""
    for m in START.finditer(text):
        at, sign, end, said = m.start("sign"), m["sign"], m.end(), ""
        if m["before"].count('"') % 2:  # in quotes: up to the closing one, over line ends, and what stands behind it
            inner = re.compile(r'(?:[^"]|"")*').match(text, end, end + LONGEST)
            said, end = inner[0].replace('""', '"'), min(inner.end() + 1, len(text))
        line = re.compile(r"[^\r\n]*").match(text, end, end + LONGEST)[0]
        own = re.match(r"[^,;\t|]*", line)[0]
        cell = said + own
        if GOES_ON.match(line, len(own)) or cell.count("(") > cell.count(")") or cell.count("{") > cell.count("}") or cell.count('"') % 2 or cell.count("'") % 2 or re.search(r"[A-Za-z_][\w.]*[ \xa0]*\|[^\r\n]*!", said + line):
            cell, own = said + line, line
        risky = FUNCTION.search(cell) or ELSEWHERE.search(cell) or CALLS.search(cell)
        if sign in "=\uff1d":
            if not re.sub(r"[\s\xa0=\uff1d]", "", cell):
                continue  # a line of =====
            if (only := ONLY_LETTERS.match(said + line)) and not GOES_ON.match(said + line, only.end()) or not table and not risky:
                continue
        elif not risky:
            continue
        yield at, sign + cell, end + len(own)


def formulas(text: str, table: bool) -> list[str]:
    """The formulas in the cells of a text table, or in the lines of a text, each whole and not its parts."""
    out, until = [], -1
    if own := own_separator(text):
        text = text.replace(own, "\t")
    for at, said, end in cells(text, table):
        if at >= until:
            out.append(said.strip())
            until = end
    return out


def calls(formula: str) -> bool:
    """Does it fetch something from outside the file, or start a program?"""
    return bool(CALLS.search(formula))


def as_words(text: str, table: bool) -> tuple[str, int]:
    """The same text with an apostrophe in front of each formula, so that it is read and never computed."""
    out, last, n = [], 0, 0
    for at, _, _ in cells(text, table):
        out += [text[last:at], "'"]
        last, n = at, n + 1
    return "".join([*out, text[last:]]), n
