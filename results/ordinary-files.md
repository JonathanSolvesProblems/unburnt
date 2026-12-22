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
choose them, and runs in the sandbox image with no network. The published counts name no one: the
findings quote real people.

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
