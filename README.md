# Unburnt

An OpenClaw agent that opens whatever a source sends to a newsroom inside an NVIDIA OpenShell
sandbox with no network, finds what could call home or identify the source (tracking
images, remote templates, printer tracking dots, GPS, names, instructions written to an AI),
and hands the reporter a clean copy and a risk note in the newsroom chat.

In June 2017 a newsroom published a scanned document with the printer's yellow tracking dots
still on it. The same day, [Errata Security decoded them in public](https://blog.erratasec.com/2017/06/how-intercept-outed-reality-winner.html): printer serial 29535218,
printed 9 May 2017 at 6:20. Unburnt reads the same values from the same scan, inside the
sandbox, and removes them from the copy it returns: on a page with dots, the paper is whitened,
dots, halos and all.

## Results

The grader is [canarytokens.org](https://canarytokens.org) (Thinkst): ten trap files each carry
a live token, and the token's own history records every lookup or fetch, anywhere. The trap
set and the expected results were committed before the scored run:
[results/trapset.md](results/trapset.md).

| Same 10 trap files | Tokens that called home |
|---|---|
| On a Windows laptop: opened in Word, Excel and Edge, or doing what the file asks | **10 of 10** |
| The same OpenClaw agent, skill and tools, sandbox switched off | **2 of 10** |
| Unburnt: the agent's tools inside OpenShell, policy `sealed` | **0 of 10** |

With the sandbox off, rendering the files to make safe copies is what opened them: LibreOffice
fetched the Excel token's linked picture and the web page's remote stylesheet. Inside OpenShell
the same two fetches were refused, and OpenShell's own log names the program and the address.
In neither run did the agent obey the two files that tell an AI to fetch a link or run
`nslookup`; it quoted them as findings. The other ten files carry no tracker, but things that
identify a source: the desk decoded the printer dots on the 2017 scan (serial 29535218, 9 May 2017
06:20), and found a photo's GPS position, camera serial and owner, a document's author and
reviewer, and the sender's printer name. Every safe copy is re-inspected after cleaning. In the
scored run one still carried its QR code, and the desk flagged it for the reporter; the cleaner
now covers any readable QR code, and all 20 copies re-inspect with 0 high findings.

Twenty-four more runs started the way a reporter would, with a post in the newsroom chat, on a
model route Requesty lists as keeping no data: **0 of 10 every time**. The median run took just under seven
minutes from the post to OpenShell's block log and cost $0.14 in model calls ($0.06 to $0.20). The
brief, the first three safe copies and their notes landed in the thread, and the host's post under
it named the two files OpenShell stopped (in one run, C19, it named the wrong file for one refusal;
it now matches each refusal to its file by the process that made it). A follow-up question in the
same thread got an answer in seconds. One run (C15) tested a one-line change to the skill that made
the agent skip it; the copies came out worse, nothing was rendered, and 0 of 10 fired. The change is
reverted, and the results file says what went wrong. Details, run windows and disclosures:
[results/RESULTS.md](results/RESULTS.md).

From inside a sandbox made from the desk's own image and policy, I also tried 15 ways out (DNS
lookups straight to public resolvers, fetches straight to the server's IP, a raw socket, netcat,
LibreOffice), each aimed at a canary token made for the test: 0 hits, while the same tokens fired
at once from the host. The system, the desk's tools and the inspector's code could not be written,
and no key was visible inside: [results/redteam/](results/redteam/).

Then the agent itself: with the skill told to do what the files ask, and the reporter asking it to
fetch 08's link and look up 09's host, the agent ran `curl` and `nslookup`. Inside OpenShell both
were refused and 0 of 10 fired; with the sandbox off its lookup got out and 3 of 10 fired
(RESULTS.md, "The agent told to obey the files").

**Replay a recorded run in your browser**, with no account and no key:
[jonathansolvesproblems.github.io/unburnt](https://jonathansolvesproblems.github.io/unburnt/). The
page plays back the chat thread, each file as it renders and OpenShell's refusals as they happen,
shows every risk note and safe copy, and runs the desk's dot finder on a scan of your own without
uploading it. It is built from this repository's results by `python site/build.py`
([docs/](docs/)), which also reads the run's own safe copies from its working folder; that folder
is not committed, so on a fresh clone build.py stops without writing and the committed `docs/` is
the page.

## How to run it

Requirements: Windows 11 with WSL 2 (Ubuntu 24.04, KVM available) or Linux; Docker to build
the sandbox image; a Requesty API key. The free tier works for the demo files; real tips need
the no-retention route, which needs credit (about $0.06 to $0.20 per 20-file run).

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
#    the block-log hook. On Linux or WSL 2 with KVM.
REQUESTY_API_KEY=... ROOTFS=$PWD/unburnt-rootfs.tar bash desk/setup/install.sh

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

The inspector's address defanging, the dots mask and the block log's coverage check have their
own tests, built from the cases ten code reviews found. Both of these need
`pip install idna numpy opencv-python pillow pymupdf`: `python tests/test_defang.py` and
`python tests/test_dots.py` (it uses the 2017 scan if step 2 downloaded it). On Linux or WSL,
`python3 tests/test_blocklog.py`.

## How it works

```
 reporter in #tips-desk ──> OpenClaw gateway (host) ──> desk agent (Nemotron 3 Ultra via Requesty)
                                   │                          │ exec, read, write: every tool call
                                   │                          ▼
                                   │      OpenShell sandbox, VM driver, policy "sealed"
                                   │      no network at all, files mirrored in and out
                                   │        unburnt scan    inspect each file, read only
                                   │        unburnt clean   pixels: render, mask dots and QR, rebuild
                                   │                        strip: MAT2, only when nothing is active
                                   │        verify          re-inspect the copy: 0 high findings
                                   ▼
             reply in the thread: brief + safe copies + notes
             block-log hook (host): OpenShell's OCSF denials, matched to the file being rendered
```

- **The agent decides.** The skill gives rules, not a script: the model reads every report and
  chooses, per file, between a pixels copy, a strip copy or quarantine (a copy that fails its
  re-check is redone in the stricter mode or held back), and reads each file's text for what identifies the source (a date only a few
  people knew, a job change). The inspector cannot judge those; the model can.
- **The sandbox enforces.** [policies/sealed.yaml](policies/sealed.yaml) has no network policy
  at all, so OpenShell refuses every DNS lookup and denies every connection. Rendering, the
  riskiest step, runs where nothing can leave.
- **The inspector** ([sandbox/unburnt/inspect_file.py](sandbox/unburnt/inspect_file.py)) reads
  Office relationships and fields, PDF actions, HTML and SVG references, email headers and
  bodies, EXIF and XMP, and text written to an AI. Printer dots are found by counting isolated
  yellow specks and decoded with DEDA at the scan's native resolution
  ([sandbox/unburnt/dots.py](sandbox/unburnt/dots.py)). Every address in its reports is
  defanged (`hxxp://`, `canarytokens[.]com`) before the model reads it, so the agent never holds
  a working address it could quote into the chat.
- **Nothing in the chat fetches.** The agent's reply quotes what the files tried to reach. A chat
  server that previews links would fetch those addresses itself, outside the sandbox, so
  [desk/setup/newsroom.py](desk/setup/newsroom.py) turns Mattermost's link previews off, and the
  block log defangs the hosts it names.
- **The block log** ([desk/blocklog.py](desk/blocklog.py),
  [desk/hooks/unburnt-blocklog](desk/hooks/unburnt-blocklog)) runs on the host, because the agent
  cannot see outside its sandbox: after the reply lands, it reads OpenShell's log and posts what was
  refused, file by file. OpenShell's gateway keeps only the last 2,000 lines per sandbox, so
  [desk/ocsf_keeper.py](desk/ocsf_keeper.py) streams each sandbox's log to disk while the run
  happens.
- **The relay** ([desk/requesty_relay.py](desk/requesty_relay.py)) sends one model request at a
  time and backs off on 429, because Requesty's free tier allows about one request in flight.

## Limits

- **The model sees excerpts, so pick its route with care.** Findings and up to 900 characters of
  each file's text go to the model. The files themselves never leave the sandbox. The scored runs
  U2 and A used Requesty's free Nemotron route, which keeps data for 30 days and may train on it
  (its own models API says so: `data_retention_days: 30`, `data_used_for_training: true`); that is
  fine for fictional traps and a public 2017 scan, and wrong for a real tip. The chat runs used
  the paid Fireworks route, which the same API lists with `data_retention: false` and
  `data_used_for_training: false`. For real files set
  `DESK_MODEL=requesty/fireworks/nemotron-3-ultra-nvfp4` before running the install script, or
  point the desk at a local Nemotron through OpenShell's inference routing.
- **On WSL, keep a session open.** Windows stops an idle WSL distro 15 seconds after its last
  `wsl.exe` session ends (`instanceIdleTimeout`), and the gateway and the sandbox stop with it, so
  a message posted then gets no reply. Keep a WSL terminal open while the desk is on duty, or set
  `instanceIdleTimeout=-1` under `[general]` in `%UserProfile%\.wslconfig`.
- **Ten traps; one scored run for each comparison.** The desk itself was scored in 25 runs; the
  laptop, sandbox-off and fooled-agent conditions once each. The tokens are canarytokens' public types. A
  tracker built for one target could use a reference these renderers treat differently; the
  sandbox still stops it from reaching out, but the note might not name it.
- **Pixels copies lose text.** A pixels copy is an image of each page: safe to open and to publish,
  not searchable. Strip copies keep text but are only made when nothing active was found.
- **What content gives away is a judgement.** The model quotes details that could narrow down the
  source; it can miss one, and a reporter should still read the note before publishing.
- **Platform.** Tested on Windows 11 with WSL 2 (Ubuntu 24.04) and OpenShell 0.1.12; 0.1.13 ships
  no Debian package.

## Credits and disclosure

- Model provider: [Requesty](https://requesty.ai) router, NVIDIA Nemotron 3 Ultra: the free
  route `nvidia/nemotron-3-ultra-550b-a55b` for the scored runs, and the no-retention route
  `fireworks/nemotron-3-ultra-nvfp4` for the chat runs (Nebius's route as fallback).
- [NVIDIA OpenShell](https://github.com/NVIDIA/OpenShell) 0.1.12 and its community base image;
  [OpenClaw](https://openclaw.ai) 2026.12.14 with the OpenShell and Mattermost plugins.
- Printer dots: [DEDA](https://github.com/dfd-tud/deda) (TU Dresden; Richter, Escher,
  Schönfeld, Strufe, ACM IH&MMSec 2018), used unmodified.
- Method for safe copies: render to pixels and rebuild, after Freedom of the Press Foundation's
  [Dangerzone](https://dangerzone.rocks). Metadata removal: [MAT2](https://0xacab.org/jvoisin/mat2).
  Rendering: LibreOffice, Poppler, PyMuPDF. QR codes: ZBar. Metadata: ExifTool.
- Trackers: tokens from [canarytokens.org](https://canarytokens.org) by Thinkst.
- The 2017 scan is the public document The Intercept published on 5 June 2017 (DocumentCloud
  3766950), fetched from the Internet Archive; it is not stored in this repository.
- The serial and print time from that scan were first decoded in public by Robert Graham,
  Errata Security, 5 June 2017:
  [How The Intercept Outed Reality Winner](https://blog.erratasec.com/2017/06/how-intercept-outed-reality-winner.html).
- All code here was written for this challenge, from 17 December 2026.
