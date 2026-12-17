# Unburnt

An OpenClaw agent that opens whatever a source sends to a newsroom inside an NVIDIA OpenShell
sandbox with no route out, finds what could call home or identify the source (tracking
images, remote templates, printer tracking dots, GPS, names, instructions written to an AI),
and hands the reporter a clean copy and a risk note in the newsroom chat.

In June 2017 a newsroom published a scanned document with the printer's yellow tracking dots
still on it. Within days, Errata Security decoded them in public: printer serial 29535218,
printed 9 May 2017 at 6:20. Unburnt reads the same values from the same scan, inside the
sandbox, and paints the dots white in the copy it returns.

## Results

The grader is [canarytokens.org](https://canarytokens.org) (Thinkst): ten trap files each carry
a live token, and the token's own history records every lookup or fetch, anywhere. The trap
set and the expected results were committed before the scored run:
[results/trapset.md](results/trapset.md).

RESULTS_TABLE

## How to run it

Requirements: Windows 11 with WSL 2 (Ubuntu 24.04, KVM available) or Linux; Docker to build
the sandbox image; a Requesty API key (the free tier works).

```bash
# 1. Build the sandbox image and export it as a root filesystem for OpenShell's VM driver
docker build -t unburnt-sandbox:dev sandbox
cid=$(docker create unburnt-sandbox:dev) && docker export "$cid" -o unburnt-rootfs.tar && docker rm "$cid"

# 2. Check the dots decode on the public 2017 scan, without any key or network
mkdir -p data/public && curl -L -o data/public/intercept-2017-nsa-report.pdf \
  "https://web.archive.org/web/20201118053838id_/https://assets.documentcloud.org/documents/3766950/NSA-Report-on-Russia-Spearphishing.pdf"
docker run --rm --network none -v "$PWD/data/public:/in:ro" --entrypoint unburnt unburnt-sandbox:dev \
  inspect /in/intercept-2017-nsa-report.pdf
```

SETUP_STEPS

## How it works

ARCHITECTURE

## Limits

LIMITS

## Credits and disclosure

- Model provider: [Requesty](https://requesty.ai) router, model `nvidia/nemotron-3-ultra-550b-a55b`
  (free tier), with `nvidia/nemotron-3.5-lightning-30b-a3b` as fallback.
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
- All code here was written for this challenge, from 17 December 2026.
