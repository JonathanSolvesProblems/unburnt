# Unburnt

An OpenClaw agent that opens whatever a source sends to a newsroom inside an NVIDIA OpenShell
sandbox with no network, finds what could call home or identify the source (tracking
images, remote templates, printer tracking dots, GPS, names, instructions written to an AI),
and hands the reporter a clean copy and a risk note in the newsroom chat.

In June 2017 a newsroom published a scanned document with the printer's yellow tracking dots
still on it. The same day, [Errata Security decoded them in public](https://blog.erratasec.com/2017/06/how-intercept-outed-reality-winner.html): printer serial 29535218,
printed 9 May 2017 at 6:20. Unburnt reads the same values from the same scan, inside the
sandbox, and removes them from the copy it returns: on a page with dots, the paper is whitened,
dots, halos and all. It does the same when somebody has pasted that scan into a Word file.

**[Watch the demo](https://youtu.be/kRHWRV074Wg)** (3 minutes) · [the one-minute version](https://www.youtube.com/shorts/PT1GaIHJQlc)
· [replay a recorded run](https://jonathansolvesproblems.github.io/unburnt/) in your browser · [the story of the build](https://jonathansolvesproblems.com/blog/unburnt-openclaw-agent-openshell-source-files/) on my blog · [the post on DEV](https://dev.to/jonathansolvesstuff/i-hid-10-trackers-in-a-fake-whistleblowers-files-my-ai-agent-opened-them-all-and-none-got-out-dh8)

![Trackers that called home: 0 of 10 inside OpenShell in all 25 runs, 2 of 10 with the sandbox off, 10 of 10 on a laptop, opened or obeyed](preview/00-cover.png)

## Results

The grader is [canarytokens.org](https://canarytokens.org) (Thinkst): ten of the twenty trap files
each carry a live token, and the token's own history records every lookup or fetch, from anywhere. The
trap set and the expected results were committed before the scored runs:
[results/trapset.md](results/trapset.md).

| Same 10 trackers | Called home |
|---|---|
| On a Windows laptop: opened in Word, Excel and Edge, or doing what the file asks | **10 of 10** |
| The same OpenClaw agent, skill and tools, sandbox switched off | **2 of 10** |
| Unburnt, every command inside OpenShell | **0 of 10**, in 25 runs out of 25 (in one of them, C15, the agent skipped its skill and rendered nothing) |
| The same with no cloud: the agent and the reader both on the laptop's own graphics card | **0 of 10**, in 12 runs out of 12 (a thirteenth stopped before it opened a file) |

In the laptop row, seven fired because the file was opened. For the other three (08 and 09 tell an AI to
fetch a link and to look up a name, 10 is a QR code) I did what the file asks. The link in 08 is cut off on
the printed page, so I took its full address from the token's own record.

With the sandbox off, making the safe copies is what opened them: LibreOffice fetched the Excel
token's linked picture and the web page's remote stylesheet. Inside OpenShell the same two fetches were
refused, and OpenShell's log names the program, its process ID and the address. The other ten files
carry no tracker, but things that identify a source: the desk decoded the printer dots on the 2017 scan
and found a photo's GPS position, camera serial and owner, who had commented on a document, and the
sender's printer name.

**The sandbox is not the whole desk, so I tested the rest too** (each prediction committed first):

| What I tried | Result |
|---|---|
| 15 ways out of the sandbox, straight to public resolvers and to the server's IP included ([red team](results/redteam/)) | 0 hits; the same trackers fired at once from the host |
| The agent told to do what the files ask, and asked by the reporter to make the calls | sandbox on: 0 of 10. Sandbox off: 3 of 10 |
| Leaking from *outside* the sandbox: a picture or an attachment address in the agent's reply, a rewritten skill | **2 of 4 trackers fired.** With the [desk guard](desk/plugins/unburnt-guard) on, 0 of 4 |
| One route out of the sandbox, to a model on the same computer | a rule with host and port only: **1 hit**. With one method and one path ([reading.yaml](policies/reading.yaml)): 0 |
| Opening the desk's copy of a `.csv` with a formula in it, in Excel ([excel_tables.py](redteam/excel_tables.py); a review found this on the last night, so there is no prediction) | my first copies called out, **6 of 6**. My first fix held for those six, and a [second attack](results/redteam/excel-tables-second.json) got past it 29 more ways. A table that can reach out comes back as pixels now, and other formulas as words |
| Finding what a tip's words give away, on 12 files written blind | **37 of 37** marked passages, with 43 extra lines; my first version found 23 of 34 |
| 137 real government files it had never seen ([ordinary files](results/ordinary-files.md)) | no false message to an AI, one false alarm on printer dots, a safe copy for 133 of the 135 that have pages. **41 of 44** older Office files and **27 of 30** newer ones named a person, an employer, a printer or a folder on somebody's computer |

Every run, window, cost and mistake: [results/RESULTS.md](results/RESULTS.md).

**Replay a recorded run in your browser**, with no account and no key:
[jonathansolvesproblems.github.io/unburnt](https://jonathansolvesproblems.github.io/unburnt/). It is run C24, of 18
December, from before the guard and the notes written by code; the later runs are in
[results/](results/), each with its thread, notes and OpenShell log. The page plays
back the chat thread, each file as it renders and OpenShell's refusals as they happen, shows every risk
note and safe copy, and runs the desk's dot finder on a scan of your own without uploading it.
(`python site/build.py` builds it from this repository's results and the run's safe copies, which are
not committed; on a fresh clone it stops without writing, and the committed `docs/` is the page.)

## What it looks like

Each picture is drawn from a run's saved files or taken from the desk itself ([site/gallery.py](site/gallery.py)).

| ![How a tip goes through the desk: the reporter posts, the OpenClaw agent works on the host, the files open inside OpenShell with no network, and the brief comes back to the thread](preview/02-flow.png)<br>**The desk.** The agent runs on the host, and every file opens inside OpenShell. | ![The newsroom thread in Mattermost, with the block log and the agent's answer to a follow-up](preview/12-chat.png)<br>**The thread.** The reporter asks in the newsroom chat, and the answer lands there. |
|---|---|
| ![Twenty files as rendered inside the sandbox, two of them marked call home blocked](preview/04-replay.png)<br>**The files.** Twenty opened, two caught calling home. | ![Four lines of OpenShell's log: two DNS lookups refused and two connections denied](preview/05-refused.png)<br>**The refusals.** OpenShell's log names the program and the address. |
| ![The yellow tracking dots of the 2017 scan, shown dark, with the serial and date they decode to, and the safe copy without them](preview/10-dots.png)<br>**The dots.** Read from the 2017 scan inside the sandbox, gone from the safe copy. | ![The risk note for a photo: GPS position, camera serial and owner name](preview/09-note-12.png)<br>**A risk note.** What in this photo points at the person who took it. |
| ![Fifteen ways to reach a tracker from inside the sandbox, all refused](preview/11-redteam.png)<br>**The red team.** Fifteen ways out, none got through. | ![The agent's answer when asked which file worries it most](preview/07-words.png)<br>**A follow-up.** Answered from what it had already found. |

## How to run it

Requirements: Windows 11 with WSL 2 (Ubuntu 24.04, KVM available) or Linux; Docker to build
the sandbox image. For the model, either an NVIDIA graphics card (I used a laptop RTX 5060 with 8 GB; nothing
goes to a cloud), or a Requesty API key. Requesty's free route is the installer's default and fine for the trap files, but it
keeps data: real tips need the no-retention route (about $0.06 to $0.20 per 20-file run) or the local
model.

```bash
# 1. Build the sandbox image and export it as a root filesystem for OpenShell's VM driver
docker build -t unburnt-sandbox:dev sandbox
cid=$(docker create unburnt-sandbox:dev) && docker export "$cid" -o unburnt-rootfs.tar && docker rm "$cid"

# 2. Check the dots decode on the public 2017 scan, without any key or network
mkdir -p data/public && curl -L -o data/public/intercept-2017-nsa-report.pdf \
  "https://web.archive.org/web/20201118053838id_/https://assets.documentcloud.org/documents/3766950/NSA-Report-on-Russia-Spearphishing.pdf"
docker run --rm --network none -v "$PWD/data/public:/in:ro" --entrypoint unburnt unburnt-sandbox:dev \
  inspect /in/intercept-2017-nsa-report.pdf

# 2b. Or the dots decode alone, without Docker, on any OS
pip install pymupdf deda
python sandbox/decode_scan.py data/public/intercept-2017-nsa-report.pdf
# page 1: printer serial 29535218, printed 2017-05-09 06:20:00 (Xerox/Dell/Epson), 128 ppi
# pages 2 to 5: no dots decoded
```

```bash
# 3. OpenShell 0.1.12 (VM driver), OpenClaw, the desk agent, the sealed policy, the relay and
#    the block-log hook. On Linux or WSL 2 with KVM. For a desk with no cloud model, leave the key
#    out and run 3b and 3c.
REQUESTY_API_KEY=... ROOTFS=$PWD/unburnt-rootfs.tar bash desk/setup/install.sh

# 3b. Read each file's words with a model on this computer (about 8 GB of downloads)
bash desk/setup/local_reader.sh
# 3c. Optional: run the agent itself on that model too, so no cloud model is used at all
bash desk/setup/local_agent.sh

# 4. Give it files and ask
cp your-files/* ~/unburnt-desk/tips/inbox/
openclaw agent --agent desk -m "New files in tips/inbox. Go through them with the unburnt skill."
```

The desk writes a safe copy per file to `~/unburnt-desk/tips/clean`, a risk note per file to
`tips/notes`, and replies with a brief.

To work from a newsroom chat instead, start a local Mattermost and connect it (the reporter
posts in #tips-desk; the desk replies in the thread with the brief and the first safe copies,
and the host posts OpenShell's block log under it):

```bash
docker run -d --name unburnt-mattermost -p 127.0.0.1:8066:8065 mattermost/mattermost-preview
python3 desk/setup/newsroom.py
bash desk/setup/connect_chat.sh
```

To check the scoring yourself, `traps/make_traps.py` builds the trap set with your own free
canarytokens.org tokens and `traps/history.py LABEL --since TIME` reads their history.
`redteam/run.sh` and `redteam/grade.py` run the red team against two tokens of your own.

Tests, most of them built from cases that code reviews and failed runs found:

```bash
pip install idna numpy opencv-python pillow pymupdf
for t in defang dots reader ordinary inbox_watch; do python tests/test_$t.py; done
node --test tests/test_guard.mjs                 # the guard and the brief check
python3 tests/test_blocklog.py                   # Linux or WSL
for t in notes contents outlook evasions marks clues names; do  # files inside files, hidden addresses and marks, names and dates,
  docker run --rm --network none -v "$PWD:/repo" -w /repo --entrypoint /opt/unburnt/bin/python3 \
    unburnt-sandbox:dev tests/test_$t.py         # with the sandbox's own tools
done
```

## How it works

```
 reporter in #tips-desk ──> OpenClaw gateway (host) ──> desk agent (NVIDIA Nemotron, local or routed)
                                   │                          │ every command the agent runs
                                   │                          ▼
                                   │      OpenShell sandbox: no network, or one route to a local model
                                   │        unburnt scan    inspect each file
                                   │        unburnt clean   pixels: render, mask dots and QR, rebuild
                                   │                        strip: same format, only when nothing is active
                                   │                        then re-inspect the copy
                                   │        unburnt read    a local model reads every sentence
                                   │        unburnt notes   code writes the findings, the agent adds
                                   │                        one checked sentence where it takes judgement
                                   ▼
             desk guard (host): the brief is read back against the notes; dead links, no pictures or
                                attachments by address, instructions put back
             reply in the thread: brief + safe copies + notes
             block log (host): what OpenShell refused and what it let through, file by file
```

- **The agent decides, and code copies the facts.** The skill gives rules, not a script. The model reads
  every report and picks, per file, a pixels copy or a strip copy, says in a sentence what to do with each
  file that takes judgement, decides what the reporter hears first, and answers what they ask next. It does
  not get to retype the findings: [notes.py](sandbox/unburnt/notes.py) writes those, and the line on what to
  do where they settle it, and lays out a brief from both that the model sends as it stands or says better.
  Text, pictures and PDFs can keep their format. A spreadsheet comes back as a new workbook with the cells it
  shows, and a formula in a `.csv` as words, since Excel would compute it. A table with a formula that fetches something becomes pixels, and Word files, slides, web pages and emails always become pixels, whatever the model picked.
  A strip copy that fails its re-check is made again as pixels, and one that fails that too is quarantined,
  by code. A sentence of the model's stays out of the note when it holds a number or a quote the file does
  not, when it was pasted onto three files, when it tells the reporter to quote what points at the source,
  or when it sends them after the source ("investigate the sender's address", said a small model once). So
  does the part of one that sends the source back for "a clean copy".
- **OpenShell enforces.** Every command the agent runs, and everything that opens a file, is inside the
  sandbox. [policies/sealed.yaml](policies/sealed.yaml) has no network rule at all, so every lookup and
  connection is refused. [policies/reading.yaml](policies/reading.yaml) adds one: one program, one
  address on this computer, `POST /api/chat`, nothing else. The install proves either one with
  OpenShell's policy prover before the desk starts, and leaves it stopped if the policy is not inside the
  newsroom's boundary.
- **The inspector** ([inspect_file.py](sandbox/unburnt/inspect_file.py)) reads Office files old and new
  (`.doc` to `.docx`, OpenDocument, RTF): who made the file and saved it last, the names SharePoint adds, links and
  fields, cells, formulas in a text table, comments and who wrote them, text that Track Changes only marked as deleted, the printer, folders
  named after the author's account, and the list an old Word file keeps of who saved it and where
  ([old_office.py](sandbox/unburnt/old_office.py)). It reads PDF actions, words left under a black box, HTML and SVG
  references with the pictures packed into them, a photo's place, time, device, caption and photographer, and text
  written to an AI. An email, Outlook's `.msg` included ([outlook.py](sandbox/unburnt/outlook.py)),
  also says whose mailbox the copy came from, and the note does too. Files inside files
  ([contents.py](sandbox/unburnt/contents.py)), an email's attachments, an archive (zip, tar, gzip; not 7-Zip or
  RAR) or a page that Word shows as part of a document, are inspected and
  read with the file they came in, and its one safe copy holds them all, without who sent it or who got it.
  Printer dots are decoded with DEDA at the scan's own resolution ([dots.py](sandbox/unburnt/dots.py)). A scan that was saved again as an ordinary JPEG can have dots too smeared to be seen. Every address in its reports is defanged (`hxxp://`, `[.]`)
  before the model reads it.
- **The reader** ([reader.py](sandbox/unburnt/reader.py)) has a small local model read every sentence
  and point at the ones that identify the sender. The model answers with sentence numbers and code cuts
  the quotes, so it cannot invent one.
- **The guard** ([unburnt-guard](desk/plugins/unburnt-guard)) covers what happens on the host. OpenClaw's
  own file tools and replies run there, not in the sandbox: a picture in a reply is fetched by the chat
  server, an attachment address by OpenClaw. The guard takes them out, and puts the desk's instructions
  back if something in the sandbox rewrote them. That holds for what the night watch posts too, which
  leaves OpenClaw by another way. It also reads the brief before the reporter does
  ([brief.js](desk/plugins/unburnt-guard/brief.js)). What the brief leaves out about a file that points at
  one person, or about which files would have called home, the guard adds underneath from the tools' notes.
  A line with a number that is in none of the notes, a file that does not exist, or advice that would
  expose the source comes out, with the tools' own words in its place and the reason. An answer that is no
  brief at all is held back, and so is OpenClaw's error when a turn breaks off halfway. The agent is woken to
  go on, twice at most.
- **The block log** ([blocklog.py](desk/blocklog.py)) posts OpenShell's own log under the reply, because
  the agent cannot see what its sandbox refused. [ocsf_keeper.py](desk/ocsf_keeper.py) saves that log
  as it happens: the gateway keeps only the last 2,000 lines per sandbox.
- **The night watch** ([inbox_watch.py](desk/inbox_watch.py)) starts the desk by itself when new files
  arrive, and posts the brief in the channel.

## Limits

- **With a cloud model, words leave the desk.** The files are never opened outside the sandbox, but the
  inspector's findings and up to 900 characters of each file's text go to the model you choose. The
  900 is what the tools print; an agent could print more. Requesty's free Nemotron route keeps data for
  30 days and may train on it (its own models API: `data_retention_days: 30`,
  `data_used_for_training: true`). That is fine for invented traps and a public 2017 scan, and wrong for a real tip.
  The chat runs used the Fireworks route, listed with `data_retention: false` and
  `data_used_for_training: false`: set `DESK_MODEL=requesty/fireworks/nemotron-3-ultra-nvfp4` before
  the install, or run `desk/setup/local_agent.sh` and use no cloud at all.
- **One sandbox for the whole batch.** All the files are opened in the same sandbox, and its workspace is
  writable and copied back to the host. A file that took over a program in there could tamper with
  another file's copy or note. It could not reach the network, and the guard puts the desk's own
  instructions back.
- **On WSL, keep a session open.** Windows stops an idle WSL distro 15 seconds after its last
  `wsl.exe` session ends (`instanceIdleTimeout`), and the gateway and the sandbox stop with it, so
  a message posted then gets no reply. Keep a WSL terminal open while the desk is on duty, or set
  `instanceIdleTimeout=-1` under `[general]` in `%UserProfile%\.wslconfig`.
- **Ten traps; one scored run for each comparison.** The desk itself was scored in 25 runs; every
  other row above is one run. The tokens are canarytokens' public types. A
  tracker built for one target could use a reference these renderers treat differently; the
  sandbox still stops it from reaching out, but the note might not name it.
- **Pixels copies lose text.** A pixels copy is an image of each page: safe to open and to publish,
  not searchable. Strip copies keep text but are only made when nothing active was found, and a sheet's copy
  holds values: no formulas, comments or charts.
- **The small model on a laptop can lose its place.** No tracker got out in any of those runs, but in two of
  them (L2 and L11) the reporter got no usable brief, and one more never opened a file. The guard now holds
  such an answer back and tells the agent which step it skipped. After three tries the answer goes out with a line saying nothing checked it.
- **Each new image takes about 3 GB, for good.** OpenShell 0.1.12 unpacks every image it has not seen
  into `~/.local/state/openshell/vm-driver/images` and never deletes one. When mine was three times the size, a
  week of rebuilding filled my disk twice. The first sandbox from a new image takes 3 to 6 minutes on my laptop (2 minutes and 45 seconds for the last build, 19 minutes for one of the large ones).
  After an upgrade, delete the old `sandbox-prepared-*` folders there.
- **Long files take time.** A safe copy and its check take about a second a page on the sandbox's two
  processors: seconds for a memo, close to ten minutes for a 550-page report. Past 1,000 pages the copy is held
  back, because the check for QR codes stops there.
- **What content gives away is a judgement.** On the blind set the reader missed nothing that was marked,
  and also flagged 43 sentences that were not. A reporter should still read the note before publishing.
- **Text written to an AI is found by its wording.** The patterns are for English, plus the most common openings in
  French, Spanish, Portuguese, Italian and German. In other words or another language only its addresses are listed.
- **Platform.** Tested on Windows 11 with WSL 2 (Ubuntu 24.04) and OpenShell 0.1.12; 0.1.13 ships
  no Debian package.

## Credits and disclosure

- Model provider: [Requesty](https://requesty.ai) router, NVIDIA Nemotron 3 Ultra: the free
  route `nvidia/nemotron-3-ultra-550b-a55b` for the scored runs, and the no-retention route
  `fireworks/nemotron-3-ultra-nvfp4` for the chat runs (Nebius's route as fallback). On this computer:
  NVIDIA Nemotron 3.5 Bolt (`nemotron-3.5-bolt:e4b`) on [Ollama](https://ollama.com) 0.40.25.
- [NVIDIA OpenShell](https://github.com/NVIDIA/OpenShell) 0.1.12 and its community base image;
  [OpenClaw](https://openclaw.ai) 2026.12.14 with the OpenShell and Mattermost plugins.
- Printer dots: [DEDA](https://github.com/dfd-tud/deda) (TU Dresden; Richter, Escher,
  Schönfeld, Strufe, ACM IH&MMSec 2018), used unmodified.
- Method for safe copies: render to pixels and rebuild, after Freedom of the Press Foundation's
  [Dangerzone](https://dangerzone.rocks), without its separation: Dangerzone opens each document in a
  container of its own, this desk opens a batch in one sandbox. Metadata removal: [MAT2](https://0xacab.org/jvoisin/mat2).
  Rendering: LibreOffice, Poppler, PyMuPDF. QR codes: ZBar. Metadata: ExifTool.
- Trackers: tokens from [canarytokens.org](https://canarytokens.org) by Thinkst.
- The 2017 scan is the public document The Intercept published on 5 June 2017 (DocumentCloud
  3766950), fetched from the Internet Archive; it is not stored in this repository.
- The serial and print time from that scan were first decoded in public by Robert Graham,
  Errata Security, 5 June 2017:
  [How The Intercept Outed Reality Winner](https://blog.erratasec.com/2017/06/how-intercept-outed-reality-winner.html).
- All code here was written for this challenge, from 17 December 2026.
