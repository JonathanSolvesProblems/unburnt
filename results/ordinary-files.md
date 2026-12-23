# Ordinary files

The twenty challenge files show what the desk catches. They cannot show how often it cries wolf, or what real
documents break. So I ran the same inspector and the same safe copy on real files that nobody booby-trapped:

- **Older files:** [GovDocs1](https://digitalcorpora.org/corpora/file-corpora/files/) (Garfinkel, Farrell, Roussev
  and Dinolt, 2009), about a million files taken from US government web sites, in "threads" of 1,000 drawn at random
  by the people who made the set. It was collected years before anyone hid a message to an AI in a document, so every such
  finding there is a false alarm.
- **Modern Office files:** one file per dataset from [open.canada.ca](https://open.canada.ca/data), the list with
  addresses and hashes in [`ordinary/open-canada-files.json`](ordinary/open-canada-files.json).

[`redteam/ordinary.py`](../redteam/ordinary.py) takes the first files of each kind in name order, so I did not
choose them, and runs in the sandbox image with no network. What I publish are counts ([`ordinary/`](ordinary/)):
the findings themselves quote real people.

## What the first half taught me

I developed on thread 0 (107 files) and on the odd-numbered Canadian files (32). Every fault below is fixed and has a test.

False alarms:

- a Word file with the word "link" or "import" in a sentence was a high tracker finding;
- a PDF that opens at its first page counted as one that acts by itself;
- a template or a workbook on the author's own disk counted as a call to the network. It is the opposite kind
  of finding: the path often names the author's account;
- `www.dot.gov` read as a Word template, because it holds `.dot`;
- "For more information visit https://" read as an instruction to an AI;
- the colour fringe around letters in a screenshot read as printer dots;
- news feed links and forms in web pages, which nothing loads by itself, counted as trackers.

Things missed:

- older Word files keep a list of the last ten people who saved them, and the folder each saved to. Of
  the 67 `.doc` files in thread 0, 24 still have it. The inspector did not read it, nor the last person to open an old
  Excel workbook, nor the printer named in old print settings;
- `.doc`, `.xls`, `.ppt`, `.rtf` and OpenDocument files were searched as bytes, not read as documents;
- a long report ran the sandbox out of memory, or took minutes a page would not justify: 27 pages went from
  109 to 21 seconds on two processors.

## What I expect from the second half (written before it runs)

22 December, 09:16 UTC. Thread 1 of GovDocs1, the same number of each kind, and the 30 even-numbered
Canadian files. I have not opened either. The code is frozen at this commit, and each set runs once.

| | In development | Expected |
|---|---|---|
| Files with a safe copy | 104 of 107 and 32 of 32; two needed more than the 7 minutes I gave them, one has no pages (Flash) | all but files that have no pages, with 30 minutes each |
| Safe copies with a high finding left | 0 | 0 |
| Text to an AI reported where there is none | 0 | at most 1 file |
| Printer dots reported where there are none | 1, fixed | at most 1 file, checked by eye |
| Web pages, PDFs and documents reported as calling out by themselves | 6, each checked by hand and true | at most 2 files wrong, checked by hand |
| Office files that name a person, an employer, a printer or a folder | 42 of 44 older, 25 of 32 modern | at least 85% of older, 65% of modern |
| Files the inspector could not finish checking, and said so | 1 | at most 3 |

## What happened (22 December, 09:20 to 10:10 UTC)

| 137 files I had never opened | Expected | Measured |
|---|---|---|
| Files with a safe copy | all but files that have no pages | **missed.** 133 of 135. Two print to 2,008 and 2,648 pages, and the check stops at 1,000, so both copies were held back, after 12 and 18 minutes of work. Two Flash files were refused at once |
| Safe copies handed over with a high finding left | 0 | 0 |
| Text to an AI reported where there is none | at most 1 file | 0 |
| Printer dots reported where there are none | at most 1 | 1: yellow weather symbols on a satellite picture |
| Files reported as calling out by themselves | at most 2 wrong | 5, 1 wrong: a picture on the author's own `C:` drive. One of the four true ones is a visitor counter in an archived web page |
| Office files that hold something about who made them, older | at least 85% | 44 of 44 |
| The same, modern | at least 65% | 24 of 30 |
| Files the inspector could not finish checking, and said so | at most 3 | 1, a damaged workbook inside a presentation |

That last count of Office files is generous: it includes the numbers Word gives each editing session, which only
matter next to another file. Counting only the name of a person or an employer, a printer, an email address or a
folder on somebody's computer, it is **42 of 44 older files and 14 of 30 modern ones**. All of them are, or were, public
downloads on a government site. That is what a source's file looks like before anyone tries to trap it.

Changed since, with a test for each, so the numbers above are the frozen code's and not today's:

- a file that prints to more than 1,000 pages is refused at once, and the answer says how many pages it has;
- a picture or a workbook linked from the author's own disk is a path, not a call;
- yellow specks in a picture smaller than four inches are reported as a maybe, not as a grid;
- names such as "Unknown Author", "SnagIt 8" (a printer that is a program), colour profiles and software versions no
  longer count as somebody.

The same 137 files again on the code of 22 December, after everything above and a third review: 133 of 135 copies, none
with a high finding left, and no file's note lost a finding that was about somebody.

And once more on the code of the last night, after eight reviews: 133 of 135 again, none with a high finding left, no false alarm on printer dots, and
**41 of 44** older files, not 42. One of the 42 was last saved by "Administrator", and the desk no longer calls that a person. The modern ones did not
move. Per file: [the recount](ordinary/unseen-thread1-recount.json).

**The number for modern files was too low, and the fault was the desk's.** Up to that evening the inspector could not read who wrote a `.docx`, `.xlsx`
or `.pptx`, or who saved it last ([how I found out](RESULTS.md#ordinary-files)). With that fixed, the same 30 files, inspected and copied again, give
**27 of 30**, and not 14. I went through all 27 by eye: 26 name a person or somebody's account, and one an employer and a printer. The other three hold neither. 29 of the 30
have a safe copy with nothing high left; the last prints to 2,648 pages and is refused. Per file: [the recount](ordinary/unseen-canada-recount.json).

The counts per file: [thread 0](ordinary/development-thread0.json) and
[the odd Canadian files](ordinary/development-canada.json) from development,
[thread 1](ordinary/unseen-thread1.json) and [the even ones](ordinary/unseen-canada.json) unseen.
